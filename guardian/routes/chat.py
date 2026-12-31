"""
Chat Routes
~~~~~~~~~~~

Frontend contract (primary calls today):
- POST   /api/chat/threads                     -> create a thread
- GET    /api/chat/threads                     -> list threads
- POST   /api/chat/{thread_id}/messages        -> append a user message
- GET    /api/chat/{thread_id}/messages        -> fetch thread messages
- POST   /api/chat/{thread_id}/complete        -> run completion (depth query param optional)
- POST   /api/chat                             -> simple chat helper used by legacy API helper
"""

import asyncio
import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, AsyncGenerator, Dict, List, Literal, Optional
from urllib.parse import quote, unquote

from fastapi import (
    APIRouter,
    Body,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.responses import JSONResponse
from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    StrictStr,
    ValidationError,
    field_validator,
    model_validator,
)
from starlette.responses import StreamingResponse

from guardian.cognition.identity_policy import can_run_deep_identity_modeling
from guardian.cognition.system_profiles.resolver import ProfileResolutionError
from guardian.command_bus.contracts import ActorSpec, InvokeArguments, InvokeRequest
from guardian.command_bus.invoke import execute_invoke
from guardian.command_bus.loopback_http_adapter import resolve_loopback_base
from guardian.context.context_directive_resolver import (
    resolve_context_request_plans,
    serialize_context_request_plans,
)
from guardian.context.retrieval_router_policy import source_mode_boundary_label
from guardian.conversation_origin import (
    CANONICAL_ORIGIN_SYSTEMS,
    DEFAULT_ORIGIN_SYSTEM,
    ConversationOriginSystem,
    resolve_canonical_origin,
)
from guardian.core import dependencies as _core_dependencies
from guardian.core import event_bus
from guardian.core.account_history_recall import (
    MAX_DATE_BOUND_CHARACTERS,
    MAX_QUERY_CHARACTERS,
    MAX_RETURNED_MATCHES,
    AccountHistoryRecallAccessDenied,
    AccountHistoryRecallUnavailable,
    InvalidAccountHistoryRecallRequest,
    _read_only_session_factory,
    parse_recall_bound,
    search_account_history,
)
from guardian.core.auth import (
    reject_mixed_principal_credentials,
    resolve_account_session_subject,
)
from guardian.core.auth_dependencies import get_current_user_id  # noqa: F401
from guardian.core.candidate_trace_store import (
    get_latest_candidate_trace as _get_latest_candidate_trace,
)
from guardian.core.chat_attachments import extract_attachments_and_text
from guardian.core.chat_completion_service import (
    CHAT_COMPLETE_ENQUEUE_ERROR_CODE,
    CHAT_COMPLETE_TASK_CREATED_EVENT_ERROR_CODE,
    DEBUG_LATEST_COMPLETION_TASK_ID_METADATA_KEY,
    DEBUG_LATEST_RAG_TRACE_METADATA_KEY,
    DEBUG_RAG_TRACE_CANDIDATE_METADATA_KEY,
    PROVIDER_CAPTURE_MAX_BYTES,
    PROVIDER_CAPTURE_ORIGIN_MARKER,
    ChatCompletionEnqueueError,
    _merge_thread_metadata_patch,
    enable_provider_request_capture,
    enqueue_chat_completion,
    provider_capture_scope,
    read_provider_request_captures,
    reconcile_chat_attempt_receipts,
    resolve_thread_completion_settings,
    store_provider_request_capture,
)
from guardian.core.chat_postgres_deadline import (
    PostgresOperationTimeout,
    postgres_operation_scope,
)
from guardian.core.chat_thinking_effort import validate_effort
from guardian.core.db import (
    MERGE_MESSAGE_METADATA_SQL,
    StaleChatTurnError,
    find_conflicting_source_lineage,
    get_chat_completion_attempt_by_task_id,
    list_chat_completion_attempts_for_thread,
    reject_imported_origin_claim,
    reject_native_origin_custody_claim,
)
from guardian.core.dependencies import RequestUserScope
from guardian.core.dependencies import get_account_user_scope as get_request_user_scope
from guardian.core.dependencies import get_single_user_id, require_service_capability
from guardian.core.event_graph import get_event_writer
from guardian.core.graph_write_inspection_store import (
    get_latest_graph_write_inspection as _get_latest_graph_write_inspection,
)
from guardian.core.request_correlation import normalize_request_id
from guardian.core.thread_access import require_thread_read_access
from guardian.depth import (
    DepthDowngradeReason,
    DepthMode,
    ProjectDepthState,
    classify_project_identity_depth,
    normalize_project_identity_depth,
    normalize_requested_depth_raw,
    project_requested_depth_mode,
    resolve_depth,
)
from guardian.evals.spine import get_latest_eval_diagnostics
from guardian.fact_candidate_pipeline import (
    process_user_message as _process_fact_candidates,
)
from guardian.protocol_tokens import (
    AcceptanceStatus,
    ChatEventType,
    TraceSnapshotAbsenceReason,
)
from guardian.queue import task_events
from guardian.queue.redis_queue import (
    RedisOperationTimeout,
    enqueue,
    enqueue_chat_embed,
    redis_operation_scope,
    run_with_redis_timeout,
)
from guardian.queue.turn_lock import acquire_turn_lock, release_turn_lock
from guardian.routes import command_bus as command_bus_routes
from guardian.services import iddb_settings_service
from guardian.slash_commands import (
    MAX_SEARCH_QUERY_LENGTH,
    MAX_SEARCH_RESULTS,
    SLASH_COMMAND_MANIFEST,
    SLASH_INTENT_IDS,
    SlashCommandCatalog,
    SlashCommandIntentKind,
    SlashCommandRetrievalHint,
    search_slash_commands,
)
from guardian.tasks.types import ChatCompletionTask, StructuredDocumentSelection
from guardian.utils.log_safety import install_safe_logging
from guardian.voice.audio_assets import list_message_audio_assets

install_safe_logging()
logger = logging.getLogger(__name__)
COMPLETION_SERVICE_UNAVAILABLE_MESSAGE = (
    "Completion service unavailable — check Docker/Redis."
)


def _completion_service_unavailable(reason: str) -> HTTPException:
    return HTTPException(
        status_code=503,
        detail={
            "error": "completion_service_unavailable",
            "reason": reason,
            "message": COMPLETION_SERVICE_UNAVAILABLE_MESSAGE,
        },
    )


def _run_completion_redis_op(fn, *, reason: str, log_message: str):
    try:
        return run_with_redis_timeout(fn)
    except (RedisOperationTimeout, Exception) as exc:
        logger.warning(log_message, exc)
        raise _completion_service_unavailable(reason)


def _request_account_id(
    request_user_scope: RequestUserScope,
) -> str:
    account_id = str(request_user_scope.account_id or "").strip()
    if account_id:
        return account_id

    user_id = str(getattr(request_user_scope, "user_id", "") or "").strip()
    if user_id:
        return user_id

    return get_single_user_id()


def _resolve_thread_owner_hint(
    raw_user_id: Any,
    request_user_scope: RequestUserScope,
) -> str:
    requested_user_id = str(raw_user_id or "").strip()
    account_id = _request_account_id(request_user_scope)
    if request_user_scope.multi_user_enabled:
        if requested_user_id and requested_user_id != account_id:
            raise HTTPException(
                status_code=403,
                detail="Requested user_id does not match the authenticated account",
            )
        return account_id
    return account_id


def _native_message_writer_scope(
    scope: RequestUserScope, api_key: str, request: Request | None
) -> dict[str, Any]:
    """Add a writer principal only when the request has bound authority."""
    if scope.account_id:
        return {"authenticated_account_id": scope.account_id}
    if (
        request is None
        or scope.multi_user_enabled
        or _core_dependencies.is_private_preview()
        or _core_dependencies._auth_mode() != "local"
        or scope.user_id != get_single_user_id()
    ):
        return {}
    local_key = _core_dependencies._valid_local_api_key_candidate(
        request.headers.get("X-API-Key"), request.headers.get("Authorization")
    )
    if local_key is not None and local_key[1] == api_key:
        return {"authenticated_account_id": scope.user_id}
    return {}


def _scope_query_user_id(
    requested_user_id: Optional[str],
    request_user_scope: RequestUserScope,
) -> Optional[str]:
    if not request_user_scope.multi_user_enabled:
        return requested_user_id
    account_id = _request_account_id(request_user_scope)
    if requested_user_id and requested_user_id != account_id:
        raise HTTPException(
            status_code=403,
            detail="Requested user_id does not match the authenticated account",
        )
    return account_id


def _require_thread_account_scope(
    thread_id: int,
    request_user_scope: RequestUserScope,
    *,
    thread: dict[str, Any] | None = None,
) -> dict[str, Any]:
    access = require_thread_read_access(
        thread_id,
        request_user_scope,
        thread_lookup=chatlog_db.get_chat_thread,
        thread=thread or None,
    )
    assert access.thread is not None
    return access.thread


def _require_existing_thread_account_scope(
    thread_id: int,
    request_user_scope: RequestUserScope,
    *,
    thread: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    thread_record = thread
    if thread_record is None:
        getter = getattr(chatlog_db, "get_chat_thread", None)
        if callable(getter):
            try:
                thread_record = getter(thread_id)
            except Exception:
                thread_record = None
    if thread_record is None:
        return None
    return _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread_record,
    )


def _slash_intent_origin_segment(
    slash_intent: Any | None,
) -> str:
    if slash_intent is None:
        return ""

    payload = slash_intent.model_dump(exclude_none=True)
    bounded_payload = {
        key: payload[key]
        for key in ("commandId", "intentKind", "retrievalHint")
        if key in payload
    }
    try:
        encoded = quote(
            json.dumps(bounded_payload, ensure_ascii=False, separators=(",", ":")),
            safe="",
        )
    except Exception:
        logger.debug(
            "[chat.complete] failed to encode slash intent origin segment",
            exc_info=True,
        )
        return ""
    return f"|slash_intent={encoded}"


def _normalize_context_directives(
    context_directives: list["ContextDirectiveRequest"] | None,
) -> list[dict[str, str]] | None:
    if not context_directives:
        return None

    normalized: list[dict[str, str]] = []
    for directive in context_directives:
        normalized.append(
            {
                "kind": "connector_context",
                "connector_id": "obsidian",
                "invocation": "turn_scoped",
                "query_text": directive.query_text.strip(),
            }
        )
    return normalized or None


def _context_directives_origin_segment(
    context_directives: list[dict[str, str]] | None,
) -> str:
    if not context_directives:
        return ""

    try:
        encoded = quote(
            json.dumps(context_directives, ensure_ascii=False, separators=(",", ":")),
            safe="",
        )
    except Exception:
        logger.debug(
            "[chat.complete] failed to encode context directives origin segment",
            exc_info=True,
        )
        return ""
    return f"|context_directives={encoded}"


def _context_request_plans_origin_segment(
    context_request_plans: list[dict[str, Any]] | None,
) -> str:
    if not context_request_plans:
        return ""

    try:
        encoded = quote(
            json.dumps(
                context_request_plans,
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            safe="",
        )
    except Exception:
        logger.debug(
            "[chat.complete] failed to encode context request plans origin segment",
            exc_info=True,
        )
        return ""
    return f"|context_request_plans={encoded}"


def _retrieval_override_from_slash_intent(
    slash_intent: Any | None,
) -> dict[str, str] | None:
    if slash_intent is None:
        return None

    retrieval_hint = getattr(slash_intent, "retrievalHint", None) or "none"
    if retrieval_hint not in _RETRIEVAL_OVERRIDE_REASON_BY_MODE:
        return None

    mode = retrieval_hint
    reason = _RETRIEVAL_OVERRIDE_REASON_BY_MODE[mode]
    return {"mode": mode, "reason": reason}


def _retrieval_override_origin_segment(
    retrieval_override: dict[str, str] | None,
) -> str:
    if retrieval_override is None:
        return ""

    try:
        encoded = quote(
            json.dumps(retrieval_override, ensure_ascii=False, separators=(",", ":")),
            safe="",
        )
    except Exception:
        logger.debug(
            "[chat.complete] failed to encode retrieval override origin segment",
            exc_info=True,
        )
        return ""
    return f"|retrieval_override={encoded}"


def _image_attachment_origin_segment(latest_turn: Any | None) -> str:
    if not isinstance(latest_turn, dict):
        return ""

    content = latest_turn.get("content")
    if not isinstance(content, str) or not content.strip():
        return ""

    try:
        attachments, _ = extract_attachments_and_text(content)
    except Exception:
        logger.debug(
            "[chat.complete] failed to decode image attachments for origin segment",
            exc_info=True,
        )
        return ""

    image_attachment_count = len(
        [
            attachment
            for attachment in attachments
            if isinstance(attachment, dict)
            and str(attachment.get("kind") or "").strip().lower() == "image"
        ]
    )
    if image_attachment_count <= 0:
        return ""

    return f"|image_attachment_count={image_attachment_count}"


def _request_id_from_request(request: Request | None) -> str | None:
    if request is None:
        return None
    state = getattr(request, "state", None)
    request_id = getattr(state, "request_id", None)
    if request_id is None:
        return None
    normalized, valid = normalize_request_id(request_id)
    return normalized if valid else None


# =========================
# Debug / Dev Tools State
# =========================

# In-memory store for RAG traces (thread_id -> trace_dict)
# This is ephemeral and per-process, which is fine for dev debugging.
_rag_traces: Dict[int, Dict[str, Any]] = {}

# Track latest task_id per thread for debug endpoint.
_thread_latest_task: Dict[int, str] = {}

# Import shared dependencies from core module (avoids circular imports)
try:
    from guardian.context.broker import ContextBroker
    from guardian.core.dependencies import (
        CHAT_PROVIDER,
        DEFAULT_MODEL,
        _groq_complete,
        _memory_store,
        _sensors,
        _vector_store,
        chatlog_db,
        event_bus,
    )
    from guardian.core.dependencies import require_account_session as require_api_key
    from guardian.core.dependencies import verify_account_session as verify_api_key
except ImportError as e:
    logger.error(
        "[chat] Failed to import core dependencies; refusing to start without auth: %s",
        e,
    )
    raise

# Optional AI backend
try:
    from guardian.core.ai_router import chat_with_ai as _chat_with_ai

    chat_with_ai = _chat_with_ai
except ModuleNotFoundError:
    chat_with_ai = None

# Optional Neo4j imports for graph sync
try:
    from neomodel import db as neo4j_db

    from guardian.graph.connection import connect_neo4j
    from guardian.graph.models import MessageNode, ThreadNode, UserNode

    NEO4J_SYNC_AVAILABLE = True
except Exception:
    neo4j_db = None
    NEO4J_SYNC_AVAILABLE = False

# LLM configuration validation
try:
    from guardian.core.config import LLMConfigError
    from guardian.core.config import settings as llm_settings
    from guardian.core.config import validate_llm_config
except Exception:  # pragma: no cover - defensive import guard
    llm_settings = None
    validate_llm_config = None
    LLMConfigError = Exception

# Optional prompt helpers for system / persona layering
try:  # pragma: no cover - prompts are optional in some deployments
    from guardian.cognition.system_prompt_builder import build_guardian_system_prompt
except Exception:
    build_guardian_system_prompt = None

try:
    from guardian.cognition.system_profiles.resolver import (
        list_available_system_profiles,
        resolve_thread_system_profile,
        switch_thread_profile,
    )
except Exception:
    list_available_system_profiles = None
    resolve_thread_system_profile = None


# Pydantic models for thread operations
class ThreadDTO(BaseModel):
    id: int
    user_id: str
    title: str
    summary: str = ""
    project_id: Optional[int] = None
    project_name: Optional[str] = None
    last_interaction_at: Optional[str] = None
    parent_id: Optional[int] = None
    archived_at: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    thread_config: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(from_attributes=True)


class ThreadUpdate(BaseModel):
    title: Optional[str] = None
    summary: Optional[str] = None
    project_id: Optional[int] = None
    archived: Optional[bool] = None


class ThreadBranchRequest(BaseModel):
    title: Optional[str] = None
    summary: Optional[str] = None
    project_id: Optional[int] = None


class ThreadConfigUpdate(BaseModel):
    providerId: StrictStr | None = None
    modelId: StrictStr | None = None
    inferenceMode: StrictStr | None = None
    retrievalSource: StrictStr | None = None
    personaId: StrictStr | None = None

    model_config = ConfigDict(extra="forbid")

    @field_validator(
        "providerId",
        "modelId",
        "inferenceMode",
        "retrievalSource",
        "personaId",
        mode="before",
    )
    @classmethod
    def _normalize_config_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("value cannot be blank")
            return cleaned
        return value


class LensSelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: StrictStr = Field(
        min_length=1, max_length=128, pattern=r"^\S(?:.*\S)?$"
    )
    attempt_id: uuid.UUID


class ThreadProfileSwitchRequest(BaseModel):
    profile_id: StrictStr
    canonical_lens_only: bool = False

    model_config = ConfigDict(extra="forbid")

    @field_validator("profile_id", mode="before")
    @classmethod
    def _normalize_profile_id(cls, value: Any) -> Any:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("profile_id cannot be blank")
            return cleaned
        return value


class ThreadCreateRequest(BaseModel):
    parent_thread_id: int = None
    session_id: str = None
    summary: str = ""
    user_id: str = "default"
    project_id: str = None


class ChatMessageCreateRequest(BaseModel):
    thread_id: Optional[int] = None
    draft_tab_id: Optional[str] = None
    role: str
    content: str | list[dict[str, Any]]  # plain text or structured multimodal content
    user_id: Optional[str] = "default"
    title: Optional[str] = None
    summary: Optional[str] = None
    project_id: Optional[int] = None
    contextSource: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

    @model_validator(mode="before")
    @classmethod
    def _reject_custody_field(cls, value: Any) -> Any:
        reject_native_origin_custody_claim(value)
        reject_imported_origin_claim(value)
        return value


class ThreadMoveRequest(BaseModel):
    toProjectId: StrictStr | int

    model_config = ConfigDict(extra="forbid")

    @field_validator("toProjectId", mode="before")
    @classmethod
    def _normalize_project_id(cls, value: Any) -> Any:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("value cannot be blank")
            return cleaned
        return value


class StructuredDocumentRequest(BaseModel, extra="forbid"):
    document_id: str = Field(
        strict=True, pattern=r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"
    )


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    model: Optional[str] = None
    max_context: Optional[int] = 50
    provider: Optional[str] = None
    reasoning_mode: Optional[str] = None
    thinking_effort: (
        Literal["default", "low", "medium", "high", "xhigh", "max"] | None
    ) = None
    structured_document: StructuredDocumentRequest | None = None
    expected_message_id: int | None = Field(default=None, strict=True, gt=0)
    system_override: Optional[str] = None
    preferred_name: Optional[str] = None
    profession: Optional[str] = None
    guardian_name: Optional[str] = None
    turn_id: Optional[str] = None
    source_mode: Optional[str] = None
    # Turn-scoped, untrusted browser selection evidence. Carried only for the
    # completion attempt that submits it: it is never persisted, embedded, or
    # written into thread/message metadata, so it cannot become memory,
    # retrieval material, or a durable browser record. Absent for normal web
    # clients, which are unaffected.
    browser_context: Optional[Dict[str, Any]] = None
    slash_intent: Optional["SlashIntentRequest"] = Field(
        default=None, alias="slashIntent"
    )
    context_directives: Optional[List["ContextDirectiveRequest"]] = Field(
        default=None,
        alias="contextDirectives",
        validation_alias=AliasChoices("context_directives", "contextDirectives"),
    )
    depth_mode: Optional[str] = "deep"  # "shallow", "normal", "deep", "diagnostic"


RetrievalOverrideMode = Literal[
    "none",
    "conversation",
    "project",
    "personal_knowledge",
]
RetrievalOverrideReason = Literal[
    "no_override",
    "slash_conversation_hint",
    "slash_project_hint",
    "slash_personal_knowledge_hint",
]

_RETRIEVAL_OVERRIDE_REASON_BY_MODE: dict[
    RetrievalOverrideMode, RetrievalOverrideReason
] = {
    "none": "no_override",
    "conversation": "slash_conversation_hint",
    "project": "slash_project_hint",
    "personal_knowledge": "slash_personal_knowledge_hint",
}


class SlashIntentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    commandId: StrictStr = Field(json_schema_extra={"enum": sorted(SLASH_INTENT_IDS)})
    rawToken: Optional[StrictStr] = None
    queryText: Optional[StrictStr] = None
    intentKind: SlashCommandIntentKind
    retrievalHint: Optional[SlashCommandRetrievalHint] = None
    rawInput: Optional[StrictStr] = None

    @field_validator("commandId")
    @classmethod
    def _validate_command_id(cls, value: str) -> str:
        if value not in SLASH_INTENT_IDS:
            raise ValueError("unknown chat slash-intent ID")
        return value

    @model_validator(mode="after")
    def _require_raw_input_or_token(self):
        if not (self.rawInput or self.rawToken):
            raise ValueError("slash intent requires rawInput or rawToken")
        return self


ContextDirectiveKind = Literal["connector_context"]
ContextDirectiveConnectorId = Literal["obsidian"]
ContextDirectiveInvocation = Literal["turn_scoped"]


class ContextDirectiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    kind: ContextDirectiveKind
    connector_id: ContextDirectiveConnectorId = Field(
        validation_alias=AliasChoices("connector_id", "connectorId")
    )
    invocation: ContextDirectiveInvocation
    query_text: StrictStr = Field(
        validation_alias=AliasChoices("query_text", "queryText")
    )

    @field_validator("query_text")
    @classmethod
    def _validate_query_text(cls, value: StrictStr) -> StrictStr:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("context directive query_text cannot be blank")
        return cleaned


ChatCompletionRequest.model_rebuild()


# Helper functions
def _embed_message(thread_id: int, role: str, content: str, message_id: int):
    """Best-effort enqueue of a chat message embedding task."""
    if not _vector_store:
        return
    try:
        run_with_redis_timeout(
            lambda: enqueue_chat_embed(
                {
                    "thread_id": thread_id,
                    "role": role,
                    "content": content,
                    "message_id": message_id,
                }
            )
        )
    except NameError:
        logger.exception(
            "[chat] enqueue_chat_embed is unavailable; cannot enqueue message_id=%s",
            message_id,
        )
        raise
    except Exception as e:
        logger.warning("[chat] Failed to enqueue embed message %s: %s", message_id, e)


# Very rough token estimate used for UX hints about prompt cost.
# We avoid hard dependencies on specific tokenizer libraries here.
def _estimate_tokens(text: Optional[str]) -> int:
    """
    Very rough token estimate used for UX hints about prompt cost.
    We avoid hard dependencies on specific tokenizer libraries here.
    """
    if not text:
        return 0
    # Heuristic: ~4 characters per token for English text
    try:
        length = len(text)
    except Exception:
        return 0
    return max(1, length // 4)


def _attach_message_audio_metadata(
    items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    assistant_message_ids = [
        _coerce_message_id(item.get("id"))
        for item in items
        if str(item.get("role") or "").strip().lower() == "assistant"
    ]
    normalized_ids = [message_id for message_id in assistant_message_ids if message_id]
    if not normalized_ids:
        return items

    try:
        audio_assets = list_message_audio_assets(
            message_ids=normalized_ids,
            preferred_source="assistant_message_autogenerate",
        )
    except Exception:
        logger.warning(
            "[chat.messages] failed to load message audio assets",
            exc_info=True,
        )
        audio_assets = {}

    for item in items:
        if str(item.get("role") or "").strip().lower() != "assistant":
            continue
        message_id = _coerce_message_id(item.get("id"))
        if message_id is None:
            continue
        asset = audio_assets.get(message_id)
        if not asset:
            item["audio_status"] = "unavailable"
            item["audio_url"] = None
            item["audio_provider"] = None
            item["audio_voice"] = None
            item["audio_mime_type"] = None
            item["audio_duration_ms"] = None
            continue

        duration_seconds = asset.get("duration_seconds")
        try:
            audio_duration_ms = (
                int(float(duration_seconds) * 1000)
                if duration_seconds is not None
                else None
            )
        except (TypeError, ValueError):
            audio_duration_ms = None
        delivery_variants = (
            asset.get("delivery_variants_json")
            if isinstance(asset.get("delivery_variants_json"), dict)
            else {}
        )
        error = asset.get("error")
        if not error and isinstance(delivery_variants, dict):
            candidate = delivery_variants.get("error")
            if isinstance(candidate, dict):
                error = candidate

        audio_status = (
            str(asset.get("status") or "unavailable").strip() or "unavailable"
        )
        audio_url = (
            str(asset.get("stream_url") or asset.get("src_url") or "").strip() or None
        )
        if audio_status == "ready" and not audio_url:
            logger.warning(
                "[chat.messages] assistant_audio_inconsistent thread_id=%s message_id=%s status=ready audio_url_present=false",
                item.get("thread_id"),
                message_id,
            )
            audio_status = "unavailable"

        item["audio_status"] = audio_status
        item["audio_url"] = audio_url
        item["audio_provider"] = asset.get("provider")
        item["audio_voice"] = asset.get("voice")
        item["audio_mime_type"] = asset.get("mime_type")
        item["audio_duration_ms"] = audio_duration_ms
        logger.debug(
            "[chat.messages] assistant_audio thread_id=%s message_id=%s status=%s audio_url_present=%s mime_type=%s",
            item.get("thread_id"),
            message_id,
            item["audio_status"],
            bool(item["audio_url"]),
            item["audio_mime_type"],
        )
        if item["audio_status"] == "failed" and error:
            if isinstance(error, dict):
                item["audio_error"] = str(
                    error.get("message") or error.get("code") or "Audio unavailable"
                )
            else:
                item["audio_error"] = str(error)
        elif "audio_error" in item:
            item.pop("audio_error", None)
    return items


def _emit_thread_update_event(
    *,
    thread_id: int,
    actor_user_id: str | None,
    project_id: int | None,
    idempotency_suffix: str,
    payload: dict[str, Any],
    parent_event_id: int | None = None,
) -> None:
    try:
        idempotency_key = f"thread.update:{thread_id}:{idempotency_suffix}"
        get_event_writer().emit_event(
            event_type="thread.update",
            actor_user_id=actor_user_id,
            project_id=project_id,
            thread_id=thread_id,
            entity_type="thread",
            entity_id=str(thread_id),
            payload=payload,
            parent_event_id=parent_event_id,
            idempotency_key=idempotency_key,
        )
    except Exception:
        logger.debug(
            "[thread.update] event graph emit failed thread_id=%s",
            thread_id,
            exc_info=True,
        )


# Helper functions
def _normalize_thread_title(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    text = str(raw).strip()
    return text or "New Chat"


def _normalize_thread_summary(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    return str(raw).strip()


def _derive_thread_title_from_content(content: str) -> str:
    first_line = (content or "").strip().split("\n", 1)[0].strip()
    if not first_line:
        return "New Chat"
    if len(first_line) > 80:
        return first_line[:80]
    return first_line


def _graph_ingest_query_debug_enabled() -> bool:
    if not getattr(llm_settings, "GUARDIAN_ENABLE_GRAPH_LOGGING", False):
        return False
    raw_flag = os.getenv("GUARDIAN_ENABLE_GRAPH_INGEST_QUERY_DEBUG", "")
    return str(raw_flag).strip().lower() in {"1", "true", "yes", "on"}


def _execute_neo4j_ingest_cypher(query: str, params: Dict[str, Any]) -> tuple[Any, Any]:
    if neo4j_db is None:
        return [], None
    if _graph_ingest_query_debug_enabled():
        logger.debug(
            "[chat.ingest.neo4j] cypher=%s param_keys=%s",
            query.strip(),
            sorted(params.keys()),
        )
    return neo4j_db.cypher_query(query, params)


def _sync_live_ingest_message_to_neo4j(
    *,
    message_id: str,
    thread_id: str,
    user_id: str,
    message_text: str,
    created_at: datetime,
) -> None:
    """
    Upsert the live-ingest graph nodes and relationships with a MERGE flow so
    the write path never emits disconnected same-scope MATCH patterns.
    """
    query = """
    MERGE (user:UserNode {user_id: $user_id})
    ON CREATE SET
        user.uuid = $user_uuid,
        user.name = $user_name,
        user.created_at = $user_created_at
    MERGE (thread:ThreadNode {thread_id: $thread_id})
    ON CREATE SET
        thread.uuid = $thread_uuid,
        thread.created_at = $thread_created_at
    MERGE (message:MessageNode {message_id: $message_id})
    ON CREATE SET
        message.uuid = $message_uuid,
        message.content = $message_content,
        message.created_at = $message_created_at
    WITH message, user, thread
    MERGE (message)-[:SENT_BY]->(user)
    MERGE (message)-[:PART_OF]->(thread)
    RETURN elementId(message) AS message_element_id
    """
    _execute_neo4j_ingest_cypher(
        query,
        {
            "user_id": user_id,
            "user_name": user_id,
            "user_uuid": uuid.uuid4().hex,
            "user_created_at": created_at,
            "thread_id": thread_id,
            "thread_uuid": uuid.uuid4().hex,
            "thread_created_at": created_at,
            "message_id": message_id,
            "message_uuid": uuid.uuid4().hex,
            "message_content": message_text,
            "message_created_at": created_at,
        },
    )


def _detect_structured_latest_turn(
    latest_turn: dict[str, Any] | None,
) -> list[dict[str, Any]] | None:
    """Extract structured multimodal content from the latest turn's extra_meta.

    Returns the original structured content array if present, or None.
    """
    if not isinstance(latest_turn, dict):
        logger.debug("structured_turn_detect: latest_turn is not dict")
        return None
    extra_meta = latest_turn.get("extra_meta")
    if not isinstance(extra_meta, dict):
        logger.debug(
            "structured_turn_detect: extra_meta missing type=%s",
            type(extra_meta).__name__,
        )
        return None
    original = extra_meta.get("original_content")
    if isinstance(original, list) and len(original) > 0:
        # Verify it looks like structured content (has text or image_url parts)
        for part in original:
            if isinstance(part, dict) and part.get("type") in (
                "text",
                "image_url",
            ):
                logger.info(
                    "structured_turn_detect: found structured content with %d parts",
                    len(original),
                )
                return original
    logger.debug(
        "structured_turn_detect: no structured content found, original type=%s",
        type(original).__name__,
    )
    return None


def _normalize_message_content_for_persistence(
    content: str | list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]] | None]:
    """Flatten structured content for DB storage, preserving the original.

    Returns (db_text, original_content_or_None).
    When content is a plain string, original_content is None.
    When content is a structured array, db_text is extracted from text parts.
    """
    if isinstance(content, str):
        return content, None
    if not isinstance(content, list):
        return str(content), None

    # Extract text parts for DB storage
    text_parts: list[str] = []
    for part in content:
        if not isinstance(part, dict):
            continue
        if part.get("type") == "text":
            text = str(part.get("text", "")).strip()
            if text:
                text_parts.append(text)
        elif part.get("type") == "image_url":
            text_parts.append("[Image attached]")
    db_text = " ".join(text_parts) if text_parts else "[Multimodal message]"
    return db_text, content


def _automatic_collection_consent_granted(owner: str) -> bool:
    """
    Report whether the account owns explicit consent for automatic collection.

    Automatic Personal Fact collection is gated on a durable, account-owned
    consent record (UMS contract §8.1/§8.2).  The check is fail-closed: a
    missing, invalid, stale, ambiguous or unreadable consent record denies
    collection.

    A consent read failure must never fail ordinary chat-message persistence,
    so every failure path here denies collection and returns False.  Only
    static, non-sensitive diagnostic tokens are logged.
    """
    try:
        record = iddb_settings_service.read_automatic_memory_suggestions_consent(owner)
    except Exception:
        logger.warning("personal_fact_candidate_collection_denied")
        return False
    if not record.get("effective"):
        logger.debug("personal_fact_candidate_collection_skipped")
        return False
    return True


def _reject_custody_field(metadata: Any) -> None:
    try:
        reject_native_origin_custody_claim(metadata)
        reject_imported_origin_claim(metadata)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _reject_conflicting_source_lineage(metadata: dict[str, Any] | None) -> None:
    """Refuse ordinary message metadata that asserts imported source lineage.

    The ordinary-chat message contract has no importer. A client that submits
    importer-origin fields or external source lineage alongside its own message
    is making a conflicting source claim, not supplying ordinary metadata. The
    request is refused so those contents are never laundered into a canonical
    record that would later read as positive imported evidence.

    This is a request-boundary guard on *metadata*. A user quoting external
    material in the *content* of a newly authored native message is not thereby
    importing an external conversation record, and is not refused here.
    """
    conflicting = find_conflicting_source_lineage(metadata)
    if not conflicting:
        return
    logger.warning(
        "[chat.messages] rejected conflicting source lineage metadata keys=%s",
        ",".join(conflicting),
    )
    raise HTTPException(
        status_code=400,
        detail={
            "ok": False,
            "error": "conflicting_source_lineage",
            "message": ("Message metadata may not assert imported source lineage"),
            "keys": conflicting,
        },
    )


def _create_native_user_message(
    *,
    thread_id: int,
    role: str,
    content: str,
    authenticated_account_id: str | None,
    extra_meta: dict[str, Any] | None = None,
) -> int:
    """Create the canonical message row at the trusted native-creation seam.

    An ordinary authenticated *user* message is a native interaction creation.
    The guarded writer stamps the reserved origin assertion in the same
    statement as the message row, so a failed insert cannot leave an apparently
    proven orphan and a replayed enrichment cannot mint a second assertion.

    The generic ``create_message`` helper is deliberately not treated as native
    creation: the external importer calls that helper too, so an imported
    record must never receive native provenance. The trusted seam is therefore
    a separate, backend-owned operation that every ordinary user-message entry
    path converges on.

    A store that does not implement the trusted seam cannot uphold the
    creation-bound guard, so its records stay **unproven** rather than blocked
    — the disposition ADR-016 requires for a writer that cannot uphold the
    guard. That degradation is logged loudly, because a store without the seam
    produces messages that will never be recall-eligible.

    Other roles posted through this route are not native interaction creation
    in this slice. They stay unqualified rather than inheriting a proof they
    never earned.
    """
    if role == "user":
        creator = getattr(chatlog_db, "create_native_user_message", None)
        if callable(creator):
            return creator(
                thread_id=thread_id,
                role=role,
                content=content,
                extra_meta=extra_meta or None,
                user_id=authenticated_account_id,
            )
        logger.error(
            "[chat.messages] store lacks the trusted native creation seam; "
            "the message is created without native-origin proof"
        )
    return chatlog_db.create_message(thread_id, role, content)


def _persist_message_to_thread(
    *,
    thread_id: int,
    role: str,
    content: str | list[dict[str, Any]],
    owner: str,
    authenticated_account_id: str | None = None,
    message_metadata: dict[str, Any] | None = None,
) -> Dict[str, Any]:
    # Refuse a conflicting source claim before anything is written, so a
    # rejected request leaves no message, no thread, and no metadata behind.
    _reject_conflicting_source_lineage(message_metadata)

    # Normalize content: flatten structured arrays for DB, preserve original for worker
    db_content, original_content = _normalize_message_content_for_persistence(content)
    merged_meta = dict(message_metadata or {})
    if original_content is not None:
        merged_meta["original_content"] = original_content
        merged_meta["has_structured_content"] = True

    lock_probe_owner = "api:chat.messages:user_probe"
    lock_probe_acquired = False
    try:
        lock_probe_acquired = run_with_redis_timeout(
            lambda: acquire_turn_lock(thread_id, lock_probe_owner)
        )
        if not lock_probe_acquired:
            raise HTTPException(
                status_code=429,
                detail={
                    "ok": False,
                    "error": "turn_in_flight",
                    "message": "Assistant is responding",
                },
            )
    except HTTPException:
        raise
    except TypeError:
        raise
    except Exception as exc:
        # If Redis is unavailable, continue without turn gating.
        logger.warning(
            "[chat.messages] turn lock probe unavailable thread_id=%s err=%s",
            thread_id,
            exc,
        )
    finally:
        if lock_probe_acquired:
            try:
                run_with_redis_timeout(
                    lambda: release_turn_lock(thread_id, lock_probe_owner)
                )
            except TypeError:
                raise
            except (RedisOperationTimeout, Exception):
                logger.debug(
                    "[chat.messages] turn lock probe release failed thread_id=%s",
                    thread_id,
                    exc_info=True,
                )

    try:
        chatlog_db.ensure_chat_thread(
            thread_id=thread_id,
            user_id=str(owner),
            title="New Chat",
            summary="",
            origin_system=DEFAULT_ORIGIN_SYSTEM,
        )
    except Exception as exc:
        logger.exception("Failed to ensure chat thread %s exists: %s", thread_id, exc)
        raise HTTPException(status_code=500, detail="Failed to persist chat message")

    try:
        # This is the trusted native creation boundary: an authenticated
        # ordinary-chat user message is created through the guarded canonical
        # insert, which writes the reserved origin assertion in the same
        # statement as the message row. The generic `create_message` helper is
        # deliberately not used here, because the external importer calls that
        # helper too and an imported record must never receive native
        # provenance.
        #
        # Client-supplied metadata is untrusted. Any reserved origin member in
        # it is discarded by the guarded writer, and the backend authors its own
        # assertion with a backend-generated timestamp.
        mid = _create_native_user_message(
            thread_id=thread_id,
            role=role,
            content=db_content,
            authenticated_account_id=authenticated_account_id,
            extra_meta=merged_meta or None,
        )
    except Exception as exc:
        logger.exception(
            "[chat] create_message failed thread_id=%s: %s", thread_id, exc
        )
        raise HTTPException(status_code=500, detail="Failed to persist chat message")

    chatlog_db.write_audit_log("create", "chat_message", str(mid), user_id=str(owner))
    _persist_message_extra_meta(
        thread_id=thread_id,
        message_id=mid,
        extra_meta=merged_meta if merged_meta else None,
    )

    # ── Fact candidate extraction (fire-and-forget, non-blocking) ──
    # Automatic collection is gated on the account's durable, explicit
    # consent record.  The extractor is not called at all unless consent is
    # effective; it is never called and then discarded.
    if (
        role == "user"
        and db_content
        and _automatic_collection_consent_granted(str(owner))
    ):
        try:
            refreshed_thread_for_facts = chatlog_db.get_chat_thread(thread_id)
        except Exception:
            refreshed_thread_for_facts = None
        _project_id_for_facts = (
            _coerce_project_id(
                refreshed_thread_for_facts.get("project_id")
                if isinstance(refreshed_thread_for_facts, dict)
                else None
            )
            if refreshed_thread_for_facts
            else None
        )
        _persona_id_for_facts = (
            str(refreshed_thread_for_facts.get("active_profile_id") or "").strip()
            if isinstance(refreshed_thread_for_facts, dict)
            else None
        ) or None

        _process_fact_candidates(
            chatlog_db=chatlog_db,
            user_id=str(owner),
            thread_id=thread_id,
            message_id=mid,
            persona_id=_persona_id_for_facts,
            project_id=_project_id_for_facts,
            text=db_content,
        )
        # Fire-and-forget: errors are logged inside the pipeline.
    # ── end fact candidate extraction ──

    try:
        refreshed_thread = chatlog_db.get_chat_thread(thread_id)
    except Exception:
        refreshed_thread = None

    event_bus.emit_event(
        "message.created",
        {
            "thread_id": thread_id,
            "message_id": mid,
            "role": role,
            "content": db_content,
        },
    )
    _emit_thread_update_event(
        thread_id=thread_id,
        actor_user_id=str(owner),
        project_id=_coerce_project_id(
            refreshed_thread.get("project_id")
            if isinstance(refreshed_thread, dict)
            else None
        ),
        idempotency_suffix=f"message:{mid}",
        payload={
            "thread_id": thread_id,
            "message_id": mid,
            "role": role,
        },
    )

    _embed_message(thread_id, role, db_content, mid)

    # Best-effort auto-title on first user message.
    try:
        thread = chatlog_db.get_chat_thread(thread_id)
        title_text = (thread.get("title") or "").strip() if thread else ""
        if role == "user" and not title_text:
            try:
                total = chatlog_db.count_messages(thread_id)
            except Exception:
                total = 1
            if total == 1:
                candidate = _derive_thread_title_from_content(db_content)
                if candidate:
                    try:
                        chatlog_db.update_thread(thread_id, title=candidate)
                    except Exception:
                        logger.debug(
                            "[threads] auto-title update failed for thread_id=%s",
                            thread_id,
                            exc_info=True,
                        )
    except Exception:
        # Auto-title must never break message insertion.
        logger.debug(
            "[threads] auto-title computation failed for thread_id=%s",
            thread_id,
            exc_info=True,
        )

    # --- Neo4j sync ---
    if NEO4J_SYNC_AVAILABLE and getattr(
        llm_settings, "GUARDIAN_ENABLE_GRAPH_LOGGING", False
    ):
        try:
            connect_neo4j()
            message_id = str(mid)
            thread_id_str = str(thread_id)
            user_id_str = str(owner)
            message_text = content
            created_at = datetime.now(timezone.utc)

            _sync_live_ingest_message_to_neo4j(
                message_id=message_id,
                thread_id=thread_id_str,
                user_id=user_id_str,
                message_text=message_text,
                created_at=created_at,
            )

        except Exception as e:
            logger.warning("[Neo4j Sync Error] %s", e, exc_info=True)

    refreshed = chatlog_db.get_chat_thread(thread_id)
    return {
        "message": {
            "id": mid,
            "thread_id": thread_id,
            "role": role,
            "content": content,
        },
        "thread": refreshed,
    }


def _get_thread_or_404(thread_id: int) -> Dict[str, Any]:
    thread = chatlog_db.get_chat_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    return thread


def _project_id_from_record(record: Any) -> int | None:
    if not isinstance(record, dict):
        return None
    return _coerce_project_id(record.get("project_id") if record is not None else None)


def _find_project_record(project_id: int) -> Dict[str, Any] | None:
    try:
        projects = chatlog_db.list_projects()
    except Exception:
        return None
    for project in projects or []:
        if not isinstance(project, dict):
            continue
        candidate = (
            project.get("id")
            if project.get("id") is not None
            else project.get("project_id")
        )
        if _coerce_project_id(candidate) == project_id:
            return project
    return None


def _apply_thread_update(thread_id: int, update: ThreadUpdate) -> Dict[str, Any]:
    """Apply updates to a thread and emit appropriate events."""
    payload = update.dict(exclude_unset=True)
    if not payload:
        raise HTTPException(status_code=400, detail="No valid fields to update")

    updated_field_keys = [
        key for key in ("title", "summary", "project_id") if key in payload
    ]
    existing = chatlog_db.get_chat_thread(thread_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Thread not found")

    title_value = (
        _normalize_thread_title(payload.get("title")) if "title" in payload else None
    )
    summary_value = (
        _normalize_thread_summary(payload.get("summary"))
        if "summary" in payload
        else None
    )
    project_present = "project_id" in payload
    project_value = (
        _coerce_project_id(payload.get("project_id")) if project_present else None
    )
    archived_present = "archived" in payload
    archived_requested = payload.get("archived") if archived_present else None

    changes: Dict[str, Any] = {}
    if "title" in payload and title_value is not None:
        current_title = (existing.get("title") or "").strip()
        if title_value != current_title:
            changes["title"] = title_value
    if "summary" in payload and summary_value is not None:
        current_summary = (existing.get("summary") or "").strip()
        if summary_value != current_summary:
            changes["summary"] = summary_value
    if project_present:
        current_project = existing.get("project_id")
        if project_value != current_project:
            changes["project_id"] = project_value

    has_field_updates = bool(changes)

    if not has_field_updates and not archived_present:
        # No semantic deltas requested; return the current state without emitting.
        return existing

    if has_field_updates:
        updated = chatlog_db.update_thread(
            thread_id,
            title=changes.get("title"),
            summary=changes.get("summary"),
            project_id=changes.get("project_id"),
            project_id_set=project_present,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Thread not found")

    refreshed = chatlog_db.get_chat_thread(thread_id)
    if not refreshed:
        raise HTTPException(status_code=404, detail="Thread not found")

    if has_field_updates:
        chatlog_db.write_audit_log(
            "update",
            "chat_thread",
            str(thread_id),
            user_id=refreshed.get("user_id", "default"),
        )
        event_bus.emit_event(
            "thread.updated",
            {
                "thread_id": refreshed.get("id"),
                "title": refreshed.get("title"),
                "summary": refreshed.get("summary"),
                "project_id": refreshed.get("project_id"),
                "archived_at": refreshed.get("archived_at"),
                "thread": refreshed,
                "changes": changes,
            },
        )
        logger.info(
            "[threads] updated thread_id=%s fields=%s",
            thread_id,
            list(changes.keys()) or updated_field_keys or list(payload.keys()),
        )
        _emit_thread_update_event(
            thread_id=thread_id,
            actor_user_id=refreshed.get("user_id"),
            project_id=refreshed.get("project_id"),
            idempotency_suffix=f"meta:{refreshed.get('updated_at') or datetime.now(timezone.utc).isoformat()}",
            payload={
                "thread_id": thread_id,
                "changed_fields": sorted(changes.keys()),
            },
        )

    if archived_requested is True:
        # Archive if not already archived
        if not refreshed.get("archived_at"):
            archived = chatlog_db.archive_thread(thread_id)
            if archived:
                refreshed = archived
                event_bus.emit_event("thread.archived", {"thread": archived})
                logger.info("[threads] archived thread_id=%s", thread_id)
                chatlog_db.write_audit_log(
                    "archive",
                    "chat_thread",
                    str(thread_id),
                    user_id=archived.get("user_id", "default"),
                )
                _emit_thread_update_event(
                    thread_id=thread_id,
                    actor_user_id=archived.get("user_id"),
                    project_id=archived.get("project_id"),
                    idempotency_suffix=f"archive:{archived.get('archived_at') or datetime.now(timezone.utc).isoformat()}",
                    payload={
                        "thread_id": thread_id,
                        "archived": True,
                    },
                )
        else:
            logger.debug("Thread %s already archived", thread_id)
    elif archived_requested is False:
        # Unarchive if currently archived
        if refreshed.get("archived_at"):
            unarchived = chatlog_db.unarchive_thread(thread_id)
            if unarchived:
                refreshed = unarchived
                event_bus.emit_event("thread.unarchived", {"thread": unarchived})
                logger.info("[threads] unarchived thread_id=%s", thread_id)
                chatlog_db.write_audit_log(
                    "unarchive",
                    "chat_thread",
                    str(thread_id),
                    user_id=unarchived.get("user_id", "default"),
                )
                _emit_thread_update_event(
                    thread_id=thread_id,
                    actor_user_id=unarchived.get("user_id"),
                    project_id=unarchived.get("project_id"),
                    idempotency_suffix=f"unarchive:{unarchived.get('updated_at') or datetime.now(timezone.utc).isoformat()}",
                    payload={
                        "thread_id": thread_id,
                        "archived": False,
                    },
                )
        else:
            logger.debug("Thread %s already unarchived", thread_id)

    return refreshed


# Legacy /chat routes; canonical base is /api/chat.
router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("/threads/{thread_id}/move")
def chat_move_thread(
    thread_id: int,
    body: ThreadMoveRequest = Body(...),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Explicitly move a thread to a new project."""
    thread = _get_thread_or_404(thread_id)
    current_owner = str(thread.get("user_id") or "").strip()
    user_id = _request_account_id(request_user_scope)
    if request_user_scope.multi_user_enabled and current_owner != user_id:
        raise HTTPException(status_code=403, detail="Not allowed to move this thread")

    target_project_id = _coerce_project_id(body.toProjectId)
    if target_project_id is None:
        raise HTTPException(status_code=400, detail="Invalid target project id")

    target_project = _find_project_record(target_project_id)
    if target_project is None:
        raise HTTPException(status_code=404, detail="Target project not found")

    from_project_id = _coerce_project_id(thread.get("project_id"))
    if from_project_id == target_project_id:
        move_entry = chatlog_db.record_thread_move(
            thread_id,
            from_project_id=from_project_id,
            to_project_id=target_project_id,
            user_id=user_id,
        )
        return {"ok": True, "thread": thread, "move": move_entry}

    updated = chatlog_db.update_thread(
        thread_id,
        project_id=target_project_id,
        project_id_set=True,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Thread not found")

    refreshed = _get_thread_or_404(thread_id)
    move_entry = chatlog_db.record_thread_move(
        thread_id,
        from_project_id=from_project_id,
        to_project_id=target_project_id,
        user_id=user_id,
    )
    try:
        event_bus.emit_event(
            "thread.moved",
            {
                "thread_id": thread_id,
                "thread": refreshed,
                "project_id": refreshed.get("project_id"),
                "from_project_id": from_project_id,
                "to_project_id": target_project_id,
                "move": move_entry,
            },
        )
        event_bus.emit_event(
            "thread.updated",
            {
                "thread_id": thread_id,
                "thread": refreshed,
                "project_id": refreshed.get("project_id"),
                "from_project_id": from_project_id,
                "to_project_id": target_project_id,
                "move": move_entry,
            },
        )
    except Exception:
        logger.debug(
            "[threads] move event publish failed thread_id=%s",
            thread_id,
            exc_info=True,
        )
    return {"ok": True, "thread": refreshed, "move": move_entry}


DOC_SCOPE_K_PROJECT = 4
DOC_SCOPE_K_THREAD = 4
DOC_EXCERPT_CHARS = 320
DOC_OVERRIDE_MAX_CHARS = 2600
DEFAULT_PROJECT_NAME = "General"
DEFAULT_PROJECT_DESCRIPTION = "Default project for content without a specified project"


def _ensure_default_project_id() -> Optional[int]:
    """
    Resolve a safe default project id for unscoped threads.

    Falls back to None if the default project cannot be ensured so thread
    creation can still proceed without violating foreign keys.
    """
    if not chatlog_db:
        return None
    ensure_default_project = getattr(chatlog_db, "ensure_default_project", None)
    if not callable(ensure_default_project):
        # Some DB backends (e.g., PostgresChatLogDB) may not implement this shim.
        return None
    try:
        pid = ensure_default_project()
        return int(pid) if pid is not None else None
    except Exception as exc:  # pragma: no cover - defensive guard
        logger.warning("[chat] failed to ensure default project: %s", exc)
        return None


def _coerce_project_id(raw: Any) -> Optional[int]:
    """Normalize incoming project_id to an int or a safe default."""
    if raw is None:
        return _ensure_default_project_id()
    try:
        value = int(raw)
        return value if value > 0 else _ensure_default_project_id()
    except (TypeError, ValueError):
        return _ensure_default_project_id()


def _thread_config_payload_value(payload: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        raw = payload.get(key)
        if raw is None:
            continue
        text = str(raw).strip()
        if text:
            return text
    return None


def _thread_config_inference_mode(provider: str, model: str) -> str:
    try:
        from guardian.core.ai_router import resolve_local_reasoning_directive
    except Exception:
        resolve_local_reasoning_directive = None

    if provider != "local" or resolve_local_reasoning_directive is None:
        return "fast"
    if not llm_settings:
        return "fast"

    directive = resolve_local_reasoning_directive(model, settings=llm_settings)
    if directive.mode == "think":
        return "think"
    return "fast"


def _build_thread_config_snapshot(
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from guardian.core.provider_registry import (
        default_model_for_provider,
        normalize_model_id,
        normalize_provider,
    )

    payload = payload or {}
    raw_provider = _thread_config_payload_value(
        payload,
        "providerId",
        "provider_id",
        "provider",
    )
    default_provider = (
        getattr(llm_settings, "LLM_PROVIDER", None) if llm_settings else CHAT_PROVIDER
    )
    provider = normalize_provider(raw_provider or default_provider)

    raw_model = _thread_config_payload_value(
        payload,
        "modelId",
        "model_id",
        "model",
    )
    model = normalize_model_id(raw_model) if raw_model is not None else ""
    if not model:
        if llm_settings is not None:
            try:
                model = default_model_for_provider(provider, llm_settings)
            except Exception:
                model = ""
        if not model:
            model = normalize_model_id(DEFAULT_MODEL)

    raw_inference_mode = _thread_config_payload_value(
        payload,
        "inferenceMode",
        "inference_mode",
        "reasoningMode",
        "reasoning_mode",
    )
    inference_mode = (
        raw_inference_mode.strip().lower()
        if raw_inference_mode is not None
        else _thread_config_inference_mode(provider, model)
    )

    raw_retrieval_source = _thread_config_payload_value(
        payload,
        "retrievalSource",
        "retrieval_source",
        "sourceMode",
        "source_mode",
    )
    retrieval_source = (
        raw_retrieval_source.strip().lower() if raw_retrieval_source else "project"
    )

    raw_persona_id = (
        payload["personaId"] if "personaId" in payload else payload.get("persona_id")
    )
    persona_id = None
    if raw_persona_id is not None:
        persona_text = str(raw_persona_id).strip()
        persona_id = persona_text or None

    return {
        "providerId": provider,
        "modelId": model,
        "inferenceMode": inference_mode,
        "retrievalSource": retrieval_source,
        "personaId": persona_id,
    }


def _thread_config_payload_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except Exception:
            return {}
        if isinstance(parsed, dict):
            return dict(parsed)
    return {}


def _extract_thread_config(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    value = raw.get("thread_config")
    if value is None:
        value = raw.get("threadConfig")
    if isinstance(value, dict):
        return dict(value)
    parsed = _thread_config_payload_dict(value)
    return parsed or None


def _merge_thread_config_update(
    existing_config: Any, patch: ThreadConfigUpdate
) -> dict[str, Any]:
    base_config = _build_thread_config_snapshot(
        _thread_config_payload_dict(existing_config)
    )
    patch_values = patch.model_dump(exclude_unset=True)
    if not patch_values:
        raise HTTPException(status_code=400, detail="No valid fields to update")

    for key in (
        "providerId",
        "modelId",
        "inferenceMode",
        "retrievalSource",
    ):
        if key in patch_values and patch_values[key] is None:
            raise HTTPException(
                status_code=400,
                detail=f"{key} cannot be null",
            )

    merged_payload = dict(base_config)
    merged_payload.update(patch_values)
    return _build_thread_config_snapshot(merged_payload)


def _persist_thread_config_snapshot(
    thread_id: int, thread_config: dict[str, Any]
) -> None:
    from guardian.core.pgdb import PgDB
    from guardian.db.models import ChatThread

    if not isinstance(chatlog_db, PgDB):
        return

    with chatlog_db._sa_session() as session:
        thread = session.get(ChatThread, thread_id)
        if thread is None:
            raise RuntimeError(
                f"chat thread {thread_id} not found while persisting thread_config"
            )
        thread.thread_config = thread_config


def _coerce_positive_int(raw: Any) -> Optional[int]:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _normalize_turn_id(raw: Any) -> str:
    """Return a normalized UUID turn_id; generate one when missing/invalid."""
    if isinstance(raw, str):
        candidate = raw.strip()
        if candidate:
            try:
                return str(uuid.UUID(candidate))
            except ValueError:
                logger.debug(
                    "[chat.complete] invalid turn_id=%s; generating server-side UUID",
                    candidate,
                )
    return str(uuid.uuid4())


def _normalize_task_identity(raw: Any) -> str | None:
    """Return a canonical UUID task identity or None when invalid."""
    candidate = str(raw or "").strip()
    if not candidate:
        return None
    try:
        return str(uuid.UUID(candidate))
    except ValueError:
        return None


def _coerce_message_meta(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except Exception:
            return {}
        return dict(parsed) if isinstance(parsed, dict) else {}
    return {}


def _persist_message_extra_meta(
    *, thread_id: int, message_id: int, extra_meta: dict[str, Any] | None
) -> None:
    if not isinstance(extra_meta, dict) or not extra_meta:
        return
    connect = getattr(chatlog_db, "_connect", None)
    if not callable(connect):
        return

    try:
        with connect() as conn:
            with conn.cursor() as cur:
                # The reserved message-origin member is subtracted from the
                # incoming payload: this enrichment path must not establish,
                # replace, or remove that member, and it must not remove the
                # stored one either.
                cur.execute(
                    MERGE_MESSAGE_METADATA_SQL,
                    (json.dumps(extra_meta), thread_id, message_id),
                )
    except Exception:
        logger.debug(
            "[chat.messages] failed to persist extra_meta thread_id=%s message_id=%s",
            thread_id,
            message_id,
            exc_info=True,
        )


def _coerce_message_id(raw: Any) -> int | None:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _coerce_execution_payload(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None

    normalized: dict[str, Any] = {}
    for key in (
        "attempted_provider",
        "attempted_model",
        "final_provider",
        "final_model",
    ):
        value = raw.get(key)
        if not isinstance(value, str):
            return None
        trimmed = value.strip()
        if not trimmed:
            return None
        normalized[key] = trimmed

    fallback_triggered = raw.get("fallback_triggered")
    if isinstance(fallback_triggered, bool):
        normalized["fallback_triggered"] = fallback_triggered
    elif isinstance(fallback_triggered, (int, float)):
        normalized["fallback_triggered"] = bool(fallback_triggered)
    elif isinstance(fallback_triggered, str):
        normalized["fallback_triggered"] = fallback_triggered.strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
    else:
        return None

    return normalized


def _source_mode_from_message_metadata(message: dict[str, Any] | None) -> str | None:
    if not isinstance(message, dict):
        return None
    metadata = _coerce_message_meta(
        message.get("metadata")
        if message.get("metadata")
        else message.get("extra_meta")
    )
    if not metadata:
        return None
    for key in (
        "contextSource",
        "retrievalSource",
        "source_mode",
        "sourceMode",
    ):
        value = normalize_source_mode(metadata.get(key))
        if value:
            return value
    return None


def _fetch_message_extra_meta(
    *, thread_id: int, message_ids: list[int]
) -> dict[int, dict[str, Any]]:
    if not message_ids:
        return {}
    connect = getattr(chatlog_db, "_connect", None)
    if not callable(connect):
        return {}

    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, extra_meta - 'imported_message_origin'
                                          - 'imported_origin_custody' AS extra_meta
                    FROM chat_messages
                    WHERE thread_id = %s
                      AND id = ANY(%s::int[])
                    """,
                    (thread_id, message_ids),
                )
                rows = cur.fetchall() or []
    except Exception:
        logger.debug(
            "[chat.messages] failed to backfill extra_meta thread_id=%s",
            thread_id,
            exc_info=True,
        )
        return {}

    backfill: dict[int, dict[str, Any]] = {}
    for row in rows:
        raw_id: Any = None
        raw_meta: Any = None
        if isinstance(row, dict):
            raw_id = row.get("id")
            raw_meta = row.get("extra_meta")
        elif hasattr(row, "keys"):
            row_map = dict(row)  # psycopg row mapping
            raw_id = row_map.get("id")
            raw_meta = row_map.get("extra_meta")
        elif isinstance(row, (list, tuple)) and len(row) >= 2:
            raw_id = row[0]
            raw_meta = row[1]

        message_id = _coerce_message_id(raw_id)
        if message_id is None:
            continue
        meta = _coerce_message_meta(raw_meta)
        if meta:
            backfill[message_id] = meta
    return backfill


def _fetch_thread_metadata(thread_id: int) -> dict[str, Any]:
    getter = getattr(chatlog_db, "get_chat_thread", None)
    if callable(getter):
        try:
            thread = getter(thread_id)
        except Exception:
            thread = None
        if isinstance(thread, dict):
            metadata = _coerce_message_meta(thread.get("metadata"))
            if metadata:
                return metadata

    connect = getattr(chatlog_db, "_connect", None)
    if not callable(connect):
        return {}

    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT metadata
                    FROM chat_threads
                    WHERE id = %s
                    """,
                    (thread_id,),
                )
                row = cur.fetchone()
    except Exception:
        logger.debug(
            "[chat.trace] failed to read thread metadata thread_id=%s",
            thread_id,
            exc_info=True,
        )
        return {}

    if row is None:
        return {}
    if isinstance(row, dict):
        return _coerce_message_meta(row.get("metadata"))
    if hasattr(row, "keys"):
        return _coerce_message_meta(dict(row).get("metadata"))
    if isinstance(row, (list, tuple)) and row:
        return _coerce_message_meta(row[0])
    return {}


def _thread_trace_entry(
    metadata: dict[str, Any],
    *,
    key: str,
    thread_id: int,
    task_id: str | None = None,
) -> dict[str, Any] | None:
    entry = metadata.get(key)
    if not isinstance(entry, dict):
        return None

    entry_task_id = str(entry.get("task_id") or "").strip()
    if task_id is not None and entry_task_id != task_id:
        return None

    entry_thread_id = _coerce_positive_int(entry.get("thread_id"))
    if entry_thread_id is not None and entry_thread_id != thread_id:
        return None

    trace = entry.get("trace")
    if not isinstance(trace, dict):
        return None
    return dict(trace)


def _thread_latest_task_id(
    thread_id: int,
    metadata: dict[str, Any],
) -> str | None:
    task_id = _thread_latest_task.get(thread_id)
    if task_id:
        return task_id
    fallback = _normalize_task_identity(
        metadata.get(DEBUG_LATEST_COMPLETION_TASK_ID_METADATA_KEY)
    )
    if fallback:
        _thread_latest_task[thread_id] = fallback
    return fallback


def _persist_thread_latest_task_id(thread_id: int, task_id: str) -> None:
    normalized = _normalize_task_identity(task_id)
    if normalized is None:
        return
    _merge_thread_metadata_patch(
        thread_id,
        {DEBUG_LATEST_COMPLETION_TASK_ID_METADATA_KEY: normalized},
    )


def _persist_thread_latest_rag_trace(
    thread_id: int,
    task_id: str,
    trace: dict[str, Any],
) -> None:
    normalized = _normalize_task_identity(task_id)
    if normalized is None or not isinstance(trace, dict):
        return
    _merge_thread_metadata_patch(
        thread_id,
        {
            DEBUG_LATEST_COMPLETION_TASK_ID_METADATA_KEY: normalized,
            DEBUG_LATEST_RAG_TRACE_METADATA_KEY: {
                "task_id": normalized,
                "thread_id": thread_id,
                "trace": dict(trace),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        },
    )


def _build_scoped_doc_override(
    docs_bundle: Dict[str, Any] | None,
    *,
    max_chars: int = DOC_OVERRIDE_MAX_CHARS,
) -> Optional[str]:
    if not isinstance(docs_bundle, dict):
        return None

    sections: list[str] = []
    total_chars = 0
    scope_map = (
        ("project", "PROJECT DOCUMENTS"),
        ("thread", "THREAD DOCUMENTS"),
    )

    for scope_key, scope_title in scope_map:
        scoped_docs = docs_bundle.get(scope_key) or []
        if not isinstance(scoped_docs, list) or not scoped_docs:
            continue

        lines = [f"=== {scope_title} ==="]
        for doc in scoped_docs:
            if not isinstance(doc, dict):
                continue
            provenance = doc.get("provenance")
            if not isinstance(provenance, dict):
                provenance = {}

            entry = (
                "[doc]\n"
                f"id: {doc.get('id') or ''}\n"
                f"title: {doc.get('title') or 'untitled'}\n"
                f"scope: {doc.get('scope') or scope_key}\n"
                f"source: {doc.get('source') or 'unknown'}\n"
                f"document_type: {doc.get('document_type') or 'unknown'}\n"
                f"relation: {provenance.get('relation') or 'unspecified'}\n"
                f"thread_id: {doc.get('thread_id') or ''}\n"
                f"project_id: {doc.get('project_id') or ''}\n"
                f"excerpt: {doc.get('excerpt') or ''}"
            )
            projected_size = total_chars + len(entry)
            if projected_size > max_chars:
                break
            lines.append(entry)
            total_chars = projected_size

        if len(lines) > 1:
            sections.append("\n".join(lines))
        if total_chars >= max_chars:
            break

    if not sections:
        return None

    return "Document library excerpts (bounded, with provenance):\n\n" + "\n\n".join(
        sections
    )


async def _build_doc_context_override(
    *,
    thread_id: int,
    depth_mode: str,
    project_id: Optional[int],
    user_id: str,
) -> Optional[str]:
    if depth_mode == "shallow":
        return None

    try:
        broker = ContextBroker(
            chatlog_db,
            _vector_store,
            _memory_store,
            _sensors,
        )
        docs_bundle = await broker.get_scoped_documents(
            thread_id=thread_id,
            project_id=project_id,
            user_id=user_id,
            k_project_docs=DOC_SCOPE_K_PROJECT,
            k_thread_docs=DOC_SCOPE_K_THREAD,
            doc_excerpt_chars=DOC_EXCERPT_CHARS,
        )
        return _build_scoped_doc_override(docs_bundle)
    except Exception as exc:
        logger.warning(
            "[chat.complete] failed to build doc override thread_id=%s project_id=%s err=%s",
            thread_id,
            project_id,
            exc,
        )
        return None


def map_internal_depth_mode(
    requested_depth_raw: str, effective_depth_mode: DepthMode
) -> str:
    """
    Map API contract depth to runtime/broker depth_mode.

    Contract-only task: internal RAG/broker depth behavior must remain unchanged.
    """
    if requested_depth_raw == "deep":
        return "deep" if effective_depth_mode == "deep" else "normal"
    return requested_depth_raw


def normalize_source_mode(raw: Any) -> str:
    value = str(raw or "").strip().lower()
    if value in {"obsidian", "obsidian_only"}:
        return "obsidian_only"
    if value == "personal_knowledge":
        return "personal_knowledge"
    if value == "workspace":
        return "workspace"
    return "project"


# =========================
# Chat Threads API
# =========================


@router.post("/threads")
def chat_create_thread(
    body: dict = Body(...),
    request: Request = None,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Create a chat thread and return identifier metadata."""
    payload = body or {}
    raw_title = payload.get("title")
    title = (
        str(raw_title).strip() if raw_title is not None else "New Chat"
    ) or "New Chat"
    raw_user = payload.get("user_id")
    user_id = _resolve_thread_owner_hint(
        raw_user,
        request_user_scope,
    )
    raw_summary = payload.get("summary")
    summary = str(raw_summary).strip() if raw_summary is not None else ""
    project_id = payload.get("project_id")
    normalized_project = _coerce_project_id(project_id)
    metadata = (
        payload.get("metadata") if isinstance(payload.get("metadata"), dict) else None
    )

    try:
        # Idempotency guard: check for recent empty thread from same user
        recent_thread = chatlog_db.get_recent_thread(user_id)
        if recent_thread:
            # If recent thread exists and has no messages, reuse it.
            recent_id = recent_thread.get("id")
            if recent_id and chatlog_db.count_messages(recent_id) == 0:
                logger.info(
                    "Reusing recent empty thread %s for user %s",
                    recent_id,
                    user_id,
                )
                return {
                    "ok": True,
                    "id": recent_id,
                    "thread": recent_thread,
                }

        thread_config = _build_thread_config_snapshot(payload)
        record = chatlog_db.create_chat_thread(
            user_id=user_id,
            title=title,
            summary=summary,
            project_id=normalized_project,
            metadata=metadata,
            origin_system=DEFAULT_ORIGIN_SYSTEM,
        )
        _persist_thread_config_snapshot(int(record["id"]), thread_config)
        if isinstance(record, dict):
            record["thread_config"] = thread_config
        chatlog_db.write_audit_log(
            "create", "chat_thread", str(record["id"]), user_id=user_id
        )

        # Best-effort: notify active clients of new thread.
        try:
            event_bus.emit_event(
                ChatEventType.THREAD_CREATED.value,
                {
                    "thread_id": int(record["id"]),
                    "title": title,
                    "user_id": user_id,
                    "project_id": normalized_project,
                },
            )
        except Exception:
            logger.exception(
                "Failed to emit thread.created event for thread %s",
                record.get("id"),
            )

        return {"ok": True, "id": record["id"], "thread": record}
    except Exception as exc:
        logger.exception("Failed to create chat thread: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to create chat thread")


@router.get("/threads")
def chat_list_threads(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user_id: Optional[str] = Query(default=None),
    project_id: Optional[int] = Query(default=None),
    origin_system: Optional[str] = Query(
        default=None,
        description=(
            "Filter threads by canonical conversation origin "
            "(``codexify``, ``openai``, ``anthropic``). Unsupported values "
            "fail closed rather than silently widening the query."
        ),
    ),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Return the list of persisted chat threads.

    When ``origin_system`` is supplied, the result is restricted to threads
    whose canonical origin matches the requested registry value. The filter
    is exact-match and operates on the dedicated ``chat_threads.origin_system``
    column; it does not inspect project names, legacy ``import_source``
    metadata, or message content.
    """
    scoped_user_id = _scope_query_user_id(user_id, request_user_scope)
    canonical_origin: str | None = None
    if origin_system is not None:
        try:
            canonical_origin = resolve_canonical_origin(origin_system)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        threads = chatlog_db.list_chat_threads(
            limit=limit,
            offset=offset,
            user_id=scoped_user_id,
            project_id=project_id,
            origin_system=canonical_origin,
        )
        if not isinstance(threads, list) or len(threads) > limit:
            raise ValueError("Invalid thread page")
        for thread in threads:
            if not isinstance(thread, dict) or thread.get("id") is None:
                raise ValueError("Invalid thread row")
            if scoped_user_id is not None and thread.get("user_id") != scoped_user_id:
                raise ValueError("Thread outside requested scope")
        # A full page permits continuation. Only a successful shorter page
        # establishes exhaustion for these filters at the time of this read.
        return {
            "ok": True,
            "threads": threads,
            "limit": limit,
            "offset": offset,
            "next_offset": offset + len(threads),
            "has_more": len(threads) >= limit,
        }
    except Exception:
        logger.warning("Chat thread listing unavailable")
        raise HTTPException(status_code=503, detail="Threads unavailable") from None


@router.get("/threads/{thread_id}")
def chat_get_thread(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Return the authoritative thread snapshot."""
    thread = chatlog_db.get_chat_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread,
    )
    return {"ok": True, "thread": thread}


@router.get("/threads/{thread_id}/tasks")
def chat_list_tasks(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """Return task lifecycle receipts for a thread.

    Durable attempt rows establish task identity. Redis task events remain
    observation evidence; a persisted assistant link establishes completion
    when terminal events are no longer available.
    """
    try:
        with postgres_operation_scope(2):
            thread = chatlog_db.get_chat_thread(thread_id)
            if not thread:
                raise HTTPException(status_code=404, detail="Thread not found")
            _require_thread_account_scope(
                thread_id,
                request_user_scope,
                thread=thread,
            )
            attempts = list_chat_completion_attempts_for_thread(
                chatlog_db, thread_id, limit=limit + 1, offset=offset
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail="Chat receipts could not be confirmed."
        ) from exc
    page = reconcile_chat_attempt_receipts(chatlog_db, attempts[:limit])
    receipts: list[dict[str, Any]] = []
    with redis_operation_scope():
        for attempt in page:
            task_id = attempt["backend_task_id"]
            if attempt.get("completed_message_id") is not None:
                state = {
                    "state": "terminal",
                    "event_type": "task.completed",
                    "reason": "durable_completion_recorded",
                }
            elif attempt.get("terminal_event_type") in {
                "task.failed",
                "task.cancelled",
            }:
                state = {
                    "state": "terminal",
                    "event_type": attempt["terminal_event_type"],
                    "reason": "durable_terminal_outcome_recorded",
                }
            else:
                state = task_events.describe_terminal_state_in_scope(task_id)
            receipts.append(
                {
                    "task_id": task_id,
                    **{
                        key: value
                        for key, value in attempt.items()
                        if key
                        not in {
                            "backend_task_id",
                            "terminal_event_type",
                            "turn_lock_token",
                        }
                    },
                    "state": state.get("state"),
                    "event_type": state.get("event_type"),
                    "reason": state.get("reason"),
                    **(
                        {"failure_code": attempt["terminal_outcome"]["failure_code"]}
                        if attempt.get("terminal_outcome")
                        else {}
                    ),
                }
            )

    return {
        "ok": True,
        "thread_id": thread_id,
        "tasks": receipts,
        "count": len(receipts),
        "limit": limit,
        "offset": offset,
        "next_offset": offset + len(receipts),
        "has_more": len(attempts) > limit,
    }


# =========================
# Chat Messages API
# =========================


@router.post("/{thread_id}/messages")
def chat_post_message(
    thread_id: int,
    body: Dict[str, Any] = Body(...),
    request: Request = None,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Post a new message to a chat thread."""
    _reject_custody_field(body)
    role = body.get("role")
    raw_content = body.get("content", "")
    content = raw_content.strip() if isinstance(raw_content, str) else raw_content
    if not role or not (
        isinstance(content, str)
        and content.strip()
        or isinstance(content, list)
        and len(content) > 0
    ):
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": "role and content required"},
        )
    _require_existing_thread_account_scope(thread_id, request_user_scope)
    owner = _resolve_thread_owner_hint(
        body.get("user_id"),
        request_user_scope,
    )
    try:
        message_metadata = _coerce_message_meta(body.get("metadata"))
        _reject_custody_field(message_metadata)
        context_source = normalize_source_mode(body.get("contextSource"))
        if context_source:
            message_metadata["contextSource"] = context_source
        result = _persist_message_to_thread(
            thread_id=thread_id,
            role=role,
            content=content,
            owner=str(owner),
            message_metadata=message_metadata or None,
            **_native_message_writer_scope(request_user_scope, api_key, request),
        )
    except HTTPException as exc:
        if exc.status_code == 429 and isinstance(exc.detail, dict):
            return JSONResponse(status_code=429, content=exc.detail)
        raise
    return {
        "ok": True,
        "message": result["message"],
        "thread": result["thread"],
    }


@router.post("/messages")
def chat_post_message_create_on_send(
    body: ChatMessageCreateRequest = Body(...),
    request: Request = None,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """
    Post a message to an existing thread or create a thread on first send.

    This is the draft-friendly endpoint:
    - when `thread_id` is provided, it appends to that thread
    - when `thread_id` is null, it creates a thread and persists the first message
    """
    role = (body.role or "").strip()
    raw_body_content = body.content or ""
    content = (
        raw_body_content.strip()
        if isinstance(raw_body_content, str)
        else raw_body_content
    )
    if not role or not (
        (isinstance(content, str) and content.strip())
        or (isinstance(content, list) and len(content) > 0)
    ):
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": "role and content required"},
        )
    owner = _resolve_thread_owner_hint(
        body.user_id,
        request_user_scope,
    )
    requested_thread_id = _coerce_positive_int(body.thread_id)
    created_thread = False
    created_thread_id: Optional[int] = None
    thread_record: Optional[Dict[str, Any]] = None

    # The same client metadata feeds both the new thread and its first message
    # here, so the conflicting-lineage refusal runs at the request boundary: a
    # native thread must never be created carrying imported-source claims.
    _reject_conflicting_source_lineage(body.metadata)
    _reject_custody_field(body.metadata)

    if requested_thread_id is None:
        requested_title = (
            _normalize_thread_title(body.title) if body.title is not None else None
        )
        title = requested_title or _derive_thread_title_from_content(content)
        summary = (
            _normalize_thread_summary(body.summary) if body.summary is not None else ""
        ) or ""
        metadata: Dict[str, Any] = {}
        if isinstance(body.metadata, dict):
            metadata.update(body.metadata)
        if body.draft_tab_id:
            metadata["draft_tab_id"] = str(body.draft_tab_id)
        normalized_project = _coerce_project_id(body.project_id)
        try:
            thread_record = chatlog_db.create_chat_thread(
                user_id=owner,
                title=title,
                summary=summary,
                project_id=normalized_project,
                metadata=metadata or None,
                origin_system=DEFAULT_ORIGIN_SYSTEM,
            )
            created_thread_id = int(thread_record["id"])
            requested_thread_id = created_thread_id
            created_thread = True
            chatlog_db.write_audit_log(
                "create",
                "chat_thread",
                str(created_thread_id),
                user_id=owner,
            )
        except Exception as exc:
            logger.exception("Failed to create thread during create-on-send: %s", exc)
            raise HTTPException(status_code=500, detail="Failed to create chat thread")
    else:
        _require_existing_thread_account_scope(
            requested_thread_id,
            request_user_scope,
        )

    assert requested_thread_id is not None
    message_metadata = dict(body.metadata) if isinstance(body.metadata, dict) else {}
    context_source = normalize_source_mode(body.contextSource)
    if context_source:
        message_metadata["contextSource"] = context_source
    try:
        result = _persist_message_to_thread(
            thread_id=requested_thread_id,
            role=role,
            content=content,
            owner=owner,
            message_metadata=message_metadata or None,
            **_native_message_writer_scope(request_user_scope, api_key, request),
        )
    except HTTPException as exc:
        if exc.status_code == 429 and isinstance(exc.detail, dict):
            return JSONResponse(status_code=429, content=exc.detail)
        if created_thread and created_thread_id is not None:
            try:
                chatlog_db.delete_thread(created_thread_id, force=True)
            except Exception:
                logger.warning(
                    "[chat.messages] failed to rollback created thread_id=%s after HTTP failure",
                    created_thread_id,
                    exc_info=True,
                )
        raise
    except Exception:
        if created_thread and created_thread_id is not None:
            try:
                chatlog_db.delete_thread(created_thread_id, force=True)
            except Exception:
                logger.warning(
                    "[chat.messages] failed to rollback created thread_id=%s after message failure",
                    created_thread_id,
                    exc_info=True,
                )
        raise

    if thread_record is None:
        thread_record = result.get("thread") or chatlog_db.get_chat_thread(
            requested_thread_id
        )
    return {
        "ok": True,
        "created_thread": created_thread,
        "thread_id": requested_thread_id,
        "thread": thread_record,
        "message": result["message"],
        "draft_tab_id": body.draft_tab_id,
    }


@router.get("/{thread_id}/messages")
def chat_list_messages(
    thread_id: int,
    limit: int = 50,
    offset: int = 0,
    before_message_id: Optional[int] = None,
    include_fact_evidence: bool = False,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """List messages for a chat thread.

    Supports both offset-based and cursor-based pagination:

    - ``offset=0`` returns the *latest* page (last ``limit`` messages).
    - ``before_message_id=<id>`` returns messages with id < ``<id>``
      ascending, for loading older pages without offset drift.
    - ``has_more`` in the response indicates whether additional older
      messages exist beyond the returned window.
    """
    _require_thread_account_scope(thread_id, request_user_scope)
    exclude_kinds = None if include_fact_evidence else ["fact_evidence"]
    list_kwargs: dict[str, Any] = dict(
        thread_id=thread_id,
        limit=limit,
        offset=offset,
        exclude_kinds=exclude_kinds,
    )
    if before_message_id is not None:
        list_kwargs["before_message_id"] = before_message_id
    items = chatlog_db.list_messages(**list_kwargs)
    normalized_items: list[dict[str, Any]] = []
    missing_meta_ids: list[int] = []
    for raw_item in items:
        if not isinstance(raw_item, dict):
            continue
        item = dict(raw_item)
        message_id = _coerce_message_id(item.get("id"))
        execution = _coerce_execution_payload(item.get("execution"))
        metadata = _coerce_message_meta(item.get("metadata"))
        if not metadata:
            metadata = _coerce_message_meta(item.get("extra_meta"))
        if metadata:
            item["metadata"] = metadata
            if execution is None:
                execution = _coerce_execution_payload(metadata.get("execution"))
            if execution:
                item["execution"] = execution
            turn_id_raw = metadata.get("turn_id")
            if isinstance(turn_id_raw, str) and turn_id_raw.strip():
                item["turn_id"] = turn_id_raw.strip()
        elif message_id is not None:
            missing_meta_ids.append(message_id)
        normalized_items.append(item)

    if missing_meta_ids:
        backfill = _fetch_message_extra_meta(
            thread_id=thread_id,
            message_ids=missing_meta_ids,
        )
        if backfill:
            for item in normalized_items:
                message_id = _coerce_message_id(item.get("id"))
                if message_id is None or "metadata" in item:
                    continue
                metadata = backfill.get(message_id)
                if not metadata:
                    continue
                item["metadata"] = metadata
                execution = _coerce_execution_payload(item.get("execution"))
                if execution is None:
                    execution = _coerce_execution_payload(metadata.get("execution"))
                if execution:
                    item["execution"] = execution
                turn_id_raw = metadata.get("turn_id")
                if isinstance(turn_id_raw, str) and turn_id_raw.strip():
                    item["turn_id"] = turn_id_raw.strip()

    normalized_items = _attach_message_audio_metadata(normalized_items)
    total = chatlog_db.count_messages(thread_id)
    has_more = len(normalized_items) >= limit
    return {
        "ok": True,
        "total": total,
        "has_more": has_more,
        "messages": normalized_items,
    }


def _stale_authored_turn() -> HTTPException:
    return HTTPException(
        status_code=409,
        detail="The authored message changed. Review the current turn and retry.",
    )


@router.post("/{thread_id}/complete")
async def chat_complete(
    thread_id: int,
    body: ChatCompletionRequest = Body(...),
    request: Request = None,
    api_key: str = Depends(require_api_key),
    request_id: str | None = Header(None, alias="X-Request-ID"),
    inspect_provider_request: bool = Header(
        False, alias="X-Provider-Request-Inspection"
    ),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """
    Enqueue an assistant reply for the given thread and return a task id.
    """
    root_request_id = _request_id_from_request(request)
    if not root_request_id:
        root_request_id, _ = normalize_request_id(request_id)
    turn_id = _normalize_turn_id(body.turn_id)
    requested_provider = str(body.provider or "").strip().lower() or None
    requested_model = str(body.model or "").strip() or None

    user_system_override = body.system_override
    if isinstance(user_system_override, str):
        user_system_override = user_system_override.strip() or None
    else:
        user_system_override = None

    thread_exists = (
        chatlog_db.get_chat_thread(thread_id)
        if hasattr(chatlog_db, "get_chat_thread")
        else True
    )
    if not thread_exists:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread_exists if isinstance(thread_exists, dict) else None,
    )

    capture_owner = None
    capture_project_id = None
    if inspect_provider_request is True:
        capture_owner, capture_project_id = _require_provider_capture_owner(
            thread_id, request_user_scope
        )

    account_id = _request_account_id(request_user_scope)
    has_receipt = body.expected_message_id is not None
    if (
        body.thinking_effort is not None or body.structured_document is not None
    ) and not has_receipt:
        raise _stale_authored_turn()
    latest_turn = chatlog_db.resolve_authored_chat_turn(
        thread_id, user_id=account_id, message_id=body.expected_message_id
    )
    if latest_turn is None:
        if has_receipt:
            raise _stale_authored_turn()
        raise HTTPException(status_code=400, detail="Thread has no usable context")

    requested_source_mode = normalize_source_mode(
        body.source_mode
    ) or _source_mode_from_message_metadata(latest_turn)

    thread_execution = resolve_thread_completion_settings(
        thread_exists if isinstance(thread_exists, dict) else None,
        requested_provider=body.provider,
        requested_model=body.model,
        requested_reasoning_mode=body.reasoning_mode,
        requested_source_mode=requested_source_mode,
        settings=llm_settings,
    )
    provider = thread_execution.provider
    model = thread_execution.model
    reasoning_mode = thread_execution.reasoning_mode
    source_mode = thread_execution.source_mode
    if body.thinking_effort is not None:
        if (requested_provider, requested_model) != (
            provider,
            model,
        ) or body.reasoning_mode != "think":
            raise HTTPException(
                status_code=409,
                detail="Thinking effort selection changed. Review the route and retry.",
            )
        validate_effort(
            body.thinking_effort,
            provider,
            model,
            reasoning_mode,
            llm_settings,
            check_inventory=True,
        )

    requested_depth_raw = normalize_requested_depth_raw(body.depth_mode)
    # Binary projection: deep iff raw request is exactly "deep".
    requested_depth_mode: DepthMode = project_requested_depth_mode(requested_depth_raw)
    depth_downgrade_reason: DepthDowngradeReason | None = None
    thread_project_id: Optional[int] = None
    if isinstance(thread_exists, dict):
        thread_project_id = _coerce_positive_int(thread_exists.get("project_id"))
    if thread_project_id is None:
        try:
            # Optional backend seam: infer project association from thread profile.
            profile_getter = getattr(chatlog_db, "get_thread_profile", None)
            if callable(profile_getter):
                profile = profile_getter(thread_id)
                inferred_project_id: Any = None
                if isinstance(profile, dict):
                    inferred_project_id = profile.get("project_id")
                    if not isinstance(inferred_project_id, int):
                        thread_payload = profile.get("thread")
                        if isinstance(thread_payload, dict):
                            inferred_project_id = thread_payload.get("project_id")
                if isinstance(inferred_project_id, int):
                    thread_project_id = _coerce_positive_int(inferred_project_id)
        except Exception as exc:
            logger.debug(
                "[chat.complete] failed to infer project_id from thread profile thread_id=%s err=%s",
                thread_id,
                exc,
            )
    thread_has_project = thread_project_id is not None

    project_identity_depth_raw: str | None = None
    project_identity_depth_norm = normalize_project_identity_depth(None)
    project_depth_state: ProjectDepthState = "missing"
    policy_allows_deep = False

    if requested_depth_raw == "deep" and thread_has_project:
        try:
            getter = getattr(chatlog_db, "get_project_identity_depth", None)
            if callable(getter):
                raw_project_depth = getter(thread_project_id)
                project_identity_depth_raw = (
                    None if raw_project_depth is None else str(raw_project_depth)
                )
            else:
                project_identity_depth_raw = "__missing_project_depth_getter__"
            project_identity_depth_norm = normalize_project_identity_depth(
                project_identity_depth_raw
            )
            project_depth_state = classify_project_identity_depth(
                project_identity_depth_raw
            )
            if project_depth_state == "known":
                policy_allows_deep = bool(
                    can_run_deep_identity_modeling(project_identity_depth_norm)
                )
        except Exception:
            logger.exception(
                "[chat.complete] depth resolution failed thread_id=%s project_id=%s",
                thread_id,
                thread_project_id,
            )
            project_identity_depth_raw = "__depth_resolution_exception__"
            project_identity_depth_norm = normalize_project_identity_depth(
                project_identity_depth_raw
            )
            project_depth_state = classify_project_identity_depth(
                project_identity_depth_raw
            )
            policy_allows_deep = False

    effective_depth_mode, depth_downgrade_reason = resolve_depth(
        requested_depth_raw,
        thread_has_project=thread_has_project,
        project_depth_state=project_depth_state,
        project_identity_depth_norm=project_identity_depth_norm,
        policy_allows_deep=policy_allows_deep,
    )
    if requested_depth_mode == "deep" and effective_depth_mode == "light":
        logger.info(
            "[chat.complete] downgraded depth_mode=deep thread_id=%s project_id=%s reason=%s",
            thread_id,
            thread_project_id,
            depth_downgrade_reason,
        )

    internal_depth_mode = map_internal_depth_mode(
        requested_depth_raw, effective_depth_mode
    )
    selection = None
    if body.structured_document is not None:
        from guardian.services import structured_content_retrieval as structured

        profile = (
            getattr(request.app.state, "supported_profile_manifest", None)
            if request
            else None
        )
        if not profile or not profile.structured_qualification:
            raise HTTPException(status_code=403, detail=structured.EXCLUDED)
        if not request_user_scope.account_id:
            raise HTTPException(status_code=403, detail=structured.UNAVAILABLE)
        # The legacy normalizer maps even unknown modes to Project. Never use
        # that compatibility default to widen a selected request.
        try:
            structured.require_policy(
                provider, (body.source_mode or source_mode).strip().lower()
            )
            structured.require_policy(provider, source_mode)
            with chatlog_db._sa_session() as session:
                snapshot_id = structured.eligible_snapshot(
                    session,
                    account_id,
                    thread_project_id,
                    thread_id,
                    body.structured_document.document_id,
                )
        except structured.SelectionError as exc:
            raise HTTPException(
                status_code=403 if str(exc) == structured.EXCLUDED else 404,
                detail=str(exc),
            ) from None
        selection = StructuredDocumentSelection(
            document_id=body.structured_document.document_id,
            snapshot_id=snapshot_id,
            project_id=thread_project_id,
            request_id=root_request_id,
            message_id=latest_turn["id"],
        )

    # Selected requests use only the worker's live, budgeted document lane.
    doc_context_override = (
        None
        if selection
        else await _build_doc_context_override(
            thread_id=thread_id,
            depth_mode=internal_depth_mode,
            project_id=thread_project_id,
            user_id=account_id,
        )
    )
    merged_system_override = user_system_override
    if doc_context_override:
        merged_system_override = (
            f"{merged_system_override}\n\n{doc_context_override}"
            if merged_system_override
            else doc_context_override
        )

    retrieval_override = _retrieval_override_from_slash_intent(body.slash_intent)
    normalized_context_directives = _normalize_context_directives(
        body.context_directives
    )
    serialized_context_request_plans: list[dict[str, Any]] | None = None
    if normalized_context_directives:
        try:
            context_request_plans = resolve_context_request_plans(
                normalized_context_directives
            )
            serialized_context_request_plans = serialize_context_request_plans(
                context_request_plans
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "invalid_context_directive_plan",
                    "reason": str(exc),
                },
            ) from exc

    task = ChatCompletionTask(
        request_id=root_request_id,
        user_id=account_id,
        thread_id=thread_id,
        structured_document=selection,
        latest_turn_message_id=latest_turn["id"],
        latest_turn_messages=_detect_structured_latest_turn(latest_turn),
        provider=provider,
        model=requested_model,
        requested_provider=requested_provider,
        requested_model=requested_model,
        selection_source=(
            "explicit" if (requested_provider or requested_model) else None
        ),
        provider_pinned=bool(provider),
        reasoning_mode=body.reasoning_mode,
        thinking_effort=body.thinking_effort,
        max_context=body.max_context,
        depth_mode=internal_depth_mode,
        requested_source_mode=requested_source_mode,
        system_override=merged_system_override,
        retrieval_override=retrieval_override,
        browser_context=(
            dict(body.browser_context)
            if isinstance(body.browser_context, dict)
            else None
        ),
        preferred_name=body.preferred_name,
        profession=body.profession,
        guardian_name=body.guardian_name,
        # Temporary transport bridge: carry turn_id, source_mode, and
        # bounded slash intent metadata via origin until ChatCompletionTask
        # gains typed fields for those values.
        # TODO(ADR-024): promote context_directives to a typed task field
        # when backend connector consumption is implemented.
        origin=(
            f"api:chat.complete|turn_id={turn_id}|source_mode={source_mode}"
            f"{_context_directives_origin_segment(normalized_context_directives)}"
            f"{_context_request_plans_origin_segment(serialized_context_request_plans)}"
            f"{_slash_intent_origin_segment(body.slash_intent)}"
            f"{_retrieval_override_origin_segment(retrieval_override)}"
            f"{_image_attachment_origin_segment(latest_turn)}"
        ),
    )
    task.turn_id = turn_id
    task.request_id = root_request_id
    if capture_owner is not None:
        try:
            capture_enabled = enable_provider_request_capture(
                task_id=task.task_id,
                request_id=root_request_id,
                account_id=capture_owner,
                thread_id=thread_id,
                project_id=capture_project_id,
            )
        except Exception:
            capture_enabled = False
        if capture_enabled:
            task.origin += f"|{PROVIDER_CAPTURE_ORIGIN_MARKER}"

    try:
        enqueue_result = enqueue_chat_completion(
            task,
            thread_id=thread_id,
            turn_id=turn_id,
            request_id=root_request_id,
            account_acceptance_scope=request_user_scope,
            authored_turn_has_receipt=has_receipt,
        )
    except StaleChatTurnError as exc:
        raise _stale_authored_turn() from exc
    except ChatCompletionEnqueueError as exc:
        if exc.reason == "turn_in_flight":
            raise HTTPException(status_code=429, detail="turn_in_flight")
        if exc.reason == "task_identity_invalid":
            logger.error(
                "[chat.complete] invalid task identity thread_id=%s turn_id=%s task_type=%s",
                thread_id,
                turn_id,
                getattr(task, "type", "unknown"),
            )
            raise _completion_service_unavailable("task_identity_invalid")
        if exc.reason == "turn_lock_unavailable":
            logger.warning("[chat.complete] turn lock unavailable: %s", exc)
            raise _completion_service_unavailable("turn_lock_unavailable")
        if exc.reason == "queue_unavailable":
            if exc.error_code == CHAT_COMPLETE_ENQUEUE_ERROR_CODE:
                logger.error(
                    "[chat.complete] enqueue failed",
                    extra={
                        "error_code": CHAT_COMPLETE_ENQUEUE_ERROR_CODE,
                        "request_id": root_request_id,
                        "thread_id": thread_id,
                        "depth_mode": internal_depth_mode,
                        "turn_id": turn_id,
                        "queue_name": exc.queue_name or "codexify:queue:chat",
                        "exception_class": "QueueEnqueueError",
                        "cause_class": exc.cause_class,
                    },
                    exc_info=exc,
                )
                detail = _completion_service_unavailable("queue_unavailable").detail
                if isinstance(detail, dict):
                    detail = {
                        **detail,
                        "error_code": CHAT_COMPLETE_ENQUEUE_ERROR_CODE,
                    }
                raise HTTPException(status_code=503, detail=detail)
            logger.warning(
                "[chat.complete] queue unavailable error_code=%s: %s",
                CHAT_COMPLETE_ENQUEUE_ERROR_CODE,
                exc,
            )
            raise _completion_service_unavailable("queue_unavailable")
        raise _completion_service_unavailable(exc.reason)

    task = enqueue_result.task
    task_identity = enqueue_result.task_id
    acceptance_status = enqueue_result.acceptance_status
    acceptance_warnings = list(enqueue_result.acceptance_warnings)
    task_created_event = enqueue_result.task_created_event

    # Track latest task for debug endpoint
    _thread_latest_task[thread_id] = task_identity
    _persist_thread_latest_task_id(thread_id, task_identity)

    if task_created_event.raised_publish_error:
        logger.error(
            (
                "[chat.complete] error_code=%s task_event_error_code=%s "
                "task.created publish failed request_id=%s thread_id=%s "
                "task_id=%s turn_id=%s depth_mode=%s event_type=%s "
                "cause_class=%s"
            ),
            CHAT_COMPLETE_TASK_CREATED_EVENT_ERROR_CODE,
            task_created_event.error_code or "TASK_EVENT_PUBLISH_FAILED",
            _request_id_from_request(request),
            thread_id,
            task_identity,
            turn_id,
            internal_depth_mode,
            task_created_event.event_type,
            task_created_event.cause_class,
        )
    else:
        log_level = (
            logging.INFO
            if acceptance_status == AcceptanceStatus.ACCEPTED.value
            else logging.WARNING
        )
        logger.log(
            log_level,
            (
                "[task] created type=%s id=%s origin=%s thread=%s "
                "acceptance_status=%s acceptance_warnings=%s "
                "task_created_visibility_scope=%s task_created_event_id=%s "
                "task_created_failure_class=%s"
            ),
            task.type,
            task_identity,
            task.origin,
            thread_id,
            acceptance_status,
            acceptance_warnings,
            task_created_event.visibility_scope,
            task_created_event.event_id,
            task_created_event.failure_class,
        )

    messages_url = f"/api/chat/{thread_id}/messages"
    trace_url = f"/api/chat/debug/rag-trace/{thread_id}/latest"

    response = {
        "ok": True,
        "request_id": root_request_id,
        "acceptance_status": acceptance_status,
        "acceptance_warnings": acceptance_warnings,
        "task_id": task_identity,
        "turn_id": turn_id,
        "thread_id": thread_id,
        "source_mode": source_mode,
        "depth_mode": internal_depth_mode,
        "requested_depth_mode": requested_depth_mode,
        "effective_depth_mode": effective_depth_mode,
        "depth_downgrade_reason": depth_downgrade_reason,
        "messages_url": messages_url,
        "trace_url": trace_url,
    }

    completed_payload = _get_task_completed_payload(task_identity, block_ms=0)
    execution = None
    if isinstance(completed_payload, dict):
        execution = _coerce_execution_payload(completed_payload.get("execution"))
        if execution is None:
            execution = _coerce_execution_payload(
                {
                    "attempted_provider": completed_payload.get("attempted_provider"),
                    "attempted_model": completed_payload.get("attempted_model"),
                    "final_provider": completed_payload.get("provider")
                    or completed_payload.get("final_provider"),
                    "final_model": completed_payload.get("model")
                    or completed_payload.get("final_model"),
                    "fallback_triggered": (
                        completed_payload.get("completion_truth", {}) or {}
                    ).get("fallback_attempted"),
                }
            )
    if execution is not None:
        response["execution"] = execution

    return response


@router.get("/{thread_id}/profile")
def chat_get_thread_profile(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Return resolved profile state + available profile catalog for a thread."""
    thread = chatlog_db.get_chat_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread,
    )

    resolved_profile: dict[str, Any] | None = None
    if resolve_thread_system_profile:
        try:
            resolved = resolve_thread_system_profile(thread_id, chatlog_db=chatlog_db)
            resolved_profile = resolved.model_dump(mode="json")
        except ProfileResolutionError as exc:
            logger.warning(
                "[chat.profile] unavailable thread_id=%s code=%s", thread_id, exc.code
            )
            return {
                "ok": False,
                "thread_id": thread_id,
                "error": exc.code,
                "profile": {
                    "active_profile_id": thread.get("active_profile_id"),
                    "active_profile_revision": thread.get("active_profile_revision"),
                    "source": "unavailable",
                },
            }
        except Exception as exc:
            logger.warning(
                "[chat.profile] resolve failed thread_id=%s err=%s",
                thread_id,
                exc,
            )

    available_profiles: list[dict[str, Any]] = []
    if list_available_system_profiles:
        try:
            available_profiles = list_available_system_profiles(
                thread_id=thread_id,
                chatlog_db=chatlog_db,
            )
        except Exception as exc:
            logger.warning(
                "[chat.profile] catalog load failed thread_id=%s err=%s",
                thread_id,
                exc,
            )

    if resolved_profile is None:
        active_profile_id = thread.get("active_profile_id")
        resolved_profile = {
            "profile_id": active_profile_id or "default",
            "active_profile_id": active_profile_id,
            "active_profile_revision": thread.get("active_profile_revision"),
            "name": "Default" if not active_profile_id else str(active_profile_id),
            "mode": "cloud",
            "source": "fallback",
        }

    return {
        "ok": True,
        "thread_id": thread_id,
        "profile": resolved_profile,
        "profiles": available_profiles,
    }


class _OwnedLensSwitchTarget:
    """Narrow the existing resolver's DB interface to owned, revisioned selections."""

    def __init__(self, db, account_id: str):
        self.db = db
        self.account_id = account_id

    def get_chat_thread(self, thread_id):
        thread = self.db.get_chat_thread(thread_id)
        if not thread or thread.get("user_id") != self.account_id:
            raise HTTPException(
                status_code=403, detail="Conversation ownership required"
            )
        return thread

    def set_thread_active_profile_id(self, thread_id, profile_id, *, profile_revision):
        # Catalog and flow overrides can share a Lens ID. Only the resolver's
        # owned Persona branch passes an immutable revision to this same setter.
        if profile_revision is None:
            raise HTTPException(status_code=404, detail="Owned Lens unavailable")
        return self.db.set_thread_active_profile_id(
            thread_id, profile_id, profile_revision=profile_revision
        )


def _switch_thread_profile_payload(
    thread_id: int,
    body: ThreadProfileSwitchRequest,
    *,
    request_user_scope: RequestUserScope,
) -> dict[str, Any]:
    thread = chatlog_db.get_chat_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread,
    )

    switch_db = chatlog_db
    if body.canonical_lens_only:
        account_id = request_user_scope.account_id
        if not account_id or thread.get("user_id") != account_id:
            raise HTTPException(
                status_code=403, detail="Conversation ownership required"
            )
        switch_db = _OwnedLensSwitchTarget(chatlog_db, account_id)

    try:
        resolved = switch_thread_profile(
            thread_id,
            body.profile_id,
            chatlog_db=switch_db,
        )
    except HTTPException:
        raise
    except Exception as exc:
        if body.canonical_lens_only:
            if isinstance(exc, ValueError):
                raise HTTPException(
                    status_code=404, detail="Owned Lens unavailable"
                ) from exc
            raise HTTPException(
                status_code=503, detail="Lens selection unavailable"
            ) from exc
        logger.warning(
            "[chat.profile.switch] failed thread_id=%s profile_id=%s err=%s",
            thread_id,
            body.profile_id,
            exc,
        )
        return {
            "ok": False,
            "thread_id": thread_id,
            "profile_id": body.profile_id,
            "error": str(exc),
        }

    payload = {
        "ok": True,
        "thread_id": thread_id,
        "profile_id": resolved.profile_id or body.profile_id,
        "active_profile_id": resolved.active_profile_id,
        "active_profile_revision": resolved.active_profile_revision,
        "provider_override": resolved.provider_override,
        "model_override": resolved.model_override,
    }
    if not body.canonical_lens_only:
        payload["profile"] = resolved.model_dump(mode="json")

    try:
        event_bus.emit_event(
            "thread.profile.switched",
            {
                "thread_id": thread_id,
                "active_profile_id": resolved.active_profile_id,
                "active_profile_revision": resolved.active_profile_revision,
                "provider_override": resolved.provider_override,
                "model_override": resolved.model_override,
            },
        )
    except Exception:
        logger.debug(
            "[chat.profile.switch] event emit failed thread_id=%s",
            thread_id,
            exc_info=True,
        )

    return payload


@router.patch("/{thread_id}/profile", include_in_schema=False)
def chat_switch_thread_profile(
    thread_id: int,
    body: ThreadProfileSwitchRequest = Body(...),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    _ = api_key
    return _switch_thread_profile_payload(
        thread_id,
        body,
        request_user_scope=request_user_scope,
    )


@router.delete("/{thread_id}/messages/{message_id}")
def chat_delete_message(
    thread_id: int,
    message_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Delete a message from a chat thread."""
    _require_thread_account_scope(thread_id, request_user_scope)
    chatlog_db.delete_message(thread_id, message_id)
    chatlog_db.write_audit_log(
        "delete", "chat_message", str(message_id), user_id="default"
    )
    return {"ok": True}


# =========================
# Thread Management
# =========================


@router.post("/{thread_id}/branch", response_model=ThreadDTO)
def branch_thread(
    thread_id: int,
    body: Optional[ThreadBranchRequest] = Body(default=None),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Create a branch (child thread) from an existing thread."""
    payload = body or ThreadBranchRequest()
    parent = chatlog_db.get_chat_thread(thread_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(thread_id, request_user_scope, thread=parent)

    title = _normalize_thread_title(payload.title)
    if title is None:
        base_title = parent.get("title") or "New Chat"
        title = f"{base_title} (branch)"

    summary = _normalize_thread_summary(payload.summary)
    if summary is None:
        summary = parent.get("summary") or ""

    project_id: Optional[int]
    if payload.project_id is not None:
        project_id = _coerce_project_id(payload.project_id)
    else:
        project_id = _coerce_project_id(parent.get("project_id"))

    child = chatlog_db.create_chat_thread(
        user_id=(
            _request_account_id(request_user_scope)
            if request_user_scope.multi_user_enabled
            else parent.get("user_id", "default")
        ),
        title=title,
        summary=summary,
        project_id=project_id,
        parent_id=parent["id"],
        origin_system=DEFAULT_ORIGIN_SYSTEM,
    )

    chatlog_db.write_audit_log(
        "create",
        "chat_thread",
        str(child["id"]),
        user_id=child.get("user_id", "default"),
    )

    event_bus.emit_event(
        "thread.branch",
        {
            "parent": {
                "id": parent.get("id"),
                "title": parent.get("title"),
                "archived_at": parent.get("archived_at"),
                "project_id": parent.get("project_id"),
            },
            "child": child,
        },
    )

    return child


@router.patch("/{thread_id}", response_model=ThreadDTO)
def update_thread(
    thread_id: int,
    payload: ThreadUpdate,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Update thread metadata (title, summary, project, archive status)."""
    _require_thread_account_scope(thread_id, request_user_scope)
    updated = _apply_thread_update(thread_id, payload)
    return updated


@router.patch("/threads/{thread_id}")
def patch_thread(
    thread_id: int,
    body: Dict[str, object] = Body(...),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Alternative PATCH endpoint for thread updates (less strict validation)."""
    try:
        _require_thread_account_scope(thread_id, request_user_scope)
        update = ThreadUpdate(**(body or {}))
        refreshed = _apply_thread_update(thread_id, update)
        return {"ok": True, "thread": refreshed}
    except ValidationError as err:
        logger.warning("Invalid payload for thread update: %s", err)
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": "Invalid payload"},
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to update chat thread %s: %s", thread_id, exc)
        return JSONResponse(
            status_code=500,
            content={"ok": False, "error": "Failed to update thread"},
        )


@router.patch("/threads/{thread_id}/config")
def patch_thread_config(
    thread_id: int,
    body: ThreadConfigUpdate = Body(...),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Update the durable thread execution contract without starting a run."""
    existing = chatlog_db.get_chat_thread(thread_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(thread_id, request_user_scope, thread=existing)

    updated_config = _merge_thread_config_update(existing.get("thread_config"), body)
    _persist_thread_config_snapshot(thread_id, updated_config)
    return {
        "ok": True,
        "thread_id": thread_id,
        "thread_config": updated_config,
    }


@router.delete("/{thread_id}")
def delete_thread(
    thread_id: int,
    force: bool = Query(False),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Hard delete a thread regardless of archived state."""
    _require_thread_account_scope(thread_id, request_user_scope)
    deleted = chatlog_db.delete_thread(thread_id, force=force)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Thread not found or not deletable (archive first or set force=true)",
        )
    try:
        event_bus.emit_event("thread.deleted", {"thread_id": thread_id})
    except Exception:
        pass
    logger.info("[threads] deleted thread_id=%s", thread_id)
    return {"ok": True}


# =========================
# Thread Lineage Endpoints
# =========================

threads_router = APIRouter(prefix="/threads", tags=["Threads"])


@threads_router.get("")
def list_threads(
    user_id: str = Query(None, description="Filter by user_id"),
    project_id: str = Query(None, description="Filter by project_id"),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """List all threads. Optionally filter by user or project."""
    scoped_user_id = _scope_query_user_id(user_id, request_user_scope)
    try:
        items = chatlog_db.list_threads(user_id=scoped_user_id, project_id=project_id)
        return {"threads": items}
    except Exception as exc:
        if (
            "no such table" in str(exc).lower()
            or getattr(exc, "pgcode", None) == "42P01"
        ):
            return {"threads": []}
        logger.exception("Thread listing failed")
        raise HTTPException(status_code=500, detail="Thread listing failed")


@threads_router.post("")
def create_thread_alias(
    request: Request,
    req: ThreadCreateRequest,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Create a new thread (alias endpoint)."""
    thread_id = chatlog_db.create_thread(
        parent_thread_id=req.parent_thread_id,
        session_id=req.session_id,
        summary=req.summary,
        user_id=_resolve_thread_owner_hint(
            req.user_id,
            request_user_scope,
            request=request,
        ),
        project_id=req.project_id,
    )
    return {"thread_id": thread_id}


# Single thread endpoints
thread_router = APIRouter(prefix="/thread", tags=["Threads"])


@thread_router.get("/{thread_id}")
def get_thread(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Get details for a specific thread by thread_id."""
    thread_payload = None
    get_chat_thread = getattr(chatlog_db, "get_chat_thread", None)
    if callable(get_chat_thread):
        try:
            thread_payload = get_chat_thread(thread_id)
        except Exception:
            thread_payload = None

    if isinstance(thread_payload, dict):
        _require_thread_account_scope(
            thread_id,
            request_user_scope,
            thread=thread_payload,
        )
        return {
            "thread_id": thread_payload.get("id"),
            "parent_thread_id": thread_payload.get("parent_id"),
            "session_id": None,
            "summary": thread_payload.get("summary"),
            "created_at": thread_payload.get("created_at"),
            "user_id": thread_payload.get("user_id"),
            "project_id": thread_payload.get("project_id"),
            "thread_config": _extract_thread_config(thread_payload),
        }

    row = getattr(chatlog_db, "get_thread", lambda _thread_id: None)(thread_id)
    if not row:
        raise HTTPException(status_code=404, detail="Thread not found")
    thread_user_id = row[5] if len(row) > 5 else None
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread={"user_id": thread_user_id},
    )
    return {
        "thread_id": row[0],
        "parent_thread_id": row[1],
        "session_id": row[2],
        "summary": row[3],
        "created_at": row[4],
        "user_id": row[5],
        "project_id": row[6],
        "thread_config": None,
    }


@thread_router.get("/{thread_id}/children")
def get_child_threads(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """List all child threads for a parent thread."""
    parent = chatlog_db.get_chat_thread(thread_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=parent,
    )
    rows = chatlog_db.get_child_threads(thread_id)
    results = [
        {
            "thread_id": row.get("id"),
            "user_id": row.get("user_id"),
            "title": row.get("title"),
            "summary": row.get("summary"),
            "project_id": row.get("project_id"),
            "parent_id": row.get("parent_id"),
            "archived_at": row.get("archived_at"),
            "created_at": row.get("created_at"),
            "updated_at": row.get("updated_at"),
            "thread_config": _extract_thread_config(row),
        }
        for row in rows
    ]
    return {"children": results}


@thread_router.get("/{thread_id}/summary")
def get_thread_summary(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Get the summary for a thread."""
    thread = chatlog_db.get_chat_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread,
    )
    summary = chatlog_db.get_thread_summary(thread_id)
    return {"thread_id": thread_id, "summary": summary}


@thread_router.post("")
def create_thread(
    request: Request,
    req: ThreadCreateRequest,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Create a new thread with optional parent, summary, session, user, and project."""
    thread_id = chatlog_db.create_thread(
        parent_thread_id=req.parent_thread_id,
        session_id=req.session_id,
        summary=req.summary,
        user_id=_resolve_thread_owner_hint(
            req.user_id,
            request_user_scope,
            request=request,
        ),
        project_id=req.project_id,
    )
    return {"thread_id": thread_id}


# =========================
# Simple Chat Endpoints (for auth/tests)
# =========================

# These endpoints are used by auth tests and provide simple, deterministic
# chat functionality that doesn't depend on external APIs


class ChatRequest(BaseModel):
    prompt: Optional[str] = None
    messages: Optional[list[dict]] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    stream: bool = False


simple_chat_router = APIRouter(prefix="", tags=["Chat"])


@simple_chat_router.post("/chat")
async def simple_chat_entrypoint(
    body: ChatRequest, api_key: str = Depends(verify_api_key)
):
    """Chat endpoint supporting text and multimodal (vision) requests.

    - Accepts {"prompt": "..."} (backward-compatible) or
      {"messages": [{"role":"user","content":[...]}]} (multimodal).
    - Routes image turns to LOCAL_VISION_MODEL when configured.
    - Returns {"reply": ..., "model": ..., "provider": ...}.
    """
    # Build messages from prompt or messages field.
    if body.messages:
        messages: List[Dict[str, Any]] = body.messages
    elif body.prompt:
        messages = [{"role": "user", "content": body.prompt}]
    else:
        raise HTTPException(status_code=400, detail="prompt or messages required")

    # Detect image content for vision model selection.
    has_image = _messages_have_image(messages)

    provider = (
        body.provider or (llm_settings.LLM_PROVIDER if llm_settings else CHAT_PROVIDER)
    ).lower()

    # Select model: explicit model wins, else vision-aware default, else LOCAL_CHAT_MODEL.
    if body.model:
        model = body.model
        model_source = "explicit"
    elif has_image:
        vision_model = (
            getattr(llm_settings, "LOCAL_VISION_MODEL", None) if llm_settings else None
        )
        model = vision_model or "qwen2-vl-2b-mlx"
        model_source = "local_vision_env" if vision_model else "fallback"
    elif provider == "local":
        chat_model = (
            getattr(llm_settings, "LOCAL_CHAT_MODEL", None) if llm_settings else None
        )
        model = chat_model or DEFAULT_MODEL
        model_source = "local_chat_env" if chat_model else "fallback"
    else:
        model = DEFAULT_MODEL
        model_source = "default"

    logger.info(
        "whooshd_chat model=%s source=%s has_image=%s provider=%s",
        model,
        model_source,
        has_image,
        provider,
    )

    reply_text: str
    try:
        # Local Whoosh'd path: call Whoosh'd directly for both text and vision.
        if provider == "local":
            reply_text = await _whooshd_chat(messages, model=model)
        elif provider == "groq" and validate_llm_config and llm_settings:
            validate_llm_config(llm_settings, provider_override=provider)
            reply_text = _groq_complete(messages, model=model)
        elif chat_with_ai is not None:
            reply_text = str(chat_with_ai(messages))
        else:
            reply_text = f"Echo: {str(messages)[:100]}"
    except HTTPException as exc:
        logger.warning("/chat backend HTTPException, using echo fallback: %s", exc)
        reply_text = f"Echo: {str(messages)[:100]}"
    except Exception as exc:
        logger.warning("/chat backend failed, using echo fallback: %s", exc)
        reply_text = f"Echo: {str(messages)[:100]}"

    return {
        "reply": reply_text,
        "model": model,
        "provider": provider,
    }


def _messages_have_image(messages: list[dict]) -> bool:
    """Return True if any message contains image_url content."""
    for msg in messages:
        content = msg.get("content")
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "image_url":
                    return True
        # Also check if content is a string containing base64 image.
        if isinstance(content, str) and "data:image/" in content:
            return True
    return False


async def _whooshd_chat(messages: list[dict], model: str) -> str:
    """Call Whoosh'd /v1/chat/completions for a multimodal request."""
    import os

    import httpx

    base_url = os.environ.get("LOCAL_BASE_URL", "http://host.docker.internal:8000/v1")
    url = f"{base_url.rstrip('/')}/chat/completions"

    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            url,
            json={
                "model": model,
                "messages": messages,
                "stream": False,
            },
        )
        if resp.status_code == 200:
            data = resp.json()
            choices = data.get("choices", [])
            if choices:
                return choices[0].get("message", {}).get("content", "")
        raise RuntimeError(f"Whoosh'd returned {resp.status_code}: {resp.text[:200]}")


def _get_task_completed_payload(
    task_id: str, *, block_ms: int = 1000
) -> Optional[Dict[str, Any]]:
    """
    Read task events and return the most recent task.completed payload.
    """
    try:
        return task_events.read_latest_completed_payload(
            task_id,
            block_ms=block_ms,
        )
    except Exception as exc:
        logger.debug("[chat] failed to read task events for trace: %s", exc)
        return None


def _latest_eval_trace_payload(thread_id: int) -> dict[str, Any] | None:
    try:
        diagnostics = get_latest_eval_diagnostics(chatlog_db, thread_id=thread_id)
    except Exception as exc:
        logger.debug(
            "[chat] latest eval trace unavailable thread_id=%s err=%s",
            thread_id,
            exc,
        )
        return None
    if not isinstance(diagnostics, dict):
        return None
    snapshot = diagnostics.get("trace_snapshot")
    if not isinstance(snapshot, dict):
        return None
    trace = snapshot.get("trace")
    if not isinstance(trace, dict):
        trace = snapshot.get("trace_json")
    payload_summary = snapshot.get("payload_summary")
    if not isinstance(payload_summary, dict):
        payload_summary = snapshot.get("payload_summary_json")
    metadata = snapshot.get("metadata")
    if not isinstance(metadata, dict):
        metadata = snapshot.get("metadata_json")
    retrieval_summary = snapshot.get("retrieval_summary")
    if not isinstance(retrieval_summary, dict):
        retrieval_summary = snapshot.get("retrieval_summary_json")
    if not isinstance(trace, dict) and not isinstance(payload_summary, dict):
        return None
    if isinstance(payload_summary, dict):
        if not payload_summary.get("retrieval_provenance") and isinstance(
            retrieval_summary, dict
        ):
            retrieval_provenance = retrieval_summary.get("retrieval_provenance")
            if isinstance(retrieval_provenance, dict):
                payload_summary = dict(payload_summary)
                payload_summary["retrieval_provenance"] = dict(retrieval_provenance)
        model_selection = _build_eval_model_selection(
            trace_snapshot=snapshot,
            payload_summary=payload_summary,
        )
        if model_selection is not None:
            payload_summary = dict(payload_summary)
            payload_summary["model_selection"] = model_selection
    payload: dict[str, Any] = {
        "trace": dict(trace) if isinstance(trace, dict) else {},
        "payload_summary": (
            dict(payload_summary) if isinstance(payload_summary, dict) else {}
        ),
        "trace_snapshot": dict(snapshot),
        "trace_snapshot_metadata": dict(metadata) if isinstance(metadata, dict) else {},
        "trace_snapshot_retrieval_summary": (
            dict(retrieval_summary) if isinstance(retrieval_summary, dict) else {}
        ),
    }
    return payload


def _merge_trace_payload(
    base: dict[str, Any] | None,
    overlay: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(base, dict) and not isinstance(overlay, dict):
        return None
    merged: dict[str, Any] = {}
    if isinstance(base, dict):
        merged.update(base)
    if isinstance(overlay, dict):
        for key, value in overlay.items():
            if key not in merged or merged.get(key) in (None, "", [], {}):
                merged[key] = value
    return merged


def _build_eval_model_selection(
    *,
    trace_snapshot: dict[str, Any],
    payload_summary: dict[str, Any],
) -> dict[str, Any] | None:
    existing = payload_summary.get("model_selection")
    if isinstance(existing, dict) and existing:
        return dict(existing)

    metadata = trace_snapshot.get("metadata")
    if not isinstance(metadata, dict):
        metadata = trace_snapshot.get("metadata_json")
    metadata = dict(metadata) if isinstance(metadata, dict) else {}

    requested_provider = payload_summary.get("requested_provider")
    requested_model = payload_summary.get("requested_model")
    attempted_provider = payload_summary.get("attempted_provider") or metadata.get(
        "attempted_provider"
    )
    attempted_model = payload_summary.get("attempted_model") or metadata.get(
        "attempted_model"
    )
    resolved_provider = (
        payload_summary.get("resolved_provider")
        or metadata.get("final_provider")
        or metadata.get("attempted_provider")
    )
    resolved_model = (
        payload_summary.get("resolved_model")
        or metadata.get("attempted_model")
        or payload_summary.get("final_model")
    )
    final_provider = payload_summary.get("final_provider") or metadata.get(
        "final_provider"
    )
    final_model = payload_summary.get("final_model") or metadata.get("final_model")
    selection_source = payload_summary.get("selection_source") or metadata.get(
        "selection_source"
    )
    fallback_reason = payload_summary.get("fallback_reason")
    model_resolution = payload_summary.get("model_resolution")
    if not isinstance(model_resolution, dict):
        model_resolution = None

    if not any(
        value is not None
        for value in (
            requested_provider,
            requested_model,
            attempted_provider,
            attempted_model,
            resolved_provider,
            resolved_model,
            final_provider,
            final_model,
            selection_source,
            fallback_reason,
            model_resolution,
        )
    ):
        return None

    model_selection: dict[str, Any] = {
        "requested_provider": requested_provider,
        "requested_model": requested_model,
        "attempted_provider": attempted_provider,
        "attempted_model": attempted_model,
        "resolved_provider": resolved_provider,
        "resolved_model": resolved_model,
        "final_provider": final_provider,
        "final_model": final_model,
        "selection_source": selection_source,
        "fallback_reason": fallback_reason,
    }
    if isinstance(model_resolution, dict):
        model_selection["model_resolution"] = dict(model_resolution)
        source_reason = str(model_resolution.get("source") or "").strip()
        if source_reason:
            model_selection["policy_reason"] = source_reason
        failure_kind = str(model_resolution.get("failure_kind") or "").strip()
        if failure_kind:
            model_selection["model_resolution_failure_kind"] = failure_kind
        message = str(model_resolution.get("message") or "").strip()
        if message:
            model_selection["model_resolution_message"] = message
    if not model_selection.get("policy_reason"):
        if selection_source:
            model_selection["policy_reason"] = selection_source
        elif fallback_reason:
            model_selection["policy_reason"] = fallback_reason
        elif requested_model and final_model and requested_model != final_model:
            model_selection["policy_reason"] = "requested_model_not_selected"
        elif (
            requested_provider
            and final_provider
            and requested_provider != final_provider
        ):
            model_selection["policy_reason"] = "requested_provider_not_selected"
    return model_selection


_RAG_TRACE_REDACTED_TEXT_KEYS = {
    "body",
    "content",
    "excerpt",
    "parsed_text",
    "raw_content",
    "snippet",
    "text",
}


def _redact_rag_trace_text_fields(value: Any) -> Any:
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            if key in _RAG_TRACE_REDACTED_TEXT_KEYS:
                redacted[key] = None
            else:
                redacted[key] = _redact_rag_trace_text_fields(item)
        return redacted
    if isinstance(value, list):
        return [_redact_rag_trace_text_fields(item) for item in value]
    if isinstance(value, tuple):
        return [_redact_rag_trace_text_fields(item) for item in value]
    return value


def _sanitize_rag_trace_entries(entries: Any) -> list[dict[str, Any]]:
    if not isinstance(entries, list):
        return []
    sanitized: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        sanitized.append(_redact_rag_trace_text_fields(dict(entry)))
    return sanitized


def _build_rag_trace_effective_policy(
    trace: Dict[str, Any] | None,
    payload_summary: Dict[str, Any] | None,
) -> dict[str, Any] | None:
    for source in (payload_summary, trace):
        if not isinstance(source, dict):
            continue
        effective_policy = source.get("effective_policy")
        if isinstance(effective_policy, dict):
            return dict(effective_policy)
    return None


def _build_rag_trace_retrieval_provenance(
    trace: Dict[str, Any] | None,
    payload_summary: Dict[str, Any] | None,
) -> dict[str, Any] | None:
    for source in (payload_summary, trace):
        if not isinstance(source, dict):
            continue
        retrieval_provenance = source.get("retrieval_provenance")
        if isinstance(retrieval_provenance, dict):
            return dict(retrieval_provenance)
    return None


def _build_rag_trace_retrieval_summary(
    trace: Dict[str, Any] | None,
    payload_summary: Dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(trace, dict):
        return None

    retrieval_provenance = _build_rag_trace_retrieval_provenance(
        trace,
        payload_summary,
    )
    source_hit_counts = None
    retrieval_status = None
    if isinstance(retrieval_provenance, dict):
        retrieval_status = retrieval_provenance.get("retrieval_status")
        source_hit_counts_value = retrieval_provenance.get("source_hit_counts")
        if isinstance(source_hit_counts_value, dict):
            source_hit_counts = dict(source_hit_counts_value)

    summary: dict[str, Any] = {
        "document_count": len(trace.get("documents") or []),
        "graph_count": len(trace.get("graph") or []),
        "source_mode": trace.get("source_mode"),
        "effective_source_mode": None,
        "normalized_source_mode": None,
        "widen_reason": trace.get("widen_reason"),
        "retrieval_target": trace.get("retrieval_target"),
        "retrieval_query_matches_latest_turn": trace.get(
            "retrieval_query_matches_latest_turn"
        ),
        "retrieval_status": retrieval_status,
        "source_hit_counts": source_hit_counts,
        "semantic_count": None,
        "memory_count": None,
        "graph_hit_count": None,
        "linked_document_count": None,
        "obsidian_count": None,
        "image_attachment_count": None,
        "derived_image_context_injected": None,
        "image_routing_path": None,
    }
    if isinstance(payload_summary, dict):
        summary["effective_source_mode"] = (
            payload_summary.get("effective_source_mode")
            or payload_summary.get("normalized_source_mode")
            or payload_summary.get("source_mode")
            or summary["source_mode"]
        )
        summary["normalized_source_mode"] = (
            payload_summary.get("normalized_source_mode")
            or payload_summary.get("source_mode")
            or summary["source_mode"]
        )
        summary["semantic_count"] = payload_summary.get("semantic_count")
        summary["memory_count"] = payload_summary.get("memory_count")
        summary["graph_hit_count"] = payload_summary.get("graph_hit_count")
        summary["linked_document_count"] = payload_summary.get("linked_document_count")
        summary["obsidian_count"] = payload_summary.get("obsidian_count")
        summary["image_attachment_count"] = payload_summary.get(
            "image_attachment_count"
        )
        summary["derived_image_context_injected"] = payload_summary.get(
            "derived_image_context_injected"
        )
        summary["image_routing_path"] = payload_summary.get("image_routing_path")

    if summary["effective_source_mode"] is None:
        summary["effective_source_mode"] = (
            trace.get("effective_source_mode")
            or trace.get("normalized_source_mode")
            or trace.get("source_mode")
        )
    if summary["normalized_source_mode"] is None:
        summary["normalized_source_mode"] = trace.get(
            "normalized_source_mode"
        ) or trace.get("source_mode")
    if summary["graph_hit_count"] is None:
        summary["graph_hit_count"] = trace.get("graph_hit_count")
    if summary["image_attachment_count"] is None:
        summary["image_attachment_count"] = trace.get("image_attachment_count")
    if summary["derived_image_context_injected"] is None:
        summary["derived_image_context_injected"] = trace.get(
            "derived_image_context_injected"
        )
    if summary["image_routing_path"] is None:
        summary["image_routing_path"] = trace.get("image_routing_path")

    return {key: value for key, value in summary.items() if value is not None}


def _build_rag_trace_image_routing(
    trace: Dict[str, Any] | None,
    payload_summary: Dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(payload_summary, dict) and not isinstance(trace, dict):
        return None

    source = None
    for candidate in (payload_summary, trace):
        if not isinstance(candidate, dict):
            continue
        if any(
            candidate.get(key) is not None
            for key in (
                "image_routing_path",
                "image_attachment_count",
                "derived_image_context_injected",
            )
        ):
            source = candidate
            break
    if source is None:
        return None

    image_routing_path = source.get("image_routing_path")
    image_attachment_count = source.get("image_attachment_count")
    derived_image_context_injected = source.get("derived_image_context_injected")

    if (
        image_routing_path is None
        and image_attachment_count is None
        and derived_image_context_injected is None
    ):
        return None

    return {
        "image_routing_path": image_routing_path,
        "image_attachment_count": (
            int(image_attachment_count) if image_attachment_count is not None else 0
        ),
        "derived_image_context_injected": bool(
            derived_image_context_injected
            if derived_image_context_injected is not None
            else False
        ),
    }


@router.get("/debug/rag-trace/{thread_id}/latest", tags=["Debug"])
def get_latest_rag_trace(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """
    [DEV ONLY] Get the RAG trace for the last completion in this thread.

    Attempts to read from task events if task_id is tracked,
    falls back to in-memory cache otherwise.
    Returns empty arrays if no trace is available.
    """
    trace: Dict[str, Any] | None = None
    payload_summary: Dict[str, Any] | None = None
    retrieval_summary: Dict[str, Any] | None = None
    effective_policy: dict[str, Any] | None = None
    image_routing: dict[str, Any] | None = None
    trace_available = False
    trace_unavailable_reason: str | None = None
    thread = chatlog_db.get_chat_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread,
    )
    metadata = _fetch_thread_metadata(thread_id)
    profile_debug: Dict[str, Any] = {
        "active_profile_id": None,
        "provider_override": None,
        "model_override": None,
        "injection_hash": None,
        "retrieval_mode": None,
        "model_mode": None,
    }
    trace_source_found = False

    # Try to get trace + profile data from task events if we have a recent task.
    task_id = _thread_latest_task_id(thread_id, metadata)
    completed_payload: dict[str, Any] | None = None
    retrieval_provenance: dict[str, Any] | None = None
    trace_source_evidence = False
    trace_unavailable_reason: str | None = None
    promoted_eval_trace: dict[str, Any] | None = None
    if task_id:
        completed_payload = _get_task_completed_payload(task_id)
        if isinstance(completed_payload, dict):
            trace_unavailable_reason_value = completed_payload.get(
                "trace_unavailable_reason"
            )
            if isinstance(trace_unavailable_reason_value, str):
                trace_unavailable_reason = (
                    trace_unavailable_reason_value.strip() or None
                )
            payload_trace = completed_payload.get("trace")
            if isinstance(payload_trace, dict):
                trace = dict(payload_trace)
                trace_source_found = True
                _rag_traces[thread_id] = trace  # Cache it
                _persist_thread_latest_rag_trace(thread_id, task_id, trace)
            elif trace is None:
                candidate_trace = _thread_trace_entry(
                    metadata,
                    key=DEBUG_RAG_TRACE_CANDIDATE_METADATA_KEY,
                    thread_id=thread_id,
                    task_id=task_id,
                )
                if candidate_trace is not None:
                    trace = candidate_trace
                    trace_source_found = True
                    _rag_traces[thread_id] = trace
                    _persist_thread_latest_rag_trace(
                        thread_id,
                        task_id,
                        trace,
                    )
            payload_summary_value = completed_payload.get("payload_summary")
            if isinstance(payload_summary_value, dict):
                payload_summary = dict(payload_summary_value)
                retrieval_provenance_value = payload_summary.get("retrieval_provenance")
                if isinstance(retrieval_provenance_value, dict):
                    retrieval_provenance = dict(retrieval_provenance_value)
            else:
                retrieval_provenance_value = completed_payload.get(
                    "retrieval_provenance"
                )
                if isinstance(retrieval_provenance_value, dict):
                    retrieval_provenance = dict(retrieval_provenance_value)

            for key in (
                "active_profile_id",
                "provider_override",
                "model_override",
                "injection_hash",
                "retrieval_mode",
                "model_mode",
            ):
                profile_debug[key] = completed_payload.get(key)
            trace_source_evidence = bool(
                isinstance(payload_trace, dict)
                or isinstance(payload_summary_value, dict)
                or isinstance(completed_payload.get("retrieval_provenance"), dict)
            )
            if not trace_source_evidence and not trace_unavailable_reason:
                trace_unavailable_reason = (
                    TraceSnapshotAbsenceReason.TRACE_SNAPSHOT_MISSING.value
                )
    if isinstance(completed_payload, dict):
        payload_summary_value = completed_payload.get("payload_summary")
        if isinstance(payload_summary_value, dict):
            payload_summary = dict(payload_summary_value)
            retrieval_provenance_value = payload_summary.get("retrieval_provenance")
            if isinstance(retrieval_provenance_value, dict):
                retrieval_provenance = dict(retrieval_provenance_value)
        else:
            retrieval_provenance_value = completed_payload.get("retrieval_provenance")

    trace_missing_visibility = not isinstance(trace, dict) or not trace.get(
        "retrieval_policy"
    )
    payload_missing_visibility = not isinstance(payload_summary, dict) or not (
        isinstance(payload_summary, dict)
        and (
            payload_summary.get("retrieval_provenance")
            or payload_summary.get("retrieval_suppression")
            or payload_summary.get("model_selection")
        )
    )
    if trace_missing_visibility or payload_missing_visibility:
        diagnostics_payload = _latest_eval_trace_payload(thread_id)
        if isinstance(diagnostics_payload, dict):
            eval_trace = diagnostics_payload.get("trace")
            eval_payload_summary = diagnostics_payload.get("payload_summary")
            if isinstance(eval_trace, dict):
                trace = _merge_trace_payload(trace, eval_trace)
            if isinstance(eval_payload_summary, dict):
                payload_summary = _merge_trace_payload(
                    payload_summary,
                    eval_payload_summary,
                )
            if isinstance(payload_summary, dict):
                retrieval_provenance_value = payload_summary.get("retrieval_provenance")
                if isinstance(retrieval_provenance_value, dict):
                    retrieval_provenance = dict(retrieval_provenance_value)
            trace_source_evidence = (
                bool(
                    isinstance(eval_trace, dict)
                    or isinstance(eval_payload_summary, dict)
                )
                or trace_source_evidence
            )

    trace_needs_eval_promotion = not isinstance(trace, dict) or any(
        trace.get(key) in (None, "", [], {})
        for key in (
            "retrieval_policy",
            "retrieval_provenance",
            "retrieval_suppression",
            "retrieval_executed",
            "retrieval_absence_reason",
            "image_routing_path",
            "image_routing_absence_reason",
            "model_selection",
        )
    )

    if trace is None or trace_needs_eval_promotion:
        try:
            eval_diagnostics = get_latest_eval_diagnostics(
                chatlog_db,
                thread_id=thread_id,
            )
        except Exception as exc:
            logger.debug(
                "[chat] failed to read eval diagnostics for rag trace: %s",
                exc,
            )
            eval_diagnostics = None
        trace_snapshot = (
            eval_diagnostics.get("trace_snapshot")
            if isinstance(eval_diagnostics, dict)
            else None
        )
        if isinstance(trace_snapshot, dict):
            promoted_eval_trace = _promote_trace_snapshot_contract(
                dict(trace_snapshot.get("trace") or {}),
                payload_summary=(
                    trace_snapshot.get("payload_summary")
                    if isinstance(trace_snapshot.get("payload_summary"), dict)
                    else None
                ),
            )
            payload_summary_value = trace_snapshot.get("payload_summary")
            if isinstance(payload_summary_value, dict):
                if payload_summary is None:
                    payload_summary = dict(payload_summary_value)
                else:
                    merged_payload_summary = dict(payload_summary)
                    for key, value in payload_summary_value.items():
                        if merged_payload_summary.get(key) in (
                            None,
                            "",
                            [],
                            {},
                        ):
                            merged_payload_summary[key] = value
                    payload_summary = merged_payload_summary
                retrieval_provenance_value = payload_summary.get("retrieval_provenance")
                if isinstance(retrieval_provenance_value, dict):
                    retrieval_provenance = dict(retrieval_provenance_value)
            if trace is None:
                trace = dict(promoted_eval_trace)
            else:
                merged_trace = dict(trace)
                for key in (
                    "retrieval_policy",
                    "retrieval_provenance",
                    "retrieval_suppression",
                    "retrieval_executed",
                    "retrieval_absence_reason",
                    "image_routing_path",
                    "image_routing_absence_reason",
                    "model_selection",
                ):
                    current_value = merged_trace.get(key)
                    promoted_value = promoted_eval_trace.get(key)
                    if (
                        current_value in (None, "", [], {})
                        and promoted_value is not None
                    ):
                        merged_trace[key] = promoted_value
                if promoted_eval_trace:
                    merged_trace.pop("trace_unavailable_reason", None)
                trace = merged_trace
            trace_source_found = True
            trace_unavailable_reason = None
            if not task_id:
                task_id = str(trace_snapshot.get("task_id") or "").strip() or None
            if task_id:
                _rag_traces[thread_id] = trace
                _persist_thread_latest_rag_trace(thread_id, task_id, trace)

    if trace is None:
        persisted = _thread_trace_entry(
            metadata,
            key=DEBUG_LATEST_RAG_TRACE_METADATA_KEY,
            thread_id=thread_id,
        )
        if persisted is not None:
            trace_source_evidence = True
            trace = persisted
            trace_source_found = True

    # Fall back to in-memory cache
    if trace is None:
        cached = _rag_traces.get(thread_id)
        if isinstance(cached, dict):
            trace_source_evidence = True
            trace = dict(cached)
            trace_source_found = True

    if trace is not None:
        trace_unavailable_reason = None

    if not trace_source_found:
        trace = {"documents": [], "graph": []}
        trace_unavailable_reason = trace_unavailable_reason or (
            TraceSnapshotAbsenceReason.TRACE_SOURCE_UNAVAILABLE.value
        )
    else:
        if trace is None:
            trace = {}
        trace["documents"] = _sanitize_rag_trace_entries(trace.get("documents"))
        trace["graph"] = _sanitize_rag_trace_entries(trace.get("graph"))
        trace.setdefault("documents", [])
        trace.setdefault("graph", [])
        trace = _promote_trace_snapshot_contract(
            trace,
            payload_summary=payload_summary,
        )

    trace_unavailable_reason = None
    if not trace_source_evidence:
        trace_unavailable_reason = "trace_source_unavailable"

    if payload_summary is not None:
        trace["payload_summary"] = payload_summary
    if retrieval_provenance is not None:
        trace["retrieval_provenance"] = retrieval_provenance
    if payload_summary is not None:
        retrieval_policy = payload_summary.get("retrieval_policy")
        if isinstance(retrieval_policy, dict):
            trace["retrieval_policy"] = retrieval_policy
        retrieval_suppression = payload_summary.get("retrieval_suppression")
        if isinstance(retrieval_suppression, dict):
            trace["retrieval_suppression"] = retrieval_suppression
    if "retrieval_suppression" not in trace and isinstance(completed_payload, dict):
        retrieval_suppression_value = completed_payload.get("retrieval_suppression")
        if isinstance(retrieval_suppression_value, dict):
            trace["retrieval_suppression"] = dict(retrieval_suppression_value)
    if payload_summary is not None:
        trace["image_routing_path"] = payload_summary.get("image_routing_path")
        trace["image_attachment_count"] = payload_summary.get("image_attachment_count")
        trace["derived_image_context_injected"] = payload_summary.get(
            "derived_image_context_injected"
        )
        trace["requested_provider"] = payload_summary.get("requested_provider")
        trace["requested_model"] = payload_summary.get("requested_model")

        model_selection = payload_summary.get("model_selection")
        if isinstance(model_selection, dict):
            trace["model_selection"] = model_selection
        completion_fields = {
            key: payload_summary.get(key)
            for key in (
                "requested_provider",
                "requested_model",
                "attempted_provider",
                "attempted_model",
                "resolved_provider",
                "resolved_model",
                "final_provider",
                "final_model",
                "selection_source",
                "fallback_reason",
                "model_resolution",
            )
            if payload_summary.get(key) is not None
        }
        if completion_fields:
            trace["completion"] = completion_fields
    if trace_unavailable_reason and not trace.get("retrieval_policy"):
        trace["trace_unavailable_reason"] = trace_unavailable_reason
    trace["retrieval_provenance"] = retrieval_provenance

    trace_available = trace_source_found
    if trace_available:
        effective_policy = _build_rag_trace_effective_policy(
            trace,
            payload_summary,
        )
        retrieval_summary = _build_rag_trace_retrieval_summary(
            trace,
            payload_summary,
        )
        image_routing = _build_rag_trace_image_routing(
            trace,
            payload_summary,
        )
    else:
        effective_policy = None
        retrieval_summary = None
        image_routing = None

    trace.setdefault("thread_id", thread_id)
    trace.setdefault("project_id", None)
    trace.setdefault("depth_mode", None)
    trace.setdefault("source_mode", None)
    trace.setdefault("widen_reason", "none")
    trace["trace_available"] = trace_available
    trace["effective_policy"] = effective_policy
    trace["retrieval_summary"] = retrieval_summary
    trace["image_routing"] = image_routing
    if trace_unavailable_reason is not None:
        trace["trace_unavailable_reason"] = trace_unavailable_reason
    elif trace_available:
        trace.pop("trace_unavailable_reason", None)

    if resolve_thread_system_profile and (
        profile_debug["active_profile_id"] is None
        or profile_debug["provider_override"] is None
        or profile_debug["model_override"] is None
    ):
        with_profile = None
        try:
            with_profile = resolve_thread_system_profile(
                thread_id, chatlog_db=chatlog_db
            )
        except Exception:
            with_profile = None
        if with_profile is not None:
            if profile_debug["active_profile_id"] is None:
                profile_debug["active_profile_id"] = (
                    with_profile.active_profile_id or with_profile.profile_id or None
                )
            if profile_debug["provider_override"] is None:
                profile_debug["provider_override"] = with_profile.provider_override
            if profile_debug["model_override"] is None:
                profile_debug["model_override"] = with_profile.model_override
            if profile_debug["model_mode"] is None:
                profile_debug["model_mode"] = with_profile.mode

    trace.update(profile_debug)
    return trace


def _empty_candidate_trace(thread_id: int) -> dict[str, Any]:
    return {
        "thread_id": str(thread_id),
        "request_id": "",
        "candidates": [],
        "selection_strategy": "",
        "created_at": "",
    }


def _empty_graph_write_inspection(thread_id: int) -> dict[str, Any]:
    return {
        "thread_id": thread_id,
        "status": "empty",
        "graph_write_inspection": None,
    }


def _empty_eval_diagnostics(thread_id: int) -> dict[str, Any]:
    return {
        "thread_id": thread_id,
        "trace_snapshot": None,
        "verdicts": [],
        "trace_unavailable_reason": TraceSnapshotAbsenceReason.TRACE_SOURCE_UNAVAILABLE.value,
    }


def _promote_trace_snapshot_contract(
    trace: dict[str, Any],
    *,
    payload_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(trace, dict):
        return {}

    normalized = dict(trace)
    payload_summary = dict(payload_summary or {})
    nested_trace = normalized.get("trace")
    if not isinstance(nested_trace, dict):
        nested_trace = {}

    def _missing_contract_value(value: Any) -> bool:
        return value in (None, "", [], {})

    for key in (
        "retrieval_policy",
        "retrieval_provenance",
        "retrieval_suppression",
        "retrieval_executed",
        "retrieval_absence_reason",
        "image_routing_path",
        "image_routing_absence_reason",
        "model_selection",
    ):
        current_value = normalized.get(key)
        if _missing_contract_value(current_value):
            candidate_value = payload_summary.get(key)
            if not _missing_contract_value(candidate_value):
                normalized[key] = candidate_value
                continue
            candidate_value = nested_trace.get(key)
            if not _missing_contract_value(candidate_value):
                normalized[key] = candidate_value

    if _missing_contract_value(normalized.get("retrieval_policy")) and isinstance(
        normalized.get("effective_policy"), dict
    ):
        normalized["retrieval_policy"] = dict(normalized["effective_policy"])
    if _missing_contract_value(normalized.get("retrieval_provenance")):
        retrieval_provenance = payload_summary.get("retrieval_provenance")
        if isinstance(retrieval_provenance, dict):
            normalized["retrieval_provenance"] = dict(retrieval_provenance)
    if _missing_contract_value(normalized.get("retrieval_suppression")):
        retrieval_suppression = payload_summary.get("retrieval_suppression")
        if isinstance(retrieval_suppression, dict):
            normalized["retrieval_suppression"] = dict(retrieval_suppression)
    if _missing_contract_value(normalized.get("model_selection")):
        model_selection = payload_summary.get("model_selection")
        if isinstance(model_selection, dict):
            normalized["model_selection"] = dict(model_selection)
    if _missing_contract_value(normalized.get("model_selection")):
        model_selection = nested_trace.get("model_selection")
        if isinstance(model_selection, dict):
            normalized["model_selection"] = dict(model_selection)
    return normalized


@router.get("/{thread_id}/debug/candidate-trace/latest", tags=["Debug"])
def get_latest_candidate_trace(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """
    [DEV ONLY] Get the latest candidate trace for this thread.

    Returns an empty diagnostic surface when no candidate trace is available.
    """
    thread = chatlog_db.get_chat_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread,
    )

    trace = _get_latest_candidate_trace(str(thread_id))
    if not trace:
        return _empty_candidate_trace(thread_id)

    candidate_trace = dict(trace)
    candidate_trace.setdefault("thread_id", str(thread_id))
    candidate_trace.setdefault("request_id", "")
    candidate_trace.setdefault("candidates", [])
    candidate_trace.setdefault("selection_strategy", "")
    candidate_trace.setdefault("created_at", "")
    return candidate_trace


@router.get("/{thread_id}/debug/graph-write/latest", tags=["Debug"])
def get_latest_graph_write_inspection_route(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """[DEV ONLY] Get the latest graph-write inspection snapshot for a thread."""
    thread = chatlog_db.get_chat_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread,
    )

    snapshot = _get_latest_graph_write_inspection(thread_id)
    if not snapshot:
        return _empty_graph_write_inspection(thread_id)

    return {
        "thread_id": thread_id,
        "status": "ok",
        "graph_write_inspection": snapshot,
    }


@router.get("/debug/evals/{thread_id}/latest", tags=["Debug"])
def get_latest_eval_diagnostics_route(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """[DEV ONLY] Get the latest persisted eval diagnostics for a thread."""
    thread = chatlog_db.get_chat_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread,
    )

    diagnostics = get_latest_eval_diagnostics(
        chatlog_db,
        thread_id=thread_id,
    )
    if not diagnostics:
        return _empty_eval_diagnostics(thread_id)
    trace_snapshot = diagnostics.get("trace_snapshot")
    if isinstance(trace_snapshot, dict):
        diagnostics = dict(diagnostics)
        diagnostics["trace_snapshot"] = _promote_trace_snapshot_contract(
            trace_snapshot,
            payload_summary=(
                trace_snapshot.get("payload_summary")
                if isinstance(trace_snapshot.get("payload_summary"), dict)
                else None
            ),
        )
    return diagnostics


def _synthesize_retrieval_posture(
    trace: Dict[str, Any],
    payload_summary: Dict[str, Any] | None,
) -> Dict[str, Any] | None:
    """Build a canonical retrieval posture snapshot from legacy trace fields.

    Used as fallback when the completion-service seam has not yet emitted
    payload_summary["retrieval_posture"].  Produces the same shape as the
    canonical snapshot so callers receive a consistent contract.
    """
    if trace is None:
        return None

    source_mode = trace.get("source_mode")
    if not source_mode:
        # No posture evidence in the trace itself
        return None

    widen_reason = str(trace.get("widen_reason") or "none")
    retrieval_override = (
        payload_summary.get("retrieval_override")
        if isinstance(payload_summary, dict)
        else None
    )
    retrieval_override_mode: str | None = None
    if isinstance(retrieval_override, dict):
        retrieval_override_mode = retrieval_override.get("mode")

    return {
        "source_mode": source_mode,
        "boundary_label": source_mode_boundary_label(source_mode),
        "retrieval_override_mode": retrieval_override_mode,
        "widen_reason": widen_reason,
        "conversation_only": source_mode == "conversation",
    }


def _canonical_retrieval_posture_from_completed_payload(
    completed_payload: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(completed_payload, dict):
        return None

    payload_summary = completed_payload.get("payload_summary")
    if isinstance(payload_summary, dict):
        posture = payload_summary.get("retrieval_posture")
        if isinstance(posture, dict):
            return dict(posture)

    trace = completed_payload.get("trace")
    if isinstance(trace, dict):
        return _synthesize_retrieval_posture(
            trace,
            payload_summary if isinstance(payload_summary, dict) else None,
        )
    return None


def _event_payload_from_record(
    event: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(event, dict):
        return None
    payload = event.get("payload")
    if isinstance(payload, dict):
        return payload
    payload = event.get("data")
    if isinstance(payload, dict):
        return payload
    return None


def _retrieval_posture_history_items(
    thread_id: int,
    *,
    limit: int = 5,
) -> list[dict[str, Any]]:
    if limit <= 0:
        return []

    items: list[dict[str, Any]] = []
    last_id = 0
    chunk_limit = max(limit * 20, 100)

    while True:
        try:
            events = event_bus.fetch_events_after(last_id, limit=chunk_limit)
        except Exception as exc:
            logger.debug(
                "[chat.trace] failed to read retrieval posture history thread_id=%s: %s",
                thread_id,
                exc,
            )
            break

        if not events:
            break

        for event in events:
            event_id = _coerce_positive_int(event.get("id"))
            if event_id is not None and event_id > last_id:
                last_id = event_id

            topic = str(event.get("topic") or event.get("type") or "").strip()
            if topic != "task.completed":
                continue

            payload = _event_payload_from_record(event)
            if not isinstance(payload, dict):
                continue

            payload_thread_id = _coerce_positive_int(payload.get("thread_id"))
            if payload_thread_id != thread_id:
                continue

            posture = _canonical_retrieval_posture_from_completed_payload(payload)
            if posture is None:
                continue

            task_ref = str(
                payload.get("task_id") or event.get("task_id") or event.get("id") or ""
            ).strip()
            created_at = (
                event.get("created_at")
                or payload.get("completed_at")
                or payload.get("created_at")
            )
            items.append(
                {
                    "task_id": task_ref or str(event.get("id") or ""),
                    "created_at": created_at,
                    "retrieval_posture": posture,
                }
            )

        if len(events) < chunk_limit:
            break

    if not items:
        return []

    recent_items = items[-limit:]
    recent_items.reverse()
    return recent_items


def get_latest_retrieval_posture(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> Dict[str, Any]:
    """
    [DEV ONLY] Get the latest canonical retrieval posture snapshot for this thread.

    Uses the same latest-trace evidence path as get_latest_rag_trace.
    Returns the posture directly from payload_summary["retrieval_posture"] if
    present, otherwise synthesizes from legacy trace fields.
    Returns an empty-state response when no completed trace evidence exists.
    """
    metadata = _fetch_thread_metadata(thread_id)
    thread = chatlog_db.get_chat_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread,
    )
    task_id = _thread_latest_task_id(thread_id, metadata)

    posture: Dict[str, Any] | None = None

    if task_id:
        completed_payload = _get_task_completed_payload(task_id)
        posture = _canonical_retrieval_posture_from_completed_payload(completed_payload)

    # Empty state when no posture evidence exists
    if posture is None:
        return {
            "thread_id": thread_id,
            "status": "empty",
            "retrieval_posture": None,
        }

    return {
        "thread_id": thread_id,
        "status": "ok",
        "retrieval_posture": posture,
    }


@router.get("/debug/retrieval-posture/{thread_id}/latest", tags=["Debug"])
def get_latest_retrieval_posture_endpoint(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """
    [DEV ONLY] Get the latest canonical retrieval posture snapshot for this thread.

    See get_latest_retrieval_posture for full documentation.
    """
    return get_latest_retrieval_posture(
        thread_id,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


def get_retrieval_posture_history(
    thread_id: int,
    limit: int = 5,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
) -> Dict[str, Any]:
    """
    [DEV ONLY] Get a bounded history of canonical retrieval posture snapshots
    for this thread from completed trace evidence.
    """
    thread = chatlog_db.get_chat_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")

    _require_thread_account_scope(
        thread_id,
        request_user_scope,
        thread=thread,
    )

    items = _retrieval_posture_history_items(thread_id, limit=limit)
    if not items:
        return {
            "thread_id": thread_id,
            "status": "empty",
            "items": [],
        }

    return {
        "thread_id": thread_id,
        "status": "ok",
        "items": items,
    }


@router.get("/{thread_id}/debug/retrieval-posture/history", tags=["Debug"])
def get_retrieval_posture_history_endpoint(
    thread_id: int,
    limit: int = Query(default=5, ge=1, le=20),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """[DEV ONLY] Get posture history for a thread."""
    return get_retrieval_posture_history(
        thread_id,
        limit=limit,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@simple_chat_router.get("/chat/stream")
async def simple_chat_stream(
    prompt: str = Query(..., description="Prompt text"),
    provider: Optional[str] = Query(None),
    model: Optional[str] = Query(None),
    api_key: str = Depends(verify_api_key),
):
    """Simple SSE-style streaming endpoint used by auth/tests.

    It intentionally does **not** depend on any external LLM to keep tests
    deterministic; it just streams the prompt back token-by-token and then
    emits a final `[DONE]` marker.
    """

    async def event_stream() -> AsyncGenerator[str, None]:
        text = f"Echo: {prompt}"
        # Very small artificial tokenization on whitespace
        for token in text.split():
            yield f"data: {token}\n\n"
            # Yield control to the event loop without introducing real delays
            await asyncio.sleep(0)
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


# =========================
# /api/chat/* Canonical Endpoints
# =========================

# These endpoints are the canonical chat API surface; /chat/* remains as a
# legacy alias that delegates to the same handler functions.

api_chat_router = APIRouter(prefix="/api/chat", tags=["Chat"])


# The Command Bus imports OpenAPI operations. Keep these catalog reads on the
# chat API alone, with their wire contract documented for clients.
@api_chat_router.get(
    "/slash-commands/manifest",
    include_in_schema=False,
    dependencies=[Depends(require_api_key), Depends(get_request_user_scope)],
)
def api_chat_slash_command_manifest(response: Response) -> SlashCommandCatalog:
    response.headers["Cache-Control"] = "private, no-store"
    return SLASH_COMMAND_MANIFEST


@api_chat_router.get(
    "/slash-commands/search",
    include_in_schema=False,
    dependencies=[Depends(require_api_key), Depends(get_request_user_scope)],
)
def api_chat_search_slash_commands(
    response: Response,
    q: Annotated[str, Query(max_length=MAX_SEARCH_QUERY_LENGTH)],
    limit: Annotated[int, Query(ge=1, le=MAX_SEARCH_RESULTS)] = 10,
) -> SlashCommandCatalog:
    response.headers["Cache-Control"] = "private, no-store"
    return search_slash_commands(q, limit)


@api_chat_router.post("")
async def api_chat_root(body: ChatRequest, api_key: str = Depends(require_api_key)):
    """Compat alias for POST /api/chat used by legacy frontend helper."""
    return await simple_chat_entrypoint(body, api_key=api_key)


@api_chat_router.post("/threads")
def api_chat_create_thread(
    body: dict = Body(...),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for POST /chat/threads used in tests."""
    return chat_create_thread(
        body,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.get("/threads")
def api_chat_list_threads(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user_id: Optional[str] = Query(default=None),
    project_id: Optional[int] = Query(default=None),
    origin_system: Optional[str] = Query(default=None),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for GET /chat/threads used in tests."""
    return chat_list_threads(
        limit=limit,
        offset=offset,
        user_id=user_id,
        project_id=project_id,
        origin_system=origin_system,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.post("/{thread_id}/messages")
def api_chat_post_message(
    thread_id: int,
    body: Dict[str, Any] = Body(...),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
    request: Request = None,
):
    """Compat alias for POST /chat/{thread_id}/messages used in tests."""
    return chat_post_message(
        thread_id,
        body,
        request=request,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.get("/threads/{thread_id}")
def api_chat_get_thread(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for GET /chat/threads/{thread_id}."""
    return chat_get_thread(
        thread_id,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.get("/threads/{thread_id}/tasks")
def api_chat_list_tasks(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """Compatibility adapter using the canonical durable receipt policy."""
    return chat_list_tasks(
        thread_id,
        api_key=api_key,
        request_user_scope=request_user_scope,
        limit=limit,
        offset=offset,
    )


@api_chat_router.post("/messages")
def api_chat_post_message_create_on_send(
    body: ChatMessageCreateRequest = Body(...),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
    request: Request = None,
):
    """Compat alias for POST /chat/messages used by draft tabs."""
    return chat_post_message_create_on_send(
        body,
        request=request,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.get("/{thread_id}/messages")
def api_chat_list_messages(
    thread_id: int,
    limit: int = 50,
    offset: int = 0,
    before_message_id: int | None = None,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for GET /chat/{thread_id}/messages used in tests."""
    return chat_list_messages(
        thread_id,
        limit,
        offset,
        before_message_id=before_message_id,
        include_fact_evidence=False,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.post("/{thread_id}/complete")
async def api_chat_complete(
    thread_id: int,
    body: ChatCompletionRequest = Body(...),
    request: Request = None,
    api_key: str = Depends(require_api_key),
    request_id: str | None = Header(None, alias="X-Request-ID"),
    inspect_provider_request: bool = Header(
        False, alias="X-Provider-Request-Inspection"
    ),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for POST /chat/{thread_id}/complete used in tests."""
    return await chat_complete(
        thread_id,
        body,
        request=request,
        api_key=api_key,
        request_id=request_id,
        inspect_provider_request=inspect_provider_request,
        request_user_scope=request_user_scope,
    )


@api_chat_router.get("/{thread_id}/profile")
def api_chat_get_thread_profile(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for GET /chat/{thread_id}/profile."""
    state = chat_get_thread_profile(
        thread_id,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )
    try:
        state["lens_selection_available"] = bool(
            command_bus_routes.get_store()._has_db() and resolve_loopback_base()
        )
    except RuntimeError:
        state["lens_selection_available"] = False
    return state


@api_chat_router.patch("/{thread_id}/profile", operation_id="guardian.profile.switch")
def api_chat_switch_thread_profile(
    thread_id: int,
    body: ThreadProfileSwitchRequest = Body(...),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    _ = api_key
    return _switch_thread_profile_payload(
        thread_id,
        body,
        request_user_scope=request_user_scope,
    )


@api_chat_router.get("/debug/rag-trace/{thread_id}/latest", tags=["Debug"])
def api_get_latest_rag_trace(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for GET /chat/debug/rag-trace/{thread_id}/latest."""
    return get_latest_rag_trace(
        thread_id,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.get("/{thread_id}/debug/candidate-trace/latest", tags=["Debug"])
def api_get_latest_candidate_trace(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for GET /chat/{thread_id}/debug/candidate-trace/latest."""
    return get_latest_candidate_trace(
        thread_id,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.get("/{thread_id}/debug/graph-write/latest", tags=["Debug"])
def api_get_latest_graph_write_inspection_route(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for GET /chat/{thread_id}/debug/graph-write/latest."""
    return get_latest_graph_write_inspection_route(
        thread_id,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.get("/debug/retrieval-posture/{thread_id}/latest", tags=["Debug"])
def api_get_latest_retrieval_posture(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for GET /chat/debug/retrieval-posture/{thread_id}/latest."""
    return get_latest_retrieval_posture(
        thread_id,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.get("/debug/evals/{thread_id}/latest", tags=["Debug"])
def api_get_latest_eval_diagnostics_route(
    thread_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for GET /chat/debug/evals/{thread_id}/latest."""
    return get_latest_eval_diagnostics_route(
        thread_id,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.get("/{thread_id}/debug/retrieval-posture/history", tags=["Debug"])
def api_get_retrieval_posture_history(
    thread_id: int,
    limit: int = Query(default=5, ge=1, le=20),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for GET /chat/{thread_id}/debug/retrieval-posture/history."""
    return get_retrieval_posture_history(
        thread_id,
        limit=limit,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.delete("/{thread_id}/messages/{message_id}")
def api_chat_delete_message(
    thread_id: int,
    message_id: int,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for DELETE /chat/{thread_id}/messages/{message_id} used in tests."""
    return chat_delete_message(
        thread_id,
        message_id,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.post("/{thread_id}/branch", response_model=ThreadDTO)
def api_branch_thread(
    thread_id: int,
    body: Optional[ThreadBranchRequest] = Body(default=None),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for POST /chat/{thread_id}/branch used in tests."""
    return branch_thread(
        thread_id,
        body,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.patch("/{thread_id}", response_model=ThreadDTO)
def api_update_thread(
    thread_id: int,
    payload: ThreadUpdate,
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for PATCH /chat/{thread_id} used in tests."""
    return update_thread(
        thread_id,
        payload,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.patch("/threads/{thread_id}")
def api_patch_thread(
    thread_id: int,
    body: Dict[str, object] = Body(...),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for PATCH /chat/threads/{thread_id} used in tests."""
    return patch_thread(
        thread_id,
        body,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.patch("/threads/{thread_id}/config")
def api_patch_thread_config(
    thread_id: int,
    body: ThreadConfigUpdate = Body(...),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for PATCH /chat/threads/{thread_id}/config."""
    return patch_thread_config(
        thread_id,
        body,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.post("/threads/{thread_id}/move")
def api_chat_move_thread(
    thread_id: int,
    body: ThreadMoveRequest = Body(...),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for POST /chat/threads/{thread_id}/move."""
    return chat_move_thread(
        thread_id,
        body,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


@api_chat_router.delete("/threads/{thread_id}")
def api_delete_thread(
    thread_id: int,
    force: bool = Query(False),
    api_key: str = Depends(require_api_key),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Compat alias for DELETE /chat/threads/{thread_id} used in tests."""
    return delete_thread(
        thread_id,
        force,
        api_key=api_key,
        request_user_scope=request_user_scope,
    )


# Capture ownership is stricter than legacy local-thread convenience: a service
# key or X-User-ID alone never supplies an account principal, even in local mode.
def _require_provider_capture_owner(thread_id, principal):
    account_id = str(principal.account_id or "").strip()
    if not account_id or not principal.subject_id:
        raise HTTPException(status_code=401, detail="Authenticated account required")
    thread = _require_thread_account_scope(thread_id, principal)
    if str(thread.get("user_id") or "") != account_id:
        raise HTTPException(status_code=403, detail="Capture ownership denied")
    project_id = _coerce_project_id(thread.get("project_id"))
    if project_id is not None:
        project = _find_project_record(project_id)
        if not project or str(project.get("user_id") or "") != account_id:
            raise HTTPException(
                status_code=403, detail="Capture Project ownership denied"
            )
    return account_id, project_id


def _provider_capture_binding(task_id):
    scope = provider_capture_scope(task_id)
    if scope is None:
        return None
    attempt = get_chat_completion_attempt_by_task_id(chatlog_db, task_id)
    if not attempt or (
        attempt["request_id"] != scope["request_id"]
        or attempt["thread_id"] != scope["thread_id"]
    ):
        return None
    # Revalidate both independent canonical owners and containment. Moves or
    # transfers invalidate old consent rather than granting access to new owners.
    principal = RequestUserScope(
        user_id=scope["account_id"],
        account_id=scope["account_id"],
        subject_id=scope["account_id"],
        multi_user_enabled=True,
    )
    try:
        _, project_id = _require_provider_capture_owner(scope["thread_id"], principal)
    except HTTPException:
        return None
    return scope if project_id == scope["project_id"] else None


@api_chat_router.get("/{thread_id}/debug/provider-requests/{task_id}", tags=["Debug"])
def get_provider_request_captures(
    thread_id: int,
    task_id: str,
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    account_id, project_id = _require_provider_capture_owner(
        thread_id, request_user_scope
    )
    attempt = get_chat_completion_attempt_by_task_id(chatlog_db, task_id)
    if attempt is None or attempt["thread_id"] != thread_id:
        raise HTTPException(status_code=404, detail="Completion attempt not found")
    scope = provider_capture_scope(task_id)
    if scope is not None and (
        scope["account_id"] != account_id
        or scope["project_id"] != project_id
        or scope["request_id"] != attempt["request_id"]
    ):
        raise HTTPException(status_code=403, detail="Capture scope changed")
    payload = read_provider_request_captures(task_id)
    payload.update(
        request_id=attempt["request_id"], task_id=task_id, thread_id=thread_id
    )
    return JSONResponse(
        payload, headers={"Cache-Control": "no-store", "Vary": "Authorization, Cookie"}
    )


@api_chat_router.get("/internal/provider-request-captures/{task_id}", tags=["Debug"])
def provider_request_capture_permit(
    task_id: str,
    _capability: None = Depends(require_service_capability),
):
    # Service capability can check existing consent, never create it or read content.
    return JSONResponse(
        {"enabled": _provider_capture_binding(task_id) is not None},
        headers={"Cache-Control": "no-store"},
    )


@api_chat_router.post("/internal/provider-request-captures/{task_id}", tags=["Debug"])
async def receive_provider_request_capture(
    task_id: str,
    request: Request,
    request_id: str = Query(..., max_length=128),
    attempt_id: str = Query(..., max_length=128),
    dispatch_index: int = Query(..., ge=1, le=17),
    provider: str = Query(..., max_length=32),
    logical_model: str = Query(..., max_length=256),
    byte_size: int = Query(..., ge=0),
    _capability: None = Depends(require_service_capability),
):
    scope = _provider_capture_binding(task_id)
    if scope is None or scope["request_id"] != request_id:
        raise HTTPException(status_code=404, detail="Capture consent unavailable")
    # Bound input before buffering it. Oversized bodies are unavailable in full.
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > PROVIDER_CAPTURE_MAX_BYTES:
            raise HTTPException(status_code=413, detail="Capture body too large")
        body.extend(chunk)
    stored = store_provider_request_capture(
        task_id=task_id,
        request_id=request_id,
        attempt_id=attempt_id,
        dispatch_index=dispatch_index,
        provider=provider,
        logical_model=logical_model,
        body=bytes(body),
        byte_size=byte_size,
    )
    return JSONResponse({"stored": stored}, headers={"Cache-Control": "no-store"})


# ============================================================================
# Account-scoped historical recall (read-only)
# ============================================================================
#
# One bounded capability: retrieve the authenticated account's own historical
# conversation evidence, inside one canonical Project, for an explicit recall
# request. See ``docs/architecture/account-history-recall-contract.md``.
#
# The account identity is derived from authenticated authority only. It is
# never read from a query parameter, a request header, a model-visible tool
# argument, or historical message content.


def _authenticated_account_principal(request: Request) -> RequestUserScope:
    """Bind the account to authenticated authority only.

    A caller-supplied ``X-User-Id`` header never establishes the principal.
    A static operator key binds to the configured local account; it is never
    authority to inspect another account. Missing or ambiguous ownership
    fails closed instead of falling back to a default account.
    """
    authorization = request.headers.get("Authorization")
    cookie = request.cookies.get("gc_session")
    key = request.headers.get("X-API-Key")
    remote = (
        _core_dependencies.is_private_preview()
        or _core_dependencies._auth_mode() == "remote"
    )
    reject_mixed_principal_credentials(
        request,
        enabled=True,
        authorization=authorization,
        gc_session=cookie,
        operator_key_values=(key,) if remote else (),
    )
    if "codexify_hosted_room_session" in request.cookies:
        raise HTTPException(status_code=401, detail="Account authentication required")
    subjects = []
    if cookie:
        subjects.append(resolve_account_session_subject(cookie))
    if authorization:
        if not authorization.lower().startswith("bearer "):
            raise HTTPException(
                status_code=401, detail="Account authentication required"
            )
        # A configured static key is only the existing local-user credential.
        # Every other session selector needs exact account purpose.
        if remote or not _core_dependencies._valid_local_api_key_candidate(
            None, authorization
        ):
            subjects.append(resolve_account_session_subject(authorization[7:].strip()))
    if len(set(subjects)) > 1:
        raise HTTPException(status_code=401, detail="Account session mismatch")
    if (
        not remote
        and subjects
        and _core_dependencies._valid_local_api_key_candidate(key, authorization)
    ):
        # A local static key and an account session name different credential
        # contexts. Do not let header precedence silently select the local user.
        raise HTTPException(
            status_code=400, detail="Conflicting authentication contexts"
        )
    _core_dependencies.require_account_session(
        credential=_core_dependencies.verify_account_session(
            request, key, authorization, cookie
        )
    )
    scope = _core_dependencies.get_request_user_scope(
        request=request,
        x_user_id=None,
        authorization=authorization,
        gc_session=cookie,
    )
    scope = _core_dependencies.get_account_user_scope(
        _account_gate=None, request_user_scope=scope
    )
    if not scope.user_id or (scope.account_id and scope.account_id != scope.user_id):
        raise HTTPException(status_code=401, detail="Account session mismatch")
    if subjects and (scope.subject_id or scope.user_id) != subjects[0]:
        # A fallback to the configured local user cannot impersonate a signed
        # account subject.
        raise HTTPException(status_code=401, detail="Account session mismatch")
    # Static-key local authentication binds to get_single_user_id(), never to
    # X-User-Id, DEBUG, LOCAL_DEV or a client-supplied account field.
    if scope.account_id is None:
        scope = _core_dependencies.RequestUserScope(
            user_id=scope.user_id,
            account_id=scope.user_id,
            subject_id=scope.subject_id,
            multi_user_enabled=scope.multi_user_enabled,
        )
    return scope


@api_chat_router.post("/{thread_id}/lens-selection", include_in_schema=False)
async def api_chat_select_lens(
    thread_id: int,
    body: LensSelectionRequest,
    request: Request,
    principal: RequestUserScope = Depends(_authenticated_account_principal),
):
    """Invoke the governed switch for one deliberate, authenticated selection."""
    thread = _require_thread_account_scope(thread_id, principal)
    account_id = principal.account_id
    if not account_id or thread.get("user_id") != account_id:
        raise HTTPException(status_code=403, detail="Conversation ownership required")
    store = command_bus_routes.get_store()
    if not store._has_db():
        raise HTTPException(status_code=503, detail="Durable Lens receipts unavailable")

    command_id = "op::guardian.profile.switch"
    key = uuid.uuid5(
        uuid.NAMESPACE_URL, f"lens-selection/{account_id}/{body.attempt_id}"
    )
    invocation = InvokeRequest(
        invoke_version="1.0",
        command_id=command_id,
        actor=ActorSpec(kind="human", id=account_id),
        arguments=InvokeArguments(
            path_params={"thread_id": thread_id},
            body={"profile_id": body.profile_id, "canonical_lens_only": True},
        ),
        idempotency_key=str(key),
    )
    outcome = await execute_invoke(
        payload=invocation,
        auth_subject=account_id,
        store=store,
        app=request.app,
        inbound_headers={
            k: v
            for k, v in request.headers.items()
            if k in {"authorization", "cookie", "x-api-key"}
        },
        execution_lane="tools",
        allow_write_execution=True,
    )
    receipt = await command_bus_routes.get_run(
        outcome["run_id"], auth_subject=account_id
    )
    if receipt["command_id"] != command_id:
        raise HTTPException(status_code=503, detail="Lens receipt unavailable")
    status = receipt["status"]
    result = receipt.get("result_json") or {}
    switched = result.get("body") or {}
    if status == "blocked":
        raise HTTPException(status_code=403, detail="Lens selection blocked by policy")
    if status in {"queued", "running"}:
        return JSONResponse(
            {"run_id": receipt["run_id"], "status": status}, status_code=202
        )
    if result.get("status_code") in {403, 404}:
        raise HTTPException(
            status_code=result["status_code"], detail="Owned Lens unavailable"
        )
    if (
        status != "completed"
        or result.get("status_code") != 200
        or not isinstance(switched, dict)
        or switched.get("ok") is not True
        or switched.get("active_profile_id") != body.profile_id
        or not switched.get("active_profile_revision")
    ):
        raise HTTPException(status_code=409, detail="Lens switch did not complete")

    state = chat_get_thread_profile(thread_id, request_user_scope=principal)
    pin = state["profile"]
    applied = (
        state["ok"]
        and pin.get("source") == "persona_profile_revision"
        and pin.get("active_profile_id") == body.profile_id
        and pin.get("active_profile_revision") == switched["active_profile_revision"]
    )
    return {
        "run_id": receipt["run_id"],
        "status": status,
        "applied": applied,
        "profile_id": body.profile_id,
        "revision": switched["active_profile_revision"],
    }


@api_chat_router.get(
    "/projects/{project_id}/history/search",
    operation_id="history.search",
)
def api_chat_search_account_history(
    project_id: int,
    q: str = Query(..., min_length=1, max_length=MAX_QUERY_CHARACTERS),
    start: Optional[str] = Query(default=None, max_length=MAX_DATE_BOUND_CHARACTERS),
    end: Optional[str] = Query(default=None, max_length=MAX_DATE_BOUND_CHARACTERS),
    limit: int = Query(default=MAX_RETURNED_MATCHES, ge=1, le=MAX_RETURNED_MATCHES),
    principal: RequestUserScope = Depends(_authenticated_account_principal),
):
    """Search the authenticated account's native conversation history.

    Read-only. The Project is the only scope the caller may name; the
    account, the thread scope, and every record-read check are resolved
    server-side. The operation never writes, promotes, approves, activates,
    or summarizes anything.
    """
    try:
        start_at = parse_recall_bound(start, is_end=False)
        end_at = parse_recall_bound(end, is_end=True)
    except InvalidAccountHistoryRecallRequest as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None

    database = getattr(_core_dependencies, "chatlog_db", None)
    get_session = _read_only_session_factory(database)
    if not callable(get_session):
        raise HTTPException(
            status_code=503, detail="Canonical history read unavailable"
        )

    route_started = time.monotonic()
    route_stage = "session_setup"
    try:
        with postgres_operation_scope(10), get_session() as session:
            try:
                if session.get_bind().dialect.name == "postgresql":
                    session.connection(execution_options={"postgresql_readonly": True})
                route_stage = "search"
                recall = search_account_history(
                    session,
                    principal=principal,
                    project_id=project_id,
                    query=q,
                    start_at=start_at,
                    end_at=end_at,
                    result_limit=limit,
                )
                route_stage = "session_close"
            except Exception:
                # A deadline may have closed the socket. Do not let a failed
                # rollback during session close mask the original failure.
                try:
                    if session.get_bind().dialect.name == "postgresql":
                        session.invalidate()
                except Exception:
                    pass
                raise
    except InvalidAccountHistoryRecallRequest as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except AccountHistoryRecallAccessDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except AccountHistoryRecallUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except PostgresOperationTimeout:
        logger.warning(
            "history route failure status=%s failure_kind=deadline duration_ms=%d",
            route_stage,
            int((time.monotonic() - route_started) * 1000),
        )
        raise HTTPException(
            status_code=503, detail="History deadline exceeded."
        ) from None
    except HTTPException:
        raise
    except Exception:
        logger.error(
            "history route failure status=%s failure_kind=unexpected duration_ms=%d",
            route_stage,
            int((time.monotonic() - route_started) * 1000),
        )
        raise HTTPException(
            status_code=503, detail="Canonical history read unavailable"
        ) from None

    return {"ok": True, **recall.to_payload()}
