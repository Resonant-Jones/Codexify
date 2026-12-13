import { ArrowLeft, PanelsTopLeft } from "lucide-react";
import React, { useCallback, useLayoutEffect, useRef, useState } from "react";

import type { DocumentsScope } from "@/components/documents/documentScopeProjection";
import { buildLibraryResourceProjection } from "@/components/library/libraryResourceProjection";
import type { DocumentLike } from "@/types/documents";

import { STRUCTURED_MIME } from "../structuredDocument";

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

export default function FocusedDocumentView({
  id,
  scope,
  onReturn,
}: {
  id: string;
  scope: DocumentsScope;
  onReturn: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [notice, setNotice] = useState(false);
  useLayoutEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);

  // Detail is account-authorized but carries no originating thread or Project.
  // Require positive evidence from the same bounded query, never widen on a miss.
  const verifyOrigin = useCallback(
    async (signal: AbortSignal) => {
      const { resources } = await buildLibraryResourceProjection({
        scope,
        filter: "documents",
        signal,
      });
      return resources.some(
        (resource) =>
          resource.sourceFamily === "uploaded_document" &&
          resource.sourceId === id &&
          resource.mimeType === STRUCTURED_MIME
      );
    },
    [id, scope]
  );

  return (
    <dialog
      ref={dialog}
      aria-label="Spaces document"
      onCancel={(event) => {
        event.preventDefault();
        onReturn();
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
          <span className="flex items-center gap-2 text-sm font-semibold">
            <PanelsTopLeft size={16} aria-hidden /> Spaces
          </span>
        </header>
        {notice && (
          <p role="status" className="bg-[var(--surface-soft)] px-4 py-3 text-center text-sm">
            Open the Library preview to follow document links.
          </p>
        )}
        <div className="min-h-0 flex-1 overflow-auto overscroll-contain px-3 py-5 sm:px-10 sm:py-10 [&>p]:text-center">
          <StructuredDocument
            key={id}
            id={id}
            verifyOrigin={verifyOrigin}
            onNavigate={() => setNotice(true)}
          />
        </div>
      </div>
    </dialog>
  );
}
