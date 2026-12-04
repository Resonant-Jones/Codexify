import api from "@/lib/api";

export const PERSONA_PROFILE_API_VERSION = "codexify.persona/v1" as const;

export const PERSONA_PROFILE_API_V2 = "codexify.persona/v2" as const;

export type PersonaProfileIdentity = {
  name: string;
  description?: string | null;
};

export type PersonaProfilePrompt = {
  systemPrompt: string;
  styleNotes?: string | null;
  directives?: string | null;
};

export type ExplicitProfileModel = {
  intent?: "EXPLICIT";
  provider: string;
  model: string;
  temperature: number;
  topK?: number | null;
  topP?: number | null;
  maxTokens?: number | null;
};

export type PersonaProfileModel = ExplicitProfileModel | {
  intent: "INHERIT";
  provider?: never;
  model?: never;
  temperature?: never;
  topK?: never;
  topP?: never;
  maxTokens?: never;
};

export type PersonaProfileVoice = {
  enabled: boolean;
  provider: string;
  voicePreset: string;
  speed: number;
  wakeWord: string;
  interruptible: boolean;
};

export type PersonaProfileCapabilityPermissions = {
  web: boolean;
  email: boolean;
  calendar: boolean;
  cli: boolean;
  filesystem: boolean;
};

export type PersonaProfileCapabilities = {
  pinnedTools: string[];
  allowedTools: string[];
  skills: string[];
  permissions: PersonaProfileCapabilityPermissions;
};

export type PersonaProfileRetrieval = {
  enabled: boolean;
  mode: string;
  topK: number;
  rerank: boolean;
};

export type PersonaProfileManifestWrite = {
  apiVersion: typeof PERSONA_PROFILE_API_VERSION | typeof PERSONA_PROFILE_API_V2;
  profileIdentity: string;
  identity: PersonaProfileIdentity;
  prompt: PersonaProfilePrompt;
  model: PersonaProfileModel;
  voice?: PersonaProfileVoice | null;
  capabilities?: PersonaProfileCapabilities | null;
  retrieval?: PersonaProfileRetrieval | null;
};

export type PersonaProfileManifest = PersonaProfileManifestWrite & {
  revision: number;
};

export type PersonaStudioBackendProfile = {
  id: string;
  name: string;
  system_prompt: string;
  model_provider: string | null;
  model_id: string | null;
  temperature: number | null;
  api_version: string;
  current_revision: number;
  manifest: PersonaProfileManifest;
  created_at: string | null;
  updated_at: string | null;
};

export type PersonaStudioLegacyProfileWriteBody = {
  id?: string;
  name: string;
  system_prompt: string;
  model_provider: string;
  model_id: string;
  temperature: number;
};

export type PersonaStudioLegacyProfilePatchBody = Partial<
  Pick<
    PersonaStudioLegacyProfileWriteBody,
    "name" | "system_prompt" | "model_provider" | "model_id" | "temperature"
  >
>;

export type PersonaStudioManifestWriteBody = {
  manifest: PersonaProfileManifestWrite;
};

export type PersonaStudioProfileCreateBody =
  | PersonaStudioLegacyProfileWriteBody
  | PersonaStudioManifestWriteBody;

export type PersonaStudioProfileUpdateBody =
  | PersonaStudioLegacyProfilePatchBody
  | (PersonaStudioManifestWriteBody & { expected_revision?: number });

type PersonaStudioProfileListResponse = {
  ok?: boolean;
  profiles?: PersonaStudioBackendProfile[];
};

type PersonaStudioProfileResponse = {
  ok?: boolean;
  profile?: PersonaStudioBackendProfile | null;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function hasOwn(value: object, key: PropertyKey): boolean {
  return Object.prototype.hasOwnProperty.call(value, key);
}

function requireNonEmptyString(value: unknown, errorCode: string): string {
  if (typeof value !== "string" || value.trim() === "") {
    throw new Error(errorCode);
  }
  return value;
}

function isPositiveInteger(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value) && value > 0;
}

export function parseProfileModel(version: unknown, value: unknown, allowIncompleteDraft = false): PersonaProfileModel {
  if (version !== PERSONA_PROFILE_API_VERSION && version !== PERSONA_PROFILE_API_V2) {
    throw new Error("persona_profile_manifest_api_version_unsupported");
  }
  if (!isRecord(value)) throw new Error("persona_profile_model_invalid");
  const keys = Object.keys(value);
  if (version === PERSONA_PROFILE_API_V2 && value.intent === "INHERIT" && keys.length === 1) {
    return { intent: "INHERIT" };
  }
  const allowed = ["provider", "model", "temperature", "topK", "topP", "maxTokens"];
  if (version === PERSONA_PROFILE_API_V2) {
    if (value.intent !== "EXPLICIT") throw new Error("persona_profile_model_intent_invalid");
    allowed.push("intent");
  }
  if (keys.some(key => !allowed.includes(key)) ||
      typeof value.provider !== "string" || (!allowIncompleteDraft && !value.provider.trim()) ||
      typeof value.model !== "string" || (!allowIncompleteDraft && !value.model.trim()) ||
      typeof value.temperature !== "number" || !Number.isFinite(value.temperature) ||
      value.temperature < 0 || value.temperature > 2 ||
      (value.topK != null && !isPositiveInteger(value.topK)) ||
      (value.maxTokens != null && !isPositiveInteger(value.maxTokens)) ||
      (value.topP != null && (typeof value.topP !== "number" || !Number.isFinite(value.topP) ||
        value.topP < 0 || value.topP > 1))) {
    throw new Error("persona_profile_model_invalid");
  }
  return { ...value } as ExplicitProfileModel;
}

function validateManifestCoherence(
  profile: Record<string, unknown>
): PersonaProfileManifest {
  const profileId = requireNonEmptyString(
    profile.id,
    "persona_profile_id_invalid"
  );
  const profileApiVersion = requireNonEmptyString(
    profile.api_version,
    "persona_profile_api_version_invalid"
  );

  if (!isPositiveInteger(profile.current_revision)) {
    throw new Error("persona_profile_current_revision_invalid");
  }

  if (!isRecord(profile.manifest)) {
    throw new Error("persona_profile_manifest_missing");
  }

  const manifest = profile.manifest;
  if (!isPositiveInteger(manifest.revision)) {
    throw new Error("persona_profile_manifest_revision_invalid");
  }
  if (manifest.revision !== profile.current_revision) {
    throw new Error("persona_profile_revision_mismatch");
  }
  if (manifest.profileIdentity !== profileId) {
    throw new Error("persona_profile_identity_mismatch");
  }
  if (manifest.apiVersion !== profileApiVersion) {
    throw new Error("persona_profile_api_version_mismatch");
  }
  if (manifest.apiVersion !== PERSONA_PROFILE_API_VERSION && manifest.apiVersion !== PERSONA_PROFILE_API_V2) {
    throw new Error("persona_profile_manifest_api_version_unsupported");
  }
  if (
    !isRecord(manifest.identity) ||
    !isRecord(manifest.prompt) ||
    !isRecord(manifest.model) ||
    typeof manifest.prompt.systemPrompt !== "string" ||
    typeof manifest.identity.name !== "string"
  ) {
    throw new Error("persona_profile_manifest_invalid");
  }

  const model = parseProfileModel(manifest.apiVersion, manifest.model);
  if (model.intent === "INHERIT" &&
      [profile.model_provider, profile.model_id, profile.temperature].some(value => value != null)) {
    throw new Error("persona_profile_model_projection_mismatch");
  }
  return manifest as unknown as PersonaProfileManifest;
}

function normalizeBackendProfile(
  profile: PersonaStudioBackendProfile | null | undefined
): PersonaStudioBackendProfile {
  if (!isRecord(profile)) {
    throw new Error("persona_profile_missing");
  }

  const manifest = validateManifestCoherence(profile);
  const id = requireNonEmptyString(profile.id, "persona_profile_id_invalid");

  return {
    id: id.trim(),
    name: String(profile.name ?? "").trim(),
    system_prompt: String(profile.system_prompt ?? ""),
    model_provider: manifest.model.provider ?? null,
    model_id: manifest.model.model ?? null,
    temperature: manifest.model.temperature ?? null,
    api_version: String(profile.api_version),
    current_revision: profile.current_revision as number,
    manifest,
    created_at:
      typeof profile.created_at === "string" ? profile.created_at : null,
    updated_at:
      typeof profile.updated_at === "string" ? profile.updated_at : null,
  };
}

function copyOptionalProperty<T extends object, K extends keyof T>(
  target: Record<string, unknown>,
  source: T,
  key: K
): void {
  const value = source[key];
  if (value !== undefined) {
    target[String(key)] = value;
  }
}

function serializeManifestWrite(
  manifest: PersonaProfileManifestWrite
): PersonaProfileManifestWrite {
  const identity: PersonaProfileIdentity = {
    name: manifest.identity.name,
  };
  copyOptionalProperty(identity, manifest.identity, "description");

  const prompt: PersonaProfilePrompt = {
    systemPrompt: manifest.prompt.systemPrompt,
  };
  copyOptionalProperty(prompt, manifest.prompt, "styleNotes");
  copyOptionalProperty(prompt, manifest.prompt, "directives");

  const model = parseProfileModel(manifest.apiVersion, manifest.model);

  const payload: PersonaProfileManifestWrite = {
    apiVersion: manifest.apiVersion,
    profileIdentity: manifest.profileIdentity,
    identity,
    prompt,
    model,
  };

  if (manifest.voice !== undefined) {
    payload.voice = manifest.voice
      ? {
          enabled: manifest.voice.enabled,
          provider: manifest.voice.provider,
          voicePreset: manifest.voice.voicePreset,
          speed: manifest.voice.speed,
          wakeWord: manifest.voice.wakeWord,
          interruptible: manifest.voice.interruptible,
        }
      : null;
  }
  if (manifest.capabilities !== undefined) {
    payload.capabilities = manifest.capabilities
      ? {
          pinnedTools: [...manifest.capabilities.pinnedTools],
          allowedTools: [...manifest.capabilities.allowedTools],
          skills: [...manifest.capabilities.skills],
          permissions: {
            web: manifest.capabilities.permissions.web,
            email: manifest.capabilities.permissions.email,
            calendar: manifest.capabilities.permissions.calendar,
            cli: manifest.capabilities.permissions.cli,
            filesystem: manifest.capabilities.permissions.filesystem,
          },
        }
      : null;
  }
  if (manifest.retrieval !== undefined) {
    payload.retrieval = manifest.retrieval
      ? {
          enabled: manifest.retrieval.enabled,
          mode: manifest.retrieval.mode,
          topK: manifest.retrieval.topK,
          rerank: manifest.retrieval.rerank,
        }
      : null;
  }

  return payload;
}

const CREATE_LEGACY_KEYS = [
  "id",
  "name",
  "system_prompt",
  "model_provider",
  "model_id",
  "temperature",
] as const;

const UPDATE_LEGACY_KEYS = [
  "name",
  "system_prompt",
  "model_provider",
  "model_id",
  "temperature",
] as const;

function serializeManifestBody(
  body: Record<string, unknown>,
  legacyKeys: readonly string[]
): PersonaStudioManifestWriteBody {
  const manifest = body.manifest;
  if (!isRecord(manifest)) {
    throw new Error("persona_profile_manifest_invalid");
  }
  if (
    legacyKeys.some(
      (key) => hasOwn(body, key) && body[key] !== undefined
    )
  ) {
    throw new Error("persona_profile_manifest_legacy_mixed");
  }
  return {
    manifest: serializeManifestWrite(
      manifest as unknown as PersonaProfileManifestWrite
    ),
  };
}

function serializeCreateBody(
  body: PersonaStudioProfileCreateBody
): PersonaStudioProfileCreateBody {
  if (isRecord(body) && hasOwn(body, "manifest")) {
    return serializeManifestBody(body, CREATE_LEGACY_KEYS);
  }
  return body;
}

function serializeUpdateBody(
  body: PersonaStudioProfileUpdateBody
): PersonaStudioProfileUpdateBody {
  if (isRecord(body) && hasOwn(body, "manifest")) {
    const payload = serializeManifestBody(body, UPDATE_LEGACY_KEYS);
    const base = "expected_revision" in body ? body.expected_revision : undefined;
    if (base !== undefined || payload.manifest.apiVersion === PERSONA_PROFILE_API_V2) {
      if (!isPositiveInteger(base)) throw new Error("persona_profile_expected_revision_required");
      return { ...payload, expected_revision: base };
    }
    return payload;
  }
  return body;
}

export async function fetchPersonaProfiles(): Promise<
  PersonaStudioBackendProfile[]
> {
  const response = await api.get<PersonaStudioProfileListResponse>(
    "/api/persona-profiles"
  );
  const profiles = response.data?.profiles;
  if (!Array.isArray(profiles)) {
    throw new Error("persona_profile_list_invalid");
  }
  return profiles.map((profile) => normalizeBackendProfile(profile));
}

export async function fetchPersonaProfile(
  profileId: string
): Promise<PersonaStudioBackendProfile> {
  const response = await api.get<PersonaStudioProfileResponse>(
    `/api/persona-profiles/${encodeURIComponent(profileId)}`
  );
  return normalizeBackendProfile(response.data?.profile ?? null);
}

export async function createPersonaProfile(
  body: PersonaStudioProfileCreateBody
): Promise<PersonaStudioBackendProfile> {
  const response = await api.post<PersonaStudioProfileResponse>(
    "/api/persona-profiles",
    serializeCreateBody(body)
  );
  return normalizeBackendProfile(response.data?.profile ?? null);
}

export async function updatePersonaProfile(
  profileId: string,
  body: PersonaStudioProfileUpdateBody
): Promise<PersonaStudioBackendProfile> {
  const response = await api.patch<PersonaStudioProfileResponse>(
    `/api/persona-profiles/${encodeURIComponent(profileId)}`,
    serializeUpdateBody(body)
  );
  return normalizeBackendProfile(response.data?.profile ?? null);
}

/** Read only the resolved pin metadata needed by Settings. */
export async function fetchConversationLens(threadId: number) {
  const { data } = await api.get(`/api/chat/${threadId}/profile`);
  const profile = data?.profile;
  if (data?.ok !== true || data.thread_id !== threadId || !isRecord(profile)) {
    throw new Error("Conversation selection could not be verified.");
  }
  const selectable = data.lens_selection_available === true;
  if (profile.source === "persona_profile_revision") {
    if (!isPositiveInteger(profile.active_profile_revision)) throw new Error("Missing selected Lens revision");
    return {
      selectable,
      canonical: true,
      id: requireNonEmptyString(profile.active_profile_id, "Missing selected Lens ID"),
      revision: profile.active_profile_revision,
    };
  }
  if (!["default", "catalog", "flow_override", "catalog+flow_override"].includes(String(profile.source))) {
    throw new Error("Conversation selection could not be verified.");
  }
  return { selectable, canonical: false, id: null, revision: null };
}

export async function selectConversationLens(threadId: number, profileId: string, attemptId: string) {
  const { data } = await api.post(`/api/chat/${threadId}/lens-selection`, {
    profile_id: profileId,
    attempt_id: attemptId,
  });
  if (data?.status === "queued" || data?.status === "running") return null;
  if (data?.status !== "completed" || !data.run_id || data.profile_id !== profileId ||
      !isPositiveInteger(data.revision) || typeof data.applied !== "boolean") {
    throw new Error("Conversation selection could not be verified.");
  }
  return { applied: data.applied, revision: data.revision };
}
