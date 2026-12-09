"""Background worker for durable OpenAI account-export imports."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import stat
import time
import zipfile
from contextlib import AbstractContextManager, ExitStack, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, BinaryIO, Protocol

from redis.exceptions import TimeoutError as RedisTimeoutError

from backend.rag.anthropic_export_adapter import (
    import_anthropic_export_path as import_anthropic_export_conversations,
)
from backend.rag.openai_export_adapter import (
    build_openai_export_image_evidence_index,
    diagnose_openai_export_path,
    resolve_openai_export_image_evidence,
)
from backend.rag.openai_export_conversation_import import (
    import_openai_export_conversations,
)
from guardian.command_bus.contracts import (
    ActorSpec,
    InvokeArguments,
    InvokePermissionProfile,
    InvokeRequest,
)
from guardian.command_bus.invoke import execute_invoke
from guardian.command_bus.store import CommandBusStore
from guardian.command_bus.trusted_worker_structured_import import (
    COMMAND_ID as STRUCTURED_IMPORT_COMMAND_ID,
)
from guardian.command_bus.trusted_worker_structured_import import (
    StructuredImportWorkerContext,
)
from guardian.config.db_defaults import DEFAULT_PG_DSN
from guardian.core import event_bus
from guardian.core.chatlog_postgres import PostgresChatLogDB
from guardian.core.db import GuardianDB
from guardian.core.import_materialization_binding import (
    ImportMaterializationError,
    _CheckedArchive,
    _ImportMaterialization,
    _VerifiedInput,
)
from guardian.queue.account_import_queue import (
    QUEUE_NAME,
    TASK_TYPE,
    dequeue_account_import,
)
from guardian.services.openai_account_import import (
    AccountImportError,
    AccountImportLimits,
    OpenAIAccountImportService,
    normalize_import_relative_path,
)
from guardian.services.structured_content_ingestion import (
    AcquiredContent,
    begin_notion_structured_import_attempt,
)

logger = logging.getLogger(__name__)


class AccountImportEmbeddingHandoffRetryable(RuntimeError):
    """Keep a committed import job recoverable when Redis handoff fails."""


def _handoff_committed_embeddings(
    service: OpenAIAccountImportService,
    *,
    job_id: str,
    user_id: str,
    conversation_ids: list[str] | None = None,
) -> None:
    try:
        service.enqueue_pending_import_embeddings(
            job_id=job_id,
            user_id=user_id,
            conversation_ids=conversation_ids,
        )
    except AccountImportError:
        raise
    except Exception as exc:
        raise AccountImportEmbeddingHandoffRetryable(
            f"Import embedding handoff failed for job {job_id}"
        ) from exc


def _database_url() -> str:
    return os.getenv("DATABASE_URL") or DEFAULT_PG_DSN


def _get_service() -> OpenAIAccountImportService:
    return OpenAIAccountImportService(db=GuardianDB(_database_url()))


class _ArchivePolicy(Protocol):
    @property
    def limits(self) -> AccountImportLimits: ...


def _safe_extract_zip(
    archive: Path,
    destination: Path,
    *,
    service: _ArchivePolicy,
    materialization: _CheckedArchive | None = None,
) -> Path:
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    file_count = 0
    byte_count = 0
    actual_byte_count = 0
    seen: set[str] = set()
    members: dict[Path, _VerifiedInput] = {}
    archive_context: AbstractContextManager[Path | BinaryIO] = (
        materialization.open_verified(archive)
        if materialization
        else nullcontext(archive)
    )
    with archive_context as checked_archive, zipfile.ZipFile(checked_archive) as bundle:
        for info in bundle.infolist():
            if info.is_dir():
                continue
            mode = info.external_attr >> 16
            if mode and stat.S_ISLNK(mode):
                raise AccountImportError(
                    "OpenAI export ZIP contains a symbolic link.",
                    code="zip_symlink_rejected",
                )
            relative_path = normalize_import_relative_path(info.filename)
            if relative_path in seen:
                raise AccountImportError(
                    f"OpenAI export ZIP contains a duplicate path: {relative_path}",
                    code="conflicting_duplicate_path",
                )
            seen.add(relative_path)
            file_count += 1
            byte_count += int(info.file_size)
            if file_count > service.limits.max_files:
                raise AccountImportError(
                    "OpenAI export ZIP exceeds the configured file limit.",
                    code="file_count_limit_exceeded",
                )
            if byte_count > service.limits.max_total_bytes:
                raise AccountImportError(
                    "OpenAI export ZIP exceeds the configured expanded byte limit.",
                    code="total_size_limit_exceeded",
                )
            if int(info.file_size) > service.limits.max_file_bytes:
                raise AccountImportError(
                    f"OpenAI export ZIP member is too large: {relative_path}",
                    code="file_size_limit_exceeded",
                )
            target = destination / relative_path
            resolved_target = target.resolve()
            try:
                resolved_target.relative_to(destination)
            except ValueError as exc:
                raise AccountImportError(
                    "OpenAI export ZIP member escaped the extraction root.",
                    code="path_traversal_rejected",
                ) from exc
            if materialization:
                if resolved_target != target or target.exists():
                    raise ImportMaterializationError(
                        "OpenAI ZIP extraction path conflicts"
                    )
            else:
                target = resolved_target
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with (
                bundle.open(info) as source,
                target.open("xb" if materialization else "wb") as sink,
            ):
                copied = 0
                while True:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    copied += len(chunk)
                    actual_byte_count += len(chunk)
                    if copied > service.limits.max_file_bytes:
                        raise AccountImportError(
                            f"OpenAI export ZIP member expanded beyond its limit: {relative_path}",
                            code="file_size_limit_exceeded",
                        )
                    if actual_byte_count > service.limits.max_total_bytes:
                        raise AccountImportError(
                            "OpenAI export ZIP expanded beyond its total byte limit.",
                            code="total_size_limit_exceeded",
                        )
                    sink.write(chunk)
                    if materialization:
                        materialization.check_progress()
                        digest.update(chunk)
            if materialization:
                members[target] = _VerifiedInput(copied, digest.hexdigest())
    if materialization:
        materialization._use_extracted_members(destination, members)
    return destination


def _resolve_export_root(
    staged_root: Path,
    *,
    service: _ArchivePolicy,
    workspace: Path,
    materialization: _CheckedArchive | None = None,
) -> Path:
    files = (
        materialization.files(staged_root)
        if materialization
        else sorted(path for path in staged_root.rglob("*") if path.is_file())
    )
    if len(files) == 1:
        archive_context = (
            materialization.open_verified(files[0])
            if materialization
            else nullcontext(files[0])
        )
        with archive_context as candidate:
            is_zip = zipfile.is_zipfile(candidate)
        if is_zip:
            return _safe_extract_zip(
                files[0],
                workspace / "expanded",
                service=service,
                materialization=materialization,
            )
    return staged_root


def requeue_incomplete_jobs(service: OpenAIAccountImportService) -> int:
    """Recover tasks lost after destructive Redis dequeue and worker crash."""

    recovered = 0
    for job in service.recover_incomplete_jobs():
        service.enqueue_task(job["job_id"], user_id=job["user_id"])
        recovered += 1
    return recovered


def process_account_import_task(
    payload: dict[str, Any] | None,
    *,
    service: OpenAIAccountImportService | None = None,
) -> bool:
    if not isinstance(payload, dict) or payload.get("type") != TASK_TYPE:
        logger.warning("[account-import] invalid task payload=%r", payload)
        return False
    job_id = str(payload.get("job_id") or "").strip()
    user_id = str(payload.get("user_id") or "").strip()
    if not job_id or not user_id:
        logger.warning(
            "[account-import] missing job/account identity payload=%r", payload
        )
        return False

    service = service or _get_service()
    structured_attempt = None
    structured_owner = None
    try:
        # Queue fields locate the accepted job only. For structured content,
        # Guardian resolves the owner, selection and attempt from the durable
        # job before dispatch; the queue's user_id is not authority.
        service_db = getattr(service, "db", None)
        if service_db is not None:
            with service_db.get_session() as session:
                from guardian.db.models import OpenAIAccountImportJob

                queued_job = (
                    session.query(OpenAIAccountImportJob)
                    .filter_by(id=job_id)
                    .one_or_none()
                )
                source_system = str(queued_job.source_system) if queued_job else ""
                structured_owner = (
                    str(queued_job.user_id)
                    if queued_job is not None and source_system == "notion"
                    else None
                )
            if source_system == "notion":
                attempt = begin_notion_structured_import_attempt(service_db, job_id)
                structured_attempt = attempt
                captured = dispatch_structured_import_acquisition(
                    db=service_db,
                    job_id=attempt["job_id"],
                    owner=attempt["user_id"],
                    attempt_generation=attempt["attempt_generation"],
                    project_id=attempt["project_id"],
                    publish=True,
                )
                return captured is not None

        snapshot = service.mark_running(job_id=job_id, user_id=user_id)
        if snapshot["status"] in {"completed", "completed_with_warnings"}:
            return True
        admitted_source = snapshot.get("openai_import_source_id")

        with (
            TemporaryDirectory(
                prefix=f"codexify-account-import-{job_id[:8]}-"
            ) as tmpdir,
            ExitStack() as materialization_scope,
        ):
            workspace = Path(tmpdir).resolve()
            staged_root = workspace / "staged"
            snapshot = service.materialize_staged_export(
                job_id=job_id,
                user_id=user_id,
                destination=staged_root,
            )
            materialization = snapshot.get("_materialization")
            openai_import_source_id = snapshot.get("openai_import_source_id")
            if admitted_source != openai_import_source_id:
                raise ImportMaterializationError(
                    "Selected OpenAI source changed during staging"
                )
            if (
                openai_import_source_id is not None
                and snapshot.get("source_system") == "openai"
            ):
                if not isinstance(materialization, _ImportMaterialization):
                    raise ImportMaterializationError(
                        "Selected OpenAI job has no verified materialization"
                    )
                materialization_scope.callback(materialization.close)
                materialization.require_scope(job_id, user_id, openai_import_source_id)
            elif materialization is not None:
                raise ImportMaterializationError(
                    "Unexpected OpenAI materialization scope"
                )
            export_root = _resolve_export_root(
                staged_root,
                service=service,
                workspace=workspace,
                materialization=materialization,
            )
            checkpoint = dict(snapshot.get("checkpoint") or {})
            source_summary: dict[str, int | bool] = {
                "conversations_discovered": 0,
                "conversations_accepted": 0,
                "conversations_skipped": 0,
                "conversations_failed": 0,
                "conversation_transactions_committed": False,
            }

            job_source_system = str(snapshot.get("source_system") or "").strip().lower()

            if job_source_system == "openai":
                # A crash after the durable batch checkpoint but before Redis
                # enqueue leaves the job running. Startup requeues that job;
                # its checkpointed conversations are reconciled here before
                # the importer skips them on resume.
                _handoff_committed_embeddings(service, job_id=job_id, user_id=user_id)

            if job_source_system == "anthropic":
                anthropic_result = import_anthropic_export_conversations(
                    export_root,
                    user_id=user_id,
                )
                if anthropic_result.errors:
                    raise RuntimeError("; ".join(anthropic_result.errors[:5]))
                source_summary = {
                    "conversations_discovered": anthropic_result.conversations_discovered,
                    "conversations_accepted": anthropic_result.conversations_accepted,
                    "conversations_skipped": max(
                        0,
                        anthropic_result.conversations_discovered
                        - anthropic_result.conversations_accepted
                        - anthropic_result.conversations_failed,
                    ),
                    "conversations_failed": anthropic_result.conversations_failed,
                    "conversation_transactions_committed": (
                        anthropic_result.conversations_imported > 0
                        or anthropic_result.canonical_duplicate_count > 0
                    ),
                }
                service.record_source_summary(
                    job_id=job_id,
                    user_id=user_id,
                    summary=source_summary,
                )
                # Credit the canonical writer's authoritative committed totals
                # onto the durable job BEFORE terminal classification. The
                # adapter result carries writer-derived thread/message counts
                # (never source-discovery totals); without this accounting,
                # ``complete_job`` would reject the internally inconsistent
                # zero-counter job even though persistence succeeded.
                service.record_committed_conversation_totals(
                    job_id=job_id,
                    user_id=user_id,
                    threads_imported=anthropic_result.conversations_imported,
                    messages_imported=anthropic_result.messages_imported,
                    canonical_duplicate_count=anthropic_result.canonical_duplicate_count,
                    phase_key="anthropic_conversations",
                )
                completed_media_paths = {
                    str(value) for value in checkpoint.get("media_paths", [])
                }
                documents = [
                    item
                    for item in anthropic_result.documents
                    if item.path not in completed_media_paths
                ]
                for start in range(0, len(documents), service.limits.media_batch_size):
                    results: list[dict[str, Any]] = []
                    skipped: list[dict[str, Any]] = []
                    for item in documents[
                        start : start + service.limits.media_batch_size
                    ]:
                        try:
                            results.append(
                                service.import_text_document_record(
                                    job_id=job_id,
                                    user_id=user_id,
                                    path=item.path,
                                    source_filename=item.source_filename,
                                    content=item.content,
                                    source_thread_id=item.source_thread_id,
                                    source_message_id=item.source_message_id,
                                    source_project_id=item.source_project_id,
                                    source_document_id=item.source_document_id,
                                )
                            )
                        except Exception as exc:
                            logger.warning(
                                "[account-import] Claude text document skipped job_id=%s path=%s error=%s",
                                job_id,
                                item.path,
                                exc,
                            )
                            skipped.append(
                                {
                                    "path": item.path,
                                    "code": "document_import_failed",
                                    "message": str(exc) or exc.__class__.__name__,
                                }
                            )
                    service.record_media_batch(
                        job_id=job_id,
                        user_id=user_id,
                        results=results,
                        skipped=skipped,
                    )
                missing_originals = [
                    {
                        "path": f"anthropic/reference-only/{index}",
                        "code": "source_binary_unavailable",
                        "message": "Source export contained a file reference without original bytes.",
                    }
                    for index in range(anthropic_result.reference_only_count)
                    if f"anthropic/reference-only/{index}" not in completed_media_paths
                ]
                for start in range(
                    0, len(missing_originals), service.limits.media_batch_size
                ):
                    service.record_media_batch(
                        job_id=job_id,
                        user_id=user_id,
                        results=[],
                        skipped=missing_originals[
                            start : start + service.limits.media_batch_size
                        ],
                    )
                service.complete_job(job_id=job_id, user_id=user_id)
                return True

            report = diagnose_openai_export_path(
                export_root,
                **({"materialization": materialization} if materialization else {}),
            )
            inventory = report.inventory
            if inventory.legacy_detected or inventory.sharded_detected:
                handoff_failure: AccountImportEmbeddingHandoffRetryable | None = None

                def record_batch_and_handoff(batch: dict[str, Any]) -> None:
                    nonlocal handoff_failure
                    service.record_conversation_batch(
                        job_id=job_id,
                        user_id=user_id,
                        batch=batch,
                    )
                    try:
                        _handoff_committed_embeddings(
                            service,
                            job_id=job_id,
                            user_id=user_id,
                            conversation_ids=list(batch.get("conversation_ids") or []),
                        )
                    except AccountImportEmbeddingHandoffRetryable as exc:
                        handoff_failure = exc
                        raise

                diagnostics = import_openai_export_conversations(
                    export_root,
                    user_id=user_id,
                    diagnostic_dir=workspace / "diagnostics",
                    checkpoint_path=str(workspace / "checkpoint"),
                    resume=True,
                    batch_conversations=service.limits.conversation_batch_size,
                    embedding_mode="defer",
                    completed_conversation_ids={
                        str(value) for value in checkpoint.get("conversation_ids", [])
                    },
                    on_batch_committed=record_batch_and_handoff,
                    **(
                        {
                            "openai_import_source_id": openai_import_source_id,
                            "openai_import_job_id": job_id,
                            "materialization": materialization,
                        }
                        if openai_import_source_id is not None
                        else {}
                    ),
                )
                # The importer turns callback exceptions into diagnostics; keep
                # the handoff's retryable classification across that boundary.
                if handoff_failure is not None:
                    raise handoff_failure
                if diagnostics.errors:
                    raise RuntimeError("; ".join(diagnostics.errors[:5]))
                if diagnostics.conversations_discovered == 0:
                    raise AccountImportError(
                        "No conversations were found in the selected OpenAI export.",
                        code="unrecognized_export_structure",
                    )
                source_summary = {
                    "conversations_discovered": diagnostics.conversations_discovered,
                    "conversations_accepted": diagnostics.conversations_accepted,
                    "conversations_skipped": (
                        diagnostics.conversations_skipped_title
                        + diagnostics.conversations_skipped_limit
                        + diagnostics.conversations_skipped_duplicate
                        + diagnostics.conversations_skipped_checkpoint
                    ),
                    "conversations_failed": diagnostics.conversations_failed,
                    "conversation_transactions_committed": diagnostics.text_import_complete,
                }
            if source_summary["conversations_discovered"] == 0:
                raise AccountImportError(
                    "No conversations were found in the selected OpenAI export.",
                    code="unrecognized_export_structure",
                )
            service.record_source_summary(
                job_id=job_id,
                user_id=user_id,
                summary=source_summary,
            )

            evidence_index = build_openai_export_image_evidence_index(
                inventory,
                **(
                    {"selected_source": True}
                    if openai_import_source_id is not None
                    else {}
                ),
            )
            completed_media_paths = {
                str(value) for value in checkpoint.get("media_paths", [])
            }
            supported_asset_records = [
                record
                for record in inventory.files
                if record.detected_kind
                in {"image_png", "image_jpeg", "image_gif", "image_webp", "pdf"}
            ]
            asset_records = [
                record
                for record in supported_asset_records
                if record.path not in completed_media_paths
            ]
            for start in range(0, len(asset_records), service.limits.media_batch_size):
                results: list[dict[str, Any]] = []
                skipped: list[dict[str, Any]] = []
                warnings: list[dict[str, Any]] = []
                for record in asset_records[
                    start : start + service.limits.media_batch_size
                ]:
                    try:
                        evidence = resolve_openai_export_image_evidence(
                            record.path, evidence_index
                        )
                        importer = (
                            service.import_pdf_record
                            if record.detected_kind == "pdf"
                            else service.import_image_record
                        )
                        outcome = importer(
                            job_id=job_id,
                            user_id=user_id,
                            record=record,
                            evidence=evidence,
                        )
                        results.append(outcome)
                        if evidence.source_tag == "unclassified":
                            warnings.append(
                                {
                                    "path": record.path,
                                    "code": (
                                        "document_provenance_unclassified"
                                        if record.detected_kind == "pdf"
                                        else "image_provenance_unclassified"
                                    ),
                                    "message": (
                                        "Asset retained without provable uploaded "
                                        "or generated provenance."
                                    ),
                                    "evidence_kind": evidence.evidence_kind,
                                }
                            )
                        if record.detected_kind == "pdf" and not outcome.get(
                            "text_extracted", True
                        ):
                            warnings.append(
                                {
                                    "path": record.path,
                                    "code": "document_text_unavailable",
                                    "message": "PDF retained, but no searchable text could be extracted.",
                                }
                            )
                    except Exception as exc:
                        logger.warning(
                            "[account-import] asset skipped job_id=%s path=%s error=%s",
                            job_id,
                            record.path,
                            exc,
                        )
                        skipped.append(
                            {
                                "path": record.path,
                                "code": (
                                    exc.code
                                    if isinstance(exc, AccountImportError)
                                    else (
                                        "document_import_failed"
                                        if record.detected_kind == "pdf"
                                        else "image_import_failed"
                                    )
                                ),
                                "message": str(exc) or exc.__class__.__name__,
                            }
                        )
                service.record_media_batch(
                    job_id=job_id,
                    user_id=user_id,
                    results=results,
                    skipped=skipped,
                    warnings=warnings,
                )

            unsupported = [
                {
                    "path": record.path,
                    "code": "unsupported_attachment_family",
                    "message": f"Inventoried but not imported: {record.detected_kind}",
                }
                for record in inventory.attachment_files
                if not record.detected_kind.startswith("image_")
                and record.detected_kind != "pdf"
                and record.path not in completed_media_paths
            ]
            if unsupported:
                for start in range(
                    0, len(unsupported), service.limits.media_batch_size
                ):
                    service.record_media_batch(
                        job_id=job_id,
                        user_id=user_id,
                        results=[],
                        skipped=unsupported[
                            start : start + service.limits.media_batch_size
                        ],
                    )

            if not inventory.legacy_detected and not inventory.sharded_detected:
                if not supported_image_records:
                    raise AccountImportError(
                        "No importable conversations or supported images were found.",
                        code="unrecognized_export_structure",
                    )
                service.record_media_batch(
                    job_id=job_id,
                    user_id=user_id,
                    results=[],
                    warnings=[
                        {
                            "code": "conversation_payload_not_found",
                            "message": "Images were retained, but no conversation payload was recognized.",
                        }
                    ],
                )

        service.complete_job(job_id=job_id, user_id=user_id)
        return True
    except AccountImportEmbeddingHandoffRetryable:
        # The checkpoint and canonical rows remain durable. Do not classify a
        # transient Redis handoff as a terminal import failure: retry this
        # running job here, or through startup recovery after a crash.
        logger.exception(
            "[account-import] embedding handoff deferred job_id=%s", job_id
        )
        raise
    except Exception as exc:
        logger.exception("[account-import] worker failed job_id=%s", job_id)
        code = (
            exc.code
            if isinstance(exc, AccountImportError)
            else "account_import_worker_failed"
        )
        try:
            if structured_attempt is not None:
                service.fail_structured_import_attempt(
                    job_id=structured_attempt["job_id"],
                    user_id=structured_attempt["user_id"],
                    attempt_generation=structured_attempt["attempt_generation"],
                    code=code,
                    message=str(exc) or exc.__class__.__name__,
                )
            else:
                service.fail_job(
                    job_id=job_id,
                    user_id=structured_owner or user_id,
                    code=code,
                    message=str(exc) or exc.__class__.__name__,
                )
        except Exception:
            logger.exception(
                "[account-import] failed to persist terminal failure job_id=%s",
                job_id,
            )
        return False


def dispatch_structured_import_acquisition(
    *,
    db: Any,
    job_id: str,
    owner: str,
    attempt_generation: int,
    project_id: int,
    app: Any = None,
    publish: bool = False,
) -> AcquiredContent:
    """Use the Command Bus for one already claimed structured-import attempt."""
    if app is None:
        from guardian.guardian_api import app as guardian_app

        app = guardian_app
    context = StructuredImportWorkerContext(
        db=db,
        app=app,
        job_id=str(job_id),
        attempt_generation=attempt_generation,
        stage_for_publication=publish,
    )
    payload = InvokeRequest(
        invoke_version="1.0",
        command_id=STRUCTURED_IMPORT_COMMAND_ID,
        actor=ActorSpec(kind="system", id=str(owner)),
        arguments=InvokeArguments(
            body={
                "job_id": str(job_id),
                "attempt_generation": attempt_generation,
            }
        ),
        idempotency_key=f"structured-import:{job_id}:{attempt_generation}",
        permission_profile=InvokePermissionProfile(
            profile_id="structured-import-worker",
            actor_id=str(owner),
            subject_id=str(owner),
            task_id=str(job_id),
            allowed_command_ids=(STRUCTURED_IMPORT_COMMAND_ID,),
            network_allowed=True,
            connector_allowed=True,
            request_task_id=str(job_id),
            request_project_id=str(project_id),
            request_command_class="read",
            uses_network=True,
            uses_connector=True,
        ),
    )
    result = asyncio.run(
        execute_invoke(
            payload=payload,
            auth_subject=str(owner),
            inbound_headers={},
            store=CommandBusStore(db=db),
            app=app,
            execution_lane="tools",
            allow_write_execution=False,
            trusted_worker_context=context,
        )
    )
    if result.get("status") != "completed" or context.acquired is None:
        raise PermissionError("Structured import acquisition was not authorized")
    if publish:
        from guardian.core.storage import (
            create_import_staging_storage_from_env,
            create_storage_from_env,
        )
        from guardian.services.structured_content_store import (
            publish_staged_worker_import,
        )

        publish_staged_worker_import(
            db=db,
            job_id=str(job_id),
            attempt_generation=attempt_generation,
            app=app,
            stage_storage=create_import_staging_storage_from_env(),
            storage=create_storage_from_env(),
        )
    return context.acquired


def run_forever() -> None:
    database_url = _database_url()
    try:
        event_bus.configure_event_store(PostgresChatLogDB(database_url))
        service = OpenAIAccountImportService(db=GuardianDB(database_url))
        recovered = requeue_incomplete_jobs(service)
    except Exception as exc:
        logger.error("[account-import] worker boot failed: %s", exc)
        raise SystemExit(1) from exc

    logger.info(
        "[account-import] worker started queue=%s recovered=%d",
        QUEUE_NAME,
        recovered,
    )
    while True:
        try:
            payload = dequeue_account_import(block=True, timeout=5)
        except RedisTimeoutError:
            continue
        except Exception as exc:
            logger.warning("[account-import] dequeue failed: %s", exc)
            time.sleep(1.0)
            continue
        if payload:
            while True:
                try:
                    process_account_import_task(payload, service=service)
                    break
                except AccountImportEmbeddingHandoffRetryable:
                    time.sleep(5.0)


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    run_forever()
