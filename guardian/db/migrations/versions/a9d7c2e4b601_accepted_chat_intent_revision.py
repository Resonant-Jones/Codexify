"""Bind authenticated chat intent to its accepted source revision."""

import sqlalchemy as sa
from alembic import op

revision = "a9d7c2e4b601"
down_revision = "c4e9b1a7d263"
branch_labels = None
depends_on = None

TABLE = "chat_completion_attempts"
COLUMN = "accepted_intent_revision"
CHECK = "ck_chat_attempt_intent_revision"
INDEX = "ix_chat_attempt_bound_intent_source"
REVISION_CHECK_SQL = """
accepted_intent_revision IS NULL OR (
    accepted_account_id IS NOT NULL AND length(trim(accepted_account_id)) > 0
    AND accepted_user_message_id IS NOT NULL AND accepted_user_message_id > 0
    AND length(accepted_intent_revision) = 33
    AND substr(accepted_intent_revision, 1, 1) = {version_byte}
)
"""
REVISION_CHECK = REVISION_CHECK_SQL.format(version_byte="decode('01', 'hex')")

# Also used for explicit PostgreSQL metadata initialization. Keep this versioned
# DDL independent of application code so historical upgrades stay reproducible.
CUSTODY_DDL = (
    """
    CREATE OR REPLACE FUNCTION chat_attempt_intent_immutable() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        IF OLD.accepted_intent_revision IS NOT NULL AND
            (NEW.request_id, NEW.backend_task_id, NEW.thread_id, NEW.turn_id,
             NEW.accepted_account_id, NEW.accepted_user_message_id) IS DISTINCT FROM
            (OLD.request_id, OLD.backend_task_id, OLD.thread_id, OLD.turn_id,
             OLD.accepted_account_id, OLD.accepted_user_message_id) THEN
            RAISE EXCEPTION 'Accepted intent binding is immutable' USING ERRCODE = '23514';
        END IF;
        IF NEW.accepted_intent_revision IS DISTINCT FROM OLD.accepted_intent_revision THEN
            -- Only cleanup nested inside physical source deletion can clear custody.
            IF NEW.accepted_intent_revision IS NULL AND pg_trigger_depth() > 1
                AND NOT EXISTS (SELECT 1 FROM chat_messages WHERE id = OLD.accepted_user_message_id)
            THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'Accepted intent revision is immutable' USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END $$;
    """,
    """
    CREATE OR REPLACE TRIGGER chat_attempt_intent_immutable BEFORE UPDATE ON chat_completion_attempts
    FOR EACH ROW EXECUTE FUNCTION chat_attempt_intent_immutable()
    """,
    """
    CREATE OR REPLACE FUNCTION erase_deleted_chat_intent_revisions() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        UPDATE chat_completion_attempts a SET accepted_intent_revision = NULL
          FROM deleted_sources s
         WHERE a.accepted_user_message_id = s.id AND a.accepted_intent_revision IS NOT NULL;
        RETURN NULL;
    END $$;
    """,
    """
    CREATE OR REPLACE TRIGGER erase_deleted_chat_intent_revisions AFTER DELETE ON chat_messages
    REFERENCING OLD TABLE AS deleted_sources
    FOR EACH STATEMENT EXECUTE FUNCTION erase_deleted_chat_intent_revisions()
    """,
)


def upgrade() -> None:
    op.add_column(TABLE, sa.Column(COLUMN, sa.LargeBinary(), nullable=True))
    op.create_check_constraint(CHECK, TABLE, REVISION_CHECK)
    op.create_index(
        INDEX,
        TABLE,
        ["accepted_user_message_id"],
        postgresql_where=sa.text("accepted_intent_revision IS NOT NULL"),
    )
    for statement in CUSTODY_DDL:
        op.execute(statement)


def downgrade() -> None:
    # Serialize the check and column removal with every insert, update and delete.
    op.execute(
        "LOCK TABLE chat_messages, chat_completion_attempts IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM chat_completion_attempts WHERE accepted_intent_revision IS NOT NULL) THEN
                RAISE EXCEPTION 'Downgrade refused while accepted intent custody exists' USING ERRCODE = '23514';
            END IF;
        END $$;
        """)
    op.execute("DROP TRIGGER erase_deleted_chat_intent_revisions ON chat_messages")
    op.execute("DROP FUNCTION erase_deleted_chat_intent_revisions()")
    op.execute("DROP TRIGGER chat_attempt_intent_immutable ON chat_completion_attempts")
    op.execute("DROP FUNCTION chat_attempt_intent_immutable()")
    op.drop_index(INDEX, table_name=TABLE)
    op.drop_constraint(CHECK, TABLE, type_="check")
    op.drop_column(TABLE, COLUMN)
