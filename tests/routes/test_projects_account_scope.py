from __future__ import annotations

import json
from datetime import datetime
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from guardian.core.dependencies import RequestUserScope
from guardian.core.project_ownership import PROJECT_OWNERSHIP_AUTHORITY_CONFLICT
from guardian.routes import projects as projects_routes
from tests.routes.project_observation import bind_mock_project_reader
from tests.utils import get_test_user_id


def _patch_projects_db(monkeypatch, db: MagicMock) -> None:
    bind_mock_project_reader(db)
    monkeypatch.setattr(projects_routes, "chatlog_db", db)


def _scope(account_id: str, *, multi_user: bool = True) -> RequestUserScope:
    return RequestUserScope(
        user_id=account_id,
        account_id=account_id,
        multi_user_enabled=multi_user,
    )


def _legacy_envelope(description: str, owner_user_id: str) -> str:
    return json.dumps(
        {
            "__codexify_project_owner__": True,
            "description": description,
            "owner_user_id": owner_user_id,
        },
        ensure_ascii=False,
        sort_keys=True,
    )


@pytest.fixture
def observation_client(monkeypatch):
    db = MagicMock()
    _patch_projects_db(monkeypatch, db)
    app = FastAPI()
    app.include_router(projects_routes.api_router)
    app.include_router(projects_routes.router)
    app.dependency_overrides[projects_routes.require_api_key] = lambda: "test"
    app.dependency_overrides[projects_routes.get_request_user_scope] = (
        lambda: _scope("owner-a")
    )
    with TestClient(app) as client:
        yield client, db


@pytest.mark.parametrize("path", ["/api/projects", "/projects"])
def test_observation_complete_visible_scope_and_independent_lookup(
    observation_client, path
):
    client, db = observation_client
    db.list_projects.return_value = []
    empty = client.get(path)
    assert empty.status_code == 200 and empty.json() == []
    assert client.patch(f"{path}/9", json={"name": "new"}).status_code == 404

    foreign = {"id": 7, "user_id": "owner-b", "name": "private"}
    conflict = {
        "id": 8,
        "user_id": "owner-a",
        "name": "hidden",
        "description": _legacy_envelope("hidden", "owner-b"),
    }
    db.list_projects.return_value = [foreign, conflict]
    visible = client.get(path)
    assert visible.status_code == 200 and visible.json() == []
    for key, status in ((7, 403), (8, 409)):
        denied = client.patch(f"{path}/{key}", json={"name": "new"})
        assert denied.status_code == status
        assert "owner-b" not in denied.text
    db.update_project.assert_not_called()
    own = {"id": 9, "user_id": "owner-a", "name": "visible"}
    db.list_projects.return_value = [foreign, conflict, own]
    assert client.get(path).json() == [own]


@pytest.mark.parametrize("path", ["/api/projects", "/projects"])
@pytest.mark.parametrize("fault", ["storage", "unknown", "page", "malformed"])
def test_observation_failure_cannot_establish_empty_or_missing(
    observation_client, path, fault, caplog
):
    client, db = observation_client
    if fault == "storage":
        db.list_projects.side_effect = RuntimeError("private-storage-detail")
    else:
        db.list_projects.return_value = {
            "unknown": None,
            "page": {"items": [], "has_more": True},
            "malformed": [{"id": "?", "user_id": "owner-a"}],
        }[fault]
    responses = [
        client.get(path),
        client.patch(f"{path}/9", json={"name": "new"}),
        client.delete(f"{path}/9"),
    ]
    assert [r.status_code for r in responses] == [503, 503, 503]
    assert all("private-storage-detail" not in r.text for r in responses)
    assert "private-storage-detail" not in caplog.text
    db.update_project.assert_not_called()
    db.delete_project.assert_not_called()
    db.create_project.assert_not_called()


@pytest.mark.parametrize("invalid_id", [None, 9, "9", True, 9.5])
def test_observation_incomplete_or_ambiguous_snapshot_cannot_authorize_write(
    observation_client, invalid_id
):
    client, db = observation_client
    db.list_projects.return_value = [
        {"id": 9, "name": "visible", "user_id": "owner-a"},
        {"id": invalid_id, "name": "private", "user_id": "owner-b"},
    ]
    response = client.patch("/api/projects/9", json={"name": "new"})
    assert response.status_code == 503
    assert "private" not in response.text
    db.update_project.assert_not_called()


def test_observation_projection_failure_does_not_return_partial_success(
    observation_client, monkeypatch
):
    client, db = observation_client
    db.list_projects.return_value = [
        {"id": key, "name": "visible", "user_id": "owner-a"} for key in (1, 2)
    ]
    monkeypatch.setattr(
        projects_routes,
        "project_row_for_presentation",
        MagicMock(side_effect=[{"id": 1}, ValueError("private-detail")]),
    )
    response = client.get("/api/projects")
    assert response.status_code == 503
    assert "private-detail" not in response.text


def test_single_user_create_writes_plain_description_without_envelope(
    monkeypatch,
) -> None:
    expected_user_id = get_test_user_id()
    db = MagicMock()
    db.create_project.return_value = 7
    _patch_projects_db(monkeypatch, db)

    created = projects_routes.create_project(
        projects_routes.ProjectCreate(
            name="New Project",
            description="  Human description  ",
        ),
        request_user_scope=_scope(expected_user_id, multi_user=False),
    )

    assert created == {
        "id": 7,
        "name": "New Project",
        "description": "  Human description  ",
    }
    db.create_project.assert_called_once_with("New Project", "  Human description  ")
    persisted_description = db.create_project.call_args.args[1]
    assert "__codexify_project_owner__" not in persisted_description


def test_multi_user_create_persists_authenticated_owner_and_plain_description(
    monkeypatch,
) -> None:
    db = MagicMock()
    db.create_project.return_value = 11
    _patch_projects_db(monkeypatch, db)

    result = projects_routes.create_project(
        projects_routes.ProjectCreate(
            name="Owned Project",
            description="Scoped description",
        ),
        request_user_scope=_scope("owner-a"),
    )

    assert result == {
        "id": 11,
        "name": "Owned Project",
        "description": "Scoped description",
    }
    db.create_project.assert_called_once_with(
        "Owned Project", "Scoped description", user_id="owner-a"
    )
    assert "__codexify_project_owner__" not in db.create_project.call_args.args[1]


def test_multi_user_list_uses_only_canonical_column_and_suppresses_conflicts(
    monkeypatch,
) -> None:
    db = MagicMock()
    db.list_projects.return_value = [
        {
            "id": 1,
            "user_id": "owner-a",
            "name": "Canonical",
            "description": "Canonical description",
        },
        {
            "id": 2,
            "user_id": "owner-a",
            "name": "Matching Legacy",
            "description": _legacy_envelope("  Exact legacy description  ", "owner-a"),
        },
        {
            "id": 3,
            "user_id": "owner-b",
            "name": "Envelope Cannot Grant",
            "description": _legacy_envelope("Hidden", "owner-a"),
        },
        {
            "id": 4,
            "user_id": "owner-a",
            "name": "Envelope Cannot Override",
            "description": _legacy_envelope("Suppressed", "owner-b"),
        },
        {
            "id": 5,
            "user_id": "owner-b",
            "name": "Other Canonical",
            "description": "Other",
        },
    ]
    _patch_projects_db(monkeypatch, db)

    listed = projects_routes.list_projects(request_user_scope=_scope("owner-a"))

    assert listed == [
        {
            "id": 1,
            "user_id": "owner-a",
            "name": "Canonical",
            "description": "Canonical description",
        },
        {
            "id": 2,
            "user_id": "owner-a",
            "name": "Matching Legacy",
            "description": "  Exact legacy description  ",
        },
    ]


@pytest.mark.parametrize(
    ("canonical_owner", "embedded_owner"),
    (("owner-b", "owner-a"), ("owner-a", "owner-b")),
)
def test_direct_project_operation_fails_closed_on_any_owner_conflict(
    monkeypatch,
    canonical_owner: str,
    embedded_owner: str,
) -> None:
    db = MagicMock()
    db.list_projects.return_value = [
        {
            "id": 21,
            "user_id": canonical_owner,
            "name": "Conflicted Project",
            "description": _legacy_envelope("description", embedded_owner),
        }
    ]
    _patch_projects_db(monkeypatch, db)

    with pytest.raises(HTTPException) as exc_info:
        projects_routes.patch_project(
            21,
            {"name": "Blocked"},
            request_user_scope=_scope("owner-a"),
        )

    assert exc_info.value.status_code == 409
    assert exc_info.value.detail["code"] == PROJECT_OWNERSHIP_AUTHORITY_CONFLICT
    db.update_project.assert_not_called()


def test_patch_authorization_uses_canonical_owner_and_writes_plain_text(
    monkeypatch,
) -> None:
    db = MagicMock()
    db.list_projects.return_value = [
        {
            "id": 22,
            "user_id": "owner-a",
            "name": "Owned Project",
            "description": _legacy_envelope("old description", "owner-a"),
        }
    ]
    _patch_projects_db(monkeypatch, db)

    result = projects_routes.patch_project(
        22,
        {"description": "  replacement text  ", "expected_updated_at": "2026-12-24T10:00:00Z"},
        request_user_scope=_scope("owner-a"),
    )

    assert result == {"ok": True}
    db.update_project.assert_called_once_with(
        22,
        name=None,
        description="  replacement text  ",
        owner_id="owner-a",
        expected_updated_at=datetime.fromisoformat("2026-12-24T10:00:00+00:00"),
        archived=None,
    )
    persisted = db.update_project.call_args.kwargs["description"]
    assert "__codexify_project_owner__" not in persisted


def test_patch_rejects_different_canonical_owner_even_without_envelope(
    monkeypatch,
) -> None:
    db = MagicMock()
    db.list_projects.return_value = [
        {
            "id": 23,
            "user_id": "owner-b",
            "name": "Other Project",
            "description": "ordinary",
        }
    ]
    _patch_projects_db(monkeypatch, db)

    with pytest.raises(HTTPException) as exc_info:
        projects_routes.patch_project(
            23,
            {"name": "Blocked"},
            request_user_scope=_scope("owner-a"),
        )

    assert exc_info.value.status_code == 403
    db.update_project.assert_not_called()


def test_delete_rejects_different_canonical_owner(monkeypatch) -> None:
    db = MagicMock()
    db.list_projects.return_value = [
        {
            "id": 31,
            "user_id": "owner-b",
            "name": "Other Project",
            "description": _legacy_envelope("description", "owner-b"),
        }
    ]
    _patch_projects_db(monkeypatch, db)

    with pytest.raises(HTTPException) as exc_info:
        projects_routes.delete_project_and_eject(
            31,
            request_user_scope=_scope("owner-a"),
        )

    assert exc_info.value.status_code == 403
    db.delete_project.assert_not_called()


def test_multi_user_conflicting_client_user_id_is_rejected(monkeypatch) -> None:
    db = MagicMock()
    _patch_projects_db(monkeypatch, db)

    with pytest.raises(HTTPException) as exc_info:
        projects_routes.create_project(
            projects_routes.ProjectCreate(
                name="Rejected Project",
                description="Scoped description",
                user_id="other-account",
            ),
            request_user_scope=_scope("owner-a"),
        )

    assert exc_info.value.status_code == 403
    db.create_project.assert_not_called()
