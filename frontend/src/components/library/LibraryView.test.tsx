import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi, afterEach, beforeEach } from "vitest";
import type { GalleryItem } from "@/components/gallery/GalleryView";
import LibraryView from "@/components/library/LibraryView";
import type { LibraryResourceProjection } from "@/components/library/libraryResourceProjection";
import { STRUCTURED_MIME } from "@/features/workspace/structuredDocument";

const buildProjection = vi.fn();
const loadNextPage = vi.fn();
vi.mock("@/components/library/SavedWidgets", () => ({ SavedWidgetLibrary: () => <div data-testid="saved-widget-library">Saved widgets</div> }));
vi.mock("@/components/library/libraryResourceProjection", async () => {
  const actual = await vi.importActual<typeof import("@/components/library/libraryResourceProjection")>(
    "@/components/library/libraryResourceProjection"
  );
  return {
    ...actual,
    buildLibraryResourceProjection: (...args: unknown[]) => buildProjection(...args),
    loadNextLibraryImagePage: (...args: unknown[]) => loadNextPage(...args),
  };
});
vi.mock("@/hooks/useUploader", () => ({
  default: () => ({
    onDrop: vi.fn(),
    onDragOver: vi.fn(),
    pick: vi.fn(),
  }),
}));
vi.mock("@/components/documents/DocumentsView", () => ({
  default: () => <div data-testid="documents-view-mock">Documents mode</div>,
}));
vi.mock("@/features/settings/components/PersonalFactsPanel", () => ({
  default: () => <div data-testid="personal-facts-panel-mock">Personal facts lifecycle</div>,
}));
vi.mock("@/components/documents/DocumentTile", () => ({
  default: () => <div data-testid="document-tile-mock">Document tile</div>,
}));
vi.mock("@/components/gallery/GalleryGrid", () => ({
  default: ({ items, onOpen }: { items: GalleryItem[]; onOpen: (item: GalleryItem) => void }) => (
    <div data-testid="gallery-grid-mock">
      {items.length} images
      {items.map((item, index) => (
        <button key={item.id} type="button" onClick={() => onOpen(item)}>
          Open tile {index + 1}
        </button>
      ))}
    </div>
  ),
}));

const extColors = {
  pdf: "#ef4444",
  doc: "#0ea5e9",
  md: "#6366f1",
  png: "#06b6d4",
  sketch: "#f59e0b",
  txt: "#06b6d4",
  docx: "#2563eb",
  jpeg: "#d946ef",
  codex: "#22c55e",
};

const scope = { kind: "project" as const, projectId: 7, threadId: null };
const image = {
  presentationKey: "uploaded_image:img-1",
  sourceFamily: "uploaded_image" as const,
  sourceId: "img-1",
  resourceType: "image" as const,
  origin: "uploaded" as const,
  title: "one.png",
  sourceTag: null,
  srcUrl: "/media/images/one.png",
  mimeType: "image/png",
  filename: "one.png",
  projectId: 7,
  threadIds: [],
  createdAt: null,
  raw: {},
};
const document = {
  presentationKey: "uploaded_document:doc-1",
  sourceFamily: "uploaded_document" as const,
  sourceId: "doc-1",
  resourceType: "document" as const,
  origin: "imported" as const,
  title: "notes.pdf",
  sourceTag: "imported",
  srcUrl: null,
  mimeType: "application/pdf",
  filename: "notes.pdf",
  projectId: 7,
  threadIds: [],
  createdAt: null,
  raw: {},
};

function projection(filter: LibraryResourceProjection["filter"]): LibraryResourceProjection {
  return {
    filter,
    scope,
    resources: filter === "images" ? [image] : filter === "documents" ? [document] : filter === "widgets" ? [] : [image, document],
    sources: [],
    completeness: filter === "widgets"
      ? {
          complete: false,
          coverage: "unavailable",
          detail: "No authoritative Widget backing record, persistence, or versioned listing mechanism exists yet.",
          incompleteSources: [],
          boundedSources: [],
          failedSources: [],
          uncertainSources: [],
        }
      : {
          complete: true,
          coverage: "known",
          detail: "All contributing source(s) reported proven coverage.",
          incompleteSources: [],
          boundedSources: [],
          failedSources: [],
          uncertainSources: [],
        },
    widgetDiscovery: { available: false, reason: "unavailable" },
    rejected: [],
  };
}

function withMoreImages(filter: "all" | "images" = "all"): LibraryResourceProjection {
  return {
    ...projection(filter),
    sources: [{
      source: "uploaded_image",
      families: ["uploaded_image"],
      status: "more",
      nextOffset: 100,
      limit: 100,
      returnedCount: 1,
      reportedCount: 1,
      rejectedCount: 0,
      detail: null,
      error: null,
    }],
    completeness: {
      ...projection(filter).completeness,
      complete: false,
      incompleteSources: ["uploaded_image"],
    },
  };
}

function withSecondImage(filter: "all" | "images"): LibraryResourceProjection {
  const last = projection(filter);
  return {
    ...last,
    resources: [...last.resources, { ...image, presentationKey: "uploaded_image:img-2" }],
  };
}

describe("LibraryView", () => {
  beforeEach(() => {
    buildProjection.mockReset();
    loadNextPage.mockReset();
    buildProjection.mockImplementation(({ filter }: { filter: LibraryResourceProjection["filter"] }) =>
      Promise.resolve(projection(filter))
    );
  });

  afterEach(() => vi.unstubAllGlobals());

  it("opens only a structured upload and preserves the Library origin", async () => {
    const onOpen = vi.fn();
    const native = { ...document, mimeType: STRUCTURED_MIME, raw: { mime_type: STRUCTURED_MIME } };
    buildProjection.mockResolvedValue({
      ...projection("all"),
      resources: [
        native,
        { ...native, presentationKey: "generated_document:doc-1", sourceFamily: "generated_document" },
        { ...document, presentationKey: "uploaded_document:ordinary", sourceId: "ordinary" },
      ],
    });
    const { rerender } = render(<LibraryView scope={scope} extColors={extColors} onOpenInSpaces={onOpen} />);
    const button = await screen.findByRole("button", { name: "Open in Spaces" });
    const scroller = screen.getByTestId("library-all-surface");
    scroller.scrollTop = 91;
    fireEvent.click(button);
    const origin = { id: "doc-1", filter: "all" as const, scrollTop: 91, fromMenu: false };
    expect(onOpen).toHaveBeenCalledWith(origin);
    scroller.scrollTop = 0;
    const restored = vi.fn();
    rerender(<LibraryView scope={scope} extColors={extColors} onOpenInSpaces={onOpen}
      focusOrigin={origin} onFocusReturned={restored} />);
    expect(button).toHaveFocus();
    expect(scroller.scrollTop).toBe(91);
    expect(restored).toHaveBeenCalledOnce();
    expect(screen.getByTestId("library-filter-all")).toHaveAttribute("aria-selected", "true");
  });

  it("retries a failed initial load in the selected filter without showing a false empty state", async () => {
    const failed = projection("images");
    let finish: (result: LibraryResourceProjection) => void = () => {};
    buildProjection.mockResolvedValueOnce(projection("all"));
    buildProjection.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve; }));
    render(<LibraryView scope={scope} extColors={extColors} />);
    await screen.findByRole("button", { name: "Open tile 1" });

    fireEvent.click(screen.getByRole("tab", { name: "Images" }));
    expect(screen.getByRole("tab", { name: "Images" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Loading Library…")).toBeInTheDocument();
    expect(screen.queryByText(/No images yet/)).toBeNull();

    await act(async () => finish({
      ...failed,
      resources: [],
      completeness: {
        ...failed.completeness,
        complete: false,
        detail: "uploaded_image: request timed out",
        incompleteSources: ["uploaded_image"],
        failedSources: ["uploaded_image"],
      },
    }));
    expect(screen.queryByText(/No images yet/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Retry loading Library" }));
    expect(await screen.findByRole("button", { name: "Open tile 1" })).toBeInTheDocument();
    expect(buildProjection).toHaveBeenLastCalledWith(expect.objectContaining({ filter: "images", scope }));
  });

  it.each(["all", "images"] as const)("appends images in %s as the next-page control enters view", async (filter) => {
    let enterViewport: IntersectionObserverCallback | undefined;
    const observe = vi.fn();
    vi.stubGlobal("IntersectionObserver", vi.fn(function (callback: IntersectionObserverCallback) {
      enterViewport = callback;
      return { observe, disconnect: vi.fn() };
    }));
    buildProjection.mockImplementation(({ filter: active }) => Promise.resolve(withMoreImages(active)));
    loadNextPage.mockResolvedValue(withSecondImage(filter));
    render(<LibraryView scope={scope} extColors={extColors} />);
    if (filter === "images") fireEvent.click(screen.getByRole("tab", { name: "Images" }));
    const button = await screen.findByRole("button", { name: "Load more images" });
    expect(screen.queryByTestId("library-incomplete")).toBeNull();
    await waitFor(() => expect(observe).toHaveBeenCalledWith(button));
    const entries = [{ isIntersecting: true }] as IntersectionObserverEntry[];
    act(() => {
      enterViewport?.(entries, {} as IntersectionObserver);
      enterViewport?.(entries, {} as IntersectionObserver);
    });
    await waitFor(() => expect(screen.getByTestId("gallery-grid-mock")).toHaveTextContent("2 images"));
    expect(loadNextPage).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: "Load more images" })).toBeNull();
  });

  it("ignores an old page after the selected Project changes", async () => {
    let finish: ((result: LibraryResourceProjection) => void) | undefined;
    buildProjection.mockResolvedValueOnce(withMoreImages());
    loadNextPage.mockImplementation(() => new Promise((resolve) => { finish = resolve; }));
    const { rerender } = render(<LibraryView scope={scope} extColors={extColors} />);
    fireEvent.click(await screen.findByRole("button", { name: "Load more images" }));
    const nextScope = { ...scope, projectId: 9 };
    rerender(<LibraryView scope={nextScope} extColors={extColors} />);
    await waitFor(() => expect(buildProjection).toHaveBeenLastCalledWith(expect.objectContaining({ scope: nextScope })));
    await act(async () => { finish?.(withSecondImage("all")); });
    expect(screen.getByTestId("gallery-grid-mock")).toHaveTextContent("1 images");
    expect(loadNextPage.mock.calls[0][2].aborted).toBe(true);
  });

  it("opens a scoped filmstrip and browses or zooms without closing it", async () => {
    const images = withSecondImage("images");
    buildProjection.mockResolvedValueOnce({
      ...images,
      filter: "all",
      resources: [image, { ...image, presentationKey: "uploaded_image:img-2", title: "two.png", srcUrl: "/media/images/two.png" }],
    });
    const onImageSelect = vi.fn();
    render(<LibraryView scope={scope} extColors={extColors} onImageSelect={onImageSelect} />);
    const firstTile = await screen.findByRole("button", { name: "Open tile 1" });
    fireEvent.click(firstTile);
    const dialog = screen.getByRole("dialog", { name: "one.png" });
    expect(onImageSelect).not.toHaveBeenCalled();
    const strip = within(dialog).getByRole("group", { name: "Image filmstrip" });
    expect(within(strip).getByRole("button", { name: /image 1/i })).toHaveAttribute("aria-current", "true");

    fireEvent.wheel(strip, { deltaY: 80 });
    expect(screen.getByRole("dialog", { name: "two.png" })).toBe(dialog);
    fireEvent.click(within(dialog).getByRole("button", { name: "Zoom in" }));
    expect(within(dialog).getByTestId("workspace-image-zoom")).toHaveTextContent("125%");
    fireEvent.keyDown(dialog, { key: "ArrowLeft" });
    expect(screen.getByRole("dialog", { name: "one.png" })).toBe(dialog);
    expect(within(dialog).getByTestId("workspace-image-zoom")).toHaveTextContent("100%");
    fireEvent.click(within(strip).getByRole("button", { name: /image 2/i }));
    expect(screen.getByRole("dialog", { name: "two.png" })).toBe(dialog);

    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("honors Next at the page boundary while prefetch is still running", async () => {
    const firstPage = withMoreImages();
    const secondImage = {
      ...image,
      presentationKey: "uploaded_image:img-2",
      title: "two.png",
      srcUrl: "/media/images/two.png",
    };
    buildProjection.mockResolvedValueOnce(firstPage);
    let finishPage!: (value: LibraryResourceProjection) => void;
    loadNextPage.mockImplementationOnce(() => new Promise((resolve) => {
      finishPage = resolve;
    }));

    render(<LibraryView scope={scope} extColors={extColors} />);
    fireEvent.click(await screen.findByRole("button", { name: "Open tile 1" }));
    const dialog = screen.getByRole("dialog", { name: "one.png" });
    await waitFor(() => expect(loadNextPage).toHaveBeenCalledTimes(1));
    const next = within(dialog).getByRole("button", { name: "Next image" });
    expect(next).toBeEnabled();
    fireEvent.click(next);
    fireEvent.click(next);
    expect(within(dialog).getByText("Loading more images…")).toHaveAttribute("role", "status");
    expect(loadNextPage).toHaveBeenCalledTimes(1);

    await act(async () => finishPage({
      ...projection("all"),
      resources: [...firstPage.resources, secondImage],
    }));
    expect(screen.getByRole("dialog", { name: "two.png" })).toBe(dialog);
    expect(within(dialog).getByRole("button", { name: /Image 2/ })).toHaveAttribute("aria-current", "true");
    expect(next).toBeDisabled();
  });

  it("renders the approved four filters as accessible tabs", async () => {
    render(<LibraryView scope={scope} extColors={extColors} />);
    await waitFor(() => expect(screen.getByTestId("library-filter-all")).toHaveAttribute("aria-selected", "true"));
    expect(screen.getByRole("tab", { name: "All" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Images" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Documents" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Widgets" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Personal Facts" })).toBeInTheDocument();
  });

  it("keeps personal facts outside the project resource projection and restores its prior filter", async () => {
    render(<LibraryView scope={scope} extColors={extColors} />);
    await screen.findByTestId("gallery-grid-mock");
    buildProjection.mockClear();

    fireEvent.click(screen.getByRole("tab", { name: "Personal Facts" }));
    expect(screen.getByTestId("library-personal-facts-surface")).toBeInTheDocument();
    expect(screen.getByTestId("personal-facts-panel-mock")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Personal Facts" })).toHaveAttribute("aria-selected", "true");
    expect(buildProjection).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("tab", { name: "Documents" }));
    await waitFor(() => expect(buildProjection).toHaveBeenCalledWith(expect.objectContaining({ filter: "documents", scope })));
    expect(screen.queryByTestId("personal-facts-panel-mock")).not.toBeInTheDocument();
  });

  it("opens personal facts when requested from Settings without loading project resources", async () => {
    render(<LibraryView scope={scope} extColors={extColors} personalFactsOpenRequest={1} />);
    expect(await screen.findByTestId("personal-facts-panel-mock")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Personal Facts" })).toHaveAttribute("aria-selected", "true");
    expect(buildProjection).not.toHaveBeenCalled();
  });

  it("restores a Spaces origin on remount instead of replaying an older Personal Facts request", async () => {
    const restored = vi.fn();
    const native = { ...document, mimeType: STRUCTURED_MIME, raw: { mime_type: STRUCTURED_MIME } };
    buildProjection.mockResolvedValue({ ...projection("all"), resources: [native] });
    const origin = { id: "doc-1", filter: "all" as const, scrollTop: 91, fromMenu: false };
    const { rerender } = render(<LibraryView scope={scope} extColors={extColors}
      personalFactsOpenRequest={1} focusOrigin={origin} onFocusReturned={restored} onOpenInSpaces={vi.fn()} />);
    const trigger = await screen.findByRole("button", { name: "Open in Spaces" });
    await waitFor(() => expect(trigger).toHaveFocus());
    expect(restored).toHaveBeenCalledOnce();
    expect(screen.queryByTestId("personal-facts-panel-mock")).not.toBeInTheDocument();
    rerender(<LibraryView scope={scope} extColors={extColors} personalFactsOpenRequest={1} />);
    expect(screen.queryByTestId("personal-facts-panel-mock")).not.toBeInTheDocument();
    rerender(<LibraryView scope={scope} extColors={extColors} personalFactsOpenRequest={2} />);
    expect(await screen.findByTestId("personal-facts-panel-mock")).toBeInTheDocument();
  });

  it("changes the projection filter and renders the matching presentation surface", async () => {
    render(<LibraryView scope={scope} extColors={extColors} />);
    await waitFor(() => expect(screen.getByTestId("gallery-grid-mock")).toHaveTextContent("1 images"));
    fireEvent.click(screen.getByRole("tab", { name: "Documents" }));
    await waitFor(() => expect(buildProjection).toHaveBeenLastCalledWith(expect.objectContaining({ filter: "documents" })));
    expect(screen.getByTestId("documents-view-mock")).toBeInTheDocument();
  });

  it("opens the authoritative saved-widget surface without reading image or document sources", async () => {
    render(<LibraryView scope={scope} extColors={extColors} />);
    await waitFor(() => screen.getByRole("tab", { name: "Widgets" }));
    fireEvent.click(screen.getByRole("tab", { name: "Widgets" }));
    await waitFor(() => expect(screen.getByTestId("saved-widget-library")).toBeInTheDocument());
    expect(buildProjection).not.toHaveBeenCalledWith(expect.objectContaining({ filter: "widgets" }));
  });
});
