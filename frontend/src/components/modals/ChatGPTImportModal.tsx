/**
 * ChatGPTImportModal – Import ChatGPT conversation export files
 *
 * Handles file selection and upload to the migration endpoint.
 * Displays loading, success, and error states.
 */

import React, { useState, useRef, useSyncExternalStore } from "react";

import { AuthSignInAction, authSignInSurface } from "@/components/auth/AuthSignInAction";
import { Button } from "@/components/ui/button";
import { useAuthState } from "@/lib/authState";
import { getRuntimeConfigSync, getRuntimeConfigVersion, subscribeRuntimeConfigState } from "@/lib/runtimeConfig";
import {
  clearAccountImportCoordinatorResult,
  getAccountImportCoordinatorSnapshot,
  hasArchivedAccountImport,
  restoreArchivedAccountImport,
  startOpenAIAccountImport,
  subscribeAccountImportCoordinator,
} from "@/features/imports/accountImportCoordinator";
import {
  createOpenAIImportSource,
  isAccountImportSourceSystem,
  listOpenAIImportSources,
  type OpenAIImportSource,
  type AccountImportSourceSystem,
  type ChatGptImportStats,
} from "@/lib/api";
import type { AccountImportBrowserFile } from "@/lib/api";

const SOURCE_OPTIONS: ReadonlyArray<{
  value: AccountImportSourceSystem;
  label: string;
  helper: string;
}> = [
  {
    value: "openai",
    label: "OpenAI (ChatGPT)",
    helper: "Choose this for a complete OpenAI ChatGPT account export.",
  },
  {
    value: "anthropic",
    label: "Anthropic (Claude)",
    helper: "Choose this for a complete Anthropic Claude account export.",
  },
];

interface ChatGPTImportModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  userName?: string;
  onImported?: (stats: MigrationStats) => void;
}

export interface MigrationStats {
  threads_imported: ChatGptImportStats["threads_imported"];
  messages_imported: ChatGptImportStats["messages_imported"];
  projects_created?: ChatGptImportStats["projects_created"];
  projects_reused?: ChatGptImportStats["projects_reused"];
  messages_filtered?: ChatGptImportStats["messages_filtered"];
  embedding_candidates: ChatGptImportStats["embedding_candidates"];
  embeddings_persisted: ChatGptImportStats["embeddings_persisted"];
  embeddings_failed: ChatGptImportStats["embeddings_failed"];
  embedding_coverage_degraded: ChatGptImportStats["embedding_coverage_degraded"];
}

const CHATGPT_EXPORT_ACCEPT =
  ".json,.dat,.zip,application/json,application/octet-stream,application/zip";

function isZipExport(file: File): boolean {
  return (
    file.name.toLowerCase().endsWith(".zip") || file.type === "application/zip"
  );
}

type BrowserFileEntry = {
  isFile: true;
  isDirectory: false;
  fullPath: string;
  file: (
    success: (file: File) => void,
    failure?: (error: DOMException) => void
  ) => void;
};

type BrowserDirectoryReader = {
  readEntries: (
    success: (entries: BrowserEntry[]) => void,
    failure?: (error: DOMException) => void
  ) => void;
};

type BrowserDirectoryEntry = {
  isFile: false;
  isDirectory: true;
  fullPath: string;
  createReader: () => BrowserDirectoryReader;
};

type BrowserEntry = BrowserFileEntry | BrowserDirectoryEntry;

function readEntryFile(entry: BrowserFileEntry): Promise<File> {
  return new Promise((resolve, reject) => entry.file(resolve, reject));
}

async function readAllDirectoryEntries(
  entry: BrowserDirectoryEntry
): Promise<BrowserEntry[]> {
  const reader = entry.createReader();
  const entries: BrowserEntry[] = [];
  while (true) {
    const page = await new Promise<BrowserEntry[]>((resolve, reject) =>
      reader.readEntries(resolve, reject)
    );
    if (page.length === 0) return entries;
    entries.push(...page);
  }
}

async function enumerateEntry(
  entry: BrowserEntry
): Promise<AccountImportBrowserFile[]> {
  if (entry.isFile) {
    const file = await readEntryFile(entry);
    return [
      {
        file,
        relativePath: entry.fullPath.replace(/^\/+/, "") || file.name,
      },
    ];
  }
  const nested = await readAllDirectoryEntries(entry);
  const batches = await Promise.all(nested.map(enumerateEntry));
  return batches.flat();
}

export async function enumerateOpenAIExportDrop(
  dataTransfer: DataTransfer
): Promise<AccountImportBrowserFile[]> {
  const transferItems = Array.from(dataTransfer.items || []);
  const entries = transferItems
    .map((item) =>
      (
        item as DataTransferItem & {
          webkitGetAsEntry?: () => BrowserEntry | null;
        }
      ).webkitGetAsEntry?.()
    )
    .filter((entry): entry is BrowserEntry => Boolean(entry));
  if (entries.length > 0) {
    const nested = await Promise.all(entries.map(enumerateEntry));
    return nested.flat();
  }
  return Array.from(dataTransfer.files || []).map((file) => ({
    file,
    relativePath:
      (file as File & { webkitRelativePath?: string }).webkitRelativePath ||
      file.name,
  }));
}

function selectedFolderFiles(files: FileList | null): AccountImportBrowserFile[] {
  return Array.from(files || []).map((file) => ({
    file,
    relativePath:
      (file as File & { webkitRelativePath?: string }).webkitRelativePath ||
      file.name,
  }));
}

function stripSelectedFolderName(
  files: AccountImportBrowserFile[]
): AccountImportBrowserFile[] {
  if (files.length === 0) return files;
  const paths = files.map(({ relativePath }) =>
    relativePath.replace(/\\/g, "/").replace(/^\/+/, "")
  );
  if (paths.some((path) => !path.includes("/"))) return files;

  const selectedFolderName = paths[0].split("/", 1)[0];
  if (
    !selectedFolderName ||
    paths.some((path) => path.split("/", 1)[0] !== selectedFolderName)
  ) {
    return files;
  }

  return files.map((item, index) => ({
    ...item,
    relativePath: paths[index].slice(selectedFolderName.length + 1),
  }));
}

const formatFileSize = (size: number) => {
  if (size >= 1024 * 1024) {
    return `${(size / (1024 * 1024)).toFixed(1)} MB`;
  }
  return `${Math.ceil(size / 1024)} KB`;
};

function formatJobDetail(detail: Record<string, unknown>): string {
  return [detail.code, detail.path, detail.message]
    .map((value) => String(value || "").trim())
    .filter(Boolean)
    .join(" — ");
}

export function ChatGPTImportModal({
  open,
  onOpenChange,
  userName = "user",
  onImported,
}: ChatGPTImportModalProps) {
  const [file, setFile] = useState<File | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);
  const [status, setStatus] = useState<
    "idle" | "uploading" | "success" | "error"
  >("idle");
  const [stats, setStats] = useState<MigrationStats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [errorDetail, setErrorDetail] = useState<string | null>(null);
  const [sourceSystem, setSourceSystem] =
    useState<AccountImportSourceSystem>("openai");
  const [sourceValidationError, setSourceValidationError] = useState<
    string | null
  >(null);
  const auth = useAuthState();
  const runtimeVersion = useSyncExternalStore(
    subscribeRuntimeConfigState,
    getRuntimeConfigVersion,
    getRuntimeConfigVersion,
  );
  const { mode, authMode } = getRuntimeConfigSync();
  const remoteWeb = mode === "web" && authMode === "remote";
  const importAuthBlocked = remoteWeb && (!auth.ready || auth.status !== "authenticated");
  const showSignIn = remoteWeb && auth.ready && auth.status === "unauthenticated";
  const [openAISources, setOpenAISources] = useState<OpenAIImportSource[]>([]);
  const [selectedOpenAISource, setSelectedOpenAISource] = useState("");
  const [newSourceLabel, setNewSourceLabel] = useState("");
  const [sourceLoadError, setSourceLoadError] = useState<string | null>(null);
  const [sourceSaveError, setSourceSaveError] = useState<string | null>(null);
  const [sourceLoading, setSourceLoading] = useState(false);
  const [sourceSaving, setSourceSaving] = useState(false);
  const [sourceReload, setSourceReload] = useState(0);
  const sourceRequest = useRef<AbortController | null>(null);
  const sourceCreation = useRef<AbortController | null>(null);
  const dropGeneration = useRef(0);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const folderRef = useRef<HTMLInputElement | null>(null);
  const accountImport = useSyncExternalStore(
    subscribeAccountImportCoordinator,
    getAccountImportCoordinatorSnapshot,
    getAccountImportCoordinatorSnapshot
  );
  const refreshedCompletedJob = useRef<string | null>(null);
  React.useEffect(() => {
    const original = accountImport.job?.status === "receiving"
      ? accountImport.job.source_system : null;
    if (original && isAccountImportSourceSystem(original)) setSourceSystem(original);
  }, [accountImport.job?.status, accountImport.job?.source_system]);
  const accountImportActive = accountImport.phase !== "idle";
  React.useEffect(() => {
    const job = accountImport.job;
    if (
      !job
      || !["completed", "completed_with_warnings"].includes(accountImport.phase)
      || refreshedCompletedJob.current === job.job_id
    ) {
      return;
    }
    refreshedCompletedJob.current = job.job_id;
    try {
      window.dispatchEvent(new CustomEvent("cfy:projects:refresh"));
      window.dispatchEvent(
        new CustomEvent("cfy:threads:refresh", { detail: { kind: "import" } })
      );
    } catch {
      /* ignore non-browser rendering */
    }
  }, [accountImport.job, accountImport.phase]);
  const accountImportTransferring = ["preflighting", "transferring"].includes(
    accountImport.phase
  );
  const accountImportInProgress = [
    "preflighting",
    "transferring",
    "accepted",
    "running",
  ].includes(accountImport.phase);

  const receiving = accountImport.job?.status === "receiving";
  const selectingOpenAISource = sourceSystem === "openai" && !receiving;
  const sourceSelected = selectingOpenAISource && !importAuthBlocked && openAISources.some(
    (source) => source.id === selectedOpenAISource
  );
  const needsOpenAISource = selectingOpenAISource && !sourceSelected;
  const exportHeadingId = React.useId();
  const exportInstructionsId = React.useId();
  const transferBusy = status === "uploading" || accountImportInProgress;
  const exportControlsDisabled = importAuthBlocked || transferBusy || needsOpenAISource || sourceSaving;
  const dropContext = useRef({ open, auth, runtimeVersion, sourceSystem, selectedOpenAISource, receiving, transferBusy });
  dropContext.current = { open, auth, runtimeVersion, sourceSystem, selectedOpenAISource, receiving, transferBusy };
  React.useEffect(() => {
    setFile(null);
    setSourceValidationError(null);
    if (fileRef.current) fileRef.current.value = "";
    if (folderRef.current) folderRef.current.value = "";
    return () => { dropGeneration.current += 1; };
  }, [open, auth, runtimeVersion, sourceSystem]);

  React.useEffect(() => {
    setOpenAISources([]);
    setSelectedOpenAISource("");
    setNewSourceLabel("");
    setSourceLoadError(null);
    setSourceSaveError(null);
    setSourceSaving(false);
    setSourceLoading(open && selectingOpenAISource && !importAuthBlocked);
    if (!open || !selectingOpenAISource || importAuthBlocked) return;
    const request = new AbortController();
    sourceRequest.current = request;
    void listOpenAIImportSources(request.signal)
      .then((sources) => {
        if (!request.signal.aborted) setOpenAISources(sources);
      })
      .catch(() => {
        if (!request.signal.aborted) setSourceLoadError("Couldn’t load your saved OpenAI import sources.");
      })
      .finally(() => {
        if (!request.signal.aborted) setSourceLoading(false);
      });
    return () => {
      request.abort();
      sourceRequest.current = null;
      sourceCreation.current?.abort();
      sourceCreation.current = null;
    };
  }, [open, selectingOpenAISource, importAuthBlocked, auth, runtimeVersion, sourceReload]);

  const handleCreateOpenAISource = async () => {
    const label = newSourceLabel.trim();
    if (importAuthBlocked || !label || !sourceRequest.current || sourceCreation.current || transferBusy || sourceLoading || sourceLoadError) return;
    const creation = new AbortController();
    sourceCreation.current = creation;
    setSourceSaving(true);
    setSourceSaveError(null);
    try {
      const created = await createOpenAIImportSource(label, creation.signal);
      if (creation.signal.aborted) return;
      setOpenAISources((sources) => [...sources.filter((source) => source.id !== created.id), created]);
      setSelectedOpenAISource(created.id);
      setNewSourceLabel("");
      setSourceValidationError(null);
    } catch {
      if (!creation.signal.aborted) setSourceSaveError("Couldn’t save the source. Refresh the list before trying again.");
    } finally {
      if (!creation.signal.aborted) {
        sourceCreation.current = null;
        setSourceSaving(false);
      }
    }
  };

  const setSelectedFile = (nextFile: File | null) => {
    if (
      (["completed", "completed_with_warnings"].includes(accountImport.phase) ||
        (accountImport.phase === "failed" && accountImport.job?.status !== "receiving"))
    ) {
      clearAccountImportCoordinatorResult();
    }
    setFile(nextFile);
    setStatus("idle");
    setError(null);
    setErrorDetail(null);
    setStats(null);
    setSourceValidationError(null);
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (importAuthBlocked) return;
    const f = e.target.files?.[0];
    if (!f) {
      return;
    }
    setSelectedFile(f);
  };

  const startFolderImport = (files: AccountImportBrowserFile[]) => {
    if (importAuthBlocked || transferBusy || sourceSaving) return;
    if (needsOpenAISource) {
      setSourceValidationError("Select or create a saved OpenAI import source before uploading.");
      return;
    }
    setFile(null);
    setStatus("idle");
    setError(null);
    setErrorDetail(null);
    setStats(null);
    setSourceValidationError(null);
    if (!isAccountImportSourceSystem(sourceSystem)) {
      setSourceValidationError(
        "Select a supported account source before submitting."
      );
      return;
    }
    const importFiles =
      sourceSystem === "anthropic" ? stripSelectedFolderName(files) : files;
    const transfer = sourceSelected
      ? startOpenAIAccountImport(importFiles, sourceSystem, selectedOpenAISource)
      : startOpenAIAccountImport(importFiles, sourceSystem);
    void transfer.catch(() => {
      // The module-level coordinator owns and exposes the durable error state.
    });
  };

  const handleFolderSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = selectedFolderFiles(e.target.files);
    if (files.length === 0) return;
    startFolderImport(files);
    e.target.value = "";
  };

  const handleFileDrop = async (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
    if (importAuthBlocked || transferBusy || sourceSaving) return;
    if (needsOpenAISource) {
      setSourceValidationError("Select or create a saved OpenAI import source before uploading.");
      return;
    }
    const startedIn = dropContext.current;
    const generation = dropGeneration.current;
    const transferItems = Array.from(e.dataTransfer.items || []);
    const hasDirectoryEntry = transferItems.some(
      (item) =>
        Boolean(
          (
            item as DataTransferItem & {
              webkitGetAsEntry?: () => BrowserEntry | null;
            }
          ).webkitGetAsEntry?.()?.isDirectory
        )
    );
    if (transferItems.length === 0) {
      const dropped = Array.from(e.dataTransfer.files || []).map((droppedFile) => ({
        file: droppedFile,
        relativePath:
          (droppedFile as File & { webkitRelativePath?: string })
            .webkitRelativePath || droppedFile.name,
      }));
      if (dropped.length === 0) return;
      if (dropped.length > 1 || isZipExport(dropped[0].file)) {
        startFolderImport(dropped);
        return;
      }
      setSelectedFile(dropped[0].file);
      return;
    }
    try {
      const dropped = await enumerateOpenAIExportDrop(e.dataTransfer);
      const current = dropContext.current;
      if (generation !== dropGeneration.current || !current.open || current.transferBusy || startedIn.auth !== current.auth ||
          startedIn.runtimeVersion !== current.runtimeVersion ||
          startedIn.sourceSystem !== current.sourceSystem ||
          startedIn.selectedOpenAISource !== current.selectedOpenAISource ||
          startedIn.receiving !== current.receiving) return;
      if (dropped.length === 0) return;
      if (
        hasDirectoryEntry ||
        dropped.length > 1 ||
        isZipExport(dropped[0].file)
      ) {
        startFolderImport(dropped);
        return;
      }
      setSelectedFile(dropped[0].file);
    } catch (dropError) {
      if (generation !== dropGeneration.current) return;
      setStatus("error");
      setError(
        dropError instanceof Error
          ? dropError.message
          : "Unable to read the dropped export folder."
      );
      setErrorDetail(null);
      return;
    }
  };

  const handleMigrate = async () => {
    if (!file) return;
    startFolderImport([{ file, relativePath: file.name }]);
    if (fileRef.current) fileRef.current.value = "";
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[1200] flex items-center justify-center px-4">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/60 backdrop-blur-sm"
        onClick={() => status !== "uploading" && onOpenChange(false)}
      />

      {/* Modal */}
      <div
        className="relative z-[1201] w-[min(540px,90vw)] max-h-[90dvh] overflow-y-auto rounded-2xl border p-6 flex flex-col gap-4 shadow-xl"
        style={{
          background: "var(--panel-bg)",
          borderColor: "var(--panel-border)",
          color: "var(--text)",
        }}
      >
        {showSignIn ? (
          <div
            className={`${authSignInSurface} grid gap-3 rounded-xl border p-4`}
            style={{ borderColor: "var(--panel-border)" }}
          >
            <div>
              <h2 className="text-lg font-semibold">Sign in to continue</h2>
              <p className="mt-1 text-sm">
                Sign in to load your saved sources and import conversation history into your account.
              </p>
            </div>
            <AuthSignInAction className="w-full">Sign in to Codexify</AuthSignInAction>
          </div>
        ) : (
          <div>
            <h2 className="text-lg font-semibold">Import Conversation History</h2>
            <p
              className="text-sm mt-1 opacity-70"
              style={{ color: "var(--muted)" }}
            >
              Bring over chats from a complete account export. Start with the
              service and account it came from.
            </p>
          </div>
        )}

        <fieldset
          aria-label="Account import source"
          className="rounded-xl border p-3 text-sm"
          style={{
            borderColor: "var(--panel-border)",
            background: "color-mix(in oklab, var(--panel-sheet) 92%, transparent)",
          }}
        >
          <legend className="px-1 text-sm font-semibold">
            1. Choose the source
          </legend>
          <div className="mt-2 grid gap-2" role="radiogroup">
            {SOURCE_OPTIONS.map((option) => {
              const checked = sourceSystem === option.value;
              return (
                <label
                  key={option.value}
                  className="flex items-start gap-3 rounded-lg border p-2 cursor-pointer"
                  style={{
                    borderColor: checked
                      ? "rgba(34, 197, 94, 0.6)"
                      : "var(--panel-border)",
                    background: checked
                      ? "rgba(34, 197, 94, 0.08)"
                      : "transparent",
                  }}
                >
                  <input
                    type="radio"
                    name="account-import-source"
                    value={option.value}
                    checked={checked}
                    disabled={
                      status === "uploading" || accountImportInProgress || accountImport.job?.status === "receiving"
                    }
                    onChange={() => {
                      setSourceSystem(option.value);
                      setSourceValidationError(null);
                    }}
                    className="mt-1"
                    data-testid={`account-import-source-${option.value}`}
                  />
                  <span className="flex flex-col">
                    <span className="font-medium">{option.label}</span>
                    <span className="text-xs opacity-70">
                      {option.helper}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
          {importAuthBlocked && !showSignIn && (
            <p role="status" className="mt-3">Checking your session…</p>
          )}
          {selectingOpenAISource && !importAuthBlocked && (
            <div className="mt-3 grid gap-3 rounded-lg border p-3" style={{ borderColor: "var(--panel-border)" }}>
              <div>
                <p className="font-semibold">Saved source required</p>
                <p className="mt-1 text-xs" style={{ color: "var(--muted)" }}>
                  Select a saved OpenAI source or name and save a new one before adding your export.
                </p>
              </div>
              <label className="grid gap-1">
                <span className="text-xs font-medium">Saved OpenAI import source</span>
                <select
                  className="rounded-md border bg-transparent p-2"
                  value={selectedOpenAISource}
                  onChange={(event) => {
                    setSelectedOpenAISource(event.target.value);
                    setSourceValidationError(null);
                  }}
                  disabled={transferBusy || sourceLoading || sourceSaving || Boolean(sourceLoadError)}
                >
                  <option value="">{sourceLoading ? "Loading sources…" : "Select a saved source"}</option>
                  {openAISources.map((source) => (
                    <option key={source.id} value={source.id}>{source.label}</option>
                  ))}
                </select>
              </label>
              <p className="text-xs opacity-70">
                Reuse the same source for later exports from this account.
                Use a different source for each account. The name is only a label.
              </p>
              {!sourceLoadError && (
                <div className="flex flex-wrap items-end gap-2">
                  <label className="grid min-w-0 flex-1 gap-1">
                    <span className="text-xs">New source name</span>
                    <input
                      className="rounded-md border bg-transparent p-2"
                      value={newSourceLabel}
                      placeholder="e.g. Business Account"
                      maxLength={120}
                      onChange={(event) => setNewSourceLabel(event.target.value)}
                      disabled={transferBusy || sourceLoading || sourceSaving || Boolean(sourceSaveError)}
                    />
                  </label>
                  <Button
                    type="button"
                    variant="ghost" className="border"
                    size="sm"
                    disabled={!newSourceLabel.trim() || transferBusy || sourceLoading || sourceSaving || Boolean(sourceSaveError)}
                    onClick={() => void handleCreateOpenAISource()}
                  >
                    Save source
                  </Button>
                </div>
              )}
              {(sourceLoadError || sourceSaveError) && (
                <div className="flex items-center gap-2">
                  <span role="alert">{sourceLoadError || sourceSaveError}</span>
                  <Button type="button" variant="ghost" className="border" size="sm" onClick={() => setSourceReload((value) => value + 1)}>
                    Refresh sources
                  </Button>
                </div>
              )}
            </div>
          )}
          {receiving && accountImport.job?.openai_import_source_id && (
            <p className="mt-2 text-xs opacity-70">
              Resuming keeps the OpenAI source selected when this job was created.
            </p>
          )}
          {sourceValidationError && (
            <div
              className="mt-2 text-xs"
              style={{ color: "rgb(252, 165, 165)" }}
              role="alert"
              data-testid="account-import-source-error"
            >
              {sourceValidationError}
            </div>
          )}
        </fieldset>

        <div className="space-y-3">
          <section
            aria-labelledby={exportHeadingId}
            aria-describedby={exportInstructionsId}
            className="rounded-xl border border-dashed p-4 text-sm"
            style={{
              borderColor: isDragOver
                ? "rgba(34, 197, 94, 0.6)"
                : "var(--panel-border)",
              background: isDragOver
                ? "rgba(34, 197, 94, 0.08)"
                : "rgba(255, 255, 255, 0.02)",
            }}
            onDragEnter={(e) => {
              e.preventDefault();
              e.stopPropagation();
              setIsDragOver(true);
            }}
            onDragOver={(e) => {
              e.preventDefault();
              e.stopPropagation();
              if (!isDragOver) setIsDragOver(true);
            }}
            onDragLeave={(e) => {
              e.preventDefault();
              e.stopPropagation();
              setIsDragOver(false);
            }}
            onDrop={handleFileDrop}
          >
            <h3 id={exportHeadingId} className="font-semibold">2. Add the export</h3>
            <input
              ref={fileRef}
              type="file"
              accept={CHATGPT_EXPORT_ACCEPT}
              className="hidden"
              onChange={handleFileSelect}
              disabled={exportControlsDisabled}
            />
            <input
              ref={folderRef}
              type="file"
              multiple
              className="hidden"
              onChange={handleFolderSelect}
              disabled={exportControlsDisabled}
              {...({ webkitdirectory: "", directory: "" } as React.InputHTMLAttributes<HTMLInputElement>)}
            />
            <div id={exportInstructionsId} className="mt-1 space-y-2 text-xs">
              {needsOpenAISource && !importAuthBlocked && (
                <p className="font-medium">Choose or save a source in step 1 to unlock these buttons.</p>
              )}
              <p style={{ color: "var(--muted)" }}>
                Drop the complete export folder or ZIP here, or choose it below.
                Choosing or dropping a folder starts the transfer and keeps its file structure.
              </p>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button
                type="button"
                size="sm"
                variant={showSignIn ? "ghost" : "default"}
                aria-describedby={exportInstructionsId}
                onClick={() => folderRef.current?.click()}
                disabled={exportControlsDisabled}
              >
                Choose Folder
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                aria-describedby={exportInstructionsId}
                onClick={() => fileRef.current?.click()}
                disabled={exportControlsDisabled}
              >
                Choose File
              </Button>
            </div>
            <div className="mt-2 text-xs opacity-70 truncate">
              {accountImport.selectedFileCount > 0
                ? `${accountImport.selectedFileCount} files (${formatFileSize(
                    accountImport.selectedByteCount
                  )})`
                : file
                  ? `${file.name} (${formatFileSize(file.size)})`
                  : "No file selected"}
            </div>
          </section>

          {accountImportTransferring && (
            <div
              className="rounded-xl border p-3 text-sm"
              style={{
                borderColor: "rgba(59, 130, 246, 0.35)",
                background: "rgba(59, 130, 246, 0.1)",
              }}
            >
              <div className="font-semibold">
                {accountImport.verification
                  ? "Verifying staged files on this device..."
                  : accountImport.phase === "preflighting"
                  ? "Checking import runtime..."
                  : "Transferring export..."}
              </div>
              <div className="mt-1 text-xs opacity-80">
                {accountImport.verification && (
                  <div role="status" aria-live="polite">
                    {accountImport.verification.completed} of {accountImport.verification.total} files verified
                    {" "}({formatFileSize(accountImport.verification.bytes)} of {formatFileSize(accountImport.verification.totalBytes)}).
                    {" "}{accountImport.verification.stage === "reading" ? "Reading" : "Hashing"} the next selected file.
                    {" "}No remaining files are uploaded until verification completes.
                  </div>
                )}
                {accountImport.job
                  ? `${accountImport.job.uploaded_file_count} of ${accountImport.job.total_file_count} files staged. `
                  : "Preparing staged intake. "}
                Keep this page open until the server accepts the complete transfer.
              </div>
            </div>
          )}

          {accountImport.phase === "accepted" && accountImport.job && (
            <div
              className="rounded-xl border p-3 text-sm"
              style={{
                borderColor: "rgba(34, 197, 94, 0.35)",
                background: "rgba(34, 197, 94, 0.1)",
              }}
            >
              <div className="font-semibold">Accepted — continuing in background</div>
              <div className="mt-1 text-xs opacity-80">
                Job {accountImport.job.job_id.slice(0, 8)} is queued. You can close
                this window and continue using Codexify.
              </div>
            </div>
          )}

          {accountImport.phase === "running" && accountImport.job && (
            <div
              className="rounded-xl border p-3 text-sm"
              style={{
                borderColor: "rgba(59, 130, 246, 0.35)",
                background: "rgba(59, 130, 246, 0.1)",
              }}
            >
              <div className="font-semibold">Import running in background</div>
              <div className="mt-1 text-xs opacity-80">
                {accountImport.job.imported_thread_count} threads, {" "}
                {accountImport.job.imported_message_count} messages, {" "}
                {Math.max(0, accountImport.job.imported_media_count - (accountImport.job.imported_document_count || 0))} images, and {" "}
                {accountImport.job.imported_document_count || 0} documents committed so far.
              </div>
            </div>
          )}

          {(accountImport.phase === "completed" ||
            accountImport.phase === "completed_with_warnings") &&
            accountImport.job && (
              <div
                className="rounded-xl border p-3 text-sm"
                style={{
                  borderColor:
                    accountImport.phase === "completed_with_warnings"
                      ? "rgba(245, 158, 11, 0.35)"
                      : "rgba(34, 197, 94, 0.35)",
                  background:
                    accountImport.phase === "completed_with_warnings"
                      ? "rgba(245, 158, 11, 0.1)"
                      : "rgba(34, 197, 94, 0.1)",
                }}
              >
                <div className="font-semibold">
                  {accountImport.phase === "completed_with_warnings"
                    ? "Import completed with warnings"
                    : "Import completed"}
                </div>
                <div className="mt-1 text-xs opacity-80">
                  Imported {accountImport.job.imported_thread_count} threads, {" "}
                  {accountImport.job.imported_message_count} messages, {" "}
                  {Math.max(0, accountImport.job.imported_media_count - (accountImport.job.imported_document_count || 0))} images, and {" "}
                  {accountImport.job.imported_document_count || 0} documents.
                </div>
                <div className="mt-1 text-xs opacity-80">
                  Duplicates: {accountImport.job.duplicate_count}. Skipped: {" "}
                  {accountImport.job.skipped_count}. Warnings: {" "}
                  {accountImport.job.warning_count}.
                </div>
                {accountImport.job.source_system === "anthropic" && (
                  <div className="mt-1 space-y-1 text-xs opacity-80">
                    <div>
                      Claude Projects: {accountImport.job.source_summary?.projects_identified || 0} identified,
                      {" "}{accountImport.job.source_summary?.projects_created || 0} created,
                      {" "}{accountImport.job.source_summary?.projects_reused || 0} reused.
                      {" "}{accountImport.job.source_summary?.instruction_drafts_created || 0} instruction drafts created.
                    </div>
                    <div>
                      Unassigned chats: {accountImport.job.source_summary?.unresolved_project_memberships || 0}.
                      {" "}Extracted text copies: {accountImport.job.source_summary?.copied_extracted_text_count || 0};
                      {" "}reference links: {accountImport.job.source_summary?.reference_link_count || 0};
                      {" "}original files unavailable: {accountImport.job.source_summary?.unavailable_original_count || 0}.
                    </div>
                  </div>
                )}
                {accountImport.job.warning_details.length > 0 && (
                  <details className="mt-2 text-[11px] opacity-80">
                    <summary className="cursor-pointer">
                      Review warning details
                    </summary>
                    <ul className="mt-1 space-y-1 pl-4 list-disc">
                      {accountImport.job.warning_details
                        .slice(0, 10)
                        .map((detail, index) => (
                          <li key={`${String(detail.code || "warning")}-${index}`}>
                            {formatJobDetail(detail) || "Import warning"}
                          </li>
                        ))}
                    </ul>
                  </details>
                )}
              </div>
            )}

          {!accountImportActive && status === "uploading" && (
            <div className="text-sm text-center opacity-70 animate-pulse py-3">
              Processing conversations... this may take a moment.
            </div>
          )}

          {status === "success" && stats && (
            <div
              className="text-sm font-medium p-3 rounded-lg border"
              style={{
                background: stats.embedding_coverage_degraded
                  ? "rgba(245, 158, 11, 0.12)"
                  : "rgba(34, 197, 94, 0.1)",
                borderColor: stats.embedding_coverage_degraded
                  ? "rgba(245, 158, 11, 0.35)"
                  : "rgba(34, 197, 94, 0.3)",
                color: stats.embedding_coverage_degraded
                  ? "rgb(253, 186, 116)"
                  : "rgb(134, 239, 172)",
              }}
            >
              <div className="font-semibold mb-1">
                {stats.embedding_coverage_degraded
                  ? "Migration Completed with Partial Embeddings ⚠"
                  : "Migration Successful ✓"}
              </div>
              <div className="text-xs opacity-80">
                Imported {stats.threads_imported} thread
                {stats.threads_imported !== 1 ? "s" : ""} and{" "}
                {stats.messages_imported} message
                {stats.messages_imported !== 1 ? "s" : ""}.
              </div>
              {stats.embedding_coverage_degraded && (
                <div className="mt-2 text-xs opacity-80 space-y-1">
                  <div>
                    Embeddings persisted: {stats.embeddings_persisted} of{" "}
                    {stats.embedding_candidates} candidate
                    {stats.embedding_candidates !== 1 ? "s" : ""}.
                  </div>
                  <div>
                    Embeddings skipped/failed: {stats.embeddings_failed}.
                  </div>
                  <div>
                    Import completed, but retrieval quality may be reduced
                    until embeddings are rebuilt.
                  </div>
                </div>
              )}
            </div>
          )}

          {status === "error" && error && (
            <div
              className="text-sm font-medium p-3 rounded-lg border"
              style={{
                background: "rgba(239, 68, 68, 0.1)",
                borderColor: "rgba(239, 68, 68, 0.3)",
                color: "rgb(252, 165, 165)",
              }}
            >
              <div className="font-semibold mb-1">Migration Failed</div>
              <div className="text-xs opacity-80">{error}</div>
              {errorDetail && (
                <details className="mt-2 text-[11px] opacity-70">
                  <summary className="cursor-pointer">Technical detail</summary>
                  <div className="mt-1 break-words">{errorDetail}</div>
                </details>
              )}
            </div>
          )}

          {accountImport.phase === "failed" && accountImport.error && (
            <div
              className="text-sm font-medium p-3 rounded-lg border"
              style={{
                background: "rgba(239, 68, 68, 0.1)",
                borderColor: "rgba(239, 68, 68, 0.3)",
                color: "rgb(252, 165, 165)",
              }}
            >
              <div className="font-semibold mb-1">Account import failed</div>
              <div className="text-xs opacity-80">{accountImport.error}</div>
              {accountImport.technicalDetail && (
                <details className="mt-2 text-[11px] opacity-70">
                  <summary className="cursor-pointer">Technical detail</summary>
                  <div className="mt-1 break-words">
                    {accountImport.technicalDetail}
                  </div>
                </details>
              )}
              {accountImport.job?.error_details.length ? (
                <details className="mt-2 text-[11px] opacity-70">
                  <summary className="cursor-pointer">
                    Review failure details
                  </summary>
                  <ul className="mt-1 space-y-1 pl-4 list-disc">
                    {accountImport.job.error_details
                      .slice(0, 10)
                      .map((detail, index) => (
                        <li key={`${String(detail.code || "failure")}-${index}`}>
                          {formatJobDetail(detail) || "Import failure"}
                        </li>
                      ))}
                  </ul>
                </details>
              ) : null}
            </div>
          )}
          {!importAuthBlocked && !accountImport.job && hasArchivedAccountImport() && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => { void restoreArchivedAccountImport(); }}
            >
              Recover saved import for this account
            </Button>
          )}
        </div>

        <div className="flex justify-end gap-3 pt-2">
          <Button
            type="button"
            variant="ghost"
            onClick={() => onOpenChange(false)}
            disabled={status === "uploading"}
            className="rounded-full px-4"
          >
            {accountImportActive ? "Close" : "Cancel"}
          </Button>
          {(!accountImportActive || (receiving && !transferBusy)) && (
            <Button
              type="button"
              onClick={handleMigrate}
              variant={showSignIn ? "ghost" : "default"}
              disabled={!file || exportControlsDisabled}
              className="rounded-full px-4"
            >
              {status === "uploading" ? (
                <>
                  <span className="inline-block h-3 w-3 mr-2 rounded-full border-2 border-white/30 border-t-white animate-spin" />
                  Importing...
                </>
              ) : (
                "Upload & Migrate"
              )}
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

export default ChatGPTImportModal;
