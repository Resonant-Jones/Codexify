import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Lab } from "@/dev/kinetic-materials/Lab";
import { balanced, controls, presets, type Axis } from "@/dev/kinetic-materials/material";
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

describe("KM-01 isolated workshop", () => {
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
    signal(false);
    expect(mount).toHaveBeenCalledTimes(2);
    expect(slider("Bend")).toBeEnabled();
    click("Original");
    const panel = within(screen.getByRole("complementary"));
    expect(panel.getAllByRole("slider").every(element => element.hasAttribute("disabled"))).toBe(true);
  });
});
