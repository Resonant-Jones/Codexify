import {
  render,
  screen,
  cleanup,
  fireEvent,
  waitFor,
  act,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import {
  LIVE_EVENT_CONNECTION_STATES,
  RUNTIME_HEALTH_STATUSES,
} from "@/contracts/runtimeTokens";
import { resetPersonaStudioApiMock } from "@/features/personaStudio/__tests__/personaStudioApiMock";
import {
  MIN_WORKSPACE_PRIMARY_PANE_WIDTH,
  getWorkspaceLayoutStorageKeyForThread,
  getWorkspacePaneRatioForLayoutMode,
  type WorkspaceLayoutMode,
} from "@/features/workspace/state/useWorkspaceLayoutMode";
import { requestWorkspaceOpen } from "@/features/workspace/state/useWorkspaceState";
import { STRUCTURED_MIME } from "@/features/workspace/structuredDocument";
import api from "@/lib/api";
import { normalizeMediaUrl } from "@/lib/mediaUrl";
import { resetAccountAppearanceFixture, setAccountAppearanceFixture, wallpaperSelections } from "@/test/accountPresentationHarness";

vi.mock("@/features/settings/accountPresentation", async () => import("@/test/accountPresentationHarness"));

const runtimeHealthState = {
  status: RUNTIME_HEALTH_STATUSES.HEALTHY,
  failureKind: null,
  llmDetail: null,
  lastSuccessAt: Date.parse("2026-03-20T12:00:00Z"),
  backendReachable: true,
  chatHealthy: true,
  llmHealthy: true,
  liveEventsStatus: LIVE_EVENT_CONNECTION_STATES.CONNECTED,
  lastCheckedAt: Date.parse("2026-03-20T12:00:00Z"),
  stale: false,
  diagnostics: {
    resolvedApiBaseUrl: "http://localhost:8888",
    resolvedApiBaseUrlSource: "vite-dev",
    apiKeyPresent: true,
    apiKeySource: "vite-dev",
    hydrationState: "ready" as const,
    nativeCommandStatus: "ready",
    authSource: "vite-dev",
    chat: {
      endpoint: "/health/chat",
      httpStatus: 200,
      transportErrorClass: null,
      parsedStatus: "ok",
      parsedOk: true,
      detailsStatus: "ok",
      detailsOk: true,
      providerRuntimeAvailable: true,
      endpointResolutionState: "ready",
      failureReason: null,
    },
    llm: {
      endpoint: "/api/health/llm",
      httpStatus: 200,
      transportErrorClass: null,
      parsedStatus: "ok",
      parsedOk: true,
      detailsStatus: "ok",
      detailsOk: true,
      providerRuntimeAvailable: true,
      endpointResolutionState: "ready",
      failureReason: null,
    },
    liveEvents: {
      connectionState: LIVE_EVENT_CONNECTION_STATES.CONNECTED,
      statusUpdatedAt: Date.parse("2026-03-20T12:00:00Z"),
      connected: true,
    },
    failureKind: null,
    lastSuccessAt: Date.parse("2026-03-20T12:00:00Z"),
    lastFailedAt: null,
    lastCheckedAt: Date.parse("2026-03-20T12:00:00Z"),
    currentComputedStateSource: "live-poll" as const,
  },
};
const routeCapabilityState = {
  ready: true,
  state: "available" as const,
};
const authRouteCapabilityState = {
  ready: true,
  state: "available" as "available" | "unavailable" | "unknown",
};
const listCodexEntriesSpy = vi.hoisted(() => vi.fn(async () => []));
const guardianShellPropsSpy = vi.hoisted(() => vi.fn());
const documentsSidebarPropsSpy = vi.hoisted(() => vi.fn());
const roomModePropsSpy = vi.hoisted(() => vi.fn());
const authTestState = vi.hoisted(() => ({
  auth: { ready: true, status: "authenticated" as const, token: "test-token" },
  gateAllowed: true,
}));

function setAuthenticatedAuthState() {
  authTestState.auth = { ready: true, status: "authenticated", token: "test-token" };
  authTestState.gateAllowed = true;
}

function setUnauthenticatedAuthState() {
  authTestState.auth = { ready: true, status: "unauthenticated" };
  authTestState.gateAllowed = false;
}

const uploaderState = vi.hoisted(() => ({
  configs: [] as Array<{
    onImages?: (items: Array<Record<string, unknown>>) => void;
    projectId?: number | string;
    disabled?: boolean;
  }>,
}));

vi.mock("@/hooks/useRuntimeHealth", () => ({
  default: () => runtimeHealthState,
}));

vi.mock("@/lib/runtimeRouteCapabilities", () => ({
  useRuntimeRouteCapability: (label: string) => ({
    ready:
      label === "auth"
        ? authRouteCapabilityState.ready
        : routeCapabilityState.ready,
    state:
      label === "auth"
        ? authRouteCapabilityState.state
        : routeCapabilityState.state,
    mounted: [],
    declared: {},
  }),
}));

vi.mock("@/hooks/useLiveEvents", () => ({
  useLiveEvents: () => ({
    lastEvent: null,
    subscribe: () => () => {},
    connected: true,
    connectionStatus: LIVE_EVENT_CONNECTION_STATES.CONNECTED,
    statusUpdatedAt: Date.now(),
  }),
}));

vi.mock("@/hooks/useWallpaperUrl", () => ({
  useWallpaperUrl: () => ({ wallpaperUrl: null }),
}));

vi.mock("@/features/personaStudio/personaStudioApi", async () =>
  (await import("@/features/personaStudio/__tests__/personaStudioApiMock"))
    .personaStudioApiMock
);

vi.mock("@/hooks/useUploader", () => ({
  default: (config: {
    onImages?: (items: Array<Record<string, unknown>>) => void;
  }) => {
    uploaderState.configs.push(config);
    return {
      handleFiles: vi.fn(),
      onDrop: vi.fn(),
      onDragOver: vi.fn(),
      pick: vi.fn(),
      uploading: false,
    };
  },
}));

vi.mock("@/hooks/useBreakpoint", () => ({
  useBreakpoint: () => "lg",
}));

vi.mock("@/lib/authState", () => ({
  useAuthState: () => authTestState.auth,
  getAuthState: () => authTestState.auth,
  subscribeAuthState: () => () => {},
  checkAuthGate: () => authTestState.gateAllowed,
}));

const cancelActiveCompletionSpy = vi.hoisted(() => vi.fn());

vi.mock("@/state/session/SessionSpine", () => ({
  SessionSpine: class {
    static getRegisteredSpine() {
      return {
        isComposerBlocked: () => false,
        getActiveCompletion: () => null,
        consumeAcceptedLiveEvent: vi.fn(),
        findTabIdForThread: () => null,
        getActiveTabId: () => null,
        rememberSubmittedDraft: vi.fn(),
        startCompletion: vi.fn(),
        attachCompletionIdentity: vi.fn(),
        failActiveCompletion: vi.fn(),
        cancelActiveCompletion: cancelActiveCompletionSpy,
      };
    }
    static subscribeActiveSpine() {
      return () => {};
    }
  },
}));

vi.mock("@/api/codex", () => ({
  listCodexEntries: listCodexEntriesSpy,
}));

vi.mock("@/lib/api", () => ({
  fetchChatThread: vi.fn(),
  buildChatThreadsPath: () => "/api/chat/threads",
  buildAuthenticatedFetchInit: (init: RequestInit = {}) => init,
  default: {
    get: vi.fn(async () => ({ data: {} })),
    post: vi.fn(async () => ({ data: {} })),
    delete: vi.fn(async () => ({ data: {} })),
    interceptors: {
      request: { use: vi.fn(() => 1), eject: vi.fn() },
      response: { use: vi.fn(() => 2), eject: vi.fn() },
    },
  },
}));

vi.mock("@/components/ui/button", () => ({
  Button: ({
    children,
    ...props
  }: ButtonHTMLAttributes<HTMLButtonElement>) => (
    <button {...props}>{children}</button>
  ),
}));

vi.mock("@/components/ui/input", () => ({
  Input: (props: Record<string, unknown>) => <input {...props} />,
}));

vi.mock("@/components/ui/RefractiveGlassCard", () => ({
  default: ({ children }: { children?: ReactNode }) => <>{children ?? null}</>,
}));

vi.mock("@/components/surface/FrameCard", () => ({
  default: ({
    children,
    ariaLabel,
    depth: _depth,
    selected: _selected,
    hoverPop: _hoverPop,
    refractiveFallback: _refractiveFallback,
    shimmerMode: _shimmerMode,
    liquidBezel: _liquidBezel,
    liquidBezelWidth: _liquidBezelWidth,
    fill: _fill,
    ...props
  }: HTMLAttributes<HTMLDivElement> & {
    ariaLabel?: string;
    children?: ReactNode;
    depth?: number;
    selected?: boolean;
    hoverPop?: boolean;
    refractiveFallback?: boolean;
    shimmerMode?: "subtle" | "strong" | "ambient";
    liquidBezel?: boolean;
    liquidBezelWidth?: number;
    fill?: boolean;
  }) => {
    void _depth;
    void _selected;
    void _hoverPop;
    void _refractiveFallback;
    void _shimmerMode;
    void _liquidBezel;
    void _liquidBezelWidth;
    void _fill;
    return (
      <div {...props} aria-label={ariaLabel ?? props["aria-label"]}>
        {children ?? null}
      </div>
    );
  },
}));

vi.mock("@/features/chat/GuardianChat", () => ({
  default: () => <div data-testid="guardian-chat-mock" />,
}));

vi.mock("@/features/workspace/WorkspacePane", () => ({
  default: () => <div data-testid="workspace-pane-mock" />,
}));

vi.mock("@/components/dashboard/DashboardView", () => ({
  default: ({
    onRequestNewThread,
    onRequestNewProject,
    gallery,
    onNavigateDocuments,
    onNavigateGallery,
  }: {
    onRequestNewProject: () => void;
    onRequestNewThread: () => void;
    onNavigateDocuments: () => void;
    onNavigateGallery: () => void;
    gallery?: Array<{ src: string; prompt: string }>;
  }) => (
    <div data-testid="dashboard-view-mock">
      <button type="button" onClick={onRequestNewThread}>
        New Thread
      </button>
      <button type="button" onClick={onRequestNewProject}>
        New Project
      </button>
      <button onClick={onNavigateDocuments}>See all Feed documents</button>
      <button onClick={onNavigateGallery}>See all Feed images</button>
      <div data-testid="dashboard-gallery-mock">
        {(gallery ?? []).map((item) => (
          <span key={item.src}>{item.prompt}</span>
        ))}
      </div>
    </div>
  ),
}));

vi.mock("@/features/settings/SettingsView", () => ({
  default: ({ onOpenConfigurationInspector }: { onOpenConfigurationInspector?: () => void }) => (
    <div data-testid="settings-view-mock">
      <button onClick={onOpenConfigurationInspector}>Open Configuration Inspector</button>
    </div>
  ),
}));

vi.mock("@/components/ErrorBoundary", () => ({
  default: ({ children }: { children?: ReactNode }) => <>{children ?? null}</>,
}));

vi.mock("@/components/documents/DocumentsView", () => ({
  default: ({
    projectId,
    threadId,
  }: {
    projectId?: number | string | null;
    threadId?: number | string | null;
  }) => (
    <div data-testid="documents-view-mock">
      <section
        data-testid="documents-layout"
        data-documents-layout="center_lane"
        data-workspace-anchor="app-shell-right"
      >
        <div data-testid="documents-center-panel">Documents center</div>
        <div data-testid="documents-project-id">
          {projectId ?? "no-project"}
        </div>
        <div data-testid="documents-default-project-id">
          {projectId ?? "no-project"}
        </div>
        <div data-testid="documents-thread-id">
          {threadId ?? "no-thread"}
        </div>
      </section>
    </div>
  ),
}));

vi.mock("@/components/sidebar/SidebarRoot", () => ({
  default: (props: {
    threads?: Array<{ id: string }>;
    activeId?: string | null;
    projectId?: string | null;
    onSelect?: (id: string) => void;
    onProjectChange?: (id: string | null) => void;
  }) => {
    documentsSidebarPropsSpy(props);
    return <div data-testid="sidebar-root-mock">
      <div data-testid="sidebar-threads-tab">Threads</div>
      <div data-testid="sidebar-projects-tab">Projects</div>
      <button data-testid="documents-sidebar-select-thread-21" onClick={() => props.onSelect?.("21")}>
        Select thread 21
      </button>
      <button data-testid="documents-sidebar-select-project-2" onClick={() => props.onProjectChange?.("2")}>
        Select project 2
      </button>
    </div>;
  },
}));

vi.mock("@/components/persona/layout/GuardianChatWithSidebar", () => ({
  default: (props: {
    onProjectChange?: (projectId: string | null, projectName: string | null) => void;
    onSidebarSnapshot?: (snapshot: unknown) => void;
    activeApplicationView?: string;
    applicationDestinations?: ReadonlyArray<{
      view: string;
      label: string;
      priority: "primary" | "secondary";
    }>;
    onNavigateApplicationView?: (view: string) => void;
    isApplicationNavigationExpanded?: boolean;
    onApplicationNavigationExpandedChange?: (expanded: boolean) => void;
    frameFirstMobile?: boolean;
    mobileFramePrelude?: ReactNode;
  }) => {
    guardianShellPropsSpy(props);
    return (
      <div
        data-testid="guardian-chat-with-sidebar-mock"
        data-frame-first-mobile={
          props.frameFirstMobile ? "true" : "false"
        }
        data-application-navigation-expanded={
          props.isApplicationNavigationExpanded ? "true" : "false"
        }
      >
        <div data-primary-pane="chat">
          <textarea aria-label="Test chat draft" />
        </div>
        {props.mobileFramePrelude}
        <button
          type="button"
          data-testid="guardian-toggle-application-navigation-mock"
          onClick={() =>
            props.onApplicationNavigationExpandedChange?.(
              !props.isApplicationNavigationExpanded
            )
          }
        >
          Toggle application navigation
        </button>
        <button
          type="button"
          data-testid="guardian-set-project-2"
          onClick={() => props.onProjectChange?.("2", "Launch Project")}
        >
          Set Project 2
        </button>
        <button
          type="button"
          data-testid="guardian-emit-sidebar-snapshot"
          onClick={() =>
            props.onSidebarSnapshot?.({
              threads: [
                { id: "11", title: "Thread A1", lastMessage: "", unread: 0, participants: [], projectId: "1", projectName: "Project A" },
                { id: "21", title: "Thread B1", lastMessage: "", unread: 0, participants: [], projectId: "2", projectName: "Project B" },
              ],
              activeThreadId: 11,
              selectedProjectId: 1,
              selectedProjectName: "Project A",
              activeThreadProjectId: 1,
            })
          }
        >
          Emit sidebar snapshot
        </button>
        {(props.applicationDestinations ?? []).map((destination) => (
          <button
            key={destination.view}
            type="button"
            data-testid={`guardian-mobile-nav-${destination.view}-mock`}
            aria-label={`Mock Guardian sidebar destination: ${destination.view}`}
            onClick={() =>
              props.onNavigateApplicationView?.(destination.view)
            }
          >
            {destination.label}
          </button>
        ))}
      </div>
    );
  },
}));

vi.mock("@/features/rooms/RoomMode", () => ({
  default: (props: { roomId: string; onLeave: () => void }) => {
    roomModePropsSpy(props);
    return (
      <div data-testid="room-mode-mock" data-room-id={props.roomId}>
        <button type="button" onClick={props.onLeave}>
          Leave Room
        </button>
      </div>
    );
  },
}));

vi.mock("@/components/ui/ToastPortal", () => ({
  default: () => null,
}));

vi.mock("@/components/ui/ContextMenu", () => ({
  default: ({ items, onClose }: {
    items: Array<{ label: string; onClick: () => void }>;
    onClose: () => void;
  }) => (
    <div role="menu">
      {items.map((item) => (
        <button
          key={item.label}
          type="button"
          role="menuitem"
          onClick={() => { item.onClick(); onClose(); }}
        >
          {item.label}
        </button>
      ))}
    </div>
  ),
}));

vi.mock("@/components/modals/ImageGenModal", () => ({
  ImageGenModal: () => null,
}));

vi.mock("@/components/ShareButton", () => ({
  ShareButton: () => <button type="button">Share</button>,
}));

vi.mock("@/theme", () => ({
  injectCssVars: vi.fn(),
  applySurfaceWarmth: vi.fn((base: string) => base),
  normalizeSurfaceWarmth: vi.fn((value: number) => value),
}));

let AppShell: typeof import("../AppShell").default;

beforeAll(async () => {
  AppShell = (await import("../AppShell")).default;
});

const mockApi = api as {
  get: ReturnType<typeof vi.fn>;
  post: ReturnType<typeof vi.fn>;
  delete: ReturnType<typeof vi.fn>;
};

function installMatchMedia(prefersDark = false) {
  window.matchMedia = ((query: string) => ({
    matches: query === "(prefers-color-scheme: dark)" ? prefersDark : false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })) as unknown as typeof window.matchMedia;
}

function renderWordmark(themeMode: "light" | "dark") {
  setAccountAppearanceFixture({ settings: { theme_mode: themeMode } });
  render(<AppShell />);
  return screen.findByRole("button", { name: "Codexify" });
}

function setRoutePath(pathname: string) {
  window.history.pushState({}, "", pathname);
}

function setRouteThread(threadId: number | null) {
  setRoutePath(threadId == null ? "/chat" : `/chat/${threadId}`);
}

function notifyRouteChange() {
  window.dispatchEvent(new PopStateEvent("popstate"));
}

function setWorkspaceThreadPosture(
  threadId: number | string | null,
  layoutMode: WorkspaceLayoutMode
) {
  window.localStorage.setItem(
    getWorkspaceLayoutStorageKeyForThread(threadId),
    layoutMode
  );
}

function readPaneBasis(element: HTMLElement): number {
  return Number.parseFloat(element.getAttribute("data-pane-basis") ?? "0");
}

function setViewportWidth(width: number) {
  Object.defineProperty(window, "innerWidth", {
    configurable: true,
    writable: true,
    value: width,
  });
  window.dispatchEvent(new Event("resize"));
}

describe("AppShell canonical desktop geometry", () => {
  it("inherits the canonical registry without desktop geometry overrides", async () => {
    const { injectCssVars } = await vi.importActual<typeof import("@/theme")>("@/theme");
    injectCssVars();
    installMatchMedia(false);
    localStorage.setItem("cfy.lastView", "guardian");
    setViewportWidth(1280);

    const { container } = render(<AppShell />);
    const shell = container.firstElementChild as HTMLElement;
    const root = document.documentElement.style;
    const expected = {
      "--radius-micro": "12px",
      "--radius-tile": "20px",
      "--card-radius": "var(--radius-tile)",
      "--edge-chrome": "6px",
      "--shell-gap": "16px",
      "--viewport-radius": "var(--radius-tile)",
      "--card-pad": "12px",
      "--frame": "1.5px",
      "--bezel": "6px",
      "--rim": "var(--frame)",
      "--dock-radius": "var(--radius-tile)",
      "--dock-padding": "0.35rem",
      "--dock-border": "var(--frame)",
    };

    for (const [token, value] of Object.entries(expected)) {
      expect(root.getPropertyValue(token)).toBe(value);
      expect(shell.style.getPropertyValue(token)).toBe("");
    }
    expect(root.getPropertyValue("--tile-radius")).toBe("var(--radius-tile)");
    expect(root.getPropertyValue("--radius")).toBe("var(--tile-radius)");
    expect(root.getPropertyValue("--board-edge")).toBe("var(--edge-chrome)");
    expect(root.getPropertyValue("--gutter")).toBe("var(--shell-gap)");
  });
});

beforeEach(() => {
  resetAccountAppearanceFixture();
  setViewportWidth(1280);
  setAuthenticatedAuthState();
});

describe("AppShell Stop request authority", () => {
  afterEach(() => { cleanup(); vi.clearAllMocks(); });

  it("does not terminalize the session when a Stop POST is dispatched", () => {
    installMatchMedia(false);
    localStorage.setItem("cfy.lastView", "guardian");
    render(<AppShell />);
    const interceptor = vi.mocked(api.interceptors.request.use).mock.calls.at(-1)?.[0];
    expect(interceptor).toBeTypeOf("function");
    const config = { method: "post", url: "/api/tasks/accepted-task/cancel", data: {} };

    expect(interceptor?.(config as any)).toBe(config);

    expect(cancelActiveCompletionSpy).not.toHaveBeenCalled();
  });
});

describe("AppShell logo wordmark color contract", () => {
  beforeEach(() => {
    setAuthenticatedAuthState();
    localStorage.clear();
    uploaderState.configs = [];
    installMatchMedia(false);
    document.documentElement.classList.remove("dark");
    setRouteThread(null);
  routeCapabilityState.ready = true;
  routeCapabilityState.state = "available";
  resetPersonaStudioApiMock();
  listCodexEntriesSpy.mockClear();
  mockApi.get.mockClear();
    mockApi.post.mockClear();
    mockApi.delete.mockClear();
  });

  afterEach(() => {
    vi.clearAllMocks();
    cleanup();
  });

  it(
    "binds the wordmark to a theme token instead of a raw color literal across light and dark themes",
    async () => {
      const lightWordmark = await renderWordmark("light");
      await waitFor(() => {
        expect(lightWordmark.style.color).toBe("var(--text-on-accent)");
      });
      expect(lightWordmark.getAttribute("style")).not.toMatch(/#|rgb|hsl/i);

      const lightShell = lightWordmark.closest(
        "div[style*='--text-on-accent:']"
      );
      expect(lightShell).not.toBeNull();
      expect(lightShell?.getAttribute("style")).toContain("--text: #111827");
      expect(lightShell?.getAttribute("style")).toContain(
        "--text-on-accent: #111827"
      );

      cleanup();

      const darkWordmark = await renderWordmark("dark");
      await waitFor(() => {
        expect(darkWordmark.style.color).toBe("var(--text-on-accent)");
      });
      expect(darkWordmark.getAttribute("style")).not.toMatch(/#|rgb|hsl/i);

      const darkShell = darkWordmark.closest(
        "div[style*='--text-on-accent:']"
      );
      expect(darkShell).not.toBeNull();
      expect(darkShell?.getAttribute("style")).toContain("--text: #ffffff");
      expect(darkShell?.getAttribute("style")).toContain(
        "--text-on-accent: #f9fafb"
      );
    },
    15_000
  );

  it("skips codex bootstrap when the restricted profile marks codex unavailable", () => {
    routeCapabilityState.state = "unavailable";

    render(<AppShell />);

    expect(listCodexEntriesSpy).not.toHaveBeenCalled();
  });

  it("refreshes a stale stored general project id before loading media", async () => {
    localStorage.setItem("cfy.generalProjectId", "1");
    localStorage.setItem("cfy.defaultProjectId", "1");

    const documentProjectIds: Array<number | undefined> = [];
    mockApi.get.mockImplementation(async (path: string, options?: any) => {
      if (path === "/api/projects") {
        return {
          data: {
            projects: [
              { id: 7, name: "General" },
              { id: 8, name: "Research" },
            ],
          },
        };
      }

      if (path === "/media/document-artifacts") {
        documentProjectIds.push(options?.params?.project_id);
        expect(options?.params?.project_id).not.toBe(1);
        return { data: { documents: [] } };
      }

      return { data: {} };
    });

    render(<AppShell />);

    await waitFor(() => {
      expect(mockApi.get).toHaveBeenCalledWith("/api/projects");
    });

    expect(documentProjectIds).not.toContain(1);

    await waitFor(() => {
      expect(localStorage.getItem("cfy.generalProjectId")).toBe("7");
      expect(localStorage.getItem("cfy.defaultProjectId")).toBe("7");
      expect(localStorage.getItem("cfy.generalProjectIdTrusted")).toBe("1");
    });
  });

  it.each(["account", "endpoint", "project", "thread"].flatMap((change) =>
    [false, true].map((nested) => ({ change, nested }))
  ))("retires the Library activity on $change change (nested=$nested)", async ({ change, nested }) => {
    setRoutePath("/library");
    const original = mockApi.get.getMockImplementation();
    const dialog = HTMLDialogElement.prototype;
    dialog.showModal = function () { this.open = true; };
    dialog.close = function () { this.open = false; };
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url.includes("/child/structured?") ? Response.json({
        id: "child", title: "Private child", provider: "Archive", kind: "page", blocks: [], tables: [],
      }) : url.includes("/structured?") ? Response.json({
        id: "root", title: "Private root", provider: "Archive", kind: "page", tables: [],
        blocks: [{ kind: "child_document", target: { id: "child", title: "Notes" }, runs: [], children: [] }],
      }) : Response.json({})
    ));
    mockApi.get.mockImplementation(async (path: string, options) => {
      if (path === "/api/projects") return { data: [{ id: 7, name: "General" }] };
      const documents = options?.params?.project_id === 7
        ? [{ id: "root", artifact_type: "uploaded", mime_type: STRUCTURED_MIME, title: "Journal" }]
        : [];
      return { data: { count: documents.length, documents } };
    });
    try {
      const { rerender } = render(<AppShell />);
      fireEvent.click(await screen.findByRole("button", { name: "Open in Spaces" }));
      await screen.findByRole("heading", { name: "Private root" });
      if (nested) {
        fireEvent.click(screen.getByRole("button", { name: "Notes" }));
        await screen.findByRole("heading", { name: "Private child" });
      }
      if (change === "account") {
        authTestState.auth = { ready: true, status: "authenticated", token: "account-b" };
        rerender(<AppShell />);
      } else if (change === "project" || change === "thread") {
        fireEvent.click(screen.getByTestId(change === "project"
          ? "documents-sidebar-select-project-2" : "documents-sidebar-select-thread-21"));
      } else {
        const { initRuntimeConfig, getRuntimeConfigSync } = await import("@/lib/runtimeConfig");
        vi.stubEnv("VITE_API_BASE_URL", "/other/api");
        await act(async () => { await initRuntimeConfig({ force: true }); });
        expect(getRuntimeConfigSync().apiBaseUrl).toBe("/other/api");
      }
      await act(async () => {});
      expect(screen.queryByText("Private root")).toBeNull();
      expect(screen.queryByText("Private child")).toBeNull();
      expect(screen.queryByRole("dialog", { name: "Spaces document" })).toBeNull();
    } finally {
      vi.unstubAllGlobals();
      if (change === "endpoint") {
        vi.unstubAllEnvs();
        const { initRuntimeConfig } = await import("@/lib/runtimeConfig");
        await act(async () => { await initRuntimeConfig({ force: true }); });
      }
      if (original) mockApi.get.mockImplementation(original);
    }
  });

  it.each(["account", "logout", "endpoint", "dismiss", "return-account", "return-logout", "return-endpoint", "superseded"])(
    "retires pending handoffs and document return destinations on %s",
    async (change) => {
      setAuthenticatedAuthState();
      setRoutePath("/chat/42");
      const original = mockApi.get.getMockImplementation();
      const { fetchChatThread } = await import("@/lib/api");
      let finish!: () => void;
      vi.mocked(fetchChatThread).mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finish = () =>
              resolve({ thread: { id: 42, project_id: 7 } } as Awaited<
                ReturnType<typeof fetchChatThread>
              >);
          })
      );
      HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
      };
      HTMLDialogElement.prototype.close = function () {
        this.open = false;
      };
      vi.stubGlobal(
        "fetch",
        vi.fn(async (url: string) =>
          url.endsWith("/guardian-access")
            ? Response.json({
                document_id: "root",
                project_id: 7,
                project_name: "General",
                enabled: true,
                embedding_status: "ready",
              })
            : Response.json(
                {
                  id: "root",
                  title: "Journal",
                  kind: "page",
                  blocks: [],
                  tables: [],
                  provider: "Archive",
                },
                { headers: { "X-Guardian-Document-Access": "available" } }
              )
        )
      );
      mockApi.get.mockImplementation(async (path: string) => {
        if (path === "/api/projects") return { data: [{ id: 7, name: "General" }] };
        return {
          data: {
            count: 1,
            documents: [
              {
                id: "root",
                artifact_type: "uploaded",
                mime_type: STRUCTURED_MIME,
                title: "Journal",
              },
            ],
          },
        };
      });
      try {
        const { rerender } = render(<AppShell />);
        await screen.findByTestId("guardian-chat-with-sidebar-mock");
        const shell = guardianShellPropsSpy.mock.calls.at(-1)?.[0];
        shell.conversationOrigin.current = {
          spine: { getActiveTabId: () => "one", getActiveTab: () => ({ threadId: "42" }) },
          threadId: 42,
          tabId: "one",
          projectId: 7,
          title: "Fieldwork",
        };
        act(() => shell.onNavigateApplicationView("library"));
        fireEvent.click(await screen.findByRole("button", { name: "Open in Spaces" }));
        fireEvent.click(await screen.findByRole("button", { name: "Ask Guardian" }));
        await waitFor(() => expect(finish).toBeDefined());
        const returning = change.startsWith("return-") || change === "superseded";
        let bookmark: { open: () => void; retire: () => void } | undefined;
        if (returning) {
          await act(async () => finish());
          await waitFor(() => expect(guardianShellPropsSpy.mock.calls.at(-1)?.[0].documentReturn).toBeDefined());
          const chat = guardianShellPropsSpy.mock.calls.at(-1)?.[0];
          bookmark = chat.documentReturn;
          expect(chat.question.id).toBe("root");
          act(() => chat.question.clear());
          expect(guardianShellPropsSpy.mock.calls.at(-1)?.[0].documentReturn).toBeDefined();
        }
        if (change === "superseded") {
          act(() => bookmark?.retire());
        } else if (change.endsWith("endpoint")) {
          const { initRuntimeConfig } = await import("@/lib/runtimeConfig");
          vi.stubEnv("VITE_API_BASE_URL", "/other/api");
          await act(async () => {
            await initRuntimeConfig({ force: true });
          });
        } else if (change === "dismiss") {
          fireEvent.click(screen.getByRole("button", { name: "Back to Library" }));
        } else {
          if (change.endsWith("logout")) setUnauthenticatedAuthState();
          else authTestState.auth = { ready: true, status: "authenticated", token: "different" };
          rerender(<AppShell />);
        }
        if (returning) {
          expect(guardianShellPropsSpy.mock.calls.at(-1)?.[0].documentReturn).toBeUndefined();
          act(() => bookmark?.open());
          expect(screen.queryByRole("dialog", { name: "Spaces document" })).toBeNull();
          return;
        }
        await act(async () => finish());
        expect(window.location.pathname).not.toBe("/chat/42");
        expect(guardianShellPropsSpy.mock.calls.some(([props]) => props.question)).toBe(false);
      } finally {
        vi.unstubAllGlobals();
        if (change.endsWith("endpoint")) {
          vi.unstubAllEnvs();
          const { initRuntimeConfig } = await import("@/lib/runtimeConfig");
          await act(async () => {
            await initRuntimeConfig({ force: true });
          });
        }
        if (original) mockApi.get.mockImplementation(original);
      }
    }
  );

  it("revalidates the default project and fences uploads when the account changes", async () => {
    setRoutePath("/gallery");
    mockApi.get.mockImplementation(async (path: string) => {
      if (path !== "/api/projects") return { data: {} };
      return authTestState.auth.token === "account-b"
        ? { data: [{ id: 8, name: "General", user_id: "account-b" }] }
        : { data: [{ id: 7, name: "General", user_id: "account-a" }] };
    });

    const { rerender } = render(<AppShell />);
    await waitFor(() => {
      expect(localStorage.getItem("cfy.generalProjectId")).toBe("7");
      expect(uploaderState.configs.at(-1)?.projectId).toBe(7);
      expect(uploaderState.configs.at(-1)?.disabled).toBe(false);
    });

    authTestState.auth = { ready: true, status: "authenticated", token: "account-b" };
    rerender(<AppShell />);

    expect(uploaderState.configs.at(-1)?.projectId).toBeUndefined();
    expect(uploaderState.configs.at(-1)?.disabled).toBe(true);
    await waitFor(() => {
      expect(mockApi.get.mock.calls.filter(([path]) => path === "/api/projects")).toHaveLength(2);
      expect(localStorage.getItem("cfy.generalProjectId")).toBe("8");
      expect(uploaderState.configs.at(-1)?.projectId).toBe(8);
      expect(uploaderState.configs.at(-1)?.disabled).toBe(false);
    });
  });

  it("honors the /flow-builder route on initial render", async () => {
    localStorage.setItem("cfy.lastView", "dashboard");
    setRoutePath("/flow-builder?mode=expertise");

    render(<AppShell />);

    expect(await screen.findByTestId("flow-builder-page")).toBeInTheDocument();
    expect(screen.getByTestId("flow-builder-page")).toHaveAttribute(
      "data-flow-builder-mode",
      "expertise"
    );
  });

  it("keeps the prior Guardian route reachable from Flow Builder even after the draft fields take focus", async () => {
    const user = userEvent.setup();
    localStorage.setItem("cfy.lastView", "guardian");
    setRoutePath("/flow-builder?mode=expertise");

    render(<AppShell />);

    await user.click(await screen.findByTestId("flow-builder-mode-expertise"));

    const objective = await screen.findByTestId("flow-builder-draft-objective");
    objective.focus();

    await user.click(screen.getByTestId("flow-builder-return-guardian"));

    await waitFor(() => {
      expect(window.location.pathname).toBe("/chat");
    });
    expect(screen.getByTestId("guardian-chat-with-sidebar-mock")).toBeInTheDocument();
  });
});

describe("AppShell Guardian mobile navigation seam", () => {
  beforeEach(() => {
    localStorage.clear();
    uploaderState.configs = [];
    installMatchMedia(false);
    setRoutePath("/chat");
    routeCapabilityState.ready = true;
    routeCapabilityState.state = "available";
    authRouteCapabilityState.ready = true;
    authRouteCapabilityState.state = "available";
    resetPersonaStudioApiMock();
    guardianShellPropsSpy.mockClear();
    mockApi.get.mockClear();
    mockApi.post.mockClear();
    mockApi.delete.mockClear();
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it.each([390, 1200])("retains the Inspector on thread refresh at width %s and honors navigation", async (width) => {
    setViewportWidth(width);
    setRoutePath("/settings");
    setAuthenticatedAuthState();
    render(<AppShell />);
    fireEvent.click(await screen.findByRole("button", { name: "Open Configuration Inspector" }));
    await screen.findByRole("heading", { name: "Unable to load configuration snapshot" });
    const inspectorRequests = () => mockApi.get.mock.calls.filter(([url]) => url === "/api/operator/configuration").length;
    expect(inspectorRequests()).toBe(1);
    expect(window.location.pathname).toBe("/settings");
    if (width === 390) {
      expect(screen.queryByTestId("app-shell-top-chrome")).not.toBeInTheDocument();
      expect(screen.getByTestId("phone-primary-frame-header")).toBeInTheDocument();
    }
    act(() => { window.dispatchEvent(new CustomEvent("cfy:threads:refresh")); });
    expect(screen.getByRole("heading", { name: "Configuration Inspector" })).toBeInTheDocument();
    expect(inspectorRequests()).toBe(1);
    act(() => { window.dispatchEvent(new PopStateEvent("popstate")); });
    expect(await screen.findByTestId("settings-view-mock")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Open Configuration Inspector" }));
    await screen.findByRole("heading", { name: "Unable to load configuration snapshot" });
    expect(inspectorRequests()).toBe(2);
    fireEvent.click(screen.getByRole("button", { name: "Back to Settings" }));
    expect(await screen.findByTestId("settings-view-mock")).toBeInTheDocument();
  });

  it("passes the canonical AppShell navigation seam into Guardian and changes the active view", async () => {
    setAuthenticatedAuthState();
    render(<AppShell />);

    await screen.findByTestId("guardian-chat-with-sidebar-mock");
    const latestProps = guardianShellPropsSpy.mock.calls.at(-1)?.[0];

    expect(latestProps?.activeApplicationView).toBe("guardian");
    expect(latestProps?.applicationDestinations).toEqual([
      { view: "guardian", label: "Guardian", priority: "primary" },
      { view: "library", label: "Library", priority: "primary" },
      { view: "dashboard", label: "Feed", priority: "primary" },
      { view: "settings", label: "Settings", priority: "secondary" },
    ]);
    expect(latestProps?.onNavigateApplicationView).toEqual(
      expect.any(Function)
    );
    expect(latestProps?.frameFirstMobile).toBe(false);
    expect(screen.getByTestId("app-shell-top-nav")).toBeInTheDocument();

    act(() => latestProps.onNavigateApplicationView("documents"));

    await screen.findByTestId("documents-view-mock");
    expect(window.location.pathname).toBe("/documents");
    expect(screen.getByTestId("app-shell-top-nav")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Guardian" })
    ).toBeInTheDocument();
  });

  it("keeps global navigation rendered for authenticated and unauthenticated desktop shells", async () => {
    setAuthenticatedAuthState();
    render(<AppShell />);

    expect(await screen.findByTestId("app-shell-top-nav")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Library" })
    ).toBeInTheDocument();

    cleanup();
    setUnauthenticatedAuthState();
    setRoutePath("/chat");
    render(<AppShell />);

    expect(await screen.findByTestId("app-shell-top-nav")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Library" })
    ).toBeInTheDocument();
  });

  it("omits the complete top-chrome wrapper in narrow Guardian", async () => {
    setViewportWidth(390);
    setAuthenticatedAuthState();
    render(<AppShell />);

    const guardian = await screen.findByTestId(
      "guardian-chat-with-sidebar-mock"
    );
    const latestProps = guardianShellPropsSpy.mock.calls.at(-1)?.[0];

    expect(guardian).toHaveAttribute("data-frame-first-mobile", "true");
    expect(latestProps?.frameFirstMobile).toBe(true);
    expect(latestProps?.mobileFramePrelude).toBeTruthy();
    expect(screen.queryByTestId("app-shell-top-chrome")).not.toBeInTheDocument();
    expect(screen.queryByTestId("app-shell-top-nav")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Codexify" })
    ).not.toBeInTheDocument();
    expect(
      screen.getByTestId("guardian-mobile-frame-utilities")
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Open Workspace" })
    ).toBeInTheDocument();

    const viewportOwner = guardian.closest(
      '[data-narrow-guardian-frame-shell="true"]'
    ) as HTMLElement;
    const shell = viewportOwner.querySelector(
      ".codexify-shell"
    ) as HTMLElement;
    const mainContent = screen.getByTestId("app-shell-main-content");
    const mainContentLane = mainContent.firstElementChild as HTMLElement;

    expect(viewportOwner.style.padding).toBe("var(--edge-chrome)");
    expect(viewportOwner.style.getPropertyValue("--edge-chrome")).toBe("4px");
    expect(shell).toHaveAttribute("data-frame-first-phone", "true");
    expect(shell.style.paddingLeft).toBe("");
    expect(shell.style.paddingRight).toBe("");
    expect(mainContentLane.style.paddingTop).toBe("");
  });

  it.each([
    ["/dashboard", "dashboard-primary-frame"],
    ["/documents", "documents-primary-frame"],
    ["/gallery", "gallery-primary-frame"],
    ["/settings", "settings-framecard"],
  ])(
    "uses the sidebar-first frame shell for narrow route %s",
    async (pathname, primaryFrameTestId) => {
      const user = userEvent.setup();
      setViewportWidth(390);
      setRoutePath(pathname);
      render(<AppShell />);

      const primaryFrame = await screen.findByTestId(primaryFrameTestId);
      expect(screen.queryByTestId("app-shell-top-nav")).not.toBeInTheDocument();
      expect(screen.queryByTestId("app-shell-top-chrome")).not.toBeInTheDocument();
      expect(screen.getByTestId("app-shell-main-content").parentElement).toHaveAttribute(
        "data-frame-first-phone",
        "true"
      );
      expect(within(primaryFrame).getByTestId("phone-primary-frame-header")).toBeInTheDocument();

      await user.click(within(primaryFrame).getByRole("button", { name: "Show sidebar" }));

      const drawer = await screen.findByRole("dialog", {
        name: "Application navigation and workspace",
      });
      expect(
        within(drawer).getByRole("navigation", {
          name: "Application destinations",
        })
      ).toBeInTheDocument();
      expect(within(drawer).getByTestId("sidebar-root-mock")).toBeInTheDocument();
    }
  );

  it("preserves application priority across non-Guardian navigation and resets it on Guardian", async () => {
    const user = userEvent.setup();
    setViewportWidth(430);
    setRoutePath("/chat");
    render(<AppShell />);

    await screen.findByTestId("guardian-chat-with-sidebar-mock");
    expect(guardianShellPropsSpy.mock.calls.at(-1)?.[0]).toMatchObject({
      isApplicationNavigationExpanded: false,
    });

    await user.click(screen.getByTestId("guardian-toggle-application-navigation-mock"));
    expect(guardianShellPropsSpy.mock.calls.at(-1)?.[0]).toMatchObject({
      isApplicationNavigationExpanded: true,
    });
    await user.click(screen.getByTestId("guardian-mobile-nav-library-mock"));

    expect(await screen.findByTestId("library-primary-frame")).toBeInTheDocument();
    expect(screen.queryByTestId("mobile-sidebar-overlay")).not.toBeInTheDocument();
    expect(screen.queryByTestId("app-shell-top-nav")).not.toBeInTheDocument();

    for (const [destination, expectedPath, expectedFrame] of [
      ["dashboard", "/dashboard", "dashboard-primary-frame"],
      ["settings", "/settings", "settings-framecard"],
    ] as const) {
      await user.click(screen.getByTestId("phone-sidebar-toggle"));
      const drawer = await screen.findByRole("dialog", {
        name: "Application navigation and workspace",
      });
      expect(
        within(drawer).getByRole("button", {
          name: "Collapse application navigation",
        })
      ).toHaveAttribute("aria-expanded", "true");
      expect(
        within(drawer).getByTestId("mobile-sidebar-workspace")
      ).toContainElement(within(drawer).getByTestId("sidebar-root-mock"));

      await user.click(
        within(drawer).getByTestId(
          `mobile-app-sidebar-destination-${destination}`
        )
      );

      expect(await screen.findByTestId(expectedFrame)).toBeInTheDocument();
      expect(window.location.pathname).toBe(expectedPath);
      expect(screen.queryByTestId("mobile-sidebar-overlay")).not.toBeInTheDocument();
      expect(screen.queryByTestId("app-shell-top-nav")).not.toBeInTheDocument();
    }

    await user.click(screen.getByTestId("phone-sidebar-toggle"));
    await user.click(
      screen.getByTestId("mobile-app-sidebar-destination-guardian")
    );

    const guardian = await screen.findByTestId("guardian-chat-with-sidebar-mock");
    expect(window.location.pathname).toBe("/chat");
    expect(guardian).toHaveAttribute(
      "data-application-navigation-expanded",
      "false"
    );
    expect(guardianShellPropsSpy.mock.calls.at(-1)?.[0]).toMatchObject({
      isApplicationNavigationExpanded: false,
    });
  });

  it("hydrates the existing sidebar projection on a direct non-Guardian phone route", async () => {
    const user = userEvent.setup();
    setViewportWidth(430);
    setRoutePath("/gallery");
    mockApi.get.mockImplementation(async (path: string) => {
      if (path === "/api/chat/threads") {
        return {
          data: {
            threads: [
              {
                id: 31,
                title: "Direct route thread",
                project_id: 7,
                project_name: "Launch",
              },
            ],
          },
        };
      }
      if (path === "/media/document-artifacts") {
        return { data: { documents: [] } };
      }
      return { data: {} };
    });

    render(<AppShell />);

    await waitFor(() => {
      expect(mockApi.get).toHaveBeenCalledWith("/api/chat/threads", {
        params: { limit: 50, offset: 0 },
      });
    });
    await user.click(await screen.findByTestId("phone-sidebar-toggle"));
    await screen.findByRole("dialog", {
      name: "Application navigation and workspace",
    });
    await waitFor(() => {
      expect(documentsSidebarPropsSpy.mock.calls.at(-1)?.[0]).toEqual(
        expect.objectContaining({
          threads: expect.arrayContaining([
            expect.objectContaining({
              id: "31",
              title: "Direct route thread",
              projectId: "7",
            }),
          ]),
        })
      );
    });
  });
});

describe("AppShell prompt-first entry", () => {
  beforeEach(() => {
    localStorage.clear();
    setAuthenticatedAuthState();
    setRoutePath("/");
    guardianShellPropsSpy.mockClear();
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("opens bare root in Guardian instead of restoring cfy.lastView", async () => {
    localStorage.setItem("cfy.lastView", "dashboard");

    render(<AppShell />);

    expect(await screen.findByTestId("guardian-chat-with-sidebar-mock")).toBeInTheDocument();
    expect(screen.queryByTestId("dashboard-view-mock")).not.toBeInTheDocument();
    expect(window.location.pathname).toBe("/chat");
  });

  it("keeps explicit deep links authoritative over prompt-first entry", async () => {
    localStorage.setItem("cfy.lastView", "guardian");
    setRoutePath("/documents");

    render(<AppShell />);

    expect(await screen.findByTestId("documents-view-mock")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/documents");

    cleanup();
    setRoutePath("/chat/123");
    render(<AppShell />);

    expect(await screen.findByTestId("guardian-chat-with-sidebar-mock")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/chat/123");
  });
});

describe("AppShell settings utility trigger", () => {
  beforeEach(() => {
    localStorage.clear();
    uploaderState.configs = [];
    installMatchMedia(false);
    document.documentElement.classList.remove("dark");
    setRouteThread(null);
    routeCapabilityState.ready = true;
    routeCapabilityState.state = "available";
    listCodexEntriesSpy.mockClear();
    documentsSidebarPropsSpy.mockClear();
    guardianShellPropsSpy.mockClear();
    mockApi.get.mockClear();
    mockApi.post.mockClear();
    mockApi.delete.mockClear();
  });

  afterEach(() => {
    authTestState.auth = { ready: true, status: "authenticated", token: "test-token" };
    authTestState.gateAllowed = true;
    cleanup();
    vi.clearAllMocks();
  });

  it.each(["documents", "images"])("opens Library from the Feed %s card", async (card) => {
    setRoutePath("/dashboard");
    render(<AppShell />);
    expect(screen.getByRole("button", { name: "Feed", exact: true })).toHaveAttribute("aria-current", "page");
    fireEvent.click(screen.getByRole("button", { name: `See all Feed ${card}` }));
    await waitFor(() => expect(window.location.pathname).toBe("/library"));
    expect(screen.getByTestId("library-primary-frame")).toBeInTheDocument();
  });

  it("keeps the primary nav in the preferred visual order", async () => {
    const user = userEvent.setup();
    localStorage.setItem("cfy.lastView", "dashboard");

    render(<AppShell />);

    expect(screen.getByTestId("app-shell-top-chrome")).toHaveStyle(
      "grid-template-columns: minmax(0, 1fr) auto"
    );
    expect(screen.getByTestId("app-shell-nav-anchor")).toHaveStyle({
      gridColumn: "1",
      justifySelf: "start",
    });
    expect(screen.getByTestId("app-shell-top-nav-rail")).toHaveStyle({
      flex: "0 1 auto",
      width: "fit-content",
    });
    expect(screen.getByTestId("app-shell-utility-cluster")).toHaveStyle({
      gridColumn: "2",
      justifySelf: "end",
    });
    expect(screen.getByTestId("app-shell-top-nav")).toHaveClass(
      "glass-pill",
      "inline-flex",
      "w-fit",
      "max-w-full"
    );
    const primaryNav = within(screen.getByTestId("app-shell-top-nav"));
    const navButtonOrder = primaryNav
      .getAllByRole("button")
      .map((button) => button.textContent?.trim() ?? "")
      .filter((label) => ["Guardian", "Feed", "Library", "Documents", "Gallery", "Lens"].includes(label));

    expect(navButtonOrder).toEqual(["Guardian", "Feed", "Library", "Lens"]);
    expect(primaryNav.getByRole("button", { name: "Feed" })).toBeInTheDocument();
    expect(primaryNav.getByRole("button", { name: "Library" })).toBeInTheDocument();
    expect(primaryNav.queryByRole("button", { name: "Dashboard" })).not.toBeInTheDocument();
    expect(primaryNav.queryByRole("button", { name: "Documents" })).not.toBeInTheDocument();
    expect(primaryNav.queryByRole("button", { name: "Gallery" })).not.toBeInTheDocument();
    expect(primaryNav.queryByRole("button", { name: "Flow Builder" })).not.toBeInTheDocument();
    expect(primaryNav.getByRole("button", { name: "Lens" })).toBeInTheDocument();
    expect(screen.queryByTestId("settings-view-mock")).not.toBeInTheDocument();

    await user.click(primaryNav.getByRole("button", { name: "Lens" }));

    expect(await screen.findByTestId("persona-studio-page")).toBeInTheDocument();
    expect(screen.queryByTestId("persona-studio-framecard")).not.toBeInTheDocument();
    expect(window.location.pathname).toBe("/persona-studio");

    await user.click(screen.getByTestId("settings-utility-toggle"));

    expect(await screen.findByTestId("settings-view-mock")).toBeInTheDocument();
  });

  it("renders the desktop Workspace affordance as a glyph with a Workspace tooltip", async () => {
    localStorage.setItem("cfy.lastView", "dashboard");
    render(<AppShell />);

    const toggle = await screen.findByTestId("workspace-drawer-toggle");

    // Icon-only at rest: no visible "Workspace" word in the button.
    expect(toggle).toHaveClass("pill-tab", "h-9", "w-9", "p-0");
    expect(toggle.textContent?.trim()).toBe("");

    // The visible hover tooltip stays "Workspace".
    expect(toggle).toHaveAttribute("title", "Workspace");

    // The accessible name is action-oriented, state-aware, and not doubled
    // by the icon (which is aria-hidden).
    const collapsedName = toggle.getAttribute("aria-label") ?? "";
    expect(collapsedName.toLowerCase()).toContain("workspace");
    expect(collapsedName.toLowerCase()).toContain("open");
    expect(toggle.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
  });

  it("flips the Workspace accessible label with drawer state and keeps toggling", async () => {
    const user = userEvent.setup();
    localStorage.setItem("cfy.lastView", "dashboard");
    render(<AppShell />);

    const toggle = await screen.findByTestId("workspace-drawer-toggle");
    expect(toggle.getAttribute("aria-label")?.toLowerCase()).toContain("open");
    expect(toggle).toHaveAttribute("aria-pressed", "false");

    await user.click(toggle);
    expect(await screen.findByTestId("workspace-drawer")).toBeInTheDocument();

    await waitFor(() => {
      expect(toggle.getAttribute("aria-label")?.toLowerCase()).toContain("close");
    });
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    // Tooltip stays the plain noun while open, too.
    expect(toggle).toHaveAttribute("title", "Workspace");
  });

  it("publishes scoped top-chrome contrast tokens without altering global tokens", async () => {
    localStorage.setItem("cfy.lastView", "dashboard");
    render(<AppShell />);

    await screen.findByTestId("app-shell-utility-cluster");
    const shell = document.querySelector(".codexify-shell") as HTMLElement;
    const style = shell.getAttribute("style") ?? "";

    // Scoped, additive tokens are present...
    expect(style).toContain("--top-chrome-fg");
    expect(style).toContain("--top-chrome-scrim");

    // ...while the global contract is untouched. These repeat the literals
    // asserted by the theme-token test above, tying the scoped work to the
    // absence of a global rewrite.
    expect(style).toContain("--text: #111827");
    expect(style).toContain("--text-on-accent: #111827");
  });

  it("keeps the contrast-safe backing active while sampling is unresolved", async () => {
    localStorage.setItem("cfy.lastView", "dashboard");
    render(<AppShell />);

    await screen.findByTestId("app-shell-utility-cluster");
    const shell = document.querySelector(".codexify-shell") as HTMLElement;
    const style = shell.getAttribute("style") ?? "";

    // jsdom cannot decode images or allocate a 2D context, so the sampler
    // reports "unavailable". That path must never expose an unguarded
    // foreground: backing stays fully opaque.
    expect(style).toContain("--top-chrome-scrim-active: 1");
    const scrim = style.match(/--top-chrome-scrim:\s*([^;]+);/)?.[1] ?? "";
    expect(scrim).not.toBe("transparent");
    const alpha = Number(scrim.match(/([0-9.]+)\s*\)/)?.[1] ?? "0");
    expect(alpha).toBeGreaterThan(0);
  });

  it("collapses the engaged Dock after cooldown and expands it on focus", () => {
    localStorage.setItem("cfy.lastView", "dashboard");

    render(<AppShell />);

    const shell = screen.getByTestId("app-shell-top-chrome").parentElement;
    const topChrome = screen.getByTestId("app-shell-top-chrome");
    const dock = screen.getByTestId("app-shell-top-nav");

    expect(shell).not.toHaveClass("codexify-shell--dock-collapsed");
    expect(shell).toHaveAttribute("data-dock-engaged", "false");
    expect(topChrome).toHaveAttribute("data-dock-collapsed", "false");

    vi.useFakeTimers();
    try {
      act(() => {
        fireEvent.pointerEnter(topChrome);
      });
      expect(shell).toHaveAttribute("data-dock-engaged", "true");

      act(() => {
        fireEvent.pointerLeave(topChrome);
        vi.advanceTimersByTime(899);
      });
      expect(shell).not.toHaveClass("codexify-shell--dock-collapsed");

      act(() => {
        vi.advanceTimersByTime(1);
      });
      expect(shell).toHaveClass("codexify-shell--dock-collapsed");
      expect(topChrome).toHaveAttribute("data-dock-collapsed", "true");

      act(() => {
        fireEvent.focus(dock);
      });
      expect(shell).not.toHaveClass("codexify-shell--dock-collapsed");
      expect(topChrome).toHaveAttribute("data-dock-collapsed", "false");
    } finally {
      vi.useRealTimers();
    }
  });

  it("keeps the legacy phone Dock behavior on non-primary Flow Builder", () => {
    setViewportWidth(390);
    setRoutePath("/flow-builder");

    render(<AppShell />);

    const shell = screen.getByTestId("app-shell-top-chrome").parentElement;
    const topChrome = screen.getByTestId("app-shell-top-chrome");

    vi.useFakeTimers();
    try {
      act(() => {
        fireEvent.pointerEnter(topChrome, { pointerType: "touch" });
        fireEvent.pointerLeave(topChrome, { pointerType: "touch" });
        vi.advanceTimersByTime(5_000);
      });

      expect(shell).toHaveAttribute("data-dock-engaged", "true");
      expect(shell).not.toHaveClass("codexify-shell--dock-collapsed");
      expect(topChrome).toHaveAttribute("data-dock-collapsed", "false");
    } finally {
      vi.useRealTimers();
    }
  });

  it("routes Project Knowledge Base requests to the Documents surface", async () => {
    localStorage.setItem("cfy.lastView", "guardian");
    setRouteThread(123);

    render(<AppShell />);

    expect(screen.getByTestId("guardian-chat-with-sidebar-mock")).toBeInTheDocument();

    act(() => {
      window.dispatchEvent(
        new CustomEvent("cfy:project-kb:open", {
          detail: { projectId: 42, projectName: "Launch Project" },
        })
      );
    });

    await waitFor(() => {
      expect(screen.getByTestId("documents-view-mock")).toBeInTheDocument();
    });
    expect(screen.getByTestId("documents-project-id")).toHaveTextContent(
      "42"
    );
    expect(screen.getByTestId("documents-thread-id")).toHaveTextContent("no-thread");
  });

  it("preserves the Guardian project selection when switching to Documents", async () => {
    const user = userEvent.setup();
    localStorage.setItem("cfy.lastView", "guardian");
    setRouteThread(123);
    mockApi.get.mockImplementation(async (path: string) =>
      path === "/api/projects"
        ? { data: [{ id: 2, name: "Launch Project", user_id: "test-user" }] }
        : { data: {} }
    );

    render(<AppShell />);

    expect(screen.getByTestId("guardian-chat-with-sidebar-mock")).toBeInTheDocument();
    await waitFor(() => {
      expect(localStorage.getItem("cfy.generalProjectIdTrusted")).toBe("1");
    });

    await user.click(screen.getByTestId("guardian-set-project-2"));
    act(() => guardianShellPropsSpy.mock.calls.at(-1)?.[0].onNavigateApplicationView("documents"));

    await waitFor(() => {
      expect(screen.getByTestId("documents-view-mock")).toBeInTheDocument();
    });
    expect(screen.getByTestId("documents-default-project-id")).toHaveTextContent(
      "2"
    );
  });
});

describe("AppShell dashboard create project flow", () => {
  beforeEach(() => {
    localStorage.clear();
    uploaderState.configs = [];
    installMatchMedia(false);
    document.documentElement.classList.remove("dark");
    setRoutePath("/dashboard");
    localStorage.setItem("cfy.lastView", "dashboard");
    routeCapabilityState.ready = true;
    routeCapabilityState.state = "available";
    listCodexEntriesSpy.mockClear();
    mockApi.get.mockClear();
    mockApi.post.mockClear();
    mockApi.delete.mockClear();
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("submits through the runtime API contract and falls back to the mounted projects route on 404", async () => {
    mockApi.post
      .mockRejectedValueOnce({ response: { status: 404 } })
      .mockResolvedValueOnce({ data: { id: 321 } });

    render(<AppShell />);

    fireEvent.click(screen.getByRole("button", { name: "New Project" }));
    fireEvent.change(screen.getByLabelText(/project name/i), {
      target: { value: "Atlas" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create project/i }));

    await waitFor(() => {
      expect(mockApi.post).toHaveBeenNthCalledWith(1, "/api/projects", {
        name: "Atlas",
        icon: "📁",
      });
      expect(mockApi.post).toHaveBeenNthCalledWith(2, "/projects", {
        name: "Atlas",
        icon: "📁",
      });
    });

    await waitFor(() => {
      expect(screen.queryByLabelText(/project name/i)).not.toBeInTheDocument();
    });
  });

  it("routes an unauthenticated dashboard New Thread action to login without creating a draft", async () => {
    setUnauthenticatedAuthState();
    const draftListener = vi.fn();
    window.addEventListener("cfy:chat:new-draft", draftListener);
    setRoutePath("/dashboard");

    render(<AppShell />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "New Thread" }));
    });

    await waitFor(() => expect(window.location.pathname).toBe("/login"));
    expect(draftListener).not.toHaveBeenCalled();
    expect(screen.queryByTestId("guardian-chat-with-sidebar-mock")).not.toBeInTheDocument();
    expect(mockApi.post).not.toHaveBeenCalled();
    window.removeEventListener("cfy:chat:new-draft", draftListener);
  });

  it("does not redirect an unauthenticated dashboard action to unavailable login", async () => {
    setUnauthenticatedAuthState();
    authRouteCapabilityState.state = "unavailable";
    const draftListener = vi.fn();
    window.addEventListener("cfy:chat:new-draft", draftListener);
    setRoutePath("/dashboard");

    render(<AppShell />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "New Thread" }));
    });

    expect(window.location.pathname).toBe("/dashboard");
    expect(draftListener).not.toHaveBeenCalled();
    expect(mockApi.post).not.toHaveBeenCalled();
    window.removeEventListener("cfy:chat:new-draft", draftListener);
  });

  it("opens an authenticated dashboard New Thread draft in Guardian", async () => {
    setAuthenticatedAuthState();
    setRoutePath("/dashboard");
    const draftListener = vi.fn();
    window.addEventListener("cfy:chat:new-draft", draftListener);

    render(<AppShell />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "New Thread" }));
    });

    await waitFor(() => expect(draftListener).toHaveBeenCalledTimes(1));
    expect(window.location.pathname).not.toBe("/login");
    expect(draftListener.mock.calls[0][0].detail).toEqual({ source: "dashboard" });
    window.removeEventListener("cfy:chat:new-draft", draftListener);
  });
});

describe("AppShell shared gallery persistence truth", () => {
  beforeEach(() => {
    localStorage.clear();
    uploaderState.configs = [];
    installMatchMedia(false);
    document.documentElement.classList.remove("dark");
    setRouteThread(null);
    routeCapabilityState.ready = true;
    routeCapabilityState.state = "available";
    listCodexEntriesSpy.mockClear();
    mockApi.get.mockClear();
    mockApi.post.mockClear();
    mockApi.delete.mockClear();
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("renders only persisted gallery items on the dashboard when transient failed uploads are cached", async () => {
    localStorage.setItem("cfy.lastView", "dashboard");
    setRoutePath("/dashboard");
    localStorage.setItem(
      "cfy.gallery",
      JSON.stringify([
        { src: "/media/images/persisted-image.png", prompt: "Persisted image" },
        {
          src: "data:image/png;base64,ZmFrZQ==",
          prompt: "Failed upload",
          mock: true,
        },
      ])
    );

    render(<AppShell />);

    expect(await screen.findByText("Persisted image")).toBeInTheDocument();
    expect(screen.queryByText("Failed upload")).not.toBeInTheDocument();

    await waitFor(() => {
      const persistedGallery = JSON.parse(
        localStorage.getItem("cfy.gallery") ?? "[]"
      ) as Array<{ prompt: string }>;
      expect(persistedGallery).toHaveLength(1);
      expect(persistedGallery[0]?.prompt).toBe("Persisted image");
    });
  });

  it("sets the global gallery image as wallpaper and updates the scene immediately", async () => {
    localStorage.setItem("cfy.lastView", "gallery");
    localStorage.setItem(
      "cfy.gallery",
      JSON.stringify([
        { src: "/media/images/global-wallpaper.png?sig=stable", prompt: "Global wallpaper" },
      ])
    );
    setRoutePath("/gallery");

    render(<AppShell />);
    const image = await screen.findByRole("img", { name: "Global wallpaper" });
    fireEvent.contextMenu(image);

    expect(screen.getByRole("menuitem", { name: "Generate Prompt" })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Delete" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("menuitem", { name: "Set as wallpaper" }));

    const wallpaper = normalizeMediaUrl("/media/images/global-wallpaper.png?sig=stable");
    expect(wallpaperSelections).toEqual([wallpaper]);
    expect(localStorage.getItem("cfy.wallpaper")).toBeNull();
    expect(document.querySelector(".codexify-shell")).toHaveStyle({
      backgroundImage: expect.stringContaining("blob:account-wallpaper"),
    });
    expect(screen.queryByRole("menuitem", { name: "Generate Prompt" })).not.toBeInTheDocument();
  });

  it("ignores failed gallery upload previews and keeps persisted uploads visible", async () => {
    localStorage.setItem("cfy.lastView", "gallery");
    setRoutePath("/gallery");
    localStorage.setItem("cfy.gallery", JSON.stringify([]));

    render(<AppShell />);

    const galleryUploaderConfig = uploaderState.configs.at(-1);
    expect(galleryUploaderConfig?.onImages).toBeTypeOf("function");

    act(() => {
      galleryUploaderConfig?.onImages?.([
        {
          src: "data:image/png;base64,ZmFrZQ==",
          prompt: "Failed upload",
          mock: true,
        },
      ]);
    });

    expect(
      screen.queryByRole("img", { name: "Failed upload" })
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "Abstract signal study" })
    ).toBeInTheDocument();

    await waitFor(() => {
      const persistedGallery = JSON.parse(
        localStorage.getItem("cfy.gallery") ?? "[]"
      ) as Array<{ prompt: string; mock?: boolean }>;
      expect(persistedGallery).toHaveLength(3);
      expect(persistedGallery.every((item) => item.mock === true)).toBe(true);
    });

    act(() => {
      galleryUploaderConfig?.onImages?.([
        {
          src: "/media/images/persisted-upload.png",
          prompt: "Persisted upload",
        },
      ]);
    });

    expect(
      await screen.findByRole("img", { name: "Persisted upload" })
    ).toBeInTheDocument();

    await waitFor(() => {
      const persistedGallery = JSON.parse(
        localStorage.getItem("cfy.gallery") ?? "[]"
      ) as Array<{ prompt: string; mock?: boolean }>;
      expect(persistedGallery).toHaveLength(1);
      expect(persistedGallery[0]?.prompt).toBe("Persisted upload");
      expect(persistedGallery[0]?.mock).toBe(false);
    });
  });
});

describe("AppShell gallery demo content", () => {
  beforeEach(() => {
    localStorage.clear();
    uploaderState.configs = [];
    installMatchMedia(false);
    document.documentElement.classList.remove("dark");
    setRouteThread(null);
    routeCapabilityState.ready = true;
    routeCapabilityState.state = "available";
    listCodexEntriesSpy.mockClear();
    mockApi.get.mockClear();
    mockApi.post.mockClear();
    mockApi.delete.mockClear();
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("replaces an all-mock cached gallery with the seeded AppShell defaults", async () => {
    localStorage.setItem("cfy.lastView", "gallery");
    setRoutePath("/gallery");
    localStorage.setItem(
      "cfy.gallery",
      JSON.stringify([
        {
          src: "https://example.test/demo-gallery.png",
          prompt: "Demo gallery item",
          mock: true,
        },
      ])
    );

    render(<AppShell />);

    const abstractImage = await screen.findByRole("img", {
      name: "Abstract signal study",
    });
    expect(abstractImage).toHaveAttribute(
      "src",
      "/peekaboo-demo/abstract-signal-study.png"
    );
    expect(
      screen.getByRole("img", { name: "Interface moodboard" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "Field notes map" })
    ).toBeInTheDocument();
    expect(screen.getAllByText("Mock")).toHaveLength(3);
    expect(
      screen.queryByRole("img", { name: "Demo gallery item" })
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Hide Mock Items")).not.toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();

    await waitFor(() => {
      const persistedGallery = JSON.parse(
        localStorage.getItem("cfy.gallery") ?? "[]"
      ) as Array<{ src: string; mock?: boolean }>;
      expect(persistedGallery).toHaveLength(3);
      expect(persistedGallery[0]?.src).toBe(
        "/peekaboo-demo/abstract-signal-study.png"
      );
      expect(persistedGallery.every((item) => item.mock === true)).toBe(true);
    });
  });

  it("keeps seeded content when a seeded gallery image is selected as wallpaper", async () => {
    localStorage.setItem("cfy.lastView", "gallery");
    setRoutePath("/gallery");

    render(<AppShell />);

    const seededImage = await screen.findByRole("img", {
      name: "Abstract signal study",
    });
    fireEvent.contextMenu(seededImage);
    fireEvent.click(screen.getByRole("menuitem", { name: "Set as wallpaper" }));

    expect(wallpaperSelections).toEqual(["/peekaboo-demo/abstract-signal-study.png"]);
    expect(localStorage.getItem("cfy.wallpaper")).toBeNull();
    expect(
      screen.getByRole("img", { name: "Abstract signal study" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "Interface moodboard" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "Field notes map" })
    ).toBeInTheDocument();

    await waitFor(() => {
      const persistedGallery = JSON.parse(
        localStorage.getItem("cfy.gallery") ?? "[]"
      ) as Array<{ mock?: boolean }>;
      expect(persistedGallery).toHaveLength(3);
      expect(persistedGallery.every((item) => item.mock === true)).toBe(true);
    });
  });

  it("migrates cached localhost starter URLs to same-origin mock assets", async () => {
    localStorage.setItem("cfy.lastView", "gallery");
    setRoutePath("/gallery");
    localStorage.setItem(
      "cfy.gallery",
      JSON.stringify([
        {
          src: "http://localhost:5173/peekaboo-demo/abstract-signal-study.png",
          prompt: "Abstract signal study",
        },
        {
          src: "http://localhost:5173/peekaboo-demo/interface-moodboard.png",
          prompt: "Interface moodboard",
        },
        {
          src: "http://localhost:5173/peekaboo-demo/field-notes-map.png",
          prompt: "Field notes map",
        },
      ])
    );

    render(<AppShell />);

    expect(
      await screen.findByRole("img", { name: "Abstract signal study" })
    ).toHaveAttribute("src", "/peekaboo-demo/abstract-signal-study.png");

    await waitFor(() => {
      const persistedGallery = JSON.parse(
        localStorage.getItem("cfy.gallery") ?? "[]"
      ) as Array<{ src: string; mock?: boolean }>;
      expect(persistedGallery.map((item) => item.src)).toEqual([
        "/peekaboo-demo/abstract-signal-study.png",
        "/peekaboo-demo/interface-moodboard.png",
        "/peekaboo-demo/field-notes-map.png",
      ]);
      expect(persistedGallery.every((item) => item.mock === true)).toBe(true);
    });
  });

  it("removes starter images as soon as the first user image is imported", async () => {
    localStorage.setItem("cfy.lastView", "gallery");
    setRoutePath("/gallery");

    render(<AppShell />);

    expect(
      await screen.findByRole("img", { name: "Abstract signal study" })
    ).toBeInTheDocument();

    const galleryUploaderConfig = uploaderState.configs.at(-1);
    expect(galleryUploaderConfig?.onImages).toBeTypeOf("function");

    act(() => {
      galleryUploaderConfig?.onImages?.([
        {
          src: "/media/images/user-import.png",
          prompt: "User import",
        },
      ]);
    });

    expect(
      await screen.findByRole("img", { name: "User import" })
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("img", { name: "Abstract signal study" })
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Mock")).not.toBeInTheDocument();

    await waitFor(() => {
      const persistedGallery = JSON.parse(
        localStorage.getItem("cfy.gallery") ?? "[]"
      ) as Array<{ prompt: string; mock?: boolean }>;
      expect(persistedGallery).toEqual([
        expect.objectContaining({ prompt: "User import", mock: false }),
      ]);
    });
  });

  it("auto-hides gallery demo items once real gallery items exist", async () => {
    localStorage.setItem("cfy.lastView", "gallery");
    setRoutePath("/gallery");
    localStorage.setItem(
      "cfy.gallery",
      JSON.stringify([
        {
          src: "/media/images/real-gallery-item.png",
          prompt: "Real gallery item",
        },
        {
          src: "https://example.test/demo-gallery.png",
          prompt: "Demo gallery item",
          mock: true,
        },
      ])
    );

    render(<AppShell />);

    expect(
      await screen.findByRole("img", { name: "Real gallery item" })
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("img", { name: "Demo gallery item" })
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Hide Mock Items")).not.toBeInTheDocument();
  });
});

describe("AppShell workspace drawer shell", () => {
  beforeEach(() => {
    localStorage.clear();
    uploaderState.configs = [];
    installMatchMedia(false);
    document.documentElement.classList.remove("dark");
    setRouteThread(null);
    routeCapabilityState.ready = true;
    routeCapabilityState.state = "available";
    listCodexEntriesSpy.mockClear();
    mockApi.get.mockClear();
    mockApi.post.mockClear();
    mockApi.delete.mockClear();
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it.each(["guardian", "documents"] as const)(
    "renders the shared workspace drawer from the shell for %s and keeps open/close behavior intact",
    async (initialView) => {
      localStorage.setItem("cfy.lastView", initialView);
      setRoutePath(initialView === "guardian" ? "/chat" : "/documents");

      render(<AppShell />);

      const toggle = screen.getByTestId("workspace-drawer-toggle");
      expect(toggle).toBeInTheDocument();

      fireEvent.click(toggle);

      expect(await screen.findByTestId("workspace-drawer")).toBeInTheDocument();

      fireEvent.click(toggle);
      await waitFor(() => {
        expect(screen.queryByTestId("workspace-drawer")).not.toBeInTheDocument();
      });
    }
  );

  it.each([1280, 390])("hands a recent document to Inspector across navigation and reopening at width %s", async (width) => {
    setViewportWidth(width);
    setRoutePath("/dashboard");
    localStorage.setItem("cfy.lastView", "dashboard");
    const fetchMock = vi.fn(async () => ({
      ok: true,
      json: async () => ({ id: "recent-doc", parsed_text: "Recent document body" }),
    }));
    vi.stubGlobal("fetch", fetchMock);
    try {
      const { rerender } = render(<AppShell />);
      act(() => {
        requestWorkspaceOpen({
          doc: { id: "recent-doc", name: "recent.md", ext: "md", src_url: "/media/recent.md" },
          source: "documents",
          targetView: "documents",
        });
      });
      expect(window.location.pathname).toBe("/documents");
      if (width === 390) {
        expect(await screen.findByTestId("workspace-drawer-overlay")).toHaveAttribute("data-overlay-mode", "mobile");
        expect(screen.getByTestId("workspace-drawer-pane").style.width).toBe(
          "min(360px, calc(100vw - (var(--edge-chrome) * 2)))"
        );
      }
      expect(await screen.findByTestId("workspace-document-text")).toHaveTextContent("Recent document body");
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/media/document-artifacts/recent-doc?artifact_type=uploaded",
        expect.objectContaining({ signal: expect.any(AbortSignal) })
      );
      act(() => {
        requestWorkspaceOpen({
          doc: { id: "next-doc", name: "next.md", ext: "md", content: "Next document body", src_url: "/api/media/document-artifacts/next-doc", artifactType: "generated" },
          source: "generated-document",
          targetView: "guardian",
        });
      });
      expect(window.location.pathname).toBe("/chat");
      expect(await screen.findByTestId("workspace-document-text")).toHaveTextContent("Next document body");
      expect(screen.queryByText("Recent document body")).not.toBeInTheDocument();
      expect(within(screen.getByTestId("workspace-drawer")).queryByRole("link", { name: "Open original" })).not.toBeInTheDocument();

      fireEvent.click(screen.getByTestId("workspace-drawer-toggle"));
      await waitFor(() => expect(screen.queryByTestId("workspace-drawer")).not.toBeInTheDocument());
      fireEvent.click(screen.getByTestId("workspace-drawer-toggle"));
      expect(await screen.findByTestId("workspace-document-text")).toHaveTextContent("Next document body");

      authTestState.auth = { ready: true, status: "authenticated", token: "account-b" };
      rerender(<AppShell />);
      expect(screen.queryByTestId("workspace-document-text")).not.toBeInTheDocument();
      expect(screen.getByText(/Select a document or image from the Shelf/)).toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("keeps the Chat draft and open item mounted through automatic collapse, focus changes and split restoration", async () => {
    setRoutePath("/chat");
    render(<AppShell />);
    act(() => requestWorkspaceOpen({
      doc: { id: "canvas-item", name: "canvas.md", ext: "md", content: "Local item body" },
      source: "generated-document", targetView: "guardian",
    }));
    const item = await screen.findByTestId("workspace-document-text");
    const draft = screen.getByRole("textbox", { name: "Test chat draft" });
    fireEvent.change(draft, { target: { value: "Unsent draft" } });
    const lane = screen.getByTestId("workspace-layout-surface");
    const resize = (width: number) => {
      Object.defineProperty(lane, "clientWidth", { configurable: true, value: width });
      act(() => window.dispatchEvent(new Event("resize")));
    };
    const splitWidth = screen.getByRole("separator", { name: "Resize Chat and Workspace" });
    fireEvent.keyDown(splitWidth, { key: "ArrowLeft" });
    const preferred = splitWidth.getAttribute("aria-valuenow");
    expect(screen.getByTestId("workspace-primary-pane")).toHaveStyle({ flexGrow: "1" });
    expect(Math.round(parseFloat(screen.getByTestId("workspace-drawer-pane").style.flexBasis))).toBe(Number(preferred));
    // Sidebar has already yielded. Hover and focus alone must not select Workspace.
    fireEvent.mouseOver(item);
    fireEvent.focus(item);
    resize(716);
    expect(lane).toHaveAttribute("data-primary-canvas", "split");
    expect(guardianShellPropsSpy.mock.calls.at(-1)?.[0]?.allowDockedSidebar).toBe(false);
    resize(715);
    expect(draft).toBeVisible();
    expect(item).not.toBeVisible();
    resize(720);
    expect(lane).toHaveAttribute("data-primary-canvas", "chat");
    resize(1280);
    expect(screen.getByRole("separator", { name: "Resize Chat and Workspace" })).toHaveAttribute("aria-valuenow", preferred);
    fireEvent.pointerDown(item, { button: 0 });
    resize(710);
    expect(lane).toHaveAttribute("data-primary-canvas", "workspace");
    expect(draft).not.toBeVisible();
    expect(item).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Focus Chat", exact: true }));
    resize(1280);
    expect(lane).toHaveAttribute("data-primary-canvas", "chat");
    expect(draft).toHaveValue("Unsent draft");
    fireEvent.click(screen.getByRole("button", { name: "Focus Workspace", exact: true }));
    expect(screen.getByTestId("workspace-document-text")).toBe(item);
    expect(item).toHaveTextContent("Local item body");
    fireEvent.click(screen.getByRole("button", { name: "Use automatic layout" }));
    expect(lane).toHaveAttribute("data-primary-canvas", "split");
    expect(screen.getByRole("textbox", { name: "Test chat draft" })).toBe(draft);
    fireEvent.click(screen.getByRole("tab", { name: "Notes" }));
    const notes = screen.getByTestId("workspace-scratchpad-textarea");
    fireEvent.change(notes, { target: { value: "Unfinished edit" } });
    fireEvent.keyDown(draft, { key: "ArrowLeft" });
    resize(700);
    expect(lane).toHaveAttribute("data-primary-canvas", "chat");
    expect(notes).not.toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Focus Workspace", exact: true }));
    expect(screen.getByTestId("workspace-scratchpad-textarea")).toBe(notes);
    expect(notes).toHaveValue("Unfinished edit");
    expect(screen.queryByRole("dialog", { name: "Guardian Chat" })).toBeNull();
    const workspacePane = screen.getByTestId("workspace-drawer-pane");
    const canvasStyle = workspacePane.style.cssText;
    const open = screen.getByRole("button", { name: "Open Guardian" });
    fireEvent.click(open);
    const floating = screen.getByRole("dialog", { name: "Guardian Chat" });
    expect(document.getElementById("cfy-portal-root")).toContainElement(floating);
    expect(within(floating).getByRole("textbox", { name: "Test chat draft" })).toBe(draft);
    expect(workspacePane.style.cssText).toBe(canvasStyle);
    expect(lane).toHaveAttribute("data-primary-canvas", "workspace");
    fireEvent.click(within(floating).getByRole("button", { name: "Minimize Guardian Chat" }));
    expect(notes).toBeVisible();
    fireEvent.click(within(floating).getByRole("button", { name: "Restore Guardian Chat" }));
    fireEvent.click(within(floating).getByRole("button", { name: "Close Guardian Chat" }));
    expect(open).toHaveFocus();
    expect(draft).not.toBeVisible();
    fireEvent.click(open);
    fireEvent.click(screen.getByRole("button", { name: "Dock Guardian Chat" }));
    expect(lane).toHaveAttribute("data-primary-canvas", "chat");
    await waitFor(() => {
      expect(document.activeElement).not.toBe(document.body);
      expect(screen.getByTestId("workspace-primary-pane")).toContainElement(document.activeElement as HTMLElement);
    });
    expect(draft).toBeVisible();
    expect(draft).toHaveValue("Unsent draft");
    expect(notes).toHaveValue("Unfinished edit");
    expect(screen.queryByRole("button", { name: "Open Guardian" })).toBeNull();
  });

  it("preserves the selected Guardian view and open Workspace through browser focus, restore, and close", async () => {
    localStorage.setItem("cfy.lastView", "guardian");
    setRoutePath("/chat");
    render(<AppShell />);

    const guardian = await screen.findByTestId("guardian-chat-with-sidebar-mock");
    fireEvent.click(screen.getByTestId("workspace-drawer-toggle"));
    const workspace = await screen.findByTestId("workspace-drawer");
    const root = screen.getByTestId("unified-desktop");

    fireEvent.click(screen.getByRole("button", { name: "Open browser preview" }));
    expect(root).toHaveAttribute("data-browser-state", "docked");
    fireEvent.click(screen.getByRole("button", { name: "Focus browser" }));
    expect(root).toHaveAttribute("data-browser-state", "focused");
    expect(guardianShellPropsSpy.mock.calls.at(-1)?.[0]?.browserFocused).toBe(true);
    expect(screen.getByTestId("guardian-chat-with-sidebar-mock")).toBe(guardian);
    expect(screen.getByTestId("workspace-drawer")).toBe(workspace);

    expect(root).toHaveAttribute("data-focused-sidebar-pinned", "true");
    act(() => setViewportWidth(1027));
    expect(root).toHaveAttribute("data-focused-sidebar-pinned", "false");
    expect(guardianShellPropsSpy.mock.calls.at(-1)?.[0]?.allowDockedSidebar).toBe(false);
    expect(screen.getByTestId("workspace-drawer")).toBe(workspace);
    act(() => setViewportWidth(1280));
    expect(root).toHaveAttribute("data-focused-sidebar-pinned", "true");

    fireEvent.click(screen.getByRole("button", { name: "Restore docked browser" }));
    expect(root).toHaveAttribute("data-browser-state", "docked");
    expect(guardianShellPropsSpy.mock.calls.at(-1)?.[0]?.browserFocused).toBe(false);
    expect(screen.getByTestId("guardian-chat-with-sidebar-mock")).toBe(guardian);
    expect(screen.getByTestId("workspace-drawer")).toBe(workspace);

    fireEvent.click(screen.getByRole("button", { name: "Focus browser" }));
    fireEvent.click(screen.getByRole("button", { name: "Close browser preview" }));
    expect(root).toHaveAttribute("data-browser-state", "closed");
    expect(screen.getByTestId("guardian-chat-with-sidebar-mock")).toBe(guardian);
    expect(screen.getByTestId("workspace-drawer")).toBe(workspace);
    expect(window.location.pathname).toBe("/chat");
  });

  it("does not render workspace controls on dashboard", () => {
    localStorage.setItem("cfy.lastView", "dashboard");
    setRoutePath("/dashboard");

    render(<AppShell />);

    expect(screen.queryByTestId("workspace-drawer-toggle")).not.toBeInTheDocument();
    expect(screen.queryByTestId("workspace-drawer")).not.toBeInTheDocument();
  });

  it("keeps the documents workspace drawer right-anchored as its posture expands", async () => {
    const user = userEvent.setup();
    localStorage.setItem("cfy.lastView", "documents");
    setRoutePath("/documents");

    render(<AppShell />);

    const toggle = screen.getByTestId("workspace-drawer-toggle");
    fireEvent.click(toggle);

    const drawer = await screen.findByTestId("workspace-drawer");
    const drawerPane = screen.getByTestId("workspace-drawer-pane");
    const primaryPane = screen.getByTestId("workspace-primary-pane");
    const posture = screen.getByTestId("workspace-drawer-posture");

    expect(drawerPane).toHaveStyle({ marginLeft: "auto" });
    expect(screen.getByTestId("workspace-layout-surface")).toHaveAttribute(
      "data-workspace-layout-mode",
      "chat_focus"
    );
    expect(readPaneBasis(primaryPane)).toBeGreaterThan(readPaneBasis(drawerPane));

    await user.click(posture);

    expect(drawer).toHaveAttribute("data-layout-mode", "balanced_split");
    expect(drawerPane).toHaveStyle({ marginLeft: "auto" });
    expect(screen.getByTestId("workspace-layout-surface")).toHaveAttribute(
      "data-workspace-layout-mode",
      "balanced_split"
    );

    await user.click(posture);

    expect(drawer).toHaveAttribute("data-layout-mode", "workspace_focus");
    expect(drawerPane).toHaveStyle({ marginLeft: "auto" });
    expect(readPaneBasis(drawerPane)).toBeGreaterThan(readPaneBasis(primaryPane));
  });

  it("gives Documents the same shared sidebar, center lane, and right workspace shell as Guardian", async () => {
    localStorage.setItem("cfy.lastView", "documents");
    setRoutePath("/documents");

    render(<AppShell />);

    expect(screen.getByTestId("documents-shared-shell")).toHaveAttribute(
      "data-documents-shared-shell",
      "sidebar-center"
    );
    expect(screen.getByTestId("documents-shared-sidebar-pane")).toHaveAttribute(
      "data-shared-sidebar",
      "true"
    );
    expect(screen.getByTestId("documents-center-panel")).toBeInTheDocument();
    expect(screen.getByTestId("workspace-primary-pane")).toHaveAttribute(
      "data-pane-basis",
      "100.00%"
    );
    expect(screen.queryByTestId("documents-scope-rail")).not.toBeInTheDocument();
    expect(screen.queryAllByTestId("documents-shared-sidebar-pane")).toHaveLength(1);
    expect(screen.queryByTestId("workspace-drawer-pane")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("workspace-drawer-toggle"));

    expect(await screen.findByTestId("workspace-drawer-pane")).toHaveAttribute(
      "data-shell-workspace-arrangement",
      "split"
    );
    expect(screen.getByTestId("workspace-drawer-pane")).toHaveStyle({
      marginLeft: "auto",
      padding: "var(--board-edge) var(--board-edge) var(--board-edge) 0",
    });
    expect(screen.queryAllByTestId("workspace-drawer")).toHaveLength(1);
    expect(screen.queryAllByTestId("workspace-drawer-pane")).toHaveLength(1);
    expect(screen.getByTestId("workspace-primary-pane")).not.toHaveAttribute(
      "data-pane-basis",
      "100.00%"
    );
  });

  it("keeps Documents responsive without reintroducing route-local sidebar or workspace copies", async () => {
    const user = userEvent.setup();
    setViewportWidth(390);
    localStorage.setItem("cfy.lastView", "documents");
    setRouteThread(null);
    setRoutePath("/documents");

    render(<AppShell />);

    expect(screen.getByTestId("documents-center-panel")).toBeInTheDocument();
    expect(screen.queryByTestId("documents-shared-sidebar-pane")).not.toBeInTheDocument();
    expect(screen.queryByTestId("documents-scope-rail")).not.toBeInTheDocument();
    expect(screen.queryByTestId("workspace-drawer-overlay")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Open Workspace" }));

    expect(screen.getByTestId("workspace-drawer-overlay")).toHaveAttribute(
      "data-overlay-mode",
      "mobile"
    );
    expect(screen.queryAllByTestId("workspace-drawer-overlay")).toHaveLength(1);
    expect(screen.queryAllByTestId("workspace-drawer-pane")).toHaveLength(1);
    expect(screen.queryByTestId("documents-shared-sidebar-pane")).not.toBeInTheDocument();
    expect(screen.queryByTestId("documents-scope-rail")).not.toBeInTheDocument();
  });

  it("keeps the mobile workspace summon explicit and opens the drawer as an overlay", async () => {
    const user = userEvent.setup();
    setViewportWidth(390);
    localStorage.setItem("cfy.lastView", "guardian");
    setRouteThread(null);

    render(<AppShell />);

    expect(screen.queryByTestId("app-shell-top-nav")).not.toBeInTheDocument();
    expect(screen.queryByTestId("app-shell-top-chrome")).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Open Workspace" })
    ).toHaveAttribute("data-workspace-affordance-state", "collapsed");

    await user.click(screen.getByRole("button", { name: "Open Workspace" }));

    expect(
      await screen.findByRole("button", { name: "Close Workspace" })
    ).toHaveAttribute("data-workspace-affordance-state", "open");
    expect(screen.getByTestId("workspace-drawer-overlay")).toHaveAttribute(
      "data-overlay-mode",
      "mobile"
    );
    expect(screen.getByTestId("workspace-drawer-overlay")).toHaveAttribute(
      "data-workspace-motion-state",
      "peek"
    );
    expect(screen.getByTestId("workspace-drawer-overlay")).toHaveAttribute(
      "data-workspace-motion-phase",
      "open"
    );
    expect(screen.getByTestId("workspace-drawer-pane")).toHaveAttribute(
      "data-overlay",
      "true"
    );

    await user.click(screen.getByRole("button", { name: "Close Workspace" }));

    expect(
      screen.getByRole("button", { name: "Close Workspace" })
    ).toHaveAttribute("data-workspace-affordance-state", "open");

    expect(screen.getByTestId("workspace-drawer-overlay")).toHaveAttribute(
      "data-workspace-motion-phase",
      "closing"
    );
    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "Open Workspace" })
      ).toHaveAttribute("data-workspace-affordance-state", "collapsed");
      expect(screen.queryByTestId("workspace-drawer-overlay")).not.toBeInTheDocument();
    });
  });

  it("retires the phone rail when a non-primary route enters a primary view", async () => {
    const user = userEvent.setup();
    setViewportWidth(390);
    setRoutePath("/flow-builder");

    render(<AppShell />);

    const rail = screen.getByTestId("app-shell-top-nav-rail");
    const railStyle = rail.getAttribute("style") ?? "";
    expect((rail as HTMLElement).style.touchAction).toBe("pan-x");
    expect(railStyle).toContain("scroll-padding-inline: 12px");
    expect(railStyle).toContain("-webkit-overflow-scrolling: touch");

    await user.click(screen.getByRole("button", { name: "Library" }));

    await waitFor(() => {
      expect(screen.getByTestId("library-primary-frame")).toBeInTheDocument();
    });
    expect(screen.queryByTestId("app-shell-top-nav")).not.toBeInTheDocument();
    expect(screen.getByTestId("phone-sidebar-toggle")).toBeInTheDocument();
  });

  it("tracks the phone shell height from the visual viewport instead of plain 100vh", () => {
    const originalInnerHeight = Object.getOwnPropertyDescriptor(window, "innerHeight");
    const originalVisualViewport = Object.getOwnPropertyDescriptor(
      window,
      "visualViewport"
    );

    setViewportWidth(390);
    Object.defineProperty(window, "innerHeight", {
      configurable: true,
      writable: true,
      value: 844,
    });
    Object.defineProperty(window, "visualViewport", {
      configurable: true,
      value: {
        height: 544,
        offsetTop: 0,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      },
    });
    localStorage.setItem("cfy.lastView", "guardian");
    setRouteThread(null);

    try {
      const { container } = render(<AppShell />);
      const root = container.firstElementChild as HTMLElement;

      expect(root.style.height).toBe("var(--shell-viewport-height, 100vh)");
      expect(root.style.minHeight).toBe("var(--shell-viewport-height, 100vh)");
      expect(root.style.position).toBe("fixed");
      expect(root.style.top).toBe("var(--shell-viewport-offset-top, 0px)");
      expect(root.style.getPropertyValue("--shell-viewport-height")).toBe("544px");
      expect(root.style.getPropertyValue("--shell-viewport-offset-top")).toBe("0px");
      expect(root.style.getPropertyValue("--shell-keyboard-inset")).toBe("300px");
    } finally {
      if (originalInnerHeight) {
        Object.defineProperty(window, "innerHeight", originalInnerHeight);
      }
      if (originalVisualViewport) {
        Object.defineProperty(window, "visualViewport", originalVisualViewport);
      } else {
        const windowWithVisualViewport = window as Window & {
          visualViewport?: typeof window.visualViewport;
        };
        delete windowWithVisualViewport.visualViewport;
      }
    }
  });

  it("keeps the phone shell aligned with a non-zero visual viewport offset", () => {
    const originalInnerHeight = Object.getOwnPropertyDescriptor(window, "innerHeight");
    const originalVisualViewport = Object.getOwnPropertyDescriptor(
      window,
      "visualViewport"
    );

    setViewportWidth(390);
    Object.defineProperty(window, "innerHeight", {
      configurable: true,
      writable: true,
      value: 844,
    });
    Object.defineProperty(window, "visualViewport", {
      configurable: true,
      value: {
        height: 544,
        offsetTop: 32,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      },
    });
    localStorage.setItem("cfy.lastView", "guardian");
    setRouteThread(null);

    try {
      const { container } = render(<AppShell />);
      const root = container.firstElementChild as HTMLElement;

      expect(root.style.position).toBe("fixed");
      expect(root.style.top).toBe("var(--shell-viewport-offset-top, 0px)");
      expect(root.style.getPropertyValue("--shell-viewport-offset-top")).toBe("32px");
    } finally {
      if (originalInnerHeight) {
        Object.defineProperty(window, "innerHeight", originalInnerHeight);
      }
      if (originalVisualViewport) {
        Object.defineProperty(window, "visualViewport", originalVisualViewport);
      } else {
        const windowWithVisualViewport = window as Window & {
          visualViewport?: typeof window.visualViewport;
        };
        delete windowWithVisualViewport.visualViewport;
      }
    }
  });

  it("resolves supported views to chat_focus while the workspace is closed", () => {
    localStorage.setItem("cfy.lastView", "dashboard");
    setRouteThread(101);
    setWorkspaceThreadPosture(101, "workspace_focus");

    render(<AppShell />);

    expect(screen.getByTestId("workspace-layout-surface")).toHaveAttribute(
      "data-workspace-layout-mode",
      "chat_focus"
    );
    expect(screen.queryByTestId("workspace-drawer")).not.toBeInTheDocument();
  });

  it("defaults to Chat Focus and cycles the centered posture control through the preset states", async () => {
    const user = userEvent.setup();
    localStorage.setItem("cfy.lastView", "guardian");
    setRouteThread(101);

    render(<AppShell />);

    fireEvent.click(screen.getByTestId("workspace-drawer-toggle"));

    const drawer = await screen.findByTestId("workspace-drawer");
    const posture = screen.getByTestId("workspace-drawer-posture");
    const primaryPane = screen.getByTestId("workspace-primary-pane");
    const drawerPane = screen.getByTestId("workspace-drawer-pane");
    const chatPrimaryBasis = readPaneBasis(primaryPane);
    const chatDrawerBasis = readPaneBasis(drawerPane);

    expect(screen.getByTestId("workspace-layout-surface")).toHaveAttribute(
      "data-workspace-layout-mode",
      "chat_focus"
    );
    expect(drawer).toHaveAttribute("data-layout-mode", "chat_focus");
    expect(drawer).toHaveAttribute("data-layout-label", "Chat Focus");
    expect(posture).toHaveTextContent("Chat Focus");
    expect(primaryPane).toHaveAttribute(
      "data-pane-min-width",
      MIN_WORKSPACE_PRIMARY_PANE_WIDTH
    );

    await user.click(posture);

    expect(posture).toHaveTextContent("Balanced Split");
    expect(drawer).toHaveAttribute("data-layout-mode", "balanced_split");
    expect(drawer).toHaveAttribute("data-layout-label", "Balanced Split");
    expect(drawer).toHaveAttribute(
      "data-pane-ratio",
      getWorkspacePaneRatioForLayoutMode("balanced_split").toFixed(2)
    );
    expect(screen.getByTestId("workspace-layout-surface")).toHaveAttribute(
      "data-workspace-layout-mode",
      "balanced_split"
    );
    expect(screen.getByTestId("workspace-drawer-posture")).toHaveTextContent(
      "Balanced Split"
    );

    await user.click(posture);

    expect(posture).toHaveTextContent("Workspace Focus");
    expect(drawer).toHaveAttribute("data-layout-mode", "workspace_focus");
    expect(drawer).toHaveAttribute("data-layout-label", "Workspace Focus");
    expect(screen.getByTestId("workspace-layout-surface")).toHaveAttribute(
      "data-workspace-dominant",
      "true"
    );
    expect(screen.getByTestId("workspace-layout-surface")).toHaveAttribute(
      "data-workspace-ratio-bucket",
      "workspace_first"
    );
    expect(drawer).toHaveAttribute(
      "data-pane-ratio",
      getWorkspacePaneRatioForLayoutMode("workspace_focus").toFixed(2)
    );
    expect(readPaneBasis(drawerPane)).toBeGreaterThan(chatDrawerBasis);
    expect(readPaneBasis(primaryPane)).toBeLessThan(chatPrimaryBasis);
    expect(primaryPane).toHaveAttribute(
      "data-pane-min-width",
      MIN_WORKSPACE_PRIMARY_PANE_WIDTH
    );

    await user.dblClick(posture);

    expect(posture).toHaveTextContent("Chat Focus");
    expect(drawer).toHaveAttribute("data-layout-mode", "chat_focus");
    expect(drawer).toHaveAttribute("data-layout-label", "Chat Focus");
    expect(screen.getByTestId("workspace-layout-surface")).toHaveAttribute(
      "data-workspace-layout-mode",
      "chat_focus"
    );
  });

  it("persists posture per thread and restores the saved posture when switching routes", async () => {
    const user = userEvent.setup();
    localStorage.setItem("cfy.lastView", "guardian");
    setRouteThread(101);

    render(<AppShell />);

    fireEvent.click(screen.getByTestId("workspace-drawer-toggle"));

    await screen.findByTestId("workspace-drawer");
    const posture = screen.getByTestId("workspace-drawer-posture");

    await user.click(posture);
    await user.click(posture);

    expect(
      localStorage.getItem(getWorkspaceLayoutStorageKeyForThread(101))
    ).toBe("workspace_focus");

    act(() => {
      setRouteThread(202);
      notifyRouteChange();
    });

    await waitFor(() => {
      expect(screen.getByTestId("workspace-drawer")).toHaveAttribute(
        "data-layout-mode",
        "chat_focus"
      );
      expect(screen.getByTestId("workspace-drawer-posture")).toHaveTextContent(
        "Chat Focus"
      );
    });

    await user.click(screen.getByTestId("workspace-drawer-posture"));
    expect(
      localStorage.getItem(getWorkspaceLayoutStorageKeyForThread(202))
    ).toBe("balanced_split");

    act(() => {
      setRouteThread(101);
      notifyRouteChange();
    });

    await waitFor(() => {
      expect(screen.getByTestId("workspace-drawer")).toHaveAttribute(
        "data-layout-mode",
        "workspace_focus"
      );
      expect(screen.getByTestId("workspace-drawer-posture")).toHaveTextContent(
        "Workspace Focus"
      );
    });
  });

  it("does not render the workspace drawer for unsupported views", () => {
    localStorage.setItem("cfy.lastView", "gallery");
    setRouteThread(null);
    setRoutePath("/gallery");

    render(<AppShell />);

    expect(screen.queryByTestId("workspace-drawer-toggle")).not.toBeInTheDocument();
    expect(screen.queryByTestId("workspace-drawer")).not.toBeInTheDocument();
  });
});

describe("AppShell documents sidebar posture", () => {
  beforeEach(() => {
    localStorage.clear();
    uploaderState.configs = [];
    installMatchMedia(false);
    document.documentElement.classList.remove("dark");
    setRoutePath("/documents");
    routeCapabilityState.ready = true;
    routeCapabilityState.state = "available";
    listCodexEntriesSpy.mockClear();
    mockApi.get.mockClear();
    mockApi.post.mockClear();
    mockApi.delete.mockClear();
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("renders the shared sidebar on Documents by default on desktop", () => {
    localStorage.setItem("cfy.lastView", "documents");
    setViewportWidth(1280);

    render(<AppShell />);

    expect(screen.getByTestId("documents-shared-sidebar-pane")).toBeInTheDocument();
    expect(screen.getByTestId("documents-shared-sidebar-pane")).toHaveAttribute(
      "data-shared-sidebar",
      "true"
    );
    expect(screen.getByTestId("documents-center-panel")).toBeInTheDocument();
  });

  it("projects Guardian context once, then keeps Documents thread and project selection local", async () => {
    setViewportWidth(1280);
    setRoutePath("/chat/11");
    mockApi.get.mockImplementation((url: string) => {
      if (url === "/media/document-artifacts") return Promise.resolve({ data: { documents: [] } });
      if (url === "/api/projects") return Promise.resolve({ data: [] });
      return Promise.resolve({ data: {} });
    });

    render(<AppShell />);
    await screen.findByTestId("guardian-chat-with-sidebar-mock");
    fireEvent.click(screen.getByTestId("guardian-emit-sidebar-snapshot"));
    act(() => guardianShellPropsSpy.mock.calls.at(-1)?.[0].onNavigateApplicationView("documents"));

    await screen.findByTestId("documents-view-mock");
    expect(screen.getByTestId("documents-project-id")).toHaveTextContent("1");
    expect(screen.getByTestId("documents-thread-id")).toHaveTextContent("11");
    expect(documentsSidebarPropsSpy.mock.calls.at(-1)?.[0]).toEqual(
      expect.objectContaining({
        activeId: "11",
        projectId: "1",
        threads: expect.arrayContaining([expect.objectContaining({ id: "11" })]),
        persistence: { tabStorageKey: "cfy.documents.sidebarTab", projectStorageKey: null },
      })
    );
    await waitFor(() => {
      expect(mockApi.get).toHaveBeenCalledWith("/media/document-artifacts", {
        params: { limit: 100, thread_id: 11 },
      });
    });

    fireEvent.click(screen.getByTestId("documents-sidebar-select-project-2"));
    expect(screen.getByTestId("documents-project-id")).toHaveTextContent("2");
    expect(screen.getByTestId("documents-thread-id")).toHaveTextContent("no-thread");
    await waitFor(() => {
      expect(mockApi.get).toHaveBeenCalledWith("/media/document-artifacts", {
        params: { limit: 100, project_id: 2 },
      });
    });

    fireEvent.click(screen.getByTestId("documents-sidebar-select-thread-21"));
    expect(screen.getByTestId("documents-project-id")).toHaveTextContent("2");
    expect(screen.getByTestId("documents-thread-id")).toHaveTextContent("21");
    expect(window.location.pathname).toBe("/documents");
    await waitFor(() => {
      expect(mockApi.get).toHaveBeenCalledWith("/media/document-artifacts", {
        params: { limit: 100, thread_id: 21 },
      });
    });
  });

  it("dismisses the Documents sidebar via the toggle button and expands the center lane", async () => {
    const user = userEvent.setup();
    localStorage.setItem("cfy.lastView", "documents");
    setViewportWidth(1280);

    render(<AppShell />);

    expect(screen.getByTestId("documents-shared-sidebar-pane")).toBeInTheDocument();

    const sidebarToggle = screen.getByTestId("documents-sidebar-toggle");
    expect(sidebarToggle).toHaveAttribute("data-state", "active");

    await user.click(sidebarToggle);

    await waitFor(() => {
      expect(screen.queryByTestId("documents-shared-sidebar-pane")).not.toBeInTheDocument();
    });

    expect(screen.getByTestId("documents-sidebar-edge-affordance")).toBeInTheDocument();
    expect(sidebarToggle).toHaveAttribute("data-state", "inactive");

    const primaryPane = screen.getByTestId("workspace-primary-pane");
    expect(primaryPane).toHaveAttribute("data-pane-basis", "100.00%");
  });

  it("re-invokes the Documents sidebar from the edge affordance after dismissal", async () => {
    const user = userEvent.setup();
    localStorage.setItem("cfy.lastView", "documents");
    setViewportWidth(1280);

    render(<AppShell />);

    const sidebarToggle = screen.getByTestId("documents-sidebar-toggle");
    await user.click(sidebarToggle);

    await waitFor(() => {
      expect(screen.queryByTestId("documents-shared-sidebar-pane")).not.toBeInTheDocument();
    });

    const edgeAffordance = screen.getByTestId("documents-sidebar-edge-affordance");
    await user.click(edgeAffordance);

    await waitFor(() => {
      expect(screen.getByTestId("documents-shared-sidebar-pane")).toBeInTheDocument();
    });
  });

  it("re-invokes the Documents sidebar from the toggle button after dismissal", async () => {
    const user = userEvent.setup();
    localStorage.setItem("cfy.lastView", "documents");
    setViewportWidth(1280);

    render(<AppShell />);

    const sidebarToggle = screen.getByTestId("documents-sidebar-toggle");
    await user.click(sidebarToggle);

    await waitFor(() => {
      expect(screen.queryByTestId("documents-shared-sidebar-pane")).not.toBeInTheDocument();
    });

    await user.click(sidebarToggle);

    await waitFor(() => {
      expect(screen.getByTestId("documents-shared-sidebar-pane")).toBeInTheDocument();
    });
    expect(sidebarToggle).toHaveAttribute("data-state", "active");
  });

  it("uses the shared application drawer on mobile instead of a permanent sidebar", async () => {
    const user = userEvent.setup();
    setViewportWidth(390);
    localStorage.setItem("cfy.lastView", "documents");
    setRouteThread(null);
    setRoutePath("/documents");

    render(<AppShell />);

    expect(screen.queryByTestId("documents-shared-sidebar-pane")).not.toBeInTheDocument();
    expect(screen.queryByTestId("mobile-sidebar-overlay")).not.toBeInTheDocument();
    expect(screen.queryByTestId("documents-sidebar-toggle")).not.toBeInTheDocument();
    expect(screen.getByTestId("documents-center-panel")).toBeInTheDocument();
    expect(
      within(screen.getByTestId("documents-primary-frame")).getByTestId(
        "phone-primary-frame-header"
      )
    ).toBeInTheDocument();

    const sidebarToggle = screen.getByTestId("phone-sidebar-toggle");
    await user.click(sidebarToggle);

    const drawer = await screen.findByRole("dialog", {
      name: "Application navigation and workspace",
    });
    expect(screen.getByTestId("mobile-sidebar-overlay")).toBeInTheDocument();
    expect(
      within(drawer).getByRole("navigation", {
        name: "Application destinations",
      })
    ).toBeInTheDocument();
    expect(within(drawer).getByTestId("sidebar-root-mock")).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "Dismiss application navigation and workspace sidebar",
      })
    ).toBeInTheDocument();
  });

  it("closes the shared Documents drawer on mobile via scrim click", async () => {
    const user = userEvent.setup();
    setViewportWidth(390);
    localStorage.setItem("cfy.lastView", "documents");
    setRouteThread(null);
    setRoutePath("/documents");

    render(<AppShell />);

    await user.click(screen.getByTestId("phone-sidebar-toggle"));
    expect(await screen.findByTestId("mobile-sidebar-overlay")).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", {
        name: "Dismiss application navigation and workspace sidebar",
      })
    );

    await waitFor(() => {
      expect(screen.queryByTestId("mobile-sidebar-overlay")).not.toBeInTheDocument();
    });
  });

  it("does not show duplicate sidebar or workspace drawer on Documents", () => {
    localStorage.setItem("cfy.lastView", "documents");
    setViewportWidth(1280);

    render(<AppShell />);

    expect(screen.queryAllByTestId("documents-shared-sidebar-pane")).toHaveLength(1);
    expect(screen.queryAllByTestId("workspace-drawer-pane")).toHaveLength(0);
    expect(screen.queryByTestId("documents-scope-rail")).not.toBeInTheDocument();
  });

  it("keeps Guardian shell behavior unaffected by Documents sidebar fix", async () => {
    const user = userEvent.setup();
    localStorage.setItem("cfy.lastView", "guardian");
    setRouteThread(101);

    render(<AppShell />);

    expect(screen.queryByTestId("documents-sidebar-toggle")).not.toBeInTheDocument();
    expect(screen.queryByTestId("documents-shared-sidebar-pane")).not.toBeInTheDocument();
    expect(screen.queryByTestId("mobile-sidebar-overlay")).not.toBeInTheDocument();

    await user.click(screen.getByTestId("workspace-drawer-toggle"));
    expect(await screen.findByTestId("workspace-drawer")).toBeInTheDocument();
  });

  it("transfers arbitrary pixel widths between neighbors and restores the split after drawer fallback", async () => {
    setViewportWidth(1500);
    localStorage.setItem("cfy.lastView", "documents");
    setRoutePath("/documents");
    render(<AppShell />);
    fireEvent.click(screen.getByTestId("workspace-drawer-toggle"));
    const side = screen.getByRole("separator", { name: "Resize Sidepanel and content" });
    const workspace = screen.getByRole("separator", { name: "Resize content and Workspace" });
    const initialWork = Number(workspace.getAttribute("aria-valuenow"));
    fireEvent.keyDown(side, { key: "ArrowRight" });
    expect(side).toHaveAttribute("aria-valuenow", "316");
    expect(workspace).toHaveAttribute("aria-valuenow", String(initialWork));
    workspace.setPointerCapture = vi.fn();
    const pointer = (type: string, x: number) => {
      const event = new MouseEvent(type, { bubbles: true, clientX: x, button: 0 });
      Object.defineProperty(event, "pointerId", { value: 1 });
      fireEvent(workspace, event);
    };
    pointer("pointerdown", 900);
    pointer("pointermove", 883);
    expect(workspace).toHaveAttribute("aria-valuenow", String(initialWork + 17));
    pointer("pointercancel", 883);
    pointer("pointermove", 700);
    expect(workspace).toHaveAttribute("aria-valuenow", String(initialWork + 17));
    expect(side).toHaveAttribute("aria-valuenow", "316");
    pointer("pointerdown", 883);
    pointer("pointermove", 3000);
    expect(workspace).toHaveAttribute("aria-valuenow", "320");
    pointer("pointermove", 883);
    pointer("pointerup", 883);
    pointer("pointermove", 1000);
    expect(workspace).toHaveAttribute("aria-valuenow", String(initialWork + 17));
    act(() => setViewportWidth(1027));
    expect(screen.queryByTestId("documents-shared-sidebar-pane")).toBeNull();
    fireEvent.click(screen.getByTestId("documents-sidebar-edge-affordance"));
    expect(screen.getByTestId("mobile-sidebar-drawer")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("mobile-sidebar-scrim"));
    act(() => setViewportWidth(1500));
    expect(screen.getByRole("separator", { name: "Resize Sidepanel and content" })).toHaveAttribute("aria-valuenow", "316");
    expect(workspace).toHaveAttribute("aria-valuenow", String(initialWork + 17));
  });

  it("shows no duplicate sidebar on constrained viewport with workspace focus", async () => {
    const user = userEvent.setup();
    setViewportWidth(1024);
    localStorage.setItem("cfy.lastView", "documents");
    setRouteThread(null);
    setRoutePath("/documents");

    render(<AppShell />);

    fireEvent.click(screen.getByTestId("workspace-drawer-toggle"));
    await screen.findByTestId("workspace-drawer");

    const posture = screen.getByTestId("workspace-drawer-posture");
    await user.click(posture);
    await user.click(posture);

    await waitFor(() => {
      expect(screen.getByTestId("workspace-drawer")).toHaveAttribute(
        "data-layout-mode",
        "workspace_focus"
      );
    });

    expect(screen.queryAllByTestId("documents-shared-sidebar-pane")).toHaveLength(0);
    expect(screen.getByTestId("documents-center-panel")).toBeInTheDocument();
    expect(screen.queryByTestId("documents-scope-rail")).not.toBeInTheDocument();
  });
});

describe("AppShell Room route", () => {
  beforeEach(() => {
    localStorage.clear();
    uploaderState.configs = [];
    installMatchMedia(false);
    setViewportWidth(1280);
    setAuthenticatedAuthState();
    routeCapabilityState.ready = true;
    routeCapabilityState.state = "available";
    roomModePropsSpy.mockClear();
    setRoutePath("/rooms/room-owner-1");
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("enters Room Mode inside AppShell and leaves through normal Guardian navigation", async () => {
    render(<AppShell />);

    const roomMode = await screen.findByTestId("room-mode-mock");
    expect(roomMode).toHaveAttribute("data-room-id", "room-owner-1");
    expect(roomModePropsSpy).toHaveBeenCalledWith(
      expect.objectContaining({ roomId: "room-owner-1" })
    );
    expect(screen.getByTestId("app-shell-top-nav")).toBeInTheDocument();
    expect(screen.queryByTestId("guardian-chat-with-sidebar-mock")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Leave Room" }));

    await waitFor(() => {
      expect(window.location.pathname).toBe("/chat");
    });
    expect(screen.getByTestId("guardian-chat-with-sidebar-mock")).toBeInTheDocument();
  });
});
