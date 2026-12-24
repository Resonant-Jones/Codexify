"""Offline Docker runner: unique internal network, cached images, no host ports.

Run from repo root: python3 tests/workers/run_private_history_recall_proof.py
Never uses Compose, serving containers, host accounts, volumes, or databases.
Use --mounted-python with a self-contained, compatible Linux test virtualenv
when the cached application image is unavailable. Both Python prefixes are
mounted read-only. Nothing is downloaded, rebuilt or exposed on host ports.
"""

import argparse
import hashlib
import json
import secrets
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]


SUITES = {
    "worker": [
        ["-vv", "-s", "tests/workers/test_private_history_recall_admission.py"],
        ["-vv", "-s", "tests/workers/test_private_history_recall_worker.py"],
    ],
    "reader": [
        [
            "-v",
            "tests/core/test_account_history_recall.py",
            "tests/routes/test_account_history_recall.py",
        ],
        [
            "-v",
            "-s",
            "tests/routes/test_account_history_recall_postgres.py",
            "tests/migration/test_native_message_origin_custody_postgres.py",
            "tests/migration/test_recall_witness_index_postgres.py",
        ],
    ],
    "regressions": [
        [
            "-q",
            "-ra",
            "--disable-warnings",
            "tests/identity/test_task_cancel_authorization.py",
            "tests/core/test_chat_account_custody.py",
            "tests/core/test_chat_accepted_intent_revision.py",
            "tests/workers/test_chat_worker_terminal_authority.py",
            "tests/workers/test_chat_worker_queued_cancellation.py",
            "tests/workers/test_chat_worker_queue_deadline.py",
            "tests/core/test_completion_terminal_integrity.py",
            "tests/workers/test_chat_worker_heartbeat_activity.py",
            "tests/db/test_chat_postgres_deadline.py",
        ],
        [
            "-q",
            "-ra",
            "--disable-warnings",
            "tests/core/test_chat_completion_service_tool_loop.py",
            "tests/core/test_chat_tool_exposure.py",
            "tests/command_bus",
            "tests/native_tools",
            "tests/routes/test_command_bus_phase1_invoke.py",
            "tests/routes/test_command_bus_internal_surface.py",
            "tests/workers/test_chat_worker_command_bus_store.py",
        ],
    ],
    "migration": [
        [
            "-vv",
            "-s",
            "tests/migration/test_chat_evidence_admission_postgres.py",
            "tests/migration/test_structured_content_convergence_postgres.py",
            "tests/architecture/test_published_migration_head_claim.py",
        ],
        [
            "-v",
            "-ra",
            "--disable-warnings",
            "tests/db/test_chat_completion_attempt_migration.py",
            "tests/migration/test_chat_account_custody_migration.py",
        ],
    ],
    "compatibility": [
        [
            "-v",
            "-ra",
            "--tb=short",
            "tests/services/test_structured_content_retrieval_postgres.py",
            "tests/db/test_chat_result_persona_corroboration.py",
        ],
        [
            "-v",
            "-ra",
            "--tb=short",
            "guardian/tests/workers/test_chat_worker_hosted_room_invocation.py",
            "guardian/tests/workers/test_chat_worker_provider_resolution.py",
            "guardian/tests/workers/test_chat_worker_dequeue_resilience.py",
        ],
    ],
    "extended": [
        [
            "-q",
            "-ra",
            "--disable-warnings",
            "tests/workers/test_chat_worker_explicit_model_authority.py",
            "tests/workers/test_chat_worker_first_token_timing.py",
            "tests/workers/test_chat_worker_latest_turn_integrity.py",
            "tests/workers/test_chat_worker_lifecycle_events.py",
            "tests/workers/test_chat_worker_missing_trace.py",
            "tests/workers/test_chat_worker_persona_corroboration.py",
            "tests/workers/test_chat_worker_rescue_deadline.py",
            "tests/workers/test_chat_worker_streaming_chunks.py",
            "tests/workers/test_chat_worker_terminal_cleanup.py",
            "tests/workers/test_chat_worker_tool_loop.py",
            "tests/workers/test_chat_worker_turn_metadata.py",
            "tests/test_chat_worker_blank_output.py",
            "tests/test_chat_worker_turn_integrity.py",
            "tests/workers/test_native_assistant_origin.py",
            "tests/core/test_chat_account_custody_handoff.py",
            "tests/core/test_chat_account_custody_persistence.py",
            "tests/db/test_chat_worker_terminal_authority.py",
            "tests/db/test_chat_worker_terminal_cleanup.py",
            "tests/integration/test_rag_integration_loop.py",
            "tests/routes/test_chat_account_scope.py",
        ]
    ],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mounted-python",
        action="store_true",
        help="mount the active isolated Linux virtualenv and its Python installation read-only",
    )
    parser.add_argument(
        "--suite",
        choices=SUITES,
        action="append",
        help="select a proof group (default all)",
    )
    args = parser.parse_args()
    pg_image = "pgvector/pgvector:pg15"
    runtime_image = "codexify-backend-runtime:latest"
    python = "python"
    mounts = []
    if args.mounted_python:
        if sys.prefix == sys.base_prefix or sys.base_prefix in (
            "/",
            "/usr",
            "/usr/local",
        ):
            parser.error(
                "--mounted-python requires a dedicated virtualenv and isolated base interpreter"
            )
        runtime_image = pg_image
        python = sys.executable
        mounts = [sys.prefix, sys.base_prefix]
    suites = [suite for key in (args.suite or SUITES) for suite in SUITES[key]]
    qualified_files = [
        "guardian/command_bus/internal_dispatch.py",
        "guardian/command_bus/invoke.py",
        "guardian/command_bus/store.py",
        "guardian/core/account_history_recall.py",
        "guardian/core/chat_account_custody.py",
        "guardian/core/chat_completion_service.py",
        "guardian/core/db.py",
        "guardian/core/task_event_access.py",
        "guardian/db/migrations/versions/c43a20261217_add_recall_witness_lookup_index.py",
        "guardian/db/migrations/versions/e45a20261222_add_chat_evidence_admission.py",
        "guardian/db/models.py",
        "guardian/native_tools/command_specs.py",
        "guardian/native_tools/dispatch.py",
        "guardian/native_tools/handlers/history_recall.py",
        "guardian/routes/chat.py",
        "guardian/tests/workers/test_chat_worker_hosted_room_invocation.py",
        "guardian/tools/chat_exposure.py",
        "guardian/workers/chat_worker.py",
        "tests/core/test_account_history_recall.py",
        "tests/core/test_chat_accepted_intent_revision.py",
        "tests/core/test_chat_account_custody.py",
        "tests/core/test_chat_completion_service_tool_loop.py",
        "tests/core/test_chat_tool_exposure.py",
        "tests/core/test_completion_terminal_integrity.py",
        "tests/identity/test_task_cancel_authorization.py",
        "tests/integration/test_rag_integration_loop.py",
        "tests/migration/test_accepted_chat_intent_revision_postgres.py",
        "tests/migration/test_accepted_chat_source_custody_postgres.py",
        "tests/migration/test_chat_evidence_admission_postgres.py",
        "tests/migration/test_recall_witness_index_postgres.py",
        "tests/queue/test_chat_redis_deadline.py",
        "tests/routes/test_account_history_recall_postgres.py",
        "tests/services/test_structured_content_retrieval_postgres.py",
        "tests/test_chat_worker_blank_output.py",
        "tests/test_chat_worker_turn_integrity.py",
        "tests/workers/run_private_history_recall_proof.py",
        "tests/workers/test_chat_worker_account_isolation.py",
        "tests/workers/test_chat_worker_heartbeat_activity.py",
        "tests/workers/test_chat_worker_streaming_chunks.py",
        "tests/workers/test_private_history_recall_admission.py",
        "tests/workers/test_private_history_recall_worker.py",
    ]

    def blobs():
        result = {}
        for path in qualified_files:
            data = (ROOT / path).read_bytes()
            result[path] = hashlib.sha1(
                b"blob " + str(len(data)).encode() + b"\0" + data
            ).hexdigest()
        return result

    source = blobs()
    print("QUALIFIED_BLOBS " + json.dumps(source, sort_keys=True), flush=True)
    suffix = uuid4().hex[:10]
    network = "res45a-" + suffix
    pg, redis = "res45a-pg-" + suffix, "res45a-redis-" + suffix
    runtime = "res45a-runtime-" + suffix
    sockets = "res45a-sockets-" + suffix
    socket_path = "/tmp/cfy-readback-" + suffix
    resources = []

    def docker(*args, **kwargs):
        try:
            return subprocess.run(["docker", *args], check=True, text=True, **kwargs)
        except subprocess.CalledProcessError as exc:
            # The runtime argv includes temporary service configuration.
            raise RuntimeError(
                f"Isolated Docker {args[0]} exited with status {exc.returncode}"
            ) from None

    try:
        for image in dict.fromkeys((pg_image, "redis:7-alpine", runtime_image)):
            result = docker("image", "inspect", image, capture_output=True)
            item = json.loads(result.stdout)[0]
            print("IMAGE", image, item["Id"], flush=True)
        docker("network", "create", "--internal", network, stdout=subprocess.DEVNULL)
        resources.append(("network", network))
        docker("volume", "create", sockets, stdout=subprocess.DEVNULL)
        resources.append(("volume", sockets))
        docker(
            "run",
            "-d",
            "--pull=never",
            "--name",
            pg,
            "--network",
            network,
            "--network-alias",
            "res45a-pg",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "--mount",
            f"type=volume,src={sockets},dst=/var/run/postgresql",
            "-e",
            "POSTGRES_HOST_AUTH_METHOD=trust",
            "-e",
            "POSTGRES_USER=proof_owner",
            pg_image,
            "-c",
            "max_connections=32",
            stdout=subprocess.DEVNULL,
        )
        resources.append(("container", pg))
        docker(
            "run",
            "-d",
            "--pull=never",
            "--name",
            redis,
            "--network",
            network,
            "--network-alias",
            "res45a-redis",
            "redis:7-alpine",
            "redis-server",
            "--save",
            "",
            "--appendonly",
            "no",
            stdout=subprocess.DEVNULL,
        )
        resources.append(("container", redis))
        for _ in range(60):
            if (
                subprocess.run(
                    ["docker", "exec", pg, "pg_isready", "-U", "proof_owner"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                ).returncode
                == 0
            ):
                break
            time.sleep(0.2)
        env = {
            "PYTHONPATH": "/proof",
            "PYTHONUNBUFFERED": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "CODEXIFY_EMBEDDINGS_BACKEND": "mock",
            "GUARDIAN_ALLOW_DUMMY_SETTINGS": "1",
            "TEST_DATABASE_URL": "postgresql://proof_owner@res45a-pg/proof_owner",
            "PYTHONDONTWRITEBYTECODE": "1",
            "RES45A_DISPOSABLE": "1",
            "CODEXIFY_DISABLE_DOTENV": "1",
            "CODEXIFY_CONFIG_SOURCE": "core",
            "GUARDIAN_DATABASE_URL": "postgresql+psycopg://proof_owner@res45a-pg/proof_owner",
            "DATABASE_URL": "postgresql+psycopg://proof_owner@res45a-pg/proof_owner",
            "RES45A_READ_URL": "postgresql+psycopg://recall_reader@res45a-pg/proof_owner",
            "READBACK_TEST_DATABASE_URL": f"postgresql+psycopg://proof_owner@/readback_proof?host={socket_path}",
            "REDIS_URL": "redis://res45a-redis:6379/0",
            "GUARDIAN_AUTH_MODE": "remote",
            "GUARDIAN_EXPOSURE_MODE": "local_safe",
            "CODEXIFY_MULTI_USER_ENABLED": "true",
            "GUARDIAN_SESSION_SECRET": secrets.token_hex(32),
            "GUARDIAN_API_KEY": "synthetic-manifest-boot-key",
            "CHAT_WORKER_CONCURRENCY": "1",
            "STORAGE_BASE_PATH": "/tmp/proof-media",
            "ALLOW_CLOUD_PROVIDERS": "true",
            "CODEXIFY_LOCAL_ONLY_MODE": "false",
            "CODEXIFY_EGRESS_ALLOWLIST": "deepseek",
            "DEEPSEEK_API_KEY": "synthetic-unused-key",
            "HF_HUB_OFFLINE": "1",
        }
        resources.append(("container", runtime))
        argv = [
            "run",
            "--pull=never",
            "--name",
            runtime,
            "--network",
            network,
            "--mount",
            f"type=bind,src={ROOT},dst=/proof,readonly",
            "--mount",
            f"type=volume,src={sockets},dst={socket_path}",
            "-w",
            "/proof",
            "--entrypoint",
            python,
        ]
        for prefix in mounts:
            argv.extend(["--mount", f"type=bind,src={prefix},dst={prefix},readonly"])
        if mounts:
            env["PATH"] = f"{sys.prefix}/bin:/usr/local/bin:/usr/bin:/bin"
        for name, value in env.items():
            argv.extend(["-e", name + "=" + value])
        # Fresh disposable migration, then a dedicated role limited to tables
        # required by the typed reader. No sequences, writes, schema ownership.
        program = """
import os, socket, subprocess, sys, time, xml.etree.ElementTree as ET
os.environ["TEST_DATABASE_URL"]=os.environ["TEST_DATABASE_URL"].replace("res45a-pg",socket.gethostbyname("res45a-pg"))
subprocess.run([sys.executable, '-m', 'alembic', '-c', 'backend/alembic.ini', 'upgrade', 'head'], check=True)
import psycopg
with psycopg.connect(os.environ['DATABASE_URL'].replace('postgresql+psycopg:', 'postgresql:'), autocommit=True) as c:
 print('POSTGRES', c.execute('SHOW server_version').fetchone()[0], flush=True)
 print('MIGRATION_HEAD', c.execute('SELECT version_num FROM alembic_version').fetchone()[0], flush=True)
 c.execute('CREATE DATABASE readback_proof')
 c.execute('CREATE ROLE recall_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS')
 c.execute('ALTER ROLE recall_reader SET default_transaction_read_only=on')
 c.execute('GRANT USAGE ON SCHEMA public TO recall_reader')
 c.execute('GRANT SELECT ON projects,chat_threads,chat_messages,chat_completion_attempts TO recall_reader')
with psycopg.connect(os.environ['RES45A_READ_URL'].replace('postgresql+psycopg:', 'postgresql:')) as c:
 c.execute('SET TRANSACTION READ WRITE')
 try:
  c.execute('UPDATE projects SET name=name')
 except psycopg.errors.InsufficientPrivilege:
  c.rollback()
 else:
  raise AssertionError('read role has write privilege')
print('READ_ROLE write denied independently of transaction mode', flush=True)
print('VERSIONS', sys.version, flush=True)
import sqlalchemy, redis, psycopg, pytest
print('DEPENDENCIES', sqlalchemy.__version__, redis.__version__, psycopg.__version__, pytest.__version__, flush=True)
print('REDIS', redis.Redis.from_url(os.environ['REDIS_URL']).info('server')['redis_version'], flush=True)
"""
        program += f"groups = {suites!r}\n"
        program += """
for i, paths in enumerate(groups):
 report = f"/tmp/qualification-{i}.xml"
 cmd = [sys.executable, "-m", "pytest", "-o", "addopts=", "-p", "no:cacheprovider", "--junitxml", report, *paths]
 print("RUN", cmd, flush=True)
 start = time.monotonic()
 subprocess.run(cmd, check=True, timeout=900)
 cases = ET.parse(report).findall(".//testcase")
 if not cases or any(case.find("skipped") is not None for case in cases):
  raise AssertionError("required qualification tests absent or skipped")
 print("VERIFIED", len(cases), "passed; zero skips; elapsed", round(time.monotonic()-start,2), flush=True)
"""
        docker(*argv, runtime_image, "-c", program)
        assert blobs() == source, "qualified source changed during proof"
        print("QUALIFIED_SOURCE stable", flush=True)
    finally:
        failures = []
        for kind, name in reversed(resources):
            result = subprocess.run(
                (
                    # Remove only this fixture's anonymous image volumes. The
                    # named socket volume stays until both clients are gone.
                    ["docker", "rm", "-f", "--volumes", name]
                    if kind == "container"
                    else ["docker", kind, "rm", name]
                ),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            if result.returncode:
                failures.append(kind)
        if failures:
            raise RuntimeError(f"Disposable cleanup failed: {failures}")
        print(
            "CLEANUP isolated containers, anonymous volumes, socket volume "
            "and internal network removed",
            flush=True,
        )


if __name__ == "__main__":
    main()
