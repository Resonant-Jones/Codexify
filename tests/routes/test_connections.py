"""Connections read API projection tests.

Verifies the aggregation seam: catalog + per-user channel config +
safe oauth projection + provider-registry authorization truth, with no
credential material ever serialized.
"""

from __future__ import annotations

import datetime
from contextlib import contextmanager

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from guardian.db import models as db_models
from guardian.routes import connections

_API_KEY = "test-api-key"
_SERVER_USER_ID = "local_user"


class _TestDB:
    def __init__(self) -> None:
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        db_models.Base.metadata.create_all(
            self.engine,
            tables=[
                db_models.ChannelConfig.__table__,
                db_models.OAuthConnection.__table__,
                db_models.NotionConnectionCredential.__table__,
            ],
        )
        self._SessionLocal = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
        )

    @contextmanager
    def get_session(self):
        session = self._SessionLocal()
        try:
            yield session
        finally:
            session.close()

    def add_channel_config(
        self, *, user_id: str, channel: str, config_json: dict | None = None
    ) -> None:
        with self.get_session() as session:
            session.add(
                db_models.ChannelConfig(
                    user_id=user_id,
                    channel=channel,
                    config_json=config_json or {},
                )
            )
            session.commit()

    def add_oauth_connection(
        self,
        *,
        oauth_id: int,
        user_id: str,
        provider: str,
        mode: str = "node_local",
        status: str = "connected",
        scopes: list[str] | None = None,
        expires_at: datetime.datetime | None = None,
        last_error: str | None = None,
    ) -> None:
        with self.get_session() as session:
            session.add(
                db_models.OAuthConnection(
                    id=oauth_id,
                    user_id=user_id,
                    provider=provider,
                    mode=mode,
                    scopes=scopes or [],
                    status=status,
                    encrypted_access_token="SHOULD_NEVER_BE_SERIALIZED",
                    encrypted_refresh_token="SHOULD_NEVER_BE_SERIALIZED",
                    expires_at=expires_at,
                    last_error=last_error,
                )
            )
            session.commit()


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, _TestDB]:
    monkeypatch.setenv("GUARDIAN_API_KEY", _API_KEY)
    monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", _SERVER_USER_ID)
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("LOCAL_DEV", "false")
    db = _TestDB()
    connections.configure_db(db)
    app = FastAPI()
    app.include_router(connections.router)
    return TestClient(app), db


def _headers() -> dict[str, str]:
    return {"X-API-Key": _API_KEY, "X-User-Id": "spoof-a"}


def _items_by_id(payload: dict) -> dict[str, dict]:
    return {item["id"]: item for item in payload["items"]}


def test_connections_requires_api_key(
    client: tuple[TestClient, _TestDB],
) -> None:
    test_client, _ = client
    response = test_client.get(
        "/api/connections", headers={"X-API-Key": ""}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Missing API key"


def test_list_returns_all_four_categories(
    client: tuple[TestClient, _TestDB],
) -> None:
    test_client, _ = client
    response = test_client.get("/api/connections", headers=_headers())
    assert response.status_code == 200
    payload = response.json()
    assert payload["categories"] == ["inference", "knowledge", "messaging", "web"]
    items = _items_by_id(payload)
    assert {"slack", "discord", "telegram"} <= set(items)
    assert {"firecrawl", "searxng", "brave", "ddgs", "tavily", "exa",
            "parallel", "xai_grok"} <= set(items)
    assert {"deepseek", "openai_api", "openrouter", "minimax_api",
            "codex_chatgpt"} <= set(items)
    assert items["notion"]["category"] == "knowledge"
    assert items["notion"]["capabilities"] == ["content_read", "content_search"]
    assert items["notion"]["setup_state"] == "needs_setup"
    assert items["notion"]["validation"]["state"] == "unconfigured"
    assert items["google_drive"]["category"] == "knowledge"
    assert items["google_drive"]["capabilities"] == ["content_read", "content_search"]
    # The Google Drive adapter exists but cannot launch without a legitimate
    # node-owned OAuth application registration.
    assert items["google_drive"]["setup_state"] == "unavailable"
    assert items["google_drive"]["oauth"]["backend_handler_exists"] is True
    assert items["google_drive"]["oauth"]["launchable"] is False


def test_channel_config_presence_marks_entry_configured(
    client: tuple[TestClient, _TestDB],
) -> None:
    test_client, db = client
    db.add_channel_config(user_id=_SERVER_USER_ID, channel="telegram")
    db.add_channel_config(user_id="foreign_user", channel="slack")

    response = test_client.get("/api/connections", headers=_headers())
    items = _items_by_id(response.json())

    assert items["telegram"]["setup_state"] == "configured"
    # foreign user's config must never leak into this user's projection
    assert items["slack"]["setup_state"] == "unavailable"
    assert items["discord"]["setup_state"] == "unavailable"


def test_unimplemented_entries_report_unavailable(
    client: tuple[TestClient, _TestDB],
) -> None:
    test_client, _ = client
    response = test_client.get("/api/connections", headers=_headers())
    items = _items_by_id(response.json())
    for entry_id in ("whatsapp", "firecrawl", "openrouter", "qwen_oauth"):
        assert items[entry_id]["implementation_state"] == "unimplemented"
        assert items[entry_id]["setup_state"] == "unavailable"


def test_oauth_rows_project_only_safe_fields(
    client: tuple[TestClient, _TestDB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_client, db = client
    # Force a clean, unconfigured state regardless of env leaked from
    # earlier tests in the run.
    for env_var in (
        "MINIMAX_OAUTH_CLIENT_ID",
        "MINIMAX_OAUTH_AUTHORIZE_URL",
        "MINIMAX_OAUTH_TOKEN_URL",
        "MINIMAX_OAUTH_ALLOWED_HOSTS",
    ):
        monkeypatch.delenv(env_var, raising=False)
    expires = datetime.datetime(
        2026, 9, 1, 12, 0, 0, tzinfo=datetime.timezone.utc
    )
    db.add_oauth_connection(
        oauth_id=1,
        user_id=_SERVER_USER_ID,
        provider="minimax_oauth",
        status="connected",
        scopes=["chat"],
        expires_at=expires,
    )

    response = test_client.get(
        "/api/connections/minimax_oauth", headers=_headers()
    )
    assert response.status_code == 200
    item = response.json()
    # The MiniMax OAuth backend handler is now implemented, so setup is
    # launchable only when the node has legitimate configuration.
    # Without node config the entry remains visibly unavailable even
    # though a safe oauth_connections row is projected.
    assert item["setup_state"] == "unavailable"
    oauth = item["oauth"]
    assert oauth["backend_handler_exists"] is True
    assert oauth["launchable"] is False
    assert oauth["node_configured"] is False
    connection_row = oauth["connection"]
    assert connection_row["provider"] == "minimax_oauth"
    assert connection_row["status"] == "connected"
    assert connection_row["scopes"] == ["chat"]
    # SQLite stores timezone-aware timestamps without offset; compare
    # parsed instants rather than string forms.
    assert datetime.datetime.fromisoformat(
        connection_row["expires_at"]
    ) == expires.replace(tzinfo=None)
    assert connection_row["error_kind"] is None
    for key in ("encrypted_access_token", "encrypted_refresh_token",
                "access_token", "refresh_token", "relay_grant_id"):
        assert key not in connection_row


def test_oauth_error_is_sanitized_classification_only(
    client: tuple[TestClient, _TestDB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_client, db = client
    # Make sure no prior test leaked node OAuth config into the env.
    for env_var in (
        "MINIMAX_OAUTH_CLIENT_ID",
        "MINIMAX_OAUTH_AUTHORIZE_URL",
        "MINIMAX_OAUTH_TOKEN_URL",
        "MINIMAX_OAUTH_ALLOWED_HOSTS",
    ):
        monkeypatch.delenv(env_var, raising=False)
    monkeypatch.setenv(
        "MINIMAX_OAUTH_CLIENT_ID", "codexify-minimax-oauth-client"
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_AUTHORIZE_URL",
        "https://api.minimax.io/oauth/authorize",
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_TOKEN_URL", "https://api.minimax.io/oauth/token"
    )
    db.add_oauth_connection(
        oauth_id=1,
        user_id=_SERVER_USER_ID,
        provider="minimax_oauth",
        status="error",
        last_error="refresh_token exchange failed: invalid_grant <raw text>",
    )
    response = test_client.get(
        "/api/connections/minimax_oauth", headers=_headers()
    )
    item = response.json()
    assert item["setup_state"] == "error"
    connection_row = item["oauth"]["connection"]
    assert connection_row["error_kind"] == "provider_error"
    # Raw error text must never be serialized.
    body_text = response.text.lower()
    assert "invalid_grant" not in body_text
    assert "refresh_token exchange failed" not in body_text
    assert "should_never_be_serialized" not in body_text


def test_no_secret_material_in_full_listing(
    client: tuple[TestClient, _TestDB],
) -> None:
    test_client, db = client
    db.add_oauth_connection(
        oauth_id=1,
        user_id=_SERVER_USER_ID,
        provider="minimax_oauth",
        status="connected",
    )
    response = test_client.get("/api/connections", headers=_headers())
    assert response.status_code == 200
    body = response.text
    assert "encrypted_access_token" not in body
    assert "encrypted_refresh_token" not in body
    assert "SHOULD_NEVER_BE_SERIALIZED" not in body


def test_inference_entries_project_registry_authorization(
    client: tuple[TestClient, _TestDB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_client, _ = client
    # This assertion exercises cloud-provider registry projection in
    # isolation; the supported local profile contract is covered separately.
    monkeypatch.setenv("CODEXIFY_SUPPORTED_PROFILE", "")
    monkeypatch.setenv("ALLOW_CLOUD_PROVIDERS", "true")
    monkeypatch.setenv("CODEXIFY_LOCAL_ONLY_MODE", "false")
    monkeypatch.setenv("CODEXIFY_EGRESS_ALLOWLIST", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-deepseek")

    response = test_client.get(
        "/api/connections/deepseek", headers=_headers()
    )
    item = response.json()
    authorization = item["authorization"]
    assert authorization["registered"] is True
    assert authorization["registry_provider_id"] == "deepseek"
    assert authorization["authorized"] is True
    assert authorization["available"] is True
    assert item["setup_state"] == "configured"
    # api-key only; never OAuth.
    assert item["auth_methods"] == ["api_key"]
    assert item["oauth"] is None


def test_inference_without_credentials_reports_needs_setup(
    client: tuple[TestClient, _TestDB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_client, _ = client
    monkeypatch.setenv("ALLOW_CLOUD_PROVIDERS", "true")
    monkeypatch.setenv("CODEXIFY_LOCAL_ONLY_MODE", "false")
    monkeypatch.setenv("CODEXIFY_EGRESS_ALLOWLIST", "deepseek")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    response = test_client.get(
        "/api/connections/deepseek", headers=_headers()
    )
    item = response.json()
    authorization = item["authorization"]
    assert authorization["authorized"] is False
    assert item["setup_state"] == "needs_setup"


def test_unlisted_inference_entry_is_not_registry_authorized(
    client: tuple[TestClient, _TestDB],
) -> None:
    test_client, _ = client
    response = test_client.get(
        "/api/connections/openrouter", headers=_headers()
    )
    item = response.json()
    assert item["authorization"]["registered"] is False
    assert item["setup_state"] == "unavailable"


def test_unknown_connection_id_returns_404(
    client: tuple[TestClient, _TestDB],
) -> None:
    test_client, _ = client
    response = test_client.get(
        "/api/connections/does_not_exist", headers=_headers()
    )
    assert response.status_code == 404


def test_runtime_binding_reports_real_adapters_only(
    client: tuple[TestClient, _TestDB],
) -> None:
    test_client, _ = client
    response = test_client.get("/api/connections", headers=_headers())
    items = _items_by_id(response.json())
    assert (
        items["slack"]["runtime_binding"]["adapter"]
        == "guardian.channels.adapters.slack.SlackAdapter"
    )
    assert items["whatsapp"]["runtime_binding"]["adapter"] is None
    assert items["firecrawl"]["runtime_binding"]["adapter"] is None
    assert items["deepseek"]["runtime_binding"]["registry_provider_id"] == (
        "deepseek"
    )


def test_connections_router_is_read_only(
    client: tuple[TestClient, _TestDB],
) -> None:
    paths = {
        route.path: set(route.methods or ())
        for route in connections.router.routes
    }

    assert paths == {
        "/api/connections": {"GET"},
        "/api/connections/{connection_id}": {"GET"},
    }


def test_minimax_oauth_node_unconfigured_reports_unavailable(
    client: tuple[TestClient, _TestDB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without legitimate MiniMax OAuth node configuration, the entry
    must surface unavailable even though a backend handler exists, with
    no secrets serialized."""

    test_client, _ = client
    for env_var in (
        "MINIMAX_OAUTH_CLIENT_ID",
        "MINIMAX_OAUTH_AUTHORIZE_URL",
        "MINIMAX_OAUTH_TOKEN_URL",
        "MINIMAX_OAUTH_ALLOWED_HOSTS",
    ):
        monkeypatch.delenv(env_var, raising=False)

    response = test_client.get(
        "/api/connections/minimax_oauth", headers=_headers()
    )
    assert response.status_code == 200
    item = response.json()
    assert item["oauth"]["backend_handler_exists"] is True
    assert item["oauth"]["launchable"] is False
    assert item["oauth"]["node_configured"] is False
    # Node unconfigured => unavailable, even with a handler in code.
    assert item["setup_state"] == "unavailable"
    # Provider registry still reports blocked-by-default posture.
    assert item["authorization"]["registered"] is True
    assert item["authorization"]["authorized"] is False
    # No secrets appear in any projection field.
    body = response.text
    for forbidden in (
        "encrypted_access_token",
        "encrypted_refresh_token",
        "access_token",
        "refresh_token",
        "client_id",
        "client_secret",
        "pkce",
        "verifier",
    ):
        assert forbidden not in body, forbidden


def test_minimax_oauth_node_configured_reports_needs_setup(
    client: tuple[TestClient, _TestDB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With legitimate node configuration, the entry surfaces needs_setup
    until the user has authenticated."""

    test_client, _ = client
    monkeypatch.setenv(
        "MINIMAX_OAUTH_CLIENT_ID", "codexify-minimax-oauth-client"
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_AUTHORIZE_URL",
        "https://api.minimax.io/oauth/authorize",
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_TOKEN_URL", "https://api.minimax.io/oauth/token"
    )

    response = test_client.get(
        "/api/connections/minimax_oauth", headers=_headers()
    )
    assert response.status_code == 200
    item = response.json()
    assert item["oauth"]["backend_handler_exists"] is True
    assert item["oauth"]["launchable"] is True
    assert item["oauth"]["node_configured"] is True
    # No persisted row => needs_setup, NOT connected.
    assert item["setup_state"] == "needs_setup"
    assert item["oauth"]["connection"] is None


def test_minimax_oauth_pending_row_projects_authenticating(
    client: tuple[TestClient, _TestDB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pending oauth_connections row projects authenticating, NOT
    connected."""

    test_client, db = client
    monkeypatch.setenv(
        "MINIMAX_OAUTH_CLIENT_ID", "codexify-minimax-oauth-client"
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_AUTHORIZE_URL",
        "https://api.minimax.io/oauth/authorize",
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_TOKEN_URL", "https://api.minimax.io/oauth/token"
    )
    db.add_oauth_connection(
        oauth_id=11,
        user_id=_SERVER_USER_ID,
        provider="minimax_oauth",
        status="pending",
    )

    response = test_client.get(
        "/api/connections/minimax_oauth", headers=_headers()
    )
    assert response.status_code == 200
    item = response.json()
    assert item["setup_state"] == "authenticating"


def test_minimax_oauth_error_row_projects_error(
    client: tuple[TestClient, _TestDB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An error oauth_connections row projects error."""

    test_client, db = client
    monkeypatch.setenv(
        "MINIMAX_OAUTH_CLIENT_ID", "codexify-minimax-oauth-client"
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_AUTHORIZE_URL",
        "https://api.minimax.io/oauth/authorize",
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_TOKEN_URL", "https://api.minimax.io/oauth/token"
    )
    db.add_oauth_connection(
        oauth_id=12,
        user_id=_SERVER_USER_ID,
        provider="minimax_oauth",
        status="error",
        last_error="access_denied",
    )

    response = test_client.get(
        "/api/connections/minimax_oauth", headers=_headers()
    )
    assert response.status_code == 200
    item = response.json()
    assert item["setup_state"] == "error"
    # Provider error text never appears in the projection.
    assert "access_denied" not in response.text
    # But the bounded error_kind classification IS serialized.
    assert item["oauth"]["connection"]["error_kind"] == "provider_error"


def test_minimax_oauth_connected_row_projects_connected(
    client: tuple[TestClient, _TestDB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A connected oauth_connections row projects connected. The registry
    authorization remains NOT authorized under the supported profile.
    """

    test_client, db = client
    monkeypatch.setenv(
        "MINIMAX_OAUTH_CLIENT_ID", "codexify-minimax-oauth-client"
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_AUTHORIZE_URL",
        "https://api.minimax.io/oauth/authorize",
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_TOKEN_URL", "https://api.minimax.io/oauth/token"
    )
    db.add_oauth_connection(
        oauth_id=13,
        user_id=_SERVER_USER_ID,
        provider="minimax_oauth",
        status="connected",
    )

    response = test_client.get(
        "/api/connections/minimax_oauth", headers=_headers()
    )
    assert response.status_code == 200
    item = response.json()
    assert item["setup_state"] == "connected"
    # Provider-registry authorization remains unchanged: not authorized
    # under the supported profile. OAuth credentials are NOT executable.
    assert item["authorization"]["registered"] is True
    assert item["authorization"]["authorized"] is False


def test_minimax_api_relationship_to_oauth_is_unchanged(
    client: tuple[TestClient, _TestDB],
) -> None:
    """The MiniMax API-key entry remains separate from MiniMax OAuth."""

    test_client, _ = client
    response = test_client.get(
        "/api/connections/minimax_api", headers=_headers()
    )
    assert response.status_code == 200
    item = response.json()
    assert item["id"] == "minimax_api"
    assert item["auth_methods"] == ["api_key"]
    assert item["oauth"] is None
    assert item["implementation_state"] == "implemented"


def test_setup_launchability_gate_does_not_enable_other_oauth_entries(
    client: tuple[TestClient, _TestDB],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The launchability gate is minimax-specific. Other OAuth entries
    must remain disabled even if the node happens to have OAuth
    configuration."""

    test_client, _ = client
    monkeypatch.setenv(
        "MINIMAX_OAUTH_CLIENT_ID", "codexify-minimax-oauth-client"
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_AUTHORIZE_URL",
        "https://api.minimax.io/oauth/authorize",
    )
    monkeypatch.setenv(
        "MINIMAX_OAUTH_TOKEN_URL", "https://api.minimax.io/oauth/token"
    )

    response = test_client.get("/api/connections", headers=_headers())
    assert response.status_code == 200
    items = _items_by_id(response.json())
    for entry_id in (
        "codex_chatgpt",
        "qwen_oauth",
        "gemini_oauth",
        "xai_oauth",
        "nous_portal",
        "github_copilot",
        "anthropic_subscription",
    ):
        oauth = items[entry_id]["oauth"]
        assert oauth["backend_handler_exists"] is False, entry_id
        assert oauth["launchable"] is False, entry_id
        assert items[entry_id]["setup_state"] == "unavailable", entry_id


@pytest.mark.parametrize("missing", ["channel", "oauth", "database"])
def test_storage_observation_distinguishes_unavailable_from_empty(
    client, monkeypatch, missing
):
    test_client, db = client
    monkeypatch.setattr(connections, "_oauth_launchable", lambda _: True)
    url = "/api/connections"
    empty = _items_by_id(test_client.get(url, headers=_headers()).json())
    assert empty["minimax_oauth"]["setup_state"] == "needs_setup"
    assert empty["minimax_oauth"]["oauth"]["launchable"] is True
    assert "setup_error_kind" not in empty["telegram"]
    db.add_channel_config(
        user_id=_SERVER_USER_ID, channel="telegram", config_json={"token": "not-public"}
    )
    db.add_oauth_connection(
        oauth_id=1, user_id=_SERVER_USER_ID, provider="minimax_oauth"
    )
    db.add_oauth_connection(
        oauth_id=2, user_id="foreign", provider="google_drive", scopes=["private-scope"]
    )
    configured = _items_by_id(test_client.get(url, headers=_headers()).json())
    assert configured["telegram"]["setup_state"] == "configured"
    assert configured["minimax_oauth"]["setup_state"] == "connected"
    assert configured["google_drive"]["oauth"]["connection"] is None

    if missing == "database":
        monkeypatch.setattr(connections, "_get_db", lambda: None)
    elif missing == "channel":
        db_models.ChannelConfig.__table__.drop(db.engine)
    else:
        db_models.OAuthConnection.__table__.drop(db.engine)
    response = test_client.get(url, headers=_headers())
    assert response.status_code == 200
    items = _items_by_id(response.json())
    for key, store in [("telegram", "channel"), ("minimax_oauth", "oauth")]:
        item = items[key]
        detail = test_client.get(f"{url}/{key}", headers=_headers())
        assert detail.status_code == 200 and detail.json() == item
        if missing in ("database", store):
            assert item["setup_state"] == "unavailable"
            assert item["setup_error_kind"] == "storage_unavailable"
            assert item["runtime_binding"]["setup_route"] is None
            if store == "oauth":
                assert item["oauth"]["node_configured"] is True
                assert item["oauth"]["launchable"] is False
                assert item["oauth"]["connection"] is None
        else:
            assert item == configured[key]
    if missing != "database":
        assert items["notion"]["validation"] == configured["notion"]["validation"]
    assert items["github_knowledge"]["validation"]["state"] == "storage_unavailable"
    for secret in ("private-scope", "not-public", "SHOULD_NEVER", "OperationalError", "SELECT"):
        assert secret not in response.text


def test_storage_observation_denied_requests_never_touch_storage(client, monkeypatch):
    test_client, _ = client
    calls = []
    monkeypatch.setattr(connections, "_get_db", lambda: calls.append(True))
    for suffix in ("", "/telegram", "/minimax_oauth"):
        response = test_client.get("/api/connections" + suffix, headers={"X-API-Key": ""})
        assert response.status_code == 401
        assert "storage" not in response.text and "token" not in response.text
    assert calls == []


def test_storage_observation_projection_error_is_unavailable_and_sanitized(
    client, monkeypatch, caplog
):
    test_client, db = client
    monkeypatch.setattr(connections, "_oauth_launchable", lambda _: True)
    db.add_oauth_connection(
        oauth_id=1, user_id=_SERVER_USER_ID, provider="minimax_oauth"
    )

    def broken_projection(*_args):
        raise ValueError("sensitive-oauth-payload")

    monkeypatch.setattr(connections, "_sanitize_oauth_error_kind", broken_projection)
    for suffix in ("", "/minimax_oauth"):
        response = test_client.get("/api/connections" + suffix, headers=_headers())
        assert response.status_code == 200
        item = response.json() if suffix else _items_by_id(response.json())["minimax_oauth"]
        assert item["setup_error_kind"] == "storage_unavailable"
        assert item["oauth"]["launchable"] is False
        assert item["oauth"]["connection"] is None
        assert "sensitive-oauth-payload" not in response.text + caplog.text
        assert "SHOULD_NEVER" not in response.text + caplog.text
