/// <reference path="./chrome.d.ts" />

import { browserStorageArea, browserStorageChanges } from "./browserPlatform"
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
    if (!profile) {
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

  const storage: ConnectionStorage = {
    load: () => locked(readProfile),

    save: (profile, credential, expectedConnectionId) => locked(async () => {
      const current = await readProfile()
      if ((current?.connectionId ?? null) !== expectedConnectionId) {
        throw new Error("The active connection changed in another window. Reopen the companion to continue.")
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
        await sessionArea.setAccessLevel?.({ accessLevel: "TRUSTED_CONTEXTS" })
        boundSession = {
          ...createRemoteSessionCredential(credential),
          connectionId: profile.connectionId,
        }
      }
      const previous = (await sessionArea.get(CONNECTION_SESSION_STORAGE_KEY))[CONNECTION_SESSION_STORAGE_KEY]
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
      // A v1 token carries no endpoint provenance. It cannot be rebound.
      await area.remove(LEGACY_SESSION_STORAGE_KEY)
      const result = await area.get(CONNECTION_SESSION_STORAGE_KEY)
      return deserializeRemoteSession(result[CONNECTION_SESSION_STORAGE_KEY], profile)
    }),

    clearRemoteSession: (connectionId) => locked(async () => {
      const area = getSessionArea()
      if (!area) return
      const result = await area.get(CONNECTION_SESSION_STORAGE_KEY)
      if (readConnectionId(result[CONNECTION_SESSION_STORAGE_KEY]) === connectionId) {
        await area.remove(CONNECTION_SESSION_STORAGE_KEY)
      }
    }),

    updateSelectedThreadId: (selectedThreadId, connectionId) =>
      locked(() => updateProfile(connectionId, { selectedThreadId })),

    updateLastVerifiedAt: (lastVerifiedAt, connectionId) =>
      locked(() => updateProfile(connectionId, { lastVerifiedAt })),

    clear: (connectionId) => locked(async () => {
      const profile = await readProfile()
      if (profile?.connectionId !== connectionId) return
      await getSessionArea()?.remove([CONNECTION_SESSION_STORAGE_KEY, LEGACY_SESSION_STORAGE_KEY])
      await getLocalArea().remove(profileKeys)
    }),
  }

  if (!suppliedLocalArea && !suppliedSessionArea) {
    storage.watchInvalidation = (onInvalidate) => {
      const changes = browserStorageChanges()
      if (!changes) throw new Error("Extension storage change monitoring is unavailable.")
      const listener: Parameters<typeof changes.addListener>[0] = (items, area) => {
        if (area !== "local" && area !== "session") return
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
