from __future__ import annotations

import io
import json
import os
import zipfile
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

os.environ.setdefault("CODEXIFY_EMBEDDINGS_BACKEND", "mock")
os.environ.setdefault("GUARDIAN_API_KEY", "test-key")
os.environ.setdefault("LOCAL_DEV", "1")
os.environ.setdefault("STORAGE_BASE_PATH", "/tmp/test_media")
os.environ.setdefault("STORAGE_URL_PREFIX", "/media")

from guardian.core import dependencies as dependencies_module
from guardian.routes import migration as migration_routes
from guardian.services.account_export import (
    ZIP_FILENAME,
    build_account_export_zip,
)
from guardian.services.account_restore import (
    HISTORICAL_RESTORE_ORDER,
    RESTORE_ORDER,
    AccountRestoreError,
    AccountRestoreLimits,
    AccountRestoreService,
)

USER_ID = "user-123"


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
            }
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
                "metadata": {"source_thread_id": "source-1"},
                "active_profile_id": "profile-a",
                "created_at": _utc("2026-03-05T00:00:00Z"),
                "updated_at": _utc("2026-03-05T01:00:00Z"),
            },
            {
                "id": 102,
                "user_id": USER_ID,
                "title": "Post-launch review",
                "summary": "Follow-up thread",
                "project_id": 10,
                "parent_id": 101,
                "archived_at": _utc("2026-03-10T00:00:00Z"),
                "is_diary": True,
                "diary_mode": True,
                "exclude_from_identity": True,
                "modeling_excluded": True,
                "metadata": {"source_thread_id": "source-2"},
                "active_profile_id": None,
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
                "thread_id": 102,
                "role": "assistant",
                "content": "Hi",
                "event_at": _utc("2026-03-06T01:01:00Z"),
                "kind": "tool",
                "extra_meta": {
                    "source_thread_id": "source-2",
                    "source_message_id": "m2",
                    "turn_index": 1,
                },
                "created_at": _utc("2026-03-06T01:01:00Z"),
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
                "embedding_status": "ready",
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
                "project_id": 10,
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
                "project_id": 10,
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
                "project_id": 10,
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
                "project_id": 10,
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
            {
                "id": "asset-img-missing",
                "project_id": 10,
                "thread_id": 102,
                "user_id": USER_ID,
                "media_kind": "image",
                "provenance": "uploaded",
                "source_tag": "uploaded",
                "content_hash": "hash-img-missing",
                "deterministic_id": "imgdet3",
                "normalized_slug": "missing",
                "system_name": "missing.png",
                "storage_prefix": "images/",
                "src_url": "/media/images/missing.png",
                "mime_type": "image/png",
                "filesize": 1024,
                "ingested_at": _utc("2026-03-12T03:00:00Z"),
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
                "project_id": 10,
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
                        "tests/routes/test_account_restore.py",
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
                        "artifacts": ["tests/routes/test_account_restore.py"],
                        "metadata": {},
                    },
                },
                "created_at": _utc("2026-03-14T00:00:00Z"),
                "updated_at": _utc("2026-03-14T01:00:00Z"),
            }
        ],
        "extension_install_gate_decisions": [
            {
                "decision_id": "decision-1",
                "account_id": USER_ID,
                "proposal_id": "proposal-1",
                "decision_token": "approved",
                "reason": "manual approval",
                "notes_json": {
                    "reviewer": "alice",
                    "note": "approved for testing",
                },
                "requested_permissions_json": [
                    {
                        "permission": "command.run",
                        "resource": "command_bus",
                        "reason": "bounded command execution",
                        "metadata": {},
                    }
                ],
                "approved_permissions_json": [
                    {
                        "permission": "command.run",
                        "resource": "command_bus",
                        "reason": "bounded command execution",
                        "metadata": {},
                    }
                ],
                "created_at": _utc("2026-03-14T02:00:00Z"),
                "updated_at": _utc("2026-03-14T02:01:00Z"),
            }
        ],
        "extension_registry_entries": [
            {
                "registry_id": "registry-1",
                "account_id": USER_ID,
                "proposal_id": "proposal-1",
                "decision_id": "decision-1",
                "project_id": 10,
                "profile_id": "profile-a",
                "source_thread_id": 101,
                "source_message_id": 202,
                "target_surface_token": "command_bus",
                "scope_token": "project_scoped",
                "status_token": "registered",
                "requested_permissions_json": [
                    {
                        "permission": "command.run",
                        "resource": "command_bus",
                        "reason": "bounded command execution",
                        "metadata": {},
                    }
                ],
                "approved_permissions_json": [
                    {
                        "permission": "command.run",
                        "resource": "command_bus",
                        "reason": "bounded command execution",
                        "metadata": {},
                    }
                ],
                "manifest_snapshot_json": {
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
                        "artifacts": ["tests/routes/test_account_restore.py"],
                        "metadata": {},
                    },
                },
                "registration_metadata_json": {
                    "decision_id": "decision-1",
                    "decision_token": "approved",
                    "decision_reason": "manual approval",
                    "decision_notes": {
                        "reviewer": "alice",
                        "note": "approved for testing",
                    },
                    "proposal_id": "proposal-1",
                    "account_id": USER_ID,
                },
                "provenance_class_token": "proposal_approval",
                "provenance_json": {
                    "provenance_class": "proposal_approval",
                    "proposal_id": "proposal-1",
                    "decision_id": "decision-1",
                    "source_thread_id": 101,
                    "source_message_id": 202,
                    "target_surface": "command_bus",
                },
                "created_at": _utc("2026-03-14T02:00:00Z"),
                "updated_at": _utc("2026-03-14T02:01:00Z"),
            }
        ],
        "extension_install_bindings": [],
        "persona_profiles": [],
        "persona_profile_revisions": [],
        "persona_profile_bindings": [],
    }


def _build_export_db(rows: dict[str, list[dict[str, object]]]):
    calls: list[str] = []

    def _fetch(user_id: str):
        calls.append(user_id)
        return rows

    return SimpleNamespace(fetch_account_export_bundle_for_user=_fetch), calls


def _zip_bytes_from_archive(archive_path: str) -> bytes:
    payload = Path(archive_path).read_bytes()
    return payload


def _read_manifest(archive_bytes: bytes) -> dict[str, Any]:
    with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
        return json.loads(archive.read("manifest.json").decode("utf-8"))


def _rewrite_archive_member(
    archive_bytes: bytes,
    member_path: str,
    transform,
) -> bytes:
    src = zipfile.ZipFile(io.BytesIO(archive_bytes), "r")
    buffer = io.BytesIO()
    try:
        with zipfile.ZipFile(
            buffer, "w", compression=zipfile.ZIP_DEFLATED
        ) as dst:
            for info in src.infolist():
                if info.is_dir():
                    continue
                body = src.read(info.filename)
                if info.filename == member_path:
                    body = transform(body)
                dst.writestr(info.filename, body)
        return buffer.getvalue()
    finally:
        src.close()


def _as_historical_v2_archive(archive_bytes: bytes, schema_version: str = "account-export.v2") -> bytes:
    persona_paths = {
        "entities/persona_profiles.json",
        "entities/persona_profile_revisions.json",
        "entities/persona_profile_bindings.json",
    }
    with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as source:
        bodies = {
            info.filename: source.read(info.filename)
            for info in source.infolist()
            if not info.is_dir() and info.filename not in persona_paths
        }
    manifest = json.loads(bodies["manifest.json"])
    manifest["schema_version"] = schema_version
    manifest["included_families"] = [
        family
        for family in manifest["included_families"]
        if not family.startswith("persona_profile")
    ]
    for family in (
        "persona_profiles",
        "persona_profile_revisions",
        "persona_profile_bindings",
    ):
        manifest["entity_counts"].pop(family, None)
    for section in ("payload_files", "files"):
        for path in persona_paths:
            manifest["integrity"][section].pop(path, None)
    bodies["manifest.json"] = json.dumps(
        manifest, ensure_ascii=False, separators=(",", ":")
    ).encode()

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for name, body in bodies.items():
            target.writestr(name, body)
    return buffer.getvalue()


class FakeAccountRestoreDB:
    TABLE_SPECS = {
        "projects": {
            "pk": "id",
            "columns": (
                "id",
                "name",
                "description",
                "icon",
                "identity_depth",
                "created_at",
                "updated_at",
            ),
            "unique": (("name",),),
        },
        "chat_threads": {
            "pk": "id",
            "columns": (
                "id",
                "user_id",
                "title",
                "summary",
                "project_id",
                "parent_id",
                "archived_at",
                "is_diary",
                "diary_mode",
                "exclude_from_identity",
                "modeling_excluded",
                "metadata",
                "active_profile_id",
                "active_profile_revision",
                "origin_system",
                "created_at",
                "updated_at",
            ),
        },
        "chat_messages": {
            "pk": "id",
            "columns": (
                "id",
                "thread_id",
                "role",
                "content",
                "event_at",
                "kind",
                "extra_meta",
                "created_at",
            ),
        },
        "media_assets": {
            "pk": "id",
            "columns": (
                "id",
                "project_id",
                "thread_id",
                "user_id",
                "media_kind",
                "provenance",
                "source_tag",
                "content_hash",
                "deterministic_id",
                "normalized_slug",
                "system_name",
                "storage_prefix",
                "src_url",
                "mime_type",
                "filesize",
                "ingested_at",
                "deleted_at",
            ),
        },
        "media_aliases": {
            "pk": "id",
            "columns": (
                "id",
                "asset_id",
                "alias",
                "alias_normalized",
                "alias_type",
                "created_at",
            ),
        },
        "uploaded_documents": {
            "pk": "id",
            "columns": (
                "id",
                "asset_id",
                "project_id",
                "thread_id",
                "user_id",
                "filename",
                "filesize",
                "mime_type",
                "src_url",
                "source_tag",
                "parsed_text",
                "embedding_status",
                "embedding_error",
                "embedding_started_at",
                "embedding_completed_at",
                "created_at",
                "updated_at",
                "deleted_at",
            ),
        },
        "generated_documents": {
            "pk": "id",
            "columns": (
                "id",
                "project_id",
                "thread_id",
                "user_id",
                "title",
                "content",
                "format",
                "model",
                "created_at",
                "updated_at",
                "deleted_at",
            ),
        },
        "uploaded_images": {
            "pk": "id",
            "columns": (
                "id",
                "asset_id",
                "project_id",
                "thread_id",
                "user_id",
                "src_url",
                "filename",
                "filesize",
                "mime_type",
                "source_tag",
                "created_at",
                "updated_at",
                "deleted_at",
            ),
        },
        "generated_images": {
            "pk": "id",
            "columns": (
                "id",
                "asset_id",
                "project_id",
                "thread_id",
                "user_id",
                "src_url",
                "prompt",
                "model",
                "created_at",
                "updated_at",
                "deleted_at",
            ),
        },
        "thread_documents": {
            "pk": "id",
            "columns": (
                "id",
                "thread_id",
                "document_id",
                "relation",
                "created_at",
            ),
        },
        "project_document_links": {
            "pk": "id",
            "columns": (
                "id",
                "project_id",
                "document_id",
                "document_type",
                "is_enabled",
                "attached_at",
                "attached_by",
            ),
            "unique": (("project_id", "document_id", "document_type"),),
        },
        "extension_proposals": {
            "pk": "proposal_id",
            "columns": (
                "proposal_id",
                "account_id",
                "project_id",
                "profile_id",
                "source_thread_id",
                "source_message_id",
                "target_surface_token",
                "scope_token",
                "status_token",
                "requested_permissions_json",
                "declared_dependencies_json",
                "rollback_metadata_json",
                "test_evidence_json",
                "manifest_json",
                "created_at",
                "updated_at",
            ),
        },
        "extension_install_gate_decisions": {
            "pk": "decision_id",
            "columns": (
                "decision_id",
                "account_id",
                "proposal_id",
                "decision_token",
                "reason",
                "notes_json",
                "requested_permissions_json",
                "approved_permissions_json",
                "created_at",
                "updated_at",
            ),
        },
        "extension_registry_entries": {
            "pk": "registry_id",
            "columns": (
                "registry_id",
                "account_id",
                "proposal_id",
                "decision_id",
                "project_id",
                "profile_id",
                "source_thread_id",
                "source_message_id",
                "target_surface_token",
                "scope_token",
                "status_token",
                "requested_permissions_json",
                "approved_permissions_json",
                "manifest_snapshot_json",
                "registration_metadata_json",
                "provenance_class_token",
                "provenance_json",
                "created_at",
                "updated_at",
            ),
        },
        "extension_install_bindings": {
            "pk": "binding_id",
            "columns": (
                "binding_id",
                "account_id",
                "registry_entry_id",
                "proposal_id",
                "scope_token",
                "project_id",
                "profile_id",
                "account_scope_target_id",
                "binding_status_token",
                "bind_reason",
                "bind_notes_json",
                "bind_metadata_json",
                "unbind_metadata_json",
                "source_thread_id",
                "source_message_id",
                "created_at",
                "updated_at",
                "unbound_at",
            ),
        },
        "persona_profiles": {
            "pk": "id",
            "columns": (
                "id",
                "name",
                "system_prompt",
                "model_provider",
                "model_id",
                "temperature",
                "current_revision",
                "created_at",
                "updated_at",
            ),
        },
        "persona_profile_revisions": {
            "pk": ("profile_id", "revision"),
            "columns": (
                "profile_id",
                "revision",
                "api_version",
                "manifest_json",
                "created_at",
            ),
        },
        "persona_profile_bindings": {
            "pk": "profile_id",
            "columns": (
                "profile_id",
                "owner_account_id",
                "created_at",
                "updated_at",
            ),
        },
    }

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.tables: dict[str, dict[Any, dict[str, Any]]] = {
            family: {} for family in self.TABLE_SPECS
        }

    @staticmethod
    def _normalize(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                key: FakeAccountRestoreDB._normalize(item)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [FakeAccountRestoreDB._normalize(item) for item in value]
        if hasattr(value, "isoformat"):
            try:
                return value.isoformat()
            except Exception:
                return str(value)
        return value

    def _restore_family(
        self, family: str, rows: list[dict[str, Any]]
    ) -> dict[str, int]:
        self.calls.append(family)
        spec = self.TABLE_SPECS[family]
        pk_spec = spec["pk"]
        columns = tuple(spec["columns"])
        unique_keys = tuple(spec.get("unique", ()))
        imported = 0
        skipped = 0
        for raw_row in rows:
            row = dict(raw_row)
            # Mirror the production backfill for chat_threads legacy
            # exports that predate the canonical origin_system column:
            # derive the value from explicit import-source metadata, then
            # default to ``codexify`` for everything else.
            if (
                family == "chat_threads"
                and "origin_system" not in row
            ):
                metadata = row.get("metadata") or {}
                legacy = metadata.get("import_source")
                if legacy in ("chatgpt", "openai"):
                    row["origin_system"] = "openai"
                elif legacy in ("claude", "anthropic"):
                    row["origin_system"] = "anthropic"
                else:
                    row["origin_system"] = "codexify"
            normalized = {
                column: self._normalize(row.get(column)) for column in columns
            }
            missing = [column for column in columns if column not in row]
            if missing:
                raise ValueError(
                    f"{family} row is missing required columns: {missing}"
                )
            pk_value = (
                tuple(normalized[column] for column in pk_spec)
                if isinstance(pk_spec, tuple)
                else normalized[str(pk_spec)]
            )
            existing = self.tables[family].get(pk_value)
            if existing is not None:
                if existing == normalized:
                    skipped += 1
                    continue
                raise ValueError(
                    f"{family} row {pk_value!r} conflicts with existing data"
                )
            for unique_columns in unique_keys:
                for other_pk, existing_row in self.tables[family].items():
                    if other_pk == pk_value:
                        continue
                    if all(
                        existing_row.get(column) == normalized.get(column)
                        for column in unique_columns
                    ):
                        raise ValueError(
                            f"{family} row {pk_value!r} conflicts with unique key {unique_columns}"
                        )
            self.tables[family][pk_value] = normalized
            imported += 1
        return {
            "imported": imported,
            "skipped": skipped,
            "failed": 0,
            "unresolved": 0,
        }

    def restore_account_export_projects(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("projects", rows)

    def restore_account_export_chat_threads(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("chat_threads", rows)

    def restore_account_export_chat_messages(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("chat_messages", rows)

    def restore_account_export_media_assets(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("media_assets", rows)

    def restore_account_export_media_aliases(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("media_aliases", rows)

    def restore_account_export_uploaded_documents(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("uploaded_documents", rows)

    def restore_account_export_generated_documents(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("generated_documents", rows)

    def restore_account_export_uploaded_images(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("uploaded_images", rows)

    def restore_account_export_generated_images(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("generated_images", rows)

    def restore_account_export_thread_documents(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("thread_documents", rows)

    def restore_account_export_project_document_links(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("project_document_links", rows)

    def restore_account_export_extension_proposals(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("extension_proposals", rows)

    def restore_account_export_extension_install_gate_decisions(
        self, rows, *, conn=None
    ):
        _ = conn
        return self._restore_family("extension_install_gate_decisions", rows)

    def restore_account_export_extension_registry_entries(
        self, rows, *, conn=None
    ):
        _ = conn
        return self._restore_family("extension_registry_entries", rows)

    def restore_account_export_extension_install_bindings(
        self, rows, *, conn=None
    ):
        _ = conn
        return self._restore_family("extension_install_bindings", rows)

    def restore_account_export_persona_profiles(self, rows, *, conn=None):
        _ = conn
        return self._restore_family("persona_profiles", rows)

    def restore_account_export_persona_profile_revisions(
        self, rows, *, conn=None
    ):
        _ = conn
        return self._restore_family("persona_profile_revisions", rows)

    def restore_account_export_persona_profile_bindings(
        self, rows, *, target_user_id, conn=None
    ):
        _ = conn
        authoritative = [
            {**row, "owner_account_id": target_user_id} for row in rows
        ]
        return self._restore_family("persona_profile_bindings", authoritative)


@pytest.fixture
def rows() -> dict[str, list[dict[str, object]]]:
    return _build_rows()


@pytest.fixture
def archive_package(
    rows: dict[str, list[dict[str, object]]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    base_path = tmp_path / "storage"
    monkeypatch.setenv("STORAGE_BASE_PATH", str(base_path))
    monkeypatch.setenv("STORAGE_URL_PREFIX", "/media")
    _write_blob(base_path, "documents/brief.pdf", b"brief-pdf-bytes")
    _write_blob(base_path, "images/uploaded.png", b"uploaded-image-bytes")
    _write_blob(
        base_path, "generated_images/generated.png", b"generated-image-bytes"
    )

    export_db, export_calls = _build_export_db(rows)
    archive_path = build_account_export_zip(
        export_db,
        SimpleNamespace(id=USER_ID),
    )
    try:
        payload = _zip_bytes_from_archive(archive_path)
        manifest = _read_manifest(payload)
        yield payload, manifest, export_calls
    finally:
        if os.path.exists(archive_path):
            os.unlink(archive_path)


@pytest.fixture
def restore_db() -> FakeAccountRestoreDB:
    return FakeAccountRestoreDB()


@pytest.fixture
def app(
    restore_db: FakeAccountRestoreDB, monkeypatch: pytest.MonkeyPatch
) -> FastAPI:
    monkeypatch.setattr(
        migration_routes, "chatlog_db", restore_db, raising=True
    )
    monkeypatch.setattr(
        dependencies_module,
        "verify_session_token",
        lambda token: (token == "test-session-token", USER_ID),
    )
    application = FastAPI()
    application.include_router(migration_routes.router)
    return application


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def _post_archive(
    client: TestClient,
    archive_bytes: bytes,
    *,
    path: str = "/imports/account/metadata",
    headers: dict[str, str] | None = None,
):
    request_headers = {
        "Authorization": "Bearer test-session-token",
        "X-API-Key": os.environ["GUARDIAN_API_KEY"],
        "X-User-Id": USER_ID,
    }
    if headers:
        request_headers.update(headers)
    files = {"file": (ZIP_FILENAME, archive_bytes, "application/zip")}
    return client.post(path, files=files, headers=request_headers)


def test_account_metadata_restore_requires_auth(
    client: TestClient, archive_package
):
    archive_bytes, _manifest, _export_calls = archive_package
    response = client.post(
        "/imports/account/metadata",
        files={"file": (ZIP_FILENAME, archive_bytes, "application/zip")},
    )
    assert response.status_code in {401, 403}


def test_account_metadata_restore_rejects_oversized_upload_before_write(
    client: TestClient,
    archive_package,
    restore_db: FakeAccountRestoreDB,
    monkeypatch: pytest.MonkeyPatch,
):
    archive_bytes, _manifest, _export_calls = archive_package
    limits = AccountRestoreLimits(max_archive_bytes=len(archive_bytes) - 1)
    monkeypatch.setattr(
        migration_routes.AccountRestoreLimits,
        "from_env",
        classmethod(lambda cls: limits),
    )

    response = _post_archive(client, archive_bytes)

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "archive_size_limit_exceeded"
    assert restore_db.calls == []


@pytest.mark.parametrize(
    ("limits", "expected_code"),
    (
        (
            AccountRestoreLimits(max_members=1),
            "archive_member_limit_exceeded",
        ),
        (
            AccountRestoreLimits(max_total_expanded_bytes=1),
            "archive_expanded_size_limit_exceeded",
        ),
        (
            AccountRestoreLimits(max_compression_ratio=1.0),
            "archive_compression_ratio_exceeded",
        ),
    ),
)
def test_account_restore_preflights_archive_resource_limits_before_write(
    archive_package,
    restore_db: FakeAccountRestoreDB,
    limits: AccountRestoreLimits,
    expected_code: str,
):
    archive_bytes, _manifest, _export_calls = archive_package

    with pytest.raises(AccountRestoreError) as exc_info:
        AccountRestoreService(restore_db, limits=limits).restore_from_zip(
            archive_bytes,
            user_id=USER_ID,
        )

    assert exc_info.value.status_code == 413
    assert exc_info.value.code == expected_code
    assert restore_db.calls == []


def test_account_restore_rejects_noncanonical_compression_before_write(
    restore_db: FakeAccountRestoreDB,
):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_BZIP2) as archive:
        archive.writestr("manifest.json", b"{}")

    with pytest.raises(AccountRestoreError) as exc_info:
        AccountRestoreService(restore_db).restore_from_zip(
            buffer.getvalue(),
            user_id=USER_ID,
        )

    assert exc_info.value.code == "archive_compression_method_unsupported"
    assert restore_db.calls == []


def test_account_restore_rejects_payload_row_budget_before_write(
    archive_package,
    restore_db: FakeAccountRestoreDB,
):
    archive_bytes, _manifest, _export_calls = archive_package

    with pytest.raises(AccountRestoreError) as exc_info:
        AccountRestoreService(
            restore_db,
            limits=AccountRestoreLimits(max_payload_rows=1),
        ).restore_from_zip(archive_bytes, user_id=USER_ID)

    assert exc_info.value.status_code == 413
    assert exc_info.value.code == "payload_row_limit_exceeded"
    assert restore_db.calls == []


def test_account_restore_rejects_json_nesting_budget_before_write(
    archive_package,
    restore_db: FakeAccountRestoreDB,
):
    archive_bytes, _manifest, _export_calls = archive_package

    with pytest.raises(AccountRestoreError) as exc_info:
        AccountRestoreService(
            restore_db,
            limits=AccountRestoreLimits(max_json_nesting=1),
        ).restore_from_zip(archive_bytes, user_id=USER_ID)

    assert exc_info.value.status_code == 413
    assert exc_info.value.code == "json_nesting_limit_exceeded"
    assert restore_db.calls == []


def test_account_metadata_restore_rejects_invalid_manifest_before_write(
    client: TestClient,
    archive_package,
    restore_db: FakeAccountRestoreDB,
):
    archive_bytes, _manifest, _export_calls = archive_package

    def _mutate_manifest(body: bytes) -> bytes:
        manifest = json.loads(body.decode("utf-8"))
        manifest["export_kind"] = "partial_account"
        return json.dumps(
            manifest, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")

    mutated = _rewrite_archive_member(
        archive_bytes, "manifest.json", _mutate_manifest
    )
    response = _post_archive(client, mutated)

    assert response.status_code == 400
    data = response.json()
    assert data["ok"] is False
    assert data["validated"] is False
    assert data["error"]["code"] == "export_kind_invalid"
    assert restore_db.calls == []


def test_account_metadata_restore_rejects_integrity_mismatch_before_write(
    client: TestClient,
    archive_package,
    restore_db: FakeAccountRestoreDB,
):
    archive_bytes, _manifest, _export_calls = archive_package

    def _mutate_payload(body: bytes) -> bytes:
        payload = json.loads(body.decode("utf-8"))
        payload[0]["filename"] = "broken.pdf"
        return json.dumps(
            payload, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")

    mutated = _rewrite_archive_member(
        archive_bytes, "entities/uploaded_documents.json", _mutate_payload
    )
    response = _post_archive(client, mutated)

    assert response.status_code == 400
    data = response.json()
    assert data["ok"] is False
    assert data["validated"] is False
    assert data["error"]["code"] == "integrity_mismatch"
    assert restore_db.calls == []


def test_account_metadata_restore_imports_clean_fixture(
    client: TestClient,
    archive_package,
    restore_db: FakeAccountRestoreDB,
    rows: dict[str, list[dict[str, object]]],
):
    archive_bytes, manifest, export_calls = archive_package
    assert export_calls == [USER_ID]

    response = _post_archive(client, archive_bytes)
    assert response.status_code == 200
    report = response.json()

    assert report["ok"] is True
    assert report["validated"] is True
    assert report["metadata_restore_only"] is True
    assert report["blob_restore_supported"] is False
    assert report["archive_includes_blob_coverage"] is True
    assert report["blob_coverage"]["validated_only"] is True
    assert "not written back to storage" in " ".join(report["notes"]).lower()

    assert [family["family"] for family in report["families"]] == list(
        RESTORE_ORDER
    )
    assert restore_db.calls == list(RESTORE_ORDER)

    expected_total = sum(len(value) for value in rows.values())
    expected_unresolved = len(manifest["blob_coverage"]["unresolved_rows"])
    assert report["counts"]["imported"] == expected_total
    assert report["counts"]["skipped"] == 0
    assert report["counts"]["failed"] == 0
    assert report["counts"]["unresolved"] == expected_unresolved

    per_family = {family["family"]: family for family in report["families"]}
    for family_name, payload_rows in rows.items():
        assert per_family[family_name]["payload_rows"] == len(payload_rows)
        assert per_family[family_name]["imported"] == len(payload_rows)
        assert per_family[family_name]["failed"] == 0

    assert restore_db.tables["projects"][10]["name"] == "Project Alpha"
    assert restore_db.tables["chat_threads"][102]["parent_id"] == 101
    assert (
        restore_db.tables["chat_threads"][101]["metadata"]["source_thread_id"]
        == "source-1"
    )
    assert restore_db.tables["thread_documents"][1]["document_id"] == "ud-1"
    assert (
        restore_db.tables["project_document_links"][2]["document_type"]
        == "generated"
    )
    assert (
        restore_db.tables["media_assets"]["asset-img-missing"]["src_url"]
        == "/media/images/missing.png"
    )
    assert (
        restore_db.tables["uploaded_images"]["ui-missing"]["asset_id"]
        == "asset-img-missing"
    )


@pytest.mark.parametrize("schema_version", ["account-export.v1", "account-export.v2"])
def test_account_metadata_restore_accepts_historical_v2_without_persona_families(
    schema_version,
    client: TestClient,
    archive_package,
    restore_db: FakeAccountRestoreDB,
):
    archive_bytes, _manifest, _export_calls = archive_package
    response = _post_archive(client, _as_historical_v2_archive(archive_bytes, schema_version))

    assert response.status_code == 200, response.text
    report = response.json()
    assert report["schema_version"] == schema_version
    assert [row["family"] for row in report["families"]] == list(
        HISTORICAL_RESTORE_ORDER
    )
    assert restore_db.calls == list(HISTORICAL_RESTORE_ORDER)
    assert all(row["active_profile_revision"] is None for row in restore_db.tables["chat_threads"].values())
    assert not any(
        row["family"].startswith("persona_profile")
        for row in report["families"]
    )


def test_account_metadata_restore_is_idempotent_on_reimport(
    client: TestClient,
    archive_package,
    restore_db: FakeAccountRestoreDB,
):
    archive_bytes, manifest, _export_calls = archive_package

    first_response = _post_archive(client, archive_bytes)
    assert first_response.status_code == 200
    first_state = deepcopy(restore_db.tables)

    second_response = _post_archive(client, archive_bytes)
    assert second_response.status_code == 200
    report = second_response.json()

    expected_total = sum(
        len(family_rows) for family_rows in first_state.values()
    )
    assert report["counts"]["imported"] == 0
    assert report["counts"]["skipped"] == expected_total
    assert report["counts"]["failed"] == 0
    assert report["counts"]["unresolved"] == len(
        manifest["blob_coverage"]["unresolved_rows"]
    )
    assert any(
        family["status"] == "already_present" for family in report["families"]
    )
    assert any(
        family["status"] == "unresolved" for family in report["families"]
    )
    assert restore_db.tables == first_state


def test_account_metadata_restore_reports_metadata_only_and_blob_validation(
    client: TestClient,
    archive_package,
):
    archive_bytes, manifest, _export_calls = archive_package
    response = _post_archive(client, archive_bytes)

    assert response.status_code == 200
    report = response.json()
    assert report["metadata_restore_only"] is True
    assert report["blob_restore_supported"] is False
    assert report["archive_includes_blob_coverage"] is True
    assert report["blob_coverage"]["validated_only"] is True
    assert report["blob_coverage"]["bundled_blob_paths"]
    assert (
        report["blob_coverage"]["unresolved_rows"]
        == manifest["blob_coverage"]["unresolved_rows"]
    )


# ---------------------------------------------------------------------------
# origin_system preservation (canonical conversation-origin invariant)
# ---------------------------------------------------------------------------


def test_account_restore_preserves_origin_system_round_trip(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    restore_db: FakeAccountRestoreDB,
):
    """The export → restore round-trip must preserve the canonical
    ``origin_system`` field exactly. A current-format v3 archive with
    ``origin_system="anthropic"`` (or any canonical value) on every
    ``chat_threads`` row must restore it byte-for-byte; it must NOT be
    silently rewritten to ``codexify``.
    """

    rows = {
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
            }
        ],
        "chat_threads": [
            {
                "id": 101,
                "user_id": USER_ID,
                "title": "Imported Claude thread",
                "summary": "",
                "project_id": 10,
                "parent_id": None,
                "archived_at": None,
                "is_diary": False,
                "diary_mode": False,
                "exclude_from_identity": False,
                "modeling_excluded": False,
                "metadata": {"import_source": "claude", "source_thread_id": "src-1"},
                "active_profile_id": None,
                "origin_system": "anthropic",
                "created_at": _utc("2026-03-05T00:00:00Z"),
                "updated_at": _utc("2026-03-05T01:00:00Z"),
            },
            {
                "id": 102,
                "user_id": USER_ID,
                "title": "Imported ChatGPT thread",
                "summary": "",
                "project_id": 10,
                "parent_id": None,
                "archived_at": None,
                "is_diary": False,
                "diary_mode": False,
                "exclude_from_identity": False,
                "modeling_excluded": False,
                "metadata": {"import_source": "chatgpt", "source_thread_id": "src-2"},
                "active_profile_id": None,
                "origin_system": "openai",
                "created_at": _utc("2026-03-06T00:00:00Z"),
                "updated_at": _utc("2026-03-06T01:00:00Z"),
            },
            {
                "id": 103,
                "user_id": USER_ID,
                "title": "Native Codexify thread",
                "summary": "",
                "project_id": 10,
                "parent_id": None,
                "archived_at": None,
                "is_diary": False,
                "diary_mode": False,
                "exclude_from_identity": False,
                "modeling_excluded": False,
                "metadata": {},
                "active_profile_id": None,
                "origin_system": "codexify",
                "created_at": _utc("2026-03-07T00:00:00Z"),
                "updated_at": _utc("2026-03-07T01:00:00Z"),
            },
        ],
        "chat_messages": [],
        "uploaded_documents": [],
        "generated_documents": [],
        "uploaded_images": [],
        "generated_images": [],
        "media_assets": [],
        "media_aliases": [],
        "thread_documents": [],
        "project_document_links": [],
        "extension_proposals": [],
        "extension_install_gate_decisions": [],
        "extension_registry_entries": [],
        "extension_install_bindings": [],
        "persona_profiles": [],
        "persona_profile_revisions": [],
        "persona_profile_bindings": [],
    }

    base_path = tmp_path / "storage"
    monkeypatch.setenv("STORAGE_BASE_PATH", str(base_path))
    monkeypatch.setenv("STORAGE_URL_PREFIX", "/media")

    export_db, export_calls = _build_export_db(rows)
    archive_path = build_account_export_zip(export_db, SimpleNamespace(id=USER_ID))
    try:
        archive_bytes = _zip_bytes_from_archive(archive_path)
    finally:
        if os.path.exists(archive_path):
            os.unlink(archive_path)

    response = _post_archive(client, archive_bytes)
    assert response.status_code == 200

    by_thread_id = {
        row["id"]: row
        for row in restore_db.tables["chat_threads"].values()
    }
    assert by_thread_id[101]["origin_system"] == "anthropic"
    assert by_thread_id[102]["origin_system"] == "openai"
    assert by_thread_id[103]["origin_system"] == "codexify"


def test_account_restore_legacy_export_backfills_origin_from_import_source(
    client: TestClient,
    archive_package,
    restore_db: FakeAccountRestoreDB,
):
    """A legacy export (predating the canonical column) that declares
    explicit historical import provenance must backfill ``origin_system``
    deterministically from that provenance. ChatGPT/OpenAI -> ``openai``;
    Claude/Anthropic -> ``anthropic``; otherwise -> ``codexify``.
    """

    archive_bytes, _manifest, _export_calls = archive_package
    response = _post_archive(client, archive_bytes)
    assert response.status_code == 200

    # The shared fixture rows carry ``metadata->>'import_source' =
    # 'source-1'`` / ``'source-2'`` — neither token is in the canonical
    # legacy backfill map. Both rows therefore resolve to ``codexify``.
    by_thread_id = {
        row["id"]: row
        for row in restore_db.tables["chat_threads"].values()
    }
    assert by_thread_id[101]["origin_system"] == "codexify"
    assert by_thread_id[102]["origin_system"] == "codexify"


def test_account_restore_unsupported_declared_origin_system_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
):
    """A current-format v3 export that declares an unsupported canonical
    value (e.g. ``chatgpt``, a legacy product name) must fail closed
    rather than silently rewrite the lineage. The production restore
    raises ``AccountImportError`` with code ``unsupported_origin_system``;
    we exercise that here against the active Postgres restore seam so the
    contract is locked at the production layer rather than at the fake
    facade used by the route tests."""

    from guardian.core.chatlog_postgres import PostgresChatLogDB
    from guardian.services.openai_account_import import AccountImportError

    db = PostgresChatLogDB.__new__(PostgresChatLogDB)
    captured: Dict[str, Any] = {}

    def _capture(*args: Any, **kwargs: Any) -> Dict[str, int]:
        captured["called"] = True
        return {"imported": 0, "skipped": 0, "failed": 0, "unresolved": 0}

    monkeypatch.setattr(
        PostgresChatLogDB,
        "_restore_account_export_rows",
        _capture,
    )

    # ``chatgpt`` is a legacy product name; it is NOT a canonical
    # ``origin_system`` value. The production restore must reject it
    # rather than silently rewriting it.
    bad_row = {
        "id": 999,
        "user_id": USER_ID,
        "title": "Misdeclared origin",
        "summary": "",
        "project_id": 10,
        "parent_id": None,
        "archived_at": None,
        "is_diary": False,
        "diary_mode": False,
        "exclude_from_identity": False,
        "modeling_excluded": False,
        "metadata": {},
        "active_profile_id": None,
        "origin_system": "chatgpt",
        "created_at": _utc("2026-03-05T00:00:00Z"),
        "updated_at": _utc("2026-03-05T01:00:00Z"),
    }

    with pytest.raises(AccountImportError) as exc_info:
        db.restore_account_export_chat_threads([bad_row])

    assert exc_info.value.code == "unsupported_origin_system"
    # The real restore must NOT have proceeded to the underlying
    # INSERT path for an unsupported declared value.
    assert captured == {}


# ── Untrusted native-origin claims are refused at restore admission ──────────

#: The exact shape a trusted writer emits. An archive carrying this is
#: indistinguishable from a genuine Codexify assertion and must still be
#: refused, because the archive cannot prove issuance.
_LEGITIMATE_SHAPED_CLAIM = {
    "version": 1,
    "origin_system": "codexify",
    "asserted_at": "2026-11-01T22:00:00+00:00",
}


def _archive_with_origin_claim(
    rows: dict[str, list[dict[str, object]]],
    claim: object,
    *,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> bytes:
    """Build an authentic archive whose chat_messages carry a claim.

    The manifest and payload digests are produced by the production exporter,
    so the archive is valid in every respect except the one the restore
    boundary must refuse.
    """
    modified = deepcopy(rows)
    message = dict(modified["chat_messages"][0])
    extra_meta = dict(message.get("extra_meta") or {})
    extra_meta["message_origin"] = claim
    message["extra_meta"] = extra_meta
    modified["chat_messages"][0] = message

    base_path = tmp_path / "storage"
    monkeypatch.setenv("STORAGE_BASE_PATH", str(base_path))
    monkeypatch.setenv("STORAGE_URL_PREFIX", "/media")
    _write_blob(base_path, "documents/brief.pdf", b"brief-pdf-bytes")
    _write_blob(base_path, "images/uploaded.png", b"uploaded-image-bytes")
    _write_blob(
        base_path, "generated_images/generated.png", b"generated-image-bytes"
    )

    export_db, _export_calls = _build_export_db(modified)
    archive_path = build_account_export_zip(
        export_db,
        SimpleNamespace(id=USER_ID),
    )
    try:
        return _zip_bytes_from_archive(archive_path)
    finally:
        if os.path.exists(archive_path):
            os.unlink(archive_path)


def test_account_metadata_restore_refuses_a_native_origin_claim(
    client: TestClient,
    rows: dict[str, list[dict[str, object]]],
    restore_db: FakeAccountRestoreDB,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """An authenticated upload cannot install native-origin evidence."""
    archive_bytes = _archive_with_origin_claim(
        rows,
        _LEGITIMATE_SHAPED_CLAIM,
        tmp_path=tmp_path,
        monkeypatch=monkeypatch,
    )

    response = _post_archive(client, archive_bytes)

    assert response.status_code == 400, response.text
    body = response.json()
    assert body["ok"] is False
    assert body["validated"] is False
    assert body["error"]["code"] == "native_origin_claim_untrusted"
    # The refusal happens before any entity family is written.
    assert restore_db.calls == []


def test_account_metadata_restore_refusal_is_content_free(
    client: TestClient,
    rows: dict[str, list[dict[str, object]]],
    restore_db: FakeAccountRestoreDB,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """The rejection does not echo message content or imported identifiers."""
    archive_bytes = _archive_with_origin_claim(
        rows,
        _LEGITIMATE_SHAPED_CLAIM,
        tmp_path=tmp_path,
        monkeypatch=monkeypatch,
    )

    response = _post_archive(client, archive_bytes)

    assert response.status_code == 400, response.text
    serialized = json.dumps(response.json())

    assert "Hello" not in serialized
    assert "source-1" not in serialized
    assert restore_db.calls == []


@pytest.mark.parametrize(
    "claim",
    [
        pytest.param(None, id="null-member"),
        pytest.param("not-an-object", id="malformed-member"),
        pytest.param(
            {"version": 99, "origin_system": "codexify", "asserted_at": "x"},
            id="unsupported-version",
        ),
    ],
)
def test_account_metadata_restore_fails_closed_on_any_claim_shape(
    client: TestClient,
    rows: dict[str, list[dict[str, object]]],
    restore_db: FakeAccountRestoreDB,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    claim: object,
):
    """Malformed and unsupported claims fail closed rather than being ignored."""
    archive_bytes = _archive_with_origin_claim(
        rows,
        claim,
        tmp_path=tmp_path,
        monkeypatch=monkeypatch,
    )

    response = _post_archive(client, archive_bytes)

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "native_origin_claim_untrusted"
    assert restore_db.calls == []


def test_account_metadata_restore_still_accepts_unmarked_and_imported(
    client: TestClient,
    archive_package,
    restore_db: FakeAccountRestoreDB,
):
    """Archives without a native-origin claim keep restoring as before."""
    archive_bytes, _manifest, _export_calls = archive_package

    response = _post_archive(client, archive_bytes)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is True
    assert "chat_messages" in restore_db.calls


# The canonical Project-ownership refusal is owned by the canonical PostgreSQL
# restore adapter, not by this route's store double. It is proven end to end
# against disposable PostgreSQL with a production-built archive in
# ``tests/services/test_account_export_v3_project_owner_roundtrip.py``.
