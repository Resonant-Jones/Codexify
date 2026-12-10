"""Account-scoped Claude Imports placement on disposable PostgreSQL."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from alembic import command

from backend.rag import chatgpt_migration
from backend.rag.chatgpt_migration import ingest_claude_export
from guardian.core import dependencies
from guardian.core.pgdb import PgDB
from tests.migration.test_accepted_chat_source_custody_postgres import (
    disposable_database,  # noqa: F401 -- imported pytest fixture
)

OWNER_A = "claude-import-owner-a"
OWNER_B = "claude-import-owner-b"
LEGACY_OWNER = "claude-import-legacy-owner"
HEAD = "7be58bd22104"


def _conversation_payload(count: int = 63) -> bytes:
    conversations = []
    for index in range(count):
        message_count = 40 if index == count - 1 else 12
        conversations.append(
            {
                "uuid": f"synthetic-thread-{index:03d}",
                "name": f"Synthetic Claude thread {index:03d}",
                "created_at": "2026-01-01T00:00:00Z",
                "chat_messages": [
                    {
                        "uuid": f"synthetic-message-{index:03d}-{turn:03d}",
                        "sender": "human" if turn % 2 == 0 else "assistant",
                        "text": f"Synthetic turn {index:03d}-{turn:03d}",
                        "created_at": "2026-01-01T00:00:00Z",
                    }
                    for turn in range(message_count)
                ],
            }
        )
    return json.dumps(conversations).encode()


@pytest.fixture
def claude_postgres(disposable_database, monkeypatch):  # noqa: F811 -- pytest fixture
    config, engine = disposable_database
    command.upgrade(config, HEAD)
    db = PgDB(str(engine.url))
    monkeypatch.setattr(dependencies, "chatlog_db", db)
    monkeypatch.setattr(
        chatgpt_migration,
        "_process_chatgpt_embedding_batches",
        lambda **_kwargs: {
            "embedding_candidates": 0,
            "embeddings_persisted": 0,
            "embeddings_failed": 0,
            "embedding_coverage_degraded": False,
        },
    )
    try:
        with db._connect() as conn:
            for account in (OWNER_A, OWNER_B, LEGACY_OWNER):
                conn.execute(
                    "INSERT INTO users(id, username, password_hash) VALUES (%s,%s,'fixture')",
                    (account, account),
                )
            conn.execute(
                "INSERT INTO projects(user_id, name, system_role) VALUES (%s, 'Imports', 'imports')",
                (LEGACY_OWNER,),
            )
            conn.execute(
                "INSERT INTO projects(user_id, name, system_role) VALUES (%s, 'Imports', 'imports')",
                (OWNER_A,),
            )
            conn.execute(
                "INSERT INTO projects(user_id, name, archived_at) VALUES (%s, 'Imports', now())",
                (OWNER_B,),
            )
        yield db
    finally:
        db._sa_engine.dispose()


def test_owned_active_imports_and_legacy_bucket_are_not_confused(claude_postgres):
    db = claude_postgres
    with db._connect() as conn:
        expected_a = conn.execute(
            "SELECT id FROM projects WHERE user_id=%s AND name='Imports'",
            (OWNER_A,),
        ).fetchone()["id"]
        legacy = conn.execute(
            "SELECT id FROM projects WHERE user_id=%s AND name='Imports'",
            (LEGACY_OWNER,),
        ).fetchone()["id"]

    assert chatgpt_migration._resolve_imports_project_id(db, OWNER_A) == expected_a
    project_b = chatgpt_migration._resolve_imports_project_id(db, OWNER_B)
    with db._connect() as conn:
        row_b = conn.execute(
            "SELECT user_id, archived_at, system_role FROM projects WHERE id=%s",
            (project_b,),
        ).fetchone()
    assert row_b["user_id"] == OWNER_B
    assert row_b["archived_at"] is None
    assert row_b["system_role"] == "imports"
    assert project_b != legacy


def test_concurrent_claude_import_retry_preserves_one_63_by_784_corpus(
    claude_postgres,
):
    payload = _conversation_payload()

    def ingest():
        return ingest_claude_export(payload, user_id=OWNER_A)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _index: ingest(), range(2)))

    assert sum(item["threads_imported"] for item in results) == 63
    assert sum(item["messages_imported"] for item in results) == 784
    with claude_postgres._connect() as conn:
        counts = conn.execute(
            """SELECT count(DISTINCT t.id) AS threads, count(m.id) AS messages,
                      count(DISTINCT t.project_id) AS projects,
                      count(*) FILTER (
                          WHERE p.user_id = %s
                            AND p.archived_at IS NULL
                            AND p.system_role = 'imports'
                      ) AS owned
               FROM chat_threads t
               JOIN chat_messages m ON m.thread_id = t.id
               JOIN projects p ON p.id = t.project_id
               WHERE t.user_id = %s AND t.origin_system = 'anthropic'
                 AND m.extra_meta->>'source_thread_id' LIKE 'synthetic-thread-%%'""",
            (OWNER_A, OWNER_A),
        ).fetchone()
        ids_before = conn.execute(
            """SELECT t.id AS thread_id, m.id AS message_id
               FROM chat_threads t JOIN chat_messages m ON m.thread_id=t.id
               WHERE t.user_id=%s AND t.origin_system='anthropic'
                 AND m.extra_meta->>'source_thread_id' LIKE 'synthetic-thread-%%'
               ORDER BY t.id,m.id""",
            (OWNER_A,),
        ).fetchall()
    assert counts == {"threads": 63, "messages": 784, "projects": 1, "owned": 784}
    assert len(ids_before) == 784
    replay = ingest_claude_export(payload, user_id=OWNER_A)
    assert replay["threads_imported"] == 0
    assert replay["messages_imported"] == 0
    with claude_postgres._connect() as conn:
        ids_after = conn.execute(
            """SELECT t.id AS thread_id, m.id AS message_id
               FROM chat_threads t JOIN chat_messages m ON m.thread_id=t.id
               WHERE t.user_id=%s AND t.origin_system='anthropic'
                 AND m.extra_meta->>'source_thread_id' LIKE 'synthetic-thread-%%'
               ORDER BY t.id,m.id""",
            (OWNER_A,),
        ).fetchall()
    assert ids_after == ids_before


def test_anthropic_recoverable_document_destination_is_owned_imports(claude_postgres):
    """The durable document destination resolver must use the account bucket."""
    from guardian.services.openai_account_import import OpenAIAccountImportService

    db = claude_postgres
    with db._sa_session() as session:
        service = object.__new__(OpenAIAccountImportService)
        project = service._resolve_attachment_project(
            session,
            user_id=OWNER_A,
            source_thread=None,
            openai_import_source_id=None,
            origin_system="anthropic",
        )
        assert project.user_id == OWNER_A
        assert project.archived_at is None
        assert project.name.startswith("Imports")


def test_exact_cohort_project_recovery_preserves_links_and_reverses(claude_postgres):
    """Rehearse move, rollback, replay, and reversal using synthetic rows only."""
    db = claude_postgres
    imported = ingest_claude_export(_conversation_payload(), user_id=OWNER_A)
    assert imported["threads_imported"] == 63
    assert imported["messages_imported"] == 784

    with db._connect() as conn:
        with conn.cursor() as cur:
            destination_id = cur.execute(
                "SELECT id FROM projects WHERE user_id=%s AND system_role='imports' AND archived_at IS NULL",
                (OWNER_A,),
            ).fetchone()["id"]
            source_id = cur.execute(
                "INSERT INTO projects(user_id,name) VALUES (%s,'Synthetic legacy bucket') RETURNING id",
                (LEGACY_OWNER,),
            ).fetchone()["id"]
            cur.execute(
                """SELECT DISTINCT t.id FROM chat_threads t
                   JOIN chat_messages m ON m.thread_id=t.id
                   WHERE t.user_id=%s AND t.origin_system='anthropic'
                     AND m.extra_meta->>'source_thread_id' LIKE 'synthetic-thread-%%'
                   ORDER BY t.id""",
                (OWNER_A,),
            )
            thread_ids = [row["id"] for row in cur.fetchall()]
            assert len(thread_ids) == 63
            cur.execute(
                "UPDATE chat_threads SET project_id=%s WHERE id=ANY(%s)",
                (source_id, thread_ids),
            )
            unrelated_thread_id = cur.execute(
                """INSERT INTO chat_threads(user_id,title,project_id,origin_system)
                   VALUES (%s,'Synthetic unrelated control',%s,'codexify') RETURNING id""",
                (OWNER_A, source_id),
            ).fetchone()["id"]

    selected_thread_id = thread_ids[0]
    upload_asset_id, upload_asset_hash = str(uuid4()), "a" * 64
    image_asset_id, image_asset_hash = str(uuid4()), "b" * 64
    uploaded_document_id, generated_document_id = str(uuid4()), str(uuid4())
    uploaded_image_id, generated_image_id = str(uuid4()), str(uuid4())
    alias_id = str(uuid4())
    unrelated_document_id = str(uuid4())
    with db._connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO media_assets
                   (id,project_id,thread_id,user_id,media_kind,provenance,content_hash,
                    deterministic_id,normalized_slug,system_name,storage_prefix,src_url,
                    source_thread_id,import_lineage)
                   VALUES (%s,%s,%s,%s,'document','imported',%s,%s,'source-doc',
                    'source-doc','synthetic','/synthetic/doc.txt','synthetic-thread-000','[]')""",
                (upload_asset_id, source_id, selected_thread_id, OWNER_A,
                 upload_asset_hash, "a" * 32),
            )
            cur.execute(
                """INSERT INTO uploaded_documents
                   (id,asset_id,project_id,thread_id,user_id,filename,filesize,mime_type,src_url,source_tag)
                   VALUES (%s,%s,%s,%s,%s,'source.txt',10,'text/plain','/synthetic/doc.txt','anthropic')""",
                (uploaded_document_id, upload_asset_id, source_id, selected_thread_id, OWNER_A),
            )
            cur.execute(
                """INSERT INTO generated_documents
                   (id,project_id,thread_id,user_id,title,content,format,model)
                   VALUES (%s,%s,%s,%s,'Synthetic generated','synthetic content','md','fixture')""",
                (generated_document_id, source_id, selected_thread_id, OWNER_A),
            )
            cur.execute(
                "INSERT INTO thread_documents(thread_id,document_id,relation) VALUES (%s,%s,'attached'),(%s,%s,'reference')",
                (selected_thread_id, uploaded_document_id, selected_thread_id, generated_document_id),
            )
            cur.execute(
                """INSERT INTO project_document_links(project_id,document_id,document_type,is_enabled,attached_by)
                   VALUES (%s,%s,'uploaded',true,%s),(%s,%s,'generated',false,%s)""",
                (source_id, uploaded_document_id, OWNER_A, source_id, generated_document_id, OWNER_A),
            )
            cur.execute(
                """INSERT INTO media_assets
                   (id,project_id,thread_id,user_id,media_kind,provenance,content_hash,
                    deterministic_id,normalized_slug,system_name,storage_prefix,src_url,import_lineage)
                   VALUES (%s,%s,%s,%s,'image','imported',%s,%s,'source-image',
                    'source-image','synthetic','/synthetic/image.png','[]')""",
                (image_asset_id, source_id, selected_thread_id, OWNER_A,
                 image_asset_hash, "b" * 32),
            )
            cur.execute(
                """INSERT INTO media_aliases(id,asset_id,alias,alias_normalized,alias_type)
                   VALUES (%s,%s,'source image','source image','original_name')""",
                (alias_id, image_asset_id),
            )
            cur.execute(
                """INSERT INTO uploaded_images
                   (id,asset_id,project_id,thread_id,user_id,src_url,filename,filesize,mime_type,source_tag)
                   VALUES (%s,%s,%s,%s,%s,'/synthetic/image.png','image.png',12,'image/png','anthropic')""",
                (uploaded_image_id, image_asset_id, source_id, selected_thread_id, OWNER_A),
            )
            cur.execute(
                """INSERT INTO generated_images
                   (id,asset_id,project_id,thread_id,user_id,src_url,prompt,model)
                   VALUES (%s,%s,%s,%s,%s,'/synthetic/generated.png','fixture prompt','fixture')""",
                (generated_image_id, image_asset_id, source_id, selected_thread_id, OWNER_A),
            )
            cur.execute(
                """INSERT INTO uploaded_documents
                   (id,project_id,thread_id,user_id,filename,filesize,mime_type,src_url,source_tag)
                   VALUES (%s,%s,%s,%s,'unrelated.txt',9,'text/plain','/synthetic/unrelated.txt','fixture')""",
                (unrelated_document_id, source_id, unrelated_thread_id, OWNER_A),
            )

    def snapshot(conn):
        with conn.cursor() as cur:
            result = {}
            for table in ("chat_threads", "uploaded_documents", "generated_documents", "media_assets", "uploaded_images", "generated_images", "project_document_links", "thread_documents"):
                if table == "chat_threads":
                    cur.execute(
                        "SELECT id,project_id,archived_at,metadata FROM chat_threads WHERE id=ANY(%s) OR id=%s ORDER BY id",
                        (thread_ids, unrelated_thread_id),
                    )
                elif table == "thread_documents":
                    cur.execute("SELECT id,thread_id,document_id,relation FROM thread_documents ORDER BY id")
                elif table == "project_document_links":
                    cur.execute("SELECT id,project_id,document_id,document_type,is_enabled,attached_by FROM project_document_links ORDER BY id")
                else:
                    cur.execute(f"SELECT * FROM {table} WHERE thread_id=ANY(%s) OR thread_id=%s ORDER BY id", (thread_ids, unrelated_thread_id))
                result[table] = cur.fetchall()
            cur.execute("SELECT id,asset_id,alias,alias_normalized,alias_type FROM media_aliases WHERE asset_id=ANY(%s) ORDER BY id", ([image_asset_id],))
            result["media_aliases"] = cur.fetchall()
            cur.execute("SELECT id,thread_id,role,content,extra_meta FROM chat_messages WHERE thread_id=ANY(%s) ORDER BY id", (thread_ids,))
            result["chat_messages"] = cur.fetchall()
            return result

    def apply_move(conn):
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE id=%s FOR UPDATE", (OWNER_A,))
            cur.execute("SELECT id FROM projects WHERE id=ANY(%s) ORDER BY id FOR UPDATE", ([source_id, destination_id],))
            cur.execute("SELECT id FROM chat_threads WHERE id=ANY(%s) AND user_id=%s AND origin_system='anthropic' ORDER BY id FOR UPDATE", (thread_ids, OWNER_A))
            assert len(cur.fetchall()) == 63
            cur.execute("UPDATE chat_threads SET project_id=%s WHERE id=ANY(%s) AND project_id=%s", (destination_id, thread_ids, source_id))
            assert cur.rowcount == 63
            for table in ("uploaded_documents", "generated_documents", "media_assets", "uploaded_images", "generated_images"):
                cur.execute(f"UPDATE {table} SET project_id=%s WHERE thread_id=ANY(%s) AND project_id=%s", (destination_id, thread_ids, source_id))
            cur.execute(
                """UPDATE project_document_links l SET project_id=%s
                   WHERE l.project_id=%s AND EXISTS (
                     SELECT 1 FROM thread_documents td WHERE td.thread_id=ANY(%s)
                       AND td.document_id=l.document_id
                       AND ((l.document_type='uploaded' AND EXISTS
                            (SELECT 1 FROM uploaded_documents d WHERE d.id=l.document_id))
                         OR (l.document_type='generated' AND EXISTS
                            (SELECT 1 FROM generated_documents d WHERE d.id=l.document_id))))""",
                (destination_id, source_id, thread_ids),
            )

    before = None
    conn = db._connect()
    try:
        before = snapshot(conn)
        apply_move(conn)
        after_move = snapshot(conn)
        assert [row["id"] for row in before["chat_threads"] if row["id"] in thread_ids] == [row["id"] for row in after_move["chat_threads"] if row["id"] in thread_ids]
        assert before["chat_messages"] == after_move["chat_messages"]
        assert before["thread_documents"] == after_move["thread_documents"]
        assert {row["project_id"] for row in after_move["chat_threads"] if row["id"] in thread_ids} == {destination_id}
        conn.rollback()
    finally:
        conn.close()

    with db._connect() as conn:
        assert snapshot(conn) == before

    with db._connect() as conn:
        apply_move(conn)
    with db._connect() as conn:
        committed = snapshot(conn)
        assert {row["project_id"] for row in committed["chat_threads"] if row["id"] in thread_ids} == {destination_id}
        assert next(row for row in committed["chat_threads"] if row["id"] == unrelated_thread_id)["project_id"] == source_id
        assert committed["chat_messages"] == before["chat_messages"]
        assert committed["thread_documents"] == before["thread_documents"]
        for table in ("uploaded_documents", "generated_documents", "media_assets", "uploaded_images", "generated_images"):
            selected_rows = [row for row in committed[table] if row.get("thread_id") in thread_ids]
            assert selected_rows
            assert {row["project_id"] for row in selected_rows} == {destination_id}
        selected_project_links = [
            row for row in committed["project_document_links"]
            if row["document_id"] in {uploaded_document_id, generated_document_id}
        ]
        assert len(selected_project_links) == 2
        assert {row["project_id"] for row in selected_project_links} == {destination_id}
        assert next(row for row in committed["uploaded_documents"] if row["id"] == unrelated_document_id)["project_id"] == source_id
        with conn.cursor() as cur:
            for table in ("chat_threads", "uploaded_documents", "generated_documents", "media_assets", "uploaded_images", "generated_images", "project_document_links"):
                rows = before[table]
                if table == "chat_threads":
                    manifest = [(row["id"], row["project_id"]) for row in rows if row["id"] in thread_ids]
                    cur.executemany(f"UPDATE {table} SET project_id=%s WHERE id=%s", [(old_project, row_id) for row_id, old_project in manifest])
                elif table == "project_document_links":
                    selected_document_ids = {uploaded_document_id, generated_document_id}
                    manifest = [
                        (row["id"], row["project_id"])
                        for row in rows
                        if row["document_id"] in selected_document_ids
                    ]
                    cur.executemany(f"UPDATE {table} SET project_id=%s WHERE id=%s", [(old_project, row_id) for row_id, old_project in manifest])
                else:
                    manifest = [
                        (row["id"], row["project_id"])
                        for row in rows
                        if row.get("project_id") == source_id
                        and row.get("thread_id") in thread_ids
                    ]
                    cur.executemany(f"UPDATE {table} SET project_id=%s WHERE id=%s", [(old_project, row_id) for row_id, old_project in manifest])
        # Reverse only manifest rows and confirm the exact prior graph returns.
    with db._connect() as conn:
        assert snapshot(conn) == before
