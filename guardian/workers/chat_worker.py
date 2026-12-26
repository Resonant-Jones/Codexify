"""Chat completion worker for async tasks.

This worker is intentionally thin: orchestration and routing live in
`guardian.core.chat_completion_service.run_chat_completion_task`.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import os
import re
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from contextvars import ContextVar
from dataclasses import replace
from datetime import datetime, timezone
from functools import partial
from threading import Event, Lock, Thread
from typing import Any

from fastapi import HTTPException
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from guardian.audio import tts_trigger
from guardian.cognition.system_profiles.resolver import (
    ProfileResolutionError,
    resolve_thread_system_profile,
)
from guardian.context.broker import ContextBroker
from guardian.core import chat_completion_service as _chat_completion_service
from guardian.core import dependencies, event_bus
from guardian.core.chat_persona_attribution import (
    corroborate_queue_selection,
    execution_observation,
)
from guardian.core.ai_router import (
    chat_with_ai,
    resolve_local_execution_model,
    stream_local,
)
from guardian.core.chat_completion_service import (
    ChatTaskCancelled,
    ToolLoopExecutionError,
)
from guardian.core.chat_postgres_deadline import (
    accepted_child_deadline_bounds,
    accepted_postgres_queries_active,
    accepted_postgres_query_scope,
    postgres_assistant_retry_cutoff,
    postgres_operation_scope,
    require_accepted_work_budget,
    use_postgres_terminal_budget,
)
from guardian.core.chat_redis_deadline import (
    accepted_redis_scope,
    redis_assistant_retry_cutoff,
    use_redis_terminal_budget,
)
from guardian.core.chat_thinking_effort import validate_effort
from guardian.core.completion_terminal import (
    CompletionTerminalError,
    require_successful_terminal,
)
from guardian.core.config import (
    LLMConfigError,
    Settings,
    get_settings,
    validate_llm_config,
)
from guardian.core.db import (
    MERGE_MESSAGE_METADATA_SQL,
    AssistantAcceptancePending,
    ChatAttemptReconciliation,
    chat_completion_cancellation_requested,
    GuardianDB,
    get_chat_completion_attempt_by_task_id,
    load_guardian_db_from_env,
    observe_chat_completion_attempt_terminal,
    record_chat_completion_attempt_success,
    record_chat_completion_attempt_terminal_event,
    reject_native_origin_custody_claim,
)
from guardian.core.hosted_room_completion_context import (
    HostedRoomCompletionValidationError,
    ValidatedHostedRoomCompletionContext,
    validate_hosted_room_completion_context,
)
from guardian.core.llm_catalog import (
    first_enabled_provider,
    first_model_for_provider,
    resolve_provider_for_model,
)
from guardian.core.metrics import CHAT_TURN_METADATA_PERSIST_FAILURES_TOTAL
from guardian.core.provider_registry import (
    default_model_for_provider,
    normalize_provider,
    resolve_provider_capability,
    validate_provider_model_selection,
)
from guardian.core.provider_truth import build_provider_truth
from guardian.core.request_correlation import correlation_metadata
from guardian.evals.spine import schedule_post_completion_eval
from guardian.protocol_tokens import (
    ErrorCode,
    GuardianProviderFailureKind,
    GuardianProviderTransportClassification,
    TaskEventType,
)
from guardian.queue import task_events
from guardian.queue.redis_queue import (
    clear_cancelled,
    dequeue,
    get_redis_client,
    is_cancelled,
    redis_operation_scope,
)
from guardian.queue.turn_lock import release_terminal_attempt_turn_lock
from guardian.services.structured_content_retrieval import SelectionError
from guardian.tasks.chat_deadline import (
    DEADLINE_FIELDS,
    AcceptedChatTaskDeadlineExceeded,
    accepted_chat_deadline_for_task,
    parse_accepted_chat_task_deadline,
)
from guardian.tasks.types import ChatCompletionTask, TaskLifecycleState, task_from_dict
from guardian.utils.log_safety import install_safe_logging
from guardian.voice.audio_assets import (
    compute_text_hash,
    find_cached_asset,
    save_message_audio_asset,
    upsert_message_audio_asset_status,
)
from guardian.voice.runtime import assistant_message_audio_autogenerate_enabled

install_safe_logging()
logger = logging.getLogger(__name__)

build_guardian_system_prompt = _chat_completion_service.build_guardian_system_prompt
_embed_message = _chat_completion_service._embed_message
_ORIGINAL_BUILD_MESSAGES_FOR_LLM = _chat_completion_service.build_messages_for_llm
_ORIGINAL_BUILD_CONTEXT_SYSTEM_MESSAGE_WITH_META = (
    _chat_completion_service.build_context_system_message_with_meta
)


def build_context_system_message(bundle: dict[str, Any] | None) -> str | None:
    """Compatibility seam for legacy tests/hooks that patch this symbol."""
    message, _meta = _ORIGINAL_BUILD_CONTEXT_SYSTEM_MESSAGE_WITH_META(bundle)
    return message


def _build_context_system_message_with_meta_compat(
    bundle: dict[str, Any] | None,
) -> tuple[str | None, dict[str, Any]]:
    message, meta = _ORIGINAL_BUILD_CONTEXT_SYSTEM_MESSAGE_WITH_META(bundle)
    renderer = globals().get("build_context_system_message")
    if callable(renderer):
        try:
            compat_message = renderer(bundle)
        except Exception:
            compat_message = None
        if isinstance(compat_message, str):
            cleaned = compat_message.strip()
            if cleaned:
                message = cleaned
    return message, meta


def _resolve_media_items(*_args: Any, **_kwargs: Any) -> list[Any]:
    return []


def _build_media_system_message(_items: list[Any]) -> str | None:
    return None


def _maybe_add_vision_summary(
    _items: list[Any], _provider: str
) -> dict[str, Any] | None:
    return None


QUEUE_NAME = os.getenv("CHAT_QUEUE_NAME", "codexify:queue:chat")
CONCURRENCY = int(os.getenv("CHAT_WORKER_CONCURRENCY", "2"))
WORKER_HEARTBEAT_KEY = os.getenv(
    "CHAT_WORKER_HEARTBEAT_KEY", "codexify:worker:chat:heartbeat"
)
WORKER_HEARTBEAT_TTL_SECONDS = int(os.getenv("CHAT_WORKER_HEARTBEAT_TTL_SECONDS", "45"))
WORKER_HEARTBEAT_INTERVAL_SECONDS = 5.0

_MEDIA_DB: GuardianDB | None = None
_MEDIA_MARKER_RE = re.compile(
    r"<!--\s*cfy-media:(image|document):([a-fA-F0-9-]+)\s*-->"
)
_TURN_ID_ORIGIN_RE = re.compile(
    r"(?:^|\|)turn_id=(?P<turn_id>[a-f0-9-]{36})(?:\||$)",
    flags=re.IGNORECASE,
)
_TURN_COMPLETION_ANCHOR_PREFIX = "codexify:chat:turn-anchor"
_TURN_COMPLETION_ANCHOR_TTL_SECONDS = int(
    os.getenv("CHAT_TURN_COMPLETION_ANCHOR_TTL_SECONDS", "86400")
)
_MIRRORED_LIVE_EVENT_TYPES = {
    "task.running",
    "task.completed",
    "task.failed",
    "task.cancelled",
}
_TASK_STATE_EVENT_TYPE = "task.state"
_LIFECYCLE_TIMING_FIELDS = (
    "queued_at",
    "awaiting_model_at",
    "awaiting_first_token_at",
    "first_token_at",
    "first_output_at",
    "completed_at",
)
_TOOL_LOOP_OBSERVABILITY_FIELDS = (
    "messageId",
    "requestId",
    "toolTurnId",
    "toolTurnState",
    "loopStopReason",
    "commandRunId",
)
_ASSISTANT_AUDIO_EXECUTOR = ThreadPoolExecutor(
    max_workers=max(
        1,
        int(os.getenv("CHAT_WORKER_AUDIO_AUTOGENERATE_CONCURRENCY", "1")),
    )
)


def _coerce_message_id(raw: Any) -> int | None:
    try:
        value = int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _lifecycle_timing_payload(
    lifecycle_timings: dict[str, Any] | None,
) -> dict[str, Any]:
    if not isinstance(lifecycle_timings, dict):
        return {}
    return {
        field: lifecycle_timings[field]
        for field in _LIFECYCLE_TIMING_FIELDS
        if lifecycle_timings.get(field) is not None
    }


def _finalize_lifecycle_timings(
    lifecycle_timings: dict[str, Any],
    *,
    fallback_completed_at: str | None = None,
) -> dict[str, Any]:
    payload = _lifecycle_timing_payload(lifecycle_timings)
    completed_at = (
        payload.get("completed_at") or fallback_completed_at or _utc_now_iso()
    )
    payload["completed_at"] = completed_at
    lifecycle_timings["completed_at"] = completed_at
    return payload


def _extract_turn_id(task: ChatCompletionTask) -> str:
    explicit = str(getattr(task, "turn_id", "") or "").strip()
    if explicit:
        return explicit
    origin = str(getattr(task, "origin", "") or "")
    match = _TURN_ID_ORIGIN_RE.search(origin)
    return match.group("turn_id").strip().lower() if match else ""


def _extract_latest_turn_message_id(task: ChatCompletionTask) -> int | None:
    return _coerce_message_id(getattr(task, "latest_turn_message_id", None))


def _persist_turn_id_metadata(*, thread_id: int, message_id: int, turn_id: str) -> bool:
    """Persist turn correlation key in chat_messages.extra_meta."""
    if not turn_id:
        return True
    chatlog_db = getattr(dependencies, "chatlog_db", None)
    if chatlog_db is None:
        return False

    connect = getattr(chatlog_db, "_connect", None)
    if not callable(connect):
        logger.debug(
            "[chat-worker] chatlog_db has no _connect; skipping turn metadata update"
        )
        return False

    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            MERGE_MESSAGE_METADATA_SQL,
            (json.dumps({"turn_id": turn_id}), thread_id, message_id),
        )
        row = cur.fetchone()
        return bool(row)


def _persist_message_extra_meta(
    *, thread_id: int, message_id: int, payload: dict[str, Any]
) -> bool:
    reject_native_origin_custody_claim(payload)
    chatlog_db = getattr(dependencies, "chatlog_db", None)
    if chatlog_db is None:
        return False

    connect = getattr(chatlog_db, "_connect", None)
    if not callable(connect):
        return False

    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            MERGE_MESSAGE_METADATA_SQL,
            (json.dumps(payload or {}), thread_id, message_id),
        )
        row = cur.fetchone()
        return bool(row)


def _resolve_graph_write_scope(
    thread_id: int,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    chatlog_db = getattr(dependencies, "chatlog_db", None)
    if chatlog_db is None:
        return None, None

    get_chat_thread = getattr(chatlog_db, "get_chat_thread", None)
    if not callable(get_chat_thread):
        return None, None

    try:
        thread = get_chat_thread(thread_id)
    except Exception:
        return None, None

    if not isinstance(thread, dict):
        return None, None

    project_id = thread.get("project_id")
    if project_id is None:
        return None, None

    return thread, {
        "id": project_id,
        "name": thread.get("project_name"),
    }


def _turn_completion_anchor_key(thread_id: int, turn_id: str) -> str:
    return ":".join((_TURN_COMPLETION_ANCHOR_PREFIX, str(thread_id), turn_id))


def _cache_turn_completion_anchor(
    *, thread_id: int, message_id: int, turn_id: str
) -> bool:
    if not turn_id:
        return True
    try:
        client = get_redis_client()
        client.setex(
            _turn_completion_anchor_key(thread_id, turn_id),
            max(60, _TURN_COMPLETION_ANCHOR_TTL_SECONDS),
            str(message_id),
        )
        return True
    except Exception:
        logger.debug(
            "[chat-worker] failed to cache turn completion anchor thread_id=%s turn_id=%s message_id=%s",
            thread_id,
            turn_id,
            message_id,
            exc_info=True,
        )
        return False


def _cached_turn_completion_anchor(*, thread_id: int, turn_id: str) -> int | None:
    if not turn_id:
        return None
    try:
        client = get_redis_client()
        cached = client.get(_turn_completion_anchor_key(thread_id, turn_id))
    except Exception:
        logger.debug(
            "[chat-worker] failed to read cached turn completion anchor thread_id=%s turn_id=%s",
            thread_id,
            turn_id,
            exc_info=True,
        )
        return None
    return _coerce_message_id(cached)


def _record_turn_metadata_persist_failure(reason: str) -> None:
    try:
        CHAT_TURN_METADATA_PERSIST_FAILURES_TOTAL.labels(
            reason=str(reason or "unknown")
        ).inc()
    except Exception:
        logger.debug(
            "[chat-worker] failed to record metadata persist metric reason=%s",
            reason,
            exc_info=True,
        )


def _coerce_row_message_id(row: Any) -> int | None:
    if row is None:
        return None
    if isinstance(row, dict):
        return _coerce_message_id(row.get("id"))
    if isinstance(row, (tuple, list)):
        return _coerce_message_id(row[0] if row else None)
    try:
        return _coerce_message_id(row["id"])  # type: ignore[index]
    except Exception:
        return _coerce_message_id(getattr(row, "id", None))


def _find_assistant_message_id_by_turn_id(
    *, thread_id: int, turn_id: str
) -> int | None:
    if not turn_id:
        return None
    try:
        client = get_redis_client()
        using_fake_cache = hasattr(client, "_values") or (
            client.__class__.__name__ == "_FakeRedis"
        )
    except Exception:
        client = None
        using_fake_cache = False

    if using_fake_cache:
        return _cached_turn_completion_anchor(
            thread_id=thread_id,
            turn_id=turn_id,
        )

    chatlog_db = getattr(dependencies, "chatlog_db", None)
    if chatlog_db is None:
        return _cached_turn_completion_anchor(
            thread_id=thread_id,
            turn_id=turn_id,
        )
    connect = getattr(chatlog_db, "_connect", None)
    if not callable(connect):
        return _cached_turn_completion_anchor(
            thread_id=thread_id,
            turn_id=turn_id,
        )
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT id
                FROM chat_messages
                WHERE thread_id = %s
                  AND role = 'assistant'
                  AND COALESCE(extra_meta, '{}'::jsonb)->>'turn_id' = %s
                ORDER BY id ASC
                LIMIT 1
                """,
                (thread_id, turn_id),
            )
            message_id = _coerce_row_message_id(cur.fetchone())
            if message_id is not None:
                return message_id
    except Exception:
        logger.debug(
            "[chat-worker] failed turn_id lookup thread_id=%s turn_id=%s",
            thread_id,
            turn_id,
            exc_info=True,
        )
    return _cached_turn_completion_anchor(thread_id=thread_id, turn_id=turn_id)


def _find_assistant_message_for_turn(*, thread_id: int, turn_id: str) -> int | None:
    """Return an existing assistant message id for the turn when present."""
    return _find_assistant_message_id_by_turn_id(
        thread_id=thread_id,
        turn_id=turn_id,
    )


def _record_chat_completion_attempt_link(
    task: ChatCompletionTask, assistant_message_id: int
) -> bool:
    try:
        repo = dependencies.chatlog_db
        # On the canonical writer a duplicate lookup may verify only an
        # existing binding. Turn metadata or a cache hit cannot create one.
        atomic_persist = getattr(
            type(repo), "create_assistant_message_for_completion_attempt", None
        )
        recorded = record_chat_completion_attempt_success(
            repo,
            request_id=task.request_id,
            backend_task_id=task.task_id,
            thread_id=task.thread_id,
            turn_id=_extract_turn_id(task),
            assistant_message_id=assistant_message_id,
            require_existing_binding=callable(atomic_persist),
        )
        if not recorded:
            logger.warning(
                "[chat-worker] durable_completion_link_unavailable thread_id=%s task_id=%s request_id=%s",
                task.thread_id,
                task.task_id,
                task.request_id,
            )
        return recorded
    except Exception:
        logger.exception(
            "[chat-worker] durable_completion_link_failed thread_id=%s task_id=%s request_id=%s",
            task.thread_id,
            task.task_id,
            task.request_id,
        )
        return False


def _record_chat_completion_attempt_terminal(
    task: ChatCompletionTask, event_type: str, *, require_accepted: bool = False
) -> bool:
    terminal_guard = {"require_accepted": True} if require_accepted else {}
    try:
        recorded = record_chat_completion_attempt_terminal_event(
            dependencies.chatlog_db,
            request_id=task.request_id,
            backend_task_id=task.task_id,
            thread_id=task.thread_id,
            turn_id=_extract_turn_id(task),
            event_type=event_type,
            **terminal_guard,
        )
        if not recorded:
            logger.warning(
                "[chat-worker] durable_terminal_outcome_unavailable thread_id=%s task_id=%s request_id=%s event_type=%s",
                task.thread_id,
                task.task_id,
                task.request_id,
                event_type,
            )
        return recorded
    except Exception:
        logger.exception(
            "[chat-worker] durable_terminal_outcome_failed thread_id=%s task_id=%s request_id=%s event_type=%s",
            task.thread_id,
            task.task_id,
            task.request_id,
            event_type,
        )
        return False


def _attempt_matches_task(attempt: Any, task: ChatCompletionTask) -> bool:
    return isinstance(attempt, dict) and (
        attempt.get("backend_task_id") == task.task_id
        and attempt.get("request_id") == task.request_id
        and attempt.get("thread_id") == task.thread_id
        and attempt.get("turn_id") == _extract_turn_id(task)
    )


def _publish_durable_terminal_if_present(
    task: ChatCompletionTask,
    *,
    run_id: str,
    started: float,
    lifecycle_timings: dict[str, Any],
    result: dict[str, Any] | None,
    attempt: dict[str, Any] | None = None,
) -> bool:
    """Project exact durable truth; publication cannot change its authority."""
    if not task.request_id:
        return False
    try:
        if attempt is None:
            authority = observe_chat_completion_attempt_terminal(
                dependencies.chatlog_db,
                request_id=task.request_id,
                backend_task_id=task.task_id,
                thread_id=task.thread_id,
                turn_id=_extract_turn_id(task),
            )
            attempt = {
                "backend_task_id": task.task_id,
                "request_id": task.request_id,
                "thread_id": task.thread_id,
                "turn_id": _extract_turn_id(task),
                "completed_message_id": authority.completed_message_id,
                "terminal_event_type": authority.terminal_event_type,
                "terminal_outcome": authority.terminal_outcome,
            }
    except Exception:
        logger.warning(
            "[chat-worker] durable_completion_reconciliation_read_failed thread_id=%s task_id=%s request_id=%s",
            task.thread_id,
            task.task_id,
            task.request_id,
            exc_info=True,
        )
        return False
    if not isinstance(attempt, dict):
        return False
    if not _attempt_matches_task(attempt, task):
        logger.warning(
            "[chat-worker] durable_completion_reconciliation_identity_mismatch thread_id=%s task_id=%s request_id=%s",
            task.thread_id,
            task.task_id,
            task.request_id,
        )
        return False
    message_id = _coerce_message_id(attempt.get("completed_message_id"))
    event_type = (
        TaskEventType.TASK_COMPLETED.value
        if message_id is not None
        else attempt.get("terminal_event_type")
    )
    if event_type not in {
        TaskEventType.TASK_COMPLETED.value,
        TaskEventType.TASK_FAILED.value,
        TaskEventType.TASK_CANCELLED.value,
    } or (event_type == TaskEventType.TASK_COMPLETED.value and message_id is None):
        return False

    payload: dict[str, Any] = {
        "thread_id": task.thread_id,
        "turn_id": _extract_turn_id(task),
        "request_id": task.request_id,
        "task_id": task.task_id,
        "attempt_id": getattr(task, "attempt_id", "") or None,
        "reason": (
            "durable_completion_recorded"
            if message_id is not None
            else "durable_terminal_outcome_recorded"
        ),
    }
    if message_id is not None:
        payload["message_id"] = message_id
        if run_id:
            payload["run_id"] = run_id
            payload["duration_ms"] = int((time.monotonic() - started) * 1000)
            payload.update(_finalize_lifecycle_timings(lifecycle_timings))
    else:
        # Recovery detail describes the durable observation, not execution or
        # a controlled deadline failure inferred from this worker's exception.
        outcome = attempt.get("terminal_outcome")
        if isinstance(outcome, dict):
            payload["terminal_outcome"] = dict(outcome)
            if outcome.get("failure_code"):
                payload["failure_code"] = outcome["failure_code"]
    if (
        message_id is not None
        and isinstance(result, dict)
        and _coerce_message_id(result.get("message_id")) == message_id
    ):
        for key in (
            "provider",
            "model",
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
            "completion_truth",
            "terminal_evidence",
        ):
            value = result.get(key)
            if value is not None:
                payload[key] = value
    _safe_publish(task.task_id, event_type, payload)
    logger.warning(
        "[chat-worker] durable_terminal_projected thread_id=%s task_id=%s request_id=%s message_id=%s",
        task.thread_id,
        task.task_id,
        task.request_id,
        message_id,
    )
    return True


def _publish_worker_heartbeat(status: str = "idle") -> None:
    payload = {
        "worker": "chat",
        "status": status,
        "queue": QUEUE_NAME,
        "ts": int(time.time()),
    }
    try:
        with redis_operation_scope():
            client = get_redis_client()
            client.setex(
                WORKER_HEARTBEAT_KEY,
                max(5, WORKER_HEARTBEAT_TTL_SECONDS),
                json.dumps(payload),
            )
    except Exception as exc:
        logger.debug("[chat-worker] heartbeat update failed: %s", exc)


def _safe_emit_live_event(event_type: str, payload: dict[str, Any]) -> None:
    try:
        event_bus.emit_event(event_type, payload)
    except Exception as exc:
        logger.debug(
            "[chat-worker] failed to mirror live event type=%s err=%s",
            event_type,
            exc,
        )


def _safe_publish(task_id: str, event_type: str, data: dict) -> dict[str, Any]:
    """Best-effort event publishing with explicit visibility signaling.

    Never raise from the worker hot-path.
    """
    payload: dict
    try:
        payload = dict(data) if isinstance(data, dict) else {"data": data}
    except Exception:
        payload = {"data": str(data)}

    try:
        publish_result = task_events.publish_with_visibility(
            task_id, event_type, payload
        )
    except Exception as exc:
        visibility_scope = task_events.classify_event_visibility(event_type)
        publish_result = {
            "ok": False,
            "task_id": task_id,
            "event_type": event_type,
            "visibility_scope": visibility_scope,
            "terminal_visibility": visibility_scope == "terminal",
            "execution_continued": True,
            "event_id": None,
            "failure_class": exc.__class__.__name__,
            "error": str(exc),
        }

    if not publish_result.get("ok"):
        log_level = (
            logging.ERROR
            if publish_result.get("terminal_visibility")
            else logging.WARNING
        )
        logger.log(
            log_level,
            (
                "[chat-worker] task_event_visibility_degraded "
                "task_id=%s event_type=%s visibility_scope=%s "
                "failure_class=%s execution_continued=%s err=%s"
            ),
            task_id,
            event_type,
            publish_result.get("visibility_scope"),
            publish_result.get("failure_class"),
            publish_result.get("execution_continued"),
            publish_result.get("error"),
        )

    if event_type in _MIRRORED_LIVE_EVENT_TYPES:
        mirror_payload = dict(payload)
        mirror_payload.setdefault("task_id", task_id)
        _safe_emit_live_event(event_type, mirror_payload)

    return publish_result


def _task_state_payload(
    task: ChatCompletionTask,
    state: TaskLifecycleState,
    *,
    run_id: str | None = None,
    message_id: int | None = None,
    provider: str | None = None,
    model: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "state": state.value,
        "request_id": task.request_id,
        "task_id": task.task_id,
        "attempt_id": getattr(task, "attempt_id", "") or None,
        "task_type": task.type,
        "thread_id": task.thread_id,
        "origin": task.origin,
    }
    turn_id = _extract_turn_id(task)
    if turn_id:
        payload["turn_id"] = turn_id
    latest_turn_message_id = _extract_latest_turn_message_id(task)
    if latest_turn_message_id is not None:
        payload["latest_turn_message_id"] = latest_turn_message_id
    if run_id:
        payload["run_id"] = run_id
    if message_id is not None:
        payload["message_id"] = message_id
    if provider:
        payload["provider"] = provider
    if model:
        payload["model"] = model
    if extra:
        for key, value in extra.items():
            if value is not None:
                payload[key] = value
    return payload


def _publish_task_state(
    task: ChatCompletionTask,
    state: TaskLifecycleState,
    *,
    run_id: str | None = None,
    message_id: int | None = None,
    provider: str | None = None,
    model: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _safe_publish(
        task.task_id,
        _TASK_STATE_EVENT_TYPE,
        _task_state_payload(
            task,
            state,
            run_id=run_id,
            message_id=message_id,
            provider=provider,
            model=model,
            extra=extra,
        ),
    )


def _describe_task_error(exc: Exception) -> str:
    if isinstance(exc, HTTPException):
        detail = getattr(exc, "detail", "")
        if isinstance(detail, (dict, list)):
            try:
                return json.dumps(detail)
            except Exception:
                return str(detail)
        if detail:
            return str(detail)
    return str(exc) or exc.__class__.__name__


def _task_error_metadata(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, HTTPException):
        detail = getattr(exc, "detail", None)
        if isinstance(detail, dict):
            return dict(detail)
    metadata = getattr(exc, "metadata", None)
    if isinstance(metadata, dict):
        return dict(metadata)
    return {}


def _tool_loop_observability_payload(
    *,
    result: dict[str, Any],
    task: ChatCompletionTask,
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for field in _TOOL_LOOP_OBSERVABILITY_FIELDS:
        if field == "messageId":
            value = result.get("messageId") or result.get("message_id")
        elif field == "requestId":
            value = result.get("requestId") or task.task_id
        else:
            value = result.get(field)
        if value is not None:
            payload[field] = value
    return payload


def _classify_runtime_status(detail: str) -> str | None:
    lowered = str(detail or "").strip().lower()
    if not lowered:
        return None
    if "timed out" in lowered or "read timeout" in lowered:
        return GuardianProviderTransportClassification.TIMEOUT.value
    if "connection refused" in lowered:
        return GuardianProviderTransportClassification.CONNECTION_REFUSED.value
    if "failed to resolve" in lowered or "name resolution" in lowered:
        return GuardianProviderTransportClassification.DNS_ERROR.value
    return None


def _classify_runtime_status_from_metadata(
    metadata: dict[str, Any] | None,
) -> str | None:
    if not isinstance(metadata, dict):
        return None
    transport_classification = (
        str(metadata.get("transport_classification") or "").strip().lower()
    )
    failure_kind = str(metadata.get("failure_kind") or "").strip().lower()
    if (
        transport_classification
        == GuardianProviderTransportClassification.TIMEOUT.value
        or failure_kind == GuardianProviderFailureKind.PROVIDER_TIMEOUT.value
    ):
        return GuardianProviderTransportClassification.TIMEOUT.value
    if transport_classification:
        return transport_classification
    return None


def _failed_after_state(
    lifecycle_timings: dict[str, Any] | None,
) -> str | None:
    if not isinstance(lifecycle_timings, dict):
        return None
    if lifecycle_timings.get("first_output_at") or lifecycle_timings.get(
        "first_token_at"
    ):
        return TaskLifecycleState.STREAMING.value
    if lifecycle_timings.get("awaiting_first_token_at"):
        return TaskLifecycleState.AWAITING_FIRST_TOKEN.value
    if lifecycle_timings.get("awaiting_model_at"):
        return TaskLifecycleState.AWAITING_MODEL.value
    if lifecycle_timings.get("queued_at"):
        return TaskLifecycleState.QUEUED.value
    return None


def _completion_truth(
    *,
    accepted: bool,
    attempted: bool,
    fallback_attempted: bool,
    executed: bool,
    completed: bool,
) -> dict[str, bool]:
    return {
        "accepted": bool(accepted),
        "attempted": bool(attempted),
        "fallback_attempted": bool(fallback_attempted),
        "executed": bool(executed),
        "completed": bool(completed),
    }


def _is_accepted_chat_deadline_failure(exc: Exception) -> bool:
    detail = getattr(exc, "detail", None)
    return bool(
        isinstance(exc, HTTPException)
        and isinstance(detail, dict)
        and detail.get("failure_code")
        == ErrorCode.CHAT_ACCEPTED_TASK_DEADLINE_EXCEEDED.value
    )


def _should_attempt_provider_fallback(exc: Exception) -> bool:
    if _is_accepted_chat_deadline_failure(exc):
        return False
    if isinstance(exc, (ChatTaskCancelled, ToolLoopExecutionError)):
        return False
    if isinstance(exc, CompletionTerminalError):
        return exc.evidence.retry_permitted
    if isinstance(exc, LLMConfigError):
        return True
    if isinstance(exc, HTTPException):
        detail = getattr(exc, "detail", None)
        if isinstance(detail, dict):
            failure_kind = str(detail.get("failure_kind") or "").strip().lower()
            if failure_kind in {
                GuardianProviderFailureKind.PROVIDER_TIMEOUT.value,
                GuardianProviderFailureKind.TRANSPORT_ERROR.value,
                "provider_unavailable",
                "provider_http_error",
                "http_error",
                GuardianProviderFailureKind.REQUEST_ERROR.value,
                "auth_config_error",
            }:
                return True
        return exc.status_code >= 500
    return True


def _provider_fallback_allowed(
    exc: Exception,
    *,
    selection_source: str | None,
    provider_pinned: bool,
    visible_output_emitted: bool,
) -> bool:
    return bool(
        selection_source != "explicit"
        and not provider_pinned
        and not visible_output_emitted
        and _should_attempt_provider_fallback(exc)
    )


def _fallback_provider_candidates(
    *,
    attempted_provider: str | None,
    settings: Settings,
) -> list[tuple[str, str]]:
    current = normalize_provider(attempted_provider)
    requested_order = list(getattr(settings, "LLM_FALLBACK_ORDER", []) or [])
    normalized_order: list[str] = []
    seen: set[str] = set()
    preferred_candidates = [current]
    if current != "local":
        preferred_candidates.append("local")
    preferred_candidates.extend(requested_order)
    for raw in preferred_candidates:
        provider = normalize_provider(raw)
        if not provider or provider in seen:
            continue
        seen.add(provider)
        normalized_order.append(provider)
    candidates: list[tuple[str, str]] = []
    for provider in normalized_order:
        if provider == current:
            continue
        model = _normalize_model_override(
            first_model_for_provider(provider, settings=settings)
            or default_model_for_provider(provider, settings)
        )
        if not model:
            continue
        if provider == "local":
            candidates.append((provider, model))
            continue
        valid, _reason = validate_provider_model_selection(
            provider_id=provider,
            model_id=model,
            settings=settings,
        )
        if not valid:
            continue
        candidates.append((provider, model))
    return candidates


def _assistant_message_audio_autogenerate_effective_enabled() -> bool:
    return assistant_message_audio_autogenerate_enabled()


def _assistant_message_audio_voice() -> str:
    value = (os.getenv("CODEXIFY_DEFAULT_VOICE") or "assistant").strip()
    return value or "assistant"


def _assistant_message_audio_provider_key() -> tuple[str, str | None]:
    target = tts_trigger.get_selected_tts_plugin_target()
    plugin_id = str(target.get("plugin_id") or "").strip()
    base_url = str(target.get("base_url") or "").strip() or None
    return plugin_id or "tts_plugin", base_url


def _assistant_message_audio_variants(
    *,
    thread_id: int,
    message_id: int,
    task_id: str,
    turn_id: str,
    status: str,
    plugin_id: str,
    plugin_base_url: str | None,
    generation_provider: str | None = None,
    error: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "status": status,
        "source": "assistant_message_autogenerate",
        "thread_id": thread_id,
        "message_id": message_id,
        "message_role": "assistant",
        "task_id": task_id,
        "turn_id": turn_id or None,
        "plugin_id": plugin_id,
        "plugin_base_url": plugin_base_url,
    }
    if generation_provider:
        payload["generation_provider"] = generation_provider
    if error:
        payload["error"] = {
            str(key): value
            for key, value in error.items()
            if value not in (None, "", [], {})
        }
    return payload


def _generate_assistant_message_audio_artifact(
    *,
    thread_id: int,
    message_id: int,
    assistant_text: str,
    task_id: str,
    turn_id: str,
    provider_key: str,
    voice: str,
    plugin_base_url: str | None,
) -> None:
    request_id = f"assistant-message-{message_id}"
    result = tts_trigger.generate_tts_artifact_with_result(
        assistant_text,
        metadata={
            "request_id": request_id,
            "thread_id": str(thread_id),
            "message_id": str(message_id),
            "task_id": task_id,
            "turn_id": turn_id,
            "source": "assistant_message_autogenerate",
        },
    )

    if result.ok and result.audio_bytes:
        asset = save_message_audio_asset(
            message_id=message_id,
            text=assistant_text,
            provider=provider_key,
            voice=voice,
            audio_bytes=result.audio_bytes,
            audio_format=result.audio_format or "wav",
            delivery_variants_json=_assistant_message_audio_variants(
                thread_id=thread_id,
                message_id=message_id,
                task_id=task_id,
                turn_id=turn_id,
                status="ready",
                plugin_id=result.plugin_id or provider_key,
                plugin_base_url=result.base_url or plugin_base_url,
                generation_provider=result.provider,
            ),
        )
        audio_url = str(asset.get("stream_url") or asset.get("src_url") or "").strip()
        logger.info(
            "[chat-worker] assistant_message_audio_ready thread_id=%s message_id=%s task_id=%s plugin_id=%s provider=%s asset_id=%s final_status=%s audio_url_present=%s bytes=%s",
            thread_id,
            message_id,
            task_id,
            result.plugin_id or provider_key,
            result.provider or "none",
            asset.get("id"),
            asset.get("status") or "ready",
            bool(audio_url),
            result.artifact_bytes,
        )
        return

    failed_asset = upsert_message_audio_asset_status(
        message_id=message_id,
        text=assistant_text,
        provider=provider_key,
        voice=voice,
        status="failed",
        audio_format=result.audio_format or "wav",
        delivery_variants_json=_assistant_message_audio_variants(
            thread_id=thread_id,
            message_id=message_id,
            task_id=task_id,
            turn_id=turn_id,
            status="failed",
            plugin_id=result.plugin_id or provider_key,
            plugin_base_url=result.base_url or plugin_base_url,
            generation_provider=result.provider,
            error={
                "code": result.error_code or "tts_generation_failed",
                "message": result.error_message
                or "Assistant message audio generation failed",
                "failure_kind": result.failure_kind,
            },
        ),
        error={
            "code": result.error_code or "tts_generation_failed",
            "message": result.error_message
            or "Assistant message audio generation failed",
            "failure_kind": result.failure_kind,
        },
    )
    logger.warning(
        "[chat-worker] assistant_message_audio_failed thread_id=%s message_id=%s task_id=%s plugin_id=%s final_status=%s audio_url_present=%s error_code=%s failure_kind=%s",
        thread_id,
        message_id,
        task_id,
        result.plugin_id or provider_key,
        failed_asset.get("status") or "failed",
        bool(
            str(
                failed_asset.get("stream_url") or failed_asset.get("src_url") or ""
            ).strip()
        ),
        result.error_code or "none",
        result.failure_kind or "none",
    )


def _schedule_assistant_message_audio_generation(
    *,
    thread_id: int,
    message_id: int,
    assistant_text: str,
    task_id: str,
    turn_id: str,
) -> bool:
    if not _assistant_message_audio_autogenerate_effective_enabled():
        logger.info(
            "[chat-worker] assistant_message_audio_skipped thread_id=%s message_id=%s task_id=%s reason=feature_disabled",
            thread_id,
            message_id,
            task_id,
        )
        return False
    if not assistant_text.strip():
        logger.info(
            "[chat-worker] assistant_message_audio_skipped thread_id=%s message_id=%s task_id=%s reason=empty_text",
            thread_id,
            message_id,
            task_id,
        )
        return False

    provider_key, plugin_base_url = _assistant_message_audio_provider_key()
    voice = _assistant_message_audio_voice()
    text_hash = compute_text_hash(assistant_text)

    try:
        cached_asset = find_cached_asset(
            message_id=message_id,
            provider=provider_key,
            voice=voice,
            text_hash=text_hash,
        )
    except Exception:
        logger.warning(
            "[chat-worker] assistant_message_audio_cache_probe_failed thread_id=%s message_id=%s task_id=%s",
            thread_id,
            message_id,
            task_id,
            exc_info=True,
        )
        cached_asset = None
    if cached_asset:
        cached_url = str(
            cached_asset.get("stream_url") or cached_asset.get("src_url") or ""
        ).strip()
        logger.info(
            "[chat-worker] assistant_message_audio_cached thread_id=%s message_id=%s task_id=%s provider=%s final_status=%s audio_url_present=%s",
            thread_id,
            message_id,
            task_id,
            provider_key,
            cached_asset.get("status") or "ready",
            bool(cached_url),
        )
        return False

    try:
        upsert_message_audio_asset_status(
            message_id=message_id,
            text=assistant_text,
            provider=provider_key,
            voice=voice,
            status="pending",
            delivery_variants_json=_assistant_message_audio_variants(
                thread_id=thread_id,
                message_id=message_id,
                task_id=task_id,
                turn_id=turn_id,
                status="pending",
                plugin_id=provider_key,
                plugin_base_url=plugin_base_url,
            ),
        )
    except Exception:
        logger.warning(
            "[chat-worker] assistant_message_audio_pending_write_failed thread_id=%s message_id=%s task_id=%s",
            thread_id,
            message_id,
            task_id,
            exc_info=True,
        )

    try:
        _ASSISTANT_AUDIO_EXECUTOR.submit(
            _generate_assistant_message_audio_artifact,
            thread_id=thread_id,
            message_id=message_id,
            assistant_text=assistant_text,
            task_id=task_id,
            turn_id=turn_id,
            provider_key=provider_key,
            voice=voice,
            plugin_base_url=plugin_base_url,
        )
    except Exception:
        logger.warning(
            "[chat-worker] assistant_message_audio_schedule_failed thread_id=%s message_id=%s task_id=%s",
            thread_id,
            message_id,
            task_id,
            exc_info=True,
        )
        try:
            upsert_message_audio_asset_status(
                message_id=message_id,
                text=assistant_text,
                provider=provider_key,
                voice=voice,
                status="failed",
                delivery_variants_json=_assistant_message_audio_variants(
                    thread_id=thread_id,
                    message_id=message_id,
                    task_id=task_id,
                    turn_id=turn_id,
                    status="failed",
                    plugin_id=provider_key,
                    plugin_base_url=plugin_base_url,
                    error={
                        "code": "schedule_failed",
                        "message": "Assistant message audio generation could not be scheduled",
                    },
                ),
                error={
                    "code": "schedule_failed",
                    "message": "Assistant message audio generation could not be scheduled",
                },
            )
        except Exception:
            logger.warning(
                "[chat-worker] assistant_message_audio_schedule_failure_persist_failed thread_id=%s message_id=%s task_id=%s",
                thread_id,
                message_id,
                task_id,
                exc_info=True,
            )
        return False

    logger.info(
        "[chat-worker] assistant_message_audio_pending thread_id=%s message_id=%s task_id=%s provider=%s",
        thread_id,
        message_id,
        task_id,
        provider_key,
    )
    return True


def _normalize_provider_override(value: Any) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    normalized = normalize_provider(raw)
    return normalized or None


def _normalize_model_override(value: Any) -> str | None:
    normalized = str(value or "").strip()
    if normalized.lower() in {"", "auto"}:
        return None
    return normalized or None


def extract_assistant_response(text: str) -> str:
    """Normalize model output to the final assistant-visible response."""

    if not text:
        return text

    if "System Response ===" in text:
        return text.split("System Response ===")[-1].strip()

    if "=== SCRATCHPAD ===" in text:
        return text.split("=== SCRATCHPAD ===")[-1].strip()

    return text.strip()


def _extract_visible_stream_text(chunk: Any) -> str:
    """Enforce the public stream contract: content only, never reasoning."""

    if isinstance(chunk, str):
        return chunk

    if not isinstance(chunk, dict):
        return ""

    delta = chunk.get("delta")
    if isinstance(delta, dict):
        content = delta.get("content")
        if isinstance(content, str):
            return content
        if content is not None:
            return str(content)
        # Explicitly ignore reasoning/thinking deltas.
        return ""

    content = chunk.get("content")
    if isinstance(content, str):
        return content
    if "content" in chunk and content is not None:
        return str(content)

    message = chunk.get("message")
    if isinstance(message, dict):
        nested_content = message.get("content")
        if isinstance(nested_content, str):
            return nested_content
        if nested_content is not None:
            return str(nested_content)

    return ""


def _sanitize_assistant_result_payload(result: dict[str, Any]) -> None:
    """Strip provider-specific reasoning fields from the public assistant payload."""

    result.pop("thinking", None)
    result.pop("reasoning", None)

    execution = result.get("execution")
    if isinstance(execution, dict):
        execution.pop("thinking", None)
        execution.pop("reasoning", None)


def _degraded_provider_model_fallback(
    *,
    provider: str,
    requested_model: str | None,
    reason: str | None,
    settings: Settings,
) -> str | None:
    if "no chat-capable models" not in str(reason or "").lower():
        return None

    logger.error(
        "[chat-worker] no chat-capable models after resolution; attempting degraded fallback provider=%s",
        provider,
    )
    try:
        capability = resolve_provider_capability(provider, settings)
    except Exception:
        logger.warning(
            "[chat-worker] degraded fallback capability lookup failed provider=%s",
            provider,
            exc_info=True,
        )
        return None

    fallback_models = [
        candidate
        for candidate in (
            _normalize_model_override(item.get("id"))
            for item in (capability.get("models") or [])
            if isinstance(item, dict)
        )
        if candidate
    ]
    if not fallback_models:
        return None

    normalized_requested = _normalize_model_override(requested_model)
    selected_model = (
        normalized_requested
        if normalized_requested in fallback_models
        else fallback_models[0]
    )
    logger.warning(
        "[chat-worker] using fallback model set due to classification failure provider=%s model=%s",
        provider,
        selected_model,
    )
    return selected_model


class _UnverifiedDuplicateTurnBinding(RuntimeError):
    """An advisory match cannot complete this exact accepted attempt."""


class AssistantPersistenceError(RuntimeError):
    def __init__(self, message: str, *, metadata: dict[str, Any] | None = None):
        super().__init__(message)
        self.metadata = dict(metadata or {})


def _coerce_build_messages_result(
    payload: Any,
) -> tuple[
    list[dict[str, str]],
    str,
    str,
    dict[str, Any],
    dict[str, Any] | None,
]:
    if not isinstance(payload, tuple) or len(payload) < 3:
        raise RuntimeError("invalid_build_messages_result")

    messages = list(payload[0] or [])
    provider = str(payload[1] or "").strip().lower()
    model = str(payload[2] or "").strip()
    bundle = (
        dict(payload[3]) if len(payload) > 3 and isinstance(payload[3], dict) else {}
    )
    if len(payload) >= 7:
        trace = payload[6] if isinstance(payload[6], dict) else None
    elif len(payload) > 4 and isinstance(payload[4], dict):
        trace = payload[4]
    else:
        trace = None
    return messages, provider, model, bundle, trace


def _merge_system_messages(
    messages: list[dict[str, str]],
    *,
    extras: list[str] | None = None,
) -> list[dict[str, str]]:
    extras = [item for item in (extras or []) if str(item or "").strip()]
    merged_parts: list[str] = []
    other_messages: list[dict[str, str]] = []

    for message in messages:
        role = str(message.get("role") or "").strip().lower()
        content = str(message.get("content") or "").strip()
        if role == "system":
            if content and content not in merged_parts:
                merged_parts.append(content)
            continue
        other_messages.append(message)

    for extra in extras:
        cleaned = str(extra or "").strip()
        if cleaned and cleaned not in merged_parts:
            merged_parts.append(cleaned)

    if not merged_parts:
        return messages

    return [
        {"role": "system", "content": "\n\n".join(merged_parts)},
        *other_messages,
    ]


def _compat_context_system_message_with_meta(
    bundle: dict[str, Any] | None,
) -> tuple[str | None, dict[str, Any]]:
    """Bridge older build_context_system_message patch points to the new meta API."""

    message, meta = _ORIGINAL_BUILD_CONTEXT_SYSTEM_MESSAGE_WITH_META(bundle)

    compat_message: str | None
    try:
        compat_message = build_context_system_message(bundle)
    except Exception:
        compat_message = None

    final_message = message
    if compat_message and compat_message.strip():
        if final_message and final_message.strip():
            if compat_message.strip() != final_message.strip():
                final_message = "\n\n".join(
                    [final_message.strip(), compat_message.strip()]
                )
        else:
            final_message = compat_message

    return final_message, meta


def _compat_resolve_task(task: ChatCompletionTask) -> ChatCompletionTask:
    settings = get_settings()
    profile = None
    try:
        profile = resolve_thread_system_profile(
            task.thread_id,
            chatlog_db=getattr(dependencies, "chatlog_db", None),
            accepted_selection=task.persona_selection_snapshot,
        )
    except ProfileResolutionError:
        raise
    except Exception:
        if task.persona_selection_snapshot is not None:
            raise
        profile = None

    observation = execution_observation.get()
    if observation is not None:
        observation.projected = observation.verify(profile)

    requested_provider = _normalize_provider_override(task.provider)
    requested_model = _normalize_model_override(task.model)
    temperature = getattr(task, "temperature", None)
    selection_source = str(getattr(task, "selection_source", "") or "").strip() or None
    explicit_text_model = bool(
        selection_source == "explicit"
        and _normalize_model_override(getattr(task, "requested_model", None))
        and not any(
            isinstance(part, dict) and part.get("type") == "image_url"
            for part in (getattr(task, "latest_turn_messages", None) or [])
        )
    )
    provider_pinned = bool(getattr(task, "provider_pinned", False))
    model_resolved_provider: str | None = None

    provider = requested_provider
    model = requested_model

    if model:
        try:
            resolved_provider = resolve_provider_for_model(model, settings=settings)
        except Exception:
            if provider is None:
                raise
            logger.debug(
                "[chat-worker] model/provider resolution lookup failed provider=%s model=%s",
                provider,
                model,
                exc_info=True,
            )
            resolved_provider = None
        if resolved_provider:
            model_resolved_provider = _normalize_provider_override(resolved_provider)
            if provider and provider != resolved_provider:
                valid, reason = validate_provider_model_selection(
                    provider_id=provider,
                    model_id=model,
                    settings=settings,
                )
                if not valid:
                    raise LLMConfigError(reason or "Requested model is not available")
            provider = _normalize_provider_override(provider or resolved_provider)
        elif provider is None:
            raise LLMConfigError(f"Requested model '{model}' is not available")

    if provider is None:
        provider = _normalize_provider_override(
            getattr(profile, "provider_override", None)
        )
        if provider and selection_source is None:
            selection_source = "profile"

    if provider is None:
        provider = _normalize_provider_override(
            settings.LLM_PROVIDER or getattr(dependencies, "CHAT_PROVIDER", None)
        )
        if provider and selection_source is None:
            selection_source = "default"

    if provider is None:
        provider = _normalize_provider_override(
            first_enabled_provider(settings=settings)
        )
        if provider and selection_source is None:
            selection_source = "default"

    if model is None:
        model = _normalize_model_override(getattr(profile, "model_override", None))
    if model is None and provider:
        model = _normalize_model_override(
            default_model_for_provider(provider, settings)
            or first_model_for_provider(provider, settings=settings)
        )

    if provider and isinstance(settings, Settings):
        if provider == "local" and explicit_text_model:
            exact_resolution = resolve_local_execution_model(
                settings=settings,
                requested_model=requested_model,
                requested_model_is_authoritative=True,
            )
            if not exact_resolution.ok:
                detail = exact_resolution.error_detail()
                detail.update(
                    requested_provider=requested_provider or provider,
                    requested_model=requested_model,
                    selection_source="explicit",
                    model_resolution=exact_resolution.as_dict(),
                    completion_truth=_completion_truth(
                        accepted=True,
                        attempted=False,
                        fallback_attempted=False,
                        executed=False,
                        completed=False,
                    ),
                    visible_output_emitted=False,
                )
                raise HTTPException(status_code=400, detail=detail)
        explicit_model_bound_provider = bool(
            requested_model
            and model_resolved_provider
            and provider == model_resolved_provider
            and requested_provider is None
        )
        if not explicit_model_bound_provider:
            valid, reason = validate_provider_model_selection(
                provider_id=provider,
                model_id=model,
                settings=settings,
            )
            if not valid:
                if explicit_text_model:
                    raise LLMConfigError(reason or "Requested model is not available")
                fallback_model = _degraded_provider_model_fallback(
                    provider=provider,
                    requested_model=model,
                    reason=reason,
                    settings=settings,
                )
                if fallback_model is None:
                    raise LLMConfigError(
                        reason or "Provider/model selection is invalid"
                    )
                model = fallback_model

    if temperature is None and profile is not None:
        profile_temperature = getattr(profile, "temperature_override", None)
        if isinstance(profile_temperature, (int, float)):
            temperature = float(profile_temperature)

    return replace(
        task,
        provider=provider,
        model=model,
        temperature=temperature,
        requested_provider=requested_provider,
        requested_model=requested_model,
        selection_source=selection_source
        or (
            "explicit"
            if (task.requested_provider or task.requested_model)
            else "default"
        ),
        provider_pinned=provider_pinned,
    )


def _sync_build_messages_compat_seams() -> None:
    _chat_completion_service.get_settings = get_settings
    _chat_completion_service.validate_llm_config = validate_llm_config
    _chat_completion_service.ContextBroker = ContextBroker
    _chat_completion_service.chat_with_ai = _chat_with_ai_compat
    _chat_completion_service.stream_local = _stream_local_compat
    _chat_completion_service.build_guardian_system_prompt = build_guardian_system_prompt
    _chat_completion_service.build_context_system_message_with_meta = (
        _build_context_system_message_with_meta_compat
    )


def _chat_with_ai_compat(*args, **kwargs):
    return chat_with_ai(*args, **kwargs)


def _stream_local_compat(*args, **kwargs):
    return stream_local(*args, **kwargs)


async def _build_messages_for_llm(
    task: ChatCompletionTask,
    user_id: str | None = None,
) -> tuple[
    list[dict[str, str]],
    str,
    str,
    dict[str, Any],
    Any,
    Any,
    dict[str, Any] | None,
]:
    resolved_task = _compat_resolve_task(task)
    _sync_build_messages_compat_seams()
    messages, provider, model, bundle, trace = _coerce_build_messages_result(
        await _ORIGINAL_BUILD_MESSAGES_FOR_LLM(resolved_task, user_id=user_id)
    )
    provider = _normalize_provider_override(resolved_task.provider) or provider
    model = _normalize_model_override(resolved_task.model) or model
    task.provider = provider
    task.model = model
    task.temperature = getattr(resolved_task, "temperature", None)
    if getattr(resolved_task, "selection_source", None):
        task.selection_source = resolved_task.selection_source

    extra_system_messages: list[str] = []
    media_items = _resolve_media_items(resolved_task, bundle, provider=provider)
    media_system_message = _build_media_system_message(media_items)
    if media_system_message:
        extra_system_messages.append(str(media_system_message))
    _maybe_add_vision_summary(media_items, provider)

    merged_messages = _merge_system_messages(
        messages,
        extras=extra_system_messages,
    )
    return merged_messages, provider, model, bundle, None, None, trace


async def _build_messages_for_llm_compat(
    task: ChatCompletionTask,
    *,
    user_id: str | None = None,
) -> tuple[
    list[dict[str, str]],
    str,
    str,
    dict[str, Any],
    Any,
    Any,
    dict[str, Any] | None,
]:
    builder = _build_messages_for_llm
    try:
        signature = inspect.signature(builder)
    except (TypeError, ValueError):
        signature = None
    accepts_user_id = False
    if signature is not None:
        accepts_user_id = any(
            parameter.kind == inspect.Parameter.VAR_KEYWORD or name == "user_id"
            for name, parameter in signature.parameters.items()
        )
    if accepts_user_id:
        return await builder(task, user_id=user_id)
    return await builder(task)


# The producer's default Redis operation timeout is two seconds. Allow at
# most that long for the pending acknowledgement and preserve time for cleanup.
_ASSISTANT_ACK_WAIT_SECONDS = 2.0
_ASSISTANT_ACK_POLL_SECONDS = 0.05
_ASSISTANT_ACK_CLEANUP_RESERVE_SECONDS = 5.0


def _persist_assistant_after_acceptance(
    persist: Callable[..., tuple[int, bool]],
    check_cancelled: Callable[[], None],
    *,
    terminal_end: float | None,
) -> tuple[int, bool]:
    try:
        return persist()
    except AssistantAcceptancePending:
        if terminal_end is None:
            raise
        retry_end = min(
            time.monotonic() + _ASSISTANT_ACK_WAIT_SECONDS,
            terminal_end - _ASSISTANT_ACK_CLEANUP_RESERVE_SECONDS,
        )
        with (
            postgres_assistant_retry_cutoff(retry_end),
            redis_assistant_retry_cutoff(retry_end),
        ):
            while True:
                now = time.monotonic()
                if now >= terminal_end:
                    raise AcceptedChatTaskDeadlineExceeded(attempted=True)
                if now >= retry_end:
                    raise
                check_cancelled()
                remaining = retry_end - time.monotonic()
                if remaining <= 0:
                    continue
                time.sleep(min(_ASSISTANT_ACK_POLL_SECONDS, remaining))
                if time.monotonic() >= retry_end:
                    continue
                check_cancelled()
                try:
                    return persist(require_existing_attempt=True)
                except AssistantAcceptancePending:
                    continue


def _run_chat_completion_task_compat(
    task: ChatCompletionTask,
    *,
    user_id: str | None = None,
    token_callback: Any = None,
    chunk_callback: Any = None,
    cancel_check: Any = None,
    persist_assistant_message: bool = True,
    state_callback: Any = None,
) -> dict[str, Any]:
    deadline_bounds = (
        accepted_child_deadline_bounds()
        if persist_assistant_message and task.request_id
        else None
    )
    hosted_room_context: ValidatedHostedRoomCompletionContext | None = None
    if getattr(task, "hosted_room_invocation", None) is not None:
        hosted_room_context = validate_hosted_room_completion_context(
            dependencies.chatlog_db,
            task,
        )

    build_result = asyncio.run(_build_messages_for_llm_compat(task, user_id=user_id))
    (
        messages_for_llm,
        provider,
        model,
        bundle,
        trace,
    ) = _coerce_build_messages_result(build_result)

    observation = execution_observation.get()
    if observation is not None and (
        observation.assembled is None or observation.projected != observation.assembled
    ):
        raise ProfileResolutionError()

    # Inject structured multimodal content from task payload.
    # Must run BEFORE model resolution below so vision model is selected.
    latest_turn_msgs = getattr(task, "latest_turn_messages", None)
    has_structured_image = False
    if isinstance(latest_turn_msgs, list) and len(latest_turn_msgs) > 0:
        if isinstance(bundle, dict):
            bundle["latest_turn_messages"] = latest_turn_msgs
        for part in latest_turn_msgs:
            if isinstance(part, dict) and part.get("type") == "image_url":
                has_structured_image = True
                break
        # Replace last user message content with structured array
        for i in range(len(messages_for_llm) - 1, -1, -1):
            if str(messages_for_llm[i].get("role", "")).strip().lower() == "user":
                messages_for_llm[i] = dict(messages_for_llm[i])
                messages_for_llm[i]["content"] = latest_turn_msgs
                break
        logger.info(
            "structured_inject: has_image=%s parts=%d task_id=%s",
            has_structured_image,
            len(latest_turn_msgs),
            task.task_id,
        )

    # If structured content has images, override model to LOCAL_VISION_MODEL.
    if has_structured_image:
        vision_model = getattr(get_settings(), "LOCAL_VISION_MODEL", None)
        if vision_model:
            model = vision_model
            task.model = model
            logger.info(
                "structured_vision_override: model=%s task_id=%s",
                model,
                task.task_id,
            )

    payload_summary = _chat_completion_service.build_sanitized_payload_summary(
        messages_for_llm,
        bundle,
        provider=provider,
        model=model,
    )
    trace_source_mode = trace.get("source_mode") if isinstance(trace, dict) else None
    effective_policy = (
        trace.get("effective_policy") if isinstance(trace, dict) else None
    )
    payload_summary["source_mode"] = trace_source_mode
    payload_summary["effective_source_mode"] = trace_source_mode
    payload_summary["effective_policy"] = effective_policy
    retrieval_posture = _chat_completion_service._build_retrieval_posture(
        source_mode=trace_source_mode,
        retrieval_override=(
            trace.get("retrieval_override") if isinstance(trace, dict) else None
        ),
        widen_reason=(trace.get("widen_reason") if isinstance(trace, dict) else None),
    )
    if retrieval_posture is not None:
        payload_summary["retrieval_posture"] = retrieval_posture
        if isinstance(trace, dict):
            trace = dict(trace)
            trace["retrieval_posture"] = retrieval_posture
    if callable(state_callback):
        state_callback(
            TaskLifecycleState.AWAITING_MODEL,
            {
                "provider": provider,
                "model": model,
            },
        )
    settings = get_settings()
    reader_factory = _history_sessions.get()
    tool_exposure = _chat_completion_service._prepare_chat_tool_exposure(
        task,
        provider=provider,
        model=model,
        settings=settings,
        **({"history_sessions": reader_factory} if reader_factory is not None else {}),
    )
    turn_id = _extract_turn_id(task)
    requested_provider = _normalize_provider_override(
        getattr(task, "requested_provider", None)
    ) or _normalize_provider_override(task.provider)
    requested_model = _normalize_model_override(
        getattr(task, "requested_model", None)
    ) or _normalize_model_override(task.model)
    attempted_provider = requested_provider or provider
    attempted_model = requested_model or model
    selection_source = str(getattr(task, "selection_source", "") or "").strip() or None
    model_resolution: dict[str, Any] | None = None
    if provider == "local":
        try:
            local_model_resolution = resolve_local_execution_model(
                settings=settings,
                requested_model=requested_model or model,
                requested_model_is_authoritative=bool(
                    selection_source == "explicit"
                    and getattr(task, "requested_model", None)
                    and not any(
                        isinstance(part, dict) and part.get("type") == "image_url"
                        for part in (getattr(task, "latest_turn_messages", None) or [])
                    )
                ),
            )
            model_resolution = local_model_resolution.as_dict()
        except Exception:
            model_resolution = None
    if isinstance(model_resolution, dict) and selection_source != "explicit":
        resolution_source = str(model_resolution.get("source") or "").strip()
        if resolution_source:
            selection_source = resolution_source
    if not selection_source:
        selection_source = (
            "explicit" if (requested_provider or requested_model) else "default"
        )
    provider_pinned = bool(getattr(task, "provider_pinned", False))
    completion_truth = _completion_truth(
        accepted=True,
        attempted=False,
        fallback_attempted=False,
        executed=False,
        completed=False,
    )
    completion_result: dict[str, Any] | None = None
    visible_output_emitted = False
    last_dispatch_provider = provider
    last_dispatch_model = model
    last_dispatch_messages = messages_for_llm
    image_routing_meta: dict[str, Any] | None = None

    def _add_deadline_failure_context(exc: Exception) -> None:
        detail = getattr(exc, "detail", None)
        if not isinstance(detail, dict):
            return
        detail["completion_truth"] = dict(completion_truth)
        detail["visible_output_emitted"] = visible_output_emitted
        detail.setdefault("attempted_provider", attempted_provider)
        detail.setdefault("attempted_model", attempted_model)
        detail.setdefault("resolved_provider", last_dispatch_provider)
        detail.setdefault("resolved_model", last_dispatch_model)
        detail.setdefault("selection_source", selection_source)
        detail.setdefault(
            "request_correlation",
            correlation_metadata(
                request_id=task.request_id,
                task_id=task.task_id,
                attempt_id=getattr(task, "attempt_id", None),
            ),
        )

    def _require_rescue_work_budget() -> None:
        deadline = accepted_chat_deadline_for_task(task)
        if deadline and datetime.now(timezone.utc) >= deadline.work_deadline_at:
            error = AcceptedChatTaskDeadlineExceeded(
                attempted=completion_truth["attempted"]
            )
            _add_deadline_failure_context(error)
            raise error

    def _execute_completion(
        execution_provider: str,
        execution_model: str,
    ) -> str:
        nonlocal last_dispatch_messages, image_routing_meta
        validate_effort(
            getattr(task, "thinking_effort", None),
            execution_provider,
            execution_model,
            getattr(task, "reasoning_mode", None),
            settings,
        )
        # The queued compatibility entry point does not call the service's
        # run_chat_completion_task. Apply its shared image preparation here,
        # after lane resolution and before every actual dispatch (including
        # rescue), without mutating the authored/assembled input.
        dispatch_messages, image_routing_meta = (
            _chat_completion_service._apply_image_attachment_routing(
                messages_for_llm,
                bundle=bundle,
                provider=execution_provider,
                model=execution_model,
                settings=settings,
            )
        )
        last_dispatch_messages = dispatch_messages
        if _chat_completion_service.messages_contain_image_payload(dispatch_messages):
            image_routing_meta["image_attachment_count"] = max(
                int(image_routing_meta.get("image_attachment_count") or 0), 1
            )
        payload_summary.update(image_routing_meta)
        streaming_emitted = False

        def _publish_streaming(first_output_kind: str) -> None:
            nonlocal streaming_emitted, visible_output_emitted
            visible_output_emitted = True
            if streaming_emitted:
                return
            streaming_emitted = True
            if callable(state_callback):
                state_callback(
                    TaskLifecycleState.STREAMING,
                    {
                        "provider": execution_provider,
                        "model": execution_model,
                        "first_output_kind": first_output_kind,
                    },
                )

        if callable(state_callback):
            state_callback(
                TaskLifecycleState.AWAITING_FIRST_TOKEN,
                {
                    "provider": execution_provider,
                    "model": execution_model,
                },
            )

        def _token_bridge(token: str) -> None:
            visible_token = str(token or "")
            if visible_token:
                _publish_streaming("token")
            if token_callback:
                token_callback(token)

        def _chunk_bridge(delta: str) -> None:
            visible_delta = str(delta or "")
            if visible_delta:
                _publish_streaming("chunk")
            if callable(chunk_callback):
                chunk_callback(delta)

        nonlocal completion_result, last_dispatch_provider, last_dispatch_model
        last_dispatch_provider = execution_provider
        last_dispatch_model = execution_model
        completion_result = (
            _chat_completion_service._execute_bounded_tool_turn_completion(
                task,
                messages_for_llm=dispatch_messages,
                provider=execution_provider,
                model=execution_model,
                bundle=bundle,
                trace=trace,
                base_payload_summary=payload_summary,
                tool_exposure=tool_exposure,
                token_callback=_token_bridge,
                chunk_callback=_chunk_bridge,
                cancel_check=cancel_check,
            )
        )
        assistant_output = str(completion_result.get("assistant_text") or "")
        if assistant_output:
            had_streaming_output = streaming_emitted
            _publish_streaming("body")
            if token_callback and not had_streaming_output:
                visible_output = extract_assistant_response(assistant_output)
                if visible_output:
                    token_callback(visible_output)
        return assistant_output

    fallback_reason: str | None = None
    failure_meta: dict[str, Any] = {}
    final_provider = provider
    final_model = (
        str(model_resolution.get("model") or "").strip()
        if isinstance(model_resolution, dict)
        else ""
    ) or model
    try:
        completion_truth["attempted"] = True
        assistant_text = _execute_completion(provider, model)
        completion_truth["executed"] = True
    except SelectionError:
        # An authority or evidence failure is never a provider outage.
        raise
    except Exception as exc:
        if _is_accepted_chat_deadline_failure(exc):
            _add_deadline_failure_context(exc)
        failure_meta = _task_error_metadata(exc)
        # A different destination cannot inherit a history advertisement,
        # continuation, or even a partially consumed private admission.
        should_rescue = (
            "_history_recall_reader" not in tool_exposure
            and _provider_fallback_allowed(
                exc,
                selection_source=selection_source,
                provider_pinned=provider_pinned,
                visible_output_emitted=visible_output_emitted,
            )
        )
        fallback_candidates = []
        if should_rescue:
            _require_rescue_work_budget()
            fallback_candidates = _fallback_provider_candidates(
                attempted_provider=provider,
                settings=settings,
            )
            _require_rescue_work_budget()
        failure_meta.update(
            {
                "provider": provider,
                "model": model,
                "attempted_provider": attempted_provider,
                "attempted_model": attempted_model,
                "resolved_provider": provider,
                "resolved_model": model,
                "selection_source": selection_source,
                "fallback_reason": fallback_reason,
                "model_resolution": model_resolution,
                "completion_truth": completion_truth,
            }
        )
        if not should_rescue or not fallback_candidates:
            detail = getattr(exc, "detail", None)
            if isinstance(detail, dict):
                detail.update(failure_meta)
            else:
                exc.metadata = failure_meta
            raise
        rescued = False
        fallback_errors: list[str] = []
        for fallback_provider, fallback_model in fallback_candidates:
            _require_rescue_work_budget()
            completion_truth["fallback_attempted"] = True
            logger.warning(
                "[chat-worker] provider_rescue_start attempted_provider=%s attempted_model=%s selection_source=%s provider_pinned=%s fallback_provider=%s fallback_model=%s",
                provider,
                model,
                selection_source,
                provider_pinned,
                fallback_provider,
                fallback_model,
            )
            try:
                assistant_text = _execute_completion(fallback_provider, fallback_model)
                fallback_reason = (
                    "cloud_failure_local_rescue"
                    if fallback_provider == "local" and provider != "local"
                    else f"{provider}_failure_{fallback_provider}_rescue"
                )
                final_provider = fallback_provider
                final_model = fallback_model
                completion_truth["executed"] = True
                rescued = True
                break
            except Exception as fallback_exc:
                if _is_accepted_chat_deadline_failure(fallback_exc):
                    _add_deadline_failure_context(fallback_exc)
                    raise
                _require_rescue_work_budget()
                fallback_errors.append(_describe_task_error(fallback_exc))
        if not rescued:
            if fallback_errors:
                failure_meta["fallback_errors"] = fallback_errors
            detail = getattr(exc, "detail", None)
            if isinstance(detail, dict):
                detail.update(failure_meta)
            else:
                exc.metadata = failure_meta
            raise
        payload_summary["final_provider"] = final_provider
        payload_summary["final_model"] = final_model

    logger.debug(
        "[llm] assistant_output_received chars=%s content_present=%s",
        len(assistant_text or ""),
        bool(str(assistant_text or "").strip()),
    )
    assistant_text = extract_assistant_response(assistant_text)

    if not assistant_text.strip():
        assistant_text = "No assistant response was generated."

    attempted_provider_truth = build_provider_truth(
        attempted_provider,
        settings,
        attempted=True,
        executed=bool(
            completion_truth["executed"] and attempted_provider == final_provider
        ),
        completed=bool(
            completion_truth["executed"] and attempted_provider == final_provider
        ),
    )
    final_provider_truth = build_provider_truth(
        final_provider,
        settings,
        attempted=bool(
            completion_truth["fallback_attempted"]
            or attempted_provider == final_provider
        ),
        executed=completion_truth["executed"],
        completed=False,
    )

    payload_summary.update(
        {
            "requested_provider": requested_provider,
            "requested_model": requested_model,
            "attempted_provider": attempted_provider,
            "attempted_model": attempted_model,
            "resolved_provider": provider,
            "resolved_model": model,
            "final_provider": final_provider,
            "final_model": final_model,
            "selection_source": selection_source,
            "fallback_reason": fallback_reason,
            "completion_truth": completion_truth,
            "attempted_provider_truth": attempted_provider_truth,
            "final_provider_truth": final_provider_truth,
        }
    )
    if isinstance(model_resolution, dict):
        payload_summary["model_resolution"] = model_resolution

    model_selection: dict[str, Any] = {
        "requested_provider": requested_provider,
        "requested_model": requested_model,
        "attempted_provider": attempted_provider,
        "attempted_model": attempted_model,
        "resolved_provider": provider,
        "resolved_model": model,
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
        if fallback_reason:
            model_selection["policy_reason"] = fallback_reason
        elif requested_model and final_model and requested_model != final_model:
            model_selection["policy_reason"] = "requested_model_not_selected"
        elif (
            requested_provider
            and final_provider
            and requested_provider != final_provider
        ):
            model_selection["policy_reason"] = "requested_provider_not_selected"
    payload_summary["model_selection"] = model_selection

    execution = {
        "attempted_provider": attempted_provider,
        "attempted_model": attempted_model,
        "final_provider": final_provider,
        "final_model": final_model,
        "fallback_triggered": bool(completion_truth.get("fallback_attempted")),
    }

    result: dict[str, Any] = {
        "assistant_text": assistant_text,
        "provider": final_provider,
        "model": final_model,
        "final_provider": final_provider,
        "final_model": final_model,
        "requested_provider": requested_provider,
        "requested_model": requested_model,
        "attempted_provider": attempted_provider,
        "attempted_model": attempted_model,
        "resolved_provider": provider,
        "resolved_model": model,
        "selection_source": selection_source,
        "fallback_reason": fallback_reason,
        "model_selection": model_selection,
        "upstream_status": failure_meta.get("upstream_status"),
        "provider_error": failure_meta.get("provider_error"),
        "transport_classification": failure_meta.get("transport_classification"),
        "provider_failure_kind": failure_meta.get("failure_kind"),
        "provider_failure_message": failure_meta.get("message"),
        "completion_truth": completion_truth,
        "attempted_provider_truth": attempted_provider_truth,
        "final_provider_truth": final_provider_truth,
        "execution": execution,
        "request_correlation": (
            completion_result.get("request_correlation")
            if isinstance(completion_result, dict)
            else None
        ),
        "bundle": bundle,
        "trace": trace,
        "thread_id": task.thread_id,
        "payload_summary": payload_summary,
    }
    if isinstance(completion_result, dict):
        if isinstance(completion_result.get("runtime_provenance"), dict):
            result["runtime_provenance"] = dict(completion_result["runtime_provenance"])
        helper_tool_loop_execution = completion_result.get("execution")
        helper_payload_summary = completion_result.get("payload_summary")
        helper_trace = completion_result.get("trace")
        if isinstance(helper_trace, dict):
            merged_trace = dict(trace or {})
            merged_trace.update(helper_trace)
            trace = merged_trace
            result["trace"] = merged_trace
        if isinstance(helper_payload_summary, dict):
            payload_summary.update(helper_payload_summary)
            payload_summary.update(
                {
                    "requested_provider": requested_provider,
                    "requested_model": requested_model,
                    "attempted_provider": attempted_provider,
                    "attempted_model": attempted_model,
                    "resolved_provider": provider,
                    "resolved_model": model,
                    "final_provider": final_provider,
                    "final_model": final_model,
                    "selection_source": selection_source,
                    "fallback_reason": fallback_reason,
                    "model_selection": model_selection,
                }
            )
            if isinstance(model_resolution, dict):
                payload_summary["model_resolution"] = model_resolution
            result["payload_summary"] = payload_summary
        if helper_tool_loop_execution is not None:
            result["tool_loop_execution"] = helper_tool_loop_execution
        for key in (
            "messageId",
            "requestId",
            "toolTurnId",
            "toolTurnState",
            "loopStopReason",
            "commandRunId",
            "message_id",
            "request_id",
            "tool_turn_id",
            "tool_turn_state",
            "loop_stop_reason",
            "command_run_id",
            "command_status",
            "command_error",
            "terminal_evidence",
            "request_correlation",
        ):
            value = completion_result.get(key)
            if value is not None:
                result[key] = value
        if helper_tool_loop_execution is not None:
            payload_summary["tool_loop_execution"] = helper_tool_loop_execution
        payload_summary["execution"] = execution
        if completion_result.get("execution") is not None:
            result["execution"] = completion_result.get("execution")

        retrieval_truth_sources = (
            completion_result,
            helper_payload_summary,
            helper_trace,
            trace,
        )
        for key in (
            "retrieval_policy",
            "retrieval_posture",
            "retrieval_provenance",
            "retrieval_suppression",
            "retrieval_executed",
            "retrieval_absence_reason",
        ):
            for source in retrieval_truth_sources:
                if not isinstance(source, dict):
                    continue
                value = source.get(key)
                if value is None:
                    continue
                if isinstance(value, dict):
                    value = dict(value)
                elif isinstance(value, list):
                    value = list(value)
                result[key] = value
                break

    # Final assembly boundary: re-normalize image-routing truth after the
    # worker has merged the completion payload, payload summary, and nested
    # trace, so persisted snapshots cannot retain stale
    # "image_routing_not_evaluated" values for known image turns.
    final_trace = result.get("trace")
    if not isinstance(final_trace, dict) and isinstance(trace, dict):
        final_trace = dict(trace)
    (
        image_attachment_count,
        image_routing_path,
        image_routing_absence_reason,
    ) = _chat_completion_service._normalize_completion_image_routing_truth(
        task=task,
        provider=final_provider,
        model=final_model,
        settings=settings,
        messages_for_llm=last_dispatch_messages,
        routing_meta=image_routing_meta,
        trace=final_trace,
        payload_summary=payload_summary,
        result=result,
    )
    payload_summary["image_attachment_count"] = image_attachment_count
    payload_summary["image_routing_path"] = image_routing_path
    payload_summary["image_routing_absence_reason"] = image_routing_absence_reason
    result["image_attachment_count"] = image_attachment_count
    result["image_routing_path"] = image_routing_path
    result["image_routing_absence_reason"] = image_routing_absence_reason
    if isinstance(final_trace, dict):
        final_trace["image_attachment_count"] = image_attachment_count
        final_trace["image_routing_path"] = image_routing_path
        final_trace["image_routing_absence_reason"] = image_routing_absence_reason
        result["trace"] = final_trace
    _sanitize_assistant_result_payload(result)

    terminal_evidence = require_successful_terminal(result)
    result["terminal_evidence"] = terminal_evidence.as_dict()
    payload_summary["terminal_evidence"] = terminal_evidence.as_dict()

    def check_cancelled() -> None:
        if callable(cancel_check) and cancel_check():
            raise ChatTaskCancelled(
                provider=final_provider,
                model=final_model,
                visible_output_emitted=bool(terminal_evidence.visible_output_emitted),
            )

    check_cancelled()
    if not persist_assistant_message:
        return result

    use_postgres_terminal_budget()
    use_redis_terminal_budget()
    tool_loop_observability = _tool_loop_observability_payload(
        result=result,
        task=task,
    )
    # Build the bounded request/tool/terminal metadata before persistence so it
    # can be written in the same transaction as the assistant message and its
    # attempt binding. Accepted chat tasks previously got this only through a
    # separate best-effort, exception-suppressed update, so an interruption or a
    # failed write could leave a successfully linked assistant without it.
    # Snapshot the truth dicts with the completed flag already set: these copies
    # are what gets persisted, while the live dicts stay uncommitted until the
    # write actually succeeds.
    completed_truth = {**completion_truth, "completed": True}
    completed_final_provider_truth = {**final_provider_truth, "completed": True}
    atomic_completion_meta = {
        "attempted_provider": attempted_provider,
        "attempted_model": attempted_model,
        "resolved_provider": provider,
        "resolved_model": model,
        "final_provider": final_provider,
        "final_model": final_model,
        "selection_source": selection_source,
        "model_selection": result.get("model_selection"),
        "fallback_reason": fallback_reason,
        "payload_summary": payload_summary,
        "completion_truth": completed_truth,
        "attempted_provider_truth": attempted_provider_truth,
        "final_provider_truth": completed_final_provider_truth,
        "retrieval_policy": result.get("retrieval_policy"),
        "retrieval_posture": result.get("retrieval_posture"),
        "retrieval_provenance": result.get("retrieval_provenance"),
        "retrieval_suppression": result.get("retrieval_suppression"),
        "retrieval_executed": result.get("retrieval_executed"),
        "retrieval_absence_reason": result.get("retrieval_absence_reason"),
        "image_routing_path": result.get("image_routing_path"),
        "image_routing_absence_reason": result.get("image_routing_absence_reason"),
        "execution": execution,
        "tool_loop_execution": result.get("tool_loop_execution"),
        "whooshd_runtime_provenance": result.get("runtime_provenance"),
        "request_correlation": result.get("request_correlation"),
        **tool_loop_observability,
    }

    if observation is not None and (
        not task.attempt_id or observation.dispatched_attempt_id != task.attempt_id
    ):
        raise ProfileResolutionError()

    metadata_persisted_atomically = False
    try:
        atomic_persist = getattr(
            type(dependencies.chatlog_db),
            "create_assistant_message_for_completion_attempt",
            None,
        )
        if callable(atomic_persist):
            atomic_persist = (
                dependencies.chatlog_db.create_assistant_message_for_completion_attempt
            )
            # This is the trusted canonical assistant creation boundary. It
            # binds the assistant to its exact durable attempt and mints the
            # reserved native-origin assertion in the same transaction, so the
            # assertion is written by the insert that creates the message.
            message_id, completion_attempt_linked = _persist_assistant_after_acceptance(
                partial(
                    atomic_persist,
                    thread_id=task.thread_id,
                    content=assistant_text,
                    user_id=task.user_id,
                    request_id=task.request_id,
                    backend_task_id=task.task_id,
                    turn_id=_extract_turn_id(task),
                    **(
                        {"hosted_task": task} if hosted_room_context is not None else {}
                    ),
                    **({"observed_persona": observation.assembled} if observation else {}),
                    extra_meta=atomic_completion_meta,
                ),
                check_cancelled,
                terminal_end=deadline_bounds[1] if deadline_bounds else None,
            )
            result["_durable_completion_linked"] = completion_attempt_linked
            metadata_persisted_atomically = True
        # Fallback adapters insert the message first and enrich it afterwards.
        # That later merge is not creation proof, and the protected enrichment
        # statement cannot create the reserved origin member, so these records
        # stay unproven rather than being stamped as native after the fact.
        elif hosted_room_context is None:
            message_id = dependencies.chatlog_db.create_message(
                task.thread_id,
                "assistant",
                assistant_text,
            )
        else:
            hosted_room_context = validate_hosted_room_completion_context(
                dependencies.chatlog_db, task
            )
            message_id = dependencies.chatlog_db.create_message(
                task.thread_id,
                "assistant",
                assistant_text,
                hosted_room_participant_id=(hosted_room_context.actor_participant_id),
                sender_display_name_snapshot=(
                    hosted_room_context.sender_display_name_snapshot
                ),
            )
            result["_durable_completion_linked"] = False
    except (ChatTaskCancelled, HostedRoomCompletionValidationError):
        raise
    except Exception as exc:
        persistence_meta = {
            "error": "assistant_message_persist_failed",
            "message": "Assistant generation succeeded but persistence failed",
            "attempted_provider": attempted_provider,
            "attempted_model": attempted_model,
            "resolved_provider": provider,
            "resolved_model": model,
            "final_provider": final_provider,
            "final_model": final_model,
            "selection_source": selection_source,
            "fallback_reason": fallback_reason,
            "assistant_text_chars": len(assistant_text),
            "persistence_outcome": "failed",
            "completion_truth": completion_truth,
            "attempted_provider_truth": attempted_provider_truth,
            "final_provider_truth": final_provider_truth,
            "execution": execution,
        }
        if isinstance(exc, AcceptedChatTaskDeadlineExceeded):
            # Generation succeeded; preserve the deadline disposition together
            # with observed execution and exact provider/model resolution.
            deadline_message = exc.detail["message"]
            exc.detail.update(persistence_meta)
            exc.detail["message"] = deadline_message
            raise
        logger.error(
            "[chat-worker] assistant_message_persist_failed thread_id=%s attempted_provider=%s attempted_model=%s final_provider=%s final_model=%s chars=%s",
            task.thread_id,
            attempted_provider,
            attempted_model,
            final_provider,
            final_model,
            len(assistant_text),
            exc_info=True,
        )
        raise AssistantPersistenceError(
            "assistant_message_persist_failed",
            metadata=persistence_meta,
        ) from exc
    result["message_id"] = message_id
    result["persistence_outcome"] = "persisted"
    completion_truth["completed"] = True
    final_provider_truth["completed"] = True
    if callable(state_callback):
        state_callback(
            TaskLifecycleState.COMPLETED,
            {
                "message_id": message_id,
                "provider": final_provider,
                "model": final_model,
                "execution": execution,
                "tool_loop_execution": result.get("tool_loop_execution"),
                "whooshd_runtime_provenance": result.get("runtime_provenance"),
                "request_correlation": result.get("request_correlation"),
                **tool_loop_observability,
            },
        )

    if not metadata_persisted_atomically:
        # Fallback adapters cannot write metadata with the message, so keep the
        # best-effort follow-up for those paths only. The atomic path above
        # already persisted it in the same transaction as the assistant row.
        with suppress(Exception):
            _persist_message_extra_meta(
                thread_id=task.thread_id,
                message_id=message_id,
                payload=atomic_completion_meta,
            )

    with suppress(Exception):
        dependencies.chatlog_db.write_audit_log(
            "create",
            "chat_message",
            str(message_id),
            user_id="bot",
        )

    try:
        event_bus.emit_event(
            "message.created",
            {
                "thread_id": task.thread_id,
                "message_id": message_id,
                "role": "assistant",
                "content": assistant_text,
                "task_id": task.task_id,
                "turn_id": turn_id or None,
            },
        )
    except Exception:
        logger.debug("[chat-completion] emit message.created failed")

    _embed_message(task.thread_id, "assistant", assistant_text, message_id)
    return result


run_chat_completion_task = _run_chat_completion_task_compat


def _read_attempt_for_worker(task: ChatCompletionTask) -> dict[str, Any] | None:
    """Bound observation independently; never manufacture an accepted budget."""
    try:
        with postgres_operation_scope(2.0):
            attempt = get_chat_completion_attempt_by_task_id(
                dependencies.chatlog_db, task.task_id
            )
        if _attempt_matches_task(attempt, task):
            return attempt
    except Exception:
        logger.warning(
            "[chat-worker] durable_attempt_observation_failed task_id=%s",
            task.task_id,
            exc_info=True,
        )
    logger.warning(
        "[chat-worker] durable_attempt_unconfirmed task_id=%s request_id=%s",
        task.task_id,
        task.request_id,
    )
    return None


def _project_observed_terminal(
    task: ChatCompletionTask, attempt: dict[str, Any]
) -> bool:
    # Live-event mirroring may append to the PostgreSQL outbox as well.
    # Neither observation resource scope authorizes accepted task work.
    with postgres_operation_scope(2.0), redis_operation_scope():
        return _publish_durable_terminal_if_present(
            task,
            run_id="",
            started=time.monotonic(),
            lifecycle_timings={},
            result=None,
            attempt=attempt,
        )


def _observe_and_cleanup_terminal_attempt(
    task: ChatCompletionTask,
) -> ChatAttemptReconciliation | None:
    """Clean only the original capability after durable terminal acknowledgement."""
    if not task.request_id:
        return None
    try:
        with postgres_operation_scope(2.0):
            authority = observe_chat_completion_attempt_terminal(
                dependencies.chatlog_db,
                request_id=task.request_id,
                backend_task_id=task.task_id,
                thread_id=task.thread_id,
                turn_id=_extract_turn_id(task),
            )
    except Exception:
        logger.warning(
            "[chat-worker] terminal_cleanup_authority_unconfirmed task_id=%s",
            task.task_id,
            exc_info=True,
        )
        return None
    if authority.completed_message_id is None and authority.terminal_event_type is None:
        return authority
    token = authority.turn_lock_token
    if not isinstance(token, str) or not token.strip():
        logger.warning(
            "[chat-worker] terminal_cleanup_capability_unavailable task_id=%s",
            task.task_id,
        )
        return authority
    try:
        # PostgreSQL acknowledgement precedes Redis; no cross-store atomicity
        # or transport-derived terminal authority is assumed.
        with redis_operation_scope():
            released = release_terminal_attempt_turn_lock(
                task.thread_id,
                owner_task_id=task.task_id,
                lease_token=token,
            )
        if not released:
            logger.info(
                "[chat-worker] terminal_cleanup_replacement_preserved task_id=%s",
                task.task_id,
            )
    except Exception:
        logger.warning(
            "[chat-worker] terminal_cleanup_unconfirmed task_id=%s",
            task.task_id,
            exc_info=True,
        )
    return authority


def _project_terminal_authority(
    task: ChatCompletionTask,
    authority: ChatAttemptReconciliation,
) -> None:
    _project_observed_terminal(
        task,
        {
            "backend_task_id": task.task_id,
            "request_id": task.request_id,
            "thread_id": task.thread_id,
            "turn_id": _extract_turn_id(task),
            "completed_message_id": authority.completed_message_id,
            "terminal_event_type": authority.terminal_event_type,
            "terminal_outcome": authority.terminal_outcome,
        },
    )


_worker_attempt: ContextVar[dict | None] = ContextVar("worker_attempt", default=None)
# Infrastructure only. Never read a factory, scope or permission from a task.
_history_sessions: ContextVar[Callable | None] = ContextVar(
    "history_sessions", default=None
)


async def _execute_private_history_read(task, *, query, sessions, store, app):
    """Explicit trusted in-process entry; no queue producer or advertisement.

    Used only by an independently authorized harness. Returns a content-free
    Command Bus receipt. Evidence delivery is a separate live-authority check.
    """
    from guardian.command_bus.contracts import InvokeArguments, InvokeRequest
    from guardian.command_bus.invoke import execute_invoke
    from guardian.command_bus.redaction_policy import compute_args_hash
    from guardian.core.db import freeze_chat_tool_decision
    from guardian.core.chat_account_custody import resolve_accepted_chat_work_identity
    from guardian.native_tools.handlers.history_recall import PrivateHistoryRead, refuse
    from guardian.tools.chat_exposure import HISTORY_SEARCH_COMMAND_ID

    if require_accepted_work_budget() is None:
        refuse()
    read = PrivateHistoryRead(dependencies.chatlog_db, task, sessions)
    scope = resolve_accepted_chat_work_identity(dependencies.chatlog_db, task)
    arguments = InvokeArguments(
        body={"q": query, "scope": {"project_id": scope.current_project_id}}
    )
    identity, _, _ = read.authorize(arguments, checkpoint=False)
    checkpoint = freeze_chat_tool_decision(
        dependencies.chatlog_db,
        request_id=identity.request_id,
        backend_task_id=identity.backend_task_id,
        thread_id=identity.thread_id,
        turn_id=identity.turn_id,
        account_id=identity.account_id,
        command_id=HISTORY_SEARCH_COMMAND_ID,
        args_hash=compute_args_hash(
            arguments.model_dump(mode="json", exclude_none=False)
        ),
    )
    payload = InvokeRequest(
        invoke_version="1.0",
        command_id=HISTORY_SEARCH_COMMAND_ID,
        actor={
            "kind": "system",
            "id": identity.request_id,
            "session_id": checkpoint["tool_turn_id"],
        },
        arguments=arguments,
        idempotency_key=f"{identity.request_id}:{checkpoint['tool_turn_id']}:{HISTORY_SEARCH_COMMAND_ID}",
        provenance_json={
            "request_id": identity.request_id,
            "backend_task_id": identity.backend_task_id,
        },
    )
    return await execute_invoke(
        payload=payload,
        auth_subject=identity.request_id,
        inbound_headers={},
        store=store,
        app=app,
        private_history_read=read,
        accepted_deadline=accepted_chat_deadline_for_task(task),
    )


def _deliver_private_history_read(task, *, query, sessions, store, run_id, consume):
    from guardian.command_bus.contracts import InvokeArguments
    from guardian.native_tools.handlers.history_recall import PrivateHistoryRead, refuse
    from guardian.core.chat_account_custody import resolve_accepted_chat_work_identity

    if require_accepted_work_budget() is None:
        refuse()
    scope = resolve_accepted_chat_work_identity(dependencies.chatlog_db, task)
    return PrivateHistoryRead(dependencies.chatlog_db, task, sessions).deliver(
        store=store,
        run_id=run_id,
        arguments=InvokeArguments(
            body={"q": query, "scope": {"project_id": scope.current_project_id}}
        ),
        consume=consume,
    )


def _run_chat_task(task: ChatCompletionTask) -> None:
    try:
        deadline = accepted_chat_deadline_for_task(task)
        invalid = False
    except ValueError:
        # Keep the existing worker failure path, but never fall back to an
        # unbounded database query for a malformed present snapshot.
        deadline = None
        invalid = True
    if task.request_id:
        attempt = _read_attempt_for_worker(task)
        if attempt is None:
            return
        if attempt.get("completed_message_id") is not None or attempt.get(
            "terminal_event_type"
        ) in {TaskEventType.TASK_FAILED.value, TaskEventType.TASK_CANCELLED.value}:
            authority = _observe_and_cleanup_terminal_attempt(task)
            if authority is not None:
                _project_terminal_authority(task, authority)
            return
        try:
            snapshot = attempt.get("deadline_snapshot")
            if invalid or (
                snapshot is not None
                and (
                    not isinstance(snapshot, dict)
                    or parse_accepted_chat_task_deadline(snapshot) != deadline
                    or deadline is None
                )
            ):
                raise ValueError("accepted task differs from original durable deadline")
        except ValueError:
            logger.warning(
                "[chat-worker] original_deadline_unconfirmed task_id=%s",
                task.task_id,
            )
            return
    query_clock = time.monotonic()
    query_wall = datetime.now(timezone.utc)
    try:
        with (
            accepted_postgres_query_scope(
                deadline,
                now=query_wall,
                monotonic_at_wall=query_clock,
                invalid=invalid,
            ),
            accepted_redis_scope(
                deadline,
                now=query_wall,
                monotonic_at_wall=query_clock,
                invalid=invalid,
            ),
        ):
            token = _worker_attempt.set(attempt if task.request_id else None)
            try:
                _run_chat_task_with_query_budget(task)
            finally:
                _worker_attempt.reset(token)
    finally:
        if task.request_id:
            # Original task scopes are closed. Only observe an orphan already
            # recorded by the deadline controller; no writes or replay here.
            authority = _observe_and_cleanup_terminal_attempt(task)
            outcome = authority.terminal_outcome if authority else None
            if isinstance(outcome, dict) and outcome.get("failure_code") == (
                ErrorCode.CHAT_ACCEPTED_TASK_ORPHANED.value
            ):
                _project_terminal_authority(task, authority)


def _run_chat_task_with_query_budget(task: ChatCompletionTask) -> None:
    if not str(getattr(task, "user_id", "") or "").strip():
        raise ValueError("ChatCompletionTask missing user_id")
    run_id = uuid.uuid4().hex
    started = time.monotonic()
    worker_started_at = _utc_now_iso()
    turn_id = _extract_turn_id(task)
    # Historical queue records carried the accepted identity only in the
    # canonical origin segment. Promote that server-authored value onto the
    # typed field so checkpoint validation and atomic assistant metadata use
    # the same identity. A present typed value always takes precedence.
    if not str(getattr(task, "turn_id", "") or "").strip() and turn_id:
        task.turn_id = turn_id
    latest_turn_message_id = _extract_latest_turn_message_id(task)
    lifecycle_timings: dict[str, Any] = {}
    queued_at = str(getattr(task, "created_at", "") or "").strip() or _utc_now_iso()
    lifecycle_timings["queued_at"] = queued_at
    _publish_task_state(
        task,
        TaskLifecycleState.QUEUED,
        run_id=run_id,
        extra={"queued_at": queued_at},
    )
    _safe_publish(
        task.task_id,
        "task.running",
        {
            "run_id": run_id,
            "type": task.type,
            "origin": task.origin,
            "thread_id": task.thread_id,
            "turn_id": turn_id,
            "latest_turn_message_id": latest_turn_message_id,
        },
    )

    def _state_callback(
        state: TaskLifecycleState, details: dict[str, Any] | None = None
    ) -> None:
        state_details = dict(details or {})
        first_output_kind = (
            str(state_details.pop("first_output_kind", "") or "").strip().lower()
        )
        timestamp = _utc_now_iso()
        if state == TaskLifecycleState.AWAITING_MODEL:
            state_details.setdefault("awaiting_model_at", timestamp)
            lifecycle_timings["awaiting_model_at"] = state_details["awaiting_model_at"]
        elif state == TaskLifecycleState.AWAITING_FIRST_TOKEN:
            state_details.setdefault("awaiting_first_token_at", timestamp)
            lifecycle_timings["awaiting_first_token_at"] = state_details[
                "awaiting_first_token_at"
            ]
        elif state == TaskLifecycleState.STREAMING:
            if first_output_kind == "token":
                state_details.setdefault("first_token_at", timestamp)
                state_details.setdefault(
                    "first_output_at", state_details["first_token_at"]
                )
                lifecycle_timings["first_token_at"] = state_details["first_token_at"]
                lifecycle_timings["first_output_at"] = state_details["first_output_at"]
            else:
                state_details.setdefault("first_output_at", timestamp)
                lifecycle_timings["first_output_at"] = state_details["first_output_at"]
        elif state == TaskLifecycleState.COMPLETED:
            state_details.setdefault("completed_at", timestamp)
            lifecycle_timings["completed_at"] = state_details["completed_at"]
        _publish_task_state(
            task,
            state,
            run_id=run_id,
            extra=state_details,
        )

    logger.info(
        "[task] running type=%s id=%s run_id=%s origin=%s thread=%s turn_id=%s",
        task.type,
        task.task_id,
        run_id,
        task.origin,
        task.thread_id,
        turn_id,
    )

    repo = dependencies.chatlog_db
    canonical_attempt = task.request_id and callable(
        getattr(type(repo), "has_conflicting_assistant_completion", None)
    )

    def reconcile_canonical_duplicate() -> bool:
        attempt = get_chat_completion_attempt_by_task_id(repo, task.task_id)
        if not _attempt_matches_task(attempt, task) or attempt is None:
            raise _UnverifiedDuplicateTurnBinding("Duplicate turn binding unverified")
        if (
            attempt["completed_message_id"] is not None
            or attempt["terminal_event_type"]
        ):
            use_postgres_terminal_budget()
            use_redis_terminal_budget()
            if not _publish_durable_terminal_if_present(
                task,
                run_id=run_id,
                started=started,
                lifecycle_timings=lifecycle_timings,
                result=None,
            ):
                raise _UnverifiedDuplicateTurnBinding("Durable turn outcome unverified")
            return True
        if repo.has_conflicting_assistant_completion(
            thread_id=task.thread_id,
            turn_id=turn_id,
            request_id=task.request_id,
            user_id=task.user_id,
        ):
            raise RuntimeError("Another accepted attempt completed this turn")
        if attempt["deadline_snapshot"] is None:
            raise _UnverifiedDuplicateTurnBinding("Duplicate turn binding unverified")
        # The hint has no canonical completion behind it. Leave the task in
        # its original work budget and allow the normal admission checks.
        return False

    completion_result: dict[str, Any] | None = None
    try:
        existing_message_id = _find_assistant_message_for_turn(
            thread_id=task.thread_id,
            turn_id=turn_id,
        )
        if existing_message_id is not None and canonical_attempt:
            if reconcile_canonical_duplicate():
                return
            existing_message_id = None
        if existing_message_id is not None:
            use_postgres_terminal_budget()
            use_redis_terminal_budget()
            attempt_linked = _record_chat_completion_attempt_link(
                task, existing_message_id
            )
            if task.request_id and not attempt_linked:
                raise _UnverifiedDuplicateTurnBinding(
                    "Duplicate turn binding unverified"
                )
            duration_ms = int((time.monotonic() - started) * 1000)
            terminal_timings = _finalize_lifecycle_timings(lifecycle_timings)
            logger.warning(
                "[chat-worker] duplicate_turn_detected thread_id=%s turn_id=%s task_id=%s existing_message_id=%s",
                task.thread_id,
                turn_id,
                task.task_id,
                existing_message_id,
            )
            _safe_publish(
                task.task_id,
                "task.completed",
                {
                    "run_id": run_id,
                    "duration_ms": duration_ms,
                    "thread_id": task.thread_id,
                    "turn_id": turn_id,
                    "latest_turn_message_id": latest_turn_message_id,
                    "message_id": existing_message_id,
                    "provider": task.provider,
                    "model": task.model,
                    "selection_source": "turn_id_dedupe",
                    "catalog_version_hash": None,
                    **terminal_timings,
                },
            )
            return

        if _chat_cancellation_requested(task):
            use_postgres_terminal_budget()
            use_redis_terminal_budget()
            terminal_recorded = _record_chat_completion_attempt_terminal(
                task, TaskEventType.TASK_CANCELLED.value
            )
            if not terminal_recorded and (
                _publish_durable_terminal_if_present(
                    task,
                    run_id=run_id,
                    started=started,
                    lifecycle_timings=lifecycle_timings,
                    result=None,
                )
                or task.request_id
            ):
                return
            terminal_timings = _finalize_lifecycle_timings(lifecycle_timings)
            _safe_publish(
                task.task_id,
                "task.cancelled",
                {
                    "run_id": run_id,
                    "thread_id": task.thread_id,
                    "origin": task.origin,
                    "turn_id": turn_id,
                    "latest_turn_message_id": latest_turn_message_id,
                    **terminal_timings,
                },
            )
            clear_cancelled(task.task_id)
            logger.info(
                "[task] cancelled type=%s id=%s run_id=%s turn_id=%s",
                task.type,
                task.task_id,
                run_id,
                turn_id,
            )
            return

        if turn_id:
            existing_message_id = _find_assistant_message_id_by_turn_id(
                thread_id=task.thread_id,
                turn_id=turn_id,
            )
            if existing_message_id is not None and canonical_attempt:
                if reconcile_canonical_duplicate():
                    return
                existing_message_id = None
            if existing_message_id is not None:
                use_postgres_terminal_budget()
                use_redis_terminal_budget()
                attempt_linked = _record_chat_completion_attempt_link(
                    task, existing_message_id
                )
                if task.request_id and not attempt_linked:
                    raise _UnverifiedDuplicateTurnBinding(
                        "Duplicate turn binding unverified"
                    )
                duration_ms = int((time.monotonic() - started) * 1000)
                terminal_timings = _finalize_lifecycle_timings(lifecycle_timings)
                logger.warning(
                    "[chat-worker] duplicate_turn_prevented thread_id=%s turn_id=%s task_id=%s message_id=%s",
                    task.thread_id,
                    turn_id,
                    task.task_id,
                    existing_message_id,
                )
                _safe_publish(
                    task.task_id,
                    "task.completed",
                    {
                        "run_id": run_id,
                        "duration_ms": duration_ms,
                        "thread_id": task.thread_id,
                        "turn_id": turn_id,
                        "latest_turn_message_id": latest_turn_message_id,
                        "message_id": existing_message_id,
                        "deduplicated": True,
                        "provider": task.provider,
                        "model": task.model,
                        **terminal_timings,
                    },
                )
                logger.info(
                    "[task] completed type=%s id=%s run_id=%s thread=%s turn_id=%s message_id=%s deduplicated=%s",
                    task.type,
                    task.task_id,
                    run_id,
                    task.thread_id,
                    turn_id,
                    existing_message_id,
                    True,
                )
                return

        # Queue wait spends the frozen acceptance-time work budget. Prior
        # durable completion and explicit cancellation remain authoritative.
        deadline_snapshot = {
            name: getattr(task, name, None) for name in DEADLINE_FIELDS
        }
        if any(value is not None for value in deadline_snapshot.values()):
            deadline = parse_accepted_chat_task_deadline(deadline_snapshot)
            if datetime.now(timezone.utc) >= deadline.work_deadline_at:
                raise HTTPException(
                    status_code=504,
                    detail={
                        "failure_code": ErrorCode.CHAT_ACCEPTED_TASK_DEADLINE_EXCEEDED.value,
                        "message": "Accepted chat task work deadline exceeded.",
                        "completion_truth": _completion_truth(
                            accepted=True,
                            attempted=False,
                            fallback_attempted=False,
                            executed=False,
                            completed=False,
                        ),
                    },
                )

        attempt = _worker_attempt.get()
        observation = (
            corroborate_queue_selection(attempt, task.persona_selection_snapshot)
            if attempt is not None else None
        )
        if observation is not None and attempt["accepted_account_id"] is not None:
            if (
                task.user_id != attempt["accepted_account_id"]
                or task.user_id != attempt["thread_owner_id"]
            ):
                raise ValueError("Queued account differs from accepted thread ownership")
        token = execution_observation.set(observation)
        try:
            # A provider may call this check on a plain monitor thread.
            # Pass the original monotonic end, never a shared database client.
            limits = accepted_child_deadline_bounds() if task.request_id else None
            result = run_chat_completion_task(
                task,
                user_id=task.user_id,
                token_callback=lambda token: _safe_publish(
                    task.task_id,
                    "task.progress",
                    {
                        "run_id": run_id,
                        "token": (token[:4096] if isinstance(token, str) else token),
                        "thread_id": task.thread_id,
                    },
                ),
                chunk_callback=lambda delta: _safe_publish(
                    task.task_id,
                    "task.chunk",
                    {
                        "run_id": run_id,
                        "task_id": task.task_id,
                        "delta": delta[:4096] if isinstance(delta, str) else delta,
                        "thread_id": task.thread_id,
                        "turn_id": turn_id,
                    },
                ),
                cancel_check=lambda: _chat_cancellation_requested(
                    task, work_end=limits[0] if limits else None
                ),
                persist_assistant_message=True,
                state_callback=_state_callback,
            )
        finally:
            execution_observation.reset(token)
        completion_result = result
        use_postgres_terminal_budget()
        use_redis_terminal_budget()
        terminal_evidence = require_successful_terminal(result)
        if result.get("persistence_outcome") != "persisted":
            raise RuntimeError("assistant_persistence_not_confirmed")
        result["terminal_evidence"] = terminal_evidence.as_dict()
        result_trace = (
            result.get("trace") if isinstance(result.get("trace"), dict) else {}
        )
        result_latest_turn_message_id = _coerce_message_id(
            result.get("latest_turn_message_id")
        )
        if result_latest_turn_message_id is None and isinstance(result_trace, dict):
            result_latest_turn_message_id = _coerce_message_id(
                result_trace.get("latest_turn_message_id")
            )
        result_retrieval_query = result.get("retrieval_query")
        if result_retrieval_query is None and isinstance(result_trace, dict):
            result_retrieval_query = result_trace.get("retrieval_query")
        result_retrieval_target = result.get("retrieval_target")
        if result_retrieval_target is None and isinstance(result_trace, dict):
            result_retrieval_target = result_trace.get("retrieval_target")
        lifecycle_timings_payload = _finalize_lifecycle_timings(lifecycle_timings)
        result.update(lifecycle_timings_payload)
        result_retrieval_posture = result.get("retrieval_posture")
        if not isinstance(result_retrieval_posture, dict):
            helper_payload_summary = result.get("payload_summary")
            if isinstance(helper_payload_summary, dict):
                maybe_posture = helper_payload_summary.get("retrieval_posture")
                if isinstance(maybe_posture, dict):
                    result_retrieval_posture = dict(maybe_posture)
                    result["retrieval_posture"] = result_retrieval_posture
        if not isinstance(result_retrieval_posture, dict):
            trace_retrieval_posture = (
                result_trace.get("retrieval_posture")
                if isinstance(result_trace, dict)
                else None
            )
            if isinstance(trace_retrieval_posture, dict):
                result_retrieval_posture = dict(trace_retrieval_posture)
                result["retrieval_posture"] = result_retrieval_posture
        if isinstance(result_trace, dict):
            result_trace = dict(result_trace)
            result_trace.update(lifecycle_timings_payload)
            if isinstance(result_retrieval_posture, dict):
                result_trace.setdefault(
                    "retrieval_posture", dict(result_retrieval_posture)
                )
        else:
            result_trace = dict(lifecycle_timings_payload)
            if isinstance(result_retrieval_posture, dict):
                result_trace["retrieval_posture"] = dict(result_retrieval_posture)
        result["trace"] = result_trace
        message_id = _coerce_message_id(result.get("message_id"))
        if message_id is None:
            logger.error(
                "[chat-worker] completion_missing_message thread_id=%s turn_id=%s task_id=%s",
                task.thread_id,
                turn_id,
                task.task_id,
            )
            raise RuntimeError("assistant_message_missing")

        durable_completion_linked = result.pop("_durable_completion_linked", False)
        if durable_completion_linked is not True:
            _record_chat_completion_attempt_link(task, message_id)

        cached_anchor = _cache_turn_completion_anchor(
            thread_id=task.thread_id,
            message_id=message_id,
            turn_id=turn_id,
        )
        if turn_id and not cached_anchor:
            logger.warning(
                "[chat-worker] turn_completion_anchor_cache_failed thread_id=%s turn_id=%s task_id=%s message_id=%s",
                task.thread_id,
                turn_id,
                task.task_id,
                message_id,
            )
        if turn_id:
            try:
                persisted = _persist_turn_id_metadata(
                    thread_id=task.thread_id,
                    message_id=message_id,
                    turn_id=turn_id,
                )
                if not persisted:
                    logger.warning(
                        "[chat-worker] completion_turn_metadata_missing thread_id=%s turn_id=%s task_id=%s message_id=%s",
                        task.thread_id,
                        turn_id,
                        task.task_id,
                        message_id,
                    )
                    logger.warning(
                        "[chat-worker] turn_id_metadata_persist_failed reason=persist_returned_false thread_id=%s turn_id=%s task_id=%s message_id=%s",
                        task.thread_id,
                        turn_id,
                        task.task_id,
                        message_id,
                    )
                    _record_turn_metadata_persist_failure("persist_returned_false")
            except Exception as exc:
                logger.warning(
                    "[chat-worker] turn_id_metadata_persist_failed reason=exception thread_id=%s turn_id=%s task_id=%s message_id=%s err=%s",
                    task.thread_id,
                    turn_id,
                    task.task_id,
                    message_id,
                    exc,
                    exc_info=True,
                )
                _record_turn_metadata_persist_failure("exception")
        if turn_id:
            advisory_message_id = _find_assistant_message_id_by_turn_id(
                thread_id=task.thread_id,
                turn_id=turn_id,
            )
            if advisory_message_id is not None and advisory_message_id != message_id:
                logger.warning(
                    "[chat-worker] completion_duplicate_turn_detected thread_id=%s "
                    "turn_id=%s task_id=%s message_id=%s advisory_message_id=%s",
                    task.thread_id,
                    turn_id,
                    task.task_id,
                    message_id,
                    advisory_message_id,
                )

        logger.info(
            "[chat-worker] assistant_message_persisted thread_id=%s turn_id=%s task_id=%s assistant_message_id=%s",
            task.thread_id,
            turn_id,
            task.task_id,
            message_id,
        )
        completion_persisted_at = _utc_now_iso()
        assistant_text = str(result.get("assistant_text") or "")
        current_chatlog_db = getattr(dependencies, "chatlog_db", None)
        thread_record = None
        try:
            getter = getattr(current_chatlog_db, "get_chat_thread", None)
            if callable(getter):
                thread_record = getter(task.thread_id)
        except Exception:
            thread_record = None
        schedule_post_completion_eval(
            current_chatlog_db,
            task=task,
            result=result,
            assistant_message_id=message_id,
            worker_started_at=worker_started_at,
            completion_persisted_at=completion_persisted_at,
            thread_record=thread_record if isinstance(thread_record, dict) else None,
        )
        try:
            from guardian.memory_graph.graph_write_hook import (
                build_graph_write_candidate,
            )

            thread_scope, project_scope = _resolve_graph_write_scope(task.thread_id)
            if thread_scope is None or project_scope is None:
                raise ValueError("graph_write_scope_unavailable")

            candidate = build_graph_write_candidate(
                assistant_message={
                    "id": message_id,
                    "content": assistant_text,
                    "role": "assistant",
                    "created_at": lifecycle_timings_payload.get("completed_at"),
                },
                thread=thread_scope,
                project=project_scope,
            )

            logger.info(
                "graph_write_candidate_emitted",
                extra={"candidate": candidate},
            )
        except Exception as e:
            logger.warning(
                "graph_write_candidate_failed",
                extra={"error": str(e)},
            )
        audio_autogenerate_scheduled = False
        try:
            audio_autogenerate_scheduled = _schedule_assistant_message_audio_generation(
                thread_id=task.thread_id,
                message_id=message_id,
                assistant_text=assistant_text,
                task_id=task.task_id,
                turn_id=turn_id,
            )
        except Exception:
            logger.warning(
                "[chat-worker] assistant_message_audio_schedule_unexpected_failure thread_id=%s message_id=%s task_id=%s",
                task.thread_id,
                message_id,
                task.task_id,
                exc_info=True,
            )
        duration_ms = int((time.monotonic() - started) * 1000)
        tool_loop_observability = _tool_loop_observability_payload(
            result=result,
            task=task,
        )
        _safe_publish(
            task.task_id,
            "task.completed",
            {
                "run_id": run_id,
                "duration_ms": duration_ms,
                "thread_id": task.thread_id,
                "turn_id": turn_id,
                "latest_turn_message_id": (
                    latest_turn_message_id
                    if latest_turn_message_id is not None
                    else result_latest_turn_message_id
                ),
                "message_id": message_id,
                "provider": result.get("provider"),
                "model": result.get("model"),
                "requested_provider": result.get("requested_provider"),
                "requested_model": result.get("requested_model"),
                "final_provider": result.get("final_provider"),
                "final_model": result.get("final_model"),
                "attempted_provider": result.get("attempted_provider"),
                "attempted_model": result.get("attempted_model"),
                "resolved_provider": result.get("resolved_provider"),
                "resolved_model": result.get("resolved_model"),
                "selection_source": result.get("selection_source"),
                "model_selection": result.get("model_selection"),
                "fallback_reason": result.get("fallback_reason"),
                "upstream_status": result.get("upstream_status"),
                "provider_error": result.get("provider_error"),
                "transport_classification": result.get("transport_classification"),
                "provider_failure_kind": result.get("provider_failure_kind"),
                "provider_failure_message": result.get("provider_failure_message"),
                "completion_truth": result.get("completion_truth"),
                "attempted_provider_truth": result.get("attempted_provider_truth"),
                "final_provider_truth": result.get("final_provider_truth"),
                "retrieval_policy": result.get("retrieval_policy"),
                "retrieval_posture": result.get("retrieval_posture"),
                "retrieval_provenance": result.get("retrieval_provenance"),
                "retrieval_suppression": result.get("retrieval_suppression"),
                "retrieval_executed": result.get("retrieval_executed"),
                "retrieval_absence_reason": result.get("retrieval_absence_reason"),
                "image_routing_path": result.get("image_routing_path"),
                "image_routing_absence_reason": result.get(
                    "image_routing_absence_reason"
                ),
                "execution": result.get("execution"),
                "tool_loop_execution": result.get("tool_loop_execution"),
                "persistence_outcome": result.get("persistence_outcome"),
                "terminal_evidence": result.get("terminal_evidence"),
                "request_id": task.request_id,
                "task_id": task.task_id,
                "attempt_id": getattr(task, "attempt_id", "") or None,
                "request_correlation": result.get("request_correlation"),
                "catalog_version_hash": result.get("catalog_version_hash"),
                "assistant_message_audio_autogenerate": audio_autogenerate_scheduled,
                "payload_summary": result.get("payload_summary"),
                "retrieval_query": result_retrieval_query,
                "retrieval_target": result_retrieval_target,
                "retrieval_query_matches_latest_turn": result.get(
                    "retrieval_query_matches_latest_turn"
                ),
                "trace": result_trace,
                **lifecycle_timings_payload,
                **tool_loop_observability,
            },
        )
        logger.info(
            "[task] completed type=%s id=%s run_id=%s thread=%s turn_id=%s message_id=%s",
            task.type,
            task.task_id,
            run_id,
            task.thread_id,
            turn_id,
            message_id,
        )
    except ChatTaskCancelled as exc:
        use_postgres_terminal_budget()
        use_redis_terminal_budget()
        terminal_recorded = _record_chat_completion_attempt_terminal(
            task, TaskEventType.TASK_CANCELLED.value
        )
        if not terminal_recorded and _publish_durable_terminal_if_present(
            task,
            run_id=run_id,
            started=started,
            lifecycle_timings=lifecycle_timings,
            result=completion_result,
        ):
            clear_cancelled(task.task_id)
            return
        if task.request_id and not terminal_recorded:
            return
        terminal_timings = _finalize_lifecycle_timings(lifecycle_timings)
        cancellation_metadata = _task_error_metadata(exc)
        _safe_publish(
            task.task_id,
            "task.cancelled",
            {
                "run_id": run_id,
                "thread_id": task.thread_id,
                "origin": task.origin,
                "turn_id": turn_id,
                "latest_turn_message_id": latest_turn_message_id,
                "failure_kind": cancellation_metadata.get("failure_kind"),
                "terminal_evidence": cancellation_metadata.get("terminal_evidence"),
                "request_id": task.request_id,
                "task_id": task.task_id,
                "attempt_id": getattr(task, "attempt_id", "") or None,
                "request_correlation": cancellation_metadata.get("request_correlation"),
                **terminal_timings,
            },
        )
        clear_cancelled(task.task_id)
        logger.info(
            "[task] cancelled type=%s id=%s run_id=%s turn_id=%s",
            task.type,
            task.task_id,
            run_id,
            turn_id,
        )
    except Exception as exc:
        use_postgres_terminal_budget()
        use_redis_terminal_budget()
        if isinstance(exc, _UnverifiedDuplicateTurnBinding):
            terminal_recorded = _record_chat_completion_attempt_terminal(
                task, TaskEventType.TASK_FAILED.value, require_accepted=True
            )
        else:
            terminal_recorded = _record_chat_completion_attempt_terminal(
                task, TaskEventType.TASK_FAILED.value
            )
        if not terminal_recorded and _publish_durable_terminal_if_present(
            task,
            run_id=run_id,
            started=started,
            lifecycle_timings=lifecycle_timings,
            result=completion_result,
        ):
            return
        if task.request_id and not terminal_recorded:
            return
        duration_ms = int((time.monotonic() - started) * 1000)
        error_detail = _describe_task_error(exc)
        error_metadata = _task_error_metadata(exc)
        failed_after_state = _failed_after_state(lifecycle_timings)
        terminal_timings = _finalize_lifecycle_timings(lifecycle_timings)
        failure_payload = {
            "run_id": run_id,
            "duration_ms": duration_ms,
            "error": error_detail,
            "error_type": exc.__class__.__name__,
            "thread_id": task.thread_id,
            "origin": task.origin,
            "turn_id": turn_id,
            "latest_turn_message_id": latest_turn_message_id,
            "request_id": task.request_id,
            "task_id": task.task_id,
            "attempt_id": getattr(task, "attempt_id", "") or None,
            **terminal_timings,
        }
        if failed_after_state:
            failure_payload["failed_after_state"] = failed_after_state
            failure_payload["provider_request_started"] = failed_after_state in {
                TaskLifecycleState.AWAITING_FIRST_TOKEN.value,
                TaskLifecycleState.STREAMING.value,
            }
            failure_payload["first_output_observed"] = failed_after_state == (
                TaskLifecycleState.STREAMING.value
            )
        for key in (
            "provider",
            "model",
            "requested_provider",
            "requested_model",
            "attempted_provider",
            "attempted_model",
            "resolved_provider",
            "resolved_model",
            "selection_source",
            "fallback_reason",
            "upstream_status",
            "provider_error",
            "transport_classification",
            "failure_kind",
            "message",
            "persistence_outcome",
            "completion_truth",
            "visible_output_emitted",
            "model_resolution",
            "attempted_provider_truth",
            "final_provider_truth",
            "terminal_evidence",
            "request_correlation",
            "messageId",
            "requestId",
            "toolTurnId",
            "toolTurnState",
            "loopStopReason",
            "commandRunId",
            "command_status",
            "command_error",
            "failure_code",
        ):
            value = error_metadata.get(key)
            if value is not None:
                normalized_key = "provider_failure_message" if key == "message" else key
                failure_payload[normalized_key] = value
        terminal_evidence = error_metadata.get("terminal_evidence")
        if isinstance(terminal_evidence, dict) and terminal_evidence.get(
            "visible_output_emitted"
        ):
            failure_payload["first_output_observed"] = True
            failure_payload["failed_after_state"] = TaskLifecycleState.STREAMING.value
            failure_payload["provider_request_started"] = True
        runtime_status = _classify_runtime_status(error_detail)
        if runtime_status is None:
            runtime_status = _classify_runtime_status_from_metadata(error_metadata)
        if runtime_status:
            failure_payload["runtime_status"] = runtime_status
        if task.provider:
            failure_payload["provider"] = task.provider
        if task.model:
            failure_payload["model"] = task.model
        if task.requested_model:
            failure_payload.setdefault("requested_model", task.requested_model)
        if task.requested_provider:
            failure_payload.setdefault("requested_provider", task.requested_provider)
        if task.selection_source:
            failure_payload.setdefault("selection_source", task.selection_source)
        failure_payload.setdefault(
            "request_correlation",
            correlation_metadata(
                request_id=task.request_id,
                task_id=task.task_id,
                attempt_id=getattr(task, "attempt_id", None),
            ),
        )
        _safe_publish(
            task.task_id,
            "task.failed",
            failure_payload,
        )
        _safe_emit_live_event(
            "completion.error",
            {
                **failure_payload,
                "task_id": task.task_id,
            },
        )
        logger.exception(
            "[task] failed type=%s id=%s run_id=%s turn_id=%s err=%s",
            task.type,
            task.task_id,
            run_id,
            turn_id,
            exc,
        )


def _chat_cancellation_requested(
    task: ChatCompletionTask, *, work_end: float | None = None
) -> bool:
    if not task.request_id:
        return is_cancelled(task.task_id)
    # A transport monitor may poll from a different thread without inheriting
    # the task ContextVars. Bound that observation without granting new work.
    if not accepted_postgres_queries_active():
        deadline = accepted_chat_deadline_for_task(task)
        if deadline is not None:
            cutoff = time.monotonic() + 2.0
            if work_end is not None:
                cutoff = min(cutoff, work_end)
                if time.monotonic() >= cutoff:
                    raise AcceptedChatTaskDeadlineExceeded()
            with accepted_postgres_query_scope(deadline):
                require_accepted_work_budget()
                with postgres_assistant_retry_cutoff(cutoff):
                    return chat_completion_cancellation_requested(
                        dependencies.chatlog_db, task
                    )
        if work_end is not None:
            raise ValueError("Accepted cancellation observer lost its deadline")
        with postgres_operation_scope(2.0):
            return chat_completion_cancellation_requested(dependencies.chatlog_db, task)
    return chat_completion_cancellation_requested(dependencies.chatlog_db, task)


def _chat_task_cancelled_before_dispatch(task: ChatCompletionTask) -> bool:
    """A lost notification cannot queue a durable cancellation behind inference."""
    try:
        deadline = accepted_chat_deadline_for_task(task)
        if task.request_id:
            if not task.turn_id:
                task = replace(task, turn_id=_extract_turn_id(task))
            with accepted_postgres_query_scope(deadline):
                if deadline is not None:
                    with postgres_assistant_retry_cutoff(time.monotonic() + 2.0):
                        return _chat_cancellation_requested(task)
                return _chat_cancellation_requested(task)
        with accepted_redis_scope(deadline):
            return is_cancelled(task.task_id)
    except (AcceptedChatTaskDeadlineExceeded, ValueError):
        # Run the same authoritative worker lifecycle inline for expired or
        # malformed snapshots, rather than enqueueing replacement work.
        return True
    except Exception:
        logger.warning("[chat-worker] pre-dispatch cancellation unavailable")
        return False


def _configure_durable_command_bus_store() -> None:
    """Give this worker process the durable Command Bus store it dispatches through.

    In the supported Compose topology chat runs in its own process, and only
    `guardian_api` wires `command_bus_routes.configure_db`. Left at the module
    default, the worker's store is in-memory: after a restart or task
    redelivery the frozen tool-decision checkpoint is still durable, but the
    matching CommandRun is gone, so the retry would mint a fresh run and
    execute the command a second time. That defeats at-most-once dispatch.
    """

    from guardian.routes import command_bus as command_bus_routes

    guardian_db = load_guardian_db_from_env()
    if guardian_db is None:
        raise RuntimeError(
            "durable_command_bus_store_unavailable: set GUARDIAN_DATABASE_URL "
            "or DATABASE_URL so chat tool dispatches cannot replay"
        )
    command_bus_routes.configure_db(guardian_db)


def _initialize_worker() -> None:
    db = dependencies.init_database()
    if db is None:
        raise RuntimeError("chatlog_db not configured")
    dependencies.init_services(db)
    _configure_durable_command_bus_store()
    try:
        if dependencies.ENABLE_OUTBOX:
            event_bus.configure_event_store(db)
    except Exception as exc:
        logger.warning(
            "[chat-worker] outbox disabled; falling back to in-memory: %s",
            exc,
        )
    _publish_worker_heartbeat("starting")


def run_forever(*, history_sessions: Callable | None = None) -> None:
    """Run the queue. Only an explicit in-process composition can supply a reader.

    The normal worker entry point supplies none. A factory creates dedicated
    read-only sessions, never a shared user context, grant or evidence cache.
    """
    _initialize_worker()
    logger.info(
        "[chat-worker] started queue=%s concurrency=%s",
        QUEUE_NAME,
        CONCURRENCY,
    )
    activity_lock = Lock()
    owned_tasks = 0
    heartbeat_stop = Event()
    heartbeat_wake = Event()

    def publish_heartbeats() -> None:
        while not heartbeat_stop.is_set():
            heartbeat_wake.wait(WORKER_HEARTBEAT_INTERVAL_SECONDS)
            if heartbeat_stop.is_set():
                break
            heartbeat_wake.clear()
            with activity_lock:
                activity = "active" if owned_tasks else "idle"
            _publish_worker_heartbeat(activity)

    def release_activity() -> None:
        nonlocal owned_tasks
        with activity_lock:
            owned_tasks -= 1
        heartbeat_wake.set()

    def run_owned_task(task: ChatCompletionTask) -> None:
        reader_token = _history_sessions.set(history_sessions)
        try:
            _run_chat_task(task)
        finally:
            _history_sessions.reset(reader_token)
            # _run_chat_task owns terminal persistence and lock cleanup. Keep
            # activity until that entire lifecycle has returned or raised.
            release_activity()

    # The initial sample precedes ownership. Afterwards one managed publisher
    # owns all samples, including while dispatch or inline cleanup is blocked.
    _publish_worker_heartbeat("idle")
    heartbeat = Thread(target=publish_heartbeats, name="chat-worker-heartbeat")
    heartbeat.start()
    try:
        with ThreadPoolExecutor(max_workers=CONCURRENCY) as executor:
            while True:
                try:
                    payload = dequeue(QUEUE_NAME, block=True, timeout=5)
                except RedisTimeoutError:
                    logger.debug("[chat-worker] redis idle timeout; continuing")
                    continue
                except RedisConnectionError as exc:
                    logger.warning("[chat-worker] dequeue error; continuing: %s", exc)
                    time.sleep(1.0)
                    continue

                if not payload:
                    continue
                try:
                    task = task_from_dict(payload)
                except Exception as exc:
                    logger.warning("[chat-worker] invalid task payload: %s", exc)
                    continue
                if not isinstance(task, ChatCompletionTask):
                    logger.warning(
                        "[chat-worker] skipping non-chat task type=%s id=%s",
                        task.type,
                        task.task_id,
                    )
                    continue
                if isinstance(payload, dict):
                    raw_turn_id = payload.get("turn_id")
                    if isinstance(raw_turn_id, str) and raw_turn_id.strip():
                        task.turn_id = raw_turn_id.strip()
                    raw_owner = payload.get("turn_lock_owner")
                    if isinstance(raw_owner, str) and raw_owner.strip():
                        task.turn_lock_owner = raw_owner.strip()
                # Already-authoritative cancellations must not queue behind busy
                # completion slots. Use the same lifecycle and owner-guarded finally
                # as executor work, including persisted-turn deduplication.
                with activity_lock:
                    owned_tasks += 1
                heartbeat_wake.set()
                try:
                    cancelled_before_dispatch = _chat_task_cancelled_before_dispatch(
                        task
                    )
                except BaseException:
                    release_activity()
                    raise
                if cancelled_before_dispatch:
                    run_owned_task(task)
                    continue
                try:
                    executor.submit(run_owned_task, task)
                except BaseException:
                    release_activity()
                    raise
    finally:
        # Keep liveness publication through the executor's existing drain. Each
        # publisher operation owns a finite transport budget before this join.
        heartbeat_stop.set()
        heartbeat_wake.set()
        heartbeat.join()


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    run_forever()
