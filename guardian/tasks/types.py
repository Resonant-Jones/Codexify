"""Task type definitions for async execution."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, TypedDict

from guardian.agents.coding_agent_contracts import (
    CodingAgentAdapterKind,
    CodingAgentPermissionPolicy,
)
from guardian.core.request_correlation import (
    is_safe_identifier,
    normalize_optional_identifier,
    normalize_request_id,
)
from guardian.hosted_rooms.actor_tokens import GUARDIAN_REF, RESIDENT_SOURCE
from guardian.protocol_tokens import (
    DELEGATION_SUMMARY_OUTCOME_TYPE,
    DelegationJobStatus,
)
from guardian.tasks.chat_deadline import (
    DEADLINE_FIELDS,
    parse_accepted_chat_task_deadline,
)

GITHUB_WATCHDOG_REVIEW_TASK_TYPE = "github_watchdog_review"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _base_kwargs(payload: dict[str, Any]) -> dict[str, Any]:
    base: dict[str, Any] = {
        "task_id": str(payload.get("task_id") or uuid.uuid4()),
        "request_id": str(payload.get("request_id") or payload.get("requestId") or ""),
        "created_at": str(payload.get("created_at") or _utc_now_iso()),
        "origin": str(payload.get("origin") or "unknown"),
    }
    task_type = payload.get("type")
    if isinstance(task_type, str) and task_type.strip():
        base["type"] = task_type.strip()
    return base


def _coerce_optional_positive_int(raw: Any) -> int | None:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _coerce_bounded_positive_int(
    raw: Any,
    *,
    default: int = 1,
    cap: int = 3,
) -> int:
    value = _coerce_optional_positive_int(raw)
    if value is None:
        return max(1, default)
    return max(1, min(value, cap))


class TaskLifecycleState(str, Enum):
    QUEUED = "QUEUED"
    DISPATCHING = "DISPATCHING"
    AWAITING_ACK = "AWAITING_ACK"
    AWAITING_MODEL = "AWAITING_MODEL"
    AWAITING_FIRST_TOKEN = "AWAITING_FIRST_TOKEN"
    STREAMING = "STREAMING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


TASK_LIFECYCLE_STATES = frozenset(state.value for state in TaskLifecycleState)


def _coerce_optional_text(raw: Any) -> str | None:
    value = str(raw or "").strip()
    return value or None


def _coerce_structured_messages(raw: Any) -> list[dict[str, Any]] | None:
    """Coerce a value to a list of structured message parts, or None."""
    if raw is None:
        return None
    if not isinstance(raw, list):
        return None
    if len(raw) == 0:
        return None
    # Validate that items look like structured content parts
    for item in raw:
        if isinstance(item, dict) and item.get("type") in ("text", "image_url"):
            return raw
    return None


def _coerce_list_of_mappings(raw: Any) -> list[dict[str, Any]] | None:
    if not isinstance(raw, list):
        return None
    values = [dict(item) for item in raw if isinstance(item, dict)]
    return values or None


def _coerce_optional_raw_text(raw: Any) -> str | None:
    if raw is None:
        return None
    return str(raw)


def _coerce_optional_identifier(raw: Any) -> int | str | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        return int(raw)
    if isinstance(raw, int):
        return raw
    value = str(raw).strip()
    if not value:
        return None
    if value.isdigit():
        return int(value)
    return value


def _coerce_text_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple, set)):
        result = []
        for item in raw:
            value = str(item).strip()
            if value:
                result.append(value)
        return result
    value = str(raw).strip()
    return [value] if value else []


def _coerce_deduped_text_list(raw: Any) -> list[str]:
    result: list[str] = []
    for item in _coerce_text_list(raw):
        if item not in result:
            result.append(item)
    return result


def _coerce_mapping(raw: Any) -> dict[str, Any]:
    return dict(raw) if isinstance(raw, dict) else {}


def _status_text(raw: Any, default: str) -> str:
    value = str(raw or "").strip().lower()
    return value or default


def _normalize_executor_id(raw: Any) -> str:
    value = _coerce_optional_text(raw)
    return (
        value.lower().replace("-", "_").replace(" ", "_") if value is not None else ""
    )


def _default_coding_permission_policy() -> CodingAgentPermissionPolicy:
    return CodingAgentPermissionPolicy(
        allow_shell=False,
        allow_network=False,
        allow_write=False,
        allowed_paths=(),
        max_runtime_seconds=60,
    )


_HOSTED_ROOM_INVOCATION_FIELDS = frozenset(
    {
        "room_id",
        "source_message_id",
        "actor_participant_id",
        "actor_source",
        "actor_ref",
        "requester_authority",
        "requester_participant_id",
    }
)


def _require_hosted_room_identifier(raw: Any, field_name: str) -> str:
    if not isinstance(raw, str):
        raise ValueError(f"{field_name} must be a bounded string identifier")
    value = raw.strip()
    if not is_safe_identifier(value):
        raise ValueError(f"{field_name} must be a bounded string identifier")
    return value


@dataclass(frozen=True)
class HostedRoomInvocationMetadata:
    """Bounded, inert identity context for a future Hosted Room invocation."""

    room_id: str
    source_message_id: int
    actor_participant_id: str
    actor_source: str
    actor_ref: str
    requester_authority: str
    requester_participant_id: str | None

    def __post_init__(self) -> None:
        room_id = _require_hosted_room_identifier(self.room_id, "room_id")
        actor_participant_id = _require_hosted_room_identifier(
            self.actor_participant_id, "actor_participant_id"
        )
        if isinstance(self.source_message_id, bool) or not isinstance(
            self.source_message_id, int
        ):
            raise ValueError("source_message_id must be a positive integer")
        if self.source_message_id <= 0:
            raise ValueError("source_message_id must be a positive integer")

        actor_source = str(self.actor_source or "").strip()
        actor_ref = str(self.actor_ref or "").strip()
        if actor_source != RESIDENT_SOURCE:
            raise ValueError("actor_source must be resident")
        if actor_ref != GUARDIAN_REF:
            raise ValueError("actor_ref must be guardian")

        requester_authority = str(self.requester_authority or "").strip()
        if requester_authority not in {"owner", "guest"}:
            raise ValueError("requester_authority must be owner or guest")

        requester_participant_id = self.requester_participant_id
        if requester_authority == "owner":
            if requester_participant_id is not None:
                raise ValueError(
                    "owner metadata must not include requester_participant_id"
                )
        else:
            requester_participant_id = _require_hosted_room_identifier(
                requester_participant_id, "requester_participant_id"
            )

        object.__setattr__(self, "room_id", room_id)
        object.__setattr__(self, "actor_participant_id", actor_participant_id)
        object.__setattr__(self, "actor_source", actor_source)
        object.__setattr__(self, "actor_ref", actor_ref)
        object.__setattr__(self, "requester_authority", requester_authority)
        object.__setattr__(self, "requester_participant_id", requester_participant_id)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> HostedRoomInvocationMetadata:
        if not isinstance(payload, dict):
            raise ValueError("hosted_room_invocation must be an object")
        unknown = set(payload) - _HOSTED_ROOM_INVOCATION_FIELDS
        if unknown:
            raise ValueError("hosted_room_invocation contains unknown fields")
        missing = _HOSTED_ROOM_INVOCATION_FIELDS - set(payload)
        if missing:
            raise ValueError("hosted_room_invocation is incomplete")
        return cls(
            room_id=payload["room_id"],
            source_message_id=payload["source_message_id"],
            actor_participant_id=payload["actor_participant_id"],
            actor_source=payload["actor_source"],
            actor_ref=payload["actor_ref"],
            requester_authority=payload["requester_authority"],
            requester_participant_id=payload["requester_participant_id"],
        )


def _coerce_hosted_room_invocation_metadata(
    raw: Any,
) -> HostedRoomInvocationMetadata | None:
    if raw is None:
        return None
    try:
        return HostedRoomInvocationMetadata.from_dict(raw)
    except (TypeError, ValueError):
        return None


def _coerce_coding_permission_policy(
    raw: Any,
) -> CodingAgentPermissionPolicy:
    if isinstance(raw, CodingAgentPermissionPolicy):
        return raw
    data = dict(raw) if isinstance(raw, dict) else {}
    max_runtime = _coerce_optional_positive_int(data.get("max_runtime_seconds"))
    allowed_paths = tuple(_coerce_text_list(data.get("allowed_paths")))
    return CodingAgentPermissionPolicy(
        allow_shell=bool(data.get("allow_shell", False)),
        allow_network=bool(data.get("allow_network", False)),
        allow_write=bool(data.get("allow_write", False)),
        allowed_paths=allowed_paths,
        max_runtime_seconds=max_runtime or 60,
    )


class CandidateTraceIngestTask(TypedDict):
    request_id: str
    thread_id: int
    candidate_trace_id: str
    created_at: str
    payload: dict[str, Any]


class GraphWriteTask(TypedDict):
    request_id: str
    thread_id: str | int
    candidate_trace_id: str
    created_at: str
    graph_write_id: str
    idempotency_key: str
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    warnings: list[str]


@dataclass
class DelegationDraftRequest:
    thread_id: int | None = None
    conversation_id: str | None = None
    project_id: int | None = None
    repo_path: str = ""
    executor: str = ""
    user_intent: str = ""
    tags: list[str] = field(default_factory=list)
    context: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now_iso)
    origin: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> DelegationDraftRequest:
        payload = payload or {}
        return cls(
            thread_id=_coerce_optional_positive_int(payload.get("thread_id")),
            conversation_id=_coerce_optional_text(payload.get("conversation_id")),
            project_id=_coerce_optional_positive_int(payload.get("project_id")),
            repo_path=str(payload.get("repo_path") or "").strip(),
            executor=str(payload.get("executor") or "").strip(),
            user_intent=str(
                payload.get("user_intent") or payload.get("task_prompt") or ""
            ).strip(),
            tags=_coerce_deduped_text_list(payload.get("tags")),
            context=_coerce_mapping(
                payload.get("context")
                or payload.get("thread_context")
                or payload.get("conversation_context")
            ),
            created_at=str(payload.get("created_at") or _utc_now_iso()),
            origin=str(payload.get("origin") or "unknown"),
        )


@dataclass
class DelegationPacket:
    packet_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    thread_id: int | None = None
    conversation_id: str | None = None
    project_id: int | None = None
    repo_path: str = ""
    executor: str = ""
    status: str = DelegationJobStatus.DRAFT.value
    task_prompt: str = ""
    tags: list[str] = field(default_factory=list)
    context: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now_iso)
    approved_at: str | None = None
    completed_at: str | None = None
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> DelegationPacket:
        payload = payload or {}
        return cls(
            packet_id=str(payload.get("packet_id") or uuid.uuid4()),
            thread_id=_coerce_optional_positive_int(payload.get("thread_id")),
            conversation_id=_coerce_optional_text(payload.get("conversation_id")),
            project_id=_coerce_optional_positive_int(payload.get("project_id")),
            repo_path=str(payload.get("repo_path") or "").strip(),
            executor=str(payload.get("executor") or "").strip(),
            status=_status_text(payload.get("status"), DelegationJobStatus.DRAFT.value),
            task_prompt=str(
                payload.get("task_prompt") or payload.get("user_intent") or ""
            ).strip(),
            tags=_coerce_deduped_text_list(payload.get("tags")),
            context=_coerce_mapping(
                payload.get("context")
                or payload.get("thread_context")
                or payload.get("conversation_context")
            ),
            created_at=str(payload.get("created_at") or _utc_now_iso()),
            approved_at=_coerce_optional_text(payload.get("approved_at")),
            completed_at=_coerce_optional_text(payload.get("completed_at")),
            error_message=_coerce_optional_text(payload.get("error_message")),
        )


@dataclass
class DelegationSummary:
    request_id: str = ""
    delegation_id: str = ""
    task_id: str = ""
    thread_id: int | str | None = None
    source_message_id: int | str | None = None
    project_id: int | str | None = None
    executor_id: str = ""
    title: str = ""
    status: str = DelegationJobStatus.COMPLETED.value
    outcome_type: str = DELEGATION_SUMMARY_OUTCOME_TYPE
    summary: str | None = None
    files_changed: list[str] = field(default_factory=list)
    commands_run: list[str] = field(default_factory=list)
    key_changes: list[str] = field(default_factory=list)
    unresolved_questions: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    result: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    raw_transcript: str | None = None
    transcript: str | None = None
    failure: dict[str, Any] | None = None
    error_message: str | None = None
    lineage: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now_iso)
    completed_at: str = field(default_factory=_utc_now_iso)

    def __post_init__(self) -> None:
        self.request_id = _coerce_optional_text(self.request_id) or ""
        self.delegation_id = (
            _coerce_optional_text(self.delegation_id) or self.request_id
        )
        self.task_id = _coerce_optional_text(self.task_id)
        self.thread_id = _coerce_optional_identifier(self.thread_id)
        self.source_message_id = _coerce_optional_identifier(self.source_message_id)
        self.project_id = _coerce_optional_identifier(self.project_id)
        self.executor_id = _normalize_executor_id(self.executor_id)
        self.title = _coerce_optional_text(self.title) or ""
        self.status = _status_text(self.status, DelegationJobStatus.COMPLETED.value)
        self.outcome_type = _status_text(
            self.outcome_type,
            DELEGATION_SUMMARY_OUTCOME_TYPE,
        )
        self.summary = _coerce_optional_text(self.summary)
        self.files_changed = _coerce_deduped_text_list(self.files_changed)
        self.commands_run = _coerce_deduped_text_list(self.commands_run)
        self.key_changes = _coerce_deduped_text_list(self.key_changes)
        self.unresolved_questions = _coerce_deduped_text_list(self.unresolved_questions)
        self.tags = _coerce_deduped_text_list(self.tags)
        self.result = _coerce_mapping(self.result)
        self.metadata = _coerce_mapping(self.metadata)
        self.raw_transcript = _coerce_optional_raw_text(self.raw_transcript)
        self.transcript = _coerce_optional_text(self.transcript)
        self.failure = _coerce_mapping(self.failure) if self.failure else None
        self.error_message = _coerce_optional_text(self.error_message)
        self.lineage = _coerce_mapping(self.lineage)
        self.created_at = str(self.created_at or _utc_now_iso())
        self.completed_at = str(self.completed_at or _utc_now_iso())
        if self.summary is None:
            self.summary = (
                _coerce_optional_text(self.result.get("summary"))
                or _coerce_optional_text(self.result.get("final_text"))
                or self.transcript
                or self.raw_transcript
                or self.error_message
            )
        self.lineage.setdefault("request_id", self.request_id)
        self.lineage.setdefault("delegation_id", self.delegation_id)
        self.lineage.setdefault("task_id", self.task_id)
        self.lineage.setdefault("thread_id", self.thread_id)
        self.lineage.setdefault("source_message_id", self.source_message_id)
        self.lineage.setdefault("project_id", self.project_id)
        self.lineage.setdefault("executor_id", self.executor_id)
        self.lineage.setdefault("title", self.title)
        self.lineage.setdefault("status", self.status)
        self.lineage.setdefault("outcome_type", self.outcome_type)
        self.lineage.setdefault("tags", list(self.tags))

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["request_id"] = self.request_id
        payload["files_changed"] = _coerce_deduped_text_list(
            payload.get("files_changed")
        )
        payload["commands_run"] = _coerce_deduped_text_list(payload.get("commands_run"))
        payload["key_changes"] = _coerce_deduped_text_list(payload.get("key_changes"))
        payload["unresolved_questions"] = _coerce_deduped_text_list(
            payload.get("unresolved_questions")
        )
        payload["tags"] = _coerce_deduped_text_list(payload.get("tags"))
        payload["requestId"] = self.request_id
        payload["delegationId"] = self.delegation_id
        payload["taskId"] = self.task_id
        payload["threadId"] = self.thread_id
        payload["sourceMessageId"] = self.source_message_id
        payload["projectId"] = self.project_id
        payload["executorId"] = self.executor_id
        payload["title"] = self.title
        payload["outcomeType"] = self.outcome_type
        payload["filesChanged"] = list(self.files_changed)
        payload["commandsRun"] = list(self.commands_run)
        payload["keyChanges"] = list(self.key_changes)
        payload["unresolvedQuestions"] = list(self.unresolved_questions)
        payload["rawTranscript"] = self.raw_transcript
        payload["errorMessage"] = self.error_message
        payload["lineage"] = dict(self.lineage)
        payload["createdAt"] = self.created_at
        payload["completedAt"] = self.completed_at
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> DelegationSummary:
        payload = payload or {}
        files_changed = _coerce_deduped_text_list(
            payload.get("files_changed") or payload.get("filesChanged")
        )
        commands_run = _coerce_deduped_text_list(
            payload.get("commands_run") or payload.get("commandsRun")
        )
        key_changes = _coerce_deduped_text_list(
            payload.get("key_changes") or payload.get("keyChanges")
        )
        unresolved_questions = _coerce_deduped_text_list(
            payload.get("unresolved_questions") or payload.get("unresolvedQuestions")
        )
        tags = _coerce_deduped_text_list(payload.get("tags"))
        return cls(
            request_id=str(
                payload.get("request_id") or payload.get("requestId") or ""
            ).strip(),
            delegation_id=str(
                payload.get("delegation_id") or payload.get("delegationId") or ""
            ).strip(),
            task_id=str(payload.get("task_id") or payload.get("taskId") or "").strip(),
            thread_id=_coerce_optional_identifier(
                payload.get("thread_id") or payload.get("threadId")
            ),
            source_message_id=_coerce_optional_identifier(
                payload.get("source_message_id") or payload.get("sourceMessageId")
            ),
            project_id=_coerce_optional_identifier(
                payload.get("project_id") or payload.get("projectId")
            ),
            executor_id=str(
                payload.get("executor_id") or payload.get("executorId") or ""
            ).strip(),
            title=str(payload.get("title") or "").strip(),
            status=_status_text(
                payload.get("status"),
                DelegationJobStatus.COMPLETED.value,
            ),
            outcome_type=_status_text(
                payload.get("outcome_type") or payload.get("outcomeType"),
                DELEGATION_SUMMARY_OUTCOME_TYPE,
            ),
            summary=_coerce_optional_text(payload.get("summary")),
            files_changed=files_changed,
            commands_run=commands_run,
            key_changes=key_changes,
            unresolved_questions=unresolved_questions,
            tags=tags,
            result=_coerce_mapping(payload.get("result")),
            metadata=_coerce_mapping(payload.get("metadata")),
            raw_transcript=_coerce_optional_raw_text(
                payload.get("raw_transcript") or payload.get("rawTranscript")
            ),
            transcript=_coerce_optional_text(payload.get("transcript")),
            failure=(
                _coerce_mapping(payload.get("failure"))
                if payload.get("failure") is not None
                else None
            ),
            error_message=_coerce_optional_text(payload.get("error_message")),
            lineage=_coerce_mapping(payload.get("lineage")),
            created_at=str(
                payload.get("created_at") or payload.get("createdAt") or _utc_now_iso()
            ),
            completed_at=str(
                payload.get("completed_at")
                or payload.get("completedAt")
                or _utc_now_iso()
            ),
        )


@dataclass
class BaseTask:
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    request_id: str = ""
    type: str = "base"
    created_at: str = field(default_factory=_utc_now_iso)
    origin: str = "unknown"

    def __post_init__(self) -> None:
        self.request_id = _coerce_optional_text(self.request_id) or ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> BaseTask:
        base = _base_kwargs(payload or {})
        if "type" not in base:
            base["type"] = cls.type
        return cls(**base)


@dataclass(kw_only=True)
class CodingExecutionTask(BaseTask):
    type: str = "coding.execute"
    run_id: str = ""
    coding_task_id: str = ""
    thread_id: str = ""
    source_message_id: str = ""
    attempt_id: str = ""
    campaign_id: str | None = None
    work_order_id: str | None = None
    user_id: str = ""
    project_id: int | None = None
    adapter_kind: CodingAgentAdapterKind = "pi_codex_runner"
    instructions: str = ""
    repo_root: str | None = None
    context_summary: str | None = None
    permission_policy: CodingAgentPermissionPolicy = field(
        default_factory=_default_coding_permission_policy
    )
    validation_command: str | None = None
    max_validation_attempts: int = 1
    worktree_lease_id: str | None = None
    require_worktree_lease: bool = False
    commit_after_validation: bool = False
    commit_message: str | None = None
    require_human_review_before_merge: bool = True

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> CodingExecutionTask:
        base = _base_kwargs(payload or {})
        base.setdefault("type", cls.type)
        return cls(
            run_id=str(payload.get("run_id") or payload.get("runId") or "").strip(),
            coding_task_id=str(
                payload.get("coding_task_id")
                or payload.get("codingTaskId")
                or payload.get("task_id")
                or base["task_id"]
            ).strip(),
            thread_id=str(
                payload.get("thread_id") or payload.get("threadId") or ""
            ).strip(),
            source_message_id=str(
                payload.get("source_message_id") or payload.get("sourceMessageId") or ""
            ).strip(),
            attempt_id=str(
                payload.get("attempt_id") or payload.get("attemptId") or ""
            ).strip(),
            campaign_id=_coerce_optional_text(
                payload.get("campaign_id") or payload.get("campaignId")
            ),
            work_order_id=_coerce_optional_text(
                payload.get("work_order_id") or payload.get("workOrderId")
            ),
            user_id=str(payload.get("user_id") or payload.get("userId") or "").strip(),
            project_id=_coerce_optional_positive_int(
                payload.get("project_id") or payload.get("projectId")
            ),
            adapter_kind=(
                _normalize_executor_id(
                    payload.get("adapter_kind") or payload.get("adapterKind")
                )
                or "pi_codex_runner"
            ),
            instructions=str(payload.get("instructions") or "").strip(),
            repo_root=_coerce_optional_text(
                payload.get("repo_root") or payload.get("repoRoot")
            ),
            context_summary=_coerce_optional_text(
                payload.get("context_summary") or payload.get("contextSummary")
            ),
            permission_policy=_coerce_coding_permission_policy(
                payload.get("permission_policy") or payload.get("permissionPolicy")
            ),
            validation_command=_coerce_optional_text(
                payload.get("validation_command") or payload.get("validationCommand")
            ),
            max_validation_attempts=_coerce_bounded_positive_int(
                payload.get("max_validation_attempts")
                or payload.get("maxValidationAttempts"),
            ),
            worktree_lease_id=_coerce_optional_text(
                payload.get("worktree_lease_id") or payload.get("worktreeLeaseId")
            ),
            require_worktree_lease=bool(
                payload.get("require_worktree_lease")
                or payload.get("requireWorktreeLease")
                or False
            ),
            commit_after_validation=bool(
                payload.get("commit_after_validation")
                or payload.get("commitAfterValidation")
                or False
            ),
            commit_message=_coerce_optional_text(
                payload.get("commit_message") or payload.get("commitMessage")
            ),
            require_human_review_before_merge=bool(
                payload.get("require_human_review_before_merge", True)
                if payload.get("require_human_review_before_merge") is not None
                else payload.get("requireHumanReviewBeforeMerge", True)
            ),
            **base,
        )


@dataclass
class WarmupTask(BaseTask):
    type: str = "warmup"
    models: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> WarmupTask:
        base = _base_kwargs(payload or {})
        base.setdefault("type", cls.type)
        models = payload.get("models") or []
        return cls(models=list(models), **base)


@dataclass(frozen=True)
class PersonaSelectionSnapshot:
    """Server-captured selection; neither authored content nor an authority grant."""

    profile_id: str | None
    profile_revision: int | None

    def __post_init__(self) -> None:
        if self.profile_id is not None and (
            not isinstance(self.profile_id, str) or not self.profile_id.strip()
        ):
            raise ValueError("profile_id must be a non-blank string or null")
        if self.profile_revision is not None:
            if type(self.profile_revision) is not int or self.profile_revision <= 0:
                raise ValueError("profile_revision must be a positive integer or null")
            if self.profile_id is None:
                raise ValueError("profile_revision requires profile_id")

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> PersonaSelectionSnapshot:
        if not isinstance(payload, dict) or set(payload) != {
            "profile_id",
            "profile_revision",
        }:
            raise ValueError("persona_selection_snapshot requires exactly both fields")
        return cls(**payload)


@dataclass(frozen=True, kw_only=True)
class StructuredDocumentSelection:
    """Request-local locator and corroboration only. Never grants a read."""

    document_id: str
    snapshot_id: str
    project_id: int
    request_id: str
    message_id: int

    def __post_init__(self):
        for key in (self.document_id, self.snapshot_id):
            if not isinstance(key, str) or str(uuid.UUID(key)) != key:
                raise ValueError("Invalid structured document identity")
        for key in (self.project_id, self.message_id):
            if type(key) is not int or key <= 0:
                raise ValueError("Invalid structured document scope")
        if not is_safe_identifier(self.request_id):
            raise ValueError("Invalid structured document request")


@dataclass(kw_only=True)
class ChatCompletionTask(BaseTask):
    type: str = "chat_completion"
    user_id: str
    thread_id: int = 0
    # Guardian-assigned authored-turn identity. Accepted chat enqueue replaces
    # any preexisting value with the server-resolved turn before serialization.
    turn_id: str | None = None
    structured_document: StructuredDocumentSelection | None = None
    latest_turn_message_id: int | None = None
    latest_turn_messages: list[dict[str, Any]] | None = (
        None  # structured multimodal content for latest turn
    )
    model: str | None = None
    provider: str | None = None
    temperature: float | None = None
    requested_model: str | None = None
    requested_provider: str | None = None
    selection_source: str | None = None
    provider_pinned: bool = False
    reasoning_mode: str | None = None
    thinking_effort: str | None = None
    tools: list[dict[str, Any]] | None = None
    max_context: int | None = 50
    depth_mode: str | None = "normal"
    requested_source_mode: str | None = None
    system_override: str | None = None
    retrieval_override: dict[str, Any] | None = None
    # Turn-scoped, untrusted browser selection evidence submitted with this
    # completion attempt. Lives only in the queued task payload: it is never
    # persisted with messages/threads, embedded, or written to memory/identity
    # stores, so it cannot replay onto later completion attempts.
    browser_context: dict[str, Any] | None = None
    preferred_name: str | None = None
    profession: str | None = None
    guardian_name: str | None = None
    attempt_id: str = ""
    hosted_room_invocation: HostedRoomInvocationMetadata | None = None
    # None is reserved for historical tasks without an acceptance snapshot.
    persona_selection_snapshot: PersonaSelectionSnapshot | None = None
    accepted_at: str | None = None
    work_deadline_at: str | None = None
    terminal_deadline_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = super().to_dict()
        if self.structured_document is None:
            payload.pop("structured_document", None)
        if self.thinking_effort is None:
            payload.pop("thinking_effort", None)
        if all(payload[name] is None for name in DEADLINE_FIELDS):
            for name in DEADLINE_FIELDS:
                del payload[name]
        else:
            parse_accepted_chat_task_deadline(payload)
        return payload

    def __post_init__(self) -> None:
        super().__post_init__()
        selection = self.structured_document
        if selection is not None:
            if isinstance(selection, dict):
                try:
                    selection = StructuredDocumentSelection(**selection)
                except TypeError as exc:
                    raise ValueError("Invalid structured document selection") from exc
                self.structured_document = selection
            if (
                not isinstance(selection, StructuredDocumentSelection)
                or selection.message_id != self.latest_turn_message_id
                or selection.request_id != self.request_id
            ):
                raise ValueError("Structured document request mismatch")
        if self.persona_selection_snapshot is not None and not isinstance(
            self.persona_selection_snapshot, PersonaSelectionSnapshot
        ):
            self.persona_selection_snapshot = PersonaSelectionSnapshot.from_dict(
                self.persona_selection_snapshot
            )
        self.request_id, _ = normalize_request_id(self.request_id)
        self.task_id = normalize_optional_identifier(self.task_id) or str(uuid.uuid4())
        self.attempt_id = normalize_optional_identifier(self.attempt_id) or ""

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ChatCompletionTask:
        parse_accepted_chat_task_deadline(payload)
        base = _base_kwargs(payload or {})
        base.setdefault("type", cls.type)
        user_id = _coerce_optional_text(payload.get("user_id") or payload.get("userId"))
        if not user_id:
            raise ValueError("ChatCompletionTask missing user_id")
        raw_temperature = payload.get("temperature")
        temperature: float | None
        if raw_temperature is None:
            temperature = None
        else:
            try:
                temperature = float(raw_temperature)
            except (TypeError, ValueError):
                temperature = None
        return cls(
            user_id=user_id,
            thread_id=int(payload.get("thread_id") or 0),
            turn_id=_coerce_optional_text(
                payload.get("turn_id")
                if "turn_id" in payload
                else payload.get("turnId")
            ),
            structured_document=payload.get("structured_document"),
            latest_turn_message_id=_coerce_optional_positive_int(
                payload.get("latest_turn_message_id")
            ),
            latest_turn_messages=_coerce_structured_messages(
                payload.get("latest_turn_messages")
            ),
            model=payload.get("model"),
            provider=payload.get("provider"),
            temperature=temperature,
            requested_model=payload.get("requested_model"),
            requested_provider=payload.get("requested_provider"),
            selection_source=payload.get("selection_source"),
            provider_pinned=bool(payload.get("provider_pinned", False)),
            reasoning_mode=payload.get("reasoning_mode"),
            thinking_effort=payload.get("thinking_effort"),
            tools=_coerce_list_of_mappings(payload.get("tools")),
            max_context=payload.get("max_context"),
            depth_mode=payload.get("depth_mode"),
            requested_source_mode=(
                None
                if payload.get("requested_source_mode") is None
                else str(payload.get("requested_source_mode"))
            ),
            system_override=payload.get("system_override"),
            retrieval_override=_coerce_mapping(payload.get("retrieval_override"))
            or None,
            browser_context=_coerce_mapping(payload.get("browser_context")) or None,
            preferred_name=_coerce_optional_text(payload.get("preferred_name")),
            profession=_coerce_optional_text(payload.get("profession")),
            guardian_name=_coerce_optional_text(payload.get("guardian_name")),
            attempt_id=_coerce_optional_text(payload.get("attempt_id")) or "",
            hosted_room_invocation=_coerce_hosted_room_invocation_metadata(
                payload.get("hosted_room_invocation")
            ),
            persona_selection_snapshot=payload.get("persona_selection_snapshot"),
            **{name: payload.get(name) for name in DEADLINE_FIELDS},
            **base,
        )


@dataclass
class EvalTask(BaseTask):
    type: str = "eval.trace"
    thread_id: int = 0
    trace_snapshot_id: str = ""
    evaluator_kind: str = "code"
    evaluator_name: str = "groundedness_basic"

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> EvalTask:
        base = _base_kwargs(payload or {})
        base.setdefault("type", cls.type)
        return cls(
            thread_id=int(payload.get("thread_id") or 0),
            trace_snapshot_id=str(
                payload.get("trace_snapshot_id") or payload.get("traceSnapshotId") or ""
            ).strip(),
            evaluator_kind=_normalize_executor_id(
                payload.get("evaluator_kind") or payload.get("evaluatorKind")
            )
            or "code",
            evaluator_name=str(
                payload.get("evaluator_name")
                or payload.get("evaluatorName")
                or "groundedness_basic"
            ).strip(),
            **base,
        )


@dataclass
class VoiceTurnTask(BaseTask):
    type: str = "voice_turn"
    user_id: str = ""
    # None is the bounded local legacy lane, never a missing remote binding.
    account_id: str | None = None
    thread_id: int = 0
    audio_b64: str = ""
    audio_mime: str | None = None
    stt_provider: str | None = None
    tts_enabled: bool = True
    tts_provider: str | None = None
    voice: str | None = None
    output_format: str | None = None
    completion_provider: str | None = None
    completion_model: str | None = None
    max_context: int | None = 50
    depth_mode: str | None = "normal"
    system_override: str | None = None
    turn_id: str | None = None
    turn_lock_owner: str | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> VoiceTurnTask:
        base = _base_kwargs(payload or {})
        base.setdefault("type", cls.type)
        return cls(
            thread_id=int(payload.get("thread_id") or 0),
            audio_b64=str(payload.get("audio_b64") or ""),
            user_id=str(payload.get("user_id") or ""),
            account_id=payload.get("account_id"),
            audio_mime=payload.get("audio_mime"),
            stt_provider=payload.get("stt_provider"),
            tts_enabled=bool(payload.get("tts_enabled", True)),
            tts_provider=payload.get("tts_provider"),
            voice=payload.get("voice"),
            output_format=payload.get("output_format"),
            completion_provider=payload.get("completion_provider"),
            completion_model=payload.get("completion_model"),
            max_context=payload.get("max_context"),
            depth_mode=payload.get("depth_mode"),
            system_override=payload.get("system_override"),
            turn_id=payload.get("turn_id"),
            turn_lock_owner=payload.get("turn_lock_owner"),
            **base,
        )


@dataclass
class CronExecutionTask(BaseTask):
    """Queue payload for executing a cron run."""

    type: str = "cron.execute"
    cron_run_id: int = 0
    cron_job_id: int = 0
    job_type: str = "noop"
    payload: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> CronExecutionTask:
        base = _base_kwargs(payload or {})
        base.setdefault("type", cls.type)
        return cls(
            cron_run_id=int(payload.get("cron_run_id") or 0),
            cron_job_id=int(payload.get("cron_job_id") or 0),
            job_type=str(payload.get("job_type") or "noop").strip().lower(),
            payload=dict(payload.get("payload") or {}),
            **base,
        )


@dataclass
class DelegationTask(BaseTask):
    type: str = "delegation.task"
    packet_id: str = ""
    delegation_id: str = ""
    thread_id: int | None = None
    source_message_id: int | None = None
    conversation_id: str | None = None
    project_id: int | None = None
    repo_path: str = ""
    executor: str = ""
    task_prompt: str = ""
    tags: list[str] = field(default_factory=list)
    context: dict[str, Any] = field(default_factory=dict)
    status: str = DelegationJobStatus.QUEUED.value

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> DelegationTask:
        base = _base_kwargs(payload or {})
        base.setdefault("type", cls.type)
        return cls(
            packet_id=str(payload.get("packet_id") or "").strip(),
            delegation_id=str(payload.get("delegation_id") or "").strip(),
            thread_id=_coerce_optional_positive_int(payload.get("thread_id")),
            source_message_id=_coerce_optional_positive_int(
                payload.get("source_message_id") or payload.get("sourceMessageId")
            ),
            conversation_id=_coerce_optional_text(payload.get("conversation_id")),
            project_id=_coerce_optional_positive_int(payload.get("project_id")),
            repo_path=str(payload.get("repo_path") or "").strip(),
            executor=str(payload.get("executor") or "").strip(),
            task_prompt=str(
                payload.get("task_prompt") or payload.get("user_intent") or ""
            ).strip(),
            tags=_coerce_deduped_text_list(payload.get("tags")),
            context=_coerce_mapping(
                payload.get("context")
                or payload.get("thread_context")
                or payload.get("conversation_context")
            ),
            status=_status_text(
                payload.get("status"), DelegationJobStatus.QUEUED.value
            ),
            **base,
        )


@dataclass
class CodingExecutionTask(BaseTask):
    """Queue task for coding execution via PiCodexRunnerAdapter.

    Used for async delegation of coding tasks through the queue/worker
    system, enabling proper SSE event visibility and lifecycle tracking.
    """

    type: str = "coding_execution"
    run_id: str = ""
    deployment_id: str = ""
    instructions: str = ""
    cwd: str | None = None
    repo_root: str | None = None
    timeout_seconds: int = 300
    coding_task_id: str = ""
    attempt_id: str = ""
    execution_binding: dict[str, Any] | None = None
    campaign_id: str | None = None
    work_order_id: str | None = None
    thread_id: int | None = None
    source_message_id: int | str | None = None
    validation_command: str | None = None
    max_validation_attempts: int = 1
    permission_policy: dict[str, Any] | None = None
    worktree_lease_id: str | None = None
    require_worktree_lease: bool = False
    commit_after_validation: bool = False
    commit_message: str | None = None
    require_human_review_before_merge: bool = True

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> CodingExecutionTask:
        base = _base_kwargs(payload or {})
        base.setdefault("type", cls.type)
        return cls(
            run_id=str(payload.get("run_id") or "").strip(),
            deployment_id=str(payload.get("deployment_id") or "").strip(),
            instructions=str(
                payload.get("instructions") or payload.get("task_prompt") or ""
            ).strip(),
            cwd=_coerce_optional_text(payload.get("cwd")),
            repo_root=_coerce_optional_text(
                payload.get("repo_root") or payload.get("repoRoot")
            ),
            timeout_seconds=int(payload.get("timeout_seconds") or 300),
            coding_task_id=str(payload.get("coding_task_id") or "").strip(),
            attempt_id=str(payload.get("attempt_id") or "").strip(),
            execution_binding=(
                _coerce_mapping(
                    payload.get("execution_binding") or payload.get("executionBinding")
                )
                or None
            ),
            campaign_id=_coerce_optional_text(
                payload.get("campaign_id") or payload.get("campaignId")
            ),
            work_order_id=_coerce_optional_text(
                payload.get("work_order_id") or payload.get("workOrderId")
            ),
            thread_id=_coerce_optional_positive_int(payload.get("thread_id")),
            source_message_id=_coerce_optional_identifier(
                payload.get("source_message_id") or payload.get("sourceMessageId")
            ),
            validation_command=_coerce_optional_text(
                payload.get("validation_command") or payload.get("validationCommand")
            ),
            max_validation_attempts=_coerce_bounded_positive_int(
                payload.get("max_validation_attempts")
                or payload.get("maxValidationAttempts"),
            ),
            permission_policy=(
                _coerce_mapping(
                    payload.get("permission_policy") or payload.get("permissionPolicy")
                )
                or None
            ),
            worktree_lease_id=_coerce_optional_text(
                payload.get("worktree_lease_id") or payload.get("worktreeLeaseId")
            ),
            require_worktree_lease=bool(
                payload.get("require_worktree_lease")
                or payload.get("requireWorktreeLease")
                or False
            ),
            commit_after_validation=bool(
                payload.get("commit_after_validation")
                or payload.get("commitAfterValidation")
                or False
            ),
            commit_message=_coerce_optional_text(
                payload.get("commit_message") or payload.get("commitMessage")
            ),
            require_human_review_before_merge=bool(
                payload.get("require_human_review_before_merge", True)
                if payload.get("require_human_review_before_merge") is not None
                else payload.get("requireHumanReviewBeforeMerge", True)
            ),
            **base,
        )


TASK_TYPE_REGISTRY: dict[str, type[BaseTask]] = {
    "warmup": WarmupTask,
    "coding.execute": CodingExecutionTask,
    "chat_completion": ChatCompletionTask,
    "eval.trace": EvalTask,
    "voice_turn": VoiceTurnTask,
    "cron.execute": CronExecutionTask,
    "delegation.task": DelegationTask,
    "coding_execution": CodingExecutionTask,
}


def task_from_dict(payload: dict[str, Any]) -> BaseTask:
    task_type = str(payload.get("type") or "").strip()
    task_cls = TASK_TYPE_REGISTRY.get(task_type)
    if not task_cls:
        raise ValueError(f"Unknown task type: {task_type or '<missing>'}")
    return task_cls.from_dict(payload)
