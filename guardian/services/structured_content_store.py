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


def _stage(
    storage,
    staged_keys,
    capture,
    snapshot_id,
    receipt,
    *,
    stage_storage=None,
    staging_prefix=None,
    document_ids=None,
    body_asset_ids=None,
    attachment_bindings=None,
):
    normalized = capture.normalized
    _validate_hierarchy(normalized.documents)
    evidence = _document_evidence(normalized)
    ids = document_ids or {k: str(uuid4()) for k in normalized.documents}
    body_asset_ids = body_asset_ids or {k: str(uuid4()) for k in normalized.documents}
    if set(ids) != set(normalized.documents) or set(body_asset_ids) != set(
        normalized.documents
    ):
        raise ValueError("Invalid staged structured document identities")
    private_storage = stage_storage or storage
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
        native_document = _native_value(document, ids)
        if attachment_bindings:
            from guardian.services import structured_attachment_store as custody

            for path, occurrence in custody.occurrences(native_document):
                result = attachment_bindings.get((key, path))
                if result is None:
                    continue
                verified = result.get("state") == "verified"
                occurrence["asset_id"] = result.get("asset_id") if verified else None
                occurrence["bytes_acquired"] = verified
        data = _bytes(
            dict(
                format_version=1,
                snapshot_id=snapshot_id,
                document_id=doc_id,
                coverage=flags,
                document=native_document,
                evidence=evidence[key],
            )
        )
        asset_id = body_asset_ids[key]
        # Store the relative provider key. The generic signed-media endpoint
        # requires an exact /media/ row locator and cannot bypass our reader.
        path = f"documents/structured/{asset_id}.json"
        stage_path = (
            f"{staging_prefix}/bodies/{asset_id}.json"
            if stage_storage is not None and staging_prefix
            else path
        )
        staged_keys.append(stage_path)
        private_storage.upload_file(data, stage_path, MIME)
        if private_storage.download_file(stage_path) != data:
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
        return _verified_bodies(
            session, storage, owner, query.one_or_none(), document_id
        )


def _verified_bodies(session, storage, owner, snapshot, document_id):
    """Shared read under a Guardian-resolved principal, never a source assertion."""
    if snapshot is None or snapshot.user_id != owner:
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


def _verify_storage_object(storage, key, digest, size):
    import hashlib
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as temp:
        path = Path(temp) / "object"
        storage.download_to_path(key, path)
        with path.open("rb") as stream:
            if (
                path.stat().st_size != size
                or hashlib.file_digest(stream, "sha256").hexdigest() != digest
            ):
                raise OSError("Structured import stage failed integrity verification")


def _copy_verified_object(
    source, destination, source_key, target_key, digest, size, mime
):
    import hashlib
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as temp:
        path = Path(temp) / "source"
        source.download_to_path(source_key, path)
        with path.open("rb") as stream:
            if (
                path.stat().st_size != size
                or hashlib.file_digest(stream, "sha256").hexdigest() != digest
            ):
                raise OSError("Structured import stage failed integrity verification")
        with path.open("rb") as stream:
            destination.upload_stream(stream, target_key, mime)
        copied = Path(temp) / "published-copy"
        destination.download_to_path(target_key, copied)
        with copied.open("rb") as stream:
            if (
                copied.stat().st_size != size
                or hashlib.file_digest(stream, "sha256").hexdigest() != digest
            ):
                raise OSError("Published structured import bytes failed verification")


def _worker_binding(session, job, attempt_generation, app, connection):
    from guardian.connections.notion.credentials import AcquisitionConnection
    from guardian.core.project_ownership import classify_project_ownership
    from guardian.protocol_tokens import AccountImportStatus

    if job is None or job.source_system != "notion" or not job.structured_admission_key:
        raise PermissionError("Structured import is unavailable")
    if job.status != AccountImportStatus.RUNNING.value:
        raise PermissionError("Structured import attempt is no longer active")
    intent = dict((job.checkpoint or {}).get("structured_content") or {})
    if (
        intent.get("cancel_requested") is True
        or intent.get("attempt_generation") != attempt_generation
    ):
        raise PermissionError("Structured import attempt is no longer authorized")
    stage = intent.get("staging")
    if not isinstance(stage, dict) or stage.get("state") != "staged":
        raise PermissionError("Structured import staging is incomplete")
    selection = intent.get("selection")
    if not isinstance(selection, dict):
        raise PermissionError("Structured import selection is unavailable")
    selection_hash = compute_content_hash(_bytes(selection))
    if (
        stage.get("selection_fingerprint") != selection_hash
        or stage.get("project_id") != selection.get("project_id")
        or stage.get("namespace") != selection.get("namespace")
        or stage.get("admission_key_hash")
        != compute_content_hash(job.structured_admission_key.encode("utf-8"))
        or intent.get("capture_fingerprint") != stage.get("fingerprint")
    ):
        raise PermissionError("Structured import staging does not match admission")
    if connection is None:
        connection = AcquisitionConnection(None, job.user_id)
    connection.require_current(session)
    if connection.continuity_fingerprint() != stage.get("connection_fingerprint"):
        raise PermissionError("Notion logical Connection changed")
    project = require_project(session, job.user_id, stage["project_id"], lock=True)
    if classify_project_ownership(project).has_authority_conflict:
        raise PermissionError("Destination Project unavailable")
    from guardian.services.structured_content_ingestion import _require_operation_app

    _require_operation_app(app)
    return intent, stage


def publish_staged_worker_import(
    *,
    db,
    job_id,
    attempt_generation,
    app,
    stage_storage,
    storage,
):
    """Publish private staged bodies, custody, receipt and job outcome atomically."""
    from collections import Counter

    from guardian.connections.notion.credentials import AcquisitionConnection
    from guardian.core.storage import create_storage_from_env
    from guardian.db.models import (
        MediaAsset,
        OpenAIAccountImportJob,
        ProjectDocumentLink,
        StructuredDocumentMapping,
        StructuredSnapshot,
        UploadedDocument,
        User,
    )
    from guardian.protocol_tokens import (
        AccountImportStatus,
        AttachmentCustodyReason,
        AttachmentCustodyState,
    )
    from guardian.services import structured_attachment_store as custody
    from guardian.services.media_identity import build_deterministic_id

    storage = storage or create_storage_from_env()
    with db.get_session() as session:
        job = (
            session.query(OpenAIAccountImportJob)
            .filter_by(id=str(job_id), source_system="notion")
            .with_for_update(read=True)
            .one_or_none()
        )
        if job is None:
            raise PermissionError("Structured import is unavailable")
        if job.status in {
            AccountImportStatus.COMPLETED.value,
            AccountImportStatus.COMPLETED_WITH_WARNINGS.value,
        }:
            intent = dict((job.checkpoint or {}).get("structured_content") or {})
            return dict(intent.get("publication") or {})
        owner = job.user_id
        admission_key = job.structured_admission_key
        connection = AcquisitionConnection(db, owner)
        connection.token()
        connection_fingerprint = connection.continuity_fingerprint()
        intent, stage = _worker_binding(
            session, job, attempt_generation, app, connection
        )
        if connection_fingerprint != stage.get("connection_fingerprint"):
            raise PermissionError("Notion logical Connection changed")
        project_id = int(stage["project_id"])
        snapshot_id = str(stage["snapshot_id"])
        fingerprint = str(stage["fingerprint"])
        receipt = dict(stage.get("receipt") or {})
        body_files = list(stage.get("body_files") or [])
        attachment_outcomes = list(stage.get("attachment_outcomes") or [])
        if not body_files or receipt.get("account_id") != owner:
            raise ValueError("Structured import staging is incomplete")
        if receipt.get("project_id") != project_id or receipt.get(
            "namespace"
        ) != stage.get("namespace"):
            raise ValueError("Structured import provenance does not match staging")
        session.query(User.id).filter_by(id=owner).with_for_update().one()
        job = (
            session.query(OpenAIAccountImportJob)
            .filter_by(id=str(job_id), source_system="notion", user_id=owner)
            .populate_existing()
            .with_for_update()
            .one_or_none()
        )
        intent, stage = _worker_binding(
            session, job, attempt_generation, app, connection
        )

    # Validate the complete staged manifest and source relationships before any
    # canonical storage write. Provider requests have already ended.
    if len({item.get("document_id") for item in body_files}) != len(body_files):
        raise ValueError("Duplicate staged document identity")
    if len({item.get("source_id") for item in body_files}) != len(body_files):
        raise ValueError("Duplicate staged source identity")
    bodies = {}
    expected_occurrences = set()
    for item in body_files:
        key = item.get("staging_key")
        if not isinstance(key, str) or not key.startswith(
            f"structured-imports/{job_id}/private-v1/bodies/"
        ):
            raise ValueError("Invalid staged body locator")
        _verify_storage_object(stage_storage, key, item["sha256"], item["size"])
        data = stage_storage.download_file(key)
        body = json.loads(data)
        if (
            body.get("snapshot_id") != snapshot_id
            or body.get("document_id") != item.get("document_id")
            or body.get("document", {}).get("source_id") != item.get("source_id")
            or body.get("document", {}).get("kind") != item.get("source_kind")
        ):
            raise ValueError("Staged body identity mismatch")
        for path, occurrence in custody.occurrences(body["document"]):
            expected_occurrences.add((item["source_id"], path))
        bodies[item["document_id"]] = (item, data, body)
    indexed_outcomes = {}
    for item in attachment_outcomes:
        key = (item.get("source_id"), tuple(item.get("path") or ()))
        if not key[1] or key in indexed_outcomes:
            raise ValueError("Invalid staged attachment occurrence identity")
        indexed_outcomes[key] = item
    if set(indexed_outcomes) != expected_occurrences:
        raise ValueError("Staged attachment outcomes do not match native occurrences")

    document_asset_keys = {}
    for item, data, _body in bodies.values():
        target = f"documents/structured/{item['asset_id']}.json"
        document_asset_keys[target] = item["asset_id"]
    new_asset_keys = {}
    for outcome in attachment_outcomes:
        if outcome.get("state") != AttachmentCustodyState.VERIFIED.value:
            if outcome.get("asset_id") is not None or outcome.get("staging_key"):
                raise ValueError("Incomplete attachment cannot name a staged asset")
            continue
        if not outcome.get("asset_id") or not outcome.get("staging_key"):
            raise ValueError("Verified attachment lacks its staged binary")
        if outcome.get("reuse_existing") is True:
            _verify_storage_object(
                stage_storage,
                outcome["staging_key"],
                outcome["sha256"],
                outcome["size"],
            )
            continue
        target = f"documents/structured/attachments/{outcome['asset_id']}"
        if outcome["asset_id"] in new_asset_keys:
            if new_asset_keys[outcome["asset_id"]][2:] != (
                outcome["sha256"],
                outcome["size"],
                outcome["mime_type"],
            ):
                raise ValueError("Conflicting staged binary identity")
            continue
        new_asset_keys[outcome["asset_id"]] = (
            outcome["staging_key"],
            target,
            outcome["sha256"],
            outcome["size"],
            outcome["mime_type"],
        )

    owned_public_keys = set(document_asset_keys) | {
        value[1] for value in new_asset_keys.values()
    }
    committed = False
    try:
        try:
            for target, asset_id in document_asset_keys.items():
                item = next(
                    value[0]
                    for value in bodies.values()
                    if value[0]["asset_id"] == asset_id
                )
                _copy_verified_object(
                    stage_storage,
                    storage,
                    item["staging_key"],
                    target,
                    item["sha256"],
                    item["size"],
                    MIME,
                )
            for staging_key, target, digest, size, mime in new_asset_keys.values():
                _copy_verified_object(
                    stage_storage,
                    storage,
                    staging_key,
                    target,
                    digest,
                    size,
                    mime,
                )
        except Exception:
            _delete_unreferenced(storage, db, owned_public_keys)
            raise
        with db.get_session() as session:
            job = (
                session.query(OpenAIAccountImportJob)
                .filter_by(id=str(job_id), source_system="notion")
                .one_or_none()
            )
            if job is None:
                raise PermissionError("Structured import is unavailable")
            owner = job.user_id
            session.query(User.id).filter_by(id=owner).with_for_update().one()
            job = (
                session.query(OpenAIAccountImportJob)
                .filter_by(id=str(job_id), source_system="notion", user_id=owner)
                .populate_existing()
                .with_for_update()
                .one_or_none()
            )
            intent, stage = _worker_binding(
                session,
                job,
                attempt_generation,
                app,
                connection,
            )
            require_project(session, owner, project_id, lock=True)
            existing_id = _existing_snapshot(session, owner, admission_key, fingerprint)
            if existing_id is not None and existing_id != snapshot_id:
                raise ValueError(
                    "Admission already published under a different snapshot identity"
                )
            if existing_id is None:
                session.add(
                    StructuredSnapshot(
                        id=snapshot_id,
                        user_id=owner,
                        project_id=project_id,
                        admission_key=admission_key,
                        fingerprint=fingerprint,
                        document_count=len(body_files),
                        receipt={
                            **receipt,
                            "attachment_outcomes": [
                                {
                                    k: v
                                    for k, v in item.items()
                                    if k not in ("staging_key", "reuse_existing")
                                }
                                for item in attachment_outcomes
                            ],
                        },
                    )
                )
                session.flush()
                for item, data, body in bodies.values():
                    body_asset_id = item["asset_id"]
                    path = f"documents/structured/{body_asset_id}.json"
                    common = {
                        "user_id": owner,
                        "project_id": project_id,
                        "src_url": path,
                        "filesize": item["size"],
                        "mime_type": MIME,
                        "source_tag": "imported",
                    }
                    session.add(
                        MediaAsset(
                            id=body_asset_id,
                            **common,
                            media_kind="document",
                            provenance="imported",
                            content_hash=item["sha256"],
                            deterministic_id=item["deterministic_id"],
                            normalized_slug=item["normalized_slug"],
                            system_name=f"{body_asset_id}.json",
                            storage_prefix="documents/structured/",
                        )
                    )
                    session.add(
                        UploadedDocument(
                            id=item["document_id"],
                            asset_id=body_asset_id,
                            filename=f"{item['document_id']}.json",
                            **common,
                        )
                    )
                    session.add(
                        ProjectDocumentLink(
                            project_id=project_id,
                            document_type="uploaded",
                            document_id=item["document_id"],
                            attached_by=owner,
                            is_enabled=False,
                        )
                    )
                session.flush()
                for item, _data, _body in bodies.values():
                    session.add(
                        StructuredDocumentMapping(
                            document_id=item["document_id"],
                            snapshot_id=snapshot_id,
                            user_id=owner,
                            project_id=project_id,
                            source_kind=item["source_kind"],
                            source_id=item["source_id"],
                        )
                    )
                session.flush()
                assets_by_id = {}
                for outcome in attachment_outcomes:
                    if outcome.get("state") != AttachmentCustodyState.VERIFIED.value:
                        continue
                    asset_id = outcome["asset_id"]
                    if asset_id not in assets_by_id:
                        if outcome.get("reuse_existing") is True:
                            asset = (
                                session.query(MediaAsset)
                                .filter_by(
                                    id=asset_id,
                                    user_id=owner,
                                    project_id=project_id,
                                    provenance="imported",
                                    content_hash=outcome["sha256"],
                                    deleted_at=None,
                                )
                                .with_for_update(read=True)
                                .one_or_none()
                            )
                            if (
                                asset is None
                                or asset.filesize != outcome["size"]
                                or asset.mime_type != outcome["mime_type"]
                            ):
                                raise PermissionError(
                                    "Deduplicated attachment is no longer available"
                                )
                            custody._binary(
                                asset,
                                custody.Authority(
                                    owner, project_id, outcome["source_id"], ""
                                ),
                            )
                        else:
                            target = f"documents/structured/attachments/{asset_id}"
                            session.add(
                                MediaAsset(
                                    id=asset_id,
                                    user_id=owner,
                                    project_id=project_id,
                                    media_kind=custody._kind(outcome["mime_type"]),
                                    provenance="imported",
                                    source_tag="imported",
                                    content_hash=outcome["sha256"],
                                    deterministic_id=build_deterministic_id(
                                        outcome["sha256"], utcnow()
                                    ),
                                    normalized_slug="attachment",
                                    system_name=asset_id,
                                    storage_prefix=custody.PREFIX,
                                    src_url=target,
                                    mime_type=outcome["mime_type"],
                                    filesize=outcome["size"],
                                )
                            )
                            asset = None
                        assets_by_id[asset_id] = asset
                session.flush()
                for outcome in attachment_outcomes:
                    source_id = outcome["source_id"]
                    doc_id = stage["document_ids"][source_id]
                    occurrence_path = tuple(outcome["path"])
                    occurrence = custody.Occurrence(
                        snapshot_id, doc_id, occurrence_path
                    )
                    state = AttachmentCustodyState(outcome["state"])
                    reason = (
                        AttachmentCustodyReason(outcome["reason"])
                        if outcome.get("reason")
                        else None
                    )
                    native_occurrences = dict(
                        custody.occurrences(bodies[doc_id][2]["document"])
                    )
                    native = native_occurrences.get(occurrence_path)
                    if native is None or (
                        native.get("asset_id")
                        != (
                            outcome.get("asset_id")
                            if state == AttachmentCustodyState.VERIFIED
                            else None
                        )
                    ):
                        raise ValueError("Attachment body binding is inconsistent")
                    row = custody._new_row(
                        occurrence,
                        custody.Authority(owner, project_id, source_id, ""),
                    )
                    row.state = state.value
                    row.reason = reason.value if reason else None
                    row.retryable = bool(outcome.get("retryable"))
                    row.asset_id = (
                        outcome["asset_id"]
                        if state == AttachmentCustodyState.VERIFIED
                        else None
                    )
                    row.verified_at = (
                        utcnow() if state == AttachmentCustodyState.VERIFIED else None
                    )
                    row.source_evidence = dict(outcome.get("source_evidence") or {})
                    session.add(row)
                session.flush()
            warning_count = sum(
                1
                for item in attachment_outcomes
                if item.get("state") != AttachmentCustodyState.VERIFIED.value
            )
            if not receipt["coverage"].get("capture_complete", False):
                warning_count += 1
            status = (
                AccountImportStatus.COMPLETED_WITH_WARNINGS.value
                if warning_count
                else AccountImportStatus.COMPLETED.value
            )
            checkpoint = dict(job.checkpoint or {})
            current_intent = dict(checkpoint.get("structured_content") or {})
            stage_outcome = {
                "snapshot_id": snapshot_id,
                "fingerprint": fingerprint,
                "document_count": len(body_files),
                "attachment_counts": dict(
                    Counter(item["state"] for item in attachment_outcomes)
                ),
                "traversal_complete": bool(
                    receipt["coverage"].get("traversal_complete")
                ),
                "normalization_complete": True,
                "source_consistency": receipt["coverage"].get("point_in_time_verified"),
                "persistence_complete": True,
                "custody_complete": all(
                    item.get("state") == AttachmentCustodyState.VERIFIED.value
                    for item in attachment_outcomes
                ),
                "status": status,
            }
            stage["state"] = "published"
            current_intent["staging"] = stage
            current_intent["publication"] = stage_outcome
            checkpoint["structured_content"] = current_intent
            job.checkpoint = checkpoint
            job.status = status
            job.warning_count = warning_count
            job.completed_at = utcnow()
            job.updated_at = job.completed_at
            session.flush()
            try:
                session.commit()
                committed = True
            except Exception as exc:
                session.rollback()
                if _worker_publication_committed(
                    db, job_id, owner, snapshot_id, fingerprint
                ):
                    committed = True
                else:
                    raise PublishedSnapshotError(snapshot_id) from exc
    finally:
        if not committed:
            _delete_unreferenced(storage, db, owned_public_keys)

    # A successful commit is reconciled from the durable job and rows before
    # private attempt-owned staging is retired.
    with db.get_session() as session:
        job = session.query(OpenAIAccountImportJob).filter_by(id=str(job_id)).one()
        intent = dict((job.checkpoint or {}).get("structured_content") or {})
        result = dict(intent.get("publication") or {})
        published_id = result.get("snapshot_id")
        published = (
            session.query(StructuredSnapshot)
            .filter_by(id=published_id, user_id=job.user_id)
            .one_or_none()
        )
        if (
            job.status
            not in {
                AccountImportStatus.COMPLETED.value,
                AccountImportStatus.COMPLETED_WITH_WARNINGS.value,
            }
            or published is None
            or published.fingerprint != result.get("fingerprint")
        ):
            raise PublishedSnapshotError(str(published_id or snapshot_id))
    for item in list(stage.get("body_files") or []) + list(
        stage.get("attachment_outcomes") or []
    ):
        key = item.get("staging_key")
        if key:
            try:
                stage_storage.delete_file(key)
            # Cleanup failure must not mask a committed publication.
            except Exception:  # noqa: BLE001
                logger.warning("Published private structured stage awaits cleanup")
    return result


def _delete_unreferenced(storage, db, keys):
    from guardian.db.models import MediaAsset, UploadedDocument

    for key in keys:
        try:
            with db.get_session() as session:
                referenced = (
                    session.query(UploadedDocument.id).filter_by(src_url=key).first()
                    or session.query(MediaAsset.id).filter_by(src_url=key).first()
                )
            if referenced is None:
                storage.delete_file(key)
        # Leave the object for later reconciliation if reference state is unclear.
        except Exception:  # noqa: BLE001
            logger.warning("Unreferenced structured import bytes await cleanup")


def _worker_publication_committed(db, job_id, owner, snapshot_id, fingerprint):
    from guardian.db.models import OpenAIAccountImportJob, StructuredSnapshot
    from guardian.protocol_tokens import AccountImportStatus

    with db.get_session() as session:
        job = (
            session.query(OpenAIAccountImportJob)
            .filter_by(id=str(job_id), user_id=owner, source_system="notion")
            .one_or_none()
        )
        snapshot = (
            session.query(StructuredSnapshot)
            .filter_by(id=snapshot_id, user_id=owner)
            .one_or_none()
        )
        return bool(
            job
            and job.status
            in {
                AccountImportStatus.COMPLETED.value,
                AccountImportStatus.COMPLETED_WITH_WARNINGS.value,
            }
            and snapshot
            and snapshot.fingerprint == fingerprint
        )
