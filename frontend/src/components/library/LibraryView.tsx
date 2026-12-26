import React, { useEffect, useMemo, useState } from "react";

import type { DocumentsScope } from "@/components/documents/documentScopeProjection";
import DocumentsView from "@/components/documents/DocumentsView";
import DocumentTile from "@/components/documents/DocumentTile";
import PersonalFactsPanel from "@/features/settings/components/PersonalFactsPanel";
import GalleryGrid from "@/components/gallery/GalleryGrid";
import type { GalleryItem } from "@/components/gallery/GalleryView";
import {
  buildLibraryResourceProjection,
  LIBRARY_FILTERS,
  loadNextLibraryImagePage,
  type LibraryFilter,
  type LibraryResource,
  type LibraryResourceProjection,
} from "@/components/library/libraryResourceProjection";
import { SpacesEntry, type OpenInSpaces } from "@/features/workspace/components/FocusedDocumentView";
import WorkspaceImageViewerModal from "@/features/workspace/components/WorkspaceImageViewerModal";
import {
  requestWorkspaceOpen,
} from "@/features/workspace/state/useWorkspaceState";
import { STRUCTURED_MIME } from "@/features/workspace/structuredDocument";
import useUploader from "@/hooks/useUploader";
import { getAuthState, useAuthState } from "@/lib/authState";
import { normalizeMediaUrl } from "@/lib/mediaUrl";
import type { DocumentLike } from "@/types/documents";
import type { ExtColors } from "@/types/ui";

import { SavedWidgetLibrary } from "./SavedWidgets";

export const LIBRARY_FILTER_LABELS: Record<LibraryFilter, string> = {
  all: "All",
  images: "Images",
  documents: "Documents",
  widgets: "Widgets",
};

export type LibraryOrigin = {
  id: string;
  filter: LibraryFilter;
  scrollTop: number;
  fromMenu: boolean;
};

type LibraryViewProps = {
  scope: DocumentsScope;
  extColors: ExtColors;
  personalFactsOpenRequest?: number;
  onOpenInSpaces?: (origin: LibraryOrigin) => void;
  focusOrigin?: LibraryOrigin;
  onFocusReturned?: () => void;
  onOpenInThread?: (doc: DocumentLike) => void;
  onDeleteDocument?: (doc: DocumentLike) => void;
  onImageSelect?: (prompt: string) => void;
};

function resourceExtension(resource: LibraryResource): string {
  if (resource.mimeType === STRUCTURED_MIME) return "doc";
  const filename = resource.filename ?? "";
  const filenameMatch = filename.match(/\.([a-z0-9]+)$/i);
  if (filenameMatch?.[1]) return filenameMatch[1].toLowerCase();
  const mimeMatch = resource.mimeType?.match(/\/([a-z0-9.+-]+)$/i);
  return mimeMatch?.[1]?.split("+")[0]?.toLowerCase() || "md";
}

function toDocumentLike(resource: LibraryResource): DocumentLike {
  return {
    ...(resource.raw as Record<string, unknown>),
    id: resource.sourceId,
    name: resource.filename ?? resource.title,
    title: resource.title,
    ext: resourceExtension(resource),
    type: "file",
    src_url: resource.srcUrl ?? undefined,
    srcUrl: resource.srcUrl ?? undefined,
    artifactType:
      resource.sourceFamily === "generated_document" ? "generated" : "uploaded",
    projectId: resource.projectId ?? undefined,
    threadIds: [...resource.threadIds],
    sourceTag: resource.sourceTag,
    createdAt: resource.createdAt ?? undefined,
  } as DocumentLike;
}

function toGalleryItem(resource: LibraryResource): GalleryItem {
  return {
    id: resource.presentationKey,
    src: resource.srcUrl ?? "",
    prompt: resource.title,
    project: resource.projectId ?? undefined,
    tag: resource.origin,
  };
}

function ProjectionStatus({
  projection,
}: {
  projection: LibraryResourceProjection;
}) {
  if (projection.completeness.coverage === "unavailable") {
    return (
      <div
        role="status"
        aria-live="polite"
        data-testid="library-unavailable"
        className="rounded-[var(--tile-radius,19px)] border px-3 py-2 text-sm"
        style={{
          borderColor: "var(--panel-border)",
          color: "var(--muted)",
        }}
      >
        {projection.completeness.detail}
      </div>
    );
  }

  const { boundedSources, failedSources, uncertainSources } = projection.completeness;
  if (!boundedSources.length && !failedSources.length && !uncertainSources.length) {
    return null;
  }

  return (
    <div
      role="status"
      aria-live="polite"
      data-testid="library-incomplete"
      className="rounded-[var(--tile-radius,19px)] border px-3 py-2 text-sm"
      style={{
        borderColor: "color-mix(in oklab, #f59e0b 55%, var(--panel-border))",
        color: "var(--text)",
      }}
    >
      Incomplete results: {projection.completeness.detail}
    </div>
  );
}

export default function LibraryView({
  scope,
  extColors,
  personalFactsOpenRequest,
  onOpenInSpaces,
  focusOrigin,
  onFocusReturned,
  onOpenInThread,
  onDeleteDocument,
  onImageSelect,
}: LibraryViewProps) {
  const [filter, setFilter] = useState<LibraryFilter>(focusOrigin?.filter ?? "all");
  const [showPersonalFacts, setShowPersonalFacts] = useState(Boolean(personalFactsOpenRequest && !focusOrigin));
  const lastPersonalFactsOpenRequest = React.useRef(personalFactsOpenRequest);
  const auth = useAuthState();
  const [refreshVersion, setRefreshVersion] = useState(0);
  const request = useMemo(
    () => ({ filter, scope, auth, refreshVersion }),
    [filter, scope, auth, refreshVersion]
  );
  const [viewerSelection, setViewerSelection] = useState<{
    request: typeof request;
    id: string;
    zoom: number;
  } | null>(null);
  const [result, setResult] = useState<{
    request: typeof request;
    projection: LibraryResourceProjection;
  } | null>(null);
  const projection = result?.request === request ? result.projection : null;
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [unexpectedPageError, setUnexpectedPageError] = useState(false);
  const activeRequest = React.useRef<{
    request: typeof request;
    controller: AbortController;
    projection: LibraryResourceProjection | null;
    pageRequest: Promise<LibraryResourceProjection | null> | null;
  } | null>(null);
  const scrollRoot = React.useRef<HTMLDivElement>(null);
  const loadMoreButton = React.useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (personalFactsOpenRequest && personalFactsOpenRequest !== lastPersonalFactsOpenRequest.current) {
      setShowPersonalFacts(true);
    }
    lastPersonalFactsOpenRequest.current = personalFactsOpenRequest;
  }, [personalFactsOpenRequest]);
  const panel = React.useRef<HTMLDivElement>(null);
  const openInSpaces: OpenInSpaces | undefined = onOpenInSpaces && ((id, trigger) => {
    onOpenInSpaces({
      id,
      filter,
      scrollTop: trigger.closest<HTMLElement>("[data-library-scroll]")?.scrollTop ?? 0,
      fromMenu: !trigger.hasAttribute("data-spaces-trigger"),
    });
  });

  // A phone/desktop transition can remount the compositor and the original tile.
  // Restore only after this Library request has resolved, never by title or order.
  React.useLayoutEffect(() => {
    if (!onFocusReturned || !focusOrigin || (!projection && !loadError)) return;
    const root = Array.from(panel.current?.querySelectorAll<HTMLElement>("[data-spaces-root]") ?? [])
      .find((node) => node.dataset.spacesRoot === focusOrigin.id);
    const trigger = root?.querySelector<HTMLElement>(focusOrigin.fromMenu ? "button" : "[data-spaces-trigger]");
    const scroller = panel.current?.querySelector<HTMLElement>("[data-library-scroll]");
    if (scroller) scroller.scrollTop = focusOrigin.scrollTop;
    (trigger ?? panel.current)?.focus({ preventScroll: true });
    onFocusReturned();
  }, [focusOrigin, onFocusReturned, projection, loadError]);

  const requestRefresh = React.useCallback(() => {
    setRefreshVersion((value) => value + 1);
  }, []);

  const uploader = useUploader({
    tag: "upload",
    projectId: scope.projectId ?? undefined,
    threadId: scope.threadId ?? undefined,
    onImages: requestRefresh,
    onDocuments: requestRefresh,
    onAnyUpload: requestRefresh,
  });

  useEffect(() => {
    const controller = new AbortController();
    const active: NonNullable<typeof activeRequest.current> = {
      request, controller, projection: null, pageRequest: null,
    };
    activeRequest.current = active;
    setResult(null);
    setLoading(!showPersonalFacts && request.filter !== "widgets");
    setLoadError(null);
    setLoadingMore(false);
    setUnexpectedPageError(false);
    if (!showPersonalFacts && request.filter !== "widgets") {
      void buildLibraryResourceProjection({
        filter: request.filter,
        scope: request.scope,
        signal: controller.signal,
      })
        .then((nextProjection) => {
          if (!controller.signal.aborted && getAuthState() === request.auth) {
            active.projection = nextProjection;
            setResult({ request, projection: nextProjection });
          }
        })
        .catch((error: unknown) => {
          if (controller.signal.aborted) return;
          setLoadError(error instanceof Error ? error.message : "Failed to load Library.");
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    }

    return () => {
      controller.abort();
      activeRequest.current = null;
    };
  }, [request, showPersonalFacts]);

  const hasMoreImages = projection?.sources.some((source) => source.nextOffset !== undefined);
  const imagePageError = unexpectedPageError || projection?.sources.some(
    (source) => source.nextOffset !== undefined && source.status === "failed"
  );
  const canRetryInitialLoad = !showPersonalFacts && !loading && (
    loadError || (projection?.completeness.failedSources.length && !imagePageError)
  );

  const loadMoreImages = React.useCallback(async () => {
    const active = activeRequest.current;
    if (!active || active.request !== request || getAuthState() !== request.auth) {
      return null;
    }
    if (active.pageRequest) return active.pageRequest;
    if (active.projection !== projection) return active.projection;
    if (!projection || !hasMoreImages) return null;

    const { controller } = active;
    setLoadingMore(true);
    setUnexpectedPageError(false);

    // The grid observer, viewer prefetch, and an explicit Next can share a page.
    active.pageRequest = loadNextLibraryImagePage(projection, undefined, controller.signal)
      .then((nextProjection) => {
        if (controller.signal.aborted || getAuthState() !== request.auth) return null;
        active.projection = nextProjection;
        setResult({ request, projection: nextProjection });
        return nextProjection;
      })
      .catch(() => {
        if (!controller.signal.aborted) setUnexpectedPageError(true);
        return null;
      })
      .finally(() => {
        active.pageRequest = null;
        if (activeRequest.current === active) setLoadingMore(false);
      });
    return active.pageRequest;
  }, [hasMoreImages, projection, request]);

  useEffect(() => {
    const target = loadMoreButton.current;
    const root = scrollRoot.current;
    if (!target || !root || loadingMore || imagePageError ||
        typeof IntersectionObserver === "undefined") return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) void loadMoreImages();
      },
      { root, rootMargin: "0px 0px 320px" }
    );
    observer.observe(target);
    return () => observer.disconnect();
  }, [imagePageError, loadMoreImages, loadingMore]);

  const resources = projection?.resources ?? [];
  const images = useMemo(
    () =>
      resources
        .filter((resource) => resource.resourceType === "image")
        .map(toGalleryItem),
    [resources]
  );
  const documents = useMemo(
    () =>
      resources
        .filter((resource) => resource.resourceType === "document")
        .map(toDocumentLike),
    [resources]
  );

  const selectedId = viewerSelection?.request === request ? viewerSelection.id : null;
  const viewerIndex = selectedId === null ? -1 : images.findIndex((image) => image.id === selectedId);
  const viewerOpen = viewerIndex >= 0;
  const viewerImages = useMemo(() => {
    if (!viewerOpen) return [];
    return images.map((image) => ({
      id: image.id ?? "",
      src_url: normalizeMediaUrl(image.src),
      title: image.prompt,
    }));
  }, [images, viewerOpen]);

  useEffect(() => {
    if (viewerIndex >= 0 && viewerIndex >= images.length - 4 && hasMoreImages && !imagePageError) {
      void loadMoreImages();
    }
  }, [hasMoreImages, imagePageError, images.length, loadMoreImages, viewerIndex]);

  const openImage = React.useCallback((item: GalleryItem) => {
    if (!item.id || !item.src) return;
    setViewerSelection({ request, id: item.id, zoom: 100 });
  }, [request]);

  const advanceAfterPage = async () => {
    const fromId = selectedId;
    if (fromId === null) return;
    const nextProjection = await loadMoreImages();
    if (!nextProjection) return;

    const nextImages = nextProjection.resources.filter((resource) => resource.resourceType === "image");
    const previousIndex = nextImages.findIndex((resource) => resource.presentationKey === fromId);
    const nextImage = previousIndex === -1 ? undefined : nextImages[previousIndex + 1];
    if (nextImage) {
      setViewerSelection((current) =>
        current?.request === request && current.id === fromId
          ? { request, id: nextImage.presentationKey, zoom: 100 }
          : current
      );
    }
  };

  const openDocument = (doc: DocumentLike) => {
    requestWorkspaceOpen(
      { doc, source: "documents", targetView: "documents" },
      { source: "documents", targetView: "documents" }
    );
  };

  const deleteDocument = (doc: DocumentLike) => {
    onDeleteDocument?.(doc);
    requestRefresh();
  };

  const imagePagination = hasMoreImages && (
    <button
      ref={loadMoreButton}
      type="button"
      className="mx-auto my-3 block rounded-full border border-[var(--panel-border)] px-4 py-2 text-sm disabled:opacity-60"
      disabled={loadingMore}
      onClick={() => void loadMoreImages()}
    >
      {loadingMore ? "Loading more images…" : imagePageError ? "Retry loading images" : "Load more images"}
    </button>
  );

  const imageCount = images.length > 0 && (
    <span className="ml-2 text-xs font-normal text-[var(--muted)]" data-testid="library-image-count">
      {images.length.toLocaleString()} images{hasMoreImages ? " loaded" : ""}
    </span>
  );

  const renderImageSurface = () => (
    <section
      aria-labelledby="library-images-heading"
      data-testid="library-images-surface"
      className="flex min-h-0 flex-1 flex-col gap-[var(--shell-gap)]"
    >
      <h2 id="library-images-heading" className="text-base font-semibold">
        Images {imageCount}
      </h2>
      {images.length > 0 || hasMoreImages ? (
        <div
          ref={scrollRoot}
          tabIndex={0}
          role="region"
          aria-label="Library image grid"
          className="min-h-0 flex-1 overflow-auto"
          onDrop={uploader.onDrop}
          onDragOver={uploader.onDragOver}
        >
          <GalleryGrid
            items={images}
            onOpen={openImage}
            onDelete={requestRefresh}
          />
          {imagePagination}
        </div>
      ) : projection?.completeness.complete && (
        <div
          className="flex min-h-[12rem] flex-1 items-center justify-center text-sm"
          style={{ color: "var(--muted)" }}
        >
          No images yet. Upload or generate an image to get started.
        </div>
      )}
      <div
        className="flex shrink-0 items-center gap-2 border-t pt-3 text-xs"
        style={{ borderColor: "var(--panel-border)", color: "var(--muted)" }}
      >
        <span>Drag & drop images here, or</span>
        <button type="button" className="underline" onClick={uploader.pick}>
          choose files
        </button>
      </div>
    </section>
  );

  const renderAllSurface = () => (
    <div
      ref={scrollRoot}
      className="flex min-h-0 flex-1 flex-col gap-[var(--shell-gap)] overflow-auto"
      data-library-scroll=""
      data-testid="library-all-surface"
    >
      <SavedWidgetLibrary />
      {(images.length > 0 || hasMoreImages) && (
        <section aria-labelledby="library-all-images-heading">
          <h2 id="library-all-images-heading" className="mb-2 text-base font-semibold">
            Images {imageCount}
          </h2>
          <GalleryGrid
            items={images}
            onOpen={openImage}
            onDelete={requestRefresh}
          />
          {imagePagination}
        </section>
      )}
      {documents.length > 0 && (
        <section aria-labelledby="library-all-documents-heading">
          <h2 id="library-all-documents-heading" className="mb-2 text-base font-semibold">
            Documents
          </h2>
          <div className="grid min-w-0 grid-cols-[repeat(auto-fill,minmax(132px,1fr))] gap-[var(--shell-gap)]">
            {documents.map((doc, index) => (
              <SpacesEntry
                doc={doc}
                onOpen={openInSpaces}
                key={resources.filter((resource) => resource.resourceType === "document")[index]?.presentationKey ?? doc.id ?? index}
              >
                {(items) => (
                  <DocumentTile
                    file={{
                      id: doc.id,
                      name: doc.name ?? doc.title,
                      ext: doc.ext,
                      structured: doc.mime_type === STRUCTURED_MIME,
                      src_url: doc.src_url,
                      srcUrl: doc.srcUrl,
                      src: doc.src,
                      url: doc.url,
                      type: doc.type,
                      artifactType: doc.artifactType,
                      provenanceLabel: doc.sourceTag ?? undefined,
                    }}
                    onClick={() => openDocument(doc)}
                    onDeleted={() => deleteDocument(doc)}
                    contextMenuItems={[
                      ...items,
                      ...(onOpenInThread
                        ? [{ label: "Open in Thread", onSelect: () => onOpenInThread(doc) }]
                        : []),
                    ]}
                  />
                )}
              </SpacesEntry>
            ))}
          </div>
        </section>
      )}
      {projection?.completeness.complete && images.length === 0 && documents.length === 0 && (
        <div
          className="flex min-h-[12rem] items-center justify-center text-sm"
          style={{ color: "var(--muted)" }}
        >
          No resources in this scope yet.
        </div>
      )}
      <div
        className="flex shrink-0 items-center gap-2 border-t pt-3 text-xs"
        style={{ borderColor: "var(--panel-border)", color: "var(--muted)" }}
      >
        <span>Drag & drop files here, or</span>
        <button type="button" className="underline" onClick={uploader.pick}>
          choose files
        </button>
      </div>
    </div>
  );

  return (
    <section
      className="flex h-full min-h-0 w-full flex-col gap-[var(--shell-gap)] p-[var(--card-pad)]"
      data-testid="library-view"
      data-library-filter={showPersonalFacts ? "personalFacts" : filter}
    >
      <header className="flex shrink-0 flex-wrap items-center justify-between gap-[var(--shell-gap)]">
        <div>
          <h1 className="text-lg font-semibold">Library</h1>
          <p className="text-xs" style={{ color: "var(--muted)" }}>
            {showPersonalFacts
              ? "Review the personal knowledge Guardian is authorized to use"
              : "Authorized resources in the selected scope"}
          </p>
        </div>
        <div
          role="tablist"
          aria-label="Library filters"
          className="flex flex-wrap gap-2"
        >
          {LIBRARY_FILTERS.map((candidate) => {
            const selected = candidate === filter;
            return (
              <button
                key={candidate}
                type="button"
                role="tab"
                aria-selected={selected && !showPersonalFacts}
                aria-controls="library-filter-panel"
                data-testid={`library-filter-${candidate}`}
                className="rounded-full border px-3 py-1 text-xs"
                style={{
                  borderColor: selected
                    ? "var(--accent-strong)"
                    : "var(--panel-border)",
                  color: "var(--text)",
                  opacity: candidate === "widgets" ? 0.8 : 1,
                }}
                onClick={() => {
                  setFilter(candidate);
                  setShowPersonalFacts(false);
                }}
              >
                {LIBRARY_FILTER_LABELS[candidate]}
              </button>
            );
          })}
          <button
            type="button"
            role="tab"
            aria-selected={showPersonalFacts}
            aria-controls="library-filter-panel"
            data-testid="library-filter-personalFacts"
            className="rounded-full border px-3 py-1 text-xs"
            style={{
              borderColor: showPersonalFacts ? "var(--accent-strong)" : "var(--panel-border)",
              color: "var(--text)",
            }}
            onClick={() => setShowPersonalFacts(true)}
          >
            Personal Facts
          </button>
        </div>
      </header>

      {!showPersonalFacts && loading && (
        <div role="status" aria-live="polite" data-testid="library-loading">
          Loading Library…
        </div>
      )}
      {!showPersonalFacts && loadError && (
        <div role="alert" data-testid="library-load-error">
          {loadError}
        </div>
      )}
      {!showPersonalFacts && projection && <ProjectionStatus projection={projection} />}
      {canRetryInitialLoad ? (
        <button
          type="button"
          className="self-start rounded-full border border-[var(--panel-border)] px-4 py-2 text-sm"
          onClick={requestRefresh}
        >
          Retry loading Library
        </button>
      ) : null}

      <div
        ref={panel}
        tabIndex={-1}
        id="library-filter-panel"
        role="tabpanel"
        aria-label={showPersonalFacts ? "Personal Facts" : LIBRARY_FILTER_LABELS[filter]}
        className="flex min-h-0 flex-1 flex-col overflow-hidden"
      >
        {showPersonalFacts ? (
          <div className="min-h-0 flex-1 overflow-y-auto" data-testid="library-personal-facts-surface">
            <PersonalFactsPanel />
          </div>
        ) : filter === "widgets" ? (
          <SavedWidgetLibrary />
        ) : filter === "documents" ? (
          <DocumentsView
            documents={documents}
            extColors={extColors}
            onOpenInSpaces={openInSpaces}
            onOpenInThread={onOpenInThread}
            onDeleteDocument={deleteDocument}
            projectId={scope.projectId}
            threadId={scope.threadId}
            loading={loading}
            error={loadError}
          />
        ) : filter === "images" ? (
          renderImageSurface()
        ) : (
          renderAllSurface()
        )}
      </div>
      {viewerOpen && (
        <WorkspaceImageViewerModal
          image={viewerImages[viewerIndex]}
          zoom={viewerSelection?.zoom ?? 100}
          onZoomChange={(zoom) => setViewerSelection((current) =>
            current?.request === request && current.id === selectedId
              ? { ...current, zoom }
              : current
          )}
          onClose={() => setViewerSelection(null)}
          navigation={{
            images: viewerImages,
            index: viewerIndex,
            onSelect: (index) => {
              const id = viewerImages[index]?.id;
              if (!id || id === selectedId) return;
              setViewerSelection({ request, id, zoom: 100 });
            },
            onLoadMore: hasMoreImages ? () => void advanceAfterPage() : undefined,
            loadingMore,
            loadError: imagePageError,
            onUseInChat: onImageSelect ? () => {
              onImageSelect(images[viewerIndex].prompt);
              setViewerSelection(null);
            } : undefined,
          }}
        />
      )}
    </section>
  );
}
