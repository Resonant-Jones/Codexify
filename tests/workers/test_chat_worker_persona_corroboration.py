"""Admission, actual prompt selection and refusal at the worker dispatch boundary."""

# Imported pytest fixtures are injected by parameter name.
# ruff: noqa: F811

from dataclasses import asdict

import pytest

from guardian.core.chat_persona_attribution import (
    corroborate_queue_selection,
    execution_observation,
)
from guardian.tasks.types import ChatCompletionTask, PersonaSelectionSnapshot
from guardian.tests.workers.test_chat_worker_provider_resolution import accepted_runtime  # noqa: F401
from guardian.workers import chat_worker as worker
from tests.workers.test_chat_worker_streaming_chunks import (
    _build_task,
    _prepare_worker_harness,
)


def custody(selection, *, account="account-a"):
    bound = account is not None and selection.profile_revision is not None
    return {
        "accepted_account_id": account,
        "accepted_persona_attribution": {
            **asdict(selection),
            "version": 1,
            "persona_subject_id": "subject" if bound else None,
            "binding_id": "binding" if bound else None,
        },
    }


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "mismatch",
        "bad_record",
        "version",
        "missing_column",
        "foreign_account",
        "foreign_owner",
    ],
)
def test_worker_refuses_before_completion_dispatch(monkeypatch, case):
    events = _prepare_worker_harness(monkeypatch, provider="local", model="test")
    task = _build_task(task_id="persona-refusal")
    selection = PersonaSelectionSnapshot("axis", 1)
    base = worker._read_attempt_for_worker(task)
    attempt = {**base, **custody(selection)}
    task.persona_selection_snapshot = selection
    task.user_id = attempt["thread_owner_id"] = "account-a"
    if case == "foreign_account":
        task.user_id = "other"
    if case == "foreign_owner":
        attempt["thread_owner_id"] = "other"
    if case == "missing":
        task.persona_selection_snapshot = None
    if case == "mismatch":
        task.persona_selection_snapshot = PersonaSelectionSnapshot("axis", 2)
    if case == "bad_record":
        attempt["accepted_persona_attribution"]["profile_revision"] = True
    if case == "version":
        attempt["accepted_persona_attribution"]["version"] = 2
    if case == "missing_column":
        del attempt["accepted_persona_attribution"]
    monkeypatch.setattr(worker, "_read_attempt_for_worker", lambda _: attempt)
    calls = []
    monkeypatch.setattr(
        worker, "run_chat_completion_task", lambda *a, **kw: calls.append(a)
    )
    worker._run_chat_task(task)
    assert not calls
    assert any(event == "task.failed" for event, _ in events)


@pytest.mark.parametrize(
    "profile_id,revision", [("axis", 1), ("local_mode", None), (None, None)]
)
def test_resolved_prompt_and_projection_precede_send(
    accepted_runtime, profile_id, revision
):
    db, store, resolver, calls = accepted_runtime
    selection = PersonaSelectionSnapshot(profile_id, revision)
    observation = corroborate_queue_selection(custody(selection), selection)
    store.update_persona_profile(
        "axis", account_id="account-a", system_prompt="Later marker."
    )
    resolver.switch_thread_profile(1, "axis", chatlog_db=db)
    task = ChatCompletionTask(
        user_id="account-a",
        thread_id=1,
        persona_selection_snapshot=selection,
        provider="openai" if revision is None else None,
        model="explicit-model" if revision is None else None,
    )
    token = execution_observation.set(observation)
    try:
        worker.run_chat_completion_task(task, persist_assistant_message=False)
    finally:
        execution_observation.reset(token)
    assert observation.projected and observation.assembled
    assert len(calls) == 1
    assert "Later marker." not in calls[0][0]
    if revision:
        assert calls == [
            ("Historical instructions.", "openai", "historical-model", 0.2)
        ]
    else:
        assert calls[0][1:3] == ("openai", "explicit-model")


@pytest.mark.parametrize("queued", [None, PersonaSelectionSnapshot("axis", 1)])
def test_historical_null_has_no_worker_witness(queued):
    assert (
        corroborate_queue_selection({"accepted_persona_attribution": None}, queued)
        is None
    )


@pytest.mark.parametrize("owner,revision", [("account-b", 1), ("account-a", 99)])
def test_foreign_or_missing_owned_revision_prevents_send(
    accepted_runtime, owner, revision
):
    db, _, resolver, calls = accepted_runtime
    db._thread["user_id"] = owner
    selection = PersonaSelectionSnapshot("axis", revision)
    task = ChatCompletionTask(
        user_id="account-a", thread_id=1, persona_selection_snapshot=selection
    )
    observation = corroborate_queue_selection(custody(selection), selection)
    token = execution_observation.set(observation)
    try:
        with pytest.raises(resolver.ProfileResolutionError):
            worker.run_chat_completion_task(task, persist_assistant_message=False)
    finally:
        execution_observation.reset(token)
    assert calls == []


def test_altered_prompt_resolver_cannot_dispatch(accepted_runtime, monkeypatch):
    db, _, resolver, calls = accepted_runtime
    selection = PersonaSelectionSnapshot("axis", 1)
    observation = corroborate_queue_selection(custody(selection), selection)
    monkeypatch.setattr(
        worker._chat_completion_service,
        "resolve_thread_system_profile",
        lambda *args, **kwargs: resolver.resolve_thread_system_profile(
            1, chatlog_db=db, accepted_selection=PersonaSelectionSnapshot(None, None)
        ),
    )
    token = execution_observation.set(observation)
    try:
        with pytest.raises(ValueError, match="Unexpected Persona"):
            worker.run_chat_completion_task(
                ChatCompletionTask(
                    thread_id=1,
                    user_id="account-a",
                    persona_selection_snapshot=selection,
                ),
                persist_assistant_message=False,
            )
    finally:
        execution_observation.reset(token)
    assert calls == []


def test_inherited_revision_preserves_independent_provider_model_and_temperature(
    accepted_runtime,
):
    db, store, resolver, calls = accepted_runtime
    current = store.get_persona_profile_by_id("axis", account_id="account-a")
    manifest = store.authored_manifest_dict(current.manifest)
    manifest.update(apiVersion="codexify.persona/v2", model={"intent": "INHERIT"})
    store.update_persona_profile(
        "axis", account_id="account-a", manifest=manifest, expected_revision=1
    )
    resolver.switch_thread_profile(1, "axis", chatlog_db=db)
    selection = PersonaSelectionSnapshot("axis", 2)
    observation = corroborate_queue_selection(custody(selection), selection)
    task = ChatCompletionTask(
        user_id="account-a",
        thread_id=1,
        persona_selection_snapshot=selection,
        provider="openai",
        model="independent-model",
        temperature=0.7,
    )
    token = execution_observation.set(observation)
    try:
        worker.run_chat_completion_task(task, persist_assistant_message=False)
    finally:
        execution_observation.reset(token)
    assert calls == [("Historical instructions.", "openai", "independent-model", 0.7)]
    assert observation.dispatched_attempt_id == task.attempt_id


def test_dispatch_rejects_replaced_system_message(accepted_runtime, monkeypatch):
    _, _, _, calls = accepted_runtime
    selection = PersonaSelectionSnapshot("axis", 1)
    observation = corroborate_queue_selection(custody(selection), selection)
    monkeypatch.setattr(
        worker._chat_completion_service,
        "_apply_image_attachment_routing",
        lambda *a, **kw: ([{"role": "system", "content": "Replacement."}], {}),
    )
    token = execution_observation.set(observation)
    try:
        with pytest.raises(ValueError, match="lost the assembled"):
            worker.run_chat_completion_task(
                ChatCompletionTask(
                    user_id="account-a",
                    thread_id=1,
                    persona_selection_snapshot=selection,
                ),
                persist_assistant_message=False,
            )
    finally:
        execution_observation.reset(token)
    assert calls == []
