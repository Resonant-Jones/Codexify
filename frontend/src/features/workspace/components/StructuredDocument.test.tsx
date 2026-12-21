import { render, screen, fireEvent, within, waitFor } from "@testing-library/react";
import { afterEach, it, expect, vi } from "vitest";

import { WORKSPACE_OPEN_EVENT } from "../state/useWorkspaceState";
import { STRUCTURED_MIME } from "../structuredDocument";

import StructuredDocument from "./StructuredDocument";
import WorkspaceInspectorPanel from "./WorkspaceInspectorPanel";

const run = (text: string) => ({ text, marks: [] });
const block = (kind: string, text: string) => ({ kind, runs: [run(text)], children: [] });
function inspect(extra: object, access?: (init: RequestInit) => Response) {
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
  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    if (access && url.endsWith("/guardian-access")) return access(init);
    return new Response(JSON.stringify(view), {
      headers: access ? { "X-Guardian-Document-Access": "available" } : {},
    });
  });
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

it("keeps reading, explicit Project access and index state distinct", async () => {
  const writes: object[] = [];
  function response(enabled: boolean, embedding_status: string) {
    return Response.json({
      document_id: "root",
      project_name: "Fieldwork",
      project_id: 7,
      enabled,
      embedding_status,
    });
  }
  inspect({}, (init) => {
    if (init.method !== "PUT") return response(false, "ready");
    writes.push(JSON.parse(String(init.body)));
    if (writes.length === 1) return response(true, "failed");
    return response(writes.length === 2, "ready");
  });
  const toggle = await screen.findByRole("checkbox", {
    name: "Available to Guardian in Fieldwork",
  });
  expect(toggle).not.toBeChecked();
  expect(screen.queryByText("Index ready")).toBeNull();
  expect(writes).toHaveLength(0);
  fireEvent.click(toggle);
  expect(await screen.findByText("Indexing failed")).toBeVisible();
  expect(toggle).toBeChecked();
  fireEvent.click(screen.getByText("Retry indexing"));
  expect(await screen.findByText("Index ready")).toBeVisible();
  fireEvent.click(toggle);
  expect(await screen.findByText(/Reading only/)).toBeVisible();
  expect(toggle).not.toBeChecked();
  expect(writes).toEqual([true, true, false].map((enabled) => ({ project_id: 7, enabled })));
});

it("does not claim withdrawal or readiness when the server cannot confirm access", async () => {
  inspect({}, () => new Response(null, { status: 503 }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Could not confirm Guardian access");
  expect(screen.getByRole("heading", { name: "Journal" })).toBeVisible();
  expect(screen.queryByRole("checkbox")).toBeNull();
});

it("keeps focused navigation read-only and limits explicit access to the displayed record", async () => {
  const page = { id: "record", title: "North" };
  const writes: object[] = [];
  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    const id = url.includes("/record/") ? page.id : "database";
    if (url.endsWith("/guardian-access")) {
      const selection = init.method === "PUT" && JSON.parse(String(init.body));
      if (selection) writes.push({ id, ...selection });
      return Response.json({
        document_id: id,
        project_id: 7,
        project_name: "Fieldwork",
        enabled: Boolean(selection && selection.enabled),
        embedding_status: "pending",
      });
    }
    const database = id === "database";
    return Response.json(
      {
        id,
        title: database ? "Survey" : page.title,
        provider: "Archive",
        kind: database ? "database" : "page",
        blocks: [],
        tables: database ? [{ columns: [], records: [{ page, cells: [] }], total: 1 }] : [],
        page_size: 25,
      },
      { headers: { "X-Guardian-Document-Access": "available" } }
    );
  });
  vi.stubGlobal("fetch", fetch);
  const onNavigate = vi.fn();
  const verifyOrigin = vi.fn(async () => true);
  const host = { onNavigate, verifyOrigin };
  const { rerender } = render(<StructuredDocument id="database" {...host} />);
  expect(await screen.findByText(/Reading only/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: page.title }));
  expect(onNavigate).toHaveBeenCalledWith(page, 0, expect.any(HTMLButtonElement));
  rerender(<StructuredDocument id={page.id} {...host} />);
  expect(await screen.findByRole("heading", { name: page.title })).toBeVisible();
  expect(await screen.findByText(/Reading only/)).toBeVisible();
  expect(screen.queryByText("Indexing pending")).toBeNull();
  expect(writes).toEqual([]);
  fireEvent.click(screen.getByRole("checkbox"));
  expect(await screen.findByText("Indexing pending")).toBeVisible();
  expect(writes).toEqual([{ id: page.id, project_id: 7, enabled: true }]);
  rerender(<StructuredDocument id="database" {...host} />);
  expect(await screen.findByText(/Reading only/)).toBeVisible();
  expect(screen.getByRole("checkbox")).not.toBeChecked();
  expect(writes).toHaveLength(1);
});
