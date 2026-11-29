import { useId, type ReactNode } from "react";
import { Music2 } from "lucide-react";
import type { ImportedSpotifyLink, ImportedSpotifyWidget } from "./importedSpotifyMarkup";
import { ImportedSpotifyPlayer } from "./ImportedSpotifyPlayer";
import { SpotifyArtwork } from "./SpotifyArtwork";

const cardClass = "not-prose my-3 w-full max-w-[38rem] min-w-0 overflow-hidden rounded-2xl border border-white/15 bg-[#121218] text-white shadow-lg";

export function SpotifyPlaylist({ playlist }: { playlist: Extract<ImportedSpotifyWidget, { kind: "spotify-playlist" }> }) {
  const titleId = useId();
  return (
    <span role="group" aria-labelledby={titleId} className={`${cardClass} inline-grid gap-3 p-4 align-top`}>
      <span className="grid min-w-0 grid-cols-[auto_minmax(0,1fr)] items-center gap-4">
        <SpotifyArtwork link={playlist.link} className="w-20 rounded-md sm:w-28" />
        <span className="min-w-0">
          <strong id={titleId} className="block break-words text-xl leading-tight tracking-tight sm:text-2xl">{playlist.title}</strong>
          {playlist.details.map((detail, index) => (
            <span key={index} className="mt-1 block break-words text-xs leading-relaxed text-slate-300">{detail}</span>
          ))}
        </span>
      </span>
      <span className="block min-w-0 border-t border-white/10 pt-3">
        <ImportedSpotifyPlayer link={playlist.link} title={playlist.title} />
      </span>
    </span>
  );
}

export function SpotifyTrackList({ children }: { children: ReactNode }) {
  return (
    <section className={cardClass} aria-label="Spotify tracks">
      <div className="flex items-center gap-2 border-b border-white/10 px-4 py-3 text-sm font-semibold">
        <Music2 aria-hidden="true" className="size-4 text-violet-200" />
        Spotify tracks
      </div>
      <ul aria-label="Archived track picks" className="m-0 list-none divide-y divide-white/10 p-0">
        {children}
      </ul>
    </section>
  );
}

export function SpotifyTrackRow({ link, children }: { link: ImportedSpotifyLink; children: ReactNode }) {
  return (
    <li className="grid min-w-0 grid-cols-[auto_minmax(0,1fr)] items-start gap-3 px-4 py-3">
      <SpotifyArtwork link={link} className="w-11 rounded-sm" />
      <div className="min-w-0 self-center">
        <ImportedSpotifyPlayer link={link} trackDetails={children ?? null} />
      </div>
    </li>
  );
}
