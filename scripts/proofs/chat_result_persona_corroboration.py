"""Exercise both controls on a disposable, authenticated, local-only installation.

Run as a module from the repository root with no other queue consumer or inference
traffic. Supply the installation's normal environment, G01B_ACCOUNT_TOKEN for a
synthetic account, and the local provider's append-only inference access log.
The regex must match one completed inference POST per line, excluding health,
model discovery and embeddings. The driver prints sanitized evidence only.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import requests


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def loopback(url):
    return urlsplit(url).hostname in {"localhost", "127.0.0.1", "::1"}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument(
        "--installation", required=True, help="Disposable local install/profile label"
    )
    parser.add_argument("--provider-log", type=Path, required=True)
    parser.add_argument(
        "--inference-line",
        required=True,
        help="Regex identifying completed inference POSTs",
    )
    args = parser.parse_args()
    from guardian.command_bus.loopback_http_adapter import resolve_loopback_base
    from guardian.core.config import get_settings
    from guardian.core.db import (
        get_chat_completion_attempt_by_task_id,
        read_completed_persona_attribution,
    )
    from guardian.core.pgdb import PgDB
    from guardian.queue.redis_queue import dequeue
    from guardian.tasks.types import PersonaSelectionSnapshot, task_from_dict
    from guardian.workers import chat_worker as worker

    settings = get_settings()
    require(
        settings.CODEXIFY_LOCAL_ONLY_MODE and settings.LLM_PROVIDER == "local",
        "Local-only profile required",
    )
    require(
        loopback(settings.LOCAL_BASE_URL) and loopback(args.api),
        "Loopback inference and API required",
    )
    require(
        args.api.rstrip("/") == resolve_loopback_base().rstrip("/"),
        "Capture relay API differs",
    )
    database = os.environ["DATABASE_URL"]
    require(
        loopback(database) and loopback(os.environ["REDIS_URL"]),
        "Disposable loopback services required",
    )
    require(
        bool(os.environ.get("G01B_ACCOUNT_TOKEN", "").strip()),
        "Synthetic account token required",
    )
    pattern = re.compile(args.inference_line)
    session = requests.Session()
    session.trust_env = False
    session.headers.update(
        {
            "Authorization": "Bearer " + os.environ["G01B_ACCOUNT_TOKEN"],
            "X-API-Key": settings.GUARDIAN_API_KEY,
        }
    )

    def api(method, path, **kwargs):
        response = session.request(
            method,
            args.api.rstrip("/") + path,
            timeout=30,
            allow_redirects=False,
            **kwargs,
        )
        require(
            200 <= response.status_code < 300,
            f"{method} {path} returned {response.status_code}",
        )
        return response.json()

    def enqueue(thread):
        message = api(
            "POST",
            f"/api/chat/{thread}/messages",
            json={"role": "user", "content": "Reply with a short greeting."},
        )
        receipt = api(
            "POST",
            f"/api/chat/{thread}/complete",
            json={
                "expected_message_id": message["message"]["id"],
                "depth_mode": "shallow",
            },
            headers={"X-Provider-Request-Inspection": "true"},
        )
        payload = dequeue(worker.QUEUE_NAME, block=False)
        require(
            payload and payload["task_id"] == receipt["task_id"],
            "Dedicated queue did not yield admitted task",
        )
        task = task_from_dict(payload)
        require(
            task.thread_id == thread and task.request_id == receipt["request_id"],
            "Queue identity differs",
        )
        return task

    worker._initialize_worker()
    suffix = uuid.uuid4().hex
    profile = "g01b-" + suffix
    marker1, marker2 = "LENS_ONE_" + suffix, "LENS_TWO_" + suffix
    thread = api("POST", "/api/chat/threads", json={"title": profile})["id"]
    profile_path = "/api/persona-profiles"
    api(
        "POST",
        profile_path,
        json={
            "id": profile,
            "name": "Synthetic lens",
            "system_prompt": marker1,
            "model_provider": "local",
            "model_id": args.model,
            "temperature": 0.2,
        },
    )

    def select():
        api(
            "PATCH",
            f"/api/chat/{thread}/profile",
            json={"profile_id": profile, "canonical_lens_only": True},
        )

    select()
    positive = enqueue(thread)
    require(
        positive.persona_selection_snapshot == PersonaSelectionSnapshot(profile, 1),
        "Missing revision one admission",
    )
    api(
        "PATCH",
        profile_path + "/" + profile,
        json={"system_prompt": marker2, "expected_revision": 1},
    )
    select()

    def run(task):
        with args.provider_log.open(encoding="utf-8") as log:
            initial = os.fstat(log.fileno())
            log.seek(0, 2)
            worker._run_chat_task(task)
            final = args.provider_log.stat()
            require(
                (initial.st_dev, initial.st_ino) == (final.st_dev, final.st_ino)
                and final.st_size >= initial.st_size,
                "Provider log rotated during control",
            )
            delta = sum(1 for line in log if pattern.search(line))
        repo = PgDB(database)
        try:
            row = get_chat_completion_attempt_by_task_id(repo, task.task_id)
            require(
                row
                and row["request_id"] == task.request_id
                and row["turn_id"] == task.turn_id,
                "Fresh attempt differs",
            )
            witness = read_completed_persona_attribution(
                repo,
                account_id=task.user_id,
                thread_id=thread,
                request_id=task.request_id,
            )
            from sqlalchemy import text

            with repo._sa_engine.connect() as conn:
                results = conn.execute(
                    text("""
                    SELECT m.id, length(m.content) AS chars FROM chat_messages m
                    WHERE m.thread_id=:thread AND m.role='assistant'
                """),
                    {"thread": thread},
                ).all()
        finally:
            repo._sa_engine.dispose()
        return delta, row, witness, results

    count, admitted, witness, results = run(positive)
    require(
        count == 1 and witness and len(results) == 1 and results[0].chars > 0,
        "Positive count, result or witness differs",
    )
    require(
        results[0].id == witness["message_id"] == admitted["completed_message_id"],
        "Exact assistant link differs",
    )
    require(
        witness["profile_id"] == profile and witness["profile_revision"] == 1,
        "Fresh reader differs",
    )
    capture = api(
        "GET", f"/api/chat/{thread}/debug/provider-requests/{positive.task_id}"
    )
    complete = [
        item for item in capture["captures"] if item["completeness"] == "COMPLETE"
    ]
    require(len(complete) == 1, "Expected one complete consented dispatch capture")
    entry = complete[0]
    require(
        (entry["request_id"], entry["task_id"], entry["attempt_id"])
        == (positive.request_id, positive.task_id, positive.attempt_id),
        "Capture identity differs",
    )
    body = entry["request_json"]
    messages = json.dumps(body.get("messages"))
    require(
        marker1 in messages and marker2 not in messages,
        "Captured input differs from resolved revision",
    )
    sampling = body.get("temperature", (body.get("options") or {}).get("temperature"))
    require(
        entry["provider"] == "local"
        and body["model"] == args.model
        and sampling == 0.2,
        "Effective inference parameters differ",
    )

    negative = enqueue(thread)
    require(
        negative.persona_selection_snapshot == PersonaSelectionSnapshot(profile, 2),
        "Missing revision two admission",
    )
    negative.persona_selection_snapshot = PersonaSelectionSnapshot(profile, 1)
    zero, refused, missing, after = run(negative)
    require(
        zero == 0
        and refused["terminal_event_type"] == "task.failed"
        and missing is None
        and refused["completed_message_id"] is None
        and after == results,
        "Mismatch control differs",
    )
    print(
        json.dumps(
            {
                "installation": args.installation,
                "source_sha": subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip(),
                "positive": {
                    "thread_id": thread,
                    "task_id": positive.task_id,
                    "request_id": positive.request_id,
                    "turn_id": positive.turn_id,
                    "attempt_id": positive.attempt_id,
                    "provider_requests": count,
                    "accepted": [
                        profile,
                        admitted["accepted_persona_attribution"]["profile_revision"],
                    ],
                    "resolved": [witness["profile_id"], witness["profile_revision"]],
                    "message_id": results[0].id,
                    "response_chars": results[0].chars,
                    "provider": entry["provider"],
                    "model": body["model"],
                    "temperature": sampling,
                    "marker_sha256": digest(marker1),
                    "payload_sha256": digest(entry["raw_json"]),
                },
                "negative": {
                    "task_id": negative.task_id,
                    "request_id": negative.request_id,
                    "turn_id": negative.turn_id,
                    "attempt_id": negative.attempt_id,
                    "provider_requests": zero,
                    "outcome": refused["terminal_event_type"],
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
