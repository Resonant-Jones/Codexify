"""Redis-backed session token store."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from redis.exceptions import WatchError

from guardian.queue.redis_queue import get_redis_client, run_with_redis_timeout

DEFAULT_SESSION_TTL_SECONDS = 24 * 60 * 60
SESSION_KEY_PREFIX = "session:"


@dataclass(slots=True)
class SessionStore:
    redis_client: object | None = None

    def _client(self):
        return self.redis_client or get_redis_client()

    def _key(self, token: str) -> str:
        return f"{SESSION_KEY_PREFIX}{token}"

    def store(self, token: str, user_id: str, ttl: int) -> None:
        token_value = str(token or "").strip()
        user_value = str(user_id or "").strip()
        if not token_value:
            raise ValueError("token is required")
        if not user_value:
            raise ValueError("user_id is required")
        ttl_value = int(ttl or DEFAULT_SESSION_TTL_SECONDS)
        if ttl_value <= 0:
            ttl_value = DEFAULT_SESSION_TTL_SECONDS
        client = self._client()
        run_with_redis_timeout(
            lambda: client.set(self._key(token_value), user_value, ex=ttl_value)
        )

    def verify(self, token: str) -> str | None:
        token_value = str(token or "").strip()
        if not token_value:
            return None
        client = self._client()
        raw_value = run_with_redis_timeout(
            lambda: client.get(self._key(token_value))
        )
        if raw_value is None:
            return None
        if isinstance(raw_value, bytes):
            decoded = raw_value.decode("utf-8", "ignore").strip()
        else:
            decoded = str(raw_value or "").strip()
        return decoded or None

    @staticmethod
    def delivery_key(session_id: str) -> str:
        return f"scout:push:session:{session_id}"

    def lease_delivery(self, token: str, subject: str, ttl: int) -> str:
        """Bind delivery to the active session without copying the bearer token."""
        session_id = sha256(token.encode("utf-8")).hexdigest()
        client = self._client()

        def write():
            with client.pipeline() as transaction:
                session_key = self._key(token)
                transaction.watch(session_key)
                if transaction.get(session_key) not in (subject, subject.encode()):
                    raise ValueError("Account session unavailable")
                remaining = transaction.ttl(session_key)
                if remaining <= 0:
                    raise ValueError("Account session unavailable")
                transaction.multi()
                transaction.set(
                    self.delivery_key(session_id), subject, ex=min(ttl, remaining)
                )
                transaction.execute()

        try:
            run_with_redis_timeout(write)
        except WatchError as exc:
            raise ValueError("Account session unavailable") from exc
        return session_id

    def revoke(self, token: str) -> None:
        token_value = str(token or "").strip()
        if not token_value:
            return
        client = self._client()
        delivery_key = self.delivery_key(sha256(token_value.encode("utf-8")).hexdigest())

        def remove():
            if hasattr(client, "pipeline"):
                with client.pipeline() as transaction:
                    transaction.delete(self._key(token_value))
                    transaction.delete(delivery_key)
                    transaction.execute()
            else:
                # The in-process fallback cannot issue Redis delivery leases.
                client.delete(self._key(token_value))

        run_with_redis_timeout(remove)


_SESSION_STORE: SessionStore | None = None


def get_session_store() -> SessionStore:
    global _SESSION_STORE
    if _SESSION_STORE is None:
        _SESSION_STORE = SessionStore()
    return _SESSION_STORE
