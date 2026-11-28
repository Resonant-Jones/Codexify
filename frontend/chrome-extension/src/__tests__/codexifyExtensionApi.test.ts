import { createServer } from "node:http"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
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
