import base64
import dataclasses
import inspect
import json
import logging
import os
import re
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, unquote, urlparse, urlunparse

import requests
from fastapi import HTTPException
from requests import exceptions as req_exc

from guardian.core.accepted_deadline_transport import AcceptedDeadlineTransport
from guardian.core.chat_thinking_effort import validate_effort
from guardian.core.completion_terminal import CompletionTerminalEvidence
from guardian.core.config import Settings, get_settings
from guardian.core.egress import EgressDeniedError, assert_egress_allowed
from guardian.core.event_contracts import _coerce_text
from guardian.core.media_signing import verify_media_signature
from guardian.core.provider_registry import (
    configured_openai_gpt6_models,
    default_model_for_provider,
    is_openai_gpt6_model,
    normalize_model_id,
)
from guardian.core.provider_registry import (
    normalize_provider as normalize_registry_provider,
)
from guardian.core.provider_registry import (
    provider_routing_requires_discovered_inventory,
    validate_provider_model_selection,
)
from guardian.protocol_tokens import (
    CompletionTerminalStatus,
    ErrorCode,
    GuardianProviderFailureKind,
    GuardianProviderTransportClassification,
)
from guardian.providers.deepseek_adapter import DeepSeekResponse
from guardian.providers.deepseek_adapter import build_payload as build_deepseek_payload
from guardian.providers.deepseek_adapter import build_tool_definitions
from guardian.providers.deepseek_adapter import (
    normalize_tool_calls as normalize_deepseek_tool_calls,
)
from guardian.providers.deepseek_adapter import (
    parse_response as parse_deepseek_response,
)
from guardian.providers.whooshd_control_plane import (
    CODEXIFY_ATTEMPT_ID_HEADER,
    CODEXIFY_TASK_ID_HEADER,
    WHOOSHD_CONTROL_PLANE_VERSION,
    WHOOSHD_CONTROL_VERSION_HEADER,
    WHOOSHD_RUNTIME_PROVENANCE_HEADER,
    WhooshdContractVersionError,
    WhooshdErrorDiagnostic,
    WhooshdRuntimeProvenance,
    merge_whooshd_response_correlation,
    parse_whooshd_error,
    parse_whooshd_response_correlation,
    parse_whooshd_runtime_provenance,
)
from guardian.providers.whooshd_control_plane import (
    provider_failure_kind as whooshd_provider_failure_kind,
)
from guardian.providers.whooshd_tool_adapter import (
    WhooshdStructuredResponse,
    WhooshdStructuredTransportError,
)
from guardian.providers.whooshd_tool_adapter import (
    parse_structured_response as parse_whooshd_structured_response,
)
from guardian.providers.whooshd_tool_adapter import prepare_structured_transport
from guardian.tasks.chat_deadline import (
    AcceptedChatTaskDeadline,
    AcceptedChatTaskDeadlineExceeded,
)
from guardian.utils.log_safety import install_safe_logging

install_safe_logging()
logger = logging.getLogger(__name__)

_DEFAULT_OPENAI_BASE = "https://api.openai.com"
_DEFAULT_GROQ_BASE = "https://api.groq.com"
_DEFAULT_DEEPSEEK_BASE = "https://api.deepseek.com"
_DEFAULT_MINIMAX_BASE = "https://api.minimax.io/v1"
_DEFAULT_ALIBABA_BASE = "https://coding-intl.dashscope.aliyuncs.com/v1"
_DEFAULT_LOCAL_DOCKER_FALLBACK_BASE = "http://host.docker.internal:8000"
_LOCAL_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0"})
LOCAL_MODEL_RESOLUTION_ERROR = "local_model_resolution_error"
LOCAL_MODEL_MISSING_FAILURE_KIND = "local_model_missing"
LOCAL_MODEL_UNAVAILABLE_FAILURE_KIND = "local_model_unavailable"
WHOOSHD_CONFIGURED_MODEL_NOT_ADVERTISED_REASON = (
    "configured_model_not_advertised_by_whooshd"
)
_SAFE_WHOOSHD_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


# Context-local observation survives provider wrappers and streaming iteration,
# without monkey-patching requests or sharing an observer across concurrent turns.
_PROVIDER_REQUEST_OBSERVER = ContextVar("provider_request_observer", default=None)


@contextmanager
def observe_provider_requests(observer):
    token = _PROVIDER_REQUEST_OBSERVER.set(observer)
    try:
        yield
    finally:
        _PROVIDER_REQUEST_OBSERVER.reset(token)


def _observe_provider_payload(json: Any) -> None:
    """Report the canonical serialized payload to an opted-in observer.

    Only the JSON payload is serialized. Headers are never folded into the
    body, so an Authorization value or cookie can never reach a capture.
    """
    observer = _PROVIDER_REQUEST_OBSERVER.get()
    if observer is None:
        return
    prepared = requests.PreparedRequest()
    prepared.prepare_headers({})
    prepared.prepare_body(data=None, files=None, json=json)
    try:
        observer(prepared.body)
    except Exception:
        # Never log raw bodies, observer exceptions, or credentials.
        pass


def _observed_request_kwargs(
    json: Any, kwargs: Dict[str, Any], *, serializes_json: bool = False
) -> Dict[str, Any]:
    """Build Requests kwargs for one outbound provider dispatch.

    Without an observer the transport keeps its ordinary ``json=`` form. With
    one, the payload is serialized once and those exact bytes are both observed
    and dispatched, so a capture cannot drift from what was sent.

    ``serializes_json=True`` serves transports that serialize ``json=``
    themselves and cannot accept pre-serialized ``data=`` bytes; those observe
    the canonical payload but keep the transport's own serialization.
    """
    request_kwargs = dict(kwargs)
    observer = _PROVIDER_REQUEST_OBSERVER.get()
    if observer is None:
        return {"json": json, **request_kwargs}
    if serializes_json:
        _observe_provider_payload(json)
        return {"json": json, **request_kwargs}
    prepared = requests.PreparedRequest()
    prepared.prepare_headers({})
    prepared.prepare_body(data=None, files=None, json=json)
    body = prepared.body
    headers = dict(request_kwargs.pop("headers", None) or {})
    if not any(key.lower() == "content-type" for key in headers):
        headers["Content-Type"] = "application/json"
    try:
        observer(body)
    except Exception:
        # Never log raw bodies, observer exceptions, or credentials.
        pass
    return {"data": body, **request_kwargs, "headers": headers}


def _deadline_timeout_pair(timeout: Any) -> tuple[float, float]:
    """Normalize a Requests timeout into the deadline transport's pair."""
    if isinstance(timeout, (tuple, list)):
        return float(timeout[0]), float(timeout[1])
    seconds = float(timeout)
    return seconds, seconds


def _post_provider_request(url, *, json, **kwargs):
    from guardian.metering.runtime import guarded_http

    def send(payload, bounded):
        transport_kwargs = dict(kwargs)
        if bounded:
            transport_kwargs["allow_redirects"] = False
        return _post_provider_request_unbudgeted(url, json=payload, **transport_kwargs)

    return guarded_http(url, json, send)


def _post_provider_request_unbudgeted(
    url,
    *,
    json: Any,
    headers: Optional[Dict[str, Any]] = None,
    timeout: Any = None,
    accepted_deadline: Optional[AcceptedChatTaskDeadline] = None,
    **kwargs,
):
    """The single outbound provider-request choke point.

    Two independent concerns meet here and neither authorizes the other: opt-in
    request observation (``observe_provider_requests``) and accepted-deadline
    enforcement for a durable completion attempt (ADR-091). Observation is
    evidence only — it never selects a provider, model, or credential.
    """
    request_kwargs = dict(kwargs)
    if headers is not None:
        request_kwargs["headers"] = headers
    if timeout is not None:
        request_kwargs["timeout"] = timeout

    if accepted_deadline is None:
        return requests.post(url, **_observed_request_kwargs(json, request_kwargs))

    # The deadline transport owns native async I/O and serializes ``json=``
    # itself, so observation reports the canonical payload without redirecting
    # the dispatched bytes.
    _observe_provider_payload(json)
    transport = AcceptedDeadlineTransport(accepted_deadline)
    try:
        response = transport.post(
            url,
            json=json,
            headers=request_kwargs.get("headers") or {},
            stream=False,
            timeout=_deadline_timeout_pair(request_kwargs.get("timeout")),
        )
        # Detach only after the full body arrives under the immutable deadline.
        # Provider parsers then retain the ordinary Requests response interface.
        detached = requests.Response()
        detached.status_code = response.status_code
        detached.headers.update(response.headers)
        detached._content = response.content
        detached.encoding = response.response.encoding
        return detached
    finally:
        transport.close()


class _WhooshdCancellationMonitor:
    """Propagate task cancellation to one active Whoosh'd request."""

    def __init__(
        self,
        *,
        response: requests.Response | None,
        base_url: str,
        request_id: str | None,
        task_id: str | None,
        attempt_id: str | None,
        cancel_check,
    ) -> None:
        self._response = response
        self._base_url = base_url
        self._cancel_check = cancel_check
        self._stop = threading.Event()
        self.cancelled = threading.Event()
        self._whooshd_request_id = _whooshd_request_id_from_response(response)
        self._cancel_url = _whooshd_cancel_url(base_url, self._whooshd_request_id)
        self._headers = {
            WHOOSHD_CONTROL_VERSION_HEADER: WHOOSHD_CONTROL_PLANE_VERSION,
        }
        if request_id:
            self._headers["X-Request-ID"] = request_id
        if task_id:
            self._headers[CODEXIFY_TASK_ID_HEADER] = task_id
        if attempt_id:
            self._headers[CODEXIFY_ATTEMPT_ID_HEADER] = attempt_id
        self._thread = threading.Thread(
            target=self._watch,
            name="whooshd-cancel-monitor",
            daemon=True,
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2.5)

    def set_response(self, response: requests.Response) -> None:
        self._response = response
        if not self._whooshd_request_id:
            self._whooshd_request_id = _whooshd_request_id_from_response(response)
        if not self._cancel_url:
            self._cancel_url = _whooshd_cancel_url(
                self._base_url,
                self._whooshd_request_id,
            )
        if self.cancelled.is_set():
            try:
                response.close()
            except Exception:
                pass

    def _discover_request_id(self) -> str | None:
        try:
            response = requests.get(
                _whooshd_runtime_requests_url(self._base_url),
                timeout=1,
            )
            payload = response.json()
        except Exception:
            return None
        if not isinstance(payload, dict):
            return None
        items = payload.get("requests")
        if not isinstance(items, list):
            return None
        for item in items[-256:]:
            if not isinstance(item, dict):
                continue
            if self._request_matches(item):
                candidate = item.get("request_id")
                if isinstance(candidate, str) and _SAFE_WHOOSHD_REQUEST_ID_RE.fullmatch(
                    candidate
                ):
                    return candidate
        return None

    def _request_matches(self, item: dict[str, Any]) -> bool:
        return all(
            not expected or item.get(field) == expected
            for field, expected in (
                ("correlation_id", self._headers.get("X-Request-ID")),
                (
                    "codexify_task_id",
                    self._headers.get(CODEXIFY_TASK_ID_HEADER),
                ),
                (
                    "codexify_attempt_id",
                    self._headers.get(CODEXIFY_ATTEMPT_ID_HEADER),
                ),
            )
        )

    def _watch(self) -> None:
        while not self._stop.wait(0.05):
            try:
                requested = bool(self._cancel_check())
            except Exception:
                requested = False
            if not requested:
                continue
            if not self._whooshd_request_id:
                self._whooshd_request_id = self._discover_request_id()
                if self._whooshd_request_id:
                    self._cancel_url = _whooshd_cancel_url(
                        self._base_url,
                        self._whooshd_request_id,
                    )
            if not self._cancel_url:
                continue
            self.cancelled.set()
            try:
                cancel_response = requests.post(
                    self._cancel_url,
                    headers=self._headers,
                    timeout=2,
                )
                cancel_response.close()
            except req_exc.RequestException:
                pass
            try:
                if self._response is not None:
                    self._response.close()
            except Exception:
                pass
            return


def _whooshd_request_id_from_response(
    response: requests.Response | None,
) -> str | None:
    if response is None:
        return None
    return parse_whooshd_response_correlation(response).get("whooshd_request_id")


def _whooshd_base_url(base_url: str) -> str:
    parsed = urlparse(str(base_url))
    path = parsed.path.rstrip("/")
    if path.endswith("/v1"):
        path = path[:-3].rstrip("/")
    return urlunparse((parsed.scheme, parsed.netloc, path, "", "", "")).rstrip("/")


def _whooshd_cancel_url(base_url: str, request_id: str | None) -> str | None:
    """Build a path-only cancellation URL from bounded request metadata."""
    if not request_id:
        return None
    return f"{_whooshd_base_url(base_url)}/runtime/requests/{request_id}/cancel"


def _whooshd_runtime_requests_url(base_url: str) -> str:
    return f"{_whooshd_base_url(base_url)}/runtime/requests"


@dataclass(frozen=True)
class LocalRuntimePolicy:
    profile: str
    connect_timeout_seconds: float
    read_timeout_seconds: float
    timeout_source: str
    thinking_mode: bool
    profile_reason: str | None = None

    @property
    def request_timeout(self) -> tuple[float, float]:
        return (
            self.connect_timeout_seconds,
            self.read_timeout_seconds,
        )

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "profile": self.profile,
            "connect_timeout_seconds": self.connect_timeout_seconds,
            "read_timeout_seconds": self.read_timeout_seconds,
            "timeout_source": self.timeout_source,
            "thinking_mode": self.thinking_mode,
        }
        if self.profile_reason:
            payload["profile_reason"] = self.profile_reason
        return payload


@dataclass(frozen=True)
class LocalReasoningDirective:
    mode: str
    source: str
    instruction: str | None = None
    profile_reason: str | None = None

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "mode": self.mode,
            "source": self.source,
        }
        if self.instruction:
            payload["instruction"] = self.instruction
        if self.profile_reason:
            payload["profile_reason"] = self.profile_reason
        return payload


class ProviderResponse(str):
    """String-compatible provider result that preserves raw upstream data."""

    def __new__(
        cls,
        text: str,
        *,
        raw_payload: Any | None = None,
        content_blocks: Any | None = None,
        provider: str | None = None,
        runtime_provenance: WhooshdRuntimeProvenance | None = None,
        response_correlation: dict[str, str] | None = None,
    ):
        obj = super().__new__(cls, text or "")
        obj.raw_payload = raw_payload  # type: ignore[attr-defined]
        obj.content_blocks = content_blocks  # type: ignore[attr-defined]
        obj.provider = provider  # type: ignore[attr-defined]
        obj.runtime_provenance = runtime_provenance  # type: ignore[attr-defined]
        obj.response_correlation = response_correlation  # type: ignore[attr-defined]
        return obj


COMPLETION_OUTPUT_KIND_ASSISTANT = "assistant"
COMPLETION_OUTPUT_KIND_TOOL_DECISION = "tool_decision"
COMPLETION_OUTPUT_KIND_MALFORMED_TOOL_DECISION = "malformed_tool_decision"


def _normalize_tool_decision_payload(payload: dict[str, Any]) -> dict[str, Any] | None:
    command_id = str(
        payload.get("command_id") or payload.get("commandId") or ""
    ).strip()
    if not command_id:
        return None

    arguments = payload.get("arguments")
    if arguments is None:
        arguments = payload.get("args")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        arguments = {"body": arguments}

    normalized: dict[str, Any] = {
        "command_id": command_id,
        "arguments": dict(arguments),
    }
    tool_name = str(payload.get("tool_name") or payload.get("toolName") or "").strip()
    if tool_name:
        normalized["tool_name"] = tool_name
    summary = str(payload.get("summary") or payload.get("reason") or "").strip()
    if summary:
        normalized["summary"] = summary
    return normalized


def normalize_completion_output(raw_output: Any) -> dict[str, Any]:
    """Normalize provider output into assistant or bounded tool-decision form."""

    def _assistant(text: Any) -> dict[str, Any]:
        return {
            "kind": COMPLETION_OUTPUT_KIND_ASSISTANT,
            "assistant_text": str(text or ""),
            "raw": raw_output,
        }

    if isinstance(raw_output, ProviderResponse):
        if getattr(raw_output, "raw_payload", None) is not None:
            raw_output = getattr(raw_output, "raw_payload")
        elif getattr(raw_output, "content_blocks", None) is not None:
            raw_output = getattr(raw_output, "content_blocks")
        else:
            raw_output = str(raw_output)

    if isinstance(raw_output, dict):
        kind = (
            str(raw_output.get("kind") or raw_output.get("type") or "").strip().lower()
        )
        if (
            kind == COMPLETION_OUTPUT_KIND_TOOL_DECISION
            or raw_output.get("tool_decision") is not None
        ):
            payload = raw_output.get("tool_decision")
            if not isinstance(payload, dict):
                payload = raw_output
            normalized = _normalize_tool_decision_payload(payload)
            if normalized is None:
                return {
                    "kind": COMPLETION_OUTPUT_KIND_MALFORMED_TOOL_DECISION,
                    "error": "missing_command_id",
                    "tool_decision": payload,
                    "raw": raw_output,
                }
            return {
                "kind": COMPLETION_OUTPUT_KIND_TOOL_DECISION,
                "tool_decision": normalized,
                "raw": raw_output,
            }
        assistant_text = (
            raw_output.get("assistant_text")
            or raw_output.get("content")
            or raw_output.get("text")
        )
        if assistant_text is not None:
            return _assistant(assistant_text)
        return _assistant(json.dumps(raw_output, default=str))

    text = str(raw_output or "")
    stripped = text.strip()
    if not stripped:
        return _assistant("")

    try:
        parsed = json.loads(stripped)
    except Exception:
        return _assistant(text)

    if isinstance(parsed, dict):
        kind = str(parsed.get("kind") or parsed.get("type") or "").strip().lower()
        if (
            kind == COMPLETION_OUTPUT_KIND_TOOL_DECISION
            or parsed.get("tool_decision") is not None
        ):
            payload = parsed.get("tool_decision")
            if not isinstance(payload, dict):
                payload = parsed
            normalized = _normalize_tool_decision_payload(payload)
            if normalized is None:
                return {
                    "kind": COMPLETION_OUTPUT_KIND_MALFORMED_TOOL_DECISION,
                    "error": "missing_command_id",
                    "tool_decision": payload,
                    "raw": raw_output,
                }
            return {
                "kind": COMPLETION_OUTPUT_KIND_TOOL_DECISION,
                "tool_decision": normalized,
                "raw": raw_output,
            }
        assistant_text = (
            parsed.get("assistant_text") or parsed.get("content") or parsed.get("text")
        )
        if assistant_text is not None:
            return _assistant(assistant_text)
        return _assistant(stripped)

    if isinstance(parsed, str):
        return _assistant(parsed)

    return _assistant(stripped)


@dataclass(frozen=True)
class NormalizedCompletionOutput:
    """Bounded completion response normalized for chat-tool-loop handling."""

    kind: str
    text: str | None = None
    command_id: str | None = None
    arguments: dict[str, Any] | None = None
    reason: str | None = None
    raw_payload: Any | None = None
    content_blocks: Any | None = None
    provider: str | None = None
    tool_call_id: str | None = None
    tool_call_count: int = 0
    raw_assistant_message: dict[str, Any] | None = None
    runtime_provenance: WhooshdRuntimeProvenance | None = None


def _coerce_tool_arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, list):
        return {"items": list(raw)}
    if raw is None:
        return {}
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except Exception:
            return {"value": text}
        if isinstance(parsed, dict):
            return dict(parsed)
        if isinstance(parsed, list):
            return {"items": list(parsed)}
        return {"value": parsed}
    return {"value": raw}


def _tool_decision_from_mapping(
    payload: dict[str, Any] | None,
    *,
    provider: str | None = None,
) -> NormalizedCompletionOutput | None:
    if not isinstance(payload, dict):
        return None

    normalized_kind = (
        str(payload.get("kind") or payload.get("type") or "").strip().lower()
    )
    if normalized_kind not in {"tool_decision", "tool_use", "tool_call"}:
        return None

    command_id = str(
        payload.get("command_id")
        or payload.get("commandId")
        or payload.get("tool_name")
        or payload.get("toolName")
        or payload.get("name")
        or payload.get("tool")
        or ""
    ).strip()
    if not command_id:
        return None

    arguments = _coerce_tool_arguments(
        payload.get("arguments")
        or payload.get("argument")
        or payload.get("input")
        or payload.get("params")
        or payload.get("parameters")
        or {}
    )
    reason = (
        str(
            payload.get("reason")
            or payload.get("rationale")
            or payload.get("summary")
            or ""
        ).strip()
        or None
    )
    text = (
        str(
            payload.get("text")
            or payload.get("content")
            or payload.get("assistant_text")
            or ""
        ).strip()
        or None
    )
    return NormalizedCompletionOutput(
        kind="tool_decision",
        text=text,
        command_id=command_id,
        arguments=arguments,
        reason=reason,
        raw_payload=payload,
        provider=provider,
    )


def _tool_decision_from_content_blocks(
    content_blocks: Any,
    *,
    provider: str | None = None,
) -> NormalizedCompletionOutput | None:
    if not isinstance(content_blocks, list):
        return None
    for block in content_blocks:
        if not isinstance(block, dict):
            continue
        block_type = str(block.get("type") or "").strip().lower()
        if block_type not in {"tool_use", "tool_call"}:
            continue
        command_id = str(
            block.get("name") or block.get("command_id") or block.get("tool_name") or ""
        ).strip()
        if not command_id:
            continue
        arguments = _coerce_tool_arguments(
            block.get("input") or block.get("arguments") or block.get("params") or {}
        )
        reason = str(block.get("text") or block.get("summary") or "").strip()
        return NormalizedCompletionOutput(
            kind="tool_decision",
            command_id=command_id,
            arguments=arguments,
            reason=reason or None,
            raw_payload=block,
            content_blocks=content_blocks,
            provider=provider,
        )
    return None


def normalize_completion_output(
    output: Any,
) -> NormalizedCompletionOutput:
    """Normalize assistant output into a plain-answer or tool-decision result."""

    if isinstance(output, WhooshdStructuredResponse):
        parsed = parse_whooshd_structured_response(output)
        return NormalizedCompletionOutput(
            kind=parsed.kind,
            text=parsed.text,
            command_id=parsed.command_id,
            arguments=parsed.arguments,
            raw_payload=output.raw_payload,
            provider="whooshd",
            tool_call_count=1 if parsed.kind == "tool_decision" else 0,
            runtime_provenance=output.runtime_provenance,
        )

    if isinstance(output, DeepSeekResponse):
        calls = normalize_deepseek_tool_calls(output)
        if len(calls) == 1:
            call = calls[0]
            return NormalizedCompletionOutput(
                kind="tool_decision",
                command_id=call.get("command_id") or None,
                arguments=_coerce_tool_arguments(call.get("arguments")),
                reason=("unknown_tool_alias" if not call.get("command_id") else None),
                raw_payload=output.raw_payload,
                provider="deepseek",
                tool_call_id=call.get("tool_call_id") or None,
                tool_call_count=1,
                raw_assistant_message=output.raw_assistant_message,
            )
        if len(calls) > 1:
            return NormalizedCompletionOutput(
                kind="tool_decision",
                reason="multiple_tool_calls",
                raw_payload=output.raw_payload,
                provider="deepseek",
                tool_call_count=len(calls),
                raw_assistant_message=output.raw_assistant_message,
            )
        return NormalizedCompletionOutput(
            kind="assistant",
            text=output.content,
            raw_payload=output.raw_payload,
            provider="deepseek",
            raw_assistant_message=output.raw_assistant_message,
        )

    if isinstance(output, ProviderResponse):
        provider = getattr(output, "provider", None)
        runtime_provenance = getattr(output, "runtime_provenance", None)
        raw_payload = getattr(output, "raw_payload", None)
        content_blocks = getattr(output, "content_blocks", None)
        candidate = None
        if isinstance(raw_payload, dict):
            candidate = _tool_decision_from_mapping(raw_payload, provider=provider)
            if candidate is not None:
                return candidate
            choices = raw_payload.get("choices")
            if isinstance(choices, list) and choices:
                first_choice = choices[0]
                if isinstance(first_choice, dict):
                    message = first_choice.get("message")
                    if isinstance(message, dict):
                        candidate = _tool_decision_from_mapping(
                            message, provider=provider
                        )
                        if candidate is not None:
                            return candidate
                        candidate = _tool_decision_from_content_blocks(
                            message.get("content"), provider=provider
                        )
                        if candidate is not None:
                            return candidate
        candidate = _tool_decision_from_content_blocks(
            content_blocks, provider=provider
        )
        if candidate is not None:
            return candidate
        text = str(output or "").strip()
        try:
            parsed = json.loads(text)
        except Exception:
            parsed = None
        if isinstance(parsed, dict):
            candidate = _tool_decision_from_mapping(parsed, provider=provider)
            if candidate is not None:
                return candidate
        return NormalizedCompletionOutput(
            kind="assistant",
            text=text,
            raw_payload=raw_payload,
            content_blocks=content_blocks,
            provider=provider,
            runtime_provenance=runtime_provenance,
        )

    if isinstance(output, dict):
        candidate = _tool_decision_from_mapping(output)
        if candidate is not None:
            return candidate

    text = str(output or "").strip()
    if text.startswith("{") or text.startswith("["):
        try:
            parsed = json.loads(text)
        except Exception:
            parsed = None
        if isinstance(parsed, dict):
            candidate = _tool_decision_from_mapping(parsed)
            if candidate is not None:
                return candidate
    return NormalizedCompletionOutput(kind="assistant", text=text)


@dataclass(frozen=True)
class LocalEndpointCandidate:
    base_url: str
    label: str
    source: str


@dataclass(frozen=True)
class LocalModelResolution:
    model: str | None
    source: str | None
    strict: bool
    requested_model: str | None = None
    failure_kind: str | None = None
    message: str | None = None
    endpoint_resolution: dict[str, Any] | None = None
    advertised_models: list[str] | None = None
    inventory_source: str | None = None
    availability_reason: str | None = None

    @property
    def ok(self) -> bool:
        return bool(self.model) and not self.failure_kind

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "strict": self.strict,
            "source": self.source,
            "model": self.model,
        }
        if self.requested_model:
            payload["requested_model"] = self.requested_model
        if self.failure_kind:
            payload["failure_kind"] = self.failure_kind
            payload["error"] = LOCAL_MODEL_RESOLUTION_ERROR
        if self.message:
            payload["message"] = self.message
        if self.endpoint_resolution is not None:
            payload["endpoint_resolution"] = dict(self.endpoint_resolution)
        if self.advertised_models is not None:
            payload["advertised_models"] = list(self.advertised_models)
        if self.inventory_source:
            payload["inventory_source"] = self.inventory_source
        if self.availability_reason:
            payload["availability_reason"] = self.availability_reason
            payload["configured_model_available"] = False
        return payload

    def error_detail(
        self,
        *,
        attempted_endpoints: list[str] | None = None,
        endpoint_resolution: dict[str, Any] | None = None,
        failure_kind: str | None = None,
        message: str | None = None,
    ) -> dict[str, Any]:
        detail: dict[str, Any] = {
            "error": LOCAL_MODEL_RESOLUTION_ERROR,
            "provider": "local",
            "failure_kind": (
                str(failure_kind or self.failure_kind or "").strip()
                or LOCAL_MODEL_UNAVAILABLE_FAILURE_KIND
            ),
            "message": (
                str(message or self.message or "").strip()
                or "Local model resolution failed"
            ),
        }
        if self.model:
            detail["model"] = self.model
        if self.source:
            detail["configured_source"] = self.source
        if self.requested_model:
            detail["requested_model"] = self.requested_model
        if self.advertised_models is not None:
            detail["advertised_models"] = list(self.advertised_models)
        if self.inventory_source:
            detail["inventory_source"] = self.inventory_source
        if self.availability_reason:
            detail["availability_reason"] = self.availability_reason
            detail["configured_model_available"] = False
        resolved_endpoint = endpoint_resolution or self.endpoint_resolution
        if resolved_endpoint is not None:
            detail["endpoint_resolution"] = dict(resolved_endpoint)
        if attempted_endpoints:
            detail["attempted_endpoints"] = list(attempted_endpoints)
        return detail


def _normalize_provider(provider: Optional[str]) -> str:
    """
    Normalize provider identifiers coming from API/UI/config.

    Notes:
    - `auto` is accepted as an execution-time alias. Today it resolves to
      `local` (local-first + deterministic). This prevents config/UX mismatch
      from hard-failing completions when UI does not send an explicit provider.
    """
    return normalize_registry_provider(provider)


def _coerce_positive_timeout(raw: Any, default: float) -> float:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        value = float(default)
    return max(0.1, value)


def _local_extended_thinking_patterns(settings: Settings) -> tuple[str, ...]:
    raw = str(
        getattr(settings, "LOCAL_EXTENDED_THINKING_MODEL_PATTERNS", "") or ""
    ).strip()
    if not raw:
        raw = "qwen3.5,qwen-3.5,qwen 3.5,qwen3,qwen-3,qwen 3,qwq"
    return tuple(
        part.strip().lower() for part in raw.split(",") if part and part.strip()
    )


def _local_no_think_patterns(settings: Settings) -> tuple[str, ...]:
    raw = str(getattr(settings, "LOCAL_NO_THINK_MODEL_PATTERNS", "") or "").strip()
    if not raw:
        raw = "qwen3.5,qwen-3.5,qwen 3.5,qwen3,qwen-3,qwen 3"
    return tuple(
        part.strip().lower() for part in raw.split(",") if part and part.strip()
    )


def _local_no_think_skip_patterns(settings: Settings) -> tuple[str, ...]:
    raw = str(getattr(settings, "LOCAL_NO_THINK_SKIP_MODEL_PATTERNS", "") or "").strip()
    if not raw:
        raw = (
            "thinking-2507,qwen3.5-thinking,qwen-3.5-thinking,"
            "qwen 3.5 thinking,qwen3-thinking,qwen-3-thinking,"
            "qwen 3 thinking,instruct-2507"
        )
    return tuple(
        part.strip().lower() for part in raw.split(",") if part and part.strip()
    )


def _match_pattern(value: str, patterns: tuple[str, ...]) -> tuple[bool, str | None]:
    normalized = str(value or "").strip().lower()
    if not normalized:
        return False, None
    for pattern in patterns:
        if pattern in normalized:
            return True, pattern
    return False, None


def _matches_local_extended_thinking_profile(
    model: str, settings: Settings
) -> tuple[bool, str | None]:
    return _match_pattern(model, _local_extended_thinking_patterns(settings))


def resolve_local_reasoning_directive(
    model: str,
    *,
    settings: Optional[Settings] = None,
) -> LocalReasoningDirective:
    resolved = _resolve_settings(settings)
    if not bool(getattr(resolved, "LOCAL_DEFAULT_NO_THINK_ENABLED", True)):
        return LocalReasoningDirective(
            mode="default",
            source="config_disabled",
            profile_reason="LOCAL_DEFAULT_NO_THINK_ENABLED=false",
        )

    normalized_model = str(model or "").strip().lower()
    if not normalized_model:
        return LocalReasoningDirective(mode="default", source="model_missing")

    skip_match, skip_pattern = _match_pattern(
        normalized_model, _local_no_think_skip_patterns(resolved)
    )
    if skip_match:
        return LocalReasoningDirective(
            mode="default",
            source="model_skip_pattern",
            profile_reason=(
                "model matched LOCAL_NO_THINK_SKIP_MODEL_PATTERNS "
                f"via '{skip_pattern}'"
            ),
        )

    match, matched_pattern = _match_pattern(
        normalized_model, _local_no_think_patterns(resolved)
    )
    if not match:
        return LocalReasoningDirective(mode="default", source="default")

    instruction = (
        str(getattr(resolved, "LOCAL_NO_THINK_INSTRUCTION", "/no_think") or "").strip()
        or "/no_think"
    )
    return LocalReasoningDirective(
        mode="no_think",
        source="profile",
        instruction=instruction,
        profile_reason=(
            "model matched LOCAL_NO_THINK_MODEL_PATTERNS " f"via '{matched_pattern}'"
        ),
    )


def describe_local_reasoning(
    model: str,
    *,
    settings: Optional[Settings] = None,
) -> dict[str, Any]:
    return resolve_local_reasoning_directive(model, settings=settings).as_dict()


def _resolve_reasoning_override_instruction(
    reasoning_mode: Optional[str],
    settings: Settings,
) -> LocalReasoningDirective | None:
    normalized = str(reasoning_mode or "").strip().lower()
    if not normalized or normalized == "default":
        return None
    if normalized in {"no_think", "fast", "/no_think"}:
        instruction = (
            str(
                getattr(settings, "LOCAL_NO_THINK_INSTRUCTION", "/no_think") or ""
            ).strip()
            or "/no_think"
        )
        return LocalReasoningDirective(
            mode="no_think",
            source="request_override",
            instruction=instruction,
            profile_reason="reasoning_mode override requested fast mode",
        )
    if normalized in {"think", "/think"}:
        return LocalReasoningDirective(
            mode="think",
            source="request_override",
            instruction="/think",
            profile_reason="reasoning_mode override requested think mode",
        )
    return None


def _last_qwen_reasoning_instruction(
    messages: list[dict[str, Any]],
) -> str | None:
    latest_instruction: str | None = None
    latest_position = -1
    for message in messages:
        content = str(message.get("content") or "")
        no_think_position = content.rfind("/no_think")
        think_position = content.rfind("/think")
        if no_think_position > latest_position:
            latest_position = no_think_position
            latest_instruction = "/no_think"
        if think_position > latest_position:
            latest_position = think_position
            latest_instruction = "/think"
    return latest_instruction


def _clone_content_block(block: dict[str, Any]) -> dict[str, Any]:
    cloned = dict(block)
    image_url = cloned.get("image_url")
    if isinstance(image_url, dict):
        cloned["image_url"] = dict(image_url)
    source = cloned.get("source")
    if isinstance(source, dict):
        cloned["source"] = dict(source)
    return cloned


def _content_block_contains_image(block: dict[str, Any]) -> bool:
    block_type = str(block.get("type") or "").strip().lower()
    if block_type in {"image", "image_url"}:
        return True

    image_url = block.get("image_url")
    if isinstance(image_url, dict):
        url = str(image_url.get("url") or "").strip()
        if url:
            return True

    source = block.get("source")
    if isinstance(source, dict):
        source_type = str(source.get("type") or "").strip().lower()
        if block_type == "image" and source_type in {"base64", "url"}:
            return True

    return False


def _content_has_image_payload(content: Any) -> bool:
    if isinstance(content, list):
        return any(
            isinstance(item, dict) and _content_block_contains_image(item)
            for item in content
        )
    if isinstance(content, dict):
        return _content_block_contains_image(content)
    return False


def _append_reasoning_instruction(content: Any, instruction: str) -> Any:
    instruction_text = str(instruction or "").strip()
    if not instruction_text:
        return content

    if isinstance(content, list):
        cloned_blocks: list[dict[str, Any]] = []
        for item in content:
            if not isinstance(item, dict):
                text = str(item or "").strip()
                if text:
                    cloned_blocks.append({"type": "text", "text": text})
                continue

            block = _clone_content_block(item)
            if str(block.get("type") or "").strip().lower() == "text":
                text = str(block.get("text") or "").strip()
                if instruction_text in text:
                    return content
                block["text"] = text
            cloned_blocks.append(block)

        if any(
            str(block.get("type") or "").strip().lower() == "text"
            and instruction_text in str(block.get("text") or "")
            for block in cloned_blocks
        ):
            return content

        cloned_blocks.append({"type": "text", "text": instruction_text})
        return cloned_blocks

    text = str(content or "").strip()
    if not text:
        return instruction_text
    if instruction_text in text:
        return text
    return f"{text}\n\n{instruction_text}"


def _find_last_message_index(messages: list[dict[str, Any]], role: str) -> int:
    target_role = str(role or "").strip().lower()
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if not isinstance(message, dict):
            continue
        if str(message.get("role") or "").strip().lower() == target_role:
            return index
    return -1


def apply_local_reasoning_directive(
    messages: list[dict[str, Any]],
    model: str,
    *,
    reasoning_mode: Optional[str] = None,
    settings: Optional[Settings] = None,
) -> tuple[list[dict[str, Any]], LocalReasoningDirective]:
    resolved = _resolve_settings(settings)
    directive = _resolve_reasoning_override_instruction(
        reasoning_mode, resolved
    ) or resolve_local_reasoning_directive(model, settings=resolved)
    if directive.mode == "default" or not directive.instruction:
        return messages, directive
    if _last_qwen_reasoning_instruction(messages) is not None:
        return messages, directive

    adapted = [
        dict(message) for message in (messages or []) if isinstance(message, dict)
    ]
    target_index = _find_last_message_index(adapted, "user")
    if target_index < 0:
        target_index = _find_last_message_index(adapted, "system")

    if target_index >= 0:
        target_message = dict(adapted[target_index])
        target_message["content"] = _append_reasoning_instruction(
            target_message.get("content"),
            directive.instruction,
        )
        adapted[target_index] = target_message
    else:
        adapted.append(
            {
                "role": "system",
                "content": directive.instruction,
            }
        )
    return adapted, directive


def _messages_contain_image_payload(messages: list[dict[str, Any]]) -> bool:
    for message in messages or []:
        if not isinstance(message, dict):
            continue
        if _content_has_image_payload(message.get("content")):
            return True
        images = message.get("images")
        if isinstance(images, list) and images:
            return True
    return False


def messages_contain_image_payload(messages: list[dict[str, Any]]) -> bool:
    """Return True when provider-ready messages still contain image payloads."""
    return _messages_contain_image_payload(messages)


def _transform_messages_for_ollama_vision(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Rewrite messages containing image_url content parts into Ollama-native format.

    Ollama native /api/chat expects a top-level ``images`` list (base64 bytes) on each
    message, not ``image_url`` content parts. Returns messages unchanged if no images present.
    """
    if not _messages_contain_image_payload(messages):
        return messages
    result: list[dict[str, Any]] = []
    for message in messages or []:
        content = message.get("content")
        if not isinstance(content, list) or not _content_has_image_payload(content):
            result.append(message)
            continue
        text_parts, image_base64_list = [], []
        for part in content:
            part_type = str(part.get("type") or "").strip().lower()
            if part_type == "text":
                txt = str(part.get("text") or "").strip()
                if txt:
                    text_parts.append(txt)
            elif part_type == "image_url":
                img_url = str((part.get("image_url") or {}).get("url") or "").strip()
                if img_url:
                    encoded = _encode_image_url_to_base64(img_url)
                    if encoded:
                        image_base64_list.append(encoded)
        ollama_message = {
            "role": message.get("role", "user"),
            "content": " ".join(text_parts) if text_parts else "",
        }
        if image_base64_list:
            ollama_message["images"] = image_base64_list
        result.append(ollama_message)
    return result


def _encode_image_url_to_base64(url: str) -> str | None:
    """Fetch a remote HTTP URL or Codexify media path and return base64-encoded bytes.

    Also handles data URLs (``data:image/...;base64,...``) by extracting the
    base64 payload directly without re-fetching.
    """
    if not url:
        return None
    try:
        # Data URLs already contain the base64-encoded bytes.
        if url.startswith("data:"):
            _, _, payload = url.partition(";base64,")
            if payload:
                return payload.strip()
            return None

        parsed = urlparse(url)
        if parsed.path.startswith("/media/"):
            media_path = unquote(parsed.path[len("/media/") :])
            local_root = os.environ.get("STORAGE_BASE_PATH") or os.environ.get(
                "GUARDIAN_MEDIA_ROOT", ""
            )
            if local_root and media_path:
                signatures = parse_qs(parsed.query).get("sig")
                signature = signatures[0] if signatures else None
                expirations = parse_qs(parsed.query).get("exp")
                expires_at = expirations[0] if expirations else None
                if not verify_media_signature(parsed.path, signature, expires_at):
                    return None
                root = Path(local_root).resolve()
                file_path = (root / media_path).resolve()
                if not file_path.is_relative_to(root):
                    return None
                # Documents have an additional account gate on the serving
                # route; an image block must not bypass it with a local read.
                relative = file_path.relative_to(root)
                if Path(media_path).parts[:1] == ("documents",) or relative.parts[
                    :1
                ] == ("documents",):
                    return None
                with file_path.open("rb") as fh:
                    return base64.b64encode(fh.read()).decode("utf-8")
            from guardian.core.config import get_settings

            settings = get_settings()
            host = getattr(settings, "GUARDIAN_INTERNAL_HOST", "localhost")
            port = getattr(settings, "GUARDIAN_INTERNAL_PORT", "8000")
            # Workers have no media mount. Reuse their configured internal
            # Guardian address rather than fetching from the worker itself.
            internal_base = str(
                os.environ.get("GUARDIAN_INTERNAL_URL")
                or os.environ.get("GUARDIAN_COMMAND_BUS_LOOPBACK_BASE")
                or f"http://{host}:{port}"
            ).rstrip("/")
            media_target = parsed.path
            if parsed.query:
                media_target += f"?{parsed.query}"
            resp = requests.get(f"{internal_base}{media_target}", timeout=10)
            resp.raise_for_status()
            return base64.b64encode(resp.content).decode("utf-8")
        elif parsed.scheme in ("http", "https"):
            resp = requests.get(url, timeout=10)
            resp.raise_for_status()
            return base64.b64encode(resp.content).decode("utf-8")
    except Exception:
        pass
    return None


def resolve_local_runtime_policy(
    model: str,
    *,
    settings: Optional[Settings] = None,
    timeout: Optional[float] = None,
) -> LocalRuntimePolicy:
    resolved = _resolve_settings(settings)
    connect_timeout = _coerce_positive_timeout(
        getattr(resolved, "LOCAL_REQUEST_CONNECT_TIMEOUT_SECONDS", 10.0),
        10.0,
    )

    default_read_timeout = _coerce_positive_timeout(
        getattr(resolved, "LLM_REQUEST_TIMEOUT_SECONDS", 60),
        60.0,
    )
    thinking_timeout = _coerce_positive_timeout(
        getattr(resolved, "LOCAL_EXTENDED_THINKING_TIMEOUT_SECONDS", 300.0),
        max(default_read_timeout, 300.0),
    )

    if timeout is not None:
        read_timeout = _coerce_positive_timeout(timeout, default_read_timeout)
        return LocalRuntimePolicy(
            profile="explicit_override",
            connect_timeout_seconds=connect_timeout,
            read_timeout_seconds=read_timeout,
            timeout_source="explicit",
            thinking_mode=False,
            profile_reason="explicit timeout override",
        )

    (
        is_thinking_model,
        matched_pattern,
    ) = _matches_local_extended_thinking_profile(model, resolved)
    if is_thinking_model:
        return LocalRuntimePolicy(
            profile="extended_thinking",
            connect_timeout_seconds=connect_timeout,
            read_timeout_seconds=max(default_read_timeout, thinking_timeout),
            timeout_source="profile",
            thinking_mode=True,
            profile_reason=(
                f"model matched LOCAL_EXTENDED_THINKING_MODEL_PATTERNS via '{matched_pattern}'"
            ),
        )

    return LocalRuntimePolicy(
        profile="default",
        connect_timeout_seconds=connect_timeout,
        read_timeout_seconds=default_read_timeout,
        timeout_source="default",
        thinking_mode=False,
    )


def describe_local_runtime(
    model: str,
    *,
    settings: Optional[Settings] = None,
    timeout: Optional[float] = None,
) -> dict[str, Any]:
    payload = resolve_local_runtime_policy(
        model, settings=settings, timeout=timeout
    ).as_dict()
    payload["reasoning"] = describe_local_reasoning(model, settings=settings)
    return payload


def _format_local_connect_error(
    url: str,
    err: Exception,
    *,
    model: str,
    runtime_policy: LocalRuntimePolicy,
) -> str:
    """Produce an actionable error message for local inference failures.

    Common pitfall: Docker containers often cannot resolve mDNS `.local` hostnames
    (e.g. `VaultNode.local`). In that case, use an IP address, a resolvable DNS
    name, or `host.docker.internal` (when the target is on the host).
    """

    message = str(err)
    lowered = message.lower()

    hints = []
    # DNS / name resolution
    if (
        "name or service not known" in lowered
        or "temporary failure in name resolution" in lowered
        or "nodename nor servname provided" in lowered
        or "failed to resolve" in lowered
    ):
        hints.append(
            "DNS resolution failed. If running inside Docker, mDNS `.local` names "
            "(e.g. VaultNode.local) often do not resolve. Use an IP address or a "
            "resolvable hostname; if the target is the host machine, try "
            "`host.docker.internal`."
        )

    # Connection refused / unreachable
    if "connection refused" in lowered:
        hints.append(
            "Connection refused. Check the remote server is listening on that port "
            "and is reachable from the backend container/network."
        )
    if (
        isinstance(err, req_exc.Timeout)
        or "timed out" in lowered
        or "timeout" in lowered
    ):
        timeout_kind = (
            "read timeout" if isinstance(err, req_exc.ReadTimeout) else "timeout"
        )
        profile_hint = (
            " If this local model intentionally spends a long time reasoning before streaming, "
            "increase LOCAL_EXTENDED_THINKING_TIMEOUT_SECONDS or extend "
            "LOCAL_EXTENDED_THINKING_MODEL_PATTERNS."
            if runtime_policy.thinking_mode
            else " Increase LLM_REQUEST_TIMEOUT_SECONDS if this model legitimately needs more time."
        )
        hints.append(
            f"{timeout_kind.title()} after connect={runtime_policy.connect_timeout_seconds:.1f}s "
            f"read={runtime_policy.read_timeout_seconds:.1f}s for model '{model}' "
            f"(profile={runtime_policy.profile}).{profile_hint}"
        )

    hint_text = " " + " ".join(hints) if hints else ""
    return (
        f"Local inference request failed for model '{model}' at {url}: "
        f"{message}.{hint_text}"
    ).strip()


def _resolve_settings(settings: Optional[Settings]) -> Settings:
    return settings or get_settings()


def _default_model_for_provider(provider: str, settings: Settings) -> str:
    return default_model_for_provider(provider, settings)


def _local_chat_model_is_authoritative(settings: Settings) -> bool:
    if bool(getattr(settings, "CODEXIFY_LOCAL_ONLY_MODE", False)):
        return True

    from guardian.core.supported_profile import get_active_supported_profile

    manifest = get_active_supported_profile()
    if manifest is None:
        return False
    # An approved cloud lane expands the available providers; it does not
    # weaken the supported profile's pinned local-model authority. In
    # particular, a stale model carried by a local request must never displace
    # LOCAL_CHAT_MODEL while the Whoosh'd + DeepSeek profile is active.
    return (
        _normalize_provider(manifest.provider_contract.get("LLM_PROVIDER")) == "local"
    )


def _local_execution_model_candidates(
    settings: Settings,
    *,
    requested_model: str | None = None,
) -> tuple[list[tuple[str, str]], bool]:
    strict = _local_chat_model_is_authoritative(settings)
    raw_candidates: tuple[tuple[str, Any], ...]
    if strict:
        raw_candidates = (
            ("LOCAL_CHAT_MODEL", getattr(settings, "LOCAL_CHAT_MODEL", None)),
        )
        # Include LOCAL_VISION_MODEL only when the requested model matches it
        vision_model = getattr(settings, "LOCAL_VISION_MODEL", None)
        if vision_model and normalize_model_id(requested_model) == normalize_model_id(
            vision_model
        ):
            raw_candidates += (("LOCAL_VISION_MODEL", vision_model),)
    else:
        raw_candidates = (
            ("requested_model", requested_model),
            ("LOCAL_LLM_MODEL", getattr(settings, "LOCAL_LLM_MODEL", None)),
            (
                "DEFAULT_LOCAL_MODEL",
                getattr(settings, "DEFAULT_LOCAL_MODEL", None),
            ),
            ("LLM_MODEL", getattr(settings, "LLM_MODEL", None)),
            ("LOCAL_CHAT_MODEL", getattr(settings, "LOCAL_CHAT_MODEL", None)),
        )

    candidates: list[tuple[str, str]] = []
    seen: set[str] = set()
    for source, candidate in raw_candidates:
        normalized = normalize_model_id(candidate)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        candidates.append((normalized, source))
    return candidates, strict


def _configured_local_model_resolution(
    settings: Settings,
) -> tuple[str, str | None, bool]:
    candidates, strict = _local_execution_model_candidates(settings)
    if candidates:
        model, source = candidates[0]
        return model, source, strict
    return "", "LOCAL_CHAT_MODEL" if strict else None, strict


def resolve_local_execution_model(
    *,
    settings: Optional[Settings] = None,
    requested_model: str | None = None,
    requested_model_is_authoritative: bool = False,
    validate_availability: bool = False,
    discovered_model_names: list[str] | None = None,
    endpoint_resolution: dict[str, Any] | None = None,
    timeout_seconds: float | None = None,
    request_get: Any = None,
) -> LocalModelResolution:
    resolved = _resolve_settings(settings)
    requested = normalize_model_id(requested_model)
    candidates, strict = _local_execution_model_candidates(
        resolved,
        requested_model=requested_model,
    )
    if requested_model_is_authoritative and requested:
        candidates = [(requested, "requested_model")]
        validate_availability = True
    substitution_reason = None
    if strict and requested and not requested_model_is_authoritative:
        configured_preview = candidates[0][0] if candidates else ""
        if configured_preview and requested != configured_preview:
            substitution_reason = (
                f"requested model '{requested}' was overridden by "
                f"configured local chat model '{configured_preview}' from "
                "LOCAL_CHAT_MODEL"
            )
    if not candidates:
        source_name = "LOCAL_CHAT_MODEL" if strict else "local_model"
        return LocalModelResolution(
            model=None,
            source=source_name,
            strict=strict,
            requested_model=requested or None,
            failure_kind=LOCAL_MODEL_MISSING_FAILURE_KIND,
            message=(f"{source_name} is not configured for local chat execution"),
            endpoint_resolution=endpoint_resolution,
        )
    configured_model, source = candidates[0]

    resolved_endpoint = endpoint_resolution
    names = list(discovered_model_names or [])
    if validate_availability and resolved_endpoint is None:
        names, resolved_endpoint = discover_local_model_inventory(
            resolved,
            timeout_seconds=timeout_seconds or 1.5,
            request_get=request_get,
        )

    if requested_model_is_authoritative and requested:
        if not resolved_endpoint or resolved_endpoint.get("state") != "available":
            return LocalModelResolution(
                model=requested,
                source=source,
                strict=strict,
                requested_model=requested,
                failure_kind=LOCAL_MODEL_UNAVAILABLE_FAILURE_KIND,
                message="Local runtime inventory is unavailable for explicit model selection",
                endpoint_resolution=resolved_endpoint,
            )
        if requested not in {
            normalize_model_id(item) for item in names if normalize_model_id(item)
        }:
            return LocalModelResolution(
                model=requested,
                source=source,
                strict=strict,
                requested_model=requested,
                failure_kind=LOCAL_MODEL_UNAVAILABLE_FAILURE_KIND,
                message=f"Requested model '{requested}' is not advertised by the local runtime",
                endpoint_resolution=resolved_endpoint,
                advertised_models=list(names),
                inventory_source=str(resolved_endpoint.get("inventory_source") or "")
                or None,
            )
        return LocalModelResolution(
            model=requested,
            source=source,
            strict=strict,
            requested_model=requested,
            endpoint_resolution=resolved_endpoint,
            advertised_models=list(names),
            inventory_source=str(resolved_endpoint.get("inventory_source") or "")
            or None,
        )

    if (
        validate_availability
        and resolved_endpoint is not None
        and str(resolved_endpoint.get("state") or "").strip() == "available"
    ):
        available_models = {
            normalized
            for normalized in (normalize_model_id(item) for item in (names or []))
            if normalized
        }
        if strict and configured_model not in available_models:
            vendor = (
                str(getattr(resolved, "LOCAL_PROVIDER_VENDOR", "") or "")
                .strip()
                .lower()
            )
            inventory_source = (
                str(resolved_endpoint.get("inventory_source") or "").strip() or None
            )
            availability_reason = (
                WHOOSHD_CONFIGURED_MODEL_NOT_ADVERTISED_REASON
                if vendor == "whooshd"
                else LOCAL_MODEL_UNAVAILABLE_FAILURE_KIND
            )
            message = (
                f"Configured local chat model '{configured_model}' from "
                f"{source} is not advertised by the reachable local runtime"
            )
            if substitution_reason:
                message = f"{message} {substitution_reason}"
            return LocalModelResolution(
                model=configured_model,
                source=source,
                strict=strict,
                requested_model=requested or None,
                failure_kind=availability_reason,
                message=message,
                endpoint_resolution=resolved_endpoint,
                advertised_models=list(names or []),
                inventory_source=inventory_source,
                availability_reason=availability_reason,
            )
        if not strict:
            for candidate_model, candidate_source in candidates:
                if candidate_model in available_models:
                    return LocalModelResolution(
                        model=candidate_model,
                        source=candidate_source,
                        strict=strict,
                        requested_model=requested or None,
                        endpoint_resolution=resolved_endpoint,
                    )
            return LocalModelResolution(
                model=configured_model,
                source=source,
                strict=strict,
                requested_model=requested or None,
                failure_kind=LOCAL_MODEL_UNAVAILABLE_FAILURE_KIND,
                message=(
                    "No runnable local model was found among the requested "
                    "or configured local candidates"
                ),
                endpoint_resolution=resolved_endpoint,
            )

    return LocalModelResolution(
        model=configured_model,
        source=source,
        strict=strict,
        requested_model=requested or None,
        message=substitution_reason,
        endpoint_resolution=resolved_endpoint,
    )


def _provider_failure_detail(
    *,
    provider: str,
    model: str,
    endpoint: str,
    failure_kind: str,
    message: str,
    upstream_status: int | None = None,
    provider_error: str | None = None,
    transport_classification: str | None = None,
) -> dict[str, Any]:
    detail: dict[str, Any] = {
        "error": "provider_request_failed",
        "provider": provider,
        "model": model,
        "endpoint": endpoint,
        "failure_kind": failure_kind,
        "message": message,
    }
    if upstream_status is not None:
        detail["upstream_status"] = upstream_status
    if provider_error:
        detail["provider_error"] = provider_error
    if transport_classification:
        detail["transport_classification"] = transport_classification
    return detail


def _local_provider_failure_detail(
    *,
    settings: Settings,
    model: str,
    endpoint: str,
    failure_kind: str,
    message: str,
    runtime_policy: LocalRuntimePolicy,
    provider_error: str | None = None,
    transport_classification: str | None = None,
    attempted_endpoints: list[str] | None = None,
    attempted_base_urls: list[str] | None = None,
    whooshd_error: dict[str, Any] | None = None,
) -> dict[str, Any]:
    detail = _provider_failure_detail(
        provider="local",
        model=model,
        endpoint=endpoint,
        failure_kind=failure_kind,
        message=message,
        provider_error=provider_error,
        transport_classification=transport_classification,
    )
    detail["local_runtime"] = runtime_policy.as_dict()
    if attempted_endpoints:
        detail["attempted_endpoints"] = list(attempted_endpoints)
    normalized_base_urls = [
        value
        for value in dict.fromkeys(
            str(item or "").strip() for item in (attempted_base_urls or [])
        )
        if value
    ]
    if normalized_base_urls:
        detail["endpoint_resolution"] = describe_local_endpoint_resolution(
            settings,
            attempted_base_urls=normalized_base_urls,
            state="degraded",
            failure_kind=failure_kind,
            reason=_summarize_local_attempt_failures(list(attempted_endpoints or []))
            or message,
        )
    if whooshd_error:
        detail["whooshd_error"] = dict(whooshd_error)
    return detail


def _whooshd_contract_version_failure(
    *,
    settings: Settings,
    model: str,
    endpoint: str,
    runtime_policy: LocalRuntimePolicy,
    received_version: str,
    attempted_endpoints: list[str] | None = None,
    attempted_base_urls: list[str] | None = None,
) -> HTTPException:
    """Build a bounded failure for an explicitly unsupported provider version."""

    code = "contract_version_unsupported"
    return HTTPException(
        status_code=502,
        detail=_local_provider_failure_detail(
            settings=settings,
            model=model,
            endpoint=endpoint,
            failure_kind=whooshd_provider_failure_kind(code),
            message="Whoosh'd control-plane version is unsupported.",
            provider_error=code,
            runtime_policy=runtime_policy,
            attempted_endpoints=attempted_endpoints,
            attempted_base_urls=attempted_base_urls,
            whooshd_error={
                "contract_version": WHOOSHD_CONTROL_PLANE_VERSION,
                "code": code,
                "http_status": 400,
                "retryable": False,
                "category": "request_contract",
                "received_version": received_version,
            },
        ),
    )


def _image_turn_vision_unsupported_detail(
    *,
    provider: str,
    model: str,
    image_attachment_count: int | None = None,
    capability_state: str | None = None,
) -> dict[str, Any]:
    detail: dict[str, Any] = {
        "error": "provider_request_failed",
        "error_code": ErrorCode.CHAT_COMPLETE_IMAGE_VISION_UNSUPPORTED.value,
        "provider": provider,
        "model": model,
        "message": (
            f"Selected model '{model}' for provider '{provider}' does not "
            "support image turns."
        ),
    }
    if isinstance(image_attachment_count, int):
        detail["image_attachment_count"] = image_attachment_count
    if capability_state:
        detail["vision_capability_state"] = capability_state
    return detail


def resolve_model_vision_capability_state(
    provider_id: str,
    model_id: str | None,
    settings: Settings,
) -> bool | None:
    try:
        from guardian.core.llm_catalog import (
            resolve_model_vision_capability_state as _resolve_model_vision_capability_state,
        )
    except Exception:
        return None
    try:
        return _resolve_model_vision_capability_state(
            provider_id,
            model_id,
            settings,
        )
    except Exception:
        return None


def _classify_transport_error(exc: Exception) -> str:
    lowered = str(exc or "").strip().lower()
    if isinstance(exc, req_exc.Timeout) or "timed out" in lowered:
        return GuardianProviderTransportClassification.TIMEOUT.value
    if "connection refused" in lowered:
        return GuardianProviderTransportClassification.CONNECTION_REFUSED.value
    if "name or service not known" in lowered or "failed to resolve" in lowered:
        return GuardianProviderTransportClassification.DNS_ERROR.value
    return GuardianProviderTransportClassification.REQUEST_ERROR.value


def _provider_transport_failure_kind(exc: Exception) -> str:
    classification = _classify_transport_error(exc)
    if classification == GuardianProviderTransportClassification.TIMEOUT.value:
        return GuardianProviderFailureKind.PROVIDER_TIMEOUT.value
    return GuardianProviderFailureKind.TRANSPORT_ERROR.value


def _normalize_openai_model(model: str, settings: Settings) -> str:
    """Ensure we send a chat-compatible OpenAI model."""
    if model.startswith("gpt-4.1") or model.startswith("o3"):
        # Map responses-only models to a chat-compatible default for now.
        return settings.DEFAULT_OPENAI_MODEL
    return model


def build_openai_vision_content(
    text: str | None,
    image_urls: list[str] | None,
) -> list[dict[str, Any]]:
    """Build OpenAI-compatible multimodal content parts."""
    parts: list[dict[str, Any]] = []
    clean_text = str(text or "").strip()
    if clean_text:
        parts.append({"type": "text", "text": clean_text})
    for raw_url in image_urls or []:
        url = str(raw_url or "").strip()
        if not url:
            continue
        parts.append({"type": "image_url", "image_url": {"url": url}})
    if not parts:
        parts.append({"type": "text", "text": ""})
    return parts


def _filter_callable_kwargs(func: Any, kwargs: dict[str, Any]) -> dict[str, Any]:
    """Drop keyword arguments unsupported by a callable.

    This keeps the dispatch layer backward-compatible with older test doubles
    while still allowing the production handlers to receive new runtime fields
    like temperature.
    """

    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return dict(kwargs)

    parameters = signature.parameters.values()
    if any(param.kind == inspect.Parameter.VAR_KEYWORD for param in parameters):
        return dict(kwargs)

    allowed = {
        param.name
        for param in signature.parameters.values()
        if param.kind
        in {
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            inspect.Parameter.KEYWORD_ONLY,
        }
    }
    return {key: value for key, value in kwargs.items() if key in allowed}


def chat_with_ai(
    messages,
    model: Optional[str] = None,
    provider: Optional[str] = None,
    reasoning_mode: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    prompt_meta: Optional[dict[str, Any]] = None,
    tools: Optional[list[dict[str, Any]]] = None,
    settings: Optional[Settings] = None,
    request_id: str | None = None,
    task_id: str | None = None,
    attempt_id: str | None = None,
    strict_provider_model: bool = False,
    strict_single_request: bool = False,
    requested_model_is_authoritative: bool = False,
    accepted_deadline: AcceptedChatTaskDeadline | None = None,
    thinking_effort: str | None = None,
):
    settings = _resolve_settings(settings)
    provider_name = _normalize_provider(provider or settings.LLM_PROVIDER)
    from guardian.metering.runtime import require_context

    require_context(provider_name)
    target_model = model or _default_model_for_provider(provider_name, settings)
    validate_effort(
        thinking_effort, provider_name, target_model, reasoning_mode, settings
    )
    local_model_resolution: LocalModelResolution | None = None

    if provider_name == "local":
        strict_local_chat = _local_chat_model_is_authoritative(settings)
        authoritative_model = normalize_model_id(
            getattr(settings, "LOCAL_CHAT_MODEL", None)
        )
        requested_model = normalize_model_id(target_model)
        local_model_resolution = resolve_local_execution_model(
            settings=settings,
            requested_model=model,
            requested_model_is_authoritative=requested_model_is_authoritative,
            validate_availability=bool(
                requested_model_is_authoritative
                or strict_local_chat
                and authoritative_model
                and authoritative_model != requested_model
            ),
        )
        if not local_model_resolution.ok:
            raise HTTPException(
                status_code=400,
                detail=local_model_resolution.error_detail(),
            )
        if not strict_provider_model and (
            local_model_resolution.strict or model is None
        ):
            target_model = local_model_resolution.model

    if not target_model:
        raise HTTPException(
            status_code=400,
            detail=(
                "No model configured for provider. Set LLM_MODEL or the provider-specific "
                "model setting (e.g. LOCAL_LLM_MODEL / DEFAULT_LOCAL_MODEL)."
            ),
        )

    image_payload_present = _messages_contain_image_payload(messages)
    if image_payload_present:
        vision_support_state = resolve_model_vision_capability_state(
            provider_name,
            target_model,
            settings,
        )
        if vision_support_state is False:
            raise HTTPException(
                status_code=400,
                detail=_image_turn_vision_unsupported_detail(
                    provider=provider_name,
                    model=target_model,
                    image_attachment_count=sum(
                        1
                        for message in messages
                        if isinstance(message, dict)
                        and _content_has_image_payload(message.get("content"))
                    ),
                    capability_state="unsupported",
                ),
            )

    if (
        provider_routing_requires_discovered_inventory(provider_name)
        or thinking_effort is not None
    ):
        valid, reason = validate_provider_model_selection(
            provider_id=provider_name,
            model_id=target_model,
            settings=settings,
            **(
                {"require_available_inventory": True}
                if thinking_effort is not None
                else {}
            ),
        )
        if not valid:
            raise HTTPException(
                status_code=400,
                detail=reason or "Provider/model selection is invalid",
            )

    if provider_name == "local":
        return call_local(
            messages,
            target_model,
            **_filter_callable_kwargs(
                call_local,
                {
                    "reasoning_mode": reasoning_mode,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "tools": tools,
                    "settings": settings,
                    "request_id": request_id,
                    "task_id": task_id,
                    "attempt_id": attempt_id,
                    "strict_provider_model": strict_provider_model,
                    "strict_single_request": strict_single_request,
                    "requested_model_is_authoritative": requested_model_is_authoritative,
                    "accepted_deadline": accepted_deadline,
                },
            ),
        )
    if provider_name == "groq":
        return call_groq(
            messages,
            target_model,
            **_filter_callable_kwargs(
                call_groq,
                {
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "settings": settings,
                    "accepted_deadline": accepted_deadline,
                },
            ),
        )
    if provider_name == "openai":
        return call_openai(
            messages,
            (
                target_model
                if strict_provider_model
                else _normalize_openai_model(target_model, settings)
            ),
            **(
                {"thinking_effort": thinking_effort, "reasoning_mode": reasoning_mode}
                if thinking_effort is not None
                else {}
            ),
            **_filter_callable_kwargs(
                call_openai,
                {
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "settings": settings,
                    "accepted_deadline": accepted_deadline,
                },
            ),
        )
    if provider_name == "deepseek":
        return call_deepseek(
            messages,
            target_model,
            **(
                {"_validated_thinking_effort": thinking_effort}
                if thinking_effort is not None
                else {}
            ),
            **_filter_callable_kwargs(
                call_deepseek,
                {
                    "reasoning_mode": reasoning_mode,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "tools": tools,
                    "settings": settings,
                    "accepted_deadline": accepted_deadline,
                },
            ),
        )
    if provider_name == "alibaba":
        return call_alibaba(
            messages,
            target_model,
            **_filter_callable_kwargs(
                call_alibaba,
                {
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "settings": settings,
                    "accepted_deadline": accepted_deadline,
                },
            ),
        )
    if provider_name == "minimax":
        return call_minimax(
            messages,
            target_model,
            **(
                {"thinking_effort": thinking_effort}
                if thinking_effort is not None
                else {}
            ),
            **_filter_callable_kwargs(
                call_minimax,
                {
                    "reasoning_mode": reasoning_mode,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "prompt_meta": prompt_meta,
                    "settings": settings,
                    "accepted_deadline": accepted_deadline,
                },
            ),
        )

    logger.warning("Unsupported LLM provider: %s", provider_name)
    raise HTTPException(
        status_code=400, detail=f"Unsupported LLM provider: {provider_name}"
    )


def _resolve_local_base(settings: Settings) -> str:
    base_url = (settings.LOCAL_BASE_URL or "").strip()
    if not base_url:
        raise HTTPException(status_code=400, detail="LOCAL_BASE_URL is not configured")
    normalized_base = base_url.rstrip("/")

    from guardian.core.supported_profile import get_active_supported_profile

    manifest = get_active_supported_profile()
    if manifest is not None:
        expected_base = str(
            manifest.provider_contract.get("LOCAL_BASE_URL") or ""
        ).strip()
        expected_base = expected_base.rstrip("/")
        if expected_base and normalized_base != expected_base:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Supported profile {manifest.name} requires "
                    f"LOCAL_BASE_URL={expected_base}"
                ),
            )
    return normalized_base


def _normalize_local_candidate_base(raw_base: str) -> str:
    clean = str(raw_base or "").strip()
    if not clean:
        return ""
    if "://" not in clean:
        clean = f"http://{clean}"
    return clean.rstrip("/")


def _local_candidate_label(base_url: str) -> str:
    parsed = urlparse(base_url)
    if parsed.netloc:
        return parsed.netloc
    if parsed.path:
        return parsed.path.rstrip("/")
    return base_url.rstrip("/")


def _configured_local_endpoint_chain(
    settings: Settings,
) -> list[LocalEndpointCandidate]:
    raw_chain = str(
        getattr(settings, "CODEXIFY_LOCAL_ENDPOINT_CHAIN", "") or ""
    ).strip()
    if not raw_chain:
        return []

    chain: list[LocalEndpointCandidate] = []
    seen: set[str] = set()
    for raw_part in raw_chain.split(","):
        base_url = _normalize_local_candidate_base(raw_part)
        if not base_url or base_url in seen:
            continue
        seen.add(base_url)
        chain.append(
            LocalEndpointCandidate(
                base_url=base_url,
                label=_local_candidate_label(base_url),
                source="configured_chain",
            )
        )
    return chain


def _resolve_local_endpoint_candidates(
    settings: Settings,
) -> list[LocalEndpointCandidate]:
    configured_chain = _configured_local_endpoint_chain(settings)
    if configured_chain:
        return configured_chain

    primary_base = _resolve_local_base(settings)
    candidates = [
        LocalEndpointCandidate(
            base_url=primary_base,
            label=_local_candidate_label(primary_base),
            source="primary",
        )
    ]

    parsed = urlparse(primary_base)
    host = str(parsed.hostname or "").strip().lower()

    # ── Docker fallback is opt-in.  When LOCAL_BASE_URL points at ──
    # localhost/loopback inside a container the operator may want a
    # sidecar path to host.docker.internal, but this MUST be an
    # explicit choice — silent fallback hides failure and removes the
    # operator's ability to see the system degrade and correct it.
    _docker_fallback_enabled = bool(
        getattr(settings, "CODEXIFY_LOCAL_DOCKER_FALLBACK_ENABLED", False)
    )
    if not _docker_fallback_enabled or host not in _LOCAL_LOOPBACK_HOSTS:
        return candidates

    fallback_raw = str(
        getattr(settings, "LOCAL_DOCKER_FALLBACK_BASE_URL", "") or ""
    ).strip()
    fallback_base = _normalize_local_candidate_base(
        fallback_raw or _DEFAULT_LOCAL_DOCKER_FALLBACK_BASE
    )
    if not fallback_base:
        return candidates

    if primary_base.endswith("/v1") and not fallback_base.endswith("/v1"):
        fallback_base = f"{fallback_base}/v1"
    if any(item.base_url == fallback_base for item in candidates):
        return candidates
    candidates.append(
        LocalEndpointCandidate(
            base_url=fallback_base,
            label=_local_candidate_label(fallback_base),
            source="docker_fallback",
        )
    )
    return candidates


def describe_local_endpoint_resolution(
    settings: Settings,
    *,
    selected_base_url: str | None = None,
    attempted_base_urls: list[str] | None = None,
    state: str | None = None,
    failure_kind: str | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    candidates = _resolve_local_endpoint_candidates(settings)
    attempted = list(dict.fromkeys(attempted_base_urls or []))
    selected = str(selected_base_url or "").strip() or None
    payload: dict[str, Any] = {
        "state": state
        or ("available" if selected else "degraded" if attempted else "unknown"),
        "attempted_sequence": attempted,
        "attempts": [
            {
                "base_url": candidate.base_url,
                "label": candidate.label,
                "source": candidate.source,
                "attempted": candidate.base_url in attempted,
                "selected": bool(selected and candidate.base_url == selected),
            }
            for candidate in candidates
        ],
    }
    if selected:
        payload["selected_endpoint"] = {
            "base_url": selected,
            "label": _local_candidate_label(selected),
        }
    if failure_kind:
        payload["failure_kind"] = failure_kind
    if reason:
        payload["reason"] = reason
    return payload


def _resolve_local_base_candidates(settings: Settings) -> list[str]:
    return [
        candidate.base_url for candidate in _resolve_local_endpoint_candidates(settings)
    ]


def _local_attempt_urls(
    base_url: str,
    *,
    compat_first: bool,
    enable_generate_fallback: bool,
    allow_generate: bool,
) -> list[tuple[str, str]]:
    base_url_v1 = base_url if base_url.endswith("/v1") else f"{base_url}/v1"
    url_openai = f"{base_url_v1}/chat/completions"

    # Ollama-native base: strip explicit /v1 if present.
    base_url_ollama = base_url[:-3] if base_url.endswith("/v1") else base_url
    url_ollama_chat = f"{base_url_ollama}/api/chat"
    url_ollama_generate = f"{base_url_ollama}/api/generate"

    is_gateway = base_url.endswith("/v1")
    if is_gateway:
        return [("openai", url_openai)]

    if compat_first:
        attempt_urls: list[tuple[str, str]] = [
            ("openai", url_openai),
            ("ollama_chat", url_ollama_chat),
        ]
    else:
        attempt_urls = [
            ("ollama_chat", url_ollama_chat),
            ("openai", url_openai),
        ]
    if allow_generate and enable_generate_fallback:
        attempt_urls.append(("ollama_generate", url_ollama_generate))
    return attempt_urls


def _summarize_local_attempt_failures(failures: list[str]) -> str:
    if not failures:
        return "none"
    limit = 6
    if len(failures) <= limit:
        return "; ".join(failures)
    head = "; ".join(failures[:limit])
    return f"{head}; ... ({len(failures) - limit} more)"


def _all_local_attempt_failures_are_404(failures: list[str]) -> bool:
    return bool(failures) and all("(HTTP 404" in failure for failure in failures)


def _parse_local_catalog_entries(payload: Any) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    if not isinstance(payload, dict):
        return entries
    for key in ("models", "data"):
        collection = payload.get(key)
        if not isinstance(collection, list):
            continue
        for item in collection:
            metadata: dict[str, str] | None = None
            if isinstance(item, str):
                model_name = item.strip()
            elif isinstance(item, dict):
                model_name = str(
                    item.get("name") or item.get("model") or item.get("id") or ""
                ).strip()
                raw_metadata = item.get("metadata")
                if isinstance(raw_metadata, dict):
                    display_name = str(raw_metadata.get("display_name") or "").strip()
                    if display_name:
                        metadata = {"display_name": display_name}
            else:
                model_name = ""
            if model_name:
                entry: dict[str, Any] = {"id": model_name}
                if metadata:
                    entry["metadata"] = metadata
                entries.append(entry)
    return entries


def _parse_local_catalog_payload(payload: Any) -> list[str]:
    """Return the legacy model-name surface used by existing callers."""
    return [entry["id"] for entry in _parse_local_catalog_entries(payload)]


def discover_local_model_inventory(
    settings: Settings,
    *,
    timeout_seconds: float,
    request_get: Any = None,
) -> tuple[list[str], dict[str, Any]]:
    fetch = request_get or requests.get
    names: list[str] = []
    attempt_failures: list[str] = []
    attempted_base_urls: list[str] = []
    selected_base_url: str | None = None
    selected_inventory_url: str | None = None
    selected_inventory_endpoint: str | None = None
    selected_inventory_models: list[dict[str, Any]] = []
    failure_kind: str | None = None

    for candidate in _resolve_local_endpoint_candidates(settings):
        attempted_base_urls.append(candidate.base_url)
        local_base_v1 = (
            candidate.base_url
            if candidate.base_url.endswith("/v1")
            else f"{candidate.base_url}/v1"
        )
        local_base = (
            local_base_v1[:-3] if local_base_v1.endswith("/v1") else local_base_v1
        )
        candidate_names: list[str] = []
        successful_inventory_urls: list[str] = []
        successful_inventory_models: list[tuple[str, list[dict[str, Any]]]] = []
        for url in (f"{local_base}/api/tags", f"{local_base_v1}/models"):
            try:
                response = fetch(url, timeout=timeout_seconds)
            except req_exc.RequestException as exc:
                failure_kind = _classify_transport_error(exc)
                attempt_failures.append(f"{url} ({failure_kind}: {exc})")
                continue
            except Exception as exc:
                failure_kind = (
                    GuardianProviderTransportClassification.REQUEST_ERROR.value
                )
                attempt_failures.append(f"{url} ({type(exc).__name__}: {exc})")
                continue
            if not (200 <= response.status_code < 300):
                failure_kind = "provider_http_error"
                attempt_failures.append(f"{url} (HTTP {response.status_code})")
                continue
            try:
                payload = response.json()
            except Exception as exc:
                failure_kind = "provider_payload_error"
                attempt_failures.append(
                    f"{url} (invalid JSON: {type(exc).__name__}: {exc})"
                )
                continue
            parsed_models = _parse_local_catalog_entries(payload)
            parsed_names = [entry["id"] for entry in parsed_models]
            if not parsed_names:
                continue
            candidate_names.extend(parsed_names)
            successful_inventory_urls.append(url)
            successful_inventory_models.append((url, parsed_models))
        if candidate_names:
            names.extend(candidate_names)
            selected_base_url = candidate.base_url
            if successful_inventory_urls:
                selected_inventory_url = next(
                    (
                        url
                        for url in successful_inventory_urls
                        if url.endswith("/v1/models")
                    ),
                    successful_inventory_urls[0],
                )
                selected_inventory_endpoint = (
                    "/v1/models"
                    if selected_inventory_url.endswith("/v1/models")
                    else "/api/tags"
                )
                selected_inventory_models = next(
                    (
                        models
                        for url, models in successful_inventory_models
                        if url == selected_inventory_url
                    ),
                    [],
                )
            failure_kind = None
            break

    deduped: list[str] = []
    seen: set[str] = set()
    for name in names:
        clean = str(name or "").strip()
        if not clean or clean in seen:
            continue
        seen.add(clean)
        deduped.append(clean)

    if not deduped:
        fallback, _source, _strict = _configured_local_model_resolution(settings)
        if fallback:
            deduped = [fallback]

    resolution_state = (
        "available" if selected_base_url else "degraded" if deduped else "unavailable"
    )
    if resolution_state == "degraded" and failure_kind is None:
        failure_kind = "local_discovery_failed"
    resolution = describe_local_endpoint_resolution(
        settings,
        selected_base_url=selected_base_url,
        attempted_base_urls=attempted_base_urls,
        state=resolution_state,
        failure_kind=failure_kind,
        reason=(
            _summarize_local_attempt_failures(attempt_failures)
            if attempt_failures
            else None
        ),
    )
    if selected_inventory_url:
        resolution["inventory_url"] = selected_inventory_url
    if selected_inventory_endpoint:
        resolution["inventory_endpoint"] = selected_inventory_endpoint
        vendor = (
            str(getattr(settings, "LOCAL_PROVIDER_VENDOR", "") or "").strip().lower()
        )
        if vendor:
            resolution["inventory_source"] = f"{vendor}:{selected_inventory_endpoint}"
    if selected_inventory_models:
        resolution["inventory_models"] = selected_inventory_models
    return deduped, resolution


# ── ThreadWake segment metadata emission (Whoosh'd Phase F integration) ───


def _build_threadwake_segments(
    messages: list[dict],
    *,
    settings: Settings | None = None,
) -> list[dict] | None:
    """Build ThreadWake segment metadata from adapted messages.

    Returns a list of segment dicts, or None if threadwake segments
    are not enabled or the provider is not Whoosh'd.
    """
    if settings is None:
        return None
    if not getattr(settings, "CODEXIFY_WHOOSHD_THREADWAKE_SEGMENTS_ENABLED", False):
        return None
    vendor = getattr(settings, "LOCAL_PROVIDER_VENDOR", "") or ""
    if vendor != "whooshd":
        return None

    import hashlib
    import json as _json

    segments: list[dict] = []
    for idx, msg in enumerate(messages):
        if not isinstance(msg, dict):
            continue
        role = msg.get("role", "unknown")
        content = msg.get("content", "")
        name = msg.get("name", f"message:{idx}:{role}")

        # Deterministic content hash
        canonical = _json.dumps(
            content, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        content_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

        # Segment type inference
        if role == "system":
            segment_type = "system"
            stability = "stable"
            scope = "user"
        elif role == "tool":
            segment_type = "tool_output"
            stability = "dynamic"
            scope = "request"
        elif role == "user":
            segment_type = "user"
            stability = "dynamic"  # Latest user is always dynamic
            scope = "request"
        elif role == "assistant":
            segment_type = "thread"
            stability = "semi_stable"
            scope = "thread"
        else:
            segment_type = "unknown"
            stability = "dynamic"
            scope = "thread"

        segments.append(
            {
                "name": name,
                "message_index": idx,
                "segment_type": segment_type,
                "stability": stability,
                "scope": scope,
                "content_hash": content_hash,
                "cacheable": stability != "dynamic",
            }
        )

    return segments


def _build_threadwake_config(settings: Settings | None = None) -> dict | None:
    """Build the threadwake config block for the request payload."""
    if settings is None:
        return None
    if not getattr(settings, "CODEXIFY_WHOOSHD_THREADWAKE_SEGMENTS_ENABLED", False):
        return None
    vendor = getattr(settings, "LOCAL_PROVIDER_VENDOR", "") or ""
    if vendor != "whooshd":
        return None

    mode = getattr(settings, "CODEXIFY_WHOOSHD_THREADWAKE_MODE", "observe") or "observe"
    scope = getattr(settings, "CODEXIFY_WHOOSHD_THREADWAKE_SCOPE", "thread") or "thread"

    return {
        "enabled": True,
        "mode": mode,
        "scope": scope,
    }


def _abort_accepted_whooshd_request(
    *, deadline_transport, response, base_url, headers, request_id, task_id, attempt_id
):
    """Best-effort correlated abort within the immutable terminal reserve."""
    try:
        remote_id = _whooshd_request_id_from_response(response)
        if not remote_id and request_id and task_id and attempt_id:
            inventory = deadline_transport.terminal_json(
                "GET", _whooshd_runtime_requests_url(base_url), headers
            )
            for item in inventory.get("requests", [])[-256:]:
                if not isinstance(item, dict):
                    continue
                if all(
                    item.get(field) == expected
                    for field, expected in (
                        ("correlation_id", request_id),
                        ("codexify_task_id", task_id),
                        ("codexify_attempt_id", attempt_id),
                    )
                ):
                    candidate = item.get("request_id")
                    if isinstance(
                        candidate, str
                    ) and _SAFE_WHOOSHD_REQUEST_ID_RE.fullmatch(candidate):
                        remote_id = candidate
                        break
        if remote_id:
            deadline_transport.terminal_json(
                "POST", _whooshd_cancel_url(base_url, remote_id), headers
            )
    except Exception:
        pass


def call_local(
    messages,
    model: str,
    *,
    reasoning_mode: Optional[str] = None,
    settings: Optional[Settings] = None,
    max_tokens: Optional[int] = None,
    temperature: Optional[float] = None,
    tools: list[dict[str, Any]] | None = None,
    timeout: Optional[float] = None,
    log_exceptions: bool = True,
    request_id: str | None = None,
    task_id: str | None = None,
    attempt_id: str | None = None,
    strict_provider_model: bool = False,
    strict_single_request: bool = False,
    requested_model_is_authoritative: bool = False,
    accepted_deadline: AcceptedChatTaskDeadline | None = None,
):
    settings = _resolve_settings(settings)
    local_model_resolution = resolve_local_execution_model(
        settings=settings,
        requested_model=model,
        requested_model_is_authoritative=requested_model_is_authoritative,
    )
    if not local_model_resolution.ok:
        raise HTTPException(
            status_code=400,
            detail=local_model_resolution.error_detail(),
        )
    if not strict_provider_model:
        model = local_model_resolution.model or model
    try:
        structured_transport = prepare_structured_transport(
            provider_vendor=getattr(settings, "LOCAL_PROVIDER_VENDOR", None),
            model=model,
            tools=tools,
        )
    except WhooshdStructuredTransportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    runtime_policy = resolve_local_runtime_policy(
        model, settings=settings, timeout=timeout
    )
    adapted_messages, _ = apply_local_reasoning_directive(
        messages or [],
        model,
        reasoning_mode=reasoning_mode,
        settings=settings,
    )
    if structured_transport is not None:
        adapted_messages = structured_transport.inject_messages(adapted_messages)
    api_key = settings.LOCAL_API_KEY or "local"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        WHOOSHD_CONTROL_VERSION_HEADER: WHOOSHD_CONTROL_PLANE_VERSION,
    }
    if request_id:
        headers["X-Request-ID"] = request_id
    if task_id:
        headers[CODEXIFY_TASK_ID_HEADER] = task_id
    if attempt_id:
        headers[CODEXIFY_ATTEMPT_ID_HEADER] = attempt_id
    payload: Dict[str, Any] = {
        "model": model,
        "messages": adapted_messages,
        "temperature": 0.7 if temperature is None else float(temperature),
    }
    if structured_transport is not None:
        payload.update(
            {
                "temperature": 0,
                "stream": False,
                "seed": 20260809,
                "enable_thinking": False,
                "response_format": structured_transport.response_format,
            }
        )
    # Cap output tokens so whooshd/mlx-vlm can't silently truncate with their
    # own default (typically 512-1024). Caller's explicit `max_tokens` wins;
    # otherwise use LOCAL_MAX_TOKENS setting, else a generous default.
    if max_tokens is None:
        max_tokens = int(getattr(settings, "LOCAL_MAX_TOKENS", 2048))
    if max_tokens and int(max_tokens) > 0:
        payload["max_tokens"] = int(max_tokens)

    # ── ThreadWake segment metadata (Whoosh'd integration) ─────────────
    tw_config = _build_threadwake_config(settings)
    tw_segments = _build_threadwake_segments(adapted_messages, settings=settings)
    if tw_config is not None:
        payload["threadwake"] = tw_config
    if tw_segments is not None:
        payload["threadwake_segments"] = tw_segments

    base_urls = _resolve_local_base_candidates(settings)
    if strict_single_request:
        base_urls = base_urls[:1]

    # Routing policy:
    # - If LOCAL_BASE_URL ends with /v1, treat it as an OpenAI-compatible gateway.
    # - Otherwise default local-first to Ollama-native /api/chat.
    # - Allow opt-in compat-first via settings.
    compat_first = bool(getattr(settings, "LOCAL_COMPAT_FIRST", False))
    # Back-compat aliases if you used different env names historically.
    compat_first = compat_first or bool(
        getattr(settings, "LOCAL_PREFER_OPENAI_COMPAT", False)
    )

    # Optional last-resort fallback to /api/generate (disabled by default).
    enable_generate_fallback = bool(
        getattr(settings, "LOCAL_ENABLE_OLLAMA_GENERATE_FALLBACK", False)
    )

    request_timeout = runtime_policy.request_timeout

    deadline_transport = (
        AcceptedDeadlineTransport(accepted_deadline) if accepted_deadline else None
    )
    response = None

    def _post_json(url: str, payload_obj: Dict[str, Any]):
        nonlocal response
        if deadline_transport is None:
            return requests.post(
                url,
                **_observed_request_kwargs(
                    payload_obj, {"headers": headers, "timeout": request_timeout}
                ),
            )
        response = None
        response = deadline_transport.post(
            url,
            **_observed_request_kwargs(
                payload_obj,
                {"headers": headers, "stream": True, "timeout": request_timeout},
                serializes_json=True,
            ),
        )
        try:
            # Headers and the entire body share the same non-sliding deadline.
            # Cache the completed body before closing native HTTP I/O so the
            # existing parser can consume it without another network operation.
            response.content
            return response
        finally:
            response.close()

    attempt_failures: list[str] = []
    attempted_base_urls: list[str] = []
    last_transport_error: req_exc.RequestException | None = None
    last_whooshd_error: WhooshdErrorDiagnostic | None = None
    last_transport_url: str = ""

    try:
        for base_url in base_urls:
            attempted_base_urls.append(base_url)
            is_gateway = base_url.endswith("/v1")
            attempt_urls = _local_attempt_urls(
                base_url,
                compat_first=compat_first,
                enable_generate_fallback=(
                    enable_generate_fallback and not strict_single_request
                ),
                allow_generate=True,
            )
            if strict_single_request:
                attempt_urls = attempt_urls[:1]
            for kind, url in attempt_urls:
                if structured_transport is not None and kind != "openai":
                    attempt_failures.append(
                        f"{url} (strict structured transport requires OpenAI-compatible endpoint)"
                    )
                    continue
                try:
                    logger.info(
                        "chat.inference.request.built",
                        extra={
                            "provider": "local",
                            "model": model,
                            "endpoint_kind": kind,
                            "has_images": _messages_contain_image_payload(
                                adapted_messages
                            ),
                            "message_count": len(adapted_messages),
                            "content_part_counts": [
                                (
                                    len(m.get("content", []))
                                    if isinstance(m.get("content"), list)
                                    else 0
                                )
                                for m in adapted_messages
                            ],
                            "stream": False,
                        },
                    )
                    if kind == "openai":
                        resp = _post_json(url, payload)
                    elif kind == "ollama_chat":
                        ollama_messages = adapted_messages
                        if _messages_contain_image_payload(adapted_messages):
                            ollama_messages = _transform_messages_for_ollama_vision(
                                adapted_messages
                            )
                        payload_ollama: Dict[str, Any] = {
                            "model": model,
                            "messages": ollama_messages,
                            "stream": False,
                        }
                        resp = _post_json(url, payload_ollama)
                    else:
                        # /api/generate expects a single prompt string. Keep it as a last resort.
                        prompt = "\n\n".join(
                            str(m.get("content") or "").strip()
                            for m in adapted_messages
                            if isinstance(m, dict)
                            and str(m.get("content") or "").strip()
                        ).strip()
                        payload_generate: Dict[str, Any] = {
                            "model": model,
                            "prompt": prompt,
                            "stream": False,
                        }
                        resp = _post_json(url, payload_generate)
                except req_exc.RequestException as exc:
                    last_transport_error = exc
                    last_transport_url = url
                    classification = _classify_transport_error(exc)
                    attempt_failures.append(f"{url} ({classification}: {exc})")
                    continue

                last_transport_url = url
                try:
                    whooshd_error = parse_whooshd_error(resp)
                except WhooshdContractVersionError as exc:
                    raise _whooshd_contract_version_failure(
                        settings=settings,
                        model=model,
                        endpoint=url,
                        runtime_policy=runtime_policy,
                        received_version=exc.received_version,
                        attempted_endpoints=[f"{url} (contract_version_unsupported)"],
                        attempted_base_urls=attempted_base_urls,
                    ) from exc
                if whooshd_error is not None:
                    last_whooshd_error = whooshd_error
                    attempt_failures.append(
                        f"{url} (HTTP {resp.status_code}: {whooshd_error.code})"
                    )
                    continue
                if resp.status_code == 404:
                    if is_gateway:
                        attempt_failures.append(
                            f"{url} (HTTP 404: endpoint requires OpenAI-compatible /v1/chat/completions)"
                        )
                    else:
                        attempt_failures.append(f"{url} (HTTP 404)")
                    continue

                if not (200 <= resp.status_code < 300):
                    detail = _extract_provider_error_message(resp, secret=api_key)
                    attempt_failures.append(
                        f"{url} (HTTP {resp.status_code}: {detail})"
                    )
                    continue

                try:
                    data = json.loads(resp.content.decode("utf-8"))
                except Exception as exc:
                    attempt_failures.append(f"{url} (invalid JSON: {exc})")
                    continue

                runtime_provenance = (
                    parse_whooshd_runtime_provenance(data.get("runtime_provenance"))
                    if isinstance(data, dict)
                    else None
                )
                response_correlation = parse_whooshd_response_correlation(resp)
                runtime_provenance = merge_whooshd_response_correlation(
                    runtime_provenance,
                    resp,
                )

                # Ollama /api/chat format
                if (
                    isinstance(data.get("message"), dict)
                    and "content" in data["message"]
                ):
                    return ProviderResponse(
                        data["message"]["content"],
                        raw_payload=data,
                        provider="local",
                        runtime_provenance=runtime_provenance,
                        response_correlation=response_correlation,
                    )

                # Ollama /api/generate format
                if "response" in data and isinstance(data.get("response"), str):
                    return ProviderResponse(
                        data.get("response") or "",
                        raw_payload=data,
                        provider="local",
                        runtime_provenance=runtime_provenance,
                        response_correlation=response_correlation,
                    )

                # OpenAI-compatible format
                choices = data.get("choices")
                if isinstance(choices, list) and choices:
                    message = choices[0].get("message")
                    if isinstance(message, dict) and "content" in message:
                        if structured_transport is not None:
                            return WhooshdStructuredResponse(
                                content=message.get("content"),
                                raw_payload=data,
                                runtime_provenance=runtime_provenance,
                                response_correlation=response_correlation,
                                command_id=structured_transport.command_id,
                                argument_schema=structured_transport.argument_schema,
                            )
                        return ProviderResponse(
                            message.get("content") or "",
                            raw_payload=data,
                            provider="local",
                            runtime_provenance=runtime_provenance,
                            response_correlation=response_correlation,
                        )

                attempt_failures.append(
                    f"{url} (response did not include assistant content)"
                )

        if last_whooshd_error is not None:
            detail = f"Whoosh'd request failed with {last_whooshd_error.code}."
            raise HTTPException(
                status_code=502,
                detail=_local_provider_failure_detail(
                    settings=settings,
                    model=model,
                    endpoint=last_transport_url or (base_urls[-1] if base_urls else ""),
                    failure_kind=whooshd_provider_failure_kind(last_whooshd_error.code),
                    message=detail,
                    provider_error=last_whooshd_error.code,
                    runtime_policy=runtime_policy,
                    attempted_endpoints=attempt_failures,
                    attempted_base_urls=attempted_base_urls,
                    whooshd_error=last_whooshd_error.as_dict(),
                ),
            )
        if last_transport_error is not None:
            detail = _format_local_connect_error(
                last_transport_url,
                last_transport_error,
                model=model,
                runtime_policy=runtime_policy,
            )
            attempt_summary = _summarize_local_attempt_failures(attempt_failures)
            detail = f"{detail} Attempted endpoints: {attempt_summary}"
            log_method = logger.error if log_exceptions else logger.warning
            log_method(
                "local inference request failed provider=%s model=%s "
                "failure_kind=%s transport=%s attempt_count=%s",
                "local",
                model,
                _provider_transport_failure_kind(last_transport_error),
                _classify_transport_error(last_transport_error),
                len(attempt_failures),
            )
            raise HTTPException(
                status_code=502,
                detail=_local_provider_failure_detail(
                    settings=settings,
                    model=model,
                    endpoint=last_transport_url,
                    failure_kind=_provider_transport_failure_kind(last_transport_error),
                    message=detail,
                    provider_error=_sanitize_provider_error(
                        str(last_transport_error),
                        secret=api_key,
                    ),
                    transport_classification=_classify_transport_error(
                        last_transport_error
                    ),
                    runtime_policy=runtime_policy,
                    attempted_endpoints=attempt_failures,
                    attempted_base_urls=attempted_base_urls,
                ),
            ) from last_transport_error
        elif local_model_resolution.strict and _all_local_attempt_failures_are_404(
            attempt_failures
        ):
            endpoint_resolution = describe_local_endpoint_resolution(
                settings,
                attempted_base_urls=base_urls,
                state="degraded",
                failure_kind=LOCAL_MODEL_UNAVAILABLE_FAILURE_KIND,
                reason=_summarize_local_attempt_failures(attempt_failures),
            )
            detail_payload = local_model_resolution.error_detail(
                attempted_endpoints=attempt_failures,
                endpoint_resolution=endpoint_resolution,
                failure_kind=LOCAL_MODEL_UNAVAILABLE_FAILURE_KIND,
                message=(
                    f"Configured local chat model '{model}' from "
                    f"{local_model_resolution.source} could not be executed; "
                    "all supported local endpoints returned HTTP 404"
                ),
            )
            log_method = logger.error if log_exceptions else logger.warning
            log_method(
                "local inference unavailable provider=%s model=%s failure_kind=%s "
                "status_code=%s attempt_count=%s",
                "local",
                model,
                LOCAL_MODEL_UNAVAILABLE_FAILURE_KIND,
                404,
                len(attempt_failures),
            )
            raise HTTPException(status_code=502, detail=detail_payload)
        else:
            detail = f"Local inference request failed for model '{model}'."

        attempt_summary = _summarize_local_attempt_failures(attempt_failures)
        detail = f"{detail} Attempted endpoints: {attempt_summary}"

        log_method = logger.error if log_exceptions else logger.warning
        log_method(
            "local inference request failed provider=%s model=%s failure_kind=%s "
            "attempt_count=%s",
            "local",
            model,
            "request_failed",
            len(attempt_failures),
        )
        raise HTTPException(status_code=502, detail=detail)
    except AcceptedChatTaskDeadlineExceeded:
        if (
            deadline_transport is not None
            and str(getattr(settings, "LOCAL_PROVIDER_VENDOR", "") or "")
            .strip()
            .lower()
            == "whooshd"
        ):
            _abort_accepted_whooshd_request(
                deadline_transport=deadline_transport,
                response=response,
                base_url=base_url,
                headers=headers,
                request_id=request_id,
                task_id=task_id,
                attempt_id=attempt_id,
            )
        raise
    finally:
        if deadline_transport is not None:
            deadline_transport.close()


def stream_local(
    messages,
    model: str,
    *,
    reasoning_mode: Optional[str] = None,
    settings: Optional[Settings] = None,
    max_tokens: Optional[int] = None,
    temperature: Optional[float] = None,
    request_id: str | None = None,
    task_id: str | None = None,
    attempt_id: str | None = None,
    cancel_check=None,
    requested_model_is_authoritative: bool = False,
    accepted_deadline: AcceptedChatTaskDeadline | None = None,
):
    settings = _resolve_settings(settings)
    local_model_resolution = resolve_local_execution_model(
        settings=settings,
        requested_model=model,
        requested_model_is_authoritative=requested_model_is_authoritative,
    )
    if not local_model_resolution.ok:
        raise HTTPException(
            status_code=400,
            detail=local_model_resolution.error_detail(),
        )
    model = local_model_resolution.model or model
    runtime_policy = resolve_local_runtime_policy(model, settings=settings)
    adapted_messages, _ = apply_local_reasoning_directive(
        messages or [],
        model,
        reasoning_mode=reasoning_mode,
        settings=settings,
    )
    api_key = settings.LOCAL_API_KEY or "local"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        WHOOSHD_CONTROL_VERSION_HEADER: WHOOSHD_CONTROL_PLANE_VERSION,
    }
    if request_id:
        headers["X-Request-ID"] = request_id
    if task_id:
        headers[CODEXIFY_TASK_ID_HEADER] = task_id
    if attempt_id:
        headers[CODEXIFY_ATTEMPT_ID_HEADER] = attempt_id
    payload: Dict[str, Any] = {
        "model": model,
        "messages": adapted_messages,
        "temperature": 0.7 if temperature is None else float(temperature),
        "stream": True,
    }
    # See `call_local` for the rationale. Same cap is applied to streaming
    # completions so the SSE event stream length matches the non-streaming
    # response length.
    if max_tokens is None:
        max_tokens = int(getattr(settings, "LOCAL_MAX_TOKENS", 2048))
    if max_tokens and int(max_tokens) > 0:
        payload["max_tokens"] = int(max_tokens)

    # ── ThreadWake segment metadata (Whoosh'd integration) ─────────────
    tw_config = _build_threadwake_config(settings)
    tw_segments = _build_threadwake_segments(adapted_messages, settings=settings)
    if tw_config is not None:
        payload["threadwake"] = tw_config
    if tw_segments is not None:
        payload["threadwake_segments"] = tw_segments

    base_urls = _resolve_local_base_candidates(settings)

    timeout = runtime_policy.request_timeout
    whooshd_monitoring = (
        str(getattr(settings, "LOCAL_PROVIDER_VENDOR", "") or "").strip().lower()
        == "whooshd"
    )

    compat_first = bool(getattr(settings, "LOCAL_COMPAT_FIRST", False))
    compat_first = compat_first or bool(
        getattr(settings, "LOCAL_PREFER_OPENAI_COMPAT", False)
    )

    response: Optional[requests.Response] = None
    response_kind = ""
    current_url = ""
    attempt_failures: list[str] = []
    attempted_base_urls: list[str] = []
    last_transport_error: req_exc.RequestException | None = None
    last_whooshd_error: WhooshdErrorDiagnostic | None = None
    cancel_monitor: _WhooshdCancellationMonitor | None = None
    deadline_transport = (
        AcceptedDeadlineTransport(accepted_deadline) if accepted_deadline else None
    )
    post_stream = deadline_transport.post if deadline_transport else requests.post

    try:
        for base_url in base_urls:
            attempted_base_urls.append(base_url)
            is_gateway = base_url.endswith("/v1")
            attempt_urls = _local_attempt_urls(
                base_url,
                compat_first=compat_first,
                enable_generate_fallback=False,
                allow_generate=False,
            )
            for kind, url in attempt_urls:
                current_url = url
                candidate_cancel_monitor: _WhooshdCancellationMonitor | None = None
                if callable(cancel_check) and whooshd_monitoring:
                    candidate_cancel_monitor = _WhooshdCancellationMonitor(
                        response=None,
                        base_url=base_url,
                        request_id=request_id,
                        task_id=task_id,
                        attempt_id=attempt_id,
                        cancel_check=cancel_check,
                    )
                    candidate_cancel_monitor.start()
                resp: Optional[requests.Response] = None
                try:
                    logger.info(
                        "chat.inference.request.built",
                        extra={
                            "provider": "local",
                            "model": model,
                            "endpoint_kind": kind,
                            "has_images": _messages_contain_image_payload(
                                adapted_messages
                            ),
                            "message_count": len(adapted_messages),
                            "content_part_counts": [
                                (
                                    len(m.get("content", []))
                                    if isinstance(m.get("content"), list)
                                    else 0
                                )
                                for m in adapted_messages
                            ],
                            "stream": True,
                        },
                    )
                    if kind == "openai":
                        resp = post_stream(
                            url,
                            **_observed_request_kwargs(
                                payload,
                                {
                                    "headers": headers,
                                    "stream": True,
                                    "timeout": timeout,
                                },
                                serializes_json=deadline_transport is not None,
                            ),
                        )
                    else:
                        ollama_messages = adapted_messages
                        if _messages_contain_image_payload(adapted_messages):
                            ollama_messages = _transform_messages_for_ollama_vision(
                                adapted_messages
                            )
                        payload_ollama = {
                            "model": model,
                            "messages": ollama_messages,
                            "temperature": (
                                0.7 if temperature is None else float(temperature)
                            ),
                            "stream": True,
                        }
                        resp = post_stream(
                            url,
                            **_observed_request_kwargs(
                                payload_ollama,
                                {
                                    "headers": headers,
                                    "stream": True,
                                    "timeout": timeout,
                                },
                                serializes_json=deadline_transport is not None,
                            ),
                        )
                except req_exc.RequestException as exc:
                    if candidate_cancel_monitor is not None:
                        candidate_cancel_monitor.stop()
                    last_transport_error = exc
                    classification = _classify_transport_error(exc)
                    attempt_failures.append(f"{url} ({classification}: {exc})")
                    continue

                except BaseException:
                    if candidate_cancel_monitor is not None:
                        candidate_cancel_monitor.stop()
                    raise

                # A candidate cancellation monitor must not become the active
                # monitor until its response is accepted. Rejected candidates
                # (unsupported endpoints, retryable statuses, or contract errors)
                # are stopped here so no daemon polling thread survives a later
                # accepted fallback attempt.
                accepted = False
                try:
                    try:
                        whooshd_error = parse_whooshd_error(
                            resp,
                            include_body=resp.status_code >= 300,
                        )
                    except WhooshdContractVersionError as exc:
                        raise _whooshd_contract_version_failure(
                            settings=settings,
                            model=model,
                            endpoint=url,
                            runtime_policy=runtime_policy,
                            received_version=exc.received_version,
                            attempted_endpoints=[
                                f"{url} (contract_version_unsupported)"
                            ],
                            attempted_base_urls=attempted_base_urls,
                        ) from exc
                    if whooshd_error is not None:
                        last_whooshd_error = whooshd_error
                        attempt_failures.append(
                            f"{url} (HTTP {resp.status_code}: {whooshd_error.code})"
                        )
                    elif resp.status_code == 404:
                        if is_gateway:
                            attempt_failures.append(
                                f"{url} (HTTP 404: endpoint requires OpenAI-compatible /v1/chat/completions)"
                            )
                        else:
                            attempt_failures.append(f"{url} (HTTP 404)")
                    elif not (200 <= resp.status_code < 300):
                        detail = _extract_provider_error_message(resp, secret=api_key)
                        attempt_failures.append(
                            f"{url} (HTTP {resp.status_code}: {detail})"
                        )
                    else:
                        accepted = True
                finally:
                    if not accepted:
                        if candidate_cancel_monitor is not None:
                            candidate_cancel_monitor.stop()
                        if resp is not None:
                            resp.close()

                if not accepted:
                    continue

                response = resp
                response_kind = kind
                if candidate_cancel_monitor is not None:
                    candidate_cancel_monitor.set_response(resp)
                    cancel_monitor = candidate_cancel_monitor
                break
            if response is not None:
                break

        if response is None:
            if last_whooshd_error is not None:
                raise HTTPException(
                    status_code=502,
                    detail=_local_provider_failure_detail(
                        settings=settings,
                        model=model,
                        endpoint=current_url,
                        failure_kind=whooshd_provider_failure_kind(
                            last_whooshd_error.code
                        ),
                        message=(
                            f"Whoosh'd request failed with {last_whooshd_error.code}."
                        ),
                        provider_error=last_whooshd_error.code,
                        runtime_policy=runtime_policy,
                        attempted_endpoints=attempt_failures,
                        attempted_base_urls=attempted_base_urls,
                        whooshd_error=last_whooshd_error.as_dict(),
                    ),
                )
            if last_transport_error is not None:
                detail = _format_local_connect_error(
                    current_url,
                    last_transport_error,
                    model=model,
                    runtime_policy=runtime_policy,
                )
                summary = _summarize_local_attempt_failures(attempt_failures)
                detail = f"{detail} Attempted endpoints: {summary}"
                raise HTTPException(
                    status_code=502,
                    detail=_local_provider_failure_detail(
                        settings=settings,
                        model=model,
                        endpoint=current_url,
                        failure_kind=_provider_transport_failure_kind(
                            last_transport_error
                        ),
                        message=detail,
                        provider_error=_sanitize_provider_error(
                            str(last_transport_error),
                            secret=api_key,
                        ),
                        transport_classification=_classify_transport_error(
                            last_transport_error
                        ),
                        runtime_policy=runtime_policy,
                        attempted_endpoints=attempt_failures,
                        attempted_base_urls=attempted_base_urls,
                    ),
                ) from last_transport_error
            elif local_model_resolution.strict and _all_local_attempt_failures_are_404(
                attempt_failures
            ):
                endpoint_resolution = describe_local_endpoint_resolution(
                    settings,
                    attempted_base_urls=base_urls,
                    state="degraded",
                    failure_kind=LOCAL_MODEL_UNAVAILABLE_FAILURE_KIND,
                    reason=_summarize_local_attempt_failures(attempt_failures),
                )
                raise HTTPException(
                    status_code=502,
                    detail=local_model_resolution.error_detail(
                        attempted_endpoints=attempt_failures,
                        endpoint_resolution=endpoint_resolution,
                        failure_kind=LOCAL_MODEL_UNAVAILABLE_FAILURE_KIND,
                        message=(
                            f"Configured local chat model '{model}' from "
                            f"{local_model_resolution.source} could not be executed; "
                            "all supported local endpoints returned HTTP 404"
                        ),
                    ),
                )
            else:
                detail = f"Local inference request failed for model '{model}'."
            summary = _summarize_local_attempt_failures(attempt_failures)
            raise HTTPException(
                status_code=502,
                detail=f"{detail} Attempted endpoints: {summary}",
            )

        try:
            finish_reason: str | None = None
            visible_output_emitted = False
            runtime_provenance: dict[str, Any] | None = None
            response_correlation: dict[str, Any] | None = None
            parsed_response_provenance: WhooshdRuntimeProvenance | None = None
            response_headers = getattr(response, "headers", {}) or {}
            header_provenance = response_headers.get(WHOOSHD_RUNTIME_PROVENANCE_HEADER)
            if header_provenance:
                try:
                    parsed_header = parse_whooshd_runtime_provenance(
                        json.loads(str(header_provenance))
                    )
                except Exception:
                    parsed_header = None
                if parsed_header is not None:
                    parsed_response_provenance = parsed_header
            parsed_response_provenance = merge_whooshd_response_correlation(
                parsed_response_provenance,
                response,
            )
            if parsed_response_provenance is not None:
                runtime_provenance = parsed_response_provenance.as_dict()
            # Capture response correlation independently of runtime provenance so
            # header-only Whoosh'd request IDs survive even when the upstream did
            # not emit a bounded runtime-provenance block. Keeps streaming aligned
            # with the non-streaming path in ``call_local``. An empty mapping is
            # normalized to ``None`` so absent correlation is never persisted as a
            # synthesized identifier.
            response_correlation = parse_whooshd_response_correlation(response) or None
            if callable(cancel_check):
                if cancel_monitor is None:
                    cancel_monitor = _WhooshdCancellationMonitor(
                        response=response,
                        base_url=base_url,
                        request_id=request_id,
                        task_id=task_id,
                        attempt_id=attempt_id,
                        cancel_check=cancel_check,
                    )
                    cancel_monitor.start()
            for raw_line in response.iter_lines(decode_unicode=False):
                if cancel_monitor and cancel_monitor.cancelled.is_set():
                    return CompletionTerminalEvidence(
                        status=CompletionTerminalStatus.CANCELLED,
                        visible_output_emitted=visible_output_emitted,
                        explicit_provider_terminal_observed=False,
                        finish_reason=finish_reason,
                        transport_ended_cleanly=False,
                        provider="local",
                        model=model,
                        failure_kind="cancelled",
                        retry_permitted=False,
                        runtime_provenance=runtime_provenance,
                        response_correlation=response_correlation,
                    )
                if not raw_line:
                    continue
                line = raw_line.decode("utf-8", errors="replace")
                if line.startswith("data:"):
                    data = line[5:].strip()
                else:
                    data = line.strip()
                if not data:
                    continue
                if data == "[DONE]":
                    return CompletionTerminalEvidence(
                        status=CompletionTerminalStatus.SUCCESS,
                        visible_output_emitted=visible_output_emitted,
                        explicit_provider_terminal_observed=True,
                        finish_reason=finish_reason,
                        transport_ended_cleanly=True,
                        provider="local",
                        model=model,
                        runtime_provenance=runtime_provenance,
                        response_correlation=response_correlation,
                    )
                try:
                    chunk = json.loads(data)
                except Exception:
                    return CompletionTerminalEvidence(
                        status=CompletionTerminalStatus.MALFORMED_TERMINAL,
                        visible_output_emitted=visible_output_emitted,
                        explicit_provider_terminal_observed=False,
                        finish_reason=finish_reason,
                        transport_ended_cleanly=False,
                        provider="local",
                        model=model,
                        failure_kind="malformed_stream_frame",
                        retry_permitted=not visible_output_emitted,
                        runtime_provenance=runtime_provenance,
                        response_correlation=response_correlation,
                    )
                try:
                    parsed_provenance = parse_whooshd_runtime_provenance(
                        chunk.get("runtime_provenance")
                        if isinstance(chunk, dict)
                        else None
                    )
                    if parsed_provenance is not None:
                        parsed_provenance = merge_whooshd_response_correlation(
                            parsed_provenance,
                            response,
                        )
                        runtime_provenance = parsed_provenance.as_dict()
                    if isinstance(chunk.get("error"), (dict, str)):
                        return CompletionTerminalEvidence(
                            status=CompletionTerminalStatus.PROVIDER_ERROR,
                            visible_output_emitted=visible_output_emitted,
                            explicit_provider_terminal_observed=True,
                            finish_reason=finish_reason,
                            transport_ended_cleanly=True,
                            provider="local",
                            model=model,
                            failure_kind="provider_error_frame",
                            retry_permitted=not visible_output_emitted,
                            runtime_provenance=runtime_provenance,
                            response_correlation=response_correlation,
                        )
                    # OpenAI-compatible SSE or Ollama /api/chat streaming
                    choice = chunk.get("choices", [{}])[0]
                    if choice.get("finish_reason") is not None:
                        finish_reason = str(choice.get("finish_reason"))
                    delta = choice.get("delta") or {}
                    token = (
                        delta.get("content")
                        or choice.get("message", {}).get("content")
                        or choice.get("text")
                    )
                    if not token and isinstance(chunk.get("message"), dict):
                        # Ollama /api/chat streaming shape:
                        # {"message":{"role":"assistant","content":"..."}, ...}
                        token = chunk["message"].get("content")
                    if not token and isinstance(chunk.get("response"), str):
                        # Ollama /api/generate streaming shape.
                        token = chunk.get("response")
                    if token:
                        visible_output_emitted = True
                        yield token
                    if response_kind != "openai" and chunk.get("done") is True:
                        return CompletionTerminalEvidence(
                            status=CompletionTerminalStatus.SUCCESS,
                            visible_output_emitted=visible_output_emitted,
                            explicit_provider_terminal_observed=True,
                            finish_reason=str(
                                chunk.get("done_reason") or finish_reason or "stop"
                            ),
                            transport_ended_cleanly=True,
                            provider="local",
                            model=model,
                            runtime_provenance=runtime_provenance,
                            response_correlation=response_correlation,
                        )
                except Exception:
                    return CompletionTerminalEvidence(
                        status=CompletionTerminalStatus.MALFORMED_TERMINAL,
                        visible_output_emitted=visible_output_emitted,
                        explicit_provider_terminal_observed=False,
                        finish_reason=finish_reason,
                        transport_ended_cleanly=False,
                        provider="local",
                        model=model,
                        failure_kind="malformed_stream_frame",
                        retry_permitted=not visible_output_emitted,
                        runtime_provenance=runtime_provenance,
                        response_correlation=response_correlation,
                    )
            if cancel_monitor and cancel_monitor.cancelled.is_set():
                return CompletionTerminalEvidence(
                    status=CompletionTerminalStatus.CANCELLED,
                    visible_output_emitted=visible_output_emitted,
                    explicit_provider_terminal_observed=False,
                    finish_reason=finish_reason,
                    transport_ended_cleanly=False,
                    provider="local",
                    model=model,
                    failure_kind="cancelled",
                    retry_permitted=False,
                    runtime_provenance=runtime_provenance,
                    response_correlation=response_correlation,
                )
            return CompletionTerminalEvidence(
                status=CompletionTerminalStatus.STREAM_INCOMPLETE,
                visible_output_emitted=visible_output_emitted,
                explicit_provider_terminal_observed=False,
                finish_reason=finish_reason,
                transport_ended_cleanly=False,
                provider="local",
                model=model,
                failure_kind="missing_stream_terminal",
                retry_permitted=not visible_output_emitted,
                runtime_provenance=runtime_provenance,
                response_correlation=response_correlation,
            )
        except req_exc.RequestException as exc:
            if cancel_monitor and cancel_monitor.cancelled.is_set():
                return CompletionTerminalEvidence(
                    status=CompletionTerminalStatus.CANCELLED,
                    visible_output_emitted=False,
                    explicit_provider_terminal_observed=False,
                    finish_reason=None,
                    transport_ended_cleanly=False,
                    provider="local",
                    model=model,
                    failure_kind="cancelled",
                    retry_permitted=False,
                    runtime_provenance=runtime_provenance,
                    response_correlation=response_correlation,
                )
            detail = _format_local_connect_error(
                current_url,
                exc,
                model=model,
                runtime_policy=runtime_policy,
            )
            summary = _summarize_local_attempt_failures(attempt_failures)
            detail = f"{detail} Attempted endpoints: {summary}"
            logger.warning(
                "local streaming inference failed provider=%s model=%s "
                "failure_kind=%s attempt_count=%s",
                "local",
                model,
                _provider_transport_failure_kind(exc),
                len(attempt_failures),
            )
            raise HTTPException(
                status_code=502,
                detail=_local_provider_failure_detail(
                    settings=settings,
                    model=model,
                    endpoint=current_url,
                    failure_kind=_provider_transport_failure_kind(exc),
                    message=detail,
                    provider_error=_sanitize_provider_error(
                        str(exc),
                        secret=api_key,
                    ),
                    transport_classification=_classify_transport_error(exc),
                    runtime_policy=runtime_policy,
                    attempted_endpoints=attempt_failures,
                    attempted_base_urls=attempted_base_urls,
                ),
            ) from exc
    except AcceptedChatTaskDeadlineExceeded:
        # Deadline exhaustion stays distinct from user cancellation.
        if whooshd_monitoring and deadline_transport is not None:
            _abort_accepted_whooshd_request(
                deadline_transport=deadline_transport,
                response=response,
                base_url=base_url,
                headers=headers,
                request_id=request_id,
                task_id=task_id,
                attempt_id=attempt_id,
            )
        raise
    finally:
        if cancel_monitor is not None:
            cancel_monitor.stop()
        if response is not None:
            try:
                response.close()
            except Exception:
                pass
        if deadline_transport is not None:
            deadline_transport.close()


def call_groq(
    messages,
    model: str,
    *,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    settings: Optional[Settings] = None,
    accepted_deadline: AcceptedChatTaskDeadline | None = None,
):
    settings = _resolve_settings(settings)
    try:
        assert_egress_allowed("groq", settings=settings)
    except EgressDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    api_key = settings.GROQ_API_KEY
    if not api_key:
        raise HTTPException(status_code=400, detail="GROQ_API_KEY is not configured")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0.7 if temperature is None else float(temperature),
    }
    if max_tokens is not None:
        payload["max_tokens"] = int(max_tokens)
    base_url = (settings.GROQ_BASE_URL or _DEFAULT_GROQ_BASE).rstrip("/")
    url = f"{base_url}/openai/v1/chat/completions"

    try:
        response = _post_provider_request(
            url,
            json=payload,
            headers=headers,
            timeout=30,
            accepted_deadline=accepted_deadline,
        )
    except req_exc.RequestException as exc:
        detail = _sanitize_provider_error(str(exc), secret=api_key)
        logger.exception(
            "GROQ backend request error model=%s endpoint=%s transport=%s",
            model,
            url,
            _classify_transport_error(exc),
        )
        raise HTTPException(
            status_code=502,
            detail=_provider_failure_detail(
                provider="groq",
                model=model,
                endpoint=url,
                failure_kind=GuardianProviderFailureKind.REQUEST_ERROR.value,
                message=f"Groq request failed: {detail}",
                provider_error=detail,
                transport_classification=_classify_transport_error(exc),
            ),
        ) from exc

    if not (200 <= response.status_code < 300):
        detail = _extract_provider_error_message(response, secret=api_key)
        logger.error(
            "GROQ backend non-2xx model=%s endpoint=%s status=%s "
            "failure_kind=%s provider_error_present=%s",
            model,
            url,
            response.status_code,
            "provider_http_error",
            bool(detail),
        )
        raise HTTPException(
            status_code=502,
            detail=_provider_failure_detail(
                provider="groq",
                model=model,
                endpoint=url,
                failure_kind="http_error",
                message=f"Groq request failed ({response.status_code}): {detail}",
                upstream_status=response.status_code,
                provider_error=detail,
            ),
        )

    try:
        data = response.json()
        return data["choices"][0]["message"]["content"]
    except Exception as exc:
        detail = _sanitize_provider_error(str(exc), secret=api_key)
        logger.exception(
            "GROQ backend response parse error model=%s endpoint=%s",
            model,
            url,
        )
        raise HTTPException(
            status_code=502,
            detail=_provider_failure_detail(
                provider="groq",
                model=model,
                endpoint=url,
                failure_kind="parse_error",
                message=f"Groq response parse failed: {detail}",
                provider_error=detail,
            ),
        ) from exc


def _call_openai_compatible_chat(
    *,
    provider_name: str,
    provider_display_name: str,
    egress_target: str,
    api_key: str | None,
    base_url: str | None,
    default_base_url: str,
    base_path: str,
    messages,
    model: str,
    temperature: Optional[float],
    max_tokens: Optional[int],
    timeout: float,
    settings: Settings,
    thinking_effort: str | None = None,
    typed_failure_kinds: bool = False,
    accepted_deadline: AcceptedChatTaskDeadline | None = None,
):
    from guardian.metering.runtime import require_context

    require_context(provider_name)
    try:
        assert_egress_allowed(egress_target, settings=settings)
    except EgressDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    clean_api_key = str(api_key or "").strip()
    if not clean_api_key:
        raise HTTPException(
            status_code=400,
            detail=f"{provider_name.upper()}_API_KEY is not configured",
        )

    resolved_base = str(base_url or default_base_url or "").strip().rstrip("/")
    if not resolved_base:
        raise HTTPException(
            status_code=400,
            detail=f"{provider_name.upper()}_API_BASE is not configured",
        )

    headers = {
        "Authorization": f"Bearer {clean_api_key}",
        "Content-Type": "application/json",
    }
    payload: Dict[str, Any] = {"model": model, "messages": messages}
    if thinking_effort is not None and thinking_effort != "default":
        payload["reasoning_effort"] = thinking_effort
    if provider_name == "openai" and is_openai_gpt6_model(model):
        # These models require the upstream sampling default.
        if max_tokens is not None:
            payload["max_completion_tokens"] = int(max_tokens)
    else:
        payload["temperature"] = 0.7 if temperature is None else float(temperature)
        if max_tokens is not None:
            payload["max_tokens"] = int(max_tokens)
    url = f"{resolved_base}{base_path}"

    try:
        response = _post_provider_request(
            url,
            json=payload,
            headers=headers,
            timeout=float(timeout),
            accepted_deadline=accepted_deadline,
        )
    except req_exc.RequestException as exc:
        detail = _sanitize_provider_error(str(exc), secret=clean_api_key)
        transport_classification = _classify_transport_error(exc)
        failure_kind = (
            _provider_transport_failure_kind(exc)
            if typed_failure_kinds
            else GuardianProviderFailureKind.REQUEST_ERROR.value
        )
        logger.exception(
            "%s backend request error model=%s endpoint=%s transport=%s",
            provider_display_name,
            model,
            url,
            transport_classification,
        )
        raise HTTPException(
            status_code=502,
            detail=_provider_failure_detail(
                provider=provider_name,
                model=model,
                endpoint=url,
                failure_kind=failure_kind,
                message=f"{provider_display_name} request failed: {detail}",
                provider_error=detail,
                transport_classification=transport_classification,
            ),
        ) from exc

    if not (200 <= response.status_code < 300):
        detail = _extract_provider_error_message(response, secret=clean_api_key)
        logger.error(
            "%s backend non-2xx model=%s endpoint=%s status=%s "
            "failure_kind=%s provider_error_present=%s",
            provider_display_name,
            model,
            url,
            response.status_code,
            "provider_http_error",
            bool(detail),
        )
        raise HTTPException(
            status_code=502,
            detail=_provider_failure_detail(
                provider=provider_name,
                model=model,
                endpoint=url,
                failure_kind=(
                    "provider_http_error" if typed_failure_kinds else "http_error"
                ),
                message=(
                    f"{provider_display_name} request failed "
                    f"({response.status_code}): {detail}"
                ),
                upstream_status=response.status_code,
                provider_error=detail,
            ),
        )

    try:
        data = response.json()
        return data["choices"][0]["message"]["content"]
    except Exception as exc:
        detail = _sanitize_provider_error(str(exc), secret=clean_api_key)
        logger.exception(
            "%s backend response parse error model=%s endpoint=%s",
            provider_display_name,
            model,
            url,
        )
        raise HTTPException(
            status_code=502,
            detail=_provider_failure_detail(
                provider=provider_name,
                model=model,
                endpoint=url,
                failure_kind=(
                    "provider_payload_error" if typed_failure_kinds else "parse_error"
                ),
                message=f"{provider_display_name} response parse failed: {detail}",
                provider_error=detail,
            ),
        ) from exc


def call_openai(
    messages,
    model: str,
    *,
    thinking_effort: str | None = None,
    reasoning_mode: str | None = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    settings: Optional[Settings] = None,
    accepted_deadline: AcceptedChatTaskDeadline | None = None,
):
    settings = _resolve_settings(settings)
    if is_openai_gpt6_model(model):
        model = normalize_model_id(model).lower()
        if model not in configured_openai_gpt6_models(settings):
            raise HTTPException(
                status_code=400,
                detail=f"Requested model '{model}' is not available for provider 'openai'",
            )
    validate_effort(thinking_effort, "openai", model, reasoning_mode, settings)
    return _call_openai_compatible_chat(
        provider_name="openai",
        thinking_effort=thinking_effort,
        provider_display_name="OpenAI",
        egress_target="openai",
        api_key=settings.OPENAI_API_KEY,
        base_url=settings.OPENAI_BASE_URL,
        default_base_url=_DEFAULT_OPENAI_BASE,
        base_path="/v1/chat/completions",
        messages=messages,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=30.0,
        settings=settings,
        accepted_deadline=accepted_deadline,
    )


def call_deepseek(
    messages,
    model: str,
    *,
    temperature: Optional[float] = None,
    reasoning_mode: Optional[str] = None,
    _validated_thinking_effort: str | None = None,
    max_tokens: Optional[int] = None,
    tools: Optional[list[dict[str, Any]]] = None,
    settings: Optional[Settings] = None,
    accepted_deadline: AcceptedChatTaskDeadline | None = None,
):
    settings = _resolve_settings(settings)
    try:
        assert_egress_allowed("deepseek", settings=settings)
    except EgressDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    api_key = str(settings.DEEPSEEK_API_KEY or "").strip()
    if not api_key:
        raise HTTPException(
            status_code=400, detail="DEEPSEEK_API_KEY is not configured"
        )
    base = str(settings.DEEPSEEK_BASE_URL or _DEFAULT_DEEPSEEK_BASE).strip().rstrip("/")
    request_tools = tools
    if tools and any(
        isinstance(item, dict) and item.get("command_id") for item in tools
    ):
        request_tools, _aliases = build_tool_definitions(tools)
    # The router checked the roster for this attempt. Recheck current route and mode.
    validate_effort(
        _validated_thinking_effort,
        "deepseek",
        model,
        reasoning_mode,
        settings,
    )
    payload = build_deepseek_payload(
        model=model,
        messages=messages,
        reasoning_mode=reasoning_mode,
        temperature=temperature,
        tools=request_tools,
        thinking_effort=_validated_thinking_effort,
    )
    if max_tokens is not None:
        payload["max_tokens"] = int(max_tokens)
    url = f"{base}/v1/chat/completions"
    try:
        response = _post_provider_request(
            url,
            json=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=30.0,
            accepted_deadline=accepted_deadline,
        )
    except req_exc.RequestException as exc:
        detail = _sanitize_provider_error(str(exc), secret=api_key)
        raise HTTPException(
            status_code=502, detail=f"DeepSeek request failed: {detail}"
        ) from exc
    if not (200 <= response.status_code < 300):
        detail = _extract_provider_error_message(response, secret=api_key)
        raise HTTPException(
            status_code=502,
            detail=f"DeepSeek request failed ({response.status_code}): {detail}",
        )
    try:
        raw_payload = response.json()
        parsed = parse_deepseek_response(raw_payload)
        aliases: dict[str, str] = {}
        if tools and any(
            isinstance(item, dict) and item.get("command_id") for item in tools
        ):
            _definitions, aliases = build_tool_definitions(tools)
        if aliases:
            parsed = dataclasses.replace(
                parsed,
                tool_calls=normalize_deepseek_tool_calls(parsed, aliases),
            )
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail="DeepSeek response parse failed"
        ) from exc
    return parsed


def call_alibaba(
    messages,
    model: str,
    *,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    settings: Optional[Settings] = None,
    accepted_deadline: AcceptedChatTaskDeadline | None = None,
):
    settings = _resolve_settings(settings)
    if not bool(getattr(settings, "ALLOW_CLOUD_PROVIDERS", True)):
        raise HTTPException(
            status_code=403,
            detail="Egress 'alibaba' blocked: ALLOW_CLOUD_PROVIDERS=false.",
        )

    api_key = str(settings.ALIBABA_API_KEY or "").strip()
    base_url_raw = settings.ALIBABA_API_BASE
    if base_url_raw is None:
        base_url = _DEFAULT_ALIBABA_BASE
    else:
        base_url = str(base_url_raw).strip()
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail=_provider_failure_detail(
                provider="alibaba",
                model=model,
                endpoint=endpoint,
                failure_kind="auth_config_error",
                message="Alibaba provider credentials are not configured",
                provider_error="ALIBABA_API_KEY is not configured",
            ),
        )
    if not base_url:
        raise HTTPException(
            status_code=400,
            detail=_provider_failure_detail(
                provider="alibaba",
                model=model,
                endpoint=endpoint,
                failure_kind="auth_config_error",
                message="Alibaba provider endpoint is not configured",
                provider_error="ALIBABA_API_BASE is not configured",
            ),
        )
    return _call_openai_compatible_chat(
        provider_name="alibaba",
        provider_display_name="Alibaba",
        egress_target="alibaba",
        api_key=settings.ALIBABA_API_KEY,
        base_url=settings.ALIBABA_API_BASE,
        default_base_url=_DEFAULT_ALIBABA_BASE,
        base_path="/chat/completions",
        messages=messages,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=float(
            getattr(
                settings,
                "ALIBABA_TIMEOUT_SECONDS",
                getattr(settings, "LLM_REQUEST_TIMEOUT_SECONDS", 60),
            )
        ),
        settings=settings,
        accepted_deadline=accepted_deadline,
        typed_failure_kinds=True,
    )


def _sanitize_provider_error(message: str, *, secret: str | None = None) -> str:
    detail = (message or "").strip()
    if secret:
        detail = detail.replace(secret, "<redacted>")
    return detail or "request failed"


def _extract_provider_error_message(
    response: requests.Response,
    *,
    secret: str | None = None,
) -> str:
    text = ""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                text = str(error.get("message") or "").strip()
            elif isinstance(error, str):
                text = error.strip()
            if not text:
                text = str(payload.get("message") or "").strip()
    except Exception:
        text = ""

    if not text:
        text = (response.text or "").strip() or f"HTTP {response.status_code}"
    return _sanitize_provider_error(text, secret=secret)


def _anthropic_text_block(
    text: str,
    *,
    cacheable: bool = False,
) -> dict[str, Any]:
    block: dict[str, Any] = {
        "type": "text",
        "text": str(text or "").strip(),
    }
    if cacheable:
        block["cache_control"] = {"type": "ephemeral"}
    return block


def _anthropic_image_block(source: dict[str, Any]) -> dict[str, Any] | None:
    source_type = str(source.get("type") or "").strip().lower()
    if source_type == "base64":
        data = str(source.get("data") or "").strip()
        media_type = str(source.get("media_type") or "").strip()
        if not data or not media_type:
            return None
        return {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": media_type,
                "data": data,
            },
        }

    url = str(source.get("url") or "").strip()
    if url.startswith("data:"):
        media_type, separator, data = url[5:].partition(";base64,")
        if not separator or not media_type.startswith("image/") or not data:
            return None
        return {
            "type": "image",
            "source": {"type": "base64", "media_type": media_type, "data": data},
        }
    if source_type == "url" or url:
        if not url:
            return None
        return {
            "type": "image",
            "source": {
                "type": "url",
                "url": url,
            },
        }

    data = str(source.get("data") or "").strip()
    media_type = str(source.get("media_type") or "").strip()
    if data and media_type:
        return {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": media_type,
                "data": data,
            },
        }
    return None


def _coerce_anthropic_content_blocks(content: Any) -> list[dict[str, Any]]:
    if isinstance(content, list):
        blocks: list[dict[str, Any]] = []
        for item in content:
            if isinstance(item, dict):
                block = _clone_content_block(item)
                block_type = str(block.get("type") or "").strip().lower()
                if block_type:
                    if block_type == "text":
                        text = str(block.get("text") or "").strip()
                        if not text:
                            continue
                        block["text"] = text
                        blocks.append(block)
                        continue
                    if block_type == "image_url":
                        image_url = block.get("image_url")
                        if isinstance(image_url, dict):
                            image_block = _anthropic_image_block(image_url)
                            if image_block is not None:
                                blocks.append(image_block)
                        continue
                    if block_type == "image":
                        source = block.get("source")
                        if isinstance(source, dict):
                            image_block = _anthropic_image_block(source)
                            if image_block is not None:
                                blocks.append(image_block)
                                continue
                            if str(source.get("type") or "").strip().lower() in {
                                "base64",
                                "url",
                            }:
                                blocks.append(block)
                                continue
                    if block_type in {"thinking", "tool_use", "tool_result"}:
                        blocks.append(block)
                        continue
                text = _coerce_text(item).strip()
                if text:
                    blocks.append(_anthropic_text_block(text))
                continue
            text = str(item or "").strip()
            if text:
                blocks.append(_anthropic_text_block(text))
        return blocks

    if isinstance(content, dict):
        block = _clone_content_block(content)
        block_type = str(block.get("type") or "").strip().lower()
        if block_type:
            if block_type == "text":
                text = str(block.get("text") or "").strip()
                if text:
                    block["text"] = text
                    return [block]
                return []
            if block_type == "image_url":
                image_url = block.get("image_url")
                if isinstance(image_url, dict):
                    image_block = _anthropic_image_block(image_url)
                    if image_block is not None:
                        return [image_block]
                return []
            if block_type == "image":
                source = block.get("source")
                if isinstance(source, dict):
                    image_block = _anthropic_image_block(source)
                    if image_block is not None:
                        return [image_block]
                    if str(source.get("type") or "").strip().lower() in {
                        "base64",
                        "url",
                    }:
                        return [block]
                return []
            if block_type in {"thinking", "tool_use", "tool_result"}:
                return [block]

    text = str(content or "").strip()
    return [_anthropic_text_block(text)] if text else []


def _normalize_messages_for_anthropic(
    messages: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], str | list[dict[str, Any]] | None]:
    return _normalize_messages_for_anthropic_with_meta(messages, None)


def _normalize_messages_for_anthropic_with_meta(
    messages: list[dict[str, Any]],
    prompt_meta: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], str | list[dict[str, Any]] | None]:
    system_parts: list[str] = []
    normalized: list[dict[str, Any]] = []

    for raw in messages:
        if not isinstance(raw, dict):
            continue
        role = str(raw.get("role") or "user").strip().lower() or "user"
        content = raw.get("content")
        if role == "system":
            text = str(_coerce_text(content) or "").strip()
            if not text:
                continue
            system_parts.append(text)
            continue

        content_blocks = _coerce_anthropic_content_blocks(content)
        if not content_blocks:
            continue
        if role not in {"user", "assistant"}:
            role = "user"
        normalized.append({"role": role, "content": content_blocks})

    if not normalized:
        normalized = [{"role": "user", "content": [{"type": "text", "text": ""}]}]

    if prompt_meta:
        segments = prompt_meta.get("segments")
        if isinstance(segments, list):
            system_blocks: list[dict[str, Any]] = []
            cacheable_indexes: list[int] = []
            for segment in segments:
                if not isinstance(segment, dict):
                    continue
                text = str(segment.get("text") or "").strip()
                if not text:
                    continue
                cacheable = bool(segment.get("cacheable"))
                if cacheable:
                    cacheable_indexes.append(len(system_blocks))
                system_blocks.append(_anthropic_text_block(text))
            if system_blocks:
                if cacheable_indexes:
                    system_blocks[cacheable_indexes[-1]]["cache_control"] = {
                        "type": "ephemeral"
                    }
                return normalized, system_blocks

    system_text = "\n\n".join(part for part in system_parts if part).strip()
    return normalized, (system_text or None)


def _extract_anthropic_text(payload: dict[str, Any]) -> str:
    content = payload.get("content")
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if str(block.get("type") or "").strip() != "text":
            continue
        text = str(block.get("text") or "").strip()
        if text:
            parts.append(text)
    return "".join(parts)


def call_minimax(
    messages,
    model: str,
    *,
    thinking_effort: str | None = None,
    reasoning_mode: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    prompt_meta: Optional[dict[str, Any]] = None,
    settings: Optional[Settings] = None,
    accepted_deadline: AcceptedChatTaskDeadline | None = None,
):
    """Call MiniMax via OpenAI- or Anthropic-compatible endpoints."""
    settings = _resolve_settings(settings)

    try:
        assert_egress_allowed("minimax", settings=settings)
    except EgressDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    api_key = (settings.MINIMAX_API_KEY or "").strip()
    endpoint_hint = "minimax://chat/completions"
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail=_provider_failure_detail(
                provider="minimax",
                model=model,
                endpoint=endpoint_hint,
                failure_kind="auth_config_error",
                message="MiniMax provider credentials are not configured",
                provider_error="MINIMAX_API_KEY is not configured",
            ),
        )

    base_url = (settings.MINIMAX_API_BASE or "").strip().rstrip("/")
    if base_url:
        endpoint_hint = f"{base_url}/chat/completions"
    if not base_url:
        raise HTTPException(
            status_code=400,
            detail=_provider_failure_detail(
                provider="minimax",
                model=model,
                endpoint=endpoint_hint,
                failure_kind="auth_config_error",
                message="MiniMax provider endpoint is not configured",
                provider_error="MINIMAX_API_BASE is not configured",
            ),
        )

    api_flavor = str(getattr(settings, "MINIMAX_API_FLAVOR", "anthropic") or "")
    api_flavor = api_flavor.strip().lower() or "anthropic"
    if api_flavor not in {"openai", "anthropic"}:
        raise HTTPException(
            status_code=400,
            detail="MINIMAX_API_FLAVOR must be one of: openai, anthropic",
        )

    validate_effort(thinking_effort, "minimax", model, reasoning_mode, settings)
    if api_flavor == "anthropic":
        (
            anthropic_messages,
            system_prompt,
        ) = _normalize_messages_for_anthropic_with_meta(messages, prompt_meta)
        payload: Dict[str, Any] = {
            "model": model,
            "messages": anthropic_messages,
            "temperature": 0.7 if temperature is None else float(temperature),
            "max_tokens": int(
                max_tokens
                if max_tokens is not None
                else getattr(settings, "MINIMAX_ANTHROPIC_MAX_TOKENS", 1024)
            ),
        }
        if system_prompt:
            payload["system"] = system_prompt
        headers = {
            "x-api-key": api_key,
            "anthropic-version": str(
                getattr(settings, "MINIMAX_ANTHROPIC_VERSION", "2023-06-01")
                or "2023-06-01"
            ),
            "Content-Type": "application/json",
        }
        if str(reasoning_mode or "").strip().lower() in {"think", "/think"}:
            payload["thinking"] = (
                {"type": "adaptive"}
                if model == "MiniMax-M3.1-Flash"
                else {
                    "type": "enabled",
                    "budget_tokens": 1024,
                }
            )
        if base_url.endswith("/v1"):
            url = f"{base_url}/messages"
        else:
            url = f"{base_url}/v1/messages"
    else:
        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.7 if temperature is None else float(temperature),
            "reasoning_split": True,
        }
        if max_tokens is not None:
            payload["max_tokens"] = int(max_tokens)
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        url = f"{base_url}/chat/completions"

    if thinking_effort not in (None, "default"):
        if api_flavor == "anthropic":
            payload["output_config"] = {"effort": thinking_effort}
        else:
            payload["reasoning_effort"] = thinking_effort

    timeout = float(
        getattr(
            settings,
            "MINIMAX_TIMEOUT_SECONDS",
            getattr(settings, "LLM_REQUEST_TIMEOUT_SECONDS", 60),
        )
    )

    try:
        response = _post_provider_request(
            url,
            json=payload,
            headers=headers,
            timeout=timeout,
            accepted_deadline=accepted_deadline,
        )
    except req_exc.RequestException as exc:
        detail = _sanitize_provider_error(str(exc), secret=api_key)
        transport_classification = _classify_transport_error(exc)
        logger.exception(
            "MiniMax backend request error model=%s endpoint=%s transport=%s",
            model,
            url,
            transport_classification,
        )
        raise HTTPException(
            status_code=502,
            detail=_provider_failure_detail(
                provider="minimax",
                model=model,
                endpoint=url,
                failure_kind=_provider_transport_failure_kind(exc),
                message=f"MiniMax request failed: {detail}",
                provider_error=detail,
                transport_classification=transport_classification,
            ),
        ) from exc

    if not (200 <= response.status_code < 300):
        detail = _extract_provider_error_message(response, secret=api_key)
        raise HTTPException(
            status_code=502,
            detail=_provider_failure_detail(
                provider="minimax",
                model=model,
                endpoint=url,
                failure_kind="provider_http_error",
                message=f"MiniMax request failed ({response.status_code}): {detail}",
                upstream_status=response.status_code,
                provider_error=detail,
            ),
        )

    try:
        data = response.json()
        if api_flavor == "anthropic":
            return ProviderResponse(
                _extract_anthropic_text(data),
                raw_payload=data,
                content_blocks=data.get("content"),
                provider="minimax",
            )
        choices = data.get("choices")
        if isinstance(choices, list) and choices:
            message = choices[0].get("message")
            if isinstance(message, dict):
                return ProviderResponse(
                    _coerce_text(message.get("content")),
                    raw_payload=data,
                    content_blocks=message.get("content"),
                    provider="minimax",
                )
        raise KeyError("content")
    except Exception as exc:
        detail = _sanitize_provider_error(str(exc), secret=api_key)
        logger.exception(
            "MiniMax backend response parse error model=%s endpoint=%s",
            model,
            url,
        )
        raise HTTPException(
            status_code=502,
            detail=_provider_failure_detail(
                provider="minimax",
                model=model,
                endpoint=url,
                failure_kind="provider_payload_error",
                message=f"MiniMax response parse failed: {detail}",
                provider_error=detail,
            ),
        ) from exc
