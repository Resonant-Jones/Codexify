"""Bind structured-content import intent to the existing account-import job."""

import sqlalchemy as sa
from alembic import op

revision = "c1a2b3d4e5f6"
down_revision = "fb390e27d614"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "openai_account_import_jobs",
        sa.Column("structured_admission_key", sa.String(length=255), nullable=True),
    )
    op.drop_constraint(
        "openai_account_import_jobs_declared_counts_check",
        "openai_account_import_jobs",
        type_="check",
    )
    op.create_check_constraint(
        "openai_account_import_jobs_declared_counts_check",
        "openai_account_import_jobs",
        "((source_system IN ('openai','anthropic') AND total_file_count > 0) "
        "OR (source_system = 'notion' AND total_file_count = 0)) "
        "AND total_byte_count >= 0",
    )
    op.create_check_constraint(
        "ck_openai_import_jobs_structured_admission_key",
        "openai_account_import_jobs",
        "(source_system = 'notion' AND structured_admission_key IS NOT NULL) "
        "OR (source_system <> 'notion' AND structured_admission_key IS NULL)",
    )
    op.create_unique_constraint(
        "uq_openai_import_jobs_structured_admission_owner_key",
        "openai_account_import_jobs",
        ["user_id", "structured_admission_key"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    structured_rows = bind.execute(
        sa.text(
            "SELECT count(*) FROM openai_account_import_jobs WHERE source_system = 'notion'"
        )
    ).scalar_one()
    if structured_rows:
        raise RuntimeError(
            "Refusing to discard durable structured-content import admissions"
        )
    op.drop_constraint(
        "uq_openai_import_jobs_structured_admission_owner_key",
        "openai_account_import_jobs",
        type_="unique",
    )
    op.drop_constraint(
        "ck_openai_import_jobs_structured_admission_key",
        "openai_account_import_jobs",
        type_="check",
    )
    op.drop_constraint(
        "openai_account_import_jobs_declared_counts_check",
        "openai_account_import_jobs",
        type_="check",
    )
    op.create_check_constraint(
        "openai_account_import_jobs_declared_counts_check",
        "openai_account_import_jobs",
        "total_file_count > 0 AND total_byte_count >= 0",
    )
    op.drop_column("openai_account_import_jobs", "structured_admission_key")
