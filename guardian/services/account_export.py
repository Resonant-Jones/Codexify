from __future__ import annotations

import hashlib
import importlib.metadata
import json
import logging
import mimetypes
import os
import re
import tempfile
import zipfile
from collections import OrderedDict
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

from guardian.cognition.system_profiles.manifest import manifest_revisions
from guardian.core.auth import AuthenticatedUser
from guardian.core.db import NATIVE_ORIGIN_CUSTODY_FIELD, contains_reserved_origin
from guardian.core.media_signing import extract_media_path
from guardian.core.pgdb import PgDB
from guardian.core.storage import FileNotFoundError as StorageFileNotFoundError
from guardian.core.storage import StorageError, create_storage_from_env

# UMS-11. Single authority for the accepted opaque-fingerprint algorithm
# versions, so export validation and the purge service cannot drift.
from guardian.services.memory_purge import (
    PURGED_RECORD_FINGERPRINT_VERSION,
    SOURCE_ATOM_FINGERPRINT_VERSION,
)

logger = logging.getLogger(__name__)

MANIFEST_SCHEMA_VERSION = "account-export.v3"
STAGED_MANIFEST_SCHEMA_VERSION = "account-export.v4"
#: UMS-05C9. The canonical Unified Memory graph gained a sixth family,
#: ``memory_revisions``. Adding an entity family changes canonical payload
#: semantics, so this is a NEW schema version. v4 semantics are preserved
#: exactly: v4 remains the five-family canonical graph and keeps its
#: ``restore_mode: unsupported`` posture.
REVISION_MANIFEST_SCHEMA_VERSION = "account-export.v5"
#: UMS-05C10A-P. The canonical Unified Memory graph gains a seventh family,
#: ``memory_review_revisions`` (ordinary-memory review-transition history).
#: Adding an entity family changes canonical payload semantics, so this is a
#: NEW schema version. v5 semantics are frozen exactly: v5 remains the
#: six-family canonical graph and is never widened to carry review history.
REVIEW_REVISION_MANIFEST_SCHEMA_VERSION = "account-export.v6"
#: UMS-05C10B-P. The canonical Unified Memory graph gains an eighth
#: family, ``memory_lifecycle_revisions``. Adding an entity family changes
#: canonical payload semantics, so this is a NEW schema version. v6
#: semantics are preserved exactly: v6 remains the seven-family canonical
#: graph and is never widened to carry lifecycle history.
LIFECYCLE_REVISION_MANIFEST_SCHEMA_VERSION = "account-export.v7"
#: UMS-11. v8 is the v7 canonical graph plus the minimum non-content
#: permanent-erasure suppression family. Tombstones have no parent memory
#: row -- the purge that writes one deletes that row -- so this family is
#: independent of the erased canonical graph rather than a child of it.
PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION = "account-export.v8"
OPENAI_IMPORT_SOURCE_MANIFEST_SCHEMA_VERSION = "account-export.v9"
NATIVE_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION = "account-export.v10"
IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION = "account-export.v11"
STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION = "account-export.v12"
OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS = (
    OPENAI_IMPORT_SOURCE_MANIFEST_SCHEMA_VERSION,
    NATIVE_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION,
    IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION,
    STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION,
)
OPENAI_IMPORT_PAYLOAD_ORDER = (
    ("openai_import_sources", "entities/openai_import_sources.json", ""),
    ("openai_import_project_groups", "entities/openai_import_project_groups.json", ""),
)
EXPORT_KIND = "full_account"
ZIP_FILENAME = "Codexify-Export.zip"
PAYLOAD_ORDER = (
    (
        "projects",
        "entities/projects.json",
        "fetch_account_export_projects_for_user",
    ),
    (
        "chat_threads",
        "entities/chat_threads.json",
        "fetch_account_export_chat_threads_for_user",
    ),
    (
        "chat_messages",
        "entities/chat_messages.json",
        "fetch_account_export_chat_messages_for_user",
    ),
    (
        "uploaded_documents",
        "entities/uploaded_documents.json",
        "fetch_account_export_uploaded_documents_for_user",
    ),
    (
        "generated_documents",
        "entities/generated_documents.json",
        "fetch_account_export_generated_documents_for_user",
    ),
    (
        "uploaded_images",
        "entities/uploaded_images.json",
        "fetch_account_export_uploaded_images_for_user",
    ),
    (
        "generated_images",
        "entities/generated_images.json",
        "fetch_account_export_generated_images_for_user",
    ),
    (
        "media_assets",
        "entities/media_assets.json",
        "fetch_account_export_media_assets_for_user",
    ),
    (
        "media_aliases",
        "entities/media_aliases.json",
        "fetch_account_export_media_aliases_for_user",
    ),
    (
        "thread_documents",
        "entities/thread_documents.json",
        "fetch_account_export_thread_documents_for_user",
    ),
    (
        "project_document_links",
        "entities/project_document_links.json",
        "fetch_account_export_project_document_links_for_user",
    ),
    (
        "extension_proposals",
        "entities/extension_proposals.json",
        "fetch_account_export_extension_proposals_for_user",
    ),
    (
        "extension_install_gate_decisions",
        "entities/extension_install_gate_decisions.json",
        "fetch_account_export_extension_install_gate_decisions_for_user",
    ),
    (
        "extension_registry_entries",
        "entities/extension_registry_entries.json",
        "fetch_account_export_extension_registry_entries_for_user",
    ),
    (
        "extension_install_bindings",
        "entities/extension_install_bindings.json",
        "fetch_account_export_extension_install_bindings_for_user",
    ),
    (
        "persona_profiles",
        "entities/persona_profiles.json",
        "fetch_account_export_persona_profiles_for_user",
    ),
    (
        "persona_profile_revisions",
        "entities/persona_profile_revisions.json",
        "fetch_account_export_persona_profile_revisions_for_user",
    ),
    (
        "persona_profile_bindings",
        "entities/persona_profile_bindings.json",
        "fetch_account_export_persona_profile_bindings_for_user",
    ),
)

PAYLOAD_FAMILIES = tuple(entry[0] for entry in PAYLOAD_ORDER)
UNIFIED_MEMORY_PAYLOAD_ORDER = (
    (
        "persona_subjects",
        "entities/persona_subjects.json",
        "fetch_account_export_persona_subjects_for_user",
    ),
    (
        "persona_subject_bindings",
        "entities/persona_subject_bindings.json",
        "fetch_account_export_persona_subject_bindings_for_user",
    ),
    (
        "memory_records",
        "entities/memory_records.json",
        "fetch_account_export_memory_records_for_user",
    ),
    (
        "memory_persona_links",
        "entities/memory_persona_links.json",
        "fetch_account_export_memory_persona_links_for_user",
    ),
    (
        "memory_provenance",
        "entities/memory_provenance.json",
        "fetch_account_export_memory_provenance_for_user",
    ),
)
STAGED_PAYLOAD_ORDER = PAYLOAD_ORDER + UNIFIED_MEMORY_PAYLOAD_ORDER
STAGED_PAYLOAD_FAMILIES = tuple(entry[0] for entry in STAGED_PAYLOAD_ORDER)
UNIFIED_MEMORY_PAYLOAD_FAMILIES = tuple(
    entry[0] for entry in UNIFIED_MEMORY_PAYLOAD_ORDER
)

#: UMS-05C9. v5 is the v4 canonical graph plus the ordinary-memory content
#: revision family. ``memory_revisions`` is appended last so a consumer that
#: walks families in order always has its parent ``memory_records`` first.
REVISION_MEMORY_PAYLOAD_ORDER = UNIFIED_MEMORY_PAYLOAD_ORDER + (
    (
        "memory_revisions",
        "entities/memory_revisions.json",
        "fetch_account_export_memory_revisions_for_user",
    ),
)
REVISION_MEMORY_PAYLOAD_FAMILIES = tuple(
    entry[0] for entry in REVISION_MEMORY_PAYLOAD_ORDER
)
#: UMS-05C10A-P. v6 is the v5 canonical graph plus the ordinary-memory
#: review-transition revision family. ``memory_review_revisions`` is appended
#: last so a consumer walking families in order always has its parent
#: ``memory_records`` first.
REVIEW_REVISION_MEMORY_PAYLOAD_ORDER = REVISION_MEMORY_PAYLOAD_ORDER + (
    (
        "memory_review_revisions",
        "entities/memory_review_revisions.json",
        "fetch_account_export_memory_review_revisions_for_user",
    ),
)
REVIEW_REVISION_MEMORY_PAYLOAD_FAMILIES = tuple(
    entry[0] for entry in REVIEW_REVISION_MEMORY_PAYLOAD_ORDER
)
#: UMS-05C10B-P. v7 is the v6 canonical graph plus the ordinary-memory
#: lifecycle-transition revision family. Appended last so a consumer walking
#: families in order always has its parent ``memory_records`` first.
LIFECYCLE_REVISION_MEMORY_PAYLOAD_ORDER = REVIEW_REVISION_MEMORY_PAYLOAD_ORDER + (
    (
        "memory_lifecycle_revisions",
        "entities/memory_lifecycle_revisions.json",
        "fetch_account_export_memory_lifecycle_revisions_for_user",
    ),
)
LIFECYCLE_REVISION_MEMORY_PAYLOAD_FAMILIES = tuple(
    entry[0] for entry in LIFECYCLE_REVISION_MEMORY_PAYLOAD_ORDER
)
#: UMS-11. v8 adds ``memory_purge_tombstones``. Appended last because a
#: tombstone references no live canonical memory: it is the surviving record
#: of a memory that is *absent* from this archive by design.
PURGE_TOMBSTONE_MEMORY_PAYLOAD_ORDER = LIFECYCLE_REVISION_MEMORY_PAYLOAD_ORDER + (
    (
        "memory_purge_tombstones",
        "entities/memory_purge_tombstones.json",
        "fetch_account_export_memory_purge_tombstones_for_user",
    ),
)
PURGE_TOMBSTONE_MEMORY_PAYLOAD_FAMILIES = tuple(
    entry[0] for entry in PURGE_TOMBSTONE_MEMORY_PAYLOAD_ORDER
)
# NOTE: FULL_PAYLOAD_ORDER stays bound to v5. Widening it would silently
# redefine the v5 canonical graph, which is immutable.
FULL_PAYLOAD_ORDER = PAYLOAD_ORDER + REVISION_MEMORY_PAYLOAD_ORDER
FULL_PAYLOAD_FAMILIES = tuple(entry[0] for entry in FULL_PAYLOAD_ORDER)

HISTORICAL_PAYLOAD_ORDER = PAYLOAD_ORDER[:-3]
HISTORICAL_PAYLOAD_FAMILIES = tuple(entry[0] for entry in HISTORICAL_PAYLOAD_ORDER)
PAYLOAD_ORDER_BY_SCHEMA = {
    "account-export.v1": HISTORICAL_PAYLOAD_ORDER,
    "account-export.v2": HISTORICAL_PAYLOAD_ORDER,
    MANIFEST_SCHEMA_VERSION: PAYLOAD_ORDER,
    STAGED_MANIFEST_SCHEMA_VERSION: STAGED_PAYLOAD_ORDER,
    REVISION_MANIFEST_SCHEMA_VERSION: FULL_PAYLOAD_ORDER,
    REVIEW_REVISION_MANIFEST_SCHEMA_VERSION: (
        PAYLOAD_ORDER + REVIEW_REVISION_MEMORY_PAYLOAD_ORDER
    ),
    LIFECYCLE_REVISION_MANIFEST_SCHEMA_VERSION: (
        PAYLOAD_ORDER + LIFECYCLE_REVISION_MEMORY_PAYLOAD_ORDER
    ),
    PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION: (
        PAYLOAD_ORDER + PURGE_TOMBSTONE_MEMORY_PAYLOAD_ORDER
    ),
    OPENAI_IMPORT_SOURCE_MANIFEST_SCHEMA_VERSION: (
        PAYLOAD_ORDER
        + PURGE_TOMBSTONE_MEMORY_PAYLOAD_ORDER
        + OPENAI_IMPORT_PAYLOAD_ORDER
    ),
}
PAYLOAD_ORDER_BY_SCHEMA[NATIVE_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION] = (
    PAYLOAD_ORDER_BY_SCHEMA[OPENAI_IMPORT_SOURCE_MANIFEST_SCHEMA_VERSION]
)
PAYLOAD_ORDER_BY_SCHEMA[IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION] = (
    PAYLOAD_ORDER_BY_SCHEMA[OPENAI_IMPORT_SOURCE_MANIFEST_SCHEMA_VERSION]
)
STRUCTURED_CONTENT_PAYLOAD_ORDER = (
    ("structured_snapshots", "entities/structured_snapshots.json", ""),
    (
        "structured_document_mappings",
        "entities/structured_document_mappings.json",
        "",
    ),
    (
        "structured_attachment_custody",
        "entities/structured_attachment_custody.json",
        "",
    ),
)
PAYLOAD_ORDER_BY_SCHEMA[STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION] = (
    PAYLOAD_ORDER_BY_SCHEMA[IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION]
    + STRUCTURED_CONTENT_PAYLOAD_ORDER
)
EXPORT_PAYLOAD_ORDER_BY_SCHEMA = {
    MANIFEST_SCHEMA_VERSION: PAYLOAD_ORDER,
    STAGED_MANIFEST_SCHEMA_VERSION: STAGED_PAYLOAD_ORDER,
    REVISION_MANIFEST_SCHEMA_VERSION: FULL_PAYLOAD_ORDER,
    REVIEW_REVISION_MANIFEST_SCHEMA_VERSION: (
        PAYLOAD_ORDER + REVIEW_REVISION_MEMORY_PAYLOAD_ORDER
    ),
    LIFECYCLE_REVISION_MANIFEST_SCHEMA_VERSION: (
        PAYLOAD_ORDER + LIFECYCLE_REVISION_MEMORY_PAYLOAD_ORDER
    ),
    PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION: (
        PAYLOAD_ORDER + PURGE_TOMBSTONE_MEMORY_PAYLOAD_ORDER
    ),
    OPENAI_IMPORT_SOURCE_MANIFEST_SCHEMA_VERSION: (
        PAYLOAD_ORDER
        + PURGE_TOMBSTONE_MEMORY_PAYLOAD_ORDER
        + OPENAI_IMPORT_PAYLOAD_ORDER
    ),
}
EXPORT_PAYLOAD_ORDER_BY_SCHEMA[NATIVE_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION] = (
    PAYLOAD_ORDER_BY_SCHEMA[NATIVE_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION]
)
EXPORT_PAYLOAD_ORDER_BY_SCHEMA[IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION] = (
    PAYLOAD_ORDER_BY_SCHEMA[IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION]
)
EXPORT_PAYLOAD_ORDER_BY_SCHEMA[STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION] = (
    PAYLOAD_ORDER_BY_SCHEMA[STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION]
)
BINARY_FAMILIES = {
    "uploaded_documents",
    "generated_documents",
    "uploaded_images",
    "generated_images",
    "media_assets",
}
OMITTED_FAMILIES = (
    "memory_entries",
    "oauth_connections",
    "personal_facts",
    "personal_fact_evidences",
    "personal_fact_revisions",
    "tts_outputs",
    "message_audio_assets",
    "connector_configs",
    "connector_runs",
    "raw_documents",
    "sync_jobs",
    "agent_deployments",
    "agent_runs",
    "agent_run_steps",
    "agent_run_attempts",
    "agent_run_artifacts",
    "agent_confidence_reports",
    "events_outbox",
    # candidate_trace is intentionally excluded from export:
    # it is non-canonical, non-restorable runtime diagnostic data
)


@dataclass(slots=True)
class _PayloadArtifact:
    family: str
    path: str
    body: bytes
    row_count: int
    size_bytes: int
    sha256: str


@dataclass(slots=True)
class _BlobArtifact:
    canonical_key: str
    path: str
    body: bytes
    size_bytes: int
    sha256: str
    family: str
    mime_type: str | None


@dataclass(slots=True)
class _BlobGroup:
    canonical_key: str
    rows: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    path: str | None = None
    body: bytes | None = None
    sha256: str | None = None
    size_bytes: int | None = None
    mime_type: str | None = None
    source_locator: str | None = None
    source_family: str | None = None
    status: str = "unresolved"
    missing_reason: str | None = None


def _json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        if isinstance(value, datetime) and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc).isoformat()
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def _dump_json(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=_json_default,
    ).encode("utf-8")


def _resolve_app_version() -> str:
    try:
        return importlib.metadata.version("guardian_codex")
    except Exception:
        return "0.1.0"


def _reader_rows(db: Any, method_name: str, user_id: str) -> list[dict[str, Any]]:
    reader = getattr(db, method_name, None)
    if not callable(reader):
        raise RuntimeError(
            f"Account export reader {method_name} is not available on {type(db).__name__}"
        )
    rows = reader(user_id)
    if rows is None:
        return []
    return [dict(row) for row in rows]


def _load_rows_by_family(
    db: Any,
    user: AuthenticatedUser,
    *,
    payload_order: tuple[tuple[str, str, str], ...],
    include_unified_memory: bool,
) -> dict[str, list[dict[str, Any]]]:
    payload_families = tuple(entry[0] for entry in payload_order)
    bundle_reader = getattr(db, "fetch_account_export_bundle_for_user", None)
    if callable(bundle_reader):
        if include_unified_memory:
            bundle = bundle_reader(user.id, include_unified_memory=True)
        else:
            bundle = bundle_reader(user.id)
        if not isinstance(bundle, Mapping):
            raise RuntimeError(
                "fetch_account_export_bundle_for_user must return a mapping"
            )
        return {
            family: [dict(row) for row in bundle.get(family, []) or []]
            for family in payload_families
        }

    iterator = getattr(db, "iter_account_export_payloads_for_user", None)
    if callable(iterator):
        rows_by_family = {family: [] for family in payload_families}
        if include_unified_memory:
            payload_iterator = iterator(user.id, include_unified_memory=True)
        else:
            payload_iterator = iterator(user.id)
        for family, _path, rows in payload_iterator:
            rows_by_family[family] = [dict(row) for row in rows or []]
        return rows_by_family

    rows_by_family: dict[str, list[dict[str, Any]]] = {}
    for family, _path, reader_name in payload_order:
        rows_by_family[family] = _reader_rows(db, reader_name, user.id)
    return rows_by_family


def _openai_import_state_present(rows: Mapping[str, Any]) -> bool:
    return bool(
        rows.get("openai_import_sources")
        or rows.get("openai_import_project_groups")
        or any(
            row.get("openai_import_source_id") is not None
            for row in (rows.get("chat_threads") or [])
        )
    )


def _archive_message_has_native_origin_claim(row: Mapping[str, Any]) -> bool:
    """Detect an archive claim that generic restore cannot confer."""
    if row.get(NATIVE_ORIGIN_CUSTODY_FIELD) is not None:
        return True
    metadata = row.get("extra_meta")
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except ValueError:
            return False
    return isinstance(metadata, dict) and (
        contains_reserved_origin(metadata)
        or metadata.get(NATIVE_ORIGIN_CUSTODY_FIELD) is not None
    )


def _native_origin_custody_present(rows: Mapping[str, Any]) -> bool:
    return any(
        row.get(NATIVE_ORIGIN_CUSTODY_FIELD) is not None
        for row in rows.get("chat_messages", [])
    )


def _archive_import_metadata(row: Mapping[str, Any]) -> dict[str, Any]:
    metadata = row.get("extra_meta")
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except ValueError:
            return {}
    return metadata if isinstance(metadata, dict) else {}


def _archive_message_has_imported_origin(row: Mapping[str, Any]) -> bool:
    metadata = _archive_import_metadata(row)
    return (
        row.get("imported_origin_custody") is not None
        or "imported_message_origin" in metadata
        or "imported_origin_custody" in metadata
    )


def _validate_imported_origin_archive(rows: Mapping[str, Any], *, user_id: str) -> None:
    from guardian.core.imported_message_provenance import (
        IMPORTED_CUSTODY_FIELD,
        IMPORTED_ORIGIN_KEY,
        OPENAI_SAVED_SOURCE_CUSTODY,
        coherent_openai_message,
        parse_imported_origin_assertion,
    )

    threads = {row["id"]: row for row in rows["chat_threads"]}
    source_ids = {row["id"] for row in rows["openai_import_sources"]}
    for row in rows["chat_messages"]:
        if not _archive_message_has_imported_origin(row):
            continue
        metadata = _archive_import_metadata(row)
        assertion = parse_imported_origin_assertion(metadata.get(IMPORTED_ORIGIN_KEY))
        thread = threads.get(row.get("thread_id"), {})
        if (
            assertion is None
            or row.get(IMPORTED_CUSTODY_FIELD)
            not in (None, OPENAI_SAVED_SOURCE_CUSTODY)
            or row.get(NATIVE_ORIGIN_CUSTODY_FIELD) is not None
            or row.get("user_id") != user_id
            or thread.get("user_id") != user_id
            or thread.get("origin_system") != "openai"
            or row.get("kind") != "chat"
            or assertion.source_id not in source_ids
            or thread.get("openai_import_source_id") != assertion.source_id
            or not coherent_openai_message(metadata, assertion, row.get("role"))
        ):
            raise ValueError("Invalid imported message origin representation")


def _validate_openai_import_archive(
    rows: Mapping[str, list[dict[str, Any]]], *, user_id: str
) -> None:
    """Validate source and mapping identity without trusting archive labels."""
    source_ids: set[str] = set()
    projects = {row["id"]: row for row in rows["projects"]}
    for row in rows["openai_import_sources"]:
        source_id = row.get("id")
        label = row.get("label")
        try:
            canonical_uuid = (
                isinstance(source_id, str) and str(UUID(source_id)) == source_id
            )
        except ValueError:
            canonical_uuid = False
        if (
            set(row) != {"id", "user_id", "label"}
            or row.get("user_id") != user_id
            or not canonical_uuid
            or source_id in source_ids
            or not isinstance(label, str)
            or not label.strip()
            or len(label) > 120
        ):
            raise ValueError("invalid account-owned OpenAI import source")
        source_ids.add(source_id)

    seen_groups: set[tuple[str, str]] = set()
    seen_targets: set[int] = set()
    for row in rows["openai_import_project_groups"]:
        source_id, group_id = row.get("source_id"), row.get("group_id")
        project_id = row.get("project_id")
        if (
            set(row) != {"user_id", "source_id", "group_id", "project_id"}
            or row.get("user_id") != user_id
            or not isinstance(source_id, str)
            or source_id not in source_ids
            or not isinstance(group_id, str)
            or not re.fullmatch(r"g-p-[0-9a-f]{32}", group_id)
            or (source_id, group_id) in seen_groups
        ):
            raise ValueError("invalid OpenAI import group mapping")
        if project_id is not None:
            if type(project_id) is not int or project_id in seen_targets:
                raise ValueError("invalid OpenAI import Project identity")
            project = projects.get(project_id)
            if (
                project is None
                or project.get("user_id") != user_id
                or project.get("system_role") is not None
            ):
                raise ValueError("OpenAI import group lacks an owned ordinary Project")
            seen_targets.add(project_id)
        seen_groups.add((source_id, group_id))

    for row in rows["chat_threads"]:
        if row.get("user_id") != user_id:
            raise ValueError("archive contains a thread not owned by the account")
        if "openai_import_source_id" not in row:
            raise ValueError("thread is missing canonical OpenAI import source field")
        source_id = row["openai_import_source_id"]
        if source_id is not None and (
            not isinstance(source_id, str)
            or source_id not in source_ids
            or row.get("origin_system") != "openai"
        ):
            raise ValueError("thread references an invalid OpenAI import source")

    if any(
        row.get("user_id") != user_id
        or "system_role" not in row
        or row.get("system_role") not in (None, "general", "imports")
        or "archived_at" not in row
        for row in rows["projects"]
    ):
        raise ValueError("Project ownership or canonical lifecycle is invalid")


def _resolve_export_schema_version(schema_version: str | None) -> str:
    resolved = schema_version or MANIFEST_SCHEMA_VERSION
    if resolved not in EXPORT_PAYLOAD_ORDER_BY_SCHEMA:
        raise RuntimeError(f"unsupported_account_export_schema_version:{resolved}")
    return resolved


def _validate_persona_profile_export(
    rows_by_family: dict[str, list[dict[str, Any]]],
    *,
    user_id: str,
) -> None:
    """Fail closed when account-owned Persona Profile state is inconsistent."""
    profiles = rows_by_family["persona_profiles"]
    revisions = rows_by_family["persona_profile_revisions"]
    bindings = rows_by_family["persona_profile_bindings"]

    profiles_by_id: dict[str, dict[str, Any]] = {}
    for row in profiles:
        profile_id = str(row.get("id") or "").strip()
        try:
            current_revision = int(row.get("current_revision"))
        except (TypeError, ValueError) as exc:
            raise RuntimeError(
                "persona_profile_export_invalid_current_revision"
            ) from exc
        if (
            not profile_id
            or current_revision <= 0
            or profile_id in profiles_by_id
            or row.get("created_at") is None
            or row.get("updated_at") is None
        ):
            raise RuntimeError("persona_profile_export_invalid_registry")
        profiles_by_id[profile_id] = row

    revision_keys: set[tuple[str, int]] = set()
    for row in revisions:
        profile_id = str(row.get("profile_id") or "").strip()
        try:
            revision_number = int(row.get("revision"))
            manifest = manifest_revisions.validate_python(row.get("manifest_json"))
        except Exception as exc:
            raise RuntimeError("persona_profile_export_invalid_manifest") from exc
        api_version = str(row.get("api_version") or "").strip()
        key = (profile_id, revision_number)
        if (
            profile_id not in profiles_by_id
            or revision_number <= 0
            or key in revision_keys
            or manifest.profile_identity != profile_id
            or manifest.revision != revision_number
            or manifest.api_version != api_version
            or row.get("created_at") is None
        ):
            raise RuntimeError("persona_profile_export_revision_mismatch")
        revision_keys.add(key)

    binding_profiles: set[str] = set()
    for row in bindings:
        profile_id = str(row.get("profile_id") or "").strip()
        owner_account_id = str(row.get("owner_account_id") or "").strip()
        if (
            profile_id not in profiles_by_id
            or profile_id in binding_profiles
            or owner_account_id != user_id
            or row.get("created_at") is None
            or row.get("updated_at") is None
        ):
            raise RuntimeError("persona_profile_export_binding_mismatch")
        binding_profiles.add(profile_id)

    if binding_profiles != set(profiles_by_id):
        raise RuntimeError("persona_profile_export_binding_missing")
    for profile_id, row in profiles_by_id.items():
        if (profile_id, int(row["current_revision"])) not in revision_keys:
            raise RuntimeError("persona_profile_export_current_revision_missing")


#: UMS-05C10A-P. Canonical ordinary review vocabulary. Used to validate typed
#: review-transition history. This is a vocabulary check only; it does not
#: encode a legal-transition policy.
_REVIEW_STATES = frozenset({"pending", "approved", "rejected", "disputed"})

_UNIFIED_MEMORY_REQUIRED_FIELDS = {
    "persona_subjects": {
        "persona_subject_id",
        "user_id",
        "display_name_snapshot",
        "lifecycle",
        "created_at",
        "updated_at",
    },
    "persona_subject_bindings": {
        "binding_id",
        "persona_subject_id",
        "subject_user_id",
        "source_account_id",
        "ref_kind",
        "ref_id",
        "valid_from",
        "valid_until",
        "created_at",
    },
    "memory_records": {
        "memory_id",
        "user_id",
        "project_id",
        "semantic_species",
        "text_content",
        "fact_key",
        "fact_value",
        "fact_confidence",
        "reviewed_at",
        "activated_at",
        "pinned",
        "held",
        "review_state",
        "lifecycle_state",
        "extensions",
        "created_at",
        "updated_at",
    },
    "memory_persona_links": {
        "link_id",
        "memory_id",
        "user_id",
        "persona_subject_id",
        "persona_user_id",
        "link_kind",
        "created_at",
    },
    "memory_provenance": {
        "provenance_id",
        "memory_id",
        "user_id",
        "source_system",
        "source_record_id",
        "source_thread_id",
        "source_message_id",
        "source_import_job_id",
        "source_export_fingerprint",
        "source_subject_kind",
        "source_subject_id",
        "is_imported",
        "extensions",
        "created_at",
    },
    "memory_revisions": {
        "revision_id",
        "memory_id",
        "user_id",
        "revision_number",
        "old_text_content",
        "new_text_content",
        "created_at",
    },
    # UMS-05C10A-P: ordinary-memory review-transition history. Canonical
    # history only; intent/receipt evidence stays in memory_provenance.
    "memory_review_revisions": {
        "review_revision_id",
        "memory_id",
        "user_id",
        "revision_number",
        "old_review_state",
        "new_review_state",
        "actor_account_id",
        "created_at",
    },
    # UMS-05C10B-P: ordinary-memory lifecycle-transition history.
    # old_lifecycle_state preserves the pre-retirement posture.
    "memory_lifecycle_revisions": {
        "lifecycle_revision_id",
        "memory_id",
        "user_id",
        "revision_number",
        "old_lifecycle_state",
        "new_lifecycle_state",
        "created_at",
    },
    # UMS-11: minimum non-content permanent-erasure suppression state. This
    # field set is an allowlist, so it is also the export-side guarantee that
    # no content-bearing column can reach an archive through this family.
    "memory_purge_tombstones": {
        "purge_receipt_id",
        "user_id",
        "purged_record_fingerprint",
        "source_system",
        "source_entity_kind",
        "source_atom_fingerprint",
        "purged_at",
        "suppress_reimport",
    },
}

_UNIFIED_MEMORY_ID_FIELDS = {
    "persona_subjects": "persona_subject_id",
    "persona_subject_bindings": "binding_id",
    "memory_records": "memory_id",
    "memory_persona_links": "link_id",
    "memory_provenance": "provenance_id",
    "memory_revisions": "revision_id",
    "memory_review_revisions": "review_revision_id",
    "memory_lifecycle_revisions": "lifecycle_revision_id",
    "memory_purge_tombstones": "purge_receipt_id",
}

_UNIFIED_MEMORY_SORT_KEYS = {
    "persona_subjects": ("persona_subject_id",),
    "persona_subject_bindings": (
        "persona_subject_id",
        "valid_from",
        "binding_id",
    ),
    "memory_records": ("memory_id",),
    "memory_revisions": ("memory_id", "revision_number", "revision_id"),
    # NOTE: memory_review_revisions is intentionally absent here. It is sorted
    # with numeric awareness in
    # _validate_memory_review_revision_export, because the generic loop above
    # compares sort keys as strings and would order revision_number 10 before
    # 2. v5 ordering is unchanged.
    "memory_persona_links": (
        "memory_id",
        "persona_subject_id",
        "link_kind",
        "link_id",
    ),
    "memory_provenance": ("memory_id", "provenance_id"),
    # UMS-11. Tombstones sort by their own stable receipt identity because
    # they have no parent memory_id to sort within. purge_receipt_id is a
    # server-authored UUID, so string ordering is already total and stable.
    "memory_purge_tombstones": ("purge_receipt_id",),
}


def _identity(value: Any) -> str:
    return str(value or "").strip()


def _validate_purge_tombstone_export(
    rows: list[dict[str, Any]],
    *,
    user_id: str,
) -> None:
    """Fail closed on malformed permanent-erasure suppression state (UMS-11).

    Tombstones are validated by a *different* rule set than the revision
    families, and deliberately so. A revision family is a child of a live
    canonical memory and is checked against that parent. A tombstone's
    defining property is that its parent is **absent**: it is the surviving
    record of a memory that was permanently erased. Validating a tombstone
    against ``memory_records`` would therefore be validating it against
    something that must not be there.

    What is checked instead:

    * account ownership;
    * well-formed versioned, non-content fingerprints;
    * that ``suppress_reimport`` is true -- an archive that claimed to
      carry a relaxation of suppression is malformed, not permissive;
    * receipt-identity uniqueness; and
    * absence of any content-bearing field, which is the export-side
      guarantee that erasure actually held.

    Absence of tombstones is valid. An account that never purged anything
    carries none, and no tombstone is ever fabricated to fill the family.
    """
    if not rows:
        return

    seen_receipts: set[str] = set()
    for row in rows:
        receipt_id = _identity(row.get("purge_receipt_id"))
        if not receipt_id:
            raise RuntimeError("purge_tombstone_export_receipt_missing")
        if receipt_id in seen_receipts:
            raise RuntimeError("purge_tombstone_export_duplicate_receipt")
        seen_receipts.add(receipt_id)

        if _identity(row.get("user_id")) != user_id:
            raise RuntimeError("purge_tombstone_export_account_mismatch")

        record_fingerprint = _identity(row.get("purged_record_fingerprint"))
        if not _is_versioned_digest(record_fingerprint):
            raise RuntimeError("purge_tombstone_export_record_fingerprint_invalid")

        raw_source_fingerprint = row.get("source_atom_fingerprint")
        if raw_source_fingerprint is not None:
            if not _is_versioned_digest(_identity(raw_source_fingerprint)):
                raise RuntimeError("purge_tombstone_export_source_fingerprint_invalid")

        # A tombstone claiming relaxed suppression is malformed. It is never
        # exported as permissive and never silently repaired.
        if row.get("suppress_reimport") is not True:
            raise RuntimeError("purge_tombstone_export_suppression_not_true")

        if row.get("purged_at") is None:
            raise RuntimeError("purge_tombstone_export_purged_at_missing")

        # Content audit. A tombstone must carry none of these, and an archive
        # that somehow contains them has not actually erased anything.
        for forbidden in (
            "text_content",
            "old_text_content",
            "new_text_content",
            "excerpt",
            "content",
            "source_record_id",
            "embedding",
        ):
            if forbidden in row:
                raise RuntimeError("purge_tombstone_export_content_field_present")


#: UMS-11. Algorithm versions a tombstone fingerprint may carry.
_ACCEPTED_FINGERPRINT_VERSIONS: frozenset[str] = frozenset(
    {
        PURGED_RECORD_FINGERPRINT_VERSION,
        SOURCE_ATOM_FINGERPRINT_VERSION,
    }
)


def _is_versioned_digest(value: str) -> bool:
    """Return True for a ``<known-version>:<64 hex>`` non-content fingerprint.

    Both purged-record and source-atom fingerprints are opaque digests with
    an explicit algorithm version prefix. Two things are rejected:

    * a bare or unversioned value, so a fingerprint is never ambiguous; and
    * an **unrecognised** version. An older build must fail closed on a
      future-versioned tombstone rather than silently reinterpret a digest it
      does not know how to produce, which could mis-match suppression state
      in either direction.

    The accepted version set is imported from the purge service so the
    algorithm authority has exactly one home.
    """
    if not value or ":" not in value:
        return False
    version, _, digest = value.partition(":")
    if version.strip() not in _ACCEPTED_FINGERPRINT_VERSIONS:
        return False
    if not digest.strip():
        return False
    if any(character.isspace() for character in digest):
        return False
    try:
        int(digest, 16)
    except ValueError:
        return False
    return len(digest) == 64


def _validate_unified_memory_export(
    rows_by_family: dict[str, list[dict[str, Any]]],
    *,
    user_id: str,
) -> None:
    """Fail closed unless the canonical graph is account-scoped and closed.

    A family is validated only when the archive actually carries it.
    ``memory_revisions`` is a v5-only family: a v4 archive omits it and must
    not be rejected for that omission.
    """
    for family, required_fields in _UNIFIED_MEMORY_REQUIRED_FIELDS.items():
        if family not in rows_by_family:
            continue
        seen: set[str] = set()
        identity_field = _UNIFIED_MEMORY_ID_FIELDS[family]
        for row in rows_by_family[family]:
            if not required_fields.issubset(row):
                raise RuntimeError(f"{family}_export_field_set_incomplete")
            row_id = _identity(row.get(identity_field))
            if not row_id or row_id in seen:
                raise RuntimeError(f"{family}_export_identity_invalid")
            seen.add(row_id)

    projects_by_id: dict[Any, dict[str, Any]] = {}
    for row in rows_by_family["projects"]:
        project_id = row.get("id")
        if (
            project_id is None
            or project_id in projects_by_id
            or _identity(row.get("user_id")) != user_id
        ):
            raise RuntimeError("memory_export_project_scope_mismatch")
        projects_by_id[project_id] = row

    threads_by_id: dict[Any, dict[str, Any]] = {}
    for row in rows_by_family["chat_threads"]:
        thread_id = row.get("id")
        if thread_id is not None:
            threads_by_id[thread_id] = row

    messages_by_id: dict[Any, dict[str, Any]] = {}
    for row in rows_by_family["chat_messages"]:
        message_id = row.get("id")
        if message_id is not None:
            messages_by_id[message_id] = row

    subjects_by_id = {
        _identity(row["persona_subject_id"]): row
        for row in rows_by_family["persona_subjects"]
    }
    for row in subjects_by_id.values():
        if _identity(row.get("user_id")) != user_id:
            raise RuntimeError("persona_subject_export_account_mismatch")

    for row in rows_by_family["persona_subject_bindings"]:
        if (
            _identity(row.get("subject_user_id")) != user_id
            or _identity(row.get("source_account_id")) != user_id
            or _identity(row.get("persona_subject_id")) not in subjects_by_id
        ):
            raise RuntimeError("persona_subject_binding_export_graph_mismatch")

    memories_by_id = {
        _identity(row["memory_id"]): row for row in rows_by_family["memory_records"]
    }
    for row in memories_by_id.values():
        if _identity(row.get("user_id")) != user_id:
            raise RuntimeError("memory_record_export_account_mismatch")
        project_id = row.get("project_id")
        if project_id is not None and project_id not in projects_by_id:
            raise RuntimeError("memory_export_project_scope_mismatch")

    for row in rows_by_family["memory_persona_links"]:
        if (
            _identity(row.get("user_id")) != user_id
            or _identity(row.get("persona_user_id")) != user_id
            or _identity(row.get("memory_id")) not in memories_by_id
            or _identity(row.get("persona_subject_id")) not in subjects_by_id
        ):
            raise RuntimeError("memory_persona_link_export_graph_mismatch")

    # UMS-05C9: every revision must belong to the exporting account and to a
    # memory present in this same archive. A v4 archive has no revision
    # family and is skipped entirely.
    for row in rows_by_family.get("memory_revisions", ()):
        if (
            _identity(row.get("user_id")) != user_id
            or _identity(row.get("memory_id")) not in memories_by_id
        ):
            raise RuntimeError("memory_revision_export_graph_mismatch")

    # UMS-05C10A-P: review-transition history is canonical and must itself be
    # well-formed. Malformed history fails closed; it is never repaired, and
    # provenance extensions are never consulted to repair it.
    # A v5 or v4 archive carries no review family and is skipped entirely.
    _validate_memory_review_revision_export(
        rows_by_family.get("memory_review_revisions", ()),
        user_id=user_id,
        memories_by_id=memories_by_id,
    )

    # UMS-05C10B-P: lifecycle-transition history is canonical and must be
    # well-formed when present. Malformed history fails closed; it is never
    # repaired, and provenance extensions are never consulted to repair it.
    # A v4/v5/v6 archive carries no lifecycle family and is skipped.
    _validate_memory_lifecycle_revision_export(
        rows_by_family.get("memory_lifecycle_revisions", ()),
        user_id=user_id,
        memories_by_id=memories_by_id,
    )

    # UMS-11: permanent-erasure suppression state is validated against the
    # account and against its own non-content shape, never against a live
    # canonical memory -- a tombstone's parent is absent by definition. A
    # v4-v7 archive carries no tombstone family and is skipped entirely.
    _validate_purge_tombstone_export(
        rows_by_family.get("memory_purge_tombstones", ()),
        user_id=user_id,
    )

    provenance_memory_ids: set[str] = set()
    for row in rows_by_family["memory_provenance"]:
        memory_id = _identity(row.get("memory_id"))
        if _identity(row.get("user_id")) != user_id or memory_id not in memories_by_id:
            raise RuntimeError("memory_provenance_export_graph_mismatch")
        provenance_memory_ids.add(memory_id)

        source_thread_id = row.get("source_thread_id")
        source_message_id = row.get("source_message_id")
        if source_thread_id is not None:
            source_thread = threads_by_id.get(source_thread_id)
            if (
                source_thread is None
                or _identity(source_thread.get("user_id")) != user_id
            ):
                raise RuntimeError("memory_provenance_export_source_mismatch")
        if source_message_id is not None:
            source_message = messages_by_id.get(source_message_id)
            if source_message is None:
                raise RuntimeError("memory_provenance_export_source_mismatch")
            if source_message.get("thread_id") not in threads_by_id:
                raise RuntimeError("memory_provenance_export_source_mismatch")
            if (
                source_thread_id is not None
                and source_message.get("thread_id") != source_thread_id
            ):
                raise RuntimeError("memory_provenance_export_source_mismatch")

    if set(memories_by_id) - provenance_memory_ids:
        raise RuntimeError("memory_provenance_export_missing")

    # Deterministic canonical ordering. Families absent from this archive
    # (a v4 archive has no memory_revisions) are skipped.
    for family, sort_keys in _UNIFIED_MEMORY_SORT_KEYS.items():
        if family not in rows_by_family:
            continue
        rows_by_family[family].sort(
            key=lambda row, keys=sort_keys: tuple(
                _identity(row.get(key)) for key in keys
            )
        )


def _validate_memory_review_revision_export(
    rows: list[dict[str, Any]],
    *,
    user_id: str,
    memories_by_id: dict[str, dict[str, Any]],
) -> None:
    """Fail closed on malformed canonical ordinary review-transition history.

    UMS-05C10A-P. This is a history *shape* validator, not a legal-transition
    policy: it checks ownership, species, typed vocabulary, inequality,
    contiguous numbering, chain continuity, and reconciliation with the parent
    memory's current ``review_state``. It never asserts that a particular
    source->target pair is a legal runtime mutation.
    """
    if not rows:
        return

    by_memory: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        memory_id = _identity(row.get("memory_id"))
        parent = memories_by_id.get(memory_id)
        if parent is None:
            raise RuntimeError("memory_review_revision_export_orphan")
        if _identity(row.get("user_id")) != user_id:
            raise RuntimeError("memory_review_revision_export_account_mismatch")
        if _identity(row.get("actor_account_id")) != user_id:
            raise RuntimeError("memory_review_revision_export_actor_mismatch")
        # Ordinary memory only. Personal Facts keep personal_fact_revisions.
        if parent.get("semantic_species") != "episodic_semantic_memory":
            raise RuntimeError(
                "memory_review_revision_export_unsupported_parent_species"
            )

        old_state = _identity(row.get("old_review_state"))
        new_state = _identity(row.get("new_review_state"))
        if old_state not in _REVIEW_STATES or new_state not in _REVIEW_STATES:
            raise RuntimeError("memory_review_revision_export_invalid_state")
        if old_state == new_state:
            raise RuntimeError("memory_review_revision_export_noop_transition")

        raw_number = row.get("revision_number")
        if isinstance(raw_number, bool) or not isinstance(raw_number, int):
            raise RuntimeError("memory_review_revision_export_number_invalid")
        if raw_number < 1:
            raise RuntimeError("memory_review_revision_export_number_invalid")
        by_memory.setdefault(memory_id, []).append(row)

    for memory_id, memory_rows in by_memory.items():
        # Numeric ordering, not string ordering.
        memory_rows.sort(
            key=lambda row: (
                int(row["revision_number"]),
                _identity(row.get("review_revision_id")),
            )
        )
        numbers = [int(row["revision_number"]) for row in memory_rows]
        if numbers != list(range(1, len(numbers) + 1)):
            raise RuntimeError("memory_review_revision_export_sequence_gap")
        for previous, following in zip(memory_rows, memory_rows[1:]):
            if _identity(previous["new_review_state"]) != _identity(
                following["old_review_state"]
            ):
                raise RuntimeError("memory_review_revision_export_chain_mismatch")
        final_state = _identity(memory_rows[-1]["new_review_state"])
        parent_state = _identity(memories_by_id[memory_id].get("review_state"))
        if final_state != parent_state:
            raise RuntimeError("memory_review_revision_export_final_state_mismatch")

    # Deterministic export ordering: memory_id ASC, revision_number ASC,
    # review_revision_id ASC.
    rows.sort(
        key=lambda row: (
            _identity(row.get("memory_id")),
            int(row["revision_number"]),
            _identity(row.get("review_revision_id")),
        )
    )


_LIFECYCLE_STATES = frozenset({"active", "dormant", "retired"})


def _validate_memory_lifecycle_revision_export(
    rows: list[dict[str, Any]],
    *,
    user_id: str,
    memories_by_id: dict[str, dict[str, Any]],
) -> None:
    """Fail closed on malformed canonical ordinary lifecycle history.

    UMS-05C10B-P. This is a history *shape* validator, not a
    legal-transition policy: it checks ownership, species, typed
    vocabulary, inequality, contiguous numbering, chain continuity, and
    reconciliation with the parent memory's current ``lifecycle_state``.

    Absence of history is valid. A memory is never required to carry
    lifecycle history just because it has a present lifecycle state, and a
    legacy retired record whose pre-retirement posture was never canonically
    recorded stays exportable without fabricated history.
    """
    if not rows:
        return

    by_memory: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        memory_id = _identity(row.get("memory_id"))
        parent = memories_by_id.get(memory_id)
        if parent is None:
            raise RuntimeError("memory_lifecycle_revision_export_orphan")
        if _identity(row.get("user_id")) != user_id:
            raise RuntimeError("memory_lifecycle_revision_export_account_mismatch")
        # Ordinary memory only. Personal Facts keep personal_fact_revisions.
        if parent.get("semantic_species") != "episodic_semantic_memory":
            raise RuntimeError(
                "memory_lifecycle_revision_export_unsupported_parent_species"
            )

        old_state = _identity(row.get("old_lifecycle_state"))
        new_state = _identity(row.get("new_lifecycle_state"))
        if old_state not in _LIFECYCLE_STATES or new_state not in _LIFECYCLE_STATES:
            raise RuntimeError("memory_lifecycle_revision_export_invalid_state")
        if old_state == new_state:
            raise RuntimeError("memory_lifecycle_revision_export_noop_transition")

        raw_number = row.get("revision_number")
        if isinstance(raw_number, bool) or not isinstance(raw_number, int):
            raise RuntimeError("memory_lifecycle_revision_export_number_invalid")
        if raw_number < 1:
            raise RuntimeError("memory_lifecycle_revision_export_number_invalid")
        by_memory.setdefault(memory_id, []).append(row)

    for memory_id, memory_rows in by_memory.items():
        # Numeric ordering, not string ordering, so revision 10 follows 9.
        memory_rows.sort(
            key=lambda row: (
                int(row["revision_number"]),
                _identity(row.get("lifecycle_revision_id")),
            )
        )
        numbers = [int(row["revision_number"]) for row in memory_rows]
        if numbers != list(range(1, len(numbers) + 1)):
            raise RuntimeError("memory_lifecycle_revision_export_sequence_gap")
        for previous, following in zip(memory_rows, memory_rows[1:]):
            if _identity(previous["new_lifecycle_state"]) != _identity(
                following["old_lifecycle_state"]
            ):
                raise RuntimeError("memory_lifecycle_revision_export_chain_mismatch")
        final_state = _identity(memory_rows[-1]["new_lifecycle_state"])
        parent_state = _identity(memories_by_id[memory_id].get("lifecycle_state"))
        if final_state != parent_state:
            raise RuntimeError("memory_lifecycle_revision_export_final_state_mismatch")

    # Deterministic export ordering: memory_id ASC, revision_number ASC,
    # lifecycle_revision_id ASC.
    rows.sort(
        key=lambda row: (
            _identity(row.get("memory_id")),
            int(row["revision_number"]),
            _identity(row.get("lifecycle_revision_id")),
        )
    )


def _family_rows(
    rows_by_family: dict[str, list[dict[str, Any]]],
    *,
    payload_families: tuple[str, ...],
) -> list[tuple[str, dict[str, Any]]]:
    ordered: list[tuple[str, dict[str, Any]]] = []
    for family in payload_families:
        for row in rows_by_family.get(family, []):
            ordered.append((family, row))
    return ordered


def _source_locator(family: str, row: dict[str, Any]) -> str:
    if family == "generated_documents":
        return f"generated_document:{row.get('id')}"

    src_url = str(row.get("src_url") or "").strip()
    if src_url:
        return src_url

    storage_prefix = str(row.get("storage_prefix") or "").strip()
    system_name = str(row.get("system_name") or "").strip()
    if storage_prefix and system_name:
        prefix = storage_prefix.strip("/")
        return f"/media/{prefix}/{system_name}"

    filename = str(row.get("filename") or "").strip()
    if filename:
        return filename

    return f"{family}:{row.get('id')}"


def _generated_document_mime_type(row: dict[str, Any]) -> str:
    fmt = str(row.get("format") or "").strip().lower()
    mapping = {
        "txt": "text/plain; charset=utf-8",
        "md": "text/markdown; charset=utf-8",
        "markdown": "text/markdown; charset=utf-8",
        "html": "text/html; charset=utf-8",
        "htm": "text/html; charset=utf-8",
        "json": "application/json; charset=utf-8",
        "xml": "application/xml; charset=utf-8",
        "csv": "text/csv; charset=utf-8",
    }
    return mapping.get(fmt, "text/plain; charset=utf-8")


def _generated_document_extension(row: dict[str, Any]) -> str:
    fmt = str(row.get("format") or "").strip().lower()
    if fmt in {"md", "markdown"}:
        return "md"
    if fmt in {"txt", "text", "plain"}:
        return "txt"
    if fmt in {"html", "htm", "json", "xml", "csv"}:
        return fmt
    return "txt"


def _blob_extension(family: str, row: dict[str, Any], mime_type: str | None) -> str:
    if family == "generated_documents":
        return _generated_document_extension(row)

    if mime_type:
        guessed = mimetypes.guess_extension(mime_type.split(";", 1)[0].strip())
        if guessed:
            return guessed.lstrip(".")

    filename = str(row.get("filename") or "").strip()
    if filename:
        suffix = Path(filename).suffix.lstrip(".")
        if suffix:
            return suffix

    locator = _source_locator(family, row)
    suffix = Path(extract_media_path(locator)).suffix.lstrip(".")
    if suffix:
        return suffix

    return "bin"


def _blob_root(family: str, row: dict[str, Any]) -> str:
    if family == "generated_documents":
        return "blobs/documents/generated"
    if family == "uploaded_documents":
        return "blobs/documents/uploaded"
    if family == "uploaded_images":
        return "blobs/images/uploaded"
    if family == "generated_images":
        return "blobs/images/generated"
    if family == "media_assets":
        media_kind = str(row.get("media_kind") or "").strip().lower()
        provenance = str(row.get("provenance") or "").strip().lower()
        if media_kind == "document" and provenance == "uploaded":
            return "blobs/documents/uploaded"
        if media_kind == "document" and provenance == "generated":
            return "blobs/documents/generated"
        if media_kind == "image" and provenance == "uploaded":
            return "blobs/images/uploaded"
        if media_kind == "image" and provenance == "generated":
            return "blobs/images/generated"
    return "blobs/media"


def _canonical_blob_key(family: str, row: dict[str, Any]) -> str:
    if family == "generated_documents":
        content = str(row.get("content") or "").encode("utf-8")
        return f"generated-document:{hashlib.sha256(content).hexdigest()}"

    asset_id = row.get("asset_id")
    if asset_id:
        return f"asset:{asset_id}"

    if family == "media_assets":
        return f"asset:{row.get('id')}"

    locator = _source_locator(family, row)
    if locator:
        return f"source:{locator}"

    return f"row:{family}:{row.get('id')}"


def _resolve_blob_candidate(
    family: str, row: dict[str, Any], storage: Any
) -> tuple[bytes, str | None, str, str] | None:
    if family == "generated_documents":
        data = str(row.get("content") or "").encode("utf-8")
        mime_type = _generated_document_mime_type(row)
        locator = _source_locator(family, row)
        extension = _blob_extension(family, row, mime_type)
        return data, mime_type, locator, extension

    locator = _source_locator(family, row)
    if not locator:
        return None

    try:
        data = storage.download_file(extract_media_path(locator))
    except (StorageFileNotFoundError, StorageError, FileNotFoundError):
        return None
    except Exception:
        logger.warning(
            "Failed to resolve blob for %s row %s from %s",
            family,
            row.get("id"),
            locator,
            exc_info=True,
        )
        return None

    mime_type = str(row.get("mime_type") or "").strip() or None
    extension = _blob_extension(family, row, mime_type)
    return data, mime_type, locator, extension


def _build_blob_groups(
    rows_by_family: dict[str, list[dict[str, Any]]],
    storage: Any,
    *,
    payload_families: tuple[str, ...],
) -> dict[str, _BlobGroup]:
    groups: OrderedDict[str, _BlobGroup] = OrderedDict()
    for family, row in _family_rows(
        rows_by_family,
        payload_families=payload_families,
    ):
        if family not in BINARY_FAMILIES:
            continue
        key = _canonical_blob_key(family, row)
        group = groups.get(key)
        if group is None:
            group = _BlobGroup(canonical_key=key)
            groups[key] = group
        group.rows.append((family, row))

    for group in groups.values():
        for family, row in group.rows:
            resolved = _resolve_blob_candidate(family, row, storage)
            if resolved is None:
                continue

            body, mime_type, locator, extension = resolved
            digest = hashlib.sha256(body).hexdigest()
            group.path = f"{_blob_root(family, row)}/{digest}.{extension}"
            group.body = body
            group.sha256 = digest
            group.size_bytes = len(body)
            group.mime_type = mime_type
            group.source_locator = locator
            group.source_family = family
            group.status = "bundled"
            break

        if group.status != "bundled":
            group.missing_reason = "blob could not be resolved from current storage"

    return dict(groups)


def _decorate_binary_row(
    family: str, row: dict[str, Any], group: _BlobGroup
) -> dict[str, Any]:
    blob_status = "bundled" if group.status == "bundled" else "unresolved"
    canonical_blob_id = group.canonical_key
    blob: dict[str, Any] = {
        "status": blob_status,
        "canonical_blob_id": canonical_blob_id,
        "source_family": family,
        "row_id": row.get("id"),
        "asset_id": row.get("asset_id")
        or (row.get("id") if family == "media_assets" else None),
        "source_locator": _source_locator(family, row),
        "mime_type": group.mime_type or row.get("mime_type"),
        "content_hash": group.sha256 or row.get("content_hash"),
        "size_bytes": (
            group.size_bytes if group.size_bytes is not None else row.get("filesize")
        ),
    }

    if blob_status == "bundled":
        blob["bundle_path"] = group.path
        blob["sha256"] = group.sha256
    else:
        blob["bundle_path"] = None
        blob["sha256"] = None
        blob["missing_reason"] = group.missing_reason

    decorated = dict(row)
    decorated["export"] = {"blob": blob}
    return decorated


def _build_manifest(
    *,
    user: AuthenticatedUser,
    created_at: str,
    app_version: str,
    payload_files: list[_PayloadArtifact],
    blob_files: list[_BlobArtifact],
    rows_by_family: dict[str, list[dict[str, Any]]],
    decorated_binary_rows: dict[str, list[dict[str, Any]]],
    unresolved_rows: list[dict[str, Any]],
    schema_version: str,
    payload_families: tuple[str, ...],
) -> dict[str, Any]:
    entity_counts = {artifact.family: artifact.row_count for artifact in payload_files}
    payload_integrity = {
        artifact.path: {
            "sha256": artifact.sha256,
            "size_bytes": artifact.size_bytes,
        }
        for artifact in payload_files
    }
    blob_integrity = {
        artifact.path: {
            "sha256": artifact.sha256,
            "size_bytes": artifact.size_bytes,
        }
        for artifact in blob_files
    }
    all_integrity = {**payload_integrity, **blob_integrity}
    bundled_families = sorted(
        {
            family
            for family, rows in decorated_binary_rows.items()
            if rows
            and any(
                row.get("export", {}).get("blob", {}).get("status") == "bundled"
                for row in rows
            )
        }
    )
    missing_families = sorted(
        {
            family
            for family, rows in decorated_binary_rows.items()
            if rows
            and any(
                row.get("export", {}).get("blob", {}).get("status") == "unresolved"
                for row in rows
            )
        }
    )
    binary_complete_families = sorted(
        family
        for family in BINARY_FAMILIES
        if rows_by_family.get(family)
        and all(
            row.get("export", {}).get("blob", {}).get("status") == "bundled"
            for row in decorated_binary_rows.get(family, [])
        )
    )

    if schema_version in OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS:
        compatibility = {
            "reader": "account_export.v9",
            "restore_mode": "supported",
            "restore_supported": True,
            "binary_payloads_included": bool(blob_files),
            "blob_layout": "canonical-content-hash-v1",
        }
        notes = [
            "manifest.json is the source of truth for this archive.",
            "v9 preserves account-owned logical OpenAI import sources, group-to-Project bindings, and Project lifecycle.",
            "Logical sources are user-selected and are not verified provider identities.",
        ]
        if schema_version in (
            NATIVE_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION,
            IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION,
            STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION,
        ):
            compatibility["reader"] = schema_version.replace(
                "account-export", "account_export"
            )
            if any(
                _archive_message_has_native_origin_claim(row)
                for row in rows_by_family.get("chat_messages", [])
            ):
                compatibility["restore_mode"] = "unsupported"
                compatibility["restore_supported"] = False
            notes.append(
                "Native origin custody describes the stored source. "
                "Generic restore refuses native custody and reserved message-origin claims."
            )
        if schema_version == IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION:
            notes.append(
                "Generic restore retains imported assertions as descriptive evidence "
                "and cannot restore trusted local imported verification."
            )
        if schema_version == STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION:
            compatibility["reader"] = "account_export.v12"
            compatibility["restore_mode"] = "supported"
            compatibility["restore_supported"] = True
            notes.extend(
                [
                    "This v12 archive explicitly preserves structured snapshots, source mappings, and attachment custody outcomes.",
                    "Structured document bodies and verified attachment binaries are included in the canonical blob payload and restored to destination storage.",
                    "Snapshot receipts and source lineage are historical evidence; Connection credentials and worker execution authority are excluded.",
                ]
            )
    elif schema_version == PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION:
        # v8 is the v7 canonical graph plus purge suppression tombstones.
        compatibility = {
            "reader": "account_export.v8",
            "restore_mode": "supported",
            "restore_supported": True,
            "binary_payloads_included": bool(blob_files),
            "blob_layout": "canonical-content-hash-v1",
        }
        notes = [
            "manifest.json is the source of truth for this archive.",
            "This is an account-export.v8 serialization: the v7 eight-family canonical Unified Memory graph plus the memory_purge_tombstones family.",
            "A purge tombstone carries only minimum non-content suppression state; the memory it describes is absent from this archive by design.",
            "Tombstones contain no memory text, revision text, evidence excerpt, plaintext source entity id, Project name, Persona name, or embedding.",
            "Restoring this archive preserves resurrection suppression, so a previously purged source atom stays suppressed on the destination instance.",
            "A tombstone is never a second authority over a live memory: an archive carrying both a live memory and a suppression claim for the same identity must fail closed on restore.",
        ]
    elif schema_version == LIFECYCLE_REVISION_MANIFEST_SCHEMA_VERSION:
        # v7 is the eight-family canonical graph.
        compatibility = {
            "reader": "account_export.v7",
            "restore_mode": "supported",
            "restore_supported": True,
            "binary_payloads_included": bool(blob_files),
            "blob_layout": "canonical-content-hash-v1",
        }
        notes = [
            "manifest.json is the source of truth for this archive.",
            "This is an account-export.v7 serialization: the v6 seven-family canonical Unified Memory graph plus the memory_lifecycle_revisions family.",
            "memory_records.lifecycle_state remains the current lifecycle authority; memory_lifecycle_revisions preserves ordered lifecycle transitions.",
            "A transition into retired preserves the pre-retirement governed posture in old_lifecycle_state.",
            "No legal lifecycle transition graph is encoded: this archive records transitions, it does not authorize them.",
            "Memory with no lifecycle history is exported without fabricated history, including a legacy retired record whose prior posture was never canonically recorded.",
            "Resolvable document, image, and media bytes are bundled as canonical blob files; unresolved rows are retained with export.blob.status='unresolved'.",
            "Generated documents are exported from stored UTF-8 content because the current schema stores the document body in the database rather than a separate binary file.",
            "Projects are selected through projects.user_id for staged canonical-memory graph closure.",
        ]
    elif schema_version == REVIEW_REVISION_MANIFEST_SCHEMA_VERSION:
        # v6 is the seven-family canonical graph.
        compatibility = {
            "reader": "account_export.v6",
            "restore_mode": "supported",
            "restore_supported": True,
            "binary_payloads_included": bool(blob_files),
            "blob_layout": "canonical-content-hash-v1",
        }
        notes = [
            "manifest.json is the source of truth for this archive.",
            "This is an account-export.v6 serialization: the v5 six-family canonical Unified Memory graph plus the memory_review_revisions family.",
            "memory_records.review_state remains the current review authority; memory_review_revisions preserves typed review-transition history.",
            "memory_revisions remains content history only; memory_provenance remains intent/source/audit evidence.",
            "No legal review-transition graph is encoded: this archive records transitions, it does not authorize them.",
            "Resolvable document, image, and media bytes are bundled as canonical blob files; unresolved rows are retained with export.blob.status='unresolved'.",
            "Generated documents are exported from stored UTF-8 content because the current schema stores the document body in the database rather than a separate binary file.",
            "Projects are selected through projects.user_id for staged canonical-memory graph closure.",
        ]
    elif schema_version == REVISION_MANIFEST_SCHEMA_VERSION:
        # v5 is the six-family canonical graph. Unlike v4 it is restorable.
        compatibility = {
            "reader": "account_export.v5",
            "restore_mode": "supported",
            "restore_supported": True,
            "binary_payloads_included": bool(blob_files),
            "blob_layout": "canonical-content-hash-v1",
        }
        notes = [
            "manifest.json is the source of truth for this archive.",
            "This is an account-export.v5 serialization: the v4 five-family canonical Unified Memory graph plus the memory_revisions family.",
            "memory_records.text_content remains the current content authority; memory_revisions preserves exact prior/new text transitions.",
            "Resolvable document, image, and media bytes are bundled as canonical blob files; unresolved rows are retained with export.blob.status='unresolved'.",
            "Generated documents are exported from stored UTF-8 content because the current schema stores the document body in the database rather than a separate binary file.",
            "Projects are selected through projects.user_id for staged canonical-memory graph closure.",
        ]
    elif schema_version == STAGED_MANIFEST_SCHEMA_VERSION:
        compatibility = {
            "reader": "account_export.v4",
            "restore_mode": "unsupported",
            "restore_supported": False,
            "binary_payloads_included": bool(blob_files),
            "blob_layout": "canonical-content-hash-v1",
        }
        notes = [
            "manifest.json is the source of truth for this archive.",
            "This is a staged account-export.v4 serialization; v4 restore is not implemented or supported.",
            "Resolvable document, image, and media bytes are bundled as canonical blob files; unresolved rows are retained with export.blob.status='unresolved'.",
            "Generated documents are exported from stored UTF-8 content because the current schema stores the document body in the database rather than a separate binary file.",
            "Projects are selected through projects.user_id for staged canonical-memory graph closure.",
        ]
    else:
        compatibility = {
            "reader": "account_export.v3",
            "restore_mode": "metadata_only",
            "binary_payloads_included": bool(blob_files),
            "blob_layout": "canonical-content-hash-v1",
        }
        notes = [
            "manifest.json is the source of truth for this archive.",
            "Metadata restore is supported; bundled blob write-back remains deferred.",
            "Resolvable document, image, and media bytes are bundled as canonical blob files; unresolved rows are retained with export.blob.status='unresolved'.",
            "Generated documents are exported from stored UTF-8 content because the current schema stores the document body in the database rather than a separate binary file.",
            "Projects are exported through projects.user_id: every reachable Project is selected with its canonical owner, and the export refuses a reachable candidate owned by another account.",
        ]

    return {
        "schema_version": schema_version,
        "app_version": app_version,
        "export_kind": EXPORT_KIND,
        "created_at": created_at,
        "user_id": user.id,
        "entity_counts": entity_counts,
        "integrity": {
            "algorithm": "sha256",
            "payload_files": payload_integrity,
            "blob_files": blob_integrity,
            "files": all_integrity,
        },
        "compatibility": compatibility,
        "blob_mode": "canonical_bundled" if blob_files else "metadata_only",
        "included_families": list(payload_families),
        "binary_complete_families": binary_complete_families,
        "omitted_families": list(OMITTED_FAMILIES),
        "blob_coverage": {
            "bundled_families": bundled_families,
            "missing_families": missing_families,
            "bundled_blob_paths": [artifact.path for artifact in blob_files],
            "unresolved_rows": unresolved_rows,
        },
        "notes": notes,
    }


def build_account_export_zip(
    db: Any,
    user: AuthenticatedUser,
    *,
    app_version: str | None = None,
    schema_version: str | None = None,
) -> str:
    created_at = datetime.now(timezone.utc).isoformat()
    resolved_app_version = app_version or _resolve_app_version()
    resolved_schema_version = _resolve_export_schema_version(schema_version)
    payload_order = EXPORT_PAYLOAD_ORDER_BY_SCHEMA[resolved_schema_version]
    payload_families = tuple(entry[0] for entry in payload_order)
    include_unified_memory = resolved_schema_version in (
        STAGED_MANIFEST_SCHEMA_VERSION,
        REVISION_MANIFEST_SCHEMA_VERSION,
        REVIEW_REVISION_MANIFEST_SCHEMA_VERSION,
        LIFECYCLE_REVISION_MANIFEST_SCHEMA_VERSION,
        PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION,
    )
    # Only the PgDB canonical reader can atomically select the archive format
    # under the same snapshot used for export. Compatibility readers carry no
    # imported-source state and cannot create a v9 archive.
    canonical_reader = getattr(db, "fetch_account_export_bundle_for_user", None)
    if isinstance(db, PgDB):
        bundle = canonical_reader(
            user.id,
            include_unified_memory=(
                include_unified_memory
                or resolved_schema_version in OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS
            ),
            auto_import_source_schema=schema_version is None,
            read_import_state=True,
            read_native_origin_custody=True,
            auto_native_origin_schema=schema_version is None,
            include_import_project_lifecycle=(
                resolved_schema_version in OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS
            ),
        )
        if any(
            _archive_message_has_imported_origin(row) for row in bundle["chat_messages"]
        ):
            if schema_version is not None and resolved_schema_version not in (
                IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION,
                STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION,
            ):
                raise RuntimeError(
                    "imported_origin_custody_requires_account_export_v11"
                )
            resolved_schema_version = IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION
        elif _native_origin_custody_present(bundle):
            if schema_version is not None and (
                resolved_schema_version
                not in (
                    NATIVE_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION,
                    IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION,
                    STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION,
                )
            ):
                raise RuntimeError("native_origin_custody_requires_account_export_v10")
            if schema_version is None:
                resolved_schema_version = NATIVE_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION
        if (
            _openai_import_state_present(bundle)
            and resolved_schema_version not in OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS
        ):
            if schema_version is not None:
                raise RuntimeError("openai_import_sources_require_account_export_v9")
            resolved_schema_version = OPENAI_IMPORT_SOURCE_MANIFEST_SCHEMA_VERSION
        if bundle.get("structured_snapshots"):
            if schema_version is not None and (
                resolved_schema_version != STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION
            ):
                raise RuntimeError("structured_content_requires_account_export_v12")
            if schema_version is None:
                resolved_schema_version = STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION
        payload_order = EXPORT_PAYLOAD_ORDER_BY_SCHEMA[resolved_schema_version]
        payload_families = tuple(entry[0] for entry in payload_order)
        rows_by_family = {
            family: [dict(row) for row in bundle.get(family, []) or []]
            for family in payload_families
        }
        if resolved_schema_version not in OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS:
            for row in rows_by_family["chat_threads"]:
                row.pop("openai_import_source_id", None)
    else:
        if resolved_schema_version == STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION:
            raise RuntimeError(
                "structured_content_requires_canonical_account_export_reader"
            )
        if resolved_schema_version == IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION:
            raise RuntimeError(
                "imported_origin_custody_requires_canonical_account_export_reader"
            )
        if resolved_schema_version == NATIVE_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION:
            raise RuntimeError(
                "native_origin_custody_requires_canonical_account_export_reader"
            )
        if resolved_schema_version == OPENAI_IMPORT_SOURCE_MANIFEST_SCHEMA_VERSION:
            raise RuntimeError(
                "openai_import_sources_require_canonical_account_export_reader"
            )
        rows_by_family = _load_rows_by_family(
            db,
            user,
            payload_order=payload_order,
            include_unified_memory=include_unified_memory,
        )
        if _openai_import_state_present(rows_by_family):
            raise RuntimeError("openai_import_sources_require_account_export_v9")
        if _native_origin_custody_present(rows_by_family):
            raise RuntimeError("native_origin_custody_requires_account_export_v10")
        if any(
            _archive_message_has_imported_origin(row)
            for row in rows_by_family["chat_messages"]
        ):
            raise RuntimeError("imported_origin_custody_requires_account_export_v11")
    # Compatibility readers can return document rows without the canonical
    # receipt query. A reserved internal body locator requires structured export.
    if (
        any(
            str(row.get("src_url") or "").startswith("documents/structured/")
            for row in rows_by_family.get("uploaded_documents", [])
        )
        and resolved_schema_version != STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION
    ):
        raise RuntimeError("Account archive cannot preserve structured snapshots")
    if resolved_schema_version not in (
        IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION,
        STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION,
    ):
        for row in rows_by_family["chat_messages"]:
            row.pop("imported_origin_custody", None)
    if resolved_schema_version not in (
        NATIVE_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION,
        IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION,
        STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION,
    ):
        for row in rows_by_family["chat_messages"]:
            row.pop(NATIVE_ORIGIN_CUSTODY_FIELD, None)
    if resolved_schema_version in OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS:
        _validate_openai_import_archive(rows_by_family, user_id=user.id)
        include_unified_memory = True
    if resolved_schema_version in (
        IMPORTED_ORIGIN_CUSTODY_MANIFEST_SCHEMA_VERSION,
        STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION,
    ):
        _validate_imported_origin_archive(rows_by_family, user_id=user.id)
    _validate_persona_profile_export(rows_by_family, user_id=user.id)
    if include_unified_memory:
        _validate_unified_memory_export(rows_by_family, user_id=user.id)
    storage = create_storage_from_env()
    blob_groups = _build_blob_groups(
        rows_by_family,
        storage,
        payload_families=payload_families,
    )

    payload_files: list[_PayloadArtifact] = []
    blob_files: list[_BlobArtifact] = []
    decorated_binary_rows: dict[str, list[dict[str, Any]]] = {
        family: [] for family in BINARY_FAMILIES
    }
    unresolved_rows: list[dict[str, Any]] = []

    temp_zip = tempfile.NamedTemporaryFile(
        mode="wb",
        suffix=".zip",
        prefix="codexify-account-export-",
        delete=False,
    )
    temp_path = temp_zip.name

    try:
        with temp_zip:
            with zipfile.ZipFile(
                temp_zip, mode="w", compression=zipfile.ZIP_DEFLATED
            ) as archive:
                for family, path, _reader in payload_order:
                    source_rows = rows_by_family.get(family, [])
                    payload_rows: list[dict[str, Any]] = []
                    for row in source_rows:
                        if family in BINARY_FAMILIES:
                            group = blob_groups[_canonical_blob_key(family, row)]
                            decorated = _decorate_binary_row(family, row, group)
                            payload_rows.append(decorated)
                            decorated_binary_rows[family].append(decorated)
                            blob = decorated["export"]["blob"]
                            if blob["status"] == "unresolved":
                                unresolved_rows.append(
                                    {
                                        "family": family,
                                        "row_id": row.get("id"),
                                        "canonical_blob_id": blob["canonical_blob_id"],
                                        "source_locator": blob["source_locator"],
                                        "reason": blob["missing_reason"],
                                    }
                                )
                        else:
                            payload_rows.append(dict(row))

                    body = _dump_json(payload_rows)
                    archive.writestr(path, body)
                    payload_files.append(
                        _PayloadArtifact(
                            family=family,
                            path=path,
                            body=body,
                            row_count=len(payload_rows),
                            size_bytes=len(body),
                            sha256=hashlib.sha256(body).hexdigest(),
                        )
                    )

                for group in sorted(
                    blob_groups.values(),
                    key=lambda item: (item.path or "", item.canonical_key),
                ):
                    if (
                        group.status != "bundled"
                        or group.path is None
                        or group.body is None
                    ):
                        continue
                    archive.writestr(group.path, group.body)
                    blob_files.append(
                        _BlobArtifact(
                            canonical_key=group.canonical_key,
                            path=group.path,
                            body=group.body,
                            size_bytes=group.size_bytes or len(group.body),
                            sha256=group.sha256
                            or hashlib.sha256(group.body).hexdigest(),
                            family=group.source_family or "media",
                            mime_type=group.mime_type,
                        )
                    )

                manifest = _build_manifest(
                    user=user,
                    created_at=created_at,
                    app_version=resolved_app_version,
                    payload_files=payload_files,
                    blob_files=blob_files,
                    rows_by_family=rows_by_family,
                    decorated_binary_rows=decorated_binary_rows,
                    unresolved_rows=unresolved_rows,
                    schema_version=resolved_schema_version,
                    payload_families=payload_families,
                )
                archive.writestr("manifest.json", _dump_json(manifest))
        return temp_path
    except Exception:
        with suppress(Exception):
            os.unlink(temp_path)
        raise
