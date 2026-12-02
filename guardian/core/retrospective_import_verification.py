"""Private, read-only comparison of an authorized OpenAI message with selected bytes."""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg
from fastapi import HTTPException

from backend.rag.chatgpt_migration import (
    _linearize_mainline,
    _normalize_mainline_messages,
    _parse_export_timestamp,
)
from backend.rag.openai_export_adapter import (
    AmbiguousOpenAIIdentity,
    ClassificationPrefixExhausted,
    OpenAIExportDetector,
    OpenAIShardedExportAdapter,
    UnsupportedOpenAIRecord,
    _require_explicit_role,
)
from guardian.core.dependencies import RequestUserScope
from guardian.core.import_materialization_binding import (
    ImportMaterializationError,
    _VerificationArchive,
)
from guardian.core.imported_message_provenance import (
    OPENAI_NORMALIZATION_PROFILE,
    _original_identifier,
    _zoned_timestamp,
    content_digest,
)
from guardian.core.project_ownership import classify_project_ownership
from guardian.core.storage import LocalStorageProvider, StorageError
from guardian.core.thread_access import require_thread_read_access
from guardian.services.imported_history_evidence import (
    RecordReadAuthority,
    ThreadReadDecision,
)
from guardian.services.openai_account_import import (
    AccountImportError,
    AccountImportLimits,
    OpenAIAccountImportService,
    StagedImportFile,
    normalize_import_relative_path,
)
from guardian.workers.account_import_worker import _resolve_export_root


class ComparisonStatus(Enum):
    ORIGINAL_JOB_MATCH = "original_job_record_match"
    SUPPLIED_MATCH = "supplied_record_match"
    UNVERIFIED = "unverified"
    CONFLICTING = "conflicting"
    DENIED = "authority_denied"
    INCOMPLETE = "incomplete"


@dataclass(frozen=True)
class SourceSelection:
    """A trusted owner's explicit selection. None for files selects retained storage."""

    files: tuple[StagedImportFile, ...] | None
    source_id: str | None = None
    job_id: str | None = None


@dataclass(frozen=True)
class RecordMatch:
    message_id: int
    thread_id: int
    project_id: int
    conversation_id: str
    external_id: str
    profile: str
    content_sha256: str
    manifest_sha256: str
    source_time_basis: str
    source_at: datetime
    acquired_at: datetime
    observed_at: datetime


@dataclass(frozen=True)
class Comparison:
    status: ComparisonStatus
    reason: str
    match: RecordMatch | None = None


# Keep resource exhaustion distinct from a complete search with zero matches.
class _Stop(Exception):
    def __init__(self, status: ComparisonStatus, reason: str):
        self.result = Comparison(status, reason)


def _budget(deadline: float) -> None:
    if not math.isfinite(deadline) or time.monotonic() >= deadline:
        raise _Stop(ComparisonStatus.INCOMPLETE, "deadline")


def _eligible_identifier(value) -> bool:
    return _original_identifier(value) and not re.fullmatch(
        r"openai-(?:thread|message)-[0-9a-f]{24}", value
    )


def _snapshot(db, principal, project_id, message_id, selection, resolve_authority):
    """The trusted resolver evaluates live restrictions in this read-only snapshot."""
    denied = _Stop(ComparisonStatus.DENIED, "unavailable")
    account = principal.account_id or principal.user_id
    with db._connect() as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        cur.execute("SET LOCAL statement_timeout = '5s'")
        cur.execute(
            """SELECT transaction_timestamp() AS observed_at, m.thread_id, t.user_id, p.description, t.openai_import_source_id AS source_id,
                      t.metadata->>'source_thread_id' AS conversation_id,
                      t.metadata->>'import_source' AS provider, t.metadata->>'import_profile' AS profile,
                      m.xmin::text AS message_version, t.xmin::text AS thread_version,
                      p.xmin::text AS project_version
               FROM chat_messages m
               JOIN chat_threads t ON t.id=m.thread_id AND t.user_id=m.user_id
               JOIN projects p ON p.id=t.project_id AND p.user_id=t.user_id
               JOIN users u ON u.id=p.user_id
               LEFT JOIN openai_import_sources s ON s.id=t.openai_import_source_id AND s.user_id=u.id
               WHERE m.id=%s AND u.id=%s AND p.id=%s
                 AND (t.openai_import_source_id IS NULL OR s.id IS NOT NULL)
                 AND p.archived_at IS NULL AND t.archived_at IS NULL
                 AND NOT (t.is_diary OR t.diary_mode OR t.exclude_from_identity OR t.modeling_excluded)
                 AND t.origin_system='openai' AND m.kind='chat'
                 AND m.hosted_room_participant_id IS NULL AND m.sender_display_name_snapshot IS NULL""",
            (message_id, account, project_id),
        )
        row = cur.fetchone()
        if row is None or classify_project_ownership(row).has_authority_conflict:
            raise denied
        thread = row["thread_id"]
        require_thread_read_access(thread, principal, thread=row)
        authority = resolve_authority(cur, principal, project_id, thread)
        if (
            not isinstance(authority, RecordReadAuthority)
            or authority.principal is not principal
            or authority.project_id != project_id
            or len(authority.decisions) != 1
        ):
            raise denied
        decision = authority.decisions[0]
        if (
            not isinstance(decision, ThreadReadDecision)
            or decision.thread_id != thread
            or any(
                v is not True
                for v in (
                    decision.record_read_allowed,
                    decision.source_read_allowed,
                    decision.diary_read_allowed,
                )
            )
            or (
                selection.source_id is not None
                and selection.source_id != row["source_id"]
            )
        ):
            raise denied
        job = None
        if selection.job_id is not None:
            cur.execute(
                """SELECT id AS job_id, user_id, status, source_system, openai_import_source_id,
                          staging_locator, staged_manifest, checkpoint, started_at, completed_at,
                          total_file_count, total_byte_count
                   FROM openai_account_import_jobs
                   WHERE id=%s AND user_id=%s AND source_system='openai'
                     AND openai_import_source_id IS NOT DISTINCT FROM %s""",
                (selection.job_id, account, row["source_id"]),
            )
            job = cur.fetchone()
            if job is None:
                raise denied
        cur.execute(
            """SELECT m.role, m.content, m.created_at, m.event_at, m.native_origin_custody,
                      m.imported_origin_custody, m.extra_meta - 'raw_message' AS meta,
                      m.extra_meta->'raw_message'->'create_time' AS raw_time,
                      m.extra_meta->'raw_message'->>'id' AS raw_id,
                      m.extra_meta->'raw_message'->'metadata' AS raw_metadata,
                      m.extra_meta->'raw_message'->'author'->>'role' AS raw_author,
                      m.extra_meta->'raw_message'->>'role' AS raw_role,
                      m.extra_meta->'raw_message'->'content'->>'content_type' AS raw_type,
                      EXISTS (SELECT 1 FROM chat_completion_attempts a
                              WHERE (a.accepted_user_message_id=m.id OR a.completed_message_id=m.id)
                                AND a.thread_id=m.thread_id) AS native_attempt
               FROM chat_messages m WHERE m.id=%s""",
            (message_id,),
        )
        row.update(cur.fetchone())
        meta = row["meta"] or {}
        if (
            row["native_origin_custody"]
            or row["native_attempt"]
            or any(
                key in meta
                for key in (
                    "message_origin",
                    "native_origin_custody",
                    "imported_origin_custody",
                )
            )
        ):
            raise _Stop(ComparisonStatus.CONFLICTING, "native_or_reserved_evidence")
        if (
            row["imported_origin_custody"] is not None
            or "imported_message_origin" in meta
        ):
            raise _Stop(ComparisonStatus.UNVERIFIED, "separate_origin_assertion")
        if (
            not isinstance(meta, dict)
            or meta.get("canonical_filter_profile") != OPENAI_NORMALIZATION_PROFILE
        ):
            raise _Stop(ComparisonStatus.UNVERIFIED, "unsupported_normalization")
        if not all(
            _eligible_identifier(v)
            for v in (row["conversation_id"], meta.get("source_message_id"))
        ):
            raise _Stop(ComparisonStatus.UNVERIFIED, "missing_original_identity")
        if (
            row["conversation_id"] != meta.get("source_thread_id")
            or row["provider"] != "chatgpt"
            or row["profile"] != OPENAI_NORMALIZATION_PROFILE
            or meta.get("origin") != "chatgpt_import"
            or meta.get("user_id", account) != account
        ):
            raise _Stop(ComparisonStatus.CONFLICTING, "canonical_lineage")
        raw_metadata = row["raw_metadata"] or {}
        if (
            not isinstance(raw_metadata, dict)
            or raw_metadata.get("is_user_system_message")
            or raw_metadata.get("is_visually_hidden_from_conversation")
            or row["raw_type"] not in (None, "text")
            or any(
                v is not None
                and (
                    not isinstance(v, str) or v.strip().lower() != meta.get("raw_role")
                )
                for v in (row["raw_author"], row["raw_role"])
            )
        ):
            raise _Stop(ComparisonStatus.UNVERIFIED, "excluded_original_envelope")
        if not _zoned_timestamp(meta.get("imported_at")):
            raise _Stop(ComparisonStatus.UNVERIFIED, "missing_acquisition_time")
        cur.execute(
            """SELECT 1 FROM chat_messages peer
               WHERE peer.thread_id=%s AND peer.id<>%s AND (
                  peer.user_id IS DISTINCT FROM %s
                  OR (peer.extra_meta ? 'source_thread_id' AND
                      peer.extra_meta->>'source_thread_id' IS DISTINCT FROM %s)
                  OR peer.extra_meta->>'source_message_id'=%s) LIMIT 1""",
            (
                thread,
                message_id,
                account,
                row["conversation_id"],
                meta["source_message_id"],
            ),
        )
        if cur.fetchone():
            raise _Stop(ComparisonStatus.CONFLICTING, "canonical_lineage")
        if job:
            cur.execute(
                """SELECT 1 FROM openai_account_import_jobs
                   WHERE id<>%s AND user_id=%s AND openai_import_source_id=%s
                     AND source_system='openai' AND status IN ('completed','completed_with_warnings')
                     AND %s BETWEEN started_at AND completed_at
                     AND checkpoint->'accepted_scoped_conversation_ids' ? %s LIMIT 1""",
                (
                    job["job_id"],
                    account,
                    row["source_id"],
                    datetime.fromisoformat(meta["imported_at"]),
                    row["conversation_id"],
                ),
            )
            job["competing_job"] = cur.fetchone() is not None
        return row, job, row.pop("observed_at")


@dataclass(frozen=True)
class _VerificationLimits:
    limits: AccountImportLimits

    @classmethod
    def for_service(cls, service: OpenAIAccountImportService):
        # The adapter streams top-level arrays, but individual objects and one
        # synthesized conversation can be materialized. Bound that working set.
        limits = service.limits
        return cls(
            replace(
                limits,
                max_file_bytes=min(limits.max_file_bytes, 16 << 20),
                max_total_bytes=min(limits.max_total_bytes, 64 << 20),
                max_files=min(limits.max_files, 4096),
            )
        )


def _manifest(entries, limits):
    manifest = {}
    if not isinstance(entries, list):
        raise _Stop(ComparisonStatus.CONFLICTING, "invalid_manifest")
    if not entries:
        raise _Stop(ComparisonStatus.UNVERIFIED, "manifest_unavailable")
    if len(entries) > limits.max_files:
        raise _Stop(ComparisonStatus.INCOMPLETE, "input_limit")
    for item in entries:
        name = normalize_import_relative_path(item["path"])
        size, digest = item["size"], item["sha256"]
        if (
            name in manifest
            or type(size) is not int
            or size < 0
            or not isinstance(digest, str)
            or len(digest) != 64
            or any(c not in "0123456789abcdef" for c in digest)
        ):
            raise _Stop(ComparisonStatus.CONFLICTING, "invalid_manifest")
        if size > limits.max_file_bytes:
            raise _Stop(ComparisonStatus.INCOMPLETE, "input_limit")
        manifest[name] = (size, digest)
    if sum(size for size, _ in manifest.values()) > limits.max_total_bytes:
        raise _Stop(ComparisonStatus.INCOMPLETE, "input_limit")
    return manifest


def _copy_selection(files, root, limits, deadline):
    if not files or len(files) > limits.max_files:
        raise _Stop(ComparisonStatus.INCOMPLETE, "input_count")
    result = []
    total = 0
    for item in files:
        name = normalize_import_relative_path(item.relative_path)
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        source = BytesIO(item.data) if item.data is not None else item.stream
        if source is None:
            raise _Stop(ComparisonStatus.UNVERIFIED, "archive_unavailable")
        size = 0
        digest = hashlib.sha256()
        with target.open("xb") as sink:
            while chunk := source.read(1024 * 1024):
                _budget(deadline)
                size += len(chunk)
                total += len(chunk)
                if size > limits.max_file_bytes or total > limits.max_total_bytes:
                    raise _Stop(ComparisonStatus.INCOMPLETE, "input_limit")
                digest.update(chunk)
                sink.write(chunk)
        result.append({"path": name, "size": size, "sha256": digest.hexdigest()})
    return result


def _validate_job_locator(job, storage):
    locator = f"account-imports/{content_digest(job['user_id'])[:16]}/{job['job_id']}"
    if job["staging_locator"] != locator:
        raise _Stop(ComparisonStatus.CONFLICTING, "staging_locator_conflict")
    for entry in job["staged_manifest"]:
        name = normalize_import_relative_path(entry["path"])
        if entry["path"] != name or entry.get("storage_path") != storage.get_file_url(
            f"{locator}/{name}"
        ):
            raise _Stop(ComparisonStatus.CONFLICTING, "staging_locator_conflict")


def _copy_retained(job, service, destination, deadline):
    storage = service.staging_storage
    if not isinstance(storage.provider, LocalStorageProvider):
        raise _Stop(ComparisonStatus.INCOMPLETE, "bounded_retained_reader_unavailable")
    root = storage.provider.base_path.resolve() / job["staging_locator"]
    entries = job["staged_manifest"]
    reader = _VerificationArchive(entries, root, lambda: _budget(deadline))
    try:
        for entry in entries:
            name = normalize_import_relative_path(entry["path"])
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with (
                reader.open_verified(root / name) as checked,
                target.open("xb") as sink,
            ):
                while chunk := checked.read(1024 * 1024):
                    _budget(deadline)
                    sink.write(chunk)
    except ImportMaterializationError as exc:
        if isinstance(exc.__cause__, FileNotFoundError):
            raise _Stop(ComparisonStatus.UNVERIFIED, "archive_unavailable") from None
        raise
    finally:
        reader.close()


def _inspect_archive(root, reader, service, workspace, row, deadline):
    export_root = _resolve_export_root(
        root, service=service, workspace=workspace, materialization=reader
    )
    inventory = OpenAIExportDetector().scan(export_root, materialization=reader)
    # The shared sharded iterator visits ALL JSON members, including multiple legacy files.
    conversations = OpenAIShardedExportAdapter().iter_conversations(
        inventory,
        scratch_dir=workspace,
        preserve_duplicates=True,
        materialization=reader,
    )
    meta = row["meta"]
    target = row["conversation_id"]
    node_id = meta["source_message_id"]
    seen = False
    result = None
    try:
        for conversation in conversations:
            _budget(deadline)
            if conversation.get("id") != target:
                continue
            if seen:
                raise _Stop(ComparisonStatus.CONFLICTING, "ambiguous_conversation")
            seen = True
            mapping = conversation["mapping"]
            # Treat node keys and explicit message aliases as separate fields.
            # The selected record cannot share an identity with a sibling branch.
            chosen_node = mapping.get(node_id)
            if not isinstance(chosen_node, dict) or not isinstance(
                chosen_node.get("message"), dict
            ):
                continue
            message = chosen_node["message"]
            _require_explicit_role(message, message, synthesized=False)
            aliases = {node_id}
            if message.get("id") is not None:
                if not _eligible_identifier(message["id"]):
                    raise UnsupportedOpenAIRecord(
                        "Unsupported original message identifier"
                    )
                aliases.add(message["id"])
            if chosen_node.get("id", node_id) != node_id:
                raise _Stop(ComparisonStatus.CONFLICTING, "ambiguous_node")
            for key, node in mapping.items():
                if key == node_id or not isinstance(node, dict):
                    continue
                sibling = node.get("message")
                if any(
                    isinstance(value, str) and value in aliases
                    for value in (
                        key,
                        node.get("id"),
                        sibling.get("id") if isinstance(sibling, dict) else None,
                    )
                ):
                    raise _Stop(ComparisonStatus.CONFLICTING, "ambiguous_node")
            created = _parse_export_timestamp(
                conversation.get("create_time")
            ) or _parse_export_timestamp(conversation.get("update_time"))
            records, _, _, _ = _normalize_mainline_messages(
                mainline_nodes=_linearize_mainline(
                    mapping, conversation.get("current_node")
                ),
                source_thread_id=target,
                conversation_created_at=created,
                imported_at=datetime.fromisoformat(meta["imported_at"]),
                import_grouping_metadata={},
                extract_context_facts=False,
            )
            result = next(
                (m for m in records if m["source_message_id"] == node_id), None
            )
    finally:
        conversations.close()
    _budget(deadline)
    if result is None:
        raise _Stop(ComparisonStatus.UNVERIFIED, "record_missing_or_filtered")
    return result


def _compare(row, record):
    meta = row["meta"]
    if (
        record["mapping_node_record_id"] != meta["source_message_id"]
        or record["source_is_internal"]
        or record["raw_role"] not in ("user", "assistant")
        or record["content_type"] != "text"
    ):
        raise _Stop(ComparisonStatus.UNVERIFIED, "unsupported_source_record")
    if (
        row["raw_id"] != record["raw_message"].get("id")
        or record["content"] != row["content"]
        or record["role"] != row["role"]
        or meta.get("raw_role") != record["raw_role"]
        or meta.get("content_type") != record["content_type"]
    ):
        raise _Stop(ComparisonStatus.CONFLICTING, "role_or_content_differs")
    source_at = record["source_created_at"]
    if (
        not _zoned_timestamp(meta.get("source_created_at"))
        or datetime.fromisoformat(meta["source_created_at"]) != source_at
        or row["raw_time"] != record["raw_message"].get("create_time")
        or row["created_at"] != source_at
    ):
        raise _Stop(ComparisonStatus.CONFLICTING, "historical_time_differs")


def _historical_basis(row, record, acquired):
    basis = record["source_time_basis"]
    meta = row["meta"]
    stored_basis = meta.get("source_time_basis")
    inferred = meta.get("source_created_at_inferred")
    if (stored_basis is not None and basis != stored_basis) or (
        inferred is not None and inferred is not (basis == "acquisition")
    ):
        raise _Stop(ComparisonStatus.CONFLICTING, "historical_time_basis_differs")
    if (
        stored_basis is None
        and inferred is None
        and basis == "conversation"
        and _parse_export_timestamp(row["raw_time"]) is None
        and record["source_created_at"] == acquired
    ):
        return "acquisition_or_conversation"
    return basis


def _evaluate(
    db,
    service,
    principal,
    project_id,
    message_id,
    selection,
    resolve_authority,
    deadline,
):
    def snapshot():
        return _snapshot(
            db, principal, project_id, message_id, selection, resolve_authority
        )

    _budget(deadline)
    before, job, _ = snapshot()
    policy = _VerificationLimits.for_service(service)
    meta = before["meta"]
    acquired = datetime.fromisoformat(meta["imported_at"])
    original = None
    if job and job["staged_manifest"]:
        original = _manifest(job["staged_manifest"], policy.limits)
        if (
            len(original) != job["total_file_count"]
            or sum(v[0] for v in original.values()) != job["total_byte_count"]
        ):
            raise _Stop(ComparisonStatus.INCOMPLETE, "original_manifest_incomplete")
    if job and not isinstance(job["checkpoint"], dict):
        raise _Stop(ComparisonStatus.UNVERIFIED, "invalid_checkpoint")
    accepted = (
        (job["checkpoint"] or {}).get("accepted_scoped_conversation_ids")
        if job
        else None
    )
    linked = bool(
        job
        and before["source_id"] is not None
        and not job["competing_job"]
        and job["status"] in ("completed", "completed_with_warnings")
        and isinstance(accepted, list)
        and before["conversation_id"] in accepted
        and job["started_at"]
        and job["completed_at"]
        and job["started_at"] <= acquired <= job["completed_at"]
        and job["started_at"] <= before["event_at"] <= job["completed_at"]
    )
    if linked and original:
        _validate_job_locator(job, service.staging_storage)
    with TemporaryDirectory(prefix="recall-01f-") as dirname:
        workspace = Path(dirname).resolve()
        root = workspace / "staged"
        root.mkdir()
        if selection.files is None:
            if not original:
                raise _Stop(ComparisonStatus.UNVERIFIED, "manifest_unavailable")
            if not linked:
                raise _Stop(ComparisonStatus.UNVERIFIED, "job_link_unavailable")
            _copy_retained(job, service, root, deadline)
            entries = job["staged_manifest"]
        else:
            entries = _copy_selection(selection.files, root, policy.limits, deadline)
        manifest = _manifest(entries, policy.limits)
        if original and manifest.keys() < original.keys():
            raise _Stop(ComparisonStatus.INCOMPLETE, "partial_original_manifest")
        reader = _VerificationArchive(entries, root, lambda: _budget(deadline))
        try:
            record = _inspect_archive(root, reader, policy, workspace, before, deadline)
        finally:
            reader.close()
    final, final_job, observed_at = snapshot()
    if before != final or job != final_job:
        raise _Stop(ComparisonStatus.CONFLICTING, "canonical_snapshot_changed")
    _compare(final, record)
    basis = _historical_basis(final, record, acquired)
    _budget(deadline)
    exact = linked and manifest == original
    return Comparison(
        (
            ComparisonStatus.ORIGINAL_JOB_MATCH
            if exact
            else ComparisonStatus.SUPPLIED_MATCH
        ),
        "exact_job_manifest" if exact else "selected_source_corroboration",
        RecordMatch(
            message_id,
            final["thread_id"],
            project_id,
            final["conversation_id"],
            meta["source_message_id"],
            OPENAI_NORMALIZATION_PROFILE,
            content_digest(final["content"]),
            content_digest(json.dumps(manifest, sort_keys=True, separators=(",", ":"))),
            basis,
            record["source_created_at"],
            acquired,
            observed_at,
        ),
    )


def verify_existing_imported_message(
    db,
    *,
    service: OpenAIAccountImportService,
    principal: RequestUserScope,
    project_id: int,
    message_id: int,
    selection: SourceSelection,
    resolve_authority: Callable[..., RecordReadAuthority],
    deadline: float,
) -> Comparison:
    """Compare one existing record under fresh trusted restrictions. Deadline uses monotonic time."""
    if (
        not isinstance(principal, RequestUserScope)
        or not (principal.account_id or principal.user_id)
        or type(project_id) is not int
        or not 0 < project_id < 2**31
        or type(message_id) is not int
        or not 0 < message_id < 2**63
        or not isinstance(selection, SourceSelection)
        or db._conversation_connection.get() is not None
    ):
        return Comparison(ComparisonStatus.DENIED, "unavailable")
    try:
        return _evaluate(
            db,
            service,
            principal,
            project_id,
            message_id,
            selection,
            resolve_authority,
            deadline,
        )
    except _Stop as exc:
        return exc.result
    except (HTTPException, PermissionError):
        return Comparison(ComparisonStatus.DENIED, "unavailable")
    except ClassificationPrefixExhausted:
        return Comparison(
            ComparisonStatus.INCOMPLETE, "classification_prefix_exhausted"
        )
    except UnsupportedOpenAIRecord:
        return Comparison(ComparisonStatus.UNVERIFIED, "unsupported_source_record")
    except AmbiguousOpenAIIdentity:
        return Comparison(ComparisonStatus.CONFLICTING, "ambiguous_source_identity")
    except ImportMaterializationError:
        return Comparison(ComparisonStatus.CONFLICTING, "source_integrity")
    except AccountImportError as exc:
        if "limit" in exc.code:
            return Comparison(ComparisonStatus.INCOMPLETE, "input_limit")
        return Comparison(ComparisonStatus.CONFLICTING, "source_integrity")
    except (FileExistsError, zipfile.BadZipFile):
        return Comparison(ComparisonStatus.CONFLICTING, "invalid_archive")
    except StorageError:
        return Comparison(ComparisonStatus.UNVERIFIED, "archive_unavailable")
    except (
        RuntimeError,
        AttributeError,
        psycopg.Error,
        sqlite3.Error,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
    ):
        return Comparison(ComparisonStatus.INCOMPLETE, "verification_unavailable")
