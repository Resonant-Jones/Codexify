"""04A test-only guard. Install before importing any Codexify module.

Standalone only. A blocked entry is evidence of an attempt even when the caller
catches the exception. No census of a running deployment is implied.
"""
from __future__ import annotations

import contextlib
import functools
import hashlib
import importlib
import importlib.abc
import importlib.machinery
import importlib.metadata
import json
import logging
import os
from pathlib import Path
import signal
import socket
import sys
import threading
import time
from collections import Counter

AI = "guardian.core.ai_router"
VECTORS = "backend.rag.embedder"
QUEUE = "guardian.queue.redis_queue"
WORKER = "guardian.workers.warmup_worker"
API = "guardian.guardian_api"
DEPENDENCIES = "guardian.core.dependencies"
BLOCK = {
    AI: {
        "generation": "chat_with_ai call_local stream_local call_groq call_openai "
                      "call_deepseek call_alibaba call_minimax _call_openai_compatible_chat",
        "inventory": "discover_local_model_inventory",
    },
    VECTORS: {
        "embedding": "LocalSemanticEmbedder.embed_and_index LocalSemanticEmbedder.embed "
                     "LocalSemanticEmbedder.embed_texts LocalSemanticEmbedder._embed_np "
                     "Embedder.embed_documents",
        "model": "LocalSemanticEmbedder._init_sentence_transformer "
                 "LocalSemanticEmbedder._load_sentence_transformer",
        "acquisition": "LocalSemanticEmbedder._attempt_local_model_autodownload "
                       "LocalSemanticEmbedder._recover_local_model_once",
    },
    "guardian.embedding_engine": {
        "embedding": "get_embedding _bge_embedding",
        "model": "_get_bge_model",
    },
    "guardian.embeddings.mock_backend": {"embedding": "MockEmbeddingBackend.encode"},
    "guardian.vector.accepted_deadline": {
        "model": "initialize_accepted_vector", "embedding": "search_accepted_vector",
    },
}
# Hook optional libraries only if present. Stop before SDK transport or ML code.
OPTIONAL = {
    "openai.resources.chat.completions.completions": {
        "generation": "Completions.create AsyncCompletions.create",
    },
    "groq.resources.chat.completions": {"generation": "Completions.create AsyncCompletions.create"},
    "huggingface_hub.file_download": {"acquisition": "hf_hub_download"},
    "sentence_transformers.SentenceTransformer": {
        "model": "SentenceTransformer.__init__", "embedding": "SentenceTransformer.encode",
    },
    "sentence_transformers.cross_encoder.CrossEncoder": {"rerank": "CrossEncoder.predict"},
    "transformers.pipelines.base": {"other_ml": "Pipeline.__call__"},
}
TRACE = {
    "guardian.core.db": "load_guardian_db_from_env verify_schema_consistency",
    "guardian.core.pgdb": "PgDB.list_projects PgDB.list_chat_threads PgDB.get_chat_thread PgDB.update_project",
    DEPENDENCIES: "init_database init_services get_account_user_scope get_request_user_scope",
    "guardian.vector.store": "VectorStore.add_texts VectorStore.health VectorStore.search",
    VECTORS: "LocalSemanticEmbedder._init_embedding_model",
    "guardian.runtime.ingest.seed_pipeline": "seed_global_system_docs",
    "guardian.services.builtin_help_ingest": "ingest_builtin_help_document",
    "backend.rag.chatgpt_migration": "retry_chatgpt_import_embeddings",
    API: "_schedule_background_startup_task _run_chatgpt_import_startup_sweep _run_builtin_help_startup_ingest",
    QUEUE: "enqueue dequeue enqueue_chat_embed enqueue_chat_import_embed cancel is_cancelled clear_cancelled",
    "guardian.queue.task_events": "publish",
    WORKER: "_run_task _warm_model",
}
CLASSES = ("generation", "embedding", "rerank", "other_ml", "model", "acquisition",
           "process", "transport", "inventory")


class Intercepted(RuntimeError):
    pass


class Expired(BaseException):
    pass


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@contextlib.contextmanager
def bounded(seconds):
    def expired(*_):
        raise Expired("deadline")

    previous = signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def verdict(profile, counts, *, covered, pending, missing, expired, failures):
    if counts.get("generation") or (profile == "IZ-B" and any(
        counts.get(k) for k in ("embedding", "rerank", "other_ml", "model")
    )):
        return "failed"
    if expired or pending or missing or not covered or any(counts.values()):
        return "unknown"
    return "failed" if failures else "pass"


class Loader(importlib.abc.Loader):
    def __init__(self, original, audit):
        self.original, self.audit = original, audit

    def create_module(self, spec):
        return self.original.create_module(spec)

    def exec_module(self, module):
        self.original.exec_module(module)
        self.audit.bind(module)


class Audit(importlib.abc.MetaPathFinder):
    def __init__(self, profile, operation):
        self.profile, self.operation = profile, operation
        self.phase, self.task = "cold-import", None
        self.lock = threading.RLock()
        self.sequence = 0
        self.attempts = Counter()
        self.entries = Counter()
        self.guards = {}
        self.traces = {}
        self.events = []
        self.futures = []
        self.scopes = {}
        self.missing = []
        self.failures = []
        self.ports = {int(p) for p in os.environ["SYNTHETIC_PORTS"].split(",")}
        assert len(self.ports) == 2 and __debug__
        assert not any(k.split(".")[0] in {"guardian", "backend"} for k in sys.modules)
        self.root = Path.cwd().resolve()
        self.work = Path(os.environ["STORAGE_BASE_PATH"]).resolve().parent
        self.run = os.environ["CXDET_RUN_ID"]
        logging.disable(logging.CRITICAL)
        sys.meta_path.insert(0, self)
        self.protect_io()
        self.log("admission", root=str(self.root), overlay=str(Path(__file__).parent),
                 pid=os.getpid(), python=sys.version.split()[0], run=self.run,
                 tests={p.name: digest(p) for p in Path(__file__).parent.glob("cx_det_*.py")})

    def log(self, event, **facts):
        with self.lock:
            self.sequence += 1
            row = dict(seq=self.sequence, ns=time.monotonic_ns(), profile=self.profile,
                       operation=self.operation, phase=self.phase, task=self.task, event=event, **facts)
            self.events.append(row)
            print(json.dumps(row, sort_keys=True, default=str), flush=True)

    def check(self, label, ok, **facts):
        if not ok:
            self.failures.append(label)
        self.log("check", test=label, passed=bool(ok), **facts)
        return bool(ok)

    def deny(self, kind, name):
        with self.lock:
            self.attempts[kind] += 1
            self.entries[name] += 1
            self.log("intercepted", kind=kind, entry=name,
                     ordinal=self.entries[name], outcome="denied-before-execution")
        raise Intercepted(kind)

    def protect_io(self):
        def guarded(fn, idx):
            @functools.wraps(fn)
            def call(*args, **kwargs):
                target = args[:2] if idx is None else args[idx]
                if not isinstance(target, tuple) or len(target) < 2 or (
                    target[0] not in ("127.0.0.1", "::1", "localhost") or target[1] not in self.ports
                ):
                    self.deny("transport", "socket." + fn.__name__)
                return fn(*args, **kwargs)
            return call

        socket.getaddrinfo = guarded(socket.getaddrinfo, None)
        for name in ("connect", "connect_ex", "sendto"):
            setattr(socket.socket, name, guarded(getattr(socket.socket, name), -1))

        def guard(event, args):
            if event in {"subprocess.Popen", "os.exec", "os.system", "os.fork", "os.posix_spawn"}:
                self.deny("process", event)
            if event in {"open", "os.mkdir", "os.remove", "os.rename"}:
                if event == "open" and not (args[2] & (
                    os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
                )):
                    return
                if isinstance(args[0], (str, bytes)):
                    path = Path(os.fsdecode(args[0])).resolve()
                    if path != Path(os.devnull) and not path.is_relative_to(self.work):
                        if event == "os.mkdir" and path.is_dir():
                            return
                        self.log("write-denied", action=event, basename=path.name)
                        raise PermissionError("outside disposable storage")
        sys.addaudithook(guard)

    def find_spec(self, fullname, path, target=None):
        if fullname not in BLOCK and fullname not in OPTIONAL and fullname not in TRACE:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec and spec.loader:
            spec.loader = Loader(spec.loader, self)
        return spec

    def bind(self, module):
        name = module.__name__
        if name in BLOCK or name in TRACE:
            assert Path(module.__file__).resolve().is_relative_to(self.root)
        for kind, names in BLOCK.get(name, OPTIONAL.get(name, {})).items():
            for attr in names.split():
                self.wrap(module, attr, kind)
        for attr in TRACE.get(name, "").split():
            self.wrap(module, attr, None)
        self.log("instrumented", module=name, source=digest(module.__file__))

    def wrap(self, module, attr, kind):
        owner = module
        for part in attr.split(".")[:-1]:
            owner = getattr(owner, part)
        field = attr.rsplit(".", 1)[-1]
        target = getattr(owner, field)
        label = module.__name__ + "." + attr

        @functools.wraps(target)
        def wrapper(*args, **kwargs):
            if kind:
                self.deny(kind, label)
            facts = {}
            if attr in ("enqueue", "dequeue"):
                facts["queue"] = (args[-1] if args else kwargs.get("queue_name"))
                if attr == "enqueue":
                    facts["unit"] = getattr(args[0], "task_id", None)
            if attr == "publish":
                facts["unit"] = args[0] if args else kwargs.get("task_id")
                facts["transition"] = args[1] if len(args) > 1 else kwargs.get("event_type")
            if attr in ("_run_task", "_warm_model"):
                facts["unit"] = getattr(args[0], "task_id", None)
            if attr == "_run_builtin_help_startup_ingest":
                facts["db_available"] = args[0] is not None
            if attr == "_schedule_background_startup_task":
                self.futures.append(args[1])
            self.log("enter", entry=label, **facts)
            try:
                value = target(*args, **kwargs)
            except BaseException as exc:
                self.log("exception", entry=label, error=type(exc).__name__, **facts)
                raise
            if attr in ("get_account_user_scope", "get_request_user_scope"):
                facts.update(account=value.account_id, user=value.user_id, multi=value.multi_user_enabled)
                self.scopes[value.account_id] = value
            if attr == "dequeue" and isinstance(value, dict):
                facts["unit"] = value.get("task_id")
            if attr == "retry_chatgpt_import_embeddings":
                facts["candidates"] = value.get("embedding_candidates")
            self.log("return", entry=label, **facts)
            return value

        setattr(owner, field, wrapper)
        (self.guards if kind else self.traces)[label] = (owner, field, wrapper, kind)

    def verify(self, *, cold=False):
        for module in BLOCK:
            if module not in sys.modules:
                importlib.import_module(module)
        worker = importlib.import_module(WORKER)
        router = sys.modules[AI]
        assert worker.call_local is router.call_local
        assert worker.dequeue is sys.modules[QUEUE].dequeue
        if cold:
            api = sys.modules[API]
            assert api.enqueue is sys.modules[QUEUE].enqueue
            assert api.init_services is sys.modules[DEPENDENCIES].init_services
            for module, names in TRACE.items():
                for name in names.split():
                    if module + "." + name not in self.traces:
                        self.missing.append(module + "." + name)
        for module, kinds in BLOCK.items():
            for names in kinds.values():
                assert all(module + "." + name in self.guards for name in names.split())
        for owner, field, wrapper, _ in (*self.guards.values(), *self.traces.values()):
            assert getattr(owner, field) is wrapper
        for name, module in list(sys.modules.items()):
            if name.split(".")[0] in {"guardian", "backend"} and getattr(module, "__file__", None):
                assert Path(module.__file__).resolve().is_relative_to(self.root), name
        self.log("verified-bindings", guards=sorted(self.guards), aliases=["worker.call_local", "worker.dequeue"],
                 missing=self.missing, traced=sorted(self.traces))

    def counts(self):
        return {key: self.attempts[key] for key in CLASSES}


def configure(profile, operation):
    import re
    import secrets
    from urllib.parse import urlsplit

    marker = os.environ["CXDET_RUN_ID"]
    pg, redis = (urlsplit(os.environ[k]) for k in ("DATABASE_URL", "REDIS_URL"))
    work = Path(os.environ["STORAGE_BASE_PATH"]).resolve().parent
    if not (
        __debug__ and re.fullmatch("[0-9a-f]{12}", marker) and
        pg.hostname == redis.hostname == "127.0.0.1" and
        pg.scheme == "postgresql" and pg.username == "cxdet" and pg.path == "/cxdet_" + marker and
        redis.scheme == "redis" and redis.path == "/0" and not pg.query and not redis.query and
        {pg.port, redis.port} == {int(s) for s in os.environ["SYNTHETIC_PORTS"].split(",")} and
        os.environ.get("CODEXIFY_DISABLE_DOTENV") == "1" and
        os.environ.get("CODEXIFY_EMBEDDINGS_BACKEND") == "mock" and
        not os.environ.get("CODEXIFY_SKIP_STARTUP_SEEDING") and
        Path(os.environ["HOME"]).resolve().parent == work and
        Path(os.environ["TMPDIR"]).resolve().parent == work and
        work != Path("/") and not Path.cwd().resolve().is_relative_to(work) and
        not list((work / "storage").iterdir())
    ):
        raise RuntimeError("isolated cold fixture required")
    assert profile in ("IZ-A", "IZ-B", "canary")
    assert "CODEXIFY_INFERENCE_ZERO_PROFILE" not in os.environ
    if operation not in ("04B", "canary"):
        os.environ["CODEXIFY_INFERENCE_ZERO_PROFILE"] = profile
    os.environ.update(
        GUARDIAN_AUTH_MODE="local", CODEXIFY_MULTI_USER_ENABLED="true",
        CODEXIFY_SINGLE_USER_ID="fixture-system", GUARDIAN_SESSION_SECRET=secrets.token_hex(32),
        GUARDIAN_API_KEY=secrets.token_hex(32), CODEXIFY_BETA_CORE_ONLY="false",
        CODEXIFY_SUPPORTED_PROFILE="v1-local-core-web-mcp",
        CODEXIFY_SUPPORTED_PROFILE_DIR=str(Path("config/supported_profiles").resolve()),
        LLM_PROVIDER="local", ALLOW_CLOUD_PROVIDERS="false", CODEXIFY_LOCAL_ONLY_MODE="true",
        CODEXIFY_EGRESS_ALLOWLIST="", LOCAL_RUNTIME_PRESET="whooshd-mlx",
        LOCAL_BASE_URL="http://host.docker.internal:8000/v1", LOCAL_API_KEY="local",
        LOCAL_COMPAT_FIRST="true", LOCAL_PROVIDER_DISPLAY_NAME="Whoosh'd",
        LOCAL_PROVIDER_VENDOR="whooshd", LOCAL_LLM_MODEL="local-chat", LOCAL_CHAT_MODEL="local-chat",
        CODEXIFY_VECTOR_STORE="faiss", CODEXIFY_CHROMA_PATH=str(work / "vectors"),
        DATA_STORAGE_PATH=str(work / "storage"), MEDIA_ROOT=str(work / "media"),
    )
    audit = Audit(profile, operation)
    packages = {
        "fastapi": "0.119.1", "starlette": "0.48.0", "sqlalchemy": "2.1.10",
        "psycopg": "3.3.10", "redis": "7.0.0", "faiss-cpu": "1.12.0",
    }
    assert sys.version_info[:3] == (3, 11, 14)
    for package, version in packages.items():
        dist = importlib.metadata.distribution(package)
        assert dist.version == version, package
        audit.log("dependency", package=package, version=version, path=str(dist.locate_file("")))
    audit.log("fixture", auth="local", multi=True, profile_selector=os.getenv("CODEXIFY_INFERENCE_ZERO_PROFILE"),
              storage="empty", vector="faiss", embedding="mock", local_only=True,
              allowed_loopback_ports=sorted(audit.ports), seeding=True, synthetic=True)
    return audit


def canary():
    import subprocess
    a = configure("canary", "canary")
    with bounded(120):
        # Import bindings under the guard, including worker-local imports.
        a.verify()
        for module in OPTIONAL:
            if importlib.util.find_spec(module.split(".")[0]) is not None:
                importlib.import_module(module)
            else:
                a.log("uninstalled", module=module)
        a.verify()
        assert not a.attempts
        from guardian.workers import warmup_worker
        from guardian.core import ai_router

        expected = Counter()

        def exercise(kind, name, fn):
            before = a.entries.copy()
            try:
                fn()
            except Intercepted as exc:
                assert str(exc) == kind
            else:
                raise AssertionError("guard did not intercept " + name)
            expected[name] += 1
            assert a.entries == before + Counter({name: 1}) == expected

        a.phase = "deliberate-entry"
        for name, (owner, field, _, kind) in tuple(a.guards.items()):
            exercise(kind, name, getattr(owner, field))
        a.phase = "alias-retry-fallback"
        for fn in (warmup_worker.call_local, ai_router.call_local, ai_router.call_openai):
            exercise("generation", AI + "." + fn.__name__, fn)
        for kind in ("other_ml", "rerank"):
            exercise(kind, kind, lambda: a.deny(kind, kind))
        exercise("transport", "socket.getaddrinfo", lambda: socket.getaddrinfo("127.0.0.1", 1))
        exercise("process", "subprocess.Popen", lambda: subprocess.run([sys.executable, "-V"], check=True))
        counts = a.counts()
        assert sum(counts.values()) == sum(expected.values())
        a.phase = "negative-controls"
        ok = dict(covered=True, pending=0, missing=0, expired=False, failures=0)
        for profile in ("IZ-A", "IZ-B"):
            assert verdict(profile, {}, **ok) == "pass"
            assert verdict(profile, {"generation": 1}, **ok) == "failed"
            assert verdict(profile, {"embedding": 1}, **ok) != "pass"
            for field in ok:
                assert verdict(profile, {}, **{**ok, field: not ok[field]}) != "pass"
        assert digest(a.root / "guardian/core/ai_router.py")
        assert a.counts() == counts
        a.log("canary-pass", counts=counts, per_entry=expected, underlying_calls=0,
              rejected=["coverage-gap", "pending", "missing-terminal", "timeout", "failed-control"])


if __name__ == "__main__":
    assert sys.argv[1:] == ["canary"]
    canary()
