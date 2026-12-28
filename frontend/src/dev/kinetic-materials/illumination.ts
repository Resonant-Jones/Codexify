// Screen-space cue estimation. No DOM, renderer, clock or material dependencies.
export const resolution = 64;
export const mapSide = 16;
export type RGB = readonly [number, number, number];
export type Light = { angle: number; light: number; highlight: RGB; ambientEdge: number };
export type Estimate = {
  direction: number;
  strength: number;
  ambient: number;
  color: RGB;
  confidence: number;
  usable: boolean;
  luminance: number[];
};

export const neutral: RGB = [1, 1, 1];
export const studio: Light = { angle: 292, light: 76, highlight: neutral, ambientEdge: 0 };
export const thresholds = {
  percentile: 0.99,     // Winsorize small lights before finding spatial moments.
  noise: 0.0015,        // Linear luminance above the clipped mean.
  energy: [0.001, 0.018],
  area: [0.015, 0.075], // Effective support as a fraction of the whole frame.
  agreement: [0.22, 0.73],
  confidence: [0.18, 0.72],
} as const;

const clamp = (v: number) => Math.max(0, Math.min(1, v));
const linear = Array.from({ length: 256 }, (_, i) => {
  const v = i / 255;
  return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
});
const srgb = (v: number) => v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055;

function ramp([lo, hi]: readonly [number, number], value: number) {
  const t = clamp((value - lo) / (hi - lo));
  return t * t * (3 - 2 * t);
}

// RGB is the chromaticity of the luminous region, normalized to a unit peak.
// Brightness is carried separately so a dark image cannot blacken a highlight.
function chromaticity(r: number, g: number, b: number): RGB {
  const peak = Math.max(r, g, b);
  if (peak < 1e-8) return neutral;
  const component = (v: number) => v === peak ? 1 : srgb(v / peak);
  return [component(r), component(g), component(b)];
}

const count = resolution ** 2;
const tile = resolution / mapSide;
const full = { left: 0, top: 0, width: resolution, height: resolution, aspect: 1 };

// Input is the opaque sRGB composition over the scene matte. Bounds are in
// sample pixels. Contain bars contribute to ambient, never to source evidence.
export function estimateIllumination(rgba: Uint8ClampedArray, frame = full): Estimate {
  if (rgba.length !== count * 4) throw new RangeError("Expected a 64 × 64 RGBA composition");
  const { left, top, width, height, aspect } = frame;
  const luminance = new Array<number>(mapSide ** 2).fill(0);
  const samples = new Float64Array(count);
  const ranked = new Float64Array(count);
  let total = 0, active = 0;
  let ambientR = 0, ambientG = 0, ambientB = 0;
  for (let i = 0; i < count; i++) {
    const x = i % resolution, y = Math.floor(i / resolution);
    const j = i * 4;
    const r = linear[rgba[j]], g = linear[rgba[j + 1]], b = linear[rgba[j + 2]];
    const value = .2126 * r + .7152 * g + .0722 * b;
    total += value;
    luminance[Math.floor(y / tile) * mapSide + Math.floor(x / tile)] += value / (tile * tile);
    // Ignore partial cells at a padded edge as well as the matte itself.
    if (x < left || y < top || x + 1 > left + width || y + 1 > top + height) continue;
    ambientR += r;
    ambientG += g;
    ambientB += b;
    samples[i] = value;
    ranked[active++] = value;
  }

  const sorted = ranked.subarray(0, active).sort();
  const cap = sorted[Math.floor(active * thresholds.percentile)] ?? 0;
  let sum = 0;
  for (const v of sorted) sum += Math.min(cap, v);
  const floor = sum / Math.max(1, active) + thresholds.noise;
  let mass = 0, squares = 0, mx = 0, my = 0, radial = 0;
  let red = 0, green = 0, blue = 0;
  for (let i = 0; i < count; i++) {
    const value = Math.min(cap, samples[i]);
    if (value <= floor) continue;
    // Favor broad highlights over equally extensive midtone reflections.
    // The percentile cap still gives isolated peaks no extra leverage.
    const w = (value - floor) * value / cap;
    const x = i % resolution + .5 - resolution / 2;
    const y = Math.floor(i / resolution) + .5 - resolution / 2;
    mass += w;
    squares += w * w;
    mx += x * w;
    my += y * w;
    radial += Math.hypot(x, y) * w;
    const contribution = w * Math.min(1, cap / samples[i]);
    red += linear[rgba[i * 4]] * contribution;
    green += linear[rgba[i * 4 + 1]] * contribution;
    blue += linear[rgba[i * 4 + 2]] * contribution;
  }

  // Opposed lobes cancel. An intense point has very little effective area.
  const agreement = radial ? clamp(Math.hypot(mx, my) / radial) : 0;
  const area = squares ? mass * mass / (squares * count) : 0;
  const energy = mass / count;
  const confidence = ramp(thresholds.agreement, agreement) *
    ramp(thresholds.area, area) * ramp(thresholds.energy, energy);
  const usable = confidence > thresholds.confidence[0];
  const ratio = Number.isFinite(aspect) && aspect > 0 ? aspect : 1;
  return {
    direction: usable ? (Math.atan2(my, mx * ratio) * 180 / Math.PI + 360) % 360 : studio.angle,
    strength: clamp(Math.sqrt(energy / .09) * agreement),
    ambient: clamp(total / count),
    color: mass ? chromaticity(red, green, blue) : chromaticity(ambientR, ambientG, ambientB),
    confidence, usable, luminance,
  };
}

export function mixLight(a: Light, b: Light, amount: number): Light {
  if (amount <= 0) return a;
  if (amount >= 1) return b;
  const lerp = (x: number, y: number) => x + (y - x) * amount;
  const delta = (b.angle - a.angle + 540) % 360 - 180;
  return {
    angle: (a.angle + amount * delta + 360) % 360,
    light: lerp(a.light, b.light),
    highlight: [lerp(a.highlight[0], b.highlight[0]), lerp(a.highlight[1], b.highlight[1]),
      lerp(a.highlight[2], b.highlight[2])],
    ambientEdge: lerp(a.ambientEdge, b.ambientEdge),
  };
}

export const cueWeight = (estimate: Estimate) => ramp(thresholds.confidence, estimate.confidence);

export function environmentalLight(estimate: Estimate, colorInfluence: number): Light {
  const channel = (v: number) => 1 + (v - 1) * clamp(colorInfluence);
  return mixLight(studio, {
    angle: estimate.direction,
    light: 52 + 48 * estimate.strength,
    highlight: [channel(estimate.color[0]), channel(estimate.color[1]), channel(estimate.color[2])],
    ambientEdge: .08 * Math.sqrt(estimate.ambient),
  }, cueWeight(estimate));
}
