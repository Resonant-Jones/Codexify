"""Durable intake, checkpoint, and media ingestion for OpenAI account exports."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Any, BinaryIO, Callable, Sequence

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from backend.rag.openai_export_adapter import (
    OpenAIExportFileRecord,
    OpenAIExportImageEvidence,
    OpenAIExportImageRelationship,
    guess_mime_type,
)
from guardian.core import event_bus
from guardian.core.account_projects import (
    AccountProjectProvisioningError,
    ensure_account_general_project,
)
from guardian.core.db import GuardianDB, load_guardian_db_from_env
from guardian.core.import_materialization_binding import _ImportMaterialization
from guardian.core.storage import (
    StorageManager,
    create_import_staging_storage_from_env,
    create_storage_from_env,
)
from guardian.db.models import (
    ChatMessage,
    ChatThread,
    GeneratedImage,
    ImportedProjectBinding,
    MediaAsset,
    OpenAIAccountImportJob,
    OpenAIImportSource,
    Project,
    ProjectDocumentLink,
    ThreadDocument,
    UploadedDocument,
    UploadedImage,
)
from guardian.protocol_tokens import (
    AccountImportErrorCode,
    AccountImportEventType,
    AccountImportStatus,
)
from guardian.services.document_parsers import PdfTextExtractionError, extract_pdf_text
from guardian.services.media_identity import (
    compute_content_hash,
    compute_identity,
    ensure_asset_alias,
    find_existing_asset,
    source_label_from_filename,
    utcnow,
)

logger = logging.getLogger(__name__)

_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_DETAIL_LIMIT = 100
_DETAIL_TEXT_LIMIT = 500
_IMPORT_EMBED_PAGE_SIZE = 128
_IMPORT_EMBED_TEXT_LIMIT = max(
    1, int(os.getenv("CODEXIFY_CHATGPT_IMPORT_MAX_EMBED_TEXT_CHARS", "24000"))
)


class AccountImportError(ValueError):
    """Bounded client/worker error with an HTTP-safe status code."""

    def __init__(self, message: str, *, code: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class AccountImportLimits:
    max_files: int = 20_000
    max_total_bytes: int = 20 * 1024 * 1024 * 1024
    max_file_bytes: int = 2 * 1024 * 1024 * 1024
    max_batch_files: int = 50
    max_batch_bytes: int = 2 * 1024 * 1024 * 1024
    conversation_batch_size: int = 10
    media_batch_size: int = 25

    @classmethod
    def from_env(cls) -> AccountImportLimits:
        def value(name: str, default: int) -> int:
            try:
                return max(1, int(os.getenv(name, str(default))))
            except (TypeError, ValueError):
                return default

        return cls(
            max_files=value("OPENAI_ACCOUNT_IMPORT_MAX_FILES", cls.max_files),
            max_total_bytes=value(
                "OPENAI_ACCOUNT_IMPORT_MAX_TOTAL_BYTES", cls.max_total_bytes
            ),
            max_file_bytes=value(
                "OPENAI_ACCOUNT_IMPORT_MAX_FILE_BYTES", cls.max_file_bytes
            ),
            max_batch_files=value(
                "OPENAI_ACCOUNT_IMPORT_MAX_BATCH_FILES", cls.max_batch_files
            ),
            max_batch_bytes=value(
                "OPENAI_ACCOUNT_IMPORT_MAX_BATCH_BYTES", cls.max_batch_bytes
            ),
            conversation_batch_size=value(
                "OPENAI_ACCOUNT_IMPORT_CONVERSATION_BATCH_SIZE",
                cls.conversation_batch_size,
            ),
            media_batch_size=value(
                "OPENAI_ACCOUNT_IMPORT_MEDIA_BATCH_SIZE", cls.media_batch_size
            ),
        )


@dataclass(frozen=True)
class StagedImportFile:
    relative_path: str
    data: bytes | None = None
    content_type: str | None = None
    stream: BinaryIO | None = None


def normalize_import_relative_path(value: str) -> str:
    """Return a canonical POSIX relative path or reject unsafe input."""

    raw = unicodedata.normalize("NFC", str(value or "").replace("\\", "/").strip())
    if not raw or "\x00" in raw:
        raise AccountImportError(
            "Import file path is empty or invalid.", code="invalid_relative_path"
        )
    if raw.startswith("/") or _WINDOWS_DRIVE_RE.match(raw):
        raise AccountImportError(
            "Absolute import file paths are not allowed.",
            code="absolute_path_rejected",
        )
    original_parts = raw.split("/")
    if any(part == ".." for part in original_parts):
        raise AccountImportError(
            "Import file path traversal is not allowed.",
            code="path_traversal_rejected",
        )
    parts = [part for part in original_parts if part not in {"", "."}]
    if not parts:
        raise AccountImportError(
            "Import file path is empty after normalization.",
            code="empty_relative_path",
        )
    if any(len(part.encode("utf-8")) > 255 for part in parts):
        raise AccountImportError(
            "Import file path contains an overlong component.",
            code="relative_path_too_long",
        )
    normalized = PurePosixPath(*parts).as_posix()
    if len(normalized.encode("utf-8")) > 1024:
        raise AccountImportError(
            "Import file path is too long.", code="relative_path_too_long"
        )
    return normalized


def _bounded_detail(value: dict[str, Any]) -> dict[str, Any]:
    bounded: dict[str, Any] = {}
    for key, item in value.items():
        if isinstance(item, str):
            bounded[str(key)] = item[:_DETAIL_TEXT_LIMIT]
        elif isinstance(item, (int, float, bool)) or item is None:
            bounded[str(key)] = item
        elif isinstance(item, list):
            bounded[str(key)] = item[:50]
        else:
            bounded[str(key)] = str(item)[:_DETAIL_TEXT_LIMIT]
    return bounded


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class OpenAIAccountImportService:
    """Own the durable account-import state machine and staged byte contract."""

    def __init__(
        self,
        *,
        db: GuardianDB | Any | None = None,
        storage: StorageManager | None = None,
        staging_storage: StorageManager | None = None,
        media_storage: StorageManager | None = None,
        enqueue_task: Callable[..., None] | None = None,
        enqueue_import_embedding_task: Callable[[dict[str, Any]], str] | None = None,
        emit_event: Callable[..., None] | None = None,
        limits: AccountImportLimits | None = None,
    ) -> None:
        resolved_db = db or load_guardian_db_from_env()
        if resolved_db is None:
            raise RuntimeError("Account import database is unavailable")
        self.db = resolved_db
        # ``storage`` remains a compatibility injection for focused tests. In
        # production, raw exports use a private persistent root and only
        # canonical media bytes use the signed /media surface.
        self.staging_storage = (
            staging_storage or storage or create_import_staging_storage_from_env()
        )
        self.media_storage = media_storage or storage or create_storage_from_env()
        if enqueue_task is None:
            from guardian.queue.account_import_queue import enqueue_account_import

            enqueue_task = enqueue_account_import
        self.enqueue_task = enqueue_task
        if enqueue_import_embedding_task is None:
            from guardian.queue.redis_queue import enqueue_chat_import_embed

            enqueue_import_embedding_task = enqueue_chat_import_embed
        self.enqueue_import_embedding_task = enqueue_import_embedding_task
        self.emit_event = emit_event or event_bus.emit_event
        self.limits = limits or AccountImportLimits.from_env()

    def _emit(
        self, topic: AccountImportEventType, payload: dict[str, Any], user_id: str
    ) -> None:
        try:
            self.emit_event(topic.value, payload, tenant_id=user_id)
        except Exception:
            logger.exception(
                "[account-import] event emission failed topic=%s job_id=%s",
                topic.value,
                payload.get("job_id"),
            )

    @staticmethod
    def _job_query(
        session: Session,
        job_id: str,
        user_id: str,
        *,
        for_update: bool = False,
    ):
        query = session.query(OpenAIAccountImportJob).filter(
            OpenAIAccountImportJob.id == str(job_id),
            OpenAIAccountImportJob.user_id == str(user_id),
        )
        return query.with_for_update() if for_update else query

    def _require_job(
        self,
        session: Session,
        job_id: str,
        user_id: str,
        *,
        for_update: bool = False,
    ) -> OpenAIAccountImportJob:
        job = self._job_query(session, job_id, user_id, for_update=for_update).first()
        if job is None:
            raise AccountImportError(
                "Account import job was not found.",
                code="account_import_not_found",
                status_code=404,
            )
        return job

    # Source-system tokens accepted by the durable account-import intake.
    # Adding a new family here requires a worker dispatch branch in
    # ``guardian.workers.account_import_worker``; the service layer is
    # source-system-agnostic beyond the allow-list.
    _SUPPORTED_SOURCE_SYSTEMS = frozenset({"openai", "anthropic"})

    def list_openai_sources(self, *, user_id: str) -> list[dict[str, str]]:
        with self.db.get_session() as session:
            rows = (
                session.query(OpenAIImportSource)
                .filter(OpenAIImportSource.user_id == user_id)
                .order_by(OpenAIImportSource.label, OpenAIImportSource.id)
                .all()
            )
            return [{"id": row.id, "label": row.label} for row in rows]

    def create_openai_source(self, *, user_id: str, label: str) -> dict[str, str]:
        label = label.strip()
        if not label or len(label) > 120 or any(ord(char) < 32 for char in label):
            raise AccountImportError(
                "Enter a logical OpenAI source label of 1 to 120 characters.",
                code="invalid_openai_import_source_label",
                status_code=422,
            )
        source_id = str(uuid.uuid4())
        with self.db.get_session() as session:
            session.add(OpenAIImportSource(id=source_id, user_id=user_id, label=label))
            session.commit()
        return {"id": source_id, "label": label}

    def create_job(
        self,
        *,
        user_id: str,
        total_file_count: int,
        total_byte_count: int,
        source_system: str = "openai",
        openai_import_source_id: str | None = None,
    ) -> dict[str, Any]:
        count = int(total_file_count)
        byte_count = int(total_byte_count)
        if count <= 0 or count > self.limits.max_files:
            raise AccountImportError(
                "Declared import file count is outside configured limits.",
                code="file_count_limit_exceeded",
            )
        if byte_count < 0 or byte_count > self.limits.max_total_bytes:
            raise AccountImportError(
                "Declared import byte count is outside configured limits.",
                code="total_size_limit_exceeded",
            )
        normalized_source_system = str(source_system).strip().lower()
        if normalized_source_system not in self._SUPPORTED_SOURCE_SYSTEMS:
            raise AccountImportError(
                "Only OpenAI and Anthropic account exports are supported by this intake.",
                code="unsupported_source_system",
            )
        if openai_import_source_id is not None and normalized_source_system != "openai":
            raise AccountImportError(
                "A logical OpenAI source is only valid for OpenAI imports.",
                code="invalid_openai_import_source",
                status_code=422,
            )
        job_id = str(uuid.uuid4())
        account_scope = hashlib.sha256(str(user_id).encode("utf-8")).hexdigest()[:16]
        locator = f"account-imports/{account_scope}/{job_id}"
        job = OpenAIAccountImportJob(
            id=job_id,
            user_id=str(user_id),
            source_system=normalized_source_system,
            openai_import_source_id=openai_import_source_id,
            status=AccountImportStatus.RECEIVING.value,
            staging_locator=locator,
            total_file_count=count,
            total_byte_count=byte_count,
            staged_manifest=[],
            warning_details=[],
            error_details=[],
            checkpoint={"conversation_ids": [], "media_paths": []},
        )
        with self.db.get_session() as session:
            if openai_import_source_id is not None:
                source = (
                    session.query(OpenAIImportSource.id)
                    .filter(
                        OpenAIImportSource.id == openai_import_source_id,
                        OpenAIImportSource.user_id == str(user_id),
                    )
                    .first()
                )
                if source is None:
                    raise AccountImportError(
                        "Selected OpenAI import source was not found.",
                        code="openai_import_source_not_found",
                        status_code=404,
                    )
                try:
                    general = ensure_account_general_project(session, str(user_id))
                    if general.archived_at is not None:
                        raise AccountProjectProvisioningError(
                            "general_archived", "Structural General is archived"
                        )
                except (AccountProjectProvisioningError, IntegrityError):
                    raise AccountImportError(
                        "This account's structural General Project needs review before import.",
                        code="openai_import_general_unavailable",
                        status_code=409,
                    ) from None
            session.add(job)
            session.commit()
            session.refresh(job)
            return self.serialize_job(job)

    def get_job(self, *, job_id: str, user_id: str) -> dict[str, Any]:
        job = OpenAIAccountImportJob
        with self.db.get_session() as session:
            row = (
                session.query(
                    job.id,
                    job.source_system,
                    job.openai_import_source_id,
                    job.source_export_fingerprint,
                    job.status,
                    job.total_file_count,
                    job.total_byte_count,
                    job.uploaded_file_count,
                    job.uploaded_byte_count,
                    job.imported_thread_count,
                    job.imported_message_count,
                    job.imported_media_count,
                    job.duplicate_count,
                    job.skipped_count,
                    job.warning_count,
                    job.failure_count,
                    job.warning_details,
                    job.error_details,
                    job.checkpoint["imported_document_count"]
                    .as_integer()
                    .label("imported_document_count"),
                    job.checkpoint["canonical_duplicate_count"]
                    .as_integer()
                    .label("canonical_duplicate_count"),
                    job.checkpoint["source_summary"].label("source_summary"),
                    job.created_at,
                    job.queued_at,
                    job.started_at,
                    job.updated_at,
                    job.completed_at,
                )
                .filter(job.id == str(job_id), job.user_id == str(user_id))
                .first()
            )
            if row is None:
                raise AccountImportError(
                    "Account import job was not found.",
                    code="account_import_not_found",
                    status_code=404,
                )
            values = dict(row._mapping)
            values["checkpoint"] = {
                "imported_document_count": values["imported_document_count"] or 0,
                "canonical_duplicate_count": values["canonical_duplicate_count"] or 0,
                "source_summary": values["source_summary"] or {},
            }
            return self.serialize_job(SimpleNamespace(**values))

    def get_upload_manifest(
        self, *, job_id: str, user_id: str, cursor: int = 0
    ) -> dict[str, Any]:
        """Owner-only receiving checkpoint. Never expose internal storage locators."""
        if not isinstance(cursor, int) or cursor < 0 or cursor > self.limits.max_files:
            raise AccountImportError(
                "Invalid manifest page.",
                code="invalid_manifest_cursor",
                status_code=422,
            )
        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id)
            items = job.staged_manifest or []
            result = {
                "job_id": job.id,
                "source_system": job.source_system,
                "status": job.status,
                "total_file_count": job.total_file_count,
                "total_byte_count": job.total_byte_count,
                "files": [],
            }
            # Bound each response by both item count and serialized bytes.
            # Keep the declared totals unchanged across pages.
            used = len(json.dumps(result, ensure_ascii=False).encode("utf-8"))
            next_cursor = cursor
            for item in items[cursor : cursor + 512]:
                entry = {
                    "path": item["path"],
                    "size": item["size"],
                    "sha256": item["sha256"],
                }
                entry_bytes = (
                    len(json.dumps(entry, ensure_ascii=False).encode("utf-8")) + 1
                )
                if result["files"] and used + entry_bytes > 190 * 1024:
                    break
                if used + entry_bytes > 190 * 1024:
                    raise AccountImportError(
                        "Manifest entry exceeds response budget.",
                        code="manifest_entry_too_large",
                        status_code=409,
                    )
                result["files"].append(entry)
                used += entry_bytes
                next_cursor += 1
            if next_cursor < len(items):
                result["next_cursor"] = next_cursor
            if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > 192 * 1024:
                raise AccountImportError(
                    "Manifest page exceeded response budget.",
                    code="manifest_page_too_large",
                    status_code=409,
                )
            return result

    def get_worker_job(self, *, job_id: str, user_id: str) -> dict[str, Any]:
        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id)
            return self.serialize_job(job, include_internal=True)

    def recover_incomplete_jobs(self) -> list[dict[str, str]]:
        """Return queued/running jobs for startup re-enqueue after a crash."""

        with self.db.get_session() as session:
            jobs = (
                session.query(OpenAIAccountImportJob)
                .filter(
                    OpenAIAccountImportJob.status.in_(
                        {
                            AccountImportStatus.QUEUED.value,
                            AccountImportStatus.RUNNING.value,
                        }
                    )
                )
                .order_by(OpenAIAccountImportJob.created_at.asc())
                .all()
            )
            return [
                {"job_id": str(job.id), "user_id": str(job.user_id)} for job in jobs
            ]

    @staticmethod
    def _describe_staged_file(item: StagedImportFile) -> tuple[int, str]:
        if item.data is not None:
            return len(item.data), hashlib.sha256(item.data).hexdigest()
        if item.stream is None:
            raise AccountImportError(
                "Import file has no readable content.",
                code="invalid_upload_content",
            )
        digest = hashlib.sha256()
        size = 0
        try:
            item.stream.seek(0)
            while True:
                chunk = item.stream.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                digest.update(chunk)
            item.stream.seek(0)
        except Exception as exc:
            raise AccountImportError(
                "Import file stream could not be read.",
                code="invalid_upload_content",
            ) from exc
        return size, digest.hexdigest()

    def stage_files(
        self,
        *,
        job_id: str,
        user_id: str,
        files: Sequence[StagedImportFile],
    ) -> dict[str, Any]:
        if not files or len(files) > self.limits.max_batch_files:
            raise AccountImportError(
                "Upload batch file count is outside configured limits.",
                code="batch_file_limit_exceeded",
            )
        normalized_batch: list[dict[str, Any]] = []
        batch_paths: dict[str, tuple[str, int]] = {}
        batch_bytes = 0
        for item in files:
            normalized_path = normalize_import_relative_path(item.relative_path)
            size, digest = self._describe_staged_file(item)
            batch_bytes += size
            if size > self.limits.max_file_bytes:
                raise AccountImportError(
                    f"Import file exceeds the configured per-file limit: {normalized_path}",
                    code="file_size_limit_exceeded",
                )
            previous = batch_paths.get(normalized_path)
            if previous is not None and previous != (digest, size):
                raise AccountImportError(
                    f"Conflicting duplicate import path: {normalized_path}",
                    code="conflicting_duplicate_path",
                )
            batch_paths[normalized_path] = (digest, size)
            normalized_batch.append(
                {
                    "path": normalized_path,
                    "size": size,
                    "sha256": digest,
                    "content_type": item.content_type,
                    "data": item.data,
                    "stream": item.stream,
                }
            )
        if batch_bytes > self.limits.max_batch_bytes:
            raise AccountImportError(
                "Upload batch byte count exceeds the configured limit.",
                code="batch_size_limit_exceeded",
            )

        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id, for_update=True)
            if job.status != AccountImportStatus.RECEIVING.value:
                raise AccountImportError(
                    "Account import is no longer accepting files.",
                    code="account_import_not_receiving",
                    status_code=409,
                )
            manifest = [dict(item) for item in (job.staged_manifest or [])]
            by_path = {str(item.get("path")): item for item in manifest}
            additions: list[dict[str, Any]] = []
            for item in normalized_batch:
                existing = by_path.get(item["path"])
                if existing is not None:
                    if (
                        str(existing.get("sha256")) != item["sha256"]
                        or int(existing.get("size", -1)) != item["size"]
                    ):
                        raise AccountImportError(
                            f"Conflicting duplicate import path: {item['path']}",
                            code="conflicting_duplicate_path",
                        )
                    # A matching staged path may be a transport replay after
                    # the response was lost. It is not a source duplicate.
                    continue
                additions.append(item)
                by_path[item["path"]] = item

            projected_files = len(manifest) + len(additions)
            projected_bytes = int(job.uploaded_byte_count or 0) + sum(
                int(item["size"]) for item in additions
            )
            if projected_files > int(job.total_file_count):
                raise AccountImportError(
                    "Uploaded file count exceeds the job declaration.",
                    code="declared_file_count_exceeded",
                )
            if projected_bytes > int(job.total_byte_count):
                raise AccountImportError(
                    "Uploaded byte count exceeds the job declaration.",
                    code="declared_byte_count_exceeded",
                )

            # A failed write leaves the manifest transaction uncommitted. Keep
            # any bytes already written: a retry can reuse these storage names.
            for item in additions:
                storage_name = f"{job.staging_locator}/{item['path']}"
                metadata = {
                    "job_id": job.id,
                    "relative_path": item["path"],
                }
                if item["data"] is not None:
                    storage_path = self.staging_storage.upload_file(
                        item["data"],
                        storage_name,
                        content_type=item.get("content_type"),
                        metadata=metadata,
                    )
                else:
                    storage_path = self.staging_storage.upload_stream(
                        item["stream"],
                        storage_name,
                        content_type=item.get("content_type"),
                        metadata=metadata,
                    )
                manifest.append(
                    {
                        "path": item["path"],
                        "size": item["size"],
                        "sha256": item["sha256"],
                        "content_type": item.get("content_type"),
                        "storage_path": storage_path,
                    }
                )
            job.staged_manifest = manifest
            job.uploaded_file_count = len(manifest)
            job.uploaded_byte_count = projected_bytes
            job.updated_at = _utcnow()

            # A commit exception can leave the manifest durable. Once commit
            # returns, any refresh or serialization error only affects the reply.
            session.commit()
            session.refresh(job)
            return self.serialize_job(job)

    def finalize_job(self, *, job_id: str, user_id: str) -> dict[str, Any]:
        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id, for_update=True)
            if job.status in {
                AccountImportStatus.QUEUED.value,
                AccountImportStatus.RUNNING.value,
                AccountImportStatus.COMPLETED.value,
                AccountImportStatus.COMPLETED_WITH_WARNINGS.value,
            }:
                return self.serialize_job(job)
            if job.status != AccountImportStatus.RECEIVING.value:
                raise AccountImportError(
                    "Account import cannot be finalized from its current state.",
                    code="account_import_invalid_state",
                    status_code=409,
                )
            if int(job.uploaded_file_count) != int(job.total_file_count) or int(
                job.uploaded_byte_count
            ) != int(job.total_byte_count):
                raise AccountImportError(
                    "All declared files must be staged before queue acceptance.",
                    code="staged_upload_incomplete",
                    status_code=409,
                )
            manifest = sorted(
                (dict(item) for item in (job.staged_manifest or [])),
                key=lambda item: str(item.get("path")),
            )
            fingerprint_input = [
                [item.get("path"), item.get("sha256"), item.get("size")]
                for item in manifest
            ]
            job.source_export_fingerprint = hashlib.sha256(
                json.dumps(
                    fingerprint_input,
                    separators=(",", ":"),
                    ensure_ascii=False,
                ).encode("utf-8")
            ).hexdigest()
            job.status = AccountImportStatus.QUEUED.value
            job.queued_at = _utcnow()
            job.updated_at = job.queued_at
            session.commit()
            session.refresh(job)
            accepted = self.serialize_job(job)

        try:
            self.enqueue_task(job_id, user_id=user_id)
        except Exception as exc:
            with self.db.get_session() as session:
                job = self._require_job(session, job_id, user_id, for_update=True)
                if job.status == AccountImportStatus.QUEUED.value:
                    job.status = AccountImportStatus.RECEIVING.value
                    job.queued_at = None
                    details = list(job.error_details or [])
                    details.append(
                        _bounded_detail(
                            {
                                "code": "queue_enqueue_failed",
                                "message": str(exc) or exc.__class__.__name__,
                            }
                        )
                    )
                    job.error_details = details[-_DETAIL_LIMIT:]
                    session.commit()
            raise AccountImportError(
                "The staged export could not be accepted by the background queue.",
                code="queue_enqueue_failed",
                status_code=503,
            ) from exc

        self._emit(
            AccountImportEventType.ACCEPTED,
            {
                "job_id": job_id,
                "status": AccountImportStatus.QUEUED.value,
                "file_count": accepted["total_file_count"],
                "byte_count": accepted["total_byte_count"],
            },
            user_id,
        )
        return accepted

    def mark_running(self, *, job_id: str, user_id: str) -> dict[str, Any]:
        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id, for_update=True)
            if job.status in {
                AccountImportStatus.COMPLETED.value,
                AccountImportStatus.COMPLETED_WITH_WARNINGS.value,
            }:
                return self.serialize_job(job)
            if job.status not in {
                AccountImportStatus.QUEUED.value,
                AccountImportStatus.RUNNING.value,
            }:
                raise AccountImportError(
                    "Account import worker received a job in an invalid state.",
                    code="account_import_invalid_state",
                    status_code=409,
                )
            first_start = job.started_at is None
            job.status = AccountImportStatus.RUNNING.value
            job.started_at = job.started_at or _utcnow()
            job.updated_at = _utcnow()
            session.commit()
            session.refresh(job)
            result = self.serialize_job(job)
        if first_start:
            self._emit(
                AccountImportEventType.RUNNING,
                {"job_id": job_id, "status": AccountImportStatus.RUNNING.value},
                user_id,
            )
        return result

    def materialize_staged_export(
        self, *, job_id: str, user_id: str, destination: Path
    ) -> dict[str, Any]:
        snapshot = self.get_worker_job(job_id=job_id, user_id=user_id)
        root = destination.resolve()
        root.mkdir(parents=True, exist_ok=True)
        locator = str(snapshot["staging_locator"]).strip("/")
        for index, item in enumerate(snapshot["staged_manifest"]):
            relative_path = normalize_import_relative_path(str(item.get("path") or ""))
            storage_path = str(item.get("storage_path") or "")
            normalized_storage_path = storage_path.replace("\\", "/")
            expected_storage_path = self.staging_storage.get_file_url(
                f"{locator}/{relative_path}"
            ).replace("\\", "/")
            if normalized_storage_path != expected_storage_path:
                raise AccountImportError(
                    "Staged manifest locator does not belong to this import job.",
                    code="staging_locator_mismatch",
                    status_code=500,
                )
            target = (root / relative_path).resolve()
            try:
                target.relative_to(root)
            except ValueError as exc:
                raise AccountImportError(
                    "Staged file escaped the import workspace.",
                    code="path_traversal_rejected",
                    status_code=500,
                ) from exc
            for attempt in range(3):
                self.staging_storage.download_to_path(storage_path, target)
                digest = hashlib.sha256()
                size = 0
                with target.open("rb") as staged_file:
                    while True:
                        chunk = staged_file.read(1024 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        digest.update(chunk)
                if digest.hexdigest() == str(item.get("sha256")) and size == int(
                    item.get("size")
                ):
                    break
                target.unlink(missing_ok=True)
                logger.warning(
                    "[account-import] materialized copy failed integrity check "
                    "job_id=%s file_index=%d attempt=%d",
                    job_id,
                    index,
                    attempt + 1,
                )
            else:
                raise AccountImportError(
                    f"Staged file integrity check failed: {relative_path}",
                    code="staged_file_integrity_failed",
                    status_code=500,
                )
        if (
            snapshot["status"] == AccountImportStatus.RUNNING.value
            and snapshot["source_system"] == "openai"
            and snapshot["openai_import_source_id"] is not None
        ):
            snapshot["_materialization"] = _ImportMaterialization(snapshot, root)
        return snapshot

    def record_conversation_batch(
        self, *, job_id: str, user_id: str, batch: dict[str, Any]
    ) -> dict[str, Any]:
        conversation_ids = [
            str(value)
            for value in batch.get("conversation_ids", [])
            if str(value).strip()
        ]
        conversation_counts = {
            str(item.get("conversation_id")): max(0, int(item.get("message_count", 0)))
            for item in batch.get("conversation_counts", [])
            if isinstance(item, dict) and str(item.get("conversation_id") or "").strip()
        }
        skipped_ids = [
            str(value)
            for value in batch.get("skipped_conversation_ids", [])
            if str(value).strip()
        ]
        unresolved_ids = set(batch.get("unresolved_grouping_ids") or [])
        attempted_ids = list(dict.fromkeys([*conversation_ids, *skipped_ids]))
        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id, for_update=True)
            checkpoint = dict(job.checkpoint or {})
            completed = list(checkpoint.get("conversation_ids") or [])
            seen = {str(value) for value in completed}
            newly_completed = [value for value in attempted_ids if value not in seen]
            completed.extend(newly_completed)
            checkpoint["conversation_ids"] = completed
            if job.openai_import_source_id is not None:
                accepted = list(
                    checkpoint.get("accepted_scoped_conversation_ids") or []
                )
                checkpoint["accepted_scoped_conversation_ids"] = list(
                    dict.fromkeys([*accepted, *conversation_ids])
                )
            job.checkpoint = checkpoint
            newly_imported = [
                value for value in conversation_ids if value in newly_completed
            ]
            thread_delta = (
                len(newly_imported)
                if conversation_counts
                else min(
                    len(newly_imported),
                    max(0, int(batch.get("threads_imported", 0))),
                )
            )
            message_delta = (
                sum(conversation_counts.get(value, 0) for value in newly_imported)
                if conversation_counts
                else (
                    max(0, int(batch.get("messages_imported", 0)))
                    if newly_imported
                    else 0
                )
            )
            duplicate_delta = max(
                0,
                thread_delta - max(0, int(batch.get("threads_imported", 0))),
            ) + max(
                0,
                message_delta - max(0, int(batch.get("messages_imported", 0))),
            )
            checkpoint["canonical_duplicate_count"] = (
                int(checkpoint.get("canonical_duplicate_count", 0)) + duplicate_delta
            )
            job.checkpoint = checkpoint
            newly_skipped = [value for value in skipped_ids if value in newly_completed]
            job.imported_thread_count = (
                int(job.imported_thread_count or 0) + thread_delta
            )
            job.imported_message_count = (
                int(job.imported_message_count or 0) + message_delta
            )
            job.duplicate_count = int(job.duplicate_count or 0) + duplicate_delta
            job.skipped_count = int(job.skipped_count or 0) + len(newly_skipped)
            if newly_skipped:
                details = list(job.warning_details or [])
                details.extend(
                    _bounded_detail(
                        {
                            "code": (
                                "openai_project_membership_unresolved"
                                if value in unresolved_ids
                                else "conversation_not_committed"
                            ),
                            "source_thread_id": value,
                            "message": (
                                "OpenAI Project membership is unresolved; conversation was not imported."
                                if value in unresolved_ids
                                else "Conversation could not be confirmed after ingestion."
                            ),
                        }
                    )
                    for value in newly_skipped
                )
                job.warning_details = details[-_DETAIL_LIMIT:]
                job.warning_count = int(job.warning_count or 0) + len(newly_skipped)
            job.updated_at = _utcnow()
            session.commit()
            session.refresh(job)
            result = self.serialize_job(job)
        if not newly_completed:
            return result
        self._emit(
            AccountImportEventType.BATCH_COMMITTED,
            {
                "job_id": job_id,
                "status": AccountImportStatus.RUNNING.value,
                "batch_kind": "conversations",
                "conversation_ids": [value[:255] for value in newly_imported[:50]],
                "threads_imported": thread_delta,
                "messages_imported": message_delta,
                "duplicates": duplicate_delta,
                "skipped": len(newly_skipped),
            },
            user_id,
        )
        return result

    def enqueue_pending_import_embeddings(
        self,
        *,
        job_id: str,
        user_id: str,
        conversation_ids: Sequence[str] | None = None,
    ) -> int:
        """Hand committed OpenAI messages to the derived import-embed queue.

        The durable job checkpoint and canonical pending rows are the recovery
        source. Redis enqueue is deliberately outside the database transaction:
        a replay may enqueue twice, and the embed worker upserts by canonical
        message ID so that replay cannot multiply Chroma records.
        """

        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id)
            if job.source_system != "openai":
                return 0
            openai_import_source_id = getattr(job, "openai_import_source_id", None)
            checkpoint_key = (
                "accepted_scoped_conversation_ids"
                if openai_import_source_id is not None
                else "conversation_ids"
            )
            committed = {
                str(value)
                for value in (job.checkpoint or {}).get(checkpoint_key, [])
                if str(value).strip()
            }
        requested = (
            {str(value) for value in conversation_ids if str(value).strip()}
            if conversation_ids is not None
            else committed
        )
        if not requested.issubset(committed):
            raise AccountImportError(
                "Embedding handoff referenced an uncommitted conversation.",
                code="embedding_handoff_uncommitted_conversation",
                status_code=409,
            )
        if not requested:
            return 0

        enqueued = 0
        cursor = 0
        while True:
            with self.db.get_session() as session:
                rows = (
                    session.query(ChatMessage, ChatThread, Project)
                    .join(ChatThread, ChatMessage.thread_id == ChatThread.id)
                    .join(Project, ChatThread.project_id == Project.id)
                    .filter(
                        ChatMessage.id > cursor,
                        ChatMessage.user_id == user_id,
                        ChatThread.user_id == user_id,
                        Project.user_id == user_id,
                        ChatThread.origin_system == "openai",
                        ChatThread.openai_import_source_id.is_not_distinct_from(
                            openai_import_source_id
                        ),
                        ChatMessage.extra_meta["source_thread_id"]
                        .as_string()
                        .in_(requested),
                        ChatMessage.extra_meta["embedding_status"].as_string()
                        == "pending",
                    )
                    .order_by(ChatMessage.id)
                    .limit(_IMPORT_EMBED_PAGE_SIZE)
                    .all()
                )
                payloads: list[dict[str, Any]] = []
                for message, thread, project in rows:
                    # Keep the canonical columns authoritative even when JSON
                    # provenance contains stale or conflicting user fields.
                    if (
                        message.user_id != user_id
                        or thread.user_id != user_id
                        or project.user_id != user_id
                        or thread.origin_system != "openai"
                        or message.thread_id != thread.id
                        or thread.project_id != project.id
                    ):
                        continue
                    provenance = dict(message.extra_meta or {})
                    if provenance.get("embedding_status") != "pending":
                        continue
                    source_thread_id = str(
                        provenance.get("source_thread_id") or ""
                    ).strip()
                    source_message_id = str(
                        provenance.get("source_message_id") or ""
                    ).strip()
                    if source_thread_id not in requested:
                        continue
                    if not source_message_id:
                        raise AccountImportError(
                            "Committed import message lacks source provenance.",
                            code="embedding_handoff_provenance_missing",
                            status_code=500,
                        )
                    content = str(message.content or "").strip()[
                        :_IMPORT_EMBED_TEXT_LIMIT
                    ]
                    if not content:
                        raise AccountImportError(
                            "Committed import message has no embeddable text.",
                            code="embedding_handoff_content_missing",
                            status_code=500,
                        )
                    timestamp = (
                        message.event_at.isoformat()
                        if message.event_at is not None
                        else str(provenance.get("source_created_at") or "")
                    )
                    meta: dict[str, Any] = {
                        "user_id": user_id,
                        "thread_id": int(thread.id),
                        "role": message.role,
                        "message_id": int(message.id),
                        "timestamp": timestamp,
                        "source_thread_id": source_thread_id,
                        "source_message_id": source_message_id,
                        "origin": "chatgpt_import",
                        "source": "chatgpt_import",
                    }
                    for key in (
                        "turn_index",
                        "source_created_at_inferred",
                        "source_conversation_template_id",
                        "source_gizmo_id",
                        "source_gizmo_type",
                        "era",
                        "canonical_filter_profile",
                    ):
                        value = provenance.get(key)
                        if isinstance(value, (str, int, float, bool)):
                            meta[key] = value
                    payloads.append(
                        {
                            "content": content,
                            "thread_id": int(thread.id),
                            "role": message.role,
                            "message_id": int(message.id),
                            "meta": meta,
                            "origin": "chatgpt_import",
                            "source": "chatgpt_import",
                        }
                    )
                if rows:
                    cursor = int(rows[-1][0].id)
            for payload in payloads:
                self.enqueue_import_embedding_task(payload)
                enqueued += 1
            if len(rows) < _IMPORT_EMBED_PAGE_SIZE:
                return enqueued

    def record_source_summary(
        self,
        *,
        job_id: str,
        user_id: str,
        summary: dict[str, int | bool],
    ) -> dict[str, Any]:
        """Persist bounded source-scope evidence before terminal classification."""

        bounded_summary = {
            "conversations_discovered": max(
                0, int(summary.get("conversations_discovered", 0))
            ),
            "conversations_accepted": max(
                0, int(summary.get("conversations_accepted", 0))
            ),
            "conversations_skipped": max(
                0, int(summary.get("conversations_skipped", 0))
            ),
            "conversations_failed": max(0, int(summary.get("conversations_failed", 0))),
            "conversation_transactions_committed": bool(
                summary.get("conversation_transactions_committed", False)
            ),
            "projects_identified": max(0, int(summary.get("projects_identified", 0))),
            "projects_created": max(0, int(summary.get("projects_created", 0))),
            "projects_reused": max(0, int(summary.get("projects_reused", 0))),
            "instruction_drafts_created": max(
                0, int(summary.get("instruction_drafts_created", 0))
            ),
            "unresolved_project_memberships": max(
                0, int(summary.get("unresolved_project_memberships", 0))
            ),
            "copied_extracted_text_count": max(
                0, int(summary.get("copied_extracted_text_count", 0))
            ),
            "reference_link_count": max(0, int(summary.get("reference_link_count", 0))),
            "unavailable_original_count": max(
                0, int(summary.get("unavailable_original_count", 0))
            ),
        }
        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id, for_update=True)
            checkpoint = dict(job.checkpoint or {})
            checkpoint["source_summary"] = bounded_summary
            job.checkpoint = checkpoint
            job.updated_at = _utcnow()
            session.commit()
            session.refresh(job)
            return self.serialize_job(job)

    def record_committed_conversation_totals(
        self,
        *,
        job_id: str,
        user_id: str,
        threads_imported: int,
        messages_imported: int,
        canonical_duplicate_count: int = 0,
        phase_key: str = "conversations",
    ) -> dict[str, Any]:
        """Durably credit canonical committed conversation totals onto the job.

        Provider-neutral aggregate accounting for import sources whose
        canonical writer returns authoritative committed thread/message totals
        (for example the Anthropic/Claude lane) instead of per-conversation
        batch checkpoints. The worker names the phase via ``phase_key``; the
        durable accounting semantics are source-agnostic.

        Idempotency is durable, not process-local: the first application
        records the credited totals in ``checkpoint["committed_conversation_totals"]``
        and increments the job counters; an exact replay of the same evidence
        leaves the totals unchanged; a replay that attempts materially
        different totals for the same phase fails closed with an explicit
        accounting inconsistency instead of overwriting or incrementing again.

        Zero totals record no checkpoint entry and credit nothing, so a
        legitimate zero-commit result still fails the existing
        no-committed-entities terminal guard and can be retried later.
        """

        threads = max(0, int(threads_imported))
        messages = max(0, int(messages_imported))
        duplicates = max(0, int(canonical_duplicate_count))
        normalized_key = str(phase_key or "").strip() or "conversations"
        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id, for_update=True)
            checkpoint = dict(job.checkpoint or {})
            recorded = list(checkpoint.get("committed_conversation_totals") or [])
            existing = next(
                (
                    entry
                    for entry in recorded
                    if str(entry.get("key")) == normalized_key
                ),
                None,
            )
            if existing is not None:
                existing_threads = max(0, int(existing.get("threads_imported", 0)))
                existing_messages = max(0, int(existing.get("messages_imported", 0)))
                existing_duplicates = max(
                    0, int(existing.get("canonical_duplicate_count", 0))
                )
                replay_matches_committed_corpus = (
                    threads == 0
                    and messages == 0
                    and duplicates
                    == existing_threads + existing_messages + existing_duplicates
                )
                if (existing_threads, existing_messages, existing_duplicates) != (
                    threads,
                    messages,
                    duplicates,
                ) and not replay_matches_committed_corpus:
                    raise AccountImportError(
                        "Committed conversation totals conflict with already "
                        f"recorded accounting for phase={normalized_key!r} "
                        f"(recorded {existing_threads} threads / "
                        f"{existing_messages} messages; replay attempted "
                        f"{threads} threads / {messages} messages).",
                        code="committed_totals_conflict",
                        status_code=409,
                    )
                session.refresh(job)
                return self.serialize_job(job)
            if threads or messages or duplicates:
                entry = {
                    "key": normalized_key,
                    "threads_imported": threads,
                    "messages_imported": messages,
                }
                if duplicates:
                    entry["canonical_duplicate_count"] = duplicates
                recorded.append(entry)
                checkpoint["committed_conversation_totals"] = recorded
                checkpoint["canonical_duplicate_count"] = (
                    int(checkpoint.get("canonical_duplicate_count", 0)) + duplicates
                )
                job.checkpoint = checkpoint
                flag_modified(job, "checkpoint")
                job.imported_thread_count = (
                    int(job.imported_thread_count or 0) + threads
                )
                job.imported_message_count = (
                    int(job.imported_message_count or 0) + messages
                )
                job.duplicate_count = int(job.duplicate_count or 0) + duplicates
                job.updated_at = _utcnow()
                session.commit()
                session.refresh(job)
            return self.serialize_job(job)

    def _resolve_import_project(self, session: Session, *, user_id: str) -> Project:
        project = (
            session.query(Project)
            .filter(
                Project.user_id == user_id,
                Project.system_role == "imports",
            )
            .first()
        )
        if project is not None:
            if project.archived_at is not None:
                raise AccountImportError(
                    "The account-owned Imports project is not active.",
                    code="imports_project_unavailable",
                    status_code=409,
                )
            return project
        suffix = hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:8]
        for index in range(100):
            name = "Imports" if index == 0 else f"Imports ({suffix}-{index})"
            occupied = (
                session.query(Project.id)
                .filter(Project.user_id == user_id, Project.name == name)
                .first()
            )
            if occupied is not None:
                active = (
                    session.query(Project)
                    .filter(
                        Project.user_id == user_id,
                        Project.name == name,
                        Project.archived_at.is_(None),
                    )
                    .first()
                )
                if active is not None:
                    return active
                continue
            project = Project(
                user_id=user_id,
                name=name,
                description="Account-owned imported conversations and documents",
                system_role="imports",
            )
            session.add(project)
            session.flush()
            return project
        raise AccountImportError(
            "Could not allocate an active account-owned Imports project.",
            code="imports_project_unavailable",
            status_code=409,
        )

    @staticmethod
    def _resolve_source_thread(
        session: Session,
        *,
        user_id: str,
        source_thread_id: str | None,
        origin_system: str = "openai",
        openai_import_source_id: str | None = None,
    ) -> ChatThread | None:
        if not source_thread_id:
            return None
        query = session.query(ChatThread).filter(
            ChatThread.user_id == user_id,
            ChatThread.origin_system == origin_system,
            session.query(ChatMessage.id)
            .filter(
                ChatMessage.thread_id == ChatThread.id,
                ChatMessage.extra_meta["source_thread_id"].as_string()
                == source_thread_id,
            )
            .exists(),
        )
        rows = query.order_by(ChatThread.id).with_for_update(of=ChatThread).all()
        if any(
            row.openai_import_source_id != openai_import_source_id for row in rows
        ) or (openai_import_source_id is not None and len(rows) > 1):
            raise AccountImportError(
                "Attachment conversation belongs to a different or legacy import source.",
                code="openai_attachment_source_conflict",
                status_code=409,
            )
        return rows[0] if rows else None

    def _resolve_attachment_project(
        self,
        session: Session,
        *,
        user_id: str,
        source_thread: ChatThread | None,
        openai_import_source_id: str | None,
        origin_system: str,
        source_project_id: str | None = None,
        source_project_status: str | None = None,
    ) -> Project:
        if origin_system == "anthropic":
            from guardian.core.anthropic_import_routing import (
                ANTHROPIC_LOGICAL_SOURCE,
                ANTHROPIC_PROVIDER,
            )

            if source_project_id and source_project_status in (
                None,
                "identified",
                "verified_explicit_source_id",
            ):
                binding = (
                    session.query(ImportedProjectBinding)
                    .filter_by(
                        user_id=user_id,
                        provider=ANTHROPIC_PROVIDER,
                        logical_source=ANTHROPIC_LOGICAL_SOURCE,
                        source_project_id=source_project_id,
                    )
                    .with_for_update()
                    .one_or_none()
                )
                if binding is not None and binding.project_id is not None:
                    project = (
                        session.query(Project)
                        .filter(
                            Project.id == binding.project_id,
                            Project.user_id == user_id,
                            Project.system_role.is_(None),
                            Project.archived_at.is_(None),
                        )
                        .with_for_update()
                        .one_or_none()
                    )
                    if project is not None:
                        return project

            if source_thread is not None and source_thread.project_id is not None:
                project = (
                    session.query(Project)
                    .filter(
                        Project.id == source_thread.project_id,
                        Project.user_id == user_id,
                        Project.system_role.is_(None),
                        Project.archived_at.is_(None),
                    )
                    .with_for_update()
                    .one_or_none()
                )
                if project is not None:
                    return project
            return self._resolve_import_project(session, user_id=user_id)
        query = (
            session.query(Project).filter(
                Project.id == source_thread.project_id,
                Project.user_id == user_id,
            )
            if source_thread is not None and source_thread.project_id is not None
            else None
        )
        if openai_import_source_id is not None:
            project = (
                query.filter(Project.archived_at.is_(None)).with_for_update().first()
                if query is not None
                else None
            )
            if project is None:
                raise AccountImportError(
                    "Attachment has no confirmed conversation in an active owned Project.",
                    code="unresolved_openai_attachment_project",
                    status_code=409,
                )
            return project
        project = query.first() if query is not None else None
        return project or self._resolve_import_project(session, user_id=user_id)

    @staticmethod
    def _require_scoped_attachment_evidence(
        job: OpenAIAccountImportJob,
        evidence: OpenAIExportImageEvidence,
    ) -> None:
        if job.openai_import_source_id is not None and (
            not evidence.source_thread_id
            or evidence.source_thread_id
            not in (
                (job.checkpoint or {}).get("accepted_scoped_conversation_ids") or []
            )
        ):
            raise AccountImportError(
                "Attachment has no accepted conversation in this selected-source import.",
                code="unresolved_openai_attachment_source",
                status_code=409,
            )

    @staticmethod
    def _refuse_cross_project_asset_replay(
        session: Session,
        *,
        source_thread: ChatThread,
        project: Project,
        media_kind: str,
        content_hash: str,
    ) -> None:
        # A real user move can outlive the original asset's Project. Never
        # clone that asset into a new Project as a side effect of re-import.
        earlier = (
            session.query(MediaAsset.id)
            .filter(
                MediaAsset.user_id == source_thread.user_id,
                MediaAsset.thread_id == source_thread.id,
                MediaAsset.project_id != project.id,
                MediaAsset.media_kind == media_kind,
                MediaAsset.provenance == "imported",
                MediaAsset.content_hash == content_hash,
            )
            .first()
        )
        if earlier is not None:
            raise AccountImportError(
                "Existing attachment remains in another Project after the conversation moved.",
                code="openai_attachment_placement_conflict",
                status_code=409,
            )

    def import_image_record(
        self,
        *,
        job_id: str,
        user_id: str,
        record: OpenAIExportFileRecord,
        evidence: OpenAIExportImageEvidence,
    ) -> dict[str, Any]:
        if record.detected_kind not in {
            "image_png",
            "image_jpeg",
            "image_gif",
            "image_webp",
        }:
            raise AccountImportError(
                "Only supported image records may enter image ingestion.",
                code="unsupported_media_kind",
            )
        data = Path(record.absolute_path).read_bytes()
        content_hash = compute_content_hash(data)
        mime_type = guess_mime_type(record) or "application/octet-stream"
        source_tag = evidence.source_tag
        if source_tag not in {"generated", "uploaded", "unclassified"}:
            source_tag = "unclassified"

        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id)
            self._require_scoped_attachment_evidence(job, evidence)
            source_thread = self._resolve_source_thread(
                session,
                user_id=user_id,
                source_thread_id=evidence.source_thread_id,
                openai_import_source_id=job.openai_import_source_id,
            )
            project = self._resolve_attachment_project(
                session,
                user_id=user_id,
                source_thread=source_thread,
                openai_import_source_id=job.openai_import_source_id,
                origin_system=origin_system,
            )
            if job.openai_import_source_id is not None:
                assert source_thread is not None
                self._refuse_cross_project_asset_replay(
                    session,
                    source_thread=source_thread,
                    project=project,
                    media_kind="image",
                    content_hash=content_hash,
                )
            existing = find_existing_asset(
                session,
                project_id=int(project.id),
                media_kind="image",
                provenance="imported",
                content_hash=content_hash,
            )
            if existing is not None and str(existing.user_id) != user_id:
                raise AccountImportError(
                    "Canonical media ownership did not match the import account.",
                    code="media_account_scope_mismatch",
                    status_code=500,
                )
            if (
                job.openai_import_source_id is not None
                and existing is not None
                and existing.thread_id != source_thread.id
            ):
                raise AccountImportError(
                    "This image is already attached to a different conversation in this Project.",
                    code="openai_attachment_placement_conflict",
                    status_code=409,
                )
            relationships = evidence.relationships or (
                OpenAIExportImageRelationship(
                    source_thread_id=evidence.source_thread_id,
                    source_message_id=evidence.source_message_id,
                    evidence_kind=evidence.evidence_kind,
                ),
            )
            lineages = [
                {
                    "import_job_id": job_id,
                    "source_relative_path": record.path,
                    "source_export_id": job.source_export_fingerprint,
                    "source_message_id": relationship.source_message_id,
                    "source_thread_id": relationship.source_thread_id,
                    "evidence_kind": relationship.evidence_kind,
                    "source_tag": source_tag,
                }
                for relationship in relationships
            ]
            asset_created = existing is None
            if existing is None:
                identity = compute_identity(
                    file_data=data,
                    media_kind="image",
                    provenance=(
                        "generated" if source_tag == "generated" else "uploaded"
                    ),
                    human_label=source_label_from_filename(
                        record.path, fallback="openai-export-image"
                    ),
                    original_filename=Path(record.path).name,
                    mime_type=mime_type,
                    first_seen_at=job.created_at or utcnow(),
                    content_hash=content_hash,
                )
                src_url = self.media_storage.upload_file(
                    data,
                    f"{identity.storage_prefix}{identity.system_name}",
                    content_type=mime_type,
                    metadata={"import_job_id": job_id, "source_path": record.path},
                )
                existing = MediaAsset(
                    id=str(uuid.uuid4()),
                    project_id=int(project.id),
                    thread_id=source_thread.id if source_thread is not None else None,
                    user_id=user_id,
                    media_kind="image",
                    provenance="imported",
                    source_tag=source_tag,
                    content_hash=identity.content_hash,
                    deterministic_id=identity.deterministic_id,
                    normalized_slug=identity.normalized_slug,
                    system_name=identity.system_name,
                    storage_prefix=identity.storage_prefix,
                    src_url=src_url,
                    mime_type=mime_type,
                    filesize=len(data),
                    import_job_id=job_id,
                    source_relative_path=record.path,
                    source_export_id=job.source_export_fingerprint,
                    source_message_id=evidence.source_message_id,
                    source_thread_id=evidence.source_thread_id,
                    import_lineage=lineages,
                )
                session.add(existing)
                session.flush()
            else:
                current_lineage = list(existing.import_lineage or [])
                for lineage in lineages:
                    if lineage not in current_lineage:
                        current_lineage.append(lineage)
                existing.import_lineage = current_lineage[-_DETAIL_LIMIT:]
                if existing.source_tag != source_tag:
                    existing.source_tag = "unclassified"
                existing.import_job_id = existing.import_job_id or job_id
                existing.source_relative_path = (
                    existing.source_relative_path or record.path
                )
                existing.source_export_id = (
                    existing.source_export_id or job.source_export_fingerprint
                )
                existing.source_message_id = (
                    existing.source_message_id or evidence.source_message_id
                )
                existing.source_thread_id = (
                    existing.source_thread_id or evidence.source_thread_id
                )
                if source_thread is not None and existing.thread_id is None:
                    existing.thread_id = source_thread.id

            ensure_asset_alias(
                session,
                asset_id=existing.id,
                alias=Path(record.path).name,
                alias_type="original_name",
            )

            effective_source_tag = str(existing.source_tag or "unclassified")
            generated_image = (
                session.query(GeneratedImage)
                .filter(GeneratedImage.asset_id == existing.id)
                .first()
            )
            uploaded_image = (
                session.query(UploadedImage)
                .filter(UploadedImage.asset_id == existing.id)
                .first()
            )
            if generated_image is not None and str(generated_image.user_id) != user_id:
                raise AccountImportError(
                    "Generated image ownership did not match the import account.",
                    code="media_account_scope_mismatch",
                    status_code=500,
                )
            if uploaded_image is not None and str(uploaded_image.user_id) != user_id:
                raise AccountImportError(
                    "Uploaded image ownership did not match the import account.",
                    code="media_account_scope_mismatch",
                    status_code=500,
                )
            metadata_created = False
            if effective_source_tag == "generated":
                if uploaded_image is not None and uploaded_image.deleted_at is None:
                    uploaded_image.deleted_at = _utcnow()
                image = generated_image
                if image is None:
                    image = GeneratedImage(
                        id=str(uuid.uuid4()),
                        asset_id=existing.id,
                        project_id=int(project.id),
                        thread_id=(
                            source_thread.id if source_thread is not None else None
                        ),
                        user_id=user_id,
                        src_url=existing.src_url,
                        prompt=evidence.prompt or "",
                        model=evidence.model or "openai-export",
                    )
                    session.add(image)
                    metadata_created = True
                elif image.deleted_at is not None:
                    image.deleted_at = None
            else:
                if generated_image is not None and generated_image.deleted_at is None:
                    generated_image.deleted_at = _utcnow()
                image = uploaded_image
                if image is None:
                    image = UploadedImage(
                        id=str(uuid.uuid4()),
                        asset_id=existing.id,
                        project_id=int(project.id),
                        thread_id=(
                            source_thread.id if source_thread is not None else None
                        ),
                        user_id=user_id,
                        src_url=existing.src_url,
                        filename=Path(record.path).name,
                        filesize=len(data),
                        mime_type=mime_type,
                        source_tag=effective_source_tag,
                    )
                    session.add(image)
                    metadata_created = True
                else:
                    image.deleted_at = None
                    image.source_tag = effective_source_tag
            if source_thread is not None and image.thread_id is None:
                image.thread_id = source_thread.id
            session.commit()
            return {
                "path": record.path,
                "asset_id": existing.id,
                "media_id": image.id,
                "source_tag": effective_source_tag,
                "evidence_kind": evidence.evidence_kind,
                "thread_id": source_thread.id if source_thread is not None else None,
                "created": bool(asset_created or metadata_created),
                "duplicate": not bool(asset_created or metadata_created),
            }

    def import_pdf_record(
        self,
        *,
        job_id: str,
        user_id: str,
        record: OpenAIExportFileRecord,
        evidence: OpenAIExportImageEvidence,
    ) -> dict[str, Any]:
        """Store a magic-verified PDF through canonical imported media/document rows."""
        if record.detected_kind != "pdf":
            raise AccountImportError(
                "Only PDF records may enter PDF ingestion.",
                code="unsupported_media_kind",
            )
        data = Path(record.absolute_path).read_bytes()
        if not data.startswith(b"%PDF-"):
            raise AccountImportError(
                "Document bytes did not match the detected PDF type.",
                code="unsupported_media_kind",
            )
        content_hash = compute_content_hash(data)
        filename = Path(record.path).name
        source_tag = (
            evidence.source_tag
            if evidence.source_tag in {"generated", "uploaded", "unclassified"}
            else "unclassified"
        )
        try:
            parsed_text = extract_pdf_text(data)
        except PdfTextExtractionError:
            parsed_text = None

        return self._import_document_bytes(
            job_id=job_id,
            user_id=user_id,
            path=record.path,
            filename=filename,
            data=data,
            mime_type="application/pdf",
            parsed_text=parsed_text,
            evidence=evidence,
            origin_system="openai",
        )

    def import_text_document_record(
        self,
        *,
        job_id: str,
        user_id: str,
        path: str,
        source_filename: str,
        content: str,
        source_thread_id: str | None,
        source_message_id: str | None,
        source_project_id: str | None,
        source_document_id: str | None,
        source_project_status: str | None = None,
        materialization: str = "copied_extracted_text",
    ) -> dict[str, Any]:
        """Persist source-provided extracted text as an imported derivative document."""
        if not isinstance(content, str) or not content.strip():
            raise AccountImportError(
                "Source document contained no recoverable text.",
                code="document_text_unavailable",
            )
        path = normalize_import_relative_path(path)
        source_filename = Path(source_filename or "document").name
        evidence = OpenAIExportImageEvidence(
            source_tag="unclassified",
            source_thread_id=source_thread_id,
            source_message_id=source_message_id,
            evidence_kind="source_extracted_text",
        )
        return self._import_document_bytes(
            job_id=job_id,
            user_id=user_id,
            path=path,
            filename=f"{source_filename}.extracted.txt",
            data=content.encode("utf-8"),
            mime_type="text/plain",
            parsed_text=content,
            evidence=evidence,
            origin_system="anthropic",
            lineage_extra={
                "source_filename": source_filename,
                "source_project_id": source_project_id,
                "source_document_id": source_document_id,
                "materialization": materialization,
            },
            source_project_id=source_project_id,
            source_project_status=source_project_status,
        )

    def _import_document_bytes(
        self,
        *,
        job_id: str,
        user_id: str,
        path: str,
        filename: str,
        data: bytes,
        mime_type: str,
        parsed_text: str | None,
        evidence: OpenAIExportImageEvidence,
        origin_system: str,
        lineage_extra: dict[str, Any] | None = None,
        source_project_id: str | None = None,
        source_project_status: str | None = None,
    ) -> dict[str, Any]:
        content_hash = compute_content_hash(data)
        source_tag = (
            evidence.source_tag
            if evidence.source_tag in {"generated", "uploaded", "unclassified"}
            else "unclassified"
        )

        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id)
            self._require_scoped_attachment_evidence(job, evidence)
            source_thread = self._resolve_source_thread(
                session,
                user_id=user_id,
                source_thread_id=evidence.source_thread_id,
                openai_import_source_id=job.openai_import_source_id,
                origin_system=origin_system,
            )
            project = self._resolve_attachment_project(
                session,
                user_id=user_id,
                source_thread=source_thread,
                openai_import_source_id=job.openai_import_source_id,
                origin_system=origin_system,
                source_project_id=source_project_id,
                source_project_status=source_project_status,
            )
            if job.openai_import_source_id is not None:
                assert source_thread is not None
                self._refuse_cross_project_asset_replay(
                    session,
                    source_thread=source_thread,
                    project=project,
                    media_kind="document",
                    content_hash=content_hash,
                )
            asset = find_existing_asset(
                session,
                project_id=int(project.id),
                media_kind="document",
                provenance="imported",
                content_hash=content_hash,
            )
            if asset is not None and str(asset.user_id) != user_id:
                raise AccountImportError(
                    "Canonical document ownership did not match the import account.",
                    code="media_account_scope_mismatch",
                    status_code=500,
                )
            relationships = evidence.relationships or (
                OpenAIExportImageRelationship(
                    source_thread_id=evidence.source_thread_id,
                    source_message_id=evidence.source_message_id,
                    evidence_kind=evidence.evidence_kind,
                ),
            )
            lineage = [
                {
                    "import_job_id": job_id,
                    "source_relative_path": path,
                    "source_export_id": job.source_export_fingerprint,
                    "source_message_id": relation.source_message_id,
                    "source_thread_id": relation.source_thread_id,
                    "evidence_kind": relation.evidence_kind,
                    "source_tag": source_tag,
                    **(lineage_extra or {}),
                }
                for relation in relationships
            ]
            asset_created = asset is None
            if asset is None:
                identity = compute_identity(
                    file_data=data,
                    media_kind="document",
                    provenance="uploaded",
                    human_label=source_label_from_filename(
                        filename, fallback="imported-document"
                    ),
                    original_filename=None,
                    mime_type=mime_type,
                    first_seen_at=job.created_at or utcnow(),
                    content_hash=content_hash,
                )
                src_url = self.media_storage.upload_file(
                    data,
                    f"{identity.storage_prefix}{identity.system_name}",
                    content_type=mime_type,
                    metadata={"import_job_id": job_id, "source_path": path},
                )
                asset = MediaAsset(
                    id=str(uuid.uuid4()),
                    project_id=int(project.id),
                    thread_id=source_thread.id if source_thread is not None else None,
                    user_id=user_id,
                    media_kind="document",
                    provenance="imported",
                    source_tag=source_tag,
                    content_hash=identity.content_hash,
                    deterministic_id=identity.deterministic_id,
                    normalized_slug=identity.normalized_slug,
                    system_name=identity.system_name,
                    storage_prefix=identity.storage_prefix,
                    src_url=src_url,
                    mime_type=mime_type,
                    filesize=len(data),
                    import_job_id=job_id,
                    source_relative_path=path,
                    source_export_id=job.source_export_fingerprint,
                    source_message_id=evidence.source_message_id,
                    source_thread_id=evidence.source_thread_id,
                    import_lineage=lineage,
                )
                session.add(asset)
                session.flush()
            else:
                current = list(asset.import_lineage or [])
                for item in lineage:
                    if item not in current:
                        current.append(item)
                asset.import_lineage = current[-_DETAIL_LIMIT:]
                if asset.source_tag != source_tag:
                    asset.source_tag = "unclassified"
                if source_thread is not None and asset.thread_id is None:
                    asset.thread_id = source_thread.id
            ensure_asset_alias(
                session,
                asset_id=asset.id,
                alias=filename,
                alias_type="original_name",
            )
            document = (
                session.query(UploadedDocument)
                .filter(
                    UploadedDocument.asset_id == asset.id,
                    UploadedDocument.deleted_at.is_(None),
                )
                .first()
            )
            document_created = document is None
            if document is None:
                document = UploadedDocument(
                    id=str(uuid.uuid4()),
                    asset_id=asset.id,
                    project_id=int(project.id),
                    thread_id=source_thread.id if source_thread is not None else None,
                    user_id=user_id,
                    filename=filename,
                    filesize=len(data),
                    mime_type=mime_type,
                    src_url=asset.src_url,
                    source_tag=str(asset.source_tag or "unclassified"),
                    parsed_text=parsed_text,
                    embedding_status="pending" if parsed_text else "failed",
                    embedding_error=None if parsed_text else "parsed_text_missing",
                    embedding_completed_at=None if parsed_text else _utcnow(),
                )
                session.add(document)
                session.flush()
            elif str(document.user_id) != user_id:
                raise AccountImportError(
                    "Canonical document ownership did not match the import account.",
                    code="media_account_scope_mismatch",
                    status_code=500,
                )
            if source_thread is not None and document.thread_id is None:
                document.thread_id = source_thread.id
            if (
                source_thread is not None
                and session.query(ThreadDocument.id)
                .filter_by(
                    thread_id=source_thread.id,
                    document_id=document.id,
                    relation="attached",
                )
                .first()
                is None
            ):
                session.add(
                    ThreadDocument(
                        thread_id=source_thread.id,
                        document_id=document.id,
                        relation="attached",
                    )
                )
            if (
                session.query(ProjectDocumentLink.id)
                .filter_by(
                    project_id=int(project.id),
                    document_id=document.id,
                    document_type="uploaded",
                )
                .first()
                is None
            ):
                session.add(
                    ProjectDocumentLink(
                        project_id=int(project.id),
                        document_id=document.id,
                        document_type="uploaded",
                        attached_by=user_id,
                    )
                )
            session.commit()
            return {
                "path": path,
                "asset_id": asset.id,
                "media_id": document.id,
                "media_kind": "document",
                "source_tag": str(asset.source_tag or "unclassified"),
                "thread_id": source_thread.id if source_thread is not None else None,
                "text_extracted": bool(document.parsed_text),
                "created": bool(asset_created or document_created),
                "duplicate": not bool(asset_created or document_created),
            }

    def record_media_batch(
        self,
        *,
        job_id: str,
        user_id: str,
        results: Sequence[dict[str, Any]],
        skipped: Sequence[dict[str, Any]] = (),
        warnings: Sequence[dict[str, Any]] = (),
    ) -> dict[str, Any]:
        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id, for_update=True)
            checkpoint = dict(job.checkpoint or {})
            media_paths = list(checkpoint.get("media_paths") or [])
            seen = {str(value) for value in media_paths}
            credited_results = [
                item
                for item in results
                if item.get("path") and str(item["path"]) not in seen
            ]
            credited_skips = [
                item
                for item in skipped
                if item.get("path") and str(item["path"]) not in seen
            ]
            committed_paths = list(
                dict.fromkeys(
                    [
                        *(str(item["path"]) for item in credited_results),
                        *(str(item["path"]) for item in credited_skips),
                    ]
                )
            )
            media_paths.extend(committed_paths)
            checkpoint["media_paths"] = media_paths
            warning_keys = list(checkpoint.get("warning_keys") or [])
            seen_warning_keys = {str(value) for value in warning_keys}
            credited_warnings: list[dict[str, Any]] = []
            for item in warnings:
                key = json.dumps(_bounded_detail(item), sort_keys=True)
                if key in seen_warning_keys:
                    continue
                seen_warning_keys.add(key)
                warning_keys.append(key)
                credited_warnings.append(item)
            checkpoint["warning_keys"] = warning_keys[-_DETAIL_LIMIT:]
            job.checkpoint = checkpoint
            imported_count = sum(1 for item in credited_results if item.get("created"))
            document_count = sum(
                1
                for item in credited_results
                if item.get("media_kind") == "document" and item.get("created")
            )
            checkpoint["imported_document_count"] = (
                int(checkpoint.get("imported_document_count", 0)) + document_count
            )
            duplicate_count = sum(
                1 for item in credited_results if item.get("duplicate")
            )
            checkpoint["canonical_duplicate_count"] = (
                int(checkpoint.get("canonical_duplicate_count", 0)) + duplicate_count
            )
            job.checkpoint = checkpoint
            job.imported_media_count = (
                int(job.imported_media_count or 0) + imported_count
            )
            job.duplicate_count = int(job.duplicate_count or 0) + duplicate_count
            job.skipped_count = int(job.skipped_count or 0) + len(credited_skips)
            details = list(job.warning_details or [])
            details.extend(_bounded_detail(item) for item in credited_warnings)
            details.extend(_bounded_detail(item) for item in credited_skips)
            job.warning_details = details[-_DETAIL_LIMIT:]
            job.warning_count = (
                int(job.warning_count or 0)
                + len(credited_warnings)
                + len(credited_skips)
            )
            job.updated_at = _utcnow()
            session.commit()
            session.refresh(job)
            result = self.serialize_job(job)
        if not credited_results and not credited_skips and not credited_warnings:
            return result
        self._emit(
            AccountImportEventType.BATCH_COMMITTED,
            {
                "job_id": job_id,
                "status": AccountImportStatus.RUNNING.value,
                "batch_kind": "media",
                "media_ids": [
                    str(item.get("media_id"))
                    for item in credited_results[:50]
                    if item.get("media_id")
                ],
                "imported_media": imported_count,
                "duplicates": duplicate_count,
                "skipped": len(credited_skips),
            },
            user_id,
        )
        return result

    def complete_job(self, *, job_id: str, user_id: str) -> dict[str, Any]:
        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id, for_update=True)
            if job.status in {
                AccountImportStatus.COMPLETED.value,
                AccountImportStatus.COMPLETED_WITH_WARNINGS.value,
                AccountImportStatus.FAILED.value,
            }:
                return self.serialize_job(job)
            committed_entity_count = (
                int(job.imported_thread_count or 0)
                + int(job.imported_message_count or 0)
                + int(job.imported_media_count or 0)
            )
            canonical_duplicate_count = int(
                (job.checkpoint or {}).get("canonical_duplicate_count", 0)
            )
            source_summary = (job.checkpoint or {}).get("source_summary") or {}
            if (
                source_summary
                and int(source_summary.get("conversations_discovered", 0)) == 0
            ):
                raise AccountImportError(
                    "The selected export yielded no conversations.",
                    code=AccountImportErrorCode.NO_COMMITTED_ENTITIES.value,
                    status_code=500,
                )
            if committed_entity_count == 0 and canonical_duplicate_count == 0:
                raise AccountImportError(
                    "The export finished processing, but no canonical entities were committed.",
                    code=AccountImportErrorCode.NO_COMMITTED_ENTITIES.value,
                    status_code=500,
                )
            has_warnings = (
                int(job.warning_count or 0) > 0
                or int(job.skipped_count or 0) > 0
                or int(job.duplicate_count or 0) > 0
            )
            job.status = (
                AccountImportStatus.COMPLETED_WITH_WARNINGS.value
                if has_warnings
                else AccountImportStatus.COMPLETED.value
            )
            job.completed_at = _utcnow()
            job.updated_at = job.completed_at
            session.commit()
            session.refresh(job)
            result = self.serialize_job(job)
        self._emit(
            AccountImportEventType.COMPLETED,
            {
                "job_id": job_id,
                "status": result["status"],
                "threads_imported": result["imported_thread_count"],
                "messages_imported": result["imported_message_count"],
                "media_imported": result["imported_media_count"],
                "warnings": result["warning_count"],
            },
            user_id,
        )
        return result

    def fail_job(
        self,
        *,
        job_id: str,
        user_id: str,
        code: str,
        message: str,
    ) -> dict[str, Any]:
        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id, for_update=True)
            if job.status in {
                AccountImportStatus.COMPLETED.value,
                AccountImportStatus.COMPLETED_WITH_WARNINGS.value,
                AccountImportStatus.FAILED.value,
            }:
                return self.serialize_job(job)
            details = list(job.error_details or [])
            details.append(_bounded_detail({"code": code, "message": message}))
            job.error_details = details[-_DETAIL_LIMIT:]
            job.failure_count = int(job.failure_count or 0) + 1
            job.status = AccountImportStatus.FAILED.value
            job.completed_at = _utcnow()
            job.updated_at = job.completed_at
            session.commit()
            session.refresh(job)
            result = self.serialize_job(job)
        self._emit(
            AccountImportEventType.FAILED,
            {
                "job_id": job_id,
                "status": AccountImportStatus.FAILED.value,
                "error_code": str(code)[:100],
            },
            user_id,
        )
        return result

    @staticmethod
    def _is_zero_write_job(job: OpenAIAccountImportJob) -> tuple[bool, str | None]:
        """Return (is_zero_write, reason) for a failed job."""

        counters: list[tuple[str, int]] = [
            ("imported_thread_count", int(job.imported_thread_count or 0)),
            ("imported_message_count", int(job.imported_message_count or 0)),
            ("imported_media_count", int(job.imported_media_count or 0)),
        ]
        for name, value in counters:
            if value < 0:
                return False, f"malformed counter {name}={value}"
            if value > 0:
                return False, f"positive {name}={value}"

        return True, None

    def _staging_payload_exists(self, *, job: OpenAIAccountImportJob) -> bool:
        """Verify at least one substantive staged file exists beneath the canonical root."""

        locator = str(job.staging_locator or "").strip("/")
        manifest = list(job.staged_manifest or [])
        if not locator or not manifest:
            return False
        try:
            for item in manifest[:5]:
                path = item.get("path") or item.get("relative_path") or ""
                if not path:
                    continue
                storage_name = f"{locator}/{path}"
                if self.staging_storage.file_exists(storage_name):
                    return True
        except Exception:
            return False
        return False

    def retry_failed_account_import(
        self,
        *,
        job_id: str,
        user_id: str,
    ) -> dict[str, Any]:
        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id, for_update=True)

            if job.status != AccountImportStatus.FAILED.value:
                raise AccountImportError(
                    "Only failed jobs may be retried.",
                    code="account_import_not_failed",
                    status_code=409,
                )

            is_zero_write, zero_reason = self._is_zero_write_job(job)
            if not is_zero_write:
                raise AccountImportError(
                    f"This import cannot be retried: {zero_reason}",
                    code=AccountImportErrorCode.RETRY_NOT_ZERO_WRITE.value,
                    status_code=409,
                )

            if not self._staging_payload_exists(job=job):
                raise AccountImportError(
                    "The staged import data is unavailable from the active "
                    "Codexify staging root and must be uploaded or restaged "
                    "before retry.",
                    code=AccountImportErrorCode.RESTAGING_REQUIRED.value,
                    status_code=409,
                )

            checkpoint = dict(job.checkpoint or {})
            retry_attempts: list[dict[str, Any]] = list(
                checkpoint.get("retry_attempts") or []
            )
            attempt_number = len(retry_attempts) + 1
            attempt = {
                "attempt": attempt_number,
                "requested_at": _utcnow().isoformat(),
                "accepted": False,
            }
            retry_attempts.append(attempt)
            checkpoint["retry_attempts"] = retry_attempts[-_DETAIL_LIMIT:]
            job.checkpoint = checkpoint
            flag_modified(job, "checkpoint")

            job.status = AccountImportStatus.QUEUED.value
            job.queued_at = _utcnow()
            job.updated_at = job.queued_at
            session.commit()
            session.refresh(job)
            serialized = self.serialize_job(job)

        try:
            self.enqueue_task(job_id, user_id=user_id)
        except Exception as exc:
            with self.db.get_session() as session:
                job = self._require_job(session, job_id, user_id, for_update=True)
                if job.status == AccountImportStatus.QUEUED.value:
                    job.status = AccountImportStatus.FAILED.value
                    job.queued_at = None
                    details = list(job.error_details or [])
                    details.append(
                        _bounded_detail(
                            {
                                "code": "retry_enqueue_failed",
                                "message": str(exc) or exc.__class__.__name__,
                            }
                        )
                    )
                    job.error_details = details[-_DETAIL_LIMIT:]
                    checkpoint = dict(job.checkpoint or {})
                    retry_attempts = list(checkpoint.get("retry_attempts") or [])
                    if retry_attempts:
                        retry_attempts[-1]["accepted"] = False
                        retry_attempts[-1]["failed_at"] = _utcnow().isoformat()
                    checkpoint["retry_attempts"] = retry_attempts
                    job.checkpoint = checkpoint
                    flag_modified(job, "checkpoint")
                    session.commit()
            raise AccountImportError(
                "The retried export could not be accepted by the background queue.",
                code="queue_enqueue_failed",
                status_code=503,
            ) from exc

        with self.db.get_session() as session:
            job = self._require_job(session, job_id, user_id, for_update=True)
            checkpoint = dict(job.checkpoint or {})
            retry_attempts = list(checkpoint.get("retry_attempts") or [])
            if retry_attempts:
                retry_attempts[-1]["accepted"] = True
                retry_attempts[-1]["accepted_at"] = _utcnow().isoformat()
            checkpoint["retry_attempts"] = retry_attempts
            job.checkpoint = checkpoint
            flag_modified(job, "checkpoint")
            session.commit()
            session.refresh(job)
            serialized = self.serialize_job(job)

        self._emit(
            AccountImportEventType.RETRY_ATTEMPT,
            {
                "job_id": job_id,
                "previous_status": AccountImportStatus.FAILED.value,
                "status": AccountImportStatus.QUEUED.value,
                "retry_attempt": attempt_number,
            },
            user_id,
        )
        return serialized

    @staticmethod
    def serialize_job(
        job: OpenAIAccountImportJob | SimpleNamespace,
        *,
        include_internal: bool = False,
    ) -> dict[str, Any]:
        def timestamp(value: datetime | None) -> str | None:
            return value.isoformat() if value is not None else None

        payload = {
            "job_id": job.id,
            "source_system": job.source_system,
            "openai_import_source_id": getattr(job, "openai_import_source_id", None),
            "source_export_fingerprint": job.source_export_fingerprint,
            "status": job.status,
            "total_file_count": int(job.total_file_count or 0),
            "total_byte_count": int(job.total_byte_count or 0),
            "uploaded_file_count": int(job.uploaded_file_count or 0),
            "uploaded_byte_count": int(job.uploaded_byte_count or 0),
            "imported_thread_count": int(job.imported_thread_count or 0),
            "imported_message_count": int(job.imported_message_count or 0),
            "imported_media_count": int(job.imported_media_count or 0),
            "imported_document_count": int(
                (job.checkpoint or {}).get("imported_document_count", 0)
            ),
            "duplicate_count": int(job.duplicate_count or 0),
            "canonical_duplicate_count": int(
                (job.checkpoint or {}).get("canonical_duplicate_count", 0)
            ),
            "skipped_count": int(job.skipped_count or 0),
            "warning_count": int(job.warning_count or 0),
            "failure_count": int(job.failure_count or 0),
            "warning_details": list(job.warning_details or [])[-_DETAIL_LIMIT:],
            "error_details": list(job.error_details or [])[-_DETAIL_LIMIT:],
            "source_summary": dict((job.checkpoint or {}).get("source_summary") or {}),
            "created_at": timestamp(job.created_at),
            "queued_at": timestamp(job.queued_at),
            "started_at": timestamp(job.started_at),
            "updated_at": timestamp(job.updated_at),
            "completed_at": timestamp(job.completed_at),
        }
        if include_internal:
            payload.update(
                {
                    "user_id": job.user_id,
                    "staging_locator": job.staging_locator,
                    "staged_manifest": list(job.staged_manifest or []),
                    "checkpoint": dict(job.checkpoint or {}),
                }
            )
        return payload
