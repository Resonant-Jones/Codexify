import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import SidebarRoot from "../SidebarRoot";
import type { Thread } from "@/types/ui";

const observedAt = "2026-12-24T12:00:00.123456+00:00";
const later = "2026-12-24T12:00:00.123457+00:00";

function createThread(id: string): Thread {
  return {
    id,
    title: `Thread ${id}`,
    lastMessage: "Sidebar filter test thread",
    unread: 0,
    participants: [],
    messages: [],
  };
}

const useSidebarThreadsOptionsSpy = vi.fn();
const mockSidebarState = vi.hoisted(() => ({
  currentProjectId: null as string | null,
  projectList: [] as Array<{
    id: string;
    name: string;
    icon?: string;
    description?: string;
    systemRole?: "general" | "imports" | null;
    archivedAt?: string | null;
    updated_at?: string;
    user_id?: string;
  }>,
}));
const sidebarSpies = vi.hoisted(() => ({
  setScope: vi.fn(),
  setProjectList: vi.fn(),
  refreshProjectsFromServer: vi.fn(),
}));
const apiSpies = vi.hoisted(() => ({
  patch: vi.fn(),
  get: vi.fn(),
  delete: vi.fn(),
  post: vi.fn(),
}));

vi.mock("@/lib/api", () => ({ default: apiSpies }));

vi.mock("../useSidebarThreads", () => ({
  default: (options: any) => {
    useSidebarThreadsOptionsSpy(options);
    return {
    threads: [createThread("thread-1")],
    displayThreads: [createThread("thread-1")],
    scopeLabel: "General",
    currentProjectId: mockSidebarState.currentProjectId,
    setScope: sidebarSpies.setScope,
    originSystem: options.originSystem ?? null,
    setOriginSystem: options.onOriginSystemChange,
    originOptions: [
      { value: "codexify", label: "Codexify", description: "Codexify" },
      { value: "openai", label: "ChatGPT", description: "ChatGPT" },
      { value: "anthropic", label: "Claude", description: "Claude" },
    ],
    renameThread: vi.fn().mockResolvedValue(undefined),
    toggleArchiveThread: vi.fn().mockResolvedValue(undefined),
    deleteThread: vi.fn().mockResolvedValue(undefined),
    looseCount: 0,
    };
  },
}));

vi.mock("../useProjectsCache", () => ({
  default: () => ({
    projectList: mockSidebarState.projectList,
    setProjectList: sidebarSpies.setProjectList,
    refreshProjectsFromServer: sidebarSpies.refreshProjectsFromServer,
    looseCount: 0,
  }),
}));

vi.mock("../ProjectList", () => ({
  default: (props: any) => (
    <div ref={props.scrollRef} data-testid="project-list">
      {props.projects.map((project: any) => (
        <div key={project.id}>
          <button onClick={() => props.onPick(project.id)}>pick-{project.id}</button>
          <button onClick={() => props.onRequestRename(project)}>rename-{project.id}</button>
          <button onClick={() => props.onArchiveProject(project.id)}>archive-{project.id}</button>
          <button onClick={() => props.onRestoreProject(project.id)}>restore-{project.id}</button>
          <button onClick={() => props.onDeleteProject(project.id)}>delete-{project.id}</button>
        </div>
      ))}
    </div>
  ),
}));

describe("SidebarRoot canonical origin filter wiring", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
    window.localStorage.setItem("cfy.sidebarTab", "threads");
    mockSidebarState.currentProjectId = null;
    mockSidebarState.projectList = [];
    apiSpies.get.mockReset().mockImplementation(async () => ({
      data: mockSidebarState.projectList.map(p => ({ ...p, archived_at: p.archivedAt ?? null })),
    }));
    apiSpies.patch.mockReset().mockResolvedValue({ data: { ok: true } });
    apiSpies.delete.mockResolvedValue({ data: { ok: true } });
    apiSpies.post.mockResolvedValue({ data: { ok: true } });
    sidebarSpies.refreshProjectsFromServer.mockResolvedValue(undefined);
  });

  it("restores each sidebar list on tab return and starts a new Project's Threads at the top", () => {
    mockSidebarState.currentProjectId = "one";
    mockSidebarState.projectList = [
      { id: "one", name: "First Project" },
      { id: "two", name: "Second Project" },
    ];
    const props = { threads: [], activeId: null, onSelect: vi.fn(), onNewChat: vi.fn() };
    const { rerender } = render(<SidebarRoot {...props} />);
    const projectTab = screen.getByRole("tab", { name: "Projects" });
    const threadsTab = screen.getByRole("tab", { name: "Threads" });
    const threadRail = () => screen.getByTestId("thread-rail-guide").parentElement!;
    const projectRail = () => screen.getByTestId("project-list");
    threadRail().scrollTop = 280;

    fireEvent.click(projectTab);
    expect(projectRail().scrollTop).toBe(0);
    projectRail().scrollTop = 950;

    fireEvent.click(screen.getByRole("button", { name: "pick-one" }));
    expect(sidebarSpies.setScope).toHaveBeenLastCalledWith("one");
    expect(threadRail().scrollTop).toBe(280);

    fireEvent.keyDown(threadsTab, { key: "ArrowRight" });
    expect(projectRail().scrollTop).toBe(950);

    mockSidebarState.currentProjectId = "two";
    fireEvent.click(screen.getByRole("button", { name: "pick-two" }));
    rerender(<SidebarRoot {...props} />);
    expect(sidebarSpies.setScope).toHaveBeenLastCalledWith("two");
    expect(threadRail().scrollTop).toBe(0);

    fireEvent.click(projectTab);
    expect(projectRail().scrollTop).toBe(950);
  });

  it("forwards the controlled canonical origin between the toolbar and parent loader seam", () => {
    const onOriginSystemChange = vi.fn();
    render(
      <SidebarRoot
        threads={[]}
        activeId={null}
        onSelect={vi.fn()}
        onNewChat={vi.fn()}
        originSystem="anthropic"
        onOriginSystemChange={onOriginSystemChange}
      />
    );

    expect(useSidebarThreadsOptionsSpy).toHaveBeenLastCalledWith(
      expect.objectContaining({
        originSystem: "anthropic",
        onOriginSystemChange,
      })
    );

    const toolbar = screen.getByRole("toolbar", { name: "Canonical conversation origin filter" });
    expect(toolbar).toBeInTheDocument();
    expect(within(toolbar).getByRole("button", { name: "All" })).toHaveAttribute(
      "aria-pressed",
      "false"
    );
    expect(screen.getByRole("button", { name: "Claude" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(screen.getByRole("button", { name: "Codexify" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "ChatGPT" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "ChatGPT" }));
    expect(onOriginSystemChange).toHaveBeenCalledWith("openai");
  });

  it("keeps the canonical origin filter out of the Projects tab", () => {
    render(
      <SidebarRoot
        threads={[]}
        activeId={null}
        onSelect={vi.fn()}
        onNewChat={vi.fn()}
        onOriginSystemChange={vi.fn()}
      />
    );

    expect(screen.getByRole("button", { name: "Claude" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));

    expect(screen.getByTestId("project-list")).toBeInTheDocument();
    expect(screen.queryByRole("toolbar", { name: "Canonical conversation origin filter" })).not.toBeInTheDocument();
  });

  it("keeps the legacy Guardian tab key by default and isolates Documents tabs", () => {
    const guardian = render(
      <SidebarRoot threads={[]} activeId={null} onSelect={vi.fn()} onNewChat={vi.fn()} />
    );

    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
    expect(window.localStorage.getItem("cfy.sidebarTab")).toBe("projects");
    guardian.unmount();

    window.localStorage.setItem("cfy.sidebarTab", "threads");
    render(
      <SidebarRoot
        threads={[]}
        activeId={null}
        onSelect={vi.fn()}
        onNewChat={vi.fn()}
        persistence={{ tabStorageKey: "cfy.documents.sidebarTab", projectStorageKey: null }}
      />
    );

    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
    expect(window.localStorage.getItem("cfy.documents.sidebarTab")).toBe("projects");
    expect(window.localStorage.getItem("cfy.sidebarTab")).toBe("threads");
    expect(useSidebarThreadsOptionsSpy).toHaveBeenLastCalledWith(
      expect.objectContaining({
        persistence: { tabStorageKey: "cfy.documents.sidebarTab", projectStorageKey: null },
      })
    );
  });

  it("shows a dismissible Project Knowledge Base notice once", () => {
    mockSidebarState.currentProjectId = "project-42";
    mockSidebarState.projectList = [{ id: "project-42", name: "Launch Project" }];

    const firstRender = render(
      <SidebarRoot threads={[]} activeId={null} onSelect={vi.fn()} onNewChat={vi.fn()} />
    );

    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));

    expect(
      screen.getByTestId("project-knowledge-base-entry")
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Project Documents and the Project Knowledge Base live in the Projects rail on the left\./i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/System Docs stay in Settings > Data/i)
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Dismiss Project Knowledge Base notice" })
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Dismiss Project Knowledge Base notice" }));

    expect(screen.queryByTestId("project-knowledge-base-entry")).not.toBeInTheDocument();
    expect(window.localStorage.getItem("cfy.sidebar.projectKnowledgeBaseNoticeDismissed")).toBe(
      "true"
    );

    firstRender.unmount();

    render(<SidebarRoot threads={[]} activeId={null} onSelect={vi.fn()} onNewChat={vi.fn()} />);

    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));

    expect(screen.queryByTestId("project-knowledge-base-entry")).not.toBeInTheDocument();
  });

  it("archives through PATCH and falls back to the durable General role when selected", async () => {
    mockSidebarState.currentProjectId = "project-42";
    mockSidebarState.projectList = [
      { id: "general", name: "Home", systemRole: "general", archivedAt: null },
      { id: "project-42", name: "Launch Project", systemRole: null, archivedAt: null, user_id: "a", updated_at: observedAt },
    ];

    const props = { threads: [], activeId: null, onSelect: vi.fn(), onNewChat: vi.fn() };
    const { rerender } = render(<SidebarRoot {...props} />);
    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
    fireEvent.click(screen.getByRole("button", { name: "archive-project-42" }));

    await waitFor(() => {
      expect(apiSpies.patch).toHaveBeenCalledWith(
        "/api/projects/project-42",
        { archived: true, expected_updated_at: observedAt }
      );
    });
    await waitFor(() => expect(sidebarSpies.refreshProjectsFromServer).toHaveBeenCalled());
    expect(sidebarSpies.setScope).not.toHaveBeenCalled();
    mockSidebarState.projectList = mockSidebarState.projectList.map(row =>
      row.id === "project-42" ? { ...row, archivedAt: later, updated_at: later } : row
    );
    rerender(<SidebarRoot {...props} />);
    expect(sidebarSpies.setScope).toHaveBeenCalledWith("general");
  });

  it("keeps the attempted name in the dialog when Guardian rejects a rename", async () => {
    mockSidebarState.projectList = [{ id: "project-9", name: "Original", user_id: "a", updated_at: observedAt }];
    apiSpies.patch.mockRejectedValueOnce({ response: { status: 409, data: { message: "Name already used" } } });

    render(<SidebarRoot threads={[]} activeId={null} onSelect={vi.fn()} onNewChat={vi.fn()} />);
    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
    fireEvent.click(screen.getByRole("button", { name: "rename-project-9" }));
    const form = within(screen.getByRole("dialog", { name: "Rename Project" }));
    fireEvent.change(form.getByLabelText("Name"), { target: { value: "Duplicate" } });
    fireEvent.click(form.getByRole("button", { name: "Save" }));

    expect(await form.findByRole("alert")).toHaveTextContent("Name already used");
    expect(form.getByLabelText("Name")).toHaveValue("Duplicate");
    expect(sidebarSpies.setProjectList).not.toHaveBeenCalled();
    fireEvent.click(form.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("never sends an unversioned selection or invents a revision at submit", async () => {
    mockSidebarState.projectList = [{ id: "9", name: "Draft", user_id: "a" }];
    render(<SidebarRoot threads={[]} activeId={null} onSelect={vi.fn()} onNewChat={vi.fn()} />);
    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
    fireEvent.click(screen.getByRole("button", { name: "rename-9" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "New" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/refresh/i);
    expect(apiSpies.patch).not.toHaveBeenCalled();
  });

  it("purges an open editor when access disappears and does not restore it with the row", () => {
    const row = { id: "9", name: "Restricted", user_id: "a", updated_at: observedAt };
    mockSidebarState.projectList = [row];
    const props = { threads: [], activeId: null, onSelect: vi.fn(), onNewChat: vi.fn() };
    const { rerender } = render(<SidebarRoot {...props} />);
    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
    fireEvent.click(screen.getByRole("button", { name: "rename-9" }));
    expect(screen.getByLabelText("Name")).toHaveValue(row.name);
    mockSidebarState.projectList = [];
    rerender(<SidebarRoot {...props} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    mockSidebarState.projectList = [row];
    rerender(<SidebarRoot {...props} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(apiSpies.patch).not.toHaveBeenCalled();
  });

  it("preserves the reviewed rename base through a concurrent refresh", async () => {
    mockSidebarState.projectList = [{ id: "9", name: "Original", user_id: "a", updated_at: observedAt }];
    const props = { threads: [], activeId: null, onSelect: vi.fn(), onNewChat: vi.fn() };
    const { rerender } = render(<SidebarRoot {...props} />);
    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
    fireEvent.click(screen.getByRole("button", { name: "rename-9" }));
    mockSidebarState.projectList = [{ id: "9", name: "Another writer", user_id: "a", updated_at: later }];
    rerender(<SidebarRoot {...props} />);
    const form = within(screen.getByRole("dialog"));
    fireEvent.change(form.getByLabelText("Name"), { target: { value: "My edit" } });
    fireEvent.click(form.getByRole("button", { name: "Save" }));
    expect(await form.findByRole("alert")).toHaveTextContent(/changed/i);
    expect(apiSpies.patch).not.toHaveBeenCalled();
    expect(form.getByLabelText("Name")).toHaveValue("My edit");
  });

  it("renders a structured ownership conflict as safe text without replay", async () => {
    mockSidebarState.projectList = [{ id: "9", name: "Draft", user_id: "a", updated_at: observedAt }];
    const detail = { code: "project_ownership_authority_conflict", message: "Ownership conflict." };
    apiSpies.patch.mockRejectedValueOnce({ response: { status: 409, data: { detail } } });
    render(<SidebarRoot threads={[]} activeId={null} onSelect={vi.fn()} onNewChat={vi.fn()} />);
    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
    fireEvent.click(screen.getByRole("button", { name: "rename-9" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "New" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ownership conflict.");
    expect(apiSpies.patch).toHaveBeenCalledTimes(1);
    expect(sidebarSpies.setProjectList).not.toHaveBeenCalled();
  });

  it.each([404, 409, 428])("never replays rejected PATCH through another alias (%i)", async (status) => {
    mockSidebarState.projectList = [{ id: "9", name: "Draft", user_id: "a", updated_at: observedAt }];
    apiSpies.patch.mockRejectedValueOnce({ response: { status, data: { message: "Refresh required" } } });
    render(<SidebarRoot threads={[]} activeId={null} onSelect={vi.fn()} onNewChat={vi.fn()} />);
    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
    fireEvent.click(screen.getByRole("button", { name: "rename-9" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "New" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Refresh required");
    expect(apiSpies.patch).toHaveBeenCalledTimes(1);
    expect(sidebarSpies.setProjectList).not.toHaveBeenCalled();
  });

  it("reconciles an archive after response loss from an authorized, newer row", async () => {
    const row = { id: "9", name: "Draft", user_id: "a", updated_at: observedAt };
    mockSidebarState.projectList = [row];
    mockSidebarState.currentProjectId = "9";
    apiSpies.patch.mockImplementationOnce(async () => {
      apiSpies.get.mockResolvedValueOnce({
        data: [{ ...row, updated_at: later, archived_at: later }],
      });
      throw new Error("transport lost");
    });
    const props = { threads: [], activeId: null, onSelect: vi.fn(), onNewChat: vi.fn() };
    const { rerender } = render(<SidebarRoot {...props} />);
    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
    fireEvent.click(screen.getByRole("button", { name: "archive-9" }));
    await waitFor(() => expect(sidebarSpies.refreshProjectsFromServer).toHaveBeenCalled());
    expect(sidebarSpies.setScope).not.toHaveBeenCalled();
    mockSidebarState.projectList = [{ ...row, archivedAt: later, updated_at: later }];
    rerender(<SidebarRoot {...props} />);
    expect(sidebarSpies.setScope).toHaveBeenCalled();
    expect(apiSpies.get).toHaveBeenLastCalledWith("/api/projects");
    expect(apiSpies.get.mock.invocationCallOrder.at(-1)).toBeGreaterThan(
      apiSpies.patch.mock.invocationCallOrder[0]
    );
    expect(apiSpies.patch).toHaveBeenCalledTimes(1);
    expect(sidebarSpies.refreshProjectsFromServer).toHaveBeenCalled();
    expect(sidebarSpies.setProjectList).not.toHaveBeenCalled();
  });

  it.each([false, true])(
    "retains a newer selection while archive is pending (lost response %s)", async lost => {
      const row = { id: "9", name: "Draft", user_id: "a", updated_at: observedAt };
      const other = { id: "10", name: "Review", user_id: "a", updated_at: later };
      mockSidebarState.currentProjectId = "9";
      mockSidebarState.projectList = [row, other];
      let complete!: () => void;
      const pending = new Promise<void>(resolve => { complete = resolve; });
      apiSpies.patch.mockImplementationOnce(async () => {
        await pending;
        if (lost) {
          apiSpies.get.mockResolvedValueOnce({
            data: [{ ...row, archived_at: later, updated_at: later }, other],
          });
          throw new Error("response lost");
        }
        return { data: { ok: true } };
      });
      const props = { threads: [], activeId: "thread", onSelect: vi.fn(), onNewChat: vi.fn() };
      const { rerender } = render(<SidebarRoot {...props} projectId="9" />);
      fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
      fireEvent.click(screen.getByRole("button", { name: "archive-9" }));
      await waitFor(() => expect(apiSpies.patch).toHaveBeenCalledTimes(1));
      mockSidebarState.currentProjectId = "10";
      rerender(<SidebarRoot {...props} projectId="10" />);
      complete();
      await waitFor(() => expect(sidebarSpies.refreshProjectsFromServer).toHaveBeenCalled());
      mockSidebarState.projectList = [{ ...row, archivedAt: later, updated_at: later }, other];
      rerender(<SidebarRoot {...props} projectId="10" />);
      expect(sidebarSpies.setScope).not.toHaveBeenCalled();
      expect(apiSpies.patch).toHaveBeenCalledTimes(1);
    }
  );

  it.each(["foreign", "unavailable", "incomplete", "older", "same revision"])(
    "keeps an uncertain rename unresolved on %s readback", async (problem) => {
      const row = { id: "9", name: "Draft", user_id: "a", updated_at: observedAt };
      mockSidebarState.projectList = [row];
      apiSpies.patch.mockImplementationOnce(async () => {
        if (problem === "unavailable") apiSpies.get.mockRejectedValueOnce(new Error("offline"));
        else apiSpies.get.mockResolvedValueOnce({
          data: problem === "foreign"
            ? [{ ...row, user_id: "b", name: "New", updated_at: later }]
            : [{ ...row, name: "New", updated_at: problem === "older"
              ? "2026-12-24T12:00:00.123455+00:00"
              : problem === "same revision" ? observedAt : null }],
        });
        throw new Error("response lost");
      });
      render(<SidebarRoot threads={[]} activeId={null} onSelect={vi.fn()} onNewChat={vi.fn()} />);
      fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
      fireEvent.click(screen.getByRole("button", { name: "rename-9" }));
      fireEvent.change(screen.getByLabelText("Name"), { target: { value: "New" } });
      fireEvent.click(screen.getByRole("button", { name: "Save" }));
      expect(await screen.findByRole("alert")).toHaveTextContent(/confirm/i);
      expect(apiSpies.patch).toHaveBeenCalledTimes(1);
      expect(sidebarSpies.setProjectList).not.toHaveBeenCalled();
    }
  );

  it("preserves lifecycle payloads for rename, restore, and archived deletion", async () => {
    mockSidebarState.projectList = [
      {
        id: "project-9",
        name: "Old Project",
        user_id: "a",
        updated_at: observedAt,
        systemRole: null,
        archivedAt: "2026-08-30T12:00:00Z",
      },
    ];

    render(<SidebarRoot threads={[]} activeId={null} onSelect={vi.fn()} onNewChat={vi.fn()} />);
    fireEvent.click(screen.getByRole("tab", { name: "Projects" }));
    fireEvent.click(screen.getByRole("button", { name: "rename-project-9" }));
    const renameForm = within(screen.getByRole("dialog", { name: "Rename Project" }));
    expect(renameForm.getByLabelText("Name")).toHaveValue("Old Project");
    expect(renameForm.getByRole("button", { name: "Save" })).toBeDisabled();
    fireEvent.change(renameForm.getByLabelText("Name"), { target: { value: "  Renamed  " } });
    fireEvent.click(renameForm.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(sidebarSpies.setScope).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "restore-project-9" }));
    fireEvent.click(screen.getByRole("button", { name: "delete-project-9" }));

    await waitFor(() => {
      expect(apiSpies.patch).toHaveBeenCalledWith(
        "/api/projects/project-9",
        { name: "Renamed", expected_updated_at: observedAt }
      );
      expect(apiSpies.patch).toHaveBeenCalledWith(
        "/api/projects/project-9",
        { archived: false, expected_updated_at: observedAt }
      );
      expect(apiSpies.delete).toHaveBeenCalledWith("/api/projects/project-9");
    });
  });
});
