import { render, screen, fireEvent, within, waitFor } from "@testing-library/react";
import { afterEach, it, expect, vi } from "vitest";

import { WORKSPACE_OPEN_EVENT } from "../state/useWorkspaceState";
import { STRUCTURED_MIME } from "../structuredDocument";

import StructuredDocument from "./StructuredDocument";
import WorkspaceInspectorPanel from "./WorkspaceInspectorPanel";

const run = (text: string) => ({ text, marks: [] });
const block = (kind: string, text: string) => ({ kind, runs: [run(text)], children: [] });
function inspect(extra: object) {
  const view = {
    id: "root",
    title: "Journal",
    kind: "page",
    provider: "Archive",
    blocks: [],
    tables: [],
    complete: true,
    page_size: 25,
    ...extra,
  };
  const fetch = vi.fn(async () => new Response(JSON.stringify(view)));
  vi.stubGlobal("fetch", fetch);
  render(
    <WorkspaceInspectorPanel
      selectedItem={{
        kind: "document",
        item: { id: "root", src_url: "", mime_type: STRUCTURED_MIME },
      }}
    />
  );
  return fetch;
}
afterEach(() => vi.unstubAllGlobals());

it("uses the Inspector for ordered and nested native blocks without executing source markup", async () => {
  const raw = '<img src=x onerror="alert(1)">';
  const fetch = inspect({
    blocks: [
      block("heading", "Trip"),
      {
        ...block("toggle", "Notes"),
        children: [block("numbered_item", "First"), block("numbered_item", "Second")],
      },
      {
        ...block("paragraph", ""),
        runs: [{ ...run(raw), marks: ["bold"], href: "javascript:alert(1)" }],
      },
      block("quote", "Quote"),
      block("divider", ""),
      block("callout", "Remember"),
      block("code", "<script>"),
      block("opaque", ""),
    ],
  });
  const article = await screen.findByRole("article");
  fireEvent.click(screen.getByText("Notes"));
  expect(
    within(article)
      .getAllByRole("listitem")
      .map((e) => e.textContent)
  ).toEqual(["First", "Second"]);
  expect(screen.getByText(raw).tagName).toBe("STRONG");
  expect(article.querySelector("img,script,a,button")).toBeNull();
  expect(article.querySelector("pre")).toHaveTextContent("<script>");
  expect(screen.getByText(/Unsupported block/)).toBeVisible();
  expect(fetch).toHaveBeenCalledTimes(1);
});
it("distinguishes missing, null, empty and falsy values and opens the canonical row", async () => {
  const cells = [
    { kind: "unavailable" },
    { kind: "opaque" },
    { kind: "number", value: null },
    { kind: "text", runs: [] },
    { kind: "number", value: 0 },
    { kind: "boolean", value: false },
    { kind: "references", links: [null] },
  ];
  const fetch = inspect({
    kind: "database",
    tables: [
      {
        total: 26,
        columns: cells.map((c, i) => ({ name: "Column " + i, kind: c.kind })),
        records: [{ page: { id: "page", title: "Row" }, cells }],
      },
    ],
  });
  const table = await screen.findByRole("table");
  expect(
    within(table)
      .getAllByRole("cell")
      .map((e) => e.textContent?.trim())
  ).toEqual([
    "Unavailable",
    "Unsupported",
    "Null",
    "Empty",
    "0",
    "false",
    "(Unresolved reference)",
  ]);
  const listener = vi.fn();
  window.addEventListener(WORKSPACE_OPEN_EVENT, listener, { once: true });
  fireEvent.click(screen.getByRole("button", { name: "Row" }));
  expect(listener.mock.calls[0][0].detail.doc.id).toBe("page");
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(expect.stringMatching(/offset=25$/), expect.anything())
  );
});
it("never tries to retrieve missing custody", async () => {
  const fetch = inspect({
    blocks: [
      {
        ...block("file", ""),
        asset: { state: "failed", caption: [run("Original caption")], name: "Report.pdf" },
      },
    ],
  });
  expect(await screen.findByText("Original caption")).toBeVisible();
  expect(screen.getByText(/Unavailable \(failed\)/)).toBeVisible();
  expect(fetch).toHaveBeenCalledTimes(1);
});

it("lets the focused host contain child activation without changing workspace selection", async () => {
  const target = { id: "child", title: "Linked page" };
  const listener = vi.fn();
  const onNavigate = vi.fn();
  window.addEventListener(WORKSPACE_OPEN_EVENT, listener);
  try {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({
          id: "root",
          title: "Root",
          provider: "Archive",
          kind: "page",
          tables: [],
          blocks: [{ ...block("child_document", ""), target }],
        })
      )
    );
    render(<StructuredDocument id="root" onNavigate={onNavigate} />);
    fireEvent.click(await screen.findByRole("button", { name: "Linked page" }));
    expect(onNavigate).toHaveBeenCalledWith(
      target,
      0,
      screen.getByRole("button", { name: "Linked page" })
    );
    expect(listener).not.toHaveBeenCalled();
    expect(screen.getByRole("heading")).toHaveTextContent("Root");
  } finally {
    window.removeEventListener(WORKSPACE_OPEN_EVENT, listener);
  }
});
