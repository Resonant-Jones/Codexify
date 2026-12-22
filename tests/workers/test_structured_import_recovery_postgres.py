"""Fresh-process recovery proof for admitted structured imports."""

# These shared pytest fixtures intentionally overlap function parameter names.
# ruff: noqa: F811

from __future__ import annotations

import hashlib
import json
import os
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from email.message import Message
from io import BytesIO
from multiprocessing import get_context
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from guardian.connections.notion import credentials
from guardian.core.storage import (
    create_import_staging_storage_from_env,
    create_storage_from_env,
)
from guardian.db import models
from guardian.services import structured_attachment_store as custody
from guardian.services import structured_content_ingestion as ingestion
from guardian.services import structured_content_store
from tests.command_bus.test_structured_import_dispatch import (
    ROOT,
    STAMP,
    _published_counts,
    _storage_paths,
    admit,
    authority_env,  # noqa: F401 - imported pytest fixture
)
from tests.connections import test_notion_attachment_acquisition as binary
from tests.connections.test_notion_structured_acquisition import (
    ROW,
    script_http,
    scripts,
)
from tests.migration.test_persona_profile_manifest_binding_migration import (
    temporary_postgres,  # noqa: F401 - register shared disposable-PG fixture
)

SUBSTITUTED_PDF = b"%PDF-1.7\n2 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"

CRASH_CODES = {
    "after_admission": 81,
    "during_api_read": 82,
    "after_normalization": 83,
    "during_attachment": 84,
    "after_attachment_verified": 85,
    "before_publication_commit": 86,
    "after_publication_commit": 87,
    "after_worker_result": 88,
}


def _crash(code: int) -> None:
    os._exit(code)


def _child_worker(
    dsn: str,
    job_id: str,
    mode: str,
    report_path: str,
    *,
    deliver_duplicate: bool = False,
    duplicate_attachments: bool = False,
    reverse_attachments: bool = False,
    source_assertions: bool = False,
    binary_variant: str = "original",
) -> None:
    """Start a new OS process, recover its queue, and run the real worker entry."""
    try:
        from fastapi import FastAPI

        from guardian import guardian_api
        from guardian.connections.notion import attachments
        from guardian.connections.notion import service as notion_service
        from guardian.connections.notion.router import operations_router
        from guardian.db import models as db_models
        from guardian.queue.account_import_queue import TASK_TYPE
        from guardian.services import structured_content_ingestion as worker_ingestion
        from guardian.services.openai_account_import import OpenAIAccountImportService
        from guardian.workers import account_import_worker
        from tests.connections import test_notion_attachment_acquisition as binary
        from tests.connections.test_notion_structured_acquisition import scripts

        engine = create_engine(dsn, pool_pre_ping=True)
        db = SimpleNamespace(get_session=sessionmaker(engine))
        app = FastAPI()
        app.include_router(operations_router)
        guardian_api.app = app

        queue = []
        service = OpenAIAccountImportService(
            db=db,
            enqueue_task=lambda queued_job, *, user_id: queue.append(
                {
                    "type": TASK_TYPE,
                    "job_id": str(queued_job),
                    "user_id": str(user_id),
                }
            ),
            emit_event=lambda *args, **kwargs: None,
        )

        reply_map = scripts()
        if mode == "changed_source":
            reply_map["GET", f"/blocks/{ROW}/children", None]["results"][0][
                "paragraph"
            ]["rich_text"][0]["plain_text"] = "changed after admission"
        file_ids = [UUID(int=900)]
        if duplicate_attachments:
            file_ids.append(UUID(int=901))
        if reverse_attachments:
            file_ids.reverse()
        for index, file_uuid in enumerate(file_ids):
            descriptor_fields = {"name": f"manual-{index}.pdf"}
            if source_assertions:
                descriptor_fields.update(
                    sha256=hashlib.sha256(binary.PDF).hexdigest(),
                    size=len(binary.PDF),
                    mime_type="application/pdf",
                )
            reply_map["GET", f"/blocks/{ROOT}/children", None]["results"].append(
                {
                    "object": "block",
                    "id": str(file_uuid),
                    "type": "file",
                    "file": binary.descriptor(**descriptor_fields),
                    "has_children": False,
                    "last_edited_time": STAMP,
                }
            )
        counts = {"api": 0, "binary": 0}
        api_crashed = False

        def send(method, url, **kwargs):
            counts["api"] += 1
            params = kwargs["json" if method == "POST" else "params"]
            key = (
                method,
                url.removeprefix(notion_service.NOTION_API_BASE),
                params.get("start_cursor"),
            )
            payload = reply_map[key]

            class Response:
                status_code = 200

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return None

                def iter_content(self, size):
                    nonlocal api_crashed
                    yield json.dumps(payload).encode()
                    if mode == "during_api_read" and not api_crashed:
                        api_crashed = True
                        _crash(CRASH_CODES[mode])

            return Response()

        notion_service.requests.request = send
        attachments_origins = binary.ORIGINS
        attachments.QUALIFIED_ORIGINS = attachments_origins

        class BinaryResponse(BytesIO):
            def __init__(self, status, data, headers):
                super().__init__(data)
                self.status = status
                self.headers = Message()
                for key, value in headers:
                    self.headers[key] = value

            def read(self, size=-1):
                data = super().read(size)
                if mode == "during_attachment" and data:
                    _crash(CRASH_CODES[mode])
                return data

        @contextmanager
        def open_binary(host, target, budget):
            counts["binary"] += 1
            if mode == "partial_attachment":
                response = BinaryResponse(429, b"", [])
            else:
                data = (
                    SUBSTITUTED_PDF if binary_variant == "substituted" else binary.PDF
                )
                response = BinaryResponse(
                    200,
                    data,
                    [
                        ("Content-Length", str(len(data))),
                        ("Content-Type", "application/pdf"),
                    ],
                )
            yield response

        attachments._open = open_binary

        if mode == "after_normalization":
            worker_ingestion._stage_admitted_capture = lambda **kwargs: _crash(
                CRASH_CODES[mode]
            )
        elif mode == "after_attachment_verified":
            record = worker_ingestion._record_staged_attachment

            def record_then_crash(*args, **kwargs):
                result = record(*args, **kwargs)
                if any(
                    item.get("state") == "verified"
                    for item in kwargs["outcomes"].values()
                ):
                    _crash(CRASH_CODES[mode])
                return result

            worker_ingestion._record_staged_attachment = record_then_crash
        elif mode in {"before_publication_commit", "after_publication_commit"}:
            commit = Session.commit

            def commit_at_boundary(current):
                terminal = any(
                    isinstance(item, db_models.OpenAIAccountImportJob)
                    and item.source_system == "notion"
                    and item.status in {"completed", "completed_with_warnings"}
                    for item in current.identity_map.values()
                )
                if not terminal:
                    return commit(current)
                if mode == "before_publication_commit":
                    _crash(CRASH_CODES[mode])
                result = commit(current)
                _crash(CRASH_CODES[mode])
                return result

            Session.commit = commit_at_boundary
        elif mode == "after_worker_result":
            dispatch = account_import_worker.dispatch_structured_import_acquisition

            def dispatch_then_crash(*args, **kwargs):
                result = dispatch(*args, **kwargs)
                _crash(CRASH_CODES[mode])
                return result

            account_import_worker.dispatch_structured_import_acquisition = (
                dispatch_then_crash
            )

        recovered = account_import_worker.requeue_incomplete_jobs(service)
        if mode == "after_admission":
            _crash(CRASH_CODES[mode])

        payload = queue.pop(0) if queue else None
        if payload is None and deliver_duplicate:
            payload = {"type": TASK_TYPE, "job_id": job_id, "user_id": "a"}
        outcome = None
        if payload is not None:
            outcome = account_import_worker.process_account_import_task(
                payload, service=service
            )

        with db.get_session() as session:
            job = session.get(db_models.OpenAIAccountImportJob, job_id)
            snapshot = (
                session.query(db_models.StructuredSnapshot)
                .filter_by(admission_key=job.structured_admission_key)
                .one_or_none()
            )
            mappings = (
                session.query(db_models.StructuredDocumentMapping)
                .filter_by(snapshot_id=snapshot.id)
                .all()
                if snapshot
                else []
            )
            custody_rows = (
                session.query(db_models.StructuredAttachmentCustody)
                .filter(
                    db_models.StructuredAttachmentCustody.document_id.in_(
                        [item.document_id for item in mappings]
                    )
                )
                .all()
                if mappings
                else []
            )
            result = {
                "recovered": recovered,
                "queue_remaining": len(queue),
                "worker_result": outcome,
                "api_calls": counts["api"],
                "binary_calls": counts["binary"],
                "status": job.status,
                "attempt_generation": (job.checkpoint or {})
                .get("structured_content", {})
                .get("attempt_generation"),
                "snapshot_id": snapshot.id if snapshot else None,
                "document_ids": sorted(item.document_id for item in mappings),
                "custody_states": sorted(item.state for item in custody_rows),
                "publication": (job.checkpoint or {})
                .get("structured_content", {})
                .get("publication"),
            }
        Path(report_path).write_text(json.dumps(result), encoding="utf-8")
        engine.dispose()
    except BaseException:
        Path(report_path).write_text(traceback.format_exc(), encoding="utf-8")
        raise


def _run_process(
    dsn,
    job_id,
    mode,
    report,
    *,
    deliver_duplicate=False,
    duplicate_attachments=False,
    reverse_attachments=False,
    source_assertions=False,
    binary_variant="original",
):
    process = get_context("spawn").Process(
        target=_child_worker,
        args=(dsn, job_id, mode, str(report)),
        kwargs={
            "deliver_duplicate": deliver_duplicate,
            "duplicate_attachments": duplicate_attachments,
            "reverse_attachments": reverse_attachments,
            "source_assertions": source_assertions,
            "binary_variant": binary_variant,
        },
    )
    process.start()
    process.join(90)
    if process.is_alive():
        process.terminate()
        process.join(10)
        pytest.fail(f"fresh worker process timed out in {mode}")
    if process.exitcode != 0:
        detail = (
            Path(report).read_text() if Path(report).exists() else "no child report"
        )
        pytest.fail(f"fresh worker {mode} failed (exit={process.exitcode}):\n{detail}")
    return process.pid, json.loads(Path(report).read_text())


def _run_crashing_process(
    dsn,
    job_id,
    mode,
    report,
    *,
    duplicate_attachments=False,
    reverse_attachments=False,
    source_assertions=False,
    binary_variant="original",
):
    process = get_context("spawn").Process(
        target=_child_worker,
        args=(dsn, job_id, mode, str(report)),
        kwargs={
            "duplicate_attachments": duplicate_attachments,
            "reverse_attachments": reverse_attachments,
            "source_assertions": source_assertions,
            "binary_variant": binary_variant,
        },
    )
    process.start()
    process.join(90)
    if process.is_alive():
        process.terminate()
        process.join(10)
        pytest.fail(f"fresh worker process timed out at {mode}")
    assert process.exitcode == CRASH_CODES[mode], (
        mode,
        Path(report).read_text() if Path(report).exists() else "abrupt exit",
    )
    return process.pid


@pytest.mark.integration
def test_fresh_worker_restart_recovers_all_eight_interruption_boundaries(
    authority_env, monkeypatch, tmp_path
):
    _, engine, db, request, _app = authority_env
    monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "media"))
    monkeypatch.setenv("IMPORT_STAGING_BASE_PATH", str(tmp_path / "imports"))
    dsn = engine.url.render_as_string(hide_password=False)
    recovered_snapshots = []

    for index, boundary in enumerate(CRASH_CODES):
        accepted = admit(db, request, admission_key=f"process-recovery-{boundary}")
        crash_report = tmp_path / f"{boundary}-crash.json"
        crash_pid = _run_crashing_process(
            dsn, accepted["job_id"], boundary, crash_report
        )
        restart_pid, recovered = _run_process(
            dsn,
            accepted["job_id"],
            "recover",
            tmp_path / f"{boundary}-recovery.json",
        )
        assert restart_pid != crash_pid
        terminal_crashes = {
            "after_publication_commit",
            "after_worker_result",
        }
        if boundary in terminal_crashes:
            assert recovered["recovered"] == 0, boundary
            assert recovered["worker_result"] is None, boundary
            assert recovered["api_calls"] == recovered["binary_calls"] == 0
        else:
            assert recovered["recovered"] == 1, boundary
            assert recovered["worker_result"] is True, boundary
        assert recovered["status"] == "completed"
        assert recovered["snapshot_id"]
        assert len(recovered["document_ids"]) == 4
        assert recovered["custody_states"] == ["verified"]
        assert recovered["publication"]["persistence_complete"] is True
        assert recovered["publication"]["custody_complete"] is True
        if boundary in {"after_attachment_verified", "before_publication_commit"}:
            assert recovered["binary_calls"] == 0, boundary
        recovered_snapshots.append(recovered["snapshot_id"])

        duplicate_pid, duplicate = _run_process(
            dsn,
            accepted["job_id"],
            "duplicate",
            tmp_path / f"{boundary}-duplicate.json",
            deliver_duplicate=True,
        )
        assert duplicate_pid not in {restart_pid, crash_pid}
        assert duplicate["recovered"] == 0
        assert duplicate["api_calls"] == duplicate["binary_calls"] == 0
        assert duplicate["snapshot_id"] == recovered["snapshot_id"]
        assert duplicate["document_ids"] == recovered["document_ids"]

    # A terminal permitted partial result also survives redelivery without
    # reacquisition and keeps its exact occurrence-level custody reason.
    partial = admit(db, request, admission_key="process-recovery-partial")
    _, partial_result = _run_process(
        dsn,
        partial["job_id"],
        "partial_attachment",
        tmp_path / "partial.json",
    )
    assert partial_result["status"] == "completed_with_warnings"
    assert partial_result["custody_states"] == ["failed"]
    _, partial_replay = _run_process(
        dsn,
        partial["job_id"],
        "duplicate",
        tmp_path / "partial-replay.json",
        deliver_duplicate=True,
    )
    assert partial_replay["recovered"] == 0
    assert partial_replay["api_calls"] == partial_replay["binary_calls"] == 0
    assert partial_replay["status"] == "completed_with_warnings"
    assert partial_replay["custody_states"] == ["failed"]

    # The completed copies and verified attachments remain Guardian-owned
    # after the source connection and provider HTTP are unavailable.
    storage = create_storage_from_env()
    all_snapshot_ids = recovered_snapshots + [partial_result["snapshot_id"]]
    credentials.disconnect(db, "a")
    from guardian.connections.notion import service as notion_service

    monkeypatch.setattr(
        notion_service.requests,
        "request",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("provider HTTP must not be needed for local readback")
        ),
    )
    for snapshot_id in all_snapshot_ids[:-1]:
        snapshot = structured_content_store.read_snapshot(
            request, db, snapshot_id, storage=storage
        )
        assert snapshot.snapshot_id == snapshot_id
        with db.get_session() as session:
            document_ids = [
                item.document_id
                for item in session.query(models.StructuredDocumentMapping)
                .filter_by(snapshot_id=snapshot_id)
                .all()
            ]
            row = (
                session.query(models.StructuredAttachmentCustody)
                .filter(
                    models.StructuredAttachmentCustody.document_id.in_(document_ids)
                )
                .one()
            )
        occurrence = custody.Occurrence(
            snapshot_id, row.document_id, tuple(row.occurrence_path)
        )
        assert custody.read_attachment(request, db, storage, occurrence)
    assert (
        structured_content_store.read_snapshot(
            request, db, all_snapshot_ids[-1], storage=storage
        ).snapshot_id
        == all_snapshot_ids[-1]
    )


@pytest.mark.integration
@pytest.mark.parametrize(
    "invalidation",
    [
        "cancel",
        "project_archived",
        "project_deleted",
        "connection_replaced",
        "disconnected",
    ],
)
def test_fresh_worker_recovery_revalidates_current_authority(
    authority_env, monkeypatch, tmp_path, invalidation
):
    _, engine, db, request, _app = authority_env
    monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "media"))
    monkeypatch.setenv("IMPORT_STAGING_BASE_PATH", str(tmp_path / "imports"))
    dsn = engine.url.render_as_string(hide_password=False)
    accepted = admit(db, request, admission_key=f"restart-authority-{invalidation}")
    _run_crashing_process(
        dsn,
        accepted["job_id"],
        "after_attachment_verified",
        tmp_path / f"{invalidation}-crash.json",
    )

    if invalidation == "cancel":
        ingestion.cancel_notion_structured_import(
            db, job_id=accepted["job_id"], owner="a"
        )
    elif invalidation in {"project_archived", "project_deleted"}:
        from datetime import datetime, timezone

        with db.get_session() as session:
            project = session.get(models.Project, 1)
            if invalidation == "project_archived":
                project.archived_at = datetime.now(timezone.utc)
            else:
                session.delete(project)
            session.commit()
    elif invalidation == "connection_replaced":
        credentials.configure_token(db, "a", "replacement-key")
    else:
        credentials.disconnect(db, "a")

    _, recovered = _run_process(
        dsn,
        accepted["job_id"],
        "recover",
        tmp_path / f"{invalidation}-recovery.json",
    )
    assert recovered["recovered"] == 1
    assert recovered["api_calls"] == recovered["binary_calls"] == 0
    assert recovered["snapshot_id"] is None
    assert recovered["document_ids"] == []
    assert recovered["status"] != "completed"


@pytest.mark.integration
@pytest.mark.parametrize(
    "tamper", ["staged_bytes", "checkpoint_digest", "changed_source"]
)
def test_restart_rejects_tampered_or_changed_staging_without_publication(
    authority_env, monkeypatch, tmp_path, tamper
):
    _, engine, db, request, _app = authority_env
    monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "media"))
    monkeypatch.setenv("IMPORT_STAGING_BASE_PATH", str(tmp_path / "imports"))
    accepted = admit(db, request, admission_key=f"restart-integrity-{tamper}")
    _run_crashing_process(
        engine.url.render_as_string(hide_password=False),
        accepted["job_id"],
        "after_attachment_verified",
        tmp_path / f"{tamper}-crash.json",
    )
    if tamper == "staged_bytes":
        with db.get_session() as session:
            job = session.get(models.OpenAIAccountImportJob, accepted["job_id"])
            attachment = job.checkpoint["structured_content"]["staging"][
                "attachment_outcomes"
            ][0]
        create_import_staging_storage_from_env().upload_file(
            b"tampered bytes", attachment["staging_key"], "application/pdf"
        )
    elif tamper == "checkpoint_digest":
        with db.get_session() as session:
            job = session.get(models.OpenAIAccountImportJob, accepted["job_id"])
            checkpoint = dict(job.checkpoint)
            intent = dict(checkpoint["structured_content"])
            staging = dict(intent["staging"])
            outcomes = [dict(item) for item in staging["attachment_outcomes"]]
            outcomes[0]["sha256"] = hashlib.sha256(SUBSTITUTED_PDF).hexdigest()
            staging["attachment_outcomes"] = outcomes
            intent["staging"] = staging
            checkpoint["structured_content"] = intent
            job.checkpoint = checkpoint
            session.commit()

    _, recovered = _run_process(
        engine.url.render_as_string(hide_password=False),
        accepted["job_id"],
        "changed_source" if tamper == "changed_source" else "recover",
        tmp_path / f"{tamper}-recovery.json",
    )
    assert recovered["worker_result"] is False
    assert recovered["status"] != "completed"
    assert recovered["snapshot_id"] is None
    assert recovered["document_ids"] == []


@pytest.mark.integration
def test_stale_worker_failure_cannot_overwrite_newer_attempt(
    authority_env, monkeypatch, tmp_path
):
    _, _, db, request, app = authority_env
    _storage_paths(monkeypatch, tmp_path)
    accepted = admit(db, request, admission_key="stale-worker-does-not-fail-job")

    from guardian import guardian_api
    from guardian.queue.account_import_queue import TASK_TYPE
    from guardian.services import structured_content_store as store
    from guardian.services.openai_account_import import OpenAIAccountImportService
    from guardian.workers import account_import_worker
    from tests.connections.test_notion_structured_acquisition import (
        script_http,
        scripts,
    )

    monkeypatch.setattr(guardian_api, "app", app)
    first_request_entered, release_first_request = Event(), Event()
    first_publication_entered, release_first_publication = Event(), Event()

    def pause_first_request(count):
        if count == 1:
            first_request_entered.set()
            if not release_first_request.wait(30):
                raise TimeoutError("first worker request was not released")

    replies = scripts()
    replies["GET", f"/blocks/{ROOT}/children", None]["results"].append(
        {
            "object": "block",
            "id": str(UUID(int=900)),
            "type": "file",
            "file": binary.descriptor(),
            "has_children": False,
            "last_edited_time": STAMP,
        }
    )
    script_http(monkeypatch, replies, after=pause_first_request)
    binary.transport(monkeypatch)
    service = OpenAIAccountImportService(
        db=db,
        enqueue_task=lambda *args, **kwargs: None,
        emit_event=lambda *args, **kwargs: None,
    )
    original_publish = store.publish_staged_worker_import
    paused = {"value": False}

    def pause_second_worker_publication(**kwargs):
        if not paused["value"]:
            paused["value"] = True
            first_publication_entered.set()
            if not release_first_publication.wait(30):
                raise TimeoutError("newer worker publication was not released")
        return original_publish(**kwargs)

    monkeypatch.setattr(
        store, "publish_staged_worker_import", pause_second_worker_publication
    )
    payload = {
        "type": TASK_TYPE,
        "job_id": accepted["job_id"],
        "user_id": "a",
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        stale = pool.submit(
            account_import_worker.process_account_import_task,
            payload,
            service=service,
        )
        assert first_request_entered.wait(20)
        current = pool.submit(
            account_import_worker.process_account_import_task,
            payload,
            service=service,
        )
        assert first_publication_entered.wait(30)
        release_first_request.set()
        assert stale.result(timeout=30) is False
        with db.get_session() as session:
            job = session.get(models.OpenAIAccountImportJob, accepted["job_id"])
            assert job.status == "running"
            assert job.checkpoint["structured_content"]["attempt_generation"] == 2
        release_first_publication.set()
        assert current.result(timeout=30) is True

    assert _published_counts(db)["snapshots"] == 1
    with db.get_session() as session:
        job = session.get(models.OpenAIAccountImportJob, accepted["job_id"])
        assert job.status == "completed"


@pytest.mark.integration
@pytest.mark.parametrize("reverse", [False, True])
def test_interrupted_duplicate_attachments_keep_shared_identity(
    authority_env, monkeypatch, tmp_path, reverse
):
    _, engine, db, request, _app = authority_env
    monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "media"))
    monkeypatch.setenv("IMPORT_STAGING_BASE_PATH", str(tmp_path / "imports"))
    dsn = engine.url.render_as_string(hide_password=False)
    accepted = admit(db, request, admission_key=f"duplicate-recovery-{reverse}")
    _run_crashing_process(
        dsn,
        accepted["job_id"],
        "after_attachment_verified",
        tmp_path / f"duplicate-{reverse}-crash.json",
        duplicate_attachments=True,
        reverse_attachments=reverse,
    )
    with db.get_session() as session:
        job = session.get(models.OpenAIAccountImportJob, accepted["job_id"])
        staged = job.checkpoint["structured_content"]["staging"]
        recovered_first = [
            item
            for item in staged["attachment_outcomes"]
            if item.get("state") == "verified"
        ]
        assert len(recovered_first) == 1
        assert recovered_first[0]["asset_id"]
        assert session.query(models.StructuredSnapshot).count() == 0
        assert session.query(models.MediaAsset).count() == 0

    _, recovered = _run_process(
        dsn,
        accepted["job_id"],
        "recover",
        tmp_path / f"duplicate-{reverse}-recovery.json",
        duplicate_attachments=True,
        reverse_attachments=reverse,
    )
    assert recovered["worker_result"] is True
    assert recovered["status"] == "completed"
    assert recovered["snapshot_id"]
    assert len(recovered["document_ids"]) == 4
    assert recovered["custody_states"] == ["verified", "verified"]
    with db.get_session() as session:
        snapshot = session.get(models.StructuredSnapshot, recovered["snapshot_id"])
        mapping_ids = [
            item.document_id
            for item in session.query(models.StructuredDocumentMapping)
            .filter_by(snapshot_id=snapshot.id)
            .all()
        ]
        rows = (
            session.query(models.StructuredAttachmentCustody)
            .filter(models.StructuredAttachmentCustody.document_id.in_(mapping_ids))
            .all()
        )
        assert len(rows) == 2
        assert rows[0].asset_id == rows[1].asset_id == recovered_first[0]["asset_id"]
        assert rows[0].occurrence_path != rows[1].occurrence_path
        assert session.query(models.MediaAsset).count() == 5
        attachment_assets = (
            session.query(models.MediaAsset).filter_by(id=rows[0].asset_id).all()
        )
        assert len(attachment_assets) == 1
        outcomes = snapshot.receipt["attachment_outcomes"]
        assert len(outcomes) == 2
        assert {item["asset_id"] for item in outcomes} == {rows[0].asset_id}
        assert {item["state"] for item in outcomes} == {"verified"}
        row_refs = [(row.document_id, tuple(row.occurrence_path)) for row in rows]
        snapshot_id = snapshot.id
    storage = create_storage_from_env()
    for document_id, path in row_refs:
        occurrence = custody.Occurrence(snapshot_id, document_id, path)
        assert custody.read_attachment(request, db, storage, occurrence) == binary.PDF


def _stage_private_import_for_publication(
    authority_env, monkeypatch, tmp_path, admission_key
):
    _, engine, db, request, app = authority_env
    monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "media"))
    monkeypatch.setenv("IMPORT_STAGING_BASE_PATH", str(tmp_path / "imports"))
    replies = scripts()
    file_id = str(UUID(int=900))
    replies["GET", f"/blocks/{ROOT}/children", None]["results"].append(
        {
            "object": "block",
            "id": file_id,
            "type": "file",
            "file": binary.descriptor(),
            "has_children": False,
            "last_edited_time": STAMP,
        }
    )
    script_http(monkeypatch, replies)
    binary.transport(monkeypatch)
    accepted = admit(db, request, admission_key=admission_key)
    attempt = ingestion.begin_notion_structured_import_attempt(db, accepted["job_id"])
    from guardian.workers.account_import_worker import (
        dispatch_structured_import_acquisition,
    )

    original_publish = structured_content_store.publish_staged_worker_import
    captured = {}

    def stage_only(**kwargs):
        captured.update(kwargs)
        return None

    monkeypatch.setattr(
        structured_content_store, "publish_staged_worker_import", stage_only
    )
    try:
        dispatch_structured_import_acquisition(
            db=db,
            job_id=attempt["job_id"],
            owner=attempt["user_id"],
            project_id=attempt["project_id"],
            attempt_generation=attempt["attempt_generation"],
            app=app,
            publish=True,
        )
    finally:
        monkeypatch.setattr(
            structured_content_store, "publish_staged_worker_import", original_publish
        )
    assert captured
    return (
        engine,
        db,
        app,
        accepted,
        attempt,
        captured["stage_storage"],
        captured["storage"],
        original_publish,
    )


@contextmanager
def _publication_authority_barrier(engine):
    loaded = Event()
    release = Event()
    ordering = []
    state = {"user_locks": 0}

    def before_cursor_execute(
        conn, cursor, statement, parameters, context, executemany
    ):
        if threading.current_thread() is threading.main_thread():
            return
        normalized = " ".join(statement.split())
        upper = normalized.upper()
        if "FROM OPENAI_ACCOUNT_IMPORT_JOBS" in upper:
            if "FOR SHARE" in upper:
                ordering.append("a:initial_job_read_share")
            elif "FOR UPDATE" in upper:
                if state["user_locks"] == 1:
                    ordering.append("a:pre_publication_job_lock")
                elif state["user_locks"] == 2:
                    ordering.append("a:authoritative_locked_read")
            else:
                ordering.append("a:final_transaction_initial_job_read")
        if "FROM USERS" in upper and "FOR UPDATE" in upper:
            state["user_locks"] += 1
            if state["user_locks"] == 2:
                ordering.append("a:paused_before_final_authority_lock")
                loaded.set()
                if not release.wait(30):
                    raise TimeoutError("publication authority barrier was not released")

    event.listen(engine, "before_cursor_execute", before_cursor_execute)
    try:
        yield loaded, release, ordering
    finally:
        release.set()
        event.remove(engine, "before_cursor_execute", before_cursor_execute)


def _independent_canonical_counts(engine):
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT "
                "(SELECT count(*) FROM structured_snapshots), "
                "(SELECT count(*) FROM uploaded_documents), "
                "(SELECT count(*) FROM structured_document_mappings), "
                "(SELECT count(*) FROM structured_attachment_custody), "
                "(SELECT count(*) FROM media_assets), "
                "(SELECT count(*) FROM project_document_links)"
            )
        ).one()
    return {
        "snapshots": row[0],
        "documents": row[1],
        "mappings": row[2],
        "custody": row[3],
        "assets": row[4],
        "links": row[5],
    }


def _job_authority_state(db, job_id):
    with db.get_session() as session:
        job = session.get(models.OpenAIAccountImportJob, job_id)
        intent = dict((job.checkpoint or {}).get("structured_content") or {})
        return {
            "status": job.status,
            "user_id": job.user_id,
            "attempt_generation": intent.get("attempt_generation"),
            "cancel_requested": intent.get("cancel_requested"),
            "publication": intent.get("publication"),
            "staging_state": (intent.get("staging") or {}).get("state"),
        }


def test_committed_cancellation_before_final_lock_prevents_publication(
    authority_env, monkeypatch, tmp_path
):
    (
        engine,
        db,
        app,
        accepted,
        attempt,
        stage_storage,
        storage,
        publish,
    ) = _stage_private_import_for_publication(
        authority_env, monkeypatch, tmp_path, "r7-cancel-race"
    )
    job_id = accepted["job_id"]
    initial = _job_authority_state(db, job_id)
    assert initial["status"] == "running"
    assert initial["attempt_generation"] == 1
    assert initial["cancel_requested"] is False
    assert initial["staging_state"] == "staged"
    assert _independent_canonical_counts(engine) == {
        "snapshots": 0,
        "documents": 0,
        "mappings": 0,
        "custody": 0,
        "assets": 0,
        "links": 0,
    }

    with _publication_authority_barrier(engine) as (loaded, release, ordering):
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(
                publish,
                db=db,
                job_id=job_id,
                attempt_generation=attempt["attempt_generation"],
                app=app,
                stage_storage=stage_storage,
                storage=storage,
            )
            assert loaded.wait(20)
            assert _job_authority_state(db, job_id) == initial
            ingestion.cancel_notion_structured_import(db, job_id=job_id, owner="a")
            committed = _job_authority_state(db, job_id)
            assert committed["status"] == "running"
            assert committed["attempt_generation"] == 1
            assert committed["cancel_requested"] is True
            assert committed["publication"] is None
            ordering.append("b:cancellation_committed")
            release.set()
            with pytest.raises(PermissionError):
                future.result(timeout=30)

    assert ordering == [
        "a:initial_job_read_share",
        "a:pre_publication_job_lock",
        "a:final_transaction_initial_job_read",
        "a:paused_before_final_authority_lock",
        "b:cancellation_committed",
        "a:authoritative_locked_read",
    ]
    assert _independent_canonical_counts(engine) == {
        "snapshots": 0,
        "documents": 0,
        "mappings": 0,
        "custody": 0,
        "assets": 0,
        "links": 0,
    }
    final = _job_authority_state(db, job_id)
    assert final == committed
    assert final["cancel_requested"] is True
    assert final["publication"] is None
    print(
        {
            "scenario": "committed_cancellation",
            "initial": initial,
            "committed": committed,
        }
    )


def test_committed_generation_replacement_before_final_lock_preserves_authority(
    authority_env, monkeypatch, tmp_path
):
    (
        engine,
        db,
        app,
        accepted,
        attempt,
        stage_storage,
        storage,
        publish,
    ) = _stage_private_import_for_publication(
        authority_env, monkeypatch, tmp_path, "r7-generation-race"
    )
    job_id = accepted["job_id"]
    initial = _job_authority_state(db, job_id)
    assert initial["status"] == "running"
    assert initial["attempt_generation"] == 1
    assert initial["cancel_requested"] is False
    assert initial["staging_state"] == "staged"

    with _publication_authority_barrier(engine) as (loaded, release, ordering):
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(
                publish,
                db=db,
                job_id=job_id,
                attempt_generation=attempt["attempt_generation"],
                app=app,
                stage_storage=stage_storage,
                storage=storage,
            )
            assert loaded.wait(20)
            assert _job_authority_state(db, job_id) == initial
            replacement = ingestion.begin_notion_structured_import_attempt(db, job_id)
            assert replacement["attempt_generation"] == 2
            committed = _job_authority_state(db, job_id)
            assert committed["status"] == "running"
            assert committed["attempt_generation"] == 2
            assert committed["cancel_requested"] is False
            assert committed["publication"] is None
            ordering.append("b:generation_2_committed")
            release.set()
            with pytest.raises(PermissionError):
                future.result(timeout=30)

    assert ordering == [
        "a:initial_job_read_share",
        "a:pre_publication_job_lock",
        "a:final_transaction_initial_job_read",
        "a:paused_before_final_authority_lock",
        "b:generation_2_committed",
        "a:authoritative_locked_read",
    ]
    assert _independent_canonical_counts(engine) == {
        "snapshots": 0,
        "documents": 0,
        "mappings": 0,
        "custody": 0,
        "assets": 0,
        "links": 0,
    }
    preserved = _job_authority_state(db, job_id)
    assert preserved == committed
    assert preserved["attempt_generation"] == 2
    assert preserved["publication"] is None
    print(
        {
            "scenario": "generation_replacement",
            "initial": initial,
            "committed": committed,
        }
    )

    published = publish(
        db=db,
        job_id=job_id,
        attempt_generation=2,
        app=app,
        stage_storage=stage_storage,
        storage=storage,
    )
    assert published["snapshot_id"]
    assert _independent_canonical_counts(engine) == {
        "snapshots": 1,
        "documents": 4,
        "mappings": 4,
        "custody": 1,
        "assets": 5,
        "links": 4,
    }
    final = _job_authority_state(db, job_id)
    assert final["status"] == "completed"
    assert final["attempt_generation"] == 2
    assert final["cancel_requested"] is False
    assert final["publication"]["snapshot_id"] == published["snapshot_id"]
    with db.get_session() as session:
        snapshot = session.get(models.StructuredSnapshot, published["snapshot_id"])
        assert snapshot is not None
        assert snapshot.document_count == 4
        assert snapshot.receipt["account_id"] == "a"
        assert snapshot.receipt["attachment_outcomes"][0]["state"] == "verified"
    print({"scenario": "generation_replacement", "published": published})


@pytest.mark.integration
@pytest.mark.parametrize("source_assertions", [True, False])
def test_valid_recovered_attachment_preserves_source_assertion_semantics(
    authority_env, monkeypatch, tmp_path, source_assertions
):
    _, engine, db, request, _app = authority_env
    monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "media"))
    monkeypatch.setenv("IMPORT_STAGING_BASE_PATH", str(tmp_path / "imports"))
    dsn = engine.url.render_as_string(hide_password=False)
    accepted = admit(
        db, request, admission_key=f"r8-valid-assertions-{source_assertions}"
    )
    _run_crashing_process(
        dsn,
        accepted["job_id"],
        "after_attachment_verified",
        tmp_path / f"valid-{source_assertions}-crash.json",
        source_assertions=source_assertions,
    )
    _, recovered = _run_process(
        dsn,
        accepted["job_id"],
        "recover",
        tmp_path / f"valid-{source_assertions}-recovery.json",
        source_assertions=source_assertions,
    )
    assert recovered["worker_result"] is True
    assert recovered["status"] == "completed"
    assert recovered["binary_calls"] == 0
    assert recovered["custody_states"] == ["verified"]
    with db.get_session() as session:
        snapshot = session.get(models.StructuredSnapshot, recovered["snapshot_id"])
        mapping_ids = [
            item.document_id
            for item in session.query(models.StructuredDocumentMapping)
            .filter_by(snapshot_id=snapshot.id)
            .all()
        ]
        row = (
            session.query(models.StructuredAttachmentCustody)
            .filter(models.StructuredAttachmentCustody.document_id.in_(mapping_ids))
            .one()
        )
        assert row.state == "verified"
        assert row.asset_id
        assert session.query(models.MediaAsset).count() == 5
        occurrence = custody.Occurrence(
            snapshot.id, row.document_id, tuple(row.occurrence_path)
        )
    storage = create_storage_from_env()
    assert custody.read_attachment(request, db, storage, occurrence) == binary.PDF


@pytest.mark.integration
def test_recovered_attachment_source_assertion_contradiction_fails_closed(
    authority_env, monkeypatch, tmp_path
):
    _, engine, db, request, _app = authority_env
    monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "media"))
    monkeypatch.setenv("IMPORT_STAGING_BASE_PATH", str(tmp_path / "imports"))
    dsn = engine.url.render_as_string(hide_password=False)
    accepted = admit(db, request, admission_key="r8-source-assertion-contradiction")
    original_digest = hashlib.sha256(binary.PDF).hexdigest()
    substituted_digest = hashlib.sha256(SUBSTITUTED_PDF).hexdigest()
    _run_crashing_process(
        dsn,
        accepted["job_id"],
        "after_attachment_verified",
        tmp_path / "contradiction-crash.json",
        source_assertions=True,
    )
    with db.get_session() as session:
        job = session.get(models.OpenAIAccountImportJob, accepted["job_id"])
        checkpoint = dict(job.checkpoint)
        intent = dict(checkpoint["structured_content"])
        staging = dict(intent["staging"])
        outcomes = [dict(item) for item in staging["attachment_outcomes"]]
        assert len(outcomes) == 1
        outcome = outcomes[0]
        assert outcome["state"] == "verified"
        assert outcome["sha256"] == original_digest
        assert outcome["source_evidence"]["sha256"] == original_digest
        assert outcome["source_evidence"]["size"] == len(binary.PDF)
        assert outcome["source_evidence"]["mime_type"] == "application/pdf"
        original_asset_id = outcome["asset_id"]
        staging_key = outcome["staging_key"]
        assert (
            create_import_staging_storage_from_env().download_file(staging_key)
            == binary.PDF
        )

    create_import_staging_storage_from_env().upload_file(
        SUBSTITUTED_PDF, staging_key, "application/pdf"
    )
    with db.get_session() as session:
        job = session.get(models.OpenAIAccountImportJob, accepted["job_id"])
        checkpoint = dict(job.checkpoint)
        intent = dict(checkpoint["structured_content"])
        staging = dict(intent["staging"])
        outcome = dict(outcomes[0])
        outcome["sha256"] = substituted_digest
        outcome["size"] = len(SUBSTITUTED_PDF)
        outcome["mime_type"] = "application/pdf"
        assert outcome["source_evidence"]["sha256"] == original_digest
        staging["attachment_outcomes"] = [outcome]
        intent["staging"] = staging
        checkpoint["structured_content"] = intent
        job.checkpoint = checkpoint
        session.commit()

    _, recovered = _run_process(
        dsn,
        accepted["job_id"],
        "recover",
        tmp_path / "contradiction-recovery.json",
        source_assertions=True,
        binary_variant="substituted",
    )
    assert recovered["worker_result"] is True
    assert recovered["status"] == "completed_with_warnings"
    assert recovered["snapshot_id"]
    assert recovered["custody_states"] == ["failed"]
    with db.get_session() as session:
        snapshot = session.get(models.StructuredSnapshot, recovered["snapshot_id"])
        mapping_ids = [
            item.document_id
            for item in session.query(models.StructuredDocumentMapping)
            .filter_by(snapshot_id=snapshot.id)
            .all()
        ]
        row = (
            session.query(models.StructuredAttachmentCustody)
            .filter(models.StructuredAttachmentCustody.document_id.in_(mapping_ids))
            .one()
        )
        assert row.state == "failed"
        assert row.reason == "integrity_failed"
        assert row.asset_id is None
        assert row.verified_at is None
        assert session.query(models.MediaAsset).count() == 4
        assert session.get(models.MediaAsset, original_asset_id) is None
        receipt_outcome = snapshot.receipt["attachment_outcomes"][0]
        assert receipt_outcome["state"] == "failed"
        assert receipt_outcome["reason"] == "integrity_failed"
        assert receipt_outcome.get("asset_id") is None
        assert receipt_outcome["source_evidence"]["sha256"] == original_digest
        job = session.get(models.OpenAIAccountImportJob, accepted["job_id"])
        assert job.status == "completed_with_warnings"
        assert (
            job.checkpoint["structured_content"]["publication"]["custody_complete"]
            is False
        )
    storage = create_storage_from_env()
    assert storage.list_files("documents/structured/attachments") == []
    private = create_import_staging_storage_from_env()
    assert private.download_file(staging_key) == SUBSTITUTED_PDF


@pytest.mark.integration
@pytest.mark.parametrize(
    "corruption",
    ["digest", "size", "mime_type", "malformed_digest", "malformed_evidence"],
)
def test_recovered_attachment_rejects_unusable_source_evidence(
    authority_env, monkeypatch, tmp_path, corruption
):
    _, engine, db, request, _app = authority_env
    monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "media"))
    monkeypatch.setenv("IMPORT_STAGING_BASE_PATH", str(tmp_path / "imports"))
    dsn = engine.url.render_as_string(hide_password=False)
    accepted = admit(
        db, request, admission_key=f"r8-unusable-source-evidence-{corruption}"
    )
    _run_crashing_process(
        dsn,
        accepted["job_id"],
        "after_attachment_verified",
        tmp_path / f"unusable-{corruption}-crash.json",
        source_assertions=True,
    )
    with db.get_session() as session:
        job = session.get(models.OpenAIAccountImportJob, accepted["job_id"])
        checkpoint = dict(job.checkpoint)
        intent = dict(checkpoint["structured_content"])
        staging = dict(intent["staging"])
        outcomes = [dict(item) for item in staging["attachment_outcomes"]]
        outcome = dict(outcomes[0])
        evidence = dict(outcome["source_evidence"])
        if corruption == "digest":
            evidence["sha256"] = hashlib.sha256(SUBSTITUTED_PDF).hexdigest()
        elif corruption == "size":
            evidence["size"] = len(binary.PDF) + 1
        elif corruption == "mime_type":
            evidence["mime_type"] = "image/png"
        elif corruption == "malformed_digest":
            evidence["sha256"] = "not-a-digest"
        else:
            evidence = "unusable source evidence"
        outcome["source_evidence"] = evidence
        staging["attachment_outcomes"] = [outcome]
        intent["staging"] = staging
        checkpoint["structured_content"] = intent
        job.checkpoint = checkpoint
        session.commit()

    _, recovered = _run_process(
        dsn,
        accepted["job_id"],
        "recover",
        tmp_path / f"unusable-{corruption}-recovery.json",
        source_assertions=True,
    )
    assert recovered["worker_result"] is True
    assert recovered["status"] == "completed_with_warnings"
    assert recovered["snapshot_id"]
    assert recovered["custody_states"] == ["failed"]
    with db.get_session() as session:
        snapshot = session.get(models.StructuredSnapshot, recovered["snapshot_id"])
        mapping_ids = [
            item.document_id
            for item in session.query(models.StructuredDocumentMapping)
            .filter_by(snapshot_id=snapshot.id)
            .all()
        ]
        row = (
            session.query(models.StructuredAttachmentCustody)
            .filter(models.StructuredAttachmentCustody.document_id.in_(mapping_ids))
            .one()
        )
        assert row.state == "failed"
        assert row.reason == "integrity_failed"
        assert row.asset_id is None
        assert row.verified_at is None
        assert session.query(models.MediaAsset).count() == 4
    assert (
        create_storage_from_env().list_files("documents/structured/attachments") == []
    )


@pytest.mark.integration
def test_recovered_attachment_accepts_compatible_media_type_assertion(
    authority_env, monkeypatch, tmp_path
):
    _, engine, db, request, _app = authority_env
    monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "media"))
    monkeypatch.setenv("IMPORT_STAGING_BASE_PATH", str(tmp_path / "imports"))
    dsn = engine.url.render_as_string(hide_password=False)
    accepted = admit(db, request, admission_key="r8-compatible-media-type")
    _run_crashing_process(
        dsn,
        accepted["job_id"],
        "after_attachment_verified",
        tmp_path / "compatible-crash.json",
        source_assertions=True,
    )
    with db.get_session() as session:
        job = session.get(models.OpenAIAccountImportJob, accepted["job_id"])
        checkpoint = dict(job.checkpoint)
        intent = dict(checkpoint["structured_content"])
        staging = dict(intent["staging"])
        outcomes = [dict(item) for item in staging["attachment_outcomes"]]
        outcome = dict(outcomes[0])
        evidence = dict(outcome["source_evidence"])
        evidence["mime_type"] = "APPLICATION/OCTET-STREAM"
        outcome["source_evidence"] = evidence
        staging["attachment_outcomes"] = [outcome]
        intent["staging"] = staging
        checkpoint["structured_content"] = intent
        job.checkpoint = checkpoint
        session.commit()

    _, recovered = _run_process(
        dsn,
        accepted["job_id"],
        "recover",
        tmp_path / "compatible-recovery.json",
        source_assertions=True,
    )
    assert recovered["worker_result"] is True
    assert recovered["status"] == "completed"
    assert recovered["binary_calls"] == 0
    assert recovered["custody_states"] == ["verified"]
    with db.get_session() as session:
        snapshot = session.get(models.StructuredSnapshot, recovered["snapshot_id"])
        mapping_ids = [
            item.document_id
            for item in session.query(models.StructuredDocumentMapping)
            .filter_by(snapshot_id=snapshot.id)
            .all()
        ]
        row = (
            session.query(models.StructuredAttachmentCustody)
            .filter(models.StructuredAttachmentCustody.document_id.in_(mapping_ids))
            .one()
        )
        assert row.state == "verified"
        occurrence = custody.Occurrence(
            snapshot.id, row.document_id, tuple(row.occurrence_path)
        )
    assert (
        custody.read_attachment(request, db, create_storage_from_env(), occurrence)
        == binary.PDF
    )
