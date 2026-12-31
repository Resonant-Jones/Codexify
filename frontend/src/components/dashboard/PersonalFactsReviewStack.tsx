import { useEffect, useState } from "react";
import { ArrowRight, Check, ChevronDown, ChevronLeft, ChevronRight, Pencil, ShieldCheck, ShieldQuestion, X } from "lucide-react";
import type { UsePersonalFactsResult } from "@/features/settings/hooks/usePersonalFacts";

type Props = {
  review: UsePersonalFactsResult;
  onOpenLibrary: () => void;
};

/** A quick review surface only. The Personal Facts service owns all decisions. */
export default function PersonalFactsReviewStack({ review, onOpenLibrary }: Props) {
  const { candidates, quarantinedCount, candidateQueueAvailable, busyFactId, approveCandidate, editThenApproveCandidate, disputeCandidate, error, reload } = review;
  const [expanded, setExpanded] = useState(false);
  const [index, setIndex] = useState(0);
  const [editing, setEditing] = useState(false);
  const [editedValue, setEditedValue] = useState("");
  const [reason, setReason] = useState("");
  const current = candidateQueueAvailable ? (candidates[index] ?? candidates[0]) : undefined;
  const count = candidateQueueAvailable ? candidates.length : 0;
  const working = review.loading || busyFactId !== null;

  useEffect(() => {
    setIndex((old) => Math.min(old, Math.max(0, count - 1)));
  }, [count]);

  useEffect(() => {
    setEditing(false);
    setReason("");
    setEditedValue(current?.fact.value ?? "");
  }, [current?.fact.id, current?.fact.value]);

  if (!review.hasLoaded && !error) return null;
  if (!quarantinedCount && !error) return null;

  const next = () => setIndex((old) => (count ? (old + 1) % count : 0));
  const previous = () => setIndex((old) => (count ? (old + count - 1) % count : 0));
  const decide = async (action: "approve" | "dispute" | "edit") => {
    if (!current || working) return;
    let successful = false;
    if (action === "approve") successful = await approveCandidate(current.fact.id);
    if (action === "dispute") successful = await disputeCandidate(current.fact.id);
    if (action === "edit") successful = await editThenApproveCandidate(current.fact.id, editedValue, reason.trim() || undefined);
    if (successful) {
      setEditing(false);
      // The backend reload removes resolved candidates; the next one moves into this slot.
    }
  };

  return (
    <section aria-label="Personal Facts review stack" data-testid="personal-facts-review-stack" className="rounded-[var(--card-radius)] border border-[var(--panel-border)] bg-[var(--panel-bg)] p-[var(--card-pad)] text-[var(--text)]">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[var(--tile-radius)] bg-[var(--chip-bg)]" aria-hidden="true">
            <ShieldQuestion className="h-5 w-5 text-[var(--accent-strong)]" />
          </div>
          <div className="min-w-0">
            <h2 className="text-base font-semibold">Personal Facts to review</h2>
            <p className="text-xs text-[var(--muted)]">{candidateQueueAvailable ? `${quarantinedCount} candidate${quarantinedCount === 1 ? "" : "s"} awaiting your decision` : review.loading ? "Refreshing review queue…" : "Review queue unavailable"}</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={onOpenLibrary} className="rounded-full px-3 py-2 text-xs hover:bg-[var(--chip-bg)]" aria-label="Open all Personal Facts in Library">
            See all <ArrowRight className="ml-1 inline h-3.5 w-3.5" aria-hidden="true" />
          </button>
          <button type="button" onClick={() => setExpanded((old) => !old)} aria-expanded={expanded} aria-controls="feed-personal-facts-review" className="rounded-full border border-[var(--panel-border)] px-3 py-2 text-xs font-semibold hover:bg-[var(--chip-bg)]">
            {expanded ? "Collapse" : "Review"} <ChevronDown className={`ml-1 inline h-3.5 w-3.5 transition-transform ${expanded ? "rotate-180" : ""}`} aria-hidden="true" />
          </button>
        </div>
      </div>

      {error && <div role="alert" className="mt-3 rounded-[var(--tile-radius)] border border-[var(--danger-border)] bg-[var(--danger-surface)] p-3 text-sm">{error} <button type="button" onClick={() => void reload()} className="ml-2 underline">Retry</button></div>}

      {!expanded && candidateQueueAvailable && quarantinedCount > 0 && (
        <button type="button" onClick={() => setExpanded(true)} aria-label={`Review ${quarantinedCount} Personal Facts`} className="relative mt-4 block w-full rounded-[var(--tile-radius)] p-0 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--accent-strong)]">
          <span aria-hidden="true" className="absolute inset-x-6 top-0 h-6 translate-y-1 rounded-[var(--tile-radius)] border border-[var(--panel-border)] bg-[var(--chip-bg)] opacity-50" />
          <span aria-hidden="true" className="absolute inset-x-3 top-1 h-6 translate-y-1 rounded-[var(--tile-radius)] border border-[var(--panel-border)] bg-[var(--chip-bg)] opacity-75" />
          <span className="relative mt-2 flex items-center justify-between rounded-[var(--tile-radius)] border border-[var(--panel-border)] bg-[var(--chip-bg)] px-4 py-4">
            <span className="flex items-center gap-2 text-sm font-medium"><ShieldCheck className="h-4 w-4" aria-hidden="true" /> Your memory review queue</span>
            <span className="rounded-full bg-[var(--panel-bg)] px-3 py-1 text-xs">Open stack</span>
          </span>
        </button>
      )}

      {expanded && (
        <div id="feed-personal-facts-review" className="mt-4 space-y-3" data-testid="personal-facts-stack-expanded">
          {current && (
            <div className="rounded-[var(--tile-radius)] border border-[var(--panel-border)] bg-[var(--chip-bg)] p-4">
              <div className="flex items-center justify-between gap-2 text-xs text-[var(--muted)]">
                <span>Candidate {index + 1} of {count} in this batch</span>
                <span>{current.confidenceLabel}</span>
              </div>
              <p className="mt-3 break-words text-sm font-semibold">{current.fact.key}</p>
              {editing ? (
                <div className="mt-2 space-y-2">
                  <label className="block text-xs">Corrected value
                    <textarea aria-label="Corrected value" value={editedValue} onChange={(event) => setEditedValue(event.target.value)} rows={2} disabled={working} className="mt-1 w-full rounded-[var(--radius-micro)] border border-[var(--panel-border)] bg-[var(--panel-bg)] p-3 text-sm" />
                  </label>
                  <label className="block text-xs">Reason (optional)
                    <input aria-label="Correction reason" value={reason} onChange={(event) => setReason(event.target.value)} disabled={working} className="mt-1 w-full rounded-[var(--radius-micro)] border border-[var(--panel-border)] bg-[var(--panel-bg)] p-3 text-sm" />
                  </label>
                </div>
              ) : <p className="mt-1 break-words text-sm">{current.fact.value}</p>}
              <div className="mt-3 space-y-1 rounded-[var(--radius-micro)] border border-[var(--panel-border)] bg-[var(--panel-bg)] p-3 text-xs">
                <p className="font-semibold">Source evidence</p>
                <p className="break-words text-[var(--muted)]">{current.evidenceSummary}</p>
                <p className="text-[var(--muted)]">Not available to Guardian until you approve it.</p>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {editing ? (
                  <>
                    <button type="button" disabled={working || !editedValue.trim()} onClick={() => void decide("edit")} className="rounded-full bg-[var(--accent-strong)] px-4 py-2 text-xs text-[var(--text-on-accent)] disabled:opacity-50">Save & approve</button>
                    <button type="button" disabled={working} onClick={() => setEditing(false)} className="rounded-full border border-[var(--panel-border)] px-4 py-2 text-xs">Cancel</button>
                  </>
                ) : (
                  <>
                    <button type="button" disabled={working} onClick={() => void decide("approve")} className="rounded-full bg-[var(--accent-strong)] px-4 py-2 text-xs text-[var(--text-on-accent)] disabled:opacity-50"><Check className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" /> Approve</button>
                    <button type="button" disabled={working} onClick={() => setEditing(true)} className="rounded-full border border-[var(--panel-border)] px-3 py-2 text-xs"><Pencil className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" /> Correct</button>
                    <button type="button" disabled={working} onClick={() => void decide("dispute")} className="rounded-full border border-[var(--panel-border)] px-3 py-2 text-xs"><X className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" /> Not accurate</button>
                  </>
                )}
              </div>
            </div>
          )}
          <div className="flex items-center justify-between gap-3">
            <span className="text-xs text-[var(--muted)]">Review individually. No bulk approval.</span>
            <div className="flex items-center gap-2">
              <button type="button" aria-label="Previous candidate" disabled={working || count < 2} onClick={previous} className="rounded-full border border-[var(--panel-border)] p-2 disabled:opacity-40"><ChevronLeft className="h-4 w-4" aria-hidden="true" /></button>
              <button type="button" aria-label="Skip to next candidate" disabled={working || count < 2} onClick={next} className="rounded-full border border-[var(--panel-border)] p-2 disabled:opacity-40"><ChevronRight className="h-4 w-4" aria-hidden="true" /></button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
