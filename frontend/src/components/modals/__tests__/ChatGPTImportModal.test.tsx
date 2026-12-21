import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const coordinator = vi.hoisted(() => {
  const idle = {
    phase: "idle" as const,
    job: null,
    error: null,
    technicalDetail: null,
    selectedFileCount: 0,
    selectedByteCount: 0,
  };
  return {
    state: { current: idle as any },
    start: vi.fn(),
    clear: vi.fn(),
    get: vi.fn(() => idle as any),
    subscribe: vi.fn(() => () => {}),
  };
});

const apiMocks = vi.hoisted(() => ({
  post: vi.fn(),
  preflight: vi.fn(),
  listSources: vi.fn(),
  createSource: vi.fn(),
}));

vi.mock("@/features/imports/accountImportCoordinator", () => ({
  clearAccountImportCoordinatorResult: coordinator.clear,
  getAccountImportCoordinatorSnapshot: () => coordinator.state.current,
  startOpenAIAccountImport: coordinator.start,
  subscribeAccountImportCoordinator: coordinator.subscribe,
  hasArchivedAccountImport: () => false,
  restoreArchivedAccountImport: vi.fn().mockResolvedValue(false),
}));

// Use `importOriginal` so the real module exports are preserved. The modal
// imports `isAccountImportSourceSystem` (and other helpers) from
// `@/lib/api`; a partial mock that omits them prevents the component from
// resolving the canonical source validator at submit time.
vi.mock(import("@/lib/api"), async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    default: { post: apiMocks.post },
    listOpenAIImportSources: apiMocks.listSources,
    createOpenAIImportSource: apiMocks.createSource,
    normalizeChatGptImportStats: (payload: unknown) => payload,
    normalizeImportRuntimeError: () => ({ message: "Import failed" }),
    preflightBackendAvailability: apiMocks.preflight,
  };
});

import {
  ChatGPTImportModal,
  enumerateOpenAIExportDrop,
} from "@/components/modals/ChatGPTImportModal";

import { __resetAuthStateForTests, __setAuthStateForTests, getAuthState } from "@/lib/authState";
import { initRuntimeConfig } from "@/lib/runtimeConfig";
import { ACCOUNT_AUTH_FAILURE_CODES, ACCOUNT_AUTH_FAILURE_HEADER } from "@/contracts/runtimeTokens";

const queuedJob = {
  job_id: "job-12345678",
  source_system: "openai",
  status: "queued",
  total_file_count: 2,
  total_byte_count: 5,
  uploaded_file_count: 2,
  uploaded_byte_count: 5,
  imported_thread_count: 0,
  imported_message_count: 0,
  imported_media_count: 0,
  duplicate_count: 0,
  skipped_count: 0,
  warning_count: 0,
  failure_count: 0,
  warning_details: [],
  error_details: [],
};

type TestEntry = {
  isFile: boolean;
  isDirectory: boolean;
  fullPath: string;
  file?: (success: (file: File) => void) => void;
  createReader?: () => {
    readEntries: (success: (entries: TestEntry[]) => void) => void;
  };
};

function fileEntry(path: string, file: File): TestEntry {
  return {
    isFile: true,
    isDirectory: false,
    fullPath: path,
    file: (success) => success(file),
  };
}

function directoryEntry(path: string, pages: TestEntry[][]): TestEntry {
  return {
    isFile: false,
    isDirectory: true,
    fullPath: path,
    createReader: () => {
      let index = 0;
      return {
        readEntries: (success) => success(pages[index++] || []),
      };
    },
  };
}

async function selectSavedOpenAISource() {
  await screen.findByRole("option", { name: "Saved Pro" });
  await userEvent.setup().selectOptions(
    screen.getByLabelText("Saved OpenAI import source"),
    "saved-pro-id"
  );
}

function idleSnapshot() {
  return {
    phase: "idle",
    job: null,
    error: null,
    technicalDetail: null,
    selectedFileCount: 0,
    selectedByteCount: 0,
  };
}

describe("ChatGPTImportModal account export intake", () => {
  beforeEach(() => {
    coordinator.state.current = idleSnapshot();
    coordinator.start.mockReset().mockResolvedValue(queuedJob);
    coordinator.clear.mockReset();
    coordinator.subscribe.mockImplementation(() => () => {});
    apiMocks.preflight.mockReset().mockResolvedValue({ ok: true });
    apiMocks.post.mockReset();
    apiMocks.listSources.mockReset().mockResolvedValue([
      { id: "saved-business-id", label: "Saved Business" },
      { id: "saved-pro-id", label: "Saved Pro" },
    ]);
    apiMocks.createSource.mockReset();
  });

  describe("remote WebUI sign-in recovery", () => {
    beforeEach(async () => {
      vi.stubEnv("GUARDIAN_AUTH_MODE", "remote");
      await initRuntimeConfig({ force: true });
      __resetAuthStateForTests();
    });

    afterEach(async () => {
      vi.unstubAllEnvs();
      await initRuntimeConfig({ force: true });
      __resetAuthStateForTests();
    });

    const signIn = () => screen.getByRole("link", { name: "Sign in to Codexify" });

    it("waits for auth, then offers a keyboard reachable sign-in without requesting sources", async () => {
      const user = userEvent.setup();
      const { container } = render(<ChatGPTImportModal open onOpenChange={vi.fn()} />);
      expect(screen.getByText("Checking your session…")).toBeVisible();
      expect(screen.queryByRole("link", { name: "Sign in to Codexify" })).not.toBeInTheDocument();
      expect(apiMocks.listSources).not.toHaveBeenCalled();

      act(() => __setAuthStateForTests({ ready: true, status: "unauthenticated" }));
      expect(signIn()).toHaveAttribute("href", "/login");
      await user.tab();
      expect(signIn()).toHaveFocus();
      expect(screen.getByRole("heading", { name: "Sign in to continue" })).toBeVisible();
      expect(screen.getByText("Sign in to load your saved sources and import conversation history into your account.")).toBeVisible();
      expect(screen.queryByRole("button", { name: "Refresh sources" })).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Choose Folder" })).toBeDisabled();
      await user.click(screen.getByRole("radio", { name: /Anthropic/ }));
      expect(screen.getByRole("button", { name: "Choose Folder" })).toBeDisabled();
      fireEvent.drop(container.querySelector('section[aria-labelledby]')!, {
        dataTransfer: { items: [], files: [new File(["{}"], "synthetic.zip")] },
      });
      expect(coordinator.start).not.toHaveBeenCalled();
      expect(apiMocks.listSources).not.toHaveBeenCalled();
    });

    it("treats a valid empty list as a successful first-time import state", async () => {
      act(() => __setAuthStateForTests({ ready: true, status: "authenticated", token: "fixture-session" }));
      let resolveSources!: (sources: []) => void;
      const sources = new Promise<[]>((resolve) => {
        resolveSources = resolve;
      });
      apiMocks.listSources.mockReturnValue(sources);
      const user = userEvent.setup();
      render(<ChatGPTImportModal open onOpenChange={vi.fn()} />);
      const sourceName = await screen.findByRole("textbox", { name: "New source name" });
      expect(sourceName).toBeDisabled();
      await act(async () => resolveSources([]));
      await waitFor(() => expect(sourceName).toBeEnabled());
      await user.type(sourceName, "Synthetic");
      expect(sourceName).toHaveValue("Synthetic");
      expect(screen.getByRole("button", { name: "Save source" })).toBeEnabled();
      expect(screen.getByRole("button", { name: "Choose Folder" })).toBeDisabled();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      expect(screen.queryByRole("link", { name: "Sign in to Codexify" })).not.toBeInTheDocument();
    });

    it.each([401, 403, 503])("offers retry for an unmarked %s without clearing the session", async (status) => {
      const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
      actual.setAuthToken("fixture-session");
      const adapter = actual.default.defaults.adapter;
      actual.default.defaults.adapter = async (config) => {
        throw { config, response: { status, headers: {}, data: {} } };
      };
      apiMocks.listSources.mockImplementation(actual.listOpenAIImportSources);
      try {
        render(<ChatGPTImportModal open onOpenChange={vi.fn()} />);
        expect(await screen.findByRole("button", { name: "Refresh sources" })).toBeVisible();
        expect(getAuthState().status).toBe("authenticated");
        expect(screen.queryByRole("link", { name: "Sign in to Codexify" })).not.toBeInTheDocument();
      } finally {
        actual.default.defaults.adapter = adapter;
        actual.setAuthToken(null);
      }
    });

    it("uses the real marked-401 interceptor and ignores an older list after expiry", async () => {
      const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
      actual.setAuthToken("fixture-session");
      const adapter = actual.default.defaults.adapter;
      actual.default.defaults.adapter = async (config) => {
        throw { config, response: {
          status: 401,
          headers: { [ACCOUNT_AUTH_FAILURE_HEADER.toLowerCase()]: ACCOUNT_AUTH_FAILURE_CODES.SESSION_INVALID },
          data: {},
        } };
      };
      let resolveOld!: (items: { id: string; label: string }[]) => void;
      apiMocks.listSources.mockImplementationOnce(() => new Promise((resolve) => { resolveOld = resolve; }));
      const user = userEvent.setup();
      try {
        render(<ChatGPTImportModal open onOpenChange={vi.fn()} />);
        await waitFor(() => expect(apiMocks.listSources).toHaveBeenCalledTimes(1));
        await user.click(screen.getByRole("radio", { name: /Anthropic/ }));
        apiMocks.listSources.mockImplementation(actual.listOpenAIImportSources);
        await user.click(screen.getByRole("radio", { name: /ChatGPT/ }));
        expect(await screen.findByRole("link", { name: "Sign in to Codexify" })).toBeVisible();
        expect(getAuthState().status).toBe("unauthenticated");
        await act(async () => resolveOld([{ id: "stale", label: "Stale source" }]));
        expect(screen.queryByText("Stale source")).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Refresh sources" })).not.toBeInTheDocument();
        expect(coordinator.start).not.toHaveBeenCalled();
      } finally {
        actual.default.defaults.adapter = adapter;
        actual.setAuthToken(null);
      }
    });
  });

  it("preserves the receiving job when Choose File reselects the original ZIP", () => {
    coordinator.state.current = {
      ...idleSnapshot(),
      phase: "failed",
      job: { ...queuedJob, status: "receiving" },
    };
    const { container } = render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );
    const chooser = container.querySelector('input[type="file"]:not([multiple])') as HTMLInputElement;
    const archive = new File(["zip"], "openai-export.zip", { type: "application/zip" });
    fireEvent.change(chooser, { target: { files: [archive] } });
    expect(coordinator.clear).not.toHaveBeenCalled();
    expect(coordinator.state.current.job?.job_id).toBe("job-12345678");
  });

  it("restores the original Anthropic source and prevents changing it during recovery", async () => {
    coordinator.state.current = {
      ...idleSnapshot(),
      phase: "failed",
      job: { ...queuedJob, status: "receiving", source_system: "anthropic" },
      error: "Select the original export to resume.",
    };
    render(<ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />);
    const anthropic = screen.getByTestId("account-import-source-anthropic") as HTMLInputElement;
    const openai = screen.getByTestId("account-import-source-openai") as HTMLInputElement;
    await waitFor(() => expect(anthropic.checked).toBe(true));
    expect(openai.checked).toBe(false);
    expect(anthropic).toBeDisabled();
    expect(openai).toBeDisabled();
    expect(coordinator.clear).not.toHaveBeenCalled();
  });

  it("clears a terminal failed job before choosing another export", () => {
    coordinator.state.current = {
      ...idleSnapshot(),
      phase: "failed",
      job: { ...queuedJob, status: "failed" },
    };
    const { container } = render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );
    const chooser = container.querySelector('input[type="file"]:not([multiple])') as HTMLInputElement;
    fireEvent.change(chooser, { target: { files: [new File(["[]"], "new.json")] } });
    expect(coordinator.clear).toHaveBeenCalledOnce();
  });

  it("renders both canonical source choices and defaults to OpenAI", () => {
    render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );
    expect(
      screen.getByTestId("account-import-source-openai")
    ).toBeInTheDocument();
    expect(
      screen.getByTestId("account-import-source-anthropic")
    ).toBeInTheDocument();
    expect(screen.getByText("OpenAI (ChatGPT)")).toBeInTheDocument();
    expect(screen.getByText("Anthropic (Claude)")).toBeInTheDocument();
    expect(
      (screen.getByTestId("account-import-source-openai") as HTMLInputElement)
        .checked
    ).toBe(true);
    expect(
      (screen.getByTestId("account-import-source-anthropic") as HTMLInputElement)
        .checked
    ).toBe(false);
  });

  it("sends source_system=anthropic when Anthropic is selected and a folder is dropped", async () => {
    const user = userEvent.setup();
    const json = new File(["[]"], "conversations.json");
    const root = directoryEntry("/export", [
      [fileEntry("/export/conversations.json", json)],
    ]);
    render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );

    const openaiRadio = screen.getByTestId(
      "account-import-source-openai"
    ) as HTMLInputElement;
    const anthropicRadio = screen.getByTestId(
      "account-import-source-anthropic"
    ) as HTMLInputElement;
    expect(openaiRadio.checked).toBe(true);
    expect(anthropicRadio.checked).toBe(false);

    await user.click(anthropicRadio);

    // Observable rendered selection: the Anthropic radio is now checked and
    // the OpenAI radio is no longer checked. The styled label reinforces the
    // selection but the `checked` attribute is the canonical, library-agnostic
    // proof of active selection.
    expect(anthropicRadio.checked).toBe(true);
    expect(openaiRadio.checked).toBe(false);
    expect(screen.queryByText("Saved source required")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Choose Folder" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Choose File" })).toBeEnabled();
    expect(
      screen.getByText("Anthropic (Claude)").closest("label")
    ).toHaveAttribute("style", expect.stringContaining("rgba(34, 197, 94"));

    fireEvent.drop(
      screen.getByRole("region", { name: "2. Add the export" }),
      {
        dataTransfer: {
          items: [{ webkitGetAsEntry: () => root }],
          files: [],
        },
      }
    );

    await waitFor(() => expect(coordinator.start).toHaveBeenCalledOnce());
    // The submission crossed the existing import-submission seam with the
    // canonical Anthropic source. No `origin_system` field is ever sent.
    expect(coordinator.start).toHaveBeenCalledWith(expect.any(Array), "anthropic");
    const [startFiles, startSource, startOptions] =
      coordinator.start.mock.calls[0];
    expect(startFiles.map((item: any) => item.relativePath)).toEqual([
      "conversations.json",
    ]);
    expect(startSource).toBe("anthropic");
    // Only files and canonical source flow through the seam.
    expect(startOptions).toBeUndefined();
  });

  it("removes the selected folder name from Claude folder-picker paths", async () => {
    const user = userEvent.setup();
    const conversations = new File(["[]"], "conversations.json");
    const project = new File(["{}"], "project.json");
    Object.defineProperty(conversations, "webkitRelativePath", {
      value: "synthetic-export/conversations.json",
    });
    Object.defineProperty(project, "webkitRelativePath", {
      value: "synthetic-export/projects/project.json",
    });
    render(<ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />);

    await user.click(screen.getByTestId("account-import-source-anthropic"));
    const folderInput = document.querySelector(
      'input[type="file"][webkitdirectory]'
    ) as HTMLInputElement;
    fireEvent.change(folderInput, {
      target: { files: [conversations, project] },
    });

    await waitFor(() => expect(coordinator.start).toHaveBeenCalledOnce());
    const [files, sourceSystem] = coordinator.start.mock.calls[0];
    expect(sourceSystem).toBe("anthropic");
    expect(files.map((item: any) => item.relativePath)).toEqual([
      "conversations.json",
      "projects/project.json",
    ]);
  });

  it("does not stage a fresh OpenAI export before the owner explicitly selects a source", async () => {
    const archive = new File(["zip"], "openai-export.zip", { type: "application/zip" });
    render(<ChatGPTImportModal open onOpenChange={vi.fn()} />);
    await screen.findByRole("option", { name: "Saved Pro" });
    expect(screen.getByText("Saved source required")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "2. Add the export" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Choose Folder" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Choose File" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Choose File" })).toHaveAccessibleDescription(
      /Choose or save a source in step 1/
    );
    fireEvent.drop(
      screen.getByRole("region", { name: "2. Add the export" }),
      { dataTransfer: { files: [archive] } }
    );
    expect(screen.getByText(/Select or create a saved OpenAI import source before uploading/)).toBeInTheDocument();
    expect(coordinator.start).not.toHaveBeenCalled();
  });

  it("creates a logical OpenAI source and sends only its returned ID", async () => {
    const user = userEvent.setup();
    apiMocks.listSources.mockResolvedValue([]);
    apiMocks.createSource.mockResolvedValue({ id: "new-source-id", label: "Separate Business" });
    render(<ChatGPTImportModal open onOpenChange={vi.fn()} />);
    await screen.findByRole("option", { name: "Select a saved source" });
    await user.type(screen.getByLabelText("New source name"), "Separate Business");
    await user.click(screen.getByRole("button", { name: "Save source" }));
    expect(apiMocks.createSource).toHaveBeenCalledWith("Separate Business", expect.any(AbortSignal));
    await waitFor(() => expect(screen.getByLabelText("Saved OpenAI import source")).toHaveValue("new-source-id"));
    expect(screen.getByRole("button", { name: "Choose Folder" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Choose File" })).toBeEnabled();
    const archive = new File(["zip"], "openai-export.zip", { type: "application/zip" });
    fireEvent.drop(
      screen.getByRole("region", { name: "2. Add the export" }),
      { dataTransfer: { files: [archive] } }
    );
    expect(coordinator.start).toHaveBeenCalledWith(
      [{ file: archive, relativePath: "openai-export.zip" }], "openai", "new-source-id"
    );
  });

  it("does not submit a folder drop under a different source while directory enumeration is pending", async () => {
    const user = userEvent.setup();
    const file = new File(["[]"], "conversations.json");
    let release: ((pages: TestEntry[]) => void) | undefined;
    const pendingRoot: TestEntry = {
      isDirectory: true,
      isFile: false,
      fullPath: "/export",
      createReader: () => ({
        readEntries: (done) => {
          if (release) done([]);
          else release = done;
        },
      }),
    };
    render(<ChatGPTImportModal open onOpenChange={vi.fn()} />);
    await selectSavedOpenAISource();
    fireEvent.drop(
      screen.getByRole("region", { name: "2. Add the export" }),
      { dataTransfer: { items: [{ webkitGetAsEntry: () => pendingRoot }], files: [] } },
    );
    expect(release).toBeDefined();
    await user.selectOptions(screen.getByLabelText("Saved OpenAI import source"), "saved-business-id");
    await act(async () => release!([fileEntry("/export/conversations.json", file)]));
    expect(coordinator.start).not.toHaveBeenCalled();
  });

  it("resumes with the durable job source without asking the owner to rebind it", async () => {
    const user = userEvent.setup();
    coordinator.state.current = {
      ...idleSnapshot(),
      phase: "failed",
      job: { ...queuedJob, status: "receiving", openai_import_source_id: "original-source-id" },
    };
    const { container } = render(<ChatGPTImportModal open onOpenChange={vi.fn()} />);
    expect(screen.queryByLabelText("Saved OpenAI import source")).not.toBeInTheDocument();
    expect(screen.getByText(/Resuming keeps the OpenAI source/)).toBeInTheDocument();
    expect(apiMocks.listSources).not.toHaveBeenCalled();
    const file = new File(["zip"], "openai-export.zip", { type: "application/zip" });
    fireEvent.change(container.querySelector('input[type="file"]:not([multiple])')!, { target: { files: [file] } });
    await user.click(screen.getByRole("button", { name: "Upload & Migrate" }));
    expect(coordinator.start).toHaveBeenCalledWith([{file, relativePath: file.name}], "openai");
  });

  it("sends source_system=openai when OpenAI is selected and a folder is dropped", async () => {
    const user = userEvent.setup();
    const json = new File(["[]"], "conversations.json");
    const root = directoryEntry("/export", [
      [fileEntry("/export/conversations.json", json)],
    ]);
    render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );

    const openaiRadio = screen.getByTestId(
      "account-import-source-openai"
    ) as HTMLInputElement;
    const anthropicRadio = screen.getByTestId(
      "account-import-source-anthropic"
    ) as HTMLInputElement;
    expect(openaiRadio.checked).toBe(true);

    // Selecting Anthropic then re-selecting OpenAI must round-trip through
    // the rendered UI without leaking the previous selection.
    await user.click(anthropicRadio);
    expect(anthropicRadio.checked).toBe(true);
    await user.click(openaiRadio);
    expect(openaiRadio.checked).toBe(true);
    expect(anthropicRadio.checked).toBe(false);

    await selectSavedOpenAISource();
    fireEvent.drop(
      screen.getByRole("region", { name: "2. Add the export" }),
      {
        dataTransfer: {
          items: [{ webkitGetAsEntry: () => root }],
          files: [],
        },
      }
    );

    await waitFor(() => expect(coordinator.start).toHaveBeenCalledOnce());
    expect(coordinator.start).toHaveBeenCalledWith(expect.any(Array), "openai", "saved-pro-id");
  });

  it("routes both Anthropic and OpenAI through the same existing submission seam", async () => {
    const user = userEvent.setup();
    const json = new File(["[]"], "conversations.json");
    const root = directoryEntry("/export", [
      [fileEntry("/export/conversations.json", json)],
    ]);
    render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );

    // Drive the Anthropic branch through the same modal, then the OpenAI
    // branch. Both must call the same `startOpenAIAccountImport` from
    // `@/features/imports/accountImportCoordinator` — the existing import
    // submission seam — not a separate endpoint or component.
    await user.click(screen.getByTestId("account-import-source-anthropic"));
    fireEvent.drop(
      screen.getByRole("region", { name: "2. Add the export" }),
      {
        dataTransfer: {
          items: [{ webkitGetAsEntry: () => root }],
          files: [],
        },
      }
    );
    await waitFor(() => expect(coordinator.start).toHaveBeenCalledTimes(1));
    expect(coordinator.start.mock.calls[0][1]).toBe("anthropic");

    // Reset and drive the OpenAI branch through the same modal.
    coordinator.start.mockClear();
    await user.click(screen.getByTestId("account-import-source-openai"));
    await selectSavedOpenAISource();
    fireEvent.drop(
      screen.getByRole("region", { name: "2. Add the export" }),
      {
        dataTransfer: {
          items: [{ webkitGetAsEntry: () => root }],
          files: [],
        },
      }
    );
    await waitFor(() => expect(coordinator.start).toHaveBeenCalledTimes(1));
    expect(coordinator.start.mock.calls[0][1]).toBe("openai");

    // The legacy single-file ChatGPT endpoint must not be involved in
    // either path through the rendered modal.
    expect(apiMocks.post).not.toHaveBeenCalled();
  });

  it("only ever serializes canonical source values when a folder is dropped", async () => {
    const json = new File(["[]"], "conversations.json");
    const root = directoryEntry("/export", [
      [fileEntry("/export/conversations.json", json)],
    ]);
    render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );
    await selectSavedOpenAISource();
    fireEvent.drop(
      screen.getByRole("region", { name: "2. Add the export" }),
      {
        dataTransfer: {
          items: [{ webkitGetAsEntry: () => root }],
          files: [],
        },
      }
    );
    await waitFor(() => expect(coordinator.start).toHaveBeenCalledOnce());
    const sourceSystem = coordinator.start.mock.calls[0][1];
    expect(["openai", "anthropic"]).toContain(sourceSystem);
  });

  it("recursively drains directory-reader pages and preserves nested paths", async () => {
    const conversations = new File(["[]"], "conversations.json", {
      type: "application/json",
    });
    const shard = new File(["{}"], "file_1.dat", {
      type: "application/octet-stream",
    });
    const nested = directoryEntry("/export/nested", [
      [fileEntry("/export/nested/file_1.dat", shard)],
      [],
    ]);
    const root = directoryEntry("/export", [
      [fileEntry("/export/conversations.json", conversations)],
      [nested],
      [],
    ]);
    const dataTransfer = {
      items: [{ webkitGetAsEntry: () => root }],
      files: [],
    } as unknown as DataTransfer;

    const files = await enumerateOpenAIExportDrop(dataTransfer);

    expect(files.map((item) => item.relativePath)).toEqual([
      "export/conversations.json",
      "export/nested/file_1.dat",
    ]);
  });

  it("starts a recursive directory drop without a second click", async () => {
    const json = new File(["[]"], "conversations.json");
    const image = new File(["png"], "image.png", { type: "image/png" });
    const root = directoryEntry("/export", [
      [
        fileEntry("/export/conversations.json", json),
        fileEntry("/export/media/image.png", image),
      ],
      [],
    ]);
    render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );

    await selectSavedOpenAISource();
    fireEvent.drop(
      screen.getByRole("region", { name: "2. Add the export" }),
      {
        dataTransfer: {
          items: [{ webkitGetAsEntry: () => root }],
          files: [],
        },
      }
    );

    await waitFor(() => expect(coordinator.start).toHaveBeenCalledOnce());
    const [files, sourceSystem] = coordinator.start.mock.calls[0];
    expect(files.map((item: any) => item.relativePath)).toEqual([
      "export/conversations.json",
      "export/media/image.png",
    ]);
    expect(sourceSystem).toBe("openai");
  });

  it("submits every folder-picker file immediately", async () => {
    const json = new File(["[]"], "conversations.json");
    const shard = new File(["{}"], "file_1.dat");
    Object.defineProperty(json, "webkitRelativePath", {
      value: "export/conversations.json",
    });
    Object.defineProperty(shard, "webkitRelativePath", {
      value: "export/nested/file_1.dat",
    });
    render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );
    await selectSavedOpenAISource();
    const folderInput = document.querySelector(
      'input[type="file"][webkitdirectory]'
    ) as HTMLInputElement;

    fireEvent.change(folderInput, { target: { files: [json, shard] } });

    await waitFor(() => expect(coordinator.start).toHaveBeenCalledOnce());
    expect(
      coordinator.start.mock.calls[0][0].map((item: any) => item.relativePath)
    ).toEqual(["export/conversations.json", "export/nested/file_1.dat"]);
  });

  it("starts a complete ZIP drop immediately", async () => {
    const archive = new File(["zip"], "openai-export.zip", {
      type: "application/zip",
    });
    render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );

    await selectSavedOpenAISource();
    fireEvent.drop(
      screen.getByRole("region", { name: "2. Add the export" }),
      { dataTransfer: { files: [archive] } }
    );

    await waitFor(() => expect(coordinator.start).toHaveBeenCalledOnce());
    // The default source is "openai" because the explicit selector defaults
    // to OpenAI; the second argument must always be the canonical source.
    expect(coordinator.start).toHaveBeenCalledWith(
      [{ file: archive, relativePath: "openai-export.zip" }],
      "openai",
      "saved-pro-id"
    );
  });

  it("does not pass the presentation name You as account authority", async () => {
    const json = new File(["[]"], "conversations.json");
    const root = directoryEntry("/export", [
      [fileEntry("/export/conversations.json", json)],
    ]);
    render(<ChatGPTImportModal open onOpenChange={vi.fn()} userName="You" />);

    await selectSavedOpenAISource();
    fireEvent.drop(
      screen.getByRole("region", { name: "2. Add the export" }),
      { dataTransfer: { items: [{ webkitGetAsEntry: () => root }], files: [] } }
    );

    await waitFor(() => expect(coordinator.start).toHaveBeenCalledOnce());
    expect(coordinator.start).toHaveBeenCalledWith(
      [{ file: json, relativePath: "export/conversations.json" }],
      "openai",
      "saved-pro-id"
    );
  });

  it("keeps accepted, running, and completed labels distinct and closable", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    coordinator.state.current = {
      ...idleSnapshot(),
      phase: "accepted",
      job: queuedJob,
    };
    const acceptedView = render(
      <ChatGPTImportModal
        open
        onOpenChange={onOpenChange}
        userName="account-a"
      />
    );

    expect(
      screen.getByText("Accepted — continuing in background")
    ).toBeInTheDocument();
    expect(screen.queryByText("Import running in background")).toBeNull();
    expect(screen.queryByText("Import completed")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(onOpenChange).toHaveBeenCalledWith(false);

    acceptedView.unmount();
    coordinator.state.current = {
      ...idleSnapshot(),
      phase: "running",
      job: { ...queuedJob, status: "running" },
    };
    const runningView = render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );
    expect(screen.getByText("Import running in background")).toBeInTheDocument();
    expect(screen.queryByText("Import completed")).toBeNull();

    runningView.unmount();
    coordinator.state.current = {
      ...idleSnapshot(),
      phase: "completed",
      job: {
        ...queuedJob,
        status: "completed",
        duplicate_count: 1,
        skipped_count: 1,
        warning_count: 1,
        warning_details: [
          {
            code: "image_provenance_unclassified",
            path: "media/orphan.png",
            message: "Image retained without provable provenance.",
          },
        ],
      },
    };
    render(
      <ChatGPTImportModal open onOpenChange={vi.fn()} userName="account-a" />
    );
    expect(screen.getByText("Import completed")).toBeInTheDocument();
    expect(screen.queryByText("Import running in background")).toBeNull();
    expect(
      screen.getByText("Duplicates: 1. Skipped: 1. Warnings: 1.")
    ).toBeInTheDocument();
    expect(screen.getByText("Review warning details")).toBeInTheDocument();
    expect(screen.getByText(/media\/orphan\.png/)).toBeInTheDocument();
  });
});
