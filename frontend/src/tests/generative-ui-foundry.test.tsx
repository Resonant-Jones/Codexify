import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { Foundry, inspectFixture } from "../generative-ui-foundry";
import { OPENUI_FOUNDATION_COMPONENT_NAMES } from "../features/chat/components/generativeUi/openuiFoundationLibrary";

beforeEach(() => vi.stubEnv("VITE_GENERATIVE_UI", "true"));
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const change = (name: string, value: string) =>
  fireEvent.change(screen.getByRole("combobox", { name }), { target: { value } });
const stage = () => within(screen.getByRole("region"));
const specimen = (name: string) => stage().getByTestId("openui-foundation-" + name);

describe("Native Foundry", () => {
  it("respects the existing opt-in", () => {
    vi.stubEnv("VITE_GENERATIVE_UI", "false");
    render(<Foundry />);
    expect(screen.queryByRole("region")).toBeNull();
  });

  it("mounts every registered specimen together and individually", async () => {
    render(<Foundry />);
    expect(OPENUI_FOUNDATION_COMPONENT_NAMES).toHaveLength(8);
    await screen.findByRole("table");
    const names = OPENUI_FOUNDATION_COMPONENT_NAMES.map(name => name.slice("Codexify".length));
    for (const name of names) specimen(name.toLowerCase());
    for (const name of names) {
      click(name);
      specimen(name.toLowerCase());
      specimen("stack");
      expect(screen.queryByRole("alert")).toBeNull();
    }
  });

  it("changes supported variants and exposes the numbered ul discrepancy", () => {
    render(<Foundry />);
    click("Text");
    const original = specimen("text").style.cssText;
    change("Size", "lg");
    change("Emphasis", "strong");
    expect(specimen("text").style.cssText).not.toBe(original);
    click("Heading");
    change("Level", "4");
    stage().getByRole("heading", { level: 4 });
    click("List");
    change("Markers", "Numbers");
    expect(stage().getByRole("list").tagName).toBe("UL");
    expect(specimen("list").dataset.ordered).toBe("true");
    screen.getByText(/still emits ul/);
    click("Stack");
    change("Direction", "horizontal");
    change("Wrap", "No");
    expect(specimen("stack").style.flexWrap).toBe("nowrap");
    expect(specimen("stack").style.flexDirection).toBe("row");
    click("Card");
    change("Heading", "Hidden");
    expect(stage().queryByRole("heading")).toBeNull();
    click("Badge");
    change("Tone", "danger");
    expect(specimen("badge").style.cssText).toContain("--danger");
    click("Metric");
    change("Metric", "Pages");
    stage().getByText("684");
    click("Progress");
    change("Progress", "5");
    change("Status", "Hidden");
    expect(stage().getByRole("progressbar", { name: "Monthly goal" }).getAttribute("aria-valuetext")).toBe("100%");
    expect(stage().queryByText("Goal reached")).toBeNull();
  });

  it("keeps rejection recoverable and width local", () => {
    render(<Foundry />);
    click("Desktop");
    expect(screen.getByRole("button", { name: "Desktop" }).getAttribute("aria-pressed")).toBe("true");
    click("Try invalid root");
    stage().getByRole("alert");
    expect(stage().queryByRole("progressbar")).toBeNull();
    click("Restore specimen");
    stage().getByRole("progressbar");
    expect(document.querySelector("iframe")).toBeNull();
  });

  it("admits only fixed native foundation programs", () => {
    const props = { libraryVersion: 2, program: 'root = CodexifyStack("vertical", [CodexifyText("Book")])' };
    const valid = { version: 1, kind: "native", component: "openui.program", layout: "wide", props };
    expect(inspectFixture(valid)).toBeTruthy();
    for (const input of [null, { ...valid, kind: "sandbox" }, { ...valid, component: "unknown" },
      { ...valid, props: { ...props, libraryVersion: 1 } },
      { ...valid, props: { ...props, program: 'root = CodexifyStack("vertical", [Button("Run")])' } },
    ]) expect(inspectFixture(input)).toBeNull();
  });
});
