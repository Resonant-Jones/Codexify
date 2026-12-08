"""Internal Command Bus operation for one admitted Notion import attempt."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from guardian.command_bus.contracts import CommandSpec, InvokeArguments

COMMAND_ID = "internal::guardian.structured_import.acquire"


@dataclass
class StructuredImportWorkerContext:
    """Ephemeral worker-only context; never serialized into InvokeRequest."""

    db: Any
    app: Any
    job_id: str
    attempt_generation: int
    acquired: Any = None
    stage_for_publication: bool = False


def build_command_specs() -> list[CommandSpec]:
    return [
        CommandSpec(
            command_id=COMMAND_ID,
            aliases=[],
            layer="internal",
            method="INTERNAL",
            path_template="",
            operation_id=None,
            risk="read_only",
            effect="read",
            idempotency="safe",
            approval_mode="none",
            open_world=True,
            justification=(
                "Acquires the explicit selection of one currently authorized, "
                "durably admitted Notion structured-import worker attempt."
            ),
            input_schema={
                "path_params": _empty(),
                "query": _empty(),
                "headers": _empty(),
                "body": {
                    "type": "object",
                    "properties": {
                        "job_id": {"type": "string", "minLength": 1, "maxLength": 36},
                        "attempt_generation": {
                            "type": "integer",
                            "minimum": 1,
                        },
                    },
                    "required": ["job_id", "attempt_generation"],
                    "additionalProperties": False,
                },
            },
        )
    ]


def execute(
    *,
    arguments: InvokeArguments,
    auth_subject: str | None,
    context: StructuredImportWorkerContext | None,
) -> dict[str, Any]:
    if context is None:
        raise PermissionError(
            "Structured import acquisition requires a trusted worker attempt"
        )
    body = arguments.body
    if not isinstance(body, dict) or set(body) != {"job_id", "attempt_generation"}:
        raise ValueError("Invalid structured import command arguments")
    if (
        body["job_id"] != context.job_id
        or body["attempt_generation"] != context.attempt_generation
        or isinstance(body["attempt_generation"], bool)
        or not isinstance(body["attempt_generation"], int)
    ):
        raise PermissionError(
            "Command arguments do not match the fenced worker attempt"
        )

    from guardian.services.structured_content_ingestion import (
        acquire_admitted_notion_content,
    )

    captured = acquire_admitted_notion_content(
        app=context.app,
        db=context.db,
        job_id=context.job_id,
        attempt_generation=context.attempt_generation,
        auth_subject=str(auth_subject or ""),
        stage_private=context.stage_for_publication,
    )
    context.acquired = captured
    # CommandRun stores only bounded coverage evidence. The normalized source
    # content stays in the ephemeral worker context for the next authorized
    # in-process stage and never becomes a second durable document surface.
    result = {
        "job_id": context.job_id,
        "attempt_generation": context.attempt_generation,
        "traversal_complete": bool(captured.coverage.traversal_complete),
        "capture_complete": bool(captured.coverage.capture_complete),
        "normalization_complete": captured.normalized is not None,
        "request_count": int(captured.coverage.requests),
        "bytes_read": int(captured.coverage.bytes_read),
    }
    if context.stage_for_publication:
        if not captured.stage_manifest:
            raise RuntimeError("Private structured import staging did not complete")
        result["staging_complete"] = True
        result["document_count"] = len(captured.stage_manifest.get("body_files") or [])
        result["attachment_count"] = len(
            captured.stage_manifest.get("attachment_outcomes") or []
        )
    return result


def _empty() -> dict[str, Any]:
    return {"type": "object", "properties": {}, "required": []}
