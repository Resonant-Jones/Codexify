import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { neutral, studio } from "@/dev/kinetic-materials/illumination";
import { Lab } from "@/dev/kinetic-materials/Lab";
import { balanced, castShadow, controls, presets, projectLight, tintColor, tints, type Axis, type Tint } from "@/dev/kinetic-materials/material";
import * as renderer from "@/dev/kinetic-materials/renderer";
import { scenes } from "@/dev/kinetic-materials/scenes";
import { opticalProfile, states } from "@/dev/kinetic-materials/surfaces";
import { centered, decodeWallpaper, imageRect, limits } from "@/dev/kinetic-materials/wallpaper";
import * as wallpaper from "@/dev/kinetic-materials/wallpaper";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function fakeRenderer() {
  const api = { layout: vi.fn(), scene: vi.fn(), position: vi.fn(), update: vi.fn(), dispose: vi.fn() };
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

  it("keeps tint, backing, bend and dispersion out of the light and shadow projection", () => {
    const tilted = presets["Tilt study"];
    const other = { ...tilted, tint: "Warm tint" as const, tintOpacity: 98, backing: 0, bend: 0, fringe: 5.5 };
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
    expect(flat).toMatchObject({ bend: 0, fringe: 0, light: 0, tintOpacity: 0, lift: 0, shadow: 0, roll: 0, pitch: 0 });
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

  it("changes theme without changing tint, and levels tilt without resetting the specimen", () => {
    const { update, mount } = fakeRenderer();
    render(<Lab />);
    select("Material preset", "Tilt study");
    fireEvent.change(slider("Tint opacity"), { target: { value: 57 } });
    fireEvent.change(slider("Shadow"), { target: { value: 63 } });
    const material = { ...presets["Tilt study"], tintOpacity: 57, shadow: 63 };
    const pane = screen.getByRole("region", { name: "Experimental material" });
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "Stay here" } });
    const shadow = pane.style.getPropertyValue("--shadow");
    const draws = update.mock.calls.length;
    click("Light");
    expect(pane).toHaveAttribute("data-theme", "Light");
    expect(pane.style.getPropertyValue("--tint")).toBe("rgb(32 39 53 / 0.57)");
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
    expect(src).toBe("./index.html?reference=1");
    const reference = vi.fn();
    (frame as HTMLIFrameElement).contentDocument!.addEventListener("km-reference", reference);
    fireEvent.load(frame);
    expect(reference.mock.calls[0][0].detail).toMatchObject({ source: scenes.Dawn, theme: "Light" });
    select("Material preset", "Prismatic");
    expect(update).toHaveBeenLastCalledWith(presets.Prismatic);
    expect(frame.getAttribute("src")).toBe(src);
    expect(reference).toHaveBeenCalledOnce();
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
    expect(slider("Tint opacity")).toBeEnabled();
    expect(slider("Readability backing")).toBeEnabled();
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
    expect(slider("Tint opacity")).toBeDisabled();
    expect(document.querySelector('[data-glass="true"]')).toBeNull();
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
    expect(document.querySelector('[data-glass="true"]')).toBeNull();
    expect(slider("Pitch")).toBeDisabled();
    signal(false);
    expect(mount).toHaveBeenCalledTimes(2);
    expect(slider("Bend")).toBeEnabled();
    click("Original");
    const panel = within(screen.getByRole("complementary"));
    expect(panel.getAllByRole("slider").every(element => element.hasAttribute("disabled"))).toBe(true);
  });
});

// Minimal synthetic headers exercise preflight. The browser matrix uses
// complete encoded rasters and the real image decoder.
function png(width = 800, height = 400) {
  const view = new DataView(new ArrayBuffer(32));
  view.setUint32(0, 0x89504e47);
  view.setUint32(4, 0x0d0a1a0a);
  view.setUint32(8, 13);
  view.setUint32(12, 0x49484452);
  view.setUint32(16, width);
  view.setUint32(20, height);
  return Object.assign(new File([view], "synthetic.png", { type: "image/png" }), {
    arrayBuffer: async () => view.buffer,
  });
}

function localImages() {
  let id = 0;
  const revoke = vi.fn();
  const create = vi.fn(() => "blob:km-test-" + ++id);
  const decode = vi.fn(async () => {});
  vi.stubGlobal("URL", class extends URL {
    static createObjectURL = create;
    static revokeObjectURL = revoke;
  });
  vi.stubGlobal("Image", class {
    src = "";
    naturalWidth = 800;
    naturalHeight = 400;
    decode = decode;
    removeAttribute() { this.src = ""; }
  });
  return { create, revoke, decode };
}

const pick = (file: File) =>
  fireEvent.change(screen.getByLabelText("Choose wallpaper file"), { target: { files: [file] } });

describe("KM-02A personal wallpaper", () => {
  it.each([
    ["Cover", 0, 0, 0], ["Cover", 50, 50, -100], ["Cover", 100, 100, -200],
    ["Contain", 0, 0, 0], ["Contain", 50, 50, 50], ["Contain", 100, 100, 100],
  ] as const)("maps the crop or padding at %s %s%%", (fit, x, y, offset) => {
    const pane = { width: 200, height: 152, left: 80.75, top: 90 };
    const stage = { width: 400, height: 300, left: 20.5, top: 16 };
    const source = { naturalWidth: 800, naturalHeight: 400 };
    const placement = { fit, x, y };
    const rect = imageRect(stage, source, placement);
    expect(rect.width / rect.height).toBe(2);
    expect(rect.width).toBe(fit === "Cover" ? 600 : 400);
    expect(rect.left).toBeCloseTo(fit === "Cover" ? offset : 0);
    expect(rect.top).toBeCloseTo(fit === "Cover" ? 0 : offset);
    const frame = renderer.opticalFrame(pane, stage, source, 1.25, placement);
    expect(frame.offsetX).toBeCloseTo(160.25 - rect.left - rect.width / 2);
    expect(frame.offsetY).toBeCloseTo(150 - rect.top - rect.height / 2);
    const portrait = imageRect(stage, { naturalWidth: 400, naturalHeight: 800 }, placement);
    expect(portrait.height).toBe(2 * portrait.width);
    expect(portrait.top).toBe(fit === "Cover" ? -5 * y : 0);
    expect(portrait.left).toBe(fit === "Cover" ? 0 : 2.5 * x);
  });

  it("rejects bad headers, unsupported types, byte and dimension limits before allocating a URL", async () => {
    const { create } = localImages();
    const huge = png();
    Object.defineProperty(huge, "size", { value: limits.bytes + 1 });
    const invalid = Object.assign(png(), { arrayBuffer: async () => new ArrayBuffer(4) });
    for (const source of [huge, png(8193, 1), png(4100, 4100), png(0, 800), invalid, new File([], "x.svg", { type: "image/svg+xml" })]) {
      await expect(decodeWallpaper(source, new AbortController().signal)).rejects.toThrow();
    }
    expect(create).not.toHaveBeenCalled();
  });

  it("imports, moves and reselects the same image without touching the draft, preset or texture", async () => {
    const { position, scene, mount } = fakeRenderer();
    const { revoke } = localImages();
    const { unmount } = render(<Lab />);
    select("Material preset", "Tilt study");
    const draft = screen.getByRole("textbox");
    fireEvent.change(draft, { target: { value: "Preserve this sample" } });
    pick(png());
    expect(await screen.findByRole("button", { name: "Custom" })).toHaveAttribute("aria-pressed", "true");
    expect(scene).toHaveBeenLastCalledWith(expect.objectContaining({ src: "blob:km-test-1" }));
    click("Contain");
    fireEvent.change(slider("Horizontal position"), { target: { value: "100" } });
    fireEvent.change(slider("Vertical position"), { target: { value: "0" } });
    expect(position).toHaveBeenLastCalledWith({ fit: "Contain", x: 100, y: 0 });
    expect(scene).toHaveBeenCalledTimes(2);
    expect(mount).toHaveBeenCalledOnce();
    expect(screen.getByRole("textbox")).toBe(draft);
    expect(draft).toHaveValue("Preserve this sample");
    expect(screen.getByLabelText("Material preset")).toHaveValue("Tilt study");
    click("Dawn");
    expect(position).toHaveBeenLastCalledWith(centered);
    click("Custom");
    expect(slider("Horizontal position")).toHaveValue("100");
    click("Reset position");
    expect(position).toHaveBeenLastCalledWith({ fit: "Contain", x: 50, y: 50 });
    expect(revoke).not.toHaveBeenCalled();
    unmount();
    expect(revoke).toHaveBeenCalledExactlyOnceWith("blob:km-test-1");
  });

  it("keeps the last good scene on bad input and retires URLs on drop, removal and Reset", async () => {
    fakeRenderer();
    const { decode, revoke } = localImages();
    render(<Lab />);
    click("Grid");
    const target = screen.getByRole("main");
    const drop = (...files: File[]) => fireEvent.drop(target, { dataTransfer: { types: ["Files"], files } });
    drop(png(), png());
    expect(screen.getByRole("alert")).toHaveTextContent("one image");
    drop(png());
    await screen.findByRole("button", { name: "Custom" });
    decode.mockRejectedValueOnce(new Error("private file name"));
    pick(png());
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be decoded");
    expect(document.body.innerHTML).not.toContain("private file name");
    expect(revoke).toHaveBeenCalledExactlyOnceWith("blob:km-test-2");
    expect(screen.getByRole("button", { name: "Custom" })).toHaveAttribute("aria-pressed", "true");
    drop(png());
    await waitFor(() => expect(revoke).toHaveBeenCalledWith("blob:km-test-1"));
    click("Remove wallpaper");
    expect(revoke).toHaveBeenCalledWith("blob:km-test-3");
    expect(screen.getByRole("button", { name: "Grid" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Import image" })).toHaveFocus();
    pick(png());
    await screen.findByRole("button", { name: "Custom" });
    click("Reset");
    expect(revoke).toHaveBeenCalledWith("blob:km-test-4");
    expect(screen.queryByRole("button", { name: "Custom" })).toBeNull();
    expect(screen.getByRole("button", { name: "Dusk" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getAllByRole("slider")).toHaveLength(14);
    expect(Object.keys(presets)).toHaveLength(10);
  });

  it("cannot revive an obsolete decode after a new selection or reset", async () => {
    const { scene } = fakeRenderer();
    const { decode, revoke } = localImages();
    render(<Lab />);
    for (const action of ["replace", "reset"]) {
      let finish!: () => void;
      decode.mockImplementationOnce(() => new Promise<void>(resolve => { finish = resolve; }));
      pick(png());
      await waitFor(() => expect(finish).toBeDefined());
      expect(screen.getByText("Decoding image…")).toBeVisible();
      if (action === "replace") {
        pick(png());
        await screen.findByRole("button", { name: "Custom" });
      } else click("Reset");
      await act(async () => finish());
      if (action === "replace") {
        expect(scene).toHaveBeenLastCalledWith(expect.objectContaining({ src: "blob:km-test-2" }));
        expect(revoke).toHaveBeenCalledWith("blob:km-test-1");
      } else {
        expect(scene).toHaveBeenLastCalledWith(scenes.Dusk);
        expect(revoke).toHaveBeenCalledWith("blob:km-test-3");
      }
    }
  });
});

describe("KM-02B size-aware surfaces", () => {
  it("preserves the composer and bounds every scaled shoulder and corner", () => {
    for (const shoulder of [8, 38, 64]) {
      for (const radius of [12, 24, 48]) {
        const material = { ...balanced, shoulder, radius };
        expect(opticalProfile("composer", 580, 152, material)).toEqual({
          scale: 1, radius, shoulder, bend: material.bend, fringe: material.fringe,
        });
        for (const [type, w, h] of [
          ["icon", 32, 32], ["icon", 40, 40], ["pill", 82, 36], ["dock", 490, 64],
        ] as const) {
          const profile = opticalProfile(type, w, h, material);
          expect(profile.radius).toBe(type === "icon" ? h / 2 : Math.min(radius, h / 2));
          expect(profile.shoulder).toBeCloseTo(shoulder * h / 152);
          expect(profile.shoulder).toBeLessThan(h / 2);
          expect(profile.bend).toBeCloseTo(material.bend * h / 152);
          expect(profile.fringe).toBeCloseTo(material.fringe * h / 152);
          expect(opticalProfile(type, w, h, presets["Bend only"]).fringe).toBe(0);
          expect(opticalProfile(type, w, h, presets["Dispersion only"]).bend).toBe(0);
        }
      }
    }
  });

  it("shares one renderer, imported scene, tilt, position and draft across specimen changes", async () => {
    const { mount, scene, update, layout, position } = fakeRenderer();
    localImages();
    render(<Lab />);
    pick(png());
    await screen.findByRole("button", { name: "Custom" });
    click("Contain");
    fireEvent.change(slider("Horizontal position"), { target: { value: "25" } });
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Unsent" } });
    select("Material preset", "Tilt study");
    for (const [name, count] of [
      ["Pill dock", 1], ["Icon button", 3], ["Control pill", 2], ["Workspace", 6], ["Chat composer", 1],
    ] as const) {
      click(name);
      expect(document.querySelectorAll('[data-glass="true"]')).toHaveLength(count);
      expect(document.querySelectorAll("canvas")).toHaveLength(1);
    }
    expect(layout).toHaveBeenCalledTimes(6);
    expect(mount).toHaveBeenCalledOnce();
    expect(scene).toHaveBeenCalledTimes(2);
    expect(position).toHaveBeenLastCalledWith({ fit: "Contain", x: 25, y: 50 });
    expect(update).toHaveBeenLastCalledWith(presets["Tilt study"]);
    expect(screen.getByRole("textbox")).toHaveValue("Unsent");
  });

  it("gates categories independently and keeps the original and presets separate", () => {
    const { mount, scene, update } = fakeRenderer();
    render(<Lab />);
    click("Workspace");
    const lab = screen.getByRole("region", { name: "Experimental material" });
    const switches = screen.getAllByRole("checkbox");
    for (const [index, name] of ["composer", "dock", "icon", "pill"].entries()) {
      fireEvent.click(switches[index]);
      expect(lab.querySelectorAll('[data-glass="false"]')).toHaveLength(index >= 2 ? 2 : 1);
      expect(lab.querySelector(`[data-surface="${name}"]`)).toHaveAttribute("data-solid", "true");
      fireEvent.click(switches[index]);
    }
    fireEvent.click(switches[2]);
    click("Compare");
    expect(screen.getByRole("region", { name: "Representative fixture" }).querySelector('[data-glass="true"]')).toBeNull();
    select("Material preset", "Prismatic");
    expect(lab.querySelectorAll('[data-glass="true"]')).toHaveLength(4);
    expect(update).toHaveBeenLastCalledWith(presets.Prismatic);
    expect(mount).toHaveBeenCalledOnce();
    expect(scene).toHaveBeenCalledOnce();
    click("Original");
    expect(switches.every(input => input.hasAttribute("disabled"))).toBe(true);
    click("Reset");
    expect(screen.getByRole("button", { name: "Chat composer" })).toHaveAttribute("aria-pressed", "true");
    click("Workspace");
    expect(screen.getAllByRole("checkbox").every(input => input.matches(":checked"))).toBe(true);
  });

  it("keeps the state sheet local and supplies a check mark distinct from keyboard focus", () => {
    const { scene, update } = fakeRenderer();
    render(<Lab />);
    click("Control pill");
    click("Focus sample");
    const button = screen.getByRole("button", { name: "Focus sample" });
    expect(button).toHaveAttribute("aria-pressed", "true");
    expect(button.querySelector(".km-badge")).not.toBeNull();
    select("Interaction state", "All states");
    for (const label of states) {
      const sample = screen.getByRole("button", { name: label + " sample" });
      expect(sample).toHaveAttribute("data-state", label);
      expect(sample).toHaveAttribute("aria-pressed", String(label === "Selected"));
      if (label === "Disabled") expect(sample).toBeDisabled();
      if (label === "Keyboard focus") expect(sample.querySelector(".km-badge")).toBeNull();
    }
    click("Pill dock");
    expect(screen.getByLabelText("Interaction state")).toHaveValue("Live");
    expect(document.querySelector("a")).toBeNull();
    expect(scene).toHaveBeenCalledOnce();
    expect(update).toHaveBeenCalledOnce();
  });

  it("keeps every workspace surface usable in fallback and honors a live transparency override", () => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
    const signal = new EventTarget();
    vi.spyOn(window, "matchMedia").mockImplementation(() => Object.assign(signal, { matches: false }) as MediaQueryList);
    render(<Lab />);
    click("Workspace");
    click("Guardian sample");
    expect(screen.getByRole("status")).toHaveTextContent("CSS fallback");
    expect(screen.getByRole("button", { name: "Guardian sample" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByLabelText("Dock glass"));
    act(() => { signal.dispatchEvent(Object.assign(new Event("change"), { matches: true })); });
    expect(screen.getByRole("status")).toHaveTextContent("Reduced transparency");
    expect(document.querySelectorAll('[data-solid="true"]')).toHaveLength(6);
    expect(document.querySelector("canvas")).toBeNull();
    expect(document.querySelector('[data-glass="true"]')).toBeNull();
    expect(screen.getByLabelText("Composer glass")).toBeDisabled();
    act(() => { signal.dispatchEvent(Object.assign(new Event("change"), { matches: false })); });
    expect(document.querySelectorAll('[data-glass="true"]')).toHaveLength(5);
    expect(screen.getByLabelText("Dock glass")).not.toBeChecked();
  });
});

describe("KM-02C glass tint and readability", () => {
  it("keeps the KM-02B graphite strengths and 66% composer backing on the original nine presets", () => {
    const smoke = {
      Balanced: 32, "Clear lens": 0, Prismatic: 32, Smoked: 79, "Tilt study": 15,
      "Flat control": 0, "Bend only": 0, "Dispersion only": 0, "Light only": 0,
    };
    for (const [name, opacity] of Object.entries(smoke)) {
      expect(presets[name]).toMatchObject({ tint: "Graphite smoke", tintOpacity: opacity, backing: 66 });
    }
    expect(presets.Balanced).toBe(balanced);
  });

  it("keeps zero pigment transparent and mixes each fixed color independently of the backing", () => {
    expect(Object.keys(tints)).toEqual(["Neutral / clear", "Graphite smoke", "White frost", "Warm tint"]);
    for (const tint of Object.keys(tints) as Tint[]) {
      for (const backing of [0, 66, 100]) {
        const sample = { ...balanced, tint, backing };
        expect(tintColor({ ...sample, tintOpacity: 0 })).toBe("transparent");
        expect(tintColor({ ...sample, tintOpacity: 100 })).toBe(
          tint === "Neutral / clear" ? "transparent" : `rgb(${tints[tint]} / 1)`
        );
      }
    }
    expect(tintColor({ ...balanced, tint: "Warm tint" })).toBe("rgb(255 210 161 / 0.32)");
    expect(tintColor({ ...balanced, tint: "White frost" })).toBe("rgb(255 255 255 / 0.32)");
  });

  it("applies Crystal Clear to all six lenses, retaining real bend and light with optional dispersion and shadow", () => {
    const { update, mount, scene } = fakeRenderer();
    render(<Lab />);
    click("Workspace");
    select("Material preset", "Crystal Clear");
    const crystal = presets["Crystal Clear"];
    expect(crystal.bend).toBeGreaterThan(0);
    expect(crystal.light).toBeGreaterThan(0);
    expect(crystal).toMatchObject({ tint: "Neutral / clear", tintOpacity: 0, backing: 0, fringe: 0, shadow: 0 });
    const field = screen.getByRole("region", { name: "Experimental material" });
    expect(field.querySelectorAll('[data-glass="true"]')).toHaveLength(6);
    expect(field.style.getPropertyValue("--tint")).toBe("transparent");
    expect(field.style.getPropertyValue("--backing")).toBe("0");
    expect(screen.getByText(/No backing/)).toBeVisible();
    fireEvent.change(slider("Dispersion"), { target: { value: 3 } });
    fireEvent.change(slider("Shadow"), { target: { value: 39 } });
    click("Light");
    expect(update).toHaveBeenLastCalledWith({ ...crystal, fringe: 3, shadow: 39 });
    expect(field.style.getPropertyValue("--tint")).toBe("transparent");
    expect(field.style.getPropertyValue("--backing")).toBe("0");
    expect(mount).toHaveBeenCalledOnce();
    expect(scene).toHaveBeenCalledOnce();
  });

  it("edits one layer at a time and preserves the draft, original pane, motion and optics", () => {
    const { update, scene } = fakeRenderer();
    render(<Lab />);
    click("Compare");
    select("Material preset", "Tilt study");
    const original = screen.getByRole("region", { name: "Original composer" });
    const lab = screen.getByRole("region", { name: "Experimental material" });
    const shadow = lab.style.getPropertyValue("--shadow");
    fireEvent.change(within(lab).getByRole("textbox"), { target: { value: "Held draft" } });
    select("Tint character", "White frost");
    expect(lab.style.getPropertyValue("--tint")).toBe("rgb(255 255 255 / 0.15)");
    fireEvent.change(slider("Readability backing"), { target: { value: 0 } });
    expect(lab.style.getPropertyValue("--backing")).toBe("0");
    expect(lab.style.getPropertyValue("--tint")).toBe("rgb(255 255 255 / 0.15)");
    fireEvent.change(slider("Tint opacity"), { target: { value: 100 } });
    select("Tint character", "Warm tint");
    click("Light");
    expect(within(lab).getByRole("textbox")).toHaveValue("Held draft");
    fireEvent.change(slider("Readability backing"), { target: { value: 100 } });
    expect(lab.style.getPropertyValue("--backing")).toBe("1");
    expect(lab.style.getPropertyValue("--tint")).toBe("rgb(255 210 161 / 1)");
    expect(lab.style.getPropertyValue("--shadow")).toBe(shadow);
    expect(original.style.getPropertyValue("--tint")).toBe("");
    expect(original.style.getPropertyValue("--backing")).toBe("");
    expect(within(original).getByRole("textbox")).toHaveValue("Held draft");
    expect(update).toHaveBeenLastCalledWith({
      ...presets["Tilt study"], tint: "Warm tint", tintOpacity: 100, backing: 100,
    });
    expect(scene).toHaveBeenCalledOnce();
    click("Original");
    expect(screen.getByLabelText("Tint character")).toBeDisabled();
    click("Reset");
    expect(screen.getByLabelText("Tint character")).toHaveValue("Graphite smoke");
    expect(slider("Readability backing")).toHaveValue("66");
    expect(slider("Tint opacity")).toHaveValue("32");
  });

  it("hides all readability aids with content without losing settings or the wallpaper in fallback", async () => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
    localImages();
    render(<Lab />);
    pick(png());
    const image = await screen.findByRole("button", { name: "Custom" });
    click("Workspace");
    select("Material preset", "Crystal Clear");
    select("Tint character", "Warm tint");
    fireEvent.change(slider("Tint opacity"), { target: { value: 30 } });
    fireEvent.change(slider("Readability backing"), { target: { value: 100 } });
    const field = screen.getByRole("region", { name: "Experimental material" });
    click("Content");
    expect(field.style.getPropertyValue("--backing")).toBe("0");
    expect(field.style.getPropertyValue("--tint")).toBe("rgb(255 210 161 / 0.3)");
    expect(slider("Readability backing")).toHaveValue("100");
    click("Content");
    expect(field.style.getPropertyValue("--backing")).toBe("1");
    expect(image).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("status")).toHaveTextContent("CSS fallback");
  });

  it("suspends both layers under reduced transparency and restores the chosen clear material", () => {
    fakeRenderer();
    const signal = new EventTarget();
    vi.spyOn(window, "matchMedia").mockImplementation(() => Object.assign(signal, { matches: false }) as MediaQueryList);
    const reduce = (matches: boolean) => act(() => {
      signal.dispatchEvent(Object.assign(new Event("change"), { matches }));
    });
    render(<Lab />);
    click("Workspace");
    select("Material preset", "Crystal Clear");
    reduce(true);
    expect(document.querySelectorAll('[data-solid="true"]')).toHaveLength(6);
    expect(screen.getByLabelText("Tint character")).toBeDisabled();
    expect(slider("Tint opacity")).toBeDisabled();
    expect(slider("Readability backing")).toBeDisabled();
    reduce(false);
    expect(document.querySelectorAll('[data-glass="true"]')).toHaveLength(6);
    expect(screen.getByLabelText("Material preset")).toHaveValue("Crystal Clear");
    expect(slider("Tint opacity")).toHaveValue("0");
    expect(slider("Readability backing")).toHaveValue("0");
  });
});

describe("KM-04A shared environmental illumination", () => {
  const recipe = {
    tint: "Neutral / clear", tintOpacity: 8, backing: 44, bend: 7, shoulder: 34, falloff: 2.9,
    fringe: 1.3, radius: 48, angle: 292, light: 95, lift: 14, blur: 21, shadow: 100, roll: 0, pitch: 0,
  };

  function importedScene() {
    localImages();
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 0, 400, 400));
    vi.spyOn(window, "matchMedia").mockImplementation(query =>
      Object.assign(new EventTarget(), { matches: query.includes("reduced-motion") }) as MediaQueryList);
    const pixels = new Uint8ClampedArray(64 * 64 * 4);
    for (let i = 0; i < 64 * 64; i++) {
      pixels.set(i % 64 > 39 ? [255, 152, 53, 255] : [0, 0, 0, 255], i * 4);
    }
    const sample = vi.spyOn(wallpaper, "sampleWallpaper").mockReturnValue(pixels);
    const api = fakeRenderer();
    render(<Lab />);
    click("Workspace");
    click("Load operator recipe");
    pick(png());
    return { sample, ...api };
  }

  it("exposes the operator workspace without modifying the preset registry or Reset", () => {
    const { update } = fakeRenderer();
    const original = location.href;
    try {
      history.replaceState({}, "", "?operator=1");
      render(<Lab />);
      expect(screen.getByLabelText("Material preset")).toHaveValue("Custom");
      expect(screen.getByRole("button", { name: "Workspace" })).toHaveAttribute("aria-pressed", "true");
      expect(screen.getByRole("button", { name: "Wallpaper" })).toHaveAttribute("aria-pressed", "true");
      click("Manual");
      expect(update).toHaveBeenLastCalledWith(recipe);
      select("Material preset", "Crystal Clear");
      expect(update).toHaveBeenLastCalledWith(presets["Crystal Clear"]);
      expect(presets["Crystal Clear"]).not.toEqual(recipe);
      click("Load operator recipe");
      expect(update).toHaveBeenLastCalledWith(recipe);
      click("Reset");
      expect(update).toHaveBeenLastCalledWith(balanced);
      expect(screen.getByRole("button", { name: "Manual" })).toHaveAttribute("aria-pressed", "true");
      expect(Object.keys(presets)).toHaveLength(10);
    } finally {
      history.replaceState({}, "", original);
    }
  });

  it("shares one crop and preserves manual values, independent color, both endpoints and the draft", async () => {
    const { update, sample, mount } = importedScene();
    await screen.findByRole("button", { name: "Custom" });
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "Preserve this draft" } });
    const pane = screen.getByRole("region", { name: "Experimental material" });
    expect(pane.querySelectorAll('[data-glass="true"]')).toHaveLength(6);
    expect(update).toHaveBeenLastCalledWith(recipe);
    const manualShadow = pane.style.getPropertyValue("--shadow");
    click("Wallpaper");
    expect(slider("Light angle")).toHaveValue("292");
    expect(slider("Intensity")).toHaveValue("95");
    expect(slider("Light angle")).toBeDisabled();
    fireEvent.change(slider("Environmental color influence"), { target: { value: 0 } });
    const lit = update.mock.lastCall![0];
    expect(lit).toMatchObject({ ...recipe, angle: 0, light: expect.any(Number), highlight: neutral });
    expect(pane.style.getPropertyValue("--shadow")).not.toBe(manualShadow);
    expect(pane.style.getPropertyValue("--tint")).toBe("transparent");
    expect(pane.style.getPropertyValue("--backing")).toBe("0.44");
    click("Blended");
    fireEvent.change(slider("Wallpaper blend"), { target: { value: 0 } });
    expect(update).toHaveBeenLastCalledWith(recipe);
    expect(pane.style.getPropertyValue("--shadow")).toBe(manualShadow);
    fireEvent.change(slider("Wallpaper blend"), { target: { value: 100 } });
    expect(update).toHaveBeenLastCalledWith(lit);
    fireEvent.change(slider("Environmental color influence"), { target: { value: 100 } });
    const warm = update.mock.lastCall![0];
    expect(warm.highlight[0]).toBeGreaterThan(warm.highlight[2]);
    expect({ ...warm, highlight: neutral }).toEqual(lit);
    click("Light");
    click("Manual");
    expect(update).toHaveBeenLastCalledWith(recipe);
    expect(input).toHaveValue("Preserve this draft");
    expect(mount).toHaveBeenCalledOnce();
    expect(sample).toHaveBeenCalledOnce();
  });

  it("retires a pending crop on replacement and falls back cleanly on denied pixels", async () => {
    const { sample, update } = importedScene();
    await screen.findByRole("button", { name: "Custom" });
    click("Wallpaper");
    expect(screen.getByText("Directional")).toBeVisible();
    const horizontal = slider("Horizontal position");
    sample.mockImplementationOnce(() => { throw new Error("Private details"); });
    fireEvent.change(horizontal, { target: { value: 100 } });
    pick(png());
    await screen.findByText(/Pixels unavailable/);
    expect(update).toHaveBeenLastCalledWith({ ...recipe, ...studio });
    expect(screen.queryByText("Private details")).toBeNull();
    expect(sample.mock.calls[1][0].src).toBe("blob:km-test-2");
    fireEvent.change(horizontal, { target: { value: 20 } });
    await screen.findByText("Directional");
    expect(sample.mock.lastCall![0].src).toBe("blob:km-test-2");
    expect(sample.mock.lastCall![1].left).toBeCloseTo(-12.8);
    click("Icon button");
    click("Original");
    expect(screen.getByRole("button", { name: "Blended" })).toBeDisabled();
    expect(slider("Environmental color influence")).toBeDisabled();
  });
});
