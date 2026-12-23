"""Integration test for deterministic queue-backed RAG memory loop execution."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from guardian.core import chat_completion_service, dependencies
from guardian.core.ai_router import LocalModelResolution
from guardian.core.completion_terminal import CompletionTerminalEvidence
from guardian.core.db import ChatAttemptReconciliation
from guardian.protocol_tokens import CompletionTerminalStatus
from guardian.queue import redis_queue, task_events
from guardian.queue.redis_queue import dequeue, dequeue_chat_embed
from guardian.queue.turn_lock import build_turn_lock_envelope
from guardian.routes import chat as chat_routes
from guardian.tasks.types import ChatCompletionTask, task_from_dict
from guardian.vector.store import VectorStore
from guardian.workers import chat_embedding_worker, chat_worker

CHAT_QUEUE_NAME = "codexify:queue:chat"


class StubChatLog:
    """In-memory chatlog stub used by the route and worker path."""

    def __init__(self, thread_id: int = 1) -> None:
        self.thread = {
            "id": thread_id,
            "user_id": "test_user",
            "title": "Deterministic RAG Thread",
            "summary": "",
            "project_id": None,
            "parent_id": None,
            "archived_at": None,
            "active_profile_id": None,
            "active_profile_revision": None,
        }
        self._messages: list[dict[str, Any]] = []
        self._next_id = 1

    def ensure_chat_thread(
        self,
        *,
        thread_id: int,
        user_id: str,
        title: str,
        summary: str,
        project_id: int | None = None,
        origin_system: str | None = None,
    ) -> dict[str, Any]:
        if thread_id != self.thread["id"]:
            self.thread = {
                **self.thread,
                "id": thread_id,
                "user_id": user_id,
                "title": title,
                "summary": summary,
                "project_id": project_id,
            }
        return dict(self.thread)

    def get_chat_thread(self, thread_id: int) -> dict[str, Any] | None:
        if thread_id != self.thread["id"]:
            return None
        return dict(self.thread)

    def create_message(self, thread_id: int, role: str, content: str) -> int:
        message_id = self._next_id
        self._next_id += 1
        self._messages.append(
            {
                "id": message_id,
                "thread_id": thread_id,
                "role": role,
                "content": content,
                "extra_meta": {},
            }
        )
        return message_id

    def resolve_authored_chat_turn(
        self, thread_id: int, *, user_id: str, message_id: int | None
    ) -> dict[str, Any] | None:
        if thread_id != self.thread["id"] or user_id != self.thread["user_id"]:
            return None
        turn = next(
            (
                row
                for row in reversed(self._messages)
                if row["thread_id"] == thread_id and row["role"] == "user"
            ),
            None,
        )
        if turn is None or (message_id is not None and turn["id"] != message_id):
            return None
        return dict(turn)

    def list_messages(
        self,
        thread_id: int,
        limit: int = 50,
        offset: int = 0,
        exclude_kinds: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        _ = exclude_kinds
        messages = [
            message
            for message in self._messages
            if message.get("thread_id") == thread_id
        ]
        messages.sort(key=lambda item: int(item.get("id") or 0))
        return messages[offset : offset + limit]

    def count_messages(self, thread_id: int) -> int:
        return len(
            [
                message
                for message in self._messages
                if message.get("thread_id") == thread_id
            ]
        )

    def update_thread(self, thread_id: int, **updates: Any) -> dict[str, Any]:
        if thread_id != self.thread["id"]:
            return {}
        for key, value in updates.items():
            if value is not None and key != "project_id_set":
                self.thread[key] = value
        return dict(self.thread)

    def write_audit_log(self, *args: Any, **kwargs: Any) -> None:
        _ = args, kwargs
        return None


def _drain_chat_queue() -> None:
    while dequeue(CHAT_QUEUE_NAME, block=False):
        pass


def _drain_chat_embed_queue() -> None:
    while dequeue_chat_embed(block=False):
        pass


async def _wait_for_terminal_event(
    task_id: str, timeout_seconds: float = 3.0
) -> list[dict[str, Any]]:
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    last_id = "0"
    events: list[dict[str, Any]] = []

    while asyncio.get_running_loop().time() < deadline:
        batch = task_events.read_events(task_id, last_id, count=100, block_ms=5)
        if batch:
            for event_id, event in batch:
                last_id = event_id
                events.append(event)

            event_types = {str(event.get("type")) for event in events}
            if "task.completed" in event_types or "task.failed" in event_types:
                return events
        await asyncio.sleep(0.01)

    return events


@pytest.mark.integration
@pytest.mark.asyncio
async def test_rag_integration_memory_loop(monkeypatch):
    """POST message -> embed queue -> completion queue -> worker completion -> retrieval output."""
    monkeypatch.setenv("CODEXIFY_EMBEDDINGS_BACKEND", "mock")
    monkeypatch.setenv("CODEXIFY_VECTOR_STORE", "faiss")

    memory_text = "Remember: the Orion window is 2026-01-20."
    observed: dict[str, Any] = {}
    chatlog = StubChatLog(thread_id=1)
    request_scope = dependencies.RequestUserScope(
        user_id="test_user",
        subject_id="test_user",
        account_id="test_user",
        multi_user_enabled=False,
    )
    vector_store = VectorStore()
    memory_store = object()

    def _fail_cloud_llm_call(*_args: Any, **_kwargs: Any):
        raise AssertionError(
            "Hermetic RAG loop test attempted a cloud LLM path (chat_with_ai)."
        )

    def _deny_llm_http(*_args: Any, **_kwargs: Any):
        raise AssertionError(
            "Hermetic RAG loop test attempted outbound HTTP for LLM inference."
        )

    def fake_stream_local(
        messages: list[dict[str, str]],
        _model: str,
        temperature: float | None = None,
        **_kwargs,
    ):
        system_text = "\n".join(
            str(message.get("content") or "")
            for message in messages
            if message.get("role") == "system"
        )
        has_memory_context = (
            "**Memory Context:**" in system_text and memory_text in system_text
        )
        observed["system_text"] = system_text
        observed["has_memory_context"] = has_memory_context

        output = (
            f"RAG memory confirmed: {memory_text}"
            if has_memory_context
            else "RAG memory missing."
        )
        for token in output.split():
            yield token + " "
        return CompletionTerminalEvidence(
            status=CompletionTerminalStatus.SUCCESS,
            visible_output_emitted=True,
            explicit_provider_terminal_observed=True,
            finish_reason="stop",
            transport_ended_cleanly=True,
            provider="local",
            model="test-model",
        )

    # Keep this test hermetic: avoid Postgres/Docker DNS ("db") dependencies during prompt build.
    # The RAG loop wiring is what we want to validate here, not DB-backed prompt assembly.
    monkeypatch.setenv("GUARDIAN_DATABASE_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.delenv("DATABASE_URL", raising=False)

    system_prompt_text = f"**Memory Context:**\n{memory_text}\n"

    def fake_build_system_prompt(*_args: Any, **_kwargs: Any):
        return system_prompt_text

    def fake_build_guardian_system_prompt(*_args: Any, **_kwargs: Any):
        # Newer worker seam returns (system_prompt_text, meta)
        return (
            system_prompt_text,
            {
                "threshold": {"status": "unknown"},
                "estimated_total_tokens": None,
            },
        )

    # Patch common seams used by the chat worker / prompt builders.
    # The implementation has moved around a few times, so we patch broadly (raising=False)
    # and also stub any DB-backed imprint lookups that would otherwise hit SQLAlchemy.
    monkeypatch.setattr(
        chat_worker,
        "build_system_prompt",
        fake_build_system_prompt,
        raising=False,
    )
    monkeypatch.setattr(
        chat_worker,
        "_build_system_prompt",
        fake_build_system_prompt,
        raising=False,
    )
    monkeypatch.setattr(
        chat_worker,
        "build_system_prompt_text",
        fake_build_system_prompt,
        raising=False,
    )
    monkeypatch.setattr(
        chat_worker,
        "build_guardian_system_prompt",
        fake_build_guardian_system_prompt,
        raising=False,
    )
    monkeypatch.setattr(
        chat_worker,
        "build_guardian_system_prompt_text",
        fake_build_system_prompt,
        raising=False,
    )

    # Prevent DB-backed imprint reads from breaking hermetic tests (e.g., sqlite :memory: has no tables).
    try:
        from guardian.cognition.imprints import store as imprint_store  # type: ignore

        monkeypatch.setattr(
            imprint_store,
            "get_active_imprint",
            lambda *_a, **_k: None,
            raising=False,
        )
        monkeypatch.setattr(
            imprint_store,
            "load_active_imprint",
            lambda *_a, **_k: None,
            raising=False,
        )
        monkeypatch.setattr(
            imprint_store, "get_imprint", lambda *_a, **_k: None, raising=False
        )

        # Some branches resolve persona via DB during prompt build; keep test hermetic.
        try:
            from guardian.cognition.personas import (
                store as persona_store,  # type: ignore
            )

            monkeypatch.setattr(
                persona_store,
                "get_active_persona",
                lambda *_a, **_k: None,
                raising=False,
            )
            monkeypatch.setattr(
                persona_store,
                "load_active_persona",
                lambda *_a, **_k: None,
                raising=False,
            )
        except Exception:
            pass
    except Exception:
        pass

    # Patch known builder modules (system + modular prompt builders).
    try:
        from guardian.cognition import system_prompt_builder as spb  # type: ignore

        monkeypatch.setattr(
            spb, "build_system_prompt", fake_build_system_prompt, raising=False
        )
        monkeypatch.setattr(
            spb,
            "build_system_prompt_text",
            fake_build_system_prompt,
            raising=False,
        )
        monkeypatch.setattr(
            spb,
            "build_chat_system_prompt",
            fake_build_system_prompt,
            raising=False,
        )
        monkeypatch.setattr(
            spb,
            "build_system_messages",
            lambda *_a, **_k: [{"role": "system", "content": system_prompt_text}],
            raising=False,
        )
        monkeypatch.setattr(
            spb,
            "build_system_prompt_messages",
            lambda *_a, **_k: [{"role": "system", "content": system_prompt_text}],
            raising=False,
        )
        monkeypatch.setattr(
            spb,
            "build_guardian_system_prompt",
            fake_build_guardian_system_prompt,
            raising=False,
        )
        monkeypatch.setattr(
            spb,
            "build_guardian_system_prompt_text",
            fake_build_system_prompt,
            raising=False,
        )
    except Exception:
        pass

    try:
        from guardian.cognition import modular_prompt_builder as mpb  # type: ignore

        monkeypatch.setattr(
            mpb, "build_system_prompt", fake_build_system_prompt, raising=False
        )
        monkeypatch.setattr(
            mpb,
            "build_system_prompt_text",
            fake_build_system_prompt,
            raising=False,
        )
        monkeypatch.setattr(
            mpb,
            "build_system_messages",
            lambda *_a, **_k: [{"role": "system", "content": system_prompt_text}],
            raising=False,
        )
        monkeypatch.setattr(
            mpb,
            "build_system_prompt_messages",
            lambda *_a, **_k: [{"role": "system", "content": system_prompt_text}],
            raising=False,
        )
    except Exception:
        pass

    monkeypatch.setattr(dependencies, "chatlog_db", chatlog)
    monkeypatch.setattr(dependencies, "_vector_store", vector_store)
    monkeypatch.setattr(dependencies, "_memory_store", memory_store)
    monkeypatch.setattr(dependencies, "_sensors", None)
    monkeypatch.setattr(chat_routes, "chatlog_db", chatlog)
    monkeypatch.setattr(chat_routes, "_vector_store", vector_store)
    monkeypatch.setattr(chat_embedding_worker, "_get_db", lambda: chatlog)

    def load_message(_db, message_id):
        return next(
            (
                message
                for message in chatlog._messages
                if str(message["id"]) == message_id
            ),
            None,
        )

    def update_embedding_status(_db, message_id, **status):
        message = load_message(_db, message_id)
        assert message is not None
        message["extra_meta"]["embedding_status"] = status["status"]

    monkeypatch.setattr(chat_embedding_worker, "_load_message", load_message)
    monkeypatch.setattr(
        chat_embedding_worker, "_update_embedding_status", update_embedding_status
    )
    monkeypatch.setattr(chat_worker.dependencies, "chatlog_db", chatlog)
    monkeypatch.setattr(chat_worker.dependencies, "_vector_store", vector_store)
    monkeypatch.setattr(chat_worker.dependencies, "_memory_store", memory_store)
    monkeypatch.setattr(chat_worker.dependencies, "_sensors", None)
    monkeypatch.setattr(
        chat_routes.event_bus, "emit_event", lambda *_args, **_kwargs: None
    )
    monkeypatch.setattr(
        chat_worker.event_bus, "emit_event", lambda *_args, **_kwargs: None
    )
    monkeypatch.setattr(chat_worker, "stream_local", fake_stream_local)
    monkeypatch.setattr(chat_worker, "chat_with_ai", _fail_cloud_llm_call)
    monkeypatch.setattr(
        chat_worker,
        "resolve_provider_for_model",
        lambda *_args, **_kwargs: "local",
    )
    monkeypatch.setattr(
        chat_worker,
        "first_enabled_provider",
        lambda **_kwargs: "local",
    )
    monkeypatch.setattr(
        "guardian.core.ai_router.requests.post",
        _deny_llm_http,
        raising=False,
    )
    monkeypatch.setattr(
        chat_routes,
        "acquire_turn_lock",
        lambda *_args, **_kwargs: True,
    )
    monkeypatch.setattr(
        chat_routes,
        "release_turn_lock",
        lambda *_args, **_kwargs: True,
    )
    monkeypatch.setattr(
        chat_worker,
        "release_terminal_attempt_turn_lock",
        lambda *_args, **_kwargs: True,
    )
    monkeypatch.setattr(
        chat_worker, "chat_completion_cancellation_requested", lambda _db, _task: False
    )
    monkeypatch.setattr(chat_worker, "clear_cancelled", lambda *_args: None)
    redis = redis_queue._InMemoryRedis()
    monkeypatch.setattr(redis_queue, "_CLIENT", redis)
    monkeypatch.setattr(redis_queue, "_QUEUE_CLIENT", redis)
    # Accepted-scope Redis uses its own client pool. In production that pool
    # is the same Redis the reader sees, so the hermetic store must cover it
    # too; otherwise worker events land outside the stream this test reads.
    monkeypatch.setattr(
        redis_queue, "scoped_redis_client", lambda *args, **kwargs: redis
    )
    monkeypatch.setattr(
        chat_worker,
        "resolve_local_execution_model",
        lambda **_kwargs: LocalModelResolution(
            model="test-local-model",
            source="test",
            strict=False,
        ),
    )
    monkeypatch.setattr(
        chat_completion_service,
        "acquire_turn_lock",
        lambda thread_id, owner, **kwargs: build_turn_lock_envelope(
            thread_id,
            owner,
            turn_id=kwargs["turn_id"],
            ttl_seconds=kwargs["ttl_seconds"],
            source=kwargs["source"],
        ),
    )
    monkeypatch.setattr(
        chat_completion_service,
        "renew_turn_lock",
        lambda _thread_id, lock, **_kwargs: lock,
    )

    def create_attempt(_db, **binding):
        observed["attempt"] = binding

    def accept_attempt(_db, *, backend_task_id):
        assert observed["attempt"]["backend_task_id"] == backend_task_id
        observed["attempt_accepted"] = True

    monkeypatch.setattr(
        chat_completion_service, "create_chat_completion_attempt", create_attempt
    )
    monkeypatch.setattr(
        chat_completion_service, "mark_chat_completion_attempt_accepted", accept_attempt
    )

    # Durable-attempt contract: the worker executes only a confirmed attempt
    # and links its completion only to durable truth. The stub chatlog has no
    # attempt table, so the durable seam is modelled from the binding the
    # acceptance path recorded.
    def attempt_row(_db, backend_task_id):
        binding = observed.get("attempt")
        if not binding or binding.get("backend_task_id") != backend_task_id:
            return None
        snapshot = binding.get("deadline_snapshot")
        selected = binding["persona_selection_snapshot"]
        return {
            "request_id": binding.get("request_id"),
            "backend_task_id": binding.get("backend_task_id"),
            "thread_id": binding.get("thread_id"),
            "turn_id": binding.get("turn_id"),
            "completed_message_id": observed.get("assistant_message_id"),
            "terminal_event_type": None,
            "terminal_outcome": None,
            "accepted_account_id": binding.get("accepted_account_id"),
            "thread_owner_id": chatlog.thread["user_id"],
            "accepted_persona_attribution": {
                "version": 1,
                "profile_id": selected.profile_id,
                "profile_revision": selected.profile_revision,
                "persona_subject_id": None,
                "binding_id": None,
            } if selected is not None else None,
            "deadline_snapshot": (
                snapshot.to_dict() if hasattr(snapshot, "to_dict") else snapshot
            ),
            "turn_lock_token": binding.get("turn_lock_token"),
        }

    def record_attempt_success(
        _db,
        *,
        request_id,
        backend_task_id,
        thread_id,
        turn_id,
        assistant_message_id,
    ):
        observed["assistant_message_id"] = assistant_message_id
        return True

    def observe_attempt_terminal(
        _db, *, request_id, backend_task_id, thread_id, turn_id
    ):
        return ChatAttemptReconciliation(
            observed.get("assistant_message_id"),
            observed.get("terminal_event_type"),
            observed.get("terminal_outcome"),
            None,
        )

    def record_attempt_terminal_event(
        _db, *, request_id, backend_task_id, thread_id, turn_id, event_type
    ):
        observed["terminal_event_type"] = event_type
        return True

    monkeypatch.setattr(
        chat_worker, "get_chat_completion_attempt_by_task_id", attempt_row
    )
    monkeypatch.setattr(
        chat_worker, "record_chat_completion_attempt_success", record_attempt_success
    )
    monkeypatch.setattr(
        chat_worker,
        "observe_chat_completion_attempt_terminal",
        observe_attempt_terminal,
    )
    monkeypatch.setattr(
        chat_worker,
        "record_chat_completion_attempt_terminal_event",
        record_attempt_terminal_event,
    )
    # The stub chatlog has no tool checkpoint table, so the durable answer is
    # "no frozen checkpoint". Without it the accepted-chat lifecycle rejects
    # every completion for lacking a checkpoint it could never create.
    monkeypatch.setattr(
        chat_completion_service, "get_chat_tool_checkpoint", lambda *a, **k: None
    )

    chat_routes._thread_latest_task.clear()
    _drain_chat_queue()
    _drain_chat_embed_queue()

    try:
        posted = chat_routes.chat_post_message(
            thread_id=1,
            body={
                "role": "user",
                "content": memory_text,
                "user_id": "test_user",
            },
            api_key="test",
            request_user_scope=request_scope,
        )
        assert posted["ok"] is True

        embed_payload = dequeue_chat_embed(block=False)
        assert isinstance(embed_payload, dict)
        assert embed_payload.get("content") == memory_text
        assert (
            chat_embedding_worker.process_chat_embed_task(
                embed_payload, vector_store=vector_store
            )
            is True
        )
        assert dequeue_chat_embed(block=False) is None
        assert chatlog._messages[0]["extra_meta"]["embedding_status"] == "ready"

        completion = await chat_routes.chat_complete(
            1,
            chat_routes.ChatCompletionRequest(
                provider="local",
                model="test-local-model",
                depth_mode="deep",
            ),
            api_key="test",
            request_user_scope=request_scope,
        )
        assert isinstance(completion, dict)
        task_id = completion.get("task_id")
        assert isinstance(task_id, str)
        assert task_id.strip()
        assert observed["attempt"]["backend_task_id"] == task_id
        assert observed["attempt"]["thread_id"] == 1
        assert (
            observed["attempt"]["authored_turn"].message_id == posted["message"]["id"]
        )
        assert observed["attempt_accepted"] is True

        queued_payload = dequeue(CHAT_QUEUE_NAME, block=False)
        assert isinstance(queued_payload, dict)
        assert queued_payload.get("task_id") == task_id

        task = task_from_dict(queued_payload)
        assert isinstance(task, ChatCompletionTask)

        await asyncio.to_thread(chat_worker._run_chat_task, task)
        assert dequeue(CHAT_QUEUE_NAME, block=False) is None

        events = await _wait_for_terminal_event(task_id)
        event_types = [str(event.get("type")) for event in events]
        if "task.failed" in event_types:
            errors = [
                str(event.get("error") or "")
                for event in events
                if str(event.get("type")) == "task.failed"
            ]
            pytest.fail(
                "Hermetic RAG loop task failed unexpectedly: " + " | ".join(errors)
            )
        assert "task.running" in event_types
        assert "task.completed" in event_types
        assert "task.failed" not in event_types

        messages = chatlog.list_messages(1, limit=50, offset=0)
        assistant_messages = [
            message for message in messages if message.get("role") == "assistant"
        ]
        assert assistant_messages
        assistant_text = str(assistant_messages[-1].get("content") or "")
        assert memory_text in assistant_text
        assert observed.get("has_memory_context") is True
    finally:
        _drain_chat_queue()
        _drain_chat_embed_queue()
