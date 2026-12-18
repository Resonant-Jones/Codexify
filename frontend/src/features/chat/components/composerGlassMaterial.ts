import type { CSSProperties } from "react";
import type { GlassTreatment } from "@/theme/glassTreatment";

export function resolveComposerGlassMaterial(
  treatment: GlassTreatment,
  landing: boolean,
  wallpaperUrl: string | null,
) {
  const refractiveWallpaper = treatment === "refractive" && landing ? wallpaperUrl : null;
  const renderer = treatment === "solid" ? "solid" : refractiveWallpaper ? "refractive" : "frosted";
  const style: CSSProperties = treatment === "solid"
    ? { background: "var(--surface-sheet)", backdropFilter: "none", WebkitBackdropFilter: "none" }
    : {
        background: `color-mix(in srgb, var(--surface-sheet) ${landing ? 76 : 88}%, transparent)`,
        backdropFilter: "blur(22px) saturate(135%)",
        WebkitBackdropFilter: "blur(22px) saturate(135%)",
        boxShadow: treatment === "refractive"
          ? "inset 0 1px 1px rgba(255,255,255,.32), inset 0 -1px 2px rgba(0,0,0,.16), 0 10px 28px rgba(0,0,0,.18)"
          : undefined,
      };
  return { renderer, style, refractiveWallpaper };
}
