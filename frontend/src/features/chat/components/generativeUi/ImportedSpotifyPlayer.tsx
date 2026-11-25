import { useId, useState } from "react";
import { Play, X } from "lucide-react";
import type { ImportedSpotifyLink } from "./importedSpotifyMarkup";

export function ImportedSpotifyPlayer({ link, title }: { link: ImportedSpotifyLink; title?: string }) {
  const playerId = useId();
  const [playerOpen, setPlayerOpen] = useState(false);
  const name = title || link.label;
  const action = playerOpen ? "Hide Spotify player" : "Show Spotify player";
  const path = `${link.resource}/${encodeURIComponent(link.id)}`;
  const PlayerIcon = playerOpen ? X : Play;

  return (
    <>
      <span className={title ? "mt-2 inline-flex flex-wrap items-center gap-2" : "inline"}>
        <a
          href={`https://open.spotify.com/${path}`}
          target="_blank"
          rel="noopener noreferrer"
          className={title ? "rounded-md border border-[var(--panel-border)] px-2.5 py-1 text-xs font-medium hover:bg-[var(--panel-bg)]" : "break-words text-blue-500 hover:underline"}
        >
          {link.label}
        </a>
        <button
          type="button"
          aria-label={`${action} for ${name}`}
          aria-expanded={playerOpen}
          aria-controls={playerId}
          title={action}
          onClick={() => setPlayerOpen((open) => !open)}
          className={title ? "inline-flex min-h-7 items-center gap-1.5 rounded-md border border-[var(--panel-border)] px-2.5 py-1 text-xs font-medium hover:bg-[var(--panel-bg)]" : "ml-1 inline-grid size-7 place-items-center rounded-md align-middle text-[var(--muted)] hover:bg-[var(--panel-bg)] hover:text-[var(--text)]"}
        >
          <PlayerIcon aria-hidden="true" className="size-3.5" />
          {title ? (playerOpen ? "Hide player" : "Show player") : null}
        </button>
      </span>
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
