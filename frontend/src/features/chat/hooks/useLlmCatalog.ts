import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import api, { buildLlmCatalogPath } from "@/lib/api";
import { resolveModelDisplayLabel } from "@/lib/modelLabels";
import { logOnce } from "@/lib/logging/logOnce";
import type { ComposerInferenceMode } from "@/types/inference";

type CatalogReasoningRuntime = {
  mode: ComposerInferenceMode | null;
  instruction: string | null;
  profileReason: string | null;
};

export type LlmCatalogRuntimeIdentity = {
  id: string;
  displayName: string;
  vendor?: string;
  runtimePreset?: string;
  identitySource?: "vendor" | "runtime_preset" | "fallback";
  recognized?: boolean;
};

export type LlmCatalogModel = {
  id: string;
  canonicalId: string;
  thinkingEffortLevels?: string[];
  providerId: string;
  displayName: string;
  pickerLabel: string;
  displayLabel: string;
  alias?: string;
  namespace?: string;
  source?: string;
  profileId?: string;
  profileSource?: string;
  displayVendor?: string;
  releaseSupported?: boolean;
  contextWindow?: number;
  supportsChat?: boolean;
  supportsVision?: boolean;
  supportsTextInput?: boolean;
  modelKind?: "chat" | "vision_chat" | "utility";
  override?: {
    displayLabel?: string | null;
    pickerLabel?: string | null;
    supportsChat?: boolean | null;
    supportsVision?: boolean | null;
    supportsTextInput?: boolean | null;
    modelKind?: "chat" | "vision_chat" | "utility" | null;
    notes?: string | null;
    updatedAt?: string | null;
  };
  profileDisplayName?: string;
  profile_display_name?: string;
  modelProfileDisplayName?: string;
  model_profile_display_name?: string;
  capabilities?: {
    chat?: boolean;
    vision?: boolean;
    textInput?: boolean;
    tools?: boolean;
    streaming?: boolean;
  };
  releasePosture?: {
    status?: string;
    releaseSupported?: boolean;
    proofRequired?: boolean;
    notes?: string;
  };
  runtime?: {
    reasoning?: CatalogReasoningRuntime;
  };
};

export type LlmCatalogProvider = {
  id: string;
  displayName: string;
  enabled: boolean;
  authorized: boolean;
  available: boolean;
  disabledReason?: string;
  runtime?: LlmCatalogRuntimeIdentity;
  source?: {
    kind?: string;
    baseUrl?: string;
    host?: string;
    port?: number;
    label?: string;
    vendor?: string;
    runtimePreset?: string;
  };
  models: LlmCatalogModel[];
};

function normalizeString(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

function normalizeReasoningMode(value: unknown): ComposerInferenceMode | null {
  const normalized = normalizeString(value);
  if (normalized === "default" || normalized === "think" || normalized === "no_think") {
    return normalized;
  }
  return null;
}

function normalizeBoolean(value: unknown): boolean | undefined {
  return typeof value === "boolean" ? value : undefined;
}

function normalizeModelKind(value: unknown): "chat" | "vision_chat" | "utility" | undefined {
  const normalized = normalizeString(value);
  if (
    normalized === "chat" ||
    normalized === "vision_chat" ||
    normalized === "utility"
  ) {
    return normalized;
  }
  return undefined;
}

export function isChatSelectableModel(model: {
  supportsChat?: boolean;
  modelKind?: "chat" | "vision_chat" | "utility";
  profileId?: string;
  profileSource?: string;
  displayVendor?: string;
  releaseSupported?: boolean;
  releasePosture?: {
    releaseSupported?: boolean;
    proofRequired?: boolean;
  };
} | null | undefined): boolean {
  if (!model) return false;
  if (model.supportsChat === false) return false;
  const isWhooshdProfile = Boolean(
    model.profileId
    && (
      model.profileSource === "whooshd_model_profile"
      || model.displayVendor === "Whoosh'd"
    )
  );
  if (!isWhooshdProfile) {
    if (model.releaseSupported === false) return false;
    if (model.releasePosture?.releaseSupported === false) return false;
    if (model.releasePosture?.proofRequired === true) return false;
  }
  return model.modelKind !== "utility";
}

export function describeModelCapability(model: {
  supportsVision?: boolean;
  supportsChat?: boolean;
  modelKind?: "chat" | "vision_chat" | "utility";
} | null | undefined): string {
  if (!model || model.supportsChat === false || model.modelKind === "utility") {
    return "Utility model";
  }
  return model.supportsVision ? "Vision-capable chat" : "Text-only chat";
}

function readThinkingEffortLevels(value: unknown): string[] | undefined {
  if (!value || typeof value !== "object" || !("requires_mode" in value) ||
      value.requires_mode !== "think" || !("levels" in value) || !Array.isArray(value.levels)) return;
  const levels = value.levels;
  if (levels.length && levels.every((level) => ["low", "medium", "high", "xhigh", "max"].includes(level))) {
    return [...new Set<string>(levels)];
  }
}

function normalizeModel(
  providerId: string,
  raw: unknown
): LlmCatalogModel | null {
  if (!raw || typeof raw !== "object") return null;
  const model = raw as Record<string, unknown>;
  const canonicalId =
    normalizeString(model.canonical_id) ?? normalizeString(model.id);
  if (!canonicalId) return null;

  const profileDisplayName =
    normalizeString(model.profileDisplayName) ??
    normalizeString(model.profile_display_name) ??
    normalizeString(model.modelProfileDisplayName) ??
    normalizeString(model.model_profile_display_name) ??
    null;
  const displayLabel = resolveModelDisplayLabel({
    profileDisplayName,
    catalogDisplayName:
      normalizeString(model.display_label) ??
      normalizeString(model.displayName) ??
      normalizeString(model.label),
    modelId: canonicalId,
  });
  const pickerLabel = resolveModelDisplayLabel({
    profileDisplayName,
    catalogDisplayName:
      normalizeString(model.picker_label) ??
      normalizeString(model.pickerLabel),
    modelId: canonicalId,
  });
  const alias = normalizeString(model.alias) ?? undefined;
  const override =
    model.override && typeof model.override === "object"
      ? (model.override as Record<string, unknown>)
      : null;
  const displayName =
    displayLabel || pickerLabel || alias || canonicalId;
  const runtime = model.runtime;
  const reasoning =
    runtime && typeof runtime === "object"
      ? (runtime as Record<string, unknown>).reasoning
      : null;
  const capabilities =
    model.capabilities && typeof model.capabilities === "object"
      ? (model.capabilities as Record<string, unknown>)
      : null;
  const releasePosture =
    model.release_posture && typeof model.release_posture === "object"
      ? (model.release_posture as Record<string, unknown>)
      : null;
  const supportsChat =
    normalizeBoolean(model.supports_chat) ??
    normalizeBoolean(model.supportsChat) ??
    normalizeBoolean(capabilities?.chat) ??
    (normalizeModelKind(model.model_kind ?? model.modelKind) !== "utility");
  const supportsVision =
    normalizeBoolean(model.supports_vision) ??
    normalizeBoolean(model.supportsVision) ??
    normalizeBoolean(capabilities?.vision) ??
    false;
  const supportsTextInput =
    normalizeBoolean(model.supports_text_input) ??
    normalizeBoolean(model.supportsTextInput) ??
    normalizeBoolean(capabilities?.textInput) ??
    normalizeBoolean(capabilities?.text_input) ??
    supportsChat;
  const modelKind =
    normalizeModelKind(model.model_kind ?? model.modelKind) ??
    (supportsChat ? (supportsVision ? "vision_chat" : "chat") : "utility");
  const overrideModelKind = normalizeModelKind(
    override?.modelKind ?? override?.model_kind
  );

  return {
    id: canonicalId,
    canonicalId,
    thinkingEffortLevels: readThinkingEffortLevels(model.thinking_effort),
    providerId,
    displayName,
    pickerLabel,
    displayLabel,
    alias,
    namespace: normalizeString(model.namespace) ?? undefined,
    source: normalizeString(model.source) ?? undefined,
    profileId:
      normalizeString(model.profile_id ?? model.profileId) ?? undefined,
    profileSource:
      normalizeString(model.profile_source ?? model.profileSource) ??
      undefined,
    displayVendor:
      normalizeString(model.display_vendor ?? model.displayVendor) ??
      undefined,
    contextWindow:
      typeof model.contextWindow === "number" && Number.isFinite(model.contextWindow)
        ? model.contextWindow
        : undefined,
    supportsChat,
    supportsVision,
    supportsTextInput,
    modelKind,
    override:
      override
        ? {
            displayLabel:
              normalizeString(override.displayLabel ?? override.display_label) ??
              null,
            pickerLabel:
              normalizeString(override.pickerLabel ?? override.picker_label) ??
              null,
            supportsChat:
              normalizeBoolean(override.supportsChat ?? override.supports_chat) ??
              null,
            supportsVision:
              normalizeBoolean(override.supportsVision ?? override.supports_vision) ??
              null,
            supportsTextInput:
              normalizeBoolean(
                override.supportsTextInput ?? override.supports_text_input
              ) ?? null,
            modelKind: overrideModelKind ?? null,
            notes: normalizeString(override.notes) ?? null,
            updatedAt:
              normalizeString(override.updatedAt ?? override.updated_at) ?? null,
          }
        : undefined,
    capabilities:
      capabilities
        ? {
            chat: supportsChat,
            vision: supportsVision,
            textInput: supportsTextInput,
            tools: Boolean(capabilities.tools),
            streaming: Boolean(capabilities.streaming),
          }
        : undefined,
    releaseSupported:
      normalizeBoolean(model.release_supported ?? model.releaseSupported),
    releasePosture: releasePosture
      ? {
          status: normalizeString(releasePosture.status) ?? undefined,
          releaseSupported:
            normalizeBoolean(releasePosture.release_supported),
          proofRequired: normalizeBoolean(releasePosture.proof_required),
          notes: normalizeString(releasePosture.notes) ?? undefined,
        }
      : undefined,
    runtime:
      reasoning && typeof reasoning === "object"
        ? {
            reasoning: {
              mode: normalizeReasoningMode(
                (reasoning as Record<string, unknown>).mode
              ),
              instruction: normalizeString(
                (reasoning as Record<string, unknown>).instruction
              ),
              profileReason: normalizeString(
                (reasoning as Record<string, unknown>).profile_reason
              ),
            },
          }
        : undefined,
  };
}

function normalizeProvider(raw: unknown): LlmCatalogProvider | null {
  if (!raw || typeof raw !== "object") return null;
  const provider = raw as Record<string, unknown>;
  const id = normalizeString(provider.id);
  if (!id) return null;

  const models = Array.isArray(provider.models)
    ? provider.models
        .map((entry) => normalizeModel(id, entry))
        .filter(Boolean) as LlmCatalogModel[]
    : [];
  const runtime =
    provider.runtime && typeof provider.runtime === "object"
      ? (provider.runtime as Record<string, unknown>)
      : null;
  const runtimeId = normalizeString(runtime?.id);
  const runtimeDisplayName = normalizeString(runtime?.displayName);
  const identitySource = normalizeString(runtime?.identitySource);

  return {
    id,
    displayName: normalizeString(provider.displayName) ?? id,
    enabled: Boolean(provider.enabled),
    authorized: Boolean(provider.authorized),
    available: Boolean(provider.available),
    disabledReason: normalizeString(provider.disabled_reason) ?? undefined,
    runtime:
      runtimeId && runtimeDisplayName
        ? {
            id: runtimeId,
            displayName: runtimeDisplayName,
            vendor: normalizeString(runtime?.vendor) ?? undefined,
            runtimePreset:
              normalizeString(runtime?.runtimePreset) ?? undefined,
            identitySource:
              identitySource === "vendor" ||
              identitySource === "runtime_preset" ||
              identitySource === "fallback"
                ? identitySource
                : undefined,
            recognized: normalizeBoolean(runtime?.recognized),
          }
        : undefined,
    source:
      provider.source && typeof provider.source === "object"
        ? {
            kind:
              normalizeString((provider.source as Record<string, unknown>).kind) ??
              undefined,
            baseUrl:
              normalizeString(
                (provider.source as Record<string, unknown>).baseUrl
              ) ?? undefined,
            host:
              normalizeString((provider.source as Record<string, unknown>).host) ??
              undefined,
            port:
              typeof (provider.source as Record<string, unknown>).port === "number"
                ? Number((provider.source as Record<string, unknown>).port)
                : undefined,
            label:
              normalizeString((provider.source as Record<string, unknown>).label) ??
              undefined,
            vendor:
              normalizeString((provider.source as Record<string, unknown>).vendor) ??
              undefined,
            runtimePreset:
              normalizeString(
                (provider.source as Record<string, unknown>).runtimePreset
              ) ?? undefined,
          }
        : undefined,
    models,
  };
}

export function useLlmCatalog() {
  const [providers, setProviders] = useState<LlmCatalogProvider[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const hasFetchedRef = useRef(false);

  const loadCatalog = useCallback(
    async (options: { silent?: boolean; throwOnError?: boolean } = {}) => {
      if (!options.silent) {
        setLoading(true);
      }
      setError(null);

      const catalogPath = buildLlmCatalogPath();
      try {
        const response = await api.get<{ providers?: unknown[] }>(catalogPath);
        const nextProviders = Array.isArray(response?.data?.providers)
          ? response.data.providers
              .map((entry) => normalizeProvider(entry))
              .filter(Boolean) as LlmCatalogProvider[]
          : [];
        setProviders(nextProviders);
      } catch (fetchError) {
        logOnce("poll:guardian-llm-catalog", 10_000, () => {
          console.warn(
            `[guardian] failed to load catalog from ${catalogPath}`,
            fetchError
          );
        });
        setError("Model catalog unavailable");
        if (options.throwOnError) {
          throw fetchError;
        }
      } finally {
        if (!options.silent) {
          setLoading(false);
        }
      }
    },
    []
  );

  useEffect(() => {
    if (hasFetchedRef.current) return;
    hasFetchedRef.current = true;
    void loadCatalog();
  }, [loadCatalog]);

  const models = useMemo(
    () => providers.flatMap((provider) => provider.models),
    [providers]
  );

  const getProviderById = useCallback(
    (providerId: string | null | undefined) => {
      if (!providerId) return null;
      return providers.find((provider) => provider.id === providerId) ?? null;
    },
    [providers]
  );

  const getModelById = useCallback(
    (modelId: string | null | undefined) => {
      if (!modelId) return null;
      return models.find((model) => model.id === modelId) ?? null;
    },
    [models]
  );

  const findProviderForModel = useCallback(
    (modelId: string | null | undefined) => {
      if (!modelId) return null;
      return (
        providers.find((provider) =>
          provider.models.some(
            (model) => isChatSelectableModel(model) && model.id === modelId
          )
        ) ?? null
      );
    },
    [providers]
  );

  return {
    providers,
    models,
    loading,
    error,
    refresh: loadCatalog,
    getProviderById,
    getModelById,
    findProviderForModel,
  };
}
