/**
 * useProjectsCache - maintains a stable project list cache and loose-thread count.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import api from "@/lib/api";
import { checkAuthGate, getAuthState, useAuthState } from "@/lib/authState";
import type { Project } from "@/types/common";
import type { Thread } from "@/types/ui";
import {
  collapseSidebarGeneralProjectAliases,
  resolveSidebarGeneralProjectId,
  normalizeSidebarProject,
} from "./sidebarPresentation";

type UseProjectsCacheOptions = {
  threadsForLooseCount?: Thread[];
  enabled?: boolean;
};

export type UseProjectsCacheResult = {
  projectList: Project[];
  setProjectList: React.Dispatch<React.SetStateAction<Project[]>>;
  refreshProjectsFromServer: () => Promise<void>;
  looseCount: number;
  accountId: string | null;
  loadedForCurrentAuth: boolean;
  projectsStale: boolean;
  projectsError: "invalid" | "unavailable" | null;
  lastSuccessfulAt: number | null;
};

const REFRESH_INTERVAL_MS = 5000;
const BACKGROUND_READ_TIMEOUT_MS = 3500;
const STORAGE_KEY = "cfy.projectsCache";
const EMPTY_PROJECT_LIST: Project[] = [];

type ProjectSnapshot = {
  sessionScope: string;
  projectList: Project[];
  accountId: string | null;
  lastSuccessfulAt: number | null;
  error: UseProjectsCacheResult["projectsError"];
  stale: boolean;
};

function emptySnapshot(sessionScope: string): ProjectSnapshot {
  return {
    sessionScope, projectList: [], accountId: null,
    lastSuccessfulAt: null, error: null, stale: false,
  };
}

function authSessionScope(auth: ReturnType<typeof getAuthState>): string {
  return auth.status === "authenticated"
    ? `authenticated:${auth.token ?? "local"}`
    : auth.status;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function isProjectTimestamp(value: unknown): boolean {
  if (typeof value !== "string"
    || !/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/.test(value)
    || !Number.isFinite(Date.parse(value))) return false;
  // Date.parse silently carries an impossible day into the next month.
  const day = value.slice(0, 10);
  return !day.startsWith("0000") && new Date(day).toISOString().slice(0, 10) === day;
}

// Date.parse drops microseconds. Compare the remaining digits at equal UTC milliseconds.
function conflictsWithSnapshot(previous: Project[], next: Project[]): boolean {
  const known = new Map(previous.map(project => [String(project.id), project]));
  const revision = (project: Project) => (project as Project & { updated_at?: string }).updated_at;
  const fraction = (value: string) => (value.match(/\.(\d+)/)?.[1] ?? "").padEnd(6, "0");
  return next.some(project => {
    const before = known.get(String(project.id));
    if (!before) return false;
    const base = revision(before);
    if (!base || !isProjectTimestamp(base)) return false;
    const observed = revision(project);
    if (!observed) return true;
    const delta = Date.parse(observed) - Date.parse(base);
    if (delta !== 0) return delta < 0;
    const left = fraction(observed);
    const right = fraction(base);
    return left < right || (left === right && project.name !== before.name);
  });
}

// 03A returns a bare list. Only the known complete legacy envelope is equivalent.
function normalizeProjectsResponse(response: unknown) {
  let payload = response;
  if (isRecord(response) && "data" in response) {
    if (("status" in response && response.status !== 200)
      || ("ok" in response && response.ok !== true) || response.error
      || response.partial || response.stale || response.truncated
      || response.has_more || response.next_cursor || response.complete === false) return null;
    payload = response.data;
  }
  if (isRecord(payload) && Object.keys(payload).every(key => key === "projects" || key === "ok")
    && (!("ok" in payload) || payload.ok === true)) payload = payload.projects;
  if (!Array.isArray(payload)) return null;

  const ids = new Set<number>();
  const owners = new Set<string>();
  const projects: Project[] = [];
  for (const row of payload) {
    if (!isRecord(row)) return null;
    const id = "id" in row ? row.id : row.project_id;
    const numericId = typeof id === "string" && /^\d+$/.test(id) ? Number(id) : id;
    const name = "name" in row ? row.name : row.project_name;
    if (("project_id" in row && "id" in row && String(row.project_id) !== String(row.id))
      || ("project_name" in row && "name" in row && row.project_name !== row.name)
      || ("system_role" in row && "systemRole" in row && row.system_role !== row.systemRole)
      || ("archived_at" in row && "archivedAt" in row && row.archived_at !== row.archivedAt)
      || typeof numericId !== "number" || !Number.isSafeInteger(numericId)
      || numericId <= 0 || ids.has(numericId)
      || typeof name !== "string"
      || typeof row.user_id !== "string" || !row.user_id.trim()
      || (row.icon != null && typeof row.icon !== "string")
      || (row.color != null && typeof row.color !== "string")
      || (row.description != null && typeof row.description !== "string")) return null;
    for (const role of [row.system_role, row.systemRole]) {
      if (role != null && role !== "general" && role !== "imports") return null;
    }
    for (const date of [row.archived_at, row.archivedAt, row.updated_at]) {
      if (date != null && !isProjectTimestamp(date)) return null;
    }
    ids.add(numericId);
    owners.add(row.user_id.trim());
    projects.push(normalizeSidebarProject({
      ...row, id: String(numericId), name, icon: row.icon ?? "📁",
    }));
  }
  return {
    projectList: collapseSidebarGeneralProjectAliases(projects),
    accountId: owners.size === 1 ? [...owners][0] : null,
  };
}

/**
 * Compare two project records by visible fields to avoid no-op updates.
 */
function sameProject(a: Project, b: Project): boolean {
  const aRest = { ...a } as Record<string, unknown>;
  const bRest = { ...b } as Record<string, unknown>;
  delete aRest.id;
  delete aRest.name;
  delete aRest.icon;
  delete aRest.color;
  delete bRest.id;
  delete bRest.name;
  delete bRest.icon;
  delete bRest.color;
  return String(a.id) === String(b.id)
    && (a.name ?? "") === (b.name ?? "")
    && (a.icon ?? "") === (b.icon ?? "")
    && (a.color ?? "") === (b.color ?? "")
    && JSON.stringify(aRest) === JSON.stringify(bRest);
}

/**
 * Check if two project lists are effectively identical for UI rendering.
 */
function equalProjectLists(a: Project[], b: Project[]): boolean {
  if (a === b) return true;
  if (!Array.isArray(a) || !Array.isArray(b)) return false;
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) {
    if (!sameProject(a[i], b[i])) return false;
  }
  return true;
}

export function useProjectsCache({
  threadsForLooseCount = [],
  enabled = true,
}: UseProjectsCacheOptions = {}): UseProjectsCacheResult {
  const auth = useAuthState();
  const sessionScope = authSessionScope(auth);
  const requestGenerationRef = useRef(0);
  const canLoadProjects = enabled && checkAuthGate(auth, "projects list load");
  const [snapshot, setSnapshot] = useState(() => emptySnapshot(sessionScope));
  const snapshotIsCurrent = canLoadProjects && snapshot.sessionScope === sessionScope;
  const projectList = snapshotIsCurrent ? snapshot.projectList : EMPTY_PROJECT_LIST;
  const accountId = snapshotIsCurrent ? snapshot.accountId : null;
  const lastSuccessfulAt = snapshotIsCurrent ? snapshot.lastSuccessfulAt : null;
  const loadedForCurrentAuth = lastSuccessfulAt !== null;

  // A saved callback must not supersede a newer session's in-flight request.
  const activeSession = useRef<object | null>(null);
  const session = useMemo(() => ({ sessionScope, canLoadProjects }), [sessionScope, canLoadProjects]);
  const isCurrent = useCallback(() => activeSession.current === session
    && sessionScope === authSessionScope(getAuthState())
    && checkAuthGate(getAuthState(), "projects list load"), [session, sessionScope]);

  useEffect(() => {
    try {
      if (typeof window !== "undefined") window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* ignore unavailable storage */
    }
  }, []);

  useEffect(() => {
    if (!enabled || !loadedForCurrentAuth) return;
    const defaultProjectId = resolveSidebarGeneralProjectId(projectList);
    if (!defaultProjectId) return;
    try {
      if (typeof window === "undefined") return;
      window.localStorage.setItem("cfy.generalProjectId", defaultProjectId);
      window.localStorage.setItem("cfy.defaultProjectId", defaultProjectId);
    } catch {
      /* ignore */
    }
  }, [enabled, loadedForCurrentAuth, projectList]);

  const setProjectList = useCallback<React.Dispatch<React.SetStateAction<Project[]>>>(
    (nextValue) => {
      if (!isCurrent()) return;
      setSnapshot((current) => {
        // A delayed mutation callback cannot repopulate a denied snapshot.
        if (current.sessionScope !== sessionScope || current.lastSuccessfulAt === null) return current;
        const nextList = typeof nextValue === "function"
          ? nextValue(current.projectList)
          : nextValue;
        return equalProjectLists(current.projectList, nextList)
          ? current
          : { ...current, projectList: nextList, stale: true };
      });
    },
    [isCurrent, sessionScope]
  );

  const readProjects = useCallback(async (signal?: AbortSignal) => {
    if (!isCurrent()) return;
    const generation = ++requestGenerationRef.current;
    const stillCurrent = () => !signal?.aborted && generation === requestGenerationRef.current && isCurrent();
    const failed = (error: "invalid" | "unavailable", denied = false) => {
      if (!stillCurrent()) return;
      setSnapshot((previous) => {
        const current = denied || previous.sessionScope !== sessionScope
          ? emptySnapshot(sessionScope) : previous;
        return { ...current, error, stale: current.stale || current.lastSuccessfulAt !== null };
      });
    };
    try {
      const response = signal
        ? await api.get("/api/projects", { signal })
        : await api.get("/api/projects");
      if (!stillCurrent()) return;
      if (response?.status === 401 || response?.status === 403) return failed("unavailable", true);
      const observation = normalizeProjectsResponse(response);
      if (!observation) return failed("invalid");
      const lastSuccessfulAt = Date.now();
      setSnapshot(previous => {
        const known = previous.sessionScope === sessionScope ? previous.projectList : EMPTY_PROJECT_LIST;
        if (conflictsWithSnapshot(known, observation.projectList)) {
          return { ...previous, error: "invalid", stale: true };
        }
        const projectList = equalProjectLists(known, observation.projectList) ? known : observation.projectList;
        return { sessionScope, ...observation, projectList, lastSuccessfulAt, error: null, stale: false };
      });
    } catch (error) {
      const status = isRecord(error) && isRecord(error.response) ? error.response.status : null;
      failed("unavailable", status === 401 || status === 403);
    }
  }, [isCurrent, sessionScope]);

  const refreshProjectsFromServer = useCallback(() => readProjects(), [readProjects]);

  useEffect(() => {
    setSnapshot(emptySnapshot(sessionScope));
    if (!canLoadProjects) return;
    activeSession.current = session;
    const foreground = () => document.visibilityState !== "hidden" && navigator.onLine !== false;
    let ready = foreground();
    let pending: AbortController | null = null;
    let deadline: number | undefined;
    const cancel = () => {
      window.clearTimeout(deadline);
      pending?.abort();
      pending = null;
    };
    const stale = () => {
      requestGenerationRef.current += 1;
      setSnapshot(current => current.lastSuccessfulAt === null ? current : { ...current, stale: true });
    };
    const recover = () => {
      if (pending || !isCurrent()) return;
      const controller = new AbortController();
      pending = controller;
      void readProjects(controller.signal).finally(() => {
        if (controller === pending) {
          window.clearTimeout(deadline);
          pending = null;
        }
      });
      const generation = requestGenerationRef.current;
      deadline = window.setTimeout(() => {
        cancel();
        if (isCurrent() && generation === requestGenerationRef.current) stale();
      }, BACKGROUND_READ_TIMEOUT_MS);
    };
    // Hints carry no data. Check actual state, including on ticks after a missed hint.
    const reconcile = (tick: boolean) => {
      const next = foreground();
      const changed = next !== ready;
      ready = next;
      if (!ready && changed) {
        cancel();
        stale();
      }
      if (ready && changed && !tick) {
        // A restored read can span the former tick. Keep the next start within
        // five seconds of this read even if the Project changes mid-request.
        window.clearInterval(interval);
        interval = window.setInterval(poll, REFRESH_INTERVAL_MS);
      }
      if (ready && (changed || tick)) recover();
    };
    const hint = () => reconcile(false);
    if (ready) void refreshProjectsFromServer();
    const poll = () => reconcile(true);
    let interval = window.setInterval(poll, REFRESH_INTERVAL_MS);
    document.addEventListener("visibilitychange", hint);
    window.addEventListener("online", hint);
    window.addEventListener("offline", hint);
    return () => {
      activeSession.current = null;
      requestGenerationRef.current += 1;
      cancel();
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", hint);
      window.removeEventListener("online", hint);
      window.removeEventListener("offline", hint);
    };
  }, [canLoadProjects, isCurrent, readProjects, refreshProjectsFromServer, session, sessionScope]);

  const looseCount = useMemo(
    () => (threadsForLooseCount || []).filter((t) => !t.projectId).length,
    [threadsForLooseCount]
  );

  return {
    projectList,
    setProjectList,
    refreshProjectsFromServer,
    looseCount,
    accountId,
    loadedForCurrentAuth,
    projectsStale: snapshotIsCurrent && snapshot.stale,
    projectsError: snapshotIsCurrent ? snapshot.error : null,
    lastSuccessfulAt,
  };
}

export default useProjectsCache;
