"""Owned, versioned Project instruction storage primitives.

Project instructions are user guidance. They are not Lens identity, policy, or
tool authority. Content revisions are immutable; activation changes only the
revision lifecycle status so queued turns can continue to resolve old versions.
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from typing import Any

from sqlalchemy import func

from guardian.core.project_ownership import classify_project_ownership
from guardian.db.models import Project, ProjectInstructionRevision


class ProjectInstructionError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _project_for_owner(session, account_id: str, project_id: int, *, write: bool):
    query = session.query(Project).filter_by(id=project_id, user_id=account_id)
    if write:
        query = query.with_for_update()
    project = query.one_or_none()
    if project is None:
        raise ProjectInstructionError("project_not_found")
    if classify_project_ownership(project).has_authority_conflict:
        raise ProjectInstructionError("project_ownership_authority_conflict")
    if write and project.archived_at is not None:
        raise ProjectInstructionError("project_archived")
    return project


def capture_active_project_instruction_snapshot(
    session, *, account_id: str, project_id: int
) -> dict[str, Any] | None:
    """Lock owner scope and return the current active revision reference."""
    _project_for_owner(session, account_id, project_id, write=True)
    row = (
        session.query(ProjectInstructionRevision)
        .filter_by(project_id=project_id, user_id=account_id, status="active")
        .with_for_update()
        .one_or_none()
    )
    if row is None:
        return None
    return {"project_id": project_id, "revision_id": str(row.revision_id)}


def _revision_dict(row: ProjectInstructionRevision) -> dict[str, Any]:
    return {
        "revision_id": str(row.revision_id),
        "project_id": row.project_id,
        "revision": row.revision,
        "content": row.content,
        "status": row.status,
        "source_provider": row.source_provider,
        "logical_source": row.logical_source,
        "source_project_id": row.source_project_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def read_project_instructions(
    session, *, account_id: str, project_id: int
) -> dict[str, Any]:
    _project_for_owner(session, account_id, project_id, write=False)
    rows = (
        session.query(ProjectInstructionRevision)
        .filter_by(project_id=project_id, user_id=account_id)
        .order_by(ProjectInstructionRevision.revision.desc())
        .all()
    )
    active = next((row for row in rows if row.status == "active"), None)
    drafts = [row for row in rows if row.status == "draft"]
    return {
        "active": _revision_dict(active) if active is not None else None,
        "drafts": [_revision_dict(row) for row in drafts],
    }


def write_active_project_instructions(
    session,
    *,
    account_id: str,
    project_id: int,
    content: str,
    expected_revision: int,
) -> dict[str, Any] | None:
    _project_for_owner(session, account_id, project_id, write=True)
    active = (
        session.query(ProjectInstructionRevision)
        .filter_by(project_id=project_id, user_id=account_id, status="active")
        .with_for_update()
        .one_or_none()
    )
    current_revision = active.revision if active is not None else 0
    if type(expected_revision) is not int or expected_revision != current_revision:
        raise ProjectInstructionError("revision_conflict")

    normalized_content = content.strip()
    if active is not None and active.content == normalized_content:
        return _revision_dict(active)
    if active is not None:
        active.status = "superseded"
        session.flush()
    if not normalized_content:
        return None

    next_revision = (
        session.query(func.max(ProjectInstructionRevision.revision))
        .filter_by(project_id=project_id, user_id=account_id)
        .scalar()
        or 0
    ) + 1
    row = ProjectInstructionRevision(
        revision_id=uuid.uuid4(),
        project_id=project_id,
        user_id=account_id,
        revision=next_revision,
        content=normalized_content,
        status="active",
    )
    session.add(row)
    session.flush()
    return _revision_dict(row)


def create_import_instruction_draft(
    session,
    *,
    account_id: str,
    project_id: int,
    provider: str,
    logical_source: str,
    source_project_id: str,
    content: str,
) -> dict[str, Any]:
    """Create an inert, idempotent source draft without touching active text."""
    _project_for_owner(session, account_id, project_id, write=True)
    tokens = (provider.strip(), logical_source.strip(), source_project_id.strip())
    if not all(tokens) or not content.strip():
        raise ProjectInstructionError("invalid_import_instruction_draft")
    existing = (
        session.query(ProjectInstructionRevision)
        .filter_by(
            project_id=project_id,
            user_id=account_id,
            source_provider=tokens[0],
            logical_source=tokens[1],
            source_project_id=tokens[2],
        )
        .one_or_none()
    )
    if existing is not None:
        return _revision_dict(existing)
    next_revision = (
        session.query(func.max(ProjectInstructionRevision.revision))
        .filter_by(project_id=project_id, user_id=account_id)
        .scalar()
        or 0
    ) + 1
    row = ProjectInstructionRevision(
        revision_id=uuid.uuid4(),
        project_id=project_id,
        user_id=account_id,
        revision=next_revision,
        content=content.strip(),
        status="draft",
        source_provider=tokens[0],
        logical_source=tokens[1],
        source_project_id=tokens[2],
    )
    session.add(row)
    session.flush()
    return _revision_dict(row)


def activate_project_instruction_draft(
    session,
    *,
    account_id: str,
    project_id: int,
    revision_id: str,
    expected_active_revision: int,
) -> dict[str, Any]:
    _project_for_owner(session, account_id, project_id, write=True)
    active = (
        session.query(ProjectInstructionRevision)
        .filter_by(project_id=project_id, user_id=account_id, status="active")
        .with_for_update()
        .one_or_none()
    )
    current_revision = active.revision if active is not None else 0
    if type(expected_active_revision) is not int or expected_active_revision != current_revision:
        raise ProjectInstructionError("revision_conflict")
    try:
        target_id = uuid.UUID(revision_id)
    except (TypeError, ValueError, AttributeError):
        raise ProjectInstructionError("instruction_draft_not_found") from None
    target = (
        session.query(ProjectInstructionRevision)
        .filter_by(
            revision_id=target_id,
            project_id=project_id,
            user_id=account_id,
            status="draft",
        )
        .with_for_update()
        .one_or_none()
    )
    if target is None:
        raise ProjectInstructionError("instruction_draft_not_found")
    if active is not None:
        active.status = "superseded"
        session.flush()
    target.status = "active"
    session.flush()
    return _revision_dict(target)


def get_pinned_project_instruction(
    session,
    *,
    account_id: str,
    project_id: int,
    revision_id: str,
) -> dict[str, Any] | None:
    try:
        parsed_id = uuid.UUID(revision_id)
    except (TypeError, ValueError, AttributeError):
        return None
    row = (
        session.query(ProjectInstructionRevision)
        .filter_by(
            revision_id=parsed_id,
            project_id=project_id,
            user_id=account_id,
        )
        .one_or_none()
    )
    return _revision_dict(row) if row is not None else None


@contextmanager
def _database_session(chatlog_db):
    sa_session = getattr(chatlog_db, "_sa_session", None)
    if callable(sa_session):
        with sa_session() as session:
            yield session
        return
    session = chatlog_db.get_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def read_project_instructions_for_owner(
    chatlog_db, *, account_id: str, project_id: int
) -> dict[str, Any]:
    with _database_session(chatlog_db) as session:
        return read_project_instructions(
            session, account_id=account_id, project_id=project_id
        )


def write_project_instructions_for_owner(
    chatlog_db,
    *,
    account_id: str,
    project_id: int,
    content: str,
    expected_revision: int,
) -> dict[str, Any]:
    with _database_session(chatlog_db) as session:
        write_active_project_instructions(
            session,
            account_id=account_id,
            project_id=project_id,
            content=content,
            expected_revision=expected_revision,
        )
        return read_project_instructions(
            session, account_id=account_id, project_id=project_id
        )


def activate_project_instruction_draft_for_owner(
    chatlog_db,
    *,
    account_id: str,
    project_id: int,
    revision_id: str,
    expected_active_revision: int,
) -> dict[str, Any]:
    with _database_session(chatlog_db) as session:
        activate_project_instruction_draft(
            session,
            account_id=account_id,
            project_id=project_id,
            revision_id=revision_id,
            expected_active_revision=expected_active_revision,
        )
        return read_project_instructions(
            session, account_id=account_id, project_id=project_id
        )


def get_pinned_project_instruction_for_owner(
    chatlog_db,
    *,
    account_id: str,
    project_id: int,
    revision_id: str,
) -> dict[str, Any] | None:
    with _database_session(chatlog_db) as session:
        return get_pinned_project_instruction(
            session,
            account_id=account_id,
            project_id=project_id,
            revision_id=revision_id,
        )
