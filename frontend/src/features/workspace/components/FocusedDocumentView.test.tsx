import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import api from "@/lib/api";

import { STRUCTURED_MIME } from "../structuredDocument";

import FocusedDocumentView from "./FocusedDocumentView";

const scope = { kind: "project", projectId: 7, threadId: null } as const;
const doc = { id: "root", artifact_type: "uploaded", mime_type: STRUCTURED_MIME };
const view = (id: string) =>
  Response.json({
    id,
    title: "Content " + id,
    kind: "page",
    blocks: [],
    provider: "Archive",
    tables: [],
  });
const get = vi.spyOn(api, "get");
const fetchView = vi.fn<typeof fetch>();
beforeEach(() => {
  vi.stubGlobal("fetch", fetchView);
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  get.mockResolvedValue({ data: { count: 1, documents: [doc] } });
});
afterEach(() => {
  vi.unstubAllGlobals();
  get.mockReset();
  fetchView.mockReset();
});

it.each([
  [scope, { project_id: 7 }],
  [{ kind: "thread", projectId: 7, threadId: 12 } as const, { thread_id: 12 }],
  [{ kind: "project", projectId: null, threadId: null } as const, {}],
] as const)("uses the exact discovery query before reading %j", async (origin, params) => {
  fetchView.mockResolvedValueOnce(view("root"));
  render(<FocusedDocumentView id="root" scope={origin} onReturn={vi.fn()} />);
  expect(await screen.findByRole("heading")).toHaveTextContent("Content root");
  expect(get).toHaveBeenCalledWith("/media/document-artifacts", {
    params: { limit: 100, ...params },
    signal: expect.any(AbortSignal),
  });
  expect(fetchView).toHaveBeenCalledOnce();
  expect(fetchView).toHaveBeenCalledWith(
    expect.stringMatching(/\/documents\/root\/structured\?offset=0$/),
    expect.objectContaining({ cache: "no-store" })
  );
});

it.each(
  [
    [],
    [{ ...doc, artifact_type: "generated" }],
    [{ ...doc, mime_type: "text/plain" }],
    [{ ...doc, id: "other" }],
  ].map((documents) => ({ documents }))
)("refuses unproven relationships $documents", async ({ documents }) => {
  get.mockResolvedValueOnce({ data: { count: documents.length, documents } });
  render(<FocusedDocumentView id="root" scope={scope} onReturn={vi.fn()} />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Document unavailable");
  expect(fetchView).not.toHaveBeenCalled();
  expect(get).toHaveBeenCalledOnce();
});

it("clears a previously visible root on a denied replacement and ignores late responses", async () => {
  const focus = (id: string) => <FocusedDocumentView id={id} scope={scope} onReturn={vi.fn()} />;
  get.mockResolvedValue({
    data: { count: 3, documents: ["root", "slow", "deleted"].map((id) => ({ ...doc, id })) },
  });
  let finish!: (response: Response) => void;
  fetchView
    .mockResolvedValueOnce(view("root"))
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        })
    )
    .mockResolvedValueOnce(new Response(null, { status: 404 }));
  const { rerender } = render(focus("root"));
  await screen.findByText("Content root");
  rerender(focus("slow"));
  expect(screen.queryByText("Content root")).toBeNull();
  await waitFor(() => expect(fetchView).toHaveBeenCalledTimes(2));
  rerender(focus("deleted"));
  await screen.findByRole("alert");
  expect(fetchView.mock.calls[1][1]?.signal?.aborted).toBe(true);
  await act(async () => finish(view("slow")));
  expect(screen.queryByRole("heading")).toBeNull();
  expect(screen.getByRole("alert")).toHaveTextContent("Document unavailable");
});

it("drops the visible table if its thread relationship disappears during paging", async () => {
  fetchView.mockResolvedValueOnce(
    Response.json({
      id: "root",
      kind: "database",
      title: "Private table",
      provider: "Archive",
      page_size: 25,
      tables: [{ columns: [], records: [], total: 26 }],
    })
  );
  render(
    <FocusedDocumentView
      id="root"
      scope={{ kind: "thread", threadId: 12, projectId: 7 }}
      onReturn={vi.fn()}
    />
  );
  const next = await screen.findByRole("button", { name: "Next" });
  get.mockResolvedValueOnce({ data: { count: 0, documents: [] } });
  fireEvent.click(next);
  expect(screen.queryByText("Private table")).toBeNull();
  await screen.findByRole("alert");
  expect(fetchView).toHaveBeenCalledOnce();
  expect(get).toHaveBeenCalledTimes(2);
  expect(get).toHaveBeenLastCalledWith(
    "/media/document-artifacts",
    expect.objectContaining({ params: { limit: 100, thread_id: 12 } })
  );
});

const target = (id: string) => ({ id, title: "Same label" });
const link = (id: string) => ({
  kind: "document_link",
  target: target(id),
  label: "Open " + id,
  runs: [],
  children: [],
});
function page(id: string, blocks: object[]) {
  return Response.json({
    id,
    title: "Content " + id,
    kind: "page",
    provider: "Archive",
    blocks,
    tables: [],
  });
}
const press = async (name: string) => fireEvent.click(await screen.findByRole("button", { name }));
const mount = (origin: React.ComponentProps<typeof FocusedDocumentView>["scope"] = scope) =>
  render(<FocusedDocumentView id="root" scope={origin} onReturn={vi.fn()} />);
const thread = { kind: "thread", projectId: 7, threadId: 12 } as const;

it("follows resolved links without requiring another Project tile, and returns directly to the root", async () => {
  const root = () => page("root", [link("child"), { ...link("unknown"), target: null }]);
  fetchView
    .mockResolvedValueOnce(root())
    .mockResolvedValueOnce(page("child", [link("next")]))
    .mockResolvedValueOnce(view("next"))
    .mockResolvedValueOnce(root());
  mount();
  await screen.findByText(/Unresolved reference/);
  expect(screen.queryByRole("button", { name: /unknown/ })).toBeNull();
  await press("Open child");
  await press("Open next");
  await screen.findByText("Content next");
  await press("Return to root");
  expect(await screen.findByText("Open child")).toHaveFocus();
  expect(screen.queryByRole("button", { name: "Back" })).toBeNull();
  expect(
    fetchView.mock.calls.map(([url]) => String(url).split("/documents/")[1].split("/")[0])
  ).toEqual(["root", "child", "next", "root"]);
  expect(get).toHaveBeenCalledTimes(4);
});

it.each(["thread", "project", "foreign account", "wrong identity"])(
  "fails closed on a nested read with %s denial",
  async (reason) => {
    fetchView.mockResolvedValueOnce(page("root", [link("child")]));
    mount(reason === "thread" ? thread : scope);
    await screen.findByText("Content root");
    if (reason === "project") get.mockResolvedValueOnce({ data: { count: 0, documents: [] } });
    fetchView.mockResolvedValueOnce(
      reason === "wrong identity" ? view("other") : new Response(null, { status: 404 })
    );
    await press("Open child");
    expect(await screen.findByRole("alert")).toHaveTextContent("Document unavailable");
    expect(screen.queryByRole("heading")).toBeNull();
    expect(fetchView).toHaveBeenCalledTimes(["thread", "project"].includes(reason) ? 1 : 2);
    expect(get).toHaveBeenLastCalledWith(
      "/media/document-artifacts",
      expect.objectContaining({
        params: reason === "thread" ? { thread_id: 12, limit: 100 } : { project_id: 7, limit: 100 },
      })
    );
  }
);

it("retires a pending child on Back and ignores delivery after a sibling opens", async () => {
  const root = () => page("root", [link("slow"), link("current")]);
  let deliver!: (response: Response) => void;
  fetchView
    .mockResolvedValueOnce(root())
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          deliver = resolve;
        })
    )
    .mockResolvedValueOnce(root())
    .mockResolvedValueOnce(view("current"))
    .mockResolvedValueOnce(root());
  mount();
  await press("Open slow");
  await waitFor(() => expect(fetchView).toHaveBeenCalledTimes(2));
  await press("Back");
  await press("Open current");
  await screen.findByText("Content current");
  expect(fetchView.mock.calls[1][1]?.signal?.aborted).toBe(true);
  await act(async () => deliver(view("slow")));
  expect(screen.getByRole("heading")).toHaveTextContent("Content current");
  await press("Back");
  expect(await screen.findByText("Open current")).toHaveFocus();
});

it("restores the paginated database, scroll and exact record link after an unavailable record", async () => {
  const table = (id: string) =>
    Response.json({
      id: "root",
      title: "Database",
      kind: "database",
      provider: "Archive",
      blocks: [],
      page_size: 25,
      tables: [{ columns: [], total: 26, records: [{ page: target(id), cells: [] }] }],
    });
  fetchView
    .mockResolvedValueOnce(table("first"))
    .mockResolvedValueOnce(table("last"))
    .mockResolvedValueOnce(new Response(null, { status: 404 }))
    .mockResolvedValueOnce(table("last"));
  mount();
  await press("Next");
  const region = await screen.findByRole("region");
  region.scrollLeft = 142;
  const host = screen.getByRole("article").parentElement!;
  host.scrollTop = 96;
  await press("Same label");
  await screen.findByRole("alert");
  expect(screen.queryByRole("table")).toBeNull();
  await press("Back");
  expect(await screen.findByText("Same label")).toHaveFocus();
  expect(screen.getByRole("region").scrollLeft).toBe(142);
  expect(screen.getByRole("article").parentElement!.scrollTop).toBe(96);
  expect(fetchView.mock.calls[2][0]).toMatch(/documents\/last\/structured/);
  expect(fetchView.mock.calls[3][0]).toMatch(/documents\/root\/structured\?offset=25$/);
});

const pdf = {
  kind: "file",
  runs: [],
  children: [],
  asset: {
    document_id: "root",
    key: "occurrence",
    state: "verified",
    name: "Survey.pdf",
    mime: "application/pdf",
    caption: [],
  },
};

it("aborts and discards a download when its focused visit is retired", async () => {
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  const revokeObjectURL = vi.fn();
  class LocalURL extends URL {
    static createObjectURL = () => "blob:discard";
    static revokeObjectURL = revokeObjectURL;
  }
  vi.stubGlobal("URL", LocalURL);
  let deliver!: (response: Response) => void;
  fetchView
    .mockResolvedValueOnce(page("root", [pdf, link("child")]))
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          deliver = resolve;
        })
    )
    .mockResolvedValueOnce(view("child"));
  try {
    mount();
    await press("Download Survey.pdf");
    await waitFor(() => expect(fetchView).toHaveBeenCalledTimes(2));
    expect(fetchView.mock.calls[1][0]).toMatch(/root\/structured\/attachments\/occurrence$/);
    await press("Open child");
    await screen.findByText("Content child");
    expect(fetchView.mock.calls[1][1]?.signal?.aborted).toBe(true);
    await act(async () =>
      deliver(new Response("pdf", { headers: { "Content-Type": "application/pdf" } }))
    );
    await waitFor(() => expect(revokeObjectURL).toHaveBeenCalledWith("blob:discard"));
    expect(click).not.toHaveBeenCalled();
  } finally {
    click.mockRestore();
  }
});

it("checks thread membership again on Back instead of trusting a previous visit", async () => {
  const present = { data: { count: 2, documents: [doc, { ...doc, id: "child" }] } };
  get
    .mockResolvedValueOnce(present)
    .mockResolvedValueOnce(present)
    .mockResolvedValueOnce({ data: { count: 0, documents: [] } });
  fetchView
    .mockResolvedValueOnce(page("root", [link("child")]))
    .mockResolvedValueOnce(view("child"));
  mount(thread);
  await press("Open child");
  await screen.findByText("Content child");
  await press("Back");
  await screen.findByRole("alert");
  expect(screen.queryByRole("heading")).toBeNull();
  expect(fetchView).toHaveBeenCalledTimes(2);
});

it("does not treat a database's thread membership as permission to download a record file", async () => {
  fetchView.mockResolvedValueOnce(
    Response.json({
      id: "root",
      title: "Database",
      kind: "database",
      provider: "Archive",
      blocks: [],
      page_size: 25,
      tables: [
        {
          columns: [{ kind: "files", name: "Evidence" }],
          total: 1,
          records: [
            {
              page: target("record"),
              cells: [{ kind: "files", files: [{ ...pdf.asset, document_id: "record" }] }],
            },
          ],
        },
      ],
    })
  );
  mount(thread);
  await press("Download Survey.pdf");
  expect(await screen.findByRole("alert")).toHaveTextContent("Attachment unavailable");
  expect(get).toHaveBeenCalledTimes(2);
  expect(fetchView).toHaveBeenCalledOnce();
});

function eligibleView() {
  fetchView
    .mockResolvedValueOnce(
      Response.json(
        {
          id: "root",
          title: "Field notes",
          kind: "page",
          blocks: [],
          provider: "Archive",
          tables: [],
        },
        { headers: { "X-Guardian-Document-Access": "available" } }
      )
    )
    .mockResolvedValueOnce(
      Response.json({
        document_id: "root",
        project_id: 7,
        project_name: "Survey",
        enabled: true,
        embedding_status: "ready",
      })
    );
}

it.each([null, 42])("keeps focus when the conversation Project is %s", async (projectId) => {
  eligibleView();
  const open = vi.fn();
  render(
    <FocusedDocumentView id="root" scope={scope} onReturn={vi.fn()} ask={{ projectId, open }} />
  );
  const ask = await screen.findByRole("button", { name: "Ask Guardian" });
  expect(ask).toBeDisabled();
  expect(screen.getByText(/Open a conversation in Survey/)).toBeVisible();
  fireEvent.click(ask);
  expect(open).not.toHaveBeenCalled();
});

it("invalidates a pending handoff on dismissal without submitting or granting access", async () => {
  eligibleView();
  const open = vi.fn(
    (_target: unknown, _signal: AbortSignal, _visits: unknown) => new Promise<boolean>(() => {})
  );
  const { unmount } = render(
    <FocusedDocumentView id="root" scope={scope} onReturn={vi.fn()} ask={{ projectId: 7, open }} />
  );
  const ask = await screen.findByRole("button", { name: "Ask Guardian" });
  fireEvent.click(ask);
  fireEvent.click(ask);
  await waitFor(() =>
    expect(open).toHaveBeenCalledExactlyOnceWith(
      { id: "root", title: "Field notes", projectId: 7, projectName: "Survey" },
      expect.any(AbortSignal),
      [{ id: "root", position: expect.objectContaining({ offset: 0 }) }]
    )
  );
  const signal = open.mock.calls[0][1];
  unmount();
  expect(signal.aborted).toBe(true);
  expect(fetchView.mock.calls.every(([, init]) => !init?.method || init.method === "GET")).toBe(
    true
  );
});

const resume = {
  projectId: 7,
  visits: [
    { id: "root", position: { offset: 25, top: 83, left: 19, occurrence: 0, target: "child" } },
    { id: "child", position: { offset: 0, top: 170, left: 0, occurrence: 0 } },
  ],
};

function resumeView() {
  return render(
    <FocusedDocumentView
      id="root"
      scope={scope}
      resume={resume}
      onReturn={vi.fn()}
      onConversation={vi.fn()}
    />
  );
}

const status = (document_id: string, project_id = 7) =>
  Response.json({
    document_id,
    project_id,
    enabled: false,
    embedding_status: "ready",
  });

const database = () =>
  Response.json({
    id: "root",
    kind: "database",
    title: "Database",
    provider: "Archive",
    blocks: [],
    page_size: 25,
    tables: [{ columns: [], total: 26, records: [{ page: target("child"), cells: [] }] }],
  });

it("rechecks the saved table page before restoring a withdrawn but readable record", async () => {
  fetchView
    .mockResolvedValueOnce(status("child"))
    .mockResolvedValueOnce(database())
    .mockResolvedValueOnce(view("child"))
    .mockResolvedValueOnce(database());
  resumeView();
  const heading = await screen.findByRole("heading");
  expect(heading).toHaveFocus();
  expect(heading).toHaveTextContent("Content child");
  expect(screen.getByRole("article").parentElement!.scrollTop).toBe(170);
  expect(fetchView.mock.calls[1][0]).toMatch(/root\/structured\?offset=25$/);
  fireEvent.click(screen.getByRole("button", { name: "Back" }));
  expect(await screen.findByText("Same label")).toHaveFocus();
  expect(screen.getByRole("region").scrollLeft).toBe(19);
  expect(screen.getByRole("article").parentElement!.scrollTop).toBe(83);
  expect(fetchView.mock.calls.every(([, init]) => !init?.method || init.method === "GET")).toBe(
    true
  );
});

it.each(["deleted", "missing link", "changed Project"])(
  "falls back to a freshly authorized ancestor for %s",
  async (denial) => {
    fetchView.mockResolvedValueOnce(status("child", denial === "changed Project" ? 9 : 7));
    if (denial !== "changed Project")
      fetchView.mockResolvedValueOnce(denial === "deleted" ? database() : view("root"));
    if (denial === "deleted") fetchView.mockResolvedValueOnce(new Response(null, { status: 404 }));
    fetchView.mockResolvedValueOnce(status("root")).mockResolvedValueOnce(view("root"));
    resumeView();
    expect(await screen.findByRole("heading")).toHaveTextContent("Content root");
    expect(screen.getByText(/previous location is unavailable/)).toBeVisible();
    expect(screen.queryByText("Content child")).toBeNull();
    expect(
      fetchView.mock.calls.filter(([url]) => String(url).includes("child/structured"))
    ).toHaveLength(denial === "deleted" ? 1 : 0);
  }
);

it("does not render either page when the original Project is unavailable", async () => {
  get.mockResolvedValue({ data: { count: 0, documents: [] } });
  resumeView();
  await screen.findByText("Document unavailable");
  expect(screen.getByRole("button", { name: "Back to Library" })).toBeVisible();
  expect(screen.queryByRole("heading")).toBeNull();
  expect(fetchView).not.toHaveBeenCalled();
});

it("cannot restore a retired visit from a late relationship read", async () => {
  let finish!: (response: Response) => void;
  fetchView.mockResolvedValueOnce(status("child")).mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      })
  );
  const { unmount } = resumeView();
  await waitFor(() => expect(finish).toBeDefined());
  expect(screen.queryByRole("heading")).toBeNull();
  unmount();
  await act(async () => finish(database()));
  expect(fetchView.mock.calls[1][1]?.signal?.aborted).toBe(true);
  expect(fetchView).toHaveBeenCalledTimes(2);
  expect(screen.queryByRole("dialog")).toBeNull();
});
