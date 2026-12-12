"""GuardianDB Postgres adapter.

The implementation in this module targets PostgreSQL via SQLAlchemy ORM
models. SQLite support has been removed; all persistence is expected to
flow through Postgres tables managed by Alembic migrations.
"""

import json
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any, Dict, List, Optional

from sqlalchemy import cast, create_engine, func, inspect, or_, select, text
from sqlalchemy.dialects.postgresql import JSONB, array
from sqlalchemy.orm import Session, aliased, sessionmaker, undefer
from sqlalchemy.pool import NullPool

from guardian.conversation_origin import ConversationOriginSystem
from guardian.core.chat_db import validate_message_provenance
from guardian.core.chat_persona_attribution import capture_accepted_persona_attribution
from guardian.core.default_project import resolve_project_id_or_default
from guardian.core.project_lifecycle import (
    PROJECT_SYSTEM_ROLE_GENERAL,
    require_mutable_project_container,
    require_project_deletable,
)

# Import ORM models
from guardian.db.models import (
    AuditLog,
    Base,
    ChatCompletionAttempt,
    ChatMessage,
    ChatThread,
    ConnectorConfig,
    ConnectorRun,
    EventOutbox,
    MemoryEntry,
    OAuthConnection,
    PersonalFact,
    PersonalFactEvidence,
    PersonalFactRevision,
    Project,
    RawDocument,
    SyncJob,
    ThreadMove,
    User,
)
from guardian.protocol_tokens import ErrorCode, TaskEventType
from guardian.tasks.chat_deadline import (
    AcceptedChatTaskDeadline,
    parse_accepted_chat_task_deadline,
)
from guardian.tasks.types import PersonaSelectionSnapshot


class ChatToolCheckpointError(ValueError):
    """The accepted request cannot safely use the proposed tool decision."""


@dataclass(frozen=True)
class AuthoredChatTurn:
    """Ordinary-chat turn selected before the acceptance transaction."""

    user_id: str
    message_id: int
    has_receipt: bool


class AssistantAcceptancePending(ValueError):
    """The exact attempt is still awaiting the producer's durable acknowledgement."""


class StaleChatTurnError(ValueError):
    """The selected turn is no longer eligible for ordinary-chat acceptance."""


# ---------------------------------------------------------------------------
# Reserved message-origin provenance custody
# ---------------------------------------------------------------------------
# ADR-016 makes message source provenance a *creation-bound* assertion: only the
# trusted canonical backend may record that a message was natively created in
# Codexify. Client input, user-authored content, model output, tool output, and
# generic metadata merges are untrusted and can never establish, replace,
# remove, or modify that member.
#
# The trust decision depends on backend creation authority, not on the
# appearance of the JSON. A caller that submits JSON shaped like the accepted
# assertion gains nothing, because the assertion is only ever written by the
# trusted creation path and never read back as proof on its own.
#
# This module holds the one shared rule that every canonical ordinary-chat
# write and enrichment path applies. Both Postgres adapters import it from here
# (``guardian.core.pgdb`` and this module), so the rule cannot drift between
# them.

#: The reserved ``extra_meta`` member that records canonical source origin.
RESERVED_MESSAGE_ORIGIN_KEY = "message_origin"
NATIVE_ORIGIN_CUSTODY_FIELD = "native_origin_custody"
NATIVE_USER_ORIGIN_CUSTODY = "native_user_v1"
NATIVE_ASSISTANT_ORIGIN_CUSTODY = "native_assistant_attempt_v1"

#: Version of the reserved assertion shape written by trusted creation.
RESERVED_MESSAGE_ORIGIN_VERSION = 1

#: The canonical origin value for a message created natively in Codexify.
#: It reuses the existing conversation-origin vocabulary with message-level
#: semantics: original native interaction creation.
NATIVE_ORIGIN_SYSTEM = ConversationOriginSystem.CODEXIFY.value

#: Metadata keys that assert external source lineage.
#:
#: The ordinary-chat message contract has no importer. A client that submits
#: these keys alongside its own native message is making a conflicting source
#: claim, not supplying ordinary metadata, and the request is refused rather
#: than having those contents laundered into a canonical native record.
IMPORT_LINEAGE_METADATA_KEYS = frozenset(
    {
        "canonical_filter_profile",
        "era",
        "imported_at",
        "origin",
        "raw_message",
        "raw_role",
        "source_created_at",
        "source_message_id",
        "source_role_raw",
        "source_thread_id",
        "turn_index",
    }
)


def find_conflicting_source_lineage(metadata: Any) -> list[str]:
    """Return the imported-source lineage keys present in ``metadata``."""
    if not isinstance(metadata, dict):
        return []
    return sorted(key for key in metadata if key in IMPORT_LINEAGE_METADATA_KEYS)


def reject_native_origin_custody_claim(metadata: Any) -> None:
    """Reject top-level authority fields on untrusted message metadata."""
    if isinstance(metadata, dict) and NATIVE_ORIGIN_CUSTODY_FIELD in metadata:
        raise ValueError("Message metadata cannot supply native origin custody")


def reject_imported_origin_claim(metadata: Any) -> None:
    from guardian.core.imported_message_provenance import (
        IMPORTED_CUSTODY_FIELD,
        IMPORTED_ORIGIN_KEY,
    )

    if isinstance(metadata, dict) and (
        IMPORTED_CUSTODY_FIELD in metadata or IMPORTED_ORIGIN_KEY in metadata
    ):
        raise ValueError("Message metadata cannot supply imported origin custody")


def strip_reserved_origin(metadata: Any) -> Dict[str, Any]:
    """Return ``metadata`` without the reserved origin member.

    Untrusted payloads may legitimately carry any ordinary metadata key, so
    only the reserved member is removed and unrelated metadata keeps working
    unchanged. Only the exact top-level member is reserved; nested objects are
    ordinary payload content and are never read as an origin assertion.
    """
    if not isinstance(metadata, dict):
        return {}
    return {
        key: value
        for key, value in metadata.items()
        if key != RESERVED_MESSAGE_ORIGIN_KEY
    }


def contains_reserved_origin(metadata: Any) -> bool:
    """Return whether ``metadata`` carries the reserved origin member."""
    if not isinstance(metadata, dict):
        return False
    return RESERVED_MESSAGE_ORIGIN_KEY in metadata


@dataclass(frozen=True)
class NativeOriginAssertion:
    """Backend-owned native-origin assertion for one canonical message.

    The *type* is the trust decision, not the JSON. A client request body, a
    model response, or a tool result is always plain data and can never become
    an instance of this class, so it cannot establish a native-origin
    assertion no matter how closely its shape matches. Only backend code that
    deliberately constructs one can do that.
    """

    origin_system: str
    asserted_at: str
    version: int = RESERVED_MESSAGE_ORIGIN_VERSION

    def as_metadata(self) -> Dict[str, Any]:
        return {
            RESERVED_MESSAGE_ORIGIN_KEY: {
                "version": self.version,
                "origin_system": self.origin_system,
                "asserted_at": self.asserted_at,
            }
        }


@dataclass(frozen=True)
class _NativeMessageCreation:
    assertion: NativeOriginAssertion
    custody: str | None


def _ordinary_native_user_creation(
    role: str,
    extra_meta: Any,
    user_id: str | None,
    *,
    participant_id: str | None,
    sender_name: str | None,
    asserted_at: datetime | None,
) -> _NativeMessageCreation:
    if role != "user" or participant_id is not None or sender_name is not None:
        raise ValueError("Native user creation requires an ordinary user message")
    if find_conflicting_source_lineage(extra_meta):
        raise ValueError("Native user creation cannot assert imported source lineage")
    if user_id is not None and (not user_id or user_id != user_id.strip()):
        raise ValueError("Native user creation requires a canonical account")
    return _NativeMessageCreation(
        assertion=build_native_origin_assertion(asserted_at=asserted_at),
        custody=NATIVE_USER_ORIGIN_CUSTODY if user_id is not None else None,
    )


def apply_native_origin_assertion(
    metadata: Any,
    assertion: "NativeOriginAssertion | None",
) -> Dict[str, Any]:
    """Return metadata with the reserved member set only from trusted authority.

    Any reserved member already present in ``metadata`` came from an untrusted
    source and is discarded. When a trusted ``assertion`` is supplied it is the
    only value that may occupy the reserved member.
    """
    reject_native_origin_custody_claim(metadata)
    reject_imported_origin_claim(metadata)
    protected = strip_reserved_origin(metadata)
    if assertion is None:
        return protected
    protected.update(assertion.as_metadata())
    return protected


def build_native_origin_assertion(
    *,
    asserted_at: datetime | None = None,
) -> NativeOriginAssertion:
    """Construct the trusted native-origin assertion for a new native message.

    The timestamp is backend-generated and timezone-aware. It is never taken
    from client input, so a caller cannot control when its own message is
    asserted.

    This is the single backend-owned producer for native creation. It is
    deliberately *not* invoked by the generic ``create_message`` helper: the
    importer calls that helper too, and an imported record must never receive
    native provenance. Only the trusted creation operations call it — the
    ordinary authenticated user-message path and the accepted assistant
    completion path.
    """
    moment = asserted_at or datetime.now(timezone.utc)
    if moment.utcoffset() is None:
        raise ValueError("Native origin assertion requires a zoned timestamp")
    return NativeOriginAssertion(
        origin_system=NATIVE_ORIGIN_SYSTEM,
        asserted_at=moment.astimezone(timezone.utc).isoformat(),
    )


def merge_protected_message_metadata(
    stored_extra_meta: Any,
    incoming_extra_meta: Any,
) -> Dict[str, Any]:
    """Merge untrusted metadata over stored metadata without losing provenance.

    This mirrors the shallow JSONB concatenation the canonical enrichment
    paths already use and repairs its one dangerous property: a colliding
    top-level key in the incoming payload replaces the stored value. The
    reserved origin member is therefore taken only from stored metadata.
    """
    reject_native_origin_custody_claim(incoming_extra_meta)
    merged = dict(stored_extra_meta) if isinstance(stored_extra_meta, dict) else {}
    for key, value in (incoming_extra_meta or {}).items():
        if key in (
            RESERVED_MESSAGE_ORIGIN_KEY,
            "imported_message_origin",
            "imported_origin_custody",
        ):
            continue
        merged[key] = value
    return merged


#: Canonical enrichment statement that merges untrusted metadata while keeping
#: any stored reserved origin assertion authoritative.
#:
#: ``COALESCE(extra_meta, '{}'::jsonb) || payload`` is the shallow
#: concatenation the canonical update paths already use. Subtracting the
#: reserved member from the *incoming* payload means an untrusted payload can
#: neither create that member nor replace the stored one, and the stored one is
#: never removed.
MERGE_MESSAGE_METADATA_SQL = """
    UPDATE chat_messages
    SET extra_meta = COALESCE(extra_meta, '{}'::jsonb) || (
        %s::jsonb - 'message_origin' - 'native_origin_custody'
                  - 'imported_message_origin' - 'imported_origin_custody'
    )
    WHERE thread_id = %s
      AND id = %s
    RETURNING id
"""


def create_chat_message_with_metadata(
    chatlog_db: Any,
    thread_id: int,
    role: str,
    content: str,
    *,
    extra_meta: dict[str, Any],
) -> int:
    """Persist a chat message and its bounded metadata in one DB transaction.

    ``extra_meta`` is treated as untrusted: the reserved message-origin member
    is stripped before the row is written, so client input, model output, and
    tool output cannot establish a native-origin assertion through this path.
    """
    protected_extra_meta = apply_native_origin_assertion(extra_meta, None)
    sa_session = getattr(chatlog_db, "_sa_session", None)
    if not callable(sa_session):
        return chatlog_db.create_message(
            thread_id, role, content, extra_meta=protected_extra_meta
        )

    with sa_session() as session:
        thread = session.query(ChatThread).filter_by(id=thread_id).one_or_none()
        if thread is None:
            raise ValueError("chat_thread_unavailable")
        now = datetime.now(timezone.utc)
        message = ChatMessage(
            thread_id=thread_id,
            user_id=thread.user_id,
            role=role,
            content=content,
            kind="chat",
            event_at=now,
            extra_meta=dict(protected_extra_meta),
        )
        session.add(message)
        thread.updated_at = now
        thread.last_interaction_at = now
        session.flush()
        message_id = getattr(message, "id", None)
        if message_id is None:
            # The session did not materialize an id, so the row was not
            # inserted. Abort the pending ORM transaction before using the
            # store's own write path: the flushed insert and the thread update
            # still hold their transaction, and a second write on another
            # connection would block on the thread row lock and, if it
            # succeeded, leave the outer commit to persist a duplicate
            # message.
            session.rollback()
            return int(
                chatlog_db.create_message(
                    thread_id, role, content, extra_meta=dict(protected_extra_meta)
                )
            )
        return int(message_id)


def _accepted_tool_attempt(
    session: Any,
    *,
    request_id: str,
    backend_task_id: str,
    thread_id: int,
    turn_id: str,
    account_id: str,
) -> ChatCompletionAttempt:
    attempt = (
        session.query(ChatCompletionAttempt)
        .filter_by(request_id=request_id)
        .with_for_update()
        .one_or_none()
    )
    if (
        attempt is None
        or attempt.backend_task_id != backend_task_id
        or attempt.thread_id != thread_id
        or attempt.turn_id != turn_id
    ):
        raise ChatToolCheckpointError("accepted_tool_attempt_unavailable")
    owner = session.query(ChatThread.user_id).filter_by(id=thread_id).scalar()
    if not account_id or owner != account_id:
        raise ChatToolCheckpointError("accepted_tool_attempt_unavailable")
    return attempt


def _checkpoint_from_attempt(attempt: ChatCompletionAttempt) -> dict[str, Any] | None:
    fields = (
        attempt.tool_turn_id,
        attempt.tool_command_id,
        attempt.tool_args_hash,
        attempt.tool_checkpoint_at,
    )
    if all(value is None for value in fields):
        return None
    if (
        not all(value is not None for value in fields)
        or not isinstance(attempt.tool_turn_id, str)
        or not attempt.tool_turn_id.strip()
        or not isinstance(attempt.tool_command_id, str)
        or not attempt.tool_command_id.strip()
        or not isinstance(attempt.tool_args_hash, str)
        or len(attempt.tool_args_hash) != 64
        or any(c not in "0123456789abcdef" for c in attempt.tool_args_hash)
    ):
        raise ChatToolCheckpointError("invalid_tool_checkpoint")
    return {
        "tool_turn_id": attempt.tool_turn_id,
        "command_id": attempt.tool_command_id,
        "args_hash": attempt.tool_args_hash,
        "created_at": attempt.tool_checkpoint_at,
    }


def get_chat_tool_checkpoint(
    chatlog_db: Any,
    *,
    request_id: str,
    backend_task_id: str,
    thread_id: int,
    turn_id: str,
    account_id: str,
) -> dict[str, Any] | None:
    """Read the checkpoint only through the accepted request's authority."""
    with chatlog_db._sa_session() as session:
        attempt = _accepted_tool_attempt(
            session,
            request_id=request_id,
            backend_task_id=backend_task_id,
            thread_id=thread_id,
            turn_id=turn_id,
            account_id=account_id,
        )
        return _checkpoint_from_attempt(attempt)


def freeze_chat_tool_decision(
    chatlog_db: Any,
    *,
    request_id: str,
    backend_task_id: str,
    thread_id: int,
    turn_id: str,
    account_id: str,
    command_id: str,
    args_hash: str,
) -> dict[str, Any]:
    """Commit first-decision-wins identity before Command Bus dispatch."""
    if (
        not command_id
        or len(args_hash) != 64
        or any(c not in "0123456789abcdef" for c in args_hash)
    ):
        raise ChatToolCheckpointError("invalid_tool_decision")
    with chatlog_db._sa_session() as session:
        attempt = _accepted_tool_attempt(
            session,
            request_id=request_id,
            backend_task_id=backend_task_id,
            thread_id=thread_id,
            turn_id=turn_id,
            account_id=account_id,
        )
        existing = _checkpoint_from_attempt(attempt)
        if existing is not None:
            if (
                existing["command_id"] != command_id
                or existing["args_hash"] != args_hash
            ):
                raise ChatToolCheckpointError("tool_decision_conflict")
            return existing
        attempt.tool_turn_id = str(uuid.uuid4())
        attempt.tool_command_id = command_id
        attempt.tool_args_hash = args_hash
        attempt.tool_checkpoint_at = datetime.now(timezone.utc)
        return _checkpoint_from_attempt(attempt)


logger = logging.getLogger(__name__)
EXPECTED_TABLES = set(Base.metadata.tables.keys()) | {"alembic_version"}
_SCHEMA_VERIFIED_URLS: set[str] = set()
_SCHEMA_VERIFY_LOCK = Lock()
_GUARDIAN_DB_CACHE: dict[str, "GuardianDB"] = {}
_GUARDIAN_DB_CACHE_LOCK = Lock()
_DEFAULT_USER_ID = "local"


def has_native_ordinary_chat_origin(extra_meta: Any) -> bool:
    """Check receipt metadata at the ordinary authored-source boundary."""
    from guardian.core.message_origin_classification import (
        has_ordinary_native_origin_assertion,
    )

    if not isinstance(extra_meta, dict):
        return False
    return has_ordinary_native_origin_assertion(extra_meta)


def resolve_authored_chat_turn(
    session: Session,
    *,
    thread_id: int,
    user_id: str,
    message_id: int | None,
    lock_message: bool = False,
    include_native_custody: bool = False,
) -> dict[str, Any] | None:
    """Resolve a submitted receipt or select the current ordinary turn by ID."""
    query = (
        select(
            ChatMessage.id,
            ChatMessage.role,
            ChatMessage.content,
            ChatMessage.extra_meta,
        )
        .join(ChatThread, ChatThread.id == ChatMessage.thread_id)
        .where(
            ChatMessage.thread_id == thread_id,
            ChatThread.user_id == user_id,
            ChatMessage.user_id == user_id,
            ChatMessage.role == "user",
            ChatMessage.kind == "chat",
            ChatMessage.hosted_room_participant_id.is_(None),
        )
    )
    if message_id is None:
        # Older ordinary rows lack the native assertion. Keep them eligible
        # for receipt-less completion while excluding recorded import lineage.
        query = (
            query.where(
                ~cast(ChatMessage.extra_meta, JSONB).has_any(
                    array(sorted(IMPORT_LINEAGE_METADATA_KEYS))
                )
            )
            .order_by(ChatMessage.id.desc())
            .limit(1)
        )
    else:
        newer = aliased(ChatMessage)
        newer_user_turn = (
            select(newer.id)
            .where(
                newer.thread_id == thread_id,
                newer.id > message_id,
                newer.user_id == user_id,
                newer.role == "user",
                newer.kind == "chat",
                newer.hosted_room_participant_id.is_(None),
                cast(newer.extra_meta, JSONB).has_key(
                    RESERVED_MESSAGE_ORIGIN_KEY
                ),  # noqa: W601
            )
            .exists()
        )
        query = query.where(ChatMessage.id == message_id, ~newer_user_turn)
    if include_native_custody:
        query = query.add_columns(ChatMessage.native_origin_custody)
    if lock_message:
        query = query.with_for_update(of=ChatMessage, read=True)
    row = session.execute(query).mappings().one_or_none()
    if row is None or not isinstance(row["extra_meta"], dict):
        return None
    if row["content"].strip().lower() in {"", "null"}:
        return None
    if message_id is not None and not has_native_ordinary_chat_origin(
        row["extra_meta"]
    ):
        return None
    return dict(row)


def create_chat_completion_attempt(
    chatlog_db: Any,
    *,
    request_id: str,
    backend_task_id: str,
    thread_id: int,
    turn_id: str,
    deadline_snapshot: AcceptedChatTaskDeadline | None = None,
    turn_lock_token: str | None = None,
    accepted_account_id: str | None = None,
    authored_turn: AuthoredChatTurn | None = None,
    accepted_user_message_id: int | None = None,
    persona_selection_snapshot: PersonaSelectionSnapshot | None = None,
) -> dict[str, Any] | None:
    """Commit the authenticated resource binding before publishing the task."""
    if deadline_snapshot is not None:
        if not isinstance(deadline_snapshot, AcceptedChatTaskDeadline):
            raise ValueError("Recovery requires the original accepted deadline")
        if not isinstance(turn_lock_token, str) or not turn_lock_token.strip():
            raise ValueError("Recovery requires the existing turn lock token")
    elif turn_lock_token is not None:
        raise ValueError("Turn lock token requires an original deadline snapshot")
    if accepted_account_id is not None and (
        not isinstance(accepted_account_id, str)
        or not accepted_account_id
        or len(accepted_account_id) > 255
        or any(
            character.isspace() or ord(character) < 32 or ord(character) == 127
            for character in accepted_account_id
        )
    ):
        raise ValueError("Invalid accepted account custody")
    if accepted_user_message_id is not None and accepted_account_id is None:
        raise ValueError("Accepted message custody requires accepted account custody")
    if (
        authored_turn is not None
        and accepted_user_message_id is not None
        and (
            type(accepted_user_message_id) is not int
            or authored_turn.message_id != accepted_user_message_id
        )
    ):
        raise StaleChatTurnError()
    project_instruction_snapshot: dict[str, Any] | None = None
    with chatlog_db._sa_session() as session:
        source_id = None
        turn = None
        if accepted_account_id is not None or authored_turn is not None:
            # New message inserts also lock this thread via their foreign key.
            # The subsequent receipt read is serialized with those inserts.
            thread_row = (
                session.query(ChatThread.user_id, ChatThread.project_id)
                .filter_by(id=thread_id)
                .with_for_update()
                .one_or_none()
            )
            owner = thread_row.user_id if thread_row is not None else None
            thread_project_id = (
                thread_row.project_id if thread_row is not None else None
            )
        if accepted_account_id is not None:
            from guardian.db.models import User

            account = (
                session.query(User.id)
                .filter_by(id=accepted_account_id)
                .with_for_update()
                .scalar()
            )
            if owner != accepted_account_id or account != accepted_account_id:
                raise ValueError("Accepted account custody unavailable")
        if authored_turn is not None:
            if owner != authored_turn.user_id:
                raise StaleChatTurnError()
            turn = resolve_authored_chat_turn(
                session,
                thread_id=thread_id,
                user_id=authored_turn.user_id,
                message_id=(
                    authored_turn.message_id if authored_turn.has_receipt else None
                ),
                lock_message=True,
                include_native_custody=accepted_account_id is not None
                and accepted_user_message_id is not None,
            )
            if turn is None or turn["id"] != authored_turn.message_id:
                raise StaleChatTurnError()
        if accepted_account_id is not None and accepted_user_message_id is not None:
            from guardian.core.chat_account_custody import eligible_chat_source_id

            source_id = eligible_chat_source_id(
                session,
                message_id=accepted_user_message_id,
                account_id=accepted_account_id,
                thread_id=thread_id,
                lock_source=True,
            )
        if accepted_account_id is not None and thread_project_id is not None:
            from guardian.core.project_instructions import (
                capture_active_project_instruction_snapshot,
            )

            project_instruction_snapshot = capture_active_project_instruction_snapshot(
                session,
                account_id=accepted_account_id,
                project_id=thread_project_id,
            )
        attempt = ChatCompletionAttempt(
            request_id=request_id,
            backend_task_id=backend_task_id,
            thread_id=thread_id,
            turn_id=turn_id,
            deadline_snapshot=(
                deadline_snapshot.to_dict() if deadline_snapshot is not None else None
            ),
            turn_lock_token=turn_lock_token,
            accepted_account_id=accepted_account_id,
            accepted_user_message_id=source_id,
            accepted_project_id=(
                project_instruction_snapshot["project_id"]
                if project_instruction_snapshot
                else None
            ),
            accepted_project_instruction_revision_id=(
                uuid.UUID(project_instruction_snapshot["revision_id"])
                if project_instruction_snapshot
                else None
            ),
        )
        # Historical callers can write attempts on pre-attribution schemas.
        # A captured selection always requires successful custody persistence.
        if persona_selection_snapshot is not None:
            attempt.accepted_persona_attribution = capture_accepted_persona_attribution(
                session, persona_selection_snapshot, accepted_account_id
            )
        if (
            source_id is not None
            and turn is not None
            and turn.get("native_origin_custody") == NATIVE_USER_ORIGIN_CUSTODY
        ):
            from guardian.core.chat_account_custody import (
                fingerprint_accepted_chat_intent,
            )

            # Fingerprint the same canonical row locked by the authored-turn check.
            attempt.accepted_intent_revision = fingerprint_accepted_chat_intent(
                request_id, turn["content"]
            )
        session.add(attempt)
    return project_instruction_snapshot


def mark_chat_completion_attempt_accepted(
    chatlog_db: Any, *, backend_task_id: str
) -> None:
    """Record queue acceptance without changing the attempt's authority."""
    with chatlog_db._sa_session() as session:
        attempt = (
            session.query(ChatCompletionAttempt)
            .filter_by(backend_task_id=backend_task_id)
            .one()
        )
        attempt.accepted_at = datetime.now(timezone.utc)


def record_chat_completion_attempt_success(
    chatlog_db: Any,
    *,
    request_id: str,
    backend_task_id: str,
    thread_id: int,
    turn_id: str,
    assistant_message_id: int,
    require_existing_binding: bool = False,
) -> bool:
    """Bind an already-persisted assistant to its exact durable attempt."""
    with chatlog_db._sa_session() as session:
        attempt = (
            session.query(ChatCompletionAttempt)
            .filter_by(
                request_id=request_id,
                backend_task_id=backend_task_id,
                thread_id=thread_id,
                turn_id=turn_id,
            )
            .with_for_update()
            .one_or_none()
        )
        if (
            attempt is None
            or attempt.accepted_at is None
            or attempt.terminal_event_type is not None
        ):
            return False
        if (
            require_existing_binding
            and attempt.completed_message_id != assistant_message_id
        ):
            return False
        message = (
            session.query(ChatMessage.user_id)
            .join(ChatThread, ChatThread.id == ChatMessage.thread_id)
            .filter(
                ChatMessage.id == assistant_message_id,
                ChatMessage.thread_id == thread_id,
                ChatMessage.role == "assistant",
                ChatMessage.user_id == ChatThread.user_id,
            )
            .scalar()
        )
        if message is None or attempt.accepted_account_id not in (None, message):
            raise ValueError(
                "Successful completion message is not an assistant in its owned thread"
            )
        if (
            attempt.completed_message_id is not None
            and attempt.completed_message_id != assistant_message_id
        ):
            raise ValueError("Completion attempt is already bound to another assistant")
        attempt.completed_message_id = assistant_message_id
        return True


def record_chat_completion_attempt_terminal_event(
    chatlog_db: Any,
    *,
    request_id: str,
    backend_task_id: str,
    thread_id: int,
    turn_id: str,
    event_type: str,
    require_accepted: bool = False,
) -> bool:
    """Persist a worker-owned failure or cancellation without changing identity."""
    if event_type not in {
        TaskEventType.TASK_FAILED.value,
        TaskEventType.TASK_CANCELLED.value,
    }:
        raise ValueError("Unsupported chat attempt terminal event")
    with chatlog_db._sa_session() as session:
        attempt = (
            session.query(ChatCompletionAttempt)
            .filter_by(
                request_id=request_id,
                backend_task_id=backend_task_id,
                thread_id=thread_id,
                turn_id=turn_id,
            )
            .with_for_update()
            .one_or_none()
        )
        if (
            attempt is None
            or attempt.completed_message_id is not None
            or (require_accepted and attempt.accepted_at is None)
        ):
            return False
        if attempt.terminal_event_type is not None:
            # A late worker cannot claim ownership of a controller orphan outcome.
            return (
                attempt.terminal_outcome is None
                and attempt.terminal_event_type == event_type
            )
        attempt.terminal_event_type = event_type
        return True


@dataclass(frozen=True)
class ChatAttemptReconciliation:
    """Private controller result; the lock capability must never enter a receipt."""

    completed_message_id: int | None
    terminal_event_type: str | None
    terminal_outcome: dict[str, str] | None
    turn_lock_token: str | None


def observe_chat_completion_attempt_terminal(
    chatlog_db: Any,
    *,
    request_id: str,
    backend_task_id: str,
    thread_id: int,
    turn_id: str,
) -> ChatAttemptReconciliation:
    """Read exact existing terminal authority; never reconcile unresolved work.

    The caller owns a bounded maintenance scope. The private lock capability is
    returned only after transaction acknowledgement and never enters receipts.
    """
    with chatlog_db._sa_session() as session:
        attempt = (
            session.query(ChatCompletionAttempt)
            .filter_by(
                request_id=request_id,
                backend_task_id=backend_task_id,
                thread_id=thread_id,
                turn_id=turn_id,
            )
            .one_or_none()
        )
        if attempt is None:
            raise ValueError("Terminal observation does not match its durable attempt")
        if attempt.completed_message_id is not None:
            assistant = (
                session.query(ChatMessage.id)
                .filter_by(
                    id=attempt.completed_message_id,
                    thread_id=thread_id,
                    role="assistant",
                )
                .one_or_none()
            )
            if assistant is None:
                raise ValueError(
                    "Completion attempt points to no assistant in its thread"
                )
        elif attempt.terminal_event_type not in {
            None,
            TaskEventType.TASK_FAILED.value,
            TaskEventType.TASK_CANCELLED.value,
        }:
            raise ValueError("Terminal observation has no supported durable outcome")
        terminal = (
            attempt.completed_message_id is not None
            or attempt.terminal_event_type is not None
        )
        result = ChatAttemptReconciliation(
            completed_message_id=attempt.completed_message_id,
            terminal_event_type=attempt.terminal_event_type,
            terminal_outcome=(
                dict(attempt.terminal_outcome)
                if attempt.terminal_outcome is not None
                else None
            ),
            turn_lock_token=attempt.turn_lock_token if terminal else None,
        )
    return result


def reconcile_chat_completion_attempt_after_deadline(
    chatlog_db: Any,
    *,
    request_id: str,
    backend_task_id: str,
    thread_id: int,
    turn_id: str,
    now: datetime | None = None,
) -> ChatAttemptReconciliation:
    """Fence an unresolved accepted attempt after its original terminal deadline.

    The caller must bound this maintenance transaction separately from execution.
    No Redis observation or heartbeat may replace durable admission/envelope truth.
    ``now`` is a trusted controller/test clock, never a client request field.
    """
    with chatlog_db._sa_session() as session:
        attempt = (
            session.query(ChatCompletionAttempt)
            .filter_by(backend_task_id=backend_task_id)
            .with_for_update()
            .one_or_none()
        )
        if attempt is None or (
            attempt.request_id != request_id
            or attempt.thread_id != thread_id
            or attempt.turn_id != turn_id
        ):
            raise ValueError(
                "Reconciliation identity does not match its durable attempt"
            )
        if attempt.completed_message_id is not None:
            assistant = (
                session.query(ChatMessage.id)
                .filter_by(
                    id=attempt.completed_message_id,
                    thread_id=thread_id,
                    role="assistant",
                )
                .one_or_none()
            )
            if assistant is None:
                raise ValueError(
                    "Completion attempt points to no assistant in its thread"
                )
        elif attempt.terminal_event_type is None and attempt.accepted_at is not None:
            snapshot = attempt.deadline_snapshot
            if snapshot is not None:
                if not isinstance(snapshot, dict):
                    raise ValueError("Accepted chat recovery snapshot is invalid")
                deadline = parse_accepted_chat_task_deadline(snapshot)
                if deadline is None:
                    raise ValueError("Accepted chat recovery snapshot is incomplete")
                instant = now if now is not None else datetime.now(timezone.utc)
                if not isinstance(instant, datetime) or instant.utcoffset() is None:
                    raise ValueError(
                        "Reconciliation requires an aware server timestamp"
                    )
                instant = instant.astimezone(timezone.utc)
                if instant >= deadline.terminal_deadline_at:
                    attempt.terminal_event_type = TaskEventType.TASK_FAILED.value
                    attempt.terminal_outcome = {
                        "failure_code": ErrorCode.CHAT_ACCEPTED_TASK_ORPHANED.value,
                        "reconciled_at": instant.isoformat(),
                    }
        terminal = (
            attempt.completed_message_id is not None
            or attempt.terminal_event_type is not None
        )
        result = ChatAttemptReconciliation(
            completed_message_id=attempt.completed_message_id,
            terminal_event_type=attempt.terminal_event_type,
            terminal_outcome=(
                dict(attempt.terminal_outcome)
                if attempt.terminal_outcome is not None
                else None
            ),
            turn_lock_token=attempt.turn_lock_token if terminal else None,
        )
    # Return only after commit acknowledgement; commit errors cannot claim recovery.
    return result


def get_chat_completion_attempt_by_task_id(
    chatlog_db: Any, backend_task_id: str
) -> Optional[Dict[str, Any]]:
    """Read a durable task-to-thread binding without consulting Redis."""
    with chatlog_db._sa_session() as session:
        row = (
            session.query(ChatCompletionAttempt, ChatThread.user_id)
            .join(ChatThread, ChatThread.id == ChatCompletionAttempt.thread_id)
            .options(undefer(ChatCompletionAttempt.accepted_persona_attribution))
            .filter(ChatCompletionAttempt.backend_task_id == backend_task_id)
            .one_or_none()
        )
        if row is None:
            return None
        attempt, owner = row
        return {
            "thread_owner_id": owner,
            "request_id": attempt.request_id,
            "backend_task_id": attempt.backend_task_id,
            "thread_id": attempt.thread_id,
            "turn_id": attempt.turn_id,
            "completed_message_id": attempt.completed_message_id,
            "terminal_event_type": attempt.terminal_event_type,
            "terminal_outcome": attempt.terminal_outcome,
            "accepted_account_id": attempt.accepted_account_id,
            "accepted_persona_attribution": attempt.accepted_persona_attribution,
            "deadline_snapshot": attempt.deadline_snapshot,
            "created_at": attempt.created_at,
            "accepted_at": attempt.accepted_at,
        }


def read_completed_persona_attribution(
    chatlog_db: Any, *, account_id: str, thread_id: int, request_id: str
) -> dict | None:
    """Read creation evidence for an authorized account's exact completed request."""
    other = aliased(ChatCompletionAttempt)
    with chatlog_db._sa_session() as session:
        row = session.execute(
            select(ChatMessage.id, ChatCompletionAttempt.accepted_persona_attribution)
            .select_from(ChatCompletionAttempt)
            .join(ChatMessage, ChatMessage.id == ChatCompletionAttempt.completed_message_id)
            .join(ChatThread, ChatThread.id == ChatMessage.thread_id)
            .where(
                ChatCompletionAttempt.request_id == request_id,
                ChatCompletionAttempt.thread_id == thread_id,
                ChatCompletionAttempt.accepted_account_id == account_id,
                ChatCompletionAttempt.accepted_at.is_not(None),
                ChatCompletionAttempt.terminal_event_type.is_(None),
                ChatMessage.thread_id == thread_id,
                ChatThread.user_id == account_id,
                ChatMessage.user_id == account_id,
                ChatMessage.role == "assistant",
                ChatMessage.persona_execution_witness == "v1:" + request_id,
                ~select(other.request_id).where(
                    other.completed_message_id == ChatMessage.id,
                    other.request_id != request_id,
                ).exists(),
            )
        ).one_or_none()
        if row is None or row.accepted_persona_attribution is None:
            return None
        return {"message_id": row.id, **row.accepted_persona_attribution}


def list_chat_completion_attempts_for_thread(
    chatlog_db: Any, thread_id: int, *, limit: int = 100, offset: int = 0
) -> List[Dict[str, Any]]:
    """Read durable task identities for an already-authorized thread."""
    with chatlog_db._sa_session() as session:
        attempts = (
            session.query(ChatCompletionAttempt)
            .options(undefer(ChatCompletionAttempt.accepted_persona_attribution))
            .filter_by(thread_id=thread_id)
            .order_by(
                ChatCompletionAttempt.created_at.desc(),
                ChatCompletionAttempt.request_id.desc(),
            )
            .limit(limit)
            .offset(offset)
            .all()
        )
        rows: List[Dict[str, Any]] = []
        for attempt in attempts:
            completed_message_id = attempt.completed_message_id
            if completed_message_id is not None:
                assistant = (
                    session.query(ChatMessage.id)
                    .filter_by(
                        id=completed_message_id,
                        thread_id=thread_id,
                        role="assistant",
                    )
                    .one_or_none()
                )
                if assistant is None:
                    completed_message_id = None
            rows.append(
                {
                    "request_id": attempt.request_id,
                    "backend_task_id": attempt.backend_task_id,
                    "thread_id": attempt.thread_id,
                    "turn_id": attempt.turn_id,
                    "completed_message_id": completed_message_id,
                    "terminal_event_type": attempt.terminal_event_type,
                    "terminal_outcome": attempt.terminal_outcome,
                    "accepted_persona_attribution": attempt.accepted_persona_attribution,
                    "deadline_snapshot": attempt.deadline_snapshot,
                    "created_at": attempt.created_at,
                    "accepted_at": attempt.accepted_at,
                }
            )
        return rows


def _unresolved_saved_widget_source() -> Dict[str, Any]:
    """Uniform refusal for every Saved Widget source authorization failure.

    The reason is deliberately identical for "message does not exist",
    "message is in another thread", and "thread belongs to another account".
    Distinguishing them would let a caller probe for the existence of another
    account's messages.
    """
    return {
        "resolved": False,
        "reason": "source_not_authorized",
        "thread_id": None,
        "message_id": None,
        "content": None,
        "attempts": [],
    }


def read_saved_widget_source_provenance(
    chatlog_db: Any,
    *,
    thread_id: int,
    message_id: int,
    account_id: str,
) -> Dict[str, Any]:
    """Read one stored assistant message and its completion-attempt lineage.

    Narrowly scoped and read-only. This is the server-side authority for
    "where did this generated UI come from". The artifact is resolved from
    stored message content; a caller-supplied payload is never accepted as
    proof that it belongs to this message.

    Authorization rests on a single authority: the thread's owning account.
    The message's own ``user_id`` is deliberately not consulted as a second
    co-authority, for the same reason ADR-081 gives for Project ownership.

    Returns a mapping with:

    ``resolved``
        Whether the source was authorized and resolved.
    ``reason``
        Empty when resolved, otherwise ``source_not_authorized``.
    ``content``
        The stored assistant message content, when resolved.
    ``attempts``
        The durable completion attempts that reference this exact message.

    A missing, wrong-thread, or cross-account source all return the same
    shape, so a caller cannot learn whether another account's message exists.
    """
    with chatlog_db._sa_session() as session:
        message = session.query(ChatMessage).filter_by(id=message_id).one_or_none()
        if message is None or message.role != "assistant":
            return _unresolved_saved_widget_source()
        if int(message.thread_id) != int(thread_id):
            return _unresolved_saved_widget_source()

        thread = session.query(ChatThread).filter_by(id=thread_id).one_or_none()
        if thread is None or thread.user_id != account_id:
            return _unresolved_saved_widget_source()

        attempts = (
            session.query(ChatCompletionAttempt)
            .filter_by(completed_message_id=message_id)
            .all()
        )
        return {
            "resolved": True,
            "reason": "",
            "thread_id": int(thread_id),
            "message_id": int(message_id),
            "content": message.content or "",
            "attempts": [
                {
                    "request_id": attempt.request_id,
                    "accepted_at": attempt.accepted_at,
                    "terminal_event_type": attempt.terminal_event_type,
                }
                for attempt in attempts
            ],
        }


def _default_user_id() -> str:
    return _DEFAULT_USER_ID


def verify_schema_consistency(engine) -> None:
    """Validate that runtime schema matches Alembic-managed metadata."""
    insp = inspect(engine)
    logger.info("Verifying schema consistency...")
    existing_tables = set(insp.get_table_names())

    missing = sorted(EXPECTED_TABLES - existing_tables)
    if missing:
        raise RuntimeError(
            f"Expected database tables missing: {missing}. Apply latest Alembic migrations."
        )

    unexpected = sorted(existing_tables - EXPECTED_TABLES)
    if unexpected:
        logger.warning("Untracked schema objects detected: %s", unexpected)


class _PostgresGuardianDB:
    """
    Postgres adapter for Guardian persistence.

    Provides a service layer over SQLAlchemy ORM models.
    No DDL creation - schema is managed by Alembic.
    """

    def __init__(self, db_url: str) -> None:
        """
        Initialize Postgres connection.

        Args:
            db_url: PostgreSQL connection string (postgresql://...)

        Raises:
            RuntimeError: If not a Postgres URL
        """
        if not db_url or not db_url.startswith("postgresql"):
            raise RuntimeError(f"GuardianDB is Postgres-only. Got: {db_url[:30]}...")

        self.db_url = db_url
        self.engine = create_engine(
            db_url,
            poolclass=NullPool,  # Simple pool for now
            echo=False,
        )
        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
        )

        with _SCHEMA_VERIFY_LOCK:
            should_verify = db_url not in _SCHEMA_VERIFIED_URLS

        if should_verify:
            verify_schema_consistency(self.engine)
            with _SCHEMA_VERIFY_LOCK:
                _SCHEMA_VERIFIED_URLS.add(db_url)

        # Legacy flags (no-ops now, kept for compatibility)
        self._events_outbox_ready = True
        self._connector_tables_ready = True

    def get_session(self) -> Session:
        """Return a new SQLAlchemy session."""
        return self.SessionLocal()

    # =================================================================
    # Projects
    # =================================================================

    def ensure_project(
        self,
        name: str,
        description: str = "",
        system_role: str | None = None,
    ) -> int:
        """Create project if it doesn't exist, return ID."""
        with self.get_session() as session:
            project = session.query(Project).filter_by(name=name).first()
            if project:
                return project.id

            new_project = Project(
                user_id=_default_user_id(),
                name=name,
                description=description,
                system_role=system_role,
            )
            session.add(new_project)
            session.commit()
            return new_project.id

    def ensure_owned_imports_project(self, user_id: str) -> int:
        """Resolve or create Imports under the importing account's lock."""
        import hashlib

        account_id = str(user_id or "").strip()
        if not account_id:
            raise ValueError("Imports project requires an account owner")
        with self.get_session() as session:
            owner = session.execute(
                select(User.id).where(User.id == account_id).with_for_update()
            ).scalar_one_or_none()
            if owner is None:
                raise RuntimeError("Imports project owner does not exist")
            project = (
                session.query(Project)
                .filter(
                    Project.user_id == account_id,
                    Project.system_role == "imports",
                )
                .order_by(Project.id)
                .with_for_update()
                .first()
            )
            if project is not None:
                if project.archived_at is not None:
                    raise RuntimeError("The owned Imports project is not active")
                return int(project.id)

            suffix = hashlib.sha256(account_id.encode("utf-8")).hexdigest()[:8]
            for index in range(100):
                name = "Imports" if index == 0 else f"Imports ({suffix}-{index})"
                if session.query(Project.id).filter_by(
                    user_id=account_id, name=name
                ).first():
                    continue
                project = Project(
                    user_id=account_id,
                    name=name,
                    description="Account-owned imported conversations and documents",
                    system_role="imports",
                )
                session.add(project)
                session.flush()
                project_id = int(project.id)
                session.commit()
                return project_id
            raise RuntimeError("Unable to allocate an active Imports project")

    def create_project(
        self, name: str, description: str = "", user_id: str | None = None
    ) -> int:
        """Create a new project."""
        with self.get_session() as session:
            resolved_user_id = (
                str(user_id or _default_user_id()).strip() or _default_user_id()
            )
            project = Project(
                user_id=resolved_user_id,
                name=name,
                description=description,
            )
            session.add(project)
            session.commit()
            return project.id

    def ensure_default_project(self) -> int:
        """Ensure and return the canonical default project id."""
        from guardian.core.default_project import canonicalize_default_project

        project_id = canonicalize_default_project(self, logger=logger)
        if project_id is None:
            raise RuntimeError("Unable to resolve default project")
        return project_id

    def get_project_identity_depth(self, project_id: Optional[int]) -> str:
        if not project_id:
            return "light"
        with self.get_session() as session:
            project = session.query(Project).filter_by(id=project_id).first()
            if not project:
                return "light"
            depth = str(getattr(project, "identity_depth", "light")).lower()
            return "deep" if depth == "deep" else "light"

    def list_projects(self) -> List[Dict[str, Any]]:
        """List all projects."""
        with self.get_session() as session:
            projects = session.query(Project).all()
            return [
                {
                    "id": p.id,
                    "user_id": p.user_id,
                    "name": p.name,
                    "description": p.description,
                    "icon": p.icon,
                    "identity_depth": p.identity_depth,
                    "system_role": p.system_role,
                    "archived_at": p.archived_at,
                    "created_at": p.created_at,
                    "updated_at": p.updated_at,
                }
                for p in projects
            ]

    def update_project(
        self,
        project_id: int,
        name: Optional[str] = None,
        description: Optional[str] = None,
    ) -> None:
        """Update project fields."""
        with self.get_session() as session:
            project = session.query(Project).filter_by(id=project_id).first()
            if not project:
                raise ValueError(f"Project {project_id} not found")

            if name is not None:
                project.name = name
            if description is not None:
                project.description = description

            session.commit()

    def set_project_system_role(self, project_id: int, system_role: str) -> None:
        """Assign durable built-in identity during conservative bootstrap."""
        with self.get_session() as session:
            project = session.query(Project).filter_by(id=project_id).first()
            if not project:
                raise ValueError(f"Project {project_id} not found")
            project.system_role = system_role
            session.commit()

    def archive_project(self, project_id: int, archived: bool) -> None:
        """Archive or restore an ordinary Project."""
        with self.get_session() as session:
            project = session.query(Project).filter_by(id=project_id).first()
            if not project:
                raise ValueError(f"Project {project_id} not found")
            require_mutable_project_container(project)
            project.archived_at = datetime.now(timezone.utc) if archived else None
            session.commit()

    def delete_project(self, project_id: int) -> bool:
        """Delete an archived ordinary Project after atomically ejecting threads."""
        with self.get_session() as session:
            project = session.query(Project).filter_by(id=project_id).first()
            if not project:
                return False
            require_project_deletable(project)
            default_project = (
                session.query(Project)
                .filter_by(
                    user_id=project.user_id,
                    system_role=PROJECT_SYSTEM_ROLE_GENERAL,
                )
                .first()
            )
            if default_project is None:
                default_project = (
                    session.query(Project)
                    .filter(
                        Project.user_id == project.user_id,
                        func.lower(Project.name).in_(["general", "loose threads"]),
                    )
                    .order_by(Project.id.asc())
                    .first()
                )
            if default_project is None:
                raise RuntimeError("Canonical General Project is unavailable")
            session.query(ChatThread).filter_by(project_id=project_id).update(
                {"project_id": default_project.id}
            )
            session.delete(project)
            session.commit()
            return True

    def eject_threads_from_project(self, project_id: int) -> None:
        """Move all threads from project to the canonical default project."""
        default_project_id = self.ensure_default_project()
        if int(project_id) == int(default_project_id):
            return
        with self.get_session() as session:
            session.query(ChatThread).filter_by(project_id=project_id).update(
                {"project_id": default_project_id}
            )
            session.commit()

    # =================================================================
    # Chat Threads
    # =================================================================

    def _thread_to_dict(self, thread: ChatThread) -> Dict[str, Any]:
        """Serialize a chat thread with its durable config surface."""
        return {
            "id": thread.id,
            "user_id": thread.user_id,
            "title": thread.title,
            "summary": thread.summary,
            "project_id": thread.project_id,
            "project_name": thread.project.name if thread.project else None,
            "last_interaction_at": (
                thread.last_interaction_at.isoformat()
                if thread.last_interaction_at
                else None
            ),
            "parent_id": thread.parent_id,
            "active_profile_id": thread.active_profile_id,
            "active_profile_revision": thread.active_profile_revision,
            "thread_config": thread.thread_config,
            "is_diary": bool(thread.is_diary),
            "diary_mode": bool(thread.diary_mode),
            "exclude_from_identity": bool(thread.exclude_from_identity),
            "modeling_excluded": bool(thread.modeling_excluded),
            "archived_at": (
                thread.archived_at.isoformat() if thread.archived_at else None
            ),
            "created_at": (
                thread.created_at.isoformat() if thread.created_at else None
            ),
            "updated_at": (
                thread.updated_at.isoformat() if thread.updated_at else None
            ),
        }

    def create_chat_thread(
        self,
        user_id: str,
        title: str = "New Chat",
        summary: str = "",
        project_id: Optional[int] = None,
        parent_id: Optional[int] = None,
        active_profile_id: Optional[str] = None,
        diary_mode: bool = False,
        modeling_excluded: bool = False,
    ) -> Dict[str, Any]:
        """Create a new chat thread."""
        resolved_project_id = resolve_project_id_or_default(
            self, project_id, logger=logger
        )
        with self.get_session() as session:
            thread = ChatThread(
                user_id=user_id,
                title=title,
                summary=summary,
                project_id=resolved_project_id,
                parent_id=parent_id,
                active_profile_id=active_profile_id,
                is_diary=diary_mode,
                diary_mode=diary_mode,
                exclude_from_identity=modeling_excluded,
                modeling_excluded=modeling_excluded,
            )
            session.add(thread)
            session.commit()

            return self._thread_to_dict(thread)

    def ensure_chat_thread(
        self,
        thread_id: int,
        user_id: str,
        title: str = "New Chat",
        summary: str = "",
        project_id: Optional[int] = None,
        is_diary: bool = False,
        exclude_from_identity: bool = False,
        diary_mode: Optional[bool] = None,
        modeling_excluded: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Ensure thread exists, create if missing."""
        diary_flag = is_diary if diary_mode is None else diary_mode
        modeling_flag = (
            exclude_from_identity if modeling_excluded is None else modeling_excluded
        )
        resolved_project_id = resolve_project_id_or_default(
            self, project_id, logger=logger
        )
        with self.get_session() as session:
            thread = session.query(ChatThread).filter_by(id=thread_id).first()
            if thread:
                return self._thread_to_dict(thread)
            thread = ChatThread(
                id=thread_id,
                user_id=user_id,
                title=title,
                summary=summary,
                project_id=resolved_project_id,
                is_diary=diary_flag,
                diary_mode=diary_flag,
                exclude_from_identity=modeling_flag,
                modeling_excluded=modeling_flag,
            )
            session.add(thread)
            session.commit()
            return self._thread_to_dict(thread)

    def list_chat_threads(self) -> List[Dict[str, Any]]:
        """List all chat threads."""
        with self.get_session() as session:
            threads = (
                session.query(ChatThread)
                .filter(ChatThread.archived_at.is_(None))
                .order_by(
                    func.coalesce(
                        ChatThread.last_interaction_at,
                        ChatThread.updated_at,
                        ChatThread.created_at,
                    ).desc(),
                    ChatThread.id.desc(),
                )
                .all()
            )

            return [self._thread_to_dict(t) for t in threads]

    def get_chat_thread(self, thread_id: int) -> Optional[Dict[str, Any]]:
        """Get a single thread by ID."""
        with self.get_session() as session:
            thread = session.query(ChatThread).filter_by(id=thread_id).first()
            if not thread:
                return None

            return self._thread_to_dict(thread)

    def get_recent_thread(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get most recent thread for user."""
        with self.get_session() as session:
            thread = (
                session.query(ChatThread)
                .filter_by(user_id=user_id)
                .order_by(
                    func.coalesce(
                        ChatThread.last_interaction_at,
                        ChatThread.updated_at,
                        ChatThread.created_at,
                    ).desc(),
                    ChatThread.id.desc(),
                )
                .first()
            )

            if not thread:
                return None

            return self.get_chat_thread(thread.id)

    def update_thread(
        self,
        thread_id: int,
        title: Optional[str] = None,
        summary: Optional[str] = None,
        project_id: Optional[int] = None,
        project_id_set: bool = False,
        active_profile_id: Optional[str] = None,
        active_profile_id_set: bool = False,
        active_profile_revision: int | None = None,
    ) -> Optional[Dict[str, Any]]:
        """Update thread fields."""
        with self.get_session() as session:
            thread = session.query(ChatThread).filter_by(id=thread_id).first()
            if not thread:
                return None

            if title is not None:
                thread.title = title
            if summary is not None:
                thread.summary = summary
            if project_id_set:
                thread.project_id = resolve_project_id_or_default(
                    self, project_id, logger=logger
                )
            if active_profile_id_set:
                thread.active_profile_id = active_profile_id
                thread.active_profile_revision = active_profile_revision

            session.commit()
            return self.get_chat_thread(thread_id)

    def set_thread_active_profile_id(
        self,
        thread_id: int,
        profile_id: Optional[str],
        *,
        profile_revision: int | None = None,
    ) -> bool:
        with self.get_session() as session:
            thread = session.query(ChatThread).filter_by(id=thread_id).first()
            if not thread:
                return False
            thread.active_profile_id = profile_id
            thread.active_profile_revision = profile_revision
            session.commit()
            return True

    def update_thread_metadata(self, thread_id: int, metadata: Dict[str, Any]) -> bool:
        # SQL path keeps this working even if ORM model doesn't map `metadata`.
        payload = metadata or {}
        with self.get_session() as session:
            result = session.execute(
                text("""
                    UPDATE chat_threads
                    SET metadata = CAST(:metadata AS JSONB), updated_at = now()
                    WHERE id = :thread_id
                    """),
                {
                    "metadata": json.dumps(payload),
                    "thread_id": thread_id,
                },
            )
            session.commit()
            return bool(result.rowcount)

    def set_thread_profile_overrides(
        self, thread_id: int, overrides: Dict[str, Any]
    ) -> bool:
        with self.get_session() as session:
            row = session.execute(
                text("SELECT metadata FROM chat_threads WHERE id = :thread_id"),
                {"thread_id": thread_id},
            ).fetchone()
            if row is None:
                return False
            metadata = row[0] or {}
            if isinstance(metadata, str):
                try:
                    metadata = json.loads(metadata)
                except Exception:
                    metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            metadata["profile_overrides"] = dict(overrides or {})
            result = session.execute(
                text("""
                    UPDATE chat_threads
                    SET metadata = CAST(:metadata AS JSONB), updated_at = now()
                    WHERE id = :thread_id
                    """),
                {
                    "metadata": json.dumps(metadata),
                    "thread_id": thread_id,
                },
            )
            session.commit()
            return bool(result.rowcount)

    def archive_thread(self, thread_id: int) -> Optional[Dict[str, Any]]:
        """Archive a thread."""
        with self.get_session() as session:
            thread = session.query(ChatThread).filter_by(id=thread_id).first()
            if not thread:
                return None

            thread.archived_at = datetime.now(timezone.utc)
            session.commit()
            return self.get_chat_thread(thread_id)

    def unarchive_thread(self, thread_id: int) -> Optional[Dict[str, Any]]:
        """Unarchive a thread."""
        with self.get_session() as session:
            thread = session.query(ChatThread).filter_by(id=thread_id).first()
            if not thread:
                return None

            thread.archived_at = None
            session.commit()
            return self.get_chat_thread(thread_id)

    def delete_thread(self, thread_id: int, force: bool = False) -> bool:
        """Delete a thread (must be archived unless force=True)."""
        with self.get_session() as session:
            thread = session.query(ChatThread).filter_by(id=thread_id).first()
            if not thread:
                return False

            if not force and thread.archived_at is None:
                return False

            session.delete(thread)
            session.commit()
            return True

    def count_chat_threads(self) -> int:
        """Count total threads."""
        with self.get_session() as session:
            return session.query(ChatThread).count()

    def get_child_threads(self, parent_id: int) -> List[Dict[str, Any]]:
        """Get child threads of a parent."""
        with self.get_session() as session:
            threads = session.query(ChatThread).filter_by(parent_id=parent_id).all()
            return [self._thread_to_dict(t) for t in threads]

    def get_thread_summary(self, thread_id: int) -> Optional[str]:
        """Get thread summary."""
        with self.get_session() as session:
            thread = session.query(ChatThread).filter_by(id=thread_id).first()
            return thread.summary if thread else None

    # =================================================================
    # Chat Messages
    # =================================================================

    def create_native_user_message(
        self,
        thread_id: int,
        role: str,
        content: str,
        *,
        kind: str = "chat",
        event_at: Optional[datetime] = None,
        extra_meta: Optional[dict] = None,
        user_id: str | None = None,
        hosted_room_participant_id: str | None = None,
        sender_display_name_snapshot: str | None = None,
        asserted_at: Optional[datetime] = None,
    ) -> int:
        """Create a canonical native user message and stamp its origin atomically.

        This is the *trusted native creation* boundary. It is deliberately a
        separate method from :meth:`create_message` so that the importer, which
        calls the generic helper, can never receive native provenance by
        accident. The reserved assertion is written in the same transaction as
        the message row, so a failed insert leaves no apparently proven orphan.

        The timestamp is backend-generated and timezone-aware; the caller never
        supplies the assertion's contents.
        """
        if kind != "chat":
            raise ValueError("Native user creation requires an ordinary chat message")
        creation = _ordinary_native_user_creation(
            role,
            extra_meta,
            user_id,
            participant_id=hosted_room_participant_id,
            sender_name=sender_display_name_snapshot,
            asserted_at=asserted_at,
        )
        return self._create_message(
            thread_id,
            role,
            content,
            kind=kind,
            event_at=event_at,
            extra_meta=extra_meta,
            user_id=user_id,
            hosted_room_participant_id=hosted_room_participant_id,
            sender_display_name_snapshot=sender_display_name_snapshot,
            native_creation=creation,
        )

    def create_message(
        self,
        thread_id: int,
        role: str,
        content: str,
        *,
        kind: str = "chat",
        event_at: Optional[datetime] = None,
        extra_meta: Optional[dict] = None,
        user_id: str | None = None,
        hosted_room_participant_id: str | None = None,
        sender_display_name_snapshot: str | None = None,
    ) -> int:
        """Insert a generic message with no creation custody."""
        return self._create_message(
            thread_id,
            role,
            content,
            kind=kind,
            event_at=event_at,
            extra_meta=extra_meta,
            user_id=user_id,
            hosted_room_participant_id=hosted_room_participant_id,
            sender_display_name_snapshot=sender_display_name_snapshot,
        )

    def _create_message(
        self,
        thread_id: int,
        role: str,
        content: str,
        *,
        kind: str,
        event_at: datetime | None,
        extra_meta: dict | None,
        user_id: str | None,
        hosted_room_participant_id: str | None,
        sender_display_name_snapshot: str | None,
        native_creation: _NativeMessageCreation | None = None,
    ) -> int:
        validate_message_provenance(
            hosted_room_participant_id,
            sender_display_name_snapshot,
        )
        now = datetime.now(timezone.utc)
        with self.get_session() as session:
            thread_query = session.query(ChatThread).filter_by(id=thread_id)
            if native_creation is not None:
                thread_query = thread_query.with_for_update()
            thread = thread_query.first()
            if native_creation is not None and (
                thread is None or (user_id is not None and thread.user_id != user_id)
            ):
                raise ValueError("Native user message does not belong to its account")
            resolved_user_id = (
                str(
                    user_id or getattr(thread, "user_id", "") or _default_user_id()
                ).strip()
                or _default_user_id()
            )
            message = ChatMessage(
                thread_id=thread_id,
                user_id=resolved_user_id,
                role=role,
                content=content,
                kind=kind,
                event_at=event_at or datetime.now(timezone.utc),
                extra_meta=apply_native_origin_assertion(
                    extra_meta, native_creation.assertion if native_creation else None
                ),
                native_origin_custody=(
                    native_creation.custody if native_creation else None
                ),
                hosted_room_participant_id=hosted_room_participant_id,
                sender_display_name_snapshot=sender_display_name_snapshot,
            )
            session.add(message)
            if thread is not None:
                thread.updated_at = now
                thread.last_interaction_at = now
            session.commit()
            return message.id

    def record_thread_move(
        self,
        thread_id: int,
        *,
        from_project_id: int | None,
        to_project_id: int,
        user_id: str,
    ) -> dict[str, Any]:
        """Insert an explicit thread move audit row."""
        with self.get_session() as session:
            move = ThreadMove(
                thread_id=thread_id,
                from_project_id=from_project_id,
                to_project_id=to_project_id,
                user_id=user_id,
            )
            session.add(move)
            session.commit()
            return {
                "id": move.id,
                "thread_id": move.thread_id,
                "from_project_id": move.from_project_id,
                "to_project_id": move.to_project_id,
                "user_id": move.user_id,
                "timestamp": (move.timestamp.isoformat() if move.timestamp else None),
            }

    def list_messages(
        self,
        thread_id: int,
        limit: int = 50,
        offset: int = 0,
        exclude_kinds: Optional[List[str]] = None,
        before_message_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """List messages in a thread.

        When ``before_message_id`` is provided, cursor-based pagination
        is used instead of offset: only messages with an id strictly
        less than ``before_message_id`` are returned (oldest-first).
        """
        with self.get_session() as session:
            query = session.query(ChatMessage).filter_by(thread_id=thread_id)
            if before_message_id is not None:
                query = query.filter(ChatMessage.id < before_message_id)
            if exclude_kinds:
                query = query.filter(
                    or_(
                        ChatMessage.kind.is_(None),
                        ChatMessage.kind.notin_(exclude_kinds),
                    )
                )
            messages = (
                query.order_by(ChatMessage.event_at.asc(), ChatMessage.id.asc())
                .limit(limit)
                .offset(offset)
                .all()
            )

            return [
                {
                    "id": m.id,
                    "thread_id": m.thread_id,
                    "role": m.role,
                    "content": m.content,
                    "event_at": m.event_at.isoformat() if m.event_at else None,
                    "kind": m.kind,
                    "extra_meta": m.extra_meta,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in messages
            ]

    def list_messages_by_date_range(
        self,
        thread_id: int,
        start_date: str,
        end_date: Optional[str] = None,
        limit: int = 200,
    ) -> List[Dict[str, Any]]:
        """List messages in a thread ordered by event timestamp."""
        from guardian.utils.datetime import parse_ts

        with self.get_session() as session:
            query = session.query(ChatMessage).filter_by(thread_id=thread_id)
            start_dt = parse_ts(start_date)
            query = query.filter(ChatMessage.event_at >= start_dt)
            if end_date:
                end_dt = parse_ts(end_date)
                query = query.filter(ChatMessage.event_at <= end_dt)
            messages = (
                query.order_by(ChatMessage.event_at.asc(), ChatMessage.id.asc())
                .limit(limit)
                .all()
            )

            return [
                {
                    "id": m.id,
                    "thread_id": m.thread_id,
                    "role": m.role,
                    "content": m.content,
                    "event_at": m.event_at.isoformat() if m.event_at else None,
                    "kind": m.kind,
                    "extra_meta": m.extra_meta,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in messages
            ]

    def count_messages(self, thread_id: int) -> int:
        """Count messages in a thread."""
        with self.get_session() as session:
            return session.query(ChatMessage).filter_by(thread_id=thread_id).count()

    def count_all_messages(self) -> int:
        """Count all messages across all threads."""
        with self.get_session() as session:
            return session.query(ChatMessage).count()

    def delete_message(self, thread_id: int, message_id: int) -> None:
        """Delete a message."""
        with self.get_session() as session:
            message = (
                session.query(ChatMessage)
                .filter_by(id=message_id, thread_id=thread_id)
                .first()
            )
            if message:
                session.delete(message)
                session.commit()

    # =================================================================
    # Memory Entries
    # =================================================================

    def add_memory(
        self,
        user_id: str,
        silo: str,
        content: str,
        tags: str = "",
        pinned: bool = False,
    ) -> int:
        """Add a memory entry."""
        with self.get_session() as session:
            entry = MemoryEntry(
                user_id=user_id,
                silo=silo,
                content=content,
                tags=tags,
                pinned=pinned,
            )
            session.add(entry)
            session.commit()
            return entry.id

    def list_memories(
        self,
        silo: str,
        limit: int = 50,
        offset: int = 0,
        user_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        List memory entries in a silo, optionally filtered by user_id.

        Args:
            silo: Memory silo to query
            limit: Maximum number of entries to return
            offset: Number of entries to skip
            user_id: Optional user ID to filter by

        Returns:
            List of memory entries
        """
        with self.get_session() as session:
            query = session.query(MemoryEntry).filter_by(silo=silo)
            if user_id:
                query = query.filter_by(user_id=user_id)
            entries = (
                query.order_by(MemoryEntry.updated_at.desc())
                .limit(limit)
                .offset(offset)
                .all()
            )

            return [
                {
                    "id": e.id,
                    "user_id": e.user_id,
                    "silo": e.silo,
                    "content": e.content,
                    "tags": e.tags,
                    "pinned": e.pinned,
                    "created_at": e.created_at.isoformat() if e.created_at else None,
                    "updated_at": e.updated_at.isoformat() if e.updated_at else None,
                }
                for e in entries
            ]

    def count_memories(self, silo: str, user_id: Optional[str] = None) -> int:
        """
        Count memory entries in a silo, optionally filtered by user_id.

        Args:
            silo: Memory silo to query
            user_id: Optional user ID to filter by

        Returns:
            Count of memory entries
        """
        with self.get_session() as session:
            query = session.query(MemoryEntry).filter_by(silo=silo)
            if user_id:
                query = query.filter_by(user_id=user_id)
            return query.count()

    def get_memory(self, entry_id: int) -> Optional[Dict[str, Any]]:
        """
        Get a single memory entry by ID.

        Args:
            entry_id: Memory entry ID

        Returns:
            Memory entry dictionary or None if not found
        """
        with self.get_session() as session:
            entry = session.query(MemoryEntry).filter_by(id=entry_id).first()
            if not entry:
                return None
            return {
                "id": entry.id,
                "user_id": entry.user_id,
                "silo": entry.silo,
                "content": entry.content,
                "tags": entry.tags,
                "pinned": entry.pinned,
                "created_at": (
                    entry.created_at.isoformat() if entry.created_at else None
                ),
                "updated_at": (
                    entry.updated_at.isoformat() if entry.updated_at else None
                ),
            }

    def update_memory(
        self,
        entry_id: int,
        content: Optional[str] = None,
        tags: Optional[str] = None,
        pinned: Optional[bool] = None,
    ) -> None:
        """Update memory entry fields."""
        with self.get_session() as session:
            entry = session.query(MemoryEntry).filter_by(id=entry_id).first()
            if not entry:
                return

            if content is not None:
                entry.content = content
            if tags is not None:
                entry.tags = tags
            if pinned is not None:
                entry.pinned = pinned

            session.commit()

    def delete_memory(self, entry_id: int) -> None:
        """Delete a memory entry."""
        with self.get_session() as session:
            entry = session.query(MemoryEntry).filter_by(id=entry_id).first()
            if entry:
                session.delete(entry)
                session.commit()

    def prune_midterm(self, cutoff: str) -> int:
        """Prune old midterm memories."""
        with self.get_session() as session:
            count = (
                session.query(MemoryEntry)
                .filter(
                    MemoryEntry.silo == "midterm",
                    MemoryEntry.updated_at < cutoff,
                )
                .delete()
            )
            session.commit()
            return count

    # =================================================================
    # Personal Facts
    # =================================================================

    def _fact_to_dict(self, fact: PersonalFact) -> Dict[str, Any]:
        return {
            "id": fact.id,
            "user_id": fact.user_id,
            "key": fact.key,
            "value": fact.value,
            "status": fact.status,
            "confidence": fact.confidence,
            "is_active": fact.is_active,
            "last_confirmed_at": (
                fact.last_confirmed_at.isoformat() if fact.last_confirmed_at else None
            ),
            "guardrail_metadata": fact.guardrail_metadata,
            "created_at": fact.created_at.isoformat() if fact.created_at else None,
            "updated_at": fact.updated_at.isoformat() if fact.updated_at else None,
        }

    def _evidence_to_dict(self, evidence: PersonalFactEvidence) -> Dict[str, Any]:
        return {
            "id": evidence.id,
            "fact_id": evidence.fact_id,
            "source_message_id": evidence.source_message_id,
            "excerpt": evidence.excerpt,
            "modality": evidence.modality,
            "confidence": evidence.confidence,
            "source_type": evidence.source_type,
            "evidence_meta": evidence.evidence_meta,
            "created_at": (
                evidence.created_at.isoformat() if evidence.created_at else None
            ),
        }

    def _revision_to_dict(self, revision: PersonalFactRevision) -> Dict[str, Any]:
        return {
            "id": revision.id,
            "fact_id": revision.fact_id,
            "actor": revision.actor,
            "action": revision.action,
            "field_changed": revision.field_changed,
            "old_value": revision.old_value,
            "new_value": revision.new_value,
            "reason": revision.reason,
            "created_at": (
                revision.created_at.isoformat() if revision.created_at else None
            ),
        }

    def _fact_filter_query(
        self,
        session: Session,
        user_id: str,
        status: Optional[str] = None,
        active_only: bool = True,
        thread_id: Optional[int] = None,
    ):
        """Build the canonical Personal Fact read filter.

        ``list_facts`` and ``count_facts`` must agree on this predicate so a
        reported ``total`` always describes the same population the page is
        drawn from.
        """
        query = session.query(PersonalFact).filter_by(user_id=user_id)
        if status:
            query = query.filter_by(status=status)
        if active_only:
            query = query.filter_by(is_active=True)
        if thread_id is not None:
            # Thread membership lives in the evidence metadata, so restrict on
            # the evidence table instead of scanning every fact's evidence
            # rows in Python. ``->>`` yields the JSON scalar as text, which
            # matches both numeric and string encodings of the thread id.
            thread_fact_ids = select(PersonalFactEvidence.fact_id).where(
                PersonalFactEvidence.evidence_meta["thread_id"].astext == str(thread_id)
            )
            query = query.filter(PersonalFact.id.in_(thread_fact_ids))
        return query

    def list_facts(
        self,
        user_id: str,
        status: Optional[str] = None,
        active_only: bool = True,
        limit: int = 100,
        offset: int = 0,
        thread_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """List personal facts for a user.

        ``offset`` and ``thread_id`` are applied in SQL so a caller can page
        through a population larger than a single fetch window. Ordering is
        ``updated_at DESC, id DESC`` so that repeated pages over an unchanged
        dataset are deterministic.
        """
        with self.get_session() as session:
            query = self._fact_filter_query(
                session,
                user_id,
                status=status,
                active_only=active_only,
                thread_id=thread_id,
            )
            query = query.order_by(
                PersonalFact.updated_at.desc(), PersonalFact.id.desc()
            )
            if limit is not None:
                query = query.limit(limit)
            if offset:
                query = query.offset(offset)
            facts = query.all()
            return [self._fact_to_dict(fact) for fact in facts]

    def count_facts(
        self,
        user_id: str,
        status: Optional[str] = None,
        active_only: bool = True,
        thread_id: Optional[int] = None,
    ) -> int:
        """Count the personal facts a caller would page through.

        Uses the same predicate as :meth:`list_facts` and is independent of any
        page-size limit.
        """
        with self.get_session() as session:
            query = self._fact_filter_query(
                session,
                user_id,
                status=status,
                active_only=active_only,
                thread_id=thread_id,
            )
            total = query.with_entities(func.count(PersonalFact.id)).scalar()
            return int(total or 0)

    def create_fact(
        self,
        user_id: str,
        key: str,
        value: str,
        status: str = "candidate",
        confidence: float = 0.5,
        guardrail_metadata: dict | None = None,
    ) -> int:
        """Create a personal fact."""
        with self.get_session() as session:
            fact = PersonalFact(
                user_id=user_id,
                key=key,
                value=value,
                status=status,
                confidence=confidence,
                is_active=True,
                guardrail_metadata=guardrail_metadata,
            )
            session.add(fact)
            session.commit()
            return fact.id

    def get_fact(self, fact_id: int) -> Optional[Dict[str, Any]]:
        """Fetch a fact by id."""
        with self.get_session() as session:
            fact = session.query(PersonalFact).filter_by(id=fact_id).first()
            if not fact:
                return None
            return self._fact_to_dict(fact)

    def _add_fact_revision(
        self,
        session: Session,
        *,
        fact_id: int,
        actor: str,
        action: str,
        field_changed: Optional[str] = None,
        old_value: Optional[str] = None,
        new_value: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> None:
        revision = PersonalFactRevision(
            fact_id=fact_id,
            actor=actor,
            action=action,
            field_changed=field_changed,
            old_value=old_value,
            new_value=new_value,
            reason=reason,
        )
        session.add(revision)

    def update_fact(
        self,
        fact_id: int,
        *,
        value: Optional[str] = None,
        status: Optional[str] = None,
        confidence: Optional[float] = None,
        actor: str = "system",
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update a personal fact and record revisions."""
        with self.get_session() as session:
            fact = session.query(PersonalFact).filter_by(id=fact_id).first()
            if not fact:
                raise ValueError(f"Fact {fact_id} not found")

            if value is not None and value != fact.value:
                self._add_fact_revision(
                    session,
                    fact_id=fact.id,
                    actor=actor,
                    action="value_updated",
                    field_changed="value",
                    old_value=fact.value,
                    new_value=value,
                    reason=reason,
                )
                fact.value = value

            if status is not None and status != fact.status:
                self._add_fact_revision(
                    session,
                    fact_id=fact.id,
                    actor=actor,
                    action="status_updated",
                    field_changed="status",
                    old_value=fact.status,
                    new_value=status,
                    reason=reason,
                )
                fact.status = status
                if status == "verified":
                    fact.last_confirmed_at = datetime.now(timezone.utc)

            if confidence is not None and confidence != fact.confidence:
                self._add_fact_revision(
                    session,
                    fact_id=fact.id,
                    actor=actor,
                    action="confidence_updated",
                    field_changed="confidence",
                    old_value=str(fact.confidence),
                    new_value=str(confidence),
                    reason=reason,
                )
                fact.confidence = confidence

            fact.updated_at = datetime.now(timezone.utc)
            session.add(fact)
            session.commit()
            return self._fact_to_dict(fact)

    def deactivate_fact(
        self,
        fact_id: int,
        *,
        actor: str = "system",
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Archive a fact and mark it inactive."""
        with self.get_session() as session:
            fact = session.query(PersonalFact).filter_by(id=fact_id).first()
            if not fact:
                raise ValueError(f"Fact {fact_id} not found")

            self._add_fact_revision(
                session,
                fact_id=fact.id,
                actor=actor,
                action="deactivated",
                field_changed="is_active",
                old_value=str(fact.is_active),
                new_value="False",
                reason=reason,
            )
            fact.is_active = False
            fact.status = "archived"
            fact.updated_at = datetime.now(timezone.utc)
            session.add(fact)
            session.commit()
            return self._fact_to_dict(fact)

    def list_fact_evidence(self, fact_id: int) -> List[Dict[str, Any]]:
        """List evidence rows for a fact."""
        with self.get_session() as session:
            evidence = (
                session.query(PersonalFactEvidence)
                .filter_by(fact_id=fact_id)
                .order_by(PersonalFactEvidence.created_at.asc())
                .all()
            )
            return [self._evidence_to_dict(row) for row in evidence]

    def list_fact_evidence_for_facts(
        self, fact_ids: List[int]
    ) -> Dict[int, List[Dict[str, Any]]]:
        """List evidence rows for a set of facts in one query.

        Returns a mapping of fact id to its evidence rows, ordered by
        ``created_at`` ascending. Used to attach matching evidence to a page
        of candidates without issuing one query per fact.
        """
        wanted = [int(fact_id) for fact_id in fact_ids or []]
        if not wanted:
            return {}
        with self.get_session() as session:
            rows = (
                session.query(PersonalFactEvidence)
                .filter(PersonalFactEvidence.fact_id.in_(wanted))
                .order_by(
                    PersonalFactEvidence.fact_id.asc(),
                    PersonalFactEvidence.created_at.asc(),
                )
                .all()
            )
            grouped: Dict[int, List[Dict[str, Any]]] = {}
            for row in rows:
                grouped.setdefault(int(row.fact_id), []).append(
                    self._evidence_to_dict(row)
                )
            return grouped

    def add_fact_evidence(
        self,
        fact_id: int,
        source_message_id: Optional[int],
        excerpt: Optional[str],
        *,
        modality: str = "text",
        confidence: float = 0.5,
        source_type: str = "runtime_extraction",
        evidence_meta: Optional[dict] = None,
    ) -> int:
        """Add evidence to a fact."""
        with self.get_session() as session:
            evidence = PersonalFactEvidence(
                fact_id=fact_id,
                source_message_id=source_message_id,
                excerpt=excerpt,
                modality=modality,
                confidence=confidence,
                source_type=source_type,
                evidence_meta=evidence_meta or {},
            )
            session.add(evidence)
            session.commit()
            return evidence.id

    def get_fact_revisions(self, fact_id: int) -> List[Dict[str, Any]]:
        """Fetch revision history for a fact."""
        with self.get_session() as session:
            revisions = (
                session.query(PersonalFactRevision)
                .filter_by(fact_id=fact_id)
                .order_by(PersonalFactRevision.created_at.desc())
                .all()
            )
            return [self._revision_to_dict(row) for row in revisions]

    # ── guardrail metadata backfill helpers ────────────────────────────

    def list_candidate_facts_missing_guardrail(
        self,
        user_id: str,
    ) -> List[Dict[str, Any]]:
        """Return candidate/disputed personal facts that lack guardrail_metadata.

        This is a narrow helper for the guardrail metadata backfill script.
        Only rows with status 'candidate' or 'disputed' are returned.
        Verified and archived facts are excluded.
        """
        with self.get_session() as session:
            facts = (
                session.query(PersonalFact)
                .filter(
                    PersonalFact.user_id == user_id,
                    PersonalFact.status.in_(["candidate", "disputed"]),
                    PersonalFact.guardrail_metadata.is_(None),
                )
                .order_by(PersonalFact.id.asc())
                .all()
            )
            return [self._fact_to_dict(fact) for fact in facts]

    def set_fact_guardrail_metadata(
        self,
        fact_id: int,
        guardrail_metadata: dict,
    ) -> bool:
        """Set only the guardrail_metadata column on a personal fact.

        This is a narrow helper for the guardrail metadata backfill script.
        It does not create a revision row, does not change key/value/status/
        confidence/evidence, and does not change runtime eligibility.

        Returns True if a row was updated.
        """
        with self.get_session() as session:
            fact = session.query(PersonalFact).filter_by(id=fact_id).first()
            if not fact:
                return False
            fact.guardrail_metadata = dict(guardrail_metadata)
            fact.updated_at = datetime.now(timezone.utc)
            session.add(fact)
            session.commit()
            return True

    # =================================================================
    # Connectors
    # =================================================================

    def list_connector_configs(
        self, type_filter: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List connector configurations."""
        with self.get_session() as session:
            query = session.query(ConnectorConfig)
            if type_filter:
                query = query.filter_by(type=type_filter)

            configs = query.all()
            return [
                {
                    "id": c.id,
                    "name": c.name,
                    "type": c.type,
                    "settings": c.config,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                }
                for c in configs
            ]

    def list_connector_configs_with_last_run(self) -> List[Dict[str, Any]]:
        """List connector configs with last run info."""
        configs = self.list_connector_configs()
        for cfg in configs:
            cfg["last_run"] = self.get_last_connector_run(cfg["id"])
        return configs

    def get_connector_config(self, name: str) -> Optional[Dict[str, Any]]:
        """Get connector config by name."""
        with self.get_session() as session:
            config = session.query(ConnectorConfig).filter_by(name=name).first()
            if not config:
                return None

            return {
                "id": config.id,
                "name": config.name,
                "type": config.type,
                "settings": config.config,
                "created_at": (
                    config.created_at.isoformat() if config.created_at else None
                ),
                "updated_at": (
                    config.updated_at.isoformat() if config.updated_at else None
                ),
            }

    def create_connector_config(
        self, name: str, type_: str, settings: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create a new connector config."""
        with self.get_session() as session:
            config = ConnectorConfig(
                name=name,
                type=type_,
                config=settings,
            )
            session.add(config)
            session.commit()

            return {
                "id": config.id,
                "name": config.name,
                "type": config.type,
                "settings": config.config,
                "created_at": (
                    config.created_at.isoformat() if config.created_at else None
                ),
                "updated_at": (
                    config.updated_at.isoformat() if config.updated_at else None
                ),
            }

    def update_connector_config(
        self, name: str, config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Update connector config settings."""
        with self.get_session() as session:
            connector = session.query(ConnectorConfig).filter_by(name=name).first()
            if not connector:
                raise ValueError(f"Connector {name} not found")

            connector.config = config
            session.commit()

            return {
                "id": connector.id,
                "name": connector.name,
                "type": connector.type,
                "settings": connector.config,
                "created_at": (
                    connector.created_at.isoformat() if connector.created_at else None
                ),
                "updated_at": (
                    connector.updated_at.isoformat() if connector.updated_at else None
                ),
            }

    def create_connector_run(
        self,
        config_id: int,
        status: str,
        started_at: str,
    ) -> Dict[str, Any]:
        """Create a connector run record."""
        with self.get_session() as session:
            run = ConnectorRun(
                config_id=config_id,
                status=status,
                started_at=started_at,
            )
            session.add(run)
            session.commit()

            return {
                "id": run.id,
                "config_id": run.config_id,
                "status": run.status,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                "error": run.error,
                "document_count": run.document_count,
            }

    def complete_connector_run(
        self,
        run_id: int,
        status: str,
        finished_at: str,
        error: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Complete a connector run."""
        with self.get_session() as session:
            run = session.query(ConnectorRun).filter_by(id=run_id).first()
            if not run:
                raise ValueError(f"Run {run_id} not found")

            run.status = status
            run.finished_at = finished_at
            run.error = error
            session.commit()

            return {
                "id": run.id,
                "config_id": run.config_id,
                "status": run.status,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                "error": run.error,
                "document_count": run.document_count,
            }

    def get_last_connector_run(self, config_id: int) -> Optional[Dict[str, Any]]:
        """Get last run for a connector."""
        with self.get_session() as session:
            run = (
                session.query(ConnectorRun)
                .filter_by(config_id=config_id)
                .order_by(ConnectorRun.started_at.desc())
                .first()
            )

            if not run:
                return None

            return {
                "id": run.id,
                "config_id": run.config_id,
                "status": run.status,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                "error": run.error,
                "document_count": run.document_count,
            }

    def upsert_raw_documents(
        self, config_id: int, documents: List[Dict[str, Any]]
    ) -> None:
        """Upsert raw documents from a connector."""
        with self.get_session() as session:
            for doc in documents:
                external_id = doc.get("external_id", doc.get("id"))

                # Check if exists
                existing = (
                    session.query(RawDocument)
                    .filter_by(config_id=config_id, external_id=str(external_id))
                    .first()
                )

                if existing:
                    existing.payload = doc
                else:
                    new_doc = RawDocument(
                        config_id=config_id,
                        external_id=str(external_id),
                        payload=doc,
                    )
                    session.add(new_doc)

            session.commit()

    def _oauth_connection_to_dict(self, row: OAuthConnection) -> Dict[str, Any]:
        return {
            "id": row.id,
            "user_id": row.user_id,
            "provider": row.provider,
            "mode": row.mode,
            "scopes": list(row.scopes or []),
            "status": row.status,
            "encrypted_refresh_token": row.encrypted_refresh_token,
            "encrypted_access_token": row.encrypted_access_token,
            "relay_grant_id": row.relay_grant_id,
            "expires_at": row.expires_at,
            "last_refresh_at": row.last_refresh_at,
            "last_error": row.last_error,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }

    def upsert_oauth_connection(
        self,
        *,
        user_id: str,
        provider: str,
        mode: str,
        scopes: List[str] | None,
        status: str,
        encrypted_refresh_token: str | None = None,
        encrypted_access_token: str | None = None,
        relay_grant_id: str | None = None,
        expires_at: datetime | None = None,
        last_refresh_at: datetime | None = None,
        last_error: str | None = None,
    ) -> Dict[str, Any]:
        """Create/update OAuth connection state."""
        with self.get_session() as session:
            row = (
                session.query(OAuthConnection)
                .filter_by(user_id=user_id, provider=provider, mode=mode)
                .first()
            )
            if not row:
                row = OAuthConnection(
                    user_id=user_id,
                    provider=provider,
                    mode=mode,
                )
                session.add(row)

            row.scopes = list(scopes or [])
            row.status = status
            row.encrypted_refresh_token = encrypted_refresh_token
            row.encrypted_access_token = encrypted_access_token
            row.relay_grant_id = relay_grant_id
            row.expires_at = expires_at
            if last_refresh_at is not None:
                row.last_refresh_at = last_refresh_at
            row.last_error = last_error
            session.commit()
            session.refresh(row)
            return self._oauth_connection_to_dict(row)

    def get_oauth_connection(
        self,
        *,
        user_id: str,
        provider: str,
        mode: str | None = None,
    ) -> Optional[Dict[str, Any]]:
        """Return the most recent OAuth connection row for a user/provider."""
        with self.get_session() as session:
            query = session.query(OAuthConnection).filter_by(
                user_id=user_id,
                provider=provider,
            )
            if mode:
                query = query.filter_by(mode=mode)
            row = query.order_by(OAuthConnection.updated_at.desc()).first()
            if not row:
                return None
            return self._oauth_connection_to_dict(row)

    def disconnect_oauth_connection(
        self,
        *,
        user_id: str,
        provider: str,
        mode: str | None = None,
    ) -> int:
        """Mark OAuth connections disconnected and clear persisted tokens."""
        with self.get_session() as session:
            query = session.query(OAuthConnection).filter_by(
                user_id=user_id,
                provider=provider,
            )
            if mode:
                query = query.filter_by(mode=mode)
            rows = query.all()
            now = datetime.now(timezone.utc)
            for row in rows:
                row.status = "disconnected"
                row.encrypted_refresh_token = None
                row.encrypted_access_token = None
                row.relay_grant_id = None
                row.expires_at = None
                row.last_error = None
                row.last_refresh_at = now
            session.commit()
            return len(rows)

    # =================================================================
    # Sync Jobs
    # =================================================================

    def ensure_sync_job_support(self) -> None:
        """No-op: Tables created by Alembic."""
        pass

    # =================================================================
    # Audit Log
    # =================================================================

    def write_audit_log(
        self,
        event: str,
        entity: str,
        entity_id: str,
        user_id: str,
    ) -> None:
        """Write an audit log entry."""
        try:
            with self.get_session() as session:
                log_entry = AuditLog(
                    event=event,
                    entity=entity,
                    entity_id=entity_id,
                    user_id=user_id,
                )
                session.add(log_entry)
                session.commit()
        except Exception:
            # Don't crash app if audit logging fails
            pass

    # =================================================================
    # Utility / Compatibility
    # =================================================================

    def table_exists(self, table_name: str) -> bool:
        """Check if a table exists."""
        with self.get_session() as session:
            result = session.execute(
                text("""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables
                        WHERE table_schema = 'public'
                        AND table_name = :table_name
                    )
                """),
                {"table_name": table_name},
            )
            return result.scalar()

    def list_threads(
        self, user_id: Optional[str] = None, project_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List threads with optional filters (legacy API compat)."""
        with self.get_session() as session:
            query = session.query(ChatThread)

            if user_id:
                query = query.filter_by(user_id=user_id)
            if project_id:
                query = query.filter_by(project_id=int(project_id))

            threads = query.all()
            return [self._thread_to_dict(t) for t in threads]

    def get_thread(self, thread_id: int) -> Optional[tuple]:
        """Get thread as tuple (legacy API compat)."""
        thread_dict = self.get_chat_thread(thread_id)
        if not thread_dict:
            return None

        return (
            thread_dict["id"],
            thread_dict["parent_id"],
            None,  # session_id (deprecated)
            thread_dict["summary"],
            thread_dict["created_at"],
            thread_dict["user_id"],
            thread_dict["project_id"],
        )

    def create_thread(
        self,
        parent_thread_id: Optional[int] = None,
        session_id: Optional[str] = None,
        summary: str = "",
        user_id: str = "default",
        project_id: Optional[str] = None,
    ) -> int:
        """Create thread (legacy API compat)."""
        proj_id = resolve_project_id_or_default(self, project_id, logger=logger)
        thread = self.create_chat_thread(
            user_id=user_id,
            title="New Chat",
            summary=summary,
            project_id=proj_id,
            parent_id=parent_thread_id,
        )
        return thread["id"]

    # Stubs for methods that may be called but are no longer needed
    def search_memory(
        self, query: str, limit: int, user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """TODO: Implement full-text search over memory entries."""
        return []

    def search_github_memory(
        self,
        query: str,
        repo: Optional[str] = None,
        limit: int = 20,
        user_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """TODO: Implement GitHub memory search."""
        return []

    def insert_memory_event(
        self,
        content: str,
        tag: Optional[str],
        agent: str,
        type_: str,
        parent_id: Optional[int],
        user_id: Optional[str] = None,
    ) -> None:
        """TODO: Implement memory event logging."""
        pass

    def history_entries(
        self,
        limit: int,
        tag: Optional[str] = None,
        agent: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """TODO: Implement history query."""
        return []


class GuardianDB:
    """Postgres-only façade over ``_PostgresGuardianDB``."""

    def __init__(self, db_url: Optional[str] = None, **_: Any) -> None:
        if not db_url:
            raise RuntimeError("GuardianDB now requires a Postgres DATABASE_URL")
        if "://" not in str(db_url):
            raise RuntimeError(
                "SQLite backend has been removed; provide a Postgres DATABASE_URL"
            )
        self._impl = _PostgresGuardianDB(db_url=db_url)
        self.backend = "postgres"

    def __getattr__(self, name: str) -> Any:
        """
        Delegate attribute access to the underlying implementation instance.

        This keeps the public surface area aligned with the original
        GuardianDB APIs without having to re-declare each method.
        """
        return getattr(self._impl, name)


def load_guardian_db_from_env() -> Optional[GuardianDB]:
    db_url = os.getenv("GUARDIAN_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not db_url:
        return None
    with _GUARDIAN_DB_CACHE_LOCK:
        cached = _GUARDIAN_DB_CACHE.get(db_url)
        if cached is not None:
            return cached
        instance = GuardianDB(db_url)
        _GUARDIAN_DB_CACHE[db_url] = instance
        return instance
