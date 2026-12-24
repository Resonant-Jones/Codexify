import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import GuardianChat from "@/features/chat/GuardianChat";
import api from "@/lib/api";

vi.mock("@/lib/api", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
  buildLlmCatalogPath: () => "/llm/catalog",
  clearInFlightCompletionTurnId: vi.fn(),
  getInFlightCompletionTurnId: vi.fn(() => null),
  getBackendOutageRemainingMs: vi.fn(() => 0),
}));

vi.mock("@/components/ui/dropdown-menu", () => ({
  DropdownMenu: ({ children }: any) => <div>{children}</div>,
  DropdownMenuTrigger: ({ children, asChild, ...props }: any) => {
    if (asChild) return children;
    return (
      <button type="button" {...props}>
        {children}
      </button>
    );
  },
  DropdownMenuContent: ({ children }: any) => <div>{children}</div>,
  DropdownMenuItem: ({ children, onClick, ...props }: any) => (
    <button type="button" onClick={onClick} {...props}>
      {children}
    </button>
  ),
}));

vi.mock("@/features/guardian/components/Composer", () => ({
  Composer: ({ providerOpenSignal }: { providerOpenSignal?: number }) => (
    <div data-testid="composer-stub">
      <div data-testid="provider-open-signal">
        {String(providerOpenSignal ?? 0)}
      </div>
    </div>
  ),
}));

vi.mock("@/features/chat/ChatView", () => ({
  default: () => <div data-testid="chat-view-stub" />,
}));

vi.mock("@/components/surface/FrameCard", () => ({
  default: ({ children }: any) => <div>{children}</div>,
}));

vi.mock("@/features/chat/useChat", () => ({
  default: () => ({
    messages: [],
    loading: false,
    error: null,
    hasMore: false,
    activateThread: vi.fn(),
    refreshSnapshot: vi.fn().mockResolvedValue([]),
    loadOlderMessages: vi.fn().mockResolvedValue([]),
    completionState: {
      isCompleting: false,
      activeTaskId: null,
      activeThreadId: null,
      startedAt: null,
    },
    startCompletion: vi.fn(),
    endCompletion: vi.fn(),
    updateCompletionTaskId: vi.fn(),
    startCompletionSession: vi.fn(),
    reassociateCompletionSession: vi.fn(() => true),
    updateCompletionSessionTurnId: vi.fn(() => true),
    finalizeCompletionSession: vi.fn(() => true),
    handleIncomingAssistantMessage: vi.fn(() => false),
    isCompletionInFlight: vi.fn(() => false),
    setCompletionInFlight: vi.fn(),
    refreshSnapshot: vi.fn(),
  }),
}));

vi.mock("@/hooks/useLiveEvents", () => {
  const snapshot = {
    subscribe: () => () => {},
  };
  return { useLiveEvents: () => snapshot };
});

vi.mock("@/state/contextTrace", () => ({
  setTrace: vi.fn(),
}));

vi.mock("@/features/chat/components/PromptCostIndicator", () => ({
  default: () => <div data-testid="prompt-cost-indicator" />,
}));

vi.mock("@/components/SessionRail/SessionRail", () => ({
  default: () => <div data-testid="session-rail-stub" />,
}));

vi.mock("@/imprint/api", () => ({
  fetchSystemPromptSummary: vi.fn().mockResolvedValue(null),
}));

describe("GuardianChat offline provider reroute", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (api.get as any).mockImplementation(async (url: string) => {
      if (url === "/health/llm") {
        return {
          data: {
            ok: false,
            status: "offline",
            provider: "local",
            model: "llama3",
            error: "ConnectTimeout",
          },
        };
      }
      return { data: {} };
    });
  });

  it.each([
    [{ observed_ready: true, cache: "stale" }, "Model health is out of date"],
    [{ observed_ready: null, inventory_state: "stale" }, "Model health is out of date"],
    [{ observed_ready: null, inventory_state: "partial" }, "Model inventory is incomplete"],
    [{ observed_ready: null }, "Model readiness is unknown"],
    [{ observed_ready: false, probe_denied: true }, "Model probe access denied"],
    [{ observed_ready: false, models_available: false }, "Selected model unavailable"],
  ] as const)("renders nested health evidence for the selected target %#", async (observation, label) => {
    (api.get as any).mockImplementation(async (path: string) => ({
      data: path === "/health/llm"
        ? { status: "degraded", details: {
            provider: "groq", model: "selected", error: "private diagnostic", ...observation,
          } }
        : {},
    }));
    render(<GuardianChat guardianName="Guardian" userName="tester"
      activeThread={{ id: "draft", title: "Draft" } as any}
      onSendMessage={vi.fn()} onNewChat={vi.fn()} />);
    expect(await screen.findByText(label)).toBeInTheDocument();
    expect(screen.queryByText(/No AI models|private diagnostic/i)).toBeNull();
    expect(screen.getByText(/Provider: groq.*Model: selected/)).toBeInTheDocument();
  });

  it("renders Switch provider in offline banner and triggers provider selector open signal", async () => {
    render(
      <GuardianChat
        guardianName="Guardian"
        userName="tester"
        activeThread={{ id: "draft", title: "Draft" } as any}
        onSendMessage={vi.fn().mockResolvedValue(undefined)}
        onNewChat={vi.fn()}
        sessionTabs={[
          {
            tabId: "tab-1",
            title: "Tab 1",
            modelId: "default",
            createdAt: "2026-02-16T00:00:00.000Z",
            updatedAt: "2026-02-16T00:00:00.000Z",
          } as any,
        ]}
        activeSessionTabId={"tab-1" as any}
      />
    );

    await screen.findByText("LLM backend offline");
    expect(screen.queryByText(/ConnectTimeout/i)).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "Guardian cannot reach the model endpoint right now. Check connectivity and model service health."
      )
    ).toBeInTheDocument();
    const switchButton = screen.getByRole("button", { name: "Switch provider" });
    expect(switchButton).toBeInTheDocument();
    expect(screen.getByTestId("provider-open-signal")).toHaveTextContent("0");

    fireEvent.click(switchButton);
    expect(screen.getByTestId("provider-open-signal")).toHaveTextContent("1");
  });

});
