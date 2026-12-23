"""Disposable PostgreSQL qualification of the authenticated history route."""

import time
import threading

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
    command.upgrade(config, "c43a20261217")
    command.upgrade(config, "head")  # Include the current attempt and Project schema.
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


def test_witness_cross_thread_conflict_and_overflow_fail_closed(pg_client):
    client, pg, project, _ = pg_client
    with pg._connect() as conn:
        thread = conn.execute("SELECT id FROM chat_threads WHERE project_id=%s", (project,)).fetchone()["id"]
        foreign_thread = conn.execute("SELECT id FROM chat_threads WHERE user_id=%s LIMIT 1", (OTHER,)).fetchone()["id"]
        message = conn.execute("INSERT INTO chat_messages(thread_id,user_id,role,content) VALUES (%s,%s,'assistant','witness proof') RETURNING id", (thread, ACCOUNT)).fetchone()["id"]
        conn.execute("INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id,accepted_at,completed_message_id) VALUES ('witness-ok','witness-task',%s,'turn',now(),%s)", (thread, message))
    path = f"/api/chat/projects/{project}/history/search"
    headers = {"X-API-Key": "recall-fixture-key"}
    found = client.get(path, params={"q": "witness proof"}, headers=headers)
    assert found.status_code == 200, found.text
    assert [row["message_id"] for row in found.json()["results"]] == [message]
    with pg._connect() as conn:
        conn.execute("INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id,accepted_at,completed_message_id) VALUES ('witness-conflict','conflict-task',%s,'turn',now(),%s)", (foreign_thread, message))
    conflicted = client.get(path, params={"q": "witness proof"}, headers=headers)
    assert conflicted.status_code == 200, conflicted.text
    assert conflicted.json()["results"] == []
    with pg._connect() as conn:
        conn.execute("INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id,accepted_at,completed_message_id) SELECT 'overflow-r-'||n,'overflow-t-'||n,%s,'turn',now(),%s FROM generate_series(1,999) n", (thread, message))
    overflow = client.get(path, params={"q": "witness proof"}, headers=headers)
    assert overflow.status_code == 503
    assert "results" not in overflow.json()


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
        assert body["coverage"]["scanned_threads"] == 502
        assert body["coverage"]["verified_threads"] == 502
        assert body["coverage"]["scanned_messages"] == 207
        assert body["coverage"]["verified_candidates"] == 211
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
    for _ in range(10):
        calls = []

        def revoke_between_pages(session, **kwargs):
            rows = original_select(session, **kwargs)
            calls.append(True)
            if len(calls) == 1:
                with pg._connect() as conn:
                    conn.execute(
                        "UPDATE projects SET user_id=%s WHERE id=%s", (OTHER, project)
                    )
            return rows

        monkeypatch.setattr(recall, "_select_message_candidates", revoke_between_pages)
        denied = client.get(path, params={"q": "coverage needle"}, headers=headers)
        assert denied.status_code in (403, 503)
        assert len(calls) == 1
        assert "coverage needle second" not in denied.text
        with pg._connect() as conn:
            conn.execute(
                "UPDATE projects SET user_id=%s WHERE id=%s", (ACCOUNT, project)
            )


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
        params={
            "q": "freshly inserted needle" if change == "insert" else "recall target"
        },
        headers={"X-API-Key": "recall-fixture-key"},
    )
    assert changed
    if change == "unrelated":
        assert response.status_code == 200, response.text
        assert [item["message_id"] for item in response.json()["results"]] == [message]
        assert response.json()["coverage"]["window_exhausted"] is True
        return
    assert response.status_code in (403, 503)
    assert "Synthetic recall target" not in response.text
    if change in ("revision", "insert"):
        assert response.json()["detail"] in (
            "History coverage changed during search.",
            "Selected history changed during search.",
        )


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
    pg.create_message(
        thread, "user", "recall target foreign message secret", user_id=OTHER
    )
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
    pg_client, monkeypatch, caplog
):
    from guardian.core import account_history_recall as recall

    client, _, project, _ = pg_client
    original_scope = chat.postgres_operation_scope
    original_select = recall._select_message_candidates
    started = []
    monkeypatch.setattr(chat, "postgres_operation_scope", lambda _: original_scope(0.4))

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

    def unexpected(*args, **kwargs):
        raise RuntimeError("private synthetic route content")

    monkeypatch.setattr(chat, "search_account_history", unexpected)
    response = client.get(
        path, params={"q": "recall target"}, headers={"X-API-Key": "recall-fixture-key"}
    )
    assert response.status_code == 503
    logs = [
        record.getMessage() for record in caplog.records if record.name == chat.__name__
    ]
    assert any(
        "status=search" in msg
        and "failure_kind=unexpected" in msg
        and "duration_ms=" in msg
        for msg in logs
    )
    assert all("private synthetic route content" not in msg for msg in logs)


@pytest.mark.parametrize("writer_scope", ["foreign", "other_project", "continuous"])
def test_scoped_manifest_tolerates_unrelated_writes(
    pg_client, monkeypatch, writer_scope
):
    """Barrier releases the writer only after the candidate page was read."""
    from guardian.core import account_history_recall as recall

    client, pg, project, message = pg_client
    owner = OTHER if writer_scope == "foreign" else ACCOUNT
    other_project = pg.create_project("Unrelated concurrent fixture", user_id=owner)
    original = recall._select_message_candidates
    original_manifest = recall._verify_scoped_manifest
    elapsed_ms = []
    for iteration in range(10):
        entered = threading.Event()
        committed = threading.Event()
        manifest_started = threading.Event()
        committed_during_manifest = threading.Event()
        stop = threading.Event()
        failures = []
        writes = []

        def writer():
            try:
                assert entered.wait(5)
                with pg._connect() as conn:
                    while not stop.is_set():
                        conn.execute(
                            "UPDATE projects SET name=%s WHERE id=%s",
                            (f"Synthetic {iteration}-{len(writes)}", other_project),
                        )
                        conn.commit()
                        writes.append(True)
                        if manifest_started.is_set():
                            committed_during_manifest.set()
                        if len(writes) >= (5 if writer_scope == "continuous" else 1):
                            committed.set()
                            if writer_scope != "continuous":
                                break
            except BaseException as exc:
                failures.append(exc)
                committed.set()

        def synchronize(session, **kwargs):
            rows = original(session, **kwargs)
            if not entered.is_set():
                entered.set()
                assert committed.wait(5)
            return rows

        def synchronize_manifest(session, **kwargs):
            manifest_started.set()
            assert committed_during_manifest.wait(5)
            return original_manifest(session, **kwargs)

        monkeypatch.setattr(recall, "_select_message_candidates", synchronize)
        if writer_scope == "continuous":
            monkeypatch.setattr(recall, "_verify_scoped_manifest", synchronize_manifest)
        worker = threading.Thread(target=writer, daemon=True)
        worker.start()
        try:
            started_at = time.monotonic()
            response = client.get(
                f"/api/chat/projects/{project}/history/search",
                params={"q": "recall target"},
                headers={"X-API-Key": "recall-fixture-key"},
            )
            elapsed_ms.append((time.monotonic() - started_at) * 1000)
        finally:
            stop.set()
            worker.join(5)
        assert not worker.is_alive()
        assert not failures
        assert len(writes) >= (5 if writer_scope == "continuous" else 1)
        if writer_scope == "continuous":
            assert committed_during_manifest.is_set()
        assert response.status_code == 200, response.text
        body = response.json()
        assert [item["message_id"] for item in body["results"]] == [message]
        assert body["coverage"]["window_exhausted"] is True
        assert body["coverage"]["consistency_verified"] is True
    print(
        f"R2_TIMING unrelated={writer_scope} iterations=10 min_ms={min(elapsed_ms):.1f} max_ms={max(elapsed_ms):.1f}"
    )


@pytest.mark.parametrize(
    "change",
    [
        "insert",
        "revision",
        "delete",
        "move",
        "revoke",
        "permission",
        "provenance",
        "before_return",
        "revision_before_return",
        "delete_before_return",
    ],
)
def test_scoped_manifest_relevant_changes_repeat(pg_client, monkeypatch, change):
    """Ten independent source changes are committed at a fixed read boundary."""
    from guardian.core import account_history_recall as recall

    client, pg, _, _ = pg_client
    other_project = pg.create_project("R2 alternate project", user_id=ACCOUNT)
    original_candidates = recall._select_message_candidates
    original_excerpts = recall._select_message_excerpts
    elapsed_ms = []
    for iteration in range(10):
        project = pg.create_project(f"R2 {change} {iteration}", user_id=ACCOUNT)
        with pg._connect() as conn:
            thread = conn.execute(
                "INSERT INTO chat_threads(user_id, project_id, title) VALUES (%s,%s,'R2 synthetic') RETURNING id",
                (ACCOUNT, project),
            ).fetchone()["id"]
        query = f"r2needle{iteration}"
        message = pg.create_native_user_message(
            thread,
            "user",
            "existing other text" if change == "insert" else query,
            user_id=ACCOUNT,
        )
        if change == "insert":
            with pg._connect() as conn:
                conn.execute(
                    "INSERT INTO chat_messages(thread_id,user_id,role,content,event_at) "
                    "SELECT %s,%s,'user',%s,'2025-01-01T00:00:00Z' FROM generate_series(1,201)",
                    (thread, ACCOUNT, query),
                )
        entered = threading.Event()
        committed = threading.Event()
        failures = []

        def writer():
            try:
                assert entered.wait(5)
                if change == "insert":
                    # Leave the thread row unchanged: the candidate manifest
                    # must detect this newly matching unverified message.
                    with pg._connect() as conn:
                        conn.execute(
                            "INSERT INTO chat_messages(thread_id,user_id,role,content) VALUES (%s,%s,'user',%s)",
                            (thread, ACCOUNT, query),
                        )
                else:
                    with pg._connect() as conn:
                        if change in ("revision", "revision_before_return"):
                            conn.execute(
                                "UPDATE chat_messages SET content=%s WHERE id=%s",
                                (query + " revised", message),
                            )
                        elif change in ("delete", "delete_before_return"):
                            conn.execute(
                                "DELETE FROM chat_messages WHERE id=%s", (message,)
                            )
                        elif change == "move":
                            conn.execute(
                                "UPDATE chat_threads SET project_id=%s WHERE id=%s",
                                (other_project, thread),
                            )
                        elif change in ("revoke", "before_return"):
                            conn.execute(
                                "UPDATE projects SET user_id=%s WHERE id=%s",
                                (OTHER, project),
                            )
                        elif change == "permission":
                            conn.execute(
                                "UPDATE chat_threads SET user_id=%s WHERE id=%s",
                                (OTHER, thread),
                            )
                        else:
                            conn.execute(
                                "UPDATE chat_messages SET extra_meta=extra_meta || %s::jsonb WHERE id=%s",
                                (
                                    '{"origin":"chatgpt_import","source_message_id":"synthetic"}',
                                    message,
                                ),
                            )
                committed.set()
            except BaseException as exc:
                failures.append(exc)
                committed.set()

        def sync_candidates(session, **kwargs):
            rows = original_candidates(session, **kwargs)
            if (
                change
                not in (
                    "before_return",
                    "revision_before_return",
                    "delete_before_return",
                )
                and not entered.is_set()
            ):
                entered.set()
                assert committed.wait(5)
            return rows

        def sync_excerpts(session, **kwargs):
            rows = original_excerpts(session, **kwargs)
            if (
                change
                in ("before_return", "revision_before_return", "delete_before_return")
                and not entered.is_set()
            ):
                entered.set()
                assert committed.wait(5)
            return rows

        monkeypatch.setattr(recall, "_select_message_candidates", sync_candidates)
        monkeypatch.setattr(recall, "_select_message_excerpts", sync_excerpts)
        worker = threading.Thread(target=writer, daemon=True)
        worker.start()
        try:
            started_at = time.monotonic()
            response = client.get(
                f"/api/chat/projects/{project}/history/search",
                params={"q": query},
                headers={"X-API-Key": "recall-fixture-key"},
            )
            elapsed_ms.append((time.monotonic() - started_at) * 1000)
        finally:
            worker.join(5)
        assert not worker.is_alive()
        assert not failures
        assert entered.is_set()
        assert response.status_code in (403, 503), response.text
        assert query not in response.text
        assert "results" not in response.json()
        if change == "insert":
            assert (
                response.json()["detail"] == "History coverage changed during search."
            )
    print(
        f"R2_TIMING relevant={change} iterations=10 min_ms={min(elapsed_ms):.1f} max_ms={max(elapsed_ms):.1f}"
    )


@pytest.mark.parametrize("dimension", ["threads", "candidates"])
def test_scoped_manifest_reports_partial_when_verification_budget_is_insufficient(
    pg_client, monkeypatch, dimension
):
    from guardian.core import account_history_recall as recall

    client, pg, project, message = pg_client
    with pg._connect() as conn:
        thread = conn.execute(
            "SELECT thread_id FROM chat_messages WHERE id=%s", (message,)
        ).fetchone()["thread_id"]
        if dimension == "threads":
            conn.execute(
                "INSERT INTO chat_threads(user_id,project_id,title) SELECT %s,%s,'Synthetic' FROM generate_series(1,29)",
                (ACCOUNT, project),
            )
    query = "recall target"
    if dimension == "threads":
        monkeypatch.setattr(recall, "MAX_THREAD_TRAVERSAL", 50)
    else:
        query = "verification needle"
        for _ in range(30):
            pg.create_native_user_message(thread, "user", query, user_id=ACCOUNT)
        monkeypatch.setattr(recall, "MAX_CANDIDATE_TRAVERSAL", 50)
    response = client.get(
        f"/api/chat/projects/{project}/history/search",
        params={"q": query},
        headers={"X-API-Key": "recall-fixture-key"},
    )
    assert response.status_code == 200, response.text
    coverage = response.json()["coverage"]
    assert coverage["verification_budget_exhausted"] is True
    assert coverage["window_exhausted"] is False
    assert coverage["consistency_verified"] is False
    assert (
        coverage["scanned_threads"] + coverage["verified_threads"]
        <= recall.MAX_THREAD_TRAVERSAL
    )
    assert (
        coverage["scanned_messages"] + coverage["verified_candidates"]
        <= recall.MAX_CANDIDATE_TRAVERSAL
    )


def test_nonmatching_source_rows_consume_verification_budget(pg_client, monkeypatch):
    from guardian.core import account_history_recall as recall

    client, pg, project, message = pg_client
    with pg._connect() as conn:
        thread = conn.execute(
            "SELECT thread_id FROM chat_messages WHERE id=%s", (message,)
        ).fetchone()["thread_id"]
        conn.execute(
            "INSERT INTO chat_messages(thread_id,user_id,role,content) "
            "SELECT %s,%s,'user','not the requested term' FROM generate_series(1,51)",
            (thread, ACCOUNT),
        )
    monkeypatch.setattr(recall, "MAX_CANDIDATE_TRAVERSAL", 50)
    response = client.get(
        f"/api/chat/projects/{project}/history/search",
        params={"q": "unique absent token"},
        headers={"X-API-Key": "recall-fixture-key"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["results"] == []
    assert body["coverage"]["window_exhausted"] is False
    assert body["coverage"]["verification_budget_exhausted"] is True
    assert body["coverage"]["verified_candidates"] == 50
