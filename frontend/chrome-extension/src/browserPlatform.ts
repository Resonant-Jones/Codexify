/// <reference path="./chrome.d.ts" />

import {
  buildOriginPermissionPattern,
  chromeOriginPermissionClient,
  type OriginPermissionClient,
} from "./connectionProfile"

export function isPrivateSafariDesktop(): boolean {
  return import.meta.env.MODE === "safari-desktop"
}

export function privateSafariOrigin(): string | null {
  return isPrivateSafariDesktop() ? import.meta.env.VITE_SAFARI_PRIVATE_ORIGIN || null : null
}

export function browserSurface(): "side-panel" | "popup" {
  return import.meta.env.MODE === "safari" || isPrivateSafariDesktop() ? "popup" : "side-panel"
}

export function browserConnectionBlockReason(): string | null {
  if (isPrivateSafariDesktop()) {
    if (!privateSafariOrigin()) return "No private HTTPS server was configured for this Safari build."
    if (!browserStorageArea("local") || !browserStorageArea("session")) {
      return "Separate trusted extension session storage is required to connect in Safari."
    }
    if (typeof globalThis.navigator?.locks?.request !== "function" || !browserStorageChanges()) {
      return "Safari cannot coordinate connection changes between open popups."
    }
    const grants = globalThis.browser?.permissions
    if (typeof grants?.request !== "function" || typeof grants.contains !== "function" ||
        typeof grants.remove !== "function" || typeof grants.getAll !== "function" ||
        typeof grants.onRemoved?.addListener !== "function" || typeof grants.onRemoved.removeListener !== "function") {
      return "Safari website permission controls are unavailable."
    }
    return null
  }
  return browserSurface() === "popup"
    ? "Live connections in Safari require separate authorization."
    : null
}

export async function requirePrivateSafariSessionStorage(): Promise<void> {
  const reason = browserConnectionBlockReason()
  if (reason) throw new Error(reason)
  const session = browserStorageArea("session")
  if (!privateSafariOrigin() || !browserStorageArea("local") || !session?.setAccessLevel) {
    throw new Error("Separate trusted extension session storage is required to connect in Safari.")
  }
  await session.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" })
}

function browserStorage() {
  return browserSurface() === "popup" ? globalThis.browser?.storage : globalThis.chrome?.storage
}

export function browserStorageArea(name: "local" | "session"): chrome.storage.StorageArea | undefined {
  const storage = browserStorage()
  const area = storage?.[name]
  if (!area || typeof area.get !== "function" || typeof area.set !== "function" ||
      typeof area.remove !== "function") return undefined
  if (name === "session" && (area === storage?.local ||
      (browserSurface() === "popup" && typeof area.setAccessLevel !== "function"))) return undefined
  return area
}

export function browserStorageChanges(): typeof chrome.storage.onChanged | undefined {
  const changes = browserStorage()?.onChanged
  return typeof changes?.addListener === "function" && typeof changes.removeListener === "function"
    ? changes
    : undefined
}

export function watchPrivateSafariPermissionLoss(listener: () => void): () => void {
  const event = isPrivateSafariDesktop() && globalThis.browser?.permissions?.onRemoved
  if (!event || typeof event.addListener !== "function" || typeof event.removeListener !== "function") {
    return () => {}
  }
  // This build supports only one grant. Invalidate if Safari withdraws any site access.
  const onRemoved = (removed: chrome.permissions.Permissions) => {
    if (removed.origins?.length || removed.permissions?.includes("storage")) listener()
  }
  event.addListener(onRemoved)
  return () => event.removeListener(onRemoved)
}

async function accessOrigin(method: keyof OriginPermissionClient, pattern: string): Promise<boolean> {
  if (browserSurface() === "side-panel") {
    return typeof globalThis.chrome?.permissions?.[method] === "function" &&
      chromeOriginPermissionClient[method](pattern)
  }
  const origin = privateSafariOrigin()
  const grants = globalThis.browser?.permissions
  if (!origin || pattern !== buildOriginPermissionPattern(origin) || !grants?.[method]) return false
  // Safari's grant is for a hostname. Accept callers only for the compiled origin, including port.
  const host = `https://${new URL(origin).hostname}/*`
  if (method !== "remove" && browserConnectionBlockReason()) return false
  try {
    if (method === "remove") {
      await grants.remove({ origins: [host] })
      // remove() can return false for an already-absent grant. Verify Safari's effective state.
      const [stillGranted, inventory] = await Promise.all([
        grants.contains({ origins: [host] }), grants.getAll(),
      ])
      // A single-host build should now have zero origins. A broader grant also fails this check.
      return stillGranted === false && inventory.origins?.length === 0
    }
    // Keep request() synchronous with the initiating click until Safari has shown its consent UI.
    if (!(await grants[method]({ origins: [host] }))) return false
    const inventory = await grants.getAll()
    return inventory.origins?.length === 1 && inventory.origins[0] === host &&
      inventory.permissions?.length === 1 && inventory.permissions[0] === "storage"
  } catch {
    return false
  }
}

export const browserOriginPermissionClient: OriginPermissionClient = {
  request: (pattern) => accessOrigin("request", pattern),
  contains: (pattern) => accessOrigin("contains", pattern),
  remove: (pattern) => accessOrigin("remove", pattern),
}

export function fitPopupToVisualViewport(window: Window): void {
  const viewport = window.visualViewport
  if (!viewport) return

  const style = window.document.documentElement.style
  const updateHeight = (): void => {
    // A keyboard can shrink the visible viewport without resizing the layout viewport.
    if (viewport.scale === 1 && viewport.height > 0 && viewport.height < window.innerHeight) {
      style.setProperty("--popup-visible-height", `${viewport.height}px`)
    } else {
      style.removeProperty("--popup-visible-height")
    }
  }
  viewport.addEventListener("resize", updateHeight)
  window.addEventListener("resize", updateHeight)
  updateHeight()
}
