"""Prove the real migration and inactive service on disposable PostgreSQL."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from guardian.core.chatlog_postgres import PostgresChatLogDB
from guardian.core.dependencies import RequestUserScope
from guardian.core.project_memory_policy import (
    ProjectMemoryPolicy,
    ProjectMemoryPolicyError,
    read_project_memory_policy,
    write_project_memory_policy,
)
from guardian.protocol_tokens import (
    ProjectMemoryPolicyErrorCode,
    ProjectMemoryPolicyMode,
)
from guardian.routes import projects as project_routes

PARENT = "e4b7c2d9a601"
REVISION = "8db7efa11401"
OWNER = "policy-owner@example.invalid"
OTHER = "policy-other@example.invalid"
LATE_OWNER = "local"


@pytest.fixture
def policy_database(monkeypatch):
    socket_value = os.getenv("CODEXIFY_PROJECT_POLICY_TEST_PG_SOCKET")
    if not socket_value:
        pytest.skip("requires an explicit disposable Project policy PostgreSQL socket")
    socket_dir = Path(socket_value).resolve()
    assert socket_dir.parent.parent == Path("/tmp").resolve()
    assert socket_dir.parent.name.startswith("codexify-project-policy.")
    assert socket_dir.name == "socket" and socket_dir.is_dir()
    port = int(os.environ["CODEXIFY_PROJECT_POLICY_TEST_PG_PORT"])
    assert (socket_dir / f".s.PGSQL.{port}").is_socket()

    database = f"project_policy_{uuid4().hex}"
    with psycopg.connect(
        dbname="postgres", host=str(socket_dir), port=port, autocommit=True
    ) as root:
        assert root.execute("SHOW listen_addresses").fetchone() == ("",)
        root.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        url = f"postgresql+psycopg:///{database}?host={socket_dir}&port={port}"
        monkeypatch.setenv("DATABASE_URL", url)
        engine = create_engine(url)
        repositories = []

        def open_repository():
            repository = PostgresChatLogDB(url)
            repositories.append(repository)
            return repository

        try:
            config = Config("backend/alembic.ini")
            command.upgrade(config, PARENT)
            yield config, engine, open_repository
        finally:
            for repository in repositories:
                repository._sa_engine.dispose()
            engine.dispose()
            root.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))


def _scope(owner: str = OWNER) -> RequestUserScope:
    return RequestUserScope(
        user_id=owner, subject_id=owner, account_id=owner, multi_user_enabled=True
    )


def _policy_error(operation, code: ProjectMemoryPolicyErrorCode):
    with pytest.raises(ProjectMemoryPolicyError) as denial:
        operation()
    assert denial.value.code is code
    assert str(denial.value) == code.value


def _add_project(
    conn, owner: str, name: str, *, role=None, archived=False, description=None
):
    conn.execute(
        text("""
            INSERT INTO users (id, username, password_hash)
            VALUES (:id, :id, 'disposable-fixture') ON CONFLICT (id) DO NOTHING
        """),
        {"id": owner},
    )
    return conn.execute(
        text("""
            INSERT INTO projects (user_id, name, system_role, archived_at, description)
            VALUES (:owner, :name, :role, CASE WHEN :archived THEN now() END, :description)
            RETURNING id
        """),
        dict(
            owner=owner,
            name=name,
            role=role,
            archived=archived,
            description=description,
        ),
    ).scalar_one()


def _legacy_envelope(owner: str) -> str:
    return json.dumps(
        {
            "__codexify_project_owner__": True,
            "owner_user_id": owner,
            "description": "legacy fixture",
        }
    )


def _policy_tuple(conn, project_id: int):
    return tuple(
        conn.execute(
            text("""
            SELECT memory_policy_mode, memory_policy_version, memory_policy_revision,
                   memory_policy_last_strict_revision
            FROM projects WHERE id = :id
        """),
            {"id": project_id},
        ).one()
    )


def test_migration_backfills_only_proven_projects_then_installs_defaults(
    policy_database, monkeypatch
):
    config, engine, open_repository = policy_database
    with engine.begin() as conn:
        proven = [
            _add_project(conn, OWNER, "Ordinary legacy"),
            _add_project(conn, OWNER, "Renamed General", role="general"),
            _add_project(conn, OWNER, "Renamed Imports", role="imports"),
            _add_project(conn, OWNER, "Archived legacy", archived=True),
            _add_project(
                conn,
                OWNER,
                "Matching legacy envelope",
                description=_legacy_envelope(OWNER),
            ),
        ]
        unresolved = _add_project(conn, LATE_OWNER, "Legacy local")
        conflicted = _add_project(
            conn, OWNER, "Conflicted", description=_legacy_envelope(OTHER)
        )

    command.upgrade(config, REVISION)
    with engine.connect() as conn:
        assert all(
            _policy_tuple(conn, project_id) == ("global", 1, 1, None)
            for project_id in proven
        )
        assert _policy_tuple(conn, unresolved) == (None, None, None, None)
        assert _policy_tuple(conn, conflicted) == (None, None, None, None)

    db = open_repository()
    monkeypatch.setattr(
        "guardian.core.dependencies.get_single_user_id", lambda: LATE_OWNER
    )
    local_scope = RequestUserScope(user_id=LATE_OWNER)
    new_local = db.create_project("New local", user_id=LATE_OWNER)
    assert read_project_memory_policy(
        db, local_scope, project_id=new_local
    ) == ProjectMemoryPolicy(new_local, ProjectMemoryPolicyMode.GLOBAL, 1, 1, None)
    _policy_error(
        lambda: read_project_memory_policy(db, local_scope, project_id=unresolved),
        ProjectMemoryPolicyErrorCode.UNAVAILABLE,
    )
    _policy_error(
        lambda: read_project_memory_policy(db, _scope(), project_id=conflicted),
        ProjectMemoryPolicyErrorCode.UNAVAILABLE,
    )
    _policy_error(
        lambda: read_project_memory_policy(db, _scope(OTHER), project_id=conflicted),
        ProjectMemoryPolicyErrorCode.PROJECT_NOT_FOUND,
    )
    command.downgrade(config, PARENT)
    assert "memory_policy_mode" not in {
        col["name"] for col in inspect(engine).get_columns("projects")
    }
    with engine.connect() as conn:
        assert (
            conn.execute(
                text("SELECT user_id FROM projects WHERE id = :id"), {"id": unresolved}
            ).scalar_one()
            == LATE_OWNER
        )
    _policy_error(
        lambda: read_project_memory_policy(db, local_scope, project_id=new_local),
        ProjectMemoryPolicyErrorCode.UNAVAILABLE,
    )


def test_service_cas_preserves_strict_history_and_blocks_downgrade(
    policy_database, monkeypatch
):
    config, engine, open_repository = policy_database
    with engine.begin() as conn:
        project_id = _add_project(conn, OWNER, "Policy project")
        archived = _add_project(conn, OWNER, "Archived", archived=True)
        foreign = _add_project(conn, OTHER, "Owner two")
    command.upgrade(config, REVISION)
    db = open_repository()

    def write(mode, revision, *, project=project_id, scope=_scope()):
        return write_project_memory_policy(
            db,
            scope,
            project_id=project,
            mode=mode,
            version=1,
            expected_revision=revision,
        )

    assert read_project_memory_policy(db, _scope(), project_id=archived).revision == 1
    _policy_error(
        lambda: write("project_only", 1, project=archived),
        ProjectMemoryPolicyErrorCode.PROJECT_ARCHIVED,
    )
    for denied_id in (foreign, foreign + 1000):
        _policy_error(
            lambda: read_project_memory_policy(db, _scope(), project_id=denied_id),
            ProjectMemoryPolicyErrorCode.PROJECT_NOT_FOUND,
        )
        _policy_error(
            lambda: write("project_only", 1, project=denied_id),
            ProjectMemoryPolicyErrorCode.PROJECT_NOT_FOUND,
        )
    monkeypatch.setattr("guardian.core.dependencies.get_single_user_id", lambda: OTHER)
    _policy_error(
        lambda: write("project_only", 1, scope=RequestUserScope(user_id=OTHER)),
        ProjectMemoryPolicyErrorCode.PROJECT_NOT_FOUND,
    )

    assert write("global", 1).revision == 1
    start = Barrier(2)

    def concurrent_write():
        start.wait(timeout=10)
        try:
            return write("project_only", 1)
        except ProjectMemoryPolicyError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = [workers.submit(concurrent_write) for _ in range(2)]
        results = [result.result(timeout=15) for result in results]
    strict = ProjectMemoryPolicy(
        project_id, ProjectMemoryPolicyMode.PROJECT_ONLY, 1, 2, 2
    )
    assert results.count(strict) == 1
    assert results.count(ProjectMemoryPolicyErrorCode.REVISION_CONFLICT) == 1

    monkeypatch.setattr(project_routes, "chatlog_db", db)
    observed = next(row for row in project_routes.list_projects(_scope()) if row["id"] == project_id)
    assert project_routes.patch_project(
        project_id, {"name": "Renamed", "expected_updated_at": observed["updated_at"].isoformat()}, _scope()
    ) == {"ok": True}
    public_row = next(
        row for row in project_routes.list_projects(_scope()) if row["id"] == project_id
    )
    assert public_row["name"] == "Renamed"
    assert not any("memory_policy" in key for key in public_row)
    assert (
        read_project_memory_policy(open_repository(), _scope(), project_id=project_id)
        == strict
    )

    relaxed = ProjectMemoryPolicy(project_id, ProjectMemoryPolicyMode.GLOBAL, 1, 3, 2)
    assert write("global", 2) == relaxed
    assert write("global", 3) == relaxed
    with pytest.raises(RuntimeError, match="policy history would be lost"):
        command.downgrade(config, PARENT)
    with engine.connect() as conn:
        assert (
            conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            == REVISION
        )
        assert _policy_tuple(conn, project_id) == ("global", 1, 3, 2)


def test_constraints_and_unknown_stored_version_fail_closed(policy_database):
    config, engine, open_repository = policy_database
    with engine.begin() as conn:
        project_id = _add_project(conn, OWNER, "Policy version case")
    command.upgrade(config, REVISION)
    for assignments in (
        "memory_policy_mode = NULL",
        "memory_policy_mode = 'project'",
        "memory_policy_mode = 'project_only', memory_policy_revision = 2",
        "memory_policy_revision = 3, memory_policy_last_strict_revision = 3",
    ):
        with (
            pytest.raises(IntegrityError, match="projects_memory_policy_check"),
            engine.begin() as conn,
        ):
            conn.execute(
                text(f"UPDATE projects SET {assignments} WHERE id = :id"),
                {"id": project_id},
            )
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE projects SET memory_policy_version = 2 WHERE id = :id"),
            {"id": project_id},
        )
    db = open_repository()
    _policy_error(
        lambda: read_project_memory_policy(db, _scope(), project_id=project_id),
        ProjectMemoryPolicyErrorCode.UNAVAILABLE,
    )
    _policy_error(
        lambda: write_project_memory_policy(
            db,
            _scope(),
            project_id=project_id,
            mode="global",
            version=1,
            expected_revision=1,
        ),
        ProjectMemoryPolicyErrorCode.UNAVAILABLE,
    )
