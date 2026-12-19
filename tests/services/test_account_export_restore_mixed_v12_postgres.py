"""Mixed v12 account portability on independent, Alembic-migrated databases."""

import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from guardian.core import dependencies
from guardian.core.pgdb import PgDB
from guardian.core.storage import StorageManager
from guardian.protocol_tokens import MemoryPersonaLinkKind
from guardian.services import account_export as export
from guardian.services import account_restore as restore
from guardian.services import structured_attachment_store as custody
from guardian.services import structured_content_store as documents
from guardian.services.memory_purge import MemoryPurgeService
from guardian.services.memory_vault_creation import MemoryVaultCreationService
from guardian.services.memory_vault_mutation import MemoryVaultMutationService
from guardian.services.memory_vault_read import MemoryVaultReadService, VaultIdentity
from tests.db.test_chat_completion_attempt_migration import (
    disposable_database,  # noqa: F401
)
from tests.migration import test_imported_message_origin_custody_postgres as imported
from tests.services import test_account_export_restore_structured_content_postgres as g3
from tests.services import test_account_restore_memory_purge_tombstones as purge_fixture
from tests.services.test_account_export_restore_structured_content_postgres import (
    authority_env,  # noqa: F401
    temporary_postgres,  # noqa: F401
)

pytestmark = pytest.mark.integration
V11 = export.IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION
V12 = export.STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION
OWNER = SimpleNamespace(id="a", username="a")
ATOM = {
    "source_system": "openai",
    "source_entity_kind": "importer",
    "source_atom_identity": "private-atom",
}
MEMORY = restore.RESTORE_PLAN_FAMILIES_BY_SCHEMA[V11]


def _purge(session, key, *, account="a"):
    service = MemoryPurgeService(session, authenticated_account_id=account)
    preview = service.preview_purge(memory_id=key)
    return service.purge(
        memory_id=key,
        expected_updated_at=preview.updated_at,
        confirmation_token=preview.confirmation_token,
    )


def _seed_imported_atom(
    db, *, key=purge_fixture.MEMORY_A, account="a", atom=ATOM["source_atom_identity"]
):
    # Materialize an imported atom through the existing canonical UMS reader/writer.
    # Only the purge service may mint its suppression evidence.
    rows = purge_fixture._valid_payload_rows()
    rows["memory_purge_tombstones"] = []
    rows["memory_records"] = [
        dict(
            rows["memory_records"][0],
            user_id=account,
            memory_id=key,
            text_content="removed sentence",
        )
    ]
    if account != "a":
        rows["persona_subjects"] = []
    else:
        rows["persona_subjects"][0]["user_id"] = account
    rows["memory_provenance"] = [
        dict(
            rows["memory_provenance"][0],
            user_id=account,
            memory_id=key,
            is_imported=True,
            source_system=ATOM["source_system"],
            source_record_id=atom,
            source_subject_kind=ATOM["source_entity_kind"],
        )
    ]
    plan = restore.UnifiedMemoryRestorePreflight(
        source_account_id=account,
        target_account_id=account,
        schema_version=export.PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION,
    ).plan(rows)
    with db._connect() as conn:
        restore.CanonicalMemoryRestoreExecutor(plan).execute(conn)


def _seed_memory(db):
    _seed_imported_atom(db)
    prior_to_erasure = _archive(db)
    with Session(db._sa_engine) as session:
        assert _purge(session, purge_fixture.MEMORY_A).source_atom_fingerprint
        writer = MemoryVaultCreationService(session, authenticated_account_id="a")
        item = writer.create_memory(content="Initial wording").item
        key = item.identity.canonical_memory_id
        mutation = MemoryVaultMutationService(session, authenticated_account_id="a")
        for fn, params in (
            (mutation.set_project_scope, {"project_id": 1}),
            (
                mutation.set_persona_attribution,
                {
                    "persona_subject_id": purge_fixture.SUBJECT_A,
                    "link_kind": MemoryPersonaLinkKind.CAPTURED_UNDER,
                    "present": True,
                },
            ),
            (mutation.correct_content, {"content": "Corrected wording"}),
            (mutation.transition_review, {"action": "dispute"}),
            (mutation.transition_review, {"action": "approve"}),
            (mutation.transition_lifecycle, {"action": "retire"}),
            (mutation.transition_lifecycle, {"action": "restore"}),
        ):
            change = fn(memory_id=key, expected_updated_at=item.updated_at, **params)
            assert change.changed
            item = change.item
        return key, prior_to_erasure


def _archive(db, version=None):
    path = Path(export.build_account_export_zip(db, OWNER, schema_version=version))
    try:
        return path.read_bytes()
    finally:
        path.unlink()


def _payload(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["schema_version"] == V12
        assert manifest["compatibility"]["reader"] == "account_export.v12"
        order = (
            export.PAYLOAD_ORDER_BY_SCHEMA[V11]
            + export.STRUCTURED_CONTENT_PAYLOAD_ORDER
        )
        assert export.PAYLOAD_ORDER_BY_SCHEMA[V12] == order
        assert restore.RESTORE_PLAN_FAMILIES_BY_SCHEMA[V12] == MEMORY
        families = {family: json.loads(archive.read(path)) for family, path, _ in order}
        assert manifest["included_families"] == list(families)
        assert manifest["entity_counts"] == {k: len(v) for k, v in families.items()}
        assert len(families["projects"]) >= 2
        assert len(families["memory_records"]) == 1
        assert len(families["memory_revisions"]) == 1
        assert len(families["memory_purge_tombstones"]) == 1
        for family in ("memory_review_revisions", "memory_lifecycle_revisions"):
            assert [row["revision_number"] for row in families[family]] == [1, 2]
        assert len(families["memory_persona_links"]) == 1
        assert families["persona_subject_bindings"] == []
        for value in (
            "removed sentence",
            ATOM["source_atom_identity"],
            purge_fixture.MEMORY_A,
        ):
            assert value not in json.dumps(families)
        return manifest, families


def _readback(db):
    with db._connect() as conn:
        state = {}
        for family in (
            *MEMORY,
            *restore.STRUCTURED_CONTENT_RESTORE_ORDER,
            "uploaded_documents",
            "media_assets",
            "openai_import_sources",
            "openai_import_project_groups",
        ):
            owner = (
                "subject_user_id" if family == "persona_subject_bindings" else "user_id"
            )
            state[family] = conn.execute(
                f"SELECT to_jsonb(t) FROM {family} t WHERE {owner}='a' ORDER BY to_jsonb(t)"
            ).fetchall()
        state["projects"] = conn.execute(
            "SELECT id, user_id, name, archived_at FROM projects WHERE user_id='a' ORDER BY id"
        ).fetchall()
        state["project_document_links"] = conn.execute(
            "SELECT l.* FROM project_document_links l JOIN projects p ON l.project_id=p.id "
            "WHERE p.user_id='a' ORDER BY l.id"
        ).fetchall()
        return state


def _check_erasure(db):
    with Session(db._sa_engine) as session:
        service = MemoryPurgeService(session, authenticated_account_id="a")
        assert service.source_atom_suppression_status(**ATOM).suppressed
        assert not service.source_atom_suppression_status(
            **dict(ATOM, source_atom_identity="another")
        ).suppressed
        vault = MemoryVaultReadService(session, authenticated_account_id="a")
        assert (
            vault.get_item(identity=VaultIdentity("canonical", purge_fixture.MEMORY_A))
            is None
        )


def _replace_first(archive, family, **updates):
    def mutate(raw):
        rows = json.loads(raw)
        rows[0].update(updates)
        return json.dumps(rows).encode()

    return g3._rewrite_member(
        archive, f"entities/{family}.json", mutate, update_integrity=True
    )


def _check_failures(service, target, data, protected):
    empty = _readback(target)
    for family in ("memory_purge_tombstones", "persona_subject_bindings"):
        with pytest.raises(restore.AccountRestoreValidationError):
            service.restore_from_zip(
                g3._drop_member(data, f"entities/{family}.json"), user_id="a"
            )
    for invalid in (
        _replace_first(
            data, "memory_review_revisions", memory_id=purge_fixture.MEMORY_B
        ),
        _replace_first(data, "memory_purge_tombstones", suppress_reimport=False),
        _replace_first(data, "memory_records", project_id=2),
        _replace_first(data, "memory_records", user_id="b"),
        _replace_first(data, "structured_document_mappings", project_id=2),
    ):
        with pytest.raises(restore.AccountRestoreValidationError):
            service.restore_from_zip(invalid, user_id="a")
    with pytest.raises(restore.AccountRestoreValidationError) as refused:
        service.restore_from_zip(protected, user_id="a")
    assert refused.value.code == "native_origin_claim_untrusted"
    assert _readback(target) == empty
    with target._connect() as conn:
        for table in ("projects", "chat_threads", "chat_messages"):
            assert not conn.execute(
                f"SELECT 1 FROM {table} WHERE user_id='a'"
            ).fetchall()


@pytest.mark.parametrize(
    "with_origin", [False, True], ids=["structured-only-trigger", "imported-lineage"]
)
def test_mixed_v12(
    authority_env, disposable_database, monkeypatch, tmp_path, with_origin  # noqa: F811
):
    _, engine, _, request, _ = authority_env
    original, _, ordinary_key, ordinary_bytes = g3._populate_source(
        authority_env, monkeypatch, tmp_path
    )
    source = PgDB(engine.url.render_as_string(hide_password=False))
    config, url = disposable_database
    command.upgrade(config, "head")
    target = PgDB(url.render_as_string(hide_password=False))
    try:
        with target._connect() as conn:
            conn.execute(
                "INSERT INTO users(id,username,password_hash,role) VALUES ('a','a','x','guest')"
            )
        key, stale = _seed_memory(source)
        _check_erasure(source)
        if with_origin:
            logical, _ = imported.seed_import(source, "a")
            monkeypatch.setattr(dependencies, "chatlog_db", source)
            imported.import_staged_record(
                source, tmp_path, imported.record(), logical, account="a"
            )
            originals = imported.stored(source)
            assert len(originals) == 2 and all(
                row["imported_origin_custody"] for row in originals
            )
        before = _readback(source)
        auto = _archive(source)
        explicit = _archive(source, V12)
        manifest, rows = _payload(auto)
        assert manifest["compatibility"]["restore_supported"]
        assert _payload(explicit)[1] == rows
        assert bool(rows["openai_import_sources"]) == with_origin
        assert bool(rows["chat_messages"]) == with_origin
        with pytest.raises(RuntimeError, match="requires_account_export_v12"):
            _archive(source, V11)

        if with_origin:
            thread = source.create_chat_thread("a", "Protected", project_id=1)
            source.create_native_user_message(
                thread["id"], "user", "Protected native claim", user_id="a"
            )
            protected = _archive(source)
            with zipfile.ZipFile(io.BytesIO(protected)) as archive:
                native = json.loads(archive.read("manifest.json"))
                assert native["schema_version"] == V12
                assert not native["compatibility"]["restore_supported"]

        storage = StorageManager("local", base_path=tmp_path / "destination")
        monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "destination"))
        service = restore.AccountRestoreService(target, storage=storage)
        if with_origin:
            rejected = StorageManager("local", base_path=tmp_path / "rejected")
            _check_failures(
                restore.AccountRestoreService(target, storage=rejected),
                target,
                auto,
                protected,
            )
        assert not any(path.is_file() for path in (tmp_path / "destination").rglob("*"))
        archives = (explicit, auto, explicit) if with_origin else (auto, explicit, auto)
        for i, data in enumerate(archives):
            result = service.restore_from_zip(data, user_id="a")
            assert result["ok"] and result["blob_restore_supported"]
            assert (
                any("Trusted local imported verification" in n for n in result["notes"])
                == with_origin
            )
            reports = {r["family"]: r for r in result["families"]}
            assert set(reports) == set(rows)
            for name in MEMORY:
                assert reports[name]["payload_rows"] == len(rows[name])
                assert reports[name]["skipped" if i else "imported"] == len(rows[name])
            after = _readback(target)
            for name in before:
                assert after[name] == before[name]
            _check_erasure(target)
        if with_origin:
            restored = imported.stored(target)
            for a, b in zip(originals, restored, strict=True):
                assert a["extra_meta"] == b["extra_meta"]
                assert b["imported_origin_custody"] is None
        target_db = SimpleNamespace(get_session=target._SessionLocal)
        source_db = SimpleNamespace(get_session=source._SessionLocal)
        for snap in rows["structured_snapshots"]:
            assert documents.read_snapshot(
                request, target_db, snap["id"], storage=storage
            ) == documents.read_snapshot(
                request, source_db, snap["id"], storage=original
            )
        assets = rows["structured_attachment_custody"]
        verified = [r for r in assets if r["state"] == "verified"]
        assert len(verified) == 2 and len({r["asset_id"] for r in verified}) == 1
        assert sum(r["state"] == "failed" for r in assets) == 2
        mapping = {
            r["document_id"]: r["snapshot_id"]
            for r in rows["structured_document_mappings"]
        }
        for row in verified:
            doc = row["document_id"]
            occurrence = custody.Occurrence(
                mapping[doc], doc, tuple(row["occurrence_path"])
            )
            assert (
                custody.read_attachment(request, target_db, storage, occurrence)
                == g3.binary.PDF
            )
        assert storage.download_file(ordinary_key) == ordinary_bytes
        with target._connect() as conn:
            for table in (
                "oauth_connections",
                "openai_account_import_jobs",
                "chat_completion_attempts",
            ):
                assert not conn.execute(f"SELECT 1 FROM {table}").fetchall()
        assert rows["memory_records"][0]["memory_id"] == key

        # An older archive cannot bypass a restored source-atom tombstone
        # even if the live memory has been assigned a different local ID.
        for family in ("memory_records", "memory_provenance"):
            stale = _replace_first(stale, family, memory_id=purge_fixture.MEMORY_B)
        with pytest.raises(restore.AccountRestoreConflictError) as suppressed:
            service.restore_from_zip(stale, user_id="a")
        assert suppressed.value.code == "memory_purge_tombstone_conflict"
        assert _readback(target) == before
        with Session(target._sa_engine) as session:
            vault = MemoryVaultReadService(session, authenticated_account_id="a")
            prior_item = vault.get_item(identity=VaultIdentity("canonical", key))
            assert prior_item.content == "Corrected wording"
            _purge(session, key)
        erased = _readback(target)
        assert not erased["memory_records"] and not erased["memory_revisions"]
        assert len(erased["memory_purge_tombstones"]) == 2
        with pytest.raises(restore.AccountRestoreConflictError) as suppressed:
            service.restore_from_zip(auto, user_id="a")
        assert suppressed.value.code == "memory_purge_tombstone_conflict"
        assert _readback(target) == erased
        _check_erasure(target)
        # An old Vault projection cannot resolve after the underlying purge.
        with Session(target._sa_engine) as session:
            vault = MemoryVaultReadService(session, authenticated_account_id="a")
            assert vault.get_item(identity=prior_item.identity) is None
            assert all(
                item.identity != prior_item.identity for item in vault.list_items()
            )
    finally:
        source._sa_engine.dispose()
        target._sa_engine.dispose()


def _history_db(database, monkeypatch):
    config, url = database
    url = (
        make_url(url)
        .set(drivername="postgresql+psycopg")
        .render_as_string(hide_password=False)
    )
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(config, "head")
    db = PgDB(url)
    with db._connect() as conn:
        conn.execute(
            "INSERT INTO users(id,username,password_hash,role) VALUES "
            "('a','a','x','guest'), ('b','b','x','guest')"
        )
    return db


@pytest.fixture
def history_source(temporary_postgres, monkeypatch):  # noqa: F811
    db = _history_db(temporary_postgres, monkeypatch)
    try:
        with db._connect() as conn:
            conn.execute(
                "INSERT INTO projects(name,user_id) VALUES ('Archive only','a')"
            )
        _seed_imported_atom(db)
        yield db
    finally:
        db._sa_engine.dispose()


@pytest.fixture
def history_target(disposable_database, monkeypatch):  # noqa: F811
    db = _history_db(disposable_database, monkeypatch)
    try:
        yield db
    finally:
        db._sa_engine.dispose()


def _assert_refused(db, archive):
    before = _readback(db)
    assert len(before["memory_purge_tombstones"]) == 1
    assert not before["memory_records"]
    service = restore.AccountRestoreService(db)
    for _ in range(2):
        with pytest.raises(restore.AccountRestoreConflictError) as refused:
            service.restore_from_zip(archive, user_id="a")
        assert refused.value.code == "memory_purge_tombstone_conflict"
        assert _readback(db) == before
        _check_erasure(db)
        with Session(db._sa_engine) as session:
            vault = MemoryVaultReadService(session, authenticated_account_id="a")
            assert (
                vault.get_item(
                    identity=VaultIdentity("canonical", purge_fixture.MEMORY_B)
                )
                is None
            )
            assert not vault.list_items()


def test_historical_archives_cannot_undo_local_purge(history_source):
    # Use each real writer. v8 has a separate Persona ordering failure before
    # the canonical memory pass. Its plan is covered in the tombstone suite.
    archives = {
        version: _archive(history_source, version)
        for version in restore.RESTORE_PLAN_FAMILIES_BY_SCHEMA
        if version != export.PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION
    }
    with Session(history_source._sa_engine) as session:
        assert _purge(session, purge_fixture.MEMORY_A).source_atom_fingerprint
    for archive in archives.values():
        _assert_refused(history_source, archive)
    # The record fingerprint is independently sufficient.
    _assert_refused(
        history_source,
        _replace_first(archives[V11], "memory_provenance", source_record_id="another"),
    )


def test_replay_after_destination_purged_different_local_id(
    history_source, history_target
):
    _seed_imported_atom(history_target, key=purge_fixture.MEMORY_B)
    with Session(history_target._sa_engine) as session:
        assert _purge(session, purge_fixture.MEMORY_B).source_atom_fingerprint
    # The unrelated Project is written before the memory pass. Rejecting a
    # suppressed atom must also roll that write back.
    assert not _readback(history_target)["projects"]
    historical = _archive(history_source, V11)
    _assert_refused(history_target, historical)
    _assert_refused(history_target, _archive(history_source, V12))
    _assert_refused(
        history_target,
        _replace_first(historical, "memory_provenance", source_record_id=None),
    )
    before = _readback(history_target)
    with pytest.raises(restore.AccountRestoreValidationError) as invalid:
        restore.AccountRestoreService(history_target).restore_from_zip(
            _replace_first(historical, "memory_provenance", is_imported=None),
            user_id="a",
        )
    assert invalid.value.code == "payload_invalid_required_field"
    assert _readback(history_target) == before


@pytest.mark.parametrize(
    "version",
    [
        export.REVIEW_REVISION_MANIFEST_SCHEMA_VERSION,
        export.LIFECYCLE_REVISION_MANIFEST_SCHEMA_VERSION,
        V11,
        V12,
    ],
)
def test_unrelated_and_foreign_purges_allow_restore(
    history_source, history_target, version
):
    # Before v9, the exporter only carries reachable Projects. Include an
    # owned thread so the same Project must round-trip in every version.
    history_source.create_chat_thread("a", "Archive thread", project_id=1)
    # Matching atom AND local id on b, unrelated atom AND id on a.
    _seed_imported_atom(history_target, account="b")
    with Session(history_target._sa_engine) as session:
        assert _purge(
            session, purge_fixture.MEMORY_A, account="b"
        ).source_atom_fingerprint
    _seed_imported_atom(history_target, key=purge_fixture.MEMORY_B, atom="another")
    with Session(history_target._sa_engine) as session:
        assert _purge(session, purge_fixture.MEMORY_B).source_atom_fingerprint
    before = _readback(history_target)["memory_purge_tombstones"]
    result = restore.AccountRestoreService(history_target).restore_from_zip(
        _archive(history_source, version), user_id="a"
    )
    assert result["ok"]
    reports = {row["family"]: row for row in result["families"]}
    for family in ("projects", "chat_threads", "memory_records", "memory_provenance"):
        assert reports[family]["imported"] == 1
    source = _readback(history_source)
    target = _readback(history_target)
    assert before and target["memory_purge_tombstones"] == before
    for family in (
        "memory_records",
        "memory_provenance",
        "projects",
        "persona_subjects",
    ):
        assert source[family] and target[family] == source[family]
    with Session(history_target._sa_engine) as session:
        for account, suppressed in (("a", False), ("b", True)):
            service = MemoryPurgeService(session, authenticated_account_id=account)
            assert (
                service.source_atom_suppression_status(**ATOM).suppressed is suppressed
            )
            vault = MemoryVaultReadService(session, authenticated_account_id=account)
            item = vault.get_item(
                identity=VaultIdentity("canonical", purge_fixture.MEMORY_A)
            )
            assert (item is None) is suppressed
