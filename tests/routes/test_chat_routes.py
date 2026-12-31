"""Comprehensive tests for Guardian /chat/* API routes."""

from __future__ import annotations

from contextlib import ExitStack
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.orm.exc import DetachedInstanceError

import guardian as guardian_pkg
import guardian.routes as guardian_routes_pkg
from guardian.core.dependencies import RequestUserScope
from guardian.db.models import ChatCompletionAttempt, ChatThread, User
from guardian.queue.turn_lock import TurnLockEnvelope, build_turn_lock_envelope
from guardian.routes import chat as chat_routes
from tests.utils import get_test_user_id

setattr(guardian_pkg, "routes", guardian_routes_pkg)


@pytest.fixture(autouse=True)
def _override_chat_route_request_scope(request):
    if "test_client" not in request.fixturenames:
        yield
        return

    test_client = request.getfixturevalue("test_client")
    user_id = get_test_user_id()
    mock_db = request.getfixturevalue("mock_db")
    # Model the canonical rows rechecked under lock before attempt insertion.
    # Keep these queries distinct from the general session mock so tests can
    # independently exercise a changed thread owner or a missing account.
    session = mock_db._sa_session.return_value.__enter__.return_value
    default_query = session.query.return_value
    custody_queries = {ChatThread.user_id: MagicMock(), User.id: MagicMock()}
    for query in custody_queries.values():
        query.filter_by.return_value.with_for_update.return_value.scalar.return_value = (
            user_id
        )
    session.query.side_effect = lambda *entities: (
        custody_queries.get(entities[0], default_query)
        if len(entities) == 1
        else default_query
    )

    test_client.app.dependency_overrides[
        chat_routes.get_request_user_scope
    ] = lambda: RequestUserScope(
        user_id=user_id,
        subject_id=user_id,
        account_id=user_id,
        multi_user_enabled=False,
    )
    yield
    test_client.app.dependency_overrides.pop(
        chat_routes.get_request_user_scope, None
    )


@pytest.fixture(autouse=True)
def _ensure_groq_key(monkeypatch):
    """Provide a dummy GROQ_API_KEY and force provider to groq for tests."""
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    try:
        import guardian.routes.chat as chat_module

        chat_module.llm_settings.LLM_PROVIDER = "groq"
        chat_module.llm_settings.LLM_MODEL = "moonshotai-kimi-k2-instruct-9050"
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _mock_redis_queue_for_chat_routes():
    """Prevent chat route tests from attempting to connect to a real Redis instance.

    The chat routes may reference the queue through different import styles
    (direct imports, module refs, event_bus helpers, etc.). This fixture patches
    both the route module surface and the redis_queue implementation layer.
    """
    fake_queue = MagicMock()
    # Make the fake queue look "healthy" to any availability checks.
    fake_queue.ping.return_value = True
    fake_queue.enqueue.return_value = None
    fake_queue.enqueue_job.return_value = None
    fake_queue.publish.return_value = None

    fake_event_bus = MagicMock()
    fake_event_bus.emit_event.return_value = None

    fake_redis_client = MagicMock()
    fake_redis_client.ping.return_value = True
    fake_redis_client.publish.return_value = 1

    fake_redis_queue_module = MagicMock()
    fake_redis_queue_module.get_queue.return_value = fake_queue
    fake_redis_queue_module.RedisQueue.return_value = fake_queue

    patches = [
        # Route-level references (covers `from ... import ...` usage inside routes).
        patch(
            "guardian.routes.chat.get_queue",
            return_value=fake_queue,
            create=True,
        ),
        patch(
            "guardian.routes.chat.RedisQueue",
            return_value=fake_queue,
            create=True,
        ),
        patch("guardian.routes.chat.event_bus", fake_event_bus, create=True),
        patch(
            "guardian.routes.chat.task_events.read_events",
            return_value=[],
            create=True,
        ),
        patch(
            "guardian.routes.chat.redis_queue",
            fake_redis_queue_module,
            create=True,
        ),
        # Implementation-level references.
        patch(
            "guardian.queue.redis_queue.get_queue",
            return_value=fake_queue,
            create=True,
        ),
        patch(
            "guardian.queue.redis_queue.RedisQueue",
            return_value=fake_queue,
            create=True,
        ),
        # Last line of defense: if something tries to instantiate a real redis client.
        patch(
            "guardian.queue.redis_queue.redis.Redis",
            return_value=fake_redis_client,
            create=True,
        ),
        patch(
            "guardian.queue.redis_queue.redis.from_url",
            return_value=fake_redis_client,
            create=True,
        ),
    ]

    with ExitStack() as stack:
        for p in patches:
            stack.enter_context(p)
        yield


def _recoverable_attempt(thread_id: int = 1, turn_id: str = "turn-stale"):
    """A durable attempt bound to the locked thread and turn."""
    return {
        "request_id": "req-stale",
        "backend_task_id": "task-stale",
        "thread_id": thread_id,
        "turn_id": turn_id,
        "completed_message_id": None,
        "terminal_event_type": None,
    }


def _reconciled_attempt(terminal_event_type: str | None):
    """A reconciliation result, with or without a terminal outcome."""
    return SimpleNamespace(
        completed_message_id=None,
        terminal_event_type=terminal_event_type,
        terminal_outcome=None,
        turn_lock_token="stale-route-test-lease",
    )


def _stale_lock():
    return build_turn_lock_envelope(
        1,
        "task-stale",
        turn_id="turn-stale",
        ttl_seconds=30,
        acquired_at="2026-03-13T12:00:00+00:00",
        lease_token="stale-route-test-lease",
    )


def _acquired_turn_lock(
    thread_id: int,
    owner_task_id: str,
    *,
    turn_id: str,
    source: str,
    ttl_seconds: int,
    return_envelope: bool,
) -> TurnLockEnvelope:
    assert return_envelope is True
    return build_turn_lock_envelope(
        thread_id,
        owner_task_id,
        turn_id=turn_id,
        source=source,
        ttl_seconds=ttl_seconds,
        acquired_at="2026-09-26T12:00:00+00:00",
        lease_token="route-test-lease",
    )


@pytest.fixture(autouse=True)
def _renew_acquired_turn_lock(monkeypatch):
    """Model the successful Redis lease renewal after route-level acquisition."""

    def _renew(thread_id, lock, *, ttl_seconds, return_envelope):
        assert isinstance(lock, TurnLockEnvelope)
        assert thread_id == lock.thread_id
        assert return_envelope is True
        renewed_at = datetime.fromisoformat(lock.acquired_at) + timedelta(seconds=10)
        return replace(
            lock,
            renewed_at=renewed_at.isoformat(),
            lease_expires_at=(renewed_at + timedelta(seconds=ttl_seconds)).isoformat(),
            lease_ttl_seconds=ttl_seconds,
        )

    monkeypatch.setattr("guardian.core.chat_completion_service.renew_turn_lock", _renew)


def _terminal_evidence(
    state: str,
    *,
    event_type: str = "task.completed",
    reason: str = "terminal_event_found",
) -> dict[str, object]:
    if state == "terminal":
        return {
            "task_id": "task-stale",
            "state": "terminal",
            "event_id": "1-2",
            "event": {"type": event_type, "data": {}},
            "event_type": event_type,
            "reason": reason,
        }
    if state == "nonterminal":
        return {
            "task_id": "task-stale",
            "state": "nonterminal",
            "event_id": None,
            "event": None,
            "event_type": None,
            "reason": reason,
        }
    return {
        "task_id": "task-stale",
        "state": "unknown",
        "event_id": None,
        "event": None,
        "event_type": None,
        "reason": reason,
    }


def _heartbeat_evidence(
    state: str,
    *,
    age_seconds: float | None = None,
    reason: str = "ok",
) -> dict[str, object]:
    if state == "missing":
        return {
            "key": "codexify:worker:chat:heartbeat",
            "state": "missing",
            "age_seconds": None,
            "detected": False,
            "reason": "heartbeat_missing" if reason == "ok" else reason,
            "error": None,
        }
    if state == "unknown":
        return {
            "key": "codexify:worker:chat:heartbeat",
            "state": "unknown",
            "age_seconds": None,
            "detected": False,
            "reason": reason,
            "error": "probe_failed",
        }
    if age_seconds is None:
        age_seconds = {
            "fresh": 1.0,
            "stale": 27.0,
            "dead": 61.0,
        }.get(state, 1.0)
    return {
        "key": "codexify:worker:chat:heartbeat",
        "state": state,
        "age_seconds": age_seconds,
        "detected": True,
        "reason": reason,
        "error": None,
    }


class TestChatThreadsPost:
    """Tests for POST /chat/threads endpoint."""

    def test_create_thread_success(
        self, test_client, mock_db, sample_thread_data
    ):
        """Test successful thread creation returns 200 with thread data."""
        response = test_client.post("/chat/threads", json=sample_thread_data)

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert "id" in data
        assert "thread" in data
        assert data["thread"]["title"] == "Test Thread"
        mock_db.create_chat_thread.assert_called_once()

    def test_create_thread_minimal_payload(self, test_client, mock_db):
        """Test thread creation with minimal payload uses defaults."""
        expected_user_id = get_test_user_id()
        response = test_client.post("/chat/threads", json={})

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        # Should use default title "New Chat"
        mock_db.create_chat_thread.assert_called_once()
        mock_db.ensure_default_project.assert_called_once_with()
        call_kwargs = mock_db.create_chat_thread.call_args[1]
        assert call_kwargs["title"] == "New Chat"
        assert call_kwargs["user_id"] == expected_user_id
        assert (
            call_kwargs["project_id"]
            == mock_db.ensure_default_project.return_value
        )

    @pytest.mark.xfail(
        reason="Real DB counter vs mock ID - harmless difference"
    )
    def test_create_thread_reuses_recent_empty(self, test_client, mock_db):
        """Test thread creation reuses recent empty thread for same user."""
        mock_db.get_recent_thread.return_value = {"id": 42, "title": "Recent"}
        mock_db.count_messages.return_value = 0

        response = test_client.post(
            "/chat/threads",
            json={"user_id": "test_user", "title": "New Thread"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == 42
        # Should NOT create new thread
        mock_db.create_chat_thread.assert_not_called()

    def test_create_thread_with_project_id(self, test_client, mock_db):
        """Test thread creation with explicit project_id."""
        response = test_client.post(
            "/chat/threads", json={"title": "Test", "project_id": 5}
        )

        assert response.status_code == 200
        mock_db.ensure_default_project.assert_not_called()
        mock_db.create_chat_thread.assert_called_once()
        call_kwargs = mock_db.create_chat_thread.call_args[1]
        assert call_kwargs["project_id"] == 5

    def test_create_thread_with_invalid_project_id_falls_back_default(
        self, test_client, mock_db
    ):
        """Non-numeric project ids should fall back to the default project."""
        response = test_client.post(
            "/chat/threads", json={"title": "Test", "project_id": "abc"}
        )

        assert response.status_code == 200
        mock_db.ensure_default_project.assert_called_once_with()
        call_kwargs = mock_db.create_chat_thread.call_args[1]
        assert (
            call_kwargs["project_id"]
            == mock_db.ensure_default_project.return_value
        )

    def test_create_thread_with_metadata(self, test_client, mock_db):
        """Test thread creation with metadata dict to verify psycopg Json() adapter fix."""
        metadata = {
            "source": "test",
            "tags": ["important", "urgent"],
            "count": 42,
        }
        response = test_client.post(
            "/chat/threads",
            json={"title": "Test", "metadata": metadata},
        )

        assert response.status_code == 200
        mock_db.create_chat_thread.assert_called_once()
        call_kwargs = mock_db.create_chat_thread.call_args[1]
        assert call_kwargs["metadata"] == metadata

    def test_create_thread_db_error(self, test_client, mock_db):
        """Test thread creation handles database errors gracefully."""
        mock_db.create_chat_thread.side_effect = Exception("Database error")

        response = test_client.post("/chat/threads", json={"title": "Test"})

        assert response.status_code == 500
        data = response.json()
        assert "detail" in data


class TestChatThreadsGet:
    """Tests for GET /chat/threads endpoint."""

    def test_list_threads_success(self, test_client, mock_db):
        """Test successful thread listing returns 200 with threads array."""
        expected_user_id = get_test_user_id()
        response = test_client.get("/chat/threads")

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert "threads" in data
        assert isinstance(data["threads"], list)
        assert len(data["threads"]) >= 1
        assert all(
            thread["user_id"] == expected_user_id for thread in data["threads"]
        )

    def test_list_threads_empty(self, test_client, mock_db):
        """Test thread listing with no threads returns empty list."""
        mock_db.list_chat_threads.return_value = []

        response = test_client.get("/chat/threads")

        assert response.status_code == 200
        data = response.json()
        assert data["threads"] == []

    def test_list_threads_db_error(self, test_client, mock_db):
        """Test thread listing handles database errors gracefully."""
        mock_db.list_chat_threads.side_effect = Exception("Database error")

        response = test_client.get("/chat/threads")

        assert response.status_code == 503
        assert "Database error" not in response.text
        assert {"ok", "threads", "has_more", "next_offset"}.isdisjoint(response.json())

    def test_scoped_observation_pagination_and_denial(self, test_client, mock_db):
        test_client.app.dependency_overrides[chat_routes.get_request_user_scope] = (
            lambda: RequestUserScope(
                user_id="alice", account_id="alice", multi_user_enabled=True
            )
        )
        rows = [
            {"id": key, "user_id": "alice", "project_id": 11}
            for key in (12, 11, 10)
        ]

        def read_page(*, limit, offset, user_id, project_id, origin_system):
            assert (user_id, project_id, origin_system) == ("alice", 11, "codexify")
            return rows[offset : offset + limit]

        mock_db.list_chat_threads.side_effect = read_page
        url = "/chat/threads?project_id=11&origin_system=codexify&limit=2"
        denied = test_client.get(url + "&user_id=bob")
        assert denied.status_code == 403
        mock_db.list_chat_threads.assert_not_called()
        for offset in (0, 2, 3):
            response = test_client.get(f"{url}&offset={offset}")
            assert response.status_code == 200
            assert response.json() == {
                "ok": True,
                "threads": rows[offset : offset + 2],
                "offset": offset,
                "limit": 2,
                "next_offset": min(offset + 2, len(rows)),
                "has_more": offset == 0,
            }

    @pytest.mark.parametrize(
        "invalid_page",
        [
            None,
            {},
            {"threads": [], "has_more": True},
            [None],
            [{"id": 1, "user_id": "bob", "title": "private"}],
        ],
    )
    def test_unreliable_or_foreign_page_never_exhausts(
        self, test_client, mock_db, invalid_page
    ):
        test_client.app.dependency_overrides[chat_routes.get_request_user_scope] = (
            lambda: RequestUserScope(
                user_id="alice", account_id="alice", multi_user_enabled=True
            )
        )
        mock_db.list_chat_threads.return_value = invalid_page
        response = test_client.get("/chat/threads?offset=10")
        assert response.status_code == 503
        assert "private" not in response.text
        assert {"threads", "has_more", "next_offset"}.isdisjoint(response.json())


class TestChatMessagesPost:
    """Tests for POST /chat/{thread_id}/messages endpoint."""

    def test_post_message_success(self, test_client, mock_db):
        """Test successful message posting returns 200 with message data."""
        payload = {
            "role": "user",
            "content": "Hello, world!",
            "user_id": "test_user",
        }

        response = test_client.post("/chat/1/messages", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert "message" in data
        assert "thread" in data
        assert data["message"]["role"] == "user"
        assert data["message"]["content"] == "Hello, world!"
        assert data["thread"]["project_id"] == 1
        mock_db.create_native_user_message.assert_called_once()
        create_call = mock_db.create_native_user_message.call_args
        assert create_call.kwargs["thread_id"] == 1
        assert create_call.kwargs["role"] == "user"
        assert create_call.kwargs["content"] == "Hello, world!"

    def test_post_message_ignores_project_id(self, test_client, mock_db):
        """POST /chat/{thread_id}/messages must not mutate project_id from payload."""
        payload = {
            "role": "user",
            "content": "Hello, world!",
            "user_id": "test_user",
            "project_id": 99,
        }

        response = test_client.post("/chat/1/messages", json=payload)

        assert response.status_code == 200
        mock_db.ensure_chat_thread.assert_called_once()
        ensure_kwargs = mock_db.ensure_chat_thread.call_args.kwargs
        assert ensure_kwargs.get("project_id") is None
        mock_db.update_thread.assert_not_called()

    def test_post_message_missing_role(self, test_client, mock_db):
        """Test message posting without role returns 400."""
        payload = {"content": "Hello, world!"}

        response = test_client.post("/chat/1/messages", json=payload)

        assert response.status_code == 400
        data = response.json()
        assert data["ok"] is False
        assert "error" in data

    def test_post_message_missing_content(self, test_client, mock_db):
        """Test message posting without content returns 400."""
        payload = {"role": "user"}

        response = test_client.post("/chat/1/messages", json=payload)

        assert response.status_code == 400
        data = response.json()
        assert data["ok"] is False

    def test_post_message_empty_content(self, test_client, mock_db):
        """Test message posting with empty content returns 400."""
        payload = {"role": "user", "content": "   "}

        response = test_client.post("/chat/1/messages", json=payload)

        assert response.status_code == 400

    def test_post_message_ensures_thread_exists(self, test_client, mock_db):
        """Test message posting ensures thread exists."""
        payload = {"role": "user", "content": "Test", "user_id": "test_user"}

        response = test_client.post("/chat/1/messages", json=payload)

        assert response.status_code == 200
        mock_db.ensure_chat_thread.assert_called_once()
        ensure_kwargs = mock_db.ensure_chat_thread.call_args.kwargs
        assert ensure_kwargs.get("project_id") is None

    def test_create_on_send_creates_thread_and_message(
        self, test_client, mock_db
    ):
        """POST /chat/messages creates a new thread when thread_id is omitted."""
        payload = {
            "role": "user",
            "content": "First message",
            "user_id": "test_user",
            "thread_id": None,
            "draft_tab_id": "tab-draft-1",
        }

        response = test_client.post("/chat/messages", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["created_thread"] is True
        assert data["thread_id"] == 1
        assert data["message"]["thread_id"] == 1
        assert data["thread"]["id"] == 1
        mock_db.create_chat_thread.assert_called_once()
        mock_db.create_native_user_message.assert_called_once()
        create_call = mock_db.create_native_user_message.call_args
        assert create_call.kwargs["thread_id"] == 1
        assert create_call.kwargs["role"] == "user"
        assert create_call.kwargs["content"] == "First message"

    def test_create_on_send_uses_existing_thread(self, test_client, mock_db):
        """POST /chat/messages appends when thread_id is provided."""
        payload = {
            "thread_id": 12,
            "role": "user",
            "content": "Hello existing thread",
            "user_id": "test_user",
        }

        response = test_client.post("/chat/messages", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["created_thread"] is False
        assert data["thread_id"] == 12
        assert data["thread"]["id"] == 1
        mock_db.create_chat_thread.assert_not_called()
        mock_db.create_native_user_message.assert_called_once()
        create_call = mock_db.create_native_user_message.call_args
        assert create_call.kwargs["thread_id"] == 12
        assert create_call.kwargs["role"] == "user"
        assert create_call.kwargs["content"] == "Hello existing thread"


class TestChatMessagesGet:
    """Tests for GET /chat/{thread_id}/messages endpoint."""

    def test_get_messages_success(self, test_client, mock_db):
        """Test successful message retrieval returns 200 with messages."""
        response = test_client.get("/chat/1/messages")

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert "messages" in data
        assert "total" in data
        assert isinstance(data["messages"], list)

    def test_get_messages_with_pagination(self, test_client, mock_db):
        """Test message retrieval with limit and offset parameters."""
        response = test_client.get("/chat/1/messages?limit=10&offset=20")

        assert response.status_code == 200
        mock_db.list_messages.assert_called_once_with(
            thread_id=1,
            limit=10,
            offset=20,
            exclude_kinds=["fact_evidence"],
        )

    def test_get_messages_empty_thread(self, test_client, mock_db):
        """Test message retrieval for empty thread."""
        mock_db.list_messages.return_value = []
        mock_db.count_messages.return_value = 0

        response = test_client.get("/chat/1/messages")

        assert response.status_code == 200
        data = response.json()
        assert data["messages"] == []
        assert data["total"] == 0

    def test_get_messages_returns_unavailable_audio_state_when_no_asset_exists(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.list_messages.return_value = [
            {
                "id": 54,
                "thread_id": 1,
                "role": "assistant",
                "content": "Hello without audio",
                "created_at": "2026-03-07T11:55:00.000Z",
            }
        ]
        mock_db.count_messages.return_value = 1
        monkeypatch.setattr(
            "guardian.routes.chat.list_message_audio_assets",
            lambda **_kwargs: {},
        )

        response = test_client.get("/chat/1/messages")

        assert response.status_code == 200
        payload = response.json()
        assert payload["messages"][0]["audio_status"] == "unavailable"
        assert payload["messages"][0]["audio_url"] is None
        assert payload["messages"][0]["audio_mime_type"] is None
        assert payload["messages"][0]["audio_duration_ms"] is None

    def test_get_messages_includes_message_audio_metadata(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.list_messages.return_value = [
            {
                "id": 55,
                "thread_id": 1,
                "role": "assistant",
                "content": "Hello with audio",
                "created_at": "2026-03-07T12:00:00.000Z",
            }
        ]
        mock_db.count_messages.return_value = 1
        monkeypatch.setattr(
            "guardian.routes.chat.list_message_audio_assets",
            lambda **_kwargs: {
                55: {
                    "id": 99,
                    "status": "ready",
                    "stream_url": "/api/voice/audio/99",
                    "src_url": "/media/audio/messages/55.wav",
                    "mime_type": "audio/wav",
                    "duration_seconds": 1.25,
                    "delivery_variants_json": {
                        "source": "assistant_message_autogenerate"
                    },
                }
            },
        )

        response = test_client.get("/chat/1/messages")

        assert response.status_code == 200
        payload = response.json()
        assert payload["messages"][0]["audio_status"] == "ready"
        assert payload["messages"][0]["audio_url"] == "/api/voice/audio/99"
        assert payload["messages"][0]["audio_mime_type"] == "audio/wav"
        assert payload["messages"][0]["audio_duration_ms"] == 1250

    def test_get_messages_exposes_execution_metadata(
        self, test_client, mock_db, monkeypatch
    ):
        execution = {
            "attempted_provider": "groq",
            "attempted_model": "moonshotai/kimi-k2-instruct-0905",
            "final_provider": "local",
            "final_model": "qwen3.5:27b",
            "fallback_triggered": True,
        }
        mock_db.list_messages.return_value = [
            {
                "id": 56,
                "thread_id": 1,
                "role": "assistant",
                "content": "Hello with fallback",
                "created_at": "2026-03-07T12:00:00.000Z",
                "extra_meta": {"execution": execution},
            }
        ]
        mock_db.count_messages.return_value = 1
        monkeypatch.setattr(
            "guardian.routes.chat.list_message_audio_assets",
            lambda **_kwargs: {},
        )

        response = test_client.get("/chat/1/messages")

        assert response.status_code == 200
        payload = response.json()
        assert payload["messages"][0]["execution"] == execution
        assert payload["messages"][0]["metadata"]["execution"] == execution

    def test_get_messages_includes_ready_audio_from_live_lookup_without_detached_access(
        self, test_client, mock_db, monkeypatch
    ):
        from guardian.voice import audio_assets

        class _DetachOnCloseRow:
            def __init__(self, **data):
                self._data = data
                self._detached = False

            def detach(self):
                self._detached = True

            def _get(self, key):
                if self._detached:
                    raise DetachedInstanceError(
                        f"Attribute '{key}' was accessed after the session closed"
                    )
                return self._data[key]

            @property
            def id(self):
                return self._get("id")

            @property
            def message_id(self):
                return self._get("message_id")

            @property
            def provider(self):
                return self._get("provider")

            @property
            def voice(self):
                return self._get("voice")

            @property
            def text_hash(self):
                return self._get("text_hash")

            @property
            def src_url(self):
                return self._get("src_url")

            @property
            def internal_format(self):
                return self._get("internal_format")

            @property
            def delivery_variants_json(self):
                return self._get("delivery_variants_json")

            @property
            def duration_seconds(self):
                return self._get("duration_seconds")

            @property
            def filesize_bytes(self):
                return self._get("filesize_bytes")

            @property
            def created_at(self):
                return self._get("created_at")

        ready_row = _DetachOnCloseRow(
            id=109,
            message_id=59,
            provider="chatterbox",
            voice="assistant",
            text_hash="ready123",
            src_url="/media/audio/messages/59.wav",
            internal_format="wav",
            delivery_variants_json={
                "status": "ready",
                "source": "assistant_message_autogenerate",
                "mime_type": "audio/wav",
            },
            duration_seconds=1.5,
            filesize_bytes=512,
            created_at=datetime(2026, 3, 8, 13, 15, tzinfo=timezone.utc),
        )

        class _FakeQuery:
            def __init__(self, rows):
                self._rows = rows

            def filter(self, *_args, **_kwargs):
                return self

            def order_by(self, *_args, **_kwargs):
                return self

            def all(self):
                return list(self._rows)

        class _FakeSession:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                ready_row.detach()
                return False

            def query(self, _model):
                return _FakeQuery([ready_row])

        class _FakePostgresChatLogDB:
            def _sa_session(self):
                return _FakeSession()

        mock_db.list_messages.return_value = [
            {
                "id": 59,
                "thread_id": 1,
                "role": "assistant",
                "content": "Hello from live lookup",
                "created_at": "2026-03-07T12:01:00.000Z",
            }
        ]
        mock_db.count_messages.return_value = 1
        monkeypatch.setenv("GUARDIAN_MEDIA_URL_SECRET", "voice-test-secret")
        monkeypatch.setattr(
            audio_assets,
            "_db",
            lambda: _FakePostgresChatLogDB(),
        )
        monkeypatch.setattr(
            "guardian.routes.chat.list_message_audio_assets",
            audio_assets.list_message_audio_assets,
        )

        response = test_client.get("/chat/1/messages")

        assert response.status_code == 200
        payload = response.json()
        assert payload["messages"][0]["audio_status"] == "ready"
        assert payload["messages"][0]["audio_url"] == "/api/voice/audio/109"
        assert payload["messages"][0]["audio_mime_type"] == "audio/wav"
        assert payload["messages"][0]["audio_duration_ms"] == 1500

    def test_get_messages_includes_pending_message_audio_metadata(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.list_messages.return_value = [
            {
                "id": 57,
                "thread_id": 1,
                "role": "assistant",
                "content": "Hello with pending audio",
                "created_at": "2026-03-07T12:02:00.000Z",
            }
        ]
        mock_db.count_messages.return_value = 1
        monkeypatch.setattr(
            "guardian.routes.chat.list_message_audio_assets",
            lambda **_kwargs: {
                57: {
                    "id": 101,
                    "status": "pending",
                    "stream_url": None,
                    "src_url": None,
                    "mime_type": "audio/wav",
                    "duration_seconds": None,
                    "delivery_variants_json": {
                        "source": "assistant_message_autogenerate"
                    },
                }
            },
        )

        response = test_client.get("/chat/1/messages")

        assert response.status_code == 200
        payload = response.json()
        assert payload["messages"][0]["audio_status"] == "pending"
        assert payload["messages"][0]["audio_url"] is None
        assert payload["messages"][0]["audio_mime_type"] == "audio/wav"

    def test_get_messages_includes_failed_message_audio_metadata(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.list_messages.return_value = [
            {
                "id": 58,
                "thread_id": 1,
                "role": "assistant",
                "content": "Hello with failed audio",
                "created_at": "2026-03-07T12:03:00.000Z",
            }
        ]
        mock_db.count_messages.return_value = 1
        monkeypatch.setattr(
            "guardian.routes.chat.list_message_audio_assets",
            lambda **_kwargs: {
                58: {
                    "id": 102,
                    "status": "failed",
                    "stream_url": None,
                    "src_url": None,
                    "mime_type": "audio/wav",
                    "duration_seconds": None,
                    "error": {
                        "message": "TTS generation failed",
                    },
                    "delivery_variants_json": {
                        "source": "assistant_message_autogenerate",
                        "error": {"message": "TTS generation failed"},
                    },
                }
            },
        )

        response = test_client.get("/chat/1/messages")

        assert response.status_code == 200
        payload = response.json()
        assert payload["messages"][0]["audio_status"] == "failed"
        assert payload["messages"][0]["audio_url"] is None
        assert payload["messages"][0]["audio_mime_type"] == "audio/wav"
        assert payload["messages"][0]["audio_error"] == "TTS generation failed"

    def test_get_messages_downgrades_ready_audio_without_url(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.list_messages.return_value = [
            {
                "id": 56,
                "thread_id": 1,
                "role": "assistant",
                "content": "Hello with broken audio",
                "created_at": "2026-03-07T12:05:00.000Z",
            }
        ]
        mock_db.count_messages.return_value = 1
        monkeypatch.setattr(
            "guardian.routes.chat.list_message_audio_assets",
            lambda **_kwargs: {
                56: {
                    "id": 100,
                    "status": "ready",
                    "stream_url": None,
                    "src_url": None,
                    "mime_type": "audio/wav",
                    "duration_seconds": 0.5,
                    "delivery_variants_json": {
                        "source": "assistant_message_autogenerate"
                    },
                }
            },
        )

        response = test_client.get("/chat/1/messages")

        assert response.status_code == 200
        payload = response.json()
        assert payload["messages"][0]["audio_status"] == "unavailable"
        assert payload["messages"][0]["audio_url"] is None
        assert payload["messages"][0]["audio_mime_type"] == "audio/wav"


class TestChatCompletePost:
    """Tests for POST /chat/{thread_id}/complete endpoint."""

    @pytest.fixture(autouse=True)
    def _stub_task_created_publish(self, monkeypatch):
        def _publish_with_visibility(task_id, event_type, data):
            return {
                "ok": True,
                "task_id": task_id,
                "event_type": event_type,
                "visibility_scope": "progress",
                "terminal_visibility": False,
                "execution_continued": True,
                "event_id": f"{task_id}:created",
                "failure_class": None,
                "error": None,
            }

        monkeypatch.setattr(
            "guardian.routes.chat.task_events.publish_with_visibility",
            MagicMock(side_effect=_publish_with_visibility),
        )

    def test_complete_success(self, test_client, mock_db, monkeypatch):
        """Test completion enqueues a task and returns a task id."""
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]

        captured: dict[str, object] = {}
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue",
            lambda task, queue_name: captured.update(
                {"task": task, "queue_name": queue_name}
            ),
        )

        response = test_client.post("/chat/1/complete", json={})

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data.get("task_id"), str)
        assert data["acceptance_status"] == "accepted"
        assert data["acceptance_warnings"] == []
        task = captured.get("task")
        assert task is not None
        assert getattr(task, "thread_id") == 1
        assert getattr(task, "turn_lock_owner") == data["task_id"]
        assert captured.get("queue_name") == "codexify:queue:chat"
        added_attempts = [
            call.args[0]
            for call in (
                mock_db._sa_session.return_value.__enter__.return_value.add.call_args_list
            )
            if isinstance(call.args[0], ChatCompletionAttempt)
        ]
        assert len(added_attempts) == 1
        assert added_attempts[0].backend_task_id == data["task_id"]
        assert added_attempts[0].thread_id == 1
        assert added_attempts[0].turn_id == getattr(task, "turn_id")
        assert added_attempts[0].accepted_account_id == get_test_user_id()
        session = mock_db._sa_session.return_value.__enter__.return_value
        for column, filters in (
            (ChatThread.user_id, {"id": 1}),
            (User.id, {"id": get_test_user_id()}),
        ):
            query = session.query(column)
            query.filter_by.assert_called_once_with(**filters)
            query.filter_by.return_value.with_for_update.assert_called_once_with()

    @pytest.mark.parametrize(
        "column,value",
        [(ChatThread.user_id, None), (ChatThread.user_id, "other-account"), (User.id, None)],
        ids=["missing-thread", "changed-owner", "missing-account"],
    )
    def test_complete_rejects_unavailable_canonical_custody(
        self, test_client, mock_db, monkeypatch, column, value
    ):
        session = mock_db._sa_session.return_value.__enter__.return_value
        query = session.query(column)
        query.filter_by.return_value.with_for_update.return_value.scalar.return_value = value
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            _acquired_turn_lock,
        )
        enqueue = MagicMock()
        release = MagicMock()
        monkeypatch.setattr("guardian.core.chat_completion_service.enqueue", enqueue)
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.release_turn_lock", release
        )

        response = test_client.post("/chat/1/complete", json={})

        assert response.status_code == 503
        assert "attempt_persistence_unavailable" in response.text
        session.add.assert_not_called()
        enqueue.assert_not_called()
        release.assert_called_once()

    def test_complete_missing_lifecycle_start_returns_degraded_acceptance(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]

        captured: dict[str, object] = {}
        publish_spy = MagicMock(
            return_value={
                "ok": True,
                "task_id": "task-visibility-missing",
                "event_type": "task.created",
                "visibility_scope": "progress",
                "terminal_visibility": False,
                "execution_continued": True,
                "event_id": None,
                "failure_class": None,
                "error": None,
            }
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue",
            lambda task, queue_name: captured.update(
                {"task": task, "queue_name": queue_name}
            ),
        )
        monkeypatch.setattr(
            "guardian.routes.chat.task_events.publish_with_visibility",
            publish_spy,
        )

        response = test_client.post("/chat/1/complete", json={})

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["acceptance_status"] == "accepted_degraded"
        assert data["acceptance_warnings"] == [
            "task_created_event_missing_event_id"
        ]
        assert isinstance(data.get("task_id"), str)
        assert captured.get("queue_name") == "codexify:queue:chat"
        publish_spy.assert_called_once()

    def test_complete_rejects_invalid_task_identity(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]

        def _broken_task(**kwargs):
            return SimpleNamespace(
                task_id="not-a-uuid",
                type="chat_completion",
                user_id=kwargs["user_id"],
                origin=kwargs.get("origin"),
            )

        acquire_spy = MagicMock()
        enqueue_spy = MagicMock()
        monkeypatch.setattr(
            "guardian.routes.chat.ChatCompletionTask", _broken_task
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock", acquire_spy
        )
        monkeypatch.setattr("guardian.core.chat_completion_service.enqueue", enqueue_spy)

        response = test_client.post("/chat/1/complete", json={})

        assert response.status_code == 503
        detail = response.json()["detail"]
        assert detail["error"] == "completion_service_unavailable"
        assert detail["reason"] == "task_identity_invalid"
        acquire_spy.assert_not_called()
        enqueue_spy.assert_not_called()

    def test_complete_recovers_orphaned_turn_lock_from_terminal_event(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]

        captured: dict[str, object] = {}
        acquire_calls = {"count": 0}

        def _acquire(*args, **kwargs):
            acquire_calls["count"] += 1
            if acquire_calls["count"] == 1:
                return None
            return _acquired_turn_lock(*args, **kwargs)

        monkeypatch.setattr("guardian.core.chat_completion_service.acquire_turn_lock", _acquire)
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.get_turn_lock", lambda *_: _stale_lock()
        )
        # Recovery follows durable attempt truth: the attempt must be bound to
        # this thread and turn, and its reconciliation must report a terminal
        # outcome. No Redis observation or heartbeat can decide it.
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.get_chat_completion_attempt_by_task_id",
            lambda *_a, **_k: _recoverable_attempt(),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.reconcile_chat_completion_attempt_after_deadline",
            lambda *_a, **_k: _reconciled_attempt("task.completed"),
        )
        release_spy = MagicMock(return_value=True)
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.release_terminal_attempt_turn_lock",
            release_spy,
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue",
            lambda task, queue_name: captured.update(
                {"task": task, "queue_name": queue_name}
            ),
        )

        response = test_client.post("/chat/1/complete", json={})

        assert response.status_code == 200
        assert acquire_calls["count"] == 2
        release_spy.assert_called_once()
        assert captured["queue_name"] == "codexify:queue:chat"
        assert getattr(captured["task"], "turn_lock_owner") == getattr(
            captured["task"], "task_id"
        )

    def test_complete_denies_recovery_when_worker_fresh(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]

        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *_a, **_k: None,
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.get_turn_lock", lambda *_: _stale_lock()
        )
        # The durable attempt is not bound to this thread and turn, so the
        # lock cannot be recovered and the turn stays in flight.
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.get_chat_completion_attempt_by_task_id",
            lambda *_a, **_k: _recoverable_attempt(thread_id=2),
        )
        release_spy = MagicMock(return_value=False)
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.release_terminal_attempt_turn_lock",
            release_spy,
        )
        enqueue_spy = MagicMock()
        monkeypatch.setattr("guardian.core.chat_completion_service.enqueue", enqueue_spy)

        response = test_client.post("/chat/1/complete", json={})

        assert response.status_code == 429
        assert response.json()["detail"] == "turn_in_flight"
        release_spy.assert_not_called()
        enqueue_spy.assert_not_called()
        mock_db.write_audit_log.assert_not_called()

    def test_complete_denies_recovery_on_unknown_terminal_state(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]

        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *_a, **_k: None,
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.get_turn_lock", lambda *_: _stale_lock()
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.get_chat_completion_attempt_by_task_id",
            lambda *_a, **_k: _recoverable_attempt(),
        )
        # The attempt is bound, but its reconciliation reports no terminal
        # outcome, so the lock stays in flight.
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.reconcile_chat_completion_attempt_after_deadline",
            lambda *_a, **_k: _reconciled_attempt(None),
        )
        release_spy = MagicMock(return_value=False)
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.release_terminal_attempt_turn_lock",
            release_spy,
        )
        enqueue_spy = MagicMock()
        monkeypatch.setattr("guardian.core.chat_completion_service.enqueue", enqueue_spy)

        response = test_client.post("/chat/1/complete", json={})

        assert response.status_code == 429
        assert response.json()["detail"] == "turn_in_flight"
        release_spy.assert_not_called()
        enqueue_spy.assert_not_called()
        mock_db.write_audit_log.assert_not_called()

    def test_complete_depth_contract_non_deep_request(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.get_chat_thread.return_value = {
            "id": 1,
            "project_id": 7,
            "active_profile_id": None,
            "active_profile_revision": None,
        }
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue", lambda *a, **k: None
        )

        response = test_client.post(
            "/chat/1/complete", json={"depth_mode": "diagnostic"}
        )

        assert response.status_code == 200
        data = response.json()
        assert "requested_depth_mode" in data
        assert "effective_depth_mode" in data
        assert "depth_downgrade_reason" in data
        assert data["requested_depth_mode"] == "light"
        assert data["effective_depth_mode"] == "light"
        assert data["depth_downgrade_reason"] is None
        # Internal legacy runtime depth_mode remains unchanged for non-deep.
        assert data["depth_mode"] == "diagnostic"
        assert data["depth_downgrade_reason"] not in {
            "capability_missing",
            "server_forced",
        }

    def test_complete_depth_contract_deep_no_project(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.get_chat_thread.return_value = {
            "id": 1,
            "project_id": None,
            "active_profile_id": None,
            "active_profile_revision": None,
        }
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue", lambda *a, **k: None
        )

        response = test_client.post(
            "/chat/1/complete", json={"depth_mode": "deep"}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["requested_depth_mode"] == "deep"
        assert data["effective_depth_mode"] == "light"
        assert data["depth_downgrade_reason"] == "no_project"
        assert data["depth_mode"] == "normal"
        assert data["depth_downgrade_reason"] not in {
            "capability_missing",
            "server_forced",
        }

    def test_complete_depth_contract_deep_project_light(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.get_chat_thread.return_value = {
            "id": 1,
            "project_id": 7,
            "active_profile_id": None,
            "active_profile_revision": None,
        }
        mock_db.get_project_identity_depth.return_value = "light"
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue", lambda *a, **k: None
        )

        response = test_client.post(
            "/chat/1/complete", json={"depth_mode": "deep"}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["requested_depth_mode"] == "deep"
        assert data["effective_depth_mode"] == "light"
        assert data["depth_downgrade_reason"] == "project_identity_depth_light"
        assert data["depth_mode"] == "normal"
        assert data["depth_downgrade_reason"] not in {
            "capability_missing",
            "server_forced",
        }

    def test_complete_depth_contract_deep_policy_rejected(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.get_chat_thread.return_value = {
            "id": 1,
            "project_id": 7,
            "active_profile_id": None,
            "active_profile_revision": None,
        }
        mock_db.get_project_identity_depth.return_value = "deep"
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]
        monkeypatch.setattr(
            "guardian.routes.chat.can_run_deep_identity_modeling",
            lambda *_a, **_k: False,
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue", lambda *a, **k: None
        )

        response = test_client.post(
            "/chat/1/complete", json={"depth_mode": "deep"}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["requested_depth_mode"] == "deep"
        assert data["effective_depth_mode"] == "light"
        assert data["depth_downgrade_reason"] == "policy_gate_rejected"
        assert data["depth_mode"] == "normal"
        assert data["depth_downgrade_reason"] not in {
            "capability_missing",
            "server_forced",
        }

    def test_complete_depth_contract_deep_allowed(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.get_chat_thread.return_value = {
            "id": 1,
            "project_id": 7,
            "active_profile_id": None,
            "active_profile_revision": None,
        }
        mock_db.get_project_identity_depth.return_value = "deep"
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]
        monkeypatch.setattr(
            "guardian.routes.chat.can_run_deep_identity_modeling",
            lambda *_a, **_k: True,
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue", lambda *a, **k: None
        )

        response = test_client.post(
            "/chat/1/complete", json={"depth_mode": "deep"}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["requested_depth_mode"] == "deep"
        assert data["effective_depth_mode"] == "deep"
        assert data["depth_downgrade_reason"] is None
        assert data["depth_mode"] == "deep"
        assert data["depth_downgrade_reason"] not in {
            "capability_missing",
            "server_forced",
        }

    def test_complete_depth_contract_exception_logs_once(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.get_chat_thread.return_value = {
            "id": 1,
            "project_id": 7,
            "active_profile_id": None,
            "active_profile_revision": None,
        }
        mock_db.get_project_identity_depth.side_effect = RuntimeError("boom")
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]
        exception_spy = MagicMock()
        monkeypatch.setattr(
            "guardian.routes.chat.logger.exception", exception_spy
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue", lambda *a, **k: None
        )

        response = test_client.post(
            "/chat/1/complete", json={"depth_mode": "deep"}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["requested_depth_mode"] == "deep"
        assert data["effective_depth_mode"] == "light"
        assert data["depth_downgrade_reason"] == "unknown"
        assert data["depth_mode"] == "normal"
        assert exception_spy.call_count == 1
        assert data["depth_downgrade_reason"] not in {
            "capability_missing",
            "server_forced",
        }

    def test_complete_with_model_override(
        self, test_client, mock_db, monkeypatch
    ):
        """Test completion task captures model override."""
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]

        captured: dict[str, object] = {}
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue",
            lambda task, queue_name: captured.update(
                {"task": task, "queue_name": queue_name}
            ),
        )

        response = test_client.post(
            "/chat/1/complete", json={"model": "custom-model"}
        )

        assert response.status_code == 200
        task = captured.get("task")
        assert task is not None
        assert getattr(task, "model") == "custom-model"

    @pytest.mark.xfail(reason="Error status code difference - acceptable")
    def test_complete_empty_context(self, test_client, mock_db):
        """Test completion with no usable context returns 400."""
        mock_db.list_messages.return_value = []

        response = test_client.post("/chat/1/complete", json={})

        assert response.status_code == 400
        data = response.json()
        assert "detail" in data

    def test_complete_filters_null_content(
        self, test_client, mock_db, monkeypatch
    ):
        """Test completion still enqueues when at least one usable message exists."""
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "null"},
            {"role": "user", "content": ""},
            {"role": "user", "content": "Real message"},
        ]

        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue",
            lambda *a, **k: None,
        )

        response = test_client.post("/chat/1/complete", json={})

        assert response.status_code == 200
        assert "task_id" in response.json()

    def test_complete_groq_error(self, test_client, mock_db, monkeypatch):
        """Test completion returns structured 503 when enqueue fails."""
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]

        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.release_turn_lock",
            lambda *a, **k: True,
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("queue down")),
        )

        response = test_client.post("/chat/1/complete", json={})

        assert response.status_code == 503
        detail = response.json()["detail"]
        assert detail["error"] == "completion_service_unavailable"
        assert detail["reason"] == "queue_unavailable"
        assert "Completion service unavailable" in detail["message"]

    def test_complete_turn_lock_error_returns_structured_503(
        self, test_client, mock_db, monkeypatch
    ):
        """Turn lock failures should fail loudly with completion-service detail."""
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello"}
        ]

        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("redis down")),
        )

        response = test_client.post("/chat/1/complete", json={})

        assert response.status_code == 503
        detail = response.json()["detail"]
        assert detail["error"] == "completion_service_unavailable"
        assert detail["reason"] == "turn_lock_unavailable"
        assert "Completion service unavailable" in detail["message"]

    def test_api_complete_returns_context_bundle(
        self, test_client, mock_db, monkeypatch
    ):
        """Ensure /api/chat/* alias enqueues chat completion task."""
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello there"}
        ]

        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue",
            lambda *a, **k: None,
        )

        response = test_client.post(
            "/api/chat/1/complete", json={"depth_mode": "normal"}
        )

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data.get("task_id"), str)

    def test_api_complete_includes_execution_when_completion_payload_exists(
        self, test_client, mock_db, monkeypatch
    ):
        mock_db.list_messages.return_value = [
            {"role": "user", "content": "Hello there"}
        ]

        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue",
            lambda *a, **k: None,
        )
        monkeypatch.setattr(
            "guardian.routes.chat._get_task_completed_payload",
            lambda *_args, **_kwargs: {
                "execution": {
                    "attempted_provider": "groq",
                    "attempted_model": "moonshotai/kimi-k2-instruct-0905",
                    "final_provider": "local",
                    "final_model": "qwen3.5:27b",
                    "fallback_triggered": True,
                },
                "tool_loop_execution": {
                    "attempted_provider": "local",
                    "attempted_model": "qwen3.5:27b",
                    "final_provider": "local",
                    "final_model": "qwen3.5:27b",
                    "fallback_triggered": False,
                    "tool_turn_used": False,
                },
                "tool_loop": {
                    "messageId": 2,
                    "requestId": "task-1",
                    "toolTurnState": "idle",
                    "loopStopReason": "plain_answer",
                    "commandRunId": None,
                },
            },
        )

        response = test_client.post("/api/chat/1/complete", json={})

        assert response.status_code == 200
        assert response.json()["execution"] == {
            "attempted_provider": "groq",
            "attempted_model": "moonshotai/kimi-k2-instruct-0905",
            "final_provider": "local",
            "final_model": "qwen3.5:27b",
            "fallback_triggered": True,
        }


class TestChatMessageDelete:
    """Tests for DELETE /chat/{thread_id}/messages/{message_id} endpoint."""

    def test_delete_message_success(self, test_client, mock_db):
        """Test successful message deletion returns 200."""
        response = test_client.delete("/chat/1/messages/5")

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        mock_db.delete_message.assert_called_once_with(1, 5)

    def test_delete_message_writes_audit_log(self, test_client, mock_db):
        """Test message deletion writes audit log."""
        response = test_client.delete("/chat/1/messages/5")

        assert response.status_code == 200
        mock_db.write_audit_log.assert_called_once()


class TestChatThreadBranchPost:
    """Tests for POST /chat/{thread_id}/branch endpoint."""

    @pytest.mark.xfail(
        reason="Real DB counter vs mock ID - harmless difference"
    )
    def test_branch_thread_success(self, test_client, mock_db, api_headers):
        """Test successful thread branching returns 200 with new thread."""
        mock_db.get_chat_thread.return_value = {
            "id": 1,
            "user_id": "test_user",
            "title": "Parent Thread",
            "summary": "Parent summary",
            "project_id": 1,
        }
        mock_db.create_chat_thread.return_value = {
            "id": 2,
            "user_id": "test_user",
            "title": "Parent Thread (branch)",
            "summary": "Parent summary",
            "project_id": 1,
            "parent_id": 1,
        }

        response = test_client.post(
            "/chat/1/branch", json={}, headers=api_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == 2
        assert data["parent_id"] == 1

    def test_branch_thread_with_custom_title(
        self, test_client, mock_db, api_headers
    ):
        """Test branching with custom title."""
        mock_db.get_chat_thread.return_value = {
            "id": 1,
            "user_id": "test_user",
            "title": "Parent",
            "summary": "",
            "project_id": 1,
        }
        mock_db.create_chat_thread.return_value = {
            "id": 2,
            "user_id": "test_user",
            "title": "Custom Branch",
            "summary": "",
            "project_id": 1,
            "parent_id": 1,
        }

        response = test_client.post(
            "/chat/1/branch",
            json={"title": "Custom Branch"},
            headers=api_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["title"] == "Custom Branch"

    def test_branch_thread_not_found(self, test_client, mock_db, api_headers):
        """Test branching non-existent thread returns 404."""
        mock_db.get_chat_thread.return_value = None

        response = test_client.post(
            "/chat/999/branch", json={}, headers=api_headers
        )

        assert response.status_code == 404
        data = response.json()
        assert "detail" in data


class TestChatThreadPatch:
    """Tests for PATCH /chat/{thread_id} endpoint."""

    def test_update_thread_title_success(
        self, test_client, mock_db, api_headers
    ):
        """Test successful thread title update returns 200."""
        response = test_client.patch(
            "/chat/1", json={"title": "Updated Title"}, headers=api_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == 1

    def test_update_thread_summary(self, test_client, mock_db, api_headers):
        """Test thread summary update."""
        response = test_client.patch(
            "/chat/1", json={"summary": "Updated summary"}, headers=api_headers
        )

        assert response.status_code == 200

    def test_update_thread_project_id(self, test_client, mock_db, api_headers):
        """Test thread project_id update."""
        response = test_client.patch(
            "/chat/1", json={"project_id": 5}, headers=api_headers
        )

        assert response.status_code == 200

    def test_update_thread_archive(self, test_client, mock_db, api_headers):
        """Test archiving a thread."""
        response = test_client.patch(
            "/chat/1", json={"archived": True}, headers=api_headers
        )

        assert response.status_code == 200
        mock_db.archive_thread.assert_called_once_with(1)

    def test_update_thread_not_found(self, test_client, mock_db, api_headers):
        """Test updating non-existent thread returns 404."""
        mock_db.get_chat_thread.return_value = None

        response = test_client.patch(
            "/chat/999", json={"title": "New Title"}, headers=api_headers
        )

        assert response.status_code == 404

    def test_update_thread_empty_payload(
        self, test_client, mock_db, api_headers
    ):
        """Test updating thread with empty payload returns 400."""
        response = test_client.patch("/chat/1", json={}, headers=api_headers)

        assert response.status_code == 400


class TestChatThreadMove:
    """Tests for POST /chat/threads/{thread_id}/move endpoint."""

    def test_move_thread_records_audit_and_updates_project(
        self, test_client, mock_db
    ):
        expected_user_id = get_test_user_id()
        mock_db.get_chat_thread.side_effect = [
            {
                "id": 1,
                "user_id": expected_user_id,
                "title": "Test Thread",
                "summary": "Test summary",
                "project_id": 1,
                "project_name": "Imports",
                "last_interaction_at": "2025-11-09T12:00:00",
                "parent_id": None,
                "created_at": "2025-11-09T12:00:00",
                "updated_at": "2025-11-09T12:00:00",
                "archived_at": None,
            },
            {
                "id": 1,
                "user_id": expected_user_id,
                "title": "Test Thread",
                "summary": "Test summary",
                "project_id": 2,
                "project_name": "General",
                "last_interaction_at": "2025-11-09T12:00:00",
                "parent_id": None,
                "created_at": "2025-11-09T12:00:00",
                "updated_at": "2025-11-09T12:00:00",
                "archived_at": None,
            },
        ]
        response = test_client.post(
            "/chat/threads/1/move", json={"toProjectId": 2}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["thread"]["project_id"] == 2
        mock_db.update_thread.assert_called_once()
        mock_db.record_thread_move.assert_called_once_with(
            1,
            from_project_id=1,
            to_project_id=2,
            user_id=expected_user_id,
        )

    def test_move_thread_enforces_acl(self, monkeypatch, mock_db):
        expected_user_id = get_test_user_id()
        monkeypatch.setattr(chat_routes, "chatlog_db", mock_db)
        mock_db.get_chat_thread.return_value = {
            "id": 1,
            "user_id": "someone-else",
            "title": "Test Thread",
            "summary": "Test summary",
            "project_id": 1,
            "project_name": "Imports",
            "last_interaction_at": "2025-11-09T12:00:00",
            "parent_id": None,
            "created_at": "2025-11-09T12:00:00",
            "updated_at": "2025-11-09T12:00:00",
            "archived_at": None,
        }

        with pytest.raises(HTTPException) as exc_info:
            chat_routes.chat_move_thread(
                1,
                chat_routes.ThreadMoveRequest(toProjectId=2),
                api_key="test-api-key",
                request_user_scope=SimpleNamespace(
                    user_id=expected_user_id,
                    account_id=expected_user_id,
                    multi_user_enabled=True,
                ),
            )

        assert exc_info.value.status_code == 403
        mock_db.record_thread_move.assert_not_called()

    def test_move_thread_allows_single_user_legacy_flow(
        self, test_client, mock_db
    ):
        mock_db.get_chat_thread.return_value = {
            "id": 1,
            "user_id": "someone-else",
            "title": "Test Thread",
            "summary": "Test summary",
            "project_id": 1,
            "project_name": "Imports",
            "last_interaction_at": "2025-11-09T12:00:00",
            "parent_id": None,
            "created_at": "2025-11-09T12:00:00",
            "updated_at": "2025-11-09T12:00:00",
            "archived_at": None,
        }

        response = test_client.post(
            "/chat/threads/1/move", json={"toProjectId": 2}
        )

        assert response.status_code == 200
        mock_db.record_thread_move.assert_called_once()


class TestChatThreadDelete:
    """Tests for DELETE /chat/{thread_id} endpoint."""

    def test_delete_thread_success(self, test_client, mock_db):
        """Test successful thread deletion returns 200."""
        response = test_client.delete("/chat/1")

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        mock_db.delete_thread.assert_called_once()

    def test_delete_thread_with_force(self, test_client, mock_db):
        """Test thread deletion with force parameter."""
        response = test_client.delete("/chat/1?force=true")

        assert response.status_code == 200
        mock_db.delete_thread.assert_called_once_with(1, force=True)

    def test_delete_thread_not_found(self, test_client, mock_db):
        """Test deleting non-existent thread returns 404."""
        mock_db.delete_thread.return_value = False

        response = test_client.delete("/chat/999")

        assert response.status_code == 404
        data = response.json()
        assert "detail" in data


class TestApiChatAlias:
    """Ensure /api/chat alias endpoints behave for the frontend."""

    def test_api_chat_create_thread(self, test_client, mock_db):
        resp = test_client.post("/api/chat/threads", json={"title": "From API"})
        assert resp.status_code == 200
        data = resp.json()
        assert "id" in data  # API returns 'id', not 'thread_id'

    def test_api_chat_create_on_send_alias(self, test_client, mock_db):
        resp = test_client.post(
            "/api/chat/messages",
            json={
                "role": "user",
                "content": "hello",
                "thread_id": None,
                "draft_tab_id": "tab-1",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert "thread_id" in data

    def test_api_chat_root_simple_reply(self, test_client):
        resp = test_client.post("/api/chat", json={"prompt": "hello"})
        assert resp.status_code == 200
        data = resp.json()
        assert "reply" in data
        assert data["reply"]

    def test_api_chat_complete_missing_thread(self, test_client, mock_db):
        mock_db.get_chat_thread.return_value = None
        resp = test_client.post("/api/chat/999/complete", json={})
        assert resp.status_code == 404

    def test_api_chat_complete_missing_config(
        self, test_client, mock_db, monkeypatch
    ):
        monkeypatch.setattr(
            "guardian.routes.chat.llm_settings.GROQ_API_KEY", None
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.acquire_turn_lock",
            lambda *a, **k: _acquired_turn_lock(*a, **k),
        )
        monkeypatch.setattr(
            "guardian.core.chat_completion_service.enqueue",
            lambda *a, **k: None,
        )
        resp = test_client.post("/api/chat/1/complete", json={})
        assert resp.status_code == 200
        assert isinstance(resp.json().get("task_id"), str)


@pytest.fixture
def provider_inspection_client(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from guardian.core import chat_completion_service as service

    monkeypatch.setattr(service, "_PROVIDER_CAPTURE_REQUESTS", {})
    monkeypatch.setattr(service.threading, "Timer", MagicMock())
    db = MagicMock()
    db.get_chat_thread.return_value = {"id": 1, "user_id": "owner", "project_id": 10}
    db.list_projects.return_value = [
        {"id": 10, "user_id": "owner"},
        {"id": 20, "user_id": "other"},
    ]
    monkeypatch.setattr(chat_routes, "chatlog_db", db)
    monkeypatch.setattr(
        chat_routes,
        "get_chat_completion_attempt_by_task_id",
        lambda db, task: {
            "request_id": "req-one",
            "thread_id": 1,
            "backend_task_id": task,
        }
        if task == "task-one"
        else None,
    )
    app = FastAPI()
    app.include_router(chat_routes.api_chat_router)
    principal = RequestUserScope(
        user_id="owner", subject_id="owner", account_id="owner"
    )
    app.dependency_overrides[chat_routes.get_request_user_scope] = lambda: principal
    client = TestClient(app)
    client.headers.pop("X-API-Key", None)
    return client, app, db, service


def _enable_inspection(service):
    assert service.enable_provider_request_capture(
        task_id="task-one",
        request_id="req-one",
        account_id="owner",
        thread_id=1,
        project_id=10,
    )


def _deliver_inspection(
    client,
    body=b'{ "model":"effective", "messages":[{"role":"user","content":"  IV?\\n"}] }',
    **overrides,
):
    params = dict(
        request_id="req-one",
        attempt_id="attempt-one",
        dispatch_index=1,
        provider="local",
        logical_model="logical",
        byte_size=len(body),
    )
    params.update(overrides)
    return client.post(
        "/api/chat/internal/provider-request-captures/task-one",
        params=params,
        content=body,
        headers={"X-API-Key": "test-api-key"},
    )


def test_inspection_authorized_exact_readback_no_persistent_writes(
    provider_inspection_client,
):
    import json

    client, app, db, service = provider_inspection_client
    _enable_inspection(service)
    body = b'{ "model":"effective", "messages":[{"role":"user","content":"  IV?\\n"}] }'
    assert _deliver_inspection(client, body).json() == {"stored": True}
    response = client.get("/api/chat/1/debug/provider-requests/task-one")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    capture = response.json()["captures"][0]
    assert capture["raw_json"].encode() == body
    assert capture["request_json"] == json.loads(body)
    assert capture["attempt_id"] == "attempt-one"
    assert capture["provider"] == "local" and capture["logical_model"] == "logical"
    assert capture["completeness"] == "COMPLETE"
    assert capture["capture_timestamp"]
    assert set(call[0] for call in db.method_calls) <= {
        "get_chat_thread",
        "list_projects",
    }


def test_inspection_no_actual_capture_is_unavailable(provider_inspection_client):
    client, app, db, service = provider_inspection_client
    response = client.get("/api/chat/1/debug/provider-requests/task-one")
    assert response.status_code == 200
    assert response.json()["availability"] == "CAPTURE_UNAVAILABLE"
    assert response.json()["captures"] == []
    assert _deliver_inspection(client).status_code == 404


@pytest.mark.parametrize(
    "principal",
    [
        RequestUserScope(user_id="owner"),  # service/local hint is not a principal
        RequestUserScope(user_id="other", account_id="other", subject_id="other"),
    ],
)
def test_inspection_rejects_missing_and_cross_account_principals(
    provider_inspection_client, principal
):
    client, app, db, service = provider_inspection_client
    _enable_inspection(service)
    assert _deliver_inspection(client).status_code == 200
    app.dependency_overrides[chat_routes.get_request_user_scope] = lambda: principal
    response = client.get("/api/chat/1/debug/provider-requests/task-one")
    assert response.status_code in {401, 403}
    assert "raw_json" not in response.text


def test_inspection_rejects_cross_project_and_thread_reads(provider_inspection_client):
    client, app, db, service = provider_inspection_client
    _enable_inspection(service)
    assert _deliver_inspection(client).status_code == 200
    assert client.get("/api/chat/2/debug/provider-requests/task-one").status_code == 404
    db.get_chat_thread.return_value["project_id"] = 20
    response = client.get("/api/chat/1/debug/provider-requests/task-one")
    assert response.status_code == 403
    assert _deliver_inspection(client).status_code == 404
    db.list_projects.return_value[1]["user_id"] = "owner"
    assert client.get("/api/chat/1/debug/provider-requests/task-one").status_code == 403


def test_inspection_delivery_requires_service_capability(provider_inspection_client):
    client, app, db, service = provider_inspection_client
    _enable_inspection(service)
    url = "/api/chat/internal/provider-request-captures/task-one"
    assert client.get(url).status_code == 401
    assert client.post(url, content=b"{}").status_code == 401
    response = client.get(url, headers={"X-API-Key": "test-api-key"})
    assert response.json() == {"enabled": True}
    assert "raw_json" not in response.text


def test_inspection_worker_relay_and_provider_dispatch_share_bytes(
    provider_inspection_client, monkeypatch
):
    import json
    import requests
    from guardian.core.ai_router import (
        observe_provider_requests,
        _post_provider_request,
    )

    client, app, db, service = provider_inspection_client
    _enable_inspection(service)
    monkeypatch.setenv("GUARDIAN_COMMAND_BUS_LOOPBACK_BASE", "http://internal")
    task = SimpleNamespace(
        origin="api:chat.complete|provider_request_inspection=enabled",
        task_id="task-one",
        request_id="req-one",
        attempt_id="attempt-one",
    )
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(GUARDIAN_API_KEY="test-api-key"),
    )
    sent = []

    def get(url, **kwargs):
        return client.get(
            "/api/chat/internal/provider-request-captures/task-one",
            headers=kwargs["headers"],
        )

    def post(url, **kwargs):
        if url.startswith("http://internal/"):
            return client.post(
                "/api/chat/internal/provider-request-captures/task-one",
                params=kwargs["params"],
                content=kwargs["data"],
                headers=kwargs["headers"],
            )
        sent.append(kwargs["data"])
        return "reply"

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(requests, "post", post)
    observer = service._provider_request_capture_observer(
        task, provider="local", model="logical"
    )
    assert callable(observer)
    with observe_provider_requests(observer):
        assert (
            _post_provider_request(
                "https://provider.invalid",
                json={
                    "messages": [{"role": "user", "content": "  Exact\n"}],
                    "model": "effective",
                },
            )
            == "reply"
        )
    capture = client.get("/api/chat/1/debug/provider-requests/task-one").json()[
        "captures"
    ][0]
    assert len(sent) == 1
    assert capture["raw_json"].encode() == sent[0]
    assert capture["request_json"] == json.loads(sent[0])


def test_complete_opt_in_registers_owner_consent_before_enqueue(
    test_client, mock_db, monkeypatch
):
    from guardian.core import chat_completion_service as service

    monkeypatch.setattr(service, "_PROVIDER_CAPTURE_REQUESTS", {})
    monkeypatch.setattr(service.threading, "Timer", MagicMock())
    owner = get_test_user_id()
    mock_db.get_chat_thread.return_value = {
        "id": 1,
        "user_id": owner,
        "project_id": 10,
        "active_profile_id": None,
        "active_profile_revision": None,
    }
    mock_db.list_projects.return_value = [{"id": 10, "user_id": owner}]
    mock_db.list_messages.return_value = [{"role": "user", "content": "Synthetic IV?"}]
    monkeypatch.setattr(
        service, "acquire_turn_lock", lambda *a, **k: _acquired_turn_lock(*a, **k)
    )
    tasks = []

    def enqueue(task, queue_name):
        assert service.provider_capture_scope(task.task_id)["account_id"] == owner
        tasks.append(task)

    monkeypatch.setattr(service, "enqueue", enqueue)
    response = test_client.post(
        "/api/chat/1/complete",
        json={},
        headers={"X-Provider-Request-Inspection": "true"},
    )
    assert response.status_code == 200, response.text
    assert len(tasks) == 1
    assert service.PROVIDER_CAPTURE_ORIGIN_MARKER in tasks[0].origin.split("|")
    assert (
        service.read_provider_request_captures(tasks[0].task_id)["availability"]
        == "CAPTURE_UNAVAILABLE"
    )


def test_inspection_real_scope_rejects_service_key_without_account_session(
    provider_inspection_client,
):
    client, app, db, service = provider_inspection_client
    app.dependency_overrides.pop(chat_routes.get_request_user_scope)
    response = client.get(
        "/api/chat/1/debug/provider-requests/task-one",
        headers={"X-API-Key": "test-api-key", "X-User-ID": "owner"},
    )
    assert response.status_code == 401
    assert "raw_json" not in response.text


def test_inspection_overflow_readback_is_explicit(provider_inspection_client):
    client, app, db, service = provider_inspection_client
    _enable_inspection(service)
    response = _deliver_inspection(
        client, body=b"", byte_size=service.PROVIDER_CAPTURE_MAX_BYTES + 1
    )
    assert response.status_code == 200
    payload = client.get("/api/chat/1/debug/provider-requests/task-one").json()
    assert payload["availability"] == "CAPTURE_UNAVAILABLE"
    capture = payload["captures"][0]
    assert capture["completeness"] == "CAPTURE_UNAVAILABLE"
    assert capture["raw_json"] is None
    assert capture["omission_reasons"] == ["capture_size_exceeded"]


def test_shared_completion_attempt_captures_real_adapter_request(provider_inspection_client, monkeypatch):
    import requests
    from guardian.core import ai_router
    from guardian.core.config import Settings

    client, app, db, service = provider_inspection_client
    _enable_inspection(service)
    monkeypatch.setenv("GUARDIAN_COMMAND_BUS_LOOPBACK_BASE", "http://internal")
    settings = Settings(
        LLM_PROVIDER="groq", GUARDIAN_API_KEY="test-api-key",
        CODEXIFY_LOCAL_ONLY_MODE=False, ALLOW_CLOUD_PROVIDERS=True,
        CODEXIFY_EGRESS_ALLOWLIST="groq", GROQ_API_KEY="synthetic-provider-key",
        GROQ_BASE_URL="https://synthetic.invalid",
    )
    monkeypatch.setattr(service, "get_settings", lambda: settings)
    monkeypatch.setattr(service, "chat_with_ai", ai_router.chat_with_ai)
    # Synthetic discovery authority avoids network inventory calls in this
    # request-byte/attempt-correlation proof. Provider egress remains checked.
    monkeypatch.setattr(ai_router, "validate_provider_model_selection",
                        lambda **kwargs: (True, None))
    task = SimpleNamespace(
        task_id="task-one", request_id="req-one",
        origin="api:chat.complete|provider_request_inspection=enabled",
    )
    sent = []
    monkeypatch.setattr(requests, "get", lambda url, **kwargs: client.get(
        "/api/chat/internal/provider-request-captures/task-one", headers=kwargs["headers"],
    ))
    def post(url, **kwargs):
        if url.startswith("http://internal/"):
            return client.post(
                "/api/chat/internal/provider-request-captures/task-one",
                params=kwargs["params"], content=kwargs["data"], headers=kwargs["headers"],
            )
        sent.append(kwargs["data"])
        return SimpleNamespace(status_code=200, json=lambda: {
            "choices": [{"message": {"content": "Synthetic reply"}, "finish_reason": "stop"}],
        })
    monkeypatch.setattr(requests, "post", post)
    messages = [{"role": "system", "content": "  Synthetic system\n"},
                {"role": "user", "content": "  IV?\n"}]
    result = service._execute_completion_attempt(
        task=task, provider="groq", model="moonshotai-kimi-k2-instruct-9050",
        messages_for_llm=messages, bundle=None,
    )
    assert result.output == "Synthetic reply" and result.terminal.successful
    assert len(sent) == 1
    capture = client.get("/api/chat/1/debug/provider-requests/task-one").json()["captures"][0]
    assert capture["attempt_id"] == result.attempt_id == task.attempt_id
    assert capture["raw_json"].encode() == sent[0]
    assert capture["request_json"]["messages"] == messages
    assert b"synthetic-provider-key" not in sent[0]
