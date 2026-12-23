from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from guardian.core import task_event_access
from guardian.core.dependencies import RequestUserScope


def _principal(account_id: str) -> RequestUserScope:
    return RequestUserScope(
        user_id=account_id,
        subject_id=account_id,
        account_id=account_id,
        multi_user_enabled=True,
    )


@pytest.mark.parametrize(
    ("task_id", "account_id", "expected_status"),
    [
        ("task-a", "account-a", None),
        ("task-b", "account-a", 403),
        ("missing-task", "account-a", 404),
    ],
    ids=["owner-can-cancel", "foreign-task-denied", "unknown-task-denied"],
)
def test_cancellation_callback_runs_only_after_durable_owner_check(
    monkeypatch, task_id, account_id, expected_status
):
    db = Mock()
    db.get_chat_thread.side_effect = lambda thread_id: {
        "id": thread_id,
        "user_id": "account-a" if thread_id == 1 else "account-b",
    }
    attempts = {
        "task-a": {"backend_task_id": "task-a", "thread_id": 1},
        "task-b": {"backend_task_id": "task-b", "thread_id": 2},
    }
    lookup = Mock(side_effect=lambda _db, requested_id: attempts.get(requested_id))
    monkeypatch.setattr(
        task_event_access, "get_chat_completion_attempt_by_task_id", lookup
    )
    request = Mock(return_value=True)
    monkeypatch.setattr(
        task_event_access, "request_chat_completion_cancellation", request
    )
    cancel = Mock()

    if expected_status is None:
        task_event_access.cancel_account_task(
            task_id, _principal(account_id), chatlog_db=db, cancel_task=cancel
        )
        request.assert_called_once_with(
            db, backend_task_id=task_id, account_id=account_id, thread_id=1
        )
        cancel.assert_called_once_with(task_id)
    else:
        with pytest.raises(HTTPException) as raised:
            task_event_access.cancel_account_task(
                task_id, _principal(account_id), chatlog_db=db, cancel_task=cancel
            )
        assert raised.value.status_code == expected_status
        request.assert_not_called()
        cancel.assert_not_called()

    lookup.assert_called_once_with(db, task_id)


def test_cancel_route_retains_account_auth_and_uses_owned_task_mutator():
    source = Path("guardian/guardian_api.py").read_text()
    module = ast.parse(source)
    route = next(
        node
        for node in module.body
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "request_task_cancel"
    )
    route_source = ast.unparse(route)

    assert "Depends(require_account_session)" in route_source
    assert "Depends(get_account_user_scope)" in route_source
    assert "cancel_account_task(" in route_source
    assert "cancel_task(task_id)" not in route_source


@pytest.mark.parametrize("terminal", [False, True])
def test_no_wakeup_or_success_on_unconfirmed_intent(monkeypatch, terminal):
    monkeypatch.setattr(
        task_event_access,
        "authorize_task_event_read",
        lambda *_a, **_k: Mock(thread_id=1),
    )
    writer = Mock(
        return_value=False,
        side_effect=None if terminal else RuntimeError("synthetic-private"),
    )
    monkeypatch.setattr(
        task_event_access, "request_chat_completion_cancellation", writer
    )
    notify = Mock()
    with pytest.raises(HTTPException) as info:
        task_event_access.cancel_account_task(
            "task", _principal("owner"), chatlog_db=Mock(), cancel_task=notify
        )
    assert info.value.status_code == (409 if terminal else 503)
    assert "synthetic-private" not in info.value.detail
    notify.assert_not_called()


def test_lost_notification_cannot_disclose_or_reverse_committed_intent(monkeypatch):
    monkeypatch.setattr(
        task_event_access,
        "authorize_task_event_read",
        lambda *_a, **_k: Mock(thread_id=1),
    )
    writer = Mock(return_value=True)
    monkeypatch.setattr(
        task_event_access, "request_chat_completion_cancellation", writer
    )
    warning = Mock()
    monkeypatch.setattr(task_event_access.logger, "warning", warning)
    notify = Mock(side_effect=RuntimeError("synthetic-private"))
    task_event_access.cancel_account_task(
        "synthetic-task",
        _principal("synthetic-owner"),
        chatlog_db=Mock(),
        cancel_task=notify,
    )
    writer.assert_called_once()
    notify.assert_called_once_with("synthetic-task")
    warning.assert_called_once_with(
        "Committed task cancellation notification unavailable"
    )
