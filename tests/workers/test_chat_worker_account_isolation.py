"""Shared-worker qualification with a migrated Postgres cluster and an actual Redis queue."""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
HEALTH = "op::health_health_get"
QUEUE = "codexify:queue:chat"
MARKER = re.compile(
    r"cx01c-([AB])-(?:plain|cut|conflict|deny|cancel|expired|health)-[0-9a-f]{12}"
)


class Accepted(NamedTuple):
    request_id: str
    marker: str
    row: dict
    envelope: dict | None


class Account(NamedTuple):
    account_id: str
    headers: dict
    project_id: int
    thread_id: int


def eventually(check, description, timeout=45):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for {description}")


@contextlib.contextmanager
def process(argv, env, log):
    with log.open("w") as output:
        child = subprocess.Popen(
            argv, env=env, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT
        )
        try:
            yield child
        finally:
            child.terminate()
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def test_accepted_work_on_one_shared_worker():
    import pytest

    for program in ("postgres", "initdb", "pg_ctl", "redis-server"):
        if not shutil.which(program):
            pytest.skip(f"disposable service executable missing: {program}")
    # Short, private Unix-socket path; no existing database or queue is used.
    with tempfile.TemporaryDirectory(prefix="cx1c-", dir="/tmp") as directory:
        base = Path(directory)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        dsn = f"postgresql+psycopg://proof_owner@/postgres?host={base}"
        env = {
            "PATH": str(Path(shutil.which("postgres")).resolve().parent)
            + os.pathsep
            + os.environ["PATH"],
            "PYTHONPATH": os.pathsep.join(
                [str(ROOT), os.environ.get("PYTHONPATH", "")]
            ),
            "PYTHONDONTWRITEBYTECODE": "1",
            "LC_ALL": "C",
            "TMPDIR": str(base),
            "STORAGE_BASE_PATH": str(base / "media"),
            "CODEXIFY_DISABLE_DOTENV": "1",
            "CODEXIFY_CONFIG_SOURCE": "core",
            "GUARDIAN_DATABASE_URL": dsn,
            "DATABASE_URL": dsn,
            "REDIS_URL": f"redis://127.0.0.1:{port}/0",
            "GUARDIAN_AUTH_MODE": "remote",
            "GUARDIAN_EXPOSURE_MODE": "local_safe",
            "CODEXIFY_MULTI_USER_ENABLED": "true",
            "GUARDIAN_SESSION_SECRET": secrets.token_hex(32),
            "GUARDIAN_API_KEY": secrets.token_hex(32),  # Manifest boot requirement.
            "CHAT_WORKER_CONCURRENCY": "1",
            "ALLOW_CLOUD_PROVIDERS": "true",
            "CODEXIFY_LOCAL_ONLY_MODE": "false",
            "CODEXIFY_EGRESS_ALLOWLIST": "deepseek",
            "DEEPSEEK_API_KEY": "synthetic-provider-double",
            "HF_HUB_OFFLINE": "1",
        }
        cluster = str(base / "pgdata")

        def run(argv):
            subprocess.run(argv, env=env, cwd=ROOT, check=True, timeout=120)

        run(
            [
                "initdb",
                "-D",
                cluster,
                "-U",
                "proof_owner",
                "--auth-local=trust",
                "--auth-host=reject",
                "--no-locale",
                "--encoding=UTF8",
            ]
        )
        try:
            run(
                [
                    "pg_ctl",
                    "-D",
                    cluster,
                    "-l",
                    str(base / "postgres.log"),
                    "-o",
                    f"-h '' -k {base} -p 5432 -c max_connections=24 -c shared_buffers=16MB",
                    "-w",
                    "start",
                ]
            )
        except subprocess.CalledProcessError:
            print((base / "postgres.log").read_text(), file=sys.stderr)
            raise
        try:
            run(
                [
                    sys.executable,
                    "-m",
                    "alembic",
                    "-c",
                    "backend/alembic.ini",
                    "upgrade",
                    "head",
                ]
            )
            redis = [
                "redis-server",
                "--bind",
                "127.0.0.1",
                "--port",
                str(port),
                "--dir",
                directory,
                "--save",
                "",
                "--appendonly",
                "no",
            ]
            with process(redis, env, base / "redis.log") as server:
                # Independent child interpreter avoids pytest's global FakeRedis patch.
                run([sys.executable, __file__, "scenario", directory, str(server.pid)])
        finally:
            run(["pg_ctl", "-D", cluster, "-m", "fast", "-w", "stop"])


def restrict_connections(redis_port, http_port):
    allowed = {("127.0.0.1", redis_port), ("127.0.0.1", http_port)}

    def check(event, args):
        if event == "socket.connect":
            sock, address = args
            if (
                sock.family in (socket.AF_INET, socket.AF_INET6)
                and address[:2] not in allowed
            ):
                raise PermissionError("external destination outside disposable proof")

    sys.addaudithook(check)


def worker(base):
    from urllib.parse import urlparse

    restrict_connections(
        urlparse(os.environ["REDIS_URL"]).port,
        urlparse(os.environ["GUARDIAN_COMMAND_BUS_LOOPBACK_BASE"]).port,
    )
    from requests import Response

    from guardian.core import ai_router
    from guardian.workers import chat_worker

    ledger = base / "observations.jsonl"

    def record(**fields):
        with ledger.open("a") as file:
            file.write(json.dumps(fields) + "\n")

    # Observe entry/exit only. All task parsing, lifecycle, authority and storage stay real.
    execute = chat_worker._run_chat_task

    def observed(task):
        fields = {
            "request": task.request_id,
            "pid": os.getpid(),
            "slot": threading.get_ident(),
        }
        record(event="enter", **fields)
        try:
            return execute(task)
        finally:
            record(event="exit", **fields)

    chat_worker._run_chat_task = observed

    class InterruptedContinuation(BaseException):
        """Leave the worker alive when a single provider continuation is interrupted."""

    interrupted = set()

    def transport(url, *, json: dict, accepted_deadline, **kwargs):
        assert url == os.environ["DEEPSEEK_BASE_URL"] + "/v1/chat/completions"
        payload = json
        messages = payload["messages"]
        latest = next(
            message["content"]
            for message in reversed(messages)
            if message["role"] == "user"
        )
        marker = MARKER.search(str(latest)).group()
        continuation = messages[-1]["role"] == "tool"
        tools = payload.get("tools", [])
        record(
            event="provider",
            marker=marker,
            messages=messages,
            tools=tools,
            deadline=accepted_deadline.to_dict(),
            continuation=continuation,
        )
        if (
            continuation
            and ("-cut-" in marker or "-conflict-" in marker)
            and marker not in interrupted
        ):
            interrupted.add(marker)
            raise InterruptedContinuation()
        message = {"role": "assistant", "content": "answer " + marker}
        if not continuation and "-plain-" not in marker:
            alias = (
                "op::history.search"
                if "-deny-" in marker
                else next(
                    tool["function"]["name"]
                    for tool in tools
                    if "GET /health" in tool["function"]["description"]
                )
            )
            args = (
                '{"query":{"variant":"changed"}}'
                if "-conflict-" in marker and marker in interrupted
                else "{}"
            )
            call = {
                "id": "call-" + marker,
                "type": "function",
                "function": {"name": alias, "arguments": args},
            }
            message = {"role": "assistant", "content": None, "tool_calls": [call]}
        result = Response()
        result.status_code = 200
        result._content = encode({"choices": [{"message": message}]})
        return result

    ai_router._post_provider_request_unbudgeted = transport
    chat_worker.run_forever()


def encode(value):
    return json.dumps(value).encode()


def read_observations(base):
    ledger = base / "observations.jsonl"
    if not ledger.exists():
        return []
    # Only complete appended records are visible to the observer.
    return [
        json.loads(line)
        for line in ledger.read_text().splitlines(keepends=True)
        if line.endswith("\n")
    ]


def scenario(base, redis_pid):
    from urllib.parse import urlparse

    import psycopg
    import uvicorn
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from psycopg.rows import dict_row

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        http_port = listener.getsockname()[1]
        loopback = f"http://127.0.0.1:{http_port}"
        os.environ.update(
            GUARDIAN_COMMAND_BUS_LOOPBACK_BASE=loopback, DEEPSEEK_BASE_URL=loopback
        )
        restrict_connections(urlparse(os.environ["REDIS_URL"]).port, http_port)
        from guardian.core import dependencies

        db = dependencies.init_database()
        from guardian.core.db import load_guardian_db_from_env
        from guardian.queue import redis_queue
        from guardian.routes import auth, chat, command_bus, health

        redis = redis_queue.get_redis_client()
        assert redis.info("server")["process_id"] == redis_pid
        app = FastAPI()
        app.include_router(auth.api_router)
        app.include_router(chat.api_chat_router)
        command_bus.configure_db(load_guardian_db_from_env())
        app.include_router(command_bus.router)
        app.include_router(health.router)
        health_app = FastAPI()
        health_app.include_router(health.router)
        health_hits = []

        @health_app.middleware("http")
        async def count_health(request, next_handler):
            response = await next_handler(request)
            if request.url.path == "/health":
                health_hits.append(
                    (request.method, request.url.path, response.status_code)
                )
            return response

        server = uvicorn.Server(
            uvicorn.Config(health_app, log_level="error", lifespan="off")
        )
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [listener]}, daemon=True
        )
        thread.start()
        try:
            eventually(lambda: server.started, "isolated health route")
            dsn = os.environ["DATABASE_URL"].replace(
                "postgresql+psycopg:", "postgresql:"
            )
            with (
                psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as pg,
                TestClient(app) as client,
            ):
                exercise(base, pg, redis, db, client, health_hits, redis_queue)
        finally:
            server.should_exit = True
            thread.join(timeout=5)


def direct_custody_refusals(pg, db, item, accounts):
    """These are direct production-resolver observations, outside worker dispatch."""
    from dataclasses import replace
    from unittest.mock import patch

    from guardian.core.chat_account_custody import (
        ChatAccountCustodyUnavailable,
        resolve_accepted_chat_work_identity,
    )
    from guardian.core.project_ownership import LEGACY_PROJECT_OWNER_SENTINEL
    from guardian.tasks.types import task_from_dict

    rid, _, row, envelope = item
    task = task_from_dict(envelope)
    owner = accounts["A"].account_id
    other = accounts["B"].account_id

    def identity():
        resolved = resolve_accepted_chat_work_identity(db, task)
        assert (
            resolved.account_id,
            resolved.request_id,
            resolved.backend_task_id,
            resolved.thread_id,
            resolved.turn_id,
            resolved.accepted_user_message_id,
            resolved.current_project_id,
        ) == (
            owner,
            rid,
            row["backend_task_id"],
            row["thread_id"],
            row["turn_id"],
            row["accepted_user_message_id"],
            row["project_id"],
        )

    def denied(candidate):
        try:
            resolve_accepted_chat_work_identity(db, candidate)
        except ChatAccountCustodyUnavailable as exc:
            assert str(exc) == "accepted_chat_account_unavailable"
        else:
            raise AssertionError("resolver returned authority for a denied fixture")

    identity()
    denied(replace(task, user_id=other))
    other_source = pg.execute(
        "SELECT id FROM chat_messages WHERE user_id=%s AND role='user' ORDER BY id LIMIT 1",
        (other,),
    ).fetchone()["id"]
    denied(replace(task, latest_turn_message_id=other_source))
    denied(replace(task, thread_id=accounts["B"].thread_id))
    denied(replace(task, request_id=str(uuid4())))
    description = json.dumps(
        {LEGACY_PROJECT_OWNER_SENTINEL: True, "owner_user_id": other}
    )
    pg.execute(
        "UPDATE projects SET description=%s WHERE id=%s",
        (description, row["project_id"]),
    )
    denied(task)
    pg.execute("UPDATE projects SET description='' WHERE id=%s", (row["project_id"],))
    with patch.dict(
        os.environ,
        {
            "GUARDIAN_EXPOSURE_MODE": "private_preview",
            "CODEXIFY_PREVIEW_APPROVED_EMAILS": owner,
        },
    ):
        identity()
        os.environ["CODEXIFY_PREVIEW_APPROVED_EMAILS"] = other
        denied(task)
    from psycopg.errors import CheckViolation

    from guardian.core.db import (
        create_chat_completion_attempt,
        mark_chat_completion_attempt_accepted,
    )
    from guardian.tasks.chat_deadline import parse_accepted_chat_task_deadline

    try:
        pg.execute(
            "UPDATE chat_completion_attempts SET accepted_user_message_id=NULL WHERE request_id=%s",
            (rid,),
        )
    except CheckViolation as exc:
        # A fingerprint-bound attempt can be refused by the 01D guard first.
        assert exc.diag.message_primary in {
            "Accepted chat source custody is immutable",
            "Accepted intent binding is immutable",
        }
    else:
        raise AssertionError("PostgreSQL accepted a change to original source custody")
    identity()
    # Legacy-shaped rows start with null custody. No existing custody is erased
    # and a helper-only fixture is never admitted to the worker queue.
    for original_account in (owner, None):
        legacy = replace(
            task, task_id=str(uuid4()), request_id=str(uuid4()), turn_id=str(uuid4())
        )
        create_chat_completion_attempt(
            db,
            request_id=legacy.request_id,
            backend_task_id=legacy.task_id,
            thread_id=legacy.thread_id,
            turn_id=legacy.turn_id,
            accepted_account_id=original_account,
            deadline_snapshot=parse_accepted_chat_task_deadline(envelope),
            turn_lock_token=str(uuid4()),
        )
        mark_chat_completion_attempt_accepted(db, backend_task_id=legacy.task_id)
        denied(legacy)


def exercise(base, pg, redis, db, client, health_hits, redis_queue):
    from guardian.command_bus.contracts import InvokeArguments
    from guardian.command_bus.redaction_policy import compute_args_hash

    def post(path, body, headers=None):
        res = client.post(path, json=body, headers=headers or {})
        assert res.is_success, (res.status_code, res.text)
        return res.json()

    accounts = {}
    for owner in ("A", "B"):
        handle = "proof-" + uuid4().hex + "@example.invalid"
        login = {"username": handle, "password": secrets.token_urlsafe(32)}
        assert post("/api/auth/register", login)["user_id"] == handle
        session = post("/api/auth/login", login)
        assert session["user_id"] == handle
        project = db.create_project("Project " + owner, user_id=handle)
        tid = int(
            db.create_chat_thread(handle, "Thread " + owner, project_id=project)["id"]
        )
        accounts[owner] = Account(
            handle, {"Authorization": "Bearer " + session["token"]}, project, tid
        )

    def attempt(rid):
        row = pg.execute(
            """SELECT a.*, t.user_id AS thread_owner, t.project_id, p.user_id AS project_owner,
                    s.user_id AS source_owner, s.thread_id AS source_thread, s.role AS source_role,
                    s.content AS source, m.content AS answer, m.user_id AS answer_owner
                FROM chat_completion_attempts a JOIN chat_threads t ON t.id=a.thread_id
                JOIN projects p ON p.id=t.project_id JOIN chat_messages s ON s.id=a.accepted_user_message_id
                LEFT JOIN chat_messages m ON m.id=a.completed_message_id WHERE a.request_id=%s""",
            (rid,),
        ).fetchone()
        assert row is not None
        return row

    def runs(rid):
        return pg.execute(
            "SELECT * FROM command_runs WHERE actor_id=%s ORDER BY id", (rid,)
        ).fetchall()

    def accept(owner, kind, *, queued=False, fresh=False):
        handle, headers, project, tid = accounts[owner]
        marker = f"cx01c-{owner}-{kind}-{uuid4().hex[:12]}"
        if fresh:
            project = db.create_project(marker, user_id=handle)
            tid = int(
                db.create_chat_thread(handle, "Fixture " + kind, project_id=project)[
                    "id"
                ]
            )
        value = post(
            f"/api/chat/{tid}/messages", {"role": "user", "content": marker}, headers
        )
        mid = int(value["message"]["id"])
        rid, turn = str(uuid4()), str(uuid4())
        body = {
            "expected_message_id": mid,
            "turn_id": turn,
            "depth_mode": "shallow",
            "provider": "deepseek",
            "model": "deepseek-v4-flash",
        }
        receipt = post(
            f"/api/chat/{tid}/complete", body, {**headers, "X-Request-ID": rid}
        )
        row = attempt(rid)
        assert (
            receipt["acceptance_status"] == "accepted" and receipt["request_id"] == rid
        )
        assert row["backend_task_id"] == receipt["task_id"] and row["accepted_at"]
        assert (
            row["accepted_account_id"]
            == row["thread_owner"]
            == row["project_owner"]
            == row["source_owner"]
            == handle
        )
        assert (
            row["thread_id"] == row["source_thread"] == tid
            and row["project_id"] == project
        )
        assert (
            row["accepted_user_message_id"] == mid
            and row["source_role"] == "user"
            and row["source"] == marker
        )
        assert row["turn_id"] == receipt["turn_id"] == turn
        envelope = None
        if queued:
            envelope = next(
                json.loads(raw)
                for raw in redis.lrange(QUEUE, 0, -1)
                if json.loads(raw)["request_id"] == rid
            )
            assert all(
                envelope[key] == val for key, val in row["deadline_snapshot"].items()
            )
        return Accepted(rid, marker, row, envelope)

    def exit_count(rid, n=1):
        return (
            sum(
                r.get("request") == rid and r["event"] == "exit"
                for r in read_observations(base)
            )
            >= n
        )

    def wait_exit(item, n=1):
        eventually(
            lambda: exit_count(item.request_id, n),
            f"worker exit for {item.marker} delivery {n}",
        )
        return attempt(item.request_id)

    def completed(item):
        rid, marker, first, _ = item
        row = attempt(rid)
        for key in (
            "accepted_at",
            "accepted_account_id",
            "accepted_user_message_id",
            "backend_task_id",
            "thread_id",
            "turn_id",
            "project_id",
            "deadline_snapshot",
        ):
            assert row[key] == first[key], key
        assert row["completed_message_id"] and row["terminal_event_type"] is None, (
            marker,
            row["terminal_event_type"],
        )
        assert (
            row["answer"] == "answer " + marker
            and row["answer_owner"] == row["accepted_account_id"]
        )
        assistants = pg.execute(
            """SELECT id, extra_meta FROM chat_messages WHERE role='assistant' AND
                               (extra_meta->>'requestId'=%s OR (thread_id=%s AND extra_meta->>'turn_id'=%s))""",
            (rid, row["thread_id"], row["turn_id"]),
        ).fetchall()
        assert [m["id"] for m in assistants] == [row["completed_message_id"]]
        assert assistants[0]["extra_meta"]["requestId"] == rid
        assert assistants[0]["extra_meta"]["turn_id"] == row["turn_id"]

    def checkpoint(item):
        rid, _, original, _ = item
        row = attempt(rid)
        records = runs(rid)
        assert len(records) == 1
        run = records[0]
        assert run["command_id"] == row["tool_command_id"] == HEALTH
        args_hash = compute_args_hash(
            InvokeArguments(body={}).model_dump(mode="json", exclude_none=False)
        )
        assert (
            row["tool_checkpoint_at"]
            and row["tool_args_hash"] == run["args_hash"] == args_hash
        )
        assert (
            run["auth_subject"] == rid
            and run["actor_session_id"] == row["tool_turn_id"]
        )
        assert run["idempotency_key"] == f"{rid}:{row['tool_turn_id']}:{HEALTH}"
        assert run["status"] == "completed" and run["result_json"] is not None
        assert run["result_json"]["status_code"] == 200
        assert row["deadline_snapshot"] == original["deadline_snapshot"]
        return run["run_id"], row["tool_turn_id"], row["tool_checkpoint_at"]

    def assert_refused(item):
        row = wait_exit(item)
        assert row["terminal_event_type"] in ("task.cancelled", "task.failed")
        assert not row["completed_message_id"] and not runs(item.request_id)
        assert not row["tool_checkpoint_at"]
        return row

    def hold(owner, kind):
        item = accept(owner, kind, queued=True, fresh=True)
        assert redis_queue.dequeue(QUEUE, block=False) == item.envelope
        return item

    from unittest.mock import patch

    from guardian.core import chat_completion_service
    from guardian.core.chat_account_custody import resolve_accepted_chat_account
    from guardian.tasks.chat_deadline import ACCEPTED_CHAT_TASK_WORK_BUDGET_SECONDS
    from guardian.tasks.types import task_from_dict

    # Give the original admission clock an earlier instant, preserving the real
    # deadline constructor and every persisted field. The worker's clock runs normally.
    class EarlierAdmission(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) - timedelta(
                seconds=ACCEPTED_CHAT_TASK_WORK_BUDGET_SECONDS + 2
            )

    with patch.object(chat_completion_service, "datetime", EarlierAdmission):
        expired = hold("B", "expired")
    assert datetime.fromisoformat(
        expired.row["deadline_snapshot"]["work_deadline_at"]
    ) < datetime.now(timezone.utc)
    cancelled = hold("A", "cancel")
    from guardian.core.db import request_chat_completion_cancellation

    assert request_chat_completion_cancellation(
        db,
        backend_task_id=cancelled.row["backend_task_id"],
        account_id=cancelled.row["accepted_account_id"],
        thread_id=cancelled.row["thread_id"],
    )
    redis_queue.cancel(cancelled.row["backend_task_id"])
    conflicting = hold("B", "conflict")
    helper = hold("A", "plain")
    direct_custody_refusals(pg, db, helper, accounts)
    deny = hold("B", "deny")
    # Complete real admission before starting consumption. This proves eligible
    # accepted work without depending on which process wins the acknowledgement race.
    seq = [
        accept(owner, "health", fresh=True, queued=True) for owner in ("A", "B", "A")
    ]
    cut = accept("A", "cut", queued=True)
    plain_b = accept("B", "plain", queued=True)
    for delivered in (cut, plain_b):
        assert not chat_completion_service._history_recall_local_transport_eligible(
            task_from_dict(delivered.envelope)
        )
    h_a = accounts["A"].headers
    t_a, t_b = accounts["A"].thread_id, accounts["B"].thread_id
    before = pg.execute("SELECT count(*) AS n FROM chat_completion_attempts").fetchone()
    for tid, mid, status in [
        (t_b, plain_b.row["accepted_user_message_id"], 403),
        (t_a, plain_b.row["accepted_user_message_id"], 409),
    ]:
        denied = client.post(
            f"/api/chat/{tid}/complete", headers=h_a, json={"expected_message_id": mid}
        )
        assert denied.status_code == status, (denied.status_code, denied.text)
        assert plain_b.marker not in denied.text
    assert (
        before
        == pg.execute("SELECT count(*) AS n FROM chat_completion_attempts").fetchone()
    )

    argv = [sys.executable, __file__, "worker", str(base)]
    try:
        with process(argv, os.environ.copy(), base / "worker.log") as child:
            for item in seq:
                wait_exit(item)
                completed(item)
                checkpoint(item)
            cut_row = wait_exit(cut)
            assert (
                cut_row["completed_message_id"] is None
                and cut_row["terminal_event_type"] is None
            )
            original_run = checkpoint(cut)
            binding = resolve_accepted_chat_account(
                db,
                task_from_dict(cut.envelope),
                command_id=HEALTH,
                args_hash=attempt(cut.request_id)["tool_args_hash"],
            )
            assert (binding.account_id, binding.request_id, binding.tool_turn_id) == (
                cut.row["accepted_account_id"],
                cut.request_id,
                original_run[1],
            )
            from guardian.core.db import (
                ChatToolCheckpointError,
                freeze_chat_tool_decision,
            )

            try:
                freeze_chat_tool_decision(
                    db,
                    request_id=binding.request_id,
                    backend_task_id=binding.backend_task_id,
                    thread_id=binding.thread_id,
                    turn_id=binding.turn_id,
                    account_id=binding.account_id,
                    command_id="op::history.search",
                    args_hash=binding.args_hash,
                )
            except ChatToolCheckpointError as exc:
                assert str(exc) == "tool_decision_conflict"
            else:
                raise AssertionError(
                    "persisted checkpoint accepted a different command"
                )
            wait_exit(plain_b)
            completed(plain_b)
            assert len(health_hits) == 4, health_hits

            redis_queue.enqueue(cut.envelope, QUEUE)
            wait_exit(cut, 2)
            completed(cut)
            assert checkpoint(cut) == original_run and len(health_hits) == 4

            # Wait for actual consumption of the terminal duplicate.
            redis_queue.enqueue(cut.envelope, QUEUE)
            wait_exit(cut, 3)
            completed(cut)
            assert len(health_hits) == 4
            # The authenticated B caller presents a different subject from A's saved
            # health run. The real Command Bus preflight must refuse its result.
            replay = runs(cut.request_id)[0]
            denied = client.post(
                "/api/guardian/commands/invoke",
                headers=accounts["B"].headers,
                json={
                    "invoke_version": "1.0",
                    "command_id": HEALTH,
                    "actor": {"kind": "human", "id": accounts["B"].account_id},
                    "arguments": {"body": {}},
                    "idempotency_key": replay["idempotency_key"],
                },
            )
            assert denied.status_code == 403 and denied.json()["detail"] == {
                "error": "idempotency_key_not_permitted"
            }, denied.text
            redis_queue.enqueue(deny.envelope, QUEUE)
            assert_refused(deny)
            assert len(health_hits) == 4
            for item, terminal in [
                (cancelled, "task.cancelled"),
                (expired, "task.failed"),
            ]:
                redis_queue.enqueue(item.envelope, QUEUE)
                row = assert_refused(item)
                assert row["terminal_event_type"] == terminal
                assert row["deadline_snapshot"] == item.row["deadline_snapshot"]

            def failure_event(item):
                key = f"codexify:task:{item.row['backend_task_id']}:events"
                return next(
                    json.loads(data["data"])
                    for _, data in redis.xrange(key)
                    if data["type"] == "task.failed"
                )

            assert (
                failure_event(expired)["failure_code"]
                == "CHAT_ACCEPTED_TASK_DEADLINE_EXCEEDED"
            )
            assert failure_event(deny)["error"] == "tool_decision_missing_command_id"

            redis_queue.enqueue(conflicting.envelope, QUEUE)
            unfinished = wait_exit(conflicting)
            assert (
                unfinished["terminal_event_type"] is None
                and unfinished["completed_message_id"] is None
            )
            frozen = checkpoint(conflicting)
            redis_queue.enqueue(conflicting.envelope, QUEUE)
            refused = wait_exit(conflicting, 2)
            assert (
                refused["terminal_event_type"] == "task.failed"
                and not refused["completed_message_id"]
            )
            assert "tool_decision_conflict" in json.dumps(failure_event(conflicting))
            assert checkpoint(conflicting) == frozen

            records = read_observations(base)
            enters = [r for r in records if r["event"] == "enter"]
            assert all(r["pid"] == child.pid for r in enters)
            assert all(
                r["slot"] == enters[0]["slot"]
                for r in enters
                if r["request"] != cancelled.request_id
            )
            assert [r["request"] for r in enters] == [
                *(a.request_id for a in seq),
                cut.request_id,
                plain_b.request_id,
                cut.request_id,
                cut.request_id,
                deny.request_id,
                cancelled.request_id,
                expired.request_id,
                conflicting.request_id,
                conflicting.request_id,
            ]
            assert not any(
                r.get("marker") in {cancelled.marker, expired.marker, helper.marker}
                for r in records
            )

            successes = [cut, plain_b, *seq]
            saved_states = 0
            # Count wire calls independently for each turn, including retries.
            expected_calls = [(cut, 4), (plain_b, 1), (deny, 1), (conflicting, 3)]
            expected_calls.extend((item, 2) for item in seq)
            for item, expected in expected_calls:
                rid, marker, row, _ = item
                observed = [r for r in records if r.get("marker") == marker]
                assert len(observed) == expected
                for event in observed:
                    assert event["deadline"] == row["deadline_snapshot"]
                    assert marker in json.dumps(event["messages"])
                    assert all(
                        "GET /health" in t["function"]["description"]
                        for t in event["tools"]
                    )
                    for foreign in [*successes, conflicting, deny]:
                        if (
                            foreign.row["accepted_account_id"]
                            != row["accepted_account_id"]
                        ):
                            wire = json.dumps(event)
                            assert foreign.marker not in wire
                            assert all(
                                run["run_id"] not in wire
                                for run in runs(foreign.request_id)
                            )
                    if event["continuation"]:
                        result = json.loads(event["messages"][-1]["content"])
                        assert result["run_id"] == checkpoint(item)[0]
                        assert result["inline_result"] == runs(rid)[0]["result_json"]
                if item in successes:
                    meta = pg.execute(
                        "SELECT extra_meta FROM chat_messages WHERE id=%s",
                        (attempt(rid)["completed_message_id"],),
                    ).fetchone()["extra_meta"]
                    if item is plain_b:
                        assert "provider_replay_state" not in meta
                    elif "provider_replay_state" in meta:
                        # A bounded live continuation can finish without a saved
                        # transcript. Validate any such transcript against its own run.
                        state = meta["provider_replay_state"]
                        assert state["provider"] == "deepseek"
                        assert (
                            state["messages"][0]["tool_calls"][0]["id"]
                            == "call-" + marker
                        )
                        saved = json.loads(state["messages"][1]["content"])
                        assert saved["run_id"] == runs(rid)[0]["run_id"]
                        assert saved["inline_result"] == runs(rid)[0]["result_json"]
                        saved_states += 1
            assert health_hits == [("GET", "/health", 200)] * 5
            assert pg.execute(
                "SELECT command_id, count(*) AS n FROM command_runs GROUP BY command_id"
            ).fetchall() == [{"command_id": HEALTH, "n": 5}]
            assert (
                pg.execute(
                    "SELECT count(*) AS n FROM chat_messages WHERE role='assistant'"
                ).fetchone()["n"]
                == 5
            )
            print(
                f"CX-RECALL-01C workers=1 deliveries={len(enters)} health_gets={len(health_hits)} "
                f"assistant_answers=5 final_tool_answers=4 saved_provider_transcripts={saved_states}",
                flush=True,
            )
    except BaseException:
        # Preserve a useful assertion failure when worker startup or dispatch failed.
        log = base / "worker.log"
        if log.exists():
            print("\n".join(log.read_text().splitlines()[-20:]), file=sys.stderr)
        raise


if __name__ == "__main__":
    if sys.argv[1] == "worker":
        worker(Path(sys.argv[2]))
    else:
        scenario(Path(sys.argv[2]), int(sys.argv[3]))
