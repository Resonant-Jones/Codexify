"""Internal selection through real Guardian admission, publication and offline reads."""

from datetime import datetime, timezone
from hashlib import sha256
from unittest.mock import Mock

import pytest

from guardian.connections import oauth_store
from guardian.connections.notion import attachments, credentials
from guardian.core.storage import StorageManager
from guardian.db import models
from guardian.services import (
    structured_attachment_store as custody,
    structured_content_ingestion as ingestion,
    structured_content_store as documents,
)
from tests.connections import (
    test_notion_attachment_acquisition as binary,
    test_notion_structured_acquisition as notion,
)
from tests.services import test_structured_content_store as existing

env = notion.env
setup = existing.setup
shared_sqlite_connection = existing.shared_sqlite_connection
BLOCK_PATH = ("body", 0, "asset")
PROPERTY_PATH = ("values", "files-id", "value", 0)


@pytest.fixture
def prepared(setup, monkeypatch):
    request, db, storage = setup
    with db.get_session() as session:
        models.StructuredAttachmentCustody.__table__.create(session.get_bind())
    replies = notion.scripts()
    row = replies["POST", f"/data_sources/{notion.SCHEMA}/query", None]["results"][0]
    row["properties"]["Documents"] = {
        "type": "files",
        "id": "files-id",
        "files": [binary.descriptor("record.pdf", size=len(binary.PDF))],
    }
    block = notion.block(
        notion.BLOCK,
        "file",
        dict(
            binary.descriptor(sha256=sha256(binary.PDF).hexdigest()),
            caption=[{"plain_text": "original caption"}],
        ),
        last_edited_time=notion.STAMP,
    )
    replies["GET", f"/blocks/{notion.ROW}/children", None] = notion.batch([block])
    notion.script_http(monkeypatch, replies)
    return setup, replies


def admit(setup, key="attachments"):
    request, db, storage = setup
    return ingestion.admit_notion_attachments(
        request, db, existing.selected(), key, storage=storage
    )


def row_id(snapshot):
    return next(
        doc
        for doc, body in snapshot.documents.items()
        if body["document"]["source_id"] == notion.ROW
    )


def test_two_occurrences_one_binary_offline_and_replay(prepared, monkeypatch):
    setup, replies = prepared
    request, db, storage = setup
    calls = binary.transport(monkeypatch)
    with admit(setup) as (snapshot, acquire):
        doc = row_id(snapshot)
        assert not calls
        before = custody.projection(*setup, snapshot.snapshot_id)
        assert before["counts"]["outstanding"] == 2 and not before["unknown_ranges"]
        for path in (
            ("body", False, "asset"),
            ("body", "0", "asset"),
            ("evidence", "preserved", 0),
        ):
            with pytest.raises(ValueError):
                acquire(doc, path)
        a = acquire(doc, BLOCK_PATH)
        b = acquire(doc, PROPERTY_PATH)
        assert a == b and a.state == custody.State.VERIFIED
    assert len(calls) == 2
    body = snapshot.documents[doc]["document"]
    assert body["body"][0]["asset"]["caption"][0]["text"] == "original caption"
    assert body["values"]["files-id"]["value"][0]["filename"] == "record.pdf"
    assert not body["body"][0]["asset"]["bytes_acquired"]
    with pytest.raises(PermissionError):
        acquire(doc, BLOCK_PATH)
    with db.get_session() as session:
        rows = session.query(models.StructuredAttachmentCustody).all()
        assert len(rows) == 2 and rows[0].asset_id == rows[1].asset_id
        assert any(
            r.source_evidence.get("sha256") == sha256(binary.PDF).hexdigest()
            for r in rows
        )
        assert "signature=" not in repr([r.source_evidence for r in rows])
        assert session.query(models.MediaAsset).count() == len(snapshot.documents) + 1
    with admit(setup) as (replay, again):
        assert replay == snapshot and again(doc, PROPERTY_PATH) == b and len(calls) == 2
    credentials.disconnect(db, "a")
    notion.script_http(monkeypatch, {})
    monkeypatch.setattr(attachments, "_open", Mock(side_effect=AssertionError))
    cold = StorageManager("local", base_path=str(storage.provider.base_path))
    for path in (BLOCK_PATH, PROPERTY_PATH):
        assert (
            custody.read_attachment(
                request, db, cold, custody.Occurrence(snapshot.snapshot_id, doc, path)
            )
            == binary.PDF
        )
    assert (
        custody.projection(request, db, cold, snapshot.snapshot_id)["counts"][
            "verified"
        ]
        == 2
    )
    assert (
        documents.read_snapshot(request, db, snapshot.snapshot_id, storage=cold)
        == snapshot
    )


def test_earlier_admission_cannot_acquire_retrospectively(prepared, monkeypatch):
    setup, _ = prepared
    old = existing.save(setup, key="attachments")
    calls = binary.transport(monkeypatch)
    with admit(setup) as (snap, acquire):
        assert snap == old
        status = acquire(row_id(snap), BLOCK_PATH)
        assert (
            status.state == custody.State.UNAVAILABLE
            and status.reason == custody.Reason.CONTINUITY
        )
    assert not calls


def test_storage_failure_retry_immutable_winner_and_receipt(prepared, monkeypatch):
    setup, _ = prepared
    request, db, storage = setup
    binary.transport(monkeypatch)
    upload = storage.upload_stream

    def broken(*args):
        upload(*args)
        raise IOError("interrupted staging")

    with admit(setup) as (snap, acquire):
        doc = row_id(snap)
        with monkeypatch.context() as m:
            m.setattr(storage, "upload_stream", broken)
            failed = acquire(doc, BLOCK_PATH)
        assert failed.reason == custody.Reason.STORAGE and failed.retryable
        assert not list((storage.provider.base_path / custody.PREFIX).glob("*"))
        verified = acquire(doc, BLOCK_PATH)
        assert verified.state == custody.State.VERIFIED
        binary.transport(monkeypatch, status=429)
        assert acquire(doc, BLOCK_PATH) == verified
        assert (
            documents.read_admission(request, db, "attachments", storage=storage)
            == snap
        )


@pytest.mark.parametrize(
    "loss",
    [
        "account",
        "project",
        "document",
        "body",
        "binary",
        "corrupt",
        "locator",
        "binding",
    ],
)
def test_offline_reads_require_current_scope_and_integrity(prepared, monkeypatch, loss):
    setup, _ = prepared
    request, db, storage = setup
    binary.transport(monkeypatch)
    with admit(setup) as (snap, acquire):
        doc = row_id(snap)
        result = acquire(doc, BLOCK_PATH)
    now = datetime.now(timezone.utc)
    with db.get_session() as s:
        document = s.get(models.UploadedDocument, doc)
        asset = s.get(models.MediaAsset, result.asset_id)
        if loss == "account":
            monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", "b")
        elif loss == "project":
            s.get(models.Project, 1).archived_at = now
        elif loss == "document":
            document.deleted_at = now
        elif loss == "body":
            s.get(models.MediaAsset, document.asset_id).deleted_at = now
        elif loss == "binary":
            asset.deleted_at = now
        elif loss == "corrupt":
            storage.upload_file(b"wrong", asset.src_url)
        elif loss == "locator":
            asset.src_url = "/media/documents/public.pdf"
        else:
            s.query(models.StructuredAttachmentCustody).one().occurrence_path = [
                "different"
            ]
        s.commit()
    with pytest.raises((PermissionError, IOError)):
        custody.read_attachment(
            *setup, custody.Occurrence(snap.snapshot_id, doc, BLOCK_PATH)
        )


@pytest.mark.parametrize(
    "change", ["refresh", "pending", "reconnect", "disconnect", "route", "archived"]
)
def test_inflight_scope_and_connection_fence(prepared, monkeypatch, change):
    setup, _ = prepared
    request, db, storage = setup
    monkeypatch.setenv("CODEXIFY_ENABLE_KNOWLEDGE_OAUTH", "1")
    notion.oauth_connect(db, "initial")

    def transition():
        if change == "disconnect":
            credentials.disconnect(db, "a")
        elif change == "reconnect":
            notion.oauth_connect(db, "replacement")
        elif change == "route":
            from fastapi import FastAPI

            request.scope["app"] = FastAPI()
        elif change == "archived":
            with db.get_session() as s:
                s.get(models.Project, 1).archived_at = datetime.now(timezone.utc)
                s.commit()
        else:
            claim = oauth_store.claim_refresh(db, "a", "notion")
            assert claim
            if change == "refresh":
                assert oauth_store.complete_refresh(
                    db, claim, "next", "refresh", 3600, claim.credential.metadata
                )

    binary.transport(monkeypatch, after=transition)
    with admit(setup) as (snap, acquire):
        if change == "refresh":
            assert acquire(row_id(snap), BLOCK_PATH).state == custody.State.VERIFIED
        else:
            with pytest.raises(
                (PermissionError, credentials.AcquisitionRefreshPending)
            ):
                acquire(row_id(snap), BLOCK_PATH)
            with db.get_session() as s:
                assert not s.query(models.StructuredAttachmentCustody).count()


def test_partial_capture_and_external_policy(prepared, monkeypatch):
    setup, replies = prepared
    replies["GET", f"/blocks/{notion.CHILD}/children", None] = 403
    block = replies["GET", f"/blocks/{notion.ROW}/children", None]["results"][0]
    block["file"] = {
        "type": "external",
        "external": {"url": "https://elsewhere.example.test/manual"},
    }
    calls = binary.transport(monkeypatch)
    with admit(setup) as (snap, acquire):
        assert acquire(row_id(snap), BLOCK_PATH).state == custody.State.POLICY_EXCLUDED
        report = custody.projection(*setup, snap.snapshot_id)
        assert report["unknown_ranges"] and report["incomplete_reads"]
        assert report["counts"]["outstanding"] == 1
    assert not calls


def test_signature_does_not_authorize_private_binary(prepared, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from guardian import guardian_api
    from guardian.core.media_signing import sign_media_url

    setup, _ = prepared
    _, db, storage = setup
    binary.transport(monkeypatch)
    with admit(setup) as (snap, acquire):
        result = acquire(row_id(snap), BLOCK_PATH)
    monkeypatch.setattr(guardian_api, "media_storage_path", storage.provider.base_path)
    monkeypatch.setattr(guardian_api, "load_guardian_db_from_env", lambda: db)
    app = FastAPI()
    app.add_api_route(
        "/media/{file_path:path}", guardian_api.serve_signed_media, methods=["GET"]
    )
    assert (
        TestClient(app)
        .get(sign_media_url("/media/" + custody.PREFIX + result.asset_id))
        .status_code
        == 404
    )


def test_renewal_leaves_original_admission_and_fingerprint_intact(
    prepared, monkeypatch
):
    setup, replies = prepared
    request, db, storage = setup
    original = replies["GET", f"/blocks/{notion.ROW}/children", None]["results"][0]
    original["file"]["file"].update(
        {"expiry_time": "2000-01-01T00:00:00Z", "id": "stable-file"}
    )
    renewed = {
        **original,
        "file": {
            **original["file"],
            "file": {**original["file"]["file"], "url": binary.URL + "&renewed=1"},
        },
    }
    api = binary.metadata_transport(monkeypatch, f"/blocks/{notion.BLOCK}", renewed)
    binary.transport(monkeypatch)
    with admit(setup) as (snap, acquire):
        with db.get_session() as session:
            before = session.get(
                models.StructuredSnapshot, snap.snapshot_id
            ).fingerprint
        assert acquire(row_id(snap), BLOCK_PATH).state == custody.State.VERIFIED
        assert len(api) == 1
    assert existing.save(setup, key="attachments") == snap
    with db.get_session() as session:
        assert (
            session.get(models.StructuredSnapshot, snap.snapshot_id).fingerprint
            == before
        )
    assert "renewed=1" not in repr(
        documents.read_snapshot(request, db, snap.snapshot_id, storage=storage)
    )


def test_corrupt_staging_and_revocation_before_publication(prepared, monkeypatch):
    setup, _ = prepared
    _, db, storage = setup
    binary.transport(monkeypatch)
    upload = storage.upload_stream
    with admit(setup) as (snap, acquire):
        doc = row_id(snap)

        def corrupt(stream, key, mime):
            upload(stream, key, mime)
            storage.upload_file(b"wrong", key)

        with monkeypatch.context() as m:
            m.setattr(storage, "upload_stream", corrupt)
            assert acquire(doc, BLOCK_PATH).reason == custody.Reason.STORAGE

        def revoke(*args):
            upload(*args)
            credentials.disconnect(db, "a")

        monkeypatch.setattr(storage, "upload_stream", revoke)
        with pytest.raises(PermissionError):
            acquire(doc, BLOCK_PATH)
        assert not list((storage.provider.base_path / custody.PREFIX).iterdir())


def test_source_explicitly_selected_per_operation(prepared, monkeypatch):
    setup, _ = prepared
    binary.transport(monkeypatch)
    # Retry and rejected paths also use the request-local selection budget.
    with admit(setup) as (snap, acquire):
        for _ in range(32):
            with pytest.raises(ValueError):
                acquire(row_id(snap), ("bogus",))
        with pytest.raises(attachments.Refusal) as exc:
            acquire(row_id(snap), BLOCK_PATH)
        assert exc.value.reason == custody.Reason.LIMIT
