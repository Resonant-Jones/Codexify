"""Exercise both published migration lineages on disposable PostgreSQL."""

import pytest
from alembic import command
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from guardian.core.db import (
    create_chat_completion_attempt,
    mark_chat_completion_attempt_accepted,
)
from guardian.core.project_memory_policy import (
    read_project_memory_policy,
    write_project_memory_policy,
)
from tests.migration import test_project_memory_policy_postgres
from tests.migration.test_native_message_origin_custody_postgres import (
    ACCOUNT,
    ASSERTED_AT,
    seed_parent,
)
from tests.migration.test_project_memory_policy_postgres import (
    _add_project,
    _legacy_envelope,
    _policy_tuple,
    _scope,
)

policy_database = test_project_memory_policy_postgres.policy_database

COMMON = "e4b7c2d9a601"
POLICY = "8db7efa11401"
NATIVE = "f6d9b2c4a701"
MERGE = "b70a1d9e2c64"

POLICY_BASELINE = ("global", 1, 1, None)
POLICY_HISTORY = ("global", 1, 3, 2)
UNRESOLVED = (None, None, None, None)


def _heads(engine):
    with engine.connect() as conn:
        return set(MigrationContext.configure(conn).get_current_heads())


def _seed_message_and_projects(engine):
    # seed_parent creates the accounts and a legacy assertion with NULL custody.
    thread, _, legacy = seed_parent(
        str(engine.url).replace("postgresql+psycopg://", "postgresql://", 1)
    )
    with engine.begin() as conn:
        owned = _add_project(conn, ACCOUNT, "Proven")
        unresolved = _add_project(conn, "local", "Legacy")
        conflict = _add_project(
            conn, ACCOUNT, "Conflict", description=_legacy_envelope("other")
        )
    return thread, legacy, (owned, unresolved, conflict)


def _write_policy_history(repo, project):
    scope = _scope(ACCOUNT)
    original = read_project_memory_policy(repo, scope, project_id=project)
    assert original.revision == 1
    strict = write_project_memory_policy(
        repo,
        scope,
        project_id=project,
        mode="project_only",
        version=1,
        expected_revision=original.revision,
    )
    assert (strict.revision, strict.last_strict_revision) == (2, 2)
    relaxed = write_project_memory_policy(
        repo,
        scope,
        project_id=project,
        mode="global",
        version=1,
        expected_revision=strict.revision,
    )
    assert (relaxed.revision, relaxed.last_strict_revision) == (3, 2)


def _create_witnesses(repo, thread):
    user = repo.create_native_user_message(
        thread,
        "user",
        "Generated test input",
        user_id=ACCOUNT,
        asserted_at=ASSERTED_AT,
    )
    args = {
        "thread_id": thread,
        "request_id": "merge-request",
        "backend_task_id": "merge-task",
        "turn_id": "merge-turn",
    }
    create_chat_completion_attempt(
        repo, **args, accepted_account_id=ACCOUNT, accepted_user_message_id=user
    )
    mark_chat_completion_attempt_accepted(repo, backend_task_id=args["backend_task_id"])
    assistant, linked = repo.create_assistant_message_for_completion_attempt(
        **args,
        content="Generated test response",
        user_id=ACCOUNT,
    )
    assert linked
    return user, assistant


def _assert_policy(engine, projects, expected):
    inspector = inspect(engine)
    columns = {col["name"]: col for col in inspector.get_columns("projects")}
    assert "global" in columns["memory_policy_mode"]["default"]
    assert columns["memory_policy_version"]["default"] == "1"
    assert columns["memory_policy_revision"]["default"] == "1"
    assert columns["memory_policy_last_strict_revision"]["default"] is None
    assert "projects_memory_policy_check" in {
        check["name"] for check in inspector.get_check_constraints("projects")
    }
    with engine.connect() as conn:
        assert _policy_tuple(conn, projects[0]) == expected
        assert _policy_tuple(conn, projects[1]) == UNRESOLVED
        assert _policy_tuple(conn, projects[2]) == UNRESOLVED


def _assert_native(engine, legacy, witnesses=None):
    inspector = inspect(engine)
    columns = {col["name"]: col for col in inspector.get_columns("chat_messages")}
    assert columns["native_origin_custody"]["nullable"]
    assert columns["native_origin_custody"]["default"] is None
    assert {
        "ck_chat_messages_native_origin_role",
        "ck_chat_messages_native_origin_assertion",
    } <= {check["name"] for check in inspector.get_check_constraints("chat_messages")}
    with engine.connect() as conn:
        assert conn.execute(text("""
            SELECT tgenabled FROM pg_trigger
            WHERE tgrelid = 'chat_messages'::regclass
              AND tgname = 'chat_message_origin_custody_immutable'
        """)).scalar_one() == "O"
        assert (
            conn.execute(
                text("""
            SELECT content, native_origin_custody FROM chat_messages WHERE id = :id
        """),
                {"id": legacy},
            ).one()
            == ("Same native-looking message", None)
        )
        if witnesses is not None:
            user, assistant = witnesses
            assert (
                conn.execute(
                    text("""
                SELECT id, content, native_origin_custody FROM chat_messages
                WHERE id IN (:user, :assistant) ORDER BY id
            """),
                    {"user": user, "assistant": assistant},
                ).all()
                == [
                    (user, "Generated test input", "native_user_v1"),
                    (
                        assistant,
                        "Generated test response",
                        "native_assistant_attempt_v1",
                    ),
                ]
            )
            assert conn.execute(text("""
                SELECT accepted_account_id, accepted_user_message_id, completed_message_id
                FROM chat_completion_attempts WHERE backend_task_id = 'merge-task'
            """)).one() == (ACCOUNT, user, assistant)


@pytest.mark.parametrize(
    "start",
    [(COMMON,), (POLICY,), (NATIVE,), (POLICY, NATIVE)],
    ids=["common-ancestor", "project-policy", "native-custody", "both-siblings"],
)
def test_all_installed_states_converge(policy_database, start):
    config, engine, open_repository = policy_database
    thread, legacy, projects = _seed_message_and_projects(engine)
    for revision in start:
        if revision != COMMON:
            command.upgrade(config, revision)
    assert _heads(engine) == set(start)

    repo = open_repository()
    policy = POLICY_BASELINE
    witnesses = None
    if POLICY in start:
        _write_policy_history(repo, projects[0])
        policy = POLICY_HISTORY
    if NATIVE in start:
        witnesses = _create_witnesses(repo, thread)

    command.upgrade(config, MERGE)
    assert _heads(engine) == {MERGE}
    _assert_policy(engine, projects, policy)
    _assert_native(engine, legacy, witnesses)

    # Both runtime writers work against the common head. Cases that already
    # exercised one writer assert that its original records survived the join.
    if POLICY not in start:
        _write_policy_history(repo, projects[0])
    if witnesses is None:
        witnesses = _create_witnesses(repo, thread)

    command.upgrade(config, MERGE)
    assert _heads(engine) == {MERGE}
    _assert_policy(engine, projects, POLICY_HISTORY)
    _assert_native(engine, legacy, witnesses)

    with (
        pytest.raises(IntegrityError, match="projects_memory_policy_check"),
        engine.begin() as conn,
    ):
        conn.execute(
            text("UPDATE projects SET memory_policy_revision = 1 WHERE id = :id"),
            {"id": projects[0]},
        )
    with (
        pytest.raises(
            IntegrityError, match="Native message origin custody is immutable"
        ),
        engine.begin() as conn,
    ):
        conn.execute(
            text(
                "UPDATE chat_messages SET native_origin_custody = NULL WHERE id = :id"
            ),
            {"id": witnesses[0]},
        )

    command.downgrade(config, POLICY)
    assert _heads(engine) == {POLICY, NATIVE}
    _assert_policy(engine, projects, POLICY_HISTORY)
    _assert_native(engine, legacy, witnesses)
    for revision, reason in (
        (POLICY, "Project memory policy history would be lost"),
        (NATIVE, "Cannot remove existing native message origin custody"),
    ):
        error_type = RuntimeError if revision == POLICY else IntegrityError
        with pytest.raises(error_type, match=reason):
            command.downgrade(config, f"{revision}@{COMMON}")
        assert _heads(engine) == {POLICY, NATIVE}
        _assert_policy(engine, projects, POLICY_HISTORY)
        _assert_native(engine, legacy, witnesses)


@pytest.mark.parametrize("removed", [NATIVE, POLICY], ids=["native", "policy"])
def test_permitted_branch_downgrade_and_reupgrade(policy_database, removed):
    config, engine, open_repository = policy_database
    thread, legacy, projects = _seed_message_and_projects(engine)
    command.upgrade(config, MERGE)
    repo = open_repository()
    if removed == NATIVE:
        _write_policy_history(repo, projects[0])
        witnesses = None
        policy = POLICY_HISTORY
        kept, table, column = POLICY, "chat_messages", "native_origin_custody"
    else:
        witnesses = _create_witnesses(repo, thread)
        policy = POLICY_BASELINE
        kept, table, column = NATIVE, "projects", "memory_policy_mode"

    command.downgrade(config, kept)
    assert _heads(engine) == {POLICY, NATIVE}
    command.downgrade(config, f"{removed}@{COMMON}")
    assert _heads(engine) == {kept}
    assert column not in {col["name"] for col in inspect(engine).get_columns(table)}
    if kept == POLICY:
        _assert_policy(engine, projects, policy)
    else:
        _assert_native(engine, legacy, witnesses)

    command.upgrade(config, MERGE)
    assert _heads(engine) == {MERGE}
    _assert_policy(engine, projects, policy)
    _assert_native(engine, legacy, witnesses)
