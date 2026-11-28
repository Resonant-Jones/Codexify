import { createServer } from "node:http"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { ACCOUNT_AUTH_FAILURE_CODES, ACCOUNT_AUTH_FAILURE_HEADER } from "../../../src/contracts/runtimeTokens"
import { CONNECTION_PROFILE_STORAGE_KEY, CONNECTION_SESSION_STORAGE_KEY } from "../chromeStorage"
import {
  createConnectionProfile,
  createRemoteConnectionProfile,
  type RemoteSessionCredential,
} from "../connectionProfile"
import {
  createCodexifyExtensionApi,
  isTaskLifecycleEventCorrelated,
  loginRemoteSession,
  type CompletionReceipt,
  type TaskLifecycleEvent,
} from "../codexifyExtensionApi"

const fixedTimestamp = "2026-07-21T12:00:00.000Z"
const localCredential = (): string => ["unit", "local", "credential"].join("-")
const remotePassword = (): string => ["unit", "remote", "password"].join("-")
const remoteSession: RemoteSessionCredential = {
  backendBaseUrl: "https://codexify.test",
  token: ["unit", "remote", "session"].join("-"),
  userId: "remote-user",
  expiresAt: 1_900_000_000,
}

beforeEach(() => {
  vi.stubGlobal("chrome", { permissions: { contains: vi.fn(async () => true) } })
})

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe("private desktop Safari dispatch", () => {
  const endpoint = "https://guardian.test:8443"
  const credentials = { username: remoteSession.userId, password: remotePassword() }

  function fixture() {
    vi.stubEnv("MODE", "safari-desktop")
    vi.stubEnv("VITE_SAFARI_PRIVATE_ORIGIN", endpoint)
    const credential = { ...remoteSession, backendBaseUrl: endpoint }
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: endpoint,
      sessionUserId: credential.userId,
      sessionExpiresAt: credential.expiresAt,
    })
    const bound = { ...credential, connectionId: profile.connectionId }
    const local = {
      get: vi.fn(async () => ({ [CONNECTION_PROFILE_STORAGE_KEY]: profile })),
      set: vi.fn(), remove: vi.fn(),
    }
    const session = {
      get: vi.fn(async () => ({ [CONNECTION_SESSION_STORAGE_KEY]: bound })),
      set: vi.fn(), remove: vi.fn(), setAccessLevel: vi.fn(async () => {}),
    }
    const hostGrant = { origins: ["https://guardian.test/*"], permissions: ["storage"] }
    const permissions = {
      contains: vi.fn(async () => true), getAll: vi.fn(async () => hostGrant),
      request: vi.fn(), remove: vi.fn(), onRemoved: { addListener: vi.fn(), removeListener: vi.fn() },
    }
    const onChanged = { addListener: vi.fn(), removeListener: vi.fn() }
    vi.stubGlobal("navigator", { locks: { request: vi.fn(async (_lock: string, action: () => unknown) => action()) } })
    vi.stubGlobal("browser", { permissions, storage: { local, session, onChanged } })
    const fetchMock = vi.fn<typeof fetch>()
    vi.stubGlobal("fetch", fetchMock)
    const api = createCodexifyExtensionApi(profile, credential)
    return { api, profile, credential, local, session, permissions, fetchMock }
  }

  it("sends only request-local passwords to login and only bound Bearer credentials to protected routes", async () => {
    const { api, credential, fetchMock, local, permissions, session } = fixture()
    fetchMock.mockResolvedValueOnce(Response.json({
      user_id: credential.userId, token: credential.token, expires_at: credential.expiresAt,
    })).mockImplementation(async () => Response.json({}))
    await expect(loginRemoteSession(endpoint, credentials)).resolves.toEqual(credential)
    await api.listProjects()
    await api.getUserProfile()
    await api.listPendingApprovals()
    await api.cancelTask("fixture")
    await api.logout()
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual([
      "/api/auth/login", "/api/projects", "/api/user/profile", "/api/browser/approvals?status_value=PENDING",
      "/api/tasks/fixture/cancel", "/api/auth/logout",
    ].map((path) => endpoint + path))
    for (const [url, init] of fetchMock.mock.calls) {
      const headers = new Headers(init?.headers)
      expect(init?.credentials).toBe("omit")
      expect(init?.redirect).toBe("error")
      expect(headers.has("X-API-Key")).toBe(false)
      expect(headers.get("Authorization")).toBe(String(url).endsWith("/login") ? null : `Bearer ${credential.token}`)
    }
    expect(permissions.contains).toHaveBeenCalledWith({ origins: ["https://guardian.test/*"] })
    expect(session.setAccessLevel).toHaveBeenCalledWith({ accessLevel: "TRUSTED_CONTEXTS" })
    expect(local.set).not.toHaveBeenCalled()
    expect(session.set).not.toHaveBeenCalled()
  })

  it("blocks other ports, servers, login paths, local API keys and out-of-origin discovery before fetch", async () => {
    const { api, fetchMock } = fixture()
    for (const other of ["https://guardian.test", "https://other.test:8443", endpoint + "/unapproved"]) {
      await expect(loginRemoteSession(other, credentials)).rejects.toMatchObject({ kind: "permission_missing" })
    }
    expect(() => createCodexifyExtensionApi(createConnectionProfile({
      backendBaseUrl: endpoint, apiKey: localCredential(),
    }))).toThrow(/private account session/)
    await expect(api.listMessages(1, "https://guardian.test:8444/api/chat/1/messages"))
      .rejects.toMatchObject({ kind: "invalid_response" })
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("requires trusted session custody and an effective single-host grant before login or protected dispatch", async () => {
    const { api, fetchMock, permissions, session } = fixture()
    session.setAccessLevel.mockRejectedValueOnce(new Error("fixture rejection"))
    await expect(loginRemoteSession(endpoint, credentials)).rejects.toMatchObject({ kind: "authentication_rejected" })
    permissions.contains.mockResolvedValue(false)
    await expect(loginRemoteSession(endpoint, credentials)).rejects.toMatchObject({ kind: "permission_missing" })
    await expect(api.listThreads()).rejects.toMatchObject({ kind: "permission_missing" })
    permissions.contains.mockResolvedValue(true)
    permissions.getAll.mockResolvedValue({ origins: ["<all_urls>"], permissions: ["storage"] })
    await expect(api.logout()).rejects.toMatchObject({ kind: "permission_missing" })
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("rejects a replaced token and an old activation even with the same account and origin", async () => {
    const { api, credential, fetchMock, profile, session } = fixture()
    session.get.mockResolvedValueOnce({ [CONNECTION_SESSION_STORAGE_KEY]: {
      ...credential, connectionId: profile.connectionId, token: "replacement-fixture",
    } })
    await expect(api.getUserProfile()).rejects.toMatchObject({ kind: "authentication_rejected" })
    session.get.mockResolvedValueOnce({ [CONNECTION_SESSION_STORAGE_KEY]: {
      ...credential, connectionId: "later-activation",
    } })
    await expect(api.verifyConnection()).rejects.toMatchObject({ kind: "authentication_rejected" })
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("permits only an explicit scoped POST logout while desktop disconnect is in progress", async () => {
    const { api, credential, fetchMock, profile, session } = fixture()
    session.get.mockResolvedValue({
      [CONNECTION_SESSION_STORAGE_KEY]: { ...credential, connectionId: profile.connectionId },
      [`codexify.disconnecting.${profile.connectionId}`]: true,
    })
    fetchMock.mockResolvedValueOnce(Response.json({}))
    await expect(api.listProjects()).rejects.toMatchObject({ kind: "authentication_rejected" })
    await expect(api.listMessages(4, endpoint + "/api/auth/logout"))
      .rejects.toMatchObject({ kind: "authentication_rejected" })
    await api.logout()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledWith(endpoint + "/api/auth/logout", expect.objectContaining({ method: "POST" }))
  })

  it("discards a late transcript after another account takes over the selected server", async () => {
    const { api, fetchMock, local, profile } = fixture()
    let respond!: (response: Response) => void
    fetchMock.mockImplementation(() => new Promise((resolve) => { respond = resolve }))
    const messages = api.listMessages(7)
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledOnce())
    local.get.mockResolvedValue({ [CONNECTION_PROFILE_STORAGE_KEY]: {
      ...profile, sessionUserId: "other-fixture-user", connectionId: "new-activation",
    } })
    respond(Response.json({ messages: [{ id: 11, role: "assistant", content: "old fixture" }] }))
    await expect(messages).rejects.toMatchObject({ kind: "authentication_rejected" })
  })

  it.each([401, 403])("keeps the desktop session on an ordinary HTTP %d and recognizes an explicit Guardian invalidation", async (status) => {
    const { api, fetchMock } = fixture()
    fetchMock.mockResolvedValueOnce(new Response(null, { status }))
    await expect(api.listThreads()).rejects.toMatchObject({ kind: "access_denied", status })
    fetchMock.mockResolvedValueOnce(Response.json({ projects: [] }))
    await expect(api.listProjects()).resolves.toEqual([])
    fetchMock.mockResolvedValueOnce(new Response(null, {
      status, headers: { [ACCOUNT_AUTH_FAILURE_HEADER]: ACCOUNT_AUTH_FAILURE_CODES.SESSION_INVALID },
    }))
    await expect(api.cancelTask("fixture")).rejects.toMatchObject({ kind: "authentication_rejected", status })
  })

  it.each([false, true])("classifies task observation denial from the Guardian invalidation marker (%s)", async (invalid) => {
    const { api, fetchMock } = fixture()
    fetchMock.mockResolvedValueOnce(new Response(null, {
      status: 401, headers: invalid ? { [ACCOUNT_AUTH_FAILURE_HEADER]: ACCOUNT_AUTH_FAILURE_CODES.SESSION_INVALID } : {},
    }))
    const onAccessDenied = vi.fn()
    const onUnauthorized = vi.fn()
    const stop = api.subscribeToTask({
      threadId: 4, taskId: "fixture-task", requestId: "request", turnId: "turn",
      acceptanceStatus: "accepted", acceptanceWarnings: [], messagesUrl: null, traceUrl: null,
    }, { onAccessDenied, onUnauthorized })
    try {
      await vi.waitFor(() => expect(invalid ? onUnauthorized : onAccessDenied).toHaveBeenCalledOnce())
      expect(invalid ? onAccessDenied : onUnauthorized).not.toHaveBeenCalled()
      expect(fetchMock).toHaveBeenCalledTimes(1)
    } finally {
      stop()
    }
  })

  it("detaches desktop observation when custody changes before a terminal frame arrives", async () => {
    const { api, fetchMock, profile, local } = fixture()
    const receipt = {
      threadId: 4, taskId: "fixture-task", requestId: "request", turnId: "turn",
      acceptanceStatus: "accepted", acceptanceWarnings: [], messagesUrl: null, traceUrl: null,
    }
    let stream!: ReadableStreamDefaultController<Uint8Array>
    fetchMock.mockResolvedValueOnce(new Response(new ReadableStream({
      start(controller) { stream = controller },
    })))
    const onOpen = vi.fn()
    const onTerminal = vi.fn()
    const onUnauthorized = vi.fn()
    const close = api.subscribeToTask(receipt, { onOpen, onTerminal, onUnauthorized })
    try {
      await vi.waitFor(() => expect(onOpen).toHaveBeenCalledOnce())
      local.get.mockResolvedValue({ [CONNECTION_PROFILE_STORAGE_KEY]: { ...profile, connectionId: "replaced" } })
      stream.enqueue(new TextEncoder().encode('event: task.completed\ndata: {"task_id":"fixture-task"}\n\n'))
      await vi.waitFor(() => expect(onUnauthorized).toHaveBeenCalledOnce())
      expect(onTerminal).not.toHaveBeenCalled()
      expect(fetchMock).toHaveBeenCalledTimes(1)
    } finally {
      close()
      stream.close()
    }
  })

  it("recovers only a persisted message linked to the exact accepted attempt, including older receipt pages", async () => {
    const { api, fetchMock } = fixture()
    const receipt = {
      threadId: 7, taskId: "target", requestId: "request", turnId: "turn",
      acceptanceStatus: "accepted", acceptanceWarnings: [], messagesUrl: null, traceUrl: null,
    }
    const attempt = {
      thread_id: 7, task_id: "target", request_id: "request", turn_id: "turn",
      state: "terminal", event_type: "task.completed", reason: "durable_completion_recorded", completed_message_id: 94,
    }
    fetchMock
      .mockResolvedValueOnce(Response.json({
        thread_id: 7, tasks: [{ ...attempt, task_id: "newer" }], next_offset: 1, has_more: true,
      }))
      .mockResolvedValueOnce(Response.json({ thread_id: 7, tasks: [attempt] }))
    await expect(api.getDurableAttemptOutcome!(receipt)).resolves.toEqual({ outcome: "completed", messageId: "94" })
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual([
      endpoint + "/api/chat/threads/7/tasks?limit=100&offset=0", endpoint + "/api/chat/threads/7/tasks?limit=100&offset=1",
    ])

    for (const change of [{ request_id: "other" }, { thread_id: 8 }, { turn_id: "other" }]) {
      fetchMock.mockResolvedValueOnce(Response.json({ thread_id: 7, tasks: [{ ...attempt, ...change }] }))
      await expect(api.getDurableAttemptOutcome!(receipt)).rejects.toMatchObject({ kind: "invalid_response" })
    }
    for (const change of [{ reason: "redis_completion_event" }, { completed_message_id: null }, { state: "running" }]) {
      fetchMock.mockResolvedValueOnce(Response.json({ thread_id: 7, tasks: [{ ...attempt, ...change }] }))
      await expect(api.getDurableAttemptOutcome!(receipt)).resolves.toBeNull()
    }
    fetchMock.mockResolvedValueOnce(Response.json({ thread_id: 7, tasks: [{
      ...attempt, completed_message_id: null, reason: "durable_terminal_outcome_recorded", event_type: "task.cancelled",
    }] }))
    await expect(api.getDurableAttemptOutcome!(receipt)).resolves.toEqual({ outcome: "cancelled", messageId: null })
  })
})

describe("Codexify extension auth transport", () => {
  it("blocks Safari login, remote and local requests, and task observation before dispatch", async () => {
    vi.stubEnv("MODE", "safari")
    const contains = vi.fn(async () => true)
    const fetchMock = vi.fn()
    vi.stubGlobal("browser", { permissions: { contains } })
    vi.stubGlobal("chrome", { permissions: { contains } })
    vi.stubGlobal("fetch", fetchMock)
    const local = createCodexifyExtensionApi(createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888",
      apiKey: localCredential(),
    }))
    const remote = createCodexifyExtensionApi(createRemoteConnectionProfile({
      backendBaseUrl: remoteSession.backendBaseUrl,
      sessionUserId: remoteSession.userId,
      sessionExpiresAt: remoteSession.expiresAt,
    }), remoteSession)
    const blocked = { kind: "request_failed", message: expect.stringMatching(/Safari.*authorization/) }

    await expect(loginRemoteSession(remoteSession.backendBaseUrl, {
      username: "test-user",
      password: remotePassword(),
    })).rejects.toMatchObject(blocked)
    await expect(local.verifyConnection()).rejects.toMatchObject(blocked)
    await expect(remote.listThreads()).rejects.toMatchObject(blocked)
    await expect(remote.logout()).rejects.toMatchObject(blocked)
    expect(() => remote.subscribeToTask({
      taskId: "test-task",
      requestId: "test-request",
      threadId: 1,
      turnId: "test-turn",
      acceptanceStatus: "accepted",
      acceptanceWarnings: [],
      messagesUrl: null,
      traceUrl: null,
    }, {})).toThrow(/Safari.*authorization/)
    expect(contains).not.toHaveBeenCalled()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("uses only X-API-Key for a local connection", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => {
      const headers = new Headers(init?.headers)
      expect(headers.get("X-API-Key")).toBe(localCredential())
      expect(headers.get("Authorization")).toBeNull()
      expect(init?.redirect).toBe("error")
      expect(init?.credentials).toBe("omit")
      return new Response(JSON.stringify({ threads: [] }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888",
      apiKey: localCredential(),
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })

    await expect(createCodexifyExtensionApi(profile).listThreads()).resolves.toEqual({
      threads: [],
      nextOffset: 0,
      hasMore: false,
    })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("uses only Authorization Bearer for a remote connection", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => {
      const headers = new Headers(init?.headers)
      expect(headers.get("Authorization")).toBe(`Bearer ${remoteSession.token}`)
      expect(headers.get("X-API-Key")).toBeNull()
      return new Response(JSON.stringify({ threads: [] }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: "https://codexify.test",
      sessionUserId: remoteSession.userId,
      sessionExpiresAt: remoteSession.expiresAt,
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })

    await expect(
      createCodexifyExtensionApi(profile, remoteSession).listThreads(),
    ).resolves.toEqual({
      threads: [],
      nextOffset: 0,
      hasMore: false,
    })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("normalizes rich thread fields and uses the current paginated query contract", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const parsed = new URL(url)
      expect(parsed.pathname).toBe("/api/chat/threads")
      expect(parsed.searchParams.get("limit")).toBe("50")
      expect(parsed.searchParams.get("offset")).toBe("50")
      expect(parsed.searchParams.get("project_id")).toBe("12")
      const headers = new Headers(init?.headers)
      expect(headers.get("X-API-Key")).toBe(localCredential())
      expect(headers.get("Authorization")).toBeNull()
      return new Response(JSON.stringify({
        threads: [{
          id: 17,
          title: "Scoped conversation",
          created_at: fixedTimestamp,
          updated_at: "2026-07-21T12:01:00.000Z",
          project_id: 12,
          project_name: "Project Atlas",
          origin_system: "openai",
          provider_override: "override-provider",
          model_override: "override-model",
          thread_config: {
            provider_id: "canonical-provider",
            model_id: "canonical-model",
            inference_mode: "deep",
            retrieval_source: "personal_knowledge",
            persona_id: "persona-7",
          },
        }, {
          id: 18,
          title: "Unknown origin stays neutral",
          origin_system: "not-a-canonical-origin",
        }],
        next_offset: 52,
        has_more: true,
      }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888",
      apiKey: localCredential(),
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })

    await expect(createCodexifyExtensionApi(profile).listThreads({
      limit: 50,
      offset: 50,
      projectId: 12,
    })).resolves.toEqual({
      threads: [{
        id: 17,
        title: "Scoped conversation",
        createdAt: fixedTimestamp,
        updatedAt: "2026-07-21T12:01:00.000Z",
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
          personaId: "persona-7",
        },
      }, expect.objectContaining({
        id: 18,
        originSystem: null,
        threadConfig: null,
      })],
      nextOffset: 52,
      hasMore: true,
    })
  })

  it("reads existing projects and sends the canonical origin query without a project alias", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const headers = new Headers(init?.headers)
      expect(headers.get("X-API-Key")).toBe(localCredential())
      expect(headers.get("Authorization")).toBeNull()
      if (url.endsWith("/api/projects")) {
        return new Response(JSON.stringify([{ id: 12, name: "Project Atlas", icon: "atlas" }]), {
          status: 200,
        })
      }
      const parsed = new URL(url)
      expect(parsed.pathname).toBe("/api/chat/threads")
      expect(parsed.searchParams.get("origin_system")).toBe("anthropic")
      expect(parsed.searchParams.has("project_id")).toBe(false)
      return new Response(JSON.stringify({ threads: [], next_offset: 0, has_more: false }), {
        status: 200,
      })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888",
      apiKey: localCredential(),
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })
    const api = createCodexifyExtensionApi(profile)

    await expect(api.listProjects()).resolves.toEqual([
      { id: 12, name: "Project Atlas", icon: "atlas" },
    ])
    await expect(api.listThreads({ originSystem: "anthropic" })).resolves.toMatchObject({
      threads: [],
      hasMore: false,
    })
  })

  it("creates a thread under an explicitly selected project without a new association API", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      expect(url).toBe("http://127.0.0.1:8888/api/chat/threads")
      expect(init?.method).toBe("POST")
      expect(JSON.parse(String(init?.body))).toEqual({
        title: "Project conversation",
        project_id: 12,
      })
      return new Response(JSON.stringify({
        thread: { id: 19, title: "Project conversation", project_id: 12 },
      }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888",
      apiKey: localCredential(),
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })

    await expect(
      createCodexifyExtensionApi(profile).createThread("Project conversation", 12),
    ).resolves.toMatchObject({ id: 19, projectId: 12 })
  })

  it("logs in with username and password and returns the opaque session", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      expect(url).toBe("https://codexify.test/api/auth/login")
      expect(new Headers(init?.headers).get("X-API-Key")).toBeNull()
      expect(JSON.parse(String(init?.body))).toEqual({
        username: remoteSession.userId,
        password: remotePassword(),
      })
      return new Response(JSON.stringify({
        token: remoteSession.token,
        user_id: remoteSession.userId,
        expires_at: remoteSession.expiresAt,
      }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)

    await expect(loginRemoteSession("https://codexify.test", {
      username: remoteSession.userId,
      password: remotePassword(),
    })).resolves.toEqual(remoteSession)
  })

  it("revokes a remote session with the same Bearer credential", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      expect(url).toBe("https://codexify.test/api/auth/logout")
      expect(init?.method).toBe("POST")
      const headers = new Headers(init?.headers)
      expect(headers.get("Authorization")).toBe(`Bearer ${remoteSession.token}`)
      expect(headers.get("X-API-Key")).toBeNull()
      return new Response(JSON.stringify({ ok: true }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: "https://codexify.test",
      sessionUserId: remoteSession.userId,
      sessionExpiresAt: remoteSession.expiresAt,
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })

    await createCodexifyExtensionApi(profile, remoteSession).logout()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })


  it("accepts presentation preferences only for the bound account when the response identifies its owner", async () => {
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: remoteSession.backendBaseUrl,
      sessionUserId: remoteSession.userId,
      sessionExpiresAt: remoteSession.expiresAt,
    })
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({
        profile: { user_id: remoteSession.userId, display_name: "Fixture account", accent_color: "violet" },
      })))
      .mockResolvedValueOnce(new Response(JSON.stringify({
        profile: { user_id: "other-account", display_name: "Prior account", accent_color: "blue" },
      })))
    vi.stubGlobal("fetch", fetchMock)
    const api = createCodexifyExtensionApi(profile, remoteSession)

    await expect(api.getUserProfile()).resolves.toEqual({ displayName: "Fixture account", accentToken: "violet" })
    await expect(api.getUserProfile()).rejects.toMatchObject({ kind: "invalid_response" })
  })

  it("refuses another endpoint even when account identity and expiry match", () => {
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: "https://codexify.test:9443",
      sessionUserId: remoteSession.userId,
      sessionExpiresAt: remoteSession.expiresAt,
    })
    const fetchMock = vi.fn()
    vi.stubGlobal("fetch", fetchMock)
    expect(() => createCodexifyExtensionApi(profile, remoteSession)).toThrow(/session is missing/)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("prevents expired remote credentials and cleartext login from dispatching", async () => {
    const expired = { ...remoteSession, expiresAt: 1 }
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: expired.backendBaseUrl,
      sessionUserId: expired.userId,
      sessionExpiresAt: expired.expiresAt,
    })
    const fetchMock = vi.fn()
    vi.stubGlobal("fetch", fetchMock)
    expect(() => createCodexifyExtensionApi(profile, expired)).toThrow(/no longer matches/)
    await expect(loginRemoteSession("http://localhost:8888", {
      username: "fixture", password: remotePassword(),
    })).rejects.toThrow(/Use HTTPS/)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it.each([
    "//other.test/api/chat/7/messages",
    "https://codexify.test:9443/api/chat/7/messages",
    "https://codexify.test/api/chat/7/messages",
    "https://fixture@codexify.test/private/api/chat/7/messages",
    "/../api/chat/7/messages",
  ])("refuses discovery outside the configured destination (%s)", async (discoveryUrl) => {
    const profile = createConnectionProfile({
      backendBaseUrl: "https://codexify.test/private",
      apiKey: localCredential(),
    })
    const fetchMock = vi.fn()
    vi.stubGlobal("fetch", fetchMock)
    await expect(createCodexifyExtensionApi(profile).listMessages(7, discoveryUrl))
      .rejects.toMatchObject({ kind: "invalid_response" })
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("blocks dispatch after permission withdrawal or while an earlier permission check is pending", async () => {
    const profile = createConnectionProfile({
      backendBaseUrl: "https://codexify.test",
      apiKey: localCredential(),
    })
    const fetchMock = vi.fn()
    vi.stubGlobal("fetch", fetchMock)
    vi.stubGlobal("chrome", { permissions: { contains: vi.fn(async () => false) } })
    await expect(createCodexifyExtensionApi(profile).listThreads())
      .rejects.toMatchObject({ kind: "permission_missing" })

    let allow!: (value: boolean) => void
    vi.stubGlobal("chrome", { permissions: {
      contains: vi.fn(() => new Promise<boolean>((resolve) => { allow = resolve })),
    } })
    const api = createCodexifyExtensionApi(profile)
    const request = api.listThreads()
    api.close?.()
    allow(true)
    await expect(request).rejects.toThrow()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("uses the same exact fetch policy for task events and reports only correlated terminal evidence", async () => {
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: remoteSession.backendBaseUrl,
      sessionUserId: remoteSession.userId,
      sessionExpiresAt: remoteSession.expiresAt,
    })
    const receipt: CompletionReceipt = {
      taskId: "task-1", requestId: "request-1", turnId: "turn-1",
      threadId: 7, acceptanceStatus: "accepted", acceptanceWarnings: [],
      messagesUrl: null, traceUrl: null,
    }
    const fetchMock = vi.fn(async () => new Response(new ReadableStream({
      start(controller) {
        const encoder = new TextEncoder()
        for (const chunk of [
          'id: 1\r\nevent: task.completed\r\ndata: {"task_id":"other"}\r',
          '\n\r\nid: 2\r\nevent: task.completed\r\ndata: {"task_id":"task-1"}\r\n\r\n',
        ]) controller.enqueue(encoder.encode(chunk))
        controller.close()
      },
    })))
    vi.stubGlobal("fetch", fetchMock)
    const onTerminal = vi.fn()
    const stop = createCodexifyExtensionApi(profile, remoteSession).subscribeToTask(receipt, { onTerminal })
    try {
      await vi.waitFor(() => expect(onTerminal).toHaveBeenCalledTimes(1))
      expect(onTerminal).toHaveBeenCalledWith("completed", expect.objectContaining({
        data: { task_id: receipt.taskId },
      }))
      expect(fetchMock).toHaveBeenCalledWith("https://codexify.test/api/tasks/task-1/events",
        expect.objectContaining({ redirect: "error", credentials: "omit" }))
    } finally {
      stop()
    }
  })

  it("reconnects task observation with the last event ID and stops after detachment", async () => {
    const profile = createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888",
      apiKey: localCredential(),
    })
    const receipt: CompletionReceipt = {
      taskId: "task-1", requestId: "request-1", turnId: "turn-1",
      threadId: 7, acceptanceStatus: "accepted", acceptanceWarnings: [],
      messagesUrl: null, traceUrl: null,
    }
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response("id: 14\nretry: 250\nevent: task.running\ndata: {}\n\n"))
      .mockResolvedValueOnce(new Response(new ReadableStream()))
    vi.stubGlobal("fetch", fetchMock)
    const api = createCodexifyExtensionApi(profile)
    const onConnectionLost = vi.fn()
    const onEvent = vi.fn()
    const stop = api.subscribeToTask(receipt, { onEvent, onConnectionLost })
    try {
      await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2))
      expect(onConnectionLost).toHaveBeenCalledOnce()
      expect(onEvent).toHaveBeenCalledWith(expect.objectContaining({ type: "task.running" }))
      const request = fetchMock.mock.calls[1][1] as RequestInit
      expect(new Headers(request.headers).get("Last-Event-ID")).toBe("14")
      expect(new Headers(request.headers).get("X-API-Key")).toBe(localCredential())
      api.close?.()
      expect(request.signal?.aborted).toBe(true)
    } finally {
      stop()
    }
  })

  it("never reaches the redirect target on a second loopback port", async () => {
    const target = vi.fn()
    const targetServer = createServer((_request, response) => {
      target()
      response.end('{"threads":[]}')
    })
    const source = vi.fn()
    const sourceServer = createServer((request, response) => {
      source(request.headers["x-api-key"])
      response.writeHead(307, { Location: `${address(targetServer)}/api/chat/threads` }).end()
    })
    const address = (server: ReturnType<typeof createServer>): string => {
      const bound = server.address()
      if (!bound || typeof bound === "string") throw new Error("Fixture did not bind a port")
      return `http://127.0.0.1:${bound.port}`
    }
    try {
      await Promise.all([sourceServer, targetServer].map((server) =>
        new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve)),
      ))
      const profile = createConnectionProfile({
        backendBaseUrl: address(sourceServer),
        apiKey: localCredential(),
      })
      const api = createCodexifyExtensionApi(profile)
      await expect(api.listThreads()).rejects.toMatchObject({ kind: "unreachable" })
      expect(source).toHaveBeenCalledExactlyOnceWith(localCredential())
      expect(target).not.toHaveBeenCalled()
    } finally {
      await Promise.all([sourceServer, targetServer].map((server) =>
        new Promise<void>((resolve) => server.close(() => resolve())),
      ))
    }
  })

  it("uses only X-API-Key for local approval reads and an exact approval decision", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const headers = new Headers(init?.headers)
      expect(headers.get("X-API-Key")).toBe(localCredential())
      expect(headers.get("Authorization")).toBeNull()
      if (url.endsWith("/api/chat/7/agent-runs")) {
        return new Response(JSON.stringify({
          runs: [{ run_id: "run_7", status: "awaiting_approval", thread_id: 7 }],
        }), { status: 200 })
      }
      if (url.endsWith("/api/browser/approvals?status_value=PENDING")) {
        return new Response(JSON.stringify({
          items: [{ id: 17, status: "PENDING", request_reason: "thread_id:7" }],
        }), { status: 200 })
      }
      expect(url).toBe("http://127.0.0.1:8888/api/browser/approvals/17/approve")
      expect(init?.method).toBe("POST")
      expect(JSON.parse(String(init?.body))).toEqual({ reason: "Approved in test." })
      return new Response(JSON.stringify({ id: 17, status: "APPROVED" }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888",
      apiKey: localCredential(),
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })
    const api = createCodexifyExtensionApi(profile)

    await expect(api.listAgentRuns(7)).resolves.toHaveLength(1)
    await expect(api.listPendingApprovals()).resolves.toHaveLength(1)
    await expect(
      api.approveBrowserApproval(17, "Approved in test."),
    ).resolves.toMatchObject({ approvalId: 17, status: "APPROVED" })
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it("uses only Bearer auth for remote approval reads and an exact denial", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const headers = new Headers(init?.headers)
      expect(headers.get("Authorization")).toBe(`Bearer ${remoteSession.token}`)
      expect(headers.get("X-API-Key")).toBeNull()
      if (url.endsWith("/api/browser/approvals?status_value=PENDING")) {
        return new Response(JSON.stringify({
          items: [{ id: 23, status: "PENDING", request_reason: "thread_id:7" }],
        }), { status: 200 })
      }
      expect(url).toBe("https://codexify.test/api/browser/approvals/23/deny")
      expect(init?.method).toBe("POST")
      expect(JSON.parse(String(init?.body))).toEqual({ reason: "Denied in test." })
      return new Response(JSON.stringify({ id: 23, status: "DENIED" }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: "https://codexify.test",
      sessionUserId: remoteSession.userId,
      sessionExpiresAt: remoteSession.expiresAt,
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })
    const api = createCodexifyExtensionApi(profile, remoteSession)

    await expect(api.listPendingApprovals()).resolves.toHaveLength(1)
    await expect(
      api.denyBrowserApproval(23, "Denied in test."),
    ).resolves.toMatchObject({ approvalId: 23, status: "DENIED" })
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it("sends the accepted completion's root request and turn correlation", async () => {
    const requestId = "req-extension-test"
    const turnId = "turn-extension-test"
    vi.stubGlobal("crypto", {
      randomUUID: vi.fn()
        .mockReturnValueOnce("connection-test")
        .mockReturnValueOnce(requestId)
        .mockReturnValueOnce(turnId),
    })
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      expect(url).toBe("http://127.0.0.1:8888/api/chat/7/complete")
      const headers = new Headers(init?.headers)
      expect(headers.get("X-Request-ID")).toBe(requestId)
      expect(headers.get("X-API-Key")).toBe(localCredential())
      expect(headers.get("Authorization")).toBeNull()
      expect(JSON.parse(String(init?.body))).toEqual({ turn_id: turnId })
      return new Response(JSON.stringify({
        ok: true,
        request_id: requestId,
        task_id: "task-extension-test",
        turn_id: turnId,
        thread_id: 7,
      }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888",
      apiKey: localCredential(),
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })

    await expect(
      createCodexifyExtensionApi(profile).requestCompletion(7),
    ).resolves.toMatchObject({
      taskId: "task-extension-test",
      requestId,
      turnId,
      threadId: 7,
    })
  })

  it("attaches captured browser selection evidence to exactly one completion request", async () => {
    const requestId = "req-extension-browser"
    const turnId = "turn-extension-browser"
    vi.stubGlobal("crypto", {
      randomUUID: vi.fn()
        .mockReturnValueOnce("connection-test")
        .mockReturnValueOnce(requestId)
        .mockReturnValueOnce(turnId),
    })
    const browserContext = {
      captureKind: "selected_text",
      sourceKind: "selection",
      sourceUrl: "https://example.com/articles/intro",
      sourceTitle: "An Example Article",
      capturedAt: "2026-07-21T12:00:00.000Z",
      contentType: "text/plain",
      content: "selected evidence sentence",
      contentLength: 25,
      truncated: false,
      extractorVersion: "chrome-selection-v1",
      retentionClass: "ephemeral_attachment",
      userInitiated: true,
    }
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      expect(url).toBe("http://127.0.0.1:8888/api/chat/7/complete")
      expect(JSON.parse(String(init?.body))).toEqual({
        turn_id: turnId,
        browser_context: browserContext,
      })
      return new Response(JSON.stringify({
        ok: true,
        request_id: requestId,
        task_id: "task-extension-browser",
        turn_id: turnId,
        thread_id: 7,
      }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888",
      apiKey: localCredential(),
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })

    await expect(
      createCodexifyExtensionApi(profile).requestCompletion(7, browserContext),
    ).resolves.toMatchObject({
      taskId: "task-extension-browser",
      requestId,
      turnId,
      threadId: 7,
    })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("never sends browser selection evidence on the durable message contract", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      expect(url).toBe("http://127.0.0.1:8888/api/chat/7/messages")
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>
      expect(body).toEqual({ role: "user", content: "ask about the page" })
      expect("browser_context" in body).toBe(false)
      expect("metadata" in body).toBe(false)
      return new Response(JSON.stringify({
        ok: true,
        message: { id: 1, thread_id: 7, role: "user", content: "ask about the page" },
      }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888",
      apiKey: localCredential(),
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })

    await expect(
      createCodexifyExtensionApi(profile).persistUserMessage(7, "ask about the page"),
    ).resolves.toBeUndefined()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("requests task cancellation through the authenticated task contract", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      expect(url).toBe("http://127.0.0.1:8888/api/tasks/task-extension-test/cancel")
      expect(init?.method).toBe("POST")
      const headers = new Headers(init?.headers)
      expect(headers.get("X-API-Key")).toBe(localCredential())
      expect(headers.get("Authorization")).toBeNull()
      return new Response(JSON.stringify({
        ok: true,
        task_id: "task-extension-test",
        cancel_requested: true,
      }), { status: 200 })
    })
    vi.stubGlobal("fetch", fetchMock)
    const profile = createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888",
      apiKey: localCredential(),
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })

    await expect(
      createCodexifyExtensionApi(profile).cancelTask("task-extension-test"),
    ).resolves.toBeUndefined()
  })

  it("accepts only lifecycle events correlated to the accepted receipt", () => {
    const receipt: CompletionReceipt = {
      taskId: "task-extension-test",
      requestId: "req-extension-test",
      turnId: "turn-extension-test",
      threadId: 7,
      acceptanceStatus: "accepted",
      acceptanceWarnings: [],
      messagesUrl: null,
      traceUrl: null,
    }
    const event = (data: Record<string, unknown>): TaskLifecycleEvent => ({
      type: "task.state",
      state: "running",
      data,
    })

    expect(isTaskLifecycleEventCorrelated(event({
      task_id: receipt.taskId,
      request_id: receipt.requestId,
      turn_id: receipt.turnId,
      thread_id: receipt.threadId,
    }), receipt)).toBe(true)
    expect(isTaskLifecycleEventCorrelated(event({
      taskId: receipt.taskId,
      requestCorrelation: { requestId: "req-other" },
      turnId: receipt.turnId,
    }), receipt)).toBe(false)
    expect(isTaskLifecycleEventCorrelated(event({
      task_id: receipt.taskId,
      turn_id: "turn-other",
    }), receipt)).toBe(false)
    expect(isTaskLifecycleEventCorrelated(event({}), receipt)).toBe(true)
  })
})
