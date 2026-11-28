from guardian.agents.work_orders import WORK_ORDER_STATUSES
from guardian.agents.worktree_leases import (
    WORKTREE_LEASE_CLEANUP_POLICIES,
    WORKTREE_LEASE_STATUSES,
)
from guardian.pi.tokens import (
    PI_HARNESS_RESULT_CLASSES,
    PI_INVOCATION_ENVELOPE_STATUSES,
    PI_INVOCATION_RECEIPT_STATUSES,
    PI_INVOCATION_RECEIPT_TERMINAL_STATUSES,
    PI_INVOCATION_VALIDATION_OUTCOMES,
    PI_PROVIDER_LANE_CLASSES,
    PI_VALIDATION_FAILURE_REASONS,
    PiHarnessResultClass,
    PiInvocationEnvelopeStatus,
    PiInvocationReceiptStatus,
    PiInvocationValidationOutcome,
    PiProviderLaneClass,
    PiValidationFailureReason,
)
from guardian.protocol_tokens import (
    ACCEPTANCE_STATUSES,
    ACCOUNT_AUTH_FAILURE_HEADER,
    ACCOUNT_IMPORT_ERROR_CODES,
    ACCOUNT_IMPORT_EVENT_TYPES,
    ACCOUNT_IMPORT_STATUSES,
    CAMPAIGN_EXECUTION_ATTEMPT_STATUSES,
    CAMPAIGN_GOAL_STATUSES,
    CAMPAIGN_STATUSES,
    CODEX_APP_SERVER_FAILURE_KINDS,
    CODEX_APP_SERVER_PROTOCOL_VERSIONS,
    CODEX_APP_SERVER_SHUTDOWN_STATUSES,
    CODEX_EXECUTION_INTERFACES,
    COMPLETION_TERMINAL_STATUSES,
    CONNECTION_CAPABILITIES,
    CONNECTION_CATEGORIES,
    CONTINUATION_AUTHORITY_PROVENANCES,
    CONTEXT_REQUEST_STATUSES,
    DELEGATION_EVENT_TYPES,
    DELEGATION_EXECUTOR_NAMES,
    DELEGATION_JOB_STATUSES,
    DELEGATION_SUMMARY_OUTCOME_TYPE,
    DELEGATION_TERMINAL_EVENT_TYPES,
    DELEGATION_TERMINAL_STATUSES,
    EMBEDDING_LIFECYCLE_STATUSES,
    ERROR_CODES,
    EXECUTION_EVIDENCE_STATUSES,
    EXECUTOR_AUTH_MODES,
    EXECUTOR_AUTH_STATES,
    EXECUTOR_AVAILABILITY_STATES,
    EXECUTOR_ESCALATION_KINDS,
    EXECUTOR_EVENT_TYPES,
    EXECUTOR_IDS,
    EXECUTOR_RELEASE_POSTURES,
    GUARDIAN_DELEGATION_APPROVAL_MODES,
    GUARDIAN_DELEGATION_APPROVAL_SOURCES,
    GUARDIAN_DELEGATION_APPROVAL_STATES,
    GUARDIAN_DELEGATION_CONTEXT_SOURCE_TYPES,
    GUARDIAN_DELEGATION_INTENT_STATUSES,
    GUARDIAN_DELEGATION_INTERACTION_MODES,
    GUARDIAN_DELEGATION_RUN_STATUSES,
    GUARDIAN_DELEGATION_TRANSCRIPT_ITEM_KINDS,
    GUARDIAN_DELEGATION_TRANSCRIPT_ITEM_SOURCES,
    GUARDIAN_DELEGATION_VISIBILITY_STATUSES,
    GUARDIAN_PROVIDER_FAILURE_KINDS,
    GUARDIAN_PROVIDER_TRANSPORT_CLASSIFICATIONS,
    HUMAN_APPROVED_CONTINUATION_AUTHORITY_PROVENANCES,
    IMAGE_ROUTING_PATHS,
    LOOP_STOP_REASONS,
    MEMORY_PERSONA_LINK_KIND_VALUES,
    MEMORY_SEMANTIC_SPECIES_VALUES,
    ORCHESTRATOR_DECISION_TOKENS,
    ORCHESTRATOR_REASON_CODES,
    PROJECT_MEMORY_POLICY_VERSION,
    REMOTE_RECALL_FAILURE_REASONS,
    REMOTE_RECALL_SOURCE_KINDS,
    REMOTE_RECALL_TRACE_EVENTS,
    TASK_EVENT_TYPES,
    TEST_RESULT_STATUSES,
    TOOL_LOOP_STOP_REASONS,
    TOOL_TURN_STATES,
    TRACE_SNAPSHOT_ABSENCE_REASONS,
    TRACE_SUPPRESSION_REASONS,
    WEB_EVIDENCE_GATE_DECISIONS,
    AcceptanceStatus,
    AccountImportErrorCode,
    AccountImportEventType,
    AccountImportStatus,
    CampaignExecutionAttemptStatus,
    CampaignGoalStatus,
    CampaignStatus,
    CodexAppServerFailureKind,
    CodexAppServerProtocolVersion,
    CodexAppServerShutdownStatus,
    CodexExecutionInterface,
    CompletionTerminalStatus,
    ConnectionCapability,
    ConnectionCategory,
    ContinuationAuthorityProvenance,
    ContextRequestStatus,
    DelegationEventType,
    DelegationExecutorName,
    DelegationJobStatus,
    EmbeddingLifecycleStatus,
    ErrorCode,
    ExecutorAuthMode,
    ExecutorAuthState,
    ExecutorAvailabilityState,
    ExecutorEscalationKind,
    ExecutorEventType,
    ExecutorId,
    ExecutorReleasePosture,
    ExecutionEvidenceStatus,
    GuardianDelegationApprovalMode,
    GuardianDelegationApprovalSource,
    GuardianDelegationApprovalState,
    GuardianDelegationContextSourceType,
    GuardianDelegationIntentStatus,
    GuardianDelegationInteractionMode,
    GuardianDelegationRunStatus,
    GuardianDelegationTranscriptItemKind,
    GuardianDelegationTranscriptItemSource,
    GuardianDelegationVisibilityStatus,
    GuardianProviderFailureKind,
    GuardianProviderTransportClassification,
    ImageRoutingPath,
    LoopStopReason,
    MemoryPersonaLinkKind,
    MemorySemanticSpecies,
    OrchestratorDecisionToken,
    OrchestratorReasonCode,
    PersonaSubjectLifecycle,
    ProjectMemoryPolicyErrorCode,
    ProjectMemoryPolicyMode,
    RemoteRecallFailureReason,
    RemoteRecallSourceKind,
    RemoteRecallTraceEvent,
    TaskEventType,
    TestResultStatus,
    ToolLoopStopReason,
    ToolTurnState,
    TraceSnapshotAbsenceReason,
    TraceSuppressionReason,
    WebEvidenceGateDecision,
)


def test_command_bus_idempotency_conflict_token() -> None:
    assert ErrorCode.COMMAND_BUS_IDEMPOTENCY_CONFLICT.value == (
        "command_bus_idempotency_conflict"
    )
    assert ErrorCode.COMMAND_BUS_IDEMPOTENCY_CONFLICT.value in ERROR_CODES


def test_acceptance_status_tokens() -> None:
    assert AcceptanceStatus.ACCEPTED.value == "accepted"
    assert AcceptanceStatus.ACCEPTED_DEGRADED.value == "accepted_degraded"
    assert ACCEPTANCE_STATUSES == {"accepted", "accepted_degraded"}


def test_connections_knowledge_protocol_tokens() -> None:
    assert ConnectionCategory.KNOWLEDGE.value == "knowledge"
    assert ConnectionCapability.CONTENT_SEARCH.value == "content_search"
    assert ConnectionCapability.CONTENT_READ.value == "content_read"
    assert "knowledge" in CONNECTION_CATEGORIES
    assert {"content_search", "content_read"} <= CONNECTION_CAPABILITIES


def test_completion_terminal_status_tokens() -> None:
    assert COMPLETION_TERMINAL_STATUSES == {
        "success",
        "cancelled",
        "stream_incomplete",
        "provider_error",
        "malformed_terminal",
        "execution_timeout",
    }
    assert CompletionTerminalStatus.SUCCESS.value == "success"


def test_account_import_protocol_tokens() -> None:
    assert ACCOUNT_IMPORT_STATUSES == {
        "receiving",
        "queued",
        "running",
        "completed",
        "completed_with_warnings",
        "failed",
    }
    assert AccountImportStatus.RECEIVING.value == "receiving"
    assert AccountImportStatus.COMPLETED_WITH_WARNINGS.value == (
        "completed_with_warnings"
    )
    assert ACCOUNT_IMPORT_EVENT_TYPES == {
        "account_import.accepted",
        "account_import.running",
        "account_import.batch_committed",
        "account_import.completed",
        "account_import.failed",
        "account_import.retry_attempt",
    }
    assert AccountImportEventType.BATCH_COMMITTED.value == (
        "account_import.batch_committed"
    )
    assert AccountImportEventType.RETRY_ATTEMPT.value == (
        "account_import.retry_attempt"
    )
    assert ACCOUNT_IMPORT_ERROR_CODES == {
        "account_import_chunk_invalid",
        "account_import_chunk_conflict",
        "account_import_chunk_integrity_failed",
        "account_import_chunk_storage_unavailable",
        "account_import_no_committed_entities",
        "account_import_restaging_required",
        "account_import_retry_not_zero_write",
        "account_import_retry_already_queued",
    }
    assert (
        AccountImportErrorCode.NO_COMMITTED_ENTITIES.value
        == "account_import_no_committed_entities"
    )
    assert (
        AccountImportErrorCode.RESTAGING_REQUIRED.value
        == "account_import_restaging_required"
    )


def test_guardian_delegation_protocol_tokens() -> None:
    assert GuardianDelegationInteractionMode.NON_BLOCKING.value == "non_blocking"
    assert GUARDIAN_DELEGATION_INTERACTION_MODES == {"non_blocking"}
    assert GuardianDelegationApprovalMode.SCOPED_AUTO.value == "scoped_auto"
    assert GuardianDelegationApprovalMode.HUMAN_REQUIRED.value == "human_required"
    assert GUARDIAN_DELEGATION_APPROVAL_MODES == {
        "human_required",
        "scoped_auto",
    }
    assert GuardianDelegationApprovalState.PENDING.value == "pending"
    assert GuardianDelegationApprovalState.APPROVED.value == "approved"
    assert GuardianDelegationApprovalState.BLOCKED.value == "blocked"
    assert GUARDIAN_DELEGATION_APPROVAL_STATES == {
        "pending",
        "approved",
        "blocked",
    }
    assert GuardianDelegationApprovalSource.NONE.value == "none"
    assert GuardianDelegationApprovalSource.AUTO.value == "auto"
    assert GuardianDelegationApprovalSource.HUMAN.value == "human"
    assert GUARDIAN_DELEGATION_APPROVAL_SOURCES == {
        "none",
        "auto",
        "human",
    }
    assert GuardianDelegationIntentStatus.DRAFT.value == "draft"
    assert GuardianDelegationIntentStatus.PLANNING.value == "planning"
    assert (
        GuardianDelegationIntentStatus.AWAITING_CLARIFICATION.value
        == "awaiting_clarification"
    )
    assert GuardianDelegationIntentStatus.AWAITING_APPROVAL.value == "awaiting_approval"
    assert GuardianDelegationIntentStatus.ACCEPTED.value == "accepted"
    assert GuardianDelegationIntentStatus.SUPERSEDED.value == "superseded"
    assert GuardianDelegationIntentStatus.CANCELLED.value == "cancelled"
    assert GuardianDelegationIntentStatus.FAILED.value == "failed"
    assert GUARDIAN_DELEGATION_INTENT_STATUSES == {
        "draft",
        "planning",
        "awaiting_clarification",
        "awaiting_approval",
        "accepted",
        "superseded",
        "cancelled",
        "failed",
    }
    assert GuardianDelegationRunStatus.NOT_ENQUEUED.value == "not_enqueued"
    assert GuardianDelegationRunStatus.QUEUED.value == "queued"
    assert GuardianDelegationRunStatus.RUNNING.value == "running"
    assert GuardianDelegationRunStatus.COMPLETED.value == "completed"
    assert GuardianDelegationRunStatus.FAILED.value == "failed"
    assert GuardianDelegationRunStatus.CANCELLED.value == "cancelled"
    assert GUARDIAN_DELEGATION_RUN_STATUSES == {
        "not_enqueued",
        "queued",
        "running",
        "completed",
        "failed",
        "cancelled",
    }
    assert GuardianDelegationVisibilityStatus.NOT_POSTED.value == "not_posted"
    assert (
        GuardianDelegationVisibilityStatus.INTERRUPT_POSTED.value == "interrupt_posted"
    )
    assert GuardianDelegationVisibilityStatus.RESULT_POSTED.value == "result_posted"
    assert (
        GuardianDelegationVisibilityStatus.STALE_SUPPRESSED.value == "stale_suppressed"
    )
    assert (
        GuardianDelegationVisibilityStatus.DELIVERY_DEGRADED.value
        == "delivery_degraded"
    )
    assert GUARDIAN_DELEGATION_VISIBILITY_STATUSES == {
        "not_posted",
        "interrupt_posted",
        "result_posted",
        "stale_suppressed",
        "delivery_degraded",
    }
    assert GuardianDelegationContextSourceType.SELECTED_TURN.value == "selected_turn"
    assert GuardianDelegationContextSourceType.PROJECT_KB.value == "project_kb"
    assert (
        GuardianDelegationContextSourceType.ARCHITECTURE_DOC.value == "architecture_doc"
    )
    assert GuardianDelegationContextSourceType.ADR.value == "adr"
    assert GuardianDelegationContextSourceType.TASK_FILE.value == "task_file"
    assert GuardianDelegationContextSourceType.PROTOCOL_DOC.value == "protocol_doc"
    assert (
        GuardianDelegationContextSourceType.LINKED_DOCUMENT.value == "linked_document"
    )
    assert GUARDIAN_DELEGATION_CONTEXT_SOURCE_TYPES == {
        "selected_turn",
        "project_kb",
        "architecture_doc",
        "adr",
        "task_file",
        "protocol_doc",
        "linked_document",
    }
    assert GuardianDelegationTranscriptItemKind.INTENT_CREATED.value == "intent_created"
    assert GuardianDelegationTranscriptItemKind.PLAN_PREPARED.value == "plan_prepared"
    assert GuardianDelegationTranscriptItemKind.APPROVAL_STATE.value == "approval_state"
    assert GuardianDelegationTranscriptItemKind.RUN_LINKED.value == "run_linked"
    assert GuardianDelegationTranscriptItemKind.RUN_STATUS.value == "run_status"
    assert (
        GuardianDelegationTranscriptItemKind.AGENT_RUN_EVENT.value == "agent_run_event"
    )
    assert (
        GuardianDelegationTranscriptItemKind.INTENT_CANCELLED.value
        == "intent_cancelled"
    )
    assert (
        GuardianDelegationTranscriptItemKind.DELIVERY_RESULT.value == "delivery_result"
    )
    assert (
        GuardianDelegationTranscriptItemKind.VISIBILITY_STATE.value
        == "visibility_state"
    )
    assert GUARDIAN_DELEGATION_TRANSCRIPT_ITEM_KINDS == {
        "intent_created",
        "plan_prepared",
        "approval_state",
        "run_linked",
        "run_status",
        "agent_run_event",
        "intent_cancelled",
        "delivery_result",
        "visibility_state",
    }
    assert (
        GuardianDelegationTranscriptItemSource.GUARDIAN_DELEGATION_INTENT.value
        == "guardian_delegation_intent"
    )
    assert GuardianDelegationTranscriptItemSource.AGENT_RUN.value == "agent_run"
    assert (
        GuardianDelegationTranscriptItemSource.AGENT_RUN_EVENT.value
        == "agent_run_event"
    )
    assert (
        GuardianDelegationTranscriptItemSource.AGENT_RUN_ARTIFACT.value
        == "agent_run_artifact"
    )
    assert GuardianDelegationTranscriptItemSource.CHAT_MESSAGE.value == "chat_message"
    assert GUARDIAN_DELEGATION_TRANSCRIPT_ITEM_SOURCES == {
        "guardian_delegation_intent",
        "agent_run",
        "agent_run_event",
        "agent_run_artifact",
        "chat_message",
    }


def test_context_request_status_tokens() -> None:
    assert ContextRequestStatus.ACCEPTED_NOT_EXECUTED.value == ("accepted_not_executed")
    assert ContextRequestStatus.EXECUTED.value == "executed"
    assert ContextRequestStatus.NO_RESULTS.value == "no_results"
    assert ContextRequestStatus.FAILED.value == "failed"
    assert CONTEXT_REQUEST_STATUSES == {
        "accepted_not_executed",
        "executed",
        "no_results",
        "failed",
    }


def test_provider_failure_and_transport_classification_tokens() -> None:
    assert GuardianProviderFailureKind.PROVIDER_TIMEOUT.value == "provider_timeout"
    assert GuardianProviderFailureKind.TRANSPORT_ERROR.value == "transport_error"
    assert GuardianProviderFailureKind.REQUEST_ERROR.value == "request_error"
    assert GUARDIAN_PROVIDER_FAILURE_KINDS == {
        "provider_timeout",
        "transport_error",
        "request_error",
    }

    assert GuardianProviderTransportClassification.TIMEOUT.value == "timeout"
    assert (
        GuardianProviderTransportClassification.CONNECTION_REFUSED.value
        == "connection_refused"
    )
    assert GuardianProviderTransportClassification.DNS_ERROR.value == ("dns_error")
    assert (
        GuardianProviderTransportClassification.REQUEST_ERROR.value == "request_error"
    )
    assert GUARDIAN_PROVIDER_TRANSPORT_CLASSIFICATIONS == {
        "timeout",
        "connection_refused",
        "dns_error",
        "request_error",
    }


def test_worktree_lease_contract_tokens() -> None:
    assert WORKTREE_LEASE_STATUSES == {
        "active",
        "expired",
        "released",
        "abandoned",
        "cleanup_pending",
        "cleaned",
        "blocked",
        "failed",
    }
    assert WORKTREE_LEASE_CLEANUP_POLICIES == {
        "cleanup_on_merge",
        "preserve_on_fail",
        "manual_cleanup_required",
    }


def test_work_order_contract_tokens() -> None:
    assert WORK_ORDER_STATUSES == {
        "draft",
        "ready",
        "leased",
        "running",
        "validating",
        "retrying",
        "passed",
        "failed",
        "blocked",
        "escalated",
        "merge_ready",
        "merged",
        "archived",
        "cancelled",
    }


def test_task_event_tokens() -> None:
    assert TaskEventType.TASK_CREATED.value == "task.created"
    assert TaskEventType.TASK_CREATED.value in TASK_EVENT_TYPES
    assert TaskEventType.TASK_WORKTREE_CREATED.value == "task.worktree_created"
    assert TaskEventType.TASK_ATTEMPT_STARTED.value == "task.attempt_started"
    assert TaskEventType.TASK_VALIDATION_STARTED.value == "task.validation_started"
    assert TaskEventType.TASK_VALIDATION_FAILED.value == "task.validation_failed"
    assert TaskEventType.TASK_VALIDATION_PASSED.value == "task.validation_passed"
    assert TaskEventType.TASK_VALIDATION_RETRYING.value == "task.validation_retrying"
    assert TaskEventType.TASK_RETRYING.value == "task.retrying"
    assert (
        TaskEventType.TASK_PATCH_ARTIFACT_CREATED.value == "task.patch_artifact_created"
    )
    assert "task.attempt_started" in TASK_EVENT_TYPES
    assert "task.validation_started" in TASK_EVENT_TYPES
    assert "task.validation_failed" in TASK_EVENT_TYPES
    assert "task.validation_passed" in TASK_EVENT_TYPES
    assert "task.validation_retrying" in TASK_EVENT_TYPES
    assert "task.retrying" in TASK_EVENT_TYPES
    assert "task.patch_artifact_created" in TASK_EVENT_TYPES
    assert "task.worktree_created" in TASK_EVENT_TYPES
    assert TaskEventType.TASK_VALIDATION_FAILED.value == ("task.validation_failed")
    assert TaskEventType.TASK_RETRYING.value == "task.retrying"
    assert TASK_EVENT_TYPES.issuperset(
        {
            "task.created",
            "task.worktree_created",
            "task.attempt_started",
            "task.validation_started",
            "task.validation_failed",
            "task.validation_passed",
            "task.validation_retrying",
            "task.retrying",
            "task.patch_artifact_created",
        }
    )


def test_test_result_status_tokens() -> None:
    assert TestResultStatus.PASSED.value == "passed"
    assert TestResultStatus.FAILED.value == "failed"
    assert TestResultStatus.ERROR.value == "error"
    assert TestResultStatus.NOT_RUN.value == "not_run"
    assert TEST_RESULT_STATUSES == {
        "passed",
        "failed",
        "error",
        "not_run",
    }


def test_trace_suppression_tokens() -> None:
    assert (
        TraceSuppressionReason.ASSISTANT_VISION_REFUSAL_ON_IMAGE_TURN.value
        == "assistant_vision_refusal_on_image_turn"
    )
    assert TRACE_SUPPRESSION_REASONS == {
        "assistant_vision_refusal_on_image_turn",
    }


def test_trace_snapshot_absence_reason_tokens() -> None:
    assert TraceSnapshotAbsenceReason.TRACE_SOURCE_UNAVAILABLE.value == (
        "trace_source_unavailable"
    )
    assert TraceSnapshotAbsenceReason.TRACE_SNAPSHOT_MISSING.value == (
        "trace_snapshot_missing"
    )
    assert TraceSnapshotAbsenceReason.IMAGE_ROUTING_NOT_EVALUATED.value == (
        "image_routing_not_evaluated"
    )
    assert (
        TraceSnapshotAbsenceReason.VISION_MODEL_SELECTED_BUT_IMAGE_PAYLOAD_NOT_ROUTED.value
        == "vision_model_selected_but_image_payload_not_routed"
    )
    assert (
        TraceSnapshotAbsenceReason.LOCAL_MODEL_SUBSTITUTION_SELECTED_NONVISION_MODEL.value
        == "local_model_substitution_selected_nonvision_model"
    )
    assert TraceSnapshotAbsenceReason.RETRIEVAL_NOT_EXECUTED.value == (
        "retrieval_not_executed"
    )
    assert TraceSnapshotAbsenceReason.RETRIEVAL_NO_CANDIDATES.value == (
        "retrieval_no_candidates"
    )
    assert TRACE_SNAPSHOT_ABSENCE_REASONS == {
        "trace_source_unavailable",
        "trace_snapshot_missing",
        "image_routing_not_evaluated",
        "vision_model_selected_but_image_payload_not_routed",
        "local_model_substitution_selected_nonvision_model",
        "retrieval_not_executed",
        "retrieval_no_candidates",
    }


def test_image_routing_protocol_tokens() -> None:
    assert ImageRoutingPath.NATIVE_MULTIMODAL_VISION.value == (
        "native_multimodal_vision"
    )
    assert ImageRoutingPath.INTERPRETER.value == "interpreter"
    assert IMAGE_ROUTING_PATHS == {
        "native_multimodal_vision",
        "interpreter",
    }


def test_tool_turn_protocol_tokens() -> None:
    assert ToolTurnState.IDLE.value == "idle"
    assert ToolTurnState.DECISION_RECEIVED.value == "decision_received"
    assert ToolTurnState.COMMAND_DISPATCHED.value == "command_dispatched"
    assert ToolTurnState.RESULT_REINJECTED.value == "result_reinjected"
    assert ToolTurnState.COMPLETED.value == "completed"
    assert ToolTurnState.FAILED.value == "failed"
    assert ToolTurnState.LIMIT_REACHED.value == "limit_reached"
    assert TOOL_TURN_STATES == {
        "idle",
        "decision_received",
        "command_dispatched",
        "result_reinjected",
        "completed",
        "failed",
        "limit_reached",
    }

    assert ToolLoopStopReason.PLAIN_ANSWER.value == "plain_answer"
    assert ToolLoopStopReason.TOOL_TURN_COMPLETED.value == "tool_turn_completed"
    assert ToolLoopStopReason.TOOL_DECISION_INVALID.value == "tool_decision_invalid"
    assert ToolLoopStopReason.TOOL_COMMAND_FAILED.value == "tool_command_failed"
    assert ToolLoopStopReason.TOOL_COMMAND_BLOCKED.value == "tool_command_blocked"
    assert ToolLoopStopReason.TOOL_TURN_LIMIT_REACHED.value == "tool_turn_limit_reached"
    assert ToolLoopStopReason.CANCELLED.value == "cancelled"
    assert TOOL_LOOP_STOP_REASONS == {
        "plain_answer",
        "tool_turn_completed",
        "tool_decision_invalid",
        "tool_command_failed",
        "tool_command_blocked",
        "tool_turn_limit_reached",
        "cancelled",
    }


def test_delegation_status_tokens() -> None:
    assert DelegationJobStatus.DRAFT.value == "draft"
    assert DelegationJobStatus.APPROVED.value == "approved"
    assert DelegationJobStatus.QUEUED.value == "queued"
    assert DelegationJobStatus.RUNNING.value == "running"
    assert DelegationJobStatus.COMPLETED.value == "completed"
    assert DelegationJobStatus.FAILED.value == "failed"
    assert DelegationJobStatus.CANCELLED.value == "cancelled"
    assert DELEGATION_JOB_STATUSES == {
        "draft",
        "approved",
        "queued",
        "running",
        "completed",
        "failed",
        "cancelled",
    }
    assert DELEGATION_TERMINAL_STATUSES == {
        "completed",
        "failed",
        "cancelled",
    }


def test_delegation_executor_tokens() -> None:
    assert DelegationExecutorName.CODEX.value == "codex"
    assert DELEGATION_EXECUTOR_NAMES == {"codex"}


def test_campaign_runner_status_tokens() -> None:
    assert CampaignGoalStatus.DRAFT.value == "draft"
    assert CampaignGoalStatus.ACTIVE.value == "active"
    assert CampaignGoalStatus.BLOCKED.value == "blocked"
    assert CampaignGoalStatus.COMPLETED.value == "completed"
    assert CampaignGoalStatus.ARCHIVED.value == "archived"
    assert CAMPAIGN_GOAL_STATUSES == {
        "draft",
        "active",
        "blocked",
        "completed",
        "archived",
    }

    assert CampaignStatus.DRAFT.value == "draft"
    assert CampaignStatus.PLANNED.value == "planned"
    assert CampaignStatus.ACTIVE.value == "active"
    assert CampaignStatus.BLOCKED.value == "blocked"
    assert CampaignStatus.COMPLETED.value == "completed"
    assert CampaignStatus.ARCHIVED.value == "archived"
    assert CAMPAIGN_STATUSES == {
        "draft",
        "planned",
        "active",
        "blocked",
        "completed",
        "archived",
    }

    assert CampaignExecutionAttemptStatus.RUNNING.value == "running"
    assert CampaignExecutionAttemptStatus.SUCCEEDED.value == "succeeded"
    assert CampaignExecutionAttemptStatus.FAILED.value == "failed"
    assert CampaignExecutionAttemptStatus.CANCELLED.value == "cancelled"
    assert CAMPAIGN_EXECUTION_ATTEMPT_STATUSES == {
        "running",
        "succeeded",
        "failed",
        "cancelled",
    }


def test_continuation_authority_provenance_tokens() -> None:
    """Provenance is a closed vocabulary, and only one class is human.

    ADR-105 requires the approval/revocation provenance discriminator to be
    a separate durable fact from actor identity. The vocabulary is closed so
    an unrecognised class can be rejected rather than inferred, and only the
    canonical account-admin class counts as a human approval. Legacy and
    operator-deployment provenance, and anything missing or unclassified,
    fail closed.
    """
    assert ContinuationAuthorityProvenance.LEGACY_UNVERIFIED.value == (
        "legacy_unverified"
    )
    assert ContinuationAuthorityProvenance.OPERATOR_DEPLOYMENT.value == (
        "operator_deployment"
    )
    assert ContinuationAuthorityProvenance.ACCOUNT_ADMIN.value == "account_admin"
    assert CONTINUATION_AUTHORITY_PROVENANCES == {
        "legacy_unverified",
        "operator_deployment",
        "account_admin",
    }

    assert HUMAN_APPROVED_CONTINUATION_AUTHORITY_PROVENANCES == {"account_admin"}
    assert "legacy_unverified" not in HUMAN_APPROVED_CONTINUATION_AUTHORITY_PROVENANCES
    assert (
        "operator_deployment" not in HUMAN_APPROVED_CONTINUATION_AUTHORITY_PROVENANCES
    )


def test_executor_protocol_tokens() -> None:
    assert ExecutorId.CODEX.value == "codex"
    assert ExecutorId.CLAUDE_CODE.value == "claude_code"
    assert ExecutorId.OPENCODE.value == "opencode"
    assert EXECUTOR_IDS == {"codex", "claude_code", "opencode"}

    assert ExecutorReleasePosture.OFFICIAL.value == "official"
    assert ExecutorReleasePosture.OPTIONAL.value == "optional"
    assert ExecutorReleasePosture.USER_CONFIGURED.value == "user_configured"
    assert EXECUTOR_RELEASE_POSTURES == {
        "official",
        "optional",
        "user_configured",
    }

    assert ExecutorAuthMode.DIRECT_PROVIDER.value == "direct_provider"
    assert ExecutorAuthMode.LOCAL_MODEL.value == "local_model"
    assert ExecutorAuthMode.GATEWAY_BASE_URL.value == "gateway_base_url"
    assert EXECUTOR_AUTH_MODES == {
        "direct_provider",
        "local_model",
        "gateway_base_url",
    }

    assert ExecutorAvailabilityState.READY.value == "ready"
    assert ExecutorAvailabilityState.DEGRADED.value == "degraded"
    assert ExecutorAvailabilityState.UNAVAILABLE.value == "unavailable"
    assert ExecutorAvailabilityState.NOT_INSTALLED.value == "not_installed"
    assert EXECUTOR_AVAILABILITY_STATES == {
        "ready",
        "degraded",
        "unavailable",
        "not_installed",
    }

    assert ExecutorAuthState.AUTHENTICATED.value == "authenticated"
    assert ExecutorAuthState.UNAUTHENTICATED.value == "unauthenticated"
    assert ExecutorAuthState.UNKNOWN.value == "unknown"
    assert EXECUTOR_AUTH_STATES == {
        "authenticated",
        "unauthenticated",
        "unknown",
    }

    assert ExecutorEventType.PROGRESS.value == "executor.progress"
    assert ExecutorEventType.ESCALATION.value == "executor.escalation"
    assert ExecutorEventType.COMPLETED.value == "executor.completed"
    assert ExecutorEventType.FAILED.value == "executor.failed"
    assert ExecutorEventType.CANCELLED.value == "executor.cancelled"
    assert EXECUTOR_EVENT_TYPES == {
        "executor.progress",
        "executor.escalation",
        "executor.completed",
        "executor.failed",
        "executor.cancelled",
    }


def test_codex_app_server_tokens() -> None:
    assert CodexExecutionInterface.APP_SERVER.value == "app_server"
    assert CODEX_EXECUTION_INTERFACES == {"app_server"}
    assert CodexAppServerProtocolVersion.V2.value == "v2"
    assert CODEX_APP_SERVER_PROTOCOL_VERSIONS == {"v2"}
    assert CODEX_APP_SERVER_SHUTDOWN_STATUSES == {
        "not_started",
        "clean_exit",
        "exited_before_close",
        "terminated",
        "killed",
    }
    assert CodexAppServerShutdownStatus.CLEAN_EXIT.value == "clean_exit"
    assert CODEX_APP_SERVER_FAILURE_KINDS == {
        "execution_interface_unsupported",
        "binary_not_found",
        "spawn_failed",
        "initialization_failed",
        "malformed_protocol",
        "thread_start_failed",
        "turn_start_failed",
        "turn_failed",
        "timeout",
        "cancelled",
        "premature_process_exit",
        "unsupported_interaction",
        "shutdown_failed",
    }
    assert EXECUTION_EVIDENCE_STATUSES == {
        "observed",
        "configured_only",
        "unavailable",
        "unknown",
    }
    assert (
        CodexAppServerFailureKind.UNSUPPORTED_INTERACTION.value
        == "unsupported_interaction"
    )
    assert ExecutionEvidenceStatus.CONFIGURED_ONLY.value == "configured_only"


def test_pi_invocation_boundary_tokens() -> None:
    assert PiInvocationEnvelopeStatus.PREPARED.value == "prepared"
    assert PiInvocationEnvelopeStatus.VALIDATED.value == "validated"
    assert PiInvocationEnvelopeStatus.REJECTED.value == "rejected"
    assert PI_INVOCATION_ENVELOPE_STATUSES == {
        "prepared",
        "validated",
        "rejected",
    }

    assert PiInvocationReceiptStatus.ISSUED.value == "issued"
    assert PiInvocationReceiptStatus.ACCEPTED.value == "accepted"
    assert PiInvocationReceiptStatus.COMPLETED.value == "completed"
    assert PiInvocationReceiptStatus.FAILED.value == "failed"
    assert PiInvocationReceiptStatus.REJECTED.value == "rejected"
    assert PI_INVOCATION_RECEIPT_STATUSES == {
        "issued",
        "accepted",
        "completed",
        "failed",
        "rejected",
    }
    assert PI_INVOCATION_RECEIPT_TERMINAL_STATUSES == {
        "completed",
        "failed",
        "rejected",
    }

    assert PiHarnessResultClass.SUCCESS.value == "success"
    assert PiHarnessResultClass.FAILURE.value == "failure"
    assert PiHarnessResultClass.BLOCKED.value == "blocked"
    assert PI_HARNESS_RESULT_CLASSES == {"success", "failure", "blocked"}

    assert PiProviderLaneClass.LOCAL.value == "local"
    assert PiProviderLaneClass.REMOTE.value == "remote"
    assert PiProviderLaneClass.HYBRID.value == "hybrid"
    assert PiProviderLaneClass.EXTERNAL.value == "external"
    assert PiProviderLaneClass.MINIMAX.value == "minimax"
    assert PI_PROVIDER_LANE_CLASSES == {
        "local",
        "remote",
        "hybrid",
        "external",
        "minimax",
    }

    assert PiInvocationValidationOutcome.VALID.value == "valid"
    assert PiInvocationValidationOutcome.FAILED_CLOSED.value == "failed_closed"
    assert PI_INVOCATION_VALIDATION_OUTCOMES == {"valid", "failed_closed"}

    assert PiValidationFailureReason.MISSING_OWNER_ACCOUNT_IDENTITY.value == (
        "missing_owner_account_identity"
    )
    assert PiValidationFailureReason.OWNER_ACCOUNT_MISMATCH.value == (
        "owner_account_mismatch"
    )
    assert PiValidationFailureReason.GUARDIAN_OWNERSHIP_MISMATCH.value == (
        "guardian_ownership_mismatch"
    )
    assert PiValidationFailureReason.MISSING_SOURCE_LINEAGE.value == (
        "missing_source_lineage"
    )
    assert PiValidationFailureReason.MISSING_INVOCATION_ID.value == (
        "missing_invocation_id"
    )
    assert PiValidationFailureReason.INCONSISTENT_INVOCATION_ID.value == (
        "inconsistent_invocation_id"
    )
    assert PiValidationFailureReason.MISSING_HARNESS_ID.value == ("missing_harness_id")
    assert PiValidationFailureReason.MISSING_HARNESS_VERSION.value == (
        "missing_harness_version"
    )
    assert PiValidationFailureReason.INVALID_ENVELOPE_STATUS.value == (
        "invalid_envelope_status"
    )
    assert PiValidationFailureReason.INVALID_RECEIPT_STATUS.value == (
        "invalid_receipt_status"
    )
    assert PiValidationFailureReason.INVALID_HARNESS_RESULT_CLASS.value == (
        "invalid_harness_result_class"
    )
    assert PiValidationFailureReason.INVALID_PROVIDER_LANE.value == (
        "invalid_provider_lane"
    )
    assert PiValidationFailureReason.MINIMAX_METADATA_REQUIRED.value == (
        "minimax_metadata_required"
    )
    assert PiValidationFailureReason.PERMISSION_POSTURE_INCONSISTENT.value == (
        "permission_posture_inconsistent"
    )
    assert PiValidationFailureReason.RECEIPT_MISMATCH.value == "receipt_mismatch"
    assert PiValidationFailureReason.HARNESS_RESULT_MISMATCH.value == (
        "harness_result_mismatch"
    )
    assert PiValidationFailureReason.MISSING_RECEIPT_ID.value == "missing_receipt_id"
    assert PiValidationFailureReason.MISSING_HARNESS_RESULT_ID.value == (
        "missing_harness_result_id"
    )
    assert PiValidationFailureReason.MISSING_ARTIFACT_REFERENCE.value == (
        "missing_artifact_reference"
    )
    assert PiValidationFailureReason.MALFORMED_COMMAND_BUS_LINKAGE.value == (
        "malformed_command_bus_linkage"
    )
    assert PiValidationFailureReason.AUTHORIZATION_DENIED.value == (
        "authorization_denied"
    )
    assert PiValidationFailureReason.POLICY_ENVELOPE_MISMATCH.value == (
        "policy_envelope_mismatch"
    )
    assert PiValidationFailureReason.MISSING_PROVIDER_ID.value == "missing_provider_id"
    assert PiValidationFailureReason.MISSING_MODEL_ID.value == "missing_model_id"
    assert PiValidationFailureReason.ACTUAL_IDENTITY_MISSING.value == (
        "actual_identity_missing"
    )
    assert PiValidationFailureReason.PROVIDER_IDENTITY_MISMATCH.value == (
        "provider_identity_mismatch"
    )
    assert PiValidationFailureReason.MODEL_IDENTITY_MISMATCH.value == (
        "model_identity_mismatch"
    )
    assert PiValidationFailureReason.HARNESS_IDENTITY_MISMATCH.value == (
        "harness_identity_mismatch"
    )
    assert PiValidationFailureReason.MUTATION_SCOPE_VIOLATION.value == (
        "mutation_scope_violation"
    )
    assert PiValidationFailureReason.GIT_MUTATION_VIOLATION.value == (
        "git_mutation_violation"
    )
    assert PiValidationFailureReason.READ_ONLY_VIOLATION.value == "read_only_violation"
    assert PiValidationFailureReason.ADAPTER_EXECUTION_FAILURE.value == (
        "adapter_execution_failure"
    )
    assert PiValidationFailureReason.CREDENTIAL_MATERIAL_REJECTED.value == (
        "credential_material_rejected"
    )
    assert PI_VALIDATION_FAILURE_REASONS == {
        "missing_owner_account_identity",
        "owner_account_mismatch",
        "guardian_ownership_mismatch",
        "missing_source_lineage",
        "missing_invocation_id",
        "inconsistent_invocation_id",
        "missing_harness_id",
        "missing_harness_version",
        "invalid_envelope_status",
        "invalid_receipt_status",
        "invalid_harness_result_class",
        "invalid_provider_lane",
        "minimax_metadata_required",
        "permission_posture_inconsistent",
        "receipt_mismatch",
        "result_receipt_mismatch",
        "harness_result_mismatch",
        "missing_receipt_id",
        "missing_harness_result_id",
        "missing_artifact_reference",
        "malformed_command_bus_linkage",
        "authorization_denied",
        "policy_envelope_mismatch",
        "missing_provider_id",
        "missing_model_id",
        "actual_identity_missing",
        "provider_identity_mismatch",
        "model_identity_mismatch",
        "harness_identity_mismatch",
        "mutation_scope_violation",
        "git_mutation_violation",
        "read_only_violation",
        "adapter_execution_failure",
        "credential_material_rejected",
    }

    assert ExecutorEscalationKind.NEEDS_CLARIFICATION.value == "needs_clarification"
    assert ExecutorEscalationKind.NEEDS_PERMISSION.value == "needs_permission"
    assert ExecutorEscalationKind.BLOCKED.value == "blocked"
    assert ExecutorEscalationKind.NEEDS_REVIEW.value == "needs_review"
    assert ExecutorEscalationKind.TOOLING_LIMIT.value == "tooling_limit"
    assert EXECUTOR_ESCALATION_KINDS == {
        "needs_clarification",
        "needs_permission",
        "blocked",
        "needs_review",
        "tooling_limit",
    }

    assert ExecutorAuthMode.DIRECT_PROVIDER.value == "direct_provider"
    assert ExecutorAuthMode.LOCAL_MODEL.value == "local_model"
    assert ExecutorAuthMode.GATEWAY_BASE_URL.value == "gateway_base_url"
    assert EXECUTOR_AUTH_MODES == {
        "direct_provider",
        "local_model",
        "gateway_base_url",
    }

    assert ExecutorEventType.PROGRESS.value == "executor.progress"
    assert ExecutorEventType.ESCALATION.value == "executor.escalation"
    assert ExecutorEventType.COMPLETED.value == "executor.completed"
    assert ExecutorEventType.FAILED.value == "executor.failed"
    assert ExecutorEventType.CANCELLED.value == "executor.cancelled"
    assert EXECUTOR_EVENT_TYPES == {
        "executor.progress",
        "executor.escalation",
        "executor.completed",
        "executor.failed",
        "executor.cancelled",
    }

    assert ExecutorEscalationKind.NEEDS_CLARIFICATION.value == "needs_clarification"
    assert ExecutorEscalationKind.NEEDS_PERMISSION.value == "needs_permission"
    assert ExecutorEscalationKind.BLOCKED.value == "blocked"
    assert ExecutorEscalationKind.NEEDS_REVIEW.value == "needs_review"
    assert ExecutorEscalationKind.TOOLING_LIMIT.value == "tooling_limit"
    assert EXECUTOR_ESCALATION_KINDS == {
        "needs_clarification",
        "needs_permission",
        "blocked",
        "needs_review",
        "tooling_limit",
    }


def test_delegation_event_tokens() -> None:
    assert DelegationEventType.CREATED.value == "delegation.created"
    assert DelegationEventType.RUNNING.value == "delegation.running"
    assert DelegationEventType.PROGRESS.value == "delegation.progress"
    assert DelegationEventType.COMPLETED.value == "delegation.completed"
    assert DelegationEventType.FAILED.value == "delegation.failed"
    assert DelegationEventType.CANCELLED.value == "delegation.cancelled"
    assert DelegationEventType.CREATED.value in DELEGATION_EVENT_TYPES
    assert DELEGATION_TERMINAL_EVENT_TYPES == {
        "delegation.completed",
        "delegation.failed",
        "delegation.cancelled",
    }


def test_error_code_tokens() -> None:
    assert (
        ErrorCode.MIXED_PRINCIPAL_CREDENTIALS.value
        == "mixed_principal_credentials"
    )
    assert ErrorCode.MIXED_PRINCIPAL_CREDENTIALS.value in ERROR_CODES
    assert ErrorCode.ACCOUNT_SESSION_INVALID.value == "ACCOUNT_SESSION_INVALID"
    assert ACCOUNT_AUTH_FAILURE_HEADER == "X-Guardian-Auth-Failure"
    assert ErrorCode.QUEUE_ENQUEUE_FAILED.value == "QUEUE_ENQUEUE_FAILED"
    assert (
        ErrorCode.CHAT_COMPLETE_ENQUEUE_FAILED.value == "CHAT_COMPLETE_ENQUEUE_FAILED"
    )
    assert ErrorCode.VALIDATION_FAILED.value == "VALIDATION_FAILED"
    assert (
        ErrorCode.DIRTY_WORKTREE_PRECHECK_FAILED.value
        == "DIRTY_WORKTREE_PRECHECK_FAILED"
    )
    assert ErrorCode.MUTATION_SCOPE_VIOLATION.value == "MUTATION_SCOPE_VIOLATION"
    assert ErrorCode.MUTATION_SCOPE_UNVERIFIED.value == "MUTATION_SCOPE_UNVERIFIED"
    assert ErrorCode.TASK_EVENT_PUBLISH_FAILED.value == "TASK_EVENT_PUBLISH_FAILED"
    assert (
        ErrorCode.CHAT_COMPLETE_TASK_CREATED_EVENT_FAILED.value
        == "CHAT_COMPLETE_TASK_CREATED_EVENT_FAILED"
    )
    assert ErrorCode.VALIDATION_FAILED.value == "VALIDATION_FAILED"
    assert ErrorCode.CODING_ADAPTER_NOT_FOUND.value == "CODING_ADAPTER_NOT_FOUND"
    assert (
        ErrorCode.CHAT_COMPLETE_IMAGE_VISION_UNSUPPORTED.value
        == "CHAT_COMPLETE_IMAGE_VISION_UNSUPPORTED"
    )
    assert (
        ErrorCode.CHAT_COMPLETE_IMAGE_PAYLOAD_MISSING.value
        == "CHAT_COMPLETE_IMAGE_PAYLOAD_MISSING"
    )
    assert (
        ErrorCode.DELEGATION_EXECUTOR_UNSUPPORTED.value
        == "DELEGATION_EXECUTOR_UNSUPPORTED"
    )
    assert (
        ErrorCode.DELEGATION_EXECUTOR_NOT_FOUND.value == "DELEGATION_EXECUTOR_NOT_FOUND"
    )
    assert ErrorCode.DELEGATION_EXECUTOR_TIMEOUT.value == "DELEGATION_EXECUTOR_TIMEOUT"
    assert (
        ErrorCode.DELEGATION_EXECUTOR_NONZERO_EXIT.value
        == "DELEGATION_EXECUTOR_NONZERO_EXIT"
    )
    assert (
        ErrorCode.DELEGATION_EXECUTOR_SPAWN_FAILED.value
        == "DELEGATION_EXECUTOR_SPAWN_FAILED"
    )
    assert ErrorCode.WORKTREE_LEASE_REQUIRED.value == "WORKTREE_LEASE_REQUIRED"
    assert ErrorCode.WORKTREE_LEASE_NOT_FOUND.value == "WORKTREE_LEASE_NOT_FOUND"
    assert ErrorCode.WORKTREE_LEASE_NOT_ACTIVE.value == "WORKTREE_LEASE_NOT_ACTIVE"
    assert ErrorCode.WORKTREE_LEASE_INVALID.value == "WORKTREE_LEASE_INVALID"
    assert (
        ErrorCode.WORKTREE_LEASE_PATH_UNAVAILABLE.value
        == "WORKTREE_LEASE_PATH_UNAVAILABLE"
    )
    assert (
        ErrorCode.WORKTREE_LEASE_HEARTBEAT_FAILED.value
        == "WORKTREE_LEASE_HEARTBEAT_FAILED"
    )
    assert (
        ErrorCode.WORKTREE_ISOLATION_UNAVAILABLE.value
        == "WORKTREE_ISOLATION_UNAVAILABLE"
    )
    assert ErrorCode.WORKTREE_CREATE_FAILED.value == "WORKTREE_CREATE_FAILED"
    assert ErrorCode.WORKTREE_CLEANUP_FAILED.value == "WORKTREE_CLEANUP_FAILED"
    assert (
        ErrorCode.PATCH_ARTIFACT_GENERATION_FAILED.value
        == "PATCH_ARTIFACT_GENERATION_FAILED"
    )
    assert ErrorCode.PATCH_ARTIFACT_WRITE_FAILED.value == "PATCH_ARTIFACT_WRITE_FAILED"
    assert ErrorCode.GIT_WORKTREE_REQUIRED.value == "GIT_WORKTREE_REQUIRED"
    assert ErrorCode.GIT_WORKTREE_INVALID.value == "GIT_WORKTREE_INVALID"
    assert ErrorCode.GIT_NO_CHANGES_TO_COMMIT.value == "GIT_NO_CHANGES_TO_COMMIT"
    assert ErrorCode.GIT_COMMIT_FAILED.value == "GIT_COMMIT_FAILED"
    assert ErrorCode.GIT_COMMIT_CREATED.value == "GIT_COMMIT_CREATED"
    assert ErrorCode.WORK_ORDER_NOT_FOUND.value == "WORK_ORDER_NOT_FOUND"
    assert ErrorCode.WORK_ORDER_INVALID.value == "WORK_ORDER_INVALID"
    assert ErrorCode.WORK_ORDER_INVALID_STATUS.value == "WORK_ORDER_INVALID_STATUS"
    assert (
        ErrorCode.WORK_ORDER_INVALID_TRANSITION.value == "WORK_ORDER_INVALID_TRANSITION"
    )
    assert ErrorCode.CAMPAIGN_GOAL_NOT_FOUND.value == "CAMPAIGN_GOAL_NOT_FOUND"
    assert ErrorCode.CAMPAIGN_GOAL_INVALID.value == "CAMPAIGN_GOAL_INVALID"
    assert ErrorCode.CAMPAIGN_NOT_FOUND.value == "CAMPAIGN_NOT_FOUND"
    assert ErrorCode.CAMPAIGN_INVALID.value == "CAMPAIGN_INVALID"
    assert (
        ErrorCode.CAMPAIGN_EXECUTION_ATTEMPT_INVALID.value
        == "CAMPAIGN_EXECUTION_ATTEMPT_INVALID"
    )
    assert ERROR_CODES == {
        "command_bus_idempotency_conflict",
        "mixed_principal_credentials",
        "ACCOUNT_SESSION_INVALID",
        "CHAT_ACCEPTED_TASK_DEADLINE_EXCEEDED",
        "CHAT_ACCEPTED_TASK_ORPHANED",
        "QUEUE_ENQUEUE_FAILED",
        "CHAT_COMPLETE_ENQUEUE_FAILED",
        "TASK_EVENT_PUBLISH_FAILED",
        "VALIDATION_FAILED",
        "CHAT_COMPLETE_TASK_CREATED_EVENT_FAILED",
        "VALIDATION_FAILED",
        "CODING_ADAPTER_NOT_FOUND",
        "CHAT_COMPLETE_IMAGE_VISION_UNSUPPORTED",
        "CHAT_COMPLETE_IMAGE_PAYLOAD_MISSING",
        "DELEGATION_EXECUTOR_UNSUPPORTED",
        "DELEGATION_EXECUTOR_NOT_FOUND",
        "DELEGATION_EXECUTOR_TIMEOUT",
        "DELEGATION_EXECUTOR_NONZERO_EXIT",
        "DELEGATION_EXECUTOR_SPAWN_FAILED",
        "DELEGATION_EXECUTION_INTERFACE_UNSUPPORTED",
        "DELEGATION_EXECUTOR_CANCELLED",
        "CODEX_APP_SERVER_PROTOCOL_ERROR",
        "CODEX_APP_SERVER_REQUEST_FAILED",
        "CODEX_APP_SERVER_TURN_FAILED",
        "CODEX_APP_SERVER_UNSUPPORTED_INTERACTION",
        "CODEX_APP_SERVER_SHUTDOWN_FAILED",
        "WORKTREE_LEASE_REQUIRED",
        "WORKTREE_LEASE_NOT_FOUND",
        "WORKTREE_LEASE_NOT_ACTIVE",
        "WORKTREE_LEASE_INVALID",
        "WORKTREE_LEASE_PATH_UNAVAILABLE",
        "WORKTREE_LEASE_HEARTBEAT_FAILED",
        "WORKTREE_ISOLATION_UNAVAILABLE",
        "WORKTREE_CREATE_FAILED",
        "WORKTREE_CLEANUP_FAILED",
        "PATCH_ARTIFACT_GENERATION_FAILED",
        "PATCH_ARTIFACT_WRITE_FAILED",
        "DIRTY_WORKTREE_PRECHECK_FAILED",
        "MUTATION_SCOPE_VIOLATION",
        "MUTATION_SCOPE_UNVERIFIED",
        "GIT_WORKTREE_REQUIRED",
        "GIT_WORKTREE_INVALID",
        "GIT_NO_CHANGES_TO_COMMIT",
        "GIT_COMMIT_FAILED",
        "GIT_COMMIT_CREATED",
        "WORK_ORDER_NOT_FOUND",
        "WORK_ORDER_INVALID",
        "WORK_ORDER_INVALID_STATUS",
        "WORK_ORDER_INVALID_TRANSITION",
        "CAMPAIGN_GOAL_NOT_FOUND",
        "CAMPAIGN_GOAL_INVALID",
        "CAMPAIGN_NOT_FOUND",
        "CAMPAIGN_INVALID",
        "CAMPAIGN_EXECUTION_ATTEMPT_INVALID",
    }


def test_orchestrator_decision_tokens() -> None:
    assert OrchestratorDecisionToken.RECOMMEND.value == "recommend"
    assert OrchestratorDecisionToken.SKIP.value == "skip"
    assert OrchestratorDecisionToken.BLOCKED.value == "blocked"
    assert OrchestratorDecisionToken.RECOMMENDATION_ONLY.value == "recommendation_only"
    assert ORCHESTRATOR_DECISION_TOKENS == {
        "recommend",
        "skip",
        "blocked",
        "recommendation_only",
    }


def test_orchestrator_reason_code_tokens() -> None:
    assert (
        OrchestratorReasonCode.DEPENDENCY_NOT_SATISFIED.value
        == "DEPENDENCY_NOT_SATISFIED"
    )
    assert OrchestratorReasonCode.ACTIVE_LEASE_CONFLICT.value == "ACTIVE_LEASE_CONFLICT"
    assert OrchestratorReasonCode.FILE_SCOPE_CONFLICT.value == "FILE_SCOPE_CONFLICT"
    assert OrchestratorReasonCode.STATUS_NOT_READY.value == "STATUS_NOT_READY"
    assert OrchestratorReasonCode.HUMAN_REVIEW_REQUIRED.value == "HUMAN_REVIEW_REQUIRED"
    assert OrchestratorReasonCode.AMBIGUOUS_STATE.value == "AMBIGUOUS_STATE"
    assert OrchestratorReasonCode.READY_FOR_DISPATCH.value == "READY_FOR_DISPATCH"
    assert ORCHESTRATOR_REASON_CODES == {
        "DEPENDENCY_NOT_SATISFIED",
        "ACTIVE_LEASE_CONFLICT",
        "FILE_SCOPE_CONFLICT",
        "STATUS_NOT_READY",
        "HUMAN_REVIEW_REQUIRED",
        "AMBIGUOUS_STATE",
        "READY_FOR_DISPATCH",
    }


def test_delegation_summary_outcome_token() -> None:
    assert DELEGATION_SUMMARY_OUTCOME_TYPE == "task_summary"


def test_embedding_lifecycle_tokens() -> None:
    assert EmbeddingLifecycleStatus.PENDING.value == "pending"
    assert EmbeddingLifecycleStatus.PROCESSING.value == "processing"
    assert EmbeddingLifecycleStatus.READY.value == "ready"
    assert EmbeddingLifecycleStatus.FAILED.value == "failed"
    assert EMBEDDING_LIFECYCLE_STATUSES == {
        "pending",
        "processing",
        "ready",
        "failed",
    }


def test_persona_subject_lifecycle_tokens() -> None:
    assert PersonaSubjectLifecycle.ACTIVE.value == "active"
    assert PersonaSubjectLifecycle.RETIRED.value == "retired"
    assert {lifecycle.value for lifecycle in PersonaSubjectLifecycle} == {
        "active",
        "retired",
    }


def test_project_memory_policy_tokens() -> None:
    assert PROJECT_MEMORY_POLICY_VERSION == 1
    assert {mode.value for mode in ProjectMemoryPolicyMode} == {
        "global",
        "project_only",
    }
    assert {code.value for code in ProjectMemoryPolicyErrorCode} == {
        "project_memory_policy_invalid",
        "project_memory_policy_unavailable",
        "project_memory_policy_project_not_found",
        "project_memory_policy_project_archived",
        "project_memory_policy_revision_conflict",
    }


def test_memory_semantic_species_tokens() -> None:
    """UMS-03B: canonical serialized spellings for the three frozen species.

    These values are exactly the spellings frozen by UMS-03A-A in
    §4.8 of the Unified Memory Store Contract. They are the closed
    canonical serialization; no aliases are accepted.
    """

    assert MemorySemanticSpecies.EPISODIC_SEMANTIC_MEMORY.value == (
        "episodic_semantic_memory"
    )
    assert MemorySemanticSpecies.VERIFIED_PERSONAL_FACT.value == (
        "verified_personal_fact"
    )
    assert MemorySemanticSpecies.CANDIDATE_UNREVIEWED_FACT.value == (
        "candidate_unreviewed_fact"
    )
    assert {species.value for species in MemorySemanticSpecies} == {
        "episodic_semantic_memory",
        "verified_personal_fact",
        "candidate_unreviewed_fact",
    }
    assert MEMORY_SEMANTIC_SPECIES_VALUES == {
        "episodic_semantic_memory",
        "verified_personal_fact",
        "candidate_unreviewed_fact",
    }
    # Aliases are explicitly not canonical.
    assert "episodic_memory" not in MEMORY_SEMANTIC_SPECIES_VALUES
    assert "semantic_memory" not in MEMORY_SEMANTIC_SPECIES_VALUES
    assert "candidate_fact" not in MEMORY_SEMANTIC_SPECIES_VALUES
    assert "unreviewed_fact" not in MEMORY_SEMANTIC_SPECIES_VALUES


def test_memory_persona_link_kind_tokens() -> None:
    """UMS-03B: canonical typed stable-Persona attribution relationships.

    These values express attribution only, never ownership. They were
    frozen by UMS-02A and re-affirmed in UMS-03A §4.3 and §4.9. They
    are unchanged by UMS-03B.
    """

    assert MemoryPersonaLinkKind.CAPTURED_UNDER.value == "captured_under"
    assert MemoryPersonaLinkKind.SUGGESTED_BY.value == "suggested_by"
    assert MemoryPersonaLinkKind.ASSOCIATED_WITH.value == "associated_with"
    assert {kind.value for kind in MemoryPersonaLinkKind} == {
        "captured_under",
        "suggested_by",
        "associated_with",
    }
    assert MEMORY_PERSONA_LINK_KIND_VALUES == {
        "captured_under",
        "suggested_by",
        "associated_with",
    }


def test_legacy_loop_stop_tokens() -> None:
    assert LoopStopReason.MODEL_FINAL_ANSWER.value == "model_final_answer"
    assert LoopStopReason.TOOL_TURN_COMPLETED.value == "tool_turn_completed"
    assert LoopStopReason.TOOL_TURN_BLOCKED.value == "tool_turn_blocked"
    assert LoopStopReason.TOOL_TURN_FAILED.value == "tool_turn_failed"
    assert LoopStopReason.TOOL_TURN_MALFORMED.value == "tool_turn_malformed"
    assert LoopStopReason.TOOL_TURN_LIMIT_REACHED.value == "tool_turn_limit_reached"
    assert LOOP_STOP_REASONS == {
        "model_final_answer",
        "tool_turn_completed",
        "tool_turn_blocked",
        "tool_turn_failed",
        "tool_turn_malformed",
        "tool_turn_limit_reached",
    }


def test_chat_event_type_tokens() -> None:
    """Canonical chat lifecycle event tokens."""
    from guardian.protocol_tokens import CHAT_EVENT_TYPES, ChatEventType

    assert ChatEventType.ORPHANED_TURN_RECOVERED.value == "chat.orphaned_turn_recovered"
    assert ChatEventType.THREAD_CREATED.value == "thread.created"
    assert CHAT_EVENT_TYPES == {
        "chat.orphaned_turn_recovered",
        "thread.created",
    }


def test_remote_recall_source_kind_tokens() -> None:
    assert RemoteRecallSourceKind.GROQ_WEB_SEARCH.value == "groq_web_search"
    assert RemoteRecallSourceKind.WIKIPEDIA.value == "wikipedia"
    assert RemoteRecallSourceKind.ARXIV.value == "arxiv"
    assert RemoteRecallSourceKind.SEMANTIC_SCHOLAR.value == "semantic_scholar"
    assert RemoteRecallSourceKind.BRAVE_SEARCH.value == "brave_search"
    assert RemoteRecallSourceKind.GOOGLE_CUSTOM_SEARCH.value == "google_custom_search"
    assert RemoteRecallSourceKind.LOCAL_PRIVATE_INDEX.value == ("local_private_index")
    assert REMOTE_RECALL_SOURCE_KINDS == {
        "groq_web_search",
        "wikipedia",
        "arxiv",
        "semantic_scholar",
        "brave_search",
        "google_custom_search",
        "local_private_index",
    }


def test_web_evidence_gate_decision_tokens() -> None:
    assert (
        WebEvidenceGateDecision.ELIGIBLE_FOR_SYNTHESIS.value == "eligible_for_synthesis"
    )
    assert WebEvidenceGateDecision.BLOCKED.value == "blocked"
    assert WebEvidenceGateDecision.NEEDS_HUMAN_REVIEW.value == ("needs_human_review")
    assert WEB_EVIDENCE_GATE_DECISIONS == {
        "eligible_for_synthesis",
        "blocked",
        "needs_human_review",
    }


def test_remote_recall_failure_reason_tokens() -> None:
    assert RemoteRecallFailureReason.DISABLED.value == "disabled"
    assert RemoteRecallFailureReason.LOCAL_ONLY_MODE.value == "local_only_mode"
    assert (
        RemoteRecallFailureReason.NOT_GLOBAL_SEARCH_POSTURE.value
        == "not_global_search_posture"
    )
    assert (
        RemoteRecallFailureReason.PROVIDER_NOT_CONFIGURED.value
        == "provider_not_configured"
    )
    assert (
        RemoteRecallFailureReason.PROVIDER_UNAUTHORIZED.value == "provider_unauthorized"
    )
    assert RemoteRecallFailureReason.EGRESS_BLOCKED.value == "egress_blocked"
    assert RemoteRecallFailureReason.AUTH_REQUIRED.value == "auth_required"
    assert (
        RemoteRecallFailureReason.PROVIDER_UNAVAILABLE.value == "provider_unavailable"
    )
    assert RemoteRecallFailureReason.EMPTY_RESULT_SET.value == "empty_result_set"
    assert (
        RemoteRecallFailureReason.SAFETY_SCREEN_BLOCKED.value == "safety_screen_blocked"
    )
    assert (
        RemoteRecallFailureReason.NORMALIZATION_FAILED.value == "normalization_failed"
    )
    assert RemoteRecallFailureReason.ADAPTER_ERROR.value == "adapter_error"
    assert REMOTE_RECALL_FAILURE_REASONS == {
        "disabled",
        "local_only_mode",
        "not_global_search_posture",
        "provider_not_configured",
        "provider_unauthorized",
        "egress_blocked",
        "auth_required",
        "provider_unavailable",
        "empty_result_set",
        "safety_screen_blocked",
        "normalization_failed",
        "adapter_error",
    }


def test_remote_recall_trace_event_tokens() -> None:
    assert RemoteRecallTraceEvent.INVOKED.value == "remote_recall.invoked"
    assert RemoteRecallTraceEvent.SKIPPED.value == "remote_recall.skipped"
    assert RemoteRecallTraceEvent.BLOCKED.value == "remote_recall.blocked"
    assert RemoteRecallTraceEvent.COMPLETED.value == "remote_recall.completed"
    assert REMOTE_RECALL_TRACE_EVENTS == {
        "remote_recall.invoked",
        "remote_recall.skipped",
        "remote_recall.blocked",
        "remote_recall.completed",
    }


def test_accepted_chat_deadline_error_token():
    assert ErrorCode.CHAT_ACCEPTED_TASK_DEADLINE_EXCEEDED.value == "CHAT_ACCEPTED_TASK_DEADLINE_EXCEEDED"


def test_chat_orphan_failure_is_distinct_from_controlled_deadline() -> None:
    assert ErrorCode.CHAT_ACCEPTED_TASK_ORPHANED.value == "CHAT_ACCEPTED_TASK_ORPHANED"
    assert ErrorCode.CHAT_ACCEPTED_TASK_ORPHANED.value in ERROR_CODES
    assert (
        ErrorCode.CHAT_ACCEPTED_TASK_ORPHANED
        != ErrorCode.CHAT_ACCEPTED_TASK_DEADLINE_EXCEEDED
    )
