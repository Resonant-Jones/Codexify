"""Add owner-scoped external Project identity bindings."""

import sqlalchemy as sa
from alembic import op

revision = "d14a7c6e58b1"
down_revision = "9c4e1b7a62d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "imported_project_bindings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("logical_source", sa.String(length=255), nullable=False),
        sa.Column("source_project_id", sa.String(length=255), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_imported_project_bindings"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], ondelete="CASCADE",
            name="fk_imported_project_binding_user",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], ondelete="SET NULL",
            name="fk_imported_project_binding_project",
        ),
        sa.UniqueConstraint(
            "user_id",
            "provider",
            "logical_source",
            "source_project_id",
            name="uq_imported_project_binding_source",
        ),
        sa.CheckConstraint(
            "length(provider) > 0 AND length(logical_source) > 0 "
            "AND length(source_project_id) > 0",
            name="ck_imported_project_binding_source_tokens",
        ),
    )
    op.create_index(
        "ix_imported_project_bindings_project_id",
        "imported_project_bindings",
        ["project_id"],
    )


def downgrade() -> None:
    # A live mapping is the only durable link from source identity to a user's
    # imported Project. Refuse rollback while mappings exist rather than
    # silently orphaning Projects or making a later replay create duplicates.
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM imported_project_bindings) THEN
                RAISE EXCEPTION 'Downgrade refused while external Project bindings exist'
                    USING ERRCODE = '23514';
            END IF;
        END $$
        """
    )
    # Projects and their threads/documents remain ordinary user-owned records.
    op.drop_index(
        "ix_imported_project_bindings_project_id",
        table_name="imported_project_bindings",
    )
    op.drop_table("imported_project_bindings")
