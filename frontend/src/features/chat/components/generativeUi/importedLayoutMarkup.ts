export type ImportedMarkdownNode = {
  type: string;
  value?: string;
  url?: string;
  alt?: string;
  title?: string | null;
  ordered?: boolean;
  checked?: boolean | null;
  children?: ImportedMarkdownNode[];
  data?: { hName?: string; hProperties?: Record<string, number | string | string[]> };
};

type ContainerTag = "box" | "row" | "grid" | "grid-item" | "title" | "text" | "caption";
type LeafTag = "divider" | "icon" | "AsyncImage";
type Tag = ContainerTag | LeafTag;

export type ImportedLayoutNode = {
  tag: Tag;
  attributes: string;
  children: Array<ImportedLayoutNode | string>;
};

const containers = new Set<string>(["box", "row", "grid", "grid-item", "title", "text", "caption"] satisfies ContainerTag[]);
const leaves = new Set<string>(["divider", "icon", "AsyncImage"] satisfies LeafTag[]);
const blockRoots = new Set<string>(["box", "row", "grid"]);
const layoutStart = /<(?:box|row|grid)(?=[\s>])/u;

export function hasImportedLayoutMarkup(source: string) {
  return layoutStart.test(source);
}

function startsBlockLine(source: string, start: number) {
  const lineStart = start === 0 ? 0 : source.lastIndexOf("\n", start - 1) + 1;
  return /^ {0,3}$/u.test(source.slice(lineStart, start));
}

function endsBlockLine(source: string, end: number) {
  const nextLine = source.indexOf("\n", end);
  return !source.slice(end, nextLine < 0 ? source.length : nextLine).trim();
}

/** Read balanced, known components without interpreting JSX props or executing code. */
export function replaceImportedLayoutMarkup(
  source: string,
  replace: (original: string, root: ImportedLayoutNode) => string,
): string {
  if (!hasImportedLayoutMarkup(source)) return source;
  const tags = /<(\/?)([a-zA-Z][\w-]*)(?=[\s/>])((?:"[^"]*"|'[^']*'|[^"'<>])*)>/gu;
  const stack: ImportedLayoutNode[] = [];
  let rootOffset = 0;
  let previousTagEnd = 0;
  let emitted = 0;
  let output = "";

  for (const match of source.matchAll(tags)) {
    const [raw, closing, name, attributes] = match;
    const start = match.index;
    const end = start + raw.length;
    const selfClosing = attributes.trimEnd().endsWith("/");

    if (!stack.length) {
      if (closing || selfClosing || !blockRoots.has(name) || !startsBlockLine(source, start)) continue;
      rootOffset = start;
      previousTagEnd = end;
      stack.push({ tag: name as ContainerTag, attributes, children: [] });
      continue;
    }

    const parent = stack[stack.length - 1];
    if (start - rootOffset > 100_000 || stack.length > 32) {
      stack.length = 0;
      continue;
    }
    if (!containers.has(name) && !leaves.has(name)) continue;
    if (start > previousTagEnd) parent.children.push(source.slice(previousTagEnd, start));
    previousTagEnd = end;

    if (closing) {
      if (parent.tag !== name) {
        stack.length = 0;
        continue;
      }
      stack.pop();
      if (!stack.length && endsBlockLine(source, end)) {
        output += source.slice(emitted, rootOffset) + replace(source.slice(rootOffset, end), parent);
        emitted = end;
      }
      continue;
    }

    const child = { tag: name as Tag, attributes, children: [] };
    parent.children.push(child);
    if (!selfClosing && containers.has(name)) stack.push(child);
  }

  return output + source.slice(emitted);
}

function dedentMarkdown(value: string): string {
  const lines = value.split(/\r?\n/u);
  const indentation = lines.reduce((indent, line) => line.trim()
    ? Math.min(indent, line.match(/^[ \t]*/u)?.[0].length ?? 0)
    : indent, Infinity);
  return lines.map((line) => line.slice(indentation)).join("\n").trim();
}

function element(name: string, classes: string, children: ImportedMarkdownNode[] = []): ImportedMarkdownNode {
  return { type: "importedLayoutElement", data: { hName: name, hProperties: { className: classes.split(" ") } }, children };
}

const columns = ["", "", "sm:grid-cols-2", "sm:grid-cols-3", "sm:grid-cols-4"];

export function projectImportedLayout(
  node: ImportedLayoutNode,
  parseMarkdown: (source: string) => ImportedMarkdownNode[],
  outer = true,
): ImportedMarkdownNode {
  if (node.tag === "icon") {
    const name = node.attributes.match(/(?:^|\s)name="([a-z-]+)"/u)?.[1] ?? "";
    return {
      type: "importedLayoutIcon",
      data: { hName: "span", hProperties: { "data-imported-layout-icon": name } },
    };
  }
  if (node.tag === "divider") return element("hr", "my-0 border-0 border-t border-[var(--panel-border)]");
  if (node.tag === "AsyncImage") {
    return element("div", "rounded-lg border border-dashed border-[var(--panel-border)] px-3 py-4 text-sm text-[var(--muted)]", [
      { type: "text", value: "Archived image unavailable" },
    ]);
  }

  const children = node.children.flatMap((child) => typeof child === "string"
    ? parseMarkdown(dedentMarkdown(child))
    : [projectImportedLayout(child, parseMarkdown, false)]);
  if (outer) {
    return {
      type: "importedLayoutBlock",
      data: { hName: "div", hProperties: { "data-imported-layout": node.tag } },
      children: [element("div", "not-prose my-3 grid min-w-0 gap-3 rounded-2xl border border-[var(--panel-border)] bg-[var(--panel-sheet,var(--panel-bg))] p-3 sm:p-4", [
        layoutElement(node, children),
      ])],
    };
  }
  return layoutElement(node, children);
}

function layoutElement(node: ImportedLayoutNode, children: ImportedMarkdownNode[]): ImportedMarkdownNode {
  switch (node.tag) {
    case "row":
      return element("div", "flex min-w-0 items-start gap-3", children);
    case "grid": {
      const count = Number(node.attributes.match(/(?:^|\s)columns=\{([2-4])\}/u)?.[1] ?? 2);
      return element("div", `grid min-w-0 grid-cols-1 gap-2 ${columns[count]}`, children);
    }
    case "title": {
      const large = /(?:^|\s)size="(?:xl|2xl)"/u.test(node.attributes);
      return element("div", large ? "text-2xl font-semibold leading-tight tabular-nums" : "text-base font-semibold", children);
    }
    case "caption":
      return element("div", "text-xs leading-relaxed text-[var(--muted)]", children);
    case "text":
      return element("div", "min-w-0 break-words text-sm leading-relaxed", children);
    case "box": {
      const panel = /(?:^|\s)background="surface-secondary"/u.test(node.attributes);
      const flex = /(?:^|\s)flex=(?:"1"|\{1\})/u.test(node.attributes);
      if (panel) return element("div", "grid h-full min-w-0 gap-1.5 rounded-xl bg-[var(--panel-bg)] p-2.5", children);
      return element("div", flex ? "grid min-w-0 flex-1 gap-2" : "grid min-w-0 gap-2.5", children);
    }
    default:
      return element("div", "min-w-0", children);
  }
}
