"""Disposable PostgreSQL qualification of the authenticated history route."""

import time

import pytest
import psycopg
from sqlalchemy import text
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
        connection = session.connection().connection.driver_connection
        with psycopg.Cursor(connection) as raw:
            raw.execute("SAVEPOINT read_only_probe")
            try:
                with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
                    raw.execute(
                        "UPDATE projects SET name = name WHERE id = %s", (project,)
                    )
            finally:
                raw.execute("ROLLBACK TO SAVEPOINT read_only_probe")
                raw.execute("RELEASE SAVEPOINT read_only_probe")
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
    missing = client.get(
        "/api/chat/projects/2000000000/history/search",
        params={"q": "recall target"},
        headers={"X-API-Key": "recall-fixture-key"},
    )
    assert missing.status_code == denied.status_code
    assert missing.json() == denied.json()


def test_bounded_pages_find_native_after_both_old_caps(pg_client, monkeypatch):
    from guardian.core import account_history_recall as recall

    client, pg, project, _ = pg_client
    with pg._connect() as conn:
        conn.execute(
            "INSERT INTO chat_threads(user_id, project_id, title) "
            "SELECT %s,%s,'Synthetic page' FROM generate_series(1, 501)",
            (ACCOUNT, project),
        )
        target_thread = conn.execute(
            "SELECT max(id) AS id FROM chat_threads WHERE project_id=%s", (project,)
        ).fetchone()["id"]
    target = pg.create_native_user_message(
        target_thread, "user", "coverage needle", user_id=ACCOUNT
    )
    tied_target = pg.create_native_user_message(
        target_thread, "user", "coverage needle second", user_id=ACCOUNT
    )
    with pg._connect() as conn:
        conn.execute(
            "UPDATE chat_messages SET event_at='2025-01-01T00:00:00Z' WHERE id=ANY(%s)",
            ([target, tied_target],),
        )
        conn.execute(
            "INSERT INTO chat_messages(thread_id,user_id,role,content,event_at) "
            "SELECT %s,%s,'user','coverage needle unknown',now() + interval '1 day' "
            "FROM generate_series(1, 205)",
            (target_thread, ACCOUNT),
        )
    path = f"/api/chat/projects/{project}/history/search"
    headers = {"X-API-Key": "recall-fixture-key"}
    bodies = []
    for _ in range(2):
        response = client.get(path, params={"q": "coverage needle"}, headers=headers)
        assert response.status_code == 200, response.text
        bodies.append(response.json())
    for body in bodies:
        assert [row["message_id"] for row in body["results"]] == [tied_target, target]
        assert body["coverage"]["scanned_threads"] > 500
        assert body["coverage"]["scanned_messages"] > 200
        assert body["coverage"]["window_exhausted"] is True
    assert bodies[0]["results"] == bodies[1]["results"]

    no_match = client.get(path, params={"q": "absent synthetic term"}, headers=headers)
    assert no_match.status_code == 200
    assert no_match.json()["results"] == []
    assert no_match.json()["coverage"]["window_exhausted"] is True

    limited_response = client.get(
        path, params={"q": "coverage needle", "limit": 1}, headers=headers
    )
    assert limited_response.status_code == 200, limited_response.text
    limited = limited_response.json()
    assert len(limited["results"]) == 1
    assert limited["coverage"]["result_limit_reached"] is True
    assert limited["coverage"]["window_exhausted"] is True

    monkeypatch.setattr(recall, "MAX_CANDIDATE_TRAVERSAL", 200)
    partial = client.get(path, params={"q": "coverage needle"}, headers=headers).json()
    assert partial["results"] == []
    assert partial["coverage"]["candidate_budget_exhausted"] is True
    assert partial["coverage"]["window_exhausted"] is False
    assert partial["coverage"]["continuation_available"] is False

    monkeypatch.setattr(recall, "MAX_THREAD_TRAVERSAL", 500)
    partial = client.get(path, params={"q": "coverage needle"}, headers=headers).json()
    assert partial["results"] == []
    assert partial["coverage"]["thread_budget_exhausted"] is True
    assert partial["coverage"]["window_exhausted"] is False

    monkeypatch.setattr(recall, "MAX_THREAD_TRAVERSAL", 2000)
    monkeypatch.setattr(recall, "MAX_CANDIDATE_TRAVERSAL", 1000)
    original_select = recall._select_message_candidates
    calls = []

    def revoke_between_pages(session, **kwargs):
        rows = original_select(session, **kwargs)
        calls.append(True)
        if len(calls) == 1:
            with pg._connect() as conn:
                conn.execute("UPDATE projects SET user_id=%s WHERE id=%s", (OTHER, project))
        return rows

    monkeypatch.setattr(recall, "_select_message_candidates", revoke_between_pages)
    denied = client.get(path, params={"q": "coverage needle"}, headers=headers)
    assert denied.status_code in (403, 503)
    assert len(calls) == 1
    assert "coverage needle second" not in denied.text


@pytest.mark.parametrize(
    "change", ["delete", "move", "revoke", "revision", "insert", "unrelated"]
)
def test_concurrent_source_change_fails_closed(pg_client, monkeypatch, change):
    from guardian.core import account_history_recall as recall

    client, pg, project, message = pg_client
    other_project = pg.create_project("Alternate", user_id=ACCOUNT)
    original = recall._select_message_candidates
    changed = []

    def mutate(*args, **kwargs):
        rows = original(*args, **kwargs)
        if not changed:
            with pg._connect() as conn:
                if change == "delete":
                    conn.execute("DELETE FROM chat_messages WHERE id=%s", (message,))
                elif change == "revision":
                    conn.execute(
                        "UPDATE chat_messages SET content='Edited synthetic recall target' WHERE id=%s",
                        (message,),
                    )
                elif change == "move":
                    conn.execute(
                        "UPDATE chat_threads SET project_id=%s WHERE id=(SELECT thread_id FROM chat_messages WHERE id=%s)",
                        (other_project, message),
                    )
                elif change == "insert":
                    thread_id = conn.execute(
                        "SELECT thread_id FROM chat_messages WHERE id=%s",
                        (message,),
                    ).fetchone()["thread_id"]
                elif change == "unrelated":
                    conn.execute(
                        "UPDATE projects SET name='Unrelated change' WHERE id=%s",
                        (other_project,),
                    )
                else:
                    conn.execute(
                        "UPDATE projects SET user_id=%s WHERE id=%s", (OTHER, project)
                    )
            if change == "insert":
                pg.create_native_user_message(
                    thread_id, "user", "freshly inserted needle", user_id=ACCOUNT
                )
            changed.append(True)
        return rows

    monkeypatch.setattr(recall, "_select_message_candidates", mutate)
    response = client.get(
        f"/api/chat/projects/{project}/history/search",
        params={"q": "freshly inserted needle" if change == "insert" else "recall target"},
        headers={"X-API-Key": "recall-fixture-key"},
    )
    assert changed
    assert response.status_code in (403, 503)
    assert "Synthetic recall target" not in response.text
    if change in ("revision", "insert", "unrelated"):
        assert response.json()["detail"] == "History coverage changed during search."


def test_route_origin_and_project_isolation_without_writes(pg_client):
    client, pg, project, native = pg_client
    excluded_project = pg.create_project("Synthetic excluded project", user_id=ACCOUNT)
    foreign_project = pg.create_project("Synthetic foreign project", user_id=OTHER)
    with pg._connect() as conn:
        thread = conn.execute(
            "SELECT thread_id FROM chat_messages WHERE id=%s", (native,)
        ).fetchone()["thread_id"]
        other_thread = conn.execute(
            "INSERT INTO chat_threads(user_id,project_id,title) VALUES (%s,%s,%s) RETURNING id",
            (ACCOUNT, excluded_project, "Excluded identifying title"),
        ).fetchone()["id"]
        foreign_thread = conn.execute(
            "INSERT INTO chat_threads(user_id,project_id,title) VALUES (%s,%s,%s) RETURNING id",
            (OTHER, foreign_project, "Foreign identifying title"),
        ).fetchone()["id"]
    pg.create_native_user_message(
        other_thread, "user", "recall target excluded secret", user_id=ACCOUNT
    )
    pg.create_native_user_message(
        foreign_thread, "user", "recall target foreign secret", user_id=OTHER
    )
    pg.create_message(thread, "user", "recall target unknown secret", user_id=ACCOUNT)
    pg.create_message(thread, "user", "recall target foreign message secret", user_id=OTHER)
    pg.create_message(
        thread,
        "user",
        "recall target imported secret",
        user_id=ACCOUNT,
        extra_meta={"origin": "chatgpt_import", "source_message_id": "synthetic"},
    )
    conflict = pg.create_native_user_message(
        thread, "user", "recall target conflicting secret", user_id=ACCOUNT
    )
    deleted = pg.create_native_user_message(
        thread, "user", "recall target deleted secret", user_id=ACCOUNT
    )
    with pg._connect() as conn:
        conn.execute(
            "UPDATE chat_messages SET extra_meta=extra_meta || %s::jsonb WHERE id=%s",
            ('{"origin":"chatgpt_import","source_message_id":"synthetic"}', conflict),
        )
        conn.execute("DELETE FROM chat_messages WHERE id=%s", (deleted,))

    def fingerprint():
        with pg._connect() as conn:
            return tuple(
                conn.execute(
                    f"SELECT count(*) AS n, md5(string_agg(row_to_json(t)::text, '|' ORDER BY row_to_json(t)::text)) AS digest FROM {table} t"
                ).fetchone()
                for table in ("chat_messages", "chat_threads", "memory_records")
            )

    before = fingerprint()
    response = client.get(
        f"/api/chat/projects/{project}/history/search",
        params={"q": "recall target"},
        headers={"X-API-Key": "recall-fixture-key", "X-User-Id": OTHER},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert [row["message_id"] for row in body["results"]] == [native]
    assert body["results"][0]["thread_id"] == thread
    assert len(body["results"][0]["excerpt"]) <= 800
    assert body["treatment"] == "inert_evidence"
    for secret in (
        "excluded secret",
        "foreign secret",
        "foreign message secret",
        "unknown secret",
        "imported secret",
        "conflicting secret",
        "deleted secret",
        "identifying title",
    ):
        assert secret not in response.text
    assert body["coverage"]["excluded_unknown_messages"] == 1
    assert body["coverage"]["excluded_imported_messages"] == 1
    assert body["coverage"]["excluded_conflicting_messages"] == 1
    assert fingerprint() == before


def test_route_deadline_and_database_failure_are_not_empty_success(
    pg_client, monkeypatch
):
    from guardian.core import account_history_recall as recall

    client, _, project, _ = pg_client
    original_scope = chat.postgres_operation_scope
    original_select = recall._select_message_candidates
    started = []
    monkeypatch.setattr(
        chat, "postgres_operation_scope", lambda _: original_scope(0.4)
    )

    def slow(session, **kwargs):
        started.append(True)
        session.execute(text("SELECT pg_sleep(2)"))
        return original_select(session, **kwargs)

    monkeypatch.setattr(recall, "_select_message_candidates", slow)
    path = f"/api/chat/projects/{project}/history/search"
    started_at = time.monotonic()
    response = client.get(
        path, params={"q": "recall target"}, headers={"X-API-Key": "recall-fixture-key"}
    )
    assert response.status_code == 503
    assert started
    assert time.monotonic() - started_at < 1.5
    assert response.json()["detail"] == "History deadline exceeded."
    assert "results" not in response.json()

    def broken(session, **kwargs):
        session.connection().connection.driver_connection.close()
        return original_select(session, **kwargs)

    monkeypatch.setattr(chat, "postgres_operation_scope", original_scope)
    monkeypatch.setattr(recall, "_select_message_candidates", broken)
    response = client.get(
        path, params={"q": "recall target"}, headers={"X-API-Key": "recall-fixture-key"}
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "Canonical history read failed."
    assert "results" not in response.json()
