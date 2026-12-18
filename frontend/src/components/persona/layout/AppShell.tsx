import GuardianChatWindow, { type GuardianWindowMode } from "./GuardianChatWindow";
import { usePrimaryCanvas } from "./usePrimaryCanvas";
import { allocatePanels, DockedPanelDivider, SIDE_MIN, WORK_MIN, CHAT_MIN, DIVIDER } from "./DockedPanelDivider";
import PersonalSetupCard from "@/components/bootstrap/PersonalSetupCard";
import { BOOTSTRAP_CONTRACT_VERSION, BootstrapWorkflow, BootstrapHumanAction } from "@/contracts/bootstrapReadiness.generated";
import OnboardingProvider from "@/features/onboarding/OnboardingProvider";
/**
 * AppShell projects responsive layout and active material colors.
 * Static desktop geometry is injected by the canonical theme registry.
 */
import api, { buildChatThreadsPath, fetchChatThread } from "@/lib/api";
import { ChevronRight, PanelsTopLeft, Settings2 } from "lucide-react";
import React, { PropsWithChildren, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { toRgba, useBackdropLuminance } from "@/theme/backdropLuminance";
import { ComposerGlassContext } from "@/features/chat/components/LandingComposerGlass";
import { GreetingBackdropContext } from "@/features/chat/components/LandingGreeting";
import {
  onReducedTransparencyChange,
  prefersReducedTransparency,
  resolveGlassMaterial,
  type GlassTreatment,
} from "@/theme/glassTreatment";

// Global font injection for Apple system font
if (typeof window !== "undefined") {
  document.documentElement.style.fontFamily =
    'SF Pro Display, SF Pro Icons, Apple System, BlinkMacSystemFont, ".SFNSDisplay-Regular", "Helvetica Neue", Helvetica, Arial, sans-serif';
}
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import FrameCard from "@/components/surface/FrameCard";
import RefractiveGlassCard from "@/components/ui/RefractiveGlassCard";
import GuardianChat from "@/features/chat/GuardianChat";
import DashboardView from "@/components/dashboard/DashboardView";
import SettingsView from "@/features/settings/SettingsView";
import { accountPresentation, useAccountPresentationSession } from "@/features/settings/accountPresentation";
import ConfigurationInspectorView from "@/features/configurationInspector/ConfigurationInspectorView";
import type { ConfigurationSnapshot } from "@/features/configurationInspector/contracts";
import { SETTINGS_DENSITY } from "@/features/settings/settingsDensityContract";
import PersonaStudioPage from "@/features/personaStudio/PersonaStudioPage";
import TtsConsoleLauncher from "@/features/ttsConsole/TtsConsoleLauncher";
import ContactsLauncher from "@/features/contacts/ContactsLauncher";
import ResponsiveUtilityActions from "./ResponsiveUtilityActions";
import FloatingConversation from "@/features/contacts/FloatingConversation";
import { usePeopleMessagingState } from "@/features/contacts/usePeopleMessagingState";
import FlowBuilderPage from "@/features/flowBuilder/FlowBuilderPage";
import ErrorBoundary from "@/components/ErrorBoundary";
import DocumentsView from "@/components/documents/DocumentsView";
import FocusedDocumentView, { type Visit } from "@/features/workspace/components/FocusedDocumentView";
import { getRuntimeConfigVersion, subscribeRuntimeConfigState } from "@/lib/runtimeConfig";
import LibraryView, { type LibraryOrigin } from "@/components/library/LibraryView";
import SidebarRoot from "@/components/sidebar/SidebarRoot";
import { documentAccess, type QuestionSelection } from "@/features/workspace/structuredDocument";
import GuardianChatWithSidebar, { type ConversationOrigin } from "@/components/persona/layout/GuardianChatWithSidebar";
import MobileAppSidebarDrawer from "@/components/persona/layout/MobileAppSidebarDrawer";
import SystemStatusIndicator, {
  type SystemStatusIssue,
  type SystemStatusRow,
  type SystemStatusTone,
} from "@/components/persona/layout/SystemStatusIndicator";
import UnifiedDesktopCompositor, { type BrowserPresentation } from "@/components/persona/layout/UnifiedDesktopCompositor";
import {
  MOBILE_MOTION,
  getMobileWorkspaceMotionState,
} from "@/components/persona/layout/mobileMotionContract";
import WorkspaceDrawer from "@/features/workspace/components/WorkspaceDrawer";
import type { WorkspaceSelection } from "@/features/workspace/workspaceSelection";
import { useBreakpoint } from "./useBreakpoint";
import { useShellViewportProfile } from "./shellBreakpointContract";
import { getMobileShellProfile } from "./mobileShellProfile";
import {
  setWallpaperPreference,
} from "@/lib/wallpaperPreference";
import { useLiveEvents } from "@/hooks/useLiveEvents";
import useRuntimeHealth, {
  formatRuntimeHealthDiagnostics,
} from "@/hooks/useRuntimeHealth";
import { useViewportInsets } from "@/hooks/useViewportInsets";
import {
  describeProviderState,
  LIVE_EVENT_CONNECTION_STATES,
  PROVIDER_RUNTIME_STATES,
  RUNTIME_HEALTH_FAILURE_KINDS,
  RUNTIME_HEALTH_STATUSES,
  type ProviderRuntimeState,
} from "@/contracts/runtimeTokens";
import { checkAuthGate, getAuthState, useAuthState } from "@/lib/authState";
import { ExtColors, GalleryItem, ThemeMode, Thread, Message } from "@/types/ui";
import { DocumentLike } from "@/types/documents";
import {
  getDocumentScopeQuery,
  getDocumentUploadScope,
  seedDocumentsScope,
  selectDocumentsProject,
  selectDocumentsThread,
  type DocumentsScope,
  type GuardianSidebarSnapshot,
} from "@/components/documents/documentScopeProjection";
import { SessionSpine } from "@/state/session/SessionSpine";
import { listCodexEntries, CodexEntrySummary } from "@/api/codex";
import ToastPortal from "@/components/ui/ToastPortal";
import useUploader from "@/hooks/useUploader";
import { useRenderableMediaSrc } from "@/hooks/useRenderableMediaSrc";
import ContextMenu from "@/components/ui/ContextMenu";
import { ImageGenModal } from "@/components/modals/ImageGenModal";
import { ShareButton } from "@/components/ShareButton";
import { normalizeMediaUrl } from "@/lib/mediaUrl";
import { SUPPORTED_PROFILE_ROUTE_LABELS } from "@/contracts/supportedProfileRoutes";
import { useRuntimeRouteCapability } from "@/lib/runtimeRouteCapabilities";
import {
  useWorkspaceState,
  type WorkspaceOpenRequest,
} from "@/features/workspace/state/useWorkspaceState";
import {
  useWorkspaceUiState,
  type WorkspaceDrawerTab,
} from "@/features/workspace/state/useWorkspaceUiState";
import { useWorkspaceLayoutMode } from "@/features/workspace/state/useWorkspaceLayoutMode";
import {
  createDocumentContextTile,
  type DocumentContextTile,
} from "@/lib/documentContext";
import {
  getMobileTopNavDockStyle,
  getMobileNavigationControlStyle,
  type MobileApplicationDestination,
  type MobileApplicationView,
  type MobileNavPillFeedbackContext,
  getMobileTopNavRailStyle,
  getMobileNavPillSelectionStyle,
  getMobileWorkspaceSummonFeedbackStyle,
} from "./mobileNavigationContract";
import {
  getWorkspaceAffordanceCopy,
  getWorkspaceAffordanceIcon,
  getWorkspaceAffordanceState,
  getWorkspaceAffordanceSurfaceStyle,
  WORKSPACE_AFFORDANCE,
} from "./workspaceAffordanceContract";
import { usePressFeedback } from "@/hooks/usePressFeedback";
import {
  DEFAULT_FLOW_BUILDER_MODE,
  getFlowBuilderPath,
  type FlowBuilderMode,
} from "@/features/flowBuilder/flowBuilderRoute";
import RoomMode from "@/features/rooms/RoomMode";
import { parseHostedRoomRoute } from "@/features/rooms/roomRoute";
import "./AppShell.css";

// Publish canonical static tokens before the shell renders.
import {
  applySurfaceWarmth,
  injectCssVars,
} from "@/theme";
injectCssVars();
/* ──────────────────────────────────────────────────────────────────────────
   TUNING PRIMER (safe knobs)
   - Per-VIEW overrides: add CSS vars on the wrapper just after `{view === "…"`:
       --radius, --frame, --bezel, --rim, --gutter, --card-pad,
       --workspace-w, --min-h/--max-h, --min-w/--max-w
   - Per-CARD overrides: add vars on the *placement wrapper* (the <div> with
     `style={{ padding: "var(--board-edge)", … }}`) using:
       --w/--min-w/--max-w, --h/--min-h/--max-h, --flex
     Examples:
       • Fixed height:         {"--h":"560px","--flex":"0 0 auto"}
       • Responsive floor:     {"--min-h":"clamp(520px,70vh,900px)"}
       • Share space (2:1):    {"--flex":"2 1 0%"}  vs  {"--flex":"1 1 0%"}
       • Workspace width:      {"--w":"clamp(16rem,22vw,28rem)","--flex":"0 0 var(--w)"}
   - Keep aberration off on glass: <FrameCard liquidBezel shimmer tone="base"… aberration={0} />
   ────────────────────────────────────────────────────────────────────────── */
/* ─────────────────────────────────────────────────────────────────────────────
   🧠 SECTION: Theme Mode Type
   We use a simple type alias for the resolved theme mode,
   which will always be either "light" or "dark".
   ───────────────────────────────────────────────────────────────────────────── */
type Resolved = "light" | "dark";
type LayoutMode = "focus" | "zen";
type AppShellView =
  | "dashboard"
  | "documents"
  | "library"
  | "gallery"
  | "guardian"
  | "flowBuilder"
  | "settings"
  | "configurationInspector"
  | "personaStudio";
type WorkspaceShellView = "dashboard" | "documents" | "guardian";
type DocItem = DocumentLike & { ext: keyof ExtColors };
type AppShellProps = PropsWithChildren<{
  startupLocked?: boolean;
  startupOverlay?: React.ReactNode;
}>;
type PhonePressButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  isPhoneShell: boolean;
  square?: boolean;
};

function PhonePressButton({
  isPhoneShell,
  square = false,
  className,
  style,
  children,
  ...buttonProps
}: PhonePressButtonProps) {
  const pressFeedback = usePressFeedback({ enabled: isPhoneShell });
  const { releasePressed } = pressFeedback;
  const { onClick, ...restButtonProps } = buttonProps;
  const handleClick = useCallback<React.MouseEventHandler<HTMLButtonElement>>(
    (event) => {
      releasePressed();
      onClick?.(event);
    },
    [onClick, releasePressed]
  );

  return (
    <button
      {...restButtonProps}
      {...pressFeedback.getPressFeedbackProps({
        className,
        style: {
          ...getMobileNavigationControlStyle(isPhoneShell, { square }),
          ...style,
        },
      })}
      onClick={handleClick}
    >
      {children}
    </button>
  );
}

function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return undefined;
    }

    const media = window.matchMedia(query);
    const syncMatches = () => setMatches(media.matches);

    syncMatches();

    if (typeof media.addEventListener === "function") {
      media.addEventListener("change", syncMatches);
      return () => media.removeEventListener("change", syncMatches);
    }

    media.addListener(syncMatches);
    return () => media.removeListener(syncMatches);
  }, [query]);

  return matches;
}

function useMobileNavFeedbackContext(
  isPhoneShell: boolean
): MobileNavPillFeedbackContext {
  const isCoarsePointer = useMediaQuery("(pointer: coarse)");
  const prefersReducedMotion = useMediaQuery("(prefers-reduced-motion: reduce)");

  return useMemo(
    () => ({
      isPhoneShell,
      isCoarsePointer,
      prefersReducedMotion,
    }),
    [isCoarsePointer, isPhoneShell, prefersReducedMotion]
  );
}

const APP_SHELL_VIEWS = [
  "dashboard",
  "documents",
  "library",
  "gallery",
  "guardian",
  "flowBuilder",
  "settings",
  "configurationInspector",
  "personaStudio",
] as const satisfies readonly AppShellView[];

const PHONE_NAVIGATION_DESTINATIONS = [
  { view: "guardian", label: "Guardian", priority: "primary" },
  { view: "library", label: "Library", priority: "primary" },
  { view: "dashboard", label: "Feed", priority: "primary" },
  { view: "settings", label: "Settings", priority: "secondary" },
] as const satisfies readonly MobileApplicationDestination[];

const APP_SHELL_VIEW_SET = new Set<AppShellView>(APP_SHELL_VIEWS);
const DOCK_AUTO_COLLAPSE_DELAY_MS = 900;
const DOCK_TOP_ENGAGEMENT_ZONE_PX = 48;

export function resolveAppShellPresentationProfile(
  activeView: AppShellView,
  isPhoneShell: boolean
): "default" | "phone_frame_first" {
  return isPhoneShell && resolveMobileApplicationView(activeView) != null
    ? "phone_frame_first"
    : "default";
}

function isPrimaryMobileApplicationView(
  view: AppShellView
): view is MobileApplicationView {
  return (
    view === "guardian" ||
    view === "documents" ||
    view === "library" ||
    view === "gallery" ||
    view === "dashboard" ||
    view === "settings"
  );
}

function resolveMobileApplicationView(view: AppShellView): MobileApplicationView | null {
  if (view === "configurationInspector") return "settings";
  return isPrimaryMobileApplicationView(view) ? view : null;
}

function isAppShellView(value: string | null): value is AppShellView {
  return value != null && APP_SHELL_VIEW_SET.has(value as AppShellView);
}

function resolveViewFromPathname(pathname: string): AppShellView | null {
  if (pathname.startsWith("/flow-builder")) return "flowBuilder";
  if (pathname.startsWith("/persona-studio")) return "personaStudio";
  if (pathname.startsWith("/settings")) return "settings";
  if (pathname.startsWith("/gallery")) return "gallery";
  if (pathname.startsWith("/library")) return "library";
  if (pathname.startsWith("/documents")) return "documents";
  if (pathname.startsWith("/dashboard")) return "dashboard";
  if (pathname.startsWith("/chat")) return "guardian";
  return null;
}

function resolvePathForView(view: AppShellView, threadId: number | null): string {
  switch (view) {
    case "guardian":
      return threadId != null ? `/chat/${threadId}` : "/chat";
    case "flowBuilder":
      return getFlowBuilderPath(resolvePersistedFlowBuilderMode());
    case "documents":
      return "/documents";
    case "library":
      return "/library";
    case "gallery":
      return "/gallery";
    case "settings":
      return "/settings";
    case "personaStudio":
      return "/persona-studio";
    case "dashboard":
    default:
      return "/dashboard";
  }
}

function resolvePersistedFlowBuilderMode(): FlowBuilderMode {
  if (typeof window === "undefined") {
    return DEFAULT_FLOW_BUILDER_MODE;
  }

  try {
    const raw = window.localStorage.getItem("cfy.flowBuilder.mode");
    return raw === "expertise" || raw === "process"
      ? raw
      : DEFAULT_FLOW_BUILDER_MODE;
  } catch {
    return DEFAULT_FLOW_BUILDER_MODE;
  }
}

function isWorkspaceShellView(view: AppShellView): view is WorkspaceShellView {
  return view === "documents" || view === "guardian";
}

function normalizePositiveIdList(value: unknown): number[] {
  if (!Array.isArray(value)) return [];
  return Array.from(
    new Set(
      value
        .map((item) => Number(item))
        .filter((item) => Number.isInteger(item) && item > 0)
    )
  );
}

function normalizeStringList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return Array.from(
    new Set(
      value
        .filter((item): item is string => typeof item === "string")
        .map((item) => item.trim())
        .filter(Boolean)
    )
  );
}

function normalizeDoc(raw: any, idx = 0): DocItem {
  const filename =
    typeof raw?.filename === "string" && raw.filename.trim()
      ? raw.filename.trim()
      : undefined;
  const title =
    raw?.title ||
    raw?.name ||
    (filename ? filename.replace(/\.[^./\\]+$/, "") : "") ||
    "Untitled";
  const extFromFilename = (() => {
    if (!filename) return undefined;
    const match = filename.toLowerCase().match(/\.([a-z0-9]+)$/i);
    return match?.[1];
  })();
  // Preserve any existing media URL so WorkspacePane can preview attachments.
  const srcUrl =
    (typeof raw?.src_url === "string" && raw.src_url) ||
    (typeof raw?.srcUrl === "string" && raw.srcUrl) ||
    (typeof raw?.src === "string" && raw.src) ||
    (typeof raw?.url === "string" && raw.url) ||
    undefined;
  const embeddingStatus =
    typeof raw?.embeddingStatus === "string"
      ? raw.embeddingStatus
      : typeof raw?.embedding_status === "string"
        ? raw.embedding_status
        : undefined;
  const embeddingError =
    typeof raw?.embeddingError === "string"
      ? raw.embeddingError
      : typeof raw?.embedding_error === "string"
        ? raw.embedding_error
        : undefined;
  const embeddingStartedAt =
    typeof raw?.embeddingStartedAt === "string"
      ? raw.embeddingStartedAt
      : typeof raw?.embedding_started_at === "string"
        ? raw.embedding_started_at
        : undefined;
  const embeddingCompletedAt =
    typeof raw?.embeddingCompletedAt === "string"
      ? raw.embeddingCompletedAt
      : typeof raw?.embedding_completed_at === "string"
        ? raw.embedding_completed_at
        : undefined;
  const projectIdRaw =
    raw?.projectId ??
    raw?.project_id ??
    raw?.project?.id ??
    undefined;
  const threadIdRaw =
    raw?.threadId ??
    raw?.thread_id ??
    raw?.thread?.id ??
    undefined;
  const projectId = Number(projectIdRaw);
  const threadId = Number(threadIdRaw);
  const artifactTypeRaw =
    raw?.artifactType ?? raw?.artifact_type ?? raw?.document_type;
  const artifactType =
    String(artifactTypeRaw || "").trim().toLowerCase() === "generated"
      ? "generated"
      : raw?.type === "codex_entry"
        ? undefined
        : "uploaded";
  const threadIds = normalizePositiveIdList(
    raw?.threadIds ?? raw?.thread_ids
  );
  if (Number.isFinite(threadId) && threadId > 0 && !threadIds.includes(threadId)) {
    threadIds.unshift(threadId);
  }
  const threadTitles = normalizeStringList(
    raw?.threadTitles ?? raw?.thread_titles
  );
  return {
    id: raw?.id || raw?.document_id || `${title}-${raw?.ext || "md"}-${idx}`,
    name: raw?.name || filename || title,
    title,
    ext: (
      raw?.ext ||
      raw?.extension ||
      raw?.format ||
      extFromFilename ||
      "md"
    ) as keyof ExtColors,
    type: raw?.type === "codex_entry" ? "codex_entry" : "file",
    artifactType,
    relation:
      typeof raw?.relation === "string" ? raw.relation : undefined,
    relations: normalizeStringList(raw?.relations),
    content:
      typeof raw?.content === "string"
        ? raw.content
        : typeof raw?.parsed_text === "string"
          ? raw.parsed_text
          : typeof raw?.parsedText === "string"
            ? raw.parsedText
            : undefined,
    parsed_text:
      typeof raw?.parsed_text === "string"
        ? raw.parsed_text
        : typeof raw?.parsedText === "string"
          ? raw.parsedText
          : typeof raw?.content === "string"
            ? raw.content
            : undefined,
    parsedText:
      typeof raw?.parsedText === "string"
        ? raw.parsedText
        : typeof raw?.parsed_text === "string"
          ? raw.parsed_text
          : typeof raw?.content === "string"
            ? raw.content
            : undefined,
    mime_type:
      typeof raw?.mime_type === "string"
        ? raw.mime_type
        : typeof raw?.mimeType === "string"
          ? raw.mimeType
          : typeof raw?.content_type === "string"
            ? raw.content_type
            : undefined,
    mimeType:
      typeof raw?.mimeType === "string"
        ? raw.mimeType
        : typeof raw?.mime_type === "string"
          ? raw.mime_type
          : typeof raw?.content_type === "string"
            ? raw.content_type
            : undefined,
    mock: Boolean(raw?.mock),
    createdAt: raw?.createdAt || raw?.created_at,
    src_url: srcUrl,
    projectId: Number.isFinite(projectId) ? projectId : undefined,
    threadId: Number.isFinite(threadId) ? threadId : undefined,
    threadIds,
    threadTitles,
    threadTitle:
      typeof raw?.threadTitle === "string"
        ? raw.threadTitle
        : typeof raw?.thread_title === "string"
          ? raw.thread_title
          : undefined,
    sourceTag:
      typeof raw?.sourceTag === "string"
        ? raw.sourceTag
        : typeof raw?.source_tag === "string"
          ? raw.source_tag
          : undefined,
    embeddingStatus,
    embeddingError,
    embeddingStartedAt,
    embeddingCompletedAt,
  };
}

function normalizeDocIdentity(doc: DocumentLike): string {
  const type = doc?.type === "codex_entry" ? "codex_entry" : "file";
  const artifactType =
    type === "codex_entry" ? "codex" : doc?.artifactType || "uploaded";
  const id = typeof doc?.id === "string" ? doc.id.trim() : "";
  if (id) return `${artifactType}:${type}:${id}`;
  const title = String(doc?.title || doc?.name || "untitled")
    .trim()
    .toLowerCase();
  const ext = String(doc?.ext || "").trim().toLowerCase();
  return `${artifactType}:${type}:${title}:${ext}`;
}

function dedupeDocItems(items: DocItem[]): DocItem[] {
  const seen = new Set<string>();
  const deduped: DocItem[] = [];
  for (const doc of items) {
    const key = normalizeDocIdentity(doc);
    if (seen.has(key)) continue;
    seen.add(key);
    deduped.push(doc);
  }
  return deduped;
}

function unwrapDocumentArray(value: any): any[] {
  const unwrap = (candidate: any): any => {
    if (!candidate || typeof candidate !== "object") return candidate;
    return (
      (candidate as any).documents ??
      (candidate as any).items ??
      (candidate as any).data ??
      (candidate as any).results ??
      candidate
    );
  };
  const candidate1 = Array.isArray(value) ? value : unwrap(value);
  const candidate2 = Array.isArray(candidate1) ? candidate1 : unwrap(candidate1);
  return Array.isArray(candidate2) ? candidate2 : [];
}

function routeThreadIdFromPath(pathname: string): number | null {
  const match = pathname.match(/^\/chat\/(\d+)/);
  if (!match) return null;
  const parsed = Number(match[1]);
  return Number.isFinite(parsed) ? parsed : null;
}

function readRouteThreadId(): number | null {
  if (typeof window === "undefined") return null;
  return routeThreadIdFromPath(window.location.pathname);
}

function mapPhoneSidebarThread(raw: any): Thread | null {
  const rawId = raw?.id ?? raw?.thread_id ?? raw?.threadId;
  if (rawId == null) return null;
  return {
    id: String(rawId),
    title: String(raw?.title ?? raw?.summary ?? "Untitled Chat"),
    lastMessage: String(raw?.lastMessage ?? raw?.last_message ?? ""),
    unread: 0,
    participants: [],
    messages: [],
    projectId:
      raw?.project_id == null && raw?.projectId == null
        ? null
        : String(raw?.project_id ?? raw?.projectId),
    projectName:
      raw?.project_name == null && raw?.projectName == null
        ? null
        : String(raw?.project_name ?? raw?.projectName),
    lastInteractionAt:
      raw?.last_interaction_at ?? raw?.lastInteractionAt ?? null,
    archivedAt: raw?.archived_at ?? raw?.archivedAt ?? null,
  };
}

function normalizeGallerySrc(value: unknown): string {
  if (typeof value !== "string") return "";
  const trimmed = value.trim();
  if (!trimmed) return "";
  return normalizeMediaUrl(trimmed);
}

const SEEDED_GALLERY_ITEMS: ReadonlyArray<GalleryItem> = [
  {
    src: "/peekaboo-demo/abstract-signal-study.png",
    prompt: "Abstract signal study",
    mock: true,
  },
  {
    src: "/peekaboo-demo/interface-moodboard.png",
    prompt: "Interface moodboard",
    mock: true,
  },
  {
    src: "/peekaboo-demo/field-notes-map.png",
    prompt: "Field notes map",
    mock: true,
  },
];

const SEEDED_GALLERY_ITEMS_BY_PATH = new Map(
  SEEDED_GALLERY_ITEMS.map((item) => [item.src, item])
);

function createSeededGalleryItems(): GalleryItem[] {
  return SEEDED_GALLERY_ITEMS.map((item) => ({ ...item }));
}

function resolveSeededGalleryItem(value: unknown): GalleryItem | null {
  if (typeof value !== "string" || !value.trim()) return null;
  try {
    const base =
      typeof window !== "undefined" ? window.location.origin : "http://localhost";
    const pathname = new URL(value, base).pathname;
    const seededItem = SEEDED_GALLERY_ITEMS_BY_PATH.get(pathname);
    return seededItem ? { ...seededItem } : null;
  } catch {
    return null;
  }
}

function isTransientFailedGalleryItem(raw: any): boolean {
  const candidate = raw?.src ?? raw?.src_url ?? raw?.srcUrl ?? raw?.url;
  return (
    Boolean(raw?.mock) &&
    typeof candidate === "string" &&
    candidate.trim().toLowerCase().startsWith("data:")
  );
}

function normalizeGalleryItem(raw: any): GalleryItem | null {
  const candidate = raw?.src ?? raw?.src_url ?? raw?.srcUrl ?? raw?.url;
  const seededItem = resolveSeededGalleryItem(candidate);
  if (seededItem) return seededItem;
  if (isTransientFailedGalleryItem(raw)) return null;
  const src = normalizeGallerySrc(candidate);
  if (!src) return null;
  const prompt =
    typeof raw?.prompt === "string" && raw.prompt.trim()
      ? raw.prompt.trim()
      : "Untitled image";
  return {
    src,
    prompt,
    mock: Boolean(raw?.mock),
  };
}

function AppShellGalleryImage({
  src,
  alt,
}: {
  src: string;
  alt: string;
}) {
  const renderableSrc = useRenderableMediaSrc(src);
  const [hasLoadError, setHasLoadError] = useState(false);

  useEffect(() => {
    setHasLoadError(false);
  }, [renderableSrc.src]);

  const showImage =
    renderableSrc.status === "ready" &&
    !!renderableSrc.src &&
    !hasLoadError;

  if (!showImage) {
    return (
      <div className="absolute inset-0 grid place-items-center text-xs opacity-70">
        {renderableSrc.status === "loading" ? "Loading image" : "Image unavailable"}
      </div>
    );
  }

  return (
    <img
      src={renderableSrc.src}
      alt={alt}
      className="absolute inset-0 h-full w-full object-cover"
      onError={() => setHasLoadError(true)}
    />
  );
}

function normalizeInterceptPath(url: unknown): string {
  if (typeof url !== "string" || !url.trim()) return "";
  try {
    const base =
      typeof window !== "undefined" ? window.location.origin : "http://localhost";
    return new URL(url, base).pathname;
  } catch {
    return url;
  }
}

function parseRequestPayload(data: unknown): Record<string, unknown> {
  if (!data) return {};
  if (typeof data === "string") {
    try {
      const parsed = JSON.parse(data);
      return parsed && typeof parsed === "object"
        ? (parsed as Record<string, unknown>)
        : {};
    } catch {
      return {};
    }
  }
  if (typeof data === "object") {
    return data as Record<string, unknown>;
  }
  return {};
}

function normalizeShellToken(value: unknown): string | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    return String(value);
  }
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function extractCompletionThreadId(pathname: string): string | null {
  const match = pathname.match(/\/chat\/([^/]+)\/complete$/);
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

function extractMessageThreadId(pathname: string): string | null {
  const match = pathname.match(/\/chat\/([^/]+)\/messages$/);
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

function isCreateMessagePath(pathname: string): boolean {
  return pathname.endsWith("/chat/messages");
}

function normalizeProjectName(value: unknown): string {
  return String(value ?? "")
    .trim()
    .toLowerCase()
    .replace(/\s+/g, " ");
}

function isDefaultProjectAlias(value: unknown): boolean {
  const normalized = normalizeProjectName(value);
  return normalized === "general" || normalized === "loose threads";
}

async function createProjectApi(payload: { name: string; icon: string }) {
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

function findDefaultProjectId(projects: any[]): number | null {
  if (!Array.isArray(projects)) return null;
  const match = projects.find((project) => isDefaultProjectAlias(project?.name));
  const rawId = match?.id ?? match?.project_id ?? null;
  const parsed = Number(rawId);
  return Number.isFinite(parsed) ? parsed : null;
}

function hasProjectId(projects: any[], projectId: number | null): boolean {
  if (!Array.isArray(projects) || projectId == null) return false;
  return projects.some((project) => {
    const rawId = project?.id ?? project?.project_id ?? null;
    const parsed = Number(rawId);
    return Number.isFinite(parsed) && parsed === projectId;
  });
}

type GeneralProjectIdSource = "storage" | "validated" | "user";

/* ─────────────────────────────────────────────────────────────────────────────
   🧠 SECTION: Theme Preference Handling
   This function takes in any value and ensures it matches one of our accepted
   theme modes: "light", "dark", or "system". If not, we default to "system".
   ───────────────────────────────────────────────────────────────────────────── */

function hexToRgbChannels(input: string): { r: number; g: number; b: number } | null {
  if (!input) return null;
  const value = input.trim();
  const match = value.match(/^#?([0-9a-f]{3}|[0-9a-f]{6})$/i);
  if (!match) return null;
  let hex = match[1];
  if (hex.length === 3) hex = hex.split("").map((c) => c + c).join("");
  const num = Number.parseInt(hex, 16);
  if (Number.isNaN(num)) return null;
  return {
    r: (num >> 16) & 255,
    g: (num >> 8) & 255,
    b: num & 255,
  };
}

function relativeLuminanceFromHex(color: string): number {
  const rgb = hexToRgbChannels(color);
  if (!rgb) return 0;
  const srgb = (c: number) => {
    const channel = c / 255;
    return channel <= 0.03928 ? channel / 12.92 : Math.pow((channel + 0.055) / 1.055, 2.4);
  };
  const R = srgb(rgb.r);
  const G = srgb(rgb.g);
  const B = srgb(rgb.b);
  return 0.2126 * R + 0.7152 * G + 0.0722 * B;
}

function getReadableTextColor(base: string): string {
  const luminance = relativeLuminanceFromHex(base);
  return luminance > 0.55 ? "var(--text-on-accent)" : "var(--icon)";
}

/* ─────────────────────────────────────────────────────────────────────────────
   🗝️ SECTION: Persistent Session Logic
   These helpers let us store a temporary theme override in localStorage,
   lasting until midnight. This is useful for one-day theme changes that
   shouldn't persist forever.
   ───────────────────────────────────────────────────────────────────────────── */

function resolveProviderRuntimeState(
  runtimeHealth: {
    backendReachable: boolean | null;
    failureKind: RuntimeHealthFailureKindToken | null;
    llmHealthy: boolean | null;
    status: RuntimeHealthStatusToken;
    diagnostics: { hydrationState: "pending" | "ready" | "failed" };
  }
): ProviderRuntimeState {
  if (runtimeHealth.diagnostics.hydrationState === "pending") {
    return PROVIDER_RUNTIME_STATES.ONLINE;
  }
  if (
    runtimeHealth.failureKind === RUNTIME_HEALTH_FAILURE_KINDS.BACKEND_UNREACHABLE
  ) {
    return PROVIDER_RUNTIME_STATES.OFFLINE;
  }
  if (runtimeHealth.backendReachable === false) {
    return PROVIDER_RUNTIME_STATES.OFFLINE;
  }
  if (
    runtimeHealth.failureKind === RUNTIME_HEALTH_FAILURE_KINDS.LLM_UNHEALTHY ||
    runtimeHealth.llmHealthy === false
  ) {
    return PROVIDER_RUNTIME_STATES.DEGRADED;
  }
  if (runtimeHealth.failureKind === RUNTIME_HEALTH_FAILURE_KINDS.STALE) {
    return PROVIDER_RUNTIME_STATES.DEGRADED;
  }
  return PROVIDER_RUNTIME_STATES.ONLINE;
}

/* ─────────────────────────────────────────────────────────────────────────────
   🎨 SECTION: AppShell Main Function
   This is the root shell for the app, handling theme, persistent state,
   background visuals, modular design tokens, and view routing.
   ───────────────────────────────────────────────────────────────────────────── */
export default function AppShell({
  startupLocked = false,
  startupOverlay = null,
}: AppShellProps) {
  const auth = useAuthState();
  const accountAppearance = useAccountPresentationSession();
  const shellContentRef = React.useRef<HTMLDivElement | null>(null);
  const { lastEvent } = useLiveEvents();
  const runtimeHealth = useRuntimeHealth();
  const {
    ready: codexCapabilityReady,
    state: codexCapability,
  } = useRuntimeRouteCapability(SUPPORTED_PROFILE_ROUTE_LABELS.CODEX);
  const { state: authRouteCapability } = useRuntimeRouteCapability(
    SUPPORTED_PROFILE_ROUTE_LABELS.AUTH
  );
  const [guardianSurfaceEpoch, setGuardianSurfaceEpoch] = useState(0);
  const [sessionComposerBlocked, setSessionComposerBlocked] = useState<boolean>(
    () => SessionSpine.getRegisteredSpine()?.isComposerBlocked() ?? false
  );
  const lastCanceledCompletionIdRef = React.useRef<string | null>(null);

  React.useEffect(() => {
    return SessionSpine.subscribeActiveSpine((spine) => {
      const activeCompletion = spine?.getActiveCompletion() ?? null;
      setSessionComposerBlocked(spine?.isComposerBlocked() ?? false);
      if (
        activeCompletion?.status === "canceled" &&
        activeCompletion.completionId !== lastCanceledCompletionIdRef.current
      ) {
        lastCanceledCompletionIdRef.current = activeCompletion.completionId;
        setGuardianSurfaceEpoch((previous) => previous + 1);
      }
    });
  }, []);

  React.useEffect(() => {
    if (!lastEvent) return;
    SessionSpine.getRegisteredSpine()?.consumeAcceptedLiveEvent(lastEvent);
  }, [lastEvent]);

  React.useEffect(() => {
    const requestInterceptorId = api.interceptors.request.use((config) => {
      const spine = SessionSpine.getRegisteredSpine();
      if (!spine) return config;

      const method = String(config?.method ?? "get").toLowerCase();
      if (method !== "post") return config;

      const pathname = normalizeInterceptPath(config?.url);
      const payload = parseRequestPayload(config?.data);
      const messageThreadId = extractMessageThreadId(pathname);

      if (isCreateMessagePath(pathname) || messageThreadId) {
        const submittedDraft = normalizeShellToken(payload.content);
        if (submittedDraft) {
          const draftTabId =
            normalizeShellToken(payload.draft_tab_id ?? payload.draftTabId) ??
            spine.findTabIdForThread(messageThreadId) ??
            spine.getActiveTabId();
          spine.rememberSubmittedDraft(submittedDraft, {
            tabId: draftTabId ?? undefined,
            threadId: messageThreadId,
          });
        }
      }

      const completionThreadId = extractCompletionThreadId(pathname);
      if (completionThreadId) {
        const tabId =
          spine.findTabIdForThread(completionThreadId) ?? spine.getActiveTabId();
        const turnId = normalizeShellToken(
          payload.turn_id ?? payload.turnId ?? (config as any)?.__cfyCompletionTurnId
        );
        spine.startCompletion({
          tabId: tabId ?? undefined,
          threadId: completionThreadId,
          turnId,
        });
      }

      // Stop is a nonterminal request. The chat observer retains ownership
      // until an accepted terminal event or durable receipt resolves it.
      return config;
    });

    const responseInterceptorId = api.interceptors.response.use(
      (response) => {
        const spine = SessionSpine.getRegisteredSpine();
        if (!spine) return response;

        const pathname = normalizeInterceptPath(response?.config?.url);
        const completionThreadId = extractCompletionThreadId(pathname);
        if (completionThreadId) {
          spine.attachCompletionIdentity({
            threadId: completionThreadId,
            taskId: normalizeShellToken(response?.data?.task_id ?? response?.data?.taskId),
            turnId: normalizeShellToken(
              response?.data?.turn_id ??
                response?.data?.turnId ??
                (response?.config as any)?.__cfyCompletionTurnId
            ),
          });
        }

        return response;
      },
      (error) => {
        const spine = SessionSpine.getRegisteredSpine();
        if (spine) {
          const pathname = normalizeInterceptPath(error?.config?.url);
          const completionThreadId = extractCompletionThreadId(pathname);
          if (completionThreadId) {
            spine.failActiveCompletion({
              threadId: completionThreadId,
              taskId: normalizeShellToken(
                error?.response?.data?.task_id ?? error?.response?.data?.taskId
              ),
              turnId: normalizeShellToken(
                error?.response?.data?.turn_id ??
                  error?.response?.data?.turnId ??
                  (error?.config as any)?.__cfyCompletionTurnId
              ),
              errorText: normalizeShellToken(
                error?.response?.data?.detail ??
                  error?.response?.data?.message ??
                  error?.message
              ),
            });
          }
        }
        return Promise.reject(error);
      }
    );

    return () => {
      api.interceptors.request.eject(requestInterceptorId);
      api.interceptors.response.eject(responseInterceptorId);
    };
  }, []);

  React.useEffect(() => {
    const node = shellContentRef.current as (HTMLDivElement & { inert?: boolean }) | null;
    if (!node) return;
    if (startupLocked) {
      node.setAttribute("inert", "");
      return;
    }
    node.removeAttribute("inert");
  }, [startupLocked]);
  // Surface continuation summaries as toasts (PCX_CONTINUE_002)
  React.useEffect(() => {
    const handler = (e: Event) => {
      try {
        const ce = e as CustomEvent;
        const summary = ce?.detail?.summary ?? ce?.detail?.stateSummary ?? "";
        window.dispatchEvent(new CustomEvent("cfy:toast", {
          detail: { message: summary, title: "🧭 New Child Thread", duration: 12000 }
        }));
      } catch {}
    };
    window.addEventListener("cfy:continuationToast", handler as any);
    return () => window.removeEventListener("cfy:continuationToast", handler as any);
  }, []);
  // Resolve the account theme against OS appearance when System is selected.
  React.useEffect(() => {
    if (!accountAppearance.error) return;
    const epoch = accountAppearance.epoch;
    window.dispatchEvent(new CustomEvent("cfy:toast", { detail: {
      message: accountAppearance.error, actionLabel: accountAppearance.deviceLocal ? undefined : "Retry",
      onAction: () => { if (accountPresentation.getSnapshot().epoch === epoch) accountPresentation.retry(); },
    } }));
  }, [accountAppearance.deviceLocal, accountAppearance.error, accountAppearance.epoch]);
  const mode = accountAppearance.settings.theme_mode;
  const setMode = useCallback((value: ThemeMode) => accountPresentation.update({ theme_mode: value }, accountAppearance.epoch), [accountAppearance.epoch]);
  const [systemPrefersDark, setSystemPrefersDark] = useState<boolean>(() => {
    if (typeof window === "undefined") return true;
    return window.matchMedia("(prefers-color-scheme: dark)").matches;
  });

  /* ─────────────────────────────────────────────────────────────────────────────
     🧠 Layout Mode State (Focus vs Zen)
     - `layoutMode`: Controls page padding via --page-pad CSS variable
     - Persists to localStorage for seamless user experience
     ───────────────────────────────────────────────────────────────────────────── */
  const [layoutMode, setLayoutMode] = useState<LayoutMode>(() => {
    if (typeof window === "undefined") return "focus";
    const raw = window.localStorage.getItem("cfy.layoutMode");
    return raw === "zen" ? "zen" : "focus";
  });
  const bp = useBreakpoint();
  const dockAutoCollapseEnabled = bp !== "sm";
  const topChromeRef = useRef<HTMLDivElement | null>(null);
  const shellSurfaceRef = useRef<HTMLDivElement | null>(null);
  const utilityClusterRef = useRef<HTMLDivElement | null>(null);
  const dockCollapseTimerRef = useRef<ReturnType<typeof window.setTimeout> | null>(null);
  const dockEngagedRef = useRef(false);
  const [dockCollapsed, setDockCollapsed] = useState(false);
  const [dockEngaged, setDockEngaged] = useState(false);
  const [dockHovered, setDockHovered] = useState(false);
  const [dockFocused, setDockFocused] = useState(false);

  // People messaging state lives at the shell level (above all
  // view-dependent chrome) so the portable floating Conversation and its
  // drafts survive dock/menu unmounts during SPA navigation.
  const peopleMessagingState = usePeopleMessagingState();

  const clearDockCollapseTimer = useCallback(() => {
    if (dockCollapseTimerRef.current == null) return;
    window.clearTimeout(dockCollapseTimerRef.current);
    dockCollapseTimerRef.current = null;
  }, []);

  const expandDock = useCallback(() => {
    clearDockCollapseTimer();
    setDockCollapsed(false);
  }, [clearDockCollapseTimer]);

  const markDockEngaged = useCallback(() => {
    if (dockEngagedRef.current) return;
    dockEngagedRef.current = true;
    setDockEngaged(true);
  }, []);

  const scheduleDockCollapse = useCallback(() => {
    clearDockCollapseTimer();
    if (!dockAutoCollapseEnabled || !dockEngagedRef.current) return;
    dockCollapseTimerRef.current = window.setTimeout(() => {
      dockCollapseTimerRef.current = null;
      setDockCollapsed(true);
    }, DOCK_AUTO_COLLAPSE_DELAY_MS);
  }, [clearDockCollapseTimer, dockAutoCollapseEnabled]);

  const handleDockPointerEnter = useCallback(() => {
    markDockEngaged();
    setDockHovered(true);
    expandDock();
  }, [expandDock, markDockEngaged]);

  const handleDockPointerLeave = useCallback(() => {
    setDockHovered(false);
    if (!dockFocused) {
      scheduleDockCollapse();
    }
  }, [dockFocused, scheduleDockCollapse]);

  const handleDockFocus = useCallback(() => {
    markDockEngaged();
    setDockFocused(true);
    expandDock();
  }, [expandDock, markDockEngaged]);

  const handleDockBlur = useCallback<React.FocusEventHandler<HTMLDivElement>>(
    (event) => {
      const nextFocusTarget = event.relatedTarget;
      if (
        nextFocusTarget instanceof Node &&
        event.currentTarget.contains(nextFocusTarget)
      ) {
        return;
      }
      setDockFocused(false);
      if (!dockHovered) {
        scheduleDockCollapse();
      }
    },
    [dockHovered, scheduleDockCollapse]
  );

  useEffect(() => {
    if (dockAutoCollapseEnabled) return;
    expandDock();
  }, [dockAutoCollapseEnabled, expandDock]);

  useEffect(() => clearDockCollapseTimer, [clearDockCollapseTimer]);

  useEffect(() => {
    if (typeof window === "undefined" || !dockAutoCollapseEnabled) return undefined;

    const handlePointerMove = (event: PointerEvent) => {
      const target = event.target;
      const pointerInsideDock =
        target instanceof Node && topChromeRef.current?.contains(target);

      if (event.clientY <= DOCK_TOP_ENGAGEMENT_ZONE_PX) {
        markDockEngaged();
        setDockHovered(true);
        expandDock();
        return;
      }

      if (pointerInsideDock) {
        return;
      }

      if (dockHovered && !pointerInsideDock) {
        setDockHovered(false);
        if (!dockFocused) {
          scheduleDockCollapse();
        }
      }
    };

    window.addEventListener("pointermove", handlePointerMove, { passive: true });
    return () => window.removeEventListener("pointermove", handlePointerMove);
  }, [
    dockAutoCollapseEnabled,
    dockFocused,
    dockHovered,
    expandDock,
    markDockEngaged,
    scheduleDockCollapse,
  ]);

  // Persist layoutMode to localStorage when it changes
  useEffect(() => {
    if (typeof window === "undefined") return;
    window.localStorage.setItem("cfy.layoutMode", layoutMode);
  }, [layoutMode]);

  // Listen for OS-level theme changes and storage updates
  useEffect(() => {
    if (typeof window === "undefined") return
    const mm = window.matchMedia("(prefers-color-scheme: dark)")
    const handler = () => setSystemPrefersDark(mm.matches)
    if (mm.addEventListener) mm.addEventListener("change", handler)
    else mm.addListener(handler)
    return () => {
      if (mm.removeEventListener) mm.removeEventListener("change", handler)
      else mm.removeListener(handler)
    }
  }, [])

  // Decide the final theme mode for this session
  const resolved: Resolved = useMemo(() => {
    if (mode === "dark") return "dark";
    if (mode === "light") return "light";
    return systemPrefersDark ? "dark" : "light";
  }, [mode, systemPrefersDark]);

  // Actually apply the theme class to the <html> element
  useEffect(() => {
    if (typeof document === "undefined") return
    document.documentElement.classList.toggle("dark", resolved === "dark")
  }, [resolved])


  /* ─────────────────────────────────────────────────────────────────────────────
     🗂️ Persistent User and App State
     These state variables track user names, role, notes, and system prompt.
     We sync them with localStorage so they persist across reloads.
     ───────────────────────────────────────────────────────────────────────────── */
  const [guardianName, setGuardianName] = useState<string>(() => (typeof window === "undefined" ? "Guardian" : localStorage.getItem("cfy.assistantName") || "Guardian"));
  const userName = accountAppearance.greetingName ?? "";
  const setUserName = useCallback((value: string) => { void accountPresentation.saveGreeting(value, accountAppearance.epoch); }, [accountAppearance.epoch]);
  const [role, setRole] = useState<string>(() => (typeof window === "undefined" ? "" : localStorage.getItem("cfy.role") || ""));
  const [notes, setNotes] = useState<string>(() => (typeof window === "undefined" ? "" : localStorage.getItem("cfy.notes") || ""));
  useEffect(() => { if (typeof window !== "undefined") localStorage.setItem("cfy.assistantName", guardianName); }, [guardianName]);
  const [systemPrompt, setSystemPrompt] = useState<string>(() => (typeof window === "undefined" ? "You are a Guardian, a partner in thought. Your primary goal is to foster the user's autonomy and creativity." : localStorage.getItem("cfy.systemPrompt") || "You are a Guardian, a partner in thought. Your primary goal is to foster the user's autonomy and creativity."));
  useEffect(() => {
    if (typeof window !== "undefined") {
      localStorage.setItem("cfy.role", role);
      localStorage.setItem("cfy.notes", notes);
      localStorage.setItem("cfy.systemPrompt", systemPrompt);
    }
  }, [userName, role, notes, systemPrompt]);

  /* ─────────────────────────────────────────────────────────────────────────────
     🚦 SECTION: View Routing and UI Rendering
     - `view`: Tracks which main screen (dashboard, documents, etc.) is active.
     - `workspaceOpen`: Controls visibility of the workspace sidebar/pane.
     - `wallpaper`: Optional image for the background.
     - We persist the last view and wallpaper for a seamless return experience.
     ───────────────────────────────────────────────────────────────────────────── */
  const [view, setView] = useState<AppShellView>(() => {
    if (typeof window !== "undefined") {
      if (window.location.pathname === "/") {
        return "guardian";
      }

      const routeView = resolveViewFromPathname(window.location.pathname);
      if (routeView) return routeView;

      const storedView = window.localStorage.getItem("cfy.lastView");
      if (isAppShellView(storedView)) {
        return storedView;
      }
    }

    return "dashboard";
  });
  useEffect(() => {
    if (typeof window === "undefined") return;
    if (view !== "guardian" || window.location.pathname !== "/") return;

    window.history.replaceState({}, "", "/chat");
    window.dispatchEvent(new PopStateEvent("popstate"));
  }, [view]);
  const configurationSnapshotRequest = useRef<Promise<ConfigurationSnapshot> | null>(null);
  useEffect(() => {
    // The request belongs to one Inspector opening, never to a durable cache.
    if (view !== "configurationInspector") configurationSnapshotRequest.current = null;
  }, [view]);
  const [isPhoneSidebarOpen, setIsPhoneSidebarOpen] = useState(false);
  const [browserPresentation, setBrowserPresentation] = useState<BrowserPresentation>("closed");
  const [focusedSidebarOpen, setFocusedSidebarOpen] = useState(false);
  const [focusedSidebarPinned, setFocusedSidebarPinned] = useState(false);
  const handleBrowserPresentationChange = useCallback((next: BrowserPresentation) => {
    setBrowserPresentation(next);
    const focused = next === "focused";
    setFocusedSidebarOpen(focused);
    setFocusedSidebarPinned(focused);
  }, []);
  const setFocusedSidebarVisibility = useCallback((open: boolean) => {
    setFocusedSidebarOpen(open);
    if (!open) setFocusedSidebarPinned(false);
  }, []);
  const [isApplicationNavigationExpanded, setIsApplicationNavigationExpanded] =
    useState(
      () => resolveMobileApplicationView(view) != null && view !== "guardian"
    );
  const phoneSidebarTriggerRef = useRef<HTMLButtonElement | null>(null);
  const previousApplicationViewRef = useRef<AppShellView>(view);
  const [activeRoomId, setActiveRoomId] = useState<string | null>(() => {
    if (typeof window === "undefined") return null;
    return parseHostedRoomRoute(window.location.pathname)?.roomId ?? null;
  });
  const workspaceShellEnabled =
    activeRoomId == null && (isWorkspaceShellView(view) || view === "library");
  const workspaceRouteContext: WorkspaceShellView = workspaceShellEnabled
    ? view === "library"
      ? "documents"
      : isWorkspaceShellView(view)
        ? view
        : "dashboard"
    : "dashboard";
  const [projectModalOpen, setProjectModalOpen] = useState(false);
  const [projectModalSaving, setProjectModalSaving] = useState(false);
  const [projectModalName, setProjectModalName] = useState("");
  const [projectModalIcon, setProjectModalIcon] = useState("📁");
  const [projectModalError, setProjectModalError] = useState<string | null>(null);

  const openCreateProjectModal = React.useCallback(() => {
    setProjectModalError(null);
    setProjectModalName("");
    setProjectModalIcon("📁");
    setProjectModalOpen(true);
  }, []);

  const closeCreateProjectModal = React.useCallback(() => {
    if (projectModalSaving) return;
    setProjectModalOpen(false);
  }, [projectModalSaving]);

  React.useEffect(() => {
    if (!projectModalOpen) {
      setProjectModalName("");
      setProjectModalIcon("📁");
      setProjectModalError(null);
    }
  }, [projectModalOpen]);

  React.useEffect(() => {
    if (projectModalOpen && view !== "dashboard") {
      setProjectModalOpen(false);
    }
  }, [view, projectModalOpen]);

  const handleProjectSubmit = React.useCallback(
    async (event: React.FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const trimmedName = projectModalName.trim();
      if (!trimmedName) {
        setProjectModalError("Project name is required.");
        return;
      }
      setProjectModalSaving(true);
      setProjectModalError(null);
      const iconValue = projectModalIcon.trim() || "📁";
      try {
        const response = await createProjectApi({
          name: trimmedName,
          icon: iconValue,
        });
        try {
          window.dispatchEvent(
            new CustomEvent("cfy:projects:refresh", {
              detail: {
                id: response?.data?.id ?? response?.data?.project_id ?? null,
                name: trimmedName,
                icon: iconValue,
              },
            })
          );
        } catch {
          // Ignore DOM errors for non-browser environments
        }
        setProjectModalOpen(false);
      } catch (err: any) {
        const message =
          err?.response?.data?.message ||
          err?.response?.data?.detail ||
          err?.message ||
          "Failed to create project.";
        setProjectModalError(message);
      } finally {
        setProjectModalSaving(false);
      }
    },
    [projectModalIcon, projectModalName]
  );
  useEffect(() => { if (typeof window !== "undefined") localStorage.setItem("cfy.lastView", view); }, [view]);
  // Sync the main view with the browser URL so direct links and back/forward
  // navigation keep the shell view in lockstep with the pathname.
  useEffect(() => {
    if (typeof window === "undefined") return;

    const syncRouteState = (event?: Event) => {
      const roomRoute = parseHostedRoomRoute(window.location.pathname);
      if (roomRoute) {
        setActiveRoomId(roomRoute.roomId);
        setActiveRouteThreadId(null);
        return;
      }

      setActiveRoomId(null);
      const routeView = resolveViewFromPathname(window.location.pathname);
      const routeThreadId = readRouteThreadId();
      if (routeThreadId != null) {
        setActiveRouteThreadId(routeThreadId);
      } else if (routeView !== "documents") {
        setActiveRouteThreadId(null);
      }
      if (routeView) {
        setView((current) =>
          event?.type === "cfy:threads:refresh" &&
          current === "configurationInspector" && routeView === "settings"
            ? current
            : routeView
        );
      }
    };

    syncRouteState();
    window.addEventListener("popstate", syncRouteState);
    window.addEventListener("cfy:threads:refresh", syncRouteState as EventListener);
    return () => {
      window.removeEventListener("popstate", syncRouteState);
      window.removeEventListener("cfy:threads:refresh", syncRouteState as EventListener);
    };
  }, []);
  const wallpaper = accountAppearance.wallpaperSrc;
  const localWallpaperMedia = useRenderableMediaSrc(accountAppearance.deviceLocal ? wallpaper : null);
  const renderableWallpaper = accountAppearance.deviceLocal && wallpaper
    ? localWallpaperMedia.src || null
    : wallpaper;

  /* ─────────────────────────────────────────────────────────────────────────────
     📄 SECTION: Document and Gallery State
     - `documents`: List of available document items, with types and colors.
     - `gallery`: List of images for the gallery view.
     - `activeDoc`: Which document is open in the workspace.
     - Workspace open/close state now flows through the shared invocation hook.
     ───────────────────────────────────────────────────────────────────────────── */
  const defaultDocs: DocItem[] = [
    normalizeDoc({ id: "mock-covenant", name: "Covenant", ext: "pdf", mock: true }),
    normalizeDoc({ id: "mock-roadmap", name: "Roadmap", ext: "md", mock: true }),
    normalizeDoc({ id: "mock-vision", name: "Vision", ext: "txt", mock: true }),
    normalizeDoc({ id: "mock-design", name: "Design", ext: "sketch", mock: true }),
  ];
  const readCachedDocuments = (): DocItem[] | null => {
    if (typeof window === "undefined") return null;
    try {
      const raw = localStorage.getItem("cfy.documents");
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) return null;
      return parsed.map((d: any, idx: number) => normalizeDoc(d, idx)) as DocItem[];
    } catch {
      return null;
    }
  };
  const [documents, setDocuments] = useState<DocItem[]>(() => {
    const cached = readCachedDocuments();
    if (cached) return cached;
    return typeof window === "undefined" ? defaultDocs : defaultDocs;
  });
  const [documentsLoading, setDocumentsLoading] = useState(false);
  const [documentsLoadError, setDocumentsLoadError] = useState<string | null>(null);
  const [activeRouteThreadId, setActiveRouteThreadId] = useState<number | null>(
    () => readRouteThreadId()
  );
  const generalProjectSessionScope =
    auth.status === "authenticated"
      ? `authenticated:${auth.token ?? "local"}`
      : auth.status;
  const lastGuardianPathRef = useRef<string | null>(
    typeof window !== "undefined" && resolveViewFromPathname(window.location.pathname) === "guardian"
      ? resolvePathForView("guardian", readRouteThreadId())
      : null
  );
  const [generalProjectId, setGeneralProjectId] = useState<number | null>(() => {
    if (typeof window === "undefined") return null;
    const raw = window.localStorage.getItem("cfy.generalProjectId");
    if (raw == null) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
  });
  const [generalProjectIdSource, setGeneralProjectIdSource] =
    useState<GeneralProjectIdSource>(() => {
      if (typeof window === "undefined") return "validated";
      return window.localStorage.getItem("cfy.generalProjectId") ? "storage" : "validated";
    });
  const lastFetchedGeneralProjectSessionScopeRef = React.useRef<string | null>(null);
  const [generalProjectValidation, setGeneralProjectValidation] = useState<{
    sessionScope: string;
    projectIds: number[];
  } | null>(null);
  const generalProjectIsValidatedForCurrentAuth =
    generalProjectValidation?.sessionScope === generalProjectSessionScope;
  const [guardianSidebarSnapshot, setGuardianSidebarSnapshot] =
    useState<GuardianSidebarSnapshot | null>(null);
  const phoneSidebarHydrationAttemptedRef = useRef(false);
  const [documentsScope, setDocumentsScope] = useState<DocumentsScope>(() =>
    selectDocumentsProject(null)
  );
  const runtimeVersion = React.useSyncExternalStore(subscribeRuntimeConfigState, getRuntimeConfigVersion);
  // A focus request belongs only to this discovery
  // session, even if another endpoint or account reuses the same document id.
  const librarySession = useMemo(
    () => ({ auth, runtimeVersion, documentsScope, activeRoomId, startupLocked }),
    [auth, runtimeVersion, documentsScope, activeRoomId, startupLocked]
  );
  const [focusRequest, setFocusRequest] = useState<{
    session: typeof librarySession;
    origin: LibraryOrigin;
    resume?: { visits: Visit[]; projectId: number };
    returning: boolean;
    sequence: number;
  } | null>(null);
  const conversationOrigin = useMemo(
    () => ({ current: null as ConversationOrigin | null }),
    [auth, runtimeVersion, activeRoomId, startupLocked]
  );
  const [handoff, setHandoff] = useState<{
    owner: typeof conversationOrigin;
    origin: ConversationOrigin;
    reader?: { session: typeof librarySession; origin: LibraryOrigin; visits: Visit[]; projectId: number; sequence: number };
    question?: QuestionSelection;
  }>();
  const returned =
    handoff?.owner === conversationOrigin && view === "guardian" ? handoff : undefined;
  React.useLayoutEffect(() => {
    if (handoff && !returned) setHandoff(undefined);
  }, [handoff, returned]);
  const focusSequence = useRef(0);
  const focusedBack = useRef<(() => void) | null>(null);
  const reader = returned?.reader?.session === librarySession ? returned.reader : undefined;
  const focused =
    focusRequest?.session === librarySession &&
    (view === "library" || (reader && focusRequest.resume && focusRequest.sequence === reader.sequence))
      ? focusRequest
      : null;
  React.useLayoutEffect(() => {
    if (focusRequest && !focused) setFocusRequest(null);
  }, [focusRequest, focused]);

  const openInSpaces = (origin: LibraryOrigin) => {
    if (getAuthState() !== auth || getRuntimeConfigVersion() !== runtimeVersion) return;
    // Back dismisses this layer. No document, account or scope goes into history.
    if (!focused) window.history.pushState({ spacesFocus: true }, "");
    setFocusRequest({ session: librarySession, origin, returning: false, sequence: ++focusSequence.current });
  };
  // A return overlays the existing conversation. Its task observer, composer
  // and session tab stay mounted. Only a new Ask may stage another selector.
  const returnToReader = () => {
    if (!returned || !reader || focused || getAuthState() !== auth ||
        getRuntimeConfigVersion() !== runtimeVersion || focusSequence.current !== reader.sequence) return;
    const owner = conversationOrigin.current;
    if (owner?.spine !== returned.origin.spine || owner.tabId !== returned.origin.tabId ||
        owner.threadId !== returned.origin.threadId || owner.projectId !== reader.projectId) return;
    window.history.pushState({ spacesFocus: true }, "");
    setFocusRequest({
      session: reader.session,
      origin: reader.origin,
      sequence: reader.sequence,
      returning: false,
      resume: reader,
    });
  };
  const closeReader = () => {
    setFocusRequest(null);
    if (window.history.state?.spacesFocus) window.history.back();
  };
  const dismissFocus = useCallback(() => {
    setFocusRequest((current) => current && { ...current, returning: true });
  }, []);
  useEffect(() => {
    if (!focused || focused.returning) return;
    const origin = window.location.href;
    function handleBack(event: PopStateEvent) {
      // Keep one shell marker. Only the focused host knows the local trail.
      if (event.isTrusted && window.location.href === origin && focusedBack.current) {
        window.history.pushState({ spacesFocus: true }, "");
        focusedBack.current();
      } else if (focused?.resume) {
        setFocusRequest(null);
      } else {
        dismissFocus();
      }
    }
    window.addEventListener("popstate", handleBack);
    return () => window.removeEventListener("popstate", handleBack);
  }, [focused, dismissFocus]);

  const documentsEntrySeededRef = useRef(false);
  const [documentsScopeReady, setDocumentsScopeReady] = useState(false);
  const guardianProjectFallbackId = useMemo<number | null>(
    () =>
      !generalProjectIsValidatedForCurrentAuth || generalProjectIdSource === "storage"
        ? null
        : generalProjectId,
    [generalProjectId, generalProjectIdSource, generalProjectIsValidatedForCurrentAuth]
  );
  const seedDocumentsScopeFromGuardian = useCallback(() => {
    if (guardianSidebarSnapshot == null && guardianProjectFallbackId == null) {
      return false;
    }
    setDocumentsScope(
      seedDocumentsScope(guardianSidebarSnapshot, guardianProjectFallbackId)
    );
    setDocumentsScopeReady(true);
    return true;
  }, [guardianProjectFallbackId, guardianSidebarSnapshot]);
  const handleGuardianSidebarSnapshot = useCallback(
    (snapshot: GuardianSidebarSnapshot) => {
      setGuardianSidebarSnapshot(snapshot);
    },
    []
  );
  const documentsSidebarThreads = guardianSidebarSnapshot?.threads ?? [];
  const documentsSidebarThreadsForRender = useMemo<Thread[]>(
    () => documentsSidebarThreads.map((thread) => ({ ...thread, messages: [] })),
    [documentsSidebarThreads]
  );
  const documentsSidebarPersistence = useMemo(
    () => ({ tabStorageKey: "cfy.documents.sidebarTab", projectStorageKey: null }),
    []
  );
  useEffect(() => {
    if (typeof window === "undefined") return undefined;
    const syncRouteThread = () => {
      const routeView = resolveViewFromPathname(window.location.pathname);
      const routeThreadId = readRouteThreadId();
      if (routeThreadId != null) {
        setActiveRouteThreadId(routeThreadId);
      } else if (routeView !== "documents") {
        setActiveRouteThreadId(null);
      }
    };
    syncRouteThread();
    window.addEventListener("popstate", syncRouteThread);
    window.addEventListener("cfy:threads:refresh", syncRouteThread as EventListener);
    return () => {
      window.removeEventListener("popstate", syncRouteThread);
      window.removeEventListener(
        "cfy:threads:refresh",
        syncRouteThread as EventListener
      );
    };
  }, []);
  useEffect(() => {
    if (view !== "documents" && view !== "library") {
      documentsEntrySeededRef.current = false;
      setDocumentsScopeReady(false);
      return;
    }
    if (documentsEntrySeededRef.current) return;
    if (seedDocumentsScopeFromGuardian()) {
      documentsEntrySeededRef.current = true;
    }
  }, [seedDocumentsScopeFromGuardian, view]);
  useEffect(() => {
    if (typeof window === "undefined") return;
    if (view !== "guardian") return;

    lastGuardianPathRef.current = resolvePathForView("guardian", activeRouteThreadId);
  }, [activeRouteThreadId, view]);
  const navigateToView = useCallback(
    (nextView: AppShellView) => {
      if (
        (nextView === "documents" || nextView === "library") &&
        view !== "documents" &&
        view !== "library" &&
        !documentsEntrySeededRef.current
      ) {
        if (seedDocumentsScopeFromGuardian()) {
          documentsEntrySeededRef.current = true;
        }
      }
      if (resolveMobileApplicationView(nextView) != null) {
        if (nextView === "guardian") {
          setIsApplicationNavigationExpanded(false);
        } else if (view === "guardian") {
          setIsApplicationNavigationExpanded(true);
        }
      }
      setIsPhoneSidebarOpen(false);
      setActiveRoomId(null);
      setView(nextView);
      // The Inspector is internal to Settings; it has no URL route of its own.
      if (nextView === "configurationInspector" || typeof window === "undefined") return;

      const nextPath = resolvePathForView(nextView, activeRouteThreadId);
      if (window.location.pathname !== nextPath) {
        window.history.pushState({}, "", nextPath);
      }
      window.dispatchEvent(new PopStateEvent("popstate"));
    },
    [activeRouteThreadId, seedDocumentsScopeFromGuardian, view]
  );
  const returnToGuardian = useCallback(() => {
    if (typeof window === "undefined") return;

    setIsApplicationNavigationExpanded(false);
    setIsPhoneSidebarOpen(false);
    setActiveRoomId(null);
    const nextPath =
      lastGuardianPathRef.current ?? resolvePathForView("guardian", activeRouteThreadId);
    if (window.location.pathname !== nextPath) {
      window.history.pushState({}, "", nextPath);
    }
    window.dispatchEvent(new PopStateEvent("popstate"));
  }, [activeRouteThreadId]);
  const navigateToThread = useCallback((threadId: string | number | null) => {
    setIsApplicationNavigationExpanded(false);
    setIsPhoneSidebarOpen(false);
    setActiveRoomId(null);
    setView("guardian");
    if (typeof window === "undefined") return;

    const normalizedThreadId =
      threadId == null ? null : Number.parseInt(String(threadId), 10);
    const nextPath = resolvePathForView(
      "guardian",
      normalizedThreadId != null && Number.isFinite(normalizedThreadId)
        ? normalizedThreadId
        : null
    );
    if (window.location.pathname !== nextPath) {
      window.history.pushState({}, "", nextPath);
    }
    window.dispatchEvent(new PopStateEvent("popstate"));
  }, []);
  const handleDocumentsSidebarProjectChange = useCallback(
    (projectId: string | null) => {
      setDocumentsScope(selectDocumentsProject(projectId));
      setDocumentsScopeReady(true);
      documentsEntrySeededRef.current = true;
    },
    []
  );
  const handleDocumentsSidebarThreadSelect = useCallback(
    (threadId: string) => {
      setDocumentsScope((currentScope) =>
        selectDocumentsThread(
          threadId,
          documentsSidebarThreads,
          currentScope.projectId
        )
      );
      setDocumentsScopeReady(true);
      documentsEntrySeededRef.current = true;
    },
    [documentsSidebarThreads]
  );
  const handleGuardianProjectChange = useCallback(
    (projectId: string | null) => {
      if (projectId == null) return;
      const normalizedProjectId = Number.parseInt(String(projectId), 10);
      if (
        generalProjectIsValidatedForCurrentAuth &&
        generalProjectValidation?.projectIds.includes(normalizedProjectId) &&
        Number.isFinite(normalizedProjectId) &&
        normalizedProjectId > 0
      ) {
        setGeneralProjectIdSource("user");
        setGeneralProjectId(normalizedProjectId);
      }
    },
    [generalProjectIsValidatedForCurrentAuth, generalProjectValidation]
  );
  const openSettings = useCallback(() => navigateToView("settings"), [navigateToView]);
  const [documentsSource, setDocumentsSource] = useState<"default" | "cache" | "backend">(() => {
    if (typeof window === "undefined") return "default";
    return readCachedDocuments() ? "cache" : "default";
  });
  useEffect(() => {
    if (typeof window === "undefined") return;
    if (documentsSource === "default") return;
    const cacheable = documents.filter((d) => !d.mock);
    try {
      localStorage.setItem("cfy.documents", JSON.stringify(cacheable));
    } catch {}
  }, [documents, documentsSource]);
  useEffect(() => {
    if (typeof window === "undefined" || generalProjectId == null) return;
    try {
      window.localStorage.setItem("cfy.generalProjectId", String(generalProjectId));
      window.localStorage.setItem("cfy.defaultProjectId", String(generalProjectId));
    } catch {}
  }, [generalProjectId]);
  useEffect(() => {
    if (typeof window === "undefined") return;
    if (generalProjectId != null) return;
    try {
      window.localStorage.removeItem("cfy.generalProjectId");
      window.localStorage.removeItem("cfy.defaultProjectId");
    } catch {}
  }, [generalProjectId]);
  useEffect(() => {
    if (typeof window === "undefined") return;
    try {
      if (
        generalProjectIsValidatedForCurrentAuth &&
        generalProjectId != null &&
        generalProjectIdSource !== "storage"
      ) {
        window.localStorage.setItem("cfy.generalProjectIdTrusted", "1");
      } else {
        window.localStorage.removeItem("cfy.generalProjectIdTrusted");
      }
    } catch {}
  }, [generalProjectId, generalProjectIdSource, generalProjectIsValidatedForCurrentAuth]);

  useEffect(() => {
    let cancelled = false;
    if (startupLocked) {
      return () => {
        cancelled = true;
      };
    }
    if (lastFetchedGeneralProjectSessionScopeRef.current === generalProjectSessionScope) {
      return () => {
        cancelled = true;
      };
    }
    if (!checkAuthGate(auth, "projects list load")) {
      return () => {
        cancelled = true;
      };
    }
    const requestSessionScope = generalProjectSessionScope;
    lastFetchedGeneralProjectSessionScopeRef.current = requestSessionScope;
    (async () => {
      try {
        const response = await api.get("/api/projects");
        const currentAuth = getAuthState();
        if (
          cancelled ||
          currentAuth.status !== "authenticated" ||
          `authenticated:${currentAuth.token ?? "local"}` !== requestSessionScope
        ) return;
        const payload = response?.data ?? response;
        const list = Array.isArray(payload)
          ? payload
          : Array.isArray(payload?.projects)
          ? payload.projects
          : [];
        const projectIds = list.flatMap((project: unknown) => {
          if (project == null || typeof project !== "object") return [];
          const row = project as Record<string, unknown>;
          const id = Number(row.id ?? row.project_id);
          return Number.isFinite(id) && id > 0 ? [id] : [];
        });
        const defaultProject = findDefaultProjectId(list);
        const currentProjectValid = hasProjectId(list, generalProjectId);
        const nextProjectId = currentProjectValid ? generalProjectId : defaultProject;
        setGeneralProjectValidation({ sessionScope: requestSessionScope, projectIds });
        if (nextProjectId !== generalProjectId) {
          setGeneralProjectId(nextProjectId);
        }
        setGeneralProjectIdSource("validated");
      } catch (err) {
        if (cancelled) return;
        console.warn("[projects] failed to resolve default project", err);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [auth, generalProjectId, generalProjectSessionScope, startupLocked]);
  useEffect(() => {
    let cancelled = false;
    if (view !== "documents" || !documentsScopeReady) {
      setDocumentsLoading(false);
      return () => {
        cancelled = true;
      };
    }
    if (startupLocked) {
      return () => {
        cancelled = true;
      };
    }
    if (!checkAuthGate(auth, "documents list load")) {
      setDocumentsLoading(false);
      return () => {
        cancelled = true;
      };
    }
    (async () => {
      setDocumentsLoading(true);
      setDocumentsLoadError(null);
      try {
        const params = getDocumentScopeQuery(documentsScope);
        const res = await api.get("/media/document-artifacts", { params });
        const docs = unwrapDocumentArray(res?.data);
        if (cancelled) return;
        const normalized = dedupeDocItems(
          docs.map((d: any, idx: number) => normalizeDoc(d, idx))
        );
        setDocuments(normalized);
        setDocumentsSource("backend");
        setDocumentsLoadError(null);
      } catch (err) {
        if (cancelled) return;
        setDocumentsLoadError(
          err?.message || "Failed to load project documents."
        );
        console.warn("[documents] failed to load backend documents", err);
      } finally {
        if (!cancelled) setDocumentsLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [auth, documentsScope, documentsScopeReady, startupLocked, view]);
  const [codexEntries, setCodexEntries] = useState<CodexEntrySummary[]>([]);
  useEffect(() => {
    let cancelled = false;
    if (startupLocked) {
      return () => {
        cancelled = true;
      };
    }
    if (!codexCapabilityReady) {
      return () => {
        cancelled = true;
      };
    }
    if (codexCapability === "unavailable") {
      setCodexEntries([]);
      return () => {
        cancelled = true;
      };
    }
    (async () => {
      try {
        const entries = await listCodexEntries();
        if (!cancelled) setCodexEntries(entries);
      } catch (err) {
        console.warn("[codex] failed to load entries", err);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [codexCapability, codexCapabilityReady, startupLocked]);
  const codexDocs = useMemo<DocItem[]>(() => {
    if (!Array.isArray(codexEntries)) return [];
    return codexEntries.map((e, idx) => ({
      id: e?.id || `codex-${idx}`,
      name: e?.title || "Untitled Codex Entry",
      title: e?.title || "Untitled Codex Entry",
      ext: ((e?.ext || "codex") as keyof ExtColors),
      type: "codex_entry" as const,
      createdAt: e?.created_at,
      mock: false,
    }));
  }, [codexEntries]);
  const scopedDocuments = useMemo<DocItem[]>(() => documents, [documents]);
  const allDocuments = useMemo<DocItem[]>(
    () =>
      documentsScope.kind === "thread"
        ? scopedDocuments
        : dedupeDocItems([...codexDocs, ...scopedDocuments]),
    [codexDocs, documentsScope.kind, scopedDocuments]
  );
  const documentsUploadScope = useMemo(
    () => getDocumentUploadScope(documentsScope),
    [documentsScope]
  );
  const baseColor = accountAppearance.settings.base_color;
  const setBaseColor = useCallback((value: string) => accountPresentation.update({ base_color: value }, accountAppearance.epoch), [accountAppearance.epoch]);
  const depth = accountAppearance.settings.background_depth;
  const setDepth = useCallback((value: number) => accountPresentation.update({ background_depth: value }, accountAppearance.epoch), [accountAppearance.epoch]);
  const fade = accountAppearance.settings.background_fade;
  const setFade = useCallback((value: number) => accountPresentation.update({ background_fade: value }, accountAppearance.epoch), [accountAppearance.epoch]);
  const [dashboardThreadRows, setDashboardThreadRows] = useState<number>(() => {
    if (typeof window === "undefined") return 2;
    const raw = Number(window.localStorage.getItem("cfy.dashboard.threadRows"));
    if (!Number.isFinite(raw)) return 2;
    return Math.max(1, Math.min(4, Math.round(raw)));
  });
  // Surface Tuning — manual "True Tone" for shared AppShell surfaces.
  // Defaults (50 / 0) preserve the existing neutral look exactly.
  const surfaceDepth = accountAppearance.settings.surface_depth;
  const setSurfaceDepth = useCallback((value: number) => accountPresentation.update({ surface_depth: value }, accountAppearance.epoch), [accountAppearance.epoch]);
  // Surface Warmth — restored bidirectional material control (-100–100).
  // Positive Light-mode values use the expanded cream/yellow paper curve.
  const surfaceWarmth = accountAppearance.settings.surface_warmth;
  const setSurfaceWarmth = useCallback((value: number) => accountPresentation.update({ surface_warmth: value }, accountAppearance.epoch), [accountAppearance.epoch]);

  // Glass Treatment — a material axis orthogonal to every other appearance
  // axis per ADR-064. Stored under its own key and never derived from the
  // theme mode, Surface Depth, Surface Warmth, Paper Tone, or Accent.
  // The saved preference is held separately from the effective treatment so
  // an accessibility override never rewrites the user's choice.
  const glassTreatment = accountAppearance.settings.glass_treatment;
  const [reducedTransparency, setReducedTransparency] = useState<boolean>(
    () => prefersReducedTransparency()
  );
  useEffect(() => onReducedTransparencyChange(setReducedTransparency), []);
  const glassMaterial = useMemo(
    () => resolveGlassMaterial(glassTreatment, { reducedTransparency }),
    [glassTreatment, reducedTransparency]
  );
  const setGlassTreatment = useCallback((next: GlassTreatment) => {
    accountPresentation.update({ glass_treatment: next }, accountAppearance.epoch);
  }, [accountAppearance.epoch]);
  useEffect(() => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("cfy.dashboard.threadRows", String(dashboardThreadRows));
    }
  }, [dashboardThreadRows]);

  /* ─────────────────────────────────────────────────────────────────────────────
     🌈 SECTION: Color Helpers and Gradient Generators
     These little functions help convert between color formats and generate
     lightened/darkened versions for backgrounds and gradients.
     ───────────────────────────────────────────────────────────────────────────── */
  function hexToRgb(hex: string) {
    const n = hex.replace("#", "");
    const v = n.length === 3 ? n.split("").map((c) => c + c).join("") : n;
    const num = parseInt(v, 16);
    return { r: (num >> 16) & 255, g: (num >> 8) & 255, b: num & 255 };
  }
  function rgbToHsl(r: number, g: number, b: number) {
    r /= 255; g /= 255; b /= 255;
    const max = Math.max(r, g, b), min = Math.min(r, g, b);
    let h = 0, s = 0; const l = (max + min) / 2;
    if (max !== min) {
      const d = max - min;
      s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
      switch (max) {
        case r: h = (g - b) / d + (g < b ? 6 : 0); break;
        case g: h = (b - r) / d + 2; break;
        case b: h = (r - g) / d + 4; break;
      }
      h /= 6;
    }
    return { h: h * 360, s: s * 100, l: l * 100 };
  }
  function hslToHex(h: number, s: number, l: number) {
    s /= 100; l /= 100;
    const c = (1 - Math.abs(2 * l - 1)) * s;
    const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
    const m = l - c / 2;
    let r = 0, g = 0, b = 0;
    if (0 <= h && h < 60) { r = c; g = x; }
    else if (60 <= h && h < 120) { r = x; g = c; }
    else if (120 <= h && h < 180) { g = c; b = x; }
    else if (180 <= h && h < 240) { g = x; b = c; }
    else if (240 <= h && h < 300) { r = x; b = c; }
    else { r = c; b = x; }
    const to255 = (v: number) => Math.round((v + m) * 255);
    const out = (n: number) => n.toString(16).padStart(2, "0");
    return `#${out(to255(r))}${out(to255(g))}${out(to255(b))}`;
  }
  function lighten(hex: string, amount: number) {
    const { r, g, b } = hexToRgb(hex);
    const { h, s, l } = rgbToHsl(r, g, b);
    const nl = Math.min(100, l + amount * 100);
    return hslToHex(h, s, nl);
  }
  function darken(hex: string, amount: number) {
    const { r, g, b } = hexToRgb(hex);
    const { h, s, l } = rgbToHsl(r, g, b);
    const nl = Math.max(0, l - amount * 100);
    return hslToHex(h, s, nl);
  }

  /* ─────────────────────────────────────────────────────────────────────────────
     🎚️ SECTION: Surface Tuning Derivation
     Surface Depth is applied via HSL lightness shift to both light and dark.
     Surface Warmth is bidirectional; positive Light values use the perceptual
     paper curve while Dark and cool values retain the original color theory.
     ───────────────────────────────────────────────────────────────────────────── */
  function tuneSurfaceDepth(baseHex: string, depthNorm: number): string {
    const { r, g, b } = hexToRgb(baseHex);
    const { h, s, l } = rgbToHsl(r, g, b);
    const depthShift = depthNorm * 9; // ±9% lightness around the base
    const newL = Math.max(0, Math.min(100, l + depthShift));
    return hslToHex(h, s, newL);
  }

  /* ─────────────────────────────────────────────────────────────────────────────
     🖼️ SECTION: App-wide Visual Background Handling
     - If no wallpaper is set, we use a smooth color gradient based on the base color.
     - If wallpaper is set, we overlay a subtle gradient to help the theme (light/dark)
       be visually obvious, regardless of the wallpaper image.
     ───────────────────────────────────────────────────────────────────────────── */
  const accent = baseColor;
  const accentWeak = baseColor;
  const accentStrong = baseColor;
  const accentContrast = getReadableTextColor(accentStrong);
  const bgStyleNoWallpaper = (() => {
    const start = lighten(baseColor, fade * 0.6);
    const end = darken(baseColor, depth * 0.8);
    return { background: `linear-gradient(to bottom, ${start}, ${end})` } as React.CSSProperties;
  })();
  const backgroundStyle: React.CSSProperties = (() => {
    if (!wallpaper || !renderableWallpaper) return bgStyleNoWallpaper;
    // Overlay gradient with alpha to bias the scene per theme
    const clamp = (n: number, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, n));
    const f = clamp(fade);
    const d = clamp(depth);
    let start = "rgba(255,255,255,0.0)";
    let end = "rgba(255,255,255,0.0)";
    if (resolved === "dark") {
      // dark: emphasize depth (heavier overlay), minimal fade
      start = `rgba(0,0,0,${(d * 0.7).toFixed(3)})`;
      end = `rgba(0,0,0,${(f * 0.35).toFixed(3)})`;
    } else {
      // light: emphasize fade (brighter wash), low depth
      start = `rgba(255,255,255,${(f * 0.5).toFixed(3)})`;
      end = `rgba(255,255,255,${(d * 0.25).toFixed(3)})`;
    }
    return {
      backgroundImage: `linear-gradient(135deg, ${start}, ${end}), url(${renderableWallpaper})`,
      backgroundSize: "cover",
      backgroundPosition: "center",
      backgroundRepeat: "no-repeat",
    } as React.CSSProperties;
  })();

  /* ────────────────────────────────────────────────────────────────────────────
     🎨 SECTION: Wallpaper-Facing Chrome Contrast

     The utility cluster renders *outside* the glass dock, directly on the
     wallpaper. Global --text/--icon are derived from the theme mode alone, so
     they are correct for opaque material surfaces but wrong here: white text
     disappears against bright bokeh. Sample the actual backdrop behind this
     cluster and derive a scoped foreground plus a contrast-safe backing.

     Deliberately scoped. Global tokens and their ~135 consumers are left
     untouched; only the top-chrome utility cluster consumes these.
     ──────────────────────────────────────────────────────────────────────────── */
  const wallpaperWash = useMemo(() => {
    const clamp = (n: number, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, n));
    if (!wallpaper || !renderableWallpaper) {
      // No wallpaper: the gradient wash below is the entire backdrop.
      return {
        color: { r: 255, g: 255, b: 255 } as const,
        startAlpha:
          resolved === "dark" ? clamp(depth) * 0.7 : clamp(fade) * 0.5,
        endAlpha: resolved === "dark" ? clamp(fade) * 0.35 : clamp(depth) * 0.25,
      };
    }
    return resolved === "dark"
      ? {
          color: { r: 0, g: 0, b: 0 } as const,
          startAlpha: clamp(depth) * 0.7,
          endAlpha: clamp(fade) * 0.35,
        }
      : {
          color: { r: 255, g: 255, b: 255 } as const,
          startAlpha: clamp(fade) * 0.5,
          endAlpha: clamp(depth) * 0.25,
        };
  }, [wallpaper, renderableWallpaper, resolved, fade, depth]);

  const wallpaperUnderlay = useMemo(() => {
    // The vertical gradient the shell paints for this element family when no
    // wallpaper is set. Passed as endpoints (not a flattened midpoint) because
    // it varies with vertical position, and the sampler evaluates it per
    // sample. Approximation: with a wallpaper set, the viewport and the
    // refractive layer also sit beneath, which this does not model.
    const toRgb = (hex: string) => {
      const clean = hex.replace("#", "");
      const parse = (index: number) => {
        const value = parseInt(clean.slice(index * 2, index * 2 + 2), 16);
        return Number.isFinite(value) ? value : 128;
      };
      return { r: parse(0), g: parse(1), b: parse(2) };
    };
    return {
      top: toRgb(lighten(baseColor, fade * 0.6)),
      bottom: toRgb(darken(baseColor, depth * 0.8)),
    };
  }, [baseColor, fade, depth]);

  const topChromeContrast = useBackdropLuminance({
    src: renderableWallpaper,
    elementRef: shellSurfaceRef,
    regionRef: utilityClusterRef,
    wash: wallpaperWash,
    // What a transparent wallpaper pixel reveals.
    underlay: wallpaperUnderlay,
    mode: resolved,
  });

  // Scoped tokens. `--top-chrome-scrim` stays opaque while sampling is
  // unresolved, so a stale or unguarded foreground is never exposed.
  const topChromeStyleVars = {
    "--top-chrome-fg": toRgba(topChromeContrast.foreground, 1),
    "--top-chrome-fg-muted": toRgba(topChromeContrast.foregroundMuted, 0.78),
    "--top-chrome-scrim": toRgba(
      topChromeContrast.backing,
      topChromeContrast.backingAlpha
    ),
    "--top-chrome-scrim-active": topChromeContrast.needsBacking
      ? "1"
      : "0",
  } as React.CSSProperties;

  const panelSheetBase = resolved === "dark" ? "#1b1b1d" : "#f1ede8";
  const chipBgBase = resolved === "dark" ? "#262629" : "#e9e4dc";
  // Surface Depth (affects both themes equally).
  const depthNorm = (surfaceDepth - 50) / 50;
  const warmedPanelSheet = applySurfaceWarmth(
    panelSheetBase,
    surfaceWarmth,
    resolved
  );
  const warmedChipBg = applySurfaceWarmth(chipBgBase, surfaceWarmth, resolved);
  const panelSheet = tuneSurfaceDepth(warmedPanelSheet, depthNorm);
  const panelBg = panelSheet;
  const chipBg = tuneSurfaceDepth(warmedChipBg, depthNorm);
  // Global: soften panel border
  const panelBorder = resolved === "dark" ? "rgba(255,255,255,0.10)" : "rgba(17,24,39,0.08)";
  const panelSheetBorder = resolved === "dark" ? "rgba(255,255,255,0.18)" : "rgba(17,24,39,0.14)";
  const textColor = resolved === "dark" ? "#ffffff" : "#111827";
  const mutedColor = resolved === "dark" ? "rgba(255,255,255,0.88)" : "#374151";
  const subtleTextColor =
    resolved === "dark" ? "rgba(255,255,255,0.72)" : "#6b7280";
  const iconMutedColor =
    resolved === "dark" ? "rgba(255,255,255,0.76)" : "#4b5563";
  const surfaceHover =
    resolved === "dark" ? "rgba(255,255,255,0.08)" : "rgba(17,24,39,0.06)";
  const surfaceSoft =
    resolved === "dark" ? "rgba(255,255,255,0.04)" : "rgba(17,24,39,0.04)";
  const chipBorder =
    resolved === "dark" ? "rgba(255,255,255,0.16)" : "rgba(17,24,39,0.10)";
  const textOnAccent = resolved === "dark" ? "#f9fafb" : "#111827";
  const infoSurface =
    resolved === "dark" ? "rgba(96,165,250,0.18)" : "#dbeafe";
  const infoText = resolved === "dark" ? "#bfdbfe" : "#1d4ed8";
  const tagSurface =
    resolved === "dark" ? "rgba(192,132,252,0.18)" : "#f3e8ff";
  const tagText = resolved === "dark" ? "#e9d5ff" : "#7e22ce";
  const dangerSurface =
    resolved === "dark" ? "rgba(248,113,113,0.16)" : "#fef2f2";
  const dangerBorder =
    resolved === "dark" ? "rgba(248,113,113,0.32)" : "#fecaca";
  const dangerText = resolved === "dark" ? "#fecaca" : "#991b1b";
  // Local-only: translucent bezel for Dashboard cards
  const panelBezel = resolved === "dark" ? "rgba(255,255,255,0.14)" : "rgba(17,24,39,0.12)";
  const panelBorderStrong = resolved === "dark" ? "rgba(255,255,255,0.22)" : "rgba(17,24,39,0.16)";
  const shellViewportProfile = useShellViewportProfile();
  const mobileShellProfile = useMemo(
    () => getMobileShellProfile(shellViewportProfile),
    [shellViewportProfile]
  );
  const isPhoneShell = mobileShellProfile.active;
  const isFocusedBrowser = browserPresentation === "focused" && !isPhoneShell;
  const appShellPresentationProfile = resolveAppShellPresentationProfile(
    view,
    isPhoneShell
  );
  const isPhoneFrameFirstShell =
    activeRoomId == null &&
    appShellPresentationProfile === "phone_frame_first";
  const isNarrowGuardianFrameShell =
    isPhoneFrameFirstShell && view === "guardian";
  const isNonGuardianPhoneFrameShell =
    isPhoneFrameFirstShell && view !== "guardian";
  const showFocusedAppSidebar = isFocusedBrowser && view !== "guardian";
  useEffect(() => {
    const previousView = previousApplicationViewRef.current;
    previousApplicationViewRef.current = view;
    setIsPhoneSidebarOpen(false);
    if (!isPhoneShell || resolveMobileApplicationView(view) == null) return;
    if (view === "guardian") {
      setIsApplicationNavigationExpanded(false);
      return;
    }
    if (previousView === "guardian") {
      setIsApplicationNavigationExpanded(true);
    }
  }, [isPhoneShell, view]);
  useEffect(() => {
    if (
      !isPhoneShell ||
      resolveMobileApplicationView(view) == null ||
      view === "guardian" ||
      guardianSidebarSnapshot != null ||
      phoneSidebarHydrationAttemptedRef.current ||
      !checkAuthGate(auth, "phone sidebar threads load")
    ) {
      return;
    }

    phoneSidebarHydrationAttemptedRef.current = true;
    let cancelled = false;
    void api
      .get(buildChatThreadsPath(), { params: { limit: 50, offset: 0 } })
      .then((response) => {
        if (cancelled) return;
        const data = response?.data;
        const rawThreads = Array.isArray(data?.threads)
          ? data.threads
          : Array.isArray(data)
            ? data
            : [];
        const threads = rawThreads
          .map(mapPhoneSidebarThread)
          .filter((thread): thread is Thread => thread != null && !thread.archivedAt);
        setGuardianSidebarSnapshot({
          threads,
          activeThreadId: activeRouteThreadId,
          selectedProjectId: null,
          selectedProjectName: null,
          activeThreadProjectId: null,
        });
      })
      .catch((error) => {
        if (!cancelled) {
          console.warn("[app-shell] failed to hydrate phone sidebar threads", error);
          phoneSidebarHydrationAttemptedRef.current = false;
        }
      });
    return () => {
      cancelled = true;
      if (guardianSidebarSnapshot == null) {
        phoneSidebarHydrationAttemptedRef.current = false;
      }
    };
  }, [
    activeRouteThreadId,
    auth.ready,
    auth.status,
    guardianSidebarSnapshot,
    isPhoneShell,
    view,
  ]);
  const viewportInsets = useViewportInsets(isPhoneShell);
  const mobileTopNavDockStyle = useMemo<React.CSSProperties>(
    () => ({
      ...getMobileTopNavDockStyle(mobileShellProfile),
      width: mobileShellProfile.topNav.scrollable ? mobileShellProfile.topNav.width : "fit-content",
    }),
    [mobileShellProfile]
  );
  const mobileTopNavRailMotionState = useMemo(
    () => ({
      isPhoneShell,
      allowMomentumScroll: isPhoneShell,
    }),
    [isPhoneShell]
  );
  const mobileTopNavRailStyle = useMemo<React.CSSProperties>(
    () => getMobileTopNavRailStyle(mobileShellProfile, mobileTopNavRailMotionState),
    [mobileShellProfile, mobileTopNavRailMotionState]
  );
  const desktopTopNavRailStyle = useMemo<React.CSSProperties>(
    () =>
      isPhoneShell
        ? mobileTopNavRailStyle
        : {
            ...mobileTopNavRailStyle,
            flex: "0 1 auto",
            display: "inline-flex",
            width: "fit-content",
            maxWidth: "100%",
            paddingInline: "4px",
            overflowX: "auto",
            overflowY: "hidden",
          },
    [isPhoneShell, mobileTopNavRailStyle]
  );
  const mobileInteractionContext = useMobileNavFeedbackContext(isPhoneShell);
  const getMobileNavPillStyle = useCallback(
    (navView: AppShellView) =>
      getMobileNavPillSelectionStyle(
        mobileInteractionContext,
        activeRoomId == null && view === navView
      ),
    [activeRoomId, mobileInteractionContext, view]
  );

  /* ─────────────────────────────────────────────────────────────────────────────
     🏗️ SECTION: Modular Design Token Setup
     All main layout, color, and sizing tokens are set here, so the UI can
     consistently use them for spacing, shapes, and color across views.
     ───────────────────────────────────────────────────────────────────────────── */
  const styleVars = {
    /* === GENERAL LAYOUT TOKENS === */
    "--shell-viewport-height": `${viewportInsets.visualViewportHeight}px`,
    "--shell-viewport-offset-top": `${viewportInsets.visualViewportOffsetTop}px`,
    "--shell-layout-viewport-height": `${viewportInsets.layoutViewportHeight}px`,
    "--shell-keyboard-inset": `${viewportInsets.keyboardInset}px`,
    ...(isPhoneShell || shellViewportProfile.viewportClass === "small_tablet"
      ? {
          "--edge-chrome": shellViewportProfile.shellEdgeChrome,
          "--shell-gap": shellViewportProfile.shellGap,
          "--card-pad": shellViewportProfile.shellCardPad,
          "--viewport-radius": shellViewportProfile.viewportRadius,
        }
      : {}),
    "--pill-pad-y": isPhoneShell ? shellViewportProfile.shellCardPad : "11px", // Vertical padding for the navigation pill dock (controls thickness)
    "--page-gutter-top": shellViewportProfile.shellPageGutterTop,                // Fixed gutter under the pill dock
    "--dock-collapsed-page-gutter": "6px",
    "--page-pad": shellViewportProfile.viewportClass === "desktop" ? (layoutMode === "zen" ? "48px" : "0px") : "0px",  // Layout mode: zen (12px) or focus (0px)
    /* === CARD GEOMETRY === */

    /* === TILE / CHIP / ELEMENT SIZING === */
    "--project-tile-size": "72px",              // Project tile square size
    "--doc-chip-height": "48px",                // Height of document chips
    "--image-tile-size": "180px",               // Square preview image size

    /* === GRID CONTROL === */
    "--image-grid-gap": "var(--shell-gap)",     // Gap between images
    "--image-grid-cols": "auto-fit",            // Can be set to fixed or responsive

    /* === DIMENSION CONSTRAINTS === */
    "--min-h": shellViewportProfile.contentMinHeight,    // Viewport vertical floor
    "--card-height": shellViewportProfile.viewportClass === "desktop" ? "clamp(480px, 70vh, 800px)" : "auto", // Centralized card height
    "--shell-overlay-z": "2000",                         // Top floating surfaces (modals, consoles, popovers)

    /* === COLORS & SURFACE === */
    "--panel-bg": panelBg,
    "--panel-sheet": panelSheet,
    "--panel-sheet-border": panelSheetBorder,
    "--panel-border-strong": panelBorderStrong,
    "--chip-bg": chipBg,
    "--chip-border": chipBorder,
    "--panel-border": panelBorder,
    "--panel-bezel": panelBezel,
    "--text": textColor,
    "--muted": mutedColor,
    "--text-subtle": subtleTextColor,
    "--icon": textColor,
    "--icon-muted": iconMutedColor,
    "--surface-hover": surfaceHover,
    "--surface-soft": surfaceSoft,
    /* Surface Tuning raw inputs (consumed by AppShell-level derivation). */
    "--surface-depth": String(surfaceDepth),
    "--surface-warmth": String(surfaceWarmth),
    "--surface-sheet": panelSheet,
    "--surface-chip": chipBg,
    "--surface-depth-norm": depthNorm.toFixed(4),
    "--surface-warmth-norm": (surfaceWarmth / 100).toFixed(4),
    "--text-on-accent": textOnAccent,
    "--info-surface": infoSurface,
    "--info-text": infoText,
    "--tag-surface": tagSurface,
    "--tag-text": tagText,
    "--danger-surface": dangerSurface,
    "--danger-border": dangerBorder,
    "--danger-text": dangerText,
    "--accent": accent,
    "--accent-weak": accentWeak,
    "--accent-strong": accentStrong,
    "--pill-active-text": accentContrast,

  } as React.CSSProperties;


  /* ─────────────────────────────────────────────────────────────────────────────
     🎨 SECTION: Extension Colors and Gallery Defaults
     - We provide default colors for file extensions and allow user overrides.
     - Gallery images are seeded with a few examples but can be customized.
     ───────────────────────────────────────────────────────────────────────────── */
  const DEFAULT_EXT_COLORS: ExtColors = {
    pdf:   "#E23B3B", // red
    doc:   "#0EA5E9", // cyan-blue
    md:    "#6B7280", // slate gray
    png:   "#06B6D4", // teal
    sketch:"#F59E0B", // amber
    txt:   "#8B5CF6", // violet
    docx:  "#2563EB", // blue
    jpeg:  "#D946EF", // fuchsia
    codex: "#22C55E", // green for Codex entries
  };
  const [extColors, setExtColors] = useState<ExtColors>(() => {
    // Merge any saved colors with explicit defaults, so new keys get sensible values
    if (typeof window === "undefined") return DEFAULT_EXT_COLORS;
    try {
      const raw = localStorage.getItem("cfy.extColors");
      const saved = raw ? JSON.parse(raw) : {};
      return { ...DEFAULT_EXT_COLORS, ...saved } as ExtColors;
    } catch {
      return DEFAULT_EXT_COLORS;
    }
  });
  useEffect(() => { if (typeof window !== "undefined") localStorage.setItem("cfy.extColors", JSON.stringify(extColors)); }, [extColors]);
  const [gallery, setGallery] = useState<GalleryItem[]>(() => {
    const def = createSeededGalleryItems();
    if (typeof window === "undefined") return def;
    let hasUserUpload = false;
    try {
      hasUserUpload = Boolean(localStorage.getItem("cfy.hasUserUpload"));
      const raw = localStorage.getItem("cfy.gallery");
      if (!raw) {
        const initialGallery = hasUserUpload ? [] : def;
        localStorage.setItem("cfy.gallery", JSON.stringify(initialGallery));
        return initialGallery;
      }
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) return hasUserUpload ? [] : def;
      const normalized = parsed
        .map((item) => normalizeGalleryItem(item))
        .filter((item): item is GalleryItem => !!item);
      const userItems = normalized.filter((item) => !item.mock);
      if (userItems.length > 0) return userItems;
      return hasUserUpload ? [] : def;
    } catch {
      return hasUserUpload ? [] : def;
    }
  });
  useEffect(() => {
    if (typeof window === "undefined") return;
    // Keep a compact copy in storage; trim on quota errors to avoid crashes when large data URLs are present.
    const compact = (gallery || []).filter((g) => g && g.src).slice(0, 200);
    try {
      localStorage.setItem("cfy.gallery", JSON.stringify(compact));
    } catch (err) {
      console.warn("[gallery] failed to persist gallery; trimming cache", err);
      try {
        localStorage.setItem("cfy.gallery", JSON.stringify(compact.slice(0, 50)));
      } catch {}
    }
  }, [gallery]);

  // Ingestion API toggle (Labs)
  const [ingestionEnabled, setIngestionEnabled] = useState<boolean>(() => {
    if (typeof window === "undefined") return false;
    return localStorage.getItem("cfy.ingest.enabled") === "true";
  });
  useEffect(() => {
    if (typeof window !== "undefined") {
      localStorage.setItem("cfy.ingest.enabled", String(ingestionEnabled));
    }
  }, [ingestionEnabled]);

  // Clear mocks only after a real user upload. Selecting a seeded image as the
  // wallpaper changes `wallpaper` too, but must not consume the demo content.
  useEffect(() => {
    if (typeof window === "undefined") return;
    const hasUpload = !!localStorage.getItem("cfy.hasUserUpload");
    if (hasUpload) {
      const filteredGallery = gallery.filter((g) => !g.mock);
      if (filteredGallery.length !== gallery.length) setGallery(filteredGallery);
      const filteredDocs = documents.filter((d) => !d.mock);
      if (filteredDocs.length !== documents.length) setDocuments(filteredDocs);
    }
  }, [wallpaper]);

  // Listen for upload flag updates from other tabs
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === "cfy.hasUserUpload" && e.newValue) {
        const filteredGallery = gallery.filter((g) => !g.mock);
        if (filteredGallery.length !== gallery.length) setGallery(filteredGallery);
        const filteredDocs = documents.filter((d) => !d.mock);
        if (filteredDocs.length !== documents.length) setDocuments(filteredDocs);
      }
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [gallery, documents]);

  const deleteDocument = useCallback((doc: DocumentLike) => {
    if (doc.type === "codex_entry") return;
    const keepDoc = (d: DocItem) =>
      d.type === "codex_entry" ||
      (d.id !== doc.id && !(d.title === doc.title && d.ext === doc.ext));
    setDocuments((prev) => prev.filter(keepDoc));
  }, []);
  const deleteGalleryItem = useCallback((src: string) => {
    const targetSrc = normalizeGallerySrc(src);
    if (!targetSrc) return;
    setGallery((prev) =>
      prev.filter((g) => normalizeGallerySrc(g.src) !== targetSrc)
    );
  }, []);

  // Provide delete undo for documents
  useEffect(() => {
    const onDel = (e: Event) => {
      const detail = (e as CustomEvent).detail || {};
      const doc = detail.doc ? normalizeDoc(detail.doc) : null;
      if (!doc) return;
      const removed = documents.find(
        (x) =>
          x.id === doc.id ||
          ((x.title === doc.title || x.name === doc.name) && x.ext === doc.ext)
      );
      if (!removed) return;
      try {
        window.dispatchEvent(new CustomEvent("cfy:toast", { detail: { message: "Document deleted", actionLabel: "Undo", onAction: () => {
          setDocuments((prev) => [removed, ...prev]);
        }}}));
      } catch {}
    };
    window.addEventListener("cfy:documents:delete", onDel as EventListener);
    return () => window.removeEventListener("cfy:documents:delete", onDel as EventListener);
  }, [documents]);

  // Hook documents add from DocumentsView uploader
  useEffect(() => {
    const onAdd = (e: Event) => {
      const items = (e as CustomEvent).detail?.items || [];
      if (!Array.isArray(items) || items.length === 0) return;
      setDocumentsSource((prev) => (prev === "default" ? "cache" : prev));
      setDocuments((prev) =>
        dedupeDocItems([
          ...items.map((item: any, idx: number) => normalizeDoc(item, idx)),
          ...prev,
        ])
      );
    };
    window.addEventListener("cfy:documents:add", onAdd as EventListener);
    return () => window.removeEventListener("cfy:documents:add", onAdd as EventListener);
  }, []);

  // Hook gallery add from chat/uploader
  useEffect(() => {
    const onAdd = (e: Event) => {
      const items = (e as CustomEvent).detail?.items || [];
      if (!Array.isArray(items) || items.length === 0) return;
      const normalizedItems = items
        .map((item: any) => normalizeGalleryItem(item))
        .filter((item): item is GalleryItem => !!item);
      if (normalizedItems.length === 0) return;
      setGallery((prev) => {
        const existingItems = normalizedItems.some((item) => !item.mock)
          ? prev.filter((item) => !item.mock)
          : prev;
        const seen = new Set<string>();
        const merged = [...normalizedItems, ...existingItems].filter((g: any) => {
          const key = g?.src || g?.id;
          if (!key) return false;
          const sk = String(key);
          if (seen.has(sk)) return false;
          seen.add(sk);
          return true;
        });
        return merged;
      });
    };
    window.addEventListener("cfy:gallery:add", onAdd as EventListener);
    return () => window.removeEventListener("cfy:gallery:add", onAdd as EventListener);
  }, []);

  useEffect(() => {
    const onOpenProjectKnowledgeBase = (event: Event) => {
      const detail = (event as CustomEvent<{
        projectId?: string | number | null;
      }>).detail;
      const projectId = Number(detail?.projectId);
      if (Number.isFinite(projectId) && projectId > 0) {
        setDocumentsScope(selectDocumentsProject(projectId));
        setDocumentsScopeReady(true);
        documentsEntrySeededRef.current = true;
      }
      navigateToView("documents");
    };

    window.addEventListener(
      "cfy:project-kb:open",
      onOpenProjectKnowledgeBase as EventListener
    );
    return () =>
      window.removeEventListener(
        "cfy:project-kb:open",
        onOpenProjectKnowledgeBase as EventListener
      );
  }, [navigateToView]);

  // Gallery uploader
  const galleryUploader = useUploader({
    tag: "upload",
    projectId:
      generalProjectIsValidatedForCurrentAuth && generalProjectIdSource !== "storage"
        ? generalProjectId ?? undefined
        : undefined,
    disabled: !generalProjectIsValidatedForCurrentAuth,
    onImages: (items) => {
      if (getAuthState() !== auth) return;
      setGallery((prev) => {
        const normalizedItems = items
          .map((item: any) => normalizeGalleryItem(item))
          .filter((item): item is GalleryItem => !!item);
        if (normalizedItems.length === 0) return prev;
        const existingItems = normalizedItems.some((item) => !item.mock)
          ? prev.filter((item) => !item.mock)
          : prev;
        const seen = new Set<string>();
        const merged = [...normalizedItems, ...existingItems].filter((g: any) => {
          const key = g?.src || g?.id;
          if (!key) return false;
          const sk = String(key);
          if (seen.has(sk)) return false;
          seen.add(sk);
          return true;
        });
        return merged;
      });
    },
    onDocuments: (items) =>
      setDocuments((prev) => [
        ...(items || []).map((item: any, idx: number) => normalizeDoc(item, idx)),
        ...prev,
      ]),
    onAnyUpload: () => {},
  });
  const [prefill, setPrefill] = useState<string | undefined>(undefined);
  const [pendingComposerDocumentTiles, setPendingComposerDocumentTiles] = useState<
    DocumentContextTile[]
  >([]);
  const {
    isOpen: workspaceDrawerOpen,
    activeTab: workspaceDrawerTab,
    setActiveTab: setWorkspaceDrawerTab,
    open: openWorkspaceDrawer,
    close: closeWorkspaceDrawerUi,
  } = useWorkspaceUiState({
    routeContext: workspaceRouteContext,
  });
  const {
    explicitMode: explicitWorkspaceMode,
    paneRatio: workspacePaneRatio,
    minPaneRatio: minWorkspacePaneRatio,
    maxPaneRatio: maxWorkspacePaneRatio,
    primaryPaneRatio,
    workspacePaneBasis,
    primaryPaneBasis,
    primaryPaneMinWidth,
    workspacePaneMinWidth,
    layoutMode: workspaceLayoutMode,
    isWorkspaceDominant,
    ratioBucket: workspaceRatioBucket,
    setLayoutMode: setWorkspaceLayoutMode,
  } = useWorkspaceLayoutMode({
    isOpen: workspaceDrawerOpen,
    activeThreadId: activeRouteThreadId,
  });
  const handleWorkspaceDrawerTabChange = useCallback(
    (tab: WorkspaceDrawerTab) => {
      setWorkspaceDrawerTab(tab);
    },
    [setWorkspaceDrawerTab]
  );
  // Keep selection above the route-specific drawer so navigation and closing it
  // do not discard the document requested by Feed, Library, or chat.
  const [workspaceSelection, setWorkspaceSelection] = useState<{
    sessionScope: string;
    item: WorkspaceSelection;
  } | null>(null);
  const selectedWorkspaceItem =
    workspaceSelection && workspaceSelection.sessionScope === generalProjectSessionScope
      ? workspaceSelection.item
      : null;
  useEffect(() => {
    setWorkspaceSelection((previous) =>
      previous?.sessionScope === generalProjectSessionScope ? previous : null
    );
  }, [generalProjectSessionScope]);
  const handleWorkspaceSelectionChange = useCallback((item: WorkspaceSelection) => {
    setWorkspaceSelection({ sessionScope: generalProjectSessionScope, item });
  }, [generalProjectSessionScope]);

  const handleWorkspaceOpenRequest = useCallback(
    (request: WorkspaceOpenRequest) => {
      const doc = normalizeDoc(request.doc);
      handleWorkspaceSelectionChange({
        kind: "document",
        item: {
          id: doc.id!,
          filename: doc.name,
          title: doc.title,
          format: doc.ext,
          src_url: doc.src_url ?? "",
          artifact_type: doc.artifactType,
          content: doc.content,
          parsed_text: doc.parsed_text,
          mime_type: doc.mime_type,
          project_id: doc.projectId,
          thread_id: doc.threadId,
          created_at: doc.createdAt,
        },
      });
      setDocumentsSource((prev) => (prev === "default" ? "cache" : prev));
      setDocuments((prev) => dedupeDocItems([doc, ...prev]));
      navigateToView(request.targetView === "guardian" ? "guardian" : "documents");
      if (
        mobileShellProfile.workspace.autoOpenOnDocumentRequest ||
        workspaceDrawerOpen
      ) {
        openWorkspaceDrawer("inspector");
        return;
      }
      setWorkspaceDrawerTab("inspector");
      closeWorkspaceDrawerUi();
    },
    [
      closeWorkspaceDrawerUi,
      handleWorkspaceSelectionChange,
      mobileShellProfile.workspace.autoOpenOnDocumentRequest,
      navigateToView,
      openWorkspaceDrawer,
      setWorkspaceDrawerTab,
      workspaceDrawerOpen,
    ]
  );
  const { closeWorkspace: closeLegacyWorkspace } = useWorkspaceState({
    normalizeDocument: (doc) => normalizeDoc(doc),
    onOpenRequest: handleWorkspaceOpenRequest,
  });
  const closeWorkspaceDrawer = useCallback(() => {
    closeWorkspaceDrawerUi();
    closeLegacyWorkspace();
  }, [closeLegacyWorkspace, closeWorkspaceDrawerUi]);
  const toggleWorkspaceDrawer = useCallback(() => {
    if (workspaceDrawerOpen) {
      closeWorkspaceDrawer();
      return;
    }
    openWorkspaceDrawer();
  }, [closeWorkspaceDrawer, openWorkspaceDrawer, workspaceDrawerOpen]);
  const [workspaceDrawerMotionPhase, setWorkspaceDrawerMotionPhase] = useState<
    "closed" | "open" | "closing"
  >(workspaceDrawerOpen ? "open" : "closed");
  useEffect(() => {
    if (!isPhoneShell) {
      setWorkspaceDrawerMotionPhase(workspaceDrawerOpen ? "open" : "closed");
      return;
    }

    if (workspaceDrawerOpen) {
      setWorkspaceDrawerMotionPhase("open");
      return;
    }

    setWorkspaceDrawerMotionPhase((current) =>
      current === "open" ? "closing" : current
    );

    const timer = window.setTimeout(() => {
      setWorkspaceDrawerMotionPhase("closed");
    }, MOBILE_MOTION.workspaceSheetExitMs);

    return () => {
      window.clearTimeout(timer);
    };
  }, [isPhoneShell, workspaceDrawerOpen]);
  const [documentsSidebarOpen, setDocumentsSidebarOpen] = useState<boolean>(() => {
    if (typeof window === "undefined") return true;
    const raw = window.localStorage.getItem("cfy.documentsSidebarOpen");
    return raw === "false" ? false : true;
  });


  useEffect(() => {
    if (typeof window === "undefined") return;
    window.localStorage.setItem("cfy.documentsSidebarOpen", String(documentsSidebarOpen));
  }, [documentsSidebarOpen]);

  const [galleryMenu, setGalleryMenu] = useState<{ x: number; y: number; src?: string } | null>(null);
  const [visionBusySrc, setVisionBusySrc] = useState<string | null>(null);
  const [showImgGenGallery, setShowImgGenGallery] = useState(false);
  const [showImgGenDashboard, setShowImgGenDashboard] = useState(false);
  const galleryItemsToRender = useMemo(() => {
    const realGallery = gallery.filter((item) => !item.mock);
    return realGallery.length > 0 ? realGallery : gallery;
  }, [gallery]);

  // Lightweight local vision captioner: analyze colors and aspect ratio
  async function localDescribeImage(src: string): Promise<string> {
    return new Promise((resolve) => {
      try {
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.onload = () => {
          const w = img.width, h = img.height;
          const canvas = document.createElement("canvas");
          const ctx = canvas.getContext("2d");
          if (!ctx) return resolve("An image.");
          const max = 160;
          const scale = Math.min(1, max / Math.max(w, h));
          canvas.width = Math.max(1, Math.floor(w * scale));
          canvas.height = Math.max(1, Math.floor(h * scale));
          ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
          const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
          let r = 0, g = 0, b = 0;
          const step = 4 * Math.max(1, Math.floor((canvas.width * canvas.height) / 4000));
          let count = 0;
          for (let i = 0; i < data.length; i += step) {
            r += data[i]; g += data[i + 1]; b += data[i + 2]; count++;
          }
          r = Math.round(r / Math.max(1, count));
          g = Math.round(g / Math.max(1, count));
          b = Math.round(b / Math.max(1, count));
          const aspect = (w >= h ? `${(w / h).toFixed(2)}:1` : `1:${(h / w).toFixed(2)}`);
          const hex = `#${r.toString(16).padStart(2, "0")}${g.toString(16).padStart(2, "0")}${b.toString(16).padStart(2, "0")}`;
          resolve(`A ${w}×${h} image (aspect ${aspect}) with dominant color ${hex}. Describe key elements and style succinctly.`);
        };
        img.onerror = () => resolve("An image (unable to analyze). Describe its content.");
        img.src = src;
      } catch {
        resolve("An image. Describe its content.");
      }
    });
  }

  async function generatePromptForImage(src: string) {
    setVisionBusySrc(src);
    const endpoint = (import.meta as any).env?.VITE_VISION_ENDPOINT as string | undefined;
    let prompt: string | null = null;
    let mode: "remote" | "local" = "local";
    try {
      if (endpoint) {
        mode = "remote";
        let payload: any = {};
        if (src.startsWith("data:")) {
          payload.imageBase64 = src.split(",")[1] || "";
        } else {
          payload.url = src;
        }
        const r = await fetch(endpoint, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) });
        if (r.ok) {
          const j = await r.json().catch(() => ({}));
          const t = j.prompt || j.caption || j.text || null;
          if (t && typeof t === "string") prompt = t;
        }
      }
    } catch {
      // fall through to local
    }
    if (!prompt) {
      mode = "local";
      prompt = await localDescribeImage(src);
    }
    // Prefill Guardian chat with image-derived tag
    setPrefill(`[image-derived][${mode}] ${prompt}`);
    navigateToView("guardian");
    try { window.dispatchEvent(new CustomEvent("cfy:toast", { detail: { message: "Image prompt generated" } })); } catch {}
    setVisionBusySrc(null);
  }
  const openDocInThread = useCallback((doc: DocumentLike) => {
    const normalizedDoc = normalizeDoc(doc);
    const tile = createDocumentContextTile(normalizedDoc, normalizedDoc.content || normalizedDoc.parsed_text || normalizedDoc.parsedText);
    if (!tile) return;
    setPendingComposerDocumentTiles((previous) => {
      const next = [...previous];
      if (!next.some((item) => item.id === tile.id)) {
        next.push(tile);
      }
      return next;
    });
    navigateToView("guardian");
  }, [navigateToView]);
  const createThreadFromDashboard = useCallback(() => {
    if (!checkAuthGate(auth, "threads create")) {
      if (
        authRouteCapability === "available" &&
        typeof window !== "undefined"
      ) {
        window.history.pushState({}, "", "/login");
        window.dispatchEvent(new PopStateEvent("popstate"));
      }
      return;
    }
    setPrefill(undefined);
    closeWorkspaceDrawer();
    navigateToView("guardian");
    if (typeof window !== "undefined") {
      try {
        window.dispatchEvent(
          new CustomEvent("cfy:chat:new-draft", {
            detail: { source: "dashboard" },
          })
        );
      } catch (eventErr) {
        console.warn("[dashboard] draft-thread event failed", eventErr);
      }
    }
  }, [auth, authRouteCapability, closeWorkspaceDrawer, navigateToView]);
  // Use an active wallpaper for refractive glass; fall back to first gallery image if none chosen yet
  const activeWallpaper = useMemo(() => {
    return wallpaper ?? (gallery && gallery.length > 0 ? gallery[0].src : "https://images.unsplash.com/photo-1579546929518-9e396f3cc809?q=80&w=600&auto=format&fit=crop");
  }, [wallpaper, gallery]);
  const activeWallpaperMedia = useRenderableMediaSrc(activeWallpaper);

  // Helper to jump to Guardian chat with a prefilled prompt
  function openChatWithPrompt(p: string) { setPrefill(p); navigateToView("guardian"); }

  const openFeedbackConversation = useCallback(() => {
    setPrefill(
      "I want to share product feedback. Ask me what happened, what I expected, and whether I want you to prepare a bug report. Do not submit or send anything unless I explicitly approve it."
    );
    navigateToView("guardian");
  }, [navigateToView]);

  // Responsive layout helper for Settings view
  const settingsLayout = useMemo(() => {
    // Keep the settings card compact, but give it enough width to breathe.
    if (bp === "sm" || bp === "md") {
      return { maxWidth: "none" };
    }
    // On larger screens, let the shell expand modestly without becoming a takeover.
    return { maxWidth: SETTINGS_DENSITY.frameMaxWidth };
  }, [bp]);

  const galleryGridStyle = useMemo(
    () =>
      ({
        "--image-grid-cols": bp === "sm" || bp === "md" ? "2" : "4",
        "--image-grid-gap": "calc(var(--shell-gap) / 2)",
        display: "grid",
        width: "100%",
        minWidth: 0,
        minHeight: 0,
        boxSizing: "border-box",
        gap: "var(--image-grid-gap)",
        gridTemplateColumns: "repeat(var(--image-grid-cols), minmax(0, 1fr))",
        gridAutoRows: "max-content",
        gridAutoFlow: "row",
        alignItems: "start",
        alignContent: "start",
        justifyContent: "stretch",
        flex: "1 1 0%",
        overflow: "auto",
        paddingRight: "1px",
      }) as React.CSSProperties,
    [bp],
  );
  const showWorkspaceDrawer =
    workspaceShellEnabled &&
    (workspaceDrawerOpen || (isPhoneShell && workspaceDrawerMotionPhase === "closing"));
  const [lane, setLane] = useState<HTMLDivElement | null>(null);
  const [laneWidth, setLaneWidth] = useState(0);
  React.useLayoutEffect(() => {
    if (!lane) return;
    const measure = () => setLaneWidth(lane.clientWidth || window.innerWidth);
    measure();
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    observer?.observe(lane);
    window.addEventListener("resize", measure);
    return () => { observer?.disconnect(); window.removeEventListener("resize", measure); };
  }, [lane]);
  const [sidePreference, setSidePreference] = useState(300);
  const [sideVisible, setSideVisible] = useState(false);
  const [workPreference, setWorkPreference] = useState<{ mode: string; width: number } | null>(null);
  const docked = workspaceShellEnabled && !isPhoneShell && laneWidth > 0;
  const panels = allocatePanels(laneWidth, shellViewportProfile.sidebarArrangement === "split",
    view === "guardian" ? sideVisible : (view === "documents" || view === "library") && documentsSidebarOpen, showWorkspaceDrawer && !isPhoneShell, sidePreference,
    workPreference?.mode === workspaceLayoutMode ? workPreference.width : laneWidth * workspacePaneRatio);
  const primaryCanvas = usePrimaryCanvas(
    docked && view === "guardian" && showWorkspaceDrawer,
    laneWidth, `${generalProjectSessionScope}/${activeRouteThreadId ?? "new"}`, explicitWorkspaceMode
  );
  const canvasPane = primaryCanvas.pane;
  const [guardianWindowMode, setGuardianWindowMode] = useState<GuardianWindowMode>("docked");
  const guardianOpener = useRef<HTMLButtonElement>(null);
  const canFloatGuardian = canvasPane === "workspace" && !isFocusedBrowser && !startupLocked && activeRoomId == null;
  useEffect(() => {
    if (!canFloatGuardian) setGuardianWindowMode("docked");
  }, [canFloatGuardian]);
  const sidebarOpener = useRef<(() => void) | null>(null);
  const recordPrimaryUse = (event: React.PointerEvent | React.KeyboardEvent) => {
    if ("button" in event && event.button !== 0) return;
    if ("key" in event && ["Tab", "Shift", "Control", "Alt", "Meta"].includes(event.key)) return;
    const target = event.target;
    if (!(target instanceof Element)) return;
    const pane = target.closest("[data-primary-pane]")?.getAttribute("data-primary-pane");
    if (pane === "workspace" || pane === "chat") primaryCanvas.recordUse(pane);
  };
  const canvasControls = canvasPane && (
    <div role="group" aria-label="Primary panel layout" className="flex flex-wrap items-center gap-2">
      {canFloatGuardian && <button type="button" className="pill-tab" ref={guardianOpener}
        aria-haspopup="dialog" aria-expanded={guardianWindowMode === "open"}
        aria-controls={guardianWindowMode !== "docked" ? "guardian-chat-window" : undefined}
        onClick={() => {
          if (guardianWindowMode === "open") document.getElementById("guardian-chat-window")?.focus();
          else setGuardianWindowMode("open");
        }}>{guardianWindowMode === "open" ? "Focus Guardian" : guardianWindowMode === "minimized" ? "Restore Guardian" : "Open Guardian"}</button>}
      {canvasPane === "workspace" && <button type="button" className="pill-tab" onClick={() => sidebarOpener.current?.()}>Show sidebar</button>}
      <button type="button" className="pill-tab" aria-pressed={explicitWorkspaceMode === "chat_focus"} onClick={() => setWorkspaceLayoutMode("chat_focus")}>Focus Chat</button>
      <button type="button" className="pill-tab" aria-pressed={explicitWorkspaceMode === "workspace_focus"} onClick={() => setWorkspaceLayoutMode("workspace_focus")}>Focus Workspace</button>
      {explicitWorkspaceMode && explicitWorkspaceMode !== "balanced_split" && (
        <button type="button" className="pill-tab" onClick={() => setWorkspaceLayoutMode("balanced_split")}>Use automatic layout</button>
      )}
    </div>
  );
  const focusSidebarFits = lane ? panels.fitsSidebar : shellViewportProfile.sidebarArrangement === "split";
  const documentsOverlay = docked && !panels.fitsSidebar && (view === "documents" || view === "library");
  const documentsSidebarVisible = !isPhoneShell && !documentsOverlay && documentsSidebarOpen;
  const toggleDocumentsSidebar = () => documentsOverlay
    ? setIsPhoneSidebarOpen(open => !open)
    : setDocumentsSidebarOpen(open => !open);
  const workspaceOverlay = isPhoneShell || (view !== "guardian" && docked && laneWidth < CHAT_MIN + WORK_MIN + DIVIDER);
  const sideDivider = <DockedPanelDivider label={view === "guardian" ? "Resize Sidepanel and Chat" : "Resize Sidepanel and content"}
    value={panels.side} min={SIDE_MIN} max={panels.sideMax} onChange={width => {
      if (showWorkspaceDrawer && width !== panels.side) setWorkPreference({ mode: workspaceLayoutMode, width: panels.work });
      setSidePreference(width);
    }} />;
  const workspaceDivider = docked && showWorkspaceDrawer && !workspaceOverlay && !canvasPane && (
    <DockedPanelDivider label={view === "guardian" ? "Resize Chat and Workspace" : "Resize content and Workspace"}
      reverse value={panels.work} min={WORK_MIN} max={panels.workMax}
      onChange={width => setWorkPreference({ mode: workspaceLayoutMode, width })} />
  );
  const workspaceProjectId =
    view === "documents" || view === "library"
      ? documentsScope.projectId
      : guardianProjectFallbackId;
  const workspaceDrawerMotionState = isPhoneShell
    ? getMobileWorkspaceMotionState(
        isPhoneShell,
        workspaceDrawerOpen || workspaceDrawerMotionPhase === "closing",
        workspaceLayoutMode
      )
    : workspaceDrawerOpen
      ? "open"
      : "collapsed";
  const workspacePrimaryPaneStyle: React.CSSProperties = showWorkspaceDrawer
    ? isPhoneShell
      ? {
          flex: "1 1 0%",
          minWidth: 0,
          minHeight: 0,
        }
      : {
          display: canvasPane === "workspace" ? "none" : undefined,
          flexBasis: docked ? 0 : primaryPaneBasis,
          flexGrow: docked || canvasPane ? 1 : primaryPaneRatio,
          flexShrink: 1,
          minWidth: docked ? 0 : primaryPaneMinWidth,
          minHeight: 0,
        }
    : {
        flex: "1 1 0%",
        minWidth: 0,
        minHeight: 0,
      };
  const workspaceDrawerPaneStyle: React.CSSProperties = workspaceOverlay
    ? {
        padding: "var(--board-edge)",
        flex: "0 0 auto",
        width: mobileShellProfile.guardian.drawerWidth,
        minWidth: 0,
        maxWidth: "100%",
        height: "100%",
        minHeight: "100%",
        maxHeight: "100%",
        alignSelf: "stretch",
        borderRadius: "var(--card-radius)",
        boxShadow:
          workspaceLayoutMode === "workspace_focus"
            ? "0 0 0 1px color-mix(in oklab, var(--panel-border-strong) 72%, transparent)"
            : undefined,
      }
    : {
        padding: docked && !canvasPane ? "var(--board-edge) var(--board-edge) var(--board-edge) 0" : "var(--board-edge)",
        marginLeft: "auto",
        display: canvasPane === "chat" ? "none" : undefined,
        width: canvasPane ? "100%" : undefined,
        flexBasis: canvasPane ? 0 : docked ? panels.work : workspacePaneBasis,
        flexGrow: canvasPane ? 1 : docked ? 0 : workspacePaneRatio,
        flexShrink: 1,
        minWidth: docked ? 0 : workspacePaneMinWidth,
        minHeight: "0",
        maxHeight: "100%",
        borderRadius: "var(--card-radius)",
        boxShadow:
          workspaceLayoutMode === "workspace_focus"
            ? "0 0 0 1px color-mix(in oklab, var(--panel-border-strong) 72%, transparent)"
            : undefined,
      };
  const workspaceSplitSurfaceProps = workspaceShellEnabled
    ? {
        "data-testid": "workspace-layout-surface",
        "data-workspace-layout-mode": workspaceLayoutMode,
        "data-workspace-ratio-bucket": workspaceRatioBucket,
        "data-workspace-dominant": isWorkspaceDominant ? "true" : "false",
        "data-workspace-pane-ratio": workspacePaneRatio.toFixed(2),
        "data-workspace-pane-ratio-min": minWorkspacePaneRatio.toFixed(2),
        "data-workspace-pane-ratio-max": maxWorkspacePaneRatio.toFixed(2),
        "data-shell-viewport-class": shellViewportProfile.viewportClass,
        "data-shell-workspace-arrangement": shellViewportProfile.workspaceArrangement,
      }
    : {};
  const sharedWorkspaceDrawer = showWorkspaceDrawer ? (
    workspaceOverlay ? (
      <div
        data-testid="workspace-drawer-overlay"
        data-overlay-mode="mobile"
        data-workspace-motion-state={workspaceDrawerMotionState}
        data-workspace-motion-phase={workspaceDrawerMotionPhase}
        className="absolute inset-0 z-20 flex items-stretch justify-end bg-black/35 backdrop-blur-sm"
      >
        <button
          type="button"
          aria-label="Close workspace drawer"
          className="absolute inset-0 border-0 bg-transparent p-0"
          onClick={closeWorkspaceDrawer}
        />
        <div
          data-testid="workspace-drawer-pane"
          data-overlay="true"
          data-pane-basis={mobileShellProfile.guardian.drawerWidth}
          data-pane-min-width="0px"
          data-shell-workspace-arrangement={shellViewportProfile.workspaceArrangement}
          className="relative z-10 h-full min-h-0 min-w-0 overflow-visible rounded-[var(--radius)]"
          style={workspaceDrawerPaneStyle}
          onClick={(event) => event.stopPropagation()}
          onPointerDown={(event) => event.stopPropagation()}
        >
          <WorkspaceDrawer
            routeContext={workspaceRouteContext}
            isOpen={workspaceDrawerOpen}
            activeTab={workspaceDrawerTab}
            selectedItem={selectedWorkspaceItem}
            onSelectionChange={handleWorkspaceSelectionChange}
            layoutMode={workspaceLayoutMode}
            paneRatio={workspacePaneRatio}
            minPaneRatio={minWorkspacePaneRatio}
            maxPaneRatio={maxWorkspacePaneRatio}
            onOpenChange={(nextOpen) => {
              if (nextOpen) {
                openWorkspaceDrawer();
                return;
              }
              closeWorkspaceDrawer();
            }}
            onActiveTabChange={handleWorkspaceDrawerTabChange}
            onLayoutModeChange={setWorkspaceLayoutMode}
            projectId={workspaceProjectId}
          />
        </div>
      </div>
    ) : (
      <div
        data-testid="workspace-drawer-pane"
        data-primary-pane="workspace"
        data-pane-basis={workspacePaneBasis}
        data-pane-min-width={workspacePaneMinWidth}
        data-shell-workspace-arrangement={shellViewportProfile.workspaceArrangement}
        className="min-h-0 min-w-0 overflow-visible rounded-[var(--radius)]"
        style={workspaceDrawerPaneStyle}
      >
        <WorkspaceDrawer
          routeContext={workspaceRouteContext}
          isOpen={workspaceDrawerOpen}
          activeTab={workspaceDrawerTab}
          selectedItem={selectedWorkspaceItem}
          onSelectionChange={handleWorkspaceSelectionChange}
          layoutMode={workspaceLayoutMode}
          paneRatio={workspacePaneRatio}
          minPaneRatio={minWorkspacePaneRatio}
          maxPaneRatio={maxWorkspacePaneRatio}
          onOpenChange={(nextOpen) => {
            if (nextOpen) {
              openWorkspaceDrawer();
              return;
            }
            closeWorkspaceDrawer();
          }}
          onActiveTabChange={handleWorkspaceDrawerTabChange}
          onLayoutModeChange={setWorkspaceLayoutMode}
          projectId={workspaceProjectId}
        />
      </div>
    )
  ) : null;
  const workspaceShellLaneClassName = isPhoneShell
    ? "flex h-full min-h-0 w-full flex-col gap-[var(--gutter)]"
    : "flex h-full min-h-0 w-full items-stretch gap-[var(--gutter)]";

  const runtimeFailureKind = runtimeHealth.failureKind ?? "unknown";
  const now = Date.now();
  const runtimeDetail =
    typeof process !== "undefined" &&
    process.env &&
    process.env.NODE_ENV !== "production" &&
    runtimeFailureKind === RUNTIME_HEALTH_FAILURE_KINDS.LLM_UNHEALTHY
      ? runtimeHealth.llmDetail
      : null;
  const providerRuntimeState = resolveProviderRuntimeState(runtimeHealth);

  const runtimePresentation = describeProviderState(providerRuntimeState);

  const providerRuntimeDegraded =
    providerRuntimeState === PROVIDER_RUNTIME_STATES.DEGRADED ||
    providerRuntimeState === PROVIDER_RUNTIME_STATES.OFFLINE;
  const showRuntimeIssue =
    (providerRuntimeDegraded ||
      runtimeFailureKind === RUNTIME_HEALTH_FAILURE_KINDS.CHAT_UNHEALTHY) &&
    runtimeFailureKind !== RUNTIME_HEALTH_FAILURE_KINDS.HEALTH_ENDPOINT_MISSING;
  const runtimeDiagnosticLines = showRuntimeIssue
    ? formatRuntimeHealthDiagnostics(runtimeHealth.diagnostics)
    : [];
  const liveUpdatesDisconnected =
    runtimeHealth.diagnostics.liveEvents.connectionState ===
      LIVE_EVENT_CONNECTION_STATES.DISCONNECTED &&
    typeof runtimeHealth.diagnostics.liveEvents.statusUpdatedAt === "number" &&
    now - runtimeHealth.diagnostics.liveEvents.statusUpdatedAt > 45_000;
  const liveUpdateDiagnosticLines =
    !showRuntimeIssue && liveUpdatesDisconnected
      ? formatRuntimeHealthDiagnostics(runtimeHealth.diagnostics)
      : [];
  const runtimeIssueGuidance = (() => {
    switch (runtimeFailureKind) {
      case RUNTIME_HEALTH_FAILURE_KINDS.BACKEND_UNREACHABLE:
        return "Guardian cannot be reached. Check the Guardian service or the node hosting it, then try again.";
      case RUNTIME_HEALTH_FAILURE_KINDS.CHAT_UNHEALTHY:
        return "Codexify can reach Guardian, but its chat health check is failing. If chat requests are also failing, inspect or restart Guardian.";
      case RUNTIME_HEALTH_FAILURE_KINDS.LLM_UNHEALTHY:
        return "Guardian is reachable, but the configured inference provider is not ready. Codexify will keep checking while you review the provider if needed.";
      case RUNTIME_HEALTH_FAILURE_KINDS.STALE:
        return "Health data is stale. Codexify will keep checking automatically.";
      default:
        return "Codexify detected a runtime problem. Technical details below identify the failing check.";
    }
  })();
  const systemStatusLevel: SystemStatusTone =
    runtimeHealth.diagnostics.hydrationState === "pending" ||
    runtimeHealth.backendReachable == null
      ? "checking"
      : showRuntimeIssue
        ? providerRuntimeState === PROVIDER_RUNTIME_STATES.OFFLINE ||
          runtimeFailureKind === RUNTIME_HEALTH_FAILURE_KINDS.BACKEND_UNREACHABLE
          ? "critical"
          : "attention"
        : liveUpdatesDisconnected
          ? "attention"
          : "healthy";
  const systemStatusIssue: SystemStatusIssue | null = showRuntimeIssue
    ? runtimeFailureKind === RUNTIME_HEALTH_FAILURE_KINDS.CHAT_UNHEALTHY
      ? {
          title: "Guardian health degraded",
          detail:
            "Guardian is reachable, but the chat health check is reporting a failure.",
          guidance: runtimeIssueGuidance,
        }
      : {
          title: runtimePresentation.title,
          detail: runtimeDetail
            ? `${runtimePresentation.detail} Detail: ${runtimeDetail}`
            : runtimePresentation.detail,
          guidance: runtimeIssueGuidance,
        }
    : liveUpdatesDisconnected
      ? {
          title: "Live updates unavailable",
          detail:
            "Guardian is healthy, but the live event stream has not stayed connected.",
          guidance:
            "Nothing you need to fix. Codexify will keep retrying automatically.",
          badge: "No action required",
        }
      : null;
  const guardianStatusRow: SystemStatusRow =
    runtimeHealth.backendReachable == null
      ? { label: "Guardian", status: "Checking", tone: "checking" }
      : runtimeHealth.backendReachable && runtimeHealth.chatHealthy !== false
        ? { label: "Guardian", status: "Healthy", tone: "healthy" }
        : {
            label: "Guardian",
            status: "Needs attention",
            tone: runtimeHealth.backendReachable === false ? "critical" : "attention",
          };
  const providerStatusRow: SystemStatusRow =
    runtimeHealth.diagnostics.hydrationState !== "ready" ||
    runtimeHealth.llmHealthy == null ||
    runtimeHealth.backendReachable == null
      ? { label: "Providers", status: "Checking", tone: "checking" }
      : providerRuntimeState === PROVIDER_RUNTIME_STATES.OFFLINE
        ? { label: "Providers", status: "Offline", tone: "critical" }
        : providerRuntimeState === PROVIDER_RUNTIME_STATES.DEGRADED
          ? { label: "Providers", status: "Degraded", tone: "attention" }
          : { label: "Providers", status: "Healthy", tone: "healthy" };
  const liveUpdatesStatusRow: SystemStatusRow =
    runtimeHealth.diagnostics.liveEvents.connectionState ===
    LIVE_EVENT_CONNECTION_STATES.CONNECTED
      ? { label: "Live updates", status: "Healthy", tone: "healthy" }
      : liveUpdatesDisconnected
        ? { label: "Live updates", status: "Disconnected", tone: "attention" }
        : { label: "Live updates", status: "Reconnecting", tone: "checking" };
  const systemStatusDiagnostics = showRuntimeIssue
    ? runtimeDiagnosticLines
    : liveUpdatesDisconnected
      ? liveUpdateDiagnosticLines
      : [];
  const workspaceAffordanceState = getWorkspaceAffordanceState({
    isPhoneShell,
    isOpen: workspaceDrawerOpen,
    isClosing: workspaceDrawerMotionPhase === "closing",
  });
  const workspaceSummonCopy = getWorkspaceAffordanceCopy(workspaceAffordanceState);
  const WorkspaceAffordanceGlyph = getWorkspaceAffordanceIcon(
    workspaceAffordanceState
  );
  // Mobile micro-interaction feedback styles
  const mobileWorkspaceSummonFeedbackStyle = useMemo<React.CSSProperties>(
    () =>
      getMobileWorkspaceSummonFeedbackStyle(
        mobileInteractionContext,
        workspaceAffordanceState === "open"
      ),
    [mobileInteractionContext, workspaceAffordanceState]
  );
  const workspaceDrawerToggle = workspaceShellEnabled ? (
    <PhonePressButton
      type="button"
      isPhoneShell={isPhoneShell}
      className={
        isPhoneShell
          ? "pill-tab shrink-0 whitespace-nowrap"
          : "pill-tab h-9 w-9 shrink-0 p-0"
      }
      square={!isPhoneShell}
      style={{
        ...getWorkspaceAffordanceSurfaceStyle(isPhoneShell, workspaceAffordanceState),
        ...mobileWorkspaceSummonFeedbackStyle,
      }}
      data-state={workspaceAffordanceState === "open" ? "active" : "inactive"}
      data-workspace-affordance-state={workspaceAffordanceState}
      data-testid="workspace-drawer-toggle"
      aria-pressed={workspaceAffordanceState === "open"}
      aria-label={
        isPhoneShell
          ? workspaceSummonCopy.ariaLabel
          : workspaceSummonCopy.actionLabel
      }
      title={isPhoneShell ? workspaceSummonCopy.title : "Workspace"}
      onClick={toggleWorkspaceDrawer}
    >
      {isPhoneShell ? (
        <span
          className="inline-flex items-center"
          style={{ gap: WORKSPACE_AFFORDANCE.labelGap }}
        >
          <WorkspaceAffordanceGlyph
            className={WORKSPACE_AFFORDANCE.iconClassName}
            aria-hidden="true"
          />
          <span>{workspaceSummonCopy.label}</span>
        </span>
      ) : (
        /* Desktop shows the glyph alone. The visible hover tooltip stays
           "Workspace" while the accessible name carries the action and its
           state, so screen readers hear "Open/Close workspace drawer". */
        <PanelsTopLeft className="h-4 w-4" aria-hidden="true" />
      )}
    </PhonePressButton>
  ) : null;
  const settingsUtilityAction = (
    <PhonePressButton
      type="button"
      isPhoneShell={isPhoneShell}
      className="pill-tab h-9 w-9 shrink-0 p-0"
      square
      data-state={activeRoomId == null && view === "settings" ? "active" : "inactive"}
      data-testid="settings-utility-toggle"
      aria-label="Settings"
      title="Settings"
      onClick={openSettings}
    >
      <Settings2 className="h-4 w-4" aria-hidden="true" />
    </PhonePressButton>
  );
  const ttsConsoleUtilityAction = (
    <TtsConsoleLauncher className="pill-tab h-9 w-9 shrink-0 p-0" />
  );
  const contactsUtilityAction = (
    <ContactsLauncher
      className="pill-tab h-9 w-9 shrink-0 p-0"
      sourceThreadId={activeRouteThreadId}
      state={peopleMessagingState}
    />
  );
  const shareUtilityAction = activeRouteThreadId != null ? (
    <ShareButton
      targetType="thread"
      targetId={activeRouteThreadId}
      className="pill-tab shrink-0 whitespace-nowrap"
      dataState="inactive"
      peopleState={peopleMessagingState}
      sourceThreadId={activeRouteThreadId}
      isPhoneShell={isPhoneShell}
      style={{
        borderRadius: 999,
        border: "1px solid var(--chip-border)",
        background: "var(--chip-bg)",
        color: "var(--text)",
        fontSize: "0.78rem",
        fontWeight: 500,
        boxShadow:
          "inset 0 1px 0 rgba(255,255,255,0.22), 0 3px 10px rgba(0,0,0,0.18)",
      }}
    />
  ) : null;
  const documentsSidebarToggle =
    activeRoomId == null && (view === "documents" || view === "library") && !isPhoneShell ? (
    <PhonePressButton
      type="button"
      isPhoneShell={isPhoneShell}
      className="pill-tab shrink-0 whitespace-nowrap"
      data-state={documentsSidebarOpen ? "active" : "inactive"}
      data-testid="documents-sidebar-toggle"
      aria-pressed={documentsOverlay ? isPhoneSidebarOpen : documentsSidebarOpen}
      aria-label={(documentsOverlay ? isPhoneSidebarOpen : documentsSidebarOpen) ? "Hide sidebar" : "Show sidebar"}
      title={(documentsOverlay ? isPhoneSidebarOpen : documentsSidebarOpen) ? "Hide sidebar" : "Show sidebar"}
      onClick={toggleDocumentsSidebar}
    >
      {(documentsOverlay ? isPhoneSidebarOpen : documentsSidebarOpen) ? "Hide Sidebar" : "Show Sidebar"}
    </PhonePressButton>
    ) : null;
  const systemStatusUtilityAction = (
    <SystemStatusIndicator
      level={systemStatusLevel}
      issue={systemStatusIssue}
      rows={[guardianStatusRow, providerStatusRow, liveUpdatesStatusRow]}
      diagnostics={systemStatusDiagnostics}
      isPhoneShell={isPhoneShell}
    />
  );
  const desktopHeaderUtilityActions = (
    <ResponsiveUtilityActions
      containerRef={topChromeRef}
      actions={[
        { label: "System status", control: systemStatusUtilityAction },
        { label: "Settings", control: settingsUtilityAction },
        { label: "TTS Console", control: ttsConsoleUtilityAction },
        { label: "People", control: contactsUtilityAction },
        { label: "Workspace", control: workspaceDrawerToggle },
        { label: "Sidebar", control: documentsSidebarToggle },
        { label: "Share", control: shareUtilityAction },
      ]}
    />
  );
  const mobileHeaderUtilityActions = (
    <>
      {systemStatusUtilityAction}
      {workspaceDrawerToggle}
      {settingsUtilityAction}
      {ttsConsoleUtilityAction}
      {contactsUtilityAction}
      {shareUtilityAction}
    </>
  );
  const phonePrimaryFrameHeader = isNonGuardianPhoneFrameShell ? (
    <header
      data-testid="phone-primary-frame-header"
      className="flex shrink-0 items-center justify-between gap-[var(--card-pad)] px-[var(--card-pad)] py-2"
      style={{
        borderBlockEnd: "var(--frame) solid var(--panel-border)",
      }}
    >
      <button
        ref={phoneSidebarTriggerRef}
        type="button"
        className="icon-inline shrink-0"
        data-testid="phone-sidebar-toggle"
        aria-label="Show sidebar"
        onClick={() => setIsPhoneSidebarOpen(true)}
        style={{
          borderRadius: "var(--radius-micro)",
          ...getMobileNavigationControlStyle(true, { square: true }),
        }}
      >
        <ChevronRight
          aria-hidden="true"
          className="h-[calc(var(--radius-micro)*2)] w-[calc(var(--radius-micro)*2)]"
        />
      </button>
      <div
        role="toolbar"
        aria-label="View utilities"
        data-testid="phone-primary-frame-utilities"
        className="flex min-w-0 items-center justify-end gap-[var(--pill-gap)] overflow-x-auto"
      >
        {mobileHeaderUtilityActions}
      </div>
    </header>
  ) : null;
  const phoneSidebarWorkspace = isNonGuardianPhoneFrameShell || documentsOverlay || showFocusedAppSidebar ? (
    view === "documents" || view === "library" ? (
      <SidebarRoot
        threads={documentsSidebarThreadsForRender}
        activeId={
          documentsScope.kind === "thread"
            ? String(documentsScope.threadId)
            : null
        }
        onSelect={(threadId) => {
          handleDocumentsSidebarThreadSelect(threadId);
          setIsPhoneSidebarOpen(false);
        }}
        onNewChat={() => navigateToThread(null)}
        projectId={
          documentsScope.projectId == null
            ? null
            : String(documentsScope.projectId)
        }
        onProjectChange={handleDocumentsSidebarProjectChange}
        persistence={documentsSidebarPersistence}
      />
    ) : (
      <SidebarRoot
        threads={documentsSidebarThreadsForRender}
        activeId={
          activeRouteThreadId == null ? null : String(activeRouteThreadId)
        }
        onSelect={(threadId) => navigateToThread(threadId)}
        onNewChat={() => navigateToThread(null)}
      />
    )
  ) : null;
  const phoneSidebarOverlay = isNonGuardianPhoneFrameShell || documentsOverlay || showFocusedAppSidebar ? (
    <MobileAppSidebarDrawer
      isOpen={showFocusedAppSidebar ? focusedSidebarOpen : isPhoneSidebarOpen}
      onClose={showFocusedAppSidebar ? () => setFocusedSidebarVisibility(false) : () => setIsPhoneSidebarOpen(false)}
      presentation={showFocusedAppSidebar && focusSidebarFits ? "shelf" : "modal"}
      pinned={showFocusedAppSidebar && focusedSidebarPinned && focusSidebarFits}
      onPinnedChange={(pinned) => {
        setFocusedSidebarPinned(pinned);
        if (pinned) setFocusedSidebarOpen(true);
      }}
      onShelfPointerLeave={showFocusedAppSidebar && !focusedSidebarPinned ? () => setFocusedSidebarVisibility(false) : undefined}
      shellStyle={showFocusedAppSidebar ? styleVars as React.CSSProperties : undefined}
      isApplicationNavigationExpanded={isApplicationNavigationExpanded}
      onApplicationNavigationExpandedChange={
        setIsApplicationNavigationExpanded
      }
      activeApplicationView={resolveMobileApplicationView(view) ?? "guardian"}
      applicationDestinations={PHONE_NAVIGATION_DESTINATIONS}
      onNavigateApplicationView={navigateToView}
      returnFocusRef={phoneSidebarTriggerRef}
      wallpaperUrl={activeWallpaperMedia.src || null}
    >
      {phoneSidebarWorkspace}
    </MobileAppSidebarDrawer>
  ) : null;
  const coreSurfacesAvailable = runtimeHealth.backendReachable === true && runtimeHealth.chatHealthy === true;
  const personalSetupNotice = <PersonalSetupCard readiness={{
    version: BOOTSTRAP_CONTRACT_VERSION,
    workflow: coreSurfacesAvailable ? BootstrapWorkflow.COMPLETE : BootstrapWorkflow.VERIFYING,
    coreReady: coreSurfacesAvailable,
    inferenceReady: coreSurfacesAvailable && runtimeHealth.llmHealthy === true,
    humanAction: coreSurfacesAvailable && runtimeHealth.llmHealthy !== true
      ? BootstrapHumanAction.PROVIDER_MODEL_CHOICE_REQUIRED : BootstrapHumanAction.NONE,
  }} onOpenSettings={openSettings} />;
  const guardianMobileFramePrelude = isNarrowGuardianFrameShell ? (
    <div
      data-testid="guardian-mobile-frame-prelude"
      className="flex shrink-0 flex-col"
    >
      <div
        role="toolbar"
        aria-label="Guardian utilities"
        data-testid="guardian-mobile-frame-utilities"
        className="flex flex-wrap items-center gap-[var(--pill-gap)] p-[var(--card-pad)]"
        style={{
          borderBlockEnd: "var(--frame) solid var(--panel-border)",
        }}
      >
        {mobileHeaderUtilityActions}
      </div>
      {personalSetupNotice}
    </div>
  ) : null;

  /* ─────────────────────────────────────────────────────────────────────────────
     🎭 SECTION: Dynamic Background Dramatic Effects
     When no wallpaper is set, we dramatically adjust background depth/fade
     based on the current theme for a more expressive look.
     ───────────────────────────────────────────────────────────────────────────── */

  /* ─────────────────────────────────────────────────────────────────────────────
     🚪 SECTION: Main AppShell Render
     The outermost wrappers set up the background, safe area, and design tokens.
     Inside, we render the navigation menu and the main content area, which
     switches between views like Guardian, Dashboard, Gallery, Documents, and Settings.
     ───────────────────────────────────────────────────────────────────────────── */
  return (
    <OnboardingProvider key={auth.token ?? auth.status} ready={auth.ready && auth.status === "authenticated" && !startupLocked} mobile={isPhoneShell}>
    <UnifiedDesktopCompositor
      enabled={!isPhoneShell}
      shellStyle={styleVars as React.CSSProperties}
      presentation={browserPresentation}
      onPresentationChange={handleBrowserPresentationChange}
      focusedSidebarOpen={focusedSidebarOpen}
      focusedSidebarPinned={focusedSidebarPinned && focusSidebarFits}
      onFocusedSidebarReveal={() => setFocusedSidebarOpen(true)}
    >
    <div
      className="codexify-app-viewport flex h-screen w-screen flex-col min-h-0 bg-transparent box-border overflow-hidden"
      style={{
        /* baseline viewport guardrails */
        minWidth: shellViewportProfile.shellMinWidth,
        position: isPhoneShell ? "fixed" : undefined,
        height: isPhoneShell ? "var(--shell-viewport-height, 100vh)" : undefined,
        minHeight: isPhoneShell
          ? "var(--shell-viewport-height, 100vh)"
          : shellViewportProfile.shellMinHeight,
        top: isPhoneShell ? "var(--shell-viewport-offset-top, 0px)" : undefined,
        padding: "var(--edge-chrome)",
        alignItems: "center",
        color: "var(--text)",
        colorScheme: resolved,

        /* ✨ glossy‑glass overrides */
        "--tile-blur": "22px",                       // stronger backdrop blur
        "--lip-w": "6px",                            // deeper inner lip
        "--depth-scale": "1.35",                     // bolder drop‑shadow scale
        "--panel-bezel": "rgba(255,255,255,0.28)",   // brighter edge sparkle
        "--panel-bg": "rgba(17,24,39,0.72)",         // translucent dark fill

        /* merge global scene tokens & gradient/wallpaper */
        ...backgroundStyle,
        ...styleVars,

        // Apple system font at root layout level
        fontFamily:
          'SF Pro Display, SF Pro Icons, Apple System, BlinkMacSystemFont, ".SFNSDisplay-Regular", "Helvetica Neue", Helvetica, Arial, sans-serif',
      } as React.CSSProperties}
      aria-busy={startupLocked}
      data-narrow-guardian-frame-shell={
        isNarrowGuardianFrameShell ? "true" : "false"
      }
      data-phone-frame-first-shell={
        isPhoneFrameFirstShell ? "true" : "false"
      }
    >
      {/*
        --bezel: Visual margin between the refractive glass and the opaque content surface.
        Changing --bezel allows live tuning of the glass thickness throughout the UI without code edits.
      */}
      <div
        ref={shellContentRef}
        className="relative h-full w-full isolate flex flex-col flex-1 min-h-0 overflow-hidden"
        aria-hidden={startupLocked}
      >
      {/* Global outer glass skin */}
      <div className="absolute inset-0 -z-10 pointer-events-none rounded-[var(--viewport-radius)] overflow-hidden">
        <RefractiveGlassCard
          wallpaperUrl={activeWallpaperMedia.src || null}
          className="w-full h-full rounded-[var(--viewport-radius)]"
          style={{ background: "transparent", border: "none" }}
          intensity={0.008}
          aberration={0}
        />
      </div>
      <div
        ref={shellSurfaceRef}
        className={`codexify-shell relative h-full w-full isolate flex flex-col flex-1 min-h-0 overflow-hidden mx-auto ${isPhoneFrameFirstShell ? "" : "py-[var(--edge-chrome)]"} ${resolved === "dark" ? "dark" : ""} ${dockCollapsed ? "codexify-shell--dock-collapsed" : ""}`}
        style={{
          ...backgroundStyle,
          ...styleVars,
          ...topChromeStyleVars,
          borderRadius: "var(--viewport-radius)",
          paddingLeft: isPhoneFrameFirstShell
            ? undefined
            : "var(--edge-chrome)",
          paddingRight: isPhoneFrameFirstShell
            ? undefined
            : "var(--edge-chrome)",
          boxSizing: "border-box",
          color: "var(--text)",
          colorScheme: resolved,
        }}
        data-shell-profile={mobileShellProfile.shellMode}
        data-frame-first-phone={
          isPhoneFrameFirstShell ? "true" : "false"
        }
        data-dock-engaged={dockEngaged ? "true" : "false"}
      >
      <div id="cfy-portal-root" />
      {phoneSidebarOverlay}
      {/* Global People messaging projection: the state owner lives here
          (above all view-dependent chrome) so the portable floating
          Conversation survives dock/menu unmounts during navigation. */}
      <FloatingConversation state={peopleMessagingState} />
      {/* {view === "dashboard" && (
        <RefractiveGlassCard
          wallpaperUrl={activeWallpaperMedia.src || null}
          className="w-full h-full rounded-[var(--radius)]"
          style={{ background: "transparent", border: "none" }}
          intensity={0.008}
          aberration={0}
        />
      )} */}
      {/* Glass Pill Menu Bar + Header Actions */}
      {!isPhoneFrameFirstShell && (
        <div
        ref={topChromeRef}
        data-testid="app-shell-top-chrome"
        className={`codexify-shell__top-chrome relative z-20 w-full ${isPhoneShell ? "flex flex-col gap-[var(--shell-gap)]" : "grid items-start"}`}
        data-dock-collapsed={dockCollapsed ? "true" : "false"}
        data-dock-engaged={dockEngaged ? "true" : "false"}
        onPointerEnter={handleDockPointerEnter}
        onPointerLeave={handleDockPointerLeave}
        onFocusCapture={handleDockFocus}
        onBlurCapture={handleDockBlur}
        style={
          isPhoneShell
            ? undefined
            : {
                gridTemplateColumns: "minmax(0, 1fr) auto",
                columnGap: "max(var(--shell-gap), 20px)",
              }
        }
      >
        <div
          data-testid="app-shell-nav-anchor"
          className="min-w-0 shrink-0"
          style={
            isPhoneShell
              ? undefined
              : {
                  gridColumn: "1",
                  justifySelf: "start",
                  width: "100%",
                  maxWidth: "100%",
                }
          }
        >
          <div
            className="codexify-dock glass-pill isolate relative inline-flex w-fit max-w-full min-w-0"
            data-testid="app-shell-top-nav"
            data-dock-hovered={dockHovered ? "true" : "false"}
            data-dock-focused={dockFocused ? "true" : "false"}
            data-shell-nav-mode={
              mobileShellProfile.topNav.scrollable ? "scroll_rail" : "docked"
            }
            data-glass-treatment={glassMaterial.effective}
            data-glass-preference={glassMaterial.preference}
            data-glass-overridden={glassMaterial.overriddenForAccessibility}
            style={mobileTopNavDockStyle}
          >
            {/* glass backdrop */}
            <div className="absolute inset-0 -z-10 overflow-hidden rounded-[inherit] pointer-events-none">
              <RefractiveGlassCard
                wallpaperUrl={activeWallpaperMedia.src || null}
                className="w-full h-full rounded-[inherit]"
                style={{ background: "transparent", border: "none" }}
                intensity={0.006}
                aberration={0.006}
                treatment={glassMaterial.effective}
              />
            </div>

            <div
              className="codexify-dock__rail inline-flex min-w-0 items-center"
              data-testid="app-shell-top-nav-rail"
              style={desktopTopNavRailStyle}
            >
              {/* brand badge — doubles as layout mode toggle */}
              <PhonePressButton
                type="button"
                isPhoneShell={isPhoneShell}
                className="pill-tab brand-tab shrink-0 whitespace-nowrap"
                style={{ color: "var(--text-on-accent)" }}
                title={
                  layoutMode === "zen"
                    ? "Zen layout — click to switch to Focus"
                    : "Focus layout — click to switch to Zen"
                }
                onClick={() =>
                  setLayoutMode((prev) => (prev === "focus" ? "zen" : "focus"))
                }
              >
                Codexify
              </PhonePressButton>

              {/* beta release indicator — persistent across navigation */}
              <span
                className="inline-flex shrink-0 items-center rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase whitespace-nowrap"
                style={{
                  background: "var(--accent)",
                  color: "var(--text-on-accent)",
                  opacity: 0.85,
                  letterSpacing: "0.05em",
                }}
                title="Beta release — feedback welcome"
              >
                Beta
              </span>

              {/* nav tabs */}
              <PhonePressButton
                isPhoneShell={isPhoneShell}
                className="pill-tab shrink-0 whitespace-nowrap"
                data-state={activeRoomId == null && view === "guardian" ? "active" : "inactive"}
                aria-current={activeRoomId == null && view === "guardian" ? "page" : undefined}
                onClick={() => navigateToView("guardian")}
                style={getMobileNavPillStyle("guardian")}
              >
                Guardian
              </PhonePressButton>
              <PhonePressButton
                isPhoneShell={isPhoneShell}
                className="pill-tab shrink-0 whitespace-nowrap"
                data-state={activeRoomId == null && view === "dashboard" ? "active" : "inactive"}
                aria-current={activeRoomId == null && view === "dashboard" ? "page" : undefined}
                onClick={() => navigateToView("dashboard")}
                style={getMobileNavPillStyle("dashboard")}
              >
                Feed
              </PhonePressButton>
              <PhonePressButton
                isPhoneShell={isPhoneShell}
                className="pill-tab shrink-0 whitespace-nowrap"
                data-state={activeRoomId == null && view === "library" ? "active" : "inactive"}
                aria-current={activeRoomId == null && view === "library" ? "page" : undefined}
                onClick={() => navigateToView("library")}
                style={getMobileNavPillStyle("library")}
              >
                Library
              </PhonePressButton>
              <PhonePressButton
                isPhoneShell={isPhoneShell}
                className="pill-tab shrink-0 whitespace-nowrap"
                data-state={activeRoomId == null && view === "personaStudio" ? "active" : "inactive"}
                aria-current={activeRoomId == null && view === "personaStudio" ? "page" : undefined}
                onClick={() => navigateToView("personaStudio")}
                style={getMobileNavPillStyle("personaStudio")}
              >
                Lens
              </PhonePressButton>
            </div>
          </div>
        </div>
        <div
          ref={utilityClusterRef}
          data-testid="app-shell-utility-cluster"
          className={`codexify-dock__utility-cluster flex shrink-0 items-center ${isPhoneShell ? "gap-[var(--pill-gap)]" : "gap-2"}`}
          style={
            isPhoneShell
              ? undefined
              : {
                  gridColumn: "2",
                  justifySelf: "end",
                  alignSelf: "center",
                }
          }
        >
          {isPhoneShell ? mobileHeaderUtilityActions : desktopHeaderUtilityActions}
        </div>
        </div>
      )}

      {!isPhoneFrameFirstShell && personalSetupNotice}

      {/* ─────────────────────────────────────────────────────────────────────────────
          📺 SECTION: Main Content Area
          The main workspace area. Depending on the selected view, we show:
          - Guardian chat + workspace
          - Dashboard
          - Gallery
          - Documents
          - Settings
         ───────────────────────────────────────────────────────────────────────────── */}
      <div
        data-testid="app-shell-main-content"
        className="relative z-10 isolate flex flex-col flex-1 min-h-0 overflow-hidden items-stretch"
        aria-hidden={isPhoneSidebarOpen ? true : undefined}
        inert={isPhoneSidebarOpen ? true : undefined}
      >
        <div
          className="flex-1 h-full min-h-0 flex overflow-hidden"
          style={{
            paddingTop: isPhoneFrameFirstShell
              ? undefined
              : dockCollapsed
                ? "var(--dock-collapsed-page-gutter)"
                : "var(--page-gutter-top)",   // always-on gutter under the pill dock
            paddingRight: "var(--page-pad)",        // mode-dependent
            paddingBottom: "var(--page-pad)",       // mode-dependent
            paddingLeft: "var(--page-pad)",         // mode-dependent
            ...(isPhoneFrameFirstShell
              ? {
                  "--frame": "1px",
                  "--rim": "1px",
                }
              : {}),
          } as React.CSSProperties}
        >
          {startupLocked && (
            <FrameCard
              fill
              refractiveFallback
              shimmerMode="subtle"
              className="flex h-full w-full min-h-0 overflow-hidden"
            >
              <div
                className="h-full w-full rounded-[var(--card-radius)] border"
                aria-hidden="true"
                style={{
                  borderColor: "var(--panel-border)",
                  background:
                    "linear-gradient(180deg, rgba(255,255,255,0.06), rgba(255,255,255,0.02))",
                }}
              />
            </FrameCard>
          )}
          {!startupLocked && activeRoomId != null && (
            <RoomMode
              roomId={activeRoomId}
              onLeave={() => navigateToView("guardian")}
            />
          )}
          {!startupLocked && activeRoomId == null && view === "documents" && (
            <div
              className="h-full w-full isolate"
              data-active-view="documents"
              data-active-view-contract="left-center-right"
              data-thread-rail="present"
              data-view-family="documents"
              style={{
                "--radius": "var(--card-radius)",
                ...(isPhoneShell ? { "--frame": "1px", "--rim": "1px" } : {}),
                "--gutter": "var(--shell-gap)",
                "--min-h": shellViewportProfile.contentMinHeight,
                borderRadius: "var(--card-radius)",
              } as React.CSSProperties}
            >
              <div
                ref={setLane}
                style={docked ? { gap: 0, position: "relative" } : undefined}
                className={workspaceShellLaneClassName}
                {...workspaceSplitSurfaceProps}
              >
                <div
                  data-testid="workspace-primary-pane"
                  data-pane-basis={
                    showWorkspaceDrawer && !isPhoneShell
                      ? primaryPaneBasis
                      : "100.00%"
                  }
                  data-pane-min-width={
                    showWorkspaceDrawer && !isPhoneShell
                      ? primaryPaneMinWidth
                      : "0px"
                  }
                  className="min-h-0 min-w-0 relative"
                  style={workspacePrimaryPaneStyle}
                >
                  <div
                    className={
                      isPhoneShell
                        ? "flex h-full w-full min-h-0 flex-col overflow-hidden"
                        : documentsSidebarVisible
                          ? "grid h-full w-full min-h-0 overflow-hidden"
                          : "flex h-full w-full min-h-0 flex-col overflow-hidden"
                    }
                    data-testid="documents-shared-shell"
                    data-documents-shared-shell="sidebar-center"
                    style={
                      isPhoneShell
                        ? undefined
                        : documentsSidebarVisible
                          ? {
                              gridTemplateColumns: `${panels.side || sidePreference}px 12px minmax(0, 1fr)`,
                              gap: 0,
                            }
                          : undefined
                    }
                  >
                    {!isPhoneShell && documentsSidebarVisible && (
                      <div
                        className="relative flex h-full min-h-0 shrink-0 basis-[clamp(300px,24vw,360px)] overflow-hidden"
                        data-testid="documents-shared-sidebar-pane"
                        data-shared-sidebar="true"
                      >
                        <FrameCard
                          fill
                          refractiveFallback
                          shimmerMode="subtle"
                          liquidBezelWidth={3}
                          className="flex h-full w-full min-h-0 flex-col box-border"
                          style={{
                            borderRadius: "var(--card-radius)",
                            borderWidth: 1,
                            borderStyle: "solid",
                            borderColor: "var(--panel-border)",
                          }}
                        >
                        <SidebarRoot
                            threads={documentsSidebarThreadsForRender}
                            activeId={
                              documentsScope.kind === "thread"
                                ? String(documentsScope.threadId)
                                : null
                            }
                            onSelect={handleDocumentsSidebarThreadSelect}
                            onNewChat={() => navigateToThread(null)}
                            projectId={
                              documentsScope.projectId == null
                                ? null
                                : String(documentsScope.projectId)
                            }
                            onProjectChange={handleDocumentsSidebarProjectChange}
                            persistence={documentsSidebarPersistence}
                          />
                        </FrameCard>
                      </div>
                    )}
                    {documentsSidebarVisible && sideDivider}
                    {!isPhoneShell && !documentsSidebarVisible && (
                      <button
                        type="button"
                        className="absolute left-0 top-0 z-10 flex h-full w-6 items-center justify-center border-0 bg-transparent opacity-0 transition-opacity duration-200 hover:opacity-100 focus:opacity-100"
                        data-testid="documents-sidebar-edge-affordance"
                        aria-label="Show sidebar"
                        title="Show sidebar"
                        onClick={toggleDocumentsSidebar}
                        style={{ background: "color-mix(in oklab, var(--panel-bg) 60%, transparent)" }}
                      >
                        <span className="text-xs" style={{ color: "var(--muted)" }}>▶</span>
                      </button>
                    )}
                    <FrameCard
                      fill
                      refractiveFallback
                      shimmerMode="subtle"
                      className="h-full w-full min-h-0 flex flex-col overflow-hidden"
                      data-testid="documents-primary-frame"
                    >
                      {phonePrimaryFrameHeader}
                      <div className="min-h-0 flex-1 overflow-hidden">
                        <DocumentsView
                          documents={allDocuments}
                          extColors={extColors}
                          onOpenInThread={openDocInThread}
                          onDeleteDocument={deleteDocument}
                          peopleState={peopleMessagingState}
                          projectId={documentsUploadScope.projectId}
                          threadId={documentsUploadScope.threadId}
                          loading={documentsLoading}
                          error={documentsLoadError}
                        />
                      </div>
                    </FrameCard>
                  </div>
                </div>
                {workspaceDivider}
                {sharedWorkspaceDrawer}
              </div>
            </div>
          )}
          {!startupLocked && activeRoomId == null && view === "library" && (
            <div
              className="h-full w-full isolate"
              data-active-view="library"
              data-active-view-contract="left-center-right"
              data-thread-rail="present"
              data-view-family="library"
              style={{
                "--radius": "var(--card-radius)",
                ...(isPhoneShell ? { "--frame": "1px", "--rim": "1px" } : {}),
                "--gutter": "var(--shell-gap)",
                "--min-h": shellViewportProfile.contentMinHeight,
                borderRadius: "var(--card-radius)",
              } as React.CSSProperties}
            >
              <div
                ref={setLane}
                style={docked ? { gap: 0, position: "relative" } : undefined}
                className={workspaceShellLaneClassName}
                {...workspaceSplitSurfaceProps}
              >
                <div
                  data-testid="workspace-primary-pane"
                  data-pane-basis={
                    showWorkspaceDrawer && !isPhoneShell
                      ? primaryPaneBasis
                      : "100.00%"
                  }
                  data-pane-min-width={
                    showWorkspaceDrawer && !isPhoneShell
                      ? primaryPaneMinWidth
                      : "0px"
                  }
                  className="min-h-0 min-w-0 relative"
                  style={workspacePrimaryPaneStyle}
                >
                  <div
                    className={
                      isPhoneShell
                        ? "flex h-full w-full min-h-0 flex-col overflow-hidden"
                        : documentsSidebarVisible
                          ? "grid h-full w-full min-h-0 overflow-hidden"
                          : "flex h-full w-full min-h-0 flex-col overflow-hidden"
                    }
                    data-testid="library-shared-shell"
                    data-documents-shared-shell="sidebar-center"
                    style={
                      isPhoneShell
                        ? undefined
                        : documentsSidebarVisible
                          ? {
                              gridTemplateColumns: `${panels.side || sidePreference}px 12px minmax(0, 1fr)`,
                              gap: 0,
                            }
                          : undefined
                    }
                  >
                    {!isPhoneShell && documentsSidebarVisible && (
                      <div
                        className="relative flex h-full min-h-0 shrink-0 basis-[clamp(300px,24vw,360px)] overflow-hidden"
                        data-testid="documents-shared-sidebar-pane"
                        data-shared-sidebar="true"
                      >
                        <FrameCard
                          fill
                          refractiveFallback
                          shimmerMode="subtle"
                          liquidBezelWidth={3}
                          className="flex h-full w-full min-h-0 flex-col box-border"
                          style={{
                            borderRadius: "var(--card-radius)",
                            borderWidth: 1,
                            borderStyle: "solid",
                            borderColor: "var(--panel-border)",
                          }}
                        >
                        <SidebarRoot
                            threads={documentsSidebarThreadsForRender}
                            activeId={
                              documentsScope.kind === "thread"
                                ? String(documentsScope.threadId)
                                : null
                            }
                            onSelect={handleDocumentsSidebarThreadSelect}
                            onNewChat={() => navigateToThread(null)}
                            projectId={
                              documentsScope.projectId == null
                                ? null
                                : String(documentsScope.projectId)
                            }
                            onProjectChange={handleDocumentsSidebarProjectChange}
                            persistence={documentsSidebarPersistence}
                          />
                        </FrameCard>
                      </div>
                    )}
                    {documentsSidebarVisible && sideDivider}
                    {!isPhoneShell && !documentsSidebarVisible && (
                      <button
                        type="button"
                        className="absolute left-0 top-0 z-10 flex h-full w-6 items-center justify-center border-0 bg-transparent opacity-0 transition-opacity duration-200 hover:opacity-100 focus:opacity-100"
                        data-testid="documents-sidebar-edge-affordance"
                        aria-label="Show sidebar"
                        title="Show sidebar"
                        onClick={toggleDocumentsSidebar}
                        style={{ background: "color-mix(in oklab, var(--panel-bg) 60%, transparent)" }}
                      >
                        <span className="text-xs" style={{ color: "var(--muted)" }}>▶</span>
                      </button>
                    )}
                    <FrameCard
                      fill
                      refractiveFallback
                      shimmerMode="subtle"
                      className="h-full w-full min-h-0 flex flex-col overflow-hidden"
                      data-testid="library-primary-frame"
                    >
                      {phonePrimaryFrameHeader}
                      <div className="min-h-0 flex-1 overflow-hidden">
                        {auth.ready && auth.status === "authenticated" ? (
                          <LibraryView
                            key={runtimeVersion}
                            focusOrigin={focused?.origin}
                            onFocusReturned={focused?.returning ? () => setFocusRequest(null) : undefined}
                            onOpenInSpaces={openInSpaces}
                            scope={documentsScope}
                            extColors={extColors}
                            onOpenInThread={openDocInThread}
                            onDeleteDocument={deleteDocument}
                            onImageSelect={openChatWithPrompt}
                          />
                        ) : (
                          <p role="status">Library unavailable</p>
                        )}
                      </div>
                    </FrameCard>
                  </div>
                </div>
                {workspaceDivider}
                {sharedWorkspaceDrawer}
              </div>
            </div>
          )}
          {!startupLocked && activeRoomId == null && view === "gallery" && (
            <>
              <FrameCard
                fill
                refractiveFallback
                shimmerMode="subtle"
                className="flex h-full w-full min-h-0 flex-col overflow-hidden"
                data-testid="gallery-primary-frame"
              >
                {phonePrimaryFrameHeader}
                <div className="flex min-h-0 flex-1 flex-col p-[var(--card-pad)]">
                  <div className="text-sm opacity-80 mb-2" style={{ color: "var(--muted)" }}>Gallery</div>
                  <div
                    className="min-h-0"
                    style={galleryGridStyle}
                    onDrop={galleryUploader.onDrop}
                    onDragOver={galleryUploader.onDragOver}
                  >
                    {galleryItemsToRender.map((g, i) => {
                      const resolvedSrc = normalizeGallerySrc(g.src) || g.src;
                      return (
                      <div
                        key={g.src || i}
                        className="relative w-full min-w-0 overflow-hidden rounded-[var(--radius)] border"
                        style={{
                          aspectRatio: "1 / 1",
                          boxSizing: "border-box",
                          background: "var(--panel-bg)",
                          borderColor: "var(--panel-border)",
                          boxShadow: "inset 0 1px 0 rgba(255,255,255,0.06), inset 0 -10px 24px rgba(0,0,0,0.18)",
                        }}
                        onContextMenu={(e) => { e.preventDefault(); setGalleryMenu({ x: e.clientX, y: e.clientY, src: resolvedSrc }); }}
                      >
                        <AppShellGalleryImage src={resolvedSrc} alt={g.prompt} />
                        {visionBusySrc === resolvedSrc && (
                          <div className="absolute inset-0 grid place-items-center bg-black/40">
                            <div className="h-6 w-6 rounded-full border-2 border-white/70 border-t-transparent animate-spin" />
                          </div>
                        )}
                        {g.mock && (
                          <span
                            className="absolute left-2 top-2 z-10 rounded-full px-2 py-1 text-[10px] border"
                            style={{
                              background:
                                "color-mix(in oklab, var(--chip-bg) 86%, transparent)",
                              color: "var(--text)",
                              borderColor: "var(--chip-border)",
                            }}
                          >
                            Mock
                          </span>
                        )}
                      </div>
                      );
                    })}
                  </div>
                  <div className="flex items-center justify-between gap-2 pt-3 text-xs opacity-80">
                    <div>Drag & drop images or documents here, or</div>
                    <button type="button" className="underline" onClick={galleryUploader.pick}>Choose files</button>
                    <button type="button" className="underline ml-2" onClick={() => setShowImgGenGallery(true)}>Generate Image</button>
                  </div>
                </div>
              </FrameCard>
              <ImageGenModal open={showImgGenGallery} onOpenChange={setShowImgGenGallery} />
            </>
          )}
          {!startupLocked && activeRoomId == null && view === "guardian" && (
            <div
              className="h-full w-full isolate"
              data-active-view="guardian"
              data-active-view-contract="left-center-right"
              data-thread-rail="present"
              data-view-family="guardian"
              style={{ "--gutter": "var(--shell-gap)" } as React.CSSProperties}
            >
              <div
                ref={setLane}
                data-primary-canvas={canvasPane ?? "split"}
                onPointerDownCapture={recordPrimaryUse}
                onKeyDownCapture={recordPrimaryUse}
                style={docked ? { gap: 0, position: "relative", flexDirection: canvasPane ? "column" : undefined } : undefined}
                className={workspaceShellLaneClassName}
                {...workspaceSplitSurfaceProps}
              >
                {canvasControls}
                <div
                  data-testid="workspace-primary-pane"
                  data-pane-basis={
                    showWorkspaceDrawer && !isPhoneShell
                      ? primaryPaneBasis
                      : "100.00%"
                  }
                  data-pane-min-width={
                    showWorkspaceDrawer && !isPhoneShell
                      ? primaryPaneMinWidth
                      : "0px"
                  }
                  className="min-h-0 min-w-0"
                  style={workspacePrimaryPaneStyle}
                >
                  <GuardianChatWindow mode={canFloatGuardian ? guardianWindowMode : "docked"}
                    onModeChange={setGuardianWindowMode} opener={guardianOpener}
                    onDock={() => {
                      setGuardianWindowMode("docked");
                      setWorkspaceLayoutMode(laneWidth >= CHAT_MIN + WORK_MIN + DIVIDER * 2 ? "balanced_split" : "chat_focus");
                    }}>
                    <div
                      className="flex h-full w-full min-h-0 isolate flex-col"
                      aria-busy={sessionComposerBlocked}
                      data-composer-blocked={
                        sessionComposerBlocked ? "true" : "false"
                      }
                      style={{
                        ...(isPhoneShell ? { "--frame": "1px", "--rim": "1px" } : {}),
                      } as React.CSSProperties}
                    >
                      <ErrorBoundary>
                        <ComposerGlassContext.Provider value={{
                          treatment: glassMaterial.effective,
                          wallpaperUrl: !canFloatGuardian || guardianWindowMode === "docked"
                            ? renderableWallpaper
                            : null,
                        }}>
                        <GreetingBackdropContext.Provider value={renderableWallpaper && (!canFloatGuardian || guardianWindowMode === "docked") ? {
                          src: renderableWallpaper,
                          elementRef: shellSurfaceRef,
                          wash: wallpaperWash,
                          underlay: wallpaperUnderlay,
                          mode: resolved,
                        } : null}>
                        <GuardianChatWithSidebar
                          key={`guardian-surface-${guardianSurfaceEpoch}`}
                          sidebarOpener={sidebarOpener}
                          allowDockedSidebar={docked ? panels.fitsSidebar && canvasPane !== "workspace" : undefined}
                          onDockedSidebarChange={setSideVisible}
                          sidebarWidth={panels.side || sidePreference}
                          sidebarDivider={sideDivider}
                          guardianName={guardianName}
                          userName={userName}
                          userProfession={role}
                          prefill={prefill}
                          onPrefillConsumed={() => setPrefill(undefined)}
                          conversationOrigin={conversationOrigin}
                          returnSpine={returned?.origin.spine}
                          question={returned?.question}
                          documentReturn={reader && returned ? {
                            origin: returned.origin,
                            open: returnToReader,
                            retire: () => {
                              if (focusSequence.current !== reader.sequence) return;
                              focusSequence.current++;
                              setHandoff((prev) => prev?.reader === reader
                                ? { ...prev, reader: undefined, question: undefined }
                                : prev);
                            },
                          } : undefined}
                          pendingDocumentTiles={pendingComposerDocumentTiles}
                          onPendingDocumentTilesConsumed={() =>
                            setPendingComposerDocumentTiles([])
                          }
                          onWorkspaceToggle={toggleWorkspaceDrawer}
                          workspaceOpen={workspaceDrawerOpen}
                          providerRuntimeState={providerRuntimeState}
                          runtimeHealth={runtimeHealth}
                          activeWorkspaceDoc={null}
                          onWorkspaceClose={closeWorkspaceDrawer}
                          onProjectChange={handleGuardianProjectChange}
                          onSidebarSnapshot={handleGuardianSidebarSnapshot}
                          activeApplicationView={view}
                          applicationDestinations={
                            PHONE_NAVIGATION_DESTINATIONS
                          }
                          onNavigateApplicationView={navigateToView}
                          isApplicationNavigationExpanded={
                            isApplicationNavigationExpanded
                          }
                          onApplicationNavigationExpandedChange={
                            setIsApplicationNavigationExpanded
                          }
                          frameFirstMobile={isNarrowGuardianFrameShell}
                          mobileFramePrelude={guardianMobileFramePrelude}
                          browserFocused={isFocusedBrowser}
                          focusedSidebarOpen={focusedSidebarOpen}
                          focusedSidebarPinned={focusedSidebarPinned && focusSidebarFits}
                          onFocusedSidebarOpenChange={setFocusedSidebarVisibility}
                          onFocusedSidebarPinnedChange={(pinned) => {
                            setFocusedSidebarPinned(pinned);
                            if (pinned) setFocusedSidebarOpen(true);
                          }}
                          focusedShelfStyle={styleVars as React.CSSProperties}
                        />
                        </GreetingBackdropContext.Provider>
                        </ComposerGlassContext.Provider>
                      </ErrorBoundary>
                    </div>
                  </GuardianChatWindow>
                </div>
                {workspaceDivider}
                {sharedWorkspaceDrawer}
              </div>
            </div>
          )}
          {!startupLocked && activeRoomId == null && view === "dashboard" && (
            <div
              className="h-full w-full isolate"
              data-active-view="dashboard"
              data-active-view-contract="center-right"
              data-thread-rail="absent"
              data-view-family="dashboard"
              style={{ "--gutter": "var(--shell-gap)" } as React.CSSProperties}
            >
              <div
                ref={setLane}
                style={docked ? { gap: 0, position: "relative" } : undefined}
                className={workspaceShellLaneClassName}
                {...workspaceSplitSurfaceProps}
              >
                <div
                  data-testid="workspace-primary-pane"
                  data-pane-basis={
                    showWorkspaceDrawer && !isPhoneShell
                      ? primaryPaneBasis
                      : "100.00%"
                  }
                  data-pane-min-width={
                    showWorkspaceDrawer && !isPhoneShell
                      ? primaryPaneMinWidth
                      : "0px"
                  }
                  className="min-h-0 min-w-0"
                  style={workspacePrimaryPaneStyle}
                >
                  {isPhoneShell ? (
                    <FrameCard
                      fill
                      refractiveFallback
                      shimmerMode="subtle"
                      className="flex h-full w-full min-h-0 flex-col overflow-hidden"
                      data-testid="dashboard-primary-frame"
                    >
                      {phonePrimaryFrameHeader}
                      <div className="min-h-0 flex-1 overflow-hidden">
                        <DashboardView
                          extColors={extColors}
                          gallery={gallery}
                          onImagePrompt={openChatWithPrompt}
                          onRequestNewProject={openCreateProjectModal}
                          onRequestNewThread={createThreadFromDashboard}
                          onNavigateDocuments={() => navigateToView("library")}
                          onNavigateGallery={() => navigateToView("library")}
                          threadGridRows={dashboardThreadRows}
                        />
                      </div>
                    </FrameCard>
                  ) : (
                    <DashboardView
                      extColors={extColors}
                      gallery={gallery}
                      onImagePrompt={openChatWithPrompt}
                      onRequestNewProject={openCreateProjectModal}
                      onRequestNewThread={createThreadFromDashboard}
                      onNavigateDocuments={() => navigateToView("library")}
                      onNavigateGallery={() => navigateToView("library")}
                      threadGridRows={dashboardThreadRows}
                    />
                  )}
                </div>
                {workspaceDivider}
                {sharedWorkspaceDrawer}
              </div>
            </div>
          )}
          {!startupLocked && activeRoomId == null && view === "settings" && (
            <FrameCard
              refractiveFallback
              shimmerMode="subtle"
              className="mx-auto w-full min-h-0 max-h-full flex flex-col overflow-hidden"
              data-testid="settings-framecard"
              style={settingsLayout}
            >
              {phonePrimaryFrameHeader}
              <div className="w-full min-h-0 flex-1 overflow-auto p-0" data-testid="settings-scroll-body">
                <ErrorBoundary>
                  <SettingsView
                    key={generalProjectSessionScope}
                    threadId={routeThreadIdFromPath(lastGuardianPathRef.current ?? "") ?? undefined}
                    onOpenConversation={returnToGuardian}
                    onOpenLensEditor={() => navigateToView("personaStudio")}
                    mode={mode}
                    setMode={setMode}
                    guardianName={guardianName}
                    setGuardianName={setGuardianName}
                    userName={userName}
                    setUserName={setUserName}
                    role={role}
                    setRole={setRole}
                    notes={notes}
                    setNotes={setNotes}
                    baseColor={baseColor}
                    setBaseColor={setBaseColor}
                    depth={depth}
                    setDepth={setDepth}
                    fade={fade}
                    setFade={setFade}
                    resolved={resolved}
                    systemPrompt={systemPrompt}
                    setSystemPrompt={setSystemPrompt}
                    wallpaper={wallpaper}
                    setWallpaper={setWallpaperPreference}
                    extColors={extColors}
                    setExtColors={setExtColors}
                    dashboardThreadRows={dashboardThreadRows}
                    setDashboardThreadRows={setDashboardThreadRows}
                    surfaceDepth={surfaceDepth}
                    setSurfaceDepth={setSurfaceDepth}
                    surfaceWarmth={surfaceWarmth}
                    setSurfaceWarmth={setSurfaceWarmth}
                    glassTreatment={glassMaterial.preference}
                    setGlassTreatment={setGlassTreatment}
                    glassTreatmentEffective={glassMaterial.effective}
                    glassTreatmentOverridden={glassMaterial.overriddenForAccessibility}
                    onStartFeedbackConversation={openFeedbackConversation}
                    onOpenConfigurationInspector={() => navigateToView("configurationInspector")}
                    ingestionEnabled={ingestionEnabled}
                    setIngestionEnabled={setIngestionEnabled}
                  />
                </ErrorBoundary>
              </div>
            </FrameCard>
          )}
          {!startupLocked && activeRoomId == null && view === "configurationInspector" && (
            <FrameCard
              refractiveFallback
              shimmerMode="subtle"
              className="mx-auto flex w-full min-w-0 min-h-0 max-h-full flex-col overflow-hidden"
              data-testid="configuration-inspector-framecard"
              style={settingsLayout}
            >
              {phonePrimaryFrameHeader}
              <div className="w-full min-w-0 min-h-0 flex-1 overflow-auto">
                <ErrorBoundary>
                  <ConfigurationInspectorView
                    onBackToSettings={() => navigateToView("settings")}
                    snapshotRequest={configurationSnapshotRequest}
                  />
                </ErrorBoundary>
              </div>
            </FrameCard>
          )}
          {!startupLocked && activeRoomId == null && view === "flowBuilder" && (
            <div
              className="h-full w-full isolate"
              data-active-view="flowBuilder"
              data-active-view-contract="single-panel"
              data-thread-rail="absent"
              data-view-family="flowBuilder"
            >
              <FrameCard
                refractiveFallback
                shimmerMode="subtle"
                className="flex h-full w-full min-h-0 flex-col overflow-hidden"
                data-testid="flow-builder-framecard"
              >
                <FlowBuilderPage onReturnToGuardian={returnToGuardian} />
              </FrameCard>
            </div>
          )}
          {!startupLocked && activeRoomId == null && view === "personaStudio" && (
            <div
              className="h-full w-full isolate"
              data-active-view="personaStudio"
              data-active-view-contract="assistant-configuration"
              data-thread-rail="absent"
              data-view-family="personaStudio"
            >
              <PersonaStudioPage />
            </div>
          )}
        </div>
      </div>
      </div>
      </div>
      {startupOverlay && <div className="absolute inset-0 z-[1400]">{startupOverlay}</div>}
      {projectModalOpen && typeof document !== "undefined" && createPortal(
        <div className="fixed inset-0 z-[1200] flex items-center justify-center px-4">
          <div
            className="absolute inset-0 bg-black/60 backdrop-blur-sm"
            onClick={closeCreateProjectModal}
          />
          <form
            onSubmit={handleProjectSubmit}
            className="relative z-[1201] w-[min(480px,90vw)] rounded-[var(--card-radius)] border p-6 flex flex-col gap-4 shadow-xl"
            style={{ background: "var(--panel-bg)", borderColor: "var(--panel-border)" }}
          >
            <div>
              <h2 className="text-lg font-semibold" style={{ color: "var(--text)" }}>
                Create Project
              </h2>
              <p className="text-sm mt-1 opacity-70" style={{ color: "var(--muted)" }}>
                Name your project and optionally pick an icon for quick recognition.
              </p>
            </div>
            <div className="space-y-3">
              <div className="space-y-2">
                <label className="text-sm font-medium" htmlFor="projectName" style={{ color: "var(--text)" }}>
                  Project name
                </label>
                <Input
                  id="projectName"
                  value={projectModalName}
                  onChange={(event) => setProjectModalName(event.target.value)}
                  placeholder="e.g., Research, Launch Prep…"
                  className="rounded-[var(--tile-radius)]"
                  style={{ background: "transparent", borderColor: "var(--panel-border)", color: "var(--text)" }}
                  disabled={projectModalSaving}
                  autoFocus
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium" htmlFor="projectIcon" style={{ color: "var(--text)" }}>
                  Icon (optional)
                </label>
                <Input
                  id="projectIcon"
                  value={projectModalIcon}
                  onChange={(event) => setProjectModalIcon(event.target.value)}
                  placeholder="📁"
                  className="rounded-[var(--tile-radius)]"
                  style={{ background: "transparent", borderColor: "var(--panel-border)", color: "var(--text)" }}
                  disabled={projectModalSaving}
                />
              </div>
              {projectModalError && (
                <div className="text-sm font-medium text-red-400">
                  {projectModalError}
                </div>
              )}
            </div>
            <div className="flex justify-end gap-3 pt-2">
              <Button
                type="button"
                variant="ghost"
                onClick={closeCreateProjectModal}
                disabled={projectModalSaving}
                className="rounded-full px-4"
              >
                Cancel
              </Button>
              <Button
                type="submit"
                className="rounded-full px-4"
                disabled={projectModalSaving}
              >
                {projectModalSaving ? "Creating…" : "Create Project"}
              </Button>
            </div>
          </form>
        </div>,
        document.getElementById("cfy-portal-root") ??
          document.getElementById("app") ??
          document.getElementById("root") ??
          document.body
      )}
      <ToastPortal />
      {galleryMenu && (
        <ContextMenu
          x={galleryMenu.x}
          y={galleryMenu.y}
          onClose={() => setGalleryMenu(null)}
          items={[
            ...(galleryMenu.src ? [{ label: "Set as wallpaper", onClick: () => { setWallpaperPreference(galleryMenu.src!, accountAppearance.epoch); } }] : []),
            ...(galleryMenu.src ? [{ label: "Generate Prompt", onClick: () => generatePromptForImage(galleryMenu.src!) }] : []),
            ...(galleryMenu.src ? [{ label: "Delete", onClick: () => {
              const src = galleryMenu.src!;
              const removed = gallery.find(
                (g) => normalizeGallerySrc(g.src) === normalizeGallerySrc(src)
              );
              deleteGalleryItem(src);
              try {
                window.dispatchEvent(new CustomEvent("cfy:toast", { detail: { message: "Image deleted", actionLabel: "Undo", onAction: () => {
                  if (removed) setGallery((prev) => [removed, ...prev]);
                }}}));
              } catch {}
            }}] : []),
          ]}
        />
      )}
    </div>
    </UnifiedDesktopCompositor>
    {focused && !focused.returning && (
      <div style={styleVars as React.CSSProperties}>
        <FocusedDocumentView
          key={focused.sequence}
          backRef={focusedBack}
          resume={focused.resume}
          onConversation={focused.resume ? closeReader : undefined}
          ask={{
            projectId: conversationOrigin.current?.projectId ?? null,
            threadTitle: conversationOrigin.current?.title,
            async open(target, signal, visits) {
              const origin = conversationOrigin.current;
              if (!origin || origin.projectId !== target.projectId) return false;
              const { spine, threadId, tabId } = origin;
              let invocation = focused.sequence;
              const current = () =>
                getAuthState() === auth &&
                auth.status === "authenticated" &&
                getRuntimeConfigVersion() === runtimeVersion &&
                focusSequence.current === invocation &&
                spine.getActiveTabId() === tabId &&
                spine.getActiveTab()?.threadId === String(threadId);
              if (!current()) return false;
              const [{ thread }, access] = await Promise.all([
                fetchChatThread(threadId),
                documentAccess(target.id, signal),
              ]);
              if (
                signal.aborted ||
                !current() ||
                conversationOrigin.current !== origin ||
                !thread ||
                Number(thread.id) !== threadId ||
                thread.archived_at ||
                thread.project_id !== target.projectId ||
                access.project_id !== target.projectId ||
                !access.enabled ||
                access.embedding_status !== "ready"
              )
                return false;
              if (focused.resume) invocation = ++focusSequence.current;
              const clear = () =>
                setHandoff((prev) =>
                  prev?.question?.invocation === invocation
                    ? { ...prev, question: undefined }
                    : prev
                );
              setHandoff({
                owner: conversationOrigin,
                origin,
                reader: {
                  session: librarySession,
                  origin: focused.origin,
                  visits,
                  projectId: target.projectId,
                  sequence: invocation,
                },
                question: { ...target, tabId, threadId, invocation, current, clear },
              });
              setFocusRequest(null);
              window.history.replaceState({}, "", resolvePathForView("guardian", threadId));
              window.dispatchEvent(new PopStateEvent("popstate"));
              return true;
            },
          }}
          id={focused.origin.id}
          scope={documentsScope}
          onReturn={() => {
            dismissFocus();
            if (focused.resume) {
              // Keep the exact Library query instead of seeding from chat.
              documentsEntrySeededRef.current = true;
              setDocumentsScopeReady(true);
              window.history.replaceState({}, "", resolvePathForView("library", null));
              setView("library");
              return;
            }
            if (window.history.state?.spacesFocus) window.history.back();
          }}
        />
      </div>
    )}
    </OnboardingProvider>
  );
}
