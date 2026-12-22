"""Mandatory disposable PostgreSQL schema, transaction and filesystem custody proof."""

# Imported pytest fixtures intentionally share names with fixture arguments.
# ruff: noqa: F811

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from guardian.connections.notion import attachments
from guardian.db import models
from guardian.services import (
    structured_attachment_store as custody,
)
from guardian.services import (
    structured_content_store as documents,
)
from tests.connections.test_notion_attachment_acquisition import PDF
from tests.migration.test_structured_content_persistence_postgres import (
    _legacy,
    live,  # noqa: F401
    temporary_postgres,  # noqa: F401
)
from tests.services.test_structured_content_store import rich_capture

PARENT = "f4b73d8a2c10"
REVISION = "fb390e27d614"


def test_parent_upgrade_legacy_and_empty_round_trip(temporary_postgres):
    config, dsn = temporary_postgres
    engine = create_engine(dsn)
    try:
        command.upgrade(config, PARENT)
        with engine.begin() as conn:
            legacy = _legacy(conn)
            conn.execute(
                text(
                    "INSERT INTO structured_snapshots VALUES ('s','a',1,'k','hash',1,'{}')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO structured_document_mappings VALUES ('legacy','s','a',1,'page','src')"
                )
            )
        for _ in range(2):
            command.upgrade(config, REVISION)
            assert (
                len(inspect(engine).get_foreign_keys("structured_attachment_custody"))
                == 2
            )
            with engine.connect() as conn:
                assert (
                    conn.scalar(text("SELECT version_num FROM alembic_version"))
                    == REVISION
                )
                assert (
                    dict(
                        conn.execute(
                            text("SELECT * FROM uploaded_documents WHERE id='legacy'")
                        )
                        .mappings()
                        .one()
                    )
                    == legacy
                )
                assert (
                    conn.scalar(
                        text("SELECT count(*) FROM structured_attachment_custody")
                    )
                    == 0
                )
                assert (
                    conn.scalar(
                        text(
                            "SELECT source_id FROM structured_document_mappings WHERE document_id='legacy'"
                        )
                    )
                    == "src"
                )
            command.downgrade(config, PARENT)
            assert not inspect(engine).has_table("structured_attachment_custody")
    finally:
        engine.dispose()


@pytest.fixture
def admitted(live, tmp_path):
    config, _, engine, db, request, storage = live
    capture = rich_capture()
    row = capture.normalized.documents["task-a"]
    capture.normalized.documents["alpha"].body.append(deepcopy(row.body[2]))
    snap = documents._persist_acquired(request, db, "files", capture, storage)
    paths = [
        custody.Occurrence(snap.snapshot_id, doc, path)
        for doc, body in snap.documents.items()
        for path, _ in custody.occurrences(body["document"])
    ]
    assert len(paths) == 2

    def publish(occurrence, data=PDF, session_db=None):
        import tempfile

        with tempfile.TemporaryDirectory(dir=tmp_path) as temp:
            src = Path(temp) / "test.pdf"
            src.write_bytes(data)
            auth = custody._authority(request, db, storage, occurrence)
            return custody.publish(
                request,
                session_db or db,
                storage,
                occurrence,
                auth,
                lambda session: None,
                {},
                src,
                attachments.inspect_file(src),
            )

    return config, engine, db, request, storage, snap, paths, publish


@pytest.mark.parametrize("race", ["same", "different", "shared"])
def test_racing_verification_and_constraints(admitted, monkeypatch, race):
    config, engine, db, request, storage, snap, paths, publish = admitted
    barrier = Barrier(2, timeout=15)
    upload = storage.upload_stream

    def together(*args):
        result = upload(*args)
        barrier.wait()
        return result

    other = PDF.replace(b"Catalog", b"Content") if race == "different" else PDF
    with monkeypatch.context() as m:
        m.setattr(storage, "upload_stream", together)
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [
                pool.submit(publish, paths[0], PDF),
                pool.submit(publish, paths[int(race == "shared")], other),
            ]
            errors = [job.exception(timeout=30) for job in jobs]
    if race == "different":
        assert (
            sum(isinstance(e, custody.CustodyConflict) for e in errors) == 1
            and errors.count(None) == 1
        )
    else:
        assert errors == [None, None] and jobs[0].result() == jobs[1].result()
    assert len(list((storage.provider.base_path / custody.PREFIX).iterdir())) == 1
    with engine.connect() as conn:
        assert conn.scalar(
            text("SELECT count(*) FROM structured_attachment_custody")
        ) == 1 + int(race == "shared")
    if race != "shared":
        return
    for invalid in (
        "UPDATE structured_attachment_custody SET user_id='b', project_id=2",
        "UPDATE structured_attachment_custody SET state='failed'",
        "UPDATE structured_attachment_custody SET asset_id=NULL",
        "UPDATE structured_attachment_custody SET retryable=TRUE",
        "UPDATE structured_attachment_custody SET state='failed',asset_id=NULL,verified_at=NULL,reason='invented'",
        "UPDATE structured_attachment_custody SET asset_id='foreign-asset'",
        "INSERT INTO structured_attachment_custody SELECT * FROM structured_attachment_custody",
    ):
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(text(invalid))
    # A real asset in another account/Project cannot satisfy the scoped FK.
    with engine.begin() as conn:
        conn.execute(
            text(
                """INSERT INTO media_assets (id,project_id,user_id,media_kind,provenance,content_hash,
            deterministic_id,normalized_slug,system_name,storage_prefix,src_url) VALUES
            ('foreign-asset',2,'b','document','imported','else','id','label','file','documents/','file')"""
            )
        )
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(
            text("UPDATE structured_attachment_custody SET asset_id='foreign-asset'")
        )
    with pytest.raises(RuntimeError, match="discard structured attachment custody"):
        command.downgrade(config, PARENT)
    with engine.connect() as conn:
        assert (
            conn.scalar(text("SELECT version_num FROM alembic_version"))
            == ScriptDirectory.from_config(config).get_current_head()
        )
    assert custody.read_attachment(request, db, storage, paths[1]) == PDF
    assert documents.read_admission(request, db, "files", storage=storage) == snap
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM uploaded_documents WHERE id=:id"),
            {"id": paths[0].document_id},
        )
        assert (
            conn.scalar(text("SELECT count(*) FROM structured_attachment_custody")) == 1
        )
        assert (
            conn.scalar(
                text("SELECT count(*) FROM media_assets WHERE content_hash=:hash"),
                {"hash": sha256(PDF).hexdigest()},
            )
            == 1
        )
    with pytest.raises(PermissionError):
        custody.read_attachment(request, db, storage, paths[0])
    assert custody.read_attachment(request, db, storage, paths[1]) == PDF


def test_sql_rollback_and_lost_commit_acknowledgment(admitted):
    _, engine, db, request, storage, _, paths, publish = admitted

    def fail(conn, cursor, sql, *args):
        if sql.startswith("INSERT INTO structured_attachment_custody"):
            raise RuntimeError("injected after custody insert")

    event.listen(engine, "after_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="injected"):
            publish(paths[0])
    finally:
        event.remove(engine, "after_cursor_execute", fail)
    assert not list((storage.provider.base_path / custody.PREFIX).iterdir())
    with db.get_session() as session:
        assert not session.query(models.StructuredAttachmentCustody).count()
        assert (
            not session.query(models.MediaAsset)
            .filter_by(storage_prefix=custody.PREFIX)
            .count()
        )

    class Lost(Session):
        def commit(self):
            super().commit()
            raise OSError("acknowledgment lost")

    result = publish(
        paths[0],
        session_db=SimpleNamespace(get_session=sessionmaker(engine, class_=Lost)),
    )
    assert result.state == custody.State.VERIFIED
    engine.dispose()
    assert custody.read_attachment(request, db, storage, paths[0]) == PDF
    assert (
        publish(paths[0]) == result
        and len(list((storage.provider.base_path / custody.PREFIX).iterdir())) == 1
    )


def test_publication_locks_source_grant_until_commit(admitted, monkeypatch, tmp_path):
    from sqlalchemy.exc import OperationalError

    from guardian.connections.notion import credentials

    _, engine, db, request, storage, _, paths, _ = admitted
    monkeypatch.setenv("CODEXIFY_ENABLE_KNOWLEDGE_OAUTH", "0")
    credentials.configure_token(db, "a", "secret")
    connection = credentials.AcquisitionConnection(db, "a")
    assert connection.token() == "secret"
    fence_observed = []

    def probe_after_flush(conn, cursor, sql, *args):
        if sql.startswith("INSERT INTO structured_attachment_custody"):
            with pytest.raises(OperationalError) as exc, engine.begin() as other:
                other.execute(
                    text(
                        "SELECT id FROM notion_connection_credentials WHERE user_id='a' FOR UPDATE NOWAIT"
                    )
                )
            assert exc.value.orig.sqlstate == "55P03"
            fence_observed.append(True)

    src = tmp_path / "source.pdf"
    src.write_bytes(PDF)
    auth = custody._authority(request, db, storage, paths[0])
    event.listen(engine, "after_cursor_execute", probe_after_flush)
    try:
        result = custody.publish(
            request,
            db,
            storage,
            paths[0],
            auth,
            connection.require_current,
            {},
            src,
            attachments.inspect_file(src),
        )
    finally:
        event.remove(engine, "after_cursor_execute", probe_after_flush)
    assert fence_observed == [True] and result.state == custody.State.VERIFIED
    credentials.disconnect(db, "a")
    assert custody.read_attachment(request, db, storage, paths[0]) == PDF


def test_incompatible_active_identity_fails_closed(admitted):
    _, engine, db, _request, storage, _, paths, publish = admitted
    with engine.begin() as conn:
        conn.execute(
            text(
                """INSERT INTO media_assets (id,project_id,user_id,media_kind,provenance,content_hash,
            deterministic_id,normalized_slug,system_name,storage_prefix,src_url) VALUES
            ('other-account',1,'b','document','imported',:digest,'id','label','file','documents/','foreign-file')"""
            ),
            {"digest": sha256(PDF).hexdigest()},
        )
    with pytest.raises(PermissionError, match="^Attachment unavailable$"):
        publish(paths[0])
    assert not list((storage.provider.base_path / custody.PREFIX).iterdir())
    with db.get_session() as session:
        assert not session.query(models.StructuredAttachmentCustody).count()
