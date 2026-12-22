import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { requestWorkspaceOpen } from "@/features/workspace/state/useWorkspaceState";
import api from "@/lib/api";

import NotionImport from "../NotionImport";

vi.mock("@/lib/api", () => ({ default: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/features/workspace/state/useWorkspaceState", () => ({ requestWorkspaceOpen: vi.fn() }));
const get = vi.mocked(api.get);
const post = vi.mocked(api.post);
const projects = [{ id: 42, name: "Atlas" }];
const root = { kind: "database", object_id: "source", title: "Compass" };
const job = { status: "queued", job_id: "job", project_id: 42, documents: [] };
const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

beforeEach(() => {
  vi.resetAllMocks();
});

it("requires explicit selection, retries the same intent, and opens the authorized native result", async () => {
  get
    .mockResolvedValueOnce({ data: { available: true, projects, job: null } })
    .mockResolvedValueOnce({ data: { source: "grant", results: [root] } })
    .mockResolvedValueOnce({
      data: {
        job: {
          ...job,
          status: "completed_with_warnings",
          documents: [{ id: "native", title: "Compass" }],
          custody_complete: false,
          traversal_complete: false,
        },
      },
    });
  post.mockRejectedValueOnce(new Error("lost response")).mockResolvedValueOnce({ data: job });
  render(<NotionImport connected />);
  fireEvent.change(await screen.findByLabelText("Search Notion"), { target: { value: "field" } });
  click("Search Notion");
  const checkbox = await screen.findByRole("checkbox");
  expect(checkbox).not.toBeChecked();
  fireEvent.click(checkbox);
  expect(screen.getByText("Import selection")).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Destination Project"), { target: { value: "42" } });
  expect(post).not.toHaveBeenCalled();
  click("Import selection");
  await screen.findByRole("alert");
  click("Import selection");
  await screen.findByText("Completed with warnings");
  expect(post).toHaveBeenCalledTimes(2);
  expect(post.mock.calls[0]).toEqual(post.mock.calls[1]);
  expect(post).toHaveBeenCalledWith("/api/imports/notion", {
    admission_key: expect.any(String),
    source: "grant",
    project_id: 42,
    query: "field",
    cursor: null,
    roots: [{ kind: "database", object_id: "source" }],
  });
  expect(screen.getByText(/attachments are unavailable/)).toBeInTheDocument();
  expect(screen.getByText(/could not be captured/)).toBeInTheDocument();
  click("Open Compass");
  expect(requestWorkspaceOpen).toHaveBeenCalledWith(
    expect.objectContaining({ doc: expect.objectContaining({ id: "native", projectId: 42 }) })
  );
});

it("recovers owner status after disconnect and distinguishes cancellation from failure", async () => {
  get.mockResolvedValueOnce({ data: { available: true, projects, job } }).mockResolvedValueOnce({
    data: {
      available: true,
      projects,
      job: { ...job, status: "failed", cancel_requested: true },
    },
  });
  post.mockResolvedValueOnce({ data: null });
  render(<NotionImport connected={false} />);
  await screen.findByText("Queued");
  expect(screen.queryByLabelText("Search Notion")).toBeNull();
  click("Cancel import");
  await waitFor(() => expect(post).toHaveBeenCalledWith("/api/imports/notion/job/cancel"));
  await screen.findByText("Cancelled");
});
it.each([
  ["running", "Running"],
  ["failed", "Failed"],
  ["completed", "Completed"],
])("presents %s from durable status", async (status, label) => {
  get.mockResolvedValueOnce({ data: { available: true, projects, job: { ...job, status } } });
  render(<NotionImport connected />);
  await screen.findByText(label);
});

it("offers no acquisition on a setup-only profile", async () => {
  get.mockResolvedValueOnce({ data: { available: false, job: null } });
  render(<NotionImport connected />);
  await waitFor(() => expect(get).toHaveBeenCalledOnce());
  expect(screen.queryByLabelText("Search Notion")).toBeNull();
});

it("keeps the import panel hidden when the profile omits the route", async () => {
  get.mockRejectedValueOnce({ response: { status: 404 } });
  const { container } = render(<NotionImport connected />);
  await waitFor(() => expect(get).toHaveBeenCalledOnce());
  expect(container).toBeEmptyDOMElement();
  expect(post).not.toHaveBeenCalled();
});
