from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from guardian.core.dependencies import RequestUserScope
from guardian.core.project_memory_policy import (
    ProjectMemoryPolicy,
    ProjectMemoryPolicyError,
    read_project_memory_policy,
    write_project_memory_policy,
)
from guardian.protocol_tokens import (
    ProjectMemoryPolicyErrorCode,
    ProjectMemoryPolicyMode,
)

OWNER = "policy-owner"


def _authenticated_scope() -> RequestUserScope:
    return RequestUserScope(
        user_id=OWNER,
        subject_id="authenticated-subject",
        account_id=OWNER,
        multi_user_enabled=True,
    )


def test_uses_canonical_account_and_never_the_compatibility_user_field(monkeypatch):
    db = Mock()
    scope = RequestUserScope(
        user_id="other-user",
        subject_id="authenticated-subject",
        account_id=OWNER,
        multi_user_enabled=True,
    )
    assert (
        read_project_memory_policy(db, scope, project_id=7)
        is db.read_project_memory_policy.return_value
    )
    db.read_project_memory_policy.assert_called_once_with(OWNER, 7)

    monkeypatch.setattr("guardian.core.dependencies.get_single_user_id", lambda: OWNER)
    write_project_memory_policy(
        db,
        RequestUserScope(user_id=OWNER),
        project_id=7,
        mode="project_only",
        version=1,
        expected_revision=1,
    )
    db.compare_and_set_project_memory_policy.assert_called_once_with(
        OWNER,
        7,
        mode=ProjectMemoryPolicyMode.PROJECT_ONLY,
        version=1,
        expected_revision=1,
    )


@pytest.mark.parametrize(
    "scope",
    [
        "operator-key",
        RequestUserScope(),
        RequestUserScope(user_id="debug-header"),
        RequestUserScope(user_id=OWNER, account_id=OWNER),
        RequestUserScope(account_id=OWNER, multi_user_enabled=True),
        RequestUserScope(subject_id=OWNER, multi_user_enabled=True),
    ],
)
def test_unresolved_account_cannot_reach_repository(monkeypatch, scope):
    monkeypatch.setattr("guardian.core.dependencies.get_single_user_id", lambda: OWNER)
    db = Mock()
    with pytest.raises(ProjectMemoryPolicyError) as denial:
        read_project_memory_policy(db, scope, project_id=7)
    assert denial.value.code is ProjectMemoryPolicyErrorCode.UNAVAILABLE
    assert db.mock_calls == []


@pytest.mark.parametrize(
    "mode,version,revision",
    [
        (None, 1, 1),
        ("project", 1, 1),
        ("Project-only", 1, 1),
        ("project_only", 2, 1),
        ("project_only", True, 1),
        ("project_only", 1, None),
        ("project_only", 1, True),
        ("project_only", 1, 0),
    ],
)
def test_invalid_write_does_not_reach_repository(mode, version, revision):
    db = Mock()
    with pytest.raises(ProjectMemoryPolicyError) as denial:
        write_project_memory_policy(
            db,
            _authenticated_scope(),
            project_id=7,
            mode=mode,
            version=version,
            expected_revision=revision,
        )
    assert denial.value.code is ProjectMemoryPolicyErrorCode.INVALID
    assert db.mock_calls == []


@pytest.mark.parametrize(
    "mode,version,revision,last_strict_revision",
    [
        (None, None, None, None),
        ("project", 1, 1, None),
        ("global", 2, 1, None),
        ("global", 1, None, None),
        ("global", 1, 3, None),
        ("global", 1, 3, 3),
        ("project_only", 1, 1, None),
        ("project_only", 1, 3, 2),
    ],
)
def test_unproven_persisted_state_cannot_default_to_global(
    mode, version, revision, last_strict_revision
):
    with pytest.raises(ProjectMemoryPolicyError) as denial:
        ProjectMemoryPolicy.from_project(
            SimpleNamespace(
                id=7,
                memory_policy_mode=mode,
                memory_policy_version=version,
                memory_policy_revision=revision,
                memory_policy_last_strict_revision=last_strict_revision,
            )
        )
    assert denial.value.code is ProjectMemoryPolicyErrorCode.UNAVAILABLE
