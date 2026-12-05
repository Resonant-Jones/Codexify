"""Internal Guardian document store for immutable, explicitly admitted captures."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from dataclasses import asdict, dataclass, fields, is_dataclass, replace
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from fastapi import Request

from guardian.core.dependencies import get_request_user_scope, verify_account_session
from guardian.core.project_ownership import classify_project_ownership
from guardian.core.storage import StorageManager, create_storage_from_env
from guardian.db.models import (
    MediaAsset,
    Project,
    ProjectDocumentLink,
    StructuredDocumentMapping,
    StructuredSnapshot,
    UploadedDocument,
    User,
)
from guardian.services.media_identity import (
    compute_content_hash,
    compute_identity,
    utcnow,
)
from guardian.services.structured_content import AssetOccurrence, DocumentRef

if TYPE_CHECKING:
    from guardian.services.structured_content_ingestion import AcquiredContent

MIME = "application/vnd.codexify.structured+json"
logger = logging.getLogger(__name__)


class PublishedSnapshotError(RuntimeError):
    """Publication may have succeeded. Reconcile the original admission."""

    def __init__(self, snapshot_id: str):
        self.snapshot_id = snapshot_id
        super().__init__(f"Verify existing structured snapshot {snapshot_id}")


def authenticated_owner(request: Request) -> str:
    auth = request.headers.get("authorization")
    cookie = request.cookies.get("gc_session")
    verify_account_session(request, request.headers.get("x-api-key"), auth, cookie)
    scope = get_request_user_scope(request, None, auth, cookie)
    owner = scope.account_id if scope.multi_user_enabled else scope.user_id
    if not owner:
        raise PermissionError("Account unavailable")
    return owner


def require_project(session, owner, project_id, *, lock=False):
    query = session.query(Project).filter_by(
        id=project_id, user_id=owner, archived_at=None
    )
    project = query.with_for_update(read=not lock).one_or_none()
    if project is None or classify_project_ownership(project).has_authority_conflict:
        raise PermissionError("Destination Project unavailable")


def _bytes(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _receipt(capture):
    normalized = capture.normalized
    if normalized is None or normalized.format_version != 1 or not normalized.documents:
        raise ValueError("Expected verified v1 structured documents")
    checked = replace(capture.coverage)
    checked.finish()
    if not checked.reads or (checked.traversal_complete, checked.capture_complete) != (
        capture.coverage.traversal_complete,
        capture.coverage.capture_complete,
    ):
        raise ValueError("Inconsistent acquisition coverage")
    coverage = asdict(capture.coverage)
    # Remote request identifiers are opaque transport input, including on errors.
    for read in coverage["reads"]:
        del read["provider_request_ids"]
    if (
        coverage["normalization_failed"]
        or capture.selection.roots != capture.coverage.roots
    ):
        raise ValueError("Invalid acquisition handoff")
    if normalized.evidence.namespace != capture.selection.namespace:
        raise ValueError("Source namespace mismatch")
    return dict(
        account_id=capture.account_id,
        project_id=capture.selection.project_id,
        provider=normalized.evidence.provider,
        namespace=capture.selection.namespace,
        source_workspace_id=capture.source_workspace_id,
        namespace_explicitly_selected=True,
        fingerprint_version=1,
        started_at=capture.started_at,
        finished_at=capture.finished_at,
        acquired_at=normalized.evidence.acquired_at,
        normalization_version=normalized.evidence.normalization_version,
        format_version=normalized.format_version,
        coverage=coverage,
    )


def _fingerprint(receipt, normalized):
    """v1: scope, normalized values, inert evidence and semantic read outcomes.

    Ordered content and repeated revision observations for an object matter.
    Clock of acquisition, credentials, request IDs and transport partitioning do
    not. Keep full counts and observation times in the first admission receipt.
    """
    scope = {
        k: v
        for k, v in receipt.items()
        if k not in ("started_at", "finished_at", "acquired_at", "coverage")
    }
    coverage = dict(receipt["coverage"])
    for key in ("requests", "bytes_read"):
        del coverage[key]
    reads = [
        {k: v for k, v in read.items() if k not in ("pages_received", "requests")}
        for read in coverage["reads"]
    ]
    coverage["reads"] = sorted(reads, key=_bytes)
    coverage["roots"] = sorted(coverage["roots"], key=_bytes)
    coverage["revisions"] = sorted(
        coverage["revisions"], key=lambda r: (r["object_type"], r["object_id"])
    )
    evidence = asdict(normalized.evidence)
    del evidence["acquired_at"]
    for family in ("preserved", "unavailable", "excluded", "unsupported"):
        evidence[family] = sorted(evidence[family], key=_bytes)
    return compute_content_hash(
        _bytes(
            [
                1,
                scope,
                coverage,
                evidence,
                {k: asdict(v) for k, v in normalized.documents.items()},
            ]
        )
    )


def _native_value(value, ids, path=()):
    if isinstance(value, DocumentRef):
        target = ids.get(value.source_id)
        return dict(
            source_id=value.source_id,
            document_id=target,
            unresolved_reason=None if target else "Target absent from this capture",
        )
    if isinstance(value, AssetOccurrence):
        return dict(
            filename=value.filename,
            caption=_native_value(value.caption, ids, (*path, "caption")),
            occurrence_path=path,
            asset_id=None,
            bytes_acquired=False,
        )
    if is_dataclass(value):
        return {
            f.name: _native_value(getattr(value, f.name), ids, (*path, f.name))
            for f in fields(value)
        }
    if isinstance(value, dict):
        return {k: _native_value(v, ids, (*path, k)) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_native_value(v, ids, (*path, i)) for i, v in enumerate(value)]
    return value


def _document_evidence(normalized):
    # Keep opaque content with the document whose lifecycle governs it. A
    # database owns its embedded schemas. The receipt contains no second body.
    owners = {key: key for key in normalized.documents}
    for key, doc in normalized.documents.items():
        if key != doc.source_id or doc.kind not in ("page", "database"):
            raise ValueError("Invalid normalized document identity")
        for schema in doc.schemas:
            if owners.setdefault(schema.source_id, key) != key:
                raise ValueError("Ambiguous schema ownership")
    grouped = defaultdict(lambda: defaultdict(list))
    for family in ("preserved", "unavailable", "excluded", "unsupported"):
        for item in getattr(normalized.evidence, family):
            if (
                len(item.path) < 2
                or item.path[0] not in ("objects", "schemas")
                or item.path[1] not in owners
            ):
                raise ValueError("Cannot attribute source evidence to a document")
            grouped[owners[item.path[1]]][family].append(asdict(item))
    return grouped


def _validate_hierarchy(documents):
    """Containment and schema membership share one acyclic parent relation."""
    parents = {}

    def bind(parent, target, *, record=False):
        if target is None or target.source_id not in documents:
            return  # Preserved as unresolved at its occurrence.
        child = target.source_id
        if record and documents[child].kind != "page":
            raise ValueError("A record must reference a page")
        if child in parents:
            raise ValueError("Ambiguous structural parent")
        parents[child] = parent

    for key, doc in documents.items():
        blocks = list(doc.body or ())
        while blocks:
            block = blocks.pop()
            if block.kind == "child_document":
                bind(key, block.target)
            blocks.extend(block.children or ())
        for schema in doc.schemas:
            for target in schema.records or ():
                bind(key, target, record=True)

    checked = set()
    for key in parents:
        chain = set()
        while key in parents and key not in checked:
            if key in chain:
                raise ValueError("Cyclic document containment")
            chain.add(key)
            key = parents[key]
        checked.update(chain)


def _stage(storage, staged_keys, capture, snapshot_id, receipt):
    normalized = capture.normalized
    _validate_hierarchy(normalized.documents)
    evidence = _document_evidence(normalized)
    ids = {k: str(uuid4()) for k in normalized.documents}
    flags = {
        k: receipt["coverage"][k]
        for k in (
            "traversal_complete",
            "capture_complete",
            "point_in_time_verified",
            "source_change_observed",
        )
    }
    records = []
    for key, document in normalized.documents.items():
        doc_id = ids[key]
        data = _bytes(
            dict(
                format_version=1,
                snapshot_id=snapshot_id,
                document_id=doc_id,
                coverage=flags,
                document=_native_value(document, ids),
                evidence=evidence[key],
            )
        )
        asset_id = str(uuid4())
        # Store the relative provider key. The generic signed-media endpoint
        # requires an exact /media/ row locator and cannot bypass our reader.
        path = f"documents/structured/{asset_id}.json"
        staged_keys.append(path)
        storage.upload_file(data, path, MIME)
        if storage.download_file(path) != data:
            raise IOError("Staged structured body failed verification")
        identity = compute_identity(
            file_data=data,
            media_kind="document",
            provenance="imported",
            human_label="structured document",
            original_filename="document.json",
            mime_type=MIME,
            first_seen_at=utcnow(),
        )
        common = dict(
            user_id=capture.account_id,
            project_id=capture.selection.project_id,
            src_url=path,
            filesize=len(data),
            mime_type=MIME,
            source_tag="imported",
        )
        asset = MediaAsset(
            id=asset_id,
            **common,
            media_kind="document",
            provenance="imported",
            content_hash=identity.content_hash,
            deterministic_id=identity.deterministic_id,
            normalized_slug=identity.normalized_slug,
            system_name=f"{asset_id}.json",
            storage_prefix="documents/structured/",
        )
        doc = UploadedDocument(
            id=doc_id, asset_id=asset_id, filename=f"{doc_id}.json", **common
        )
        link = ProjectDocumentLink(
            project_id=doc.project_id,
            document_type="uploaded",
            document_id=doc_id,
            attached_by=doc.user_id,
            is_enabled=False,
        )
        mapping = StructuredDocumentMapping(
            document_id=doc_id,
            snapshot_id=snapshot_id,
            user_id=doc.user_id,
            project_id=doc.project_id,
            source_kind=document.kind,
            source_id=key,
        )
        records.append((asset, doc, link, mapping))
    return records


@dataclass(frozen=True)
class StoredSnapshot:
    snapshot_id: str
    receipt: dict
    documents: dict[str, dict]


def _read(
    request, db, storage, *, snapshot_id=None, document_id=None, admission_key=None
):
    owner = authenticated_owner(request)
    with db.get_session() as session:
        query = session.query(StructuredSnapshot).filter(
            StructuredSnapshot.user_id == owner
        )
        if document_id is not None:
            query = query.join(
                StructuredDocumentMapping,
                StructuredDocumentMapping.snapshot_id == StructuredSnapshot.id,
            ).filter(StructuredDocumentMapping.document_id == document_id)
        elif admission_key is not None:
            query = query.filter(StructuredSnapshot.admission_key == admission_key)
        else:
            query = query.filter(StructuredSnapshot.id == snapshot_id)
        snapshot = query.one_or_none()
        if snapshot is None:
            raise PermissionError("Structured content unavailable")
        require_project(session, owner, snapshot.project_id)
        docs = (
            session.query(UploadedDocument, MediaAsset, StructuredDocumentMapping)
            .join(MediaAsset, MediaAsset.id == UploadedDocument.asset_id)
            .join(
                StructuredDocumentMapping,
                StructuredDocumentMapping.document_id == UploadedDocument.id,
            )
            .filter(
                StructuredDocumentMapping.snapshot_id == snapshot.id,
                UploadedDocument.user_id == owner,
                UploadedDocument.project_id == snapshot.project_id,
                MediaAsset.user_id == owner,
                MediaAsset.project_id == snapshot.project_id,
                UploadedDocument.deleted_at.is_(None),
                MediaAsset.deleted_at.is_(None),
            )
        )
        if document_id is not None:
            docs = docs.filter(UploadedDocument.id == document_id)
        rows = docs.with_for_update(read=True).all()
        if len(rows) != (1 if document_id else snapshot.document_count):
            raise PermissionError("Structured content unavailable")
        bodies = {}
        for doc, asset, mapping in rows:
            path = f"documents/structured/{UUID(asset.id)}.json"
            if (
                doc.src_url != path
                or asset.src_url != path
                or asset.provenance != "imported"
                or asset.media_kind != "document"
                or doc.mime_type != MIME
                or asset.mime_type != MIME
            ):
                raise ValueError("Invalid structured body binding")
            data = storage.download_file(path)
            if (
                len(data) != doc.filesize
                or len(data) != asset.filesize
                or compute_content_hash(data) != asset.content_hash
            ):
                raise IOError("Stored structured body failed verification")
            body = json.loads(data)
            if (
                body["format_version"] != 1
                or body["snapshot_id"] != snapshot.id
                or body["document_id"] != doc.id
                or body["document"]["source_id"] != mapping.source_id
                or body["document"]["kind"] != mapping.source_kind
            ):
                raise ValueError("Invalid structured document identity")
            bodies[doc.id] = body
        if document_id is not None:
            return bodies[document_id]
        return StoredSnapshot(snapshot.id, snapshot.receipt, bodies)


def read_snapshot(request, db, snapshot_id: str, *, storage=None) -> StoredSnapshot:
    return _read(
        request, db, storage or create_storage_from_env(), snapshot_id=snapshot_id
    )


def read_admission(request, db, admission_key: str, *, storage=None) -> StoredSnapshot:
    """Reconcile a lost acknowledgment without issuing another source read or write."""
    validate_admission_key(admission_key)
    return _read(
        request, db, storage or create_storage_from_env(), admission_key=admission_key
    )


def read_document(request, db, document_id: str, *, storage=None) -> dict:
    return _read(
        request, db, storage or create_storage_from_env(), document_id=document_id
    )


def validate_admission_key(admission_key: str) -> None:
    if (
        not isinstance(admission_key, str)
        or not admission_key.strip()
        or len(admission_key) > 128
    ):
        raise ValueError("A bounded admission key is required")


def _existing_snapshot(session, owner, admission_key, fingerprint):
    existing = (
        session.query(StructuredSnapshot)
        .filter_by(user_id=owner, admission_key=admission_key)
        .one_or_none()
    )
    if existing is None:
        return None
    if existing.fingerprint != fingerprint:
        raise ValueError("Conflicting structured snapshot admission")
    return existing.id


def _persist_acquired(
    request,
    db,
    admission_key: str,
    capture: AcquiredContent,
    storage: StorageManager,
    *,
    on_created=None,
):
    """Private trusted handoff from the request's explicit import operation."""
    validate_admission_key(admission_key)
    owner = authenticated_owner(request)
    if owner != capture.account_id:
        raise PermissionError("Acquisition account changed")
    receipt = _receipt(capture)
    fingerprint = _fingerprint(receipt, capture.normalized)
    snapshot_id = str(uuid4())
    staged_keys = []
    may_have_committed = False
    try:
        with db.get_session() as session:
            require_project(session, owner, capture.selection.project_id)
            existing_id = _existing_snapshot(session, owner, admission_key, fingerprint)
        if existing_id is not None:
            # Replays need no free space for a second staging attempt.
            return read_snapshot(request, db, existing_id, storage=storage)
        records = _stage(storage, staged_keys, capture, snapshot_id, receipt)
        with db.get_session() as session:
            if authenticated_owner(request) != owner:
                raise PermissionError("Publishing account changed")
            # Serialize claims across destinations for this account; never hold
            # the lock during remote reads or staging of bytes.
            session.query(User.id).filter_by(id=owner).with_for_update().one()
            require_project(session, owner, capture.selection.project_id, lock=True)
            existing_id = _existing_snapshot(session, owner, admission_key, fingerprint)
            if existing_id is not None:
                snapshot_id = existing_id
            else:
                session.add(
                    StructuredSnapshot(
                        id=snapshot_id,
                        user_id=owner,
                        project_id=capture.selection.project_id,
                        admission_key=admission_key,
                        fingerprint=fingerprint,
                        document_count=len(records),
                        receipt=receipt,
                    )
                )
                session.flush()
                # Explicit FK order, with no intermediate commit.
                for family in zip(*records):
                    session.add_all(family)
                    session.flush()
                may_have_committed = True
                try:
                    session.commit()
                except Exception as exc:
                    raise PublishedSnapshotError(snapshot_id) from exc
    finally:
        if not may_have_committed:
            for path in staged_keys:
                try:
                    storage.delete_file(path)
                except Exception:
                    logger.warning("Unpublished structured body awaits cleanup")
    try:
        verified = read_snapshot(request, db, snapshot_id, storage=storage)
        if may_have_committed and on_created is not None:
            on_created(verified.snapshot_id)
        return verified
    except PermissionError:
        raise
    except Exception as exc:
        raise PublishedSnapshotError(snapshot_id) from exc
