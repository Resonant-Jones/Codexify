"""Hermetic intent resolver semantics. PostgreSQL custody and locking have a separate proof."""

from copy import copy
from datetime import datetime, timedelta, timezone
from hmac import compare_digest

import pytest

from guardian.core import chat_account_custody as custody
from guardian.core.db import NATIVE_USER_ORIGIN_CUSTODY
from guardian.db.models import ChatCompletionAttempt, ChatMessage, ChatThread, Project
from guardian.tasks.chat_deadline import build_accepted_chat_task_deadline
from tests.core.test_chat_account_custody import (  # noqa: F401
    accepted_source_work,
    store,
)

TEXT = "  ReCaLL Café\r\n> quoted words\n"


@pytest.fixture
def bound(store):
    """Seed an already-accepted row in the portable schema for resolver tests only."""
    task = accepted_source_work(store)
    with store._sa_session() as session:
        session.add(Project(id=9, user_id=task.user_id, name="Test"))
        thread = session.get(ChatThread, task.thread_id)
        thread.project_id = 9
        thread.origin_system = "codexify"
        message = session.get(ChatMessage, task.latest_turn_message_id)
        message.content = TEXT
        message.native_origin_custody = NATIVE_USER_ORIGIN_CUSTODY
        session.get(ChatCompletionAttempt, task.request_id).accepted_intent_revision = (
            custody.fingerprint_accepted_chat_intent(task.request_id, TEXT)
        )
    return store, task


def refuse(db, task):
    with pytest.raises(
        custody.ChatAccountCustodyUnavailable,
        match="^accepted_chat_account_unavailable$",
    ):
        custody.resolve_accepted_chat_intent(db, task)


def test_only_exact_text_resolves_and_the_queue_is_not_an_input(bound):
    db, task = bound
    task.latest_turn_messages = [{"role": "user", "content": "different queue text"}]
    assert custody.resolve_accepted_chat_intent(db, task) == TEXT
    assert not compare_digest(
        custody.fingerprint_accepted_chat_intent("a", TEXT),
        custody.fingerprint_accepted_chat_intent("b", TEXT),
    )
    with db._sa_session() as sess:
        msg = sess.get(ChatMessage, task.latest_turn_message_id)
        msg.extra_meta = {
            **msg.extra_meta,
            "embedding_status": "ready",
            "original_content": [{"text": "different structured payload"}],
        }
    assert custody.resolve_accepted_chat_intent(db, task) == TEXT


@pytest.mark.parametrize(
    "value",
    [
        TEXT.strip(),
        TEXT.lower(),
        TEXT.replace("\r\n", "\n"),
        TEXT.replace("é", "e\u0301"),
        TEXT.replace("> ", ""),
    ],
)
def test_every_byte_of_intent_text_is_significant(bound, value):
    db, task = bound
    with db._sa_session() as sess:
        sess.get(ChatMessage, 11).content = value
    assert (
        custody.resolve_accepted_chat_work_identity(db, task).accepted_user_message_id
        == 11
    )
    refuse(db, task)


@pytest.mark.parametrize(
    "revision",
    [None, b"", b"\x02" + bytes(32), b"\x01" + bytes(31), b"\x01" + bytes(32)],
)
def test_missing_unknown_malformed_or_wrong_revision(bound, revision):
    db, task = bound
    with db._sa_session() as sess:
        sess.get(ChatCompletionAttempt, task.request_id).accepted_intent_revision = (
            revision
        )
    refuse(db, task)


@pytest.mark.parametrize(
    "field,value",
    [
        ("user_id", "b@example.com"),
        ("latest_turn_message_id", 12),
        ("latest_turn_message_id", True),
        ("thread_id", 2),
        ("turn_id", "other"),
        ("task_id", "other"),
        ("request_id", "other"),
        ("origin", "api:voice"),
        ("hosted_room_invocation", {"room_id": "other"}),
    ],
)
def test_queue_substitutions_and_ineligible_producers(bound, field, value):
    db, task = bound
    substitute = copy(task)
    setattr(substitute, field, value)
    refuse(db, substitute)


@pytest.mark.parametrize(
    "change",
    [
        "account",
        "source",
        "native",
        "imported_source",
        "imported_thread",
        "project",
        "conflict",
        "unowned_thread",
        "pending",
        "terminal",
        "complete",
        "deleted",
    ],
)
def test_rechecks_live_eligibility(bound, change):
    db, task = bound
    with db._sa_session() as sess:
        attempt = sess.get(ChatCompletionAttempt, task.request_id)
        msg = sess.get(ChatMessage, 11)
        thread = sess.get(ChatThread, task.thread_id)
        project = sess.get(Project, 9)
        if change == "account":
            attempt.accepted_account_id = None
        elif change == "source":
            attempt.accepted_user_message_id = None
        elif change == "native":
            msg.native_origin_custody = None
        elif change == "imported_source":
            msg.extra_meta = {**msg.extra_meta, "origin": "chatgpt_import"}
        elif change == "imported_thread":
            thread.origin_system = "openai"
        elif change == "project":
            project.user_id = "b@example.com"
        elif change == "conflict":
            project.description = (
                '{"__codexify_project_owner__":true,"owner_user_id":"b@example.com"}'
            )
        elif change == "unowned_thread":
            thread.user_id = "b@example.com"
        elif change == "pending":
            attempt.accepted_at = None
        elif change == "terminal":
            attempt.terminal_event_type = "task.failed"
        elif change == "complete":
            attempt.completed_message_id = 11
        else:
            sess.delete(msg)
    if change == "pending":
        with pytest.raises(custody.ChatAccountAcceptancePending):
            custody.resolve_accepted_chat_intent(db, task)
    else:
        refuse(db, task)


def test_retry_observes_live_cancel_eligibility_and_original_deadline(
    bound, monkeypatch
):
    db, task = bound
    assert custody.resolve_accepted_chat_intent(db, task) == TEXT
    with monkeypatch.context() as m:
        m.setattr("guardian.queue.redis_queue.is_cancelled", lambda _: True)
        # A transport wakeup cannot establish canonical cancellation.
        assert custody.resolve_accepted_chat_intent(db, task) == TEXT
    with monkeypatch.context() as m:
        m.setenv("GUARDIAN_EXPOSURE_MODE", "private_preview")
        m.setenv("CODEXIFY_PREVIEW_APPROVED_EMAILS", task.user_id)
        assert custody.resolve_accepted_chat_intent(db, task) == TEXT
        m.setenv("CODEXIFY_PREVIEW_APPROVED_EMAILS", "b@example.com")
        refuse(db, task)
    deadline = build_accepted_chat_task_deadline(
        datetime.now(timezone.utc) - timedelta(hours=1)
    )
    with db._sa_session() as sess:
        sess.get(ChatCompletionAttempt, task.request_id).deadline_snapshot = (
            deadline.to_dict()
        )
    refuse(db, task)
    for k, v in deadline.to_dict().items():
        setattr(task, k, v)
    refuse(db, task)


def test_database_failure_has_only_a_bounded_refusal(bound, monkeypatch):
    db, task = bound

    def failed():
        raise RuntimeError("internal fixture detail")

    monkeypatch.setattr(db, "_sa_session", failed)
    refuse(db, task)

def test_retry_denied_by_canonical_cancellation_even_when_notification_lost(bound):
    db, task = bound
    with db._sa_session() as session:
        session.get(ChatCompletionAttempt, task.request_id).cancel_requested_at = datetime.now(timezone.utc)
    refuse(db, task)
