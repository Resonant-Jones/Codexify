"""Account-scoped Claude Imports placement on disposable PostgreSQL."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from alembic import command

from backend.rag import chatgpt_migration
from backend.rag.anthropic_export_adapter import import_anthropic_export_path
from backend.rag.chatgpt_migration import ingest_claude_export
from guardian.core import dependencies
from guardian.core.anthropic_import_routing import ensure_anthropic_project_binding
from guardian.core.pgdb import PgDB
from guardian.core.project_instructions import (
    read_project_instructions,
    write_active_project_instructions,
)
from guardian.db.models import ProjectInstructionRevision
from tests.migration.test_accepted_chat_source_custody_postgres import (
    disposable_database,  # noqa: F401 -- imported pytest fixture
)

OWNER_A = "claude-import-owner-a"
OWNER_B = "claude-import-owner-b"
LEGACY_OWNER = "claude-import-legacy-owner"
HEAD = "d14a7c6e58b1"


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


def test_adapter_projects_are_owner_scoped_and_only_verified_memberships_route(
    claude_postgres, tmp_path
):
    """Use the production adapter/writer with synthetic two-account exports."""
    db = claude_postgres
    from backend.rag.anthropic_export_adapter import ANTHROPIC_LOGICAL_SOURCE

    source_project_id = "synthetic-project-shared"
    stale_source_id = "synthetic-project-not-in-export"
    with db._connect() as conn:
        same_name_project_a = conn.execute(
            "INSERT INTO projects(user_id,name) VALUES (%s,%s) RETURNING id",
            (OWNER_A, "Synthetic Shared Project"),
        ).fetchone()["id"]
    ensure_anthropic_project_binding(
        db,
        user_id=OWNER_A,
        logical_source=ANTHROPIC_LOGICAL_SOURCE,
        source_project_id=stale_source_id,
        display_name="Stale same-account mapping",
    )

    export_root = tmp_path / "synthetic-claude-export"
    projects_dir = export_root / "projects"
    projects_dir.mkdir(parents=True)
    (projects_dir / f"{source_project_id}.json").write_text(
        json.dumps(
            {
                "uuid": source_project_id,
                "name": "Synthetic Shared Project",
                "prompt_template": "synthetic imported instructions",
                "docs": [
                    {
                        "uuid": "source-project-document",
                        "filename": "notes.md",
                        "content": "synthetic copied project text",
                    },
                    {
                        "uuid": "source-project-reference",
                        "filename": "remote.pdf",
                        "url": "https://files.invalid/remote.pdf",
                    },
                    {
                        "uuid": "source-project-unavailable",
                        "filename": "missing.pdf",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    conversations = [
        {
            "uuid": "verified-chat",
            "name": "Same display name as Project",
            "project_uuid": source_project_id,
            "chat_messages": [
                {"uuid": "verified-message", "sender": "human", "text": "synthetic chat"}
            ],
        },
        {
            "uuid": "stale-mapped-chat",
            "name": "Stale mapping must not capture this chat",
            "project_uuid": stale_source_id,
            "chat_messages": [
                {"uuid": "stale-mapped-message", "sender": "human", "text": "synthetic chat"}
            ],
        },
        {
            "uuid": "unknown-chat",
            "name": "Unknown Project ID",
            "project_uuid": "synthetic-unknown-project",
            "chat_messages": [
                {"uuid": "unknown-message", "sender": "human", "text": "synthetic chat"}
            ],
        },
        {
            "uuid": "missing-membership-chat",
            "name": "Missing Project ID",
            "chat_messages": [
                {"uuid": "missing-membership-message", "sender": "human", "text": "synthetic chat"}
            ],
        },
        {
            "uuid": "ambiguous-chat",
            "name": "Ambiguous source chat identity",
            "project_uuid": source_project_id,
            "chat_messages": [
                {"uuid": "ambiguous-message-a", "sender": "human", "text": "synthetic chat"}
            ],
        },
        {
            "uuid": "ambiguous-chat",
            "name": "Ambiguous source chat identity",
            "project_uuid": "synthetic-unknown-project",
            "chat_messages": [
                {"uuid": "ambiguous-message-b", "sender": "assistant", "text": "synthetic reply"}
            ],
        },
    ]
    (export_root / "conversations.json").write_text(
        json.dumps(conversations), encoding="utf-8"
    )

    first_a = import_anthropic_export_path(export_root, user_id=OWNER_A)
    # The historical message-id index is global. Keep the same source Project
    # identity but use a second synthetic account's distinct chat/message IDs.
    # Identical cross-account message-ID imports remain a separately recorded
    # architecture limitation, rather than being misreported as qualified.
    export_root_b = tmp_path / "synthetic-claude-export-account-b"
    projects_dir_b = export_root_b / "projects"
    projects_dir_b.mkdir(parents=True)
    (projects_dir_b / f"{source_project_id}.json").write_text(
        (projects_dir / f"{source_project_id}.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    conversations_b = json.loads(json.dumps(conversations))
    for index, conversation in enumerate(conversations_b):
        conversation["uuid"] = f"account-b-{conversation['uuid']}-{index}"
        for message_index, message in enumerate(conversation["chat_messages"]):
            message["uuid"] = f"account-b-{message['uuid']}-{index}-{message_index}"
    (export_root_b / "conversations.json").write_text(
        json.dumps(conversations_b), encoding="utf-8"
    )
    first_b = import_anthropic_export_path(export_root_b, user_id=OWNER_B)
    assert first_a.errors == []
    assert first_b.errors == []
    assert first_a.project_preview.unresolved_chat_count == 4
    assert first_a.unassigned_chat_count == 4

    with db._connect() as conn:
        project_a = conn.execute(
            """SELECT p.id,p.user_id,p.name FROM imported_project_bindings b
               JOIN projects p ON p.id=b.project_id
               WHERE b.user_id=%s AND b.provider='anthropic'
                 AND b.logical_source=%s AND b.source_project_id=%s""",
            (OWNER_A, ANTHROPIC_LOGICAL_SOURCE, source_project_id),
        ).fetchone()
        project_b = conn.execute(
            """SELECT p.id,p.user_id,p.name FROM imported_project_bindings b
               JOIN projects p ON p.id=b.project_id
               WHERE b.user_id=%s AND b.provider='anthropic'
                 AND b.logical_source=%s AND b.source_project_id=%s""",
            (OWNER_B, ANTHROPIC_LOGICAL_SOURCE, source_project_id),
        ).fetchone()
        owner_projects = {
            row["user_id"] for row in conn.execute(
                "SELECT user_id FROM imported_project_bindings WHERE source_project_id=%s",
                (source_project_id,),
            ).fetchall()
        }
        threads = conn.execute(
            """SELECT id,title,project_id,metadata->>'source_thread_id' AS source_thread_id
               FROM chat_threads WHERE user_id=%s AND origin_system='anthropic'""",
            (OWNER_A,),
        ).fetchall()
        imports_id_a = conn.execute(
            "SELECT id FROM projects WHERE user_id=%s AND system_role='imports' AND archived_at IS NULL",
            (OWNER_A,),
        ).fetchone()["id"]
    assert project_a["user_id"] == OWNER_A
    assert project_b["user_id"] == OWNER_B
    assert project_a["id"] != project_b["id"]
    assert project_a["id"] != same_name_project_a
    assert project_a["name"] != "Synthetic Shared Project"
    assert owner_projects == {OWNER_A, OWNER_B}
    thread_by_source = {row["source_thread_id"]: row for row in threads}
    assert thread_by_source["verified-chat"]["project_id"] == project_a["id"]
    for source_thread_id in (
        "stale-mapped-chat",
        "unknown-chat",
        "missing-membership-chat",
        "ambiguous-chat",
    ):
        assert thread_by_source[source_thread_id]["project_id"] == imports_id_a

    # Explicit membership evidence is tied to one unique source chat ID;
    # duplicate chat IDs with differing claims remain in Imports.
    membership_status = {
        item["source_chat_id"]: item["status"]
        for item in first_a.project_preview.chat_memberships
    }
    assert membership_status["verified-chat"] == "verified_explicit_source_id"
    assert membership_status["unknown-chat"] == "unresolved_unknown_or_ambiguous_project_uuid"
    assert membership_status["missing-membership-chat"] == "unresolved_missing_project_uuid"
    assert membership_status["ambiguous-chat"] == "unresolved_ambiguous_source_chat_id"

    # Project text is copied with source scope and IDs. Link-only and absent
    # originals are reported as different availability states.
    copied = next(item for item in first_a.documents if item.source_document_id == "source-project-document")
    assert copied.source_project_id == source_project_id
    assert copied.source_project_status == "identified"
    assert copied.materialization == "copied_extracted_text"
    assert first_a.reference_link_count == 1
    assert first_a.unavailable_original_count == 1

    # The imported instruction is an inert, source-identified draft only.
    with db._sa_session() as session:
        instructions = read_project_instructions(
            session, account_id=OWNER_A, project_id=project_a["id"]
        )
    assert instructions["active"] is None
    assert [item["content"] for item in instructions["drafts"]] == [
        "synthetic imported instructions"
    ]
    assert instructions["drafts"][0]["source_project_id"] == source_project_id
    assert "synthetic imported instructions" not in json.dumps(first_a.to_dict())
    with db._sa_session() as session:
        write_active_project_instructions(
            session,
            account_id=OWNER_A,
            project_id=project_a["id"],
            content="owner active instructions",
            expected_revision=0,
        )

    # Replay creates no duplicate project, thread, message, or draft. User
    # rename and move decisions survive later replay.
    replay = import_anthropic_export_path(export_root, user_id=OWNER_A)
    assert replay.conversations_imported == 0
    assert replay.messages_imported == 0
    with db._connect() as conn:
        user_move_project = conn.execute(
            "INSERT INTO projects(user_id,name) VALUES (%s,'User destination') RETURNING id",
            (OWNER_A,),
        ).fetchone()["id"]
        conn.execute(
            "UPDATE projects SET name='User renamed Project' WHERE id=%s",
            (project_a["id"],),
        )
        conn.execute(
            "UPDATE chat_threads SET title='User renamed chat',project_id=%s WHERE id=%s",
            (user_move_project, thread_by_source["verified-chat"]["id"]),
        )
    (projects_dir / f"{source_project_id}.json").write_text(
        json.dumps(
            {
                "uuid": source_project_id,
                "name": "Source name changed",
                "prompt_template": "new synthetic source instructions",
                "docs": [],
            }
        ),
        encoding="utf-8",
    )
    replay_after_edits = import_anthropic_export_path(export_root, user_id=OWNER_A)
    assert replay_after_edits.conversations_imported == 0
    assert any(
        item["code"] == "source_instruction_changed_existing_preserved"
        for item in replay_after_edits.warning_details
    )
    with db._connect() as conn:
        updated_project = conn.execute(
            "SELECT name FROM projects WHERE id=%s", (project_a["id"],)
        ).fetchone()
        updated_thread = conn.execute(
            "SELECT title,project_id FROM chat_threads WHERE id=%s",
            (thread_by_source["verified-chat"]["id"],),
        ).fetchone()
    assert updated_project["name"] == "User renamed Project"
    assert updated_thread == {"title": "User renamed chat", "project_id": user_move_project}
    with db._sa_session() as session:
        after_source_edit = read_project_instructions(
            session, account_id=OWNER_A, project_id=project_a["id"]
        )
    assert after_source_edit["active"]["content"] == "owner active instructions"
    assert after_source_edit["drafts"][0]["content"] == "synthetic imported instructions"

    # Archiving stops future memberships from entering the archived Project;
    # deleting it leaves a tombstone so later replay never recreates it.
    with db._connect() as conn:
        conn.execute("UPDATE projects SET archived_at=now() WHERE id=%s", (project_a["id"],))
    conversations.append(
        {
            "uuid": "archived-project-new-chat",
            "name": "New chat while archived",
            "project_uuid": source_project_id,
            "chat_messages": [
                {"uuid": "archived-project-new-message", "sender": "human", "text": "synthetic"}
            ],
        }
    )
    (export_root / "conversations.json").write_text(json.dumps(conversations), encoding="utf-8")
    archived_replay = import_anthropic_export_path(export_root, user_id=OWNER_A)
    with db._connect() as conn:
        archived_new_thread = conn.execute(
            "SELECT project_id FROM chat_threads WHERE user_id=%s AND metadata->>'source_thread_id'=%s",
            (OWNER_A, "archived-project-new-chat"),
        ).fetchone()
        current_imports_id = conn.execute(
            "SELECT id FROM projects WHERE user_id=%s AND system_role='imports' AND archived_at IS NULL",
            (OWNER_A,),
        ).fetchone()["id"]
    assert archived_new_thread["project_id"] == current_imports_id
    assert any(item["code"] == "project_membership_archived" for item in archived_replay.warning_details)

    with db._connect() as conn:
        conn.execute("DELETE FROM projects WHERE id=%s", (project_a["id"],))
    conversations.append(
        {
            "uuid": "deleted-project-new-chat",
            "name": "New chat after deletion",
            "project_uuid": source_project_id,
            "chat_messages": [
                {"uuid": "deleted-project-new-message", "sender": "human", "text": "synthetic"}
            ],
        }
    )
    (export_root / "conversations.json").write_text(json.dumps(conversations), encoding="utf-8")
    deleted_replay = import_anthropic_export_path(export_root, user_id=OWNER_A)
    with db._connect() as conn:
        tombstone = conn.execute(
            "SELECT project_id FROM imported_project_bindings WHERE user_id=%s AND source_project_id=%s",
            (OWNER_A, source_project_id),
        ).fetchone()
        owned_matching_projects = conn.execute(
            "SELECT count(*) AS count FROM projects WHERE user_id=%s AND name LIKE 'Synthetic Shared Project%%'",
            (OWNER_A,),
        ).fetchone()["count"]
        deleted_new_thread = conn.execute(
            "SELECT project_id FROM chat_threads WHERE user_id=%s AND metadata->>'source_thread_id'=%s",
            (OWNER_A, "deleted-project-new-chat"),
        ).fetchone()
    assert tombstone["project_id"] is None
    assert owned_matching_projects == 1  # only the unrelated user Project remains
    assert deleted_new_thread["project_id"] == current_imports_id
    assert any(item["code"] == "mapped_project_deleted" for item in deleted_replay.warning_details)
    with db._sa_session() as session:
        active_after_replay = session.query(ProjectInstructionRevision).filter_by(
            project_id=project_a["id"], user_id=OWNER_A, status="active"
        ).count()
    # Project deletion intentionally removes its instruction history by FK.
    assert active_after_replay == 0


def test_binding_migration_rollback_preserves_projects_threads_and_instructions(
    claude_postgres, request
):
    db = claude_postgres
    config, _engine = request.getfixturevalue("disposable_database")
    imported = ingest_claude_export(
        json.dumps(
            [{
                "uuid": "rollback-thread",
                "chat_messages": [{"uuid": "rollback-message", "sender": "human", "text": "synthetic"}],
            }]
        ).encode(),
        user_id=OWNER_A,
    )
    assert imported["threads_imported"] == 1
    with db._connect() as conn:
        project_id = conn.execute(
            "INSERT INTO projects(user_id,name) VALUES (%s,'Rollback synthetic project') RETURNING id",
            (OWNER_A,),
        ).fetchone()["id"]
        thread_id = conn.execute(
            "SELECT id FROM chat_threads WHERE user_id=%s AND metadata->>'source_thread_id'='rollback-thread'",
            (OWNER_A,),
        ).fetchone()["id"]
    with db._sa_session() as session:
        ensure_anthropic_project_binding(
            db,
            user_id=OWNER_A,
            source_project_id="rollback-source-project",
            display_name="Rollback synthetic project",
        )
        # Keep an instruction draft on a user-owned project during schema rollback.
        from guardian.core.project_instructions import create_import_instruction_draft
        create_import_instruction_draft(
            session,
            account_id=OWNER_A,
            project_id=project_id,
            provider="anthropic",
            logical_source="anthropic-account-export-v1",
            source_project_id="rollback-source-project",
            content="synthetic inert draft",
        )
    with pytest.raises(Exception, match="Downgrade refused while external Project bindings exist"):
        command.downgrade(config, "9c4e1b7a62d3")
    with db._connect() as conn:
        assert conn.execute(
            "SELECT count(*) AS count FROM imported_project_bindings"
        ).fetchone()["count"] == 1
        assert conn.execute(
            "SELECT id FROM projects WHERE id=%s AND user_id=%s",
            (project_id, OWNER_A),
        ).fetchone()["id"] == project_id
        assert conn.execute(
            "SELECT id FROM chat_threads WHERE id=%s AND user_id=%s",
            (thread_id, OWNER_A),
        ).fetchone()["id"] == thread_id


def test_empty_binding_migration_downgrade_and_upgrade_preserves_user_content(
    claude_postgres, request
):
    db = claude_postgres
    config, _engine = request.getfixturevalue("disposable_database")
    imported = ingest_claude_export(
        json.dumps(
            [{
                "uuid": "empty-binding-rollback-thread",
                "chat_messages": [{
                    "uuid": "empty-binding-rollback-message",
                    "sender": "human",
                    "text": "synthetic rollback fixture",
                }],
            }]
        ).encode(),
        user_id=OWNER_A,
    )
    assert imported["threads_imported"] == 1
    with db._connect() as conn:
        project_id = conn.execute(
            "INSERT INTO projects(user_id,name) VALUES (%s,'Rollback preserved project') RETURNING id",
            (OWNER_A,),
        ).fetchone()["id"]
        thread_id = conn.execute(
            "SELECT id FROM chat_threads WHERE user_id=%s AND metadata->>'source_thread_id'=%s",
            (OWNER_A, "empty-binding-rollback-thread"),
        ).fetchone()["id"]

    command.downgrade(config, "9c4e1b7a62d3")
    with db._connect() as conn:
        assert conn.execute(
            "SELECT id FROM projects WHERE id=%s AND user_id=%s",
            (project_id, OWNER_A),
        ).fetchone()["id"] == project_id
        assert conn.execute(
            "SELECT id FROM chat_threads WHERE id=%s AND user_id=%s",
            (thread_id, OWNER_A),
        ).fetchone()["id"] == thread_id
        assert conn.execute(
            "SELECT count(*) AS count FROM chat_messages WHERE thread_id=%s",
            (thread_id,),
        ).fetchone()["count"] == 1

    command.upgrade(config, HEAD)
    with db._connect() as conn:
        assert conn.execute(
            "SELECT id FROM projects WHERE id=%s AND user_id=%s",
            (project_id, OWNER_A),
        ).fetchone()["id"] == project_id
        assert conn.execute(
            "SELECT id FROM chat_threads WHERE id=%s AND user_id=%s",
            (thread_id, OWNER_A),
        ).fetchone()["id"] == thread_id
        assert conn.execute(
            "SELECT count(*) AS count FROM imported_project_bindings"
        ).fetchone()["count"] == 0
