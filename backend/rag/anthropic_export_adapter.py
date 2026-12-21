"""Anthropic source adapter for the existing Codexify account-import pipeline.

This module is a *source adapter*, not a second import product. It detects an
extracted Anthropic account-export root, normalizes its conversation corpus
through the existing Claude ingestion path (``backend.rag.chatgpt_migration``),
and preserves Anthropic source provenance via the established
``_codexify_import_metadata`` convention.

Invariants (must remain true after any future edit):

1. The adapter is a thin source-detection + conversation-normalization layer.
   It never writes directly to chat tables or media-asset rows, and never
   mutates personal-facts, account memory, or persona state. Identified source
   Projects are resolved through the account-import Project-binding service.
2. The adapter does not invent a second worker, queue, job table, route, or
   persistence path. It exists to be called from the existing
   ``OpenAIAccountImportService`` / ``account_import_worker`` seams when an
   account-export job declares ``source_system="anthropic"``.
3. Only an exact ``projects/<uuid>.json`` record whose payload UUID matches
   the basename can identify a source Project. Chats join only through an
   explicit ``project_uuid``. ``users.json``, memory payloads, and other
   export files remain outside this import. Only supported chat and Project
   records are opened.
4. Extracted attachment/project-document text is materialized only as a
   derivative text document. File references and missing originals remain
   distinct metadata-only warnings. The adapter never fabricates original
   binaries or writes media rows.
5. Provenance is structural: the adapter stamps
   ``_codexify_import_metadata.anthropic_export_format`` and
   ``_codexify_import_metadata.anthropic_export_source_path`` on every
   conversation record, mirroring the OpenAI adapter's pattern.
6. Persistence is delegated entirely to ``ingest_claude_export`` from
   ``backend.rag.chatgpt_migration``. The Claude role normalization, content
   extraction, and canonical message writer remain authoritative.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from guardian.core.anthropic_import_routing import (
    ANTHROPIC_LOGICAL_SOURCE,
    ANTHROPIC_PROVIDER,
    AnthropicProjectPlacementConflict,
    ensure_anthropic_project_binding,
)
from guardian.core.project_instructions import create_import_instruction_draft
from guardian.db.models import ProjectInstructionRevision, User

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


def _is_supported_project_record_path(relative_path: str) -> bool:
    parts = Path(relative_path).parts
    return (
        len(parts) == 2
        and parts[0] == "projects"
        and Path(relative_path).suffix.lower() == ".json"
    )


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
        # Keep memory, user, and unrelated export payloads outside the import
        # boundary. Do not read or classify them, even for structural sniffing.
        if rel not in _CANDIDATE_CONVERSATION_FILENAMES and not (
            _is_supported_project_record_path(rel)
        ):
            continue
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
    source_project_status: str | None = None
    materialization: str = "copied_extracted_text"


@dataclass(frozen=True)
class AnthropicDocumentAvailability:
    """Metadata-only report for a reference or original that cannot be copied."""

    path: str
    availability: str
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
    warnings: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "projects": [dict(item) for item in self.projects],
            "chat_memberships": [dict(item) for item in self.chat_memberships],
            "unresolved_chat_count": self.unresolved_chat_count,
            "warning_count": self.warning_count,
            "warnings": [dict(item) for item in self.warnings],
        }


@dataclass(frozen=True)
class AnthropicProjectRecord:
    """Supported source Project fields; instruction text stays out of repr/results."""

    source_project_id: str
    source_path: str
    display_name: str
    instruction_text: str | None = field(default=None, repr=False)


def extract_anthropic_project_records(
    inventory: AnthropicExportInventory,
    preview: AnthropicProjectPreview,
) -> tuple[AnthropicProjectRecord, ...]:
    """Read only uniquely identified Project records from the supported shape."""
    identified_paths = {
        str(item["source_path"])
        for item in preview.projects
        if item.get("record_status") == "identified"
    }
    records: list[AnthropicProjectRecord] = []
    for file_record in inventory.files:
        if file_record.path not in identified_paths:
            continue
        try:
            payload = json.loads(
                Path(file_record.absolute_path).read_text(encoding="utf-8-sig")
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        source_project_id = payload.get("uuid")
        if (
            not isinstance(source_project_id, str)
            or not source_project_id
            or Path(file_record.path).parts != ("projects", f"{source_project_id}.json")
        ):
            continue
        display_name = payload.get("name")
        if not isinstance(display_name, str) or not display_name.strip():
            display_name = f"Claude Project {source_project_id[:8]}"
        instruction = payload.get("prompt_template")
        instruction_text = (
            instruction if isinstance(instruction, str) and instruction.strip() else None
        )
        records.append(
            AnthropicProjectRecord(
                source_project_id=source_project_id,
                source_path=file_record.path,
                display_name=display_name,
                instruction_text=instruction_text,
            )
        )
    return tuple(records)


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
    warnings: list[dict[str, Any]] = []

    for record in inventory.files:
        if (
            not _is_supported_project_record_path(record.path)
            or record.detected_kind != "json_object"
        ):
            continue
        try:
            payload = json.loads(
                Path(record.absolute_path).read_text(encoding="utf-8-sig")
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            warning_count += 1
            warnings.append(
                {"path": record.path, "code": "project_record_unreadable"}
            )
            continue
        if not isinstance(payload, dict):
            warning_count += 1
            warnings.append(
                {"path": record.path, "code": "project_record_not_object"}
            )
            continue

        source_project_id = payload.get("uuid")
        if (
            not isinstance(source_project_id, str)
            or not source_project_id
            or Path(record.path).stem != source_project_id
        ):
            warning_count += 1
            warnings.append(
                {"path": record.path, "code": "project_record_identity_unverified"}
            )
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
            warnings.append(
                {
                    "path": row["source_path"],
                    "code": "duplicate_source_project_id",
                    "source_project_id": row["source_project_id"],
                }
            )
        else:
            row["record_status"] = "identified"

    memberships: list[dict[str, Any]] = []
    unresolved_chat_keys: set[tuple[str, str | int]] = set()
    chat_project_claims: dict[str, set[str | None]] = {}
    for extracted in conversations:
        conversation = extracted.conversation
        chat_id = conversation.get("uuid") or conversation.get("id")
        if not isinstance(chat_id, str) or not chat_id:
            continue
        raw_project_id = conversation.get("project_uuid")
        project_id = (
            raw_project_id
            if isinstance(raw_project_id, str) and raw_project_id
            else None
        )
        chat_project_claims.setdefault(chat_id, set()).add(project_id)

    for record_index, extracted in enumerate(conversations):
        conversation = extracted.conversation
        source_chat_id = conversation.get("uuid") or conversation.get("id")
        source_chat_id = source_chat_id if isinstance(source_chat_id, str) else None
        source_project_id = conversation.get("project_uuid")
        if (
            source_chat_id is not None
            and len(chat_project_claims.get(source_chat_id, ())) > 1
        ):
            status = "unresolved_ambiguous_source_chat_id"
            source_project_id = (
                source_project_id if isinstance(source_project_id, str) else None
            )
        elif not isinstance(source_project_id, str) or not source_project_id:
            status = "unresolved_missing_project_uuid"
            source_project_id = None
        elif project_ids.get(source_project_id) == 1:
            status = "verified_explicit_source_id"
        else:
            status = "unresolved_unknown_or_ambiguous_project_uuid"
        if status.startswith("unresolved"):
            unresolved_chat_keys.add(
                ("id", source_chat_id)
                if source_chat_id is not None
                else (extracted.source_path, record_index)
            )
            warning_count += 1
        memberships.append(
            {
                "source_chat_id": source_chat_id,
                "source_path": extracted.source_path,
                "source_record_index": record_index,
                "source_project_id": source_project_id,
                "status": status,
            }
        )
        if status.startswith("unresolved"):
            warnings.append(
                {
                    "path": extracted.source_path,
                    "code": status,
                    "source_chat_id": source_chat_id,
                    "source_record_index": record_index,
                    "source_project_id": source_project_id,
                }
            )

    return AnthropicProjectPreview(
        projects=tuple(project_rows),
        chat_memberships=tuple(memberships),
        unresolved_chat_count=len(unresolved_chat_keys),
        warning_count=warning_count,
        warnings=tuple(warnings),
    )


def extract_anthropic_text_documents(
    inventory: AnthropicExportInventory,
    conversations: list[AnthropicExtractedConversation],
    preview: AnthropicProjectPreview | None = None,
) -> tuple[list[AnthropicExtractedTextDocument], list[AnthropicDocumentAvailability]]:
    """Copy source-provided text and report references/originals without bytes."""
    documents: list[AnthropicExtractedTextDocument] = []
    unavailable: list[AnthropicDocumentAvailability] = []
    project_status_by_path = {
        str(item["source_path"]): str(item.get("record_status") or "unverified")
        for item in (preview.projects if preview is not None else ())
    }
    membership_by_chat = {
        str(item["source_chat_id"]): item
        for item in (preview.chat_memberships if preview is not None else ())
        if item.get("source_chat_id")
    }

    def stable_path(kind: str, *parts: str) -> str:
        digest = hashlib.sha256("\0".join(parts).encode("utf-8")).hexdigest()
        return f"anthropic/{kind}/{digest}.txt"

    for extracted in conversations:
        conversation = extracted.conversation
        thread_id = str(conversation.get("uuid") or conversation.get("id") or "") or None
        membership = membership_by_chat.get(thread_id or "")
        raw_project_id = conversation.get("project_uuid")
        source_project_id = (
            raw_project_id
            if isinstance(raw_project_id, str) and raw_project_id
            else None
        )
        source_project_status = (
            str(membership.get("status")) if membership is not None else None
        )
        for message in conversation.get("chat_messages", []):
            if not isinstance(message, dict):
                continue
            message_id = str(message.get("uuid") or message.get("id") or "") or None
            files = message.get("files")
            if isinstance(files, list):
                for index, item in enumerate(files):
                    if not isinstance(item, dict):
                        continue
                    has_link = any(
                        isinstance(item.get(key), str) and bool(item[key].strip())
                        for key in ("url", "uri", "link", "download_url")
                    )
                    unavailable.append(
                        AnthropicDocumentAvailability(
                            path=stable_path(
                                "references", extracted.source_path,
                                thread_id or "", message_id or "", str(index),
                            ),
                            availability="reference_link" if has_link else "unavailable_original",
                            source_thread_id=thread_id,
                            source_message_id=message_id,
                            source_document_id=next(
                                (
                                    str(item[key])
                                    for key in ("uuid", "id", "file_id")
                                    if isinstance(item.get(key), str) and item[key]
                                ),
                                None,
                            ),
                        )
                    )
            attachments = message.get("attachments")
            if not isinstance(attachments, list):
                continue
            for index, attachment in enumerate(attachments):
                if not isinstance(attachment, dict):
                    continue
                content = attachment.get("extracted_content")
                if not isinstance(content, str) or not content.strip():
                    has_link = any(
                        isinstance(attachment.get(key), str)
                        and bool(attachment[key].strip())
                        for key in ("url", "uri", "link", "download_url")
                    )
                    unavailable.append(
                        AnthropicDocumentAvailability(
                            path=stable_path(
                                "attachments", extracted.source_path,
                                thread_id or "", message_id or "", str(index),
                            ),
                            availability="reference_link" if has_link else "unavailable_original",
                            source_thread_id=thread_id,
                            source_message_id=message_id,
                            source_document_id=str(
                                attachment.get("uuid")
                                or attachment.get("id")
                                or ""
                            ) or None,
                        )
                    )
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
                    source_project_id=source_project_id,
                    source_project_status=source_project_status,
                ))

    for record in inventory.files:
        if (
            not _is_supported_project_record_path(record.path)
            or record.detected_kind != "json_object"
        ):
            continue
        try:
            payload = json.loads(Path(record.absolute_path).read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("docs"), list):
            continue
        raw_project_id = payload.get("uuid")
        project_id = raw_project_id if isinstance(raw_project_id, str) and raw_project_id else None
        project_identity_matches_path = (
            project_id is not None and Path(record.path).stem == project_id
        )
        project_status = project_status_by_path.get(
            record.path,
            "identified" if project_identity_matches_path else "unverified",
        )
        if not project_identity_matches_path:
            project_status = "unverified"
        for index, document in enumerate(payload["docs"]):
            if not isinstance(document, dict):
                continue
            content = document.get("content")
            if not isinstance(content, str) or not content.strip():
                has_link = any(
                    isinstance(document.get(key), str)
                    and bool(document[key].strip())
                    for key in ("url", "uri", "link", "download_url")
                )
                document_id = str(document.get("uuid") or "") or None
                unavailable.append(
                    AnthropicDocumentAvailability(
                        path=stable_path(
                            "project-doc-references", record.path,
                            document_id or str(index),
                        ),
                        availability="reference_link" if has_link else "unavailable_original",
                        source_project_id=project_id,
                        source_document_id=document_id,
                    )
                )
                continue
            document_id = str(document.get("uuid") or "") or None
            documents.append(
                AnthropicExtractedTextDocument(
                    path=stable_path(
                        "project-docs", record.path, document_id or str(index),
                    ),
                    source_filename=str(document.get("filename") or "project-document"),
                    content=content,
                    source_project_id=project_id,
                    source_document_id=document_id,
                    source_project_status=project_status,
                )
            )
    return documents, unavailable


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
    projects_created: int = 0
    projects_reused: int = 0
    instruction_drafts_created: int = 0
    project_preview: AnthropicProjectPreview | None = None
    documents: list[AnthropicExtractedTextDocument] = field(default_factory=list, repr=False)
    document_availability: list[AnthropicDocumentAvailability] = field(
        default_factory=list, repr=False
    )
    warning_details: list[dict[str, Any]] = field(default_factory=list, repr=False)
    errors: list[str] = field(default_factory=list)

    @property
    def reference_link_count(self) -> int:
        return sum(
            item.availability == "reference_link"
            for item in self.document_availability
        )

    @property
    def unavailable_original_count(self) -> int:
        return sum(
            item.availability == "unavailable_original"
            for item in self.document_availability
        )

    @property
    def unassigned_chat_count(self) -> int:
        unresolved = [
            item
            for item in self.warning_details
            if str(item.get("code", "")).startswith("project_membership_")
        ]
        return len(
            {
                ("id", str(item["source_chat_id"]))
                if item.get("source_chat_id")
                else (
                    str(item.get("path", "")),
                    int(item.get("source_record_index", index)),
                )
                for index, item in enumerate(unresolved)
            }
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversations_discovered": self.conversations_discovered,
            "conversations_accepted": self.conversations_accepted,
            "conversations_imported": self.conversations_imported,
            "messages_imported": self.messages_imported,
            "canonical_duplicate_count": self.canonical_duplicate_count,
            "conversations_failed": self.conversations_failed,
            "projects_created": self.projects_created,
            "projects_reused": self.projects_reused,
            "instruction_drafts_created": self.instruction_drafts_created,
            "project_preview": (
                self.project_preview.to_dict() if self.project_preview else None
            ),
            "documents_discovered": len(self.documents),
            "copied_extracted_text_count": len(self.documents),
            "reference_link_count": self.reference_link_count,
            "unavailable_original_count": self.unavailable_original_count,
            "unassigned_chat_count": self.unassigned_chat_count,
            "warning_count": len(self.warning_details),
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

    The function is read-only: it does not write anywhere. Project records are
    inventoried separately; user and memory payloads are excluded by the
    scanner and never opened.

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


def _persist_anthropic_project_records(
    chatlog_db,
    *,
    user_id: str,
    project_records: tuple[AnthropicProjectRecord, ...],
    result: AnthropicImportResult,
) -> dict[str, str]:
    statuses: dict[str, str] = {}
    for source_project in project_records:
        binding = ensure_anthropic_project_binding(
            chatlog_db,
            user_id=user_id,
            logical_source=ANTHROPIC_LOGICAL_SOURCE,
            source_project_id=source_project.source_project_id,
            display_name=source_project.display_name,
        )
        statuses[source_project.source_project_id] = binding.status
        result.projects_created += int(binding.created)
        result.projects_reused += int(not binding.created and binding.status == "active")

        if binding.status in {"archived", "deleted"}:
            result.warning_details.append(
                {
                    "path": source_project.source_path,
                    "code": f"mapped_project_{binding.status}",
                    "source_project_id": source_project.source_project_id,
                    "message": (
                        "The mapped Claude Project is archived; new source threads remain in Imports."
                        if binding.status == "archived"
                        else "The mapped Claude Project was deleted; replay will not recreate it."
                    ),
                }
            )

        if source_project.instruction_text is None:
            continue
        if binding.project_id is None or binding.status != "active":
            result.warning_details.append(
                {
                    "path": source_project.source_path,
                    "code": "instruction_draft_project_unavailable",
                    "source_project_id": source_project.source_project_id,
                    "message": "Claude Project Instructions could not be stored on an archived or deleted Project.",
                }
            )
            continue

        with chatlog_db._sa_session() as session:
            owner = (
                session.query(User.id)
                .filter(User.id == user_id)
                .with_for_update()
                .first()
            )
            if owner is None:
                raise AnthropicProjectPlacementConflict("Import account does not exist")
            existing = (
                session.query(ProjectInstructionRevision)
                .filter_by(
                    project_id=binding.project_id,
                    user_id=user_id,
                    source_provider=ANTHROPIC_PROVIDER,
                    logical_source=ANTHROPIC_LOGICAL_SOURCE,
                    source_project_id=source_project.source_project_id,
                )
                .with_for_update()
                .one_or_none()
            )
            if (
                existing is not None
                and existing.content != source_project.instruction_text.strip()
            ):
                result.warning_details.append(
                    {
                        "path": source_project.source_path,
                        "code": "source_instruction_changed_existing_preserved",
                        "source_project_id": source_project.source_project_id,
                        "message": (
                            "The source instructions changed; the prior review draft "
                            "or active revision was preserved."
                        ),
                    }
                )
            draft = create_import_instruction_draft(
                session,
                account_id=user_id,
                project_id=binding.project_id,
                provider=ANTHROPIC_PROVIDER,
                logical_source=ANTHROPIC_LOGICAL_SOURCE,
                source_project_id=source_project.source_project_id,
                content=source_project.instruction_text,
            )
            if existing is None and draft.get("status") == "draft":
                result.instruction_drafts_created += 1
    return statuses


def import_anthropic_export_path(
    root_path: str | Path,
    *,
    user_id: str,
) -> AnthropicImportResult:
    """Detect, extract, and persist an Anthropic account-export conversation
    corpus through the existing Claude ingestion entrypoint.

    Chat and message persistence remains delegated to the canonical Claude
    writer. Project identity is created only from supported exact source
    records, through the account-scoped Project binding service.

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

    result = AnthropicImportResult(conversations_discovered=len(extracted))
    preview = preview_anthropic_project_metadata(inventory, extracted)
    result.project_preview = preview
    result.warning_details.extend(
        dict(item)
        for item in preview.warnings
        if not str(item.get("code", "")).startswith("unresolved")
    )
    result.documents, result.document_availability = extract_anthropic_text_documents(
        inventory, extracted, preview
    )
    result.reference_only_count = len(result.document_availability)
    result.warning_details.extend(
        {
            "path": item.path,
            "code": item.availability,
            "message": (
                "The export exposed a reference link without recoverable original bytes."
                if item.availability == "reference_link"
                else "The export did not include recoverable original bytes."
            ),
            "source_thread_id": item.source_thread_id,
            "source_message_id": item.source_message_id,
            "source_project_id": item.source_project_id,
            "source_document_id": item.source_document_id,
        }
        for item in result.document_availability
    )

    # Defer imports to avoid the adapter/canonical-writer cycle at module load.
    from backend.rag.chatgpt_migration import dependencies, ingest_claude_export

    project_records = extract_anthropic_project_records(inventory, preview)
    binding_statuses: dict[str, str] = {}
    try:
        if project_records:
            chatlog_db = dependencies.chatlog_db
            if not chatlog_db:
                chatlog_db = dependencies.init_database()
            if not chatlog_db:
                raise AnthropicProjectPlacementConflict(
                    "Database not available for account-owned Claude Projects"
                )
            binding_statuses = _persist_anthropic_project_records(
                chatlog_db,
                user_id=user_id,
                project_records=project_records,
                result=result,
            )
    except Exception as exc:
        logger.error(
            "anthropic_export_adapter: source Project preparation failed user_id=%s error_type=%s",
            user_id,
            type(exc).__name__,
        )
        result.errors.append("Account-owned Claude Project preparation failed.")
        result.conversations_failed = len(extracted)
        return result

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
    verified_memberships = {
        str(item["source_chat_id"]): str(item["source_project_id"])
        for item in preview.chat_memberships
        if item.get("status") == "verified_explicit_source_id"
        and item.get("source_chat_id")
        and binding_statuses.get(str(item.get("source_project_id"))) == "active"
    }

    try:
        stats = ingest_claude_export(
            payload_bytes,
            user_id=user_id,
            logical_source=ANTHROPIC_LOGICAL_SOURCE,
            verified_project_memberships=verified_memberships,
        )
    except Exception as exc:  # pragma: no cover - adapter contract surface
        logger.error(
            "anthropic_export_adapter: ingest_claude_export failed user_id=%s error_type=%s",
            user_id,
            type(exc).__name__,
        )
        result.conversations_failed = len(extracted)
        result.errors.append("ingest_claude_export_failed")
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
    for membership in preview.chat_memberships:
        if membership["status"] == "verified_explicit_source_id":
            binding_status = binding_statuses.get(
                str(membership.get("source_project_id")), "unresolved"
            )
            if binding_status == "active":
                continue
        else:
            binding_status = "unresolved"
        result.warning_details.append(
            {
                "path": membership["source_path"],
                "code": f"project_membership_{binding_status}",
                "source_chat_id": membership.get("source_chat_id"),
                "source_record_index": membership.get("source_record_index"),
                "source_project_id": membership.get("source_project_id"),
                "message": (
                    "The mapped Claude Project is archived; this conversation remains in Imports."
                    if binding_status == "archived"
                    else (
                        "The mapped Claude Project was deleted; this conversation remains in Imports."
                        if binding_status == "deleted"
                        else "No exact active source Project mapping was proven; this conversation remains in Imports."
                    )
                ),
            }
        )
    if result.conversations_failed:
        result.errors.append(
            f"Canonical Claude ingestion failed for {result.conversations_failed} conversation(s)."
        )
    return result
