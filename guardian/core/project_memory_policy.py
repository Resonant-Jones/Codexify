"""Internal owner-scoped Project policy. No request or chat surface mounts it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from guardian.protocol_tokens import (
    PROJECT_MEMORY_POLICY_VERSION,
    ProjectMemoryPolicyErrorCode,
    ProjectMemoryPolicyMode,
)

if TYPE_CHECKING:
    from guardian.core.dependencies import RequestUserScope
    from guardian.core.pgdb import PgDB
    from guardian.db.models import Project


class ProjectMemoryPolicyError(RuntimeError):
    def __init__(self, code: ProjectMemoryPolicyErrorCode):
        self.code = code
        super().__init__(code.value)


@dataclass(frozen=True)
class ProjectMemoryPolicy:
    project_id: int
    mode: ProjectMemoryPolicyMode
    version: int
    revision: int
    last_strict_revision: int | None

    @classmethod
    def from_project(cls, project: Project) -> ProjectMemoryPolicy:
        try:
            mode = ProjectMemoryPolicyMode(project.memory_policy_mode)
        except ValueError:
            raise ProjectMemoryPolicyError(
                ProjectMemoryPolicyErrorCode.UNAVAILABLE
            ) from None

        version = project.memory_policy_version
        revision = project.memory_policy_revision
        strict_revision = project.memory_policy_last_strict_revision
        if (
            version is None
            or version != PROJECT_MEMORY_POLICY_VERSION
            or revision is None
        ):
            raise ProjectMemoryPolicyError(ProjectMemoryPolicyErrorCode.UNAVAILABLE)

        if strict_revision is None:
            has_valid_history = mode is ProjectMemoryPolicyMode.GLOBAL and revision == 1
        elif mode is ProjectMemoryPolicyMode.PROJECT_ONLY:
            has_valid_history = 2 <= strict_revision == revision
        else:
            has_valid_history = 2 <= strict_revision < revision
        if not has_valid_history:
            raise ProjectMemoryPolicyError(ProjectMemoryPolicyErrorCode.UNAVAILABLE)

        return cls(project.id, mode, version, revision, strict_revision)


def _account_id(scope: RequestUserScope) -> str:
    # This service consumes Guardian-resolved scope only, never request fields.
    # Import locally because dependencies initializes the PostgreSQL repository.
    from guardian.core.dependencies import RequestUserScope, get_single_user_id

    if not isinstance(scope, RequestUserScope):
        raise ProjectMemoryPolicyError(ProjectMemoryPolicyErrorCode.UNAVAILABLE)
    if scope.multi_user_enabled:
        if (
            scope.subject_id
            and scope.account_id
            and scope.account_id.strip() == scope.account_id
        ):
            return scope.account_id
    elif scope.account_id is None and scope.subject_id is None:
        account_id = get_single_user_id()
        # Single-user compatibility scope can reflect a debug header. Reject
        # that override and use only the configured canonical principal.
        if account_id and scope.user_id == account_id:
            return account_id
    raise ProjectMemoryPolicyError(ProjectMemoryPolicyErrorCode.UNAVAILABLE)


def read_project_memory_policy(
    db: PgDB, scope: RequestUserScope, *, project_id: int
) -> ProjectMemoryPolicy:
    """Read a canonical Project policy using a trusted Guardian account scope."""
    return db.read_project_memory_policy(_account_id(scope), project_id)


def write_project_memory_policy(
    db: PgDB,
    scope: RequestUserScope,
    *,
    project_id: int,
    mode: ProjectMemoryPolicyMode | str,
    version: int,
    expected_revision: int,
) -> ProjectMemoryPolicy:
    """Compare and set an active Project policy through the owning account."""
    account_id = _account_id(scope)
    try:
        requested_mode = ProjectMemoryPolicyMode(mode)
    except ValueError:
        raise ProjectMemoryPolicyError(ProjectMemoryPolicyErrorCode.INVALID) from None
    if (
        type(version) is not int
        or version != PROJECT_MEMORY_POLICY_VERSION
        or type(expected_revision) is not int
        or expected_revision < 1
    ):
        raise ProjectMemoryPolicyError(ProjectMemoryPolicyErrorCode.INVALID)

    return db.compare_and_set_project_memory_policy(
        account_id,
        project_id,
        mode=requested_mode,
        version=version,
        expected_revision=expected_revision,
    )
