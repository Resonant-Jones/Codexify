"""Read-only retrospective evidence from synthetic imports on disposable PostgreSQL."""

import json
import time
from dataclasses import replace

import pytest
from psycopg import sql
from psycopg.types.json import Jsonb

from guardian.core import retrospective_import_verification as verifier
from guardian.core.dependencies import RequestUserScope
from guardian.core.imported_message_provenance import content_digest
from guardian.core.retrospective_import_verification import ComparisonStatus as Status
from guardian.core.retrospective_import_verification import SourceSelection
from guardian.services.imported_history_evidence import (
    RecordReadAuthority,
    ThreadReadDecision,
)
from guardian.services.openai_account_import import StagedImportFile
from tests.migration.test_accepted_chat_source_custody_postgres import (  # noqa: F401
    disposable_database,
)
from tests.migration.test_imported_message_origin_custody_postgres import (  # noqa: F401 -- imported fixtures
    OTHER,
    OWNER,
    _zip_files,
    ingest,
    proof,
    record,
    seed_import,
    stage_selected_import,
    stored,
)


def authorize(cur, principal, project, thread):
    assert (
        cur.execute("SHOW transaction_read_only").fetchone()["transaction_read_only"]
        == "on"
    )
    assert (
        cur.execute("SHOW transaction_isolation").fetchone()["transaction_isolation"]
        == "repeatable read"
    )
    return RecordReadAuthority(
        principal, project, (ThreadReadDecision(thread, True, True, True),)
    )


def supplied(files, **kw):
    return SourceSelection(
        tuple(StagedImportFile(k, v) for k, v in files.items()), **kw
    )


def readback(db):
    tables = (
        "chat_messages",
        "chat_threads",
        "projects",
        "message_audio_assets",
        "openai_import_sources",
        "openai_account_import_jobs",
    )
    with db._connect() as conn:
        return {
            name: conn.execute(
                sql.SQL("SELECT xmin::text AS version, * FROM {} ORDER BY id").format(
                    sql.Identifier(name)
                )
            ).fetchall()
            for name in tables
        }


@pytest.fixture
def history(proof, tmp_path):  # noqa: F811
    db, _, source, _ = proof
    item = record("historic")
    files = {"conversations.json": json.dumps([item]).encode()}
    service, task = stage_selected_import(db, tmp_path, source, files)
    job = task["job_id"]
    scope = {"job_id": job, "user_id": OWNER}
    service.mark_running(**scope)
    # Reproduce the legacy descriptive writer inside the historical job window.
    ingest(item, source)
    service.record_conversation_batch(
        **scope,
        batch={
            "conversation_ids": ["historic"],
            "conversation_counts": [
                {"conversation_id": "historic", "message_count": 2}
            ],
        },
    )
    service.complete_job(**scope)
    row = stored(db, "historic")[0]
    with db._connect() as conn:
        conn.execute(
            """INSERT INTO message_audio_assets(message_id,provider,voice,text_hash,src_url)
                        VALUES (%s,'fixture','fixture','fixture','/synthetic.wav')""",
            (row["id"],),
        )

    def verify(selection=None, **overrides):
        arguments = {
            "service": service,
            "principal": RequestUserScope(
                OWNER, account_id=OWNER, multi_user_enabled=True
            ),
            "project_id": row["project_id"],
            "message_id": row["id"],
            "resolve_authority": authorize,
            "selection": selection or SourceSelection(None, source, job),
            "deadline": time.monotonic() + 60,
        }
        return verifier.verify_existing_imported_message(
            db, **{**arguments, **overrides}
        )

    return db, item, files, source, job, row, verify, service


def test_job_link_supplied_copy_preservation_and_purpose(history, monkeypatch):
    db, _, files, source, job, row, verify, _ = history
    before = readback(db)
    assert before["message_audio_assets"] and row["imported_origin_custody"] is None

    def forbidden(*args, **kwargs):
        pytest.fail("verification reached an ingestion or interpretation side effect")

    from backend.rag import chatgpt_migration as migration

    for name in (
        "ingest_chatgpt_conversation_records",
        "_ingest_canonical_messages",
        "_write_canonical_messages",
        "extract_personal_fact_candidates_third_person",
        "extract_personal_fact_candidates",
        "persist_personal_fact_candidates",
        "_embed_items_best_effort",
        "_queue_chatgpt_embedding_batch",
        "enqueue_chat_import_embed",
    ):
        monkeypatch.setattr(migration, name, forbidden)
    monkeypatch.setattr(db, "create_imported_openai_message", forbidden)
    for selection, expected in (
        (SourceSelection(None, source, job), Status.ORIGINAL_JOB_MATCH),
        (supplied(files, source_id=source, job_id=job), Status.ORIGINAL_JOB_MATCH),
        (supplied(files), Status.SUPPLIED_MATCH),
        (
            supplied({"export.zip": _zip_files(files)}, source_id=source, job_id=job),
            Status.SUPPLIED_MATCH,
        ),
    ):
        finding = verify(selection)
        assert finding.status is expected, finding
        assert finding.match.content_sha256 == content_digest(row["content"])
        assert finding.match.source_time_basis == "message"
        assert (
            finding.match.observed_at
            > finding.match.acquired_at
            > finding.match.source_at
        )
        assert row["content"] not in repr(finding)
    assert readback(db) == before


def test_source_conflicts_and_skipped_checkpoint(history):
    db, item, files, source, job, _row, verify, _ = history
    assert (
        verify(supplied({"x.json": json.dumps([record("other")]).encode()})).reason
        == "record_missing_or_filtered"
    )
    for other in (item, record("historic", text="conflicting")):
        assert (
            verify(supplied({**files, "shard.dat": json.dumps(other).encode()})).reason
            == "ambiguous_conversation"
        )
    assert (
        verify(
            supplied(
                {"x.json": json.dumps([record("historic", text="changed")]).encode()}
            )
        ).status
        is Status.CONFLICTING
    )
    other_source, other_job = seed_import(db, OTHER)
    for selection, overrides in (
        (supplied(files, source_id=other_source), {}),
        (SourceSelection(None, source, other_job), {}),
        (supplied(files), {"principal": RequestUserScope(OTHER, account_id=OTHER)}),
        (
            supplied(files),
            {"project_id": db.create_project("Different", user_id=OWNER)},
        ),
    ):
        assert verify(selection, **overrides) == verifier.Comparison(
            Status.DENIED, "unavailable"
        )
    with db._connect() as conn:
        conn.execute(
            "UPDATE openai_account_import_jobs SET checkpoint=%s WHERE id=%s",
            (Jsonb({"conversation_ids": ["historic"]}), job),
        )
    assert verify().reason == "job_link_unavailable"
    assert (
        verify(supplied(files, source_id=source, job_id=job)).status
        is Status.SUPPLIED_MATCH
    )


def test_final_snapshot_after_edit_move_revocation_and_deletion(history, monkeypatch):
    db, _, files, _, _, row, verify, _ = history
    inspect = verifier._inspect_archive

    def during(sql_text, params):
        def interleave(*args):
            result = inspect(*args)
            with db._connect() as conn:
                conn.execute(sql_text, params)
            return result

        monkeypatch.setattr(verifier, "_inspect_archive", interleave)

    during("UPDATE chat_messages SET content='edited' WHERE id=%s", (row["id"],))
    assert verify().reason == "canonical_snapshot_changed"
    with db._connect() as conn:
        conn.execute(
            "UPDATE chat_messages SET content=%s WHERE id=%s",
            (row["content"], row["id"]),
        )
    moved = db.create_project("Moved", user_id=OWNER)
    during(
        "UPDATE chat_threads SET project_id=%s WHERE id=%s", (moved, row["thread_id"])
    )
    assert verify().status is Status.DENIED
    monkeypatch.setattr(verifier, "_inspect_archive", inspect)
    assert verify(supplied(files), project_id=moved).status is Status.SUPPLIED_MATCH
    decisions = iter([True, False])

    def policy(cur, principal, project, thread):
        return RecordReadAuthority(
            principal,
            project,
            (ThreadReadDecision(thread, True, next(decisions), True),),
        )

    assert verify(project_id=moved, resolve_authority=policy).status is Status.DENIED
    during("DELETE FROM chat_messages WHERE id=%s", (row["id"],))
    assert verify(project_id=moved).status is Status.DENIED


def test_unscoped_legacy_and_canonical_exclusions(history):
    db, _, _, source, _, _, verify, _service = history
    legacy = stored(db, "legacy-before-migration")[0]
    original_row = supplied(
        {"conversations.json": json.dumps([record("legacy-before-migration")]).encode()}
    )
    assert (
        verify(
            original_row, message_id=legacy["id"], project_id=legacy["project_id"]
        ).status
        is Status.SUPPLIED_MATCH
    )
    assert stored(db, "legacy-before-migration")[0] == legacy
    item = record("unscoped")
    ingest(item, None)
    row = stored(db, "unscoped")[0]
    # A legacy Imports bucket may be unowned. Exercise a legitimate current placement.
    project = db.create_project("Legacy placement", user_id=OWNER)
    with db._connect() as conn:
        conn.execute(
            "UPDATE chat_threads SET project_id=%s WHERE id=%s",
            (project, row["thread_id"]),
        )
    selection = supplied({"conversations.json": json.dumps([item]).encode()})
    args = {"message_id": row["id"], "project_id": project}
    before = readback(db)
    assert verify(selection, **args).status is Status.SUPPLIED_MATCH
    assert verify(replace(selection, source_id=source), **args).status is Status.DENIED
    assert readback(db) == before
    with db._connect() as conn:
        conn.execute(
            "UPDATE chat_threads SET modeling_excluded=true WHERE id=%s",
            (row["thread_id"],),
        )
    assert verify(selection, **args).status is Status.DENIED


def test_retained_file_loss_and_checked_input_substitution(history, monkeypatch):
    db, _, files, _, job, _, verify, service = history
    resolve = verifier._resolve_export_root
    scratch = []

    def substitute(*args, **kwargs):
        root = resolve(*args, **kwargs)
        scratch.append(kwargs["workspace"])
        (root / "conversations.json").write_bytes(b"[]")
        return root

    monkeypatch.setattr(verifier, "_resolve_export_root", substitute)
    for selection in (supplied(files), supplied({"export.zip": _zip_files(files)})):
        assert verify(selection).reason == "source_integrity"
        assert not scratch[-1].exists()
    with db._connect() as conn:
        manifest = conn.execute(
            "SELECT staged_manifest FROM openai_account_import_jobs WHERE id=%s", (job,)
        ).fetchone()["staged_manifest"]
    service.staging_storage.delete_file(manifest[0]["storage_path"])
    assert verify().reason == "archive_unavailable"
    assert verify(supplied(files), deadline=0).status is Status.INCOMPLETE


def test_creation_writer_cannot_consume_verification_reader(history, tmp_path):
    from guardian.core.import_materialization_binding import _VerificationArchive

    db, _, _, source, _, row, _, _ = history
    with db._connect() as conn:
        running = conn.execute(
            "SELECT id FROM openai_account_import_jobs WHERE openai_import_source_id=%s AND status='running'",
            (source,),
        ).fetchone()["id"]
    reader = _VerificationArchive([], tmp_path, lambda: None)
    before = readback(db)
    with db.conversation_transaction():
        args = {
            "thread_id": row["thread_id"],
            "user_id": OWNER,
            "source_id": source,
            "job_id": running,
            "conversation_id": "historic",
        }
        binding = db.require_saved_openai_import(**args)
        with pytest.raises(AttributeError, match="require_scope"):
            db.require_saved_openai_import(**args, materialization=reader)
        with pytest.raises(AttributeError, match="_check_message"):
            db.create_imported_openai_message(
                binding=replace(binding, materialization=reader),
                record={},
                metadata={},
                record_tag=b"",
            )
    reader.close()
    assert readback(db) == before


def test_unavailable_manifest_unsupported_profile_and_native_marker(history):
    db, _, files, _, job, row, verify, service = history
    with db._connect() as conn:
        conn.execute(
            "UPDATE openai_account_import_jobs SET staged_manifest='[]' WHERE id=%s",
            (job,),
        )
    assert verify().reason == "manifest_unavailable"
    assert (
        verify(
            supplied(
                files,
                source_id=service.get_worker_job(job_id=job, user_id=OWNER)[
                    "openai_import_source_id"
                ],
                job_id=job,
            )
        ).status
        is Status.SUPPLIED_MATCH
    )
    with db._connect() as conn:
        conn.execute(
            "UPDATE chat_messages SET extra_meta=extra_meta || %s WHERE id=%s",
            (Jsonb({"canonical_filter_profile": "unsupported"}), row["id"]),
        )
    assert verify(supplied(files)).reason == "unsupported_normalization"
    with db._connect() as conn:
        conn.execute(
            "UPDATE chat_messages SET extra_meta=extra_meta || %s WHERE id=%s",
            (Jsonb({"message_origin": {}}), row["id"]),
        )
    assert verify(supplied(files)).reason == "native_or_reserved_evidence"


def test_partial_manifest_corrupt_retained_bytes_and_bounds(history):
    db, _, files, source, job, row, verify, service = history
    name, body = next(iter(files.items()))
    stage = service.get_worker_job(job_id=job, user_id=OWNER)
    service.staging_storage.upload_file(
        b"x" * (len(body) + 1), stage["staging_locator"] + "/" + name
    )
    assert verify().reason == "source_integrity"
    extra = {"path": "second.json", "size": 2, "sha256": content_digest("[]")}
    extra["storage_path"] = service.staging_storage.get_file_url(
        stage["staging_locator"] + "/second.json"
    )
    with db._connect() as conn:
        conn.execute(
            "UPDATE openai_account_import_jobs SET staged_manifest=staged_manifest || %s, total_file_count=total_file_count+1, total_byte_count=total_byte_count+2 WHERE id=%s",
            (Jsonb([extra]), job),
        )
    assert (
        verify(supplied(files, source_id=source, job_id=job)).reason
        == "partial_original_manifest"
    )
    service.limits = replace(service.limits, max_file_bytes=1)
    assert verify(supplied(files)).status is Status.INCOMPLETE
    assert stored(db, "historic")[0] == row


def test_synthetic_identifier_cannot_be_rehabilitated_by_explicit_archive_id(history):
    db, item, _, _, _, row, verify, _ = history
    fake = "openai-message-" + "b" * 24
    item["mapping"][fake] = item["mapping"].pop("m1")
    item["mapping"][fake]["id"] = fake
    item["mapping"][fake]["message"]["id"] = fake
    item["mapping"]["m2"]["parent"] = fake
    with db._connect() as conn:
        conn.execute(
            "UPDATE chat_messages SET extra_meta=extra_meta || %s WHERE id=%s",
            (Jsonb({"source_message_id": fake}), row["id"]),
        )
    assert (
        verify(supplied({"conversations.json": json.dumps(item).encode()})).reason
        == "missing_original_identity"
    )


@pytest.mark.parametrize("prefix", [b"", b"\xef\xbb\xbf"])
def test_opaque_json_shard_cannot_hide_behind_weak_media_magic(history, prefix):
    _, item, files, _, _, _, verify, _ = history
    # Bytes 4..7 look like MP4 magic. The complete member is a JSON object.
    other = b'{"xxftyp":0,' + json.dumps(item).encode()[1:]
    assert other[4:8] == b"ftyp"
    assert (
        verify(supplied({**files, "opaque.dat": prefix + other})).reason
        == "ambiguous_conversation"
    )


def test_source_read_denied_before_opening_an_owner_stream(history):
    _, _, _, _, _, _, verify, _ = history

    class Unopened:
        def read(self, _size):
            pytest.fail("verification opened the supplied source before authorization")

    def denied(cur, principal, project, thread):
        return RecordReadAuthority(
            principal, project, (ThreadReadDecision(thread, True, False, True),)
        )

    selection = SourceSelection(
        (StagedImportFile("conversations.json", stream=Unopened()),)
    )
    assert verify(selection, resolve_authority=denied) == verifier.Comparison(
        Status.DENIED, "unavailable"
    )


def test_concurrent_accepted_jobs_preclude_original_linkage(history):
    db, _, files, source, job, _, verify, _ = history
    with db._connect() as conn:
        conn.execute(
            """UPDATE openai_account_import_jobs j SET
                           status=h.status, started_at=h.started_at, completed_at=h.completed_at,
                           checkpoint=h.checkpoint
                        FROM openai_account_import_jobs h
                        WHERE h.id=%s AND j.id<>h.id AND j.openai_import_source_id=h.openai_import_source_id""",
            (job,),
        )
    assert verify().reason == "job_link_unavailable"
    assert (
        verify(supplied(files, source_id=source, job_id=job)).status
        is Status.SUPPLIED_MATCH
    )


@pytest.mark.parametrize("alias", ["thread_id", "chat_id"])
def test_diagnostic_conversation_cannot_hide_a_second_target(history, alias):
    _, duplicate, files, _, _, _, verify, _ = history
    del duplicate["id"]
    duplicate[alias] = duplicate.pop("conversation_id")
    assert (
        verify(supplied({**files, "other.dat": json.dumps(duplicate).encode()})).status
        is Status.UNVERIFIED
    )


def test_classification_prefix_and_uniqueness_preserve_history(history):
    db, _, files, _, _, row, verify, _ = history
    before = readback(db)
    assert row["imported_origin_custody"] is None and before["message_audio_assets"]
    payload = files["conversations.json"]
    limit = 1 << 20
    padded = b" " * (limit + 1) + payload
    assert len(padded) < 16 << 20

    # The bracket in the last byte of the sample is decisive, even with unread input.
    for body in (payload, b" " * (limit - 1) + payload, payload + b" " * limit):
        result = verify(supplied({"conversations.json": body}))
        assert result.status is Status.SUPPLIED_MATCH and result.match is not None
        assert readback(db) == before

    for selection in (
        {"conversations.json": b" " * limit + payload},
        {"conversations.json": padded},
        {**files, "z-shard.dat": padded},
        {"a-shard.dat": padded, **files},
        {"archive.zip": _zip_files({**files, "z-shard.dat": padded})},
    ):
        result = verify(supplied(selection))
        assert result.status is Status.INCOMPLETE
        assert result.reason == "classification_prefix_exhausted"
        assert result.match is None
        assert readback(db) == before


def test_classified_siblings_and_unsupported_records(history):
    _, _, files, _, _, _, verify, _ = history
    # Unrelated media and complete non-conversation JSON exceed the sample size.
    large = b" " * (1 << 20)
    result = verify(
        supplied(
            {
                **files,
                "image.png": b"\x89PNG\r\n\x1a\n" + large,
                "info.json": b'{"description":"metadata"}' + large,
            }
        )
    )
    assert result.status is Status.SUPPLIED_MATCH
    unsupported = verify(supplied({"records.json": b'{"mapping":{}}'}))
    assert unsupported.status is Status.UNVERIFIED
    assert unsupported.reason == "unsupported_source_record"
    assert unsupported.match is None


def test_verification_file_and_byte_ceilings(history):
    _, _, _, _, _, _, verify, _ = history
    block = bytes(16 << 20)
    for files, reason in (
        ({f"f{i}": b"" for i in range(4097)}, "input_count"),
        ({"file": block + b"x"}, "input_limit"),
        ({**{f"f{i}": block for i in range(4)}, "tail": b"x"}, "input_limit"),
    ):
        result = verify(supplied(files))
        assert result.status is Status.INCOMPLETE and result.reason == reason
        assert result.match is None
