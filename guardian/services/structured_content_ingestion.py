"""Internal structured acquisition and explicitly admitted snapshot persistence."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
from typing import Any

from fastapi import Request, routing

from guardian.connections.notion import (
    acquisition,
    attachments,
    credentials,
    normalization,
)
from guardian.protocol_tokens import (
    AttachmentCustodyReason as Reason,
    AttachmentCustodyState as State,
)
from guardian.services import structured_attachment_store as custody
from guardian.core.storage import StorageError, create_storage_from_env
from guardian.services import structured_content_store as store
from guardian.services.structured_content import NormalizedContent


@dataclass(frozen=True)
class NotionSelection:
    """Each selected root includes its containment descendants and record bodies."""

    project_id: int
    namespace: str
    roots: tuple[acquisition.Root, ...]

    def __post_init__(self):
        if (
            type(self.project_id) is not int
            or self.project_id <= 0
            or not isinstance(self.namespace, str)
            or not self.namespace.strip()
        ):
            raise ValueError("A destination Project and logical source are required")
        if (
            not isinstance(self.roots, tuple)
            or not 0 < len(self.roots) <= 500
            or not all(isinstance(root, acquisition.Root) for root in self.roots)
        ):
            raise ValueError("An explicit bounded root selection is required")


@dataclass(frozen=True)
class AcquiredContent:
    account_id: str
    selection: NotionSelection
    source_workspace_id: str | None
    started_at: str
    finished_at: str
    coverage: acquisition.Coverage
    normalized: NormalizedContent | None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _authorized_account(request: Request, db: Any, project_id: int) -> str:
    owner = store.authenticated_owner(request)
    _require_operation(request)
    with db.get_session() as session:
        store.require_project(session, owner, project_id)
    return owner


def _require_operation(request):
    # Use the actual mounted operation and launch posture, including flag and
    # beta-core quarantine. Setup-only access cannot satisfy this check.
    manifest = getattr(request.app.state, "supported_profile_manifest", None)
    if manifest is not None and not manifest.allows_route("notion_knowledge"):
        raise PermissionError("Notion reads are unavailable in this profile")
    iter_routes = getattr(routing, "iter_route_contexts", iter)
    if not any(
        getattr(route, "operation_id", None) == "notion_content_read"
        for route in iter_routes(request.app.routes)
    ):
        raise PermissionError("Notion read operation is unavailable")


def acquire_notion_content(
    request: Request,
    db: Any,
    selection: NotionSelection,
    *,
    limits: acquisition.Limits = acquisition.Limits(),
) -> AcquiredContent:
    result, _, _ = _acquire(request, db, selection, limits, retain_files=False)
    return result


def _acquire(request, db, selection, limits, *, retain_files):
    started = _now()
    owner = _authorized_account(request, db, selection.project_id)
    connection = credentials.AcquisitionConnection(db, owner)
    connection.token()

    def authorize() -> str:
        if _authorized_account(request, db, selection.project_id) != owner:
            raise PermissionError("Acquisition account changed")
        return connection.token()

    capture = acquisition.acquire(selection.roots, authorize, limits)
    normalized = None
    try:
        normalized = normalization.normalize(
            namespace=selection.namespace,
            acquired_at=started,
            objects=list(capture.objects.values()),
            children=capture.children,
            records=capture.records,
        )
    except (KeyError, ValueError, TypeError, AttributeError, RecursionError):
        # G1 rejects contradictory or malformed input. Never claim a complete
        # capture or expose an unresolved raw response as the native result.
        capture.coverage.normalization_failed = True
    authorize()
    capture.coverage.finish()
    result = AcquiredContent(
        account_id=owner,
        selection=selection,
        source_workspace_id=connection.workspace_id,
        started_at=started,
        finished_at=_now(),
        coverage=capture.coverage,
        normalized=normalized,
    )
    return (
        result,
        connection,
        (
            attachments.candidates(capture)
            if retain_files and normalized is not None
            else {}
        ),
    )


def persist_selected_notion_content(
    request: Request,
    db: Any,
    selection: NotionSelection,
    admission_key: str,
    *,
    limits=acquisition.Limits(),
    storage=None,
):
    """Internal explicit import. G3 portability gates any future user entry point."""
    store.validate_admission_key(admission_key)
    capture = acquire_notion_content(request, db, selection, limits=limits)
    return _persist(request, db, capture, admission_key, storage)


def _persist(request, db, capture, admission_key, storage, on_created=None):
    # Revision strings and property IDs are observed outside the G1 body
    # sanitizer. Decline unsafe lineage instead of storing a signed locator.
    metadata = [admission_key, capture.selection.namespace, capture.source_workspace_id]
    for revision in capture.coverage.revisions:
        metadata.extend((revision.revision, revision.last_edited_time))
    metadata.extend(read.source.property_id for read in capture.coverage.reads)
    if any(
        isinstance(value, str) and normalization._secret_url(value)
        for value in metadata
    ):
        raise ValueError("Credential-bearing snapshot lineage")
    return store._persist_acquired(
        request,
        db,
        admission_key,
        capture,
        storage or create_storage_from_env(),
        on_created=on_created,
    )


@contextmanager
def admit_notion_attachments(
    request, db, selection, admission_key, *, limits=acquisition.Limits(), storage=None
):
    """Internal explicit admission. Call acquire(document_id, native_path) for each selected file."""
    store.validate_admission_key(admission_key)
    storage = storage or create_storage_from_env()
    capture, connection, files = _acquire(
        request, db, selection, limits, retain_files=True
    )
    created = []
    snapshot = _persist(request, db, capture, admission_key, storage, created.append)
    budget = attachments.Budget()
    active = True

    def acquire(document_id, path):
        if not active:
            raise PermissionError("Attachment admission expired")
        budget.begin()
        occurrence = custody.Occurrence(snapshot.snapshot_id, document_id, path)
        authority = custody._authority(request, db, storage, occurrence)
        if (authority.owner, authority.project_id) != (
            capture.account_id,
            selection.project_id,
        ):
            raise PermissionError("Attachment unavailable")

        def check(session):
            _require_operation(request)
            connection.require_current(session)

        def authorize():
            budget.remaining()
            # Source refresh happens outside the publication transaction.
            with db.get_session() as session:
                custody._locked(session, request, occurrence, authority)
                _require_operation(request)
            token = connection.token()
            with db.get_session() as session:
                custody._locked(session, request, occurrence, authority)
                check(session)
            return token

        candidate = files.get((authority.source_id, path)) if created else None
        evidence = {}
        try:
            with db.get_session() as session:
                custody._locked(session, request, occurrence, authority)
                check(session)
            if candidate is None:
                raise attachments.Refusal(Reason.CONTINUITY, State.UNAVAILABLE)
            with TemporaryDirectory() as temp:
                original = Path(temp) / "original"
                facts = attachments.acquire(candidate, original, authorize, budget)
                evidence = candidate.evidence()

                def publish_check(session):
                    budget.remaining()
                    check(session)

                try:
                    return custody.publish(
                        request,
                        db,
                        storage,
                        occurrence,
                        authority,
                        publish_check,
                        evidence,
                        original,
                        facts,
                    )
                except PermissionError:
                    raise
                except (OSError, StorageError):
                    raise attachments.Refusal(Reason.STORAGE, retryable=True) from None
        except attachments.Refusal as exc:
            if candidate is not None:
                try:
                    evidence = candidate.evidence()
                except attachments.Refusal:
                    pass
            result = custody.record_failure(
                request,
                db,
                occurrence,
                authority,
                check,
                exc.state,
                exc.reason,
                exc.retryable,
                evidence,
            )
            if result.state == State.VERIFIED:
                custody.read_attachment(request, db, storage, occurrence)
            return result

    try:
        yield snapshot, acquire
    finally:
        active = False
        files.clear()
