"""Account-scoped Claude Imports placement on disposable PostgreSQL."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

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
