"""Creation custody on disposable PostgreSQL through the canonical importer."""

import io
import json
import zipfile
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
from guardian.core.db import GuardianDB
from guardian.core.import_materialization_binding import ImportMaterializationError
from guardian.core.imported_message_provenance import (
    EvidenceRevision,
    ImportedOriginStatus,
    content_digest,
    verify_imported_message,
)
from guardian.core.openai_import_routing import OpenAIImportPlacementConflict
from guardian.core.pgdb import PgDB
from guardian.core.storage import StorageManager
from guardian.db.models import ChatMessage
from guardian.queue.account_import_queue import TASK_TYPE
from guardian.services.openai_account_import import (
    OpenAIAccountImportService,
    StagedImportFile,
)
from guardian.workers.account_import_worker import process_account_import_task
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


def stage_selected_import(db, tmp_path, source, files, *, account=OWNER):
    service = OpenAIAccountImportService(
        db=GuardianDB(db._sa_url),
        staging_storage=StorageManager(
            "local", base_path=tmp_path / "staged", url_prefix="/internal"
        ),
        media_storage=StorageManager(
            "local", base_path=tmp_path / "media", url_prefix="/media"
        ),
        emit_event=lambda *_args, **_kwargs: None,
        enqueue_task=lambda *_args, **_kwargs: None,
        enqueue_import_embedding_task=lambda *_args, **_kwargs: "synthetic-embedding-task",
    )
    job = service.create_job(
        user_id=account,
        openai_import_source_id=source,
        total_file_count=len(files),
        total_byte_count=sum(map(len, files.values())),
    )["job_id"]
    service.stage_files(
        job_id=job,
        user_id=account,
        files=[StagedImportFile(path, data) for path, data in files.items()],
    )
    service.finalize_job(job_id=job, user_id=account)
    return service, {"type": TASK_TYPE, "job_id": job, "user_id": account}


def import_staged_record(db, tmp_path, item, source, *, account=OWNER, error=None):
    service, task = stage_selected_import(
        db,
        tmp_path,
        source,
        {"conversations.json": json.dumps([item]).encode()},
        account=account,
    )
    result = process_account_import_task(task, service=service)
    job = service.get_worker_job(job_id=task["job_id"], user_id=account)
    if error is None:
        assert result is True, job["error_details"]
        assert job["status"] in {"completed", "completed_with_warnings"}
    else:
        assert result is False
        assert job["status"] == "failed"
        assert any(error in detail["message"] for detail in job["error_details"]), job[
            "error_details"
        ]
        assert not job["checkpoint"].get("conversation_ids")
    return job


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


def test_pg_creation_replay_current_authority_and_erasure(proof, tmp_path):
    db, config, source, job = proof
    other_source, other_job = seed_import(db, OTHER)
    same_owner_source, _ = seed_import(db, OWNER, label="Another logical source")
    item = record()
    import_staged_record(db, tmp_path, item, source)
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
    import_staged_record(
        db,
        tmp_path,
        record("wrong-conversation"),
        source,
        error="Saved OpenAI import authority is unavailable",
    )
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
    with pytest.raises(
        ImportMaterializationError, match="Witnessed OpenAI replay requires"
    ):
        ingest(item, source, job)
    import_staged_record(db, tmp_path, item, source)
    assert stored(db) == [{**original, "project_id": moved} for original in rows]
    import_staged_record(
        db,
        tmp_path,
        record(text="Contradictory replay"),
        source,
        error="Witnessed OpenAI message replay conflicts",
    )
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


def test_pg_no_promotion_and_conversation_rollback(proof, monkeypatch, tmp_path):
    db, _, source, _ = proof
    import_staged_record(db, tmp_path, record("legacy-before-migration"), source)
    assert all(
        row["imported_origin_custody"] is None
        for row in stored(db, "legacy-before-migration")
    )
    malformed = record("mapping-kind-unsupported")
    malformed["mapping"]["m1"]["id"] = "not-the-original-mapping-key"
    import_staged_record(db, tmp_path, malformed, source)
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
    import_staged_record(
        db,
        tmp_path,
        record("rollback"),
        source,
        error="synthetic failure",
    )
    assert stored(db, "rollback") == []
    with db._connect() as conn:
        assert (
            conn.execute(
                "SELECT 1 FROM chat_threads WHERE metadata->>'source_thread_id'='rollback'"
            ).fetchone()
            is None
        )


def test_postgres_metadata_initializer_installs_the_same_guard(proof, tmp_path):
    db, _, source, _ = proof
    import_staged_record(db, tmp_path, record(), source)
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


def _zip_files(files):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return output.getvalue()


def _conversation_file(item):
    return json.dumps([item], ensure_ascii=False).encode("utf-8")


def test_pg_zip_shards_and_unbound_running_job(proof, tmp_path):
    db, _, source, job = proof
    ingest(record("direct-unbound"), source, job)
    direct = stored(db, "direct-unbound")
    assert len(direct) == 2
    assert all(entry["imported_origin_custody"] is None for entry in direct)

    service, task = stage_selected_import(
        db,
        tmp_path,
        source,
        {
            "export.zip": _zip_files(
                {
                    "nested/conversations-001.json": _conversation_file(
                        record("zip-first")
                    ),
                    "nested/conversations-002.json": _conversation_file(
                        record("zip-second")
                    ),
                }
            )
        },
    )
    assert process_account_import_task(task, service=service)
    for key in ("zip-first", "zip-second"):
        rows = stored(db, key)
        assert len(rows) == 2
        assert all(
            row["imported_origin_custody"] == "openai_saved_source_v1" for row in rows
        )
        assert all(
            row["extra_meta"]["imported_message_origin"]["content_sha256"]
            == content_digest(row["content"])
            for row in rows
        )
    final = service.get_worker_job(job_id=task["job_id"], user_id=OWNER)
    assert set(final["checkpoint"]["conversation_ids"]) == {"zip-first", "zip-second"}


@pytest.mark.parametrize(
    "phase",
    [
        "loose-bytes",
        "zip-member",
        "added-file",
        "alias",
        "conversation-spool",
        "message-spool",
    ],
)
def test_pg_worker_denies_unverified_input(proof, tmp_path, monkeypatch, phase):
    from backend.rag import openai_export_adapter as adapter
    from backend.rag import openai_export_conversation_import as importer
    from guardian.workers import account_import_worker as worker

    db, _, source, _ = proof
    item = record("verified-input")
    filename = "conversations.json"
    body = _conversation_file(item)
    if phase == "message-spool":
        filename = "messages.jsonl"
        body = b'{"conversation_id":"verified-input","id":"raw-message","role":"user","content":"Verified source"}\n'
    files = {filename: body}
    if phase in {"zip-member", "added-file", "alias"}:
        files = {"export.zip": _zip_files(files)}
    service, task = stage_selected_import(db, tmp_path, source, files)
    replacement = _conversation_file(record("unverified-input"))

    if phase in {"loose-bytes", "zip-member", "added-file", "alias"}:
        resolve = worker._resolve_export_root

        def change_workspace(*args, **kwargs):
            root = resolve(*args, **kwargs)
            path = root / filename
            if phase == "added-file":
                (root / "conversations-002.json").write_bytes(replacement)
            elif phase == "alias":
                path.unlink()
                outside = root.parent / "substitute.json"
                outside.write_bytes(body)
                path.symlink_to(outside)
            else:
                path.write_bytes(replacement)
            return root

        monkeypatch.setattr(worker, "_resolve_export_root", change_workspace)
    elif phase == "conversation-spool":
        order = importer._ordered_rows

        def change_ordering_spool(db, ordering):
            db.execute(
                "UPDATE conversations SET payload = ?",
                (json.dumps(record("unverified-input")),),
            )
            return order(db, ordering)

        monkeypatch.setattr(importer, "_ordered_rows", change_ordering_spool)
    else:
        import sqlite3

        connect = sqlite3.connect

        class ChangedMessageSpool(sqlite3.Connection):
            def execute(self, sql, args=()):
                if sql.startswith("SELECT DISTINCT conversation_id"):
                    super().execute(
                        """UPDATE messages SET payload =
                           '{"conversation_id":"verified-input","id":"raw-message","content":"Substituted"}'"""
                    )
                return super().execute(sql, args)

        def connect_to_spool(path, *args, **kwargs):
            if path.name == "messages.sqlite3":
                kwargs["factory"] = ChangedMessageSpool
            return connect(path, *args, **kwargs)

        monkeypatch.setattr(adapter.sqlite3, "connect", connect_to_spool)

    assert process_account_import_task(task, service=service) is False
    final = service.get_worker_job(job_id=task["job_id"], user_id=OWNER)
    assert final["status"] == "failed"
    assert (
        "outside its materialization" if phase == "alias" else "conflicts"
    ) in final["error_details"][-1]["message"]
    assert not final["checkpoint"].get("conversation_ids")
    assert stored(db, "verified-input") == stored(db, "unverified-input") == []


@pytest.mark.parametrize(
    ("field", "substitution"),
    [
        ("source_thread_id", "other-conversation"),
        ("source_message_id", "other-node"),
        ("mapping_node_record_id", "other-mapping-id"),
        ("raw_role", "assistant"),
        ("role", "assistant"),
        ("content", "different normalized bytes"),
        ("source_time_basis", "conversation"),
        ("source_is_internal", True),
    ],
)
def test_pg_writer_denies_changed_normalization(
    proof, tmp_path, monkeypatch, field, substitution
):
    db, _, source, _ = proof
    writer = db.create_imported_openai_message

    def write_with_substitution(*, record, **kwargs):
        return writer(record={**record, field: substitution}, **kwargs)

    monkeypatch.setattr(db, "create_imported_openai_message", write_with_substitution)
    import_staged_record(
        db,
        tmp_path,
        record("verified-normalization"),
        source,
        error="OpenAI materialization record integrity conflicts",
    )
    assert stored(db, "verified-normalization") == []


def test_pg_materialization_rejects_unbound_records_and_scope_reuse(proof, tmp_path):
    db, _, source, _ = proof
    other_source, _ = seed_import(db, OTHER)
    raw = record("unrelated-archive")
    files = {"conversations.json": _conversation_file(record("admitted-archive"))}
    service, task = stage_selected_import(db, tmp_path, source, files)
    scope = {"job_id": task["job_id"], "user_id": OWNER}
    service.mark_running(**scope)
    first = service.materialize_staged_export(**scope, destination=tmp_path / "first")[
        "_materialization"
    ]
    second = service.materialize_staged_export(
        **scope, destination=tmp_path / "second"
    )["_materialization"]
    try:
        with pytest.raises(
            ImportMaterializationError, match="no materialization evidence"
        ):
            ingest_chatgpt_conversation_records(
                [raw],
                user_id=OWNER,
                openai_import_source_id=source,
                openai_import_job_id=task["job_id"],
                materialization=first,
            )
        for wrong_scope in (
            (str(uuid4()), OWNER, source),
            (task["job_id"], OTHER, source),
            (task["job_id"], OWNER, other_source),
        ):
            with pytest.raises(ImportMaterializationError, match="scope conflicts"):
                first.require_scope(*wrong_scope)
        payload = json.dumps(record("admitted-archive"))
        tag = first._tag("conversation", 0, payload)
        with pytest.raises(
            ImportMaterializationError, match="record integrity conflicts"
        ):
            second._verified_conversation(0, payload, tag)
    finally:
        first.close()
        second.close()
    with pytest.raises(ImportMaterializationError, match="scope conflicts"):
        first.require_scope(task["job_id"], OWNER, source)
    assert stored(db, "unrelated-archive") == stored(db, "admitted-archive") == []


def test_pg_same_job_rematerializes_after_commit_before_checkpoint(
    proof, tmp_path, monkeypatch
):
    db, _, source, _ = proof
    item = record("interrupted-conversation")
    service, task = stage_selected_import(
        db, tmp_path, source, {"conversations.json": _conversation_file(item)}
    )
    executions = []
    materialize = service.materialize_staged_export

    def observe_materialization(**kwargs):
        snapshot = materialize(**kwargs)
        executions.append(snapshot["_materialization"])
        return snapshot

    class WorkerInterrupted(BaseException):
        pass

    def interrupt(**kwargs):
        raise WorkerInterrupted

    monkeypatch.setattr(service, "materialize_staged_export", observe_materialization)
    with monkeypatch.context() as interruption:
        interruption.setattr(service, "record_conversation_batch", interrupt)
        with pytest.raises(WorkerInterrupted):
            process_account_import_task(task, service=service)

    original = stored(db, "interrupted-conversation")
    assert len(original) == 2
    assert all(
        row["imported_origin_custody"] == "openai_saved_source_v1" for row in original
    )
    job = service.get_worker_job(job_id=task["job_id"], user_id=OWNER)
    assert job["status"] == "running"
    assert not job["checkpoint"].get("conversation_ids")

    assert process_account_import_task(task, service=service) is True
    job = service.get_worker_job(job_id=task["job_id"], user_id=OWNER)
    assert job["checkpoint"]["conversation_ids"] == ["interrupted-conversation"]
    assert len(executions) == 2 and executions[0] is not executions[1]
    for execution in executions:
        with pytest.raises(ImportMaterializationError, match="scope conflicts"):
            execution.require_scope(task["job_id"], OWNER, source)
    assert stored(db, "interrupted-conversation") == original
