"""Bind current verified assets to native attachment occurrences."""

import sqlalchemy as sa
from alembic import op

revision = "fb390e27d614"
down_revision = "f4b73d8a2c10"
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint(
        "uq_structured_mapping_scope",
        "structured_document_mappings",
        ["document_id", "user_id", "project_id"],
    )
    op.create_unique_constraint(
        "uq_media_asset_custody_scope", "media_assets", ["id", "user_id", "project_id"]
    )
    op.create_table(
        "structured_attachment_custody",
        sa.Column("document_id", sa.String(36), primary_key=True),
        sa.Column("path_hash", sa.String(64), primary_key=True),
        sa.Column("occurrence_path", sa.JSON, nullable=False),
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column("project_id", sa.Integer, nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("reason", sa.String(40)),
        sa.Column("retryable", sa.Boolean, nullable=False),
        sa.Column("asset_id", sa.String(36)),
        sa.Column("verified_at", sa.TIMESTAMP(timezone=True)),
        sa.Column("source_evidence", sa.JSON, nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id", "user_id", "project_id"],
            [
                "structured_document_mappings.document_id",
                "structured_document_mappings.user_id",
                "structured_document_mappings.project_id",
            ],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["asset_id", "user_id", "project_id"],
            ["media_assets.id", "media_assets.user_id", "media_assets.project_id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "(state = 'verified' AND asset_id IS NOT NULL AND verified_at IS NOT NULL AND reason IS NULL AND NOT retryable) OR "
            "(state IN ('unavailable','policy_excluded','failed') AND asset_id IS NULL AND verified_at IS NULL AND reason IS NOT NULL AND "
            "reason IN ('external_source','unqualified_origin','source_unavailable','source_continuity_unverified','provider_denied',"
            "'provider_throttled','transfer_failed','integrity_failed','unsupported_media','budget_exhausted','storage_failed'))",
            name="ck_structured_custody_result",
        ),
    )


def downgrade():
    op.execute("LOCK TABLE structured_attachment_custody IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM structured_attachment_custody)")
    ):
        raise RuntimeError("Downgrade would discard structured attachment custody")
    op.drop_table("structured_attachment_custody")
    op.drop_constraint("uq_media_asset_custody_scope", "media_assets", type_="unique")
    op.drop_constraint(
        "uq_structured_mapping_scope", "structured_document_mappings", type_="unique"
    )
