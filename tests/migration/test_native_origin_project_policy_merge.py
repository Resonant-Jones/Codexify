"""Exercise native, Project policy, and presentation convergence on PostgreSQL."""

import pytest
from alembic import command
from alembic.runtime.environment import EnvironmentContext
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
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
from tests.migration import test_profile_main_history_merge as profile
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
CUSTODY_POLICY_MERGE = "b70a1d9e2c64"
PRESENTATION_MERGE = "57d4c1a98e26"
CONVERGENCE = "c4e9b1a7d263"

POLICY_BASELINE = ("global", 1, 1, None)
POLICY_HISTORY = ("global", 1, 3, 2)
UNRESOLVED = (None, None, None, None)
PRESENTATION_TABLES = (
    "user_profiles",
    "user_presentation",
    "openai_import_sources",
    "openai_import_project_groups",
)


def _converged_head(config):
    scripts = ScriptDirectory.from_config(config)
    head = scripts.get_current_head()
    assert head is not None
    assert CONVERGENCE in {item.revision for item in scripts.walk_revisions(head=head)}
    return head


def _upgrade_steps(monkeypatch, config, target):
    applied = []
    configure = EnvironmentContext.configure

    def record(*, step, **_):
        applied.extend(step.up_revision_ids)

    def configure_with_observer(context, *args, **kwargs):
        return configure(context, *args, on_version_apply=record, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(EnvironmentContext, "configure", configure_with_observer)
        command.upgrade(config, target)
    return applied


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


def _presentation_records(conn, present):
    return {
        name: profile.digest(
            conn,
            name,
            ("greeting_name",) if not present and name == "user_profiles" else None,
        )
        for name in PRESENTATION_TABLES
        if present or name != "user_presentation"
    }


def _assert_presentation(engine, present, before, source):
    with engine.connect() as conn:
        assert _presentation_records(conn, present) == before
        assert conn.execute(
            text("SELECT greeting_name FROM user_profiles WHERE user_id = :owner"),
            {"owner": profile.OWNER},
        ).scalar_one() == ("Chosen greeting" if present else None)
        assert conn.execute(text("""
            SELECT a.accepted_account_id, a.accepted_user_message_id,
                   m.native_origin_custody
            FROM chat_completion_attempts a
            JOIN chat_messages m ON m.id = a.accepted_user_message_id
            WHERE a.request_id = 'synthetic-request'
        """)).one() == (profile.OWNER, source, None)
        wallpaper = conn.execute(text("""
            SELECT user_id, workspace_id, is_unique, settings,
                   wallpaper_data, wallpaper_mime
            FROM user_presentation ORDER BY is_unique
        """)).all()
        assert wallpaper == (
            [
                (
                    profile.OWNER,
                    "account",
                    False,
                    {"theme_mode": "dark", "base_color": "#123456"},
                    profile.WALLPAPER,
                    "image/png",
                ),
                (
                    profile.OWNER,
                    profile.WORKSPACE,
                    True,
                    {"theme_mode": "light"},
                    profile.WORKSPACE_WALLPAPER,
                    "image/png",
                ),
            ]
            if present
            else []
        )
        mappings = conn.execute(text("""
            SELECT g.user_id, g.source_id, g.group_id, g.project_id, t.project_id
            FROM openai_import_project_groups g
            JOIN chat_threads t
              ON t.user_id = g.user_id AND t.openai_import_source_id = g.source_id
            ORDER BY g.group_id
        """)).all()
        assert len(mappings) == 2
        owner, source_id, group, mapped_project, thread_project = mappings[0]
        assert (owner, source_id, group) == (
            profile.OWNER,
            profile.SOURCE,
            profile.GROUP,
        )
        assert thread_project is not None and thread_project == mapped_project
        assert mappings[1] == (
            profile.OWNER,
            profile.SOURCE,
            profile.DELETED_GROUP,
            None,
            thread_project,
        )


def _application_state(engine):
    """Snapshot schema and synthetic rows across the contracts being joined."""
    tables = (
        *PRESENTATION_TABLES,
        "chat_threads",
        "chat_messages",
        "chat_completion_attempts",
        "projects",
    )
    with engine.connect() as conn:
        inspector = inspect(conn)
        return {
            name: (
                [
                    (col["name"], str(col["type"]), col["nullable"], col["default"])
                    for col in inspector.get_columns(name)
                ],
                inspector.get_check_constraints(name),
                inspector.get_foreign_keys(name),
                profile.digest(conn, name),
            )
            for name in tables
        }


@pytest.mark.parametrize(
    "start",
    [
        pytest.param((COMMON,), id="common-ancestor"),
        pytest.param((POLICY,), id="project-policy"),
        pytest.param((NATIVE,), id="native-custody"),
        pytest.param((POLICY, NATIVE), id="both-siblings"),
        pytest.param((PRESENTATION_MERGE,), id="presentation-policy-head"),
        pytest.param((CUSTODY_POLICY_MERGE,), id="custody-policy-head"),
        pytest.param(
            (PRESENTATION_MERGE, CUSTODY_POLICY_MERGE), id="both-convergence-heads"
        ),
    ],
)
def test_all_installed_states_converge(policy_database, monkeypatch, start):
    config, engine, open_repository = policy_database
    thread, legacy, projects = _seed_message_and_projects(engine)
    for revision in start:
        if revision != COMMON:
            command.upgrade(config, revision)
    assert _heads(engine) == set(start)

    repo = open_repository()
    has_presentation = PRESENTATION_MERGE in start
    has_policy = has_presentation or POLICY in start or CUSTODY_POLICY_MERGE in start
    has_native = NATIVE in start or CUSTODY_POLICY_MERGE in start
    policy = POLICY_BASELINE
    witnesses = None
    if has_policy:
        _write_policy_history(repo, projects[0])
        policy = POLICY_HISTORY
    if has_native:
        witnesses = _create_witnesses(repo, thread)

    with engine.begin() as conn:
        profile.seed(conn, presentation=has_presentation)
        presentation = _presentation_records(conn, has_presentation)
        source = conn.execute(text("""
            SELECT accepted_user_message_id FROM chat_completion_attempts
            WHERE request_id = 'synthetic-request'
        """)).scalar_one()
        assert source > 0
    already_converged = (
        _application_state(engine) if has_presentation and has_native else None
    )
    current = _converged_head(config)
    scripts = ScriptDirectory.from_config(config)
    installed_revisions = {
        item.revision for item in scripts.iterate_revisions(start, "base")
    }
    applied = _upgrade_steps(monkeypatch, config, "head")
    assert CONVERGENCE in applied
    assert len(applied) == len(set(applied))
    assert installed_revisions.isdisjoint(applied)
    assert _heads(engine) == {current}
    if already_converged is not None:
        assert _application_state(engine) == already_converged
    _assert_policy(engine, projects, policy)
    _assert_native(engine, legacy, witnesses)
    _assert_presentation(engine, has_presentation, presentation, source)

    # Both runtime writers work against the common head. Cases that already
    # exercised one writer assert that its original records survived the join.
    if not has_policy:
        _write_policy_history(repo, projects[0])
    if witnesses is None:
        witnesses = _create_witnesses(repo, thread)

    state = _application_state(engine)
    assert _upgrade_steps(monkeypatch, config, "head") == []
    assert _heads(engine) == {current}
    assert _application_state(engine) == state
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

    if current != CONVERGENCE:
        command.downgrade(config, CONVERGENCE)
        state = _application_state(engine)
    command.downgrade(config, PRESENTATION_MERGE)
    split_heads = {PRESENTATION_MERGE, CUSTODY_POLICY_MERGE}
    assert _heads(engine) == split_heads
    assert _application_state(engine) == state
    _assert_policy(engine, projects, POLICY_HISTORY)
    _assert_native(engine, legacy, witnesses)
    for revision, reason in (
        (POLICY, "Project memory policy history would be lost"),
        (NATIVE, "Cannot remove existing native message origin custody"),
    ):
        error_type = RuntimeError if revision == POLICY else IntegrityError
        with pytest.raises(error_type, match=reason):
            command.downgrade(config, f"{revision}@{COMMON}")
        assert _heads(engine) == split_heads
        assert _application_state(engine) == state
        _assert_policy(engine, projects, POLICY_HISTORY)
        _assert_native(engine, legacy, witnesses)

    assert _upgrade_steps(monkeypatch, config, CONVERGENCE) == [CONVERGENCE]
    assert _heads(engine) == {CONVERGENCE}
    assert _application_state(engine) == state


@pytest.mark.parametrize("removed", [NATIVE, POLICY], ids=["native", "policy"])
def test_permitted_branch_downgrade_and_reupgrade(policy_database, removed):
    config, engine, open_repository = policy_database
    thread, legacy, projects = _seed_message_and_projects(engine)
    # Exercise the original pair of branches in isolation. The presentation
    # lineage also inherits Project policy in the current repository graph.
    command.upgrade(config, CUSTODY_POLICY_MERGE)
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

    command.upgrade(config, "head")
    assert _heads(engine) == {_converged_head(config)}
    _assert_policy(engine, projects, policy)
    _assert_native(engine, legacy, witnesses)
