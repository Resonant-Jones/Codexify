import { afterEach, describe, expect, it, vi } from "vitest"
import {
  browserConnectionBlockReason,
  browserOriginPermissionClient,
  browserStorageArea,
  browserStorageChanges,
  browserSurface,
  fitPopupToVisualViewport,
  isPrivateSafariDesktop,
  privateSafariOrigin,
  requirePrivateSafariSessionStorage,
  watchPrivateSafariPermissionLoss,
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

const desktopOrigin = "https://private.example.test:9443"
const desktopHost = "https://private.example.test/*"

function desktopFixture() {
  vi.stubEnv("MODE", "safari-desktop")
  vi.stubEnv("VITE_SAFARI_PRIVATE_ORIGIN", desktopOrigin)
  const inventory = { origins: [desktopHost], permissions: ["storage"] }
  const permissions = {
    request: vi.fn(async () => true),
    contains: vi.fn(async () => true),
    remove: vi.fn(async () => true),
    getAll: vi.fn(async () => inventory),
    onRemoved: { addListener: vi.fn(), removeListener: vi.fn() },
  }
  const storage = { local: storageArea(), session: storageArea(), onChanged: { addListener: vi.fn(), removeListener: vi.fn() } }
  vi.stubGlobal("navigator", { locks: { request: vi.fn() } })
  vi.stubGlobal("browser", { permissions, storage })
  return { inventory, permissions, storage }
}

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe("Browser Companion platform", () => {
  it("enables only the explicitly configured desktop build with distinct trusted session storage", async () => {
    const { storage } = desktopFixture()
    expect(isPrivateSafariDesktop()).toBe(true)
    expect(browserSurface()).toBe("popup")
    expect(privateSafariOrigin()).toBe(desktopOrigin)
    expect(browserConnectionBlockReason()).toBeNull()
    await requirePrivateSafariSessionStorage()
    expect(storage.session.setAccessLevel).toHaveBeenCalledWith({ accessLevel: "TRUSTED_CONTEXTS" })

    storage.session.setAccessLevel.mockRejectedValueOnce(new Error("denied"))
    await expect(requirePrivateSafariSessionStorage()).rejects.toThrow("denied")
    storage.session = storage.local
    expect(browserConnectionBlockReason()).toMatch(/separate trusted/i)
    await expect(requirePrivateSafariSessionStorage()).rejects.toThrow(/separate trusted/i)

    vi.stubEnv("VITE_SAFARI_PRIVATE_ORIGIN", "")
    expect(privateSafariOrigin()).toBeNull()
    expect(browserConnectionBlockReason()).toMatch(/no private HTTPS server/i)
    vi.stubEnv("MODE", "safari")
    vi.stubEnv("VITE_SAFARI_PRIVATE_ORIGIN", desktopOrigin)
    expect(isPrivateSafariDesktop()).toBe(false)
    expect(privateSafariOrigin()).toBeNull()
    expect(browserConnectionBlockReason()).toMatch(/separate authorization/)
  })

  it("maps the pinned port to one optional host and rejects any unexpected effective grant", async () => {
    const { inventory, permissions } = desktopFixture()
    const exact = buildOriginPermissionPattern(desktopOrigin)
    for (const wrong of [pattern, "http://private.example.test:9443/*", "https://other.example.test:9443/*"]) {
      await expect(browserOriginPermissionClient.request(wrong)).resolves.toBe(false)
      await expect(browserOriginPermissionClient.contains(wrong)).resolves.toBe(false)
      await expect(browserOriginPermissionClient.remove(wrong)).resolves.toBe(false)
    }
    expect(permissions.request).not.toHaveBeenCalled()
    expect(permissions.contains).not.toHaveBeenCalled()
    expect(permissions.remove).not.toHaveBeenCalled()
    await expect(browserOriginPermissionClient.request(exact)).resolves.toBe(true)
    expect(permissions.request).toHaveBeenCalledWith({ origins: [desktopHost] })
    await expect(browserOriginPermissionClient.contains(exact)).resolves.toBe(true)
    expect(permissions.contains).toHaveBeenCalledWith({ origins: [desktopHost] })
    permissions.request.mockResolvedValueOnce(false)
    await expect(browserOriginPermissionClient.request(exact)).resolves.toBe(false)
    permissions.getAll.mockRejectedValueOnce(new Error("unavailable"))
    await expect(browserOriginPermissionClient.contains(exact)).resolves.toBe(false)
    inventory.permissions.push("history")
    await expect(browserOriginPermissionClient.contains(exact)).resolves.toBe(false)
    inventory.permissions.pop()
    inventory.origins.push("<all_urls>")
    await expect(browserOriginPermissionClient.contains(exact)).resolves.toBe(false)
    await expect(browserOriginPermissionClient.remove(exact)).resolves.toBe(false)
    expect(permissions.remove).toHaveBeenCalledWith({ origins: [desktopHost] })
  })

  it("confirms grant removal through Safari's effective host check and empty origin inventory", async () => {
    const { inventory, permissions } = desktopFixture()
    const exact = buildOriginPermissionPattern(desktopOrigin)
    // The removal operation reports success but Safari still has the selected grant.
    await expect(browserOriginPermissionClient.remove(exact)).resolves.toBe(false)
    permissions.contains.mockResolvedValue(false)
    inventory.origins.splice(0, 1, "https://*/*")
    await expect(browserOriginPermissionClient.remove(exact)).resolves.toBe(false)
    inventory.origins.length = 0
    permissions.getAll.mockRejectedValueOnce(new Error("unavailable"))
    await expect(browserOriginPermissionClient.remove(exact)).resolves.toBe(false)
    permissions.contains.mockResolvedValueOnce(true)
    await expect(browserOriginPermissionClient.remove(exact)).resolves.toBe(false)
    await expect(browserOriginPermissionClient.remove(exact)).resolves.toBe(true)
    // An already-absent host may make remove() return false.
    permissions.remove.mockResolvedValueOnce(false)
    await expect(browserOriginPermissionClient.remove(exact)).resolves.toBe(true)
  })

  it("blocks private sessions and grant requests without cross-popup locking or invalidation", async () => {
    const { permissions, storage } = desktopFixture()
    const exact = buildOriginPermissionPattern(desktopOrigin)
    vi.stubGlobal("navigator", {})
    expect(browserConnectionBlockReason()).toMatch(/coordinate connection changes/)
    await expect(requirePrivateSafariSessionStorage()).rejects.toThrow(/coordinate connection changes/)
    await expect(browserOriginPermissionClient.request(exact)).resolves.toBe(false)
    vi.stubGlobal("navigator", { locks: { request: vi.fn() } })
    vi.stubGlobal("browser", { permissions, storage: { ...storage, onChanged: undefined } })
    expect(browserConnectionBlockReason()).toMatch(/coordinate connection changes/)
    await expect(requirePrivateSafariSessionStorage()).rejects.toThrow(/coordinate connection changes/)
    await expect(browserOriginPermissionClient.request(exact)).resolves.toBe(false)
    expect(permissions.request).not.toHaveBeenCalled()
    expect(storage.session.setAccessLevel).not.toHaveBeenCalled()
  })

  it("observes permission loss only while the desktop popup is subscribed", () => {
    const { permissions } = desktopFixture()
    const listener = vi.fn()
    const teardown = watchPrivateSafariPermissionLoss(listener)
    const notify = permissions.onRemoved.addListener.mock.calls[0][0]
    notify({ origins: [desktopHost] })
    expect(listener).toHaveBeenCalledOnce()
    teardown()
    expect(permissions.onRemoved.removeListener).toHaveBeenCalledWith(notify)
  })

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
