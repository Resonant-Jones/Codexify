"""Persist owned Project instruction revisions and admission references."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "9c4e1b7a62d3"
down_revision = "7be58bd22104"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "project_instruction_revisions",
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("source_provider", sa.String(length=32), nullable=True),
        sa.Column("logical_source", sa.String(length=255), nullable=True),
        sa.Column("source_project_id", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("revision_id", name="pk_project_instruction_revisions"),
        sa.ForeignKeyConstraint(
            ["project_id", "user_id"],
            ["projects.id", "projects.user_id"],
            ondelete="CASCADE",
            name="fk_project_instruction_revision_owner",
        ),
        sa.UniqueConstraint(
            "project_id", "user_id", "revision",
            name="uq_project_instruction_revision_number",
        ),
        sa.UniqueConstraint(
            "revision_id", "project_id", "user_id",
            name="uq_project_instruction_revision_scope",
        ),
        sa.CheckConstraint(
            "revision > 0 AND status IN ('active', 'draft', 'superseded')",
            name="ck_project_instruction_revision_state",
        ),
        sa.CheckConstraint(
            "(source_provider IS NULL AND logical_source IS NULL AND source_project_id IS NULL) OR "
            "(source_provider IS NOT NULL AND logical_source IS NOT NULL AND source_project_id IS NOT NULL)",
            name="ck_project_instruction_revision_source_shape",
        ),
    )
    op.create_index(
        "uq_project_instruction_one_active",
        "project_instruction_revisions",
        ["project_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "uq_project_instruction_source_identity",
        "project_instruction_revisions",
        [
            "project_id",
            "user_id",
            "source_provider",
            "logical_source",
            "source_project_id",
        ],
        unique=True,
        postgresql_where=sa.text("source_provider IS NOT NULL"),
    )
    op.execute(
        """
        CREATE FUNCTION project_instruction_revision_immutable() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF (NEW.revision_id, NEW.project_id, NEW.user_id, NEW.revision,
                NEW.content, NEW.source_provider, NEW.logical_source,
                NEW.source_project_id, NEW.created_at)
               IS DISTINCT FROM
               (OLD.revision_id, OLD.project_id, OLD.user_id, OLD.revision,
                OLD.content, OLD.source_provider, OLD.logical_source,
                OLD.source_project_id, OLD.created_at) THEN
                RAISE EXCEPTION 'Project instruction revision content is immutable'
                    USING ERRCODE = '23514';
            END IF;
            IF NEW.status IS DISTINCT FROM OLD.status AND NOT (
                (OLD.status = 'active' AND NEW.status = 'superseded') OR
                (OLD.status = 'draft' AND NEW.status IN ('active', 'superseded'))
            ) THEN
                RAISE EXCEPTION 'Invalid Project instruction revision transition'
                    USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER project_instruction_revision_immutable
        BEFORE UPDATE ON project_instruction_revisions
        FOR EACH ROW EXECUTE FUNCTION project_instruction_revision_immutable()
        """
    )

    op.add_column(
        "chat_completion_attempts",
        sa.Column("accepted_project_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "chat_completion_attempts",
        sa.Column(
            "accepted_project_instruction_revision_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_check_constraint(
        "ck_chat_attempt_project_instruction_snapshot_pair",
        "chat_completion_attempts",
        "(accepted_project_id IS NULL AND accepted_project_instruction_revision_id IS NULL) OR "
        "(accepted_project_id IS NOT NULL AND accepted_project_instruction_revision_id IS NOT NULL "
        "AND accepted_account_id IS NOT NULL)",
    )
    op.create_foreign_key(
        "fk_chat_attempt_project_instruction_snapshot",
        "chat_completion_attempts",
        "project_instruction_revisions",
        [
            "accepted_project_instruction_revision_id",
            "accepted_project_id",
            "accepted_account_id",
        ],
        ["revision_id", "project_id", "user_id"],
        ondelete="RESTRICT",
    )
    op.execute(
        """
        CREATE FUNCTION chat_attempt_project_instruction_immutable() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.accepted_project_id IS DISTINCT FROM OLD.accepted_project_id OR
               NEW.accepted_project_instruction_revision_id IS DISTINCT FROM
                   OLD.accepted_project_instruction_revision_id THEN
                RAISE EXCEPTION 'Accepted Project instruction snapshot is immutable'
                    USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER chat_attempt_project_instruction_immutable
        BEFORE UPDATE ON chat_completion_attempts
        FOR EACH ROW EXECUTE FUNCTION chat_attempt_project_instruction_immutable()
        """
    )


def downgrade() -> None:
    op.execute("LOCK TABLE chat_completion_attempts IN ACCESS EXCLUSIVE MODE")
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (
                SELECT 1 FROM chat_completion_attempts
                WHERE accepted_project_instruction_revision_id IS NOT NULL
            ) OR EXISTS (
                SELECT 1 FROM project_instruction_revisions
            ) THEN
                RAISE EXCEPTION 'Downgrade refused while Project instruction state exists'
                    USING ERRCODE = '23514';
            END IF;
        END $$
        """
    )
    op.execute(
        "DROP TRIGGER chat_attempt_project_instruction_immutable ON chat_completion_attempts"
    )
    op.execute("DROP FUNCTION chat_attempt_project_instruction_immutable()")
    op.drop_constraint(
        "fk_chat_attempt_project_instruction_snapshot",
        "chat_completion_attempts",
        type_="foreignkey",
    )
    op.drop_constraint(
        "ck_chat_attempt_project_instruction_snapshot_pair",
        "chat_completion_attempts",
        type_="check",
    )
    op.drop_column(
        "chat_completion_attempts", "accepted_project_instruction_revision_id"
    )
    op.drop_column("chat_completion_attempts", "accepted_project_id")
    op.execute(
        "DROP TRIGGER project_instruction_revision_immutable ON project_instruction_revisions"
    )
    op.execute("DROP FUNCTION project_instruction_revision_immutable()")
    op.drop_index(
        "uq_project_instruction_source_identity",
        table_name="project_instruction_revisions",
    )
    op.drop_index(
        "uq_project_instruction_one_active",
        table_name="project_instruction_revisions",
    )
    op.drop_table("project_instruction_revisions")
