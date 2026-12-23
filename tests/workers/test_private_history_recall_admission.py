"""RES-45A-E. Order the same committed read against independent PostgreSQL writers.

Only the model boundary is synthetic. The barriers surround the actual admission
and SQL, without substituting any permission, grant, source, clock or result.
The crash cut terminates a disposable worker child, never the pytest process.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from contextlib import nullcontext
from contextvars import ContextVar
from datetime import datetime, timedelta
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from tests.workers import test_private_history_recall_worker as fixture
from tests.workers.test_chat_worker_account_isolation import eventually, process

# Only the collecting process uses pytest. Importing it in a child selects
# the test Redis client instead of the accepted-work connection policy.
if "pytest" in sys.modules:
    import pytest

    pytestmark = pytest.mark.integration


def test_synchronized_private_recall_admission():
    assert os.environ.get("RES45A_DISPOSABLE") == "1"
    with tempfile.TemporaryDirectory(prefix="res45ae-") as directory:
        env = os.environ.copy()
        env.pop("PYTEST_CURRENT_TEST", None)
        subprocess.run(
            [sys.executable, __file__, "scenario", directory],
            cwd=fixture.ROOT,
            env=env,
            check=True,
            timeout=300,
        )


def observe_admission(base, current, record):
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    from guardian.native_tools.handlers import history_recall as handler
    from guardian.native_tools.handlers.history_recall import PrivateHistoryRead

    original = PrivateHistoryRead._admit
    execute = PrivateHistoryRead.execute
    verify = handler.resolve_accepted_chat_intent
    executing = ContextVar("inside_actual_search_command", default=False)
    slots = Counter()
    mutex = threading.Lock()

    def cut():
        return json.loads((base / "plan.json").read_text())[current.get()]["cut"]

    def pause(label):
        with mutex:
            slots[current.get(), label] += 1
            ordinal = slots[current.get(), label]
        record(label, ordinal=ordinal, at=time.monotonic_ns())
        eventually(
            lambda: (base / f"{current.get()}.{label}.{ordinal}").exists(),
            "writer observation and release",
            timeout=40,
        )

    def observe_execution(self, arguments):
        if cut() == "before_intent":
            pause("before_intent")
        token = executing.set(True)
        try:
            return execute(self, arguments)
        finally:
            executing.reset(token)

    def observe_intent(*args, **kwargs):
        verified = verify(*args, **kwargs)
        if executing.get() and cut() == "intent" and not slots[current.get(), "intent"]:
            # Immediately after the actual fingerprint check preceding search.
            pause("intent")
        return verified

    PrivateHistoryRead.execute = observe_execution
    handler.resolve_accepted_chat_intent = observe_intent

    def observed(self, identity, binding, arguments, run, sources):
        assert current.get() == identity.request_id
        assert run["result_json"]["source_versions"] == sources
        if cut() in ("before", "overlap"):
            # The original C race. The read-only revalidation session is closed.
            pause("before")
        start = time.monotonic_ns()
        try:
            claimed = original(self, identity, binding, arguments, run, sources)
        finally:
            record(
                "admission_elapsed", ms=round((time.monotonic_ns() - start) / 1e6, 3)
            )
        if claimed:
            record("committed_claim")
            if cut() == "after":
                pause("after")
            if cut() == "crash":
                os._exit(86)
        return claimed

    PrivateHistoryRead._admit = observed

    @event.listens_for(Engine, "after_cursor_execute")
    def inside_transaction(conn, cursor, statement, parameters, context, executemany):
        if "SET recall_admitted_at = decision.at" in statement:
            assert cursor.rowcount == 1
            record("conditional_update")
            if cut() in ("locked", "overlap"):
                pause("locked")
            if cut() == "rollback":
                record("forced_rollback")
                raise RuntimeError("synthetic admission rollback")


def scenario(base):
    fixture.block_egress()
    checks = TestCase()
    import psycopg
    from fastapi import FastAPI, HTTPException
    from fastapi.testclient import TestClient
    from psycopg.rows import dict_row

    from guardian.core import chat_completion_service, dependencies
    from guardian.core.dependencies import RequestUserScope
    from guardian.core.task_event_access import cancel_account_task
    from guardian.queue import redis_queue
    from guardian.tasks.chat_deadline import ACCEPTED_CHAT_TASK_WORK_BUDGET_SECONDS

    db = dependencies.init_database()
    from guardian.routes import auth, chat

    app = FastAPI()
    app.include_router(auth.api_router)
    app.include_router(chat.api_chat_router)
    redis = redis_queue.get_redis_client()
    assert redis.llen(fixture.QUEUE) == 0
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg:", "postgresql:")
    with (
        psycopg.connect(url, autocommit=True, row_factory=dict_row) as pg,
        psycopg.connect(url, autocommit=True, row_factory=dict_row) as writer,
        TestClient(app) as client,
    ):
        writer.execute("SET lock_timeout='1500ms'")
        writer.execute("SET statement_timeout='3s'")

        def post(path, body, headers=None):
            response = client.post(path, json=body, headers=headers or {})
            assert response.is_success, response.status_code
            return response.json()

        def register():
            account = f"res45ae-{uuid4().hex}@example.invalid"
            login = {"username": account, "password": "isolated-synthetic-passphrase"}
            post("/api/auth/register", login)
            return account, {
                "Authorization": "Bearer " + post("/api/auth/login", login)["token"]
            }

        foreign, foreign_headers = register()
        account, headers = register()
        principal = RequestUserScope(
            user_id=account, account_id=account, multi_user_enabled=True
        )

        def thread(project, owner=account):
            return int(
                db.create_chat_thread(owner, "Synthetic thread", project_id=project)[
                    "id"
                ]
            )

        def message(tid, body, auth_headers=headers):
            return int(
                post(
                    f"/api/chat/{tid}/messages",
                    {"role": "user", "content": body},
                    auth_headers,
                )["message"]["id"]
            )

        other = db.create_project("Separate Project", user_id=account)
        other_thread = thread(other)

        def state(item):
            return pg.execute(
                "SELECT * FROM chat_completion_attempts WHERE request_id=%s",
                (item["rid"],),
            ).fetchone()

        def witness(mid, thread_id):
            return (
                "INSERT INTO chat_completion_attempts(request_id,backend_task_id,thread_id,turn_id,completed_message_id,accepted_at) VALUES (%s,%s,%s,%s,%s,now())",
                (str(uuid4()), str(uuid4()), thread_id, str(uuid4()), mid),
            )

        class EarlierAdmission(datetime):
            @classmethod
            def now(cls, tz=None):
                # Only the accepted-at clock is shifted. Persist the actual
                # envelope, then let real wall time expire before the claim.
                return datetime.now(tz) - timedelta(
                    seconds=ACCEPTED_CHAT_TASK_WORK_BUDGET_SECONDS - 18
                )

        plans = {}

        def cell(
            case,
            cut="before",
            *,
            refuse=True,
            stale=False,
            empty=False,
            assistant=False,
            owner=account,
            auth_headers=headers,
        ):
            project = db.create_project("Admission " + case, user_id=owner)
            history, active, unrelated = (thread(project, owner) for _ in range(3))
            body = (
                "ordinary unmatched note"
                if empty
                else "zephyr budget permitted-synthetic-evidence " + case
            )
            if assistant:
                target = pg.execute(
                    "INSERT INTO chat_messages(thread_id,user_id,role,kind,content) VALUES (%s,%s,'assistant','chat',%s) RETURNING id",
                    (history, owner, body),
                ).fetchone()["id"]
                pg.execute(*witness(target, history))
            else:
                target = message(history, body, auth_headers)
            relative = case in ("relative", "intent_lock", "edited_window")
            if relative:
                excluded = message(history, "zephyr budget older note", auth_headers)
                pg.execute(
                    "UPDATE chat_messages SET event_at=now()-interval '9 days', created_at=now()-interval '9 days' WHERE id=%s",
                    (excluded,),
                )
            phrase = (
                "Please recall our previous conversations about zephyr and its budget"
            )
            source = message(
                active, phrase + (" last week." if relative else "."), auth_headers
            )
            rid = str(uuid4())
            with (
                patch.object(chat_completion_service, "datetime", EarlierAdmission)
                if case == "deadline"
                else nullcontext()
            ):
                receipt = post(
                    f"/api/chat/{active}/complete",
                    {
                        "expected_message_id": source,
                        "turn_id": str(uuid4()),
                        "depth_mode": "shallow",
                        "provider": "deepseek",
                        "model": "deepseek-v4-flash",
                    },
                    {**auth_headers, "X-Request-ID": rid},
                )
            assert receipt["acceptance_status"] == "accepted"
            envelope = redis_queue.dequeue(fixture.QUEUE, block=False)
            assert envelope["request_id"] == rid
            item = {
                "case": case,
                "rid": rid,
                "envelope": envelope,
                "source": source,
                "target": target,
                "history": history,
                "active": active,
                "unrelated": unrelated,
                "project": project,
            }
            row = state(item)
            assert (
                row["accepted_at"]
                and row["accepted_account_id"] == owner
                and row["accepted_user_message_id"] == source
            )
            item["attempt"] = row
            plans[rid] = {
                "target": target,
                "targets": [] if empty else [target],
                "distractors": [],
                "deliver": True,
                "cut": cut,
                "stale": stale,
                "expect_delivery_refusal": refuse,
                "interrupt_callback": case == "callback_interrupted",
            }
            if relative:
                end = datetime.fromisoformat(row["deadline_snapshot"]["accepted_at"])
                plans[rid]["window"] = {
                    "start": (end - timedelta(days=7)).isoformat(),
                    "end": end.isoformat(),
                }
                plans[rid]["distractors"] = ["older note"]
            return item

        def save():
            temporary = base / "plan.tmp"
            temporary.write_text(json.dumps(plans))
            temporary.replace(base / "plan.json")

        def events(item):
            path = base / "observations.jsonl"
            if not path.exists():
                return []
            lines = path.read_text().splitlines(keepends=True)
            return [
                e
                for e in (json.loads(l) for l in lines if l.endswith("\n"))
                if e["request"] == item["rid"]
            ]

        def wait(item, kind, n=1, timeout=40):
            def arrived():
                observed = Counter(e["event"] for e in events(item))
                if observed[kind] >= n:
                    return True
                assert observed["exit"] < n, (item["case"], kind, observed)

            eventually(arrived, item["case"] + " " + kind, timeout=timeout)

        def release(item, label="before", n=1):
            (base / f"{item['rid']}.{label}.{n}").touch()

        def send(item):
            redis_queue.enqueue(item["envelope"], fixture.QUEUE)

        def notify_after_commit(item, *, contended=False):
            task_id = item["attempt"]["backend_task_id"]
            observed = []

            def lost_notification(task):
                observed.append(
                    (task == task_id, state(item)["cancel_requested_at"] is not None)
                )
                raise ConnectionError("synthetic notification unavailable")

            def request():
                cancel_account_task(
                    task_id, principal, chatlog_db=db, cancel_task=lost_notification
                )

            start = time.monotonic()
            if contended:
                with checks.assertRaises(HTTPException) as error:
                    request()
                assert error.exception.status_code == 503 and not observed
                assert state(item)["cancel_requested_at"] is None
            else:
                request()
                first = state(item)
                assert (
                    first["cancel_requested_at"]
                    and first["terminal_event_type"] is None
                )
                request()
                assert (
                    state(item)["cancel_requested_at"] == first["cancel_requested_at"]
                )
                assert observed == [(True, True), (True, True)]
            assert not redis_queue.is_cancelled(task_id)
            return round((time.monotonic() - start) * 1000, 3)

        receipt = []

        def check(
            item,
            *,
            claims=0,
            callbacks=0,
            submits=0,
            searches=1,
            entries=1,
            refusals=1,
            duplicates=0,
            refused_before_search=False,
            **extra,
        ):
            after = state(item)
            assert after["completed_message_id"] is None
            assert after["deadline_snapshot"] == item["attempt"]["deadline_snapshot"]
            records = events(item)
            counts = Counter(e["event"] for e in records)
            assert bool(after["recall_admitted_at"]) == bool(claims)
            assert counts["enter"] == entries
            assert counts["committed_claim"] == claims
            assert counts["retrieval_invocation"] == searches
            assert counts["retrieval_sql"] == searches * (
                2 if plans[item["rid"]]["targets"] else 1
            )
            assert counts["delivery_refused"] == refusals
            assert counts["refused_before_search"] == int(refused_before_search)
            assert counts["callback"] == callbacks
            assert (
                counts["provider_fixture"]
                == counts["continuation_fixture"]
                == counts["delivery"]
                == submits
            )
            assert counts["already_admitted"] == duplicates
            assert counts["admitted"] == submits
            assert (
                len({e["run_id"] for e in records if e["event"] == "committed"})
                == searches
            )
            assert pg.execute(
                "SELECT count(*) AS n FROM command_runs WHERE auth_subject=%s",
                (item["rid"],),
            ).fetchone()["n"] == searches + int(refused_before_search)
            if after["recall_admitted_at"]:
                assert after["recall_admitted_at"] < datetime.fromisoformat(
                    after["deadline_snapshot"]["work_deadline_at"]
                )
            receipt.append(
                dict(
                    case=item["case"],
                    worker_entries=entries,
                    searches=searches,
                    retrieval_sql=counts["retrieval_sql"],
                    claims=claims,
                    callbacks=callbacks,
                    fake_submissions=submits,
                    continuations=counts["continuation_fixture"],
                    rejected=refusals,
                    already_admitted=duplicates,
                    canonical_cancel=after["cancel_requested_at"] is not None,
                    admission_ms=[
                        e["ms"] for e in records if e["event"] == "admission_elapsed"
                    ],
                    **extra,
                )
            )

        def writes(item):
            target, history = item["target"], item["history"]
            return {
                "edit": (
                    "UPDATE chat_messages SET content='updated note' WHERE id=%s",
                    (target,),
                ),
                "delete": ("DELETE FROM chat_messages WHERE id=%s", (target,)),
                "move": (
                    "UPDATE chat_threads SET project_id=%s WHERE id=%s",
                    (other, history),
                ),
                "provenance": (
                    "UPDATE chat_threads SET origin_system='openai' WHERE id=%s",
                    (history,),
                ),
                "grant": (
                    "UPDATE chat_threads SET origin_system='openai' WHERE id=%s",
                    (item["active"],),
                ),
                "accepted_intent": (
                    "UPDATE chat_messages SET content='a different request' WHERE id=%s",
                    (item["source"],),
                ),
                "owner": (
                    "UPDATE projects SET user_id=%s WHERE id=%s",
                    (foreign, item["project"]),
                ),
                "witness": (
                    "DELETE FROM chat_completion_attempts WHERE completed_message_id=%s",
                    (target,),
                ),
                "duplicate": witness(target, history),
                "cross_thread": witness(target, other_thread),
                "command": (
                    "UPDATE command_runs SET result_json=NULL WHERE auth_subject=%s",
                    (item["rid"],),
                ),
                "terminal": (
                    "UPDATE chat_completion_attempts SET terminal_event_type='task.failed' WHERE request_id=%s",
                    (item["rid"],),
                ),
                "account": (
                    "UPDATE users SET username=username WHERE id=%s",
                    (account,),
                ),
            }

        def launch(log):
            return process(
                [sys.executable, __file__, "worker", str(base)],
                {**os.environ, "CHAT_WORKER_CONCURRENCY": "2"},
                base / log,
            )

        invalid = [
            cell(name, assistant=name in ("witness", "duplicate", "cross_thread"))
            for name in (
                "edit",
                "delete",
                "move",
                "provenance",
                "witness",
                "duplicate",
                "cross_thread",
                "grant",
                "accepted_intent",
                "owner",
                "terminal",
                "command",
            )
        ]
        stable = [
            cell(name, refuse=False, stale=name != "other", empty=name == "stale_empty")
            for name in ("same", "stale_empty", "other")
        ]
        cancel = cell("cancel")
        lost = cell("lost_notification", "none", refuse=False)
        locked = cell("locked", "locked", refuse=False, stale=True, assistant=True)
        contention = cell("contention")
        post_cancel = cell("after_cancel", "after")
        post_edit = cell("after_edit", "after")
        post_grant = cell("after_grant", "after")
        parallel = cell("parallel", refuse=False)
        rollback = cell("rollback", "rollback")
        interrupted = cell("callback_interrupted", "none", refuse=False)
        crash = cell("crash", "crash", refuse=False)
        overlap = cell("overlap", "overlap", refuse=False)
        pair = [
            cell("overlapping_owner_A", refuse=False),
            cell(
                "overlapping_owner_B",
                refuse=False,
                owner=foreign,
                auth_headers=foreign_headers,
            ),
        ]
        for current, forbidden in (pair, pair[::-1]):
            plans[current["rid"]]["distractors"] = [forbidden["case"]]
        pending = cell("pending_cross_thread", assistant=True)
        cancel_failure = cell("cancel_rollback", refuse=False)
        sink = cell("submitted", "sink", refuse=False)
        relative = cell("relative", "none", refuse=False)
        plans[relative["rid"]]["deliver"] = False
        intent_lock = cell("intent_lock", "intent", refuse=False)
        edited_window = cell("edited_window", "before_intent")
        plans[edited_window["rid"]]["expect_presearch_refusal"] = True
        deadline = cell("deadline")
        save()

        try:
            with launch("worker.log") as worker:
                send(deadline)
                wait(deadline, "before")
                until = deadline["attempt"]["deadline_snapshot"]["work_deadline_at"]

                def expired():
                    return pg.execute(
                        "SELECT clock_timestamp()>=%s::timestamptz AS expired", (until,)
                    ).fetchone()["expired"]

                assert not expired()
                eventually(expired, "original physical work deadline")
                release(deadline)
                wait(deadline, "exit")
                check(deadline)

                # A cached relative request retains the original seven days.
                send(relative)
                wait(relative, "exit")
                assert not state(relative)["recall_admitted_at"]
                plans[relative["rid"]]["deliver"] = True
                save()
                send(relative)
                wait(relative, "exit", 2)
                check(relative, entries=2, claims=1, callbacks=1, submits=1, refusals=0)

                broaden = (
                    "UPDATE chat_messages SET content='Please recall our previous conversations "
                    "about zephyr and its budget.' WHERE id=%s"
                )
                send(edited_window)
                wait(edited_window, "before_intent")
                assert writer.execute(broaden, (edited_window["source"],)).rowcount == 1
                release(edited_window, "before_intent")
                wait(edited_window, "exit")
                check(edited_window, searches=0, refusals=0, refused_before_search=True)

                send(intent_lock)
                wait(intent_lock, "intent")
                with (
                    checks.assertRaises(psycopg.errors.LockNotAvailable),
                    writer.transaction(),
                ):
                    writer.execute("SET LOCAL lock_timeout='120ms'")
                    writer.execute(broaden, (intent_lock["source"],))
                release(intent_lock, "intent")
                wait(intent_lock, "exit")
                check(intent_lock, claims=1, callbacks=1, submits=1, refusals=0)

                for item in invalid:
                    send(item)
                    wait(item, "before")
                    assert state(item)["recall_admitted_at"] is None
                    with writer.transaction():
                        assert writer.execute(*writes(item)[item["case"]]).rowcount == 1
                    release(item)
                    wait(item, "exit")
                    check(item)
                    if item["case"] == "terminal":
                        notifications = []
                        with checks.assertRaises(HTTPException) as terminal:
                            cancel_account_task(
                                item["attempt"]["backend_task_id"],
                                principal,
                                chatlog_db=db,
                                cancel_task=notifications.append,
                            )
                        assert (
                            terminal.exception.status_code == 409 and not notifications
                        )
                        assert state(item)["cancel_requested_at"] is None

                for item in stable:
                    send(item)
                    wait(item, "before")
                    message(
                        other_thread if item["case"] == "other" else item["unrelated"],
                        "ordinary unrelated note",
                    )
                    release(item)
                    wait(item, "exit")
                    check(item, claims=1, callbacks=1, submits=1, refusals=0)

                send(cancel)
                wait(cancel, "before")
                ms = notify_after_commit(cancel)
                release(cancel)
                wait(cancel, "exit")
                check(cancel, ack_ms=ms)
                # A missed notification cannot grant queued work. Only the
                # real worker converts the canonical request to a terminal.
                notify_after_commit(lost)
                send(lost)
                wait(lost, "exit")
                assert state(lost)["terminal_event_type"] == "task.cancelled"
                assert [e["inline"] for e in events(lost) if e["event"] == "enter"] == [
                    True
                ]
                check(lost, searches=0, refusals=0)

                # A database commit failure is not an acknowledged cancellation.
                # The hook fires after the real intent update, before DBAPI COMMIT.
                from sqlalchemy import event

                from guardian.db.models import ChatCompletionAttempt

                updated = []
                wakeups = []

                def observe_update(mapper, connection, target):
                    if (
                        target.request_id == cancel_failure["rid"]
                        and target.cancel_requested_at
                    ):
                        updated.append(True)

                def abort_commit(conn):
                    if updated:
                        raise RuntimeError("synthetic commit failure")

                send(cancel_failure)
                wait(cancel_failure, "before")
                event.listen(ChatCompletionAttempt, "after_update", observe_update)
                event.listen(db._sa_engine, "commit", abort_commit)
                try:
                    with checks.assertRaises(HTTPException) as failure:
                        cancel_account_task(
                            cancel_failure["attempt"]["backend_task_id"],
                            principal,
                            chatlog_db=db,
                            cancel_task=wakeups.append,
                        )
                    assert (
                        failure.exception.status_code == 503
                        and updated == [True]
                        and not wakeups
                    )
                    assert state(cancel_failure)["cancel_requested_at"] is None
                finally:
                    event.remove(db._sa_engine, "commit", abort_commit)
                    event.remove(ChatCompletionAttempt, "after_update", observe_update)
                release(cancel_failure)
                wait(cancel_failure, "exit")
                check(cancel_failure, claims=1, callbacks=1, submits=1, refusals=0)

                # A new, uncommitted FK binding already owns KEY SHARE.
                # No phantom witness may slip past the parent's UPDATE lock.
                send(pending)
                wait(pending, "before")
                with writer.transaction():
                    writer.execute(*witness(pending["target"], other_thread))
                    release(pending)
                    wait(pending, "exit", timeout=5)
                check(pending)

                send(contention)
                wait(contention, "before")
                with writer.transaction():
                    writer.execute(
                        "SELECT id FROM chat_messages WHERE id=%s FOR UPDATE",
                        (contention["target"],),
                    )
                    release(contention)
                    wait(contention, "exit", timeout=5)
                check(contention)
                assert max(receipt[-1]["admission_ms"]) < 2000

                # The conditional statement ran but has not committed yet.
                # All dependencies, including new FK bindings, must conflict.
                send(locked)
                wait(locked, "locked")
                assert state(locked)["recall_admitted_at"] is None
                assert not any(e["event"] == "callback" for e in events(locked))
                blocked = []
                for name, sql in writes(locked).items():
                    with (
                        checks.assertRaises(psycopg.errors.LockNotAvailable),
                        writer.transaction(),
                    ):
                        writer.execute("SET LOCAL lock_timeout='120ms'")
                        writer.execute(*sql)
                    blocked.append(name)
                ms = notify_after_commit(locked, contended=True)
                assert ms < 3000
                # A different source in this Project must remain writable.
                message(locked["unrelated"], "unrelated note during admission")
                release(locked, "locked")
                wait(locked, "exit")
                after = state(locked)
                assert after["recall_admitted_at"] and not after["cancel_requested_at"]
                # Already submitted to the fake sink, cancellation cannot retract it.
                notify_after_commit(locked)
                assert (
                    state(locked)["cancel_requested_at"] >= after["recall_admitted_at"]
                )
                with checks.assertRaisesRegex(
                    psycopg.errors.RaiseException, "monotonic"
                ):
                    writer.execute(
                        "UPDATE chat_completion_attempts SET recall_admitted_at=NULL WHERE request_id=%s",
                        (locked["rid"],),
                    )
                check(
                    locked,
                    claims=1,
                    callbacks=1,
                    submits=1,
                    refusals=0,
                    blocked=blocked,
                    cancel_contention_ms=ms,
                )

                # The synthetic recipient has consumed the packet. No database
                # lock may span its wait and cancellation cannot retract it.
                send(sink)
                wait(sink, "inside_sink")
                assert state(sink)["recall_admitted_at"]
                assert writer.execute(*writes(sink)["edit"]).rowcount == 1
                ms = notify_after_commit(sink)
                release(sink, "sink")
                wait(sink, "exit")
                check(sink, claims=1, callbacks=1, submits=1, refusals=0, ack_ms=ms)

                for item in (post_cancel, post_edit, post_grant):
                    send(item)
                    wait(item, "after")
                    assert state(item)["recall_admitted_at"]
                    if item is post_cancel:
                        notify_after_commit(item)
                    else:
                        action = "edit" if item is post_edit else "grant"
                        assert writer.execute(*writes(item)[action]).rowcount == 1
                    release(item, "after")
                    wait(item, "exit")
                    check(item, claims=1)

                # Both contenders reach admission from the same completed
                # CommandRun on different slots. Allow one commit, then the other.
                # An uncorroborated Redis flag cannot bypass the executor or
                # stop an accepted task. Both durable entrants must still race.
                redis_queue.cancel(parallel["attempt"]["backend_task_id"])
                send(parallel)
                wait(parallel, "before")
                send(parallel)
                wait(parallel, "before", 2)
                assert (
                    len({e["slot"] for e in events(parallel) if e["event"] == "enter"})
                    == 2
                )
                assert not any(
                    e["inline"] for e in events(parallel) if e["event"] == "enter"
                )
                release(parallel)
                wait(parallel, "exit")
                assert state(parallel)["recall_admitted_at"]
                release(parallel, n=2)
                wait(parallel, "exit", 2)
                check(
                    parallel,
                    claims=1,
                    callbacks=1,
                    submits=1,
                    entries=2,
                    refusals=0,
                    duplicates=1,
                )

                # Interleave two distinct accounts at the same delivery cut.
                # Confirm same worker, separate slots and no cross-account cache.
                for item in pair:
                    send(item)
                    wait(item, "before")
                entrants = [
                    e for item in pair for e in events(item) if e["event"] == "enter"
                ]
                assert len({e["pid"] for e in entrants}) == 1
                assert len({e["slot"] for e in entrants}) == 2
                for item in pair[::-1]:
                    release(item)
                    wait(item, "exit")
                    check(item, claims=1, callbacks=1, submits=1, refusals=0)
                    assert (
                        pg.execute(
                            "SELECT result_json->'recall'->>'account_id' AS owner FROM command_runs WHERE auth_subject=%s",
                            (item["rid"],),
                        ).fetchone()["owner"]
                        == item["attempt"]["accepted_account_id"]
                    )

                # First entrant holds a provisional claim. The other contender
                # must refuse under contention without poisoning the winner.
                send(overlap)
                wait(overlap, "before")
                plans[overlap["rid"]]["expect_delivery_refusal"] = True
                save()
                send(overlap)
                wait(overlap, "before", 2)
                release(overlap)
                wait(overlap, "locked")
                release(overlap, n=2)
                wait(overlap, "exit", timeout=4)
                assert state(overlap)["recall_admitted_at"] is None
                assert not any(e["event"] == "callback" for e in events(overlap))
                release(overlap, "locked")
                wait(overlap, "exit", 2)
                check(overlap, claims=1, callbacks=1, submits=1, entries=2)

                send(rollback)
                wait(rollback, "exit")
                check(rollback)
                assert any(e["event"] == "forced_rollback" for e in events(rollback))
                plans[rollback["rid"]].update(cut="none", expect_delivery_refusal=False)
                save()
                send(rollback)
                wait(rollback, "exit", 2)
                receipt.pop()  # report cumulative counters for both entries once
                check(rollback, claims=1, callbacks=1, submits=1, entries=2)

                for i in (1, 2):
                    send(interrupted)
                    wait(interrupted, "exit", i)
                check(
                    interrupted,
                    claims=1,
                    callbacks=1,
                    entries=2,
                    refusals=0,
                    duplicates=1,
                )

                send(crash)
                assert worker.wait(timeout=45) == 86
                assert state(crash)["recall_admitted_at"]
                assert not any(e["event"] == "callback" for e in events(crash))

            plans[crash["rid"]]["cut"] = "none"
            save()
            with launch("restart.log"):
                send(crash)
                wait(crash, "exit")
                check(crash, claims=1, entries=2, refusals=0, duplicates=1)
                assert (
                    len({e["pid"] for e in events(crash) if e["event"] == "enter"}) == 2
                )
                assert redis.llen(fixture.QUEUE) == 0

            print("RES45AE_ADMISSION_RECEIPT", json.dumps(receipt), flush=True)
        except BaseException:
            print(
                "Completed admission cases:",
                [r["case"] for r in receipt],
                file=sys.stderr,
            )
            for path in (base / "worker.log", base / "restart.log"):
                if path.exists():
                    print(path.read_text()[-6000:], file=sys.stderr)
            raise


if __name__ == "__main__":
    assert os.environ.get("RES45A_DISPOSABLE") == "1"
    os.environ.update(
        GUARDIAN_AUTH_MODE="remote",
        GUARDIAN_EXPOSURE_MODE="local_safe",
        CODEXIFY_MULTI_USER_ENABLED="true",
    )
    directory = Path(sys.argv[2])
    if sys.argv[1] == "worker":
        fixture.worker(directory, observe_admission=observe_admission)
    else:
        scenario(directory)
