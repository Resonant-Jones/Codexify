# Codexify Browser Companion

Private, unpacked Manifest V3 client for a deliberately narrow Codexify chat experience in Chrome's native side panel.

This is an internal operator client. It is not a Chrome Web Store package, is not automatically updated, and is not part of Codexify's supported beta release surface.

## Build

From the repository root:

```bash
cd frontend
pnpm build:chrome-extension
```

The clean extension build is written to:

```text
frontend/dist/chrome-extension
```

The normal frontend build output is not used or overwritten.

### Safari popup preview

```bash
pnpm --dir frontend build:safari-extension
```

The portable build is written to `frontend/dist/safari-extension/`. It has its
own Manifest V3 `action.default_popup` and shares the React entry, chat API,
transcript, thread drawer, composer, and visual tokens with Chrome. The Safari
manifest requests extension storage. The browser opens a sheet on iPhone or a
popover on iPad. The popup layout follows the available viewport and accounts
for safe-area insets and keyboard resize events when the visual viewport reports
them. [Apple browser compatibility](https://developer.apple.com/documentation/safariservices/assessing-your-safari-web-extension-s-browser-compatibility) · [Apple iOS popup presentation](https://developer.apple.com/videos/play/wwdc2021/10104/?time=1499)

The built popup displays its authorization requirement before reading
connection storage or presenting sign-in. The Safari manifest has no host
grants and uses `connect-src 'none'`. The shared request layer also rejects Scout Safari
login, probes, authenticated requests, and task observation. The build
includes no background script. In fixture tests, closing the view detaches
observation and reopening reads the persisted transcript. Guardian owns
completion and cancellation throughout.

Safari 16.4 introduced in-memory `browser.storage.session`. Safari 17.1 added
`setAccessLevel` for sessions and made trusted contexts the default. The adapter
requires a distinct session area with that capability and retains the existing
server, connection, account, and expiry binding. Passwords remain request-local.
Safari 17.4 is the build's declared minimum because the shared transport uses
`AbortSignal.any()`. [WebKit 16.4](https://webkit.org/blog/13966/webkit-features-in-safari-16-4/#session-storage) · [WebKit 17.1](https://webkit.org/blog/14735/webkit-features-in-safari-17-1/#safari-extensions-updates) · [WebKit 17.4](https://webkit.org/blog/15063/webkit-features-in-safari-17-4/)

### Private desktop Safari popup

ADR-051 permits one operator-authorized private HTTPS origin per manually built
macOS Safari extension. Select the origin in the build environment on the Mac.
The command below prompts for the origin in a POSIX shell. Use an origin alone,
including the port if the server uses a non-default one.

```sh
printf 'Private Guardian HTTPS origin: '
IFS= read -r CODEXIFY_SAFARI_PRIVATE_ORIGIN
export CODEXIFY_SAFARI_PRIVATE_ORIGIN
pnpm --dir frontend build:safari-desktop-extension
unset CODEXIFY_SAFARI_PRIVATE_ORIGIN
```

The output is `frontend/dist/safari-desktop-extension/`. Building without
`CODEXIFY_SAFARI_PRIVATE_ORIGIN` produces a popup with zero optional hosts
and `connect-src 'none'`. The configured artifact contains the selected origin
in its manifest and application code. Keep the artifact private.

In macOS Safari 18.4 or later, use **Settings → Developer → Add Temporary
Extension** and select the generated desktop directory. In the dedicated
test profile, open **Codexify Browser Companion (Private Desktop)** from
the toolbar. Sign in only to the approved private Guardian and authorize
only its displayed host. Safari can cover several ports in a site grant.
The client checks the configured HTTPS scheme, hostname and effective port
at dispatch. The manifest’s connection policy is also limited to that origin.

Private desktop login uses the existing Guardian account session. The
password is request-local, and the Bearer token requires trusted extension
session storage. Disconnect ends local custody even when the server cannot
be reached. To change the authorized server, disconnect and rebuild for the
new origin. An interrupted disconnect resumes cleanup on reopening. If Safari
retains the host grant, the popup directs the operator to Safari Settings.
For a pending reply, reopening checks the saved attempt against Guardian’s
thread receipts and reads the linked assistant message. The separate Scout
build always displays its authorization
notice. Chrome retains its native side panel and dual-auth contract.

Gate 1 passed for the tested macOS Safari temporary installation.
The receipt records actual grants, marker lifecycle, the unresolved
browsing-history warning and the distinction between temporary and
permanent installation. Authenticated conversation qualification requires
its own disposable account, thread, backend readback and dismissal test.
Release posture remains HOLD. [Native qualification](../../docs/architecture/proofs/browser-companion/2026-11-28-macos-safari-private-session.md) · [ADR-051](../../docs/architecture/adr/051-chrome-side-panel-dual-auth-client-contract.md) · [ADR-092](../../docs/architecture/adr/092-credential-purpose-and-mixed-principal-authentication-boundary.md) · [Safari permissions](https://developer.apple.com/documentation/safariservices/managing-safari-web-extension-permissions) · [Safari 18.4 notes](https://developer.apple.com/documentation/safari-release-notes/safari-18_4-release-notes)

### Build and install with Scout

The existing `Codexify Scout` scheme embeds `ScoutSafariExtension.appex` inside
`Codexify Scout.app/PlugIns/`. The extension bundle identifier is
`ai.resonantconstructs.codexify.scout.safari-extension`. Both targets support
iPhone and iPad and keep iOS 17.0 as their native deployment target. Safari
uses the manifest's separate 17.4 minimum when making the popup available.
For a physical device, use development signing for both targets under the same
Apple team. [Apple running and signing guide](https://developer.apple.com/documentation/safariservices/running-your-safari-web-extension)

On macOS, materialize the repository's Git LFS objects and restore the
workspace's pnpm dependencies before starting Xcode. The frontend package,
TypeScript configuration, manifest, and Scout images include LFS objects.
From the repository root, build the Safari resources explicitly.

```bash
pnpm --dir frontend build:safari-extension
xcodebuild -project mobile/scout-ios/CodexifyScout.xcodeproj -list
xcrun simctl list devices available
```

The extension's Xcode build phase runs
`mobile/scout-ios/scripts/stage-safari-extension.sh` with the system Python 3.
It validates the generated manifest and referenced assets, then refreshes
`manifest.json`, `sidepanel.html`, `assets/`, and `icons/` in the extension
bundle. Rebuild the frontend after web source changes. To check staging
independently, give the script a new output directory.

```bash
scout_stage_check=$(mktemp -d)
mobile/scout-ios/scripts/stage-safari-extension.sh "$scout_stage_check/resources"
diff -qr frontend/dist/safari-extension "$scout_stage_check/resources"
```

In Xcode, select `Codexify Scout` and an available iPhone or iPad running iOS
17.4 or later. Run Scout once, then enable **Codexify Browser Companion** in
Safari's Extensions menu and open its toolbar popup. The authorization notice
is the expected packaged UI. The composer and thread drawer are exercised
with isolated fixtures. The extension declares storage and blocks connections
with `connect-src 'none'`. Its native handler completes requests without
reading or returning a payload.

### Native build evidence and runtime checks

On AxisNode, Xcode 27.2 (27B52) and the iOS 27.2 Simulator SDK built the Scout
scheme for `generic/platform=iOS Simulator` with signing disabled. The
embedded extension had the expected bundle identifier and extension point,
and all eight web resources matched the prebuild byte for byte. An incremental
build removed a deliberately stale asset. The full Scout suite passed 179
tests through SwiftPM on macOS, and both browser builds and all 121 extension
tests passed. The Chrome manifest matched its source byte for byte.

AxisNode had the Simulator SDK and no installed Simulator runtimes. The
connected iPad already had Scout installed and its installation was preserved.
Safari discovery, enablement, sheet and popover presentation, appearance,
safe-area and keyboard behavior, and storage lifecycle remain unverified on
iOS.

For a device or simulator check, use Safari Web Inspector on the popup.
Inspect `browser.storage.local` and `browser.storage.session`, including
`get`, `set`, `remove`, and the session area's
`setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" })`. Put a short non-secret
marker under a temporary session key, dismiss and reopen the popup, read the
marker, then remove it. Record which calls are available and whether the value
survives dismissal. If the trusted session area is unavailable, end the probe
there. The Scout artifact continues to block live sign-in. [Apple Web Inspector guidance](https://developer.apple.com/documentation/safariservices/troubleshooting-your-safari-web-extension)

## Load the unpacked extension

1. Open `chrome://extensions` in Chrome.
2. Enable **Developer mode**.
3. Select **Load unpacked**.
4. Choose `frontend/dist/chrome-extension`.
5. Open Chrome's Extensions menu and pin **Codexify Side Panel**.
6. Click the Codexify toolbar action. Chrome opens the native side panel.

The first launch should show the connection form, not the chat shell.

## First private connection

1. Enter the base URL of an already-running Codexify backend, including its scheme and port when applicable. Enter the origin/base URL, not a `/chat/<id>` page URL and not an `/api` route.
2. Select one authentication method:
   - **Local API key** for a same-device/local-auth runtime, then enter that runtime's Guardian API key.
   - **Remote session** for a Tailscale/private-LAN runtime configured with remote auth, then enter a provisioned Codexify username and password.
3. Select **Save and connect** or **Sign in and connect**.
4. Review Chrome's prompt for the configured backend host. The request includes the scheme and port, and the client restricts every request to the configured server.
5. Grant access. Remote mode exchanges the username/password through the existing `/api/auth/login` route, and the client then verifies authenticated thread access.

Local API keys are stored in this extension's `chrome.storage.local`, never `chrome.storage.sync`, and are not rendered back into the UI after connection. Remote passwords are never stored. Remote session tokens are stored in `chrome.storage.session`, which clears on browser restart and when the extension is disabled, reloaded, or updated. Extension storage is not application-level encrypted; anyone with control of the Chrome profile or host machine should be treated as able to inspect an active credential.

The two modes are mutually exclusive. Local mode sends only `X-API-Key`; remote mode sends only `Authorization: Bearer <session>`. Tailscale provides private transport but does not replace Codexify login.

Use valid HTTPS for LAN, Tailscale, and all remote sessions. The same-device
API-key path permits HTTP on `localhost`, `127.0.0.1`, and `[::1]`. The server
address, network transport, and authentication method are independent. A
self-hosted instance uses its own authentication and requires no hosted Codexify
account or subscription. A failed connection stays on the chosen server until
you retry or change it.

## Rebuild and reload

After changing extension source:

1. Run `cd frontend && pnpm build:chrome-extension` again.
2. Return to `chrome://extensions`.
3. Select the reload icon on **Codexify Side Panel**.
4. Close and reopen the Codexify side panel.

Reloading an unpacked extension clears `chrome.storage.session`, so a remote connection must sign in again after each rebuild/reload. The saved backend URL and selected remote auth mode remain available.

The build removes stale files from `frontend/dist/chrome-extension` before emitting the new artifacts.

## Conversation workspace

The panel adapts Scout iOS's single-column conversation layout to narrow and
expanded browser widths. It follows the system light or dark appearance,
using the canonical token roles, rounded floating controls, and a restrained
canvas gradient. Guardian replies sit directly on the transcript, and user
messages use Scout's raised card treatment. The transcript scrolls separately
from the composer, with a small fade beneath the session header. Long fenced
code and tables scroll within their own keyboard-focusable regions.

The current conversation title opens the drawer. From there you can choose a
project or origin, find unfiled conversations under **All projects**, load
more results, and inspect **Thread details** for provider and model information.
**New Chat** is available from the header and drawer. Escape closes either
dialog and returns focus to its opening control.

The composer supports multiline entry. Shift+Enter adds a line, Enter submits
when sending is available, and Enter used to confirm IME text keeps composing.
Accepted completions and Guardian intervention actions appear above the
composer.

The conversation header and assistant attribution use **Guardian**, as Scout
does. The extension's existing profile response supplies the account display
name. The web app's configured Guardian nickname lives in its own browser
storage and has no read path through the current extension interface.

## Change server, change account, or disconnect

The header shows the connection status. Open **Connection settings** for the
active server, authentication method, and remote account after verification.
The account display name appears when Guardian returns one for the bound
session, with the account ID as the fallback. **Change server** opens the
connection form for the next destination. **Change account** opens remote
sign-in at the current server. **Disconnect** clears the active connection.
**Sign in again** appears in the panel when remote authorization is rejected
or expires.

These actions detach task observation and clear the displayed directory,
transcript, draft, intervention state, and accent preference. Any completion
Guardian already accepted continues on the original instance. Signing back in
to the same server and account can restore its saved thread selection. A
different account or server loads its own directory and transcript.

Disconnect and server change clear the saved profile and host grant. Account
change clears the old session. Remote sign-out attempts backend revocation
and clears the client credential even if revocation fails. Removing the
extension clears its local and session storage.

Older API-key configurations retain their saved endpoint and selected thread.
Older remote configurations retain the endpoint and account metadata and ask
for sign-in. Legacy remote tokens and thread selections lack the binding
required by the new schema. Old cleartext network URLs remain editable and
require HTTPS before the panel sends credentials.

## Hosted access

The hosted Preview uses Cloudflare Access for admission and Guardian for the
account session. ADR-051 covers this unpacked private client. The approved
hosted native handoff belongs to Scout. Browser Companion hosted access needs
its own accepted admission and account-session handoff, with an
extension-specific registration and callback if OAuth is chosen, independent
session revocation, an approved route inventory, and public-ingress proof.
See the architecture document for the source evidence and approval boundary.
[Chrome side-panel architecture](../../docs/architecture/chrome-side-panel-client.md)

## User accent colour

Open **Connection settings** and choose **Message accent**. The selected
canonical token is stored through `/api/user/profile` and rehydrates when you
reconnect to the same account, including from another authenticated browser client.

- Only user-authored message cards use the accent (border, subtle surface tint, label colour). Assistant messages remain neutral.
- Your credentials, connection URL, selected thread, and other local UI state are **not** synchronised and remain browser-local.
- If the backend cannot be reached, the accent falls back to the neutral default and chat continues normally.
- The accent is a presentation-preference token, not a CSS literal or raw colour value. No accent value is written to Chrome local or sync storage.

## Thread navigation and context

The connected side panel reads the existing account-scoped `/api/projects` and
`/api/chat/threads` surfaces through its extension-specific authenticated
adapter. It does not create a parallel thread or project store.

- Open the thread switcher to choose an existing project as the thread-directory lens. A project change reloads the directory from its first bounded page; it never moves an existing thread.
- Choose **Origin** to view a canonical conversation lineage (`codexify`, `openai`, or `anthropic`). This mirrors Guardian's main-client navigation: an origin lens owns the directory query until an explicit project is selected again. Provenance is backend-owned and is never inferred from titles or message text.
- The directory initially reads 50 threads. **Load more** requests the next backend page, appends only new thread IDs, and stops when the backend reports exhaustion. The panel does not fetch an unbounded account history when it opens.
- A selected thread remains selected even if it is outside the active page or directory lens. The compact context strip reports known project and canonical origin plus the persisted provider and model. It prefers persisted `thread_config` provider/model values, then preserves any backend overrides separately; absent configuration is shown as **Unspecified** rather than guessed.

The extension retains the canonical thread configuration fields `inferenceMode`,
`retrievalSource`, and `personaId` when returned, although this narrow surface
does not expose controls for them.

## Guardian intervention prompts

For the selected thread, the side panel projects the same bounded Guardian
approval, clarification, and blocked-intervention interpretation used by normal
Guardian Chat. A supported pending approval appears immediately above the
composer with explicit **Approve**, **Deny**, **Inspect context**, and **Tell
Guardian what to do instead** controls. Clarification or blocked states without
an actual pending approval ID offer redirection instead of presenting fake
approval actions.

Guardian remains the only approval authority. The extension reads existing
thread-run and pending-approval state, submits a decision for the exact displayed
approval ID, and then refreshes Guardian truth. It stores no authoritative
approval state and does not replay, retry, or claim that work continued after a
decision. Closing the card, changing threads, reconnecting, or pressing Enter in
the composer never approves an action.

Approval reads and decisions use the same authenticated request adapter as chat:
local mode sends only `X-API-Key`, and remote mode sends only `Authorization:
Bearer`. No Chrome permission, content script, tab/page access, browser
automation authority, or service-worker responsibility is added. Generic
command-bus and tool UI remain out of scope, and this bounded projection does not
promote the private side panel into Codexify's supported Beta surface.

## Markdown rendering

Assistant messages are rendered as safe Markdown using the same `react-markdown` + `remark-gfm` stack as the main Codexify frontend.

Supported features: paragraphs, soft and explicit line breaks, headings, bold, italics, strikethrough, ordered and unordered lists (including nested lists), inline code, fenced code blocks, blockquotes, links, horizontal rules, and GFM tables.

Raw HTML is intentionally disabled — the renderer does not execute scripts, event handlers, embedded iframes, or arbitrary HTML supplied by the model. Unsafe link protocols (`javascript:`, `data:`, etc.) are stripped. Safe external links open in a new tab with `rel="noopener noreferrer"`.

User-authored messages remain literal and are not reinterpreted as Markdown.

## Known MVP limitations

- One extension-local connection profile only.
- Remote sessions require a new login after Chrome restart or extension disable/reload/update; there is no refresh-token or silent-renewal flow.
- Manual unpacked installation and manual rebuild/reload only.
- The side panel observes task lifecycle events but renders only persisted assistant messages as final output; it does not fabricate token streaming.
- Guardian intervention state is refreshed from backend truth; the extension does not retain an approval inbox or authoritative browser-local approval record.
- Thread navigation supports existing projects, canonical origin filtering, and bounded pagination only. It does not create, edit, delete, move, or reparent projects or threads.
- Closing or reloading the side panel preserves the configured connection and selected thread, but does not persist an active task-event subscription. Reopen the selected thread to read any reply that completed while the panel was closed.
- No page awareness, selected-text capture, content scripts, screenshots, tab control, browser automation, context menus, uploads, voice, provider/model selection, retrieval/inference/persona controls, or command-bus UI.
- No full Codexify `AppShell`, workspace navigation, documents, gallery, settings application, or secondary inspector panels.
- Backend availability, exposure, TLS, authentication, provider readiness, queue health, and worker execution remain operator responsibilities.
- The private Tailscale/session mode does not establish public remote-access, cloud-provider, or release-support claims.

## Validation and manual smoke proof

Run `pnpm test:chrome-extension` and `pnpm build:chrome-extension` from
`frontend/`. The tests exercise the private connection modes, storage migration,
server and account changes, late results, task observation, and permission and
expiry failures. A loopback HTTP fixture verifies that the redirect target on
another port receives zero requests.

The Scout-inspired presentation was inspected in an ordinary Chromium 156
preview of the production assets, using deterministic conversation, directory,
connection, completion, and intervention fixtures. The preview covered 320,
400, 480, and 600 CSS pixels in both appearances. It verified scroll
containment, composer anchoring, multiline entry, and dialog focus return.
Visual references were the Scout iOS chat, transcript, and material source at
tree `2daaf3ad76b8b087447e1f0a2131e4ee7244456c` and the canonical token
registry. The Android translation guide and screenshot references were
unavailable from the checkout and advertised remote refs.

The connection-foundation build was rejected at unpacked installation by the
managed workspace Chromium policy. Live private endpoints, authenticated
accounts, and the native toolbar workflow still require an authorized browser
run. Use isolated fixtures for negative checks and avoid recording credential
values or browsing context.

For live proof, use an already healthy backend and verify in order.

1. The toolbar action opens the side panel.
2. The host prompt is limited to the configured origin.
3. The selected authentication mode succeeds without the other credential header being sent.
4. Existing projects, threads, and persisted messages load. Use the thread switcher to verify a project/origin directory lens and **Load more** when a later page is available.
5. **New Chat** creates a backend thread; with an explicit project lens, it uses that existing project association.
6. Sending persists the user message before completion acceptance.
7. **Completion accepted** remains pending until task-terminal evidence arrives.
8. The completed assistant reply is re-read from the backend transcript.
9. During a pending completion, **Cancel** requests cancellation and the panel remains pending until correlated `task.cancelled` evidence arrives.
10. A thread with a correlated pending Guardian approval shows the decision card; **Approve** or **Deny** submits exactly that displayed approval ID and refreshes the card.
11. Switching to a thread without an intervention removes the prior thread's card, while **Tell Guardian what to do instead** prefills the ordinary composer without submitting.
12. Closing and reopening the side panel restores the connection and selected thread within the same Chrome session.
13. With disposable accounts on the same server, change accounts and verify the old transcript, draft, project selection, and accent are cleared. Check that an earlier completion produces no update in the new account.
14. Switch servers and confirm the new server needs its own credential. Then verify expired credentials, denied host access, and an unreachable private endpoint. Confirm no requests reach an unauthorized destination and no hosted fallback occurs.
15. Disconnect returns to the connection form and clears the credential.

When a completion is pending, **Cancel** calls the existing task-cancellation
route for that accepted task. The panel remains observation-bound until a
correlated `task.cancelled` terminal event arrives; a successful cancel request
alone is not treated as terminal proof.
