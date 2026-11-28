import { act, render, screen, waitFor } from "@testing-library/react";
import { createElement } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  __resetAuthStateForTests,
  resolveAuthStateOnBoot,
  syncAuthStateFromCredentials,
  getAuthState,
} from "@/lib/authState";
import {
  clearRuntimeApiKey,
  __resetRuntimeApiKeyForTests,
  __setRuntimeApiKeyForTests,
} from "@/lib/runtimeAuth";
import { getRuntimeConfigSync, initRuntimeConfig } from "@/lib/runtimeConfig";
import api from "@/lib/api";
import { AccountPresentationController, accountPresentation, DEFAULT_APPEARANCE, useAccountPresentationSession } from "@/features/settings/accountPresentation";
import AccountAppearancePanel from "@/features/settings/components/AccountAppearancePanel";

describe("auth state", () => {
  beforeEach(async () => {
    vi.unstubAllEnvs();
    vi.stubEnv("VITE_GUARDIAN_API_KEY", "");
    vi.stubEnv("VITE_GUARDIAN_DEV_API_KEY", "");
    vi.stubEnv("VITE_GUARDIAN_AUTH_MODE", "");
    vi.stubEnv("GUARDIAN_AUTH_MODE", "");
    await initRuntimeConfig({ force: true });
    __resetAuthStateForTests();
    __resetRuntimeApiKeyForTests();
    delete (window as any).__TAURI_IPC__;
    delete (window as any).__TAURI_INTERNALS__;
    window.sessionStorage.clear();
  });

  it("treats the packaged desktop runtime key as authenticated", () => {
    (window as any).__TAURI_IPC__ = {};
    __setRuntimeApiKeyForTests("desktop-runtime-key");

    const state = resolveAuthStateOnBoot();

    expect(state.status).toBe("authenticated");
    expect(state.ready).toBe(true);
    expect(getAuthState().status).toBe("authenticated");
  });

  it("falls back to the legacy VITE_GUARDIAN_API_KEY in local development", () => {
    vi.stubEnv("VITE_GUARDIAN_API_KEY", "legacy-dev-key");

    const state = resolveAuthStateOnBoot();

    expect(state.status).toBe("authenticated");
    expect(state.ready).toBe(true);
  });

  it("does not treat local dev keys as authenticated in remote auth mode", async () => {
    vi.stubEnv("VITE_GUARDIAN_AUTH_MODE", "remote");
    vi.stubEnv("VITE_GUARDIAN_API_KEY", "legacy-dev-key");
    __setRuntimeApiKeyForTests("desktop-runtime-key");
    await initRuntimeConfig({ force: true });

    const state = resolveAuthStateOnBoot();

    expect(state.status).toBe("unauthenticated");
    expect(state.ready).toBe(true);
    expect(getAuthState().status).toBe("unauthenticated");
  });

  it("selects device appearance only from the real resolved local API-key auth state", async () => {
    vi.stubEnv("VITE_GUARDIAN_AUTH_MODE", "local");
    await initRuntimeConfig({ force: true });
    __setRuntimeApiKeyForTests("synthetic-runtime-key");
    expect(getRuntimeConfigSync().authMode).toBe("local");
    expect(resolveAuthStateOnBoot()).toMatchObject({ status: "authenticated", ready: true, token: undefined });
    localStorage.setItem("cfy.themeMode", "dark");
    const get = vi.spyOn(api, "get").mockRejectedValue(new Error("Unexpected appearance API request"));

    function BoundPresentation() {
      const state = useAccountPresentationSession();
      return createElement("div", null,
        createElement("output", { "data-testid": "effective-theme" }, state.settings.theme_mode),
        createElement(AccountAppearancePanel),
      );
    }

    const view = render(createElement(BoundPresentation));
    try {
      expect(screen.getByTestId("effective-theme")).toHaveTextContent("dark");
      expect(screen.getByText(/changes stay on this device/)).toBeInTheDocument();
      expect(screen.queryByLabelText("Greeting name")).not.toBeInTheDocument();
      expect(screen.queryByRole("checkbox", { name: /Keep this workspace/ })).not.toBeInTheDocument();

      vi.stubEnv("VITE_GUARDIAN_AUTH_MODE", "remote");
      await initRuntimeConfig({ force: true });
      act(() => { syncAuthStateFromCredentials(); });
      expect(getAuthState().status).toBe("unauthenticated");
      expect(screen.getByTestId("effective-theme")).toHaveTextContent("system");
      expect(screen.queryByText(/changes stay on this device/)).not.toBeInTheDocument();
      expect(screen.getByLabelText("Greeting name")).toBeDisabled();
      expect(localStorage.getItem("cfy.themeMode")).toBe("dark");
      expect(get).not.toHaveBeenCalled();
    } finally {
      view.unmount();
      accountPresentation.connect(null);
      localStorage.removeItem("cfy.themeMode");
      get.mockRestore();
    }
  });

  it("keeps the signed wallpaper file route through the real shared Axios adapter", async () => {
    const oldAdapter = api.defaults.adapter;
    const oldBase = api.defaults.baseURL;
    const requests: Array<{ method: string | undefined; url: string }> = [];
    const source = new URL("/media/images/gallery.png?expires=123&sig=synthetic%2Bvalue", window.location.href);
    const presentation = { settings: DEFAULT_APPEARANCE, workspace_unique: false, wallpaper_url: null };
    api.defaults.baseURL = new URL("/api", window.location.href).href;
    api.defaults.adapter = async (config) => {
      const url = api.getUri(config);
      requests.push({ method: config.method, url });
      const data = url === source.href ? new Blob(["fixture image"], { type: "image/png" })
        : url.endsWith("/auth/scout/profile") ? { greeting_name: null } : presentation;
      return { config, data, status: 200, statusText: "OK", headers: {} };
    };
    const controller = new AccountPresentationController(api, () => "11111111-1111-4111-8111-111111111111");

    try {
      controller.connect("synthetic-bearer");
      await waitFor(() => expect(controller.getSnapshot().ready).toBe(true));
      await controller.wallpaperFromSource(source.href + "#preview");
      expect(requests).toContainEqual({ method: "get", url: source.href });
      expect(requests.some(({ url }) => url.includes("/api/media/"))).toBe(false);
      expect(requests.some(({ method, url }) => method === "put" && url.includes("/auth/scout/profile/presentation/wallpaper"))).toBe(true);
    } finally {
      controller.connect(null);
      api.defaults.adapter = oldAdapter;
      api.defaults.baseURL = oldBase;
    }
  });

  it("treats a stored session token as authenticated in remote auth mode", async () => {
    vi.stubEnv("VITE_GUARDIAN_AUTH_MODE", "remote");
    await initRuntimeConfig({ force: true });
    window.sessionStorage.setItem("guardian.auth.token", "session-jwt");

    const state = resolveAuthStateOnBoot();

    expect(state.status).toBe("authenticated");
    expect(state.ready).toBe(true);
    expect(state.token).toBe("session-jwt");
  });

  it("stays pending while desktop runtime auth is still hydrating", () => {
    (window as any).__TAURI_IPC__ = {};

    const state = resolveAuthStateOnBoot();

    expect(state.status).toBe("unknown");
    expect(state.ready).toBe(false);
  });

  it("becomes unauthenticated once hydration resolves and no key is present", () => {
    clearRuntimeApiKey();

    const state = syncAuthStateFromCredentials();

    expect(state.status).toBe("unauthenticated");
    expect(state.ready).toBe(true);
  });
});
