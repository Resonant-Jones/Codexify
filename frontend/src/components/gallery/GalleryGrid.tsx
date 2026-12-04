/**
 * GalleryGrid.tsx
 *
 * Responsive grid component for displaying gallery items.
 * Uses shared MediaGrid and MediaTile for consistent styling with Dashboard.
 */
import React from "react";

import MediaGrid from "@/components/media/MediaGrid";
import MediaTile from "@/components/media/MediaTile";
import { normalizeMediaUrl } from "@/lib/mediaUrl";

import type { GalleryItem } from "./GalleryView";
import "./gallery.css";

type GalleryGridProps = {
  items: GalleryItem[];
  onOpen: (item: GalleryItem) => void;
  onDelete?: (item: GalleryItem) => void;
};

type GalleryTileProps = GalleryItem & {
  fallbackId: string;
  onOpen: GalleryGridProps["onOpen"];
  onDelete: GalleryGridProps["onDelete"];
};

const GalleryTile = React.memo(function GalleryTile({
  id,
  src,
  prompt,
  project,
  tag,
  fallbackId,
  onOpen,
  onDelete,
}: GalleryTileProps) {
  const item = { id, src, prompt, project, tag };
  const provenance = tag || "unclassified";
  return (
    <div className="codexifyGalleryCell">
      <MediaTile
        id={id ?? fallbackId}
        assetId={id}
        src={normalizeMediaUrl(src)}
        alt={prompt}
        sizeVariant="gallery-image"
        fillCell
        onOpen={() => onOpen(item)}
        onDeleted={() => onDelete?.(item)}
      />
      <span className="pointer-events-none absolute bottom-2 left-2 rounded-full border border-white/20 bg-black/65 px-2 py-0.5 text-[10px] font-medium text-white backdrop-blur-sm">
        {provenance.charAt(0).toUpperCase() + provenance.slice(1)}
      </span>
    </div>
  );
});

const GalleryGrid = React.memo(function GalleryGrid({ items, onOpen, onDelete }: GalleryGridProps) {
  return (
    <MediaGrid className="codexifyMediaGrid--gallery">
      {items.map((item, index) => (
        <GalleryTile
          key={`${item.id ?? item.src}-${index}`}
          {...item}
          fallbackId={item.id ?? `gallery-${index}`}
          onOpen={onOpen}
          onDelete={onDelete}
        />
      ))}
    </MediaGrid>
  );
});

export default GalleryGrid;
