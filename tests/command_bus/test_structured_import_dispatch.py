"""PostgreSQL-backed authority proof for worker-only Command Bus acquisition."""

# The shared pytest fixture is imported from its owning migration module.
# Its argument name intentionally matches the imported fixture's registered name.
# ruff: noqa: F811

from __future__ import annotations

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import Barrier
from types import SimpleNamespace
from uuid import UUID

import pytest
from alembic import command
from fastapi import FastAPI, HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from guardian.command_bus.contracts import ActorSpec, InvokeArguments, InvokeRequest
from guardian.command_bus.invoke import execute_invoke
from guardian.command_bus.manifest import build_manifest
from guardian.command_bus.store import CommandBusStore
from guardian.command_bus.trusted_worker_structured_import import (
    COMMAND_ID,
    StructuredImportWorkerContext,
)
from guardian.connections import oauth_providers
from guardian.connections.notion import acquisition, credentials
from guardian.connections.notion.router import operations_router
from guardian.db import models
from guardian.services import structured_content_ingestion as ingestion
from guardian.workers.account_import_worker import (
    dispatch_structured_import_acquisition,
)
from tests.connections.test_notion_structured_acquisition import (
    ROOT,
    script_http,
    scripts,
)
from tests.migration.test_persona_profile_manifest_binding_migration import (
    _insert_user,
    temporary_postgres,  # noqa: F401 - imported pytest fixture
)


@pytest.fixture
def authority_env(temporary_postgres, monkeypatch):
    config, dsn = temporary_postgres
    command.upgrade(config, "head")
    engine = create_engine(dsn)
    factory = sessionmaker(engine)

    @contextmanager
    def session():
        with factory() as db_session:
            yield db_session

    db = SimpleNamespace(get_session=session)
    monkeypatch.setenv("GUARDIAN_API_KEY", "test-key")
    monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", "a")
    monkeypatch.setenv("CODEXIFY_ENABLE_KNOWLEDGE_OAUTH", "0")
    monkeypatch.setenv(
        "GUARDIAN_OAUTH_TOKEN_ENCRYPTION_KEY",
        "YWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWE=",
    )
    with engine.begin() as conn:
        _insert_user(conn, "a")
        _insert_user(conn, "b")
        conn.execute(
            text(
                "INSERT INTO projects (name,user_id) VALUES ('Project A','a'),('Project B','b')"
            )
        )
    credentials.configure_token(db, "a", "a-key")
    credentials.configure_token(db, "b", "b-key")
    app = FastAPI()
    app.include_router(operations_router)
    request = Request(
        {"type": "http", "app": app, "headers": [(b"x-api-key", b"test-key")]}
    )
    try:
        yield config, engine, db, request, app
    finally:
        engine.dispose()


def admit(db, request, *, project_id=1, admission_key="selected-roots", root=ROOT):
    selection = ingestion.NotionSelection(
        project_id,
        "selected-source",
        (acquisition.Root("page", root),),
    )
    return ingestion.admit_notion_structured_import(
        request, db, selection, admission_key
    )


def _run_dispatch(db, app, attempt, *, owner=None):
    return dispatch_structured_import_acquisition(
        db=db,
        job_id=attempt["job_id"],
        owner=owner or attempt["user_id"],
        project_id=attempt["project_id"],
        attempt_generation=attempt["attempt_generation"],
        app=app,
    )


def test_valid_admitted_attempt_uses_command_bus_and_keeps_content_transient(
    authority_env, monkeypatch
):
    _, engine, db, request, app = authority_env
    calls = script_http(monkeypatch, scripts())
    accepted = admit(db, request)
    attempt = ingestion.begin_notion_structured_import_attempt(db, accepted["job_id"])

    captured = _run_dispatch(db, app, attempt)

    assert captured.account_id == "a"
    assert captured.normalized.documents[ROOT]
    assert all(header == "Bearer a-key" for _, header in calls)
    with db.get_session() as command_run:
        row = (
            command_run.query(models.CommandRun).filter_by(command_id=COMMAND_ID).one()
        )
        assert row.status == "completed"
        assert "read me" not in str(row.result_json)
        assert row.result_json["request_count"] == len(calls)
        assert command_run.query(models.StructuredSnapshot).count() == 0
        assert command_run.query(models.UploadedDocument).count() == 0
        assert command_run.query(models.StructuredAttachmentCustody).count() == 0
    assert COMMAND_ID not in {item.command_id for item in build_manifest(app).commands}
    assert COMMAND_ID in {
        item.command_id
        for item in build_manifest(app, include_trusted_worker_commands=True).commands
    }
    assert engine.dialect.name == "postgresql"


@pytest.mark.parametrize(
    "case",
    [
        "stale",
        "cancelled",
        "cross_account",
        "replaced",
        "disconnected",
        "project_archived",
        "connection_unverifiable",
    ],
)
def test_authority_failures_stop_before_provider_request(
    authority_env, monkeypatch, case
):
    _, _, db, request, app = authority_env
    calls = script_http(monkeypatch, scripts())
    accepted = admit(db, request, admission_key=f"denial-{case}")
    attempt = ingestion.begin_notion_structured_import_attempt(db, accepted["job_id"])
    owner = attempt["user_id"]

    if case == "stale":
        attempt = ingestion.begin_notion_structured_import_attempt(
            db, accepted["job_id"]
        )
        stale_generation = attempt["attempt_generation"] - 1
        attempt["attempt_generation"] = stale_generation
    elif case == "cancelled":
        ingestion.cancel_notion_structured_import(
            db, job_id=accepted["job_id"], owner=owner
        )
    elif case == "cross_account":
        owner = "b"
    elif case == "replaced":
        credentials.configure_token(db, "a", "replacement-key")
    elif case == "disconnected":
        credentials.disconnect(db, "a")
    elif case == "project_archived":
        with db.get_session() as session:
            project = session.query(models.Project).filter_by(id=1).one()
            project.archived_at = datetime.now(timezone.utc)
            session.commit()
    elif case == "connection_unverifiable":
        with db.get_session() as session:
            job = (
                session.query(models.OpenAIAccountImportJob)
                .filter_by(id=accepted["job_id"])
                .one()
            )
            checkpoint = dict(job.checkpoint)
            intent = dict(checkpoint["structured_content"])
            intent["connection_fingerprint"] = "0" * 64
            checkpoint["structured_content"] = intent
            job.checkpoint = checkpoint
            session.commit()

    with pytest.raises(PermissionError):
        _run_dispatch(db, app, attempt, owner=owner)
    assert calls == []


def test_routine_oauth_token_refresh_preserves_logical_connection(
    authority_env, monkeypatch
):
    _, _, db, request, app = authority_env
    monkeypatch.setenv("CODEXIFY_ENABLE_KNOWLEDGE_OAUTH", "1")
    monkeypatch.setenv("CODEXIFY_NOTION_OAUTH_CLIENT_ID", "client")
    monkeypatch.setenv("CODEXIFY_NOTION_OAUTH_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv(
        "CODEXIFY_NOTION_OAUTH_REDIRECT_URI",
        "https://example.test/api/connect/notion/oauth/callback",
    )
    from guardian.connectors.oauth_crypto import encrypt_token

    with db.get_session() as session:
        session.add(
            models.KnowledgeOAuthCredential(
                user_id="a",
                provider="notion",
                generation="grant-1",
                status="connected",
                encrypted_access_token=encrypt_token("old-access"),
                encrypted_refresh_token=encrypt_token("old-refresh"),
                expires_at=time.time() + 3600,
                refresh_claim=None,
                provider_metadata={"workspace_id": "workspace", "bot_id": "bot"},
                repositories=[],
            )
        )
        session.add(
            models.KnowledgeOAuthFlow(
                state_hash="a" * 64,
                user_id="a",
                provider="notion",
                generation="grant-1",
                browser_binding_hash="b" * 64,
                encrypted_verifier=encrypt_token("verifier"),
                redirect_uri="https://example.test/api/connect/notion/oauth/callback",
                expires_at=time.time() + 3600,
                consumed=True,
                repositories=[],
            )
        )
        session.commit()
    accepted = admit(db, request, admission_key="oauth-rotation")
    with db.get_session() as session:
        credential = (
            session.query(models.KnowledgeOAuthCredential)
            .filter_by(user_id="a", provider="notion")
            .one()
        )
        credential.expires_at = time.time() - 1
        session.commit()
    monkeypatch.setattr(
        oauth_providers,
        "refresh_tokens",
        lambda *args, **kwargs: oauth_providers.OAuthTokens(
            "refreshed-access",
            "refreshed-refresh",
            3600,
            metadata={"workspace_id": "workspace", "bot_id": "bot"},
        ),
    )
    calls = script_http(monkeypatch, scripts())
    attempt = ingestion.begin_notion_structured_import_attempt(db, accepted["job_id"])

    captured = _run_dispatch(db, app, attempt)

    assert captured.account_id == "a"
    assert {header for _, header in calls} == {"Bearer refreshed-access"}


def test_foreign_project_is_rejected_at_admission(authority_env, monkeypatch):
    _, _, db, request, _ = authority_env
    calls = script_http(monkeypatch, scripts())
    with pytest.raises(PermissionError):
        admit(db, request, project_id=2, admission_key="foreign-project")
    assert calls == []


def test_admission_replay_is_owner_scoped_and_conflicting_selection_fails(
    authority_env,
):
    _, _, db, request, _ = authority_env
    first = admit(db, request, admission_key="stable-admission")
    replay = admit(db, request, admission_key="stable-admission")
    assert replay["job_id"] == first["job_id"]
    assert replay["replayed"] is True
    with pytest.raises(ValueError, match="admission key conflict"):
        admit(
            db,
            request,
            admission_key="stable-admission",
            root=str(UUID(int=99)),
        )


def test_concurrent_admission_converges_on_one_durable_job(authority_env):
    _, _, db, request, _ = authority_env
    barrier = Barrier(2)

    def create():
        barrier.wait(timeout=5)
        return admit(db, request, admission_key="racing-admission")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: create(), range(2)))
    assert results[0]["job_id"] == results[1]["job_id"]
    with db.get_session() as session:
        assert (
            session.query(models.OpenAIAccountImportJob)
            .filter_by(user_id="a", structured_admission_key="racing-admission")
            .count()
            == 1
        )


def test_command_is_not_invokable_without_worker_context(authority_env, monkeypatch):
    _, _, db, _, app = authority_env
    calls = script_http(monkeypatch, scripts())
    payload = InvokeRequest(
        invoke_version="1.0",
        command_id=COMMAND_ID,
        actor=ActorSpec(kind="human", id="a"),
        arguments=InvokeArguments(body={"job_id": "unknown", "attempt_generation": 1}),
    )
    with pytest.raises(HTTPException) as error:
        asyncio.run(
            execute_invoke(
                payload=payload,
                auth_subject="a",
                inbound_headers={},
                store=CommandBusStore(db=db),
                app=app,
                execution_lane="tools",
            )
        )
    assert error.value.status_code == 404
    assert calls == []


def test_selection_expansion_is_rejected_before_provider_request(
    authority_env, monkeypatch
):
    _, _, db, request, app = authority_env
    calls = script_http(monkeypatch, scripts())
    accepted = admit(db, request, admission_key="selection-immutable")
    attempt = ingestion.begin_notion_structured_import_attempt(db, accepted["job_id"])
    context = StructuredImportWorkerContext(
        db=db,
        app=app,
        job_id=attempt["job_id"],
        attempt_generation=attempt["attempt_generation"],
    )
    payload = InvokeRequest(
        invoke_version="1.0",
        command_id=COMMAND_ID,
        actor=ActorSpec(kind="system", id=attempt["user_id"]),
        arguments=InvokeArguments(
            body={
                "job_id": attempt["job_id"],
                "attempt_generation": attempt["attempt_generation"],
                "selection": [{"kind": "page", "object_id": ROOT}],
            }
        ),
    )
    result = asyncio.run(
        execute_invoke(
            payload=payload,
            auth_subject=attempt["user_id"],
            inbound_headers={},
            store=CommandBusStore(db=db),
            app=app,
            execution_lane="tools",
            trusted_worker_context=context,
        )
    )
    assert result["status"] == "failed"
    assert calls == []
