# Chrome Side-Panel Client

## Purpose

The Chrome side-panel client is a private, unpacked Manifest V3 operator client that projects only Codexify's existing chat loop into Chrome's native side panel. It is intentionally not a narrow rendering of the normal web application and does not mount `AppShell`.

The smallest viable network is one operator-controlled Chrome profile, one configured Codexify backend origin, and that backend's existing queue/worker/provider/persistence path. The client adds no coordinator, backend route, database state, provider route, or release-support surface.

## Implementation status

The implementation lives in `frontend/chrome-extension` and builds independently to `frontend/dist/chrome-extension`. It includes the dual-mode connection form, one extension-local profile, local API-key and remote session/JWT transports, thread/message/completion adapters, correlation-bound per-task event observation, explicit task cancellation, a bounded Guardian thread-intervention projection, a side-panel chat shell, unit tests, and an installation runbook.

Historical operator proof covered unpacked installation and toolbar launch for
the original API-key-only build. The connection-foundation revision has
automated client and artifact evidence. The current workspace Chromium policy
blocked unpacked installation. See the proof surface below for the remaining
qualification gates.

## Governing architecture

This client is aligned with the following accepted ADRs:

- [ADR-001: Queue-Based Completion Acceptance Model](./adr/001-Queue-Based-Completion-Acceptance-Model.md): completion acceptance is enqueue evidence, never completion evidence.
- [ADR-002: Dual State Machine Model](./adr/002-Dual-State-Machine-Model.md): provider/runtime readiness and request execution remain separate state planes.
- [ADR-003: Message Identity vs Request Identity](./adr/003-Message-Identity-vs-Request-Identity.md): persisted message identity is distinct from per-attempt request and turn identity.
- [ADR-005: Runtime Mode and Account Boundary Invariants](./adr/005-runtime-mode-and-account-boundary-invariants.md): the client consumes the backend's current authentication/account boundary and creates no alternate identity scope.
- [ADR-038: Chat Transport Visibility and Adaptive Stream Recovery Contract](./adr/038-chat-transport-visibility-and-adaptive-stream-recovery-contract.md): task-event transport loss is visibility loss, not proof of request failure and not authority to replay.
- [ADR-051: Chrome Side-Panel Dual-Auth Client Contract](./adr/051-chrome-side-panel-dual-auth-client-contract.md): the profile selects exactly one local API-key or remote session/JWT transport; remote passwords are not stored and remote session tokens remain browser-session-scoped.

- [ADR-054: Browser Host Topology and Release Ownership](./adr/054-browser-host-topology-and-release-ownership.md) preserves the private Chrome continuity surface and the separate Browser Host topology.
- [ADR-091: Durable Chat Completion Attempt Authority](./adr/091-durable-chat-completion-attempt-authority.md) preserves Guardian's attempt-to-thread binding.
- [ADR-092: Credential Purpose and Mixed-Principal Authentication](./adr/092-credential-purpose-and-mixed-principal-authentication-boundary.md) governs account-session authority and the separate hosted Scout composition.
- [ADR-098: Public Task-Event Ingress](./adr/098-public-task-event-ingress-as-chat-completion-readback.md) limits public task observation to eligible chat completions and canonical thread access.

Related boundary references include the following.

- [ADR-039: Operator / User Access Boundary](./adr/039-operator-user-access-boundary.md): this is explicitly a private Self Operator client, not a general hosted-user access surface.
- [ADR-040: Network Profile Topology Resolution Contract](./adr/040-network-profile-topology-resolution-contract.md): the extension's single local connection record is not Codexify's deferred shared Network Profile model. It does not alter application settings, provider URLs, topology resolution, or automatic switching.

- [ADR-070: Browser Episodic Context and Recall](./adr/070-browser-episodic-context-and-recall.md) is a proposal. Its context, persistence, and recall proposals remain future work under the [browser authority contract](./browser-authority-and-context-boundary-contract.md).

ADR-051 was required when the client crossed from the original local API-key-only boundary into durable remote-session behavior. It accepts this bounded extension client path while leaving backend authentication/exposure semantics, shared Network Profile storage, chat semantics, queue behavior, and supported release claims unchanged. Silent topology selection, broader browser authority, credential sharing, or backend exposure changes remain outside this decision.

## Client/runtime topology

```mermaid
flowchart LR
    O["Self Operator"] -->|"installs unpacked build and grants one origin"| C["Chrome side-panel extension page"]
    C -->|"profile, local key, selected thread"| L["chrome.storage.local"]
    C -->|"remote session token"| S["chrome.storage.session"]
    C -->|"local: X-API-Key; remote: Bearer; chat HTTP and per-task SSE"| G["Existing Codexify backend"]
    G --> Q["Existing queue and worker"]
    Q --> P["Existing provider path"]
    Q --> D["Existing message persistence"]
    D -->|"authoritative transcript refresh"| C
    W["Disposable MV3 service worker"] -->|"openPanelOnActionClick only"| C
```

The extension page owns active React state, HTTP requests, and the task-event subscription.
The endpoint is the normalized server URL. LAN or Tailscale provides a network
path to it. The selected API-key or account-session mode supplies application
authentication. The panel verifies reachability and authenticated thread access
before showing the connection as ready. The active server and remote account
are inspectable. The backend account display name is accepted when the response
identifies the bound account. A connection failure offers retry or explicit server selection.
Inference and provider configuration remain owned by the selected instance. The service worker owns only extension lifecycle and toolbar-to-side-panel behavior. It contains no connection profile, credential, selected thread, chat state, completion identity, or event stream, so Chrome may terminate and restart it safely.

## State ownership and consistency

| State | Source of truth | Consistency / conflict policy |
|---|---|---|
| Threads and messages | Existing Codexify backend | Backend-authoritative; the client refreshes derived views. Persisted assistant output is final truth. |
| Thread intervention and approval decision | Existing Guardian agent-run and browser-approval records | Guardian-authoritative and thread-scoped. The client derives a transient presentation, submits only the exact displayed approval ID, and refreshes; it stores no approval truth and invents no continuation. |
| Completion attempt | Existing backend task/queue state | Acceptance is non-terminal. Per-task SSE is an observation plane; missing events do not rewrite task truth. |
| `taskId`, `requestId`, `turnId`, discovery URLs | Completion acceptance receipt | Preserved for the attempt; never silently replaced by a replay. |
| Backend URL, auth mode, activation ID, selected thread, verification timestamps | One extension-local record in `chrome.storage.local` | Updates are serialized across panel windows and scoped to the active ID. The saved thread is carried forward only for the same endpoint and credential scope. |
| Local API key | `chrome.storage.local` for `authMode=local` only | Operator-controlled compatibility credential; never sent in remote mode or rendered after save. |
| Remote session token and expiry | Backend session store plus `chrome.storage.session` client copy | Requires the current activation ID, exact endpoint, account ID and expiry. Chrome restart, extension disable/reload/update, logout, or Disconnect clears the client copy. |
| Accent colour preference | Backend `user_profiles.accent_color` via `/api/user/profile` | Backend-authoritative. The side panel re-reads the profile after connection, reconnect, and panel reload. No accent value is persisted in Chrome local or sync storage. A failed profile read falls back to the `default` token and does not block chat. |

Projects, origin lens, transcript, draft, intervention state, accent, and completion
observation are transient and clear when the panel leaves a server or account.
The panel aborts old client requests and subscriptions and discards late
callbacks and readbacks. Storage change notifications invalidate sibling
panels when the active connection or session is replaced. The backend retains
accepted work and persists the canonical transcript. Future pending browser
attachments must inherit this activation scope and be cleared on a switch.

## Trust boundary and threat model

### Nodes and boundaries

- **Chrome profile / host boundary:** an operator who controls the browser profile or host can inspect extension-local storage. The API key is not application-level encrypted.
- **Extension boundary:** only packaged extension code executes. There are no content scripts or remotely hosted scripts.
- **Network boundary:** the side-panel extension page connects directly to the configured backend. Browser-validated HTTPS is required for network credentials. The local API-key path permits HTTP on the same device at `localhost`, `127.0.0.1`, and `[::1]`.
- **Backend identity boundary:** the selected mode reuses either the existing local `X-API-Key` contract or the existing remote username/password-to-session contract. The backend remains authoritative for the authenticated subject, session expiry/revocation, and account scope. The extension creates no user, cookie, role, or browser-derived identity.

The MVP assumes an honest operator, an uncompromised Chrome profile, and the existing backend's authenticated exposure posture. It does not defend a credential against a compromised host/browser profile, a malicious extension with local inspection authority, a hostile TLS endpoint, or an operator who explicitly grants the wrong origin. Network intermediaries can observe HTTP metadata and plaintext when non-TLS HTTP is used.

## Credential-storage posture

The single persistent profile contains:

- `connectionId` for the active server and credential selection
- `backendBaseUrl`
- `authMode`
- `apiKey` only for local mode
- remote session user/expiry metadata without the token
- `selectedThreadId`
- `connectedAt`
- `lastVerifiedAt`

It is stored under one versioned key in `chrome.storage.local`, never `chrome.storage.sync`. Writes request the `TRUSTED_CONTEXTS` storage access level. The saved local key is held only in memory after restoration and is never rendered back into a form, debug summary, log, error, analytic event, test fixture secret, manifest, or generated build constant.

Remote mode submits the username and password only to `POST /api/auth/login`. The password remains form/request-local and is never stored. The returned opaque token, user ID, and expiry are bound to the normalized endpoint and activation ID in `chrome.storage.session` at `TRUSTED_CONTEXTS`. The persistent profile carries the non-secret binding metadata. Chrome documents session storage as in-memory, cleared on browser restart or extension disable/reload/update, and not exposed to content scripts by default.

The v3 profile migrates valid v1 and v2 API-key records with the original
selection. The migration retains v2 remote endpoint and account metadata and
requires fresh authorization. The earlier session record lacks an endpoint
binding, and the earlier remote thread selection could have been inherited
from a different account. Existing cleartext network addresses remain
editable and fail validation before any connection dispatch.

**Disconnect** closes the active event subscription, best-effort revokes a remote session through `POST /api/auth/logout`, removes persistent and session-scoped credential state, clears local chat state, and removes the granted backend-origin permission. Local clearing still completes when the remote runtime cannot receive logout. Removing the extension also clears its storage.

This posture is intentionally modest: extension storage provides scope and lifecycle boundaries, not secret encryption. A future requirement for hardware-backed credentials, refresh tokens, multiple simultaneous users, delegated authority, or synced connection material would require a separate authentication design and ADR.

## Exact permission posture

Required manifest permissions:

- `sidePanel`
- `storage`

Optional, not install-time-granted host declarations:

- `http://*/*`
- `https://*/*`

Those declarations allow the extension to ask for an HTTP(S) origin at runtime. On **Save and connect**, the panel derives a single Chrome match pattern from
the endpoint's scheme, hostname, and explicit port, including 80 or 443 when
implicit in the URL. It requests the grant directly from the submit gesture
and verifies authenticated chat access before activating the connection. Chrome
host permissions ignore the path. JSON, login, logout, probes, and task events
all recheck the grant, omit browser cookies, and reject redirects. The request
adapter also enforces the exact network origin and configured base path.
Backend-provided discovery URLs cannot trigger a new grant.

There are no required `host_permissions`, content scripts, or permissions for `tabs`, `activeTab`, `scripting`, `debugger`, `webRequest`, cookies, downloads, clipboard, page capture, or browser automation. The extension does not inspect or mutate the active page.

This follows Chrome's documented [optional permissions](https://developer.chrome.com/docs/extensions/reference/api/permissions), [match-pattern](https://developer.chrome.com/docs/extensions/develop/concepts/match-patterns), and [cross-origin extension request](https://developer.chrome.com/docs/extensions/develop/concepts/network-requests) contracts.

## Event ownership and lifecycle

The side-panel page creates the authenticated per-task SSE transport after completion acceptance. The extension owns its task-event fetch so each reconnect enforces the same permission, destination, TLS, and redirect policy as its JSON requests. It preserves `Last-Event-ID`, heartbeat and bounded reconnect behavior, and correlation against the accepted receipt.

The observable sequence is:

1. `dispatching`: persist the user message.
2. `awaiting_ack`: completion receipt accepted; work remains pending.
3. `awaiting_model`: worker/task progress observed.
4. `connection_lost`: the observation plane is disconnected; no failure or replay is inferred.
5. `completed`, `failed_retryable`, or `cancelled`: terminal task evidence.
6. On completion only, refresh persisted messages and render the stored assistant reply.

Relevant active-task lifecycle evidence also refreshes the selected thread's
derived intervention projection. The refresh does not create another completion,
replay work, or infer approval from elapsed time or model text.

The client imports canonical `CHAT_REQUEST_STATES` instead of inventing parallel runtime tokens. `connection_lost` is an extension transport-view state, deliberately not the server-side `orphaned` request state.

The MV3 service worker uses `chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true })`. Chrome's [side-panel contract](https://developer.chrome.com/docs/extensions/reference/api/sidePanel) defines that action behavior, while Chrome's [service-worker lifecycle](https://developer.chrome.com/docs/extensions/develop/concepts/service-workers/lifecycle) requires the worker to tolerate termination rather than own long-running chat state.

## Existing backend contracts reused

The extension changes no routes and uses these current contracts directly:

- `GET /ping` for a reachability-only probe.
- `POST /api/auth/login` for remote username/password session establishment.
- `POST /api/auth/logout` for remote session revocation.
- `GET /api/user/profile` and `PATCH /api/user/profile` for the account-scoped accent colour preference.
- `GET /api/chat/threads` and `POST /api/chat/threads` for persisted thread listing/creation.
- `GET /api/chat/{threadId}/messages` and `POST /api/chat/{threadId}/messages` for authoritative transcript reads and user-message persistence.
- `GET /api/chat/{threadId}/agent-runs` plus `GET /api/browser/approvals?status_value=PENDING` for the selected thread's derived intervention presentation.
- `POST /api/browser/approvals/{approvalId}/approve` and `POST /api/browser/approvals/{approvalId}/deny` for one explicit decision bound to the exact displayed pending approval.
- `POST /api/chat/{threadId}/complete` with a generated `turn_id`, `X-Request-ID`, and an existing optional `browser_context` API-adapter field. The panel has no capture or attachment control in this slice. A later task must verify the mounted backend contract and explicitly authorize capture and per-attempt submission.
- `GET /api/tasks/{taskId}/events` with the selected local API-key or remote Bearer credential for attempt lifecycle observation.
- Completion receipt fields `task_id`, `thread_id`, `turn_id`, `acceptance_status`, `acceptance_warnings`, `messages_url`, and `trace_url`.

Shared reuse is deliberately bounded:

- `frontend/src/theme/index.ts` supplies canonical design custom properties.
- `frontend/src/contracts/runtimeTokens.ts` supplies canonical chat-request tokens.
- `codexifyExtensionApi.ts` implements the extension's permission- and redirect-checked task-event reader. The web application keeps its own transport.

`runtimeConfig.ts`, `api.ts`, and `useLiveEvents.ts` are not imported because their current interfaces own normal-web/Tauri environment resolution, Axios/auth-shell behavior, browser `sessionStorage`, session-spine state, or application-global event coordination. `codexifyExtensionApi.ts` is therefore a contract-equivalent fetch adapter that preserves the same local-versus-remote header rule without importing application navigation or provider state. The shared intervention interpreter contains no application-shell or authentication behavior.

The transport-neutral interpretation module at
`frontend/src/features/chat/approvals/threadIntervention.ts` is shared with
normal Guardian Chat. It classifies actionable run states, correlates only
pending Guardian approvals, and derives the presentation and redirection prompt.
It owns no transport, authentication, React state, browser storage, or approval
authority. Each client keeps surface-specific rendering while consuming this one
semantic seam.

## Hosted authentication prerequisite

`guardian/routes/auth.py` issues and stores a purpose-bound Guardian
`account_session` after canonical account login. The private extension uses
that path on an explicitly configured private endpoint that enables remote
auth. The hosted Preview has an additional Cloudflare Access admission
boundary. The [Scout handoff decision](../../mobile/scout-ios/SCOUT_ACCOUNT_HANDOFF_DECISION.md)
and [October 4 continuity proof](../../mobile/scout-ios/SCOUT_LIVE_CONTINUITY_2026-10-04.md)
authorize and exercise a registered native OAuth/S256 handoff with a fixed
callback, an independent Guardian session, and a signed Access assertion.
The Scout-only adapter in `guardian/core/scout_account_transport.py` validates
the Preview host, mode and assertion and limits account-header normalization to
Scout's route inventory. The extension also uses account profile preferences
and browser approvals, which are outside that adapter's inventory. ADR-098
limits task readback to authorized chat completions. The
[ingress proof](./proofs/runtime/2026-09-29-task-event-sse-authorization-proof.md)
and ADR-098 retain the public qualification gate.

A hosted extension prerequisite is an approved client-specific composition for
Access admission and Guardian account-session issuance, storage, expiry, and
revocation, with a dedicated registration and fixed callback if OAuth is
selected. Define and qualify the extension's precise route inventory, including
the chat task readback boundary and the disposition of preferences and approvals.
Use dedicated proof of mixed-credential rejection and edge behavior. Record
the approved scope in `docs/architecture/adr/051-chrome-side-panel-dual-auth-client-contract.md`
and `docs/architecture/adr/adr-index.md`. Any extension-specific credential
transport authorization also requires reconciliation in
`docs/architecture/adr/092-credential-purpose-and-mixed-principal-authentication-boundary.md`.
Page observation requires its own ADR-051 amendment and reconciliation in
`docs/architecture/browser-authority-and-context-boundary-contract.md`.

## Private macOS Safari client

The operator accepted the desktop-only amendment to ADR-051 on 2026-11-28. The manually installed macOS target shares the popup, API client and conversation UI. A private build pins one operator-selected HTTPS origin, declares a single optional HTTPS host and sets an exact-origin connection policy. An unconfigured build has no host or connection authority. The Chrome and Scout targets retain their separate manifests and credential policies.

The desktop client requires an explicit per-site grant, trusted session storage and a Guardian account session from the canonical login route. Protected requests bind to the active account, endpoint, connection activation and expiry. The application checks the effective HTTPS port even where the browser grants access by hostname. Disconnect retires the activation before logout and verifies removal of the host grant. Safari Settings can complete removal if the grant persists. On reopening the client reads the saved attempt IDs from trusted session storage and reconciles them with Guardian’s thread task receipts. It checks the linked assistant message before displaying completion. The native custody and permission prerequisites passed for a temporary installation in Safari 27.2. The proof receipt tracks authenticated conversation qualification separately. Release posture remains HOLD. [Qualification receipt](./proofs/browser-companion/2026-11-28-macos-safari-private-session.md)

## Design and parity references

| Reference | Source and revision |
|---|---|
| Scout iOS implementation | `mobile/scout-ios/` at repository baseline `784bbc3688c78042bd5501772b6a068f3000597d`, tree `2daaf3ad76b8b087447e1f0a2131e4ee7244456c` as last changed by `2ebf80b3f6931a782542ca98f276c3207a5cbbd2`. `Scout/Views/GuardianChatView.swift`, `ScoutTranscriptView.swift`, `ScoutVisualStyle.swift`, and `GuardianStylePreview.swift` are the visible reference source. |
| Canonical design tokens | `design-system/codexify.tokens.json` at `0d2716d848bdbd45f87f3fcc871a39e9971515ad` and generated iOS values in `mobile/scout-ios/Scout/Views/Generated/CodexifyDesignTokens.swift` at the same repository baseline. |
| Frozen Android parity baseline | The [November 18 dev log](../DEV_LOG/2026-11-18/Dev%20Log%20-%202026-11-18.md) records commit `e1b2961cf` and iOS tree `2daaf3ad`. The commit and its exact file path were unavailable from the checkout and advertised GitHub refs. The recorded iOS tree matches the available source. |
| Android mobile guide and reference screenshots | The [November 19 dev log](../DEV_LOG/2026-11-19/Dev%20Log%20-%202026-11-19.md) records the Android feature refs, and the [November 20 dev log](../DEV_LOG/2026-11-20/Dev%20Log%20-%202026-11-20.md) identifies `mobile/scout-android/design/reference/scout-ios-2026-11-19/`. The refs, guide revision and screenshot files were unavailable. The current iOS tree contains a SwiftUI preview and brand image assets. |

## Release-truth boundary

`docs/architecture/00-current-state.md` remains unchanged. Local Docker Compose remains the supported runtime path, and this private client does not widen the beta claim to browser extensions, remote instances, Tailscale, hosted access, cloud providers, or the Chrome Web Store. ADR-051 authorizes a bounded internal client contract, not release support.

An installable build proves only that the extension artifacts exist. Unit tests prove only focused client behavior. A live unpacked run proves only the backend URL class and runtime exercised in that run.

## Invariants

- Existing backend authentication, exposure, queue, worker, retry, provider, persistence, identity, and event semantics remain unchanged.
- HTTP acceptance is never labeled completion.
- Missing progress is never labeled failure.
- Timed-out, disconnected, or orphaned work is never automatically replayed.
- Persisted assistant messages, not event payloads, are the final transcript.
- The local API key, remote username/password, session token, and backend origin are runtime input, never build input.
- Local and remote credentials are mutually exclusive on every protected request.
- Guardian remains the only approval authority; the extension stores no authoritative approval state and cannot manufacture an approval ID.
- Hiding, navigating, reconnecting, rerendering, or submitting the composer never approves an action.
- Approval acceptance is not evidence that execution resumed; the client does not add replay, retry, or continuation semantics.
- Remote passwords are never stored; remote session tokens are never written to `chrome.storage.local` or Sync.
- The full `AppShell` and normal web navigation are absent.
- No active-page or browser-control authority exists.
- The normal frontend build remains independent.

## Proof surface

Automated proof:

- URL/profile/storage/permission unit tests.
- Side-panel first-run, connected-shell, empty-submit, acceptance/terminal, transcript-refresh, and disconnect tests.
- Shared intervention classification/correlation tests plus side-panel thread hydration, thread switching, exact approve/deny, busy-state, redirection, and lifecycle-refresh tests.
- Local approval reads/decisions send only `X-API-Key`; remote approval reads/decisions send only Bearer auth.
- Independent Vite production build.
- Generated-manifest and artifact inspection.
- Existing frontend tests and diff hygiene.

Chromium 156.0.8078.79 rejected the current unpacked build with
“Loading of unpacked extensions is disabled by the administrator.” This proves
the workspace installation attempt reached browser policy. It leaves the
native side panel and every live endpoint workflow unverified for this revision.
A Node HTTP fixture independently proved zero redirect-target requests on a
different loopback port. The React and API tests use synthetic accounts,
credentials, and transport fixtures.

Manual live proof still required for a specific environment.

- Chrome accepts `frontend/dist/chrome-extension` through **Load unpacked**.
- The toolbar action opens the side panel.
- Chrome prompts for only the configured backend origin.
- Local mode verifies with `X-API-Key`; remote mode logs in with a provisioned Codexify account and verifies with Bearer auth, never both.
- A live backend lists/creates threads, persists a message, accepts and executes a completion, emits terminal evidence, and returns the persisted assistant reply.
- Side-panel reload restores the profile and selected thread.
- Remote Disconnect attempts server-side revocation and clears the session-scoped token even if revocation cannot be delivered.
- Disposable-account switches, server changes, expired credentials, denied permissions, unreachable private endpoints, and zero unauthorized network dispatch are verified on a permitted Chrome profile. No hosted fallback occurs.

## Non-goals and deferred features

Not implemented: a generic approvals inbox, command-bus or arbitrary tool UI, page awareness, selection capture, content scripts, page summarization, screenshots, tabs, form filling, browser automation, context menus, document upload, Workspace/Shelf/Scratchpad/Inspector, voice, provider/model/profile selectors, persona editing, Web Store packaging, automatic updates, hosted-auth redesign, backend changes, or release-support expansion.

Deferred deliberately:

- persistence/resubscription for an in-flight task across side-panel teardown;
- multiple connection profiles or a shared ADR-040 Network Profile resolver;
- refresh tokens, silent renewal, or stronger credential protection;
- signed/distributed packaging and update policy;
- live Chrome/backend proof receipts for each tested topology.

## Remaining implementation order

1. Qualify the private Chrome workflows on an authorized browser and disposable
   loopback, LAN HTTPS, and Tailscale HTTPS instances, including account and
   server isolation while observation is active.
2. Resolve the hosted client admission and account handoff decision before
   implementing or testing hosted access. Recover the Android visual references
   before the Chrome mobile-style parity slice. These workstreams can proceed
   independently after the private connection foundation.
3. Finish Chrome conversation presentation and reopen reconciliation using
   canonical transcripts and accepted-attempt readback. Qualify navigation,
   Guardian nickname, deep links to the selected instance, and light and dark
   presentation.
4. Inspect the current Apple SDK and official Safari Web Extension contracts,
   select a viable iPhone/iPad presentation and containing app, then implement
   a narrow adapter over proven shared client behavior. Qualify installation,
   lifecycle, account isolation, and transcript recovery on supported devices.
5. After page-authority approval, implement explicit attach, preview and
   removal with consent and persisted-context boundaries. Verify the YouTube
   continuity workflow on both surfaces. Add voice only for an approved,
   available Guardian capability with separate microphone consent.
6. Complete each platform's hosted, LAN, Tailscale, responsive, packaging,
   installation, page-consent, and applicable voice proof before campaign
   closeout.

## Accent-colour preference

The side panel includes a compact accent-colour selector in the connected header. The selected accent token is stored in the Codexify backend (`user_profiles.accent_color`) through `PATCH /api/user/profile` and rehydrated from `GET /api/user/profile` after connection, panel reload, and reconnect. Chrome local and sync storage are never used for accent persistence. A failed profile read falls back to the neutral `default` token and does not block chat.

Only user-authored message cards consume the accent token (border, subtle surface tint, label colour). Assistant-message styling remains unchanged. The accent is a presentation-preference token, not a CSS literal, gradient, or raw hex value. The exact rendered shade may evolve while the stable token name remains the same.

No other UI/session state is synchronised in this slice. Selected thread, drafts, scroll position, composer text, sidebar width, connection URL, API keys, and session tokens remain local to the extension.
