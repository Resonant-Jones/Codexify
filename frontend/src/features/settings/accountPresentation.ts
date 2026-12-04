import { useEffect, useSyncExternalStore } from "react";

import api from "@/lib/api";
import { getAuthState, useAuthState, type AuthState } from "@/lib/authState";
import { getRuntimeConfigSync } from "@/lib/runtimeConfig";
import { normalizeWallpaperAssetUrl, registerWallpaperWriter, setWallpaperPreference, WALLPAPER_STORAGE_KEY } from "@/lib/wallpaperPreference";
import { GLASS_TREATMENT_STORAGE_KEY, isGlassTreatment } from "@/theme/glassTreatment";

export type Appearance = {
  theme_mode: "system" | "light" | "dark";
  base_color: string;
  background_depth: number;
  background_fade: number;
  surface_depth: number;
  surface_warmth: number;
  glass_treatment: "refractive" | "frosted" | "solid";
};
export const DEFAULT_APPEARANCE: Appearance = {
  theme_mode: "system", base_color: "#6B7280", background_depth: 0.6,
  background_fade: 0.4, surface_depth: 50, surface_warmth: 0,
  glass_treatment: "refractive",
};
type Presentation = { settings: Appearance; workspace_unique: boolean; wallpaper_url: string | null };
export type AccountAppearanceState = {
  epoch: number; ready: boolean; saving: boolean; error: string | null;
  greetingName: string | null; greetingReady: boolean; greetingError: string | null;
  deviceLocal: boolean; settings: Appearance; workspaceUnique: boolean;
  wallpaperSrc: string | null; wallpaperPending: boolean;
};
const EMPTY: AccountAppearanceState = {
  epoch: 0, ready: false, saving: false, error: null, greetingName: null,
  greetingReady: false, greetingError: null, deviceLocal: false,
  settings: DEFAULT_APPEARANCE, workspaceUnique: false, wallpaperSrc: null, wallpaperPending: false,
};
const ROOT = "/api/auth/scout/profile";
const PRESENTATION = ROOT + "/presentation";

// This namespace is device appearance, never a source for an account profile.
const DEVICE_KEYS: Record<keyof Appearance, string> = {
  theme_mode: "cfy.themeMode", base_color: "cfy.baseColor", background_depth: "cfy.depth",
  background_fade: "cfy.fade", surface_depth: "cfy.surfaceDepth", surface_warmth: "cfy.surfaceWarmth",
  glass_treatment: GLASS_TREATMENT_STORAGE_KEY,
};

function readDeviceAppearance() {
  const settings = { ...DEFAULT_APPEARANCE };
  let wallpaperSrc: string | null = null;
  try {
    const theme = localStorage.getItem(DEVICE_KEYS.theme_mode);
    if (theme === "light" || theme === "dark") settings.theme_mode = theme;
    const color = localStorage.getItem(DEVICE_KEYS.base_color);
    if (color && /^#[0-9a-f]{6}$/i.test(color)) settings.base_color = color;
    const glass = localStorage.getItem(DEVICE_KEYS.glass_treatment);
    if (isGlassTreatment(glass)) settings.glass_treatment = glass;
    const numeric = (key: "background_depth" | "background_fade" | "surface_depth" | "surface_warmth", min: number, max: number) => {
      const raw = localStorage.getItem(DEVICE_KEYS[key]);
      if (raw === null || !raw.trim()) return;
      const value = Number(raw);
      if (Number.isFinite(value)) settings[key] = Math.max(min, Math.min(max, max === 1 ? value : Math.round(value)));
    };
    numeric("background_depth", 0, 1);
    numeric("background_fade", 0, 1);
    numeric("surface_depth", 0, 100);
    numeric("surface_warmth", -100, 100);
    wallpaperSrc = normalizeWallpaperAssetUrl(localStorage.getItem(WALLPAPER_STORAGE_KEY));
  } catch { /* Defaults remain usable if browser storage is unavailable. */ }
  return { settings, wallpaperSrc };
}


let transientWorkspace: string | undefined;
export function presentationWorkspaceId(): string {
  if (transientWorkspace) return transientWorkspace;
  try {
    const saved = localStorage.getItem("cfy.presentation.workspaceId");
    if (saved && /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(saved)) return (transientWorkspace = saved);
  } catch { /* The identifier can still live for this document lifetime. */ }
  transientWorkspace = crypto.randomUUID();
  try { localStorage.setItem("cfy.presentation.workspaceId", transientWorkspace); } catch { /* No profile values are stored here. */ }
  return transientWorkspace;
}

export class AccountPresentationController {
  private state: AccountAppearanceState = EMPTY;
  private listeners = new Set<() => void>();
  private token: string | null = null;
  private deviceLocal = false;
  private wallpaperSequence = 0;
  private wallpaperIntent = 0;
  private wallpaperWrites = Promise.resolve();
  private workspaceWritePending = false;
  private epoch = 0;
  private abort = new AbortController();
  private workspace = "";
  private confirmed = DEFAULT_APPEARANCE;
  private pending: Partial<Appearance> = {};
  private retryPatch: Partial<Appearance> | null = null;
  private retryAction: (() => void) | null = null;
  // A write supersedes reads of its own surface, not reads of the other one.
  private greetingReadGeneration = 0;
  private appearanceReadGeneration = 0;
  private greetingWriting = false;
  private draining = false;
  private appearanceWrites = 0;
  private wallpaperPath: string | null = null;
  constructor(private client = api, private makeWorkspace = presentationWorkspaceId) {}

  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => { this.listeners.delete(listener); }; };
  getSnapshot = () => this.state;
  matches = (token: string | null, deviceLocal = false) => this.token === token && this.deviceLocal === deviceLocal;
  private emit(patch: Partial<AccountAppearanceState>) {
    this.state = { ...this.state, ...patch };
    this.listeners.forEach((listener) => listener());
  }
  private headers() { return { Authorization: `Bearer ${this.token}` }; }
  private busy(wallpaperPending = this.state.wallpaperPending) {
    this.emit({ saving: this.greetingWriting || this.appearanceWrites > 0 || this.draining || wallpaperPending, wallpaperPending });
  }
  private revokeWallpaper() {
    if (this.state.wallpaperSrc?.startsWith("blob:")) URL.revokeObjectURL(this.state.wallpaperSrc);
    this.wallpaperPath = null;
  }

  connect(token: string | null, deviceLocal = false) {
    deviceLocal = !token && deviceLocal;
    if (this.matches(token, deviceLocal)) return;
    this.abort.abort(); this.abort = new AbortController();
    this.token = token; this.deviceLocal = deviceLocal; this.epoch += 1;
    this.revokeWallpaper(); this.pending = {}; this.retryPatch = null; this.retryAction = null;
    this.draining = false; this.appearanceWrites = 0; this.greetingWriting = false; this.wallpaperWrites = Promise.resolve(); this.workspaceWritePending = false; this.confirmed = DEFAULT_APPEARANCE;
    this.state = {
      ...EMPTY, epoch: this.epoch,
      ...(deviceLocal ? { ...readDeviceAppearance(), deviceLocal: true, ready: true } : {}),
    };
    this.listeners.forEach((listener) => listener());
    if (token) { this.workspace = this.makeWorkspace(); void this.refresh(); }
  }

  private async adopt(data: Presentation, epoch: number, stillCurrent = () => true) {
    if (epoch !== this.epoch || !stillCurrent()) return;
    const sequence = ++this.wallpaperSequence;
    const path = data.wallpaper_url;
    let newBlob: Blob | null = null;
    if (path && path !== this.wallpaperPath) {
      const response = await this.client.get<Blob>(path, { responseType: "blob", signal: this.abort.signal, headers: this.headers() });
      if (epoch !== this.epoch || !stillCurrent() || sequence !== this.wallpaperSequence) return;
      newBlob = response.data;
    }
    if (path !== this.wallpaperPath) {
      this.revokeWallpaper();
      this.wallpaperPath = path;
      this.emit({ wallpaperSrc: newBlob ? URL.createObjectURL(newBlob) : null });
    }
    this.confirmed = { ...DEFAULT_APPEARANCE, ...data.settings };
    this.emit({ settings: { ...this.confirmed, ...this.pending }, workspaceUnique: data.workspace_unique });
  }

  private async refreshGreeting() {
    if (!this.token || this.greetingWriting) return;
    const epoch = this.epoch, generation = ++this.greetingReadGeneration;
    const isCurrent = () => epoch === this.epoch && generation === this.greetingReadGeneration;
    try {
      const { data } = await this.client.get<{ greeting_name: string | null }>(ROOT, { signal: this.abort.signal, headers: this.headers() });
      if (isCurrent()) this.emit({
        greetingName: data.greeting_name?.trim() || null, greetingReady: true,
        greetingError: null,
      });
    } catch {
      if (isCurrent()) this.emit({ greetingReady: false, greetingError: "Account greeting is unavailable. Try again." });
    }
  }

  private async refreshAppearance() {
    if (!this.token || this.draining || this.state.wallpaperPending || this.appearanceWrites > 0) return;
    const epoch = this.epoch, generation = ++this.appearanceReadGeneration;
    const isCurrent = () => epoch === this.epoch && generation === this.appearanceReadGeneration;
    try {
      const { data } = await this.client.get<Presentation>(PRESENTATION, { signal: this.abort.signal, headers: this.headers(), params: { workspace_id: this.workspace } });
      if (!isCurrent()) return;
      await this.adopt(data, epoch, isCurrent);
      if (isCurrent()) this.emit({ ready: true, error: this.retryPatch || this.retryAction ? this.state.error : null });
    } catch {
      if (isCurrent()) this.emit({ ready: false, error: "Account appearance sync is unavailable. Try again." });
    }
  }

  async refresh() {
    await Promise.all([this.refreshGreeting(), this.refreshAppearance()]);
  }

  refreshDeviceAppearance() {
    if (this.deviceLocal) this.emit(readDeviceAppearance());
  }

  private saveDeviceWallpaper(src: string | null) {
    let error = null;
    try {
      if (src === null) localStorage.removeItem(WALLPAPER_STORAGE_KEY);
      else localStorage.setItem(WALLPAPER_STORAGE_KEY, src);
    } catch { error = "Couldn’t save wallpaper on this device."; }
    this.emit({ wallpaperSrc: src, error });
  }

  update(settings: Partial<Appearance>, expectedEpoch = this.epoch) {
    if (expectedEpoch !== this.epoch) return;
    if (!this.state.ready) return;
    if (this.deviceLocal) {
      let error = null;
      try {
        for (const [key, value] of Object.entries(settings)) {
          localStorage.setItem(DEVICE_KEYS[key as keyof Appearance], String(value));
        }
      } catch { error = "Couldn’t save appearance on this device."; }
      this.emit({ settings: { ...this.state.settings, ...settings }, error });
      return;
    }
    if (!this.token) return;
    this.appearanceReadGeneration += 1; this.retryAction = null;
    this.pending = { ...this.pending, ...settings }; this.retryPatch = null;
    this.emit({ settings: { ...this.state.settings, ...settings }, error: null });
    if (!this.draining) void this.drain();
  }
  private async drain() {
    const epoch = this.epoch;
    this.draining = true; this.busy();
    try {
      while (Object.keys(this.pending).length && epoch === this.epoch) {
        const settings = this.pending; this.pending = {};
        try {
          const response = await this.client.patch<Presentation>(PRESENTATION, { workspace_id: this.workspace, settings }, { signal: this.abort.signal, headers: this.headers() });
          if (epoch !== this.epoch) return;
          await this.adopt(response.data, epoch);
        } catch {
          if (epoch !== this.epoch) return;
          this.retryPatch = { ...settings, ...this.pending }; this.pending = {};
          this.emit({ settings: this.confirmed, error: "Couldn’t save appearance. Try again." });
          break;
        }
      }
    } finally {
      if (epoch === this.epoch) { this.draining = false; this.busy(); }
    }
  }

  async saveGreeting(greetingName: string | null, expectedEpoch = this.epoch): Promise<boolean> {
    if (expectedEpoch !== this.epoch) return false;
    if (!this.token || !this.state.greetingReady || this.greetingWriting) return false;
    const epoch = this.epoch; this.greetingReadGeneration += 1; this.greetingWriting = true; this.busy();
    try {
      const response = await this.client.patch<{ greeting_name: string | null }>(ROOT, { greeting_name: greetingName }, { signal: this.abort.signal, headers: this.headers() });
      if (epoch !== this.epoch) return false;
      this.emit({ greetingName: response.data.greeting_name, greetingError: null });
      return true;
    } catch {
      if (epoch === this.epoch) { this.emit({ greetingError: "Couldn’t save your greeting name. Try again." }); }
      return false;
    } finally { if (epoch === this.epoch) { this.greetingWriting = false; this.busy(); } }
  }

  async setWorkspaceUnique(unique: boolean, expectedEpoch = this.epoch) {
    if (expectedEpoch !== this.epoch) return;
    if (!this.token || !this.state.ready || this.state.saving) return;
    const epoch = this.epoch; this.appearanceReadGeneration += 1; this.retryAction = null; this.workspaceWritePending = true; this.appearanceWrites += 1; this.busy();
    try {
      const response = await this.client.patch<Presentation>(PRESENTATION, { workspace_id: this.workspace, workspace_unique: unique }, { signal: this.abort.signal, headers: this.headers() });
      await this.adopt(response.data, epoch);
      if (epoch === this.epoch) this.emit({ error: null });
    } catch { if (epoch === this.epoch) { this.retryAction = () => { void this.setWorkspaceUnique(unique, epoch); }; this.emit({ error: "Couldn’t change appearance sync. Try again." }); } }
    finally { if (epoch === this.epoch) { this.workspaceWritePending = false; this.appearanceWrites -= 1; this.busy(); } }
  }

  // Downloads can overlap, but writes must settle in order. Aborting a request
  // would not undo a server commit. Skip superseded intents before dispatch and
  // never let their responses or retries replace a newer selection.
  private async selectWallpaper(
    prepare: () => Promise<Blob | null>,
    epoch: number,
    sourceError = "Couldn’t read the selected wallpaper.",
  ) {
    if (epoch !== this.epoch || !this.state.ready || this.workspaceWritePending || (!this.deviceLocal && !this.token)) return;
    const intent = ++this.wallpaperIntent;
    const current = () => epoch === this.epoch && intent === this.wallpaperIntent;
    this.appearanceReadGeneration += 1; this.retryAction = null; this.busy(true);
    try {
      let blob: Blob | null;
      try { blob = await prepare(); }
      catch { if (current()) this.emit({ error: sourceError }); return; }
      if (!current()) return;
      if (blob && (blob.size > 5 * 1024 * 1024 || (this.deviceLocal && !/^image\//i.test(blob.type)))) {
        this.emit({ error: "Choose an image up to 5 MB." });
        return;
      }
      if (this.deviceLocal) {
        if (!blob) { this.saveDeviceWallpaper(null); return; }
        try {
          const src = await new Promise<string>((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => typeof reader.result === "string" ? resolve(reader.result) : reject();
            reader.onerror = reject;
            reader.readAsDataURL(blob);
          });
          if (current()) this.saveDeviceWallpaper(src);
        } catch { if (current()) this.emit({ error: sourceError }); }
        return;
      }
      const write = this.wallpaperWrites.then(async () => {
        if (!current()) return;
        this.appearanceWrites += 1; this.busy();
        try {
          const response = blob
            ? await this.client.put<Presentation>(PRESENTATION + "/wallpaper", blob, { params: { workspace_id: this.workspace }, signal: this.abort.signal, headers: { ...this.headers(), "Content-Type": blob.type || "application/octet-stream" } })
            : await this.client.patch<Presentation>(PRESENTATION, { workspace_id: this.workspace, clear_wallpaper: true }, { signal: this.abort.signal, headers: this.headers() });
          await this.adopt(response.data, epoch, current);
          if (current()) this.emit({ error: null });
        } catch {
          if (current()) {
            this.retryAction = () => { void this.uploadWallpaper(blob, epoch); };
            this.emit({ error: "Couldn’t save wallpaper. Choose a still PNG, JPEG or WebP up to 5 MB." });
          }
        } finally { if (epoch === this.epoch) { this.appearanceWrites -= 1; this.busy(); } }
      });
      this.wallpaperWrites = write;
      await write;
    } finally { if (current()) this.busy(false); }
  }

  async uploadWallpaper(blob: Blob | null, expectedEpoch = this.epoch) {
    return this.selectWallpaper(async () => blob, expectedEpoch);
  }

  async wallpaperFromSource(src: string | null, expectedEpoch = this.epoch) {
    if (expectedEpoch !== this.epoch || !this.state.ready) return;
    if (src === null) return this.uploadWallpaper(null, expectedEpoch);
    if (this.deviceLocal) {
      const normalized = normalizeWallpaperAssetUrl(src);
      if (normalized) {
        this.wallpaperIntent += 1;
        this.saveDeviceWallpaper(normalized);
        this.busy(false);
      }
      return;
    }
    return this.selectWallpaper(async () => {
      const url = new URL(src, window.location.href);
      if (url.origin === window.location.origin && url.pathname.startsWith("/peekaboo-demo/")) {
        // Bundled demo images remain selectable; send no account credential to
        // the static asset server, then use the same validated account upload.
        const response = await fetch(url.href, { signal: this.abort.signal, credentials: "omit", cache: "no-store", redirect: "error" });
        if (!response.ok) throw new Error("Image unavailable");
        return response.blob();
      }
      // Never attach credentials to arbitrary image hosts or persist signed URLs.
      const apiOrigin = new URL(this.client.defaults.baseURL || "/", window.location.href).origin;
      if (
        !["http:", "https:"].includes(url.protocol) || url.username || url.password ||
        ![window.location.origin, apiOrigin].includes(url.origin) || !/^\/(?:api\/)?media\//.test(url.pathname)
      ) throw new Error("Unsupported image source");
      // An absolute URL keeps the signed FILE route separate from /api/media.
      url.hash = "";
      const response = await this.client.get<Blob>(url.href, { responseType: "blob", signal: this.abort.signal, headers: this.headers() });
      return response.data;
    }, expectedEpoch, "Choose a wallpaper from your images or upload a file.");
  }

  retryGreeting(expectedEpoch = this.epoch) {
    if (expectedEpoch === this.epoch) void this.refreshGreeting();
  }

  retry(expectedEpoch = this.epoch) {
    if (expectedEpoch !== this.epoch) return;
    if (!this.state.ready) { void this.refreshAppearance(); return; }
    if (this.retryPatch) { const patch = this.retryPatch; this.retryPatch = null; this.update(patch); }
    else if (this.retryAction) { const retry = this.retryAction; this.retryAction = null; retry(); }
    else void this.refreshAppearance();
  }
}

export const accountPresentation = new AccountPresentationController();
registerWallpaperWriter((src, epoch) => { void accountPresentation.wallpaperFromSource(src, epoch); });

function presentationAuthority(auth: AuthState) {
  const signedIn = auth.ready && auth.status === "authenticated";
  const token = signedIn ? auth.token ?? null : null;
  // Auth state reaches authenticated without a bearer only via local API-key
  // authority. Do not infer a mode from hostname or failed account requests.
  const deviceLocal = signedIn && !token && getRuntimeConfigSync().authMode === "local";
  return { token, deviceLocal };
}

// Media tiles only need a command. Bind it when opening the menu instead
// of subscribing every tile to appearance or rendering the active wallpaper.
export function captureWallpaperSourceAction(src: string | null): () => void {
  const { token, deviceLocal } = presentationAuthority(getAuthState());
  const { epoch } = accountPresentation.getSnapshot();
  const authorized = () => {
    if ((!token && !deviceLocal) || !accountPresentation.matches(token, deviceLocal) || accountPresentation.getSnapshot().epoch !== epoch) return false;
    const current = presentationAuthority(getAuthState());
    return current.token === token && current.deviceLocal === deviceLocal;
  };
  if (!authorized()) return () => {};
  return () => {
    if (authorized()) setWallpaperPreference(src, epoch);
  };
}

export function useAccountPresentation() {
  const { token, deviceLocal } = presentationAuthority(useAuthState());
  const state = useSyncExternalStore(accountPresentation.subscribe, accountPresentation.getSnapshot, () => EMPTY);
  return accountPresentation.matches(token, deviceLocal) ? state : EMPTY;
}

export function useAccountPresentationSession() {
  const { token, deviceLocal } = presentationAuthority(useAuthState());
  useEffect(() => { accountPresentation.connect(token, deviceLocal); }, [token, deviceLocal]);
  useEffect(() => {
    const refresh = () => { if (document.visibilityState !== "hidden") void accountPresentation.refresh(); };
    const refreshDevice = (event: StorageEvent) => {
      if (event.key === null || event.key === WALLPAPER_STORAGE_KEY || Object.values(DEVICE_KEYS).some((key) => key === event.key)) {
        accountPresentation.refreshDeviceAppearance();
      }
    };
    window.addEventListener("storage", refreshDevice);
    window.addEventListener("focus", refresh); document.addEventListener("visibilitychange", refresh);
    const interval = window.setInterval(refresh, 30000);
    return () => { window.clearInterval(interval); window.removeEventListener("storage", refreshDevice); window.removeEventListener("focus", refresh); document.removeEventListener("visibilitychange", refresh); };
  }, []);
  return useAccountPresentation();
}
