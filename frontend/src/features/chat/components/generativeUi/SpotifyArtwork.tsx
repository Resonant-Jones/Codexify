import { useEffect, useRef, useState } from "react";
import { Music2 } from "lucide-react";
import type { ImportedSpotifyLink } from "./importedSpotifyMarkup";

const artworkHosts = new Set([
  "i.scdn.co",
  "mosaic.scdn.co",
  "image-cdn-fa.spotifycdn.com",
  "image-cdn-ak.spotifycdn.com",
]);

function readArtwork(data: { thumbnail_url?: unknown }): string | null {
  if (typeof data?.thumbnail_url !== "string") return null;
  try {
    const url = new URL(data.thumbnail_url);
    return url.protocol === "https:" && !url.port && !url.username && !url.password &&
      artworkHosts.has(url.hostname) ? url.href : null;
  } catch {
    return null;
  }
}

export function SpotifyArtwork({ link, className }: { link: ImportedSpotifyLink; className: string }) {
  const imageSlot = useRef<HTMLSpanElement>(null);
  const [artwork, setArtwork] = useState<{ resource: string; src: string } | null>(null);
  const resource = `https://open.spotify.com/${link.resource}/${encodeURIComponent(link.id)}`;
  const src = artwork?.resource === resource ? artwork.src : null;

  useEffect(() => {
    if (!imageSlot.current || typeof IntersectionObserver === "undefined") return;
    const controller = new AbortController();
    const observer = new IntersectionObserver((entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      observer.disconnect();
      void fetch(`https://open.spotify.com/oembed?url=${encodeURIComponent(resource)}`, {
        credentials: "omit",
        referrerPolicy: "no-referrer",
        redirect: "error",
        signal: controller.signal,
      }).then(async (response) => {
        const url = response.ok ? readArtwork(await response.json()) : null;
        if (url && !controller.signal.aborted) setArtwork({ resource, src: url });
      }).catch(() => { /* The fallback remains visible if Spotify has no cover. */ });
    }, { rootMargin: "160px" });
    observer.observe(imageSlot.current);
    return () => {
      observer.disconnect();
      controller.abort();
    };
  }, [resource]);

  return (
    <span
      ref={imageSlot}
      data-spotify-artwork={link.resource}
      className={`grid aspect-square shrink-0 place-items-center bg-[linear-gradient(145deg,#35304b,#171921_72%)] text-violet-200/75 ${className}`}
    >
      {src ? (
        <img src={src} alt="" className="size-full object-contain" referrerPolicy="no-referrer" onError={() => setArtwork(null)} />
      ) : <Music2 aria-hidden="true" className="size-1/3" />}
    </span>
  );
}
