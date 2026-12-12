"""Documents, coverage and authority through the internal structured import service."""

from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from guardian.connections.notion import acquisition, credentials, normalization
from guardian.core.storage import StorageManager
from guardian.db import models
from guardian.services import structured_content_ingestion as ingestion
from guardian.services import structured_content_store as store
from tests.connections import test_notion_structured_acquisition as notion
from tests.connections.test_notion_structured_normalization import workspace


env = notion.env


@pytest.fixture(autouse=True)
def shared_sqlite_connection(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.pool import StaticPool

    # TestClient serves sync media delivery on another thread. Share this
    # fixture's isolated SQLite connection with that handler.
    monkeypatch.setattr(
        notion,
        "create_engine",
        lambda url: create_engine(
            url, poolclass=StaticPool, connect_args={"check_same_thread": False}
        ),
    )


@pytest.fixture
def setup(env, tmp_path):
    request, db = env
    with db.get_session() as session:
        for model in (
            models.MediaAsset,
            models.UploadedDocument,
            models.ProjectDocumentLink,
            models.StructuredSnapshot,
            models.StructuredDocumentMapping,
        ):
            model.__table__.create(session.get_bind())
    return request, db, StorageManager("local", base_path=str(tmp_path))


def selected():
    return ingestion.NotionSelection(
        1, "selected-source", (acquisition.Root("page", notion.ROOT),)
    )


def save(setup, key="keep"):
    request, db, storage = setup
    return ingestion.persist_selected_notion_content(
        request, db, selected(), key, storage=storage
    )


def rich_capture(project_id=1):
    # Offline G1 includes opaque evidence, same-title pages, missing values
    # and an attachment. Use a real selected root ID at the G2 handoff.
    raw = workspace()
    raw["objects"][0]["id"] = notion.ROOT
    raw["children"][notion.ROOT] = raw["children"].pop("manual")
    for obj in raw["objects"]:
        if (obj.get("parent") or {}).get("page_id") == "manual":
            obj["parent"]["page_id"] = notion.ROOT
    normalized = normalization.normalize(**raw)
    selection = replace(
        selected(), namespace=normalized.evidence.namespace, project_id=project_id
    )
    report = acquisition.Coverage(selection.roots)
    report.reads.append(
        acquisition.ReadCoverage(
            acquisition.SourceRead("page", notion.ROOT), complete=True
        )
    )
    report.finish()
    return ingestion.AcquiredContent(
        "a", selection, None, notion.STAMP, notion.STAMP, report, normalized
    )


def test_rich_fixture_exact_bytes_and_resolved_relationships(setup):
    request, db, storage = setup
    capture = rich_capture()
    snap = store._persist_acquired(request, db, "rich", capture, storage)
    by_source = {v["document"]["source_id"]: v for v in snap.documents.values()}
    root = by_source[notion.ROOT]["document"]
    assert root["body"][0]["runs"][0]["text"] == "  See "
    assert root["body"][0]["runs"][0]["marks"] == ["bold"]
    assert (
        root["body"][0]["runs"][1]["target"]["document_id"]
        == by_source["beta"]["document_id"]
    )
    assert (
        root["body"][1]["target"]["document_id"]
        != root["body"][2]["target"]["document_id"]
    )
    assert root["body"][3]["children"][1]["cells"][1] == []
    schema = by_source["db"]["document"]["schemas"][0]
    row = by_source["task-a"]
    assert schema["records"][0]["document_id"] == row["document_id"]
    assert [p["key"] for p in schema["properties"]] == [
        "title",
        "hours",
        "done",
        "estimate",
        "labels",
        "score",
        "links",
        "cost",
    ]
    values = row["document"]["values"]
    assert (
        values["hours"] == {"kind": "number", "value": 0}
        and values["done"]["value"] is False
    )
    assert (
        values["estimate"]["value"] is None
        and values["labels"]["value"] == []
        and "cost" not in values
    )
    assert (
        values["links"]["value"][0]["source_id"] == "absent"
        and values["links"]["value"][0]["document_id"] is None
    )
    occurrence = row["document"]["body"][2]["asset"]
    assert (
        occurrence["occurrence_path"] == ["body", 2, "asset"]
        and not occurrence["bytes_acquired"]
    )
    assert occurrence["asset_id"] is None and occurrence["filename"] == "diagram.pdf"
    assert "future_diagram" in repr(row["evidence"]) and "X-Amz-Signature" not in repr(
        snap
    )
    assert (
        snap.receipt["coverage"]["capture_complete"]
        and not snap.receipt["coverage"]["point_in_time_verified"]
    )
    with db.get_session() as session:
        assets = session.query(models.MediaAsset).all()
        assert len(assets) == len(by_source) == 6
        for doc in session.query(models.UploadedDocument):
            data = storage.download_file(doc.src_url)
            assert (
                data == store._bytes(snap.documents[doc.id]) and doc.parsed_text is None
            )
            assert doc.embedding_status != "ready"
        assert (
            session.query(models.ProjectDocumentLink).filter_by(is_enabled=True).count()
            == 0
        )


def test_repagination_refresh_independent_replay_and_offline_reads(setup, monkeypatch):
    request, db, storage = setup
    notion.script_http(monkeypatch, notion.scripts())
    snap = save(setup)
    notion.script_http(monkeypatch, notion.scripts(split=True))
    monkeypatch.setattr(ingestion, "_now", lambda: "2026-12-02T10:00:00Z")
    assert save(setup) == snap
    fresh = save(setup, "another snapshot")
    assert fresh.snapshot_id != snap.snapshot_id and set(fresh.documents).isdisjoint(
        snap.documents
    )
    credentials.disconnect(db, "a")
    calls = notion.script_http(monkeypatch, {})
    assert store.read_snapshot(request, db, snap.snapshot_id, storage=storage) == snap
    assert store.read_admission(request, db, "keep", storage=storage) == snap
    for doc, body in snap.documents.items():
        assert store.read_document(request, db, doc, storage=storage) == body
    assert not calls


def test_partial_and_material_conflicts(setup, monkeypatch):
    request, db, storage = setup
    replies = notion.scripts()
    replies["GET", f"/blocks/{notion.CHILD}/children", None] = 403
    notion.script_http(monkeypatch, replies)
    partial = save(setup)
    coverage = partial.receipt["coverage"]
    assert not coverage["capture_complete"] and not coverage["traversal_complete"]
    assert any(r["http_status"] == 403 for r in coverage["reads"])
    assert any(r["revision"] == "rev-3" for r in coverage["revisions"])
    assert all(
        not b["coverage"]["capture_complete"] for b in partial.documents.values()
    )
    replies = notion.scripts()
    notion.script_http(monkeypatch, replies)
    with pytest.raises(ValueError, match="Conflicting"):
        save(setup)
    complete = save(setup, "complete")
    replies["GET", f"/pages/{notion.ROOT}", None]["revision"] = "rev-4"
    with pytest.raises(ValueError, match="Conflicting"):
        save(setup, "complete")
    assert (
        store.read_snapshot(request, db, complete.snapshot_id, storage=storage)
        == complete
    )


@pytest.mark.parametrize(
    "failure", ["upload", "corrupt", "archive", "owner", "commit_ack"]
)
def test_staging_failure_or_authority_race(setup, monkeypatch, failure):
    request, db, storage = setup
    original = storage.upload_file

    def inject(*args):
        result = original(*args)
        if failure == "upload":
            raise IOError("write failed")
        if failure == "corrupt":
            storage.provider.upload(b"corrupt", args[1])
        if failure in ("archive", "owner"):
            with db.get_session() as session:
                project = session.get(models.Project, 1)
                if failure == "archive":
                    project.archived_at = datetime.now(timezone.utc)
                else:
                    project.user_id = "b"
                session.commit()
        return result

    monkeypatch.setattr(storage, "upload_file", inject)
    read = store.read_snapshot
    if failure == "commit_ack":
        monkeypatch.setattr(
            store, "read_snapshot", Mock(side_effect=OSError("lost acknowledgment"))
        )
    with pytest.raises((OSError, PermissionError, store.PublishedSnapshotError)):
        store._persist_acquired(request, db, "once", rich_capture(), storage)
    with db.get_session() as session:
        assert session.query(models.StructuredSnapshot).count() == int(
            failure == "commit_ack"
        )
        assert bool(session.query(models.UploadedDocument).count()) == (
            failure == "commit_ack"
        )
    assert bool(list(storage.provider.base_path.rglob("*.json"))) == (
        failure == "commit_ack"
    )
    if failure == "commit_ack":
        monkeypatch.setattr(store, "read_snapshot", read)
        recovered = store._persist_acquired(
            request, db, "once", rich_capture(), storage
        )
        assert len(recovered.documents) == 6


@pytest.mark.parametrize("loss", ["account", "document", "asset", "project"])
def test_current_authority_controls_each_read_and_replay(setup, monkeypatch, loss):
    request, db, storage = setup
    snap = store._persist_acquired(request, db, "once", rich_capture(), storage)
    ident = next(iter(snap.documents))
    with db.get_session() as session:
        doc = session.get(models.UploadedDocument, ident)
        if loss == "asset":
            session.get(models.MediaAsset, doc.asset_id).deleted_at = datetime.now(
                timezone.utc
            )
        if loss == "document":
            doc.deleted_at = datetime.now(timezone.utc)
        if loss == "project":
            session.get(models.Project, 1).archived_at = datetime.now(timezone.utc)
        session.commit()
    if loss == "account":
        monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", "b")
    with pytest.raises(PermissionError):
        store.read_document(request, db, ident, storage=storage)
    with pytest.raises(PermissionError):
        store.read_snapshot(request, db, snap.snapshot_id, storage=storage)
    with pytest.raises(PermissionError):
        store._persist_acquired(request, db, "once", rich_capture(), storage)
    with db.get_session() as session:
        assert session.query(models.StructuredSnapshot).count() == 1


def test_unusable_capture_and_forged_scope(setup):
    request, db, storage = setup
    capture = rich_capture()
    for bad in (
        replace(capture, normalized=None),
        replace(capture, account_id="b"),
        replace(capture, selection=replace(capture.selection, project_id=2)),
    ):
        with pytest.raises((PermissionError, ValueError)):
            store._persist_acquired(request, db, "bad", bad, storage)
    assert list(storage.provider.base_path.rglob("*.json")) == []


def test_oauth_refresh_and_provider_request_ids_are_incidental(setup, monkeypatch):
    from guardian.connections import knowledge_oauth, oauth_providers

    _, db, _ = setup
    monkeypatch.setenv("CODEXIFY_ENABLE_KNOWLEDGE_OAUTH", "1")
    notion.oauth_connect(db, "old")
    replies = notion.scripts()
    replies["GET", f"/pages/{notion.ROOT}", None]["request_id"] = "first-request"
    notion.script_http(monkeypatch, replies)
    first = save(setup)
    with db.get_session() as session:
        session.query(models.KnowledgeOAuthCredential).filter_by(user_id="a").update(
            {"expires_at": 1}
        )
        session.commit()
    monkeypatch.setattr(knowledge_oauth, "config", lambda _: object())
    monkeypatch.setattr(
        oauth_providers,
        "refresh_tokens",
        lambda *args, **kwargs: oauth_providers.OAuthTokens(
            "rotated", "next", 3600, None, {}
        ),
    )
    replies = notion.scripts(split=True)
    replies["GET", f"/pages/{notion.ROOT}", None]["request_id"] = "second-request"
    calls = notion.script_http(monkeypatch, replies)
    assert save(setup) == first
    assert {token for _, token in calls} == {"Bearer rotated"}
    assert "first-request" not in repr(first.receipt)


def test_scope_content_and_mixed_revision_fingerprint(setup):
    request, db, storage = setup
    capture = rich_capture()
    persisted = store._persist_acquired(request, db, "stable", capture, storage)
    with db.get_session() as session:
        session.add(models.Project(id=3, user_id="a", name="Second destination"))
        session.commit()
    with pytest.raises(ValueError, match="Conflicting"):
        store._persist_acquired(request, db, "stable", rich_capture(3), storage)
    from guardian.services.structured_content import Cell

    capture.normalized.documents["task-a"].values["hours"] = Cell("number", 2)
    with pytest.raises(ValueError, match="Conflicting"):
        store._persist_acquired(request, db, "stable", capture, storage)
    capture = rich_capture()
    capture.coverage.source_change_observed = True
    capture.coverage.reads[0].complete = False
    capture.coverage.reads[0].conflicting_identity = True
    capture.coverage.revisions = [
        acquisition.RevisionObservation(notion.ROOT, "page", notion.STAMP, v)
        for v in ("a", "b")
    ]
    capture.coverage.finish()
    mixed = store._persist_acquired(request, db, "explicit-new", capture, storage)
    assert mixed.snapshot_id != persisted.snapshot_id
    assert mixed.receipt["coverage"]["source_change_observed"]
    assert [v["revision"] for v in mixed.receipt["coverage"]["revisions"]] == ["a", "b"]
    assert not mixed.receipt["coverage"]["point_in_time_verified"]


def test_signed_delivery_cannot_bypass_structured_reader(setup, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from guardian import guardian_api
    from guardian.core.media_signing import sign_media_url

    request, db, storage = setup
    snap = store._persist_acquired(request, db, "internal", rich_capture(), storage)
    # Exercise the real delivery handler with valid signatures. Legacy bytes
    # remain reachable. Even the owner uses the authorized reader for imports.
    path = "/media/documents/legacy.txt"
    storage.upload_file(b"legacy", "documents/legacy.txt", "text/plain")
    with db.get_session() as session:
        structured = session.get(
            models.UploadedDocument, next(iter(snap.documents))
        ).src_url
        session.add(
            models.UploadedDocument(
                id="legacy",
                user_id="a",
                project_id=1,
                filename="legacy.txt",
                filesize=6,
                mime_type="text/plain",
                src_url=path,
            )
        )
        session.commit()
    monkeypatch.setattr(guardian_api, "media_storage_path", storage.provider.base_path)
    monkeypatch.setattr(guardian_api, "load_guardian_db_from_env", lambda: db)
    app = FastAPI()
    app.add_api_route(
        "/media/{file_path:path}", guardian_api.serve_signed_media, methods=["GET"]
    )
    client = TestClient(app)
    assert client.get(sign_media_url(path)).content == b"legacy"
    assert client.get(sign_media_url("/media/" + structured)).status_code == 404


def test_cyclic_handoff_rejected_before_publication(setup):
    request, db, storage = setup
    capture = rich_capture()
    root = capture.normalized.documents[notion.ROOT]
    capture.normalized.documents["alpha"].body.append(
        replace(root.body[1], target=store.DocumentRef(notion.ROOT))
    )
    with pytest.raises(ValueError, match="Cyclic"):
        store._persist_acquired(request, db, "cycle", capture, storage)
    assert not list(storage.provider.base_path.rglob("*.json"))


def test_protect_metadata_outside_normalized_bodies(setup, monkeypatch):
    _, db, _ = setup
    replies = notion.scripts()
    replies["GET", f"/pages/{notion.ROOT}", None][
        "revision"
    ] = "https://example.test/file?X-Amz-Signature=private"
    notion.script_http(monkeypatch, replies)
    with pytest.raises(ValueError, match="Credential-bearing"):
        save(setup)
    with db.get_session() as session:
        assert session.query(models.StructuredSnapshot).count() == 0


def test_two_accounts_can_reuse_key_without_sharing_documents(setup, monkeypatch):
    request, db, storage = setup
    notion.script_http(monkeypatch, notion.scripts())
    first = save(setup, "shared-key")
    monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", "b")
    second = ingestion.persist_selected_notion_content(
        request, db, replace(selected(), project_id=2), "shared-key", storage=storage
    )
    assert second.snapshot_id != first.snapshot_id and set(second.documents).isdisjoint(
        first.documents
    )
    assert store.read_admission(request, db, "shared-key", storage=storage) == second
    with pytest.raises(PermissionError):
        store.read_snapshot(request, db, first.snapshot_id, storage=storage)
