"""Internal structured acquisition and explicitly admitted snapshot persistence."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4

from fastapi import Request, routing
from sqlalchemy.exc import IntegrityError

from guardian.connections.notion import (
    acquisition,
    attachments,
    credentials,
    normalization,
)
from guardian.core.storage import StorageError, create_storage_from_env
from guardian.db import models as db_models
from guardian.protocol_tokens import AccountImportStatus
from guardian.protocol_tokens import (
    AttachmentCustodyReason as Reason,
)
from guardian.protocol_tokens import (
    AttachmentCustodyState as State,
)
from guardian.services import structured_attachment_store as custody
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
    _require_operation_app(request.app)


def _require_operation_app(app):
    manifest = getattr(app.state, "supported_profile_manifest", None)
    if manifest is not None and not manifest.allows_route("notion_knowledge"):
        raise PermissionError("Notion reads are unavailable in this profile")
    iter_routes = getattr(routing, "iter_route_contexts", iter)
    if not any(
        getattr(route, "operation_id", None) == "notion_content_read"
        for route in iter_routes(app.routes)
    ):
        raise PermissionError("Notion read operation is unavailable")


def _selection_payload(selection: NotionSelection) -> dict[str, Any]:
    return {
        "project_id": selection.project_id,
        "namespace": selection.namespace,
        "roots": [
            {"kind": root.kind, "object_id": root.object_id} for root in selection.roots
        ],
    }


def admit_notion_structured_import(
    request: Request,
    db: Any,
    selection: NotionSelection,
    admission_key: str,
) -> dict[str, Any]:
    """Persist one explicit selection on the existing durable import job."""
    store.validate_admission_key(admission_key)
    owner = _authorized_account(request, db, selection.project_id)
    connection = credentials.AcquisitionConnection(db, owner)
    connection.token()
    connection_fingerprint = connection.continuity_fingerprint()
    selection_payload = _selection_payload(selection)
    checkpoint = {
        "structured_content": {
            "selection": selection_payload,
            "connection_fingerprint": connection_fingerprint,
            "attempt_generation": 0,
            "cancel_requested": False,
        }
    }
    with db.get_session() as session:
        existing = (
            session.query(db_models.OpenAIAccountImportJob)
            .filter_by(user_id=owner, structured_admission_key=admission_key)
            .one_or_none()
        )
        if existing is not None:
            previous = dict((existing.checkpoint or {}).get("structured_content") or {})
            if (
                previous.get("selection") != selection_payload
                or previous.get("connection_fingerprint") != connection_fingerprint
            ):
                raise ValueError("Structured import admission key conflict")
            return {"job_id": existing.id, "status": existing.status, "replayed": True}
        store.require_project(session, owner, selection.project_id, lock=True)
        job_id = str(uuid4())
        job = db_models.OpenAIAccountImportJob(
            id=job_id,
            user_id=owner,
            source_system="notion",
            structured_admission_key=admission_key,
            status=AccountImportStatus.QUEUED.value,
            staging_locator=f"structured-imports/{job_id}",
            total_file_count=0,
            total_byte_count=0,
            staged_manifest=[],
            warning_details=[],
            error_details=[],
            checkpoint=checkpoint,
        )
        session.add(job)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            existing = (
                session.query(db_models.OpenAIAccountImportJob)
                .filter_by(user_id=owner, structured_admission_key=admission_key)
                .one_or_none()
            )
            if existing is None:
                raise
            previous = dict((existing.checkpoint or {}).get("structured_content") or {})
            if (
                previous.get("selection") != selection_payload
                or previous.get("connection_fingerprint") != connection_fingerprint
            ):
                raise ValueError("Structured import admission key conflict") from None
            return {"job_id": existing.id, "status": existing.status, "replayed": True}
        return {"job_id": job_id, "status": job.status, "replayed": False}


def begin_notion_structured_import_attempt(db: Any, job_id: str) -> dict[str, Any]:
    """Claim a new monotonically fenced worker attempt from durable intent."""
    with db.get_session() as session:
        job = (
            session.query(db_models.OpenAIAccountImportJob)
            .filter_by(id=str(job_id), source_system="notion")
            .with_for_update()
            .one_or_none()
        )
        if job is None:
            raise PermissionError("Structured import is unavailable")
        if job.status not in {
            AccountImportStatus.QUEUED.value,
            AccountImportStatus.RUNNING.value,
        }:
            raise PermissionError("Structured import attempt is not eligible")
        checkpoint = dict(job.checkpoint or {})
        intent = dict(checkpoint.get("structured_content") or {})
        if not job.structured_admission_key or intent.get("cancel_requested") is True:
            raise PermissionError("Structured import attempt is not eligible")
        selection = intent.get("selection")
        if not isinstance(selection, dict):
            raise PermissionError("Structured import selection is unavailable")
        project_id = selection.get("project_id")
        if (
            isinstance(project_id, bool)
            or not isinstance(project_id, int)
            or project_id <= 0
        ):
            raise PermissionError("Structured import Project scope is unavailable")
        store.require_project(session, job.user_id, project_id)
        generation = int(intent.get("attempt_generation") or 0) + 1
        intent["attempt_generation"] = generation
        checkpoint["structured_content"] = intent
        job.checkpoint = checkpoint
        job.status = AccountImportStatus.RUNNING.value
        job.started_at = job.started_at or datetime.now(timezone.utc)
        job.updated_at = datetime.now(timezone.utc)
        session.commit()
        return {
            "job_id": job.id,
            "user_id": job.user_id,
            "attempt_generation": generation,
            "project_id": project_id,
        }


def cancel_notion_structured_import(db: Any, *, job_id: str, owner: str) -> None:
    """Record monotonic cancellation intent for the current structured job."""
    with db.get_session() as session:
        job = (
            session.query(db_models.OpenAIAccountImportJob)
            .filter_by(id=str(job_id), user_id=str(owner), source_system="notion")
            .with_for_update()
            .one_or_none()
        )
        if job is None:
            raise PermissionError("Structured import is unavailable")
        checkpoint = dict(job.checkpoint or {})
        intent = dict(checkpoint.get("structured_content") or {})
        intent["cancel_requested"] = True
        checkpoint["structured_content"] = intent
        job.checkpoint = checkpoint
        job.updated_at = datetime.now(timezone.utc)
        session.commit()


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

    return _acquire_with_authority(
        db,
        selection,
        owner,
        connection,
        authorize,
        started,
        limits,
        retain_files=retain_files,
    )


def _acquire_with_authority(
    db, selection, owner, connection, authorize, started, limits, *, retain_files
):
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


def acquire_admitted_notion_content(
    *,
    app: Any,
    db: Any,
    job_id: str,
    attempt_generation: int,
    auth_subject: str,
    limits: acquisition.Limits = acquisition.Limits(),
) -> AcquiredContent:
    """Acquire only the selection bound to the current durable worker attempt."""
    _require_operation_app(app)
    owner = str(auth_subject or "").strip()
    if not owner:
        raise PermissionError("Authenticated account unavailable")
    with db.get_session() as session:
        job = (
            session.query(db_models.OpenAIAccountImportJob)
            .filter_by(id=str(job_id), source_system="notion", user_id=owner)
            .with_for_update(read=True)
            .one_or_none()
        )
        if job is None or job.status != AccountImportStatus.RUNNING.value:
            raise PermissionError("Structured import attempt is unavailable")
        intent = dict((job.checkpoint or {}).get("structured_content") or {})
        if (
            not job.structured_admission_key
            or intent.get("cancel_requested") is True
            or intent.get("attempt_generation") != attempt_generation
        ):
            raise PermissionError("Structured import attempt is unavailable")
        selected = intent.get("selection")
        if not isinstance(selected, dict):
            raise PermissionError("Structured import selection is unavailable")
        project_id = selected.get("project_id")
        namespace = selected.get("namespace")
        roots_data = selected.get("roots")
        if (
            isinstance(project_id, bool)
            or not isinstance(project_id, int)
            or not isinstance(namespace, str)
            or not isinstance(roots_data, list)
            or not roots_data
        ):
            raise PermissionError("Structured import selection is invalid")
        store.require_project(session, owner, project_id)
        roots = tuple(
            acquisition.Root(str(item["kind"]), str(item["object_id"]))
            for item in roots_data
            if isinstance(item, dict) and set(item) == {"kind", "object_id"}
        )
        if len(roots) != len(roots_data):
            raise PermissionError("Structured import selection is invalid")
        selection = NotionSelection(project_id, namespace, roots)
        expected_fingerprint = str(intent.get("connection_fingerprint") or "")

    connection = credentials.AcquisitionConnection(db, owner)
    connection.token()
    if not expected_fingerprint or (
        connection.continuity_fingerprint() != expected_fingerprint
    ):
        raise PermissionError("Notion logical Connection changed")

    def authorize() -> str:
        _require_operation_app(app)
        with db.get_session() as session:
            job = (
                session.query(db_models.OpenAIAccountImportJob)
                .filter_by(id=str(job_id), source_system="notion", user_id=owner)
                .with_for_update(read=True)
                .one_or_none()
            )
            if job is None or job.status != AccountImportStatus.RUNNING.value:
                raise PermissionError("Structured import attempt is unavailable")
            current = dict((job.checkpoint or {}).get("structured_content") or {})
            if (
                current.get("cancel_requested") is True
                or current.get("attempt_generation") != attempt_generation
                or current.get("selection") != selected
                or current.get("connection_fingerprint") != expected_fingerprint
            ):
                raise PermissionError(
                    "Structured import attempt is no longer authorized"
                )
            store.require_project(session, owner, project_id)
            connection.require_current(session)
        token = connection.token()
        if connection.continuity_fingerprint() != expected_fingerprint:
            raise PermissionError("Notion logical Connection changed")
        return token

    started = _now()
    result, _, _ = _acquire_with_authority(
        db,
        selection,
        owner,
        connection,
        authorize,
        started,
        limits,
        retain_files=False,
    )
    return result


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
