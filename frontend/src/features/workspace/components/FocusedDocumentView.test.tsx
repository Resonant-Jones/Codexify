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
