import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import api from "@/lib/api";
import useProjectsCache from "../useProjectsCache";
import SidebarRoot from "../SidebarRoot";

vi.mock("../useSidebarThreads", () => ({
  default: () => ({ displayThreads: [], originOptions: [], currentProjectId: null }),
}));

vi.mock("@/lib/api", () => ({
  default: {
    get: vi.fn(),
  },
}));

vi.mock("@/lib/logging/logOnce", () => ({
  logOnce: vi.fn(),
}));

const authTestState = vi.hoisted(() => ({
  auth: { ready: true, status: "authenticated" as const, token: "account-a-session" },
}));

vi.mock("@/lib/authState", () => ({
  useAuthState: () => authTestState.auth,
  getAuthState: () => authTestState.auth,
  checkAuthGate: (auth: typeof authTestState.auth) =>
    auth.ready && auth.status === "authenticated",
}));

function ProjectsHarness() {
  const { projectList, accountId, loadedForCurrentAuth } = useProjectsCache();

  return (
    <div>
      <div data-testid="project-count">{projectList.length}</div>
      <div data-testid="project-names">{projectList.map((project) => project.name).join("|")}</div>
      <div data-testid="project-meta">{JSON.stringify(projectList[0] ?? null)}</div>
      <div data-testid="account-id">{accountId ?? "none"}</div>
      <div data-testid="projects-loaded">{String(loadedForCurrentAuth)}</div>
    </div>
  );
}

describe("useProjectsCache", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
    authTestState.auth = { ready: true, status: "authenticated", token: "account-a-session" };
    (api.get as any).mockResolvedValue({
      data: {
        projects: [{ id: 1, name: "General", icon: "📁", user_id: "account-a" }],
      },
    });
  });

  it("fetches projects once on mount and ignores focus churn", async () => {
    render(<ProjectsHarness />);

    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(1));
    expect(api.get).toHaveBeenCalledWith("/api/projects");
    expect(await screen.findByTestId("project-count")).toHaveTextContent("1");
    expect(screen.getByTestId("account-id")).toHaveTextContent("account-a");

    window.dispatchEvent(new Event("focus"));
    document.dispatchEvent(new Event("visibilitychange"));

    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(1));
  });

  it("cleans imported project labels and collapses duplicate General aliases", async () => {
    (api.get as any).mockResolvedValueOnce({
      data: {
        projects: [
          {
            id: 1,
            name: "ChatGPT - Quarterly Planning",
            icon: "📁",
            user_id: "account-a",
            metadata: { import_source: "chatgpt" },
          },
          { id: 2, name: "General", icon: "📁", user_id: "account-a" },
          { id: 3, name: "Loose Threads", icon: "📁", user_id: "account-a" },
        ],
      },
    });

    render(<ProjectsHarness />);

    // The harness renders the count and the names from the same list, but the
    // list is applied asynchronously. Wait for the count to settle before
    // asserting the names, or the names can still be the previous render.
    await waitFor(
      () => expect(screen.getByTestId("project-count")).toHaveTextContent("2"),
      { timeout: 3000 }
    );
    await waitFor(
      () =>
        expect(screen.getByTestId("project-names")).toHaveTextContent(
          "Quarterly Planning|General"
        ),
      { timeout: 3000 }
    );
    expect(screen.getByTestId("project-names")).not.toHaveTextContent("ChatGPT - Quarterly Planning");
    expect(screen.getByTestId("project-meta")).toHaveTextContent('"import_source":"chatgpt"');
  });

  it("keeps the canonical General project when an imported alias also cleans to General", async () => {
    (api.get as any).mockResolvedValueOnce({
      data: {
        projects: [
          {
            id: 1,
            name: "ChatGPT - General",
            icon: "📁",
            user_id: "account-a",
            metadata: { import_source: "chatgpt" },
          },
          { id: 2, name: "General", icon: "📁", user_id: "account-a" },
          { id: 3, name: "Loose Threads", icon: "📁", user_id: "account-a" },
          { id: 4, name: "Engineering", icon: "🧭", user_id: "account-a" },
        ],
      },
    });

    render(<ProjectsHarness />);

    await waitFor(() => expect(screen.getByTestId("project-count")).toHaveTextContent("2"));
    expect(screen.getByTestId("project-names")).toHaveTextContent("General|Engineering");
    expect(screen.getByTestId("project-names")).not.toHaveTextContent("ChatGPT - General");
    expect(screen.getByTestId("project-names")).not.toHaveTextContent("Loose Threads");
    await waitFor(() => expect(window.localStorage.getItem("cfy.generalProjectId")).toBe("2"));
    expect(window.localStorage.getItem("cfy.defaultProjectId")).toBe("2");
  });

  it("normalizes lifecycle fields and keeps renamed built-ins structurally identifiable", async () => {
    (api.get as any).mockResolvedValueOnce({
      data: [
        {
          id: 1,
          name: "Home",
          system_role: "general",
          archived_at: null,
          user_id: "account-a",
        },
        {
          id: 2,
          name: "Old work",
          system_role: null,
          archived_at: "2026-08-30T12:00:00Z",
          user_id: "account-a",
        },
      ],
    });

    render(<ProjectsHarness />);

    await waitFor(() => expect(screen.getByTestId("project-count")).toHaveTextContent("2"));
    expect(screen.getByTestId("project-meta")).toHaveTextContent('"systemRole":"general"');
    expect(screen.getByTestId("project-meta")).toHaveTextContent('"archivedAt":null');
    expect(screen.getByTestId("project-names")).toHaveTextContent("Home|Old work");
    await waitFor(() => expect(window.localStorage.getItem("cfy.generalProjectId")).toBe("1"));
  });

  it("hides Account A projects on session change and rejects its late response", async () => {
    let resolveAccountA!: (value: unknown) => void;
    let resolveAccountB!: (value: unknown) => void;
    (api.get as any)
      .mockImplementationOnce(() => new Promise((resolve) => { resolveAccountA = resolve; }))
      .mockImplementationOnce(() => new Promise((resolve) => { resolveAccountB = resolve; }));
    window.localStorage.setItem("cfy.projectsCache", JSON.stringify([
      { id: 7, name: "Private A Project", user_id: "account-a" },
    ]));

    const { rerender } = render(<ProjectsHarness />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(1));
    expect(screen.getByTestId("project-count")).toHaveTextContent("0");
    expect(screen.getByTestId("project-names")).not.toHaveTextContent("Private A Project");

    authTestState.auth = { ready: true, status: "authenticated", token: "account-b-session" };
    rerender(<ProjectsHarness />);
    expect(screen.getByTestId("project-count")).toHaveTextContent("0");
    expect(screen.getByTestId("account-id")).toHaveTextContent("none");
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));

    await act(async () => resolveAccountB({ data: [{ id: 9, name: "B General", user_id: "account-b" }] }));
    expect(await screen.findByTestId("project-names")).toHaveTextContent("B General");
    expect(screen.getByTestId("account-id")).toHaveTextContent("account-b");

    await act(async () => resolveAccountA({ data: [{ id: 7, name: "Private A Project", user_id: "account-a" }] }));
    expect(screen.getByTestId("project-names")).toHaveTextContent("B General");
    expect(screen.getByTestId("project-names")).not.toHaveTextContent("Private A Project");
    expect(window.localStorage.getItem("cfy.projectsCache")).toBeNull();
  });

  it("does not derive an account scope from inconsistent project owners", async () => {
    (api.get as any).mockResolvedValueOnce({
      data: [
        { id: 1, name: "A project", user_id: "account-a" },
        { id: 2, name: "B project", user_id: "account-b" },
      ],
    });

    render(<ProjectsHarness />);

    await waitFor(() => expect(screen.getByTestId("project-count")).toHaveTextContent("2"));
    expect(screen.getByTestId("account-id")).toHaveTextContent("none");
  });
});

describe("Project observation evidence", () => {
  const row = { id: 1, name: "A project", user_id: "account-a" };
  const get = vi.mocked(api.get);

  beforeEach(() => {
    get.mockReset().mockResolvedValue({ data: [row] });
    window.localStorage.clear();
    authTestState.auth = { ready: true, status: "authenticated", token: "account-a-session" };
  });

  it.each([
    { data: null }, { data: {} }, { data: { projects: "no" } },
    { data: { ok: false, projects: [] } }, { data: { error: "failed", projects: [] } },
    { data: { partial: true, projects: [] } }, { data: { complete: false, projects: [] } },
    { data: { has_more: true, projects: [] } }, { data: { stale: true, projects: [] } },
    { data: { projects: [], next_cursor: "more" } }, { status: 206, data: [] },
    { data: [], has_more: true }, { data: [], complete: false },
    { data: [{ ...row, archived_at: null, archivedAt: "2026-04-30T00:00:00Z" }] },
    { data: [{ ...row, project_id: "3" }] },
    { data: [row, null] }, { data: [row, { ...row, id: "01" }] },
    { data: [{ ...row, id: false }] }, { data: [{ ...row, id: 0 }] },
    { data: [{ ...row, id: "1.2" }] }, { data: [{ ...row, id: undefined }] },
    { data: [{ ...row, user_id: "" }] }, { data: [{ ...row, name: null }] },
    { data: [{ ...row, archived_at: true }] }, { data: [{ ...row, icon: {} }] },
  ])("rejects the entire malformed or incomplete result %#", async (response) => {
    get.mockResolvedValueOnce(response);
    const { result } = renderHook(() => useProjectsCache());
    await act(async () => {});
    expect(result.current).toMatchObject({
      projectList: [], loadedForCurrentAuth: false, accountId: null,
      projectsError: "invalid", projectsStale: false, lastSuccessfulAt: null,
    });
  });

  it("retains evidence through malformed and failed refreshes, then accepts empty", async () => {
    const { result } = renderHook(() => useProjectsCache());
    await waitFor(() => expect(result.current.loadedForCurrentAuth).toBe(true));
    const { projectList, lastSuccessfulAt } = result.current;
    expect(lastSuccessfulAt).toEqual(expect.any(Number));
    get.mockResolvedValueOnce({ data: [row, {}] });
    await act(() => result.current.refreshProjectsFromServer());
    expect(result.current).toMatchObject({
      accountId: "account-a", loadedForCurrentAuth: true, projectsError: "invalid",
      lastSuccessfulAt, projectsStale: true, projectList,
    });
    get.mockRejectedValueOnce(new Error("private transport detail"));
    await act(() => result.current.refreshProjectsFromServer());
    expect(result.current).toMatchObject({
      accountId: "account-a", loadedForCurrentAuth: true, projectsError: "unavailable",
      lastSuccessfulAt, projectsStale: true, projectList,
    });
    get.mockResolvedValueOnce({ status: 200, data: [] });
    await act(() => result.current.refreshProjectsFromServer());
    expect(result.current).toMatchObject({
      projectList: [], accountId: null, loadedForCurrentAuth: true,
      projectsStale: false, projectsError: null,
    });
    const observedEmpty = result.current.lastSuccessfulAt;
    expect(observedEmpty).toBeGreaterThanOrEqual(lastSuccessfulAt!);
    get.mockRejectedValueOnce(new Error("offline"));
    await act(() => result.current.refreshProjectsFromServer());
    expect(result.current).toMatchObject({
      projectList: [], projectsStale: true, projectsError: "unavailable",
      lastSuccessfulAt: observedEmpty,
    });
  });

  it("retains the prior observation on ambiguous or impossible lifecycle timestamps", async () => {
    const valid = { ...row, archived_at: null, updated_at: "2024-02-29T19:35:46.123456+01:00" };
    get.mockResolvedValueOnce({ data: [valid] });
    const { result } = renderHook(() => useProjectsCache());
    await waitFor(() => expect(result.current.loadedForCurrentAuth).toBe(true));
    const { projectList, lastSuccessfulAt } = result.current;
    for (const invalid of [
      { archived_at: "2026-02-30T00:00:00Z" },
      { archivedAt: "2026-01-01" },
      { archived_at: "2026-01-01T24:00:00Z" },
      { updated_at: "2026-01-01T12:00:00" },
      { updated_at: "2026-01-01T12:00:00.1234567Z" },
    ]) {
      get.mockResolvedValueOnce({ data: [{ ...row, ...invalid }] });
      await act(() => result.current.refreshProjectsFromServer());
      expect(result.current).toMatchObject({
        projectList, lastSuccessfulAt, projectsStale: true, projectsError: "invalid",
      });
    }
  });

  it("distinguishes a first failure from an empty list and recovers", async () => {
    get.mockRejectedValueOnce(new Error("offline"));
    const { result } = renderHook(() => useProjectsCache());
    await act(async () => {});
    expect(result.current).toMatchObject({
      loadedForCurrentAuth: false, projectsError: "unavailable",
      lastSuccessfulAt: null, projectsStale: false,
    });
    await act(() => result.current.refreshProjectsFromServer());
    expect(result.current).toMatchObject({
      loadedForCurrentAuth: true, projectsError: null, accountId: "account-a",
      projectsStale: false, lastSuccessfulAt: expect.any(Number),
    });
    act(() => result.current.setProjectList([]));
    expect(result.current.projectsStale).toBe(true);
  });

  it("rejects late errors, refreshes and local setters from a different session", async () => {
    const { result, rerender } = renderHook(() => useProjectsCache());
    await waitFor(() => expect(result.current.accountId).toBe("account-a"));
    const old = result.current;
    let fail!: (err: Error) => void;
    get.mockImplementationOnce(() => new Promise((_, reject) => { fail = reject; }));
    const pending = old.refreshProjectsFromServer();
    authTestState.auth = { ...authTestState.auth, token: "account-b-session" };
    get.mockResolvedValueOnce({ data: [{ ...row, user_id: "account-b", name: "B" }] });
    rerender();
    expect(result.current.lastSuccessfulAt).toBeNull();
    await act(async () => {
      fail(new Error("old request"));
      await pending;
      await old.refreshProjectsFromServer();
      old.setProjectList([row]);
    });
    expect(get).toHaveBeenCalledTimes(3);
    expect(result.current).toMatchObject({
      accountId: "account-b", projectsStale: false, projectsError: null,
      projectList: [expect.objectContaining({ name: "B" })],
    });
  });

  it("rejects overlapping older completions, including after disable", async () => {
    let complete!: (value: unknown) => void;
    get.mockImplementationOnce(() => new Promise(resolve => { complete = resolve; }));
    const { result, rerender } = renderHook((enabled) => useProjectsCache({ enabled }), {
      initialProps: true,
    });
    await act(() => result.current.refreshProjectsFromServer());
    await act(async () => complete({ data: [] }));
    expect(result.current.accountId).toBe("account-a");
    const old = result.current;
    rerender(false);
    await act(() => old.refreshProjectsFromServer());
    expect(get).toHaveBeenCalledTimes(2);
    expect(result.current).toMatchObject({
      projectList: [], accountId: null, loadedForCurrentAuth: false,
      projectsStale: false, projectsError: null, lastSuccessfulAt: null,
    });
  });

  it.each([401, 403])("does not retain rows when authorization fails (%i)", async status => {
    const { result } = renderHook(() => useProjectsCache());
    await waitFor(() => expect(result.current.accountId).toBe("account-a"));
    const prior = result.current;
    if (status === 401) get.mockRejectedValueOnce({ response: { status } });
    else get.mockResolvedValueOnce({ status, data: [] });
    await act(() => result.current.refreshProjectsFromServer());
    expect(result.current).toMatchObject({
      projectList: [], accountId: null, lastSuccessfulAt: null,
      projectsError: "unavailable", loadedForCurrentAuth: false,
    });
    act(() => prior.setProjectList(prior.projectList));
    expect(result.current.projectList).toEqual([]);
    get.mockRejectedValueOnce(new Error("offline"));
    await act(() => result.current.refreshProjectsFromServer());
    act(() => prior.setProjectList(prior.projectList));
    expect(result.current.projectList).toEqual([]);
    await act(() => result.current.refreshProjectsFromServer());
    expect(result.current.accountId).toBe("account-a");
    expect(result.current.projectList).toEqual(prior.projectList);
  });

  describe("bounded authorized recovery", () => {
    const old = { ...row, updated_at: "2026-01-01T09:00:00.123955Z" };
    const latest = { ...row, name: "Renamed", updated_at: "2026-01-01T09:00:00.123956Z" };
    let online: boolean, hidden: boolean;
    const advance = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

    beforeEach(() => {
      vi.useFakeTimers();
      get.mockResolvedValue({ data: [old] });
      online = true;
      hidden = false;
      vi.spyOn(navigator, "onLine", "get").mockImplementation(() => online);
      vi.spyOn(document, "visibilityState", "get").mockImplementation(() => hidden ? "hidden" : "visible");
    });

    afterEach(() => {
      vi.useRealTimers();
      vi.restoreAllMocks();
    });

    it("recovers on a tick without a hint, stops on disable, and cleans up", async () => {
      const { result, rerender, unmount } = renderHook(
        (enabled) => useProjectsCache({ enabled }), { initialProps: true }
      );
      await advance(4999);
      expect(get).toHaveBeenCalledTimes(1);
      get.mockResolvedValue({ data: [latest] });
      await advance(1);
      expect(result.current.projectList[0].name).toBe(latest.name);
      expect(get).toHaveBeenCalledTimes(2);
      rerender(false);
      await advance(11000);
      expect(get).toHaveBeenCalledTimes(2);
      rerender(true);
      await advance(1);
      expect(get).toHaveBeenCalledTimes(3);
      unmount();
      await advance(10000);
      window.dispatchEvent(new Event("online"));
      expect(get).toHaveBeenCalledTimes(3);
      expect(vi.getTimerCount()).toBe(0);
    });

    it("coalesces restored visibility and connectivity and ignores stale hints", async () => {
      hidden = true;
      const { result } = renderHook(() => useProjectsCache());
      await advance(10000);
      expect(get).not.toHaveBeenCalled();
      hidden = false;
      await act(async () => {
        document.dispatchEvent(new Event("visibilitychange"));
        document.dispatchEvent(new Event("visibilitychange"));
        window.dispatchEvent(new Event("online"));
      });
      const stamp = result.current.lastSuccessfulAt;
      expect(get).toHaveBeenCalledTimes(1);
      online = false;
      act(() => { window.dispatchEvent(new Event("offline")); });
      await advance(10000);
      expect(result.current).toMatchObject({ projectsStale: true, lastSuccessfulAt: stamp });
      expect(get).toHaveBeenCalledTimes(1);
      online = true;
      await act(async () => {
        for (const hint of ["online", "online", "offline", "online", "focus"]) {
          window.dispatchEvent(new Event(hint));
        }
      });
      expect(get).toHaveBeenCalledTimes(2);
      expect(result.current.projectsStale).toBe(false);
      hidden = true;
      act(() => { document.dispatchEvent(new Event("visibilitychange")); });
      await advance(10000);
      expect(get).toHaveBeenCalledTimes(2);
      hidden = false; // restored hint lost
      await advance(5000);
      expect(get).toHaveBeenCalledTimes(3);
    });

    it("keeps the five-second cadence after a restored read spans a scheduled tick", async () => {
      const { result } = renderHook(() => useProjectsCache());
      await advance(3000);
      online = false;
      act(() => { window.dispatchEvent(new Event("offline")); });
      await advance(200);
      let committed = false;
      get.mockImplementation(() => {
        const observed = committed ? latest : old;
        return new Promise(resolve => window.setTimeout(() => resolve({ data: [observed] }), 1900));
      });
      online = true;
      act(() => { window.dispatchEvent(new Event("online")); }); // t=3.2, starts R0
      await advance(100);
      committed = true; // t=3.3
      await advance(1800); // t=5.1, R0 still outstanding at the original t=5 tick
      expect(result.current.projectList[0].name).toBe(old.name);
      await advance(5000); // t=10.1, R1 is due after the second 1.9 s read
      expect(result.current.projectList[0].name).toBe(latest.name);
      expect(get).toHaveBeenCalledTimes(3);
    });

    it("never reports a missing, regressed or contradictory revision as fresh", async () => {
      get.mockResolvedValue({ data: [latest] });
      const { result } = renderHook(() => useProjectsCache());
      await advance(1);
      const stamp = result.current.lastSuccessfulAt;
      for (const invalid of [old, row, { ...old, updated_at: latest.updated_at },
        { ...old, updated_at: "2026-01-01T10:00:00.123956+01:00" }]) {
        get.mockResolvedValueOnce({ data: [invalid] });
        await advance(5000);
        expect(result.current).toMatchObject({
          projectList: [expect.objectContaining({ name: latest.name })],
          projectsStale: true, projectsError: "invalid", lastSuccessfulAt: stamp,
        });
      }
      get.mockResolvedValueOnce({ data: [] });
      await advance(5000);
      expect(result.current).toMatchObject({ projectsStale: false, projectList: [], projectsError: null });
    });

    it("expires a stalled read and rejects late success after denial", async () => {
      const { result } = renderHook(() => useProjectsCache());
      await advance(1);
      const stamp = result.current.lastSuccessfulAt;
      let release!: (response: unknown) => void;
      get.mockImplementationOnce(() => new Promise(resolve => { release = resolve; }));
      await advance(5000);
      const signal = get.mock.calls.at(-1)?.[1]?.signal;
      expect(signal?.aborted).toBe(false);
      await advance(4500);
      expect(signal?.aborted).toBe(true);
      expect(result.current).toMatchObject({ projectsStale: true, lastSuccessfulAt: stamp });
      get.mockRejectedValueOnce({ response: { status: 403 } });
      await advance(500);
      expect(result.current.projectList).toEqual([]);
      await act(async () => release({ data: [latest] }));
      expect(result.current.lastSuccessfulAt).toBeNull();
      await advance(5000);
      expect(result.current.projectList[0].name).toBe(old.name);
    });

    it("keeps a post-write read ahead of an older tick and clears timers on logout", async () => {
      const { result, rerender } = renderHook(() => useProjectsCache());
      await advance(1);
      let release!: (response: unknown) => void;
      get.mockImplementationOnce(() => new Promise(resolve => { release = resolve; }));
      await advance(5000);
      get.mockResolvedValueOnce({ data: [latest] });
      await act(() => result.current.refreshProjectsFromServer());
      await act(async () => release({ data: [] }));
      expect(result.current.projectList[0].name).toBe(latest.name);
      authTestState.auth = { ...authTestState.auth, ready: false };
      rerender();
      await advance(10000);
      expect(result.current.lastSuccessfulAt).toBeNull();
      expect(get).toHaveBeenCalledTimes(3);
    });
  });

  it("shows absence only for a successful current empty observation", async () => {
    window.localStorage.setItem("cfy.sidebarTab", "projects");
    get.mockResolvedValueOnce({ data: {} }).mockResolvedValueOnce({ data: [] });
    const { result } = renderHook(() => useProjectsCache());
    const sidebar = () => (
      <SidebarRoot threads={[]} activeId={null} onNewChat={vi.fn()} onSelect={vi.fn()}
        projectCache={result.current} />
    );
    await act(async () => {});
    const { rerender } = render(sidebar());
    expect(screen.getByRole("status")).toHaveTextContent("Projects unavailable");
    await act(() => result.current.refreshProjectsFromServer());
    rerender(sidebar());
    expect(screen.getByRole("status")).toHaveTextContent("No projects");
    get.mockRejectedValueOnce(new Error("offline"));
    await act(() => result.current.refreshProjectsFromServer());
    rerender(sidebar());
    expect(screen.getByRole("status")).toHaveTextContent("may be out of date");
    expect(screen.queryByText(/No projects/i)).toBeNull();
  });
});
