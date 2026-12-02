import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import MyGuardianPanel from "../MyGuardianPanel";
import {
  normalizeProfile,
  personaStudioApiMock,
  resetPersonaStudioApiMock,
} from "@/features/personaStudio/__tests__/personaStudioApiMock";

const { readPin } = vi.hoisted(() => ({ readPin: vi.fn() }));
vi.mock("@/features/personaStudio/personaStudioApi", async () => ({
  ...(await import("@/features/personaStudio/__tests__/personaStudioApiMock")).personaStudioApiMock,
  fetchConversationLens: readPin,
}));
const props = {
  guardianName: "Guardian",
  setGuardianName: vi.fn(),
  role: "Artist",
  setRole: vi.fn(),
  notes: "Recover these notes",
  setNotes: vi.fn(),
  imprintRoute: "unavailable" as const,
  inspectorRoute: "unavailable" as const,
  switchUnavailable: true,
  threadId: 8,
};
beforeEach(() => {
  localStorage.clear();
  resetPersonaStudioApiMock();
  readPin.mockReset().mockResolvedValue({ canonical: false, id: null, revision: null });
});

it("creates a canonical Lens and recovers the acknowledged text on remount", async () => {
  const page = render(<MyGuardianPanel {...props} />);
  const prompt = "Use amber annotations.\n\nAsk one question.";
  fireEvent.change(await screen.findByLabelText("Lens name"), { target: { value: "Amber" } });
  fireEvent.change(screen.getByLabelText("Character prompt"), { target: { value: prompt } });
  expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
  fireEvent.click(screen.getByText("Save Lens"));
  expect(await screen.findByText("Saved, revision 1")).toBeInTheDocument();
  expect(await screen.findByText("Saved but not applied to the conversation.")).toBeInTheDocument();
  expect(personaStudioApiMock.createPersonaProfile).toHaveBeenCalledTimes(1);
  page.unmount();
  render(<MyGuardianPanel {...props} />);
  expect(await screen.findByLabelText("Character prompt")).toHaveValue(prompt);
  expect(screen.getByText("Saved, revision 1")).toBeInTheDocument();
  expect(props.setNotes).not.toHaveBeenCalled();
});

it("retains authored text on failure and distinguishes an earlier pin", async () => {
  const profile = normalizeProfile({ id: "sample", name: "Sample", current_revision: 3 });
  resetPersonaStudioApiMock([profile]);
  readPin.mockResolvedValue({
    canonical: true,
    id: profile.id,
    revision: profile.current_revision - 1,
  });
  render(<MyGuardianPanel {...props} />);
  expect(await screen.findByText("Saved but not applied to the conversation.")).toBeInTheDocument();
  personaStudioApiMock.updatePersonaProfile.mockRejectedValueOnce({ response: { status: 503 } });
  const editor = screen.getByLabelText("Character prompt");
  fireEvent.change(editor, { target: { value: "Keep this draft" } });
  fireEvent.click(screen.getByText("Save Lens"));
  expect(await screen.findByText("Save failed")).toBeInTheDocument();
  expect(editor).toHaveValue("Keep this draft");
  expect(screen.getByRole("alert")).toHaveTextContent("503");
});

it("shows applied only for the exact server-resolved revision", async () => {
  const profile = normalizeProfile({ id: "verified", name: "Verified" });
  resetPersonaStudioApiMock([profile]);
  readPin.mockResolvedValue({
    canonical: true,
    id: profile.id,
    revision: profile.current_revision,
  });
  render(<MyGuardianPanel {...props} />);
  expect(await screen.findByText("Applied to the selected conversation.")).toBeInTheDocument();
  expect(readPin).toHaveBeenCalledWith(8);
});

it.each([
  [401, "Sign in again"],
  [403, "does not have access"],
  [404, "unavailable on this runtime"],
  [503, "HTTP 503"],
])("withholds the editor after catalog HTTP %s", async (status, message) => {
  personaStudioApiMock.fetchPersonaProfiles.mockRejectedValueOnce({ response: { status } });
  render(<MyGuardianPanel {...props} />);
  expect(await screen.findByRole("alert")).toHaveTextContent(String(message));
  expect(screen.queryByLabelText("Character prompt")).toBeNull();
  expect(screen.getByLabelText("Assistant nickname")).toBeInTheDocument();
  fireEvent.click(screen.getByText("Retry loading Lenses"));
  await waitFor(() => expect(screen.getByLabelText("Character prompt")).toBeInTheDocument());
});

it("keeps character editing available when mounted diagnostic routes reject the account", async () => {
  const api = (await import("@/lib/api")).default;
  const read = vi.spyOn(api, "get").mockRejectedValue({ response: { status: 403 } });
  const post = vi.spyOn(api, "post");
  try {
    render(<MyGuardianPanel {...props} imprintRoute="available" inspectorRoute="available" />);
    await screen.findByLabelText("Character prompt");
    fireEvent.click(screen.getByText("Imprint Review"));
    expect(
      await screen.findByText("This account does not have access to Imprint Review.")
    ).toBeVisible();
    fireEvent.click(screen.getByText("Advanced"));
    expect(
      await screen.findByText("This account does not have access to System Prompt Inspector.")
    ).toBeVisible();
    expect(screen.queryByText("No active imprint")).toBeNull();
    expect(screen.queryByText("Generate Proposal")).toBeNull();
    expect(post).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Character prompt")).toBeEnabled();
  } finally {
    read.mockRestore();
    post.mockRestore();
  }
});

it("requires explicit correction of text the manifest would trim", async () => {
  render(<MyGuardianPanel {...props} />);
  fireEvent.change(await screen.findByLabelText("Lens name"), { target: { value: "Juniper" } });
  const editor = screen.getByLabelText("Character prompt");
  fireEvent.change(editor, { target: { value: "  Preserve these spaces." } });
  expect(editor).toHaveValue("  Preserve these spaces.");
  expect(screen.getByText("Save Lens")).toBeDisabled();
  expect(screen.getByRole("alert")).toHaveTextContent("store your exact text");
});
