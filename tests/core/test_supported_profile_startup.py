import importlib
import os
from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

_LOCAL_CHAT_ROUTE = "local-chat"

_GUARDIAN_API_ENV_KEYS = (
    "GUARDIAN_API_KEY",
    "ENABLE_CONNECTOR_WORKER",
    "CODEXIFY_SUPPORTED_PROFILE",
    "CODEXIFY_SINGLE_USER_ID",
    "CODEXIFY_CHATGPT_IMPORT_STARTUP_RETRY_CAP",
    "LLM_PROVIDER",
    "ALLOW_CLOUD_PROVIDERS",
    "CODEXIFY_LOCAL_ONLY_MODE",
    "CODEXIFY_EGRESS_ALLOWLIST",
    "LOCAL_RUNTIME_PRESET",
    "LOCAL_BASE_URL",
    "LOCAL_API_KEY",
    "LOCAL_COMPAT_FIRST",
    "LOCAL_PROVIDER_DISPLAY_NAME",
    "LOCAL_PROVIDER_VENDOR",
    "LOCAL_LLM_MODEL",
    "LOCAL_CHAT_MODEL",
    "OPENAI_API_KEY",
    "GROQ_API_KEY",
    "DEEPSEEK_API_KEY",
    "ALIBABA_API_KEY",
    "MINIMAX_API_KEY",
)


def _fake_db() -> MagicMock:
    db = MagicMock()
    db.ensure_sync_job_support.return_value = None
    db.sync_inference_provider_rows_from_catalog.return_value = {
        "provider_rows": 0,
        "providers_created": 0,
        "providers_updated": 0,
        "runtime_created": 0,
    }
    return db


def _load_guardian_api(monkeypatch, **env_overrides):
    fake_db = _fake_db()
    monkeypatch.setenv("GUARDIAN_API_KEY", "test-api-key")
    monkeypatch.setenv("ENABLE_CONNECTOR_WORKER", "0")
    for key in (
        "OPENAI_API_KEY",
        "GROQ_API_KEY",
        "DEEPSEEK_API_KEY",
        "ALIBABA_API_KEY",
        "MINIMAX_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv(
        "CODEXIFY_BETA_CORE_ONLY",
        env_overrides.pop("CODEXIFY_BETA_CORE_ONLY", "false"),
    )
    monkeypatch.setenv("CODEXIFY_SUPPORTED_PROFILE", "v1-local-core-web-mcp")
    monkeypatch.setenv(
        "LLM_PROVIDER", env_overrides.pop("LLM_PROVIDER", "local")
    )
    monkeypatch.setenv(
        "ALLOW_CLOUD_PROVIDERS",
        env_overrides.pop("ALLOW_CLOUD_PROVIDERS", "false"),
    )
    monkeypatch.setenv(
        "CODEXIFY_LOCAL_ONLY_MODE",
        env_overrides.pop("CODEXIFY_LOCAL_ONLY_MODE", "true"),
    )
    monkeypatch.setenv(
        "CODEXIFY_EGRESS_ALLOWLIST",
        env_overrides.pop("CODEXIFY_EGRESS_ALLOWLIST", ""),
    )
    monkeypatch.setenv(
        "LOCAL_RUNTIME_PRESET",
        env_overrides.pop("LOCAL_RUNTIME_PRESET", "whooshd-mlx"),
    )
    monkeypatch.setenv(
        "LOCAL_BASE_URL",
        env_overrides.pop(
            "LOCAL_BASE_URL", "http://host.docker.internal:8000/v1"
        ),
    )
    monkeypatch.setenv(
        "LOCAL_API_KEY", env_overrides.pop("LOCAL_API_KEY", "local")
    )
    monkeypatch.setenv(
        "LOCAL_COMPAT_FIRST", env_overrides.pop("LOCAL_COMPAT_FIRST", "true")
    )
    monkeypatch.setenv(
        "LOCAL_PROVIDER_DISPLAY_NAME",
        env_overrides.pop("LOCAL_PROVIDER_DISPLAY_NAME", "Whoosh'd"),
    )
    monkeypatch.setenv(
        "LOCAL_PROVIDER_VENDOR",
        env_overrides.pop("LOCAL_PROVIDER_VENDOR", "whooshd"),
    )
    monkeypatch.setenv(
        "LOCAL_LLM_MODEL",
        env_overrides.pop("LOCAL_LLM_MODEL", _LOCAL_CHAT_ROUTE),
    )
    monkeypatch.setenv(
        "LOCAL_CHAT_MODEL",
        env_overrides.pop("LOCAL_CHAT_MODEL", _LOCAL_CHAT_ROUTE),
    )
    for key, value in env_overrides.items():
        monkeypatch.setenv(key, value)

    import guardian.core.dependencies as dependencies

    monkeypatch.setattr(dependencies, "init_database", lambda: fake_db)

    import guardian.guardian_api as guardian_api

    guardian_api = importlib.reload(guardian_api)
    monkeypatch.setattr(
        guardian_api, "assert_config_coherence", lambda _settings: None
    )
    monkeypatch.setattr(
        guardian_api.dependencies, "init_database", lambda: fake_db
    )
    monkeypatch.setattr(guardian_api, "chatlog_db", fake_db)
    monkeypatch.setattr(guardian_api, "ensure_default_project", lambda: None)
    monkeypatch.setattr(guardian_api, "init_services", lambda _db: None)
    monkeypatch.setattr(
        guardian_api.memory, "bind_dependencies", lambda **_: None
    )
    monkeypatch.setattr(guardian_api, "load_guardian_db_from_env", lambda: None)
    monkeypatch.setattr(guardian_api.metrics, "set_db_backend", lambda *_: None)
    monkeypatch.setattr(
        guardian_api.task_events, "publish", lambda *_a, **_k: None
    )
    monkeypatch.setattr(guardian_api, "enqueue", lambda *_a, **_k: None)
    settings = guardian_api.get_settings()
    settings.LLM_PROVIDER = os.getenv("LLM_PROVIDER", "local")
    settings.ALLOW_CLOUD_PROVIDERS = (
        os.getenv("ALLOW_CLOUD_PROVIDERS", "false").strip().lower() == "true"
    )
    settings.CODEXIFY_LOCAL_ONLY_MODE = (
        os.getenv("CODEXIFY_LOCAL_ONLY_MODE", "true").strip().lower() == "true"
    )
    settings.CODEXIFY_EGRESS_ALLOWLIST = os.getenv(
        "CODEXIFY_EGRESS_ALLOWLIST", ""
    )
    if hasattr(settings, "LOCAL_RUNTIME_PRESET"):
        settings.LOCAL_RUNTIME_PRESET = os.getenv(
            "LOCAL_RUNTIME_PRESET", "whooshd-mlx"
        )
    settings.LOCAL_BASE_URL = os.getenv(
        "LOCAL_BASE_URL", "http://host.docker.internal:8000/v1"
    )
    settings.LOCAL_API_KEY = os.getenv("LOCAL_API_KEY", "local")
    settings.LOCAL_COMPAT_FIRST = (
        os.getenv("LOCAL_COMPAT_FIRST", "true").strip().lower() == "true"
    )
    settings.LOCAL_PROVIDER_DISPLAY_NAME = os.getenv(
        "LOCAL_PROVIDER_DISPLAY_NAME", "Whoosh'd"
    )
    settings.LOCAL_PROVIDER_VENDOR = os.getenv("LOCAL_PROVIDER_VENDOR", "whooshd")
    settings.LOCAL_LLM_MODEL = os.getenv(
        "LOCAL_LLM_MODEL", _LOCAL_CHAT_ROUTE
    )
    settings.LOCAL_CHAT_MODEL = os.getenv(
        "LOCAL_CHAT_MODEL", _LOCAL_CHAT_ROUTE
    )
    settings.OPENAI_API_KEY = None
    settings.GROQ_API_KEY = None
    settings.DEEPSEEK_API_KEY = None
    settings.ALIBABA_API_KEY = None
    settings.MINIMAX_API_KEY = None
    return guardian_api


def _snapshot_guardian_api_env() -> dict[str, str | None]:
    return {key: os.environ.get(key) for key in _GUARDIAN_API_ENV_KEYS}


def _restore_guardian_api_env(snapshot: dict[str, str | None]) -> None:
    for key, value in snapshot.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


@contextmanager
def _loaded_guardian_api(monkeypatch, **env_overrides):
    snapshot = _snapshot_guardian_api_env()
    guardian_api = _load_guardian_api(monkeypatch, **env_overrides)
    try:
        yield guardian_api
    finally:
        _restore_guardian_api_env(snapshot)
        from guardian.core import event_bus

        event_bus.reset()
        importlib.reload(guardian_api)


def test_supported_profile_health_reports_active_profile(monkeypatch) -> None:
    with _loaded_guardian_api(monkeypatch) as guardian_api:
        guardian_api._refresh_supported_profile_state(
            guardian_api.app, guardian_api.get_settings()
        )

        client = TestClient(guardian_api.app)
        try:
            response = client.get("/health")
            assert response.status_code == 200
            payload = response.json()
            assert payload["status"] == "ok"
            assert (
                payload["supported_profile"]["name"] == "v1-local-core-web-mcp"
            )
            assert payload["supported_profile"]["valid"] is True
        finally:
            client.close()


def test_supported_profile_health_loads_during_startup(monkeypatch) -> None:
    with _loaded_guardian_api(monkeypatch) as guardian_api:
        with TestClient(guardian_api.app) as client:
            response = client.get("/api/health/llm")
            assert response.status_code == 200
            payload = response.json()
            details = payload["details"]
            supported_profile = details["supported_profile"]

            assert supported_profile["name"] == "v1-local-core-web-mcp"
            assert supported_profile["valid"] is True
            assert supported_profile["release_hold"] is False
            mounted = set(supported_profile["routes"]["mounted"])
            assert {
                "imprint",
                "system_prompt",
                "system_docs",
                "connections",
            } <= mounted
            assert "connectors" not in mounted
            assert details["provider_truth"]["supported_profile_name"] == (
                "v1-local-core-web-mcp"
            )
            assert details["provider_truth"]["supported_profile_valid"] is True


def test_supported_profile_startup_fails_on_provider_drift(monkeypatch) -> None:
    with _loaded_guardian_api(monkeypatch, LLM_PROVIDER="groq") as guardian_api:
        with pytest.raises(RuntimeError, match="supported profile drift"):
            guardian_api._refresh_supported_profile_state(
                guardian_api.app, guardian_api.get_settings()
            )


def test_startup_chatgpt_import_sweep_uses_single_user_cap(monkeypatch) -> None:
    captured: dict[str, object] = {}

    with _loaded_guardian_api(
        monkeypatch,
        CODEXIFY_SINGLE_USER_ID="single-user",
        CODEXIFY_CHATGPT_IMPORT_STARTUP_RETRY_CAP="7",
    ) as guardian_api:

        def fake_retry(*, user_id, limit=5000):
            captured["user_id"] = user_id
            captured["limit"] = limit
            return {
                "embedding_candidates": 0,
                "embeddings_persisted": 0,
                "embeddings_failed": 0,
                "embedding_coverage_degraded": False,
            }

        monkeypatch.setattr(
            "backend.rag.chatgpt_migration.retry_chatgpt_import_embeddings",
            fake_retry,
        )

        with TestClient(guardian_api.app):
            pass

    assert captured["user_id"] == "single-user"
    assert captured["limit"] == 7


def test_startup_chatgpt_import_sweep_uses_default_cap(monkeypatch) -> None:
    captured: dict[str, object] = {}

    with _loaded_guardian_api(
        monkeypatch,
        CODEXIFY_SINGLE_USER_ID="single-user",
    ) as guardian_api:

        def fake_retry(*, user_id, limit=5000):
            captured["user_id"] = user_id
            captured["limit"] = limit
            return {
                "embedding_candidates": 0,
                "embeddings_persisted": 0,
                "embeddings_failed": 0,
                "embedding_coverage_degraded": False,
            }

        monkeypatch.setattr(
            "backend.rag.chatgpt_migration.retry_chatgpt_import_embeddings",
            fake_retry,
        )

        with TestClient(guardian_api.app):
            pass

    assert captured["user_id"] == "single-user"
    assert captured["limit"] == 128


@pytest.mark.parametrize("profile", ["off", "IZ-A", "IZ-B"])
@pytest.mark.parametrize("skip_seeding", ["0", "1"])
def test_inference_zero_admission_before_startup_warmup(
    monkeypatch, profile, skip_seeding
):
    from guardian.core.config import Settings

    monkeypatch.setenv("CODEXIFY_SKIP_STARTUP_SEEDING", skip_seeding)
    monkeypatch.setenv("CODEXIFY_INFERENCE_ZERO_PROFILE", profile)
    selected = Settings(_env_file=None).CODEXIFY_INFERENCE_ZERO_PROFILE
    with _loaded_guardian_api(monkeypatch) as api:
        monkeypatch.setattr(api.get_settings(), "CODEXIFY_INFERENCE_ZERO_PROFILE", selected)
        monkeypatch.setattr(api, "ensure_system_dirs", lambda: None)
        monkeypatch.setattr(api, "get_vector_store", lambda: None)
        monkeypatch.setattr(
            "guardian.runtime.ingest.seed_pipeline.seed_global_system_docs",
            lambda *_a, **_kw: {},
        )
        monkeypatch.setattr(api, "_schedule_chatgpt_import_startup_sweep", lambda _: None)
        monkeypatch.setattr(api, "_run_builtin_help_startup_ingest", lambda *_a: None)
        tasks = []
        events = []
        monkeypatch.setattr(api, "enqueue", lambda task, lane: tasks.append((task, lane)))
        monkeypatch.setattr(api.task_events, "publish", lambda *args: events.append(args))
        for _ in range(2):
            with TestClient(api.app):
                assert api.app.state.supported_profile["valid"] is True
        if profile == "off":
            assert len(tasks) == 2
            assert tasks[0][0].task_id != tasks[1][0].task_id
            for task, lane in tasks:
                assert task.models == [_LOCAL_CHAT_ROUTE]
                assert task.origin == "startup" and lane == "codexify:queue:system"
            assert events == [
                (task.task_id, "task.created", {"type": "warmup", "origin": "startup"})
                for task, _ in tasks
            ]
        else:
            assert tasks == []
            assert events == []


@pytest.mark.parametrize("profile", ["IZ-A", "IZ-B", "off"])
def test_incidental_work_stops_before_admission(monkeypatch, profile):
    monkeypatch.setenv("CODEXIFY_SKIP_STARTUP_SEEDING", "0")
    with _loaded_guardian_api(monkeypatch) as api:
        monkeypatch.setattr(api.get_settings(), "CODEXIFY_INFERENCE_ZERO_PROFILE", profile)
        db = api.chatlog_db
        monkeypatch.setattr(api, "ensure_system_dirs", lambda: None)
        monkeypatch.setattr(api, "get_vector_store", MagicMock())
        system = MagicMock(return_value={"candidate_count": 1, "seeded": 0})
        help_ingest = MagicMock(return_value={"status": "deferred"})
        retry = MagicMock()
        monkeypatch.setattr("guardian.runtime.ingest.seed_pipeline.seed_global_system_docs", system)
        monkeypatch.setattr(api.builtin_help_ingest, "ingest_builtin_help_document", help_ingest)
        monkeypatch.setattr(api, "load_guardian_db_from_env", lambda: db)
        monkeypatch.setattr(api, "get_or_create_default_user", lambda _: None)
        monkeypatch.setattr(api, "_schedule_chatgpt_import_startup_sweep", retry)
        deferred = profile != "off"
        for _ in range(2):
            with TestClient(api.app):
                assert api.app.state.startup_import_embedding_deferred is deferred
        assert system.call_count == help_ingest.call_count == 2
        assert all(c.kwargs.get("defer_indexing", False) is deferred for c in system.call_args_list)
        assert all(c.kwargs.get("defer_indexing", False) is deferred for c in help_ingest.call_args_list)
        assert retry.call_count == db.sync_inference_provider_rows_from_catalog.call_count == (
            0 if deferred else 2
        )
        assert db.ensure_sync_job_support.call_count == 2
        if deferred:
            api.get_vector_store.assert_not_called()


@pytest.mark.parametrize("profile", ["off", "IZ-A", "IZ-B"])
@pytest.mark.parametrize("required", [False, True])
def test_required_embedder_never_invoked_in_iz(monkeypatch, profile, required):
    from guardian.core import dependencies

    monkeypatch.setenv("LOCAL_EMBEDDINGS_REQUIRED", "1" if required else "0")
    monkeypatch.setattr(dependencies.get_core_settings(), "CODEXIFY_INFERENCE_ZERO_PROFILE", profile)
    factory = MagicMock()
    monkeypatch.setattr(dependencies, "_vector_store", None)
    monkeypatch.setattr(dependencies, "_sensors", None)
    monkeypatch.setattr(dependencies, "VectorStore", factory)
    monkeypatch.setattr(dependencies, "Sensors", MagicMock())
    if required and profile != "off":
        with pytest.raises(RuntimeError, match="LOCAL_EMBEDDINGS_REQUIRED"):
            dependencies.init_services(_fake_db())
        factory.assert_not_called()
    else:
        dependencies.init_services(_fake_db())
        factory.assert_called_once_with(initialize_embedder=required)
