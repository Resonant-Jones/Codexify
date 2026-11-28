declare namespace chrome {
  namespace runtime {
    interface ExtensionEvent<Listener extends (...args: never[]) => void> {
      addListener(listener: Listener): void
    }

    const onInstalled: ExtensionEvent<() => void>
    const onStartup: ExtensionEvent<() => void>
  }

  namespace sidePanel {
    function setPanelBehavior(behavior: {
      openPanelOnActionClick: boolean
    }): Promise<void>
  }

  namespace storage {
    interface StorageArea {
      get(keys?: string | string[] | Record<string, unknown> | null): Promise<Record<string, unknown>>
      set(items: Record<string, unknown>): Promise<void>
      remove(keys: string | string[]): Promise<void>
      setAccessLevel?(options: {
        accessLevel: "TRUSTED_CONTEXTS" | "TRUSTED_AND_UNTRUSTED_CONTEXTS"
      }): Promise<void>
    }

    type StorageChangeListener = (
      changes: Record<string, { oldValue?: unknown; newValue?: unknown }>,
      areaName: string,
    ) => void

    const onChanged: {
      addListener(listener: StorageChangeListener): void
      removeListener(listener: StorageChangeListener): void
    }
    const local: StorageArea
    const session: StorageArea
  }

  namespace permissions {
    interface Permissions {
      origins?: string[]
      permissions?: string[]
    }

    function request(permissions: Permissions): Promise<boolean>
    function contains(permissions: Permissions): Promise<boolean>
    function remove(permissions: Permissions): Promise<boolean>
  }
}

declare var browser: {
  permissions?: {
    request: typeof chrome.permissions.request
    contains: typeof chrome.permissions.contains
    remove: typeof chrome.permissions.remove
    getAll(): Promise<chrome.permissions.Permissions>
    onRemoved: {
      addListener(listener: (removed: chrome.permissions.Permissions) => void): void
      removeListener(listener: (removed: chrome.permissions.Permissions) => void): void
    }
  }
  storage?: {
    local?: chrome.storage.StorageArea
    session?: chrome.storage.StorageArea
    onChanged?: typeof chrome.storage.onChanged
  }
} | undefined
