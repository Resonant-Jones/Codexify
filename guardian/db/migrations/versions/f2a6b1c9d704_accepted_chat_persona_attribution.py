"""Capture the accepted Persona selection on its native chat attempt."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "f2a6b1c9d704"
down_revision = "4f89a1c72e6d"
branch_labels = None
depends_on = None

TABLE = "chat_completion_attempts"
COLUMN = "accepted_persona_attribution"
CHECK = "ck_chat_attempt_persona_attribution"
_KEYS = (
    "ARRAY['version','profile_id','profile_revision','persona_subject_id','binding_id']"
)
SHAPE = f"""
{COLUMN} IS NULL OR (
    jsonb_typeof({COLUMN}) = 'object'
    AND {COLUMN} ?& {_KEYS}
    AND {COLUMN} - {_KEYS} = '{{}}'::jsonb
    AND {COLUMN}->'version' = '1'::jsonb AND {COLUMN}->>'version' = '1'
    AND ({COLUMN}->'profile_id' = 'null'::jsonb OR (
        jsonb_typeof({COLUMN}->'profile_id') = 'string'
        AND {COLUMN}->>'profile_id' ~ '[^[:space:]]'
    ))
    AND ({COLUMN}->'profile_revision' = 'null'::jsonb OR (
        {COLUMN}->>'profile_id' IS NOT NULL
        AND jsonb_typeof({COLUMN}->'profile_revision') = 'number'
        AND {COLUMN}->>'profile_revision' ~ '^[1-9][0-9]*$'
    ))
    AND CASE WHEN accepted_account_id IS NOT NULL AND {COLUMN}->>'profile_revision' IS NOT NULL
        THEN jsonb_typeof({COLUMN}->'persona_subject_id') = 'string'
             AND jsonb_typeof({COLUMN}->'binding_id') = 'string'
        ELSE {COLUMN}->'persona_subject_id' = 'null'::jsonb AND {COLUMN}->'binding_id' = 'null'::jsonb
    END
)
"""

# Shared with explicit PostgreSQL metadata initialization, like intent custody.
CUSTODY_DDL = (
    """
    CREATE OR REPLACE FUNCTION chat_attempt_persona_custody() RETURNS trigger
    LANGUAGE plpgsql AS $$
    DECLARE
        attribution jsonb := NEW.accepted_persona_attribution;
    BEGIN
        IF TG_OP = 'UPDATE' THEN
            IF attribution IS DISTINCT FROM OLD.accepted_persona_attribution OR
                (attribution IS NOT NULL AND
                 (NEW.request_id, NEW.backend_task_id, NEW.thread_id, NEW.turn_id,
                  NEW.created_at, NEW.accepted_account_id) IS DISTINCT FROM
                 (OLD.request_id, OLD.backend_task_id, OLD.thread_id, OLD.turn_id,
                  OLD.created_at, OLD.accepted_account_id)) THEN
                RAISE EXCEPTION 'Accepted Persona attribution is immutable' USING ERRCODE = '23514';
            END IF;
        ELSIF attribution->>'binding_id' IS NOT NULL THEN
            PERFORM 1 FROM persona_subject_bindings b
                JOIN persona_subjects s ON s.persona_subject_id = b.persona_subject_id
                JOIN persona_profile_bindings p ON p.profile_id = b.ref_id
                JOIN persona_profile_revisions r ON r.profile_id = p.profile_id
                JOIN chat_threads t ON t.id = NEW.thread_id
            WHERE b.binding_id = attribution->>'binding_id'
                AND b.persona_subject_id = attribution->>'persona_subject_id'
                AND b.ref_kind = 'persona_profile' AND b.ref_id = attribution->>'profile_id'
                AND r.revision::text = attribution->>'profile_revision'
                AND t.user_id = NEW.accepted_account_id AND p.owner_account_id = t.user_id
                AND b.source_account_id = t.user_id AND b.subject_user_id = t.user_id
                AND s.user_id = t.user_id AND s.lifecycle = 'active'
                AND b.valid_from <= NEW.created_at AND b.valid_until IS NULL
            FOR SHARE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Accepted Persona binding unavailable' USING ERRCODE = '23514';
            END IF;
        END IF;
        RETURN NEW;
    END $$;
    """,
    """
    CREATE TRIGGER chat_attempt_persona_custody BEFORE INSERT OR UPDATE ON chat_completion_attempts
    FOR EACH ROW EXECUTE FUNCTION chat_attempt_persona_custody()
    """,
)


def upgrade() -> None:
    op.add_column(TABLE, sa.Column(COLUMN, JSONB(none_as_null=True), nullable=True))
    op.create_check_constraint(CHECK, TABLE, SHAPE)
    for statement in CUSTODY_DDL:
        op.execute(statement)


def downgrade() -> None:
    op.execute("LOCK TABLE chat_completion_attempts IN ACCESS EXCLUSIVE MODE")
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM chat_completion_attempts WHERE accepted_persona_attribution IS NOT NULL) THEN
                RAISE EXCEPTION 'Downgrade refused while accepted Persona custody exists' USING ERRCODE = '23514';
            END IF;
        END $$;
    """
    )
    op.execute("DROP TRIGGER chat_attempt_persona_custody ON chat_completion_attempts")
    op.execute("DROP FUNCTION chat_attempt_persona_custody()")
    op.drop_constraint(CHECK, TABLE, type_="check")
    op.drop_column(TABLE, COLUMN)
