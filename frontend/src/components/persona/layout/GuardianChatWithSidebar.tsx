/**
 * GuardianChatWithSidebar — coordinates the chat surface and the sidebar, ensuring
 * each lives inside its own glass shell while sharing data feeds for threads/projects/messages.
 */
import React, { useMemo } from "react";
import clsx from "clsx";
import { ChevronRight, Lock, Menu } from "lucide-react";
import { AuthSignInAction, authSignInSurface } from "@/components/auth/AuthSignInAction";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import GuardianChat from "@/features/chat/GuardianChat";
import SidebarRoot from "@/components/sidebar/SidebarRoot";
import { useProjectsCache } from "@/components/sidebar/useProjectsCache";
import { cleanSidebarProjectTitle } from "@/components/sidebar/sidebarPresentation";
import type { QuestionSelection } from "@/features/workspace/structuredDocument";
import { useLiveEvents } from "@/hooks/useLiveEvents";
import { Thread, Message, type ThreadConfig } from "@/types/ui";
import { DocumentLike } from "@/types/documents";
import api, {
  buildChatThreadsPath,
  fetchChatThread,
  moveChatThread,
} from "@/lib/api";
import FrameCard from "@/components/surface/FrameCard";
import RefractiveGlassCard from "@/components/ui/RefractiveGlassCard";
import WorkspacePane from "@/features/workspace/WorkspacePane";
import { useWallpaperUrl } from "@/hooks/useWallpaperUrl";
import useImprintZero from "@/imprint/useImprintZero";
import ImprintZeroToast from "@/imprint/ImprintZeroToast";
import PromptCostIndicator from "@/features/chat/components/PromptCostIndicator";
import {
  InMemorySessionStateStore,
  RedisSessionStateStore,
} from "@/state/session/SessionStateStore";
import { SessionSpine } from "@/state/session/SessionSpine";
import { SUPPORTED_PROFILE_ROUTE_LABELS } from "@/contracts/supportedProfileRoutes";
import {
  parseConversationOriginSystem,
  type ConversationOriginSystem,
} from "@/contracts/conversationOrigin";
import { useRuntimeRouteCapabilities } from "@/lib/runtimeRouteCapabilities";
import type {
  RuntimeHealthStatus,
} from "@/hooks/useRuntimeHealth";
import {
  useSessionActiveDraft,
  useSessionActiveInferenceMode,
  useSessionActiveProviderId,
  useSessionActiveModelId,
  useSessionActiveTab,
  useSessionRailSlice,
} from "@/state/session/hooks";
import {
  DEFAULT_INFERENCE_MODE,
  DEFAULT_MODEL_ID,
  type TabId,
} from "@/state/session/types";
import {
  DEFAULT_COMPOSER_INFERENCE_MODE,
  type ComposerInferenceMode,
} from "@/types/inference";
import { getPreferredProviderSelection } from "@/lib/providerPref";
import {
  checkAuthGate,
  requireAuthReady,
  useAuthState,
} from "@/lib/authState";
import { getDesktopRuntimeAuthConfig, getRuntimeConfigSync, isTauriRuntime } from "@/lib/runtimeConfig";
import {
  normalizeProviderRuntimeState,
  PROVIDER_RUNTIME_STATES,
  type ProviderRuntimeState,
} from "@/contracts/runtimeTokens";
import type { DocumentContextTile } from "@/lib/documentContext";
import { useShellViewportProfile } from "./shellBreakpointContract";
import { getMobileShellProfile } from "./mobileShellProfile";
import { getMobileNavigationControlStyle } from "./mobileNavigationContract";
import type {
  MobileApplicationDestination,
  MobileApplicationView,
} from "./mobileNavigationContract";
import MobileAppSidebarDrawer from "./MobileAppSidebarDrawer";
import type { GuardianSidebarSnapshot } from "@/components/documents/documentScopeProjection";

type PanelShellProps = React.PropsWithChildren<{
  className?: string;
  surfaceStyle?: React.CSSProperties;
  disabled?: boolean;
  transparent?: boolean;
}>;

function PanelShell({
  className,
  surfaceStyle,
  disabled,
  transparent = false,
  children,
}: PanelShellProps) {
  const panelStyle: React.CSSProperties = {
    opacity: disabled ? 0.35 : 1,
    pointerEvents: disabled ? "none" : undefined,
    ...(surfaceStyle ?? {}),
  };

  return (
    <FrameCard
      fill
      unframed={transparent}
      refractiveFallback={!transparent}
      shimmerMode="subtle"
      liquidBezelWidth={3}
      className={clsx("flex flex-col h-full w-full min-h-0 box-border", className)}
      hoverPop={!disabled && !transparent}
      ariaLabel={disabled ? "panel disabled" : undefined}
      style={{
        borderRadius: "var(--card-radius)",
        borderWidth: 1,
        borderStyle: "solid",
        borderColor: "var(--panel-border)",
        ...panelStyle,
      }}
    >
      {children}
    </FrameCard>
  );
}

function formatDesktopAuthDiagnostics(): string[] {
  if (!isTauriRuntime()) return [];
  const snapshot = getDesktopRuntimeAuthConfig();
  if (!snapshot) return [];
  return [
    `apiKeyPresent=${snapshot.apiKeyPresent ? "true" : "false"}`,
    `envPath=${snapshot.envPath ?? "<unavailable>"}`,
    `runtimeRoot=${snapshot.runtimeRoot ?? "<unavailable>"}`,
    snapshot.failureKind ? `failureKind=${snapshot.failureKind}` : null,
  ].filter((line): line is string => Boolean(line));
}

function isCanonicalGuardianStartRoute(): boolean {
  if (typeof window === "undefined") return false;
  return window.location.pathname === "/" || window.location.pathname === "/chat";
}

function readRouteThreadId(): string | null {
  if (typeof window === "undefined") return null;
  return window.location.pathname.match(/\/chat\/(\d+)/)?.[1] ?? null;
}

// Presentation only: thread identity continues to belong to SessionSpine.
const GUARDIAN_PRESENTATION_KEY = "cfy.guardian.presentation";
const GUARDIAN_SIDEBAR_INTRO_KEY = "cfy.guardian.sidebarIntro";
function readPresentationMarker(key: string): string | null {
  try { return window.sessionStorage.getItem(key); } catch { return null; }
}
function writePresentationMarker(key: string, value: string) {
  try { window.sessionStorage.setItem(key, value); } catch { /* in-memory fallback */ }
}

const sameThreadSnapshot = (a: Thread, b: Thread): boolean => {
  const sameThreadConfig = (
    left: ThreadConfig | null | undefined,
    right: ThreadConfig | null | undefined
  ): boolean => {
    return (left?.providerId ?? null) === (right?.providerId ?? null)
      && (left?.modelId ?? null) === (right?.modelId ?? null)
      && (left?.inferenceMode ?? null) === (right?.inferenceMode ?? null)
      && (left?.retrievalSource ?? null) === (right?.retrievalSource ?? null)
      && (left?.personaId ?? null) === (right?.personaId ?? null);
  };

  return a.id === b.id
    && a.title === b.title
    && a.lastMessage === b.lastMessage
    && (a.unread ?? 0) === (b.unread ?? 0)
    && (a.projectId ?? null) === (b.projectId ?? null)
    && (a.projectName ?? null) === (b.projectName ?? null)
    && (a.lastInteractionAt ?? null) === (b.lastInteractionAt ?? null)
    && (a.parentId ?? null) === (b.parentId ?? null)
    && (a.archivedAt ?? null) === (b.archivedAt ?? null)
    && (a.activeProfileId ?? null) === (b.activeProfileId ?? null)
    && (a.providerOverride ?? null) === (b.providerOverride ?? null)
    && (a.modelOverride ?? null) === (b.modelOverride ?? null)
    && (a.originSystem ?? null) === (b.originSystem ?? null)
    && sameThreadConfig(a.threadConfig, b.threadConfig);
};

const THREAD_REFRESH_RETRY_BASE_MS = 1_000;
const THREAD_REFRESH_RETRY_MAX_MS = 30_000;
type ThreadRefreshGuard = {
  inFlight: boolean;
  retryAfter: number;
  failureCount: number;
};

const threadRefreshGuardFallback: ThreadRefreshGuard = {
  inFlight: false,
  retryAfter: 0,
  failureCount: 0,
};

function getThreadRefreshGuard(): ThreadRefreshGuard {
  if (typeof window === "undefined") return threadRefreshGuardFallback;
  const globalWindow = window as Window & {
    __codexifyThreadRefreshGuard?: ThreadRefreshGuard;
  };
  return (globalWindow.__codexifyThreadRefreshGuard ??= {
    inFlight: false,
    retryAfter: 0,
    failureCount: 0,
  });
}

export function __resetThreadRefreshGuardForTests(): void {
  const threadRefreshGuard = getThreadRefreshGuard();
  threadRefreshGuard.inFlight = false;
  threadRefreshGuard.retryAfter = 0;
  threadRefreshGuard.failureCount = 0;
}

function emitSidebarToast(message: string): void {
  try {
    window.dispatchEvent(
      new CustomEvent("cfy:toast", {
        detail: { kind: "error", message },
      })
    );
  } catch {
    // The loader can also run in non-DOM test and server environments.
  }
}

function normalizeThreadConfig(raw: unknown): ThreadConfig | null {
  if (typeof raw === "string") {
    try {
      const parsed = JSON.parse(raw);
      return normalizeThreadConfig(parsed);
    } catch {
      return null;
    }
  }
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return null;
  }

  const payload = raw as Record<string, unknown>;
  const providerId = String(
    payload.providerId ?? payload.provider_id ?? payload.provider ?? ""
  ).trim();
  const modelId = String(
    payload.modelId ?? payload.model_id ?? payload.model ?? ""
  ).trim();
  const inferenceMode = String(
    payload.inferenceMode ??
      payload.inference_mode ??
      payload.reasoningMode ??
      payload.reasoning_mode ??
      ""
  )
    .trim()
    .toLowerCase();
  if (!providerId || !modelId || !inferenceMode) {
    return null;
  }

  const retrievalSource = String(
    payload.retrievalSource ??
      payload.retrieval_source ??
      payload.sourceMode ??
      payload.source_mode ??
      "project"
  )
    .trim()
    .toLowerCase();
  const personaRaw = payload.personaId ?? payload.persona_id ?? null;
  const personaId =
    personaRaw == null ? null : String(personaRaw).trim() || null;

  return {
    providerId,
    modelId,
    inferenceMode,
    retrievalSource:
      retrievalSource === "personal_knowledge"
        ? "personal_knowledge"
        : "project",
    personaId,
  };
}

const DEVICE_ID_STORAGE_KEY = "cfy.deviceId";
const THREAD_PAGE_SIZE = 50;
const NEW_THREAD_TITLE = "New Thread";

export type GuardianApplicationView = MobileApplicationView;
export type GuardianApplicationDestination = MobileApplicationDestination;

function readStoredGeneralProjectId(): number | null {
  if (typeof window === "undefined") return null;
  const candidates = [
    window.localStorage.getItem("cfy.generalProjectId"),
    window.localStorage.getItem("cfy.defaultProjectId"),
  ];
  for (const raw of candidates) {
    const parsed = Number(raw);
    if (Number.isFinite(parsed) && parsed > 0) {
      return parsed;
    }
  }
  return null;
}

function isDraftTitle(value: string | null | undefined): boolean {
  const normalized = (value ?? "").trim();
  return normalized === "New Thread" || normalized === "New Chat" || normalized === "Untitled Chat";
}

function getOrCreateDeviceId(): string {
  if (typeof window === "undefined") return "server-device";
  const existing = window.localStorage.getItem(DEVICE_ID_STORAGE_KEY);
  if (existing && existing.trim()) return existing.trim();
  const generated =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `device-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  window.localStorage.setItem(DEVICE_ID_STORAGE_KEY, generated);
  return generated;
}

export type ConversationOrigin = {
  spine: SessionSpine;
  tabId: string;
  threadId: number;
  projectId: number;
  title: string;
};

type GuardianChatWithSidebarProps = {
  guardianName: string;
  userName: string;
  userProfession?: string;
  prefill?: string;
  onPrefillConsumed?: () => void;
  conversationOrigin?: React.MutableRefObject<ConversationOrigin | null>;
  returnSpine?: SessionSpine;
  documentReturn?: { origin: ConversationOrigin; open: () => void; retire: () => void };
  question?: QuestionSelection;
  pendingDocumentTiles?: DocumentContextTile[];
  onPendingDocumentTilesConsumed?: () => void;
  onWorkspaceToggle?: () => void;
  workspaceOpen?: boolean;
  activeWorkspaceDoc?: DocumentLike | null;
  onWorkspaceClose?: () => void;
  onWorkspaceOpenInThread?: (doc: DocumentLike | null) => void;
  providerRuntimeState?: ProviderRuntimeState | null;
  runtimeHealth?: RuntimeHealthStatus | null;
  onProjectChange?: (projectId: string | null, projectName: string | null) => void;
  onSidebarSnapshot?: (snapshot: GuardianSidebarSnapshot) => void;
  activeApplicationView?: GuardianApplicationView;
  applicationDestinations?: readonly GuardianApplicationDestination[];
  onNavigateApplicationView?: (view: GuardianApplicationView) => void;
  isApplicationNavigationExpanded?: boolean;
  onApplicationNavigationExpandedChange?: (expanded: boolean) => void;
  frameFirstMobile?: boolean;
  mobileFramePrelude?: React.ReactNode;
  sidebarOpener?: React.RefObject<(() => void) | null>;
  allowDockedSidebar?: boolean;
  sidebarWidth?: number;
  sidebarDivider?: React.ReactNode;
  onDockedSidebarChange?: (visible: boolean) => void;
  browserFocused?: boolean;
  focusedSidebarOpen?: boolean;
  focusedSidebarPinned?: boolean;
  onFocusedSidebarOpenChange?: (open: boolean) => void;
  onFocusedSidebarPinnedChange?: (pinned: boolean) => void;
  focusedShelfStyle?: React.CSSProperties;
};

export default function GuardianChatWithSidebar({
  guardianName,
  userName,
  userProfession = "",
  prefill,
  onPrefillConsumed,
  conversationOrigin, returnSpine, question, documentReturn,
  pendingDocumentTiles,
  onPendingDocumentTilesConsumed,
  onWorkspaceToggle,
  workspaceOpen = false,
  activeWorkspaceDoc = null,
  onWorkspaceClose,
  onWorkspaceOpenInThread,
  providerRuntimeState = null,
  runtimeHealth = null,
  onProjectChange,
  onSidebarSnapshot,
  activeApplicationView = "guardian",
  applicationDestinations = [],
  onNavigateApplicationView,
  isApplicationNavigationExpanded = false,
  onApplicationNavigationExpandedChange,
  frameFirstMobile = false,
  mobileFramePrelude,
  sidebarOpener, allowDockedSidebar, sidebarWidth, sidebarDivider, onDockedSidebarChange,
  browserFocused = false,
  focusedSidebarOpen = false,
  focusedSidebarPinned = false,
  onFocusedSidebarOpenChange,
  onFocusedSidebarPinnedChange,
  focusedShelfStyle,
}: GuardianChatWithSidebarProps) {
  const auth = useAuthState();
  const [isSidebarVisible, setIsSidebarVisible] = React.useState(() => {
    if (typeof window === "undefined") return true;
    const stored = localStorage.getItem("cfy.sidebarVisible");
    return stored === null ? true : stored === "true";
  });
  const [presentationLifecycle, setPresentationLifecycle] = React.useState(
    () => readPresentationMarker(GUARDIAN_PRESENTATION_KEY)
  );
  const [sidebarIntro, setSidebarIntro] = React.useState(
    () => readPresentationMarker(GUARDIAN_SIDEBAR_INTRO_KEY)
  );
  const [sidebarRevealAttention, setSidebarRevealAttention] = React.useState(false);
  const updatePresentationLifecycle = React.useCallback((value: string) => {
    writePresentationMarker(GUARDIAN_PRESENTATION_KEY, value);
    setPresentationLifecycle(value);
  }, []);
  const updateSidebarIntro = React.useCallback((value: string) => {
    writePresentationMarker(GUARDIAN_SIDEBAR_INTRO_KEY, value);
    setSidebarIntro(value);
  }, []);
  // Landing and the unacknowledged introduction leave the durable preference intact.
  const [isLandingSidebarOpen, setIsLandingSidebarOpen] = React.useState(false);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = React.useState(false);
  const [projectSelection, setProjectSelection] = React.useState<{
    accountId: string;
    projectId: string | null;
    projectName: string | null;
  } | null>(null);
  const [selectedOriginSystem, setSelectedOriginSystem] =
    React.useState<ConversationOriginSystem | null>(null);

  // Persist sidebar visibility preference
  React.useEffect(() => {
    try {
      localStorage.setItem("cfy.sidebarVisible", String(isSidebarVisible));
    } catch { /* ignore */ }
  }, [isSidebarVisible]);
  const shellViewportProfile = useShellViewportProfile();
  const mobileShellProfile = useMemo(
    () => getMobileShellProfile(shellViewportProfile),
    [shellViewportProfile]
  );
  const isPhoneShell = mobileShellProfile.active;
  const isDesktopLayout = shellViewportProfile.sidebarArrangement === "split" && allowDockedSidebar !== false && !browserFocused;
  const [threads, setThreads] = React.useState<Thread[]>([]);
  const projectCache = useProjectsCache({ threadsForLooseCount: threads });
  const projectListRef = React.useRef(projectCache.projectList);
  projectListRef.current = projectCache.projectList;
  const accountProjectStorageKey = projectCache.loadedForCurrentAuth && projectCache.accountId
    ? `cfy.lastProjectId.account.${encodeURIComponent(projectCache.accountId)}`
    : null;
  const projectSelectionIsCurrent = Boolean(
    projectCache.loadedForCurrentAuth &&
      projectCache.accountId &&
      projectSelection?.accountId === projectCache.accountId &&
      (projectSelection.projectId == null || projectCache.projectList.some(
        (project) => String(project.id) === String(projectSelection.projectId)
      ))
  );
  const selectedProjectId = projectSelectionIsCurrent
    ? projectSelection?.projectId ?? null
    : null;
  const selectedProjectName = projectSelectionIsCurrent
    ? projectSelection?.projectName ?? null
    : null;
  const projectStorageKey = projectSelectionIsCurrent ? accountProjectStorageKey : null;
  const projectSelectionHydratedAccountRef = React.useRef<string | null>(null);
  React.useEffect(() => {
    const accountId = projectCache.accountId;
    if (!projectCache.loadedForCurrentAuth || !accountId || !accountProjectStorageKey) return;
    if (projectSelectionHydratedAccountRef.current === accountId) return;

    let storedProjectId: string | null = null;
    try {
      const scopedValue = window.localStorage.getItem(accountProjectStorageKey);
      const legacyValue = window.localStorage.getItem("cfy.lastProjectId");
      const isOwnedProject = (value: string | null) =>
        Boolean(value && value !== "null" && projectCache.projectList.some(
          (project) => String(project.id) === value
        ));
      storedProjectId = isOwnedProject(scopedValue)
        ? scopedValue
        : isOwnedProject(legacyValue)
          ? legacyValue
          : null;
      if (storedProjectId) {
        window.localStorage.setItem(accountProjectStorageKey, storedProjectId);
        window.localStorage.setItem("cfy.lastProjectId", storedProjectId);
      } else {
        window.localStorage.removeItem(accountProjectStorageKey);
        window.localStorage.removeItem("cfy.lastProjectId");
      }
    } catch {
      storedProjectId = null;
    }

    const selectedProject = projectCache.projectList.find(
      (project) => String(project.id) === storedProjectId
    );
    setProjectSelection({
      accountId,
      projectId: storedProjectId,
      projectName: selectedProject ? cleanSidebarProjectTitle(selectedProject) : null,
    });
    projectSelectionHydratedAccountRef.current = accountId;
  }, [
    projectCache.accountId,
    projectCache.loadedForCurrentAuth,
    projectCache.projectList,
    accountProjectStorageKey,
  ]);
  React.useEffect(() => {
    if (!projectCache.loadedForCurrentAuth || !projectCache.accountId) return;
    if (projectSelection?.accountId !== projectCache.accountId || projectSelection.projectId == null) return;
    if (projectCache.projectList.some(
      (project) => String(project.id) === String(projectSelection.projectId)
    )) return;

    const staleProjectId = projectSelection.projectId;
    setProjectSelection({ accountId: projectCache.accountId, projectId: null, projectName: null });
    try {
      if (accountProjectStorageKey) window.localStorage.removeItem(accountProjectStorageKey);
      if (window.localStorage.getItem("cfy.lastProjectId") === staleProjectId) {
        window.localStorage.removeItem("cfy.lastProjectId");
      }
    } catch {
      /* the current account remains safe in memory */
    }
  }, [
    accountProjectStorageKey,
    projectCache.accountId,
    projectCache.loadedForCurrentAuth,
    projectCache.projectList,
    projectSelection,
  ]);
  const [activeId, setActiveId] = React.useState<string | null>(readRouteThreadId);
  const [assistantMessageRefresh, setAssistantMessageRefresh] = React.useState<{
    threadId: number;
    sequence: number;
  } | null>(null);
  const lastSidebarSnapshotSignatureRef = React.useRef<string | null>(null);
  const [threadsLoaded, setThreadsLoaded] = React.useState(false);
  const [threadsHasMore, setThreadsHasMore] = React.useState(true);
  const [threadsLoadingMore, setThreadsLoadingMore] = React.useState(false);
  const [sessionSpine, setSessionSpine] = React.useState<SessionSpine | null>(null);
  const [sessionReady, setSessionReady] = React.useState(false);
  const sessionHydratedRef = React.useRef(false);
  const paginationRef = React.useRef({
    offset: 0,
    hasMore: true,
    loading: false,
    refreshRetryAfter: 0,
    refreshFailureCount: 0,
  });
  const threadsRef = React.useRef<Thread[]>([]);
  const threadQueryGenerationRef = React.useRef(0);
  const invalidateThreadQuery = React.useCallback(() => {
    threadQueryGenerationRef.current += 1;
    const threadRefreshGuard = getThreadRefreshGuard();
    threadRefreshGuard.inFlight = false;
    threadRefreshGuard.retryAfter = 0;
    threadRefreshGuard.failureCount = 0;
    paginationRef.current = {
      offset: 0,
      hasMore: true,
      loading: false,
      refreshRetryAfter: 0,
      refreshFailureCount: 0,
    };
    threadsRef.current = [];
    setThreads([]);
    setThreadsHasMore(true);
    setThreadsLoadingMore(false);
    setThreadsLoaded(false);
  }, []);
  const persistProjectSelection = React.useCallback(
    (id: string | null, name: string | null = null) => {
      const accountId = projectCache.accountId;
      if (!projectCache.loadedForCurrentAuth || !accountId) return false;
      const project = id == null
        ? null
        : projectListRef.current.find((candidate) => String(candidate.id) === String(id));
      if (id != null && !project) return false;
      const normalizedId = id == null ? null : String(id);
      const projectName = name ?? (project ? cleanSidebarProjectTitle(project) : null);
      setProjectSelection({ accountId, projectId: normalizedId, projectName });
      try {
        if (accountProjectStorageKey) {
          if (normalizedId == null) window.localStorage.removeItem(accountProjectStorageKey);
          else window.localStorage.setItem(accountProjectStorageKey, normalizedId);
        }
        if (normalizedId == null) window.localStorage.removeItem("cfy.lastProjectId");
        else window.localStorage.setItem("cfy.lastProjectId", normalizedId);
      } catch {
        /* keep the in-memory selection for this mounted account */
      }
      return true;
    },
    [accountProjectStorageKey, projectCache.accountId, projectCache.loadedForCurrentAuth]
  );
  React.useEffect(() => {
    if (!projectSelectionIsCurrent || selectedProjectId == null) return;
    onProjectChange?.(selectedProjectId, selectedProjectName);
  }, [onProjectChange, projectSelectionIsCurrent, selectedProjectId, selectedProjectName]);
  const handleSelectedProjectChange = React.useCallback(
    (id: string | null, name: string | null = null) => {
      if (!persistProjectSelection(id, name)) return;
      if (documentReturn && Number(id) !== documentReturn.origin.projectId) documentReturn.retire();
      invalidateThreadQuery();
    },
    [invalidateThreadQuery, persistProjectSelection, documentReturn]
  );
  React.useEffect(() => {
    if (!selectedProjectId || selectedProjectName?.trim()) return;
    const project = projectCache.projectList.find(
      (candidate) => String(candidate.id) === String(selectedProjectId)
    );
    if (project) {
      setProjectSelection((current) => current?.accountId === projectCache.accountId
        ? { ...current, projectName: cleanSidebarProjectTitle(project) }
        : current);
    }
  }, [projectCache.accountId, projectCache.projectList, selectedProjectId, selectedProjectName]);
  const handleSelectedOriginSystemChange = React.useCallback(
    (originSystem: ConversationOriginSystem | null) => {
      if (originSystem === selectedOriginSystem) return;
      invalidateThreadQuery();
      setSelectedOriginSystem(originSystem);
    },
    [invalidateThreadQuery, selectedOriginSystem]
  );
  const mobileSidebarTriggerRef = React.useRef<HTMLButtonElement | null>(null);
  const mobileToolsMenuOpenerRef = React.useRef<HTMLButtonElement | null>(null);
  const [mobileToolsMenuOpen, setMobileToolsMenuOpen] = React.useState(false);
  const { subscribe } = useLiveEvents({ passive: true });
  const { renderableWallpaperUrl } = useWallpaperUrl();
  const {
    ready: routeCapabilitiesReady,
    states: routeCapabilityStates,
  } = useRuntimeRouteCapabilities([
    SUPPORTED_PROFILE_ROUTE_LABELS.IMPRINT,
    SUPPORTED_PROFILE_ROUTE_LABELS.UI_SESSION,
  ]);
  const imprintCapability =
    routeCapabilityStates[SUPPORTED_PROFILE_ROUTE_LABELS.IMPRINT] ?? "unknown";
  const uiSessionCapability =
    routeCapabilityStates[SUPPORTED_PROFILE_ROUTE_LABELS.UI_SESSION] ??
    "unknown";
  const imprintZero = useImprintZero({
    enabled: routeCapabilitiesReady && imprintCapability !== "unavailable",
  });

  const resolveRouteThreadId = React.useCallback((): string | null => {
    return readRouteThreadId();
  }, []);

  React.useEffect(() => {
    threadsRef.current = threads;
  }, [threads]);

  const sidebarSnapshot = React.useMemo<GuardianSidebarSnapshot>(() => {
    const activeThreadId = Number(activeId);
    const normalizedActiveThreadId =
      Number.isInteger(activeThreadId) && activeThreadId > 0
        ? activeThreadId
        : null;
    const selectedProjectNumeric = Number(selectedProjectId);
    const selectedProjectNumericId =
      Number.isInteger(selectedProjectNumeric) && selectedProjectNumeric > 0
        ? selectedProjectNumeric
        : null;
    const activeThread = threads.find(
      (thread) => Number(thread.id) === normalizedActiveThreadId
    );
    const activeThreadProjectNumeric = Number(activeThread?.projectId);

    return {
      // The projection deliberately omits messages; Documents only needs the
      // sidebar directory, never Guardian transcript state.
      threads: threads.map(({ messages: _messages, ...thread }) => ({ ...thread })),
      activeThreadId: normalizedActiveThreadId,
      selectedProjectId: selectedProjectNumericId,
      selectedProjectName,
      activeThreadProjectId:
        Number.isInteger(activeThreadProjectNumeric) && activeThreadProjectNumeric > 0
          ? activeThreadProjectNumeric
          : null,
    };
  }, [activeId, selectedProjectId, selectedProjectName, threads]);
  const sidebarSnapshotSignature = React.useMemo(
    () => JSON.stringify(sidebarSnapshot),
    [sidebarSnapshot]
  );

  React.useEffect(() => {
    if (!onSidebarSnapshot) return;
    if (lastSidebarSnapshotSignatureRef.current === sidebarSnapshotSignature) return;
    lastSidebarSnapshotSignatureRef.current = sidebarSnapshotSignature;
    onSidebarSnapshot(sidebarSnapshot);
  }, [onSidebarSnapshot, sidebarSnapshot, sidebarSnapshotSignature]);

  React.useEffect(() => {
    if (!routeCapabilitiesReady) {
      setSessionSpine(null);
      sessionHydratedRef.current = false;
      return;
    }
    if (typeof window === "undefined") return;
    if (returnSpine?.isHydrated()) {
      sessionHydratedRef.current = true;
      setSessionSpine(returnSpine);
      return;
    }
    const store =
      uiSessionCapability === "unavailable"
        ? new InMemorySessionStateStore()
        : new RedisSessionStateStore();
    const preferredSelection = getPreferredProviderSelection();
    const spine = new SessionSpine({
      userId: (userName || "default").trim() || "default",
      deviceId: getOrCreateDeviceId(),
      store,
      defaultProviderId: preferredSelection?.provider ?? null,
      defaultModelId: DEFAULT_MODEL_ID,
      defaultInferenceMode: DEFAULT_INFERENCE_MODE,
      canHydrate: () => requireAuthReady("session hydrate"),
      canPersist: () => requireAuthReady("session persist"),
    });

    setSessionSpine(spine);
    sessionHydratedRef.current = false;
  }, [routeCapabilitiesReady, uiSessionCapability, userName, returnSpine]);

  React.useEffect(() => {
    if (!sessionSpine) return;
    let cancelled = false;

    if (!auth.ready) {
      setSessionReady(false);
      sessionHydratedRef.current = false;
      return () => {
        cancelled = true;
      };
    }

    if (auth.status !== "authenticated") {
      setSessionReady(true);
      sessionHydratedRef.current = false;
      return () => {
        cancelled = true;
      };
    }

    if (sessionHydratedRef.current) {
      setSessionReady(true);
      return () => {
        cancelled = true;
      };
    }

    sessionHydratedRef.current = true;
    setSessionReady(false);
    void sessionSpine
      .hydrate({
        threadId: resolveRouteThreadId() ?? undefined,
        providerId: getPreferredProviderSelection()?.provider ?? null,
        modelId: DEFAULT_MODEL_ID,
        inferenceMode: DEFAULT_INFERENCE_MODE,
      })
      .then(() => {
        if (cancelled) return;
        // An explicit URL outranks the previously active hydrated tab.
        const routeThreadId = resolveRouteThreadId();
        const tab = sessionSpine.getActiveTab();
        if (routeThreadId && tab && tab.threadId !== routeThreadId) {
          sessionSpine.tabSetThread(tab.tabId, routeThreadId);
        }
      })
      .finally(() => {
        if (!cancelled) setSessionReady(true);
      });

    return () => {
      cancelled = true;
    };
  }, [auth.ready, auth.status, resolveRouteThreadId, sessionSpine]);
  const sessionRail = useSessionRailSlice(sessionSpine);
  const activeSessionTab = useSessionActiveTab(sessionSpine);
  const activeSessionTabId = sessionRail.activeTabId;
  const activeSessionProviderId = useSessionActiveProviderId(sessionSpine);
  const activeSessionModelId = useSessionActiveModelId(
    sessionSpine,
    DEFAULT_MODEL_ID
  );
  const activeSessionInferenceMode = useSessionActiveInferenceMode(
    sessionSpine,
    DEFAULT_COMPOSER_INFERENCE_MODE
  );
  const lastSessionSyncTabIdRef = React.useRef<TabId | null>(null);
  const lastSessionSyncThreadIdRef = React.useRef<string | null>(null);
  const activeSessionDraftSeed = useSessionActiveDraft(sessionSpine);
  const selectedProjectFilter = React.useMemo(() => {
    if (!selectedProjectId) return null;
    const parsed = Number(selectedProjectId);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
  }, [selectedProjectId]);
  const lastProjectScopeRef = React.useRef<string | null>(selectedProjectId ?? null);

  React.useEffect(() => {
    const nextScope = selectedProjectId ?? null;
    const prevScope = lastProjectScopeRef.current;
    lastProjectScopeRef.current = nextScope;

    const generalProjectId = readStoredGeneralProjectId();
    const isGeneralScope =
      nextScope == null
        || (generalProjectId != null && nextScope === String(generalProjectId));
    const wasGeneralScope =
      prevScope == null
        || (generalProjectId != null && prevScope === String(generalProjectId));

    if (!isGeneralScope || wasGeneralScope) return;

    if (activeId !== null) {
      setActiveId(null);
    }
    if (sessionSpine && activeSessionTabId) {
      sessionSpine.tabSetThread(activeSessionTabId, undefined, NEW_THREAD_TITLE);
    }
    if (typeof window !== "undefined") {
      window.history.replaceState({}, "", "/chat");
    }
  }, [activeId, activeSessionTabId, selectedProjectId, sessionSpine]);

  // Sync URL with session tab - only push when route differs to avoid loop.
  // Guard against stale session thread ids that no longer exist in the loaded list.
  React.useEffect(() => {
    if (!sessionReady || !activeSessionTab) return;

    if (isCanonicalGuardianStartRoute() && presentationLifecycle !== "conversation") {
      if (activeId !== null) {
        setActiveId(null);
      }
      return;
    }

    const targetThreadId = activeSessionTab.threadId ?? null;
    const currentRouteThreadId = resolveRouteThreadId();
    const targetMissingFromThreads =
      targetThreadId != null &&
      threadsLoaded &&
      !threads.some((thread) => thread.id === targetThreadId);
    const shouldClearMissingTarget =
      selectedProjectFilter == null &&
      !threadsHasMore &&
      !threadsLoadingMore;

    // Filtered/paginated lists are not evidence that the active thread is gone.
    if (targetMissingFromThreads && shouldClearMissingTarget) {
      if (activeId !== null) {
        setActiveId(null);
      }
      if (sessionSpine && activeSessionTabId) {
        // Clear stale thread linkage once so tab state stops forcing an invalid route id.
        sessionSpine.tabSetThread(activeSessionTabId, undefined, undefined);
      }
      if (currentRouteThreadId !== null && typeof window !== "undefined") {
        window.history.replaceState({}, "", "/chat");
      }
      return;
    }

    if (targetThreadId && presentationLifecycle !== "conversation") {
      updatePresentationLifecycle("conversation");
    }
    if (targetThreadId === activeId) return;
    setActiveId(targetThreadId);
    // Only push state if the route actually differs from target
    if (currentRouteThreadId !== targetThreadId && typeof window !== "undefined") {
      const newPath = targetThreadId ? `/chat/${targetThreadId}` : "/chat";
      window.history.replaceState({}, "", newPath);
    }
  }, [
    activeId,
    activeSessionTab,
    activeSessionTabId,
    presentationLifecycle,
    updatePresentationLifecycle,
    resolveRouteThreadId,
    sessionReady,
    sessionSpine,
    selectedProjectFilter,
    threads,
    threadsHasMore,
    threadsLoaded,
    threadsLoadingMore,
  ]);

  // Sync sessionSpine with active thread - only depends on primitives needed to initiate side effect
  React.useEffect(() => {
    if (!sessionReady || !sessionSpine || !activeSessionTabId) return;
    const sessionTabChanged = lastSessionSyncTabIdRef.current !== activeSessionTabId;
    const sessionThreadId = activeSessionTab?.threadId ?? null;
    const sessionThreadChanged = lastSessionSyncThreadIdRef.current !== sessionThreadId;
    lastSessionSyncTabIdRef.current = activeSessionTabId;
    lastSessionSyncThreadIdRef.current = sessionThreadId;
    if (!activeId) return;
    // Restoration can change the thread on the same tab. Do not write the
    // previous render's visible thread back over that authoritative change.
    if (
      (sessionTabChanged || sessionThreadChanged) &&
      (activeSessionTab?.threadId ?? null) !== activeId
    ) {
      return;
    }
    const activeThread = threads.find((thread) => thread.id === activeId);
    sessionSpine.tabSetThread(
      activeSessionTabId,
      activeId,
      activeThread?.title || undefined
    );
  }, [
    activeId,
    activeSessionTab?.threadId,
    activeSessionTabId,
    sessionReady,
    sessionSpine,
    threads,
  ]);
  const isPromptFirstStart = activeId === null && isCanonicalGuardianStartRoute()
    && (presentationLifecycle !== "conversation" || (sessionReady && !activeSessionTab?.threadId));
  const guardianPresentationMode = isPromptFirstStart
    ? "landing"
    : "conversation";
  const isSidebarOpen = browserFocused
    ? focusedSidebarOpen
    : isDesktopLayout
    ? guardianPresentationMode === "landing"
      ? isLandingSidebarOpen
      : sidebarIntro === "suppressed" ? false : isSidebarVisible
    : isMobileSidebarOpen;
  React.useLayoutEffect(() => { onDockedSidebarChange?.(isDesktopLayout && isSidebarOpen); }, [isDesktopLayout, isSidebarOpen, onDockedSidebarChange]);
  const isMobileOverlayActive = !isDesktopLayout && isSidebarOpen;
  const guardianLayoutMode = browserFocused
    ? "collapsed_drawer"
    : mobileShellProfile.guardian.singleLane
    ? "single_lane"
    : isDesktopLayout
      ? "split"
      : "collapsed_drawer";

  const setSidebarOpen = React.useCallback(
    (next: boolean) => {
      if (next) {
        updateSidebarIntro("acknowledged");
        setSidebarRevealAttention(false);
      }
      if (browserFocused) {
        onFocusedSidebarOpenChange?.(next);
      } else if (isDesktopLayout) {
        if (guardianPresentationMode === "landing") {
          setIsLandingSidebarOpen(next);
        } else {
          setIsSidebarVisible(next);
        }
      } else {
        setIsMobileSidebarOpen(next);
      }
    },
    [browserFocused, guardianPresentationMode, isDesktopLayout, onFocusedSidebarOpenChange, updateSidebarIntro]
  );

  React.useImperativeHandle(sidebarOpener, () => () => setSidebarOpen(true), [setSidebarOpen]);

  const closeMobileToolsMenu = React.useCallback(() => {
    setMobileToolsMenuOpen(false);
  }, []);

  const closeSidebar = React.useCallback(() => {
    setSidebarOpen(false);
  }, [setSidebarOpen]);

  const toggleSidebar = React.useCallback(() => {
    setSidebarOpen(!isSidebarOpen);
  }, [isSidebarOpen, setSidebarOpen]);

  React.useEffect(() => {
    if (isDesktopLayout && isMobileSidebarOpen) {
      setIsMobileSidebarOpen(false);
    }
  }, [isDesktopLayout, isMobileSidebarOpen]);

  const mapThreadRecord = React.useCallback(
    (raw: any): Thread | null => {
      if (!raw) return null;
      const rawId = raw.id ?? raw.thread_id ?? raw.threadId;
      if (rawId == null) return null;
      const title = raw.title ?? raw.summary ?? "Untitled Chat";
      const last = raw.lastMessage ?? raw.last_message ?? "";
      const projectVal = raw.project_id ?? raw.projectId ?? null;
      const projectNameVal = raw.project_name ?? raw.projectName ?? null;
      const lastInteractionAtVal =
        raw.last_interaction_at ?? raw.lastInteractionAt ?? null;
      const parentVal = raw.parent_id ?? raw.parentId ?? null;
      const archivedVal = raw.archived_at ?? raw.archivedAt ?? null;
      const activeProfileVal =
        raw.active_profile_id ?? raw.activeProfileId ?? null;
      const providerOverrideVal =
        raw.provider_override ?? raw.providerOverride ?? null;
      const modelOverrideVal = raw.model_override ?? raw.modelOverride ?? null;
      const originSystem = parseConversationOriginSystem(
        raw.origin_system ?? raw.originSystem
      );
      const threadConfig = normalizeThreadConfig(
        raw.thread_config ?? raw.threadConfig ?? null
      );
      const metadata = raw.metadata ?? raw.meta ?? null;
      return {
        id: String(rawId),
        title,
        lastMessage: last || "",
        unread: 0,
        participants: [
          { id: "me", name: userName || "You" },
          { id: "bot", name: guardianName || "Guardian" },
        ],
        messages: [],
        projectId: projectVal != null ? String(projectVal) : null,
        projectName: projectNameVal != null ? String(projectNameVal) : null,
        lastInteractionAt:
          lastInteractionAtVal != null ? String(lastInteractionAtVal) : null,
        parentId: parentVal != null ? String(parentVal) : null,
        archivedAt: archivedVal ? String(archivedVal) : null,
        activeProfileId:
          activeProfileVal != null ? String(activeProfileVal) : null,
        providerOverride:
          providerOverrideVal != null ? String(providerOverrideVal) : null,
        modelOverride:
          modelOverrideVal != null ? String(modelOverrideVal) : null,
        threadConfig,
        originSystem,
        metadata: metadata,
      };
    },
    [guardianName, userName]
  );

  const handleNewChat = React.useCallback(async () => {
    updatePresentationLifecycle("new-chat");
    setIsLandingSidebarOpen(false);
    setSidebarRevealAttention(false);
    setActiveId(null);
    if (typeof window !== "undefined") {
      window.history.replaceState({}, "", "/chat");
    }
    if (sessionSpine) {
      sessionSpine.tabOpen(undefined, NEW_THREAD_TITLE);
    }
    return null;
  }, [sessionSpine, updatePresentationLifecycle]);

  const handleSessionTabOpen = React.useCallback(() => {
    void handleNewChat();
  }, [handleNewChat]);

  const handleSessionTabActivate = React.useCallback((tabId: TabId) => {
    const nextTab = sessionRail.tabs.find((tab) => tab.tabId === tabId) ?? null;
    const nextThreadId = nextTab?.threadId ?? null;
    updatePresentationLifecycle(nextThreadId ? "conversation" : "new-chat");
    setIsLandingSidebarOpen(false);
    setActiveId(nextThreadId);
    if (typeof window !== "undefined") {
      const nextPath = nextThreadId ? `/chat/${nextThreadId}` : "/chat";
      window.history.replaceState({}, "", nextPath);
    }
    sessionSpine?.tabActivate(tabId);
    // Sync sidebar project selection to the activated tab's thread project.
    // Pending tabs have no durable thread yet, so retain the project folder
    // selected when the tab was opened instead of resetting to General.
    if (nextThreadId == null) return;
    const nextThread = threads.find((thread) => thread.id === nextThreadId);
    if (!nextThread) return;
    persistProjectSelection(
      nextThread.projectId ?? null,
      nextThread.projectName ??
        (nextThread.projectId != null
          ? projectListRef.current.find(
              (project) => String(project.id) === String(nextThread.projectId)
            )?.name ?? null
          : null)
    );
  }, [persistProjectSelection, sessionRail.tabs, sessionSpine, threads, updatePresentationLifecycle]);

  const handleSessionTabClose = React.useCallback((tabId: TabId) => {
    sessionSpine?.tabClose(tabId);
  }, [sessionSpine]);

  const handleSessionModelChange = React.useCallback((modelId: string) => {
    if (!sessionSpine || !activeSessionTabId) return;
    sessionSpine.tabSetModel(activeSessionTabId, modelId);
  }, [activeSessionTabId, sessionSpine]);

  const handleSessionProviderChange = React.useCallback((providerId: string | null) => {
    if (!sessionSpine || !activeSessionTabId) return;
    sessionSpine.tabSetProvider(activeSessionTabId, providerId);
  }, [activeSessionTabId, sessionSpine]);

  const handleSessionInferenceModeChange = React.useCallback(
    (mode: ComposerInferenceMode) => {
      if (!sessionSpine || !activeSessionTabId) return;
      sessionSpine.tabSetInferenceMode(activeSessionTabId, mode);
    },
    [activeSessionTabId, sessionSpine]
  );

  const handleSessionDraftChange = React.useCallback((text: string) => {
    if (!sessionSpine || !activeSessionTabId) return;
    sessionSpine.tabSetDraft(activeSessionTabId, text);
  }, [activeSessionTabId, sessionSpine]);

  // Heuristic prompt detector
  function isLikelyPrompt(text: string): boolean {
    if (!text) return false;
    const v = text.trim();
    if (!v) return false;
    const head = v.slice(0, 48).toLowerCase();
    if (v.startsWith("/") || /^generate\b/i.test(v)) return true;
    if (v.startsWith("[image-derived]")) return true;
    const patterns = [
      "a photo of",
      "cinematic lighting",
      "bokeh",
      "portrait of",
      "octane render",
      "ultra-detailed",
      "dslr",
      "35mm",
      "highly detailed",
    ];
    return patterns.some((p) => head.includes(p));
  }

  async function embedPrompt(text: string, source: string) {
    try {
      const resp = await fetch('/embed', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ text, tags: ['prompt'], metadata: { source } }),
      });
      if (!resp.ok) {
        throw new Error(`embed failed: ${resp.status}`);
      }
      // Also append to local prompt cache for prompt library UI
      try {
        const key = 'cfy.prompts';
        const raw = localStorage.getItem(key);
        const arr = raw ? JSON.parse(raw) : [];
        const next = [{ text, ts: Date.now() }, ...Array.isArray(arr) ? arr : []].slice(0, 200);
        localStorage.setItem(key, JSON.stringify(next));
      } catch {}
      try {
        window.dispatchEvent(new CustomEvent('cfy:toast', { detail: { kind: 'success', message: 'Saved to Prompt Library' } }));
      } catch {}
    } catch (err) {
      console.debug('[prompt] embed unavailable — optional enrichment skipped', err);
    }
  }

  const mergeThreadsPage = React.useCallback(
    (existing: Thread[], incoming: Thread[], reset: boolean): Thread[] => {
      const next = reset ? [] : existing.map((thread) => ({ ...thread }));
      const indexById = new Map<string, number>();
      for (let i = 0; i < next.length; i += 1) {
        const id = String(next[i]?.id ?? "");
        if (!id || indexById.has(id)) continue;
        indexById.set(id, i);
      }
      for (const thread of incoming) {
        const id = String(thread.id ?? "");
        if (!id) continue;
        const existingIndex = indexById.get(id);
        if (existingIndex != null) {
          next[existingIndex] = thread;
          continue;
        }
        indexById.set(id, next.length);
        next.push(thread);
      }
      return next;
    },
    []
  );

  // ----- Thread loader (hoisted early to avoid TDZ) -----
  const loadThreads = React.useCallback(async ({ reset = false }: { reset?: boolean } = {}) => {
    const queryGeneration = threadQueryGenerationRef.current;
    const threadRefreshGuard = getThreadRefreshGuard();
    if (!checkAuthGate(auth, "threads load")) {
      return;
    }
    if (threadRefreshGuard.inFlight) {
      return;
    }
    if (reset && Date.now() < threadRefreshGuard.retryAfter) {
      return;
    }
    if (paginationRef.current.loading) {
      return;
    }
    if (!reset && !paginationRef.current.hasMore) {
      return;
    }
    if (reset && Date.now() < paginationRef.current.refreshRetryAfter) {
      return;
    }
    const offset = reset ? 0 : paginationRef.current.offset;
    threadRefreshGuard.inFlight = true;
    paginationRef.current.loading = true;
    setThreadsLoadingMore(true);
    try {
      // An explicit sidebar selection is authoritative, even if legacy
      // storage still contains that project's id under the General key.
      const projectFilter = selectedProjectFilter;
      const res = await api.get(buildChatThreadsPath(), {
        params: {
          limit: THREAD_PAGE_SIZE,
          offset,
          ...(selectedOriginSystem != null
            ? { origin_system: selectedOriginSystem }
            : {}),
          ...(projectFilter != null ? { project_id: projectFilter } : {}),
        },
      });
      if (queryGeneration !== threadQueryGenerationRef.current) {
        return;
      }
      const data = res?.data;
      const rawList = Array.isArray(data?.threads)
        ? data.threads
        : Array.isArray(data)
        ? data
        : [];

      const mapped = rawList.map(mapThreadRecord).filter(Boolean);
      // Deduplicate by thread id
      const dedupedMap = new Map<string, Thread>();
      for (const thread of mapped) {
        if (thread && thread.id) dedupedMap.set(thread.id, thread);
      }
      const visible = Array.from(dedupedMap.values()).filter((t) => !t.archivedAt);
      const existingThreads = reset ? [] : threadsRef.current;
      const merged = mergeThreadsPage(existingThreads, visible, reset);
      threadsRef.current = merged;
      setThreads(merged);

      const rawCount = rawList.length;
      const nextOffsetFromBackend = Number(data?.next_offset);
      const computedNextOffset =
        Number.isFinite(nextOffsetFromBackend) && nextOffsetFromBackend > offset
          ? nextOffsetFromBackend
          : offset + rawCount;
      const backendHasMore =
        typeof data?.has_more === "boolean"
          ? data.has_more
          : rawCount >= THREAD_PAGE_SIZE;
      const hasMore = rawCount > 0 && backendHasMore;
      paginationRef.current.offset = computedNextOffset;
      paginationRef.current.hasMore = hasMore;
      paginationRef.current.refreshFailureCount = 0;
      paginationRef.current.refreshRetryAfter = 0;
      threadRefreshGuard.failureCount = 0;
      threadRefreshGuard.retryAfter = 0;
      setThreadsHasMore(hasMore);
    } catch (err) {
      if (queryGeneration !== threadQueryGenerationRef.current) {
        return;
      }
      console.warn("[guardian] failed to load threads", err);
      if (reset) {
        const failureCount = paginationRef.current.refreshFailureCount + 1;
        paginationRef.current.refreshFailureCount = failureCount;
        const retryDelay = Math.min(
          THREAD_REFRESH_RETRY_MAX_MS,
          THREAD_REFRESH_RETRY_BASE_MS * 2 ** (failureCount - 1),
        );
        paginationRef.current.refreshRetryAfter = Date.now() + retryDelay;
        threadRefreshGuard.failureCount += 1;
        const sharedRetryDelay = Math.min(
          THREAD_REFRESH_RETRY_MAX_MS,
          THREAD_REFRESH_RETRY_BASE_MS * 2 ** (threadRefreshGuard.failureCount - 1),
        );
        threadRefreshGuard.retryAfter = Date.now() + sharedRetryDelay;
      }
      if (selectedOriginSystem != null) {
        // A source query must never masquerade stale project results as source rows.
        threadsRef.current = [];
        setThreads([]);
        paginationRef.current.offset = 0;
        paginationRef.current.hasMore = false;
        setThreadsHasMore(false);
        emitSidebarToast(
          "Could not load conversations for this source. Select All to return to project conversations."
        );
      }
    } finally {
      if (queryGeneration === threadQueryGenerationRef.current) {
        threadRefreshGuard.inFlight = false;
        paginationRef.current.loading = false;
        setThreadsLoadingMore(false);
        setThreadsLoaded(true);
      }
    }
  }, [
    auth,
    mapThreadRecord,
    mergeThreadsPage,
    selectedOriginSystem,
    selectedProjectFilter,
  ]);

  const handleDeleteThreadStateSync = React.useCallback(
    (threadId: string) => {
      const normalizedId = String(threadId ?? "").trim();
      if (!normalizedId) return;

      const current = threadsRef.current;
      const removedIndex = current.findIndex(
        (thread) => thread.id === normalizedId
      );
      if (removedIndex === -1) return;

      const remaining = current.filter((thread) => thread.id !== normalizedId);
      threadsRef.current = remaining;
      setThreads(remaining);

      const activeThreadDeleted = activeId === normalizedId;
      const activeTabThreadDeleted =
        (activeSessionTab?.threadId ?? null) === normalizedId;
      if (!activeThreadDeleted && !activeTabThreadDeleted) {
        return;
      }

      const fallbackThread =
        remaining[removedIndex] ??
        remaining[Math.max(0, removedIndex - 1)] ??
        null;
      const nextActiveId = fallbackThread?.id ?? null;
      const nextActiveTitle = fallbackThread?.title ?? NEW_THREAD_TITLE;

      setActiveId(nextActiveId);
      if (sessionSpine && activeSessionTabId) {
        sessionSpine.tabSetThread(
          activeSessionTabId,
          nextActiveId ?? undefined,
          nextActiveTitle
        );
        sessionSpine.cancelActiveCompletion({
          threadId: normalizedId,
          restoreDraft: false,
        });
      }
      if (typeof window !== "undefined") {
        window.history.replaceState(
          {},
          "",
          nextActiveId ? `/chat/${nextActiveId}` : "/chat"
        );
      }
    },
    [activeId, activeSessionTab?.threadId, activeSessionTabId, sessionSpine]
  );

  const handleBeforeDeleteThread = React.useCallback(
    (threadId: string): string | null => {
      const normalizedId = String(threadId ?? "").trim();
      if (!normalizedId || !sessionSpine) return null;
      const activeCompletionThreadId =
        sessionSpine.getActiveCompletion()?.threadId ?? null;
      if (
        activeCompletionThreadId !== normalizedId ||
        !sessionSpine.isComposerBlocked()
      ) {
        return null;
      }
      sessionSpine.cancelActiveCompletion({
        threadId: normalizedId,
        restoreDraft: false,
      });
      if (!sessionSpine.isComposerBlocked()) {
        return null;
      }
      return "Finish or cancel the current assistant reply before deleting this thread.";
    },
    [sessionSpine]
  );

  const handleDeleteThread = React.useCallback(
    async (threadId: string) => {
      handleDeleteThreadStateSync(threadId);
    },
    [handleDeleteThreadStateSync]
  );

  React.useEffect(() => {
    if (typeof window === "undefined") return undefined;
    const onThreadsRefresh = (event: Event) => {
      const detail = (event as CustomEvent)?.detail ?? {};
      const kind = detail?.kind ?? detail?.type;
      if (kind === "delete") {
        const deletedThreadId = detail?.id ?? detail?.thread_id ?? detail?.threadId;
        if (deletedThreadId != null) {
          handleDeleteThreadStateSync(String(deletedThreadId));
        }
        return;
      }
      if (kind !== "refresh" && kind !== "import" && kind !== "create") return;
      void loadThreads({ reset: true });
    };
    window.addEventListener("cfy:threads:refresh", onThreadsRefresh as EventListener);
    return () => window.removeEventListener("cfy:threads:refresh", onThreadsRefresh as EventListener);
  }, [handleDeleteThreadStateSync, loadThreads]);

  React.useEffect(() => {
    if (typeof window === "undefined") return undefined;
    const onDraftThreadRequested = () => {
      void handleNewChat();
    };
    window.addEventListener("cfy:chat:new-draft", onDraftThreadRequested as EventListener);
    return () =>
      window.removeEventListener("cfy:chat:new-draft", onDraftThreadRequested as EventListener);
  }, [handleNewChat]);

  // Load once for the active canonical origin lens or ordinary project scope.
  // Keep `loadThreads` out of the dependency list because its identity changes
  // when unrelated thread state changes.
  React.useEffect(() => {
    invalidateThreadQuery();
    void loadThreads({ reset: true });
    // The query scope is the intentional trigger; `loadThreads` is recreated
    // by unrelated callback dependencies during normal state updates.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [invalidateThreadQuery, selectedOriginSystem, selectedProjectFilter]);

  const handleBranchThread = React.useCallback(
    async (threadId: number, options?: { title?: string }) => {
      if (!checkAuthGate(auth, "threads branch")) return;
      try {
        const payload = options?.title && options.title.trim().length
          ? { title: options.title.trim() }
          : {};
        const res = await api.post(`/chat/${threadId}/branch`, payload);
        const child = res?.data;
        const mapped = mapThreadRecord(child);
        if (!mapped || mapped.archivedAt) {
          return;
        }
        setThreads((prev) => {
          const filtered = prev.filter((t) => t.id !== mapped.id);
          return [mapped, ...filtered];
        });
        setActiveId(mapped.id);
        // No need to reload all threads
      } catch (err) {
        console.warn("[guardian] failed to branch thread", err);
      }
    },
    [auth, mapThreadRecord]
  );

  const handleArchiveThread = React.useCallback(
    async (threadId: number) => {
      if (!checkAuthGate(auth, "threads archive")) return;
      try {
        await api.patch(`/chat/${threadId}`, { archived: true });
        const idStr = String(threadId);
        setThreads((prev) => {
          const filtered = prev.filter((t) => t.id !== idStr);
          if (filtered.length === prev.length) {
            return prev;
          }
          // If we archived the active thread, switch to another
          if (activeId === idStr) {
             const next = filtered[0]?.id ?? null;
             setActiveId(next);
             if (next && typeof window !== "undefined") {
                window.history.pushState({}, "", `/chat/${next}`);
             }
          }
          return filtered;
        });
      } catch (err) {
        console.warn("[guardian] failed to archive thread", err);
      }
    },
    [activeId, auth]
  );

  const handleSelectThread = React.useCallback((id: string) => {
    updatePresentationLifecycle("conversation");
    setActiveId(id);
    if (sessionSpine && activeSessionTabId) {
      const selected = threads.find((thread) => thread.id === id);
      sessionSpine.tabSetThread(activeSessionTabId, id, selected?.title);
    }
    if (typeof window !== "undefined") {
      window.history.pushState({}, "", `/chat/${id}`);
      window.dispatchEvent(new PopStateEvent("popstate"));
    }
    if (!isDesktopLayout) {
      closeSidebar();
    }
  }, [
    activeSessionTabId,
    closeSidebar,
    isDesktopLayout,
    sessionSpine,
    threads,
    updatePresentationLifecycle,
  ]);


  // Never auto-select on list refresh. If selected thread disappears, clear it.
  React.useEffect(() => {
    if (!threadsLoaded || threadsHasMore || threadsLoadingMore || selectedProjectFilter != null) return;
    if (!activeId) return;
    if (threads.some((thread) => thread.id === activeId)) return;
    setActiveId(null);
  }, [
    threadsLoaded,
    threadsHasMore,
    threadsLoadingMore,
    selectedProjectFilter,
    activeId,
    threads,
  ]);

  React.useEffect(() => {
    const onPopstate = () => {
      const routeId = resolveRouteThreadId();
      if (!routeId) {
        setActiveId(null);
        return;
      }
      updatePresentationLifecycle("conversation");
      if (sessionSpine && activeSessionTabId && activeSessionTab?.threadId !== routeId) {
        sessionSpine.tabSetThread(activeSessionTabId, routeId);
      }
      setActiveId((prev) => (prev === routeId ? prev : routeId));
      if (threadsLoaded && !threads.some((t) => t.id === routeId)) {
        void loadThreads({ reset: true });
      }
    };
    if (typeof window !== "undefined") {
      window.addEventListener("popstate", onPopstate);
      return () => window.removeEventListener("popstate", onPopstate);
    }
  }, [activeSessionTab?.threadId, activeSessionTabId, loadThreads, resolveRouteThreadId,
    sessionSpine, threads, threadsLoaded, updatePresentationLifecycle]);

  const loadMoreThreads = React.useCallback(async () => {
    if (!threadsHasMore || threadsLoadingMore) {
      return;
    }
    await loadThreads({ reset: false });
  }, [loadThreads, threadsHasMore, threadsLoadingMore]);

  const activeThread = React.useMemo(() => {
    let found = threads.find((t) => t.id === activeId) || null;
    if (found) return found;
    return {
      // The sidebar page may omit the authoritative active thread. Let the
      // existing chat loader fetch that identity rather than presenting a draft.
      id: activeId ?? "temp",
      title: activeId && activeSessionTab?.threadId === activeId
        ? activeSessionTab.title || NEW_THREAD_TITLE
        : NEW_THREAD_TITLE,
      lastMessage: "",
      unread: 0,
      participants: [
        { id: "me", name: userName || "You" },
        { id: "bot", name: guardianName || "Guardian" },
      ],
      messages: [],
      projectId: selectedProjectId,
      projectName: selectedProjectName,
      lastInteractionAt: null,
    };
  }, [threads, activeId, activeSessionTab?.threadId, activeSessionTab?.title,
    userName, guardianName, selectedProjectId, selectedProjectName]);

  // AppShell unmounts this surface during Library visits. Keep the exact
  // owning spine for an explicit return, never a copy of the tab draft.
  React.useLayoutEffect(() => {
    if (!conversationOrigin) return;
    const projectId = sidebarSnapshot.activeThreadProjectId;
    const threadId = sidebarSnapshot.activeThreadId;
    conversationOrigin.current =
      sessionReady &&
      sessionSpine &&
      activeSessionTabId &&
      threadId &&
      projectId &&
      activeSessionTab?.threadId === String(threadId) &&
      (!selectedProjectId || Number(selectedProjectId) === projectId)
        ? {
            spine: sessionSpine,
            tabId: activeSessionTabId,
            threadId,
            projectId,
            title: activeThread.title,
          }
        : null;
  }, [
    conversationOrigin,
    sessionReady,
    sessionSpine,
    activeSessionTabId,
    activeSessionTab?.threadId,
    sidebarSnapshot,
    selectedProjectId,
    activeThread.title,
  ]);
  const returnOwner = documentReturn?.origin;
  const canReturn = returnOwner && sessionReady && sessionSpine === returnOwner.spine &&
    activeSessionTabId === returnOwner.tabId && activeSessionTab?.threadId === String(returnOwner.threadId) &&
    sidebarSnapshot.activeThreadId === returnOwner.threadId &&
    sidebarSnapshot.activeThreadProjectId === returnOwner.projectId &&
    (!selectedProjectId || Number(selectedProjectId) === returnOwner.projectId);
  // A filtered or reloading sidebar can temporarily omit the active
  // thread. Hide the action then. Retire it on a confirmed owner change.
  React.useLayoutEffect(() => {
    if (!documentReturn || !sessionReady || !activeSessionTab || !sessionSpine) return;
    const owner = documentReturn.origin;
    if (
      sessionSpine !== owner.spine ||
      activeSessionTabId !== owner.tabId ||
      activeSessionTab.threadId !== String(owner.threadId) ||
      (sidebarSnapshot.activeThreadId === owner.threadId &&
        sidebarSnapshot.activeThreadProjectId != null &&
        sidebarSnapshot.activeThreadProjectId !== owner.projectId)
    ) documentReturn.retire();
  }, [documentReturn, sessionReady, sessionSpine, activeSessionTab, activeSessionTabId, sidebarSnapshot]);

  const effectiveThreadIdForMenu = React.useMemo(() => {
    if (!activeThread || activeThread.id === "temp") return null;
    const n = Number(activeThread.id);
    return Number.isFinite(n) ? n : null;
  }, [activeThread]);

  const threadTitleForMenu = activeThread?.title ?? "";

  const handleNewChatImmediate = () => {
    void handleNewChat();
  };

  const handleSendMessage = async (
    text: string,
    options?: { threadIdOverride?: number }
  ) => {
    if (!activeId) return;
    const threadKey = activeId;
    const numericThreadId = Number(threadKey);
    const userMsgId = String(Math.random());
    const contextProjectIdRaw =
      selectedProjectId != null ? Number(selectedProjectId) : null;
    const contextProjectId = Number.isFinite(contextProjectIdRaw)
      ? contextProjectIdRaw
      : null;
    const userMsg: Message = {
      id: userMsgId,
      authorId: "me",
      authorName: userName,
      content: text,
      createdAt: Date.now(),
      status: "sending",
    };

    // Optimistic local update and title refinement for first message
    setThreads((prev) =>
      prev.map((t) => {
        if (t.id !== threadKey) return t;
        return {
          ...t,
          messages: [...t.messages, userMsg],
          lastInteractionAt: new Date().toISOString(),
        };
      })
    );

    if (!Number.isFinite(numericThreadId)) return;

    try {
      // Persist the message and then refresh the authoritative thread snapshot.
      const receipt = await api.post(`/chat/${numericThreadId}/messages`, {
        role: "user",
        content: text,
        metadata: isLikelyPrompt(text) ? { type: "prompt" } : undefined,
        project_id: contextProjectId ?? undefined,
      });

      if (isLikelyPrompt(text)) {
        void embedPrompt(text, "chat");
      }

      // Gated graph hook
      const ENABLE_NEO_GRAPH = false;
      if (ENABLE_NEO_GRAPH) {
        try {
          await api.post("/neo/graph-message", {
            role: "user",
            content: text,
            threadId: numericThreadId,
            userName,
            guardianName,
            source: "chat",
            tags: isLikelyPrompt(text) ? ["prompt"] : [],
          });
        } catch (err) {
          console.warn("[guardian] failed to graph user message", err);
        }
      }

      // Mark our optimistic message as sent
      setThreads((prev) =>
        prev.map((t) =>
          t.id === threadKey
            ? {
                ...t,
                messages: t.messages.map((m) =>
                  m.id === userMsgId ? { ...m, status: "sent" } : m
                ),
              }
            : t
        )
      );

      // A failed sidebar refresh cannot undo a persisted authored turn.
      const refresh = fetchChatThread(numericThreadId);
      const refreshed = question ? await refresh.catch(() => null) : await refresh;
      const authoritativeThread = refreshed?.thread;
      if (authoritativeThread) {
        const mapped = mapThreadRecord(authoritativeThread);
        if (mapped) {
          setThreads((prev) =>
            prev.map((thread) =>
              thread.id === mapped.id
                ? {
                    ...mapped,
                    messages: thread.messages,
                  }
                : thread
            )
          );
        }
      }
      const messageId = receipt?.data?.message?.id;
      return typeof messageId === "number" ? messageId : undefined;
    } catch (err) {
      console.warn("[guardian] failed to persist user message", err);
      const status = (err as any)?.response?.status;
      const payload = (err as any)?.response?.data ?? {};
      const errorCode = String(payload?.error ?? payload?.code ?? "")
        .trim()
        .toLowerCase();
      const detail = String(payload?.detail ?? payload?.message ?? "")
        .trim()
        .toLowerCase();
      const retryAfterRaw = Number(
        payload?.retry_after
          ?? (err as any)?.response?.headers?.["retry-after"]
          ?? 0
      );
      const retryAfterSeconds = Number.isFinite(retryAfterRaw)
        ? Math.max(0, Math.ceil(retryAfterRaw))
        : 0;

      // Surface per-thread turn lock errors as a friendly retry prompt.
      const isTurnInFlight =
        errorCode === "turn_in_flight"
        || detail.includes("turn_in_flight")
        || detail.includes("assistant is responding");

      const message = isTurnInFlight
        ? "One moment—finish the current reply first."
        : status === 429
          ? retryAfterSeconds > 0
            ? `Too many requests right now. Try again in ${retryAfterSeconds}s.`
            : "Too many requests right now. Please wait a moment and retry."
          : "Failed to send message.";
      throw new Error(message);
    }
  };

  const handleDraftThreadPersisted = React.useCallback(
    (
      threadId: number,
      title?: string,
      options?: { tabId?: TabId | null }
    ) => {
      const idStr = String(threadId);
      const nextTitle = (title || "").trim() || NEW_THREAD_TITLE;
      const targetTabId = options?.tabId ?? activeSessionTabId;
      const shouldPromoteVisibleTab =
        !targetTabId || targetTabId === activeSessionTabId;
      if (shouldPromoteVisibleTab) {
        updatePresentationLifecycle("conversation");
        if (guardianPresentationMode === "landing" && sidebarIntro == null && isDesktopLayout) {
          updateSidebarIntro("suppressed");
          setSidebarRevealAttention(true);
        }
        setActiveId(idStr);
      }
      setThreads((prev) => {
        const existing = prev.find((thread) => thread.id === idStr);
        if (existing) {
          return prev.map((thread) =>
            thread.id === idStr ? { ...thread, title: nextTitle } : thread
          );
        }
        const synthetic: Thread = {
          id: idStr,
          title: nextTitle,
          lastMessage: "",
          unread: 0,
          participants: [
            { id: "me", name: userName || "You" },
            { id: "bot", name: guardianName || "Guardian" },
          ],
          messages: [],
          projectId: selectedProjectId,
          projectName: selectedProjectName,
        };
        return [synthetic, ...prev];
      });
      if (sessionSpine && targetTabId) {
        sessionSpine.tabSetThread(targetTabId, idStr, nextTitle);
      }
      if (shouldPromoteVisibleTab && typeof window !== "undefined") {
        window.history.replaceState({}, "", `/chat/${idStr}`);
        window.dispatchEvent(new PopStateEvent("popstate"));
      }
      if (typeof window !== "undefined") {
        window.dispatchEvent(
          new CustomEvent("cfy:threads:refresh", {
            detail: { kind: "create", id: idStr },
          })
        );
      }
    },
    [
      activeSessionTabId,
      guardianPresentationMode,
      sidebarIntro,
      isDesktopLayout,
      updatePresentationLifecycle,
      updateSidebarIntro,
      guardianName,
      selectedProjectId,
      selectedProjectName,
      sessionSpine,
      userName,
    ]
  );

  // Mark active thread as read when it gains focus
  React.useEffect(() => {
    if (!activeId) return;
    setThreads((prev) => prev.map((t) => (t.id === activeId ? { ...t, unread: 0 } : t)));
  }, [activeId]);

  // React to live events to keep thread list fresh
  React.useEffect(() => {
    const offMessage = subscribe("message.created", (event) => {
      const payload = (event.data as any)?.data ?? event.data;
      console.info("[live] message.created", payload);
      if (String(payload?.role ?? "").trim().toLowerCase() === "assistant") {
        const assistantThreadId = Number(payload?.thread_id ?? payload?.threadId);
        if (Number.isFinite(assistantThreadId)) {
          setAssistantMessageRefresh((previous) => ({
            threadId: assistantThreadId,
            sequence: (previous?.sequence ?? 0) + 1,
          }));
        }
      }
      const rawId = payload?.thread_id ?? payload?.threadId ?? payload?.id;
      if (rawId == null) {
        return;
      }
      const threadId = String(rawId);
      const content =
        typeof payload?.content === "string"
          ? payload.content
          : typeof payload?.message === "string"
          ? payload.message
          : "";
      setThreads((prev) => {
        if (!prev.length) {
          // If we have no threads, we might need to load them
          void loadThreads({ reset: true });
          return prev;
        }
        const idx = prev.findIndex((t) => t.id === threadId);
        if (idx === -1) {
          // New thread we don't know about? Load to be safe, or ignore
          void loadThreads({ reset: true });
          return prev;
        }
        const target = prev[idx];
        const unread = threadId === activeId ? 0 : (target.unread ?? 0) + 1;
        const updated: Thread = {
          ...target,
          lastMessage: content || target.lastMessage,
          lastInteractionAt: new Date().toISOString(),
          unread,
        };
        const shouldMove = idx > 0;
        if (!shouldMove && sameThreadSnapshot(target, updated)) {
          return prev;
        }
        const next = prev.slice();
        next.splice(idx, 1);
        next.unshift(updated);
        return next;
      });
    });

    const offThreadUpdated = subscribe("thread.updated", (event) => {
      const payload = (event.data as any)?.data ?? event.data;
      console.info("[live] thread.updated", payload);
      // Update local state instead of full reload
      const threadPayload = payload?.thread ?? payload;
      const tid = threadPayload?.id ?? threadPayload?.thread_id ?? payload?.thread_id;
      if (!tid) return;
      const idStr = String(tid);
      setThreads((prev) => {
        let touched = false;
        const next = prev.map((t) => {
          if (t.id !== idStr) return t;
          const updated = {
            ...t,
            title: threadPayload?.title ?? t.title,
            projectId: threadPayload?.project_id ?? threadPayload?.projectId ?? t.projectId,
            projectName:
              threadPayload?.project_name ?? threadPayload?.projectName ?? t.projectName,
            lastInteractionAt:
              threadPayload?.last_interaction_at ?? threadPayload?.lastInteractionAt ?? t.lastInteractionAt,
            archivedAt: threadPayload?.archived_at ?? threadPayload?.archivedAt ?? t.archivedAt,
            threadConfig: normalizeThreadConfig(
              threadPayload?.thread_config ??
                threadPayload?.threadConfig ??
                t.threadConfig
            ),
          };
          if (!sameThreadSnapshot(t, updated)) {
            touched = true;
          }
          return updated;
        });
        return touched ? next : prev;
      });
    });

    const offThreadMoved = subscribe("thread.moved", (event) => {
      const payload = (event.data as any)?.data ?? event.data;
      console.info("[live] thread.moved", payload);
      const threadPayload = payload?.thread ?? payload;
      const tid = threadPayload?.id ?? threadPayload?.thread_id ?? payload?.thread_id;
      if (!tid) return;
      const idStr = String(tid);
      setThreads((prev) => {
        let touched = false;
        const next = prev.map((t) => {
          if (t.id !== idStr) return t;
          const updated = {
            ...t,
            projectId:
              threadPayload?.project_id ?? threadPayload?.projectId ?? t.projectId,
            projectName:
              threadPayload?.project_name ?? threadPayload?.projectName ?? t.projectName,
            lastInteractionAt:
              threadPayload?.last_interaction_at ?? threadPayload?.lastInteractionAt ?? t.lastInteractionAt,
          };
          if (!sameThreadSnapshot(t, updated)) {
            touched = true;
          }
          return updated;
        });
        return touched ? next : prev;
      });
    });

    const offProfileSwitched = subscribe("thread.profile.switched", (event) => {
      const payload = (event.data as any)?.data ?? event.data;
      const tid = payload?.thread_id ?? payload?.threadId;
      if (!tid) return;
      const idStr = String(tid);
      const activeProfileId =
        payload?.active_profile_id ?? payload?.activeProfileId ?? null;
      const providerOverride =
        payload?.provider_override ?? payload?.providerOverride ?? null;
      const modelOverride =
        payload?.model_override ?? payload?.modelOverride ?? null;
      setThreads((prev) =>
        prev.map((thread) =>
          thread.id !== idStr
            ? thread
            : {
                ...thread,
                activeProfileId:
                  activeProfileId != null ? String(activeProfileId) : null,
                providerOverride:
                  providerOverride != null ? String(providerOverride) : null,
                modelOverride:
                  modelOverride != null ? String(modelOverride) : null,
              }
        )
      );
    });

    const offThreadCreated = subscribe("thread.created", (event) => {
      const payload = (event.data as any)?.data ?? event.data;
      console.info("[live] thread.created", payload);
      // Insert new thread at top
      const mapped = mapThreadRecord(payload);
      if (mapped) {
          setThreads(prev => {
              if (prev.some(t => t.id === mapped.id)) return prev;
              return [mapped, ...prev];
          });
      } else {
          void loadThreads({ reset: true });
      }
    });

    const offThreadBranched = subscribe("thread.branch", (event) => {
      const payload = (event.data as any)?.child ?? event.data;
      console.info("[live] thread.branch", payload);
      const mapped = mapThreadRecord(payload);
      if (mapped) {
          setThreads((prev) => {
            if (prev.some((t) => t.id === mapped.id)) return prev;
            return [mapped, ...prev];
          });
      } else {
          void loadThreads({ reset: true });
      }
    });

    const offThreadArchived = subscribe("thread.archived", (event) => {
      const payload = (event.data as any)?.thread ?? event.data;
      console.info("[live] thread.archived", payload);
      const tid = payload?.id;
      if (tid) {
          setThreads((prev) => {
            const next = prev.filter((t) => t.id !== String(tid));
            return next.length === prev.length ? prev : next;
          });
      } else {
          void loadThreads({ reset: true });
      }
    });

    return () => {
      offMessage();
      offThreadUpdated();
      offThreadMoved();
      offProfileSwitched();
      offThreadCreated();
      offThreadBranched();
      offThreadArchived();
    };
  }, [subscribe, loadThreads, activeId, mapThreadRecord]);

  const sidebarSurfaceStyle = useMemo(
    () => ({
      background: "var(--panel-bg)",
      borderRight: "1px solid var(--panel-border)",
    }),
    []
  );
  const chatSurfaceStyle = useMemo(
    () => (isPromptFirstStart ? {} : { background: "var(--panel-bg)" }),
    [isPromptFirstStart]
  );

  const providerStateToken = useMemo(
    () => normalizeProviderRuntimeState(providerRuntimeState),
    [providerRuntimeState]
  );
  const providerBlocksChat =
    providerStateToken === PROVIDER_RUNTIME_STATES.MODEL_WARMING ||
    providerStateToken === PROVIDER_RUNTIME_STATES.ERROR;
  const chatDisabled = (!isDesktopLayout && isSidebarOpen) || providerBlocksChat;
  const showWorkspacePreview = workspaceOpen && activeWorkspaceDoc != null;

  const sidebarWrapperClass = "relative flex h-full min-h-0 shrink-0 basis-[clamp(300px,24vw,360px)]";

  // Extract prelude toolbar and runtime notices for compact mobile header
  const preludeParts = React.useMemo(() => {
    if (!frameFirstMobile || !mobileFramePrelude) return { toolbar: null, notices: null };
    const element = mobileFramePrelude as React.ReactElement | null;
    if (!element || !React.isValidElement(element)) return { toolbar: null, notices: null };
    const children = React.Children.toArray(element.props.children ?? []) as React.ReactNode[];
    // First child is the toolbar div (role="toolbar"), rest are runtime/live-update notices
    const toolbar = children[0] ?? null;
    const notices = children.length > 1 ? children.slice(1) : null;
    return { toolbar, notices };
  }, [frameFirstMobile, mobileFramePrelude]);

  const mobileOverlay = isMobileOverlayActive ? (
    <MobileAppSidebarDrawer
      isOpen
      onClose={closeSidebar}
      isApplicationNavigationExpanded={isApplicationNavigationExpanded}
      onApplicationNavigationExpandedChange={(expanded) =>
        onApplicationNavigationExpandedChange?.(expanded)
      }
      activeApplicationView={activeApplicationView}
      applicationDestinations={applicationDestinations}
      onNavigateApplicationView={(nextView) =>
        onNavigateApplicationView?.(nextView)
      }
      returnFocusRef={mobileSidebarTriggerRef}
      wallpaperUrl={renderableWallpaperUrl}
      presentation={browserFocused && allowDockedSidebar !== false ? "shelf" : "modal"}
      pinned={browserFocused && focusedSidebarPinned}
      onPinnedChange={onFocusedSidebarPinnedChange}
      onShelfPointerLeave={browserFocused && !focusedSidebarPinned ? closeSidebar : undefined}
      shellStyle={browserFocused ? focusedShelfStyle : undefined}
    >
      <SidebarRoot
        threads={threads}
        activeId={activeId}
        onSelect={handleSelectThread}
        onNewChat={handleNewChatImmediate}
        projectId={selectedProjectId}
        projectName={selectedProjectName}
        onProjectChange={handleSelectedProjectChange}
        originSystem={selectedOriginSystem}
        onOriginSystemChange={handleSelectedOriginSystemChange}
        projectCache={projectCache}
        persistence={{ projectStorageKey }}
        hasMoreThreads={threadsHasMore}
        loadingMoreThreads={threadsLoadingMore}
        onLoadMoreThreads={loadMoreThreads}
        onBeforeDeleteThread={handleBeforeDeleteThread}
        onDeleteThread={handleDeleteThread}
      />
    </MobileAppSidebarDrawer>
  ) : null;

  return (
    <>
      {mobileOverlay}
      <div
        className={clsx(
          "relative h-full w-full min-h-0 overflow-hidden box-border items-stretch mx-auto",
          isPhoneShell ? "flex flex-col" : "grid"
        )}
        data-guardian-layout={guardianLayoutMode}
        data-shell-profile={mobileShellProfile.shellMode}
        data-guardian-frame-shell={
          frameFirstMobile ? "frame-first" : "standard"
        }
        aria-hidden={isMobileOverlayActive ? true : undefined}
        inert={isMobileOverlayActive ? true : undefined}
        style={{
          maxWidth: mobileShellProfile.guardian.frameMaxWidth,
          gridTemplateColumns:
            !isPhoneShell && isDesktopLayout && isSidebarOpen
              ? sidebarDivider ? `${sidebarWidth}px 12px minmax(0, 1fr)` : "clamp(300px, 24vw, 360px) minmax(0, 1fr)"
              : "1fr",
          gap: sidebarDivider ? 0 : "var(--gutter)",
          padding: "0px",
          boxSizing: "border-box",
          transition: sidebarDivider || isPhoneShell
            ? undefined
            : "grid-template-columns 0.2s ease-out",
        }}
      >
        {imprintZero.proposal && (
          <ImprintZeroToast
            proposal={imprintZero.proposal}
            onAccept={(override) => imprintZero.accept(override)}
            onReject={() => imprintZero.reject()}
            onEditAccept={(text) => imprintZero.accept(text)}
          />
        )}

        {/* Sidebar */}
        {isDesktopLayout && (
          <div
            className={clsx(
              "h-full w-full min-h-0 overflow-hidden box-border",
              sidebarWrapperClass,
              !isSidebarOpen && "hidden"
            )}
            style={{ gridColumn: "1", gridRow: "1" }}
            aria-hidden={!isSidebarOpen || undefined}
          >
            <div className="absolute inset-0 -z-10 overflow-hidden rounded-[var(--card-radius)] pointer-events-none">
              <RefractiveGlassCard
                wallpaperUrl={renderableWallpaperUrl}
                className="h-full w-full rounded-[var(--card-radius)]"
                style={{ background: "transparent", border: "none" }}
                intensity={0.006}
                aberration={0}
              />
            </div>
            <div
              data-layer="panel-shell"
              className="flex h-full w-full min-h-0 min-w-0 flex-col box-border"
            >
              <PanelShell surfaceStyle={sidebarSurfaceStyle}>
                <SidebarRoot
                  threads={threads}
                  activeId={activeId}
                  onSelect={handleSelectThread}
                  onNewChat={handleNewChatImmediate}
                  projectId={selectedProjectId}
                  projectName={selectedProjectName}
                  onProjectChange={handleSelectedProjectChange}
                  originSystem={selectedOriginSystem}
                  onOriginSystemChange={handleSelectedOriginSystemChange}
                  projectCache={projectCache}
                  persistence={{ projectStorageKey }}
                  hasMoreThreads={threadsHasMore}
                  loadingMoreThreads={threadsLoadingMore}
                  onLoadMoreThreads={loadMoreThreads}
                  onBeforeDeleteThread={handleBeforeDeleteThread}
                  onDeleteThread={handleDeleteThread}
                />
              </PanelShell>
            </div>
          </div>
        )}
        {/* Chat Panel */}
        {isDesktopLayout && isSidebarOpen && sidebarDivider}
        <div
          data-primary-pane="chat"
          data-testid="guardian-primary-frame"
          data-frame-owner={frameFirstMobile ? "mobile-guardian" : "guardian"}
          className="flex h-full w-full min-h-0 overflow-hidden flex-col box-border"
          style={{
            gridColumn: isDesktopLayout && isSidebarOpen ? (sidebarDivider ? "3" : "2") : "1",
            gridRow: "1",
          }}
        >
          <PanelShell
            className="h-full w-full min-h-0 overflow-hidden box-border rounded-[var(--card-radius)]"
            surfaceStyle={chatSurfaceStyle}
            disabled={chatDisabled}
            transparent={isPromptFirstStart}
          >
            <div className="flex h-full min-h-0 overflow-hidden flex-col">
              {frameFirstMobile && (
                <>
                  {/* Compact two-control mobile Guardian header */}
                  <div
                    data-testid="guardian-mobile-compact-header"
                    className="flex shrink-0 items-center justify-between gap-[var(--card-pad)] px-[var(--card-pad)] py-2"
                    style={{
                      borderBlockEnd: "var(--frame) solid var(--panel-border)",
                    }}
                  >
                    {/* Left: sidebar control */}
                    <button
                      ref={mobileSidebarTriggerRef}
                      type="button"
                      className="icon-inline shrink-0"
                      aria-label={isSidebarOpen ? "Hide sidebar" : "Show sidebar"}
                      onClick={toggleSidebar}
                      style={{
                        borderRadius: "var(--radius-micro)",
                        ...getMobileNavigationControlStyle(true, { square: true }),
                      }}
                    >
                      <ChevronRight
                        aria-hidden="true"
                        className={`h-[calc(var(--radius-micro)*2)] w-[calc(var(--radius-micro)*2)] transition-transform duration-200 ${
                          isSidebarOpen ? "rotate-180" : ""
                        }`}
                      />
                    </button>

                    {/* Right: Guardian tools menu */}
                    <DropdownMenu open={mobileToolsMenuOpen} onOpenChange={setMobileToolsMenuOpen}>
                      <DropdownMenuTrigger asChild>
                        <button
                          ref={mobileToolsMenuOpenerRef}
                          type="button"
                          className="icon-inline shrink-0"
                          aria-label="Open Guardian tools"
                          style={{
                            borderRadius: "var(--radius-micro)",
                            ...getMobileNavigationControlStyle(true, { square: true }),
                          }}
                          data-testid="guardian-mobile-tools-trigger"
                        >
                          <Menu
                            aria-hidden="true"
                            className="h-[calc(var(--radius-micro)*2)] w-[calc(var(--radius-micro)*2)]"
                          />
                        </button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent
                        align="end"
                        className="min-w-[200px]"
                        onClick={(e) => {
                          // Close the menu when any button inside is clicked (for prelude toolbar buttons)
                          const target = e.target as HTMLElement;
                          if (target.closest('button')) {
                            // Delay to let the button's own handler fire first
                            window.setTimeout(() => closeMobileToolsMenu(), 0);
                          }
                        }}
                      >
                        {/* Conversation group */}
                        <DropdownMenuItem
                          onClick={() => {
                            handleNewChatImmediate();
                            closeMobileToolsMenu();
                          }}
                          data-testid="guardian-mobile-tools-new-thread"
                        >
                          New thread
                        </DropdownMenuItem>

                        {/* Pre-existing utility actions from the AppShell prelude toolbar */}
                        {preludeParts.toolbar}

                        {/* Thread-level actions from GuardianChat headerActions */}
                        <DropdownMenuItem
                          onClick={async () => {
                            closeMobileToolsMenu();
                            if (effectiveThreadIdForMenu == null) {
                              alert("Thread is not persisted yet");
                              return;
                            }
                            const next = window.prompt("Rename thread", threadTitleForMenu || "");
                            const title = next?.trim();
                            if (!title || title === threadTitleForMenu) return;
                            try {
                              await api.patch(`/chat/${effectiveThreadIdForMenu}`, { title });
                              window.dispatchEvent(new CustomEvent("cfy:threads:refresh", { detail: { kind: "rename", id: String(effectiveThreadIdForMenu), title } }));
                            } catch (e) {
                              console.warn(e);
                              alert("Rename failed.");
                            }
                          }}
                        >
                          Rename Thread
                        </DropdownMenuItem>
                        <DropdownMenuItem
                          onClick={() => {
                            closeMobileToolsMenu();
                            if (effectiveThreadIdForMenu == null) {
                              alert("Thread is not persisted yet");
                              return;
                            }
                            void handleBranchThread(effectiveThreadIdForMenu);
                          }}
                        >
                          Branch Thread
                        </DropdownMenuItem>
                        <DropdownMenuItem
                          onClick={() => {
                            closeMobileToolsMenu();
                            if (effectiveThreadIdForMenu == null) {
                              alert("Thread is not persisted yet");
                              return;
                            }
                            if (!window.confirm("Archive this thread? It will be hidden from the sidebar.")) return;
                            void handleArchiveThread(effectiveThreadIdForMenu);
                          }}
                        >
                          Archive Thread
                        </DropdownMenuItem>
                        <DropdownMenuItem
                          onClick={() => {
                            closeMobileToolsMenu();
                            if (effectiveThreadIdForMenu == null) {
                              alert("Thread is not persisted yet");
                              return;
                            }
                            if (!window.confirm("Delete this thread? This cannot be undone.")) return;
                            void api.delete(`/chat/${effectiveThreadIdForMenu}`).then(() => {
                              window.dispatchEvent(new CustomEvent("cfy:threads:refresh", { detail: { kind: "delete", id: String(effectiveThreadIdForMenu) } }));
                            }).catch((e: any) => {
                              console.warn(e);
                              alert("Delete failed. Please try again.");
                            });
                          }}
                        >
                          Delete Thread
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </div>

                  {/* Runtime / auth truth notices remain outside the utility menu */}
                  {preludeParts.notices}
                </>
              )}
              {!frameFirstMobile && mobileFramePrelude}
              <PromptLibraryPortal />
              <PromptCostIndicator summary={imprintZero.status?.system_prompt_meta} />
              {auth.ready && auth.status === "unauthenticated" && (
                !isTauriRuntime() && getRuntimeConfigSync().authMode === "remote" ? (
                  <div
                    className={`${authSignInSurface} mx-4 mt-3 flex flex-col gap-3 rounded-lg border p-3 text-sm sm:flex-row sm:items-center sm:justify-between`}
                    style={{ borderColor: "var(--panel-border)" }}
                  >
                    <div className="flex min-w-0 items-start gap-2.5">
                      <Lock aria-hidden="true" size={18} className="mt-0.5 shrink-0" />
                      <div>
                        <p className="font-semibold">Authentication required.</p>
                        <p className="mt-0.5">Sign in to continue in Guardian.</p>
                      </div>
                    </div>
                    <AuthSignInAction className="shrink-0">Sign in</AuthSignInAction>
                  </div>
                ) : (
                  <div
                    className="mx-4 mt-3 rounded-lg border px-3 py-2 text-xs"
                    style={{ borderColor: "var(--panel-border)", color: "var(--text)" }}
                  >
                    <div>Authentication required.</div>
                    {formatDesktopAuthDiagnostics().length ? (
                      <div className="mt-1 space-y-0.5 text-[11px] leading-5 text-[color:var(--muted)]">
                        {formatDesktopAuthDiagnostics().map((line) => (
                          <div key={line}>{line}</div>
                        ))}
                      </div>
                    ) : (
                      <div className="mt-1 text-[11px] leading-5 text-[color:var(--muted)]">
                        Sign in or provide a dev key in local development.
                      </div>
                    )}
                  </div>
                )
              )}
              {showWorkspacePreview && (
                <div className="absolute inset-0 z-[110] pointer-events-auto">
                  <div className="absolute right-0 top-0 h-full w-[min(420px,90vw)] bg-black/50 backdrop-blur-md border-l border-white/10 shadow-2xl overflow-hidden">
                    <div className="flex items-center justify-between px-4 py-2 border-b border-white/10">
                      <div className="text-sm font-semibold text-white">Workspace</div>
                      <button
                        onClick={onWorkspaceClose}
                        className="text-white/70 hover:text-white"
                      >
                        ×
                      </button>
                    </div>
                    <div className="h-[calc(100%-42px)] overflow-auto">
                      <WorkspacePane
                        activeDoc={activeWorkspaceDoc}
                        onOpenInThread={onWorkspaceOpenInThread}
                      />
                    </div>
                  </div>
                </div>
              )}
              <div className="flex-1 min-h-0 min-w-0 overflow-hidden flex flex-col">
                <GuardianChat
                  guardianName={guardianName}
                  userName={userName}
                  userProfession={userProfession}
                  prefill={prefill}
                  onPrefillConsumed={onPrefillConsumed}
                  question={question}
                  onReturnToDocument={canReturn ? documentReturn?.open : undefined}
                  pendingDocumentTiles={pendingDocumentTiles}
                  onPendingDocumentTilesConsumed={onPendingDocumentTilesConsumed}
                  onWorkspaceToggle={onWorkspaceToggle}
                  workspaceOpen={workspaceOpen}
                  providerRuntimeState={providerRuntimeState}
                  runtimeHealth={runtimeHealth}
                  activeThread={activeThread}
                  assistantMessageRefresh={assistantMessageRefresh}
                  workspaceProjectId={selectedProjectId}
                  workspaceProjectName={selectedProjectName}
                  projectOptions={projectCache.projectList}
                  onComposerProjectChange={handleSelectedProjectChange}
                  onSendMessage={handleSendMessage}
                  onThreadPersisted={handleDraftThreadPersisted}
                  onNewChat={handleNewChatImmediate}
                  onBranchThread={handleBranchThread}
                  onArchiveThread={handleArchiveThread}
                  onSidebarToggle={toggleSidebar}
                  isSidebarVisible={isSidebarOpen}
                  sidebarRevealAttention={isDesktopLayout && sidebarRevealAttention}
                  presentationMode={guardianPresentationMode}
                  sessionTabs={sessionRail.tabs}
                  activeSessionTabId={activeSessionTabId}
                  activeProviderId={activeSessionProviderId}
                  activeModelId={activeSessionModelId}
                  activeInferenceMode={activeSessionInferenceMode}
                  activeDraft={activeSessionDraftSeed}
                  onSessionTabActivate={handleSessionTabActivate}
                  onSessionTabClose={handleSessionTabClose}
                  onSessionTabOpen={handleSessionTabOpen}
                  onSessionProviderChange={handleSessionProviderChange}
                  onSessionModelChange={handleSessionModelChange}
                  onSessionInferenceModeChange={
                    handleSessionInferenceModeChange
                  }
                  onSessionDraftChange={handleSessionDraftChange}
                  onBack={() => {
                    setActiveId(null);
                    if (sessionSpine && activeSessionTabId) {
                      sessionSpine.tabSetThread(activeSessionTabId, undefined, NEW_THREAD_TITLE);
                    }
                    if (typeof window !== "undefined") {
                      window.history.pushState({}, "", "/guardian");
                    }
                  }}
                  bare
                  compactMobileHeader={frameFirstMobile}
                  compactMobile={frameFirstMobile}
                />
              </div>
            </div>
          </PanelShell>
        </div>
      </div>
    </>
  );
}

// Inline Prompt Library popover mounted within chat panel
function PromptLibraryPortal() {
  const [open, setOpen] = React.useState(false);
  const [items, setItems] = React.useState<Array<{ text: string; ts?: number; title?: string; category?: string; tags?: string[]; pinned?: boolean }>>([]);
  const [query, setQuery] = React.useState("");

  React.useEffect(() => {
    const onToggle = () => {
      try {
        const raw = localStorage.getItem('cfy.prompts');
        const arr = raw ? JSON.parse(raw) : [];
        if (Array.isArray(arr)) setItems(arr);
      } catch {}
      setOpen(true);
    };
    window.addEventListener('cfy:workspace:togglePromptLibrary', onToggle);
    return () => window.removeEventListener('cfy:workspace:togglePromptLibrary', onToggle);
  }, []);

  function persist(next: typeof items) {
    setItems(next);
    try { localStorage.setItem('cfy.prompts', JSON.stringify(next)); } catch {}
  }

  function togglePin(idx: number) {
    const next = items.slice();
    next[idx] = { ...next[idx], pinned: !next[idx]?.pinned };
    persist(next);
  }

  function editItem(idx: number) {
    const cur = items[idx];
    const title = window.prompt('Title', cur.title || '') ?? cur.title;
    const category = window.prompt('Category', cur.category || '') ?? cur.category;
    const tagsRaw = window.prompt('Tags (comma-separated)', (cur.tags || []).join(', ')) ?? (cur.tags || []).join(',');
    const text = window.prompt('Prompt text', cur.text) ?? cur.text;
    const next = items.slice();
    next[idx] = { ...cur, title: title || undefined, category: category || undefined, tags: (tagsRaw || '').split(',').map(s => s.trim()).filter(Boolean), text };
    persist(next);
  }

  function removeItem(idx: number) {
    const next = items.slice();
    next.splice(idx, 1);
    persist(next);
  }

  function exportJSON() {
    try {
      const txt = JSON.stringify(items, null, 2);
      navigator.clipboard?.writeText(txt);
      window.dispatchEvent(new CustomEvent('cfy:toast', { detail: { message: 'Prompt library copied to clipboard' } }));
    } catch {}
  }

  async function importJSON() {
    const txt = window.prompt('Paste prompt library JSON');
    if (!txt) return;
    try {
      const arr = JSON.parse(txt);
      if (Array.isArray(arr)) persist(arr);
    } catch {
      alert('Invalid JSON');
    }
  }

  if (!open) return null;
  const filtered = items.filter(it => {
    if (!query.trim()) return true;
    const q = query.toLowerCase();
    const hay = [it.text, it.title, it.category, ...(it.tags || [])].filter(Boolean).join(' ').toLowerCase();
    return hay.includes(q);
  });
  const pinned = filtered.filter(i => i.pinned);
  const unpinned = filtered.filter(i => !i.pinned);
  const categories = Array.from(new Set(unpinned.map(i => i.category).filter(Boolean))) as string[];
  return (
    <div className="absolute inset-0 z-[120] pointer-events-none" aria-hidden={!open}>
      <div className="absolute bottom-20 right-6 w-[min(520px,96vw)] max-h-[50vh] overflow-hidden rounded-[var(--card-radius)] border pointer-events-auto"
           style={{ background: "var(--panel-bg)", borderColor: "var(--panel-border)", boxShadow: "0 14px 34px rgba(0,0,0,0.35)" }}>
        <div className="flex items-center justify-between gap-2 px-3 py-2 border-b" style={{ borderColor: "var(--panel-border)" }}>
          <div className="text-sm font-semibold" style={{ color: "var(--text)" }}>Prompt Library</div>
          <div className="flex items-center gap-2">
            <input
              type="search"
              placeholder="Search prompts…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="h-7 rounded-md px-2 text-xs border"
              style={{ background: "transparent", color: "var(--text)", borderColor: "var(--panel-border)" }}
            />
            <button type="button" className="text-xs underline" onClick={exportJSON}>Export</button>
            <button type="button" className="text-xs underline" onClick={importJSON}>Import</button>
            <button type="button" className="icon-inline" aria-label="Close" onClick={() => setOpen(false)}>×</button>
          </div>
        </div>
        <div className="max-h-[40vh] overflow-auto" style={{ borderColor: "var(--panel-border)" }}>
          {filtered.length === 0 ? (
            <div className="px-3 py-2 text-xs opacity-70" style={{ color: "var(--muted)" }}>No prompts yet. Send some prompts to build your library.</div>
          ) : (
            <div className="divide-y" style={{ borderColor: "var(--panel-border)" }}>
              {pinned.length > 0 && (
                <div>
                  <div className="px-3 py-1 text-[11px] uppercase opacity-70" style={{ color: "var(--muted)" }}>Pinned</div>
                  {pinned.map((it, idx) => (
                    <PromptRow key={`pinned-${idx}`} it={it} idx={idx} onUse={(t) => { window.dispatchEvent(new CustomEvent('cfy:composer:prefill', { detail: { text: t } })); setOpen(false); }} onPin={togglePin} onEdit={editItem} onRemove={removeItem} />
                  ))}
                </div>
              )}
              {categories.length > 0 && categories.map((cat) => (
                <div key={cat || 'uncat'}>
                  <div className="px-3 py-1 text-[11px] uppercase opacity-70" style={{ color: "var(--muted)" }}>{cat || 'Uncategorized'}</div>
                  {unpinned.filter(i => (i.category || '') === cat).map((it, idx) => (
                    <PromptRow key={`${cat}-${idx}`} it={it} idx={items.indexOf(it)} onUse={(t) => { window.dispatchEvent(new CustomEvent('cfy:composer:prefill', { detail: { text: t } })); setOpen(false); }} onPin={togglePin} onEdit={editItem} onRemove={removeItem} />
                  ))}
                </div>
              ))}
              {categories.length === 0 && unpinned.length > 0 && (
                <div>
                  {unpinned.map((it, idx) => (
                    <PromptRow key={`plain-${idx}`} it={it} idx={items.indexOf(it)} onUse={(t) => { window.dispatchEvent(new CustomEvent('cfy:composer:prefill', { detail: { text: t } })); setOpen(false); }} onPin={togglePin} onEdit={editItem} onRemove={removeItem} />
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function PromptRow({ it, idx, onUse, onPin, onEdit, onRemove }: { it: { text: string; ts?: number; title?: string; category?: string; tags?: string[]; pinned?: boolean }; idx: number; onUse: (t: string) => void; onPin: (idx: number) => void; onEdit: (idx: number) => void; onRemove: (idx: number) => void; }) {
  return (
    <div className="px-3 py-2 text-sm hover:bg-white/5 select-text">
      <div className="flex items-start gap-2">
        <button type="button" className="text-xs underline shrink-0" onClick={() => onPin(idx)}>{it.pinned ? 'Unpin' : 'Pin'}</button>
        <div className="flex-1 cursor-pointer" title="Double‑click to use" onDoubleClick={() => onUse(it.text)}>
          {it.title && <div className="font-semibold truncate" style={{ color: "var(--text)" }}>{it.title}</div>}
          <div className="truncate" style={{ color: "var(--text)" }}>{it.text}</div>
          <div className="text-[10px] opacity-60 flex items-center gap-2" style={{ color: "var(--muted)" }}>
            {it.category && <span>#{it.category}</span>}
            {(it.tags && it.tags.length > 0) && <span>{it.tags.map(t => `#${t}`).join(' ')}</span>}
            {it.ts && <span>{new Date(it.ts).toLocaleString()}</span>}
          </div>
        </div>
        <div className="shrink-0 flex items-center gap-2">
          <button type="button" className="text-xs underline" onClick={() => onEdit(idx)}>Edit</button>
          <button type="button" className="text-xs underline" onClick={() => onRemove(idx)}>Remove</button>
        </div>
      </div>
    </div>
  );
}
