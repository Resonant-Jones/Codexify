"""Dispatch for every internal (non-HTTP) command-bus command.

The command bus has two kinds of internal command:

* the Codex Runner preflight bridge (``internal::guardian.codex_runner.*``),
  which exists to drive an external preflight binary; and
* the native tool family (``native::*``), which executes in process.

Both are dispatched here so that :mod:`guardian.command_bus.invoke` keeps a
single internal branch and one set of run bookkeeping.
"""

from __future__ import annotations

from typing import Any

from guardian.codex_runner_bridge.command_bus import execute_guardian_bridge_command
from guardian.command_bus.contracts import InvokeArguments
from guardian.command_bus.trusted_worker_structured_import import (
    COMMAND_ID as STRUCTURED_IMPORT_COMMAND_ID,
)
from guardian.command_bus.trusted_worker_structured_import import (
    StructuredImportWorkerContext,
)
from guardian.command_bus.trusted_worker_structured_import import (
    execute as execute_structured_import,
)
from guardian.native_tools.dispatch import execute_native_command, is_native_command

__all__ = ["execute_internal_command"]


def execute_internal_command(
    *,
    command_id: str,
    arguments: InvokeArguments,
    auth_subject: str | None,
    trusted_worker_context: StructuredImportWorkerContext | None = None,
    private_history_read: Any = None,
) -> dict[str, Any]:
    """Execute one internal command, in process, by family."""

    if private_history_read is not None:
        if trusted_worker_context is not None:
            raise ValueError("Ambiguous private worker operation")
        return execute_native_command(
            command_id=command_id,
            arguments=arguments,
            auth_subject=auth_subject,
            private_history_read=private_history_read,
        )
    if command_id == STRUCTURED_IMPORT_COMMAND_ID:
        return execute_structured_import(
            arguments=arguments,
            auth_subject=auth_subject,
            context=trusted_worker_context,
        )
    if is_native_command(command_id):
        return execute_native_command(
            command_id=command_id,
            arguments=arguments,
            auth_subject=auth_subject,
        )
    return execute_guardian_bridge_command(
        command_id=command_id,
        arguments=arguments,
    )
