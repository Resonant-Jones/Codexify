import * as React from "react";
import clsx from "clsx";
import { BookOpen, FileText } from "lucide-react";
import TileShell from "@/components/surface/TileShell";
import { DocumentEmbeddingStatusBadge } from "@/components/documents/documentEmbeddingStatus";
import {
  deleteAsset,
  downloadAsset,
  notifyAssetActionError,
  resolveAssetDownloadUrl,
} from "@/lib/assetActions";
import { ExtColors } from "@/types/ui";

export type DocumentFile = {
  id?: string;
  name: string;
  ext?: string;
  thumb?: string;
  src_url?: string;
  srcUrl?: string;
  src?: string;
  url?: string;
  type?: "file" | "codex_entry";
  artifactType?: "uploaded" | "generated";
  provenanceLabel?: string;
  structured?: boolean;
  embeddingStatus?: string;
  embeddingError?: string;
};

type Props = {
  file: DocumentFile;
  onClick?: () => void;
  onDeleted?: (file: DocumentFile) => void;
  contextMenuItems?: Array<{
    label: string;
    onSelect: () => void | Promise<void>;
    destructive?: boolean;
  }>;
  className?: string;
};

function hexToRgb(hex: string) {
  const n = hex.replace("#", "");
  const v = n.length === 3 ? n.split("").map((c) => c + c).join("") : n;
  const num = parseInt(v, 16);
  return { r: (num >> 16) & 255, g: (num >> 8) & 255, b: num & 255 };
}

function relativeLuminance(hex: string) {
  const { r, g, b } = hexToRgb(hex);
  const srgb = (c: number) => {
    const channel = c / 255;
    return channel <= 0.03928 ? channel / 12.92 : Math.pow((channel + 0.055) / 1.055, 2.4);
  };
  const R = srgb(r);
  const G = srgb(g);
  const B = srgb(b);
  return 0.2126 * R + 0.7152 * G + 0.0722 * B;
}

function contrastRatio(a: string, b: string) {
  const L1 = relativeLuminance(a);
  const L2 = relativeLuminance(b);
  const [hi, lo] = L1 >= L2 ? [L1, L2] : [L2, L1];
  return (hi + 0.05) / (lo + 0.05);
}

function getExt(name: string): string {
  const m = name.match(/\.([^.]+)$/);
  return m ? m[1].toLowerCase() : "";
}

function splitDocumentLabel(name: string, providedExt?: string) {
  const normalizedName = name.trim() || "Untitled";
  const normalizedExt = (providedExt || getExt(normalizedName) || "")
    .replace(/^\./, "")
    .toLowerCase();

  if (!normalizedExt) {
    return { baseName: normalizedName, extLabel: "" };
  }

  const suffix = `.${normalizedExt}`;
  const baseName = normalizedName.toLowerCase().endsWith(suffix)
    ? normalizedName.slice(0, normalizedName.length - suffix.length)
    : normalizedName;

  return {
    baseName: baseName || normalizedName,
    extLabel: normalizedExt,
  };
}

function readExtColors(): Record<string, string> {
  const defaults: ExtColors = {
    pdf: "#ef4444",
    md: "#6366f1",
    txt: "#06b6d4",
    sketch: "#f59e0b",
    doc: "#0ea5e9",
    docx: "#2563eb",
    jpeg: "#d946ef",
    png: "#06b6d4",
    codex: "#22c55e",
  };
  if (typeof window === "undefined") return defaults;
  try {
    const raw = localStorage.getItem("cfy.extColors");
    const parsed = raw ? JSON.parse(raw) : {};
    return { ...defaults, ...parsed };
  } catch {
    return defaults;
  }
}

export default function DocumentTile({
  file,
  onClick,
  onDeleted,
  contextMenuItems: extraContextMenuItems,
  className,
}: Props) {
  const extColors = React.useMemo(readExtColors, []);
  const fileName = file?.name || "Untitled";
  const ext = (file?.ext || getExt(fileName) || "").toLowerCase();
  const { baseName, extLabel } = React.useMemo(
    () => file.structured ? { baseName: fileName, extLabel: "" } : splitDocumentLabel(fileName, ext),
    [ext, fileName, file.structured]
  );
  const fileType = file?.type === "codex_entry" ? "codex_entry" : "file";
  const artifactType = file?.artifactType || "uploaded";
  const bannerColor = extColors[ext] || "#6B7280"; // fallback gray
  const onColor = contrastRatio(bannerColor, "#ffffff") >= 4.5 ? "#ffffff" : "#111827";
  const Icon = ext === "codex" ? BookOpen : FileText;
  const [isDeleted, setIsDeleted] = React.useState(false);
  const downloadUrl = React.useMemo(
    () =>
      resolveAssetDownloadUrl(
        file?.src_url || file?.srcUrl || file?.src || file?.url
      ),
    [file]
  );
  const canDownload =
    fileType !== "codex_entry" && artifactType !== "generated" && !!downloadUrl;
  const canDelete =
    fileType !== "codex_entry" &&
    artifactType !== "generated" &&
    typeof file?.id === "string" &&
    file.id.trim().length > 0;

  const emitDeletedEvent = React.useCallback(() => {
    if (typeof window === "undefined") return;
    const title = fileName.replace(/\.[^./\\]+$/, "") || fileName;
    try {
      window.dispatchEvent(
        new CustomEvent("cfy:documents:delete", {
          detail: {
            doc: {
              id: file.id,
              name: fileName,
              title,
              ext: ext || getExt(fileName),
              type: "file",
              src_url: file?.src_url || file?.srcUrl || file?.src || file?.url,
            },
          },
        })
      );
    } catch {
      // Ignore event transport failures.
    }
  }, [ext, file.id, file?.src, file?.srcUrl, file?.src_url, file?.url, fileName]);

  const handleDownload = React.useCallback(async () => {
    if (!canDownload) return;
    try {
      await downloadAsset({ url: downloadUrl, filename: fileName });
    } catch {
      notifyAssetActionError("download", "document");
    }
  }, [canDownload, downloadUrl, fileName]);

  const handleDelete = React.useCallback(async () => {
    if (!canDelete) return;
    if (typeof window !== "undefined") {
      const confirmed = window.confirm(`Delete "${fileName}"? This removes it from your asset views.`);
      if (!confirmed) return;
    }
    try {
      await deleteAsset({ kind: "document", id: file.id! });
      setIsDeleted(true);
      emitDeletedEvent();
      onDeleted?.(file);
    } catch {
      notifyAssetActionError("delete", "document");
    }
  }, [canDelete, emitDeletedEvent, file, file.id, fileName, onDeleted]);

  const contextMenuItems = React.useMemo(
    () => [
      ...(extraContextMenuItems ?? []),
      ...(canDownload ? [{ label: "Download", onSelect: handleDownload }] : []),
      ...(canDelete
        ? [{ label: "Delete", onSelect: handleDelete, destructive: true }]
        : []),
    ],
    [canDelete, canDownload, extraContextMenuItems, handleDelete, handleDownload]
  );

  if (isDeleted) return null;

  const content = (
    <div
      className="relative grid h-full w-full min-w-0"
      data-slot="document-tile"
      style={{ gridTemplateRows: "minmax(0, 1fr) 28px 30px" }}
    >
      {file?.thumb ? (
        <>
          <img src={file.thumb} alt={fileName} className="absolute inset-0 h-full w-full object-cover" />
          <div
            aria-hidden="true"
            className="absolute inset-0 bg-gradient-to-b from-black/5 via-transparent to-black/25"
          />
        </>
      ) : (
        <div
          aria-hidden="true"
          className="absolute inset-0"
          style={{
            background: `linear-gradient(180deg, color-mix(in oklab, ${bannerColor} 14%, var(--panel-bg, #111827)) 0%, color-mix(in oklab, ${bannerColor} 5%, var(--panel-bg, #111827)) 100%)`,
          }}
        />
      )}
      <div
        className="relative flex min-h-0 min-w-0 flex-col items-center justify-center gap-1 overflow-hidden px-2"
        data-slot="document-tile-identity"
      >
        {file?.embeddingStatus ? (
          <div
            className="codexifyDocumentTileStatusWrap flex w-full min-w-0 shrink-0 justify-center"
            data-slot="document-tile-status-wrap"
          >
            <DocumentEmbeddingStatusBadge
              status={file?.embeddingStatus}
              embeddingError={file?.embeddingError}
              className="codexifyDocumentTileStatus py-0.5! leading-none"
            />
          </div>
        ) : null}
        <div
          className="flex h-7 w-7 shrink-0 items-center justify-center border"
          data-slot="document-tile-icon"
          style={{
            borderRadius: "calc(var(--tile-radius) - 6px)",
            background: "color-mix(in oklab, var(--panel-bg, #111827) 80%, white 20%)",
            borderColor:
              "color-mix(in oklab, var(--panel-border, rgba(255,255,255,0.12)) 72%, transparent)",
          }}
        >
          <Icon className="h-5 w-5 shrink-0" style={{ color: bannerColor }} />
        </div>
      </div>
      <div
        className="relative flex min-h-0 min-w-0 items-center justify-center overflow-hidden px-2 text-center"
        data-slot="document-tile-filename"
        style={{ background: bannerColor, color: onColor }}
      >
        <div
          className="codexifyDocumentTileName line-clamp-2 max-h-7 w-full min-w-0 text-[11px] font-semibold leading-[14px]"
          data-slot="document-tile-name"
          style={{ overflowWrap: "break-word" }}
          title={fileName}
        >
          {baseName}
        </div>
      </div>
      <div
        className="codexifyDocumentTileFooter relative flex min-h-0 min-w-0 flex-col items-center justify-center gap-0.5 overflow-hidden px-2 py-0.5 text-center"
        data-slot="document-tile-metadata"
        style={{ background: bannerColor, color: onColor }}
      >
        {file?.provenanceLabel ? (
          <div
            className="codexifyDocumentTileProvenance max-w-full truncate text-[9px] font-medium leading-[10px] opacity-85"
            data-slot="document-tile-provenance"
            title={file.provenanceLabel}
          >
            {file.provenanceLabel}
          </div>
        ) : null}
        {extLabel && (
          <div
            className="codexifyDocumentTileExtension text-[10px] font-semibold uppercase leading-[12px] tracking-[0.18em] opacity-90"
            data-slot="document-tile-extension"
          >
            .{extLabel}
          </div>
        )}
      </div>
    </div>
  );

  const baseClasses = clsx("shrink-0", className);

  if (onClick) {
    return (
      <TileShell
        as="button"
        type="button"
        sizeVariant="document"
        className={clsx(
          baseClasses,
          "cursor-pointer text-left transition-transform duration-150 ease-out hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:ring-offset-2"
        )}
        contextMenuItems={contextMenuItems}
        contextMenuLabel={`${fileName} actions`}
        style={{ padding: 0 }}
        onClick={onClick}
        aria-label={fileName}
      >
        {content}
      </TileShell>
    );
  }

  return (
    <TileShell
      sizeVariant="document"
      className={baseClasses}
      contextMenuItems={contextMenuItems}
      contextMenuLabel={`${fileName} actions`}
      style={{ padding: 0 }}
      aria-label={fileName}
    >
      {content}
    </TileShell>
  );
}

export { getExt };
