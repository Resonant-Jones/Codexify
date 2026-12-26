export const controls = {
  bend: ["Bend", 0, 28, 1, "px"],
  shoulder: ["Shoulder", 8, 64, 1, "px"],
  falloff: ["Falloff", 1, 4, 0.1, "×"],
  radius: ["Radius", 12, 48, 1, "px"],
  fringe: ["Dispersion", 0, 6, 0.1, "px"],
  angle: ["Light angle", 0, 360, 1, "°"],
  light: ["Intensity", 0, 100, 1, "%"],
  lift: ["Elevation", 0, 28, 1, "px"],
  blur: ["Softness", 0, 60, 1, "px"],
  shadow: ["Shadow", 0, 100, 1, "%"],
  smoke: ["Smoke", 0, 100, 1, "%"],
  roll: ["Roll", -30, 30, 1, "°"],
  pitch: ["Pitch", -30, 30, 1, "°"],
} as const;

export type Axis = keyof typeof controls;
export type Material = Record<Axis, number>;
export type Polarity = "Light" | "Dark";
export type Posture = "Idle" | "Focus" | "Composing";
export type Rendering = "Automatic" | "No WebGL" | "Solid";
export type View = "Lab" | "Compare" | "Original";

export const balanced: Material = {
  bend: 14, shoulder: 38, falloff: 1.8, radius: 24, fringe: 0.8,
  angle: 310, light: 76, lift: 12, blur: 32, shadow: 42, smoke: 32, roll: 0, pitch: 0,
};

const flat: Material = { ...balanced, bend: 0, fringe: 0, smoke: 0, lift: 0, shadow: 0, light: 0 };

export const presets: Record<string, Material> = {
  Balanced: balanced,
  "Clear lens": { ...balanced, bend: 20, shoulder: 48, smoke: 0, fringe: 0 },
  "Prismatic": { ...balanced, bend: 10, fringe: 4, angle: 30, light: 60 },
  "Smoked": { ...balanced, bend: 9, smoke: 79, lift: 18, blur: 44 },
  "Tilt study": { ...balanced, bend: 16, smoke: 15, angle: 270, light: 95, roll: 24, pitch: 16 },
  "Flat control": flat,
  "Bend only": { ...flat, bend: 18 },
  "Dispersion only": { ...flat, fringe: 4 },
  "Light only": { ...flat, light: 100 },
};

// Project a manual tilt onto the plane of the specimen. Each component is
// bounded to ±0.5 by the ±30° controls, so the unit lamp cannot be cancelled.
// Light and shadow share the same direction, even at a corner.
export function projectLight({ angle, roll, pitch }: Material, tilted = true) {
  const radians = Math.PI / 180;
  const tiltX = tilted ? Math.sin(roll * radians) : 0;
  const tiltY = tilted ? Math.sin(pitch * radians) : 0;
  const x = Math.cos(angle * radians) + tiltX;
  const y = Math.sin(angle * radians) + tiltY;
  const length = Math.hypot(x, y);
  return { tiltX, tiltY, lightX: x / length, lightY: y / length };
}

export function castShadow(material: Material, tilted: boolean) {
  const { lightX, lightY } = projectLight(material, tilted);
  const { lift, blur, shadow } = material;
  return `${-lightX * lift}px ${-lightY * lift}px ${blur}px rgb(5 9 19 / ${shadow / 100})`;
}

export function formatValue(axis: Axis, value: number) {
  const [, , , step, unit] = controls[axis];
  return value.toFixed(step < 1 ? 1 : 0) + unit;
}
