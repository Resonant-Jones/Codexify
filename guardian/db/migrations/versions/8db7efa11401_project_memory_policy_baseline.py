"""Persist the inactive, revisioned Project memory policy."""

import json

import sqlalchemy as sa
from alembic import op

revision = "8db7efa11401"
down_revision = "e4b7c2d9a601"
branch_labels = None
depends_on = None

_POLICY_CHECK = "projects_memory_policy_check"
_COLUMNS = (
    ("memory_policy_mode", sa.String(32)),
    ("memory_policy_version", sa.Integer()),
    ("memory_policy_revision", sa.BigInteger()),
    ("memory_policy_last_strict_revision", sa.BigInteger()),
)


def _owner_is_proven(user_id: str, description: str | None) -> bool:
    # Freeze the relevant ADR-081 conflict check at this migration revision.
    # A pre-feature 'local' row has no canonical non-legacy owner proof here.
    if not user_id or user_id != user_id.strip() or user_id == "local":
        return False
    try:
        payload = json.loads(description or "")
    except ValueError:
        return True  # Plain human descriptions carry no ownership assertion.
    except RecursionError:
        return False
    if isinstance(payload, dict) and payload.get("__codexify_project_owner__") is True:
        return str(payload.get("owner_user_id") or "").strip() == user_id
    return True


def upgrade() -> None:
    # PostgreSQL would otherwise fill historical rows when adding defaults.
    for name, column_type in _COLUMNS:
        op.add_column("projects", sa.Column(name, column_type, nullable=True))

    connection = op.get_bind()
    rows = connection.execute(sa.text("""
        SELECT projects.id, projects.user_id, projects.description
        FROM projects JOIN users ON users.id = projects.user_id
    """)).mappings()
    backfill = sa.text("""
        UPDATE projects
        SET memory_policy_mode = 'global', memory_policy_version = 1,
            memory_policy_revision = 1
        WHERE id IN :ids
    """).bindparams(sa.bindparam("ids", expanding=True))
    for batch in rows.partitions(500):
        proven_ids = [
            row["id"]
            for row in batch
            if _owner_is_proven(row["user_id"], row["description"])
        ]
        if proven_ids:
            connection.execute(backfill, {"ids": proven_ids})

    op.alter_column(
        "projects", "memory_policy_mode", server_default=sa.text("'global'")
    )
    op.alter_column("projects", "memory_policy_version", server_default=sa.text("1"))
    op.alter_column("projects", "memory_policy_revision", server_default=sa.text("1"))
    op.create_check_constraint(
        _POLICY_CHECK,
        "projects",
        "(memory_policy_mode IS NULL AND memory_policy_version IS NULL "
        "AND memory_policy_revision IS NULL AND memory_policy_last_strict_revision IS NULL) OR "
        "(memory_policy_mode IS NOT NULL AND memory_policy_version IS NOT NULL "
        "AND memory_policy_version >= 1 AND memory_policy_revision IS NOT NULL "
        "AND ((memory_policy_last_strict_revision IS NULL AND memory_policy_revision = 1 "
        "AND memory_policy_mode = 'global') "
        "OR (memory_policy_last_strict_revision IS NOT NULL "
        "AND memory_policy_last_strict_revision >= 2 AND "
        "((memory_policy_mode = 'global' "
        "AND memory_policy_last_strict_revision < memory_policy_revision) OR "
        "(memory_policy_mode = 'project_only' "
        "AND memory_policy_last_strict_revision = memory_policy_revision)))))",
    )


def downgrade() -> None:
    connection = op.get_bind()
    # Hold the lock through column removal so a concurrent write cannot pass
    # between the history check and the downgrade.
    connection.execute(sa.text("LOCK TABLE projects IN ACCESS EXCLUSIVE MODE"))
    has_policy_history = connection.execute(sa.text("""
        SELECT EXISTS (
            SELECT 1 FROM projects
            WHERE memory_policy_revision > 1 OR memory_policy_last_strict_revision IS NOT NULL
               OR memory_policy_version <> 1 OR memory_policy_mode <> 'global'
        )
    """)).scalar_one()
    if has_policy_history:
        raise RuntimeError(
            "Cannot downgrade: Project memory policy history would be lost"
        )
    op.drop_constraint(_POLICY_CHECK, "projects", type_="check")
    for name, _ in reversed(_COLUMNS):
        op.drop_column("projects", name)
