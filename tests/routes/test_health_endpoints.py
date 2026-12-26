from __future__ import annotations

import json

import pytest

from guardian.core import ai_router
from guardian.core.ai_router import LOCAL_MODEL_RESOLUTION_ERROR, call_local
from guardian.core.config import get_settings
from guardian.queue import redis_queue
from guardian.routes import health as health_routes


class _FakeRedisClient:
    def __init__(
        self,
        *,
        heartbeat_value=None,
        queue_depth: int = 0,
        pop_value: bytes | None = b"ok",
        ping_ok: bool = True,
    ) -> None:
        self.heartbeat_value = heartbeat_value
        self.queue_depth = queue_depth
        self.pop_value = pop_value
        self.ping_ok = ping_ok

    def ping(self) -> bool:
        return self.ping_ok

    def lpush(self, *_args, **_kwargs) -> int:
        return 1

    def rpop(self, *_args, **_kwargs):
        return self.pop_value

    def delete(self, *_args, **_kwargs) -> int:
        return 1

    def get(self, _key):
        return self.heartbeat_value

    def llen(self, _key) -> int:
        return self.queue_depth


class _MockResponse:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def json(self) -> dict:
        return self._payload


class _MockRawResponse:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self.status_code = status_code
        self.content = json.dumps(payload).encode("utf-8")

    def json(self) -> dict:
        return json.loads(self.content.decode("utf-8"))


def _mock_local_runtime_request(
    url: str,
    *args,
    **kwargs,
) -> _MockResponse:
    _ = (args, kwargs)
    if url.endswith("/api/tags"):
        return _MockResponse({"models": [{"name": "qwen3.5:0.8b"}]})
    return _MockResponse({"status": "ok"})


def _mock_whooshd_mixed_runtime_request(
    url: str,
    *args,
    **kwargs,
) -> _MockResponse:
    _ = (args, kwargs)
    if url.endswith("/api/tags"):
        return _MockResponse(
            {"models": [{"name": "mlx-community/Llama-3.2-3B-Instruct-4bit"}]}
        )
    if url.endswith("/v1/models"):
        return _MockResponse(
            {
                "data": [
                    {"id": "mlx-community/Llama-3.2-3B-Instruct-4bit"},
                    {"id": "mlx-community/gemma-4-e4b-it-4bit"},
                    {"id": "gemma-4-12b-it-qat-4bit"},
                ]
            }
        )
    return _MockResponse({"status": "ok"})


def _healthy_completion_service() -> dict[str, object]:
    return {
        "ok": True,
        "redis_reachable": True,
        "enqueue_test_ok": True,
        "worker_heartbeat_detected": True,
        "worker_heartbeat_age_seconds": 0.5,
        "worker_heartbeat_status": "fresh",
        "worker_heartbeat_reason": "ok",
        "worker_heartbeat_detail": None,
        "heartbeat_key": "codexify:worker:chat:heartbeat",
        "status_reason": "ok",
        "error": None,
        "dependency": None,
        "dependency_unavailable": False,
    }


def _healthy_queue() -> dict[str, object]:
    return {
        "depth": 0,
        "status": "progressing",
        "error": None,
        "dependency": None,
        "dependency_unavailable": False,
    }


def _snapshot_settings(settings):
    fields = {
        "LLM_PROVIDER": settings.LLM_PROVIDER,
        "ALLOW_CLOUD_PROVIDERS": settings.ALLOW_CLOUD_PROVIDERS,
        "CODEXIFY_LOCAL_ONLY_MODE": settings.CODEXIFY_LOCAL_ONLY_MODE,
        "CODEXIFY_EGRESS_ALLOWLIST": settings.CODEXIFY_EGRESS_ALLOWLIST,
        "LOCAL_BASE_URL": settings.LOCAL_BASE_URL,
        "LOCAL_API_KEY": settings.LOCAL_API_KEY,
        "LOCAL_LLM_MODEL": settings.LOCAL_LLM_MODEL,
        "LOCAL_CHAT_MODEL": settings.LOCAL_CHAT_MODEL,
        "DEFAULT_LOCAL_MODEL": settings.DEFAULT_LOCAL_MODEL,
        "LLM_MODEL": settings.LLM_MODEL,
    }
    if hasattr(settings, "LOCAL_RUNTIME_PRESET"):
        fields["LOCAL_RUNTIME_PRESET"] = settings.LOCAL_RUNTIME_PRESET
    return fields


def _apply_local_only_runtime(settings) -> None:
    settings.LLM_PROVIDER = "local"
    settings.ALLOW_CLOUD_PROVIDERS = False
    settings.CODEXIFY_LOCAL_ONLY_MODE = True
    settings.CODEXIFY_EGRESS_ALLOWLIST = ""
    if hasattr(settings, "LOCAL_RUNTIME_PRESET"):
        settings.LOCAL_RUNTIME_PRESET = "whooshd-mlx"
    settings.LOCAL_BASE_URL = "http://host.docker.internal:8000/v1"
    settings.LOCAL_API_KEY = "local"
    settings.LOCAL_LLM_MODEL = "library2/ministral-3:8b"
    settings.LOCAL_CHAT_MODEL = "qwen3.5:0.8b"
    settings.DEFAULT_LOCAL_MODEL = "library2/ministral-3:8b"
    settings.LLM_MODEL = "library2/ministral-3:8b"


def _heartbeat_bytes(payload: object) -> bytes:
    return json.dumps(payload).encode("utf-8")


def _patch_local_health_runtime(monkeypatch) -> None:
    monkeypatch.setattr(ai_router.requests, "get", _mock_local_runtime_request)
    monkeypatch.setattr(
        health_routes.requests, "get", _mock_local_runtime_request
    )


def _install_fake_redis(monkeypatch, client: _FakeRedisClient) -> None:
    monkeypatch.setattr(redis_queue, "get_redis_client", lambda: client)


def _llm_health_details(payload: dict) -> dict:
    details = payload.get("details")
    return details if isinstance(details, dict) else payload


@pytest.fixture(autouse=True)
def _reset_health_route_state():
    settings = get_settings()
    snapshot = _snapshot_settings(settings)
    _apply_local_only_runtime(settings)
    health_routes._CHAT_QUEUE_LAST_DEPTH = None
    health_routes._CHAT_QUEUE_LAST_CHECK_TS = 0.0
    health_routes._LLM_HEALTH_PROBE_CACHE = None
    health_routes._LLM_HEALTH_PROBE_TS = 0.0
    yield
    for field, value in snapshot.items():
        setattr(settings, field, value)
    health_routes._CHAT_QUEUE_LAST_DEPTH = None
    health_routes._CHAT_QUEUE_LAST_CHECK_TS = 0.0
    health_routes._LLM_HEALTH_PROBE_CACHE = None
    health_routes._LLM_HEALTH_PROBE_TS = 0.0


def test_health_llm_reports_effective_local_chat_model(
    test_client,
    monkeypatch,
):
    monkeypatch.setattr(ai_router.requests, "get", _mock_local_runtime_request)
    monkeypatch.setattr(
        health_routes.requests, "get", _mock_local_runtime_request
    )
    monkeypatch.setattr(
        health_routes,
        "_collect_completion_service_health",
        _healthy_completion_service,
    )
    health_routes._LLM_HEALTH_PROBE_CACHE = None
    health_routes._LLM_HEALTH_PROBE_TS = 0.0

    settings = get_settings()
    snapshot = _snapshot_settings(settings)
    try:
        _apply_local_only_runtime(settings)
        payload = _llm_health_details(test_client.get("/health/llm").json())
        assert payload["model"] == "qwen3.5:0.8b"
        assert payload["provider_runtime"]["default_model"] == "qwen3.5:0.8b"
        assert payload["model_resolution"]["source"] == "LOCAL_CHAT_MODEL"
        assert payload["runtime"]["reasoning"]["mode"] == "no_think"
    finally:
        for field, value in snapshot.items():
            setattr(settings, field, value)
        health_routes._LLM_HEALTH_PROBE_CACHE = None
        health_routes._LLM_HEALTH_PROBE_TS = 0.0


def test_health_llm_merges_whooshd_inventory_sources(
    test_client,
    monkeypatch,
):
    monkeypatch.setattr(
        ai_router.requests, "get", _mock_whooshd_mixed_runtime_request
    )
    monkeypatch.setattr(
        health_routes.requests, "get", _mock_whooshd_mixed_runtime_request
    )
    monkeypatch.setattr(
        health_routes,
        "_collect_completion_service_health",
        _healthy_completion_service,
    )
    health_routes._LLM_HEALTH_PROBE_CACHE = None
    health_routes._LLM_HEALTH_PROBE_TS = 0.0

    settings = get_settings()
    snapshot = _snapshot_settings(settings)
    try:
        _apply_local_only_runtime(settings)
        settings.LOCAL_CHAT_MODEL = "mlx-community/gemma-4-e4b-it-4bit"
        settings.LOCAL_LLM_MODEL = "mlx-community/gemma-4-e4b-it-4bit"
        settings.DEFAULT_LOCAL_MODEL = "mlx-community/gemma-4-e4b-it-4bit"
        settings.LLM_MODEL = "mlx-community/gemma-4-e4b-it-4bit"
        payload = _llm_health_details(test_client.get("/health/llm").json())
        assert payload["status"] == "online"
        assert payload["model"] == "mlx-community/gemma-4-e4b-it-4bit"
        assert payload["provider_runtime"]["default_model"] == (
            "mlx-community/gemma-4-e4b-it-4bit"
        )
        assert payload["provider_truth"]["selectable"] is True
    finally:
        for field, value in snapshot.items():
            setattr(settings, field, value)
        health_routes._LLM_HEALTH_PROBE_CACHE = None
        health_routes._LLM_HEALTH_PROBE_TS = 0.0


def test_health_chat_reports_effective_local_chat_model(
    test_client,
    monkeypatch,
):
    monkeypatch.setattr(ai_router.requests, "get", _mock_local_runtime_request)
    monkeypatch.setattr(
        health_routes,
        "_collect_completion_service_health",
        _healthy_completion_service,
    )
    monkeypatch.setattr(
        health_routes, "_collect_chat_queue_health", _healthy_queue
    )

    settings = get_settings()
    snapshot = _snapshot_settings(settings)
    try:
        _apply_local_only_runtime(settings)
        payload = test_client.get("/health/chat").json()
        assert payload["model"] == "qwen3.5:0.8b"
        assert payload["provider_runtime"]["default_model"] == "qwen3.5:0.8b"
        assert payload["model_resolution"]["source"] == "LOCAL_CHAT_MODEL"
        assert payload["runtime"]["reasoning"]["mode"] == "no_think"
    finally:
        for field, value in snapshot.items():
            setattr(settings, field, value)


def test_health_surfaces_match_executed_local_model(
    test_client,
    monkeypatch,
):
    captured: dict[str, object] = {}

    def _mock_post(url: str, *, json, headers, timeout):
        captured["url"] = url
        captured["json"] = json
        _ = (headers, timeout)
        return _MockRawResponse({"message": {"content": "Strict reply"}})

    monkeypatch.setattr(ai_router.requests, "get", _mock_local_runtime_request)
    monkeypatch.setattr(
        health_routes.requests, "get", _mock_local_runtime_request
    )
    monkeypatch.setattr(ai_router.requests, "post", _mock_post)
    monkeypatch.setattr(
        health_routes,
        "_collect_completion_service_health",
        _healthy_completion_service,
    )
    monkeypatch.setattr(
        health_routes, "_collect_chat_queue_health", _healthy_queue
    )
    health_routes._LLM_HEALTH_PROBE_CACHE = None
    health_routes._LLM_HEALTH_PROBE_TS = 0.0

    settings = get_settings()
    snapshot = _snapshot_settings(settings)
    try:
        _apply_local_only_runtime(settings)
        result = call_local(
            [{"role": "user", "content": "hello"}],
            "library2/ministral-3:8b",
            settings=settings,
        )
        llm_payload = test_client.get("/health/llm").json()
        chat_payload = test_client.get("/health/chat").json()
        llm_details = _llm_health_details(llm_payload)

        assert result == "Strict reply"
        assert captured["json"]["model"] == "qwen3.5:0.8b"
        assert llm_details["model"] == captured["json"]["model"]
        assert (
            llm_details["provider_runtime"]["default_model"]
            == captured["json"]["model"]
        )
        assert chat_payload["model"] == captured["json"]["model"]
        assert (
            chat_payload["provider_runtime"]["default_model"]
            == captured["json"]["model"]
        )
    finally:
        for field, value in snapshot.items():
            setattr(settings, field, value)
        health_routes._LLM_HEALTH_PROBE_CACHE = None
        health_routes._LLM_HEALTH_PROBE_TS = 0.0


def test_health_llm_surfaces_local_model_resolution_error(
    test_client,
    monkeypatch,
):
    monkeypatch.setattr(ai_router.requests, "get", _mock_local_runtime_request)
    monkeypatch.setattr(
        health_routes.requests, "get", _mock_local_runtime_request
    )
    monkeypatch.setattr(
        health_routes,
        "_collect_completion_service_health",
        _healthy_completion_service,
    )
    health_routes._LLM_HEALTH_PROBE_CACHE = None
    health_routes._LLM_HEALTH_PROBE_TS = 0.0

    settings = get_settings()
    snapshot = _snapshot_settings(settings)
    try:
        _apply_local_only_runtime(settings)
        settings.LOCAL_CHAT_MODEL = ""
        payload = _llm_health_details(test_client.get("/health/llm").json())
        assert payload["status"] == "misconfigured"
        assert payload["error"] == LOCAL_MODEL_RESOLUTION_ERROR
        assert payload["failure_kind"] == "local_model_missing"
    finally:
        for field, value in snapshot.items():
            setattr(settings, field, value)
        health_routes._LLM_HEALTH_PROBE_CACHE = None
        health_routes._LLM_HEALTH_PROBE_TS = 0.0


def test_health_chat_treats_fresh_redis_heartbeat_as_live(
    test_client,
    monkeypatch,
):
    fixed_now = 1_700_000_000.0
    heartbeat_age = 1.5
    heartbeat_payload = _heartbeat_bytes(
        {
            "worker": "chat",
            "status": "idle",
            "timestamp": str(fixed_now - heartbeat_age),
        }
    )

    _patch_local_health_runtime(monkeypatch)
    _install_fake_redis(
        monkeypatch,
        _FakeRedisClient(heartbeat_value=heartbeat_payload, queue_depth=0),
    )
    monkeypatch.setattr(health_routes.time, "time", lambda: fixed_now)

    payload = test_client.get("/health/chat").json()

    assert payload["ok"] is True
    assert payload["status"] == "healthy"
    assert payload["redis"] == "ok"
    assert payload["worker"]["status"] == "fresh"
    assert payload["worker"]["reason"] == "ok"
    assert payload["worker"]["heartbeat_age_seconds"] == pytest.approx(
        heartbeat_age, abs=0.001
    )
    assert payload["completion_service"]["worker_heartbeat_detected"] is True
    assert payload["completion_service"]["worker_heartbeat_status"] == "fresh"
    assert payload["completion_service"]["status_reason"] == "ok"
    assert any("queue empty" in str(note).lower() for note in payload["notes"])


def test_health_chat_surfaces_stale_worker_heartbeat(
    test_client,
    monkeypatch,
):
    fixed_now = 1_700_000_000.0
    heartbeat_age = (
        health_routes.CHAT_WORKER_HEARTBEAT_FRESH_THRESHOLD_SECONDS + 5.0
    )
    heartbeat_payload = _heartbeat_bytes({"ts": fixed_now - heartbeat_age})

    _patch_local_health_runtime(monkeypatch)
    _install_fake_redis(
        monkeypatch,
        _FakeRedisClient(heartbeat_value=heartbeat_payload, queue_depth=0),
    )
    monkeypatch.setattr(health_routes.time, "time", lambda: fixed_now)

    payload = test_client.get("/health/chat").json()

    assert payload["ok"] is False
    assert payload["status"] == "degraded"
    assert payload["worker"]["status"] == "stale"
    assert payload["worker"]["reason"] == "ok"
    assert payload["completion_service"]["status_reason"] == (
        "worker_heartbeat_stale"
    )
    assert any(
        "worker heartbeat stale" in str(note).lower()
        for note in payload["notes"]
    )


def test_health_chat_marks_malformed_worker_heartbeat_explicitly(
    test_client,
    monkeypatch,
):
    fixed_now = 1_700_000_000.0
    heartbeat_payload = _heartbeat_bytes(
        {
            "worker": "chat",
            "status": "idle",
            "ts": "still-not-a-timestamp",
        }
    )

    _patch_local_health_runtime(monkeypatch)
    _install_fake_redis(
        monkeypatch,
        _FakeRedisClient(heartbeat_value=heartbeat_payload, queue_depth=0),
    )
    monkeypatch.setattr(health_routes.time, "time", lambda: fixed_now)

    payload = test_client.get("/health/chat").json()

    assert payload["ok"] is False
    assert payload["status"] == "unhealthy"
    assert payload["worker"]["status"] == "dead"
    assert payload["worker"]["reason"] == "malformed"
    assert payload["worker"]["detail"] == "timestamp_invalid"
    assert payload["completion_service"]["worker_heartbeat_detected"] is True
    assert payload["completion_service"]["worker_heartbeat_status"] == "dead"
    assert payload["completion_service"]["status_reason"] == (
        "worker_heartbeat_malformed"
    )
    assert any(
        "worker heartbeat malformed" in str(note).lower()
        for note in payload["notes"]
    )


def test_health_chat_preserves_missing_worker_heartbeat_behavior(
    test_client,
    monkeypatch,
):
    fixed_now = 1_700_000_000.0

    _patch_local_health_runtime(monkeypatch)
    _install_fake_redis(
        monkeypatch,
        _FakeRedisClient(heartbeat_value=None, queue_depth=0),
    )
    monkeypatch.setattr(health_routes.time, "time", lambda: fixed_now)

    payload = test_client.get("/health/chat").json()

    assert payload["ok"] is False
    assert payload["status"] == "unhealthy"
    assert payload["worker"]["status"] == "dead"
    assert payload["worker"]["reason"] == "missing"
    assert payload["worker"]["heartbeat_age_seconds"] is None
    assert payload["completion_service"]["worker_heartbeat_detected"] is False
    assert payload["completion_service"]["status_reason"] == (
        "worker_heartbeat_missing"
    )
    assert any(
        "worker heartbeat missing" in str(note).lower()
        for note in payload["notes"]
    )


def test_health_chat_keeps_queue_round_trip_truth_with_fresh_heartbeat(
    test_client,
    monkeypatch,
):
    fixed_now = 1_700_000_000.0
    heartbeat_age = 1.0
    heartbeat_payload = _heartbeat_bytes({"ts": fixed_now - heartbeat_age})

    _patch_local_health_runtime(monkeypatch)
    _install_fake_redis(
        monkeypatch,
        _FakeRedisClient(
            heartbeat_value=heartbeat_payload,
            queue_depth=0,
            pop_value=None,
        ),
    )
    monkeypatch.setattr(health_routes.time, "time", lambda: fixed_now)

    payload = test_client.get("/health/chat").json()

    assert payload["ok"] is False
    assert payload["status"] == "unhealthy"
    assert payload["redis"] == "unhealthy"
    assert payload["worker"]["status"] == "fresh"
    assert payload["worker"]["reason"] == "ok"
    assert payload["completion_service"]["enqueue_test_ok"] is False
    assert payload["completion_service"]["worker_heartbeat_status"] == "fresh"
    assert payload["completion_service"]["status_reason"] == (
        "queue_enqueue_failed"
    )
    assert any(
        "queue round-trip probe failed" in str(note).lower()
        for note in payload["notes"]
    )


@pytest.mark.parametrize(
    ("http_status", "inventory", "observed", "matches", "ready", "denied"),
    [
        (200, {"data": [{"id": "selected"}]}, True, True, True, False),
        (200, {"data": [{"id": "other"}]}, True, False, False, False),
        (200, {"data": []}, True, False, False, False),
        (200, {"data": [{"id": "selected"}, {}]}, False, None, None, False),
        (200, {"data": [{"id": "selected"}], "has_more": True}, False, None, None, False),
        (200, {"error": "malformed"}, False, None, None, False),
        (401, {}, False, None, False, True),
        (403, {}, False, None, False, True),
        (503, {}, False, None, False, False),
    ],
)
def test_readiness_observation_cloud(
    test_client, monkeypatch, http_status, inventory, observed, matches, ready, denied
):
    settings = get_settings()
    for field, value in {
        "LLM_PROVIDER": "groq",
        "ALLOW_CLOUD_PROVIDERS": True,
        "CODEXIFY_LOCAL_ONLY_MODE": False,
        "CODEXIFY_EGRESS_ALLOWLIST": "groq",
        "GROQ_BASE_URL": "https://synthetic.invalid/v1",
        "GROQ_API_KEY": "synthetic-test-credential",
    }.items():
        monkeypatch.setattr(settings, field, value)
    monkeypatch.setattr(health_routes, "_collect_completion_service_health", _healthy_completion_service)
    monkeypatch.setattr(
        health_routes, "resolve_provider_capability",
        lambda *args: {
            "enabled": True, "authorized": True, "available": True,
            "default_model": "selected", "model_index": {"state": "available"},
        },
    )
    calls = []

    def probe(url, **kwargs):
        assert url == "https://synthetic.invalid/v1/models"
        assert kwargs["headers"]["Authorization"] == "Bearer synthetic-test-credential"
        calls.append(url)
        return _MockResponse(inventory, http_status)

    monkeypatch.setattr(health_routes.requests, "get", probe)
    response = test_client.get("/api/health/llm")
    assert response.status_code == 200 and len(calls) == 1
    assert "synthetic-test-credential" not in response.text
    body = response.json()
    details = body["details"]
    assert details["provider_truth"]["configured"] is True
    assert details["provider_truth"]["attempted"] is False
    assert details["provider_truth"]["completed"] is False
    assert details["inventory_observed"] is observed
    assert details["configured_model_available"] is matches
    assert details["observed_ready"] is ready
    assert details["models_available"] is ready
    assert details["probe_denied"] is denied
    assert details["probe_observed_at"]
    assert (body["status"] == "ok") is (ready is True)
    assert body["release_hold"] is True


def test_readiness_observation_local_inventory_and_stale_cache(test_client, monkeypatch):
    monkeypatch.setattr(health_routes, "_collect_completion_service_health", _healthy_completion_service)
    monkeypatch.setattr(health_routes.requests, "get", _mock_local_runtime_request)
    monkeypatch.setattr(get_settings(), "GROQ_API_KEY", "synthetic-test-credential")
    monkeypatch.setattr(
        health_routes, "_probe_local_llm", lambda *_: pytest.fail("redundant health request")
    )
    first = test_client.get("/health/llm").json()["details"]
    assert first["inventory_observed"] and first["configured_model_available"]
    assert first["observed_ready"] and first["models_available"]
    assert first["cache"] == "discovery_reused"
    assert first["probe_observed_at"]
    assert first["provider_truth"]["completed"] is False

    # A configured model name without current discovery does not prove readiness.
    monkeypatch.setattr(
        ai_router, "resolve_local_execution_model",
        lambda **kw: ai_router.LocalModelResolution(
            model=first["model"], source="LOCAL_CHAT_MODEL", strict=True,
            endpoint_resolution={"state": "degraded"},
        ),
    )
    hit = test_client.get("/health/llm").json()["details"]
    assert hit["cache"] == "hit" and hit["probe_observed_at"] == first["probe_observed_at"]
    assert hit["observed_ready"] is None and hit["configured_model_available"] is None
    assert hit["models_available"] is None and not hit["inventory_observed"]

    monkeypatch.setattr(health_routes, "_LLM_HEALTH_PROBE_TS", 0.0)
    with health_routes._LLM_HEALTH_PROBE_INFLIGHT_LOCK:
        stale = test_client.get("/health/llm").json()
        details = stale["details"]
        assert details["probe_observed_at"] == first["probe_observed_at"]
        assert stale["status"] == "degraded" and details["cache"] == "stale"
        assert details["ok"] is False and details["observed_ready"] is None
        assert details["models_available"] is None
        assert details["provider_truth"]["selectable"] is False
        # The previous target's stale probe cannot follow a base URL change.
        monkeypatch.setattr(get_settings(), "LOCAL_BASE_URL", "http://other.invalid/v1")
        unknown = test_client.get("/health/llm").json()["details"]
        assert unknown["status"] == "unknown"
        assert unknown["observed_ready"] is None and unknown["probe_observed_at"] is None


def test_readiness_observation_credential_cannot_rescue_unavailable_local(test_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "OPENAI_API_KEY", "synthetic-unselected-key")
    monkeypatch.setattr(health_routes, "_collect_completion_service_health", _healthy_completion_service)
    monkeypatch.setattr(health_routes.requests, "get", lambda *_a, **_kw: _MockResponse({}, 503))
    body = test_client.get("/health/llm").json()
    assert body["release_hold"] is True
    details = body["details"]
    assert details["provider"] == "local" and details["observed_ready"] is False
    assert details["models_available"] is False and details["inventory_observed"] is False
    assert details["configured_model_available"] is None
    assert details["provider_truth"]["selectable"] is False
    assert "synthetic-unselected-key" not in str(details)


def test_readiness_observation_local_denied_inventory_before_healthy_ping(test_client, monkeypatch):
    monkeypatch.setattr(health_routes, "_collect_completion_service_health", _healthy_completion_service)
    calls = []

    def get(url, **kwargs):
        calls.append(url)
        if url.endswith(("/models", "/api/tags")):
            return _MockResponse({}, 403)
        return _MockResponse({"status": "ok"})

    monkeypatch.setattr(health_routes.requests, "get", get)
    details = test_client.get("/api/health/llm").json()["details"]
    assert calls and all(url.endswith(("/models", "/api/tags")) for url in calls)
    assert details["probe_denied"] and not details["inventory_observed"]
    assert details["configured_model_available"] is None and details["observed_ready"] is False
    assert not details["provider_truth"]["selectable"]
    assert details["probe_observed_at"]


def test_readiness_observation_real_registry_cloud_selection(test_client, monkeypatch):
    settings = get_settings()
    for field, value in {
        "LLM_PROVIDER": "groq",
        "ALLOW_CLOUD_PROVIDERS": True,
        "CODEXIFY_LOCAL_ONLY_MODE": False,
        "CODEXIFY_EGRESS_ALLOWLIST": "groq",
        "GROQ_API_KEY": "synthetic-key",
        "GROQ_BASE_URL": "https://synthetic.invalid/v1",
        "GROQ_MODEL": "llama-3.3-70b-versatile",
    }.items():
        monkeypatch.setattr(settings, field, value)
    monkeypatch.setattr(health_routes, "_collect_completion_service_health", _healthy_completion_service)
    monkeypatch.setattr(
        health_routes.requests, "get",
        lambda *args, **kwargs: _MockResponse({"data": [{"id": settings.GROQ_MODEL}]}),
    )
    body = test_client.get("/api/health/llm").json()
    assert body["status"] == "ok" and body["details"]["status"] == "online"
    assert body["details"]["observed_ready"] and body["details"]["inventory_observed"]
    assert body["details"]["provider_truth"]["authorized"]
    assert body["details"]["provider_truth"]["selectable"]
    assert body["release_hold"]


@pytest.mark.parametrize(("key", "field"), [("models", "name"), ("data", "id")])
@pytest.mark.parametrize(
    ("code", "flags", "bad_row", "state"),
    [
        (206, {}, False, "partial"),
        (200, {"partial": True}, False, "partial"),
        (200, {"complete": False}, False, "partial"),
        (200, {"next_cursor": "more"}, False, "partial"),
        (200, {"stale": True}, False, "stale"),
        (200, {"status": "stale"}, False, "stale"),
        (200, {"status": "partial"}, False, "partial"),
        (200, {"status": "unavailable"}, False, "invalid"),
        (200, {"total": 2}, False, "partial"),
        (200, {"ok": False}, False, "invalid"),
        (200, {"error": "private diagnostic"}, False, "invalid"),
        (200, {}, True, "invalid"),
    ],
)
def test_readiness_observation_rejects_incomplete_local_target(
    test_client, monkeypatch, key, field, code, flags, bad_row, state
):
    monkeypatch.setattr(health_routes, "_collect_completion_service_health", _healthy_completion_service)
    monkeypatch.setattr(health_routes, "_LLM_HEALTH_PROBE_CACHE", None)
    rows = [{field: "qwen3.5:0.8b"}]
    if bad_row:
        rows.append({field: 42})

    def probe(url, **kwargs):
        if url.endswith(("/models", "/api/tags")):
            return _MockResponse({key: rows, **flags}, code)
        return _MockResponse({"status": "ok"})

    monkeypatch.setattr(health_routes.requests, "get", probe)
    response = test_client.get("/health/llm")
    assert "private diagnostic" not in response.text
    body = response.json()
    details = body["details"]
    assert details["observed_ready"] is None and details["models_available"] is None
    assert details["configured_model_available"] is None
    assert details["inventory_observed"] is False and details["inventory_state"] == state
    assert details["endpoint_reachable"] is True
    assert not details["provider_truth"]["selectable"]
    assert body["status"] == "degraded"
    assert not details.get("advertised_models")
    if state == "stale":
        assert details["status"] == "stale" and details["probe_observed_at"] is None


def test_readiness_observation_local_complete_empty(test_client, monkeypatch):
    monkeypatch.setattr(health_routes, "_collect_completion_service_health", _healthy_completion_service)
    monkeypatch.setattr(health_routes, "_LLM_HEALTH_PROBE_CACHE", None)
    monkeypatch.setattr(health_routes.requests, "get", lambda *a, **kw: _MockResponse({"data": []}))
    details = test_client.get("/health/llm").json()["details"]
    assert details["inventory_state"] == "empty" and details["inventory_observed"]
    assert details["configured_model_available"] is False and details["observed_ready"] is False
    assert details["endpoint_reachable"] and details["advertised_models"] == []


@pytest.mark.parametrize("failure", ["request", "decode"])
def test_readiness_observation_local_exception_redacted(test_client, monkeypatch, failure):
    monkeypatch.setattr(health_routes, "_collect_completion_service_health", _healthy_completion_service)
    monkeypatch.setattr(health_routes, "_LLM_HEALTH_PROBE_CACHE", None)

    class BrokenResponse:
        status_code = 200

        def json(self):
            raise ValueError("private diagnostic")

    def get(url, **kw):
        if url.endswith(("/models", "/api/tags")):
            if failure == "request":
                raise health_routes.requests.Timeout("private diagnostic")
            return BrokenResponse()
        return _MockResponse({"status": "ok"})

    monkeypatch.setattr(health_routes.requests, "get", get)
    response = test_client.get("/health/llm")
    assert "private diagnostic" not in response.text
    details = response.json()["details"]
    assert details["observed_ready"] is None and details["configured_model_available"] is None
    assert not details["inventory_observed"]


def test_readiness_observation_local_mixed_evidence(test_client, monkeypatch):
    monkeypatch.setattr(health_routes, "_collect_completion_service_health", _healthy_completion_service)
    monkeypatch.setattr(health_routes, "_LLM_HEALTH_PROBE_CACHE", None)

    def get(url, **kw):
        if url.endswith("/models"):
            return _MockResponse({"data": [{"id": "qwen3.5:0.8b"}], "stale": True})
        return _MockResponse({"models": [{"name": "other"}]})

    monkeypatch.setattr(health_routes.requests, "get", get)
    details = test_client.get("/health/llm").json()["details"]
    assert details["observed_ready"] is None and details["configured_model_available"] is None
    assert details["inventory_state"] == "stale" and not details["inventory_observed"]
    assert not details["provider_truth"]["selectable"]


@pytest.mark.parametrize("code", [408, 429, 503, 404, 405])
@pytest.mark.parametrize("rows", [[], [{"name": "other"}], [{"name": "qwen3.5:0.8b"}]])
def test_readiness_observation_local_inventory_coverage(
    test_client, monkeypatch, code, rows
):
    monkeypatch.setattr(health_routes, "_collect_completion_service_health", _healthy_completion_service)
    monkeypatch.setattr(health_routes, "_LLM_HEALTH_PROBE_CACHE", None)

    def get(url, **kw):
        if url.endswith("/models"):
            return _MockResponse({}, code)
        return _MockResponse({"models": rows})

    monkeypatch.setattr(health_routes.requests, "get", get)
    details = test_client.get("/health/llm").json()["details"]
    match = bool(rows and rows[0]["name"] == "qwen3.5:0.8b")
    complete = match or code in (404, 405)
    expected = match if complete else None
    assert details["configured_model_available"] is expected
    assert details["observed_ready"] is expected and details["models_available"] is expected
    assert details["inventory_observed"] is complete
    if not complete:
        assert details["inventory_state"] == "partial"
        assert not details["provider_truth"]["selectable"]
        assert "failure_kind" not in details["model_resolution"]
