from __future__ import annotations

import hashlib
import io
import json
import logging
import os
from pathlib import PurePosixPath
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from guardian.cognition.system_profiles.manifest import (
    manifest_revisions,
    model_projection,
)
from guardian.extensions.tokens import (
    EXTENSION_INSTALL_BINDING_SCOPES,
    EXTENSION_INSTALL_BINDING_STATUSES,
    CapabilityEntryProvenanceClass,
    CapabilityRegistryStatus,
    ExtensionInstallBindingScope,
    ExtensionInstallBindingStatus,
    InstallGateDecisionToken,
)

# UMS-11. The fingerprint algorithm is imported, never reimplemented here, so
# restore and purge cannot drift into disagreeing about what a tombstone means.
from guardian.services.account_export import (  # noqa: E402
    EXPORT_KIND,
    IMPORTED_ORIGIN_ARCHIVE_SCHEMA_VERSIONS,
    LIFECYCLE_REVISION_MANIFEST_SCHEMA_VERSION,
    MANIFEST_SCHEMA_VERSION,
    OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS,
    PAYLOAD_FAMILIES,
    PAYLOAD_ORDER,
    PAYLOAD_ORDER_BY_SCHEMA,
    PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION,
    REVIEW_REVISION_MANIFEST_SCHEMA_VERSION,
    REVISION_MANIFEST_SCHEMA_VERSION,
    STAGED_MANIFEST_SCHEMA_VERSION,
    STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION,
    STAGED_PAYLOAD_FAMILIES,
    _archive_message_has_imported_origin,
    _archive_message_has_native_origin_claim,
    _is_versioned_digest,
    _openai_import_state_present,
    _validate_imported_origin_archive,
    _validate_openai_import_archive,
)
from guardian.core.media_signing import extract_media_path
from guardian.core.storage import FileNotFoundError as StorageFileNotFoundError
from guardian.core.storage import StorageError, create_storage_from_env
from guardian.services.memory_purge import (  # noqa: E402
    purged_record_fingerprint,
    source_atom_fingerprint,
)

#: UMS-11. A suppression tombstone must never carry any of these. Present here
#: so restore fails closed rather than persisting a content-bearing "tombstone".
#: UMS-11. Fields compared for replay-idempotent equality. Deliberately
#: excludes the target account rebinding, which is compared separately.
_PURGE_TOMBSTONE_FIELDS: tuple[str, ...] = (
    "user_id",
    "purged_record_fingerprint",
    "source_system",
    "source_entity_kind",
    "source_atom_fingerprint",
    "purged_at",
    "suppress_reimport",
)

#: UMS-11. A suppression tombstone must never carry any of these. Present here
#: so restore fails closed rather than persisting a content-bearing "tombstone".
_PURGE_TOMBSTONE_FORBIDDEN_FIELDS: tuple[str, ...] = (
    "text_content",
    "old_text_content",
    "new_text_content",
    "excerpt",
    "content",
    "source_record_id",
    "embedding",
)

logger = logging.getLogger(__name__)

SUPPORTED_SCHEMA_VERSIONS = {
    "account-export.v1",
    "account-export.v2",
    MANIFEST_SCHEMA_VERSION,
    STAGED_MANIFEST_SCHEMA_VERSION,
    REVISION_MANIFEST_SCHEMA_VERSION,
    REVIEW_REVISION_MANIFEST_SCHEMA_VERSION,
    LIFECYCLE_REVISION_MANIFEST_SCHEMA_VERSION,
    PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION,
    *OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS,
}

# Restore order is dependency-safe for the current schema. It differs from the
# export order because `chat_threads` must exist before any row that points at a
# thread, and `media_assets` must exist before document/image rows that carry an
# `asset_id` FK. V3 also restores Persona state before any pinned thread.
HISTORICAL_RESTORE_ORDER = (
    "projects",
    "chat_threads",
    "chat_messages",
    "media_assets",
    "media_aliases",
    "uploaded_documents",
    "generated_documents",
    "uploaded_images",
    "generated_images",
    "thread_documents",
    "project_document_links",
    "extension_proposals",
    "extension_install_gate_decisions",
    "extension_registry_entries",
    "extension_install_bindings",
)
RESTORE_ORDER = (
    "persona_profiles",
    "persona_profile_revisions",
    "persona_profile_bindings",
    *HISTORICAL_RESTORE_ORDER,
)
STRUCTURED_CONTENT_RESTORE_ORDER = (
    "structured_snapshots",
    "structured_document_mappings",
    "structured_attachment_custody",
)

OPENAI_IMPORT_RESTORE_ORDER = (
    *RESTORE_ORDER[:4],
    "openai_import_sources",
    "openai_import_project_groups",
    *RESTORE_ORDER[4:],
)
RESTORE_METHODS = {
    family: f"restore_account_export_{family}"
    for family in (*OPENAI_IMPORT_RESTORE_ORDER, *STRUCTURED_CONTENT_RESTORE_ORDER)
}

PAYLOAD_PATHS = {family: path for family, path, _ in PAYLOAD_ORDER}
REQUIRED_PAYLOAD_PATHS = tuple(PAYLOAD_PATHS[family] for family in PAYLOAD_FAMILIES)
SUPPORTED_RESTORE_COMPRESSION_TYPES = frozenset(
    {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
)


@dataclass(frozen=True, slots=True)
class AccountRestoreLimits:
    """Resource ceilings for synchronous account-archive validation.

    The route and service share one instance so direct service callers cannot
    bypass the upload boundary. Declared ZIP metadata is checked before any
    member is expanded, and the same byte ceilings are enforced while reading
    to avoid trusting attacker-controlled ``ZipInfo`` values alone.
    """

    max_archive_bytes: int = 25 * 1024 * 1024
    max_members: int = 10_000
    max_total_expanded_bytes: int = 64 * 1024 * 1024
    max_member_expanded_bytes: int = 64 * 1024 * 1024
    max_compression_ratio: float = 100.0
    max_payload_rows: int = 100_000
    max_total_payload_rows: int = 250_000
    max_json_nesting: int = 64
    read_chunk_bytes: int = 1024 * 1024

    @classmethod
    def from_env(cls) -> "AccountRestoreLimits":
        defaults = cls()

        def integer(name: str, default: int) -> int:
            try:
                return max(1, int(os.getenv(name, str(default))))
            except (TypeError, ValueError):
                return default

        def decimal(name: str, default: float) -> float:
            try:
                return max(1.0, float(os.getenv(name, str(default))))
            except (TypeError, ValueError):
                return default

        return cls(
            max_archive_bytes=integer(
                "CODEXIFY_ACCOUNT_RESTORE_MAX_ARCHIVE_BYTES",
                defaults.max_archive_bytes,
            ),
            max_members=integer(
                "CODEXIFY_ACCOUNT_RESTORE_MAX_MEMBERS", defaults.max_members
            ),
            max_total_expanded_bytes=integer(
                "CODEXIFY_ACCOUNT_RESTORE_MAX_EXPANDED_BYTES",
                defaults.max_total_expanded_bytes,
            ),
            max_member_expanded_bytes=integer(
                "CODEXIFY_ACCOUNT_RESTORE_MAX_MEMBER_BYTES",
                defaults.max_member_expanded_bytes,
            ),
            max_compression_ratio=decimal(
                "CODEXIFY_ACCOUNT_RESTORE_MAX_COMPRESSION_RATIO",
                defaults.max_compression_ratio,
            ),
            max_payload_rows=integer(
                "CODEXIFY_ACCOUNT_RESTORE_MAX_PAYLOAD_ROWS",
                defaults.max_payload_rows,
            ),
            max_total_payload_rows=integer(
                "CODEXIFY_ACCOUNT_RESTORE_MAX_TOTAL_ROWS",
                defaults.max_total_payload_rows,
            ),
            max_json_nesting=integer(
                "CODEXIFY_ACCOUNT_RESTORE_MAX_JSON_NESTING",
                defaults.max_json_nesting,
            ),
        )


def _zero_counts() -> dict[str, int]:
    return {
        "imported": 0,
        "skipped": 0,
        "failed": 0,
        "unresolved": 0,
    }


def _empty_blob_coverage() -> dict[str, Any]:
    return {
        "bundled_families": [],
        "missing_families": [],
        "bundled_blob_paths": [],
        "unresolved_rows": [],
        "validated_only": True,
    }


def _restore_order_for_schema(schema_version: str | None) -> tuple[str, ...]:
    if schema_version == STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION:
        return (*OPENAI_IMPORT_RESTORE_ORDER, *STRUCTURED_CONTENT_RESTORE_ORDER)
    if schema_version in OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS:
        return OPENAI_IMPORT_RESTORE_ORDER
    if schema_version == MANIFEST_SCHEMA_VERSION:
        return RESTORE_ORDER
    if schema_version in (
        STAGED_MANIFEST_SCHEMA_VERSION,
        REVISION_MANIFEST_SCHEMA_VERSION,
        REVIEW_REVISION_MANIFEST_SCHEMA_VERSION,
        LIFECYCLE_REVISION_MANIFEST_SCHEMA_VERSION,
        PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION,
    ):
        return RESTORE_ORDER
    return HISTORICAL_RESTORE_ORDER


def _build_identity_pk_map(rows: list[dict[str, Any]], *, pk: str) -> dict[int, int]:
    """Identity map ``{pk_value: pk_value}`` for every row.

    The existing regular restore helpers preserve primary keys via
    ``INSERT ... ON CONFLICT (pk) DO NOTHING``. Therefore source-to-target
    identity is the only correct map for v4 canonical restore.
    """
    mapping: dict[int, int] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        value = row.get(pk)
        if value is None:
            continue
        try:
            int_value = int(value)
        except (TypeError, ValueError):
            continue
        mapping[int_value] = int_value
    return mapping


def _canonical_family_counts(
    family: str, result: CanonicalMemoryRestoreResult
) -> tuple[int, int, int, int]:
    """Translate canonical restore result counts to the existing
    FamilyRestoreReport counts schema (imported, skipped, failed, unresolved).
    """
    if family == "persona_subjects":
        return (
            result.subject_created_count,
            result.subject_identical_count,
            0,
            0,
        )
    if family == "persona_subject_bindings":
        return (
            result.binding_created_count,
            result.binding_identical_count,
            0,
            0,
        )
    if family == "memory_records":
        return (
            result.memory_created_count,
            result.memory_identical_count,
            0,
            0,
        )
    if family == "memory_revisions":
        return (
            result.revision_created_count,
            result.revision_identical_count,
            0,
            0,
        )
    if family == "memory_review_revisions":
        return (
            result.review_revision_created_count,
            result.review_revision_identical_count,
            0,
            0,
        )
    if family == "memory_lifecycle_revisions":
        return (
            result.lifecycle_revision_created_count,
            result.lifecycle_revision_identical_count,
            0,
            0,
        )
    if family == "memory_purge_tombstones":
        return (
            result.purge_tombstone_created_count,
            result.purge_tombstone_identical_count,
            0,
            0,
        )
    if family == "memory_persona_links":
        return (
            result.link_created_count,
            result.link_identical_count,
            0,
            0,
        )
    if family == "memory_provenance":
        return (
            result.provenance_created_count,
            result.provenance_identical_count,
            0,
            0,
        )
    return (0, 0, 0, 0)


def _empty_family_reports(
    restore_order: tuple[str, ...] = RESTORE_ORDER,
) -> list[dict[str, Any]]:
    return [
        {
            "family": family,
            "status": "not_started",
            "payload_rows": 0,
            "imported": 0,
            "skipped": 0,
            "failed": 0,
            "unresolved": 0,
        }
        for family in restore_order
    ]


def _sort_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _normalize_row_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _normalize_row_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize_row_value(item) for item in value]
    if isinstance(value, tuple):
        return [_normalize_row_value(item) for item in value]
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:
            return str(value)
    return value


def _copy_default(value: Any) -> Any:
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, list):
        return list(value)
    if isinstance(value, tuple):
        return list(value)
    return value


@dataclass(slots=True)
class ParsedArchive:
    manifest: dict[str, Any]
    payload_rows: dict[str, list[dict[str, Any]]]
    archive_names: tuple[str, ...]
    integrity_files: dict[str, dict[str, Any]]
    archive_includes_blob_coverage: bool
    blob_coverage: dict[str, Any]
    schema_version: str
    export_kind: str
    user_id: str
    bundled_blobs: dict[str, bytes] = field(default_factory=dict)


@dataclass(slots=True)
class FamilyRestoreReport:
    family: str
    status: str
    payload_rows: int
    imported: int = 0
    skipped: int = 0
    failed: int = 0
    unresolved: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "family": self.family,
            "status": self.status,
            "payload_rows": self.payload_rows,
            "imported": self.imported,
            "skipped": self.skipped,
            "failed": self.failed,
            "unresolved": self.unresolved,
        }


class AccountRestoreError(Exception):
    status_code = 400
    code = "account_restore_failed"
    validated = False

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        validated: bool | None = None,
        schema_version: str | None = None,
        export_kind: str | None = None,
        archive_includes_blob_coverage: bool = False,
        blob_coverage: dict[str, Any] | None = None,
        families: list[dict[str, Any]] | None = None,
        counts: dict[str, int] | None = None,
        notes: list[str] | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.code
        self.status_code = status_code or self.status_code
        self.validated = self.validated if validated is None else validated
        self.schema_version = schema_version
        self.export_kind = export_kind
        self.archive_includes_blob_coverage = archive_includes_blob_coverage
        self.blob_coverage = blob_coverage or _empty_blob_coverage()
        self.families = families or _empty_family_reports()
        self.counts = counts or _zero_counts()
        self.notes = list(notes or [])
        self.details = details or {}

    def to_payload(self) -> dict[str, Any]:
        notes = list(self.notes)
        if self.message and self.message not in notes:
            notes.append(self.message)
        return {
            "ok": False,
            "schema_version": self.schema_version,
            "export_kind": self.export_kind,
            "validated": self.validated,
            "metadata_restore_only": True,
            "blob_restore_supported": False,
            "archive_includes_blob_coverage": self.archive_includes_blob_coverage,
            "blob_coverage": self.blob_coverage or _empty_blob_coverage(),
            "families": self.families or _empty_family_reports(),
            "counts": self.counts or _zero_counts(),
            "notes": notes,
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details,
            },
        }


class AccountRestoreValidationError(AccountRestoreError):
    status_code = 400
    code = "account_restore_validation_failed"
    validated = False


class AccountRestoreConflictError(AccountRestoreError):
    status_code = 409
    code = "account_restore_conflict"
    validated = True


class AccountRestoreService:
    def __init__(
        self,
        db: Any,
        *,
        limits: AccountRestoreLimits | None = None,
        storage: Any | None = None,
    ):
        self.db = db
        self.limits = limits or AccountRestoreLimits.from_env()
        self.storage = storage

    def restore_from_zip(
        self,
        archive_bytes: bytes | bytearray,
        *,
        user_id: str,
    ) -> dict[str, Any]:
        if len(archive_bytes) > self.limits.max_archive_bytes:
            raise self._limit_error(
                "archive_size_limit_exceeded",
                "Account restore archive exceeds the compressed byte limit",
                details={
                    "actual_bytes": len(archive_bytes),
                    "max_archive_bytes": self.limits.max_archive_bytes,
                },
            )
        parsed = self._parse_and_validate_archive(archive_bytes, user_id=user_id)
        if parsed.schema_version == STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION:
            self._restore_archive_binaries(parsed)
        families, counts = self._rehydrate(parsed)
        return self._build_success_report(parsed, families, counts)

    def _restore_archive_binaries(self, parsed: ParsedArchive) -> None:
        storage = self.storage or create_storage_from_env()
        rows_by_family = parsed.payload_rows
        required_assets: set[str] = set()
        for row in rows_by_family.get("uploaded_documents", []):
            if str(row.get("src_url") or "").startswith("documents/structured/"):
                required_assets.add(str(row.get("asset_id") or row.get("id")))
        for row in rows_by_family.get("structured_attachment_custody", []):
            if row.get("state") == "verified" and row.get("asset_id"):
                required_assets.add(str(row["asset_id"]))

        binary_rows = [
            row
            for family in (
                "uploaded_documents",
                "generated_documents",
                "uploaded_images",
                "generated_images",
                "media_assets",
            )
            for row in rows_by_family.get(family, [])
            if isinstance(row.get("export"), dict)
        ]
        bundled_by_asset: dict[str, bytes] = {}
        restored_keys: dict[str, bytes] = {}
        for row in binary_rows:
            blob = row.get("export", {}).get("blob", {})
            if blob.get("status") != "bundled":
                continue
            archive_path = str(blob.get("bundle_path") or "")
            body = parsed.bundled_blobs.get(archive_path)
            if body is None:
                raise self._validation_error(
                    "binary_payload_missing",
                    "A bundled archive binary is missing from validated payloads",
                    manifest=parsed.manifest,
                    details={"bundle_path": archive_path},
                )
            digest = hashlib.sha256(body).hexdigest()
            if digest != str(blob.get("sha256") or ""):
                raise self._validation_error(
                    "binary_integrity_invalid",
                    "A bundled archive binary does not match its declared digest",
                    manifest=parsed.manifest,
                    details={"bundle_path": archive_path},
                )
            asset_id = str(blob.get("asset_id") or row.get("asset_id") or "")
            if asset_id:
                bundled_by_asset[asset_id] = body
            locator = str(row.get("src_url") or "").strip()
            if not locator:
                prefix = str(row.get("storage_prefix") or "").strip("/")
                name = str(row.get("system_name") or "").strip("/")
                locator = f"{prefix}/{name}" if prefix and name else ""
            if not locator or locator.startswith(("http://", "https://")):
                continue
            key = extract_media_path(locator).strip("/")
            key = key.removeprefix("media/")
            path = PurePosixPath(key)
            if not key or path.is_absolute() or ".." in path.parts:
                raise self._validation_error(
                    "binary_destination_invalid",
                    "Archive binary has an unsafe canonical storage locator",
                    manifest=parsed.manifest,
                )
            previous = restored_keys.get(key)
            if previous is not None:
                if previous != body:
                    raise self._validation_error(
                        "binary_destination_conflict",
                        "Archive maps different binary content to one storage locator",
                        manifest=parsed.manifest,
                    )
                continue
            try:
                try:
                    existing = storage.download_file(key)
                except (StorageFileNotFoundError, FileNotFoundError):
                    existing = None
                if (
                    existing is not None
                    and hashlib.sha256(existing).hexdigest() != digest
                ):
                    raise self._validation_error(
                        "binary_destination_conflict",
                        "Destination storage already contains different bytes at a canonical locator",
                        manifest=parsed.manifest,
                        details={"storage_key": key},
                    )
                if existing is None:
                    storage.upload_file(
                        body,
                        key,
                        str(blob.get("mime_type") or "application/octet-stream"),
                    )
                restored_keys[key] = body
            except AccountRestoreError:
                raise
            except (StorageError, OSError) as exc:
                raise AccountRestoreError(
                    "Destination binary storage could not persist a verified archive object",
                    code="binary_restore_failed",
                    status_code=500,
                    validated=True,
                    schema_version=parsed.schema_version,
                    export_kind=parsed.export_kind,
                    details={"storage_key": key, "reason": str(exc)},
                ) from exc

        missing = sorted(
            asset_id for asset_id in required_assets if asset_id not in bundled_by_asset
        )
        if missing:
            raise self._validation_error(
                "structured_binary_missing",
                "Structured content archive is missing required verified binary payloads",
                manifest=parsed.manifest,
                details={"asset_ids": missing},
            )

    def _limit_error(
        self,
        code: str,
        message: str,
        *,
        manifest: dict[str, Any] | None = None,
        details: dict[str, Any] | None = None,
    ) -> AccountRestoreValidationError:
        return self._validation_error(
            code,
            message,
            status_code=413,
            manifest=manifest,
            details=details,
        )

    def _preflight_archive_limits(
        self,
        infos: list[zipfile.ZipInfo],
    ) -> None:
        file_infos = [info for info in infos if not info.is_dir()]
        if len(file_infos) > self.limits.max_members:
            raise self._limit_error(
                "archive_member_limit_exceeded",
                "Account restore archive contains too many file entries",
                details={
                    "actual_members": len(file_infos),
                    "max_members": self.limits.max_members,
                },
            )

        total_compressed_bytes = 0
        total_expanded_bytes = 0
        for info in file_infos:
            if info.compress_type not in SUPPORTED_RESTORE_COMPRESSION_TYPES:
                raise self._validation_error(
                    "archive_compression_method_unsupported",
                    "Account restore archive uses an unsupported compression method",
                    details={
                        "path": info.filename,
                        "compression_method": info.compress_type,
                    },
                )
            compressed_bytes = max(0, int(info.compress_size))
            expanded_bytes = max(0, int(info.file_size))
            total_compressed_bytes += compressed_bytes
            total_expanded_bytes += expanded_bytes

            if expanded_bytes > self.limits.max_member_expanded_bytes:
                raise self._limit_error(
                    "archive_member_size_limit_exceeded",
                    "Account restore archive member exceeds the expanded byte limit",
                    details={
                        "path": info.filename,
                        "expanded_bytes": expanded_bytes,
                        "max_member_expanded_bytes": (
                            self.limits.max_member_expanded_bytes
                        ),
                    },
                )

            if expanded_bytes:
                ratio = expanded_bytes / max(1, compressed_bytes)
                if ratio > self.limits.max_compression_ratio:
                    raise self._limit_error(
                        "archive_compression_ratio_exceeded",
                        "Account restore archive member exceeds the compression "
                        "ratio limit",
                        details={
                            "path": info.filename,
                            "compressed_bytes": compressed_bytes,
                            "expanded_bytes": expanded_bytes,
                            "max_compression_ratio": self.limits.max_compression_ratio,
                        },
                    )

        if total_compressed_bytes > self.limits.max_archive_bytes:
            raise self._limit_error(
                "archive_size_limit_exceeded",
                "Account restore archive exceeds the compressed byte limit",
                details={
                    "declared_compressed_bytes": total_compressed_bytes,
                    "max_archive_bytes": self.limits.max_archive_bytes,
                },
            )
        if total_expanded_bytes > self.limits.max_total_expanded_bytes:
            raise self._limit_error(
                "archive_expanded_size_limit_exceeded",
                "Account restore archive exceeds the total expanded byte limit",
                details={
                    "declared_expanded_bytes": total_expanded_bytes,
                    "max_total_expanded_bytes": (
                        self.limits.max_total_expanded_bytes
                    ),
                },
            )

    def _read_archive_member(
        self,
        archive: zipfile.ZipFile,
        info: zipfile.ZipInfo,
        *,
        expanded_bytes_read: int,
        collect: bool,
        manifest: dict[str, Any] | None = None,
    ) -> tuple[bytes | None, str, int]:
        body = io.BytesIO() if collect else None
        digest = hashlib.sha256()
        member_bytes = 0

        with archive.open(info, "r") as source:
            while True:
                chunk = source.read(self.limits.read_chunk_bytes)
                if not chunk:
                    break
                member_bytes += len(chunk)
                if member_bytes > self.limits.max_member_expanded_bytes:
                    raise self._limit_error(
                        "archive_member_size_limit_exceeded",
                        "Account restore archive member expanded beyond its byte limit",
                        manifest=manifest,
                        details={
                            "path": info.filename,
                            "max_member_expanded_bytes": (
                                self.limits.max_member_expanded_bytes
                            ),
                        },
                    )
                if (
                    expanded_bytes_read + member_bytes
                    > self.limits.max_total_expanded_bytes
                ):
                    raise self._limit_error(
                        "archive_expanded_size_limit_exceeded",
                        "Account restore archive expanded beyond its total byte limit",
                        manifest=manifest,
                        details={
                            "path": info.filename,
                            "max_total_expanded_bytes": (
                                self.limits.max_total_expanded_bytes
                            ),
                        },
                    )
                digest.update(chunk)
                if body is not None:
                    body.write(chunk)

        return (
            body.getvalue() if body is not None else None,
            digest.hexdigest(),
            member_bytes,
        )

    def _validate_json_nesting(
        self,
        body: bytes,
        *,
        path: str,
        manifest: dict[str, Any] | None = None,
    ) -> None:
        depth = 0
        in_string = False
        escaped = False
        for value in body:
            if in_string:
                if escaped:
                    escaped = False
                elif value == 0x5C:  # backslash
                    escaped = True
                elif value == 0x22:  # double quote
                    in_string = False
                continue
            if value == 0x22:
                in_string = True
            elif value in (0x5B, 0x7B):  # [ {
                depth += 1
                if depth > self.limits.max_json_nesting:
                    raise self._limit_error(
                        "json_nesting_limit_exceeded",
                        "Account restore JSON exceeds the nesting limit",
                        manifest=manifest,
                        details={
                            "path": path,
                            "max_json_nesting": self.limits.max_json_nesting,
                        },
                    )
            elif value in (0x5D, 0x7D):  # ] }
                depth -= 1

    @staticmethod
    def _count_top_level_array_items(body: bytes) -> int:
        """Count a valid JSON array's items without materializing its values.

        Malformed JSON may produce an approximate count here, but it is still
        rejected by ``json.loads``. For valid arrays this lets row ceilings run
        before Python allocates the corresponding object graph.
        """

        depth = 0
        count = 0
        expecting_item = True
        in_string = False
        escaped = False

        for value in body:
            if in_string:
                if escaped:
                    escaped = False
                elif value == 0x5C:
                    escaped = True
                elif value == 0x22:
                    in_string = False
                continue

            if value in (0x20, 0x09, 0x0A, 0x0D):
                continue
            if value == 0x22:
                if depth == 1 and expecting_item:
                    count += 1
                    expecting_item = False
                in_string = True
            elif value in (0x5B, 0x7B):
                if depth == 1 and expecting_item:
                    count += 1
                    expecting_item = False
                depth += 1
            elif value in (0x5D, 0x7D):
                depth -= 1
            elif value == 0x2C and depth == 1:
                expecting_item = True
            elif depth == 1 and expecting_item:
                count += 1
                expecting_item = False

        return count

    def _parse_and_validate_archive(
        self, archive_bytes: bytes | bytearray, *, user_id: str
    ) -> ParsedArchive:
        try:
            with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
                archive_infos = archive.infolist()
                self._preflight_archive_limits(archive_infos)
                archive_names = tuple(
                    info.filename for info in archive_infos if not info.is_dir()
                )
                duplicate_names = sorted(
                    name for name, count in Counter(archive_names).items() if count > 1
                )
                if duplicate_names:
                    raise self._validation_error(
                        "duplicate_entries",
                        "Archive contains duplicate file entries",
                        details={"duplicate_paths": duplicate_names},
                    )

                if "manifest.json" not in archive_names:
                    raise self._validation_error(
                        "manifest_missing",
                        "manifest.json is required for account restore",
                    )

                info_by_name = {
                    info.filename: info for info in archive_infos if not info.is_dir()
                }
                expanded_bytes_read = 0
                try:
                    manifest_bytes, _manifest_digest, manifest_size = (
                        self._read_archive_member(
                            archive,
                            info_by_name["manifest.json"],
                            expanded_bytes_read=expanded_bytes_read,
                            collect=True,
                        )
                    )
                    expanded_bytes_read += manifest_size
                    assert manifest_bytes is not None
                    self._validate_json_nesting(
                        manifest_bytes,
                        path="manifest.json",
                    )
                    manifest = json.loads(manifest_bytes.decode("utf-8"))
                except AccountRestoreValidationError:
                    raise
                except Exception as exc:  # pragma: no cover - defensive decode guard
                    raise self._validation_error(
                        "manifest_invalid",
                        "manifest.json is not valid JSON",
                        details={"reason": str(exc)},
                    ) from exc

                if not isinstance(manifest, dict):
                    raise self._validation_error(
                        "manifest_invalid",
                        "manifest.json must decode to a JSON object",
                    )

                schema_version = str(manifest.get("schema_version") or "").strip()
                export_kind = str(manifest.get("export_kind") or "").strip()
                manifest_user_id = str(manifest.get("user_id") or "").strip()

                if not schema_version:
                    raise self._validation_error(
                        "manifest_invalid",
                        "manifest.json is missing schema_version",
                        manifest=manifest,
                    )
                if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
                    raise self._validation_error(
                        "schema_version_unsupported",
                        f"Unsupported archive schema_version: {schema_version}",
                        manifest=manifest,
                    )
                if not export_kind:
                    raise self._validation_error(
                        "manifest_invalid",
                        "manifest.json is missing export_kind",
                        manifest=manifest,
                    )
                if export_kind != EXPORT_KIND:
                    raise self._validation_error(
                        "export_kind_invalid",
                        f"Unsupported export_kind: {export_kind}",
                        manifest=manifest,
                    )
                if not manifest_user_id:
                    raise self._validation_error(
                        "manifest_invalid",
                        "manifest.json is missing user_id",
                        manifest=manifest,
                    )
                if user_id and manifest_user_id != str(user_id):
                    raise self._validation_error(
                        "user_mismatch",
                        "Archive user_id does not match the authenticated user",
                        status_code=403,
                        manifest=manifest,
                        details={
                            "archive_user_id": manifest_user_id,
                            "authenticated_user_id": user_id,
                        },
                    )

                schema_payload_order = PAYLOAD_ORDER_BY_SCHEMA[schema_version]
                schema_payload_families = tuple(
                    entry[0] for entry in schema_payload_order
                )

                entity_counts = manifest.get("entity_counts")
                if not isinstance(entity_counts, dict):
                    raise self._validation_error(
                        "manifest_invalid",
                        "manifest.json is missing entity_counts",
                        manifest=manifest,
                    )

                included_families = manifest.get("included_families")
                if (
                    not isinstance(included_families, list)
                    or {str(item) for item in included_families}
                    != set(schema_payload_families)
                    or len(included_families) != len(schema_payload_families)
                ):
                    raise self._validation_error(
                        "manifest_invalid",
                        "manifest.json must enumerate the canonical payload families",
                        manifest=manifest,
                        details={"expected_families": list(schema_payload_families)},
                    )

                integrity = manifest.get("integrity")
                if not isinstance(integrity, dict):
                    raise self._validation_error(
                        "integrity_missing",
                        "manifest.json is missing integrity metadata",
                        manifest=manifest,
                    )

                if str(integrity.get("algorithm") or "").strip().lower() != "sha256":
                    raise self._validation_error(
                        "integrity_algorithm_unsupported",
                        "Only sha256 integrity digests are supported",
                        manifest=manifest,
                    )

                integrity_files = integrity.get("files")
                if not isinstance(integrity_files, dict):
                    raise self._validation_error(
                        "integrity_missing",
                        "manifest.json is missing integrity.files",
                        manifest=manifest,
                    )

                manifest_blob_coverage = manifest.get("blob_coverage")
                blob_coverage = (
                    dict(manifest_blob_coverage)
                    if isinstance(manifest_blob_coverage, dict)
                    else {}
                )
                blob_coverage.setdefault("validated_only", True)
                archive_includes_blob_coverage = bool(
                    blob_coverage.get("bundled_blob_paths")
                )

                unknown_files = sorted(
                    name
                    for name in archive_names
                    if name != "manifest.json" and name not in integrity_files
                )
                if unknown_files:
                    raise self._validation_error(
                        "unexpected_files",
                        "Archive contains files that are not declared in the manifest",
                        manifest=manifest,
                        details={"unexpected_paths": unknown_files},
                    )

                payload_rows: dict[str, list[dict[str, Any]]] = {}
                bundled_blobs: dict[str, bytes] = {}
                validated_integrity_paths: set[str] = set()
                total_payload_rows = 0
                for family, path, _reader_name in schema_payload_order:
                    if path not in archive_names:
                        raise self._validation_error(
                            "payload_missing",
                            f"Archive is missing required payload file: {path}",
                            manifest=manifest,
                            details={"family": family, "path": path},
                        )

                    expected_digest = integrity_files.get(path)
                    if not isinstance(expected_digest, dict):
                        raise self._validation_error(
                            "integrity_missing",
                            f"Archive integrity metadata is missing for {path}",
                            manifest=manifest,
                            details={"path": path},
                        )

                    payload_bytes, payload_digest, payload_size = (
                        self._read_archive_member(
                            archive,
                            info_by_name[path],
                            expanded_bytes_read=expanded_bytes_read,
                            collect=True,
                            manifest=manifest,
                        )
                    )
                    expanded_bytes_read += payload_size
                    assert payload_bytes is not None
                    self._validate_digest(
                        manifest=manifest,
                        path=path,
                        sha256=payload_digest,
                        size_bytes=payload_size,
                        expected=expected_digest,
                    )
                    validated_integrity_paths.add(path)
                    self._validate_json_nesting(
                        payload_bytes,
                        path=path,
                        manifest=manifest,
                    )

                    scanned_row_count = self._count_top_level_array_items(
                        payload_bytes
                    )
                    if scanned_row_count > self.limits.max_payload_rows:
                        raise self._limit_error(
                            "payload_row_limit_exceeded",
                            "Account restore payload exceeds the per-file row limit",
                            manifest=manifest,
                            details={
                                "family": family,
                                "path": path,
                                "rows": scanned_row_count,
                                "max_payload_rows": self.limits.max_payload_rows,
                            },
                        )
                    if (
                        total_payload_rows + scanned_row_count
                        > self.limits.max_total_payload_rows
                    ):
                        raise self._limit_error(
                            "payload_row_limit_exceeded",
                            "Account restore payloads exceed the total row limit",
                            manifest=manifest,
                            details={
                                "family": family,
                                "path": path,
                                "rows_before_payload": total_payload_rows,
                                "payload_rows": scanned_row_count,
                                "max_total_payload_rows": (
                                    self.limits.max_total_payload_rows
                                ),
                            },
                        )
                    total_payload_rows += scanned_row_count

                    try:
                        rows = json.loads(payload_bytes.decode("utf-8"))
                    except Exception as exc:
                        raise self._validation_error(
                            "payload_invalid",
                            f"Payload file {path} is not valid JSON",
                            manifest=manifest,
                            details={"path": path, "reason": str(exc)},
                        ) from exc

                    if not isinstance(rows, list):
                        raise self._validation_error(
                            "payload_invalid",
                            f"Payload file {path} must contain a JSON array",
                            manifest=manifest,
                            details={"path": path},
                        )

                    for index, row in enumerate(rows):
                        if not isinstance(row, dict):
                            raise self._validation_error(
                                "payload_invalid",
                                f"Payload file {path} contains a non-object row",
                                manifest=manifest,
                                details={"path": path, "row_index": index},
                            )

                    declared_count = entity_counts.get(family)
                    if declared_count is None:
                        raise self._validation_error(
                            "manifest_invalid",
                            f"manifest.json is missing entity_counts[{family!r}]",
                            manifest=manifest,
                            details={"family": family},
                        )
                    if int(declared_count) != len(rows):
                        raise self._validation_error(
                            "payload_count_mismatch",
                            f"Entity count for {family} does not match the payload",
                            manifest=manifest,
                            details={
                                "family": family,
                                "declared": int(declared_count),
                                "actual": len(rows),
                            },
                        )
                    payload_rows[family] = rows

                for path, expected in integrity_files.items():
                    if path == "manifest.json" or path in validated_integrity_paths:
                        continue
                    if path not in archive_names:
                        raise self._validation_error(
                            "integrity_missing",
                            f"Archive is missing integrity-covered file: {path}",
                            manifest=manifest,
                            details={"path": path},
                        )
                    body, actual_digest, actual_size = self._read_archive_member(
                        archive,
                        info_by_name[path],
                        expanded_bytes_read=expanded_bytes_read,
                        collect=(
                            schema_version == STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION
                        ),
                        manifest=manifest,
                    )
                    expanded_bytes_read += actual_size
                    self._validate_digest(
                        manifest=manifest,
                        path=path,
                        sha256=actual_digest,
                        size_bytes=actual_size,
                        expected=expected,
                    )
                    if body is not None:
                        bundled_blobs[path] = body

                self._validate_message_origin_claims(
                    manifest=manifest,
                    payload_rows=payload_rows,
                )

                if schema_version in IMPORTED_ORIGIN_ARCHIVE_SCHEMA_VERSIONS:
                    try:
                        _validate_imported_origin_archive(
                            payload_rows, user_id=manifest_user_id
                        )
                    except (ValueError, TypeError, KeyError) as exc:
                        raise self._validation_error(
                            "imported_origin_invalid",
                            "Invalid imported message origin",
                            manifest=manifest,
                        ) from exc
                elif any(
                    _archive_message_has_imported_origin(row)
                    for row in payload_rows["chat_messages"]
                ):
                    raise self._validation_error(
                        "imported_origin_schema_required",
                        "Imported message origin requires account-export.v11",
                        manifest=manifest,
                    )

                if schema_version in OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS:
                    try:
                        _validate_openai_import_archive(
                            payload_rows, user_id=manifest_user_id
                        )
                    except (ValueError, TypeError, KeyError) as exc:
                        raise self._validation_error(
                            "openai_import_source_invalid",
                            "Invalid account-owned logical OpenAI import state",
                            manifest=manifest,
                        ) from exc
                elif _openai_import_state_present(payload_rows) or any(
                    path in archive_names
                    for path in (
                        "entities/openai_import_sources.json",
                        "entities/openai_import_project_groups.json",
                    )
                ):
                    raise self._validation_error(
                        "openai_import_source_schema_required",
                        "OpenAI import sources require account-export.v9",
                        manifest=manifest,
                    )

                self._validate_relationships(
                    manifest=manifest,
                    payload_rows=payload_rows,
                    user_id=manifest_user_id,
                )
                if schema_version == STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION:
                    self._validate_structured_content_archive(
                        manifest=manifest,
                        payload_rows=payload_rows,
                        user_id=manifest_user_id,
                        bundled_blobs=bundled_blobs,
                    )

                return ParsedArchive(
                    manifest=manifest,
                    payload_rows=payload_rows,
                    archive_names=archive_names,
                    integrity_files=dict(integrity_files),
                    archive_includes_blob_coverage=archive_includes_blob_coverage,
                    blob_coverage=blob_coverage,
                    schema_version=schema_version,
                    export_kind=export_kind,
                    user_id=manifest_user_id,
                    bundled_blobs=bundled_blobs,
                )
        except zipfile.BadZipFile as exc:
            raise self._validation_error(
                "invalid_zip",
                "Uploaded file is not a valid ZIP archive",
                details={"reason": str(exc)},
            ) from exc

    def _validate_digest(
        self,
        *,
        manifest: dict[str, Any],
        path: str,
        sha256: str,
        size_bytes: int,
        expected: dict[str, Any],
    ) -> None:
        expected_sha256 = str(expected.get("sha256") or "").strip().lower()
        expected_size = expected.get("size_bytes")
        if expected_sha256 != sha256 or int(expected_size) != size_bytes:
            raise self._validation_error(
                "integrity_mismatch",
                f"Integrity digest mismatch for {path}",
                manifest=manifest,
                details={
                    "path": path,
                    "expected_sha256": expected_sha256,
                    "actual_sha256": sha256,
                    "expected_size_bytes": expected_size,
                    "actual_size_bytes": size_bytes,
                },
            )

    def _validate_message_origin_claims(
        self,
        *,
        manifest: dict[str, Any],
        payload_rows: dict[str, list[dict[str, Any]]],
    ) -> None:
        """Refuse archive-provided native-origin assertions.

        ADR-016 reserves the ``extra_meta.message_origin`` member for the
        protected canonical creation operation. A generic account restore is
        not that operation. An authenticated owner may submit an archive of
        historical conversation content, but that permission is not authority
        over provenance: a valid ZIP, a self-authored checksum, a valid
        manifest, and an internally consistent set of source ids cannot prove
        that an uploaded assertion was ever issued by Codexify's protected
        creation path.

        No accepted, executable, proof-preserving export custody mechanism
        exists yet, so the generic restore fails closed instead of accepting,
        silently stripping, or reissuing the claim. Silently stripping it would
        make the restore appear lossless while discarding provenance the
        archive claimed to carry.

        The check runs during archive validation, before the restore transaction
        begins writing any entity family, so a refused archive leaves the
        account untouched. It applies to every supported archive schema
        version, because every supported version carries ``chat_messages``.
        """
        for index, row in enumerate(payload_rows.get("chat_messages", [])):
            if not _archive_message_has_native_origin_claim(row):
                continue
            raise self._validation_error(
                "native_origin_claim_untrusted",
                "Archive messages may not carry native origin custody or an assertion",
                manifest=manifest,
                details={
                    "family": "chat_messages",
                    "row_index": index,
                    "message_id": row.get("id"),
                },
            )

    def _validate_structured_content_archive(
        self,
        *,
        manifest: dict[str, Any],
        payload_rows: dict[str, list[dict[str, Any]]],
        user_id: str,
        bundled_blobs: dict[str, bytes],
    ) -> None:
        snapshots = self._index_rows(
            payload_rows.get("structured_snapshots", []), "id", manifest
        )
        documents = self._index_rows(
            payload_rows.get("uploaded_documents", []), "id", manifest
        )
        assets = self._index_rows(payload_rows.get("media_assets", []), "id", manifest)
        projects = self._index_rows(payload_rows.get("projects", []), "id", manifest)
        for row in snapshots.values():
            if str(row.get("user_id") or "") != user_id:
                raise self._validation_error(
                    "structured_content_owner_invalid",
                    "Structured snapshot is outside the archive account scope",
                    manifest=manifest,
                )
            receipt = row.get("receipt")
            if (
                not isinstance(receipt, dict)
                or str(receipt.get("account_id") or "") != user_id
                or receipt.get("project_id") != row.get("project_id")
                or type(row.get("document_count")) is not int
                or row.get("document_count", 0) < 1
            ):
                raise self._validation_error(
                    "structured_content_receipt_invalid",
                    "Structured snapshot receipt does not match its account and Project scope",
                    manifest=manifest,
                )
            if row.get("project_id") not in projects and str(
                row.get("project_id")
            ) not in {str(value) for value in projects}:
                raise self._validation_error(
                    "structured_content_project_missing",
                    "Structured snapshot references a missing Project",
                    manifest=manifest,
                )
        mappings = self._index_rows(
            payload_rows.get("structured_document_mappings", []),
            "document_id",
            manifest,
        )
        source_keys: set[tuple[str, str, str]] = set()
        for row in mappings.values():
            if str(row.get("user_id") or "") != user_id:
                raise self._validation_error(
                    "structured_content_owner_invalid",
                    "Structured mapping is outside the archive account scope",
                    manifest=manifest,
                )
            document_id = str(row.get("document_id") or "")
            snapshot_id = str(row.get("snapshot_id") or "")
            if document_id not in documents or snapshot_id not in snapshots:
                raise self._validation_error(
                    "structured_content_relationship_invalid",
                    "Structured mapping has a missing document or snapshot endpoint",
                    manifest=manifest,
                    details={"document_id": document_id, "snapshot_id": snapshot_id},
                )
            if row.get("project_id") != snapshots[snapshot_id].get("project_id"):
                raise self._validation_error(
                    "structured_content_scope_invalid",
                    "Structured mapping Project does not match its snapshot",
                    manifest=manifest,
                )
            if (
                str(documents[document_id].get("user_id") or "") != user_id
                or documents[document_id].get("project_id") != row.get("project_id")
                or not isinstance(row.get("source_kind"), str)
                or not row.get("source_kind")
                or not isinstance(row.get("source_id"), str)
                or not row.get("source_id")
            ):
                raise self._validation_error(
                    "structured_content_scope_invalid",
                    "Structured mapping does not match document ownership and Project scope",
                    manifest=manifest,
                )
            source_key = (
                snapshot_id,
                str(row.get("source_kind")),
                str(row.get("source_id")),
            )
            if source_key in source_keys:
                raise self._validation_error(
                    "structured_content_relationship_invalid",
                    "Structured mappings contain a duplicate source identity",
                    manifest=manifest,
                )
            source_keys.add(source_key)
        seen_occurrences: set[tuple[str, str]] = set()
        for row in payload_rows.get("structured_attachment_custody", []):
            if str(row.get("user_id") or "") != user_id:
                raise self._validation_error(
                    "structured_content_owner_invalid",
                    "Attachment custody is outside the archive account scope",
                    manifest=manifest,
                )
            document_id = str(row.get("document_id") or "")
            path_hash = str(row.get("path_hash") or "")
            occurrence_key = (document_id, path_hash)
            if (
                not document_id
                or not path_hash
                or occurrence_key in seen_occurrences
                or not isinstance(row.get("occurrence_path"), list)
                or not isinstance(row.get("source_evidence"), dict)
                or not isinstance(row.get("retryable"), bool)
            ):
                raise self._validation_error(
                    "structured_content_occurrence_invalid",
                    "Attachment custody occurrence identity or evidence is invalid",
                    manifest=manifest,
                )
            seen_occurrences.add(occurrence_key)
            if document_id not in mappings:
                raise self._validation_error(
                    "structured_content_relationship_invalid",
                    "Attachment custody references a missing structured document",
                    manifest=manifest,
                )
            if row.get("project_id") != mappings[document_id].get(
                "project_id"
            ) or row.get("state") not in {
                "verified",
                "unavailable",
                "policy_excluded",
                "failed",
            }:
                raise self._validation_error(
                    "structured_content_scope_invalid",
                    "Attachment custody has an invalid scope or outcome token",
                    manifest=manifest,
                )
            asset_id = row.get("asset_id")
            valid_reasons = {
                "external_source",
                "unqualified_origin",
                "source_unavailable",
                "source_continuity_unverified",
                "provider_denied",
                "provider_throttled",
                "transfer_failed",
                "integrity_failed",
                "unsupported_media",
                "budget_exhausted",
                "storage_failed",
            }
            custody_valid = (
                asset_id is not None
                and row.get("verified_at") is not None
                and row.get("reason") is None
                and row.get("retryable") is False
                if row.get("state") == "verified"
                else asset_id is None
                and row.get("verified_at") is None
                and row.get("reason") in valid_reasons
            )
            if not custody_valid:
                raise self._validation_error(
                    "structured_content_custody_invalid",
                    "Attachment custody outcome contradicts its verified-byte evidence",
                    manifest=manifest,
                )
            if asset_id is not None and str(asset_id) not in assets:
                raise self._validation_error(
                    "structured_content_relationship_invalid",
                    "Attachment custody references a missing media asset",
                    manifest=manifest,
                )
            if asset_id is not None and (
                str(assets[str(asset_id)].get("user_id") or "") != user_id
                or assets[str(asset_id)].get("project_id") != row.get("project_id")
            ):
                raise self._validation_error(
                    "structured_content_scope_invalid",
                    "Attachment custody asset does not match its account and Project scope",
                    manifest=manifest,
                )
        mapping_by_doc = mappings
        media_by_asset = assets
        for doc_id, document in documents.items():
            if not str(document.get("src_url") or "").startswith(
                "documents/structured/"
            ):
                continue
            mapping = mapping_by_doc.get(doc_id)
            asset_id = str(document.get("asset_id") or "")
            asset = media_by_asset.get(asset_id)
            blob = document.get("export", {}).get("blob", {})
            payload = bundled_blobs.get(str(blob.get("bundle_path") or ""))
            if (
                mapping is None
                or asset is None
                or payload is None
                or blob.get("status") != "bundled"
            ):
                raise self._validation_error(
                    "structured_body_missing",
                    "Structured document body, asset, or source mapping is missing from the archive",
                    manifest=manifest,
                    details={"document_id": doc_id},
                )
            try:
                body = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise self._validation_error(
                    "structured_body_invalid",
                    "Structured document body is not valid UTF-8 JSON",
                    manifest=manifest,
                    details={"document_id": doc_id},
                ) from exc
            native = body.get("document") if isinstance(body, dict) else None
            if (
                not isinstance(body, dict)
                or body.get("format_version") != 1
                or body.get("document_id") != doc_id
                or body.get("snapshot_id") != mapping.get("snapshot_id")
                or not isinstance(native, dict)
                or native.get("source_id") != mapping.get("source_id")
                or native.get("kind") != mapping.get("source_kind")
            ):
                raise self._validation_error(
                    "structured_body_schema_unsupported",
                    "Structured document body identity or schema is not supported",
                    manifest=manifest,
                    details={"document_id": doc_id},
                )

    def _validate_relationships(
        self,
        *,
        manifest: dict[str, Any],
        payload_rows: dict[str, list[dict[str, Any]]],
        user_id: str,
    ) -> None:
        projects = self._index_rows(payload_rows["projects"], "id", manifest)
        threads = self._index_rows(payload_rows["chat_threads"], "id", manifest)
        messages = self._index_rows(payload_rows["chat_messages"], "id", manifest)
        media_assets = self._index_rows(payload_rows["media_assets"], "id", manifest)
        media_aliases = self._index_rows(payload_rows["media_aliases"], "id", manifest)
        uploaded_documents = self._index_rows(
            payload_rows["uploaded_documents"], "id", manifest
        )
        generated_documents = self._index_rows(
            payload_rows["generated_documents"], "id", manifest
        )
        uploaded_images = self._index_rows(
            payload_rows["uploaded_images"], "id", manifest
        )
        generated_images = self._index_rows(
            payload_rows["generated_images"], "id", manifest
        )
        thread_documents = self._index_rows(
            payload_rows["thread_documents"], "id", manifest
        )
        project_document_links = self._index_rows(
            payload_rows["project_document_links"], "id", manifest
        )

        document_ids_uploaded = set(uploaded_documents)
        document_ids_generated = set(generated_documents)
        document_ids_all = document_ids_uploaded | document_ids_generated
        if document_ids_uploaded & document_ids_generated:
            raise self._validation_error(
                "document_id_ambiguity",
                "Uploaded and generated documents must not share archive IDs",
                manifest=manifest,
                details={
                    "colliding_document_ids": sorted(
                        document_ids_uploaded & document_ids_generated
                    )
                },
            )

        for row in payload_rows["projects"]:
            project_id = row.get("id")
            if project_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "projects rows require an id",
                    manifest=manifest,
                )
            identity_depth = str(row.get("identity_depth") or "light").strip()
            if identity_depth not in {"light", "deep"}:
                raise self._validation_error(
                    "payload_invalid",
                    "projects.identity_depth must be light or deep",
                    manifest=manifest,
                    details={"project_id": project_id},
                )

        for row in payload_rows["chat_threads"]:
            thread_id = row.get("id")
            if thread_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "chat_threads rows require an id",
                    manifest=manifest,
                )
            project_id = row.get("project_id")
            if project_id is not None and project_id not in projects:
                raise self._validation_error(
                    "relationship_missing",
                    "chat_threads.project_id does not reference a restored project",
                    manifest=manifest,
                    details={"thread_id": thread_id, "project_id": project_id},
                )
            parent_id = row.get("parent_id")
            if parent_id is not None and parent_id not in threads:
                raise self._validation_error(
                    "relationship_missing",
                    "chat_threads.parent_id does not reference a restored thread",
                    manifest=manifest,
                    details={"thread_id": thread_id, "parent_id": parent_id},
                )

        thread_ids = set(threads)
        for row in payload_rows["chat_messages"]:
            message_id = row.get("id")
            thread_id = row.get("thread_id")
            if message_id is None or thread_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "chat_messages rows require id and thread_id",
                    manifest=manifest,
                )
            if thread_id not in thread_ids:
                raise self._validation_error(
                    "relationship_missing",
                    "chat_messages.thread_id does not reference a restored thread",
                    manifest=manifest,
                    details={"message_id": message_id, "thread_id": thread_id},
                )

        for row in payload_rows["media_assets"]:
            asset_id = row.get("id")
            project_id = row.get("project_id")
            thread_id = row.get("thread_id")
            if asset_id is None or project_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "media_assets rows require id and project_id",
                    manifest=manifest,
                )
            kind = str(row.get("media_kind") or "").strip()
            provenance = str(row.get("provenance") or "").strip()
            if kind not in {"document", "image", "audio", "video", "other"}:
                raise self._validation_error(
                    "payload_invalid",
                    "media_assets.media_kind is invalid",
                    manifest=manifest,
                    details={"asset_id": asset_id, "media_kind": kind},
                )
            if provenance not in {
                "uploaded",
                "generated",
                "imported",
                "system",
            }:
                raise self._validation_error(
                    "payload_invalid",
                    "media_assets.provenance is invalid",
                    manifest=manifest,
                    details={"asset_id": asset_id, "provenance": provenance},
                )
            if project_id not in projects:
                raise self._validation_error(
                    "relationship_missing",
                    "media_assets.project_id does not reference a restored project",
                    manifest=manifest,
                    details={"asset_id": asset_id, "project_id": project_id},
                )
            if thread_id is not None and thread_id not in thread_ids:
                raise self._validation_error(
                    "relationship_missing",
                    "media_assets.thread_id does not reference a restored thread",
                    manifest=manifest,
                    details={"asset_id": asset_id, "thread_id": thread_id},
                )

        asset_ids = set(media_assets)
        for row in payload_rows["media_aliases"]:
            alias_id = row.get("id")
            asset_id = row.get("asset_id")
            alias_type = str(row.get("alias_type") or "").strip()
            if alias_id is None or asset_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "media_aliases rows require id and asset_id",
                    manifest=manifest,
                )
            if not row.get("alias"):
                raise self._validation_error(
                    "payload_invalid",
                    "media_aliases rows require alias text",
                    manifest=manifest,
                    details={"alias_id": alias_id},
                )
            if alias_type not in {
                "original_name",
                "prompt",
                "user_alias",
                "system_generated",
            }:
                raise self._validation_error(
                    "payload_invalid",
                    "media_aliases.alias_type is invalid",
                    manifest=manifest,
                    details={"alias_id": alias_id, "alias_type": alias_type},
                )
            if asset_id not in asset_ids:
                raise self._validation_error(
                    "relationship_missing",
                    "media_aliases.asset_id does not reference a restored media asset",
                    manifest=manifest,
                    details={"alias_id": alias_id, "asset_id": asset_id},
                )

        for row in payload_rows["uploaded_documents"]:
            document_id = row.get("id")
            project_id = row.get("project_id")
            thread_id = row.get("thread_id")
            asset_id = row.get("asset_id")
            embedding_status = str(row.get("embedding_status") or "").strip()
            if document_id is None or row.get("filename") is None:
                raise self._validation_error(
                    "payload_invalid",
                    "uploaded_documents rows require id and filename",
                    manifest=manifest,
                )
            if embedding_status not in {
                "pending",
                "processing",
                "ready",
                "failed",
            }:
                raise self._validation_error(
                    "payload_invalid",
                    "uploaded_documents.embedding_status is invalid",
                    manifest=manifest,
                    details={
                        "document_id": document_id,
                        "embedding_status": embedding_status,
                    },
                )
            if project_id is not None and project_id not in projects:
                raise self._validation_error(
                    "relationship_missing",
                    "uploaded_documents.project_id does not reference a restored project",
                    manifest=manifest,
                    details={
                        "document_id": document_id,
                        "project_id": project_id,
                    },
                )
            if thread_id is not None and thread_id not in thread_ids:
                raise self._validation_error(
                    "relationship_missing",
                    "uploaded_documents.thread_id does not reference a restored thread",
                    manifest=manifest,
                    details={
                        "document_id": document_id,
                        "thread_id": thread_id,
                    },
                )
            if asset_id is not None and asset_id not in asset_ids:
                raise self._validation_error(
                    "relationship_missing",
                    "uploaded_documents.asset_id does not reference a restored media asset",
                    manifest=manifest,
                    details={"document_id": document_id, "asset_id": asset_id},
                )

        for row in payload_rows["generated_documents"]:
            document_id = row.get("id")
            project_id = row.get("project_id")
            thread_id = row.get("thread_id")
            document_format = str(row.get("format") or "").strip().lower()
            if document_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "generated_documents rows require id",
                    manifest=manifest,
                )
            if project_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "generated_documents rows require project_id",
                    manifest=manifest,
                    details={"document_id": document_id},
                )
            if not row.get("title"):
                raise self._validation_error(
                    "payload_invalid",
                    "generated_documents rows require title",
                    manifest=manifest,
                    details={"document_id": document_id},
                )
            if document_format not in {
                "txt",
                "md",
                "docx",
                "pdf",
                "html",
                "json",
            }:
                raise self._validation_error(
                    "payload_invalid",
                    "generated_documents.format is invalid",
                    manifest=manifest,
                    details={
                        "document_id": document_id,
                        "format": document_format,
                    },
                )
            if project_id is not None and project_id not in projects:
                raise self._validation_error(
                    "relationship_missing",
                    "generated_documents.project_id does not reference a restored project",
                    manifest=manifest,
                    details={
                        "document_id": document_id,
                        "project_id": project_id,
                    },
                )
            if thread_id is not None and thread_id not in thread_ids:
                raise self._validation_error(
                    "relationship_missing",
                    "generated_documents.thread_id does not reference a restored thread",
                    manifest=manifest,
                    details={
                        "document_id": document_id,
                        "thread_id": thread_id,
                    },
                )

        for row in payload_rows["uploaded_images"]:
            image_id = row.get("id")
            project_id = row.get("project_id")
            thread_id = row.get("thread_id")
            asset_id = row.get("asset_id")
            if image_id is None or row.get("filename") is None:
                raise self._validation_error(
                    "payload_invalid",
                    "uploaded_images rows require id and filename",
                    manifest=manifest,
                )
            if project_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "uploaded_images rows require project_id",
                    manifest=manifest,
                    details={"image_id": image_id},
                )
            if thread_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "uploaded_images rows require thread_id",
                    manifest=manifest,
                    details={"image_id": image_id},
                )
            if project_id not in projects:
                raise self._validation_error(
                    "relationship_missing",
                    "uploaded_images.project_id does not reference a restored project",
                    manifest=manifest,
                    details={"image_id": image_id, "project_id": project_id},
                )
            if thread_id not in thread_ids:
                raise self._validation_error(
                    "relationship_missing",
                    "uploaded_images.thread_id does not reference a restored thread",
                    manifest=manifest,
                    details={"image_id": image_id, "thread_id": thread_id},
                )
            if asset_id is not None and asset_id not in asset_ids:
                raise self._validation_error(
                    "relationship_missing",
                    "uploaded_images.asset_id does not reference a restored media asset",
                    manifest=manifest,
                    details={"image_id": image_id, "asset_id": asset_id},
                )

        for row in payload_rows["generated_images"]:
            image_id = row.get("id")
            project_id = row.get("project_id")
            thread_id = row.get("thread_id")
            asset_id = row.get("asset_id")
            if image_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "generated_images rows require id",
                    manifest=manifest,
                )
            if project_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "generated_images rows require project_id",
                    manifest=manifest,
                    details={"image_id": image_id},
                )
            if thread_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "generated_images rows require thread_id",
                    manifest=manifest,
                    details={"image_id": image_id},
                )
            if project_id not in projects:
                raise self._validation_error(
                    "relationship_missing",
                    "generated_images.project_id does not reference a restored project",
                    manifest=manifest,
                    details={"image_id": image_id, "project_id": project_id},
                )
            if thread_id not in thread_ids:
                raise self._validation_error(
                    "relationship_missing",
                    "generated_images.thread_id does not reference a restored thread",
                    manifest=manifest,
                    details={"image_id": image_id, "thread_id": thread_id},
                )
            if asset_id is not None and asset_id not in asset_ids:
                raise self._validation_error(
                    "relationship_missing",
                    "generated_images.asset_id does not reference a restored media asset",
                    manifest=manifest,
                    details={"image_id": image_id, "asset_id": asset_id},
                )

        for row in payload_rows["thread_documents"]:
            link_id = row.get("id")
            thread_id = row.get("thread_id")
            document_id = row.get("document_id")
            relation = str(row.get("relation") or "").strip()
            if link_id is None or thread_id is None or document_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "thread_documents rows require id, thread_id, and document_id",
                    manifest=manifest,
                )
            if thread_id not in thread_ids:
                raise self._validation_error(
                    "relationship_missing",
                    "thread_documents.thread_id does not reference a restored thread",
                    manifest=manifest,
                    details={"link_id": link_id, "thread_id": thread_id},
                )
            if relation not in {"autosave", "attached", "reference"}:
                raise self._validation_error(
                    "payload_invalid",
                    "thread_documents.relation is invalid",
                    manifest=manifest,
                    details={"link_id": link_id, "relation": relation},
                )
            if document_id not in document_ids_all:
                raise self._validation_error(
                    "relationship_missing",
                    "thread_documents.document_id does not reference a restored document",
                    manifest=manifest,
                    details={"link_id": link_id, "document_id": document_id},
                )

        for row in payload_rows["project_document_links"]:
            link_id = row.get("id")
            project_id = row.get("project_id")
            document_id = row.get("document_id")
            document_type = str(row.get("document_type") or "").strip()
            if link_id is None or project_id is None or document_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "project_document_links rows require id, project_id, and document_id",
                    manifest=manifest,
                )
            if project_id not in projects:
                raise self._validation_error(
                    "relationship_missing",
                    "project_document_links.project_id does not reference a restored project",
                    manifest=manifest,
                    details={"link_id": link_id, "project_id": project_id},
                )
            if document_type not in {"uploaded", "generated"}:
                raise self._validation_error(
                    "payload_invalid",
                    "project_document_links.document_type is invalid",
                    manifest=manifest,
                    details={
                        "link_id": link_id,
                        "document_type": document_type,
                    },
                )
            if document_type == "uploaded" and document_id not in document_ids_uploaded:
                raise self._validation_error(
                    "relationship_missing",
                    "project_document_links.document_id does not match an uploaded document",
                    manifest=manifest,
                    details={"link_id": link_id, "document_id": document_id},
                )
            if (
                document_type == "generated"
                and document_id not in document_ids_generated
            ):
                raise self._validation_error(
                    "relationship_missing",
                    "project_document_links.document_id does not match a generated document",
                    manifest=manifest,
                    details={"link_id": link_id, "document_id": document_id},
                )

        proposal_rows = self._index_rows(
            payload_rows["extension_proposals"], "proposal_id", manifest
        )
        decision_rows = self._index_rows(
            payload_rows["extension_install_gate_decisions"],
            "decision_id",
            manifest,
        )
        registry_rows = self._index_rows(
            payload_rows["extension_registry_entries"],
            "registry_id",
            manifest,
        )
        binding_rows = self._index_rows(
            payload_rows["extension_install_bindings"],
            "binding_id",
            manifest,
        )
        for row in payload_rows["extension_proposals"]:
            proposal_id = row.get("proposal_id")
            account_id = str(row.get("account_id") or "").strip()
            if not proposal_id or not account_id:
                raise self._validation_error(
                    "payload_invalid",
                    "extension_proposals rows require proposal_id and account_id",
                    manifest=manifest,
                    details={"proposal_id": proposal_id},
                )
            if account_id != user_id:
                raise self._validation_error(
                    "user_mismatch",
                    "extension_proposals.account_id does not match the archive user",
                    status_code=403,
                    manifest=manifest,
                    details={
                        "proposal_id": proposal_id,
                        "archive_user_id": user_id,
                        "row_account_id": account_id,
                    },
                )

        for row in payload_rows["extension_install_gate_decisions"]:
            decision_id = row.get("decision_id")
            proposal_id = row.get("proposal_id")
            account_id = str(row.get("account_id") or "").strip()
            decision_token = str(row.get("decision_token") or "").strip()
            if not decision_id or not proposal_id or not account_id:
                raise self._validation_error(
                    "payload_invalid",
                    "extension_install_gate_decisions rows require decision_id, proposal_id, and account_id",
                    manifest=manifest,
                    details={"decision_id": decision_id},
                )
            if account_id != user_id:
                raise self._validation_error(
                    "user_mismatch",
                    "extension_install_gate_decisions.account_id does not match the archive user",
                    status_code=403,
                    manifest=manifest,
                    details={
                        "decision_id": decision_id,
                        "archive_user_id": user_id,
                        "row_account_id": account_id,
                    },
                )
            if decision_token not in {
                InstallGateDecisionToken.APPROVED.value,
                InstallGateDecisionToken.REJECTED.value,
            }:
                raise self._validation_error(
                    "payload_invalid",
                    "extension_install_gate_decisions.decision_token is invalid",
                    manifest=manifest,
                    details={
                        "decision_id": decision_id,
                        "decision_token": decision_token,
                    },
                )
            if proposal_id not in proposal_rows:
                raise self._validation_error(
                    "relationship_missing",
                    "extension_install_gate_decisions.proposal_id does not reference a restored proposal",
                    manifest=manifest,
                    details={
                        "decision_id": decision_id,
                        "proposal_id": proposal_id,
                    },
                )
            requested_permissions = row.get("requested_permissions_json")
            approved_permissions = row.get("approved_permissions_json")
            if not isinstance(requested_permissions, list) or not isinstance(
                approved_permissions, list
            ):
                raise self._validation_error(
                    "payload_invalid",
                    "extension_install_gate_decisions permission snapshots must be arrays",
                    manifest=manifest,
                    details={"decision_id": decision_id},
                )

        for row in payload_rows["extension_registry_entries"]:
            registry_id = row.get("registry_id")
            proposal_id = row.get("proposal_id")
            decision_id = row.get("decision_id")
            account_id = str(row.get("account_id") or "").strip()
            status_token = str(row.get("status_token") or "").strip()
            target_surface = str(row.get("target_surface_token") or "").strip()
            scope_token = str(row.get("scope_token") or "").strip()
            manifest_snapshot = row.get("manifest_snapshot_json")
            requested_permissions = row.get("requested_permissions_json")
            approved_permissions = row.get("approved_permissions_json")
            registration_metadata = row.get("registration_metadata_json")
            provenance_json = row.get("provenance_json")
            provenance_class = str(row.get("provenance_class_token") or "").strip()
            if not registry_id or not proposal_id or not decision_id or not account_id:
                raise self._validation_error(
                    "payload_invalid",
                    "extension_registry_entries rows require registry_id, proposal_id, decision_id, and account_id",
                    manifest=manifest,
                    details={"registry_id": registry_id},
                )
            if account_id != user_id:
                raise self._validation_error(
                    "user_mismatch",
                    "extension_registry_entries.account_id does not match the archive user",
                    status_code=403,
                    manifest=manifest,
                    details={
                        "registry_id": registry_id,
                        "archive_user_id": user_id,
                        "row_account_id": account_id,
                    },
                )
            if status_token not in {
                CapabilityRegistryStatus.REGISTERED.value,
                CapabilityRegistryStatus.SUSPENDED.value,
                CapabilityRegistryStatus.RETIRED.value,
                CapabilityRegistryStatus.ARCHIVED.value,
            }:
                raise self._validation_error(
                    "payload_invalid",
                    "extension_registry_entries.status_token is invalid",
                    manifest=manifest,
                    details={
                        "registry_id": registry_id,
                        "status_token": status_token,
                    },
                )
            if provenance_class not in {
                CapabilityEntryProvenanceClass.PROPOSAL_APPROVAL.value,
            }:
                raise self._validation_error(
                    "payload_invalid",
                    "extension_registry_entries.provenance_class_token is invalid",
                    manifest=manifest,
                    details={
                        "registry_id": registry_id,
                        "provenance_class_token": provenance_class,
                    },
                )
            if proposal_id not in proposal_rows:
                raise self._validation_error(
                    "relationship_missing",
                    "extension_registry_entries.proposal_id does not reference a restored proposal",
                    manifest=manifest,
                    details={
                        "registry_id": registry_id,
                        "proposal_id": proposal_id,
                    },
                )
            if decision_id not in decision_rows:
                raise self._validation_error(
                    "relationship_missing",
                    "extension_registry_entries.decision_id does not reference a restored decision",
                    manifest=manifest,
                    details={
                        "registry_id": registry_id,
                        "decision_id": decision_id,
                    },
                )
            if decision_rows[decision_id].get("proposal_id") != proposal_id:
                raise self._validation_error(
                    "relationship_missing",
                    "extension_registry_entries.decision_id does not match the proposed extension",
                    manifest=manifest,
                    details={
                        "registry_id": registry_id,
                        "decision_id": decision_id,
                        "proposal_id": proposal_id,
                    },
                )
            if manifest_snapshot is None or not isinstance(manifest_snapshot, dict):
                raise self._validation_error(
                    "payload_invalid",
                    "extension_registry_entries.manifest_snapshot_json must be an object",
                    manifest=manifest,
                    details={"registry_id": registry_id},
                )
            if not isinstance(requested_permissions, list) or not isinstance(
                approved_permissions, list
            ):
                raise self._validation_error(
                    "payload_invalid",
                    "extension_registry_entries permission snapshots must be arrays",
                    manifest=manifest,
                    details={"registry_id": registry_id},
                )
            if not isinstance(registration_metadata, dict) or not isinstance(
                provenance_json, dict
            ):
                raise self._validation_error(
                    "payload_invalid",
                    "extension_registry_entries metadata payloads must be objects",
                    manifest=manifest,
                    details={"registry_id": registry_id},
                )
            if not target_surface or not scope_token:
                raise self._validation_error(
                    "payload_invalid",
                    "extension_registry_entries require target_surface_token and scope_token",
                    manifest=manifest,
                    details={"registry_id": registry_id},
                )

        for row in binding_rows.values():
            binding_id = row.get("binding_id")
            registry_id = row.get("registry_entry_id")
            proposal_id = row.get("proposal_id")
            account_id = str(row.get("account_id") or "").strip()
            scope_token = str(row.get("scope_token") or "").strip()
            status_token = str(row.get("binding_status_token") or "").strip()
            project_id = row.get("project_id")
            profile_id = row.get("profile_id")
            account_scope_target_id = row.get("account_scope_target_id")
            bind_notes = row.get("bind_notes_json")
            bind_metadata = row.get("bind_metadata_json")
            unbind_metadata = row.get("unbind_metadata_json")
            if not binding_id or not registry_id or not proposal_id or not account_id:
                raise self._validation_error(
                    "payload_invalid",
                    "extension_install_bindings rows require binding_id, registry_entry_id, proposal_id, and account_id",
                    manifest=manifest,
                    details={"binding_id": binding_id},
                )
            if account_id != user_id:
                raise self._validation_error(
                    "user_mismatch",
                    "extension_install_bindings.account_id does not match the archive user",
                    status_code=403,
                    manifest=manifest,
                    details={
                        "binding_id": binding_id,
                        "archive_user_id": user_id,
                        "row_account_id": account_id,
                    },
                )
            if registry_id not in registry_rows:
                raise self._validation_error(
                    "relationship_missing",
                    "extension_install_bindings.registry_entry_id does not reference a restored registry entry",
                    manifest=manifest,
                    details={
                        "binding_id": binding_id,
                        "registry_entry_id": registry_id,
                    },
                )
            if proposal_id not in proposal_rows:
                raise self._validation_error(
                    "relationship_missing",
                    "extension_install_bindings.proposal_id does not reference a restored proposal",
                    manifest=manifest,
                    details={
                        "binding_id": binding_id,
                        "proposal_id": proposal_id,
                    },
                )
            if registry_rows[registry_id].get("proposal_id") != proposal_id:
                raise self._validation_error(
                    "relationship_missing",
                    "extension_install_bindings.registry_entry_id does not match the originating proposal",
                    manifest=manifest,
                    details={
                        "binding_id": binding_id,
                        "registry_entry_id": registry_id,
                        "proposal_id": proposal_id,
                    },
                )
            if scope_token not in EXTENSION_INSTALL_BINDING_SCOPES:
                raise self._validation_error(
                    "payload_invalid",
                    "extension_install_bindings.scope_token is invalid",
                    manifest=manifest,
                    details={
                        "binding_id": binding_id,
                        "scope_token": scope_token,
                    },
                )
            if status_token not in EXTENSION_INSTALL_BINDING_STATUSES:
                raise self._validation_error(
                    "payload_invalid",
                    "extension_install_bindings.binding_status_token is invalid",
                    manifest=manifest,
                    details={
                        "binding_id": binding_id,
                        "binding_status_token": status_token,
                    },
                )
            if (
                status_token == ExtensionInstallBindingStatus.UNBOUND.value
                and row.get("unbound_at") is None
            ):
                raise self._validation_error(
                    "payload_invalid",
                    "unbound extension_install_bindings rows require unbound_at",
                    manifest=manifest,
                    details={"binding_id": binding_id},
                )
            if scope_token == ExtensionInstallBindingScope.PROJECT.value:
                if (
                    project_id is None
                    or profile_id is not None
                    or account_scope_target_id is not None
                ):
                    raise self._validation_error(
                        "payload_invalid",
                        "project-scoped bindings require project_id and must not carry profile or account scope targets",
                        manifest=manifest,
                        details={"binding_id": binding_id},
                    )
            elif scope_token == ExtensionInstallBindingScope.PROFILE.value:
                if (
                    profile_id is None
                    or project_id is not None
                    or account_scope_target_id is not None
                ):
                    raise self._validation_error(
                        "payload_invalid",
                        "profile-scoped bindings require profile_id and must not carry project or account scope targets",
                        manifest=manifest,
                        details={"binding_id": binding_id},
                    )
            elif scope_token == ExtensionInstallBindingScope.ACCOUNT.value:
                if (
                    account_scope_target_id is None
                    or project_id is not None
                    or profile_id is not None
                ):
                    raise self._validation_error(
                        "payload_invalid",
                        "account-scoped bindings require account_scope_target_id and must not carry project or profile targets",
                        manifest=manifest,
                        details={"binding_id": binding_id},
                    )
            if not isinstance(bind_notes, dict):
                raise self._validation_error(
                    "payload_invalid",
                    "extension_install_bindings.bind_notes_json must be an object",
                    manifest=manifest,
                    details={"binding_id": binding_id},
                )
            if not isinstance(bind_metadata, dict):
                raise self._validation_error(
                    "payload_invalid",
                    "extension_install_bindings.bind_metadata_json must be an object",
                    manifest=manifest,
                    details={"binding_id": binding_id},
                )
            if not isinstance(unbind_metadata, dict):
                raise self._validation_error(
                    "payload_invalid",
                    "extension_install_bindings.unbind_metadata_json must be an object",
                    manifest=manifest,
                    details={"binding_id": binding_id},
                )
            source_thread_id = row.get("source_thread_id")
            source_message_id = row.get("source_message_id")
            if source_thread_id is None or source_message_id is None:
                raise self._validation_error(
                    "payload_invalid",
                    "extension_install_bindings require source_thread_id and source_message_id lineage snapshots",
                    manifest=manifest,
                    details={"binding_id": binding_id},
                )
            if registry_rows[registry_id].get("source_thread_id") != source_thread_id:
                raise self._validation_error(
                    "relationship_missing",
                    "extension_install_bindings.source_thread_id does not match the registry entry lineage",
                    manifest=manifest,
                    details={"binding_id": binding_id},
                )
            if registry_rows[registry_id].get("source_message_id") != source_message_id:
                raise self._validation_error(
                    "relationship_missing",
                    "extension_install_bindings.source_message_id does not match the registry entry lineage",
                    manifest=manifest,
                    details={"binding_id": binding_id},
                )

        if "persona_profiles" in payload_rows:
            self._validate_persona_profiles(
                manifest=manifest,
                payload_rows=payload_rows,
                user_id=user_id,
            )
        payload_rows["chat_threads"] = self._prepare_thread_profile_pins(
            manifest=manifest, payload_rows=payload_rows, user_id=user_id
        )

    def _prepare_thread_profile_pins(
        self,
        *,
        manifest: dict[str, Any],
        payload_rows: dict[str, list[dict[str, Any]]],
        user_id: str,
    ) -> list[dict[str, Any]]:
        """Validate pins before writes; normalize historical archive omissions.

        Derivation consults only this validated archive, never the receiving
        database's current profiles. Explicit NULL remains revisionless.
        """
        profiles = {row["id"]: row for row in payload_rows.get("persona_profiles", [])}
        bindings = {
            row["profile_id"]: row
            for row in payload_rows.get("persona_profile_bindings", [])
        }
        revision_keys = {
            (row["profile_id"], row["revision"])
            for row in payload_rows.get("persona_profile_revisions", [])
        }
        normalized = []
        for original in payload_rows["chat_threads"]:
            row = dict(original)
            profile_id = row.get("active_profile_id")
            if profile_id is not None and not isinstance(profile_id, str):
                raise self._validation_error(
                    "payload_invalid",
                    "Thread active_profile_id must be a string or null",
                    manifest=manifest,
                    details={"thread_id": row.get("id")},
                )
            if manifest.get("schema_version") not in (
                MANIFEST_SCHEMA_VERSION,
                *OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS,
            ):
                row["active_profile_revision"] = None
            elif "active_profile_revision" not in row:
                row["active_profile_revision"] = None
                metadata = row.get("metadata") or {}
                overrides = (
                    metadata.get("profile_overrides")
                    if isinstance(metadata, dict)
                    else None
                )
                if (
                    profile_id in profiles
                    and bindings.get(profile_id, {}).get("owner_account_id") == user_id
                    and row.get("user_id") == user_id
                    and not (isinstance(overrides, dict) and profile_id in overrides)
                ):
                    current = profiles[profile_id]["current_revision"]
                    if (profile_id, current) in revision_keys:
                        row["active_profile_revision"] = current
            revision = row.get("active_profile_revision")
            if revision is not None and (
                type(revision) is not int
                or revision <= 0
                or row.get("user_id") != user_id
                or bindings.get(profile_id, {}).get("owner_account_id") != user_id
                or (profile_id, revision) not in revision_keys
            ):
                raise self._validation_error(
                    "persona_thread_revision_unavailable",
                    "Thread Persona Profile revision is unavailable in this account archive",
                    manifest=manifest,
                    details={"thread_id": row.get("id")},
                )
            normalized.append(row)
        return normalized

    def _validate_persona_profiles(
        self,
        *,
        manifest: dict[str, Any],
        payload_rows: dict[str, list[dict[str, Any]]],
        user_id: str,
    ) -> None:
        profiles = self._index_rows(payload_rows["persona_profiles"], "id", manifest)
        bindings = self._index_rows(
            payload_rows["persona_profile_bindings"],
            "profile_id",
            manifest,
        )
        revision_keys: set[tuple[str, int]] = set()

        for profile_id, row in profiles.items():
            try:
                current_revision = int(row.get("current_revision"))
            except (TypeError, ValueError) as exc:
                raise self._validation_error(
                    "payload_invalid",
                    "persona_profiles.current_revision must be a positive integer",
                    manifest=manifest,
                    details={"profile_id": profile_id},
                ) from exc
            if current_revision <= 0 or any(
                row.get(field) is None for field in ("created_at", "updated_at")
            ):
                raise self._validation_error(
                    "payload_invalid",
                    "persona_profiles rows require a positive current_revision and timestamps",
                    manifest=manifest,
                    details={"profile_id": profile_id},
                )

        for row in payload_rows["persona_profile_revisions"]:
            profile_id = str(row.get("profile_id") or "").strip()
            try:
                revision_number = int(row.get("revision"))
                persona_manifest = manifest_revisions.validate_python(
                    row.get("manifest_json")
                )
            except Exception as exc:
                raise self._validation_error(
                    "persona_manifest_invalid",
                    "Persona Profile revision contains an invalid canonical manifest",
                    manifest=manifest,
                    details={"profile_id": profile_id},
                ) from exc
            key = (profile_id, revision_number)
            if key in revision_keys:
                raise self._validation_error(
                    "duplicate_ids",
                    "Archive contains duplicate Persona Profile revisions",
                    manifest=manifest,
                    details={"profile_id": profile_id, "revision": revision_number},
                )
            if profile_id not in profiles:
                raise self._validation_error(
                    "relationship_missing",
                    "Persona Profile revision does not reference an exported profile",
                    manifest=manifest,
                    details={"profile_id": profile_id, "revision": revision_number},
                )
            if (
                revision_number <= 0
                or persona_manifest.profile_identity != profile_id
                or persona_manifest.revision != revision_number
                or persona_manifest.api_version
                != str(row.get("api_version") or "").strip()
                or row.get("created_at") is None
            ):
                raise self._validation_error(
                    "persona_revision_mismatch",
                    "Persona Profile revision metadata does not match its manifest",
                    manifest=manifest,
                    details={"profile_id": profile_id, "revision": revision_number},
                )
            revision_keys.add(key)

        if set(bindings) != set(profiles):
            raise self._validation_error(
                "persona_binding_mismatch",
                "Every exported Persona Profile must have exactly one account binding",
                manifest=manifest,
            )
        for profile_id, row in bindings.items():
            owner_account_id = str(row.get("owner_account_id") or "").strip()
            if owner_account_id != user_id:
                raise self._validation_error(
                    "user_mismatch",
                    "Persona Profile binding owner does not match the archive user",
                    status_code=403,
                    manifest=manifest,
                    details={
                        "profile_id": profile_id,
                        "archive_user_id": user_id,
                        "row_account_id": owner_account_id,
                    },
                )
            if any(row.get(field) is None for field in ("created_at", "updated_at")):
                raise self._validation_error(
                    "payload_invalid",
                    "persona_profile_bindings rows require timestamps",
                    manifest=manifest,
                    details={"profile_id": profile_id},
                )

        for profile_id, row in profiles.items():
            if (profile_id, int(row["current_revision"])) not in revision_keys:
                raise self._validation_error(
                    "persona_current_revision_missing",
                    "Persona Profile current_revision is absent from immutable history",
                    manifest=manifest,
                    details={
                        "profile_id": profile_id,
                        "current_revision": row["current_revision"],
                    },
                )

    def _index_rows(
        self,
        rows: list[dict[str, Any]],
        key_name: str,
        manifest: dict[str, Any],
    ) -> dict[Any, dict[str, Any]]:
        indexed: dict[Any, dict[str, Any]] = {}
        for index, row in enumerate(rows):
            key = row.get(key_name)
            if key is None:
                raise self._validation_error(
                    "payload_invalid",
                    f"{manifest.get('export_kind')} payload row is missing {key_name}",
                    manifest=manifest,
                    details={"row_index": index, "key_name": key_name},
                )
            if key in indexed:
                raise self._validation_error(
                    "duplicate_ids",
                    "Archive contains duplicate row IDs",
                    manifest=manifest,
                    details={"key_name": key_name, "duplicate_id": key},
                )
            indexed[key] = row
        return indexed

    def _rehydrate(
        self, parsed: ParsedArchive
    ) -> tuple[list[dict[str, Any]], dict[str, int]]:
        counts = _zero_counts()
        family_reports: list[FamilyRestoreReport] = []
        unresolved_rows: list[dict[str, Any]] = []
        if isinstance(parsed.blob_coverage, dict):
            maybe_rows = parsed.blob_coverage.get("unresolved_rows") or []
            if isinstance(maybe_rows, list):
                unresolved_rows = [row for row in maybe_rows if isinstance(row, dict)]
        unresolved_by_family = Counter(
            family
            for family in (
                str(row.get("family") or "").strip() for row in unresolved_rows
            )
            if family
        )

        restore_memory = parsed.schema_version in RESTORE_PLAN_FAMILIES_BY_SCHEMA

        def _call_restore(
            method_name: str,
            rows: list[dict[str, Any]],
            conn: Any | None,
            **kwargs: Any,
        ) -> dict[str, Any]:
            helper = getattr(self.db, method_name, None)
            if not callable(helper):
                raise AccountRestoreError(
                    f"Restore helper {method_name} is not available on {type(self.db).__name__}",
                    code="restore_helper_missing",
                    status_code=500,
                    validated=True,
                    schema_version=parsed.schema_version,
                    export_kind=parsed.export_kind,
                    archive_includes_blob_coverage=parsed.archive_includes_blob_coverage,
                    blob_coverage=parsed.blob_coverage,
                    families=[report.to_dict() for report in family_reports],
                    counts=dict(counts),
                    notes=[
                        "Archive validation succeeded before restore began.",
                    ],
                )
            if conn is None:
                # Even legacy helpers must not commit unrelated rows before
                # a memory conflict can roll back the entire restore.
                if restore_memory:
                    raise self._v4_connection_required_error(
                        parsed=parsed,
                        family_reports=family_reports,
                        counts=counts,
                    )
                result = helper(rows, **kwargs)
            else:
                result = helper(rows, conn=conn, **kwargs)
            if not isinstance(result, dict):
                raise AccountRestoreError(
                    f"Restore helper {method_name} must return a mapping of counts",
                    code="restore_helper_invalid",
                    status_code=500,
                    validated=True,
                    schema_version=parsed.schema_version,
                    export_kind=parsed.export_kind,
                    archive_includes_blob_coverage=parsed.archive_includes_blob_coverage,
                    blob_coverage=parsed.blob_coverage,
                    families=[report.to_dict() for report in family_reports],
                    counts=dict(counts),
                )
            return result

        def _record_family(
            family: str, rows: list[dict[str, Any]], result: dict[str, Any]
        ) -> None:
            imported = int(result.get("imported") or 0)
            skipped = int(result.get("skipped") or 0)
            failed = int(result.get("failed") or 0)
            unresolved = int(result.get("unresolved") or 0)
            unresolved += int(unresolved_by_family.get(family, 0))
            payload_rows = len(rows)
            if failed:
                status = "failed"
            elif unresolved:
                status = "unresolved"
            elif payload_rows == 0:
                status = "empty"
            elif imported and skipped:
                status = "partial"
            elif imported:
                status = "imported"
            elif skipped:
                status = "already_present"
            else:
                status = "empty"
            family_report = FamilyRestoreReport(
                family=family,
                status=status,
                payload_rows=payload_rows,
                imported=imported,
                skipped=skipped,
                failed=failed,
                unresolved=unresolved,
            )
            family_reports.append(family_report)
            counts["imported"] += imported
            counts["skipped"] += skipped
            counts["failed"] += failed
            counts["unresolved"] += unresolved

        restore_order = _restore_order_for_schema(parsed.schema_version)
        ordered_rows = {
            "projects": self._sort_projects(parsed.payload_rows["projects"]),
            "chat_threads": self._sort_threads(parsed.payload_rows["chat_threads"]),
            "chat_messages": self._sort_chat_messages(
                parsed.payload_rows["chat_messages"]
            ),
            "media_assets": self._sort_media_assets(
                parsed.payload_rows["media_assets"]
            ),
            "media_aliases": self._sort_media_aliases(
                parsed.payload_rows["media_aliases"]
            ),
            "uploaded_documents": self._sort_documents(
                parsed.payload_rows["uploaded_documents"]
            ),
            "generated_documents": self._sort_documents(
                parsed.payload_rows["generated_documents"]
            ),
            "uploaded_images": self._sort_documents(
                parsed.payload_rows["uploaded_images"]
            ),
            "generated_images": self._sort_documents(
                parsed.payload_rows["generated_images"]
            ),
            "thread_documents": self._sort_thread_documents(
                parsed.payload_rows["thread_documents"]
            ),
            "project_document_links": self._sort_project_document_links(
                parsed.payload_rows["project_document_links"]
            ),
            "extension_proposals": self._sort_extension_proposals(
                parsed.payload_rows["extension_proposals"]
            ),
            "extension_install_gate_decisions": self._sort_extension_install_gate_decisions(
                parsed.payload_rows["extension_install_gate_decisions"]
            ),
            "extension_registry_entries": self._sort_extension_registry_entries(
                parsed.payload_rows["extension_registry_entries"]
            ),
            "extension_install_bindings": self._sort_extension_install_bindings(
                parsed.payload_rows["extension_install_bindings"]
            ),
        }
        if parsed.schema_version == STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION:
            ordered_rows.update(
                {
                    "structured_snapshots": sorted(
                        parsed.payload_rows["structured_snapshots"],
                        key=lambda row: str(row.get("id") or ""),
                    ),
                    "structured_document_mappings": sorted(
                        parsed.payload_rows["structured_document_mappings"],
                        key=lambda row: str(row.get("document_id") or ""),
                    ),
                    "structured_attachment_custody": sorted(
                        parsed.payload_rows["structured_attachment_custody"],
                        key=lambda row: (
                            str(row.get("document_id") or ""),
                            str(row.get("path_hash") or ""),
                        ),
                    ),
                }
            )
        if parsed.schema_version in (
            MANIFEST_SCHEMA_VERSION,
            STAGED_MANIFEST_SCHEMA_VERSION,
            REVISION_MANIFEST_SCHEMA_VERSION,
            REVIEW_REVISION_MANIFEST_SCHEMA_VERSION,
            LIFECYCLE_REVISION_MANIFEST_SCHEMA_VERSION,
            *OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS,
        ):
            ordered_rows.update(
                {
                    "persona_profiles": self._prepare_persona_profiles(
                        parsed.payload_rows["persona_profiles"],
                        parsed.payload_rows["persona_profile_revisions"],
                    ),
                    "persona_profile_revisions": self._sort_persona_revisions(
                        parsed.payload_rows["persona_profile_revisions"]
                    ),
                    "persona_profile_bindings": self._sort_persona_bindings(
                        parsed.payload_rows["persona_profile_bindings"]
                    ),
                }
            )

        openai_import_archive = (
            parsed.schema_version in OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS
        )
        if openai_import_archive:
            for family in ("openai_import_sources", "openai_import_project_groups"):
                ordered_rows[family] = parsed.payload_rows[family]
            if not callable(getattr(self.db, "_connect", None)):
                raise self._v4_connection_required_error(
                    parsed=parsed,
                    family_reports=family_reports,
                    counts=counts,
                )

        try:
            if hasattr(self.db, "_connect") and callable(getattr(self.db, "_connect")):
                with self.db._connect() as conn:  # type: ignore[attr-defined]
                    for family in restore_order:
                        rows = ordered_rows[family]
                        if family == "persona_profile_bindings":
                            result = _call_restore(
                                RESTORE_METHODS[family],
                                rows,
                                conn,
                                target_user_id=parsed.user_id,
                            )
                        elif openai_import_archive and family == "projects":
                            result = _call_restore(
                                RESTORE_METHODS[family],
                                rows,
                                conn,
                                target_user_id=parsed.user_id,
                                include_lifecycle=True,
                            )
                        elif openai_import_archive and family == "chat_messages":
                            if (
                                parsed.schema_version
                                in IMPORTED_ORIGIN_ARCHIVE_SCHEMA_VERSIONS
                            ):
                                rows = [
                                    {
                                        key: value
                                        for key, value in row.items()
                                        if key != "imported_origin_custody"
                                    }
                                    for row in rows
                                ]
                            result = _call_restore(
                                RESTORE_METHODS[family],
                                rows,
                                conn,
                                target_user_id=parsed.user_id,
                            )
                        elif openai_import_archive and family == "chat_threads":
                            result = _call_restore(
                                RESTORE_METHODS[family],
                                rows,
                                conn,
                                include_openai_import_source=True,
                            )
                        else:
                            result = _call_restore(RESTORE_METHODS[family], rows, conn)
                        _record_family(family, rows, result)
                    if restore_memory:
                        self._restore_unified_memory(
                            parsed=parsed,
                            conn=conn,
                            family_reports=family_reports,
                            counts=counts,
                        )
            else:
                for family in restore_order:
                    rows = ordered_rows[family]
                    if family == "persona_profile_bindings":
                        result = _call_restore(
                            RESTORE_METHODS[family],
                            rows,
                            None,
                            target_user_id=parsed.user_id,
                        )
                    else:
                        result = _call_restore(RESTORE_METHODS[family], rows, None)
                    _record_family(family, rows, result)
        except AccountRestoreError:
            raise
        except UnifiedMemoryRestoreConflictError as exc:
            raise self._restore_conflict(
                parsed=parsed,
                family_reports=family_reports,
                counts=counts,
                message=str(exc) or "Canonical memory restore conflict",
                details={
                    "code": getattr(exc, "code", None),
                    "canonical_payload": {
                        family: list(getattr(exc, "details", {}).get(family, []) or [])
                        for family in RESTORE_PLAN_FAMILIES_BY_SCHEMA[
                            parsed.schema_version
                        ]
                    },
                    **(
                        {"details": exc.details}
                        if hasattr(exc, "details") and exc.details
                        else {}
                    ),
                },
            ) from exc
        except UnifiedMemoryRestorePreflightError as exc:
            raise self._restore_conflict(
                parsed=parsed,
                family_reports=family_reports,
                counts=counts,
                message=str(exc) or "Canonical memory preflight failed",
                details={
                    "code": getattr(exc, "code", None),
                    **(
                        {"details": exc.details}
                        if hasattr(exc, "details") and exc.details
                        else {}
                    ),
                },
            ) from exc
        except UnifiedMemoryRestorePersistenceError as exc:
            raise AccountRestoreError(
                str(exc) or "Canonical memory persistence failed",
                code="unified_memory_restore_persistence_failed",
                status_code=500,
                validated=True,
                schema_version=parsed.schema_version,
                export_kind=parsed.export_kind,
                archive_includes_blob_coverage=parsed.archive_includes_blob_coverage,
                blob_coverage=parsed.blob_coverage,
                families=[report.to_dict() for report in family_reports],
                counts=dict(counts),
                notes=[
                    "Archive validation succeeded before restore began.",
                    "Canonical memory persistence failed; the entire transaction was rolled back.",
                ],
                details={
                    "code": getattr(exc, "code", None),
                    **(
                        {"details": exc.details}
                        if hasattr(exc, "details") and exc.details
                        else {}
                    ),
                },
            ) from exc
        except ValueError as exc:
            raise self._restore_conflict(
                parsed=parsed,
                family_reports=family_reports,
                counts=counts,
                message=str(exc),
                details={"reason": str(exc)},
            ) from exc
        except Exception as exc:
            raise AccountRestoreError(
                f"Account metadata restore failed: {exc}",
                code="restore_failed",
                status_code=500,
                validated=True,
                schema_version=parsed.schema_version,
                export_kind=parsed.export_kind,
                archive_includes_blob_coverage=parsed.archive_includes_blob_coverage,
                blob_coverage=parsed.blob_coverage,
                families=[report.to_dict() for report in family_reports],
                counts=dict(counts),
                notes=[
                    "Archive validation succeeded before restore began.",
                ],
                details={"reason": str(exc)},
            ) from exc

        return [report.to_dict() for report in family_reports], counts

    def _restore_conflict(
        self,
        *,
        parsed: ParsedArchive,
        family_reports: list[FamilyRestoreReport],
        counts: dict[str, int],
        message: str,
        details: dict[str, Any],
    ) -> AccountRestoreConflictError:
        if family_reports:
            family_reports = list(family_reports)
            family_reports[-1] = FamilyRestoreReport(
                family=family_reports[-1].family,
                status="failed",
                payload_rows=family_reports[-1].payload_rows,
                imported=family_reports[-1].imported,
                skipped=family_reports[-1].skipped,
                failed=1,
                unresolved=family_reports[-1].unresolved,
            )
        else:
            family_reports = _empty_family_reports(
                _restore_order_for_schema(parsed.schema_version)
            )  # type: ignore[assignment]
        counts = dict(counts)
        counts["failed"] = counts.get("failed", 0) + 1
        return AccountRestoreConflictError(
            message,
            validated=True,
            schema_version=parsed.schema_version,
            export_kind=parsed.export_kind,
            archive_includes_blob_coverage=parsed.archive_includes_blob_coverage,
            blob_coverage=parsed.blob_coverage,
            families=[
                report.to_dict() if isinstance(report, FamilyRestoreReport) else report
                for report in family_reports
            ],
            counts=counts,
            notes=[
                "Archive validation succeeded before restore began.",
                "The archive conflicts with pre-existing rows and was not merged.",
            ],
            details=details,
        )

    def _restore_unified_memory(
        self,
        *,
        parsed: ParsedArchive,
        conn: Any,
        family_reports: list[FamilyRestoreReport],
        counts: dict[str, int],
    ) -> CanonicalMemoryRestoreResult:
        """Restore canonical memory families in the open transaction.

        Reuses the existing UMS-04C-A preflight and UMS-04C-B persistence
        executor. Source-to-target identity maps are identity maps because
        the existing regular restore helpers preserve primary keys via
        ``INSERT ... ON CONFLICT DO NOTHING RETURNING pk``. Project/thread/
        message mapping therefore reduces to ``{id: id}`` for every row
        restored in the regular pass above.
        """
        plan_families = RESTORE_PLAN_FAMILIES_BY_SCHEMA[parsed.schema_version]

        project_map = _build_identity_pk_map(
            parsed.payload_rows.get("projects", []), pk="id"
        )
        thread_map = _build_identity_pk_map(
            parsed.payload_rows.get("chat_threads", []), pk="id"
        )
        message_map = _build_identity_pk_map(
            parsed.payload_rows.get("chat_messages", []), pk="id"
        )

        preflight = UnifiedMemoryRestorePreflight(
            target_account_id=str(parsed.user_id),
            source_account_id=str(parsed.user_id),
            project_map=project_map,
            thread_map=thread_map,
            message_map=message_map,
            schema_version=parsed.schema_version,
        )
        # Let preflight distinguish missing families from explicitly empty ones.
        plan = preflight.plan(parsed.payload_rows)
        # Destination erasure applies even to plans predating archived tombstones.
        _reject_suppressed_replay(conn, plan)
        executor = CanonicalMemoryRestoreExecutor(plan)
        result = executor.execute(conn)

        for family in plan_families:
            imported, skipped, failed, unresolved = _canonical_family_counts(
                family, result
            )
            payload_rows = len(parsed.payload_rows[family])
            if failed:
                status = "failed"
            elif payload_rows == 0:
                status = "empty"
            elif imported and skipped:
                status = "partial"
            elif imported:
                status = "imported"
            elif skipped:
                status = "already_present"
            else:
                status = "empty"
            family_reports.append(
                FamilyRestoreReport(
                    family=family,
                    status=status,
                    payload_rows=payload_rows,
                    imported=imported,
                    skipped=skipped,
                    failed=failed,
                    unresolved=unresolved,
                )
            )
            counts["imported"] += imported
            counts["skipped"] += skipped
            counts["failed"] += failed
            counts["unresolved"] += unresolved

        return result

    def _v4_connection_required_error(
        self,
        *,
        parsed: ParsedArchive,
        family_reports: list[FamilyRestoreReport],
        counts: dict[str, int],
    ) -> AccountRestoreError:
        return AccountRestoreError(
            "v4 canonical memory restore requires a database connection",
            code="v4_database_connection_required",
            status_code=500,
            validated=True,
            schema_version=parsed.schema_version,
            export_kind=parsed.export_kind,
            archive_includes_blob_coverage=parsed.archive_includes_blob_coverage,
            blob_coverage=parsed.blob_coverage,
            families=[report.to_dict() for report in family_reports],
            counts=dict(counts),
            notes=[
                "Archive validation succeeded before restore began.",
                "v4 unified-memory canonical restore requires a database "
                "connection because it executes in the same transaction as "
                "the regular restore.",
            ],
        )

    def _build_success_report(
        self,
        parsed: ParsedArchive,
        families: list[dict[str, Any]],
        counts: dict[str, int],
    ) -> dict[str, Any]:
        structured_archive = (
            parsed.schema_version == STRUCTURED_CONTENT_MANIFEST_SCHEMA_VERSION
        )
        notes = (
            [
                "Structured content and verified bundled binaries were restored through the canonical account archive.",
                "Historical import evidence was restored as descriptive data; no import execution authority was restored.",
            ]
            if structured_archive
            else [
                "Metadata restore only; blob restoration is not implemented for this archive schema.",
                "Bundled blob files were validated against manifest digests and not written back to storage.",
            ]
        )
        if parsed.schema_version in IMPORTED_ORIGIN_ARCHIVE_SCHEMA_VERSIONS and any(
            _archive_message_has_imported_origin(row)
            for row in parsed.payload_rows["chat_messages"]
        ):
            notes.append(
                "Imported origin assertions were retained as descriptive evidence. "
                "Trusted local imported verification cannot be restored from this archive."
            )
        if parsed.blob_coverage.get("missing_families"):
            notes.append(
                "The archive manifest reports incomplete blob coverage; unresolved blob rows were validated only."
            )
        if parsed.blob_coverage.get("unresolved_rows"):
            notes.append(
                "Some bundled blob rows remain unresolved in this slice; metadata was restored without blob write-back."
            )
        return {
            "ok": True,
            "schema_version": parsed.schema_version,
            "export_kind": parsed.export_kind,
            "validated": True,
            "metadata_restore_only": not structured_archive,
            "blob_restore_supported": structured_archive,
            "archive_includes_blob_coverage": parsed.archive_includes_blob_coverage,
            "blob_coverage": {
                **parsed.blob_coverage,
                "validated_only": not structured_archive,
            },
            "families": families,
            "counts": counts,
            "notes": notes,
        }

    def _sort_projects(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(rows, key=lambda row: (_sort_text(row.get("id")),))

    def _sort_threads(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        indexed: dict[Any, dict[str, Any]] = {row.get("id"): row for row in rows}
        order: list[dict[str, Any]] = []
        visiting: set[Any] = set()
        visited: set[Any] = set()

        def visit(thread_id: Any) -> None:
            if thread_id in visited:
                return
            if thread_id in visiting:
                raise ValueError("chat_threads contains a cycle")
            row = indexed.get(thread_id)
            if row is None:
                raise ValueError(f"chat_threads row {thread_id!r} missing")
            visiting.add(thread_id)
            parent_id = row.get("parent_id")
            if parent_id is not None:
                visit(parent_id)
            visiting.remove(thread_id)
            visited.add(thread_id)
            order.append(row)

        for thread_id in sorted(
            indexed,
            key=lambda value: (
                _sort_text(indexed[value].get("created_at")),
                _sort_text(value),
            ),
        ):
            visit(thread_id)
        return order

    def _sort_chat_messages(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (
                _sort_text(row.get("thread_id")),
                _sort_text(row.get("event_at") or row.get("created_at")),
                _sort_text(row.get("id")),
            ),
        )

    def _sort_media_assets(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (
                _sort_text(row.get("ingested_at")),
                _sort_text(row.get("id")),
            ),
        )

    def _sort_media_aliases(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (
                _sort_text(row.get("asset_id")),
                _sort_text(row.get("created_at")),
                _sort_text(row.get("id")),
            ),
        )

    def _sort_documents(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (
                _sort_text(row.get("created_at")),
                _sort_text(row.get("id")),
            ),
        )

    def _sort_thread_documents(
        self, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (
                _sort_text(row.get("thread_id")),
                _sort_text(row.get("created_at")),
                _sort_text(row.get("id")),
            ),
        )

    def _sort_project_document_links(
        self, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (
                _sort_text(row.get("project_id")),
                _sort_text(row.get("attached_at")),
                _sort_text(row.get("id")),
            ),
        )

    def _sort_extension_proposals(
        self, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (
                _sort_text(row.get("created_at")),
                _sort_text(row.get("proposal_id") or row.get("id")),
            ),
        )

    def _sort_extension_install_gate_decisions(
        self, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (
                _sort_text(row.get("created_at")),
                _sort_text(row.get("decision_id") or row.get("id")),
            ),
        )

    def _sort_extension_registry_entries(
        self, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (
                _sort_text(row.get("created_at")),
                _sort_text(row.get("registry_id") or row.get("id")),
            ),
        )

    def _sort_extension_install_bindings(
        self, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (
                _sort_text(row.get("created_at")),
                _sort_text(row.get("binding_id") or row.get("id")),
            ),
        )

    def _prepare_persona_profiles(
        self,
        profiles: list[dict[str, Any]],
        revisions: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        revisions_by_key = {
            (str(row["profile_id"]), int(row["revision"])): row for row in revisions
        }
        prepared: list[dict[str, Any]] = []
        for profile in profiles:
            profile_id = str(profile["id"])
            current_revision = int(profile["current_revision"])
            revision_row = revisions_by_key[(profile_id, current_revision)]
            persona_manifest = manifest_revisions.validate_python(
                revision_row["manifest_json"]
            )
            provider, model, temperature = model_projection(persona_manifest)
            prepared.append(
                {
                    "id": profile_id,
                    "name": persona_manifest.identity.name,
                    "system_prompt": persona_manifest.prompt.system_prompt,
                    "model_provider": provider,
                    "model_id": model,
                    "temperature": temperature,
                    "current_revision": current_revision,
                    "created_at": profile["created_at"],
                    "updated_at": profile["updated_at"],
                }
            )
        return sorted(prepared, key=lambda row: _sort_text(row["id"]))

    def _sort_persona_revisions(
        self, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (
                _sort_text(row.get("profile_id")),
                int(row.get("revision") or 0),
            ),
        )

    def _sort_persona_bindings(
        self, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        return sorted(rows, key=lambda row: _sort_text(row.get("profile_id")))

    def _validation_error(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        manifest: dict[str, Any] | None = None,
        details: dict[str, Any] | None = None,
    ) -> AccountRestoreValidationError:
        schema_version = None
        export_kind = None
        archive_includes_blob_coverage = False
        blob_coverage = _empty_blob_coverage()
        if isinstance(manifest, dict):
            schema_version = str(manifest.get("schema_version") or None)
            export_kind = str(manifest.get("export_kind") or None)
            blob = manifest.get("blob_coverage")
            if isinstance(blob, dict):
                blob_coverage = {**blob, "validated_only": True}
                archive_includes_blob_coverage = bool(
                    blob_coverage.get("bundled_blob_paths")
                )
        return AccountRestoreValidationError(
            message,
            code=code,
            status_code=status_code,
            validated=False,
            schema_version=schema_version,
            export_kind=export_kind,
            archive_includes_blob_coverage=archive_includes_blob_coverage,
            blob_coverage=blob_coverage,
            families=_empty_family_reports(_restore_order_for_schema(schema_version)),
            notes=[
                "No database writes were performed.",
            ],
            details=details,
        )


def _restore_connection(conn: Any | None, db: Any):
    if conn is not None:
        return conn
    return db._connect()


# =============================================================================
# UMS-04C-A: canonical-memory restore preflight
# =============================================================================
#
# This preflight consumes an already-parsed v4 canonical-memory payload and the
# explicit identity maps produced by the existing restore process, and returns
# a deterministic reconstruction plan. It performs all structural and authority
# checks that can be proven before any database write. It does NOT persist.
#
# Production v4 restore is now wired through
# ``AccountRestoreService._rehydrate``. ``SUPPORTED_SCHEMA_VERSIONS`` accepts
# ``STAGED_MANIFEST_SCHEMA_VERSION`` (``"account-export.v4"``) and the
# canonical-memory preflight + executor defined below run inside the same
# production transaction that restores the regular v3-style families.

UNIFIED_MEMORY_RESTORE_LINK_KINDS: frozenset[str] = frozenset(
    {"captured_under", "suggested_by", "associated_with"}
)
#: UMS-05C10A-P. Canonical ordinary review vocabulary used to validate typed
#: review-transition history. A vocabulary check only: it does not encode a
#: legal-transition policy, which remains unresolved.
_REVIEW_REVISION_STATES: frozenset[str] = frozenset(
    {"pending", "approved", "rejected", "disputed"}
)
#: UMS-05C10B-P. Canonical ordinary lifecycle vocabulary.
_LIFECYCLE_REVISION_STATES: frozenset[str] = frozenset({"active", "dormant", "retired"})
UNIFIED_MEMORY_RESTORE_PLAN_FAMILIES: tuple[str, ...] = (
    "persona_subjects",
    "persona_subject_bindings",
    "memory_records",
    "memory_persona_links",
    "memory_provenance",
)

#: UMS-05C9. v5 adds the ordinary-memory content revision family. It is
#: planned last so revision rows always validate against a fully planned
#: memory set, and are persisted only after their parent memory row exists.
REVISION_MEMORY_RESTORE_PLAN_FAMILIES: tuple[str, ...] = (
    *UNIFIED_MEMORY_RESTORE_PLAN_FAMILIES,
    "memory_revisions",
)

#: UMS-05C10A-P. v6 adds the ordinary-memory review-transition family. It is
#: planned last so review rows always validate against a fully planned memory
#: set, and are persisted only after their parent memory row exists.
REVIEW_REVISION_MEMORY_RESTORE_PLAN_FAMILIES: tuple[str, ...] = (
    *REVISION_MEMORY_RESTORE_PLAN_FAMILIES,
    "memory_review_revisions",
)

#: UMS-05C10B-P. v7 adds the ordinary-memory lifecycle-transition family.
#: It is planned last so lifecycle rows always validate against a fully
#: planned memory set, and are persisted only after their parent memory
#: row exists.
LIFECYCLE_REVISION_MEMORY_RESTORE_PLAN_FAMILIES: tuple[str, ...] = (
    *REVIEW_REVISION_MEMORY_RESTORE_PLAN_FAMILIES,
    "memory_lifecycle_revisions",
)

#: UMS-11. v8 adds ``memory_purge_tombstones``. Unlike every revision family
#: above, this one has no parent memory row to validate against: its parent is
#: absent by design, because the purge that wrote the tombstone deleted it. It
#: is therefore planned and persisted on its own non-content terms, and it
#: never blocks or reorders the canonical memory families.
PURGE_TOMBSTONE_MEMORY_RESTORE_PLAN_FAMILIES: tuple[str, ...] = (
    *LIFECYCLE_REVISION_MEMORY_RESTORE_PLAN_FAMILIES,
    "memory_purge_tombstones",
)

#: v9 and its successors inherit the entire v8 memory and suppression set.
RESTORE_PLAN_FAMILIES_BY_SCHEMA = {
    STAGED_MANIFEST_SCHEMA_VERSION: UNIFIED_MEMORY_RESTORE_PLAN_FAMILIES,
    REVISION_MANIFEST_SCHEMA_VERSION: REVISION_MEMORY_RESTORE_PLAN_FAMILIES,
    REVIEW_REVISION_MANIFEST_SCHEMA_VERSION: (
        REVIEW_REVISION_MEMORY_RESTORE_PLAN_FAMILIES
    ),
    LIFECYCLE_REVISION_MANIFEST_SCHEMA_VERSION: (
        LIFECYCLE_REVISION_MEMORY_RESTORE_PLAN_FAMILIES
    ),
    PURGE_TOMBSTONE_MANIFEST_SCHEMA_VERSION: (
        PURGE_TOMBSTONE_MEMORY_RESTORE_PLAN_FAMILIES
    ),
    **dict.fromkeys(
        OPENAI_IMPORT_ARCHIVE_SCHEMA_VERSIONS,
        PURGE_TOMBSTONE_MEMORY_RESTORE_PLAN_FAMILIES,
    ),
}
_UNIFIED_MEMORY_REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "persona_subjects": (
        "persona_subject_id",
        "user_id",
        "display_name_snapshot",
        "lifecycle",
        "created_at",
        "updated_at",
    ),
    "persona_subject_bindings": (
        "binding_id",
        "persona_subject_id",
        "subject_user_id",
        "source_account_id",
        "ref_kind",
        "ref_id",
        "valid_from",
        "valid_until",
        "created_at",
    ),
    "memory_records": (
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
    ),
    "memory_persona_links": (
        "link_id",
        "memory_id",
        "user_id",
        "persona_subject_id",
        "persona_user_id",
        "link_kind",
        "created_at",
    ),
    "memory_provenance": (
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
    ),
    "memory_revisions": (
        "revision_id",
        "memory_id",
        "user_id",
        "revision_number",
        "old_text_content",
        "new_text_content",
        "created_at",
    ),
    # UMS-05C10A-P: ordinary-memory review-transition history.
    "memory_review_revisions": (
        "review_revision_id",
        "memory_id",
        "user_id",
        "revision_number",
        "old_review_state",
        "new_review_state",
        "actor_account_id",
        "created_at",
    ),
    # UMS-05C10B-P: ordinary-memory lifecycle-transition history.
    "memory_lifecycle_revisions": (
        "lifecycle_revision_id",
        "memory_id",
        "user_id",
        "revision_number",
        "old_lifecycle_state",
        "new_lifecycle_state",
        "created_at",
    ),
    # UMS-11: permanent-erasure suppression tombstones. No memory_id: the
    # erased parent is absent from the archive by design, so a tombstone is
    # never validated against a live canonical memory.
    "memory_purge_tombstones": (
        "purge_receipt_id",
        "user_id",
        "purged_record_fingerprint",
        "purged_at",
        "suppress_reimport",
    ),
}
_UNIFIED_MEMORY_SORT_KEYS: dict[str, tuple[str, ...]] = {
    "persona_subjects": ("persona_subject_id",),
    "persona_subject_bindings": (
        "persona_subject_id",
        "valid_from",
        "binding_id",
    ),
    "memory_records": ("memory_id",),
    "memory_persona_links": (
        "memory_id",
        "persona_subject_id",
        "link_kind",
        "link_id",
    ),
    "memory_provenance": ("memory_id", "provenance_id"),
    "memory_revisions": ("memory_id", "revision_number", "revision_id"),
    "memory_review_revisions": (
        "memory_id",
        "revision_number",
        "review_revision_id",
    ),
    "memory_lifecycle_revisions": (
        "memory_id",
        "revision_number",
        "lifecycle_revision_id",
    ),
    # UMS-11. Tombstones sort by their own stable receipt identity; they have
    # no parent memory_id to sort within.
    "memory_purge_tombstones": ("purge_receipt_id",),
}


class UnifiedMemoryRestorePreflightError(AccountRestoreValidationError):
    code = "unified_memory_restore_preflight_failed"
    validated = False


def _preflight_error(
    code: str,
    message: str,
    *,
    details: dict[str, Any] | None = None,
) -> UnifiedMemoryRestorePreflightError:
    return UnifiedMemoryRestorePreflightError(
        message,
        code=code,
        details=details or {},
    )


@dataclass(slots=True)
class PlannedPersonaSubject:
    source_persona_subject_id: str
    target_persona_subject_id: str
    target_account_id: str
    display_name_snapshot: str
    lifecycle: str
    created_at: str
    updated_at: str


@dataclass(slots=True)
class PlannedPersonaSubjectBinding:
    source_binding_id: str
    target_binding_id: str
    target_persona_subject_id: str
    target_account_id: str
    ref_kind: str
    ref_id: str
    valid_from: str | None
    valid_until: str | None
    created_at: str


@dataclass(slots=True)
class PlannedMemoryRecord:
    source_memory_id: str
    target_memory_id: str
    target_account_id: str
    target_project_id: int | None
    semantic_species: str
    text_content: str | None
    fact_key: str | None
    fact_value: str | None
    fact_confidence: float | None
    reviewed_at: str | None
    activated_at: str | None
    pinned: bool
    held: bool
    review_state: str
    lifecycle_state: str
    extensions: dict[str, Any] | None
    created_at: str
    updated_at: str


@dataclass(slots=True)
class PlannedPersonaLink:
    source_link_id: str
    target_link_id: str
    target_memory_id: str
    target_persona_subject_id: str
    target_account_id: str
    link_kind: str
    created_at: str


@dataclass(slots=True)
class PlannedMemoryRevision:
    source_revision_id: str
    target_revision_id: str
    target_memory_id: str
    target_account_id: str
    revision_number: int
    old_text_content: str
    new_text_content: str
    created_at: str


@dataclass(slots=True)
class PlannedMemoryReviewRevision:
    """UMS-05C10A-P. One validated ordinary review-state transition."""

    source_review_revision_id: str
    target_review_revision_id: str
    target_memory_id: str
    target_account_id: str
    revision_number: int
    old_review_state: str
    new_review_state: str
    actor_account_id: str
    created_at: str


@dataclass(slots=True)
class PlannedMemoryLifecycleRevision:
    """UMS-05C10B-P. One validated ordinary lifecycle-state transition."""

    source_lifecycle_revision_id: str
    target_lifecycle_revision_id: str
    target_memory_id: str
    target_account_id: str
    revision_number: int
    old_lifecycle_state: str
    new_lifecycle_state: str
    created_at: str


@dataclass(slots=True)
class PlannedMemoryPurgeTombstone:
    """UMS-11. One validated non-content permanent-erasure tombstone.

    Carries no memory content and no reference to a live canonical memory.
    ``purged_record_fingerprint`` and ``source_atom_fingerprint`` are opaque
    versioned digests; the plaintext source entity id they were derived from
    is never part of the archive and never reconstructed here.
    """

    source_purge_receipt_id: str
    target_purge_receipt_id: str
    target_account_id: str
    purged_record_fingerprint: str
    source_system: str | None
    source_entity_kind: str | None
    source_atom_fingerprint: str | None
    purged_at: str
    suppress_reimport: bool


@dataclass(slots=True)
class PlannedMemoryProvenance:
    source_provenance_id: str
    target_provenance_id: str
    target_memory_id: str
    target_account_id: str
    source_system: str
    source_record_id: str | None
    target_source_thread_id: int | None
    target_source_message_id: int | None
    source_import_job_id: str | None
    source_export_fingerprint: str | None
    source_subject_kind: str | None
    source_subject_id: str | None
    is_imported: bool
    extensions: dict[str, Any] | None
    created_at: str


@dataclass(slots=True)
class CanonicalMemoryRestorePlan:
    """Mutation-free canonical-memory reconstruction plan for ``account-export.v4``.

    Contains all validated, classified, and deterministically ordered information
    needed by a later persistence slice to execute canonical writes in
    dependency order without reinterpreting the archive. ``account-export.v4``
    production restore remains unsupported at this point; this plan is the
    pre-mutation boundary that a later UMS-04C persistence slice must consume.
    """

    target_account_id: str
    source_account_id: str
    persona_subjects: tuple[PlannedPersonaSubject, ...]
    persona_subject_bindings: tuple[PlannedPersonaSubjectBinding, ...]
    memory_records: tuple[PlannedMemoryRecord, ...]
    memory_persona_links: tuple[PlannedPersonaLink, ...]
    memory_provenance: tuple[PlannedMemoryProvenance, ...]
    memory_revisions: tuple[PlannedMemoryRevision, ...] = ()
    memory_review_revisions: tuple[PlannedMemoryReviewRevision, ...] = ()
    memory_lifecycle_revisions: tuple[PlannedMemoryLifecycleRevision, ...] = ()
    #: UMS-11. Suppression tombstones restored alongside canonical memory.
    #: Restoring these is what makes erasure survive migration to another
    #: Codexify instance: without them a previously purged source atom would
    #: be silently resurrectable on the destination.
    memory_purge_tombstones: tuple[PlannedMemoryPurgeTombstone, ...] = ()


def _imported_atom_digest(provenance: PlannedMemoryProvenance) -> str | None:
    if not provenance.is_imported or not provenance.source_record_id:
        return None
    return source_atom_fingerprint(
        source_system=provenance.source_system,
        source_entity_kind=provenance.source_subject_kind,
        source_atom_identity=provenance.source_record_id,
    )


def _reject_suppressed_replay(conn: Any, plan: CanonicalMemoryRestorePlan) -> None:
    """An older archive may predate a destination purge or use a new local ID."""
    if not plan.memory_records:
        return
    records = [
        purged_record_fingerprint(m.target_memory_id) for m in plan.memory_records
    ]
    atoms = [
        digest
        for provenance in plan.memory_provenance
        if (digest := _imported_atom_digest(provenance)) is not None
    ]
    # Source IDs are nullable. An unidentified import cannot be cleared
    # against a possible source-atom purge on this account.
    unresolved_sources = [
        p.source_system
        for p in plan.memory_provenance
        if p.is_imported and p.source_record_id is None
    ]
    with conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM memory_purge_tombstones "
            "WHERE user_id = %s AND suppress_reimport AND "
            "(purged_record_fingerprint = ANY(%s) OR source_atom_fingerprint = ANY(%s) "
            "OR (source_atom_fingerprint IS NOT NULL AND "
            "(source_system = ANY(%s) OR (source_system IS NULL AND %s)))) "
            "LIMIT 1",
            (
                plan.target_account_id,
                records,
                atoms,
                unresolved_sources,
                bool(unresolved_sources),
            ),
        )
        if cur.fetchone() is not None:
            raise UnifiedMemoryRestoreConflictError(
                message="A destination purge suppresses memory in this archive",
                code="memory_purge_tombstone_conflict",
            )


def _preflight_identity_str(value: Any, *, field: str) -> str:
    text = str(value or "").strip() if value is not None else ""
    if not text:
        raise _preflight_error(
            "payload_invalid_required_field",
            f"{field} is required and must be non-empty",
            details={"field": field},
        )
    return text


def _preflight_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _preflight_exact_str(value: Any) -> str | None:
    """Return the payload string unchanged, preserving all whitespace.

    Used for canonical authored memory text, where C9 requires exact-text
    fidelity across export, restore, and revision reconciliation. An empty or
    whitespace-only value is still normalized to ``None`` so the canonical
    episodic payload CHECK keeps its meaning.
    """
    if value is None:
        return None
    text = str(value)
    return text if text.strip() else None


def _preflight_optional_int(value: Any, *, field: str) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise _preflight_error(
            "payload_invalid_required_field",
            f"{field} must be an integer when present",
            details={"field": field, "value": value},
        ) from exc


def _preflight_extensions(value: Any, *, field: str) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise _preflight_error(
            "payload_invalid_required_field",
            f"{field} must be a JSON object when present",
            details={"field": field},
        )
    return dict(value)


def _preflight_dict_copy(value: dict[str, Any]) -> dict[str, Any]:
    return dict(value)


_REVIEW_STATES: frozenset[str] = frozenset(
    {"pending", "approved", "rejected", "disputed"}
)
_LIFECYCLE_STATES: frozenset[str] = frozenset({"active", "dormant", "retired"})


def _resolve_legacy_or_typed_review_state(
    *,
    row: dict[str, Any],
    memory_id: str,
    reviewed_at: str | None,
) -> str:
    """Resolve canonical review_state for one memory_records restore row.

    Bounded compatibility for pre-C8 v4 payloads where ``review_state``
    is absent: derive deterministically from ``reviewed_at``. New C8-era
    v4 payloads carry an explicit ``review_state`` value that is
    validated against the canonical vocabulary. Invalid explicit values
    fail closed; timestamp fallback NEVER infers ``rejected`` or
    ``disputed``.
    """
    raw = row.get("review_state")
    if raw is not None:
        value = str(raw).strip()
        if value not in _REVIEW_STATES:
            raise _preflight_error(
                "memory_review_state_invalid",
                "memory_records.review_state must be one of pending / "
                "approved / rejected / disputed; refusing to infer from "
                "timestamps",
                details={"memory_id": memory_id, "review_state": raw},
            )
        return value
    if reviewed_at is None:
        return "pending"
    return "approved"


def _resolve_legacy_or_typed_lifecycle_state(
    *,
    row: dict[str, Any],
    memory_id: str,
    activated_at: str | None,
) -> str:
    """Resolve canonical lifecycle_state for one memory_records restore row.

    Bounded compatibility for pre-C8 v4 payloads where
    ``lifecycle_state`` is absent: derive deterministically from
    ``activated_at``. New C8-era v4 payloads carry an explicit
    ``lifecycle_state`` value that is validated against the canonical
    vocabulary. Invalid explicit values fail closed; timestamp
    fallback NEVER infers ``retired``.
    """
    raw = row.get("lifecycle_state")
    if raw is not None:
        value = str(raw).strip()
        if value not in _LIFECYCLE_STATES:
            raise _preflight_error(
                "memory_lifecycle_state_invalid",
                "memory_records.lifecycle_state must be one of active / "
                "dormant / retired; refusing to infer from timestamps",
                details={
                    "memory_id": memory_id,
                    "lifecycle_state": raw,
                },
            )
        return value
    if activated_at is None:
        return "dormant"
    return "active"


def _preflight_required_fields_present(row: dict[str, Any], family: str) -> None:
    required = _UNIFIED_MEMORY_REQUIRED_FIELDS[family]
    for field in required:
        if field not in row:
            raise _preflight_error(
                "payload_invalid_required_field",
                f"{family} row is missing required field {field!r}",
                details={"family": family, "field": field},
            )


def _preflight_stable_subject_id(row: dict[str, Any], *, family: str) -> str:
    value = _preflight_identity_str(
        row.get("persona_subject_id"), field=f"{family}.persona_subject_id"
    )
    return value


def _preflight_memory_id(row: dict[str, Any], *, family: str) -> str:
    value = _preflight_identity_str(row.get("memory_id"), field=f"{family}.memory_id")
    return value


def _preflight_binding_id(row: dict[str, Any]) -> str:
    return _preflight_identity_str(
        row.get("binding_id"), field="persona_subject_bindings.binding_id"
    )


def _preflight_link_id(row: dict[str, Any]) -> str:
    return _preflight_identity_str(
        row.get("link_id"), field="memory_persona_links.link_id"
    )


def _preflight_provenance_id(row: dict[str, Any]) -> str:
    return _preflight_identity_str(
        row.get("provenance_id"), field="memory_provenance.provenance_id"
    )


def _preflight_owner_matches(
    row: dict[str, Any],
    *,
    family: str,
    expected_owner: str,
) -> None:
    actual = _preflight_identity_str(row.get("user_id"), field=f"{family}.user_id")
    if actual != expected_owner:
        raise _preflight_error(
            "memory_account_mismatch",
            f"{family} row targets account {actual!r}; expected {expected_owner!r}",
            details={
                "family": family,
                "actual": actual,
                "expected": expected_owner,
            },
        )


def _preflight_binding_subject_and_source_match(
    row: dict[str, Any],
    *,
    expected_account: str,
) -> None:
    subject_user = _preflight_identity_str(
        row.get("subject_user_id"), field="persona_subject_bindings.subject_user_id"
    )
    if subject_user != expected_account:
        raise _preflight_error(
            "persona_binding_account_mismatch",
            "persona_subject_bindings.subject_user_id must match the source account",
            details={
                "binding_id": row.get("binding_id"),
                "actual": subject_user,
                "expected": expected_account,
            },
        )
    source_account = _preflight_identity_str(
        row.get("source_account_id"), field="persona_subject_bindings.source_account_id"
    )
    if source_account != expected_account:
        raise _preflight_error(
            "persona_binding_account_mismatch",
            "persona_subject_bindings.source_account_id must match the source account",
            details={
                "binding_id": row.get("binding_id"),
                "actual": source_account,
                "expected": expected_account,
            },
        )


def _preflight_memory_link_owner_matches(
    row: dict[str, Any], *, expected_account: str
) -> None:
    user_id = _preflight_identity_str(
        row.get("user_id"), field="memory_persona_links.user_id"
    )
    persona_user_id = _preflight_identity_str(
        row.get("persona_user_id"), field="memory_persona_links.persona_user_id"
    )
    if user_id != expected_account or persona_user_id != expected_account:
        raise _preflight_error(
            "memory_persona_link_account_mismatch",
            "memory_persona_links row references an account outside the restored account",
            details={
                "link_id": row.get("link_id"),
                "user_id": user_id,
                "persona_user_id": persona_user_id,
                "expected": expected_account,
            },
        )


def _preflight_memory_provenance_owner_matches(
    row: dict[str, Any], *, expected_account: str
) -> None:
    user_id = _preflight_identity_str(
        row.get("user_id"), field="memory_provenance.user_id"
    )
    if user_id != expected_account:
        raise _preflight_error(
            "memory_provenance_account_mismatch",
            "memory_provenance row references an account outside the restored account",
            details={
                "provenance_id": row.get("provenance_id"),
                "actual": user_id,
                "expected": expected_account,
            },
        )


def _preflight_memory_revision_owner_matches(
    row: dict[str, Any], *, expected_account: str
) -> None:
    """Fail closed when a revision row leaves the restored source account."""
    user_id = _preflight_identity_str(
        row.get("user_id"), field="memory_revisions.user_id"
    )
    if user_id != expected_account:
        raise _preflight_error(
            "memory_revision_account_mismatch",
            "memory_revisions row references an account outside the restored account",
            details={
                "revision_id": row.get("revision_id"),
                "actual": user_id,
                "expected": expected_account,
            },
        )


def _preflight_memory_review_revision_owner_matches(
    row: dict[str, Any], *, expected_account: str
) -> None:
    """UMS-05C10A-P: fail closed when a review revision leaves the account."""
    user_id = _preflight_identity_str(
        row.get("user_id"), field="memory_review_revisions.user_id"
    )
    if user_id != expected_account:
        raise _preflight_error(
            "memory_review_revision_account_mismatch",
            "memory_review_revisions row references an account outside the "
            "restored account",
            details={
                "review_revision_id": row.get("review_revision_id"),
                "actual": user_id,
                "expected": expected_account,
            },
        )


def _preflight_memory_lifecycle_revision_owner_matches(
    row: dict[str, Any], *, expected_account: str
) -> None:
    """UMS-05C10B-P: fail closed when lifecycle history leaves the account."""
    user_id = _preflight_identity_str(
        row.get("user_id"), field="memory_lifecycle_revisions.user_id"
    )
    if user_id != expected_account:
        raise _preflight_error(
            "memory_lifecycle_revision_account_mismatch",
            "memory_lifecycle_revisions row references an account outside the "
            "restored account",
            details={
                "lifecycle_revision_id": row.get("lifecycle_revision_id"),
                "actual": user_id,
                "expected": expected_account,
            },
        )


def _preflight_lifecycle_state_str(value: Any, *, field: str) -> str:
    """UMS-05C10B-P: typed ordinary lifecycle vocabulary, exact token match."""
    text = str(value or "").strip() if value is not None else ""
    if text not in _LIFECYCLE_REVISION_STATES:
        raise _preflight_error(
            "memory_lifecycle_revision_invalid_state",
            f"{field} must be one of the canonical lifecycle states",
            details={"field": field},
        )
    return text


def _preflight_review_state_str(value: Any, *, field: str) -> str:
    """UMS-05C10A-P: typed ordinary review vocabulary, exact token match."""
    text = str(value or "").strip() if value is not None else ""
    if text not in _REVIEW_REVISION_STATES:
        raise _preflight_error(
            "memory_review_revision_invalid_state",
            f"{field} must be one of the canonical review states",
            details={"field": field},
        )
    return text


def _preflight_link_kind(row: dict[str, Any]) -> str:
    kind = _preflight_identity_str(
        row.get("link_kind"), field="memory_persona_links.link_kind"
    )
    if kind not in UNIFIED_MEMORY_RESTORE_LINK_KINDS:
        raise _preflight_error(
            "memory_persona_link_invalid_kind",
            f"memory_persona_links.link_kind {kind!r} is not a canonical link kind",
            details={
                "link_id": row.get("link_id"),
                "link_kind": kind,
                "allowed": sorted(UNIFIED_MEMORY_RESTORE_LINK_KINDS),
            },
        )
    return kind


class UnifiedMemoryRestorePreflight:
    """Mutation-free canonical-memory preflight for ``account-export.v4``.

    Consumes:

      - parsed canonical-memory payload rows;
      - explicit source→target identity maps for Projects, threads, and
        messages.

    Produces:

      - a deterministic :class:`CanonicalMemoryRestorePlan` containing the
        classified reconstruction targets.

    Does NOT persist.

    Failure modes (each raises ``UnifiedMemoryRestorePreflightError``):

      - missing required field;
      - cross-account reference;
      - missing Project map for Project-scoped memory;
      - missing local thread/message map for provenance with local lineage;
      - invalid ``link_kind`` / ``semantic_species`` / lifecycle token;
      - orphan Persona binding / Persona link / provenance row;
      - cross-account relationship.
    """

    def __init__(
        self,
        *,
        target_account_id: str,
        source_account_id: str,
        project_map: dict[int, int] | None = None,
        thread_map: dict[int, int] | None = None,
        message_map: dict[int, int] | None = None,
        schema_version: str = STAGED_MANIFEST_SCHEMA_VERSION,
    ) -> None:
        target = _preflight_identity_str(target_account_id, field="target_account_id")
        source = _preflight_identity_str(source_account_id, field="source_account_id")
        if not target:
            raise _preflight_error(
                "preflight_target_account_missing",
                "target_account_id is required for the canonical-memory restore preflight",
            )
        if not source:
            raise _preflight_error(
                "preflight_source_account_missing",
                "source_account_id is required for the canonical-memory restore preflight",
            )
        self._target_account_id = target
        self._source_account_id = source
        self._project_map: dict[int, int] = dict(project_map or {})
        self._thread_map: dict[int, int] = dict(thread_map or {})
        self._message_map: dict[int, int] = dict(message_map or {})
        self._plan_families: tuple[str, ...] = RESTORE_PLAN_FAMILIES_BY_SCHEMA[
            schema_version
        ]

    @property
    def target_account_id(self) -> str:
        return self._target_account_id

    @property
    def source_account_id(self) -> str:
        return self._source_account_id

    def plan(
        self,
        payload_rows: dict[str, list[dict[str, Any]]],
    ) -> CanonicalMemoryRestorePlan:
        for family in self._plan_families:
            if family not in payload_rows:
                raise _preflight_error(
                    "payload_family_missing",
                    f"canonical-memory payload is missing family {family!r}",
                    details={"family": family},
                )

        # Phase 1: validate subject row set and build planned subjects.
        subjects_by_id: dict[str, PlannedPersonaSubject] = {}
        for raw_row in payload_rows["persona_subjects"]:
            row = _preflight_dict_copy(raw_row)
            _preflight_required_fields_present(row, "persona_subjects")
            subject_id = _preflight_stable_subject_id(row, family="persona_subjects")
            _preflight_owner_matches(
                row, family="persona_subjects", expected_owner=self._source_account_id
            )
            if subject_id in subjects_by_id:
                raise _preflight_error(
                    "persona_subject_duplicate",
                    "persona_subjects row is duplicated by persona_subject_id",
                    details={"persona_subject_id": subject_id},
                )
            subjects_by_id[subject_id] = PlannedPersonaSubject(
                source_persona_subject_id=subject_id,
                target_persona_subject_id=subject_id,
                target_account_id=self._target_account_id,
                display_name_snapshot=_preflight_identity_str(
                    row.get("display_name_snapshot"),
                    field="persona_subjects.display_name_snapshot",
                ),
                lifecycle=_preflight_identity_str(
                    row.get("lifecycle"),
                    field="persona_subjects.lifecycle",
                ),
                created_at=_preflight_identity_str(
                    row.get("created_at"),
                    field="persona_subjects.created_at",
                ),
                updated_at=_preflight_identity_str(
                    row.get("updated_at"),
                    field="persona_subjects.updated_at",
                ),
            )

        # Phase 2: validate bindings and plan them.
        planned_bindings: list[PlannedPersonaSubjectBinding] = []
        seen_binding_ids: set[str] = set()
        for raw_row in payload_rows["persona_subject_bindings"]:
            row = _preflight_dict_copy(raw_row)
            _preflight_required_fields_present(row, "persona_subject_bindings")
            binding_id = _preflight_binding_id(row)
            if binding_id in seen_binding_ids:
                raise _preflight_error(
                    "persona_binding_duplicate",
                    "persona_subject_bindings row is duplicated by binding_id",
                    details={"binding_id": binding_id},
                )
            seen_binding_ids.add(binding_id)
            subject_id = _preflight_stable_subject_id(
                row, family="persona_subject_bindings"
            )
            if subject_id not in subjects_by_id:
                raise _preflight_error(
                    "persona_binding_orphan",
                    "persona_subject_bindings references a persona_subject_id that is not in the planned subject set",
                    details={
                        "binding_id": binding_id,
                        "persona_subject_id": subject_id,
                    },
                )
            _preflight_binding_subject_and_source_match(
                row, expected_account=self._source_account_id
            )
            planned_bindings.append(
                PlannedPersonaSubjectBinding(
                    source_binding_id=binding_id,
                    target_binding_id=binding_id,
                    target_persona_subject_id=subject_id,
                    target_account_id=self._target_account_id,
                    ref_kind=_preflight_identity_str(
                        row.get("ref_kind"),
                        field="persona_subject_bindings.ref_kind",
                    ),
                    ref_id=_preflight_identity_str(
                        row.get("ref_id"),
                        field="persona_subject_bindings.ref_id",
                    ),
                    valid_from=_preflight_optional_str(row.get("valid_from")),
                    valid_until=_preflight_optional_str(row.get("valid_until")),
                    created_at=_preflight_identity_str(
                        row.get("created_at"),
                        field="persona_subject_bindings.created_at",
                    ),
                )
            )

        # Phase 3: validate memory records and plan them. This phase also
        # resolves Project mapping for Project-scoped records.
        planned_memories: dict[str, PlannedMemoryRecord] = {}
        memory_provenance_required: set[str] = set()
        for raw_row in payload_rows["memory_records"]:
            row = _preflight_dict_copy(raw_row)
            _preflight_required_fields_present(row, "memory_records")
            memory_id = _preflight_memory_id(row, family="memory_records")
            if memory_id in planned_memories:
                raise _preflight_error(
                    "memory_record_duplicate",
                    "memory_records row is duplicated by memory_id",
                    details={"memory_id": memory_id},
                )
            _preflight_owner_matches(
                row, family="memory_records", expected_owner=self._source_account_id
            )
            source_project_id = _preflight_optional_int(
                row.get("project_id"), field="memory_records.project_id"
            )
            if source_project_id is None:
                target_project_id: int | None = None
            else:
                if source_project_id not in self._project_map:
                    raise _preflight_error(
                        "memory_project_mapping_missing",
                        "memory_records row references a project_id that is not in the explicit restore Project map; refusing to widen scope to account-owned",
                        details={
                            "memory_id": memory_id,
                            "project_id": source_project_id,
                        },
                    )
                target_project_id = self._project_map[source_project_id]
                if target_project_id is None:
                    raise _preflight_error(
                        "memory_project_mapping_null",
                        "explicit Project map may not map a Project to NULL target",
                        details={
                            "memory_id": memory_id,
                            "project_id": source_project_id,
                        },
                    )
            species = row.get("semantic_species")
            if species is None or not str(species).strip():
                raise _preflight_error(
                    "memory_species_missing",
                    "memory_records row is missing semantic_species",
                    details={"memory_id": memory_id},
                )
            species = str(species).strip()
            reviewed_at = _preflight_optional_str(row.get("reviewed_at"))
            activated_at = _preflight_optional_str(row.get("activated_at"))
            pinned = row.get("pinned")
            held = row.get("held")
            if not isinstance(pinned, bool):
                raise _preflight_error(
                    "memory_governance_state_invalid",
                    "memory_records.pinned must be a boolean",
                    details={"memory_id": memory_id, "pinned": pinned},
                )
            if not isinstance(held, bool):
                raise _preflight_error(
                    "memory_governance_state_invalid",
                    "memory_records.held must be a boolean",
                    details={"memory_id": memory_id, "held": held},
                )
            review_state = _resolve_legacy_or_typed_review_state(
                row=row,
                memory_id=memory_id,
                reviewed_at=reviewed_at,
            )
            lifecycle_state = _resolve_legacy_or_typed_lifecycle_state(
                row=row,
                memory_id=memory_id,
                activated_at=activated_at,
            )
            planned_memories[memory_id] = PlannedMemoryRecord(
                source_memory_id=memory_id,
                target_memory_id=memory_id,
                target_account_id=self._target_account_id,
                target_project_id=target_project_id,
                semantic_species=species,
                # UMS-05C9: authored memory text is preserved byte-exactly.
                # Trimming here would silently rewrite leading/trailing
                # whitespace and break reconciliation against
                # memory_revisions.new_text_content.
                text_content=_preflight_exact_str(row.get("text_content")),
                fact_key=_preflight_optional_str(row.get("fact_key")),
                fact_value=_preflight_optional_str(row.get("fact_value")),
                fact_confidence=(
                    float(row["fact_confidence"])
                    if row.get("fact_confidence") is not None
                    else None
                ),
                reviewed_at=reviewed_at,
                activated_at=activated_at,
                pinned=pinned,
                held=held,
                review_state=review_state,
                lifecycle_state=lifecycle_state,
                extensions=_preflight_extensions(
                    row.get("extensions"), field="memory_records.extensions"
                ),
                created_at=_preflight_identity_str(
                    row.get("created_at"),
                    field="memory_records.created_at",
                ),
                updated_at=_preflight_identity_str(
                    row.get("updated_at"),
                    field="memory_records.updated_at",
                ),
            )
            # Every canonical memory requires at least one provenance row,
            # which is the closure rule mirrored from the export side.
            memory_provenance_required.add(memory_id)

        # Phase 4: validate Persona links.
        planned_links: list[PlannedPersonaLink] = []
        seen_link_ids: set[str] = set()
        for raw_row in payload_rows["memory_persona_links"]:
            row = _preflight_dict_copy(raw_row)
            _preflight_required_fields_present(row, "memory_persona_links")
            link_id = _preflight_link_id(row)
            if link_id in seen_link_ids:
                raise _preflight_error(
                    "memory_persona_link_duplicate",
                    "memory_persona_links row is duplicated by link_id",
                    details={"link_id": link_id},
                )
            seen_link_ids.add(link_id)
            memory_id = _preflight_memory_id(row, family="memory_persona_links")
            if memory_id not in planned_memories:
                raise _preflight_error(
                    "memory_persona_link_orphan",
                    "memory_persona_links row references a memory_id that is not in the planned memory set",
                    details={"link_id": link_id, "memory_id": memory_id},
                )
            subject_id = _preflight_stable_subject_id(
                row, family="memory_persona_links"
            )
            if subject_id not in subjects_by_id:
                raise _preflight_error(
                    "memory_persona_link_orphan",
                    "memory_persona_links row references a persona_subject_id that is not in the planned subject set",
                    details={
                        "link_id": link_id,
                        "persona_subject_id": subject_id,
                    },
                )
            _preflight_memory_link_owner_matches(
                row, expected_account=self._source_account_id
            )
            kind = _preflight_link_kind(row)
            planned_links.append(
                PlannedPersonaLink(
                    source_link_id=link_id,
                    target_link_id=link_id,
                    target_memory_id=memory_id,
                    target_persona_subject_id=subject_id,
                    target_account_id=self._target_account_id,
                    link_kind=kind,
                    created_at=_preflight_identity_str(
                        row.get("created_at"),
                        field="memory_persona_links.created_at",
                    ),
                )
            )

        # Phase 5: validate provenance rows. Local thread/message references
        # must resolve through the explicit restore maps; opaque external
        # identifiers are preserved verbatim and never treated as local.
        planned_provenance: list[PlannedMemoryProvenance] = []
        seen_provenance_ids: set[str] = set()
        for raw_row in payload_rows["memory_provenance"]:
            row = _preflight_dict_copy(raw_row)
            _preflight_required_fields_present(row, "memory_provenance")
            if not isinstance(row["is_imported"], bool):
                raise _preflight_error(
                    "payload_invalid_required_field",
                    "memory_provenance.is_imported must be a boolean",
                    details={"field": "memory_provenance.is_imported"},
                )
            provenance_id = _preflight_provenance_id(row)
            if provenance_id in seen_provenance_ids:
                raise _preflight_error(
                    "memory_provenance_duplicate",
                    "memory_provenance row is duplicated by provenance_id",
                    details={"provenance_id": provenance_id},
                )
            seen_provenance_ids.add(provenance_id)
            memory_id = _preflight_memory_id(row, family="memory_provenance")
            if memory_id not in planned_memories:
                raise _preflight_error(
                    "memory_provenance_orphan",
                    "memory_provenance row references a memory_id that is not in the planned memory set",
                    details={
                        "provenance_id": provenance_id,
                        "memory_id": memory_id,
                    },
                )
            _preflight_memory_provenance_owner_matches(
                row, expected_account=self._source_account_id
            )
            source_thread_id = _preflight_optional_int(
                row.get("source_thread_id"),
                field="memory_provenance.source_thread_id",
            )
            source_message_id = _preflight_optional_int(
                row.get("source_message_id"),
                field="memory_provenance.source_message_id",
            )
            target_source_thread_id: int | None = None
            target_source_message_id: int | None = None
            if source_thread_id is not None:
                if source_thread_id not in self._thread_map:
                    raise _preflight_error(
                        "memory_provenance_thread_mapping_missing",
                        "memory_provenance.source_thread_id is not in the explicit restore thread map",
                        details={
                            "provenance_id": provenance_id,
                            "source_thread_id": source_thread_id,
                        },
                    )
                target_source_thread_id = self._thread_map[source_thread_id]
            if source_message_id is not None:
                if source_message_id not in self._message_map:
                    raise _preflight_error(
                        "memory_provenance_message_mapping_missing",
                        "memory_provenance.source_message_id is not in the explicit restore message map",
                        details={
                            "provenance_id": provenance_id,
                            "source_message_id": source_message_id,
                        },
                    )
                target_source_message_id = self._message_map[source_message_id]
            planned_provenance.append(
                PlannedMemoryProvenance(
                    source_provenance_id=provenance_id,
                    target_provenance_id=provenance_id,
                    target_memory_id=memory_id,
                    target_account_id=self._target_account_id,
                    source_system=_preflight_identity_str(
                        row.get("source_system"),
                        field="memory_provenance.source_system",
                    ),
                    source_record_id=(
                        None
                        if row["source_record_id"] is None
                        else _preflight_identity_str(
                            row["source_record_id"],
                            field="memory_provenance.source_record_id",
                        )
                    ),
                    target_source_thread_id=target_source_thread_id,
                    target_source_message_id=target_source_message_id,
                    source_import_job_id=_preflight_optional_str(
                        row.get("source_import_job_id")
                    ),
                    source_export_fingerprint=_preflight_optional_str(
                        row.get("source_export_fingerprint")
                    ),
                    source_subject_kind=_preflight_optional_str(
                        row.get("source_subject_kind")
                    ),
                    source_subject_id=_preflight_optional_str(
                        row.get("source_subject_id")
                    ),
                    is_imported=row["is_imported"],
                    extensions=_preflight_extensions(
                        row.get("extensions"),
                        field="memory_provenance.extensions",
                    ),
                    created_at=_preflight_identity_str(
                        row.get("created_at"),
                        field="memory_provenance.created_at",
                    ),
                )
            )

        # Phase 5b (UMS-05C9): validate ordinary-memory content revisions.
        # Only present for the six-family v5 graph; a v4 archive has no
        # revision family and keeps exactly v4 semantics.
        planned_revisions: list[PlannedMemoryRevision] = []
        if "memory_revisions" in payload_rows:
            seen_revision_ids: set[str] = set()
            seen_memory_numbers: set[tuple[str, int]] = set()
            by_memory: dict[str, list[PlannedMemoryRevision]] = {}
            for raw_row in payload_rows["memory_revisions"]:
                row = _preflight_dict_copy(raw_row)
                _preflight_required_fields_present(row, "memory_revisions")
                revision_id = _preflight_identity_str(
                    row.get("revision_id"),
                    field="memory_revisions.revision_id",
                )
                if revision_id in seen_revision_ids:
                    raise _preflight_error(
                        "memory_revision_duplicate",
                        "memory_revisions row is duplicated by revision_id",
                        details={"revision_id": revision_id},
                    )
                seen_revision_ids.add(revision_id)

                memory_id = _preflight_memory_id(row, family="memory_revisions")
                if memory_id not in planned_memories:
                    raise _preflight_error(
                        "memory_revision_orphan",
                        "memory_revisions row references a memory_id that is "
                        "not in the planned memory set",
                        details={"revision_id": revision_id, "memory_id": memory_id},
                    )
                _preflight_memory_revision_owner_matches(
                    row, expected_account=self._source_account_id
                )
                # The account check above already binds the row to the
                # restored source account; the parent memory carries that same
                # account, so agreement is established transitively.

                raw_number = row.get("revision_number")
                if isinstance(raw_number, bool) or not isinstance(raw_number, int):
                    raise _preflight_error(
                        "memory_revision_number_invalid",
                        "memory_revisions.revision_number must be an integer",
                        details={"revision_id": revision_id},
                    )
                if raw_number < 1:
                    raise _preflight_error(
                        "memory_revision_number_invalid",
                        "memory_revisions.revision_number must be >= 1",
                        details={
                            "revision_id": revision_id,
                            "revision_number": raw_number,
                        },
                    )
                occupancy = (memory_id, raw_number)
                if occupancy in seen_memory_numbers:
                    raise _preflight_error(
                        "memory_revision_sequence_conflict",
                        "two memory_revisions rows claim the same "
                        "(memory_id, revision_number)",
                        details={"memory_id": memory_id, "revision_number": raw_number},
                    )
                seen_memory_numbers.add(occupancy)

                old_text = row.get("old_text_content")
                new_text = row.get("new_text_content")
                if not isinstance(old_text, str) or not isinstance(new_text, str):
                    raise _preflight_error(
                        "memory_revision_payload_invalid",
                        "memory_revisions text columns must be strings",
                        details={"revision_id": revision_id},
                    )
                if old_text == new_text:
                    raise _preflight_error(
                        "memory_revision_noop",
                        "memory_revisions row has identical old and new text, "
                        "which is not a semantic revision",
                        details={"revision_id": revision_id},
                    )

                planned = PlannedMemoryRevision(
                    source_revision_id=revision_id,
                    target_revision_id=revision_id,
                    target_memory_id=memory_id,
                    target_account_id=self._target_account_id,
                    revision_number=raw_number,
                    old_text_content=old_text,
                    new_text_content=new_text,
                    created_at=_preflight_identity_str(
                        row.get("created_at"),
                        field="memory_revisions.created_at",
                    ),
                )
                planned_revisions.append(planned)
                by_memory.setdefault(memory_id, []).append(planned)

            for memory_id, revisions in by_memory.items():
                parent = planned_memories[memory_id]
                ordered = sorted(revisions, key=lambda p: p.revision_number)
                numbers = [p.revision_number for p in ordered]
                expected = list(range(1, len(numbers) + 1))
                if numbers != expected:
                    raise _preflight_error(
                        "memory_revision_sequence_gap",
                        "memory_revisions numbering must be a dense 1..N "
                        "sequence with no gaps",
                        details={"memory_id": memory_id, "revision_numbers": numbers},
                    )
                for previous, following in zip(ordered, ordered[1:]):
                    if previous.new_text_content != following.old_text_content:
                        raise _preflight_error(
                            "memory_revision_chain_broken",
                            "consecutive memory_revisions rows do not chain: "
                            "previous new_text_content != next old_text_content",
                            details={
                                "memory_id": memory_id,
                                "revision_numbers": [
                                    previous.revision_number,
                                    following.revision_number,
                                ],
                            },
                        )
                final_text = ordered[-1].new_text_content
                parent_text = parent.text_content
                if parent_text is not None and final_text != parent_text:
                    raise _preflight_error(
                        "memory_revision_final_content_mismatch",
                        "final memory_revisions new_text_content does not equal "
                        "the parent memory_records.text_content",
                        details={"memory_id": memory_id},
                    )

                # Ordinary-memory revision history must not be attached to a
                # specialized Personal Facts parent. Personal Facts continue
                # to use personal_fact_revisions.
                parent_species = parent.semantic_species
                if parent_species != "episodic_semantic_memory":
                    raise _preflight_error(
                        "memory_revision_unsupported_parent_species",
                        "memory_revisions is the ordinary-memory revision "
                        "family and cannot carry a specialized Personal Facts "
                        "parent; Personal Facts use personal_fact_revisions",
                        details={
                            "memory_id": memory_id,
                            "semantic_species": parent_species,
                        },
                    )

        # Phase 5c (UMS-05C10A-P): validate ordinary-memory review-transition
        # history. Only present for the seven-family v6 graph; v4 and v5
        # archives carry no review family and keep exactly their semantics.
        #
        # This validates history *shape* only. It never decides whether a
        # source->target pair is a legal mutation: the review writer remains
        # frozen because the legal transition graph is unresolved.
        planned_review_revisions: list[PlannedMemoryReviewRevision] = []
        if "memory_review_revisions" in payload_rows:
            seen_review_ids: set[str] = set()
            seen_review_numbers: set[tuple[str, int]] = set()
            review_by_memory: dict[str, list[PlannedMemoryReviewRevision]] = {}
            for raw_row in payload_rows["memory_review_revisions"]:
                row = _preflight_dict_copy(raw_row)
                _preflight_required_fields_present(row, "memory_review_revisions")
                review_id = _preflight_identity_str(
                    row.get("review_revision_id"),
                    field="memory_review_revisions.review_revision_id",
                )
                if review_id in seen_review_ids:
                    raise _preflight_error(
                        "memory_review_revision_duplicate",
                        "memory_review_revisions row is duplicated by "
                        "review_revision_id",
                        details={"review_revision_id": review_id},
                    )
                seen_review_ids.add(review_id)

                memory_id = _preflight_memory_id(row, family="memory_review_revisions")
                if memory_id not in planned_memories:
                    raise _preflight_error(
                        "memory_review_revision_orphan",
                        "memory_review_revisions row references a memory_id "
                        "that is not in the planned memory set",
                        details={
                            "review_revision_id": review_id,
                            "memory_id": memory_id,
                        },
                    )
                _preflight_memory_review_revision_owner_matches(
                    row, expected_account=self._source_account_id
                )
                actor_account_id = _preflight_identity_str(
                    row.get("actor_account_id"),
                    field="memory_review_revisions.actor_account_id",
                )
                if actor_account_id != self._source_account_id:
                    raise _preflight_error(
                        "memory_review_revision_actor_mismatch",
                        "memory_review_revisions.actor_account_id must stay "
                        "inside the owning account boundary",
                        details={"review_revision_id": review_id},
                    )

                raw_number = row.get("revision_number")
                if isinstance(raw_number, bool) or not isinstance(raw_number, int):
                    raise _preflight_error(
                        "memory_review_revision_number_invalid",
                        "memory_review_revisions.revision_number must be an " "integer",
                        details={"review_revision_id": review_id},
                    )
                if raw_number < 1:
                    raise _preflight_error(
                        "memory_review_revision_number_invalid",
                        "memory_review_revisions.revision_number must be >= 1",
                        details={"review_revision_id": review_id},
                    )
                sequence_key = (memory_id, raw_number)
                if sequence_key in seen_review_numbers:
                    raise _preflight_error(
                        "memory_review_revision_number_conflict",
                        "two memory_review_revisions rows claim the same "
                        "(memory_id, revision_number)",
                        details={
                            "memory_id": memory_id,
                            "revision_number": raw_number,
                        },
                    )
                seen_review_numbers.add(sequence_key)

                old_state = _preflight_review_state_str(
                    row.get("old_review_state"),
                    field="memory_review_revisions.old_review_state",
                )
                new_state = _preflight_review_state_str(
                    row.get("new_review_state"),
                    field="memory_review_revisions.new_review_state",
                )
                if old_state == new_state:
                    raise _preflight_error(
                        "memory_review_revision_noop",
                        "memory_review_revisions row has identical old and new "
                        "review state and is therefore not a transition",
                        details={"review_revision_id": review_id},
                    )

                created_at = _preflight_identity_str(
                    row.get("created_at"),
                    field="memory_review_revisions.created_at",
                )
                planned = PlannedMemoryReviewRevision(
                    source_review_revision_id=review_id,
                    target_review_revision_id=review_id,
                    target_memory_id=memory_id,
                    target_account_id=self._target_account_id,
                    revision_number=raw_number,
                    old_review_state=old_state,
                    new_review_state=new_state,
                    actor_account_id=actor_account_id,
                    created_at=created_at,
                )
                planned_review_revisions.append(planned)
                review_by_memory.setdefault(memory_id, []).append(planned)

            for memory_id, ordered in review_by_memory.items():
                ordered.sort(
                    key=lambda plan: (
                        plan.revision_number,
                        _sort_text(plan.source_review_revision_id),
                    )
                )
                numbers = [plan.revision_number for plan in ordered]
                if numbers != list(range(1, len(numbers) + 1)):
                    raise _preflight_error(
                        "memory_review_revision_sequence_gap",
                        "memory_review_revisions numbering must be a dense "
                        "1..N sequence per memory",
                        details={"memory_id": memory_id},
                    )
                for previous, following in zip(ordered, ordered[1:]):
                    if previous.new_review_state != following.old_review_state:
                        raise _preflight_error(
                            "memory_review_revision_chain_mismatch",
                            "consecutive memory_review_revisions rows do not "
                            "chain: previous new_review_state must equal "
                            "next old_review_state",
                            details={"memory_id": memory_id},
                        )
                parent_state = planned_memories[memory_id].review_state
                if ordered[-1].new_review_state != parent_state:
                    raise _preflight_error(
                        "memory_review_revision_final_state_mismatch",
                        "final memory_review_revisions new_review_state does "
                        "not equal the parent memory_records.review_state",
                        details={"memory_id": memory_id},
                    )

                # Ordinary review history must not attach to a specialized
                # Personal Facts parent. Personal Facts keep using
                # personal_fact_revisions.
                parent_species = planned_memories[memory_id].semantic_species
                if parent_species != "episodic_semantic_memory":
                    raise _preflight_error(
                        "memory_review_revision_unsupported_parent_species",
                        "memory_review_revisions is the ordinary-memory "
                        "review history family and cannot carry a specialized "
                        "Personal Facts parent",
                        details={
                            "memory_id": memory_id,
                            "semantic_species": parent_species,
                        },
                    )

        # Phase 5d (UMS-05C10B-P): validate ordinary-memory lifecycle
        # transition history. Only present for the eight-family v7 graph;
        # v4/v5/v6 archives carry no lifecycle family and keep exactly their
        # semantics.
        #
        # Absence of lifecycle history is valid and nothing is fabricated:
        # a memory is never required to carry history, and a legacy retired
        # record whose pre-retirement posture was never canonically recorded
        # stays restorable as zero-history.
        planned_lifecycle_revisions: list[PlannedMemoryLifecycleRevision] = []
        if "memory_lifecycle_revisions" in payload_rows:
            seen_lifecycle_ids: set[str] = set()
            seen_lifecycle_numbers: set[tuple[str, int]] = set()
            lifecycle_by_memory: dict[str, list[PlannedMemoryLifecycleRevision]] = {}
            for raw_row in payload_rows["memory_lifecycle_revisions"]:
                row = _preflight_dict_copy(raw_row)
                _preflight_required_fields_present(row, "memory_lifecycle_revisions")
                lifecycle_id = _preflight_identity_str(
                    row.get("lifecycle_revision_id"),
                    field="memory_lifecycle_revisions.lifecycle_revision_id",
                )
                if lifecycle_id in seen_lifecycle_ids:
                    raise _preflight_error(
                        "memory_lifecycle_revision_duplicate",
                        "memory_lifecycle_revisions row is duplicated by "
                        "lifecycle_revision_id",
                        details={"lifecycle_revision_id": lifecycle_id},
                    )
                seen_lifecycle_ids.add(lifecycle_id)

                memory_id = _preflight_memory_id(
                    row, family="memory_lifecycle_revisions"
                )
                parent = planned_memories.get(memory_id)
                if parent is None:
                    raise _preflight_error(
                        "memory_lifecycle_revision_orphan",
                        "memory_lifecycle_revisions row references a memory_id "
                        "that is not in the planned memory set",
                        details={
                            "lifecycle_revision_id": lifecycle_id,
                            "memory_id": memory_id,
                        },
                    )
                _preflight_memory_lifecycle_revision_owner_matches(
                    row, expected_account=self._source_account_id
                )

                raw_number = row.get("revision_number")
                if isinstance(raw_number, bool) or not isinstance(raw_number, int):
                    raise _preflight_error(
                        "memory_lifecycle_revision_number_invalid",
                        "memory_lifecycle_revisions.revision_number must be an "
                        "integer",
                        details={"lifecycle_revision_id": lifecycle_id},
                    )
                if raw_number < 1:
                    raise _preflight_error(
                        "memory_lifecycle_revision_number_invalid",
                        "memory_lifecycle_revisions.revision_number must be >= 1",
                        details={"lifecycle_revision_id": lifecycle_id},
                    )
                sequence_key = (memory_id, raw_number)
                if sequence_key in seen_lifecycle_numbers:
                    raise _preflight_error(
                        "memory_lifecycle_revision_number_conflict",
                        "two memory_lifecycle_revisions rows claim the same "
                        "(memory_id, revision_number)",
                        details={
                            "memory_id": memory_id,
                            "revision_number": raw_number,
                        },
                    )
                seen_lifecycle_numbers.add(sequence_key)

                old_state = _preflight_lifecycle_state_str(
                    row.get("old_lifecycle_state"),
                    field="memory_lifecycle_revisions.old_lifecycle_state",
                )
                new_state = _preflight_lifecycle_state_str(
                    row.get("new_lifecycle_state"),
                    field="memory_lifecycle_revisions.new_lifecycle_state",
                )
                if old_state == new_state:
                    raise _preflight_error(
                        "memory_lifecycle_revision_noop",
                        "memory_lifecycle_revisions row has identical old and "
                        "new lifecycle state and is therefore not a transition",
                        details={"lifecycle_revision_id": lifecycle_id},
                    )

                created_at = _preflight_identity_str(
                    row.get("created_at"),
                    field="memory_lifecycle_revisions.created_at",
                )
                planned = PlannedMemoryLifecycleRevision(
                    source_lifecycle_revision_id=lifecycle_id,
                    target_lifecycle_revision_id=lifecycle_id,
                    target_memory_id=memory_id,
                    target_account_id=self._target_account_id,
                    revision_number=raw_number,
                    old_lifecycle_state=old_state,
                    new_lifecycle_state=new_state,
                    created_at=created_at,
                )
                planned_lifecycle_revisions.append(planned)
                lifecycle_by_memory.setdefault(memory_id, []).append(planned)

            for memory_id, ordered in lifecycle_by_memory.items():
                ordered.sort(
                    key=lambda plan: (
                        plan.revision_number,
                        _sort_text(plan.source_lifecycle_revision_id),
                    )
                )
                numbers = [plan.revision_number for plan in ordered]
                if numbers != list(range(1, len(numbers) + 1)):
                    raise _preflight_error(
                        "memory_lifecycle_revision_sequence_gap",
                        "memory_lifecycle_revisions numbering must be a dense "
                        "1..N sequence per memory",
                        details={"memory_id": memory_id},
                    )
                for previous, following in zip(ordered, ordered[1:]):
                    if previous.new_lifecycle_state != following.old_lifecycle_state:
                        raise _preflight_error(
                            "memory_lifecycle_revision_chain_mismatch",
                            "consecutive memory_lifecycle_revisions rows do "
                            "not chain: previous new_lifecycle_state must "
                            "equal next old_lifecycle_state",
                            details={"memory_id": memory_id},
                        )
                # The parent lifecycle_state remains present-state authority;
                # history reconciles to it but never overrides it.
                parent_state = planned_memories[memory_id].lifecycle_state
                if ordered[-1].new_lifecycle_state != parent_state:
                    raise _preflight_error(
                        "memory_lifecycle_revision_final_state_mismatch",
                        "final memory_lifecycle_revisions new_lifecycle_state "
                        "does not equal the parent memory_records.lifecycle_state",
                        details={"memory_id": memory_id},
                    )

                # Ordinary lifecycle history must not attach to a specialized
                # Personal Facts parent. Personal Facts keep personal_fact_revisions.
                parent_species = planned_memories[memory_id].semantic_species
                if parent_species != "episodic_semantic_memory":
                    raise _preflight_error(
                        "memory_lifecycle_revision_unsupported_parent_species",
                        "memory_lifecycle_revisions is the ordinary-memory "
                        "lifecycle history family and cannot carry a "
                        "specialized Personal Facts parent",
                        details={
                            "memory_id": memory_id,
                            "semantic_species": parent_species,
                        },
                    )

        # Phase 6: archive closure. Every planned memory must have at least
        # one provenance row, mirroring the export-side closure rule.
        provenance_memory_ids = {row.target_memory_id for row in planned_provenance}
        missing = memory_provenance_required - provenance_memory_ids
        if missing:
            raise _preflight_error(
                "memory_provenance_missing",
                "one or more memory_records rows lack a memory_provenance row",
                details={"memory_ids": sorted(missing)},
            )

        # Phase 6b: UMS-11 permanent-erasure suppression tombstones. Planned
        # after canonical memory so the conflict rule below can compare a
        # tombstone against every memory the archive tries to resurrect.
        planned_purge_tombstones = self._plan_purge_tombstones(
            payload_rows,
            planned_memories=planned_memories,
            planned_provenance=planned_provenance,
        )

        # Phase 7: deterministic ordering.
        return CanonicalMemoryRestorePlan(
            target_account_id=self._target_account_id,
            source_account_id=self._source_account_id,
            persona_subjects=tuple(
                sorted(
                    subjects_by_id.values(),
                    key=lambda plan: _sort_text(plan.source_persona_subject_id),
                )
            ),
            persona_subject_bindings=tuple(
                sorted(
                    planned_bindings,
                    key=lambda plan: (
                        _sort_text(plan.target_persona_subject_id),
                        _sort_text(plan.valid_from),
                        _sort_text(plan.source_binding_id),
                    ),
                )
            ),
            memory_records=tuple(
                sorted(
                    planned_memories.values(),
                    key=lambda plan: _sort_text(plan.source_memory_id),
                )
            ),
            memory_persona_links=tuple(
                sorted(
                    planned_links,
                    key=lambda plan: (
                        _sort_text(plan.target_memory_id),
                        _sort_text(plan.target_persona_subject_id),
                        _sort_text(plan.link_kind),
                        _sort_text(plan.source_link_id),
                    ),
                )
            ),
            memory_revisions=tuple(
                sorted(
                    planned_revisions,
                    key=lambda plan: (
                        _sort_text(plan.target_memory_id),
                        plan.revision_number,
                        _sort_text(plan.source_revision_id),
                    ),
                )
            ),
            memory_review_revisions=tuple(
                sorted(
                    planned_review_revisions,
                    key=lambda plan: (
                        _sort_text(plan.target_memory_id),
                        plan.revision_number,
                        _sort_text(plan.source_review_revision_id),
                    ),
                )
            ),
            memory_lifecycle_revisions=tuple(
                sorted(
                    planned_lifecycle_revisions,
                    key=lambda plan: (
                        _sort_text(plan.target_memory_id),
                        plan.revision_number,
                        _sort_text(plan.source_lifecycle_revision_id),
                    ),
                )
            ),
            memory_provenance=tuple(
                sorted(
                    planned_provenance,
                    key=lambda plan: (
                        _sort_text(plan.target_memory_id),
                        _sort_text(plan.source_provenance_id),
                    ),
                )
            ),
            memory_purge_tombstones=tuple(
                sorted(
                    planned_purge_tombstones,
                    key=lambda plan: _sort_text(plan.target_purge_receipt_id),
                )
            ),
        )

    def _plan_purge_tombstones(
        self,
        payload_rows: dict[str, list[dict[str, Any]]],
        *,
        planned_memories: dict[str, PlannedMemoryRecord],
        planned_provenance: list[PlannedMemoryProvenance],
    ) -> list[PlannedMemoryPurgeTombstone]:
        """Validate and plan UMS-11 non-content suppression tombstones.

        Three properties are enforced, in order:

        1. **Account ownership.** A tombstone may only be restored into the
           account being restored.
        2. **Non-content shape.** Fingerprints must be well-formed versioned
           digests, ``suppress_reimport`` must be true, and no content-bearing
           field may be present. A tombstone claiming relaxed suppression is
           malformed, never permissive.
        3. **No live-memory conflict.** An archive must not carry both a live
           canonical memory and a tombstone claiming suppression of that same
           identity or source atom. Both are matched by recomputing the
           canonical digest from the live row -- exact, non-content, and
           version-consistent -- rather than by trusting anything the archive
           asserts. Neither side is silently preferred: the archive is
           contradictory and fails closed.
        """
        rows = payload_rows.get("memory_purge_tombstones")
        if not rows:
            return []

        planned: list[PlannedMemoryPurgeTombstone] = []
        seen_receipts: set[str] = set()
        seen_source_fingerprints: set[str] = set()

        for raw_row in rows:
            _preflight_required_fields_present(raw_row, "memory_purge_tombstones")

            source_receipt_id = _preflight_identity_str(
                raw_row.get("purge_receipt_id"),
                field="memory_purge_tombstones.purge_receipt_id",
            )
            if source_receipt_id in seen_receipts:
                raise _preflight_error(
                    "memory_purge_tombstone_duplicate_receipt",
                    "two memory_purge_tombstones rows claim the same "
                    "purge_receipt_id",
                    details={"purge_receipt_id": source_receipt_id},
                )
            seen_receipts.add(source_receipt_id)

            user_id = _preflight_identity_str(
                raw_row.get("user_id"), field="memory_purge_tombstones.user_id"
            )
            if user_id != self._source_account_id:
                raise _preflight_error(
                    "memory_purge_tombstone_account_mismatch",
                    "memory_purge_tombstones row references an account outside "
                    "the restored account",
                    details={
                        "purge_receipt_id": source_receipt_id,
                        "actual": user_id,
                        "expected": self._source_account_id,
                    },
                )

            record_fingerprint = _preflight_identity_str(
                raw_row.get("purged_record_fingerprint"),
                field="memory_purge_tombstones.purged_record_fingerprint",
            )
            if not _is_versioned_digest(record_fingerprint):
                raise _preflight_error(
                    "memory_purge_tombstone_record_fingerprint_invalid",
                    "purged_record_fingerprint must be a versioned opaque digest",
                    details={"purge_receipt_id": source_receipt_id},
                )

            raw_source_fingerprint = raw_row.get("source_atom_fingerprint")
            source_fingerprint: str | None = None
            if raw_source_fingerprint is not None:
                source_fingerprint = _preflight_identity_str(
                    raw_source_fingerprint,
                    field="memory_purge_tombstones.source_atom_fingerprint",
                )
                if not _is_versioned_digest(source_fingerprint):
                    raise _preflight_error(
                        "memory_purge_tombstone_source_fingerprint_invalid",
                        "source_atom_fingerprint must be a versioned opaque digest",
                        details={"purge_receipt_id": source_receipt_id},
                    )
                if source_fingerprint in seen_source_fingerprints:
                    raise _preflight_error(
                        "memory_purge_tombstone_duplicate_source_fingerprint",
                        "two memory_purge_tombstones rows suppress the same "
                        "source atom for one account",
                        details={"purge_receipt_id": source_receipt_id},
                    )
                seen_source_fingerprints.add(source_fingerprint)

            if raw_row.get("suppress_reimport") is not True:
                raise _preflight_error(
                    "memory_purge_tombstone_suppression_not_true",
                    "memory_purge_tombstones.suppress_reimport must be true; "
                    "a suppression claim may never be relaxed by an archive",
                    details={"purge_receipt_id": source_receipt_id},
                )

            for forbidden in _PURGE_TOMBSTONE_FORBIDDEN_FIELDS:
                if forbidden in raw_row:
                    raise _preflight_error(
                        "memory_purge_tombstone_content_field_present",
                        "memory_purge_tombstones carries a content-bearing "
                        "field; erasure is not representable",
                        details={
                            "purge_receipt_id": source_receipt_id,
                            "field": forbidden,
                        },
                    )

            purged_at = _preflight_identity_str(
                raw_row.get("purged_at"),
                field="memory_purge_tombstones.purged_at",
            )

            # Conflict rule. Recompute the canonical digests from the live
            # rows this archive is trying to restore and compare exactly.
            for memory_id, planned_memory in planned_memories.items():
                if purged_record_fingerprint(memory_id) == record_fingerprint:
                    raise _preflight_error(
                        "memory_purge_tombstone_conflicts_live_memory",
                        "archive carries both a live canonical memory and a "
                        "purge tombstone suppressing that same identity; the "
                        "archive is contradictory",
                        details={
                            "purge_receipt_id": source_receipt_id,
                            "memory_id": memory_id,
                        },
                    )

            if source_fingerprint is not None:
                for provenance in planned_provenance:
                    if _imported_atom_digest(provenance) == source_fingerprint:
                        raise _preflight_error(
                            "memory_purge_tombstone_conflicts_live_source_atom",
                            "archive carries both a live imported memory and a "
                            "purge tombstone suppressing that same source atom; "
                            "the archive is contradictory",
                            details={
                                "purge_receipt_id": source_receipt_id,
                                "memory_id": provenance.target_memory_id,
                            },
                        )

            planned.append(
                PlannedMemoryPurgeTombstone(
                    source_purge_receipt_id=source_receipt_id,
                    target_purge_receipt_id=source_receipt_id,
                    target_account_id=self._target_account_id,
                    purged_record_fingerprint=record_fingerprint,
                    source_system=_preflight_optional_str(raw_row.get("source_system")),
                    source_entity_kind=_preflight_optional_str(
                        raw_row.get("source_entity_kind")
                    ),
                    source_atom_fingerprint=source_fingerprint,
                    purged_at=purged_at,
                    suppress_reimport=True,
                )
            )

        return planned


# =============================================================================
# UMS-04C-B: canonical-memory restore persistence executor
# =============================================================================
#
# Accepts an already-validated CanonicalMemoryRestorePlan from the UMS-04C-A
# preflight and an open database connection already inside a transaction.
# Performs a complete classify-before-mutate classification pass (no DML),
# then applies CREATE entities in dependency order inside the caller's
# transaction. IDENTICAL entities perform no write. Any CONFLICT or any
# mutation failure aborts the entire canonical restore unit; the caller
# owns rollback semantics (the executor never commits independently).
#
# This executor is now wired into
# ``AccountRestoreService._restore_unified_memory`` for ``account-export.v4``
# archives. It executes inside the caller's open transaction.

UNIFIED_MEMORY_RESTORE_TABLE_NAMES: dict[str, str] = {
    "persona_subjects": "persona_subjects",
    "persona_subject_bindings": "persona_subject_bindings",
    "memory_records": "memory_records",
    "memory_persona_links": "memory_persona_links",
    "memory_provenance": "memory_provenance",
}

_UNIFIED_MEMORY_SUBJECT_FIELDS: tuple[str, ...] = (
    "persona_subject_id",
    "user_id",
    "display_name_snapshot",
    "lifecycle",
    "created_at",
    "updated_at",
)

_UNIFIED_MEMORY_BINDING_FIELDS: tuple[str, ...] = (
    "binding_id",
    "persona_subject_id",
    "subject_user_id",
    "source_account_id",
    "ref_kind",
    "ref_id",
    "valid_from",
    "valid_until",
    "created_at",
)

_UNIFIED_MEMORY_MEMORY_FIELDS: tuple[str, ...] = (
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
)

_UNIFIED_MEMORY_LINK_FIELDS: tuple[str, ...] = (
    "link_id",
    "memory_id",
    "user_id",
    "persona_subject_id",
    "persona_user_id",
    "link_kind",
    "created_at",
)

_UNIFIED_MEMORY_REVISION_FIELDS: tuple[str, ...] = (
    "revision_id",
    "memory_id",
    "user_id",
    "revision_number",
    "old_text_content",
    "new_text_content",
    "created_at",
)
_UNIFIED_MEMORY_LIFECYCLE_REVISION_FIELDS: tuple[str, ...] = (
    "lifecycle_revision_id",
    "memory_id",
    "user_id",
    "revision_number",
    "old_lifecycle_state",
    "new_lifecycle_state",
    "created_at",
)
_UNIFIED_MEMORY_REVIEW_REVISION_FIELDS: tuple[str, ...] = (
    "review_revision_id",
    "memory_id",
    "user_id",
    "revision_number",
    "old_review_state",
    "new_review_state",
    "actor_account_id",
    "created_at",
)
_UNIFIED_MEMORY_PROVENANCE_FIELDS: tuple[str, ...] = (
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
)


class UnifiedMemoryRestoreConflictError(AccountRestoreConflictError):
    code = "unified_memory_restore_conflict"


class UnifiedMemoryRestorePersistenceError(AccountRestoreError):
    code = "unified_memory_restore_persistence_failed"
    validated = False


@dataclass(slots=True)
class CanonicalMemoryRestoreClassification:
    """Phase 1 classification result; consumed by ``execute()`` to drive Phase 2.

    Identical entities perform no write in Phase 2. CREATE entities are
    inserted in dependency order inside the caller's transaction.
    """

    target_account_id: str
    source_account_id: str

    subject_create_ids: tuple[str, ...]
    subject_identical_ids: tuple[str, ...]
    binding_create_ids: tuple[str, ...]
    binding_identical_ids: tuple[str, ...]
    memory_create_ids: tuple[str, ...]
    memory_identical_ids: tuple[str, ...]
    link_create_ids: tuple[str, ...]
    link_identical_ids: tuple[str, ...]
    provenance_create_ids: tuple[str, ...]
    provenance_identical_ids: tuple[str, ...]
    revision_create_ids: tuple[str, ...] = ()
    revision_identical_ids: tuple[str, ...] = ()
    # UMS-05C10A-P: ordinary review-transition history.
    review_revision_create_ids: tuple[str, ...] = ()
    review_revision_identical_ids: tuple[str, ...] = ()
    # UMS-11: permanent-erasure suppression tombstones.
    purge_tombstone_create_ids: tuple[str, ...] = ()
    purge_tombstone_identical_ids: tuple[str, ...] = ()
    # UMS-05C10B-P: ordinary lifecycle-transition history.
    lifecycle_revision_create_ids: tuple[str, ...] = ()
    lifecycle_revision_identical_ids: tuple[str, ...] = ()


@dataclass(slots=True)
class CanonicalMemoryRestoreResult:
    """Phase 2 receipt returned to the caller.

    Per-family counts are observational evidence only. They are not authority.
    An idempotent replay must return ``created == 0`` for every family.
    """

    target_account_id: str
    source_account_id: str

    subject_created_count: int
    subject_identical_count: int
    binding_created_count: int
    binding_identical_count: int
    memory_created_count: int
    memory_identical_count: int
    link_created_count: int
    link_identical_count: int
    provenance_created_count: int
    provenance_identical_count: int
    revision_created_count: int = 0
    revision_identical_count: int = 0
    review_revision_created_count: int = 0
    review_revision_identical_count: int = 0
    lifecycle_revision_created_count: int = 0
    lifecycle_revision_identical_count: int = 0
    # UMS-11: suppression tombstone counts. An idempotent replay must report
    # purge_tombstone_created_count == 0.
    purge_tombstone_created_count: int = 0
    purge_tombstone_identical_count: int = 0


def _executor_iso(value: Any) -> str | None:
    """Normalize timestamp-like values to UTC ISO 8601 strings for comparison.

    PostgreSQL TIMESTAMPTZ is read back in the connection's session timezone,
    which differs from the UTC offset carried in the export-side plan
    strings. To compare apples-to-apples, both sides are normalized to UTC.
    """
    if value is None:
        return None
    from datetime import datetime, timezone

    if hasattr(value, "isoformat"):
        try:
            dt = value
            if getattr(dt, "tzinfo", None) is not None:
                dt = dt.astimezone(timezone.utc)
            return dt.replace(tzinfo=timezone.utc).isoformat()
        except Exception:  # pragma: no cover - defensive guard
            return str(value)
    text = str(value)
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc)
        return dt.replace(tzinfo=timezone.utc).isoformat()
    except Exception:
        return text


def _executor_json_equal(a: Any, b: Any) -> bool:
    """Semantic JSON equality for extensions fields.

    Both sides must already be deserialized into Python primitives
    (``dict``/``list``/``str``/``int``/``float``/``bool``/``None``). This is
    the case for psycopg's JSONB deserializer and for the dataclass field
    type ``dict[str, Any]`` carried by every plan dataclass.
    """
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return a == b


def _executor_row_equals(
    *,
    existing: dict[str, Any],
    fields: tuple[str, ...],
    plan_values: dict[str, Any],
) -> bool:
    """Compare an existing persisted row to a plan's projected values.

    Every authoritative field listed in ``fields`` must match exactly.
    Timestamps are normalized to ISO 8601 strings on both sides. JSONB
    fields are compared semantically via :func:`_executor_json_equal`.
    """
    for field in fields:
        existing_value = existing.get(field)
        plan_value = plan_values.get(field)
        if field in {
            "created_at",
            "updated_at",
            "reviewed_at",
            "activated_at",
            "valid_from",
            "valid_until",
            # UMS-11: purge tombstone time.
            "purged_at",
        }:
            if _executor_iso(existing_value) != _executor_iso(plan_value):
                return False
            continue
        if field == "extensions":
            if not _executor_json_equal(existing_value, plan_value):
                return False
            continue
        if existing_value != plan_value:
            return False
    return True


def _executor_select_by_ids(
    conn: Any,
    *,
    table: str,
    id_column: str,
    ids: tuple[str, ...],
) -> dict[str, dict[str, Any]]:
    """Select existing rows by primary-key id set; return ``{id: row}``.

    Uses a single parameterized ``WHERE ... = ANY(%s)`` query. psycopg
    adapts a Python list/tuple to the PG array literal. Rows are returned as
    ``dict_row`` so callers can address columns by name.
    """
    if not ids:
        return {}
    from psycopg.rows import dict_row as _dict_row

    rows: dict[str, dict[str, Any]] = {}
    with conn.cursor(row_factory=_dict_row) as cur:
        cur.execute(
            f'SELECT * FROM "{table}" WHERE "{id_column}" = ANY(%s)',
            (list(ids),),
        )
        for row in cur.fetchall():
            desc = row.get(id_column)
            if desc is None:
                continue
            rows[str(desc)] = row
    return rows


class CanonicalMemoryRestoreExecutor:
    """Two-phase executor for an already-validated ``CanonicalMemoryRestorePlan``.

    Phase 1 — ``_classify`` — reads existing target state and classifies every
    planned entity as ``CREATE`` or ``IDENTICAL``. Any ``CONFLICT`` aborts the
    entire classification; the caller is responsible for transaction
    rollback. No canonical DML is performed in Phase 1.

    Phase 2 — ``_mutate`` — inserts CREATE entities in dependency order
    inside the caller's open transaction. IDENTICAL entities perform no write.

    The executor does NOT commit, rollback, or open its own transaction.
    """

    def __init__(self, plan: CanonicalMemoryRestorePlan) -> None:
        self._plan = plan

    @property
    def plan(self) -> CanonicalMemoryRestorePlan:
        return self._plan

    def execute(self, conn: Any) -> CanonicalMemoryRestoreResult:
        classification = self._classify(conn)
        return self._mutate(conn, classification)

    # ------------------------------------------------------------------
    # Phase 1 — classification
    # ------------------------------------------------------------------

    def _classify(self, conn: Any) -> CanonicalMemoryRestoreClassification:
        from psycopg.rows import tuple_row

        plan = self._plan

        # Subjects
        subject_ids = tuple(s.target_persona_subject_id for s in plan.persona_subjects)
        existing_subjects = _executor_select_by_ids(
            conn,
            table="persona_subjects",
            id_column="persona_subject_id",
            ids=subject_ids,
        )
        subject_create: list[str] = []
        subject_identical: list[str] = []
        for planned in plan.persona_subjects:
            subject_id = planned.target_persona_subject_id
            existing = existing_subjects.get(subject_id)
            plan_values = {
                "persona_subject_id": planned.target_persona_subject_id,
                "user_id": planned.target_account_id,
                "display_name_snapshot": planned.display_name_snapshot,
                "lifecycle": planned.lifecycle,
                "created_at": planned.created_at,
                "updated_at": planned.updated_at,
            }
            if existing is None:
                subject_create.append(subject_id)
                continue
            if not _executor_row_equals(
                existing=existing,
                fields=_UNIFIED_MEMORY_SUBJECT_FIELDS,
                plan_values=plan_values,
            ):
                raise UnifiedMemoryRestoreConflictError(
                    message="persona_subject_conflict",
                    code="persona_subject_conflict",
                    details={
                        "persona_subject_id": subject_id,
                        "expected": plan_values,
                        "existing": {
                            field: existing.get(field)
                            for field in _UNIFIED_MEMORY_SUBJECT_FIELDS
                        },
                    },
                )
            subject_identical.append(subject_id)

        # Bindings
        binding_ids = tuple(b.target_binding_id for b in plan.persona_subject_bindings)
        existing_bindings = _executor_select_by_ids(
            conn,
            table="persona_subject_bindings",
            id_column="binding_id",
            ids=binding_ids,
        )
        binding_create: list[str] = []
        binding_identical: list[str] = []
        for planned in plan.persona_subject_bindings:
            binding_id = planned.target_binding_id
            existing = existing_bindings.get(binding_id)
            plan_values = {
                "binding_id": planned.target_binding_id,
                "persona_subject_id": planned.target_persona_subject_id,
                "subject_user_id": planned.target_account_id,
                "source_account_id": planned.target_account_id,
                "ref_kind": planned.ref_kind,
                "ref_id": planned.ref_id,
                "valid_from": planned.valid_from,
                "valid_until": planned.valid_until,
                "created_at": planned.created_at,
            }
            if existing is None:
                binding_create.append(binding_id)
                continue
            if not _executor_row_equals(
                existing=existing,
                fields=_UNIFIED_MEMORY_BINDING_FIELDS,
                plan_values=plan_values,
            ):
                raise UnifiedMemoryRestoreConflictError(
                    message="persona_binding_conflict",
                    code="persona_binding_conflict",
                    details={
                        "binding_id": binding_id,
                        "expected": plan_values,
                        "existing": {
                            field: existing.get(field)
                            for field in _UNIFIED_MEMORY_BINDING_FIELDS
                        },
                    },
                )
            binding_identical.append(binding_id)

        # Memory records
        memory_ids = tuple(m.target_memory_id for m in plan.memory_records)
        existing_memories = _executor_select_by_ids(
            conn,
            table="memory_records",
            id_column="memory_id",
            ids=memory_ids,
        )
        memory_create: list[str] = []
        memory_identical: list[str] = []
        for planned in plan.memory_records:
            memory_id = planned.target_memory_id
            existing = existing_memories.get(memory_id)
            plan_values = {
                "memory_id": planned.target_memory_id,
                "user_id": planned.target_account_id,
                "project_id": planned.target_project_id,
                "semantic_species": planned.semantic_species,
                "text_content": planned.text_content,
                "fact_key": planned.fact_key,
                "fact_value": planned.fact_value,
                "fact_confidence": planned.fact_confidence,
                "reviewed_at": planned.reviewed_at,
                "activated_at": planned.activated_at,
                "pinned": planned.pinned,
                "held": planned.held,
                "review_state": planned.review_state,
                "lifecycle_state": planned.lifecycle_state,
                "extensions": planned.extensions,
                "created_at": planned.created_at,
                "updated_at": planned.updated_at,
            }
            if existing is None:
                memory_create.append(memory_id)
                continue
            if not _executor_row_equals(
                existing=existing,
                fields=_UNIFIED_MEMORY_MEMORY_FIELDS,
                plan_values=plan_values,
            ):
                raise UnifiedMemoryRestoreConflictError(
                    message="memory_record_conflict",
                    code="memory_record_conflict",
                    details={
                        "memory_id": memory_id,
                        "expected": plan_values,
                        "existing": {
                            field: existing.get(field)
                            for field in _UNIFIED_MEMORY_MEMORY_FIELDS
                        },
                    },
                )
            memory_identical.append(memory_id)

        # Persona links
        link_ids = tuple(l.target_link_id for l in plan.memory_persona_links)
        existing_links = _executor_select_by_ids(
            conn,
            table="memory_persona_links",
            id_column="link_id",
            ids=link_ids,
        )
        link_create: list[str] = []
        link_identical: list[str] = []
        for planned in plan.memory_persona_links:
            link_id = planned.target_link_id
            existing = existing_links.get(link_id)
            plan_values = {
                "link_id": planned.target_link_id,
                "memory_id": planned.target_memory_id,
                "user_id": planned.target_account_id,
                "persona_subject_id": planned.target_persona_subject_id,
                "persona_user_id": planned.target_account_id,
                "link_kind": planned.link_kind,
                "created_at": planned.created_at,
            }
            if existing is None:
                link_create.append(link_id)
                continue
            if not _executor_row_equals(
                existing=existing,
                fields=_UNIFIED_MEMORY_LINK_FIELDS,
                plan_values=plan_values,
            ):
                raise UnifiedMemoryRestoreConflictError(
                    message="memory_persona_link_conflict",
                    code="memory_persona_link_conflict",
                    details={
                        "link_id": link_id,
                        "expected": plan_values,
                        "existing": {
                            field: existing.get(field)
                            for field in _UNIFIED_MEMORY_LINK_FIELDS
                        },
                    },
                )
            link_identical.append(link_id)

        # Provenance
        provenance_ids = tuple(p.target_provenance_id for p in plan.memory_provenance)
        existing_provenance = _executor_select_by_ids(
            conn,
            table="memory_provenance",
            id_column="provenance_id",
            ids=provenance_ids,
        )
        provenance_create: list[str] = []
        provenance_identical: list[str] = []
        for planned in plan.memory_provenance:
            provenance_id = planned.target_provenance_id
            existing = existing_provenance.get(provenance_id)
            plan_values = {
                "provenance_id": planned.target_provenance_id,
                "memory_id": planned.target_memory_id,
                "user_id": planned.target_account_id,
                "source_system": planned.source_system,
                "source_record_id": planned.source_record_id,
                "source_thread_id": planned.target_source_thread_id,
                "source_message_id": planned.target_source_message_id,
                "source_import_job_id": planned.source_import_job_id,
                "source_export_fingerprint": planned.source_export_fingerprint,
                "source_subject_kind": planned.source_subject_kind,
                "source_subject_id": planned.source_subject_id,
                "is_imported": planned.is_imported,
                "extensions": planned.extensions,
                "created_at": planned.created_at,
            }
            if existing is None:
                provenance_create.append(provenance_id)
                continue
            if not _executor_row_equals(
                existing=existing,
                fields=_UNIFIED_MEMORY_PROVENANCE_FIELDS,
                plan_values=plan_values,
            ):
                raise UnifiedMemoryRestoreConflictError(
                    message="memory_provenance_conflict",
                    code="memory_provenance_conflict",
                    details={
                        "provenance_id": provenance_id,
                        "expected": plan_values,
                        "existing": {
                            field: existing.get(field)
                            for field in _UNIFIED_MEMORY_PROVENANCE_FIELDS
                        },
                    },
                )
            provenance_identical.append(provenance_id)

        # UMS-11: suppression-tombstone classification. Identity is the stable
        # purge_receipt_id; semantic identity also covers the source-atom
        # fingerprint so a differing receipt id cannot quietly double-suppress
        # an atom that is already suppressed for this account.
        purge_tombstone_create: list[str] = []
        purge_tombstone_identical: list[str] = []
        purge_tombstone_ids = tuple(
            r.target_purge_receipt_id for r in plan.memory_purge_tombstones
        )
        existing_purge_tombstones = _executor_select_by_ids(
            conn,
            table="memory_purge_tombstones",
            id_column="purge_receipt_id",
            ids=purge_tombstone_ids,
        )
        existing_source_fingerprints: dict[str, str] = {}
        if purge_tombstone_ids:
            with conn.cursor(row_factory=tuple_row) as cur:
                cur.execute(
                    "SELECT source_atom_fingerprint, purge_receipt_id "
                    "FROM memory_purge_tombstones "
                    "WHERE user_id = %s AND source_atom_fingerprint IS NOT NULL",
                    (plan.target_account_id,),
                )
                for src_row in cur.fetchall():
                    existing_source_fingerprints[str(src_row[0])] = str(src_row[1])

        for planned in plan.memory_purge_tombstones:
            receipt_id = planned.target_purge_receipt_id
            plan_values = {
                "purge_receipt_id": receipt_id,
                "user_id": planned.target_account_id,
                "purged_record_fingerprint": planned.purged_record_fingerprint,
                "source_system": planned.source_system,
                "source_entity_kind": planned.source_entity_kind,
                "source_atom_fingerprint": planned.source_atom_fingerprint,
                "purged_at": planned.purged_at,
                "suppress_reimport": True,
            }
            if (
                planned.source_atom_fingerprint is not None
                and planned.source_atom_fingerprint in existing_source_fingerprints
                and existing_source_fingerprints[planned.source_atom_fingerprint]
                != receipt_id
            ):
                raise UnifiedMemoryRestoreConflictError(
                    message="memory_purge_tombstone_conflict",
                    code="memory_purge_tombstone_conflict",
                    details={
                        "source_atom_fingerprint": (planned.source_atom_fingerprint),
                        "existing_purge_receipt_id": existing_source_fingerprints[
                            planned.source_atom_fingerprint
                        ],
                    },
                )
            existing = existing_purge_tombstones.get(receipt_id)
            if existing is None:
                purge_tombstone_create.append(receipt_id)
                continue
            if not _executor_row_equals(
                existing=existing,
                fields=_PURGE_TOMBSTONE_FIELDS,
                plan_values=plan_values,
            ):
                raise UnifiedMemoryRestoreConflictError(
                    message="memory_purge_tombstone_conflict",
                    code="memory_purge_tombstone_conflict",
                    details={
                        "purge_receipt_id": receipt_id,
                        "expected": plan_values,
                        "existing": {
                            field: existing.get(field)
                            for field in _PURGE_TOMBSTONE_FIELDS
                        },
                    },
                )
            purge_tombstone_identical.append(receipt_id)

        # UMS-05C9: revision classification. Identity is the stable
        # revision_id; semantic identity also covers (memory_id,
        # revision_number) so a differing revision_id cannot quietly occupy
        # an already-populated sequence slot.
        revision_create: list[str] = []
        revision_identical: list[str] = []
        revision_ids = tuple(r.target_revision_id for r in plan.memory_revisions)
        existing_revisions = _executor_select_by_ids(
            conn,
            table="memory_revisions",
            id_column="revision_id",
            ids=revision_ids,
        )
        existing_revision_sequences: dict[tuple[str, int], str] = {}
        if existing_revisions:
            with conn.cursor(row_factory=tuple_row) as cur:
                cur.execute(
                    "SELECT memory_id, revision_number, revision_id "
                    "FROM memory_revisions WHERE user_id = %s",
                    (plan.target_account_id,),
                )
                for seq_row in cur.fetchall():
                    existing_revision_sequences[(str(seq_row[0]), int(seq_row[1]))] = (
                        str(seq_row[2])
                    )

        for planned in plan.memory_revisions:
            revision_id = planned.target_revision_id
            plan_values = {
                "revision_id": revision_id,
                "memory_id": planned.target_memory_id,
                "user_id": planned.target_account_id,
                "revision_number": planned.revision_number,
                "old_text_content": planned.old_text_content,
                "new_text_content": planned.new_text_content,
                "created_at": planned.created_at,
            }
            existing = existing_revisions.get(revision_id)
            if existing is None:
                occupant = existing_revision_sequences.get(
                    (planned.target_memory_id, planned.revision_number)
                )
                if occupant is not None and occupant != revision_id:
                    raise UnifiedMemoryRestoreConflictError(
                        message="memory_revision_sequence_conflict",
                        code="memory_revision_sequence_conflict",
                        details={
                            "memory_id": planned.target_memory_id,
                            "revision_number": planned.revision_number,
                            "expected_revision_id": revision_id,
                            "existing_revision_id": occupant,
                        },
                    )
                revision_create.append(revision_id)
                continue
            if not _executor_row_equals(
                existing=existing,
                fields=_UNIFIED_MEMORY_REVISION_FIELDS,
                plan_values=plan_values,
            ):
                raise UnifiedMemoryRestoreConflictError(
                    message="memory_revision_conflict",
                    code="memory_revision_conflict",
                    details={
                        "revision_id": revision_id,
                        "expected": plan_values,
                        "existing": {
                            field: existing.get(field)
                            for field in _UNIFIED_MEMORY_REVISION_FIELDS
                        },
                    },
                )
            revision_identical.append(revision_id)

        # UMS-05C10A-P: review-transition history classification. Identity is
        # the stable review_revision_id; semantic identity also covers
        # (memory_id, revision_number) so a differing ID cannot quietly
        # occupy an already-populated sequence slot.
        review_revision_create: list[str] = []
        review_revision_identical: list[str] = []
        review_revision_ids = tuple(
            r.target_review_revision_id for r in plan.memory_review_revisions
        )
        existing_review_revisions = _executor_select_by_ids(
            conn,
            table="memory_review_revisions",
            id_column="review_revision_id",
            ids=review_revision_ids,
        )
        existing_review_sequences: dict[tuple[str, int], str] = {}
        if existing_review_revisions:
            with conn.cursor(row_factory=tuple_row) as cur:
                cur.execute(
                    "SELECT memory_id, revision_number, review_revision_id "
                    "FROM memory_review_revisions WHERE user_id = %s",
                    (plan.target_account_id,),
                )
                for seq_row in cur.fetchall():
                    existing_review_sequences[(str(seq_row[0]), int(seq_row[1]))] = str(
                        seq_row[2]
                    )

        for planned in plan.memory_review_revisions:
            review_id = planned.target_review_revision_id
            plan_values = {
                "review_revision_id": review_id,
                "memory_id": planned.target_memory_id,
                "user_id": planned.target_account_id,
                "revision_number": planned.revision_number,
                "old_review_state": planned.old_review_state,
                "new_review_state": planned.new_review_state,
                "actor_account_id": planned.actor_account_id,
                "created_at": planned.created_at,
            }
            existing = existing_review_revisions.get(review_id)
            if existing is None:
                occupant = existing_review_sequences.get(
                    (planned.target_memory_id, planned.revision_number)
                )
                if occupant is not None and occupant != review_id:
                    raise UnifiedMemoryRestoreConflictError(
                        message="memory_review_revision_sequence_conflict",
                        code="memory_review_revision_sequence_conflict",
                        details={
                            "memory_id": planned.target_memory_id,
                            "revision_number": planned.revision_number,
                            "expected_review_revision_id": review_id,
                            "existing_review_revision_id": occupant,
                        },
                    )
                review_revision_create.append(review_id)
                continue
            if not _executor_row_equals(
                existing=existing,
                fields=_UNIFIED_MEMORY_REVIEW_REVISION_FIELDS,
                plan_values=plan_values,
            ):
                raise UnifiedMemoryRestoreConflictError(
                    message="memory_review_revision_conflict",
                    code="memory_review_revision_conflict",
                    details={
                        "review_revision_id": review_id,
                        "expected": plan_values,
                        "existing": {
                            field: existing.get(field)
                            for field in _UNIFIED_MEMORY_REVIEW_REVISION_FIELDS
                        },
                    },
                )
            review_revision_identical.append(review_id)

        # UMS-05C10B-P: lifecycle history classification. Identity is the
        # stable lifecycle_revision_id; semantic identity also covers
        # (memory_id, revision_number) so a differing ID cannot quietly
        # occupy an already-populated sequence slot.
        lifecycle_create: list[str] = []
        lifecycle_identical: list[str] = []
        lifecycle_ids = tuple(
            r.target_lifecycle_revision_id for r in plan.memory_lifecycle_revisions
        )
        existing_lifecycle = _executor_select_by_ids(
            conn,
            table="memory_lifecycle_revisions",
            id_column="lifecycle_revision_id",
            ids=lifecycle_ids,
        )
        existing_lifecycle_sequences: dict[tuple[str, int], str] = {}
        # Scan the account's existing sequence slots unconditionally. Gating
        # this on "a planned ID already exists" would let a wholly new stable
        # ID quietly occupy an already-populated (memory_id, revision_number)
        # slot and surface later as a raw database constraint violation
        # instead of a clean conflict.
        with conn.cursor(row_factory=tuple_row) as cur:
            cur.execute(
                "SELECT memory_id, revision_number, lifecycle_revision_id "
                "FROM memory_lifecycle_revisions WHERE user_id = %s",
                (plan.target_account_id,),
            )
            for seq_row in cur.fetchall():
                existing_lifecycle_sequences[(str(seq_row[0]), int(seq_row[1]))] = str(
                    seq_row[2]
                )

        for planned in plan.memory_lifecycle_revisions:
            lifecycle_id = planned.target_lifecycle_revision_id
            plan_values = {
                "lifecycle_revision_id": lifecycle_id,
                "memory_id": planned.target_memory_id,
                "user_id": planned.target_account_id,
                "revision_number": planned.revision_number,
                "old_lifecycle_state": planned.old_lifecycle_state,
                "new_lifecycle_state": planned.new_lifecycle_state,
                "created_at": planned.created_at,
            }
            existing = existing_lifecycle.get(lifecycle_id)
            if existing is None:
                occupant = existing_lifecycle_sequences.get(
                    (planned.target_memory_id, planned.revision_number)
                )
                if occupant is not None and occupant != lifecycle_id:
                    raise UnifiedMemoryRestoreConflictError(
                        message="memory_lifecycle_revision_sequence_conflict",
                        code="memory_lifecycle_revision_sequence_conflict",
                        details={
                            "memory_id": planned.target_memory_id,
                            "revision_number": planned.revision_number,
                            "expected_lifecycle_revision_id": lifecycle_id,
                            "existing_lifecycle_revision_id": occupant,
                        },
                    )
                lifecycle_create.append(lifecycle_id)
                continue
            if not _executor_row_equals(
                existing=existing,
                fields=_UNIFIED_MEMORY_LIFECYCLE_REVISION_FIELDS,
                plan_values=plan_values,
            ):
                raise UnifiedMemoryRestoreConflictError(
                    message="memory_lifecycle_revision_conflict",
                    code="memory_lifecycle_revision_conflict",
                    details={
                        "lifecycle_revision_id": lifecycle_id,
                        "expected": plan_values,
                        "existing": {
                            field: existing.get(field)
                            for field in _UNIFIED_MEMORY_LIFECYCLE_REVISION_FIELDS
                        },
                    },
                )
            lifecycle_identical.append(lifecycle_id)

        return CanonicalMemoryRestoreClassification(
            target_account_id=plan.target_account_id,
            source_account_id=plan.source_account_id,
            subject_create_ids=tuple(subject_create),
            subject_identical_ids=tuple(subject_identical),
            binding_create_ids=tuple(binding_create),
            binding_identical_ids=tuple(binding_identical),
            memory_create_ids=tuple(memory_create),
            memory_identical_ids=tuple(memory_identical),
            link_create_ids=tuple(link_create),
            link_identical_ids=tuple(link_identical),
            provenance_create_ids=tuple(provenance_create),
            provenance_identical_ids=tuple(provenance_identical),
            revision_create_ids=tuple(revision_create),
            revision_identical_ids=tuple(revision_identical),
            review_revision_create_ids=tuple(review_revision_create),
            review_revision_identical_ids=tuple(review_revision_identical),
            lifecycle_revision_create_ids=tuple(lifecycle_create),
            lifecycle_revision_identical_ids=tuple(lifecycle_identical),
            purge_tombstone_create_ids=tuple(purge_tombstone_create),
            purge_tombstone_identical_ids=tuple(purge_tombstone_identical),
        )

    # ------------------------------------------------------------------
    # Phase 2 — mutation
    # ------------------------------------------------------------------

    def _mutate(
        self,
        conn: Any,
        classification: CanonicalMemoryRestoreClassification,
    ) -> CanonicalMemoryRestoreResult:
        plan = self._plan

        # Insert in exact dependency order.
        self._insert_subjects(conn, plan, classification)
        self._insert_bindings(conn, plan, classification)
        self._insert_memories(conn, plan, classification)
        self._insert_links(conn, plan, classification)
        self._insert_provenance(conn, plan, classification)
        # UMS-05C9: revisions persist last so their parent memory_records row
        # already exists inside the same transaction.
        self._insert_revisions(conn, plan, classification)
        # UMS-05C10A-P: review-transition history persists after the parent
        # memory_records row, inside the same transaction.
        self._insert_review_revisions(conn, plan, classification)
        # UMS-05C10B-P: lifecycle-transition history persists after the
        # parent memory_records row, inside the same transaction.
        self._insert_lifecycle_revisions(conn, plan, classification)
        # UMS-11: suppression tombstones persist inside the same transaction.
        # They are inserted last because they carry no dependency on a live
        # parent memory -- the parent they describe is deliberately absent.
        self._insert_purge_tombstones(conn, plan, classification)

        return CanonicalMemoryRestoreResult(
            target_account_id=plan.target_account_id,
            source_account_id=plan.source_account_id,
            subject_created_count=len(classification.subject_create_ids),
            subject_identical_count=len(classification.subject_identical_ids),
            binding_created_count=len(classification.binding_create_ids),
            binding_identical_count=len(classification.binding_identical_ids),
            memory_created_count=len(classification.memory_create_ids),
            memory_identical_count=len(classification.memory_identical_ids),
            link_created_count=len(classification.link_create_ids),
            link_identical_count=len(classification.link_identical_ids),
            provenance_created_count=len(classification.provenance_create_ids),
            provenance_identical_count=len(classification.provenance_identical_ids),
            revision_created_count=len(classification.revision_create_ids),
            revision_identical_count=len(classification.revision_identical_ids),
            review_revision_created_count=len(
                classification.review_revision_create_ids
            ),
            review_revision_identical_count=len(
                classification.review_revision_identical_ids
            ),
            lifecycle_revision_created_count=len(
                classification.lifecycle_revision_create_ids
            ),
            purge_tombstone_created_count=len(
                classification.purge_tombstone_create_ids
            ),
            purge_tombstone_identical_count=len(
                classification.purge_tombstone_identical_ids
            ),
            lifecycle_revision_identical_count=len(
                classification.lifecycle_revision_identical_ids
            ),
        )

    def _insert_subjects(
        self,
        conn: Any,
        plan: CanonicalMemoryRestorePlan,
        classification: CanonicalMemoryRestoreClassification,
    ) -> None:
        if not classification.subject_create_ids:
            return
        create_ids = set(classification.subject_create_ids)
        rows = [
            s
            for s in plan.persona_subjects
            if s.target_persona_subject_id in create_ids
        ]
        rows.sort(key=lambda s: s.target_persona_subject_id)
        try:
            with conn.cursor() as cur:
                for s in rows:
                    cur.execute(
                        'INSERT INTO "persona_subjects" '
                        "(persona_subject_id, user_id, display_name_snapshot, "
                        "lifecycle, created_at, updated_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s)",
                        (
                            s.target_persona_subject_id,
                            s.target_account_id,
                            s.display_name_snapshot,
                            s.lifecycle,
                            s.created_at,
                            s.updated_at,
                        ),
                    )
        except Exception as exc:
            raise UnifiedMemoryRestorePersistenceError(
                message="persona_subject_insert_failed",
                code="persona_subject_insert_failed",
                details={
                    "subject_ids": sorted(create_ids),
                    "reason": str(exc),
                },
            ) from exc

    def _insert_bindings(
        self,
        conn: Any,
        plan: CanonicalMemoryRestorePlan,
        classification: CanonicalMemoryRestoreClassification,
    ) -> None:
        if not classification.binding_create_ids:
            return
        create_ids = set(classification.binding_create_ids)
        rows = [
            b
            for b in plan.persona_subject_bindings
            if b.target_binding_id in create_ids
        ]
        rows.sort(
            key=lambda b: (
                b.target_persona_subject_id,
                b.valid_from,
                b.target_binding_id,
            )
        )
        try:
            with conn.cursor() as cur:
                for b in rows:
                    cur.execute(
                        'INSERT INTO "persona_subject_bindings" '
                        "(binding_id, persona_subject_id, subject_user_id, "
                        "source_account_id, ref_kind, ref_id, "
                        "valid_from, valid_until, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        (
                            b.target_binding_id,
                            b.target_persona_subject_id,
                            b.target_account_id,
                            b.target_account_id,
                            b.ref_kind,
                            b.ref_id,
                            b.valid_from,
                            b.valid_until,
                            b.created_at,
                        ),
                    )
        except Exception as exc:
            raise UnifiedMemoryRestorePersistenceError(
                message="persona_binding_insert_failed",
                code="persona_binding_insert_failed",
                details={
                    "binding_ids": sorted(create_ids),
                    "reason": str(exc),
                },
            ) from exc

    def _insert_memories(
        self,
        conn: Any,
        plan: CanonicalMemoryRestorePlan,
        classification: CanonicalMemoryRestoreClassification,
    ) -> None:
        if not classification.memory_create_ids:
            return
        create_ids = set(classification.memory_create_ids)
        rows = [m for m in plan.memory_records if m.target_memory_id in create_ids]
        rows.sort(key=lambda m: m.target_memory_id)
        try:
            from psycopg.types.json import Json  # type: ignore

            with conn.cursor() as cur:
                for m in rows:
                    cur.execute(
                        'INSERT INTO "memory_records" '
                        "(memory_id, user_id, project_id, semantic_species, "
                        "text_content, fact_key, fact_value, fact_confidence, "
                        "reviewed_at, activated_at, pinned, held, "
                        "review_state, lifecycle_state, extensions, "
                        "created_at, updated_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                        "%s, %s, %s, %s, %s, %s, %s)",
                        (
                            m.target_memory_id,
                            m.target_account_id,
                            m.target_project_id,
                            m.semantic_species,
                            m.text_content,
                            m.fact_key,
                            m.fact_value,
                            m.fact_confidence,
                            m.reviewed_at,
                            m.activated_at,
                            m.pinned,
                            m.held,
                            m.review_state,
                            m.lifecycle_state,
                            Json(m.extensions) if m.extensions is not None else None,
                            m.created_at,
                            m.updated_at,
                        ),
                    )
        except Exception as exc:
            raise UnifiedMemoryRestorePersistenceError(
                message="memory_record_insert_failed",
                code="memory_record_insert_failed",
                details={
                    "memory_ids": sorted(create_ids),
                    "reason": str(exc),
                },
            ) from exc

    def _insert_revisions(
        self,
        conn: Any,
        plan: CanonicalMemoryRestorePlan,
        classification: CanonicalMemoryRestoreClassification,
    ) -> None:
        if not classification.revision_create_ids:
            return
        create_ids = set(classification.revision_create_ids)
        rows = [r for r in plan.memory_revisions if r.target_revision_id in create_ids]
        rows.sort(
            key=lambda r: (
                r.target_memory_id,
                r.revision_number,
                r.target_revision_id,
            )
        )
        try:
            with conn.cursor() as cur:
                for r in rows:
                    cur.execute(
                        'INSERT INTO "memory_revisions" '
                        "(revision_id, memory_id, user_id, revision_number, "
                        "old_text_content, new_text_content, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        (
                            r.target_revision_id,
                            r.target_memory_id,
                            r.target_account_id,
                            r.revision_number,
                            r.old_text_content,
                            r.new_text_content,
                            r.created_at,
                        ),
                    )
        except Exception as exc:
            raise UnifiedMemoryRestorePersistenceError(
                message="memory_revision_insert_failed",
                code="memory_revision_insert_failed",
                details={
                    "revision_ids": sorted(create_ids),
                    "reason": str(exc),
                },
            ) from exc

    def _insert_purge_tombstones(
        self,
        conn: Any,
        plan: CanonicalMemoryRestorePlan,
        classification: CanonicalMemoryRestoreClassification,
    ) -> None:
        """UMS-11. Persist minimum non-content suppression tombstones.

        Restoring these is what makes an erasure survive migration: without
        them, a source atom purged on the source instance would be silently
        resurrectable on the destination.

        Deliberately *not* parent-ordered. Unlike every revision family, a
        tombstone has no live ``memory_records`` parent -- that row was
        deleted by the purge -- so this insert neither waits for nor requires
        any canonical memory row.
        """
        if not classification.purge_tombstone_create_ids:
            return
        create_ids = set(classification.purge_tombstone_create_ids)
        rows = [
            r
            for r in plan.memory_purge_tombstones
            if r.target_purge_receipt_id in create_ids
        ]
        rows.sort(key=lambda r: r.target_purge_receipt_id)
        try:
            with conn.cursor() as cur:
                for r in rows:
                    cur.execute(
                        'INSERT INTO "memory_purge_tombstones" '
                        "(purge_receipt_id, user_id, purged_record_fingerprint, "
                        "source_system, source_entity_kind, "
                        "source_atom_fingerprint, purged_at, suppress_reimport) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                        (
                            r.target_purge_receipt_id,
                            r.target_account_id,
                            r.purged_record_fingerprint,
                            r.source_system,
                            r.source_entity_kind,
                            r.source_atom_fingerprint,
                            r.purged_at,
                            True,
                        ),
                    )
        except Exception as exc:
            raise UnifiedMemoryRestorePersistenceError(
                message="memory_purge_tombstone_insert_failed",
                code="memory_purge_tombstone_insert_failed",
                details={
                    "purge_receipt_ids": sorted(create_ids),
                    "reason": str(exc),
                },
            ) from exc

    def _insert_lifecycle_revisions(
        self,
        conn: Any,
        plan: CanonicalMemoryRestorePlan,
        classification: CanonicalMemoryRestoreClassification,
    ) -> None:
        """UMS-05C10B-P. Persist lifecycle-transition history last so the
        parent ``memory_records`` row already exists in the same transaction.
        """
        if not classification.lifecycle_revision_create_ids:
            return
        create_ids = set(classification.lifecycle_revision_create_ids)
        rows = [
            r
            for r in plan.memory_lifecycle_revisions
            if r.target_lifecycle_revision_id in create_ids
        ]
        rows.sort(
            key=lambda r: (
                r.target_memory_id,
                r.revision_number,
                r.target_lifecycle_revision_id,
            )
        )
        try:
            with conn.cursor() as cur:
                for r in rows:
                    cur.execute(
                        'INSERT INTO "memory_lifecycle_revisions" '
                        "(lifecycle_revision_id, memory_id, user_id, "
                        "revision_number, old_lifecycle_state, "
                        "new_lifecycle_state, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        (
                            r.target_lifecycle_revision_id,
                            r.target_memory_id,
                            r.target_account_id,
                            r.revision_number,
                            r.old_lifecycle_state,
                            r.new_lifecycle_state,
                            r.created_at,
                        ),
                    )
        except Exception as exc:
            raise UnifiedMemoryRestorePersistenceError(
                message="memory_lifecycle_revision_insert_failed",
                code="memory_lifecycle_revision_insert_failed",
                details={
                    "lifecycle_revision_ids": sorted(create_ids),
                    "reason": str(exc),
                },
            ) from exc

    def _insert_review_revisions(
        self,
        conn: Any,
        plan: CanonicalMemoryRestorePlan,
        classification: CanonicalMemoryRestoreClassification,
    ) -> None:
        """UMS-05C10A-P. Persist review-transition history last so the parent
        ``memory_records`` row already exists inside the same transaction.
        """
        if not classification.review_revision_create_ids:
            return
        create_ids = set(classification.review_revision_create_ids)
        rows = [
            r
            for r in plan.memory_review_revisions
            if r.target_review_revision_id in create_ids
        ]
        rows.sort(
            key=lambda r: (
                r.target_memory_id,
                r.revision_number,
                r.target_review_revision_id,
            )
        )
        try:
            with conn.cursor() as cur:
                for r in rows:
                    cur.execute(
                        'INSERT INTO "memory_review_revisions" '
                        "(review_revision_id, memory_id, user_id, "
                        "revision_number, old_review_state, new_review_state, "
                        "actor_account_id, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                        (
                            r.target_review_revision_id,
                            r.target_memory_id,
                            r.target_account_id,
                            r.revision_number,
                            r.old_review_state,
                            r.new_review_state,
                            r.actor_account_id,
                            r.created_at,
                        ),
                    )
        except Exception as exc:
            raise UnifiedMemoryRestorePersistenceError(
                message="memory_review_revision_insert_failed",
                code="memory_review_revision_insert_failed",
                details={
                    "review_revision_ids": sorted(create_ids),
                    "reason": str(exc),
                },
            ) from exc

    def _insert_links(
        self,
        conn: Any,
        plan: CanonicalMemoryRestorePlan,
        classification: CanonicalMemoryRestoreClassification,
    ) -> None:
        if not classification.link_create_ids:
            return
        create_ids = set(classification.link_create_ids)
        rows = [l for l in plan.memory_persona_links if l.target_link_id in create_ids]
        rows.sort(
            key=lambda l: (
                l.target_memory_id,
                l.target_persona_subject_id,
                l.link_kind,
                l.target_link_id,
            )
        )
        try:
            with conn.cursor() as cur:
                for l in rows:
                    cur.execute(
                        'INSERT INTO "memory_persona_links" '
                        "(link_id, memory_id, user_id, persona_subject_id, "
                        "persona_user_id, link_kind, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        (
                            l.target_link_id,
                            l.target_memory_id,
                            l.target_account_id,
                            l.target_persona_subject_id,
                            l.target_account_id,
                            l.link_kind,
                            l.created_at,
                        ),
                    )
        except Exception as exc:
            raise UnifiedMemoryRestorePersistenceError(
                message="memory_persona_link_insert_failed",
                code="memory_persona_link_insert_failed",
                details={
                    "link_ids": sorted(create_ids),
                    "reason": str(exc),
                },
            ) from exc

    def _insert_provenance(
        self,
        conn: Any,
        plan: CanonicalMemoryRestorePlan,
        classification: CanonicalMemoryRestoreClassification,
    ) -> None:
        if not classification.provenance_create_ids:
            return
        create_ids = set(classification.provenance_create_ids)
        rows = [
            p for p in plan.memory_provenance if p.target_provenance_id in create_ids
        ]
        rows.sort(
            key=lambda p: (
                p.target_memory_id,
                p.target_provenance_id,
            )
        )
        try:
            from psycopg.types.json import Json  # type: ignore

            with conn.cursor() as cur:
                for p in rows:
                    cur.execute(
                        'INSERT INTO "memory_provenance" '
                        "(provenance_id, memory_id, user_id, source_system, "
                        "source_record_id, source_thread_id, source_message_id, "
                        "source_import_job_id, source_export_fingerprint, "
                        "source_subject_kind, source_subject_id, is_imported, "
                        "extensions, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                        "%s, %s, %s, %s)",
                        (
                            p.target_provenance_id,
                            p.target_memory_id,
                            p.target_account_id,
                            p.source_system,
                            p.source_record_id,
                            p.target_source_thread_id,
                            p.target_source_message_id,
                            p.source_import_job_id,
                            p.source_export_fingerprint,
                            p.source_subject_kind,
                            p.source_subject_id,
                            p.is_imported,
                            Json(p.extensions) if p.extensions is not None else None,
                            p.created_at,
                        ),
                    )
        except Exception as exc:
            raise UnifiedMemoryRestorePersistenceError(
                message="memory_provenance_insert_failed",
                code="memory_provenance_insert_failed",
                details={
                    "provenance_ids": sorted(create_ids),
                    "reason": str(exc),
                },
            ) from exc
