import { ArrowLeft, PanelsTopLeft } from "lucide-react";
import React, { useCallback, useLayoutEffect, useRef, useState } from "react";

import type { DocumentsScope } from "@/components/documents/documentScopeProjection";
import { buildLibraryResourceProjection } from "@/components/library/libraryResourceProjection";
import type { DocumentLike } from "@/types/documents";

import {
  documentAccess,
  loadView,
  STRUCTURED_MIME,
  type AskAction,
  type Target,
  type DocumentView,
  type QuestionTarget,
  type Run,
} from "../structuredDocument";

import StructuredDocument from "./StructuredDocument";

export type OpenInSpaces = (id: string, origin: HTMLElement) => void;

// Tile menus are pointer-driven. Keep the same action reachable by touch and keyboard.
export function SpacesEntry({
  doc,
  onOpen,
  children,
}: {
  doc: DocumentLike;
  onOpen?: OpenInSpaces;
  children: (items: { label: string; onSelect: () => void }[]) => React.ReactNode;
}) {
  const container = useRef<HTMLDivElement>(null);
  const { id } = doc;
  if (
    !onOpen ||
    doc.mock ||
    doc.type !== "file" ||
    doc.artifactType !== "uploaded" ||
    doc.mime_type !== STRUCTURED_MIME ||
    typeof id !== "string" ||
    !id.trim()
  )
    return children([]);

  const label = "Open in Spaces";
  function openFromMenu() {
    const tile = container.current?.querySelector("button");
    if (tile && id && onOpen) onOpen(id, tile);
  }
  return (
    <div ref={container} data-spaces-root={id} className="flex min-w-0 flex-col gap-1">
      {children([{ label, onSelect: openFromMenu }])}
      <button
        type="button"
        data-spaces-trigger=""
        className="flex min-h-10 items-center justify-center gap-1.5 rounded-[var(--radius-micro)] text-xs font-medium hover:bg-[var(--surface-hover)] focus-visible:outline-2 focus-visible:outline-[var(--accent)]"
        onClick={(event) => onOpen(id, event.currentTarget)}
      >
        <PanelsTopLeft size={15} aria-hidden />
        {label}
      </button>
    </div>
  );
}

type Props = {
  id: string;
  scope: DocumentsScope;
  onReturn: () => void;
  ask?: Omit<AskAction, "open"> & {
    open: (target: QuestionTarget, signal: AbortSignal, visits: Visit[]) => Promise<boolean>;
  };
  resume?: { projectId: number; visits: Visit[] };
  onConversation?: () => void;
  backRef?: React.MutableRefObject<(() => void) | null>;
};

export type Visit = {
  id: string;
  position?: {
    offset: number;
    top: number;
    left: number;
    target?: string;
    occurrence: number;
  };
};

function linksTo(container: HTMLElement, id: string) {
  return Array.from(
    container.querySelectorAll<HTMLButtonElement>("button[data-document-target]")
  ).filter((link) => link.dataset.documentTarget === id);
}

// Only Guardian-resolved relationship fields can establish a saved edge.
// Never follow a title, raw URL, attachment owner or client-supplied body.
function linksToDocument(view: DocumentView, target: string) {
  const matches = (link: Target | null) => link?.id === target;
  const runs = (items: Run[]) => items.some((run) => matches(run.target));
  function blocks(items: NonNullable<DocumentView["blocks"]>): boolean {
    return items.some(
      (b) =>
        matches(b.target) ||
        runs(b.runs) ||
        b.cells?.some(runs) ||
        (b.asset && runs(b.asset.caption)) ||
        blocks(b.children)
    );
  }
  return (
    blocks(view.blocks ?? []) ||
    view.tables.some((table) =>
      table.records.some(
        (row) =>
          matches(row.page) ||
          row.cells.some(
            (cell) =>
              cell.links?.some(matches) ||
              (cell.runs && runs(cell.runs)) ||
              cell.files?.some((file) => runs(file.caption))
          )
      )
    )
  );
}

export default function FocusedDocumentView(props: Props) {
  const { id, scope } = props;
  return (
    <Activity key={JSON.stringify([id, scope.kind, scope.projectId, scope.threadId])} {...props} />
  );
}

function Activity({ id, scope, onReturn, backRef, ask, resume, onConversation }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const [visits, setVisits] = useState<Visit[]>(() => resume?.visits ?? [{ id }]);
  const [notice, setNotice] = useState("");
  const restoring = useRef(Boolean(resume));
  const pageOffset = useRef(0);
  const current = visits[visits.length - 1];
  const nested = visits.length > 1;
  const back = useCallback(() => {
    setVisits((trail) => (trail.length > 1 ? trail.slice(0, -1) : trail));
  }, []);
  useLayoutEffect(() => {
    if (!backRef || !nested) return;
    backRef.current = back;
    return () => {
      backRef.current = null;
    };
  }, [backRef, nested, back]);

  // Only the renderer can initiate a visit, from a resolved Guardian link.
  // Retain position, never a body, download URL or permission decision.
  function open(target: Target, offset: number, trigger: HTMLButtonElement) {
    const host = content.current;
    if (!host) return;
    setNotice("");
    const occurrence = linksTo(host, target.id).indexOf(trigger);
    if (occurrence < 0) return;
    const position = {
      offset,
      top: host.scrollTop,
      left: trigger.closest<HTMLElement>(".sd-scroll")?.scrollLeft ?? 0,
      target: target.id,
      occurrence,
    };
    setVisits([...visits.slice(0, -1), { id: current.id, position }, { id: target.id }]);
  }

  function restorePosition() {
    const host = content.current;
    const saved = current.position;
    if (!host || !saved) return;
    if (!saved.target) {
      host.scrollTop = saved.top;
      const table = host.querySelector<HTMLElement>(".sd-scroll");
      if (table) table.scrollLeft = saved.left;
      return;
    }
    const link = linksTo(host, saved.target)[saved.occurrence];
    if (!link) return;
    for (let node = link.parentElement; node && node !== host; node = node.parentElement) {
      if (node instanceof HTMLDetailsElement) node.open = true;
    }
    link.focus({ preventScroll: true });
    const region = link.closest<HTMLElement>(".sd-scroll");
    if (region) region.scrollLeft = saved.left;
    host.scrollTop = saved.top;
  }

  useLayoutEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);

  // Guardian resolves links only inside the verified snapshot (one active
  // owning Project). Thread membership is independent, including for files
  // belonging to record pages. Never widen the original query on a miss.
  const verifyOrigin = useCallback(
    async (signal: AbortSignal, ownerId = current.id) => {
      const { resources } = await buildLibraryResourceProjection({
        scope,
        filter: "documents",
        signal,
      });
      const listed = (key: string) =>
        resources.some(
          (resource) =>
            resource.sourceFamily === "uploaded_document" &&
            resource.sourceId === key &&
            resource.mimeType === STRUCTURED_MIME
        );
      if (!listed(id) || (scope.kind === "thread" && (!listed(current.id) || !listed(ownerId))))
        return false;
      if (resume && restoring.current) {
        if (
          visits[0]?.id !== id ||
          (scope.projectId != null && scope.projectId !== resume.projectId)
        )
          return false;
        // Recheck membership, independent of cognitive enablement. No cached
        // body is rendered, including while resolving a lost intermediate hop.
        const access = await documentAccess(current.id, signal);
        if (signal.aborted || access.project_id !== resume.projectId) return false;
        for (let i = 0; i < visits.length - 1; i++) {
          const parent = visits[i];
          if (signal.aborted || (scope.kind === "thread" && !listed(parent.id))) return false;
          const fresh = await loadView(parent.id, parent.position?.offset ?? 0, signal);
          if (!linksToDocument(fresh, visits[i + 1].id)) return false;
        }
      }
      return true;
    },
    [id, current.id, scope, resume, visits]
  );

  const fallback = useCallback(() => {
    if (!restoring.current || !nested) return;
    setNotice("The previous location is unavailable. Returning to the nearest available page.");
    back();
  }, [back, nested]);

  return (
    <dialog
      ref={dialog}
      aria-label="Spaces document"
      onCancel={(event) => {
        event.preventDefault();
        (onConversation ?? onReturn)();
      }}
      className="fixed inset-0 m-0 h-dvh max-h-none w-full max-w-none overflow-hidden border-0 bg-[var(--panel-sheet)] p-0 text-[var(--text)]"
    >
      <div className="flex h-full flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-[var(--panel-border)] px-4 py-3 sm:px-8">
          <button
            type="button"
            className="flex min-h-10 items-center gap-2 rounded-full border border-[var(--panel-border)] px-4 text-sm hover:bg-[var(--surface-hover)] focus-visible:outline-2 focus-visible:outline-[var(--accent)]"
            onClick={onReturn}
          >
            <ArrowLeft size={16} aria-hidden /> Back to Library
          </button>
          {onConversation && (
            <button
              type="button"
              onClick={onConversation}
              className="min-h-10 rounded-full border border-[var(--panel-border)] px-3 text-sm hover:bg-[var(--surface-hover)] focus-visible:outline-2 focus-visible:outline-[var(--accent)]"
            >
              Back to Guardian
            </button>
          )}
          <span className="hidden items-center gap-2 text-sm font-semibold sm:flex">
            <PanelsTopLeft size={16} aria-hidden /> Spaces
          </span>
        </header>
        {notice && (
          <p role="status" className="px-4 py-1 text-sm">
            {notice}
          </p>
        )}
        {nested && (
          <nav
            aria-label="Focused document navigation"
            className="flex items-center gap-2 border-b border-[var(--panel-border)] px-4 text-sm sm:px-8"
          >
            <button
              type="button"
              onClick={back}
              className="flex min-h-11 items-center gap-1.5 rounded-full px-2 hover:bg-[var(--surface-hover)] focus-visible:outline-2 focus-visible:outline-[var(--accent)]"
            >
              <ArrowLeft size={15} aria-hidden /> Back
            </button>
            <button
              type="button"
              onClick={() => setVisits([visits[0]])}
              className="min-h-11 rounded-full px-2 hover:bg-[var(--surface-hover)] focus-visible:outline-2 focus-visible:outline-[var(--accent)]"
            >
              Return to root
            </button>
          </nav>
        )}
        <div
          ref={content}
          key={visits.length}
          className="min-h-0 flex-1 overflow-auto overscroll-contain px-3 py-5 sm:px-10 sm:py-10 [&>p]:text-center"
        >
          <StructuredDocument
            id={current.id}
            ask={
              ask && {
                ...ask,
                async open(target, signal) {
                  if (target.id !== current.id || !(await verifyOrigin(signal)) || signal.aborted)
                    return false;
                  const host = content.current;
                  if (!host) return false;
                  const position = {
                    offset: pageOffset.current,
                    top: host.scrollTop,
                    left: host.querySelector<HTMLElement>(".sd-scroll")?.scrollLeft ?? 0,
                    occurrence: 0,
                  };
                  return ask.open(target, signal, [
                    ...visits.slice(0, -1),
                    { id: current.id, position },
                  ]);
                },
              }
            }
            initialOffset={current.position?.offset}
            onPage={(offset) => {
              pageOffset.current = offset;
            }}
            onUnavailable={fallback}
            onPresented={() => {
              restoring.current = false;
              restorePosition();
            }}
            verifyOrigin={verifyOrigin}
            onNavigate={open}
          />
        </div>
      </div>
    </dialog>
  );
}
