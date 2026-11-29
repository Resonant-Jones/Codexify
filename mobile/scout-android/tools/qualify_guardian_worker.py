"""Exercise Scout process recovery through an isolated Guardian API and chat worker."""

import argparse
import base64
import json
import queue
import re
import secrets
import subprocess
import tempfile
import threading
import time
import uuid
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from qualify_cold_process import APP, PACKAGE, RUNNER, adb, require, run_phase
from qualify_guardian_account import (
    data_services,
    docker,
    guardian_environment,
    launch_guardian,
    migrate_database,
    wait_until_ready,
)

DEVICE_CLASS = f"{PACKAGE}.ScoutGuardianAccountDeviceTest"
RECOVERY_CASE = (
    f"{DEVICE_CLASS}#reconnectsToTheSameGuardianWorkerReplyAfterProcessDeath"
)
CANCEL_CASE = f"{DEVICE_CLASS}#observesTheCancelledGuardianWorkerReplyWithoutAddingAnAssistantMessage"
PERSONAL_CASE = f"{DEVICE_CLASS}#personalNodeKeyInSettingsRecoversTheSameWorkerReplyAfterProcessDeath"
PERSONAL_OWNER = "local"
INSPECT_CASE = f"{DEVICE_CLASS}#followsTheOwnedGuardianFeedReceiptIntoThreadInspector"
WIDGET_CASE = f"{DEVICE_CLASS}#savesAndLaunchesTheSameGuardianWidgetRevisions"
STATUS_CASE = f"{DEVICE_CLASS}#refreshesGuardianStatusAsTheAvailableModelChanges"
MODEL = "scout-fixture"
UNSELECTED_MODEL = "scout-unselected-fixture"
QUESTION = "Scout worker fixture question"
REPLY = "Scout worker fixture reply."
WIDGET_TITLES = ("Scout fixture player", "Scout updated player")
WIDGET_CONTROLS = ("First revision control", "Second revision control")


def widget_artifact(index):
    return {
        "version": 1,
        "kind": "sandbox",
        "title": WIDGET_TITLES[index],
        "layout": "compact",
        "html": f"<button id='go'>{WIDGET_CONTROLS[index]}</button>",
        "js": "document.getElementById('go').onclick = function () { this.disabled = true; };",
    }


def widget_reply():
    markers = []
    for index in range(len(WIDGET_TITLES)):
        artifact = json.dumps(widget_artifact(index), separators=(",", ":")).encode()
        encoded = base64.urlsafe_b64encode(artifact).decode().rstrip("=")
        markers.append(f"<!-- cfy-ui:{encoded} -->")
    return "\n\n".join([REPLY, *markers])


class ModelFixture(ThreadingHTTPServer):
    def __init__(self, reply):
        super().__init__(("127.0.0.1", 0), ModelRequest)
        self.release = threading.Event()
        self.configured_model_missing = threading.Event()
        self.reply = reply
        self.requests = []


class ModelRequest(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):
        pass

    def do_GET(self):
        advertised_model = (
            UNSELECTED_MODEL if self.server.configured_model_missing.is_set() else MODEL
        )
        responses = {
            "/v1/models": {
                "object": "list",
                "data": [{"id": advertised_model, "object": "model"}],
            },
            "/api/tags": {
                "models": [{"name": advertised_model, "model": advertised_model}]
            },
            "/health": {"status": "ok"},
            "/healthz": {"status": "ok"},
        }
        value = responses.get(self.path)
        if value is None:
            return self.send_error(404)
        body = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 100_000:
            return self.send_error(400)
        request = json.loads(self.rfile.read(length))
        task = self.headers.get("X-Codexify-Task-ID")
        self.server.requests.append(task)
        if (
            self.path != "/v1/chat/completions"
            or request.get("model") != MODEL
            or not request.get("stream")
            or not any(
                QUESTION in str(message.get("content"))
                for message in request.get("messages", [])
            )
        ):
            return self.send_error(400)

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Connection", "close")
        self.end_headers()
        self.chunk(self.event({"role": "assistant", "content": "Scout worker "}))
        if not self.server.release.wait(65):
            return
        self.chunk(
            self.event({"content": self.server.reply.removeprefix("Scout worker ")})
            + self.event({}, "stop")
            + b"data: [DONE]\n\n"
        )
        self.wfile.write(b"0\r\n\r\n")

    def chunk(self, body):
        self.wfile.write(f"{len(body):x}\r\n".encode() + body + b"\r\n")
        self.wfile.flush()

    def event(self, delta, finish_reason=None):
        value = {
            "id": "scout-model-proof",
            "object": "chat.completion.chunk",
            "model": MODEL,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
        }
        return f"data: {json.dumps(value)}\n\n".encode()


def launch_model(cleanup, reply=REPLY):
    model = ModelFixture(reply)
    thread = threading.Thread(target=model.serve_forever, daemon=True)
    thread.start()
    cleanup.callback(model.server_close)
    cleanup.callback(model.shutdown)
    cleanup.callback(model.release.set)
    return model


def start_worker(cleanup, python, scratch, env):
    path = scratch / "worker.log"
    with path.open("w") as log:
        worker = subprocess.Popen(
            [python, "-m", "guardian.workers.chat_worker"],
            cwd=scratch,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )

    def stop():
        if worker.poll() is None:
            worker.terminate()
            try:
                worker.wait(timeout=8)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait(timeout=5)

    def ready():
        require(worker.poll() is None, "Guardian worker exited during startup")
        return "[chat-worker] started queue=" in path.read_text()

    cleanup.callback(stop)
    wait_until_ready(ready, "Guardian chat worker")


class Instrumentation:
    def __init__(self, process):
        self.output = []
        self.lines = queue.Queue()
        self.process = process

        def read():
            for line in process.stdout:
                self.lines.put(line)
            self.lines.put(None)

        threading.Thread(target=read, daemon=True).start()

    def read_until(self, marker=None, timeout=42):
        deadline = time.monotonic() + timeout
        while deadline > time.monotonic():
            try:
                line = self.lines.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                break
            if line is None:
                if marker is None:
                    require("OK (1 test)" in "".join(self.output), "".join(self.output))
                    return
                break
            self.output.append(line)
            if marker is not None and line.startswith(
                f"INSTRUMENTATION_STATUS: {marker}="
            ):
                return line.rstrip().split("=", 1)[1]
        raise RuntimeError(
            f"Missing instrumentation outcome {marker or 'success'}\n"
            + "".join(self.output)
        )


@contextmanager
def instrumentation(base, command):
    with subprocess.Popen(
        command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    ) as process:
        try:
            yield Instrumentation(process)
        finally:
            if process.poll() is None:
                adb(base, "shell", "am", "force-stop", PACKAGE, check=False)
                if process.poll() is None:
                    process.kill()


def query(pg, sql):
    return docker(
        "exec",
        pg,
        "psql",
        "-U",
        "scout",
        "-d",
        "scout",
        "-v",
        "ON_ERROR_STOP=1",
        "-Atc",
        sql,
    )


def verify_database(
    pg, thread, turn, task, assistant, expected_reply=REPLY, *, personal=False
):
    result = query(
        pg,
        """
        SELECT json_build_object(
            'rows', (SELECT json_agg(json_build_array(id, role, content, thread_id)
                                      ORDER BY id) FROM chat_messages),
            'attempts', (SELECT json_agg(json_build_array(thread_id, turn_id, backend_task_id, completed_message_id,
                          accepted_at IS NOT NULL,
                          (SELECT user_id FROM chat_threads WHERE id = a.thread_id),
                          accepted_account_id))
                          FROM chat_completion_attempts a),
            'owners_match', (SELECT bool_and(m.user_id = t.user_id)
                             FROM chat_threads t JOIN chat_messages m ON t.id = m.thread_id));
    """,
    )
    proof = json.loads(result)
    attempts = proof["attempts"]
    require(
        len(attempts or []) == 1
        and attempts[0][:5] == [thread, turn, task, assistant, True],
        "The durable acceptance or completed message binding differs",
    )
    owner, accepted_account = attempts[0][5:]
    if personal:
        require(
            owner == PERSONAL_OWNER and accepted_account is None,
            "The local operator's completion has a wrong owner or an unexpected authenticated account binding",
        )
    else:
        require(
            isinstance(owner, str)
            and owner.startswith("scout-android-worker-")
            and owner == accepted_account,
            "The persisted thread and completion must belong to the same Guardian account",
        )
    user, reply = proof["rows"]
    require(
        user[1:] == ["user", QUESTION, thread]
        and reply == [assistant, "assistant", expected_reply, thread]
        and proof["owners_match"] is True,
        "The transcript differs from the account-owned assistant reply",
    )
    print(
        f"PostgreSQL matched thread {thread}, user row {user[0]}, assistant row {assistant}, and one attempt",
        flush=True,
    )


def verify_widget(pg, output, thread, assistant):
    result = re.search(
        r"^INSTRUMENTATION_STATUS: scout_guardian_widget=(sw_[A-Za-z0-9_-]+)$",
        output,
        re.MULTILINE,
    )
    require(result, "The Android widget test did not report its canonical identity")
    widget_id = result[1]
    raw = query(
        pg,
        """
        SELECT json_agg(json_build_array(
                   w.widget_id, w.name, w.current_revision, w.owner_user_id = a.accepted_account_id,
                   r.revision, r.edit_base_revision, (r.creation_context->>'artifact_index')::int,
                   (r.provenance_snapshot->>'source_thread_id')::int,
                   (r.provenance_snapshot->>'source_message_id')::int,
                   r.provenance_snapshot->>'completion_attempt_request_id' = a.request_id,
                   r.provenance_snapshot->>'provenance_classification', r.artifact_snapshot
               ) ORDER BY r.revision)
          FROM saved_widgets w
          JOIN saved_widget_revisions r ON r.widget_id = w.widget_id
          CROSS JOIN chat_completion_attempts a;
    """,
    )
    expected = [
        [
            widget_id,
            WIDGET_TITLES[0],
            2,
            True,
            index + 1,
            base,
            index,
            thread,
            assistant,
            True,
            "server_proven_accepted_attempt",
            widget_artifact(index),
        ]
        for index, base in enumerate((None, 1))
    ]
    require(
        json.loads(raw) == expected,
        "The durable widget snapshots, edit base, owner, or source provenance differ",
    )
    print(
        f"PostgreSQL matched widget {widget_id}, immutable revisions 1 and 2, and its accepted source message {assistant}.",
        flush=True,
    )


def prove(
    base,
    cleanup,
    pg,
    model,
    port,
    certificate,
    inspect,
    widgets,
    status,
    *,
    personal_key=None,
):
    android_port = adb(base, "reverse", "tcp:0", f"tcp:{port}")
    require(android_port.isdecimal(), "ADB reverse did not allocate an emulator port")
    cleanup.callback(adb, base, "reverse", "--remove", f"tcp:{android_port}")
    profile = str(uuid.uuid4())

    def command(phase, *, case=None, **fields):
        props = {
            "scout_guardian_port": android_port,
            "scout_guardian_certificate": certificate,
            "scout_worker_profile": profile,
            "scout_worker_phase": phase,
            "scout_worker_widgets": str(widgets).lower(),
        }
        if personal_key is not None:
            props["scout_worker_personal"] = "true"
            if phase == "interrupt":
                props["scout_worker_fixture_key"] = personal_key
        props.update(
            {f"scout_worker_{name}": str(value) for name, value in fields.items()}
        )
        extra = [
            argument for key, value in props.items() for argument in ("-e", key, value)
        ]
        selected_case = case or (
            PERSONAL_CASE if personal_key is not None else RECOVERY_CASE
        )
        return [
            *base,
            "shell",
            "am",
            "instrument",
            "-w",
            "-r",
            "-e",
            "class",
            selected_case,
            *extra,
            RUNNER,
        ]

    def clean_device():
        owner = (
            f"user_id = '{PERSONAL_OWNER}'"
            if personal_key is not None
            else "user_id LIKE 'scout-android-worker-%'"
        )
        thread = query(
            pg,
            f"SELECT id FROM chat_threads WHERE {owner} AND title = 'Scout worker fixture question';",
        )
        fields = {"thread": thread} if thread.isdecimal() else {}
        run_phase(command("cleanup", **fields))

    cleanup.callback(clean_device)
    with instrumentation(base, command("interrupt")) as first:
        old_pid, thread, turn, task = first.read_until(
            "scout_worker_interrupted"
        ).split(",")
        require(
            model.requests == [task],
            "The streaming model did not receive exactly that task",
        )
        require(
            old_pid in adb(base, "shell", "pidof", PACKAGE).split(),
            "First Scout PID is absent",
        )
        adb(base, "shell", "am", "force-stop", PACKAGE)
        first.process.wait(timeout=15)
        require(
            not adb(base, "shell", "pidof", PACKAGE, check=False),
            "Scout process survived force-stop",
        )

    with instrumentation(
        base,
        command("recover", thread=thread, turn=turn, task=task, previous_pid=old_pid),
    ) as second:
        new_pid = second.read_until("scout_worker_reconnected")
        require(
            new_pid != old_pid
            and new_pid in adb(base, "shell", "pidof", PACKAGE).split(),
            "The same task did not stream in a new process",
        )
        require(
            query(pg, "SELECT count(*) FROM chat_messages WHERE role = 'assistant';")
            == "0",
            "The assistant row exists before releasing the provider",
        )
        model.release.set()
        assistant = int(second.read_until("scout_worker_saved"))
        if personal_key is not None:
            require(
                second.read_until("scout_worker_personal_denied") == "401",
                "Guardian did not deny the anonymous thread read after key removal",
            )
        second.read_until()
        second.process.wait(timeout=15)

    print(
        f"Force-stopped PID {old_pid}; PID {new_pid} resumed task {task}, turn {turn}",
        flush=True,
    )
    if inspect:
        output = run_phase(
            command("inspect", case=INSPECT_CASE, thread=thread, task=task)
        )
        trace = re.search(
            r"^INSTRUMENTATION_STATUS: scout_inspector_trace=(available=(?:true|false),provenance=(?:true|false))$",
            output,
            re.MULTILINE,
        )
        require(trace, "The Inspector test did not record Guardian's trace disposition")
        print(
            f"Guardian Feed opened the owned receipt and Inspector trace ({trace[1]}).",
            flush=True,
        )
        print(
            "The other account saw an empty Feed and Guardian denied its trace request.",
            flush=True,
        )
    if widgets:
        output = run_phase(
            command("widgets", case=WIDGET_CASE, thread=thread, assistant=assistant)
        )
        verify_widget(pg, output, int(thread), assistant)
    if status:
        with instrumentation(base, command("status", case=STATUS_CASE)) as diagnostics:
            catalog_label = diagnostics.read_until("scout_diagnostics_catalog")
            require(
                diagnostics.read_until("scout_diagnostics_healthy") == "ok",
                "Expected healthy model inventory",
            )
            print(
                f"Server Status displayed Guardian's catalog label {catalog_label}.",
                flush=True,
            )
            model.configured_model_missing.set()
            require(
                diagnostics.read_until("scout_diagnostics_missing") == "down",
                "Expected missing model inventory",
            )
            model.configured_model_missing.clear()
            require(
                diagnostics.read_until("scout_diagnostics_restored")
                == "ok,missing_session_no_dispatch",
                "The model did not recover or an uncredentialed profile dispatched",
            )
            diagnostics.read_until()
            diagnostics.process.wait(timeout=15)
        print(
            "Server Status kept core reachability separate while LLM health changed ok → down → ok.",
            flush=True,
        )
        print(
            "The uncredentialed profile showed auth guidance without an outgoing request.",
            flush=True,
        )
    require(model.requests == [task], "Inference was replayed")
    verify_database(
        pg,
        int(thread),
        turn,
        task,
        assistant,
        model.reply,
        personal=personal_key is not None,
    )
    if personal_key is not None:
        print(
            "X-API-Key alone authorized the local journey. Removing the key caused HTTP 401 and cleared the open thread.",
            flush=True,
        )


def prove_cancellation(base, cleanup, pg, model, port, certificate):
    android_port = adb(base, "reverse", "tcp:0", f"tcp:{port}")
    require(android_port.isdecimal(), "ADB reverse did not allocate an emulator port")
    cleanup.callback(adb, base, "reverse", "--remove", f"tcp:{android_port}")
    command = [
        *base,
        "shell",
        "am",
        "instrument",
        "-w",
        "-r",
        "-e",
        "class",
        CANCEL_CASE,
        "-e",
        "scout_worker_phase",
        "cancel",
        "-e",
        "scout_guardian_port",
        android_port,
        "-e",
        "scout_guardian_certificate",
        certificate,
        RUNNER,
    ]
    with instrumentation(base, command) as device:
        raw_thread, turn, task, raw_user = device.read_until(
            "scout_worker_cancel_requested"
        ).split(",")
        thread, user = int(raw_thread), int(raw_user)
        require(
            model.requests == [task],
            "Cancellation did not target the single active provider stream",
        )
        require(
            query(pg, "SELECT count(*) FROM chat_messages WHERE role = 'assistant';")
            == "0",
            "The assistant row was persisted before the provider was released",
        )
        model.release.set()
        require(
            device.read_until("scout_worker_cancel_observed") == task,
            "Scout settled a different task",
        )
        device.read_until()
        device.process.wait(timeout=15)

    proof = json.loads(
        query(
            pg,
            """
        SELECT json_build_object(
            'messages', (SELECT json_agg(json_build_array(m.id, m.thread_id, m.role, m.content,
                            m.user_id = t.user_id))
                         FROM chat_messages m JOIN chat_threads t ON t.id = m.thread_id),
            'attempts', (SELECT json_agg(json_build_array(a.thread_id, a.turn_id, a.backend_task_id,
                            a.terminal_event_type, a.completed_message_id, a.accepted_at IS NOT NULL,
                            a.accepted_account_id = t.user_id AND t.user_id LIKE 'scout-android-cancel-owner-%'))
                         FROM chat_completion_attempts a JOIN chat_threads t ON t.id = a.thread_id));
    """,
        )
    )
    require(
        proof["messages"] == [[user, thread, "user", QUESTION, True]],
        "The cancelled thread did not retain exactly the original account-owned user message",
    )
    require(
        proof["attempts"] == [[thread, turn, task, "task.cancelled", None, True, True]],
        "The accepted task, account or durable cancellation outcome differs",
    )
    require(model.requests == [task], "Scout replayed inference after cancellation")
    print(
        f"Guardian denied the other account. Scout observed cancellation of task {task} and reopened thread {thread}.",
        flush=True,
    )
    print(
        f"PostgreSQL matched the cancelled attempt to original user row {user}, with zero assistant rows.",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--python",
        required=True,
        help="Python executable with the existing Guardian dependencies",
    )
    parser.add_argument("--adb", default="adb")
    parser.add_argument(
        "--serial", required=True, help="Serial of a dedicated emulator"
    )
    parser.add_argument(
        "--inspect",
        action="store_true",
        help="Also exercise Guardian Feed and Thread Inspector",
    )
    parser.add_argument(
        "--widgets",
        action="store_true",
        help="Generate, save and launch two widget revisions",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Exercise Server Status across model inventory changes",
    )
    journeys = parser.add_mutually_exclusive_group()
    journeys.add_argument(
        "--personal-node",
        action="store_true",
        help="Exercise the single-user API-key lane on the read-only Scout render AVD",
    )
    journeys.add_argument(
        "--cancel",
        action="store_true",
        help="Observe an account-owned Guardian worker cancellation",
    )
    args = parser.parse_args()
    if (args.personal_node or args.cancel) and (
        args.inspect or args.widgets or args.status
    ):
        parser.error(
            "--personal-node and --cancel run separate journeys from the completion checks"
        )
    require(
        re.fullmatch(r"emulator-\d+", args.serial),
        "This proof only runs on an explicit emulator",
    )
    python = str(Path(args.python).expanduser().absolute())
    base = [args.adb, "-s", args.serial]
    require(adb(base, "get-state") == "device", "Emulator is unavailable")
    if args.personal_node or args.cancel:
        name = adb(base, "emu", "avd", "name").splitlines()
        require(
            name and name[0] == "scout-api35-render-proof",
            "Use the dedicated Scout render proof AVD in read-only mode",
        )
    adb(base, "install", "-r", str(APP / "build/outputs/apk/debug/app-debug.apk"))
    adb(
        base,
        "install",
        "-r",
        "-t",
        str(APP / "build/outputs/apk/androidTest/debug/app-debug-androidTest.apk"),
    )

    with (
        tempfile.TemporaryDirectory(prefix="scout-guardian-worker-") as root,
        ExitStack() as cleanup,
    ):
        scratch = Path(root)
        password = secrets.token_hex(20)
        pg, db_port, redis_port = data_services(cleanup, password)
        env = guardian_environment(scratch, db_port, redis_port, password)
        personal_key = env["GUARDIAN_API_KEY"] if args.personal_node else None
        if args.personal_node:
            env.update(
                GUARDIAN_AUTH_MODE="local",
                CODEXIFY_MULTI_USER_ENABLED="false",
                CODEXIFY_SINGLE_USER_ID=PERSONAL_OWNER,
            )
        model = launch_model(cleanup, widget_reply() if args.widgets else REPLY)
        model_url = f"http://127.0.0.1:{model.server_port}"
        env.update(
            LOCAL_BASE_URL=f"{model_url}/v1",
            LOCAL_CHAT_MODEL=MODEL,
            LOCAL_MODEL_NAME=MODEL,
            VAULTNODE_BASE_URL=model_url,
            LOCAL_COMPAT_FIRST="1",
            CODEXIFY_LOCAL_DOCKER_FALLBACK_ENABLED="0",
            CODEXIFY_ASSISTANT_MESSAGE_AUDIO_AUTOGENERATE="false",
        )
        migrate_database(python, scratch, env, pg)
        if args.personal_node:
            # Startup seeding is disabled for the fixture. Bootstrap only the canonical local owner.
            subprocess.run(
                [
                    python,
                    "-c",
                    "from guardian.core.user_manager import get_or_create_default_user; get_or_create_default_user()",
                ],
                cwd=scratch,
                env=env,
                check=True,
                capture_output=True,
                timeout=25,
            )
            require(
                query(pg, "SELECT id FROM users WHERE id = 'local';") == PERSONAL_OWNER,
                "Guardian did not bootstrap the local owner in the disposable database",
            )
        port, certificate = launch_guardian(cleanup, python, scratch, env)
        start_worker(cleanup, python, scratch, env)
        try:
            if args.cancel:
                prove_cancellation(base, cleanup, pg, model, port, certificate)
            else:
                prove(
                    base,
                    cleanup,
                    pg,
                    model,
                    port,
                    certificate,
                    args.inspect,
                    args.widgets,
                    args.status,
                    personal_key=personal_key,
                )
        except (RuntimeError, subprocess.SubprocessError) as exc:
            if personal_key is None:
                raise
            raise RuntimeError(
                str(exc).replace(personal_key, "[fixture key]")
            ) from None
    print("Removed the fixture credentials, reverse mapping and isolated services")


if __name__ == "__main__":
    main()
