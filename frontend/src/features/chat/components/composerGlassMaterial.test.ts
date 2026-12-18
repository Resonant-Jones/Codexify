import { describe, expect, it } from "vitest";
import { resolveComposerGlassMaterial } from "./composerGlassMaterial";

describe("composer glass material", () => {
  it("uses an opaque theme token with no blur for Solid", () => {
    const material = resolveComposerGlassMaterial("solid", true, "wallpaper.png");
    expect(material.style).toMatchObject({ background: "var(--surface-sheet)", backdropFilter: "none", WebkitBackdropFilter: "none" });
    expect(material.refractiveWallpaper).toBeNull();
  });

  it("uses CSS diffusion without mounting refraction for Frosted", () => {
    const material = resolveComposerGlassMaterial("frosted", true, "wallpaper.png");
    expect(material.style.backdropFilter).toContain("blur(");
    expect(material.refractiveWallpaper).toBeNull();
  });

  it("falls back to optical glass without a wallpaper source", () => {
    expect(resolveComposerGlassMaterial("refractive", true, null).renderer).toBe("frosted");
  });
});
