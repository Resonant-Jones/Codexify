/// <reference path="./chrome.d.ts" />

export const CONNECTION_PROFILE_VERSION = 3 as const

export type ConnectionAuthMode = "local" | "remote"

interface ConnectionProfileBase {
  version: typeof CONNECTION_PROFILE_VERSION
  connectionId: string
  backendBaseUrl: string
  selectedThreadId: number | null
  connectedAt: string
  lastVerifiedAt: string
}

export interface LocalConnectionProfile extends ConnectionProfileBase {
  authMode: "local"
  apiKey: string
  sessionUserId: null
  sessionExpiresAt: null
}

export interface RemoteConnectionProfile extends ConnectionProfileBase {
  authMode: "remote"
  apiKey: null
  sessionUserId: string
  sessionExpiresAt: number
}

export type ConnectionProfile = LocalConnectionProfile | RemoteConnectionProfile

interface ConnectionProfileInputBase {
  connectionId?: string
  backendBaseUrl: string
  selectedThreadId?: number | null
  connectedAt?: string
  lastVerifiedAt?: string
}

export interface LocalConnectionProfileInput extends ConnectionProfileInputBase {
  apiKey: string
}

export interface RemoteConnectionProfileInput extends ConnectionProfileInputBase {
  sessionUserId: string
  sessionExpiresAt: number
}

export interface RemoteSessionCredential {
  backendBaseUrl: string
  token: string
  userId: string
  expiresAt: number
}

export interface ConnectionProfileSummary {
  backendBaseUrl: string
  authMode: ConnectionAuthMode
  selectedThreadId: number | null
  connectedAt: string
  lastVerifiedAt: string
  hasStoredCredential: boolean
}

export interface OriginPermissionClient {
  request(originPattern: string): Promise<boolean>
  contains(originPattern: string): Promise<boolean>
  remove(originPattern: string): Promise<boolean>
}

export class ConnectionProfileError extends Error {
  constructor(message: string) {
    super(message)
    this.name = "ConnectionProfileError"
  }
}

function parseSupportedBackendUrl(rawValue: string): URL {
  const value = rawValue.trim()
  if (!value) {
    throw new ConnectionProfileError("Enter a Codexify backend URL.")
  }

  let url: URL
  try {
    url = new URL(value)
  } catch {
    throw new ConnectionProfileError("Enter a valid absolute backend URL.")
  }

  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new ConnectionProfileError("Only HTTP and HTTPS backend URLs are supported.")
  }
  if (url.username || url.password) {
    throw new ConnectionProfileError("Backend URLs must not contain credentials.")
  }
  if (url.search || url.hash) {
    throw new ConnectionProfileError("Backend URLs must not contain a query or fragment.")
  }

  return url
}

function normalizeSessionUserId(value: string): string {
  const normalized = value.trim()
  if (!normalized) {
    throw new ConnectionProfileError("The remote login did not return a user identity.")
  }
  return normalized
}

function normalizeSessionExpiry(value: number): number {
  if (!Number.isInteger(value) || value <= 0) {
    throw new ConnectionProfileError("The remote login returned an invalid session expiry.")
  }
  return value
}

function connectionProfileBase(
  input: ConnectionProfileInputBase,
  now: string,
): ConnectionProfileBase {
  return {
    version: CONNECTION_PROFILE_VERSION,
    connectionId: input.connectionId ?? crypto.randomUUID(),
    backendBaseUrl: normalizeBackendBaseUrl(input.backendBaseUrl),
    selectedThreadId: input.selectedThreadId ?? null,
    connectedAt: input.connectedAt ?? now,
    lastVerifiedAt: input.lastVerifiedAt ?? now,
  }
}

export function normalizeBackendBaseUrl(rawValue: string): string {
  const url = parseSupportedBackendUrl(rawValue)
  const normalizedPath = url.pathname.replace(/\/+$/u, "")
  return `${url.origin}${normalizedPath && normalizedPath !== "/" ? normalizedPath : ""}`
}

export function validateAuthenticatedBackendUrl(
  rawValue: string,
  authMode: ConnectionAuthMode,
): string {
  const endpoint = normalizeBackendBaseUrl(rawValue)
  const url = new URL(endpoint)
  const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)
  if (url.protocol !== "https:" && !(authMode === "local" && loopback)) {
    throw new ConnectionProfileError(
      "Use HTTPS for this server. HTTP is available only for same-device API-key access.",
    )
  }
  return endpoint
}

export function sameConnectionPrincipal(
  previous: ConnectionProfile | null,
  next: ConnectionProfile,
): boolean {
  if (!previous || previous.backendBaseUrl !== next.backendBaseUrl) return false
  return next.authMode === "local"
    ? previous.authMode === "local" && previous.apiKey === next.apiKey
    : previous.authMode === "remote" && previous.sessionUserId === next.sessionUserId
}

export function getBackendOrigin(rawValue: string): string {
  return new URL(normalizeBackendBaseUrl(rawValue)).origin
}

export function buildOriginPermissionPattern(rawValue: string): string {
  const url = new URL(getBackendOrigin(rawValue))
  // Chrome match patterns treat an omitted port as a wildcard.
  const port = url.port || (url.protocol === "https:" ? "443" : "80")
  return `${url.protocol}//${url.hostname}:${port}/*`
}

export function createConnectionProfile(
  input: LocalConnectionProfileInput,
  now = new Date().toISOString(),
): LocalConnectionProfile {
  const apiKey = input.apiKey.trim()
  if (!apiKey) {
    throw new ConnectionProfileError("Enter the authentication API key.")
  }

  const backendBaseUrl = validateAuthenticatedBackendUrl(input.backendBaseUrl, "local")
  return {
    ...connectionProfileBase({ ...input, backendBaseUrl }, now),
    authMode: "local",
    apiKey,
    sessionUserId: null,
    sessionExpiresAt: null,
  }
}

export function createRemoteConnectionProfile(
  input: RemoteConnectionProfileInput,
  now = new Date().toISOString(),
): RemoteConnectionProfile {
  const backendBaseUrl = validateAuthenticatedBackendUrl(input.backendBaseUrl, "remote")
  return {
    ...connectionProfileBase({ ...input, backendBaseUrl }, now),
    authMode: "remote",
    apiKey: null,
    sessionUserId: normalizeSessionUserId(input.sessionUserId),
    sessionExpiresAt: normalizeSessionExpiry(input.sessionExpiresAt),
  }
}

export function createRemoteSessionCredential(
  value: RemoteSessionCredential,
): RemoteSessionCredential {
  const token = value.token.trim()
  if (!token) {
    throw new ConnectionProfileError("The remote login did not return a session token.")
  }
  return {
    backendBaseUrl: validateAuthenticatedBackendUrl(value.backendBaseUrl, "remote"),
    token,
    userId: normalizeSessionUserId(value.userId),
    expiresAt: normalizeSessionExpiry(value.expiresAt),
  }
}

export function isRemoteSessionUsable(
  credential: RemoteSessionCredential | null,
  profile: RemoteConnectionProfile,
  nowEpochSeconds = Math.floor(Date.now() / 1000),
): credential is RemoteSessionCredential {
  return Boolean(
    credential &&
    credential.backendBaseUrl === profile.backendBaseUrl &&
    credential.userId === profile.sessionUserId &&
    credential.expiresAt === profile.sessionExpiresAt &&
    credential.expiresAt > nowEpochSeconds &&
    credential.token.trim(),
  )
}

export function serializeConnectionProfile(
  profile: ConnectionProfile,
): ConnectionProfile {
  if (profile.authMode === "local") {
    return createConnectionProfile({
      connectionId: profile.connectionId,
      backendBaseUrl: profile.backendBaseUrl,
      apiKey: profile.apiKey,
      selectedThreadId: profile.selectedThreadId,
      connectedAt: profile.connectedAt,
      lastVerifiedAt: profile.lastVerifiedAt,
    })
  }
  return createRemoteConnectionProfile({
    connectionId: profile.connectionId,
    backendBaseUrl: profile.backendBaseUrl,
    sessionUserId: profile.sessionUserId,
    sessionExpiresAt: profile.sessionExpiresAt,
    selectedThreadId: profile.selectedThreadId,
    connectedAt: profile.connectedAt,
    lastVerifiedAt: profile.lastVerifiedAt,
  })
}

function readProfileBase(record: Record<string, unknown>): (ConnectionProfileInputBase & {
  connectedAt: string
  lastVerifiedAt: string
}) | null {
  if (typeof record.backendBaseUrl !== "string") return null
  if (typeof record.connectedAt !== "string" || typeof record.lastVerifiedAt !== "string") {
    return null
  }

  const selectedThreadId = record.selectedThreadId
  if (
    selectedThreadId !== null &&
    (typeof selectedThreadId !== "number" || !Number.isInteger(selectedThreadId))
  ) {
    return null
  }

  return {
    backendBaseUrl: record.backendBaseUrl,
    selectedThreadId,
    connectedAt: record.connectedAt,
    lastVerifiedAt: record.lastVerifiedAt,
  }
}

export function deserializeConnectionProfile(value: unknown): ConnectionProfile | null {
  if (!value || typeof value !== "object") return null

  const record = value as Record<string, unknown>
  const base = readProfileBase(record)
  if (!base) return null

  try {
    const legacy = record.version === 1 || record.version === 2
    if (!legacy && (
      record.version !== CONNECTION_PROFILE_VERSION ||
      typeof record.connectionId !== "string" ||
      !record.connectionId
    )) return null

    const connectionId = typeof record.connectionId === "string" && !legacy
      ? record.connectionId
      : undefined
    // Retain the address of an older HTTP configuration so the user can
    // correct it. Connection setup and dispatch enforce the current TLS rule.
    const profile = connectionProfileBase({ ...base, connectionId }, base.connectedAt)
    if (record.version === 1 || record.authMode === "local") {
      if (typeof record.apiKey !== "string" || !record.apiKey.trim()) return null
      return {
        ...profile,
        authMode: "local",
        apiKey: record.apiKey.trim(),
        sessionUserId: null,
        sessionExpiresAt: null,
      }
    }
    if (record.authMode === "remote") {
      if (typeof record.sessionUserId !== "string") return null
      if (typeof record.sessionExpiresAt !== "number") return null
      return {
        ...profile,
        authMode: "remote",
        apiKey: null,
        sessionUserId: normalizeSessionUserId(record.sessionUserId),
        sessionExpiresAt: normalizeSessionExpiry(record.sessionExpiresAt),
        // v2 could carry a previous account's thread ID after sign-in.
        selectedThreadId: legacy ? null : profile.selectedThreadId,
      }
    }
  } catch {
    return null
  }
  return null
}

export function summarizeConnectionProfile(
  profile: ConnectionProfile,
): ConnectionProfileSummary {
  return {
    backendBaseUrl: profile.backendBaseUrl,
    authMode: profile.authMode,
    selectedThreadId: profile.selectedThreadId,
    connectedAt: profile.connectedAt,
    lastVerifiedAt: profile.lastVerifiedAt,
    hasStoredCredential: profile.authMode === "local" ? Boolean(profile.apiKey) : false,
  }
}

export const chromeOriginPermissionClient: OriginPermissionClient = {
  request(originPattern) {
    return chrome.permissions.request({ origins: [originPattern] })
  },
  contains(originPattern) {
    return chrome.permissions.contains({ origins: [originPattern] })
  },
  remove(originPattern) {
    // Earlier builds omitted the default port in their host grant.
    const legacy = originPattern.replace(/^(http:\/\/.+):80\/\*$/u, "$1/*")
      .replace(/^(https:\/\/.+):443\/\*$/u, "$1/*")
    const origins = legacy === originPattern ? [originPattern] : [originPattern, legacy]
    return chrome.permissions.remove({ origins })
  },
}
