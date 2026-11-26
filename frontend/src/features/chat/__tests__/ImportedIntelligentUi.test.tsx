import { useEffect, useRef } from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import ChatView from "../ChatView";
import { serializeUiArtifact } from "../components/generativeUi/artifactCodec";
import { useChat } from "../useChat";
import api from "@/lib/api";

vi.mock("@/lib/api", () => ({ default: { get: vi.fn() } }));
vi.mock("../hooks/useTaskEvents", () => ({ useTaskEvents: vi.fn() }));
vi.mock("@/components/ui/ContextMenu", () => ({ default: () => null }));
vi.mock("../hooks/useChatAutoScroll", () => ({
  useChatAutoScroll: () => ({
    containerRef: useRef<HTMLDivElement>(null),
    endRef: useRef<HTMLDivElement>(null),
  }),
}));

const anchor = (payload: string) => `\uE200genui\uE202${payload}\uE201`;
afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

function Transcript() {
  const chat = useChat();
  const { activateThread } = chat;
  useEffect(() => { void activateThread(7); }, [activateThread]);
  return <ChatView threadId={7} {...chat} />;
}

it("renders a GitHub repository reference in an imported fallback transcript", async () => {
  const fallbackMarkdown = 'I opened <Link url="https://github.com/u2ku/GENESIS" title="u2ku/GENESIS"/> and found it.';
  vi.mocked(api.get).mockResolvedValueOnce({ data: { ok: true, messages: [{
    id: 1, thread_id: 7, role: "assistant", content: "Archived source",
    metadata: { origin: "chatgpt_import", raw_message: { metadata: { model_dil_v2: { fallbackMarkdown } } } },
  }] } });
  render(<Transcript />);
  await waitFor(() => {
    const repo = screen.getByRole("link", { name: "u2ku/GENESIS" });
    expect(repo).toHaveAttribute("href", "https://github.com/u2ku/GENESIS");
    expect(repo.parentElement).toHaveTextContent("I opened u2ku/GENESIS and found it.");
  });
});

it("renders a chart in place from an imported API message and exposes its saved values", async () => {
  vi.stubEnv("VITE_GENERATIVE_UI", "true");
  const marker = anchor('{"charts_widget_v2":{"id":"trend"}}');
  const rawArtifact = serializeUiArtifact({
    version: 1,
    kind: "native",
    component: "chart.bar",
    props: { title: "Archived Codexify artifact", series: [{ label: "Q1", value: 2 }] },
  });
  const raw = `<box>Widget source</box>\n\n${rawArtifact}`;
  const markdown = `## Quarterly results\n\n${marker}\n\n*End of report*`;
  vi.mocked(api.get).mockResolvedValueOnce({ data: { ok: true, messages: [{
    id: 1,
    thread_id: 7,
    role: "assistant",
    content: raw,
    metadata: {
      origin: "chatgpt_import",
      raw_message: { metadata: {
        model_dil_v2: { fallbackMarkdown: markdown, code: "throw new Error('imported code')" },
        content_references: [{
          matched_text: marker,
          type: "client_defined_widget",
          data: {
            widget_type: "charts_widget_v2",
            language: "recharts-json",
            content: {
              chartType: "line",
              meta: { title: "Capacity", description: "Utilization by quarter" },
              xKey: "quarter",
              series: [{ dataKey: "ratio", label: "Utilization", valueSuffix: "%" }],
              data: [{ quarter: "Q1", ratio: 0 }, { quarter: "Q2", ratio: -2 }],
              formattedData: [{ ratio: "0%" }, { ratio: "−2%" }],
            },
          },
        }],
      } },
    },
  }] } });

  render(<Transcript />);
  const card = await screen.findByRole("group", { name: "Capacity" });
  const heading = screen.getByRole("heading", { name: "Quarterly results" });
  const finalText = screen.getByText("End of report");
  expect(heading.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(card.compareDocumentPosition(finalText) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.queryByText(/Widget source|charts_widget_v2/)).toBeNull();
  expect(screen.queryByText("Archived Codexify artifact")).toBeNull();
  expect(within(card).getByRole("img", { name: "Capacity, line chart" })).toBeInTheDocument();
  fireEvent.click(within(card).getByRole("button", { name: "Show data" }));
  const table = within(card).getByRole("table", { name: "Capacity" });
  expect(within(table).getByRole("cell", { name: "0%" })).toBeInTheDocument();
  expect(within(table).getByRole("cell", { name: "−2%" })).toBeInTheDocument();
  fireEvent.click(within(card).getByRole("button", { name: "Show chart" }));
  expect(within(card).queryByRole("table")).toBeNull();
});

it("shows direct equations and a fallback, and preserves literal markers in code or other providers", async () => {
  const formula = String.raw`\frac{1}{x}`;
  const math = anchor(JSON.stringify({ math_block_widget_always_prefetch_v2: { content: formula } }));
  const unknown = anchor("unresolved");
  const described = anchor("archived");
  const sample = ["**Before**", math, unknown, described, `\` ${math} \``, "```text", math, "```", "After"].join("\n\n");
  vi.mocked(api.get).mockResolvedValueOnce({ data: { ok: true, messages: [
    {
      id: 1, thread_id: 7, role: "assistant", content: sample,
      extra_meta: {
        origin: "chatgpt_import",
        raw_message: { metadata: { content_references: [{ matched_text: described, alt: "Historical comparison" }] } },
      },
    },
    {
      id: 2, thread_id: 7, role: "assistant", content: unknown,
      metadata: { origin: "claude_import" },
    },
  ] } });

  const { container } = render(<Transcript />);
  const equation = await screen.findByRole("group", { name: "Imported equation" });
  expect(equation).toHaveTextContent(formula);
  expect(screen.getByText("Imported widget unavailable")).toBeInTheDocument();
  expect(screen.getByText("Historical comparison")).toBeInTheDocument();
  expect([...container.querySelectorAll("code")].filter((code) => code.textContent?.trim() === math)).toHaveLength(2);
  expect(screen.getByText(unknown, { selector: "p" })).toBeInTheDocument();
});

it("renders chart and v4 equation data carried directly by an anchor", async () => {
  const chart = anchor(JSON.stringify({ chart: {
    chartType: "bar",
    meta: { title: "Weekly tickets" },
    xKey: "week",
    series: [{ dataKey: "count", label: "Tickets" }],
    data: [{ week: "Week 1", count: 4 }, { week: "Week 2", count: 8 }],
  } }));
  const equation = anchor(JSON.stringify({ math_block_widget_always_prefetch_v4: { content: "y=2x" } }));
  vi.mocked(api.get).mockResolvedValueOnce({ data: { ok: true, messages: [{
    id: 1, thread_id: 7, role: "assistant", content: `${chart}\n\n${equation}`,
    metadata: { origin: "chatgpt_import" },
  }] } });

  render(<Transcript />);
  expect(await screen.findByRole("img", { name: "Weekly tickets, bar chart" })).toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Imported equation" })).toHaveTextContent("y=2x");
});

it("renders saved Spotify cards, badges, and track links in imported prose", async () => {
  const playlistUrl = "https://open.spotify.com/playlist/aaaaaaaaaaaaaaaaaaaaaa";
  const trackUrl = "https://open.spotify.com/track/bbbbbbbbbbbbbbbbbbbbbb";
  const track = `<Link url="${trackUrl}?utm_source=openai&amp;request_id=exported" title="Late Night &amp; Rain"/>`;
  const content = [
    '<row align="center" gap={3}>',
    '  <box width="medium"><AsyncImage query="abstract record sleeve" aspectRatio="1:1"/></box>',
    '  <box flex={1}>',
    '    <text color="secondary"><icon name="music"/> Spotify playlist</text>',
    '    <title size="lg">Night drive</title>',
    '    <text>Quiet tracks for a late drive</text>',
    `    <text><Link url="${playlistUrl}?utm_source=openai" title="Open in Spotify"/></text>`,
    '  </box>',
    '</row>',
    '',
    '<row gap={2} wrap="wrap">',
    '  <badge color="secondary">12 tracks</badge>',
    '  <badge color="secondary">Atmospheric</badge>',
    '</row>',
    '',
    `- ${track} by Example Artist.`,
    '- <Link url="https://open.spotify.com.example/track/bbbbbbbbbbbbbbbbbbbbbb" title="Lookalike link"/>',
    '',
    '<text weight="semibold">Saved recommendations</text>',
    '',
    `\`${track}\``,
  ].join("\n");
  vi.mocked(api.get).mockResolvedValueOnce({ data: { ok: true, messages: [{
    id: 1, thread_id: 7, role: "assistant", content,
    metadata: { origin: "chatgpt_import" },
  }] } });

  const { container } = render(<Transcript />);
  const playlist = await screen.findByRole("group", { name: "Night drive" });
  expect(within(playlist).getByText("Quiet tracks for a late drive")).toBeInTheDocument();
  expect(within(playlist).getByRole("link", { name: "Open in Spotify" })).toHaveAttribute("href", playlistUrl);
  expect(screen.getByText("12 tracks")).toBeInTheDocument();
  expect(screen.getByText("Atmospheric")).toBeInTheDocument();
  const trackLink = screen.getByRole("link", { name: "Late Night & Rain" });
  expect(trackLink).toHaveAttribute("href", trackUrl);
  expect(trackLink.closest("li")).toHaveTextContent("by Example Artist");
  expect(screen.getByText("Saved recommendations", { selector: "strong" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Lookalike link" })).toBeNull();
  expect(screen.getByText(track, { selector: "code" })).toBeInTheDocument();
  expect(container.querySelector("iframe,img")).toBeNull();

  const showPlaylist = within(playlist).getByRole("button", { name: "Show Spotify player for Night drive" });
  expect(showPlaylist).toHaveAttribute("aria-expanded", "false");
  fireEvent.click(showPlaylist);
  const playlistPlayer = within(playlist).getByTitle("Spotify player for Night drive");
  expect(showPlaylist).toHaveAttribute("aria-expanded", "true");
  expect(playlistPlayer).toHaveAttribute("src", "https://open.spotify.com/embed/playlist/aaaaaaaaaaaaaaaaaaaaaa");
  expect(playlistPlayer).toHaveAttribute("sandbox", "allow-scripts allow-same-origin");
  expect(playlistPlayer).toHaveAttribute("referrerpolicy", "no-referrer");
  expect(playlistPlayer.getAttribute("allow")).toContain("encrypted-media");
  fireEvent.click(within(playlist).getByRole("button", { name: "Hide Spotify player for Night drive" }));
  expect(playlistPlayer).not.toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Show Spotify player for Late Night & Rain" }));
  const trackPlayer = screen.getByTitle("Spotify player for Late Night & Rain");
  expect(trackPlayer).toHaveAttribute("src", "https://open.spotify.com/embed/track/bbbbbbbbbbbbbbbbbbbbbb");
  fireEvent.click(screen.getByRole("button", { name: "Hide Spotify player for Late Night & Rain" }));
  expect(container.querySelector("iframe")).toBeNull();
});

it("shows Spotify track artwork beside the original Markdown before opening a player", async () => {
  const first = "https://open.spotify.com/track/aaaaaaaaaaaaaaaaaaaaaa";
  const second = "https://open.spotify.com/track/bbbbbbbbbbbbbbbbbbbbbb";
  const cover = "https://image-cdn-fa.spotifycdn.com/image/album-cover";
  const fetchArtwork = vi.fn((request: string) => Promise.resolve({
    ok: true,
    json: () => Promise.resolve({ thumbnail_url: request.includes(encodeURIComponent(first)) ? cover : "https://example.com/untrusted.png" }),
  }));
  vi.stubGlobal("fetch", fetchArtwork);
  const observers: Array<() => void> = [];
  vi.stubGlobal("IntersectionObserver", class {
    constructor(callback: (entries: Array<{ isIntersecting: boolean }>) => void) {
      observers.push(() => callback([{ isIntersecting: true }]));
    }
    observe() {}
    disconnect() {}
  });
  const content = [
    `- <Link url="${first}?utm_source=openai" title="Night Drive"/> by **Example Artist**.`,
    `- <Link url="${second}" title="Morning Light"/> by Another Artist.`,
  ].join("\n");
  vi.mocked(api.get).mockResolvedValueOnce({ data: { ok: true, messages: [{
    id: 1, thread_id: 7, role: "assistant", content,
    metadata: { origin: "chatgpt_import" },
  }] } });

  render(<Transcript />);
  const panel = await screen.findByRole("region", { name: "Spotify tracks" });
  const [firstRow, secondRow] = within(panel).getAllByRole("listitem");
  expect(within(firstRow).getByRole("link", { name: "Night Drive" })).toHaveAttribute("href", first);
  expect(within(firstRow).getByText("Example Artist", { selector: "strong" })).toBeInTheDocument();
  expect(fetchArtwork).not.toHaveBeenCalled();
  observers.forEach((enter) => enter());
  await waitFor(() => expect(firstRow.querySelector("img")).toHaveAttribute("src", cover));
  expect(secondRow.querySelector("img")).toBeNull();
  expect(panel.querySelector("iframe")).toBeNull();
  expect(fetchArtwork).toHaveBeenCalledWith(
    `https://open.spotify.com/oembed?url=${encodeURIComponent(first)}`,
    expect.objectContaining({ credentials: "omit", referrerPolicy: "no-referrer", redirect: "error" }),
  );
  fireEvent.click(within(firstRow).getByRole("button", { name: "Show Spotify player for Night Drive" }));
  expect(within(firstRow).getByTitle("Spotify player for Night Drive")).toBeInTheDocument();
});

it("renders archived rows, statistics and citations while preserving genuine code examples", async () => {
  const source = '<Cite ref="turn4search0"/>';
  const example = `<box>\n  ${source}\n</box>`;
  const content = [
    `An introduction. ${source}`,
    "",
    "<box gap={3}>",
    '  <row align="start" gap={3}>',
    '    <box background="surface-secondary"><icon name="sun"/></box>',
    '    <box flex="1" gap={1}>',
    "      **Morning routine**",
    "",
    "      The description has *emphasis* and [a link](https://example.com/guide).",
    "    </box>",
    "  </row>",
    '  <divider color="subtle"/>',
    '  <row><box flex="1">A second row.</box></row>',
    "</box>",
    "<box>",
    "  <grid columns={2}>",
    '    <grid-item><box background="surface-secondary"><title size="2xl">51%</title><text>First value</text></box></grid-item>',
    '    <grid-item><box background="surface-secondary"><title size="2xl">43%</title><text>Second value</text></box></grid-item>',
    "  </grid>",
    '  <caption>Source: Example Survey. <Cite ref="turn5view0"/></caption>',
    "</box>",
    "",
    '<box><AsyncImage ref="turn9image0"/><caption>Image caption</caption></box>',
    "",
    "```text",
    example,
    "```",
    "",
    `Inline markup example: \`${source}\``,
  ].join("\n");
  vi.mocked(api.get).mockResolvedValueOnce({ data: { ok: true, messages: [{
    id: 1, thread_id: 7, role: "assistant", content,
    metadata: { origin: "chatgpt_import", raw_message: { metadata: {
      search_result_groups: [{ domain: "example.com", entries: [{ title: "Unmatched result", url: "https://example.com/unmatched" }] }],
      model_dil_v2: { appData: { opGenui: { componentResults: {
        citation: { componentName: "Cite", status: "resolved", state: { items: [
          { ref_id: "turn4search0", title: "Exact source", url: "https://example.com/citation" },
          { ref_id: "turn5view0", title: "Unsafe source", url: "javascript:alert(1)" },
        ] } },
      } } } },
    } } },
  }] } });

  const { container } = render(<Transcript />);
  const firstRow = await screen.findByText("Morning routine", { selector: "strong" });
  expect(firstRow.closest("[data-imported-layout]")).toContainElement(screen.getByText("A second row."));
  expect(screen.getByText("emphasis", { selector: "em" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "a link" })).toHaveAttribute("href", "https://example.com/guide");
  expect(screen.getByText("51%").closest("[data-imported-layout]")).toContainElement(screen.getByText("43%"));
  expect(screen.getByRole("link", { name: "Exact source" })).toHaveAttribute("href", "https://example.com/citation");
  expect(screen.getByText("Source link unavailable")).toBeInTheDocument();
  expect(screen.getByText("Archived image unavailable")).toBeInTheDocument();
  expect(screen.getByText("Image caption")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /unsafe|unmatched/i })).toBeNull();
  expect(container.querySelectorAll("pre code")).toHaveLength(1);
  expect(container.querySelector("pre code")?.textContent?.trim()).toBe(example);
  expect(screen.getByText(source, { selector: "code:not(pre code)" })).toBeInTheDocument();
});
