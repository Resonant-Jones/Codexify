import { describe, expect, it } from "vitest";

import {
  cueWeight, environmentalLight, estimateIllumination, mapSide, mixLight, neutral,
  resolution, studio, thresholds, type RGB,
} from "@/dev/kinetic-materials/illumination";
import { analysisFrame, centered } from "@/dev/kinetic-materials/wallpaper";

const black: RGB = [0, 0, 0];
const white: RGB = [255, 255, 255];
const gray = (value: number): RGB => [value, value, value];

function raster(pixel: (x: number, y: number) => RGB) {
  const data = new Uint8ClampedArray(resolution ** 2 * 4);
  for (let i = 0; i < resolution ** 2; i++) {
    const x = i % resolution - 31.5, y = Math.floor(i / resolution) - 31.5;
    data.set([...pixel(x, y), 255], i * 4);
  }
  return data;
}

const disc = (x: number, y: number, cx: number, cy: number, radius = 11) =>
  Math.hypot(x - cx, y - cy) < radius;
const diff = (a: number, b: number) => Math.abs((a - b + 540) % 360 - 180);

describe("Visible wallpaper illumination", () => {
  it.each([
    [-16, -16, 225], [16, -16, 315], [-16, 16, 135], [16, 16, 45], [16, 0, 0], [0, -16, 270],
  ])("follows the broad source at (%i, %i) within 15 degrees", (cx, cy, expected) => {
    const pixels = raster((x, y) => disc(x, y, cx, cy) ? white : black);
    const original = pixels.slice();
    const result = estimateIllumination(pixels);
    expect(result.usable).toBe(true);
    expect(result.confidence).toBeGreaterThan(.8);
    expect(diff(expected, result.direction)).toBeLessThanOrEqual(15);
    expect(estimateIllumination(pixels)).toEqual(result);
    expect(pixels).toEqual(original);
  });

  it("restores the viewport aspect before returning a screen-space angle", () => {
    const pixels = raster((x, y) => disc(x, y, 16, -16) ? white : black);
    for (const aspect of [0.5, 1, 2, 3]) {
      const frame = { left: 0, top: 0, width: 64, height: 64, aspect };
      const angle = 360 - Math.atan2(1, aspect) * 180 / Math.PI;
      expect(estimateIllumination(pixels, frame).direction).toBeCloseTo(angle, 5);
    }
  });

  it.each([black, white, gray(128), [0, 255, 42] as RGB, [255, 0, 255] as RGB])(
    "does not manufacture direction on uniform rgb(%i, %i, %i)", (r, g, b) => {
      const result = estimateIllumination(raster(() => [r, g, b]));
      expect(result).toMatchObject({ usable: false, direction: studio.angle, confidence: 0, strength: 0 });
      expect(environmentalLight(result, 1)).toEqual(studio);
      expect(result.luminance).toHaveLength(mapSide ** 2);
      if (r === 128) expect(result.ambient).toBeCloseTo(.21586, 4);
      if (r === 255 && b === 255 && g === 0) {
        expect(result.ambient).toBeCloseTo(.2848, 5);
        expect(result.color).toEqual([1, 0, 1]);
      }
    }
  );

  it("uses robust spatial support for both gradients despite isolated bright objects", () => {
    for (const sign of [-1, 1]) {
      const result = estimateIllumination(raster((x, y) =>
        disc(x, y, -sign * 23, 19, 2) ? white : gray(85 + sign * x * 2)));
      expect(result.usable).toBe(true);
      expect(diff(result.direction, sign === -1 ? 180 : 0)).toBeLessThanOrEqual(15);
    }
  });

  it("rejects diffuse, opposing, multi-source, low light and small-object cues", () => {
    for (const data of [
      raster((x, y) => gray(240 - 4 * Math.hypot(x, y))),
      raster((x, y) => disc(Math.abs(x), y, 18, 0) ? white : black),
      raster((x, y) => disc(Math.abs(x), Math.abs(y), 17, 18, 6) ? (x > 0 ? white : gray(240)) : black),
      raster(x => gray(6 + x / 6)),
      raster((x, y) => disc(x, y, 19, -20, 3) ? white : gray(5)),
    ]) {
      const result = estimateIllumination(data);
      expect(result.confidence).toBeLessThanOrEqual(thresholds.confidence[0]);
      expect(result.usable).toBe(false);
      expect(cueWeight(result)).toBe(0);
      expect(environmentalLight(result, 1)).toBe(studio);
    }
  });

  it("separates warm and cool highlight color from the directional solution", () => {
    for (const color of [[255, 157, 65], [65, 172, 255], [255, 0, 0]] as RGB[]) {
      const cue = estimateIllumination(raster(x => x > 10 ? color : black));
      const zero = environmentalLight(cue, 0);
      const full = environmentalLight(cue, 1);
      expect(cue.usable).toBe(true);
      expect(diff(full.angle, 0)).toBeLessThan(1);
      expect(zero.highlight).toEqual(neutral);
      expect({ ...full, highlight: neutral }).toEqual(zero);
      color.forEach((v, i) => expect(full.highlight[i]).toBeCloseTo(v / 255, 5));
    }
  });

  it("bounds saturated, random and nearly black fields and rejects the wrong grid size", () => {
    expect(() => estimateIllumination(new Uint8ClampedArray(4))).toThrow(RangeError);
    let seed = 121;
    function noise() {
      seed = Math.imul(1664525, seed) + 1013904223 | 0;
      return seed >>> 24;
    }
    for (const scale of [0, .01, .1, .5, 1]) {
      const cue = estimateIllumination(raster(() => [noise() * scale, noise() * scale, noise() * scale]));
      for (const v of [cue.confidence, cue.strength, cue.ambient, ...cue.color, ...cue.luminance]) {
        expect(v >= 0 && v <= 1).toBe(true);
      }
      expect(cue.direction >= 0 && cue.direction < 360).toBe(true);
      expect(cue.usable).toBe(false);
    }
  });
});

describe("Composition and studio fallback", () => {
  it("keys on the visible crop, ignoring unchanged ratios and non-moving axes", () => {
    const viewport = { width: 600, height: 300 };
    const source = { naturalWidth: 300, naturalHeight: 300 };
    const base = analysisFrame(viewport, source, centered);
    expect(base).toEqual({ width: 64, height: 128, top: -32, left: 0, aspect: 2 });
    expect(analysisFrame({ width: 300, height: 150 }, source, { ...centered, x: 0 })).toEqual(base);
    expect(analysisFrame(viewport, source, { ...centered, y: 100 }).top).toBe(-64);
    const frame = analysisFrame(viewport, source, { fit: "Contain", x: 100, y: 0 });
    expect(frame).toEqual({ width: 32, height: 64, top: 0, left: 32, aspect: 2 });
    const cue = estimateIllumination(raster(x => x > 0 ? white : [21, 32, 50]), frame);
    expect(cue.ambient).toBeGreaterThan(.5);
    expect(cue.confidence).toBe(0);
  });

  it("blends weak cues toward a fixed studio light on the short arc", () => {
    const cue = estimateIllumination(raster(x => x > 0 ? white : black));
    const middle = (thresholds.confidence[0] + thresholds.confidence[1]) / 2;
    const mixed = environmentalLight({ ...cue, confidence: middle }, 1);
    expect(mixed.angle).toBeCloseTo(326);
    const a = { ...studio, angle: 350 };
    const b = { ...studio, angle: 10, light: 98, highlight: [1, 0, 0] as RGB, ambientEdge: .06 };
    expect(mixLight(a, b, 0)).toBe(a);
    expect(mixLight(a, b, 1)).toBe(b);
    expect(mixLight(a, b, .5)).toEqual({ angle: 0, light: 87, highlight: [1, .5, .5], ambientEdge: .03 });
    expect(mixLight(b, a, .5).angle).toBe(0);
  });
});
