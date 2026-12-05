"""Internal structured acquisition and explicitly admitted snapshot persistence."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from fastapi import Request, routing

from guardian.connections.notion import acquisition, credentials, normalization
from guardian.core.storage import create_storage_from_env
from guardian.services import structured_content_store as store
from guardian.services.structured_content import NormalizedContent


@dataclass(frozen=True)
class NotionSelection:
    """Each selected root includes its containment descendants and record bodies."""

    project_id: int
    namespace: str
    roots: tuple[acquisition.Root, ...]

    def __post_init__(self):
        if (
            type(self.project_id) is not int
            or self.project_id <= 0
            or not isinstance(self.namespace, str)
            or not self.namespace.strip()
        ):
            raise ValueError("A destination Project and logical source are required")
        if (
            not isinstance(self.roots, tuple)
            or not 0 < len(self.roots) <= 500
            or not all(isinstance(root, acquisition.Root) for root in self.roots)
        ):
            raise ValueError("An explicit bounded root selection is required")


@dataclass(frozen=True)
class AcquiredContent:
    account_id: str
    selection: NotionSelection
    source_workspace_id: str | None
    started_at: str
    finished_at: str
    coverage: acquisition.Coverage
    normalized: NormalizedContent | None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _authorized_account(request: Request, db: Any, project_id: int) -> str:
    owner = store.authenticated_owner(request)
    # Use the actual mounted operation and launch posture, including flag and
    # beta-core quarantine. Setup-only access cannot satisfy this check.
    manifest = getattr(request.app.state, "supported_profile_manifest", None)
    if manifest is not None and not manifest.allows_route("notion_knowledge"):
        raise PermissionError("Notion reads are unavailable in this profile")
    iter_routes = getattr(routing, "iter_route_contexts", iter)
    if not any(
        getattr(route, "operation_id", None) == "notion_content_read"
        for route in iter_routes(request.app.routes)
    ):
        raise PermissionError("Notion read operation is unavailable")
    with db.get_session() as session:
        store.require_project(session, owner, project_id)
    return owner


def acquire_notion_content(
    request: Request,
    db: Any,
    selection: NotionSelection,
    *,
    limits: acquisition.Limits = acquisition.Limits(),
) -> AcquiredContent:
    started = _now()
    owner = _authorized_account(request, db, selection.project_id)
    connection = credentials.AcquisitionConnection(db, owner)
    connection.token()

    def authorize() -> str:
        if _authorized_account(request, db, selection.project_id) != owner:
            raise PermissionError("Acquisition account changed")
        return connection.token()

    capture = acquisition.acquire(selection.roots, authorize, limits)
    normalized = None
    try:
        normalized = normalization.normalize(
            namespace=selection.namespace,
            acquired_at=started,
            objects=list(capture.objects.values()),
            children=capture.children,
            records=capture.records,
        )
    except (KeyError, ValueError, TypeError, AttributeError, RecursionError):
        # G1 rejects contradictory or malformed input. Never claim a complete
        # capture or expose an unresolved raw response as the native result.
        capture.coverage.normalization_failed = True
    authorize()
    capture.coverage.finish()
    return AcquiredContent(
        account_id=owner,
        selection=selection,
        source_workspace_id=connection.workspace_id,
        started_at=started,
        finished_at=_now(),
        coverage=capture.coverage,
        normalized=normalized,
    )


def persist_selected_notion_content(
    request: Request,
    db: Any,
    selection: NotionSelection,
    admission_key: str,
    *,
    limits=acquisition.Limits(),
    storage=None,
):
    """Internal explicit import. G3 portability gates any future user entry point."""
    store.validate_admission_key(admission_key)
    capture = acquire_notion_content(request, db, selection, limits=limits)
    # Revision strings and property IDs are observed outside the G1 body
    # sanitizer. Decline unsafe lineage instead of storing a signed locator.
    metadata = [admission_key, selection.namespace, capture.source_workspace_id]
    for revision in capture.coverage.revisions:
        metadata.extend((revision.revision, revision.last_edited_time))
    metadata.extend(read.source.property_id for read in capture.coverage.reads)
    if any(
        isinstance(value, str) and normalization._secret_url(value)
        for value in metadata
    ):
        raise ValueError("Credential-bearing snapshot lineage")
    return store._persist_acquired(
        request, db, admission_key, capture, storage or create_storage_from_env()
    )
