"""Creation custody on disposable PostgreSQL through the canonical importer."""

from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from psycopg import sql
from psycopg.types.json import Jsonb
from sqlalchemy.exc import IntegrityError

from backend.rag.chatgpt_migration import ingest_chatgpt_conversation_records
from guardian.core import dependencies
from guardian.core.imported_message_provenance import (
    EvidenceRevision,
    ImportedOriginStatus,
    content_digest,
    verify_imported_message,
)
from guardian.core.openai_import_routing import OpenAIImportPlacementConflict
from guardian.core.pgdb import PgDB
from guardian.db.models import ChatMessage
from tests.migration.test_accepted_chat_source_custody_postgres import (  # noqa: F401
    disposable_database,
)
from tests.migration.test_openai_export_conversation_import import (
    _build_mapping_conversation,
)

OWNER = "import-custody-owner"
OTHER = "other-import-owner"
PARENT = "a9d7c2e4b601"
HEAD = "d7a4e912c6b0"


def seed_import(db, account, *, label="Selected source"):
    source, job = str(uuid4()), str(uuid4())
    with db._connect() as conn:
        conn.execute(
            "INSERT INTO users(id,username,password_hash) VALUES (%s,%s,'fixture') ON CONFLICT DO NOTHING",
            (account, account),
        )
        conn.execute(
            "INSERT INTO projects(user_id,name,system_role) VALUES (%s,'General','general') ON CONFLICT DO NOTHING",
            (account,),
        )
        conn.execute(
            "INSERT INTO openai_import_sources(id,user_id,label) VALUES (%s,%s,%s)",
            (source, account, label),
        )
        conn.execute(
            """INSERT INTO openai_account_import_jobs
               (id,user_id,openai_import_source_id,status,staging_locator,total_file_count,total_byte_count)
               VALUES (%s,%s,%s,'running','fixture',1,1)""",
            (job, account, source),
        )
    return source, job


def record(key="external-canonical", *, text="First attributed turn café"):
    item = _build_mapping_conversation(
        [("user", text, 1000), ("assistant", "Second attributed turn", 1001)],
        conversation_id=key,
    )
    item["conversation_template_id"] = None
    return item


def ingest(item, source, job=None, *, account=OWNER):
    return ingest_chatgpt_conversation_records(
        [item],
        user_id=account,
        openai_import_source_id=source,
        openai_import_job_id=job,
        disable_personal_facts=True,
        embedding_mode="off",
    )


def stored(db, key="external-canonical"):
    with db._connect() as conn:
        return conn.execute(
            """SELECT m.*, t.project_id FROM chat_messages m
               JOIN chat_threads t ON t.id=m.thread_id
               WHERE m.extra_meta->>'source_thread_id'=%s ORDER BY m.id""",
            (key,),
        ).fetchall()


@pytest.fixture
def proof(disposable_database, monkeypatch):  # noqa: F811 -- imported pytest fixture
    config, engine = disposable_database
    command.upgrade(config, PARENT)
    db = PgDB(str(engine.url))
    monkeypatch.setattr(dependencies, "chatlog_db", db)
    source, job = seed_import(db, OWNER)
    legacy = record("legacy-before-migration")
    ingest(legacy, source)
    command.upgrade(config, HEAD)
    yield db, config, source, job
    db._sa_engine.dispose()


def test_pg_creation_replay_current_authority_and_erasure(proof):
    db, config, source, job = proof
    other_source, other_job = seed_import(db, OTHER)
    same_owner_source, _ = seed_import(db, OWNER, label="Another logical source")
    item = record()
    ingest(item, source, job)
    rows = stored(db)
    assert [row["role"] for row in rows] == ["user", "assistant"]
    for row in rows:
        proof_data = row["extra_meta"]["imported_message_origin"]
        assert row["imported_origin_custody"] == "openai_saved_source_v1"
        assert proof_data["content_sha256"] == content_digest(row["content"])
        assert proof_data["source_id"] == source
        assert proof_data["source_role"] == row["role"]
    row = rows[0]
    mid, tid, project = row["id"], row["thread_id"], row["project_id"]

    def verify(*, target=db, **overrides):
        scope = {
            "account_id": OWNER,
            "project_id": project,
            "source_id": source,
            "message_id": mid,
        }
        return verify_imported_message(target, **{**scope, **overrides})

    verified = verify()
    assert verified.status is ImportedOriginStatus.VERIFIED
    assert verified.revision is EvidenceRevision.MATCH
    assert verified.locator.message_id == mid
    for scope in (
        {"account_id": OTHER},
        {"source_id": other_source},
        {"source_id": same_owner_source},
    ):
        assert verify(**scope).status is ImportedOriginStatus.DENIED
        assert verify(**scope).locator is None
    with pytest.raises(OpenAIImportPlacementConflict):
        ingest(record("wrong-job"), source, other_job)
    assert stored(db, "wrong-job") == []
    with pytest.raises(OpenAIImportPlacementConflict):
        ingest(item, other_source, other_job, account=OTHER)
    assert [row["user_id"] for row in stored(db)] == [OWNER, OWNER]
    forged = db.create_message(
        tid,
        "user",
        "Descriptive origin only",
        user_id=OWNER,
        extra_meta={
            "origin": "chatgpt_import",
            "source_thread_id": "wrong-conversation",
            "source_message_id": "legacy-forged",
        },
    )
    with pytest.raises(OpenAIImportPlacementConflict):
        ingest(record("wrong-conversation"), source, job)
    assert [entry["id"] for entry in stored(db, "wrong-conversation")] == [forged]
    with db._connect() as conn:
        conn.execute("DELETE FROM chat_messages WHERE id=%s", (forged,))

    moved = db.create_project("Moved", user_id=OWNER)
    with db._connect() as conn:
        conn.execute(
            "UPDATE projects SET memory_policy_mode='project_only', memory_policy_revision=2, "
            "memory_policy_last_strict_revision=2 WHERE id=%s",
            (project,),
        )
        conn.execute("UPDATE chat_threads SET project_id=%s WHERE id=%s", (moved, tid))
    assert verify().status is ImportedOriginStatus.DENIED
    assert verify(project_id=moved).locator.project_id == moved
    ingest(item, source, job)
    assert stored(db) == [{**original, "project_id": moved} for original in rows]
    with pytest.raises(OpenAIImportPlacementConflict):
        ingest(record(text="Contradictory replay"), source, job)
    assert stored(db)[0]["content"] == row["content"]

    with db._connect() as conn:
        conn.execute("UPDATE projects SET archived_at=now() WHERE id=%s", (moved,))
    assert verify(project_id=moved).status is ImportedOriginStatus.DENIED
    with db._connect() as conn:
        conn.execute("UPDATE projects SET archived_at=NULL WHERE id=%s", (moved,))
        conn.execute(
            "UPDATE chat_threads SET modeling_excluded=true WHERE id=%s", (tid,)
        )
    assert verify(project_id=moved).status is ImportedOriginStatus.DENIED
    with db._connect() as conn:
        conn.execute(
            "UPDATE chat_threads SET modeling_excluded=false WHERE id=%s", (tid,)
        )
        conn.execute("UPDATE chat_messages SET content='edited' WHERE id=%s", (mid,))
    changed = verify(project_id=moved)
    assert changed.status is ImportedOriginStatus.VERIFIED
    assert changed.revision is EvidenceRevision.CHANGED and changed.locator is None
    with db._connect() as conn:
        conn.execute(
            "UPDATE chat_messages SET content=%s WHERE id=%s", (row["content"], mid)
        )

    class MutatingCursor:
        def __init__(self, cursor):
            self.cursor = cursor

        def execute(self, query, args=None):
            if query.startswith("SELECT content FROM"):
                with db._connect() as concurrent:
                    concurrent.execute(
                        "UPDATE chat_messages SET content='concurrent' WHERE id=%s",
                        (mid,),
                    )
            return self.cursor.execute(query, args)

        def fetchone(self):
            return self.cursor.fetchone()

    @contextmanager
    def connect_with_edit():
        with db._connect() as real:

            @contextmanager
            def cursor():
                with real.cursor() as current:
                    yield MutatingCursor(current)

            yield SimpleNamespace(cursor=cursor)

    concurrent_store = SimpleNamespace(
        _connect=connect_with_edit, _conversation_connection=db._conversation_connection
    )
    assert (
        verify(target=concurrent_store, project_id=moved).revision
        is EvidenceRevision.MATCH
    )
    assert verify(project_id=moved).revision is EvidenceRevision.CHANGED

    with pytest.raises(IntegrityError, match="Downgrade refused"):
        command.downgrade(config, PARENT)
    with db._connect() as conn:
        assert (
            conn.execute("SELECT version_num FROM alembic_version").fetchone()[
                "version_num"
            ]
            == HEAD
        )
        for statement in (
            "UPDATE chat_messages SET imported_origin_custody=NULL WHERE id=%s",
            "UPDATE chat_messages SET role='assistant' WHERE id=%s",
            "UPDATE chat_messages SET user_id='other-import-owner' WHERE id=%s",
            "UPDATE chat_messages SET extra_meta=extra_meta-'imported_message_origin' WHERE id=%s",
            'UPDATE chat_messages SET extra_meta=extra_meta || \'{"source_message_id":"changed"}\' WHERE id=%s',
        ):
            with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
                conn.execute(statement, (mid,))
        conn.execute(
            'UPDATE chat_messages SET extra_meta=extra_meta || \'{"embedding_status":"ready"}\' WHERE id=%s',
            (mid,),
        )
        conn.execute("DELETE FROM chat_messages WHERE id=%s", (mid,))
        assert (
            conn.execute("SELECT id FROM chat_messages WHERE id=%s", (mid,)).fetchone()
            is None
        )
        conn.execute(
            "INSERT INTO chat_messages(id,thread_id,user_id,role,content,extra_meta) VALUES (%s,%s,%s,'user',%s,%s)",
            (mid, tid, OWNER, row["content"], Jsonb(row["extra_meta"])),
        )
    assert verify(project_id=moved).status is ImportedOriginStatus.DESCRIPTIVE
    with db._connect() as conn:
        conn.execute(
            "DELETE FROM chat_messages WHERE imported_origin_custody IS NOT NULL"
        )
    command.downgrade(config, PARENT)
    command.upgrade(config, HEAD)
    assert stored(db)[0]["imported_origin_custody"] is None


def test_pg_no_promotion_and_conversation_rollback(proof, monkeypatch):
    db, _, source, job = proof
    ingest(record("legacy-before-migration"), source, job)
    assert all(
        row["imported_origin_custody"] is None
        for row in stored(db, "legacy-before-migration")
    )
    malformed = record("mapping-kind-unsupported")
    malformed["mapping"]["m1"]["id"] = "not-the-original-mapping-key"
    ingest(malformed, source, job)
    first, second = stored(db, "mapping-kind-unsupported")
    assert first["imported_origin_custody"] is None
    assert second["imported_origin_custody"] == "openai_saved_source_v1"
    assertion = second["extra_meta"]
    with db._connect() as conn:
        for mode in ("legacy_promotion", "malformed_insert", "native_import_conflict"):
            with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
                if mode == "legacy_promotion":
                    conn.execute(
                        "UPDATE chat_messages SET imported_origin_custody='openai_saved_source_v1' WHERE id=%s",
                        (first["id"],),
                    )
                else:
                    meta = dict(assertion)
                    meta["source_message_id"] = "attempted-forgery"
                    meta["imported_message_origin"] = {
                        **meta["imported_message_origin"],
                        "external_id": "attempted-forgery",
                    }
                    if mode == "malformed_insert":
                        meta["imported_message_origin"].pop("content_sha256")
                    else:
                        meta["message_origin"] = {
                            "origin_system": "codexify",
                            "version": 1,
                            "asserted_at": "2025-01-01T00:00:00+00:00",
                        }
                    conn.execute(
                        """INSERT INTO chat_messages (thread_id,user_id,role,content,extra_meta,
                                                       imported_origin_custody,native_origin_custody)
                           VALUES (%s,%s,'assistant','synthetic',%s,'openai_saved_source_v1',%s)""",
                        (
                            second["thread_id"],
                            OWNER,
                            Jsonb(meta),
                            (
                                "native_assistant_attempt_v1"
                                if mode == "native_import_conflict"
                                else None
                            ),
                        ),
                    )

    create = db.create_imported_openai_message

    def fail_second(**kwargs):
        result = create(**kwargs)
        if kwargs["record"]["role"] == "assistant":
            raise RuntimeError("synthetic failure after insertion")
        return result

    monkeypatch.setattr(db, "create_imported_openai_message", fail_second)
    with pytest.raises(RuntimeError, match="synthetic failure"):
        ingest(record("rollback"), source, job)
    assert stored(db, "rollback") == []
    with db._connect() as conn:
        assert (
            conn.execute(
                "SELECT 1 FROM chat_threads WHERE metadata->>'source_thread_id'='rollback'"
            ).fetchone()
            is None
        )


def test_postgres_metadata_initializer_installs_the_same_guard(proof):
    db, _, source, job = proof
    ingest(record(), source, job)
    row = stored(db)[0]
    schema = f"import_metadata_{uuid4().hex}"
    try:
        with db._connect() as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        with db._sa_engine.begin() as conn:
            conn.exec_driver_sql(f"SET LOCAL search_path TO {schema}, public")
            ChatMessage.__table__.create(conn)
        with db._connect() as conn:
            conn.execute(
                sql.SQL("SET LOCAL search_path TO {}, public").format(
                    sql.Identifier(schema)
                )
            )
            mid = conn.execute(
                """INSERT INTO chat_messages
                   (thread_id,user_id,role,content,extra_meta,event_at,imported_origin_custody)
                   VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (
                    row["thread_id"],
                    OWNER,
                    row["role"],
                    row["content"],
                    Jsonb(row["extra_meta"]),
                    row["event_at"],
                    row["imported_origin_custody"],
                ),
            ).fetchone()["id"]
            with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
                conn.execute(
                    "UPDATE chat_messages SET imported_origin_custody=NULL WHERE id=%s",
                    (mid,),
                )
    finally:
        with db._connect() as conn:
            conn.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(
                    sql.Identifier(schema)
                )
            )
