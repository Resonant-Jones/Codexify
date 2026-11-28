/// <reference path="./chrome.d.ts" />

import { chromeOriginPermissionClient, type OriginPermissionClient } from "./connectionProfile"

export function browserSurface(): "side-panel" | "popup" {
  return import.meta.env.MODE === "safari" ? "popup" : "side-panel"
}

export function browserConnectionBlockReason(): string | null {
  return browserSurface() === "popup"
    ? "Live connections in Safari require separate authorization."
    : null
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

function supportsChromeHostPermission(method: keyof typeof chrome.permissions): boolean {
  // Safari host access is deferred along with its live credential authorization.
  return browserSurface() === "side-panel" && typeof globalThis.chrome?.permissions?.[method] === "function"
}

export const browserOriginPermissionClient: OriginPermissionClient = {
  async request(pattern) {
    return supportsChromeHostPermission("request") && chromeOriginPermissionClient.request(pattern)
  },
  async contains(pattern) {
    return supportsChromeHostPermission("contains") && chromeOriginPermissionClient.contains(pattern)
  },
  async remove(pattern) {
    return supportsChromeHostPermission("remove") && chromeOriginPermissionClient.remove(pattern)
  },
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
