"""Bind structured snapshot receipts and source mappings to Guardian documents."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "f4b73d8a2c10"
down_revision = "4f89a1c72e6d"
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint(
        "uq_uploaded_doc_scope", "uploaded_documents", ["id", "user_id", "project_id"]
    )
    op.create_table(
        "structured_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column("project_id", sa.Integer, nullable=False),
        sa.Column("admission_key", sa.String(128), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("document_count", sa.Integer, nullable=False),
        sa.Column("receipt", JSONB, nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id", "user_id"],
            ["projects.id", "projects.user_id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("user_id", "admission_key", name="uq_structured_admission"),
        sa.UniqueConstraint(
            "id", "user_id", "project_id", name="uq_structured_snapshot_scope"
        ),
        sa.CheckConstraint(
            "document_count > 0", name="ck_structured_snapshot_nonempty"
        ),
    )
    op.create_table(
        "structured_document_mappings",
        sa.Column("document_id", sa.String(36), primary_key=True),
        sa.Column("snapshot_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column("project_id", sa.Integer, nullable=False),
        sa.Column("source_kind", sa.String(32), nullable=False),
        sa.Column("source_id", sa.Text, nullable=False),
        sa.ForeignKeyConstraint(
            ["snapshot_id", "user_id", "project_id"],
            [
                "structured_snapshots.id",
                "structured_snapshots.user_id",
                "structured_snapshots.project_id",
            ],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_id", "user_id", "project_id"],
            [
                "uploaded_documents.id",
                "uploaded_documents.user_id",
                "uploaded_documents.project_id",
            ],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "snapshot_id", "source_kind", "source_id", name="uq_structured_source"
        ),
    )
    op.execute(
        """
        CREATE FUNCTION guard_structured_identity_update() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Structured admission evidence is immutable'; END $$;
    """
    )
    for table in ("structured_snapshots", "structured_document_mappings"):
        op.execute(
            f"CREATE TRIGGER immutable_structured_identity BEFORE UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION guard_structured_identity_update()"
        )


def downgrade():
    op.execute(
        "LOCK TABLE structured_snapshots, structured_document_mappings IN ACCESS EXCLUSIVE MODE"
    )
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM structured_snapshots)")
    ):
        raise RuntimeError("Downgrade would discard retained structured snapshots")
    op.drop_table("structured_document_mappings")
    op.drop_table("structured_snapshots")
    op.execute("DROP FUNCTION guard_structured_identity_update()")
    op.drop_constraint("uq_uploaded_doc_scope", "uploaded_documents", type_="unique")
