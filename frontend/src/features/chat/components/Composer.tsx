/**
 * Composer.tsx
 *
 * Renders the chat composer input and controls, including turn-based gating
 * to prevent overlapping user sends while an assistant reply is in flight.
 */
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { BookOpen, Send, X, FileText, Maximize2, Minimize2 } from "lucide-react";
import { UploadedAttachment, toAbsoluteMediaUrl } from "@/hooks/useUploader";
import { ImageGenModal } from "@/components/modals/ImageGenModal";
import { requireImageCommandDiscovery, resolveImageGenerationIntent, type ImageGenerationIntent } from "@/features/chat/imageGeneration";
import { cn } from "@/lib/utils";
import api from "@/lib/api";
import { ComposerActionMenu } from "@/features/chat/components/ComposerActionMenu";
import ComposerSelectMenu, {
  type ComposerSelectOption,
} from "@/features/chat/components/ComposerSelectMenu";
import { SolarEffortControl } from "@/features/chat/components/SolarEffortControl";
import {
  DEFAULT_COMPOSER_INFERENCE_MODE,
  type ComposerInferenceMode,
} from "@/types/inference";
import {
  buildSlashCommandSendPayload,
  filterSlashCommands,
  resolveSlashCommand,
  resolveSlashCommandIntent,
  type SlashCommandDefinition,
  type SlashCommandIntentPayload,
} from "@/contracts/slashCommands";
import {
  CHAT_COMPOSER_CONTROLS_BOTTOM_GAP_CLASS,
  CHAT_COMPOSER_SEND_EDGE_INSET_CLASS,
  CHAT_COMPOSER_SEND_SLOT_BALANCE_CLASS,
} from "@/features/chat/chatLane";
import {
  parseInlineCommandDraft,
  type InlineCommandDefinition,
  type InlineCommandName,
  type InlineCommandOption,
  type InlineCommandOptionSets,
} from "@/features/chat/inlineCommands";
import type { CodingLoopExecutionMode } from "@/features/chat/codingLoop/CodingLoop";
import type { SlashCommandLibrary } from "@/features/chat/useSlashCommandLibrary";
const ACCEPTED_ATTACHMENTS =
  [
    "image/*",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
    ".docx",
    ".md",
    ".txt",
  ].join(",");
const DEFAULT_DRAFT_SYNC_DEBOUNCE_MS = 350;
const EMPTY_SLASH_COMMANDS: readonly SlashCommandDefinition[] = [];
const MIN_COMPOSER_ROWS = 2;
const MAX_COMPOSER_ROWS = 6;
const MIN_COMPOSER_ROWS_MOBILE = 1;
const MAX_COMPOSER_ROWS_MOBILE = 4;
const FALLBACK_LINE_HEIGHT_PX = 24;
const GENERIC_UPLOAD_ERROR_MESSAGE = "Upload failed. Please try again.";
const COMPOSER_TEXTAREA_PAD_X = "var(--composer-text-pad-x, 14px)";
const COMPOSER_TEXTAREA_PAD_Y = "var(--composer-text-pad-y, 10px)";
const COMPOSER_EXPANDED_MAX_HEIGHT = "clamp(14rem, 34vh, 22rem)";
const COMPOSER_EXPAND_CONTROL_TEXT_INSET = `calc(${COMPOSER_TEXTAREA_PAD_X} + var(--composer-control-size, 1.5rem) + ${COMPOSER_TEXTAREA_PAD_X})`;
const COMPOSER_OVERFLOW_TOLERANCE_PX = 2;

const parsePx = (value?: string | null) => {
  const parsed = Number.parseFloat(value ?? "");
  return Number.isFinite(parsed) ? parsed : 0;
};

const measureComposerHeights = (
  el: HTMLTextAreaElement,
  minimumRows = MIN_COMPOSER_ROWS,
  maximumRows = MAX_COMPOSER_ROWS
) => {
  const style = window.getComputedStyle(el);
  const lineHeight = (() => {
    const fromStyle = parsePx(style.lineHeight);
    if (fromStyle) return fromStyle;
    const fontSize = parsePx(style.fontSize);
    return fontSize ? fontSize * 1.5 : FALLBACK_LINE_HEIGHT_PX;
  })();

  const paddingBlock = parsePx(style.paddingTop) + parsePx(style.paddingBottom);
  const borderBlock = parsePx(style.borderTopWidth) + parsePx(style.borderBottomWidth);

  return {
    minHeight: lineHeight * minimumRows + paddingBlock + borderBlock,
    maxHeight: lineHeight * maximumRows + paddingBlock + borderBlock,
    maxContentHeight: lineHeight * maximumRows + paddingBlock,
  } as const;
};

const autosizeComposerTextarea = (
  el: HTMLTextAreaElement,
  minimumRows = MIN_COMPOSER_ROWS,
  maximumRows = MAX_COMPOSER_ROWS
) => {
  const { minHeight, maxHeight } = measureComposerHeights(el, minimumRows, maximumRows);
  el.style.minHeight = `${minHeight}px`;
  el.style.maxHeight = `${maxHeight}px`;
  el.style.height = "auto";
  const nextHeight = Math.min(el.scrollHeight, maxHeight);
  el.style.height = `${nextHeight}px`;
  el.style.overflowY = el.scrollHeight > maxHeight ? "auto" : "hidden";
};

const hasCollapsedComposerOverflow = (
  el: HTMLTextAreaElement,
  minimumRows = MIN_COMPOSER_ROWS,
  maximumRows = MAX_COMPOSER_ROWS
) => {
  const { minHeight, maxHeight, maxContentHeight } = measureComposerHeights(
    el,
    minimumRows,
    maximumRows
  );
  const previousStyle = {
    minHeight: el.style.minHeight,
    maxHeight: el.style.maxHeight,
    height: el.style.height,
    overflowY: el.style.overflowY,
    paddingRight: el.style.paddingRight,
  };

  el.style.minHeight = `${minHeight}px`;
  el.style.maxHeight = `${maxHeight}px`;
  el.style.paddingRight = COMPOSER_TEXTAREA_PAD_X;
  el.style.height = "auto";
  const scrollHeight = el.scrollHeight;
  el.style.height = `${Math.min(scrollHeight, maxHeight)}px`;
  const hasOverflow =
    scrollHeight >
    Math.min(el.clientHeight || maxContentHeight, maxContentHeight) +
      COMPOSER_OVERFLOW_TOLERANCE_PX;

  el.style.minHeight = previousStyle.minHeight;
  el.style.maxHeight = previousStyle.maxHeight;
  el.style.height = previousStyle.height;
  el.style.overflowY = previousStyle.overflowY;
  el.style.paddingRight = previousStyle.paddingRight;

  return hasOverflow;
};

const expandComposerTextarea = (el: HTMLTextAreaElement) => {
  el.style.minHeight = "var(--composer-expanded-max-h)";
  el.style.maxHeight = "var(--composer-expanded-max-h)";
  el.style.height = "var(--composer-expanded-max-h)";
  el.style.overflowY = "auto";
};

export type ComposerSendOptions = {
  threadIdOverride?: number;
  slashIntent?: SlashCommandIntentPayload;
  executionMode?: CodingLoopExecutionMode;
  imageGeneration?: ImageGenerationIntent;
};

type DepthMode = "shallow" | "normal" | "deep" | "diagnostic";

type DraftAttachment = {
  id: string;
  file: File;
  kind: "image" | "document";
  previewUrl?: string;
};

function normalizeOptionalPositiveProjectId(value: unknown): number | null {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return null;
  return parsed > 0 ? parsed : null;
}

function inferProjectIdFromLocation(fallback: number | null = null): number | null {
  if (typeof window === "undefined") return fallback;
  const path = window.location.pathname || "";
  // Common shapes: /projects/:id, /project/:id, /p/:id
  const match = path.match(/\/(?:projects?|p)\/(\d+)/i);
  if (!match) return fallback;
  return normalizeOptionalPositiveProjectId(match[1]) ?? fallback;
}

function inferProjectIdFromStorage(): number | null {
  if (typeof window === "undefined") return null;
  try {
    const keys = [
      "cfy.lastProjectId",
      "cfy.projectId",
      "cfy.activeProjectId",
      "cfy.generalProjectId",
      "cfy.defaultProjectId",
      "projectId",
    ];
    for (const key of keys) {
      const raw = window.localStorage.getItem(key);
      const parsed = normalizeOptionalPositiveProjectId(raw);
      if (parsed !== null) return parsed;
    }
  } catch {}
  return null;
}

function sanitizeUploadError(err: unknown): string {
  const detail = (err as any)?.response?.data?.detail;
  const rawMessage =
    typeof detail === "string"
      ? detail
      : typeof detail?.message === "string"
        ? detail.message
        : typeof (err as any)?.message === "string"
          ? (err as any).message
          : "";

  if (!rawMessage.trim()) {
    return GENERIC_UPLOAD_ERROR_MESSAGE;
  }

  if (
    /(foreignkey|psycopg|sqlalchemy|traceback|stack trace|insert into|constraint)/i.test(
      rawMessage
    )
  ) {
    return GENERIC_UPLOAD_ERROR_MESSAGE;
  }

  return rawMessage;
}

export function Composer({
  onSend,
  ensureThreadIdForAttachments,
  prefill,
  onPrefillConsumed,
  threadId,
  isSending,
  isTurnInFlight,
  draftValue,
  question,
  draftScopeKey,
  draftSyncDebounceMs,
  onDraftValueChange,
  activeProviderId,
  providerOptions = [],
  providerOpenSignal,
  onProviderChange,
  activeModelId = "default",
  modelOptions = [],
  onModelChange,
  thinkingEffortLevels,
  thinkingEffort = "default",
  onThinkingEffortChange,
  activeInferenceMode = DEFAULT_COMPOSER_INFERENCE_MODE,
  inferenceModeOptions = [],
  onInferenceModeChange,
  depthMode = "normal",
  depthOptions = [],
  onDepthModeChange,
  onVoiceTurn,
  voiceTurnLabel = "Upload voice turn",
  sourceMode = "project",
  sourceOptions = [],
  onSourceModeChange,
  projectId,
  projectOptions = [],
  onProjectChange,
  presentationMode = "conversation",
  compactMobile = false,
  slashCommandLibrary,
  mobileModelId,
  mobileModelLabel,
  mobileModelOptions = [],
  onMobileModelChange,
}: {
  onSend: (t: string, options?: ComposerSendOptions) => Promise<void> | void;
  ensureThreadIdForAttachments?: (
    bodyText: string
  ) => Promise<number | null>;
  prefill?: string;
  onPrefillConsumed?: () => void;
  threadId?: number;
  isSending?: boolean;
  isTurnInFlight?: boolean;
  draftValue?: string;
  question?: import("@/features/workspace/structuredDocument").QuestionSelection;
  draftScopeKey?: string;
  draftSyncDebounceMs?: number;
  onDraftValueChange?: (value: string) => void;
  activeProviderId?: string | null;
  providerOptions?: ComposerSelectOption[];
  providerOpenSignal?: number;
  onProviderChange?: (providerId: string) => void;
  activeModelId?: string;
  modelOptions?: ComposerSelectOption[];
  onModelChange?: (modelId: string) => void;
  /** Mobile model selection props for the action menu */
  mobileModelId?: string;
  mobileModelLabel?: string;
  mobileModelOptions?: ComposerSelectOption[];
  onMobileModelChange?: (modelId: string) => void;
  thinkingEffortLevels?: string[];
  thinkingEffort?: string;
  onThinkingEffortChange?: (level: string) => void;
  activeInferenceMode?: ComposerInferenceMode;
  inferenceModeOptions?: ComposerSelectOption[];
  onInferenceModeChange?: (mode: ComposerInferenceMode) => void;
  depthMode?: DepthMode;
  depthOptions?: Array<{
    value: DepthMode;
    label: string;
    description: string;
  }>;
  onDepthModeChange?: (mode: DepthMode) => void;
  onVoiceTurn?: () => void;
  voiceTurnLabel?: string;
  sourceMode?: string;
  sourceOptions?: ComposerSelectOption[];
  onSourceModeChange?: (mode: string) => void;
  projectId?: number | string | null;
  projectOptions?: ComposerSelectOption[];
  onProjectChange?: (projectId: string) => void;
  presentationMode?: "landing" | "conversation";
  documentTiles?: unknown[];
  onDocumentTileRemove?: (tile: unknown) => void;
  currentRequestState?: unknown;
  providerRuntimeState?: unknown;
  onCatalogRefresh?: () => void;
  compactMobile?: boolean;
  slashCommandLibrary?: SlashCommandLibrary;
}) {
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const composerSurfaceRef = useRef<HTMLDivElement | null>(null);
  const composerSurfaceWidthRef = useRef<number | null>(null);
  const [composerWidthVersion, setComposerWidthVersion] = useState(0);
  const [hasCollapsedOverflow, setHasCollapsedOverflow] = useState(false);
  const [isComposerExpanded, setIsComposerExpanded] = useState(false);
  const [isComposerFocused, setIsComposerFocused] = useState(false);
  const commandListboxId = useId();
  const [dismissedCommandDraft, setDismissedCommandDraft] = useState<
    string | null
  >(null);
  const [activeCommandOptionIndex, setActiveCommandOptionIndex] = useState(0);
  const [commandAnnouncement, setCommandAnnouncement] = useState("");
  const syncDebounceMs = Math.max(
    0,
    draftSyncDebounceMs ?? DEFAULT_DRAFT_SYNC_DEBOUNCE_MS
  );
  const resolveInitialDraft = (): string => {
    if (typeof draftValue === "string") {
      return draftValue;
    }
    if (threadId && typeof window !== "undefined") {
      try {
        const saved = sessionStorage.getItem(`composer-draft-${threadId}`);
        if (saved) return saved;
      } catch {}
    }
    return "";
  };

  // Initialize with saved draft if available
  const [value, setValue] = useState(() => resolveInitialDraft());
  const valueRef = useRef(value);
  const lastCommittedDraftRef = useRef(value);
  const draftCommitTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [internalSending, setInternalSending] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [showImgGen, setShowImgGen] = useState(false);
  const [landingControlsFocused, setLandingControlsFocused] = useState(false);
  const [landingSelectorOpen, setLandingSelectorOpen] = useState(false);
  const landingControlsRef = useRef<HTMLDivElement | null>(null);
  const [landingFinePointer, setLandingFinePointer] = useState(() =>
    window.matchMedia?.("(hover: hover) and (pointer: fine)").matches ?? false
  );
  const [landingControlsHovered, setLandingControlsHovered] = useState(false);
  const landingControlsDismissTimerRef = useRef<ReturnType<
    typeof setTimeout
  > | null>(null);
  const isLandingPresentation = presentationMode === "landing";
  const isLandingControlsOpen =
    isLandingPresentation &&
    (compactMobile || !landingFinePointer || landingControlsFocused ||
      landingSelectorOpen || landingControlsHovered);
  const showComposerExpansionControl =
    !compactMobile && hasCollapsedOverflow;
  const isDesktopComposerExpanded =
    isComposerExpanded && showComposerExpansionControl;
  const effectiveSending = Boolean(isSending) || internalSending;
  const turnLocked = Boolean(isTurnInFlight);
  const transportBusy = effectiveSending || uploading;
  const draftControlsDisabled = transportBusy;
  const voiceTurnDisabled = turnLocked || transportBusy;

  const [draftAttachments, setDraftAttachments] = useState<DraftAttachment[]>([]);
  const commands = slashCommandLibrary?.manifest?.commands ?? EMPTY_SLASH_COMMANDS;
  const obsidianSlashActive =
    resolveSlashCommandIntent(value, commands)?.command.id === "obsidian";
  const hasDraftContent = Boolean(value.trim()) || draftAttachments.length > 0;
  const sendTransportDisabled = transportBusy || !hasDraftContent;

  const sendBlockedByTurnLock = turnLocked && hasDraftContent && !transportBusy;
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const showToast = (message: string) => {
    try {
      window.dispatchEvent(new CustomEvent("cfy:toast", { detail: { message, kind: "error" } }));
    } catch {}
  };
  const notifyTurnLocked = () => {
    showToast("Keep typing. Send unlocks when the current reply finishes.");
  };
  const notifyTransportBusy = () => {
    showToast("Finishing the current send…");
  };

  const clearDraftCommitTimer = () => {
    if (!draftCommitTimerRef.current) return;
    clearTimeout(draftCommitTimerRef.current);
    draftCommitTimerRef.current = null;
  };

  useLayoutEffect(() => {
    if (compactMobile) {
      if (isComposerExpanded) {
        setIsComposerExpanded(false);
      }
      if (hasCollapsedOverflow) {
        setHasCollapsedOverflow(false);
      }
    }
  }, [compactMobile, hasCollapsedOverflow, isComposerExpanded]);

  useEffect(() => {
    if (!isLandingPresentation) return;
    const media = window.matchMedia?.("(hover: hover) and (pointer: fine)");
    if (!media) return;
    const update = () => {
      setLandingFinePointer(media.matches);
      setLandingControlsHovered(false);
    };
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [isLandingPresentation]);

  useEffect(() => {
    const controls = landingControlsRef.current;
    if (!isLandingPresentation || !controls) return;
    // Observe the triggers so portaled controls retain landing disclosure.
    const update = () => {
      const open = Boolean(controls.querySelector('[aria-haspopup][aria-expanded="true"]'));
      setLandingSelectorOpen(open);
      if (!open) {
        setLandingControlsFocused(controls.contains(document.activeElement));
        // A portal can unmount under the pointer without emitting pointerleave.
        setLandingControlsHovered(controls.matches(":hover"));
      }
    };
    const observer = new MutationObserver(update);
    observer.observe(controls, { subtree: true, childList: true, attributes: true, attributeFilter: ["aria-expanded"] });
    update();
    return () => observer.disconnect();
  }, [isLandingPresentation, compactMobile]);

  useEffect(() => {
    if (isLandingPresentation) return;
    if (landingControlsDismissTimerRef.current) {
      clearTimeout(landingControlsDismissTimerRef.current);
      landingControlsDismissTimerRef.current = null;
    }
    setLandingControlsFocused(false);
    setLandingSelectorOpen(false);
    setLandingControlsHovered(false);
  }, [isLandingPresentation]);

  useEffect(() => {
    return () => {
      if (landingControlsDismissTimerRef.current) {
        clearTimeout(landingControlsDismissTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    const surface = composerSurfaceRef.current;
    if (!surface || typeof ResizeObserver === "undefined") return;

    const observer = new ResizeObserver(([entry]) => {
      const nextWidth = entry?.contentRect.width ?? surface.clientWidth;
      const previousWidth = composerSurfaceWidthRef.current;
      composerSurfaceWidthRef.current = nextWidth;
      if (
        previousWidth !== null &&
        Math.abs(previousWidth - nextWidth) > COMPOSER_OVERFLOW_TOLERANCE_PX
      ) {
        setComposerWidthVersion((version) => version + 1);
      }
    });

    observer.observe(surface);
    return () => observer.disconnect();
  }, []);

  useLayoutEffect(() => {
    if (!ref.current) return;
    const minimumRows = compactMobile
      ? MIN_COMPOSER_ROWS_MOBILE
      : MIN_COMPOSER_ROWS;
    const maximumRows = compactMobile
      ? MAX_COMPOSER_ROWS_MOBILE
      : MAX_COMPOSER_ROWS;

    if (compactMobile) {
      autosizeComposerTextarea(ref.current, minimumRows, maximumRows);
      return;
    }

    const nextHasCollapsedOverflow = hasCollapsedComposerOverflow(
      ref.current,
      minimumRows,
      maximumRows
    );
    if (nextHasCollapsedOverflow !== hasCollapsedOverflow) {
      setHasCollapsedOverflow(nextHasCollapsedOverflow);
    }

    if (isDesktopComposerExpanded) {
      if (!nextHasCollapsedOverflow) {
        setIsComposerExpanded(false);
        autosizeComposerTextarea(ref.current, minimumRows, maximumRows);
        return;
      }
      expandComposerTextarea(ref.current);
      return;
    }
    autosizeComposerTextarea(ref.current, minimumRows, maximumRows);
  }, [
    compactMobile,
    composerWidthVersion,
    hasCollapsedOverflow,
    isDesktopComposerExpanded,
    value,
  ]);

  const commitDraftNow = (nextValue = valueRef.current) => {
    if (!onDraftValueChange) return;
    clearDraftCommitTimer();
    if (lastCommittedDraftRef.current === nextValue) return;
    lastCommittedDraftRef.current = nextValue;
    onDraftValueChange(nextValue);
  };

  const scheduleDraftCommit = (nextValue = valueRef.current) => {
    if (!onDraftValueChange) return;
    clearDraftCommitTimer();
    if (lastCommittedDraftRef.current === nextValue) return;
    draftCommitTimerRef.current = setTimeout(() => {
      draftCommitTimerRef.current = null;
      if (lastCommittedDraftRef.current === nextValue) return;
      lastCommittedDraftRef.current = nextValue;
      onDraftValueChange(nextValue);
    }, syncDebounceMs);
  };

  useEffect(() => {
    valueRef.current = value;
  }, [value]);

  // Flush pending draft for previous scope before switching tabs/unmounting.
  useEffect(() => {
    return () => {
      commitDraftNow(valueRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draftScopeKey, onDraftValueChange]);

  // Re-initialize local draft when the active tab scope changes.
  useEffect(() => {
    const initial = resolveInitialDraft();
    clearDraftCommitTimer();
    valueRef.current = initial;
    lastCommittedDraftRef.current = initial;
    setValue(initial);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draftScopeKey, draftValue, threadId]);

  // Auto-save draft to sessionStorage
  useEffect(() => {
    if (onDraftValueChange) return;
    if (threadId && typeof window !== "undefined") {
      try {
        if (value.trim()) {
          sessionStorage.setItem(`composer-draft-${threadId}`, value);
        } else {
          sessionStorage.removeItem(`composer-draft-${threadId}`);
        }
      } catch {}
    }
  }, [onDraftValueChange, value, threadId]);

  // Revoke object URLs on unmount to avoid leaking blob URLs.
  useEffect(() => {
    return () => {
      clearDraftCommitTimer();
      for (const attachment of draftAttachments) {
        if (attachment.previewUrl) {
          try {
            URL.revokeObjectURL(attachment.previewUrl);
          } catch {}
        }
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return undefined;
    const onBeforeUnload = () => {
      commitDraftNow(valueRef.current);
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => {
      window.removeEventListener("beforeunload", onBeforeUnload);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onDraftValueChange]);

  const buildChatAttachmentMessage = (items: UploadedAttachment[], bodyText: string) => {
    const lines: string[] = [];

    for (const item of items) {
      const kind = item.kind;
      const id = (item.id ?? "").toString().trim();
      const src = toAbsoluteMediaUrl(item.src_url);
      const name = (item.filename ?? "").toString().trim();

      // Primary marker for backend worker; keep format stable.
      lines.push(`<!-- cfy-media:${kind}:${id || "missing-id"} -->`);
      if (src) lines.push(`<!-- cfy-media-src:${src} -->`);
      if (name) lines.push(`<!-- cfy-media-name:${name} -->`);
    }

    const body = bodyText.trim();
    if (body) lines.push(body);

    return lines.join("\n\n").trim();
  };

  const resolveProjectId = () => {
    const explicitProjectId = normalizeOptionalPositiveProjectId(projectId);
    if (explicitProjectId !== null) return explicitProjectId;

    // Fall back to storage only when the current surface has no explicit
    // project context.
    const fromStorage = inferProjectIdFromStorage();
    if (fromStorage !== null) return fromStorage;
    return inferProjectIdFromLocation(null);
  };

  function stageFiles(files: readonly File[]) {
    if (!files.length) return;
    if (draftControlsDisabled) {
      notifyTransportBusy();
      return;
    }

    setDraftAttachments((prev) => {
      const next = [...prev];
      for (const file of files) {
        // Prevent duplicate staging of the exact same file within the draft.
        const exists = next.some(
          (item) =>
            item.file.name === file.name &&
            item.file.size === file.size &&
            item.file.type === file.type
        );
        if (exists) continue;
        const isImage = file.type.startsWith("image/");
        next.push({
          id: `${Date.now()}-${Math.random().toString(16).slice(2)}`,
          file,
          kind: isImage ? "image" : "document",
          previewUrl: isImage ? URL.createObjectURL(file) : undefined,
        });
      }
      return next;
    });
  }

  function removeDraftAttachment(id: string) {
    setDraftAttachments((prev) => {
      const target = prev.find((item) => item.id === id);
      if (target?.previewUrl) {
        try {
          URL.revokeObjectURL(target.previewUrl);
        } catch {}
      }
      return prev.filter((item) => item.id !== id);
    });
  }

  async function uploadOneAttachment(
    att: DraftAttachment,
    uploadThreadId: number
  ): Promise<UploadedAttachment | null> {
    const file = att.file;
    if (!file) return null;

    const endpoint =
      att.kind === "image" ? "/api/media/upload/image" : "/api/media/upload/document";
    const form = new FormData();
    const resolvedProjectId = resolveProjectId();
    if (resolvedProjectId !== null) {
      form.append("project_id", String(resolvedProjectId));
    }
    form.append("thread_id", String(uploadThreadId));
    form.append("file", file);
    form.append("tag", "uploaded");

    try {
      const res = await api.post(endpoint, form);
      const data = (res as any)?.data ?? res;
      const src = data?.src_url;
      if (!src) {
        showToast("Upload succeeded but no media URL was returned.");
        return null;
      }
      return {
        kind: att.kind,
        id: data?.id,
        src_url: toAbsoluteMediaUrl(String(src)),
        filename: data?.filename || file.name,
      };
    } catch (err: any) {
      showToast(sanitizeUploadError(err));
      return null;
    }
  }

  function onPaste(e: React.ClipboardEvent<HTMLTextAreaElement>) {
    const files = Array.from(e.clipboardData?.files ?? []);
    if (files.length > 0) {
      stageFiles(files);
    }
  }
  useEffect(() => {
    if (prefill && prefill !== value) {
      setValue(prefill);
      valueRef.current = prefill;
      commitDraftNow(prefill);
      setTimeout(() => ref.current?.focus(), 0);
      onPrefillConsumed && onPrefillConsumed();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onPrefillConsumed, prefill, value]);
  const draftOwner = useRef(draftScopeKey);
  useLayoutEffect(() => { draftOwner.current = draftScopeKey; }, [draftScopeKey]);
  async function send() {
    if (transportBusy) return;
    if (turnLocked) {
      notifyTurnLocked();
      return;
    }

    const imageGeneration = draftAttachments.length === 0 ? resolveImageGenerationIntent(value) : null;
    if (imageGeneration) {
      try { requireImageCommandDiscovery(slashCommandLibrary, imageGeneration); }
      catch (error) { showToast((error as Error).message); return; }
    }
    if (imageGeneration && !imageGeneration.prompt) {
      setShowImgGen(true);
      return;
    }
    const { messageText, slashIntent } = buildSlashCommandSendPayload(value, commands);
    const bodyText = messageText.trim();
    const hasAttachments = draftAttachments.length > 0;
    if (question && (hasAttachments || slashIntent || imageGeneration)) {
      showToast("Use a plain question or remove the document selection.");
      return;
    }
    if (!bodyText && !hasAttachments) return;

    setInternalSending(true);
    setUploading(hasAttachments);

    try {
      let uploaded: UploadedAttachment[] = [];
      let uploadThreadId = typeof threadId === "number" ? threadId : null;

      if (hasAttachments && uploadThreadId == null) {
        uploadThreadId = ensureThreadIdForAttachments
          ? await ensureThreadIdForAttachments(bodyText)
          : null;
        if (uploadThreadId == null) {
          showToast("Attachments need an active thread before they can send.");
          return;
        }
      }

      if (hasAttachments) {
        for (const att of draftAttachments) {
          const result = await uploadOneAttachment(att, uploadThreadId as number);
          if (result) uploaded.push(result);
        }
      }

      const message = hasAttachments
        ? buildChatAttachmentMessage(uploaded, bodyText)
        : bodyText;

      if (!message) {
        showToast("No attachments could be uploaded.");
        return;
      }

      commitDraftNow(valueRef.current);
      await onSend(message, {
        threadIdOverride:
          uploadThreadId != null && uploadThreadId !== threadId
            ? uploadThreadId
            : undefined,
        ...(slashIntent ? { slashIntent } : {}),
        ...(imageGeneration ? { imageGeneration } : {}),
      });

      if (question && (draftOwner.current !== draftScopeKey || !question.current())) return;
      // Clear the draft after a successful send.
      setValue("");
      valueRef.current = "";
      commitDraftNow("");
      ref.current?.blur();
      setIsComposerFocused(false);
      setDraftAttachments((prev) => {
        for (const attachment of prev) {
          if (attachment.previewUrl) {
            try {
              URL.revokeObjectURL(attachment.previewUrl);
            } catch {}
          }
        }
        return [];
      });
      if (threadId && typeof window !== "undefined") {
        try {
          sessionStorage.removeItem(`composer-draft-${threadId}`);
        } catch {}
      }

      if (uploaded.length) {
        const imageItems = uploaded
          .filter((item) => item.kind === "image")
          .map((item) => ({
            src: item.src_url,
            prompt: item.filename,
            id: item.id,
            tag: "uploaded",
          }));
        const docItems = uploaded
          .filter((item) => item.kind === "document")
          .map((item) => {
            const filename = item.filename || "Document";
            const extMatch = filename.match(/\.([a-z0-9]+)$/i);
            const ext = extMatch ? extMatch[1].toLowerCase() : "pdf";
            return {
              id: item.id,
              name: filename.replace(/\.[^.]+$/, ""),
              ext,
              filename,
              src_url: item.src_url,
              tag: "uploaded",
            };
          });

        try {
          if (imageItems.length) {
            window.dispatchEvent(
              new CustomEvent("cfy:gallery:add", {
                detail: { items: imageItems },
              })
            );
          }
          if (docItems.length) {
            window.dispatchEvent(
              new CustomEvent("cfy:documents:add", {
                detail: { items: docItems },
              })
            );
          }
          localStorage.setItem("cfy.hasUserUpload", "true");
        } catch {}
      }
    } catch (err: any) {
      const message = err?.message || "Failed to send message.";
      showToast(message);
    } finally {
      setUploading(false);
      setInternalSending(false);
    }
  }
  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (draftControlsDisabled) {
      notifyTransportBusy();
      return;
    }
    const files = Array.from(e.dataTransfer?.files ?? []);
    if (files.length) {
      stageFiles(files);
    }
  };
  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
  };

  const clearLandingControlsDismissTimer = () => {
    if (!landingControlsDismissTimerRef.current) return;
    clearTimeout(landingControlsDismissTimerRef.current);
    landingControlsDismissTimerRef.current = null;
  };

  const showLandingControlsForPointer = (event: React.PointerEvent) => {
    if (compactMobile || !landingFinePointer || event.pointerType === "touch") return;
    clearLandingControlsDismissTimer();
    setLandingControlsHovered(true);
  };

  const scheduleLandingControlsPointerDismiss = () => {
    clearLandingControlsDismissTimer();
    landingControlsDismissTimerRef.current = setTimeout(() => {
      landingControlsDismissTimerRef.current = null;
      setLandingControlsHovered(false);
    }, 120);
  };

  const selectedProviderLabel =
    providerOptions.find((option) => option.value === activeProviderId)?.label ??
    null;
  const selectedModelLabel =
    modelOptions.find((option) => option.value === activeModelId)?.label ?? null;
  const providerLabel =
    selectedProviderLabel ?? providerOptions[0]?.label ?? "Provider";
  const modelLabel = selectedModelLabel ?? modelOptions[0]?.label ?? "Model";
  // A phone must be able to see which route is selected. The route row is only
  // meaningful when the authorized catalog actually offers a route.
  const hasRouteOptions = providerOptions.length > 0 || modelOptions.length > 0;
  const hasImageAttachments = draftAttachments.some((att) => att.kind === "image");
  const hasVisionCapableModel = modelOptions.some((option) => {
    if (option.supportsChat === false || option.modelKind === "utility") {
      return false;
    }
    return option.supportsVision === true;
  });
  const imageCapabilityMessage = hasImageAttachments
    ? hasVisionCapableModel
      ? "Image attached. Vision-capable chat models can inspect it; text-only chat models will not see it natively."
      : "Image attached, but no vision-capable chat models are available for this provider."
    : null;
  const inferenceModeLabel =
    inferenceModeOptions.find((option) => option.value === activeInferenceMode)
      ?.label ??
    "Auto";
  const handleAttemptSend = () => {
    if (turnLocked) {
      notifyTurnLocked();
      return;
    }
    void send();
  };
  const sourceLabel =
    sourceOptions.find((option) => option.value === sourceMode)?.label ??
    (sourceMode === "personal_knowledge" ? "Personal Knowledge" : "Project");
  const toInlineOptions = (
    options: readonly ComposerSelectOption[]
  ): readonly InlineCommandOption[] =>
    options.map((option) => ({
      value: option.value,
      label: option.label,
      description: option.description,
      disabled: option.disabled,
      disabledReason: option.disabled ? option.description : undefined,
    }));
  const inlineCommandOptionSets = useMemo<InlineCommandOptionSets>(
    () => ({
      ...(onProjectChange && projectOptions.length > 0
        ? { project: toInlineOptions(projectOptions) }
        : {}),
      ...(onProviderChange && providerOptions.length > 0
        ? { provider: toInlineOptions(providerOptions) }
        : {}),
      ...(onModelChange && modelOptions.length > 0
        ? { model: toInlineOptions(modelOptions) }
        : {}),
      ...(onInferenceModeChange && inferenceModeOptions.length > 0
        ? { mode: toInlineOptions(inferenceModeOptions) }
        : {}),
      ...(onSourceModeChange && sourceOptions.length > 0
        ? { retrieval: toInlineOptions(sourceOptions) }
        : {}),
    }),
    [
      inferenceModeOptions,
      modelOptions,
      onInferenceModeChange,
      onModelChange,
      onProjectChange,
      onProviderChange,
      onSourceModeChange,
      projectOptions,
      providerOptions,
      sourceOptions,
    ]
  );
  const inlineCommandResult = useMemo(
    () => parseInlineCommandDraft(value, inlineCommandOptionSets, commands),
    [commands, inlineCommandOptionSets, value]
  );
  const commandDraft = /^\/([^/\s]*)([ \t]+[^\r\n]*)?$/.exec(value);
  const commandQuery = commandDraft?.[1] ?? "";
  const hasValue = commandDraft?.[2] !== undefined;
  const exactCommand = commandDraft && resolveSlashCommand(commands, commandQuery);
  const control = inlineCommandResult.command;
  const showValues = hasValue && control &&
    (!exactCommand?.interactionModes.includes("chat_intent") ||
      !inlineCommandResult.valueQuery ||
      inlineCommandResult.state !== "unknown");
  const commandPaletteMode = showValues ? "value" : "command";
  const canShowPalette = isComposerFocused && dismissedCommandDraft !== value &&
    commandDraft !== null;
  const commandSuggestions = showValues
    ? inlineCommandResult.suggestions.filter((option) => "value" in option)
    : hasValue ? [] : filterSlashCommands(commands, commandQuery);
  const commandPaletteOpen = canShowPalette &&
    (commandSuggestions.length > 0 || Boolean(showValues));
  const discoveryStatus = canShowPalette && slashCommandLibrary?.status !== "ready"
    ? slashCommandLibrary?.status
    : undefined;

  const [navigatedOptions, setNavigatedOptions] = useState(false);
  useEffect(() => {
    setActiveCommandOptionIndex(0);
    setNavigatedOptions(false);
  }, [value, commandSuggestions.length, commands, commandPaletteMode]);

  const isSupportedControl = (command: SlashCommandDefinition) =>
    command.interactionModes.includes("composer_control") &&
    Object.prototype.hasOwnProperty.call(inlineCommandOptionSets, command.id);

  const isDisabledCommand = (command: SlashCommandDefinition) =>
    command.availability === "unavailable" ||
    (!command.interactionModes.includes("chat_intent") && !isSupportedControl(command));

  const updateDraftValue = (next: string) => {
    setValue(next);
    valueRef.current = next;
    setDismissedCommandDraft(null);
    scheduleDraftCommit(next);
  };

  const executeInlineCommandOption = (
    command: InlineCommandDefinition,
    option: InlineCommandOption
  ) => {
    if (option.disabled || draftControlsDisabled) return;
    const handlers: Partial<Record<InlineCommandName, (next: string) => void>> = {
      project: onProjectChange,
      provider: onProviderChange,
      model: onModelChange,
      mode: (next) =>
        onInferenceModeChange?.(next as ComposerInferenceMode),
      retrieval: onSourceModeChange,
    };
    const handler = handlers[command.name];
    if (!handler) return;

    handler(option.value);
    setCommandAnnouncement(`${command.label} set to ${option.label}`);
    updateDraftValue("");
    ref.current?.focus({ preventScroll: true });
  };

  const activateCommandSuggestion = (index: number) => {
    const suggestion = commandSuggestions[index];
    if (!suggestion) return;
    if ("interactionModes" in suggestion) {
      if (isDisabledCommand(suggestion)) return;
      const opensValues = isSupportedControl(suggestion);
      const next = opensValues ? `${suggestion.scaffold} ` : suggestion.scaffold;
      updateDraftValue(next);
      if (!opensValues) setDismissedCommandDraft(next);
      ref.current?.focus({ preventScroll: true });
      return;
    }
    if (control) executeInlineCommandOption(control, suggestion);
  };

  const commandOptionId = (index: number) => `${commandListboxId}-option-${index}`;

  const handleComposerKeyDown = (
    event: React.KeyboardEvent<HTMLTextAreaElement>
  ) => {
    if (event.nativeEvent.isComposing) return;
    if (commandPaletteOpen || discoveryStatus) {
      if (event.key === "Escape") {
        event.preventDefault();
        setDismissedCommandDraft(value);
        return;
      }
    }
    if (commandPaletteOpen) {
      if ((event.key === "ArrowDown" || event.key === "ArrowUp") && commandSuggestions.length > 0) {
        event.preventDefault();
        const direction = event.key === "ArrowDown" ? 1 : -1;
        const next =
          (activeCommandOptionIndex + direction + commandSuggestions.length) %
          commandSuggestions.length;
        setActiveCommandOptionIndex(next);
        setNavigatedOptions(true);
        document.getElementById(commandOptionId(next))?.scrollIntoView?.({ block: "nearest" });
        return;
      }
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        if (inlineCommandResult.state === "ambiguous" && !navigatedOptions) return;
        activateCommandSuggestion(activeCommandOptionIndex);
        return;
      }
    }

    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      handleAttemptSend();
    }
  };

  const toggleComposerExpansion = () => {
    if (compactMobile) return;
    setIsComposerExpanded((expanded) => !expanded);
    ref.current?.focus({ preventScroll: true });
  };

  const renderComposerTextarea = () => (
    <div
      ref={composerSurfaceRef}
      data-testid="composer-textarea-surface"
      data-expanded={isDesktopComposerExpanded ? "true" : "false"}
      className="relative min-w-0 flex-1"
    >
      <Textarea
        data-testid="composer-textarea"
        ref={ref}
        rows={compactMobile ? MIN_COMPOSER_ROWS_MOBILE : MIN_COMPOSER_ROWS}
        value={value}
        onChange={(event) => {
          updateDraftValue(event.target.value);
        }}
        onFocus={() => setIsComposerFocused(true)}
        onBlur={() => {
          setIsComposerFocused(false);
          commitDraftNow(valueRef.current);
        }}
        placeholder="Write a message…"
        onPaste={onPaste}
        onKeyDown={handleComposerKeyDown}
        aria-controls={
          commandPaletteOpen ? commandListboxId : undefined
        }
        aria-expanded={commandPaletteOpen}
        aria-autocomplete="list"
        aria-haspopup="listbox"
        aria-activedescendant={
          commandPaletteOpen && commandSuggestions.length > 0
            ? commandOptionId(activeCommandOptionIndex)
            : undefined
        }
        className="min-w-0 h-full w-full resize-none border-0 bg-transparent text-base leading-relaxed focus-visible:ring-0 focus-visible:outline-none shadow-none placeholder:text-white/20"
        style={{
          "--composer-expanded-max-h": COMPOSER_EXPANDED_MAX_HEIGHT,
          "--composer-text-right-pad": showComposerExpansionControl
            ? COMPOSER_EXPAND_CONTROL_TEXT_INSET
            : COMPOSER_TEXTAREA_PAD_X,
          boxSizing: "border-box",
          color: "var(--text)",
          overflow: "hidden",
          padding: `${COMPOSER_TEXTAREA_PAD_Y} var(--composer-text-right-pad) ${COMPOSER_TEXTAREA_PAD_Y} ${COMPOSER_TEXTAREA_PAD_X}`,
          ...(compactMobile
            ? { fontSize: "var(--guardian-composer-mobile-input-size)" }
            : {}),
        } as React.CSSProperties}
      />
      {showComposerExpansionControl ? (
        <Button
          type="button"
          data-testid="composer-expand-toggle"
          aria-label={
            isDesktopComposerExpanded ? "Collapse composer" : "Expand composer"
          }
          aria-expanded={isDesktopComposerExpanded}
          title={
            isDesktopComposerExpanded ? "Collapse composer" : "Expand composer"
          }
          variant="ghost"
          size="icon"
          onMouseDown={(event) => event.preventDefault()}
          onClick={toggleComposerExpansion}
          className="absolute z-10 h-6 w-6 rounded-[var(--radius-micro)] p-0 opacity-70 hover:opacity-100"
          style={{
            right: COMPOSER_TEXTAREA_PAD_X,
            top: COMPOSER_TEXTAREA_PAD_Y,
            color: "var(--muted)",
          }}
        >
          {isDesktopComposerExpanded ? (
            <Minimize2 className="h-3 w-3" aria-hidden="true" />
          ) : (
            <Maximize2 className="h-3 w-3" aria-hidden="true" />
          )}
        </Button>
      ) : null}
    </div>
  );

  const renderComposerActionMenu = ({
    showModelMenu = compactMobile,
  }: { showModelMenu?: boolean } = {}) => (
    <ComposerActionMenu
      disabled={draftControlsDisabled}
      depthMode={depthMode}
      depthOptions={depthOptions}
      onAttach={() => {
        if (draftControlsDisabled) {
          notifyTransportBusy();
          return;
        }
        fileInputRef.current?.click();
      }}
      onGenerateImage={() => {
        if (turnLocked) {
          notifyTurnLocked();
          return;
        }
        if (draftControlsDisabled) {
          notifyTransportBusy();
          return;
        }
        setShowImgGen(true);
      }}
      onDepthChange={(nextDepth) => {
        onDepthModeChange?.(nextDepth);
      }}
      onVoiceTurn={onVoiceTurn}
      voiceTurnDisabled={voiceTurnDisabled}
      voiceTurnLabel={voiceTurnLabel}
      showModelMenu={showModelMenu}
      modelId={mobileModelId}
      modelLabel={mobileModelLabel}
      modelOptions={mobileModelOptions}
      onModelChange={(nextId) => onMobileModelChange?.(nextId)}
    />
  );

  const renderSendButton = () => (
    <Button
      type="button"
      onClick={handleAttemptSend}
      disabled={sendTransportDisabled}
      aria-label="Send"
      aria-disabled={sendTransportDisabled || sendBlockedByTurnLock}
      tabIndex={sendTransportDisabled ? -1 : 0}
      title={
        sendBlockedByTurnLock
          ? "Finish the current reply before sending."
          : undefined
      }
      size="icon"
      className={cn(
        "h-8 w-8 min-w-0 rounded-full p-0 transition-opacity",
        sendTransportDisabled
          ? "cursor-not-allowed opacity-50"
          : sendBlockedByTurnLock
            ? "opacity-75"
            : ""
      )}
      style={{
        background: "color-mix(in oklab, var(--accent-strong) 82%, white 18%)",
        color: "var(--text-on-accent, var(--panel-bg))",
        boxShadow: "none",
      }}
    >
      <Send className="h-3.5 w-3.5 shrink-0" />
    </Button>
  );

  const effortControl = activeInferenceMode === "think" && thinkingEffortLevels?.length ? (
    <SolarEffortControl
      levels={thinkingEffortLevels}
      value={thinkingEffort}
      onChange={onThinkingEffortChange}
      disabled={draftControlsDisabled}
      compact={compactMobile}
      variant={isLandingPresentation && !compactMobile ? "chip" : "bare"}
    />
  ) : null;

  const renderLandingInferenceControls = () => (
    <div
      ref={landingControlsRef}
      data-testid="composer-landing-hover-zone"
      className={cn("relative min-w-0", compactMobile ? "w-full" : "flex-1")}
      style={{ minWidth: 0, height: compactMobile ? 44 : 32 }}
      onPointerEnter={showLandingControlsForPointer}
      onPointerLeave={scheduleLandingControlsPointerDismiss}
      onFocusCapture={() => setLandingControlsFocused(true)}
      onBlurCapture={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
          setLandingControlsFocused(false);
        }
      }}
    >
      <div
        data-testid="composer-landing-inference-controls"
        data-revealed={isLandingControlsOpen ? "true" : "false"}
        style={{ inset: 0, minWidth: 0 }}
        className={cn(
          "absolute flex items-center gap-[12px] [&>[data-ddm-root]]:min-w-[0px] [&>[data-ddm-root]]:flex transition-[transform,opacity] duration-150 ease-out motion-reduce:transition-none motion-reduce:!transform-none",
          compactMobile ? "justify-center" : "justify-start",
          isLandingControlsOpen
            ? "[transform:translateY(0px)] opacity-100 pointer-events-auto"
            : "[transform:translateY(8px)] opacity-0 pointer-events-none"
        )}
      >
        <ComposerSelectMenu
          ariaLabel="Select provider"
          menuLabel="Provider"
          valueLabel={providerLabel}
          options={providerOptions}
          selectedValue={activeProviderId}
          openSignal={providerOpenSignal}
          isPhoneShell={compactMobile}
          triggerVariant={compactMobile ? "bare" : "chip"}
          disabled={draftControlsDisabled || providerOptions.length === 0}
          onSelect={onProviderChange ?? (() => {})}
        />
        <ComposerSelectMenu
          ariaLabel="Select model"
          menuLabel="Model"
          valueLabel={modelLabel}
          options={modelOptions}
          selectedValue={activeModelId}
          isPhoneShell={compactMobile}
          triggerVariant={compactMobile ? "bare" : "chip"}
          disabled={draftControlsDisabled || modelOptions.length === 0}
          onSelect={onModelChange ?? (() => {})}
        />
        {effortControl}
        <ComposerSelectMenu
          ariaLabel="Select inference mode"
          menuLabel="Mode"
          valueLabel={inferenceModeLabel}
          options={inferenceModeOptions}
          selectedValue={activeInferenceMode}
          isPhoneShell={compactMobile}
          triggerVariant={compactMobile ? "bare" : "chip"}
          disabled={
            draftControlsDisabled || inferenceModeOptions.length === 0
          }
          onSelect={(nextMode) =>
            onInferenceModeChange?.(nextMode as ComposerInferenceMode)
          }
        />
      </div>
    </div>
  );

  const renderLandingControlRow = () => (
    <>
      {compactMobile ? renderLandingInferenceControls() : null}
      <div
        data-testid="composer-landing-control-row"
        className={cn(
          CHAT_COMPOSER_CONTROLS_BOTTOM_GAP_CLASS,
          compactMobile
            ? "flex w-full min-w-0 items-center gap-[var(--guardian-composer-compact-gap)] px-[var(--composer-text-pad-x,14px)]"
            : "flex w-full min-w-0 items-center gap-3 px-[var(--composer-text-pad-x,14px)]"
        )}
        style={compactMobile ? undefined : { transform: "translateX(-2px)" }}
      >
        {compactMobile ? (
          <>
            {renderComposerActionMenu({ showModelMenu: false })}
            {renderComposerTextarea()}
          </>
        ) : (
          <div
            data-testid="composer-landing-control-cluster"
            className="flex min-w-0 flex-1 items-center gap-3"
          >
            {renderComposerActionMenu({ showModelMenu: false })}
            {renderLandingInferenceControls()}
          </div>
        )}
        <div
          data-testid="composer-send-slot"
          className={cn(
            "flex shrink-0 items-center justify-center justify-self-end",
            compactMobile
              ? "mr-[var(--composer-text-pad-x,14px)]"
              : CHAT_COMPOSER_SEND_SLOT_BALANCE_CLASS
          )}
          style={compactMobile ? undefined : { marginRight: "4px" }}
        >
          {renderSendButton()}
        </div>
      </div>
      <div aria-hidden="true" className="h-2 w-full shrink-0" />
    </>
  );

  /**
   * Phone route disclosure.
   *
   * The compact mobile conversation surface is the one composer posture that
   * showed no provider or model at all, so a phone user could not see which
   * route was selected and could not switch provider mid-thread. Every other
   * posture (desktop conversation, desktop landing, mobile landing) already
   * renders these two controls. This renders the same pair for the mobile
   * conversation surface, using the phone-shell bare trigger variant.
   */
  const renderMobileRouteRow = () => {
    if (!hasRouteOptions) return null;
    return (
      <div
        data-testid="composer-mobile-route-row"
        className={cn(
          "flex w-full min-w-0 items-center gap-[var(--guardian-composer-compact-gap)] px-[var(--composer-text-pad-x,14px)]",
          effortControl && "[&>[data-ddm-root]]:flex [&>[data-ddm-root]]:min-w-0"
        )}
      >
        <ComposerSelectMenu
          ariaLabel="Select provider"
          menuLabel="Provider"
          valueLabel={providerLabel}
          options={providerOptions}
          selectedValue={activeProviderId}
          openSignal={providerOpenSignal}
          isPhoneShell={compactMobile}
          triggerVariant="bare"
          disabled={draftControlsDisabled || providerOptions.length === 0}
          onSelect={onProviderChange ?? (() => {})}
        />
        <ComposerSelectMenu
          ariaLabel="Select model"
          menuLabel="Model"
          valueLabel={modelLabel}
          options={modelOptions}
          selectedValue={activeModelId}
          isPhoneShell={compactMobile}
          triggerVariant="bare"
          disabled={draftControlsDisabled || modelOptions.length === 0}
          onSelect={onModelChange ?? (() => {})}
        />
        {effortControl}
        {thinkingEffortLevels?.length ? (
          <ComposerSelectMenu ariaLabel="Select inference mode" menuLabel="Mode"
            valueLabel={inferenceModeLabel} selectedValue={activeInferenceMode}
            options={inferenceModeOptions} isPhoneShell triggerVariant="bare"
            disabled={draftControlsDisabled}
            onSelect={(mode) => onInferenceModeChange?.(mode as ComposerInferenceMode)} />
        ) : null}
      </div>
    );
  };

  return (
    <>
      {/* Status announcement */}
      <div className="sr-only" aria-live="polite" role="status">
        {commandAnnouncement}
      </div>

      {/* Composer surface */}
      <div
        data-composer-root
        data-mobile-compact={compactMobile ? "true" : "false"}
        data-composer-expanded={isDesktopComposerExpanded ? "true" : "false"}
        data-presentation-mode={presentationMode}
        className={cn(
          "flex w-full flex-col",
          compactMobile
            ? "flex-none py-[var(--guardian-composer-compact-gap)]"
            : "flex-1 py-[var(--composer-pad-y,12px)]"
        )}
        onDrop={handleDrop}
        onDragOver={handleDragOver}
      >
        <div
          data-testid="composer-content-plane"
          className={cn(
            "flex min-h-0 flex-1 flex-col justify-end px-[var(--composer-pad-x,12px)]",
            compactMobile
              ? "gap-[var(--guardian-composer-compact-gap)]"
              : "gap-2"
          )}
        >
          {question && (
            <section
              aria-label="Selected for this question"
              className="flex min-w-0 items-center gap-3 rounded-xl border border-[var(--panel-border)] px-3 py-2 text-sm"
            >
              <div className="min-w-0 flex-1">
                <div
                  className="truncate font-semibold"
                  title={question.title + " · " + question.projectName}
                >
                  {question.title} · {question.projectName}
                </div>
                <p className="text-xs">
                  Selected for this question. Guardian may use relevant excerpts and other allowed
                  context.
                </p>
              </div>
              <button
                type="button"
                className="min-h-10 px-2 underline focus-visible:outline-2"
                disabled={transportBusy}
                onClick={question.clear}
                aria-label="Remove selected document"
              >
                Remove
              </button>
            </section>
          )}
          {commandPaletteOpen ? (
            <div
              data-testid="composer-command-palette"
              data-command-mode={commandPaletteMode}
              className="min-w-0 overflow-hidden rounded-[var(--radius-micro)] border bg-[var(--panel-bg)]"
              style={{ borderColor: "var(--panel-border)" }}
            >
              <div
                className="border-b px-[var(--card-pad)] py-[var(--guardian-composer-compact-gap)] text-xs font-medium"
                style={{
                  borderColor: "var(--panel-border)",
                  color: "var(--muted)",
                }}
              >
                {commandPaletteMode === "command"
                  ? "Composer commands"
                  : `${control?.token} values`}
              </div>
              <div
                id={commandListboxId}
                role="listbox"
                aria-label={
                  commandPaletteMode === "command"
                    ? "Composer commands"
                    : `${control?.label} values`
                }
                className="min-h-0 overflow-y-auto overscroll-contain p-[var(--guardian-composer-compact-gap)]"
                style={{
                  maxHeight:
                    "min(var(--guardian-composer-command-palette-max-height, calc(var(--radius-tile) * 10)), 50dvh)",
                }}
              >
                {commandSuggestions.map((suggestion, index) => {
                  const isCommand = "interactionModes" in suggestion;
                  const disabled = isCommand
                    ? isDisabledCommand(suggestion)
                    : draftControlsDisabled || suggestion.disabled;
                  const optionId = commandOptionId(index);
                  return (
                    <button
                      key={
                        isCommand
                          ? suggestion.id
                          : `${control?.name}-${suggestion.value}`
                      }
                      id={optionId}
                      type="button"
                      role="option"
                      aria-selected={index === activeCommandOptionIndex}
                      aria-disabled={disabled || undefined}
                      disabled={disabled}
                      className="flex w-full min-w-0 items-start gap-[var(--guardian-composer-compact-gap)] rounded-[var(--radius-micro)] px-[var(--card-pad)] py-[var(--guardian-composer-compact-gap)] text-left disabled:opacity-50"
                      style={{
                        color: "var(--text)",
                        background:
                          index === activeCommandOptionIndex
                            ? "var(--chip-bg)"
                            : "transparent",
                      }}
                      onMouseDown={(event) => event.preventDefault()}
                      onMouseEnter={() => setActiveCommandOptionIndex(index)}
                      onClick={() => activateCommandSuggestion(index)}
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium">
                          {isCommand
                            ? suggestion.token
                            : suggestion.label}
                        </span>
                        {suggestion.description ? (
                          <span
                            className="block truncate text-xs"
                            style={{ color: "var(--muted)" }}
                          >
                            {suggestion.description}
                          </span>
                        ) : null}
                      </span>
                    </button>
                  );
                })}
              </div>
              {commandSuggestions.length === 0 ? (
                <div className="px-[var(--card-pad)] pb-2 text-xs text-[var(--muted)]">
                  No matching values.
                </div>
              ) : null}
            </div>
          ) : null}
          {discoveryStatus ? (
            <p role="status" className="text-xs text-[var(--muted)]">
              {discoveryStatus === "loading"
                ? "Loading slash commands…"
                : "Slash commands are unavailable. You can still send messages."}
            </p>
          ) : null}
          {!compactMobile ? renderComposerTextarea() : null}

          {draftAttachments.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {draftAttachments.map((att) => (
                <div
                  key={att.id}
                  className="relative overflow-hidden rounded-[var(--tile-radius)] border border-black/10 dark:border-white/10 bg-black/5 dark:bg-white/5"
                  style={{ width: 88, height: 68 }}
                  title={att.file.name}
                >
                  {att.kind === "image" ? (
                    <img
                      src={att.previewUrl}
                      alt={att.file.name}
                      className="h-full w-full object-cover"
                      loading="lazy"
                    />
                  ) : (
                    <div className="h-full w-full flex items-center justify-center">
                      <FileText className="h-5 w-5 opacity-70" />
                    </div>
                  )}
                  <button
                    type="button"
                    aria-label="Remove attachment"
                    onClick={() => removeDraftAttachment(att.id)}
                    className="absolute right-1 top-1 grid h-5 w-5 place-items-center rounded-full bg-black/50 text-white"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          )}

          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPTED_ATTACHMENTS}
            multiple
            style={{ position: "fixed", left: "-9999px", width: "1px", height: "1px", opacity: 0 }}
            onChange={(e) => {
              const files = Array.from(e.currentTarget.files ?? []);
              e.currentTarget.value = "";
              stageFiles(files);
            }}
          />

          {isLandingPresentation ? (
            renderLandingControlRow()
          ) : compactMobile ? (
            <>
              {renderMobileRouteRow()}
              <div
                data-testid="composer-control-row"
                className={cn(
                  CHAT_COMPOSER_CONTROLS_BOTTOM_GAP_CLASS,
                  "flex w-full min-w-0 items-center gap-[var(--guardian-composer-compact-gap)] px-[var(--composer-text-pad-x,14px)]"
                )}
              >
                <div
                  data-testid="composer-controls-strip"
                  className="flex shrink-0 items-center"
                >
                  {renderComposerActionMenu({ showModelMenu: false })}
                </div>
                {renderComposerTextarea()}
                <div
                  data-testid="composer-send-slot"
                  className={cn(
                    "flex shrink-0 items-center justify-center justify-self-end",
                    "mr-[var(--composer-text-pad-x,14px)]",
                    CHAT_COMPOSER_SEND_SLOT_BALANCE_CLASS
                  )}
                >
                  {renderSendButton()}
                </div>
              </div>
            </>
          ) : (
            <div
              data-testid="composer-control-row"
              className={cn(
                CHAT_COMPOSER_CONTROLS_BOTTOM_GAP_CLASS,
                CHAT_COMPOSER_SEND_EDGE_INSET_CLASS,
                "grid w-full min-w-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-[var(--composer-text-pad-x,14px)]"
              )}
            >
              <div
                data-testid="composer-controls-strip"
                className="flex min-w-0 flex-1 flex-nowrap items-center gap-3 overflow-x-auto"
              >
                {renderComposerActionMenu()}
                {obsidianSlashActive ? (
                  <div
                    data-testid="composer-obsidian-action"
                    className="inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded-none border-0 bg-transparent px-1 text-[11px]"
                    style={{ color: "var(--text)" }}
                    title="Request Obsidian context for this turn"
                  >
                    <BookOpen className="h-3.5 w-3.5" />
                    <span>Obsidian</span>
                  </div>
                ) : null}
                {sourceOptions.length > 0 ? (
                  <ComposerSelectMenu
                    ariaLabel="Select retrieval source"
                    menuLabel="Source"
                    valueLabel={sourceLabel}
                    options={sourceOptions}
                    selectedValue={sourceMode}
                    disabled={draftControlsDisabled}
                    onSelect={(value) => onSourceModeChange?.(value)}
                  />
                ) : null}
                <ComposerSelectMenu
                  ariaLabel="Select provider"
                  menuLabel="Provider"
                  valueLabel={providerLabel}
                  options={providerOptions}
                  selectedValue={activeProviderId}
                  openSignal={providerOpenSignal}
                  disabled={
                    draftControlsDisabled || providerOptions.length === 0
                  }
                  onSelect={onProviderChange ?? (() => {})}
                />
                <ComposerSelectMenu
                  ariaLabel="Select model"
                  menuLabel="Model"
                  valueLabel={modelLabel}
                  options={modelOptions}
                  selectedValue={activeModelId}
                  disabled={draftControlsDisabled || modelOptions.length === 0}
                  onSelect={onModelChange ?? (() => {})}
                />
                {effortControl}
                <ComposerSelectMenu
                  ariaLabel="Select inference mode"
                  menuLabel="Mode"
                  valueLabel={inferenceModeLabel}
                  options={inferenceModeOptions}
                  selectedValue={activeInferenceMode}
                  disabled={
                    draftControlsDisabled ||
                    inferenceModeOptions.length === 0
                  }
                  onSelect={(nextMode) =>
                    onInferenceModeChange?.(
                      nextMode as ComposerInferenceMode
                    )
                  }
                />
              </div>

              <div
                data-testid="composer-send-slot"
                className={cn(
                  "flex shrink-0 items-center justify-center",
                  "justify-self-end",
                  CHAT_COMPOSER_SEND_SLOT_BALANCE_CLASS
                )}
              >
                {renderSendButton()}
              </div>
            </div>
          )}
          {imageCapabilityMessage ? (
            <div className="pb-[6px] text-[11px] leading-snug" style={{ color: "var(--muted)" }}>
              {imageCapabilityMessage}
            </div>
          ) : null}
        </div>
      </div>

      <ImageGenModal
        open={showImgGen}
        onOpenChange={setShowImgGen}
        projectId={resolveProjectId()}
        threadId={threadId ?? null}
        initialPrompt={resolveImageGenerationIntent(value)?.prompt ?? value}
        initialModelAlias={resolveImageGenerationIntent(value)?.modelAlias}
        onGenerate={async (intent) => {
          requireImageCommandDiscovery(slashCommandLibrary, intent);
          if (turnLocked || transportBusy) throw new Error("Wait for the current turn to finish before generating an image.");
          await onSend(intent.prompt, { imageGeneration: intent });
          updateDraftValue("");
          commitDraftNow("");
        }}
      />
    </>
  );
}

export default Composer;
