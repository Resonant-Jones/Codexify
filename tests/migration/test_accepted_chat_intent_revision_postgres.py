"""Accepted intent custody on the actual PostgreSQL migration ancestry."""

import hashlib
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from hmac import compare_digest
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from guardian.core.chat_account_custody import (
    ChatAccountCustodyUnavailable,
    resolve_accepted_chat_intent,
    resolve_accepted_chat_work_identity,
)
from guardian.core.db import (
    NATIVE_USER_ORIGIN_CUSTODY,
    AuthoredChatTurn,
    build_native_origin_assertion,
    create_chat_completion_attempt,
    freeze_chat_tool_decision,
    mark_chat_completion_attempt_accepted,
)
from guardian.db.models import (
    ChatCompletionAttempt,
    ChatMessage,
    ChatThread,
    Project,
    User,
)
from guardian.tasks.chat_deadline import build_accepted_chat_task_deadline
from tests.migration.test_accepted_chat_source_custody_postgres import (  # noqa: F401
    _assert_write_refused,
    disposable_database,
)

PARENT = "c4e9b1a7d263"
REVISION = "a9d7c2e4b601"
ACCOUNT = "revision-proof@example.invalid"
ORIGINAL = "  Recall “café”?\r\n> a quoted request\n"
EDIT = ORIGINAL.replace("é", "e\u0301")


def source(engine, *, native=True):
    with sessionmaker(engine).begin() as session:
        if session.get(User, ACCOUNT) is None:
            session.add(User(id=ACCOUNT, username=ACCOUNT, password_hash="inert"))
            session.flush()
        project = Project(user_id=ACCOUNT, name=f"Synthetic {uuid4().hex}")
        session.add(project)
        session.flush()
        thread = ChatThread(
            user_id=ACCOUNT,
            title="Synthetic thread",
            project_id=project.id,
            origin_system="codexify",
        )
        session.add(thread)
        session.flush()
        msg = ChatMessage(
            thread_id=thread.id,
            user_id=ACCOUNT,
            role="user",
            kind="chat",
            content=ORIGINAL,
            extra_meta=build_native_origin_assertion().as_metadata(),
            native_origin_custody=NATIVE_USER_ORIGIN_CUSTODY if native else None,
        )
        session.add(msg)
        session.flush()
        return thread.id, msg.id


def accept(engine, ids, request, *, authored=True, acknowledge=True):
    tid, mid = ids
    deadline = build_accepted_chat_task_deadline(datetime.now(timezone.utc))
    db = SimpleNamespace(_sa_session=sessionmaker(engine).begin)
    task = SimpleNamespace(
        request_id=request,
        task_id="task-" + request,
        thread_id=tid,
        turn_id="turn-" + request,
        latest_turn_message_id=mid,
        user_id=ACCOUNT,
        origin="api:chat.complete",
        **deadline.to_dict(),
    )
    create_chat_completion_attempt(
        db,
        request_id=request,
        backend_task_id=task.task_id,
        thread_id=tid,
        turn_id=task.turn_id,
        accepted_account_id=ACCOUNT,
        accepted_user_message_id=mid,
        turn_lock_token="fixture-lock",
        deadline_snapshot=deadline,
        authored_turn=AuthoredChatTurn(ACCOUNT, mid, True) if authored else None,
    )
    if acknowledge:
        mark_chat_completion_attempt_accepted(db, backend_task_id=task.task_id)
    return db, task


def scalar(engine, statement, **values):
    with engine.connect() as conn:
        return conn.execute(text(statement), values).scalar_one()


def revision(engine, request):
    return scalar(
        engine,
        "SELECT accepted_intent_revision FROM chat_completion_attempts WHERE request_id=:r",
        r=request,
    )


def matches(engine, request, content):
    # Independent wire representation; do not print private verifier values.
    req = request.encode("utf-8")
    body = (
        b"codexify/accepted-chat-intent/v1\x00"
        + len(req).to_bytes(4, "big")
        + req
        + content.encode("utf-8")
    )
    return compare_digest(
        revision(engine, request), bytes([1]) + hashlib.sha256(body).digest()
    )


def update_content(conn, mid, content):
    conn.execute(
        text("UPDATE chat_messages SET content=:content WHERE id=:mid"),
        {"mid": mid, "content": content},
    )


@pytest.fixture
def pg(disposable_database):
    config, engine = disposable_database
    command.upgrade(config, PARENT)
    return config, engine


def test_legacy_custody_constraints_erasure_and_guarded_downgrade(pg):
    config, engine = pg
    tid, mid = source(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO chat_completion_attempts "
                "(request_id, backend_task_id, thread_id, turn_id, accepted_account_id, accepted_user_message_id) "
                "VALUES ('legacy','task-legacy',:tid,'turn-legacy',:owner,:mid)"
            ),
            {"owner": ACCOUNT, "tid": tid, "mid": mid},
        )
    command.upgrade(config, REVISION)
    assert revision(engine, "legacy") is None
    db, task = accept(engine, (tid, mid), "authenticated")
    assert matches(engine, task.request_id, ORIGINAL)
    _, another_attempt = accept(engine, (tid, mid), "same-source")
    with sessionmaker(engine).begin() as session:
        session.get(
            ChatCompletionAttempt, another_attempt.request_id
        ).terminal_event_type = "task.cancelled"
    assert matches(engine, another_attempt.request_id, ORIGINAL)
    separate_ids = source(engine)
    _, separate = accept(engine, separate_ids, "same-text-other-row")

    direct_cases = []
    for name, ids, authored in [
        ("direct", (tid, mid), False),
        ("legacy-origin", source(engine, native=False), True),
    ]:
        direct_db, direct = accept(engine, ids, name, authored=authored)
        assert revision(engine, name) is None
        direct_cases.append((direct_db, direct, ids[1]))

    valid_shape = bytes([1]) + bytes(32)
    insert = (
        "INSERT INTO chat_completion_attempts "
        "(request_id, backend_task_id, thread_id, turn_id, accepted_account_id, accepted_user_message_id, accepted_intent_revision) "
        "VALUES ('bad','bad',:tid,'bad',:owner,:mid,:value)"
    )
    for owner, selected, value in [
        (None, mid, valid_shape),
        (" ", mid, valid_shape),
        (ACCOUNT, None, valid_shape),
        (ACCOUNT, 0, valid_shape),
        (ACCOUNT, mid, bytes(32)),
        (ACCOUNT, mid, bytes(34)),
        (ACCOUNT, mid, bytes([2]) + bytes(32)),
    ]:
        _assert_write_refused(
            engine, insert, tid=tid, owner=owner, mid=selected, value=value
        )
    for req, value in [
        ("legacy", valid_shape),
        ("direct", valid_shape),
        (task.request_id, valid_shape),
        (task.request_id, None),
    ]:
        _assert_write_refused(
            engine,
            "UPDATE chat_completion_attempts SET accepted_intent_revision=:value WHERE request_id=:r",
            r=req,
            value=value,
        )
    for column, different in [
        ("request_id", "new"),
        ("backend_task_id", "new"),
        ("turn_id", "new"),
        ("accepted_user_message_id", mid + 1),
        ("accepted_account_id", "other"),
        ("thread_id", tid + 1),
    ]:
        _assert_write_refused(
            engine,
            f"UPDATE chat_completion_attempts SET {column}=:value WHERE request_id=:r",
            value=different,
            r=task.request_id,
        )
    with pytest.raises(IntegrityError) as failure:
        command.downgrade(config, PARENT)
    assert failure.value.orig.sqlstate == "23514"
    assert scalar(engine, "SELECT version_num FROM alembic_version") == REVISION
    assert matches(engine, task.request_id, ORIGINAL)

    # Keep the original guarded downgrade on its exact historical revision.
    # Current resolvers must check cancellation on the fully migrated rows.
    command.upgrade(config, "head")
    assert resolve_accepted_chat_intent(db, task) == ORIGINAL
    with pytest.raises(ChatAccountCustodyUnavailable):
        resolve_accepted_chat_intent(db, another_attempt)
    for direct_db, direct, source_id in direct_cases:
        assert (
            resolve_accepted_chat_work_identity(
                direct_db, direct
            ).accepted_user_message_id
            == source_id
        )
        with pytest.raises(ChatAccountCustodyUnavailable):
            resolve_accepted_chat_intent(direct_db, direct)

    with engine.begin() as conn:
        conn.execute(
            text(
                """UPDATE chat_messages SET extra_meta=extra_meta || '{"embedding_status":"ready"}'::jsonb WHERE id=:mid"""
            ),
            {"mid": mid},
        )
    assert resolve_accepted_chat_intent(db, task) == ORIGINAL
    with engine.begin() as conn:
        update_content(conn, mid, EDIT)
    with pytest.raises(ChatAccountCustodyUnavailable):
        resolve_accepted_chat_intent(db, task)
    with engine.begin() as conn:
        update_content(conn, mid, ORIGINAL)
    assert resolve_accepted_chat_intent(db, task) == ORIGINAL

    # A rolled-back erasure cannot strand a live source without its custody.
    with engine.connect() as conn:
        conn.execute(text("DELETE FROM chat_messages WHERE id=:mid"), {"mid": mid})
        assert conn.scalar(
            text(
                "SELECT accepted_intent_revision IS NULL FROM chat_completion_attempts WHERE request_id=:r"
            ),
            {"r": task.request_id},
        )
        conn.rollback()
    assert matches(engine, task.request_id, ORIGINAL)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM chat_messages WHERE id=:mid"), {"mid": mid})
    assert revision(engine, task.request_id) is None
    assert revision(engine, another_attempt.request_id) is None
    assert matches(engine, separate.request_id, ORIGINAL)
    assert (
        scalar(
            engine,
            "SELECT accepted_user_message_id FROM chat_completion_attempts WHERE request_id=:r",
            r=task.request_id,
        )
        == mid
    )
    with pytest.raises(ChatAccountCustodyUnavailable):
        resolve_accepted_chat_intent(db, task)
    with sessionmaker(engine).begin() as session:
        session.add(
            ChatMessage(
                id=mid,
                thread_id=tid,
                user_id=ACCOUNT,
                role="user",
                kind="chat",
                content=ORIGINAL,
                extra_meta=build_native_origin_assertion().as_metadata(),
                native_origin_custody=NATIVE_USER_ORIGIN_CUSTODY,
            )
        )
    mark_chat_completion_attempt_accepted(db, backend_task_id=task.task_id)
    with pytest.raises(ChatAccountCustodyUnavailable):
        resolve_accepted_chat_intent(db, task)
    _assert_write_refused(
        engine,
        "UPDATE chat_completion_attempts SET accepted_intent_revision=:value WHERE request_id=:r",
        value=valid_shape,
        r=task.request_id,
    )
    freeze_chat_tool_decision(
        db,
        request_id=task.request_id,
        backend_task_id=task.task_id,
        thread_id=tid,
        turn_id=task.turn_id,
        account_id=ACCOUNT,
        command_id="op::notion_content_search",
        args_hash="a" * 64,
    )
    with sessionmaker(engine).begin() as session:
        session.get(ChatCompletionAttempt, task.request_id).terminal_event_type = (
            "task.failed"
        )
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM chat_messages WHERE id=:mid"), {"mid": separate_ids[1]}
        )
    command.downgrade(config, REVISION)
    command.downgrade(config, PARENT)
    assert "accepted_intent_revision" not in {
        col["name"] for col in inspect(engine).get_columns("chat_completion_attempts")
    }
    command.upgrade(config, REVISION)
    assert revision(engine, task.request_id) is None
    assert (
        scalar(
            engine,
            "SELECT terminal_event_type FROM chat_completion_attempts WHERE request_id=:r",
            r=task.request_id,
        )
        == "task.failed"
    )


def test_thread_and_account_erasure_including_metadata_created_schema(pg):
    config, engine = pg
    command.upgrade(config, REVISION)
    for name, owner_delete in [("migrated", False), ("metadata", True)]:
        if owner_delete:
            # Exercise the supported metadata initializer on this empty attempt table.
            ChatCompletionAttempt.__table__.drop(engine)
            ChatCompletionAttempt.__table__.create(engine)
        ids = source(engine)
        _, task = accept(engine, ids, name)
        assert matches(engine, name, ORIGINAL)
        _assert_write_refused(
            engine,
            "INSERT INTO chat_completion_attempts "
            "(request_id, backend_task_id, thread_id, turn_id, accepted_account_id, "
            "accepted_user_message_id, accepted_intent_revision) "
            "VALUES ('bad-shape', 'bad-task', :tid, 'bad-turn', :owner, :mid, :bad)",
            tid=ids[0],
            owner=ACCOUNT,
            mid=ids[1],
            bad=bytes(32),
        )
        _assert_write_refused(
            engine,
            "UPDATE chat_completion_attempts SET accepted_intent_revision=NULL WHERE request_id=:r",
            r=name,
        )
        with engine.begin() as conn:
            if owner_delete:
                conn.execute(text("DELETE FROM users WHERE id=:id"), {"id": ACCOUNT})
            else:
                conn.execute(
                    text("DELETE FROM chat_threads WHERE id=:id"), {"id": ids[0]}
                )
        assert (
            scalar(
                engine,
                "SELECT count(*) FROM chat_completion_attempts WHERE request_id=:r",
                r=task.request_id,
            )
            == 0
        )
        assert (
            scalar(
                engine, "SELECT count(*) FROM chat_messages WHERE id=:mid", mid=ids[1]
            )
            == 0
        )


def wait_for_blocker(engine, pid):
    with engine.connect() as monitor:
        until = monotonic() + 10
        while monotonic() < until:
            if monitor.scalar(
                text("SELECT cardinality(pg_blocking_pids(:pid))"), {"pid": pid}
            ):
                return
            sleep(0.02)
    pytest.fail("PostgreSQL did not report the expected row-lock wait")


def test_selection_waits_for_inflight_acceptance_marker(pg, monkeypatch):
    from guardian.core import chat_completion_service as completion

    config, engine = pg
    command.upgrade(config, "head")
    db, task = accept(engine, source(engine), "queue-race", acknowledge=False)
    task.structured_document = SimpleNamespace(
        request_id=task.request_id, message_id=task.latest_turn_message_id
    )
    monkeypatch.setattr(completion.dependencies, "chatlog_db", db)
    marked, release = Event(), Event()
    pid = Future()

    def hold_marker(conn, cursor, statement, parameters, context, many):
        if statement.startswith("UPDATE chat_completion_attempts SET accepted_at"):
            marked.set()
            assert release.wait(15)

    def observe(conn, cursor, statement, parameters, context, many):
        if (
            "FOR UPDATE" in statement
            and "chat_completion_attempts" in statement
            and not pid.done()
        ):
            pid.set_result(conn.connection.driver_connection.info.backend_pid)

    event.listen(engine, "after_cursor_execute", hold_marker)
    event.listen(engine, "before_cursor_execute", observe)
    try:
        with ThreadPoolExecutor(2) as pool:
            marker = pool.submit(
                mark_chat_completion_attempt_accepted, db, backend_task_id=task.task_id
            )
            try:
                assert marked.wait(10)
                read = pool.submit(completion._accepted_selection_turn, task)
                wait_for_blocker(engine, pid.result(5))
            finally:
                release.set()
            marker.result(5)
            assert read.result(5) == ORIGINAL
    finally:
        event.remove(engine, "before_cursor_execute", observe)
        event.remove(engine, "after_cursor_execute", hold_marker)


@pytest.mark.parametrize("first", ["acceptance", "edit"])
def test_acceptance_and_source_mutation_serialize(pg, first):
    config, engine = pg
    command.upgrade(config, "head")
    ids = source(engine)
    locked, release = Event(), Event()
    pid = Future()

    def observe(conn, cursor, statement, parameters, context, many):
        if "FOR SHARE" in statement and "chat_messages" in statement and not pid.done():
            pid.set_result(conn.connection.driver_connection.info.backend_pid)
            if first == "acceptance":
                locked.set()
                assert release.wait(15)

    event_name = (
        "after_cursor_execute" if first == "acceptance" else "before_cursor_execute"
    )
    event.listen(engine, event_name, observe)
    try:
        with ThreadPoolExecutor(2) as pool:
            if first == "acceptance":
                accepted = pool.submit(accept, engine, ids, first)
                writer_pid = Future()

                def edit():
                    with engine.begin() as writer:
                        writer_pid.set_result(
                            writer.connection.driver_connection.info.backend_pid
                        )
                        update_content(writer, ids[1], EDIT)

                try:
                    assert locked.wait(10)
                    edited = pool.submit(edit)
                    wait_for_blocker(engine, writer_pid.result(10))
                finally:
                    release.set()
                edited.result(10)
            else:
                with engine.begin() as writer:
                    update_content(writer, ids[1], EDIT)
                    accepted = pool.submit(accept, engine, ids, first)
                    wait_for_blocker(engine, pid.result(10))
            db, task = accepted.result(10)
    finally:
        event.remove(engine, event_name, observe)
    if first == "acceptance":
        assert matches(engine, first, ORIGINAL)
        with pytest.raises(ChatAccountCustodyUnavailable):
            resolve_accepted_chat_intent(db, task)
    else:
        assert matches(engine, first, EDIT)
        assert resolve_accepted_chat_intent(db, task) == EDIT


def test_returned_input_is_from_the_verified_statement(pg):
    config, engine = pg
    command.upgrade(config, "head")
    ids = source(engine)
    db, task = accept(engine, ids, "read-race")
    selected, release = Event(), Event()

    def after_read(conn, cursor, statement, parameters, context, many):
        if (
            statement.startswith("SELECT")
            and "chat_messages.content" in statement
            and not selected.is_set()
        ):
            selected.set()
            assert release.wait(15)

    event.listen(engine, "after_cursor_execute", after_read)
    try:
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(resolve_accepted_chat_intent, db, task)
            try:
                assert selected.wait(10)
                with engine.begin() as writer:
                    writer.execute(text("SET LOCAL lock_timeout='5s'"))
                    update_content(writer, ids[1], EDIT)
            finally:
                release.set()
            assert result.result(10) == ORIGINAL
    finally:
        event.remove(engine, "after_cursor_execute", after_read)
    with pytest.raises(ChatAccountCustodyUnavailable):
        resolve_accepted_chat_intent(db, task)


def test_intent_resolution_yields_to_thread_erasure(pg):
    config, engine = pg
    command.upgrade(config, "head")
    ids = source(engine)
    db, task = accept(engine, ids, "erasable")
    with ThreadPoolExecutor(1) as pool, engine.begin() as erasure:
        erasure.execute(
            text("SELECT id FROM chat_threads WHERE id=:tid FOR UPDATE"),
            {"tid": ids[0]},
        )
        pending = pool.submit(resolve_accepted_chat_intent, db, task)
        with pytest.raises(ChatAccountCustodyUnavailable):
            pending.result(5)
        erasure.execute(text("DELETE FROM chat_threads WHERE id=:tid"), {"tid": ids[0]})
    assert (
        scalar(
            engine,
            "SELECT count(*) FROM chat_completion_attempts WHERE request_id=:r",
            r=task.request_id,
        )
        == 0
    )
