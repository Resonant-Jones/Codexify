"""Internal structured acquisition and explicitly admitted snapshot persistence."""

from __future__ import annotations

import hashlib
from contextlib import contextmanager
from dataclasses import dataclass, replace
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
from guardian.connections.notion.service import NotionClient
from guardian.core.storage import (
    StorageError,
    create_import_staging_storage_from_env,
    create_storage_from_env,
)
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
    stage_manifest: dict[str, Any] | None = None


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


def notion_import_available(request):
    """Profile posture only. The accepting request still checks current authority."""
    try:
        _require_operation(request)
    except PermissionError:
        return False
    return True


def _source_namespace(connection):
    # Stable across routine refresh. Do not disclose the internal grant witness.
    return (
        "notion:"
        + hashlib.sha256(
            ("import:" + connection.continuity_fingerprint()).encode()
        ).hexdigest()
    )


def discover_import_roots(request, db, query, cursor, limit):
    _require_operation(request)
    owner = store.authenticated_owner(request)
    connection = credentials.AcquisitionConnection(db, owner)
    result = NotionClient(connection.token()).search(
        query=query, cursor=cursor, limit=min(limit, 25), for_import=True
    )
    with db.get_session() as session:
        connection.require_current(session)
    return {**result, "source": _source_namespace(connection)}


@dataclass(frozen=True)
class DiscoveryPage:
    query: str
    cursor: str | None


def notion_import_status(request, db, job_id=None):
    """Bounded owner readback, including after disconnect. Never return staging."""
    from guardian.services.structured_content_view import title

    owner = store.authenticated_owner(request)
    with db.get_session() as session:
        jobs = session.query(db_models.OpenAIAccountImportJob).filter_by(
            user_id=owner, source_system="notion"
        )
        if job_id is not None:
            jobs = jobs.filter_by(id=job_id)
        job = jobs.order_by(db_models.OpenAIAccountImportJob.created_at.desc()).first()
        if job is None:
            if job_id is None:
                return None
            raise PermissionError("Import unavailable")
        intent = job.checkpoint["structured_content"]
        selection = intent["selection"]
        project_id = selection["project_id"]
        result = {
            "job_id": job.id,
            "status": job.status,
            "project_id": project_id,
            "cancel_requested": intent.get("cancel_requested") is True,
            "documents": [],
        }
        publication = intent.get("publication")
        if not publication:
            return result
        result.update(
            {
                key: publication[key]
                for key in (
                    "document_count",
                    "traversal_complete",
                    "normalization_complete",
                    "custody_complete",
                    "attachment_counts",
                )
            }
        )
        mapping = db_models.StructuredDocumentMapping
        roots = [root["object_id"] for root in selection["roots"]][:25]
        ids = dict(
            session.query(mapping.source_id, mapping.document_id)
            .filter_by(
                user_id=owner,
                project_id=project_id,
                snapshot_id=publication["snapshot_id"],
            )
            .filter(mapping.source_id.in_(roots))
            .all()
        )

    for source in roots:
        if source not in ids:
            continue
        try:
            body = store.read_document(request, db, ids[source])
        except (PermissionError, ValueError, OSError, StorageError):
            continue
        result["documents"].append({"id": ids[source], "title": title(body)})
    return result


def admit_notion_structured_import(
    request: Request,
    db: Any,
    selection: NotionSelection,
    admission_key: str,
    *,
    discovery: DiscoveryPage | None = None,
) -> dict[str, Any]:
    """Persist one explicit selection on the existing durable import job."""
    store.validate_admission_key(admission_key)
    owner = _authorized_account(request, db, selection.project_id)
    connection = credentials.AcquisitionConnection(db, owner)
    connection.token()
    connection_fingerprint = connection.continuity_fingerprint()
    known = None
    if discovery is not None:
        if selection.namespace != _source_namespace(connection):
            raise PermissionError("Connection changed since discovery")
        # Replay is a local identity check. Only a new submission needs
        # a fresh bounded discovery page. Hold no SQL locks over HTTP.
        with db.get_session() as session:
            known = (
                session.query(db_models.OpenAIAccountImportJob.id)
                .filter_by(user_id=owner, structured_admission_key=admission_key)
                .first()
            )
        if not known:
            page = NotionClient(connection.token()).search(
                query=discovery.query,
                cursor=discovery.cursor,
                limit=25,
                for_import=True,
            )
            allowed = {(item["kind"], item["object_id"]) for item in page["results"]}
            if any(
                (root.kind, root.object_id) not in allowed for root in selection.roots
            ):
                raise PermissionError("Selection unavailable")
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
        connection.require_current(session)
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
        if known is not None:
            raise PermissionError("Previous admission is no longer available")
        store.require_project(session, owner, selection.project_id, lock=True)
        job_id = str(uuid4())
        job = db_models.OpenAIAccountImportJob(
            id=job_id,
            user_id=owner,
            source_system="notion",
            structured_admission_key=admission_key,
            status=AccountImportStatus.QUEUED.value,
            staging_locator=f"structured-imports/{job_id}",
            queued_at=datetime.now(timezone.utc),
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
        if job.status not in {
            AccountImportStatus.QUEUED.value,
            AccountImportStatus.RUNNING.value,
        }:
            raise PermissionError("Structured import is no longer cancellable")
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
    limits: acquisition.Limits | None = None,
    stage_private: bool = False,
) -> AcquiredContent:
    """Acquire only the selection bound to the current durable worker attempt."""
    limits = limits or acquisition.Limits()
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
    result, _, files = _acquire_with_authority(
        db,
        selection,
        owner,
        connection,
        authorize,
        started,
        limits,
        retain_files=stage_private,
    )
    if stage_private and result.normalized is not None:
        private_storage = create_import_staging_storage_from_env()
        result = replace(
            result,
            stage_manifest=_stage_admitted_capture(
                db=db,
                job_id=job_id,
                attempt_generation=attempt_generation,
                owner=owner,
                selection=selection,
                connection=connection,
                authorize=authorize,
                capture=result,
                candidates=files,
                private_storage=private_storage,
            ),
        )
    return result


def _stage_admitted_capture(
    *,
    db,
    job_id,
    attempt_generation,
    owner,
    selection,
    connection,
    authorize,
    capture,
    candidates,
    private_storage,
):
    """Persist verified provider-independent staging evidence on the admitted job."""
    if capture.normalized is None:
        raise ValueError("A normalized capture is required for private staging")
    receipt = store._receipt(capture)
    fingerprint = store._fingerprint(receipt, capture.normalized)
    selection_fingerprint = store.compute_content_hash(
        store._bytes(_selection_payload(selection))
    )
    with db.get_session() as session:
        job = (
            session.query(db_models.OpenAIAccountImportJob)
            .filter_by(id=str(job_id), source_system="notion", user_id=owner)
            .with_for_update()
            .one_or_none()
        )
        intent = (
            dict((job.checkpoint or {}).get("structured_content") or {}) if job else {}
        )
        if (
            job is None
            or job.status != AccountImportStatus.RUNNING.value
            or job.structured_admission_key is None
            or intent.get("attempt_generation") != attempt_generation
            or intent.get("cancel_requested") is True
            or intent.get("selection") != _selection_payload(selection)
        ):
            raise PermissionError("Structured import staging is no longer authorized")
        staging_locator = job.staging_locator
        connection.require_current(session)
        previous = intent.get("staging")
        if previous is not None and (
            previous.get("fingerprint") != fingerprint
            or previous.get("selection_fingerprint") != selection_fingerprint
            or previous.get("snapshot_id") is None
        ):
            raise ValueError("Structured import staging conflicts with its admission")
        if previous is None:
            document_ids = {key: str(uuid4()) for key in capture.normalized.documents}
            body_asset_ids = {key: str(uuid4()) for key in capture.normalized.documents}
            previous = {
                "version": 1,
                "snapshot_id": str(uuid4()),
                "fingerprint": fingerprint,
                "selection_fingerprint": selection_fingerprint,
                "admission_key_hash": store.compute_content_hash(
                    job.structured_admission_key.encode("utf-8")
                ),
                "project_id": selection.project_id,
                "namespace": selection.namespace,
                "connection_fingerprint": intent.get("connection_fingerprint"),
                "document_ids": document_ids,
                "body_asset_ids": body_asset_ids,
                "attachment_outcomes": [],
                "body_files": [],
                "receipt": receipt,
                "state": "acquiring_attachments",
            }
        else:
            document_ids = previous.get("document_ids") or {}
            body_asset_ids = previous.get("body_asset_ids") or {}
            if set(document_ids) != set(capture.normalized.documents) or set(
                body_asset_ids
            ) != set(capture.normalized.documents):
                raise ValueError("Staged document identity set is invalid")
        intent["capture_fingerprint"] = fingerprint
        intent["staging"] = previous
        checkpoint = dict(job.checkpoint or {})
        checkpoint["structured_content"] = intent
        job.checkpoint = checkpoint
        session.commit()

    occurrence_rows = []
    for source_id, native in capture.normalized.documents.items():
        projected = store._native_value(native, document_ids)
        for path, _ in custody.occurrences(projected):
            occurrence_rows.append((source_id, path))

    existing_outcomes = {
        (item["source_id"], tuple(item["path"])): item
        for item in previous.get("attachment_outcomes", [])
    }
    outcomes = dict(existing_outcomes)
    budget = attachments.Budget()
    stage_prefix = f"{staging_locator}/private-v1"
    canonical_storage = create_storage_from_env()
    staged_assets = {}
    invalidated_recovered = set()
    # Reconstruct verified deduplication identities before any occurrence can
    # allocate a new identity, independent of traversal order.
    for key, existing in existing_outcomes.items():
        if existing.get("state") != State.VERIFIED.value:
            continue
        authorize()
        facts = custody.Binary(
            existing["asset_id"],
            existing["staging_key"],
            existing["sha256"],
            existing["size"],
            existing["mime_type"],
        )
        try:
            with TemporaryDirectory() as temp:
                staged_path = Path(temp) / "verified-stage"
                custody._verify_copy(private_storage, facts, staged_path)
                observed = attachments.inspect_file(staged_path)
            if (observed.digest, observed.size, observed.mime) != (
                facts.digest,
                facts.size,
                facts.mime,
            ):
                raise attachments.Refusal(Reason.INTEGRITY)
            evidence = existing.get("source_evidence")
            if evidence is None:
                evidence = {}
            elif not isinstance(evidence, dict):
                raise attachments.Refusal(Reason.INTEGRITY)
            asserted = attachments._assertions(
                {
                    "type": "file",
                    "file": {
                        name: evidence[name]
                        for name in ("size", "sha256", "mime_type")
                        if name in evidence
                    },
                }
            )
            if (
                asserted.get("sha256", observed.digest) != observed.digest
                or asserted.get("size", observed.size) != observed.size
                or asserted.get("mime_type", observed.mime)
                not in (None, "application/octet-stream", observed.mime)
            ):
                raise attachments.Refusal(Reason.INTEGRITY)
        except attachments.Refusal as exc:
            failed = dict(existing)
            for field in (
                "asset_id",
                "staging_key",
                "sha256",
                "size",
                "mime_type",
                "reuse_existing",
            ):
                failed.pop(field, None)
            failed.update(
                state=exc.state.value,
                reason=exc.reason.value,
                retryable=exc.retryable,
            )
            if not isinstance(existing.get("source_evidence"), dict):
                failed["source_evidence"] = {}
            outcomes[key] = failed
            invalidated_recovered.add(key)
            continue
        identity = (observed.digest, observed.mime)
        recovered_asset = staged_assets.get(identity)
        if recovered_asset is not None and recovered_asset != existing["asset_id"]:
            raise ValueError("Conflicting recovered attachment identity")
        staged_assets[identity] = existing["asset_id"]
    for source_id, path in occurrence_rows:
        existing = outcomes.get((source_id, path))
        if existing and existing.get("state") == State.VERIFIED.value:
            authorize()
            continue
        if (source_id, path) in invalidated_recovered:
            authorize()
            continue
        candidate = candidates.get((source_id, path))
        outcome = {
            "source_id": source_id,
            "path": list(path),
            "state": State.UNAVAILABLE.value,
            "reason": Reason.CONTINUITY.value,
            "retryable": False,
            "source_evidence": {},
        }
        try:
            budget.begin()
            authorize()
            if candidate is None:
                raise attachments.Refusal(Reason.CONTINUITY, State.UNAVAILABLE)
            with TemporaryDirectory() as temp:
                original = Path(temp) / "original"
                verified = attachments.acquire(candidate, original, authorize, budget)
                evidence = candidate.evidence()
                authority = custody.Authority(
                    owner, selection.project_id, source_id, ""
                )
                with db.get_session() as session:
                    existing_asset = custody._matching(session, authority, verified)
                if existing_asset is not None:
                    custody._verify_copy(
                        canonical_storage,
                        existing_asset,
                        Path(temp) / "existing-asset",
                    )
                path_hash = custody.Occurrence(
                    previous["snapshot_id"], document_ids[source_id], path
                ).path_hash
                staging_key = (
                    f"{stage_prefix}/attachments/{document_ids[source_id]}/{path_hash}"
                )
                current = custody.Binary(
                    (
                        existing_asset.ident
                        if existing_asset
                        else staged_assets.get(
                            (verified.digest, verified.mime), str(uuid4())
                        )
                    ),
                    staging_key,
                    verified.digest,
                    verified.size,
                    verified.mime,
                )
                with original.open("rb") as stream:
                    private_storage.upload_stream(stream, staging_key, verified.mime)
                custody._verify_copy(
                    private_storage, current, Path(temp) / "verified-stage"
                )
                outcome = {
                    "source_id": source_id,
                    "path": list(path),
                    "state": State.VERIFIED.value,
                    "reason": None,
                    "retryable": False,
                    "source_evidence": evidence,
                    "asset_id": current.ident,
                    "staging_key": current.key,
                    "sha256": current.digest,
                    "size": current.size,
                    "mime_type": current.mime,
                    "reuse_existing": existing_asset is not None,
                }
                staged_assets[(verified.digest, verified.mime)] = current.ident
        except PermissionError:
            raise
        except attachments.Refusal as exc:
            try:
                source_evidence = candidate.evidence() if candidate else {}
            except attachments.Refusal:
                source_evidence = {}
            outcome.update(
                state=exc.state.value,
                reason=exc.reason.value,
                retryable=exc.retryable,
                source_evidence=source_evidence,
            )
        except (OSError, StorageError):
            try:
                source_evidence = candidate.evidence() if candidate else {}
            except attachments.Refusal:
                source_evidence = {}
            outcome.update(
                state=State.FAILED.value,
                reason=Reason.STORAGE.value,
                retryable=True,
                source_evidence=source_evidence,
            )
        outcomes[(source_id, path)] = outcome
        _record_staged_attachment(
            db,
            job_id=job_id,
            attempt_generation=attempt_generation,
            owner=owner,
            selection=selection,
            connection=connection,
            manifest=previous,
            outcomes=outcomes,
        )

    binding_map = {key: value for key, value in outcomes.items()}
    body_keys = []
    records = store._stage(
        canonical_storage,
        body_keys,
        capture,
        previous["snapshot_id"],
        receipt,
        stage_storage=private_storage,
        staging_prefix=stage_prefix,
        document_ids=document_ids,
        body_asset_ids=body_asset_ids,
        attachment_bindings=binding_map,
    )
    body_files = []
    for asset, doc, _link, mapping in records:
        key = f"{stage_prefix}/bodies/{asset.id}.json"
        data = private_storage.download_file(key)
        if (
            len(data) != asset.filesize
            or store.compute_content_hash(data) != asset.content_hash
        ):
            raise OSError("Staged structured body failed verification")
        body_files.append(
            {
                "document_id": doc.id,
                "asset_id": asset.id,
                "source_id": mapping.source_id,
                "source_kind": mapping.source_kind,
                "staging_key": key,
                "sha256": asset.content_hash,
                "size": asset.filesize,
                "deterministic_id": asset.deterministic_id,
                "normalized_slug": asset.normalized_slug,
            }
        )
    previous["attachment_outcomes"] = list(outcomes.values())
    previous["body_files"] = body_files
    previous["state"] = "staged"
    _record_staged_attachment(
        db,
        job_id=job_id,
        attempt_generation=attempt_generation,
        owner=owner,
        selection=selection,
        connection=connection,
        manifest=previous,
        outcomes=outcomes,
    )
    return previous


def _record_staged_attachment(
    db, *, job_id, attempt_generation, owner, selection, connection, manifest, outcomes
):
    manifest = dict(manifest)
    manifest["attachment_outcomes"] = list(outcomes.values())
    with db.get_session() as session:
        job = (
            session.query(db_models.OpenAIAccountImportJob)
            .filter_by(id=str(job_id), source_system="notion", user_id=owner)
            .with_for_update()
            .one_or_none()
        )
        if job is None or job.status != AccountImportStatus.RUNNING.value:
            raise PermissionError("Structured import attempt is unavailable")
        intent = dict((job.checkpoint or {}).get("structured_content") or {})
        if (
            intent.get("cancel_requested") is True
            or intent.get("attempt_generation") != attempt_generation
            or intent.get("selection") != _selection_payload(selection)
            or intent.get("capture_fingerprint") != manifest.get("fingerprint")
        ):
            raise PermissionError("Structured import attempt is no longer authorized")
        connection.require_current(session)
        store.require_project(session, owner, selection.project_id, lock=True)
        checkpoint = dict(job.checkpoint or {})
        current = dict(checkpoint.get("structured_content") or {})
        current["staging"] = manifest
        checkpoint["structured_content"] = current
        job.checkpoint = checkpoint
        session.commit()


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
