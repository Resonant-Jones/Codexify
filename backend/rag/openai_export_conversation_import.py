"""OpenAI export conversation import into Codexify-native chat storage.

Reads recovered OpenAI conversations from the local export corpus,
filters by limit/title, and writes Codexify-native thread/message records
with source provenance preserved. Idempotent on re-import.

Supports resumable checkpointing, staged import (messages-only), and
personal facts / embedding deferral for archive-scale reliability.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable, Iterator

from backend.rag.import_checkpoint import (
    ImportCheckpointManager,
    resolve_checkpoint_path,
)
from backend.rag.openai_export_adapter import (
    OpenAIExportDetector,
    OpenAILegacyExportAdapter,
    OpenAIShardedExportAdapter,
)
from guardian.core.import_materialization_binding import (
    ImportMaterializationError,
    _ImportMaterialization,
)

logger = logging.getLogger(__name__)

_DIAGNOSTIC_DIR = Path("logs/openai_import")
_DEFAULT_BATCH_CONVERSATIONS = 10
_DEFAULT_BATCH_MESSAGES = 500
_DB_HEALTH_BACKOFF_SECONDS = 2.0
_CHATLOG_OVERRIDE_LOCK = threading.RLock()


@dataclass
class ImportDiagnostics:
    export_path: str
    dry_run: bool
    limit: int | None
    title_filter: str | None
    started_at: str
    order: str = "file"
    completed_at: str = ""
    export_format: str = "unknown"
    conversations_discovered: int = 0
    conversations_accepted: int = 0
    conversations_imported: int = 0
    conversations_skipped_title: int = 0
    conversations_skipped_limit: int = 0
    conversations_skipped_duplicate: int = 0
    conversations_skipped_checkpoint: int = 0
    conversations_failed: int = 0
    messages_discovered: int = 0
    messages_imported: int = 0
    messages_skipped_duplicate: int = 0
    parse_failures: int = 0
    skipped_records: list[dict[str, str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    latest_source_timestamp: str | None = None
    # Import orchestration
    resume: bool = False
    checkpoint_path: str = ""
    import_run_id: str = ""
    batch_conversations: int = _DEFAULT_BATCH_CONVERSATIONS
    elapsed_seconds: float = 0.0
    # Staging flags
    messages_only: bool = False
    disable_personal_facts: bool = False
    # Embedding phase (separate from text import)
    embedding_mode: str = "defer"
    embedding_candidates: int = 0
    embedding_enqueued: int = 0
    embedding_deferred: int = 0
    embedding_failed: int = 0
    text_import_complete: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "export_path": self.export_path,
            "dry_run": self.dry_run,
            "limit": self.limit,
            "title_filter": self.title_filter,
            "order": self.order,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "export_format": self.export_format,
            "conversations_discovered": self.conversations_discovered,
            "conversations_accepted": self.conversations_accepted,
            "conversations_imported": self.conversations_imported,
            "conversations_skipped_title": self.conversations_skipped_title,
            "conversations_skipped_limit": self.conversations_skipped_limit,
            "conversations_skipped_duplicate": self.conversations_skipped_duplicate,
            "conversations_skipped_checkpoint": self.conversations_skipped_checkpoint,
            "conversations_failed": self.conversations_failed,
            "messages_discovered": self.messages_discovered,
            "messages_imported": self.messages_imported,
            "messages_skipped_duplicate": self.messages_skipped_duplicate,
            "parse_failures": self.parse_failures,
            "skipped_records": self.skipped_records[:50],
            "errors": self.errors,
            "latest_source_timestamp": self.latest_source_timestamp,
            "resume": self.resume,
            "checkpoint_path": self.checkpoint_path,
            "import_run_id": self.import_run_id,
            "batch_conversations": self.batch_conversations,
            "elapsed_seconds": self.elapsed_seconds,
            "messages_only": self.messages_only,
            "disable_personal_facts": self.disable_personal_facts,
            "embedding_mode": self.embedding_mode,
            "embedding_candidates": self.embedding_candidates,
            "embedding_enqueued": self.embedding_enqueued,
            "embedding_deferred": self.embedding_deferred,
            "embedding_failed": self.embedding_failed,
            "text_import_complete": self.text_import_complete,
        }


def _count_messages_in_conversation(conv: dict[str, Any]) -> int:
    """Count recoverable messages in a conversation record."""
    mapping = conv.get("mapping")
    if isinstance(mapping, dict):
        count = 0
        for node in mapping.values():
            if isinstance(node, dict) and isinstance(node.get("message"), dict):
                count += 1
        return count

    messages = conv.get("messages")
    if isinstance(messages, list):
        return len(messages)

    return 0


def _confirmed_conversation_counts(
    conversations: list[dict[str, Any]],
    *,
    user_id: str,
    openai_import_source_id: str | None = None,
) -> dict[str, int]:
    """Confirm durable source conversations after the ingestion commit.

    The existing ingestion function is deliberately idempotent and may report
    zero newly-created rows during crash replay. Durable checkpoint accounting
    therefore derives from the committed provenance rows, not insertion counts.
    """

    source_ids = [
        str(conv.get("conversation_id") or conv.get("id") or "").strip()
        for conv in conversations
    ]
    source_ids = [value for value in source_ids if value]
    if not source_ids:
        return {}

    from guardian.core import dependencies

    chatlog_db = dependencies.chatlog_db or dependencies.init_database()
    if chatlog_db is None:
        raise RuntimeError("Conversation commit verification database is unavailable")

    # Focused importer tests use an in-memory chatlog facade. Confirm against
    # its thread metadata without weakening the production Postgres check.
    threads = getattr(chatlog_db, "threads", None)
    messages = getattr(chatlog_db, "messages", None)
    if (
        openai_import_source_id is None
        and isinstance(threads, dict)
        and isinstance(messages, list)
    ):
        confirmed: dict[str, int] = {}
        for thread_id, thread in threads.items():
            if not isinstance(thread, dict) or str(thread.get("user_id")) != user_id:
                continue
            metadata = thread.get("metadata")
            if not isinstance(metadata, dict):
                continue
            source_id = str(metadata.get("source_thread_id") or "")
            if source_id not in source_ids:
                continue
            confirmed[source_id] = sum(
                1
                for message in messages
                if isinstance(message, dict)
                and int(message.get("thread_id") or 0) == int(thread_id)
            )
        return confirmed

    if not hasattr(chatlog_db, "_connect"):
        raise RuntimeError("Conversation commit verification database is unavailable")
    try:
        with chatlog_db._connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    cm.extra_meta->>'source_thread_id' AS source_thread_id,
                    COUNT(DISTINCT cm.id) AS message_count
                FROM chat_messages cm
                JOIN chat_threads ct ON ct.id = cm.thread_id
                WHERE ct.user_id = %s
                  AND cm.extra_meta->>'source_thread_id' = ANY(%s)
                  AND (to_jsonb(ct)->>'openai_import_source_id') IS NOT DISTINCT FROM %s::text
                  AND (%s::text IS NULL OR ct.origin_system = 'openai')
                GROUP BY cm.extra_meta->>'source_thread_id'
                """,
                (user_id, source_ids, openai_import_source_id, openai_import_source_id),
            )
            rows = cursor.fetchall()
    except Exception as exc:
        raise RuntimeError(
            "Conversation batch committed, but provenance verification failed"
        ) from exc
    return {
        str(row["source_thread_id"]): int(row["message_count"] or 0)
        for row in rows
        if row.get("source_thread_id")
    }


def _extract_messages_from_conversation(
    conv: dict[str, Any],
) -> list[dict[str, Any]]:
    """Extract message dicts with timestamps from a conversation record."""
    mapping = conv.get("mapping")
    messages: list[dict[str, Any]] = []
    if isinstance(mapping, dict):
        for node_id, node in mapping.items():
            if not isinstance(node, dict):
                continue
            msg = node.get("message")
            if not isinstance(msg, dict):
                continue
            content = msg.get("content", {})
            parts = content.get("parts", []) if isinstance(content, dict) else []
            text = "\n".join(str(p) for p in (parts if isinstance(parts, list) else []))
            if not text:
                continue
            create_time = msg.get("create_time")
            messages.append(
                {
                    "message_id": msg.get("id") or node_id,
                    "text": text,
                    "create_time": create_time,
                }
            )
        return messages

    raw_messages = conv.get("messages")
    if isinstance(raw_messages, list):
        for raw in raw_messages:
            if not isinstance(raw, dict):
                continue
            msg = raw.get("message") if isinstance(raw.get("message"), dict) else raw
            content = msg.get("content", "")
            if isinstance(content, dict):
                parts = content.get("parts", [])
                text = "\n".join(
                    str(p) for p in (parts if isinstance(parts, list) else [])
                )
            elif isinstance(content, list):
                text = "\n".join(str(p) for p in content)
            elif isinstance(content, str):
                text = content
            else:
                continue
            if not text:
                continue
            messages.append(
                {
                    "message_id": msg.get("id")
                    or msg.get("message_id")
                    or raw.get("id"),
                    "text": text,
                    "create_time": msg.get("create_time")
                    or msg.get("created_at")
                    or raw.get("create_time")
                    or raw.get("created_at"),
                }
            )
        return messages

    return []


def _matches_title_filter(conv: dict[str, Any], filter_text: str) -> bool:
    if not filter_text:
        return True
    title = str(conv.get("title") or "").lower()
    return filter_text.lower() in title


def _source_timestamp(conv: dict[str, Any], key: str = "update_time") -> float:
    """Extract a sortable timestamp from a conversation record."""
    for ts_key in (key, "create_time", "update_time"):
        val = conv.get(ts_key)
        if isinstance(val, (int, float)):
            ts = float(val)
            return ts / 1000.0 if ts > 1_000_000_000_000 else ts
    return 0.0


def _sort_conversations(
    conversations: list[dict[str, Any]],
    order: str,
) -> list[dict[str, Any]]:
    if order == "newest":
        return sorted(
            conversations,
            key=lambda c: _source_timestamp(c, "update_time"),
            reverse=True,
        )
    elif order == "oldest":
        return sorted(
            conversations,
            key=lambda c: _source_timestamp(c, "create_time"),
        )
    elif order == "updated":
        return sorted(
            conversations,
            key=lambda c: _source_timestamp(c, "update_time"),
            reverse=True,
        )
    return conversations  # "file" — adapter natural order


def _compute_latest_timestamp(
    conversations: list[dict[str, Any]],
) -> str | None:
    latest: float | None = None
    for conv in conversations:
        for ts_key in ("create_time", "update_time"):
            val = conv.get(ts_key)
            if isinstance(val, (int, float)):
                ts = float(val)
                if ts > 1_000_000_000_000:
                    ts = ts / 1000.0
                if latest is None or ts > latest:
                    latest = ts
    if latest is not None:
        return datetime.fromtimestamp(latest, timezone.utc).isoformat()
    return None


@contextmanager
def _conversation_spool(
    adapter: OpenAILegacyExportAdapter | OpenAIShardedExportAdapter,
    inventory: Any,
    diagnostic_dir: Path,
    *,
    verify_group_evidence: bool = False,
    materialization: _ImportMaterialization | None = None,
) -> Iterator[tuple[sqlite3.Connection, int, set[int]]]:
    """Rebuildable, job-local ordering scratch; never a checkpoint authority."""
    with TemporaryDirectory(prefix="openai-order-", dir=diagnostic_dir) as scratch:
        with sqlite3.connect(Path(scratch) / "conversations.sqlite3") as db:
            db.execute("PRAGMA journal_mode=OFF")
            db.execute("PRAGMA temp_store=FILE")
            db.execute("PRAGMA cache_size=-8192")
            db.execute(
                "CREATE TABLE conversations (ordinal INTEGER PRIMARY KEY, "
                "create_key REAL, update_key REAL, payload TEXT NOT NULL, tag BLOB)"
            )
            source = adapter.iter_conversations(
                inventory,
                scratch_dir=Path(scratch),
                **({"preserve_duplicates": True} if verify_group_evidence else {}),
                **({"materialization": materialization} if materialization else {}),
            )
            seen_groups: dict[str, tuple[int, str | None | object]] = {}
            conflicting_ordinals: set[int] = set()
            staged_conversations = 0
            unresolved = object()
            from guardian.core.openai_import_routing import (
                UnresolvedOpenAIGroup,
                classify_openai_group,
            )

            for ordinal, conversation in enumerate(source):
                if verify_group_evidence:
                    source_id = str(
                        conversation.get("conversation_id")
                        or conversation.get("id")
                        or ""
                    )
                    if source_id:
                        try:
                            group = classify_openai_group(conversation)
                        except UnresolvedOpenAIGroup:
                            group = unresolved
                        previous = seen_groups.get(source_id)
                        if previous is not None:
                            first_ordinal, first_group = previous
                            if first_group != group and first_group is not unresolved:
                                first_payload, first_tag = db.execute(
                                    "SELECT payload, tag FROM conversations WHERE ordinal = ?",
                                    (first_ordinal,),
                                ).fetchone()
                                first = _read_spooled_conversation(
                                    materialization,
                                    first_ordinal,
                                    first_payload,
                                    first_tag,
                                )
                                first.pop("conversation_template_id", None)
                                payload = json.dumps(first, ensure_ascii=False)
                                tag = (
                                    materialization._tag(
                                        "conversation", first_ordinal, payload
                                    )
                                    if materialization
                                    else None
                                )
                                db.execute(
                                    "UPDATE conversations SET payload = ?, tag = ? WHERE ordinal = ?",
                                    (payload, tag, first_ordinal),
                                )
                                seen_groups[source_id] = (first_ordinal, unresolved)
                                conflicting_ordinals.add(first_ordinal)
                            continue
                        seen_groups[source_id] = (ordinal, group)
                payload = json.dumps(conversation, ensure_ascii=False)
                tag = (
                    materialization._tag("conversation", ordinal, payload)
                    if materialization
                    else None
                )
                db.execute(
                    "INSERT INTO conversations VALUES (?, ?, ?, ?, ?)",
                    (
                        ordinal,
                        _source_timestamp(conversation, "create_time"),
                        _source_timestamp(conversation, "update_time"),
                        payload,
                        tag,
                    ),
                )
                staged_conversations += 1
            db.execute(
                "CREATE INDEX conversations_created ON conversations(create_key, ordinal)"
            )
            db.execute(
                "CREATE INDEX conversations_updated ON conversations(update_key, ordinal)"
            )
            yield db, staged_conversations, conflicting_ordinals


def _ordered_rows(db: sqlite3.Connection, order: str) -> sqlite3.Cursor:
    if order in {"newest", "updated"}:
        clause = "update_key DESC, ordinal ASC"
    elif order == "oldest":
        clause = "create_key ASC, ordinal ASC"
    else:
        clause = "ordinal ASC"
    return db.execute(
        f"SELECT ordinal, create_key, update_key, payload, tag FROM conversations ORDER BY {clause}"
    )


def _read_spooled_conversation(materialization, ordinal, payload, tag):
    if materialization is not None:
        return materialization._verified_conversation(ordinal, payload, tag)
    return json.loads(payload)


def import_openai_export_conversations(
    root_path: str | Path,
    *,
    user_id: str,
    dry_run: bool = False,
    limit: int | None = None,
    title_contains: str | None = None,
    diagnostic_dir: str | Path = "logs/openai_import",
    order: str = "file",
    embedding_mode: str = "defer",
    resume: bool = False,
    checkpoint_path: str | None = None,
    batch_conversations: int = _DEFAULT_BATCH_CONVERSATIONS,
    disable_personal_facts: bool = False,
    messages_only: bool = False,
    completed_conversation_ids: set[str] | None = None,
    openai_import_source_id: str | None = None,
    on_batch_committed: Callable[[dict[str, Any]], None] | None = None,
    openai_import_job_id: str | None = None,
    materialization: _ImportMaterialization | None = None,
) -> ImportDiagnostics:
    """Import OpenAI export conversations into Codexify chat tables.

    Preserves source IDs as provenance metadata. Idempotent on re-import.

    Args:
        resume: If True, skip conversations already in the checkpoint.
        checkpoint_path: Explicit directory for checkpoint file.
        batch_conversations: Conversations to process per DB batch commit.
        disable_personal_facts: Skip personal facts extraction (Stage A).
        messages_only: Only import thread/messages, no derived processing.
        completed_conversation_ids: Durable worker checkpoint IDs to skip.
        on_batch_committed: Callback invoked only after the conversation batch
            import has committed through the existing ingestion path.
    """
    if materialization is not None:
        if not isinstance(materialization, _ImportMaterialization):
            raise ImportMaterializationError("Invalid OpenAI materialization")
        materialization.require_scope(
            openai_import_job_id, user_id, openai_import_source_id
        )
    start_ts = time.monotonic()
    root = Path(root_path).expanduser().resolve()
    diag_dir = Path(diagnostic_dir).expanduser().resolve()
    diag_dir.mkdir(parents=True, exist_ok=True)

    # Resolve checkpoint manager
    ckpt_dir = resolve_checkpoint_path(
        cli_path=checkpoint_path, diagnostic_dir=diag_dir
    )
    ckpt = ImportCheckpointManager(ckpt_dir)

    diagnostics = ImportDiagnostics(
        export_path=str(root),
        dry_run=dry_run,
        limit=limit,
        title_filter=title_contains,
        order=order,
        embedding_mode=embedding_mode,
        started_at=datetime.now(timezone.utc).isoformat(),
        resume=resume,
        checkpoint_path=str(ckpt_dir),
        batch_conversations=batch_conversations,
        disable_personal_facts=disable_personal_facts,
        messages_only=messages_only,
    )

    # --- Start / resume checkpoint run ---
    diagnostics.import_run_id = ckpt.start_run(str(root))
    completed_ids = ckpt.load_completed()
    if resume and completed_ids:
        logger.info(
            "Resuming import: %d conversations already completed",
            len(completed_ids),
        )

    # --- Diagnosis pass ---
    detector = OpenAIExportDetector()
    try:
        inventory = detector.scan(
            root,
            **({"materialization": materialization} if materialization else {}),
        )
    except Exception as exc:
        diagnostics.errors.append(f"Scan failed: {exc}")
        diagnostics.completed_at = datetime.now(timezone.utc).isoformat()
        _write_diagnostics(diagnostics, diag_dir)
        return diagnostics

    diagnostics.export_format = inventory.detected_format
    diagnostics.parse_failures = sum(1 for f in inventory.files if not f.parse_success)

    # --- Extract conversations ---
    adapter: OpenAILegacyExportAdapter | OpenAIShardedExportAdapter
    # In "mixed" exports, prefer sharded adapter since conversations-*.json
    # shards are the modern format; legacy conversations.json may be absent.
    if inventory.sharded_detected:
        adapter = OpenAIShardedExportAdapter()
    elif inventory.legacy_detected:
        adapter = OpenAILegacyExportAdapter()
    else:
        diagnostics.errors.append(
            f"Unrecognized export format: {inventory.detected_format}"
        )
        diagnostics.completed_at = datetime.now(timezone.utc).isoformat()
        _write_diagnostics(diagnostics, diag_dir)
        return diagnostics

    try:
        with _conversation_spool(
            adapter,
            inventory,
            diag_dir,
            verify_group_evidence=openai_import_source_id is not None,
            materialization=materialization,
        ) as (db, staged_conversations, conflicting_ordinals):
            diagnostics.conversations_discovered = staged_conversations
            db.execute(
                "CREATE TABLE selected (position INTEGER PRIMARY KEY, ordinal INTEGER NOT NULL, tag BLOB)"
            )
            latest: float | None = None
            ordered_count = 0
            for ordinal, create_key, update_key, payload, tag in _ordered_rows(
                db, order
            ):
                ordered_count += 1
                conv = _read_spooled_conversation(
                    materialization, ordinal, payload, tag
                )
                if materialization and (
                    create_key != _source_timestamp(conv, "create_time")
                    or update_key != _source_timestamp(conv, "update_time")
                    or (
                        ordinal in conflicting_ordinals
                        and "conversation_template_id" in conv
                    )
                ):
                    raise ImportMaterializationError(
                        "OpenAI conversation ordering evidence conflicts"
                    )
                conversation_id = str(
                    conv.get("conversation_id") or conv.get("id") or ""
                )
                if title_contains and not _matches_title_filter(conv, title_contains):
                    diagnostics.conversations_skipped_title += 1
                    diagnostics.skipped_records.append(
                        {
                            "conversation_id": conversation_id,
                            "title": str(conv.get("title", ""))[:100],
                            "reason": f"title_does_not_contain:{title_contains}",
                        }
                    )
                    continue
                if (
                    limit is not None
                    and limit > 0
                    and diagnostics.conversations_accepted >= limit
                ):
                    diagnostics.conversations_skipped_limit += 1
                    diagnostics.skipped_records.append(
                        {
                            "conversation_id": conversation_id,
                            "title": str(conv.get("title", ""))[:100],
                            "reason": "limit_exceeded",
                        }
                    )
                    continue
                position = diagnostics.conversations_accepted
                selection_tag = (
                    materialization._tag("selection", position, ordinal, tag.hex())
                    if materialization
                    else None
                )
                db.execute(
                    "INSERT INTO selected VALUES (?, ?, ?)",
                    (position, ordinal, selection_tag),
                )
                diagnostics.conversations_accepted += 1
                diagnostics.messages_discovered += _count_messages_in_conversation(conv)
                for key in ("create_time", "update_time"):
                    value = conv.get(key)
                    if isinstance(value, (int, float)):
                        timestamp = float(value)
                        if timestamp > 1_000_000_000_000:
                            timestamp /= 1000.0
                        if latest is None or timestamp > latest:
                            latest = timestamp
            if materialization and ordered_count != staged_conversations:
                raise ImportMaterializationError(
                    "OpenAI conversation spool row count conflicts"
                )
            if latest is not None:
                diagnostics.latest_source_timestamp = datetime.fromtimestamp(
                    latest, timezone.utc
                ).isoformat()

            if not dry_run and diagnostics.conversations_accepted:

                def selected_conversations() -> Iterator[dict[str, Any]]:
                    rows = db.execute(
                        "SELECT s.position, c.ordinal, c.payload, c.tag, s.tag "
                        "FROM selected s JOIN conversations c "
                        "ON c.ordinal = s.ordinal ORDER BY s.position"
                    )
                    count = 0
                    for position, ordinal, payload, tag, selection_tag in rows:
                        conv = _read_spooled_conversation(
                            materialization, ordinal, payload, tag
                        )
                        if materialization:
                            if (
                                position != count
                                or count >= diagnostics.conversations_accepted
                            ):
                                raise ImportMaterializationError(
                                    "OpenAI conversation selection conflicts"
                                )
                            materialization._check(
                                selection_tag, "selection", position, ordinal, tag.hex()
                            )
                        count += 1
                        yield conv
                    if materialization and count != diagnostics.conversations_accepted:
                        raise ImportMaterializationError(
                            "OpenAI conversation selection is incomplete"
                        )

                try:
                    _import_with_checkpoints(
                        all_conversations=selected_conversations(),
                        total=diagnostics.conversations_accepted,
                        user_id=user_id,
                        embedding_mode=embedding_mode,
                        diagnostics=diagnostics,
                        ckpt=ckpt,
                        batch_size=max(1, batch_conversations),
                        disable_personal_facts=disable_personal_facts,
                        messages_only=messages_only,
                        completed_conversation_ids=set(
                            completed_conversation_ids or ()
                        ),
                        on_batch_committed=on_batch_committed,
                        **(
                            {
                                "openai_import_job_id": openai_import_job_id,
                                "materialization": materialization,
                            }
                            if openai_import_job_id is not None
                            else {}
                        ),
                        **(
                            {"openai_import_source_id": openai_import_source_id}
                            if openai_import_source_id is not None
                            else {}
                        ),
                    )
                except Exception as exc:
                    diagnostics.errors.append(f"Import failed: {exc}")
                    logger.exception("Import process failed")
    except Exception as exc:
        diagnostics.errors.append(f"Conversation extraction failed: {exc}")
        logger.exception("Conversation extraction failed")

    if dry_run:
        logger.info(
            "Dry run complete: %d conversations, %d messages would be imported",
            diagnostics.conversations_accepted,
            diagnostics.messages_discovered,
        )

    diagnostics.elapsed_seconds = round(time.monotonic() - start_ts, 3)
    diagnostics.completed_at = datetime.now(timezone.utc).isoformat()
    _write_diagnostics(diagnostics, diag_dir)

    ckpt_summary = ckpt.summary()
    logger.info(
        "Import run %s complete: imported=%d failed=%d skipped=%d elapsed=%.1fs",
        diagnostics.import_run_id,
        ckpt_summary.get("imported", 0),
        ckpt_summary.get("failed", 0),
        ckpt_summary.get("skipped", 0),
        diagnostics.elapsed_seconds,
    )

    return diagnostics


def _import_with_checkpoints(
    *,
    all_conversations: Iterator[dict[str, Any]],
    total: int,
    user_id: str,
    embedding_mode: str,
    diagnostics: ImportDiagnostics,
    ckpt: ImportCheckpointManager,
    batch_size: int,
    disable_personal_facts: bool,
    messages_only: bool,
    completed_conversation_ids: set[str],
    on_batch_committed: Callable[[dict[str, Any]], None] | None,
    openai_import_source_id: str | None = None,
    openai_import_job_id: str | None = None,
    materialization: _ImportMaterialization | None = None,
) -> None:
    """Import conversations in bounded batches with checkpointing."""
    batch_count = (total + batch_size - 1) // batch_size

    for batch_idx in range(0, total, batch_size):
        batch = [
            conversation
            for _, conversation in zip(range(batch_size), all_conversations)
        ]
        batch_num = (batch_idx // batch_size) + 1

        # Filter out already-completed conversations when resuming
        pending: list[dict[str, Any]] = []
        for conv in batch:
            conv_id = str(conv.get("conversation_id") or conv.get("id") or "")
            if conv_id in completed_conversation_ids or (
                materialization is None and ckpt.is_completed(conv_id)
            ):
                diagnostics.conversations_skipped_checkpoint += 1
                continue
            pending.append(conv)

        if not pending:
            logger.info(
                "Batch %d/%d: all already completed, skipping",
                batch_num,
                batch_count,
            )
            continue

        logger.info(
            "Batch %d/%d: processing %d conversations...",
            batch_num,
            batch_count,
            len(pending),
        )

        source_scope = (
            {"openai_import_source_id": openai_import_source_id}
            if openai_import_source_id is not None
            else {}
        )
        # Import the batch
        batch_stats = _import_conversation_batch(
            conversations=pending,
            user_id=user_id,
            embedding_mode=embedding_mode,
            disable_personal_facts=disable_personal_facts,
            messages_only=messages_only,
            **(
                {
                    "openai_import_job_id": openai_import_job_id,
                    "materialization": materialization,
                }
                if openai_import_job_id is not None
                else {}
            ),
            **source_scope,
        )

        # Update diagnostics from batch stats
        diagnostics.conversations_imported += batch_stats.get("threads_imported", 0)
        diagnostics.messages_imported += batch_stats.get("messages_imported", 0)

        committed_counts = _confirmed_conversation_counts(
            pending,
            user_id=user_id,
            **source_scope,
        )
        unresolved = set(batch_stats.get("unresolved_grouping_ids") or [])
        for value in unresolved:
            committed_counts.pop(value, None)
        committed_ids = [
            str(conv.get("conversation_id") or conv.get("id") or "")
            for conv in pending
            if str(conv.get("conversation_id") or conv.get("id") or "")
            in committed_counts
        ]
        attempted_ids = [
            str(conv.get("conversation_id") or conv.get("id") or "")
            for conv in pending
            if str(conv.get("conversation_id") or conv.get("id") or "")
        ]
        skipped_ids = [
            value for value in attempted_ids if value not in committed_counts
        ]

        # Mark each confirmed conversation in the local diagnostic checkpoint.
        for conv in pending:
            conv_id = str(conv.get("conversation_id") or conv.get("id") or "")
            if conv_id not in committed_counts:
                continue
            msg_count = _count_messages_in_conversation(conv)
            try:
                ckpt.mark_imported(
                    conversation_id=conv_id,
                    source_file=conv.get("_codexify_import_metadata", {}).get(
                        "openai_export_source_path", ""
                    ),
                    messages_imported=msg_count,
                )
            except Exception as exc:
                logger.warning("Failed to write checkpoint for %s: %s", conv_id, exc)

        if on_batch_committed is not None:
            on_batch_committed(
                {
                    "batch_number": batch_num,
                    "batch_total": batch_count,
                    "conversation_ids": [value for value in committed_ids if value],
                    "conversation_counts": [
                        {
                            "conversation_id": value,
                            "message_count": committed_counts[value],
                        }
                        for value in committed_ids
                    ],
                    "skipped_conversation_ids": skipped_ids,
                    **(
                        {"unresolved_grouping_ids": sorted(unresolved)}
                        if openai_import_source_id is not None
                        else {}
                    ),
                    "threads_imported": int(batch_stats.get("threads_imported", 0)),
                    "messages_imported": int(batch_stats.get("messages_imported", 0)),
                }
            )
        completed_conversation_ids.update(value for value in attempted_ids if value)
        if skipped_ids:
            diagnostics.conversations_failed += len(skipped_ids)
            diagnostics.skipped_records.extend(
                {
                    "conversation_id": value,
                    "reason": (
                        "openai_project_membership_unresolved"
                        if value in unresolved
                        else "not_confirmed_after_ingestion"
                    ),
                }
                for value in skipped_ids
            )

        progress = min(batch_idx + batch_size, total)
        logger.info(
            "Progress: %d/%d conversations (%.1f%%) | "
            "thread_count=%d message_count=%d",
            progress,
            total,
            100.0 * progress / total,
            diagnostics.conversations_imported,
            diagnostics.messages_imported,
        )

    if materialization is not None and next(all_conversations, None) is not None:
        raise ImportMaterializationError(
            "OpenAI conversation selection exceeded its count"
        )
    diagnostics.text_import_complete = True


def _import_conversation_batch(
    *,
    conversations: list[dict[str, Any]],
    user_id: str,
    embedding_mode: str,
    disable_personal_facts: bool,
    messages_only: bool,
    openai_import_source_id: str | None = None,
    openai_import_job_id: str | None = None,
    materialization: _ImportMaterialization | None = None,
) -> dict[str, Any]:
    """Import a single batch of conversations with short transactions.

    Uses the existing ingest_chatgpt_conversation_records function but
    wraps it with optional personal facts / embedding staging.
    """
    from backend.rag.chatgpt_migration import ingest_chatgpt_conversation_records
    from guardian.core import dependencies

    # Resolve effective embedding mode
    effective_embedding = embedding_mode
    if messages_only:
        effective_embedding = "off"

    chatlog_db = dependencies.chatlog_db or dependencies.init_database()
    if chatlog_db is None:
        raise RuntimeError("Database not available")

    class AccountScopedChatlogProxy:
        def __init__(self, delegate: Any) -> None:
            self._delegate = delegate

        def __getattr__(self, name: str) -> Any:
            return getattr(self._delegate, name)

        def ensure_project(self, name: str, description: str = "") -> int:
            projects = list(self._delegate.list_projects())
            owned = [
                project
                for project in projects
                if str(project.get("user_id") or user_id) == user_id
            ]
            existing = next(
                (project for project in owned if project.get("name") == name),
                None,
            )
            if existing is not None:
                return int(existing["id"])
            conflict = any(project.get("name") == name for project in projects)
            scoped_name = (
                f"{name} ({hashlib.sha256(user_id.encode('utf-8')).hexdigest()[:8]})"
                if conflict
                else name
            )
            existing = next(
                (project for project in owned if project.get("name") == scoped_name),
                None,
            )
            if existing is not None:
                return int(existing["id"])
            create_project = getattr(self._delegate, "create_project", None)
            if callable(create_project):
                return int(
                    create_project(
                        scoped_name,
                        description,
                        user_id=user_id,
                    )
                )
            return int(self._delegate.ensure_project(scoped_name, description))

        def list_projects(self) -> list[dict[str, Any]]:
            return [
                project
                for project in self._delegate.list_projects()
                if str(project.get("user_id") or user_id) == user_id
            ]

    proxy = AccountScopedChatlogProxy(chatlog_db)
    # The legacy ingestion entrypoint reads the dependency singleton. This
    # dedicated worker/CLI adapter scopes that read for one short batch and
    # restores it before releasing the lock.
    with _CHATLOG_OVERRIDE_LOCK:
        previous = dependencies.chatlog_db
        dependencies.chatlog_db = proxy
        try:
            return ingest_chatgpt_conversation_records(
                conversations,
                user_id=user_id,
                embedding_mode=effective_embedding,
                disable_personal_facts=disable_personal_facts,
                **(
                    {
                        "openai_import_job_id": openai_import_job_id,
                        "materialization": materialization,
                    }
                    if openai_import_job_id is not None
                    else {}
                ),
                **(
                    {"openai_import_source_id": openai_import_source_id}
                    if openai_import_source_id is not None
                    else {}
                ),
            )
        finally:
            dependencies.chatlog_db = previous


def _write_diagnostics(diagnostics: ImportDiagnostics, diag_dir: Path) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    json_path = diag_dir / f"import_diagnostics_{ts}.json"
    json_path.write_text(
        json.dumps(diagnostics.to_dict(), indent=2, default=str),
        encoding="utf-8",
    )
    logger.info("Import diagnostics written to %s", json_path)
