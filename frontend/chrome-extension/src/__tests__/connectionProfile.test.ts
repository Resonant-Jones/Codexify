import { afterEach, describe, expect, it, vi } from "vitest"
import {
  buildOriginPermissionPattern,
  chromeOriginPermissionClient,
  CONNECTION_PROFILE_VERSION,
  deserializeConnectionProfile,
  createConnectionProfile,
  createRemoteConnectionProfile,
  normalizeBackendBaseUrl,
  serializeConnectionProfile,
  summarizeConnectionProfile,
  validateAuthenticatedBackendUrl,
} from "../connectionProfile"
import {
  CONNECTION_PROFILE_STORAGE_KEY,
  CONNECTION_SESSION_STORAGE_KEY,
  createChromeConnectionStorage,
  matchesStoredRemoteActivation,
  type ChromeStorageAreaLike,
} from "../chromeStorage"

const fixedTimestamp = "2026-07-21T12:00:00.000Z"
const placeholderCredential = (): string => ["unit", "test", "credential"].join("-")

function createChromeStorageAreaMock(): {
  area: ChromeStorageAreaLike
  read(): Record<string, unknown>
} {
  let values: Record<string, unknown> = {}
  const area: ChromeStorageAreaLike = {
    get: vi.fn(async () => ({ ...values })),
    set: vi.fn(async (items) => {
      values = { ...values, ...items }
    }),
    remove: vi.fn(async (keys) => {
      for (const key of Array.isArray(keys) ? keys : [keys]) {
        delete values[key]
      }
    }),
    setAccessLevel: vi.fn(async () => undefined),
  }
  return { area, read: () => ({ ...values }) }
}

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe("connection profile", () => {
  it("normalizes trailing slashes while preserving an intentional base path", () => {
    expect(normalizeBackendBaseUrl(" http://127.0.0.1:8888/// ")).toBe(
      "http://127.0.0.1:8888",
    )
    expect(normalizeBackendBaseUrl("https://vault.tailnet.ts.net/codexify///")).toBe(
      "https://vault.tailnet.ts.net/codexify",
    )
  })

  it.each([
    "ftp://127.0.0.1/runtime",
    "file:///tmp/codexify",
    "chrome-extension://example/runtime",
    "javascript:alert(1)",
  ])("rejects unsupported protocol %s", (url) => {
    expect(() => normalizeBackendBaseUrl(url)).toThrow(
      "Only HTTP and HTTPS backend URLs are supported.",
    )
  })

  it("constructs the permission match pattern from the exact configured origin", () => {
    expect(
      buildOriginPermissionPattern("https://vault.tailnet.ts.net:9443/codexify/"),
    ).toBe("https://vault.tailnet.ts.net:9443/*")
    expect(buildOriginPermissionPattern("https://vault.tailnet.ts.net/codexify/")).toBe(
      "https://vault.tailnet.ts.net:443/*",
    )
    expect(buildOriginPermissionPattern("http://localhost/")).toBe("http://localhost:80/*")
    expect(buildOriginPermissionPattern("http://localhost:8888/")).toBe(
      "http://localhost:8888/*",
    )
  })

  it("serializes into local storage without logging or exposing the credential in summaries", async () => {
    const consoleSpies = [
      vi.spyOn(console, "log"),
      vi.spyOn(console, "info"),
      vi.spyOn(console, "warn"),
      vi.spyOn(console, "error"),
    ]
    const profile = createConnectionProfile({
      backendBaseUrl: "http://127.0.0.1:8888/",
      apiKey: placeholderCredential(),
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })
    const serialized = serializeConnectionProfile(profile)
    const summary = summarizeConnectionProfile(profile)

    expect(serialized).toEqual(profile)
    expect(summary).toEqual({
      backendBaseUrl: "http://127.0.0.1:8888",
      authMode: "local",
      selectedThreadId: null,
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
      hasStoredCredential: true,
    })
    expect(summary).not.toHaveProperty("apiKey")
    expect(JSON.stringify(summary)).not.toContain(placeholderCredential())
    for (const spy of consoleSpies) expect(spy).not.toHaveBeenCalled()
  })

  it("migrates a version-one API-key profile into explicit local auth mode", () => {
    expect(deserializeConnectionProfile({
      version: 1,
      backendBaseUrl: "http://127.0.0.1:8888/",
      apiKey: placeholderCredential(),
      selectedThreadId: 7,
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })).toEqual({
      connectionId: expect.any(String),
      version: CONNECTION_PROFILE_VERSION,
      backendBaseUrl: "http://127.0.0.1:8888",
      authMode: "local",
      apiKey: placeholderCredential(),
      sessionUserId: null,
      sessionExpiresAt: null,
      selectedThreadId: 7,
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })
  })

  it("uses chrome.storage.local in trusted extension contexts", async () => {
    const { area, read } = createChromeStorageAreaMock()
    const { area: sessionArea } = createChromeStorageAreaMock()
    const permissions = {
      request: vi.fn(async () => true),
      contains: vi.fn(async () => true),
      remove: vi.fn(async () => true),
    }
    vi.stubGlobal("chrome", { storage: { local: area, session: sessionArea }, permissions })
    const storage = createChromeConnectionStorage()
    const profile = createConnectionProfile({
      backendBaseUrl: "https://vault.tailnet.ts.net",
      apiKey: placeholderCredential(),
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })

    await storage.save(profile, null, null)
    expect(area.setAccessLevel).toHaveBeenCalledWith({ accessLevel: "TRUSTED_CONTEXTS" })
    expect(read()[CONNECTION_PROFILE_STORAGE_KEY]).toEqual(profile)
    await expect(storage.load()).resolves.toEqual(profile)

    const pattern = buildOriginPermissionPattern(profile.backendBaseUrl)
    await expect(chromeOriginPermissionClient.request(pattern)).resolves.toBe(true)
    expect(permissions.request).toHaveBeenCalledWith({ origins: [pattern] })
    await chromeOriginPermissionClient.remove(pattern)
    expect(permissions.remove).toHaveBeenCalledWith({
      origins: ["https://vault.tailnet.ts.net:443/*", "https://vault.tailnet.ts.net/*"],
    })
  })

  it("keeps remote session tokens out of the persistent connection profile", async () => {
    const local = createChromeStorageAreaMock()
    const session = createChromeStorageAreaMock()
    const storage = createChromeConnectionStorage(local.area, session.area)
    const sessionCredential = {
      backendBaseUrl: "https://vault.tailnet.ts.net",
      token: ["unit", "session", "token"].join("-"),
      userId: "remote-user",
      expiresAt: 1_900_000_000,
    }
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: "https://vault.tailnet.ts.net",
      sessionUserId: sessionCredential.userId,
      sessionExpiresAt: sessionCredential.expiresAt,
      connectedAt: fixedTimestamp,
      lastVerifiedAt: fixedTimestamp,
    })

    await storage.save(profile, sessionCredential, null)

    expect(local.read()[CONNECTION_PROFILE_STORAGE_KEY]).toEqual(profile)
    expect(JSON.stringify(local.read())).not.toContain(sessionCredential.token)
    expect(session.read()[CONNECTION_SESSION_STORAGE_KEY]).toEqual({
      ...sessionCredential, connectionId: profile.connectionId,
    })
    await expect(storage.loadRemoteSession(profile)).resolves.toEqual(sessionCredential)
    expect(session.area.setAccessLevel).toHaveBeenCalledWith({
      accessLevel: "TRUSTED_CONTEXTS",
    })
  })

  it("removes a malformed stored profile instead of retaining an unusable credential", async () => {
    const { area, read } = createChromeStorageAreaMock()
    await area.set({
      [CONNECTION_PROFILE_STORAGE_KEY]: {
        version: CONNECTION_PROFILE_VERSION + 1,
        backendBaseUrl: "https://codexify.test",
        apiKey: placeholderCredential(),
      },
    })
    const storage = createChromeConnectionStorage(area)

    await expect(storage.load()).resolves.toBeNull()
    expect(read()).not.toHaveProperty(CONNECTION_PROFILE_STORAGE_KEY)
  })
  it("migrates persisted v1 and v2 local choices and retains the original thread", async () => {
    for (const version of [1, 2]) {
      const local = createChromeStorageAreaMock()
      const profileKey = `codexify.connection-profile.v${version}`
      await local.area.set({
        [profileKey]: {
          version,
          authMode: "local",
          apiKey: placeholderCredential(),
          backendBaseUrl: "http://localhost:8888/",
          selectedThreadId: 7,
          connectedAt: fixedTimestamp,
          lastVerifiedAt: fixedTimestamp,
        },
      })
      const storage = createChromeConnectionStorage(local.area)
      const restored = await storage.load()
      expect(restored).toMatchObject({ authMode: "local", selectedThreadId: 7 })
      expect(local.read()).not.toHaveProperty(profileKey)
      await expect(storage.load()).resolves.toEqual(restored)
    }
  })

  it("retains v2 remote endpoint and account metadata but never rebinds a legacy token or thread", async () => {
    const local = createChromeStorageAreaMock()
    const session = createChromeStorageAreaMock()
    await local.area.set({
      "codexify.connection-profile.v2": {
        version: 2, authMode: "remote", backendBaseUrl: "https://vault.tailnet.ts.net",
        sessionUserId: "remote-user", sessionExpiresAt: 1_900_000_000,
        selectedThreadId: 7, connectedAt: fixedTimestamp, lastVerifiedAt: fixedTimestamp,
      },
    })
    await session.area.set({
      "codexify.connection-session.v1": {
        token: placeholderCredential(), userId: "remote-user", expiresAt: 1_900_000_000,
      },
    })

    const storage = createChromeConnectionStorage(local.area, session.area)
    const migrated = await storage.load()
    expect(migrated).toMatchObject({
      authMode: "remote", backendBaseUrl: "https://vault.tailnet.ts.net",
      sessionUserId: "remote-user", selectedThreadId: null,
    })
    if (migrated?.authMode !== "remote") throw new Error("Expected migrated remote profile")
    await expect(storage.loadRemoteSession(migrated)).resolves.toBeNull()
    expect(session.read()).toEqual({})
  })

  it("guards writes from an earlier activation and refuses a foreign session", async () => {
    const local = createChromeStorageAreaMock()
    const session = createChromeStorageAreaMock()
    const storage = createChromeConnectionStorage(local.area, session.area)
    const first = createConnectionProfile({
      backendBaseUrl: "http://localhost:8888",
      apiKey: placeholderCredential(),
      selectedThreadId: 7,
    })
    await storage.save(first, null, null)
    const second = createRemoteConnectionProfile({
      backendBaseUrl: "https://vault.tailnet.ts.net",
      sessionUserId: "remote-user",
      sessionExpiresAt: 1_900_000_000,
    })
    const credential = {
      backendBaseUrl: second.backendBaseUrl,
      userId: second.sessionUserId,
      expiresAt: second.sessionExpiresAt,
      token: placeholderCredential(),
    }
    await expect(storage.save(second, { ...credential, backendBaseUrl: "https://other.test" }, first.connectionId))
      .rejects.toThrow(/does not match/)
    await expect(storage.load()).resolves.toEqual(first)

    await storage.save(second, credential, first.connectionId)
    await expect(storage.save(first, null, first.connectionId)).rejects.toThrow(/active connection changed/)
    await storage.updateSelectedThreadId(7, first.connectionId)
    await storage.updateLastVerifiedAt(fixedTimestamp, first.connectionId)
    await storage.clearRemoteSession(first.connectionId)
    await storage.clear(first.connectionId)
    await expect(storage.load()).resolves.toEqual(second)
    await expect(storage.loadRemoteSession(second)).resolves.toEqual(credential)
    await expect(storage.loadRemoteSession({ ...second, connectionId: first.connectionId })).resolves.toBeNull()
  })

  it("keeps accepted Safari attempts in their exact trusted session across popup views", async () => {
    const origin = "https://fixture.example.test:9443"
    vi.stubEnv("MODE", "safari-desktop")
    vi.stubEnv("VITE_SAFARI_PRIVATE_ORIGIN", origin)
    let unlocked: Promise<unknown> = Promise.resolve()
    const request = vi.fn((_key: string, operation: () => Promise<unknown>) => {
      const next = unlocked.then(operation)
      unlocked = next.catch(() => undefined)
      return next
    })
    vi.stubGlobal("navigator", { locks: { request } })
    const local = createChromeStorageAreaMock()
    const session = createChromeStorageAreaMock()
    const first = createChromeConnectionStorage(local.area, session.area)
    const reopened = createChromeConnectionStorage(local.area, session.area)
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: origin, sessionUserId: "account-a",
      sessionExpiresAt: Math.floor(Date.now() / 1000) + 300,
    })
    const credential = {
      backendBaseUrl: origin, userId: profile.sessionUserId,
      token: placeholderCredential(), expiresAt: profile.sessionExpiresAt,
    }
    await first.save(profile, credential, null)
    const original = {
      threadId: 7, taskId: "task-old", requestId: "request-old", turnId: "turn-old",
      acceptanceStatus: "accepted_degraded", acceptanceWarnings: ["omit warning"],
      messagesUrl: "/omit/discovery", traceUrl: "/omit/trace",
    }
    const latest = { ...original, taskId: "task-latest", requestId: "request-latest" }
    const otherThread = { ...original, threadId: 8, taskId: "task-other", requestId: "request-other" }
    await first.savePendingReceipt!(profile, original)
    await Promise.all([
      reopened.savePendingReceipt!(profile, latest),
      first.savePendingReceipt!(profile, otherThread),
      first.clearPendingReceipt!(profile, original),
    ])
    const recovered = await reopened.loadPendingReceipt!(profile, 7)
    expect(recovered).toEqual({ ...latest, acceptanceWarnings: [], messagesUrl: null, traceUrl: null })
    expect((await first.loadPendingReceipt!(profile, 8))?.taskId).toBe("task-other")
    expect(JSON.stringify(local.read())).not.toContain("request-latest")
    expect(JSON.stringify(session.read())).not.toContain("/omit/")
    const clock = vi.spyOn(Date, "now").mockReturnValue(profile.sessionExpiresAt * 1000)
    try {
      await expect(first.loadPendingReceipt!(profile, 7)).resolves.toBeNull()
      await expect(first.savePendingReceipt!(profile, original)).rejects.toThrow(/session/)
    } finally {
      clock.mockRestore()
    }
    for (const other of [
      { ...profile, sessionUserId: "account-b" }, { ...profile, connectionId: "other-activation" },
      { ...profile, backendBaseUrl: "https://fixture.example.test:8443" },
      { ...profile, sessionExpiresAt: profile.sessionExpiresAt + 1 },
    ]) {
      await expect(first.loadPendingReceipt!(other, 7)).resolves.toBeNull()
      await expect(first.savePendingReceipt!(other, original)).rejects.toThrow(/session/)
      await first.clearPendingReceipt!(other, latest)
    }
    expect((await reopened.loadPendingReceipt!(profile, 7))?.requestId).toBe("request-latest")
    const next = createRemoteConnectionProfile({ ...profile, connectionId: "new-activation" })
    await reopened.save(next, credential, profile.connectionId)
    await expect(first.loadPendingReceipt!(profile, 7)).resolves.toBeNull()
    await expect(reopened.loadPendingReceipt!(next, 7)).resolves.toBeNull()
    await reopened.savePendingReceipt!(next, latest)
    await first.clearRemoteSession(profile.connectionId)
    expect((await reopened.loadPendingReceipt!(next, 7))?.requestId).toBe("request-latest")
    await reopened.clearRemoteSession(next.connectionId)
    await expect(first.loadPendingReceipt!(next, 7)).resolves.toBeNull()
    await expect(first.savePendingReceipt!(next, latest)).rejects.toThrow(/session/)
    expect(session.read()).toEqual({})
  })

  it("retires a Safari activation before logout and finishes interrupted cleanup on reopening", async () => {
    const origin = "https://fixture.example.test:9443"
    vi.stubEnv("MODE", "safari-desktop")
    vi.stubEnv("VITE_SAFARI_PRIVATE_ORIGIN", origin)
    const local = createChromeStorageAreaMock()
    const session = createChromeStorageAreaMock()
    const onChanged = {
      addListener: vi.fn<(listener: chrome.storage.StorageChangeListener) => void>(),
      removeListener: vi.fn(),
    }
    vi.stubGlobal("browser", { storage: { local: local.area, session: session.area, onChanged } })
    const original = createChromeConnectionStorage()
    const reopened = createChromeConnectionStorage()
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: origin, sessionUserId: "account-a", sessionExpiresAt: Math.floor(Date.now() / 1000) + 300,
    })
    const credential = {
      backendBaseUrl: origin, userId: profile.sessionUserId,
      token: placeholderCredential(), expiresAt: profile.sessionExpiresAt,
    }
    await original.save(profile, credential, null)
    await expect(matchesStoredRemoteActivation(profile, credential)).resolves.toBe(true)
    const invalidated = vi.fn()
    const stop = reopened.watchInvalidation!(invalidated)
    vi.mocked(session.area.set).mockClear()
    const retiring = original.beginRemoteDisconnect!(profile.connectionId)
    // Safari received the storage call during the initiating gesture.
    expect(session.area.set).toHaveBeenCalledTimes(1)
    const [key, flag] = Object.entries(vi.mocked(session.area.set).mock.calls[0][0])[0]
    expect(flag).toBe(true)
    expect(local.read()[key]).toBeUndefined()
    const listener = onChanged.addListener.mock.calls[0][0]
    listener({ [key]: { newValue: flag } }, "session")
    expect(invalidated).toHaveBeenCalledExactlyOnceWith(profile.connectionId)
    listener({ [key]: { oldValue: flag } }, "session")
    expect(invalidated).toHaveBeenCalledTimes(1)
    stop()
    expect(onChanged.removeListener).toHaveBeenCalledWith(listener)
    await retiring
    await expect(reopened.isRemoteDisconnectPending!(profile.connectionId)).resolves.toBe(true)
    await expect(reopened.loadRemoteSession(profile)).resolves.toBeNull()
    await expect(matchesStoredRemoteActivation(profile, credential)).resolves.toBe(false)
    await expect(matchesStoredRemoteActivation(profile, credential, true)).resolves.toBe(true)
    await expect(matchesStoredRemoteActivation({ ...profile, connectionId: "other" }, credential, true)).resolves.toBe(false)
    await expect(original.save(profile, credential, profile.connectionId)).rejects.toThrow(/disconnecting/)
    vi.mocked(session.area.remove).mockRejectedValueOnce(new Error("cleanup interrupted"))
    await expect(reopened.clearRemoteSession(profile.connectionId)).rejects.toThrow(/interrupted/)
    await expect(reopened.isRemoteDisconnectPending!(profile.connectionId)).resolves.toBe(true)
    await reopened.clear(profile.connectionId)
    await expect(reopened.isRemoteDisconnectPending!(profile.connectionId)).resolves.toBe(false)
    await expect(matchesStoredRemoteActivation(profile, credential, true)).resolves.toBe(false)
    expect(session.read()).toEqual({})
    const next = createRemoteConnectionProfile({ ...profile, connectionId: "new-activation" })
    await reopened.save(next, credential, null)
    await original.beginRemoteDisconnect!(profile.connectionId)
    await expect(matchesStoredRemoteActivation(next, credential)).resolves.toBe(true)
    await original.clear(profile.connectionId)
    await expect(reopened.isRemoteDisconnectPending!(profile.connectionId)).resolves.toBe(false)
    await expect(matchesStoredRemoteActivation(next, credential)).resolves.toBe(true)
  })

  it("clears a newly stored token if writing the active profile fails", async () => {
    const local = createChromeStorageAreaMock()
    const session = createChromeStorageAreaMock()
    vi.mocked(local.area.set).mockRejectedValueOnce(new Error("Storage unavailable"))
    const storage = createChromeConnectionStorage(local.area, session.area)
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: "https://vault.tailnet.ts.net",
      sessionUserId: "fixture-account",
      sessionExpiresAt: 1_900_000_000,
    })
    await expect(storage.save(profile, {
      backendBaseUrl: profile.backendBaseUrl,
      userId: profile.sessionUserId,
      expiresAt: profile.sessionExpiresAt,
      token: placeholderCredential(),
    }, null)).rejects.toThrow("Storage unavailable")
    await expect(storage.load()).resolves.toBeNull()
    expect(session.read()).toEqual({})
  })

  it.each(["http://192.168.0.4:8888", "http://vault.tailnet.ts.net", "http://localhost.test"])(
    "requires TLS outside same-device API-key access (%s)", (url) => {
      expect(() => validateAuthenticatedBackendUrl(url, "local")).toThrow(/Use HTTPS/)
      expect(() => validateAuthenticatedBackendUrl(url, "remote")).toThrow(/Use HTTPS/)
    },
  )

  it("restricts the same-device exception to the API-key path", () => {
    expect(validateAuthenticatedBackendUrl("http://[::1]:8888/", "local")).toBe("http://[::1]:8888")
    expect(() => validateAuthenticatedBackendUrl("http://localhost:8888", "remote")).toThrow(/Use HTTPS/)
  })

})
