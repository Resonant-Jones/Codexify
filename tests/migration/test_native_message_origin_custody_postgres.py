"""Disposable PostgreSQL proof of the native-message custody revision."""

import json
import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from psycopg.types.json import Jsonb
from sqlalchemy import create_engine, text

from guardian.core.db import (
    MERGE_MESSAGE_METADATA_SQL,
    GuardianDB,
    mark_chat_completion_attempt_accepted,
    record_chat_completion_attempt_success,
)
from guardian.core.pgdb import PgDB
from guardian.db.models import ChatMessage
from tests.services.test_memory_vault_read_projection import (
    _create_disposable_database,
    _drop_database,
)

PARENT = "e4b7c2d9a601"
REVISION = "f6d9b2c4a701"
PRESENTATION_POLICY = "57d4c1a98e26"
INACTIVE_VOICE_BUDGET = "1b6c8d9e2f40"
ACCOUNT = "native-custody@example.invalid"
OTHER = "other-native-custody@example.invalid"
FIXTURE = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "docs/architecture/fixtures/history-message-provenance.v1.json"
    ).read_text()
)
ASSERTED_AT = datetime.fromisoformat("2026-11-01T22:00:00+00:00")
ASSERTION = {
    "message_origin": {
        "origin_system": "codexify",
        "version": 1,
        "asserted_at": ASSERTED_AT.isoformat(),
    }
}


@pytest.fixture
def database(monkeypatch):
    admin = os.environ.get("TEST_DATABASE_URL")
    if not admin:
        pytest.skip("TEST_DATABASE_URL is required for disposable PostgreSQL proof")
    name = "native_origin_custody_" + uuid4().hex
    url = _create_disposable_database(admin, name)
    migration_url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    monkeypatch.setenv("DATABASE_URL", migration_url)
    monkeypatch.setenv("GUARDIAN_DATABASE_URL", migration_url)
    config = Config("backend/alembic.ini")
    config.set_main_option("sqlalchemy.url", migration_url)
    try:
        command.upgrade(config, PARENT)
        yield url, migration_url, config
    finally:
        _drop_database(admin, name)


@pytest.fixture
def database_with_current_orm(database):
    """Install independent schema branches required by the current ORM."""
    config = database[2]
    command.upgrade(config, PRESENTATION_POLICY)
    command.upgrade(config, INACTIVE_VOICE_BUDGET)
    return database


def seed_parent(url):
    with psycopg.connect(url) as conn:
        for account in (ACCOUNT, OTHER):
            conn.execute(
                "INSERT INTO users(id, username, password_hash) VALUES (%s,%s,'fixture')",
                (account, account),
            )
        (thread,) = conn.execute(
            "INSERT INTO chat_threads(user_id, title) VALUES (%s,'Source') RETURNING id",
            (ACCOUNT,),
        ).fetchone()
        (foreign_thread,) = conn.execute(
            "INSERT INTO chat_threads(user_id, title) VALUES (%s,'Other') RETURNING id",
            (OTHER,),
        ).fetchone()
        (legacy,) = conn.execute(
            "INSERT INTO chat_messages(thread_id,user_id,role,content,extra_meta) "
            "VALUES (%s,%s,'user','Same native-looking message',%s) RETURNING id",
            (thread, ACCOUNT, Jsonb(ASSERTION)),
        ).fetchone()
    return thread, foreign_thread, legacy


def read_message(url, message):
    with psycopg.connect(url) as conn:
        return conn.execute(
            "SELECT content, extra_meta, native_origin_custody FROM chat_messages WHERE id=%s",
            (message,),
        ).fetchone()


def test_upgrade_creation_immutability_and_downgrade(database_with_current_orm):
    url, migration_url, config = database_with_current_orm
    thread, other_thread, legacy = seed_parent(url)
    command.upgrade(config, REVISION)
    assert read_message(url, legacy) == ("Same native-looking message", ASSERTION, None)
    command.downgrade(config, f"{REVISION}@{PARENT}")
    command.upgrade(config, REVISION)

    # The current Guardian ORM checks the complete table inventory, including
    # structured content. Exercise it on the integrated schema.
    command.upgrade(config, "head")
    pg = PgDB(url)
    orm = GuardianDB(migration_url)
    try:
        native_message = pg.create_native_user_message(
            thread,
            "user",
            "Same native-looking message",
            user_id=ACCOUNT,
            asserted_at=ASSERTED_AT,
        )
        orm_message = orm.create_native_user_message(
            thread,
            "user",
            "Other adapter",
            user_id=ACCOUNT,
            asserted_at=ASSERTED_AT,
        )
        assert read_message(url, native_message) == (
            "Same native-looking message",
            ASSERTION,
            "native_user_v1",
        )
        assert read_message(url, orm_message)[1:] == (ASSERTION, "native_user_v1")
        cases = {fixture["id"]: fixture for fixture in FIXTURE["fixtures"]}
        assert cases["P01"]["expected_origin_classification"] == "native"
        assert cases["N04"]["expected_origin_classification"] == "unknown"
        assert read_message(url, legacy)[:2] == read_message(url, native_message)[:2]
        assert read_message(url, legacy)[2] is None

        generic = pg.create_message(
            thread, "user", "Imported", extra_meta={"origin": "chatgpt_import"}
        )
        assert read_message(url, generic)[1:] == ({"origin": "chatgpt_import"}, None)
        for adapter in (pg, orm):
            with pytest.raises(ValueError, match="custody"):
                adapter.create_message(
                    thread,
                    "user",
                    "claim",
                    extra_meta={"native_origin_custody": "native_user_v1"},
                )
            with pytest.raises(ValueError, match="own|account"):
                adapter.create_native_user_message(
                    thread, "user", "foreign", user_id=OTHER
                )
            with pytest.raises(ValueError, match="ordinary user"):
                adapter.create_native_user_message(
                    thread, "assistant", "role", user_id=ACCOUNT
                )
            with pytest.raises(ValueError, match="source lineage"):
                adapter.create_native_user_message(
                    thread,
                    "user",
                    "lineage",
                    user_id=ACCOUNT,
                    extra_meta={"era": "legacy"},
                )

        transitions = [
            (legacy, "native_origin_custody", "native_user_v1"),
            (native_message, "native_origin_custody", None),
            (native_message, "native_origin_custody", "native_assistant_attempt_v1"),
            (native_message, "id", native_message + 1000),
            (native_message, "thread_id", other_thread),
            (native_message, "user_id", OTHER),
            (native_message, "role", "assistant"),
            (native_message, "extra_meta", Jsonb({})),
        ]
        for message, column, value in transitions:
            with (
                pytest.raises(psycopg.errors.CheckViolation, match="immutable"),
                psycopg.connect(url) as conn,
            ):
                conn.execute(
                    sql.SQL("UPDATE chat_messages SET {}=%s WHERE id=%s").format(
                        sql.Identifier(column)
                    ),
                    (value, message),
                )

        with psycopg.connect(url) as conn:
            conn.execute(
                MERGE_MESSAGE_METADATA_SQL,
                (
                    json.dumps(
                        {
                            "embedding_status": "ready",
                            "ordinary": {"native_origin_custody": "discussion"},
                        }
                    ),
                    thread,
                    native_message,
                ),
            )
            conn.execute(
                "UPDATE chat_messages SET content='edited' WHERE id=%s",
                (native_message,),
            )
        assert read_message(url, native_message)[0] == "edited"
        assert read_message(url, native_message)[1]["embedding_status"] == "ready"
        # Return to the exact historical branches before testing the custody
        # guard. The voice merge also joined the independent import lineage.
        command.downgrade(config, REVISION)
        command.downgrade(config, INACTIVE_VOICE_BUDGET)
        assert read_message(url, orm_message)[1:] == (ASSERTION, "native_user_v1")
        with pytest.raises(
            Exception, match="Cannot remove existing native message origin custody"
        ):
            command.downgrade(config, f"{REVISION}@{PARENT}")
        assert read_message(url, native_message)[2] == "native_user_v1"
        with psycopg.connect(url) as conn:
            installed = conn.execute("SELECT version_num FROM alembic_version")
            assert {revision for (revision,) in installed} == {
                INACTIVE_VOICE_BUDGET,
                PRESENTATION_POLICY,
                REVISION,
            }
            conn.execute(
                "DELETE FROM chat_messages WHERE id=ANY(%s)",
                ([native_message, orm_message],),
            )
        assert read_message(url, native_message) is None
        command.downgrade(config, f"{REVISION}@{PARENT}")
        with psycopg.connect(url) as conn:
            installed = conn.execute("SELECT version_num FROM alembic_version")
            assert {revision for (revision,) in installed} == {
                INACTIVE_VOICE_BUDGET,
                PRESENTATION_POLICY,
            }
    finally:
        pg._sa_engine.dispose()
        orm.engine.dispose()


@pytest.mark.parametrize(
    ("role", "custody", "origin"),
    [
        ("user", "unsupported", ASSERTION),
        ("assistant", "native_user_v1", ASSERTION),
        ("user", "native_assistant_attempt_v1", ASSERTION),
        ("user", "native_user_v1", {}),
        ("user", "native_user_v1", {"message_origin": None}),
        ("user", "native_user_v1", {"message_origin": []}),
        (
            "user",
            "native_user_v1",
            {"message_origin": {"version": 1, "origin_system": "codexify"}},
        ),
        (
            "user",
            "native_user_v1",
            {
                "message_origin": {
                    "version": None,
                    "origin_system": "codexify",
                    "asserted_at": ASSERTED_AT.isoformat(),
                }
            },
        ),
        (
            "user",
            "native_user_v1",
            {
                "message_origin": {
                    "version": True,
                    "origin_system": "codexify",
                    "asserted_at": ASSERTED_AT.isoformat(),
                }
            },
        ),
        (
            "user",
            "native_user_v1",
            {
                "message_origin": {
                    "version": "1",
                    "origin_system": "codexify",
                    "asserted_at": ASSERTED_AT.isoformat(),
                }
            },
        ),
        (
            "user",
            "native_user_v1",
            {
                "message_origin": {
                    "version": 1,
                    "origin_system": "chatgpt",
                    "asserted_at": ASSERTED_AT.isoformat(),
                }
            },
        ),
        (
            "user",
            "native_user_v1",
            {
                "message_origin": {
                    "version": 1,
                    "origin_system": "codexify",
                    "asserted_at": "2026-11-01T22:00:00",
                }
            },
        ),
        (
            "user",
            "native_user_v1",
            {
                "message_origin": {
                    "version": 1,
                    "origin_system": "codexify",
                    "asserted_at": "2026-02-31T22:00:00+00:00",
                }
            },
        ),
    ],
)
def test_witness_shape_denies(role, custody, origin, database):
    url, _, config = database
    thread, _, _ = seed_parent(url)
    command.upgrade(config, REVISION)
    with (
        pytest.raises(
            (psycopg.errors.CheckViolation, psycopg.errors.DatetimeFieldOverflow)
        ),
        psycopg.connect(url) as conn,
    ):
        conn.execute(
            "INSERT INTO chat_messages(thread_id,user_id,role,content,extra_meta,native_origin_custody) "
            "VALUES (%s,%s,%s,'bad fixture',%s,%s)",
            (thread, ACCOUNT, role, Jsonb(origin), custody),
        )


def test_assistant_requires_acceptance_and_never_upgrades_a_legacy_retry(database):
    url, _, config = database
    thread, _, _ = seed_parent(url)
    command.upgrade(config, REVISION)
    repo = PgDB(url)
    args = {
        "thread_id": thread,
        "content": "assistant",
        "request_id": "request",
        "backend_task_id": "task",
        "turn_id": "turn",
        "user_id": ACCOUNT,
    }
    try:
        with psycopg.connect(url) as conn:
            conn.execute(
                "INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id,accepted_account_id) "
                "VALUES ('request','task',%s,'turn',%s)",
                (thread, ACCOUNT),
            )
        with pytest.raises(ValueError, match="durable acceptance"):
            repo.create_assistant_message_for_completion_attempt(**args)
        with psycopg.connect(url) as conn:
            assert conn.execute(
                "SELECT completed_message_id FROM chat_completion_attempts"
            ).fetchone() == (None,)
            assert conn.execute(
                "SELECT count(*) FROM chat_messages WHERE role='assistant'"
            ).fetchone() == (0,)
        mark_chat_completion_attempt_accepted(repo, backend_task_id="task")
        message, linked = repo.create_assistant_message_for_completion_attempt(**args)
        assert linked
        original = read_message(url, message)
        assert original[2] == "native_assistant_attempt_v1"
        assert repo.create_assistant_message_for_completion_attempt(
            **{**args, "content": "retry"}
        ) == (message, True)
        assert read_message(url, message) == original

        legacy = repo.create_message(thread, "assistant", "legacy")
        with psycopg.connect(url) as conn:
            conn.execute(
                "INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id,accepted_at,completed_message_id) "
                "VALUES ('old-request','old-task',%s,'turn',now(),%s)",
                (thread, legacy),
            )
        assert repo.create_assistant_message_for_completion_attempt(
            **{**args, "request_id": "old-request", "backend_task_id": "old-task"}
        ) == (legacy, True)
        assert read_message(url, legacy) == ("legacy", {}, None)
    finally:
        repo._sa_engine.dispose()


@pytest.mark.parametrize(
    "change",
    [None, "replacement", "witness", "contradiction", "import", "thread", "project"],
)
def test_reader_screens_canonical_custody_before_fetching_excerpts(
    database_with_current_orm, monkeypatch, change
):
    from guardian.core import account_history_recall as recall
    from guardian.core.dependencies import RequestUserScope
    from guardian.workers.chat_embedding_worker import _update_embedding_status

    url, migration_url, config = database_with_current_orm
    thread, other_thread, legacy = seed_parent(url)
    command.upgrade(config, REVISION)
    command.upgrade(config, "head")
    pg = PgDB(url)
    orm = GuardianDB(migration_url)
    try:
        project = pg.create_project("Custody history", user_id=ACCOUNT)
        with pg._connect() as conn:
            conn.execute(
                "UPDATE chat_threads SET project_id=%s WHERE id=%s", (project, thread)
            )
        native = pg.create_native_user_message(
            thread,
            "user",
            "Same native-looking message",
            user_id=ACCOUNT,
            asserted_at=ASSERTED_AT,
        )
        _update_embedding_status(
            orm,
            native,
            status="ready",
            error=None,
            started_at=ASSERTED_AT,
            completed_at=ASSERTED_AT,
        )
        exact = pg.create_message(thread, "assistant", "native-looking exact assistant")
        duplicate = pg.create_message(
            thread, "assistant", "native-looking contradictory assistant"
        )
        wrong_thread = pg.create_message(
            thread, "assistant", "native-looking wrong thread"
        )
        imported = pg.create_message(
            thread,
            "user",
            "native-looking imported",
            extra_meta={"origin": "chatgpt_import", "source_message_id": "imported-1"},
        )
        conflicting = pg.create_native_user_message(
            thread, "user", "native-looking conflicting origin", user_id=ACCOUNT
        )
        with psycopg.connect(url) as conn:
            conn.execute(
                "UPDATE chat_messages SET extra_meta=extra_meta || %s WHERE id=%s",
                (
                    Jsonb({"origin": "chatgpt_import", "source_message_id": "mixed"}),
                    conflicting,
                ),
            )
            for suffix, target, attempt_thread in (
                ("exact", exact, thread),
                ("first", duplicate, thread),
                ("second", duplicate, thread),
                ("foreign", wrong_thread, other_thread),
            ):
                conn.execute(
                    "INSERT INTO chat_completion_attempts(request_id,backend_task_id,turn_id,thread_id,accepted_at,completed_message_id) "
                    "VALUES (%s,%s,%s,%s,now(),%s)",
                    (
                        f"request-{suffix}",
                        f"task-{suffix}",
                        f"turn-{suffix}",
                        attempt_thread,
                        target,
                    ),
                )
            (internal,) = conn.execute(
                "INSERT INTO chat_messages(thread_id,user_id,role,content,kind,extra_meta,native_origin_custody) "
                "VALUES (%s,%s,'assistant','native-looking internal','coding_result',%s,'native_assistant_attempt_v1') RETURNING id",
                (thread, ACCOUNT, Jsonb(ASSERTION)),
            ).fetchone()
        foreign = pg.create_message(
            thread, "user", "native-looking other account", user_id=OTHER
        )
        fetch = recall._select_message_excerpts
        returned_ids = set()
        screened_ids = set()

        def observe(session, **kwargs):
            screened_ids.update(row["message_id"] for row in kwargs["candidates"])
            assert session.execute(text("SHOW transaction_isolation")).scalar_one() == (
                "read committed"
            )
            # Commit on a different connection after screening and before the
            # content-bearing statement. No timing-dependent sleep is needed.
            with psycopg.connect(url) as conn:
                if change == "replacement":
                    conn.execute("DELETE FROM chat_messages WHERE id=%s", (native,))
                    conn.execute(
                        "INSERT INTO chat_messages(id,thread_id,user_id,role,content) "
                        "VALUES (%s,%s,%s,'user','native-looking replacement')",
                        (native, thread, ACCOUNT),
                    )
                elif change == "witness":
                    conn.execute(
                        "DELETE FROM chat_completion_attempts WHERE request_id='request-exact'"
                    )
                elif change == "contradiction":
                    conn.execute(
                        "INSERT INTO chat_completion_attempts"
                        "(request_id,backend_task_id,turn_id,thread_id,accepted_at,completed_message_id) "
                        "VALUES ('new-request','new-task','new-turn',%s,now(),%s)",
                        (thread, exact),
                    )
                elif change == "import":
                    conn.execute(
                        "UPDATE chat_messages SET extra_meta=extra_meta || %s WHERE id=%s",
                        (
                            Jsonb(
                                {
                                    "origin": "chatgpt_import",
                                    "source_message_id": "changed",
                                }
                            ),
                            native,
                        ),
                    )
                elif change == "thread":
                    conn.execute(
                        "UPDATE chat_threads SET modeling_excluded=true WHERE id=%s",
                        (thread,),
                    )
                elif change == "project":
                    conn.execute(
                        "UPDATE projects SET user_id=%s WHERE id=%s", (OTHER, project)
                    )
            rows = fetch(session, **kwargs)
            returned_ids.update(rows)
            return rows

        monkeypatch.setattr(recall, "_select_message_excerpts", observe)

        def search():
            with pg._sa_session() as session:
                return recall.search_account_history(
                    session,
                    principal=RequestUserScope(user_id=ACCOUNT, account_id=ACCOUNT),
                    project_id=project,
                    query="native-looking",
                )

        if change:
            with pytest.raises(
                recall.AccountHistoryRecallUnavailable, match="Screened history changed"
            ):
                search()
            if change in {"replacement", "import"}:
                assert returned_ids == {exact}
            elif change in {"witness", "contradiction"}:
                assert returned_ids == {native}
            else:
                assert returned_ids == set()
        else:
            result = search()
            assert returned_ids == {native, exact}, (screened_ids, result.coverage)
            assert {excerpt.message_id for excerpt in result.excerpts} == {
                native,
                exact,
            }
            assert result.coverage.excluded_imported_messages == 1
            assert result.coverage.excluded_conflicting_messages == 1
            assert result.coverage.excluded_unknown_messages == 3
            assert "Same native-looking message" not in str(result.coverage)
        assert screened_ids == {native, exact}
        assert screened_ids.isdisjoint(
            {legacy, imported, duplicate, wrong_thread, internal, foreign, conflicting}
        )
    finally:
        pg._sa_engine.dispose()
        orm.engine.dispose()


def test_orm_created_table_installs_postgres_custody_guards(database):
    url, migration_url, _ = database
    thread, _, _ = seed_parent(url)
    engine = create_engine(migration_url)
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE SCHEMA orm_bootstrap"))
            conn.execute(text("SET LOCAL search_path TO orm_bootstrap, public"))
            ChatMessage.__table__.create(conn)
        with psycopg.connect(url) as conn:
            (witnessed,) = conn.execute(
                "INSERT INTO orm_bootstrap.chat_messages "
                "(thread_id,user_id,role,content,extra_meta,native_origin_custody) "
                "VALUES (%s,%s,'user','model-created table',%s,'native_user_v1') RETURNING id",
                (thread, ACCOUNT, Jsonb(ASSERTION)),
            ).fetchone()
        with (
            pytest.raises(psycopg.errors.CheckViolation, match="immutable"),
            psycopg.connect(url) as conn,
        ):
            conn.execute(
                "UPDATE orm_bootstrap.chat_messages SET native_origin_custody=NULL WHERE id=%s",
                (witnessed,),
            )
        with pytest.raises(psycopg.errors.CheckViolation), psycopg.connect(url) as conn:
            conn.execute(
                "INSERT INTO orm_bootstrap.chat_messages "
                "(thread_id,user_id,role,content,native_origin_custody) "
                "VALUES (%s,%s,'user','missing assertion','native_user_v1')",
                (thread, ACCOUNT),
            )
    finally:
        engine.dispose()


def test_replay_and_restore_cannot_rebind_legacy_assistant_evidence(database):
    url, _, config = database
    thread, _, _ = seed_parent(url)
    command.upgrade(config, REVISION)
    pg = PgDB(url)
    try:
        generic = pg.create_message(
            thread, "assistant", "Unbound assistant", extra_meta={"turn_id": "turn"}
        )
        with psycopg.connect(url) as conn:
            conn.execute(
                "INSERT INTO chat_completion_attempts"
                "(request_id,backend_task_id,thread_id,turn_id,accepted_at) "
                "VALUES ('request','task',%s,'turn',now())",
                (thread,),
            )
        identity = {
            "request_id": "request",
            "backend_task_id": "task",
            "thread_id": thread,
            "turn_id": "turn",
        }
        assert not record_chat_completion_attempt_success(
            pg, **identity, assistant_message_id=generic, require_existing_binding=True
        )
        message, linked = pg.create_assistant_message_for_completion_attempt(
            **identity, content="Accepted result", user_id=ACCOUNT
        )
        assert linked and message != generic
        assert record_chat_completion_attempt_success(
            pg, **identity, assistant_message_id=message, require_existing_binding=True
        )
        pg.delete_message(thread, message)
        assert read_message(url, message) is None
        with psycopg.connect(url) as conn:
            assert conn.execute(
                "SELECT completed_message_id FROM chat_completion_attempts WHERE request_id = 'request'"
            ).fetchone() == (None,)
        pg.restore_account_export_chat_messages(
            [
                {
                    "id": message,
                    "thread_id": thread,
                    "user_id": ACCOUNT,
                    "role": "assistant",
                    "content": "Unproven replacement",
                    "kind": "chat",
                    "extra_meta": {},
                    "event_at": ASSERTED_AT,
                    "created_at": ASSERTED_AT,
                }
            ],
            target_user_id=ACCOUNT,
        )
        assert read_message(url, message) == ("Unproven replacement", {}, None)
        assert not record_chat_completion_attempt_success(
            pg, **identity, assistant_message_id=message, require_existing_binding=True
        )
    finally:
        pg._sa_engine.dispose()
