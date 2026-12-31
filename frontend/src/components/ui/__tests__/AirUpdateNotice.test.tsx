import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AirUpdateNotice } from "../AirUpdateNotice";

const currentId = "11111111-1111-1111-1111-111111111111";
const nextId = "22222222-2222-2222-2222-222222222222";

describe("AirUpdateNotice", () => {
  beforeEach(() => {
    vi.stubGlobal("__AIR_BUILD_ID__", currentId);
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ id: nextId }), {
      headers: { "content-type": "application/json" },
    })));
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("does not request metadata or show a notice for an ordinary build", () => {
    vi.stubGlobal("__AIR_BUILD_ID__", "");
    render(<AirUpdateNotice />);
    expect(fetch).not.toHaveBeenCalled();
    expect(screen.queryByText("New version available")).toBeNull();
  });

  it("shows the update without prompting or discarding the existing draft until Reload is chosen", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<><textarea aria-label="Draft" defaultValue="synthetic unsent draft" /><AirUpdateNotice /></>);
    const draft = screen.getByRole("textbox", { name: "Draft" }) as HTMLTextAreaElement;
    const reload = await screen.findByRole("button", { name: "Reload" });
    expect(confirm).not.toHaveBeenCalled();
    expect(draft.value).toBe("synthetic unsent draft");
    fireEvent.click(reload);
    expect(confirm).toHaveBeenCalledWith(expect.stringMatching(/Unsent drafts.*may be lost.*Cancel to keep working/));
    expect(draft.value).toBe("synthetic unsent draft");
    expect(screen.getByRole("button", { name: "Reload" })).toBe(reload);
    fireEvent.click(reload);
    expect(confirm).toHaveBeenCalledTimes(2);
  });
});
