"""Anthropic source adapter for the existing Codexify account-import pipeline.

This module is a *source adapter*, not a second import product. It detects an
extracted Anthropic account-export root, normalizes its conversation corpus
through the existing Claude ingestion path (``backend.rag.chatgpt_migration``),
and preserves Anthropic source provenance via the established
``_codexify_import_metadata`` convention.

Invariants (must remain true after any future edit):

1. The adapter is a thin source-detection + conversation-normalization layer.
   It never writes directly to chat tables, never creates Codexify Projects,
   never mutates personal-facts / memory / persona state, and never produces
   media-asset rows.
2. The adapter does not invent a second worker, queue, job table, route, or
   persistence path. It exists to be called from the existing
   ``OpenAIAccountImportService`` / ``account_import_worker`` seams when an
   account-export job declares ``source_system="anthropic"``.
3. Anthropic ``projects/*.json`` may provide document text, but must not
   create Codexify Projects. ``users.json`` and ``memories.json`` remain
   outside this import.
4. Anthropic ``files[]`` references have no recoverable original bytes in
   the inspected export. Attachment ``extracted_content`` and project-doc
   ``content`` are reported as derivative text documents to the worker.
   The adapter never fabricates original binaries or writes media rows.
5. Provenance is structural: the adapter stamps
   ``_codexify_import_metadata.anthropic_export_format`` and
   ``_codexify_import_metadata.anthropic_export_source_path`` on every
   conversation record, mirroring the OpenAI adapter's pattern.
6. Persistence is delegated entirely to ``ingest_claude_export`` from
   ``backend.rag.chatgpt_migration``. The Claude role normalization, content
   extraction, and canonical message writer remain authoritative.
"""

from __future__ import annotations

import json
import logging
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Structural vocabulary (names only, never values)
# ---------------------------------------------------------------------------

# File names that may carry an Anthropic conversation corpus. Filenames alone
# are NOT enough to classify; the detector must validate that the candidate
# payload contains Anthropic conversation records with `chat_messages`.
_CANDIDATE_CONVERSATION_FILENAMES = (
    "conversations.json",
)

# Container / wrapper keys that may hold a list of conversation records.
# These mirror the keys already recognized by ``chatgpt_migration`` so the
# downstream Claude validator picks up the records without modification.
_CONVERSATION_WRAPPER_KEYS = (
    "conversations",
    "threads",
    "chats",
    "data",
)

# Required structural evidence inside a single conversation record. A record
# qualifies as an Anthropic conversation only when it has ``chat_messages``.
# Other Anthropic top-level keys (uuid, name, summary, created_at, updated_at,
# account) are accepted as additional evidence but not required.
_REQUIRED_CONVERSATION_KEYS = ("chat_messages",)

# Source-system token used to dispatch into the existing account-import
# intake. Matches the value the worker/service must accept.
SOURCE_SYSTEM = "anthropic"

# Provenance tag written into ``_codexify_import_metadata`` and stamped on
# every conversation record the adapter returns.
ANTHROPIC_IMPORT_PROFILE = "anthropic_v1_canonical"


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AnthropicExportFileRecord:
    """Lightweight file classification for the Anthropic detector."""

    path: str
    absolute_path: str
    size: int
    detected_kind: str  # one of: "json_array", "json_object", "jsonl", "non_json", "missing"


@dataclass(frozen=True)
class AnthropicExportInventory:
    """Bounded structural inventory for an Anthropic export root."""

    root_path: str
    files: tuple[AnthropicExportFileRecord, ...]
    conversation_files: tuple[AnthropicExportFileRecord, ...]
    conversation_candidate: bool
    detected_format: str  # "anthropic_legacy" | "unknown"
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "root_path": self.root_path,
            "files": [
                {
                    "path": record.path,
                    "absolute_path": record.absolute_path,
                    "size": record.size,
                    "detected_kind": record.detected_kind,
                }
                for record in self.files
            ],
            "conversation_files": [record.path for record in self.conversation_files],
            "conversation_candidate": self.conversation_candidate,
            "detected_format": self.detected_format,
            "reason": self.reason,
        }


def _classify_json_payload(path: Path) -> str:
    """Classify a file's JSON shape without trusting its extension."""

    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return "non_json"

    stripped = text.lstrip()
    if not stripped:
        return "non_json"
    if stripped.startswith("["):
        return "json_array"
    if stripped.startswith("{"):
        # Distinguish a JSONL stream (one object per line) from a single object.
        line_count = sum(1 for line in text.splitlines() if line.strip())
        if line_count > 1:
            first_nonempty = next(
                (line for line in text.splitlines() if line.strip()), ""
            ).lstrip()
            if first_nonempty.startswith("{"):
                # Try parsing the first line; if it parses as JSON, treat as
                # JSONL. Anthropic exports do not currently ship JSONL
                # conversation files, but we recognize the shape honestly.
                try:
                    json.loads(first_nonempty)
                    return "jsonl"
                except json.JSONDecodeError:
                    pass
        return "json_object"
    return "non_json"


def _anthropic_payload_has_conversation(payload: Any) -> bool:
    """Validate that a parsed payload actually carries Anthropic conversation
    records (one or more entries with a ``chat_messages`` field)."""

    candidates: list[Any]
    if isinstance(payload, list):
        candidates = payload
    elif isinstance(payload, dict):
        candidates = [payload]
        for wrapper_key in _CONVERSATION_WRAPPER_KEYS:
            nested = payload.get(wrapper_key)
            if isinstance(nested, list):
                candidates = nested
                break
    else:
        return False

    for entry in candidates:
        if not isinstance(entry, dict):
            continue
        if not all(key in entry for key in _REQUIRED_CONVERSATION_KEYS):
            continue
        chat_messages = entry.get("chat_messages")
        if not isinstance(chat_messages, list):
            continue
        # At least one message must be present. Empty conversations are valid
        # records but they don't constitute positive evidence of an Anthropic
        # corpus on their own; however, for the structural test we accept
        # records whose chat_messages is a list (even empty) when the top-level
        # shape is otherwise Anthropic-typed.
        return True
    return False


def _coerce_path(root: str | Path) -> Path:
    return Path(root).expanduser().resolve()


def scan_anthropic_export_root(root_path: str | Path) -> AnthropicExportInventory:
    """Walk an extracted Anthropic export root and produce a bounded inventory.

    The detector never scans outside ``root_path``. It classifies candidate
    JSON files by structural content, not by filename, and only reports a
    positive Anthropic detection when at least one candidate payload actually
    carries ``chat_messages``-bearing conversation records.
    """

    root = _coerce_path(root_path)
    if not root.exists():
        return AnthropicExportInventory(
            root_path=str(root),
            files=(),
            conversation_files=(),
            conversation_candidate=False,
            detected_format="unknown",
            reason="root_does_not_exist",
        )

    if root.is_file():
        files_iter: Iterable[Path] = [root]
        relative_root = root.parent
    else:
        files_iter = sorted(p for p in root.rglob("*") if p.is_file())
        relative_root = root

    records: list[AnthropicExportFileRecord] = []
    conversation_files: list[AnthropicExportFileRecord] = []

    for path in files_iter:
        try:
            rel = path.resolve().relative_to(relative_root).as_posix()
        except ValueError:
            rel = path.name
        try:
            size = path.stat().st_size
        except OSError:
            continue

        kind = _classify_json_payload(path)
        record = AnthropicExportFileRecord(
            path=rel,
            absolute_path=str(path),
            size=size,
            detected_kind=kind,
        )
        records.append(record)

        if record.detected_kind in {"json_array", "json_object", "jsonl"}:
            # Validate structurally: a real Anthropic payload must carry
            # ``chat_messages`` records somewhere in the structure.
            try:
                text = path.read_text(encoding="utf-8-sig")
                if record.detected_kind == "jsonl":
                    parsed_first = next(
                        (
                            json.loads(line)
                            for line in text.splitlines()
                            if line.strip()
                        ),
                        None,
                    )
                    parsed: Any = parsed_first
                else:
                    parsed = json.loads(text)
            except (json.JSONDecodeError, OSError, UnicodeDecodeError):
                continue
            if _anthropic_payload_has_conversation(parsed):
                conversation_files.append(record)

    candidate = bool(conversation_files)
    return AnthropicExportInventory(
        root_path=str(root),
        files=tuple(records),
        conversation_files=tuple(conversation_files),
        conversation_candidate=candidate,
        detected_format="anthropic_legacy" if candidate else "unknown",
        reason=(
            "anthropic_chat_messages_payload_found"
            if candidate
            else "no_anthropic_chat_messages_payload"
        ),
    )


# ---------------------------------------------------------------------------
# Adapter
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AnthropicExtractedConversation:
    """One normalized Anthropic conversation record.

    Carries the parsed conversation dict plus its source-path provenance so
    downstream code can attach ``_codexify_import_metadata`` and route to the
    existing Claude ingestion entrypoint without any DB write at this layer.
    """

    conversation: dict[str, Any]
    source_path: str


@dataclass(frozen=True)
class AnthropicExtractedTextDocument:
    """Recoverable text from an attachment or project document, not original bytes."""

    path: str
    source_filename: str
    content: str = field(repr=False)
    source_thread_id: str | None = None
    source_message_id: str | None = None
    source_project_id: str | None = None
    source_document_id: str | None = None


@dataclass(frozen=True)
class AnthropicProjectPreview:
    """Metadata-only project inventory; never carries instruction/chat text."""

    projects: tuple[dict[str, Any], ...]
    chat_memberships: tuple[dict[str, Any], ...]
    unresolved_chat_count: int
    warning_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "projects": [dict(item) for item in self.projects],
            "chat_memberships": [dict(item) for item in self.chat_memberships],
            "unresolved_chat_count": self.unresolved_chat_count,
            "warning_count": self.warning_count,
        }


def preview_anthropic_project_metadata(
    inventory: AnthropicExportInventory,
    conversations: list[AnthropicExtractedConversation],
) -> AnthropicProjectPreview:
    """Build a metadata-only preview from exact source IDs.

    This is deliberately preview-only. It recognizes the observed
    ``projects/<uuid>.json`` project-record shape and an explicit string
    ``project_uuid`` on a conversation. Names, titles, filenames other than
    the UUID basename, and approximate matches never establish membership.
    It reads only project metadata and instruction shape, not instruction
    text. Unknown or ambiguous IDs remain unresolved and increment warnings.
    """

    project_rows: list[dict[str, Any]] = []
    project_ids: dict[str, int] = {}
    warning_count = 0

    for record in inventory.files:
        parts = Path(record.path).parts
        if (
            len(parts) != 2
            or parts[0] != "projects"
            or record.detected_kind != "json_object"
        ):
            continue
        try:
            payload = json.loads(
                Path(record.absolute_path).read_text(encoding="utf-8-sig")
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            warning_count += 1
            continue
        if not isinstance(payload, dict):
            warning_count += 1
            continue

        source_project_id = payload.get("uuid")
        if (
            not isinstance(source_project_id, str)
            or not source_project_id
            or Path(record.path).stem != source_project_id
        ):
            warning_count += 1
            continue

        project_ids[source_project_id] = project_ids.get(source_project_id, 0) + 1
        instruction_value = payload.get("prompt_template")
        instruction_present = (
            isinstance(instruction_value, str) and bool(instruction_value.strip())
        )
        project_rows.append(
            {
                "source_project_id": source_project_id,
                "source_path": record.path,
                "instruction_field": "prompt_template"
                if "prompt_template" in payload
                else None,
                "instruction_present": instruction_present,
                "instruction_characters": len(instruction_value)
                if isinstance(instruction_value, str)
                else 0,
                "instruction_text_included": False,
            }
        )

    for row in project_rows:
        if project_ids[row["source_project_id"]] > 1:
            row["record_status"] = "duplicate_source_project_id"
            warning_count += 1
        else:
            row["record_status"] = "identified"

    memberships: list[dict[str, Any]] = []
    unresolved = 0
    for extracted in conversations:
        conversation = extracted.conversation
        source_chat_id = conversation.get("uuid") or conversation.get("id")
        source_chat_id = source_chat_id if isinstance(source_chat_id, str) else None
        source_project_id = conversation.get("project_uuid")
        if not isinstance(source_project_id, str) or not source_project_id:
            status = "unresolved_missing_project_uuid"
            source_project_id = None
        elif project_ids.get(source_project_id) == 1:
            status = "verified_explicit_source_id"
        else:
            status = "unresolved_unknown_or_ambiguous_project_uuid"
        if status.startswith("unresolved"):
            unresolved += 1
            warning_count += 1
        memberships.append(
            {
                "source_chat_id": source_chat_id,
                "source_project_id": source_project_id,
                "status": status,
            }
        )

    return AnthropicProjectPreview(
        projects=tuple(project_rows),
        chat_memberships=tuple(memberships),
        unresolved_chat_count=unresolved,
        warning_count=warning_count,
    )


def extract_anthropic_text_documents(
    inventory: AnthropicExportInventory,
    conversations: list[AnthropicExtractedConversation],
) -> tuple[list[AnthropicExtractedTextDocument], int]:
    """Keep only source-provided text; report references lacking recoverable bytes."""
    documents: list[AnthropicExtractedTextDocument] = []
    reference_only_count = 0

    def stable_path(kind: str, *parts: str) -> str:
        digest = hashlib.sha256("\0".join(parts).encode("utf-8")).hexdigest()
        return f"anthropic/{kind}/{digest}.txt"

    for extracted in conversations:
        conversation = extracted.conversation
        thread_id = str(conversation.get("uuid") or conversation.get("id") or "") or None
        for message in conversation.get("chat_messages", []):
            if not isinstance(message, dict):
                continue
            message_id = str(message.get("uuid") or message.get("id") or "") or None
            files = message.get("files")
            if isinstance(files, list):
                reference_only_count += sum(isinstance(item, dict) for item in files)
            attachments = message.get("attachments")
            if not isinstance(attachments, list):
                continue
            for index, attachment in enumerate(attachments):
                if not isinstance(attachment, dict):
                    continue
                content = attachment.get("extracted_content")
                if not isinstance(content, str) or not content.strip():
                    continue
                filename = str(attachment.get("file_name") or "attachment")
                documents.append(AnthropicExtractedTextDocument(
                    path=stable_path(
                        "attachments", extracted.source_path,
                        thread_id or "", message_id or "", str(index),
                    ),
                    source_filename=filename,
                    content=content,
                    source_thread_id=thread_id,
                    source_message_id=message_id,
                ))

    for record in inventory.files:
        if (
            "projects" not in Path(record.path).parts[:-1]
            or record.detected_kind != "json_object"
        ):
            continue
        try:
            payload = json.loads(Path(record.absolute_path).read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("docs"), list):
            continue
        project_id = str(payload.get("uuid") or "") or None
        for index, document in enumerate(payload["docs"]):
            if not isinstance(document, dict):
                continue
            content = document.get("content")
            if not isinstance(content, str) or not content.strip():
                continue
            document_id = str(document.get("uuid") or "") or None
            documents.append(AnthropicExtractedTextDocument(
                path=stable_path(
                    "project-docs", record.path, document_id or str(index),
                ),
                source_filename=str(document.get("filename") or "project-document"),
                content=content,
                source_project_id=project_id,
                source_document_id=document_id,
            ))
    return documents, reference_only_count


@dataclass
class AnthropicImportResult:
    """Bounded result returned by ``import_anthropic_export_path``.

    ``conversations_imported`` / ``messages_imported`` are the canonical
    committed totals reported by the authoritative Claude writer
    (``ingest_claude_export`` ``threads_imported`` / ``messages_imported``),
    never source-discovery counts. Source discovery is reported separately as
    ``conversations_discovered`` so durable job accounting can never confuse
    discovered conversations with committed threads.
    """

    conversations_discovered: int = 0
    conversations_accepted: int = 0
    conversations_imported: int = 0
    messages_imported: int = 0
    canonical_duplicate_count: int = 0
    conversations_failed: int = 0
    reference_only_count: int = 0
    documents: list[AnthropicExtractedTextDocument] = field(default_factory=list, repr=False)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversations_discovered": self.conversations_discovered,
            "conversations_accepted": self.conversations_accepted,
            "conversations_imported": self.conversations_imported,
            "messages_imported": self.messages_imported,
            "canonical_duplicate_count": self.canonical_duplicate_count,
            "conversations_failed": self.conversations_failed,
            "reference_only_count": self.reference_only_count,
            "documents_discovered": len(self.documents),
            "errors": list(self.errors),
        }


def _non_negative_int(value: Any) -> int:
    """Safe non-negative integer normalization for writer-reported counts."""

    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _normalize_conversation_record(
    conv: dict[str, Any], *, source_path: str
) -> dict[str, Any]:
    """Return a defensive copy of the conversation with provenance attached.

    The adapter does not invent fields. It only stamps
    ``_codexify_import_metadata`` on the conversation record (mirroring the
    OpenAI adapter's pattern at ``openai_export_adapter.py`` line ~1126) and
    forwards the original conversation to the Claude ingestion path.
    """

    # Shallow copy is sufficient: the Claude ingestion path is read-only on
    # this dict; it normalizes from here without mutating it.
    normalized = dict(conv)
    existing = normalized.get("_codexify_import_metadata")
    metadata = dict(existing) if isinstance(existing, dict) else {}
    metadata.update(
        {
            "anthropic_export_format": "anthropic_legacy",
            "anthropic_export_source_path": source_path,
            "anthropic_import_profile": ANTHROPIC_IMPORT_PROFILE,
        }
    )
    normalized["_codexify_import_metadata"] = metadata
    return normalized


def extract_anthropic_conversations(
    inventory: AnthropicExportInventory,
) -> list[AnthropicExtractedConversation]:
    """Read every positively-detected conversation corpus file and return the
    conversation records inside it, each tagged with its source path.

    The function is read-only: it does not write anywhere. ``projects/``,
    ``users.json``, and ``memories.json`` are not part of the inventory's
    ``conversation_files`` and are therefore ignored here.

    Records are returned in the natural file-order of the inventory so the
    caller can preserve deterministic ordering.
    """

    results: list[AnthropicExtractedConversation] = []
    for record in inventory.conversation_files:
        try:
            text = Path(record.absolute_path).read_text(encoding="utf-8-sig")
            payload: Any = json.loads(text)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            logger.warning(
                "anthropic_export_adapter: skipping unreadable corpus file=%s",
                record.path,
            )
            continue

        candidates: list[Any]
        if isinstance(payload, list):
            candidates = payload
        elif isinstance(payload, dict):
            candidates = [payload]
            for wrapper_key in _CONVERSATION_WRAPPER_KEYS:
                nested = payload.get(wrapper_key)
                if isinstance(nested, list):
                    candidates = nested
                    break
        else:
            continue

        for entry in candidates:
            if not isinstance(entry, dict):
                continue
            if not all(key in entry for key in _REQUIRED_CONVERSATION_KEYS):
                continue
            results.append(
                AnthropicExtractedConversation(
                    conversation=entry,
                    source_path=record.path,
                )
            )
    return results


def import_anthropic_export_path(
    root_path: str | Path,
    *,
    user_id: str,
) -> AnthropicImportResult:
    """Detect, extract, and persist an Anthropic account-export conversation
    corpus through the existing Claude ingestion entrypoint.

    The function never writes to the chat / thread / message tables directly.
    It delegates persistence to ``backend.rag.chatgpt_migration.ingest_claude_export``,
    which is the authoritative Claude normalization + canonical writer. The
    adapter's only responsibility is to feed that writer with the conversation
    records it expects, with provenance attached.

    Returns an ``AnthropicImportResult`` describing bounded per-job outcomes
    suitable for the worker to translate into ``source_summary`` evidence.
    """

    inventory = scan_anthropic_export_root(root_path)
    if not inventory.conversation_candidate:
        return AnthropicImportResult(
            conversations_discovered=0,
            conversations_imported=0,
            conversations_failed=0,
            errors=[
                (
                    "Anthropic export root did not contain a chat_messages-bearing "
                    "conversation corpus: "
                    f"{inventory.reason}"
                )
            ],
        )

    extracted = extract_anthropic_conversations(inventory)
    if not extracted:
        return AnthropicImportResult(
            conversations_discovered=0,
            conversations_imported=0,
            conversations_failed=0,
            errors=[
                "Anthropic detector found candidate files but no parseable "
                "conversation records could be extracted."
            ],
        )

    # Defer the import to avoid an import cycle at module load (the
    # chatgpt_migration module imports backend.rag.* helpers). The import is
    # cheap and only happens on actual invocation.
    from backend.rag.chatgpt_migration import ingest_claude_export

    result = AnthropicImportResult(conversations_discovered=len(extracted))

    # The Claude ingestion entrypoint expects the full ``[conversations]``
    # payload shape in raw bytes (it re-parses internally). Round-tripping
    # through JSON keeps a single normalization contract without forcing a
    # deep refactor of the canonical writer.
    payload_bytes = json.dumps(
        [
            _normalize_conversation_record(
                item.conversation, source_path=item.source_path
            )
            for item in extracted
        ],
        ensure_ascii=False,
    ).encode("utf-8")

    try:
        stats = ingest_claude_export(payload_bytes, user_id=user_id)
    except Exception as exc:  # pragma: no cover - adapter contract surface
        logger.exception(
            "anthropic_export_adapter: ingest_claude_export failed user_id=%s", user_id
        )
        result.conversations_failed = len(extracted)
        result.errors.append(f"ingest_claude_export_failed: {exc}")
        return result

    result.conversations_imported = _non_negative_int(
        stats.get("threads_imported", 0)
    )
    result.messages_imported = _non_negative_int(stats.get("messages_imported", 0))
    result.conversations_accepted = _non_negative_int(
        stats.get("conversations_accepted", result.conversations_imported)
    )
    result.conversations_failed = _non_negative_int(
        stats.get("conversations_failed", 0)
    )
    result.canonical_duplicate_count = _non_negative_int(
        stats.get("canonical_duplicate_count", 0)
    )
    result.documents, result.reference_only_count = extract_anthropic_text_documents(
        inventory, extracted
    )
    if result.conversations_failed:
        result.errors.append(
            f"Canonical Claude ingestion failed for {result.conversations_failed} conversation(s)."
        )
    return result
