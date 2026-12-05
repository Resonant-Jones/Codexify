import { useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import type { RuntimeRouteCapabilityState } from "@/contracts/supportedProfileRoutes";
import {
  fetchConversationLens,
  selectConversationLens,
  type PersonaProfileManifest,
} from "@/features/personaStudio/personaStudioApi";
import { usePersonaStudioLocalDraftState } from "@/features/personaStudio/personaStudioStore";
import { SETTINGS_DENSITY } from "../settingsDensityContract";
import { settingsRequestError } from "../api/systemPrompt";
import { DiagnosticLoadFailure } from "../hooks/useSystemPromptInspector";
import ImprintReviewPanel from "./ImprintReviewPanel";
import SystemPromptInspector from "./SystemPromptInspector";

type Props = {
  guardianName: string;
  setGuardianName: (value: string) => void;
  role: string;
  setRole: (value: string) => void;
  notes: string;
  setNotes: (value: string) => void;
  imprintRoute: RuntimeRouteCapabilityState;
  inspectorRoute: RuntimeRouteCapabilityState;
  threadId?: number;
  onOpenConversation?: () => void;
  onOpenLensEditor?: () => void;
};

const muted = { color: "var(--muted)" };
const field = {
  color: "var(--text)",
  background: "var(--panel-bg)",
  borderColor: "var(--panel-border)",
};

// getRandomValues also works on device-local HTTP origins.
function randomIdentifier() {
  return Array.from(crypto.getRandomValues(new Uint32Array(4)), (part) =>
    part.toString(16).padStart(8, "0")
  ).join("");
}

function newLensId() {
  return `lens-${randomIdentifier()}`;
}

function SecondarySection({
  title,
  description,
  route,
  children,
}: {
  title: string;
  description: string;
  route: RuntimeRouteCapabilityState;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <details
      className="border-t pt-3"
      style={{ borderColor: "var(--panel-border)" }}
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="cursor-pointer text-sm font-semibold">{title}</summary>
      {open && (
        <div className="mt-3 space-y-2">
          <p className="text-sm" style={muted}>
            {description}
          </p>
          {route !== "available" ? (
            <p role="status" className="text-sm">
              {route === "unavailable"
                ? "Unavailable on this runtime. Check the runtime route inventory."
                : "Route availability is unverified. Reload Settings to check again."}
            </p>
          ) : error ? (
            <div role="alert" className="space-y-2 text-sm">
              <p>{error}</p>
              <Button onClick={() => setError(null)}>Retry</Button>
            </div>
          ) : (
            <DiagnosticLoadFailure.Provider value={setError}>
              {children}
            </DiagnosticLoadFailure.Provider>
          )}
        </div>
      )}
    </details>
  );
}

function ConversationSelection({
  manifest,
  threadId,
  onOpenConversation,
}: Pick<Props, "threadId" | "onOpenConversation"> & {
  manifest: PersonaProfileManifest;
}) {
  const [selection, setSelection] = useState<"checking" | "unknown" | "applied" | "different">(
    "checking"
  );
  const [selectable, setSelectable] = useState(false);
  const [applying, setApplying] = useState(false);
  const [message, setMessage] = useState("");
  const attempt = useRef<string | null>(null);
  const pending = useRef(false);

  async function applyLens() {
    if (threadId === undefined || pending.current) return;
    pending.current = true;
    setApplying(true);
    setMessage("");
    // A lost response can be retried on the same run. Changing the target
    // remounts this component and starts a distinct selection attempt.
    attempt.current ??= randomIdentifier();
    try {
      const receipt = await selectConversationLens(threadId, manifest.profileIdentity, attempt.current);
      if (!receipt) {
        setMessage("Selection is in progress. Retry to check this attempt.");
        return;
      }
      const pin = await fetchConversationLens(threadId);
      const matches = pin.canonical && pin.id === manifest.profileIdentity &&
        pin.revision === manifest.revision;
      setSelection(matches ? "applied" : "different");
      if (!matches) {
        setMessage(receipt.revision !== manifest.revision
          ? "The selected revision differs from the one shown. Reload Settings to review it."
          : "The conversation selection changed. Apply again to select this Lens.");
      }
      attempt.current = null;
    } catch (reason) {
      const status = (reason as { response?: { status?: number } })?.response?.status;
      if (status && status >= 400 && status < 500) attempt.current = null;
      setSelection("unknown");
      setMessage(status === 404 ? "The Lens or conversation action is unavailable. Reload Settings." :
        settingsRequestError(reason, "Lens selection"));
    } finally {
      pending.current = false;
      setApplying(false);
    }
  }
  useEffect(() => {
    if (threadId === undefined) return;
    let active = true;
    void fetchConversationLens(threadId).then(
      (pin) => {
        if (active) {
          setSelectable(pin.selectable);
          setSelection(
            pin.canonical &&
              pin.id === manifest.profileIdentity &&
              pin.revision === manifest.revision
              ? "applied"
              : "different"
          );
        }
      },
      () => {
        if (active) setSelection("unknown");
      }
    );
    return () => {
      active = false;
    };
  }, [threadId, manifest.profileIdentity, manifest.revision]);

  const label =
    threadId === undefined
      ? "Saved. Open a conversation to check its selection."
      : selection === "applied"
        ? "Applied to the selected conversation."
        : selection === "different"
          ? "Saved but not applied to the conversation."
          : selection === "checking"
            ? "Checking the conversation’s selected revision…"
            : "Saved. Conversation selection could not be verified.";
  return (
    <div className="space-y-1 text-sm">
      <p role="status">{label}</p>
      {threadId !== undefined && selectable && selection !== "applied" && (
        <Button disabled={applying} onClick={applyLens}>
          {applying ? "Applying…" : attempt.current ? "Retry selection" : "Apply to this conversation"}
        </Button>
      )}
      {threadId !== undefined && !selectable && selection === "different" && (
        <p style={muted}>Conversation profile switching is unavailable on this runtime.</p>
      )}
      {message && <p role="status">{message}</p>}
      {onOpenConversation && (
        <Button variant="ghost" onClick={onOpenConversation}>Open conversation</Button>
      )}
      <p className="break-all" style={muted}>
        Lens ID <code>{manifest.profileIdentity}</code>
      </p>
    </div>
  );
}

function LocalPreferences(props: Props) {
  const [name, setName] = useState(props.guardianName);
  const [role, setRole] = useState(props.role);
  const [notes, setNotes] = useState(props.notes);
  const [saved, setSaved] = useState(false);
  return (
    <section className="space-y-3 border-t pt-4" style={{ borderColor: "var(--panel-border)" }}>
      <h3 className="text-sm font-semibold">On this device</h3>
      <div className="grid min-w-0 gap-3 sm:grid-cols-2" onChange={() => setSaved(false)}>
        <label className="text-sm">
          Assistant nickname
          <Input style={field} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="text-sm">
          Your occupation or role
          <Input style={field} value={role} onChange={(e) => setRole(e.target.value)} />
        </label>
      </div>
      <p className="text-xs" style={muted}>
        This browser supplies these preferences with ordinary chat requests.
      </p>
      <details onChange={() => setSaved(false)}>
        <summary className="cursor-pointer text-sm">Local Notes</summary>
        <p className="my-2 text-xs" style={muted}>
          Copy any text you want into the character prompt. Notes stay in this browser.
        </p>
        <Textarea
          aria-label="Local Notes"
          style={field}
          rows={3}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
      </details>
      <Button
        variant="ghost"
        className="border border-[var(--panel-border)]"
        onClick={() => {
          props.setGuardianName(name);
          props.setRole(role);
          props.setNotes(notes);
          setSaved(true);
        }}
      >
        Save device preferences
      </Button>
      {saved && (
        <p role="status" className="text-xs">
          Saved locally.
        </p>
      )}
    </section>
  );
}

export default function MyGuardianPanel(props: Props) {
  const studio = usePersonaStudioLocalDraftState();
  const owned = Object.values(studio.savedManifestsById);
  const [creating, setCreating] = useState(false);
  const [newId, setNewId] = useState(newLensId);
  const [newName, setNewName] = useState("");
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const manifest = creating
    ? studio.savedManifestsById[newId]
    : (studio.selectedSavedManifest ?? owned[0]);
  const id = manifest?.profileIdentity ?? newId;
  const prompt = drafts[id] ?? manifest?.prompt.systemPrompt ?? "";
  const dirty = manifest ? prompt !== manifest.prompt.systemPrompt : Boolean(newName || prompt);
  const padded = prompt.length > 0 && prompt !== prompt.trim();
  const canSave = dirty && prompt.trim().length > 0 && !padded && (manifest || newName.trim());

  async function save() {
    if (!canSave || saving) return;
    setSaving(true);
    setError(null);
    try {
      const ack = await studio.saveCharacterPrompt(id, prompt, manifest ? undefined : newName);
      if (!ack) throw new Error("The server has not acknowledged this save.");
      setDrafts((previous) => {
        const next = { ...previous };
        delete next[id];
        return next;
      });
      if (!manifest) {
        setCreating(false);
        setNewName("");
        setNewId(newLensId());
      }
    } catch (reason) {
      const status = (reason as { response?: { status?: number } })?.response?.status;
      if (status === 404 && manifest) {
        setError("This Lens could not be found for this account. Reload the catalog to check it.");
      } else if (status === 409) {
        setError("The server reported a conflict. Reload the catalog to check the saved revision.");
      } else {
        setError(settingsRequestError(reason, "Lens save"));
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="min-w-0 space-y-[var(--shell-gap)]" style={{ color: "var(--text)" }}>
      <h2 className="font-semibold" style={SETTINGS_DENSITY.sectionTitle}>
        My Guardian
      </h2>
      {studio.catalog.state === "loading" ? (
        <p role="status">Loading your Lenses…</p>
      ) : studio.catalog.state === "failed" ? (
        <div role="alert" className="space-y-2 text-sm">
          <p>{settingsRequestError(studio.catalog.error, "Persona Profiles")}</p>
          <Button onClick={studio.reloadCatalog}>Retry loading Lenses</Button>
        </div>
      ) : (
        <section className="min-w-0 space-y-3">
          <label className="block text-sm font-medium">
            Account Lens
            <select
              className="mt-1 block w-full min-w-0 rounded-md border px-3 py-2"
              style={field}
              disabled={saving}
              value={manifest?.profileIdentity ?? ""}
              onChange={(e) => {
                setCreating(!e.target.value);
                if (e.target.value) {
                  studio.setSelectedProfileId(e.target.value);
                } else if (studio.savedManifestsById[newId]) {
                  setNewId(newLensId());
                  setNewName("");
                }
                setError(null);
              }}
            >
              {owned.map((lens) => (
                <option key={lens.profileIdentity} value={lens.profileIdentity}>
                  {lens.identity.name}
                </option>
              ))}
              <option value="">Create a new Lens</option>
            </select>
          </label>
          {!manifest && (
            <label className="block text-sm">
              Lens name
              <Input
                value={newName}
                disabled={saving}
                maxLength={255}
                style={field}
                onChange={(e) => {
                  setNewName(e.target.value);
                  setError(null);
                }}
              />
            </label>
          )}
          <label className="block font-semibold" htmlFor="guardian-character">
            Character prompt
          </label>
          <p id="guardian-character-help" className="text-sm" style={muted}>
            Describe your assistant's personality, communication style, and manner of participation.
            Guardian's protective responsibilities remain in effect.
          </p>
          <p className="text-xs text-[var(--muted)]">
            {!manifest || manifest.model.intent === "INHERIT"
              ? "This Lens uses your conversation and turn model settings."
              : "This Lens requests its own model settings. You can edit them in Lens Editor."}
          </p>
          <Textarea
            id="guardian-character"
            aria-describedby="guardian-character-help"
            rows={7}
            className="w-full resize-y"
            style={field}
            value={prompt}
            disabled={saving}
            onChange={(e) => {
              setDrafts({ ...drafts, [id]: e.target.value });
              setError(null);
            }}
          />
          {padded && (
            <p role="alert" className="text-sm">
              Remove leading or trailing whitespace so the Lens can store your exact text.
            </p>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <Button
              className="border border-[var(--panel-border)]"
              style={{ color: "var(--text)", background: "var(--accent-weak)" }}
              disabled={!canSave || saving}
              onClick={save}
            >
              Save Lens
            </Button>
            {manifest && props.onOpenLensEditor && (
              <Button
                variant="ghost"
                className="border border-[var(--panel-border)]"
                disabled={saving || dirty}
                onClick={() => {
                  studio.prepareLensEditor(id);
                  props.onOpenLensEditor?.();
                }}
              >
                Open Lens Editor
              </Button>
            )}
            <span role="status" className="text-sm">
              {saving
                ? "Saving…"
                : error
                  ? "Save failed"
                  : dirty
                    ? "Unsaved changes"
                    : manifest
                      ? `Saved, revision ${manifest.revision}`
                      : "New Lens"}
            </span>
          </div>
          {error && (
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <p role="alert">{error}</p>
              <Button
                variant="ghost"
                onClick={() => {
                  setError(null);
                  studio.reloadCatalog();
                }}
              >
                Reload catalog
              </Button>
            </div>
          )}
          {manifest && !dirty && !saving && !error && (
            <ConversationSelection
              key={JSON.stringify([props.threadId, id, manifest.revision])}
              manifest={manifest}
              {...props}
            />
          )}
        </section>
      )}
      <LocalPreferences {...props} />
      <SecondarySection
        key={`imprint-${props.threadId}`}
        title="Imprint Review"
        route={props.imprintRoute}
        description="Review proposals for learned relational and presentation guidance. Accepting a proposal changes the Imprint."
      >
        <ImprintReviewPanel threadId={props.threadId} />
      </SecondarySection>
      <SecondarySection
        key={`inspector-${props.threadId}`}
        title="Advanced"
        route={props.inspectorRoute}
        description="System Prompt Inspector shows resolved preview metadata. Provider execution requires evidence from an actual turn."
      >
        <SystemPromptInspector threadId={props.threadId} />
      </SecondarySection>
    </div>
  );
}
