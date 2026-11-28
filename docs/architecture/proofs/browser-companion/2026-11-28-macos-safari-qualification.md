# macOS Safari Browser Companion qualification · 2026-11-28

**Overall result — BLOCKED at installation.** The installed macOS WebKit framework parsed the generated extension bundle successfully. Safari's temporary installation, popup presentation and session storage await an operator-assisted run.

| Evaluated item | Observation |
|---|---|
| Host | AxisNode, macOS 27.2.1 (26B131), arm64 |
| Browser | Safari 27.2 (22625.2.8.11.9) |
| Source | Clean worktree on `codex/scout-safari-browser-companion` at `0a5534ffc936dbf717688f287dcb66bfce03bc26` before the proof document |
| Build | `frontend/dist/safari-extension/`, extension version 0.2.0, minimum Safari 17.4 |
| Manifest SHA-256 | `c90541113c7d42b902f12e0a216f53e7c2c65b80a555411af231459bbad788fc` |
| Popup HTML SHA-256 | `8d22d399936295510b4b8ad4cec87ad07ae2e663201453dd1ca34ebbc7c39056` |

## Checks performed

| Gate | Result | Evidence |
|---|---|---|
| Extension regressions and production build | PASS | 121 tests across six files passed. Vite emitted the popup, manifest, JS, CSS and four icons. The emitted manifest matched the Safari source manifest byte for byte. |
| Native WebKit manifest parsing | PASS | An Objective-C command-line reader used the system WebKit framework to initialize a `WKWebExtension` from the generated directory. It returned the expected display name, manifest version 3 and an empty parse-error array. |
| Permission and execution boundaries | PASS (artifact and regression tests) | WebKit reported only `storage`, zero requested host patterns, no background content and no injected content. The manifest specifies `connect-src 'none'`. Tests exercised the Safari guard before login, protected fetch and task observation. |
| Safari temporary install and manifest acceptance | BLOCKED | Finder revealed the generated directory and Safari was opened. The AxisNode command process reported false for both `AXIsProcessTrusted()` and `CGPreflightScreenCaptureAccess()`. Folder selection and any unsigned-extension prompt were handed to the operator. Safari's Temporary list was unobserved. |
| Discover toolbar action, open and reopen popup | NOT RUN | Requires an installed extension in Safari. |
| Dimensions, light/dark appearance, keyboard navigation, scrolling and dismissal | NOT RUN | No native popup screenshot or measurement was obtained. Desktop layout refinements cannot be assessed from this run. |
| Thread navigation and composer fit | NOT RUN | The production popup exposes the authorization notice. Conversation fixtures are available in automated tests. |
| Session API, trusted-context restriction and marker write/read/removal | NOT RUN | The extension's Safari Web Inspector execution context was unavailable. |
| Marker across popup dismissal/reopen and extension disable/re-enable | NOT RUN | No session marker was written. |

From the evaluated worktree, the following commands passed.

```sh
pnpm --dir frontend test:chrome-extension
pnpm --dir frontend build:safari-extension
cmp frontend/dist/safari-extension/manifest.json frontend/chrome-extension/manifest.safari.json
git diff --check
```

The native reader was compiled outside the repository with `xcrun clang -fobjc-arc -fmodules -framework Foundation -framework WebKit`. It called `+[WKWebExtension extensionWithResourceBaseURL:completionHandler:]` with the directory URL and read the returned object's public properties. The observed output, with the empty array formatted on one line, was:

```text
name=Codexify Browser Companion manifest=3 permissions=storage hosts=0 background=0 injectedContent=0 errors=()
```

## Remaining operator checks

Use Safari → Settings → Developer → Add Temporary Extension, choose the generated directory and complete Safari's local authentication if prompted. Confirm the entry under Temporary, then open its toolbar action on a blank tab. Capture popup-only screenshots in both appearances and measure the popup viewport. Record native focus, scrolling, dismissal and reopen observations. [Apple installation guidance](https://developer.apple.com/documentation/safariservices/running-your-safari-web-extension)

Use the non-secret probe in the extension README in the popup's Web Inspector. Verify `storage.session.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" })`, write/read/remove a temporary marker, and write a fresh marker for each lifecycle check. Reopen the popup and inspect the marker. Repeat after disabling and re-enabling the extension. Remove any surviving marker. WebKit documents in-memory session storage from 16.4 and trusted-context controls from 17.1. Safari removes temporary extensions on quit or after 24 hours. Isolating session behavior across browser restart while the extension stays installed requires permanent packaging. [Probe procedure](../../../../frontend/chrome-extension/README.md) · [WebKit 16.4](https://webkit.org/blog/13966/webkit-features-in-safari-16-4/#session-storage) · [WebKit 17.1](https://webkit.org/blog/14735/webkit-features-in-safari-17-1/#safari-extensions-updates)

## ADR impact

Authentication and backend dispatch remain gated. The run used no credentials. The bundle declares no native messaging, webpage access or host permissions. The existing code and regression tests retain the server and account boundary and exclude hosted fallback. No credential-sharing path with Scout or Codexify Desktop was exercised.

A future ADR-051 amendment for private HTTPS should require native proof of a user-granted destination, exact scheme/host/port enforcement and redirect rejection, trusted session-only credential custody, expiry and revocation, and isolation on account or server change. ADR-092's exact-purpose Guardian account session remains the only proposed principal for that flow. The native parser result grants no authentication authority or release qualification.
