#!/usr/bin/env python3
"""Studio-only lifecycle for a pinned, synthetic, local capture runtime (POSIX)."""

from __future__ import annotations

import argparse
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

STUDIO = Path(__file__).resolve().parents[1]
REPO = STUDIO.parents[1]
LABEL = "codexify.showcase.session"
ROOT_LABEL = "codexify.showcase.root"
SCHEMA = 1
SPARSE = [
    "apps/product-demos",
    "frontend/src",
    "guardian",
    "backend",
    "config",
    "contracts",
    "requirements",
    "scripts",
    "docker",
    "services",
    "plugins",
    "flows",
]


class SessionError(RuntimeError):
    pass


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(args, *, cwd=None, env=None, log=None, timeout=120):
    result = subprocess.run(
        [str(a) for a in args],
        cwd=cwd,
        env=env,
        text=True,
        stdout=log or subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
    )
    if result.returncode:
        # Command output may contain generated credentials: retain it privately,
        # never reflect it into the CLI exception.
        raise SessionError(
            f"{Path(str(args[0])).name} {args[1]} failed ({result.returncode}); inspect session diagnostics"
        )
    return (result.stdout or "").strip()


def atomic(path, data):
    path = Path(path)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf8") as stream:
        os.chmod(temp, 0o600)
        json.dump(data, stream, indent=2)
        stream.write("\n")
    temp.replace(path)


def safe_under(path, parent):
    path, parent = Path(path), Path(parent).resolve()
    if (
        path.is_symlink()
        or path.absolute() != path.resolve()
        or not path.resolve().is_relative_to(parent)
    ):
        raise SessionError("Path containment or symlink check failed")
    return path.resolve()


@contextlib.contextmanager
def locked(path):
    with Path(path).open("a") as stream:
        os.chmod(path, 0o600)
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def save(session, manifest):
    atomic(session / "session.json", manifest)


def record_invocation(session, m, command):
    code = Path(__file__).read_bytes()
    sha = hashlib.sha256(code).hexdigest()
    folder = session / "packet/invocations"
    folder.mkdir(exist_ok=True)
    file = folder / (sha + ".py")
    if not file.exists():
        file.write_bytes(code)
    m["events"].append({"command": command, "at": now(), "runnerSha256": sha})
    save(session, m)


def load(session):
    session = Path(session).absolute()
    if session.is_symlink() or session != session.resolve():
        raise SessionError("Session symlinks are not accepted")
    manifest = json.loads((session / "session.json").read_text())
    if (
        manifest["schemaVersion"] != SCHEMA
        or manifest["sessionPath"] != str(session)
        or not re.fullmatch(r"showcase-[0-9a-f]{16}", manifest["owner"])
        or manifest["rootHash"] != hashlib.sha256(str(session).encode()).hexdigest()
    ):
        raise SessionError("Session identity mismatch")
    if manifest["repository"] != str(REPO) or not re.fullmatch(
        r"[0-9a-f]{40}", manifest["sourceRevision"]
    ):
        raise SessionError("Repository or revision ownership mismatch")
    for name in ["source", "runtime", "artifacts", "packet"]:
        safe_under(session / name, session)
    if manifest["source"] != str(session / "source"):
        raise SessionError("Source path mismatch")
    return session, manifest


def source_ok(m):
    source = Path(m["source"])
    if run(["git", "rev-parse", "--show-toplevel"], cwd=source) != str(source):
        raise SessionError("Source is not the expected worktree root")
    if run(["git", "rev-parse", "HEAD"], cwd=source) != m["sourceRevision"]:
        raise SessionError("Source revision changed")
    if run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=source):
        raise SessionError("Tracked source has edits; preserve and review them")


def ports_free(ports):
    sockets = []
    try:
        for port in ports:
            if type(port) is not int or not 1024 <= port <= 65535:
                raise SessionError("Invalid loopback port")
            sock = socket.socket()
            sockets.append(sock)
            sock.bind(("127.0.0.1", port))
    except OSError as error:
        raise SessionError(
            "Loopback port collision; no listener was stopped"
        ) from error
    finally:
        for sock in sockets:
            sock.close()


def choose_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def create(revision, sessions_root, frontend_port=None, backend_port=None):
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise SessionError("A full immutable Git commit SHA is required")
    run(["git", "cat-file", "-e", revision + "^{commit}"], cwd=REPO)
    base = Path(sessions_root).absolute()
    safe_under(base, REPO)
    relative = str(base.relative_to(REPO))
    run(["git", "check-ignore", "-q", relative + "/probe"], cwd=REPO)
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    with locked(base / ".create.lock"):
        used = set()
        for p in base.glob("showcase-*/session.json"):
            other = json.loads(p.read_text())
            if other["phase"] != "retired":
                used.update(other["ports"].values())
        ports = {
            "frontend": frontend_port or choose_port(),
            "backend": backend_port or choose_port(),
        }
        if len(set(ports.values())) != 2 or used.intersection(ports.values()):
            raise SessionError("Ports already allocated to a session")
        ports_free(ports.values())
        session = base / ("showcase-" + secrets.token_hex(8))
        session.mkdir(mode=0o700)
        for name in ["runtime", "artifacts", "packet"]:
            (session / name).mkdir(mode=0o700)
        m = {
            "schemaVersion": SCHEMA,
            "owner": session.name,
            "rootHash": hashlib.sha256(str(session).encode()).hexdigest(),
            "sessionPath": str(session),
            "repository": str(REPO),
            "source": str(session / "source"),
            "sourceRevision": revision,
            "createdAt": now(),
            "phase": "creating",
            "ports": ports,
            "resources": [],
            "frontendPlanned": False,
            "events": [],
        }
        save(session, m)
        try:
            # Snapshot external tooling separately from the pinned product source.
            tooling = session / "packet/tooling"
            shutil.copytree(
                STUDIO / "production",
                tooling / "production",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            shutil.copytree(STUDIO / "fixtures", tooling / "fixtures")
            if (STUDIO / "scenes").exists():
                shutil.copytree(STUDIO / "scenes", tooling / "scenes")
            if (STUDIO / "productions").exists():
                shutil.copytree(STUDIO / "productions", tooling / "productions")
            (tooling / "scripts").mkdir()
            for name in [
                "production-session.py",
                "s1-personalization-proof.mjs",
                "production-scene.mjs",
                "capture-scene.mjs",
                "production-render.mjs",
                "production-studio.cjs",
            ]:
                if not (STUDIO / "scripts" / name).exists():
                    continue
                shutil.copyfile(STUDIO / "scripts" / name, tooling / "scripts" / name)
            m["tooling"] = {
                "revision": run(["git", "rev-parse", "HEAD"], cwd=REPO),
                "files": {
                    str(p.relative_to(tooling)): digest(p)
                    for p in tooling.rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts
                },
            }
            save(session, m)
            env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1")
            run(
                [
                    "git",
                    "worktree",
                    "add",
                    "--detach",
                    "--no-checkout",
                    m["source"],
                    revision,
                ],
                cwd=REPO,
                env=env,
            )
            run(["git", "sparse-checkout", "init", "--cone"], cwd=m["source"], env=env)
            run(["git", "sparse-checkout", "set", *SPARSE], cwd=m["source"], env=env)
            run(["git", "checkout", "--detach", revision], cwd=m["source"], env=env)
            source_ok(m)
            m["phase"] = "created"
        except BaseException:
            m["phase"] = "failed"
            raise
        finally:
            save(session, m)
    return session, m


def normalize_install_mode(source):
    # Local LFS/dependency preparation touches this vendored input outside the
    # sparse cone and can normalize 755 to 644; restore only that proven
    # mode-only delta in a fresh, previously clean disposable worktree.
    name = (
        "codex_runner/vendor/pi-coding-agent/node_modules/@aws-sdk/types/package.json"
    )
    changed = run(["git", "diff", "--name-only"], cwd=source).splitlines()
    if changed == [name]:
        summary = run(["git", "diff", "--summary", "--", name], cwd=source)
        counts = run(["git", "diff", "--numstat", "--", name], cwd=source).split()
        if "mode change 100755 => 100644" in summary and counts[:2] == ["0", "0"]:
            (Path(source) / name).chmod(0o755)


def prepare(session, m):
    if m["phase"] != "created":
        raise SessionError("Prepare requires a newly created session")
    source_ok(m)
    source = Path(m["source"])
    with (session / "artifacts/prepare.log").open("w") as log:
        run(
            [
                "git",
                "lfs",
                "checkout",
                "package.json",
                "pnpm-lock.yaml",
                "pnpm-workspace.yaml",
                "frontend/src",
            ],
            cwd=source,
            log=log,
        )
        required = [
            source / "package.json",
            source / "frontend/src/package.json",
            source / "frontend/src/tsconfig.json",
            source / "frontend/src/tsconfig.app.json",
            source / "frontend/src/tsconfig.node.json",
        ]
        for p in required:
            if not p.is_file() or p.read_bytes().startswith(
                b"version https://git-lfs.github.com/spec/"
            ):
                raise SessionError("Authentic LFS build input unavailable")
        # Separate node_modules for each source worktree; the immutable pnpm store
        # may be shared. No dependency version substitutions or registry fallback.
        run(
            [
                "pnpm",
                "--filter",
                "guardian-monorepo",
                "install",
                "--frozen-lockfile",
                "--ignore-scripts",
                "--offline",
            ],
            cwd=source,
            log=log,
            timeout=300,
        )
    normalize_install_mode(source)
    for p in [source / "frontend/src/public", source / "frontend/src/assets"]:
        if p.exists():
            for asset in p.rglob("*"):
                if (
                    asset.is_file()
                    and asset.stat().st_size < 300
                    and asset.read_bytes().startswith(
                        b"version https://git-lfs.github.com/spec/"
                    )
                ):
                    raise SessionError(
                        "Required frontend asset still contains an LFS pointer"
                    )
    source_ok(m)
    m["locks"] = {
        p: digest(source / p)
        for p in [
            "pnpm-lock.yaml",
            "frontend/src/package.json",
            "apps/product-demos/package-lock.json",
        ]
    }
    m["phase"] = "prepared"
    save(session, m)


def docker_inspect(kind, identifier):
    args = (
        ["docker"] + ([] if kind == "container" else [kind]) + ["inspect", identifier]
    )
    result = subprocess.run(args, text=True, capture_output=True, timeout=30)
    if result.returncode:
        if "No such" in result.stderr:
            return None
        raise SessionError("Docker inspection failed; no ownership assumption made")
    return json.loads(result.stdout)[0]


def require_owned(m, kind, obj, expected_id=None):
    labels = (
        obj.get("Config", {}).get("Labels")
        if kind == "container"
        else obj.get("Labels")
    )
    if (
        not labels
        or labels.get(LABEL) != m["owner"]
        or labels.get(ROOT_LABEL) != m["rootHash"]
    ):
        raise SessionError("Resource ownership mismatch; resource retained")
    actual_id = obj["Name"] if kind == "volume" else obj["Id"]
    if expected_id and actual_id != expected_id:
        raise SessionError("Resource identity mismatch; resource retained")


def allocate(session, m, kind, role, args):
    name = m["owner"] + "-" + role
    item = {"kind": kind, "role": role, "name": name, "id": None}
    m["resources"].append(item)
    save(session, m)  # Planned name survives interruption before ID persistence.
    labels = [
        "--label",
        LABEL + "=" + m["owner"],
        "--label",
        ROOT_LABEL + "=" + m["rootHash"],
    ]
    command = (
        ["docker", "create", "--name", name]
        if kind == "container"
        else ["docker", kind, "create"]
    )
    if kind in ["network", "volume"]:
        command += [*labels, *args, name]
    else:
        command += [*labels, *args]
    item["id"] = run(command)
    save(session, m)
    return item["id"]


def start_container(identifier):
    run(["docker", "start", identifier])


def wait_until(check, timeout=60):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            value = check()
            if value:
                return value
        except (OSError, ValueError, urllib.error.URLError):
            pass
        time.sleep(0.25)
    raise SessionError("Owned runtime readiness timeout")


def frontend_identity(session, m, filename="frontend.json"):
    file = session / "runtime" / filename
    if not file.exists():
        return None
    f = json.loads(file.read_text())
    if f["owner"] != m["owner"] or f["source"] != m["source"]:
        raise SessionError("Process record ownership mismatch")
    expected = (
        str(Path(m["source"]) / "frontend/src/node_modules/vite/bin/vite.js")
        if filename == "frontend.json"
        else str(STUDIO / "scripts/capture-scene.mjs")
    )
    if f.get("command") != expected or type(f.get("pid")) is not int or f["pid"] <= 1:
        raise SessionError("Unexpected process command or PID; no signal sent")
    result = subprocess.run(
        ["ps", "-p", str(f["pid"]), "-o", "lstart=", "-o", "command="],
        text=True,
        capture_output=True,
    )
    if result.returncode:
        return None
    # lstart is fixed-width in POSIX ps; compare a separate read to avoid parsing.
    started = run(["ps", "-p", str(f["pid"]), "-o", "lstart="])
    command = run(["ps", "-p", str(f["pid"]), "-o", "command="])
    if (
        started != f["started"]
        or f["command"] not in command
        or (filename == "capture-process.json" and str(session) not in command)
        or os.getpgid(f["pid"]) != f["pid"]
    ):
        raise SessionError("Process PID/start/command mismatch; no signal sent")
    return f


def memory_bytes(value):
    match = re.fullmatch(r"([0-9.]+)([KMGT]?i?B)", value.strip())
    if not match:
        raise SessionError("Unrecognized Docker memory observation")
    unit = match[2]
    exponent = "BKMGT".index(unit[0]) if unit[0] != "B" else 0
    return int(float(match[1]) * (1024 if "i" in unit else 1000) ** exponent)


def capacity(session):
    free = shutil.disk_usage(session).free
    total = int(run(["docker", "info", "--format", "{{.MemTotal}}"]))
    usage = run(["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}"])
    used = sum(memory_bytes(line.split("/", 1)[0]) for line in usage.splitlines())
    if free < 2 * 1024**3 or total - used < 2560 * 1024**2:
        raise SessionError(
            "Insufficient host disk or Docker memory headroom; no shared resources changed"
        )
    return {
        "hostDiskFree": free,
        "dockerMemoryTotal": total,
        "dockerMemoryObservedUsed": used,
    }


def verify_runtime(session, m):
    source_ok(m)
    observed = {}
    for resource in m["resources"]:
        obj = docker_inspect(resource["kind"], resource["id"] or resource["name"])
        if not obj:
            raise SessionError("Expected runtime resource is absent")
        require_owned(m, resource["kind"], obj, resource["id"])
        observed[resource["role"]] = obj
    if not observed["internal"]["Internal"]:
        raise SessionError("Backend network is not internal")
    mount = next(
        (p for p in observed["backend"]["Mounts"] if p["Destination"] == "/app"), None
    )
    if not mount or mount["RW"] or mount["Source"] != m["source"]:
        raise SessionError("Pinned source mount is not read-only")
    bindings = observed["ingress"]["NetworkSettings"]["Ports"].get("8888/tcp")
    if bindings != [{"HostIp": "127.0.0.1", "HostPort": str(m["ports"]["backend"])}]:
        raise SessionError("Unexpected ingress binding")
    settings = json.loads((session / "runtime/backend-env.json").read_text())
    for key, value in {
        "GUARDIAN_AUTH_MODE": "local",
        "GUARDIAN_EXPOSURE_MODE": "local_safe",
        "ALLOW_CLOUD_PROVIDERS": "false",
        "CODEXIFY_LOCAL_ONLY_MODE": "true",
        "CODEXIFY_DISABLE_DOTENV": "1",
        "LOCAL_BASE_URL": "http://127.0.0.1:9/v1",
    }.items():
        if settings.get(key) != value:
            raise SessionError("Capture environment boundary changed")
    if not frontend_identity(session, m):
        raise SessionError("Owned frontend is absent")
    pg = observed["postgres"]["Id"]
    result = {
        "observedAt": now(),
        "sourceRevision": m["sourceRevision"],
        "sourceReadOnly": True,
        "internalBackendNetwork": True,
        "loopbackIngress": True,
        "migrationHead": run(
            [
                "docker",
                "exec",
                pg,
                "psql",
                "-U",
                "showcase",
                "-d",
                "showcase",
                "-Atc",
                "select version_num from alembic_version;",
            ]
        ),
        "resources": {
            role: {
                "id": obj.get("Id", obj.get("Name")),
                "state": obj.get("State", {}).get("Status"),
            }
            for role, obj in observed.items()
        },
    }
    atomic(session / "artifacts/runtime-observation.json", result)
    return result


def start(session, m, image):
    if m["phase"] != "prepared":
        raise SessionError(
            "Start requires prepared source; retire interrupted sessions first"
        )
    source_ok(m)
    ports_free(m["ports"].values())
    m["capacityAtAdmission"] = capacity(session)
    images = {}
    for key, ref in {
        "dependency": image,
        "postgres": "postgres:15",
        "redis": "redis:7-alpine",
    }.items():
        images[key] = run(["docker", "image", "inspect", ref, "--format", "{{.Id}}"])
    m["images"] = images
    m["phase"] = "starting"
    save(session, m)
    runtime = session / "runtime"
    production = session / "packet/tooling/production"
    profile = json.loads((production / "capture-profile.json").read_text())
    (runtime / "profiles").mkdir()
    atomic(runtime / "profiles" / (profile["name"] + ".yaml"), profile)
    db_password = secrets.token_hex(24)
    plain = "postgresql://showcase:" + db_password + "@db:5432/showcase"
    origin = "http://127.0.0.1:" + str(m["ports"]["frontend"])
    settings = json.loads((production / "backend-env.json").read_text())
    settings.update(
        {
            "GUARDIAN_API_KEY": secrets.token_hex(32),
            "GUARDIAN_SESSION_SECRET": secrets.token_hex(32),
            "GUARDIAN_JWT_SECRET": secrets.token_hex(32),
            "GUARDIAN_ALLOWED_ORIGINS": origin,
            "CODEXIFY_PUBLIC_BASE_URL": origin,
            "CODEXIFY_SUPPORTED_PROFILE": profile["name"],
        }
    )
    for key in [
        "DATABASE_URL",
        "GUARDIAN_DB_URL",
        "GUARDIAN_DB_DSN",
        "GUARDIAN_CHATLOG_DSN",
    ]:
        settings[key] = plain
    settings["GUARDIAN_DATABASE_URL"] = plain.replace(
        "postgresql://", "postgresql+psycopg://"
    )
    atomic(runtime / "backend-env.json", settings)
    pg_env = runtime / "pg.env"
    pg_env.write_text(
        "POSTGRES_USER=showcase\nPOSTGRES_DB=showcase\nPOSTGRES_PASSWORD="
        + db_password
        + "\n"
    )
    pg_env.chmod(0o600)
    try:
        internal = allocate(session, m, "network", "internal", ["--internal"])
        volume = allocate(session, m, "volume", "pg", [])
        pg = allocate(
            session,
            m,
            "container",
            "postgres",
            [
                "--pull=never",
                "--network",
                internal,
                "--network-alias",
                "db",
                "--memory",
                "384m",
                "--cpus",
                ".5",
                "--pids-limit",
                "100",
                "--env-file",
                pg_env,
                "-v",
                volume + ":/var/lib/postgresql/data",
                images["postgres"],
                "-c",
                "shared_buffers=32MB",
                "-c",
                "max_connections=30",
            ],
        )
        start_container(pg)
        redis = allocate(
            session,
            m,
            "container",
            "redis",
            [
                "--pull=never",
                "--network",
                internal,
                "--network-alias",
                "redis",
                "--memory",
                "96m",
                "--cpus",
                ".25",
                "--pids-limit",
                "64",
                images["redis"],
                "redis-server",
                "--save",
                "",
                "--appendonly",
                "no",
                "--maxmemory",
                "48mb",
                "--maxmemory-policy",
                "noeviction",
            ],
        )
        start_container(redis)
        wait_until(
            lambda: subprocess.run(
                [
                    "docker",
                    "exec",
                    pg,
                    "pg_isready",
                    "-U",
                    "showcase",
                    "-d",
                    "showcase",
                ],
                capture_output=True,
            ).returncode
            == 0
        )
        mounts = [
            "--mount",
            "type=bind,src=" + m["source"] + ",dst=/app,readonly",
            "--mount",
            "type=bind,src=" + str(runtime) + ",dst=/session",
            "--mount",
            "type=bind,src=" + str(production) + ",dst=/production,readonly",
        ]
        for name in ["plugins", "memory", "logs", "temp"]:
            target = Path(m["source"]) / "guardian" / name
            if not target.exists():
                target.mkdir()
                state = runtime / ("guardian-" + name)
                state.mkdir()
                mounts += [
                    "--mount",
                    "type=bind,src=" + str(state) + ",dst=/app/guardian/" + name,
                ]
        common = [
            "--pull=never",
            "--network",
            internal,
            "--memory",
            "1536m",
            "--cpus",
            "1",
            "--pids-limit",
            "180",
            "--workdir",
            "/app",
            *mounts,
            "--entrypoint",
            "python",
            images["dependency"],
            "/production/backend.py",
        ]
        migrate = allocate(session, m, "container", "migrator", [*common, "migrate"])
        start_container(migrate)
        run(["docker", "wait", migrate], timeout=180)
        obj = docker_inspect("container", migrate)
        with (session / "artifacts/migration.log").open("w") as log:
            run(["docker", "logs", migrate], log=log)
        if obj["State"]["ExitCode"] != 0:
            raise SessionError("Actual source migration failed")
        backend = allocate(session, m, "container", "backend", [*common, "serve"])
        start_container(backend)
        ingress_net = allocate(session, m, "network", "ingress", [])
        ingress = allocate(
            session,
            m,
            "container",
            "ingress",
            [
                "--pull=never",
                "--network",
                ingress_net,
                "-p",
                "127.0.0.1:" + str(m["ports"]["backend"]) + ":8888",
                "--memory",
                "80m",
                "--cpus",
                ".25",
                "--pids-limit",
                "32",
                "--mount",
                "type=bind,src=" + str(production) + ",dst=/production,readonly",
                "--entrypoint",
                "python",
                images["dependency"],
                "/production/relay.py",
                m["owner"] + "-backend",
            ],
        )
        run(["docker", "network", "connect", internal, ingress])
        start_container(ingress)
        health_url = "http://127.0.0.1:" + str(m["ports"]["backend"]) + "/health"

        def health():
            with urllib.request.urlopen(health_url, timeout=2) as response:
                return json.load(response)

        observed = wait_until(health)
        actual = observed.get("supported_profile", {})
        if actual.get("name") != profile["name"] or not actual.get("valid"):
            raise SessionError("Mounted capture profile mismatch")
        atomic(session / "artifacts/health.json", observed)
        m["frontendPlanned"] = True
        save(session, m)
        with (session / "artifacts/frontend.log").open("w") as log:
            subprocess.Popen(
                [sys.executable, str(production / "frontend.py"), str(session)],
                env={"PATH": os.environ["PATH"]},
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        wait_until(lambda: (runtime / "frontend.json").exists(), timeout=10)
        f = frontend_identity(session, m)
        if not f:
            raise SessionError("Owned frontend failed to launch")
        wait_until(lambda: urllib.request.urlopen(origin, timeout=2).status == 200)
        m["captureProfile"] = {
            "name": profile["name"],
            "qualified": False,
            "source": "session-only operator config",
            "cloudProvidersAllowed": False,
            "authMode": "local",
        }
        compatibility = {
            "owner": m["owner"],
            "label": LABEL,
            "source": m["source"],
            "sourceRevision": m["sourceRevision"],
            "containers": {"backend": backend, "ingress": ingress},
            "frontend": f,
            "frontendPort": m["ports"]["frontend"],
            "backendPort": m["ports"]["backend"],
            "captureProfile": m["captureProfile"],
            "persistenceScope": "device-local",
        }
        atomic(runtime / "resources.json", compatibility)
        m["phase"] = "running"
        m["startedAt"] = now()
    except BaseException:
        m["phase"] = "failed"
        raise
    finally:
        save(session, m)


def capture(session, m, scene):
    if m["phase"] != "running":
        raise SessionError("Capture requires a running owned session")
    verify_runtime(session, m)
    scene = Path(scene).absolute()
    safe_under(scene, STUDIO / "scenes")
    if scene.suffix != ".json" or not scene.is_file():
        raise SessionError("Expected a Studio scene JSON file")
    runtime = session / "runtime"
    (runtime / "tmp").mkdir(exist_ok=True)
    record = runtime / "capture-process.json"
    previous = json.loads(record.read_text()) if record.exists() else {}
    if previous.get("status") in ["launching", "running"]:
        raise SessionError(
            "An interrupted capture must be inspected before another launch"
        )
    atomic(record, {"owner": m["owner"], "source": m["source"], "status": "launching"})
    command = str(STUDIO / "scripts/capture-scene.mjs")
    env = {
        "PATH": os.environ["PATH"],
        "HOME": os.environ["HOME"],
        "TMPDIR": str(runtime / "tmp"),
    }
    if "PLAYWRIGHT_BROWSERS_PATH" in os.environ:
        env["PLAYWRIGHT_BROWSERS_PATH"] = os.environ["PLAYWRIGHT_BROWSERS_PATH"]
    with (
        session / "artifacts" / ("capture-launch-" + str(time.time_ns()) + ".log")
    ).open("w") as log:
        proc = subprocess.Popen(
            ["node", command, str(session), str(scene)],
            cwd=REPO,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        identity = {
            "owner": m["owner"],
            "source": m["source"],
            "status": "running",
            "pid": proc.pid,
            "command": command,
            "started": run(["ps", "-p", str(proc.pid), "-o", "lstart="]),
        }
        atomic(record, identity)
        try:
            code = proc.wait(timeout=240)
        except BaseException:
            owned = frontend_identity(session, m, "capture-process.json")
            if owned:
                os.killpg(owned["pid"], signal.SIGINT)
                proc.wait(timeout=20)
            raise
        finally:
            if proc.poll() is not None:
                identity["status"] = "exited"
                identity["exitCode"] = proc.returncode
                atomic(record, identity)
        if code:
            raise SessionError(
                "Scene capture failed; inspect the preserved take receipt and diagnostics"
            )
    retain(session, m, m.get("retention", "all"))


def scrub_diagnostics(session):
    file = session / "runtime/backend-env.json"
    if not file.exists():
        return
    settings = json.loads(file.read_text())
    values = [
        value
        for key, value in settings.items()
        if key == "GUARDIAN_API_KEY" or "SECRET" in key
    ]
    values.append(
        settings["DATABASE_URL"].split("://", 1)[1].split("@", 1)[0].split(":", 1)[1]
    )
    for p in (session / "artifacts").rglob("*"):
        if p.is_file() and not p.is_symlink() and p.suffix in [".json", ".log"]:
            text = p.read_text()
            for value in values:
                text = text.replace(value, "[retired-session-secret]")
            p.write_text(text)


def retain(session, m, mode="all"):
    if mode not in ["all", "checkpoints"]:
        raise SessionError("Unknown retention policy")
    source = Path(m["source"])
    if source.exists():
        source_ok(m)
    scrub_diagnostics(session)
    # Retention is an explicit allowlist. Never copy runtime/, profiles, .env,
    # browser profiles, traces or arbitrary caller-selected files.
    records = {}
    decisions_file = session / "packet/retention-decisions.json"
    decisions = (
        json.loads(decisions_file.read_text()) if decisions_file.exists() else []
    )
    for p in sorted((session / "artifacts").rglob("*")):
        if p.is_symlink():
            raise SessionError("Artifact symlink refused")
        if not p.is_file():
            continue
        if p.suffix.lower() not in [".json", ".png", ".webm", ".mp4", ".log"]:
            continue
        if mode == "checkpoints" and p.suffix in [".webm", ".mp4"]:
            decisions.append(
                {
                    "path": str(p.relative_to(session)),
                    "sha256": digest(p),
                    "bytes": p.stat().st_size,
                    "decision": "discarded by checkpoints policy",
                    "at": now(),
                }
            )
            atomic(decisions_file, decisions)
            p.unlink()
            continue
        records[str(p.relative_to(session))] = {
            "sha256": digest(p),
            "bytes": p.stat().st_size,
        }
    atomic(
        session / "packet/artifacts.json",
        {"policy": mode, "files": records, "discarded": decisions},
    )
    atomic(session / "packet/session.json", m)
    m["retention"] = mode
    save(session, m)


def retire(session, m, remove_source=False):
    if m["phase"] == "retired":
        if remove_source and Path(m["source"]).exists():
            source_ok(m)
            if run(
                ["git", "status", "--porcelain", "--untracked-files=normal"],
                cwd=m["source"],
            ):
                raise SessionError("Worktree has source edits; source retained")
            run(["git", "worktree", "remove", m["source"]], cwd=m["repository"])
            report = json.loads((session / "packet/retirement.json").read_text())
            report["sourceRemoved"] = True
            atomic(session / "packet/retirement.json", report)
        return
    # Preflight every identity before removing anything. Edited worktrees and
    # mismatched resources remain available for human review.
    if remove_source and Path(m["source"]).exists():
        source_ok(m)
        status = run(
            ["git", "status", "--porcelain", "--untracked-files=normal"],
            cwd=m["source"],
        )
        if status:
            raise SessionError("Worktree has untracked source edits; source retained")
    objects = []
    for resource in m["resources"]:
        obj = docker_inspect(resource["kind"], resource["id"] or resource["name"])
        if obj:
            require_owned(m, resource["kind"], obj, resource["id"])
        objects.append((resource, obj))
    for kind, listing in [
        ("container", ["ps", "-aq", "--no-trunc"]),
        ("network", ["network", "ls", "-q", "--no-trunc"]),
        ("volume", ["volume", "ls", "-q"]),
    ]:
        found = set(
            run(
                [
                    "docker",
                    *listing,
                    "--filter",
                    "label=" + LABEL + "=" + m["owner"],
                    "--filter",
                    "label=" + ROOT_LABEL + "=" + m["rootHash"],
                ]
            ).split()
        )
        known = {
            obj["Name"] if kind == "volume" else obj["Id"]
            for resource, obj in objects
            if obj and resource["kind"] == kind
        }
        if found - known:
            raise SessionError(
                "Unjournaled owned resource found; inspect before retirement"
            )
    if m.get("frontendPlanned") and not (session / "runtime/frontend.json").exists():
        raise SessionError(
            "Frontend launch ownership record missing; inspect interrupted launch"
        )
    f = frontend_identity(session, m) if m.get("frontendPlanned") else None
    capture_record = session / "runtime/capture-process.json"
    capture_identity = None
    if capture_record.exists():
        status = json.loads(capture_record.read_text())["status"]
        if status == "launching":
            raise SessionError(
                "Capture launch identity incomplete; inspect before retirement"
            )
        if status == "running":
            capture_identity = frontend_identity(session, m, "capture-process.json")
    browser_profiles = session / "runtime/browser"
    if browser_profiles.exists():
        safe_under(browser_profiles, session)
        if any(p.is_symlink() for p in browser_profiles.iterdir()):
            raise SessionError("Browser profile symlink found; runtime retained")
    report = {"owner": m["owner"], "startedAt": now(), "removed": []}
    if capture_identity:
        os.killpg(capture_identity["pid"], signal.SIGINT)
        wait_until(
            lambda: subprocess.run(
                ["ps", "-p", str(capture_identity["pid"])], capture_output=True
            ).returncode
            != 0,
            timeout=20,
        )
        report["capture"] = capture_identity
    if f:
        os.killpg(f["pid"], signal.SIGTERM)
        wait_until(
            lambda: subprocess.run(
                ["ps", "-p", str(f["pid"])], capture_output=True
            ).returncode
            != 0,
            timeout=10,
        )
        report["frontend"] = {
            **f,
            "result": "terminated matching PID/start/command group",
        }
    for resource, obj in reversed(objects):
        if not obj:
            continue
        kind = resource["kind"]
        identifier = obj["Name"] if kind == "volume" else obj["Id"]
        if kind == "container":
            if obj["State"]["Running"]:
                run(["docker", "stop", "--time", "5", identifier], timeout=30)
            run(["docker", "rm", identifier])
        else:
            run(["docker", kind, "rm", identifier])
        report["removed"].append({"kind": kind, "id": identifier})
        atomic(session / "packet/retirement.json", report)
    for port in m["ports"].values():
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                raise SessionError(
                    "A session port remains open; unknown listener was left untouched"
                )
    scrub_diagnostics(session)
    for name in ["backend-env.json", "pg.env"]:
        (session / "runtime" / name).unlink(missing_ok=True)
    if browser_profiles.exists():
        shutil.rmtree(browser_profiles)
    temporary = session / "runtime/tmp"
    if temporary.exists():
        safe_under(temporary, session)
        shutil.rmtree(temporary)
    # Logs are private evidence, but scrub known generated values before retention.
    # Source state is removed only by Git after the clean/ownership preflight.
    if remove_source and Path(m["source"]).exists():
        run(["git", "worktree", "remove", m["source"]], cwd=m["repository"])
    m["phase"] = "retired"
    m["retiredAt"] = now()
    save(session, m)
    report.update(
        {
            "finishedAt": now(),
            "credentialsRemoved": True,
            "sourceRemoved": not Path(m["source"]).exists(),
        }
    )
    atomic(session / "packet/retirement.json", report)
    retain(session, m, m.get("retention", "all"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    new = sub.add_parser("create")
    new.add_argument("--revision", required=True)
    new.add_argument(
        "--sessions-root", default=str(REPO / ".scratch/production-sessions")
    )
    new.add_argument("--frontend-port", type=int)
    new.add_argument("--backend-port", type=int)
    for command in ["prepare", "start", "status", "retain", "retire", "capture"]:
        p = sub.add_parser(command)
        p.add_argument("session", type=Path)
        if command == "start":
            p.add_argument("--dependency-image", required=True)
        if command == "retain":
            p.add_argument("--mode", choices=["all", "checkpoints"], default="all")
        if command == "retire":
            p.add_argument("--remove-source", action="store_true")
        if command == "capture":
            p.add_argument("--scene", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "create":
        session, m = create(
            args.revision, args.sessions_root, args.frontend_port, args.backend_port
        )
        record_invocation(session, m, args.command)
    else:
        session, m = load(args.session)
        with locked(session / ".lock"):
            record_invocation(session, m, args.command)
            if args.command == "prepare":
                prepare(session, m)
            elif args.command == "start":
                start(session, m, args.dependency_image)
            elif args.command == "retain":
                retain(session, m, args.mode)
            elif args.command == "retire":
                retire(session, m, args.remove_source)
            elif args.command == "capture":
                capture(session, m, args.scene)
            elif args.command == "status" and m["phase"] == "running":
                verify_runtime(session, m)
    print(
        json.dumps(
            {
                "session": str(session),
                "owner": m["owner"],
                "sourceRevision": m["sourceRevision"],
                "phase": m["phase"],
                "ports": m["ports"],
            }
        )
    )


if __name__ == "__main__":
    try:
        main()
    except (SessionError, OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        sys.exit(1)
