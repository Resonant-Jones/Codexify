"""Disposable PostgreSQL qualification of the authenticated history route."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from fastapi import FastAPI
from fastapi.testclient import TestClient

from guardian.core import dependencies
from guardian.core.account_history_recall import search_account_history
from guardian.core.dependencies import RequestUserScope
from guardian.core.pgdb import PgDB
from guardian.routes import chat
from tests.migration.test_native_message_origin_custody_postgres import (
    ACCOUNT,
    OTHER,
    REVISION,
    database,
    database_with_current_orm,
    seed_parent,
)
from alembic import command


@pytest.fixture
def pg_client(database_with_current_orm, monkeypatch):
    url, _, config = database_with_current_orm
    thread, _, _ = seed_parent(url)
    command.upgrade(config, REVISION)
    pg = PgDB(url)
    project = pg.create_project("Recall fixture", user_id=ACCOUNT)
    with pg._connect() as conn:
        conn.execute(
            "UPDATE chat_threads SET project_id=%s WHERE id=%s", (project, thread)
        )
    message = pg.create_native_user_message(
        thread, "user", "Synthetic recall target", user_id=ACCOUNT
    )
    monkeypatch.setenv("GUARDIAN_API_KEY", "recall-fixture-key")
    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "local")
    monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", ACCOUNT)
    monkeypatch.setenv("CODEXIFY_MULTI_USER_ENABLED", "false")
    monkeypatch.setenv("GUARDIAN_EXPOSURE_MODE", "local_safe")
    monkeypatch.setattr(dependencies, "chatlog_db", pg)
    app = FastAPI()
    app.include_router(chat.api_chat_router)
    try:
        with TestClient(app) as client:
            yield client, pg, project, message
    finally:
        pg._sa_engine.dispose()


def test_authenticated_native_search_uses_postgres(pg_client, monkeypatch):
    client, pg, project, message = pg_client
    original_search = chat.search_account_history
    observed = []

    def inspect_transaction(session, **kwargs):
        observed.append(
            session.execute(text("SHOW transaction_read_only")).scalar_one()
        )
        with pytest.raises(DBAPIError) as failure:
            with session.begin_nested():
                session.execute(
                    text("UPDATE projects SET name = name WHERE id = :id"),
                    {"id": project},
                )
        assert failure.value.orig.sqlstate == "25006"
        return original_search(session, **kwargs)

    monkeypatch.setattr(chat, "search_account_history", inspect_transaction)
    response = client.get(
        f"/api/chat/projects/{project}/history/search",
        params={"q": "recall target"},
        headers={"X-API-Key": "recall-fixture-key"},
    )
    assert response.status_code == 200, response.text
    assert [row["message_id"] for row in response.json()["results"]] == [message]
    assert observed == ["on"]
    with pg._SessionLocal() as session:
        service = search_account_history(
            session,
            principal=RequestUserScope(user_id=ACCOUNT, account_id=ACCOUNT),
            project_id=project,
            query="recall target",
        )
    assert [row.message_id for row in service.excerpts] == [message]

    foreign_project = pg.create_project("Foreign project", user_id=OTHER)
    denied = client.get(
        f"/api/chat/projects/{foreign_project}/history/search",
        params={"q": "recall target", "account_id": OTHER},
        headers={"X-API-Key": "recall-fixture-key"},
    )
    assert denied.status_code == 403
    assert "Foreign project" not in denied.text
