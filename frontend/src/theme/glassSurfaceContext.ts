import { createContext } from "react";
import type { ResolvedGlassMaterial } from "./glassTreatment";

/** Shell-owned material preference and the wallpaper visible behind its chrome. */
export const GlassSurfaceContext = createContext<{
  material: ResolvedGlassMaterial;
  wallpaperUrl: string | null;
} | null>(null);
