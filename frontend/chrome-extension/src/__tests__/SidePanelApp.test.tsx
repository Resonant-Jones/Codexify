import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest"
import { USER_ACCENT_CSS_VARS } from "../../../src/contracts/userAccentTokens"
import { CodexifyApiError } from "../codexifyExtensionApi"
import { SidePanelApp } from "../SidePanelApp"
import {
  CONNECTION_PROFILE_VERSION,
  buildOriginPermissionPattern,
  type ConnectionProfile,
  type OriginPermissionClient,
  type RemoteSessionCredential,
} from "../connectionProfile"
import type { ConnectionStorage } from "../chromeStorage"
import type {
  CodexifyExtensionApi,
  CodexifyMessage,
  CodexifyProfilePresentation,
  CodexifyThread,
  CompletionReceipt,
  TaskLifecycleCallbacks,
} from "../codexifyExtensionApi"

const fixedTimestamp = "2026-07-21T12:00:00.000Z"
const fixedNow = (): string => fixedTimestamp
const placeholderCredential = (): string => ["unit", "test", "credential"].join("-")
const placeholderPassword = (): string => ["unit", "test", "password"].join("-")
const remoteSession: RemoteSessionCredential = {
  backendBaseUrl: "https://codexify.test",
  token: ["unit", "test", "session"].join("-"),
  userId: "remote-user",
  expiresAt: 1_900_000_000,
}

function savedProfile(selectedThreadId: number | null = 7): ConnectionProfile {
  return {
    version: CONNECTION_PROFILE_VERSION,
    connectionId: "local-profile-id",
    backendBaseUrl: "http://127.0.0.1:8888",
    authMode: "local",
    apiKey: placeholderCredential(),
    sessionUserId: null,
    sessionExpiresAt: null,
    selectedThreadId,
    connectedAt: fixedTimestamp,
    lastVerifiedAt: fixedTimestamp,
  }
}

function savedRemoteProfile(selectedThreadId: number | null = 7): ConnectionProfile {
  return {
    version: CONNECTION_PROFILE_VERSION,
    connectionId: "remote-profile-id",
    backendBaseUrl: "https://codexify.test",
    authMode: "remote",
    apiKey: null,
    sessionUserId: remoteSession.userId,
    sessionExpiresAt: remoteSession.expiresAt,
    selectedThreadId,
    connectedAt: fixedTimestamp,
    lastVerifiedAt: fixedTimestamp,
  }
}

function memoryStorage(
  initial: ConnectionProfile | null,
  initialSession: RemoteSessionCredential | null = null,
): {
  storage: ConnectionStorage
  current(): ConnectionProfile | null
  currentSession(): RemoteSessionCredential | null
} {
  let value = initial ? { ...initial } : null
  let sessionValue = initialSession ? { ...initialSession } : null
  let disconnecting: string | null = null
  const storage: ConnectionStorage = {
    load: vi.fn(async () => (value ? { ...value } : null)),
    save: vi.fn(async (next, credential) => {
      value = { ...next }
      sessionValue = credential
    }),
    loadRemoteSession: vi.fn(async () => (sessionValue ? { ...sessionValue } : null)),
    beginRemoteDisconnect: vi.fn(async (id) => { disconnecting = id }),
    isRemoteDisconnectPending: vi.fn(async (id) => disconnecting === id),
    clearRemoteSession: vi.fn(async () => {
      disconnecting = null
      sessionValue = null
    }),
    updateSelectedThreadId: vi.fn(async (selectedThreadId) => {
      if (value) value = { ...value, selectedThreadId }
    }),
    updateLastVerifiedAt: vi.fn(async (lastVerifiedAt) => {
      if (value) value = { ...value, lastVerifiedAt }
    }),
    clear: vi.fn(async () => {
      disconnecting = null
      value = null
      sessionValue = null
    }),
  }
  return {
    storage,
    current: () => (value ? { ...value } : null),
    currentSession: () => (sessionValue ? { ...sessionValue } : null),
  }
}

function permissionMock(): OriginPermissionClient & {
  request: ReturnType<typeof vi.fn>
  contains: ReturnType<typeof vi.fn>
  remove: ReturnType<typeof vi.fn>
} {
  return {
    request: vi.fn(async () => true),
    contains: vi.fn(async () => true),
    remove: vi.fn(async () => true),
  }
}

const thread: CodexifyThread = {
  id: 7,
  title: "Existing thread",
  createdAt: fixedTimestamp,
  updatedAt: fixedTimestamp,
  projectId: null,
  projectName: null,
  originSystem: null,
  providerOverride: null,
  modelOverride: null,
  threadConfig: null,
}

function threadPage(
  threads: CodexifyThread[],
  nextOffset = threads.length,
  hasMore = false,
) {
  return { threads, nextOffset, hasMore }
}

const userMessage: CodexifyMessage = {
  id: "message-user",
  threadId: 7,
  role: "user",
  content: "Persisted user message",
  createdAt: "2026-07-21T12:00:01.000Z",
  turnId: "turn-unit",
}

const assistantMessage: CodexifyMessage = {
  id: "message-assistant",
  threadId: 7,
  role: "assistant",
  content: "Persisted assistant reply with **bold** and `code`.",
  createdAt: "2026-07-21T12:00:02.000Z",
  turnId: "turn-unit",
}

const receipt: CompletionReceipt = {
  taskId: "task-unit-12345678",
  requestId: "request-unit",
  turnId: "turn-unit",
  threadId: 7,
  acceptanceStatus: "accepted",
  acceptanceWarnings: [],
  messagesUrl: "/api/chat/7/messages",
  traceUrl: "/api/chat/debug/rag-trace/7/latest",
}

function apiMock(overrides: Partial<CodexifyExtensionApi> = {}): CodexifyExtensionApi {
  return {
    verifyConnection: vi.fn(async () => undefined),
    logout: vi.fn(async () => undefined),
    getUserProfile: vi.fn(async () => ({ accentToken: "default", displayName: null })),
    updateAccentColor: vi.fn(async () => undefined),
    listProjects: vi.fn(async () => []),
    listThreads: vi.fn(async () => threadPage([thread], 1)),
    getThread: vi.fn(async () => thread),
    createThread: vi.fn(async () => thread),
    listMessages: vi.fn(async () => [userMessage, assistantMessage]),
    listAgentRuns: vi.fn(async () => []),
    listPendingApprovals: vi.fn(async () => []),
    approveBrowserApproval: vi.fn(async (approvalId) => ({
      approvalId,
      operation: "evaluate",
      status: "APPROVED",
      target: null,
    })),
    denyBrowserApproval: vi.fn(async (approvalId) => ({
      approvalId,
      operation: "evaluate",
      status: "DENIED",
      target: null,
    })),
    persistUserMessage: vi.fn(async () => undefined),
    requestCompletion: vi.fn(async () => receipt),
    cancelTask: vi.fn(async () => undefined),
    subscribeToTask: vi.fn(() => () => undefined),
    ...overrides,
  }
}

// jsdom does not implement the modal dialog methods. The browser preview
// exercises native modality and focus restoration.
beforeAll(() => {
  if (HTMLDialogElement.prototype.showModal) return
  Object.defineProperties(HTMLDialogElement.prototype, {
    showModal: { configurable: true, value(this: HTMLDialogElement) { this.open = true } },
    close: { configurable: true, value(this: HTMLDialogElement) { this.open = false } },
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

function openConnectionSettings() {
  fireEvent.click(screen.getByRole("button", { name: /^Connection settings/ }))
  return within(screen.getByRole("dialog", { name: "Connection settings" }))
}

function desktopSafariFixture() {
  vi.stubEnv("MODE", "safari-desktop")
  vi.stubEnv("VITE_SAFARI_PRIVATE_ORIGIN", remoteSession.backendBaseUrl)
  const removed = { addListener: vi.fn(), removeListener: vi.fn() }
  vi.stubGlobal("browser", { permissions: { onRemoved: removed } })
  return removed
}

function enterDesktopLogin(endpoint: string) {
  fireEvent.change(screen.getByLabelText("Backend URL"), { target: { value: endpoint } })
  fireEvent.change(screen.getByLabelText("Codexify username"), { target: { value: remoteSession.userId } })
  fireEvent.change(screen.getByLabelText("Codexify password"), { target: { value: placeholderPassword() } })
  fireEvent.click(screen.getByRole("button", { name: "Sign in and connect" }))
}

describe("Private macOS Safari popup", () => {
  it("exposes only remote sign-in and requests a grant only for the selected exact origin", async () => {
    desktopSafariFixture()
    const memory = memoryStorage(null)
    const permissions = permissionMock()
    const remoteLogin = vi.fn(async () => remoteSession)
    const api = apiMock({
      logout: vi.fn(async () => { throw new Error("Fixture server unavailable") }),
      verifyConnection: vi.fn(async () => {
        expect(memory.current()).toMatchObject({ backendBaseUrl: remoteSession.backendBaseUrl, authMode: "remote" })
        expect(memory.currentSession()).toEqual(remoteSession)
      }),
    })
    render(<SidePanelApp connectionBlockReason={null} storage={memory.storage} permissionClient={permissions}
      remoteLogin={remoteLogin} apiFactory={() => api} now={fixedNow} />)
    expect(await screen.findByLabelText("Backend URL")).toHaveValue("")
    expect(screen.queryByText("Local API key")).not.toBeInTheDocument()
    expect(screen.queryByLabelText("Authentication API key")).not.toBeInTheDocument()
    expect(permissions.request).not.toHaveBeenCalled()
    enterDesktopLogin("https://codexify.test:9443")
    expect(await screen.findByText(/exact private HTTPS origin/)).toBeVisible()
    expect(permissions.request).not.toHaveBeenCalled()
    permissions.request.mockResolvedValueOnce(false)
    enterDesktopLogin(remoteSession.backendBaseUrl)
    expect(await screen.findByText("Host access not granted")).toBeVisible()
    expect(remoteLogin).not.toHaveBeenCalled()
    await waitFor(() => expect(screen.getByLabelText("Codexify password")).toBeEnabled())
    enterDesktopLogin(remoteSession.backendBaseUrl)
    expect(await screen.findByText("Connected")).toBeVisible()
    expect(api.verifyConnection).toHaveBeenCalledOnce()
    expect(remoteLogin).toHaveBeenCalledOnce()
    permissions.remove.mockResolvedValueOnce(false)
    fireEvent.click(openConnectionSettings().getByRole("button", { name: "Disconnect" }))
    await waitFor(() => expect(memory.currentSession()).toBeNull())
    expect(memory.current()).toBeNull()
    expect(api.logout).toHaveBeenCalledOnce()
    expect(await screen.findByText(/remove website access for this server/)).toBeVisible()
    expect(permissions.remove).toHaveBeenCalledWith(buildOriginPermissionPattern(remoteSession.backendBaseUrl))
    expect(screen.queryByLabelText("Authentication API key")).not.toBeInTheDocument()
  })

  it("preserves a valid session when Guardian denies access to a protected resource", async () => {
    desktopSafariFixture()
    const memory = memoryStorage(null)
    const api = apiMock({
      verifyConnection: vi.fn(async () => { throw new CodexifyApiError("access_denied", "Fixture refusal", 403) }),
    })
    render(<SidePanelApp connectionBlockReason={null} storage={memory.storage} permissionClient={permissionMock()}
      remoteLogin={async () => remoteSession} apiFactory={() => api} now={fixedNow} />)
    await screen.findByLabelText("Backend URL")
    enterDesktopLogin(remoteSession.backendBaseUrl)
    expect(await screen.findByRole("button", { name: "Retry" })).toBeVisible()
    expect(screen.getByText("Guardian denied access to this resource.")).toBeVisible()
    expect(memory.currentSession()).toEqual(remoteSession)
    expect(api.logout).not.toHaveBeenCalled()
    expect(screen.queryByLabelText("Codexify password")).not.toBeInTheDocument()
  })

  it("finishes local disconnect after the popup closes during remote logout", async () => {
    desktopSafariFixture()
    const memory = memoryStorage(savedRemoteProfile(), remoteSession)
    const permissions = permissionMock()
    let respond = () => {}
    const api = apiMock({
      logout: vi.fn(async () => new Promise<void>((resolve) => { respond = resolve })),
    })
    const popup = <SidePanelApp connectionBlockReason={null} storage={memory.storage} permissionClient={permissions}
      apiFactory={() => api} now={fixedNow} />
    const first = render(popup)
    expect(await screen.findByText(userMessage.content)).toBeVisible()
    fireEvent.click(openConnectionSettings().getByRole("button", { name: "Disconnect" }))
    await waitFor(() => expect(api.logout).toHaveBeenCalledOnce())
    expect(memory.storage.beginRemoteDisconnect).toHaveBeenCalledWith(savedRemoteProfile().connectionId)
    first.unmount()
    render(popup)
    expect(await screen.findByLabelText("Codexify password")).toBeVisible()
    expect(memory.current()).toBeNull()
    expect(memory.currentSession()).toBeNull()
    expect(permissions.remove).toHaveBeenCalledWith(buildOriginPermissionPattern(remoteSession.backendBaseUrl))
    expect(api.verifyConnection).toHaveBeenCalledOnce()
    expect(api.logout).toHaveBeenCalledOnce()
    await act(async () => respond())
  })

  it("removes a provisionally stored account session after verification fails", async () => {
    desktopSafariFixture()
    const memory = memoryStorage(null)
    const permissions = permissionMock()
    permissions.contains.mockResolvedValue(false)
    const api = apiMock({
      verifyConnection: vi.fn(async () => {
        expect(memory.currentSession()).toEqual(remoteSession)
        throw new CodexifyApiError("authentication_rejected", "Fixture rejection", 401)
      }),
    })
    render(<SidePanelApp connectionBlockReason={null} storage={memory.storage} permissionClient={permissions}
      remoteLogin={async () => remoteSession} apiFactory={() => api} now={fixedNow} />)
    await screen.findByLabelText("Backend URL")
    enterDesktopLogin(remoteSession.backendBaseUrl)
    expect(await screen.findByText("Authentication rejected")).toBeVisible()
    await waitFor(() => expect(memory.currentSession()).toBeNull())
    expect(memory.current()).toBeNull()
    expect(permissions.remove).toHaveBeenCalledOnce()
    expect(api.listMessages).not.toHaveBeenCalled()
  })

  it.each([savedProfile(), { ...savedRemoteProfile(), backendBaseUrl: "https://other.test" }])(
    "discards an unsupported saved connection before restoring credentials or account state", async (initial) => {
      desktopSafariFixture()
      const memory = memoryStorage(initial, remoteSession)
      const permissions = permissionMock()
      const apiFactory = vi.fn()
      render(<SidePanelApp connectionBlockReason={null} storage={memory.storage}
        permissionClient={permissions} apiFactory={apiFactory} now={fixedNow} />)
      expect(await screen.findByLabelText("Codexify password")).toBeVisible()
      expect(memory.current()).toBeNull()
      expect(memory.storage.loadRemoteSession).not.toHaveBeenCalled()
      expect(permissions.contains).not.toHaveBeenCalled()
      expect(apiFactory).not.toHaveBeenCalled()
    },
  )

  it("drops session custody, draft and transcript immediately when Safari withdraws the grant", async () => {
    const removed = desktopSafariFixture()
    const memory = memoryStorage(savedRemoteProfile(), remoteSession)
    const api = apiMock({ close: vi.fn() })
    render(<SidePanelApp connectionBlockReason={null} storage={memory.storage} permissionClient={permissionMock()}
      apiFactory={() => api} now={fixedNow} />)
    expect(await screen.findByText(userMessage.content)).toBeVisible()
    fireEvent.change(screen.getByLabelText("Message Guardian"), { target: { value: "Unsent fixture" } })
    act(() => removed.addListener.mock.calls[0][0]({ origins: ["https://codexify.test/*"] }))
    expect(await screen.findByText("Host access not granted")).toBeVisible()
    expect(memory.currentSession()).toBeNull()
    expect(screen.queryByText(userMessage.content)).not.toBeInTheDocument()
    expect(screen.queryByDisplayValue("Unsent fixture")).not.toBeInTheDocument()
    expect(api.close).toHaveBeenCalled()
    expect(api.cancelTask).not.toHaveBeenCalled()
  })

  it.each([true, false])("recovers an accepted attempt across dismissal and checks its exact persisted assistant link (%s)", async (linkedAssistantPresent) => {
    desktopSafariFixture()
    const memory = memoryStorage(savedRemoteProfile(), remoteSession)
    let pending: CompletionReceipt | null = null
    memory.storage.loadPendingReceipt = vi.fn(async () => pending)
    memory.storage.savePendingReceipt = vi.fn(async (_profile, saved) => { pending = saved })
    memory.storage.clearPendingReceipt = vi.fn(async () => { pending = null })
    let messages = [userMessage]
    let callbacks: TaskLifecycleCallbacks = {}
    let linkedId: string | null = null
    const stop = vi.fn()
    const api = apiMock({
      listMessages: vi.fn(async () => messages),
      getDurableAttemptOutcome: vi.fn(async () => linkedId ? { outcome: "completed" as const, messageId: linkedId } : null),
      subscribeToTask: vi.fn((_receipt, next) => { callbacks = next; return stop }),
    })
    const popup = <SidePanelApp connectionBlockReason={null} storage={memory.storage} permissionClient={permissionMock()}
      apiFactory={() => api} now={fixedNow} />
    const first = render(popup)
    expect(await screen.findByText(userMessage.content)).toBeVisible()
    fireEvent.change(screen.getByLabelText("Message Guardian"), { target: { value: "Fixture message" } })
    const send = screen.getByRole("button", { name: "Send message" })
    await waitFor(() => expect(send).toBeEnabled())
    fireEvent.click(send)
    expect(await screen.findByText("Completion accepted")).toBeVisible()
    first.unmount()
    expect(stop).toHaveBeenCalledOnce()
    expect(pending).toEqual(receipt)
    render(popup)
    await waitFor(() => expect(api.subscribeToTask).toHaveBeenCalledTimes(2))
    expect(api.getDurableAttemptOutcome).toHaveBeenCalledWith(receipt)
    messages = [userMessage, assistantMessage]
    linkedId = linkedAssistantPresent ? assistantMessage.id : "different-assistant"
    act(() => callbacks.onTerminal?.("completed", { type: "task.completed", state: "completed", data: {} }))
    expect(await screen.findByText(linkedAssistantPresent ? "Completed" : "Task state unavailable")).toBeVisible()
    expect(pending).toEqual(linkedAssistantPresent ? null : receipt)
    expect(api.persistUserMessage).toHaveBeenCalledOnce()
    expect(api.requestCompletion).toHaveBeenCalledOnce()
    expect(api.cancelTask).not.toHaveBeenCalled()
    expect(api.logout).not.toHaveBeenCalled()
  })
})

describe("Codexify Chrome side panel", () => {
  it("opens the Safari preview without reading a profile or asking for credentials or host access", () => {
    vi.stubEnv("MODE", "safari")
    const { storage } = memoryStorage(savedRemoteProfile(), remoteSession)
    const permissionClient = permissionMock()
    const apiFactory = vi.fn()
    const remoteLogin = vi.fn()
    render(<SidePanelApp {...{ storage, permissionClient, apiFactory, remoteLogin }} />)

    expect(screen.getByRole("heading", { name: "Safari popup preview" })).toBeVisible()
    expect(screen.getByText(/live connections in Safari require separate authorization/i)).toBeVisible()
    expect(screen.queryByLabelText(/backend URL|password|API key/i)).not.toBeInTheDocument()
    expect(storage.load).not.toHaveBeenCalled()
    expect(storage.loadRemoteSession).not.toHaveBeenCalled()
    expect(permissionClient.request).not.toHaveBeenCalled()
    expect(permissionClient.contains).not.toHaveBeenCalled()
    expect(apiFactory).not.toHaveBeenCalled()
    expect(remoteLogin).not.toHaveBeenCalled()
  })

  it("detaches popup observation on unmount and reopens the persisted conversation without replay", async () => {
    vi.stubEnv("MODE", "safari")
    const { storage } = memoryStorage(savedRemoteProfile(), remoteSession)
    const stopObservation = vi.fn()
    const close = vi.fn()
    let messages = [userMessage]
    const api = apiMock({
      close,
      listMessages: vi.fn(async () => messages),
      subscribeToTask: vi.fn(() => stopObservation),
    })
    // Fixture-only injected API. Production Safari always uses the dispatch guard.
    const popup = (
      <SidePanelApp
        connectionBlockReason={null}
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />
    )
    const first = render(popup)
    expect(await screen.findByText(userMessage.content)).toBeVisible()
    fireEvent.change(screen.getByLabelText("Message Guardian"), { target: { value: "Continue the review" } })
    fireEvent.click(screen.getByRole("button", { name: "Send message" }))
    expect(await screen.findByText("Completion accepted")).toBeVisible()
    first.unmount()

    expect(stopObservation).toHaveBeenCalledTimes(1)
    expect(close).toHaveBeenCalledTimes(1)
    expect(api.cancelTask).not.toHaveBeenCalled()
    expect(api.logout).not.toHaveBeenCalled()

    messages = [userMessage, assistantMessage]
    render(popup)
    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()
    expect(api.listMessages).toHaveBeenLastCalledWith(thread.id, undefined)
    expect(api.persistUserMessage).toHaveBeenCalledTimes(1)
    expect(api.requestCompletion).toHaveBeenCalledTimes(1)
    expect(api.subscribeToTask).toHaveBeenCalledTimes(1)
  })

  it("shows the disconnected connection form on first run", async () => {
    const { storage } = memoryStorage(null)

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => apiMock()}
        now={fixedNow}
      />,
    )

    expect(await screen.findByRole("heading", { name: "Connect your private runtime" })).toBeVisible()
    expect(screen.getByLabelText("Authentication API key")).toHaveAttribute("type", "password")
    expect(screen.getByRole("button", { name: "Remote session" })).toBeVisible()
    expect(screen.getByText(/never Chrome Sync/i)).toBeVisible()
  })

  it("requests the configured origin before verification and local profile storage", async () => {
    const memory = memoryStorage(null)
    const order: string[] = []
    const originalSave = memory.storage.save
    memory.storage.save = vi.fn(async (...args) => {
      order.push("save")
      await originalSave(...args)
    })
    const permissions = permissionMock()
    permissions.request.mockImplementation(async () => {
      order.push("permission")
      return true
    })
    const api = apiMock({
      verifyConnection: vi.fn(async () => {
        order.push("verify")
      }),
    })

    render(
      <SidePanelApp
        storage={memory.storage}
        permissionClient={permissions}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    fireEvent.change(await screen.findByLabelText("Backend URL"), {
      target: { value: "https://codexify.test:9443/" },
    })
    fireEvent.change(screen.getByLabelText("Authentication API key"), {
      target: { value: placeholderCredential() },
    })
    fireEvent.click(screen.getByRole("button", { name: "Save and connect" }))

    expect(await screen.findByText("Connected")).toBeVisible()
    expect(permissions.request).toHaveBeenCalledWith("https://codexify.test:9443/*")
    expect(order.slice(0, 3)).toEqual(["permission", "verify", "save"])
    expect(memory.current()?.apiKey).toBe(placeholderCredential())
    expect(screen.queryByDisplayValue(placeholderCredential())).not.toBeInTheDocument()
  })

  it("creates a remote session without storing the password or sending an API key profile", async () => {
    const memory = memoryStorage(null)
    const permissions = permissionMock()
    const remoteLogin = vi.fn(async () => remoteSession)
    const api = apiMock()
    const apiFactory = vi.fn(() => api)

    render(
      <SidePanelApp
        storage={memory.storage}
        permissionClient={permissions}
        apiFactory={apiFactory}
        remoteLogin={remoteLogin}
        now={fixedNow}
      />,
    )

    fireEvent.change(await screen.findByLabelText("Backend URL"), {
      target: { value: "https://codexify.test/" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Remote session" }))
    fireEvent.change(screen.getByLabelText("Codexify username"), {
      target: { value: remoteSession.userId },
    })
    fireEvent.change(screen.getByLabelText("Codexify password"), {
      target: { value: placeholderPassword() },
    })
    fireEvent.click(screen.getByRole("button", { name: "Sign in and connect" }))

    expect(await screen.findByText("Connected")).toBeVisible()
    expect(remoteLogin).toHaveBeenCalledWith("https://codexify.test", {
      username: remoteSession.userId,
      password: placeholderPassword(),
    }, expect.any(AbortSignal))
    expect(memory.current()).toMatchObject({
      authMode: "remote",
      apiKey: null,
      sessionUserId: remoteSession.userId,
    })
    expect(memory.currentSession()).toEqual(remoteSession)
    expect(apiFactory).toHaveBeenCalledWith(
      expect.objectContaining({ authMode: "remote", apiKey: null }),
      remoteSession,
    )
    expect(JSON.stringify(memory.current())).not.toContain(remoteSession.token)
    expect(JSON.stringify(memory.current())).not.toContain(placeholderPassword())
  })

  it("restores a remote chat shell from session-scoped storage", async () => {
    const { storage } = memoryStorage(savedRemoteProfile(), remoteSession)
    const api = apiMock()
    const apiFactory = vi.fn(() => api)

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={apiFactory}
        now={fixedNow}
      />,
    )

    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()
    expect(apiFactory).toHaveBeenCalledWith(
      expect.objectContaining({ authMode: "remote" }),
      remoteSession,
    )
  })

  it("returns a remote profile without a live token to the sign-in form", async () => {
    const memory = memoryStorage(savedRemoteProfile(), null)

    render(
      <SidePanelApp
        storage={memory.storage}
        permissionClient={permissionMock()}
        apiFactory={() => apiMock()}
        now={fixedNow}
      />,
    )

    expect(await screen.findByText("Remote sign-in required")).toBeVisible()
    expect(screen.getByLabelText("Backend URL")).toHaveValue("https://codexify.test")
    expect(screen.getByRole("button", { name: "Remote session" })).toHaveAttribute(
      "aria-pressed",
      "true",
    )
    expect(memory.storage.clearRemoteSession).toHaveBeenCalledTimes(1)
  })


  it("switches accounts on the same server without carrying chat, drafts, preferences or task callbacks", async () => {
    const { storage, current, currentSession } = memoryStorage(savedRemoteProfile(), remoteSession)
    const nextSession = { ...remoteSession, userId: "second-account", token: "fixture-second-session" }
    const nextThread = { ...thread, id: 13, title: "Second account thread" }
    let taskCallbacks: TaskLifecycleCallbacks | undefined
    const closeObservation = vi.fn()
    const firstApi = apiMock({
      close: vi.fn(),
      getUserProfile: vi.fn(async () => ({ accentToken: "violet", displayName: null })),
      listMessages: vi.fn(async () => [assistantMessage]),
      subscribeToTask: vi.fn((_receipt, callbacks) => {
        taskCallbacks = callbacks
        return closeObservation
      }),
    })
    const nextApi = apiMock({
      listThreads: vi.fn(async () => threadPage([nextThread])),
      listMessages: vi.fn(async () => [{
        ...assistantMessage, id: "new", threadId: nextThread.id, content: "Second account transcript",
      }]),
      getUserProfile: vi.fn(async () => ({ accentToken: "blue", displayName: "Second Account" })),
    })
    const apiFactory = vi.fn((profile: ConnectionProfile) =>
      profile.sessionUserId === nextSession.userId ? nextApi : firstApi,
    )

    render(<SidePanelApp storage={storage} permissionClient={permissionMock()}
      apiFactory={apiFactory} remoteLogin={vi.fn(async () => nextSession)} now={fixedNow} />)

    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()
    fireEvent.change(screen.getByLabelText("Message Guardian"), { target: { value: "first account message" } })
    fireEvent.click(screen.getByRole("button", { name: "Send message" }))
    await waitFor(() => expect(firstApi.subscribeToTask).toHaveBeenCalledOnce())
    fireEvent.change(screen.getByLabelText("Message Guardian"), { target: { value: "old unsent draft" } })

    fireEvent.click(openConnectionSettings().getByRole("button", { name: "Change account" }))
    expect(await screen.findByText("Remote sign-in required")).toBeVisible()
    expect(closeObservation).toHaveBeenCalledOnce()
    expect(firstApi.close).toHaveBeenCalledOnce()
    expect(firstApi.cancelTask).not.toHaveBeenCalled()
    expect(firstApi.logout).toHaveBeenCalledOnce()
    expect(screen.queryByText(/Persisted assistant reply/)).not.toBeInTheDocument()

    fireEvent.change(screen.getByLabelText("Codexify username"), { target: { value: nextSession.userId } })
    fireEvent.change(screen.getByLabelText("Codexify password"), { target: { value: placeholderPassword() } })
    fireEvent.click(screen.getByRole("button", { name: "Sign in and connect" }))
    expect(await screen.findByText("Second account transcript")).toBeVisible()
    expect(screen.getByLabelText("Message Guardian")).toHaveValue("")
    const settings = openConnectionSettings()
    expect(settings.getByRole("combobox", { name: "Workspace accent" })).toHaveValue("blue")
    expect(settings.getByText("Second Account")).toBeVisible()
    expect(within(screen.getByRole("banner")).queryByText("Second Account")).not.toBeInTheDocument()
    expect(screen.getAllByText("Guardian")).toHaveLength(2)
    fireEvent.click(settings.getByRole("button", { name: "Close connection settings" }))
    expect(nextApi.getThread).not.toHaveBeenCalled()
    expect(nextApi.persistUserMessage).not.toHaveBeenCalled()
    expect(current()?.selectedThreadId).toBe(nextThread.id)
    expect(currentSession()).toEqual(nextSession)

    await act(async () => {
      taskCallbacks?.onTerminal?.("completed", { type: "task.completed", state: "completed", data: {} })
      taskCallbacks?.onUnauthorized?.()
      taskCallbacks?.onConnectionLost?.()
    })
    expect(firstApi.listMessages).toHaveBeenCalledTimes(2)
    expect(screen.queryByTestId("task-state")).not.toBeInTheDocument()
    expect(currentSession()).toEqual(nextSession)
  })

  it("rejects a late persistence response without dispatching a completion or carrying a draft to another server", async () => {
    const { storage } = memoryStorage(savedProfile())
    let finishPersistence!: () => void
    const previousApi = apiMock({
      persistUserMessage: vi.fn(() => new Promise<void>((resolve) => { finishPersistence = resolve })),
    })
    const nextApi = apiMock({
      listMessages: vi.fn(async () => [{ ...assistantMessage, content: "Second server transcript" }]),
    })
    const nextEndpoint = "https://second-server.test"
    const apiFactory = vi.fn((profile: ConnectionProfile) =>
      profile.backendBaseUrl === nextEndpoint ? nextApi : previousApi,
    )
    render(<SidePanelApp storage={storage} permissionClient={permissionMock()} apiFactory={apiFactory} now={fixedNow} />)

    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()
    fireEvent.change(screen.getByLabelText("Message Guardian"), { target: { value: "Scoped draft" } })
    fireEvent.click(screen.getByRole("button", { name: "Send message" }))
    await waitFor(() => expect(previousApi.persistUserMessage).toHaveBeenCalledOnce())
    fireEvent.click(openConnectionSettings().getByRole("button", { name: "Change server" }))
    await waitFor(() => expect(screen.getByLabelText("Backend URL")).toBeEnabled())
    expect(screen.getByLabelText("Authentication API key")).toHaveValue("")
    fireEvent.change(screen.getByLabelText("Backend URL"), { target: { value: nextEndpoint } })
    fireEvent.change(screen.getByLabelText("Authentication API key"), { target: { value: "new-server-key" } })
    fireEvent.click(screen.getByRole("button", { name: "Save and connect" }))
    expect(await screen.findByText("Second server transcript")).toBeVisible()

    await act(async () => finishPersistence())
    expect(previousApi.requestCompletion).not.toHaveBeenCalled()
    expect(nextApi.persistUserMessage).not.toHaveBeenCalled()
    expect(nextApi.requestCompletion).not.toHaveBeenCalled()
    expect(screen.getByLabelText("Message Guardian")).toHaveValue("")
    expect(screen.queryByText(/Persisted assistant reply/)).not.toBeInTheDocument()
  })

  it("discards a late transcript, project list and accent from a different account with the same thread ID", async () => {
    const { storage } = memoryStorage(savedRemoteProfile(), remoteSession)
    const nextSession = { ...remoteSession, userId: "other-account", token: "fixture-other-session" }
    let returnTranscript!: (value: CodexifyMessage[]) => void
    let returnProjects!: (value: Awaited<ReturnType<CodexifyExtensionApi["listProjects"]>>) => void
    let returnPresentation!: (value: CodexifyProfilePresentation) => void
    const previousApi = apiMock({
      listMessages: vi.fn(() => new Promise((resolve) => { returnTranscript = resolve })),
      listProjects: vi.fn(() => new Promise((resolve) => { returnProjects = resolve })),
      getUserProfile: vi.fn(() => new Promise((resolve) => { returnPresentation = resolve })),
    })
    const nextApi = apiMock({
      listMessages: vi.fn(async () => [{ ...assistantMessage, content: "Current account transcript" }]),
    })
    const apiFactory = vi.fn((profile: ConnectionProfile) =>
      profile.sessionUserId === nextSession.userId ? nextApi : previousApi,
    )
    render(<SidePanelApp storage={storage} permissionClient={permissionMock()} apiFactory={apiFactory}
      remoteLogin={vi.fn(async () => nextSession)} now={fixedNow} />)

    await waitFor(() => expect(previousApi.listMessages).toHaveBeenCalledOnce())
    fireEvent.click(openConnectionSettings().getByRole("button", { name: "Change account" }))
    await waitFor(() => expect(screen.getByLabelText("Codexify username")).toBeEnabled())
    fireEvent.change(screen.getByLabelText("Codexify username"), { target: { value: nextSession.userId } })
    fireEvent.change(screen.getByLabelText("Codexify password"), { target: { value: placeholderPassword() } })
    fireEvent.click(screen.getByRole("button", { name: "Sign in and connect" }))
    expect(await screen.findByText("Current account transcript")).toBeVisible()

    await act(async () => {
      returnTranscript([assistantMessage])
      returnProjects([{ id: 47, name: "Prior account project", icon: null }])
      returnPresentation({ accentToken: "violet", displayName: "Prior Account" })
    })
    expect(screen.queryByText(/Persisted assistant reply/)).not.toBeInTheDocument()
    const settings = openConnectionSettings()
    expect(settings.getByRole("combobox", { name: "Workspace accent" })).toHaveValue("default")
    expect(settings.queryByText("Prior Account")).not.toBeInTheDocument()
    fireEvent.click(settings.getByRole("button", { name: "Close connection settings" }))
    fireEvent.click(screen.getByRole("button", { name: /Existing thread/ }))
    expect(screen.queryByText("Prior account project")).not.toBeInTheDocument()
  })

  it("detaches a sibling panel when shared storage signals a different activation", async () => {
    const { storage } = memoryStorage(savedProfile())
    let invalidate!: (connectionId: string) => void
    storage.watchInvalidation = vi.fn((listener) => {
      invalidate = listener
      return () => undefined
    })
    const previousApi = apiMock({ close: vi.fn() })
    const nextApi = apiMock({
      listMessages: vi.fn(async () => [{ ...assistantMessage, content: "New activation transcript" }]),
    })
    const nextProfile = { ...savedProfile(), connectionId: "new-window-activation", backendBaseUrl: "https://other.test" }
    const apiFactory = vi.fn((profile: ConnectionProfile) =>
      profile.connectionId === nextProfile.connectionId ? nextApi : previousApi,
    )
    render(<SidePanelApp storage={storage} permissionClient={permissionMock()} apiFactory={apiFactory} now={fixedNow} />)
    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()
    fireEvent.change(screen.getByLabelText("Message Guardian"), { target: { value: "Old window draft" } })

    await act(async () => {
      await storage.save(nextProfile, null, savedProfile().connectionId)
      invalidate(savedProfile().connectionId)
    })
    expect(await screen.findByText("New activation transcript")).toBeVisible()
    expect(previousApi.close).toHaveBeenCalledOnce()
    expect(screen.getByLabelText("Message Guardian")).toHaveValue("")
  })

  it("keeps an unreachable private server failed without fallback", async () => {
    const privateEndpoint = "https://private-node.tailnet.ts.net"
    const { storage } = memoryStorage(null)
    const permissions = permissionMock()
    const api = apiMock({
      verifyConnection: vi.fn(async () => { throw new CodexifyApiError("unreachable", "fixture offline") }),
    })
    const apiFactory = vi.fn(() => api)
    render(<SidePanelApp storage={storage} permissionClient={permissions} apiFactory={apiFactory} now={fixedNow} />)
    fireEvent.change(await screen.findByLabelText("Backend URL"), { target: { value: privateEndpoint } })
    fireEvent.change(screen.getByLabelText("Authentication API key"), { target: { value: placeholderCredential() } })
    fireEvent.click(screen.getByRole("button", { name: "Save and connect" }))
    expect(await screen.findByText("Runtime unreachable")).toBeVisible()
    expect(screen.getByLabelText("Backend URL")).toHaveValue(privateEndpoint)
    expect(apiFactory).toHaveBeenCalledTimes(1)
    expect(apiFactory).toHaveBeenCalledWith(expect.objectContaining({ backendBaseUrl: privateEndpoint }), null)
    expect(storage.save).not.toHaveBeenCalled()
    expect(api.listMessages).not.toHaveBeenCalled()
  })

  it("dispatches nothing when a saved server's permission is missing and the user declines it", async () => {
    const { storage } = memoryStorage(savedProfile())
    const permissions = permissionMock()
    permissions.contains.mockResolvedValue(false)
    permissions.request.mockResolvedValue(false)
    const apiFactory = vi.fn(() => apiMock())
    render(<SidePanelApp storage={storage} permissionClient={permissions} apiFactory={apiFactory} now={fixedNow} />)
    expect((await screen.findAllByText("Host access not granted")).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole("button", { name: "Retry" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "Retry" })).toBeEnabled())
    expect(permissions.request).toHaveBeenCalledWith(buildOriginPermissionPattern(savedProfile().backendBaseUrl))
    expect(apiFactory).not.toHaveBeenCalled()
  })

  it("requires new authorization for a stored expired remote session before any API dispatch", async () => {
    const expiredSession = { ...remoteSession, expiresAt: 1 }
    const previous = { ...savedRemoteProfile(), sessionExpiresAt: expiredSession.expiresAt }
    const { storage, currentSession } = memoryStorage(previous, expiredSession)
    const apiFactory = vi.fn(() => apiMock())
    render(<SidePanelApp storage={storage} permissionClient={permissionMock()} apiFactory={apiFactory} now={fixedNow} />)
    expect(await screen.findByText("Remote sign-in required")).toBeVisible()
    expect(currentSession()).toBeNull()
    expect(apiFactory).not.toHaveBeenCalled()
  })
  it("restores a connected chat shell and persisted messages", async () => {
    const { storage } = memoryStorage(savedProfile())
    const api = apiMock()

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()
    expect(screen.getByText("Connected")).toBeVisible()
    expect(screen.getByRole("button", { name: /Existing thread/ })).toBeVisible()
    expect(screen.queryByDisplayValue(placeholderCredential())).not.toBeInTheDocument()
    expect(api.verifyConnection).toHaveBeenCalledTimes(1)

    // Assistant messages render through MarkdownMessage.
    expect(document.querySelector(".codexify-markdown")).toBeTruthy()
    // Bold markdown is rendered as <strong>.
    expect(document.querySelector(".codexify-markdown strong")).toBeTruthy()
    // Inline code is rendered as <code>.
    expect(document.querySelector(".codexify-markdown code")).toBeTruthy()

    // User messages remain literal — no codexify-markdown wrapper.
    const userArticle = document.querySelector('[data-message-id="message-user"]')
    expect(userArticle).toBeTruthy()
    expect(userArticle!.querySelector(".codexify-markdown")).toBeNull()
    expect(userArticle!.querySelector("p")).toBeTruthy()
    expect(userArticle!.textContent).toContain("Persisted user message")
  })

  it("observes project-scoped thread context and creates a New Chat in the explicit project lens", async () => {
    const { storage } = memoryStorage(savedProfile())
    const scopedThread: CodexifyThread = {
      ...thread,
      projectId: 12,
      projectName: "Project Atlas",
      originSystem: "openai",
      providerOverride: "override-provider",
      modelOverride: "override-model",
      threadConfig: {
        providerId: "canonical-provider",
        modelId: "canonical-model",
        inferenceMode: "deep",
        retrievalSource: "personal_knowledge",
        personaId: "persona-atlas",
      },
    }
    const projectThread: CodexifyThread = {
      ...scopedThread,
      id: 12,
      title: "Project-scoped conversation",
    }
    const api = apiMock({
      listProjects: vi.fn(async () => [{ id: 12, name: "Project Atlas", icon: "atlas" }]),
      listThreads: vi.fn(async (query) => query?.projectId === 12
        ? threadPage([projectThread], 1)
        : threadPage([scopedThread], 1)),
      createThread: vi.fn(async () => projectThread),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    fireEvent.click(await screen.findByRole("button", { name: /Existing thread/ }))
    const drawer = within(screen.getByRole("dialog", { name: "Threads" }))
    fireEvent.click(drawer.getByRole("button", { name: "Thread details" }))
    expect(within(screen.getByLabelText("Selected thread context")).getByText("Project Atlas")).toBeVisible()
    expect(within(screen.getByLabelText("Selected thread context")).getByText("Openai")).toBeVisible()
    expect(screen.getByText("canonical-provider")).toBeVisible()
    expect(screen.getByText("canonical-model")).toBeVisible()
    expect(screen.queryByText("override-provider")).not.toBeInTheDocument()

    const projectScope = drawer.getByRole("button", { name: "Project: All projects" })
    fireEvent.click(projectScope)
    const projects = within(drawer.getByRole("group", { name: "Project scope" }))
    expect(projects.getByRole("button", { name: "All projects" })).toHaveAttribute("aria-pressed", "true")
    fireEvent.click(projects.getByRole("button", { name: "Project Atlas" }))
    expect(projectScope).toHaveAccessibleName("Project: Project Atlas")
    expect(projectScope).toHaveFocus()
    expect(drawer.queryByRole("group", { name: "Project scope" })).not.toBeInTheDocument()

    await waitFor(() => {
      expect(api.listThreads).toHaveBeenLastCalledWith({
        limit: 50,
        offset: 0,
        projectId: 12,
      })
    })

    fireEvent.click(drawer.getByRole("button", { name: "New Chat" }))
    await waitFor(() => {
      expect(api.createThread).toHaveBeenCalledWith("New Chat", 12)
    })
  })

  it("uses only the canonical provenance lens when the origin scope changes", async () => {
    const { storage } = memoryStorage(savedProfile())
    const importedThread: CodexifyThread = {
      ...thread,
      id: 22,
      title: "Imported conversation",
      originSystem: "anthropic",
    }
    const api = apiMock({
      listThreads: vi.fn(async (query) => query?.originSystem === "anthropic"
        ? threadPage([importedThread], 1)
        : threadPage([thread], 1)),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    fireEvent.click(await screen.findByRole("button", { name: /Existing thread/ }))
    const originFilter = screen.getByRole("button", { name: "Filter by origin" })
    fireEvent.click(originFilter)
    const origins = within(screen.getByRole("group", { name: "Conversation origin" }))
    fireEvent.click(origins.getByRole("button", { name: "Anthropic" }))
    expect(originFilter).toHaveAccessibleName("Filter by origin: Anthropic")
    expect(originFilter).toHaveFocus()

    await waitFor(() => {
      expect(api.listThreads).toHaveBeenLastCalledWith({
        limit: 50,
        offset: 0,
        originSystem: "anthropic",
      })
    })
    expect(await screen.findByRole("button", { name: /Imported conversation/ })).toBeVisible()
  })

  it("loads later pages without duplicates and retains selected-thread truth across a scope reset", async () => {
    const { storage } = memoryStorage(savedProfile())
    const secondThread: CodexifyThread = { ...thread, id: 8, title: "Second page seed" }
    const laterThread: CodexifyThread = { ...thread, id: 9, title: "Later conversation" }
    const projectThread: CodexifyThread = { ...thread, id: 12, title: "Project result", projectId: 12 }
    const api = apiMock({
      listProjects: vi.fn(async () => [{ id: 12, name: "Project Atlas", icon: null }]),
      listThreads: vi.fn(async (query) => {
        if (query?.projectId === 12) return threadPage([projectThread], 1)
        if (query?.offset === 50) return threadPage([thread, laterThread], 52)
        return threadPage([thread, secondThread], 50, true)
      }),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    fireEvent.click(await screen.findByRole("button", { name: /Existing thread/ }))
    fireEvent.click(screen.getByRole("button", { name: "Load more" }))
    const drawer = within(screen.getByRole("dialog", { name: "Threads" }))
    expect(await drawer.findByRole("button", { name: /Later conversation/ })).toBeVisible()
    const selected = drawer.getByRole("button", { name: /Existing thread/ })
    expect(selected).toHaveAttribute("aria-current", "true")
    expect(within(selected).getByText("Unfiled")).toBeVisible()
    expect(drawer.getAllByRole("button", { name: /Existing thread/ })).toHaveLength(1)
    expect(api.listThreads).toHaveBeenLastCalledWith({ limit: 50, offset: 50 })
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument()

    fireEvent.click(drawer.getByRole("button", { name: "Project: All projects" }))
    fireEvent.click(within(drawer.getByRole("group", { name: "Project scope" }))
      .getByRole("button", { name: "Project Atlas" }))
    await waitFor(() => {
      expect(api.listThreads).toHaveBeenLastCalledWith({
        limit: 50,
        offset: 0,
        projectId: 12,
      })
    })
    expect(within(screen.getByRole("banner")).getByRole("button", { name: /Existing thread/ })).toBeVisible()
    fireEvent.click(drawer.getByRole("button", { name: "Thread details" }))
    expect(screen.getByLabelText("Selected thread context")).toBeVisible()
  })

  it("focuses the active drawer disclosure and lets Escape close it before the drawer", async () => {
    const { storage } = memoryStorage(savedProfile())
    const api = apiMock()
    render(<SidePanelApp storage={storage} permissionClient={permissionMock()} apiFactory={() => api} now={fixedNow} />)

    fireEvent.click(await screen.findByRole("button", { name: /Existing thread/ }))
    const dialog = screen.getByRole("dialog", { name: "Threads" })
    const drawer = within(dialog)
    expect(drawer.getByRole("button", { name: "Close threads" })).toHaveFocus()
    expect(drawer.queryByLabelText("Selected thread context")).not.toBeInTheDocument()
    const projectScope = drawer.getByRole("button", { name: "Project: All projects" })
    fireEvent.click(projectScope)
    expect(drawer.getByRole("button", { name: "All projects", exact: true })).toHaveFocus()

    fireEvent(dialog, new Event("cancel", { cancelable: true }))
    expect(drawer.queryByRole("group", { name: "Project scope" })).not.toBeInTheDocument()
    expect(projectScope).toHaveFocus()
    expect(dialog).toBeVisible()

    const details = drawer.getByRole("button", { name: "Thread details" })
    fireEvent.click(details)
    expect(drawer.getByRole("region", { name: "Thread details" })).toHaveFocus()
    fireEvent(dialog, new Event("cancel", { cancelable: true }))
    expect(details).toHaveFocus()
    expect(drawer.queryByLabelText("Selected thread context")).not.toBeInTheDocument()
    fireEvent(dialog, new Event("cancel", { cancelable: true }))
    expect(dialog).not.toBeInTheDocument()
  })

  it("renders an honest unspecified provider and model when selected configuration is absent", async () => {
    const { storage } = memoryStorage(savedProfile())
    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => apiMock()}
        now={fixedNow}
      />,
    )

    fireEvent.click(await screen.findByRole("button", { name: /Existing thread/ }))
    fireEvent.click(screen.getByRole("button", { name: "Thread details" }))
    expect(screen.getByLabelText("Selected thread context")).toBeVisible()
    expect(screen.getAllByText("Unspecified")).toHaveLength(2)
  })

  it("projects the selected thread's Guardian approval above the composer", async () => {
    const { storage } = memoryStorage(savedProfile())
    const api = apiMock({
      listAgentRuns: vi.fn(async () => [{
        run_id: "run_7",
        runtime_target: "guardian",
        status: "awaiting_approval",
        thread_id: 7,
        worktree_id: "worktree_7",
        worktree_path: "/private/worktree-7",
      }]),
      listPendingApprovals: vi.fn(async () => [{
        id: 17,
        operation: "evaluate",
        request_reason: "Guarded action for thread_id:7 run_7",
        status: "PENDING",
        target: "browser action",
      }]),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    const card = await screen.findByTestId("side-panel-intervention")
    const composer = screen.getByLabelText("Message Guardian")
    expect(screen.getByText("Guardian needs your approval")).toBeVisible()
    expect(screen.queryByText("Run: run_7")).not.toBeInTheDocument()
    expect(
      card.compareDocumentPosition(composer) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()

    fireEvent.click(screen.getByRole("button", { name: "Inspect context" }))
    expect(screen.getByText("Run: run_7")).toBeVisible()
  })

  it("submits one exact approval decision and refreshes Guardian truth", async () => {
    const { storage } = memoryStorage(savedProfile())
    const listPendingApprovals = vi
      .fn<CodexifyExtensionApi["listPendingApprovals"]>()
      .mockResolvedValueOnce([{
        id: 17,
        operation: "evaluate",
        request_reason: "thread_id:7 run_7",
        status: "PENDING",
        target: "browser action",
      }])
      .mockResolvedValue([])
    const api = apiMock({
      listAgentRuns: vi.fn(async () => [{
        run_id: "run_7",
        runtime_target: null,
        status: "awaiting_approval",
        thread_id: 7,
        worktree_id: null,
        worktree_path: null,
      }]),
      listPendingApprovals,
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    const approve = await screen.findByRole("button", {
      name: "Approve Guardian request",
    })
    fireEvent.click(approve)
    fireEvent.click(approve)

    expect(await screen.findByText("Approved.")).toBeVisible()
    expect(api.approveBrowserApproval).toHaveBeenCalledTimes(1)
    expect(api.approveBrowserApproval).toHaveBeenCalledWith(
      17,
      "Approved from thread 7 side panel.",
    )
    expect(listPendingApprovals).toHaveBeenCalledTimes(2)
    expect(
      screen.queryByRole("button", { name: "Approve Guardian request" }),
    ).not.toBeInTheDocument()
  })

  it("submits one exact denial and never treats composer Enter as approval", async () => {
    const { storage } = memoryStorage(savedProfile())
    const api = apiMock({
      listAgentRuns: vi.fn(async () => [{
        run_id: "run_7",
        runtime_target: null,
        status: "awaiting_approval",
        thread_id: 7,
        worktree_id: null,
        worktree_path: null,
      }]),
      listPendingApprovals: vi.fn(async () => [{
        id: 23,
        operation: "evaluate",
        request_reason: "thread_id:7 run_7",
        status: "PENDING",
        target: null,
      }]),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    const composer = await screen.findByLabelText("Message Guardian")
    fireEvent.change(composer, { target: { value: "Do something else" } })
    fireEvent.keyDown(composer, { key: "Enter" })
    expect(api.approveBrowserApproval).not.toHaveBeenCalled()

    fireEvent.click(
      await screen.findByRole("button", { name: "Deny Guardian request" }),
    )
    await waitFor(() => {
      expect(api.denyBrowserApproval).toHaveBeenCalledTimes(1)
    })
    expect(api.denyBrowserApproval).toHaveBeenCalledWith(
      23,
      "Denied from thread 7 side panel.",
    )
  })

  it("removes stale intervention state when the selected thread changes", async () => {
    const { storage } = memoryStorage(savedProfile())
    const secondThread: CodexifyThread = {
      ...thread,
      id: 8,
      title: "Second thread",
    }
    const api = apiMock({
      listThreads: vi.fn(async () => ({
        threads: [thread, secondThread],
        nextOffset: 2,
        hasMore: false,
      })),
      listAgentRuns: vi.fn(async (threadId) => threadId === 7 ? [{
        run_id: "run_7",
        runtime_target: null,
        status: "awaiting_approval",
        thread_id: 7,
        worktree_id: null,
        worktree_path: null,
      }] : []),
      listPendingApprovals: vi.fn(async () => [{
        id: 17,
        operation: "evaluate",
        request_reason: "thread_id:7 run_7",
        status: "PENDING",
        target: null,
      }]),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    expect(await screen.findByTestId("side-panel-intervention")).toBeVisible()
    fireEvent.click(screen.getByRole("button", { name: /Existing thread/ }))
    fireEvent.click(screen.getByRole("button", { name: /Second thread/ }))

    await waitFor(() => {
      expect(screen.queryByTestId("side-panel-intervention")).not.toBeInTheDocument()
    })
    expect(api.listAgentRuns).toHaveBeenCalledWith(8)
  })

  it("renders assistant messages as Markdown and keeps user messages literal", async () => {
    const { storage } = memoryStorage(savedProfile())
    const mdAssistant: CodexifyMessage = {
      ...assistantMessage,
      content: "**Bold** and *italic* assistant reply.",
    }
    const api = apiMock({
      listMessages: vi.fn(async () => [userMessage, mdAssistant]),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    expect(await screen.findByText(/Bold/)).toBeVisible()

    // Assistant article has the codexify-markdown container.
    const assistantArticle = document.querySelector('[data-message-id="message-assistant"]')
    expect(assistantArticle!.querySelector(".codexify-markdown")).toBeTruthy()
    expect(assistantArticle!.querySelector("strong")).toHaveTextContent("Bold")
    expect(assistantArticle!.querySelector("em")).toHaveTextContent("italic")

    // User article has a plain <p>, not the Markdown renderer.
    const userArticle = document.querySelector('[data-message-id="message-user"]')
    expect(userArticle!.querySelector(".codexify-markdown")).toBeNull()
    expect(userArticle!.querySelector("p")).toBeTruthy()
  })

  it("keeps multiline input and IME confirmation separate from keyboard submission", async () => {
    const { storage } = memoryStorage(savedProfile())
    const api = apiMock()
    render(<SidePanelApp storage={storage} permissionClient={permissionMock()} apiFactory={() => api} now={fixedNow} />)

    const composer = await screen.findByRole("textbox", { name: "Message Guardian" })
    await waitFor(() => expect(composer).toBeEnabled())
    fireEvent.change(composer, { target: { value: "First line\nSecond line" } })
    expect(fireEvent.keyDown(composer, { key: "Enter", shiftKey: true })).toBe(true)
    expect(fireEvent.keyDown(composer, { key: "Enter", isComposing: true })).toBe(true)
    expect(api.persistUserMessage).not.toHaveBeenCalled()

    fireEvent.keyDown(composer, { key: "Enter" })
    await waitFor(() => {
      expect(api.persistUserMessage).toHaveBeenCalledExactlyOnceWith(7, "First line\nSecond line")
    })
  })

  it("rejects an empty composer submission without calling the backend", async () => {
    const { storage } = memoryStorage(savedProfile())
    const api = apiMock()

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    const composer = await screen.findByLabelText("Message Guardian")
    fireEvent.change(composer, { target: { value: "   " } })
    fireEvent.submit(composer.closest("form") as HTMLFormElement)

    expect(api.persistUserMessage).not.toHaveBeenCalled()
    expect(api.requestCompletion).not.toHaveBeenCalled()
  })

  it("keeps completion acceptance distinct from terminal completion", async () => {
    const { storage } = memoryStorage(savedProfile())
    let callbacks: TaskLifecycleCallbacks | null = null
    const listMessages = vi
      .fn<CodexifyExtensionApi["listMessages"]>()
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([userMessage])
      .mockResolvedValueOnce([userMessage, assistantMessage])
    const api = apiMock({
      listMessages,
      subscribeToTask: vi.fn((_taskId, nextCallbacks) => {
        callbacks = nextCallbacks
        return () => undefined
      }),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    const composer = await screen.findByLabelText("Message Guardian")
    fireEvent.change(composer, { target: { value: "Run one private completion" } })
    fireEvent.submit(composer.closest("form") as HTMLFormElement)

    expect(await screen.findByText("Completion accepted")).toBeVisible()
    expect(screen.queryByText("Completed")).not.toBeInTheDocument()
    expect(api.persistUserMessage).toHaveBeenCalledWith(7, "Run one private completion")
    expect(api.requestCompletion).toHaveBeenCalledWith(7)

    await act(async () => {
      callbacks?.onTerminal?.("completed", {
        type: "task.completed",
        state: "completed",
        data: { task_id: receipt.taskId },
      })
    })

    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()
    expect(screen.getByText("Completed")).toBeVisible()

    // After terminal completion, the assistant message still uses the Markdown renderer.
    expect(document.querySelector(".codexify-markdown")).toBeTruthy()
  })

  it("refreshes intervention visibility from active task lifecycle evidence", async () => {
    const { storage } = memoryStorage(savedProfile())
    let callbacks: TaskLifecycleCallbacks | null = null
    const listAgentRuns = vi
      .fn<CodexifyExtensionApi["listAgentRuns"]>()
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([])
      .mockResolvedValue([{
        run_id: "run_lifecycle",
        runtime_target: null,
        status: "awaiting_approval",
        thread_id: 7,
        worktree_id: null,
        worktree_path: null,
      }])
    const api = apiMock({
      listAgentRuns,
      listPendingApprovals: vi.fn(async () => [{
        id: 41,
        operation: "evaluate",
        request_reason: "thread_id:7 run_lifecycle",
        status: "PENDING",
        target: null,
      }]),
      subscribeToTask: vi.fn((_receipt, nextCallbacks) => {
        callbacks = nextCallbacks
        return () => undefined
      }),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    const composer = await screen.findByLabelText("Message Guardian")
    fireEvent.change(composer, { target: { value: "Run guarded work" } })
    fireEvent.submit(composer.closest("form") as HTMLFormElement)
    expect(await screen.findByText("Completion accepted")).toBeVisible()
    expect(screen.queryByTestId("side-panel-intervention")).not.toBeInTheDocument()

    await act(async () => {
      callbacks?.onEvent?.({
        type: "task.running",
        state: "running",
        data: { task_id: receipt.taskId },
      })
    })

    expect(await screen.findByTestId("side-panel-intervention")).toBeVisible()
    expect(listAgentRuns).toHaveBeenCalledTimes(3)
    expect(api.requestCompletion).toHaveBeenCalledTimes(1)
  })

  it("requests cancellation and waits for terminal cancelled evidence", async () => {
    const { storage } = memoryStorage(savedProfile())
    let callbacks: TaskLifecycleCallbacks | null = null
    const api = apiMock({
      subscribeToTask: vi.fn((_receipt, nextCallbacks) => {
        callbacks = nextCallbacks
        return () => undefined
      }),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    const composer = await screen.findByLabelText("Message Guardian")
    fireEvent.change(composer, { target: { value: "Cancel this private completion" } })
    fireEvent.submit(composer.closest("form") as HTMLFormElement)

    expect(await screen.findByText("Completion accepted")).toBeVisible()
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }))

    expect(await screen.findByText("Cancellation requested")).toBeVisible()
    expect(api.cancelTask).toHaveBeenCalledWith(receipt.taskId)
    expect(screen.queryByText("Cancelled")).not.toBeInTheDocument()

    await act(async () => {
      callbacks?.onTerminal?.("cancelled", {
        type: "task.cancelled",
        state: "cancelled",
        data: {
          task_id: receipt.taskId,
          request_id: receipt.requestId,
          turn_id: receipt.turnId,
        },
      })
    })

    expect(await screen.findByText("Cancelled")).toBeVisible()
  })

  it("disconnects by clearing the stored credential and granted origin", async () => {
    const memory = memoryStorage(savedProfile())
    const permissions = permissionMock()

    render(
      <SidePanelApp
        storage={memory.storage}
        permissionClient={permissions}
        apiFactory={() => apiMock()}
        now={fixedNow}
      />,
    )

    await screen.findByRole("button", { name: /Existing thread/ })
    fireEvent.click(openConnectionSettings().getByRole("button", { name: "Disconnect" }))

    expect(await screen.findByRole("heading", { name: "Connect your private runtime" })).toBeVisible()
    expect(memory.storage.clear).toHaveBeenCalledTimes(1)
    expect(memory.current()).toBeNull()
    expect(permissions.remove).toHaveBeenCalledWith(
      buildOriginPermissionPattern("http://127.0.0.1:8888"),
    )
  })

  it("revokes and clears a remote session on disconnect", async () => {
    const memory = memoryStorage(savedRemoteProfile(), remoteSession)
    const permissions = permissionMock()
    const api = apiMock()

    render(
      <SidePanelApp
        storage={memory.storage}
        permissionClient={permissions}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    await screen.findByRole("button", { name: /Existing thread/ })
    fireEvent.click(openConnectionSettings().getByRole("button", { name: "Disconnect" }))

    expect(await screen.findByRole("heading", { name: "Connect your private runtime" })).toBeVisible()
    expect(api.logout).toHaveBeenCalledTimes(1)
    expect(memory.current()).toBeNull()
    expect(memory.currentSession()).toBeNull()
  })

  // ── accent colour tests ────────────────────────────────────────────

  it("hydrates the default accent from the backend profile after connection", async () => {
    const { storage } = memoryStorage(savedProfile())
    const api = apiMock({ getUserProfile: vi.fn(async () => ({ accentToken: "default", displayName: null })) })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()
    expect(api.getUserProfile).toHaveBeenCalledTimes(1)

    expect(document.documentElement.style.getPropertyValue("--user-accent-focus")).toBe("")
  })

  it("hydrates a non-default workspace accent while keeping messages in their role styles", async () => {
    const { storage } = memoryStorage(savedProfile())
    const api = apiMock({ getUserProfile: vi.fn(async () => ({ accentToken: "violet", displayName: null })) })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()

    expect(document.documentElement.style.getPropertyValue("--user-accent-focus"))
      .toBe(USER_ACCENT_CSS_VARS.violet["--user-accent-focus"])
    expect(document.querySelector('[data-message-id="message-user"]'))
      .toHaveClass("message", "message--user", { exact: true })
    expect(document.querySelector('[data-message-id="message-assistant"]'))
      .toHaveClass("message", "message--assistant", { exact: true })
  })

  it("falls back to default accent when profile read fails", async () => {
    const { storage } = memoryStorage(savedProfile())
    const api = apiMock({
      getUserProfile: vi.fn(async () => { throw new Error("unreachable") }),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    // Chat still works — profile failure is non-fatal.
    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()
    expect(api.getUserProfile).toHaveBeenCalledTimes(1)

    expect(document.documentElement.style.getPropertyValue("--user-accent-focus")).toBe("")
  })

  it("shows the accent selector and can change the accent", async () => {
    const { storage } = memoryStorage(savedProfile())
    const api = apiMock()

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    // Wait for the connected shell.
    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()

    const settings = openConnectionSettings()
    const accent = settings.getByRole("combobox", { name: "Workspace accent" })
    expect(accent).toHaveValue("default")
    expect(settings.getByRole("option", { name: "Violet" })).toBeInTheDocument()
    expect(settings.getByRole("option", { name: "Amber" })).toBeInTheDocument()
    fireEvent.change(accent, { target: { value: "violet" } })

    // The API should have been called to persist the choice.
    await waitFor(() => {
      expect(api.updateAccentColor).toHaveBeenCalledWith("violet")
    })
  })

  it("rolls back accent on save failure", async () => {
    const { storage } = memoryStorage(savedProfile())
    const api = apiMock({
      getUserProfile: vi.fn(async () => ({ accentToken: "default", displayName: null })),
      updateAccentColor: vi.fn(async () => { throw new Error("unreachable") }),
    })

    render(
      <SidePanelApp
        storage={storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()

    const accent = openConnectionSettings().getByRole("combobox", { name: "Workspace accent" })
    fireEvent.change(accent, { target: { value: "rose" } })

    // Save error should appear.
    expect(await screen.findByText(/Accent not saved/)).toBeVisible()

    expect(accent).toHaveValue("default")
    expect(document.documentElement.style.getPropertyValue("--user-accent-focus")).toBe("")
  })

  it("does not persist the accent to Chrome storage", async () => {
    const memory = memoryStorage(savedProfile())
    const api = apiMock({
      getUserProfile: vi.fn(async () => ({ accentToken: "violet", displayName: null })),
    })

    render(
      <SidePanelApp
        storage={memory.storage}
        permissionClient={permissionMock()}
        apiFactory={() => api}
        now={fixedNow}
      />,
    )

    expect(await screen.findByText(/Persisted assistant reply/)).toBeVisible()

    // After hydration, the saved profile should still contain the same fields.
    const saved = memory.current()
    expect(saved).toBeTruthy()
    // The stored profile never gains an accent_color or accent field.
    const savedJson = JSON.stringify(saved)
    expect(savedJson).not.toContain("accent")

    expect(memory.storage.save).not.toHaveBeenCalled()
    expect(memory.storage.updateLastVerifiedAt).toHaveBeenCalledWith(fixedTimestamp, "local-profile-id")
  })
})
