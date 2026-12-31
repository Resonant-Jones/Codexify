import { CrystalClearPane } from "@/components/ui/AirGlass";
import { airGlass, crystalClear, crystalClearLighting } from "@/theme/glassTreatment";
import { createContext, type CSSProperties } from "react";
import RefractiveGlassCard from "@/components/ui/RefractiveGlassCard";
import type { GlassTreatment } from "@/theme/glassTreatment";

type ComposerGlass = { treatment: GlassTreatment; wallpaperUrl: string | null };

export const ComposerGlassContext = createContext<ComposerGlass | null>(null);

export function resolveLandingComposerGlass(landing: boolean, glass: ComposerGlass | null): {
  renderer: "refractive" | "solid" | undefined;
  refractiveWallpaper: string | null;
  style?: CSSProperties;
} {
  if (airGlass() && glass?.treatment === "refractive") {
    return {
      renderer: "refractive",
      refractiveWallpaper: glass.wallpaperUrl ?? "",
      style: {
        borderRadius: crystalClear.radius, overflow: "visible", clipPath: "none",
        background: "transparent", borderColor: "transparent",
        backdropFilter: "none", WebkitBackdropFilter: "none",
        boxShadow: `var(--air-shadow, ${crystalClearLighting().cast})`,
      },
    };
  }
  if (landing && glass?.treatment === "solid") {
    return { renderer: "solid", refractiveWallpaper: null, style: { background: "var(--surface-sheet)" } };
  }
  if (landing && glass?.treatment === "refractive" && glass.wallpaperUrl) {
    return {
      renderer: "refractive",
      refractiveWallpaper: glass.wallpaperUrl,
      style: { background: "color-mix(in srgb, var(--surface-sheet) 10%, transparent)" },
    };
  }
  return { renderer: undefined, refractiveWallpaper: null };
}

export function LandingComposerGlass({ wallpaperUrl }: { wallpaperUrl: string }) {
  if (airGlass()) {
    return (
      <div aria-hidden="true" data-testid="composer-refraction-layer" className="pointer-events-none absolute inset-0 rounded-[inherit]">
        <CrystalClearPane wallpaperUrl={wallpaperUrl} />
      </div>
    );
  }
  return (
    <div
      aria-hidden="true"
      data-testid="composer-refraction-layer"
      className="pointer-events-none absolute inset-0 overflow-hidden rounded-[inherit]"
    >
      <RefractiveGlassCard
        wallpaperUrl={wallpaperUrl}
        radius={24}
        intensity={0.006}
        aberration={0.006}
        paneOpacity={0.83}
        treatment="refractive"
        className="h-full w-full rounded-[inherit]"
        style={{ background: "transparent", border: "none", boxShadow: "none", backdropFilter: "none" }}
      />
      <div
        data-testid="composer-clear-glass-bevel"
        className="absolute inset-0 rounded-[inherit]"
        style={{
          // Directional rim lighting, not a tint or filter over the glass face.
          // The highlight runs over the short inner shadow to suggest thickness.
          boxShadow: "inset 0 1px 0 rgba(255,255,255,.40), inset 0 4px 5px -4px rgba(0,0,0,.40), inset 0 -1px 0 rgba(255,255,255,.10)",
        }}
      />
    </div>
  );
}
