"""06B. Real Project routers, signed sessions, PostgreSQL, Redis and Web clients.

Run only in a disposable loopback CX-DET fixture with an isolated Web snapshot.
The browser driver can request independent readback and one session revocation.
It never receives database or server credentials.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import psycopg
import uvicorn
from fastapi import FastAPI
from redis import Redis
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url


def require_fixture():
    marker = os.environ["CXDET_RUN_ID"]
    url = make_url(os.environ["DATABASE_URL"])
    redis = urlparse(os.environ["REDIS_URL"])
    if not (
        __debug__ and re.fullmatch("[0-9a-f]{12}", marker)
        and url.host == redis.hostname == "127.0.0.1"
        and url.database == "cxdet_" + marker and url.username == "cxdet"
        and not url.query and url.port and redis.port
        and redis.scheme == "redis" and redis.path == "/0" and not redis.query
        and os.environ.get("CODEXIFY_DISABLE_DOTENV") == "1"
    ):
        raise RuntimeError("requires isolated disposable PostgreSQL and Redis")
    return url


def observe(dsn):
    with psycopg.connect(dsn) as connection:
        connection.execute("SET TRANSACTION READ ONLY")
        return [
            dict(id=key, owner=owner, name=name, revision=stamp.isoformat(), xmin=xmin)
            for key, owner, name, stamp, xmin in connection.execute(
                "SELECT id,user_id,name,updated_at,xmin::text FROM projects ORDER BY id"
            )
        ]


def run_clients(app, dsn, sessions, tokens):
    root = Path(os.environ["CXDET_WEB_ROOT"]).resolve(strict=True)
    script = Path("frontend/src/e2e/cxDetProjectObservation.mjs")
    assert (root / script).read_bytes() == script.read_bytes()
    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=0, access_log=False, log_level="warning",
        proxy_headers=False, lifespan="off", loop="asyncio",
    ))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            end = time.monotonic() + 10
            while not server.started:
                assert thread.is_alive() and time.monotonic() < end
                time.sleep(0.01)
            env = {key: os.environ[key] for key in ("PATH", "HOME", "TMPDIR", "TZ")}
            env["VITE_PROXY_TARGET"] = f"http://127.0.0.1:{sock.getsockname()[1]}"
            with subprocess.Popen(
                ["node", str(script)], cwd=root, env=env, text=True,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            ) as proc:
                timeout = threading.Timer(150, proc.kill)
                timeout.start()
                revoked = False
                try:
                    def reply(data):
                        print(json.dumps(data), file=proc.stdin, flush=True)

                    reply(tokens)
                    for line in proc.stdout:
                        if line.strip() == "@sql":
                            rows = observe(dsn)
                            print("commit readback", time.monotonic_ns(), rows, flush=True)
                            reply(rows)
                        elif line.strip() == "@revoke":
                            assert not revoked
                            sessions.revoke(tokens["A2"])
                            assert sessions.verify(tokens["A2"]) is None
                            revoked = True
                            print("revoked A2", time.monotonic_ns(), flush=True)
                            reply(True)
                        else:
                            print(line.rstrip(), flush=True)
                    assert proc.wait(timeout=5) == 0 and revoked
                finally:
                    timeout.cancel()
                    if proc.poll() is None:
                        proc.kill()
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive()


def main():
    url = require_fixture()
    os.environ.update(
        CODEXIFY_MULTI_USER_ENABLED="true", GUARDIAN_AUTH_MODE="local",
        GUARDIAN_API_KEY=secrets.token_hex(32), GUARDIAN_SESSION_SECRET=secrets.token_hex(32),
    )
    from guardian.core import auth, dependencies
    from guardian.core.chatlog_postgres import PostgresChatLogDB
    from guardian.core.session_store import get_session_store
    from guardian.db.models import Base, Project, User
    from guardian.routes import projects

    assert dependencies._multi_user_mode_enabled() and dependencies._auth_mode() == "local"
    assert projects.require_api_key is dependencies.require_account_session
    assert projects.get_request_user_scope is dependencies.get_account_user_scope
    dsn = os.environ["DATABASE_URL"]
    engine = create_engine(url.set(drivername="postgresql+psycopg"))
    with engine.begin() as connection:
        assert connection.exec_driver_sql(
            "SELECT current_database(),current_user,to_regclass('projects'),to_regclass('users')"
        ).one() == (url.database, "cxdet", None, None)
        Base.metadata.create_all(connection, tables=[User.__table__, Project.__table__])
        connection.execute(User.__table__.insert(), [
            dict(id=u, username=u, password_hash="unused") for u in ("a", "b")
        ])
        connection.execute(Project.__table__.insert(), [
            dict(id=1, user_id="a", name="Copper draft"),
            dict(id=2, user_id="b", name="Indigo private"),
        ])
    engine.dispose()
    db = PostgresChatLogDB(dsn)
    projects.chatlog_db = db
    sessions = get_session_store()
    client = sessions._client()
    assert isinstance(client, Redis) and client.ping()
    assert client.connection_pool.connection_kwargs["port"] == urlparse(os.environ["REDIS_URL"]).port
    tokens = {}
    for label, account in (("A1", "a"), ("A2", "a"), ("B", "b"), ("B2", "b")):
        token, _ = auth.issue_session_token(account, ttl_seconds=300, purpose=auth.ACCOUNT_SESSION_PURPOSE)
        assert auth.verify_session_token_for_purpose(token, auth.ACCOUNT_SESSION_PURPOSE)
        sessions.store(token, account, 300)
        assert sessions.verify(token) == account
        tokens[label] = token
    assert len(set(tokens.values())) == 4
    app = FastAPI()
    app.include_router(projects.router)
    app.include_router(projects.api_router)
    assert not app.dependency_overrides
    outcomes = []

    @app.middleware("http")
    async def receipt(request, call_next):
        assert not any(k in request.headers for k in ("x-user-id", "x-api-key", "x-guardian-key"))
        label = next(k for k, token in tokens.items()
                     if request.headers.get("authorization") == f"Bearer {token}")
        start = time.monotonic_ns()
        response = await call_next(request)
        end = time.monotonic_ns()
        outcomes.append((label, request.method, response.status_code))
        print("server", label, request.method, request.url.path, response.status_code,
              start, end, flush=True)
        return response

    try:
        run_clients(app, dsn, sessions, tokens)
        assert all((k, "GET", 200) in outcomes for k in tokens)
        assert any(("A2", "GET", code) in outcomes for code in (401, 403))
        assert ("B", "PATCH", 403) in outcomes and ("A2", "PATCH", 409) in outcomes
        assert outcomes.count(("A1", "PATCH", 200)) == 3
        assert sum(method == "PATCH" for _, method, _ in outcomes) == 5
        print("PASS 06B server receipts", len(outcomes), "publication unclaimed")
    finally:
        for token in tokens.values():
            sessions.revoke(token)
        db._sa_engine.dispose()


if __name__ == "__main__":
    main()
