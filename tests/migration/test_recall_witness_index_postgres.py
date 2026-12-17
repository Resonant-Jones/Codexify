"""Disposable populated-instance migration and actual Recall query-plan proof."""

import json

import psycopg
import pytest
from alembic import command
from sqlalchemy import event

from guardian.db.models import ChatCompletionAttempt
from tests.migration.test_native_message_origin_custody_postgres import (
    database,
    database_with_current_orm,
)
from tests.routes.test_account_history_recall_postgres import pg_client

PARENT = "7be58bd22104"
REVISION = "c43a20261217"
INDEX = "ix_chat_completion_attempts_recall_witness"


def test_populated_upgrade_metadata_and_rollback(database):
    url, _, config = database
    command.upgrade(config, PARENT)
    with psycopg.connect(url) as conn:
        conn.execute(
            "INSERT INTO users(id,username,password_hash) VALUES ('index@example.invalid','index@example.invalid','fixture')"
        )
        thread = conn.execute(
            "INSERT INTO chat_threads(user_id,title) VALUES ('index@example.invalid','synthetic') RETURNING id"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id) SELECT 'r-'||n,'t-'||n,%s,'turn-'||n FROM generate_series(1,10000) n",
            (thread,),
        )
    command.upgrade(config, REVISION)
    with psycopg.connect(url) as conn:
        index = conn.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname=%s", (INDEX,)
        ).fetchone()[0]
        assert "(completed_message_id)" in index
        assert "WHERE (completed_message_id IS NOT NULL)" in index
        assert (
            conn.execute("SELECT count(*) FROM chat_completion_attempts").fetchone()[0]
            == 10000
        )
        assert conn.execute(
            "SELECT indisvalid FROM pg_index WHERE indexrelid=%s::regclass", (INDEX,)
        ).fetchone()[0]
    declared = next(
        i for i in ChatCompletionAttempt.__table__.indexes if i.name == INDEX
    )
    assert [c.name for c in declared.columns] == ["completed_message_id"]
    assert (
        str(declared.dialect_options["postgresql"]["where"])
        == "completed_message_id IS NOT NULL"
    )
    command.downgrade(config, PARENT)
    with psycopg.connect(url) as conn:
        assert conn.execute("SELECT to_regclass(%s)", (INDEX,)).fetchone()[0] is None
        assert (
            conn.execute("SELECT count(*) FROM chat_completion_attempts").fetchone()[0]
            == 10000
        )
    command.upgrade(config, REVISION)


@pytest.mark.parametrize("population", [10000, 100000])
def test_actual_manifest_witness_plan(pg_client, population):
    client, pg, project, _ = pg_client
    with pg._connect() as conn:
        thread = conn.execute(
            "SELECT id FROM chat_threads WHERE project_id=%s ORDER BY id LIMIT 1",
            (project,),
        ).fetchone()["id"]
        msg = conn.execute(
            "INSERT INTO chat_messages(thread_id,user_id,role,content) VALUES (%s,%s,'assistant','synthetic indexed witness') RETURNING id",
            (thread, "native-custody@example.invalid"),
        ).fetchone()["id"]
        other_message = conn.execute(
            "INSERT INTO chat_messages(thread_id,user_id,role,content) VALUES (%s,%s,'assistant','unrelated synthetic') RETURNING id",
            (thread, "native-custody@example.invalid"),
        ).fetchone()["id"]
        other_thread = conn.execute(
            "SELECT id FROM chat_threads WHERE user_id=%s LIMIT 1",
            ("other-native-custody@example.invalid",),
        ).fetchone()["id"]
        conn.execute(
            "INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id,completed_message_id) SELECT 'plan-r-'||n,'plan-t-'||n,%s,'turn-'||n,CASE WHEN n%%2=0 THEN %s ELSE NULL END FROM generate_series(1,%s) n",
            (thread, other_message, population),
        )
        conn.execute(
            "INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id,accepted_at,completed_message_id) VALUES ('match','match-task',%s,'match-turn',now(),%s)",
            (thread, msg),
        )
        conn.execute("ANALYZE chat_completion_attempts")
    plans = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        if "WITH scoped_threads AS" in statement and not plans:
            with conn.connection.driver_connection.cursor() as probe:
                probe.execute(
                    "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + statement, parameters
                )
                plans.append(probe.fetchone()[0][0])

    event.listen(pg._sa_engine, "before_cursor_execute", capture)
    try:
        response = client.get(
            f"/api/chat/projects/{project}/history/search",
            params={"q": "synthetic indexed witness"},
            headers={"X-API-Key": "recall-fixture-key"},
        )
    finally:
        event.remove(pg._sa_engine, "before_cursor_execute", capture)
    assert response.status_code == 200, response.text
    assert [row["message_id"] for row in response.json()["results"]] == [msg]
    assert plans
    serialized = json.dumps(plans[0])
    assert INDEX in serialized
    print(f"R4_ACTUAL_MANIFEST_PLAN population={population} {serialized}")
    with pg._connect() as conn:
        conn.execute(
            "INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id,accepted_at,completed_message_id) VALUES ('cross-thread','cross-task',%s,'cross-turn',now(),%s)",
            (other_thread, msg),
        )
    plans.clear()
    event.listen(pg._sa_engine, "before_cursor_execute", capture)
    try:
        denied = client.get(
            f"/api/chat/projects/{project}/history/search",
            params={"q": "synthetic indexed witness"},
            headers={"X-API-Key": "recall-fixture-key"},
        )
    finally:
        event.remove(pg._sa_engine, "before_cursor_execute", capture)
    assert denied.status_code == 200, denied.text
    assert denied.json()["results"] == []
    assert plans and INDEX in json.dumps(plans[0])
    print(f"R4_CROSS_THREAD_PLAN population={population} {json.dumps(plans[0])}")
