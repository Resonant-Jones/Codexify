import { act, cleanup, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useLayoutEffect } from "react";

const mock = vi.hoisted(() => ({
  api: { get: vi.fn(), patch: vi.fn(), put: vi.fn(), defaults: { baseURL: "/api" } },
  auth: { ready: true, status: "authenticated", token: "account-a" as string | undefined },
  authMode: "remote" as "remote" | "local",
}));
vi.mock("@/lib/api", () => ({ default: mock.api }));
vi.mock("@/lib/authState", () => ({ getAuthState: () => mock.auth, useAuthState: () => mock.auth }));
vi.mock("@/lib/runtimeConfig", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/runtimeConfig")>();
  return { ...actual, getRuntimeConfigSync: () => ({ ...actual.getRuntimeConfigSync(), authMode: mock.authMode }) };
});

import MediaTile from "@/components/media/MediaTile";
import { setWallpaperPreference } from "@/lib/wallpaperPreference";

import { AccountPresentationController, accountPresentation, DEFAULT_APPEARANCE, useAccountPresentationSession } from "./accountPresentation";
import AccountAppearancePanel from "./components/AccountAppearancePanel";

function Session() { useAccountPresentationSession(); return null; }

const WORKSPACE = "11111111-1111-4111-8111-111111111111";
const ROOT = "/api/auth/scout/profile";
let serverName: string | null;
let settings: typeof DEFAULT_APPEARANCE;
let unique: boolean;
let wallpaper: string | null;

function response() { return { settings: { ...settings }, workspace_unique: unique, wallpaper_url: wallpaper }; }
function controller() { return new AccountPresentationController(mock.api as never, () => WORKSPACE); }
function defer<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { promise, resolve };
}

beforeEach(() => {
  cleanup(); accountPresentation.connect(null); vi.clearAllMocks(); localStorage.clear();
  mock.auth.token = "account-a"; mock.auth.status = "authenticated"; mock.authMode = "remote";
  serverName = null; settings = { ...DEFAULT_APPEARANCE }; unique = false; wallpaper = null;
  Object.defineProperty(URL, "createObjectURL", { configurable: true, value: vi.fn(() => "blob:account-wallpaper") });
  Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: vi.fn() });
  mock.api.get.mockImplementation(async (path: string) => ({ data: path === ROOT ? { greeting_name: serverName } : path.includes("wallpaper") ? new Blob(["image"], { type: "image/png" }) : response() }));
  mock.api.patch.mockImplementation(async (path: string, body: Record<string, any>) => {
    if (path === ROOT) { serverName = body.greeting_name; return { data: { greeting_name: serverName } }; }
    if (body.settings) settings = { ...settings, ...body.settings };
    if (body.workspace_unique !== undefined) unique = body.workspace_unique;
    if (body.clear_wallpaper) wallpaper = null;
    return { data: response() };
  });
  mock.api.put.mockImplementation(async () => { wallpaper = "/api/auth/scout/profile/presentation/wallpaper?v=new"; return { data: response() }; });
});
afterEach(() => { cleanup(); accountPresentation.connect(null); vi.unstubAllGlobals(); });

describe("account appearance transport and lifecycle", () => {
  it("preserves device appearance and gallery selection across reload only in authenticated local mode without a bearer", async () => {
    mock.authMode = "local"; mock.auth.token = undefined;
    localStorage.setItem("cfy.themeMode", "dark");
    localStorage.setItem("cfy.userName", "Browser nickname");
    localStorage.setItem("cfy.wallpaper", "data:image/png;base64,bG9jYWw=");
    const view = renderHook(useAccountPresentationSession);
    await waitFor(() => expect(view.result.current.deviceLocal).toBe(true));
    expect(view.result.current).toMatchObject({ ready: true, greetingReady: false, greetingName: null, wallpaperSrc: "data:image/png;base64,bG9jYWw=" });
    expect(view.result.current.settings.theme_mode).toBe("dark");
    await act(async () => {
      await accountPresentation.uploadWallpaper(new Blob(["selected"], { type: "image/png" }), view.result.current.epoch);
    });
    expect(localStorage.getItem("cfy.wallpaper")).toMatch(/^data:image\/png;base64,/);
    act(() => {
      accountPresentation.update({ theme_mode: "light", surface_depth: 73 }, view.result.current.epoch);
      expect(setWallpaperPreference("/peekaboo-demo/device.png", view.result.current.epoch)).toBe(true);
    });
    expect(localStorage.getItem("cfy.themeMode")).toBe("light");
    expect(localStorage.getItem("cfy.surfaceDepth")).toBe("73");
    expect(localStorage.getItem("cfy.wallpaper")).toBe("/peekaboo-demo/device.png");
    expect(await accountPresentation.saveGreeting("Not an account greeting")).toBe(false);
    expect(mock.api.get).not.toHaveBeenCalled();
    expect(mock.api.patch).not.toHaveBeenCalled();
    expect(mock.api.put).not.toHaveBeenCalled();
    view.unmount();
    act(() => accountPresentation.connect(null));
    const reloaded = renderHook(useAccountPresentationSession);
    expect(reloaded.result.current).toMatchObject({
      deviceLocal: true, settings: { theme_mode: "light", surface_depth: 73 }, wallpaperSrc: "/peekaboo-demo/device.png", greetingName: null,
    });
  });

  it("does not reveal device preferences on remote logout or enable device mode with a bearer", async () => {
    localStorage.setItem("cfy.themeMode", "dark");
    localStorage.setItem("cfy.wallpaper", "/peekaboo-demo/device.png");
    mock.authMode = "local";
    const view = renderHook(useAccountPresentationSession);
    await waitFor(() => expect(view.result.current.ready).toBe(true));
    expect(view.result.current).toMatchObject({ deviceLocal: false, settings: { theme_mode: "system" }, wallpaperSrc: null });
    act(() => {
      mock.authMode = "remote"; mock.auth.token = undefined; mock.auth.status = "unauthenticated";
      view.rerender();
    });
    expect(view.result.current).toMatchObject({ deviceLocal: false, ready: false, settings: { theme_mode: "system" }, wallpaperSrc: null });
    expect(localStorage.getItem("cfy.wallpaper")).toBe("/peekaboo-demo/device.png");
  });

  it("does not promote delayed device wallpaper or callbacks after account sign-in", async () => {
    const state = controller();
    state.connect(null, true);
    const epoch = state.getSnapshot().epoch;
    const localUpload = state.uploadWallpaper(new Blob(["device"], { type: "image/png" }), epoch);
    state.connect("owner-a");
    await localUpload;
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    state.update({ theme_mode: "dark" }, epoch);
    await state.wallpaperFromSource("/peekaboo-demo/device.png", epoch);
    expect(state.getSnapshot()).toMatchObject({ deviceLocal: false, wallpaperSrc: null, settings: { theme_mode: "system" } });
    expect(localStorage.getItem("cfy.wallpaper")).toBeNull();
    expect(mock.api.patch).not.toHaveBeenCalled();
    expect(mock.api.put).not.toHaveBeenCalled();
  });

  it("keeps the canonical greeting available when appearance ingress refuses the request", async () => {
    localStorage.setItem("cfy.wallpaper", "/peekaboo-demo/device.png");
    mock.api.get.mockImplementation(async (path: string) => {
      if (path === ROOT) return { data: { greeting_name: "Canonical name" } };
      throw Object.assign(new Error("Hosted Scout composition required"), { response: { status: 400 } });
    });
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().error).toContain("appearance sync is unavailable"));
    expect(state.getSnapshot()).toMatchObject({ greetingName: "Canonical name", greetingReady: true, ready: false, deviceLocal: false, wallpaperSrc: null });
    mock.api.patch.mockRejectedValueOnce(new Error("Hosted Scout composition required"));
    expect(await state.saveGreeting("No new write authority")).toBe(false);
    expect(state.getSnapshot().greetingName).toBe("Canonical name");
    expect(localStorage.getItem("cfy.wallpaper")).toBe("/peekaboo-demo/device.png");
  });

  it("keeps a delayed greeting read through an appearance write", async () => {
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    const greeting = defer<{ data: { greeting_name: string } }>();
    mock.api.get.mockReturnValueOnce(greeting.promise);
    const checking = state.refresh();
    state.update({ theme_mode: "dark" });
    await waitFor(() => expect(state.getSnapshot().saving).toBe(false));
    greeting.resolve({ data: { greeting_name: "Arrived after appearance write" } });
    await checking;
    expect(state.getSnapshot()).toMatchObject({
      greetingName: "Arrived after appearance write", greetingReady: true,
      settings: { theme_mode: "dark" },
    });
  });

  it.each(["metadata", "wallpaper"] as const)("keeps delayed appearance %s through a greeting write", async (delayed) => {
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot()).toMatchObject({ ready: true, greetingReady: true }));
    const get = mock.api.get.getMockImplementation()!;
    const next = ROOT + "/presentation/wallpaper?v=external";
    const result = { ...response(), wallpaper_url: next, settings: { ...settings, theme_mode: "dark" } };
    const metadata = defer<{ data: typeof result }>();
    const blob = defer<{ data: Blob }>();
    mock.api.get.mockImplementation((path: string) => {
      if (path === ROOT + "/presentation") return delayed === "metadata" ? metadata.promise : { data: result };
      if (path === next) return blob.promise;
      return get(path);
    });
    const checking = state.refresh();
    if (delayed === "wallpaper") await waitFor(() => expect(mock.api.get.mock.calls.some(([path]) => path === next)).toBe(true));
    expect(await state.saveGreeting("Chosen")).toBe(true);
    metadata.resolve({ data: result });
    blob.resolve({ data: new Blob(["external wallpaper"]) });
    await checking;
    expect(state.getSnapshot()).toMatchObject({
      greetingName: "Chosen", settings: { theme_mode: "dark" },
      wallpaperSrc: "blob:account-wallpaper", ready: true,
    });
  });

  it("rejects stale same-surface reads even when the opposite surface can still complete", async () => {
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot()).toMatchObject({ ready: true, greetingReady: true }));
    const lateGreeting = defer<{ data: { greeting_name: string } }>();
    const lateWallpaper = defer<{ data: Blob }>();
    const stalePath = ROOT + "/presentation/wallpaper?v=stale";
    const initialResponse = { ...response(), wallpaper_url: stalePath };
    const get = mock.api.get.getMockImplementation()!;
    mock.api.get.mockImplementation((path: string) => path === stalePath ? lateWallpaper.promise : get(path));
    mock.api.get.mockReturnValueOnce(lateGreeting.promise).mockResolvedValueOnce({ data: initialResponse });
    const checking = state.refresh();
    await waitFor(() => expect(mock.api.get.mock.calls.some(([path]) => path === stalePath)).toBe(true));
    expect(await state.saveGreeting("Current")).toBe(true);
    state.update({ theme_mode: "dark" });
    await waitFor(() => expect(state.getSnapshot().saving).toBe(false));
    lateGreeting.resolve({ data: { greeting_name: "Stale" } });
    lateWallpaper.resolve({ data: new Blob(["stale image"]) });
    await checking;
    expect(state.getSnapshot()).toMatchObject({ greetingName: "Current", wallpaperSrc: null, settings: { theme_mode: "dark" } });
    expect(URL.createObjectURL).not.toHaveBeenCalled();
  });

  it("does not apply a previously opened media menu to a new account", async () => {
    const { rerender } = render(<><Session /><MediaTile id="wallpaper" src="/peekaboo-demo/first.png" alt="Media wallpaper" /></>);
    await waitFor(() => expect(accountPresentation.getSnapshot().ready).toBe(true));
    fireEvent.contextMenu(screen.getByLabelText("Media wallpaper"));
    expect(screen.getByRole("menuitem", { name: "Set as wallpaper" })).toBeInTheDocument();
    mock.auth.token = "account-b";
    rerender(<><Session /><MediaTile id="wallpaper" src="/peekaboo-demo/first.png" alt="Media wallpaper" /></>);
    await waitFor(() => expect(accountPresentation.matches("account-b")).toBe(true));
    const fetchImage = vi.fn().mockResolvedValue({ ok: true, blob: async () => new Blob(["image"]) });
    vi.stubGlobal("fetch", fetchImage);
    fireEvent.click(screen.getByRole("menuitem", { name: "Set as wallpaper" }));
    expect(fetchImage).not.toHaveBeenCalled();
    await waitFor(() => expect(accountPresentation.getSnapshot().ready).toBe(true));
    fireEvent.contextMenu(screen.getByLabelText("Media wallpaper"));
    fireEvent.click(screen.getByRole("menuitem", { name: "Set as wallpaper" }));
    await waitFor(() => expect(mock.api.put).toHaveBeenCalledTimes(1));
    expect(mock.api.put.mock.calls[0][2].headers.Authorization).toBe("Bearer account-b");
  });

  it("keeps tile wallpaper selection on the explicit local device without an account write", async () => {
    mock.authMode = "local"; mock.auth.token = undefined;
    render(<><Session /><MediaTile id="local-wallpaper" src="/peekaboo-demo/local.png" alt="Local wallpaper" /></>);
    await waitFor(() => expect(accountPresentation.getSnapshot().deviceLocal).toBe(true));
    fireEvent.contextMenu(screen.getByLabelText("Local wallpaper"));
    fireEvent.click(screen.getByRole("menuitem", { name: "Set as wallpaper" }));
    expect(localStorage.getItem("cfy.wallpaper")).toBe("/peekaboo-demo/local.png");
    expect(mock.api.put).not.toHaveBeenCalled();
  });

  it("preserves the same-account confirmed appearance through transient wallpaper read loss and retries without local writes", async () => {
    settings.theme_mode = "dark";
    wallpaper = "/api/auth/scout/profile/presentation/wallpaper?v=original";
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    const original = state.getSnapshot().wallpaperSrc;
    const get = mock.api.get.getMockImplementation()!;
    wallpaper = "/api/auth/scout/profile/presentation/wallpaper?v=changed";
    mock.api.get.mockImplementation(async (path: string) => {
      if (path.includes("wallpaper")) throw new Error("temporarily offline");
      return get(path);
    });
    await state.refresh();
    expect(state.getSnapshot()).toMatchObject({ ready: false, greetingReady: true, settings: { theme_mode: "dark" }, wallpaperSrc: original });
    expect(URL.revokeObjectURL).not.toHaveBeenCalled();
    expect(localStorage.getItem("cfy.wallpaper")).toBeNull();
    mock.api.get.mockImplementation(get);
    state.retry();
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    expect(URL.revokeObjectURL).toHaveBeenCalledWith(original);
  });

  it("requests the signed file URL rather than the API image-by-ID route", async () => {
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    const source = new URL("/media/images/gallery.png?expires=123&sig=synthetic%2Bvalue#preview", window.location.href);
    await state.wallpaperFromSource(source.href);
    source.hash = "";
    expect(mock.api.get).toHaveBeenCalledWith(source.href, expect.objectContaining({
      responseType: "blob", headers: { Authorization: "Bearer owner-a" },
    }));
    expect(mock.api.put).toHaveBeenCalledTimes(1);
    await state.wallpaperFromSource("https://foreign.example.invalid/media/images/gallery.png");
    expect(mock.api.put).toHaveBeenCalledTimes(1);
    expect(mock.api.get).not.toHaveBeenCalledWith(expect.stringContaining("foreign.example.invalid"), expect.anything());
  });

  it("uploads bundled demo wallpaper without sending account credentials to static assets", async () => {
    const source = new Blob(["bundled PNG"], { type: "image/png" });
    const fetchImage = vi.fn().mockResolvedValue({ ok: true, blob: async () => source });
    vi.stubGlobal("fetch", fetchImage);
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    await state.wallpaperFromSource("/peekaboo-demo/abstract-signal-study.png");
    expect(fetchImage).toHaveBeenCalledWith(new URL("/peekaboo-demo/abstract-signal-study.png", window.location.href).href, {
      signal: expect.any(AbortSignal), credentials: "omit", cache: "no-store", redirect: "error",
    });
    expect(mock.api.put).toHaveBeenCalledWith(expect.stringContaining("/wallpaper"), source, expect.objectContaining({ headers: { Authorization: "Bearer owner-a", "Content-Type": "image/png" } }));
    expect(state.getSnapshot().wallpaperSrc).toBe("blob:account-wallpaper");
    expect(localStorage.getItem("cfy.wallpaper")).toBeNull();
    await state.wallpaperFromSource("https://untrusted.test/peekaboo-demo/image.png");
    expect(fetchImage).toHaveBeenCalledTimes(1);
    expect(mock.api.put).toHaveBeenCalledTimes(1);
  });

  it("discards a bundled wallpaper response after switching accounts", async () => {
    const pending = defer<{ ok: boolean; blob: () => Promise<Blob> }>();
    vi.stubGlobal("fetch", vi.fn(() => pending.promise));
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    const write = state.wallpaperFromSource("/peekaboo-demo/abstract-signal-study.png");
    state.connect("owner-b");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    pending.resolve({ ok: true, blob: async () => new Blob(["old image"], { type: "image/png" }) });
    await write;
    expect(mock.api.put).not.toHaveBeenCalled();
  });

  const galleryImage = (blob: Blob) => ({ ok: true, blob: async () => blob });

  it("drops an earlier download that completes after the newer one", async () => {
    const old = defer<ReturnType<typeof galleryImage>>();
    const newer = defer<ReturnType<typeof galleryImage>>();
    vi.stubGlobal("fetch", vi.fn().mockReturnValueOnce(old.promise).mockReturnValueOnce(newer.promise));
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    const first = state.wallpaperFromSource("/peekaboo-demo/old.png");
    const second = state.wallpaperFromSource("/peekaboo-demo/new.png");
    const nextBlob = new Blob(["new"]);
    newer.resolve(galleryImage(nextBlob)); await second;
    old.resolve(galleryImage(new Blob(["old"]))); await first;
    expect(mock.api.put).toHaveBeenCalledTimes(1);
    expect(mock.api.put.mock.calls[0][1]).toBe(nextBlob);
  });

  it.each([true, false])("serializes a newer gallery upload after an in-flight write (download ready first: %s)", async (downloadFirst) => {
    const firstPut = defer<{ data: ReturnType<typeof response> }>();
    const laterDownload = defer<ReturnType<typeof galleryImage>>();
    const firstBlob = new Blob(["first"]), secondBlob = new Blob(["second"]);
    const oldPath = ROOT + "/presentation/wallpaper?v=old";
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(galleryImage(firstBlob)).mockReturnValueOnce(laterDownload.promise));
    mock.api.put.mockReturnValueOnce(firstPut.promise);
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    const first = state.wallpaperFromSource("/peekaboo-demo/old.png");
    await waitFor(() => expect(mock.api.put).toHaveBeenCalledTimes(1));
    const second = state.wallpaperFromSource("/peekaboo-demo/new.png");
    if (downloadFirst) {
      laterDownload.resolve(galleryImage(secondBlob));
      await new Promise<void>((resolve) => setTimeout(resolve, 0));
      expect(mock.api.put).toHaveBeenCalledTimes(1);
    }
    firstPut.resolve({ data: { ...response(), wallpaper_url: oldPath } }); await first;
    expect(mock.api.get.mock.calls.some(([path]) => path === oldPath)).toBe(false);
    if (!downloadFirst) laterDownload.resolve(galleryImage(secondBlob));
    await second;
    expect(mock.api.put.mock.calls.map(([, blob]) => blob)).toEqual([firstBlob, secondBlob]);
    expect(state.getSnapshot().wallpaperSrc).toBe("blob:account-wallpaper");
  });

  it("serializes a clear after a gallery write, then lets a direct selection supersede an earlier download", async () => {
    const firstPut = defer<{ data: ReturnType<typeof response> }>();
    const laterDownload = defer<ReturnType<typeof galleryImage>>();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(galleryImage(new Blob(["gallery"]))).mockReturnValueOnce(laterDownload.promise));
    mock.api.put.mockReturnValueOnce(firstPut.promise);
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    const first = state.wallpaperFromSource("/peekaboo-demo/first.png");
    await waitFor(() => expect(mock.api.put).toHaveBeenCalledTimes(1));
    const clear = state.uploadWallpaper(null);
    await Promise.resolve();
    expect(mock.api.patch).not.toHaveBeenCalled();
    firstPut.resolve({ data: response() });
    await Promise.all([first, clear]);
    expect(mock.api.patch.mock.calls[0][1]).toMatchObject({ clear_wallpaper: true });
    const delayed = state.wallpaperFromSource("/peekaboo-demo/delayed.png");
    const direct = new Blob(["direct"]);
    await state.uploadWallpaper(direct);
    laterDownload.resolve(galleryImage(new Blob(["stale"])));
    await delayed;
    expect(mock.api.put).toHaveBeenCalledTimes(2);
    expect(mock.api.put.mock.calls[1][1]).toBe(direct);
  });

  it("skips queued old-account writes, ignores their inflight responses and permits the new account to write", async () => {
    const firstPut = defer<{ data: ReturnType<typeof response> }>();
    const oldPath = ROOT + "/presentation/wallpaper?v=previous-owner";
    mock.api.put.mockReturnValueOnce(firstPut.promise);
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    const active = state.uploadWallpaper(new Blob(["in flight"]));
    await waitFor(() => expect(mock.api.put).toHaveBeenCalledTimes(1));
    const queued = state.uploadWallpaper(null);
    await Promise.resolve();
    state.connect("owner-b");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    await state.uploadWallpaper(new Blob(["new owner"]));
    firstPut.resolve({ data: { ...response(), wallpaper_url: oldPath } });
    await Promise.all([active, queued]);
    expect(mock.api.patch).not.toHaveBeenCalled();
    expect(mock.api.put.mock.calls.map((call) => call[2].headers.Authorization)).toEqual(["Bearer owner-a", "Bearer owner-b"]);
    expect(mock.api.get.mock.calls.some(([path]) => path === oldPath)).toBe(false);
    expect(state.getSnapshot()).toMatchObject({ saving: false, wallpaperSrc: "blob:account-wallpaper" });
  });

  it("rejects delayed draft/image events captured before an account switch", async () => {
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    const epoch = state.getSnapshot().epoch;
    state.connect("owner-b");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    state.update({ theme_mode: "dark" }, epoch);
    await state.saveGreeting("Former owner draft", epoch);
    await state.uploadWallpaper(new Blob(["old image"]), epoch);
    await state.setWorkspaceUnique(true, epoch);
    expect(mock.api.patch).not.toHaveBeenCalled();
    expect(mock.api.put).not.toHaveBeenCalled();
  });
  it("retries a failed wallpaper upload without resetting the chosen source", async () => {
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    mock.api.put.mockRejectedValueOnce(new Error("offline"));
    const source = new Blob(["chosen image"], { type: "image/png" });
    await state.uploadWallpaper(source);
    expect(state.getSnapshot().error).toContain("wallpaper");
    state.retry();
    await waitFor(() => expect(state.getSnapshot().wallpaperSrc).toBe("blob:account-wallpaper"));
    expect(mock.api.put).toHaveBeenCalledTimes(2);
    expect(mock.api.put.mock.calls[1][1]).toBe(source);
  });
  it("reads account defaults without importing or deleting browser nickname/appearance", async () => {
    localStorage.setItem("cfy.userName", "Browser nickname"); localStorage.setItem("cfy.themeMode", "dark"); localStorage.setItem("cfy.wallpaper", "data:old-image");
    const state = controller(); state.connect("owner-a");
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    expect(state.getSnapshot().greetingName).toBeNull();
    expect(state.getSnapshot().settings.theme_mode).toBe("system");
    expect(state.getSnapshot().wallpaperSrc).toBeNull();
    expect(mock.api.patch).not.toHaveBeenCalled();
    expect(localStorage.getItem("cfy.userName")).toBe("Browser nickname");
    expect(localStorage.getItem("cfy.wallpaper")).toBe("data:old-image");
  });

  it("merges rapid writes and does not let a read overwrite pending intent", async () => {
    const state = controller(); state.connect("owner-a"); await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    const first = defer<{ data: ReturnType<typeof response> }>();
    mock.api.patch.mockImplementationOnce(() => first.promise);
    state.update({ theme_mode: "dark" }); state.update({ base_color: "#123456" });
    await state.refresh();
    expect(state.getSnapshot().settings).toMatchObject({ theme_mode: "dark", base_color: "#123456" });
    settings.theme_mode = "dark"; first.resolve({ data: response() });
    await waitFor(() => expect(state.getSnapshot().saving).toBe(false));
    expect(mock.api.patch).toHaveBeenCalledTimes(2);
    expect(state.getSnapshot().settings).toMatchObject({ theme_mode: "dark", base_color: "#123456" });
  });

  it("rolls failed writes back to the last server state and retries explicitly", async () => {
    const state = controller(); state.connect("owner-a"); await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    mock.api.patch.mockRejectedValueOnce(new Error("offline"));
    state.update({ theme_mode: "dark" });
    await waitFor(() => expect(state.getSnapshot().error).toMatch(/save appearance/));
    expect(state.getSnapshot().settings.theme_mode).toBe("system");
    state.retry(); await waitFor(() => expect(state.getSnapshot().error).toBeNull());
    expect(state.getSnapshot().settings.theme_mode).toBe("dark");
  });

  it("ignores late reads on both surfaces from a former account and clears data immediately", async () => {
    const state = controller();
    const greeting = defer<{ data: { greeting_name: string } }>();
    const appearance = defer<{ data: ReturnType<typeof response> }>();
    mock.api.get.mockReturnValueOnce(greeting.promise).mockReturnValueOnce(appearance.promise);
    state.connect("owner-a"); state.connect("owner-b");
    expect(state.getSnapshot()).toMatchObject({ greetingName: null, ready: false });
    await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    greeting.resolve({ data: { greeting_name: "Former account" } });
    appearance.resolve({ data: { ...response(), settings: { ...settings, theme_mode: "dark" } } });
    await Promise.resolve();
    expect(state.getSnapshot()).toMatchObject({ greetingName: null, settings: { theme_mode: "system" }, ready: true });
  });

  it("revokes authenticated wallpaper objects on logout and reloads per account", async () => {
    wallpaper = "/api/auth/scout/profile/presentation/wallpaper?v=one";
    const state = controller(); state.connect("owner-a"); await waitFor(() => expect(state.getSnapshot().wallpaperSrc).toBeTruthy());
    state.connect(null);
    expect(state.getSnapshot().wallpaperSrc).toBeNull(); expect(state.getSnapshot().ready).toBe(false);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:account-wallpaper");
    state.connect("owner-b"); await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    expect(URL.createObjectURL).toHaveBeenCalledTimes(2);
  });

  it("does not apply a late successful save after account switch", async () => {
    const state = controller(); state.connect("owner-a"); await waitFor(() => expect(state.getSnapshot().ready).toBe(true));
    const pending = defer<{ data: { greeting_name: string } }>(); mock.api.patch.mockImplementationOnce(() => pending.promise);
    const saving = state.saveGreeting("Chosen A"); state.connect("owner-b");
    pending.resolve({ data: { greeting_name: "Chosen A" } });
    expect(await saving).toBe(false); expect(state.getSnapshot().greetingName).toBeNull();
  });
});

describe("explicit profile controls", () => {
  async function mount() {
    accountPresentation.connect("account-a");
    await waitFor(() => expect(accountPresentation.getSnapshot().ready).toBe(true));
    return render(<AccountAppearancePanel />);
  }
  it("saves only an explicit greeting and clears back to neutral", async () => {
    await mount();
    fireEvent.change(screen.getByLabelText("Greeting name"), { target: { value: "User" } });
    expect(mock.api.patch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Save greeting" }));
    await waitFor(() => expect(accountPresentation.getSnapshot().greetingName).toBe("User"));
    expect(mock.api.patch).toHaveBeenCalledWith(ROOT, { greeting_name: "User" }, expect.anything());
    fireEvent.click(screen.getByRole("button", { name: "Use neutral greeting" }));
    await waitFor(() => expect(screen.getByLabelText("Greeting name")).toHaveValue(""));
    expect(accountPresentation.getSnapshot().greetingName).toBeNull();
  });
  it("keeps a failed name save out of the greeting and preserves the draft", async () => {
    await mount(); mock.api.patch.mockRejectedValueOnce(new Error("unavailable"));
    fireEvent.change(screen.getByLabelText("Greeting name"), { target: { value: "Chosen" } });
    fireEvent.click(screen.getByRole("button", { name: "Save greeting" }));
    await screen.findByRole("alert");
    expect(accountPresentation.getSnapshot().greetingName).toBeNull();
    expect(screen.getByLabelText("Greeting name")).toHaveValue("Chosen");
  });
  it("retries the visible edited greeting rather than reusing a failed submitted value", async () => {
    await mount();
    mock.api.patch.mockRejectedValueOnce(new Error("unavailable"));
    const input = screen.getByLabelText("Greeting name");
    fireEvent.change(input, { target: { value: "Old failed draft" } });
    fireEvent.click(screen.getByRole("button", { name: "Save greeting" }));
    await screen.findByRole("alert");
    fireEvent.change(input, { target: { value: "New visible draft" } });
    fireEvent.click(screen.getByRole("button", { name: "Retry greeting" }));
    await waitFor(() => expect(accountPresentation.getSnapshot().greetingName).toBe("New visible draft"));
    expect(mock.api.patch.mock.calls.map((call) => call[1])).toEqual([
      { greeting_name: "Old failed draft" }, { greeting_name: "New visible draft" },
    ]);
  });

  it("keeps a failed clear visibly blank and retries the explicit null", async () => {
    serverName = "Existing greeting";
    await mount();
    mock.api.patch.mockRejectedValueOnce(new Error("unavailable"));
    fireEvent.click(screen.getByRole("button", { name: "Use neutral greeting" }));
    await screen.findByRole("alert");
    expect(screen.getByLabelText("Greeting name")).toHaveValue("");
    fireEvent.click(screen.getByRole("button", { name: "Retry greeting" }));
    await waitFor(() => expect(accountPresentation.getSnapshot().greetingName).toBeNull());
    expect(mock.api.patch.mock.calls.map((call) => call[1])).toEqual([
      { greeting_name: null }, { greeting_name: null },
    ]);
  });

  it("changes only the explicit workspace mode and preserves the account greeting", async () => {
    serverName = "Chosen"; await mount();
    fireEvent.click(screen.getByRole("checkbox", { name: /Keep this workspace/ }));
    await waitFor(() => expect(screen.getByRole("checkbox")).toBeChecked());
    expect(mock.api.patch.mock.calls[0][1]).toEqual({ workspace_id: expect.any(String), workspace_unique: true });
    expect(accountPresentation.getSnapshot().greetingName).toBe("Chosen");
  });
  it("never renders or submits a former-account draft, including before effects run", async () => {
    const firstPaint = vi.fn();
    function Probe({ switched }: { switched: boolean }) {
      useLayoutEffect(() => {
        if (!switched) return;
        const input = screen.getByLabelText<HTMLInputElement>("Greeting name");
        const save = screen.getByRole<HTMLButtonElement>("button", { name: "Save greeting" });
        firstPaint(input.value, input.disabled, save.disabled);
        save.click();
      }, [switched]);
      return <AccountAppearancePanel />;
    }
    act(() => accountPresentation.connect("account-a"));
    const view = render(<Probe switched={false} />);
    await waitFor(() => expect(screen.getByLabelText("Greeting name")).toBeEnabled());
    fireEvent.change(screen.getByLabelText("Greeting name"), { target: { value: "Unsent private draft" } });
    expect(screen.getByRole("button", { name: "Save greeting" })).toBeEnabled();
    mock.auth.token = "account-b";
    view.rerender(<Probe switched />);
    expect(firstPaint).toHaveBeenCalledWith("", true, true);
    expect(mock.api.patch).not.toHaveBeenCalled();
    act(() => accountPresentation.connect("account-b"));
    await waitFor(() => expect(screen.getByLabelText("Greeting name")).toBeEnabled());
    expect(screen.getByLabelText("Greeting name")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Save greeting" })).toBeDisabled();
  });
});
