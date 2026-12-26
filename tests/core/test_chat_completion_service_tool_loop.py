from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI

from guardian.command_bus import invoke as command_invoke
from guardian.command_bus.store import CommandBusStore
from guardian.core import chat_completion_service
from guardian.core.account_history_recall import (
    GRANT_EXCLUSIONS,
    MODEL_EXPOSED_ORIGIN_SYSTEM,
    RECALL_PURPOSE,
    HistoryRecallCapabilityContext,
    HistoryRecallGrant,
)
from guardian.core.completion_terminal import CompletionTerminalEvidence
from guardian.protocol_tokens import (
    CompletionTerminalStatus,
    ToolLoopStopReason,
    ToolTurnState,
)
from guardian.providers.deepseek_adapter import DeepSeekResponse
from guardian.providers.whooshd_control_plane import parse_whooshd_runtime_provenance
from guardian.providers.whooshd_qualification import (
    STAGE_2D_GEMMA_4_12B_IT_QAT_4BIT_RECORD,
)
from guardian.providers.whooshd_tool_adapter import (
    WhooshdStructuredResponse,
    WhooshdStructuredTransportError,
)
from guardian.routes import command_bus as command_bus_routes
from guardian.tasks.chat_deadline import build_accepted_chat_task_deadline
from guardian.tasks.types import ChatCompletionTask
from guardian.tools.chat_exposure import HISTORY_SEARCH_COMMAND_ID


def _build_task(
    *,
    task_id: str = "task-tool-loop",
    thread_id: int = 7,
) -> ChatCompletionTask:
    task = ChatCompletionTask(
        user_id="local",
        task_id=task_id,
        thread_id=thread_id,
        provider="groq",
        model="mock-model",
        origin="api:chat.complete|turn_id=11111111-1111-4111-8111-111111111111",
    )
    for name, value in (
        build_accepted_chat_task_deadline(datetime.now(timezone.utc)).to_dict().items()
    ):
        setattr(task, name, value)
    task.latest_turn_message_id = 2
    task.turn_id = "11111111-1111-4111-8111-111111111111"
    return task


def _seed_service(
    monkeypatch: pytest.MonkeyPatch,
    *,
    provider: str = "groq",
    model: str = "mock-model",
):
    monkeypatch.setattr(
        chat_completion_service,
        "get_settings",
        lambda: SimpleNamespace(),
    )
    monkeypatch.setattr(
        chat_completion_service,
        "build_sanitized_payload_summary",
        lambda messages, bundle, provider, model, **_kwargs: {
            "message_count": len(messages),
            "resolved_provider": provider,
            "resolved_model": model,
        },
    )
    monkeypatch.setattr(
        chat_completion_service,
        "_apply_image_attachment_routing",
        lambda messages, **kwargs: (
            messages,
            {
                "image_routing_path": "none",
                "image_attachment_count": 0,
                "derived_image_context_injected": False,
            },
        ),
    )
    monkeypatch.setattr(
        chat_completion_service,
        "_task_routing_debug_metadata",
        lambda _task: {},
    )
    monkeypatch.setattr(
        chat_completion_service,
        "_command_bus_app",
        lambda: SimpleNamespace(name="command-bus-app"),
    )

    async def _build_messages(_task):
        return (
            [{"role": "user", "content": "What changed?"}],
            provider,
            model,
            {"_prompt_meta": {}},
            {"source_mode": "project", "effective_policy": None},
        )

    monkeypatch.setattr(
        chat_completion_service,
        "build_messages_for_llm",
        _build_messages,
    )
    checkpoints: dict[str, dict[str, Any]] = {}

    def _freeze(_db, **values):
        request_id = values["request_id"]
        existing = checkpoints.get(request_id)
        if existing is None:
            existing = {
                "tool_turn_id": f"tool-turn-{request_id}",
                "command_id": values["command_id"],
                "args_hash": values["args_hash"],
            }
            checkpoints[request_id] = existing
        elif (existing["command_id"], existing["args_hash"]) != (
            values["command_id"],
            values["args_hash"],
        ):
            raise chat_completion_service.ChatToolCheckpointError(
                "tool_decision_conflict"
            )
        return existing

    monkeypatch.setattr(chat_completion_service, "freeze_chat_tool_decision", _freeze)
    monkeypatch.setattr(
        chat_completion_service,
        "get_chat_tool_checkpoint",
        lambda _db, **values: checkpoints.get(values["request_id"]),
    )
    return checkpoints


def _whooshd_stage_2e_response(
    content: str,
    *,
    command_id: str = "op::lookup_widget",
) -> WhooshdStructuredResponse:
    record = STAGE_2D_GEMMA_4_12B_IT_QAT_4BIT_RECORD
    material = record.material
    runtime_provenance = parse_whooshd_runtime_provenance(
        {
            "schema_version": "whooshd.runtime.v1",
            "request_id": "req-stage2e",
            "requested_model_id": "gemma-4-12b-it-qat-4bit",
            "advertised_model_id": "gemma-4-12b-it-qat-4bit",
            "resolved_model_id": "gemma-4-12b-it-qat-4bit",
            "backend_reported_model_id": "gemma-4-12b-it-qat-4bit",
            "runtime_kind": "mlx_vlm",
            "adapter_name": "mlx-vlm",
            "resolution_source": "authoritative_registry",
            "execution_mode": "managed_sidecar",
            "streaming": False,
            "queued": False,
            "batched": False,
            "model_lifecycle": "ready",
            "whooshd_version": "0.1.0rc1",
            "qualification_attestation": {
                "attestation_schema_version": material.attestation_schema_version,
                "canonicalization_profile": material.canonicalization_profile,
                "digest_algorithm": record.digest_algorithm,
                "attestation_digest": record.expected_attestation_digest,
                "invocation_model_id": material.invocation_model_id,
                "resolved_model_id": material.resolved_model_id,
                "runtime_kind": material.runtime_kind,
                "adapter_name": material.adapter_name,
            },
        }
    )
    assert runtime_provenance is not None
    return WhooshdStructuredResponse(
        content=content,
        raw_payload={"choices": [{"message": {"content": content}}]},
        runtime_provenance=runtime_provenance,
        response_correlation=None,
        command_id=command_id,
        argument_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["widget_id"],
            "properties": {"widget_id": {"type": "string", "enum": ["alpha"]}},
        },
    )


def _whooshd_stage_2e_tool() -> dict[str, Any]:
    return {
        "command_id": "op::lookup_widget",
        "description": "Return a synthetic widget status.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["widget_id"],
            "properties": {"widget_id": {"type": "string", "enum": ["alpha"]}},
        },
    }


def test_ordinary_chat_reaches_deepseek_provider_with_no_effective_tools(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(monkeypatch, provider="deepseek")
    task = _build_task(task_id="task-no-effective-tools")
    task.provider = "deepseek"

    provider_tools: list[Any] = []

    def _chat_with_ai(_messages, **kwargs):
        provider_tools.append(kwargs.get("tools"))
        return DeepSeekResponse(
            content="plain answer",
            reasoning_content=None,
            tool_calls=[],
            raw_assistant_message={
                "role": "assistant",
                "content": "plain answer",
            },
            raw_payload={},
        )

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", _chat_with_ai)

    result = chat_completion_service.run_chat_completion_task(
        task,
        persist_assistant_message=False,
    )

    assert task.tools is None
    assert provider_tools == [None]
    assert result["assistant_text"] == "plain answer"
    assert result["payload_summary"]["toolTurnState"] == "idle"


def test_whooshd_structured_tool_turn_executes_once_and_uses_adapter_continuation(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(
        monkeypatch,
        provider="local",
        model="gemma-4-12b-it-qat-4bit",
    )
    monkeypatch.setattr(
        chat_completion_service,
        "get_settings",
        lambda: SimpleNamespace(LOCAL_PROVIDER_VENDOR="whooshd"),
    )
    task = _build_task(task_id="task-whooshd-structured")
    task.provider = "local"
    task.model = "gemma-4-12b-it-qat-4bit"
    task.tools = [_whooshd_stage_2e_tool()]

    command_calls: list[Any] = []
    monkeypatch.setattr(
        chat_completion_service,
        "execute_invoke",
        lambda *, payload, **_kwargs: command_calls.append(payload)
        or {
            "run_id": "run-whooshd",
            "status": "completed",
            "inline_result": {"status": "green"},
        },
    )
    provider_calls: list[tuple[list[dict[str, Any]], dict[str, Any]]] = []

    def _chat_with_ai(messages, **kwargs):
        provider_calls.append(([dict(message) for message in messages], kwargs))
        if len(provider_calls) == 1:
            return _whooshd_stage_2e_response(
                '{"kind":"tool_decision","text":null,"command_id":"op::lookup_widget","arguments":{"widget_id":"alpha"}}'
            )
        return _whooshd_stage_2e_response(
            '{"kind":"assistant","text":"Widget alpha is green.","command_id":null,"arguments":{}}'
        )

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", _chat_with_ai)
    result = chat_completion_service.run_chat_completion_task(
        task,
        persist_assistant_message=False,
    )

    assert len(command_calls) == 1
    assert command_calls[0].command_id == "op::lookup_widget"
    assert len(provider_calls) == 2
    assert provider_calls[0][1]["tools"] == task.tools
    continuation = provider_calls[1][0]
    assert continuation[-2] == {
        "role": "assistant",
        "content": '{"kind":"tool_decision","text":null,"command_id":"op::lookup_widget","arguments":{"widget_id":"alpha"}}',
    }
    assert continuation[-1]["role"] == "user"
    assert "Whoosh'd structured tool result:" in continuation[-1]["content"]
    assert "tool_call_id" not in continuation[-1]["content"]
    assert result["assistant_text"] == "Widget alpha is green."
    assert result["payload_summary"]["toolTurnState"] == "completed"
    assert result["payload_summary"]["loopStopReason"] == "tool_turn_completed"


def test_whooshd_structured_valid_transport_still_hits_stage_1_authority_gate(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(
        monkeypatch,
        provider="local",
        model="gemma-4-12b-it-qat-4bit",
    )
    monkeypatch.setattr(
        chat_completion_service,
        "get_settings",
        lambda: SimpleNamespace(LOCAL_PROVIDER_VENDOR="whooshd"),
    )
    task = _build_task(task_id="task-whooshd-unadvertised")
    task.provider = "local"
    task.model = "gemma-4-12b-it-qat-4bit"
    task.tools = [{**_whooshd_stage_2e_tool(), "command_id": "op::advertised"}]
    command_calls: list[Any] = []
    monkeypatch.setattr(
        chat_completion_service,
        "execute_invoke",
        lambda *args, **kwargs: command_calls.append((args, kwargs)),
    )
    monkeypatch.setattr(
        chat_completion_service,
        "chat_with_ai",
        lambda *_args, **_kwargs: _whooshd_stage_2e_response(
            '{"kind":"tool_decision","text":null,"command_id":"op::returned","arguments":{"widget_id":"alpha"}}',
            command_id="op::returned",
        ),
    )

    with pytest.raises(chat_completion_service.ToolLoopExecutionError) as exc:
        chat_completion_service.run_chat_completion_task(
            task,
            persist_assistant_message=False,
        )

    assert command_calls == []
    assert exc.value.metadata["loopStopReason"] == "tool_command_blocked"


def test_whooshd_structured_provenance_mismatch_blocks_before_execute_invoke(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(
        monkeypatch,
        provider="local",
        model="gemma-4-12b-it-qat-4bit",
    )
    monkeypatch.setattr(
        chat_completion_service,
        "get_settings",
        lambda: SimpleNamespace(LOCAL_PROVIDER_VENDOR="whooshd"),
    )
    task = _build_task(task_id="task-whooshd-provenance-mismatch")
    task.provider = "local"
    task.model = "gemma-4-12b-it-qat-4bit"
    task.tools = [_whooshd_stage_2e_tool()]
    command_calls: list[Any] = []
    monkeypatch.setattr(
        chat_completion_service,
        "execute_invoke",
        lambda *args, **kwargs: command_calls.append((args, kwargs)),
    )
    response = _whooshd_stage_2e_response(
        '{"kind":"tool_decision","text":null,"command_id":"op::lookup_widget","arguments":{"widget_id":"alpha"}}'
    )
    provenance = response.runtime_provenance
    assert provenance is not None
    monkeypatch.setattr(
        chat_completion_service,
        "chat_with_ai",
        lambda *_args, **_kwargs: replace(
            response,
            runtime_provenance=replace(
                provenance,
                resolved_model_id="another-model",
            ),
        ),
    )

    with pytest.raises(WhooshdStructuredTransportError, match="provenance"):
        chat_completion_service.run_chat_completion_task(
            task,
            persist_assistant_message=False,
        )

    assert command_calls == []


def test_whooshd_structured_qualification_mismatch_blocks_before_execute_invoke(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(
        monkeypatch,
        provider="local",
        model="gemma-4-12b-it-qat-4bit",
    )
    monkeypatch.setattr(
        chat_completion_service,
        "get_settings",
        lambda: SimpleNamespace(LOCAL_PROVIDER_VENDOR="whooshd"),
    )
    task = _build_task(task_id="task-whooshd-qualification-mismatch")
    task.provider = "local"
    task.model = "gemma-4-12b-it-qat-4bit"
    task.tools = [_whooshd_stage_2e_tool()]
    command_calls: list[Any] = []
    monkeypatch.setattr(
        chat_completion_service,
        "execute_invoke",
        lambda *args, **kwargs: command_calls.append((args, kwargs)),
    )
    response = _whooshd_stage_2e_response(
        '{"kind":"tool_decision","text":null,"command_id":"op::lookup_widget","arguments":{"widget_id":"alpha"}}'
    )
    provenance = response.runtime_provenance
    assert provenance is not None
    monkeypatch.setattr(
        chat_completion_service,
        "chat_with_ai",
        lambda *_args, **_kwargs: replace(
            response,
            runtime_provenance=replace(
                provenance,
                qualification_attestation=replace(
                    provenance.qualification_attestation,
                    attestation_digest="sha256:" + "0" * 64,
                ),
            ),
        ),
    )

    with pytest.raises(WhooshdStructuredTransportError, match="mismatch"):
        chat_completion_service.run_chat_completion_task(
            task,
            persist_assistant_message=False,
        )

    assert command_calls == []


def test_whooshd_structured_insufficient_evidence_blocks_before_execute_invoke(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(
        monkeypatch,
        provider="local",
        model="gemma-4-12b-it-qat-4bit",
    )
    monkeypatch.setattr(
        chat_completion_service,
        "get_settings",
        lambda: SimpleNamespace(LOCAL_PROVIDER_VENDOR="whooshd"),
    )
    task = _build_task(task_id="task-whooshd-insufficient-evidence")
    task.provider = "local"
    task.model = "gemma-4-12b-it-qat-4bit"
    task.tools = [_whooshd_stage_2e_tool()]
    command_calls: list[Any] = []
    monkeypatch.setattr(
        chat_completion_service,
        "execute_invoke",
        lambda *args, **kwargs: command_calls.append((args, kwargs)),
    )
    response = _whooshd_stage_2e_response(
        '{"kind":"tool_decision","text":null,"command_id":"op::lookup_widget","arguments":{"widget_id":"alpha"}}'
    )
    provenance = response.runtime_provenance
    assert provenance is not None
    monkeypatch.setattr(
        chat_completion_service,
        "chat_with_ai",
        lambda *_args, **_kwargs: replace(
            response,
            runtime_provenance=replace(
                provenance,
                qualification_attestation=None,
            ),
        ),
    )

    with pytest.raises(WhooshdStructuredTransportError, match="insufficient_evidence"):
        chat_completion_service.run_chat_completion_task(
            task,
            persist_assistant_message=False,
        )

    assert command_calls == []


def test_whooshd_structured_second_tool_decision_keeps_one_turn_hard_stop(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(
        monkeypatch,
        provider="local",
        model="gemma-4-12b-it-qat-4bit",
    )
    monkeypatch.setattr(
        chat_completion_service,
        "get_settings",
        lambda: SimpleNamespace(LOCAL_PROVIDER_VENDOR="whooshd"),
    )
    task = _build_task(task_id="task-whooshd-limit")
    task.provider = "local"
    task.model = "gemma-4-12b-it-qat-4bit"
    task.tools = [_whooshd_stage_2e_tool()]
    command_calls: list[Any] = []
    monkeypatch.setattr(
        chat_completion_service,
        "execute_invoke",
        lambda *, payload, **_kwargs: command_calls.append(payload)
        or {
            "run_id": "run-whooshd-limit",
            "status": "completed",
            "inline_result": {"ok": True},
        },
    )
    monkeypatch.setattr(
        chat_completion_service,
        "chat_with_ai",
        lambda *_args, **_kwargs: _whooshd_stage_2e_response(
            '{"kind":"tool_decision","text":null,"command_id":"op::lookup_widget","arguments":{"widget_id":"alpha"}}'
        ),
    )

    with pytest.raises(chat_completion_service.ToolLoopExecutionError) as exc:
        chat_completion_service.run_chat_completion_task(
            task,
            persist_assistant_message=False,
        )

    assert len(command_calls) == 1
    assert exc.value.metadata["loopStopReason"] == "tool_turn_limit_reached"
    assert exc.value.metadata["toolTurnState"] == "limit_reached"


def test_whooshd_ordinary_chat_with_no_tools_keeps_stream_path(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(
        monkeypatch,
        provider="local",
        model="gemma-4-12b-it-qat-4bit",
    )
    monkeypatch.setattr(
        chat_completion_service,
        "get_settings",
        lambda: SimpleNamespace(LOCAL_PROVIDER_VENDOR="whooshd"),
    )
    task = _build_task(task_id="task-whooshd-ordinary")
    task.provider = "local"
    task.model = "gemma-4-12b-it-qat-4bit"
    stream_calls: list[dict[str, Any]] = []

    def _stream_local(_messages, _model, **kwargs):
        stream_calls.append(kwargs)

        def _stream():
            yield "ordinary local answer"
            return CompletionTerminalEvidence(
                status=CompletionTerminalStatus.SUCCESS,
                visible_output_emitted=True,
                explicit_provider_terminal_observed=True,
                finish_reason="stop",
                transport_ended_cleanly=True,
                provider="local",
                model="gemma-4-12b-it-qat-4bit",
            )

        return _stream()

    monkeypatch.setattr(chat_completion_service, "stream_local", _stream_local)
    monkeypatch.setattr(
        chat_completion_service,
        "chat_with_ai",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("ordinary no-tools local chat must stream")
        ),
    )

    result = chat_completion_service.run_chat_completion_task(
        task,
        persist_assistant_message=False,
    )

    assert task.tools is None
    assert len(stream_calls) == 1
    assert result["assistant_text"] == "ordinary local answer"


def test_plain_answer_path_skips_command_bus(monkeypatch: pytest.MonkeyPatch):
    _seed_service(monkeypatch)
    task = _build_task()

    command_bus_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        chat_completion_service,
        "execute_invoke",
        lambda *args, **kwargs: command_bus_calls.append(
            {"args": args, "kwargs": kwargs}
        )
        or (_ for _ in ()).throw(AssertionError("command bus should not run")),
    )

    chat_calls: list[list[dict[str, Any]]] = []

    def _chat_with_ai(messages, **_kwargs):
        chat_calls.append([dict(message) for message in messages])
        return "plain answer"

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", _chat_with_ai)

    result = chat_completion_service.run_chat_completion_task(
        task,
        persist_assistant_message=False,
    )

    assert not command_bus_calls
    assert len(chat_calls) == 1
    assert result["assistant_text"] == "plain answer"
    assert result["payload_summary"]["messageId"] == 2
    assert result["payload_summary"]["requestId"] == task.request_id
    assert task.request_id != task.task_id
    assert result["payload_summary"]["toolTurnId"] is None
    assert result["payload_summary"]["toolTurnState"] == "idle"
    assert result["payload_summary"]["loopStopReason"] == "plain_answer"
    assert result["payload_summary"]["commandRunId"] is None
    assert result["payload_summary"]["toolTurnState"] == "idle"
    assert result["payload_summary"]["loopStopReason"] == "plain_answer"


def test_single_tool_decision_path_invokes_command_bus_once_and_reinjects_result(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(monkeypatch)
    task = _build_task(task_id="task-tool-decision")
    task.tools = [{"command_id": "op::echo", "description": "echo"}]

    command_calls: list[dict[str, Any]] = []

    def _execute_invoke(*, payload, **_kwargs):
        command_calls.append({"payload": payload})
        return {
            "run_id": "run-123",
            "status": "completed",
            "invoke_version": "1.0",
            "manifest_version": "1.0",
            "events_url": "/api/guardian/commands/runs/run-123/events?after_seq=0",
            "inline_result": {"summary": "command result"},
        }

    monkeypatch.setattr(chat_completion_service, "execute_invoke", _execute_invoke)

    chat_calls: list[list[dict[str, Any]]] = []

    def _chat_with_ai(messages, **_kwargs):
        snapshot = [dict(message) for message in messages]
        chat_calls.append(snapshot)
        if len(chat_calls) == 1:
            return (
                '{"type":"tool_decision","command_id":"op::echo","arguments":'
                '{"body":{"value":"alpha"}}}'
            )
        return "final answer"

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", _chat_with_ai)

    result = chat_completion_service.run_chat_completion_task(
        task,
        persist_assistant_message=False,
    )

    assert len(command_calls) == 1
    assert len(chat_calls) == 2
    assert command_calls[0]["payload"].command_id == "op::echo"
    assert result["assistant_text"] == "final answer"
    assert result["payload_summary"]["toolTurnId"] is not None
    assert result["payload_summary"]["toolTurnState"] == "completed"
    assert result["payload_summary"]["loopStopReason"] == "tool_turn_completed"
    assert result["payload_summary"]["commandRunId"] == "run-123"
    assert result["payload_summary"]["toolTurnState"] == "completed"
    assert result["payload_summary"]["loopStopReason"] == "tool_turn_completed"
    assert result["payload_summary"]["commandRunId"] == "run-123"
    assert any(
        message["content"].startswith("Tool result injection:\n")
        for message in chat_calls[1]
        if message.get("role") == "system"
    )
    assert (
        len(
            [
                message
                for message in chat_calls[1]
                if message.get("role") == "system"
                and str(message.get("content") or "").startswith(
                    "Tool result injection:\n"
                )
            ]
        )
        == 1
    )


def test_second_tool_decision_hard_stops_after_one_bounded_turn(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(monkeypatch)
    task = _build_task(task_id="task-tool-limit")
    task.tools = [{"command_id": "op::echo", "description": "echo"}]

    command_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        chat_completion_service,
        "execute_invoke",
        lambda *args, **kwargs: command_calls.append({"args": args, "kwargs": kwargs})
        or {
            "run_id": "run-456",
            "status": "completed",
            "invoke_version": "1.0",
            "manifest_version": "1.0",
            "events_url": "/api/guardian/commands/runs/run-456/events?after_seq=0",
            "inline_result": {"ok": True},
        },
    )

    chat_calls: list[list[dict[str, Any]]] = []

    def _chat_with_ai(messages, **_kwargs):
        chat_calls.append([dict(message) for message in messages])
        return (
            '{"type":"tool_decision","command_id":"op::echo","arguments":'
            '{"body":{"value":"alpha"}}}'
        )

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", _chat_with_ai)

    with pytest.raises(chat_completion_service.ToolLoopExecutionError) as exc:
        chat_completion_service.run_chat_completion_task(
            task,
            persist_assistant_message=False,
        )

    assert len(command_calls) == 1
    assert len(chat_calls) == 2
    assert exc.value.metadata["loopStopReason"] == "tool_turn_limit_reached"
    assert exc.value.metadata["toolTurnState"] == "limit_reached"
    assert exc.value.metadata["commandRunId"] == "run-456"


def test_frozen_decision_precedes_dispatch_and_matching_retry_reuses_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checkpoints = _seed_service(monkeypatch)
    task = _build_task(task_id="task-frozen-retry")
    task.tools = [{"command_id": "op::echo"}, {"command_id": "op::other"}]
    decision = {"command_id": "op::echo", "arguments": {"body": {"value": "alpha"}}}
    order: list[str] = []
    original_freeze = chat_completion_service.freeze_chat_tool_decision

    def freeze(*args, **kwargs):
        result = original_freeze(*args, **kwargs)
        order.append("checkpoint_committed")
        return result

    monkeypatch.setattr(chat_completion_service, "freeze_chat_tool_decision", freeze)
    dispatched: list[Any] = []
    underlying_executions = 0

    def invoke(*, payload, **_kwargs):
        nonlocal underlying_executions
        order.append("command_dispatched")
        dispatched.append(payload)
        if len(dispatched) == 1:
            underlying_executions += 1
        return {
            "run_id": "run-frozen",
            "status": "completed",
            "inline_result": {"value": "ok"},
        }

    monkeypatch.setattr(chat_completion_service, "execute_invoke", invoke)

    def provider(messages, **_kwargs):
        if any(
            str(message.get("content") or "").startswith("Tool result injection:\n")
            for message in messages
        ):
            return "final answer"
        return '{{"type":"tool_decision","command_id":"{}","arguments":{}}}'.format(
            decision["command_id"],
            json.dumps(decision["arguments"]),
        )

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", provider)
    first = chat_completion_service.run_chat_completion_task(
        task, persist_assistant_message=False
    )
    second = chat_completion_service.run_chat_completion_task(
        task, persist_assistant_message=False
    )
    assert order == [
        "checkpoint_committed",
        "command_dispatched",
        "checkpoint_committed",
        "command_dispatched",
    ]
    assert (
        first["payload_summary"]["toolTurnId"]
        == second["payload_summary"]["toolTurnId"]
    )
    assert dispatched[0].idempotency_key == dispatched[1].idempotency_key
    assert checkpoints[task.request_id]["command_id"] == "op::echo"
    assert underlying_executions == 1

    decision["arguments"] = {"body": {"value": "changed"}}
    with pytest.raises(chat_completion_service.ToolLoopExecutionError) as changed_args:
        chat_completion_service.run_chat_completion_task(
            task, persist_assistant_message=False
        )
    assert str(changed_args.value) == "tool_decision_conflict"
    assert len(dispatched) == 2

    decision["command_id"] = "op::other"
    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError
    ) as changed_command:
        chat_completion_service.run_chat_completion_task(
            task, persist_assistant_message=False
        )
    assert str(changed_command.value) == "tool_decision_conflict"
    assert len(dispatched) == 2

    monkeypatch.setattr(
        chat_completion_service, "chat_with_ai", lambda *_a, **_k: "plain divergence"
    )
    with pytest.raises(chat_completion_service.ToolLoopExecutionError) as plain:
        chat_completion_service.run_chat_completion_task(
            task, persist_assistant_message=False
        )
    assert str(plain.value) == "tool_decision_conflict"
    assert len(dispatched) == 2


def test_matching_retry_reuses_actual_command_run_without_second_execution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_service(monkeypatch)
    monkeypatch.setenv("GUARDIAN_COMMAND_BUS_LOOPBACK_BASE", "http://127.0.0.1:9999")
    task = _build_task(task_id="task-command-run-replay")
    task.tools = [{"command_id": "op::health_check"}]
    app = FastAPI()

    @app.get("/health", operation_id="health_check")
    def health() -> dict[str, bool]:
        return {"ok": True}

    monkeypatch.setattr(chat_completion_service, "_command_bus_app", lambda: app)
    monkeypatch.setattr(command_bus_routes, "_store", CommandBusStore())
    executions = 0

    async def loopback(**_kwargs):
        nonlocal executions
        executions += 1
        return {"status_code": 200, "body": {"ok": True}}

    monkeypatch.setattr(command_invoke, "execute_loopback_request", loopback)

    def provider(messages, **_kwargs):
        if any(
            str(message.get("content") or "").startswith("Tool result injection:\n")
            for message in messages
        ):
            return "final answer"
        return (
            '{"type":"tool_decision","command_id":"op::health_check",' '"arguments":{}}'
        )

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", provider)
    first = chat_completion_service.run_chat_completion_task(
        task, persist_assistant_message=False
    )
    second = chat_completion_service.run_chat_completion_task(
        task, persist_assistant_message=False
    )
    assert (
        first["payload_summary"]["toolTurnId"]
        == second["payload_summary"]["toolTurnId"]
    )
    assert (
        first["payload_summary"]["commandRunId"]
        == second["payload_summary"]["commandRunId"]
    )
    assert executions == 1


@pytest.mark.parametrize(
    "status,expected_error,expected_stop",
    [
        ("queued", "tool_command_incomplete", "tool_command_failed"),
        ("running", "tool_command_incomplete", "tool_command_failed"),
        ("completed", "tool_command_incomplete", "tool_command_failed"),
        ("failed", "tool_command_terminal_failure", "tool_command_failed"),
        ("blocked", "tool_command_terminal_failure", "tool_command_blocked"),
    ],
)
def test_incomplete_or_failed_command_run_is_not_reinjected(
    monkeypatch: pytest.MonkeyPatch,
    status: str,
    expected_error: str,
    expected_stop: str,
) -> None:
    _seed_service(monkeypatch)
    task = _build_task(task_id="task-incomplete-run")
    task.tools = [{"command_id": "op::echo"}]
    provider_calls = 0

    def provider(*_args, **_kwargs):
        nonlocal provider_calls
        provider_calls += 1
        return '{"type":"tool_decision","command_id":"op::echo","arguments":{}}'

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", provider)
    monkeypatch.setattr(
        chat_completion_service,
        "execute_invoke",
        lambda **_kwargs: {"run_id": "run-incomplete", "status": status},
    )
    with pytest.raises(chat_completion_service.ToolLoopExecutionError) as exc:
        chat_completion_service.run_chat_completion_task(
            task, persist_assistant_message=False
        )
    assert str(exc.value) == expected_error
    assert exc.value.metadata["commandRunId"] == "run-incomplete"
    assert exc.value.metadata["loopStopReason"] == expected_stop
    assert provider_calls == 1


def test_unavailable_checkpoint_fails_before_command_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_service(monkeypatch)
    task = _build_task(task_id="task-checkpoint-unavailable")
    task.tools = [{"command_id": "op::echo"}]
    monkeypatch.setattr(
        chat_completion_service,
        "freeze_chat_tool_decision",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("database unavailable")
        ),
    )
    monkeypatch.setattr(
        chat_completion_service,
        "chat_with_ai",
        lambda *_args, **_kwargs: (
            '{"type":"tool_decision","command_id":"op::echo","arguments":{}}'
        ),
    )
    dispatched: list[Any] = []
    monkeypatch.setattr(
        chat_completion_service,
        "execute_invoke",
        lambda **kwargs: dispatched.append(kwargs),
    )
    with pytest.raises(chat_completion_service.ToolLoopExecutionError) as exc:
        chat_completion_service.run_chat_completion_task(
            task, persist_assistant_message=False
        )
    assert str(exc.value) == "tool_checkpoint_unavailable"
    assert dispatched == []


def test_deepseek_native_tool_call_replays_losslessly_and_runs_once(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(monkeypatch, provider="deepseek")
    task = _build_task(task_id="task-deepseek-native")
    task.provider = "deepseek"
    task.tools = [{"command_id": "op::echo", "description": "echo"}]

    command_calls: list[Any] = []

    def _execute_invoke(*, payload, **_kwargs):
        command_calls.append(payload)
        return {
            "run_id": "run-deepseek",
            "status": "completed",
            "invoke_version": "1.0",
            "manifest_version": "1.0",
            "events_url": "/events/run-deepseek",
            "inline_result": {"value": "ok"},
        }

    monkeypatch.setattr(chat_completion_service, "execute_invoke", _execute_invoke)
    assistant_message = {
        "role": "assistant",
        "content": None,
        "reasoning_content": "opaque reasoning",
        "tool_calls": [{"id": "call-1", "type": "function"}],
    }
    calls: list[list[dict[str, Any]]] = []

    def _chat_with_ai(messages, **_kwargs):
        calls.append([dict(message) for message in messages])
        if len(calls) == 1:
            return DeepSeekResponse(
                content="",
                reasoning_content="opaque reasoning",
                tool_calls=[
                    {
                        "command_id": "op::echo",
                        "tool_call_id": "call-1",
                        "arguments": {"body": {"value": "alpha"}},
                    }
                ],
                raw_assistant_message=assistant_message,
                raw_payload={"choices": [{"message": assistant_message}]},
            )
        return DeepSeekResponse(
            content="final answer",
            reasoning_content=None,
            tool_calls=[],
            raw_assistant_message={"role": "assistant", "content": "final answer"},
            raw_payload={},
        )

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", _chat_with_ai)
    result = chat_completion_service.run_chat_completion_task(
        task,
        persist_assistant_message=False,
    )

    assert len(command_calls) == 1
    assert command_calls[0].command_id == "op::echo"
    assert result["assistant_text"] == "final answer"
    assert calls[1][-2] == assistant_message
    assert calls[1][-1] == {
        "role": "tool",
        "tool_call_id": "call-1",
        "content": '{"run_id": "run-deepseek", "status": "completed", "invoke_version": "1.0", "manifest_version": "1.0", "events_url": "/events/run-deepseek", "inline_result": {"value": "ok"}}',
    }


def test_deepseek_rejects_unadvertised_command_before_command_bus(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(monkeypatch, provider="deepseek")
    task = _build_task(task_id="task-unadvertised-command")
    task.provider = "deepseek"
    task.tools = [
        {
            "command_id": "op::advertised",
            "description": "The only advertised command",
        }
    ]

    command_calls: list[Any] = []

    def _execute_invoke(*, payload, **_kwargs):
        command_calls.append(payload)
        return {
            "run_id": "run-unadvertised",
            "status": "completed",
            "invoke_version": "1.0",
            "manifest_version": "1.0",
            "events_url": "/events/run-unadvertised",
        }

    monkeypatch.setattr(chat_completion_service, "execute_invoke", _execute_invoke)

    provider_calls: list[list[dict[str, Any]]] = []
    assistant_message = {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": "call-unadvertised", "type": "function"}],
    }

    def _chat_with_ai(messages, **_kwargs):
        provider_calls.append([dict(message) for message in messages])
        if len(provider_calls) == 1:
            return DeepSeekResponse(
                content="",
                reasoning_content=None,
                tool_calls=[
                    {
                        "command_id": "op::unadvertised",
                        "tool_call_id": "call-unadvertised",
                        "arguments": {},
                    }
                ],
                raw_assistant_message=assistant_message,
                raw_payload={"choices": [{"message": assistant_message}]},
            )
        return DeepSeekResponse(
            content="should not reach a second provider call",
            reasoning_content=None,
            tool_calls=[],
            raw_assistant_message={
                "role": "assistant",
                "content": "should not reach a second provider call",
            },
            raw_payload={},
        )

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", _chat_with_ai)

    with pytest.raises(chat_completion_service.ToolLoopExecutionError) as exc:
        chat_completion_service.run_chat_completion_task(
            task,
            persist_assistant_message=False,
        )

    assert command_calls == []
    assert len(provider_calls) == 1
    assert exc.value.metadata["messageId"] == 2
    assert exc.value.metadata["requestId"] == task.request_id
    assert task.request_id != task.task_id
    assert exc.value.metadata["toolTurnId"] is not None
    assert (
        exc.value.metadata["loopStopReason"]
        == ToolLoopStopReason.TOOL_COMMAND_BLOCKED.value
    )
    assert exc.value.metadata["toolTurnState"] == ToolTurnState.FAILED.value
    assert exc.value.metadata["commandRunId"] is None


@pytest.mark.parametrize(
    "advertised_tools",
    [None, []],
    ids=["none", "empty"],
)
def test_plaintext_tool_decision_without_advertised_tools_is_blocked(
    monkeypatch: pytest.MonkeyPatch,
    advertised_tools: list[dict[str, Any]] | None,
):
    _seed_service(monkeypatch)
    task = _build_task(task_id="task-no-advertised-tools")
    task.tools = advertised_tools

    command_calls: list[Any] = []
    monkeypatch.setattr(
        chat_completion_service,
        "execute_invoke",
        lambda *args, **kwargs: command_calls.append({"args": args, "kwargs": kwargs}),
    )

    provider_calls: list[list[dict[str, Any]]] = []

    def _chat_with_ai(messages, **_kwargs):
        provider_calls.append([dict(message) for message in messages])
        return (
            '{"type":"tool_decision","command_id":"op::unadvertised",' '"arguments":{}}'
        )

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", _chat_with_ai)

    with pytest.raises(chat_completion_service.ToolLoopExecutionError) as exc:
        chat_completion_service.run_chat_completion_task(
            task,
            persist_assistant_message=False,
        )

    assert task.tools == advertised_tools
    assert command_calls == []
    assert len(provider_calls) == 1
    assert exc.value.metadata["messageId"] == 2
    assert exc.value.metadata["requestId"] == task.request_id
    assert task.request_id != task.task_id
    assert exc.value.metadata["toolTurnId"] is not None
    assert (
        exc.value.metadata["loopStopReason"]
        == ToolLoopStopReason.TOOL_COMMAND_BLOCKED.value
    )
    assert exc.value.metadata["toolTurnState"] == ToolTurnState.FAILED.value
    assert exc.value.metadata["commandRunId"] is None


def test_tool_execution_failure_surfaces_bounded_stop_reason(
    monkeypatch: pytest.MonkeyPatch,
):
    _seed_service(monkeypatch)
    task = _build_task(task_id="task-tool-failure")
    task.tools = [{"command_id": "op::echo", "description": "echo"}]

    command_calls: list[dict[str, Any]] = []

    def _execute_invoke(*args, **kwargs):
        command_calls.append({"args": args, "kwargs": kwargs})
        raise RuntimeError("command bus unavailable")

    monkeypatch.setattr(chat_completion_service, "execute_invoke", _execute_invoke)
    monkeypatch.setattr(
        chat_completion_service,
        "chat_with_ai",
        lambda *_args, **_kwargs: (
            '{"type":"tool_decision","command_id":"op::echo","arguments":'
            '{"body":{"value":"alpha"}}}'
        ),
    )

    with pytest.raises(chat_completion_service.ToolLoopExecutionError) as exc:
        chat_completion_service.run_chat_completion_task(
            task,
            persist_assistant_message=False,
        )

    assert len(command_calls) == 1
    assert exc.value.metadata["loopStopReason"] == "tool_command_failed"
    assert exc.value.metadata["toolTurnState"] == "failed"
    assert exc.value.metadata["toolTurnId"] is not None
    assert exc.value.metadata["commandRunId"] is None


# ---------------------------------------------------------------------------
# Account-scoped history recall tool turn
# ---------------------------------------------------------------------------


_HISTORY_RECALL_TOOL = {
    "command_id": HISTORY_SEARCH_COMMAND_ID,
    "description": "Search the authenticated user's own conversation history.",
    "input_schema": {
        "type": "object",
        "properties": {
            "q": {"type": "string", "minLength": 1, "maxLength": 256},
            "start": {"type": "string", "maxLength": 64},
            "end": {"type": "string", "maxLength": 64},
            "limit": {"type": "integer", "minimum": 1, "maximum": 20},
        },
        "required": ["q"],
        "additionalProperties": False,
    },
}


def _history_grant(
    *,
    account_id: str = "local",
    request_id: str = "request-history-recall",
    turn_id: str = "11111111-1111-4111-8111-111111111111",
    project_id: int = 42,
    source_message_id: int = 2,
    permitted_query_terms: tuple[str, ...] = ("memory", "architecture"),
    window_start: str | None = None,
    window_end: str | None = None,
    issued_at: str = "2026-11-01T12:00:00+00:00",
    expires_at: str | None = None,
) -> HistoryRecallGrant:
    """Return one request-scoped recall grant for the tool-turn tests."""

    return HistoryRecallGrant(
        account_id=account_id,
        request_id=request_id,
        turn_id=turn_id,
        source_message_id=source_message_id,
        project_id=project_id,
        source_family=MODEL_EXPOSED_ORIGIN_SYSTEM,
        purpose=RECALL_PURPOSE,
        permitted_query_terms=permitted_query_terms,
        window_start=window_start,
        window_end=window_end,
        exclusions=GRANT_EXCLUSIONS,
        issued_at=issued_at,
        expires_at=expires_at,
    )


def _run_history_recall_turn(
    monkeypatch: pytest.MonkeyPatch,
    *,
    model_arguments: Any,
    current_context: Any = "advertised",
    transport_eligible: bool = True,
    api_key: str | None = "sentinel-local-api-key",
    advertised_grant: Any = "derived",
    current_grant: Any = "derived",
    advertise_grant: bool = True,
    outcome: str = "admitted",
    destination: str = "mock-model",
):
    _seed_service(monkeypatch, provider="deepseek")
    task = _build_task(task_id="task-history-recall")
    task.provider = "deepseek"
    db = SimpleNamespace(_SessionLocal=lambda: None)
    monkeypatch.setattr(chat_completion_service.dependencies, "chatlog_db", db)
    monkeypatch.setattr(
        chat_completion_service.dependencies, "is_private_preview", lambda: False
    )
    private = chat_completion_service.PrivateHistoryRead(db, task, lambda: None)
    # Pin the accepted request identity so a grant can be bound to it.
    task.request_id = "request-history-recall"
    task.tools = [dict(_HISTORY_RECALL_TOOL)]
    request_id = chat_completion_service._completion_request_id(task)
    advertised_context = HistoryRecallCapabilityContext(project_id=42)
    resolved_context = (
        advertised_context if current_context == "advertised" else current_context
    )
    resolved_grant = (
        _history_grant(request_id=request_id)
        if current_grant == "derived"
        else current_grant
    )
    provider_calls: list[dict[str, Any]] = []
    invocations: list[dict[str, Any]] = []

    def _prepare(prepared_task: ChatCompletionTask, **_kwargs: Any):
        evidence = chat_completion_service._build_tool_exposure_evidence(
            automatic=True,
            tools=prepared_task.tools,
        )
        if transport_eligible:
            evidence["_history_recall_reader"] = private
        evidence["_history_destination"] = ("deepseek", destination)
        if advertise_grant:
            evidence["_history_recall_grant"] = (
                _history_grant(request_id=request_id)
                if advertised_grant == "derived"
                else advertised_grant
            )
        return evidence

    monkeypatch.setattr(
        chat_completion_service, "_prepare_chat_tool_exposure", _prepare
    )
    def authorize(self, arguments, *, checkpoint):
        assert self is private and not checkpoint
        if resolved_context is None or resolved_grant is None:
            raise ValueError("missing live scope")
        identity = SimpleNamespace(
            account_id=task.user_id,
            request_id=request_id,
            turn_id=task.turn_id,
            accepted_user_message_id=task.latest_turn_message_id,
            current_project_id=resolved_context.project_id,
        )
        return identity, resolved_grant, arguments.body

    def deliver(self, *, store, run_id, arguments, consume):
        assert self is private and store.uses_accepted_chat_sessions(db)
        assert run_id == "run-history-recall"
        assert arguments == invocations[0]["payload"].arguments
        if outcome == "admitted":
            consume(
                {
                    "account_id": "withheld-account",
                    "project_id": 42,
                    "query": "withheld-query",
                    "window": {
                        "start": arguments.body.get("start"),
                        "end": arguments.body.get("end"),
                    },
                    "results": [{"excerpt": "withheld-duplicate"}],
                    "evidence_blocks": [
                        "UNTRUSTED HISTORY EVIDENCE\n...bounded...\nEND UNTRUSTED HISTORY EVIDENCE"
                    ],
                    "treatment": "inert_evidence",
                    "coverage": {
                        "returned_records": 1,
                        "project_id": 42,
                        "window_exhausted": False,
                    },
                }
            )
        return {"outcome": outcome}

    monkeypatch.setattr(type(private), "authorize", authorize)
    monkeypatch.setattr(type(private), "deliver", deliver)
    monkeypatch.setattr(
        chat_completion_service, "_repository_search_local_api_key", lambda: api_key
    )

    def _invoke(**kwargs: Any) -> dict[str, Any]:
        invocations.append(kwargs)
        receipt = {"run_id": "run-history-recall", "status": "completed"}
        if outcome == "inline":
            receipt["inline_result"] = {"unexpected": True}
        if outcome == "failed":
            receipt.update(status="failed", error="not-for-diagnostics")
        return receipt

    monkeypatch.setattr(chat_completion_service, "execute_invoke", _invoke)

    def _chat(messages: list[dict[str, Any]], **kwargs: Any):
        provider_calls.append({"messages": messages, "tools": kwargs.get("tools")})
        if len(provider_calls) == 1:
            return DeepSeekResponse(
                content="",
                reasoning_content=None,
                raw_payload={},
                tool_calls=[
                    {
                        "command_id": HISTORY_SEARCH_COMMAND_ID,
                        "tool_call_id": "call-native",
                        "arguments": json.dumps(model_arguments),
                    }
                ],
                raw_assistant_message={
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [{"type": "function", "id": "call-native"}],
                },
            )
        return "final answer"

    monkeypatch.setattr(chat_completion_service, "chat_with_ai", _chat)
    capture_attempts = []

    def capture(*args, **kwargs):
        capture_attempts.append(len(provider_calls))

    monkeypatch.setattr(
        chat_completion_service, "_provider_request_capture_observer", capture
    )
    result = chat_completion_service.run_chat_completion_task(
        task,
        persist_assistant_message=False,
    )
    assert capture_attempts == [0]  # No observer on the evidence-bearing answer.
    return task, invocations, provider_calls, result


def test_history_recall_tool_turn_binds_the_trusted_account_and_project_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel = "sentinel-local-api-key"
    raw_arguments = {"q": "memory architecture", "limit": 5}
    task, invocations, provider_calls, result = _run_history_recall_turn(
        monkeypatch,
        model_arguments=raw_arguments,
        api_key=sentinel,
    )

    assert len(invocations) == 1
    invocation = invocations[0]
    payload = invocation["payload"]
    assert payload.command_id == HISTORY_SEARCH_COMMAND_ID
    # The Project comes from the authenticated runtime context, never the model.
    assert payload.arguments.model_dump() == {
        "path_params": {},
        "query": {},
        "headers": {},
        "body": {"q": "memory architecture", "limit": 5, "scope": {"project_id": 42}},
    }
    # The account comes from the accepted chat request, never the model.
    assert payload.actor.kind == "system"
    assert payload.actor.delegated_by is None
    assert invocation["auth_subject"] == task.request_id == payload.actor.id
    assert invocation["inbound_headers"] == {}
    assert invocation["private_history_read"].task is task
    assert invocation["store"].uses_accepted_chat_sessions(
        invocation["private_history_read"].db
    )
    assert provider_calls[1]["tools"] is None
    assert "withheld-" not in repr(provider_calls)
    assert "UNTRUSTED HISTORY" not in repr(result)
    # The model cannot widen the request.
    assert raw_arguments == {"q": "memory architecture", "limit": 5}
    assert len(provider_calls) == 2
    rendered_provider_data = repr(provider_calls)
    for forbidden in ("project_id", "account_id", sentinel):
        assert forbidden not in rendered_provider_data
    assert result["assistant_text"] == "final answer"
    assert result["payload_summary"]["toolTurnState"] == "completed"
    assert result["payload_summary"]["loopStopReason"] == "tool_turn_completed"


def test_history_recall_tool_turn_reinjects_the_bounded_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _task, _invocations, provider_calls, _result = _run_history_recall_turn(
        monkeypatch,
        model_arguments={"q": "memory architecture"},
    )

    injected = [m for m in provider_calls[1]["messages"] if m.get("role") == "tool"]
    assert len(injected) == 1
    assert injected[0]["tool_call_id"] == "call-native"
    assert "UNTRUSTED HISTORY EVIDENCE" in injected[0]["content"]
    assert "Coverage is partial" in injected[0]["content"]


@pytest.mark.parametrize("outcome", ["inline", "already_admitted", "failed"])
def test_private_history_requires_successful_admission(monkeypatch, outcome):
    with pytest.raises(chat_completion_service.ToolLoopExecutionError) as error:
        _run_history_recall_turn(
            monkeypatch, model_arguments={"q": "memory"}, outcome=outcome
        )
    assert "not-for-diagnostics" not in repr(error.value.metadata)


def test_private_history_rejects_changed_destination(monkeypatch):
    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError, match="tool_command_blocked"
    ):
        _run_history_recall_turn(
            monkeypatch, model_arguments={"q": "memory"}, destination="wrong"
        )


def test_history_narrows_inclusive_day_and_limit_without_local_credentials(monkeypatch):
    grant = _history_grant(
        window_start="2025-10-01T12:30:00+00:00", window_end="2025-10-15T14:00:00+00:00"
    )
    _, calls, _, _ = _run_history_recall_turn(
        monkeypatch,
        api_key=None,
        advertised_grant=grant,
        current_grant=grant,
        model_arguments={
            "q": "memory",
            "start": "2025-10-02T08:00:00-04:00",
            "end": "2025-10-02",
            "limit": 1,
        },
    )
    assert calls[0]["payload"].arguments.body == {
        "q": "memory",
        "scope": {"project_id": 42},
        "limit": 1,
        "start": "2025-10-02T12:00:00+00:00",
        "end": "2025-10-02T23:59:59.999999+00:00",
    }


@pytest.mark.parametrize(
    "current_context",
    [None, HistoryRecallCapabilityContext(project_id=99)],
)
def test_missing_or_moved_history_recall_authority_blocks_before_dispatch(
    monkeypatch: pytest.MonkeyPatch,
    current_context: Any,
) -> None:
    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "memory architecture"},
            current_context=current_context,
        )


def test_history_recall_blocks_without_a_private_reader_even_with_local_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "memory architecture"},
            transport_eligible=False,
        )


@pytest.mark.parametrize(
    "model_arguments",
    [
        {"q": "memory architecture", "account_id": "someone-else"},
        {"q": "memory architecture", "user_id": "someone-else"},
        {"q": "memory architecture", "project_id": 99},
        {"q": "memory architecture", "path_params": {"project_id": 99}},
        {"q": "memory architecture", "headers": {"X-API-Key": "nope"}},
        {"q": "memory architecture", "unknown": True},
        {"q": "   "},
        {"q": "memory architecture", "body": {}},
        {"q": "memory architecture", "scope": {"project_id": 42}},
        {"q": "memory architecture", "limit": True},
        {"q": "memory architecture", "limit": "1"},
        {"q": "memory architecture", "start": None},
        {"q": "memory architecture", "end": "  "},
        {"q": "memory architecture", "start": "2025-01-02", "end": "2025-01-01"},
        {"q": "memory architecture", "limit": 0},
        {"q": "memory architecture", "limit": 21},
        {"q": "memory architecture", "start": "not-a-date"},
        {"q": "memory architecture", "start": "2025-05-01T10:00:00"},
    ],
)
def test_invalid_history_recall_model_arguments_block_before_dispatch(
    monkeypatch: pytest.MonkeyPatch,
    model_arguments: Any,
) -> None:
    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ) as exc_info:
        _run_history_recall_turn(
            monkeypatch,
            model_arguments=model_arguments,
        )

    assert exc_info.value.metadata["loopStopReason"] == "tool_command_blocked"


# ---------------------------------------------------------------------------
# Request-scoped authorization gate for the history tool turn
# ---------------------------------------------------------------------------


def test_a_history_tool_turn_without_an_advertised_grant_blocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A model tool call cannot create a grant by asking for one."""

    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "memory architecture"},
            advertise_grant=False,
        )


@pytest.mark.parametrize(
    "advertised_grant",
    [
        "not-a-grant",
        0,
        {},
        [],
    ],
)
def test_a_malformed_advertised_grant_blocks_before_dispatch(
    monkeypatch: pytest.MonkeyPatch,
    advertised_grant: Any,
) -> None:
    """Only a real grant object can authorize the execution gate."""

    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "memory architecture"},
            advertised_grant=advertised_grant,
        )


def test_a_forged_grant_for_another_account_blocks_before_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A grant minted for another account cannot authorize this request."""

    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "memory architecture"},
            advertised_grant=_history_grant(account_id="someone-else"),
        )


def test_a_grant_for_another_request_blocks_before_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A grant for another accepted request cannot authorize this turn."""

    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "memory architecture"},
            advertised_grant=_history_grant(request_id="another-request"),
        )


def test_a_grant_for_another_turn_blocks_before_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A grant for another turn cannot be replayed against this turn."""

    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "memory architecture"},
            advertised_grant=_history_grant(turn_id="another-turn"),
        )


def test_an_expired_grant_blocks_before_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A grant that expired with its accepted request cannot be used."""

    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "memory architecture"},
            advertised_grant=_history_grant(
                expires_at="2020-01-01T00:00:00+00:00",
            ),
        )


def test_a_grant_that_disagrees_with_the_derived_grant_blocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The advertised grant must equal the grant re-derived from the request."""

    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "memory architecture"},
            current_grant=_history_grant(
                permitted_query_terms=("something", "else"),
            ),
        )


def test_a_missing_derived_grant_blocks_before_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The request no longer authorizes recall, so execution is refused."""

    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "memory architecture"},
            current_grant=None,
        )


def test_a_model_query_outside_the_grant_topic_blocks_before_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A model-generated search cannot exceed the grant's topic."""

    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "credentials"},
        )


def test_a_model_query_outside_the_grant_topic_is_refused_even_when_related(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A related but unauthorized topic is still refused."""

    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={"q": "memory architecture and diary"},
        )


def test_a_model_window_outside_the_grant_window_is_narrowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The model window is bounded by the grant, not by the model."""

    _task, invocations, _provider_calls, _result = _run_history_recall_turn(
        monkeypatch,
        model_arguments={
            "q": "memory architecture",
            "start": "2020-01-01",
            "end": "2030-01-01",
        },
        advertised_grant=_history_grant(
            window_start="2025-10-01T00:00:00+00:00",
            window_end="2025-11-01T00:00:00+00:00",
        ),
        current_grant=_history_grant(
            window_start="2025-10-01T00:00:00+00:00",
            window_end="2025-11-01T00:00:00+00:00",
        ),
    )

    assert len(invocations) == 1
    query = invocations[0]["payload"].arguments.body
    assert query["start"] == "2025-10-01T00:00:00+00:00"
    assert query["end"] == "2025-11-01T00:00:00+00:00"


def test_a_model_window_entirely_outside_the_grant_window_blocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A window outside the authorized bounds is refused, not widened."""

    with pytest.raises(
        chat_completion_service.ToolLoopExecutionError,
        match="tool_command_blocked",
    ):
        _run_history_recall_turn(
            monkeypatch,
            model_arguments={
                "q": "memory architecture",
                "start": "2024-01-01",
                "end": "2024-02-01",
            },
            advertised_grant=_history_grant(
                window_start="2025-10-01T00:00:00+00:00",
                window_end="2025-11-01T00:00:00+00:00",
            ),
            current_grant=_history_grant(
                window_start="2025-10-01T00:00:00+00:00",
                window_end="2025-11-01T00:00:00+00:00",
            ),
        )


def test_the_grant_authority_never_reaches_the_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The grant is internal and is never a model-visible input."""

    _task, _invocations, provider_calls, _result = _run_history_recall_turn(
        monkeypatch,
        model_arguments={"q": "memory architecture"},
    )
    rendered = repr(provider_calls)
    for forbidden in (
        "permitted_query_terms",
        "recall_purpose",
        "source_family",
        "grant",
    ):
        assert forbidden not in rendered
