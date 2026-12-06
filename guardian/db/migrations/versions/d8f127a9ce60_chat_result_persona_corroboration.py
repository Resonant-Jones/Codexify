"""Bind worker corroboration to the assistant created for one exact request."""

import sqlalchemy as sa
from alembic import op

revision = "d8f127a9ce60"
down_revision = "f2a6b1c9d704"
branch_labels = None
depends_on = None

TABLE = "chat_messages"
COLUMN = "persona_execution_witness"
CHECK = "ck_chat_message_persona_execution"
SHAPE = (
    "persona_execution_witness IS NULL OR "
    "(role = 'assistant' AND native_origin_custody IS NOT NULL AND "
    "native_origin_custody = 'native_assistant_attempt_v1' AND "
    "substr(persona_execution_witness, 1, 3) = 'v1:' AND "
    "length(persona_execution_witness) BETWEEN 4 AND 131)"
)
DDL = (
    """
    CREATE FUNCTION chat_result_persona_immutable() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        IF NEW.persona_execution_witness IS DISTINCT FROM OLD.persona_execution_witness
           OR (OLD.persona_execution_witness IS NOT NULL AND
               (NEW.id, NEW.thread_id, NEW.user_id) IS DISTINCT FROM
               (OLD.id, OLD.thread_id, OLD.user_id)) THEN
            RAISE EXCEPTION 'Assistant Persona execution is immutable' USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END $$;
    """,
    """
    CREATE TRIGGER chat_result_persona_immutable BEFORE UPDATE ON chat_messages
    FOR EACH ROW EXECUTE FUNCTION chat_result_persona_immutable()
    """,
)


def upgrade() -> None:
    op.add_column(TABLE, sa.Column(COLUMN, sa.Text(), nullable=True))
    op.create_check_constraint(CHECK, TABLE, SHAPE)
    for statement in DDL:
        op.execute(statement)


def downgrade() -> None:
    op.execute("LOCK TABLE chat_messages IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM chat_messages WHERE persona_execution_witness IS NOT NULL) THEN
                RAISE EXCEPTION 'Downgrade refused while Persona execution exists' USING ERRCODE = '23514';
            END IF;
        END $$;
    """)
    op.execute("DROP TRIGGER chat_result_persona_immutable ON chat_messages")
    op.execute("DROP FUNCTION chat_result_persona_immutable()")
    op.drop_constraint(CHECK, TABLE, type_="check")
    op.drop_column(TABLE, COLUMN)
