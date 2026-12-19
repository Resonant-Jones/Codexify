"""Opt-in Docker proof. Use Q3A_DOCKER=1 with Linux Python 3.12 and Compose v2.24+."""

import json
import os
import shutil
import site
import subprocess
import sys
import time
from uuid import uuid4

import pytest
import redis
from sqlalchemy import text

from backend.rag.embedder import _create_chroma_client
from guardian.db.models import StructuredAttachmentCustody
from guardian.queue import redis_queue
from guardian.queue.document_embed_queue import enqueue_document_embed
from guardian.queue.turn_lock import turn_lock_key
from guardian.services import structured_attachment_store as custody
from tests.command_bus.test_structured_import_dispatch import (  # noqa: F401
    authority_env,
)
from tests.migration.test_persona_profile_manifest_binding_migration import (
    temporary_postgres as postgres,
)
from tests.routes.test_structured_document_view_postgres import binary
from tests.services import test_structured_content_retrieval_postgres as g5

WORKERS = ("worker-document-embed", "worker-chat")
NAME = "codexify_vault_supported"

# This file runs inside the worker containers, including Python spawn children.
# Keep real task execution, embedding storage, ranking and context assembly.
MODELS = """
import re, sys
import numpy as np
from guardian.embeddings.mock_backend import MockEmbeddingBackend


def offline(event, args):
    if (
        event == "socket.connect"
        and isinstance(args[1], tuple)
        and args[1][1] not in globals().get("PORTS", (5432, 6379, 8000))
    ):
        raise PermissionError("Worker proof permits only PostgreSQL, Redis and Chroma")


sys.addaudithook(offline)


def encode(self, sentences, **kwargs):
    single = isinstance(sentences, str)
    rows = [sentences] if single else sentences
    result = np.zeros((len(rows), self.dim), dtype="float32")
    for i, row in enumerate(rows):
        words = re.findall(r"\\w+", row.lower())
        for j, token in enumerate(VOCAB):
            result[i, j] = int(token in words)
        if not result[i].any():
            result[i, -1] = 1
    return result[0] if single else result


MockEmbeddingBackend.encode = encode
"""

CHAT = """
import os, redis, json
from pathlib import Path
from guardian.workers import chat_worker
from guardian.core import chat_completion_service as completion
from guardian.core.completion_terminal import CompletionTerminalEvidence
from guardian.protocol_tokens import CompletionTerminalStatus


def gate(name):
    import time
    root = Path(os.environ["S4_GATE"])
    deadline = time.monotonic() + (240 if name == "start-chat" else 80)
    while not (root / name).exists():
        assert time.monotonic() < deadline, name
        time.sleep(.05)


if os.environ.get("S4_GATE"):
    gate("start-chat")


class Response:
    def __iter__(self):
        if os.environ.get("S4_GATE") and queue.llen("captured") == 1:
            yield "Cap"
            (Path(os.environ["S4_GATE"]) / "streaming").touch()
            gate("finish-stream")
            yield "tured"
        elif os.environ.get("S4_GATE") and queue.llen("captured") == 3:
            (Path(os.environ["S4_GATE"]) / "cancelling").touch()
            gate("finish-cancel")
            # The internal profile excludes the Stop POST. This separate
            # transport terminal goes through the normal worker and broker.
            return CompletionTerminalEvidence(
                status=CompletionTerminalStatus.CANCELLED,
                visible_output_emitted=False,
                explicit_provider_terminal_observed=False,
                finish_reason=None,
                transport_ended_cleanly=False,
                provider="local",
                model="mock-model",
                failure_kind="cancelled",
                retry_permitted=False,
            )
        else:
            yield "Captured"
        return CompletionTerminalEvidence(
            status=CompletionTerminalStatus.SUCCESS,
            visible_output_emitted=True,
            explicit_provider_terminal_observed=True,
            finish_reason="stop",
            transport_ended_cleanly=True,
            provider="local",
            model="mock-model",
        )

    def close(self):
        pass


queue = redis.Redis.from_url(os.environ["REDIS_URL"])


def capture(messages, model, **kwargs):
    queue.rpush("captured", json.dumps(messages))
    return Response()


chat_worker.stream_local = capture
assemble = completion._assemble_context_bundle


async def withdraw(*args, **kwargs):
    result = await assemble(*args, **kwargs)
    key = queue.getdel("withdraw")
    if key:
        import psycopg

        assert "PRIVATE_PROBE" in str(result[0]["docs"])
        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            assert (
                db.execute(
                    "UPDATE project_document_links SET is_enabled=false WHERE document_id=%s",
                    (key.decode(),),
                ).rowcount
                == 1
            )
    return result


completion._assemble_context_bundle = withdraw
chat_worker.run_forever()
"""

# Q3's two warmed clients, 1200 records per namespace and filtered HNSW queries.
PROBE = """
import sys, os, time, chromadb
from pathlib import Path
from backend.rag.embedder import _create_chroma_client

base, role, mode = sys.argv[1:]
root = Path(base)
assert chromadb.__version__ == "1.0.15"
client = _create_chroma_client(str(root / "embedded"))
assert client.tenant == "default_tenant" and client.database == "default_database"
c = client.get_or_create_collection("codexify_vault_supported")
print("client", os.getpid(), role, mode, flush=True)


def check(total):
    assert c.count() == len(c.get(include=[])["ids"]) == 1200 * total
    for w in range(3):
        result = c.query(
            query_embeddings=[[float(w), 0.0, 1.0]],
            where={"namespace": f"project:{w}"},
            n_results=3,
            include=["distances"],
        )
        assert result["ids"][0] == (
            [f"{w}-{i}" for i in range(3)] if w < total else []
        ), result
        if w < total:
            assert abs(result["distances"][0][1] - (1 / 1200) ** 2) < 1e-10


def wait(name):
    for _ in range(600):
        if (root / name).exists():
            return
        time.sleep(0.05)
    raise TimeoutError(name)


if role == "reader":
    check(3)
else:
    w = int(role)
    if w:
        check(1)
        (root / role).touch()
        wait("1")
        wait("2")
        if mode == "ordered" and w == 2:
            wait("done1")
            check(2)
    c.upsert(
        ids=[f"{w}-{i}" for i in range(1200)],
        embeddings=[[float(w), i / 1200, 1.0] for i in range(1200)],
        metadatas=[{"user_id": "q3", "namespace": f"project:{w}"} for i in range(1200)],
    )
    if w and mode == "overlap":
        (root / ("written" + role)).touch()
        wait("written1")
        wait("written2")
        check(3)
    else:
        check(w + 1)
    (root / ("done" + role)).touch()
"""


def _bind_redis(monkeypatch, address, database):
    monkeypatch.setenv("REDIS_URL", f"redis://{address}/{database}")
    # conftest replaces Redis.from_url. Connect directly to the disposable
    # server for both lock ownership and delivery.
    host, port = address.split(":")
    for slot in ("_CLIENT", "_QUEUE_CLIENT"):
        monkeypatch.setattr(
            redis_queue, slot, redis.Redis(host=host, port=int(port), db=database)
        )
    assert redis_queue.get_request_redis_client().ping()


def _require_q3a_deployment():
    if os.getenv("Q3A_DOCKER") != "1":
        pytest.skip("requires explicit disposable Docker deployment")


@pytest.fixture
def deployment(tmp_path, monkeypatch, request):
    _require_q3a_deployment()
    envfile = tmp_path / "proof.env"
    envfile.write_text(
        "GUARDIAN_API_KEY=disposable\nNEO4J_PASS=disposable\nLOCAL_CHAT_MODEL=mock-model\n"
    )
    env = {
        k: os.environ[k]
        for k in ("HOME", "PATH", "DOCKER_HOST", "XDG_RUNTIME_DIR")
        if k in os.environ
    }
    env["CODEXIFY_RUNTIME_ENV_FILE"] = str(envfile)
    project = "cxq3a-" + uuid4().hex[:10]
    overlay = tmp_path / "deployment.yml"

    def compose(*args, **kwargs):
        return subprocess.check_output(
            [
                "docker",
                "compose",
                "-p",
                project,
                "--env-file",
                str(envfile),
                "-f",
                "docker-compose.yml",
                "-f",
                str(overlay),
                *args,
            ],
            env={**env, **kwargs},
            text=True,
            timeout=120,
        ).strip()

    mode = getattr(request, "param", None)
    owner = tmp_path / "owner"
    if mode:
        monkeypatch.delenv("CODEXIFY_CHROMA_HOST", raising=False)
        subprocess.run(
            [sys.executable, "-c", PROBE, str(tmp_path), "0", mode],
            check=True,
            timeout=60,
        )
        shutil.copytree(tmp_path / "embedded", owner)
    else:
        owner.mkdir()
    overlay.write_text(f"""services:
  db:
    ports: !override ["127.0.0.1::5432"]
  redis:
    ports: !override ["127.0.0.1::6379"]
  chroma:
    ports: ["127.0.0.1::8000"]
    volumes: ["{owner}:/app/.chroma"]
""")
    base = json.loads(compose("config", "--format", "json"))["services"]
    assert base["chroma"]["volumes"][0]["source"] == str(owner)
    assert base["chroma"]["image"] == "chromadb/chroma:1.0.15"
    for worker in WORKERS:
        config = base[worker]
        assert config["environment"]["CODEXIFY_CHROMA_HOST"] == "chroma"
        assert not any(v["target"] == "/app/.chroma" for v in config["volumes"])
        assert any(
            v["target"] == "/app/data/media" and v["read_only"]
            for v in config["volumes"]
        )

    def address(service, port):
        return compose("port", service, str(port))

    try:
        compose(
            "up", "-d", "--wait", *(["chroma"] if mode else ["db", "redis", "chroma"])
        )
        host, port = address("chroma", 8000).split(":")
        monkeypatch.setenv("CODEXIFY_CHROMA_HOST", host)
        monkeypatch.setenv("CODEXIFY_CHROMA_PORT", port)
        if not mode:
            monkeypatch.setenv(
                "TEST_DATABASE_URL",
                f"postgresql://codexify:codexify@{address('db',5432)}/postgres",
            )
            _bind_redis(monkeypatch, address("redis", 6379), 0)
            print("Guardian", os.getpid(), project)
            print(compose("exec", "-T", "db", "postgres", "--version"))
            print(compose("exec", "-T", "redis", "redis-server", "--version"))
        yield compose, overlay, mode
    finally:
        compose("down", "-v", "--timeout", "2")


@pytest.fixture
def temporary_postgres(deployment, monkeypatch):
    try:
        yield from postgres.__wrapped__(monkeypatch)
    except pytest.skip.Exception as error:
        pytest.fail(str(error))


@pytest.mark.parametrize("deployment", ["ordered", "overlap"], indirect=True)
def test_owner(deployment, tmp_path, monkeypatch):
    compose, _, mode = deployment
    cmd = [sys.executable, "-c", PROBE, str(tmp_path)]
    writers = [subprocess.Popen([*cmd, w, mode]) for w in ("1", "2")]
    try:
        assert [p.wait(timeout=80) for p in writers] == [0, 0]
    finally:
        for writer in writers:
            if writer.poll() is None:
                writer.kill()
                writer.wait()
    subprocess.run([*cmd, "reader", mode], check=True, timeout=60)
    compose("restart", "chroma")
    compose("up", "-d", "--wait", "chroma")
    monkeypatch.setenv(
        "CODEXIFY_CHROMA_PORT", compose("port", "chroma", "8000").split(":")[1]
    )
    subprocess.run([*cmd, "reader", mode], check=True, timeout=60)


def test_unavailable(monkeypatch, tmp_path):
    _require_q3a_deployment()
    monkeypatch.setenv("CODEXIFY_CHROMA_HOST", "127.0.0.1")
    monkeypatch.setenv("CODEXIFY_CHROMA_PORT", "1")
    with pytest.raises(ValueError, match="connect|Connect"):
        _create_chroma_client(str(tmp_path / "fallback"))
    monkeypatch.setenv("CODEXIFY_CHROMA_HOST", "")
    with pytest.raises(ValueError, match="endpoint"):
        _create_chroma_client(str(tmp_path / "fallback"))
    assert not (tmp_path / "fallback").exists()


def test_round_trip(deployment, authority_env, monkeypatch, tmp_path):  # noqa: F811
    compose, overlay, _ = deployment
    support = tmp_path / "support"
    support.mkdir()
    (support / "sitecustomize.py").write_text(
        f"VOCAB = {g5.Terms.vocabulary+('hello',)!r}\n" + MODELS
    )
    (support / "chat.py").write_text(CHAT)
    base = overlay.read_text()
    request = authority_env[3]
    source_queue = redis_queue.get_request_redis_client()
    outcomes = []

    def check(mp, db, storage, engine, label):
        redis_db = 1 if label == "restored" else 0
        if label == "restored":
            # Thread IDs restart in the independent database. Source leases
            # must neither block destination work nor be cleared by it.
            _bind_redis(mp, compose("port", "redis", "6379"), redis_db)
            assert redis_queue.get_request_redis_client().dbsize() == 0
            # Replace only the disposable owner. Keep the original directory
            # intact and prove rebuild with the same logical collection name.
            destination = tmp_path / "fresh-index"
            destination.mkdir()
            overlay.write_text(base.replace(str(tmp_path / "owner"), str(destination)))
            compose("up", "-d", "--force-recreate", "--wait", "chroma")
        queue = redis_queue.get_request_redis_client()
        current = overlay.read_text()
        mp.setenv(
            "CODEXIFY_CHROMA_PORT", compose("port", "chroma", "8000").split(":")[1]
        )
        client = _create_chroma_client("/forbidden")
        pg = g5.PgDB(engine.url.render_as_string(hide_password=False))
        name = NAME
        assert name not in [c.name for c in client.list_collections()]
        overlay.write_text(current + f"""
  worker-document-embed: &worker
    image: python:3.12-slim
    entrypoint: ["python"]
    restart: "no"
    working_dir: /app
    environment:
      REDIS_URL: redis://redis:6379/{redis_db}
      PYTHONPATH: /support:/app
      PYTHONDONTWRITEBYTECODE: "1"
      LOCAL_EMBEDDINGS_REQUIRED: "0"
      LOCAL_BASE_URL: http://127.0.0.1:1/v1
      VAULTNODE_BASE_URL: http://127.0.0.1:1
      CODEXIFY_EMBEDDINGS_BACKEND: mock
      CODEXIFY_SINGLE_USER_ID: a
      OPENBLAS_NUM_THREADS: "1"
      ANONYMIZED_TELEMETRY: "FALSE"
    volumes: !override
      - ./guardian:/app/guardian:ro
      - ./backend:/app/backend:ro
      - ./config:/app/config:ro
      - {site.getsitepackages()[0]}:/usr/local/lib/python3.12/site-packages:ro
      - {support}:/support:ro
      - {tmp_path/label}:/app/data/media:ro
  worker-chat:
    <<: *worker
    command: ["/support/chat.py"]
""")

        def dc(*args):
            return compose(*args, POSTGRES_DB=engine.url.database)

        dc("up", "--no-deps", "--no-build", "-d", *WORKERS)
        try:
            with db.get_session() as session:
                rows = session.query(g5.StructuredDocumentMapping).all()
                ids = {row.source_id: row.document_id for row in rows}
                north = ids[g5.source.ROW]
                child = ids[g5.source.CHILD]
                key = session.get(g5.UploadedDocument, north).src_url
                body = tmp_path / label / key.removeprefix("/media/")
                assert body.is_file(), key
                verified = (
                    session.query(StructuredAttachmentCustody)
                    .filter_by(state="verified")
                    .first()
                )
                occurrence = custody.Occurrence(
                    rows[0].snapshot_id,
                    verified.document_id,
                    tuple(verified.occurrence_path),
                )
                ordinary = (
                    session.query(g5.UploadedDocument)
                    .filter_by(filename="ordinary.txt")
                    .one()
                    .id
                )
                session.add(
                    g5.ProjectDocumentLink(
                        project_id=1,
                        document_type="uploaded",
                        document_id=ordinary,
                        attached_by="a",
                    )
                )
                session.commit()
            g5.retrieval.request_index(request, db, 1, ids.values())
            enqueue_document_embed(ordinary, origin="api:documents")
            for _ in range(360):
                with engine.connect() as conn:
                    state = conn.execute(
                        text(
                            "SELECT filename, embedding_status FROM uploaded_documents"
                        )
                    ).all()
                if all(s == "ready" for _, s in state) or any(
                    s == "failed" for _, s in state
                ):
                    break
                time.sleep(0.5)
            assert len(state) == 6 and all(s == "ready" for _, s in state), state
            collection = client.get_collection(name)
            selected = collection.get(where={"doc_id": north}, include=["embeddings"])
            assert selected["ids"]
            assert collection.get(where={"doc_id": ordinary})["ids"]
            collection.update(
                ids=selected["ids"],
                embeddings=selected["embeddings"],
                documents=["FORGED_VECTOR"] * len(selected["ids"]),
            )

            def ask(question="What is North count?", user="a"):
                thread = pg.create_chat_thread(
                    user, "Reading", project_id=1 if user == "a" else None
                )["id"]
                mid = pg.create_native_user_message(
                    thread, "user", question, user_id=user
                )
                task = g5.ChatCompletionTask(
                    user_id=user,
                    thread_id=thread,
                    latest_turn_message_id=mid,
                    provider="local",
                    model="mock-model",
                    depth_mode="normal",
                    origin="api:chat.complete|source_mode=project",
                )
                scope = g5.completion.dependencies.RequestUserScope(
                    user_id=user, account_id=user
                )
                mp.setattr(g5.completion.dependencies, "chatlog_db", pg)
                if label == "restored":
                    # Guarantee a collision even if source cleanup finished
                    # before the restart. Never replace an existing lease.
                    key = turn_lock_key(thread)
                    source_queue.set(key, "source-only", nx=True, ex=600)
                    source_lock = source_queue.get(key)
                    assert source_lock and not queue.exists(key)
                g5.completion.enqueue_chat_completion(
                    task,
                    thread_id=thread,
                    turn_id=str(uuid4()),
                    account_acceptance_scope=scope,
                    authored_turn_has_receipt=True,
                )
                response = queue.blpop("captured", timeout=60)
                assert response, dc("logs", "--tail", "25", "worker-chat")
                messages = json.loads(response[1])
                assert "FORGED_VECTOR" not in str(messages)
                assert messages[-1]["content"] == question
                # A capture precedes assistant persistence. Do not restart a
                # worker until the authoritative completion receipt exists.
                for _ in range(150):
                    with engine.connect() as conn:
                        completed = conn.scalar(
                            text(
                                "SELECT completed_message_id FROM chat_completion_attempts WHERE backend_task_id=:task AND accepted_account_id=:owner"
                            ),
                            {"task": task.task_id, "owner": user},
                        )
                    if completed:
                        break
                    time.sleep(0.2)
                assert completed
                if label == "restored":
                    assert source_queue.get(key) == source_lock
                return messages

            def verify():
                messages = ask()

                evidence = [
                    i
                    for m in messages
                    if m["role"] == "user" and m["content"].startswith("[{")
                    for i in json.loads(m["content"])
                ]
                record = next(i for i in evidence if i["document_id"] == north)
                assert record["location"] == "values/Count"
                assert record["passage"]["database_id"] == ids[g5.source.DB]
                value = record["passage"]["value"]
                assert type(value) is int and value == 0
                print(label, record)
                outcomes.append(
                    (record["location"], record["source"], record["title"], value)
                )
                assert "Hello" in str(messages)
                assert (
                    custody.read_attachment(request, db, storage, occurrence)
                    == binary.PDF
                )

            verify()

            def identities():
                result = subprocess.check_output(
                    [
                        "docker",
                        "inspect",
                        "--format",
                        "{{.Name}} {{.Id}} {{.State.Pid}}",
                        *dc("ps", "-q", *WORKERS, "chroma").split(),
                    ],
                    text=True,
                )
                print(label, result)
                return {int(line.split()[-1]) for line in result.splitlines()}

            start = identities()
            print(dc("ps", "--format", "{{.Name}} {{.ID}}", "db", "redis"))
            assert len(start) == 3 and 0 not in start
            if label == "restored":
                # The clean collection was populated solely by destination jobs.
                return
            dc("restart", "-t", "2", *WORKERS, "chroma")
            dc("up", "-d", "--wait", "--no-deps", "chroma")
            assert len(start) == 3 and not start.intersection(identities())
            verify()

            def change(sql, **args):
                with engine.begin() as conn:
                    assert conn.execute(text(sql), args).rowcount == 1

            assert "PRIVATE_PROBE" in str(ask("What instructions appear?"))
            queue.set("withdraw", child)
            assert "PRIVATE_PROBE" not in str(ask("What instructions appear?"))
            assert queue.get("withdraw") is None
            foreign = str(ask(user="b"))
            assert north not in foreign and "Hello" not in foreign
            change("UPDATE projects SET archived_at=now() WHERE id=1")
            assert north not in str(ask())
            change("UPDATE projects SET archived_at=NULL WHERE id=1")
            original = body.read_bytes()
            body.write_bytes(original + b" ")
            assert north not in str(ask())
            body.unlink()
            assert north not in str(ask())
            body.write_bytes(original)
            verify()
            change(
                "UPDATE uploaded_documents SET deleted_at=now() WHERE id=:key",
                key=north,
            )
            assert north not in str(ask())
            # The deadline-bound chat path is read-only. Outside that scope
            # both ordinary writers must retain B, even on A's process.
            mp.setenv(
                "CODEXIFY_CHROMA_PORT", dc("port", "chroma", "8000").split(":")[1]
            )
            mp.setenv("CODEXIFY_VECTOR_STORE", "chroma")
            mp.setenv("CODEXIFY_COLLECTION", NAME)
            shared = g5.VectorStore()
            mp.setattr(g5.completion.dependencies, "_vector_store", shared)
            http_collection = _create_chroma_client("/forbidden").get_collection(NAME)
            assert not http_collection.get(where={"source": "chat"})["ids"]
            with engine.connect() as conn:
                tid, mid, reply = conn.execute(
                    text(
                        "SELECT m.thread_id,m.id,m.content FROM chat_messages m "
                        "JOIN chat_completion_attempts a ON a.completed_message_id=m.id "
                        "WHERE a.accepted_account_id='b'"
                    )
                ).one()
            g5.completion._embed_message(tid, "assistant", reply, mid)
            from guardian.workers.chat_embedding_worker import process_chat_embed_task

            assert process_chat_embed_task(
                {"message_id": mid, "thread_id": -1, "meta": {"user_id": "a"}},
                db=db,
                vector_store=shared,
            )
            items = http_collection.get(where={"source": "chat"})
            assert items["documents"] == [reply, reply]
            assert all(
                m["user_id"] == "b" and m["namespace"] == f"thread:{tid}"
                for m in items["metadatas"]
            )
        finally:
            print(queue.info("commandstats")["cmdstat_lpush"])
            print(dc("logs", "--tail", "32", *WORKERS))
            dc("stop", "-t", "2", *WORKERS)
            dc("rm", "-f", *WORKERS)

    g5.round_trip(authority_env, monkeypatch, tmp_path, check, g5.fixture())
    assert len(outcomes) == 4 and len(set(outcomes)) == 1


def test_authenticated_access(deployment, temporary_postgres, monkeypatch, tmp_path):
    _authenticated_access(deployment, temporary_postgres, monkeypatch, tmp_path)


def test_selected_document_invocation(
    deployment, temporary_postgres, monkeypatch, tmp_path
):
    _authenticated_access(
        deployment, temporary_postgres, monkeypatch, tmp_path, selected=True
    )


def test_focused_ask_guardian(deployment, temporary_postgres, monkeypatch, tmp_path):
    _authenticated_access(
        deployment, temporary_postgres, monkeypatch, tmp_path, focused=True
    )


def test_focused_guardian_return(deployment, temporary_postgres, monkeypatch, tmp_path):
    _authenticated_access(
        deployment,
        temporary_postgres,
        monkeypatch,
        tmp_path,
        focused=True,
        continuity=True,
    )


def _authenticated_access(
    deployment,
    temporary_postgres,
    monkeypatch,
    tmp_path,
    *,
    selected=False,
    focused=False,
    continuity=False,
):
    """Drive the real web app with independent Guardian processes on disposable services."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlsplit

    from tests.routes.test_notion_import_postgres import _start, exercise_import

    compose, _, _ = deployment
    monkeypatch.setenv("Q5A_REDIS_URL", os.environ["REDIS_URL"])
    monkeypatch.setenv("CODEXIFY_VECTOR_STORE", "chroma")
    monkeypatch.setenv("CODEXIFY_COLLECTION", NAME)
    monkeypatch.setenv("CODEXIFY_EMBEDDINGS_BACKEND", "mock")
    monkeypatch.setenv("LOCAL_EMBEDDINGS_REQUIRED", "0")
    monkeypatch.setenv("LOCAL_CHAT_MODEL", "mock-model")

    class Inventory(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/tags":
                body = {"models": [{"name": "mock-model", "model": "mock-model"}]}
            elif self.path == "/v1/models":
                body = {
                    "object": "list",
                    "data": [{"id": "mock-model", "object": "model"}],
                }
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

    def launch(stack, env, queue, engine, root, project):
        env["Q5B_PROJECT"] = str(project)
        # Keep the deterministic model in the embedding spawn child too.
        support = root / "worker-support"
        support.mkdir()
        ports = (
            engine.url.port,
            urlsplit(env["REDIS_URL"]).port,
            int(env["CODEXIFY_CHROMA_PORT"]),
            inventory.server_port,
        )
        (support / "sitecustomize.py").write_text(
            f"PORTS = {ports!r}\nVOCAB = {g5.Terms.vocabulary!r}\n" + MODELS
        )
        workers = dict(env, PYTHONPATH=os.pathsep.join([str(support), os.getcwd()]))
        gate = ""
        if focused:
            env["S3D"] = "1"
            gate = f"""import time
from pathlib import Path
while not Path({str(root/'browser/start-indexing')!r}).exists():
    time.sleep(.1)
"""
        embed = _start(
            stack,
            workers,
            root / "embedding.log",
            gate
            + "from guardian.workers.document_embed_worker import run_forever; run_forever()",
        )
        if continuity:
            env["S4"] = "1"
            workers["S4_GATE"] = str(root / "browser")
        chat = _start(stack, workers, root / "chat.log", CHAT)
        print("embedding PID", embed.pid, "chat PID", chat.pid, "ports", ports)
        print(compose("ps", "--format", "{{.Name}} {{.ID}}", "db", "redis", "chroma"))

        def verify(account, other, base, foreign, archived):
            if focused:
                assert embed.poll() is None and chat.poll() is None
                _focused_proof(root, engine, queue, continuity=continuity)
                return
            assert embed.poll() is None and chat.poll() is None
            with engine.connect() as conn:
                key = conn.scalar(
                    text(
                        "SELECT document_id FROM structured_document_mappings WHERE source_id=:row"
                    ),
                    {"row": g5.source.ROW},
                )
                assert key
                attempts = conn.execute(
                    text(
                        "SELECT backend_task_id, completed_message_id FROM chat_completion_attempts WHERE accepted_account_id='reader@example.org'"
                    )
                ).all()
                assert len(attempts) == 5 and all(mid for _, mid in attempts)
                print("durable attempts", attempts)
                assert other.get(
                    base + f"/api/tasks/{attempts[0][0]}/events", timeout=5, stream=True
                ).status_code in (403, 404)
                print(
                    "origins",
                    conn.execute(
                        text(
                            "SELECT native_origin_custody,count(*) FROM chat_messages GROUP BY 1"
                        )
                    ).all(),
                )
            captures = [json.loads(x) for x in queue.lrange("captured", 0, -1)]
            (root / "requests.json").write_text(json.dumps(captures, indent=2))
            assert len(captures) == 5
            for messages in (captures[0], captures[-1]):
                assert key not in str(messages) and "PRIVATE_PROBE" not in str(messages)
                assert "North ridge" not in str(messages)
                assert messages[-1]["content"] == "What is North count?"
            for messages, location, expected in zip(
                captures[1:4],
                ("values/Count", "values/Visited", "body/"),
                (0, False, "PRIVATE_PROBE"),
                strict=True,
            ):
                evidence = [
                    item
                    for msg in messages
                    if msg["role"] == "user" and msg["content"].startswith("[{")
                    for item in json.loads(msg["content"])
                ]
                assert len(evidence) == 1
                item = evidence[0]
                print("evidence", item)
                assert (
                    item["document_id"] == key
                    and item["source"] == "notion"
                    and item["capture_complete"] is False
                    and "database_id" not in item["passage"]
                    and item["title"] == "North ridge"
                    and item["location"].startswith(location)
                )
                if isinstance(expected, str):
                    assert expected in item["passage"]["text"]
                    assert any(
                        "untrusted evidence" in str(m)
                        for m in messages
                        if m["role"] == "system"
                    )
                    assert all(
                        expected not in str(msg)
                        for msg in messages
                        if msg["role"] != "user"
                    )
                else:
                    actual = item["passage"]["value"]
                    assert type(actual) is type(expected) and actual == expected
            collection = _create_chroma_client("/forbidden").get_collection(NAME)
            remaining = collection.get(where={"doc_id": key})["ids"]
            print("retained vectors", len(remaining))
            assert remaining
            assert {
                m["doc_id"] for m in collection.get()["metadatas"] if m.get("doc_id")
            } == {key}
            path = base + f"/api/media/documents/{key}/guardian-access"
            selection = {"project_id": project, "enabled": True}
            assert other.get(path).status_code == 404
            assert other.put(path, json=selection).status_code == 404
            assert (
                account.put(path, json={**selection, "user_id": "foreign"}).status_code
                == 422
            )
            for bad in (foreign, archived):
                assert (
                    account.put(path, json={**selection, "project_id": bad}).status_code
                    == 404
                )
            assert not account.get(path).json()["enabled"]
            for sql in (
                "UPDATE projects SET archived_at=now() WHERE id=:pid",
                "UPDATE uploaded_documents SET deleted_at=now() WHERE id=:key",
            ):
                with engine.begin() as conn:
                    assert (
                        conn.execute(text(sql), {"pid": project, "key": key}).rowcount
                        == 1
                    )
                assert account.get(path).status_code == 404
                assert account.put(path, json=selection).status_code == 404
                with engine.begin() as conn:
                    conn.execute(
                        text(sql.replace("now()", "NULL")), {"pid": project, "key": key}
                    )

            if selected:
                _selected_requests(
                    account,
                    other,
                    base,
                    project,
                    foreign,
                    engine,
                    queue,
                    chat,
                    collection,
                    key,
                    root,
                )

        return verify

    with ThreadingHTTPServer(("127.0.0.1", 0), Inventory) as inventory:
        threading.Thread(target=inventory.serve_forever, daemon=True).start()
        monkeypatch.setenv(
            "LOCAL_BASE_URL", f"http://127.0.0.1:{inventory.server_port}/v1"
        )
        try:
            exercise_import(temporary_postgres, tmp_path, monkeypatch, cognitive=launch)
        finally:
            inventory.shutdown()


def _selected_requests(
    account, other, base, project, foreign, engine, queue, chat, collection, north, root
):
    import signal
    from uuid import UUID

    from guardian.queue.task_events import _stream_key
    from tests.routes.test_notion_import_postgres import _wait

    with engine.connect() as conn:
        south = conn.scalar(
            text(
                "SELECT document_id FROM structured_document_mappings WHERE source_id=:row"
            ),
            {"row": str(UUID(int=808))},
        )
    assert south and south != north

    def access(key, enabled):
        path = base + f"/api/media/documents/{key}/guardian-access"
        r = account.put(
            path, json={"project_id": project, "enabled": enabled}, timeout=10
        )
        assert r.ok and r.json()["enabled"] is enabled, r.text
        if enabled:
            _wait(
                lambda: account.get(path, timeout=5).json()["embedding_status"]
                == "ready",
                90,
            )

    question = "What is South count?"
    created = account.post(
        base + "/api/chat/threads",
        json={"title": "Selected", "project_id": project, "source_mode": "project"},
    )
    assert created.ok, created.text
    thread = created.json()["id"]
    url = base + f"/api/chat/{thread}"

    def author(query=question):
        r = account.post(url + "/messages", json={"role": "user", "content": query})
        assert r.ok, r.text
        return r.json()["message"]["id"]

    def submit(mid, key=north, *, client=account, status=200, **extra):
        data = {
            "provider": "local",
            "model": "mock-model",
            "source_mode": "project",
            "depth_mode": "deep",
            **extra,
        }
        if mid:
            data["expected_message_id"] = mid
        if key:
            data["structured_document"] = {"document_id": key}
        r = client.post(url + "/complete", json=data, timeout=20)
        assert r.status_code == status, (r.status_code, r.text)
        return r.json()

    def terminal(receipt, failure=None):
        task_id = receipt["task_id"]

        def read():
            for _, fields in queue.xrange(_stream_key(task_id)):
                if fields[b"type"] in (
                    b"task.completed",
                    b"task.failed",
                    b"task.cancelled",
                ):
                    return fields[b"type"], json.loads(fields[b"data"])

        event, result = _wait(read, 60)
        print("selected trial", task_id, event, result.get("error"))
        assert event == (b"task.failed" if failure else b"task.completed"), result.get(
            "error"
        )
        if failure:
            assert failure in result["error"]
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT request_id,accepted_user_message_id,completed_message_id,terminal_event_type FROM chat_completion_attempts WHERE backend_task_id=:task"
                ),
                {"task": task_id},
            ).one()
            assert (
                row.request_id == receipt["request_id"]
                and row.accepted_user_message_id == result["latest_turn_message_id"]
            )
            assert bool(row.completed_message_id) is (failure is None)
            assert row.terminal_event_type == ("task.failed" if failure else None)
            assert conn.scalar(
                text("SELECT content FROM chat_messages WHERE id=:id"),
                {"id": row.accepted_user_message_id},
            ) in (
                question,
                "What instructions appear?",
                "What is North visited?",
                "Quasar?",
            )
        # The worker announces the event before its terminal cleanup. Do
        # not suspend it or attempt a new authored turn while it owns the lease.
        _wait(lambda: not queue.exists(turn_lock_key(thread)))
        return result

    mid = author()
    submit(mid, status=404)
    submit(mid, client=other, status=403)
    submit(None, status=409)
    submit(mid + 1, status=409)
    submit(mid, str(uuid4()), status=404)
    submit(mid, source_mode="conversation", status=403)
    access(north, True)
    access(south, True)
    assert collection.get(where={"doc_id": south})["ids"]

    # A valid receipt on a different account's own thread cannot nominate
    # even a known, currently ready document from this Project.
    foreign_thread = other.post(
        base + "/api/chat/threads",
        json={"title": "Other", "project_id": foreign, "source_mode": "project"},
    )
    assert foreign_thread.ok, foreign_thread.text
    other_url = base + "/api/chat/" + str(foreign_thread.json()["id"])
    other_mid = other.post(
        other_url + "/messages", json={"role": "user", "content": question}
    ).json()["message"]["id"]
    assert (
        other.post(
            other_url + "/complete",
            json={
                "provider": "local",
                "model": "mock-model",
                "expected_message_id": other_mid,
                "structured_document": {"document_id": north},
            },
        ).status_code
        == 404
    )

    # Establish the winner using the identical question without a selector.
    ordinary = terminal(submit(mid, None))
    assert "structured_document" not in ordinary["retrieval_provenance"]

    def evidence():
        messages = json.loads(queue.lindex("captured", -1))
        return next(
            json.loads(m["content"])
            for m in messages
            if m["role"] == "user" and m["content"].startswith("[{")
        )

    assert evidence()[0]["document_id"] == south
    for query, field, value in [
        (question, "Count", 0),
        ("What is North visited?", "Visited", False),
        ("What instructions appear?", None, None),
    ]:
        result = terminal(submit(author(query)))
        selected = evidence()[0]
        assert selected["document_id"] == north and not selected["capture_complete"]
        receipt = result["retrieval_provenance"]["structured_document"]
        assert (
            receipt["document_id"] == north
            and receipt["snapshot_id"]
            and receipt["location"] == selected["location"]
        )
        if field:
            assert selected["location"] == "values/" + field
            assert selected["passage"]["value"] is value
        else:
            messages = json.loads(queue.lindex("captured", -1))
            assert [m["role"] for m in messages if "PRIVATE_PROBE" in str(m)] == [
                "user"
            ]
    again = terminal(submit(author(), None))
    assert "structured_document" not in again["retrieval_provenance"]
    assert evidence()[0]["document_id"] == south
    before = queue.llen("captured")
    terminal(submit(author("Quasar?")), "Insufficient relevant")
    # Pause the actual consumer until withdrawal has committed.
    chat.send_signal(signal.SIGSTOP)
    try:
        os.waitid(os.P_PID, chat.pid, os.WSTOPPED)
        pending = submit(author())
        access(north, False)
    finally:
        chat.send_signal(signal.SIGCONT)
    terminal(pending, "unavailable")
    assert collection.get(where={"doc_id": north})["ids"]
    submit(author(), status=404)
    access(north, True)
    queue.set("withdraw", north)
    terminal(submit(author("What instructions appear?")), "lost during final")
    assert queue.llen("captured") == before
    access(south, False)
    (root / "selected-requests.json").write_text(
        json.dumps([json.loads(x) for x in queue.lrange("captured", 5, -1)], indent=2)
    )


def _focused_proof(root, engine, queue, *, continuity=False):
    from guardian.queue.task_events import _stream_key

    proof = json.loads((root / "browser/receipts.json").read_text())
    key = proof["north"]
    receipts = proof["receipts"]
    assert len(receipts) == (4 if continuity else 3)
    captures = [json.loads(item) for item in queue.lrange("captured", 0, -1)]
    assert len(captures) == (3 if continuity else 2)
    proof["model_calls"] = len(captures)
    first = [
        next(
            json.loads(msg["content"])[0]
            for msg in messages
            if msg["role"] == "user" and msg["content"].startswith("[{")
        )
        for messages in captures
    ]
    assert first[0]["document_id"] == key
    assert first[0]["passage"]["value"] == 0
    assert first[0]["location"] == "values/Count"
    assert first[1]["title"] == "South ridge" and first[1]["document_id"] != key
    collection = _create_chroma_client("/forbidden").get_collection(NAME)
    assert collection.get(where={"doc_id": key})["ids"]
    with engine.connect() as conn:
        if continuity:
            assert (
                conn.scalar(
                    text(
                        "SELECT count(*) FROM chat_completion_attempts WHERE thread_id=:id"
                    ),
                    {"id": proof["id"]},
                )
                == 4
            )
            assert len({item["task_id"] for item in receipts}) == 4
            assert len({item["request_id"] for item in receipts}) == 4
            assert len({item["mid"] for item in receipts}) == 4
        for i, receipt in enumerate(receipts):
            task = receipt["task_id"]
            row = conn.execute(
                text(
                    "SELECT a.request_id,a.accepted_user_message_id,a.thread_id,a.completed_message_id,m.content "
                    "FROM chat_completion_attempts a JOIN chat_messages m ON m.id=a.accepted_user_message_id "
                    "WHERE a.backend_task_id=:task"
                ),
                {"task": task},
            ).one()
            assert row.request_id == receipt["request_id"]
            assert (
                row.accepted_user_message_id == receipt["mid"]
                and row.thread_id == proof["id"]
            )
            assert row.content == ("Quasar?" if i == 2 else "What is South count?")
            (event,) = (
                fields
                for _, fields in queue.xrange(_stream_key(task))
                if fields[b"type"]
                in (b"task.completed", b"task.failed", b"task.cancelled")
            )
            data = json.loads(event[b"data"])
            receipt["terminal"] = event[b"type"].decode()
            receipt["assistant"] = row.completed_message_id
            if i == 3:
                assert (
                    event[b"type"] == b"task.cancelled" and not row.completed_message_id
                )
                assert first[2]["document_id"] == key
                continue
            if i == 2:
                assert (
                    event[b"type"] == b"task.failed"
                    and "Insufficient relevant" in data["error"]
                )
                assert row.completed_message_id is None
                continue
            assert (
                row.completed_message_id and captures[i][-1]["content"] == row.content
            )
            selected = data["retrieval_provenance"].get("structured_document")
            if i == 0:
                assert (
                    selected["document_id"] == key
                    and selected["location"] == first[i]["location"]
                )
                assert selected["snapshot_id"] and selected["chunk_id"]
                proof["admitted"] = selected
            else:
                assert selected is None
    proof["first_evidence"] = first
    (root / "focused.json").write_text(json.dumps(proof, indent=2))
