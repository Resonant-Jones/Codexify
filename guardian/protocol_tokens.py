"""Runtime protocol tokens for core chat-loop contracts."""

from __future__ import annotations

from enum import Enum


class AttachmentCustodyState(str, Enum):
    OUTSTANDING = "outstanding"
    VERIFIED = "verified"
    UNAVAILABLE = "unavailable"
    POLICY_EXCLUDED = "policy_excluded"
    FAILED = "failed"


class AttachmentCustodyReason(str, Enum):
    EXTERNAL = "external_source"
    ORIGIN = "unqualified_origin"
    SOURCE = "source_unavailable"
    CONTINUITY = "source_continuity_unverified"
    DENIED = "provider_denied"
    THROTTLED = "provider_throttled"
    TRANSPORT = "transfer_failed"
    INTEGRITY = "integrity_failed"
    MEDIA = "unsupported_media"
    LIMIT = "budget_exhausted"
    STORAGE = "storage_failed"


class AcceptanceStatus(str, Enum):
    ACCEPTED = "accepted"
    ACCEPTED_DEGRADED = "accepted_degraded"


class GuardianDelegationInteractionMode(str, Enum):
    NON_BLOCKING = "non_blocking"


class GuardianDelegationApprovalMode(str, Enum):
    SCOPED_AUTO = "scoped_auto"
    HUMAN_REQUIRED = "human_required"


class GuardianDelegationApprovalState(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    BLOCKED = "blocked"


class GuardianDelegationApprovalSource(str, Enum):
    NONE = "none"
    AUTO = "auto"
    HUMAN = "human"


class GuardianDelegationIntentStatus(str, Enum):
    DRAFT = "draft"
    PLANNING = "planning"
    AWAITING_CLARIFICATION = "awaiting_clarification"
    AWAITING_APPROVAL = "awaiting_approval"
    ACCEPTED = "accepted"
    SUPERSEDED = "superseded"
    CANCELLED = "cancelled"
    FAILED = "failed"


class GuardianDelegationRunStatus(str, Enum):
    NOT_ENQUEUED = "not_enqueued"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class GuardianDelegationVisibilityStatus(str, Enum):
    NOT_POSTED = "not_posted"
    INTERRUPT_POSTED = "interrupt_posted"
    RESULT_POSTED = "result_posted"
    STALE_SUPPRESSED = "stale_suppressed"
    DELIVERY_DEGRADED = "delivery_degraded"


class GuardianDelegationContextSourceType(str, Enum):
    SELECTED_TURN = "selected_turn"
    PROJECT_KB = "project_kb"
    ARCHITECTURE_DOC = "architecture_doc"
    ADR = "adr"
    TASK_FILE = "task_file"
    PROTOCOL_DOC = "protocol_doc"
    LINKED_DOCUMENT = "linked_document"


class GuardianDelegationTranscriptItemKind(str, Enum):
    INTENT_CREATED = "intent_created"
    PLAN_PREPARED = "plan_prepared"
    APPROVAL_STATE = "approval_state"
    RUN_LINKED = "run_linked"
    RUN_STATUS = "run_status"
    AGENT_RUN_EVENT = "agent_run_event"
    INTENT_CANCELLED = "intent_cancelled"
    DELIVERY_RESULT = "delivery_result"
    VISIBILITY_STATE = "visibility_state"


class GuardianDelegationTranscriptItemSource(str, Enum):
    GUARDIAN_DELEGATION_INTENT = "guardian_delegation_intent"
    AGENT_RUN = "agent_run"
    AGENT_RUN_EVENT = "agent_run_event"
    AGENT_RUN_ARTIFACT = "agent_run_artifact"
    CHAT_MESSAGE = "chat_message"


class ContextRequestStatus(str, Enum):
    ACCEPTED_NOT_EXECUTED = "accepted_not_executed"
    EXECUTED = "executed"
    NO_RESULTS = "no_results"
    FAILED = "failed"


class GuardianProviderFailureKind(str, Enum):
    PROVIDER_TIMEOUT = "provider_timeout"
    TRANSPORT_ERROR = "transport_error"
    REQUEST_ERROR = "request_error"


class GuardianProviderTransportClassification(str, Enum):
    TIMEOUT = "timeout"
    CONNECTION_REFUSED = "connection_refused"
    DNS_ERROR = "dns_error"
    REQUEST_ERROR = "request_error"


class CompletionTerminalStatus(str, Enum):
    SUCCESS = "success"
    CANCELLED = "cancelled"
    STREAM_INCOMPLETE = "stream_incomplete"
    PROVIDER_ERROR = "provider_error"
    MALFORMED_TERMINAL = "malformed_terminal"
    EXECUTION_TIMEOUT = "execution_timeout"


class TaskEventType(str, Enum):
    TASK_CREATED = "task.created"
    TASK_COMPLETED = "task.completed"
    TASK_FAILED = "task.failed"
    TASK_CANCELLED = "task.cancelled"
    TASK_EVENT = "task.event"
    TASK_WORKTREE_CREATED = "task.worktree_created"
    TASK_ATTEMPT_STARTED = "task.attempt_started"
    TASK_VALIDATION_STARTED = "task.validation_started"
    TASK_VALIDATION_FAILED = "task.validation_failed"
    TASK_VALIDATION_PASSED = "task.validation_passed"
    TASK_VALIDATION_RETRYING = "task.validation_retrying"
    TASK_RETRYING = "task.retrying"
    TASK_PATCH_ARTIFACT_CREATED = "task.patch_artifact_created"


class ChatEventType(str, Enum):
    """Canonical chat lifecycle event names."""

    ORPHANED_TURN_RECOVERED = "chat.orphaned_turn_recovered"
    THREAD_CREATED = "thread.created"


class ToolTurnState(str, Enum):
    IDLE = "idle"
    DECISION_RECEIVED = "decision_received"
    COMMAND_DISPATCHED = "command_dispatched"
    RESULT_REINJECTED = "result_reinjected"
    COMPLETED = "completed"
    FAILED = "failed"
    LIMIT_REACHED = "limit_reached"


class LoopStopReason(str, Enum):
    MODEL_FINAL_ANSWER = "model_final_answer"
    TOOL_TURN_COMPLETED = "tool_turn_completed"
    TOOL_TURN_BLOCKED = "tool_turn_blocked"
    TOOL_TURN_FAILED = "tool_turn_failed"
    TOOL_TURN_MALFORMED = "tool_turn_malformed"
    TOOL_TURN_LIMIT_REACHED = "tool_turn_limit_reached"


class ToolLoopStopReason(str, Enum):
    PLAIN_ANSWER = "plain_answer"
    TOOL_TURN_COMPLETED = "tool_turn_completed"
    TOOL_DECISION_INVALID = "tool_decision_invalid"
    TOOL_COMMAND_FAILED = "tool_command_failed"
    TOOL_COMMAND_BLOCKED = "tool_command_blocked"
    TOOL_TURN_LIMIT_REACHED = "tool_turn_limit_reached"
    CANCELLED = "cancelled"


class TestResultStatus(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    NOT_RUN = "not_run"


class DelegationJobStatus(str, Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class PersonalFactStatus(str, Enum):
    CANDIDATE = "candidate"
    VERIFIED = "verified"
    DISPUTED = "disputed"
    ARCHIVED = "archived"


class AutomaticMemorySuggestionsConsent(str, Enum):
    """Canonical account consent states for automatic Personal Fact collection.

    This is the single state vocabulary for collection consent and mirrors the
    accepted UMS contract vocabulary
    (``automatic_memory_suggestions = unset | enabled | paused | declined``).
    No other module may define a parallel consent vocabulary.

    Only ``ENABLED`` permits automatic collection. ``UNSET`` is the default for
    every account that has not recorded a choice, so a missing preference
    denies collection.
    """

    UNSET = "unset"
    ENABLED = "enabled"
    PAUSED = "paused"
    DECLINED = "declined"


class TraceSuppressionReason(str, Enum):
    ASSISTANT_VISION_REFUSAL_ON_IMAGE_TURN = "assistant_vision_refusal_on_image_turn"


DELEGATION_SUMMARY_OUTCOME_TYPE = "task_summary"


class DelegationExecutorName(str, Enum):
    CODEX = "codex"


class ExecutorId(str, Enum):
    CODEX = "codex"
    CLAUDE_CODE = "claude_code"
    OPENCODE = "opencode"


class CodexExecutionInterface(str, Enum):
    """Explicit Codex-native interfaces within the existing Codex channel."""

    APP_SERVER = "app_server"


class CodexAppServerProtocolVersion(str, Enum):
    V2 = "v2"


class CodexAppServerShutdownStatus(str, Enum):
    NOT_STARTED = "not_started"
    CLEAN_EXIT = "clean_exit"
    EXITED_BEFORE_CLOSE = "exited_before_close"
    TERMINATED = "terminated"
    KILLED = "killed"


class CodexAppServerFailureKind(str, Enum):
    EXECUTION_INTERFACE_UNSUPPORTED = "execution_interface_unsupported"
    BINARY_NOT_FOUND = "binary_not_found"
    SPAWN_FAILED = "spawn_failed"
    INITIALIZATION_FAILED = "initialization_failed"
    MALFORMED_PROTOCOL = "malformed_protocol"
    THREAD_START_FAILED = "thread_start_failed"
    TURN_START_FAILED = "turn_start_failed"
    TURN_FAILED = "turn_failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    PREMATURE_PROCESS_EXIT = "premature_process_exit"
    UNSUPPORTED_INTERACTION = "unsupported_interaction"
    SHUTDOWN_FAILED = "shutdown_failed"


class ExecutionEvidenceStatus(str, Enum):
    OBSERVED = "observed"
    CONFIGURED_ONLY = "configured_only"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


class ExecutorReleasePosture(str, Enum):
    OFFICIAL = "official"
    OPTIONAL = "optional"
    USER_CONFIGURED = "user_configured"


class ExecutorAuthMode(str, Enum):
    DIRECT_PROVIDER = "direct_provider"
    LOCAL_MODEL = "local_model"
    GATEWAY_BASE_URL = "gateway_base_url"


class ExecutorAvailabilityState(str, Enum):
    READY = "ready"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    NOT_INSTALLED = "not_installed"


class ExecutorAuthState(str, Enum):
    AUTHENTICATED = "authenticated"
    UNAUTHENTICATED = "unauthenticated"
    UNKNOWN = "unknown"


class ExecutorEventType(str, Enum):
    PROGRESS = "executor.progress"
    ESCALATION = "executor.escalation"
    COMPLETED = "executor.completed"
    FAILED = "executor.failed"
    CANCELLED = "executor.cancelled"


class ExecutorEscalationKind(str, Enum):
    NEEDS_CLARIFICATION = "needs_clarification"
    NEEDS_PERMISSION = "needs_permission"
    BLOCKED = "blocked"
    NEEDS_REVIEW = "needs_review"
    TOOLING_LIMIT = "tooling_limit"


class DelegationEventType(str, Enum):
    CREATED = "delegation.created"
    RUNNING = "delegation.running"
    PROGRESS = "delegation.progress"
    COMPLETED = "delegation.completed"
    FAILED = "delegation.failed"
    CANCELLED = "delegation.cancelled"


class ErrorCode(str, Enum):
    COMMAND_BUS_IDEMPOTENCY_CONFLICT = "command_bus_idempotency_conflict"
    MIXED_PRINCIPAL_CREDENTIALS = "mixed_principal_credentials"
    ACCOUNT_SESSION_INVALID = "ACCOUNT_SESSION_INVALID"
    CHAT_ACCEPTED_TASK_DEADLINE_EXCEEDED = "CHAT_ACCEPTED_TASK_DEADLINE_EXCEEDED"
    CHAT_ACCEPTED_TASK_ORPHANED = "CHAT_ACCEPTED_TASK_ORPHANED"
    QUEUE_ENQUEUE_FAILED = "QUEUE_ENQUEUE_FAILED"
    CHAT_COMPLETE_ENQUEUE_FAILED = "CHAT_COMPLETE_ENQUEUE_FAILED"
    TASK_EVENT_PUBLISH_FAILED = "TASK_EVENT_PUBLISH_FAILED"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    DIRTY_WORKTREE_PRECHECK_FAILED = "DIRTY_WORKTREE_PRECHECK_FAILED"
    MUTATION_SCOPE_VIOLATION = "MUTATION_SCOPE_VIOLATION"
    MUTATION_SCOPE_UNVERIFIED = "MUTATION_SCOPE_UNVERIFIED"
    CHAT_COMPLETE_TASK_CREATED_EVENT_FAILED = "CHAT_COMPLETE_TASK_CREATED_EVENT_FAILED"
    CODING_ADAPTER_NOT_FOUND = "CODING_ADAPTER_NOT_FOUND"
    CHAT_COMPLETE_IMAGE_VISION_UNSUPPORTED = "CHAT_COMPLETE_IMAGE_VISION_UNSUPPORTED"
    CHAT_COMPLETE_IMAGE_PAYLOAD_MISSING = "CHAT_COMPLETE_IMAGE_PAYLOAD_MISSING"
    DELEGATION_EXECUTOR_UNSUPPORTED = "DELEGATION_EXECUTOR_UNSUPPORTED"
    DELEGATION_EXECUTOR_NOT_FOUND = "DELEGATION_EXECUTOR_NOT_FOUND"
    DELEGATION_EXECUTOR_TIMEOUT = "DELEGATION_EXECUTOR_TIMEOUT"
    DELEGATION_EXECUTOR_NONZERO_EXIT = "DELEGATION_EXECUTOR_NONZERO_EXIT"
    DELEGATION_EXECUTOR_SPAWN_FAILED = "DELEGATION_EXECUTOR_SPAWN_FAILED"
    DELEGATION_EXECUTION_INTERFACE_UNSUPPORTED = (
        "DELEGATION_EXECUTION_INTERFACE_UNSUPPORTED"
    )
    DELEGATION_EXECUTOR_CANCELLED = "DELEGATION_EXECUTOR_CANCELLED"
    CODEX_APP_SERVER_PROTOCOL_ERROR = "CODEX_APP_SERVER_PROTOCOL_ERROR"
    CODEX_APP_SERVER_REQUEST_FAILED = "CODEX_APP_SERVER_REQUEST_FAILED"
    CODEX_APP_SERVER_TURN_FAILED = "CODEX_APP_SERVER_TURN_FAILED"
    CODEX_APP_SERVER_UNSUPPORTED_INTERACTION = (
        "CODEX_APP_SERVER_UNSUPPORTED_INTERACTION"
    )
    CODEX_APP_SERVER_SHUTDOWN_FAILED = "CODEX_APP_SERVER_SHUTDOWN_FAILED"
    WORKTREE_LEASE_REQUIRED = "WORKTREE_LEASE_REQUIRED"
    WORKTREE_LEASE_NOT_FOUND = "WORKTREE_LEASE_NOT_FOUND"
    WORKTREE_LEASE_NOT_ACTIVE = "WORKTREE_LEASE_NOT_ACTIVE"
    WORKTREE_LEASE_INVALID = "WORKTREE_LEASE_INVALID"
    WORKTREE_LEASE_PATH_UNAVAILABLE = "WORKTREE_LEASE_PATH_UNAVAILABLE"
    WORKTREE_LEASE_HEARTBEAT_FAILED = "WORKTREE_LEASE_HEARTBEAT_FAILED"
    WORKTREE_ISOLATION_UNAVAILABLE = "WORKTREE_ISOLATION_UNAVAILABLE"
    WORKTREE_CREATE_FAILED = "WORKTREE_CREATE_FAILED"
    WORKTREE_CLEANUP_FAILED = "WORKTREE_CLEANUP_FAILED"
    PATCH_ARTIFACT_GENERATION_FAILED = "PATCH_ARTIFACT_GENERATION_FAILED"
    PATCH_ARTIFACT_WRITE_FAILED = "PATCH_ARTIFACT_WRITE_FAILED"
    GIT_WORKTREE_REQUIRED = "GIT_WORKTREE_REQUIRED"
    GIT_WORKTREE_INVALID = "GIT_WORKTREE_INVALID"
    GIT_NO_CHANGES_TO_COMMIT = "GIT_NO_CHANGES_TO_COMMIT"
    GIT_COMMIT_FAILED = "GIT_COMMIT_FAILED"
    GIT_COMMIT_CREATED = "GIT_COMMIT_CREATED"
    WORK_ORDER_NOT_FOUND = "WORK_ORDER_NOT_FOUND"
    WORK_ORDER_INVALID = "WORK_ORDER_INVALID"
    WORK_ORDER_INVALID_STATUS = "WORK_ORDER_INVALID_STATUS"
    WORK_ORDER_INVALID_TRANSITION = "WORK_ORDER_INVALID_TRANSITION"
    CAMPAIGN_GOAL_NOT_FOUND = "CAMPAIGN_GOAL_NOT_FOUND"
    CAMPAIGN_GOAL_INVALID = "CAMPAIGN_GOAL_INVALID"
    CAMPAIGN_NOT_FOUND = "CAMPAIGN_NOT_FOUND"
    CAMPAIGN_INVALID = "CAMPAIGN_INVALID"
    CAMPAIGN_EXECUTION_ATTEMPT_INVALID = "CAMPAIGN_EXECUTION_ATTEMPT_INVALID"


class OrchestratorDecisionToken(str, Enum):
    RECOMMEND = "recommend"
    SKIP = "skip"
    BLOCKED = "blocked"
    RECOMMENDATION_ONLY = "recommendation_only"


class OrchestratorReasonCode(str, Enum):
    DEPENDENCY_NOT_SATISFIED = "DEPENDENCY_NOT_SATISFIED"
    ACTIVE_LEASE_CONFLICT = "ACTIVE_LEASE_CONFLICT"
    FILE_SCOPE_CONFLICT = "FILE_SCOPE_CONFLICT"
    STATUS_NOT_READY = "STATUS_NOT_READY"
    HUMAN_REVIEW_REQUIRED = "HUMAN_REVIEW_REQUIRED"
    AMBIGUOUS_STATE = "AMBIGUOUS_STATE"
    READY_FOR_DISPATCH = "READY_FOR_DISPATCH"


class EmbeddingLifecycleStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class PersonaSubjectLifecycle(str, Enum):
    ACTIVE = "active"
    RETIRED = "retired"


class ProjectMemoryPolicyMode(str, Enum):
    GLOBAL = "global"
    PROJECT_ONLY = "project_only"


PROJECT_MEMORY_POLICY_VERSION = 1


class ProjectMemoryPolicyErrorCode(str, Enum):
    INVALID = "project_memory_policy_invalid"
    UNAVAILABLE = "project_memory_policy_unavailable"
    PROJECT_NOT_FOUND = "project_memory_policy_project_not_found"
    PROJECT_ARCHIVED = "project_memory_policy_project_archived"
    REVISION_CONFLICT = "project_memory_policy_revision_conflict"


class MemorySemanticSpecies(str, Enum):
    """Canonical semantic species of a canonical memory envelope record.

    These values are the protocol authority for the three-species taxonomy
    frozen by UMS-03A and UMS-03A-A. The human-readable labels in
    §4.8 of the Unified Memory Store Contract are descriptive; the
    serialized values below are authoritative for any future persistence,
    retrieval, or migration surface. No aliases are accepted: neither
    ``episodic_memory`` nor ``semantic_memory`` alone is canonical for
    the combined species, and neither ``candidate_fact`` nor
    ``unreviewed_fact`` alone is canonical for the candidate species.
    """

    EPISODIC_SEMANTIC_MEMORY = "episodic_semantic_memory"
    VERIFIED_PERSONAL_FACT = "verified_personal_fact"
    CANDIDATE_UNREVIEWED_FACT = "candidate_unreviewed_fact"


class MemoryPersonaLinkKind(str, Enum):
    """Canonical typed stable-Persona attribution relationship kinds.

    These values are the protocol authority for Persona-attribution
    relationships on canonical memory envelope records. They express
    attribution only, never ownership. Persona links target stable
    Persona subjects (per UMS-02); mutable PersonaProfile identity
    is not a valid attribution target.
    """

    CAPTURED_UNDER = "captured_under"
    SUGGESTED_BY = "suggested_by"
    ASSOCIATED_WITH = "associated_with"


class MemoryReviewState(str, Enum):
    """Canonical review authority for ordinary canonical memory.

    Independent from ``PersonaSubjectLifecycle`` and
    ``PersonalFactStatus``. Per UMS-05C7 revalidation these four
    values are the sole canonical review vocabulary for ordinary
    ``memory_records``. No aliases (no ``archived``, ``inactive``,
    ``enabled``/``disabled``, ``deleted``).
    """

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    DISPUTED = "disputed"


class MemoryLifecycleState(str, Enum):
    """Canonical lifecycle authority for ordinary canonical memory.

    Independent from ``PersonaSubjectLifecycle`` and the
    ``is_active`` boolean on ``PersonalFact``. Per UMS-05C7
    revalidation these three values are the sole canonical lifecycle
    vocabulary for ordinary ``memory_records``. No aliases (no
    ``inactive``, ``archived``, ``deleted``, ``enabled``/``disabled``).
    """

    ACTIVE = "active"
    DORMANT = "dormant"
    RETIRED = "retired"


class AccountImportStatus(str, Enum):
    """Canonical lifecycle states for durable account-export imports."""

    RECEIVING = "receiving"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    COMPLETED_WITH_WARNINGS = "completed_with_warnings"
    FAILED = "failed"


class AccountImportEventType(str, Enum):
    """Canonical domain events emitted after durable import transitions."""

    ACCEPTED = "account_import.accepted"
    RUNNING = "account_import.running"
    BATCH_COMMITTED = "account_import.batch_committed"
    COMPLETED = "account_import.completed"
    FAILED = "account_import.failed"
    RETRY_ATTEMPT = "account_import.retry_attempt"


class AccountImportErrorCode(str, Enum):
    """Machine-readable failure reasons for durable account imports."""

    CHUNK_INVALID = "account_import_chunk_invalid"
    CHUNK_CONFLICT = "account_import_chunk_conflict"
    CHUNK_INTEGRITY = "account_import_chunk_integrity_failed"
    CHUNK_STORAGE_UNAVAILABLE = "account_import_chunk_storage_unavailable"
    NO_COMMITTED_ENTITIES = "account_import_no_committed_entities"
    RESTAGING_REQUIRED = "account_import_restaging_required"
    RETRY_NOT_ZERO_WRITE = "account_import_retry_not_zero_write"
    RETRY_ALREADY_QUEUED = "account_import_retry_already_queued"


class CampaignGoalStatus(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class CampaignStatus(str, Enum):
    DRAFT = "draft"
    PLANNED = "planned"
    ACTIVE = "active"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class CampaignExecutionAttemptStatus(str, Enum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ContinuationAuthorityProvenance(str, Enum):
    """Provenance class of one Campaign Continuation Authority action.

    ADR-105 requires actor identity and approval/revocation provenance to be
    distinct durable facts. The actor string alone cannot tell a canonical
    human administrator apart from a deployment principal that happens to
    share the same bytes, so the authority record carries this discriminator
    per action and consumers read it directly.

    ``LEGACY_UNVERIFIED`` marks an action recorded before the discriminator
    existed. Its human provenance is unverified, so it is never human
    approved. ``OPERATOR_DEPLOYMENT`` marks an action performed by the
    deployment operator lane, which is not a human approver.
    ``ACCOUNT_ADMIN`` is the only class that records a canonical
    account-admin human approval.
    """

    LEGACY_UNVERIFIED = "legacy_unverified"
    OPERATOR_DEPLOYMENT = "operator_deployment"
    ACCOUNT_ADMIN = "account_admin"


class TraceSnapshotAbsenceReason(str, Enum):
    TRACE_SOURCE_UNAVAILABLE = "trace_source_unavailable"
    TRACE_SNAPSHOT_MISSING = "trace_snapshot_missing"
    IMAGE_ROUTING_NOT_EVALUATED = "image_routing_not_evaluated"
    VISION_MODEL_SELECTED_BUT_IMAGE_PAYLOAD_NOT_ROUTED = (
        "vision_model_selected_but_image_payload_not_routed"
    )
    LOCAL_MODEL_SUBSTITUTION_SELECTED_NONVISION_MODEL = (
        "local_model_substitution_selected_nonvision_model"
    )
    RETRIEVAL_NOT_EXECUTED = "retrieval_not_executed"
    RETRIEVAL_NO_CANDIDATES = "retrieval_no_candidates"


class ImageRoutingPath(str, Enum):
    NATIVE_MULTIMODAL_VISION = "native_multimodal_vision"
    INTERPRETER = "interpreter"


class RemoteRecallSourceKind(str, Enum):
    """Bounded source-kind vocabulary for Remote Recall Search-as-RAG adapters.

    Only ``groq_web_search`` is implemented in the first seam. The remaining
    values are typed future-compatible source kinds so later adapters can plug
    into the same provider-neutral boundary without renaming tokens.
    """

    GROQ_WEB_SEARCH = "groq_web_search"
    WIKIPEDIA = "wikipedia"
    ARXIV = "arxiv"
    SEMANTIC_SCHOLAR = "semantic_scholar"
    BRAVE_SEARCH = "brave_search"
    GOOGLE_CUSTOM_SEARCH = "google_custom_search"
    LOCAL_PRIVATE_INDEX = "local_private_index"


class WebEvidenceGateDecision(str, Enum):
    """Canonical Web Evidence Intake Gate decisions.

    Kept intentionally bounded to the contract-bearing values promoted into the
    runtime seam. Candidate evidence is either eligible for synthesis, blocked,
    or flagged for human review.
    """

    ELIGIBLE_FOR_SYNTHESIS = "eligible_for_synthesis"
    BLOCKED = "blocked"
    NEEDS_HUMAN_REVIEW = "needs_human_review"


class RemoteRecallFailureReason(str, Enum):
    """Canonical failure reasons for the Remote Recall orchestration seam."""

    DISABLED = "disabled"
    LOCAL_ONLY_MODE = "local_only_mode"
    NOT_GLOBAL_SEARCH_POSTURE = "not_global_search_posture"
    PROVIDER_NOT_CONFIGURED = "provider_not_configured"
    PROVIDER_UNAUTHORIZED = "provider_unauthorized"
    EGRESS_BLOCKED = "egress_blocked"
    AUTH_REQUIRED = "auth_required"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    EMPTY_RESULT_SET = "empty_result_set"
    SAFETY_SCREEN_BLOCKED = "safety_screen_blocked"
    NORMALIZATION_FAILED = "normalization_failed"
    ADAPTER_ERROR = "adapter_error"


class RemoteRecallTraceEvent(str, Enum):
    """Canonical Remote Recall trace event labels."""

    INVOKED = "remote_recall.invoked"
    SKIPPED = "remote_recall.skipped"
    BLOCKED = "remote_recall.blocked"
    COMPLETED = "remote_recall.completed"


ACCEPTANCE_STATUSES: frozenset[str] = frozenset(
    {status.value for status in AcceptanceStatus}
)
GUARDIAN_DELEGATION_INTERACTION_MODES: frozenset[str] = frozenset(
    {mode.value for mode in GuardianDelegationInteractionMode}
)
GUARDIAN_DELEGATION_APPROVAL_MODES: frozenset[str] = frozenset(
    {mode.value for mode in GuardianDelegationApprovalMode}
)
GUARDIAN_DELEGATION_APPROVAL_STATES: frozenset[str] = frozenset(
    {state.value for state in GuardianDelegationApprovalState}
)
GUARDIAN_DELEGATION_APPROVAL_SOURCES: frozenset[str] = frozenset(
    {source.value for source in GuardianDelegationApprovalSource}
)
GUARDIAN_DELEGATION_INTENT_STATUSES: frozenset[str] = frozenset(
    {status.value for status in GuardianDelegationIntentStatus}
)
GUARDIAN_DELEGATION_RUN_STATUSES: frozenset[str] = frozenset(
    {status.value for status in GuardianDelegationRunStatus}
)
GUARDIAN_DELEGATION_VISIBILITY_STATUSES: frozenset[str] = frozenset(
    {status.value for status in GuardianDelegationVisibilityStatus}
)
GUARDIAN_DELEGATION_CONTEXT_SOURCE_TYPES: frozenset[str] = frozenset(
    {source_type.value for source_type in GuardianDelegationContextSourceType}
)
GUARDIAN_DELEGATION_TRANSCRIPT_ITEM_KINDS: frozenset[str] = frozenset(
    {kind.value for kind in GuardianDelegationTranscriptItemKind}
)
GUARDIAN_DELEGATION_TRANSCRIPT_ITEM_SOURCES: frozenset[str] = frozenset(
    {source.value for source in GuardianDelegationTranscriptItemSource}
)
CONTEXT_REQUEST_STATUSES: frozenset[str] = frozenset(
    {status.value for status in ContextRequestStatus}
)
GUARDIAN_PROVIDER_FAILURE_KINDS: frozenset[str] = frozenset(
    {kind.value for kind in GuardianProviderFailureKind}
)
GUARDIAN_PROVIDER_TRANSPORT_CLASSIFICATIONS: frozenset[str] = frozenset(
    {classification.value for classification in GuardianProviderTransportClassification}
)
COMPLETION_TERMINAL_STATUSES: frozenset[str] = frozenset(
    {status.value for status in CompletionTerminalStatus}
)
TASK_EVENT_TYPES: frozenset[str] = frozenset(
    {event_type.value for event_type in TaskEventType}
)
TOOL_TURN_STATES: frozenset[str] = frozenset({state.value for state in ToolTurnState})
LOOP_STOP_REASONS: frozenset[str] = frozenset(
    {reason.value for reason in LoopStopReason}
)
TOOL_LOOP_STOP_REASONS: frozenset[str] = frozenset(
    {reason.value for reason in ToolLoopStopReason}
)
TEST_RESULT_STATUSES: frozenset[str] = frozenset(
    {status.value for status in TestResultStatus}
)
DELEGATION_JOB_STATUSES: frozenset[str] = frozenset(
    {status.value for status in DelegationJobStatus}
)
PERSONAL_FACT_STATUSES: frozenset[str] = frozenset(
    {status.value for status in PersonalFactStatus}
)
AUTOMATIC_MEMORY_SUGGESTIONS_CONSENT_STATES: frozenset[str] = frozenset(
    {state.value for state in AutomaticMemorySuggestionsConsent}
)
MEMORY_SEMANTIC_SPECIES_VALUES: frozenset[str] = frozenset(
    {species.value for species in MemorySemanticSpecies}
)
MEMORY_PERSONA_LINK_KIND_VALUES: frozenset[str] = frozenset(
    {kind.value for kind in MemoryPersonaLinkKind}
)
TRACE_SUPPRESSION_REASONS: frozenset[str] = frozenset(
    {reason.value for reason in TraceSuppressionReason}
)
DELEGATION_EXECUTOR_NAMES: frozenset[str] = frozenset(
    {executor.value for executor in DelegationExecutorName}
)
EXECUTOR_IDS: frozenset[str] = frozenset({executor.value for executor in ExecutorId})
CODEX_EXECUTION_INTERFACES: frozenset[str] = frozenset(
    {interface.value for interface in CodexExecutionInterface}
)
CODEX_APP_SERVER_PROTOCOL_VERSIONS: frozenset[str] = frozenset(
    {version.value for version in CodexAppServerProtocolVersion}
)
CODEX_APP_SERVER_SHUTDOWN_STATUSES: frozenset[str] = frozenset(
    {status.value for status in CodexAppServerShutdownStatus}
)
CODEX_APP_SERVER_FAILURE_KINDS: frozenset[str] = frozenset(
    {kind.value for kind in CodexAppServerFailureKind}
)
EXECUTION_EVIDENCE_STATUSES: frozenset[str] = frozenset(
    {status.value for status in ExecutionEvidenceStatus}
)
EXECUTOR_RELEASE_POSTURES: frozenset[str] = frozenset(
    {posture.value for posture in ExecutorReleasePosture}
)
EXECUTOR_AUTH_MODES: frozenset[str] = frozenset(
    {auth_mode.value for auth_mode in ExecutorAuthMode}
)
EXECUTOR_AVAILABILITY_STATES: frozenset[str] = frozenset(
    {state.value for state in ExecutorAvailabilityState}
)
EXECUTOR_AUTH_STATES: frozenset[str] = frozenset(
    {state.value for state in ExecutorAuthState}
)
EXECUTOR_EVENT_TYPES: frozenset[str] = frozenset(
    {event_type.value for event_type in ExecutorEventType}
)
EXECUTOR_ESCALATION_KINDS: frozenset[str] = frozenset(
    {kind.value for kind in ExecutorEscalationKind}
)
DELEGATION_EVENT_TYPES: frozenset[str] = frozenset(
    {event_type.value for event_type in DelegationEventType}
)
CHAT_EVENT_TYPES: frozenset[str] = frozenset(
    {event_type.value for event_type in ChatEventType}
)
DELEGATION_TERMINAL_STATUSES: frozenset[str] = frozenset(
    {
        DelegationJobStatus.COMPLETED.value,
        DelegationJobStatus.FAILED.value,
        DelegationJobStatus.CANCELLED.value,
    }
)
DELEGATION_TERMINAL_EVENT_TYPES: frozenset[str] = frozenset(
    {
        DelegationEventType.COMPLETED.value,
        DelegationEventType.FAILED.value,
        DelegationEventType.CANCELLED.value,
    }
)
ERROR_CODES: frozenset[str] = frozenset({error_code.value for error_code in ErrorCode})
ACCOUNT_AUTH_FAILURE_HEADER = "X-Guardian-Auth-Failure"
ORCHESTRATOR_DECISION_TOKENS: frozenset[str] = frozenset(
    {token.value for token in OrchestratorDecisionToken}
)
ORCHESTRATOR_REASON_CODES: frozenset[str] = frozenset(
    {reason.value for reason in OrchestratorReasonCode}
)
EMBEDDING_LIFECYCLE_STATUSES: frozenset[str] = frozenset(
    {status.value for status in EmbeddingLifecycleStatus}
)
ACCOUNT_IMPORT_STATUSES: frozenset[str] = frozenset(
    {status.value for status in AccountImportStatus}
)
ACCOUNT_IMPORT_EVENT_TYPES: frozenset[str] = frozenset(
    {event_type.value for event_type in AccountImportEventType}
)
ACCOUNT_IMPORT_ERROR_CODES: frozenset[str] = frozenset(
    {error_code.value for error_code in AccountImportErrorCode}
)
CAMPAIGN_GOAL_STATUSES: frozenset[str] = frozenset(
    {status.value for status in CampaignGoalStatus}
)
CAMPAIGN_STATUSES: frozenset[str] = frozenset(
    {status.value for status in CampaignStatus}
)
CAMPAIGN_EXECUTION_ATTEMPT_STATUSES: frozenset[str] = frozenset(
    {status.value for status in CampaignExecutionAttemptStatus}
)
CONTINUATION_AUTHORITY_PROVENANCES: frozenset[str] = frozenset(
    {provenance.value for provenance in ContinuationAuthorityProvenance}
)
#: The only provenance classes that record a canonical human approval.
#: Legacy, operator-deployment, missing, and unclassified provenance all
#: fail closed and are therefore absent from this set (ADR-105).
HUMAN_APPROVED_CONTINUATION_AUTHORITY_PROVENANCES: frozenset[str] = frozenset(
    {ContinuationAuthorityProvenance.ACCOUNT_ADMIN.value}
)
TRACE_SNAPSHOT_ABSENCE_REASONS: frozenset[str] = frozenset(
    {reason.value for reason in TraceSnapshotAbsenceReason}
)
IMAGE_ROUTING_PATHS: frozenset[str] = frozenset(
    {path.value for path in ImageRoutingPath}
)
REMOTE_RECALL_SOURCE_KINDS: frozenset[str] = frozenset(
    {kind.value for kind in RemoteRecallSourceKind}
)
WEB_EVIDENCE_GATE_DECISIONS: frozenset[str] = frozenset(
    {decision.value for decision in WebEvidenceGateDecision}
)
REMOTE_RECALL_FAILURE_REASONS: frozenset[str] = frozenset(
    {reason.value for reason in RemoteRecallFailureReason}
)
REMOTE_RECALL_TRACE_EVENTS: frozenset[str] = frozenset(
    {event.value for event in RemoteRecallTraceEvent}
)


class ConnectionCategory(str, Enum):
    """Canonical Connections catalog categories.

    These are the only categories the Settings Connections bay presents.
    They are catalog-visibility buckets, never runtime ownership domains.
    """

    MESSAGING = "messaging"
    WEB = "web"
    INFERENCE = "inference"
    KNOWLEDGE = "knowledge"


class ConnectionImplementationState(str, Enum):
    """Whether a real Codexify runtime adapter currently exists for an entry.

    Catalog visibility never implies implementation. An entry listed in the
    catalog with ``unimplemented`` has no executable runtime behind it.
    """

    IMPLEMENTED = "implemented"
    PARTIAL = "partial"
    UNIMPLEMENTED = "unimplemented"
    EXPERIMENTAL = "experimental"


class ConnectionSetupState(str, Enum):
    """Per-user setup/configuration state projected into the Connections bay.

    Setup state is distinct from implementation state, runtime
    authorization, and live connection health. ``configured`` means
    credential/configuration presence is derivable for the current user;
    it does not prove authorization, and neither proves live health.
    ``connected`` is only ever derived from an explicit persisted
    connection or validation status (for example an ``oauth_connections``
    row), never from credential presence alone.
    """

    AVAILABLE = "available"
    NEEDS_SETUP = "needs_setup"
    AUTHENTICATING = "authenticating"
    CONFIGURED = "configured"
    CONNECTED = "connected"
    DEGRADED = "degraded"
    ERROR = "error"
    UNAVAILABLE = "unavailable"


class ConnectionAuthMethod(str, Enum):
    """Supported setup/authentication method vocabulary.

    Listing a method in an entry's ``auth_methods`` describes how a future
    setup could authenticate. It is not a claim that a backend handler for
    that method exists: OAuth actions stay disabled until
    ``oauth_backend_handler_exists`` is true for that entry.
    """

    OAUTH_BROWSER = "oauth_browser"
    OAUTH_DEVICE = "oauth_device"
    API_KEY = "api_key"
    TOKEN = "token"
    SERVICE_CREDENTIALS = "service_credentials"
    LOCAL_ENDPOINT = "local_endpoint"
    NONE = "none"


class ConnectionCapability(str, Enum):
    """Capabilities a Connections entry describes.

    Search and extract are distinct web capabilities. A messaging entry
    advertises messaging direction; an inference entry advertises chat
    completion; the legacy sync connector advertises sync ingestion.
    """

    SEARCH = "search"
    EXTRACT = "extract"
    CHAT_COMPLETION = "chat_completion"
    OUTBOUND_MESSAGING = "outbound_messaging"
    INBOUND_MESSAGING = "inbound_messaging"
    SYNC_INGEST = "sync_ingest"
    CONTENT_SEARCH = "content_search"
    CONTENT_READ = "content_read"


CONNECTION_CATEGORIES: frozenset[str] = frozenset(
    {category.value for category in ConnectionCategory}
)
CONNECTION_IMPLEMENTATION_STATES: frozenset[str] = frozenset(
    {state.value for state in ConnectionImplementationState}
)
CONNECTION_SETUP_STATES: frozenset[str] = frozenset(
    {state.value for state in ConnectionSetupState}
)
CONNECTION_AUTH_METHODS: frozenset[str] = frozenset(
    {method.value for method in ConnectionAuthMethod}
)
CONNECTION_CAPABILITIES: frozenset[str] = frozenset(
    {capability.value for capability in ConnectionCapability}
)

__all__ = [
    "AttachmentCustodyState",
    "AttachmentCustodyReason",
    "AcceptanceStatus",
    "GuardianDelegationInteractionMode",
    "GuardianDelegationApprovalMode",
    "GuardianDelegationApprovalState",
    "GuardianDelegationApprovalSource",
    "GuardianDelegationIntentStatus",
    "GuardianDelegationRunStatus",
    "GuardianDelegationVisibilityStatus",
    "GuardianDelegationContextSourceType",
    "GuardianDelegationTranscriptItemKind",
    "GuardianDelegationTranscriptItemSource",
    "ContextRequestStatus",
    "GuardianProviderFailureKind",
    "GuardianProviderTransportClassification",
    "CompletionTerminalStatus",
    "TaskEventType",
    "ChatEventType",
    "ToolTurnState",
    "LoopStopReason",
    "ToolLoopStopReason",
    "TestResultStatus",
    "DelegationJobStatus",
    "MemoryLifecycleState",
    "MemoryReviewState",
    "PersonalFactStatus",
    "AutomaticMemorySuggestionsConsent",
    "TraceSuppressionReason",
    "DELEGATION_SUMMARY_OUTCOME_TYPE",
    "DelegationExecutorName",
    "ExecutorId",
    "CodexExecutionInterface",
    "CodexAppServerProtocolVersion",
    "CodexAppServerShutdownStatus",
    "CodexAppServerFailureKind",
    "ExecutionEvidenceStatus",
    "ExecutorReleasePosture",
    "ExecutorAuthMode",
    "ExecutorAvailabilityState",
    "ExecutorAuthState",
    "ExecutorEventType",
    "ExecutorEscalationKind",
    "DelegationEventType",
    "ErrorCode",
    "OrchestratorDecisionToken",
    "OrchestratorReasonCode",
    "EmbeddingLifecycleStatus",
    "PersonaSubjectLifecycle",
    "MemorySemanticSpecies",
    "MemoryPersonaLinkKind",
    "AccountImportStatus",
    "AccountImportEventType",
    "AccountImportErrorCode",
    "CampaignGoalStatus",
    "CampaignStatus",
    "CampaignExecutionAttemptStatus",
    "ContinuationAuthorityProvenance",
    "ImageRoutingPath",
    "TraceSnapshotAbsenceReason",
    "RemoteRecallSourceKind",
    "WebEvidenceGateDecision",
    "RemoteRecallFailureReason",
    "RemoteRecallTraceEvent",
    "ACCEPTANCE_STATUSES",
    "GUARDIAN_DELEGATION_INTERACTION_MODES",
    "GUARDIAN_DELEGATION_APPROVAL_MODES",
    "GUARDIAN_DELEGATION_APPROVAL_STATES",
    "GUARDIAN_DELEGATION_APPROVAL_SOURCES",
    "GUARDIAN_DELEGATION_INTENT_STATUSES",
    "GUARDIAN_DELEGATION_RUN_STATUSES",
    "GUARDIAN_DELEGATION_VISIBILITY_STATUSES",
    "GUARDIAN_DELEGATION_CONTEXT_SOURCE_TYPES",
    "GUARDIAN_DELEGATION_TRANSCRIPT_ITEM_KINDS",
    "GUARDIAN_DELEGATION_TRANSCRIPT_ITEM_SOURCES",
    "GUARDIAN_PROVIDER_FAILURE_KINDS",
    "GUARDIAN_PROVIDER_TRANSPORT_CLASSIFICATIONS",
    "COMPLETION_TERMINAL_STATUSES",
    "TASK_EVENT_TYPES",
    "TOOL_TURN_STATES",
    "LOOP_STOP_REASONS",
    "TOOL_LOOP_STOP_REASONS",
    "TEST_RESULT_STATUSES",
    "DELEGATION_JOB_STATUSES",
    "PERSONAL_FACT_STATUSES",
    "AUTOMATIC_MEMORY_SUGGESTIONS_CONSENT_STATES",
    "MEMORY_SEMANTIC_SPECIES_VALUES",
    "MEMORY_PERSONA_LINK_KIND_VALUES",
    "TRACE_SUPPRESSION_REASONS",
    "DELEGATION_EXECUTOR_NAMES",
    "EXECUTOR_IDS",
    "CODEX_EXECUTION_INTERFACES",
    "CODEX_APP_SERVER_PROTOCOL_VERSIONS",
    "CODEX_APP_SERVER_SHUTDOWN_STATUSES",
    "CODEX_APP_SERVER_FAILURE_KINDS",
    "EXECUTION_EVIDENCE_STATUSES",
    "EXECUTOR_RELEASE_POSTURES",
    "EXECUTOR_AUTH_MODES",
    "EXECUTOR_AVAILABILITY_STATES",
    "EXECUTOR_AUTH_STATES",
    "EXECUTOR_EVENT_TYPES",
    "EXECUTOR_ESCALATION_KINDS",
    "DELEGATION_EVENT_TYPES",
    "CHAT_EVENT_TYPES",
    "DELEGATION_TERMINAL_STATUSES",
    "DELEGATION_TERMINAL_EVENT_TYPES",
    "ERROR_CODES",
    "ACCOUNT_AUTH_FAILURE_HEADER",
    "ORCHESTRATOR_DECISION_TOKENS",
    "ORCHESTRATOR_REASON_CODES",
    "EMBEDDING_LIFECYCLE_STATUSES",
    "ACCOUNT_IMPORT_STATUSES",
    "ACCOUNT_IMPORT_EVENT_TYPES",
    "ACCOUNT_IMPORT_ERROR_CODES",
    "CAMPAIGN_GOAL_STATUSES",
    "CAMPAIGN_STATUSES",
    "CAMPAIGN_EXECUTION_ATTEMPT_STATUSES",
    "CONTINUATION_AUTHORITY_PROVENANCES",
    "HUMAN_APPROVED_CONTINUATION_AUTHORITY_PROVENANCES",
    "CONTEXT_REQUEST_STATUSES",
    "IMAGE_ROUTING_PATHS",
    "TRACE_SNAPSHOT_ABSENCE_REASONS",
    "REMOTE_RECALL_SOURCE_KINDS",
    "WEB_EVIDENCE_GATE_DECISIONS",
    "REMOTE_RECALL_FAILURE_REASONS",
    "REMOTE_RECALL_TRACE_EVENTS",
    "ConnectionCategory",
    "ConnectionImplementationState",
    "ConnectionSetupState",
    "ConnectionAuthMethod",
    "ConnectionCapability",
    "CONNECTION_CATEGORIES",
    "CONNECTION_IMPLEMENTATION_STATES",
    "CONNECTION_SETUP_STATES",
    "CONNECTION_AUTH_METHODS",
    "CONNECTION_CAPABILITIES",
]
