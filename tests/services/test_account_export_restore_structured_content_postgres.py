"""Clean-instance archive round trip for governed structured imports."""

# The shared authority fixture is imported so pytest can resolve its dependencies.
# ruff: noqa: F811

from __future__ import annotations

import hashlib
import io
import json
import uuid
import zipfile
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from guardian.connections.notion import credentials
from guardian.core.pgdb import PgDB
from guardian.core.storage import StorageManager
from guardian.db import models
from guardian.services import structured_attachment_store as custody
from guardian.services import structured_content_ingestion as ingestion
from guardian.services import structured_content_store
from guardian.services.account_export import build_account_export_zip
from guardian.services.account_restore import (
    AccountRestoreService,
    AccountRestoreValidationError,
)
from tests.command_bus.test_structured_import_dispatch import (
    ROOT,
    STAMP,
    _run_dispatch,
    admit,
    authority_env,  # noqa: F401 - pytest fixture registration
)
from tests.connections import test_notion_attachment_acquisition as binary
from tests.connections.test_notion_structured_acquisition import script_http, scripts
from tests.migration.test_persona_profile_manifest_binding_migration import (
    temporary_postgres,  # noqa: F401 - shared disposable PostgreSQL fixture
)


def _admin_url(url: str) -> str:
    return (
        make_url(url)
        .set(drivername="postgresql", database="postgres")
        .render_as_string(hide_password=False)
    )


def _database_url(url: str, name: str) -> str:
    return make_url(url).set(database=name).render_as_string(hide_password=False)


def _rewrite_member(archive_bytes: bytes, path: str, mutate, *, update_integrity=False):
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as source:
        members = {name: source.read(name) for name in source.namelist()}
    members[path] = mutate(members[path])
    if update_integrity:
        manifest = json.loads(members["manifest.json"])
        members["manifest.json"] = b""
        manifest["integrity"]["files"][path] = {
            "sha256": hashlib.sha256(members[path]).hexdigest(),
            "size_bytes": len(members[path]),
        }
        members["manifest.json"] = json.dumps(
            manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as result:
        for name, body in members.items():
            result.writestr(name, body)
    return output.getvalue()


def _rewrite_manifest(archive_bytes: bytes, mutate):
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as source:
        members = {name: source.read(name) for name in source.namelist()}
    manifest = json.loads(members["manifest.json"])
    mutate(manifest)
    members["manifest.json"] = json.dumps(
        manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as result:
        for name, body in members.items():
            result.writestr(name, body)
    return output.getvalue()


def _drop_member(archive_bytes: bytes, path: str) -> bytes:
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as source:
        members = {
            name: source.read(name) for name in source.namelist() if name != path
        }
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as result:
        for name, body in members.items():
            result.writestr(name, body)
    return output.getvalue()


def _populate_source(authority_env, monkeypatch, tmp_path):
    _, source_engine, source_db, request, app = authority_env
    # Source fixture comes through the governed Notion Command Bus path.
    monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "source-storage"))
    monkeypatch.setenv("IMPORT_STAGING_BASE_PATH", str(tmp_path / "source-staging"))
    replies = scripts()
    for block_number, filename in ((900, "manual.pdf"), (901, "manual-copy.pdf")):
        replies["GET", f"/blocks/{ROOT}/children", None]["results"].append(
            {
                "object": "block",
                "id": str(uuid.UUID(int=block_number)),
                "type": "file",
                "file": binary.descriptor(filename),
                "has_children": False,
                "last_edited_time": STAMP,
            }
        )
    script_http(monkeypatch, replies)
    binary.transport(monkeypatch)
    accepted = admit(source_db, request, admission_key="g3-roundtrip")
    attempt = ingestion.begin_notion_structured_import_attempt(
        source_db, accepted["job_id"]
    )
    _run_dispatch(source_db, app, attempt, publish=True)

    # Preserve a terminal partial capture in the same full-account archive.
    from tests.connections.test_notion_attachment_acquisition import transport

    transport(monkeypatch, status=429, data=b"", headers=[])
    partial = admit(
        source_db, request, admission_key="g3-roundtrip-partial", project_id=1
    )
    partial_attempt = ingestion.begin_notion_structured_import_attempt(
        source_db, partial["job_id"]
    )
    _run_dispatch(source_db, app, partial_attempt, publish=True)

    # A second Project and ordinary document exercise the full-account
    # archive alongside the imported page/database graph.
    with source_engine.begin() as conn:
        second_project = conn.scalar(
            text(
                "INSERT INTO projects (name,user_id) VALUES ('Project A2','a') RETURNING id"
            )
        )
        ordinary_id = str(uuid.uuid4())
        ordinary_key = "documents/ordinary-g3.txt"
        conn.execute(
            text(
                "INSERT INTO uploaded_documents "
                "(id,user_id,project_id,filename,filesize,mime_type,src_url,source_tag) "
                "VALUES (:id,'a',:project,'ordinary.txt',17,'text/plain',:url,'uploaded')"
            ),
            {
                "id": ordinary_id,
                "project": second_project,
                "url": "/media/" + ordinary_key,
            },
        )
    source_storage = StorageManager("local", base_path=str(tmp_path / "source-storage"))
    ordinary_bytes = b"ordinary account\n"
    source_storage.upload_file(ordinary_bytes, ordinary_key, "text/plain")

    credentials.disconnect(source_db, "a")

    def offline(*args, **kwargs):
        pytest.fail("Provider HTTP must remain disabled during export and restore")

    from guardian.connections.notion import service as notion_service

    monkeypatch.setattr(notion_service.requests, "request", offline)
    monkeypatch.setattr(binary.files, "_open", offline)
    return source_storage, ordinary_id, ordinary_key, ordinary_bytes


@pytest.mark.integration
def test_governed_structured_import_restores_to_clean_postgres_and_storage(
    authority_env, monkeypatch, tmp_path
):
    config, source_engine, source_db, request, _ = authority_env
    source_url = source_engine.url.render_as_string(hide_password=False)
    target_name = f"codexify_g3_target_{uuid.uuid4().hex[:12]}"
    target_url = _database_url(source_url, target_name)
    admin = psycopg.connect(_admin_url(source_url), autocommit=True)
    try:
        with admin.cursor() as cursor:
            cursor.execute(f'CREATE DATABASE "{target_name}"')
        target_config = Config(config.config_file_name)
        target_config.set_main_option("sqlalchemy.url", target_url)
        target_config.set_main_option(
            "script_location",
            str(Path(__file__).resolve().parents[2] / "guardian/db/migrations"),
        )
        monkeypatch.setenv("DATABASE_URL", target_url)
        monkeypatch.setenv("GUARDIAN_DATABASE_URL", target_url)
        command.upgrade(target_config, "head")

        source_storage, ordinary_id, ordinary_key, ordinary_bytes = _populate_source(
            authority_env, monkeypatch, tmp_path
        )
        source_pgdb = PgDB(source_url)
        archive_path = build_account_export_zip(source_pgdb, SimpleNamespace(id="a"))
        archive_bytes = Path(archive_path).read_bytes()
        Path(archive_path).unlink(missing_ok=True)
        with zipfile.ZipFile(__import__("io").BytesIO(archive_bytes)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            assert manifest["schema_version"] == "account-export.v12"
            for family in (
                "structured_snapshots",
                "structured_document_mappings",
                "structured_attachment_custody",
            ):
                assert manifest["entity_counts"][family] > 0
            source_snapshot = {
                family: json.loads(archive.read(f"entities/{family}.json"))
                for family in (
                    "structured_snapshots",
                    "structured_document_mappings",
                    "structured_attachment_custody",
                    "uploaded_documents",
                    "media_assets",
                )
            }
        with source_engine.connect() as conn:
            primary_snapshot_id = conn.scalar(
                text(
                    "SELECT id FROM structured_snapshots WHERE admission_key='g3-roundtrip'"
                )
            )

        # The destination is independently migrated, has no imported content,
        # and receives its own empty media directory.
        target_engine = create_engine(target_url)
        try:
            with target_engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO users (id,username,password_hash,role) VALUES ('a','a','x','guest')"
                    )
                )
            destination_storage = StorageManager(
                "local", base_path=str(tmp_path / "destination-storage")
            )
            target_db = PgDB(target_url)
            restore = AccountRestoreService(target_db, storage=destination_storage)
            with pytest.raises(AccountRestoreValidationError) as unsupported:
                restore.restore_from_zip(
                    _rewrite_manifest(
                        archive_bytes,
                        lambda manifest: manifest.update(
                            schema_version="account-export.v13"
                        ),
                    ),
                    user_id="a",
                )
            assert unsupported.value.code == "schema_version_unsupported"
            with pytest.raises(AccountRestoreValidationError) as cross_account:
                restore.restore_from_zip(archive_bytes, user_id="b")
            assert cross_account.value.code == "user_mismatch"
            with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
                manifest = json.loads(archive.read("manifest.json"))
                blob_path = manifest["blob_coverage"]["bundled_blob_paths"][0]
            with pytest.raises(AccountRestoreValidationError) as missing_binary:
                restore.restore_from_zip(
                    _drop_member(archive_bytes, blob_path), user_id="a"
                )
            assert missing_binary.value.code == "integrity_missing"
            with pytest.raises(AccountRestoreValidationError) as corrupt_binary:
                restore.restore_from_zip(
                    _rewrite_member(
                        archive_bytes, blob_path, lambda body: body + b"bad"
                    ),
                    user_id="a",
                )
            assert corrupt_binary.value.code == "integrity_mismatch"

            def corrupt_mapping(body):
                rows = json.loads(body)
                rows[0]["document_id"] = "missing-endpoint"
                return json.dumps(
                    rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                ).encode()

            with pytest.raises(AccountRestoreValidationError) as invalid_relationship:
                restore.restore_from_zip(
                    _rewrite_member(
                        archive_bytes,
                        "entities/structured_document_mappings.json",
                        corrupt_mapping,
                        update_integrity=True,
                    ),
                    user_id="a",
                )
            assert (
                invalid_relationship.value.code
                == "structured_content_relationship_invalid"
            )
            with target_engine.connect() as conn:
                assert (
                    conn.scalar(text("SELECT count(*) FROM structured_snapshots")) == 0
                )
                assert conn.scalar(text("SELECT count(*) FROM uploaded_documents")) == 0

            # Failure inside publication rolls back every canonical database
            # family; already-written bytes remain unreferenced and safe.
            with target_engine.begin() as conn:
                conn.execute(
                    text(
                        "CREATE FUNCTION g3_reject_snapshot() RETURNS trigger "
                        "LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'g3 injected failure'; END $$"
                    )
                )
                conn.execute(
                    text(
                        "CREATE TRIGGER g3_reject_snapshot BEFORE INSERT ON structured_snapshots "
                        "FOR EACH ROW EXECUTE FUNCTION g3_reject_snapshot()"
                    )
                )
            with pytest.raises(Exception, match="g3 injected failure"):
                restore.restore_from_zip(archive_bytes, user_id="a")
            with target_engine.connect() as conn:
                assert (
                    conn.scalar(text("SELECT count(*) FROM structured_snapshots")) == 0
                )
                assert conn.scalar(text("SELECT count(*) FROM uploaded_documents")) == 0
                assert conn.scalar(text("SELECT count(*) FROM media_assets")) == 0
            with target_engine.begin() as conn:
                conn.execute(
                    text("DROP TRIGGER g3_reject_snapshot ON structured_snapshots")
                )
                conn.execute(text("DROP FUNCTION g3_reject_snapshot()"))

            result = AccountRestoreService(
                target_db, storage=destination_storage
            ).restore_from_zip(archive_bytes, user_id="a")
            assert result["ok"] and result["blob_restore_supported"]
            assert result["metadata_restore_only"] is False

            # Replay converges on canonical identities and leaves bytes intact.
            replay = AccountRestoreService(
                target_db, storage=destination_storage
            ).restore_from_zip(archive_bytes, user_id="a")
            assert replay["ok"]
            with target_engine.connect() as conn:
                assert conn.scalar(
                    text("SELECT count(*) FROM structured_snapshots")
                ) == len(source_snapshot["structured_snapshots"])
                assert (
                    conn.scalar(
                        text(
                            "SELECT count(*) FROM structured_attachment_custody WHERE state='failed'"
                        )
                    )
                    == 2
                )
                assert conn.scalar(
                    text("SELECT count(*) FROM structured_document_mappings")
                ) == len(source_snapshot["structured_document_mappings"])
                assert (
                    conn.scalar(text("SELECT count(*) FROM openai_account_import_jobs"))
                    == 0
                )
                assert conn.scalar(text("SELECT count(*) FROM oauth_connections")) == 0
                assert (
                    conn.scalar(text("SELECT count(*) FROM projects WHERE user_id='b'"))
                    == 0
                )
                assert (
                    conn.scalar(text("SELECT count(*) FROM projects WHERE user_id='a'"))
                    == 2
                )
                assert (
                    conn.scalar(
                        text("SELECT count(*) FROM uploaded_documents WHERE id=:id"),
                        {"id": ordinary_id},
                    )
                    == 1
                )

            # Read back page bodies and verified occurrence bytes with no
            # provider connection or provider transport available.
            target_factory = sessionmaker(target_engine)
            target_db_session = SimpleNamespace(get_session=target_factory)
            target_request = request
            source_doc_ids = [
                row["document_id"]
                for row in source_snapshot["structured_document_mappings"]
            ]
            with target_factory() as session:
                snapshot_id = primary_snapshot_id
                assert session.get(models.StructuredSnapshot, snapshot_id) is not None
                verified_rows = (
                    session.query(models.StructuredAttachmentCustody)
                    .filter(models.StructuredAttachmentCustody.state == "verified")
                    .all()
                )
                assert len(verified_rows) == 2
                assert len({item.asset_id for item in verified_rows}) == 1
                assert len({tuple(item.occurrence_path) for item in verified_rows}) == 2
                verified = verified_rows[0]
                assert (
                    session.query(models.StructuredAttachmentCustody)
                    .filter_by(state="failed")
                    .count()
                    == 2
                )
                occurrence = custody.Occurrence(
                    snapshot_id, verified.document_id, tuple(verified.occurrence_path)
                )
            restored_snapshot = structured_content_store.read_snapshot(
                target_request,
                target_db_session,
                snapshot_id,
                storage=destination_storage,
            )
            source_snapshot_readback = structured_content_store.read_snapshot(
                request, source_db, snapshot_id, storage=source_storage
            )
            assert restored_snapshot == source_snapshot_readback
            assert (
                custody.read_attachment(
                    target_request, target_db_session, destination_storage, occurrence
                )
                == binary.PDF
            )
            assert destination_storage.download_file(ordinary_key) == ordinary_bytes
            assert (
                hashlib.sha256(
                    destination_storage.download_file(ordinary_key)
                ).hexdigest()
                == hashlib.sha256(ordinary_bytes).hexdigest()
            )
            assert source_doc_ids
        finally:
            target_engine.dispose()
    finally:
        with admin.cursor() as cursor:
            cursor.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s",
                (target_name,),
            )
            cursor.execute(f'DROP DATABASE IF EXISTS "{target_name}"')
        admin.close()
