import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { serializeDocumentContextMessage } from "@/lib/documentContext";

const runtimeState = vi.hoisted(() => ({
  invokeTauriCommandMock: vi.fn(),
  tauriRuntime: false,
  backendBaseUrl: "http://backend.test",
}));

vi.mock("@/lib/runtimeConfig", () => ({
  resolveBackendUrl: (path: string) =>
    `${runtimeState.backendBaseUrl}${path.startsWith("/") ? path : `/${path}`}`,
  getRuntimeConfigSync: () => ({
    mode: runtimeState.tauriRuntime ? "tauri" : "web",
    backendBaseUrl: runtimeState.backendBaseUrl,
    apiBaseUrl: "http://backend.test/api",
    sseUrl: "http://backend.test/api/events",
    sharePublicBaseUrl: "http://share.test",
    authMode: "local",
  }),
  isTauriRuntime: () => runtimeState.tauriRuntime,
  invokeTauriCommand: runtimeState.invokeTauriCommandMock,
}));

import ChatBubble from "@/features/chat/components/ChatBubble";

describe("ChatBubble", () => {
  afterEach(() => {
    runtimeState.tauriRuntime = false;
    runtimeState.backendBaseUrl = "http://backend.test";
    runtimeState.invokeTauriCommandMock.mockReset();
    vi.restoreAllMocks();
  });

  it("renders an inline GitHub Link tag and preserves the code example", () => {
    const tag = '<Link url="https://github.com/u2ku/GENESIS" title="u2ku/GENESIS"/>';
    render(<ChatBubble isGuardian message={{
      id: "repo", authorId: "bot", authorName: "Guardian", createdAt: Date.now(),
      content: "I opened " + tag + " and found it. Example: `" + tag + "`.",
    }} />);
    expect(screen.getByRole("link", { name: "u2ku/GENESIS" })).toHaveAttribute("href", "https://github.com/u2ku/GENESIS");
    expect(screen.getByText(tag, { selector: "code" })).toBeInTheDocument();
  });

  it("renders a Markdown comparison as a table with separate headers and cells", () => {
    render(<ChatBubble isGuardian message={{
      id: "comparison", authorId: "bot", authorName: "Guardian", createdAt: Date.now(),
      content: "| Stage | What to log |\n| --- | --- |\n| Routing | Resolved route |",
    }} />);
    expect(screen.getByRole("table")).toHaveClass("guardian-markdown-table");
    expect(screen.getByRole("columnheader", { name: "What to log" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Resolved route" })).toBeInTheDocument();
  });

  it("uses the desktop media fetch contract for backend-owned attachment images in Tauri", async () => {
    runtimeState.tauriRuntime = true;
    runtimeState.invokeTauriCommandMock.mockResolvedValue({
      contentType: "image/png",
      bytesBase64: "aGVsbG8=",
      sizeBytes: 5,
    });
    Object.defineProperty(window.URL, "createObjectURL", {
      configurable: true,
      value: vi.fn(() => "blob:chat-image"),
    });

    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-tauri-attachment",
          authorId: "bot",
          authorName: "Guardian",
          content: "",
          createdAt: Date.now(),
          attachments: [
            {
              id: "img-tauri-1",
              kind: "image",
              src: "/media/images/chat-tauri.jpg?sig=tile#preview",
              name: "chat-tauri.jpg",
            },
          ],
        }}
      />
    );

    const image = await screen.findByRole("img", { name: "uploaded image" });
    expect(image).toHaveAttribute("src", "blob:chat-image");
    expect(runtimeState.invokeTauriCommandMock).toHaveBeenCalledWith(
      "desktop_fetch_media",
      { path: "/media/images/chat-tauri.jpg" }
    );
    runtimeState.tauriRuntime = false;
    runtimeState.invokeTauriCommandMock.mockReset();
  });

  it("hides malformed timestamps instead of rendering Invalid Date", () => {
    render(
      <ChatBubble
        isGuardian={false}
        message={{
          id: "msg-1",
          authorId: "me",
          authorName: "You",
          content: "Hello world",
          createdAt: Number.NaN,
        }}
      />
    );

    expect(screen.getByText("Hello world")).toBeInTheDocument();
    expect(screen.queryByText("Invalid Date")).not.toBeInTheDocument();
  });

  it("renders attachment tiles with normalized image URLs", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-2",
          authorId: "bot",
          authorName: "Guardian",
          content: "",
          createdAt: Date.now(),
          attachments: [
            {
              id: "img-1",
              kind: "image",
              src: "/media/images/chat-tile.jpg?sig=tile#preview",
              name: "chat-tile.jpg",
            },
          ],
        }}
      />
    );

    expect(screen.getByRole("img", { name: "uploaded image" })).toHaveAttribute(
      "src",
      "http://backend.test/media/images/chat-tile.jpg?sig=tile#preview"
    );
  });

  it("renders assistant markdown images from relative /media sources", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-3",
          authorId: "bot",
          authorName: "Guardian",
          content: "![Chat image](/media/images/chat-inline.jpg?sig=inline#viewer)",
          createdAt: Date.now(),
        }}
      />
    );

    expect(screen.getByRole("img", { name: "Chat image" })).toHaveAttribute(
      "src",
      "http://backend.test/media/images/chat-inline.jpg?sig=inline#viewer"
    );
  });

  it("renders assistant markdown images from relative media sources without a leading slash", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-4",
          authorId: "bot",
          authorName: "Guardian",
          content: "![Relative chat image](media/images/chat-inline-2.jpg?sig=inline2#viewer)",
          createdAt: Date.now(),
        }}
      />
    );

    expect(screen.getByRole("img", { name: "Relative chat image" })).toHaveAttribute(
      "src",
      "http://backend.test/media/images/chat-inline-2.jpg?sig=inline2#viewer"
    );
  });

  it("renders assistant markdown images from configured backend URLs", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-5",
          authorId: "bot",
          authorName: "Guardian",
          content: "![Backend image](http://backend.test/media/images/signed.jpg?sig=abc123#viewer)",
          createdAt: Date.now(),
        }}
      />
    );

    expect(screen.getByRole("img", { name: "Backend image" })).toHaveAttribute(
      "src",
      "http://backend.test/media/images/signed.jpg?sig=abc123#viewer"
    );
  });

  it("uses the canonical media URL while retaining signed query and fragment", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-canonical",
          authorId: "bot",
          authorName: "Guardian",
          content: "![Canonical image](media/images/./canonical.jpg?sig=a%2Fb#view)",
          createdAt: Date.now(),
        }}
      />
    );
    expect(screen.getByRole("img", { name: "Canonical image" })).toHaveAttribute(
      "src",
      "http://backend.test/media/images/canonical.jpg?sig=a%2Fb#view"
    );
  });

  it("trusts the browser origin for same-origin proxy media, not other origins", () => {
    runtimeState.backendBaseUrl = "";
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-proxy",
          authorId: "bot",
          authorName: "Guardian",
          content: [
            `![Proxy image](${window.location.origin}/media/images/proxy.jpg?sig=p#v)`,
            "![Relative proxy image](/media/images/proxy-relative.jpg)",
            "![Outside proxy](https://cdn.example.test/media/images/proxy.jpg)",
          ].join("\n\n"),
          createdAt: Date.now(),
        }}
      />
    );
    expect(screen.getByRole("img", { name: "Proxy image" })).toHaveAttribute(
      "src", `${window.location.origin}/media/images/proxy.jpg?sig=p#v`
    );
    expect(screen.getByRole("img", { name: "Relative proxy image" })).toHaveAttribute(
      "src", "/media/images/proxy-relative.jpg"
    );
    expect(screen.queryByRole("img", { name: "Outside proxy" })).not.toBeInTheDocument();
  });

  it("validates content-derived assistant image tiles before rendering or opening", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-markers",
          authorId: "bot",
          authorName: "Guardian",
          content: [
            "<!-- cfy-media:image:allowed -->",
            "<!-- cfy-media-src:/media/images/allowed.png?sig=tile -->",
            "<!-- cfy-media:image:unavailable -->",
            "<!-- cfy-media-src:/unavailable.png -->",
            "<!-- cfy-media-name:Unavailable -->",
          ].join("\n"),
          createdAt: Date.now(),
        }}
      />
    );
    expect(screen.getAllByRole("button", { name: "Open image" })).toHaveLength(1);
    expect(screen.getByRole("img", { name: "uploaded image" })).toHaveAttribute(
      "src", "http://backend.test/media/images/allowed.png?sig=tile"
    );
    expect(screen.getByTestId("blocked-assistant-image")).toHaveTextContent("Unavailable");
  });

  it("does not render or open non-media structured assistant image tiles", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-structured-unavailable",
          authorId: "bot",
          authorName: "Guardian",
          content: "",
          createdAt: Date.now(),
          attachments: [{ id: "unavailable", kind: "image", src: "/unavailable.png", name: "Unavailable" }],
        }}
      />
    );
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Open image" })).not.toBeInTheDocument();
    expect(screen.getByTestId("blocked-assistant-image")).toHaveTextContent("Unavailable");
  });

  it("blocks external assistant markdown images before creating image elements", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-external-images",
          authorId: "bot",
          authorName: "Guardian",
          content: [
            "![HTTPS image](https://cdn.example.com/image.jpg?secret=conversation)",
            "![Protocol-relative image](//cdn.example.com/image.jpg)",
          ].join("\n\n"),
          createdAt: Date.now(),
        }}
      />
    );

    expect(
      screen.queryByRole("img", { name: "HTTPS image" })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("img", { name: "Protocol-relative image" })
    ).not.toBeInTheDocument();
    expect(screen.getAllByTestId("blocked-assistant-image")).toHaveLength(2);
  });

  it("blocks non-media assistant image paths while preserving their alt text nearby", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-untrusted-image-path",
          authorId: "bot",
          authorName: "Guardian",
          content: "![Untrusted image](/untrusted/image.jpg)",
          createdAt: Date.now(),
        }}
      />
    );

    expect(
      screen.queryByRole("img", { name: "Untrusted image" })
    ).not.toBeInTheDocument();
    expect(screen.getByTestId("blocked-assistant-image")).toHaveTextContent(
      "External image blocked: Untrusted image"
    );
  });

  it("renders assistant fenced code blocks with rich code UI", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-6",
          authorId: "bot",
          authorName: "Guardian",
          content: "```ts\nconst total = 1;\n```",
          createdAt: Date.now(),
        }}
      />
    );

    expect(screen.getByRole("button", { name: "Copy" })).toBeInTheDocument();
    expect(screen.getByText("TS")).toBeInTheDocument();
    expect(screen.getByText("const total = 1;")).toBeInTheDocument();
  });

  it("keeps long assistant content and code blocks bounded on phone shells", () => {
    const longToken = "a".repeat(160);

    const { container } = render(
      <ChatBubble
        isGuardian
        isPhoneShell
        message={{
          id: "msg-phone-wrap",
          authorId: "bot",
          authorName: "Guardian",
          content: `Phone-safe wrap token: ${longToken}\n\n\`\`\`ts\nconst payload = "${longToken}";\n\`\`\``,
          createdAt: Date.now(),
        }}
      />
    );

    const prose = container.querySelector(".prose");
    expect(prose).toHaveStyle({
      overflowWrap: "anywhere",
      wordBreak: "break-word",
    });
    expect(container.querySelector(".codexifyCodeBlock")).toHaveClass(
      "max-w-full",
      "min-w-0"
    );
    expect(container.querySelector(".codexifyCodeBlockPre")).toBeInTheDocument();
  });

  it("keeps the read-aloud control enabled when audio has not been generated yet", () => {
    const onPlay = vi.fn();

    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-play-lazy",
          authorId: "bot",
          authorName: "Guardian",
          content: "Read this later",
          createdAt: Date.now(),
        }}
        showPlay
        playState="unavailable"
        onPlay={onPlay}
      />
    );

    const button = screen.getByRole("button", { name: "Generate audio" });
    expect(button).toBeEnabled();
    fireEvent.click(button);
    expect(onPlay).toHaveBeenCalledTimes(1);
  });

  it("normalizes TeX-style arrows in assistant prose without breaking markdown", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-6b",
          authorId: "bot",
          authorName: "Guardian",
          content:
            "**Bold intro**\n\n- First item\n- Second item\n\nUser engages with Persona $\\rightarrow$ User transforms $\\rightarrow$ Project advances",
          createdAt: Date.now(),
        }}
      />
    );

    expect(screen.getByText("Bold intro")).toBeInTheDocument();
    expect(screen.getByText("First item")).toBeInTheDocument();
    expect(screen.getByText("Second item")).toBeInTheDocument();
    expect(
      screen.getByText(
        "User engages with Persona → User transforms → Project advances"
      )
    ).toBeInTheDocument();
    expect(screen.queryByText(/\\rightarrow/)).not.toBeInTheDocument();
  });

  it("leaves inline and fenced code untouched while normalizing prose arrows", () => {
    render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-6c",
          authorId: "bot",
          authorName: "Guardian",
          content:
            "Normal prose: $\\rightarrow$\n\nInline code: `$\\rightarrow$`\n\n```txt\nconst arrow = \"$\\rightarrow$\";\n```",
          createdAt: Date.now(),
        }}
      />
    );

    expect(screen.getByText("Normal prose: →")).toBeInTheDocument();
    expect(screen.getByText("$\\rightarrow$", { selector: "code" })).toBeInTheDocument();
    expect(screen.getByText('const arrow = "$\\rightarrow$";')).toBeInTheDocument();
  });

  it("hides only private-use OpenAI file citation tokens in assistant prose", () => {
    const artifact = "\uE200filecite\uE202turn1file0\uE202L53-L60\uE201";
    const singleLine = "\uE200filecite\uE202turn2file3\uE202L9\uE201";
    const unclosed = "\uE200filecite\uE202turn1file0\uE202L53-L60";
    const otherMarker = "\uE200cite\uE202turn1search0\uE201";
    const { container } = render(
      <ChatBubble
        isGuardian
        message={{
          id: "msg-file-citation",
          authorId: "bot",
          authorName: "Guardian",
          content: [
            "Interactive HTML, rather than static graphics." + artifact + singleLine,
            "Keep [the source link](https://example.org/guide), filecite turn1file0 L53-L60, " + unclosed + " and " + otherMarker,
            'Literal code: `' + artifact + '`',
            "```txt\n" + artifact + "\n```",
          ].join("\n\n"),
          createdAt: Date.now(),
        }}
      />
    );
    const paragraphs = Array.from(container.querySelectorAll(".prose p"));
    expect(paragraphs[0]?.textContent).toBe("Interactive HTML, rather than static graphics.");
    expect(paragraphs[1]?.textContent).toContain(unclosed);
    expect(paragraphs[1]?.textContent).toContain(otherMarker);
    expect(paragraphs[1]?.textContent).toContain("filecite turn1file0 L53-L60");
    expect(screen.getByRole("link", { name: "the source link" })).toHaveAttribute("href", "https://example.org/guide");
    expect(screen.getAllByText(artifact, { selector: "code" })).toHaveLength(2);
  });

  it("leaves citation tokens in user-authored text untouched", () => {
    const content = "Quoted literal: \uE200filecite\uE202turn1file0\uE202L53-L60\uE201";
    render(
      <ChatBubble
        isGuardian={false}
        message={{ id: "msg-user-file-citation", authorId: "me", authorName: "You", content, createdAt: Date.now() }}
      />
    );
    expect(screen.getByText(content)).toBeInTheDocument();
  });

  it("renders user multiline code as plaintext without copy affordances", () => {
    const pastedCode = "function demo() {\n  const total = 1;\n  return total;\n}";

    const { container } = render(
      <ChatBubble
        isGuardian={false}
        message={{
          id: "msg-7",
          authorId: "me",
          authorName: "You",
          content: pastedCode,
          createdAt: Date.now(),
        }}
      />
    );

    const plainText = container.querySelector(".whitespace-pre-wrap");
    expect(plainText).not.toBeNull();
    expect(plainText?.textContent).toBe(pastedCode);
    expect(screen.queryByRole("button", { name: "Copy" })).not.toBeInTheDocument();
    expect(container.querySelector(".codexifyCodeBlock")).not.toBeInTheDocument();
  });

  it("keeps short phone-shell user messages content-fit inside a bounded bubble", () => {
    const { container } = render(
      <ChatBubble
        isGuardian={false}
        isPhoneShell
        message={{
          id: "msg-short-user",
          authorId: "me",
          authorName: "You",
          content: "Hello",
          createdAt: Date.now(),
        }}
      />
    );

    const bubble = screen.getByTestId("chat-user-message-bubble");
    const content = container.querySelector(".whitespace-pre-wrap");

    expect(bubble).toHaveClass(
      "w-fit",
      "max-w-full",
      "min-w-0",
      "box-border",
      "overflow-hidden",
      "px-3",
      "py-2"
    );
    expect(bubble).toHaveClass("max-w-[calc(100%-var(--shell-gap,10px))]");
    expect(content).toHaveClass(
      "min-w-0",
      "max-w-full",
      "text-left",
      "whitespace-pre-wrap",
      "break-words"
    );
    const contentClasses = content?.className.split(/\s+/) ?? [];
    expect(contentClasses).not.toContain("w-full");
    expect(contentClasses.some((className) => /^p[xy]-/.test(className))).toBe(false);
    expect(content).not.toHaveClass("text-center");
  });

  it("keeps uninterrupted phone-shell user content wrapped and bounded", () => {
    const longToken = "x".repeat(1300);
    const { container } = render(
      <ChatBubble
        isGuardian={false}
        isPhoneShell
        message={{
          id: "msg-long-user",
          authorId: "me",
          authorName: "You",
          content: longToken,
          createdAt: Date.now(),
        }}
      />
    );

    const bubble = screen.getByTestId("chat-user-message-bubble");
    const content = screen.getByTestId("guardian-user-message-content");

    expect(bubble).toHaveClass(
      "w-fit",
      "max-w-full",
      "min-w-0",
      "box-border",
      "overflow-hidden",
      "max-w-[calc(100%-var(--shell-gap,10px))]"
    );
    expect(content).toHaveClass(
      "min-w-0",
      "max-w-full",
      "text-left",
      "whitespace-pre-wrap",
      "break-words"
    );
    expect(content).toHaveStyle({
      overflowWrap: "anywhere",
      wordBreak: "break-word",
    });
  });

  it("keeps a trailing emoji inside the user bubble seam", () => {
    render(
      <ChatBubble
        isGuardian={false}
        isPhoneShell
        message={{
          id: "msg-emoji-user",
          authorId: "me",
          authorName: "You",
          content: "Message ending safely 🎉",
          createdAt: Date.now(),
        }}
      />
    );

    const bubble = screen.getByTestId("chat-user-message-bubble");
    expect(bubble).toContainElement(screen.getByText("Message ending safely 🎉"));
    expect(bubble.querySelector('[style*="position"]')).toBeNull();
  });

  it("preserves oversized user message expansion and bounded content", () => {
    const longContent = `Pasted content ${"x".repeat(1300)}`;
    render(
      <ChatBubble
        isGuardian={false}
        message={{
          id: "msg-oversized-user",
          authorId: "me",
          authorName: "You",
          content: longContent,
          createdAt: Date.now(),
        }}
      />
    );

    const content = screen.getByTestId("guardian-user-message-content");
    const expandButton = screen.getByRole("button", { name: "See more" });
    expect(content).toHaveStyle({ maxHeight: "224px", overflowY: "hidden" });

    fireEvent.click(expandButton);

    expect(screen.getByRole("button", { name: "Show less" })).toBeInTheDocument();
    expect(content).toHaveStyle({ maxHeight: "360px", overflowY: "auto" });
  });

  it("renders document tiles inline without exposing the full document body", () => {
    const content = serializeDocumentContextMessage("Please review", [
      {
        tile: {
          id: "doc-1",
          title: "Project Brief",
          preview: "Short excerpt",
          type: "document",
        },
        content: "Full document body",
      },
    ]);

    render(
      <ChatBubble
        isGuardian={false}
        message={{
          id: "msg-doc-tile",
          authorId: "me",
          authorName: "You",
          content,
          createdAt: Date.now(),
        }}
      />
    );

    expect(screen.getByTestId("document-context-tile")).toBeInTheDocument();
    expect(screen.getByText("Please review")).toBeInTheDocument();
    expect(screen.queryByText("Full document body")).not.toBeInTheDocument();
  });
});
