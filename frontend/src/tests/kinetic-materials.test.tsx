import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Lab } from "@/dev/kinetic-materials/Lab";
import { balanced, castShadow, controls, presets, projectLight, type Axis } from "@/dev/kinetic-materials/material";
import * as renderer from "@/dev/kinetic-materials/renderer";
import { scenes } from "@/dev/kinetic-materials/scenes";

afterEach(() => vi.restoreAllMocks());

function fakeRenderer() {
  const api = { scene: vi.fn(), update: vi.fn(), dispose: vi.fn() };
  const mount = vi.spyOn(renderer, "mountRenderer").mockImplementation((_canvas, _scene, report) => {
    report("WebGL 2");
    return api;
  });
  return { mount, ...api };
}

const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const slider = (name: string) => screen.getByRole("slider", { name });
const select = (name: string, value: string) =>
  fireEvent.change(screen.getByRole("combobox", { name }), { target: { value } });

describe("KM-01 optical coordinates", () => {
  const image = { naturalWidth: 1600, naturalHeight: 1000 };

  it.each([
    [1, 483, 152],
    [1.25, 604, 190],
    [2, 966, 304],
    [3, 966, 304],
  ])("keeps optical dimensions in CSS pixels at DPR %s", (dpr, width, height) => {
    const pane = { width: 483, height: 152, left: 129.5, top: 192.25 };
    const scene = { width: 640, height: 400, left: 51, top: 68.25 };
    expect(renderer.opticalFrame(pane, scene, image, dpr)).toEqual({
      width, height, coverWidth: 640, coverHeight: 400, offsetX: 0, offsetY: 0,
    });
  });

  it("covers either aspect ratio and preserves fractional offsets in split views", () => {
    const pane = { width: 300, height: 152, left: 92.25, top: 74.5 };
    const scene = { width: 400, height: 300, left: 42, top: 1 };
    expect(renderer.opticalFrame(pane, scene, image, 2)).toMatchObject({
      coverWidth: 480, coverHeight: 300, offsetX: 0.25, offsetY: -0.5,
    });
    expect(renderer.opticalFrame(pane, { ...scene, width: 800 }, image, 1)).toMatchObject({
      coverWidth: 800, coverHeight: 500, offsetX: -199.75, offsetY: -0.5,
    });
  });
});

describe("KM-01 simulated orientation", () => {
  it("keeps projected light finite and shadow distance constant at the tilt limits", () => {
    for (const angle of [0, 45, 90, 135, 180, 225, 270, 315, 360]) {
      for (const roll of [-30, 0, 30]) {
        for (const pitch of [-30, 0, 30]) {
          const material = { ...balanced, angle, roll, pitch };
          const { lightX, lightY, tiltX, tiltY } = projectLight(material);
          expect(Math.hypot(lightX, lightY)).toBeCloseTo(1);
          expect(tiltX).toBeCloseTo(roll / 60);
          expect(tiltY).toBeCloseTo(pitch / 60);
          const [x, y, blur] = castShadow(material, true).split(" ").map(Number.parseFloat);
          expect(Math.hypot(x, y)).toBeCloseTo(material.lift);
          expect(x * lightX + y * lightY).toBeCloseTo(-material.lift);
          expect(blur).toBe(material.blur);
        }
      }
    }
  });

  it("keeps density, bend and dispersion out of the light and shadow projection", () => {
    const tilted = presets["Tilt study"];
    const other = { ...tilted, smoke: 98, bend: 0, fringe: 5.5 };
    expect(projectLight(tilted)).toEqual(projectLight(other));
    expect(castShadow(tilted, true)).toEqual(castShadow(other, true));
    expect(projectLight(tilted).lightX).toBeGreaterThan(0);
    expect(projectLight(tilted).lightY).toBeLessThan(0);
    expect(castShadow(tilted, false)).toBe(castShadow({ ...tilted, roll: 0, pitch: 0 }, true));
    expect(castShadow({ ...tilted, shadow: 0 }, true)).toContain(" / 0)");
  });
});

describe("KM-01 isolated workshop", () => {
  it("isolates coherent bend, dispersion and directional light from a flat comparison", () => {
    const { update, mount, scene } = fakeRenderer();
    render(<Lab />);
    click("Grid");
    click("Text");
    select("Material preset", "Flat control");
    const flat = presets["Flat control"];
    expect(flat).toMatchObject({ bend: 0, fringe: 0, light: 0, smoke: 0, lift: 0, shadow: 0, roll: 0, pitch: 0 });
    expect(update).toHaveBeenLastCalledWith(flat);
    select("Material preset", "Bend only");
    expect(update).toHaveBeenLastCalledWith({ ...flat, bend: 18 });
    select("Material preset", "Dispersion only");
    expect(update).toHaveBeenLastCalledWith({ ...flat, fringe: 4 });
    select("Material preset", "Light only");
    expect(update).toHaveBeenLastCalledWith({ ...flat, light: 100 });
    for (const [name, value] of [["Light angle", "180"], ["Bend", "9"], ["Falloff", "2.4"], ["Dispersion", "1.2"]]) {
      fireEvent.change(slider(name), { target: { value } });
    }
    expect(update).toHaveBeenLastCalledWith({ ...flat, light: 100, angle: 180, bend: 9, falloff: 2.4, fringe: 1.2 });
    expect(mount).toHaveBeenCalledTimes(1);
    expect(scene).toHaveBeenCalledTimes(2);
  });

  it("changes theme without changing smoke, and levels tilt without resetting the specimen", () => {
    const { update, mount } = fakeRenderer();
    render(<Lab />);
    select("Material preset", "Tilt study");
    fireEvent.change(slider("Smoke"), { target: { value: 57 } });
    fireEvent.change(slider("Shadow"), { target: { value: 63 } });
    const material = { ...presets["Tilt study"], smoke: 57, shadow: 63 };
    const pane = screen.getByRole("region", { name: "Experimental material" });
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "Stay here" } });
    const shadow = pane.style.getPropertyValue("--shadow");
    const draws = update.mock.calls.length;
    click("Light");
    expect(pane).toHaveAttribute("data-theme", "Light");
    expect(pane.style.getPropertyValue("--density")).toBe("0.57");
    expect(pane.style.getPropertyValue("--shadow")).toBe(shadow);
    expect(update).toHaveBeenCalledTimes(draws);
    click("Level");
    expect(pane.style.getPropertyValue("--shadow")).not.toBe(shadow);
    expect(update).toHaveBeenLastCalledWith({ ...material, roll: 0, pitch: 0 });
    expect(screen.getByRole("textbox")).toBe(input);
    expect(input).toHaveValue("Stay here");
    expect(mount).toHaveBeenCalledTimes(1);
    click("Reset");
    expect(update).toHaveBeenLastCalledWith(balanced);
  });

  it("submits all labelled controls without re-creating the context or reloading its scene", () => {
    const { mount, update, scene, dispose } = fakeRenderer();
    const { unmount } = render(<Lab />);
    expect(update).toHaveBeenLastCalledWith(balanced);
    expect(scene).toHaveBeenCalledWith(scenes.Dusk);
    const next = { ...balanced };
    for (const key of Object.keys(controls) as Axis[]) {
      const [name, , max] = controls[key];
      fireEvent.change(slider(name), { target: { value: max } });
      next[key] = max;
      expect(update).toHaveBeenLastCalledWith(next);
    }
    expect(scene).toHaveBeenCalledTimes(1);
    click("Grid");
    expect(scene).toHaveBeenLastCalledWith(scenes.Grid);
    expect(mount).toHaveBeenCalledTimes(1);
    unmount();
    expect(dispose).toHaveBeenCalledTimes(1);
  });

  it("keeps the reference fixed, shares sample text and resets all changes without storage", () => {
    const writes = vi.spyOn(Storage.prototype, "setItem");
    const { update } = fakeRenderer();
    render(<Lab />);
    click("Compare");
    click("Dawn");
    click("Light");
    const frame = screen.getByTitle("Original material layer");
    const src = frame.getAttribute("src");
    expect(src).toContain("scene=Dawn&theme=Light");
    select("Material preset", "Prismatic");
    expect(update).toHaveBeenLastCalledWith(presets.Prismatic);
    expect(frame.getAttribute("src")).toBe(src);
    click("Focus");
    const boxes = screen.getAllByRole("textbox", { name: "Sample message" });
    expect(boxes[0]).toHaveValue("");
    fireEvent.change(boxes[1], { target: { value: "Local fixture" } });
    expect(boxes[0]).toHaveValue("Local fixture");
    click("Text");
    expect(screen.queryByRole("textbox")).toBeNull();
    click("Reset");
    expect(update).toHaveBeenLastCalledWith(balanced);
    expect(screen.getByRole("button", { name: "Dusk" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("textbox")).toHaveValue("How does the light change along the ridge?");
    expect(screen.queryByTitle("Original material layer")).toBeNull();
    expect(writes).not.toHaveBeenCalled();
  });

  it("keeps controls and samples usable without WebGL", () => {
    const context = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
    render(<Lab />);
    expect(screen.getByRole("status")).toHaveTextContent("CSS fallback");
    expect(slider("Bend")).toBeDisabled();
    expect(slider("Smoke")).toBeEnabled();
    expect(slider("Shadow")).toBeEnabled();
    expect(slider("Roll")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Level" })).toBeDisabled();
    click("Idle");
    click("Insert next sample");
    expect(screen.getByRole("textbox")).not.toHaveValue("");
    click("Clear sample");
    expect(screen.getByRole("textbox")).toHaveValue("");
    select("Rendering", "No WebGL");
    expect(context).toHaveBeenCalledTimes(1);
    expect(document.querySelector("canvas")).toBeNull();
    select("Rendering", "Solid");
    expect(slider("Smoke")).toBeDisabled();
    expect(document.querySelector(".km-smoke")).toBeNull();
    click("Reset");
    expect(context).toHaveBeenCalledTimes(2);
  });

  it("lets a live system transparency override win over reset and restores the requested path", () => {
    const { dispose, mount } = fakeRenderer();
    let reduce = false;
    const change = new EventTarget();
    vi.spyOn(window, "matchMedia").mockImplementation(query => {
      expect(query).toBe("(prefers-reduced-transparency: reduce)");
      return Object.assign(change, { matches: reduce }) as MediaQueryList;
    });
    const signal = (value: boolean) => act(() => {
      reduce = value;
      change.dispatchEvent(Object.assign(new Event("change"), { matches: value }));
    });
    render(<Lab />);
    signal(true);
    expect(dispose).toHaveBeenCalledOnce();
    click("Reset");
    expect(screen.getByRole("combobox", { name: "Rendering" })).toBeDisabled();
    expect(document.querySelector("canvas")).toBeNull();
    expect(screen.getByRole("status")).toHaveTextContent("Reduced transparency");
    expect(document.querySelector(".km-smoke")).toBeNull();
    expect(slider("Pitch")).toBeDisabled();
    signal(false);
    expect(mount).toHaveBeenCalledTimes(2);
    expect(slider("Bend")).toBeEnabled();
    click("Original");
    const panel = within(screen.getByRole("complementary"));
    expect(panel.getAllByRole("slider").every(element => element.hasAttribute("disabled"))).toBe(true);
  });
});
