"""Scoped Project PATCH evidence using an explicitly disposable PostgreSQL database."""

from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from guardian.core.chatlog_postgres import PostgresChatLogDB
from guardian.core.dependencies import RequestUserScope
from guardian.db.models import Base, Project, User
from guardian.routes import projects


@pytest.fixture
def project_store(monkeypatch):
    marker = os.getenv("CXDET_RUN_ID")
    if not marker:
        pytest.skip("requires a disposable CX-DET PostgreSQL fixture")
    url = make_url(os.environ["DATABASE_URL"])
    assert re.fullmatch("[0-9a-f]{12}", marker)
    assert url.host == "127.0.0.1" and url.database == "cxdet_" + marker
    assert url.username == "cxdet" and not url.query
    schema = "project_revision_" + uuid4().hex
    admin = create_engine(url.set(drivername="postgresql+psycopg"))
    with admin.begin() as connection:
        assert connection.exec_driver_sql(
            "SELECT current_database(), current_user"
        ).one() == (url.database, "cxdet")
        connection.execute(CreateSchema(schema))
    scoped = url.set(drivername="postgresql+psycopg").update_query_dict(
        {"options": f"-csearch_path={schema} -cstatement_timeout=10000"}
    )
    engine = create_engine(scoped)
    # libpq expects percent-escaped spaces in the URI options parameter.
    dsn = scoped.set(drivername="postgresql").render_as_string(hide_password=False)
    db = PostgresChatLogDB(dsn.replace("+", "%20"))
    try:
        Base.metadata.create_all(engine, tables=[User.__table__, Project.__table__])
        with engine.begin() as connection:
            connection.execute(
                User.__table__.insert(),
                [
                    {"id": u, "username": u, "password_hash": "unused"}
                    for u in ("a", "b")
                ],
            )
            connection.execute(
                Project.__table__.insert(),
                [
                    {"id": 1, "user_id": "a", "name": "Draft", "system_role": None},
                    {"id": 2, "user_id": "b", "name": "Private", "system_role": None},
                    {"id": 3, "user_id": "a", "name": "Home", "system_role": "general"},
                ],
            )
        monkeypatch.setattr(projects, "chatlog_db", db)
        app = FastAPI()
        app.include_router(projects.router)
        app.include_router(projects.api_router)
        app.dependency_overrides[projects.require_api_key] = lambda: "synthetic"
        app.dependency_overrides[projects.get_request_user_scope] = (
            lambda: RequestUserScope(
                user_id="a", account_id="a", multi_user_enabled=True
            )
        )
        with TestClient(app) as client:
            yield db, client
    finally:
        db._sa_engine.dispose()
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        admin.dispose()


def observe(db, project_id=1):
    with psycopg.connect(db.dsn, row_factory=dict_row) as connection:
        return connection.execute(
            "SELECT *, xmin::text AS write_id FROM projects WHERE id=%s", (project_id,)
        ).fetchone()


def snapshot(client, project_id=1):
    result = client.get("/api/projects")
    assert result.status_code == 200
    assert {item["id"] for item in result.json()} == {1, 3}
    return next(row for row in result.json() if row["id"] == project_id)


@pytest.mark.parametrize("root", ["/projects", "/api/projects"])
def test_revision_and_payload_errors_are_effect_free_and_scoped(project_store, root):
    db, client = project_store
    before = observe(db)
    base = snapshot(client)["updated_at"]
    for payload, status in [
        ({"name": "Unconditional"}, 428),
        ({"expected_updated_at": None, "archived": True}, 422),
        ({"expected_updated_at": "2026-01-01T12:00:00", "name": "Naive"}, 422),
        ({"expected_updated_at": "not-a-revision", "name": "Malformed"}, 422),
        ({"expected_updated_at": base, "name": "Partial", "archived": True}, 422),
        ({"expected_updated_at": base, "archived": "false"}, 422),
        ({"expected_updated_at": base, "user_id": "b", "name": "Injected"}, 422),
        (
            {
                "expected_updated_at": base,
                "description": '{"__codexify_project_owner__":true}',
            },
            422,
        ),
    ]:
        assert client.patch(f"{root}/1", json=payload).status_code == status
        assert observe(db) == before
    for key, status in [(2, 403), (404, 404)]:
        denied = client.patch(f"{root}/{key}", json={"name": "Hidden"})
        assert denied.status_code == status
        assert "Private" not in denied.text and "updated_at" not in denied.text
    assert observe(db, 2)["name"] == "Private"
    system = snapshot(client, 3)
    assert system["system_role"] == "general"
    assert (
        client.patch(
            f"{root}/3",
            json={"expected_updated_at": system["updated_at"], "archived": True},
        ).status_code
        == 409
    )
    assert observe(db, 3)["archived_at"] is None


def test_concurrent_same_base_has_one_whole_effect_and_a_current_noop(
    project_store, monkeypatch
):
    db, client = project_store
    before = observe(db)
    base = snapshot(client)["updated_at"]
    start = Barrier(2, timeout=10)
    update = db.update_project

    def together(*args, **kwargs):
        start.wait()
        return update(*args, **kwargs)

    def write(name):
        return client.patch(
            "/api/projects/1",
            json={
                "expected_updated_at": base,
                "name": name,
                "description": name + " text",
            },
        )

    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=2) as pool:
        patch.setattr(db, "update_project", together)
        responses = list(pool.map(write, ("Alpha", "Beta")))
    assert sorted(r.status_code for r in responses) == [200, 409]
    winner = "Alpha" if responses[0].status_code == 200 else "Beta"
    row = observe(db)
    assert (row["name"], row["description"]) == (winner, winner + " text")
    assert row["updated_at"] > before["updated_at"]
    assert row["write_id"] != before["write_id"]
    assert write(winner).status_code == 409
    assert write("Different").status_code == 409
    current = snapshot(client)["updated_at"]
    assert (
        client.patch(
            "/api/projects/1", json={"expected_updated_at": current, "name": winner}
        ).status_code
        == 200
    )
    assert observe(db) == row


@pytest.mark.parametrize("field", ["user_id", "description", "system_role"])
def test_recheck_authority_and_lifecycle_at_lock(project_store, monkeypatch, field):
    db, client = project_store
    base = snapshot(client)["updated_at"]
    update = db.update_project
    changes = {
        "user_id": "b",
        "description": '{"__codexify_project_owner__":true,"owner_user_id":"b"}',
        "system_role": "imports",
    }

    def revoke_after_admission(*args, **kwargs):
        with psycopg.connect(db.dsn) as connection:
            connection.execute(
                f"UPDATE projects SET {field}=%s WHERE id=1", (changes[field],)
            )
        return update(*args, **kwargs)

    monkeypatch.setattr(db, "update_project", revoke_after_admission)
    response = client.patch(
        "/api/projects/1", json={"expected_updated_at": base, "archived": True}
    )
    assert response.status_code == (403 if field == "user_id" else 409)
    row = observe(db)
    assert row[field] == changes[field] and row["archived_at"] is None
    assert row["updated_at"].isoformat() == base


def test_archive_survives_lost_response_and_refresh_without_duplicate_effect(
    project_store,
):
    db, client = project_store
    base = snapshot(client)["updated_at"]
    intent = {"expected_updated_at": base, "archived": True}

    def lose_notification(_response):
        raise ConnectionError("delivery lost")

    client.event_hooks["response"].append(lose_notification)
    with pytest.raises(ConnectionError, match="delivery lost"):
        client.patch("/api/projects/1", json=intent)
    client.event_hooks["response"].remove(lose_notification)
    committed = observe(db)
    observed = snapshot(client)
    assert committed["archived_at"] is not None
    assert observed["archived_at"] == committed["archived_at"].isoformat()
    assert observed["updated_at"] == committed["updated_at"].isoformat() != base
    assert client.patch("/projects/1", json=intent).status_code == 409
    assert observe(db) == committed
    restore = {"expected_updated_at": observed["updated_at"], "archived": False}
    assert client.patch("/projects/1", json=restore).status_code == 200
    assert snapshot(client)["archived_at"] is None
    assert observe(db)["updated_at"] > committed["updated_at"]


@pytest.mark.parametrize("superseded", [False, True])
def test_independent_postcommit_read_required(project_store, monkeypatch, superseded):
    db, client = project_store
    base = snapshot(client)["updated_at"]
    connect = db._connect
    observations = []

    def after_commit():
        # Observe from outside the writer before its independent verification read.
        row = observe(db)
        if row["name"] == "Committed":
            observations.append(row)
            if not superseded:
                raise OSError("secret read failure")
            with psycopg.connect(db.dsn) as conn:
                conn.execute(
                    "UPDATE projects SET name='Later', updated_at=clock_timestamp() WHERE id=1"
                )
        return connect()

    monkeypatch.setattr(db, "_connect", after_commit)
    response = client.patch(
        "/api/projects/1", json={"expected_updated_at": base, "name": "Committed"}
    )
    assert len(observations) == 1
    assert response.status_code == (409 if superseded else 503)
    assert "secret" not in response.text and "Later" not in response.text
    assert observe(db)["name"] == ("Later" if superseded else "Committed")


def test_revision_remains_monotonic_even_if_clock_is_behind(project_store):
    db, client = project_store
    with psycopg.connect(db.dsn) as connection:
        connection.execute(
            "UPDATE projects SET updated_at=clock_timestamp()+interval '2 hours' WHERE id=1"
        )
    before = observe(db)
    payload = {"name": "Changed", "expected_updated_at": snapshot(client)["updated_at"]}
    assert client.patch("/api/projects/1", json=payload).status_code == 200
    after = observe(db)
    assert after["updated_at"] > before["updated_at"]
    assert client.patch("/api/projects/1", json=payload).status_code == 409
    assert observe(db) == after


@pytest.mark.parametrize("failure", ["unattested", "replayed", "truncated", "altered", "duplicate"])
def test_statement_observation_boundary(project_store, monkeypatch, failure):
    db, client = project_store
    read = db.list_projects
    old = read()
    with psycopg.connect(db.dsn) as connection:
        connection.execute(
            "UPDATE projects SET name='Current', updated_at=clock_timestamp() WHERE id=1"
        )
    before = observe(db)

    def faulty(**kwargs):
        if failure == "replayed":
            return old
        if failure == "unattested":
            return read()
        rows = read(**kwargs)
        if failure == "truncated":
            return [row for row in rows if row["id"] != 1]
        if failure == "altered":
            next(row for row in rows if row["id"] == 1)["name"] = "Stale"
        if failure == "duplicate":
            read(**kwargs)
        return rows

    monkeypatch.setattr(db, "list_projects", faulty)
    results = [
        client.get("/api/projects"),
        client.get("/projects"),
        client.patch(
            "/api/projects/1",
            json={"name": "Unsafe", "expected_updated_at": before["updated_at"].isoformat()},
        ),
        client.delete("/projects/1"),
        client.delete("/projects/999"),
    ]
    assert [r.status_code for r in results] == [503] * len(results)
    assert all(r.json() == {"detail": "Projects unavailable"} for r in results)
    assert observe(db) == before


@pytest.mark.parametrize("failure", ["short", "unknown-count", "old-batch", "missing-field"])
def test_statement_observation_cursor(project_store, monkeypatch, failure):
    db, client = project_store
    connect = db._connect
    previous = []
    statements = []

    @contextmanager
    def intercepted():
        with connect() as connection:

            @contextmanager
            def cursor():
                with connection.cursor() as source:

                    def execute(query, *args, **kwargs):
                        statements.append(query)
                        source.execute(query, *args, **kwargs)
                        proxy.rowcount = -1 if failure == "unknown-count" else source.rowcount

                    def fetchall():
                        rows = source.fetchall()
                        if failure == "missing-field":
                            del rows[0]["updated_at"]
                        if failure == "old-batch":
                            if not previous:
                                previous.extend(dict(r) for r in rows)
                            else:
                                return [dict(r) for r in previous]
                        return rows[:-1] if failure == "short" else rows

                    proxy = SimpleNamespace(execute=execute, fetchall=fetchall)
                    yield proxy

            yield SimpleNamespace(cursor=cursor)

    monkeypatch.setattr(db, "_connect", intercepted)
    if failure == "old-batch":
        assert snapshot(client)["name"] == "Draft"
        with psycopg.connect(db.dsn) as connection:
            connection.execute(
                "UPDATE projects SET name='Current', updated_at=clock_timestamp() WHERE id=1"
            )
        statements.clear()
    result = client.get("/projects")
    assert len(statements) == 1 and "FROM projects" in statements[0]
    assert result.status_code == 503 and result.json() == {"detail": "Projects unavailable"}


def test_statement_observation_single_snapshot_and_next_read(project_store, monkeypatch):
    db, client = project_store
    read = db.list_projects
    calls = []

    def after_fetch(**kwargs):
        rows = read(**kwargs)
        calls.append(len(rows))
        if len(calls) == 1:
            with psycopg.connect(db.dsn) as connection:
                connection.execute(
                    "UPDATE projects SET name='Next', updated_at=clock_timestamp() WHERE id=1"
                )
        return rows

    monkeypatch.setattr(db, "list_projects", after_fetch)
    old = snapshot(client)
    assert old["name"] == "Draft" and calls == [3]
    new = snapshot(client)
    assert new["name"] == "Next" and new["updated_at"] != old["updated_at"]
    assert calls == [3, 3] and observe(db)["name"] == "Next"
    assert set(old) == set(read()[0]) and "_statement_id" not in old
    with psycopg.connect(db.dsn) as connection:
        connection.execute("DELETE FROM projects")
    result = client.get("/projects")
    assert result.status_code == 200 and result.json() == [] and calls == [3, 3, 0]
    assert client.delete("/api/projects/1").status_code == 404
    assert calls == [3, 3, 0, 0]


def test_statement_observation_rejects_borrowed_transaction(project_store):
    db, _ = project_store
    with db.conversation_transaction():
        # Internal readers may participate, but the route cannot mistake that
        # transaction's view for a new authoritative observation.
        assert len(db.list_projects()) == 3
        with pytest.raises(HTTPException) as failure:
            projects._get_project_record(1)
        assert failure.value.status_code == 503
    assert projects._get_project_record(1)["name"] == "Draft"
