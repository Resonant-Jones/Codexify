"""Exercise the approved Air account composition against local synthetic stores."""

import json
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import fakeredis
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from guardian.core import (
    preview_login_limit,
    scout_account_transport,
    scout_air,
    session_store,
)
from guardian.core.auth import (
    ACCOUNT_SESSION_PURPOSE,
    OPERATOR_SESSION_PURPOSE,
    issue_session_token,
    resolve_account_session_subject,
)
from guardian.core.db import _PostgresGuardianDB
from guardian.core.passwords import hash_password
from guardian.core.public_exposure import PublicExposureMiddleware
from guardian.core.scout_account_transport import (
    AUDIENCE,
    HOST,
    ScoutAccountTransportMiddleware,
)
from guardian.core.scout_handoff import TTL, ScoutHandoffStore, challenge_for
from guardian.db.models import AccountActivationCapability, Project, User, UserProfile
from guardian.routes import auth, chat, projects, scout_auth
from tests.routes.project_observation import project_reader

ISSUER = "https://air-access.example.test"
AIR_AUDIENCE = "a" * 64
CLIENT_ID = "030be601-9eea-4a99-9c2f-fbb6fc4f9931"
PASSWORD = "synthetic-browser-password"
FIRST_ACCOUNT = "fixture-first@example.test"
SECOND_ACCOUNT = "fixture-second@example.test"
UNINVITED_ACCOUNT = "fixture-uninvited@example.test"
AIR_ELIGIBILITY = "CODEXIFY_SCOUT_AIR_ACCOUNT_ELIGIBILITY"


@pytest.fixture
def air_environment(monkeypatch):
    monkeypatch.delenv(AIR_ELIGIBILITY, raising=False)
    settings = {
        "CODEXIFY_SCOUT_AIR_ACCOUNTS_ENABLED": "1",
        "CODEXIFY_SCOUT_AIR_ACCESS_ISSUER": ISSUER,
        "CODEXIFY_SCOUT_AIR_ACCESS_AUDIENCE": AIR_AUDIENCE,
        "CODEXIFY_SCOUT_AIR_ACCESS_CLIENT_ID": CLIENT_ID,
        "CODEXIFY_SCOUT_AIR_AUTHORIZATION_SHAPE": "edge-consumed",
        "CODEXIFY_SCOUT_AIR_SESSION_SECRET": "b" * 64,
        "GUARDIAN_SESSION_SECRET": "synthetic-browser-session-key",
        "CODEXIFY_SUPPORTED_PROFILE": "v1-air-cloud-web",
        "GUARDIAN_EXPOSURE_MODE": "private_preview",
        "GUARDIAN_AUTH_MODE": "remote",
        "CODEXIFY_MULTI_USER_ENABLED": "true",
        "CODEXIFY_PREVIEW_ADMIN_EMAILS": "",
        "CODEXIFY_PREVIEW_APPROVED_EMAILS": ",".join(
            (FIRST_ACCOUNT, SECOND_ACCOUNT, UNINVITED_ACCOUNT)
        ),
    }
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    return settings


class FixtureChats:
    owners = {1: FIRST_ACCOUNT, 2: SECOND_ACCOUNT, 3: UNINVITED_ACCOUNT}

    def list_chat_threads(self, *, user_id, **_):
        return [
            {"id": number, "user_id": owner, "title": "Synthetic thread"}
            for number, owner in self.owners.items()
            if owner == user_id
        ]

    def get_chat_thread(self, thread_id):
        owner = self.owners.get(thread_id)
        return {"id": thread_id, "user_id": owner} if owner else None

    def list_messages(self, **_):
        return [
            {
                "id": 1,
                "role": "user",
                "content": "Synthetic text",
                "metadata": {"fixture": True},
            }
        ]

    def count_messages(self, _):
        return 1


@pytest.fixture
def flow(air_environment, monkeypatch):
    redis = fakeredis.FakeRedis()
    monkeypatch.setattr(preview_login_limit, "get_redis_client", lambda: redis)
    monkeypatch.setattr(session_store, "get_redis_client", lambda: redis)
    monkeypatch.setattr(
        session_store, "_SESSION_STORE", session_store.SessionStore(redis)
    )

    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    for model in (User, AccountActivationCapability, UserProfile):
        model.__table__.create(engine)

    # Bind the canonical ORM adapter to disposable storage for accounts and Projects.
    database = _PostgresGuardianDB.__new__(_PostgresGuardianDB)
    database.SessionLocal = sessionmaker(bind=engine)
    with database.get_session() as db:
        now = datetime.now(timezone.utc)
        password_hash = hash_password(PASSWORD)
        for account in (FIRST_ACCOUNT, SECOND_ACCOUNT, UNINVITED_ACCOUNT):
            db.add(
                User(
                    id=account,
                    username=account,
                    email=account,
                    password_hash=password_hash,
                )
            )
            db.add(UserProfile(user_id=account, display_name=account))
            if account != UNINVITED_ACCOUNT:
                db.add(
                    AccountActivationCapability(
                        activation_id=str(uuid4()),
                        token_digest=uuid4().hex,
                        recipient_email=account,
                        intended_role="guest",
                        created_by_user_id=account,
                        created_at=now - timedelta(minutes=5),
                        expires_at=now + timedelta(minutes=5),
                        consumed_at=now,
                        resulting_user_id=account,
                    )
                )
        db.commit()
    monkeypatch.setattr(auth, "_auth_db", lambda: database)
    monkeypatch.setattr(scout_air, "load_guardian_db_from_env", lambda: database)
    monkeypatch.setattr(scout_auth, "load_guardian_db_from_env", lambda: database)
    monkeypatch.setattr(chat, "chatlog_db", FixtureChats())

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    keys = SimpleNamespace(
        get_signing_key_from_jwt=lambda _: SimpleNamespace(key=private_key.public_key())
    )
    monkeypatch.setattr(scout_air, "access_keys", lambda _: keys)

    def assertion(audience=AIR_AUDIENCE, issuer=ISSUER, ttl=600):
        now = int(time.time())
        return jwt.encode(
            {"iss": issuer, "aud": [audience], "iat": now, "exp": now + ttl},
            private_key,
            algorithm="RS256",
        )

    app = FastAPI()
    app.add_middleware(ScoutAccountTransportMiddleware)
    app.include_router(auth.api_router)
    app.include_router(scout_auth.router)
    app.include_router(chat.api_chat_router)
    app.include_router(projects.router)
    app.include_router(projects.api_router)
    client = TestClient(app, base_url=scout_air.AIR_ORIGIN)
    client.headers.pop("X-API-Key", None)
    with client:
        yield client, assertion
    engine.dispose()


@pytest.fixture(params=["invitation-only", "approved-existing-account"])
def policy_flow(flow, monkeypatch, request):
    monkeypatch.setenv(AIR_ELIGIBILITY, request.param)
    return flow


@pytest.fixture
def project_flow(flow, monkeypatch):
    monkeypatch.setenv(AIR_ELIGIBILITY, "approved-existing-account")
    database = scout_air.load_guardian_db_from_env()
    with database.get_session() as db:
        Project.__table__.create(db.get_bind())
        db.add_all(
            [
                Project(id=31, user_id=UNINVITED_ACCOUNT, name="Field notes"),
                Project(id=32, user_id=UNINVITED_ACCOUNT, name="Studio"),
                Project(id=45, user_id=SECOND_ACCOUNT, name="Other workspace"),
                Project(
                    id=46,
                    user_id=SECOND_ACCOUNT,
                    name="Conflicting legacy owner",
                    description=json.dumps(
                        {
                            "__codexify_project_owner__": True,
                            "owner_user_id": UNINVITED_ACCOUNT,
                        }
                    ),
                ),
            ]
        )
        db.commit()

    monkeypatch.setattr(database, "list_projects", project_reader(database.list_projects))
    monkeypatch.setattr(projects, "chatlog_db", database)
    return flow


def login(client, account):
    response = client.post(
        "/api/auth/login", json={"username": account, "password": PASSWORD}
    )
    assert response.status_code == 200
    return response.json()["token"]


def confirmation(client, signed_access, browser):
    return client.post(
        "/api/auth/scout/handoff",
        headers={
            "Cf-Access-Jwt-Assertion": signed_access,
            "Origin": scout_air.AIR_ORIGIN,
            "Authorization": "Bearer " + browser,
        },
        json={"state": "s" * 43, "challenge": challenge_for("v" * 43)},
    )


def handoff_code(response):
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    callback = urlsplit(response.json()["callback"])
    assert callback.scheme == "ai.resonantconstructs.codexify.scout"
    assert callback.netloc == "access-callback"
    values = parse_qs(callback.query)
    assert set(values) == {"code", "state"}
    assert values["state"] == ["s" * 43]
    return values["code"][0]


def exchange(client, signed_access, code, authorization=None, *, verifier="v" * 43):
    headers = {"Cf-Access-Jwt-Assertion": signed_access}
    if authorization:
        headers["Authorization"] = authorization
    return client.post(
        "/api/auth/scout/exchange",
        headers=headers,
        json={"code": code, "verifier": verifier},
    )


def native_session(client, signed_access, browser):
    code = handoff_code(confirmation(client, signed_access, browser))
    result = exchange(client, signed_access, code)
    assert result.status_code == 200
    assert result.headers["X-Scout-Native-Session-Issued"] == "true"
    return result.json()


def credentials(signed_access, native):
    return {
        "Cf-Access-Jwt-Assertion": signed_access,
        "X-Guardian-Account-Session": native,
    }


def test_air_project_list_uses_the_canonical_owner(project_flow):
    client, assertion = project_flow
    access = assertion()
    for account, expected_ids in (
        (UNINVITED_ACCOUNT, {31, 32}),
        (SECOND_ACCOUNT, {45}),
    ):
        browser = login(client, account)
        native = native_session(client, access, browser)
        assert native["user_id"] == account
        selected = credentials(access, native["token"])
        other = SECOND_ACCOUNT if account == UNINVITED_ACCOUNT else UNINVITED_ACCOUNT
        for headers, params in (
            (selected, {}),
            (selected, {"user_id": other}),
            ({"Authorization": "Bearer " + browser}, {}),
        ):
            result = client.get("/api/projects", headers=headers, params=params)
            assert result.status_code == 200
            assert {(p["id"], p["user_id"]) for p in result.json()} == {
                (project_id, account) for project_id in expected_ids
            }


def test_air_project_read_requires_admission_and_current_account_authority(
    project_flow, monkeypatch
):
    client, assertion = project_flow
    access = assertion()
    browser = login(client, UNINVITED_ACCOUNT)
    native = native_session(client, access, browser)["token"]
    client.cookies.clear()
    selected = credentials(access, native)
    config = scout_air.configuration(AUDIENCE)
    assert config is not None

    def read(headers):
        return client.get("/api/projects", headers=headers)

    assert read({"Cf-Access-Jwt-Assertion": access}).status_code == 401
    for ttl, purpose, stored in (
        (-1, ACCOUNT_SESSION_PURPOSE, True),
        (300, OPERATOR_SESSION_PURPOSE, True),
        (300, ACCOUNT_SESSION_PURPOSE, False),
    ):
        token, _ = issue_session_token(
            subject=UNINVITED_ACCOUNT,
            ttl_seconds=ttl,
            purpose=purpose,
            signing_key=config.signing_key,
        )
        if stored:
            scout_air.AirSessionStore().store(token, UNINVITED_ACCOUNT, 300)
        rejected = read(credentials(access, token))
        assert rejected.status_code == 401
        assert rejected.headers["X-Guardian-Auth-Failure"] == "ACCOUNT_SESSION_INVALID"
    for token in ("invalid-account", browser):
        assert read(credentials(access, token)).status_code == 401
    for ingress in (
        {},
        {"Cf-Access-Jwt-Assertion": "invalid"},
        {"Cf-Access-Jwt-Assertion": assertion(AUDIENCE)},
    ):
        denied = read({"X-Guardian-Account-Session": native, **ingress})
        assert denied.status_code == 401
        assert "X-Guardian-Auth-Failure" not in denied.headers
    for conflict in (
        {"X-API-Key": "fixture"},
        {"X-Guardian-Key": "fixture"},
        {"X-User-Id": SECOND_ACCOUNT},
        {"Authorization": "Bearer " + browser},
        {"Cookie": "codexify_hosted_room_session=fixture"},
        {"Host": "localhost", "X-Forwarded-Host": scout_air.AIR_HOST},
    ):
        assert read({**selected, **conflict}).status_code == 400

    monkeypatch.setenv("CODEXIFY_PREVIEW_APPROVED_EMAILS", SECOND_ACCOUNT)
    assert read(selected).status_code == 401
    assert scout_air.AirSessionStore().verify(native) == UNINVITED_ACCOUNT
    monkeypatch.setenv("CODEXIFY_PREVIEW_APPROVED_EMAILS", UNINVITED_ACCOUNT)
    assert read(selected).status_code == 200
    assert client.post("/api/auth/logout", headers=selected).status_code == 200
    revoked = read(selected)
    assert revoked.status_code == 401
    assert revoked.headers["X-Guardian-Auth-Failure"] == "ACCOUNT_SESSION_INVALID"


def test_air_project_admission_is_limited_to_the_collection_read(project_flow):
    client, assertion = project_flow
    access = assertion()
    native = native_session(client, access, login(client, UNINVITED_ACCOUNT))
    headers = credentials(access, native["token"])
    for method, path in (
        ("POST", "/api/projects"),
        ("PATCH", "/api/projects/31"),
        ("DELETE", "/api/projects/31"),
        ("GET", "/api/auth/scout/profile"),
        ("GET", "/api/projects/31"),
        ("GET", "/api/projects/"),
        ("GET", "/projects"),
    ):
        assert (
            client.request(
                method, path, headers=headers, follow_redirects=False
            ).status_code
            == 400
        )


def test_air_opt_in_admits_the_same_approved_account_without_activation(
    flow, monkeypatch
):
    client, assertion = flow
    signed_access = assertion()
    browser = login(client, UNINVITED_ACCOUNT)
    database = scout_air.load_guardian_db_from_env()
    with database.get_session() as db:
        original_role = db.get(User, UNINVITED_ACCOUNT).role
    assert confirmation(client, signed_access, browser).status_code == 401
    monkeypatch.setenv(AIR_ELIGIBILITY, "invitation-only")
    assert confirmation(client, signed_access, browser).status_code == 401

    monkeypatch.setenv(AIR_ELIGIBILITY, "approved-existing-account")
    native = native_session(client, signed_access, browser)
    assert native["user_id"] == UNINVITED_ACCOUNT and native["token"] != browser
    headers = credentials(signed_access, native["token"])
    threads = client.get("/api/chat/threads", headers=headers)
    assert threads.status_code == 200
    assert [thread["id"] for thread in threads.json()["threads"]] == [3]
    assert threads.json()["threads"][0]["user_id"] == UNINVITED_ACCOUNT
    owned = client.get("/api/chat/3/messages", headers=headers)
    assert owned.status_code == 200
    assert owned.json()["messages"][0]["content"] == "Synthetic text"
    assert client.get("/api/chat/1/messages", headers=headers).status_code in (403, 404)
    with database.get_session() as db:
        assert db.get(User, UNINVITED_ACCOUNT).role == original_role
        assert (
            db.scalar(
                select(AccountActivationCapability.activation_id).where(
                    AccountActivationCapability.resulting_user_id == UNINVITED_ACCOUNT
                )
            )
            is None
        )

    monkeypatch.delenv(AIR_ELIGIBILITY)
    assert client.get("/api/chat/threads", headers=headers).status_code == 401


def test_air_existing_account_policy_rechecks_both_approval_sources(flow, monkeypatch):
    client, assertion = flow
    signed_access = assertion()
    monkeypatch.setenv(AIR_ELIGIBILITY, "approved-existing-account")
    monkeypatch.setenv("CODEXIFY_PREVIEW_ADMIN_EMAILS", UNINVITED_ACCOUNT)
    browser = login(client, UNINVITED_ACCOUNT)

    # After ordinary approval is removed, explicit admin-list approval suffices.
    monkeypatch.setenv("CODEXIFY_PREVIEW_APPROVED_EMAILS", SECOND_ACCOUNT)
    native = native_session(client, signed_access, browser)["token"]
    headers = credentials(signed_access, native)
    code = handoff_code(confirmation(client, signed_access, browser))
    assert client.get("/api/chat/threads", headers=headers).status_code == 200

    monkeypatch.setenv("CODEXIFY_PREVIEW_ADMIN_EMAILS", "")
    database = scout_air.load_guardian_db_from_env()
    with database.get_session() as db:
        assert db.get(User, UNINVITED_ACCOUNT).role == "admin"
    assert confirmation(client, signed_access, browser).status_code == 401
    denied = exchange(client, signed_access, code)
    assert denied.status_code == 401 and "token" not in denied.json()
    assert client.get("/api/chat/threads", headers=headers).status_code == 401
    assert scout_air.AirSessionStore().verify(native) == UNINVITED_ACCOUNT

    # Eligibility denial does not delete the stored session. Logout does.
    monkeypatch.setenv("CODEXIFY_PREVIEW_ADMIN_EMAILS", UNINVITED_ACCOUNT)
    assert exchange(client, signed_access, code).status_code == 401
    assert client.get("/api/chat/threads", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert scout_air.AirSessionStore().verify(native) is None
    assert client.get("/api/chat/threads", headers=headers).status_code == 401
    assert (
        resolve_account_session_subject(browser, require_stored_session=True)
        == UNINVITED_ACCOUNT
    )
    browser_headers = {"Authorization": "Bearer " + browser}
    assert client.get("/api/chat/threads", headers=browser_headers).status_code == 200


def test_air_existing_account_policy_requires_the_exact_canonical_user(
    flow, monkeypatch
):
    client, assertion = flow
    subject = "fixture-missing@example.test"
    monkeypatch.setenv(AIR_ELIGIBILITY, "approved-existing-account")
    monkeypatch.setenv("CODEXIFY_PREVIEW_APPROVED_EMAILS", subject)
    browser, _ = issue_session_token(
        subject=subject, ttl_seconds=300, purpose=ACCOUNT_SESSION_PURPOSE
    )
    session_store.get_session_store().store(browser, subject, 300)
    assert (
        resolve_account_session_subject(browser, require_stored_session=True) == subject
    )
    assert confirmation(client, assertion(), browser).status_code == 401


def test_invalid_eligibility_policy_disables_air_without_fallback(flow, monkeypatch):
    client, assertion = flow
    signed_access = assertion()
    browser = login(client, FIRST_ACCOUNT)
    native = native_session(client, signed_access, browser)["token"]
    code = handoff_code(confirmation(client, signed_access, browser))
    monkeypatch.setenv(AIR_ELIGIBILITY, "approved-existing-account,invitation-only")
    assert (
        client.get(
            "/api/auth/scout/air-configuration",
            headers={"Cf-Access-Jwt-Assertion": signed_access},
        ).status_code
        == 404
    )
    assert confirmation(client, signed_access, browser).status_code == 400
    assert exchange(client, signed_access, code).status_code == 400
    assert (
        client.get(
            "/api/chat/threads", headers=credentials(signed_access, native)
        ).status_code
        == 400
    )


def test_air_browser_return_reads_and_revocation_are_account_scoped(flow):
    client, assertion = flow
    signed_access = assertion()
    path = "/api/auth/scout/air-configuration?native=1"
    discovery = client.get(path, headers={"Cf-Access-Jwt-Assertion": signed_access})
    assert discovery.json() == {
        "resource": scout_air.AIR_ORIGIN,
        "issuer": ISSUER,
        "audience": AIR_AUDIENCE,
        "client_id": CLIENT_ID,
    }

    first_browser = login(client, FIRST_ACCOUNT)
    first = native_session(client, signed_access, first_browser)
    second = native_session(client, signed_access, login(client, SECOND_ACCOUNT))
    assert first["user_id"] == FIRST_ACCOUNT and first["token"] != first_browser
    assert second["user_id"] == SECOND_ACCOUNT

    first_headers = credentials(signed_access, first["token"])
    second_headers = credentials(signed_access, second["token"])
    for headers, number in ((first_headers, 1), (second_headers, 2)):
        threads = client.get("/api/chat/threads", headers=headers)
        assert threads.headers["Cache-Control"] == "no-store"
        assert [item["id"] for item in threads.json()["threads"]] == [number]
        assert (
            client.get(f"/api/chat/{number}/messages", headers=headers).json()[
                "messages"
            ][0]["content"]
            == "Synthetic text"
        )
    assert client.get("/api/chat/2/messages", headers=first_headers).status_code in (
        403,
        404,
    )
    assert (
        client.get(
            "/api/chat/threads",
            params={"user_id": SECOND_ACCOUNT},
            headers=first_headers,
        ).status_code
        == 403
    )
    assert (
        client.post("/api/chat/threads", headers=first_headers, json={}).status_code
        == 400
    )
    assert client.post("/api/auth/logout", headers=first_headers).status_code == 200
    denied = client.get("/api/chat/threads", headers=first_headers)
    assert denied.status_code == 401
    assert denied.headers["X-Guardian-Auth-Failure"] == "ACCOUNT_SESSION_INVALID"
    assert client.get("/api/chat/threads", headers=second_headers).status_code == 200
    assert (
        resolve_account_session_subject(first_browser, require_stored_session=True)
        == FIRST_ACCOUNT
    )


def test_air_revocation_requires_the_canonical_route_and_exposure_policy(flow):
    client, assertion = flow
    signed_access = assertion()
    native = native_session(client, signed_access, login(client, FIRST_ACCOUNT))
    headers = credentials(signed_access, native["token"])
    denied_app = FastAPI()
    denied_app.include_router(auth.api_router)
    denied_app.add_middleware(
        PublicExposureMiddleware, exposure_mode="public_allowlist"
    )
    denied_app.add_middleware(ScoutAccountTransportMiddleware)
    denied = TestClient(denied_app, base_url=scout_air.AIR_ORIGIN)
    denied.headers.pop("X-API-Key", None)
    assert denied.post("/api/auth/logout", headers=headers).status_code == 403
    assert client.get("/api/chat/threads", headers=headers).status_code == 200


def test_air_requires_matching_admission_and_an_invited_browser(flow, monkeypatch):
    client, assertion = flow
    browser = login(client, FIRST_ACCOUNT)
    no_invite = login(client, UNINVITED_ACCOUNT)
    assert confirmation(client, assertion(), no_invite).status_code == 401
    assert (
        confirmation(client, assertion(audience=AUDIENCE), browser).status_code == 401
    )
    assert (
        confirmation(
            client, assertion(issuer="https://other.example.test"), browser
        ).status_code
        == 401
    )
    assert confirmation(client, assertion(ttl=-1), browser).status_code == 401
    code = handoff_code(confirmation(client, assertion(), browser))
    session_store.get_session_store().revoke(browser)
    assert exchange(client, assertion(), code).status_code == 401
    monkeypatch.setenv("CODEXIFY_SCOUT_AIR_ACCOUNTS_ENABLED", "0")
    assert (
        client.get(
            "/api/auth/scout/air-configuration",
            headers={"Cf-Access-Jwt-Assertion": assertion()},
        ).status_code
        == 404
    )
    assert confirmation(client, assertion(), browser).status_code == 400


def test_air_forwarded_policy_and_one_time_redemption(flow, monkeypatch):
    client, assertion = flow
    monkeypatch.setenv("CODEXIFY_SCOUT_AIR_AUTHORIZATION_SHAPE", "opaque-forwarded")
    signed_access = assertion()
    browser = login(client, FIRST_ACCOUNT)
    code = handoff_code(confirmation(client, signed_access, browser))
    assert exchange(client, signed_access, code).status_code == 400
    result = exchange(client, signed_access, code, "Bearer oauth:synthetic-air-ingress")
    assert result.status_code == 200
    assert (
        exchange(
            client, signed_access, code, "Bearer oauth:synthetic-air-ingress"
        ).status_code
        == 401
    )
    native_token = result.json()["token"]
    headers = credentials(signed_access, native_token)
    headers["Authorization"] = "Bearer oauth:synthetic-air-ingress"
    assert client.get("/api/chat/threads", headers=headers).status_code == 200
    assert (
        client.get("/api/chat/threads", headers={**headers, "Host": HOST}).status_code
        == 400
    )
    assert (
        client.get(
            "/api/chat/threads", headers={"Authorization": "Bearer " + native_token}
        ).status_code
        == 401
    )


def test_air_admission_is_required_at_each_seam(policy_flow):
    client, assertion = policy_flow
    signed_access = assertion()
    browser = login(client, FIRST_ACCOUNT)
    native = native_session(client, signed_access, browser)["token"]
    code = handoff_code(confirmation(client, signed_access, browser))
    assertion_header = "Cf-Access-Jwt-Assertion"
    for access in (
        [],
        [(assertion_header, "invalid")],
        [(assertion_header, assertion(audience=AUDIENCE))],
        [(assertion_header, signed_access), (assertion_header, signed_access)],
    ):
        assert (
            client.get(
                "/api/auth/scout/air-configuration?native=1", headers=access
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/auth/scout/handoff",
                headers=access
                + [
                    ("Origin", scout_air.AIR_ORIGIN),
                    ("Authorization", "Bearer " + browser),
                ],
                json={"state": "s" * 43, "challenge": challenge_for("v" * 43)},
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/auth/scout/exchange",
                headers=access,
                json={"code": code, "verifier": "v" * 43},
            ).status_code
            == 401
        )
        assert (
            client.get(
                "/api/chat/threads",
                headers=access + [("X-Guardian-Account-Session", native)],
            ).status_code
            == 401
        )
    assert exchange(client, signed_access, code).status_code == 200


@pytest.mark.parametrize(
    ("host", "discovery_status", "read_status"),
    [("wrong.example.test", 404, 400), ("air.codexify.space:444", 401, 401)],
)
def test_untrusted_forwarded_host_does_not_select_air(
    policy_flow, host, discovery_status, read_status
):
    client, assertion = policy_flow
    signed_access = assertion()
    native = native_session(client, signed_access, login(client, FIRST_ACCOUNT))[
        "token"
    ]
    headers = {
        "Host": host,
        "Forwarded": "host=air.codexify.space;proto=https",
        "X-Forwarded-Host": "air.codexify.space",
        "X-Forwarded-Proto": "https",
        "Cf-Access-Jwt-Assertion": signed_access,
    }
    discovery = client.get("/api/auth/scout/air-configuration", headers=headers)
    assert discovery.status_code == discovery_status
    assert (
        client.get(
            "/api/chat/threads",
            headers={**headers, "X-Guardian-Account-Session": native},
        ).status_code
        == read_status
    )


def test_air_rejects_mixed_and_wrong_purpose_credentials(policy_flow):
    client, assertion = policy_flow
    signed_access = assertion()
    browser = login(client, FIRST_ACCOUNT)
    native = native_session(client, signed_access, browser)["token"]
    headers = credentials(signed_access, native)
    for extra in (
        {"Authorization": "Bearer " + browser},
        {"Cookie": "gc_session=" + browser},
        {"Cookie": "codexify_hosted_room_session=synthetic-guest"},
        {"X-API-Key": "synthetic-operator-key"},
        {"X-User-Id": SECOND_ACCOUNT},
    ):
        assert (
            client.get("/api/chat/threads", headers={**headers, **extra}).status_code
            == 400
        )
    config = scout_air.configuration(AUDIENCE)
    assert config is not None
    operator, _ = issue_session_token(
        subject=FIRST_ACCOUNT,
        ttl_seconds=300,
        purpose=OPERATOR_SESSION_PURPOSE,
        signing_key=config.signing_key,
    )
    scout_air.AirSessionStore().store(operator, FIRST_ACCOUNT, 300)
    assert (
        client.get(
            "/api/chat/threads", headers=credentials(signed_access, operator)
        ).status_code
        == 401
    )


def test_air_handoff_expires_and_cannot_be_replayed(policy_flow):
    client, assertion = policy_flow
    signed_access = assertion()
    browser = login(client, FIRST_ACCOUNT)
    expired = handoff_code(confirmation(client, signed_access, browser))
    store = ScoutHandoffStore(origin=scout_air.AIR_ORIGIN)
    key = store._key(expired)
    assert 0 < store._client().ttl(key) <= TTL
    assert store._client().expireat(key, int(time.time()) - 1)
    assert exchange(client, signed_access, expired).status_code == 401

    valid = handoff_code(confirmation(client, signed_access, browser))
    assert exchange(client, signed_access, valid, verifier="w" * 43).status_code == 401
    assert exchange(client, signed_access, valid).status_code == 200
    assert exchange(client, signed_access, valid).status_code == 401


def test_air_rechecks_approval_at_exchange_and_read(flow, monkeypatch):
    client, assertion = flow
    signed_access = assertion()
    browser = login(client, FIRST_ACCOUNT)
    native = native_session(client, signed_access, browser)["token"]
    code = handoff_code(confirmation(client, signed_access, browser))
    monkeypatch.setenv("CODEXIFY_PREVIEW_APPROVED_EMAILS", SECOND_ACCOUNT)
    assert confirmation(client, signed_access, browser).status_code == 401
    assert exchange(client, signed_access, code).status_code == 401
    assert (
        client.get(
            "/api/chat/threads", headers=credentials(signed_access, native)
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/chat/threads", headers={"Authorization": "Bearer " + browser}
        ).status_code
        == 401
    )


def test_portal_and_preview_stay_separate_from_native_air(policy_flow, monkeypatch):
    client, assertion = policy_flow
    air_access = assertion()
    preview_access = assertion(audience=AUDIENCE)
    config = scout_air.configuration(AUDIENCE)
    assert config is not None

    def verify_preview(raw):
        scout_air.verify_assertion(raw, replace(config, audience=AUDIENCE))

    monkeypatch.setattr(scout_auth, "verify_access_assertion", verify_preview)
    monkeypatch.setattr(
        scout_account_transport, "verify_access_assertion", verify_preview
    )
    browser = login(client, FIRST_ACCOUNT)
    browser_headers = {"Authorization": "Bearer " + browser}
    native = native_session(client, air_access, browser)["token"]

    # Ordinary web login and reads still use their original browser credential.
    for host in (scout_air.AIR_HOST, HOST):
        result = client.get(
            "/api/chat/threads", headers={**browser_headers, "Host": host}
        )
        assert result.status_code == 200
        assert [thread["id"] for thread in result.json()["threads"]] == [1]
    assert (
        client.get(
            "/api/chat/threads", headers=credentials(air_access, browser)
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/chat/threads",
            headers={**credentials(preview_access, native), "Host": HOST},
        ).status_code
        == 401
    )

    preview_headers = {**browser_headers, "Host": HOST, "Origin": "https://" + HOST}
    request = {"state": "s" * 43, "challenge": challenge_for("v" * 43)}
    assert (
        client.post(
            "/api/auth/scout/handoff",
            headers={**preview_headers, "Cf-Access-Jwt-Assertion": air_access},
            json=request,
        ).status_code
        == 401
    )
    preview_code = handoff_code(
        client.post(
            "/api/auth/scout/handoff",
            headers={**preview_headers, "Cf-Access-Jwt-Assertion": preview_access},
            json=request,
        )
    )
    assert exchange(client, air_access, preview_code).status_code == 401
    response = client.post(
        "/api/auth/scout/exchange",
        headers={"Host": HOST, "Cf-Access-Jwt-Assertion": preview_access},
        json={"code": preview_code, "verifier": "v" * 43},
    )
    assert response.status_code == 200
    assert (
        client.get(
            "/api/chat/threads",
            headers=credentials(air_access, response.json()["token"]),
        ).status_code
        == 401
    )


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (AIR_ELIGIBILITY, ""),
        (AIR_ELIGIBILITY, " approved-existing-account "),
        (AIR_ELIGIBILITY, "unknown"),
        ("CODEXIFY_SCOUT_AIR_ACCOUNTS_ENABLED", ""),
        ("CODEXIFY_SCOUT_AIR_ACCESS_ISSUER", "http://air-access.example.test"),
        ("CODEXIFY_SCOUT_AIR_ACCESS_AUDIENCE", AUDIENCE),
        ("CODEXIFY_SCOUT_AIR_ACCESS_CLIENT_ID", scout_air.PREVIEW_CLIENT_ID),
        ("CODEXIFY_SCOUT_AIR_AUTHORIZATION_SHAPE", ""),
        ("CODEXIFY_SCOUT_AIR_SESSION_SECRET", ""),
        ("CODEXIFY_SUPPORTED_PROFILE", ""),
        ("CODEXIFY_SUPPORTED_PROFILE", "v1-whooshd-deepseek-web"),
        ("GUARDIAN_EXPOSURE_MODE", "local_safe"),
        ("GUARDIAN_AUTH_MODE", "local"),
        ("CODEXIFY_MULTI_USER_ENABLED", "false"),
    ],
)
def test_incomplete_or_unqualified_air_configuration_is_disabled(
    air_environment, monkeypatch, setting, value
):
    monkeypatch.setenv(AIR_ELIGIBILITY, "approved-existing-account")
    assert scout_air.configuration(AUDIENCE) is not None
    monkeypatch.setenv(setting, value)
    assert scout_air.configuration(AUDIENCE) is None
