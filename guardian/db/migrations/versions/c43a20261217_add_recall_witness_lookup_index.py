"""Add a selective lookup for canonical completion-attempt witnesses.

PostgreSQL builds concurrently outside the Alembic transaction. A failed
concurrent build can leave an invalid index; operators must inspect and drop
that index concurrently before retrying, rather than treating it as valid.
"""

from alembic import op
import sqlalchemy as sa

revision = "c43a20261217"
down_revision = "7be58bd22104"
branch_labels = None
depends_on = None

INDEX = "ix_chat_completion_attempts_recall_witness"


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.create_index(
                INDEX,
                "chat_completion_attempts",
                ["completed_message_id"],
                postgresql_where=sa.text("completed_message_id IS NOT NULL"),
                postgresql_concurrently=True,
            )
    else:
        op.create_index(
            INDEX,
            "chat_completion_attempts",
            ["completed_message_id"],
            sqlite_where=sa.text("completed_message_id IS NOT NULL"),
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.drop_index(
                INDEX,
                table_name="chat_completion_attempts",
                postgresql_concurrently=True,
            )
    else:
        op.drop_index(INDEX, table_name="chat_completion_attempts")
