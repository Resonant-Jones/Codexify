"""Current occurrence custody under Guardian document, Project and MediaAsset authority."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError

from guardian.db.models import (
    MediaAsset,
    StructuredAttachmentCustody as Custody,
    StructuredDocumentMapping,
    UploadedDocument,
    User,
)
from guardian.protocol_tokens import (
    AttachmentCustodyReason as Reason,
    AttachmentCustodyState as State,
)
from guardian.services import structured_content_store as documents
from guardian.services.media_identity import build_deterministic_id, utcnow

logger = logging.getLogger(__name__)
PREFIX = "documents/structured/attachments/"


def occurrences(document):
    """Enumerate only v1 native AssetOccurrence slots, never opaque evidence."""

    def blocks(items, prefix):
        for i, block in enumerate(items or ()):
            base = (*prefix, i)
            if block["kind"] in ("file", "image") and block["asset"] is not None:
                yield (*base, "asset"), block["asset"]
            yield from blocks(block.get("children"), (*base, "children"))

    yield from blocks(document["body"], ("body",))
    for key, cell in document["values"].items():
        if cell["kind"] == "files":
            for index, occurrence in enumerate(cell["value"] or ()):
                yield ("values", key, "value", index), occurrence


@dataclass(frozen=True)
class Occurrence:
    snapshot_id: str
    document_id: str
    path: tuple

    def __post_init__(self):
        if (
            type(self.path) is not tuple
            or not self.path
            or any(type(part) not in (int, str) for part in self.path)
        ):
            raise ValueError("Expected a typed occurrence path")

    @property
    def path_hash(self):
        return hashlib.sha256(documents._bytes(self.path)).hexdigest()


@dataclass(frozen=True)
class Current:
    state: State
    asset_id: str | None = None
    reason: Reason | None = None
    retryable: bool = False


def _current(row):
    if row is None:
        return Current(State.OUTSTANDING)
    return Current(
        State(row.state),
        row.asset_id,
        Reason(row.reason) if row.reason else None,
        row.retryable,
    )


@dataclass(frozen=True)
class Authority:
    owner: str
    project_id: int
    source_id: str
    body_hash: str


def _authority(request, db, storage, occurrence):
    body = documents.read_document(request, db, occurrence.document_id, storage=storage)
    if body["snapshot_id"] != occurrence.snapshot_id:
        raise PermissionError("Attachment unavailable")
    native = dict(occurrences(body["document"])).get(occurrence.path)
    if native is None or native["occurrence_path"] != list(occurrence.path):
        raise ValueError("Unknown native attachment occurrence")
    owner = documents.authenticated_owner(request)
    with db.get_session() as session:
        mapping = session.get(StructuredDocumentMapping, occurrence.document_id)
        if (
            mapping is None
            or mapping.user_id != owner
            or mapping.snapshot_id != occurrence.snapshot_id
        ):
            raise PermissionError("Attachment unavailable")
        return Authority(
            owner,
            mapping.project_id,
            mapping.source_id,
            hashlib.sha256(documents._bytes(body)).hexdigest(),
        )


def _locked(session, request, occurrence, authority, *, write=False):
    if documents.authenticated_owner(request) != authority.owner:
        raise PermissionError("Attachment unavailable")
    return _locked_for_owner(session, occurrence, authority, write=write)


def _locked_for_owner(session, occurrence, authority, *, write=False):
    # Match the account-before-Project lock order used by snapshot admission.
    if (
        session.query(User.id)
        .filter_by(id=authority.owner)
        .with_for_update(read=True)
        .one_or_none()
        is None
    ):
        raise PermissionError("Attachment unavailable")
    documents.require_project(
        session, authority.owner, authority.project_id, lock=write
    )
    pair = (
        session.query(UploadedDocument, MediaAsset)
        .join(MediaAsset, MediaAsset.id == UploadedDocument.asset_id)
        .join(
            StructuredDocumentMapping,
            StructuredDocumentMapping.document_id == UploadedDocument.id,
        )
        .filter(
            UploadedDocument.id == occurrence.document_id,
            UploadedDocument.user_id == authority.owner,
            UploadedDocument.project_id == authority.project_id,
            UploadedDocument.deleted_at.is_(None),
            MediaAsset.user_id == authority.owner,
            MediaAsset.project_id == authority.project_id,
            MediaAsset.deleted_at.is_(None),
            MediaAsset.content_hash == authority.body_hash,
            StructuredDocumentMapping.snapshot_id == occurrence.snapshot_id,
            StructuredDocumentMapping.user_id == authority.owner,
            StructuredDocumentMapping.project_id == authority.project_id,
            StructuredDocumentMapping.source_id == authority.source_id,
        )
        .with_for_update(read=True)
        .one_or_none()
    )
    if pair is None:
        raise PermissionError("Attachment unavailable")
    doc, asset = pair
    if (
        asset.src_url != f"documents/structured/{asset.id}.json"
        or doc.src_url != asset.src_url
        or doc.mime_type != documents.MIME
        or asset.mime_type != doc.mime_type
        or asset.provenance != "imported"
        or asset.media_kind != "document"
        or doc.filesize != asset.filesize
    ):
        raise PermissionError("Attachment unavailable")
    row = session.get(
        Custody,
        (occurrence.document_id, occurrence.path_hash),
        with_for_update={"read": not write},
    )
    if row and (
        documents._bytes(row.occurrence_path) != documents._bytes(occurrence.path)
        or row.user_id != authority.owner
        or row.project_id != authority.project_id
    ):
        raise PermissionError("Attachment unavailable")
    return row


def _kind(mime):
    return {"image/png": "image", "application/pdf": "document"}.get(mime)


@dataclass(frozen=True)
class Binary:
    ident: str
    key: str
    digest: str
    size: int
    mime: str


def _binary(asset, authority):
    if (
        asset is None
        or asset.deleted_at
        or asset.user_id != authority.owner
        or asset.project_id != authority.project_id
        or asset.provenance != "imported"
        or asset.thread_id is not None
        or asset.source_tag != "imported"
        or asset.system_name != asset.id
        or asset.storage_prefix != PREFIX
        or asset.src_url != f"{PREFIX}{UUID(asset.id)}"
        or _kind(asset.mime_type) != asset.media_kind
        or asset.filesize is None
        or not 0 < asset.filesize <= 16 * 1024 * 1024
    ):
        raise PermissionError("Attachment unavailable")
    return Binary(
        asset.id, asset.src_url, asset.content_hash, asset.filesize, asset.mime_type
    )


def _bound(session, row, authority):
    if row is None or row.state != State.VERIFIED:
        return None
    asset = (
        session.query(MediaAsset)
        .filter_by(id=row.asset_id)
        .with_for_update(read=True)
        .one_or_none()
    )
    return _binary(asset, authority)


def _verify_copy(storage, description, path):
    storage.download_to_path(description.key, path)
    with path.open("rb") as source:
        if (
            path.stat().st_size != description.size
            or hashlib.file_digest(source, "sha256").hexdigest() != description.digest
        ):
            raise IOError("Stored attachment failed verification")


def read_attachment(request, db, storage, occurrence):
    """Offline authenticated read. Never release bytes before the final current-scope check."""
    authority = _authority(request, db, storage, occurrence)

    def binding():
        with db.get_session() as session:
            return _bound(
                session, _locked(session, request, occurrence, authority), authority
            )

    description = binding()
    if description is None:
        raise LookupError("Verified attachment unavailable")
    with TemporaryDirectory() as temp:
        path = Path(temp) / "original"
        _verify_copy(storage, description, path)
        if binding() != description:
            raise PermissionError("Attachment unavailable")
        return path.read_bytes()


def projection(request, db, storage, snapshot_id):
    snapshot = documents.read_snapshot(request, db, snapshot_id, storage=storage)
    counts = {state.value: 0 for state in State}
    current = []
    for doc_id, body in snapshot.documents.items():
        authority = Authority(
            snapshot.receipt["account_id"],
            snapshot.receipt["project_id"],
            body["document"]["source_id"],
            hashlib.sha256(documents._bytes(body)).hexdigest(),
        )
        with db.get_session() as session:
            for path, _ in occurrences(body["document"]):
                occurrence = Occurrence(snapshot_id, doc_id, path)
                row = _locked(session, request, occurrence, authority)
                binary = _bound(session, row, authority)
                status = _current(row)
                current.append(
                    dict(
                        document_id=doc_id,
                        path=list(path),
                        state=status.state.value,
                        asset_id=status.asset_id,
                        reason=status.reason.value if status.reason else None,
                        retryable=status.retryable,
                        asserted=row.source_evidence if row else None,
                        verified=(
                            dict(
                                sha256=binary.digest,
                                size=binary.size,
                                mime_type=binary.mime,
                                at=row.verified_at.isoformat(),
                            )
                            if binary
                            else None
                        ),
                    )
                )
                counts[status.state.value] += 1
    coverage = snapshot.receipt["coverage"]
    return {
        "snapshot_id": snapshot_id,
        "occurrences": current,
        "counts": counts,
        "unknown_ranges": not coverage["capture_complete"],
        "incomplete_reads": [
            r["source"] for r in coverage["reads"] if not r["complete"]
        ],
    }


def _new_row(occurrence, authority):
    return Custody(
        document_id=occurrence.document_id,
        path_hash=occurrence.path_hash,
        occurrence_path=list(occurrence.path),
        project_id=authority.project_id,
        user_id=authority.owner,
    )


def record_failure(
    request, db, occurrence, authority, check, state, reason, retryable, evidence
):
    with db.get_session() as session:
        row = _locked(session, request, occurrence, authority, write=True)
        check(session)
        if _bound(session, row, authority):
            return _current(row)
        row = row or _new_row(occurrence, authority)
        row.state, row.reason, row.retryable = state.value, reason.value, retryable
        row.source_evidence = evidence
        session.add(row)
        result = _current(row)
        session.commit()
        return result


def _matching(session, authority, facts):
    asset = (
        session.query(MediaAsset)
        .filter_by(
            user_id=authority.owner,
            project_id=authority.project_id,
            provenance="imported",
            media_kind=_kind(facts.mime),
            content_hash=facts.digest,
            deleted_at=None,
        )
        .with_for_update(read=True)
        .one_or_none()
    )
    if asset is None:
        return None
    candidate = _binary(asset, authority)
    if (candidate.mime, candidate.size) != (facts.mime, facts.size):
        raise PermissionError("Attachment unavailable")
    return candidate


class CustodyConflict(ValueError):
    pass


class PublicationUncertain(RuntimeError):
    pass


def publish(
    request, db, storage, occurrence, authority, check, evidence, source, facts
):
    ident = str(uuid4())
    staged = Binary(ident, PREFIX + ident, facts.digest, facts.size, facts.mime)
    retain = False
    try:
        with TemporaryDirectory() as temp:
            verify = Path(temp) / "verify"
            with source.open("rb") as stream:
                storage.upload_stream(stream, staged.key, facts.mime)
            _verify_copy(storage, staged, verify)
            while True:
                with db.get_session() as session:
                    _locked(session, request, occurrence, authority)
                    candidate = _matching(session, authority, facts)
                if candidate:
                    _verify_copy(storage, candidate, verify)
                with db.get_session() as session:
                    row = _locked(session, request, occurrence, authority, write=True)
                    check(session)
                    winner = _bound(session, row, authority)
                    if winner and winner.digest != facts.digest:
                        raise CustodyConflict(
                            "Verified occurrence already binds different bytes"
                        )
                    if candidate != _matching(session, authority, facts):
                        # Another publisher won during storage verification.
                        continue
                    if winner and winner != candidate:
                        raise PermissionError("Attachment unavailable")
                    chosen = candidate or staged
                    if not candidate:
                        session.add(
                            MediaAsset(
                                id=ident,
                                user_id=authority.owner,
                                project_id=authority.project_id,
                                media_kind=_kind(facts.mime),
                                provenance="imported",
                                source_tag="imported",
                                content_hash=facts.digest,
                                deterministic_id=build_deterministic_id(
                                    facts.digest, utcnow()
                                ),
                                normalized_slug="attachment",
                                system_name=ident,
                                storage_prefix=PREFIX,
                                src_url=staged.key,
                                mime_type=facts.mime,
                                filesize=facts.size,
                            )
                        )
                        session.flush()
                    if not winner:
                        row = row or _new_row(occurrence, authority)
                        row.asset_id, row.verified_at = chosen.ident, utcnow()
                        row.state, row.retryable, row.reason = (
                            State.VERIFIED.value,
                            False,
                            None,
                        )
                        row.source_evidence = evidence
                        session.add(row)
                        session.flush()
                    retain = chosen == staged
                    try:
                        session.commit()
                    except Exception:
                        raise PublicationUncertain(
                            "Reconcile attachment publication"
                        ) from None
                    break
    except PublicationUncertain:
        # The DB might have committed. Only clean up after proving that this
        # private attempt did not publish its key. Never delete a winner.
        with db.get_session() as session:
            row = _locked(session, request, occurrence, authority, write=True)
            published = _bound(session, row, authority)
            retain = session.get(MediaAsset, ident) is not None
        if not published or published.digest != facts.digest:
            raise
        chosen = published
    except IntegrityError:
        # The existing project-wide identity index can reject an incompatible
        # asset outside the owner's reusable set. Never expose its metadata.
        raise PermissionError("Attachment unavailable") from None
    finally:
        if not retain:
            try:
                storage.delete_file(staged.key)
            except Exception:
                logger.warning("Unpublished private attachment awaits cleanup")
    data = read_attachment(request, db, storage, occurrence)
    if hashlib.sha256(data).hexdigest() != facts.digest:
        raise IOError("Published attachment failed verification")
    return Current(State.VERIFIED, chosen.ident)


def describe_occurrence(request, db, body, path):
    """Project current custody for one occurrence of an already verified body."""
    owner = documents.authenticated_owner(request)
    with db.get_session() as session:
        return _describe_for_owner(session, owner, body, path)


def _describe_for_owner(session, owner, body, path):
    occurrence = Occurrence(body["snapshot_id"], body["document_id"], path)
    mapping = session.get(StructuredDocumentMapping, occurrence.document_id)
    if mapping is None:
        raise PermissionError("Attachment unavailable")
    authority = Authority(
        owner,
        mapping.project_id,
        body["document"]["source_id"],
        hashlib.sha256(documents._bytes(body)).hexdigest(),
    )
    row = _locked_for_owner(session, occurrence, authority)
    binary = _bound(session, row, authority)
    return occurrence, _current(row).state.value, binary.mime if binary else None
