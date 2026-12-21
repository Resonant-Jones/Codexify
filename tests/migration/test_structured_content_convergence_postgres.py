"""Exercise both published histories in fresh, disposable PostgreSQL databases."""

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from guardian.core.db import mark_chat_completion_attempt_accepted
from guardian.core.pgdb import PgDB
from tests.db.test_chat_completion_attempt_migration import (
    disposable_database,  # noqa: F401 - shared PostgreSQL fixture
)
from tests.db.test_chat_persona_attribution_migration import SELECTED, admit
from tests.db.test_chat_result_persona_corroboration import read, write
from tests.migration.test_structured_content_persistence_postgres import _legacy

pytestmark = pytest.mark.integration
BASE = "4f89a1c72e6d"
CAMPAIGN = "c1a2b3d4e5f6"
MAINLINE = "7be58bd22104"
JOIN = "28f81267de53"

COMMON = ("users", "projects", "uploaded_documents", "media_assets")
STRUCTURED = (
    "structured_snapshots",
    "structured_document_mappings",
    "structured_attachment_custody",
    "openai_account_import_jobs",
)
MAIN = (
    "chat_threads",
    "chat_completion_attempts",
    "chat_messages",
    "persona_subjects",
    "persona_subject_bindings",
    "inference_budget_windows",
    "voice_budget_reservations",
    "voice_budget_allocations",
    "voice_budget_dispatches",
)


def _versions(engine):
    with engine.connect() as conn:
        return set(MigrationContext.configure(conn).get_current_heads())


def _rows(engine, tables):
    # NullPool ensures readback on a different physical connection after each DDL run.
    with engine.connect() as conn:
        result = {}
        for table in tables:
            rows = (
                conn.exec_driver_sql(
                    f"SELECT to_jsonb(t) FROM {table} t ORDER BY to_jsonb(t)"
                )
                .scalars()
                .all()
            )
            assert rows, table
            result[table] = rows
        return result


def _seed_common(engine):
    with engine.begin() as conn:
        _legacy(conn)
        conn.exec_driver_sql("""
            INSERT INTO media_assets (id,project_id,user_id,media_kind,provenance,
                content_hash,deterministic_id,normalized_slug,system_name,storage_prefix,src_url)
            VALUES ('ordinary',1,'a','document','uploaded','original','ordinary',
                'existing','existing.txt','documents/','/media/documents/existing.txt')
        """)
        conn.exec_driver_sql(
            "UPDATE uploaded_documents SET asset_id='ordinary' WHERE id='legacy'"
        )


def _seed_structured(engine):
    with engine.begin() as conn:
        conn.exec_driver_sql("""
            INSERT INTO media_assets (id,project_id,user_id,media_kind,provenance,
                content_hash,deterministic_id,normalized_slug,system_name,storage_prefix,src_url)
            VALUES ('body',1,'a','document','imported','body-hash','page','page',
                    'body.json','documents/structured/','documents/structured/body.json'),
                   ('pdf',1,'a','document','imported','pdf-hash','file','report',
                    'report.pdf','documents/','documents/report.pdf')
        """)
        conn.exec_driver_sql("""
            INSERT INTO uploaded_documents
                (id,user_id,project_id,asset_id,filename,filesize,mime_type,src_url)
            VALUES ('page','a',1,'body','page.json',17,'application/vnd.codexify.structured+json',
                    'documents/structured/body.json')
        """)
        conn.exec_driver_sql("""
            INSERT INTO structured_snapshots
                (id,user_id,project_id,admission_key,fingerprint,document_count,receipt)
            VALUES ('snap','a',1,'import-a','digest',1,'{"source":"notion"}')
        """)
        conn.exec_driver_sql("""
            INSERT INTO structured_document_mappings
                (document_id,snapshot_id,user_id,project_id,source_kind,source_id)
            VALUES ('page','snap','a',1,'page','external-page')
        """)
        conn.exec_driver_sql("""
            INSERT INTO structured_attachment_custody
                (document_id,path_hash,occurrence_path,user_id,project_id,state,retryable,
                 asset_id,verified_at,source_evidence)
            VALUES ('page','path','["body",0]','a',1,'verified',false,'pdf',now(),
                    '{"name":"report.pdf"}')
        """)
        conn.exec_driver_sql("""
            INSERT INTO openai_account_import_jobs
                (id,user_id,source_system,structured_admission_key,status,staging_locator,
                 total_file_count,total_byte_count,checkpoint)
            VALUES ('job','a','notion','pending-b','queued','structured-imports/job',
                    0,0,'{"structured_content":{"attempt_generation":0}}')
        """)


def _seed_mainline(engine):
    with engine.begin() as conn:
        conn.exec_driver_sql("""
            INSERT INTO users (id,username,password_hash,role)
            VALUES ('private-owner','owner','fixture','guest')
        """)
        conn.exec_driver_sql("""
            INSERT INTO persona_profiles (id,name,system_prompt,current_revision)
            VALUES ('profile-a','Fixture','Synthetic',1)
        """)
        conn.exec_driver_sql("""
            INSERT INTO persona_profile_revisions (profile_id,revision,api_version,manifest_json)
            VALUES ('profile-a',1,'v1','{}')
        """)
        conn.exec_driver_sql("""
            INSERT INTO persona_profile_bindings (profile_id,owner_account_id)
            VALUES ('profile-a','private-owner')
        """)
        thread = conn.exec_driver_sql("""
            INSERT INTO chat_threads (user_id,title,active_profile_id,active_profile_revision)
            VALUES ('private-owner','Existing thread','profile-a',1) RETURNING id
        """).scalar_one()
        conn.exec_driver_sql("""
            INSERT INTO inference_budget_windows
                (id,payer_scope,provider,kind,starts_at,ends_at,enabled,limit_units,held_units,spent_units)
            VALUES ('window','owner','deepgram','funding',now(),now()+interval '1 day',false,10,2,0)
        """)
        conn.execute(
            sa.text("""
            INSERT INTO voice_budget_reservations
                (id,account_id,thread_id,payer_scope,provider,binding_snapshot,budget_ids,
                 unit_contract,quantity_ceiling,reserved_units,state,price_snapshot,payload_hash,dispatch_digest)
            VALUES ('voice','private-owner',:thread,'owner','deepgram','{}','["window"]',
                    'connection_ms',2,2,'dispatched','{}','hash','dispatch')
        """),
            {"thread": thread},
        )
        conn.exec_driver_sql("""
            INSERT INTO voice_budget_allocations (attempt_id,window_id) VALUES ('voice','window')
        """)
        conn.exec_driver_sql("""
            INSERT INTO voice_budget_dispatches (attempt_id,dispatch_digest) VALUES ('voice','dispatch')
        """)

    # Create both protected facts through the canonical acceptance and result writers.
    repo = PgDB(engine.url.render_as_string(hide_password=False))
    try:
        admit(repo, thread, "attempt")
        mark_chat_completion_attempt_accepted(repo, backend_task_id="attempt")
        message, linked = write(repo, thread, "attempt", observed_persona=SELECTED)
        assert linked and read(repo, thread, "attempt")["message_id"] == message
    finally:
        repo._sa_engine.dispose()


def _check_schema(engine):
    inspector = sa.inspect(engine)
    assert set(COMMON + STRUCTURED + MAIN) <= set(inspector.get_table_names())
    for table, column in (
        ("chat_completion_attempts", "accepted_persona_attribution"),
        ("chat_messages", "persona_execution_witness"),
        ("openai_account_import_jobs", "structured_admission_key"),
    ):
        assert [c["name"] for c in inspector.get_columns(table)].count(column) == 1
    for table, count in (
        ("structured_snapshots", 1),
        ("structured_document_mappings", 2),
        ("structured_attachment_custody", 2),
        ("voice_budget_allocations", 2),
        ("voice_budget_dispatches", 1),
    ):
        assert len(inspector.get_foreign_keys(table)) == count
    with engine.connect() as conn:
        names = conn.exec_driver_sql("""
            SELECT conname FROM pg_constraint
            WHERE connamespace='public'::regnamespace AND convalidated
        """).scalars().all()
        for name in (
            "uq_uploaded_doc_scope",
            "uq_structured_admission",
            "uq_structured_snapshot_scope",
            "ck_structured_snapshot_nonempty",
            "uq_structured_source",
            "uq_structured_mapping_scope",
            "uq_media_asset_custody_scope",
            "ck_structured_custody_result",
            "ck_openai_import_jobs_structured_admission_key",
            "uq_openai_import_jobs_structured_admission_owner_key",
            "openai_account_import_jobs_declared_counts_check",
            "ck_chat_attempt_persona_attribution",
            "ck_chat_message_persona_execution",
            "ck_voice_budget_bounds",
            "ck_voice_budget_state",
            "ck_voice_budget_provider",
            "ck_voice_budget_unit",
            "ck_voice_budget_settlement",
        ):
            assert names.count(name) == 1, name
        triggers = set(conn.exec_driver_sql("""
            SELECT tgrelid::regclass::text, tgname FROM pg_trigger
            WHERE NOT tgisinternal AND tgenabled='O'
        """).all())
        assert {
            ("structured_snapshots", "immutable_structured_identity"),
            ("structured_document_mappings", "immutable_structured_identity"),
            ("chat_messages", "chat_result_persona_immutable"),
            ("chat_completion_attempts", "chat_attempt_persona_custody"),
        } <= triggers
        assert conn.exec_driver_sql("""
            SELECT indisvalid FROM pg_index WHERE indexrelid='ix_voice_budget_account'::regclass
        """).scalar_one()


def _check_enforcement(engine):
    for statement, code in (
        ("UPDATE structured_snapshots SET receipt='{}'", "P0001"),
        ("UPDATE structured_document_mappings SET source_id='other'", "P0001"),
        ("UPDATE structured_attachment_custody SET asset_id=NULL", "23514"),
        (
            """INSERT INTO openai_account_import_jobs
               (id,user_id,source_system,structured_admission_key,status,staging_locator,
                total_file_count,total_byte_count)
               VALUES ('duplicate','a','notion','pending-b','queued','other',0,0)""",
            "23505",
        ),
        ("UPDATE structured_attachment_custody SET user_id='b',project_id=2", "23503"),
        (
            "UPDATE openai_account_import_jobs SET structured_admission_key=NULL",
            "23514",
        ),
        (
            "UPDATE chat_completion_attempts SET accepted_persona_attribution=NULL",
            "23514",
        ),
        ("UPDATE chat_messages SET persona_execution_witness=NULL", "23514"),
        ("UPDATE voice_budget_reservations SET reserved_units=0", "23514"),
    ):
        with pytest.raises(sa.exc.DBAPIError) as error, engine.begin() as conn:
            conn.exec_driver_sql(statement)
        assert error.value.orig.sqlstate == code


@pytest.mark.parametrize(
    "start",
    [None, BASE, CAMPAIGN, MAINLINE],
    ids=["empty", "common", "campaign", "mainline"],
)
def test_structured_convergence(disposable_database, start):  # noqa: F811
    config, url = disposable_database
    script = ScriptDirectory.from_config(config)
    head = script.get_current_head()
    assert script.get_heads() == [head]
    assert set(script.get_revision(JOIN).down_revision) == {CAMPAIGN, MAINLINE}
    assert JOIN in {rev.revision for rev in script.walk_revisions()}
    engine = sa.create_engine(url, poolclass=sa.pool.NullPool)
    assert _versions(engine) == set()
    if start is None:
        command.upgrade(config, "head")
        assert _versions(engine) == {head}
        _check_schema(engine)
        return

    command.upgrade(config, start)
    assert _versions(engine) == {start}
    _seed_common(engine)
    tables = COMMON
    if start == CAMPAIGN:
        _seed_structured(engine)
        tables += STRUCTURED
    if start == MAINLINE:
        _seed_mainline(engine)
        tables += MAIN
    before = _rows(engine, tables)
    command.upgrade(config, JOIN)
    assert _versions(engine) == {JOIN}
    _check_schema(engine)
    assert _rows(engine, tables) == before

    # Exercise both lineages together, including the newly added side.
    if start != CAMPAIGN:
        _seed_structured(engine)
    if start != MAINLINE:
        _seed_mainline(engine)
    combined = _rows(engine, COMMON + STRUCTURED + MAIN)
    _check_enforcement(engine)
    if start == BASE:
        # Target a parent explicitly. A relative -1 at a merge is ambiguous.
        command.downgrade(config, CAMPAIGN)
        assert _versions(engine) == {CAMPAIGN, MAINLINE}
        _check_schema(engine)
        assert _rows(engine, combined) == combined
        command.upgrade(config, JOIN)
        assert _versions(engine) == {JOIN}
        assert _rows(engine, combined) == combined
        with pytest.raises(
            RuntimeError, match="Refusing to discard durable structured"
        ):
            command.downgrade(config, "fb390e27d614")
        assert _versions(engine) == {JOIN}
        with pytest.raises(
            sa.exc.IntegrityError,
            match="Downgrade refused while Persona execution exists",
        ):
            command.downgrade(config, "f2a6b1c9d704")
        assert _versions(engine) == {JOIN}
        _check_schema(engine)
    assert _rows(engine, combined) == combined


@pytest.mark.parametrize("start", [JOIN, "c43a20261217"])
def test_structured_and_recall_convergence_preserves_populated_parent(
    disposable_database, start  # noqa: F811 - shared PostgreSQL fixture
):
    config, url = disposable_database
    command.upgrade(config, start)
    engine = sa.create_engine(url, poolclass=sa.pool.NullPool)
    _seed_common(engine)
    tables = COMMON
    if start == JOIN:
        _seed_structured(engine)
        _seed_mainline(engine)
        tables += STRUCTURED + MAIN
    before = _rows(engine, tables)

    command.upgrade(config, "head")
    head = ScriptDirectory.from_config(config).get_current_head()
    assert _versions(engine) == {head}
    _check_schema(engine)
    assert _rows(engine, tables) == before
    assert "ix_chat_completion_attempts_recall_witness" in {
        index["name"]
        for index in sa.inspect(engine).get_indexes("chat_completion_attempts")
    }

    # Removing the graph-only join retains both parents and their data.
    command.downgrade(config, JOIN)
    assert _versions(engine) == {JOIN, "c43a20261217"}
    _check_schema(engine)
    assert _rows(engine, tables) == before
    assert "ix_chat_completion_attempts_recall_witness" in {
        index["name"]
        for index in sa.inspect(engine).get_indexes("chat_completion_attempts")
    }
    command.upgrade(config, "head")
    assert _versions(engine) == {head}
    assert _rows(engine, tables) == before
