"""Add immutable, creation-bound native message origin custody."""

import sqlalchemy as sa
from alembic import op

revision = "f6d9b2c4a701"
down_revision = "e4b7c2d9a601"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column("native_origin_custody", sa.Text(), nullable=True),
    )
    op.create_check_constraint(
        "ck_chat_messages_native_origin_role",
        "chat_messages",
        """
native_origin_custody IS NULL OR COALESCE(
    (native_origin_custody = 'native_user_v1' AND role = 'user')
    OR (native_origin_custody = 'native_assistant_attempt_v1' AND role = 'assistant'),
    FALSE
)
        """,
    )
    op.create_check_constraint(
        "ck_chat_messages_native_origin_assertion",
        "chat_messages",
        """
CASE WHEN native_origin_custody IS NULL THEN TRUE ELSE
CASE
    WHEN jsonb_typeof(extra_meta->'message_origin') = 'object'
        AND jsonb_typeof(extra_meta->'message_origin'->'version') = 'number'
        AND extra_meta->'message_origin'->'version' = '1'::jsonb
        AND extra_meta->'message_origin'->'origin_system' = '"codexify"'::jsonb
        AND jsonb_typeof(extra_meta->'message_origin'->'asserted_at') = 'string'
        AND extra_meta->'message_origin'->>'asserted_at' ~
            '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$'
    THEN (extra_meta->'message_origin'->>'asserted_at')::timestamptz IS NOT NULL
    ELSE FALSE
END
END
        """,
    )
    op.execute("""
CREATE FUNCTION chat_message_origin_custody_immutable()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.native_origin_custody IS DISTINCT FROM OLD.native_origin_custody
       OR (OLD.native_origin_custody IS NOT NULL AND (
           ROW(NEW.id, NEW.thread_id, NEW.user_id, NEW.role)
               IS DISTINCT FROM ROW(OLD.id, OLD.thread_id, OLD.user_id, OLD.role)
           OR (NEW.extra_meta->'message_origin')
               IS DISTINCT FROM (OLD.extra_meta->'message_origin')
       )) THEN
        RAISE EXCEPTION 'Native message origin custody is immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$
    """)
    op.execute("""
CREATE TRIGGER chat_message_origin_custody_immutable
BEFORE UPDATE ON chat_messages
FOR EACH ROW EXECUTE FUNCTION chat_message_origin_custody_immutable()
    """)


def downgrade() -> None:
    # Hold the table through the check and DDL so native writers cannot race it.
    op.execute("LOCK TABLE chat_messages IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM chat_messages WHERE native_origin_custody IS NOT NULL
            ) THEN
                RAISE EXCEPTION 'Cannot remove existing native message origin custody'
                    USING ERRCODE = '23514';
            END IF;
        END;
        $$;
        """)
    op.execute("DROP TRIGGER chat_message_origin_custody_immutable ON chat_messages")
    op.execute("DROP FUNCTION chat_message_origin_custody_immutable()")
    op.drop_constraint(
        "ck_chat_messages_native_origin_assertion", "chat_messages", type_="check"
    )
    op.drop_constraint(
        "ck_chat_messages_native_origin_role", "chat_messages", type_="check"
    )
    op.drop_column("chat_messages", "native_origin_custody")
