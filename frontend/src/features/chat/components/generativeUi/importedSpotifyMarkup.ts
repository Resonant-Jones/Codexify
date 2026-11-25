type SpotifyLink = {
  kind: "spotify-link";
  resource: "playlist" | "track";
  href: string;
  label: string;
};

export type ImportedSpotifyWidget =
  | SpotifyLink
  | { kind: "spotify-playlist"; title: string; details: string[]; link: SpotifyLink }
  | { kind: "spotify-badges"; labels: string[] }
  | { kind: "spotify-emphasis"; text: string };

const linkTag = /<Link\s+((?:"[^"]*"|'[^']*'|[^"'<>])*)\/>/gu;
const rowTag = /<row\b[^<>]*>([\s\S]{0,8000}?)<\/row>/gu;
const badgeTag = /<badge\b[^<>]*>([^<>]{1,240})<\/badge>/gu;
const titleTag = /<title\b[^<>]*>([^<>]{1,240})<\/title>/u;
const textTag = /<text\b[^<>]*>([\s\S]*?)<\/text>/gu;
const iconTag = /<icon\b[^<>]*\/>/gu;
const entities: Record<string, string> = { "&amp;": "&", "&quot;": '"', "&apos;": "'", "&#39;": "'", "&lt;": "<", "&gt;": ">" };

function literalText(value: string, limit = 240): string {
  return value.replace(/&(?:amp|quot|apos|#39|lt|gt);/gu, (entity) => entities[entity]).trim().slice(0, limit);
}

function readSpotifyLink(attributes: string): SpotifyLink | undefined {
  const fields = new Map<string, string>();
  for (const [, name, double, single] of attributes.matchAll(/(?:^|\s)([a-zA-Z][\w-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')/gu)) {
    fields.set(name, double ?? single);
  }
  const source = fields.get("url")?.trim();
  const match = source?.match(/^https:\/\/open\.spotify\.com\/(playlist|track)\/([a-zA-Z0-9]{22})(?:[?#][^\s]*)?$/u);
  if (!match) return undefined;
  const resource = match[1] === "playlist" ? "playlist" : "track";
  return {
    kind: "spotify-link",
    resource,
    href: `https://open.spotify.com/${resource}/${match[2]}`,
    label: literalText(fields.get("title") ?? "") || `Open ${resource} in Spotify`,
  };
}

/** Read the archived playlist and track presentation without interpreting component props. */
export function replaceImportedSpotifyMarkup(
  markdown: string,
  replace: (original: string, widget: ImportedSpotifyWidget) => string,
): string {
  if (!markdown.includes("https://open.spotify.com/") ||
    !Array.from(markdown.matchAll(linkTag)).some(([, attrs]) => readSpotifyLink(attrs))) return markdown;

  return markdown.replace(rowTag, (original: string, body: string) => {
    const labels = Array.from(body.matchAll(badgeTag), ([, label]) => literalText(label)).filter(Boolean);
    if (labels.length && !body.replace(badgeTag, "").trim()) {
      return replace(original, { kind: "spotify-badges", labels });
    }

    const links = Array.from(body.matchAll(linkTag));
    if (links.length !== 1) return original;
    const playlist = readSpotifyLink(links[0][1]);
    const rawTitle = body.match(titleTag)?.[1];
    if (playlist?.resource !== "playlist" || !rawTitle) return original;
    const title = literalText(rawTitle);
    if (!title) return original;

    // The playlist summary contains literal text and optional artwork search
    // and icon tags. Reject rows with other content so its text stays readable.
    const summary = body.replace(links[0][0], "");
    const details = Array.from(summary.matchAll(textTag), ([, value]) => value.replace(iconTag, ""));
    if (details.some((value) => /[<>]/u.test(value)) ||
      summary.replace(titleTag, "").replace(textTag, "")
        .replace(/<\/?box\b[^<>]*>|<AsyncImage\b[^<>]*\/>/gu, "").trim()) return original;

    return replace(original, { kind: "spotify-playlist", title, details: details.map((value) => literalText(value, 700)).filter(Boolean), link: playlist });
  }).replace(linkTag, (original: string, attributes: string) => {
    const link = readSpotifyLink(attributes);
    return link ? replace(original, link) : original;
  }).replace(/<text\s+weight="(?:semibold|bold)">([^<>]{1,700})<\/text>/gu, (original: string, value: string) => {
    return replace(original, { kind: "spotify-emphasis", text: literalText(value, 700) });
  });
}
