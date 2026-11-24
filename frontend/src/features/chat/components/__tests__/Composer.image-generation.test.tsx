import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Composer } from "../Composer";
import api from "@/lib/api";

vi.mock("@/lib/api", () => ({ default: { get: vi.fn(), post: vi.fn() } }));
beforeEach(() => {
  vi.mocked(api.get).mockResolvedValue({
    data: {
      default_provider: "openai",
      default_model: "sunburst-model",
      providers: [
        {
          id: "openai",
          label: "OpenAI",
          available: true,
          unavailable_reason: null,
          models: ["sunburst-model", "flare-model"],
          default_model: "sunburst-model",
          model_aliases: { sunburst: "sunburst-model", flare: "flare-model" },
        },
      ],
    },
  });
});
afterEach(() => {
  cleanup();
  localStorage.clear();
  sessionStorage.clear();
  vi.resetAllMocks();
});

it.each(["/sunburst A fox", "I'd love an image of a fox"])(
  "passes image intent for %s",
  async (draft) => {
    const user = userEvent.setup(),
      onSend = vi.fn().mockResolvedValue(undefined);
    render(<Composer onSend={onSend} />);
    fireEvent.change(screen.getByTestId("composer-textarea"), { target: { value: draft } });
    await user.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() =>
      expect(onSend).toHaveBeenCalledWith(
        draft,
        expect.objectContaining({
          imageGeneration: expect.objectContaining({
            prompt: draft.startsWith("/") ? "A fox" : draft,
          }),
        })
      )
    );
  }
);

it("opens the model-specific prompt form for a bare slash command", async () => {
  const user = userEvent.setup(),
    onSend = vi.fn().mockResolvedValue(undefined);
  render(<Composer onSend={onSend} />);
  fireEvent.change(screen.getByTestId("composer-textarea"), { target: { value: "/flare" } });
  await user.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByRole("option", { name: "flare-model" });
  expect(screen.getByLabelText("Model")).toHaveValue("flare-model");
  expect(onSend).not.toHaveBeenCalled();
  await user.type(screen.getByLabelText("Prompt"), "A fox");
  await user.click(screen.getByRole("button", { name: "Generate" }));
  expect(onSend).toHaveBeenCalledWith("A fox", {
    imageGeneration: { prompt: "A fox", provider: "openai", model: "flare-model" },
  });
});

it("uses the existing Generate image action", async () => {
  const user = userEvent.setup(),
    onSend = vi.fn().mockResolvedValue(undefined);
  render(<Composer onSend={onSend} />);
  await user.click(screen.getByRole("button", { name: "Open composer actions" }));
  await user.click(screen.getByRole("menuitem", { name: "Generate image" }));
  await screen.findByRole("option", { name: "sunburst-model" });
  await user.type(screen.getByLabelText("Prompt"), "A fox");
  await user.click(screen.getByRole("button", { name: "Generate" }));
  expect(onSend).toHaveBeenCalledWith("A fox", {
    imageGeneration: { prompt: "A fox", provider: "openai", model: "sunburst-model" },
  });
});

it("keeps quoted examples on the normal chat path", async () => {
  const user = userEvent.setup(),
    onSend = vi.fn().mockResolvedValue(undefined);
  render(<Composer onSend={onSend} />);
  fireEvent.change(screen.getByTestId("composer-textarea"), {
    target: { value: "> generate an image of a cat" },
  });
  await user.click(screen.getByRole("button", { name: "Send" }));
  expect(onSend.mock.calls[0][1].imageGeneration).toBeUndefined();
});
