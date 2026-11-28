/// <reference path="./chrome.d.ts" />

import type { CompletionReceipt } from "./codexifyExtensionApi"
import {
  browserStorageArea, browserStorageChanges, isPrivateSafariDesktop, privateSafariOrigin,
} from "./browserPlatform"
import {
  createRemoteSessionCredential,
  deserializeConnectionProfile,
  isRemoteSessionUsable,
  serializeConnectionProfile,
  type ConnectionProfile,
  type RemoteConnectionProfile,
  type RemoteSessionCredential,
} from "./connectionProfile"

export const CONNECTION_PROFILE_STORAGE_KEY = "codexify.connection-profile.v3"
export const LEGACY_CONNECTION_PROFILE_STORAGE_KEY = "codexify.connection-profile.v1"
export const CONNECTION_SESSION_STORAGE_KEY = "codexify.connection-session.v2"
const PREVIOUS_PROFILE_STORAGE_KEY = "codexify.connection-profile.v2"
const LEGACY_SESSION_STORAGE_KEY = "codexify.connection-session.v1"
const DISCONNECT_MARKER_PREFIX = "codexify.disconnecting."

function disconnectKey(connectionId: string): string {
  return DISCONNECT_MARKER_PREFIX + connectionId
}

export interface ChromeStorageAreaLike {
  get(keys?: string | string[] | Record<string, unknown> | null): Promise<Record<string, unknown>>
  set(items: Record<string, unknown>): Promise<void>
  remove(keys: string | string[]): Promise<void>
  setAccessLevel?(options: { accessLevel: "TRUSTED_CONTEXTS" }): Promise<void>
}

export interface ConnectionStorage {
  load(): Promise<ConnectionProfile | null>
  save(
    profile: ConnectionProfile,
    credential: RemoteSessionCredential | null,
    expectedConnectionId: string | null,
  ): Promise<void>
  loadRemoteSession(profile: RemoteConnectionProfile): Promise<RemoteSessionCredential | null>
  loadPendingReceipt?(profile: RemoteConnectionProfile, threadId: number): Promise<CompletionReceipt | null>
  savePendingReceipt?(profile: RemoteConnectionProfile, receipt: CompletionReceipt): Promise<void>
  clearPendingReceipt?(profile: RemoteConnectionProfile, receipt: CompletionReceipt): Promise<void>
  beginRemoteDisconnect?(connectionId: string): Promise<void>
  isRemoteDisconnectPending?(connectionId: string): Promise<boolean>
  clearRemoteSession(connectionId: string): Promise<void>
  updateSelectedThreadId(selectedThreadId: number | null, connectionId: string): Promise<void>
  updateLastVerifiedAt(lastVerifiedAt: string, connectionId: string): Promise<void>
  clear(connectionId: string): Promise<void>
  watchInvalidation?(onInvalidate: (connectionId: string) => void): () => void
}

function readConnectionId(value: unknown): string | null {
  if (!value || typeof value !== "object") return null
  const id = (value as Record<string, unknown>).connectionId
  return typeof id === "string" ? id : null
}

function deserializeRemoteSession(
  value: unknown,
  profile: RemoteConnectionProfile,
): RemoteSessionCredential | null {
  if (readConnectionId(value) !== profile.connectionId) return null
  const record = value as Record<string, unknown>
  if (
    typeof record.backendBaseUrl !== "string" ||
    typeof record.token !== "string" ||
    typeof record.userId !== "string" ||
    typeof record.expiresAt !== "number"
  ) return null

  try {
    const credential = createRemoteSessionCredential({
      backendBaseUrl: record.backendBaseUrl,
      token: record.token,
      userId: record.userId,
      expiresAt: record.expiresAt,
    })
    return isRemoteSessionUsable(credential, profile, 0) ? credential : null
  } catch {
    return null
  }
}

function matchesRemoteProfile(stored: unknown, profile: RemoteConnectionProfile): boolean {
  const active = stored as Partial<RemoteConnectionProfile> | undefined
  return active?.version === profile.version && active.authMode === "remote" &&
    active.connectionId === profile.connectionId && active.backendBaseUrl === profile.backendBaseUrl &&
    active.sessionUserId === profile.sessionUserId && active.sessionExpiresAt === profile.sessionExpiresAt
}

type PendingReceipt = Pick<CompletionReceipt, "threadId" | "requestId" | "taskId" | "turnId" | "acceptanceStatus">

function pendingReceipt(value: unknown): PendingReceipt | null {
  if (!value || typeof value !== "object") return null
  const { threadId, requestId, taskId, turnId, acceptanceStatus } = value as Partial<PendingReceipt>
  const validId = (id: unknown): id is string =>
    typeof id === "string" && id.length > 0 && id.length <= 256 && id.trim() === id
  if (typeof threadId !== "number" || !Number.isSafeInteger(threadId) || threadId <= 0 ||
      !validId(taskId) || !validId(requestId) || !validId(turnId) || !validId(acceptanceStatus)) return null
  return { threadId, requestId, taskId, turnId, acceptanceStatus }
}

function sameAttempt(left: PendingReceipt, right: PendingReceipt): boolean {
  return left.threadId === right.threadId && left.requestId === right.requestId &&
    left.taskId === right.taskId && left.turnId === right.turnId
}

// Check the current activation without migrating records or touching credential custody.
export async function matchesStoredRemoteActivation(
  profile: RemoteConnectionProfile,
  credential: RemoteSessionCredential,
  allowDisconnect = false,
): Promise<boolean> {
  const local = browserStorageArea("local")
  const session = browserStorageArea("session")
  if (!local || !session || local === session || !isRemoteSessionUsable(credential, profile)) return false
  const marker = disconnectKey(profile.connectionId)
  const [metadata, custody] = await Promise.all([
    local.get(CONNECTION_PROFILE_STORAGE_KEY), session.get([CONNECTION_SESSION_STORAGE_KEY, marker]),
  ])
  if (!allowDisconnect && custody[marker] !== undefined) return false
  if (!matchesRemoteProfile(metadata[CONNECTION_PROFILE_STORAGE_KEY], profile)) return false
  const bound = deserializeRemoteSession(custody[CONNECTION_SESSION_STORAGE_KEY], profile)
  return bound?.token === credential.token
}

export function createChromeConnectionStorage(
  suppliedLocalArea?: ChromeStorageAreaLike,
  suppliedSessionArea?: ChromeStorageAreaLike,
): ConnectionStorage {
  const getLocalArea = (): ChromeStorageAreaLike => {
    const area = suppliedLocalArea ?? browserStorageArea("local")
    if (!area) throw new Error("Extension-local storage is unavailable.")
    return area
  }
  const getSessionArea = (): ChromeStorageAreaLike | undefined => {
    const area = suppliedSessionArea ?? browserStorageArea("session")
    return area === (suppliedLocalArea ?? browserStorageArea("local")) ? undefined : area
  }
  const legacyProfileKeys = [PREVIOUS_PROFILE_STORAGE_KEY, LEGACY_CONNECTION_PROFILE_STORAGE_KEY]
  const profileKeys = [CONNECTION_PROFILE_STORAGE_KEY, ...legacyProfileKeys]

  // Serialize migration, activation, and guarded writes across extension views.
  let pending: Promise<unknown> = Promise.resolve()
  async function locked<T>(operation: () => Promise<T>): Promise<T> {
    if (navigator.locks) return navigator.locks.request(CONNECTION_PROFILE_STORAGE_KEY, operation)
    const result = pending.then(operation)
    pending = result.catch(() => undefined)
    return result
  }

  async function readProfile(): Promise<ConnectionProfile | null> {
    const area = getLocalArea()
    const values = await area.get(profileKeys)
    const sourceKey = profileKeys.find((key) => values[key] !== undefined)
    if (!sourceKey) return null
    const profile = deserializeConnectionProfile(values[sourceKey])
    if (!profile || (isPrivateSafariDesktop() &&
        (profile.authMode !== "remote" || profile.backendBaseUrl !== privateSafariOrigin()))) {
      if (isPrivateSafariDesktop()) {
        await getSessionArea()?.remove([CONNECTION_SESSION_STORAGE_KEY, LEGACY_SESSION_STORAGE_KEY])
      }
      await area.remove(profileKeys)
      return null
    }
    if (sourceKey !== CONNECTION_PROFILE_STORAGE_KEY) {
      await area.setAccessLevel?.({ accessLevel: "TRUSTED_CONTEXTS" })
      await area.set({ [CONNECTION_PROFILE_STORAGE_KEY]: profile })
      await area.remove(legacyProfileKeys)
    }
    return profile
  }

  async function updateProfile(
    connectionId: string,
    update: Partial<Pick<ConnectionProfile, "selectedThreadId" | "lastVerifiedAt">>,
  ): Promise<void> {
    const profile = await readProfile()
    if (profile?.connectionId === connectionId) {
      await getLocalArea().set({ [CONNECTION_PROFILE_STORAGE_KEY]: { ...profile, ...update } })
    }
  }

  // Store only the accepted attempt IDs alongside their session. Replacing or
  // revoking that activation drops the observations together with its credential.
  async function readPendingReceipts(profile: RemoteConnectionProfile) {
    const area = getSessionArea()
    if (!isPrivateSafariDesktop() || profile.backendBaseUrl !== privateSafariOrigin() ||
        !area?.setAccessLevel || typeof navigator.locks?.request !== "function") return null
    await area.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" })
    const marker = disconnectKey(profile.connectionId)
    const [metadata, custody] = await Promise.all([
      getLocalArea().get(CONNECTION_PROFILE_STORAGE_KEY), area.get([CONNECTION_SESSION_STORAGE_KEY, marker]),
    ])
    if (custody[marker] !== undefined) return null
    const record = custody[CONNECTION_SESSION_STORAGE_KEY] as Record<string, unknown> | undefined
    if (!record || !matchesRemoteProfile(metadata[CONNECTION_PROFILE_STORAGE_KEY], profile) ||
        !isRemoteSessionUsable(deserializeRemoteSession(record, profile), profile)) return null
    const receipts = Array.isArray(record.pendingReceipts)
      ? record.pendingReceipts.map(pendingReceipt).filter((value): value is PendingReceipt => value !== null)
      : []
    return { area, record, receipts }
  }

  async function clearSession(connectionId: string): Promise<void> {
    const area = getSessionArea()
    if (!area) return
    const result = await area.get(CONNECTION_SESSION_STORAGE_KEY)
    if (readConnectionId(result[CONNECTION_SESSION_STORAGE_KEY]) === connectionId) {
      await area.remove(CONNECTION_SESSION_STORAGE_KEY)
    }
    // Only remove the marker after its credential is gone. A failed removal
    // leaves the activation retired for the next popup.
    if (isPrivateSafariDesktop()) await area.remove(disconnectKey(connectionId))
  }

  const storage: ConnectionStorage = {
    load: () => locked(readProfile),

    save: (profile, credential, expectedConnectionId) => locked(async () => {
      const current = await readProfile()
      if ((current?.connectionId ?? null) !== expectedConnectionId) {
        throw new Error("The active connection changed in another window. Reopen the companion to continue.")
      }
      if (isPrivateSafariDesktop() &&
          (profile.authMode !== "remote" || profile.backendBaseUrl !== privateSafariOrigin())) {
        throw new Error("This Safari extension supports only account sessions on its configured private server.")
      }
      const serialized = serializeConnectionProfile(profile)
      const localArea = getLocalArea()
      const sessionArea = getSessionArea()
      if (!sessionArea) {
        throw new Error("Separate extension session storage is required to save a connection.")
      }
      await localArea.setAccessLevel?.({ accessLevel: "TRUSTED_CONTEXTS" })
      let boundSession: unknown
      if (profile.authMode === "remote") {
        if (!isRemoteSessionUsable(credential, profile)) {
          throw new Error("The session does not match the selected server and account.")
        }
        if (isPrivateSafariDesktop() && !sessionArea.setAccessLevel) {
          throw new Error("Trusted extension session storage is unavailable.")
        }
        await sessionArea.setAccessLevel?.({ accessLevel: "TRUSTED_CONTEXTS" })
        boundSession = {
          ...createRemoteSessionCredential(credential),
          connectionId: profile.connectionId,
        }
      }
      const marker = disconnectKey(profile.connectionId)
      const prior = await sessionArea.get([CONNECTION_SESSION_STORAGE_KEY, marker])
      if (isPrivateSafariDesktop() && prior[marker] !== undefined) {
        throw new Error("This connection is disconnecting. Sign in with a new session.")
      }
      const previous = prior[CONNECTION_SESSION_STORAGE_KEY]
      await sessionArea.remove(LEGACY_SESSION_STORAGE_KEY)
      if (boundSession) {
        await sessionArea.set({ [CONNECTION_SESSION_STORAGE_KEY]: boundSession })
      } else {
        await sessionArea.remove(CONNECTION_SESSION_STORAGE_KEY)
      }
      try {
        await localArea.set({ [CONNECTION_PROFILE_STORAGE_KEY]: serialized })
      } catch (error) {
        if (previous !== undefined) {
          await sessionArea.set({ [CONNECTION_SESSION_STORAGE_KEY]: previous })
        } else {
          await sessionArea.remove(CONNECTION_SESSION_STORAGE_KEY)
        }
        throw error
      }
    }),

    loadRemoteSession: (profile) => locked(async () => {
      const area = getSessionArea()
      if (!area) return null
      if (isPrivateSafariDesktop()) {
        if (profile.backendBaseUrl !== privateSafariOrigin() || !area.setAccessLevel) return null
        await area.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" })
      }
      // A v1 token carries no endpoint provenance. It cannot be rebound.
      await area.remove(LEGACY_SESSION_STORAGE_KEY)
      const marker = disconnectKey(profile.connectionId)
      const result = await area.get([CONNECTION_SESSION_STORAGE_KEY, marker])
      if (isPrivateSafariDesktop() && result[marker] !== undefined) return null
      return deserializeRemoteSession(result[CONNECTION_SESSION_STORAGE_KEY], profile)
    }),

    loadPendingReceipt: (profile, threadId) => locked(async () => {
      const pending = await readPendingReceipts(profile)
      const receipt = pending?.receipts.find((item) => item.threadId === threadId)
      return receipt ? { ...receipt, messagesUrl: null, traceUrl: null, acceptanceWarnings: [] } : null
    }),

    savePendingReceipt: (profile, receipt) => locked(async () => {
      const ids = pendingReceipt(receipt)
      const pending = ids && await readPendingReceipts(profile)
      if (!ids || !pending) throw new Error("The accepted attempt could not be saved for this session.")
      const receipts = [ids, ...pending.receipts.filter((item) => !sameAttempt(item, ids))]
      await pending.area.set({
        [CONNECTION_SESSION_STORAGE_KEY]: { ...pending.record, pendingReceipts: receipts },
      })
    }),

    clearPendingReceipt: (profile, receipt) => locked(async () => {
      const pending = await readPendingReceipts(profile)
      if (!pending || !pending.receipts.some((item) => sameAttempt(item, receipt))) return
      await pending.area.set({
        [CONNECTION_SESSION_STORAGE_KEY]: {
          ...pending.record, pendingReceipts: pending.receipts.filter((item) => !sameAttempt(item, receipt)),
        },
      })
    }),

    beginRemoteDisconnect: async (connectionId) => {
      if (!isPrivateSafariDesktop()) return
      const area = getSessionArea()
      if (!area?.setAccessLevel) throw new Error("Trusted session storage is unavailable.")
      // Issue the session write during the disconnect gesture, before waiting
      // for a lock, network logout or host revocation. It contains no secret.
      await area.set({ [disconnectKey(connectionId)]: true })
    },

    isRemoteDisconnectPending: async (connectionId) => {
      if (!isPrivateSafariDesktop()) return false
      const area = getSessionArea()
      if (!area?.setAccessLevel) throw new Error("Trusted session storage is unavailable.")
      const key = disconnectKey(connectionId)
      return (await area.get(key))[key] !== undefined
    },

    clearRemoteSession: (connectionId) => locked(() => clearSession(connectionId)),

    updateSelectedThreadId: (selectedThreadId, connectionId) =>
      locked(() => updateProfile(connectionId, { selectedThreadId })),

    updateLastVerifiedAt: (lastVerifiedAt, connectionId) =>
      locked(() => updateProfile(connectionId, { lastVerifiedAt })),

    clear: (connectionId) => locked(async () => {
      const profile = await readProfile()
      if (isPrivateSafariDesktop()) await clearSession(connectionId)
      if (profile?.connectionId !== connectionId) return
      if (isPrivateSafariDesktop()) {
        await getSessionArea()?.remove(LEGACY_SESSION_STORAGE_KEY)
      } else {
        await getSessionArea()?.remove([CONNECTION_SESSION_STORAGE_KEY, LEGACY_SESSION_STORAGE_KEY])
      }
      await getLocalArea().remove(profileKeys)
    }),
  }

  if (!suppliedLocalArea && !suppliedSessionArea) {
    storage.watchInvalidation = (onInvalidate) => {
      const changes = browserStorageChanges()
      if (!changes) throw new Error("Extension storage change monitoring is unavailable.")
      const listener: Parameters<typeof changes.addListener>[0] = (items, area) => {
        if (area !== "local" && area !== "session") return
        if (area === "session" && isPrivateSafariDesktop()) {
          for (const [key, change] of Object.entries(items)) {
            if (key.startsWith(DISCONNECT_MARKER_PREFIX) && change.newValue === true && change.oldValue !== true) {
              onInvalidate(key.slice(DISCONNECT_MARKER_PREFIX.length))
            }
          }
        }
        const key = area === "local" ? CONNECTION_PROFILE_STORAGE_KEY : CONNECTION_SESSION_STORAGE_KEY
        const change = items[key]
        const previous = readConnectionId(change?.oldValue)
        if (previous && previous !== readConnectionId(change?.newValue)) onInvalidate(previous)
      }
      changes.addListener(listener)
      return () => changes.removeListener(listener)
    }
  }

  return storage
}

export const chromeConnectionStorage = createChromeConnectionStorage()
