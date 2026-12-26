"""
Projects Routes
~~~~~~~~~~~~~~~

Project creation and management endpoints.
Includes default "General" project initialization.
"""

import logging
import re
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from guardian.core.default_project import (
    DEFAULT_PROJECT_NAME,
    canonicalize_default_project,
    is_default_project_name,
    normalize_projects_for_listing,
)
from guardian.core.project_lifecycle import (
    ProjectLifecycleError,
    require_mutable_project_container,
    require_project_deletable,
)
from guardian.core.project_ownership import (
    PROJECT_OWNERSHIP_AUTHORITY_CONFLICT,
    classify_project_ownership,
    project_row_for_presentation,
)
from guardian.core.repository_authority import (
    ActiveBindingAlreadyExists,
    AccountProjectMismatch,
    ProjectNotFound,
)
from guardian.core.repository_discovery import RepositoryDiscoveryError
from guardian.core.repository_import import (
    CandidateActorMismatch,
    CandidateNotFound,
    CandidateRevalidationFailed,
    InvalidImportTarget,
    RepositoryAlreadyLinked,
    RepositoryBindingAmbiguous,
    RepositoryBindingOwnedByAnotherAccount,
    RepositoryImportError,
    import_explicit_repository_candidate,
)
from guardian.core.repository_search import (
    InvalidRepositorySearchQuery,
    RepositorySearchEnumerationFailed,
    RepositorySearchError,
    RepositorySearchUnavailable,
    search_project_repository,
)

logger = logging.getLogger(__name__)

# Import shared dependencies from core module (avoids circular imports)
try:
    from guardian.core.auth_dependencies import (  # noqa: F401
        get_current_user_id,
    )
    from guardian.core.dependencies import (
        _auth_mode,
        RequestUserScope,
        chatlog_db,
        get_account_user_scope as get_request_user_scope,
        get_single_user_id,
        is_private_preview,
        require_account_session as require_api_key,
    )
except ImportError:
    chatlog_db = None
    RequestUserScope = object  # type: ignore[assignment]

    def require_api_key(api_key: str = "") -> str:  # type: ignore[unused-argument]
        return api_key

    def get_request_user_scope():  # type: ignore[unused-argument]
        return None

    def get_single_user_id() -> str:  # type: ignore[unused-argument]
        return "local"

    def get_current_user_id(request):  # type: ignore[unused-argument]
        return get_single_user_id()

    def _auth_mode() -> str:
        return "remote"

    def is_private_preview() -> bool:
        return True


# Helper: ensure default project exists at startup
def ensure_loose_threads_project():
    """
    Ensure the default 'General' project exists for threads without a specified project.
    This function should be called during application startup, not at import time.

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        # Ensure the canonical default project exists (named "General" via DEFAULT_PROJECT_NAME)
        project_id = canonicalize_default_project(chatlog_db, logger=logger)
        if project_id is None:
            logger.warning("[projects] Failed to resolve default project")
            return False
        logger.info(
            "[projects] Ensured default project '%s' (id=%s) exists",
            DEFAULT_PROJECT_NAME,
            project_id,
        )
        return True
    except Exception as e:
        logger.warning("[projects] Failed to ensure default project: %s", e)
        return False


class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = ""
    user_id: Optional[str] = None

    model_config = ConfigDict(extra="ignore")


class RepositoryCandidateImportRequest(BaseModel):
    """Authenticated human/API import request; never a model tool schema."""

    discovery_root: str
    candidate_relative_path: str
    project_id: Optional[int] = None
    project_name: Optional[str] = None
    project_description: Optional[str] = None

    model_config = ConfigDict(extra="forbid")


def _request_account_id(
    request_user_scope: RequestUserScope,
) -> str:
    account_id = str(
        getattr(request_user_scope, "account_id", "") or ""
    ).strip()
    if account_id:
        return account_id

    user_id = str(getattr(request_user_scope, "user_id", "") or "").strip()
    if user_id:
        return user_id

    return get_single_user_id()


def _resolve_project_owner_hint(
    raw_user_id: str | None,
    request_user_scope: RequestUserScope,
) -> str:
    requested_user_id = str(raw_user_id or "").strip()
    account_id = _request_account_id(request_user_scope)
    if getattr(request_user_scope, "multi_user_enabled", False):
        if requested_user_id and requested_user_id != account_id:
            raise HTTPException(
                status_code=403,
                detail="Requested user_id does not match the authenticated account",
            )
        return account_id
    return requested_user_id or account_id


def _read_project_records() -> dict[int, Any]:
    """Only a complete, identifiable snapshot can establish a missing Project."""
    try:
        # A bare list, even an empty one, cannot attest that this request reached
        # persistence. Require one matching statement before visibility filtering.
        snapshots = []
        projects = chatlog_db.list_projects(observe=snapshots.append)
        if not isinstance(projects, list) or snapshots != [projects]:
            raise ValueError("Expected a complete current Project observation")
        records = {}
        for project in snapshots[0]:
            key = (
                project.get("id")
                if isinstance(project, dict)
                else getattr(project, "id", None)
            )
            if isinstance(key, str) and key.isdecimal():
                key = int(key)
            if type(key) is not int or key <= 0 or key in records:
                raise ValueError("Invalid or ambiguous Project identity")
            records[key] = project
        return records
    except Exception:
        logger.warning("[projects] Project observation unavailable")
        raise HTTPException(status_code=503, detail="Projects unavailable") from None


def _get_project_record(project_id: int) -> Any | None:
    return _read_project_records().get(project_id)


def _require_project_account_scope(
    project_id: int,
    request_user_scope: RequestUserScope,
) -> dict[str, Any]:
    project = _get_project_record(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    ownership = classify_project_ownership(project)
    if ownership.has_authority_conflict:
        raise HTTPException(
            status_code=409,
            detail={
                "code": PROJECT_OWNERSHIP_AUTHORITY_CONFLICT,
                "message": "Project ownership metadata conflicts with canonical authority.",
            },
        )

    if getattr(request_user_scope, "multi_user_enabled", False):
        account_id = _request_account_id(request_user_scope)
        if ownership.canonical_owner_id != account_id:
            raise HTTPException(
                status_code=403,
                detail="Project does not belong to the authenticated account",
            )

    return project_row_for_presentation(project, ownership)


def _project_lifecycle_error_response(
    exc: ProjectLifecycleError,
) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={"ok": False, "error": exc.code, "message": exc.message},
    )


router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
    dependencies=[Depends(require_api_key)],
)
api_router = APIRouter(
    prefix="/api/projects",
    tags=["Projects"],
    dependencies=[Depends(require_api_key)],
)


@router.get("")
@api_router.get("")
def list_projects(
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """
    Return all projects as a list for compatibility with frontend /api/projects calls.
    """
    raw_projects = _read_project_records()
    try:
        projects = []
        account_id = _request_account_id(request_user_scope)
        for project in raw_projects.values():
            ownership = classify_project_ownership(project)
            row = project_row_for_presentation(project, ownership)
            if ownership.has_authority_conflict:
                logger.warning(
                    "[projects] suppressed project id=%s classification=%s",
                    row.get("id"),
                    ownership.classification,
                )
                continue
            if (
                getattr(request_user_scope, "multi_user_enabled", False)
                and ownership.canonical_owner_id != account_id
            ):
                continue
            projects.append(row)
        return normalize_projects_for_listing(projects)
    except Exception:
        logger.warning("[projects] Project listing projection unavailable")
        raise HTTPException(status_code=503, detail="Projects unavailable") from None


@router.post("")
@api_router.post("")
def create_project(
    body: ProjectCreate,
    request: Request = None,
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """
    Create a new project.

    Args:
        body: Project name and optional description

    Returns:
        Created project dict with id, name, description
    """
    try:
        owner_id = _resolve_project_owner_hint(
            body.user_id,
            request_user_scope,
        )
        requested_name = (
            DEFAULT_PROJECT_NAME
            if is_default_project_name(body.name)
            else body.name
        )
        persisted_description = body.description or ""
        if getattr(request_user_scope, "multi_user_enabled", False):
            project_id = chatlog_db.create_project(
                requested_name, persisted_description, user_id=owner_id
            )
        else:
            project_id = chatlog_db.create_project(
                requested_name, persisted_description
            )
        return {
            "id": project_id,
            "name": requested_name,
            "description": body.description or "",
        }
    except HTTPException:
        raise
    except Exception as e:
        return JSONResponse(
            status_code=400, content={"ok": False, "error": str(e)}
        )


def _repository_import_error_response(exc: Exception) -> HTTPException:
    if isinstance(exc, (InvalidImportTarget, RepositoryDiscoveryError)):
        return HTTPException(
            status_code=400,
            detail={
                "code": "repository_import_invalid_request",
                "message": "Repository import request is invalid.",
            },
        )
    if isinstance(exc, (AccountProjectMismatch, CandidateActorMismatch)):
        return HTTPException(
            status_code=403,
            detail={
                "code": "repository_import_forbidden",
                "message": "Repository import is not authorized for this account.",
            },
        )
    if isinstance(exc, (CandidateNotFound, ProjectNotFound)):
        return HTTPException(
            status_code=404,
            detail={
                "code": "repository_import_candidate_not_found",
                "message": "Selected repository candidate was not found.",
            },
        )
    if isinstance(
        exc,
        (
            CandidateRevalidationFailed,
            RepositoryAlreadyLinked,
            RepositoryBindingAmbiguous,
            RepositoryBindingOwnedByAnotherAccount,
            ActiveBindingAlreadyExists,
        ),
    ):
        return HTTPException(
            status_code=409,
            detail={
                "code": "repository_import_conflict",
                "message": "Repository import conflicts with current authority.",
            },
        )
    if isinstance(exc, RepositoryImportError):
        return HTTPException(
            status_code=400,
            detail={
                "code": "repository_import_invalid_request",
                "message": "Repository import request is invalid.",
            },
        )
    return HTTPException(
        status_code=500,
        detail={
            "code": "repository_import_internal_error",
            "message": "Repository import could not be completed.",
        },
    )


def _require_local_repository_import(
    request_user_scope: RequestUserScope,
) -> None:
    """Keep caller-selected server paths inside the local single-user posture."""
    try:
        allowed = (
            not getattr(request_user_scope, "multi_user_enabled", False)
            and not is_private_preview()
            and _auth_mode() == "local"
        )
    except Exception:
        allowed = False
    if allowed:
        return

    raise HTTPException(
        status_code=403,
        detail={
            "code": "repository_import_forbidden",
            "message": (
                "Raw-path repository import is available only in the local "
                "single-user profile."
            ),
        },
    )


@api_router.post("/repository-import")
def import_repository_candidate_route(
    body: RepositoryCandidateImportRequest,
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Explicit authenticated candidate import; route owns commit or rollback."""
    _require_local_repository_import(request_user_scope)
    account_id = _request_account_id(request_user_scope)
    if chatlog_db is None or not hasattr(chatlog_db, "get_session"):
        raise _repository_import_error_response(RuntimeError("database unavailable"))

    try:
        with chatlog_db.get_session() as session:
            try:
                result = import_explicit_repository_candidate(
                    session,
                    authenticated_account_id=account_id,
                    discovery_root=body.discovery_root,
                    candidate_relative_path=body.candidate_relative_path,
                    project_id=body.project_id,
                    project_name=body.project_name,
                    project_description=body.project_description,
                )
                session.commit()
            except (
                InvalidImportTarget,
                RepositoryDiscoveryError,
                AccountProjectMismatch,
                ProjectNotFound,
                CandidateActorMismatch,
                CandidateNotFound,
                CandidateRevalidationFailed,
                RepositoryAlreadyLinked,
                RepositoryBindingAmbiguous,
                RepositoryBindingOwnedByAnotherAccount,
                ActiveBindingAlreadyExists,
                RepositoryImportError,
            ) as exc:
                session.rollback()
                raise _repository_import_error_response(exc) from None
            except Exception:
                session.rollback()
                logger.error("[projects] repository import failed")
                raise _repository_import_error_response(
                    RuntimeError("repository import failed")
                ) from None
    except HTTPException:
        raise
    except Exception:
        logger.error("[projects] repository import session failed")
        raise _repository_import_error_response(
            RuntimeError("repository import session failed")
        ) from None

    return {
        "ok": True,
        "project_id": result.project_id,
        "binding_id": result.binding_id,
        "created_project": result.created_project,
        "reused_existing": result.reused_existing,
        "source_class": result.source_class,
    }


def _repository_search_error_response(exc: Exception) -> HTTPException:
    if isinstance(exc, InvalidRepositorySearchQuery):
        return HTTPException(
            status_code=400,
            detail={
                "code": "repository_search_invalid_query",
                "message": "Repository search query is invalid.",
            },
        )
    if isinstance(exc, AccountProjectMismatch):
        return HTTPException(
            status_code=403,
            detail={
                "code": "repository_search_forbidden",
                "message": "Repository search is not authorized for this account.",
            },
        )
    if isinstance(exc, ProjectNotFound):
        return HTTPException(
            status_code=404,
            detail={
                "code": "repository_search_project_not_found",
                "message": "Project was not found.",
            },
        )
    if isinstance(
        exc,
        (
            RepositorySearchUnavailable,
            RepositorySearchEnumerationFailed,
        ),
    ):
        return HTTPException(
            status_code=409,
            detail={
                "code": "repository_search_unavailable",
                "message": "Repository search is unavailable.",
            },
        )
    if isinstance(exc, RepositorySearchError):
        return HTTPException(
            status_code=409,
            detail={
                "code": "repository_search_unavailable",
                "message": "Repository search is unavailable.",
            },
        )
    return HTTPException(
        status_code=500,
        detail={
            "code": "repository_search_internal_error",
            "message": "Repository search could not be completed.",
        },
    )


@api_router.get(
    "/{project_id}/repository/search",
    operation_id="repository.search",
)
def search_project_repository_route(
    project_id: int,
    q: str = Query(..., min_length=1, max_length=256),
    limit: int = Query(20, ge=1, le=20),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Search only the authenticated Project's resolved repository binding."""
    account_id = _request_account_id(request_user_scope)
    if chatlog_db is None or not hasattr(chatlog_db, "get_session"):
        raise _repository_search_error_response(
            RuntimeError("database unavailable")
        )

    try:
        with chatlog_db.get_session() as session:
            try:
                result = search_project_repository(
                    session,
                    authenticated_account_id=account_id,
                    project_id=project_id,
                    query=q,
                    result_limit=limit,
                )
            except (
                InvalidRepositorySearchQuery,
                AccountProjectMismatch,
                ProjectNotFound,
                RepositorySearchUnavailable,
                RepositorySearchEnumerationFailed,
                RepositorySearchError,
            ) as exc:
                raise _repository_search_error_response(exc) from None
            except Exception:
                logger.error("[projects] repository search failed")
                raise _repository_search_error_response(
                    RuntimeError("repository search failed")
                ) from None
    except HTTPException:
        raise
    except Exception:
        logger.error("[projects] repository search session failed")
        raise _repository_search_error_response(
            RuntimeError("repository search session failed")
        ) from None

    return {"ok": True, **result.to_payload()}


@router.patch("/{project_id}")
@api_router.patch("/{project_id}")
def patch_project(
    project_id: int,
    body: Dict[str, object] = Body(...),
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """Update one authorized Project from the caller's observed revision."""
    project = _require_project_account_scope(project_id, request_user_scope)
    if "expected_updated_at" not in body:
        raise HTTPException(status_code=428, detail="expected_updated_at is required")
    raw_revision = body["expected_updated_at"]
    try:
        if not isinstance(raw_revision, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
            r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])",
            raw_revision,
        ):
            raise ValueError
        expected = datetime.fromisoformat(raw_revision.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid Project revision") from None

    name = body.get("name")
    description = body.get("description")
    archived = body.get("archived")
    if (
        body.keys() - {"expected_updated_at", "name", "description", "archived"}
        or ("archived" in body and ("name" in body or "description" in body))
        or ("archived" in body and not isinstance(archived, bool))
        or (name is not None and (not isinstance(name, str) or len(name) > 255))
        or (description is not None and not isinstance(description, str))
        or classify_project_ownership({"description": description}).has_legacy_envelope
    ):
        raise HTTPException(status_code=422, detail="Invalid Project mutation")
    if (
        isinstance(name, str)
        and is_default_project_name(name)
        and not project.get("system_role")
    ):
        name = DEFAULT_PROJECT_NAME
    try:
        if archived is not None:
            require_mutable_project_container(project)
        chatlog_db.update_project(
            project_id,
            name=name,
            description=description,
            archived=archived,
            owner_id=project["user_id"],
            expected_updated_at=expected,
        )
        return {"ok": True}
    except ProjectLifecycleError as exc:
        if exc.code == "project_owner_changed":
            raise HTTPException(status_code=403, detail="Project access changed") from None
        return _project_lifecycle_error_response(exc)
    except HTTPException:
        raise
    except Exception:
        logger.warning("[projects] Unable to confirm Project update")
        return JSONResponse(
            status_code=503,
            content={
                "ok": False,
                "error": "project_update_unconfirmed",
                "message": "Unable to confirm the update. Refresh before retrying.",
            },
        )


@router.delete("/{project_id}")
@api_router.delete("/{project_id}")
def delete_project_and_eject(
    project_id: int,
    request_user_scope: RequestUserScope = Depends(get_request_user_scope),
):
    """
    Delete an archived ordinary Project and eject its threads to General.

    Args:
        project_id: Project ID to delete

    Returns:
        Success status
    """
    try:
        project = _require_project_account_scope(project_id, request_user_scope)
        require_project_deletable(project)
        deleted = chatlog_db.delete_project(project_id)
        if not deleted:
            return JSONResponse(
                status_code=404,
                content={"ok": False, "error": "Project not found"},
            )
        return {"ok": True}
    except ProjectLifecycleError as exc:
        return _project_lifecycle_error_response(exc)
    except HTTPException:
        raise
    except Exception as e:
        return JSONResponse(
            status_code=400, content={"ok": False, "error": str(e)}
        )


# Backward-compatible alias kept for older imports.
def ensure_default_project():
    return ensure_loose_threads_project()
