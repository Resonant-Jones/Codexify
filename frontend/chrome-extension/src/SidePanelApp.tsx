import {
  type FormEvent,
  type ReactNode,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react"
import {
  CHAT_REQUEST_STATES,
  type ChatRequestState,
} from "../../src/contracts/runtimeTokens"
import {
  CONVERSATION_ORIGIN_SYSTEMS,
  type ConversationOriginSystem,
} from "../../src/contracts/conversationOrigin"
import {
  interpretGuardianThreadIntervention,
  type GuardianThreadIntervention,
} from "../../src/features/chat/approvals/threadIntervention"
import {
  browserConnectionBlockReason, browserOriginPermissionClient,
  isPrivateSafariDesktop, privateSafariOrigin, watchPrivateSafariPermissionLoss,
} from "./browserPlatform"
import {
  buildOriginPermissionPattern,
  createConnectionProfile,
  createRemoteConnectionProfile,
  isRemoteSessionUsable,
  sameConnectionPrincipal,
  validateAuthenticatedBackendUrl,
  type ConnectionAuthMode,
  type ConnectionProfile,
  type OriginPermissionClient,
  type RemoteSessionCredential,
} from "./connectionProfile"
import {
  chromeConnectionStorage,
  type ConnectionStorage,
} from "./chromeStorage"
import {
  classifyCodexifyError,
  CodexifyApiError,
  createCodexifyExtensionApi,
  loginRemoteSession,
  type CodexifyExtensionApi,
  type CodexifyBrowserApproval,
  type CodexifyMessage,
  type CodexifyProject,
  type CodexifyThread,
  type CompletionReceipt,
  type RemoteLoginCredentials,
  type TaskLifecycleEvent,
} from "./codexifyExtensionApi"
import { MarkdownMessage } from "./MarkdownMessage"
import {
  DEFAULT_USER_ACCENT_TOKEN,
  USER_ACCENT_CSS_VARS,
  USER_ACCENT_LABELS,
  USER_ACCENT_TOKENS,
  type UserAccentToken,
} from "../../src/contracts/userAccentTokens"

type BootState = "loading" | "disconnected" | "connected"
type ConnectionState =
  | "checking"
  | "ready"
  | "unreachable"
  | "authentication_rejected"
  | "permission_missing"
  | "access_denied"
  | "invalid_endpoint"
type CompletionViewState =
  | ChatRequestState
  | "idle"
  | "connection_lost"
  | "cancellation_requested"
type MessageLoadState = "idle" | "loading" | "ready" | "failed"
type ProfileSyncState = "idle" | "loading" | "ready" | "failed"
type InterventionDecisionAction = "approve" | "deny"
type PanelSheetName = "threads" | "connection"
type DrawerDisclosure = "project" | "origin" | "details"

const GUARDIAN_NAME = "Guardian"

const THREAD_PAGE_SIZE = 50

function originLabel(originSystem: ConversationOriginSystem): string {
  return originSystem.slice(0, 1).toUpperCase() + originSystem.slice(1)
}

function selectedThreadMetadata(
  thread: CodexifyThread | null,
): Array<{ label: string; value: string }> {
  if (!thread) return []
  const provider = thread.threadConfig?.providerId ?? thread.providerOverride ?? null
  const model = thread.threadConfig?.modelId ?? thread.modelOverride ?? null
  return [
    ...(thread.projectName ? [{ label: "Project", value: thread.projectName }] : []),
    ...(thread.originSystem ? [{ label: "Origin", value: originLabel(thread.originSystem) }] : []),
    { label: "Provider", value: provider ?? "Unspecified" },
    { label: "Model", value: model ?? "Unspecified" },
  ]
}

export interface SidePanelAppProps {
  connectionBlockReason?: string | null
  storage?: ConnectionStorage
  permissionClient?: OriginPermissionClient
  apiFactory?: (
    profile: ConnectionProfile,
    remoteSession?: RemoteSessionCredential | null,
  ) => CodexifyExtensionApi
  remoteLogin?: (
    backendBaseUrl: string,
    credentials: RemoteLoginCredentials,
    signal?: AbortSignal,
  ) => Promise<RemoteSessionCredential>
  now?: () => string
}

interface StatusPresentation {
  label: string
  detail: string
  tone: "neutral" | "active" | "attention" | "danger"
}

const COMPLETION_PRESENTATION: Record<CompletionViewState, StatusPresentation> = {
  idle: {
    label: "Ready",
    detail: "Messages are persisted before completion work is requested.",
    tone: "neutral",
  },
  [CHAT_REQUEST_STATES.DISPATCHING]: {
    label: "Sending message",
    detail: "Persisting the user message before requesting completion.",
    tone: "attention",
  },
  [CHAT_REQUEST_STATES.AWAITING_ACK]: {
    label: "Completion accepted",
    detail: "The request is accepted and still pending worker evidence.",
    tone: "attention",
  },
  [CHAT_REQUEST_STATES.AWAITING_MODEL]: {
    label: "Waiting for worker/model",
    detail: "The accepted task is running. No second request will be created.",
    tone: "attention",
  },
  [CHAT_REQUEST_STATES.STREAMING]: {
    label: "Waiting for persisted reply",
    detail: "Lifecycle events are visible; the saved assistant message remains authoritative.",
    tone: "attention",
  },
  [CHAT_REQUEST_STATES.COMPLETED]: {
    label: "Completed",
    detail: "Terminal evidence arrived and the persisted transcript was refreshed.",
    tone: "active",
  },
  [CHAT_REQUEST_STATES.FAILED_RETRYABLE]: {
    label: "Failed",
    detail: "The completion task reported failure. Your user message remains persisted.",
    tone: "danger",
  },
  [CHAT_REQUEST_STATES.FAILED_FATAL]: {
    label: "Failed",
    detail: "The completion task reported a terminal failure.",
    tone: "danger",
  },
  [CHAT_REQUEST_STATES.CANCELLED]: {
    label: "Cancelled",
    detail: "The completion task ended without a completed assistant reply.",
    tone: "danger",
  },
  [CHAT_REQUEST_STATES.ORPHANED]: {
    label: "Task state unavailable",
    detail: "The request identity is preserved; no automatic replay will occur.",
    tone: "danger",
  },
  connection_lost: {
    label: "Connection lost",
    detail: "Task observation is reconnecting. Missing events are not proof of failure.",
    tone: "danger",
  },
  cancellation_requested: {
    label: "Cancellation requested",
    detail: "Waiting for terminal cancellation evidence from the worker.",
    tone: "attention",
  },
}

const CONNECTION_PRESENTATION: Record<ConnectionState, StatusPresentation> = {
  checking: {
    label: "Checking",
    detail: "Verifying runtime reachability and authenticated chat access.",
    tone: "attention",
  },
  ready: {
    label: "Connected",
    detail: "Authenticated chat access is ready.",
    tone: "active",
  },
  unreachable: {
    label: "Runtime unreachable",
    detail: "The saved runtime address is not responding.",
    tone: "danger",
  },
  authentication_rejected: {
    label: "Authentication rejected",
    detail: "The credential was rejected or expired. Renew authorization to continue.",
    tone: "danger",
  },
  permission_missing: {
    label: "Host access not granted",
    detail: "Grant the extension access to the configured server to continue.",
    tone: "danger",
  },
  access_denied: {
    label: "Access denied",
    detail: "Guardian denied access to this resource.",
    tone: "attention",
  },
  invalid_endpoint: {
    label: "Server address requires HTTPS",
    detail: "Change the server address to use HTTPS.",
    tone: "danger",
  },
}

function displayError(error: unknown): string {
  const kind = classifyCodexifyError(error)
  if (kind === "access_denied") return "Guardian denied access to this resource."
  if (kind === "unreachable") return "The Codexify runtime could not be reached."
  if (kind === "authentication_rejected") return "The backend rejected the saved credential."
  if (kind === "invalid_response") return "The backend returned an unexpected chat response."
  return error instanceof Error ? error.message : "The Codexify request failed."
}

function connectionStateForError(error: unknown): ConnectionState | null {
  const kind = classifyCodexifyError(error)
  if (kind === "unreachable") return "unreachable"
  if (kind === "authentication_rejected") return "authentication_rejected"
  if (kind === "access_denied") return "access_denied"
  if (kind === "permission_missing") return "permission_missing"
  return null
}

function threadTitleFromMessage(message: string): string {
  const firstLine = message.split("\n", 1)[0]?.trim() ?? ""
  return firstLine.slice(0, 60) || "New Chat"
}

function isWorkerProgressEvent(event: TaskLifecycleEvent): boolean {
  return ["task.running", "task.progress", "task.event", "task.state"].includes(event.type)
}

const currentIsoTimestamp = (): string => new Date().toISOString()

interface SidePanelInterventionCardProps {
  busyAction: InterventionDecisionAction | null
  error: string | null
  intervention: GuardianThreadIntervention
  notice: string | null
  onApprove(): void
  onDeny(): void
  onTellGuardian(): void
}

function SidePanelInterventionCard({
  busyAction,
  error,
  intervention,
  notice,
  onApprove,
  onDeny,
  onTellGuardian,
}: SidePanelInterventionCardProps): React.JSX.Element {
  const [showContext, setShowContext] = useState(false)
  const decisionBusy = busyAction !== null
  const canDecide = intervention.decision.supported &&
    typeof intervention.decision.approvalId === "number"
  const contextId = `side-panel-intervention-${intervention.id.replace(
    /[^a-zA-Z0-9_-]/gu,
    "-",
  )}`

  useEffect(() => {
    setShowContext(false)
  }, [intervention.id])

  return (
    <section
      className="intervention-card"
      aria-busy={decisionBusy}
      aria-labelledby={`${contextId}-title`}
      data-testid="side-panel-intervention"
    >
      <p className="intervention-eyebrow">{intervention.statusLabel}</p>
      <h2 id={`${contextId}-title`}>{intervention.title}</h2>
      <p className="intervention-summary">{intervention.summary}</p>

      <div className="intervention-actions">
        {canDecide ? (
          <>
            <button
              className="intervention-button intervention-button--approve"
              type="button"
              aria-label="Approve Guardian request"
              disabled={decisionBusy}
              onClick={onApprove}
            >
              {busyAction === "approve" ? "Approving…" : "Approve"}
            </button>
            <button
              className="intervention-button intervention-button--deny"
              type="button"
              aria-label="Deny Guardian request"
              disabled={decisionBusy}
              onClick={onDeny}
            >
              {busyAction === "deny" ? "Denying…" : "Deny"}
            </button>
          </>
        ) : null}
        {intervention.details.length > 0 ? (
          <button
            className="intervention-button intervention-button--quiet"
            type="button"
            aria-controls={contextId}
            aria-expanded={showContext}
            onClick={() => setShowContext((current) => !current)}
          >
            {showContext ? "Hide context" : "Inspect context"}
          </button>
        ) : null}
        {intervention.canRedirect ? (
          <button
            className={`intervention-button ${
              canDecide
                ? "intervention-button--quiet"
                : "intervention-button--approve"
            }`}
            type="button"
            onClick={onTellGuardian}
          >
            Tell Guardian what to do instead
          </button>
        ) : null}
      </div>

      {showContext && intervention.details.length > 0 ? (
        <ul id={contextId} className="intervention-context">
          {intervention.details.map((detail) => (
            <li key={detail}>{detail}</li>
          ))}
        </ul>
      ) : null}

      {notice ? (
        <p className="intervention-feedback intervention-feedback--notice" role="status">
          {notice}
        </p>
      ) : null}
      {error ? (
        <p className="intervention-feedback intervention-feedback--error" role="alert">
          {error}
        </p>
      ) : null}
    </section>
  )
}

const PANEL_ICON_PATHS = {
  conversations: "M3 5h18v14H3z M9 5v14 M5 9h2 M5 12h2",
  connection: "M4 7h16 M8 4v6 M4 17h16 M16 14v6",
  newChat: "M12 5H5v14h14v-7 M10 14l1-4 7-7 3 3-7 7-4 1z",
  close: "m6 6 12 12 M18 6 6 18",
  send: "M12 20V4 M5 11l7-7 7 7",
  folder: "M3 6a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  chevron: "m6 9 6 6 6-6",
  filter: "M4 6h16 M7 12h10 M10 18h4",
  info: "M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18 M12 11v5 M12 8h.01",
  check: "m5 12 4 4L19 6",
} as const

function PanelIcon({ name, size = 18 }: {
  name: keyof typeof PANEL_ICON_PATHS
  size?: number
}): React.JSX.Element {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24"
      fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d={PANEL_ICON_PATHS[name]} />
    </svg>
  )
}

function PanelSheet({
  id,
  className,
  title,
  onDismiss,
  onEscape = onDismiss,
  headerActions,
  children,
}: {
  id: string
  className: string
  title: string
  onDismiss(): void
  onEscape?(): void
  headerActions?: ReactNode
  children: ReactNode
}): React.JSX.Element {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const closeButtonRef = useRef<HTMLButtonElement>(null)

  useLayoutEffect(() => {
    const dialog = dialogRef.current
    if (dialog && !dialog.open) {
      dialog.showModal()
      closeButtonRef.current?.focus()
    }
    return () => {
      if (dialog?.open) dialog.close()
    }
  }, [])

  return (
    <dialog
      ref={dialogRef}
      id={id}
      className={className}
      aria-labelledby={`${id}-title`}
      onCancel={(event) => {
        event.preventDefault()
        onEscape()
      }}
      onClick={(event) => {
        if (event.target !== event.currentTarget) return
        const bounds = event.currentTarget.getBoundingClientRect()
        if (event.clientX < bounds.left || event.clientX > bounds.right ||
            event.clientY < bounds.top || event.clientY > bounds.bottom) onDismiss()
      }}
    >
      <div className="drawer-heading">
        <h2 id={`${id}-title`}>{title}</h2>
        <div className="drawer-heading__actions">
          {headerActions}
          <button ref={closeButtonRef} className="icon-button" type="button" aria-label={`Close ${title.toLowerCase()}`} onClick={onDismiss}>
            <PanelIcon name="close" />
          </button>
        </div>
      </div>
      {children}
    </dialog>
  )
}

export function SidePanelApp({
  connectionBlockReason = browserConnectionBlockReason(),
  storage = chromeConnectionStorage,
  permissionClient = browserOriginPermissionClient,
  apiFactory = createCodexifyExtensionApi,
  remoteLogin = loginRemoteSession,
  now = currentIsoTimestamp,
}: SidePanelAppProps): React.JSX.Element {
  const desktopPrivate = isPrivateSafariDesktop()
  const defaultAuthMode = desktopPrivate ? "remote" : "local"
  const [bootState, setBootState] = useState<BootState>("loading")
  const [restoreVersion, setRestoreVersion] = useState(0)
  const [connectionBusy, setConnectionBusy] = useState(false)
  const [profile, setProfile] = useState<ConnectionProfile | null>(null)
  const [connectionState, setConnectionState] = useState<ConnectionState>("checking")
  const [connectionAttempt, setConnectionAttempt] = useState<StatusPresentation | null>(null)
  const [backendInput, setBackendInput] = useState("")
  const [authModeInput, setAuthModeInput] = useState<ConnectionAuthMode>(defaultAuthMode)
  const [apiKeyInput, setApiKeyInput] = useState("")
  const [usernameInput, setUsernameInput] = useState("")
  const [passwordInput, setPasswordInput] = useState("")
  const [threads, setThreads] = useState<CodexifyThread[]>([])
  const [projects, setProjects] = useState<CodexifyProject[]>([])
  const [selectedProjectId, setSelectedProjectId] = useState<number | null>(null)
  const [selectedOriginSystem, setSelectedOriginSystem] =
    useState<ConversationOriginSystem | null>(null)
  const [selectedThreadId, setSelectedThreadId] = useState<number | null>(null)
  const [selectedThreadRecord, setSelectedThreadRecord] = useState<CodexifyThread | null>(null)
  const [threadsLoading, setThreadsLoading] = useState(false)
  const [threadsHasMore, setThreadsHasMore] = useState(false)
  const [threadsLoadingMore, setThreadsLoadingMore] = useState(false)
  const [openSheet, setOpenSheet] = useState<PanelSheetName | null>(null)
  const [drawerDisclosure, setDrawerDisclosure] = useState<DrawerDisclosure | null>(null)
  const [messages, setMessages] = useState<CodexifyMessage[]>([])
  const [messageLoadState, setMessageLoadState] = useState<MessageLoadState>("idle")
  const [composerValue, setComposerValue] = useState("")
  const [completionState, setCompletionState] = useState<CompletionViewState>("idle")
  const [recoveringReceipt, setRecoveringReceipt] = useState(desktopPrivate)
  const [completionReceipt, setCompletionReceipt] = useState<CompletionReceipt | null>(null)
  const [surfaceError, setSurfaceError] = useState<string | null>(null)
  const [operationBusy, setOperationBusy] = useState(false)
  const [accountDisplayName, setAccountDisplayName] = useState<string | null>(null)
  const [accentToken, setAccentToken] = useState<UserAccentToken>(DEFAULT_USER_ACCENT_TOKEN)
  const [accentSaveError, setAccentSaveError] = useState<string | null>(null)
  const [profileSyncState, setProfileSyncState] = useState<ProfileSyncState>("idle")
  const [intervention, setIntervention] = useState<GuardianThreadIntervention | null>(null)
  const [interventionLoading, setInterventionLoading] = useState(false)
  const [interventionError, setInterventionError] = useState<string | null>(null)
  const [interventionNotice, setInterventionNotice] = useState<string | null>(null)
  const [interventionBusyAction, setInterventionBusyAction] =
    useState<InterventionDecisionAction | null>(null)

  const apiRef = useRef<CodexifyExtensionApi | null>(null)
  const profileRef = useRef<ConnectionProfile | null>(null)
  const transitionRef = useRef<AbortController | null>(null)
  const loginTransitionRef = useRef<AbortController | null>(null)
  const stagingIdRef = useRef<string | null>(null)
  const ignoredInvalidationRef = useRef<string | null>(null)
  const messageLoadVersionRef = useRef(0)
  const activeTaskStopRef = useRef<(() => void) | null>(null)
  const messageEndRef = useRef<HTMLDivElement | null>(null)
  const composerRef = useRef<HTMLTextAreaElement | null>(null)
  const drawerDisclosureRef = useRef<HTMLDivElement | null>(null)
  const drawerTriggerRef = useRef<HTMLButtonElement | null>(null)
  const interventionLoadVersionRef = useRef(0)
  const interventionDecisionInFlightRef = useRef(false)
  const selectedThreadIdRef = useRef<number | null>(null)
  const threadQueryVersionRef = useRef(0)
  const threadNextOffsetRef = useRef(0)

  useEffect(() => {
    selectedThreadIdRef.current = selectedThreadId
  }, [selectedThreadId])

  useLayoutEffect(() => {
    const disclosure = drawerDisclosureRef.current
    if (!drawerDisclosure || !disclosure) return
    const focusTarget = disclosure.querySelector("button") ?? disclosure
    focusTarget.focus()
  }, [drawerDisclosure, openSheet])

  const projectScopeLabel = selectedProjectId === null
    ? "All projects"
    : projects.find((project) => project.id === selectedProjectId)?.name ?? "Project"

  const selectedThread = useMemo(
    () => threads.find((thread) => thread.id === selectedThreadId)
      ?? (selectedThreadRecord?.id === selectedThreadId ? selectedThreadRecord : null),
    [selectedThreadId, selectedThreadRecord, threads],
  )
  const selectedMetadata = useMemo(
    () => selectedThreadMetadata(selectedThread),
    [selectedThread],
  )
  const visibleMessages = useMemo(
    () => messages.filter((message) => message.role === "user" || message.role === "assistant"),
    [messages],
  )
  const completionPresentation = COMPLETION_PRESENTATION[completionState]
  const connectionPresentation = CONNECTION_PRESENTATION[connectionState]
  const completionPending = [
    CHAT_REQUEST_STATES.DISPATCHING,
    CHAT_REQUEST_STATES.AWAITING_ACK,
    CHAT_REQUEST_STATES.AWAITING_MODEL,
    CHAT_REQUEST_STATES.STREAMING,
    "connection_lost",
    "cancellation_requested",
  ].includes(completionState)

  const detachConnection = useCallback((): CodexifyExtensionApi | null => {
    const api = apiRef.current
    apiRef.current = null
    activeTaskStopRef.current?.()
    activeTaskStopRef.current = null
    api?.close?.()
    ++threadQueryVersionRef.current
    ++messageLoadVersionRef.current
    ++interventionLoadVersionRef.current
    return api
  }, [])

  const resetChat = useCallback((): void => {
    selectedThreadIdRef.current = null
    threadNextOffsetRef.current = 0
    interventionDecisionInFlightRef.current = false
    setThreads([])
    setProjects([])
    setSelectedProjectId(null)
    setSelectedOriginSystem(null)
    setSelectedThreadId(null)
    setSelectedThreadRecord(null)
    setThreadsLoading(false)
    setThreadsHasMore(false)
    setThreadsLoadingMore(false)
    setMessages([])
    setMessageLoadState("idle")
    setComposerValue("")
    setCompletionState("idle")
    setCompletionReceipt(null)
    setIntervention(null)
    setInterventionLoading(false)
    setInterventionError(null)
    setInterventionNotice(null)
    setInterventionBusyAction(null)
    setOpenSheet(null)
    setAccountDisplayName(null)
    setAccentToken(DEFAULT_USER_ACCENT_TOKEN)
    setAccentSaveError(null)
    setProfileSyncState("idle")
    setSurfaceError(null)
    setOperationBusy(false)
  }, [])

  const requireRemoteSignIn = useCallback((
    connectionId: string,
    reason: "authentication_rejected" | "permission_missing" = "authentication_rejected",
  ): void => {
    if (profileRef.current?.connectionId !== connectionId) return
    detachConnection()
    resetChat()
    setConnectionState(reason)
    if (desktopPrivate) {
      setBootState("disconnected")
      setBackendInput(profileRef.current.backendBaseUrl)
      setAuthModeInput("remote")
      setPasswordInput("")
      setConnectionAttempt(CONNECTION_PRESENTATION[reason])
    }
    ignoredInvalidationRef.current = connectionId
    void storage.clearRemoteSession(connectionId).catch(() => undefined).finally(() => {
      if (ignoredInvalidationRef.current === connectionId) ignoredInvalidationRef.current = null
    })
  }, [desktopPrivate, detachConnection, resetChat, storage])

  const invalidatePrivateSessionOnError = useCallback((error: unknown): boolean => {
    const nextState = connectionStateForError(error)
    if (desktopPrivate && profileRef.current?.authMode === "remote" &&
        (nextState === "authentication_rejected" || nextState === "permission_missing")) {
      requireRemoteSignIn(profileRef.current.connectionId, nextState)
      return true
    }
    return false
  }, [desktopPrivate, requireRemoteSignIn])

  const recordConnectionFailure = useCallback((error: unknown): void => {
    if (invalidatePrivateSessionOnError(error)) return
    const nextState = connectionStateForError(error)
    if (nextState) setConnectionState((state) =>
      nextState === "access_denied" && state === "ready" ? state : nextState,
    )
    setSurfaceError(displayError(error))
  }, [invalidatePrivateSessionOnError])

  const loadMessages = useCallback(async (
    api: CodexifyExtensionApi,
    threadId: number,
    discoveryUrl?: string | null,
    expectedAssistantId?: string | null,
  ): Promise<boolean> => {
    if (apiRef.current !== api || selectedThreadIdRef.current !== threadId) return false
    const loadVersion = ++messageLoadVersionRef.current
    const isCurrent = () => apiRef.current === api &&
      selectedThreadIdRef.current === threadId &&
      messageLoadVersionRef.current === loadVersion
    setMessageLoadState("loading")
    try {
      const nextMessages = await api.listMessages(threadId, discoveryUrl)
      if (!isCurrent()) return false
      setMessages(nextMessages)
      setMessageLoadState("ready")
      return !expectedAssistantId || nextMessages.some((message) =>
        message.id === expectedAssistantId && message.threadId === threadId && message.role === "assistant",
      )
    } catch (error) {
      if (!isCurrent()) return false
      setMessageLoadState("failed")
      recordConnectionFailure(error)
      return false
    }
  }, [recordConnectionFailure])

  const loadIntervention = useCallback(async (
    api: CodexifyExtensionApi,
    threadId: number | null,
    acknowledgement: string | null = null,
  ): Promise<void> => {
    if (apiRef.current !== api || selectedThreadIdRef.current !== threadId) return
    const loadVersion = ++interventionLoadVersionRef.current
    if (threadId === null) {
      setIntervention(null)
      setInterventionLoading(false)
      setInterventionError(null)
      setInterventionNotice(null)
      return
    }

    setInterventionLoading(true)
    setInterventionError(null)
    if (!acknowledgement) setInterventionNotice(null)

    try {
      const agentRuns = await api.listAgentRuns(threadId)
      if (interventionLoadVersionRef.current !== loadVersion) return
      const initialIntervention = interpretGuardianThreadIntervention({
        agentRuns,
        pendingApprovals: [],
        threadId,
      })
      let pendingApprovals: CodexifyBrowserApproval[] = []
      let warning: string | null = null

      if (initialIntervention?.kind === "approval_required") {
        try {
          pendingApprovals = await api.listPendingApprovals()
        } catch (error) {
          if (apiRef.current !== api || invalidatePrivateSessionOnError(error)) return
          warning = "Approval decisions are temporarily unavailable."
        }
      }

      if (interventionLoadVersionRef.current !== loadVersion) return
      setIntervention(
        interpretGuardianThreadIntervention({
          agentRuns,
          pendingApprovals,
          threadId,
        }),
      )
      setInterventionNotice(warning ?? acknowledgement)
    } catch (error) {
      if (interventionLoadVersionRef.current !== loadVersion || invalidatePrivateSessionOnError(error)) return
      setIntervention(null)
      setInterventionError(displayError(error))
    } finally {
      if (interventionLoadVersionRef.current === loadVersion) {
        setInterventionLoading(false)
      }
    }
  }, [invalidatePrivateSessionOnError])

  const rememberSelectedThread = useCallback(async (
    api: CodexifyExtensionApi,
    threadId: number | null,
  ): Promise<void> => {
    const activeProfile = profileRef.current
    if (apiRef.current !== api || !activeProfile) return
    const next = { ...activeProfile, selectedThreadId: threadId }
    profileRef.current = next
    setProfile(next)
    await storage.updateSelectedThreadId(threadId, activeProfile.connectionId)
  }, [storage])

  const loadProjects = useCallback(async (api: CodexifyExtensionApi): Promise<void> => {
    try {
      const nextProjects = await api.listProjects()
      if (apiRef.current === api) setProjects(nextProjects)
    } catch (error) {
      if (apiRef.current === api) recordConnectionFailure(error)
    }
  }, [recordConnectionFailure])

  const loadPreferences = useCallback(async (api: CodexifyExtensionApi): Promise<void> => {
    setProfileSyncState("loading")
    try {
      const presentation = await api.getUserProfile()
      if (apiRef.current !== api) return
      setAccountDisplayName(presentation.displayName)
      setAccentToken(presentation.accentToken)
      setProfileSyncState("ready")
    } catch (error) {
      if (apiRef.current !== api) return
      if (invalidatePrivateSessionOnError(error)) return
      setProfileSyncState("failed")
      if (classifyCodexifyError(error) === "authentication_rejected" &&
          error instanceof CodexifyApiError && error.status !== 403) {
        recordConnectionFailure(error)
      }
    }
  }, [invalidatePrivateSessionOnError, recordConnectionFailure])

  const loadThreadPage = useCallback(async (
    api: CodexifyExtensionApi,
    {
      reset,
      projectId,
      originSystem,
    }: {
      reset: boolean
      projectId: number | null
      originSystem: ConversationOriginSystem | null
    },
  ): Promise<CodexifyThread[]> => {
    if (apiRef.current !== api) return []
    const queryVersion = threadQueryVersionRef.current
    if (reset) {
      threadNextOffsetRef.current = 0
      setThreadsLoading(true)
    } else {
      setThreadsLoadingMore(true)
    }
    try {
      const page = await api.listThreads({
        limit: THREAD_PAGE_SIZE,
        offset: reset ? 0 : threadNextOffsetRef.current,
        // Guardian's existing navigation semantics make project and origin
        // lenses mutually exclusive: an active origin query owns the directory.
        ...(originSystem !== null
          ? { originSystem }
          : projectId !== null
            ? { projectId }
            : {}),
      })
      if (queryVersion !== threadQueryVersionRef.current) return []

      const pageThreadIds = new Set<number>()
      const pageThreads = page.threads.filter((thread) => {
        if (pageThreadIds.has(thread.id)) return false
        pageThreadIds.add(thread.id)
        return true
      })
      setThreads((current) => {
        if (reset) return pageThreads
        const seen = new Set(current.map((thread) => thread.id))
        return [...current, ...pageThreads.filter((thread) => !seen.has(thread.id))]
      })
      threadNextOffsetRef.current = page.nextOffset
      setThreadsHasMore(page.hasMore)
      return pageThreads
    } catch (error) {
      if (queryVersion === threadQueryVersionRef.current) {
        recordConnectionFailure(error)
        if (reset) {
          setThreads([])
          setThreadsHasMore(false)
        }
      }
      return []
    } finally {
      if (queryVersion === threadQueryVersionRef.current) {
        if (reset) setThreadsLoading(false)
        else setThreadsLoadingMore(false)
      }
    }
  }, [recordConnectionFailure])

  const reconcileDesktopAttempt = useCallback(async (
    api: CodexifyExtensionApi,
    receipt: CompletionReceipt,
  ): Promise<boolean> => {
    const active = profileRef.current
    const current = () => apiRef.current === api && selectedThreadIdRef.current === receipt.threadId
    if (active?.authMode !== "remote" || !current()) return false
    const terminal = await api.getDurableAttemptOutcome?.(receipt)
    if (!terminal || !current()) return false
    const [refreshed] = await Promise.all([
      loadMessages(api, receipt.threadId, receipt.messagesUrl, terminal.messageId),
      loadIntervention(api, receipt.threadId),
    ])
    if (!refreshed || !current()) return false
    await storage.clearPendingReceipt?.(active, receipt)
    if (!current()) return false
    setCompletionState(terminal.outcome === "completed" ? CHAT_REQUEST_STATES.COMPLETED :
      terminal.outcome === "cancelled" ? CHAT_REQUEST_STATES.CANCELLED : CHAT_REQUEST_STATES.FAILED_RETRYABLE)
    return true
  }, [loadIntervention, loadMessages, storage])

  const handleTerminalTask = useCallback(async (
    api: CodexifyExtensionApi,
    receipt: CompletionReceipt,
    outcome: "completed" | "failed" | "cancelled",
  ): Promise<void> => {
    const current = () => apiRef.current === api && selectedThreadIdRef.current === receipt.threadId
    if (!current()) return
    activeTaskStopRef.current = null
    if (desktopPrivate) {
      try {
        if (!await reconcileDesktopAttempt(api, receipt) && current()) {
          setCompletionState(CHAT_REQUEST_STATES.ORPHANED)
        }
      } catch (error) {
        if (current()) {
          recordConnectionFailure(error)
          setCompletionState(CHAT_REQUEST_STATES.ORPHANED)
        }
      }
      return
    }
    if (outcome === "completed") {
      const [refreshed] = await Promise.all([
        loadMessages(api, receipt.threadId, receipt.messagesUrl),
        loadIntervention(api, receipt.threadId),
      ])
      if (apiRef.current !== api) return
      setCompletionState(refreshed ? CHAT_REQUEST_STATES.COMPLETED : "connection_lost")
      return
    }

    await Promise.all([
      loadMessages(api, receipt.threadId),
      loadIntervention(api, receipt.threadId),
    ])
    if (apiRef.current !== api) return
    setCompletionState(
      outcome === "cancelled"
        ? CHAT_REQUEST_STATES.CANCELLED
        : CHAT_REQUEST_STATES.FAILED_RETRYABLE,
    )
  }, [desktopPrivate, loadMessages, loadIntervention, reconcileDesktopAttempt, recordConnectionFailure])

  const observeReceipt = useCallback((api: CodexifyExtensionApi, receipt: CompletionReceipt): void => {
    const current = () => apiRef.current === api && selectedThreadIdRef.current === receipt.threadId
    try {
      activeTaskStopRef.current?.()
      activeTaskStopRef.current = api.subscribeToTask(receipt, {
        onOpen: () => {
          if (!current()) return
          setCompletionState((current) =>
            current === "connection_lost"
              ? desktopPrivate ? CHAT_REQUEST_STATES.AWAITING_ACK : CHAT_REQUEST_STATES.AWAITING_MODEL
              : current,
          )
        },
        onEvent: (taskEvent) => {
          if (!current()) return
          if (isWorkerProgressEvent(taskEvent)) {
            setCompletionState(CHAT_REQUEST_STATES.AWAITING_MODEL)
          }
          void loadIntervention(api, receipt.threadId)
        },
        onConnectionLost: () => {
          if (current()) setCompletionState("connection_lost")
        },
        onAccessDenied: () => {
          if (!current()) return
          setSurfaceError("Guardian denied access to this task observation.")
          setCompletionState(CHAT_REQUEST_STATES.ORPHANED)
        },
        onUnauthorized: () => {
          if (!current()) return
          const active = profileRef.current
          if (active?.authMode === "remote") {
            requireRemoteSignIn(active.connectionId)
          } else {
            setConnectionState("authentication_rejected")
            setCompletionState("connection_lost")
          }
        },
        onTerminal: (outcome) => {
          void handleTerminalTask(api, receipt, outcome)
        },
      })
    } catch (error) {
      setSurfaceError(`${displayError(error)} The accepted completion was not replayed.`)
      setCompletionState("connection_lost")
    }
  }, [desktopPrivate, handleTerminalTask, loadIntervention, requireRemoteSignIn])

  const recoverPendingReceipt = useCallback(async (api: CodexifyExtensionApi, threadId: number): Promise<void> => {
    const active = profileRef.current
    if (!desktopPrivate || active?.authMode !== "remote") return
    const current = () => apiRef.current === api && selectedThreadIdRef.current === threadId
    try {
      const receipt = await storage.loadPendingReceipt?.(active, threadId)
      if (!receipt || !current()) return
      setCompletionReceipt(receipt)
      setCompletionState(CHAT_REQUEST_STATES.AWAITING_ACK)
      if (!await reconcileDesktopAttempt(api, receipt) && current()) observeReceipt(api, receipt)
    } catch (error) {
      if (current()) {
        recordConnectionFailure(error)
        setCompletionState(CHAT_REQUEST_STATES.ORPHANED)
      }
    } finally {
      if (current()) setRecoveringReceipt(false)
    }
  }, [desktopPrivate, observeReceipt, reconcileDesktopAttempt, recordConnectionFailure, storage])

  const hydrateChat = useCallback(async (
    api: CodexifyExtensionApi,
    preferredThreadId: number | null,
    projectId: number | null = null,
    originSystem: ConversationOriginSystem | null = null,
  ): Promise<void> => {
    if (desktopPrivate) setRecoveringReceipt(true)
    const firstPage = await loadThreadPage(api, {
      reset: true,
      projectId,
      originSystem,
    })
    if (apiRef.current !== api) return
    let nextSelectedThread = preferredThreadId === null
      ? firstPage[0] ?? null
      : firstPage.find((thread) => thread.id === preferredThreadId) ?? null

    let selectedThreadReadFailed = false
    if (preferredThreadId !== null && nextSelectedThread === null) {
      try {
        // A scoped directory page is not an existence check for the selected
        // backend thread. Read the canonical record before changing selection.
        nextSelectedThread = await api.getThread(preferredThreadId)
      } catch (error) {
        if (apiRef.current !== api || invalidatePrivateSessionOnError(error)) return
        // Only an explicit 404 proves the saved thread is gone. A filtered
        // page, transient error, or auth/runtime failure must not clear it.
        if (error instanceof CodexifyApiError && error.status === 404) {
          nextSelectedThread = firstPage[0] ?? null
        } else {
          selectedThreadReadFailed = true
        }
      }
    }
    if (apiRef.current !== api) return
    const nextSelectedThreadId = nextSelectedThread?.id
      ?? (selectedThreadReadFailed ? preferredThreadId : null)
    setSelectedThreadId(nextSelectedThreadId)
    selectedThreadIdRef.current = nextSelectedThreadId
    setSelectedThreadRecord(nextSelectedThread)
    await rememberSelectedThread(api, nextSelectedThreadId)
    if (apiRef.current !== api) return
    if (nextSelectedThreadId === null) {
      setMessages([])
      setMessageLoadState("ready")
      await loadIntervention(api, null)
      if (apiRef.current === api) setRecoveringReceipt(false)
      return
    }
    await Promise.all([
      loadMessages(api, nextSelectedThreadId),
      loadIntervention(api, nextSelectedThreadId),
    ])
    if (apiRef.current === api && selectedThreadIdRef.current === nextSelectedThreadId) {
      await recoverPendingReceipt(api, nextSelectedThreadId)
    }
  }, [
    desktopPrivate, invalidatePrivateSessionOnError, loadIntervention, loadMessages, loadThreadPage,
    recoverPendingReceipt, rememberSelectedThread,
  ])

  const finishDesktopDisconnect = useCallback(async (
    departing: ConnectionProfile, keepAccountMetadata: boolean,
  ): Promise<StatusPresentation | null> => {
    if (keepAccountMetadata) {
      await storage.clearRemoteSession(departing.connectionId)
      return null
    }
    const current = await storage.load()
    if (current && current.connectionId !== departing.connectionId) return null
    const removed = await permissionClient.remove(buildOriginPermissionPattern(departing.backendBaseUrl)).catch(() => false)
    await storage.clear(departing.connectionId)
    return removed ? null : {
      label: "Disconnected locally",
      detail: "Your local session was cleared. Check Safari Settings and remove website access for this server.",
      tone: "attention",
    }
  }, [permissionClient, storage])

  useEffect(() => {
    if (connectionBlockReason) return
    const lifetime = new AbortController()
    let unwatch: (() => void) | undefined
    const restoreAfterInvalidation = (connectionId: string): void => {
      if ((profileRef.current?.connectionId !== connectionId && stagingIdRef.current !== connectionId) ||
          ignoredInvalidationRef.current === connectionId) return
      transitionRef.current?.abort()
      transitionRef.current = null
      setConnectionBusy(false)
      detachConnection()
      resetChat()
      profileRef.current = null
      setProfile(null)
      setBackendInput("")
      setAuthModeInput(defaultAuthMode)
      setApiKeyInput("")
      setUsernameInput("")
      setPasswordInput("")
      setConnectionAttempt(null)
      setBootState("loading")
      setRestoreVersion((version) => version + 1)
    }

    const unwatchPermission = desktopPrivate ? watchPrivateSafariPermissionLoss(() => {
      loginTransitionRef.current?.abort()
      const active = profileRef.current
      if (active?.authMode === "remote") {
        requireRemoteSignIn(active.connectionId, "permission_missing")
      } else if (loginTransitionRef.current) {
        setConnectionAttempt(CONNECTION_PRESENTATION.permission_missing)
      }
    }) : undefined

    const restore = async (): Promise<void> => {
      unwatch = storage.watchInvalidation?.(restoreAfterInvalidation)
      const savedProfile = await storage.load()
      if (lifetime.signal.aborted) return
      if (savedProfile && desktopPrivate &&
          (savedProfile.authMode !== "remote" || savedProfile.backendBaseUrl !== privateSafariOrigin())) {
        await storage.clear(savedProfile.connectionId)
        if (!lifetime.signal.aborted) setBootState("disconnected")
        return
      }
      if (desktopPrivate && savedProfile && await storage.isRemoteDisconnectPending?.(savedProfile.connectionId)) {
        // A dismissed popup can lose its logout response. Finish local teardown before any restore.
        const notice = await finishDesktopDisconnect(savedProfile, false)
        if (!lifetime.signal.aborted) {
          setConnectionAttempt(notice)
          setBootState("disconnected")
        }
        return
      }
      profileRef.current = savedProfile
      setProfile(savedProfile)
      if (!savedProfile) {
        setBootState("disconnected")
        return
      }

      setBootState("connected")
      setConnectionState("checking")
      setSelectedThreadId(savedProfile.selectedThreadId)
      selectedThreadIdRef.current = savedProfile.selectedThreadId
      try {
        validateAuthenticatedBackendUrl(savedProfile.backendBaseUrl, savedProfile.authMode)
      } catch {
        setConnectionState("invalid_endpoint")
        return
      }

      let remoteSession: RemoteSessionCredential | null = null
      if (savedProfile.authMode === "remote") {
        remoteSession = await storage.loadRemoteSession(savedProfile)
        if (lifetime.signal.aborted) return
        const nowEpochSeconds = Math.floor(Date.parse(now()) / 1000)
        if (!isRemoteSessionUsable(remoteSession, savedProfile, nowEpochSeconds)) {
          ignoredInvalidationRef.current = savedProfile.connectionId
          try {
            await storage.clearRemoteSession(savedProfile.connectionId)
          } finally {
            ignoredInvalidationRef.current = null
          }
          if (lifetime.signal.aborted) return
          setBackendInput(savedProfile.backendBaseUrl)
          setAuthModeInput("remote")
          setConnectionAttempt({
            label: "Remote sign-in required",
            detail: "The previous browser session is unavailable. Sign in again to reconnect.",
            tone: "attention",
          })
          setBootState("disconnected")
          return
        }
      }

      const permitted = await permissionClient.contains(buildOriginPermissionPattern(savedProfile.backendBaseUrl))
      if (lifetime.signal.aborted || profileRef.current?.connectionId !== savedProfile.connectionId) return
      if (!permitted) {
        if (desktopPrivate) requireRemoteSignIn(savedProfile.connectionId, "permission_missing")
        else setConnectionState("permission_missing")
        return
      }

      let api: CodexifyExtensionApi | undefined
      try {
        api = apiFactory(savedProfile, remoteSession)
        apiRef.current = api
        await api.verifyConnection()
        if (apiRef.current !== api) return
        await storage.updateLastVerifiedAt(now(), savedProfile.connectionId)
        if (apiRef.current !== api) return
        setConnectionState("ready")
        void loadPreferences(api)
        void loadProjects(api)
        await hydrateChat(api, savedProfile.selectedThreadId)
      } catch (error) {
        if (!lifetime.signal.aborted && profileRef.current?.connectionId === savedProfile.connectionId &&
            (!api || apiRef.current === api)) recordConnectionFailure(error)
      }
    }

    void restore().catch((error) => {
      if (!lifetime.signal.aborted) {
        setBootState("disconnected")
        setConnectionAttempt({
          label: "Local profile unavailable",
          detail: displayError(error),
          tone: "danger",
        })
      }
    })

    return () => {
      lifetime.abort()
      unwatch?.()
      unwatchPermission?.()
      transitionRef.current?.abort()
      transitionRef.current = null
      detachConnection()
    }
  }, [
    apiFactory, connectionBlockReason, detachConnection, hydrateChat, loadPreferences, loadProjects, now,
    defaultAuthMode, desktopPrivate, finishDesktopDisconnect, permissionClient, recordConnectionFailure, requireRemoteSignIn,
    resetChat, restoreVersion, storage,
  ])

  useEffect(() => {
    if (bootState !== "connected" || profile?.authMode !== "remote" ||
        connectionState === "authentication_rejected" || connectionState === "checking") return
    let expiryTimer: ReturnType<typeof setTimeout>
    const checkExpiry = (): void => {
      const remainingMs = profile.sessionExpiresAt * 1000 - Date.parse(now())
      if (remainingMs <= 0) {
        requireRemoteSignIn(profile.connectionId)
      } else {
        expiryTimer = setTimeout(checkExpiry, Math.min(remainingMs, 2_147_483_647))
      }
    }
    checkExpiry()
    return () => clearTimeout(expiryTimer)
  }, [bootState, connectionState, now, profile, requireRemoteSignIn])

  useEffect(() => {
    messageEndRef.current?.scrollIntoView?.({ block: "end" })
  }, [completionState, visibleMessages])

  useEffect(() => {
    const vars = USER_ACCENT_CSS_VARS[accentToken]
    const root = document.documentElement
    // Clear previous user-accent custom properties.
    for (const key of [
      "--user-accent-border",
      "--user-accent-surface",
      "--user-accent-label",
      "--user-accent-focus",
    ]) {
      root.style.removeProperty(key)
    }
    for (const [key, value] of Object.entries(vars)) {
      root.style.setProperty(key, value)
    }
  }, [accentToken])

  const releaseUnusedPermission = async (endpoint: string): Promise<void> => {
    const active = await storage.load().catch(() => undefined)
    if (active === undefined) return
    if (active) {
      const current = new URL(active.backendBaseUrl)
      const previous = new URL(endpoint)
      if (current.protocol === previous.protocol && current.hostname === previous.hostname) return
    }
    await permissionClient.remove(buildOriginPermissionPattern(endpoint)).catch(() => false)
  }

  const handleSaveAndConnect = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault()
    if (transitionRef.current) return
    const previous = profileRef.current
    const timestamp = now()
    let endpoint: string
    try {
      endpoint = validateAuthenticatedBackendUrl(backendInput, authModeInput)
      if (desktopPrivate && (authModeInput !== "remote" || endpoint !== privateSafariOrigin())) {
        throw new Error("Enter the exact private HTTPS origin configured for this Safari extension.")
      }
      if (authModeInput === "local" ? !apiKeyInput.trim() : !usernameInput.trim() || !passwordInput) {
        throw new Error(authModeInput === "local"
          ? "Enter the authentication API key."
          : "Enter the Codexify username and password.")
      }
    } catch (error) {
      setConnectionAttempt({
        label: "Connection details rejected",
        detail: displayError(error),
        tone: "danger",
      })
      return
    }

    const transition = new AbortController()
    transitionRef.current = transition
    loginTransitionRef.current = transition
    setConnectionBusy(true)
    const pattern = buildOriginPermissionPattern(endpoint)
    let api: CodexifyExtensionApi | undefined
    let remoteSession: RemoteSessionCredential | null = null
    let activated = false
    let staged: ConnectionProfile | null = null
    let granted = false
    const alreadyPermitted = permissionClient.contains(pattern).catch(() => true)
    try {
      setConnectionAttempt({
        label: "Permission requested",
        detail: "The extension is requesting access to the configured server.",
        tone: "attention",
      })
      granted = await permissionClient.request(pattern)
      if (!granted) {
        if (transition.signal.aborted) return
        setConnectionAttempt(CONNECTION_PRESENTATION.permission_missing)
        return
      }
      if (transition.signal.aborted) return

      setConnectionAttempt(CONNECTION_PRESENTATION.checking)
      let candidate: ConnectionProfile
      if (authModeInput === "local") {
        candidate = createConnectionProfile({ backendBaseUrl: endpoint, apiKey: apiKeyInput }, timestamp)
      } else {
        remoteSession = await remoteLogin(endpoint, {
          username: usernameInput.trim(),
          password: passwordInput,
        }, transition.signal)
        if (transition.signal.aborted) return
        candidate = createRemoteConnectionProfile({
          backendBaseUrl: endpoint,
          sessionUserId: remoteSession.userId,
          sessionExpiresAt: remoteSession.expiresAt,
        }, timestamp)
        if (!isRemoteSessionUsable(remoteSession, candidate, Math.floor(Date.parse(now()) / 1000))) {
          throw new CodexifyApiError("authentication_rejected", "The session does not match this server.")
        }
      }
      if (sameConnectionPrincipal(previous, candidate) && previous) {
        candidate = {
          ...candidate,
          selectedThreadId: previous.selectedThreadId,
          connectedAt: previous.connectedAt,
        }
      }

      api = apiFactory(candidate, remoteSession)
      const closeCandidate = () => api?.close?.()
      transition.signal.addEventListener("abort", closeCandidate, { once: true })
      // Desktop Safari checks the active session in storage on every protected fetch,
      // including verification. A failed candidate is removed using its activation ID.
      if (desktopPrivate) {
        stagingIdRef.current = candidate.connectionId
        ignoredInvalidationRef.current = previous?.connectionId ?? null
        try {
          await storage.save(candidate, remoteSession, previous?.connectionId ?? null)
          staged = candidate
        } finally {
          ignoredInvalidationRef.current = null
        }
        if (transition.signal.aborted) return
      }
      await api.verifyConnection()
      if (transition.signal.aborted) return
      const verified = { ...candidate, lastVerifiedAt: now() }
      if (staged) {
        await storage.updateLastVerifiedAt(verified.lastVerifiedAt, staged.connectionId)
      } else {
        ignoredInvalidationRef.current = previous?.connectionId ?? null
        try {
          await storage.save(verified, remoteSession, previous?.connectionId ?? null)
        } finally {
          ignoredInvalidationRef.current = null
        }
      }
      if (transition.signal.aborted) return

      detachConnection()
      resetChat()
      apiRef.current = api
      profileRef.current = verified
      activated = true
      setProfile(verified)
      setConnectionState("ready")
      setBootState("connected")
      setApiKeyInput("")
      setUsernameInput("")
      setPasswordInput("")
      void loadPreferences(api)
      void loadProjects(api)
      void hydrateChat(api, verified.selectedThreadId).catch((error) => {
        if (apiRef.current === api) recordConnectionFailure(error)
      })
    } catch (error) {
      if (transition.signal.aborted) return
      const state = connectionStateForError(error)
      if (staged && api && state === "access_denied") {
        // Guardian issued the session. A denied directory read does not invalidate it.
        detachConnection()
        resetChat()
        apiRef.current = api
        profileRef.current = staged
        activated = true
        setProfile(staged)
        setConnectionState("access_denied")
        setBootState("connected")
        setUsernameInput("")
        return
      }
      setConnectionAttempt(state ? CONNECTION_PRESENTATION[state] : {
        label: "Connection failed",
        detail: displayError(error),
        tone: "danger",
      })
    } finally {
      if (!activated) {
        api?.close?.()
        if (api && remoteSession) await api.logout().catch(() => undefined)
        if (staged) {
          await storage.clear(staged.connectionId).catch(() => undefined)
          if (!transition.signal.aborted && profileRef.current === previous) {
            profileRef.current = null
            setProfile(null)
          }
        }
        if (granted && !(await alreadyPermitted)) await releaseUnusedPermission(endpoint)
      }
      if (loginTransitionRef.current === transition) {
        loginTransitionRef.current = null
        stagingIdRef.current = null
      }
      if (transitionRef.current === transition) {
        transitionRef.current = null
        setPasswordInput("")
        setConnectionBusy(false)
      }
    }
  }

  const leaveConnection = async (destination: "server" | "account" | "disconnect"): Promise<void> => {
    const previous = profileRef.current
    if (!previous || transitionRef.current) return
    const transition = new AbortController()
    transitionRef.current = transition
    setConnectionBusy(true)
    const api = detachConnection()
    resetChat()
    profileRef.current = null
    setProfile(null)
    setBackendInput(destination === "disconnect" ? "" : previous.backendBaseUrl)
    setAuthModeInput(destination === "disconnect" ? defaultAuthMode : previous.authMode)
    setApiKeyInput("")
    setUsernameInput("")
    setPasswordInput("")
    setConnectionAttempt(destination === "account" ? {
      label: "Remote sign-in required",
      detail: "Enter a Codexify account to authorize a new session.",
      tone: "attention",
    } : null)
    setBootState("disconnected")

    try {
      if (desktopPrivate) {
        // A retiring activation can authorize only this logout. The marker survives dismissal.
        try {
          if (storage.beginRemoteDisconnect) {
            await storage.beginRemoteDisconnect(previous.connectionId)
            await api?.logout()
          }
        } catch {
          // Endpoint and storage errors cannot prevent local teardown.
        }
        const notice = await finishDesktopDisconnect(previous, destination === "account")
        if (!transition.signal.aborted) {
          if (notice) setConnectionAttempt(notice)
          if (destination === "account") {
            profileRef.current = previous
            setProfile(previous)
          }
        }
        return
      }
      const revocation = api?.logout().catch(() => undefined)
      if (destination === "account") {
        await storage.clearRemoteSession(previous.connectionId)
        if (!transition.signal.aborted) {
          profileRef.current = previous
          setProfile(previous)
        }
      } else {
        await storage.clear(previous.connectionId)
        // Start revocation while the old host grant is still present.
        await revocation
        await releaseUnusedPermission(previous.backendBaseUrl)
      }
    } catch (error) {
      if (!transition.signal.aborted) {
        setConnectionAttempt({
          label: "Saved connection could not be cleared",
          detail: displayError(error),
          tone: "danger",
        })
      }
    } finally {
      if (transitionRef.current === transition) {
        transitionRef.current = null
        setConnectionBusy(false)
      }
    }
  }

  const handleRetryConnection = async (): Promise<void> => {
    const saved = profileRef.current
    if (!saved || transitionRef.current) return
    const transition = new AbortController()
    transitionRef.current = transition
    setConnectionBusy(true)
    detachConnection()
    interventionDecisionInFlightRef.current = false
    setInterventionBusyAction(null)
    setOperationBusy(false)
    setCompletionState("idle")
    setCompletionReceipt(null)
    setConnectionState("checking")
    setSurfaceError(null)

    let api: CodexifyExtensionApi | undefined
    let signIn = false
    try {
      const pattern = buildOriginPermissionPattern(saved.backendBaseUrl)
      if (!(await permissionClient.request(pattern))) {
        if (desktopPrivate) requireRemoteSignIn(saved.connectionId, "permission_missing")
        else setConnectionState("permission_missing")
        return
      }
      if (transition.signal.aborted) return
      let remoteSession: RemoteSessionCredential | null = null
      if (saved.authMode === "remote") {
        remoteSession = await storage.loadRemoteSession(saved)
        if (transition.signal.aborted) return
        if (!isRemoteSessionUsable(remoteSession, saved, Math.floor(Date.parse(now()) / 1000))) {
          signIn = true
          return
        }
      }
      api = apiFactory(saved, remoteSession)
      apiRef.current = api
      await api.verifyConnection()
      if (apiRef.current !== api) return
      await storage.updateLastVerifiedAt(now(), saved.connectionId)
      if (apiRef.current !== api) return
      setConnectionState("ready")
      void loadPreferences(api)
      void loadProjects(api)
      await hydrateChat(api, saved.selectedThreadId, selectedProjectId, selectedOriginSystem)
    } catch (error) {
      if (!transition.signal.aborted) recordConnectionFailure(error)
    } finally {
      if (transitionRef.current === transition) {
        transitionRef.current = null
        setConnectionBusy(false)
        if (signIn) void leaveConnection("account")
      }
    }
  }

  const closeSheet = (): void => {
    setOpenSheet(null)
  }

  const toggleDrawerDisclosure = (disclosure: DrawerDisclosure, trigger: HTMLButtonElement): void => {
    drawerTriggerRef.current = trigger
    setDrawerDisclosure((current) => current === disclosure ? null : disclosure)
  }

  const closeDrawerDisclosure = (): void => {
    setDrawerDisclosure(null)
    drawerTriggerRef.current?.focus()
  }

  const selectThread = async (threadId: number): Promise<void> => {
    const api = apiRef.current
    if (!api || connectionState !== "ready" || threadId === selectedThreadId) {
      setOpenSheet(null)
      return
    }
    activeTaskStopRef.current?.()
    activeTaskStopRef.current = null
    setCompletionState("idle")
    setCompletionReceipt(null)
    if (desktopPrivate) setRecoveringReceipt(true)
    selectedThreadIdRef.current = threadId
    setSelectedThreadId(threadId)
    setSelectedThreadRecord(
      threads.find((thread) => thread.id === threadId) ?? null,
    )
    setMessages([])
    setIntervention(null)
    setInterventionError(null)
    setInterventionNotice(null)
    setSurfaceError(null)
    setOpenSheet(null)
    await rememberSelectedThread(api, threadId)
    await Promise.all([
      loadMessages(api, threadId),
      loadIntervention(api, threadId),
    ])
    if (apiRef.current === api && selectedThreadIdRef.current === threadId) {
      await recoverPendingReceipt(api, threadId)
    }
  }

  const changeProjectScope = async (projectId: number | null): Promise<void> => {
    const api = apiRef.current
    if (!api || connectionState !== "ready") return
    threadQueryVersionRef.current += 1
    setSelectedProjectId(projectId)
    // Match Guardian's main navigation: an explicit project supersedes any
    // active provenance lens without changing a thread's backend association.
    setSelectedOriginSystem(null)
    setSurfaceError(null)
    await loadThreadPage(api, {
      reset: true,
      projectId,
      originSystem: null,
    })
  }

  const changeOriginScope = async (
    originSystem: ConversationOriginSystem | null,
  ): Promise<void> => {
    const api = apiRef.current
    if (!api || connectionState !== "ready") return
    threadQueryVersionRef.current += 1
    setSelectedOriginSystem(originSystem)
    setSurfaceError(null)
    await loadThreadPage(api, {
      reset: true,
      projectId: selectedProjectId,
      originSystem,
    })
  }

  const loadMoreThreads = async (): Promise<void> => {
    const api = apiRef.current
    if (!api || connectionState !== "ready" || threadsLoadingMore || !threadsHasMore) return
    await loadThreadPage(api, {
      reset: false,
      projectId: selectedProjectId,
      originSystem: selectedOriginSystem,
    })
  }

  const createNewThread = async (title = "New Chat"): Promise<CodexifyThread | null> => {
    const api = apiRef.current
    if (!api || connectionState !== "ready") return null
    setOperationBusy(true)
    setSurfaceError(null)
    try {
      const thread = await api.createThread(title, selectedProjectId)
      if (apiRef.current !== api) return null
      setThreads((current) => [thread, ...current.filter((item) => item.id !== thread.id)])
      setSelectedThreadId(thread.id)
      selectedThreadIdRef.current = thread.id
      setSelectedThreadRecord(thread)
      setMessages([])
      setIntervention(null)
      setInterventionError(null)
      setInterventionNotice(null)
      setMessageLoadState("ready")
      setCompletionState("idle")
      setCompletionReceipt(null)
      setOpenSheet(null)
      await rememberSelectedThread(api, thread.id)
      return apiRef.current === api ? thread : null
    } catch (error) {
      if (apiRef.current === api) recordConnectionFailure(error)
      return null
    } finally {
      if (apiRef.current === api) setOperationBusy(false)
    }
  }

  const handleNewChat = async (): Promise<void> => {
    const api = apiRef.current
    const thread = await createNewThread()
    if (!thread) return
    setRecoveringReceipt(false)
    requestAnimationFrame(() => {
      if (apiRef.current === api && selectedThreadIdRef.current === thread.id) {
        composerRef.current?.focus()
      }
    })
  }

  const handleCancel = async (): Promise<void> => {
    const api = apiRef.current
    const receipt = completionReceipt
    if (!api || !receipt || !completionPending) return

    setSurfaceError(null)
    setCompletionState("cancellation_requested")
    try {
      await api.cancelTask(receipt.taskId)
    } catch (error) {
      if (apiRef.current !== api) return
      recordConnectionFailure(error)
      setSurfaceError(`${displayError(error)} Task observation remains active.`)
      setCompletionState("connection_lost")
    }
  }

  const handleAccentPick = useCallback(async (token: UserAccentToken): Promise<void> => {
    const api = apiRef.current
    if (!api || connectionState !== "ready" || token === accentToken) return
    const previousToken = accentToken
    setAccentToken(token)
    setAccentSaveError(null)
    try {
      await api.updateAccentColor(token)
    } catch (error) {
      if (apiRef.current !== api || invalidatePrivateSessionOnError(error)) return
      setAccentToken(previousToken)
      setAccentSaveError("Accent not saved — the backend could not be reached.")
    }
  }, [accentToken, connectionState, invalidatePrivateSessionOnError])

  const handleInterventionDecision = async (
    action: InterventionDecisionAction,
  ): Promise<void> => {
    const api = apiRef.current
    const currentIntervention = intervention
    const approvalId = currentIntervention?.decision.approvalId
    if (
      !api || connectionState !== "ready" ||
      !currentIntervention ||
      typeof approvalId !== "number" ||
      interventionDecisionInFlightRef.current
    ) {
      return
    }

    interventionDecisionInFlightRef.current = true
    setInterventionBusyAction(action)
    setInterventionError(null)
    setInterventionNotice(null)
    const acknowledgement = action === "approve" ? "Approved." : "Denied."

    try {
      if (action === "approve") {
        await api.approveBrowserApproval(
          approvalId,
          `Approved from thread ${currentIntervention.threadId} side panel.`,
        )
      } else {
        await api.denyBrowserApproval(
          approvalId,
          `Denied from thread ${currentIntervention.threadId} side panel.`,
        )
      }
      if (apiRef.current === api && selectedThreadIdRef.current === currentIntervention.threadId) {
        setInterventionNotice(acknowledgement)
        await loadIntervention(
          api,
          currentIntervention.threadId,
          acknowledgement,
        )
      }
    } catch (error) {
      if (apiRef.current === api && selectedThreadIdRef.current === currentIntervention.threadId &&
          !invalidatePrivateSessionOnError(error)) {
        setInterventionError(displayError(error))
      }
    } finally {
      if (apiRef.current === api) {
        interventionDecisionInFlightRef.current = false
        setInterventionBusyAction(null)
      }
    }
  }

  const handleTellGuardianWhatToDoInstead = (): void => {
    if (!intervention) return
    setComposerValue(intervention.redirectPrompt)
    composerRef.current?.focus()
  }

  const handleSend = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault()
    const content = composerValue.trim()
    const api = apiRef.current
    if (!content || !api || connectionState !== "ready" || completionPending || recoveringReceipt) return

    setSurfaceError(null)
    setCompletionReceipt(null)
    setCompletionState(CHAT_REQUEST_STATES.DISPATCHING)

    let threadId = selectedThreadId
    if (threadId === null) {
      const created = await createNewThread(threadTitleFromMessage(content))
      if (apiRef.current !== api) return
      if (!created) {
        setCompletionState(CHAT_REQUEST_STATES.FAILED_RETRYABLE)
        return
      }
      threadId = created.id
      setCompletionState(CHAT_REQUEST_STATES.DISPATCHING)
    }

    let receipt: CompletionReceipt
    try {
      await api.persistUserMessage(threadId, content)
      if (apiRef.current !== api) return
      setComposerValue("")
      await loadMessages(api, threadId)
      if (apiRef.current !== api) return
      receipt = await api.requestCompletion(threadId)
      if (apiRef.current !== api) return
      const active = profileRef.current
      if (desktopPrivate && active?.authMode === "remote") {
        try {
          await storage.savePendingReceipt?.(active, receipt)
        } catch {
          if (apiRef.current === api && selectedThreadIdRef.current === threadId) {
            setSurfaceError("Guardian accepted the request. Its observation could not be saved for reopening.")
          }
        }
      }
      if (apiRef.current !== api || selectedThreadIdRef.current !== threadId) return
      setCompletionReceipt(receipt)
      setCompletionState(CHAT_REQUEST_STATES.AWAITING_ACK)
      void loadIntervention(api, threadId)
    } catch (error) {
      if (apiRef.current !== api) return
      recordConnectionFailure(error)
      setCompletionState(CHAT_REQUEST_STATES.FAILED_RETRYABLE)
      return
    }

    observeReceipt(api, receipt)
  }

  if (connectionBlockReason) {
    return (
      <main className="connection-screen">
        <div className="brand-mark" aria-hidden="true">C</div>
        <p className="eyebrow">Codexify Browser Companion</p>
        <h1>Safari popup preview</h1>
        <p className="muted-copy">{connectionBlockReason}</p>
      </main>
    )
  }

  if (bootState === "loading") {
    return (
      <main className="connection-screen" aria-busy="true">
        <div className="brand-mark" aria-hidden="true">C</div>
        <p className="eyebrow">Codexify</p>
        <h1>Opening private chat</h1>
        <p className="muted-copy">Restoring the extension-local connection profile.</p>
      </main>
    )
  }

  if (bootState === "disconnected") {
    return (
      <main className="connection-screen">
        <div className="brand-mark" aria-hidden="true">C</div>
        <p className="eyebrow">{desktopPrivate ? "Codexify Browser Companion" : "Codexify Side Panel"}</p>
        <h1>Connect your private runtime</h1>
        <p className="muted-copy">
          Enter your private Codexify server. Use HTTPS for LAN or Tailscale access.
        </p>

        {profile?.authMode === "remote" && authModeInput === "remote" && backendInput === profile.backendBaseUrl ? (
          <p className="muted-copy">Previous account: {profile.sessionUserId}. Sign-in required.</p>
        ) : null}
        <form className="connection-form" onSubmit={handleSaveAndConnect} autoComplete="off">
          <label htmlFor="backend-url">Backend URL</label>
          <input
            id="backend-url"
            name="backend-url"
            type="url"
            inputMode="url"
            placeholder={desktopPrivate ? privateSafariOrigin() ?? "Enter private HTTPS origin" : "Enter backend origin"}
            value={backendInput}
            onChange={(event) => {
              setBackendInput(event.target.value)
              setApiKeyInput("")
              setUsernameInput("")
              setPasswordInput("")
              setConnectionAttempt(null)
            }}
            disabled={connectionBusy}
            autoComplete="url"
            required
          />

          {desktopPrivate ? (
            <p className="credential-notice">Authentication method · Remote account session</p>
          ) : (
            <fieldset className="auth-mode-picker" disabled={connectionBusy}>
              <legend>Authentication method</legend>
              <div>
                <button
                  className={authModeInput === "local" ? "auth-mode-button auth-mode-button--active" : "auth-mode-button"}
                  type="button"
                  aria-pressed={authModeInput === "local"}
                  onClick={() => {
                    setAuthModeInput("local")
                    setUsernameInput("")
                    setPasswordInput("")
                  }}
                >
                  Local API key
                </button>
                <button
                  className={authModeInput === "remote" ? "auth-mode-button auth-mode-button--active" : "auth-mode-button"}
                  type="button"
                  aria-pressed={authModeInput === "remote"}
                  onClick={() => {
                    setAuthModeInput("remote")
                    setApiKeyInput("")
                  }}
                >
                  Remote session
                </button>
              </div>
            </fieldset>
          )}

          {authModeInput === "local" ? (
            <>
              <label htmlFor="api-key">Authentication API key</label>
              <input
                id="api-key"
                name="api-key"
                type="password"
                value={apiKeyInput}
                onChange={(event) => setApiKeyInput(event.target.value)}
                disabled={connectionBusy}
                autoComplete="off"
                required
              />
            </>
          ) : (
            <>
              <label htmlFor="remote-username">Codexify username</label>
              <input
                id="remote-username"
                name="remote-username"
                type="text"
                value={usernameInput}
                onChange={(event) => setUsernameInput(event.target.value)}
                disabled={connectionBusy}
                autoComplete="off"
                required
              />

              <label htmlFor="remote-password">Codexify password</label>
              <input
                id="remote-password"
                name="remote-password"
                type="password"
                value={passwordInput}
                onChange={(event) => setPasswordInput(event.target.value)}
                disabled={connectionBusy}
                autoComplete="off"
                required
              />
            </>
          )}

          <p className="credential-notice">
            {authModeInput === "local" ? (
              <>
                Private local credential: the key is stored only in this extension&apos;s
                <code> chrome.storage.local</code>, never Chrome Sync.
              </>
            ) : desktopPrivate ? (
              <>Your password is used for sign-in. The account token stays in Safari extension session storage.</>
            ) : (
              <>
                Your password is never stored. The revocable session token stays only in
                <code> chrome.storage.session</code> and clears when Chrome restarts or the extension reloads.
              </>
            )}
          </p>

          {connectionAttempt ? (
            <div
              className={`status-card status-card--${connectionAttempt.tone}`}
              role="status"
              data-testid="connection-attempt"
            >
              <strong>{connectionAttempt.label}</strong>
              <span>{connectionAttempt.detail}</span>
            </div>
          ) : null}

          <button className="primary-button" type="submit" disabled={connectionBusy}>
            {connectionBusy
              ? "Connecting…"
              : authModeInput === "remote"
                ? "Sign in and connect"
                : "Save and connect"}
          </button>
        </form>
      </main>
    )
  }

  return (
    <div className="side-panel-shell">
      <header className="panel-header">
        <button
          className="thread-switcher"
          type="button"
          aria-expanded={openSheet === "threads"}
          aria-haspopup="dialog"
          aria-controls="thread-drawer"
          onClick={() => {
            setDrawerDisclosure(null)
            setOpenSheet("threads")
          }}
          disabled={completionPending}
        >
          <PanelIcon name="conversations" size={19} />
          <span className="session-title">
            <span>{GUARDIAN_NAME}</span>
            <strong>{selectedThread?.title ?? "Threads"}</strong>
          </span>
        </button>
        <div className="header-actions">
          {profile ? (
            <button
              className={`connection-trigger connection-trigger--${connectionPresentation.tone}`}
              type="button"
              aria-label={`Connection settings · ${connectionPresentation.label}`}
              title={profile.backendBaseUrl}
              aria-haspopup="dialog"
              aria-expanded={openSheet === "connection"}
              aria-controls="connection-sheet"
              onClick={() => setOpenSheet("connection")}
            >
              <PanelIcon name="connection" size={16} />
              <span>{connectionPresentation.label}</span>
            </button>
          ) : null}
          <button
            className="icon-button new-chat-button"
            type="button"
            aria-label="New Chat"
            title="New Chat"
            onClick={() => void handleNewChat()}
            disabled={operationBusy || completionPending || connectionState !== "ready"}
          >
            <PanelIcon name="newChat" />
          </button>
        </div>
      </header>

      {openSheet === "threads" ? (
        <PanelSheet
          id="thread-drawer"
          className="panel-sheet thread-drawer"
          title="Threads"
          onDismiss={closeSheet}
          onEscape={drawerDisclosure ? closeDrawerDisclosure : closeSheet}
          headerActions={
            <>
              {selectedThread ? (
                <button
                  className="icon-button"
                  type="button"
                  aria-label="Thread details"
                  aria-controls="drawer-details"
                  aria-expanded={drawerDisclosure === "details"}
                  title="Thread details"
                  onClick={(event) => toggleDrawerDisclosure("details", event.currentTarget)}
                >
                  <PanelIcon name="info" />
                </button>
              ) : null}
              <button
                className="icon-button new-chat-button"
                type="button"
                aria-label="New Chat"
                title="New Chat"
                onClick={() => void handleNewChat()}
                disabled={operationBusy || completionPending || connectionState !== "ready"}
              >
                <PanelIcon name="newChat" />
              </button>
            </>
          }
        >
          <div className="drawer-tools">
            <div className="drawer-scopes">
              <button
                className="drawer-project"
                type="button"
                aria-label={`Project: ${projectScopeLabel}`}
                aria-controls="drawer-project"
                aria-expanded={drawerDisclosure === "project"}
                title={projectScopeLabel}
                onClick={(event) => toggleDrawerDisclosure("project", event.currentTarget)}
              >
                <PanelIcon name="folder" size={16} />
                <span>{projectScopeLabel}</span>
                <PanelIcon name="chevron" size={13} />
              </button>
              <button
                className="drawer-origin"
                type="button"
                aria-label={selectedOriginSystem ? `Filter by origin: ${originLabel(selectedOriginSystem)}` : "Filter by origin"}
                aria-controls="drawer-origin"
                aria-expanded={drawerDisclosure === "origin"}
                data-filtered={selectedOriginSystem !== null}
                onClick={(event) => toggleDrawerDisclosure("origin", event.currentTarget)}
              >
                <PanelIcon name="filter" size={16} />
                <span>{selectedOriginSystem ? originLabel(selectedOriginSystem) : "Origin"}</span>
              </button>
            </div>
            {drawerDisclosure ? (
              <div
                id={`drawer-${drawerDisclosure}`}
                className="drawer-disclosure"
                ref={drawerDisclosureRef}
                role={drawerDisclosure === "details" ? "region" : undefined}
                aria-label={drawerDisclosure === "details" ? "Thread details" : undefined}
                tabIndex={-1}
              >
                {drawerDisclosure === "project" ? (
                  <div className="drawer-options" role="group" aria-label="Project scope">
                    {[{ id: null, name: "All projects" }, ...projects].map(({ id, name }) => (
                      <button
                        key={id ?? "all"}
                        type="button"
                        aria-pressed={id === selectedProjectId}
                        onClick={() => {
                          closeDrawerDisclosure()
                          void changeProjectScope(id)
                        }}
                      >
                        <span>{name}</span>
                        {id === selectedProjectId ? <PanelIcon name="check" size={15} /> : null}
                      </button>
                    ))}
                  </div>
                ) : null}
                {drawerDisclosure === "origin" ? (
                  <div className="drawer-options" role="group" aria-label="Conversation origin">
                    {[null, ...CONVERSATION_ORIGIN_SYSTEMS].map((origin) => (
                      <button
                        key={origin ?? "all"}
                        type="button"
                        aria-pressed={origin === selectedOriginSystem}
                        onClick={() => {
                          closeDrawerDisclosure()
                          void changeOriginScope(origin)
                        }}
                      >
                        <span>{origin === null ? "All origins" : originLabel(origin)}</span>
                        {origin === selectedOriginSystem ? <PanelIcon name="check" size={15} /> : null}
                      </button>
                    ))}
                  </div>
                ) : null}
                {drawerDisclosure === "details" && selectedThread ? (
                  <div className="drawer-thread-details">
                    <p>{selectedThread.title}</p>
                    <dl className="panel-facts" aria-label="Selected thread context">
                      {selectedMetadata.map(({ label, value }) => (
                        <div key={label}>
                          <dt>{label}</dt>
                          <dd>{value}</dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
          <div className="thread-list">
            {threadsLoading ? <p className="list-state">Loading threads…</p> : null}
            {!threadsLoading && threads.length === 0 ? (
              <p className="list-state">No conversations in this view.</p>
            ) : null}
            {threads.map((thread) => (
              <button
                key={thread.id}
                className={`thread-row${thread.id === selectedThreadId ? " thread-row--active" : ""}`}
                type="button"
                aria-current={thread.id === selectedThreadId ? "true" : undefined}
                onClick={() => void selectThread(thread.id)}
              >
                <span className="thread-row__label">
                  <strong>{thread.title}</strong>
                  {selectedProjectId === null && (thread.projectId === null || thread.projectName) ? (
                    <small>{thread.projectName ?? "Unfiled"}</small>
                  ) : null}
                </span>
              </button>
            ))}
            {threadsHasMore ? (
              <button
                className="load-more-threads"
                type="button"
                disabled={threadsLoadingMore}
                onClick={() => void loadMoreThreads()}
              >
                {threadsLoadingMore ? "Loading more…" : "Load more"}
              </button>
            ) : null}
          </div>
        </PanelSheet>
      ) : null}

      {profile && openSheet === "connection" ? (
        <PanelSheet id="connection-sheet" className="panel-sheet connection-sheet" title="Connection settings" onDismiss={closeSheet}>
          <div className="connection-sheet__body">
            <dl className="panel-facts" aria-label="Active connection">
              <div><dt>Status</dt><dd>{connectionPresentation.label}</dd></div>
              <div><dt>Server</dt><dd>{profile.backendBaseUrl}</dd></div>
              <div><dt>Authentication</dt><dd>{profile.authMode === "local" ? "Local API key" : "Remote session"}</dd></div>
              {profile.authMode === "remote" ? (
                <div>
                  <dt>{connectionState === "ready" ? "Account" : "Saved account"}</dt>
                  <dd title={profile.sessionUserId}>
                    {connectionState === "ready" ? accountDisplayName ?? profile.sessionUserId : profile.sessionUserId}
                  </dd>
                </div>
              ) : null}
            </dl>
            <label className="connection-appearance">
              <span>Workspace accent</span>
              <select
                value={accentToken}
                disabled={connectionState !== "ready"}
                onChange={(event) => {
                  const token = USER_ACCENT_TOKENS.find((value) => value === event.currentTarget.value)
                  if (token) void handleAccentPick(token)
                }}
              >
                {USER_ACCENT_TOKENS.map((token) => (
                  <option key={token} value={token}>{USER_ACCENT_LABELS[token]}</option>
                ))}
              </select>
            </label>
            {accentSaveError ? <p className="connection-sheet__error" role="alert">{accentSaveError}</p> : null}
            <div className="connection-actions">
              <button className="quiet-button" type="button" disabled={connectionBusy}
                onClick={() => void leaveConnection("server")}>Change server</button>
              {profile.authMode === "remote" && connectionState === "ready" ? (
                <button className="quiet-button" type="button" disabled={connectionBusy}
                  onClick={() => void leaveConnection("account")}>Change account</button>
              ) : null}
              <button className="danger-button" type="button" disabled={operationBusy || connectionBusy}
                onClick={() => void leaveConnection("disconnect")}>Disconnect</button>
            </div>
          </div>
        </PanelSheet>
      ) : null}

      <main className="message-lane">
        {connectionState !== "ready" ? (
          <div className={`connection-banner status-card--${connectionPresentation.tone}`} role="status">
            <div>
              <strong>{connectionPresentation.label}</strong>
              <span>{connectionPresentation.detail}</span>
            </div>
            {connectionState !== "checking" && connectionState !== "invalid_endpoint" ? (
              <button className="quiet-button" type="button" disabled={connectionBusy}
                onClick={() => void (connectionState === "authentication_rejected"
                  ? leaveConnection(profile?.authMode === "remote" ? "account" : "server")
                  : handleRetryConnection())}>
                {connectionState === "authentication_rejected"
                  ? profile?.authMode === "remote" ? "Sign in again" : "Enter API key"
                  : "Retry"}
              </button>
            ) : null}
          </div>
        ) : null}

        {surfaceError ? (
          <div className="surface-error" role="alert">
            <span>{surfaceError}</span>
            {selectedThreadId !== null ? (
              <button
                className="text-button"
                type="button"
                onClick={() => {
                  const api = apiRef.current
                  if (api && connectionState === "ready") void loadMessages(api, selectedThreadId)
                }}
              >
                Refresh
              </button>
            ) : null}
          </div>
        ) : null}

        {accentSaveError && openSheet !== "connection" ? (
          <div className="surface-error" role="alert">
            <span>{accentSaveError}</span>
          </div>
        ) : null}

        <div className="transcript-viewport">
          <section className="messages" aria-label="Chat messages" aria-busy={messageLoadState === "loading"}>
            {messageLoadState === "loading" ? (
              <div className="empty-state"><p>Loading persisted messages…</p></div>
            ) : null}
            {messageLoadState === "failed" ? (
              <div className="empty-state"><p>Persisted messages could not be loaded.</p></div>
            ) : null}
            {messageLoadState !== "loading" && messageLoadState !== "failed" && visibleMessages.length === 0 ? (
              <div className="empty-state">
                <h1>{selectedThreadId === null ? "Start a conversation" : "This conversation is empty"}</h1>
              </div>
            ) : null}
            {visibleMessages.map((message) => (
              <article
                key={message.id}
                className={`message message--${message.role}`}
                data-message-id={message.id}
              >
                <span className="message-role">{message.role === "assistant" ? GUARDIAN_NAME : "You"}</span>
                {message.role === "assistant" ? (
                  <MarkdownMessage content={message.content} className="codexify-markdown" />
                ) : (
                  <p>{message.content}</p>
                )}
              </article>
            ))}
            <div ref={messageEndRef} />
          </section>
        </div>
      </main>

      <footer className="composer-dock" aria-busy={interventionLoading}>
        <div className="composer-notices">
          {completionState !== "idle" ? (
            <div
              className={`task-indicator task-indicator--${completionPresentation.tone}`}
              role="status"
              aria-live="polite"
              id="completion-status"
              data-testid="task-state"
              data-task-state={completionState}
            >
              <span className="task-dot" aria-hidden="true" />
              <div>
                <strong>{completionPresentation.label}</strong>
                <span>{completionPresentation.detail}</span>
              </div>
              {completionReceipt ? (
                <span className="task-id" title="Completion task identity">
                  {completionReceipt.taskId.slice(0, 8)}
                </span>
              ) : null}
              {completionPending && completionReceipt ? (
                <button
                  className="task-cancel-button"
                  type="button"
                  onClick={() => void handleCancel()}
                  disabled={operationBusy || completionState === "cancellation_requested"}
                >
                  Cancel
                </button>
              ) : null}
            </div>
          ) : null}

          {intervention ? (
            <SidePanelInterventionCard
              busyAction={interventionBusyAction}
              error={interventionError}
              intervention={intervention}
              notice={interventionNotice}
              onApprove={() => void handleInterventionDecision("approve")}
              onDeny={() => void handleInterventionDecision("deny")}
              onTellGuardian={handleTellGuardianWhatToDoInstead}
            />
          ) : null}
        </div>

        <form className="composer" onSubmit={handleSend}>
          <label className="sr-only" htmlFor="composer-input">Message Guardian</label>
          <textarea
            ref={composerRef}
            id="composer-input"
            value={composerValue}
            onChange={(event) => setComposerValue(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault()
                event.currentTarget.form?.requestSubmit()
              }
            }}
            placeholder="Message Guardian…"
            aria-describedby={completionState === "idle" ? undefined : "completion-status"}
            rows={2}
            disabled={connectionState !== "ready"}
          />
          <button
            className="send-button"
            type="submit"
            aria-label="Send message"
            disabled={!composerValue.trim() || completionPending || recoveringReceipt || connectionState !== "ready"}
          >
            <PanelIcon name="send" size={20} />
          </button>
        </form>
      </footer>
    </div>
  )
}
