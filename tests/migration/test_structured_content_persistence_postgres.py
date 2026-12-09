"""Real Alembic and document persistence proof on disposable PostgreSQL."""

# These shared pytest fixtures intentionally overlap function parameter names.
# ruff: noqa: F811

# These shared pytest fixtures intentionally overlap function parameter names.

import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from guardian.core.auth import AuthenticatedUser
from guardian.core.pgdb import PgDB
from guardian.core.storage import StorageManager
from guardian.db import models
from guardian.services import structured_content_store as store
from guardian.services.account_export import build_account_export_zip
from tests.migration.test_persona_profile_manifest_binding_migration import (
    _insert_user,
    temporary_postgres,  # noqa: F401 - shared disposable PostgreSQL fixture
)
from tests.services.test_structured_content_store import rich_capture

PARENT = "4f89a1c72e6d"
REVISION = "f4b73d8a2c10"


def _legacy(conn):
    for owner in ("a", "b"):
        _insert_user(conn, owner)
        conn.execute(
            text("INSERT INTO projects (name, user_id) VALUES (:name,:name)"),
            {"name": owner},
        )
    conn.execute(text("""
        INSERT INTO uploaded_documents (id,user_id,project_id,filename,filesize,mime_type,src_url)
        VALUES ('legacy','a',1,'existing.txt',8,'text/plain','/media/documents/existing.txt')
    """))
    return dict(
        conn.execute(text("SELECT * FROM uploaded_documents WHERE id='legacy'"))
        .mappings()
        .one()
    )


def test_migration_lineage_legacy_and_empty_downgrade(temporary_postgres):
    config, dsn = temporary_postgres
    engine = create_engine(dsn)
    try:
        command.upgrade(config, PARENT)
        with engine.begin() as conn:
            before = _legacy(conn)
        command.upgrade(config, REVISION)
        for table in ("structured_snapshots", "structured_document_mappings"):
            assert inspect(engine).get_foreign_keys(table)
            assert inspect(engine).get_unique_constraints(table)
        command.downgrade(config, PARENT)
        assert not inspect(engine).has_table("structured_snapshots")
        command.upgrade(config, "head")
        with engine.connect() as conn:
            assert (
                conn.scalar(text("SELECT version_num FROM alembic_version"))
                == ScriptDirectory.from_config(config).get_current_head()
            )
            assert (
                dict(
                    conn.execute(
                        text("SELECT * FROM uploaded_documents WHERE id='legacy'")
                    )
                    .mappings()
                    .one()
                )
                == before
            )
            assert conn.scalar(text("SELECT count(*) FROM structured_snapshots")) == 0
    finally:
        engine.dispose()


@pytest.fixture
def live(temporary_postgres, tmp_path, monkeypatch):
    config, dsn = temporary_postgres
    command.upgrade(config, "head")
    engine = create_engine(dsn)
    monkeypatch.setenv("GUARDIAN_API_KEY", "test-key")
    monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", "a")
    request = Request(
        {"type": "http", "app": FastAPI(), "headers": [(b"x-api-key", b"test-key")]}
    )
    try:
        with engine.begin() as conn:
            _legacy(conn)
        yield config, dsn, engine, SimpleNamespace(
            get_session=sessionmaker(engine)
        ), request, StorageManager("local", base_path=str(tmp_path))
    finally:
        engine.dispose()


def test_racing_claims_constraints_downgrade_and_export(live, monkeypatch):
    config, dsn, engine, db, request, storage = live
    # Both candidates have written distinct, verified private files before
    # either writer can claim the original account's key.
    stage = store._stage
    barrier = Barrier(2, timeout=15)

    def stage_together(*args):
        rows = stage(*args)
        barrier.wait()
        return rows

    with monkeypatch.context() as m:
        m.setattr(store, "_stage", stage_together)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(
                    store._persist_acquired,
                    request,
                    db,
                    "same",
                    rich_capture(),
                    storage,
                )
                for _ in range(2)
            ]
            a, b = [future.result(timeout=30) for future in futures]
    assert a == b and len(a.documents) == 6
    assert len(list(storage.provider.base_path.rglob("*.json"))) == 6
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM structured_snapshots")) == 1
        assert (
            conn.scalar(text("SELECT count(*) FROM structured_document_mappings")) == 6
        )
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM project_document_links WHERE is_enabled=false"
                )
            )
            == 6
        )
        assert conn.scalar(text("SELECT count(*) FROM media_assets")) == 6
    snapshot = a.snapshot_id
    doc = next(iter(a.documents))
    for statement in (
        "UPDATE structured_snapshots SET fingerprint='other'",
        "UPDATE structured_document_mappings SET source_id='other'",
        """INSERT INTO structured_document_mappings
            SELECT 'legacy',snapshot_id,user_id,project_id,source_kind,source_id FROM structured_document_mappings LIMIT 1""",
        """INSERT INTO structured_document_mappings(document_id,snapshot_id,user_id,project_id,source_kind,source_id)
            VALUES ('legacy',:snapshot,'b',2,'page','other')""",
        """INSERT INTO structured_snapshots SELECT 'new',user_id,project_id,admission_key,fingerprint,document_count,receipt FROM structured_snapshots LIMIT 1""",
    ):
        with pytest.raises(DBAPIError), engine.begin() as conn:
            conn.execute(text(statement), {"snapshot": snapshot})
    with pytest.raises(RuntimeError, match="Downgrade would discard"):
        command.downgrade(config, PARENT)
    with engine.connect() as conn:
        assert (
            conn.scalar(text("SELECT version_num FROM alembic_version"))
            == ScriptDirectory.from_config(config).get_current_head()
        )
    engine.dispose()
    cold_storage = StorageManager("local", base_path=str(storage.provider.base_path))
    assert store.read_admission(request, db, "same", storage=cold_storage) == a
    assert store.read_document(request, db, doc, storage=storage) == a.documents[doc]
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM uploaded_documents WHERE id=:id"), {"id": doc})
    with pytest.raises(PermissionError):
        store._persist_acquired(request, db, "same", rich_capture(), storage)
    with engine.connect() as conn:
        assert (
            conn.scalar(text("SELECT count(*) FROM structured_document_mappings")) == 5
        )

    export_db = PgDB(dsn)
    try:
        with pytest.raises(
            RuntimeError, match="structured_content_requires_account_export_v12"
        ):
            build_account_export_zip(
                export_db,
                AuthenticatedUser("a", "user"),
                schema_version="account-export.v3",
            )
        archive_path = Path(
            build_account_export_zip(export_db, AuthenticatedUser("a", "user"))
        )
        with zipfile.ZipFile(archive_path) as archive:
            manifest = json.loads(archive.read("manifest.json"))
        assert manifest["schema_version"] == "account-export.v12"
        archive_path.unlink()
        other = Path(
            build_account_export_zip(export_db, AuthenticatedUser("b", "user"))
        )
        assert other.is_file()
        other.unlink()
    finally:
        export_db._sa_engine.dispose()


def test_partial_flush_failure_rolls_back_every_family(live):
    _, _, engine, db, request, storage = live
    flushed = []

    def fail(conn, cursor, sql, parameters, context, many):
        if sql.startswith("INSERT INTO structured_document_mappings"):
            flushed.append(True)
            raise RuntimeError("injected after body and link rows")

    event.listen(engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="injected"):
            store._persist_acquired(request, db, "rollback", rich_capture(), storage)
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    assert flushed and not list(storage.provider.base_path.rglob("*.json"))
    with db.get_session() as session:
        for model in (
            models.StructuredSnapshot,
            models.StructuredDocumentMapping,
            models.MediaAsset,
            models.ProjectDocumentLink,
        ):
            assert session.query(model).count() == 0
        assert session.query(models.UploadedDocument.id).all() == [("legacy",)]
    assert (
        len(
            store._persist_acquired(
                request, db, "rollback", rich_capture(), storage
            ).documents
        )
        == 6
    )


def test_lost_database_commit_response_preserves_winning_bytes(live):
    from sqlalchemy.orm import Session

    _, _, engine, db, request, storage = live

    class LostAcknowledgment(Session):
        def commit(self):
            super().commit()
            raise OSError("database acknowledgment lost")

    interrupted = SimpleNamespace(
        get_session=sessionmaker(engine, class_=LostAcknowledgment)
    )
    with pytest.raises(store.PublishedSnapshotError) as exc:
        store._persist_acquired(
            request, interrupted, "ambiguous", rich_capture(), storage
        )
    engine.dispose()
    cold = store.read_admission(request, db, "ambiguous", storage=storage)
    assert cold.snapshot_id == exc.value.snapshot_id
    assert (
        store._persist_acquired(request, db, "ambiguous", rich_capture(), storage)
        == cold
    )
    assert (
        len(list(storage.provider.base_path.rglob("*.json")))
        == len(cold.documents)
        == 6
    )
