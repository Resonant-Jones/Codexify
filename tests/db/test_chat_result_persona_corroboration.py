"""Creation-bound Persona execution proof using a newly migrated database."""

# ruff: noqa: F811
import pytest
import sqlalchemy as sa
from alembic import command

from guardian.core.db import (
    mark_chat_completion_attempt_accepted,
    read_completed_persona_attribution,
)
from guardian.core.pgdb import PgDB
from guardian.tests.workers.test_chat_worker_provider_resolution import accepted_runtime  # noqa: F401
from tests.db.test_chat_completion_attempt_migration import disposable_database  # noqa: F401
from tests.db.test_chat_persona_attribution_migration import (
    SELECTED,
    admit,
    migrated,  # noqa: F401
    sql,
)

pytestmark = pytest.mark.integration


def write(repo, thread, name, **kwargs):
    return repo.create_assistant_message_for_completion_attempt(
        thread_id=thread,
        user_id="private-owner",
        content="Synthetic result",
        request_id=name,
        backend_task_id=name,
        turn_id=name,
        **kwargs,
    )


def read(repo, thread, name, owner="private-owner"):
    return read_completed_persona_attribution(
        repo, account_id=owner, thread_id=thread, request_id=name
    )


def test_witness_is_immutable_scoped_and_reused(migrated):
    config, repo, (thread, other) = migrated
    admit(repo, thread, "observed")
    mark_chat_completion_attempt_accepted(repo, backend_task_id="observed")
    message, linked = write(repo, thread, "observed", observed_persona=SELECTED)
    assert linked
    fresh = PgDB(repo._sa_engine.url.render_as_string(hide_password=False))
    try:
        result = read(fresh, thread, "observed")
        assert (
            result["message_id"],
            result["profile_id"],
            result["profile_revision"],
        ) == (message, SELECTED.profile_id, SELECTED.profile_revision)
        assert result["binding_id"] and result["persona_subject_id"]
        assert read(fresh, other, "observed") is None
        assert read(fresh, thread, "observed", owner="other") is None
        assert write(fresh, thread, "observed") == (message, True)
        with pytest.raises(sa.exc.DBAPIError), fresh._sa_engine.begin() as conn:
            sql(
                conn,
                "UPDATE chat_messages SET persona_execution_witness=NULL WHERE id=:id",
                id=message,
            )
        with pytest.raises(sa.exc.DBAPIError):
            command.downgrade(config, "f2a6b1c9d704")
        assert read(fresh, thread, "observed") == result
        with fresh._sa_engine.begin() as conn:
            sql(conn, "DELETE FROM chat_messages WHERE id=:id", id=message)
        assert read(fresh, thread, "observed") is None
    finally:
        fresh._sa_engine.dispose()


@pytest.mark.parametrize("selection", [None, SELECTED])
def test_old_writer_and_generic_metadata_cannot_establish_execution(
    migrated, selection
):
    _, repo, (thread, _) = migrated
    admit(repo, thread, "old", selection)
    mark_chat_completion_attempt_accepted(repo, backend_task_id="old")
    message, linked = write(
        repo, thread, "old", extra_meta={"persona_execution_witness": "v1:old"}
    )
    assert linked and message
    assert read(repo, thread, "old") is None


def test_failed_link_rolls_back_assistant_and_witness(migrated):
    _, repo, (thread, _) = migrated
    admit(repo, thread, "rollback")
    mark_chat_completion_attempt_accepted(repo, backend_task_id="rollback")
    with repo._sa_engine.begin() as conn:
        sql(
            conn,
            """CREATE FUNCTION refuse_test_link() RETURNS trigger LANGUAGE plpgsql AS
                    $$ BEGIN RAISE EXCEPTION 'fixture link failure'; END $$""",
        )
        sql(
            conn,
            """CREATE TRIGGER refuse_test_link BEFORE UPDATE OF completed_message_id
                    ON chat_completion_attempts FOR EACH ROW EXECUTE FUNCTION refuse_test_link()""",
        )
    with pytest.raises(Exception, match="fixture link failure"):
        write(repo, thread, "rollback", observed_persona=SELECTED)
    with repo._sa_engine.connect() as conn:
        assert (
            sql(
                conn, "SELECT count(*) FROM chat_messages WHERE role='assistant'"
            ).scalar_one()
            == 0
        )
    assert read(repo, thread, "rollback") is None


def test_distinct_attempt_link_cannot_borrow_witness(migrated):
    _, repo, (thread, _) = migrated
    for name in ("original", "other-attempt"):
        admit(repo, thread, name)
        mark_chat_completion_attempt_accepted(repo, backend_task_id=name)
    message, linked = write(repo, thread, "original", observed_persona=SELECTED)
    assert linked
    with repo._sa_engine.begin() as conn:
        sql(
            conn,
            """UPDATE chat_completion_attempts SET completed_message_id=:message
                     WHERE request_id='other-attempt'""",
            message=message,
        )
    assert read(repo, thread, "other-attempt") is None
    assert read(repo, thread, "original") is None


def test_worker_dispatch_commit_replay_and_mismatch(
    migrated, accepted_runtime, monkeypatch
):
    """Run both deliveries through the worker, using a deterministic inference port."""
    from uuid import uuid4

    from guardian.core.db import (
        get_chat_completion_attempt_by_task_id,
        get_chat_tool_checkpoint,
    )
    from guardian.tasks.types import ChatCompletionTask, PersonaSelectionSnapshot
    from guardian.workers import chat_worker as worker

    _, repo, (thread, _) = migrated
    _, store, resolver, calls = accepted_runtime
    monkeypatch.setattr(store, "_SessionFactory", repo._SessionLocal)
    monkeypatch.setattr(worker.dependencies, "chatlog_db", repo)
    monkeypatch.setattr(
        worker._chat_completion_service,
        "get_chat_tool_checkpoint",
        get_chat_tool_checkpoint,
    )
    monkeypatch.setattr(worker, "_safe_publish", lambda *args, **kwargs: {"ok": True})
    monkeypatch.setattr(worker, "_safe_emit_live_event", lambda *args, **kwargs: None)
    monkeypatch.setattr(worker, "is_cancelled", lambda *_: False)
    monkeypatch.setattr(worker, "_embed_message", lambda *a, **kw: None)
    store.create_persona_profile(
        account_id="private-owner",
        profile_id="proof",
        name="Synthetic",
        system_prompt="First marker.",
        model_provider="openai",
        model_id="first-model",
        temperature=0.2,
    )
    resolver.switch_thread_profile(thread, "proof", chatlog_db=repo)
    msg = repo.create_message(thread, "user", "Hello", user_id="private-owner")
    first = PersonaSelectionSnapshot("proof", 1)

    def admitted(selection):
        name = str(uuid4())
        admit(repo, thread, name, selection)
        mark_chat_completion_attempt_accepted(repo, backend_task_id=name)
        return ChatCompletionTask(
            user_id="private-owner",
            thread_id=thread,
            request_id=name,
            task_id=name,
            turn_id=name,
            latest_turn_message_id=msg,
            persona_selection_snapshot=selection,
        )

    task = admitted(first)
    store.update_persona_profile(
        "proof", account_id="private-owner", system_prompt="Second marker."
    )
    resolver.switch_thread_profile(thread, "proof", chatlog_db=repo)
    worker._run_chat_task(task)
    assert calls == [("First marker.", "openai", "first-model", 0.2)]
    fresh = PgDB(repo._sa_engine.url.render_as_string(hide_password=False))
    try:
        result = read(fresh, thread, task.request_id)
        assert result and result["profile_revision"] == 1
        worker._run_chat_task(task)
        assert len(calls) == 1 and read(fresh, thread, task.request_id) == result
        wrong = admitted(PersonaSelectionSnapshot("proof", 2))
        wrong.persona_selection_snapshot = first
        worker._run_chat_task(wrong)
        assert len(calls) == 1 and read(fresh, thread, wrong.request_id) is None
        outcome = get_chat_completion_attempt_by_task_id(fresh, wrong.task_id)
        assert (
            outcome["terminal_event_type"] == "task.failed"
            and outcome["completed_message_id"] is None
        )
    finally:
        fresh._sa_engine.dispose()
