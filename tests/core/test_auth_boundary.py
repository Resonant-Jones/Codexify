import time

import pytest
from fastapi import HTTPException

from guardian.core.auth import ACCOUNT_SESSION_PURPOSE, issue_session_token
from guardian.core.dependencies import verify_account_session, verify_api_key
from guardian.core.hosted_room_session import issue_guest_session_token


def test_local_mode_accepts_static_api_key(monkeypatch):
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "local")
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_API_KEY", "local-test-key")

    token = verify_api_key(
        x_api_key="local-test-key",
        authorization=None,
        gc_session=None,
    )

    assert token == "local-test-key"


def test_public_allowlist_exposure_forces_remote_and_rejects_api_key(
    monkeypatch,
):
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "public_allowlist")
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "local")
    monkeypatch.setenv("GUARDIAN_API_KEY", "local-test-key")

    with pytest.raises(HTTPException) as exc_info:
        verify_api_key(
            x_api_key="local-test-key",
            authorization=None,
            gc_session=None,
        )

    assert exc_info.value.status_code == 401
    assert "session/jwt" in str(exc_info.value.detail).lower()


def test_local_safe_exposure_allows_static_api_key(monkeypatch):
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "local")
    monkeypatch.setenv("GUARDIAN_API_KEY", "local-test-key")

    token = verify_api_key(
        x_api_key="local-test-key",
        authorization=None,
        gc_session=None,
    )

    assert token == "local-test-key"


def test_remote_mode_rejects_static_api_key(monkeypatch):
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "remote")
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_SESSION_SECRET", "remote-session-secret")
    monkeypatch.setenv("GUARDIAN_API_KEY", "local-test-key")

    with pytest.raises(HTTPException) as exc_info:
        verify_api_key(
            x_api_key="local-test-key",
            authorization=None,
            gc_session=None,
        )

    assert exc_info.value.status_code == 401
    assert "session/jwt" in str(exc_info.value.detail).lower()


def test_remote_mode_rejects_bearer_api_key(monkeypatch):
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "remote")
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_SESSION_SECRET", "remote-session-secret")
    monkeypatch.setenv("GUARDIAN_API_KEY", "local-test-key")

    with pytest.raises(HTTPException) as exc_info:
        verify_api_key(
            x_api_key=None,
            authorization="Bearer local-test-key",
            gc_session=None,
        )

    assert exc_info.value.status_code == 401
    assert "session/jwt" in str(exc_info.value.detail).lower()


def test_remote_mode_accepts_bearer_session_token(monkeypatch):
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "remote")
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_SESSION_SECRET", "remote-session-secret")
    monkeypatch.delenv("GUARDIAN_JWT_SECRET", raising=False)

    session_token, _expires = issue_session_token(
        subject="boundary-test-user",
        ttl_seconds=60,
        purpose=ACCOUNT_SESSION_PURPOSE,
    )

    token = verify_api_key(
        x_api_key=None,
        authorization=f"Bearer {session_token}",
        gc_session=None,
    )

    assert token == session_token


def test_remote_mode_accepts_session_cookie(monkeypatch):
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "remote")
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_SESSION_SECRET", "remote-session-secret")

    session_token, _expires = issue_session_token(
        subject="boundary-test-cookie",
        ttl_seconds=60,
        purpose=ACCOUNT_SESSION_PURPOSE,
    )

    token = verify_api_key(
        x_api_key=None,
        authorization=None,
        gc_session=session_token,
    )

    assert token == session_token


def test_remote_mode_accepts_jwt_bearer(monkeypatch):
    jwt = pytest.importorskip("jwt")

    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "remote")
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_JWT_SECRET", "remote-jwt-secret")
    monkeypatch.delenv("GUARDIAN_SESSION_SECRET", raising=False)

    jwt_token = jwt.encode(
        {
            "sub": "jwt-user",
            "exp": int(time.time()) + 60,
            "purpose": ACCOUNT_SESSION_PURPOSE,
        },
        "remote-jwt-secret",
        algorithm="HS256",
    )

    token = verify_api_key(
        x_api_key=None,
        authorization=f"Bearer {jwt_token}",
        gc_session=None,
    )

    assert token == jwt_token


@pytest.mark.parametrize("purpose", [None, "operator_session"])
def test_remote_mode_rejects_jwt_without_account_purpose(
    monkeypatch,
    purpose,
):
    jwt = pytest.importorskip("jwt")

    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "remote")
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_JWT_SECRET", "remote-jwt-secret")
    monkeypatch.delenv("GUARDIAN_SESSION_SECRET", raising=False)

    claims = {"sub": "jwt-user", "exp": int(time.time()) + 60}
    if purpose is not None:
        claims["purpose"] = purpose
    jwt_token = jwt.encode(claims, "remote-jwt-secret", algorithm="HS256")

    with pytest.raises(HTTPException) as exc_info:
        verify_api_key(
            x_api_key=None,
            authorization=f"Bearer {jwt_token}",
            gc_session=None,
        )

    assert exc_info.value.status_code == 401


@pytest.mark.parametrize("transport", ["bearer", "cookie"])
def test_remote_mode_rejects_hosted_room_guest_token(monkeypatch, transport):
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "remote")
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_SESSION_SECRET", "remote-session-secret")

    guest_token, _expires = issue_guest_session_token(
        room_id="room-a",
        room_slug="room-a",
        participant_id="participant-a",
        invitation_id="invite-a",
    )
    authorization = f"Bearer {guest_token}" if transport == "bearer" else None
    gc_session = guest_token if transport == "cookie" else None

    with pytest.raises(HTTPException) as exc_info:
        verify_api_key(
            x_api_key=None,
            authorization=authorization,
            gc_session=gc_session,
        )

    assert exc_info.value.status_code == 401

    with pytest.raises(HTTPException) as strict_exc_info:
        verify_account_session(
            authorization=authorization,
            gc_session=gc_session,
        )

    assert strict_exc_info.value.status_code == 401


def test_public_allowlist_exposure_accepts_bearer_when_auth_mode_misset(
    monkeypatch,
):
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "public_allowlist")
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "local")
    monkeypatch.setenv("GUARDIAN_SESSION_SECRET", "remote-session-secret")

    session_token, _expires = issue_session_token(
        subject="boundary-test-exposure-bearer",
        ttl_seconds=60,
        purpose=ACCOUNT_SESSION_PURPOSE,
    )

    token = verify_api_key(
        x_api_key=None,
        authorization=f"Bearer {session_token}",
        gc_session=None,
    )

    assert token == session_token


@pytest.fixture
def local_account(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    import fakeredis
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from guardian.core import dependencies, session_store
    from guardian.routes import projects
    from tests.routes.project_observation import bind_mock_project_reader

    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "local")
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setenv("GUARDIAN_SESSION_SECRET", "synthetic-local-account-session-secret")
    monkeypatch.setenv("GUARDIAN_JWT_SECRET", "synthetic-local-token-secret-for-account-tests")
    monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", "fixture-local")
    monkeypatch.setattr(dependencies.get_core_settings(), "CODEXIFY_MULTI_USER_ENABLED", False)
    monkeypatch.setattr(
        dependencies, "get_settings",
        lambda: SimpleNamespace(GUARDIAN_API_KEY="local-fixture", GUARDIAN_API_KEYS="second-key"),
    )
    store = session_store.SessionStore(fakeredis.FakeRedis())
    monkeypatch.setattr(session_store, "_SESSION_STORE", store)
    database = MagicMock()
    bind_mock_project_reader(database)
    database.list_projects.return_value = [
        {"id": 1, "name": "First", "user_id": "account-a"},
        {"id": 2, "name": "Second", "user_id": "account-b"},
    ]
    monkeypatch.setattr(projects, "chatlog_db", database)
    app = FastAPI()
    app.include_router(projects.api_router)
    assert not app.dependency_overrides
    with TestClient(app) as client:
        yield dependencies, store, database, client


@pytest.mark.parametrize("transport", ["bearer", "cookie"])
@pytest.mark.parametrize(
    "case",
    ["valid", "jwt", "unrelated", "operator", "expired", "mismatch", "revoked",
     "unregistered", "invalid", "damaged", "wrong-jwt", "jwt-mismatch", "jwt-unstored"],
)
def test_local_account_purpose_and_stored_subject(local_account, transport, case):
    import jwt

    dependencies, store, database, client = local_account
    purpose = {"unrelated": "unrelated_fixture", "operator": "operator_session"}.get(
        case, ACCOUNT_SESSION_PURPOSE
    )
    if "jwt" in case:
        token = jwt.encode(
            {"sub": "account-a", "exp": int(time.time()) + 300,
             "purpose": "unrelated_fixture" if case == "wrong-jwt" else purpose},
            "synthetic-local-token-secret-for-account-tests", algorithm="HS256",
        )
    elif case == "invalid":
        token = "unverified-local-fixture"
    else:
        token, _ = issue_session_token(
            subject="account-a", purpose=purpose, ttl_seconds=-60 if case == "expired" else 300,
            signing_key=b"other-synthetic-fixture" if case == "damaged" else None,
        )
    if case not in {"unregistered", "jwt-unstored"}:
        store.store(token, "account-b" if "mismatch" in case else "account-a", 300)
    if case == "revoked":
        store.revoke(token)

    bearer = "Bearer " + token if transport == "bearer" else None
    cookie = token if transport == "cookie" else None
    headers = {"Authorization": bearer} if bearer else {"Cookie": "gc_session=" + cookie}
    response = client.get("/api/projects", headers={**headers, "X-User-Id": "account-b"})
    if case in {"valid", "jwt"}:
        assert response.status_code == 200
        assert [row["id"] for row in response.json()] == [1]
        for gate in (verify_account_session, verify_api_key):
            assert gate(None, None, bearer, cookie) == token
        assert dependencies.get_request_user_id(None, None, bearer, cookie) == "account-a"
        assert dependencies.get_request_user_scope(None, None, bearer, cookie).account_id == "account-a"
        return

    assert response.status_code == 401
    assert "account-a" not in response.text and "account-b" not in response.text
    database.list_projects.assert_not_called()
    for gate in (
        verify_account_session, verify_api_key,
        dependencies.get_request_user_id, dependencies.get_request_user_scope,
    ):
        with pytest.raises(HTTPException) as rejected:
            gate(None, None, bearer, cookie)
        assert rejected.value.status_code == 401
    denied = client.patch(
        "/api/projects/1", headers={**headers, "X-API-Key": "local-fixture"},
        json={"name": "Unsafe"},
    )
    assert denied.status_code == 401
    database.list_projects.assert_not_called()
    database.update_project.assert_not_called()


@pytest.mark.parametrize("new_identity", [None, "account-b"])
def test_local_account_scope_rechecks_identity_before_read(local_account, monkeypatch, new_identity):
    dependencies, store, database, client = local_account
    token, _ = issue_session_token(subject="account-a", purpose=ACCOUNT_SESSION_PURPOSE)
    store.store(token, "account-a", 300)
    original = store.verify
    checked = []

    def change_after_first_check(presented):
        actual = original(presented)
        if not checked:
            checked.append(True)
            if new_identity is None:
                store.revoke(token)
            else:
                store.store(token, new_identity, 300)
        return actual

    monkeypatch.setattr(type(store), "verify", lambda _, presented: change_after_first_check(presented))
    result = client.get("/api/projects", headers={"Authorization": "Bearer " + token})
    assert checked and result.status_code == 401
    database.list_projects.assert_not_called()


@pytest.mark.parametrize("service_key", ["local-fixture", "second-key"])
def test_local_account_service_keys_keep_their_lane(local_account, service_key):
    dependencies, store, _, client = local_account
    store.store(service_key, "account-b", 300)
    for key, auth in ((service_key, None), (None, "Bearer " + service_key)):
        for gate in (verify_account_session, verify_api_key):
            assert gate(None, key, auth, None) == service_key
        scope = dependencies.get_request_user_scope(None, None, auth, None)
        assert scope.user_id == "fixture-local" and not scope.multi_user_enabled
        assert dependencies.get_request_user_id(None, None, auth, None) == "fixture-local"
        headers = {"Authorization": auth} if auth else {"X-API-Key": key}
        assert client.get("/api/projects", headers=headers).status_code == 200
    assert client.get("/api/projects", headers={"Cookie": "gc_session=" + service_key}).status_code == 401


def test_local_account_service_key_cannot_select_a_second_principal(local_account, monkeypatch):
    dependencies, store, database, client = local_account
    monkeypatch.setattr(dependencies.get_core_settings(), "CODEXIFY_MULTI_USER_ENABLED", True)
    token, _ = issue_session_token(subject="account-a", purpose=ACCOUNT_SESSION_PURPOSE)
    store.store(token, "account-a", 300)
    bearer = "Bearer local-fixture"
    result = client.get(
        "/api/projects", headers={"Authorization": bearer, "Cookie": "gc_session=" + token},
    )
    assert result.status_code == 401
    database.list_projects.assert_not_called()
    for identity in (dependencies.get_request_user_id, dependencies.get_request_user_scope):
        with pytest.raises(HTTPException) as rejected:
            identity(None, None, bearer, token)
        assert rejected.value.status_code == 401
    assert client.get("/api/projects", headers={"Authorization": "Bearer " + token}).status_code == 200


def test_local_account_invalid_credential_denied_before_store(local_account, monkeypatch):
    dependencies, store, database, _ = local_account

    def unexpected_lookup(*_args):
        pytest.fail("credential must be admitted before storage is consulted")

    monkeypatch.setattr(type(store), "verify", unexpected_lookup)
    operator, _ = issue_session_token(subject="account-a", purpose="operator_session")
    invalid, _ = issue_session_token(
        subject="account-a", purpose=ACCOUNT_SESSION_PURPOSE, signing_key=b"unrelated-fixture",
    )
    for value in (operator, invalid, "malformed", "non-ascii-\N{LATIN SMALL LETTER E WITH ACUTE}"):
        for gate in (
            verify_account_session, verify_api_key,
            dependencies.get_request_user_id, dependencies.get_request_user_scope,
        ):
            with pytest.raises(HTTPException) as rejected:
                gate(None, None, "Bearer " + value, None)
            assert rejected.value.status_code == 401
    database.list_projects.assert_not_called()


@pytest.mark.parametrize("purpose", [ACCOUNT_SESSION_PURPOSE, "operator_session"])
@pytest.mark.parametrize("lane", ["scope", "user-id", "project"])
def test_local_account_service_key_never_reparses_ignored_material(
    local_account, monkeypatch, purpose, lane
):
    dependencies, store, database, client = local_account
    monkeypatch.setattr(dependencies.get_core_settings(), "CODEXIFY_MULTI_USER_ENABLED", True)
    mapped = []

    def existing_mapping(subject):
        mapped.append(subject)
        return "account-a"

    monkeypatch.setattr(dependencies, "_resolve_account_id_for_subject", existing_mapping)
    token, _ = issue_session_token(subject="account-a", purpose=purpose, ttl_seconds=300)
    assert store.verify(token) is None
    # The shared extractor selects no bearer here. A separate normalization
    # pass must never turn that ignored material into an account.
    auth = " Bearer " + token
    assert dependencies.extract_session_token(auth, None) is None
    key = "local-fixture"
    assert verify_account_session(None, key, auth, None) == key
    if lane == "project":
        response = client.get("/api/projects", headers={"Authorization": auth, "X-API-Key": key})
        assert response.status_code == 401
        assert "First" not in response.text and "Second" not in response.text
    else:
        identity = (
            dependencies.get_request_user_scope if lane == "scope"
            else dependencies.get_request_user_id
        )
        with pytest.raises(HTTPException) as rejected:
            identity(None, None, auth, None)
        assert rejected.value.status_code == 401
    assert not mapped
    database.list_projects.assert_not_called()
