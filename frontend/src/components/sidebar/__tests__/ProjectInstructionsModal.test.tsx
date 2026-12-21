import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

const { get, put, post } = vi.hoisted(() => ({
  get: vi.fn(),
  put: vi.fn(),
  post: vi.fn(),
}));

vi.mock("@/lib/api", () => ({ default: { get, put, post } }));

import ProjectInstructionsModal from "../ProjectInstructionsModal";

describe("ProjectInstructionsModal", () => {
  afterEach(() => vi.clearAllMocks());

  it("loads, saves against the active revision, and explicitly enables a reviewed draft", async () => {
    get.mockResolvedValue({
      data: {
        active: { revision_id: "active-id", revision: 3, content: "current guidance", status: "active" },
        drafts: [{ revision_id: "draft-id", revision: 4, content: "candidate guidance", status: "draft" }],
      },
    });
    put.mockResolvedValue({ data: {} });
    post.mockResolvedValue({ data: {} });

    render(
      <ProjectInstructionsModal
        project={{ id: "project/7", name: "Research" } as never}
        onClose={vi.fn()}
      />
    );

    const editor = await screen.findByLabelText("Active instructions");
    expect(editor).toHaveValue("current guidance");
    expect(screen.getByText("candidate guidance")).toBeInTheDocument();
    expect(get).toHaveBeenCalledWith("/projects/project%2F7/instructions");

    fireEvent.change(editor, { target: { value: "edited guidance" } });
    fireEvent.click(screen.getByRole("button", { name: "Save instructions" }));
    await waitFor(() => {
      expect(put).toHaveBeenCalledWith("/projects/project%2F7/instructions", {
        content: "edited guidance",
        expected_revision: 3,
      });
    });

    fireEvent.click(screen.getByRole("button", { name: "Review and enable" }));
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(
        "/projects/project%2F7/instructions/draft-id/activate",
        { expected_active_revision: 3 }
      );
    });
  });
});
