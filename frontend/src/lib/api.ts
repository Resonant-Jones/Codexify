import axios from "axios";
import {
  ACCOUNT_AUTH_FAILURE_CODES,
  ACCOUNT_AUTH_FAILURE_HEADER,
} from "@/contracts/runtimeTokens";
import {
  decodeSlashCommandManifest,
  type SlashCommandIntentPayload,
  type SlashCommandManifest,
} from "@/contracts/slashCommands";
import {
  markAuthUnauthenticatedFrom401,
  syncAuthStateFromCredentials,
} from "@/lib/authState";
import {
  getRuntimeConfigSync,
  resolveApiUrl,
  resolveBackendUrl,
  type RuntimeConfig,
} from "@/lib/runtimeConfig";
import type { ThreadConfig } from "@/types/ui";
import type {
  PersonaVoicePreviewRequest,
  PersonaVoicePreviewResponse,
  PersonaVoiceProviderRecord,
  PersonaVoiceSelectableVoiceEnvelope,
} from "@/features/personaStudio/types";
import {
  clearRuntimeApiKey as clearRuntimeApiKeyState,
  getRuntimeApiKey,
  setRuntimeApiKey as setRuntimeApiKeyState,
} from "@/lib/runtimeAuth";

export type { SlashCommandIntentPayload };

export type OptionalSurfaceFailureKind = "forbidden" | "not_found";

export class OptionalSurfaceError extends Error {
  kind: OptionalSurfaceFailureKind;
  status: number;
  originalError: unknown;

  constructor(kind: OptionalSurfaceFailureKind, status: number, message: string, originalError: unknown) {
    super(message);
    this.name = "OptionalSurfaceError";
    this.kind = kind;
    this.status = status;
    this.originalError = originalError;
  }

  static isInstance(value: unknown): value is OptionalSurfaceError {
    return value instanceof OptionalSurfaceError;
  }
}

export function classifyOptionalSurfaceError(error: unknown): OptionalSurfaceError | null {
  const status = (error as { response?: { status?: unknown } } | null)?.response?.status;
  if (status === 403) {
    return new OptionalSurfaceError(
      "forbidden",
      403,
      "Optional surface forbidden — unavailable in this posture",
      error
    );
  }
  if (status === 404) {
    return new OptionalSurfaceError(
      "not_found",
      404,
      "Optional surface absent — unavailable in this runtime",
      error
    );
  }
  return null;
}

function readRuntimeEnv(name: string, fallback = ""): string {
  const nodeEnv =
    typeof process !== "undefined" ? ((process as any).env ?? {}) : {};
  const viteEnv =
    typeof import.meta !== "undefined" ? ((import.meta as any).env ?? {}) : {};
  const raw = nodeEnv[name] ?? viteEnv[name] ?? fallback;
  return String(raw ?? "");
}

function isDevRuntime(): boolean {
  const viteEnv =
    typeof import.meta !== "undefined" ? ((import.meta as any).env ?? {}) : {};
  if (typeof viteEnv.DEV === "boolean") return viteEnv.DEV;
  const raw = readRuntimeEnv("NODE_ENV", "development").trim().toLowerCase();
  return raw !== "production";
}

function isProxyRuntime(): boolean {
  return readRuntimeEnv("VITE_USE_PROXY", "false") === "true";
}

function isRemoteAuthMode(config: RuntimeConfig = getRuntimeConfigSync()): boolean {
  return config.authMode === "remote";
}

function resolveDevApiKey(): string {
  if (!isDevRuntime()) return "";
  const explicitDevKey = readRuntimeEnv("VITE_GUARDIAN_DEV_API_KEY").trim();
  if (explicitDevKey) return explicitDevKey;
  // Backward-compat: existing local setups may still use VITE_GUARDIAN_API_KEY.
  return readRuntimeEnv("VITE_GUARDIAN_API_KEY").trim();
}

function toHeaderRecord(headers?: HeadersInit): Record<string, string> {
  const normalized: Record<string, string> = {};
  if (!headers) return normalized;

  if (headers instanceof Headers) {
    headers.forEach((value, key) => {
      normalized[key] = value;
    });
    return normalized;
  }

  if (Array.isArray(headers)) {
    for (const [key, value] of headers) {
      normalized[key] = value;
    }
    return normalized;
  }

  return { ...headers };
}

function hasHeader(
  headers: Record<string, string>,
  key: string
): boolean {
  const target = key.toLowerCase();
  return Object.keys(headers).some((k) => k.toLowerCase() === target);
}

const AUTH_TOKEN_STORAGE_KEY = "guardian.auth.token";
let cachedAuthToken: string | null = null;
let loadedAuthToken = false;

function normalizeAuthToken(token: string | null | undefined): string | null {
  if (typeof token !== "string") return null;
  const trimmed = token.trim();
  return trimmed.length > 0 ? trimmed : null;
}

function readStoredAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return normalizeAuthToken(
      window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY)
    );
  } catch {
    return null;
  }
}

export function getAuthToken(): string | null {
  if (!loadedAuthToken) {
    cachedAuthToken = readStoredAuthToken();
    loadedAuthToken = true;
  }
  return cachedAuthToken;
}

export function getDevApiKey(): string {
  return resolveDevApiKey();
}

export function setRuntimeApiKey(apiKey: string | null): void {
  setRuntimeApiKeyState(apiKey);
  syncAuthStateFromCredentials();
}

export function clearRuntimeApiKey(): void {
  clearRuntimeApiKeyState();
  syncAuthStateFromCredentials();
}

export function readRuntimeApiKey(): string | null {
  return getRuntimeApiKey();
}

function applyAuthToken(
  normalized: string | null,
  options: { syncAuthState?: boolean } = {}
): void {
  const syncAuthState = options.syncAuthState ?? true;
  cachedAuthToken = normalized;
  loadedAuthToken = true;

  if (typeof window !== "undefined") {
    try {
      if (normalized) {
        window.sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, normalized);
      } else {
        window.sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
      }
    } catch {
      // Ignore storage failures (private mode / SSR fallback).
    }
  }

  if (syncAuthState) {
    // Keep auth gate state synchronized with credential changes.
    syncAuthStateFromCredentials();
  }
}

export function setAuthToken(token: string | null): void {
  const normalized = normalizeAuthToken(token);
  applyAuthToken(normalized, { syncAuthState: true });
}

function clearAuthTokenAfterUnauthorized(): void {
  applyAuthToken(null, { syncAuthState: false });
}

function isExplicitAccountSessionFailure(error: any): boolean {
  const headers = error?.response?.headers;
  const marker =
    headers?.get?.(ACCOUNT_AUTH_FAILURE_HEADER) ??
    headers?.[ACCOUNT_AUTH_FAILURE_HEADER.toLowerCase()] ??
    headers?.[ACCOUNT_AUTH_FAILURE_HEADER];
  return marker === ACCOUNT_AUTH_FAILURE_CODES.SESSION_INVALID;
}

function applyAuthHeaders(
  headers: Record<string, string>,
  options: { forceApiKey?: boolean } = {}
): void {
  const forceApiKey = options.forceApiKey ?? false;
  const token = getAuthToken();
  const runtimeApiKey = getRuntimeApiKey();
  const hasAuthorization = hasHeader(headers, "Authorization");
  const hasApiKey = hasHeader(headers, "X-API-Key");
  const remoteAuth = isRemoteAuthMode();

  // In remote auth mode, the backend rejects static X-API-Key (local-only)
  // and only accepts session/JWT tokens. Skip X-API-Key attachment entirely
  // so the dev key fallback can never poison a protected request.
  if (!remoteAuth) {
    if (runtimeApiKey && !hasApiKey) {
      headers["X-API-Key"] = runtimeApiKey;
    } else {
      const devApiKey = resolveDevApiKey();
      const allowDevKey = !isProxyRuntime() || forceApiKey;
      if ((forceApiKey || !token) && allowDevKey && devApiKey && !hasApiKey) {
        headers["X-API-Key"] = devApiKey;
      }
    }
  }

  // In remote auth mode the Bearer session/JWT is mandatory, regardless of
  // the local-only forceApiKey hint used by media uploads.
  const skipBearerForApiKey = forceApiKey && !remoteAuth;
  if (!skipBearerForApiKey && token && !hasAuthorization) {
    headers.Authorization = `Bearer ${token}`;
  }
}

export function buildAuthenticatedFetchInit(
  init: RequestInit = {},
  options: { forceApiKey?: boolean } = {}
): RequestInit {
  const headers = toHeaderRecord(init.headers);
  applyAuthHeaders(headers, options);

  return {
    ...init,
    ...(Object.keys(headers).length ? { headers } : {}),
    credentials: init.credentials ?? "include",
  };
}

export async function fetchSlashCommandManifest(
  signal: AbortSignal
): Promise<SlashCommandManifest> {
  // This optional read uses the shared URL and credential resolution without
  // feeding discovery failures into the completion transport's outage guard.
  const response = await fetch(
    resolveApiUrl("/api/chat/slash-commands/manifest"),
    buildAuthenticatedFetchInit({ signal, cache: "no-store" })
  );
  if (!response.ok) {
    throw new Error(`Slash command discovery returned HTTP ${response.status}`);
  }
  return decodeSlashCommandManifest(await response.json());
}

function resolveTimeoutMs(): number {
  const candidates = [
    import.meta.env.VITE_HTTP_TIMEOUT_MS,
    import.meta.env.VITE_API_TIMEOUT_MS,
    import.meta.env.VITE_AXIOS_TIMEOUT_MS,
  ];
  for (const raw of candidates) {
    if (raw == null || raw === "") continue;
    const parsed = Number(raw);
    if (Number.isFinite(parsed) && parsed >= 0) {
      return parsed;
    }
  }
  return 15000;
}

const DEFAULT_TIMEOUT_MS = resolveTimeoutMs();
const BACKEND_OUTAGE_BASE_MS = 1000;
const BACKEND_OUTAGE_MAX_MS = 30000;
const BACKEND_OUTAGE_LOG_TTL_MS = 5000;
const REQUEST_GUARD_LOG_TTL_MS = 4000;
const CHAT_COMPLETE_PATH_RE = /\/chat\/(\d+)\/complete$/i;
const UUID_V4ISH_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

let backendOutageUntil = 0;
let backendOutageFailures = 0;
let lastBackendOutageLogAt = 0;
let lastRequestGuardLogAt = 0;
const lastRequestByKey = new Map<string, number>();
const inFlightCompletionTurnByThread = new Map<number, string>();

function normalizePathSegment(value: string | number): string {
  return encodeURIComponent(String(value).trim());
}

export function buildThreadDocumentsPath(threadId: string | number): string {
  return `/documents/threads/${normalizePathSegment(threadId)}/documents`;
}

export function buildLlmCatalogPath(): string {
  return "/llm/catalog";
}

export function buildVoiceProvidersPath(): string {
  return "/api/voice/providers";
}

export function buildVoiceProviderPath(providerId: string | number): string {
  return `${buildVoiceProvidersPath()}/${normalizePathSegment(providerId)}`;
}

export function buildVoiceProviderVoicesPath(
  providerId: string | number
): string {
  return `${buildVoiceProviderPath(providerId)}/voices`;
}

export function buildVoicePreviewPath(): string {
  return "/api/voice/preview";
}

export async function fetchPersonaVoiceProviders(): Promise<
  PersonaVoiceProviderRecord[]
> {
  try {
    const response = await api.get<{ providers?: PersonaVoiceProviderRecord[] }>(
      buildVoiceProvidersPath()
    );
    return response.data?.providers ?? [];
  } catch (error) {
    const optional = classifyOptionalSurfaceError(error);
    if (optional) throw optional;
    throw error;
  }
}

export async function fetchPersonaVoiceProviderVoices(
  providerId: string
): Promise<PersonaVoiceSelectableVoiceEnvelope> {
  try {
    const response = await api.get<PersonaVoiceSelectableVoiceEnvelope>(
      buildVoiceProviderVoicesPath(providerId)
    );
    return response.data;
  } catch (error) {
    const optional = classifyOptionalSurfaceError(error);
    if (optional) throw optional;
    throw error;
  }
}

export async function previewPersonaVoice(
  payload: PersonaVoicePreviewRequest
): Promise<PersonaVoicePreviewResponse> {
  try {
    const response = await api.post<PersonaVoicePreviewResponse>(
      buildVoicePreviewPath(),
      payload
    );
    return response.data;
  } catch (error) {
    const optional = classifyOptionalSurfaceError(error);
    if (optional) throw optional;
    throw error;
  }
}

export function buildLlmModelOverridesPath(): string {
  return "/api/llm/model-overrides";
}

export function buildLlmModelOverridePath(
  providerId: string | number,
  modelId: string | number
): string {
  return `${buildLlmModelOverridesPath()}/${normalizePathSegment(providerId)}/${normalizePathSegment(modelId)}`;
}

export function buildChatThreadsPath(): string {
  return "/api/chat/threads";
}

export function buildChatCompletePath(threadId: string | number): string {
  return `/chat/${normalizePathSegment(threadId)}/complete`;
}

export interface ChatCompletionRequest {
  depth_mode: string;
  provider?: string;
  model?: string;
  reasoning_mode?: string;
  source_mode?: string;
  slashIntent?: SlashCommandIntentPayload | null;
  slash_intent?: SlashCommandIntentPayload | null;
  [key: string]: unknown;
}

export type ChatCompletionRequestBody = ChatCompletionRequest;

export function buildLatestRagTracePath(threadId: string | number): string {
  return `/api/chat/debug/rag-trace/${normalizePathSegment(threadId)}/latest`;
}

export function buildLatestRetrievalPosturePath(threadId: string | number): string {
  return `/api/chat/debug/retrieval-posture/${normalizePathSegment(threadId)}/latest`;
}

export async function fetchLatestRetrievalPosture(
  threadId: number
): Promise<Record<string, unknown>> {
  const response = await api.get<Record<string, unknown>>(
    buildLatestRetrievalPosturePath(threadId)
  );
  return response.data;
}

export function buildRetrievalPostureHistoryPath(
  threadId: string | number
): string {
  return `/api/chat/${normalizePathSegment(threadId)}/debug/retrieval-posture/history`;
}

export async function fetchRetrievalPostureHistory(
  threadId: number
): Promise<Record<string, unknown>> {
  const response = await api.get<Record<string, unknown>>(
    buildRetrievalPostureHistoryPath(threadId)
  );
  return response.data;
}

export type ThreadConfigUpdate = {
  providerId?: string;
  modelId?: string;
  inferenceMode?: string;
  retrievalSource?: string;
  personaId?: string | null;
};

export type ThreadConfigUpdateResponse = {
  ok?: boolean;
  thread_id?: number;
  thread_config?: ThreadConfig;
  threadConfig?: ThreadConfig;
};

export type ThreadRecordResponse = {
  ok?: boolean;
  thread?: Record<string, unknown>;
};

export type ThreadMoveResponse = {
  ok?: boolean;
  thread?: Record<string, unknown>;
  move?: Record<string, unknown>;
};

export type ThreadIdResolutionContext = {
  endpoint: string;
  method: string;
  status: number | null;
  authPresent: boolean;
};

export type ThreadIdParserFailureReason =
  | "resolved"
  | "thread_id_missing"
  | "wrong_endpoint_or_non_json_response";

export type ThreadIdResolutionDiagnostics = ThreadIdResolutionContext & {
  responseKeys: string[];
  responseDataKeys: string[];
  responseThreadKeys: string[];
  parserBranch: string;
  parserFailureReason: ThreadIdParserFailureReason;
};

export type ThreadIdResolution = {
  threadId: number | null;
  diagnostics: ThreadIdResolutionDiagnostics;
};

export type CommandBusActor = {
  kind: "human" | "agent" | "system";
  id: string;
  session_id?: string | null;
  delegated_by?: string | null;
};

export type CommandBusInvokeArguments = {
  path_params?: Record<string, unknown>;
  query?: Record<string, unknown>;
  headers?: Record<string, unknown>;
  body?: unknown;
};

export type CommandBusInvokeRequest = {
  invoke_version: string;
  command_id: string;
  actor: CommandBusActor;
  arguments?: CommandBusInvokeArguments;
  idempotency_key?: string | null;
};

export type CommandBusInvokeResponse = {
  run_id?: string;
  status?: string;
  invoke_version?: string;
  manifest_version?: string;
  events_url?: string;
  inline_result?: unknown;
  error?: unknown;
  policy_warnings?: unknown[];
  warning?: unknown;
};

export type GuardianIntentSourceSurface =
  | "chat"
  | "voice"
  | "automation"
  | "cli"
  | "plugin";

export type GuardianIntentKind = "command_bus.invoke" | "cron.create";

export type GuardianIntentApprovalState = "pending" | "approved" | "blocked";

export type GuardianIntentExecutionState =
  | "accepted"
  | "blocked"
  | "running"
  | "completed"
  | "failed";

export type GuardianIntentScope = {
  thread_id?: number | null;
  source_message_id?: number | null;
  project_id?: number | null;
  repo_root?: string | null;
  metadata?: Record<string, unknown>;
};

export type GuardianIntentPolicy = {
  approval_required?: boolean;
  allow_write_execution?: boolean;
  metadata?: Record<string, unknown>;
};

export type GuardianCommandBusIntentTarget = {
  command_id: string;
  arguments?: CommandBusInvokeArguments;
  idempotency_key?: string | null;
};

export type GuardianCronCreateIntentTarget = {
  is_enabled?: boolean;
  job_type: string;
  name: string;
  payload?: Record<string, unknown>;
  schedule: string;
};

export type GuardianIntentTarget =
  | GuardianCommandBusIntentTarget
  | GuardianCronCreateIntentTarget;

export type GuardianIntentRequest = {
  intent_id?: string;
  actor: CommandBusActor;
  source_surface: GuardianIntentSourceSurface;
  intent_kind?: GuardianIntentKind;
  target: GuardianIntentTarget;
  scope?: GuardianIntentScope;
  policy?: GuardianIntentPolicy;
  provenance_json?: Record<string, unknown>;
  idempotency_key?: string | null;
  requested_at?: string;
  approval_state?: GuardianIntentApprovalState;
  execution_state?: GuardianIntentExecutionState | null;
  receipt_ref?: string | null;
};

export type GuardianIntentDispatchResult = {
  intent_id?: string;
  status?: "accepted" | "blocked" | "failed";
  dispatch_target?: "command_bus" | "cron";
  intent_kind?: GuardianIntentKind;
  source_surface?: GuardianIntentSourceSurface;
  receipt_ref?: string | null;
  downstream_result_json?: Record<string, unknown>;
  rejection_reason?: string | null;
  execution_state?: GuardianIntentExecutionState | null;
  provenance_json?: Record<string, unknown>;
};

export async function invokeCommandBus(
  payload: CommandBusInvokeRequest
): Promise<CommandBusInvokeResponse> {
  const response = await api.post(
    "/api/guardian/commands/invoke",
    payload,
    {
      headers: {
        "X-User-Id": payload.actor.id,
      },
    }
  );
  return response?.data ?? {};
}

export async function dispatchGuardianIntent(
  payload: GuardianIntentRequest
): Promise<GuardianIntentDispatchResult> {
  const response = await api.post(
    "/api/guardian/intents/dispatch",
    payload,
    {
      headers: {
        "X-User-Id": payload.actor.id,
      },
    }
  );
  return response?.data ?? {};
}

export async function updateThreadConfig(
  threadId: string | number,
  patch: ThreadConfigUpdate
): Promise<ThreadConfigUpdateResponse> {
  const response = await api.patch(
    `/chat/threads/${normalizePathSegment(threadId)}/config`,
    patch
  );
  return response?.data ?? {};
}

export async function fetchChatThread(
  threadId: string | number
): Promise<ThreadRecordResponse> {
  const response = await api.get(
    `/chat/threads/${normalizePathSegment(threadId)}`
  );
  return response?.data ?? {};
}

export async function moveChatThread(
  threadId: string | number,
  toProjectId: string | number
): Promise<ThreadMoveResponse> {
  const response = await api.post(
    `/chat/threads/${normalizePathSegment(threadId)}/move`,
    { toProjectId }
  );
  return response?.data ?? {};
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function summarizeObjectKeys(value: unknown, limit = 12): string[] {
  if (!isPlainObject(value)) return [];
  const keys = Object.keys(value).filter((key) => key !== "__proto__");
  return keys.slice(0, limit);
}

function coerceThreadIdCandidate(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === "string") {
    const parsed = Number(value.trim());
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

function summarizeThreadIdParserBranches(): string {
  return [
    "response.thread_id",
    "response.threadId",
    "response.id",
    "response.thread.id",
    "response.data.thread_id",
    "response.data.threadId",
    "response.data.id",
    "response.data.thread.id",
  ].join(" -> ");
}

function isAxiosResponseLike(value: unknown): value is Record<string, unknown> {
  if (!isPlainObject(value)) return false;
  return ["data", "status", "statusText", "headers", "config", "request"].some(
    (key) => key in value
  );
}

export function hasRequestAuthCredential(): boolean {
  if (isRemoteAuthMode()) {
    return Boolean(getAuthToken());
  }
  return Boolean(getRuntimeApiKey() || getAuthToken() || resolveDevApiKey());
}

export function resolveBackendThreadIdFromResponse(
  responseLike: unknown,
  context: ThreadIdResolutionContext
): ThreadIdResolution {
  const response: Record<string, unknown> | null = isPlainObject(responseLike) ? responseLike : null;
  const responseHasDataProp =
    Boolean(response) && Object.prototype.hasOwnProperty.call(response, "data");
  const responseDataValue = responseHasDataProp ? response?.data : undefined;
  const responseData = isPlainObject(responseDataValue) ? responseDataValue : null;
  const responseDataThread = responseData && isPlainObject(responseData.thread)
    ? responseData.thread
    : null;
  const responseThread = response && isPlainObject(response.thread)
    ? response.thread
    : responseDataThread;
  const parserFailureReason: ThreadIdParserFailureReason =
    response != null &&
    responseHasDataProp &&
    !isPlainObject(responseDataValue) &&
    isAxiosResponseLike(response)
      ? "wrong_endpoint_or_non_json_response"
      : "thread_id_missing";

  const diagnostics: ThreadIdResolutionDiagnostics = {
    endpoint: context.endpoint,
    method: context.method,
    status: Number.isFinite(context.status as number) ? Number(context.status) : null,
    authPresent: Boolean(context.authPresent),
    responseKeys: summarizeObjectKeys(response),
    responseDataKeys: summarizeObjectKeys(responseData),
    responseThreadKeys: summarizeObjectKeys(responseThread),
    parserBranch: summarizeThreadIdParserBranches(),
    parserFailureReason,
  };

  const candidates: Array<[string, unknown]> = [
    ["response.thread_id", response?.thread_id],
    ["response.threadId", response?.threadId],
    ["response.id", response?.["id"]],
    ["response.thread.id", responseThread?.id],
    ["response.data.thread_id", responseData?.thread_id],
    ["response.data.threadId", responseData?.threadId],
    ["response.data.id", responseData?.id],
    ["response.data.thread.id", responseDataThread?.id],
  ];

  for (const [branch, rawValue] of candidates) {
    const threadId = coerceThreadIdCandidate(rawValue);
    if (threadId != null) {
      return {
        threadId,
        diagnostics: {
          ...diagnostics,
          parserBranch: branch,
          parserFailureReason: "resolved",
        },
      };
    }
  }

  return {
    threadId: null,
    diagnostics,
  };
}

export function formatThreadIdResolutionDiagnostics(
  diagnostics: ThreadIdResolutionDiagnostics
): string[] {
  return [
    `endpoint=${diagnostics.endpoint}`,
    `method=${diagnostics.method}`,
    `status=${diagnostics.status ?? "<unknown>"}`,
    `authPresent=${diagnostics.authPresent ? "true" : "false"}`,
    `responseKeys=${diagnostics.responseKeys.length > 0 ? diagnostics.responseKeys.join(",") : "<none>"}`,
    `dataKeys=${diagnostics.responseDataKeys.length > 0 ? diagnostics.responseDataKeys.join(",") : "<none>"}`,
    `threadKeys=${diagnostics.responseThreadKeys.length > 0 ? diagnostics.responseThreadKeys.join(",") : "<none>"}`,
    `parserBranch=${diagnostics.parserBranch}`,
    `parserFailureReason=${diagnostics.parserFailureReason}`,
  ];
}

function isAbsoluteUrl(value: string): boolean {
  return /^https?:\/\//i.test(value);
}

function isBackendTransportError(error: any): boolean {
  if (!error || error instanceof AccountImportLocalError) return false;
  if (error?.code === "ERR_BACKEND_OUTAGE_FUSE") return false;
  if (error?.code === "ERR_CLIENT_RATE_GUARD") return false;
  if (error?.response) return false;
  if (error?.code === "ERR_CANCELED") return false;
  return true;
}

function errorBlob(value: unknown): string {
  if (!value) return "";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (Array.isArray(value)) {
    return value.map((entry) => errorBlob(entry)).join(" ");
  }
  if (typeof value === "object") {
    try {
      return JSON.stringify(value);
    } catch {
      return String(value);
    }
  }
  return "";
}

function isBackendProxyOutageResponse(error: any): boolean {
  const status = Number(error?.response?.status ?? 0);
  if (!Number.isFinite(status)) return false;
  if (status < 500 || status > 504) return false;
  if (!shouldApplyBackendOutageFuse(error?.config?.url)) return false;

  if (status >= 502) return true;

  const haystack = [
    error?.message,
    error?.response?.statusText,
    errorBlob(error?.response?.data?.detail ?? error?.response?.data),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();

  return /econnrefused|enotfound|proxy|upstream|connection refused|socket hang up|backend/.test(
    haystack
  );
}

function extractTransportErrorSignal(error: any): string {
  const haystack = [
    error?.code,
    error?.message,
    error?.response?.statusText,
    errorBlob(error?.response?.data?.detail ?? error?.response?.data),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();

  const match = haystack.match(
    /(socket hang up|getaddrinfo enotfound|enotfound|econnrefused|network error|failed to fetch|proxy|upstream|connection refused|backend unavailable|backend outage fuse active)/i
  );
  return match?.[0] ?? "";
}

export function isBackendRuntimeUnavailableError(error: any): boolean {
  if (!error || error instanceof AccountImportLocalError) return false;
  if (["ERR_BACKEND_OUTAGE_FUSE", "ERR_CLIENT_RATE_GUARD", "ERR_CANCELED"].includes(error?.code)) return false;
  if (isBackendTransportError(error)) return true;
  if (isBackendProxyOutageResponse(error)) return true;
  return Boolean(extractTransportErrorSignal(error));
}

export function normalizeImportRuntimeError(
  error: any,
  options: { phase?: "preflight" | "upload" } = {}
): {
  isRuntimeUnavailable: boolean;
  message: string;
  technicalDetail?: string;
} {
  const phase = options.phase ?? "upload";
  const signal = extractTransportErrorSignal(error);

  if (isBackendRuntimeUnavailableError(error)) {
    const message =
      phase === "preflight"
        ? "ChatGPT import cannot start because the local backend runtime is unavailable. Restore the local stack and retry."
        : "ChatGPT import failed because the local backend runtime became unavailable during upload. Restore the local stack and retry.";
    return {
      isRuntimeUnavailable: true,
      message,
      technicalDetail: signal || undefined,
    };
  }

  const detail =
    error?.response?.data?.detail ??
    error?.response?.data?.error ??
    error?.message ??
    "Failed to migrate data";
  return {
    isRuntimeUnavailable: false,
    message: String(detail),
    technicalDetail: signal || undefined,
  };
}

function parseNonNegativeCount(value: unknown): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return 0;
  return Math.max(0, Math.trunc(parsed));
}

export interface ChatGptImportStats {
  threads_imported: number;
  messages_imported: number;
  projects_created?: number;
  projects_reused?: number;
  messages_filtered?: number;
  embedding_candidates: number;
  embeddings_persisted: number;
  embeddings_failed: number;
  embedding_coverage_degraded: boolean;
}

/**
 * Canonical account-import source-system tokens.
 *
 * The closed union mirrors the bounded allow-list enforced by the durable
 * intake (`guardian/services/openai_account_import.py`); the Web client must
 * never serialize display names like ``chatgpt`` / ``claude`` or any other
 * free-form value. ``origin_system`` is intentionally absent from this
 * surface — it is durable conversation lineage owned by the backend
 * importer/persistence authority (see `guardian/conversation_origin.py`).
 */
export type AccountImportSourceSystem = "openai" | "anthropic";

export const ACCOUNT_IMPORT_SOURCE_SYSTEMS: readonly AccountImportSourceSystem[] =
  Object.freeze(["openai", "anthropic"]);

export function isAccountImportSourceSystem(
  value: unknown
): value is AccountImportSourceSystem {
  return (
    typeof value === "string" &&
    (ACCOUNT_IMPORT_SOURCE_SYSTEMS as readonly string[]).includes(value)
  );
}

export type AccountImportStatus =
  | "receiving"
  | "queued"
  | "running"
  | "completed"
  | "completed_with_warnings"
  | "failed";

export interface AccountImportJob {
  openai_import_source_id?: string | null;
  job_id: string;
  source_system: AccountImportSourceSystem;
  source_export_fingerprint?: string | null;
  status: AccountImportStatus;
  total_file_count: number;
  total_byte_count: number;
  uploaded_file_count: number;
  uploaded_byte_count: number;
  imported_thread_count: number;
  imported_message_count: number;
  imported_media_count: number;
  imported_document_count?: number;
  duplicate_count: number;
  canonical_duplicate_count?: number;
  skipped_count: number;
  warning_count: number;
  failure_count: number;
  warning_details: Array<Record<string, unknown>>;
  error_details: Array<Record<string, unknown>>;
  source_summary?: {
    conversations_discovered?: number;
    conversations_accepted?: number;
    conversations_skipped?: number;
    conversations_failed?: number;
    conversation_transactions_committed?: boolean;
    projects_identified?: number;
    projects_created?: number;
    projects_reused?: number;
    instruction_drafts_created?: number;
    unresolved_project_memberships?: number;
    copied_extracted_text_count?: number;
    reference_link_count?: number;
    unavailable_original_count?: number;
  };
  created_at?: string | null;
  queued_at?: string | null;
  started_at?: string | null;
  updated_at?: string | null;
  completed_at?: string | null;
}

export interface AccountImportBrowserFile {
  file: File;
  relativePath: string;
}

const ACCOUNT_IMPORT_BASE_PATH = "/api/imports/openai-account";

// Local verification/receipt failures are not backend transport failures.
class AccountImportLocalError extends Error {}

// Durable imports have their own finite deadline and replay rules. A late
// failure on unrelated shell traffic must not block a verified export locally.
// This flag affects only the client outage throttle; credentials and server
// ownership/content checks still run through the ordinary Axios interceptors.
export const ACCOUNT_IMPORT_REQUEST_TIMEOUT_MS = 120_000;
// Uploads have a byte-dependent, finite deadline; the fixed read/commit limit
// alone would always reject a valid 32 MiB batch on a slow uplink.
export const ACCOUNT_IMPORT_MAX_UPLOAD_TIMEOUT_MS = 70 * 60_000;
const ACCOUNT_IMPORT_MIN_UPLOAD_BYTES_PER_SECOND = 64 * 1024;
export function accountImportUploadTimeoutMs(totalBytes: number): number {
  const boundedBytes = Number.isFinite(totalBytes) ? Math.max(0, totalBytes) : 0;
  const transferBudget = Math.ceil(boundedBytes / ACCOUNT_IMPORT_MIN_UPLOAD_BYTES_PER_SECOND * 1000) + 60_000;
  return Math.min(ACCOUNT_IMPORT_MAX_UPLOAD_TIMEOUT_MS, Math.max(ACCOUNT_IMPORT_REQUEST_TIMEOUT_MS, transferBudget));
}
const ACCOUNT_IMPORT_REQUEST_CONFIG = {
  timeout: ACCOUNT_IMPORT_REQUEST_TIMEOUT_MS,
  __cfyDurableAccountImport: true,
};

export interface OpenAIImportSource {
  id: string;
  label: string;
}

export async function listOpenAIImportSources(signal?: AbortSignal): Promise<OpenAIImportSource[]> {
  const response = await api.get<{ sources: OpenAIImportSource[] }>(
    `${ACCOUNT_IMPORT_BASE_PATH}/sources`,
    { ...ACCOUNT_IMPORT_REQUEST_CONFIG, signal }
  );
  const sources = response.data?.sources;
  if (!Array.isArray(sources) || sources.some((source) =>
    !source || typeof source.id !== "string" || !source.id.trim() ||
    typeof source.label !== "string" || !source.label.trim()
  )) {
    throw new Error("Invalid OpenAI import source list response.");
  }
  return sources;
}

export async function createOpenAIImportSource(label: string, signal?: AbortSignal): Promise<OpenAIImportSource> {
  const response = await api.post<OpenAIImportSource>(
    `${ACCOUNT_IMPORT_BASE_PATH}/sources`,
    { label },
    { ...ACCOUNT_IMPORT_REQUEST_CONFIG, signal }
  );
  return response.data;
}

export async function createOpenAIAccountImport(
  declaration: {
    total_file_count: number;
    total_byte_count: number;
    source_system: AccountImportSourceSystem;
    openai_import_source_id?: string;
  },
): Promise<AccountImportJob> {
  if (!isAccountImportSourceSystem(declaration.source_system)) {
    throw new Error(
      `Account import requires an explicit canonical source_system; received ${JSON.stringify(
        declaration.source_system
      )}`
    );
  }
  const response = await api.post<AccountImportJob>(
    ACCOUNT_IMPORT_BASE_PATH,
    {
      total_file_count: declaration.total_file_count,
      total_byte_count: declaration.total_byte_count,
      source_system: declaration.source_system,
      ...(declaration.openai_import_source_id !== undefined
        ? { openai_import_source_id: declaration.openai_import_source_id } : {}),
    },
    ACCOUNT_IMPORT_REQUEST_CONFIG
  );
  // Provenance boundary: the Web client must never assign or accept
  // canonical conversation origin. If the server were ever to return one
  // here, refuse to surface it.
  const payload = response.data as AccountImportJob & {
    origin_system?: unknown;
  };
  if (payload && "origin_system" in payload && payload.origin_system !== undefined) {
    throw new Error(
      "Account import response leaked origin_system; the Web client does not own conversation provenance."
    );
  }
  return response.data;
}

export interface AccountImportManifest {
  job_id: string;
  source_system: AccountImportSourceSystem;
  status: AccountImportStatus;
  total_file_count: number;
  total_byte_count: number;
  files: Array<{ path: string; size: number; sha256: string }>;
  next_cursor?: number;
}

export async function fetchOpenAIAccountImportManifest(jobId: string): Promise<AccountImportManifest> {
  const path = `${ACCOUNT_IMPORT_BASE_PATH}/${encodeURIComponent(jobId)}/manifest`;
  const all: AccountImportManifest["files"] = [];
  let cursor = 0;
  let first: AccountImportManifest | null = null;
  // The server can raise its configured max_files above the default 20,000.
  // Its declared total remains the upper bound, while 32 entries per page
  // leaves room for the server's 192 KiB response budget and long paths.
  for (let page = 0; page < Math.max(200, Math.ceil((first?.total_file_count ?? 20_000) / 32)); page += 1) {
    const response = await api.get<AccountImportManifest>(
      cursor === 0 ? path : `${path}?cursor=${cursor}`,
      ACCOUNT_IMPORT_REQUEST_CONFIG
    );
    const value = response.data;
    if (!first) first = value;
    if (!value || value.job_id !== first.job_id ||
        value.source_system !== first.source_system || value.status !== first.status ||
        value.total_file_count !== first.total_file_count ||
        value.total_byte_count !== first.total_byte_count ||
        !Array.isArray(value.files) || all.length + value.files.length > (first.total_file_count ?? 20_000)) {
      throw new Error("Account import manifest pages changed or exceeded the supported limit.");
    }
    all.push(...value.files);
    const next = value.next_cursor;
    if (next === undefined) return { ...first, files: all };
    if (!Number.isSafeInteger(next) || next <= cursor ||
        next !== cursor + value.files.length || next > (first.total_file_count ?? 20_000)) {
      throw new Error("Account import manifest pagination is invalid.");
    }
    cursor = next;
  }
  throw new Error("Account import manifest exceeded the bounded page limit.");
}

export const ACCOUNT_IMPORT_CHUNK_BYTES = 8 * 1024 * 1024;
export const ACCOUNT_IMPORT_DIRECT_FILE_BYTES = 32 * 1024 * 1024;
export const ACCOUNT_IMPORT_BROWSER_HASH_BYTES = 128 * 1024 * 1024;
export const ACCOUNT_IMPORT_HASH_STEP_TIMEOUT_MS = 30_000;

// Native Blob/WebCrypto work cannot be cancelled. A deadline rejects promptly,
// but quarantines its allocation until settlement; direct API retries also fail
// closed. The coordinator drains this ownership inside its cross-tab Web Lock.
const pendingImportVerification = new Set<Promise<void>>();
export async function waitForAccountImportVerification(): Promise<void> {
  while (pendingImportVerification.size) {
    await Promise.all([...pendingImportVerification]);
  }
}
function quarantineImportVerification(work: Promise<unknown>): void {
  const settled = work.then(() => undefined, () => undefined);
  pendingImportVerification.add(settled);
  void settled.then(() => pendingImportVerification.delete(settled));
}

function boundedImportVerification<T>(operation: () => Promise<T>, signal?: AbortSignal): Promise<T> {
  if (signal?.aborted) return Promise.reject(new AccountImportLocalError("Local export verification stopped; staged bytes are retained."));
  return (async () => {
    const nativeWork = Promise.resolve().then(() => {
      if (signal?.aborted) throw new AccountImportLocalError("Verification stopped");
      return operation();
    });
    let rejectDeadline!: (error: AccountImportLocalError) => void;
    const deadline = new Promise<never>((_resolve, reject) => { rejectDeadline = reject; });
    const interrupted = () => rejectDeadline(new AccountImportLocalError("Local export verification stopped; staged bytes are retained."));
    signal?.addEventListener("abort", interrupted, { once: true });
    const timer = setTimeout(() => rejectDeadline(new AccountImportLocalError("Local export verification timed out; the current file operation must finish before retrying. Staged bytes are retained.")), ACCOUNT_IMPORT_HASH_STEP_TIMEOUT_MS);
    try {
      return await Promise.race([nativeWork, deadline]);
    } catch (error) {
      // Report promptly, without pretending that native work was cancelled.
      // Quarantine prevents allocation by retries; the coordinator holds its
      // cross-tab lock until waitForAccountImportVerification settles.
      quarantineImportVerification(nativeWork);
      if (error instanceof AccountImportLocalError) throw error;
      throw new AccountImportLocalError("Local export verification failed or timed out; staged bytes are retained.");
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener("abort", interrupted);
    }
  })();
}

async function digestImportBlob(blob: Blob, signal?: AbortSignal): Promise<string> {
  if (blob.size > ACCOUNT_IMPORT_BROWSER_HASH_BYTES) {
    const { sha256 } = await import("@noble/hashes/sha2.js");
    const incremental = sha256.create();
    for (let offset = 0; offset < blob.size; offset += ACCOUNT_IMPORT_CHUNK_BYTES) {
      if (signal?.aborted) throw new AccountImportLocalError("Local export verification stopped; staged bytes are retained.");
      const piece = blob.slice(offset, Math.min(offset + ACCOUNT_IMPORT_CHUNK_BYTES, blob.size));
      const bytes = await boundedImportVerification(() => piece.arrayBuffer(), signal);
      if (bytes.byteLength !== piece.size) throw new AccountImportLocalError("Selected file size changed; staged bytes are retained.");
      incremental.update(new Uint8Array(bytes));
    }
    if (signal?.aborted) throw new AccountImportLocalError("Local export verification stopped; staged bytes are retained.");
    return Array.from(incremental.digest(), value => value.toString(16).padStart(2, "0")).join("");
  }
  const bytes = await boundedImportVerification(() => blob.arrayBuffer(), signal);
  if (bytes.byteLength !== blob.size) throw new AccountImportLocalError("Selected file size changed; staged bytes are retained.");
  const digest = await boundedImportVerification(() => crypto.subtle.digest("SHA-256", bytes), signal);
  return Array.from(new Uint8Array(digest), value => value.toString(16).padStart(2, "0")).join("");
}

async function uploadLargeAccountImportFile(
  jobId: string, item: AccountImportBrowserFile, signal?: AbortSignal
): Promise<AccountImportJob> {
  if (item.file.size > 2 * 1024 * 1024 * 1024) {
    throw new AccountImportLocalError("This file exceeds the backend 2 GiB file limit. Keep this import and its staged bytes.");
  }
  // The whole original identity is pinned before the first transport part.
  // Native reads/hashing can finish late, but must never lead to a late POST.
  const wholeHash = await digestImportBlob(item.file, signal);
  let offset = 0;
  let job: AccountImportJob | undefined;
  while (offset < item.file.size) {
    if (signal?.aborted) throw new AccountImportLocalError("Local export verification stopped; staged bytes are retained.");
    const piece = item.file.slice(offset, Math.min(offset + ACCOUNT_IMPORT_CHUNK_BYTES, item.file.size));
    const pieceHash = await digestImportBlob(piece, signal);
    if (signal?.aborted) throw new AccountImportLocalError("Local export verification stopped; staged bytes are retained.");
    const form = new FormData();
    form.append("chunk", piece, item.file.name);
    form.append("relative_path", item.relativePath);
    form.append("file_size", String(item.file.size));
    form.append("file_sha256", wholeHash);
    form.append("chunk_sha256", pieceHash);
    form.append("offset", String(offset));
    if (item.file.type) form.append("content_type", item.file.type);
    const response = await api.post<{ job: AccountImportJob; received_bytes: number; complete: boolean }>(
      `${ACCOUNT_IMPORT_BASE_PATH}/${encodeURIComponent(jobId)}/file-chunks`, form,
      { ...ACCOUNT_IMPORT_REQUEST_CONFIG, timeout: accountImportUploadTimeoutMs(piece.size), signal }
    );
    const receipt = response.data;
    const received = receipt?.received_bytes;
    if (receipt?.job?.job_id !== jobId || !Number.isSafeInteger(received) ||
        received < offset + piece.size || received > item.file.size ||
        (received < item.file.size && received % ACCOUNT_IMPORT_CHUNK_BYTES !== 0) ||
        receipt.complete !== (received === item.file.size)) {
      throw new AccountImportLocalError("Invalid bounded upload receipt; staged bytes are retained.");
    }
    job = receipt.job;
    offset = received;
  }
  if (!job) throw new AccountImportLocalError("No logical file was admitted.");
  return job;
}

export async function uploadOpenAIAccountImportBatch(
  jobId: string,
  files: AccountImportBrowserFile[],
  signal?: AbortSignal
): Promise<AccountImportJob> {
  if (pendingImportVerification.size) {
    throw new AccountImportLocalError("Local export verification is still finishing; retry when it settles. Staged bytes are retained.");
  }
  if (files.some(item => item.file.size > ACCOUNT_IMPORT_DIRECT_FILE_BYTES)) {
    if (files.length !== 1) throw new Error("Large files must use one bounded logical-file transfer.");
    return uploadLargeAccountImportFile(jobId, files[0], signal);
  }
  const formData = new FormData();
  for (const item of files) {
    formData.append("files", item.file, item.file.name);
    formData.append("relative_paths", item.relativePath);
  }
  const response = await api.post<AccountImportJob>(
    `${ACCOUNT_IMPORT_BASE_PATH}/${encodeURIComponent(jobId)}/files`,
    formData,
    { ...ACCOUNT_IMPORT_REQUEST_CONFIG, timeout: accountImportUploadTimeoutMs(files.reduce((sum, item) => sum + item.file.size, 0)), signal }
  );
  return response.data;
}

export async function commitOpenAIAccountImport(jobId: string): Promise<AccountImportJob> {
  const response = await api.post<AccountImportJob>(
    `${ACCOUNT_IMPORT_BASE_PATH}/${encodeURIComponent(jobId)}/commit`,
    undefined,
    ACCOUNT_IMPORT_REQUEST_CONFIG
  );
  return response.data;
}

export async function fetchOpenAIAccountImport(jobId: string): Promise<AccountImportJob> {
  const response = await api.get<AccountImportJob>(
    `${ACCOUNT_IMPORT_BASE_PATH}/${encodeURIComponent(jobId)}`,
    ACCOUNT_IMPORT_REQUEST_CONFIG
  );
  return response.data;
}

export function normalizeChatGptImportStats(
  payload: any
): ChatGptImportStats {
  return {
    threads_imported: parseNonNegativeCount(payload?.threads_imported),
    messages_imported: parseNonNegativeCount(payload?.messages_imported),
    projects_created: parseNonNegativeCount(payload?.projects_created),
    projects_reused: parseNonNegativeCount(payload?.projects_reused),
    messages_filtered: parseNonNegativeCount(payload?.messages_filtered),
    embedding_candidates: parseNonNegativeCount(
      payload?.embedding_candidates
    ),
    embeddings_persisted: parseNonNegativeCount(
      payload?.embeddings_persisted
    ),
    embeddings_failed: parseNonNegativeCount(payload?.embeddings_failed),
    embedding_coverage_degraded: Boolean(
      payload?.embedding_coverage_degraded
    ),
  };
}

export async function preflightBackendAvailability(
  timeoutMs = 4000
): Promise<{
  ok: boolean;
  message?: string;
  technicalDetail?: string;
}> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    // /health proves the configured frontend-to-backend path without
    // triggering provider or model inventory work. LLM health can legitimately
    // be slower during cold start and must not gate the browser shell.
    const response = await fetch(resolveBackendUrl("/health"), {
      credentials: "include",
      signal: controller.signal,
    });
    if (!response.ok) {
      return {
        ok: false,
        technicalDetail: `health returned ${response.status}`,
      };
    }
    clearBackendOutage();
    return { ok: true };
  } catch (error: any) {
    if (error?.response) {
      // Non-transport HTTP failures still prove backend reachability.
      return { ok: true };
    }

    const normalized = normalizeImportRuntimeError(error, {
      phase: "preflight",
    });
    return {
      ok: false,
      message: normalized.message,
      technicalDetail: normalized.technicalDetail,
    };
  } finally {
    clearTimeout(timeout);
  }
}

function computeBackendOutageDelayMs(failures: number): number {
  const exp = Math.max(0, failures - 1);
  return Math.min(
    BACKEND_OUTAGE_MAX_MS,
    BACKEND_OUTAGE_BASE_MS * Math.pow(2, exp)
  );
}

function isCanonicalBackendProbe(url: unknown): boolean {
  if (typeof url !== "string") return false;
  let path: string;
  try {
    path = new URL(url, "http://localhost").pathname.replace(/\/+$/, "");
  } catch {
    return false;
  }
  if (/^(?:\/api)?\/(?:health(?:\/chat|\/llm)?|llm\/catalog)$/i.test(path)) return true;

  const actual = new URL(url, "http://localhost");
  return ["/health", "/health/chat", "/health/llm", "/llm/catalog",
    "/api/health", "/api/health/chat", "/api/health/llm", "/api/llm/catalog"]
    .some((probe) => {
      const resolved = new URL(resolveApiUrl(probe), "http://localhost");
      const base = new URL(getRuntimeConfigSync().apiBaseUrl, "http://localhost");
      const basePath = base.pathname.replace(/\/+$/, "");
      const suffix = basePath.toLowerCase().endsWith("/api") ? probe.replace(/^\/api(?=\/)/i, "") : probe;
      const joinedPath = `${basePath}${suffix}`;
      const actualPath = actual.pathname.replace(/\/+$/, "").toLowerCase();
      return (actual.origin === resolved.origin && actualPath === resolved.pathname.replace(/\/+$/, "").toLowerCase()) ||
        (actual.origin === base.origin && actualPath === joinedPath.toLowerCase());
    });
}

function shouldApplyBackendOutageFuse(url: unknown): boolean {
  if (typeof url !== "string") return true;
  // Canonical health and catalog probes must always reach the backend, even
  // while a backend-outage fuse is latched. The fuse is intended to throttle
  // chat/asset traffic during a transient outage; if it also blocks the
  // canonical health surface, the system has no way to observe the backend
  // recovering and the outage state can never clear until the backoff window
  // expires naturally. A successful canonical health response already clears
  // the fuse via the response interceptor, so exempting these paths here
  // restores the recovered-backend signal without disabling outage throttling
  // for the routes that the fuse was designed to protect.
  if (isCanonicalBackendProbe(url)) return false;
  if (/\/assets\/|\.hot-update/i.test(url)) return false;
  return true;
}

// Exported only for the targeted regression tests that pin this seam.
export function shouldClassifyBackendOutageExemptionForTests(
  url: unknown
): boolean {
  return shouldApplyBackendOutageFuse(url);
}

export function isBackendOutageActiveForTests(now = Date.now()): boolean {
  return isBackendOutageActive(now);
}

function applyBackendOutage(reason: string): void {
  backendOutageFailures += 1;
  const delayMs = computeBackendOutageDelayMs(backendOutageFailures);
  backendOutageUntil = Date.now() + delayMs;
  const now = Date.now();
  if (now - lastBackendOutageLogAt >= BACKEND_OUTAGE_LOG_TTL_MS) {
    lastBackendOutageLogAt = now;
    console.warn(
      `[api] backend unavailable (${reason}); throttling requests for ${delayMs}ms`
    );
  }
}

function clearBackendOutage(): void {
  backendOutageFailures = 0;
  backendOutageUntil = 0;
}

function normalizeCompletionTurnId(raw: unknown): string | null {
  if (typeof raw !== "string") return null;
  const trimmed = raw.trim();
  if (!trimmed) return null;
  return UUID_V4ISH_RE.test(trimmed) ? trimmed.toLowerCase() : null;
}

function generateCompletionTurnId(): string {
  const randomUUID = (globalThis as any)?.crypto?.randomUUID;
  if (typeof randomUUID === "function") {
    try {
      return String(randomUUID.call((globalThis as any).crypto));
    } catch {
      // Fall back below.
    }
  }
  const template = "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx";
  return template.replace(/[xy]/g, (char) => {
    const value = Math.floor(Math.random() * 16);
    const nibble = char === "x" ? value : (value & 0x3) | 0x8;
    return nibble.toString(16);
  });
}

function extractCompletionThreadId(url: unknown): number | null {
  const match = pathFromUrl(url).match(CHAT_COMPLETE_PATH_RE);
  if (!match || !match[1]) return null;
  const threadId = Number(match[1]);
  return Number.isFinite(threadId) ? threadId : null;
}

function readCompletionPayload(data: unknown): {
  payload: Record<string, unknown>;
  wasJsonString: boolean;
} {
  if (data && typeof data === "object" && !Array.isArray(data)) {
    return {
      payload: { ...(data as Record<string, unknown>) },
      wasJsonString: false,
    };
  }
  if (typeof data === "string" && data.trim()) {
    try {
      const parsed = JSON.parse(data);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        return {
          payload: { ...(parsed as Record<string, unknown>) },
          wasJsonString: true,
        };
      }
    } catch {
      // Ignore malformed payloads; we'll replace with an object below.
    }
  }
  return { payload: {}, wasJsonString: false };
}

function readCompletionMeta(config: unknown): {
  threadId: number;
  turnId: string | null;
} | null {
  const candidate = config as any;
  const threadId = Number(candidate?.__cfyCompletionThreadId);
  if (!Number.isFinite(threadId)) return null;
  return {
    threadId,
    turnId: normalizeCompletionTurnId(candidate?.__cfyCompletionTurnId),
  };
}

export function getInFlightCompletionTurnId(
  threadId: number | null | undefined
): string | null {
  if (threadId == null) return null;
  const normalizedThreadId = Number(threadId);
  if (!Number.isFinite(normalizedThreadId)) return null;
  return inFlightCompletionTurnByThread.get(normalizedThreadId) ?? null;
}

export function clearInFlightCompletionTurnId(
  threadId: number | null | undefined,
  expectedTurnId?: string | null
): void {
  if (threadId == null) return;
  const normalizedThreadId = Number(threadId);
  if (!Number.isFinite(normalizedThreadId)) return;
  if (expectedTurnId) {
    const current = inFlightCompletionTurnByThread.get(normalizedThreadId);
    if (current !== expectedTurnId) return;
  }
  inFlightCompletionTurnByThread.delete(normalizedThreadId);
}

export function getBackendOutageRemainingMs(now = Date.now()): number {
  return Math.max(0, backendOutageUntil - now);
}

export function isBackendOutageActive(now = Date.now()): boolean {
  return getBackendOutageRemainingMs(now) > 0;
}

function pathFromUrl(value: unknown): string {
  if (typeof value !== "string") return "";
  const trimmed = value.trim();
  if (!trimmed) return "";
  try {
    const parsed = isAbsoluteUrl(trimmed)
      ? new URL(trimmed)
      : new URL(trimmed, "http://localhost");
    return parsed.pathname.toLowerCase();
  } catch {
    return trimmed.split("?")[0]?.toLowerCase() ?? "";
  }
}

function requestGuardWindowMs(
  method: unknown,
  url: unknown
): number {
  const normalizedMethod = String(method ?? "get").toLowerCase();
  if (normalizedMethod !== "get") return 0;
  const path = pathFromUrl(url);
  if (!path) return 0;
  if (/\/api\/events$|\/events$/.test(path)) return 4000;
  // Chat-critical reads must never be dropped by client-side throttling.
  if (/\/chat\/\d+\/messages$/.test(path)) return 0;
  if (/\/chat\/\d+\/profile$/.test(path)) return 0;
  if (/\/chat\/threads$/.test(path)) return 0;
  if (/\/health\/llm$/.test(path)) return 0;
  // Catalog fetches can be intentionally triggered by menu open + refresh polling.
  if (/\/llm\/catalog$/.test(path)) return 0;
  if (/\/ui\/session$/.test(path)) return 0;
  // Project cache and shell hydration may issue close-in-time reads.
  if (/\/projects$/.test(path) || /\/api\/projects$/.test(path)) return 0;
  return 0;
}

function shouldThrottleDuplicateRequest(
  method: unknown,
  url: unknown
): { throttled: boolean; waitMs: number; key: string } {
  const windowMs = requestGuardWindowMs(method, url);
  if (windowMs <= 0) {
    return { throttled: false, waitMs: 0, key: "" };
  }
  const key = `${String(method ?? "get").toLowerCase()}:${pathFromUrl(url)}`;
  const now = Date.now();
  const previous = lastRequestByKey.get(key) ?? 0;
  const delta = now - previous;
  if (delta < windowMs) {
    return { throttled: true, waitMs: windowMs - delta, key };
  }
  lastRequestByKey.set(key, now);
  return { throttled: false, waitMs: 0, key };
}

function isRequestGuardEnabled(): boolean {
  const raw = readRuntimeEnv("VITE_ENABLE_REQUEST_GUARD", "true")
    .trim()
    .toLowerCase();
  if (!raw) return true;
  return !["0", "false", "off", "no"].includes(raw);
}

export function refreshApiBaseUrl(): string {
  const runtimeConfig = getRuntimeConfigSync();
  api.defaults.baseURL = runtimeConfig.apiBaseUrl;
  return runtimeConfig.apiBaseUrl;
}

/**
 * Central Axios instance for the frontend.
 * Reads `VITE_API_BASE_URL` at build time; defaults to "/api".
 */
const api = axios.create({
  baseURL: getRuntimeConfigSync().apiBaseUrl,
  withCredentials: true,
  timeout: DEFAULT_TIMEOUT_MS,
});

api.interceptors.request.use((config) => {
  const canonicalProbe = isCanonicalBackendProbe(config.url);
  (config as any).__cfyCanonicalBackendProbe = canonicalProbe;
  const now = Date.now();
  if (
    !(config as { __cfyDurableAccountImport?: boolean }).__cfyDurableAccountImport &&
    shouldApplyBackendOutageFuse(config.url) &&
    backendOutageUntil > now
  ) {
    const waitMs = backendOutageUntil - now;
    const fuseError = Object.assign(
      new Error(`backend outage fuse active (${waitMs}ms)`),
      { code: "ERR_BACKEND_OUTAGE_FUSE", waitMs }
    );
    return Promise.reject(fuseError);
  }

  const headers = config.headers ?? {};
  const getHeader =
    typeof (headers as { get?: (key: string) => string | undefined }).get ===
    "function"
      ? (key: string) =>
          (headers as { get: (key: string) => string | undefined }).get(key)
      : undefined;
  const setHeader =
    typeof (headers as { set?: (key: string, value: string) => void }).set ===
    "function"
      ? (key: string, value: string) =>
          (headers as { set: (key: string, value: string) => void }).set(
            key,
            value
          )
      : (key: string, value: string) => {
          (headers as Record<string, string>)[key] = value;
        };

  const existingAuthorization =
    getHeader?.("Authorization") ??
    getHeader?.("authorization") ??
    (headers as Record<string, string | undefined>)["Authorization"] ??
    (headers as Record<string, string | undefined>)["authorization"];
  const existingApiKey =
    getHeader?.("X-API-Key") ??
    getHeader?.("x-api-key") ??
    (headers as Record<string, string | undefined>)["X-API-Key"] ??
    (headers as Record<string, string | undefined>)["x-api-key"];

  const token = getAuthToken();
  const runtimeApiKey = getRuntimeApiKey();
  const remoteAuth = isRemoteAuthMode();
  if (!remoteAuth) {
    if (runtimeApiKey && !existingApiKey) {
      setHeader("X-API-Key", runtimeApiKey);
    } else if (!token) {
      const devApiKey = resolveDevApiKey();
      if (devApiKey && !existingAuthorization && !existingApiKey) {
        setHeader("X-API-Key", devApiKey);
      }
    }
  }
  if (token && !existingAuthorization) {
    setHeader("Authorization", `Bearer ${token}`);
  }
  config.headers = headers;

  const runtimeConfig = getRuntimeConfigSync();
  if (runtimeConfig.mode === "tauri" && runtimeConfig.apiBaseUrl) {
    config.baseURL = runtimeConfig.apiBaseUrl;
  }

  if (typeof config.url === "string" && !isAbsoluteUrl(config.url)) {
    const resolvedUrl = resolveApiUrl(config.url, runtimeConfig);
    if (isAbsoluteUrl(resolvedUrl)) {
      config.baseURL = undefined;
      config.url = resolvedUrl;
    } else {
      config.url = resolvedUrl;
    }
  }

  const baseURL = String(
    config.baseURL ?? api.defaults.baseURL ?? ""
  ).replace(/\/+$/, "");
  if (
    baseURL.endsWith("/api") &&
    typeof config.url === "string" &&
    config.url.startsWith("/api/")
  ) {
    config.url = config.url.replace(/^\/api/, "");
  }

  const isPostCompletionRequest =
    String(config.method ?? "get").toLowerCase() === "post";
  const completionThreadId = isPostCompletionRequest
    ? extractCompletionThreadId(config.url)
    : null;
  if (completionThreadId != null) {
    const { payload, wasJsonString } = readCompletionPayload(config.data);
    const requestedTurnId = normalizeCompletionTurnId(payload.turn_id ?? payload.turnId);
    // Use per-request turn ids by default; do not carry stale ids between requests.
    const turnId = requestedTurnId || generateCompletionTurnId();
    payload.turn_id = turnId;
    config.data = wasJsonString ? JSON.stringify(payload) : payload;
    inFlightCompletionTurnByThread.set(completionThreadId, turnId);
    (config as any).__cfyCompletionThreadId = completionThreadId;
    (config as any).__cfyCompletionTurnId = turnId;
  }

  const guard = isRequestGuardEnabled()
    ? shouldThrottleDuplicateRequest(config.method, config.url)
    : { throttled: false, waitMs: 0, key: "" };
  if (guard.throttled) {
    const now = Date.now();
    if (now - lastRequestGuardLogAt >= REQUEST_GUARD_LOG_TTL_MS) {
      lastRequestGuardLogAt = now;
      console.warn(
        `[api] request guard throttled ${guard.key} for ${guard.waitMs}ms`
      );
    }
    const guardError = Object.assign(
      new Error(`request guard active (${guard.waitMs}ms)`),
      { code: "ERR_CLIENT_RATE_GUARD", waitMs: guard.waitMs }
    );
    return Promise.reject(guardError);
  }
  return config;
});

api.interceptors.response.use(
  (response) => {
    const completionMeta = readCompletionMeta(response?.config);
    if (completionMeta) {
      const returnedTurnId = normalizeCompletionTurnId(response?.data?.turn_id);
      if (returnedTurnId) {
        inFlightCompletionTurnByThread.set(completionMeta.threadId, returnedTurnId);
      }
    }
    // Only canonical health/catalog responses prove the Guardian backend is
    // healthy enough to lift a latched outage fuse. A successful chat or asset
    // response does not — those routes can succeed while the canonical
    // surfaces are still in transport-failure recovery.
    if ((response?.config as any)?.__cfyCanonicalBackendProbe) {
      clearBackendOutage();
    }
    return response;
  },
  (error) => {
    const completionMeta = readCompletionMeta(error?.config);
    if (completionMeta) {
      clearInFlightCompletionTurnId(
        completionMeta.threadId,
        completionMeta.turnId
      );
    }

    // Dependency diagnostics can time out while Guardian still serves reads.
    // Keep the diagnostic failure, but let ordinary requests reach Guardian.
    const diagnosticTimedOut =
      error?.config?.__cfyCanonicalBackendProbe &&
      /\/health\/(chat|llm)$/.test(pathFromUrl(error.config.url).replace(/\/+$/, "")) &&
      (error?.code === "ECONNABORTED" || error?.code === "ETIMEDOUT");
    if (!diagnosticTimedOut && isBackendTransportError(error)) {
      applyBackendOutage("transport");
    } else if (isBackendProxyOutageResponse(error)) {
      applyBackendOutage(`proxy:${Number(error?.response?.status ?? 0)}`);
    }

    if (
      error?.response?.status === 401 &&
      isExplicitAccountSessionFailure(error)
    ) {
      clearAuthTokenAfterUnauthorized();
      markAuthUnauthenticatedFrom401();
    }
    return Promise.reject(error);
  }
);

(api as any).getInFlightCompletionTurnId = getInFlightCompletionTurnId;
(api as any).clearInFlightCompletionTurnId = clearInFlightCompletionTurnId;

export async function fetchLatestRagTrace(
  threadId: number
): Promise<Record<string, unknown>> {
  const response = await api.get<Record<string, unknown>>(
    buildLatestRagTracePath(threadId)
  );
  return response.data;
}

export type PersonalFactRecord = {
  id: number;
  user_id: string;
  key: string;
  value: string;
  status: string;
  confidence: number;
  is_active: boolean;
  last_confirmed_at: string | null;
  created_at: string | null;
  updated_at: string | null;
  guardrail_metadata?: GuardrailMetadata | null;
};

export type GuardrailMetadata = {
  disposition?: string;
  reasons?: string[];
  runtime_eligible?: boolean;
  review_required?: boolean;
  promotion_blocked?: boolean;
};

export type PersonalFactEvidenceRecord = {
  id: number;
  fact_id: number;
  source_message_id: number | null;
  excerpt: string | null;
  modality: string;
  confidence: number;
  source_type: string;
  evidence_meta: Record<string, unknown> | null;
  created_at: string | null;
};

export type PersonalFactRevisionRecord = {
  id: number;
  fact_id: number;
  actor: string;
  action: string;
  field_changed: string | null;
  old_value: string | null;
  new_value: string | null;
  reason: string | null;
  created_at: string | null;
};

type PersonalFactsListResponse = {
  ok?: boolean;
  facts?: PersonalFactRecord[];
};

type PersonalFactDetailResponse = {
  ok?: boolean;
  fact?: PersonalFactRecord | null;
  evidence?: PersonalFactEvidenceRecord[];
};

type PersonalFactEvidenceResponse = {
  ok?: boolean;
  evidence?: PersonalFactEvidenceRecord[];
};

type PersonalFactRevisionsResponse = {
  ok?: boolean;
  revisions?: PersonalFactRevisionRecord[];
};

type PersonalFactUpdateResponse = {
  ok?: boolean;
  fact?: PersonalFactRecord | null;
};

type PersonalFactUpdateBody = {
  confidence?: number;
  reason?: string;
  status?: string;
  value?: string;
};

// ── Fact Candidate Review ──

export type FactCandidate = PersonalFactRecord & {
  _evidence?: PersonalFactEvidenceRecord[];
};

export type FactCandidateListResponse = {
  ok: boolean;
  facts: PersonalFactRecord[];
  total: number;
  limit: number;
  offset: number;
};

export type ApproveFactCandidateRequest = {
  value?: string;
  key?: string;
  confidence?: number;
  reason?: string;
  force_sensitive?: boolean;
  override_guardrail?: boolean;
  override_note?: string | null;
};

export type RejectFactCandidateRequest = {
  reason?: string;
};

export type FactCandidateUpdateResponse = {
  ok: boolean;
  fact: PersonalFactRecord | null;
};

const PERSONAL_FACTS_BASE_PATH = "/api/personal-facts";

function personalFactPath(factId: number | string): string {
  return `${PERSONAL_FACTS_BASE_PATH}/${normalizePathSegment(factId)}`;
}

function buildPersonalFactUpdateBody(
  body: PersonalFactUpdateBody
): PersonalFactUpdateBody {
  return {
    ...(body.value !== undefined ? { value: body.value } : {}),
    ...(body.status !== undefined ? { status: body.status } : {}),
    ...(body.confidence !== undefined ? { confidence: body.confidence } : {}),
    ...(body.reason !== undefined ? { reason: body.reason } : {}),
  };
}

export async function fetchPersonalFacts(params: {
  activeOnly?: boolean;
  limit?: number;
  status?: string | null;
} = {}): Promise<PersonalFactRecord[]> {
  const response = await api.get<PersonalFactsListResponse>(
    PERSONAL_FACTS_BASE_PATH,
    {
      params: {
        ...(params.status ? { status: params.status } : {}),
        active_only: params.activeOnly ?? true,
        ...(params.limit !== undefined ? { limit: params.limit } : {}),
      },
    }
  );
  return Array.isArray(response.data?.facts) ? response.data.facts : [];
}

export async function fetchPersonalFact(
  factId: number
): Promise<{ evidence: PersonalFactEvidenceRecord[]; fact: PersonalFactRecord | null }> {
  const response = await api.get<PersonalFactDetailResponse>(
    personalFactPath(factId)
  );
  return {
    fact: response.data?.fact ?? null,
    evidence: Array.isArray(response.data?.evidence)
      ? response.data.evidence
      : [],
  };
}

export async function updatePersonalFact(
  factId: number,
  body: PersonalFactUpdateBody
): Promise<PersonalFactRecord | null> {
  const response = await api.patch<PersonalFactUpdateResponse>(
    personalFactPath(factId),
    buildPersonalFactUpdateBody(body)
  );
  return response.data?.fact ?? null;
}

export async function archivePersonalFact(
  factId: number,
  reason?: string
): Promise<PersonalFactRecord | null> {
  return updatePersonalFact(factId, {
    reason,
    status: "archived",
  });
}

export async function confirmPersonalFact(
  factId: number,
  reason?: string
): Promise<PersonalFactRecord | null> {
  const response = await api.post<PersonalFactUpdateResponse>(
    `${personalFactPath(factId)}/confirm`,
    reason !== undefined ? { reason } : {}
  );
  return response.data?.fact ?? null;
}

export async function disputePersonalFact(
  factId: number,
  reason?: string
): Promise<PersonalFactRecord | null> {
  const response = await api.post<PersonalFactUpdateResponse>(
    `${personalFactPath(factId)}/dispute`,
    reason !== undefined ? { reason } : {}
  );
  return response.data?.fact ?? null;
}

export async function fetchPersonalFactEvidence(
  factId: number
): Promise<PersonalFactEvidenceRecord[]> {
  const response = await api.get<PersonalFactEvidenceResponse>(
    `${personalFactPath(factId)}/evidence`
  );
  return Array.isArray(response.data?.evidence) ? response.data.evidence : [];
}

export async function fetchPersonalFactRevisions(
  factId: number
): Promise<PersonalFactRevisionRecord[]> {
  const response = await api.get<PersonalFactRevisionsResponse>(
    `${personalFactPath(factId)}/revisions`
  );
  return Array.isArray(response.data?.revisions) ? response.data.revisions : [];
}

// ── Fact Candidate Review API helpers ──

function candidateReviewPath(
  candidateId: number | string,
  action: string
): string {
  return `${PERSONAL_FACTS_BASE_PATH}/candidates/${normalizePathSegment(candidateId)}/${action}`;
}

export async function listFactCandidates(params: {
  status?: string | null;
  thread_id?: number | null;
  limit?: number;
  offset?: number;
} = {}): Promise<FactCandidateListResponse> {
  const response = await api.get<FactCandidateListResponse>(
    `${PERSONAL_FACTS_BASE_PATH}/candidates`,
    {
      params: {
        ...(params.status ? { status: params.status } : {}),
        ...(params.thread_id !== undefined && params.thread_id !== null
          ? { thread_id: params.thread_id }
          : {}),
        ...(params.limit !== undefined ? { limit: params.limit } : {}),
        ...(params.offset !== undefined ? { offset: params.offset } : {}),
      },
    }
  );
  return {
    ok: response.data?.ok ?? false,
    facts: Array.isArray(response.data?.facts) ? response.data.facts : [],
    total: response.data?.total ?? 0,
    limit: response.data?.limit ?? 0,
    offset: response.data?.offset ?? 0,
  };
}

export async function approveFactCandidate(
  candidateId: number,
  body: ApproveFactCandidateRequest = {}
): Promise<PersonalFactRecord | null> {
  const response = await api.post<FactCandidateUpdateResponse>(
    candidateReviewPath(candidateId, "approve"),
    body
  );
  return response.data?.fact ?? null;
}

export async function rejectFactCandidate(
  candidateId: number,
  body: RejectFactCandidateRequest = {}
): Promise<PersonalFactRecord | null> {
  const response = await api.post<FactCandidateUpdateResponse>(
    candidateReviewPath(candidateId, "reject"),
    body
  );
  return response.data?.fact ?? null;
}

export async function getRecentFactCandidatesDebug(
  limit: number = 10
): Promise<FactCandidateListResponse> {
  const response = await api.get<{ ok: boolean; facts: PersonalFactRecord[]; count: number }>(
    `${PERSONAL_FACTS_BASE_PATH}/candidates/debug/recent`,
    { params: { limit: Math.max(1, Math.min(limit, 20)) } }
  );
  return {
    ok: response.data?.ok ?? false,
    facts: Array.isArray(response.data?.facts) ? response.data.facts : [],
    total: response.data?.count ?? 0,
    limit,
    offset: 0,
  };
}

export async function fetchProviderState() {
  // Use the authenticated runtime client so packaged desktop mode keeps the
  // in-memory desktop API key attached to the provider health probe.
  const res = await api.get("/health/llm");
  const json = res?.data ?? {};

  console.log("[provider-state:raw]", json);

  return json;
}

export type CodingLoopRunStatus =
  | "queued"
  | "running"
  | "succeeded"
  | "success"
  | "completed"
  | "failed"
  | "failed_retryable"
  | "failed_fatal"
  | "canceled"
  | "cancelled"
  | "escalated"
  | string;

export type CodingLoopArtifact = {
  kind?: string;
  name?: string;
  ref?: string;
  uri?: string;
  status?: string;
  sha256?: string;
  size_bytes?: number;
};

export type CodingLoopResult = {
  status?: string;
  coding_result_status?: string;
  summary?: string;
  files_changed_count?: number;
  error_code?: string;
  error_message?: string;
  validation_results?: Record<string, unknown>;
  validation_result?: Record<string, unknown>;
  final_validation_status?: string;
  commit_hash?: string;
  commit_status?: string;
  delivery_ok?: boolean;
  delivery_status?: string;
  delivery_reason?: string;
  adapter_session_ref?: string;
  artifacts?: CodingLoopArtifact[];
};

export type CodingLoopRun = {
  run_id: string;
  deployment_id?: string | null;
  thread_id?: number | null;
  source_thread_id?: number | null;
  source_message_id?: number | null;
  coding_task_id?: string | null;
  attempt_id?: string | null;
  adapter_kind?: string | null;
  project_id?: string | number | null;
  status?: CodingLoopRunStatus;
  runtime_target?: string | null;
  created_at?: string | null;
  started_at?: string | null;
  ended_at?: string | null;
  error?: string | null;
  result?: CodingLoopResult | null;
};

export type CodingLoopDispatchPayload = {
  coding_task_id: string;
  thread_id: string;
  source_message_id: string;
  attempt_id: string;
  user_id: string;
  project_id: string | null;
  adapter_kind: "pi_codex_runner";
  instructions: string;
  repo_root: string | null;
  context_summary: string | null;
  permission_policy: {
    allow_shell: boolean;
    allow_network: boolean;
    allow_write: boolean;
    allowed_paths: string[];
    max_runtime_seconds: number;
  };
};

export async function dispatchCodingLoop(
  payload: CodingLoopDispatchPayload
): Promise<{ ok: boolean; status?: string; run_id?: string; [key: string]: unknown }> {
  const response = await api.post("/api/agents/coding/execute", payload);
  return response.data;
}

export async function fetchCodingLoopRuns(
  threadId: string | number
): Promise<CodingLoopRun[]> {
  const response = await api.get<{ runs?: CodingLoopRun[] }>(
    `/api/chat/${normalizePathSegment(threadId)}/coding-runs`
  );
  return Array.isArray(response.data?.runs) ? response.data.runs : [];
}

export async function fetchCodingLoopRun(
  runId: string
): Promise<CodingLoopRun | null> {
  const response = await api.get<{ run?: CodingLoopRun }>(
    `/api/agents/runs/${normalizePathSegment(runId)}/coding`
  );
  return response.data?.run ?? null;
}

export default api;
