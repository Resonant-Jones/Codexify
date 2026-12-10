from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from guardian.core.project_instructions import (
    ProjectInstructionError,
    activate_project_instruction_draft,
    create_import_instruction_draft,
    get_pinned_project_instruction,
    read_project_instructions,
    write_active_project_instructions,
)
from guardian.db.models import Project, ProjectInstructionRevision, User


@pytest.fixture
def instruction_session():
    engine = create_engine(
        "sqlite+pysqlite://",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    User.__table__.create(engine)
    Project.__table__.create(engine)
    ProjectInstructionRevision.__table__.create(engine)
    factory = sessionmaker(bind=engine, future=True)
    session = factory()
    session.add_all(
        [
            User(id="owner-a", username="owner-a", password_hash="x"),
            User(id="owner-b", username="owner-b", password_hash="x"),
        ]
    )
    session.flush()
    project = Project(user_id="owner-a", name="Owned project")
    session.add(project)
    session.commit()
    try:
        yield session, project
    finally:
        session.close()
        engine.dispose()


def test_instruction_revisions_are_owner_scoped_and_old_versions_replayable(
    instruction_session,
):
    session, project = instruction_session
    first = write_active_project_instructions(
        session,
        account_id="owner-a",
        project_id=project.id,
        content="first private guidance",
        expected_revision=0,
    )
    assert first["revision"] == 1

    with pytest.raises(ProjectInstructionError, match="project_not_found"):
        read_project_instructions(session, account_id="owner-b", project_id=project.id)

    second = write_active_project_instructions(
        session,
        account_id="owner-a",
        project_id=project.id,
        content="edited guidance",
        expected_revision=1,
    )
    assert second["revision"] == 2
    pinned = get_pinned_project_instruction(
        session,
        account_id="owner-a",
        project_id=project.id,
        revision_id=first["revision_id"],
    )
    assert pinned["content"] == "first private guidance"
    assert pinned["status"] == "superseded"
    other_project = Project(user_id="owner-a", name="Other project")
    session.add(other_project)
    session.flush()
    assert (
        get_pinned_project_instruction(
            session,
            account_id="owner-a",
            project_id=other_project.id,
            revision_id=first["revision_id"],
        )
        is None
    )

    with pytest.raises(ProjectInstructionError, match="revision_conflict"):
        write_active_project_instructions(
            session,
            account_id="owner-a",
            project_id=project.id,
            content="stale writer",
            expected_revision=1,
        )


def test_import_drafts_are_idempotent_inactive_and_require_explicit_activation(
    instruction_session,
):
    session, project = instruction_session
    active = write_active_project_instructions(
        session,
        account_id="owner-a",
        project_id=project.id,
        content="keep active text",
        expected_revision=0,
    )
    draft = create_import_instruction_draft(
        session,
        account_id="owner-a",
        project_id=project.id,
        provider="claude",
        logical_source="export-a",
        source_project_id="project-source-9",
        content="candidate imported guidance",
    )
    replay = create_import_instruction_draft(
        session,
        account_id="owner-a",
        project_id=project.id,
        provider="claude",
        logical_source="export-a",
        source_project_id="project-source-9",
        content="changed replay must not overwrite the first draft",
    )
    assert replay["revision_id"] == draft["revision_id"]
    assert replay["content"] == "candidate imported guidance"
    active_after_replay = read_project_instructions(
        session, account_id="owner-a", project_id=project.id
    )["active"]
    assert active_after_replay["revision_id"] == active["revision_id"]

    result = activate_project_instruction_draft(
        session,
        account_id="owner-a",
        project_id=project.id,
        revision_id=draft["revision_id"],
        expected_active_revision=active["revision"],
    )
    assert result["status"] == "active"
    active_after_enable = read_project_instructions(
        session, account_id="owner-a", project_id=project.id
    )["active"]
    assert active_after_enable["content"] == "candidate imported guidance"


def test_archived_project_instructions_remain_readable_but_not_editable(
    instruction_session,
):
    session, project = instruction_session
    revision = write_active_project_instructions(
        session,
        account_id="owner-a",
        project_id=project.id,
        content="retained guidance",
        expected_revision=0,
    )
    project.archived_at = datetime.now(timezone.utc)
    session.flush()
    active = read_project_instructions(
        session, account_id="owner-a", project_id=project.id
    )["active"]
    assert active["revision_id"] == revision["revision_id"]
    with pytest.raises(ProjectInstructionError, match="project_archived"):
        write_active_project_instructions(
            session,
            account_id="owner-a",
            project_id=project.id,
            content="blocked while archived",
            expected_revision=1,
        )
    project.archived_at = None
    session.flush()
    restored_active = read_project_instructions(
        session, account_id="owner-a", project_id=project.id
    )["active"]
    assert restored_active["content"] == "retained guidance"
