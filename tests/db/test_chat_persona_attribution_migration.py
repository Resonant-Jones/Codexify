"""G01A proof on random Alembic-migrated PostgreSQL databases."""

# Imported pytest fixtures are injected by name.
# ruff: noqa: F811

import json
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict
from threading import Event
from unittest.mock import Mock

import pytest
import sqlalchemy as sa
from alembic import command

from guardian.core import chat_completion_service as service
from guardian.core.db import (
    create_chat_completion_attempt,
    get_chat_completion_attempt_by_task_id,
    list_chat_completion_attempts_for_thread,
    mark_chat_completion_attempt_accepted,
)
from guardian.core.dependencies import RequestUserScope
from guardian.core.persona_subjects import PersonaSubjectResolutionError
from guardian.core.pgdb import PgDB
from guardian.db.migrations.versions import (
    f2a6b1c9d704_accepted_chat_persona_attribution as migration,
)
from guardian.db.models import ChatCompletionAttempt
from guardian.tasks.types import PersonaSelectionSnapshot
from tests.core.test_chat_completion_attempt_persistence import (
    _task,
    acceptance,  # noqa: F401
)
from tests.db.test_chat_completion_attempt_migration import (
    disposable_database,  # noqa: F401
)

pytestmark = pytest.mark.integration
SELECTED = PersonaSelectionSnapshot("profile-a", 1)


def sql(connection, statement, **params):
    return connection.execute(sa.text(statement), params)


@pytest.fixture
def migrated(disposable_database):
    config, url = disposable_database
    command.upgrade(config, migration.down_revision)
    repo = PgDB(url.render_as_string(hide_password=False))
    with repo._sa_engine.begin() as conn:
        sql(
            conn,
            """
            INSERT INTO users (id, username, password_hash, role)
            VALUES ('private-owner', 'owner', 'fixture', 'guest'), ('other', 'other', 'fixture', 'guest')
        """,
        )
        sql(
            conn,
            """
            INSERT INTO persona_profiles (id, name, system_prompt, current_revision)
            VALUES ('profile-a', 'Fixture', 'Synthetic', 1)
        """,
        )
        sql(
            conn,
            """
            INSERT INTO persona_profile_revisions (profile_id, revision, api_version, manifest_json)
            VALUES ('profile-a', 1, 'v1', '{}')
        """,
        )
        sql(
            conn,
            """
            INSERT INTO persona_profile_bindings (profile_id, owner_account_id)
            VALUES ('profile-a', 'private-owner')
        """,
        )
        threads = (
            sql(
                conn,
                """
            INSERT INTO chat_threads (user_id, title, active_profile_id, active_profile_revision)
            VALUES ('private-owner','One','profile-a',1), ('private-owner','Two','profile-a',1)
            RETURNING id
        """,
            )
            .scalars()
            .all()
        )
        sql(
            conn,
            """
            INSERT INTO chat_completion_attempts (request_id, backend_task_id, thread_id, turn_id)
            VALUES ('legacy','legacy',:thread,'legacy')
        """,
            thread=threads[0],
        )
    command.upgrade(config, "head")
    try:
        yield config, repo, threads
    finally:
        repo._sa_engine.dispose()


def admit(repo, thread, name, selection=SELECTED, account="private-owner"):
    create_chat_completion_attempt(
        repo,
        request_id=name,
        backend_task_id=name,
        thread_id=thread,
        turn_id=name,
        accepted_account_id=account,
        persona_selection_snapshot=selection,
    )


def test_upgrade_legacy_and_loss_guard(migrated):
    config, repo, (thread, _) = migrated
    command.upgrade(config, "head")
    legacy = get_chat_completion_attempt_by_task_id(repo, "legacy")
    assert legacy["thread_id"] == thread
    assert legacy["accepted_persona_attribution"] is None
    with repo._sa_engine.connect() as conn:
        assert sql(
            conn,
            "SELECT accepted_persona_attribution IS NULL FROM chat_completion_attempts WHERE request_id='legacy'",
        ).scalar_one()
    command.downgrade(config, migration.down_revision)
    command.upgrade(config, "head")
    for name, selection, account in [
        ("none", PersonaSelectionSnapshot(None, None), "private-owner"),
        ("compat", PersonaSelectionSnapshot("compat", None), "private-owner"),
        ("unbound", SELECTED, None),
    ]:
        admit(repo, thread, name, selection, account)
        record = get_chat_completion_attempt_by_task_id(repo, name)[
            "accepted_persona_attribution"
        ]
        assert record == {
            "version": 1,
            **asdict(selection),
            "persona_subject_id": None,
            "binding_id": None,
        }
    with pytest.raises(sa.exc.IntegrityError, match="Downgrade refused"):
        command.downgrade(config, migration.down_revision)
    with repo._sa_engine.connect() as conn:
        assert (
            sql(
                conn,
                "SELECT count(*) FROM persona_subjects WHERE user_id='private-owner'",
            ).scalar_one()
            == 0
        )
        assert (
            sql(conn, "SELECT count(*) FROM chat_completion_attempts").scalar_one() == 4
        )


@pytest.fixture
def admission_database(migrated, acceptance, monkeypatch):
    _, repo, (thread, _) = migrated
    monkeypatch.setattr(service.dependencies, "chatlog_db", repo)
    monkeypatch.setattr(
        service, "create_chat_completion_attempt", create_chat_completion_attempt
    )
    monkeypatch.setattr(
        service,
        "mark_chat_completion_attempt_accepted",
        mark_chat_completion_attempt_accepted,
    )
    return repo, thread


def test_owned_admission_and_fresh_readback(admission_database, monkeypatch):
    repo, thread = admission_database
    task = _task("ordinary", thread)
    observed = {}

    def publish(queued, _queue):
        attempt = get_chat_completion_attempt_by_task_id(PgDB(repo.dsn), queued.task_id)
        assert attempt["accepted_at"] is None
        observed.update(attempt["accepted_persona_attribution"])
        assert asdict(queued.persona_selection_snapshot) == asdict(SELECTED)
        assert {key: observed[key] for key in asdict(SELECTED)} == asdict(SELECTED)
        assert observed["binding_id"] and observed["persona_subject_id"]

    monkeypatch.setattr(service, "enqueue", publish)
    scope = RequestUserScope(user_id=task.user_id, account_id=task.user_id)
    assert service.enqueue_chat_completion(
        task, thread_id=thread, turn_id="ordinary", account_acceptance_scope=scope
    ).queue_accepted
    with repo._sa_engine.begin() as conn:
        binding = sql(
            conn,
            """
            SELECT ref_kind, ref_id, source_account_id, subject_user_id, persona_subject_id, valid_from, valid_until
            FROM persona_subject_bindings WHERE binding_id=:id
        """,
            id=observed["binding_id"],
        ).one()
        assert tuple(binding[:5]) == (
            "persona_profile",
            "profile-a",
            "private-owner",
            "private-owner",
            observed["persona_subject_id"],
        )
        sql(
            conn,
            """
            INSERT INTO persona_profile_revisions (profile_id, revision, api_version, manifest_json)
            VALUES ('profile-a', 2, 'v1', '{}')
        """,
        )
        sql(conn, "UPDATE persona_profiles SET current_revision=2 WHERE id='profile-a'")
        sql(
            conn,
            "UPDATE chat_threads SET active_profile_revision=2 WHERE id=:id",
            id=thread,
        )
    fresh = PgDB(repo.dsn)
    attempt = get_chat_completion_attempt_by_task_id(fresh, task.task_id)
    assert binding.valid_from <= attempt["created_at"] and binding.valid_until is None
    assert attempt["accepted_at"] is not None
    assert attempt["accepted_persona_attribution"] == observed
    listed = {
        row["request_id"]: row
        for row in list_chat_completion_attempts_for_thread(fresh, thread)
    }
    assert listed[task.request_id]["accepted_persona_attribution"] == observed
    assert listed["legacy"]["accepted_persona_attribution"] is None

    # Admission of an already captured r1 still validates r1 after the registry
    # and thread both point to r2.
    admit(fresh, thread, "older-revision")
    assert (
        get_chat_completion_attempt_by_task_id(fresh, "older-revision")[
            "accepted_persona_attribution"
        ]
        == observed
    )

    with repo._sa_engine.begin() as conn:
        sql(conn, "DELETE FROM persona_profile_bindings WHERE profile_id='profile-a'")
    publish_again = Mock()
    monkeypatch.setattr(service, "enqueue", publish_again)
    with pytest.raises(service.ChatCompletionEnqueueError) as failure:
        service.enqueue_chat_completion(
            _task("ordinary", thread),
            thread_id=thread,
            turn_id="refused",
            request_id="refused",
            account_acceptance_scope=scope,
        )
    assert failure.value.reason == "attempt_persistence_unavailable"
    assert failure.value.cause_class == "PersonaSubjectResolutionError"
    publish_again.assert_not_called()
    assert all(
        row["request_id"] != "refused"
        for row in list_chat_completion_attempts_for_thread(fresh, thread)
    )


def test_hosted_and_accountless_admission_persist_selection_only(
    admission_database, monkeypatch
):
    repo, thread = admission_database
    monkeypatch.setattr(service, "enqueue", Mock())
    for kind in ("owner", "guest", "ordinary"):
        task = _task(kind, thread)
        task.user_id = "private-owner"
        assert service.enqueue_chat_completion(
            task, thread_id=thread, turn_id=f"turn-{kind}"
        ).queue_accepted
        with repo._sa_engine.connect() as conn:
            row = sql(
                conn,
                """
                SELECT accepted_account_id, accepted_persona_attribution
                FROM chat_completion_attempts WHERE backend_task_id=:id
            """,
                id=task.task_id,
            ).one()
            assert row.accepted_account_id is None
            assert row.accepted_persona_attribution == {
                "version": 1,
                **asdict(SELECTED),
                "persona_subject_id": None,
                "binding_id": None,
            }
            assert (
                sql(
                    conn,
                    "SELECT count(*) FROM persona_subject_bindings WHERE ref_id='profile-a'",
                ).scalar_one()
                == 0
            )


def test_first_use_serializes_on_user_across_threads(migrated, monkeypatch):
    _, first, (thread_a, thread_b) = migrated
    second = PgDB(first.dsn)
    held, release, started = Event(), Event(), Event()
    pids = {}
    for name, repo in (("first", first), ("second", second)):
        original = repo._sa_session

        @contextmanager
        def observe(original=original, name=name):
            with original() as session:
                pids[name] = session.scalar(sa.text("SELECT pg_backend_pid()"))
                if name == "second":
                    started.set()
                yield session
                if name == "first":
                    session.flush()
                    held.set()
                    assert release.wait(15)

        monkeypatch.setattr(repo, "_sa_session", observe)

    with ThreadPoolExecutor(max_workers=2) as pool:
        leading = pool.submit(admit, first, thread_a, "first")
        try:
            assert held.wait(10)
            trailing = pool.submit(admit, second, thread_b, "second")
            assert started.wait(10)
            assert pids["first"] != pids["second"]
            with first._sa_engine.connect() as observer:
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    blocked = sql(
                        observer,
                        """
                        SELECT :leader = ANY(pg_blocking_pids(pid)) FROM pg_stat_activity
                        WHERE pid=:waiter AND query LIKE '%users%' AND query LIKE '%FOR UPDATE%'
                    """,
                        leader=pids["first"],
                        waiter=pids["second"],
                    ).scalar_one_or_none()
                    if blocked:
                        break
                    observer.rollback()
                    time.sleep(0.02)
                assert (
                    blocked
                ), "second admission never waited for the canonical User lock"
        finally:
            release.set()
        leading.result(timeout=10)
        trailing.result(timeout=10)
    fresh = PgDB(first.dsn)
    a, b = [
        get_chat_completion_attempt_by_task_id(fresh, name)
        for name in ("first", "second")
    ]
    assert (a["thread_id"], b["thread_id"]) == (thread_a, thread_b)
    assert a["request_id"] != b["request_id"]
    evidence = a["accepted_persona_attribution"]
    assert evidence == b["accepted_persona_attribution"]
    with fresh._sa_engine.connect() as conn:
        assert (
            sql(
                conn,
                "SELECT count(*) FROM persona_subjects WHERE user_id='private-owner'",
            ).scalar_one()
            == 1
        )
        sole_binding = sql(
            conn,
            "SELECT persona_subject_id, binding_id FROM persona_subject_bindings WHERE ref_id='profile-a'",
        ).one()
        assert tuple(sole_binding) == (
            evidence["persona_subject_id"],
            evidence["binding_id"],
        )


def test_resolution_refuses_missing_foreign_and_contradictory_evidence(migrated):
    _, repo, (thread, _) = migrated
    with pytest.raises(PersonaSubjectResolutionError):
        admit(repo, thread, "absent-revision", PersonaSelectionSnapshot("profile-a", 2))
    with pytest.raises(PersonaSubjectResolutionError):
        admit(repo, thread, "absent-profile", PersonaSelectionSnapshot("absent", 1))

    with repo._sa_engine.begin() as conn:
        sql(
            conn,
            "UPDATE persona_profile_bindings SET owner_account_id='other' WHERE profile_id='profile-a'",
        )
    with pytest.raises(PersonaSubjectResolutionError):
        admit(repo, thread, "foreign-profile")
    with repo._sa_engine.begin() as conn:
        sql(
            conn,
            "UPDATE persona_profile_bindings SET owner_account_id='private-owner' WHERE profile_id='profile-a'",
        )
    # First-use subject creation rolls back with an unsuccessful attempt insert.
    with pytest.raises(sa.exc.IntegrityError):
        admit(repo, thread, "legacy")
    with repo._sa_engine.begin() as conn:
        assert (
            sql(
                conn,
                "SELECT count(*) FROM persona_subjects WHERE user_id='private-owner'",
            ).scalar_one()
            == 0
        )
        assert (
            sql(
                conn,
                "SELECT count(*) FROM persona_subject_bindings WHERE ref_id='profile-a'",
            ).scalar_one()
            == 0
        )
        sql(
            conn,
            """
            INSERT INTO persona_subjects (persona_subject_id,user_id) VALUES ('subject','private-owner')
        """,
        )
        sql(
            conn,
            """
            INSERT INTO persona_subject_bindings
                (binding_id,persona_subject_id,subject_user_id,source_account_id,ref_kind,ref_id,valid_from)
            VALUES ('binding','subject','private-owner','private-owner','persona_profile','profile-a',now()+interval '1 day')
        """,
        )
    with pytest.raises(PersonaSubjectResolutionError, match="at capture"):
        admit(repo, thread, "future-binding")
    with repo._sa_engine.begin() as conn:
        sql(
            conn,
            """
            UPDATE persona_subject_bindings SET valid_from=now()-interval '3 days', valid_until=now()-interval '2 days' WHERE binding_id='binding'
        """,
        )
    with pytest.raises(PersonaSubjectResolutionError, match="closed"):
        admit(repo, thread, "closed")
    with repo._sa_engine.begin() as conn:
        sql(
            conn,
            """
            INSERT INTO persona_subject_bindings
                (binding_id,persona_subject_id,subject_user_id,source_account_id,ref_kind,ref_id,valid_from)
            VALUES ('successor','subject','private-owner','private-owner','persona_profile','profile-a',now()-interval '1 day')
        """,
        )
    with pytest.raises(PersonaSubjectResolutionError, match="contiguous"):
        admit(repo, thread, "gap")
    with repo._sa_engine.connect() as conn:
        assert (
            sql(conn, "SELECT count(*) FROM chat_completion_attempts").scalar_one() == 1
        )


def test_native_shape_binding_integrity_and_immutability(migrated):
    _, repo, (thread, _) = migrated
    admit(repo, thread, "owned")
    record = get_chat_completion_attempt_by_task_id(repo, "owned")[
        "accepted_persona_attribution"
    ]
    unbound = {**record, "persona_subject_id": None, "binding_id": None}
    engine = repo._sa_engine
    shape = next(
        c
        for c in ChatCompletionAttempt.__table__.constraints
        if c.name == migration.CHECK
    )
    with engine.begin() as conn:
        # Compare PostgreSQL's parsed definitions for the ORM and the migrated table.
        conn.exec_driver_sql(
            "CREATE TEMP TABLE model_shape (accepted_account_id text, accepted_persona_attribution jsonb)"
        )
        conn.exec_driver_sql(
            f"ALTER TABLE model_shape ADD CONSTRAINT model_shape_check CHECK ({shape.sqltext})"
        )
        definitions = (
            sql(
                conn,
                """
            SELECT pg_get_constraintdef(oid) FROM pg_constraint
            WHERE conname IN (:name, 'model_shape_check')
        """,
                name=migration.CHECK,
            )
            .scalars()
            .all()
        )
        assert len(definitions) == 2 and definitions[0] == definitions[1]

    def reject_insert(payload, account="private-owner", capture="now()"):
        with pytest.raises(sa.exc.IntegrityError), engine.begin() as conn:
            sql(
                conn,
                f"""
                    INSERT INTO chat_completion_attempts
                        (request_id, backend_task_id, turn_id, thread_id, created_at, accepted_account_id, accepted_persona_attribution)
                    VALUES ('invalid','invalid','invalid',:thread,{capture},:account,CAST(:payload AS jsonb))
                """,
                thread=thread,
                account=account,
                payload=json.dumps(payload),
            )

    for invalid in (
        None,
        {},
        [],
        unbound,
        {**record, "version": 2},
        {**record, "extra": "ignored"},
        {**record, "persona_subject_id": None},
        {**record, "binding_id": None},
        {**record, "binding_id": "wrong"},
        {**record, "persona_subject_id": "wrong"},
        {**record, "profile_id": "another"},
        {**record, "profile_revision": 2},
    ):
        reject_insert(invalid)
    for invalid in (
        {k: v for k, v in unbound.items() if k != "binding_id"},
        {**unbound, "profile_id": None},
        {**unbound, "profile_id": " \t "},
        {**unbound, "version": "1"},
        {**unbound, "profile_revision": True},
        {**unbound, "profile_revision": -1},
        {**unbound, "profile_revision": 1.5},
    ):
        reject_insert(invalid, account=None)
    reject_insert(record, account="other")
    reject_insert(record, account=None)
    reject_insert(record, capture="now()-interval '1 day'")

    for assignment, target in [
        ("accepted_persona_attribution=NULL", "owned"),
        (
            "accepted_persona_attribution=accepted_persona_attribution || '{\"profile_revision\": 2}'::jsonb",
            "owned",
        ),
        ("created_at=created_at+interval '1 hour'", "owned"),
        (
            "accepted_persona_attribution=(SELECT accepted_persona_attribution FROM chat_completion_attempts WHERE request_id='owned')",
            "legacy",
        ),
    ]:
        with (
            pytest.raises(sa.exc.IntegrityError, match="immutable"),
            engine.begin() as conn,
        ):
            sql(
                conn,
                f"UPDATE chat_completion_attempts SET {assignment} WHERE request_id=:id",
                id=target,
            )
    with engine.begin() as conn:
        sql(
            conn,
            "UPDATE persona_subject_bindings SET ref_kind='persona' WHERE ref_id='profile-a'",
        )
    reject_insert(record)
    assert (
        get_chat_completion_attempt_by_task_id(repo, "owned")[
            "accepted_persona_attribution"
        ]
        == record
    )
