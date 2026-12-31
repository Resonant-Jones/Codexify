import type { Material } from "./material";

export const specimens = {
  composer: "Chat composer",
  dock: "Pill dock",
  icon: "Icon button",
  pill: "Control pill",
  workspace: "Workspace",
} as const;
export type SpecimenKind = keyof typeof specimens;
export type Surface = Exclude<SpecimenKind, "workspace">;
export const allGlass = { composer: true, dock: true, icon: true, pill: true };
export type GlassMask = Record<Surface, boolean>;

export const states = ["Resting", "Hover", "Pressed", "Selected", "Keyboard focus", "Disabled"] as const;
export type State = typeof states[number];
export type Interaction = State | "Live" | "All states";

export function includesSurface(kind: SpecimenKind, surface: Surface) {
  return kind === surface || kind === "workspace";
}

// Preserve the 152 px composer profile. The maximum shoulder spans 64/76
// of each half-height, leaving a clear core even on the smallest circle.
export function opticalProfile(surface: Surface, width: number, height: number, material: Material) {
  const span = Math.min(width, height) / 2;
  const scale = Math.min(1, span / 76);
  return {
    radius: surface === "icon" ? span : Math.min(span, material.radius),
    shoulder: material.shoulder * scale,
    bend: material.bend * scale,
    fringe: material.fringe * scale,
    scale,
  };
}
