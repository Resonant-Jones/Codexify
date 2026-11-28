import {
  getRuntimeConfigSync,
  resolveBackendUrl,
} from "@/lib/runtimeConfig";

const MEDIA_SOURCE_FIELDS = [
  "src_url",
  "srcUrl",
  "image_url",
  "imageUrl",
  "url",
  "src",
  "path",
] as const;

function asNonEmptyString(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function isDirectlyRenderableUrl(value: string): boolean {
  return /^(?:https?:|data:|blob:)/i.test(value) || value.startsWith("//");
}

function splitPathAndSuffix(value: string): { path: string; suffix: string } {
  const queryIndex = value.indexOf("?");
  const hashIndex = value.indexOf("#");
  const cutIndex =
    queryIndex === -1 ? hashIndex :
      hashIndex === -1 ? queryIndex :
        Math.min(queryIndex, hashIndex);

  if (cutIndex === -1) {
    return { path: value, suffix: "" };
  }

  return {
    path: value.slice(0, cutIndex),
    suffix: value.slice(cutIndex),
  };
}

function normalizeRelativeMediaPath(path: string): string | null {
  if (!path) return null;
  if (path === "/media" || path.startsWith("/media/")) return path;
  if (path === "media" || path.startsWith("media/")) return `/${path}`;
  return null;
}

function classifyPathname(value: string): string {
  const trimmed = asNonEmptyString(value);
  if (!trimmed) return "";
  if (/^data:/i.test(trimmed)) return "";

  if (/^(?:https?:)?\/\//i.test(trimmed)) {
    try {
      return new URL(trimmed, "http://placeholder").pathname || "";
    } catch {
      return splitPathAndSuffix(trimmed).path;
    }
  }

  return splitPathAndSuffix(trimmed).path;
}

export function resolveMediaSrc(src: string): string {
  const trimmed = asNonEmptyString(src);
  if (!trimmed) return "";
  if (isDirectlyRenderableUrl(trimmed)) return trimmed;

  const { path, suffix } = splitPathAndSuffix(trimmed);
  const normalizedMediaPath = normalizeRelativeMediaPath(path);
  if (!normalizedMediaPath) return trimmed;

  return `${resolveBackendUrl(normalizedMediaPath)}${suffix}`;
}

export function extractBackendMediaPath(
  src: string | null | undefined
): string | null {
  const trimmed = asNonEmptyString(src);
  if (!trimmed) return null;
  if (/^(?:data:|blob:)/i.test(trimmed) || trimmed.startsWith("//")) {
    return null;
  }

  const { path } = splitPathAndSuffix(trimmed);
  const normalizedRelativeMediaPath = normalizeRelativeMediaPath(path);
  if (normalizedRelativeMediaPath) {
    return normalizedRelativeMediaPath;
  }

  if (!/^https?:\/\//i.test(trimmed)) {
    return null;
  }

  const runtimeConfig = getRuntimeConfigSync();
  const backendBaseUrl = asNonEmptyString(runtimeConfig.backendBaseUrl);
  if (!/^(?:https?:)\/\//i.test(backendBaseUrl)) {
    return null;
  }

  try {
    const parsedSrc = new URL(trimmed);
    const parsedBackendBaseUrl = new URL(backendBaseUrl);
    if (parsedSrc.origin !== parsedBackendBaseUrl.origin) {
      return null;
    }

    return normalizeRelativeMediaPath(parsedSrc.pathname);
  } catch {
    return null;
  }
}

/**
 * Resolve an assistant-supplied image only when its *canonical* destination is
 * inside the configured backend's media route. Other media consumers may
 * intentionally accept external or local data sources; don't use their looser
 * resolver as an authorization check here.
 */
export function resolveAssistantImageSrc(src: string): string | null {
  const raw = asNonEmptyString(src);
  const absolute = /^https?:\/\//i.test(raw);
  const { path, suffix } = splitPathAndSuffix(raw);
  const relativePath = normalizeRelativeMediaPath(path);
  if (!absolute && relativePath === null) return null;

  const config = getRuntimeConfigSync();
  const browserOrigin =
    config.mode === "web" && typeof window !== "undefined"
      ? window.location.origin
      : undefined;
  try {
    const mediaRoot = new URL(resolveBackendUrl("/media", config), browserOrigin);
    const candidate = new URL(absolute ? raw : `${relativePath}${suffix}`, mediaRoot.origin);
    if (
      !/^https?:$/.test(mediaRoot.protocol) ||
      candidate.origin !== mediaRoot.origin ||
      candidate.username || candidate.password ||
      (candidate.pathname !== mediaRoot.pathname &&
        !candidate.pathname.startsWith(`${mediaRoot.pathname}/`))
    ) {
      return null;
    }
    // A decoded path segment must not redefine a route delimiter.
    if (candidate.pathname.split("/").some((segment) => {
      const decoded = decodeURIComponent(segment);
      return decoded.includes("/") || decoded.includes("\\") ||
        Array.from(decoded).some((char) => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127);
    })) {
      return null;
    }
    return absolute || /^https?:\/\//i.test(config.backendBaseUrl)
      ? candidate.href
      : candidate.href.slice(candidate.origin.length);
  } catch {
    return null;
  }
}

export function normalizeMediaUrl(srcUrl: string | null | undefined): string {
  const trimmed = asNonEmptyString(srcUrl);
  if (!trimmed) return "";
  return resolveMediaSrc(trimmed);
}

export function isImageMediaUrl(src: string): boolean {
  const trimmed = asNonEmptyString(src);
  if (!trimmed) return false;
  if (/^data:image\//i.test(trimmed)) return true;

  const pathname = classifyPathname(trimmed).toLowerCase();
  return (
    pathname.endsWith(".png") ||
    pathname.endsWith(".jpg") ||
    pathname.endsWith(".jpeg") ||
    pathname.endsWith(".webp")
  );
}

export function isPdfMediaUrl(src: string): boolean {
  const trimmed = asNonEmptyString(src);
  if (!trimmed) return false;
  if (/^data:application\/pdf(?:[;,]|$)/i.test(trimmed)) return true;

  return classifyPathname(trimmed).toLowerCase().endsWith(".pdf");
}

export function resolveMediaAssetSrc(
  media: Record<string, unknown> | null | undefined
): string {
  if (!media || typeof media !== "object") return "";

  // Backend image payloads use `src_url` as the canonical asset field.
  for (const field of MEDIA_SOURCE_FIELDS) {
    const candidate = asNonEmptyString(media[field]);
    if (candidate) return resolveMediaSrc(candidate);
  }

  return "";
}
