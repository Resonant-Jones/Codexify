"""Order cancellation and private Recall admission on the accepted attempt.

Join the published witness index and the current mainline without rewriting
either history. Existing rows have no claim and no cancellation intent.
"""

import sqlalchemy as sa
from alembic import op

revision = "e45a20261222"
down_revision = ("28f81267de53", "c43a20261217")
branch_labels = None
depends_on = None

TABLE = "chat_completion_attempts"


# Keep explicit PostgreSQL metadata creation and migrated attempts equivalent.
CUSTODY_DDL = (
    """
    CREATE OR REPLACE FUNCTION guard_chat_attempt_admission() RETURNS trigger
    LANGUAGE plpgsql AS $$ BEGIN
      IF (OLD.cancel_requested_at IS NOT NULL AND
          NEW.cancel_requested_at IS DISTINCT FROM OLD.cancel_requested_at)
        OR (OLD.recall_admitted_at IS NOT NULL AND
          NEW.recall_admitted_at IS DISTINCT FROM OLD.recall_admitted_at) THEN
        RAISE EXCEPTION 'chat attempt control facts are monotonic';
      END IF;
      IF OLD.recall_admitted_at IS NULL AND NEW.recall_admitted_at IS NOT NULL
        AND (NEW.cancel_requested_at IS NOT NULL OR NEW.accepted_at IS NULL
             OR NEW.terminal_event_type IS NOT NULL
             OR NEW.completed_message_id IS NOT NULL
             OR NEW.tool_checkpoint_at IS NULL) THEN
        RAISE EXCEPTION 'chat attempt unavailable for admission';
      END IF;
      RETURN NEW;
    END $$
    """,
    (
        "CREATE TRIGGER chat_attempt_admission_monotonic BEFORE UPDATE "
        "ON chat_completion_attempts FOR EACH ROW "
        "EXECUTE FUNCTION guard_chat_attempt_admission()"
    ),
)


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '2s'")
    for name in ("cancel_requested_at", "recall_admitted_at"):
        op.add_column(TABLE, sa.Column(name, sa.DateTime(timezone=True), nullable=True))
    for statement in CUSTODY_DDL:
        op.execute(statement)


def downgrade() -> None:
    # The transactional DDL locks out writers before the check. A refusal
    # rolls back the trigger drop too. Never silently forget a consumed claim.
    op.execute("SET LOCAL lock_timeout = '2s'")
    op.execute("SET LOCAL statement_timeout = '5s'")
    op.execute(
        "DROP TRIGGER chat_attempt_admission_monotonic ON chat_completion_attempts"
    )
    if (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT EXISTS (SELECT 1 FROM chat_completion_attempts "
                "WHERE cancel_requested_at IS NOT NULL OR recall_admitted_at IS NOT NULL)"
            )
        )
        .scalar_one()
    ):
        raise RuntimeError("Cannot discard chat attempt control facts")
    op.execute("DROP FUNCTION guard_chat_attempt_admission()")
    op.drop_column(TABLE, "recall_admitted_at")
    op.drop_column(TABLE, "cancel_requested_at")
