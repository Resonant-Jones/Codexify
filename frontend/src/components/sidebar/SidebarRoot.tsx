import * as React from "react";
import clsx from "clsx";
import { Search, X } from "lucide-react";
import { Input } from "@/components/ui/input";
import type { Project } from "@/types/common";
import type { Thread } from "@/types/ui";
import type { ConversationOriginSystem } from "@/contracts/conversationOrigin";
import ThreadList from "./ThreadList";
import ProjectList from "./ProjectList";
import ProjectFormModal from "./ProjectFormModal";
import useSidebarThreads, { type SidebarPersistenceConfig } from "./useSidebarThreads";
import useProjectsCache, {
  type UseProjectsCacheResult,
} from "./useProjectsCache";
import {
  cleanSidebarProjectTitle,
  resolveSidebarGeneralProjectId,
} from "./sidebarPresentation";
import { useLegacyThreads } from "@/contexts/LegacyThreadsContext";
import api from "@/lib/api";
import { getAuthState } from "@/lib/authState";

type ToastMessage = { kind: "success" | "error"; message: string };
type ActiveToast = ToastMessage & { id: number };
type SidebarTab = "threads" | "projects";
type ProjectCreatePayload = {
  name: string;
  icon: string;
  description: string;
};

type Props = {
  threads: Thread[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onNewChat: () => void;
  projectId?: string | null;
  projectName?: string | null;
  onProjectChange?: (id: string | null) => void;
  originSystem?: ConversationOriginSystem | null;
  onOriginSystemChange?: (originSystem: ConversationOriginSystem | null) => void;
  projects?: Project[];
  projectCache?: UseProjectsCacheResult;
  creatingThread?: boolean;
  hasMoreThreads?: boolean;
  loadingMoreThreads?: boolean;
  onLoadMoreThreads?: () => void | Promise<void>;
  onDeleteThread?: (threadId: string) => void | Promise<void>;
  onBeforeDeleteThread?: (
    threadId: string
  ) => string | null | Promise<string | null>;
  onCreateProject?: (data: { name: string; icon?: string; color?: string }) => Promise<Project | void> | Project | void;
  persistence?: SidebarPersistenceConfig & {
    tabStorageKey?: string;
  };
};

const LEGACY_TAB_STORAGE_KEY = "cfy.sidebarTab";

function colorStringToRgba(input: string, alpha: number, fallback: string): string {
  const value = (input || "").trim();
  const hex = value.match(/^#?([0-9a-f]{3}|[0-9a-f]{6})$/i);
  if (hex) {
    const raw = hex[1].length === 3
      ? hex[1].split("").map((c) => c + c).join("")
      : hex[1];
    const r = parseInt(raw.slice(0, 2), 16);
    const g = parseInt(raw.slice(2, 4), 16);
    const b = parseInt(raw.slice(4, 6), 16);
    if ([r, g, b].every((n) => Number.isFinite(n))) {
      return `rgba(${r}, ${g}, ${b}, ${alpha})`;
    }
  }
  const rgb = value.match(/^rgba?\((\d+),\s*(\d+),\s*(\d+)/i);
  if (rgb) {
    const [, r, g, b] = rgb;
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }
  return fallback;
}

function getComputedStyleVar(name: string, fallback = ""): string {
  try {
    const win: any = (typeof window !== "undefined") ? window : null;
    const doc: any = (typeof document !== "undefined") ? document : null;
    if (!win || !doc) return fallback;
    const el = doc.documentElement as Element | null;
    if (!el || typeof win.getComputedStyle !== "function") return fallback;
    const val = win.getComputedStyle(el).getPropertyValue(name);
    return (val && typeof val === "string" ? val.trim() : "") || fallback;
  } catch {
    return fallback;
  }
}

async function deleteProjectApi(projectId: string | number) {
  const paths = [`/api/projects/${projectId}`, `/projects/${projectId}`];
  let lastErr: any = null;
  for (const path of paths) {
    try {
      return await api.delete(path);
    } catch (err: any) {
      if (err?.response?.status === 404) {
        lastErr = err;
        continue;
      }
      throw err;
    }
  }
  throw lastErr || new Error("Project delete route unavailable");
}

type ObservedProject = Project & { updated_at?: string; user_id?: string };
type ProjectChange = { name: string } | { archived: boolean };

function projectUpdateError(err: any, fallback: string): string {
  const data = err?.response?.data;
  const values = [data?.message, data?.detail?.message, data?.detail, err?.message];
  return values.find(value => typeof value === "string" && value.trim()) ?? fallback;
}

function hasRevision(value: unknown): value is string {
  return typeof value === "string"
    && /^\d{4}-\d{2}-\d{2}T\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)$/.test(value)
    && Number.isFinite(Date.parse(value));
}

function isLaterRevision(observed: string, base: string): boolean {
  const delta = Date.parse(observed) - Date.parse(base);
  if (delta !== 0) return delta > 0;
  // JS truncates the last three digits of PostgreSQL microsecond timestamps.
  const fraction = (value: string) => (value.match(/\.(\d+)/)?.[1] ?? "").padEnd(6, "0");
  return fraction(observed) > fraction(base);
}

async function patchProjectApi(
  project: ObservedProject | undefined,
  change: ProjectChange,
  session: ReturnType<typeof getAuthState>
) {
  const base = project?.updated_at;
  if (!project?.user_id || !hasRevision(base) || session !== getAuthState()) {
    throw new Error("Refresh the project and review it before editing.");
  }

  async function readCurrent() {
    const { data } = await api.get("/api/projects");
    const matches = Array.isArray(data)
      ? data.filter(row => String(row?.id) === String(project?.id))
      : [];
    const row = matches[0];
    if (getAuthState() !== session || matches.length !== 1
      || row.user_id !== project?.user_id || !hasRevision(row.updated_at)) {
      throw new Error("Cannot confirm the current project. Refresh before editing.");
    }
    return row;
  }

  // Reconcile any prior uncertainty without rebasing the human's chosen revision.
  const current = await readCurrent();
  if (current.updated_at !== base) {
    throw new Error("Project changed. Reopen it to review the latest version.");
  }
  try {
    // Send the original timestamp, preserving all six fractional digits.
    const response = await api.patch(`/api/projects/${project.id}`, {
      ...change,
      expected_updated_at: base,
    });
    if (response.data?.ok === true && getAuthState() === session) return;
  } catch (err: any) {
    const status = err?.response?.status;
    if (status >= 400 && status < 500 && status !== 408) throw err;
  }

  // Response loss is not a retry instruction. Confirm the state, not authorship.
  if (session === getAuthState()) {
    const row = await readCurrent().catch(() => null);
    if (row && isLaterRevision(row.updated_at, base)) {
      if ("name" in change && row.name === change.name) return;
      if ("archived" in change && (change.archived
        ? hasRevision(row.archived_at) : row.archived_at === null)) return;
    }
  }
  throw new Error("Could not confirm the project update. Refresh before retrying.");
}

async function createProjectApi(payload: ProjectCreatePayload) {
  const paths = ["/api/projects", "/projects"];
  let lastErr: any = null;
  for (const path of paths) {
    try {
      return await api.post(path, payload);
    } catch (err: any) {
      if (err?.response?.status === 404) {
        lastErr = err;
        continue;
      }
      throw err;
    }
  }
  throw lastErr || new Error("Project create route unavailable");
}

const SIDEBAR_RAIL = "px-3";
const PROJECT_KB_NOTICE_DISMISSED_KEY = "cfy.sidebar.projectKnowledgeBaseNoticeDismissed";

export default function SidebarRoot({
  threads,
  activeId,
  onSelect,
  onNewChat,
  projectId = null,
  projectName = null,
  onProjectChange,
  originSystem = null,
  onOriginSystemChange,
  projectCache,
  creatingThread,
  hasMoreThreads = false,
  loadingMoreThreads = false,
  onLoadMoreThreads,
  onDeleteThread,
  onBeforeDeleteThread,
  onCreateProject,
  persistence,
}: Props) {
  const tabStorageKey = persistence?.tabStorageKey ?? LEGACY_TAB_STORAGE_KEY;
  const [tab, setTab] = React.useState<SidebarTab>(() =>
    (typeof window === "undefined" ? "threads" : ((localStorage.getItem(tabStorageKey) as any) || "threads"))
  );
  const scrollRef = React.useRef<HTMLDivElement>(null);
  const mountedScrollKey = React.useRef<string | null>(null);
  const scrollPositions = React.useRef(new Map<string, number>());
  const [q, setQ] = React.useState("");
  const { enabled: legacyEnabled, open: openLegacy } = useLegacyThreads();
  const [toast, setToast] = React.useState<ActiveToast | null>(null);
  const [showProjectModal, setShowProjectModal] = React.useState(false);
  const [projectToRename, setProjectToRename] = React.useState<Project | null>(null);
  const renameSession = React.useRef(getAuthState());
  const [savingProject, setSavingProject] = React.useState(false);
  const [projectModalError, setProjectModalError] = React.useState<string | null>(null);
  const [showProjectKnowledgeBaseNotice, setShowProjectKnowledgeBaseNotice] = React.useState(() => {
    if (typeof window === "undefined") return false;
    try {
      return localStorage.getItem(PROJECT_KB_NOTICE_DISMISSED_KEY) !== "true";
    } catch {
      return true;
    }
  });

  const ownedProjectCache = useProjectsCache({
    threadsForLooseCount: threads,
    enabled: !projectCache,
  });
  const {
    projectList,
    setProjectList,
    refreshProjectsFromServer,
    loadedForCurrentAuth,
    projectsError,
    projectsStale,
  } = projectCache ?? ownedProjectCache;

  // A refreshed revision never rebases a draft. Losing the row or the session
  // immediately hides the editor and discards it before access can return.
  const renameVisible = projectToRename !== null
    && renameSession.current === getAuthState()
    && projectList.some(project => String(project.id) === String(projectToRename.id));
  React.useEffect(() => {
    if (projectToRename && !renameVisible) {
      setProjectToRename(null);
      setProjectModalError(null);
    }
  }, [projectToRename, renameVisible]);

  const {
    displayThreads,
    scopeLabel: hookScopeLabel,
    currentProjectId,
    setScope,
    originSystem: selectedOriginSystem,
    setOriginSystem,
    originOptions,
    renameThread,
    toggleArchiveThread,
    deleteThread,
  } = useSidebarThreads({
    initialThreads: threads,
    projectId,
    onProjectChange,
    originSystem,
    onOriginSystemChange,
    projects: projectList,
    persistence,
  });

  const scrollKey = tab === "projects"
    ? "projects"
    : JSON.stringify([currentProjectId, selectedOriginSystem]);

  const selectTab = React.useCallback((nextTab: SidebarTab) => {
    const list = scrollRef.current;
    const key = mountedScrollKey.current;
    if (list && key !== null) {
      scrollPositions.current.set(key, list.scrollTop);
    }
    setTab(nextTab);
  }, []);

  React.useLayoutEffect(() => {
    mountedScrollKey.current = scrollKey;
    const list = scrollRef.current;
    if (list) list.scrollTop = scrollPositions.current.get(scrollKey) ?? 0;
  }, [scrollKey]);

  const scopeLabel = React.useMemo(() => {
    if (selectedOriginSystem) return hookScopeLabel;
    if (currentProjectId === null) return "General";
    if (currentProjectId) {
      const proj = projectList.find((p) => String(p.id) === String(currentProjectId));
      return proj
        ? cleanSidebarProjectTitle(proj)
        : projectName?.trim() || hookScopeLabel;
    }
    return hookScopeLabel;
  }, [
    currentProjectId,
    hookScopeLabel,
    projectList,
    projectName,
    selectedOriginSystem,
  ]);

  React.useEffect(() => {
    if (!projectList.length) return;
    const defaultProjectId = resolveSidebarGeneralProjectId(projectList);
    if (currentProjectId === null) {
      if (defaultProjectId) {
        setScope(defaultProjectId);
      }
      return;
    }
    const currentProject = projectList.find(
      (project) => String(project.id) === String(currentProjectId)
    );
    if (currentProject?.archivedAt) {
      setScope(defaultProjectId);
      return;
    }
    if (currentProject) return;
    // A controlled Documents sidebar can be scoped to the active thread's
    // project before the project cache has hydrated that project. Preserve
    // that scope until the cache catches up instead of falling back to
    // General and widening the document query.
    if (activeId && projectId) return;
    setScope(defaultProjectId);
  }, [activeId, currentProjectId, projectId, projectList, setScope]);

  const columnClass = clsx("w-full min-w-0", SIDEBAR_RAIL);

  const accentColor = React.useMemo(() => getComputedStyleVar("--accent", "#6B7280"), []);
  const successBg = React.useMemo(
    () => colorStringToRgba(accentColor, 0.16, "rgba(107,114,128,0.16)"),
    [accentColor]
  );
  const successBorder = React.useMemo(
    () => colorStringToRgba(accentColor, 0.45, "rgba(107,114,128,0.45)"),
    [accentColor]
  );
  const errorColor = "#f87171";
  const errorBg = React.useMemo(
    () => colorStringToRgba(errorColor, 0.16, "rgba(248,113,113,0.16)"),
    []
  );
  const errorBorder = React.useMemo(
    () => colorStringToRgba(errorColor, 0.45, "rgba(248,113,113,0.45)"),
    []
  );

  React.useEffect(() => {
    function onToast(event: Event) {
      const detail = (event as CustomEvent<ToastMessage>).detail;
      if (!detail || !detail.message) return;
      setToast({ ...detail, id: Date.now() });
    }
    window.addEventListener("cfy:toast", onToast as EventListener);
    return () => window.removeEventListener("cfy:toast", onToast as EventListener);
  }, []);

  React.useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 2400);
    return () => window.clearTimeout(timer);
  }, [toast]);

  React.useEffect(() => {
    try {
      localStorage.setItem(tabStorageKey, tab);
    } catch {
      /* ignore */
    }
  }, [tab, tabStorageKey]);

  const filteredThreads = React.useMemo(() => {
    if (!q) return displayThreads;
    const s = q.toLowerCase();
    return displayThreads.filter(
      (t) => t.title.toLowerCase().includes(s) || (t.lastMessage ?? "").toLowerCase().includes(s)
    );
  }, [displayThreads, q]);

  const handleDelete = React.useCallback(
    async (id: string) => {
      const blockedMessage = await onBeforeDeleteThread?.(id);
      if (blockedMessage) {
        try {
          window.dispatchEvent(
            new CustomEvent("cfy:toast", {
              detail: { kind: "error", message: blockedMessage },
            })
          );
        } catch {
          /* ignore */
        }
        return;
      }
      await deleteThread(id);
      try {
        await onDeleteThread?.(id);
      } catch {
        /* ignore */
      }
    },
    [deleteThread, onBeforeDeleteThread, onDeleteThread]
  );

  const handleArchiveToggle = React.useCallback(
    async (id: string, archived: boolean) => {
      await toggleArchiveThread(id, archived);
      if (archived) {
        try {
          onDeleteThread?.(id);
        } catch {
          /* ignore */
        }
      }
    },
    [onDeleteThread, toggleArchiveThread]
  );

  const handleCreateProject = React.useCallback(
    async (data: { name: string; icon?: string; color?: string }) => {
      const name = data.name.trim();
      if (!name) {
        setProjectModalError("Project name is required.");
        return;
      }
      setSavingProject(true);
      setProjectModalError(null);
      try {
        let created: Project | void | undefined;
        if (onCreateProject) {
          created = await onCreateProject(data);
        } else {
          const icon = data.icon?.trim() || "📁";
          const resp = await createProjectApi({
            name,
            icon,
            description: "",
          });
          const payload = resp?.data ?? {};
          const createdId = payload?.id ?? payload?.project_id;
          if (createdId) {
            created = { id: String(createdId), name, icon };
          }
        }
        const newProj: Project =
          created && (created as any).id
            ? { id: String((created as any).id), name: (created as any).name ?? name, icon: (created as any).icon ?? data.icon }
            : { id: `local-${Date.now()}`, name, icon: data.icon?.trim() || "📁" };

        setProjectList((prev) => {
          const exists = prev.some((p) => p.id === newProj.id || p.name === newProj.name);
          return exists ? prev : [newProj, ...prev];
        });

        selectTab("projects");
        setQ("");
        setScope(String(newProj.id));
        setShowProjectModal(false);
        await refreshProjectsFromServer();
        setTimeout(() => { void refreshProjectsFromServer(); }, 600);
      } catch (err: any) {
        const message =
          err?.response?.data?.message
          || err?.response?.data?.detail
          || err?.message
          || "Failed to create project.";
        setProjectModalError(message);
      } finally {
        setSavingProject(false);
      }
    },
    [onCreateProject, refreshProjectsFromServer, selectTab, setScope, setProjectList]
  );

  const handleDeleteProject = React.useCallback(
    async (projectId: string) => {
      const normalizedId = String(projectId ?? "").trim();
      if (!normalizedId) return;
      const existing = projectList.find(
        (project) => String(project.id) === normalizedId
      );
      if (!existing) return;

      const remaining = projectList.filter(
        (project) => String(project.id) !== normalizedId
      );
      const deletingSelectedProject =
        currentProjectId != null &&
        String(currentProjectId) === normalizedId;
      const fallbackProjectId = deletingSelectedProject
        ? resolveSidebarGeneralProjectId(remaining) ?? (remaining[0]?.id != null ? String(remaining[0].id) : null)
        : null;
      try {
        await deleteProjectApi(normalizedId);
        setProjectList((prev) =>
          prev.filter((project) => String(project.id) !== normalizedId)
        );
        if (deletingSelectedProject) {
          setScope(fallbackProjectId);
        }
        try {
          window.dispatchEvent(
            new CustomEvent("cfy:toast", {
              detail: {
                kind: "success",
                message: `Project "${cleanSidebarProjectTitle(existing)}" deleted`,
              },
            })
          );
        } catch {
          /* ignore */
        }
        await refreshProjectsFromServer();
      } catch (err: any) {
        const status = err?.response?.status;
        const message =
          err?.response?.data?.message
          || err?.response?.data?.detail
          || err?.message
          || `Delete failed${status ? ` (${status})` : ""}. Please try again.`;
        try {
          window.dispatchEvent(
            new CustomEvent("cfy:toast", {
              detail: { kind: "error", message },
            })
          );
        } catch {
          /* ignore */
        }
      }
    },
    [currentProjectId, projectList, refreshProjectsFromServer, setProjectList, setScope]
  );

  const handleRenameProject = React.useCallback(
    async (name: string) => {
      const session = renameSession.current;
      setSavingProject(true);
      setProjectModalError(null);
      try {
        await patchProjectApi(projectToRename ?? undefined, { name }, session);
        if (getAuthState() === session) await refreshProjectsFromServer();
        setProjectToRename(null);
      } catch (err) {
        if (getAuthState() !== session) {
          setProjectToRename(null);
          return;
        }
        void refreshProjectsFromServer();
        setProjectModalError(projectUpdateError(err, "Project rename failed."));
      } finally {
        setSavingProject(false);
      }
    },
    [projectToRename, refreshProjectsFromServer]
  );

  const setProjectArchived = React.useCallback(
    async (projectId: string, archived: boolean) => {
      const project = projectList.find(item => String(item.id) === projectId);
      const session = getAuthState();
      try {
        await patchProjectApi(project, { archived }, session);
        // The existing selection effect evaluates the latest scope after refresh.
        if (getAuthState() === session) await refreshProjectsFromServer();
      } catch (err) {
        if (getAuthState() !== session) return;
        void refreshProjectsFromServer();
        const message = projectUpdateError(err, `Project ${archived ? "archive" : "restore"} failed.`);
        window.dispatchEvent(new CustomEvent("cfy:toast", {
          detail: { kind: "error", message },
        }));
      }
    },
    [projectList, refreshProjectsFromServer]
  );

  return (
    <div
      className={clsx(
        "flex min-h-0 min-w-0 h-full flex-col gap-3 transition-[width] duration-300",
        "items-stretch"
      )}
      style={{ color: "var(--text)" }}
    >
      {toast && (
        <div
          key={toast.id}
          className="mx-[5px] mt-1 flex items-center gap-2 rounded-xl border px-3 py-2 text-sm shadow-sm backdrop-blur-sm transition-opacity"
          style={{
            background: toast.kind === "success" ? successBg : errorBg,
            borderColor: toast.kind === "success" ? successBorder : errorBorder,
            color: toast.kind === "success" ? accentColor : errorColor,
          }}
        >
          <span className="flex-1 truncate" style={{ color: toast.kind === "success" ? accentColor : errorColor }}>
            {toast.message}
          </span>
        </div>
      )}

      <div
        className="flex flex-col min-h-0 min-w-0 flex-1 gap-3 rounded-[var(--card-radius)]"
        style={{
          background: "var(--panel-sheet, #1f1f1f)",
          border: "1px solid transparent",
          color: "inherit",
          overflow: "hidden",
        }}
      >
        <div className={clsx("flex items-center gap-[14px] w-full", SIDEBAR_RAIL)}>
          <div className="flex-1 flex justify-center mt-[3px]">
            <div className="glass-pill" role="tablist" aria-label="Sidebar tabs">
              <button
                role="tab"
                className="pill-tab text-xs"
                data-testid="sidebar-threads-tab"
                data-state={tab === "threads" ? "active" : undefined}
                onClick={() => selectTab("threads")}
                onKeyDown={(e) => {
                  if (e.key === "ArrowRight" || e.key === "ArrowDown") selectTab("projects");
                }}
              >
                Threads
              </button>
              <button
                role="tab"
                className="pill-tab text-xs"
                data-testid="sidebar-projects-tab"
                data-state={tab === "projects" ? "active" : undefined}
                onClick={() => selectTab("projects")}
                onKeyDown={(e) => {
                  if (e.key === "ArrowLeft" || e.key === "ArrowUp") selectTab("threads");
                }}
              >
                Projects
              </button>
            </div>
            {legacyEnabled && (
              <button
                type="button"
                className="pill-tab text-xs ml-2"
                onClick={openLegacy}
                title="Browse legacy conversation trees"
              >
                Legacy
              </button>
            )}
          </div>
        </div>

        <div className={clsx(columnClass, tab === "projects" && "mb-[5px]")}>
          <div
            className="flex items-center gap-[calc(var(--radius-micro)/2)] rounded-[var(--tile-radius)] border bg-[var(--chip-bg)] px-[var(--radius-micro)] focus-within:ring-2 focus-within:ring-[var(--accent)]"
            style={{ borderColor: "var(--panel-border)" }}
          >
            <div
              data-testid="sidebar-search-icon"
              className="flex shrink-0 items-center justify-center text-[color:var(--muted)]"
              aria-hidden="true"
            >
              <Search size={16} strokeWidth={2} />
            </div>
            <Input
              data-testid="sidebar-search-input"
              className="h-[calc(var(--radius-micro)*3)] min-w-0 flex-1 border-0 bg-transparent px-0 py-0 shadow-none focus:ring-0 focus:outline-none"
              placeholder={tab === "projects" ? "Search projects…" : "Search threads…"}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              style={{ color: "var(--text)" }}
            />
          </div>
        </div>

        {tab === "projects" ? (
          <div className="flex min-h-0 flex-1 flex-col gap-3">
            {showProjectKnowledgeBaseNotice ? (
              <div
                className="shrink-0 space-y-[var(--radius-micro)] rounded-[var(--tile-radius)] border border-[var(--panel-border)] bg-[var(--chip-bg)] p-[var(--card-pad)]"
                data-testid="project-knowledge-base-entry"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="text-sm font-semibold" style={{ color: "var(--text)" }}>
                      Project Knowledge Base
                    </div>
                    <p className="text-xs leading-relaxed" style={{ color: "var(--muted)" }}>
                      Project Documents and the Project Knowledge Base live in
                      the Projects rail on the left.
                    </p>
                  </div>
                  <button
                    type="button"
                    className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border"
                    style={{
                      borderColor: "var(--panel-border)",
                      color: "var(--muted)",
                    }}
                    aria-label="Dismiss Project Knowledge Base notice"
                    title="Dismiss"
                    onClick={() => {
                      setShowProjectKnowledgeBaseNotice(false);
                      try {
                        localStorage.setItem(PROJECT_KB_NOTICE_DISMISSED_KEY, "true");
                      } catch {
                        /* ignore */
                      }
                    }}
                  >
                    <X size={12} strokeWidth={2.5} aria-hidden="true" />
                  </button>
                </div>
                <p className="text-xs leading-relaxed" style={{ color: "var(--muted)" }}>
                  System Docs stay in Settings &gt; Data.
                </p>
              </div>
            ) : null}
            {projectsStale || projectsError || (loadedForCurrentAuth && !projectList.length) ? (
              <p role="status" className="text-xs" style={{ color: "var(--muted)" }}>
                {projectsStale
                  ? "Projects may be out of date."
                  : projectsError ? "Projects unavailable." : "No projects."}
              </p>
            ) : null}
            <ProjectList
              scrollRef={scrollRef}
              projects={projectList}
              search={q}
              currentId={currentProjectId}
              onPick={(id) => { selectTab("threads"); setScope(id); }}
              onRequestRename={(project) => {
                setProjectModalError(null);
                renameSession.current = getAuthState();
                setProjectToRename(project);
              }}
              onArchiveProject={(id) => setProjectArchived(id, true)}
              onRestoreProject={(id) => setProjectArchived(id, false)}
              onDeleteProject={handleDeleteProject}
              onOpenNewProject={() => {
                setProjectModalError(null);
                setShowProjectModal(true);
              }}
              className={clsx("flex-1 min-h-0 mt-[5px]", columnClass)}
            />
          </div>
        ) : (
          <ThreadList
            scrollRef={scrollRef}
            threads={filteredThreads}
            activeId={activeId}
            scopeLabel={scopeLabel}
            projectScope={{ projects: projectList, currentId: currentProjectId, onPick: setScope }}
            originSystem={selectedOriginSystem}
            originOptions={originOptions}
            onOriginSystemChange={setOriginSystem}
            onSelect={onSelect}
            onNewChat={onNewChat}
            creatingThread={creatingThread}
            hasMore={hasMoreThreads}
            isLoadingMore={loadingMoreThreads}
            onLoadMore={onLoadMoreThreads}
            onRename={renameThread}
            onArchiveToggle={handleArchiveToggle}
            onDelete={handleDelete}
            className="flex-1 min-h-0"
          />
        )}
      </div>

      <ProjectFormModal
        open={showProjectModal || renameVisible}
        initialName={renameVisible ? projectToRename?.name : undefined}
        onClose={() => {
          if (savingProject) return;
          setShowProjectModal(false);
          setProjectToRename(null);
          setProjectModalError(null);
        }}
        onSubmit={
          projectToRename
            ? ({ name }) => handleRenameProject(name)
            : handleCreateProject
        }
        isSaving={savingProject}
        error={projectModalError}
      />
    </div>
  );
}
