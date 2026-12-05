"""Best-effort push readback for authorized Scout chat-completion watches."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import UUID

import httpx
import jwt
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from redis.exceptions import LockError

from guardian.core.chat_postgres_deadline import postgres_operation_scope
from guardian.core.db import get_chat_completion_attempt_by_task_id
from guardian.core.dependencies import RequestUserScope
from guardian.core.preview_access import is_private_preview, role_for_preview_email
from guardian.core.session_store import SessionStore, get_session_store
from guardian.core.task_event_access import authorize_task_event_read
from guardian.db.models import ChatMessage
from guardian.queue.redis_queue import get_redis_client, redis_operation_scope
from guardian.queue.task_events import _stream_key

logger = logging.getLogger(__name__)

_TOPIC = "ai.resonantconstructs.codexify.scout"
_DUE = "scout:push:due"
_LOCK = "scout:push:poll"
_TTL = 8 * 60 * 60
_BATCH = 16
_MAX_WATCHES = 64
_ADMISSION_LOCK = "scout:push:admission"
_MAX_WATCHES_PER_ACCOUNT_HOUR = 60
_TOKEN = r"^(?:[0-9a-f]{2}){16,128}$"
_TASK = r"^[A-Za-z0-9_-]{1,128}$"


class PushWatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generation: UUID
    watch_id: UUID
    task_id: str = Field(pattern=_TASK, max_length=128)
    thread_id: int = Field(gt=0)
    alert_token: str | None = Field(
        default=None, pattern=_TOKEN, max_length=256, repr=False
    )
    activity_token: str | None = Field(
        default=None, pattern=_TOKEN, max_length=256, repr=False
    )


class PushOptOutInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generation: UUID


@dataclass
class Watch:
    watch_id: str
    generation: str
    owner: str
    subject: str
    session_id: str
    task_id: str
    thread_id: int
    expires_at: int
    alert_token: str | None = field(default=None, repr=False)
    activity_token: str | None = field(default=None, repr=False)
    activity_phase: str | None = None
    activity_updated_at: int = 0
    alert_delivered: bool = False


class APNs:
    def __init__(
        self, host: str, team: str, key_id: str, key: ec.EllipticCurvePrivateKey
    ) -> None:
        self.host = host
        self.team = team
        self.key_id = key_id
        self.key = key
        self.bearer: str | None = None
        self.issued = 0

    @classmethod
    def configured(cls) -> APNs | None:
        if not is_private_preview() or os.getenv("CODEXIFY_SCOUT_PUSH_ENABLED") != "1":
            return None
        team = os.getenv("CODEXIFY_SCOUT_APNS_TEAM_ID")
        key_id = os.getenv("CODEXIFY_SCOUT_APNS_KEY_ID")
        filename = os.getenv("CODEXIFY_SCOUT_APNS_KEY_PATH")
        environment = os.getenv("CODEXIFY_SCOUT_APNS_ENVIRONMENT")
        if (
            not team or not key_id or not filename
            or environment not in {"development", "production"}
        ):
            return None
        try:
            key = serialization.load_pem_private_key(
                Path(filename).read_bytes(), password=None
            )
        except (OSError, ValueError, TypeError, UnsupportedAlgorithm):
            return None
        if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(
            key.curve, ec.SECP256R1
        ):
            return None
        host = (
            "api.sandbox.push.apple.com"
            if environment == "development"
            else "api.push.apple.com"
        )
        return cls(host, team, key_id, key)

    def send(
        self, client: httpx.Client, token: str, kind: str, payload: dict, watch_id: str
    ) -> str:
        now = int(time.time())
        if self.bearer is None or now - self.issued >= 45 * 60:
            self.bearer = jwt.encode(
                {"iss": self.team, "iat": now}, self.key,
                algorithm="ES256", headers={"kid": self.key_id},
            )
            self.issued = now
        topic = _TOPIC + ".push-type.liveactivity" if kind == "liveactivity" else _TOPIC
        is_activity_update = kind == "liveactivity" and payload["aps"]["event"] == "update"
        priority = "5" if is_activity_update else "10"
        response = client.post(
            f"https://{self.host}/3/device/{token}",
            json=payload,
            headers={
                "authorization": f"bearer {self.bearer}",
                "apns-push-type": kind,
                "apns-topic": topic,
                "apns-priority": priority,
                "apns-expiration": str(now + (180 if kind == "liveactivity" else 3600)),
                "apns-collapse-id": watch_id,
            },
        )
        if response.status_code == 200:
            return "accepted"
        if response.status_code in (400, 410):
            try:
                reason = response.json().get("reason")
            except (ValueError, AttributeError):
                reason = None
            if reason in {"BadDeviceToken", "DeviceTokenNotForTopic", "Unregistered"}:
                return "retired"
        return "retry"


def _watch_key(watch_id: str) -> str:
    return f"scout:push:watch:{watch_id}"


def _optout_key(owner: str, generation: str) -> str:
    return f"scout:push:optout:{owner}:{generation}"


def retire_generation(owner: str, generation: UUID) -> None:
    with redis_operation_scope():
        get_redis_client().set(_optout_key(owner, str(generation)), "1", ex=2 * _TTL)


def register_watch(
    body: PushWatchInput, *, token: str, expires_at: int,
    principal: RequestUserScope, chatlog_db: Any,
) -> None:
    owner, subject = principal.account_id, principal.subject_id
    if not owner or not subject or not (body.alert_token or body.activity_token):
        raise HTTPException(400, "A Scout delivery destination is required")
    now = int(time.time())
    ttl = min(expires_at - now, _TTL)
    if ttl <= 0:
        raise HTTPException(401, "Account session required")
    with postgres_operation_scope(2):
        access = authorize_task_event_read(
            body.task_id, principal, chatlog_db=chatlog_db
        )
        thread_owner = (access.thread or {}).get("user_id")
        if access.thread_id != body.thread_id or thread_owner != owner:
            raise HTTPException(404, "Task not found")

    with redis_operation_scope():
        client = get_redis_client()
        if client.exists(_optout_key(owner, str(body.generation))):
            raise HTTPException(409, "Scout delivery was disabled")
        try:
            session_id = get_session_store().lease_delivery(token, subject, ttl)
        except ValueError:
            raise HTTPException(401, "Account session required") from None
        watch = Watch(
            watch_id=str(body.watch_id),
            generation=str(body.generation),
            owner=owner,
            subject=subject,
            session_id=session_id,
            task_id=body.task_id,
            thread_id=body.thread_id,
            expires_at=now + ttl,
            alert_token=body.alert_token,
            activity_token=body.activity_token,
        )
        key = _watch_key(watch.watch_id)
        # Preserve the delivery receipt if a device repeats its registration.
        with client.lock(key + ":lock", timeout=25, blocking_timeout=0):
            existing = client.get(key)
            if existing:
                previous = Watch(**json.loads(existing))
                if (
                    previous.owner != watch.owner
                    or previous.session_id != watch.session_id
                    or previous.generation != watch.generation
                    or previous.task_id != watch.task_id
                ):
                    raise HTTPException(409, "Scout watch already exists")
                watch.alert_delivered = previous.alert_delivered
                if previous.activity_token == watch.activity_token:
                    watch.activity_phase = previous.activity_phase
                    watch.activity_updated_at = previous.activity_updated_at
                watch.expires_at = min(previous.expires_at, watch.expires_at)
            # The capacity check and insertion share one cross-replica lock.
            # Existing receipts can re-enter the due set after completion.
            try:
                with client.lock(_ADMISSION_LOCK, timeout=15, blocking_timeout=2):
                    if client.zscore(_DUE, watch.watch_id) is None and client.zcard(_DUE) >= _MAX_WATCHES:
                        raise HTTPException(503, "Scout delivery capacity reached")
                    if not existing:
                        quota_key = f"scout:push:rate:{owner}:{now // 3600}"
                        with client.pipeline() as transaction:
                            transaction.incr(quota_key)
                            transaction.expire(quota_key, 3600)
                            count, _ = transaction.execute()
                        if count > _MAX_WATCHES_PER_ACCOUNT_HOUR:
                            raise HTTPException(429, "Scout delivery limit reached")
                    _save(client, watch, now)
            except LockError:
                raise HTTPException(503, "Scout delivery capacity unavailable") from None


def _save(client, watch: Watch, due: int | None) -> None:
    # Retain the receipt for the life of the watch, including after a successful send.
    remaining = max(watch.expires_at - int(time.time()), 1)
    with client.pipeline() as transaction:
        transaction.set(
            _watch_key(watch.watch_id), json.dumps(asdict(watch)), ex=remaining
        )
        if due is None:
            transaction.zrem(_DUE, watch.watch_id)
        else:
            transaction.zadd(_DUE, {watch.watch_id: due})
        transaction.execute()


def _can_deliver(client, watch: Watch) -> bool:
    if watch.expires_at <= time.time() or role_for_preview_email(watch.subject) is None:
        return False
    subject = client.get(SessionStore.delivery_key(watch.session_id))
    return subject in (watch.subject, watch.subject.encode()) and not client.exists(
        _optout_key(watch.owner, watch.generation)
    )


def _phase(chatlog_db, client, watch: Watch) -> str | None:
    scope = RequestUserScope(
        user_id=watch.owner,
        subject_id=watch.subject,
        account_id=watch.owner,
        multi_user_enabled=True,
    )
    with postgres_operation_scope(2):
        try:
            access = authorize_task_event_read(
                watch.task_id, scope, chatlog_db=chatlog_db
            )
        except HTTPException as exc:
            if exc.status_code in (403, 404):
                return None
            raise
        if access.thread_id != watch.thread_id:
            return None
        attempt = get_chat_completion_attempt_by_task_id(chatlog_db, watch.task_id)
        if attempt is None or attempt.get("thread_id") != watch.thread_id:
            return None
        message_id = attempt.get("completed_message_id")
        if message_id is not None:
            with chatlog_db._sa_session() as session:
                persisted = (
                    session.query(ChatMessage.id)
                    .filter(
                        ChatMessage.id == message_id,
                        ChatMessage.role == "assistant",
                        ChatMessage.thread_id == watch.thread_id,
                    )
                    .first()
                )
            if persisted is not None:
                return "ready"
        if attempt.get("terminal_event_type") == "task.failed":
            return "failed"
        if attempt.get("terminal_event_type") == "task.cancelled":
            return "cancelled"

    # Progress is presentation only. It cannot mark a reply complete.
    if not watch.activity_token:
        return "waiting"
    if watch.activity_phase == "working":
        return "working"
    for _, event in client.xrevrange(_stream_key(watch.task_id), count=24):
        kind = event.get("type") or event.get(b"type")
        try:
            data = json.loads(event.get("data") or event.get(b"data") or "{}")
        except (TypeError, ValueError):
            continue
        if not isinstance(data, dict) or data.get("thread_id") != watch.thread_id:
            continue
        if kind in ("task.state", b"task.state"):
            if data.get("task_id") == watch.task_id and data.get("state") == "STREAMING":
                return "working"
        elif kind in ("task.chunk", b"task.chunk"):
            if data.get("task_id") == watch.task_id and data.get("delta"):
                return "working"
        elif kind in ("task.progress", b"task.progress") and data.get("token"):
            return "working"
    return "waiting"


def alert_payload(phase: str, watch_id: str) -> dict:
    text = {
        "ready": "Your Guardian reply is ready.",
        "failed": "Guardian couldn't finish the reply.",
        "cancelled": "The Guardian reply was cancelled.",
    }[phase]
    return {
        "aps": {"alert": {"title": "Codexify Scout", "body": text}, "sound": "default"},
        "watch_id": watch_id,
    }


def activity_payload(phase: str, now: int) -> dict:
    terminal = phase in {"ready", "failed", "cancelled"}
    aps: dict[str, Any] = {
        "timestamp": now,
        "event": "end" if terminal else "update",
        "content-state": {"phase": phase},
    }
    if terminal:
        aps["dismissal-date"] = now + 15 * 60
    else:
        aps["stale-date"] = now + 3 * 60
    return {"aps": aps}


def _poll_watch(
    client, sender: APNs, http: httpx.Client, chatlog_db, watch_id: str, now: int
) -> None:
    key = _watch_key(watch_id)
    try:
        with client.lock(key + ":lock", timeout=25, blocking_timeout=0):
            raw = client.get(key)
            if not raw:
                client.zrem(_DUE, watch_id)
                return
            watch = Watch(**json.loads(raw))
            if not _can_deliver(client, watch):
                client.delete(key)
                client.zrem(_DUE, watch_id)
                return
            phase = _phase(chatlog_db, client, watch)
            if phase is None:
                client.delete(key)
                client.zrem(_DUE, watch_id)
                return
            terminal = phase in {"ready", "failed", "cancelled"}
            refresh_activity = not terminal and now - watch.activity_updated_at >= 120
            if (
                watch.activity_token
                and (watch.activity_phase != phase or refresh_activity)
                and _can_deliver(client, watch)
            ):
                result = sender.send(
                    http, watch.activity_token, "liveactivity",
                    activity_payload(phase, now), watch_id,
                )
                if result == "accepted":
                    watch.activity_phase = phase
                    watch.activity_updated_at = now
                elif result == "retired":
                    watch.activity_token = None
                _save(client, watch, now + 12)
            if (
                terminal and watch.alert_token and not watch.alert_delivered
                and _can_deliver(client, watch)
            ):
                result = sender.send(
                    http, watch.alert_token, "alert", alert_payload(phase, watch_id), watch_id
                )
                if result == "accepted":
                    watch.alert_delivered = True
                elif result == "retired":
                    watch.alert_token = None
            activity_done = not watch.activity_token or watch.activity_phase == phase
            alert_done = not watch.alert_token or watch.alert_delivered
            done = terminal and activity_done and alert_done
            if done or not (watch.alert_token or watch.activity_token):
                _save(client, watch, None)
            else:
                _save(client, watch, now + 12)
    except LockError:
        return


def _poll(sender: APNs, chatlog_db) -> None:
    client = get_redis_client()
    # The lease prevents every API replica from scanning the same list. A
    # separate per-watch lock guards the actual delivery and registration.
    if not client.set(_LOCK, secrets.token_hex(8), nx=True, ex=4):
        return
    now = int(time.time())
    ids = client.zrangebyscore(_DUE, "-inf", now, start=0, num=_MAX_WATCHES)
    with httpx.Client(http2=True, timeout=3, trust_env=False) as http:
        def deliver(raw) -> None:
            watch_id = raw.decode("ascii") if isinstance(raw, bytes) else raw
            try:
                _poll_watch(client, sender, http, chatlog_db, watch_id, now)
            except Exception:
                # APNs errors contain routing tokens in their request URLs.
                logger.warning("Scout push watch could not be delivered")
                client.zadd(_DUE, {watch_id: now + 30}, xx=True)

        # Scan the bounded admitted set so busy earlier watches cannot
        # prevent later due watches from reaching a worker. Per-watch leases
        # serialize registration and delivery across overlapping pollers.
        with ThreadPoolExecutor(max_workers=_BATCH) as workers:
            list(workers.map(deliver, ids))


class _OmitAPNsRequestURLs(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        text = record.getMessage()
        return not ("push.apple.com/3/device/" in text)


async def run(sender: APNs, chatlog_db) -> None:
    # httpx's INFO request summary contains the full token-bearing path.
    traffic = logging.getLogger("httpx")
    omit_urls = _OmitAPNsRequestURLs()
    traffic.addFilter(omit_urls)
    try:
        await _run_loop(sender, chatlog_db)
    finally:
        traffic.removeFilter(omit_urls)


async def _run_loop(sender: APNs, chatlog_db) -> None:
    while True:
        try:
            await asyncio.to_thread(_poll, sender, chatlog_db)
        except Exception:
            logger.warning("Scout push delivery unavailable")
        await asyncio.sleep(4)
