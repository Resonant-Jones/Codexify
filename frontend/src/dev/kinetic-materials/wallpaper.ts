import type { CSSProperties } from "react";

import { resolution } from "./illumination";

export type Wallpaper = string | HTMLImageElement;
export type Placement = { fit: "Cover" | "Contain"; x: number; y: number };
export const centered: Placement = { fit: "Cover", x: 50, y: 50 };

// CSS positions are fractions of the space left after fitting, including
// negative space when a cover crop extends outside the viewport.
export function imageRect(
  viewport: { width: number; height: number },
  image: Pick<HTMLImageElement, "naturalWidth" | "naturalHeight">,
  placement: Placement,
) {
  const fit = placement.fit === "Cover" ? Math.max : Math.min;
  const scale = fit(viewport.width / image.naturalWidth, viewport.height / image.naturalHeight);
  const width = image.naturalWidth * scale;
  const height = image.naturalHeight * scale;
  return {
    width, height,
    left: (viewport.width - width) * placement.x / 100,
    top: (viewport.height - height) * placement.y / 100,
  };
}

export function wallpaperStyle(source: Wallpaper, placement: Placement): CSSProperties {
  return {
    backgroundImage: `url("${typeof source === "string" ? source : source.src}")`,
    backgroundSize: placement.fit.toLowerCase(),
    backgroundPosition: `${placement.x}% ${placement.y}%`,
    backgroundRepeat: "no-repeat",
  };
}

// Use the same imageRect as the optical sampler. The frame is dimensionless
// apart from the fixed sample grid, so resizing at a fixed ratio is free.
export function analysisFrame(
  viewport: { width: number; height: number },
  image: Pick<HTMLImageElement, "naturalWidth" | "naturalHeight">,
  placement: Placement,
) {
  const rect = imageRect(viewport, image, placement);
  const round = (n: number) => Math.round(n * 10000) / 10000;
  return {
    left: round(rect.left * resolution / viewport.width),
    top: round(rect.top * resolution / viewport.height),
    width: round(rect.width * resolution / viewport.width),
    height: round(rect.height * resolution / viewport.height),
    aspect: round(viewport.width / viewport.height),
  };
}

export function sampleWallpaper(image: HTMLImageElement, frame: ReturnType<typeof analysisFrame>) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = resolution;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) throw new Error("Wallpaper sampling unavailable");
  ctx.fillStyle = "#152032"; // .km-scene's matte, including transparent image pixels
  ctx.fillRect(0, 0, resolution, resolution);
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(image, frame.left, frame.top, frame.width, frame.height);
  return ctx.getImageData(0, 0, resolution, resolution).data;
}

export const limits = { bytes: 20 * 1024 ** 2, side: 8192, pixels: 16 * 1024 ** 2 };
export const formats = "image/png,image/jpeg,image/webp";
const invalid = "This image could not be decoded. Try a still PNG, JPEG or WebP.";
class WallpaperError extends Error {}
const animated = "Animated images are unsupported. Choose a still PNG, JPEG or WebP.";

// Check dimensions before asking the browser to allocate a decoded raster.
// The browser still has to decode the entire file successfully.
function dimensions(view: DataView) {
  const u8 = (i: number) => view.getUint8(i);
  const tag = (i: number) => String.fromCharCode(u8(i), u8(i + 1), u8(i + 2), u8(i + 3));
  if (view.getUint32(0) === 0x89504e47 && view.getUint32(4) === 0x0d0a1a0a && tag(12) === "IHDR") {
    for (let i = 8; i + 12 <= view.byteLength; i += 12 + view.getUint32(i)) {
      if (tag(i + 4) === "acTL") throw new WallpaperError(animated);
      if (tag(i + 4) === "IDAT") break;
    }
    return [view.getUint32(16), view.getUint32(20)];
  }
  if (view.getUint16(0) === 0xffd8) {
    let i = 2;
    while (i < view.byteLength && u8(i) === 0xff) {
      while (u8(i) === 0xff) i++;
      const marker = u8(i++);
      const length = view.getUint16(i);
      if (length < 2 || marker === 0xda || marker === 0xd9) break;
      if (marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker)) {
        return [view.getUint16(i + 5), view.getUint16(i + 3)];
      }
      i += length;
    }
  }
  if (tag(0) === "RIFF" && tag(8) === "WEBP") {
    switch (tag(12)) {
      case "VP8X":
        if (u8(20) & 2) throw new WallpaperError(animated);
        return [1 + (view.getUint32(24, true) & 0xffffff), 1 + (view.getUint32(26, true) >>> 8)];
      case "VP8 ":
        return [view.getUint16(26, true) & 0x3fff, view.getUint16(28, true) & 0x3fff];
      case "VP8L": {
        const size = view.getUint32(21, true);
        return [1 + (size & 0x3fff), 1 + ((size >>> 14) & 0x3fff)];
      }
    }
  }
  throw new WallpaperError(invalid);
}

function checkSize(width: number, height: number) {
  if (!width || !height) throw new WallpaperError(invalid);
  if (Math.max(width, height) > limits.side || width * height > limits.pixels) {
    throw new WallpaperError("Image too large. Use up to 8192 px per side and 16,777,216 pixels total.");
  }
}

export function importError(error: unknown) {
  return error instanceof WallpaperError ? error.message : invalid;
}

export async function decodeWallpaper(file: File, signal: AbortSignal) {
  if (file.size > limits.bytes) throw new WallpaperError("Image too large. Choose a file up to 20 MiB.");
  if (file.type && !formats.split(",").includes(file.type)) throw new WallpaperError(invalid);
  try {
    const [width, height] = dimensions(new DataView(await file.arrayBuffer()));
    checkSize(width, height);
  } catch (error) {
    if (error instanceof WallpaperError) throw error;
    throw new WallpaperError(invalid);
  }
  signal.throwIfAborted();
  const image = new Image();
  const url = URL.createObjectURL(file);
  const cancel = () => image.removeAttribute("src");
  signal.addEventListener("abort", cancel);
  try {
    image.src = url;
    await image.decode();
    signal.throwIfAborted();
    checkSize(image.naturalWidth, image.naturalHeight);
    return image;
  } catch (error) {
    URL.revokeObjectURL(url);
    if (error instanceof WallpaperError) throw error;
    throw new WallpaperError(invalid);
  } finally {
    signal.removeEventListener("abort", cancel);
  }
}
