"""Protect same-row OpenAI saved-source import custody."""

import sqlalchemy as sa
from alembic import op

revision = "d7a4e912c6b0"
down_revision = "a9d7c2e4b601"
branch_labels = None
depends_on = None

CHECK = "ck_chat_messages_imported_origin"
_ASSERTION = "extra_meta->'imported_message_origin'"
_ZONED = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$"
_FIELDS = (
    "source_id",
    "conversation_id",
    "external_id",
    "source_role",
    "role",
    "source_at",
    "source_time_basis",
    "acquired_at",
    "content_sha256",
)
_SHAPE = " AND ".join(
    f"jsonb_typeof({_ASSERTION}->'{key}') = 'string'" for key in _FIELDS
)
_KEYS = ", ".join(
    f"'{key}'"
    for key in (
        *_FIELDS,
        "version",
        "provider",
        "identifier_kind",
        "normalization_profile",
    )
)
CHECK_SQL = f"""
CASE WHEN imported_origin_custody IS NULL THEN TRUE ELSE COALESCE(
    imported_origin_custody = 'openai_saved_source_v1'
    AND native_origin_custody IS NULL
    AND kind = 'chat' AND hosted_room_participant_id IS NULL
    AND sender_display_name_snapshot IS NULL
    AND NOT (extra_meta ?| ARRAY['message_origin','native_origin_custody','imported_origin_custody'])
    AND CASE WHEN jsonb_typeof({_ASSERTION}) = 'object'
         THEN (({_ASSERTION}) - ARRAY[{_KEYS}]) = '{{}}'::jsonb
         ELSE FALSE END
    AND {_ASSERTION}->'version' = '1'::jsonb
    AND {_ASSERTION}->>'version' = '1'
    AND {_ASSERTION}->'provider' = '"openai"'::jsonb
    AND {_ASSERTION}->'identifier_kind' = '"mapping_node"'::jsonb
    AND {_ASSERTION}->'normalization_profile' = '"chatgpt_v1_canonical"'::jsonb
    AND {_SHAPE}
    AND {_ASSERTION}->>'source_id' ~ '^[0-9a-f]{{8}}(-[0-9a-f]{{4}}){{3}}-[0-9a-f]{{12}}$'
    AND {_ASSERTION}->>'conversation_id' ~ '^[^[:cntrl:]]{{1,255}}$'
    AND {_ASSERTION}->>'external_id' ~ '^[^[:cntrl:]]{{1,255}}$'
    AND {_ASSERTION}->>'conversation_id' = btrim({_ASSERTION}->>'conversation_id')
    AND {_ASSERTION}->>'external_id' = btrim({_ASSERTION}->>'external_id')
    AND {_ASSERTION}->>'conversation_id' NOT LIKE 'codexify-openai-unresolved-%%'
    AND {_ASSERTION}->>'external_id' NOT LIKE 'codexify-openai-unresolved-%%'
    AND {_ASSERTION}->>'source_role' IN ('user', 'assistant')
    AND {_ASSERTION}->>'role' = {_ASSERTION}->>'source_role'
    AND {_ASSERTION}->>'role' = role
    AND {_ASSERTION}->>'source_time_basis' IN ('message', 'conversation', 'acquisition')
    AND {_ASSERTION}->>'content_sha256' ~ '^[0-9a-f]{{64}}$'
    AND CASE WHEN {_ASSERTION}->>'source_at' ~ '{_ZONED}'
              AND {_ASSERTION}->>'acquired_at' ~ '{_ZONED}'
         THEN ({_ASSERTION}->>'source_at')::timestamptz IS NOT NULL
          AND ({_ASSERTION}->>'acquired_at')::timestamptz IS NOT NULL
          AND event_at = ({_ASSERTION}->>'source_at')::timestamptz
         ELSE FALSE END
    AND extra_meta->'origin' = '"chatgpt_import"'::jsonb
    AND extra_meta->'source_thread_id' = {_ASSERTION}->'conversation_id'
    AND extra_meta->'source_message_id' = {_ASSERTION}->'external_id'
    AND extra_meta->'raw_role' = {_ASSERTION}->'source_role'
    AND extra_meta->'content_type' = '"text"'::jsonb
    AND extra_meta->'canonical_filter_profile' = {_ASSERTION}->'normalization_profile'
    AND extra_meta->'source_created_at' = {_ASSERTION}->'source_at'
    AND extra_meta->'imported_at' = {_ASSERTION}->'acquired_at'
, FALSE) END
"""

TRIGGER_DDL = (
    """
CREATE OR REPLACE FUNCTION chat_message_imported_origin_immutable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.imported_origin_custody IS DISTINCT FROM OLD.imported_origin_custody
       OR (NEW.extra_meta->'imported_message_origin')
          IS DISTINCT FROM (OLD.extra_meta->'imported_message_origin')
       OR (OLD.imported_origin_custody IS NOT NULL AND
           ROW(NEW.id, NEW.thread_id, NEW.user_id, NEW.role, NEW.kind, NEW.event_at, NEW.created_at)
           IS DISTINCT FROM
           ROW(OLD.id, OLD.thread_id, OLD.user_id, OLD.role, OLD.kind, OLD.event_at, OLD.created_at))
    THEN
        RAISE EXCEPTION 'Imported message origin custody is immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$$
""",
    """
CREATE TRIGGER chat_message_imported_origin_immutable BEFORE UPDATE ON chat_messages
FOR EACH ROW EXECUTE FUNCTION chat_message_imported_origin_immutable()
""",
)


def upgrade() -> None:
    op.add_column("chat_messages", sa.Column("imported_origin_custody", sa.Text()))
    op.create_check_constraint(CHECK, "chat_messages", CHECK_SQL.replace("%%", "%"))
    for statement in TRIGGER_DDL:
        op.execute(statement)


def downgrade() -> None:
    op.execute("LOCK TABLE chat_messages IN ACCESS EXCLUSIVE MODE")
    op.execute("""
    DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM chat_messages WHERE imported_origin_custody IS NOT NULL) THEN
            RAISE EXCEPTION 'Downgrade refused while imported origin custody exists'
                USING ERRCODE = '23514';
        END IF;
    END $$;
    """)
    op.execute("DROP TRIGGER chat_message_imported_origin_immutable ON chat_messages")
    op.execute("DROP FUNCTION chat_message_imported_origin_immutable()")
    op.drop_constraint(CHECK, "chat_messages", type_="check")
    op.drop_column("chat_messages", "imported_origin_custody")
