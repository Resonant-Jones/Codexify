import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { requestWorkspaceOpen } from "@/features/workspace/state/useWorkspaceState";
import { STRUCTURED_MIME, type Target } from "@/features/workspace/structuredDocument";
import api, { type AccountImportStatus } from "@/lib/api";

type Root = { kind: "page" | "database"; object_id: string; title: string };
type Discovery = {
  query: string;
  cursor: string | null;
  next_cursor: string | null;
  results: Root[];
  source: string;
};
type Job = {
  job_id: string;
  project_id: number;
  status: Exclude<AccountImportStatus, "receiving">;
  cancel_requested: boolean;
  documents: Target[];
  document_count?: number;
  custody_complete?: boolean;
  traversal_complete?: boolean;
  normalization_complete?: boolean;
};
type Status = { available: boolean; job: Job | null; projects?: { id: number; name: string }[] };
const endpoint = "/api/imports/notion";
const labels = {
  queued: "Queued",
  running: "Running",
  completed: "Completed",
  completed_with_warnings: "Completed with warnings",
  failed: "Failed",
};

function openPage(target: Target, projectId: number) {
  requestWorkspaceOpen({
    doc: {
      ...target,
      projectId,
      name: target.title,
      ext: "doc",
      type: "file",
      artifactType: "uploaded",
      mime_type: STRUCTURED_MIME,
    },
    source: "documents",
    targetView: "documents",
  });
}

export default function NotionImport({ connected }: { connected: boolean }) {
  const [available, setAvailable] = useState(false);
  const [projects, setProjects] = useState<Status["projects"]>();
  const [project, setProject] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState<Discovery>();
  const [selected, setSelected] = useState<string[]>([]);
  const [key, setKey] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const [watch, setWatch] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [statusError, setStatusError] = useState(false);

  // Reopen the latest owner job on mount. Once admitted, follow only its ID.
  useEffect(() => {
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    async function read(id: string) {
      try {
        const { data } = await api.get<Status>(endpoint, {
          params: id ? { job_id: id } : {},
        });
        if (disposed) return;
        setAvailable(data.available);
        if (data.projects) setProjects(data.projects);
        setStatusError(false);
        setJob(data.job);
        const current = data.job;
        if (current && ["queued", "running"].includes(current.status)) {
          timer = setTimeout(() => void read(current.job_id), 1500);
        }
      } catch (err) {
        if (disposed) return;
        // Other profiles intentionally omit admission. A missing watched job
        // still needs to be reported to the person waiting for its outcome.
        const status = (err as { response?: { status?: number } })?.response?.status;
        setStatusError(Boolean(id) || status !== 404);
      }
    }
    void read(watch);
    return () => {
      disposed = true;
      clearTimeout(timer);
    };
  }, [watch, refresh]);

  const pending = job && ["queued", "running"].includes(job.status);
  function choose(ids: string[]) {
    setSelected(ids);
    setKey(ids.length ? crypto.randomUUID() : "");
    setError("");
  }
  async function search(cursor: string | null = null) {
    setBusy(true);
    choose([]);
    setPage(undefined);
    try {
      const { data } = await api.get<Discovery>("/api/knowledge/notion/search", {
        params: { query: query.trim(), cursor, for_import: true },
      });
      setPage({ ...data, query: query.trim(), cursor });
    } catch {
      setError("Could not search Notion. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    if (!page || !project || !key || busy) return;
    setBusy(true);
    try {
      const { data } = await api.post<{ job_id: string }>(endpoint, {
        admission_key: key,
        project_id: Number(project),
        source: page.source,
        query: page.query,
        cursor: page.cursor,
        roots: page.results
          .filter((item) => selected.includes(item.object_id))
          .map(({ kind, object_id }) => ({ kind, object_id })),
      });
      setJob(null);
      setPage(undefined);
      choose([]);
      setWatch(data.job_id);
    } catch {
      setError(
        "Import could not be confirmed. Retry this selection or search again if access changed."
      );
    } finally {
      setBusy(false);
    }
  }

  async function cancel(id: string) {
    setBusy(true);
    setError("");
    try {
      await api.post(`${endpoint}/${id}/cancel`);
    } catch {
      setError("Could not confirm cancellation. Check the latest status.");
    } finally {
      setRefresh((x) => x + 1);
      setBusy(false);
    }
  }

  if (!available && !job && !statusError) return null;
  return (
    <section
      aria-label="Notion import"
      className="space-y-3 border-t border-[var(--panel-border)] pt-3 text-sm"
    >
      <h3 className="font-semibold">Import to a Project</h3>
      {job && (
        <div className="space-y-1" role="status">
          <span className="text-[var(--muted)]">Latest import · </span>
          <strong>
            {job.cancel_requested
              ? pending
                ? "Cancellation requested"
                : "Cancelled"
              : labels[job.status]}
          </strong>
          {job.document_count !== undefined && (
            <p>
              {job.document_count} documents saved to{" "}
              {projects?.find((p) => p.id === job.project_id)?.name ?? "your Project"}.
            </p>
          )}
          {job.traversal_complete === false && <p>Some content could not be captured.</p>}
          {job.normalization_complete === false && <p>Some content could not be converted.</p>}
          {job.custody_complete === false && <p>Some attachments are unavailable.</p>}
          {pending && !job.cancel_requested && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={busy}
              onClick={() => void cancel(job.job_id)}
            >
              Cancel import
            </Button>
          )}
          {job.documents.map((doc) => (
            <Button
              type="button"
              key={doc.id}
              variant="ghost"
              size="sm"
              onClick={() => openPage(doc, job.project_id)}
            >
              Open {doc.title}
            </Button>
          ))}
        </div>
      )}
      {statusError && (
        <p role="alert">
          Import status unavailable.{" "}
          <Button size="sm" type="button" onClick={() => setRefresh((x) => x + 1)}>
            Refresh status
          </Button>
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {!available ? null : !connected ? (
        <p>Connect Notion to select a new snapshot.</p>
      ) : (
        projects &&
        !pending &&
        !statusError && (
          <fieldset disabled={busy} className="space-y-2">
            <p className="text-xs text-[var(--muted)]">
              Save a local snapshot including nested pages, database records and available files.
              Links outside the selection are excluded. This does not enable sync or cognitive
              indexing.
            </p>
            <div className="flex items-center gap-2">
              <Input
                aria-label="Search Notion"
                placeholder="Page or database name"
                maxLength={500}
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  choose([]);
                  setPage(undefined);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && query.trim()) {
                    e.preventDefault();
                    void search();
                  }
                }}
              />
              <Button
                size="sm"
                className="shrink-0"
                type="button"
                disabled={!query.trim()}
                onClick={() => void search()}
              >
                Search Notion
              </Button>
            </div>
            {page && (
              <>
                {!page.results.length && <p>No selectable results on this page.</p>}
                <div className="max-h-56 overflow-y-auto">
                  {page.results.map((item) => (
                    <label key={item.object_id} className="flex items-center gap-2 py-1">
                      <input
                        type="checkbox"
                        checked={selected.includes(item.object_id)}
                        onChange={(e) =>
                          choose(
                            e.target.checked
                              ? [...selected, item.object_id]
                              : selected.filter((id) => id !== item.object_id)
                          )
                        }
                      />
                      <span className="break-words">
                        {item.title} · {item.kind === "page" ? "Page" : "Entire database"}
                      </span>
                    </label>
                  ))}
                </div>
                {page.next_cursor && (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    disabled={!!selected.length}
                    onClick={() => void search(page.next_cursor)}
                  >
                    Next results
                  </Button>
                )}
                <label className="block">
                  Destination Project
                  <select
                    className="block w-full rounded-lg border border-[var(--panel-border)] bg-[var(--panel-bg)] p-2"
                    value={project}
                    onChange={(e) => {
                      setProject(e.target.value);
                      choose(selected);
                    }}
                  >
                    <option value="">
                      {projects.length ? "Select a Project" : "Create an active Project first"}
                    </option>
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </label>
                <Button
                  type="button"
                  size="sm"
                  disabled={!key || !project}
                  onClick={() => void submit()}
                >
                  Import selection
                </Button>
              </>
            )}
          </fieldset>
        )
      )}
    </section>
  );
}
