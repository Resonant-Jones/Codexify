from types import SimpleNamespace

from guardian.core.supported_profile import (
    load_supported_profile,
    validate_supported_profile_runtime,
)


def _settings(**overrides):
    values = {
        "LLM_PROVIDER": "local",
        "ALLOW_CLOUD_PROVIDERS": False,
        "CODEXIFY_LOCAL_ONLY_MODE": True,
        "CODEXIFY_EGRESS_ALLOWLIST": "",
        "LOCAL_RUNTIME_PRESET": "whooshd-mlx",
        "LOCAL_BASE_URL": "http://host.docker.internal:8000/v1",
        "LOCAL_API_KEY": "local",
        "LOCAL_COMPAT_FIRST": True,
        "LOCAL_PROVIDER_DISPLAY_NAME": "Whoosh'd",
        "LOCAL_PROVIDER_VENDOR": "whooshd",
        "LOCAL_LLM_MODEL": "",
        "LOCAL_CHAT_MODEL": "",
        "DEEPSEEK_CHAT_MODEL": "",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_local_profile_with_local_auth_is_valid(monkeypatch) -> None:
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "local")

    mismatches = validate_supported_profile_runtime(
        load_supported_profile("v1-local-core-web-mcp"), settings=_settings()
    )

    assert mismatches == []


def test_local_profile_rejects_remote_auth_when_auth_is_quarantined(
    monkeypatch,
) -> None:
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "remote")

    mismatches = validate_supported_profile_runtime(
        load_supported_profile("v1-local-core-web-mcp"), settings=_settings()
    )

    assert len(mismatches) == 1
    assert "GUARDIAN_AUTH_MODE='remote'" in mismatches[0]
    assert "v1-local-core-web-mcp" in mismatches[0]
    assert "quarantines 'auth'" in mismatches[0]


def test_tester_profile_with_remote_auth_remains_valid(monkeypatch) -> None:
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "remote")

    mismatches = validate_supported_profile_runtime(
        load_supported_profile("v1-friends-family-web"),
        settings=_settings(
            LLM_PROVIDER="deepseek",
            ALLOW_CLOUD_PROVIDERS=True,
            CODEXIFY_LOCAL_ONLY_MODE=False,
            CODEXIFY_EGRESS_ALLOWLIST="deepseek",
            LOCAL_RUNTIME_PRESET="",
            LOCAL_COMPAT_FIRST=False,
            LOCAL_PROVIDER_DISPLAY_NAME="",
            LOCAL_PROVIDER_VENDOR="",
        ),
    )

    assert mismatches == []


def test_structured_qualification_requires_isolated_account_runtime(monkeypatch):
    profile = load_supported_profile("v1-structured-content-qualification-web")
    assert profile.surface == "internal-proof-only-structured-content-web"
    assert profile.public_extensions == ()
    assert profile.enabled_routes == ("health",)
    assert profile.version == 2
    assert {
        "worker-account-import",
        "worker-document-embed",
        "worker-chat",
        "chroma",
    } <= set(profile.required_services)
    assert set(profile.internal_only_routes) == {
        "auth",
        "onboarding",
        "connections",
        "notion_setup",
        "notion_knowledge",
        "migration",
        "media",
        "documents",
        "projects",
        "api_projects",
        "api_chat",
    }
    for label in (
        "chat",
        "command_bus",
        "connectors",
        "tools",
        "embeddings",
        "unknown",
    ):
        assert not profile.allows_route(label)
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "remote")
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    settings = _settings(CODEXIFY_MULTI_USER_ENABLED=True)
    assert validate_supported_profile_runtime(profile, settings=settings) == []
    assert validate_supported_profile_runtime(
        profile, settings=settings, enabled_routes={"health"}
    )
    assert validate_supported_profile_runtime(profile, settings=_settings())
    for mode in ("public_allowlist", "private_preview"):
        monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", mode)
        assert validate_supported_profile_runtime(profile, settings=settings), mode
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "local")
    assert validate_supported_profile_runtime(profile, settings=settings)


def test_structured_qualification_does_not_promote_shipped_profiles():
    from guardian.core.supported_profile import DEFAULT_SUPPORTED_PROFILE_NAME

    assert DEFAULT_SUPPORTED_PROFILE_NAME == "v1-local-core-web-mcp"
    for name, expected in (
        (
            DEFAULT_SUPPORTED_PROFILE_NAME,
            ("quarantined", "enabled", "internal_only", "enabled"),
        ),
        (
            "v1-friends-family-web",
            ("enabled", "quarantined", "quarantined", "quarantined"),
        ),
        (
            "v1-whooshd-deepseek-web",
            ("enabled", "internal_only", "internal_only", "quarantined"),
        ),
    ):
        profile = load_supported_profile(name)
        assert (
            tuple(
                profile.route_status(label)
                for label in ("auth", "connections", "notion_setup", "notion_knowledge")
            )
            == expected
        )


def test_shipped_apps_exclude_qualification_admission(monkeypatch):
    import importlib

    import guardian.guardian_api as api

    try:
        with monkeypatch.context() as env:
            env.setenv("GUARDIAN_API_KEY", "synthetic-profile-check")
            env.setenv("CODEXIFY_ENABLE_MIGRATION_ROUTES", "1")
            env.setenv("CODEXIFY_ENABLE_NOTION_KNOWLEDGE_ROUTES", "1")
            env.setenv("CODEXIFY_BETA_CORE_ONLY", "false")
            for name in (
                "v1-local-core-web-mcp",
                "v1-friends-family-web",
                "v1-whooshd-deepseek-web",
            ):
                env.setenv("CODEXIFY_SUPPORTED_PROFILE", name)
                app = importlib.reload(api).app
                paths = {r.path for r in app.routes if hasattr(r, "path")}
                assert not any(p.endswith("/guardian-access") for p in paths)
                assert "/api/imports/openai-account" in paths
                assert not any(p.startswith("/api/imports/notion") for p in paths)
                assert ("/api/auth/login" in paths) == (name != "v1-local-core-web-mcp")
                assert ("/api/knowledge/notion/search" in paths) == (
                    name == "v1-local-core-web-mcp"
                )
    finally:
        importlib.reload(api)
