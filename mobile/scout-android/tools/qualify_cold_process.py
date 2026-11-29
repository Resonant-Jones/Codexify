"""Run the Scout reply recovery proof on a dedicated emulator with fresh debug APKs."""

import argparse
import base64
import json
import queue
import re
import socket
import ssl
import subprocess
import tempfile
import threading
import uuid
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PACKAGE = "ai.resonantconstructs.codexify.scout"
RUNNER = f"{PACKAGE}.test/androidx.test.runner.AndroidJUnitRunner"
CASE = f"{PACKAGE}.ScoutConversationContinuityDeviceTest#recoverReplyAcrossProcessDeathWithHostFixture"
APP = Path(__file__).resolve().parents[1] / "app"
TASK = str(uuid.UUID(int=81))
QUESTION = "Fixture question"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class GuardianFixture(HTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), FixtureRequest)
        self.turn = None
        self.writes = []
        self.streams = 0
        self.readbacks = 0
        self.unexpected = []
        self.recovering = False


class FixtureRequest(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        fixture = self.server
        if not self.authorized():
            return self.reject(401)
        if self.path == "/api/projects":
            response = {"projects": []}
        elif self.path == "/api/chat/threads?limit=50&offset=0":
            response = {
                "ok": True,
                "threads": [{"id": 42, "title": "Fixture thread"}],
                "has_more": False,
            }
        elif self.path == "/api/chat/42/messages?limit=50&offset=0":
            rows = []
            if "message" in fixture.writes:
                rows.append(
                    {"id": 71, "thread_id": 42, "role": "user", "content": QUESTION}
                )
            if fixture.streams:
                fixture.readbacks += 1
                rows.append(
                    {
                        "id": 72,
                        "thread_id": 42,
                        "role": "assistant",
                        "turn_id": fixture.turn,
                        "content": "Persisted fixture assistant.",
                    }
                )
            response = {
                "ok": True,
                "messages": rows,
                "total": len(rows),
                "has_more": False,
            }
        elif self.path == "/api/chat/threads/42/tasks?limit=50&offset=0":
            rows = []
            if fixture.recovering and fixture.turn:
                locator = {"task_id": TASK, "turn_id": fixture.turn}
                if fixture.streams:
                    rows.append(
                        {
                            **locator,
                            "event_type": "task.completed",
                            "completed_message_id": 72,
                        }
                    )
                else:
                    rows.append({**locator, "state": "running"})
            response = {"ok": True, "thread_id": 42, "tasks": rows, "has_more": False}
        elif (
            self.path == f"/api/tasks/{TASK}/events?last_id=0-0"
            and fixture.recovering
            and not fixture.streams
        ):
            event = {"task_id": TASK, "thread_id": 42, "turn_id": fixture.turn}
            fixture.streams += 1
            return self.send_content(
                "text/event-stream",
                f"id: 11-0\nevent: task.completed\ndata: {json.dumps(event)}\n\n",
            )
        else:
            return self.reject(404)
        self.send_content("application/json", json.dumps(response))

    def do_POST(self):
        fixture = self.server
        if not self.authorized():
            return self.reject(401)
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 1024:
            return self.reject(400)
        body = json.loads(self.rfile.read(length))
        if self.path == "/api/chat/42/messages":
            if fixture.writes or body != {"role": "user", "content": QUESTION}:
                return self.reject(400)
            fixture.writes.append("message")
            return self.send_content(
                "application/json", '{"ok":true,"message":{"id":71,"thread_id":42}}'
            )
        if self.path == "/api/chat/42/complete":
            turn = body.get("turn_id")
            if (
                fixture.writes != ["message"]
                or body.keys() != {"turn_id"}
                or not re.fullmatch(r"[0-9a-f-]{36}", turn or "")
            ):
                return self.reject(400)
            fixture.turn = str(uuid.UUID(turn))
            fixture.writes.append("completion")
            # The fixture records acceptance before closing the connection.
            self.connection.shutdown(socket.SHUT_RDWR)
            return
        self.reject(404)

    def authorized(self):
        return (
            self.headers.get_all("Authorization")
            == ["Bearer fixture-process-continuity"]
            and self.headers.get("X-API-Key") is None
            and self.headers.get("X-Guardian-Account-Session") is None
        )

    def send_content(self, content_type, value):
        payload = value.encode()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(payload)

    def reject(self, status):
        self.server.unexpected.append(f"{self.command}: {status}")
        self.send_error(status)


@contextmanager
def fixture_server():
    with (
        tempfile.TemporaryDirectory(prefix="scout-cold-process-") as directory,
        GuardianFixture() as fixture,
    ):
        key, cert = Path(directory) / "key.pem", Path(directory) / "cert.pem"
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "ec",
                "-pkeyopt",
                "ec_paramgen_curve:P-256",
                "-nodes",
                "-keyout",
                key,
                "-out",
                cert,
                "-days",
                "1",
                "-subj",
                "/CN=Scout instrumented fixture",
                "-addext",
                "subjectAltName=IP:127.0.0.1",
            ],
            check=True,
            capture_output=True,
            timeout=15,
        )
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        fixture.socket = context.wrap_socket(fixture.socket, server_side=True)
        thread = threading.Thread(target=fixture.serve_forever, daemon=True)
        thread.start()
        try:
            encoded = base64.b64encode(
                ssl.PEM_cert_to_DER_cert(cert.read_text())
            ).decode()
            yield fixture, encoded
        finally:
            fixture.shutdown()
            thread.join()


def adb(base, *args, timeout=25, check=True):
    result = subprocess.run(
        [*base, *args], text=True, capture_output=True, timeout=timeout
    )
    if check:
        require(result.returncode == 0, result.stdout + result.stderr)
    return result.stdout.strip()


def instrumentation(base, phase, port, profile, certificate, *extras):
    return [
        *base,
        "shell",
        "am",
        "instrument",
        "-w",
        "-r",
        "-e",
        "class",
        CASE,
        "-e",
        "scout_cold_phase",
        phase,
        "-e",
        "scout_cold_port",
        port,
        "-e",
        "scout_cold_profile",
        profile,
        "-e",
        "scout_cold_certificate",
        certificate,
        *extras,
        RUNNER,
    ]


def wait_until_interrupted(process):
    lines = queue.Queue()

    def forward():
        for line in process.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=forward, daemon=True).start()
    output = []
    while (line := lines.get(timeout=40)) is not None:
        output.append(line)
        match = re.fullmatch(
            r"INSTRUMENTATION_STATUS: scout_cold_ready=(\d+),([0-9a-f-]{36})\s*", line
        )
        if match:
            return match.groups()
    raise RuntimeError(
        "The app exited before reporting the durable locator.\n" + "".join(output)
    )


def run_phase(command):
    result = subprocess.run(
        command, text=True, capture_output=True, timeout=50, check=True
    )
    require("OK (1 test)" in result.stdout, result.stdout + result.stderr)
    return result.stdout


def prove(base, fixture, certificate):
    port = adb(base, "reverse", "tcp:0", f"tcp:{fixture.server_port}")
    require(port.isdecimal(), "adb reverse did not allocate an emulator port")
    profile = str(uuid.uuid4())
    try:
        command = instrumentation(base, "interrupt", port, profile, certificate)
        with subprocess.Popen(
            command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        ) as process:
            try:
                old_pid, turn = wait_until_interrupted(process)
                require(
                    turn == fixture.turn,
                    "The pending journal turn differs from fixture acceptance",
                )
                require(
                    old_pid in adb(base, "shell", "pidof", PACKAGE).split(),
                    "Interrupt phase PID is absent",
                )
                adb(base, "shell", "am", "force-stop", PACKAGE)
                process.wait(timeout=15)
                require(
                    not adb(base, "shell", "pidof", PACKAGE, check=False),
                    "The app process survived force-stop",
                )
            finally:
                if process.poll() is None:
                    adb(base, "shell", "am", "force-stop", PACKAGE, check=False)
                    process.kill()

        fixture.recovering = True
        output = run_phase(
            instrumentation(
                base,
                "recover",
                port,
                profile,
                certificate,
                "-e",
                "scout_cold_previous_pid",
                old_pid,
                "-e",
                "scout_cold_turn",
                turn,
            )
        )
        recovered = re.search(
            r"^INSTRUMENTATION_STATUS: scout_cold_recovered=(\d+)$",
            output,
            re.MULTILINE,
        )
        require(
            recovered and recovered[1] != old_pid,
            "A different process did not report canonical readback",
        )
        require(
            fixture.writes == ["message", "completion"],
            f"Unexpected writes: {fixture.writes}",
        )
        require(
            fixture.streams == 1 and fixture.readbacks > 0,
            "Missing correlated stream or persisted readback",
        )
        require(
            not fixture.unexpected, f"Unexpected fixture requests: {fixture.unexpected}"
        )
        print(f"Force-stopped PID {old_pid}; recovered in PID {recovered[1]}")
        print(f"Recovered turn {turn} and task {TASK}")
        print(
            f"Observed 1 message, 1 completion, 1 task stream, {fixture.readbacks} persisted readback(s)"
        )
    except Exception as error:
        raise RuntimeError(
            f"Fixture observed writes={fixture.writes}, streams={fixture.streams}, unexpected={fixture.unexpected}"
        ) from error
    finally:
        try:
            run_phase(instrumentation(base, "cleanup", port, profile, certificate))
            print("Removed the isolated fixture records")
        finally:
            adb(base, "reverse", "--remove", f"tcp:{port}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default="adb")
    parser.add_argument(
        "--serial", required=True, help="Serial of a dedicated emulator"
    )
    args = parser.parse_args()
    require(
        re.fullmatch(r"emulator-\d+", args.serial),
        "This proof only runs on an explicit emulator",
    )
    base = [args.adb, "-s", args.serial]
    require(adb(base, "get-state") == "device", "Emulator is unavailable")
    adb(base, "install", "-r", str(APP / "build/outputs/apk/debug/app-debug.apk"))
    adb(
        base,
        "install",
        "-r",
        "-t",
        str(APP / "build/outputs/apk/androidTest/debug/app-debug-androidTest.apk"),
    )
    with fixture_server() as (fixture, certificate):
        prove(base, fixture, certificate)


if __name__ == "__main__":
    main()
