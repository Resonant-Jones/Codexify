import {
  parseConversationOriginSystem,
  type ConversationOriginSystem,
} from "../../src/contracts/conversationOrigin"
import {
  browserConnectionBlockReason,
  browserOriginPermissionClient,
  isPrivateSafariDesktop,
  privateSafariOrigin,
  requirePrivateSafariSessionStorage,
} from "./browserPlatform"
import { matchesStoredRemoteActivation } from "./chromeStorage"
import {
  buildOriginPermissionPattern,
  createRemoteSessionCredential,
  isRemoteSessionUsable,
  validateAuthenticatedBackendUrl,
  type ConnectionProfile,
  type RemoteConnectionProfile,
  type RemoteSessionCredential,
} from "./connectionProfile"
import { normalizeUserAccentToken, type UserAccentToken } from "../../src/contracts/userAccentTokens"
import { ACCOUNT_AUTH_FAILURE_CODES, ACCOUNT_AUTH_FAILURE_HEADER } from "../../src/contracts/runtimeTokens"

export type CodexifyApiErrorKind =
  | "unreachable"
  | "authentication_rejected"
  | "access_denied"
  | "request_failed"
  | "invalid_response"
  | "permission_missing"

export class CodexifyApiError extends Error {
  readonly kind: CodexifyApiErrorKind
  readonly status: number | null

  constructor(kind: CodexifyApiErrorKind, message: string, status: number | null = null) {
    super(message)
    this.name = "CodexifyApiError"
    this.kind = kind
    this.status = status
  }
}

export interface CodexifyThread {
  id: number
  title: string
  createdAt: string | null
  updatedAt: string | null
  projectId: number | null
  projectName: string | null
  originSystem: ConversationOriginSystem | null
  providerOverride: string | null
  modelOverride: string | null
  threadConfig: CodexifyThreadConfig | null
}

/**
 * The extension's transport-safe projection of the canonical persisted thread
 * configuration. Fields stay nullable when the backend did not provide them;
 * the adapter never invents a default provider, model, or retrieval posture.
 */
export interface CodexifyThreadConfig {
  providerId: string | null
  modelId: string | null
  inferenceMode: string | null
  retrievalSource: string | null
  personaId: string | null
}

export interface CodexifyProject {
  id: number
  name: string
  icon: string | null
}

export interface CodexifyThreadQuery {
  limit?: number
  offset?: number
  projectId?: number | null
  originSystem?: ConversationOriginSystem | null
}

export interface CodexifyThreadPage {
  threads: CodexifyThread[]
  nextOffset: number
  hasMore: boolean
}

export interface CodexifyMessage {
  id: string
  threadId: number
  role: "user" | "assistant" | "system"
  content: string
  createdAt: string | null
  turnId: string | null
}

export interface CodexifyAgentRun {
  run_id: string | null
  runtime_target: string | null
  status: string | null
  thread_id: number | null
  worktree_id: string | null
  worktree_path: string | null
}

export interface CodexifyBrowserApproval {
  id: number | null
  operation: string | null
  request_reason: string | null
  status: string | null
  target: string | null
}

export interface CodexifyApprovalDecision {
  approvalId: number
  operation: string | null
  status: string
  target: string | null
}

export interface CompletionReceipt {
  taskId: string
  requestId: string
  turnId: string
  threadId: number
  acceptanceStatus: string
  acceptanceWarnings: string[]
  messagesUrl: string | null
  traceUrl: string | null
}

/**
 * Explicitly captured browser selection evidence attached to exactly one
 * completion attempt. The backend treats it as untrusted, turn-scoped context
 * that is never persisted, embedded, or written into memory/identity stores.
 */
export interface BrowserSelectionContext {
  content: string
  sourceUrl?: string | null
  sourceTitle?: string | null
  capturedAt?: string
  [key: string]: unknown
}

export interface TaskLifecycleEvent {
  type: string
  state: string | null
  data: Record<string, unknown>
}

export type TaskTerminalOutcome = "completed" | "failed" | "cancelled"

export type DurableAttemptOutcome =
  | { outcome: "completed"; messageId: string }
  | { outcome: "failed" | "cancelled"; messageId: null }

export interface TaskLifecycleCallbacks {
  onOpen?(): void
  onEvent?(event: TaskLifecycleEvent): void
  onTerminal?(outcome: TaskTerminalOutcome, event: TaskLifecycleEvent): void
  onConnectionLost?(): void
  onUnauthorized?(): void
  onAccessDenied?(): void
}

export interface CodexifyProfilePresentation {
  accentToken: UserAccentToken
  displayName: string | null
}

export interface CodexifyExtensionApi {
  close?(): void
  verifyConnection(): Promise<void>
  logout(): Promise<void>
  getUserProfile(): Promise<CodexifyProfilePresentation>
  updateAccentColor(token: UserAccentToken): Promise<void>
  listProjects(): Promise<CodexifyProject[]>
  listThreads(query?: CodexifyThreadQuery): Promise<CodexifyThreadPage>
  getThread(threadId: number): Promise<CodexifyThread>
  createThread(title?: string, projectId?: number | null): Promise<CodexifyThread>
  listMessages(threadId: number, discoveryUrl?: string | null): Promise<CodexifyMessage[]>
  listAgentRuns(threadId: number): Promise<CodexifyAgentRun[]>
  listPendingApprovals(): Promise<CodexifyBrowserApproval[]>
  approveBrowserApproval(approvalId: number, reason: string): Promise<CodexifyApprovalDecision>
  denyBrowserApproval(approvalId: number, reason: string): Promise<CodexifyApprovalDecision>
  persistUserMessage(threadId: number, content: string): Promise<void>
  requestCompletion(
    threadId: number,
    browserContext?: BrowserSelectionContext | null,
  ): Promise<CompletionReceipt>
  cancelTask(taskId: string): Promise<void>
  getDurableAttemptOutcome?(receipt: CompletionReceipt): Promise<DurableAttemptOutcome | null>
  subscribeToTask(receipt: CompletionReceipt, callbacks: TaskLifecycleCallbacks): () => void
}

export interface RemoteLoginCredentials {
  username: string
  password: string
}

type JsonRecord = Record<string, unknown>

const TASK_EVENT_TYPES = [
  "task.created",
  "task.running",
  "task.progress",
  "task.event",
  "task.state",
  "task.completed",
  "task.failed",
  "task.cancelled",
  "completion.error",
]

const SSE_FRAME_SEPARATOR = /(?:\r\n|\r(?=[^\n])|\n)(?:\r\n|\r(?=[^\n])|\n)/u

function asRecord(value: unknown): JsonRecord {
  return value && typeof value === "object" ? (value as JsonRecord) : {}
}

function firstString(record: JsonRecord, ...keys: string[]): string | null {
  for (const key of keys) {
    const value = record[key]
    if (typeof value === "string" && value.trim()) return value.trim()
  }
  return null
}

function parseThreadId(value: unknown): number | null {
  const parsed = typeof value === "number" ? value : Number(value)
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null
}

function normalizeThreadConfig(value: unknown): CodexifyThreadConfig | null {
  if (typeof value === "string") {
    return normalizeThreadConfig(safeJson(value))
  }
  if (!value || typeof value !== "object" || Array.isArray(value)) return null
  const record = asRecord(value)
  return {
    providerId: firstString(record, "provider_id", "providerId", "provider"),
    modelId: firstString(record, "model_id", "modelId", "model"),
    inferenceMode: firstString(
      record,
      "inference_mode",
      "inferenceMode",
      "reasoning_mode",
      "reasoningMode",
    ),
    retrievalSource: firstString(
      record,
      "retrieval_source",
      "retrievalSource",
      "source_mode",
      "sourceMode",
    ),
    personaId: firstString(record, "persona_id", "personaId"),
  }
}

function normalizeThread(value: unknown): CodexifyThread | null {
  const record = asRecord(value)
  const id = parseThreadId(record.id ?? record.thread_id)
  if (id === null) return null
  return {
    id,
    title: firstString(record, "title", "name") ?? `Thread ${id}`,
    createdAt: firstString(record, "created_at", "createdAt"),
    updatedAt: firstString(record, "updated_at", "updatedAt"),
    projectId: parseThreadId(record.project_id ?? record.projectId),
    projectName: firstString(record, "project_name", "projectName"),
    originSystem: parseConversationOriginSystem(
      record.origin_system ?? record.originSystem,
    ),
    providerOverride: firstString(record, "provider_override", "providerOverride"),
    modelOverride: firstString(record, "model_override", "modelOverride"),
    threadConfig: normalizeThreadConfig(record.thread_config ?? record.threadConfig),
  }
}

function normalizeProject(value: unknown): CodexifyProject | null {
  const record = asRecord(value)
  const id = parseThreadId(record.id ?? record.project_id ?? record.projectId)
  const name = firstString(record, "name", "project_name", "projectName")
  if (id === null || name === null) return null
  return {
    id,
    name,
    icon: firstString(record, "icon"),
  }
}

function normalizeMessage(value: unknown, fallbackThreadId: number): CodexifyMessage | null {
  const record = asRecord(value)
  const roleValue = firstString(record, "role")?.toLowerCase()
  if (roleValue !== "user" && roleValue !== "assistant" && roleValue !== "system") {
    return null
  }
  const content = firstString(record, "content", "text")
  if (content === null) return null

  const idValue = record.id ?? record.message_id
  const id = typeof idValue === "string" || typeof idValue === "number"
    ? String(idValue)
    : `${fallbackThreadId}:${roleValue}:${firstString(record, "created_at") ?? content}`

  return {
    id,
    threadId: parseThreadId(record.thread_id) ?? fallbackThreadId,
    role: roleValue,
    content,
    createdAt: firstString(record, "created_at", "createdAt"),
    turnId: firstString(record, "turn_id", "turnId"),
  }
}

function normalizeAgentRun(value: unknown): CodexifyAgentRun | null {
  const record = asRecord(value)
  const status = firstString(record, "status")
  if (!status) return null
  return {
    run_id: firstString(record, "run_id", "runId"),
    runtime_target: firstString(record, "runtime_target", "runtimeTarget"),
    status,
    thread_id: parseThreadId(record.thread_id ?? record.threadId),
    worktree_id: firstString(record, "worktree_id", "worktreeId"),
    worktree_path: firstString(record, "worktree_path", "worktreePath"),
  }
}

function normalizeBrowserApproval(value: unknown): CodexifyBrowserApproval | null {
  const record = asRecord(value)
  const idValue = typeof record.id === "number" ? record.id : Number(record.id)
  const id = Number.isInteger(idValue) && idValue > 0 ? idValue : null
  if (id === null) return null
  return {
    id,
    operation: firstString(record, "operation"),
    request_reason: firstString(record, "request_reason", "requestReason"),
    status: firstString(record, "status"),
    target: firstString(record, "target"),
  }
}

function sortMessages(messages: CodexifyMessage[]): CodexifyMessage[] {
  return [...messages].sort((left, right) => {
    const dateCompare = (left.createdAt ?? "").localeCompare(right.createdAt ?? "")
    return dateCompare || left.id.localeCompare(right.id)
  })
}

function safeJson(text: string): unknown {
  if (!text.trim()) return {}
  try {
    return JSON.parse(text) as unknown
  } catch {
    return {}
  }
}

function taskState(data: JsonRecord): string | null {
  return firstString(data, "state", "status", "lifecycle_state")?.toLowerCase() ?? null
}

function terminalOutcome(type: string, state: string | null): TaskTerminalOutcome | null {
  if (type === "task.completed" || state === "completed" || state === "success") {
    return "completed"
  }
  if (type === "task.cancelled" || state === "cancelled" || state === "canceled") {
    return "cancelled"
  }
  if (
    type === "task.failed" ||
    type === "completion.error" ||
    state === "failed" ||
    state === "error"
  ) {
    return "failed"
  }
  return null
}

function correlationValue(data: JsonRecord, key: string): string | null {
  const camelKey = key.replace(/_([a-z])/g, (_match, character: string) => character.toUpperCase())
  const direct = firstString(data, key, camelKey)
  if (direct) return direct

  const nested = asRecord(data.request_correlation ?? data.requestCorrelation)
  return firstString(nested, key, camelKey)
}

/**
 * Task streams are addressed by task ID, but lifecycle payloads can be
 * observed through more than one producer. Ignore payloads whose explicit
 * correlation disagrees with the accepted completion receipt. Missing fields
 * remain compatible with older task.created/task.completed payloads.
 */
export function isTaskLifecycleEventCorrelated(
  event: TaskLifecycleEvent,
  receipt: CompletionReceipt,
): boolean {
  const taskId = correlationValue(event.data, "task_id")
  const requestId = correlationValue(event.data, "request_id")
  const turnId = correlationValue(event.data, "turn_id")
  const threadId = parseThreadId(event.data.thread_id ?? event.data.threadId)

  return (
    (!taskId || taskId === receipt.taskId) &&
    (!requestId || requestId === receipt.requestId) &&
    (!turnId || turnId === receipt.turnId) &&
    (threadId === null || threadId === receipt.threadId)
  )
}

function requireBrowserDispatch(): void {
  const reason = browserConnectionBlockReason()
  if (reason) throw new CodexifyApiError("request_failed", reason)
}

async function requireEndpointAccess(
  endpoint: string,
  url: string,
  signal?: AbortSignal | null,
  checkSession?: () => void | Promise<void>,
): Promise<void> {
  requireBrowserDispatch()
  signal?.throwIfAborted()
  if (isPrivateSafariDesktop()) {
    const target = new URL(url)
    if (endpoint !== privateSafariOrigin() || target.protocol !== "https:" ||
        target.origin !== endpoint || target.username || target.password) {
      throw new CodexifyApiError("permission_missing", "Select the private HTTPS origin configured for this build.")
    }
    try {
      await requirePrivateSafariSessionStorage()
    } catch {
      throw new CodexifyApiError("authentication_rejected", "Trusted extension session storage is required.")
    }
  }
  if (!(await browserOriginPermissionClient.contains(buildOriginPermissionPattern(endpoint)))) {
    throw new CodexifyApiError("permission_missing", "Browser host access is required for this server.")
  }
  if (checkSession) await checkSession()
  signal?.throwIfAborted()
}

async function fetchAtEndpoint(
  endpoint: string,
  url: string,
  init: RequestInit,
  checkSession?: () => void | Promise<void>,
): Promise<Response> {
  await requireEndpointAccess(endpoint, url, init.signal, checkSession)
  init.signal?.throwIfAborted()
  return fetch(url, {
    ...init,
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
  })
}

async function fetchWithTimeout(
  endpoint: string,
  url: string,
  init: RequestInit,
  checkSession?: () => void | Promise<void>,
): Promise<Response> {
  const timeout = AbortSignal.timeout(15_000)
  const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout
  return fetchAtEndpoint(endpoint, url, { ...init, signal }, checkSession)
}

export async function loginRemoteSession(
  backendBaseUrl: string,
  credentials: RemoteLoginCredentials,
  signal?: AbortSignal,
): Promise<RemoteSessionCredential> {
  const endpoint = validateAuthenticatedBackendUrl(backendBaseUrl, "remote")
  const username = credentials.username.trim()
  if (!username || !credentials.password) {
    throw new CodexifyApiError(
      "authentication_rejected",
      "Enter the Codexify username and password.",
    )
  }

  let response: Response
  try {
    response = await fetchWithTimeout(endpoint, `${endpoint}/api/auth/login`, {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ username, password: credentials.password }),
      signal,
    })
  } catch (error) {
    if (error instanceof CodexifyApiError) throw error
    throw new CodexifyApiError(
      "unreachable",
      "The Codexify runtime could not be reached at this address.",
    )
  }

  if (response.status === 401 || response.status === 403) {
    throw new CodexifyApiError(
      "authentication_rejected",
      "The runtime rejected the Codexify username or password.",
      response.status,
    )
  }
  if (!response.ok) {
    throw new CodexifyApiError(
      "request_failed",
      `The Codexify login request failed with status ${response.status}.`,
      response.status,
    )
  }

  const body = asRecord(safeJson(await response.text()))
  const token = firstString(body, "token")
  const userId = firstString(body, "user_id", "userId")
  const expiresAt = Number(body.expires_at ?? body.expiresAt)
  if (isPrivateSafariDesktop()) {
    await requireEndpointAccess(endpoint, `${endpoint}/api/auth/login`, signal)
    if (expiresAt <= Date.now() / 1000) {
      throw new CodexifyApiError("authentication_rejected", "The remote session expired.")
    }
  }
  try {
    return createRemoteSessionCredential({
      backendBaseUrl: endpoint,
      token: token ?? "",
      userId: userId ?? "",
      expiresAt,
    })
  } catch {
    throw new CodexifyApiError(
      "invalid_response",
      "The runtime returned an invalid remote session.",
    )
  }
}

export class FetchCodexifyExtensionApi implements CodexifyExtensionApi {
  private readonly backendBaseUrl: string
  private readonly authHeaders: Record<string, string>
  private readonly sessionExpiresAt: number | null
  private readonly sessionUserId: string | null
  private readonly privateSession: {
    profile: RemoteConnectionProfile
    credential: RemoteSessionCredential
  } | null = null
  private readonly connection = new AbortController()

  constructor(
    profile: ConnectionProfile,
    remoteSession: RemoteSessionCredential | null = null,
  ) {
    this.backendBaseUrl = validateAuthenticatedBackendUrl(profile.backendBaseUrl, profile.authMode)
    this.sessionExpiresAt = profile.sessionExpiresAt
    this.sessionUserId = profile.sessionUserId
    if (profile.authMode === "local") {
      if (isPrivateSafariDesktop()) {
        throw new CodexifyApiError("authentication_rejected", "Desktop Safari requires a private account session.")
      }
      this.authHeaders = { "X-API-Key": profile.apiKey }
      return
    }
    if (!isRemoteSessionUsable(remoteSession, profile)) {
      throw new CodexifyApiError(
        "authentication_rejected",
        "The remote session is missing or no longer matches this connection.",
      )
    }
    this.authHeaders = { Authorization: `Bearer ${remoteSession.token}` }
    if (isPrivateSafariDesktop()) {
      this.privateSession = { profile: { ...profile }, credential: { ...remoteSession } }
    }
  }

  close(): void {
    this.connection.abort()
  }

  async verifyConnection(): Promise<void> {
    await this.fetchReachabilityProbe()
    await this.listThreads({ limit: 1 })
  }

  async logout(): Promise<void> {
    if (!("Authorization" in this.authHeaders)) return
    await this.requestJson("/api/auth/logout", { method: "POST" }, this.privateSession ? AbortSignal.timeout(3000) : null)
  }

  async listProjects(): Promise<CodexifyProject[]> {
    const body = await this.requestJson("/api/projects")
    const rawProjects = Array.isArray(body)
      ? body
      : Array.isArray(asRecord(body).projects)
        ? asRecord(body).projects as unknown[]
        : []
    return rawProjects
      .map(normalizeProject)
      .filter((project): project is CodexifyProject => project !== null)
  }

  async listThreads(query: CodexifyThreadQuery = {}): Promise<CodexifyThreadPage> {
    const limit = query.limit ?? 50
    const offset = query.offset ?? 0
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    })
    if (query.projectId !== null && query.projectId !== undefined) {
      params.set("project_id", String(query.projectId))
    }
    if (query.originSystem !== null && query.originSystem !== undefined) {
      params.set("origin_system", query.originSystem)
    }
    const body = asRecord(await this.requestJson(`/api/chat/threads?${params.toString()}`))
    const rawThreads = Array.isArray(body.threads) ? body.threads : []
    const nextOffset = Number(body.next_offset ?? body.nextOffset)
    const backendHasMore = typeof body.has_more === "boolean"
      ? body.has_more
      : typeof body.hasMore === "boolean"
        ? body.hasMore
        : rawThreads.length >= limit
    return {
      threads: rawThreads
        .map(normalizeThread)
        .filter((thread): thread is CodexifyThread => thread !== null),
      nextOffset: Number.isFinite(nextOffset) && nextOffset > offset
        ? nextOffset
        : offset + rawThreads.length,
      hasMore: rawThreads.length > 0 && backendHasMore,
    }
  }

  async getThread(threadId: number): Promise<CodexifyThread> {
    const body = asRecord(await this.requestJson(`/api/chat/threads/${threadId}`))
    const thread = normalizeThread(body.thread ?? body)
    if (!thread) {
      throw new CodexifyApiError("invalid_response", "The backend returned an invalid thread.")
    }
    return thread
  }

  async createThread(
    title = "New Chat",
    projectId: number | null = null,
  ): Promise<CodexifyThread> {
    const body = asRecord(await this.requestJson("/api/chat/threads", {
      method: "POST",
      body: JSON.stringify({
        title,
        ...(projectId !== null ? { project_id: projectId } : {}),
      }),
    }))
    const thread = normalizeThread(body.thread ?? body)
    if (!thread) {
      const fallback = normalizeThread({ ...body, title })
      if (fallback) return fallback
      throw new CodexifyApiError("invalid_response", "The backend returned an invalid thread.")
    }
    return thread
  }

  async listMessages(
    threadId: number,
    discoveryUrl: string | null = null,
  ): Promise<CodexifyMessage[]> {
    const path = discoveryUrl ?? `/api/chat/${threadId}/messages?limit=500`
    const body = asRecord(await this.requestJson(path))
    const rawMessages = Array.isArray(body.messages) ? body.messages : []
    return sortMessages(
      rawMessages
        .map((message) => normalizeMessage(message, threadId))
        .filter((message): message is CodexifyMessage => message !== null),
    )
  }

  async listAgentRuns(threadId: number): Promise<CodexifyAgentRun[]> {
    const body = asRecord(
      await this.requestJson(`/api/chat/${threadId}/agent-runs`),
    )
    const rawRuns = Array.isArray(body.runs) ? body.runs : []
    return rawRuns
      .map(normalizeAgentRun)
      .filter((run): run is CodexifyAgentRun => run !== null)
  }

  async listPendingApprovals(): Promise<CodexifyBrowserApproval[]> {
    const body = asRecord(
      await this.requestJson("/api/browser/approvals?status_value=PENDING"),
    )
    const rawApprovals = Array.isArray(body.items) ? body.items : []
    return rawApprovals
      .map(normalizeBrowserApproval)
      .filter((approval): approval is CodexifyBrowserApproval => approval !== null)
  }

  async approveBrowserApproval(
    approvalId: number,
    reason: string,
  ): Promise<CodexifyApprovalDecision> {
    return this.decideBrowserApproval(approvalId, "approve", reason)
  }

  async denyBrowserApproval(
    approvalId: number,
    reason: string,
  ): Promise<CodexifyApprovalDecision> {
    return this.decideBrowserApproval(approvalId, "deny", reason)
  }

  async persistUserMessage(threadId: number, content: string): Promise<void> {
    await this.requestJson(`/api/chat/${threadId}/messages`, {
      method: "POST",
      body: JSON.stringify({ role: "user", content }),
    })
  }

  async requestCompletion(
    threadId: number,
    browserContext: BrowserSelectionContext | null = null,
  ): Promise<CompletionReceipt> {
    if (isPrivateSafariDesktop() && browserContext) {
      throw new CodexifyApiError("request_failed", "Desktop Safari does not support page attachments.")
    }
    const requestId = crypto.randomUUID()
    const turnId = crypto.randomUUID()
    const body = asRecord(await this.requestJson(`/api/chat/${threadId}/complete`, {
      method: "POST",
      headers: { "X-Request-ID": requestId },
      body: JSON.stringify({
        turn_id: turnId,
        ...(browserContext ? { browser_context: browserContext } : {}),
      }),
    }))

    const taskId = firstString(body, "task_id", "taskId")
    if (!taskId) {
      throw new CodexifyApiError(
        "invalid_response",
        "The backend accepted no observable completion task.",
      )
    }

    const warnings = Array.isArray(body.acceptance_warnings)
      ? body.acceptance_warnings.filter((value): value is string => typeof value === "string")
      : []

    if (this.privateSession && (body.request_id !== requestId || body.turn_id !== turnId || body.thread_id !== threadId)) {
      throw new CodexifyApiError("invalid_response", "The completion receipt does not match the submitted attempt.")
    }

    return {
      taskId,
      requestId: firstString(body, "request_id", "requestId") ?? requestId,
      turnId: firstString(body, "turn_id", "turnId") ?? turnId,
      threadId: parseThreadId(body.thread_id ?? body.threadId) ?? threadId,
      acceptanceStatus: firstString(body, "acceptance_status", "status") ?? "accepted",
      acceptanceWarnings: warnings,
      messagesUrl: firstString(body, "messages_url", "messagesUrl"),
      traceUrl: firstString(body, "trace_url", "traceUrl"),
    }
  }

  async cancelTask(taskId: string): Promise<void> {
    await this.requestJson(`/api/tasks/${encodeURIComponent(taskId)}/cancel`, {
      method: "POST",
    })
  }

  async getDurableAttemptOutcome(receipt: CompletionReceipt): Promise<DurableAttemptOutcome | null> {
    let offset = 0
    while (true) {
      const path = `/api/chat/threads/${receipt.threadId}/tasks?limit=100&offset=${offset}`
      const page = asRecord(await this.requestJson(path))
      if (page.thread_id !== receipt.threadId || !Array.isArray(page.tasks)) {
        throw new CodexifyApiError("invalid_response", "The backend returned an invalid thread receipt page.")
      }
      const row = page.tasks.map(asRecord).find((task) => task.task_id === receipt.taskId)
      if (row) {
        if (row.request_id !== receipt.requestId || row.turn_id !== receipt.turnId || row.thread_id !== receipt.threadId) {
          throw new CodexifyApiError("invalid_response", "The stored attempt identity does not match the accepted receipt.")
        }
        if (row.state !== "terminal") return null
        const id = row.completed_message_id
        if (row.event_type === "task.completed" && row.reason === "durable_completion_recorded" &&
            typeof id === "number" && Number.isSafeInteger(id) && id > 0) {
          return { outcome: "completed", messageId: String(id) }
        }
        if (row.reason === "durable_terminal_outcome_recorded") {
          if (row.event_type === "task.failed") return { outcome: "failed", messageId: null }
          if (row.event_type === "task.cancelled") return { outcome: "cancelled", messageId: null }
        }
        return null
      }
      if (page.has_more !== true) return null
      if (page.tasks.length === 0 || page.next_offset !== offset + page.tasks.length) {
        throw new CodexifyApiError("invalid_response", "The backend returned an invalid task receipt offset.")
      }
      offset = page.next_offset
    }
  }

  async getUserProfile(): Promise<CodexifyProfilePresentation> {
    const body = asRecord(await this.requestJson("/api/user/profile"))
    const profile = asRecord(body.profile ?? body)
    const userId = firstString(profile, "user_id", "userId")
    if (this.sessionUserId && userId && userId !== this.sessionUserId) {
      throw new CodexifyApiError("invalid_response", "The account profile does not match the active session.")
    }
    return {
      accentToken: normalizeUserAccentToken(profile.accent_color ?? profile.accentColor),
      displayName: this.sessionUserId !== null && this.sessionUserId === userId
        ? firstString(profile, "display_name", "displayName")
        : null,
    }
  }

  async updateAccentColor(token: UserAccentToken): Promise<void> {
    await this.requestJson("/api/user/profile", {
      method: "PATCH",
      body: JSON.stringify({ accent_color: token }),
    })
  }

  subscribeToTask(receipt: CompletionReceipt, callbacks: TaskLifecycleCallbacks): () => void {
    requireBrowserDispatch()
    const url = this.resolveUrl(`/api/tasks/${encodeURIComponent(receipt.taskId)}/events`)
    const observation = new AbortController()
    const signal = AbortSignal.any([observation.signal, this.connection.signal])
    let lastEventId = ""
    let retryInterval = 500
    let retryAttempt = 0
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined

    const stop = (): void => {
      observation.abort()
      clearTimeout(reconnectTimer)
      signal.removeEventListener("abort", stop)
    }
    signal.addEventListener("abort", stop, { once: true })

    const receive = (frame: string): void => {
      let eventType = "message"
      const dataLines: string[] = []
      for (const line of frame.split(/\r\n|\r|\n/u)) {
        const match = /^(event|data|id|retry): ?(.*)$/u.exec(line)
        if (!match) continue
        const [, field, value] = match
        if (field === "event") eventType = value || "message"
        if (field === "data") dataLines.push(value)
        if (field === "id" && !value.includes("\0")) lastEventId = value
        if (field === "retry" && /^\d+$/u.test(value)) {
          retryInterval = Math.min(5000, Math.max(250, Number(value)))
        }
      }
      if (signal.aborted || dataLines.length === 0) return
      const data = asRecord(safeJson(dataLines.join("\n")))
      const type = eventType === "message" ? firstString(data, "event_type", "type") ?? eventType : eventType
      if (type !== "message" && !TASK_EVENT_TYPES.includes(type)) return
      const event = { type, state: taskState(data), data }
      if (!isTaskLifecycleEventCorrelated(event, receipt)) return
      callbacks.onEvent?.(event)
      const outcome = terminalOutcome(type, event.state)
      if (outcome && !signal.aborted) {
        stop()
        callbacks.onTerminal?.(outcome, event)
      }
    }

    // This extension owns the fetch so it can enforce its permission, origin
    // and redirect policy again on each observation reconnect.
    const observe = async (): Promise<void> => {
      if (signal.aborted) return
      const heartbeat = new AbortController()
      let heartbeatTimer: ReturnType<typeof setTimeout> | undefined
      const resetHeartbeat = (): void => {
        clearTimeout(heartbeatTimer)
        heartbeatTimer = setTimeout(() => heartbeat.abort(), 45_000)
      }
      try {
        resetHeartbeat()
        const headers = new Headers({ ...this.authHeaders, Accept: "text/event-stream" })
        if (lastEventId) headers.set("Last-Event-ID", lastEventId)
        const response = await fetchAtEndpoint(this.backendBaseUrl, url, {
          headers,
          signal: AbortSignal.any([signal, heartbeat.signal]),
        }, () => this.requireCurrentSession())
        if (signal.aborted) return
        if (response.status === 401 || (this.privateSession && response.status === 403)) {
          throw this.protectedAccessError(response)
        }
        if (!response.ok || !response.body) throw new Error("Task event stream unavailable.")

        if (this.privateSession) {
          await requireEndpointAccess(this.backendBaseUrl, url, signal, () => this.requireCurrentSession())
        }
        retryAttempt = 0
        callbacks.onOpen?.()
        const reader = response.body.getReader()
        const decoder = new TextDecoder()
        let buffer = ""
        while (!signal.aborted) {
          const { done, value } = await reader.read()
          if (signal.aborted) break
          if (this.privateSession) {
            await requireEndpointAccess(this.backendBaseUrl, url, signal, () => this.requireCurrentSession())
          }
          if (done) {
            buffer += decoder.decode()
            if (buffer.endsWith("\r")) buffer += "\n"
          } else {
            resetHeartbeat()
            buffer += decoder.decode(value, { stream: true })
          }
          // Recognize CRLF as one line ending, including across chunk boundaries.
          let boundary = SSE_FRAME_SEPARATOR.exec(buffer)
          while (boundary && !signal.aborted) {
            receive(buffer.slice(0, boundary.index))
            buffer = buffer.slice(boundary.index + boundary[0].length)
            boundary = SSE_FRAME_SEPARATOR.exec(buffer)
          }
          if (buffer.length > 1024 * 1024) throw new Error("Task event frame exceeded its limit.")
          if (done) break
        }
      } catch (error) {
        if (signal.aborted) return
        if (error instanceof CodexifyApiError && error.kind === "authentication_rejected") {
          stop()
          callbacks.onUnauthorized?.()
          return
        }
        if (error instanceof CodexifyApiError && error.kind === "access_denied") {
          stop()
          callbacks.onAccessDenied?.()
          return
        }
        if (this.privateSession && error instanceof CodexifyApiError && error.kind === "permission_missing") {
          stop()
          callbacks.onConnectionLost?.()
          return
        }
      } finally {
        clearTimeout(heartbeatTimer)
        heartbeat.abort()
      }
      if (signal.aborted) return
      callbacks.onConnectionLost?.()
      const delay = Math.max(retryInterval, Math.min(5000, 250 * 2 ** retryAttempt++))
      reconnectTimer = setTimeout(() => void observe(), delay * (0.8 + Math.random() * 0.4))
    }

    void observe()
    return stop
  }

  private async decideBrowserApproval(
    approvalId: number,
    decision: "approve" | "deny",
    reason: string,
  ): Promise<CodexifyApprovalDecision> {
    const body = asRecord(
      await this.requestJson(
        `/api/browser/approvals/${approvalId}/${decision}`,
        {
          method: "POST",
          body: JSON.stringify({ reason }),
        },
      ),
    )
    return {
      approvalId:
        typeof body.id === "number" ? body.id : approvalId,
      operation: firstString(body, "operation"),
      status: firstString(body, "status") ?? "UNKNOWN",
      target: firstString(body, "target"),
    }
  }

  private protectedAccessError(response: Response): CodexifyApiError {
    if (this.privateSession && response.headers.get(ACCOUNT_AUTH_FAILURE_HEADER) !== ACCOUNT_AUTH_FAILURE_CODES.SESSION_INVALID) {
      return new CodexifyApiError("access_denied", "The server denied access to this operation.", response.status)
    }
    return new CodexifyApiError("authentication_rejected", "The backend rejected the saved credential.", response.status)
  }

  private async requireCurrentSession(allowDisconnect = false): Promise<void> {
    if (this.privateSession) {
      const { profile, credential } = this.privateSession
      const active = await matchesStoredRemoteActivation(profile, credential, allowDisconnect).catch(() => false)
      if (!active) {
        throw new CodexifyApiError("authentication_rejected", "The private account session is no longer active.")
      }
    }
    if (this.sessionExpiresAt !== null && this.sessionExpiresAt <= Date.now() / 1000) {
      throw new CodexifyApiError("authentication_rejected", "The remote session expired.")
    }
  }

  private async fetchReachabilityProbe(): Promise<void> {
    try {
      await fetchWithTimeout(this.backendBaseUrl, this.resolveUrl("/ping"), {
        headers: { Accept: "application/json" },
        signal: this.connection.signal,
      }, () => this.requireCurrentSession())
    } catch (error) {
      if (error instanceof CodexifyApiError) throw error
      throw new CodexifyApiError(
        "unreachable",
        "The Codexify runtime could not be reached at this address.",
      )
    }
  }

  private async requestJson(
    pathOrUrl: string,
    init: RequestInit = {},
    signal: AbortSignal | null = this.connection.signal,
  ): Promise<unknown> {
    const url = this.resolveUrl(pathOrUrl)
    const scopedLogout = pathOrUrl === "/api/auth/logout" && init.method === "POST" && init.body === undefined
    const checkSession = () => this.requireCurrentSession(scopedLogout)
    const headers = new Headers(init.headers)
    headers.set("Accept", "application/json")
    for (const [name, value] of Object.entries(this.authHeaders)) {
      headers.set(name, value)
    }
    if (init.body !== undefined) headers.set("Content-Type", "application/json")

    let response: Response
    try {
      response = await fetchWithTimeout(
        this.backendBaseUrl, url, { ...init, headers, signal }, checkSession,
      )
    } catch (error) {
      if (error instanceof CodexifyApiError) throw error
      throw new CodexifyApiError(
        "unreachable",
        "The Codexify runtime connection was lost.",
      )
    }

    if (response.status === 401 || response.status === 403) {
      throw this.protectedAccessError(response)
    }
    if (!response.ok) {
      throw new CodexifyApiError(
        "request_failed",
        `The Codexify request failed with status ${response.status}.`,
        response.status,
      )
    }

    const body = await response.text()
    if (this.privateSession) {
      await requireEndpointAccess(this.backendBaseUrl, url, signal, checkSession)
    }
    signal?.throwIfAborted()
    return safeJson(body)
  }

  private resolveUrl(pathOrUrl: string): string {
    const base = new URL(this.backendBaseUrl)
    const path = pathOrUrl.startsWith("/") ? pathOrUrl : `/${pathOrUrl}`
    const prefix = base.pathname === "/" ? "" : base.pathname
    const candidate = new URL(
      /^[a-z][a-z\d+.-]*:/iu.test(pathOrUrl) || pathOrUrl.startsWith("//")
        ? pathOrUrl
        : `${prefix}${path}`,
      base.origin,
    )
    if (
      candidate.protocol !== base.protocol || candidate.origin !== base.origin ||
      candidate.username || candidate.password || candidate.hash ||
      (prefix && candidate.pathname !== prefix && !candidate.pathname.startsWith(`${prefix}/`))
    ) {
      throw new CodexifyApiError(
        "invalid_response",
        "The backend returned a discovery URL outside the configured server.",
      )
    }
    return candidate.toString()
  }

}

export function createCodexifyExtensionApi(
  profile: ConnectionProfile,
  remoteSession: RemoteSessionCredential | null = null,
): CodexifyExtensionApi {
  return new FetchCodexifyExtensionApi(profile, remoteSession)
}

export function classifyCodexifyError(error: unknown): CodexifyApiErrorKind {
  return error instanceof CodexifyApiError ? error.kind : "request_failed"
}
