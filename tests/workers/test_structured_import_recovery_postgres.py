"""Fresh-process recovery proof for admitted structured imports."""

# These shared pytest fixtures intentionally overlap function parameter names.
# ruff: noqa: F811

from __future__ import annotations

import json
import os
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
from sqlalchemy import create_engine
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
from tests.connections.test_notion_structured_acquisition import ROW
from tests.migration.test_persona_profile_manifest_binding_migration import (
    temporary_postgres,  # noqa: F401 - register shared disposable-PG fixture
)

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
        file_id = str(UUID(int=900))
        reply_map["GET", f"/blocks/{ROOT}/children", None]["results"].append(
            {
                "object": "block",
                "id": file_id,
                "type": "file",
                "file": binary.descriptor(),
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
                response = BinaryResponse(
                    200,
                    binary.PDF,
                    [
                        ("Content-Length", str(len(binary.PDF))),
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
                manifest = kwargs["manifest"]
                if any(
                    item.get("state") == "verified"
                    for item in manifest.get("attachment_outcomes", [])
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


def _run_process(dsn, job_id, mode, report, *, deliver_duplicate=False):
    process = get_context("spawn").Process(
        target=_child_worker,
        args=(dsn, job_id, mode, str(report)),
        kwargs={"deliver_duplicate": deliver_duplicate},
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


def _run_crashing_process(dsn, job_id, mode, report):
    process = get_context("spawn").Process(
        target=_child_worker, args=(dsn, job_id, mode, str(report))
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
@pytest.mark.parametrize("tamper", ["staged_bytes", "changed_source"])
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
