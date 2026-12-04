import { useId, useState, type ReactNode } from "react";
import { Play, X } from "lucide-react";
import { cn } from "@/lib/utils";
import type { ImportedSpotifyLink } from "./importedSpotifyMarkup";

export function ImportedSpotifyPlayer({ link, title, trackDetails }: {
  link: ImportedSpotifyLink;
  title?: string;
  trackDetails?: ReactNode;
}) {
  const playerId = useId();
  const [playerOpen, setPlayerOpen] = useState(false);
  const name = title || link.label;
  const action = playerOpen ? "Hide Spotify player" : "Show Spotify player";
  const path = `${link.resource}/${encodeURIComponent(link.id)}`;
  const PlayerIcon = playerOpen ? X : Play;
  const trackRow = trackDetails !== undefined;
  const Controls = trackRow ? "div" : "span";

  return (
    <>
      <Controls className={cn(title && "inline-flex flex-wrap items-center gap-2", trackRow && "flex min-w-0 items-center justify-between gap-3")}>
        <Controls className={cn(trackRow && "min-w-0 flex-1")}>
          <a
            href={`https://open.spotify.com/${path}`}
            target="_blank"
            rel="noopener noreferrer"
            className={cn(
              title && "inline-flex min-h-8 items-center rounded-full border border-white/20 px-3 text-xs font-medium text-white hover:bg-white/10",
              trackRow && "break-words text-[15px] font-semibold text-white hover:underline",
              !title && !trackRow && "break-words text-blue-500 hover:underline",
            )}
          >
            {link.label}
          </a>
          {trackRow && <div className="mt-0.5 break-words text-xs leading-relaxed text-slate-300">{trackDetails}</div>}
        </Controls>
        <button
          type="button"
          aria-label={`${action} for ${name}`}
          aria-expanded={playerOpen}
          aria-controls={playerId}
          title={action}
          onClick={() => setPlayerOpen((open) => !open)}
          className={cn(
            title && "inline-flex min-h-8 items-center gap-1.5 rounded-full bg-violet-200 px-3 text-xs font-semibold !text-[#1c132a] hover:bg-white",
            trackRow && "inline-grid size-8 shrink-0 place-items-center rounded-full border border-white/15 bg-white/5 !text-violet-100 hover:bg-white/15",
            !title && !trackRow && "ml-1 inline-grid size-7 place-items-center rounded-md align-middle text-[var(--muted)] hover:bg-[var(--panel-bg)] hover:text-[var(--text)]",
          )}
        >
          <PlayerIcon aria-hidden="true" className="size-3.5" />
          {title ? (playerOpen ? "Hide player" : "Show player") : null}
        </button>
      </Controls>
      <span id={playerId} hidden={!playerOpen} className="my-2 min-w-0" style={playerOpen ? { display: "block" } : undefined}>
        {playerOpen && (
          <iframe
            // Only use the provider's embed endpoint with the validated resource ID.
            src={`https://open.spotify.com/embed/${path}`}
            title={`Spotify player for ${name}`}
            height={link.resource === "playlist" ? 352 : 152}
            width="100%"
            className="block rounded-xl border-0 bg-[var(--panel-bg)]"
            allow="encrypted-media; fullscreen; picture-in-picture"
            sandbox="allow-scripts allow-same-origin"
            referrerPolicy="no-referrer"
          />
        )}
      </span>
    </>
  );
}
