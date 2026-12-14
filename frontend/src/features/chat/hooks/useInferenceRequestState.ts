import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { GuardianEventSource } from "@/lib/guardianEventSource";
import api, { buildAuthenticatedFetchInit } from "@/lib/api";
import {
  ACCEPTED_TASK_DEADLINE_DETAIL_TEXT,
  ACCEPTED_TASK_ORPHAN_DETAIL_TEXT,
  isAcceptedTaskOrphanFailure,
  isRetryableAcceptedTaskFailure,
  describeTaskFailureDetailText,
  getToolCommandFailureReason,
  isAcceptedTaskDeadlineFailure,
} from "@/features/chat/requestFailurePresentation";
import {
  CHAT_REQUEST_STATES,
  TOOL_LOOP_STOP_REASONS,
  TOOL_TURN_STATES,
  type ToolCommandFailureReason,
} from "@/contracts/runtimeTokens";
import {
  createIdleInferenceRequestState,
  isActiveInferencePhase,
  type InferenceLatencyMetric,
  type ComposerInferenceMode,
  type InferenceRequestState,
} from "@/types/inference";

type TaskLifecycleState =
  (typeof TASK_LIFECYCLE_STATE)[keyof typeof TASK_LIFECYCLE_STATE];

type StartInferenceRequestInput = {
  threadId: number;
  providerId: string | null;
  modelId: string | null;
  mode: ComposerInferenceMode;
};

const TASK_LIFECYCLE_STATE = {
  QUEUED: "QUEUED",
  AWAITING_MODEL: "AWAITING_MODEL",
  AWAITING_FIRST_TOKEN: "AWAITING_FIRST_TOKEN",
  STREAMING: "STREAMING",
  COMPLETED: "COMPLETED",
  FAILED: "FAILED",
  CANCELLED: "CANCELLED",
} as const;

const INFERENCE_LIFECYCLE_STATE = {
  IDLE: "idle",
  QUEUED: "queued",
  AWAITING_MODEL: "awaiting_model",
  AWAITING_FIRST_TOKEN: "awaiting_first_token",
  STREAMING: "streaming",
  COMPLETED: "completed",
  PROVIDER_ERROR: "provider_error",
  // Presentation of a failed tool turn; does not assign request retryability.
  TOOL_FAILED: TOOL_TURN_STATES.FAILED,
  FAILED_RETRYABLE: CHAT_REQUEST_STATES.FAILED_RETRYABLE,
  DEGRADED: "degraded",
  CANCELLED: "cancelled",
} as const;

const INFERENCE_STATUS_TEXT = {
  QUEUED: "Queued…",
  WARMING_MODEL: "Warming model…",
  WAITING_FOR_FIRST_TOKEN: "Waiting for first token…",
  GENERATING: "Generating…",
  PROVIDER_ERROR: "Provider error…",
  PROVIDER_DEGRADED: "Provider degraded…",
} as const;

const INFERENCE_DETAIL_TEXT = {
  QUEUED: "Guardian is preparing a response.",
  SUBMITTING_TURN: "Submitting your turn to Guardian.",
  WARMING_MODEL: "Guardian is warming the selected model.",
  WAITING_FOR_FIRST_TOKEN: "Guardian is waiting for the first response chunk.",
  STREAMING: "Output is arriving now.",
  COMPLETED: "Guardian finished responding.",
  COMPLETED_AND_SAVED: "Guardian finished and saved the response.",
  PROVIDER_ERROR: "Provider error: Guardian could not finish this turn.",
  CANCELLED: "The current response was stopped.",
  CANCELLED_ACTIVE: "The current response was cancelled.",
  CANCEL_THINKING: "Cancelling the current reasoning pass…",
  CANCEL_RESPONSE: "Cancelling the current response…",
  CANCEL_FAILED: "The stop request could not be confirmed. Continuing to observe the task.",
  DEGRADED_STREAMING:
    "Provider visibility is degraded; still waiting for the next stream event.",
  DEGRADED_TERMINAL:
    "Provider visibility is degraded; still waiting for a terminal task event.",
} as const;

function isExplicitDegradedState(state: Pick<InferenceRequestState, "statusText" | "detailText">): boolean {
  return (
    state.statusText === INFERENCE_STATUS_TEXT.PROVIDER_DEGRADED ||
    state.detailText === INFERENCE_DETAIL_TEXT.DEGRADED_STREAMING ||
    state.detailText === INFERENCE_DETAIL_TEXT.DEGRADED_TERMINAL
  );
}

function buildDelayedLifecycleKey(
  state: Pick<InferenceRequestState, "threadId" | "taskId">,
  snapshot: Pick<InferenceLifecycleSnapshot, "canonicalState" | "delayDetailText" | "timings">
): string {
  return [
    state.threadId ?? "null",
    state.taskId ?? "null",
    snapshot.canonicalState,
    snapshot.delayDetailText,
    snapshot.timings.sendElapsedMs ?? "na",
    snapshot.timings.firstLifecycleEvidenceMs ?? "na",
    snapshot.timings.firstTokenMs ?? "na",
  ].join("|");
}

function parseTaskEventPayload(event: Event): Record<string, unknown> | null {
  const message = event as MessageEvent<string>;
  const raw = typeof message.data === "string" ? message.data.trim() : "";
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed)
      ? (parsed as Record<string, unknown>)
      : null;
  } catch {
    return null;
  }
}

function normalizeTaskLifecycleState(
  value: unknown
): TaskLifecycleState | null {
  const normalized = String(value ?? "")
    .trim()
    .toUpperCase()
    .replace(/[\s-]+/g, "_");
  switch (normalized) {
    case TASK_LIFECYCLE_STATE.QUEUED:
    case TASK_LIFECYCLE_STATE.AWAITING_MODEL:
    case TASK_LIFECYCLE_STATE.AWAITING_FIRST_TOKEN:
    case TASK_LIFECYCLE_STATE.STREAMING:
    case TASK_LIFECYCLE_STATE.COMPLETED:
    case TASK_LIFECYCLE_STATE.FAILED:
    case TASK_LIFECYCLE_STATE.CANCELLED:
      return normalized;
    default:
      return null;
  }
}

function getTaskEventThreadId(payload: Record<string, unknown> | null): number | null {
  const threadId = Number(payload?.thread_id ?? payload?.threadId ?? payload?.threadID);
  return Number.isFinite(threadId) ? threadId : null;
}

function getTaskEventTaskId(payload: Record<string, unknown> | null): string | null {
  const value = String(payload?.task_id ?? payload?.taskId ?? "").trim();
  return value.length > 0 ? value : null;
}

const TIMING_FIELD_MAPPINGS = [
  ["queuedAt", "queued_at"],
  ["awaitingModelAt", "awaiting_model_at"],
  ["awaitingFirstTokenAt", "awaiting_first_token_at"],
  ["firstTokenAt", "first_token_at"],
  ["firstOutputAt", "first_output_at"],
  ["completedAt", "completed_at"],
] as const satisfies ReadonlyArray<
  readonly [keyof Pick<
    InferenceRequestState,
    | "queuedAt"
    | "awaitingModelAt"
    | "awaitingFirstTokenAt"
    | "firstTokenAt"
    | "firstOutputAt"
    | "completedAt"
  >, string]
>;

type TimingFieldKey = (typeof TIMING_FIELD_MAPPINGS)[number][0];

function normalizeTimingStamp(value: unknown): string | null {
  if (typeof value === "string") {
    const trimmed = value.trim();
    return trimmed.length > 0 ? trimmed : null;
  }
  if (typeof value === "number" && Number.isFinite(value)) {
    const date = new Date(value);
    return Number.isFinite(date.getTime()) ? date.toISOString() : null;
  }
  return null;
}

function mergeTimingPatch(
  target: Partial<Record<TimingFieldKey, string | null>>,
  source: Record<string, unknown> | null | undefined,
  options: { overwrite?: boolean } = {}
): void {
  if (!source) return;
  const overwrite = Boolean(options.overwrite);
  for (const [stateKey, payloadKey] of TIMING_FIELD_MAPPINGS) {
    const normalized = normalizeTimingStamp(source[payloadKey] ?? source[stateKey]);
    if (normalized === null) {
      continue;
    }
    if (overwrite || target[stateKey] == null) {
      target[stateKey] = normalized;
    }
  }
}

function extractTimingPatch(
  payload: Record<string, unknown> | null
): Partial<InferenceRequestState> {
  const patch: Partial<Record<TimingFieldKey, string | null>> = {};
  const trace =
    payload?.trace && typeof payload.trace === "object" && !Array.isArray(payload.trace)
      ? (payload.trace as Record<string, unknown>)
      : null;
  mergeTimingPatch(patch, trace);
  mergeTimingPatch(patch, payload, { overwrite: true });
  return patch;
}

function parseTimestampMs(value: string | null | undefined): number | null {
  if (typeof value !== "string") return null;
  const parsed = Date.parse(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function formatLatencyDuration(milliseconds: number): string {
  if (!Number.isFinite(milliseconds) || milliseconds < 0) {
    return "0ms";
  }
  if (milliseconds < 1000) {
    return `${Math.round(milliseconds)}ms`;
  }
  const seconds = milliseconds / 1000;
  const precision = seconds < 10 ? 1 : 0;
  return `${seconds.toFixed(precision)}s`;
}

export const INFERENCE_SLOW_PATH_MS = 15_000;

type InferenceLifecycleState =
  (typeof INFERENCE_LIFECYCLE_STATE)[keyof typeof INFERENCE_LIFECYCLE_STATE];

type InferenceLifecycleSnapshot = {
  canonicalState: InferenceLifecycleState;
  isDelayed: boolean;
  delayDetailText: string | null;
  timings: {
    sendElapsedMs: number | null;
    firstLifecycleEvidenceMs: number | null;
    firstTokenMs: number | null;
    terminalMs: number | null;
  };
  evidence: {
    hasTaskId: boolean;
    hasQueuedAt: boolean;
    hasAwaitingModelAt: boolean;
    hasAwaitingFirstTokenAt: boolean;
    hasFirstTokenAt: boolean;
    hasFirstOutputAt: boolean;
    hasCompletedAt: boolean;
    hasErrorText: boolean;
  };
};

type LifecycleTimingState = Pick<
  InferenceRequestState,
  | "phase"
  | "threadId"
  | "taskId"
  | "startedAt"
  | "updatedAt"
  | "providerId"
  | "modelId"
  | "mode"
  | "statusText"
  | "detailText"
  | "errorText"
  | "failureCode"
  | "toolLoopStopReason"
  | "durableFailureOnly"
  | "queuedAt"
  | "awaitingModelAt"
  | "awaitingFirstTokenAt"
  | "firstTokenAt"
  | "firstOutputAt"
  | "completedAt"
>;

function buildDelayedDetailText(
  state: Pick<LifecycleTimingState, "taskId">,
  canonicalState: Exclude<
    InferenceLifecycleState,
    "idle" | "completed" | "provider_error" | "failed" | "failed_retryable" | "degraded" | "cancelled"
  >,
  sendElapsedMs: number
): string {
  const elapsed = formatLatencyDuration(sendElapsedMs);
  switch (canonicalState) {
    case INFERENCE_LIFECYCLE_STATE.QUEUED:
      return state.taskId
        ? `Task accepted; still waiting for lifecycle evidence after ${elapsed}.`
        : `No lifecycle evidence yet after ${elapsed}; still waiting for task acknowledgement.`;
    case INFERENCE_LIFECYCLE_STATE.AWAITING_MODEL:
      return `Task acknowledged; the model is still warming up after ${elapsed}.`;
    case INFERENCE_LIFECYCLE_STATE.AWAITING_FIRST_TOKEN:
      return `Model accepted the request; still waiting for the first token after ${elapsed}.`;
    case INFERENCE_LIFECYCLE_STATE.STREAMING:
      return `Assistant output is still streaming after ${elapsed}.`;
  }
}

export function describeInferenceRequestState(
  state: LifecycleTimingState,
  now = Date.now()
): InferenceLifecycleSnapshot {
  const queuedAtMs = parseTimestampMs(state.queuedAt);
  const awaitingModelAtMs = parseTimestampMs(state.awaitingModelAt);
  const awaitingFirstTokenAtMs = parseTimestampMs(state.awaitingFirstTokenAt);
  const firstTokenAtMs = parseTimestampMs(state.firstTokenAt);
  const firstOutputAtMs = parseTimestampMs(state.firstOutputAt);
  const completedAtMs = parseTimestampMs(state.completedAt);
  const startedAtMs =
    typeof state.startedAt === "number" && Number.isFinite(state.startedAt)
      ? state.startedAt
      : null;

  const firstLifecycleEvidenceAtMs =
    queuedAtMs ??
    awaitingModelAtMs ??
    awaitingFirstTokenAtMs ??
    firstTokenAtMs ??
    firstOutputAtMs ??
    (state.taskId != null &&
    typeof state.updatedAt === "number" &&
    Number.isFinite(state.updatedAt)
      ? state.updatedAt
      : null) ??
    completedAtMs;
  const firstVisibleProgressAtMs =
    firstTokenAtMs ??
    firstOutputAtMs ??
    (state.phase === "streaming" &&
    typeof state.updatedAt === "number" &&
    Number.isFinite(state.updatedAt)
      ? state.updatedAt
      : null);
  const sendElapsedMs =
    startedAtMs != null ? Math.max(0, now - startedAtMs) : null;
  const firstLifecycleEvidenceMs =
    startedAtMs != null && firstLifecycleEvidenceAtMs != null
      ? Math.max(0, firstLifecycleEvidenceAtMs - startedAtMs)
      : null;
  const firstTokenMs =
    startedAtMs != null && firstVisibleProgressAtMs != null
      ? Math.max(0, firstVisibleProgressAtMs - startedAtMs)
      : null;
  const terminalMs =
    startedAtMs != null && completedAtMs != null
      ? Math.max(0, completedAtMs - startedAtMs)
      : startedAtMs != null &&
          state.phase === "completed" &&
          typeof state.updatedAt === "number" &&
          Number.isFinite(state.updatedAt)
        ? Math.max(0, state.updatedAt - startedAtMs)
      : null;

  const evidence = {
    hasTaskId: Boolean(state.taskId),
    hasQueuedAt: queuedAtMs != null,
    hasAwaitingModelAt: awaitingModelAtMs != null,
    hasAwaitingFirstTokenAt: awaitingFirstTokenAtMs != null,
    hasFirstTokenAt: firstTokenAtMs != null,
    hasFirstOutputAt: firstOutputAtMs != null,
    hasCompletedAt: completedAtMs != null,
    hasErrorText: Boolean(state.errorText),
  };

  let canonicalState: InferenceLifecycleState = INFERENCE_LIFECYCLE_STATE.IDLE;
  // completed_at records terminal timing for failures and cancellations too.
  if (state.phase === "failed" || state.errorText) {
    canonicalState = isRetryableAcceptedTaskFailure({
      failure_code: state.failureCode,
    })
      ? INFERENCE_LIFECYCLE_STATE.FAILED_RETRYABLE
      : state.durableFailureOnly || state.toolLoopStopReason
        ? INFERENCE_LIFECYCLE_STATE.TOOL_FAILED
        : INFERENCE_LIFECYCLE_STATE.PROVIDER_ERROR;
  } else if (state.phase === "cancelled") {
    canonicalState = INFERENCE_LIFECYCLE_STATE.CANCELLED;
  } else if (state.phase === "completed" || completedAtMs != null) {
    canonicalState = INFERENCE_LIFECYCLE_STATE.COMPLETED;
  } else if (isExplicitDegradedState(state)) {
    canonicalState = INFERENCE_LIFECYCLE_STATE.DEGRADED;
  } else if (state.phase === "streaming" || firstVisibleProgressAtMs != null) {
    canonicalState = INFERENCE_LIFECYCLE_STATE.STREAMING;
  } else if (awaitingFirstTokenAtMs != null) {
    canonicalState = INFERENCE_LIFECYCLE_STATE.AWAITING_FIRST_TOKEN;
  } else if (awaitingModelAtMs != null) {
    canonicalState = INFERENCE_LIFECYCLE_STATE.AWAITING_MODEL;
  } else if (queuedAtMs != null || state.taskId != null || startedAtMs != null) {
    canonicalState = INFERENCE_LIFECYCLE_STATE.QUEUED;
  }

  const isDelayed =
    sendElapsedMs != null &&
    sendElapsedMs >= INFERENCE_SLOW_PATH_MS &&
    canonicalState !== INFERENCE_LIFECYCLE_STATE.COMPLETED &&
    canonicalState !== INFERENCE_LIFECYCLE_STATE.PROVIDER_ERROR &&
    canonicalState !== INFERENCE_LIFECYCLE_STATE.TOOL_FAILED &&
    canonicalState !== INFERENCE_LIFECYCLE_STATE.FAILED_RETRYABLE &&
    canonicalState !== INFERENCE_LIFECYCLE_STATE.CANCELLED;

  const delayedState =
    canonicalState === INFERENCE_LIFECYCLE_STATE.QUEUED ||
    canonicalState === INFERENCE_LIFECYCLE_STATE.AWAITING_MODEL ||
    canonicalState === INFERENCE_LIFECYCLE_STATE.AWAITING_FIRST_TOKEN ||
    canonicalState === INFERENCE_LIFECYCLE_STATE.STREAMING
      ? canonicalState
      : null;

  return {
    canonicalState,
    isDelayed,
    delayDetailText:
      isDelayed && delayedState != null
        ? buildDelayedDetailText(state, delayedState, sendElapsedMs ?? 0)
        : null,
    timings: {
      sendElapsedMs,
      firstLifecycleEvidenceMs,
      firstTokenMs,
      terminalMs,
    },
    evidence,
  };
}

function logInferenceLifecycleAttribution(
  reason: string,
  state: LifecycleTimingState,
  snapshot: InferenceLifecycleSnapshot
): void {
  console.debug("[useInferenceRequestState] lifecycle attribution", {
    reason,
    canonicalState: snapshot.canonicalState,
    isDelayed: snapshot.isDelayed,
    delayDetailText: snapshot.delayDetailText,
    evidence: snapshot.evidence,
    timings: snapshot.timings,
    thresholdMs: INFERENCE_SLOW_PATH_MS,
    threadId: state.threadId,
    taskId: state.taskId,
    providerId: state.providerId,
    modelId: state.modelId,
    mode: state.mode,
    statusText: state.statusText,
    detailText: state.detailText,
    errorText: state.errorText,
    phase: state.phase,
  });
}

function deriveLatencyMetrics(
  state: Pick<
    InferenceRequestState,
    | "queuedAt"
    | "awaitingModelAt"
    | "awaitingFirstTokenAt"
    | "firstTokenAt"
    | "firstOutputAt"
    | "completedAt"
  >
): InferenceLatencyMetric[] {
  const queuedAtMs = parseTimestampMs(state.queuedAt);
  const awaitingModelAtMs = parseTimestampMs(state.awaitingModelAt);
  const awaitingFirstTokenAtMs = parseTimestampMs(state.awaitingFirstTokenAt);
  const firstTokenAtMs = parseTimestampMs(state.firstTokenAt);
  const firstOutputAtMs = parseTimestampMs(state.firstOutputAt);
  const completedAtMs = parseTimestampMs(state.completedAt);

  const metrics: InferenceLatencyMetric[] = [];

  if (
    queuedAtMs != null &&
    awaitingModelAtMs != null &&
    awaitingModelAtMs >= queuedAtMs
  ) {
    metrics.push({
      label: "Queued",
      value: formatLatencyDuration(awaitingModelAtMs - queuedAtMs),
    });
  }

  if (
    awaitingModelAtMs != null &&
    awaitingFirstTokenAtMs != null &&
    awaitingFirstTokenAtMs >= awaitingModelAtMs
  ) {
    metrics.push({
      label: "Warmup",
      value: formatLatencyDuration(awaitingFirstTokenAtMs - awaitingModelAtMs),
    });
  }

  const firstVisibleOutputAtMs = firstTokenAtMs ?? firstOutputAtMs;
  if (
    awaitingFirstTokenAtMs != null &&
    firstVisibleOutputAtMs != null &&
    firstVisibleOutputAtMs >= awaitingFirstTokenAtMs
  ) {
    metrics.push({
      label: firstTokenAtMs != null ? "First token" : "First output",
      value: formatLatencyDuration(firstVisibleOutputAtMs - awaitingFirstTokenAtMs),
    });
  }

  if (
    queuedAtMs != null &&
    completedAtMs != null &&
    completedAtMs >= queuedAtMs
  ) {
    metrics.push({
      label: "Total",
      value: formatLatencyDuration(completedAtMs - queuedAtMs),
    });
  }

  return metrics;
}

function buildLifecyclePatch(
  lifecycleState: Exclude<TaskLifecycleState, "COMPLETED" | "FAILED" | "CANCELLED">
): Partial<InferenceRequestState> {
  switch (lifecycleState) {
    case TASK_LIFECYCLE_STATE.QUEUED:
      return {
        phase: "sending",
        statusText: INFERENCE_STATUS_TEXT.QUEUED,
        detailText: INFERENCE_DETAIL_TEXT.QUEUED,
        errorText: null,
        isPendingCancel: false,
      };
    case TASK_LIFECYCLE_STATE.AWAITING_MODEL:
      return {
        phase: "sending",
        statusText: INFERENCE_STATUS_TEXT.WARMING_MODEL,
        detailText: INFERENCE_DETAIL_TEXT.WARMING_MODEL,
        errorText: null,
        isPendingCancel: false,
      };
    case TASK_LIFECYCLE_STATE.AWAITING_FIRST_TOKEN:
      return {
        phase: "sending",
        statusText: INFERENCE_STATUS_TEXT.WAITING_FOR_FIRST_TOKEN,
        detailText: INFERENCE_DETAIL_TEXT.WAITING_FOR_FIRST_TOKEN,
        errorText: null,
        isPendingCancel: false,
      };
    case TASK_LIFECYCLE_STATE.STREAMING:
      return {
        phase: "streaming",
        statusText: INFERENCE_STATUS_TEXT.GENERATING,
        detailText: INFERENCE_DETAIL_TEXT.STREAMING,
        errorText: null,
        isPendingCancel: false,
      };
  }
}

function buildEventHeaders(): Record<string, string> {
  const init = buildAuthenticatedFetchInit({
    headers: {
      Accept: "text/event-stream",
      "Cache-Control": "no-cache",
    },
  });
  return (init.headers as Record<string, string>) ?? {};
}

function buildStatePatch(
  previous: InferenceRequestState,
  patch: Partial<InferenceRequestState>
): InferenceRequestState {
  const next = {
    ...previous,
    ...patch,
    updatedAt: Date.now(),
  };
  const latencyMetrics = deriveLatencyMetrics(next);
  const isActivePhase = isActiveInferencePhase(next.phase);
  const canInterrupt = isActivePhase && Boolean(next.taskId);
  return {
    ...next,
    latencyMetrics,
    canCancel: canInterrupt,
    canSwitchToFast: canInterrupt && next.mode === "think",
  };
}

export function useInferenceRequestState(options: {
  onTaskCancelled?: (threadId: number, taskId: string) => void;
} = {}) {
  const optionsRef = useRef(options);
  optionsRef.current = options;
  const [state, setState] = useState<InferenceRequestState>(
    createIdleInferenceRequestState()
  );
  const stateRef = useRef(state);
  const taskStreamRef = useRef<GuardianEventSource | null>(null);
  const attachedTaskIdRef = useRef<string | null>(null);
  const cancelRequestRef = useRef<object | null>(null);
  const delayedLifecycleKeyRef = useRef<string | null>(null);

  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  // A transcript notification can finish the UI before the same task's
  // provenance arrives. Drain just that receipt, never a second lifecycle.
  const receiptStream = useRef<GuardianEventSource | null>(null);
  const drainTimer = useRef<number | undefined>(undefined);
  const closeTaskStream = useCallback((terminal = false) => {
    const stream = taskStreamRef.current;
    taskStreamRef.current = null;
    attachedTaskIdRef.current = null;
    delayedLifecycleKeyRef.current = null;
    cancelRequestRef.current = null;
    if (terminal && receiptStream.current) {
      if (drainTimer.current === undefined) {
        drainTimer.current = window.setTimeout(() => {
          receiptStream.current?.close();
          receiptStream.current = null;
          drainTimer.current = undefined;
        }, 5000);
      }
      return;
    }
    window.clearTimeout(drainTimer.current);
    drainTimer.current = undefined;
    if (receiptStream.current !== stream) receiptStream.current?.close();
    receiptStream.current = null;
    stream?.close();
  }, []);

  const applyPatch = useCallback((patch: Partial<InferenceRequestState>) => {
    setState((previous) => buildStatePatch(previous, patch));
  }, []);

  const reset = useCallback(() => {
    closeTaskStream();
    delayedLifecycleKeyRef.current = null;
    setState(createIdleInferenceRequestState());
  }, [closeTaskStream]);

  const startRequest = useCallback(
    ({ threadId, providerId, modelId, mode }: StartInferenceRequestInput) => {
      closeTaskStream();
      const nextState: InferenceRequestState = {
        ...createIdleInferenceRequestState(),
        phase: "sending",
        threadId,
        taskId: null,
        providerId,
        modelId,
        mode,
        startedAt: Date.now(),
        updatedAt: Date.now(),
        statusText: INFERENCE_STATUS_TEXT.QUEUED,
        detailText: INFERENCE_DETAIL_TEXT.SUBMITTING_TURN,
        errorText: null,
      };
      stateRef.current = nextState;
      setState(nextState);
    },
    [closeTaskStream]
  );

  const markFailed = useCallback(
    (
      errorText: string,
      options: {
        detailText?: string | null;
        failureCode?: string | null;
        durableFailureOnly?: boolean;
        toolLoopStopReason?: ToolCommandFailureReason | null;
        timingPatch?: Partial<InferenceRequestState>;
      } = {}
    ) => {
      closeTaskStream(true);
      const orphaned = isAcceptedTaskOrphanFailure({ failure_code: options.failureCode });
      const deadlineExceeded = isAcceptedTaskDeadlineFailure({
        failure_code: options.failureCode,
      });
      const toolFailurePayload = {
        toolTurnState: TOOL_TURN_STATES.FAILED,
        loopStopReason: options.toolLoopStopReason,
        failure_code: options.failureCode,
      };
      const toolFailure = getToolCommandFailureReason(toolFailurePayload);
      applyPatch({
        ...options.timingPatch,
        phase: "failed",
        taskId: null,
        statusText: orphaned
          ? "Request closed without completion."
          : deadlineExceeded
          ? "Request time limit reached."
          : toolFailure === TOOL_LOOP_STOP_REASONS.TOOL_COMMAND_BLOCKED
            ? "Action not authorized."
            : toolFailure
              ? "Action failed."
              : options.durableFailureOnly
                ? "Response failed."
                : INFERENCE_STATUS_TEXT.PROVIDER_ERROR,
        detailText:
          options.detailText ??
          (orphaned
            ? ACCEPTED_TASK_ORPHAN_DETAIL_TEXT
            : deadlineExceeded
            ? ACCEPTED_TASK_DEADLINE_DETAIL_TEXT
            : toolFailure
              ? describeTaskFailureDetailText(toolFailurePayload)
              : options.durableFailureOnly
                ? "A failure was recorded for this response. Send a new request to try again."
                : INFERENCE_DETAIL_TEXT.PROVIDER_ERROR),
        errorText,
        durableFailureOnly: options.durableFailureOnly ?? false,
        failureCode: options.failureCode ?? null,
        toolLoopStopReason: toolFailure,
        canCancel: false,
        canSwitchToFast: false,
        isPendingCancel: false,
      });
    },
    [applyPatch, closeTaskStream]
  );

  const markCancelled = useCallback(
    (
      detailText: string = INFERENCE_DETAIL_TEXT.CANCELLED,
      options: { timingPatch?: Partial<InferenceRequestState> } = {}
    ) => {
      closeTaskStream();
      applyPatch({
        ...options.timingPatch,
        phase: "cancelled",
        taskId: null,
        statusText: null,
        detailText,
        errorText: null,
        durableFailureOnly: false,
        failureCode: null,
        canCancel: false,
        canSwitchToFast: false,
        isPendingCancel: false,
      });
    },
    [applyPatch, closeTaskStream]
  );

  const markCompleted = useCallback(
    (
      detailText: string = INFERENCE_DETAIL_TEXT.COMPLETED,
      options: { timingPatch?: Partial<InferenceRequestState> } = {}
    ) => {
      closeTaskStream(true);
      applyPatch({
        ...options.timingPatch,
        phase: "completed",
        taskId: null,
        statusText: null,
        detailText,
        errorText: null,
        durableFailureOnly: false,
        failureCode: null,
        canCancel: false,
        canSwitchToFast: false,
        isPendingCancel: false,
      });
    },
    [applyPatch, closeTaskStream]
  );

  const attachTask = useCallback(
    (taskId: string, onTerminal?: (type: string, payload: Record<string, unknown>) => void) => {
      if (!taskId) return;
      if (attachedTaskIdRef.current === taskId) return;

      closeTaskStream();
      attachedTaskIdRef.current = taskId;
      applyPatch({
        taskId,
        phase: stateRef.current.mode === "think" ? "thinking" : "sending",
        durableFailureOnly: false,
        errorText: null,
        isPendingCancel: false,
      });

      const stream = new GuardianEventSource(
        `/api/tasks/${encodeURIComponent(taskId)}/events`,
        {
          headers: buildEventHeaders(),
          withCredentials: true,
          autoReconnect: true,
          retryInterval: 3000,
        }
      );
      taskStreamRef.current = stream;

      const ownsCurrentStream = () =>
        taskStreamRef.current === stream &&
        attachedTaskIdRef.current === taskId &&
        stateRef.current.threadId != null;

      const acceptsTaskPayload = (payload: Record<string, unknown> | null) => {
        if (!payload || !ownsCurrentStream()) return false;
        const threadId = getTaskEventThreadId(payload);
        const eventTaskId = getTaskEventTaskId(payload);
        return (
          (threadId == null || threadId === stateRef.current.threadId) &&
          (eventTaskId == null || eventTaskId === taskId)
        );
      };

      const handleTaskProgress = (event: Event) => {
        const payload = parseTaskEventPayload(event);
        if (!acceptsTaskPayload(payload)) return;
        applyPatch({
          taskId,
          phase: "streaming",
          statusText: INFERENCE_STATUS_TEXT.GENERATING,
          detailText: INFERENCE_DETAIL_TEXT.STREAMING,
          errorText: null,
          isPendingCancel: false,
        });
      };

      const handleTaskState = (event: Event) => {
        const payload = parseTaskEventPayload(event);
        if (!acceptsTaskPayload(payload)) return;

        const lifecycleState = normalizeTaskLifecycleState(
          payload?.state ?? payload?.status ?? payload?.lifecycle_state
        );
        if (!lifecycleState) {
          return;
        }
        const timingPatch = extractTimingPatch(payload);
        const currentTiming = stateRef.current;
        const lifecycleTimingPatch: Partial<InferenceRequestState> =
          lifecycleState === TASK_LIFECYCLE_STATE.QUEUED &&
              !timingPatch.queuedAt &&
              !currentTiming.queuedAt
            ? { queuedAt: new Date().toISOString() }
            : lifecycleState === TASK_LIFECYCLE_STATE.AWAITING_MODEL &&
                !timingPatch.awaitingModelAt &&
                !currentTiming.awaitingModelAt
              ? { awaitingModelAt: new Date().toISOString() }
              : lifecycleState === TASK_LIFECYCLE_STATE.AWAITING_FIRST_TOKEN &&
                  !timingPatch.awaitingFirstTokenAt &&
                  !currentTiming.awaitingFirstTokenAt
                ? { awaitingFirstTokenAt: new Date().toISOString() }
                : lifecycleState === TASK_LIFECYCLE_STATE.STREAMING &&
                    !timingPatch.firstOutputAt &&
                    !currentTiming.firstOutputAt
                  ? { firstOutputAt: new Date().toISOString() }
                  : {};

        if (lifecycleState === TASK_LIFECYCLE_STATE.COMPLETED) {
          const detail =
            typeof payload?.message_id === "number"
              ? INFERENCE_DETAIL_TEXT.COMPLETED_AND_SAVED
              : INFERENCE_DETAIL_TEXT.COMPLETED;
          markCompleted(detail, { timingPatch });
          return;
        }
        if (lifecycleState === TASK_LIFECYCLE_STATE.FAILED) {
          const errorText =
            typeof payload?.error === "string" && payload.error.trim().length > 0
              ? payload.error.trim()
              : "Guardian could not finish the response.";
          markFailed(errorText, {
            detailText: describeTaskFailureDetailText(payload),
            toolLoopStopReason: getToolCommandFailureReason(payload),
            failureCode:
              typeof payload?.failure_code === "string" ? payload.failure_code : null,
            timingPatch,
          });
          return;
        }
        if (lifecycleState === TASK_LIFECYCLE_STATE.CANCELLED) {
          if (stateRef.current.threadId != null) {
            optionsRef.current.onTaskCancelled?.(stateRef.current.threadId, taskId);
          }
          markCancelled(INFERENCE_DETAIL_TEXT.CANCELLED_ACTIVE, {
            timingPatch,
          });
          return;
        }

        const patch = buildLifecyclePatch(lifecycleState);
        applyPatch({
          taskId,
          ...timingPatch,
          ...lifecycleTimingPatch,
          ...patch,
        });
      };

      const handleTaskCompleted = (event: Event) => {
        const payload = parseTaskEventPayload(event);
        if (!acceptsTaskPayload(payload)) return;
        const detail =
          typeof payload?.message_id === "number"
            ? INFERENCE_DETAIL_TEXT.COMPLETED_AND_SAVED
            : INFERENCE_DETAIL_TEXT.COMPLETED;
        markCompleted(detail, { timingPatch: extractTimingPatch(payload) });
      };

      const handleTaskCancelled = (event: Event) => {
        const payload = parseTaskEventPayload(event);
        if (!acceptsTaskPayload(payload)) return;
        if (stateRef.current.threadId != null) {
          optionsRef.current.onTaskCancelled?.(stateRef.current.threadId, taskId);
        }
        markCancelled(INFERENCE_DETAIL_TEXT.CANCELLED_ACTIVE, {
          timingPatch: extractTimingPatch(payload),
        });
      };

      const handleTaskFailed = (event: Event) => {
        const payload = parseTaskEventPayload(event);
        if (!acceptsTaskPayload(payload)) return;
        const errorText =
          typeof payload?.error === "string" && payload.error.trim().length > 0
            ? payload.error.trim()
            : "Guardian could not finish the response.";
        markFailed(errorText, {
          detailText: describeTaskFailureDetailText(payload),
          toolLoopStopReason: getToolCommandFailureReason(payload),
          failureCode:
            typeof payload?.failure_code === "string" ? payload.failure_code : null,
          timingPatch: extractTimingPatch(payload),
        });
      };

      if (onTerminal) {
        receiptStream.current = stream;
        const receive = (event: Event) => {
          if (receiptStream.current !== stream) return;
          const payload = parseTaskEventPayload(event);
          if (!payload || getTaskEventThreadId(payload) !== stateRef.current.threadId) return;
          const id = getTaskEventTaskId(payload);
          if (id && id !== taskId) return;
          receiptStream.current = null;
          window.clearTimeout(drainTimer.current);
          drainTimer.current = undefined;
          if (!ownsCurrentStream()) stream.close();
          onTerminal(event.type, payload);
        };
        for (const event of ["task.completed", "task.cancelled", "task.failed"]) {
          stream.addEventListener(event, receive);
        }
      }

      stream.addEventListener("task.progress", handleTaskProgress as EventListener);
      stream.addEventListener("task.state", handleTaskState as EventListener);
      stream.addEventListener("task.completed", handleTaskCompleted as EventListener);
      stream.addEventListener("task.cancelled", handleTaskCancelled as EventListener);
      stream.addEventListener("task.failed", handleTaskFailed as EventListener);
      stream.addEventListener("completion.error", handleTaskFailed as EventListener);
      stream.onerror = () => {
        if (!ownsCurrentStream()) return;
        if (
          stateRef.current.phase === "completed" ||
          stateRef.current.phase === "cancelled" ||
          stateRef.current.phase === "failed"
        ) {
          return;
        }
        const snapshot = describeInferenceRequestState(stateRef.current);
        if (snapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.PROVIDER_ERROR) {
          return;
        }
        const delayedDetail =
          snapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.STREAMING
            ? INFERENCE_DETAIL_TEXT.DEGRADED_STREAMING
            : INFERENCE_DETAIL_TEXT.DEGRADED_TERMINAL;
        logInferenceLifecycleAttribution("stream.onerror", stateRef.current, snapshot);
        applyPatch({
          statusText: INFERENCE_STATUS_TEXT.PROVIDER_DEGRADED,
          detailText: delayedDetail,
        });
      };
    },
    [applyPatch, closeTaskStream, markCancelled, markCompleted, markFailed]
  );

  useEffect(() => {
    const snapshot = describeInferenceRequestState(state);
    if (
      snapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.IDLE ||
      snapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.COMPLETED ||
      snapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.DEGRADED ||
      snapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.PROVIDER_ERROR ||
      snapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.TOOL_FAILED ||
      snapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.FAILED_RETRYABLE ||
      snapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.CANCELLED
    ) {
      delayedLifecycleKeyRef.current = null;
      return;
    }

    const key = buildDelayedLifecycleKey(state, snapshot);

    if (state.detailText === snapshot.delayDetailText) {
      delayedLifecycleKeyRef.current = key;
      return;
    }

    const applyDelayedDetail = (
      currentState: InferenceRequestState = stateRef.current
    ) => {
      const currentSnapshot = describeInferenceRequestState(currentState);
      if (
        currentSnapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.IDLE ||
        currentSnapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.COMPLETED ||
        currentSnapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.DEGRADED ||
        currentSnapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.PROVIDER_ERROR ||
        currentSnapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.TOOL_FAILED ||
        currentSnapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.FAILED_RETRYABLE ||
        currentSnapshot.canonicalState === INFERENCE_LIFECYCLE_STATE.CANCELLED ||
        currentSnapshot.delayDetailText == null ||
        !currentSnapshot.isDelayed
      ) {
        return;
      }

      const currentKey = buildDelayedLifecycleKey(currentState, currentSnapshot);

      if (currentState.detailText === currentSnapshot.delayDetailText) {
        delayedLifecycleKeyRef.current = currentKey;
        return;
      }

      delayedLifecycleKeyRef.current = currentKey;
      logInferenceLifecycleAttribution("slow-threshold", currentState, currentSnapshot);
      applyPatch({
        detailText: currentSnapshot.delayDetailText,
      });
    };

    const elapsedMs = snapshot.timings.sendElapsedMs ?? 0;
    const remainingMs = Math.max(INFERENCE_SLOW_PATH_MS - elapsedMs, 0);
    if (!snapshot.isDelayed || snapshot.delayDetailText == null) {
      const timeout = window.setTimeout(() => {
        applyDelayedDetail();
      }, remainingMs);
      return () => window.clearTimeout(timeout);
    }

    applyDelayedDetail();
  }, [applyPatch, state]);

  const requestCancel = useCallback(async () => {
    const { taskId, threadId, mode } = stateRef.current;
    const stream = taskStreamRef.current;
    if (!taskId || !stream || !isActiveInferencePhase(stateRef.current.phase)) return false;
    const cancelRequest = {};
    cancelRequestRef.current = cancelRequest;
    const ownsCancelRequest = () =>
      cancelRequestRef.current === cancelRequest &&
      taskStreamRef.current === stream &&
      attachedTaskIdRef.current === taskId &&
      stateRef.current.threadId === threadId;
    applyPatch({
      isPendingCancel: true,
      detailText:
        mode === "think"
          ? INFERENCE_DETAIL_TEXT.CANCEL_THINKING
          : INFERENCE_DETAIL_TEXT.CANCEL_RESPONSE,
    });
    try {
      await api.post(`/api/tasks/${encodeURIComponent(taskId)}/cancel`);
      return true;
    } catch {
      if (ownsCancelRequest()) {
        // A stop POST failure supplies no terminal evidence for the task.
        applyPatch({
          isPendingCancel: false,
          detailText: INFERENCE_DETAIL_TEXT.CANCEL_FAILED,
        });
      }
      return false;
    } finally {
      if (cancelRequestRef.current === cancelRequest) {
        cancelRequestRef.current = null;
      }
    }
  }, [applyPatch]);

  useEffect(() => () => closeTaskStream(), [closeTaskStream]);

  return useMemo(
    () => ({
      state,
      startRequest,
      attachTask,
      markCompleted,
      markFailed,
      markCancelled,
      requestCancel,
      reset,
    }),
    [
      attachTask,
      markCancelled,
      markCompleted,
      markFailed,
      requestCancel,
      reset,
      startRequest,
      state,
    ]
  );
}
