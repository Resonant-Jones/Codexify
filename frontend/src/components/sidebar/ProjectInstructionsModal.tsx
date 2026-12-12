import * as React from "react";
import { createPortal } from "react-dom";
import api from "@/lib/api";
import type { Project } from "@/types/common";

type Revision = { revision_id: string; revision: number; content: string; status: string };
type Snapshot = { active: Revision | null; drafts: Revision[] };

export default function ProjectInstructionsModal({
  project,
  onClose,
}: {
  project: Project | null;
  onClose: () => void;
}) {
  const [snapshot, setSnapshot] = React.useState<Snapshot | null>(null);
  const [content, setContent] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const titleId = React.useId();
  const projectId = project ? String(project.id) : null;

  const refresh = React.useCallback(async () => {
    if (!projectId) return;
    setBusy(true);
    setError(null);
    try {
      const response = await api.get(`/projects/${encodeURIComponent(projectId)}/instructions`);
      const data = response.data as Snapshot;
      setSnapshot(data);
      setContent(data.active?.content ?? "");
    } catch {
      setError("Could not load Project instructions.");
    } finally {
      setBusy(false);
    }
  }, [projectId]);

  React.useEffect(() => { void refresh(); }, [refresh]);
  if (!project) return null;
  const revision = snapshot?.active?.revision ?? 0;

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.put(`/projects/${encodeURIComponent(projectId!)}/instructions`, {
        content,
        expected_revision: revision,
      });
      await refresh();
    } catch {
      setError("Save failed. The Project may have changed; reload and try again.");
    } finally {
      setBusy(false);
    }
  };

  const enableDraft = async (draft: Revision) => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/projects/${encodeURIComponent(projectId!)}/instructions/${encodeURIComponent(draft.revision_id)}/activate`, {
        expected_active_revision: revision,
      });
      await refresh();
    } catch {
      setError("Draft could not be enabled. Reload and review the current instructions.");
    } finally {
      setBusy(false);
    }
  };

  const portal = document.getElementById("cfy-portal-root") ?? document.getElementById("app") ?? document.body;
  return createPortal(
    <div role="dialog" aria-modal="true" aria-labelledby={titleId} className="fixed inset-0 z-[999] flex items-center justify-center p-4">
      <button type="button" aria-label="Close instructions" className="absolute inset-0 bg-black/60" onClick={onClose} />
      <section className="relative z-[1000] max-h-[90vh] w-[min(680px,95vw)] overflow-auto rounded-2xl border p-5 shadow-2xl" style={{ background: "var(--panel-sheet, var(--panel-bg, #1f1f1f))", borderColor: "var(--panel-border)" }}>
        <h2 id={titleId} className="text-lg font-semibold">{project.name} · Instructions</h2>
        <p className="mb-4 mt-1 text-sm text-[var(--muted)]">Guidance for this Project. It does not change Guardian identity, policy, or tool access.</p>
        {error ? <p role="alert" className="mb-3 text-sm text-red-400">{error}</p> : null}
        <label className="block text-sm" htmlFor="project-instructions-editor">Active instructions</label>
        <textarea id="project-instructions-editor" value={content} onChange={(event) => setContent(event.target.value)} maxLength={50000} rows={10} disabled={busy} className="mt-1 w-full resize-y rounded-lg border bg-transparent p-3 text-sm" />
        <div className="mt-3 flex justify-end gap-2">
          <button type="button" className="embedded-btn" onClick={onClose}>Close</button>
          <button type="button" className="embedded-btn" disabled={busy || content === (snapshot?.active?.content ?? "")} onClick={() => void save()}>{busy ? "Saving…" : "Save instructions"}</button>
        </div>
        {snapshot?.drafts.length ? <section className="mt-6 border-t pt-4">
          <h3 className="font-medium">Imported drafts · inactive</h3>
          <p className="mb-3 text-xs text-[var(--muted)]">Review each draft before enabling it. Enabling replaces the active revision.</p>
          <div className="space-y-3">{snapshot.drafts.map((draft) => <article key={draft.revision_id} className="rounded-lg border p-3">
            <pre className="max-h-40 overflow-auto whitespace-pre-wrap text-sm">{draft.content}</pre>
            <button type="button" disabled={busy} className="embedded-btn mt-3" onClick={() => void enableDraft(draft)}>Review and enable</button>
          </article>)}</div>
        </section> : null}
      </section>
    </div>, portal,
  );
}
