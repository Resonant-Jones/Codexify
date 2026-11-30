import { replaceImportedSpotifyMarkup, type ImportedSpotifyWidget } from "./importedSpotifyMarkup";
import {
  hasImportedLayoutMarkup,
  projectImportedLayout,
  replaceImportedLayoutMarkup,
  type ImportedLayoutNode,
  type ImportedMarkdownNode as MarkdownNode,
} from "./importedLayoutMarkup";

type ImportedChartCell = { value: number | null; display: string };

export type ImportedChart = {
  kind: "chart";
  chartType: string;
  title: string;
  description: string;
  xLabel: string;
  series: { label: string; axis: string; suffix: string }[];
  rows: { label: string; cells: ImportedChartCell[] }[];
};

export type ImportedWidget =
  | ImportedChart
  | ImportedSpotifyWidget
  | ImportedCitation
  | ImportedChecklist
  | { kind: "image-group"; queries: string[] }
  | { kind: "entity"; label: string; category: string; description: string }
  | { kind: "layout"; root: ImportedLayoutNode }
  | { kind: "equation"; formula: string }
  | { kind: "unavailable"; description: string };

type ImportedAnchor = { original: string; widget: ImportedWidget };
type ArchivedSource = { label: string; href: string };
type ImportedCitation = {
  kind: "citation";
  sources: ArchivedSource[];
  missing: number;
  searchResults: ArchivedSource[];
};
type ImportedChecklist = {
  kind: "checklist";
  title: string;
  badge: string;
  copyLabel: string;
  items: { label: string; checked: boolean }[];
};

const checklistStart = /^ {0,3}<box border radius="lg" padding=\{3\} gap=\{3\}>\r?\n/gmu;
const checklistEnd = /^[ \t]*<\/box>[ \t]*(?=\r?$)/mu;
const checklistBody = new RegExp([
  String.raw`^[ \t]*<row align="center" justify="between">\s+\*\*([^*\r\n<>]{1,140})\*\*\s+<badge>([^<>\r\n]{1,80})</badge>\s+</row>\s+`,
  String.raw`\{@body const controls=(\[[^\r\n]{1,6000}\])\}\s+`,
  String.raw`\{@body const \[checked,setChecked\]=DIL\.useState\(controls\.map\(x=>x\[1\]\)\)\}\s+`,
  String.raw`\{#each controls as item,i\}\s+<checkbox key=\{i\} checked=\{checked\[i\]\} onChange=\{v=>setChecked\(old=>old\.map\(\(x,j\)=>j===i\?v:x\)\)\} lineThrough=\{false\}>\{item\[0\]\}</checkbox>\s+\{/each\}\s+`,
  String.raw`<button color="primary" variant="outline" block onClick=\{\(\)=>GenUI\.copy\(controls\.filter\(\(x,i\)=>checked\[i\]\)\.map\(x=>"• "\+x\[0\]\)\.join\("\\n"\)\)\}><icon name="copy" size="sm"/> ([^<>\r\n]{1,100})</button>\s*$`,
].join(""), "u");

function readChecklist(body: string): ImportedChecklist | undefined {
  const match = checklistBody.exec(body);
  if (!match) return;
  const [, title, badge, rawItems, copyLabel] = match;
  // Recognize only this archived checklist template. Read JSON data, never the action code.
  let items: unknown;
  try { items = JSON.parse(rawItems); } catch { return; }
  if (!Array.isArray(items) || !items.length || items.length > 30) return;
  if (!items.every((item) => Array.isArray(item) && item.length === 2 &&
    typeof item[0] === "string" && item[0].trim() && item[0].length <= 200 &&
    typeof item[1] === "boolean")) return;
  return {
    kind: "checklist", title: title.trim(), badge: badge.trim(), copyLabel: copyLabel.trim(),
    items: items.map(([label, checked]) => ({ label, checked })),
  };
}

function replaceImportedChecklists(
  markdown: string,
  replace: (source: string, widget: ImportedChecklist) => string,
): string {
  let offset = 0;
  let result = "";
  for (const match of markdown.matchAll(checklistStart)) {
    if (match.index < offset) continue;
    const start = match.index + match[0].length;
    const candidate = markdown.slice(start, start + 8000);
    const end = checklistEnd.exec(candidate);
    if (!end) continue;
    const blockEnd = start + end.index + end[0].length;
    if (blockEnd < markdown.length && !/^[\r\n]/u.test(markdown.slice(blockEnd, blockEnd + 1))) continue;
    const widget = readChecklist(candidate.slice(0, end.index));
    if (!widget) continue;
    result += markdown.slice(offset, match.index) + replace(markdown.slice(match.index, blockEnd), widget);
    offset = blockEnd;
  }
  return result + markdown.slice(offset);
}

export type ImportedIntelligentUi = {
  markdown: string;
  tokenPrefix: string;
  anchors: ImportedAnchor[];
};

function record(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined;
}

function string(value: unknown, limit = 200): string {
  return typeof value === "string" ? value.trim().slice(0, limit) : "";
}

function scalar(value: unknown): string {
  return typeof value === "number" && Number.isFinite(value) ? String(value) : string(value);
}

function parseObject(value: unknown): Record<string, unknown> | undefined {
  if (typeof value !== "string") return record(value);
  if (value.length > 256_000) return undefined;
  try {
    return record(JSON.parse(value));
  } catch {
    return undefined;
  }
}

function readChart(content: unknown): ImportedChart | undefined {
  const data = parseObject(content);
  if (!data || !Array.isArray(data.series) || !Array.isArray(data.data)) return undefined;
  // Avoid mounting thousands of cells or silently plotting partial datasets.
  if (data.series.length > 12 || data.data.length > 500) return undefined;
  const xLabel = string(data.xKey);
  const series = data.series.flatMap((raw) => {
    const item = record(raw);
    const key = string(item?.dataKey);
    if (!key) return [];
    const suffix = string(item?.valueSuffix, 32);
    return [{ key, label: string(item?.label) || key, axis: scalar(item?.axisId), suffix }];
  });
  if (!xLabel || !series.length || !data.data.length) return undefined;

  const formattedRows = Array.isArray(data.formattedData) ? data.formattedData : [];
  const rows = data.data.flatMap((raw, index) => {
    const row = record(raw);
    if (!row) return [];
    const formatted = record(formattedRows[index]);
    return [{
      label: scalar(formatted?.[xLabel]) || scalar(row[xLabel]),
      cells: series.map(({ key, suffix }) => {
        const val = row[key];
        const value = typeof val === "number" && Number.isFinite(val) ? val : null;
        const rawDisplay = scalar(val);
        return {
          value,
          display: scalar(formatted?.[key]) || (rawDisplay ? `${rawDisplay}${suffix}` : ""),
        };
      }),
    }];
  });
  if (!rows.length) return undefined;

  const meta = record(data.meta);
  return {
    kind: "chart",
    chartType: string(data.chartType, 40),
    title: string(meta?.title) || "Imported chart",
    description: string(meta?.description, 1000),
    xLabel,
    series: series.map(({ label, axis, suffix }) => ({ label, axis, suffix })),
    rows,
  };
}

function readWidget(payload: string, reference?: Record<string, unknown>): ImportedWidget {
  const args = parseObject(payload);
  const data = record(reference?.data);
  const chartContent = reference?.type === "client_defined_widget" &&
    data?.widget_type === "charts_widget_v2" && data.language === "recharts-json"
    ? data.content
    : args?.chart ?? args?.charts_widget_v2;
  const chart = readChart(chartContent);
  if (chart) return chart;

  const equation = record(args?.math_block_widget_always_prefetch_v4) ??
    record(args?.math_block_widget_always_prefetch_v2);
  const formula = string(equation?.content, 2000);
  if (formula) return { kind: "equation", formula };

  const chartMeta = record(parseObject(chartContent)?.meta);
  return {
    kind: "unavailable",
    description: string(reference?.alt, 1000) || string(chartMeta?.title),
  };
}

function readArchivedSource(value: Record<string, unknown> | undefined): ArchivedSource | undefined {
  const href = string(value?.url, 3000);
  if (!/^https?:\/\//iu.test(href) || href.length >= 3000) return;
  try {
    const url = new URL(href);
    if (!url.username && !url.password) return { href: url.href, label: string(value?.title) || url.hostname };
  } catch { /* A malformed address has no actionable citation. */ }
}

function readArchivedCitations(original?: Record<string, unknown>, dil?: Record<string, unknown>) {
  const byId = new Map<string, ArchivedSource>();
  const searchResults = new Map<string, ArchivedSource>();
  const results = record(record(record(dil?.appData)?.opGenui)?.componentResults);
  for (const value of Object.values(results ?? {})) {
    const component = record(value);
    const sources = record(component?.state)?.items;
    if (component?.componentName !== "Cite" || component.status !== "resolved" || !Array.isArray(sources)) continue;
    for (const entry of sources) {
      const raw = record(entry);
      const id = string(raw?.ref_id);
      const item = readArchivedSource(raw);
      if (id && item) byId.set(id, item);
    }
  }
  const groups = original?.search_result_groups;
  if (Array.isArray(groups)) {
    for (const group of groups.slice(0, 50)) {
      const entries = record(group)?.entries;
      if (!Array.isArray(entries)) continue;
      for (const entry of entries.slice(0, 50)) {
        const raw = record(entry);
        const item = readArchivedSource(raw);
        if (!item) continue;
        const id = string(raw?.ref_id);
        if (id && !byId.has(id)) byId.set(id, item);
        if (searchResults.size < 50) searchResults.set(item.href, item);
      }
    }
  }
  return { byId, searchResults: [...searchResults.values()] };
}

/** Read archived components as data. Only Codexify-owned controls may handle interaction. */
export function readImportedIntelligentUi(
  content: string,
  role: string,
  extraMeta: unknown,
): ImportedIntelligentUi | undefined {
  const meta = record(extraMeta);
  if (role !== "assistant" || meta?.origin !== "chatgpt_import") return undefined;

  const original = record(record(meta.raw_message)?.metadata);
  const dil = record(original?.model_dil_v2);
  const fallback = dil?.fallbackMarkdown;
  const hasFallback = typeof fallback === "string" && Boolean(fallback.trim());
  const markdown = hasFallback ? fallback : content;
  const marker = /\uE200genui\uE202([^\uE200\uE201]*)\uE201|〖genui\|([^〖〗]*)〗/gu;
  const citations = /<Cite\s+ref=(["'])(turn\d+[a-z]+\d+)\1\s*\/>|<Cite\s+refs=\{(\[\s*"turn\d+[a-z]+\d+"(?:\s*,\s*"turn\d+[a-z]+\d+"){0,24}\s*\])\}\s*\/>|\uE200cite\uE202([^\uE200\uE201]*)\uE201/gu;
  const legacyWidgets = /\uE200(image_group|entity)\uE202([^\uE200\uE201\r\n]{1,8000})\uE201/gu;
  const entities = /<Entity\s+category="([a-z_]{1,40})"\s+value="([^"<>\r\n]{1,260})"(?:\s+disambig="([^"<>\r\n]{1,300})")?\s*\/>/gu;
  if (!dil && !marker.test(markdown) && !citations.test(markdown) &&
    !markdown.includes("\uE200image_group\uE202") && !markdown.includes("\uE200entity\uE202") &&
    !markdown.includes("<Entity") && !markdown.includes("<Link") && !hasImportedLayoutMarkup(markdown)) return undefined;
  marker.lastIndex = 0;
  citations.lastIndex = 0;

  const references = new Map<string, Record<string, unknown>>();
  if (Array.isArray(original?.content_references)) {
    for (const value of original.content_references) {
      const ref = record(value);
      if (ref && typeof ref.matched_text === "string") references.set(ref.matched_text, ref);
    }
  }

  // Protect JSON punctuation and backslashes from Markdown parsing. The
  // transform restores markers in code and uses an unused token prefix.
  const prefixes = new Set(Array.from(markdown.matchAll(/\uE210\d+:/gu), ([prefix]) => prefix));
  let nonce = 0;
  while (prefixes.has(`\uE210${nonce}:`)) nonce += 1;
  const tokenPrefix = `\uE210${nonce}:`;
  const tokens = new RegExp(`${tokenPrefix}(\\d+)\uE211`, "gu");
  const anchors: ImportedAnchor[] = [];
  const replace = (original: string, widget: ImportedWidget) => {
    const index = anchors.length;
    const restored = original.replace(tokens, (token, id) => anchors[Number(id)]?.original ?? token);
    anchors.push({ original: restored, widget });
    return `${tokenPrefix}${index}\uE211`;
  };
  const withChecklists = replaceImportedChecklists(markdown, replace);
  const withWidgets = replaceImportedSpotifyMarkup(withChecklists, replace).replace(
    marker,
    (source: string, privatePayload?: string, bracketedPayload?: string) =>
      replace(source, readWidget(privatePayload ?? bracketedPayload ?? "", references.get(source))),
  ).replace(legacyWidgets, (source: string, kind: string, payload: string) => {
      // This export format can carry search terms, not the original carousel images.
      // Never replay the search or turn any of this archived data into a URL.
      if (kind === "image_group") {
        const data = parseObject(payload);
        if (data?.layout !== "carousel" || !Array.isArray(data.query)) return source;
        const queries = [...new Set(data.query.slice(0, 12).map((value) => string(value, 200)).filter(Boolean))];
        return replace(source, { kind: "image-group", queries });
      }
      let data: unknown;
      try { data = JSON.parse(payload); } catch { return source; }
      if (!Array.isArray(data) || (data.length !== 2 && data.length !== 3)) return source;
      const category = string(data[0], 40);
      const label = string(data[1], 260);
      return /^[a-z_]+$/u.test(category) && label
        ? replace(source, { kind: "entity", category, label, description: "" }) : source;
    }).replace(entities, (source: string, category: string, label: string, description = "") =>
      replace(source, { kind: "entity", category, label, description }));
  let archivedCitations: ReturnType<typeof readArchivedCitations> | undefined;
  const withCitations = withWidgets.replace(citations, (
    source: string, _quote?: string, inlineId?: string, list?: string, fallbackIds?: string,
  ) => {
    const { byId, searchResults } = archivedCitations ??= readArchivedCitations(original, dil);
    const ids = [...new Set<string>(inlineId ? [inlineId] : list ? JSON.parse(list) : (fallbackIds ?? "").split("\uE202"))];
    const matched = ids.map((id) => byId.get(id)).filter((item) => item !== undefined);
    const missing = ids.length - matched.length;
    return replace(source, { kind: "citation", sources: matched, missing, searchResults: missing ? searchResults : [] });
  });
  const projected = replaceImportedLayoutMarkup(withCitations, (source, root) => replace(source, { kind: "layout", root }));
  return dil || anchors.length ? { tokenPrefix, anchors, markdown: projected } : undefined;
}

function projectSpotifyTrackList(node: MarkdownNode, anchors: ImportedAnchor[]) {
  if (node.type !== "list" || node.ordered || !node.children?.length) return;

  const rows = node.children.flatMap((item) => {
    const [paragraph] = item.children ?? [];
    const first = paragraph?.children?.[0];
    const index = first?.data?.hProperties?.["data-imported-widget"];
    const widget = typeof index === "number" ? anchors[index]?.widget : undefined;
    return item.type === "listItem" && typeof item.checked !== "boolean" && paragraph?.type === "paragraph" &&
      typeof index === "number" && widget?.kind === "spotify-link" && widget.resource === "track"
      ? [{ item, paragraph, index }]
      : [];
  });
  if (rows.length !== node.children.length) return;

  // The row renders its track title itself. Keep the remaining Markdown in the
  // original item so commentary and formatted text still belong to that track.
  node.data = { ...node.data, hProperties: { ...node.data?.hProperties, "data-imported-spotify-list": 1 } };
  for (const { item, paragraph, index } of rows) {
    item.data = { ...item.data, hProperties: { ...item.data?.hProperties, "data-imported-spotify-track": index } };
    paragraph.children = paragraph.children?.slice(1);
  }
}

/** Replace placeholders in Markdown prose while keeping code and links literal. */
export function remarkImportedIntelligentUi(this: { parse: (source: string) => unknown }, view?: ImportedIntelligentUi) {
  return (tree: MarkdownNode) => {
    if (!view?.anchors.length) return;
    const tokens = new RegExp(`${view.tokenPrefix}(\\d+)\uE211`, "gu");
    const restore = (text: string) => text.replace(tokens, (token, index) => view.anchors[Number(index)]?.original ?? token);

    const visit = (node: MarkdownNode, literal = false): MarkdownNode[] => {
      const protectedNode = literal || node.type === "link" || node.type === "linkReference";
      if (node.url) node.url = restore(node.url);
      if (node.alt) node.alt = restore(node.alt);
      if (node.title) node.title = restore(node.title);
      if (node.children) node.children = node.children.flatMap((child) => visit(child, protectedNode));
      if (node.type === "paragraph" && !protectedNode) {
        const blocks: MarkdownNode[] = [];
        let prose: MarkdownNode[] = [];
        const flushProse = () => {
          if (prose.some((child) => child.type !== "text" || child.value?.trim())) {
            blocks.push({ ...node, children: prose });
          }
          prose = [];
        };
        for (const child of node.children ?? []) {
          const index = child.data?.hProperties?.["data-imported-widget"];
          const widget = typeof index === "number" ? view.anchors[index]?.widget : undefined;
          if (widget?.kind === "layout") {
            flushProse();
            blocks.push(projectImportedLayout(widget.root, (source) =>
              source ? visit(this.parse(source) as MarkdownNode)[0]?.children ?? [] : [],
            ));
          } else {
            prose.push(child);
          }
        }
        if (blocks.length) {
          flushProse();
          return blocks;
        }
      }
      if (!protectedNode) projectSpotifyTrackList(node, view.anchors);
      if (!node.value) return [node];
      if (node.type !== "text" || protectedNode) {
        node.value = restore(node.value);
        return [node];
      }

      const parts: MarkdownNode[] = [];
      let offset = 0;
      for (const match of node.value.matchAll(tokens)) {
        const index = Number(match[1]);
        if (!view.anchors[index]) continue;
        if (match.index > offset) parts.push({ type: "text", value: node.value.slice(offset, match.index) });
        parts.push({ type: "importedWidget", data: { hName: "span", hProperties: { "data-imported-widget": index } } });
        offset = match.index + match[0].length;
      }
      if (!parts.length) return [node];
      if (offset < node.value.length) parts.push({ type: "text", value: node.value.slice(offset) });
      return parts;
    };
    visit(tree);
  };
}
