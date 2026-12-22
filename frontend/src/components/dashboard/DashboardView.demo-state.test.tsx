import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { PersonalFactRecord } from "@/lib/api";

const runtimeState = vi.hoisted(() => ({
  invokeTauriCommandMock: vi.fn(),
  tauriRuntime: false,
}));

const authState = vi.hoisted(() => ({
  value: { token: null } as { token: string | null; status?: string; ready?: boolean },
  allowGate: false,
}));

const apiState = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  patch: vi.fn(),
}));

const workspaceState = vi.hoisted(() => ({
  requestWorkspaceOpenMock: vi.fn(() => true),
}));

vi.mock("@/lib/runtimeConfig", () => ({
  resolveBackendUrl: (path: string) =>
    `http://backend.test${path.startsWith("/") ? path : `/${path}`}`,
  getRuntimeConfigSync: () => ({
    mode: runtimeState.tauriRuntime ? "tauri" : "web",
    backendBaseUrl: "http://backend.test",
    apiBaseUrl: "http://backend.test/api",
    sseUrl: "http://backend.test/api/events",
    sharePublicBaseUrl: "http://share.test",
    authMode: "local",
  }),
  isTauriRuntime: () => runtimeState.tauriRuntime,
  invokeTauriCommand: runtimeState.invokeTauriCommandMock,
}));

vi.mock("@/lib/api", () => ({
  default: {
    get: apiState.get,
    post: apiState.post,
    patch: apiState.patch,
  },
}));

vi.mock("@/features/workspace/state/useWorkspaceState", () => ({
  requestWorkspaceOpen: workspaceState.requestWorkspaceOpenMock,
}));

vi.mock("@/lib/authState", () => ({
  checkAuthGate: vi.fn(() => authState.allowGate),
  useAuthState: vi.fn(() => authState.value),
}));

vi.mock("@/components/modals/ImageGenModal", () => ({
  ImageGenModal: () => null,
}));

vi.mock("@/components/modals/ImagePreviewModal", () => ({
  default: () => null,
}));

vi.mock("@/components/documents/DocumentTile", () => ({
  default: ({ file }: { file: { name: string } }) => <div>{file.name}</div>,
}));

vi.mock("@/components/surface/FrameCard", () => ({
  default: ({ children }: { children?: ReactNode }) => <>{children ?? null}</>,
}));

vi.mock("@/components/ui/button", () => ({
  Button: ({
    children,
    ...props
  }: ButtonHTMLAttributes<HTMLButtonElement>) => (
    <button {...props}>{children}</button>
  ),
}));

vi.mock("@/features/dashboard/components/DashboardGallery", () => ({
  default: ({ items }: { items: Array<{ src: string; prompt?: string }> }) => (
    <div data-testid="dashboard-gallery-mock">
      {items.map((item) => (
        <span key={item.src}>{item.prompt}</span>
      ))}
    </div>
  ),
}));

import DashboardView from "@/components/dashboard/DashboardView";

function setViewportWidth(width: number) {
  Object.defineProperty(window, "innerWidth", {
    configurable: true,
    writable: true,
    value: width,
  });
  act(() => {
    window.dispatchEvent(new Event("resize"));
  });
}

const EXT_COLORS = {
  pdf: "#000",
  doc: "#000",
  md: "#000",
  png: "#000",
  sketch: "#000",
  txt: "#000",
  docx: "#000",
  jpeg: "#000",
  codex: "#000",
} as const;

describe("DashboardView beta contract", () => {
  beforeEach(() => {
    act(() => {
      setViewportWidth(1280);
    });
    authState.allowGate = false;
    authState.value = { token: null };
    apiState.get.mockReset();
    workspaceState.requestWorkspaceOpenMock.mockReset();
  });

  afterEach(() => {
    act(() => {
      setViewportWidth(1280);
    });
    runtimeState.tauriRuntime = false;
    runtimeState.invokeTauriCommandMock.mockReset();
    cleanup();
    vi.clearAllMocks();
  });

  it("keeps the gallery empty state honest when no saved images exist", () => {
    render(
      <DashboardView
        extColors={EXT_COLORS}
        gallery={[]}
        onImagePrompt={vi.fn()}
        onRequestNewProject={vi.fn()}
        onRequestNewThread={vi.fn()}
        onNavigateDocuments={vi.fn()}
        onNavigateGallery={vi.fn()}
        threadGridRows={2}
      />
    );

    expect(screen.getByText("Codexify Design Tokens.pdf")).toBeInTheDocument();
    expect(screen.getByText("No gallery images yet. Generate or upload to get started.")).toBeInTheDocument();
    expect(screen.queryByText("Demo: Warm Gradient")).not.toBeInTheDocument();
    expect(screen.queryByText("Hide Mock Items")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Dismiss demo documents")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Dismiss demo gallery")).not.toBeInTheDocument();
  });

  it("keeps recent threads capped and renders saved gallery images without demo fallbacks", async () => {
    authState.allowGate = true;
    apiState.get.mockImplementation(async (url: string) => {
      if (url === "/chat/threads") {
        return {
          data: Array.from({ length: 8 }, (_, index) => ({
            id: `thread-${index + 1}`,
            title: `Thread ${index + 1}`,
            lastMessage: `Message ${index + 1}`,
          })),
        };
      }
      if (url === "/media/documents") {
        return {
          data: { documents: [] },
        };
      }
      return { data: {} };
    });

    render(
      <DashboardView
        extColors={EXT_COLORS}
        gallery={[
          {
            src: "/media/images/real-dashboard.png",
            prompt: "Real dashboard image",
          },
          {
            src: "/media/images/mock-dashboard.png",
            prompt: "Mock dashboard image",
            mock: true,
          },
        ]}
        onImagePrompt={vi.fn()}
        onRequestNewProject={vi.fn()}
        onRequestNewThread={vi.fn()}
        onNavigateDocuments={vi.fn()}
        onNavigateGallery={vi.fn()}
        threadGridRows={2}
      />
    );

    expect(await screen.findByRole("button", { name: "Open thread Thread 1" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /^Open thread / })).toHaveLength(6);
    expect(screen.getByTestId("dashboard-recent-threads-grid")).toHaveStyle({
      gridTemplateColumns: "repeat(3, minmax(0, 1fr))",
    });
    const actionRow = screen.getByRole("button", { name: "Create new thread" }).parentElement;
    expect(actionRow).toHaveClass("flex-nowrap");
    expect(actionRow).not.toHaveClass("flex-wrap");
    expect(screen.getByText("Codexify Design Tokens.pdf")).toBeInTheDocument();
    expect(screen.getByText("Real dashboard image")).toBeInTheDocument();
    expect(screen.queryByText("Mock dashboard image")).not.toBeInTheDocument();
    expect(screen.queryByText("Demo: Warm Gradient")).not.toBeInTheDocument();
    expect(screen.queryByText("No gallery images yet. Generate or upload to get started.")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Dismiss demo documents")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Dismiss demo gallery")).not.toBeInTheDocument();
  });

  it("keeps Feed in a mobile stack and opens recent documents explicitly", async () => {
    setViewportWidth(390);
    authState.allowGate = true;
    apiState.get.mockImplementation(async (url: string) => {
      if (url === "/chat/threads") {
        return { data: [] };
      }
      if (url === "/media/documents") {
        return {
          data: {
            documents: [
              {
                id: "doc-1",
                filename: "User Plan.md",
                ext: "md",
                embedding_status: "failed",
                embedding_error: "parsed_text_missing",
              },
            ],
          },
        };
      }
      return { data: {} };
    });

    const { container } = render(
      <DashboardView
        extColors={EXT_COLORS}
        gallery={[
          {
            src: "/media/images/real-dashboard.png",
            prompt: "Real dashboard image",
          },
        ]}
        onImagePrompt={vi.fn()}
        onRequestNewProject={vi.fn()}
        onRequestNewThread={vi.fn()}
        onNavigateDocuments={vi.fn()}
        onNavigateGallery={vi.fn()}
        threadGridRows={2}
      />
    );

    await waitFor(() => {
      expect(container.querySelector('[data-layout-mode="feed-stack"]')).toBeTruthy();
      expect(screen.getByTestId("dashboard-layout")).toHaveAttribute(
        "data-dashboard-layout",
        "feed-stack"
      );
    });

    expect(
      within(screen.getByTestId("dashboard-mobile-doc-row-doc-1")).getByText(
        "Failed - No text"
      )
    ).toBeInTheDocument();

    const openRecentDocumentButton = await screen.findByRole("button", {
      name: "Open User Plan.md in Workspace",
    });
    fireEvent.click(openRecentDocumentButton);

    expect(workspaceState.requestWorkspaceOpenMock).toHaveBeenCalledWith(
      expect.objectContaining({
        doc: expect.objectContaining({
          id: "doc-1",
          name: "User Plan.md",
          ext: "md",
        }),
        source: "documents",
        targetView: "documents",
      }),
      expect.objectContaining({
        source: "documents",
        targetView: "documents",
      })
    );
  });
});

function syntheticFact(id: number, status = "candidate", owner = "account-a", active = true): PersonalFactRecord {
  const timestamp = new Date(Date.UTC(2026, 11, 1, 0, id)).toISOString();
  return {
    id, user_id: owner, key: `synthetic_key_${id}`, value: `synthetic_value_${id}`,
    status, is_active: active, confidence: 0.8, last_confirmed_at: null,
    created_at: timestamp, updated_at: timestamp,
  };
}

describe("Dashboard Personal Facts candidate queue", () => {
  let rows: PersonalFactRecord[];
  let owner: string;
  let failList: boolean;

  function renderFeed() {
    return render(
      <DashboardView
        extColors={EXT_COLORS}
        gallery={[]}
        onImagePrompt={vi.fn()}
        onRequestNewProject={vi.fn()}
        onRequestNewThread={vi.fn()}
        onNavigateDocuments={vi.fn()}
        onNavigateGallery={vi.fn()}
        threadGridRows={2}
      />
    );
  }

  beforeEach(() => {
    localStorage.clear();
    owner = "account-a";
    authState.allowGate = true;
    authState.value = { status: "authenticated", ready: true, token: "synthetic-session-a" };
    failList = false;
    rows = [
      syntheticFact(1),
      ...Array.from({ length: 100 }, (_, i) =>
        syntheticFact(i + 2, ["verified", "disputed", "archived"][i % 3], owner, i % 3 !== 2)),
      syntheticFact(102, "candidate", "account-b"),
      syntheticFact(103, "candidate", owner, false),
    ];
    apiState.get.mockReset().mockImplementation(async (path: string, config?: { params?: { limit?: number; offset?: number } }) => {
      const owned = rows.filter((fact) => fact.user_id === owner)
        .sort((a, b) => b.id - a.id).map((fact) => ({ ...fact }));
      if (path === "/api/projects") return { data: [{ user_id: owner }] };
      if (path === "/chat/threads" || path === "/media/documents") return { data: [] };
      if (path === "/api/personal-facts" || path === "/api/personal-facts/candidates") {
        if (failList) throw new Error("Candidate read failed");
        const limit = config?.params?.limit ?? 50;
        if (path === "/api/personal-facts") return { data: { facts: owned.slice(0, limit) } };
        const eligible = owned.filter((fact) => fact.status === "candidate" && fact.is_active);
        const offset = config?.params?.offset ?? 0;
        return { data: { ok: true, facts: eligible.slice(offset, offset + limit), total: eligible.length, limit, offset } };
      }
      const detail = path.match(/^\/api\/personal-facts\/(\d+)$/);
      if (detail) {
        const fact = owned.find((row) => row.id === Number(detail[1]));
        if (!fact) throw new Error("Fact not found");
        return { data: { ok: true, fact, evidence: [] } };
      }
      throw new Error(`Unexpected fetch: ${path}`);
    });
    apiState.post.mockReset().mockImplementation(async (path: string) => {
      const action = path.match(/^\/api\/personal-facts\/candidates\/(\d+)\/(approve|reject)$/);
      const fact = action && rows.find((row) =>
        row.id === Number(action[1]) && row.user_id === owner && row.status === "candidate" && row.is_active);
      if (!fact || !action) throw new Error("Review denied");
      fact.status = action[2] === "approve" ? "verified" : "disputed";
      return { data: { ok: true, fact: { ...fact } } };
    });
    apiState.patch.mockReset();
  });

  afterEach(() => {
    cleanup();
    localStorage.clear();
    authState.allowGate = false;
    authState.value = { token: null };
  });

  it("opens the exact older candidate behind 100 newer non-candidates and restores it via Customize Feed", async () => {
    renderFeed();
    expect(await screen.findByText("1 candidate awaiting your decision")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Review 1 Personal Facts" }));
    expect(screen.getByText("synthetic_key_1")).toBeInTheDocument();
    expect(screen.queryByText("synthetic_key_102")).not.toBeInTheDocument();
    expect(apiState.get).toHaveBeenCalledWith("/api/personal-facts/candidates", {
      params: { status: "candidate", limit: 4, offset: 0 },
    });
    expect(apiState.get.mock.calls.some(([path]) => path === "/api/personal-facts")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Customize Feed" }));
    await screen.findByText("Saved for your account on this device.");
    const preference = screen.getByRole("checkbox", { name: "Personal Facts Review" });
    fireEvent.click(preference);
    expect(screen.queryByRole("article", { name: "Personal Facts Review" })).not.toBeInTheDocument();
    fireEvent.click(preference);
    expect(screen.getByText("1 candidate awaiting your decision")).toBeInTheDocument();
    expect(apiState.post).not.toHaveBeenCalled();
    expect(apiState.patch).not.toHaveBeenCalled();
    expect(rows[0].status).toBe("candidate");
  });

  it("renders the account total above the four-item page, replenishes it after review, and isolates a second account", async () => {
    rows.push(...Array.from({ length: 120 }, (_, i) => syntheticFact(200 + i)));
    const view = renderFeed();
    fireEvent.click(await screen.findByRole("button", { name: "Review 121 Personal Facts" }));
    expect(screen.getByText("Candidate 1 of 4 in this batch")).toBeInTheDocument();
    expect(screen.getByText("synthetic_key_319")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByText("120 candidates awaiting your decision")).toBeInTheDocument();
    expect(screen.getByText("synthetic_key_318")).toBeInTheDocument();
    expect(screen.queryByText("synthetic_key_319")).not.toBeInTheDocument();
    expect(apiState.post).toHaveBeenCalledWith("/api/personal-facts/candidates/319/approve", expect.any(Object));
    view.unmount();
    owner = "account-b";
    authState.value = { ...authState.value, token: "synthetic-session-b" };
    renderFeed();
    fireEvent.click(await screen.findByRole("button", { name: "Review 1 Personal Facts" }));
    expect(screen.getByText("synthetic_key_102")).toBeInTheDocument();
    expect(screen.queryByText("synthetic_key_318")).not.toBeInTheDocument();
  });

  it.each(["Approve", "Not accurate"])("removes the Feed card after %s of the last candidate, including remount", async (action) => {
    const view = renderFeed();
    fireEvent.click(await screen.findByRole("button", { name: "Review 1 Personal Facts" }));
    fireEvent.click(screen.getByRole("button", { name: action }));
    await waitFor(() => expect(screen.queryByRole("article", { name: "Personal Facts Review" })).not.toBeInTheDocument());
    expect(apiState.post).toHaveBeenCalledWith(
      `/api/personal-facts/candidates/1/${action === "Approve" ? "approve" : "reject"}`, expect.any(Object),
    );
    expect(rows[0].status).toBe(action === "Approve" ? "verified" : "disputed");
    view.unmount();
    await act(async () => { renderFeed(); });
    expect(apiState.get.mock.calls.filter(([path]) => path === "/api/personal-facts/candidates")).toHaveLength(3);
    expect(screen.queryByRole("article", { name: "Personal Facts Review" })).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows Retry instead of a false zero on failed initial and post-action reads", async () => {
    failList = true;
    renderFeed();
    expect(await screen.findByText("Review queue unavailable")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Candidate read failed");
    expect(screen.queryByText("0 candidates awaiting your decision")).not.toBeInTheDocument();
    failList = false;
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    fireEvent.click(await screen.findByRole("button", { name: "Review 1 Personal Facts" }));
    apiState.post.mockRejectedValueOnce(new Error("Review denied"));
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Review denied");
    expect(screen.getByText("1 candidate awaiting your decision")).toBeInTheDocument();
    failList = true;
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByText("Review queue unavailable")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.queryByText("0 candidates awaiting your decision")).not.toBeInTheDocument();
    failList = false;
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.queryByRole("article", { name: "Personal Facts Review" })).not.toBeInTheDocument());
  });
});
