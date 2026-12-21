"""Admission-time Project instruction snapshots on disposable PostgreSQL."""

from __future__ import annotations

from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import select
from sqlalchemy.orm import Session

from guardian.core.db import create_chat_completion_attempt
from guardian.core.pgdb import PgDB
from guardian.core.project_instructions import (
    get_pinned_project_instruction_for_owner,
    write_active_project_instructions,
    write_project_instructions_for_owner,
)
from guardian.db.models import (
    ChatCompletionAttempt,
    ChatThread,
    Project,
    User,
)
from guardian.tasks.types import ChatCompletionTask
from tests.migration.test_accepted_chat_source_custody_postgres import (
    disposable_database,  # noqa: F401,F811 -- imported pytest fixture
)


@pytest.fixture
def instruction_postgres(disposable_database):
    config, engine = disposable_database
    command.upgrade(config, "head")
    account_id = f"project-instructions-{uuid4().hex}@example.invalid"
    with Session(engine) as session, session.begin():
        session.add(User(id=account_id, username=account_id, password_hash="fixture"))
        session.flush()
        project = Project(user_id=account_id, name="Synthetic instruction project")
        session.add(project)
        session.flush()
        thread = ChatThread(
            user_id=account_id,
            project_id=project.id,
            title="Synthetic instruction admission thread",
        )
        session.add(thread)
        session.flush()
        revision = write_active_project_instructions(
            session,
            account_id=account_id,
            project_id=project.id,
            content="synthetic private instruction revision one",
            expected_revision=0,
        )
        # Capture values before the fixture session closes.
        values = (account_id, project.id, thread.id, revision["revision_id"])
    yield PgDB(str(engine.url)), values


def test_admitted_attempt_pins_owned_instruction_revision_across_edit(
    instruction_postgres,
):
    db, (account_id, project_id, thread_id, first_revision_id) = instruction_postgres
    snapshot = create_chat_completion_attempt(
        db,
        request_id=f"instruction-request-{uuid4().hex}",
        backend_task_id=f"instruction-task-{uuid4().hex}",
        thread_id=thread_id,
        turn_id=f"instruction-turn-{uuid4().hex}",
        accepted_account_id=account_id,
    )
    assert snapshot == {
        "project_id": project_id,
        "revision_id": first_revision_id,
    }

    with db._sa_session() as session:
        attempt = session.execute(
            select(ChatCompletionAttempt).where(
                ChatCompletionAttempt.accepted_project_id == project_id
            )
        ).scalar_one()
        assert attempt.accepted_account_id == account_id
        assert str(attempt.accepted_project_instruction_revision_id) == first_revision_id

    write_project_instructions_for_owner(
        db,
        account_id=account_id,
        project_id=project_id,
        content="synthetic private instruction revision two",
        expected_revision=1,
    )
    pinned = get_pinned_project_instruction_for_owner(
        db,
        account_id=account_id,
        project_id=project_id,
        revision_id=first_revision_id,
    )
    assert pinned["content"] == "synthetic private instruction revision one"
    task = ChatCompletionTask(
        user_id=account_id,
        project_instruction_snapshot=snapshot,
    )
    assert "synthetic private instruction revision one" not in repr(task.to_dict())
    db._sa_engine.dispose()
