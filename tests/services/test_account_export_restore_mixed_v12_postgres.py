"""Mixed v12 account portability on independent, Alembic-migrated databases."""

import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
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


def _purge(session, key):
    service = MemoryPurgeService(session, authenticated_account_id="a")
    preview = service.preview_purge(memory_id=key)
    return service.purge(
        memory_id=key,
        expected_updated_at=preview.updated_at,
        confirmation_token=preview.confirmation_token,
    )


def _seed_memory(db):
    # Materialize an imported atom through the existing canonical UMS reader/writer.
    # Only the purge service may mint its suppression evidence.
    rows = purge_fixture._valid_payload_rows()
    rows["memory_purge_tombstones"] = []
    rows["memory_records"] = [
        dict(rows["memory_records"][0], user_id="a", text_content="removed sentence")
    ]
    rows["persona_subjects"][0]["user_id"] = "a"
    rows["memory_provenance"] = [
        dict(
            rows["memory_provenance"][0],
            user_id="a",
            is_imported=True,
            source_system=ATOM["source_system"],
            source_record_id=ATOM["source_atom_identity"],
            source_subject_kind=ATOM["source_entity_kind"],
        )
    ]
    plan = restore.UnifiedMemoryRestorePreflight(
        source_account_id="a",
        target_account_id="a",
        schema_version=export.PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION,
    ).plan(rows)
    with db._connect() as conn:
        restore.CanonicalMemoryRestoreExecutor(plan).execute(conn)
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
