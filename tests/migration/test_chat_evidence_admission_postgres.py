"""Exercise the native worker join from both populated PostgreSQL parents."""

import psycopg
import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import DateTime, create_engine

from guardian.db.models import ChatCompletionAttempt
from tests.migration.test_native_message_origin_custody_postgres import (
    database as _database,
)

database = _database

MAIN = "28f81267de53"
WITNESS = "c43a20261217"
ADMISSION = "e45a20261222"
CONTROLS = {"cancel_requested_at", "recall_admitted_at"}


def test_metadata_attempt_preserves_migrated_admission_guard(database):
    url, orm_url, config = database
    command.upgrade(config, "head")
    trigger = """
        SELECT pg_get_triggerdef(oid), pg_get_functiondef(tgfoid)
        FROM pg_trigger WHERE tgrelid='chat_completion_attempts'::regclass
        AND tgname='chat_attempt_admission_monotonic' AND tgenabled='O'
    """
    with psycopg.connect(url) as conn:
        expected = conn.execute(trigger).fetchone()
        assert expected
        assert conn.execute(
            "SELECT count(*) FROM chat_completion_attempts"
        ).fetchone() == (0,)
    engine = create_engine(orm_url)
    try:
        with engine.begin() as connection:
            ChatCompletionAttempt.__table__.drop(connection)
            ChatCompletionAttempt.__table__.create(connection)
    finally:
        engine.dispose()
    with psycopg.connect(url, autocommit=True) as conn:
        assert conn.execute(trigger).fetchone() == expected
        conn.execute(
            "INSERT INTO users(id,username,password_hash) VALUES ('subject','user','fixture')"
        )
        thread = conn.execute(
            "INSERT INTO chat_threads(user_id,title) VALUES ('subject','fixture') RETURNING id"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id) "
            "VALUES ('request','task',%s,'turn')",
            (thread,),
        )
        with pytest.raises(psycopg.errors.RaiseException, match="unavailable"):
            conn.execute("UPDATE chat_completion_attempts SET recall_admitted_at=now()")
        conn.execute("UPDATE chat_completion_attempts SET cancel_requested_at=now()")
        with pytest.raises(psycopg.errors.RaiseException, match="monotonic"):
            conn.execute("UPDATE chat_completion_attempts SET cancel_requested_at=NULL")


@pytest.mark.parametrize("parent", [MAIN, WITNESS])
def test_populated_admission_join(database, parent):
    url, _, config = database
    graph = ScriptDirectory.from_config(config)
    assert graph.get_heads() == [ADMISSION]
    assert set(graph.get_revision(ADMISSION).down_revision) == {MAIN, WITNESS}
    assert graph.get_revision(WITNESS).down_revision == "7be58bd22104"
    command.upgrade(config, parent)
    with psycopg.connect(url) as conn:
        conn.execute(
            "INSERT INTO users(id,username,password_hash) VALUES ('subject','user','fixture')"
        )
        thread = conn.execute(
            "INSERT INTO chat_threads(user_id,title) VALUES ('subject','fixture') RETURNING id"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id) "
            "SELECT 'req-'||n,'task-'||n,%s,'turn-'||n FROM generate_series(1,100) n",
            (thread,),
        )
        original = conn.execute(
            "SELECT to_jsonb(a) FROM chat_completion_attempts a ORDER BY request_id"
        ).fetchall()

    def verify(expected_heads):
        with psycopg.connect(url) as conn:
            assert {
                s[0] for s in conn.execute("SELECT version_num FROM alembic_version")
            } == expected_heads
            assert (
                conn.execute(
                    "SELECT to_jsonb(a)-'cancel_requested_at'-'recall_admitted_at' "
                    "FROM chat_completion_attempts a ORDER BY request_id"
                ).fetchall()
                == original
            )
            assert conn.execute(
                "SELECT indisvalid AND indisready FROM pg_index "
                "WHERE indexrelid='ix_chat_completion_attempts_recall_witness'::regclass"
            ).fetchone() == (True,)
            assert conn.execute(
                "SELECT to_regclass('structured_snapshots') IS NOT NULL"
            ).fetchone() == (True,)
            columns = conn.execute(
                "SELECT column_name,data_type,is_nullable FROM information_schema.columns "
                "WHERE table_schema='public' AND table_name='chat_completion_attempts' "
                "AND column_name=ANY(%s)",
                (list(CONTROLS),),
            ).fetchall()
            if ADMISSION in expected_heads:
                assert set(columns) == {
                    (name, "timestamp with time zone", "YES") for name in CONTROLS
                }
                for name in CONTROLS:
                    col = ChatCompletionAttempt.__table__.c[name]
                    assert (
                        col.nullable
                        and isinstance(col.type, DateTime)
                        and col.type.timezone
                    )
                assert conn.execute(
                    "SELECT count(*) FROM chat_completion_attempts WHERE "
                    "cancel_requested_at IS NOT NULL OR recall_admitted_at IS NOT NULL"
                ).fetchone() == (0,)
            else:
                assert not columns

    command.upgrade(config, "head")
    verify({ADMISSION})
    command.downgrade(config, MAIN)
    verify({MAIN, WITNESS})
    command.upgrade(config, "head")
    verify({ADMISSION})

    # Control facts are monotonic, including across refused downgrade.
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "UPDATE chat_completion_attempts SET cancel_requested_at=now() WHERE request_id='req-1'"
        )
        with pytest.raises(RuntimeError, match="Cannot discard"):
            command.downgrade(config, MAIN)
        assert conn.execute("SELECT version_num FROM alembic_version").fetchall() == [
            (ADMISSION,)
        ]
        with pytest.raises(psycopg.errors.RaiseException, match="monotonic"):
            conn.execute(
                "UPDATE chat_completion_attempts SET cancel_requested_at=NULL WHERE request_id='req-1'"
            )
        assert conn.execute(
            "SELECT cancel_requested_at IS NOT NULL AND terminal_event_type IS NULL "
            "FROM chat_completion_attempts WHERE request_id='req-1'"
        ).fetchone() == (True,)
