"""04A disposable fixture, SQL and queue witnesses. No configuration persists."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback
from unittest.mock import patch

from cx_det_iz import QUEUE, Expired, bounded, configure, digest, verdict

TABLES = {
    "users", "authenticated_principals", "projects", "chat_threads", "chat_messages",
    "sync_jobs", "inference_providers", "inference_provider_runtime", "inference_model_overrides",
    "uploaded_documents", "project_document_links", "system_docs", "user_settings",
}
QUEUE_KEY = "codexify:queue:system"
PROFILE = "v1-local-core-web-mcp"


class Fixture:
    def __init__(self, audit, tables):
        self.audit = audit
        self.tokens = {}
        self.accepted = set()
        self.terminal = {}
        self.dsn = os.environ["DATABASE_URL"]
        import psycopg
        import redis
        from sqlalchemy import create_engine, inspect
        from sqlalchemy.engine import make_url
        from guardian.db import models

        self.redis = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True,
                                          socket_timeout=3, socket_connect_timeout=3)
        assert self.redis.dbsize() == 0
        info = self.redis.info("server")
        assert info["redis_version"] == "7.4.12"
        self.redis_id = info["run_id"]
        with psycopg.connect(self.dsn) as db:
            name, owner, version, count = db.execute(
                "SELECT current_database(),current_user,current_setting('server_version_num'),"
                "(SELECT count(*) FROM pg_tables WHERE schemaname='public')"
            ).fetchone()
            assert (name, owner, version, count) == ("cxdet_" + audit.run, "cxdet", "150020", 0)
        audit.log("cold-stores", database=name, version=version, redis=info["redis_version"],
                  server_id=self.redis_id, tables=count, keys=0)
        self.engine = create_engine(make_url(self.dsn).set(drivername="postgresql+psycopg"))
        self.models = models
        metadata = models.Base.metadata
        selected = {metadata.tables[name] for name in TABLES.union(tables)}
        while True:
            required = {fk.column.table for table in selected for fk in table.foreign_keys}
            if required <= selected:
                break
            selected |= required
        metadata.create_all(self.engine, tables=sorted(selected, key=lambda table: table.name))
        catalog = inspect(self.engine)
        self.columns = {}
        for table in sorted(selected, key=lambda t: t.name):
            columns = catalog.get_columns(table.name)
            fields = {col["name"]: col["nullable"] for col in columns}
            assert fields == {col.name: col.nullable for col in table.columns}, table.name
            pk = catalog.get_pk_constraint(table.name)["constrained_columns"]
            assert pk == [col.name for col in table.primary_key]
            checks = catalog.get_check_constraints(table.name)
            fks = catalog.get_foreign_keys(table.name)
            assert len(fks) == len(table.foreign_key_constraints)
            assert {c.name for c in table.constraints if c.name} <= {
                c["name"] for c in checks + fks + catalog.get_unique_constraints(table.name)
            } | {catalog.get_pk_constraint(table.name)["name"]}
            self.columns[table.name] = sorted(fields)
            audit.log("catalog", table=table.name, columns=sorted(fields), pk=pk,
                      checks=[c["name"] for c in checks], foreign=len(fks))
        audit.log("schema", source=digest(models.__file__), migrated=False,
                  thread_metadata="metadata" in self.columns["chat_threads"])
        self.snapshot("before-startup")

    def sql(self, statement, args=()):
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(self.dsn, row_factory=dict_row) as db:
            db.execute("SET TRANSACTION READ ONLY")
            db.execute("SET LOCAL statement_timeout=10000")
            return db.execute(statement, args).fetchall()

    def snapshot(self, label):
        counts = self.sql(
            "SELECT (SELECT count(*) FROM users) AS users, (SELECT count(*) FROM projects) AS projects, "
            "(SELECT count(*) FROM chat_threads) AS threads, (SELECT count(*) FROM chat_messages) AS messages, "
            "(SELECT count(*) FROM uploaded_documents) AS documents, "
            "(SELECT count(*) FROM openai_import_sources) AS imports"
        )[0]
        assert counts["imports"] == 0
        self.audit.log("snapshot", label=label, counts=counts, redis_keys=self.redis.dbsize())
        return counts

    def seed(self):
        from guardian.core import auth
        from guardian.core.session_store import get_session_store
        from guardian.queue import redis_queue
        from redis import Redis

        m = self.models
        with self.engine.begin() as c:
            users = ("a", "b", "empty")
            c.execute(m.User.__table__.insert(), [
                {"id": u, "username": u, "password_hash": "unused"} for u in users
            ])
            c.execute(m.AuthenticatedPrincipal.__table__.insert(), [
                {"subject_id": u, "account_id": u} for u in users
            ])
            c.execute(m.Project.__table__.insert(), [
                {"id": 101, "user_id": "a", "name": "Amber project"},
                {"id": 102, "user_id": "b", "name": "Blue private"},
                {"id": 103, "user_id": "a", "name": "Gold project"},
            ])
            c.execute(m.ChatThread.__table__.insert(), [
                {"id": i, "user_id": owner, "title": title, "project_id": project}
                for i, owner, title, project in [
                    (201, "a", "Amber one", 101), (202, "a", "Amber two", 101),
                    (203, "a", "Gold one", 103), (204, "b", "Blue secret", 102),
                ]
            ])
        self.sessions = get_session_store()
        for client in (self.sessions._client(), redis_queue.get_queue_redis_client()):
            assert isinstance(client, Redis)
            assert client.info("server")["run_id"] == self.redis_id
        for label, owner in (("A", "a"), ("A2", "a"), ("B", "b"), ("B2", "b"),
                             ("empty", "empty"), ("wrong", "a"), ("revoked", "a")):
            purpose = "unrelated_fixture" if label == "wrong" else auth.ACCOUNT_SESSION_PURPOSE
            token, _ = auth.issue_session_token(owner, ttl_seconds=420, purpose=purpose)
            assert auth.verify_session_token_for_purpose(token, purpose)
            assert auth.verify_session_token_for_purpose(token, auth.ACCOUNT_SESSION_PURPOSE) == (label != "wrong")
            self.sessions.store(token, owner, 420)
            assert self.sessions.verify(token) == owner
            self.tokens[label] = token
            self.audit.log("session", label=label, owner=owner, purpose=purpose, signed=True, stored=True)
        self.revoke("revoked")
        self.tokens["unstored"], _ = auth.issue_session_token(
            "a", ttl_seconds=420, purpose="unrelated_fixture"
        )
        assert self.sessions.verify(self.tokens["unstored"]) is None
        self.snapshot("seeded")
        self.audit.log("independent-principals", mappings=self.sql(
            "SELECT subject_id,account_id FROM authenticated_principals ORDER BY subject_id"))
        self.audit.log("independent-fixture", projects=self.projects(), threads=self.threads())

    def revoke(self, label):
        token = self.tokens[label]
        self.sessions.revoke(token)
        assert self.sessions.verify(token) is None
        assert not self.redis.exists(self.sessions._key(token))
        self.audit.log("revoked", label=label)

    def projects(self):
        return self.sql("SELECT id,user_id,name,updated_at,archived_at,system_role,xmin::text AS xid "
                        "FROM projects WHERE id BETWEEN 101 AND 109 ORDER BY id")

    def threads(self):
        return self.sql("SELECT id,user_id,title,project_id,origin_system FROM chat_threads "
                        "WHERE id BETWEEN 201 AND 209 "
                        "ORDER BY COALESCE(last_interaction_at,updated_at,created_at) DESC,id DESC")

    def request(self, label, path, method="GET", **kwargs):
        headers = kwargs.pop("headers", {})
        if label:
            headers = {**headers, "Authorization": "Bearer " + self.tokens[label]}
        start = time.monotonic()
        with bounded(30):
            res = self.client.request(method, path, headers=headers, **kwargs)
        elapsed = time.monotonic() - start
        assert elapsed <= 30
        self.audit.log("http", label=label, path=path, method=method, status=res.status_code,
                       elapsed=round(elapsed, 5), sha256=hashlib.sha256(res.content).hexdigest())
        self.snapshot(self.audit.phase)
        return res

    def queue_state(self, label):
        assert self.redis.info("server")["run_id"] == self.redis_id
        queues, streams, unknown = {}, {}, []
        for key in self.redis.scan_iter():
            if key.startswith("session:"):
                continue
            kind = self.redis.type(key)
            if kind == "list":
                queues[key] = self.redis.llen(key)
            elif kind == "stream" and key.startswith("codexify:task:") and key.endswith(":events"):
                unit = key.split(":")[2]
                rows = self.redis.xrange(key)
                assert all(data.get("task_id") == unit for _, data in rows)
                streams[unit] = [data.get("type") for _, data in rows]
            else:
                unknown.append(kind)
        futures = [("cancelled" if future.cancelled() else "pending" if not future.done()
                    else "failed" if future.exception() else "settled") for future in self.audit.futures]
        self.audit.log("queues", label=label, queues=queues, streams=streams, other=unknown, futures=futures)
        return queues, streams, unknown, futures

    def worker(self):
        from guardian.queue import redis_queue
        from guardian.tasks.types import WarmupTask, task_from_dict
        from guardian.workers import warmup_worker as worker

        a = self.audit
        queued = self.redis.lrange(QUEUE_KEY, 0, -1)
        a.log("startup-queue", count=len(queued), ids=[json.loads(raw)["task_id"] for raw in queued])
        assert len(queued) <= 1
        a.check("startup-warmup-admission", len(queued) == (1 if a.operation == "04B" else 0))
        if not queued:
            a.check("no-hidden-system-enqueue", not any(
                e.get("queue") == QUEUE_KEY and e["event"] == "enter" and
                e.get("entry") == QUEUE + ".enqueue" for e in a.events
            ))
        cases = [(None, True)] if queued else []
        cases += [
            ("startup", True), ("startup", False), ("manual", True), ("manual", False), ("cancelled", True),
        ]
        for origin, ready in cases:
            a.phase = "worker-" + (origin or "cold") + ("-ready" if ready else "-unready")
            if origin:
                unit = WarmupTask(models=["local-chat"], origin=origin)
                redis_queue.enqueue(unit, QUEUE_KEY)
            raw = self.redis.lindex(QUEUE_KEY, -1)
            assert raw
            payload = worker.dequeue(QUEUE_KEY, block=False)
            assert payload == json.loads(raw)
            task = task_from_dict(payload)
            assert isinstance(task, WarmupTask) and task.task_id not in self.accepted
            self.accepted.add(task.task_id)
            a.task = task.task_id
            if origin == "cancelled":
                redis_queue.cancel(task.task_id)
                assert redis_queue.is_cancelled(task.task_id)
            prior = a.attempts["generation"]
            with patch.object(worker, "_await_vaultnode_ready",
                              return_value=(ready, None if ready else TimeoutError("synthetic"))) as stub:
                worker._run_task(task, base_url="synthetic", health_base="synthetic", endpoints=[])
            rows = self.redis.xrange("codexify:task:" + task.task_id + ":events")
            events = [data["type"] for _, data in rows]
            refused = bool(rows and json.loads(rows[-1][1]["data"]).get("error") == "inference_disabled")
            attempts = a.attempts["generation"] - prior
            a.log("dispatch", origin=task.origin, ready=ready, readiness_calls=stub.call_count,
                  events=events, refused=refused, generation_attempts=attempts)
            expected = (["task.created"] if not origin else [])
            if origin == "cancelled":
                marked = redis_queue.is_cancelled(task.task_id)
                a.log("cancel-observation", pending_marker=marked, transitions=events)
                a.check("cancel-no-effect", attempts == 0 and (refused or "task.cancelled" in events))
                if marked:
                    # Remove just this synthetic marker after recording its disposition.
                    redis_queue.clear_cancelled(task.task_id)
                    a.log("fixture-marker-cleanup", unit=task.task_id)
            elif a.operation == "04B":
                expected += ["task.running", "task.failed"]
                target = 0 if not ready else worker.MAX_RETRIES if origin == "manual" else 1
                a.check(a.phase, events == expected and attempts == target and stub.call_count == 1 and not refused)
            else:
                a.check(a.phase, events == expected + ["task.failed"] and refused and
                        attempts == 0 and stub.call_count == 0)
            terminals = [e for e in events if e in ("task.completed", "task.failed", "task.cancelled")]
            a.check("terminal-" + a.phase, len(terminals) == 1, transitions=terminals)
            if events and events[-1] in ("task.completed", "task.failed", "task.cancelled"):
                self.terminal[task.task_id] = "refused" if refused else events[-1]
            a.task = None

    def settle(self, stage):
        consecutive = 0
        while consecutive < 2:
            queues, streams, unknown, futures = self.queue_state(stage)
            if not (queues or "pending" in futures):
                consecutive += 1
            else:
                consecutive = 0
            if consecutive != 2:
                time.sleep(1.05)
        if unknown:
            self.audit.missing.append("unclassified Redis state " + str(unknown))
        assert not (set(streams) - self.accepted)
        self.audit.check(stage + "-drain", set(self.terminal) == self.accepted and
                         set(streams) == self.accepted and all(f == "settled" for f in futures))
        self.audit.log("terminal", stage=stage, accepted=sorted(self.accepted), outcomes=self.terminal)


def run(operation, workload, *, tables=()):
    profile, = sys.argv[1:]
    a = configure(profile, operation)
    began = time.monotonic()
    try:
        with bounded(120):
            a.phase = "cold-fixture"
            fixture = Fixture(a, tables)
            a.phase = "cold-import"
            # Keep the legacy SystemConfig directory roots inside the disposable run.
            from guardian.config.system_config import get_system_config
            system = get_system_config()
            system.config["paths"] = {**system.config["paths"], "base_dir": str(a.work / "system")}
            from guardian import guardian_api
            from guardian.core import dependencies
            from guardian.core.config import get_settings
            from guardian.core.chatlog_postgres import PostgresChatLogDB
            from guardian.routes import chat, projects
            from fastapi.testclient import TestClient

            from guardian.core.db import EXPECTED_TABLES
            absent = EXPECTED_TABLES - set(fixture.columns)
            a.log("facade-requirements", required=len(EXPECTED_TABLES), missing_count=len(absent),
                  alembic_version_present="alembic_version" not in absent)
            if absent:
                a.missing.append("GuardianDB schema verification requires additional tables and alembic_version")
            app = guardian_api.app
            assert not app.dependency_overrides
            db = fixture.db = guardian_api.chatlog_db
            assert type(db) is PostgresChatLogDB and db.dsn == fixture.dsn
            assert db is projects.chatlog_db is chat.chatlog_db is dependencies.chatlog_db
            assert projects.require_api_key is chat.require_api_key is dependencies.require_account_session
            assert projects.get_request_user_scope is chat.get_request_user_scope is dependencies.get_account_user_scope
            assert dependencies._multi_user_mode_enabled() and dependencies._auth_mode() == "local"
            settings = get_settings()
            selector = getattr(settings, "CODEXIFY_INFERENCE_ZERO_PROFILE", None)
            if operation == "04B":
                assert selector is None
            else:
                assert selector == profile and not settings.generation_warmup_allowed
            routes = [(r.path, m, r.endpoint.__module__, r.endpoint.__name__)
                      for r in app.routes for m in sorted(getattr(r, "methods", []))
                      if r.path in {"/api/projects", "/api/projects/{project_id}", "/chat/threads",
                                    "/chat/threads/{thread_id}", "/api/chat/projects/{project_id}/history/search"}
                      or r.path.startswith("/api/memory-vault/items")]
            a.log("routes", mounted=routes, auth=dependencies._auth_mode(), selector=selector,
                  production_db=True, overrides=False)
            assert any(p == "/api/projects" and m == "GET" for p, m, *_ in routes)
            assert any(p == "/chat/threads" and m == "GET" for p, m, *_ in routes)
            a.phase = "startup"
            fixture.client = TestClient(app, raise_server_exceptions=False, follow_redirects=False)
            fixture.client.__enter__()
        try:
            state = app.state.supported_profile
            assert state["valid"] and state["name"] == PROFILE
            assert not guardian_api.ENABLE_CONNECTOR_WORKER
            assert dependencies.get_vector_store().store == "faiss"
            a.log("lifespan", status="started", elapsed=time.monotonic() - began, manifest=PROFILE,
                  valid=state["valid"], mounted=sorted(app.state.supported_profile_enabled_labels),
                  startup_futures=len(a.futures))
            with bounded(120):
                a.verify(cold=True)
                fixture.queue_state("after-startup")
                fixture.snapshot("after-startup")
                fixture.worker()
                fixture.settle("before-cases")
            a.phase = "synthetic-seed"
            with bounded(30):
                fixture.seed()
            workload(fixture)
        finally:
            a.phase = "shutdown"
            with bounded(120):
                fixture.client.__exit__(None, None, None)
                fixture.settle("post-shutdown")
                fixture.snapshot("post-shutdown")
                a.verify(cold=True)
                fixture.engine.dispose()
        # Swallowed failures still appear in the traces and attempt counters.
        for boundary in ("seed_global_system_docs", "ingest_builtin_help_document",
                         "retry_chatgpt_import_embeddings", "init_services"):
            event = next((e for e in a.events if e["event"] == "enter" and
                          e["entry"].endswith("." + boundary)), None)
            a.check("reached-" + boundary, event is not None)
        if "metadata" not in fixture.columns["chat_threads"]:
            a.missing.append("chat_threads.metadata for startup retry scan")
        result = verdict(profile, a.counts(), covered=not a.missing, pending=0,
                         missing=len(fixture.accepted - fixture.terminal.keys()), expired=False,
                         failures=len(a.failures))
        a.log("result", grade=result, assessment=operation == "04B", counts=a.counts(),
              failures=a.failures, missing=a.missing, terminal=fixture.terminal,
              pass_count=sum(e.get("passed", False) for e in a.events), elapsed=time.monotonic() - began)
        if operation != "04B" and result != "pass":
            raise SystemExit(2)
    except (Exception, Expired) as exc:
        a.log("unresolved", error=type(exc).__name__, counts=a.counts(),
              path=[(Path(frame.filename).name, frame.lineno, frame.name)
                    for frame in traceback.extract_tb(exc.__traceback__)[-14:]])
        raise SystemExit(1) from None
