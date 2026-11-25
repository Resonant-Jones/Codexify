import { replaceImportedSpotifyMarkup, type ImportedSpotifyWidget } from "./importedSpotifyMarkup";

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
  | { kind: "equation"; formula: string }
  | { kind: "unavailable"; description: string };

type ImportedAnchor = { original: string; widget: ImportedWidget };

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

/** Read the archived source as data. DIL programs and widget actions are never projected. */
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
  if (!dil && !marker.test(markdown) && !markdown.includes("<Link")) return undefined;
  marker.lastIndex = 0;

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
  const anchors: ImportedAnchor[] = [];
  const replace = (original: string, widget: ImportedWidget) => {
    const index = anchors.length;
    anchors.push({ original, widget });
    return `${tokenPrefix}${index}\uE211`;
  };
  const projected = replaceImportedSpotifyMarkup(markdown, replace).replace(
    marker,
    (source: string, privatePayload?: string, bracketedPayload?: string) =>
      replace(source, readWidget(privatePayload ?? bracketedPayload ?? "", references.get(source))),
  );
  return dil || anchors.length ? { tokenPrefix, anchors, markdown: projected } : undefined;
}

type MarkdownNode = {
  type: string;
  value?: string;
  url?: string;
  alt?: string;
  title?: string | null;
  ordered?: boolean;
  checked?: boolean | null;
  children?: MarkdownNode[];
  data?: { hName?: string; hProperties?: Record<string, number> };
};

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
export function remarkImportedIntelligentUi(view?: ImportedIntelligentUi) {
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
