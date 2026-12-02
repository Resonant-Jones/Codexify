"""Private evidence for messages created by the saved OpenAI source importer."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from hashlib import sha256
from typing import Any
from uuid import UUID

from guardian.core.openai_import_routing import UNRESOLVED_RECORD_PREFIX
from guardian.core.project_ownership import classify_project_ownership

IMPORTED_ORIGIN_KEY = "imported_message_origin"
IMPORTED_CUSTODY_FIELD = "imported_origin_custody"
OPENAI_SAVED_SOURCE_CUSTODY = "openai_saved_source_v1"
OPENAI_NORMALIZATION_PROFILE = "chatgpt_v1_canonical"

_IDENTIFIER = re.compile(r"[^\x00-\x1f\x7f]{1,255}")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_ZONED_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})"
)
_TIME_BASES = {"message", "conversation", "acquisition"}


@dataclass(frozen=True)
class ImportedOriginAssertion:
    source_id: str
    conversation_id: str
    external_id: str
    source_role: str
    role: str
    source_at: str
    source_time_basis: str
    acquired_at: str
    content_sha256: str

    def as_metadata(self) -> dict[str, Any]:
        return {
            "version": 1,
            "provider": "openai",
            "identifier_kind": "mapping_node",
            "normalization_profile": OPENAI_NORMALIZATION_PROFILE,
            **vars(self),
        }


def _original_identifier(value: Any) -> bool:
    return (
        isinstance(value, str)
        and value == value.strip()
        and bool(_IDENTIFIER.fullmatch(value))
        and not value.startswith(UNRESOLVED_RECORD_PREFIX)
    )


def _zoned_timestamp(value: Any) -> bool:
    try:
        return (
            isinstance(value, str)
            and _ZONED_TIMESTAMP.fullmatch(value) is not None
            and datetime.fromisoformat(value).utcoffset() is not None
        )
    except ValueError:
        return False


def parse_imported_origin_assertion(value: Any) -> ImportedOriginAssertion | None:
    """Validate representation only. Shape supplies no independent authority."""
    if not isinstance(value, Mapping):
        return None
    try:
        fields = dict(value)
        version = fields.pop("version")
        if (
            type(version) is not int
            or version != 1
            or fields.pop("provider") != "openai"
            or fields.pop("identifier_kind") != "mapping_node"
            or fields.pop("normalization_profile") != OPENAI_NORMALIZATION_PROFILE
        ):
            return None
        assertion = ImportedOriginAssertion(**fields)
        if (
            str(UUID(assertion.source_id)) != assertion.source_id
            or not _original_identifier(assertion.conversation_id)
            or not _original_identifier(assertion.external_id)
            or assertion.source_role not in ("user", "assistant")
            or assertion.role != assertion.source_role
            or not _zoned_timestamp(assertion.source_at)
            or assertion.source_time_basis not in _TIME_BASES
            or not _zoned_timestamp(assertion.acquired_at)
            or not _DIGEST.fullmatch(assertion.content_sha256)
        ):
            return None
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    return assertion


def content_digest(content: str) -> str:
    return sha256(content.encode("utf-8")).hexdigest()


def build_openai_origin_assertion(
    record: Mapping[str, Any],
    *,
    source_id: str,
    conversation_id: str,
    acquired_at: datetime,
) -> ImportedOriginAssertion | None:
    """Build the assertion from the selected mainline mapping node."""
    if record.get("source_thread_id") != conversation_id:
        raise ValueError("OpenAI normalized conversation identity conflicts")
    if (
        record.get("mapping_node_record_id") != record.get("source_message_id")
        or record.get("content_type") != "text"
        or record.get("source_is_internal")
    ):
        return None
    assertion = ImportedOriginAssertion(
        source_id=source_id,
        conversation_id=conversation_id,
        external_id=record["source_message_id"],
        source_role=record["raw_role"],
        role=record["role"],
        source_at=record["source_created_at"].isoformat(),
        source_time_basis=record["source_time_basis"],
        acquired_at=acquired_at.isoformat(),
        content_sha256=content_digest(record["content"]),
    )
    return parse_imported_origin_assertion(assertion.as_metadata())


def coherent_openai_message(
    metadata: Mapping[str, Any], assertion: ImportedOriginAssertion, role: str
) -> bool:
    return (
        role == assertion.role
        and metadata.get("origin") == "chatgpt_import"
        and metadata.get("source_thread_id") == assertion.conversation_id
        and metadata.get("source_message_id") == assertion.external_id
        and metadata.get("raw_role") == assertion.source_role
        and metadata.get("content_type") == "text"
        and metadata.get("canonical_filter_profile") == OPENAI_NORMALIZATION_PROFILE
        and metadata.get("source_created_at") == assertion.source_at
        and metadata.get("imported_at") == assertion.acquired_at
        and "message_origin" not in metadata
        and "native_origin_custody" not in metadata
        and IMPORTED_CUSTODY_FIELD not in metadata
    )


class ImportedOriginStatus(Enum):
    DENIED = "denied"
    UNKNOWN = "unknown"
    DESCRIPTIVE = "descriptive"
    CONFLICTING = "conflicting"
    VERIFIED = "verified"


class EvidenceRevision(Enum):
    UNCHECKED = "unchecked"
    MATCH = "match"
    CHANGED = "changed"


@dataclass(frozen=True)
class ImportedEvidenceLocator:
    message_id: int
    thread_id: int
    project_id: int


@dataclass(frozen=True)
class ImportedOriginVerification:
    status: ImportedOriginStatus
    revision: EvidenceRevision = EvidenceRevision.UNCHECKED
    locator: ImportedEvidenceLocator | None = None


def verify_imported_message(
    db: Any, *, account_id: str, project_id: int, source_id: str, message_id: int
) -> ImportedOriginVerification:
    """Verify evidence in one read-only PostgreSQL snapshot.

    The caller supplies server-resolved scope. A locator is neither reusable
    authority nor permission for model exposure or learning.
    """
    denied = ImportedOriginVerification(ImportedOriginStatus.DENIED)
    if (
        not account_id
        or not source_id
        or type(project_id) is not int
        or type(message_id) is not int
        or not 0 < project_id < 2**31
        or not 0 < message_id < 2**63
        or db._conversation_connection.get() is not None
    ):
        return denied
    with db._connect() as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        cur.execute(
            """
            SELECT m.thread_id, m.role, m.native_origin_custody,
                   t.metadata->>'source_thread_id' AS conversation_id,
                   m.imported_origin_custody,
                   m.extra_meta - 'raw_message' AS metadata,
                   p.user_id, p.description,
                   EXISTS (
                       SELECT 1 FROM chat_completion_attempts a
                       WHERE a.completed_message_id = m.id AND a.thread_id = t.id
                         AND a.accepted_at IS NOT NULL AND a.terminal_event_type IS NULL
                         AND (a.accepted_account_id IS NULL OR a.accepted_account_id = m.user_id)
                   ) AS native_assistant_binding
            FROM chat_messages m
            JOIN chat_threads t ON t.id = m.thread_id AND t.user_id = m.user_id
            JOIN projects p ON p.id = t.project_id AND p.user_id = t.user_id
            JOIN openai_import_sources s ON s.id = t.openai_import_source_id
                                       AND s.user_id = t.user_id
            WHERE m.id = %s AND m.user_id = %s AND p.id = %s AND s.id = %s
              AND p.archived_at IS NULL AND t.archived_at IS NULL
              AND NOT (t.is_diary OR t.diary_mode OR t.exclude_from_identity OR t.modeling_excluded)
              AND t.origin_system = 'openai' AND m.kind = 'chat'
              AND m.hosted_room_participant_id IS NULL AND m.sender_display_name_snapshot IS NULL
            """,
            (message_id, account_id, project_id, source_id),
        )
        row = cur.fetchone()
        if row is None or classify_project_ownership(row).has_authority_conflict:
            return denied
        metadata = row["metadata"] if isinstance(row["metadata"], dict) else {}
        witness = row[IMPORTED_CUSTODY_FIELD]
        if (
            row["native_origin_custody"] is not None
            or (row["role"] == "assistant" and row["native_assistant_binding"])
            or "message_origin" in metadata
        ):
            return ImportedOriginVerification(ImportedOriginStatus.CONFLICTING)
        assertion = parse_imported_origin_assertion(metadata.get(IMPORTED_ORIGIN_KEY))
        if witness is None:
            descriptive = metadata.get("origin") in ("chatgpt_import", "claude_import")
            if IMPORTED_ORIGIN_KEY in metadata and assertion is None:
                descriptive = False
            return ImportedOriginVerification(
                ImportedOriginStatus.DESCRIPTIVE
                if descriptive
                else ImportedOriginStatus.UNKNOWN
            )
        if witness != OPENAI_SAVED_SOURCE_CUSTODY or assertion is None:
            return ImportedOriginVerification(ImportedOriginStatus.UNKNOWN)
        if (
            assertion.source_id != source_id
            or assertion.conversation_id != row["conversation_id"]
            or not coherent_openai_message(metadata, assertion, row["role"])
        ):
            return ImportedOriginVerification(ImportedOriginStatus.CONFLICTING)
        cur.execute("SELECT content FROM chat_messages WHERE id = %s", (message_id,))
        if content_digest(cur.fetchone()["content"]) != assertion.content_sha256:
            return ImportedOriginVerification(
                ImportedOriginStatus.VERIFIED, EvidenceRevision.CHANGED
            )
        return ImportedOriginVerification(
            ImportedOriginStatus.VERIFIED,
            EvidenceRevision.MATCH,
            ImportedEvidenceLocator(message_id, row["thread_id"], project_id),
        )
