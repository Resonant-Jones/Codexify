import { afterEach, describe, expect, it, vi } from "vitest"
import {
  browserConnectionBlockReason,
  browserOriginPermissionClient,
  browserStorageArea,
  browserStorageChanges,
  browserSurface,
  fitPopupToVisualViewport,
} from "../browserPlatform"
import { createChromeConnectionStorage } from "../chromeStorage"
import { buildOriginPermissionPattern, createRemoteConnectionProfile } from "../connectionProfile"

const pattern = buildOriginPermissionPattern("https://private.example.test")

function storageArea() {
  return {
    get: vi.fn(async () => ({})),
    set: vi.fn(async () => undefined),
    remove: vi.fn(async () => undefined),
    setAccessLevel: vi.fn(async () => undefined),
  }
}

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe("Browser Companion platform", () => {
  it("preserves Chrome's exact grant and legacy default-port cleanup", async () => {
    const permissions = {
      request: vi.fn(async () => true),
      contains: vi.fn(async () => true),
      remove: vi.fn(async () => true),
    }
    const local = storageArea()
    vi.stubGlobal("chrome", { permissions, storage: { local } })
    vi.stubGlobal("browser", { storage: { local: storageArea() } })

    expect(browserSurface()).toBe("side-panel")
    expect(browserConnectionBlockReason()).toBeNull()
    expect(browserStorageArea("local")).toBe(local)
    await expect(browserOriginPermissionClient.request(pattern)).resolves.toBe(true)
    await expect(browserOriginPermissionClient.contains(pattern)).resolves.toBe(true)
    await expect(browserOriginPermissionClient.remove(pattern)).resolves.toBe(true)
    expect(permissions.request).toHaveBeenCalledWith({ origins: ["https://private.example.test:443/*"] })
    expect(permissions.contains).toHaveBeenCalledWith({ origins: ["https://private.example.test:443/*"] })
    expect(permissions.remove).toHaveBeenCalledWith({
      origins: ["https://private.example.test:443/*", "https://private.example.test/*"],
    })
  })

  it("fails closed when the extension namespace is unavailable", async () => {
    vi.stubGlobal("chrome", undefined)

    expect(browserStorageArea("local")).toBeUndefined()
    expect(browserStorageChanges()).toBeUndefined()
    await expect(browserOriginPermissionClient.request(pattern)).resolves.toBe(false)
    await expect(browserOriginPermissionClient.contains(pattern)).resolves.toBe(false)
    await expect(browserOriginPermissionClient.remove(pattern)).resolves.toBe(false)
  })

  it("uses Safari's storage namespace while leaving browser grants disabled", async () => {
    vi.stubEnv("MODE", "safari")
    const local = storageArea()
    const session = storageArea()
    const onChanged = { addListener: vi.fn(), removeListener: vi.fn() }
    const request = vi.fn(async () => true)
    const contains = vi.fn(async () => true)
    const remove = vi.fn(async () => true)
    const permissions = { request, contains, remove }
    vi.stubGlobal("browser", { permissions, storage: { local, session, onChanged } })
    vi.stubGlobal("chrome", { permissions, storage: { local: storageArea() } })

    expect(browserSurface()).toBe("popup")
    expect(browserConnectionBlockReason()).toMatch(/separate authorization/)
    expect(browserStorageArea("local")).toBe(local)
    expect(browserStorageArea("session")).toBe(session)
    expect(browserStorageChanges()).toBe(onChanged)
    await expect(browserOriginPermissionClient.request(pattern)).resolves.toBe(false)
    await expect(browserOriginPermissionClient.contains(pattern)).resolves.toBe(false)
    await expect(browserOriginPermissionClient.remove(pattern)).resolves.toBe(false)
    expect(request).not.toHaveBeenCalled()
    expect(contains).not.toHaveBeenCalled()
    expect(remove).not.toHaveBeenCalled()
  })

  it("requires trusted, separate Safari session storage before accepting a remote token", async () => {
    vi.stubEnv("MODE", "safari")
    const local = storageArea()
    const browserStorage = {
      local,
      session: undefined as Partial<chrome.storage.StorageArea> | undefined,
    }
    vi.stubGlobal("browser", { storage: browserStorage })
    vi.stubGlobal("chrome", { storage: { session: storageArea() } })
    const credential = {
      backendBaseUrl: "https://private.example.test",
      token: ["unit", "session", "token"].join("-"),
      userId: "test-user",
      expiresAt: 1_900_000_000,
    }
    const profile = createRemoteConnectionProfile({
      backendBaseUrl: credential.backendBaseUrl,
      sessionUserId: credential.userId,
      sessionExpiresAt: credential.expiresAt,
    })
    const storage = createChromeConnectionStorage()
    for (const session of [undefined, local, { ...storageArea(), setAccessLevel: undefined }]) {
      browserStorage.session = session
      await expect(storage.loadRemoteSession(profile)).resolves.toBeNull()
      await expect(storage.save(profile, credential, null)).rejects.toThrow(/separate extension session storage/i)
    }
    expect(local.set).not.toHaveBeenCalled()
  })

  it("fits the popup to a keyboard-shortened visual viewport and restores normal sizing", () => {
    const popupDocument = document.implementation.createHTMLDocument()
    const viewport = Object.assign(new EventTarget(), { height: 650, scale: 1 })
    const popupWindow = Object.assign(new EventTarget(), {
      document: popupDocument,
      innerHeight: 650,
      visualViewport: viewport,
    })
    fitPopupToVisualViewport(popupWindow as unknown as Window)
    const style = popupDocument.documentElement.style
    expect(style.getPropertyValue("--popup-visible-height")).toBe("")

    viewport.height = 310
    viewport.dispatchEvent(new Event("resize"))
    expect(style.getPropertyValue("--popup-visible-height")).toBe("310px")

    viewport.scale = 2
    viewport.dispatchEvent(new Event("resize"))
    expect(style.getPropertyValue("--popup-visible-height")).toBe("")

    viewport.scale = 1
    viewport.height = 650
    viewport.dispatchEvent(new Event("resize"))
    expect(style.getPropertyValue("--popup-visible-height")).toBe("")
  })
})
