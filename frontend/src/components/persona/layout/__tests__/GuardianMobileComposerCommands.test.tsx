import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { SlashCommandDefinition } from "@/contracts/slashCommands";
import { CHAT_COMPOSER_SEND_EDGE_INSET_CLASS } from "@/features/chat/chatLane";
import { Composer } from "@/features/chat/components/Composer";

function command(
  id: string,
  interactionModes: string[],
  fields: Partial<SlashCommandDefinition> = {}
): SlashCommandDefinition {
  return {
    id,
    token: `/${id}`,
    scaffold: `/${id}`,
    label: id[0].toUpperCase() + id.slice(1),
    description: "Test command",
    aliases: [],
    keywords: [],
    interactionModes,
    effects: null,
    availability: "unknown",
    availabilityReason: "eligibility_not_evaluated",
    ...fields,
  };
}

const projectEffects = { intentKind: "workspace", retrievalHint: "project" } as const;
const commands = [
  command("project", ["chat_intent", "composer_control"], {
    effects: projectEffects, aliases: ["repo"],
  }),
  ...["provider", "model", "mode", "retrieval"].map((id) =>
    command(id, ["composer_control"])
  ),
  command("obsidian", ["chat_intent"], {
    aliases: ["obs"], effects: { intentKind: "integration", retrievalHint: "none" },
  }),
  command("workspace", ["chat_intent"], { effects: projectEffects }),
  command("codex_entry", ["chat_intent"], {
    aliases: ["codex"], effects: { intentKind: "codex", retrievalHint: "none" },
  }),
  command("new_draft", ["chat_intent"], {
    scaffold: "/new_draft ",
    effects: { intentKind: "help", retrievalHint: "none" },
  }),
  command("future", ["native_action"]),
];

const projectOptions = [
  { value: "1", label: "General" },
  { value: "2", label: "Project Knowledge Base" },
];
const providerOptions = [
  { value: "local", label: "Local" },
  {
    value: "cloud",
    label: "Cloud",
    description: "Cloud providers are disabled.",
    disabled: true,
  },
];
const modelOptions = [
  { value: "qwen3.5:9b", label: "qwen3.5:9b" },
  { value: "qwen3.5:32b", label: "qwen3.5:32b" },
];
const inferenceModeOptions = [
  { value: "default", label: "Auto" },
  { value: "no_think", label: "Fast" },
];
const sourceOptions = [
  { value: "project", label: "Project" },
  { value: "personal_knowledge", label: "Personal Knowledge" },
];

function renderComposer(
  overrides: Partial<React.ComponentProps<typeof Composer>> = {}
) {
  const props: React.ComponentProps<typeof Composer> = {
    onSend: vi.fn(),
    draftValue: "",
    compactMobile: true,
    slashCommandLibrary: {
      status: "ready",
      manifest: { schemaVersion: 1, manifestRevision: "fixture", commands },
    },
    activeProviderId: "local",
    providerOptions,
    onProviderChange: vi.fn(),
    activeModelId: "qwen3.5:9b",
    modelOptions,
    onModelChange: vi.fn(),
    activeInferenceMode: "default",
    inferenceModeOptions,
    onInferenceModeChange: vi.fn(),
    sourceMode: "project",
    sourceOptions,
    onSourceModeChange: vi.fn(),
    projectId: "1",
    projectOptions,
    onProjectChange: vi.fn(),
    onVoiceTurn: vi.fn(),
    voiceTurnLabel: "Start voice input",
    ...overrides,
  };
  return { ...render(<Composer {...props} />), props };
}

function focusAndType(value: string) {
  act(() => screen.getByTestId("composer-textarea").focus());
  const activeTextarea = screen.getByTestId("composer-textarea");
  fireEvent.change(activeTextarea, { target: { value } });
  return activeTextarea;
}

describe("Guardian mobile composer inline commands", () => {
  afterEach(() => cleanup());

  it("renders the compact mobile pill with the route disclosure and without context summary", () => {
    renderComposer();

    const textarea = screen.getByTestId("composer-textarea");
    const compactRow = screen.getByTestId("composer-control-row");
    expect(
      textarea.closest("[data-composer-root]")
    ).toHaveAttribute("data-mobile-compact", "true");
    expect(textarea.parentElement).toBe(screen.getByTestId("composer-textarea-surface"));
    expect(compactRow.closest("[data-composer-root]")).toBe(
      textarea.closest("[data-composer-root]")
    );
    expect(
      screen.getByRole("button", { name: "Open composer actions" })
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeInTheDocument();

    // Send remains the final control and uses the canonical right-action inset token.
    const sendSlot = screen.getByTestId("composer-send-slot");
    expect(sendSlot).toHaveClass("mr-[var(--composer-text-pad-x,14px)]");
    expect(sendSlot.className).not.toMatch(/\bpr-\[/);
    const sendButton = screen.getByRole("button", { name: "Send" });
    expect(sendButton.className).not.toMatch(/\b-mr-\[/);
    expect(sendButton.className).not.toMatch(/\btranslate[Xx]\b/);

    // Mobile control row does not use the desktop send-edge-inset class.
    expect(compactRow.className).not.toContain(CHAT_COMPOSER_SEND_EDGE_INSET_CLASS);

    // The compact mobile conversation surface discloses the active route so a
    // phone user can see and switch provider and model.
    const routeRow = screen.getByTestId("composer-mobile-route-row");
    expect(routeRow).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Select provider" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Select model" })
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Select inference mode" })
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Select retrieval source" })
    ).toBeNull();
    // Provider/model summary chip is NOT present on mobile
    expect(
      screen.queryByTestId("composer-mobile-context-summary")
    ).toBeNull();
  });

  it("preserves the existing visible selector row on desktop", () => {
    renderComposer({ compactMobile: false });

    expect(
      screen.getByTestId("composer-textarea").closest("[data-composer-root]")
    ).toHaveAttribute("data-mobile-compact", "false");
    expect(
      screen.getByRole("button", { name: "Select provider" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Select model" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Select inference mode" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Select retrieval source" })
    ).toBeInTheDocument();
  });

  it("keeps attachment, voice, and send actions directly reachable", async () => {
    const onVoiceTurn = vi.fn();
    renderComposer({ onVoiceTurn });

    fireEvent.click(
      screen.getByRole("button", { name: "Open composer actions" })
    );
    expect(await screen.findByText("Attach file")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Start voice input"));
    expect(onVoiceTurn).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Send" })).toBeInTheDocument();
  });

  it.each([false, true])("opens canonical commands on bare slash, compact=%s", (compactMobile) => {
    renderComposer({ compactMobile });
    focusAndType("/");

    expect(
      screen.getByRole("listbox", { name: "Composer commands" })
    ).toBeInTheDocument();
    for (const command of [
      "/project",
      "/provider",
      "/model",
      "/mode",
      "/retrieval",
    ]) {
      expect(
        screen.getByText(command, { selector: "span" }).closest('[role="option"]'),
      ).toBeInTheDocument();
    }
    expect(screen.getByRole("option", { name: /\/future/ })).toBeDisabled();
    expect(screen.getAllByText("/project", { selector: "span" })).toHaveLength(1);

    fireEvent.change(screen.getByTestId("composer-textarea"), {
      target: { value: "/project " },
    });
    expect(
      screen.getByRole("listbox", { name: "Project values" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("option", { name: /Project Knowledge Base/ })
    ).toBeInTheDocument();
  });

  it.each([false, true])("previews backend intent scaffolds in compact layout %s", (compactMobile) => {
    const { props } = renderComposer({ compactMobile });
    const textarea = focusAndType("/obs");
    const listbox = screen.getByRole("listbox", { name: "Composer commands" });
    expect(textarea).toHaveAttribute("aria-controls", listbox.id);
    const obsidian = screen.getByRole("option", { name: /\/obsidian/ });
    expect(textarea).toHaveAttribute("aria-activedescendant", obsidian.id);
    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(textarea).toHaveValue("/obsidian");
    expect(props.onSend).not.toHaveBeenCalled();

    focusAndType("/new_");
    fireEvent.mouseDown(screen.getByRole("option", { name: /\/new_draft/ }));
    fireEvent.click(screen.getByRole("option", { name: /\/new_draft/ }));
    expect(textarea).toHaveValue("/new_draft ");
    expect(props.onSend).not.toHaveBeenCalled();
  });

  it("uses project controls for recognized options and keeps free-form project intents", async () => {
    const { props } = renderComposer({ compactMobile: false });
    let textarea = focusAndType("/repo General");
    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(props.onProjectChange).toHaveBeenCalledWith("1");
    expect(props.onSend).not.toHaveBeenCalled();

    textarea = focusAndType("/repo plan this project");
    expect(screen.queryByRole("listbox")).toBeNull();
    fireEvent.keyDown(textarea, { key: "Enter" });
    await waitFor(() => expect(props.onSend).toHaveBeenCalledWith(
      "/repo plan this project",
      expect.objectContaining({ slashIntent: expect.objectContaining({ commandId: "project" }) })
    ));
  });

  it("keeps chat usable when the manifest is unavailable", async () => {
    const { props } = renderComposer({ slashCommandLibrary: { status: "unavailable" } });
    const textarea = focusAndType("/");
    expect(screen.getByText(/Slash commands are unavailable/)).toBeInTheDocument();
    expect(screen.queryByRole("listbox")).toBeNull();
    focusAndType("ordinary message");
    fireEvent.keyDown(textarea, { key: "Enter" });
    await waitFor(() => expect(props.onSend).toHaveBeenCalledWith(
      "ordinary message", expect.not.objectContaining({ slashIntent: expect.anything() })
    ));
  });

  it("executes a command through the existing callback without submitting a message", async () => {
    const onProjectChange = vi.fn();
    const onSend = vi.fn();
    renderComposer({ onProjectChange, onSend });
    const textarea = focusAndType("/project Project Knowledge Base");

    fireEvent.keyDown(textarea, { key: "Enter" });

    expect(onProjectChange).toHaveBeenCalledWith("2");
    expect(onSend).not.toHaveBeenCalled();
    await waitFor(() => {
      expect(textarea).toHaveValue("");
      expect(textarea).toHaveFocus();
      expect(screen.getByRole("status")).toHaveTextContent(
        "Project set to Project Knowledge Base"
      );
    });
  });

  it.each([
    ["/provider local", "onProviderChange", "local"],
    ["/model qwen3.5:9b", "onModelChange", "qwen3.5:9b"],
    ["/mode auto", "onInferenceModeChange", "default"],
    ["/retrieval personal knowledge", "onSourceModeChange", "personal_knowledge"],
  ] as const)(
    "maps %s to its canonical callback",
    (draft, callbackName, expectedValue) => {
      const callback = vi.fn();
      const { props } = renderComposer({ [callbackName]: callback });
      const textarea = focusAndType(draft);

      fireEvent.keyDown(textarea, { key: "Enter" });

      expect(callback).toHaveBeenCalledWith(expectedValue);
      expect(props.onSend).not.toHaveBeenCalled();
    }
  );

  it("supports keyboard navigation and Escape without losing the draft", () => {
    renderComposer();
    const textarea = focusAndType("/");

    fireEvent.keyDown(textarea, { key: "ArrowDown" });
    expect(
      screen.getByText("/provider", { selector: "span" }).closest('[role="option"]'),
    ).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(textarea).toHaveValue("/provider ");

    fireEvent.keyDown(textarea, { key: "Escape" });
    expect(screen.queryByTestId("composer-command-palette")).toBeNull();
    expect(textarea).toHaveValue("/provider ");
    expect(textarea).toHaveFocus();
  });

  it.each(["/unknown keep me", "//model local", "Explain /model routing"])(
    "submits ordinary authored text for %s",
    async (draft) => {
      const onSend = vi.fn().mockResolvedValue(undefined);
      renderComposer({ onSend });
      const activeTextarea = focusAndType(draft);

      fireEvent.keyDown(activeTextarea, { key: "Enter" });

      await waitFor(() => expect(onSend).toHaveBeenCalledWith(
        draft,
        expect.any(Object)
      ));
    }
  );

  it("does not execute disabled or ambiguous values", () => {
    const onProviderChange = vi.fn();
    const onModelChange = vi.fn();
    const view = renderComposer({ onProviderChange, onModelChange });
    let textarea = focusAndType("/provider cloud");

    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(onProviderChange).not.toHaveBeenCalled();
    expect(textarea).toHaveValue("/provider cloud");
    expect(screen.getByRole("option", { name: /Cloud providers are disabled/ }))
      .toHaveAttribute("aria-disabled", "true");

    view.rerender(
      <Composer
        {...view.props}
        onModelChange={onModelChange}
        draftValue=""
      />
    );
    textarea = focusAndType("/model qwen");
    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(onModelChange).not.toHaveBeenCalled();
    expect(textarea).toHaveValue("/model qwen");
  });

  it("shows command palette on mobile and closes with Escape without losing draft", () => {
    renderComposer();
    const textarea = focusAndType("/");

    expect(screen.getByTestId("composer-command-palette")).toBeInTheDocument();

    fireEvent.keyDown(textarea, { key: "Escape" });
    expect(screen.queryByTestId("composer-command-palette")).toBeNull();
    expect(textarea).toHaveValue("/");
    expect(textarea).toHaveFocus();

    // Exactly one composer surface
    const roots = document.querySelectorAll("[data-composer-root]");
    expect(roots.length).toBe(1);
  });
});
