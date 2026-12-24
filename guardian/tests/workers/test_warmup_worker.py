import logging
from unittest.mock import Mock

import pytest
import requests
from pydantic import ValidationError

from guardian.core.config import Settings
from guardian.tasks.types import WarmupTask
from guardian.workers import warmup_worker


def test_await_vaultnode_ready_retries_until_success(monkeypatch):
    calls = {"count": 0}

    def fake_get(url, timeout):
        calls["count"] += 1
        if calls["count"] < 3:
            raise requests.ConnectionError("boom")

        class Response:
            status_code = 200

        return Response()

    monkeypatch.setattr(warmup_worker.requests, "get", fake_get)
    monkeypatch.setattr(warmup_worker.time, "sleep", lambda *_: None)

    ready, _last_exc = warmup_worker._await_vaultnode_ready(
        "http://vaultnode:11434",
        ["/healthz"],
        max_wait_seconds=1.0,
        request_timeout=0.01,
        backoff_base_seconds=0.0,
        backoff_max_seconds=0.0,
    )

    assert ready is True
    assert calls["count"] == 3


def test_await_vaultnode_ready_returns_last_error(monkeypatch):
    def fake_get(url, timeout):
        raise requests.Timeout("nope")

    monkeypatch.setattr(warmup_worker.requests, "get", fake_get)
    monkeypatch.setattr(warmup_worker.time, "sleep", lambda *_: None)

    ready, last_exc = warmup_worker._await_vaultnode_ready(
        "http://vaultnode:11434",
        ["/healthz"],
        max_wait_seconds=0.02,
        request_timeout=0.01,
        backoff_base_seconds=0.0,
        backoff_max_seconds=0.0,
    )

    assert ready is False
    assert isinstance(last_exc, requests.Timeout)


def test_startup_warmup_is_best_effort_and_low_noise(monkeypatch, caplog):
    warning = Mock(wraps=warmup_worker.logger.warning)
    monkeypatch.setattr(warmup_worker.logger, "warning", warning)
    published: list[tuple[str, dict[str, object]]] = []
    call_args: list[dict[str, object]] = []
    sleep_calls: list[float] = []

    monkeypatch.setattr(
        warmup_worker,
        "_await_vaultnode_ready",
        lambda *_a, **_k: (True, None),
    )
    monkeypatch.setattr(
        warmup_worker,
        "_safe_publish",
        lambda _task_id, event_type, data: published.append(
            (event_type, dict(data or {}))
        ),
    )
    monkeypatch.setattr(
        warmup_worker.time,
        "sleep",
        lambda seconds: sleep_calls.append(seconds),
    )

    def fake_call_local(messages, **kwargs):
        call_args.append({"messages": messages, **kwargs})
        raise TimeoutError("local model timed out")

    monkeypatch.setattr(warmup_worker, "call_local", fake_call_local)

    task = WarmupTask(
        task_id="warmup-startup",
        origin="startup",
        models=["configured-local-model"],
    )

    with caplog.at_level(logging.WARNING):
        warmup_worker._run_task(
            task,
            base_url="http://vaultnode:11434",
            health_base="http://vaultnode:11434",
            endpoints=["/healthz"],
        )

    assert [event_type for event_type, _payload in published] == [
        "task.running",
        "task.failed",
    ]
    assert published[0][1] == {"type": "warmup", "origin": "startup"}
    assert published[1][1] == {"type": "warmup", "origin": "startup"}
    assert len(call_args) == 1
    assert call_args[0]["model"] == "configured-local-model"
    assert sleep_calls == []

    warnings = [record.message for record in caplog.records]
    assert len(warnings) == 1
    assert "startup warmup best-effort failed" in warnings[0]
    # Assert the original diagnostic before the mandatory log sanitizer.
    warning.assert_called_once_with(
        "[warmup] startup warmup best-effort failed task=%s detail=%s",
        task.task_id,
        "models=configured-local-model",
    )
    assert "detail=<redacted>" in warnings[0]
    assert "configured-local-model" not in warnings[0]


def test_non_startup_warmup_still_retries_before_succeeding(monkeypatch):
    published: list[tuple[str, dict[str, object]]] = []
    call_args: list[dict[str, object]] = []
    sleep_calls: list[float] = []
    attempts = {"count": 0}

    monkeypatch.setattr(
        warmup_worker,
        "_await_vaultnode_ready",
        lambda *_a, **_k: (True, None),
    )
    monkeypatch.setattr(
        warmup_worker,
        "_safe_publish",
        lambda _task_id, event_type, data: published.append(
            (event_type, dict(data or {}))
        ),
    )
    monkeypatch.setattr(
        warmup_worker.time,
        "sleep",
        lambda seconds: sleep_calls.append(seconds),
    )

    def fake_call_local(messages, **kwargs):
        attempts["count"] += 1
        call_args.append({"messages": messages, **kwargs})
        if attempts["count"] < 3:
            raise RuntimeError("local model still warming up")
        return {"ok": True}

    monkeypatch.setattr(warmup_worker, "call_local", fake_call_local)
    monkeypatch.setattr(warmup_worker, "BACKOFF_BASE_SECONDS", 0.0)
    monkeypatch.setattr(warmup_worker, "BACKOFF_MAX_SECONDS", 0.0)
    monkeypatch.setattr(warmup_worker, "MAX_RETRIES", 5)

    task = WarmupTask(
        task_id="warmup-api",
        origin="api",
        models=["configured-local-model"],
    )

    warmup_worker._run_task(
        task,
        base_url="http://vaultnode:11434",
        health_base="http://vaultnode:11434",
        endpoints=["/healthz"],
    )

    assert [event_type for event_type, _payload in published] == [
        "task.running",
        "task.completed",
    ]
    assert len(call_args) == 3
    assert all(call["model"] == "configured-local-model" for call in call_args)
    assert sleep_calls == [0.0, 0.0]


def test_inference_zero_setting_defaults_to_off_and_rejects_invalid(monkeypatch):
    monkeypatch.delenv("CODEXIFY_INFERENCE_ZERO_PROFILE", raising=False)
    assert Settings(_env_file=None).CODEXIFY_INFERENCE_ZERO_PROFILE == "off"
    for invalid in ("", "IZ", "iz-a", "IZ-C"):
        monkeypatch.setenv("CODEXIFY_INFERENCE_ZERO_PROFILE", invalid)
        with pytest.raises(ValidationError, match="CODEXIFY_INFERENCE_ZERO_PROFILE"):
            Settings(_env_file=None)


@pytest.mark.parametrize("profile", ["IZ-A", "IZ-B"])
def test_inference_zero_drain_recovered_and_duplicate_work(monkeypatch, profile):
    monkeypatch.setenv("CODEXIFY_INFERENCE_ZERO_PROFILE", profile)
    settings = Settings(_env_file=None)
    monkeypatch.setattr(warmup_worker, "get_settings", lambda: settings)
    monkeypatch.setattr(
        warmup_worker, "_prepare_vaultnode_target", lambda: ("", "", [])
    )
    monkeypatch.setattr(warmup_worker, "is_cancelled", lambda _: False)
    ready = Mock(return_value=(True, None))
    invoke = Mock()
    monkeypatch.setattr(warmup_worker, "_await_vaultnode_ready", ready)
    monkeypatch.setattr(warmup_worker, "call_local", invoke)
    events = []
    monkeypatch.setattr(
        warmup_worker.task_events, "publish", lambda *event: events.append(event)
    )
    startup = WarmupTask(origin="startup", models=["model-a", "fallback"])
    retry = WarmupTask(origin="api", models=["model-b"])
    pending = [task.to_dict() for task in (startup, startup, retry)]

    class Drained(BaseException):
        pass

    def dequeue(lane, **_kwargs):
        assert lane == warmup_worker.QUEUE_NAME
        if not pending:
            raise Drained
        return pending.pop(0)

    monkeypatch.setattr(warmup_worker, "dequeue", dequeue)
    with pytest.raises(Drained):
        warmup_worker.run_forever()
    assert pending == []
    ready.assert_not_called()
    invoke.assert_not_called()
    assert events == [
        (
            task.task_id,
            "task.failed",
            {"type": "warmup", "origin": task.origin, "error": "inference_disabled"},
        )
        for task in (startup, startup, retry)
    ]


@pytest.mark.parametrize("profile", ["IZ-A", "IZ-B"])
@pytest.mark.parametrize("transition", ["readiness", "backoff", "next_model"])
def test_inference_zero_rechecked_before_each_dispatch(
    monkeypatch, profile, transition
):
    settings = Settings(_env_file=None, CODEXIFY_INFERENCE_ZERO_PROFILE="off")
    monkeypatch.setattr(warmup_worker, "get_settings", lambda: settings)
    monkeypatch.setattr(warmup_worker, "is_cancelled", lambda _: False)
    monkeypatch.setattr(warmup_worker, "MAX_RETRIES", 3)
    events = []
    monkeypatch.setattr(
        warmup_worker, "_safe_publish", lambda *event: events.append(event)
    )

    def restrict():
        settings.CODEXIFY_INFERENCE_ZERO_PROFILE = profile

    def ready(*_args):
        if transition == "readiness":
            restrict()
        return True, None

    def attempt(*_args, **_kwargs):
        if transition == "backoff":
            raise TimeoutError("synthetic provider failure")
        if transition == "next_model":
            restrict()
        return {"ok": True}

    spy = Mock(side_effect=attempt)
    monkeypatch.setattr(warmup_worker, "_await_vaultnode_ready", ready)
    monkeypatch.setattr(warmup_worker.time, "sleep", lambda _: restrict())
    monkeypatch.setattr(warmup_worker, "call_local", spy)
    task = WarmupTask(origin="api", models=["first", "second"])
    warmup_worker._run_task(task, base_url="", health_base="", endpoints=[])
    assert spy.call_count == (0 if transition == "readiness" else 1)
    if spy.called:
        assert spy.call_args.kwargs["model"] == "first"
    assert [name for _, name, _ in events] == ["task.running", "task.failed"]
    assert events[-1][2]["error"] == "inference_disabled"
