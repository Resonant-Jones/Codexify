import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { GreetingBackdropContext, LandingGreeting } from "./LandingGreeting";
import { luminanceProfile, resolveBackdropPalette, useBackdropLuminance } from "@/theme/backdropLuminance";

vi.mock("@/theme/backdropLuminance", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/theme/backdropLuminance")>(),
  useBackdropLuminance: vi.fn(),
}));

const black = { r: 0, g: 0, b: 0 };
const white = { r: 255, g: 255, b: 255 };
const backdrop = {
  src: "wallpaper.png",
  elementRef: { current: null },
  wash: { color: black, startAlpha: 0, endAlpha: 0 },
  underlay: { top: black, bottom: black },
  mode: "dark" as const,
};

function renderGreeting(withWallpaper = true) {
  return render(
    <GreetingBackdropContext.Provider value={withWallpaper ? backdrop : null}>
      <LandingGreeting>Where should we begin?</LandingGreeting>
    </GreetingBackdropContext.Provider>
  );
}

describe("LandingGreeting", () => {
  it("uses a responsive title-scale, balanced greeting", () => {
    vi.mocked(useBackdropLuminance).mockReturnValue(resolveBackdropPalette({ profile: null, mode: "light" }));
    renderGreeting(false);
    const heading = screen.getByRole("heading", { name: "Where should we begin?" });
    expect(heading).toHaveClass("font-semibold");
    expect(heading).toHaveClass("text-[length:clamp(28px,4.5vw,44px)]");
    expect(heading.style.lineHeight).toBe("1.16");
  });
  it.each([black, white])("uses a bare adaptive foreground on a uniform background", (pixel) => {
    const contrast = resolveBackdropPalette({ profile: luminanceProfile([pixel]), mode: "dark" });
    vi.mocked(useBackdropLuminance).mockReturnValue(contrast);
    renderGreeting();
    expect(screen.getByRole("heading", { name: "Where should we begin?" })).toHaveStyle({ color: `rgb(${contrast.foreground.r}, ${contrast.foreground.g}, ${contrast.foreground.b})` });
    expect(screen.queryByTestId("guardian-greeting-scrim")).not.toBeInTheDocument();
    expect(useBackdropLuminance).toHaveBeenCalledWith(expect.objectContaining({ src: backdrop.src, enabled: true }));
  });

  it("adds a localized scrim for mixed contrast and removes it when no longer needed", () => {
    vi.mocked(useBackdropLuminance).mockReturnValue(resolveBackdropPalette({ profile: luminanceProfile([black, white]), mode: "dark" }));
    const view = renderGreeting();
    expect(screen.getByTestId("guardian-greeting-scrim")).toHaveAttribute("aria-hidden", "true");
    vi.mocked(useBackdropLuminance).mockReturnValue(resolveBackdropPalette({ profile: luminanceProfile([black]), mode: "dark" }));
    view.rerender(<GreetingBackdropContext.Provider value={backdrop}><LandingGreeting>Where should we begin?</LandingGreeting></GreetingBackdropContext.Provider>);
    expect(screen.queryByTestId("guardian-greeting-scrim")).not.toBeInTheDocument();
  });

  it("keeps the original theme foreground and never shades a non-wallpaper surface", () => {
    vi.mocked(useBackdropLuminance).mockReturnValue(resolveBackdropPalette({ profile: null, mode: "dark" }));
    renderGreeting(false);
    expect(screen.queryByTestId("guardian-greeting-scrim")).not.toBeInTheDocument();
    expect(useBackdropLuminance).toHaveBeenCalledWith(expect.objectContaining({ src: null, enabled: false }));
  });

  it("backs an unavailable wallpaper sample instead of exposing unguarded text", () => {
    vi.mocked(useBackdropLuminance).mockReturnValue(resolveBackdropPalette({ profile: null, mode: "dark" }));
    renderGreeting();
    expect(screen.getByTestId("guardian-greeting-scrim")).toBeInTheDocument();
  });
});
