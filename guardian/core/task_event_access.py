"""Durable chat-completion authorization for generic public task SSE."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from fastapi import HTTPException

from guardian.core.chat_postgres_deadline import postgres_operation_scope
from guardian.core.db import (
    get_chat_completion_attempt_by_task_id,
    load_guardian_db_from_env,
    request_chat_completion_cancellation,
)
from guardian.core.dependencies import RequestUserScope
from guardian.core.hosted_room_session import HostedRoomGuestPrincipal
from guardian.core.thread_access import ThreadReadAccess, require_thread_read_access
from guardian.queue.redis_queue import redis_operation_scope

logger = logging.getLogger(__name__)


def authorize_task_event_read(
    backend_task_id: str,
    principal: RequestUserScope | HostedRoomGuestPrincipal,
    *,
    chatlog_db: Any,
) -> ThreadReadAccess:
    """Resolve an exact chat-completion task to its authorized canonical thread.

    Postgres completion-attempt state is the only task-to-thread authority.
    Redis is intentionally absent from this function and is reached only by
    the caller after this decision succeeds. Other producer families use
    dedicated readback or internal transport; none inherit generic admission.
    """
    if chatlog_db is None:
        raise HTTPException(status_code=503, detail="Task authorization unavailable")

    attempt = get_chat_completion_attempt_by_task_id(chatlog_db, backend_task_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Task not found")

    thread_id = attempt.get("thread_id")
    if not isinstance(thread_id, int):
        raise HTTPException(status_code=404, detail="Task not found")

    if isinstance(principal, HostedRoomGuestPrincipal):
        guardian_db = load_guardian_db_from_env()
        if guardian_db is None:
            raise HTTPException(status_code=503, detail="Thread authorization unavailable")
        with guardian_db.get_session() as session:
            return require_thread_read_access(
                thread_id,
                principal,
                session=session,
            )

    return require_thread_read_access(
        thread_id,
        principal,
        thread_lookup=chatlog_db.get_chat_thread,
    )


def cancel_account_task(
    backend_task_id: str,
    principal: RequestUserScope,
    *,
    chatlog_db: Any,
    cancel_task: Callable[[str], Any],
) -> None:
    """Authorize an account's canonical task before requesting mutation.

    The task-to-thread mapping and current thread owner are the authority.
    The cancellation callback is reached only after that check succeeds.
    """
    try:
        with postgres_operation_scope(2):
            access = authorize_task_event_read(
                backend_task_id, principal, chatlog_db=chatlog_db
            )
            requested = request_chat_completion_cancellation(
                chatlog_db,
                backend_task_id=backend_task_id,
                account_id=principal.account_id or principal.user_id,
                thread_id=access.thread_id,
            )
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - an unknown commit cannot be acknowledged
        raise HTTPException(
            status_code=503, detail="Cancellation could not be confirmed"
        ) from None
    if not requested:
        raise HTTPException(status_code=409, detail="Task already terminal")

    # The enclosing transaction has committed. This wakeup is best effort and
    # cannot undo an acknowledged request, even if Redis is unavailable.
    try:
        with redis_operation_scope():
            cancel_task(backend_task_id)
    except Exception:  # noqa: BLE001 - never expose a transport error or retry intent
        logger.warning("Committed task cancellation notification unavailable")
