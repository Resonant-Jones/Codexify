import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SettingsView from "./SettingsView";

const SETTINGS_TAB_STORAGE_KEY = "cfy.settingsTab";

const mockedApi = vi.hoisted(() => ({
  get: vi.fn(async () => ({ data: {} })),
  post: vi.fn(async () => ({ data: {} })),
  delete: vi.fn(async () => ({ data: {} })),
  interceptors: {
    request: { use: vi.fn(() => 1), eject: vi.fn() },
    response: { use: vi.fn(() => 2), eject: vi.fn() },
  },
}));

const mockedUseConnectors = vi.hoisted(() =>
  vi.fn(() => ({
    connectors: [],
    updateConnector: vi.fn(),
    loading: false,
    error: null,
    authorizeOAuth: vi.fn(),
    testConnector: vi.fn(),
    syncConnector: vi.fn(),
  }))
);
const mockedUseConnections = vi.hoisted(() => vi.fn());

vi.mock("@/components/ui/button", () => ({
  Button: (props: Record<string, unknown>) => (
    <button {...props}>{props.children as string}</button>
  ),
}));

vi.mock("@/components/ui/input", () => ({
  Input: (props: Record<string, unknown>) => <input {...props} />,
}));

vi.mock("@/components/ui/textarea", () => ({
  Textarea: (props: Record<string, unknown>) => <textarea {...props} />,
}));

vi.mock("@/components/controls/SegmentedThemeControl", () => ({
  default: () => <div data-testid="segmented-theme-control" />,
}));

vi.mock("@/features/connectors/useConnectors", () => ({
  useConnectors: mockedUseConnectors,
}));

vi.mock("@/features/connectors/connectionCatalog", async () => {
  const actual = await vi.importActual<
    typeof import("@/features/connectors/connectionCatalog")
  >("@/features/connectors/connectionCatalog");
  return { ...actual, useConnections: mockedUseConnections };
});

vi.mock("@/lib/runtimeRouteCapabilities", () => ({
  ensureRuntimeRouteCapabilitiesLoaded: vi.fn(async () => undefined),
  getRuntimeRouteCapabilityState: vi.fn(() => "available"),
  markRuntimeRouteUnavailableIfNotFound: vi.fn(),
  useRuntimeRouteCapabilities: vi.fn(() => ({
    ready: true,
    states: {
      imprint: "available",
      connections: "available",
      connectors: "unavailable",
    },
  })),
}));

vi.mock("@/features/connectors/ConnectorCard", () => ({
  ConnectorCard: () => null,
}));

vi.mock("@/components/modals/ChatGPTImportModal", () => ({
  ChatGPTImportModal: () => null,
}));

vi.mock("@/lib/runtimeConfig", () => ({
  getDesktopConnectionSettings: vi.fn(() => ({
    backendBaseUrl: "",
    sharePublicBaseUrl: "",
  })),
  initRuntimeConfig: vi.fn(async () => ({
    mode: "web",
    backendBaseUrl: "",
    apiBaseUrl: "/api",
    sseUrl: "/api/events",
    sharePublicBaseUrl: "",
    authMode: "local",
  })),
  invokeTauriCommand: vi.fn(),
  isTauriRuntime: vi.fn(() => false),
  openExternalUrl: vi.fn(async () => true),
  resolveBackendUrl: vi.fn((path: string) => path),
  saveDesktopConnectionSettings: vi.fn(async () => ({
    mode: "web",
    backendBaseUrl: "",
    apiBaseUrl: "/api",
    sseUrl: "/api/events",
    sharePublicBaseUrl: "",
    authMode: "local",
  })),
}));

vi.mock("@/lib/api", () => ({
  default: mockedApi,
  clearRuntimeApiKey: vi.fn(),
  getAuthToken: vi.fn(() => null),
  getDevApiKey: vi.fn(() => ""),
  readRuntimeApiKey: vi.fn(() => ""),
  refreshApiBaseUrl: vi.fn(),
  setRuntimeApiKey: vi.fn(),
}));


function renderSettingsView(
  overrides: Partial<Parameters<typeof SettingsView>[0]> = {}
) {
  return render(
    <SettingsView
      mode="light"
      setMode={vi.fn()}
      guardianName="Guardian"
      setGuardianName={vi.fn()}
      userName="User"
      setUserName={vi.fn()}
      role="Builder"
      setRole={vi.fn()}
      notes="Notes"
      setNotes={vi.fn()}
      baseColor="#111827"
      setBaseColor={vi.fn()}
      depth={0.3}
      setDepth={vi.fn()}
      fade={0.2}
      setFade={vi.fn()}
      resolved="light"
      systemPrompt="Original system prompt"
      setSystemPrompt={vi.fn()}
      wallpaper={null}
      setWallpaper={vi.fn()}
      extColors={{} as any}
      setExtColors={vi.fn()}
      dashboardThreadRows={2}
      setDashboardThreadRows={vi.fn()}
      {...overrides}
    />
  );
}

describe("SettingsView save flow", () => {
  beforeEach(() => {
    mockedUseConnectors.mockClear();
    mockedUseConnections.mockReset();
    mockedUseConnections.mockReturnValue({
      connections: [],
      categories: [],
      loading: false,
      error: null,
      refresh: vi.fn(),
    });
    mockedApi.get.mockClear();
    mockedApi.post.mockClear();
    mockedApi.delete.mockClear();
    window.localStorage.clear();
    window.sessionStorage.clear();
    window.history.pushState({}, "", "/chat/42");
  });

  it("opens the dedicated Inspector from the Operator directory without fetching its snapshot", async () => {
    const open = vi.fn();
    renderSettingsView({ onOpenConfigurationInspector: open });
    fireEvent.click(screen.getByRole("tab", { name: "Operator" }));
    const panel = screen.getByRole("tabpanel", { name: "Operator" });
    const launcher = within(panel).getByRole("button", { name: /Configuration Inspector/ });
    expect(within(launcher).getByTestId("configuration-inspector-chevron")).toBeInTheDocument();
    expect(within(panel).getByText(/Read-only installation posture, owners, and evidence. No editing./)).toBeInTheDocument();
    expect(within(panel).getAllByRole("button")).toHaveLength(1);
    expect(panel.querySelector("input, select, textarea")).toBeNull();
    fireEvent.click(launcher);
    expect(open).toHaveBeenCalledOnce();
    await act(async () => {});
    expect(mockedApi.get.mock.calls.some(([url]) => url === "/api/operator/configuration")).toBe(false);
    expect(screen.queryByText("Configured target")).not.toBeInTheDocument();
    expect(window.sessionStorage.getItem(SETTINGS_TAB_STORAGE_KEY)).toBe("operator");
  });

  it.each(["system", "imprint"])("opens My Guardian from stored tab %s", (stored) => {
    window.sessionStorage.setItem(SETTINGS_TAB_STORAGE_KEY, stored);
    renderSettingsView();
    expect(screen.getByRole("tab", { name: "My Guardian" })).toHaveAttribute("aria-selected", "true");
    expect(window.sessionStorage.getItem(SETTINGS_TAB_STORAGE_KEY)).toBe("system");
  });

  it("restores legacy Data settings directly into My Profile", () => {
    window.sessionStorage.setItem(SETTINGS_TAB_STORAGE_KEY, "data");
    renderSettingsView();
    expect(screen.getByRole("tab", { name: "My Profile" })).toHaveAttribute("aria-selected", "true");
    expect(window.sessionStorage.getItem(SETTINGS_TAB_STORAGE_KEY)).toBe("profile");
    expect(screen.getByTestId("settings-data-surface")).toBeInTheDocument();
  });

  it("keeps device preferences separate from the character prompt", async () => {
    const setSystemPrompt = vi.fn();
    renderSettingsView({ setSystemPrompt });
    fireEvent.click(screen.getByRole("tab", { name: /^my guardian$/i }));
    expect(screen.queryByText("Preview Prompt")).not.toBeInTheDocument();
    expect(screen.queryByDisplayValue("Original system prompt")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save device preferences" }));
    expect(await screen.findByText("Saved locally.")).toBeInTheDocument();
    expect(setSystemPrompt).not.toHaveBeenCalled();
    expect(mockedApi.post).not.toHaveBeenCalled();
  });

  it("renders Connections while legacy sync connectors remain unavailable", async () => {
    mockedUseConnections.mockReturnValue({
      connections: [
        {
          id: "deepseek",
          display_name: "DeepSeek",
          category: "inference",
          description: "DeepSeek inference provider.",
          auth_methods: ["api_key"],
          capabilities: ["chat_completion"],
          implementation_state: "implemented",
          setup_state: "needs_setup",
          runtime_binding: {
            subsystem: "provider_registry",
            adapter: null,
            setup_route: null,
            registry_provider_id: "deepseek",
            oauth_backend_handler_exists: false,
          },
          required_fields: [],
          scopes: [],
          setup_help: "Use an API key.",
          oauth: null,
          authorization: null,
        },
      ],
      categories: ["inference"],
      loading: false,
      error: null,
      refresh: vi.fn(),
    });

    renderSettingsView();
    mockedUseConnectors.mockClear();
    fireEvent.click(screen.getByRole("tab", { name: /^connectors$/i }));

    await waitFor(() => {
      expect(screen.getByTestId("connections-bay")).toBeInTheDocument();
      expect(screen.getByText("DeepSeek")).toBeInTheDocument();
      expect(
        screen.getByText(
          "Sync connectors are unavailable in this runtime profile."
        )
      ).toBeInTheDocument();
    });
    expect(mockedUseConnectors).toHaveBeenLastCalledWith({ enabled: false });
    expect(mockedApi.get).not.toHaveBeenCalledWith(
      "/api/connectors",
      expect.anything()
    );
  });

  it("moves the settings rail with arrow keys", () => {
    renderSettingsView();

    const appearanceTab = screen.getByRole("tab", { name: /^appearance$/i });
    const feedbackTab = screen.getByRole("tab", { name: /^feedback$/i });
    const imprintTab = screen.getByRole("tab", { name: /^my guardian$/i });

    appearanceTab.focus();
    fireEvent.keyDown(appearanceTab, { key: "ArrowRight" });

    expect(feedbackTab).toHaveFocus();
    expect(feedbackTab).toHaveAttribute("aria-selected", "true");
    expect(appearanceTab).toHaveAttribute("tabindex", "-1");
    expect(feedbackTab).toHaveAttribute("tabindex", "0");
    expect(screen.getByRole("tabpanel", { name: /^feedback$/i })).toBeInTheDocument();

    fireEvent.keyDown(feedbackTab, { key: "ArrowRight" });

    expect(imprintTab).toHaveFocus();
    expect(imprintTab).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel", { name: /^my guardian$/i })).toBeInTheDocument();
  });

  it("wraps and supports all navigation keys across visible web tabs only", () => {
    renderSettingsView();
    const rail = within(screen.getByRole("tablist", { name: "Settings tabs" }));

    expect(screen.queryByRole("tab", { name: /^connection$/i })).not.toBeInTheDocument();
    const appearanceTab = screen.getByRole("tab", { name: /^appearance$/i });
    appearanceTab.focus();

    const steps = [
      ["ArrowLeft", "Operator"],
      ["ArrowRight", "Appearance"],
      ["ArrowDown", "Feedback"],
      ["ArrowUp", "Appearance"],
      ["End", "Operator"],
      ["ArrowUp", "Personal Facts"],
      ["ArrowUp", "Connectors"],
      ["ArrowUp", "My Profile"],
      ["ArrowDown", "Connectors"],
      ["ArrowDown", "Personal Facts"],
      ["ArrowDown", "Operator"],
      ["ArrowDown", "Appearance"],
      ["ArrowUp", "Operator"],
      ["Home", "Appearance"],
    ];

    for (const [key, name] of steps) {
      fireEvent.keyDown(document.activeElement!, { key });
      const selectedTab = screen.getByRole("tab", { name, exact: true });
      expect(selectedTab).toHaveFocus();
      expect(selectedTab).toHaveAttribute("aria-selected", "true");
      expect(selectedTab).toHaveAttribute("tabindex", "0");
      expect(rail.getAllByRole("tab", { selected: true })).toEqual([selectedTab]);
    }
  });

  it("persists the selected tab and restores it on remount", async () => {
    const { unmount } = renderSettingsView();

    fireEvent.click(screen.getByRole("tab", { name: /^my profile$/i }));

    await waitFor(() => {
      expect(window.sessionStorage.getItem(SETTINGS_TAB_STORAGE_KEY)).toBe(
        "profile"
      );
    });

    expect(
      screen.getByRole("button", { name: /^import conversation history$/i })
    ).toBeInTheDocument();

    unmount();
    renderSettingsView();

    expect(screen.getByRole("tab", { name: /^my profile$/i })).toHaveAttribute(
      "aria-selected",
      "true"
    );
    expect(
      screen.getByRole("button", { name: /^import conversation history$/i })
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /^appearance$/i }));

    expect(
      screen.queryByRole("button", { name: /^import conversation history$/i })
    ).not.toBeInTheDocument();

    await waitFor(() => {
      expect(window.sessionStorage.getItem(SETTINGS_TAB_STORAGE_KEY)).toBe(
        "appearance"
      );
    });
  });

  it("frames System Docs as constitutional overlays within My Profile data", async () => {
    renderSettingsView();

    fireEvent.click(screen.getByRole("tab", { name: /^my profile$/i }));

    expect(
      screen.getByTestId("settings-system-docs-surface")
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        /System Docs are high-authority constitutional overlays for the assistant prompt\./i
      )
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        /They are not the normal place for project documents or project knowledge ingestion\./i
      )
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        /Project-local working docs will live in a separate Project Knowledge Base surface in the project menu\./i
      )
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/project document ingestion lane/i)
    ).not.toBeInTheDocument();
  });

  it("does not expose Diagnostics and falls back when it was persisted", async () => {
    window.sessionStorage.setItem(SETTINGS_TAB_STORAGE_KEY, "diagnostics");

    renderSettingsView();

    expect(
      screen.queryByRole("tab", { name: /^diagnostics$/i })
    ).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /^appearance$/i })).toHaveAttribute(
      "aria-selected",
      "true"
    );
    expect(
      screen.queryByRole("button", { name: /^import conversation history$/i })
    ).not.toBeInTheDocument();

    await waitFor(() => {
      expect(window.sessionStorage.getItem(SETTINGS_TAB_STORAGE_KEY)).toBe(
        "appearance"
      );
    });
  });

  it("keeps per-tab scroll memory intact while switching between tabs", async () => {
    const originalAddEventListener = HTMLElement.prototype.addEventListener;
    const scrollListeners: EventListener[] = [];
    const addEventListenerSpy = vi
      .spyOn(HTMLElement.prototype, "addEventListener")
      .mockImplementation(function (
        this: HTMLElement,
        type: string,
        listener: EventListenerOrEventListenerObject,
        options?: boolean | AddEventListenerOptions
      ) {
        if (
          this.getAttribute("data-testid") === "settings-panel-scroll-body" &&
          type === "scroll"
        ) {
          scrollListeners.push(listener as EventListener);
        }
        return originalAddEventListener.call(
          this,
          type,
          listener as any,
          options as any
        );
      });

    try {
      renderSettingsView();

      await act(async () => {
        fireEvent.click(screen.getByRole("tab", { name: /^my profile$/i }));
      });

      await waitFor(() => {
        expect(
          screen.getByRole("button", { name: /^import conversation history$/i })
        ).toBeInTheDocument();
      });
      await waitFor(() => {
        expect(scrollListeners.length).toBeGreaterThanOrEqual(1);
      });

      const shell = screen.getByTestId("settings-panel-scroll-body");
      let scrollTop = 0;
      Object.defineProperty(shell, "scrollTop", {
        get: () => scrollTop,
        set: (value) => {
          scrollTop = Number(value);
        },
        configurable: true,
      });

      scrollTop = 180;
      await act(async () => {
        scrollListeners.at(-1)?.(new Event("scroll"));
      });

      await act(async () => {
        fireEvent.click(screen.getByRole("tab", { name: /^appearance$/i }));
      });
      await waitFor(() => {
        expect(screen.getByRole("tab", { name: /^appearance$/i })).toHaveAttribute(
          "aria-selected",
          "true"
        );
      });

      await act(async () => {
        fireEvent.click(screen.getByRole("tab", { name: /^my profile$/i }));
      });

      await waitFor(() => {
        expect(scrollTop).toBe(180);
        expect(
          screen.getByRole("button", { name: /^import conversation history$/i })
        ).toBeInTheDocument();
      });
    } finally {
      addEventListenerSpy.mockRestore();
    }
  });
});
