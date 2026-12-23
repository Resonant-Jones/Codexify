import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  CHAT_COMPOSER_CONTROLS_BOTTOM_GAP_CLASS,
  CHAT_COMPOSER_SEND_EDGE_INSET_CLASS,
  CHAT_COMPOSER_SEND_SLOT_BALANCE_CLASS,
} from "@/features/chat/chatLane";
import { Composer } from "@/features/chat/components/Composer";
import composerSource from "@/features/chat/components/Composer.tsx?raw";
import type { SlashCommandLibrary } from "@/features/chat/useSlashCommandLibrary";
import api from "@/lib/api";

vi.mock("@/lib/api", () => ({
  default: {
    post: vi.fn(),
  },
}));

const obsidianLibrary: SlashCommandLibrary = {
  status: "ready",
  manifest: {
    schemaVersion: 1,
    manifestRevision: "obsidian-fixture",
    commands: [{
      id: "obsidian",
      token: "/obsidian",
      scaffold: "/obsidian",
      label: "Obsidian",
      description: "Use Obsidian context",
      aliases: ["obs"],
      keywords: [],
      interactionModes: ["chat_intent"],
      effects: { intentKind: "integration", retrievalHint: "none" },
      availability: "unknown",
      availabilityReason: "eligibility_not_evaluated",
    }],
  },
};

describe("Composer draft sync", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
    window.localStorage.clear();
  });

  it("bounds the desktop slash-command list and contains its scrolling", () => {
    const library: SlashCommandLibrary = {
      status: "ready",
      manifest: {
        schemaVersion: 1,
        manifestRevision: "overflow-fixture",
        commands: Array.from({ length: 25 }, (_, index) => ({
          id: `command_${index}`,
          token: `/command_${index}`,
          scaffold: `/command_${index}`,
          label: `Command ${index}`,
          description: "Scrollable command",
          aliases: [],
          keywords: [],
          interactionModes: ["chat_intent"],
          effects: { intentKind: "help", retrievalHint: "none" },
          availability: "unknown",
          availabilityReason: "eligibility_not_evaluated",
        })),
      },
    };

    render(<Composer onSend={vi.fn()} draftScopeKey="overflow" slashCommandLibrary={library} />);
    const textarea = screen.getByTestId("composer-textarea");
    fireEvent.focus(textarea);
    fireEvent.change(textarea, { target: { value: "/" } });

    const palette = screen.getByTestId("composer-command-palette");
    const list = screen.getByRole("listbox", { name: "Composer commands" });
    expect(palette.className).toContain("overflow-hidden");
    expect(list.className).toContain("overflow-y-auto");
    expect(list.className).toContain("overscroll-contain");
    expect(list.style.maxHeight).toContain("--guardian-composer-command-palette-max-height,");
    expect(list.style.maxHeight).toContain("50dvh");
    expect(screen.getAllByRole("option")).toHaveLength(25);
  });

  it.each([true, false])("renders one labelled Solar effort control, compact=%s", (compactMobile) => {
    const onChange = vi.fn();
    const props = { onSend: vi.fn(), draftScopeKey: "tab", modelOptions: [{ value: "fixture", label: "Fixture" }],
      thinkingEffortLevels: ["low", "high", "max"], compactMobile, onThinkingEffortChange: onChange };
    const view = render(<Composer {...props} activeInferenceMode="think" />);
    fireEvent.click(screen.getByRole("button", { name: "Thinking effort: Provider default" }));
    const control = screen.getByRole("slider", { name: "Thinking effort" });
    expect(control).toHaveAttribute("aria-valuetext", "Provider default");
    expect(control).toHaveAttribute("max", "2");
    fireEvent.keyDown(control, { key: "Home" });
    expect(onChange).toHaveBeenCalledWith("low");
    view.rerender(<Composer {...props} activeInferenceMode="no_think" />);
    expect(screen.queryByRole("slider", { name: "Thinking effort" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Thinking effort:/ })).toBeNull();
  });

  it("offers the native OpenAI levels supplied by the catalog", () => {
    const onChange = vi.fn();
    render(<Composer onSend={vi.fn()} draftScopeKey="openai" activeInferenceMode="think"
      modelOptions={[{ value: "gpt-6-sol", label: "GPT-6 Sol" }]}
      thinkingEffortLevels={["low", "medium", "high", "xhigh", "max"]}
      onThinkingEffortChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: "Thinking effort: Provider default" }));
    const slider = screen.getByRole("slider", { name: "Thinking effort" });
    const panel = screen.getByRole("dialog", { name: "Thinking effort" });
    expect(slider).toHaveAttribute("min", "0");
    expect(slider).toHaveAttribute("max", "4");
    expect(panel.textContent).toContain("Extra high");
    fireEvent.change(slider, { target: { value: "3" } });
    expect(onChange).toHaveBeenCalledWith("xhigh");
  });

  it("renders without crashing when no project context is provided", () => {
    expect(() =>
      render(<Composer onSend={vi.fn()} draftScopeKey="tab-1" draftValue="" />)
    ).not.toThrow();
  });

  it("keeps typing local and commits draft only after debounce", async () => {
    vi.useFakeTimers();
    const onDraftValueChange = vi.fn();

    render(
      <Composer
        onSend={vi.fn()}
        draftScopeKey="tab-1"
        draftValue=""
        onDraftValueChange={onDraftValueChange}
      />
    );

    const textarea = screen.getByPlaceholderText("Write a message…");
    fireEvent.change(textarea, { target: { value: "h" } });
    fireEvent.change(textarea, { target: { value: "he" } });
    fireEvent.change(textarea, { target: { value: "hel" } });

    expect(onDraftValueChange).not.toHaveBeenCalled();
    vi.advanceTimersByTime(349);
    expect(onDraftValueChange).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(onDraftValueChange).toHaveBeenCalledTimes(1);
    expect(onDraftValueChange).toHaveBeenLastCalledWith("hel");
  });

  it("focuses the textarea when prefill is applied", async () => {
    vi.useFakeTimers();

    render(
      <Composer
        onSend={vi.fn()}
        draftScopeKey="tab-1"
        draftValue=""
        prefill="seed focus"
      />
    );

    const textarea = screen.getByPlaceholderText("Write a message…");
    expect(textarea).not.toHaveFocus();

    vi.runOnlyPendingTimers();

    await waitFor(() => {
      expect(textarea).toHaveFocus();
    });
  });

  it("flushes draft immediately on blur", () => {
    vi.useFakeTimers();
    const onDraftValueChange = vi.fn();

    render(
      <Composer
        onSend={vi.fn()}
        draftScopeKey="tab-1"
        draftValue=""
        onDraftValueChange={onDraftValueChange}
      />
    );

    const textarea = screen.getByPlaceholderText("Write a message…");
    fireEvent.change(textarea, { target: { value: "draft text" } });
    vi.advanceTimersByTime(100);
    expect(onDraftValueChange).not.toHaveBeenCalled();

    fireEvent.blur(textarea);
    expect(onDraftValueChange).toHaveBeenCalledTimes(1);
    expect(onDraftValueChange).toHaveBeenLastCalledWith("draft text");

    vi.advanceTimersByTime(1000);
    expect(onDraftValueChange).toHaveBeenCalledTimes(1);
  });

  it("flushes draft on send boundaries", async () => {
    vi.useFakeTimers();
    const onDraftValueChange = vi.fn();
    const onSend = vi.fn().mockResolvedValue(undefined);

    render(
      <Composer
        onSend={onSend}
        draftScopeKey="tab-1"
        draftValue=""
        onDraftValueChange={onDraftValueChange}
      />
    );

    const textarea = screen.getByPlaceholderText("Write a message…");
    fireEvent.change(textarea, { target: { value: "hello world" } });
    fireEvent.keyDown(textarea, { key: "Enter" });

    await waitFor(() => {
      expect(onSend).toHaveBeenCalledTimes(1);
    });
    expect(onDraftValueChange).toHaveBeenNthCalledWith(1, "hello world");
    expect(onDraftValueChange).toHaveBeenLastCalledWith("");
  });

  it("turns /obsidian into a turn-scoped Obsidian context request", async () => {
    const onSend = vi.fn().mockResolvedValue(undefined);

    render(
      <Composer
        slashCommandLibrary={obsidianLibrary}
        onSend={onSend}
        draftScopeKey="tab-1"
        draftValue=""
      />
    );

    const textarea = screen.getByTestId("composer-textarea");
    fireEvent.change(textarea, {
      target: { value: "/obsidian wiki notes" },
    });

    expect(screen.getByTestId("composer-obsidian-action")).toHaveTextContent(
      "Obsidian"
    );

    fireEvent.keyDown(textarea, { key: "Enter" });

    await waitFor(() => {
      expect(onSend).toHaveBeenCalledTimes(1);
    });
    expect(onSend).toHaveBeenCalledWith(
      "wiki notes",
      expect.objectContaining({
        slashIntent: expect.objectContaining({
          commandId: "obsidian",
          queryText: "wiki notes",
          retrievalHint: "none",
          contextDirectives: [
            {
              kind: "connector_context",
              connectorId: "obsidian",
              invocation: "turn_scoped",
              queryText: "wiki notes",
            },
          ],
        }),
      })
    );
  });

  it("parses /obs alias through the shared slash-command contract", async () => {
    const onSend = vi.fn().mockResolvedValue(undefined);

    render(
      <Composer
        slashCommandLibrary={obsidianLibrary}
        onSend={onSend}
        draftScopeKey="tab-1"
        draftValue=""
      />
    );

    const textarea = screen.getByTestId("composer-textarea");
    fireEvent.change(textarea, {
      target: { value: "/obs wiki notes" },
    });

    expect(screen.getByTestId("composer-obsidian-action")).toHaveTextContent(
      "Obsidian"
    );

    fireEvent.keyDown(textarea, { key: "Enter" });

    await waitFor(() => {
      expect(onSend).toHaveBeenCalledTimes(1);
    });
    expect(onSend).toHaveBeenCalledWith(
      "wiki notes",
      expect.objectContaining({
        slashIntent: expect.objectContaining({
          commandId: "obsidian",
          queryText: "wiki notes",
          retrievalHint: "none",
          contextDirectives: [
            {
              kind: "connector_context",
              connectorId: "obsidian",
              invocation: "turn_scoped",
              queryText: "wiki notes",
            },
          ],
        }),
      })
    );
  });

  it("keeps the textarea on the content plane and gives the control row its own padding contract", () => {
    render(<Composer onSend={vi.fn()} draftScopeKey="tab-1" draftValue="" />);

    const contentPlane = screen.getByTestId("composer-content-plane");
    const controlsRow = screen.getByTestId("composer-control-row");
    expect(CHAT_COMPOSER_SEND_EDGE_INSET_CLASS).toBe("pr-[48px]");
    expect(CHAT_COMPOSER_SEND_SLOT_BALANCE_CLASS).toBe(
      "md:mr-6 lg:mr-8 xl:mr-10"
    );
    expect(contentPlane).toHaveClass("justify-end", "gap-2");
    expect(controlsRow.className).toContain(CHAT_COMPOSER_SEND_EDGE_INSET_CLASS);
    expect(controlsRow.className).toContain(CHAT_COMPOSER_CONTROLS_BOTTOM_GAP_CLASS);
    expect(controlsRow).toHaveClass("px-[var(--composer-text-pad-x,14px)]");
    expect(contentPlane).toHaveClass("px-[var(--composer-pad-x,12px)]");
    expect(controlsRow.parentElement).toBe(contentPlane);
    expect(controlsRow).not.toHaveClass("mt-auto");
    expect(controlsRow).not.toHaveClass("justify-between");
    expect(controlsRow.className).not.toMatch(/\bpl-\[/);
    expect(controlsRow.className).not.toContain("pb-[6px]");

    const controlsStrip = screen.getByTestId("composer-controls-strip");
    expect(controlsStrip).toHaveClass("min-w-0", "flex-1", "overflow-x-auto");
    expect(controlsStrip.className).not.toMatch(/\bpr-/);

    const sendSlot = screen.getByTestId("composer-send-slot");
    expect(sendSlot).toHaveClass(
      "flex",
      "shrink-0",
      "items-center",
      "justify-center",
      "md:mr-6",
      "lg:mr-8",
      "xl:mr-10"
    );
    expect(sendSlot.className).not.toMatch(/\bpr-/);
    expect(sendSlot.previousElementSibling).toBe(controlsStrip);

    const sendButton = screen.getByRole("button", { name: "Send" });
    expect(sendButton.parentElement).toBe(sendSlot);
    expect(sendButton).toHaveClass(
      "h-8",
      "w-8",
      "min-w-0",
      "rounded-full",
      "p-0"
    );
    expect(sendButton.className).not.toMatch(/\brounded-md\b/);
    expect(sendButton.getAttribute("style") ?? "").not.toMatch(
      /\b(?:width|min-width|height|min-height|padding)\s*:/
    );

    const textarea = screen.getByPlaceholderText("Write a message…");
    expect(composerSource).toContain("CHAT_COMPOSER_SEND_EDGE_INSET_CLASS");
    expect(composerSource).toContain("justify-end");
    const textareaSurface = screen.getByTestId("composer-textarea-surface");
    expect(textarea.parentElement).toBe(textareaSurface);
    expect(textareaSurface.parentElement).toBe(contentPlane);
    expect(composerSource).not.toContain("justify-between");
    expect(composerSource).not.toContain("mt-auto");
    expect(composerSource).not.toContain('pl-[8px]');
    expect(composerSource).not.toContain('pr-[24px]');
  });

  it("stages attachments locally and uploads them only after send", async () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    const ensureThreadIdForAttachments = vi.fn().mockResolvedValue(123);
    vi.mocked(api.post).mockResolvedValue({
      data: {
        id: "doc-1",
        src_url: "/media/documents/notes.txt",
        filename: "notes.txt",
      },
    } as any);

    const { container } = render(
      <Composer
        onSend={onSend}
        ensureThreadIdForAttachments={ensureThreadIdForAttachments}
        draftScopeKey="tab-1"
        draftValue=""
      />
    );

    const textarea = screen.getByPlaceholderText("Write a message…");
    fireEvent.change(textarea, { target: { value: "hello attachments" } });

    const fileInput = container.querySelector(
      'input[type="file"]'
    ) as HTMLInputElement;
    const file = new File(["hello world"], "notes.txt", {
      type: "text/plain",
    });

    fireEvent.change(fileInput, { target: { files: [file] } });

    expect(ensureThreadIdForAttachments).not.toHaveBeenCalled();
    expect(api.post).not.toHaveBeenCalled();

    fireEvent.keyDown(textarea, { key: "Enter" });

    await waitFor(() => {
      expect(onSend).toHaveBeenCalledTimes(1);
    });

    expect(ensureThreadIdForAttachments).toHaveBeenCalledWith(
      "hello attachments"
    );
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(api.post).toHaveBeenCalledWith(
      "/api/media/upload/document",
      expect.any(FormData)
    );
    expect(onSend.mock.calls[0][0]).toContain("cfy-media:document:doc-1");
    expect(onSend.mock.calls[0][0]).toContain("cfy-media-name:notes.txt");
    expect(onSend.mock.calls[0][0]).toContain("hello attachments");
    expect(onSend.mock.calls[0][1]).toEqual({ threadIdOverride: 123 });
  });

  it("omits invalid project_id values when uploading attachments", async () => {
    window.localStorage.setItem("cfy.projectId", "0");
    const onSend = vi.fn().mockResolvedValue(undefined);
    vi.mocked(api.post).mockResolvedValue({
      data: {
        id: "doc-2",
        src_url: "/media/documents/notes.txt",
        filename: "notes.txt",
      },
    } as any);

    const { container } = render(
      <Composer
        onSend={onSend}
        threadId={123}
        draftScopeKey="tab-1"
        draftValue=""
      />
    );

    const textarea = screen.getByPlaceholderText("Write a message…");
    fireEvent.change(textarea, { target: { value: "hello attachments" } });

    const fileInput = container.querySelector(
      'input[type="file"]'
    ) as HTMLInputElement;
    const file = new File(["hello world"], "notes.txt", {
      type: "text/plain",
    });

    fireEvent.change(fileInput, { target: { files: [file] } });
    fireEvent.keyDown(textarea, { key: "Enter" });

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledTimes(1);
    });

    const form = vi.mocked(api.post).mock.calls[0][1] as FormData;
    expect(form.get("project_id")).toBeNull();
    expect(form.get("thread_id")).toBe("123");
  });

  it("uses explicit project context before stale storage when uploading attachments", async () => {
    window.localStorage.setItem("cfy.generalProjectId", "1");
    const onSend = vi.fn().mockResolvedValue(undefined);
    vi.mocked(api.post).mockResolvedValue({
      data: {
        id: "doc-3",
        src_url: "/media/documents/notes.txt",
        filename: "notes.txt",
      },
    } as any);

    const { container } = render(
      <Composer
        onSend={onSend}
        threadId={123}
        projectId={42}
        draftScopeKey="tab-1"
        draftValue=""
      />
    );

    const textarea = screen.getByPlaceholderText("Write a message…");
    fireEvent.change(textarea, { target: { value: "hello attachments" } });

    const fileInput = container.querySelector(
      'input[type="file"]'
    ) as HTMLInputElement;
    fireEvent.change(fileInput, {
      target: {
        files: [new File(["hello world"], "notes.txt", { type: "text/plain" })],
      },
    });
    fireEvent.keyDown(textarea, { key: "Enter" });

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledTimes(1);
    });

    const form = vi.mocked(api.post).mock.calls[0][1] as FormData;
    expect(form.get("project_id")).toBe("42");
    expect(form.get("thread_id")).toBe("123");
  });

  it("sanitizes raw backend upload errors before showing a toast", async () => {
    const dispatchSpy = vi.spyOn(window, "dispatchEvent");
    const onSend = vi.fn().mockResolvedValue(undefined);
    vi.mocked(api.post).mockRejectedValue({
      response: {
        data: {
          detail:
            "psycopg.errors.ForeignKeyViolation: insert into media_assets (project_id) values (0)",
        },
      },
    });

    const { container } = render(
      <Composer
        onSend={onSend}
        threadId={123}
        draftScopeKey="tab-1"
        draftValue=""
      />
    );

    const textarea = screen.getByPlaceholderText("Write a message…");
    fireEvent.change(textarea, { target: { value: "hello attachments" } });

    const fileInput = container.querySelector(
      'input[type="file"]'
    ) as HTMLInputElement;
    const file = new File(["hello world"], "notes.txt", {
      type: "text/plain",
    });

    fireEvent.change(fileInput, { target: { files: [file] } });
    fireEvent.keyDown(textarea, { key: "Enter" });

    await waitFor(() => {
      expect(dispatchSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          type: "cfy:toast",
          detail: expect.objectContaining({
            message: "Upload failed. Please try again.",
          }),
        })
      );
    });
  });

  it("flushes previous tab draft and loads next tab initial draft on scope switch", () => {
    vi.useFakeTimers();
    const onDraftValueChange = vi.fn();

    const { rerender } = render(
      <Composer
        onSend={vi.fn()}
        draftScopeKey="tab-1"
        draftValue="seed-a"
        onDraftValueChange={onDraftValueChange}
      />
    );

    const textarea = screen.getByPlaceholderText(
      "Write a message…"
    ) as HTMLTextAreaElement;
    expect(textarea.value).toBe("seed-a");

    fireEvent.change(textarea, { target: { value: "edited-a" } });
    vi.advanceTimersByTime(100);
    expect(onDraftValueChange).not.toHaveBeenCalled();

    rerender(
      <Composer
        onSend={vi.fn()}
        draftScopeKey="tab-2"
        draftValue="seed-b"
        onDraftValueChange={onDraftValueChange}
      />
    );

    expect(onDraftValueChange).toHaveBeenCalledWith("edited-a");
    expect(
      (screen.getByPlaceholderText("Write a message…") as HTMLTextAreaElement)
        .value
    ).toBe("seed-b");
  });

  it("keeps the draft workspace interactive during an in-flight turn but blocks send", () => {
    const onSend = vi.fn();
    const dispatchSpy = vi.spyOn(window, "dispatchEvent");

    const { container } = render(
      <Composer
        onSend={onSend}
        draftScopeKey="tab-1"
        draftValue=""
        isTurnInFlight
        activeProviderId="local"
        providerOptions={[{ value: "local", label: "Local" }]}
        activeModelId="model-a"
        modelOptions={[{ value: "model-a", label: "Model A" }]}
        activeInferenceMode="think"
        inferenceModeOptions={[
          { value: "default", label: "Auto" },
          { value: "think", label: "Think" },
        ]}
      />
    );

    const textarea = screen.getByPlaceholderText(
      "Write a message…"
    ) as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: "next thought" } });
    expect(textarea.value).toBe("next thought");

    expect(
      screen.getByRole("button", { name: "Select provider" })
    ).not.toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Select model" })
    ).not.toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Select inference mode" })
    ).not.toBeDisabled();

    const fileInput = container.querySelector(
      'input[type="file"]'
    ) as HTMLInputElement;
    const file = new File(["hello world"], "notes.txt", {
      type: "text/plain",
    });
    fireEvent.change(fileInput, { target: { files: [file] } });
    expect(screen.getByLabelText("Remove attachment")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(onSend).not.toHaveBeenCalled();
    expect(dispatchSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "cfy:toast",
      })
    );
  });

  it("keeps voice-turn submission unavailable while a turn is in flight", () => {
    const onVoiceTurn = vi.fn();

    render(
      <Composer
        onSend={vi.fn()}
        draftScopeKey="tab-1"
        draftValue=""
        isTurnInFlight
        onVoiceTurn={onVoiceTurn}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: "Open composer actions" }));

    const voiceTurnButton = screen
      .getByText("Upload voice turn")
      .closest("button") as HTMLButtonElement;
    expect(voiceTurnButton).toBeDisabled();

    fireEvent.click(voiceTurnButton);
    expect(onVoiceTurn).not.toHaveBeenCalled();
  });

  it("pins controls row using the shared bottom-gap contract", () => {
    render(
      <Composer
        onSend={vi.fn()}
        draftScopeKey="tab-1"
        draftValue=""
      />
    );

    const controlsRow = screen.getByTestId("composer-control-row");
    expect(controlsRow.className).not.toContain("mt-auto");
    expect(controlsRow.className).toContain(
      CHAT_COMPOSER_CONTROLS_BOTTOM_GAP_CLASS
    );
    expect(controlsRow.className).not.toContain("pb-[6px]");
  });
});
