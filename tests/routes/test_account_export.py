from __future__ import annotations

import hashlib
import io
import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

os.environ.setdefault("CODEXIFY_EMBEDDINGS_BACKEND", "mock")
os.environ.setdefault("GUARDIAN_API_KEY", "test-key")

from guardian.routes import api_exports
from guardian.services.account_export import (
    ZIP_FILENAME,
    build_account_export_zip,
)

USER_ID = "user-123"
EXPECTED_PAYLOAD_FILES = [
    "entities/projects.json",
    "entities/chat_threads.json",
    "entities/chat_messages.json",
    "entities/uploaded_documents.json",
    "entities/generated_documents.json",
    "entities/uploaded_images.json",
    "entities/generated_images.json",
    "entities/media_assets.json",
    "entities/media_aliases.json",
    "entities/thread_documents.json",
    "entities/project_document_links.json",
    "entities/extension_proposals.json",
    "entities/extension_install_gate_decisions.json",
    "entities/extension_registry_entries.json",
    "entities/extension_install_bindings.json",
    "entities/persona_profiles.json",
    "entities/persona_profile_revisions.json",
    "entities/persona_profile_bindings.json",
]


def _utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _write_blob(base_path: Path, relative_path: str, data: bytes) -> None:
    blob_path = base_path / relative_path
    blob_path.parent.mkdir(parents=True, exist_ok=True)
    blob_path.write_bytes(data)


def _build_rows() -> dict[str, list[dict[str, object]]]:
    return {
        "projects": [
            {
                "id": 10,
                "user_id": USER_ID,
                "name": "Project Alpha",
                "description": "Primary workspace",
                "icon": "A",
                "identity_depth": "deep",
                "created_at": _utc("2026-03-01T00:00:00Z"),
                "updated_at": _utc("2026-03-02T00:00:00Z"),
            },
            {
                "id": 20,
                "user_id": USER_ID,
                "name": "Project Beta",
                "description": "Secondary workspace",
                "icon": "B",
                "identity_depth": "light",
                "created_at": _utc("2026-03-03T00:00:00Z"),
                "updated_at": _utc("2026-03-04T00:00:00Z"),
            },
        ],
        "chat_threads": [
            {
                "id": 101,
                "user_id": USER_ID,
                "title": "Launch planning",
                "summary": "Thread summary",
                "project_id": 10,
                "parent_id": None,
                "archived_at": None,
                "is_diary": False,
                "diary_mode": False,
                "exclude_from_identity": False,
                "modeling_excluded": False,
                "active_profile_id": "profile-a",
                "active_profile_revision": None,
                "created_at": _utc("2026-03-05T00:00:00Z"),
                "updated_at": _utc("2026-03-05T01:00:00Z"),
            },
            {
                "id": 102,
                "user_id": USER_ID,
                "title": "Post-launch review",
                "summary": "Follow-up thread",
                "project_id": 20,
                "parent_id": 101,
                "archived_at": _utc("2026-03-10T00:00:00Z"),
                "is_diary": True,
                "diary_mode": True,
                "exclude_from_identity": True,
                "modeling_excluded": True,
                "active_profile_id": None,
                "active_profile_revision": None,
                "created_at": _utc("2026-03-06T00:00:00Z"),
                "updated_at": _utc("2026-03-10T00:00:00Z"),
            },
        ],
        "chat_messages": [
            {
                "id": 1,
                "thread_id": 101,
                "role": "user",
                "content": "Hello",
                "event_at": _utc("2026-03-05T01:00:00Z"),
                "kind": "chat",
                "extra_meta": {
                    "source_thread_id": "source-1",
                    "source_message_id": "m1",
                    "turn_index": 0,
                },
                "created_at": _utc("2026-03-05T01:00:00Z"),
            },
            {
                "id": 2,
                "thread_id": 101,
                "role": "assistant",
                "content": "Hi",
                "event_at": _utc("2026-03-05T01:01:00Z"),
                "kind": "tool",
                "extra_meta": {
                    "source_thread_id": "source-1",
                    "source_message_id": "m2",
                    "turn_index": 1,
                },
                "created_at": _utc("2026-03-05T01:01:00Z"),
            },
            {
                "id": 3,
                "thread_id": 102,
                "role": "user",
                "content": "Follow up",
                "event_at": _utc("2026-03-10T01:00:00Z"),
                "kind": "chat",
                "extra_meta": {"source_thread_id": "source-2"},
                "created_at": _utc("2026-03-10T01:00:00Z"),
            },
        ],
        "uploaded_documents": [
            {
                "id": "ud-1",
                "asset_id": "asset-doc-1",
                "project_id": 10,
                "thread_id": 101,
                "user_id": USER_ID,
                "filename": "brief.pdf",
                "filesize": 1234,
                "mime_type": "application/pdf",
                "src_url": "/media/documents/brief.pdf",
                "source_tag": "uploaded",
                "parsed_text": "Brief text",
                "embedding_status": "completed",
                "embedding_error": None,
                "embedding_started_at": _utc("2026-03-05T02:00:00Z"),
                "embedding_completed_at": _utc("2026-03-05T02:01:00Z"),
                "created_at": _utc("2026-03-05T02:00:00Z"),
                "updated_at": _utc("2026-03-05T02:02:00Z"),
                "deleted_at": None,
            }
        ],
        "generated_documents": [
            {
                "id": "gd-1",
                "project_id": 20,
                "thread_id": 102,
                "user_id": USER_ID,
                "title": "Launch brief",
                "content": "Drafted content",
                "format": "md",
                "model": "gpt-4.1",
                "created_at": _utc("2026-03-10T02:00:00Z"),
                "updated_at": _utc("2026-03-10T02:05:00Z"),
                "deleted_at": _utc("2026-03-12T00:00:00Z"),
            }
        ],
        "uploaded_images": [
            {
                "id": "ui-1",
                "asset_id": "asset-img-1",
                "project_id": 10,
                "thread_id": 101,
                "user_id": USER_ID,
                "src_url": "/media/images/uploaded.png",
                "filename": "uploaded.png",
                "filesize": 2048,
                "mime_type": "image/png",
                "source_tag": "uploaded",
                "created_at": _utc("2026-03-05T03:00:00Z"),
                "updated_at": _utc("2026-03-05T03:05:00Z"),
                "deleted_at": None,
            },
            {
                "id": "ui-missing",
                "asset_id": "asset-img-missing",
                "project_id": 20,
                "thread_id": 102,
                "user_id": USER_ID,
                "src_url": "/media/images/missing.png",
                "filename": "missing.png",
                "filesize": 1024,
                "mime_type": "image/png",
                "source_tag": "uploaded",
                "created_at": _utc("2026-03-12T03:00:00Z"),
                "updated_at": _utc("2026-03-12T03:05:00Z"),
                "deleted_at": None,
            },
        ],
        "generated_images": [
            {
                "id": "gi-1",
                "asset_id": "asset-img-2",
                "project_id": 20,
                "thread_id": 102,
                "user_id": USER_ID,
                "src_url": "/media/generated_images/generated.png",
                "prompt": "a schematic of a distributed system",
                "model": "dall-e-3",
                "created_at": _utc("2026-03-10T03:00:00Z"),
                "updated_at": _utc("2026-03-10T03:05:00Z"),
                "deleted_at": None,
            }
        ],
        "media_assets": [
            {
                "id": "asset-doc-1",
                "project_id": 10,
                "thread_id": 101,
                "user_id": USER_ID,
                "media_kind": "document",
                "provenance": "uploaded",
                "source_tag": "uploaded",
                "content_hash": "hash-doc-1",
                "deterministic_id": "docdet1",
                "normalized_slug": "brief",
                "system_name": "brief.pdf",
                "storage_prefix": "documents/",
                "src_url": "/media/documents/brief.pdf",
                "mime_type": "application/pdf",
                "filesize": 1234,
                "ingested_at": _utc("2026-03-05T02:00:00Z"),
                "deleted_at": None,
            },
            {
                "id": "asset-img-1",
                "project_id": 10,
                "thread_id": 101,
                "user_id": USER_ID,
                "media_kind": "image",
                "provenance": "uploaded",
                "source_tag": "uploaded",
                "content_hash": "hash-img-1",
                "deterministic_id": "imgdet1",
                "normalized_slug": "uploaded",
                "system_name": "uploaded.png",
                "storage_prefix": "images/",
                "src_url": "/media/images/uploaded.png",
                "mime_type": "image/png",
                "filesize": 2048,
                "ingested_at": _utc("2026-03-05T03:00:00Z"),
                "deleted_at": None,
            },
            {
                "id": "asset-img-2",
                "project_id": 20,
                "thread_id": 102,
                "user_id": USER_ID,
                "media_kind": "image",
                "provenance": "generated",
                "source_tag": "generated",
                "content_hash": "hash-img-2",
                "deterministic_id": "imgdet2",
                "normalized_slug": "generated",
                "system_name": "generated.png",
                "storage_prefix": "generated_images/",
                "src_url": "/media/generated_images/generated.png",
                "mime_type": "image/png",
                "filesize": 4096,
                "ingested_at": _utc("2026-03-10T03:00:00Z"),
                "deleted_at": None,
            },
        ],
        "media_aliases": [
            {
                "id": "alias-1",
                "asset_id": "asset-doc-1",
                "alias": "Brief PDF",
                "alias_normalized": "brief-pdf",
                "alias_type": "original_name",
                "created_at": _utc("2026-03-05T02:03:00Z"),
            },
            {
                "id": "alias-2",
                "asset_id": "asset-img-2",
                "alias": "Generation prompt",
                "alias_normalized": "generation-prompt",
                "alias_type": "prompt",
                "created_at": _utc("2026-03-10T03:06:00Z"),
            },
        ],
        "thread_documents": [
            {
                "id": 1,
                "thread_id": 101,
                "document_id": "ud-1",
                "relation": "attached",
                "created_at": _utc("2026-03-05T04:00:00Z"),
            },
            {
                "id": 2,
                "thread_id": 102,
                "document_id": "gd-1",
                "relation": "autosave",
                "created_at": _utc("2026-03-10T04:00:00Z"),
            },
        ],
        "project_document_links": [
            {
                "id": 1,
                "project_id": 10,
                "document_id": "ud-1",
                "document_type": "uploaded",
                "is_enabled": True,
                "attached_at": _utc("2026-03-05T05:00:00Z"),
                "attached_by": USER_ID,
            },
            {
                "id": 2,
                "project_id": 20,
                "document_id": "gd-1",
                "document_type": "generated",
                "is_enabled": False,
                "attached_at": _utc("2026-03-10T05:00:00Z"),
                "attached_by": USER_ID,
            },
        ],
        "extension_proposals": [
            {
                "proposal_id": "proposal-1",
                "account_id": USER_ID,
                "project_id": 10,
                "profile_id": "profile-a",
                "source_thread_id": 101,
                "source_message_id": 202,
                "target_surface_token": "command_bus",
                "scope_token": "project_scoped",
                "status_token": "draft",
                "requested_permissions_json": [
                    {
                        "permission": "command.run",
                        "resource": "command_bus",
                        "reason": "bounded command execution",
                        "metadata": {},
                    }
                ],
                "declared_dependencies_json": [
                    {
                        "name": "httpx",
                        "version_spec": ">=0.28",
                        "source": "pypi",
                        "required": True,
                        "metadata": {},
                    }
                ],
                "rollback_metadata_json": {
                    "strategy": "disable_and_revert",
                    "rollback_ref": "ticket-123",
                    "can_rollback": True,
                    "metadata": {},
                },
                "test_evidence_json": {
                    "status": "passing",
                    "summary": "proposal draft coverage",
                    "artifacts": [
                        "tests/services/test_account_export_extension_proposals.py",
                    ],
                    "metadata": {},
                },
                "manifest_json": {
                    "manifest_version": "extension-proposal-manifest.v1",
                    "target_surface": "command_bus",
                    "scope": "project_scoped",
                    "source_thread_id": 101,
                    "source_message_id": 202,
                    "project_id": 10,
                    "profile_id": "profile-a",
                    "summary": "Generate a bounded tool plugin",
                    "description": "Draft a tool proposal without executing it.",
                    "requested_permissions": [
                        {
                            "permission": "command.run",
                            "resource": "command_bus",
                            "reason": "bounded command execution",
                            "metadata": {},
                        }
                    ],
                    "declared_dependencies": [
                        {
                            "name": "httpx",
                            "version_spec": ">=0.28",
                            "source": "pypi",
                            "required": True,
                            "metadata": {},
                        }
                    ],
                    "rollback_metadata": {
                        "strategy": "disable_and_revert",
                        "rollback_ref": "ticket-123",
                        "can_rollback": True,
                        "metadata": {},
                    },
                    "test_evidence_metadata": {
                        "status": "passing",
                        "summary": "proposal draft coverage",
                        "artifacts": [
                            "tests/services/test_account_export_extension_proposals.py",
                        ],
                        "metadata": {},
                    },
                },
                "created_at": _utc("2026-03-14T00:00:00Z"),
                "updated_at": _utc("2026-03-14T01:00:00Z"),
            }
        ],
        "extension_install_gate_decisions": [],
        "extension_registry_entries": [],
        "extension_install_bindings": [],
        "persona_profiles": [],
        "persona_profile_revisions": [],
        "persona_profile_bindings": [],
    }


def _build_fake_db(rows: dict[str, list[dict[str, object]]]):
    calls: list[str] = []

    def _fetch(user_id: str):
        calls.append(user_id)
        return rows

    return SimpleNamespace(fetch_account_export_bundle_for_user=_fetch), calls


@pytest.fixture
def storage_base_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    base_path = tmp_path / "storage"
    monkeypatch.setenv("STORAGE_BASE_PATH", str(base_path))
    monkeypatch.setenv("STORAGE_URL_PREFIX", "/media")
    _write_blob(base_path, "documents/brief.pdf", b"brief-pdf-bytes")
    _write_blob(base_path, "images/uploaded.png", b"uploaded-image-bytes")
    _write_blob(
        base_path, "generated_images/generated.png", b"generated-image-bytes"
    )
    return base_path


@pytest.fixture
def rows(storage_base_path: Path) -> dict[str, list[dict[str, object]]]:
    return _build_rows()


@pytest.fixture
def fake_db(rows):
    return _build_fake_db(rows)


@pytest.fixture
def app() -> FastAPI:
    application = FastAPI()
    application.include_router(api_exports.router)
    return application


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def _read_archive(payload: bytes) -> zipfile.ZipFile:
    archive = zipfile.ZipFile(io.BytesIO(payload), "r")
    assert archive.testzip() is None
    return archive


def _load_json(archive: zipfile.ZipFile, path: str):
    return json.loads(archive.read(path).decode("utf-8"))


def test_account_export_zip_requires_auth(client: TestClient) -> None:
    response = client.get("/exports/account.zip", headers={"X-API-Key": ""})
    assert response.status_code == 401


def test_account_export_zip_writes_archive_to_temp_file(fake_db) -> None:
    db, _calls = fake_db
    zip_path = build_account_export_zip(
        db,
        SimpleNamespace(id=USER_ID),
    )

    try:
        assert os.path.exists(zip_path)
        with zipfile.ZipFile(zip_path, "r") as archive:
            assert archive.testzip() is None
            names = archive.namelist()
            assert "manifest.json" in names
            for path in EXPECTED_PAYLOAD_FILES:
                assert path in names
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            assert manifest["blob_mode"] == "canonical_bundled"
            assert manifest["compatibility"]["binary_payloads_included"] is True
            assert manifest["binary_complete_families"]
    finally:
        if os.path.exists(zip_path):
            os.unlink(zip_path)


def test_account_export_zip_returns_truthful_manifest(
    client: TestClient,
    fake_db,
    monkeypatch: pytest.MonkeyPatch,
    rows,
) -> None:
    db, calls = fake_db
    monkeypatch.setattr("guardian.core.dependencies.chatlog_db", None)
    monkeypatch.setattr(api_exports, "_resolve_account_export_pgdb", lambda: db)

    response = client.get(
        "/exports/account.zip",
        headers={
            "X-API-Key": os.environ["GUARDIAN_API_KEY"],
            "X-Guardian-Identity": USER_ID,
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"] == (
        f'attachment; filename="{ZIP_FILENAME}"'
    )
    assert calls == [USER_ID]

    archive = _read_archive(response.content)
    names = archive.namelist()
    assert "manifest.json" in names
    for path in EXPECTED_PAYLOAD_FILES:
        assert path in names

    manifest = _load_json(archive, "manifest.json")
    # Schema v3 adds complete Persona Profile recovery state; historical
    # v1/v2 archives remain supported by restore.
    assert manifest["schema_version"] == "account-export.v3"
    assert all("active_profile_revision" in row for row in _load_json(archive, "entities/chat_threads.json"))
    assert manifest["app_version"] == "0.1.0"
    assert manifest["export_kind"] == "full_account"
    assert manifest["user_id"] == USER_ID
    assert manifest["blob_mode"] == "canonical_bundled"
    assert manifest["compatibility"]["restore_mode"] == "metadata_only"
    assert manifest["compatibility"]["binary_payloads_included"] is True
    assert manifest["integrity"]["algorithm"] == "sha256"
    assert (
        "metadata restore is supported"
        in " ".join(manifest["notes"]).lower()
    )

    expected_counts = {name: len(value) for name, value in rows.items()}
    assert manifest["entity_counts"] == expected_counts

    payload_integrity = manifest["integrity"]["payload_files"]
    blob_integrity = manifest["integrity"]["blob_files"]
    all_integrity = manifest["integrity"]["files"]

    assert set(payload_integrity) == set(EXPECTED_PAYLOAD_FILES)
    assert set(all_integrity) == set(payload_integrity) | set(blob_integrity)

    for path in EXPECTED_PAYLOAD_FILES:
        payload_bytes = archive.read(path)
        payload = json.loads(payload_bytes.decode("utf-8"))
        family = path.rsplit("/", 1)[-1].removesuffix(".json")
        assert len(payload) == expected_counts[family]
        assert (
            payload_integrity[path]["sha256"]
            == hashlib.sha256(payload_bytes).hexdigest()
        )
        assert payload_integrity[path]["size_bytes"] == len(payload_bytes)

    bundled_blob_paths = manifest["blob_coverage"]["bundled_blob_paths"]
    assert bundled_blob_paths
    assert len(bundled_blob_paths) == len(set(bundled_blob_paths))
    assert set(blob_integrity) == set(bundled_blob_paths)

    for path in bundled_blob_paths:
        blob_bytes = archive.read(path)
        assert (
            blob_integrity[path]["sha256"]
            == hashlib.sha256(blob_bytes).hexdigest()
        )
        assert blob_integrity[path]["size_bytes"] == len(blob_bytes)

    uploaded_documents = _load_json(archive, "entities/uploaded_documents.json")
    generated_documents = _load_json(
        archive, "entities/generated_documents.json"
    )
    uploaded_images = _load_json(archive, "entities/uploaded_images.json")
    generated_images = _load_json(archive, "entities/generated_images.json")
    media_assets = _load_json(archive, "entities/media_assets.json")

    doc_blob_path = uploaded_documents[0]["export"]["blob"]["bundle_path"]
    media_doc_blob_path = next(
        row["export"]["blob"]["bundle_path"]
        for row in media_assets
        if row["id"] == "asset-doc-1"
    )
    assert doc_blob_path == media_doc_blob_path

    uploaded_image_blob_path = next(
        row["export"]["blob"]["bundle_path"]
        for row in uploaded_images
        if row["id"] == "ui-1"
    )
    media_image_blob_path = next(
        row["export"]["blob"]["bundle_path"]
        for row in media_assets
        if row["id"] == "asset-img-1"
    )
    assert uploaded_image_blob_path == media_image_blob_path

    generated_image_blob_path = generated_images[0]["export"]["blob"][
        "bundle_path"
    ]
    media_generated_blob_path = next(
        row["export"]["blob"]["bundle_path"]
        for row in media_assets
        if row["id"] == "asset-img-2"
    )
    assert generated_image_blob_path == media_generated_blob_path

    unresolved_row = next(
        row for row in uploaded_images if row["id"] == "ui-missing"
    )
    assert unresolved_row["export"]["blob"]["status"] == "unresolved"
    assert unresolved_row["export"]["blob"]["bundle_path"] is None
    assert unresolved_row["export"]["blob"]["missing_reason"]

    assert manifest["blob_coverage"]["missing_families"] == ["uploaded_images"]
    assert "uploaded_images" in manifest["blob_coverage"]["bundled_families"]
    assert manifest["binary_complete_families"] == [
        "generated_documents",
        "generated_images",
        "media_assets",
        "uploaded_documents",
    ]
    assert manifest["blob_coverage"]["unresolved_rows"] == [
        {
            "family": "uploaded_images",
            "row_id": "ui-missing",
            "canonical_blob_id": "asset:asset-img-missing",
            "source_locator": "/media/images/missing.png",
            "reason": "blob could not be resolved from current storage",
        }
    ]


def test_account_export_zip_carries_the_canonical_project_owner(
    client: TestClient,
    fake_db,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The exported Project payload carries the canonical owner.

    The bundle reader supplies ``projects.user_id``; the export must ship it
    rather than dropping it, because the canonical restore reads that owner as
    required persisted state.
    """
    db, _calls = fake_db
    monkeypatch.setattr("guardian.core.dependencies.chatlog_db", None)
    monkeypatch.setattr(api_exports, "_resolve_account_export_pgdb", lambda: db)

    response = client.get(
        "/exports/account.zip",
        headers={
            "X-API-Key": os.environ["GUARDIAN_API_KEY"],
            "X-Guardian-Identity": USER_ID,
        },
    )

    assert response.status_code == 200
    archive = _read_archive(response.content)
    projects = _load_json(archive, "entities/projects.json")

    assert [row["id"] for row in projects] == [10, 20]
    assert all(row["user_id"] == USER_ID for row in projects)


def test_account_export_zip_refuses_a_foreign_owned_project(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A reachable Project owned by another account fails the export.

    Reachability never grants ownership. The export refuses explicitly instead
    of serving an archive that silently omits foreign Project metadata.
    """
    def _foreign(_user_id: str):
        raise RuntimeError("account_export_project_ownership_mismatch")

    db = SimpleNamespace(fetch_account_export_bundle_for_user=_foreign)
    monkeypatch.setattr("guardian.core.dependencies.chatlog_db", None)
    monkeypatch.setattr(api_exports, "_resolve_account_export_pgdb", lambda: db)

    response = client.get(
        "/exports/account.zip",
        headers={
            "X-API-Key": os.environ["GUARDIAN_API_KEY"],
            "X-Guardian-Identity": USER_ID,
        },
    )

    assert response.status_code == 500
    assert response.json()["detail"] == "Failed to build account export"


@pytest.fixture
def ndjson_headers(monkeypatch):
    from guardian.core import auth, session_store

    monkeypatch.setenv("GUARDIAN_AUTH_MODE", "remote")
    monkeypatch.setenv("GUARDIAN_SESSION_SECRET", "synthetic-export-session")
    mapping = {}
    store = SimpleNamespace(verify=mapping.get)
    monkeypatch.setattr(session_store, "get_session_store", lambda: store)

    def headers(subject=USER_ID, purpose=auth.ACCOUNT_SESSION_PURPOSE):
        token, _ = auth.issue_session_token(subject=subject, purpose=purpose)
        mapping[token] = subject
        return {
            "Authorization": f"Bearer {token}",
            "X-Guardian-Identity": "foreign",
        }

    return headers


def _observe_ndjson(app, headers, events):
    """Capture the ASGI completion event, independent of status and row count."""
    async def record(scope, receive, send):
        async def observe(message):
            if message["type"].startswith("http.response."):
                events.append(dict(message))
            await send(message)

        await app(scope, receive, observe)

    return TestClient(record).get("/exports/threads.ndjson", headers=headers)


def _ndjson_bodies(events):
    return [e for e in events if e["type"] == "http.response.body"]


@pytest.mark.parametrize("empty", [True, False])
def test_ndjson_complete_exact_bytes(app, ndjson_headers, empty, monkeypatch):
    rows = [] if empty else [{"id": 1}, '{"id":2}', b'{"id":3}\n', b'{"id":4}\r\n']
    expected = b"" if empty else b'{"id":1}\n{"id":2}\n{"id":3}\n{"id":4}\r\n'
    calls = []

    def fetch(uid):
        calls.append(uid)
        return rows

    monkeypatch.setattr(api_exports, "db", SimpleNamespace(fetch_threads_for_user=fetch))
    events = []
    response = _observe_ndjson(app, ndjson_headers(), events)
    assert calls == [USER_ID]
    assert response.status_code == 200 and response.content == expected
    assert response.headers["content-type"] == "application/x-ndjson"
    assert response.headers["content-disposition"] == 'attachment; filename="threads.ndjson"'
    assert len(response.content.splitlines()) == len(rows)
    bodies = _ndjson_bodies(events)
    assert [e.get("more_body", False) for e in bodies] == [True] * len(rows) + [False]


@pytest.mark.parametrize("position", [0, 1, 2])
@pytest.mark.parametrize("mode", ["encode", "cursor"])
def test_ndjson_aborts_before_false_completion(
    app, ndjson_headers, monkeypatch, position, mode, caplog
):
    visited = []
    closed = []

    def fetch(uid):
        assert uid == USER_ID
        try:
            for index in range(3):
                visited.append(index)
                if index == position:
                    if mode == "cursor":
                        raise OSError("private storage detail")
                    yield {"private record": object()}
                else:
                    yield {"id": index}
        finally:
            closed.append(True)

    monkeypatch.setattr(api_exports, "db", SimpleNamespace(fetch_threads_for_user=fetch))
    events = []
    with pytest.raises(RuntimeError, match="Thread export incomplete") as fault:
        _observe_ndjson(app, ndjson_headers(), events)
    assert visited == list(range(position + 1))
    assert closed == [True]
    assert events[0]["status"] == 200  # Headers precede the first row.
    bodies = _ndjson_bodies(events)
    assert all(e.get("more_body") is True for e in bodies)
    assert [json.loads(e["body"]) for e in bodies] == [{"id": i} for i in range(position)]
    assert "private" not in str(fault.value) + str(events) + caplog.text


@pytest.mark.parametrize("bad", [
    b"\xff", b"", "no-json", "{}\n{}\n", "{}\n\n", "{\n}", "[]", None,
    {"user_id": "foreign"}, '{"user_id":"foreign"}',
])
def test_ndjson_rejects_invalid_or_out_of_scope_rows(app, ndjson_headers, monkeypatch, bad):
    backend = SimpleNamespace(fetch_threads_for_user=lambda uid: [bad, {"id": 2}])
    monkeypatch.setattr(api_exports, "db", backend)
    events = []
    with pytest.raises(RuntimeError, match="Thread export incomplete"):
        _observe_ndjson(app, ndjson_headers(), events)
    assert not _ndjson_bodies(events)


def test_ndjson_auth_precedes_read(client, ndjson_headers, monkeypatch):
    def forbidden(uid):
        pytest.fail("must not fetch without an account session")

    monkeypatch.setattr(api_exports, "db", SimpleNamespace(fetch_threads_for_user=forbidden))
    for headers in ({}, ndjson_headers(purpose="operator_session")):
        assert client.get("/exports/threads.ndjson", headers=headers).status_code == 401


def test_ndjson_postgres_cursor_matches_canonical_account(client, ndjson_headers, monkeypatch):
    import importlib
    import re
    from uuid import uuid4

    import psycopg
    from sqlalchemy.engine import make_url

    marker = os.getenv("CXDET_RUN_ID")
    if not marker:
        pytest.skip("requires disposable CX-DET PostgreSQL")
    url = make_url(os.environ["DATABASE_URL"])
    assert re.fullmatch("[0-9a-f]{12}", marker)
    assert url.host == "127.0.0.1" and url.database == "cxdet_" + marker
    assert url.username == "cxdet" and not url.query
    schema = "export_" + uuid4().hex
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as admin:
        assert admin.execute("SELECT current_database(), current_user").fetchone() == (
            url.database, "cxdet"
        )
        admin.execute(f"CREATE SCHEMA {schema}")
        try:
            admin.execute(f"SET search_path={schema}")
            admin.execute("""
                CREATE TABLE chat_threads (
                    id INTEGER PRIMARY KEY, user_id TEXT NOT NULL, title TEXT, summary TEXT,
                    project_id INTEGER, parent_id INTEGER, archived_at TIMESTAMPTZ,
                    metadata JSONB, active_profile_id TEXT,
                    created_at TIMESTAMPTZ DEFAULT now(), updated_at TIMESTAMPTZ DEFAULT now()
                )
            """)
            admin.execute(
                "INSERT INTO chat_threads(id,user_id,title) VALUES "
                "(1,%s,'one'), (2,'foreign','other'), (3,%s,'three')", (USER_ID, USER_ID)
            )
            # Both the route and the real server-side cursor must resolve the test schema.
            scoped = os.environ["DATABASE_URL"] + f"?options=-csearch_path%3D{schema}"
            monkeypatch.setenv("DATABASE_URL", scoped)
            monkeypatch.setenv("GUARDIAN_DATABASE_URL", scoped)
            monkeypatch.setattr("guardian.core.dependencies.PG_DSN", scoped)
            # Importing guardian_api first binds the SQLite helper to guardian.core.db.
            monkeypatch.setattr(api_exports, "db", importlib.import_module("guardian.core.db"))
            for subject in (USER_ID, "foreign", "empty"):
                canonical = admin.execute(
                    "SELECT id, user_id, title FROM chat_threads WHERE user_id = %s "
                    "ORDER BY updated_at DESC, id DESC", (subject,)
                ).fetchall()
                response = client.get("/exports/threads.ndjson", headers=ndjson_headers(subject))
                assert response.status_code == 200
                rows = [json.loads(line) for line in response.content.splitlines()]
                assert [(r["id"], r["user_id"], r["title"]) for r in rows] == canonical
            monkeypatch.setattr("guardian.core.dependencies.PG_DSN", "postgresql://different")
            assert client.get("/exports/threads.ndjson", headers=ndjson_headers()).status_code == 500
        finally:
            admin.execute(f"DROP SCHEMA {schema} CASCADE")


def test_ndjson_incomplete_body_is_detected_by_http_client(app, ndjson_headers, monkeypatch):
    import socket
    import tempfile
    import threading
    import time

    import httpx
    import uvicorn

    if not hasattr(socket, "AF_UNIX"):
        pytest.skip("requires a local Unix socket")

    rows = [{"id": 1}, {"id": 2}]
    backend = SimpleNamespace(fetch_threads_for_user=lambda uid: rows)
    monkeypatch.setattr(api_exports, "db", backend)
    with tempfile.TemporaryDirectory() as directory:
        address = str(Path(directory) / "http.sock")
        server = uvicorn.Server(uvicorn.Config(
            app, uds=address, log_config=None, access_log=False, lifespan="off", ws="none",
        ))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert server.started
            with httpx.Client(transport=httpx.HTTPTransport(uds=address), trust_env=False) as client:
                url = "http://localhost/exports/threads.ndjson"
                headers = ndjson_headers()
                assert client.get(url, headers=headers).content == b'{"id":1}\n{"id":2}\n'
                rows.append({"id": object()})
                with client.stream("GET", url, headers=headers) as response:
                    assert response.status_code == 200
                    with pytest.raises(httpx.RemoteProtocolError):
                        response.read()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            assert not thread.is_alive()
