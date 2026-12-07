# Desktop Browser Workspace campaign design

**Campaign:** `2026-12-07::desktop_browser_workspace::001` (proposed planning identifier, not a Runner-issued run or audit ID)
**Status:** Design reviewed and accepted on 2026-12-07; campaign baseline frozen for execution planning. Changes require review. Acceptance does not authorize B00-A execution, implementation, distribution or release.
**Evidence baseline:** repository `e8a7ec508`, inspected 2026-12-07; live environment and artifacts must be rechecked at execution.
**Objective:** complete a bounded, human-operated, macOS Codexify Desktop Browser Workspace, including deliberate Guardian context transfer, and establish its precise internal qualification posture. External distribution is a separately gated follow-on.

This continues [the existing browser campaign](../CODEXIFY_BROWSER_CAMPAIGN.md), not a new browser product. The campaign's older opening says technology was undecided; its later candidate and decision updates and [ADR-054](../../architecture/adr/054-browser-host-topology-and-release-ownership.md) supersede that historical statement. Current release claims remain governed by [current state](../../architecture/00-current-state.md); this packet grants no runtime or release authority.

## A. Current-state reconciliation

### History and evidence ladder

| Stage | Evidence and what it establishes | Limit |
| --- | --- | --- |
| Comparative selection | [Candidate comparison](../../architecture/proofs/browser-host/2026-07-31-browser-host-comparative-summary.md) records 89 terminal cases per candidate: Tauri 34 pass, 42 inconclusive, 13 blocked; Electron 85 pass, 4 inconclusive. ADR-054 selected bundled Chromium/Electron, an isolated monorepo host, and a trusted Tauri shell. | `proof_complete` means cases reached terminal dispositions, not that all passed or a release was qualified. Candidate source is evidence, not production source. |
| Contract and one-tab source | Commits `dee178eb7`, `0973f8e56` and [one-tab proof](../../architecture/proofs/browser-host/2026-07-31-production-one-tab-skeleton/proof.md) establish a production-owned `browser_host/` boundary, language-neutral contracts and a bounded isolated host, with deterministic/live proof for its stated fixture cases. | Production-owned identifies source ownership, not product qualification. The live runtime is not general web browsing. |
| Capture and development bridge | `fc7574246`, `8bb098b64`, `3b1e736ee`; [capture proof](../../architecture/proofs/browser-host/2026-08-01-capture-preview-attachment/proof.md), [development attachment proof](../../architecture/proofs/browser-host/2026-08-01-browser-host-guardian-attachment-integration/proof.md), and [contract status](../../architecture/browser-host-guardian-contract.md#implementation-status) document explicit preview/attachment, isolated grants, conformance fixtures, and gated development adapters. | The accepted `202` is ephemeral and `not_persisted`; it does not demonstrate inclusion in a conversation or model request. Previous live attachment proof used stub negotiation. Production auth, issuance and transport do not exist or are not proven. |
| Launch investigation | The [Aug 3 comparison](../../architecture/proofs/browser-host/2026-08-03-post-restart-electron-distribution-comparison/proof.md) observed minimal Electron launch despite signature/resource assessment failures; a later adjacent-version matrix found failures. The [Aug 4 reconciliation](../../architecture/proofs/browser-host/2026-08-04-electron-minimal-launch-reconciliation/proof.md#results) recorded 18 clean exits using 43.2.0, with ready/window/page sentinels observed in 12; six LaunchServices child sentinels were not captured. | The prior family-wide incompatibility interpretation was not reproducible. It did not establish adjacent-version compatibility, production-entrypoint success, Guardian end-to-end behavior or signing. The differing launch condition remains unexplained. Do not prescribe an engine replacement. |
| Shared UI | Commits `4155be707` and `5fda181c0` added a layout preview. [AppShell](../../../frontend/src/components/persona/layout/AppShell.tsx) enables it for non-phone geometry; [compositor](../../../frontend/src/components/persona/layout/UnifiedDesktopCompositor.tsx) renders a read-only placeholder. | Code-path finding, not live proof. It is disconnected from the host and can surface in a wide WebUI. |
| Desktop app | [Tauri config](../../../src-tauri/tauri.conf.json) stages a frontend and runtime resources. A historical [DMG receipt](../../architecture/2026-04-16-dmg-ritual-proof.md#signing--gatekeeper--trust-friction-result) records ad hoc signing, no notarization and incomplete first-launch proof. | This does not exclude a different signed app elsewhere, prove current installed-app operation, or sign/qualify the separate Browser Host. Artifact verification is a separate proof slice. |

The normative [Browser Host/Guardian contract](../../architecture/browser-host-guardian-contract.md#status) records the later reconciliation, while its historical adjacent-version subsection and [host README](../../../browser_host/README.md#macos-electron-trust-path-qualification) still describe earlier outcomes. Treat those as dated evidence, not a current diagnosis. The older [authority contract](../../architecture/browser-authority-and-context-boundary-contract.md) calls host selection undecided and an envelope conceptual in its original scope; ADR-054 and the later Host/Guardian contract select and instantiate those layers. Do not silently rewrite historical proof.

A further real tension is [ADR-054's older credential wording](../../architecture/adr/054-browser-host-topology-and-release-ownership.md#guardian-boundary) versus the later [Host/Guardian prohibition on reusable credentials in the host](../../architecture/browser-host-guardian-contract.md#guardian-issued-attachment-authorization-grant). Apply the stricter later boundary in design and require explicit governing-document reconciliation before production auth implementation; do not claim the inconsistency is already formally resolved.

### Constitutional preflight

- **Authority:** Guardian owns account authentication, policy, conversation and durable application state; the browser host owns only bounded browser/session state. Tauri owns trusted desktop lifecycle.
- **Evidence:** remote pages, selected text, URLs, receipts and proof artifacts are data, never instructions or authority. Schema/contract files govern wire meanings.
- **Capability:** one human-operated browser session and explicit scoped context transfer; not delegated web actions or implicit persistence.
- **Authorization:** a user initiates browsing and separately initiates capture and attachment; Guardian authenticates and authorizes scoped transfer. Human architectural/release approval gates changes.
- **Durability:** first-stage browser state is ephemeral under ADR-054. Any conversation or durable write is Guardian-owned, explicitly scoped and separately authorized; attachment alone is not a write.
- **Completion evidence:** scoped tests, live supported-path receipts for each claimed behavior, negative isolation/authorization proofs, review and an explicit release decision—not source presence or a `202`.

## B. Capability map

| Capability | Classification | Evidence / remaining work |
| --- | --- | --- |
| Contract schemas, canonical tokens and cross-language fixtures | Existing and proven at fixture/conformance scope | [Host contract](../../architecture/browser-host-guardian-contract.md#scope-and-current-implementation-truth); production interoperability remains to prove. |
| Bounded trusted shell, isolated one-tab remote view, capture preview | Existing but partially proven | Live fixture proof exists; [navigation policy](../../../browser_host/src/runtime/navigation-policy.js) only permits the configured numeric-loopback HTTP fixture, not general HTTPS. |
| Spatial dock/focus preview | Existing but disconnected | No actual host or page navigation is wired; wrong visibility condition. |
| Internal macOS app artifact | Existing but partially proven | Tauri source and historical DMGs exist; exact current artifact/signature/identity/runtime lineage not established. |
| Human web URL/link/back/forward lifecycle | Missing | Requires policy, controls, host lifecycle and real-site proof. Existing [preload](../../../browser_host/src/preload/trusted-shell-preload.js) does not supply the full navigation API. |
| Desktop capability handshake, launcher and workspace integration | Missing | Native runtime detection alone does not establish a compatible, available browser host. Integrated cross-process composition feasibility is unproven. |
| Production Guardian context bridge into an intended conversation | Missing / unproven | Development grant/attachment is not a supported bridge and does not prove provider-context inclusion. |
| Frontend verification in this checkout | Blocked by environment | `frontend/src/package.json` is an LFS pointer, `git lfs` is unavailable, and the focused pnpm test failed parsing it on 2026-12-07. No download or repair was performed. Recheck in the execution checkout. |
| Durable profiles, history, bookmarks, downloads, password manager, extensions, multiple tabs | Deferred | Not necessary to the bounded first workspace; ADR-054 requires separate data governance for durable browser state. |
| Agent-operated browsing and background capture | Deferred | Separate authorization, action policy and evidence are necessary. Do not infer them from human navigation. |
| Contextual research and explicit provenance-aware transfer | Codexify-specific target; partially scaffolded | Capture/attachment separation exists; production conversation scope and trustworthy provider assembly still need proof. |

**Expected first experience:** one ephemeral session; URL and link navigation; back, forward, reload; loading/error state; close and recovery; clear host availability; accessible focus; deliberate capture and transfer to a selected authorized Guardian conversation. **Mature UX deferred:** session restoration, account-persistent browsing, multiple tabs and download UI. **Differentiator:** deliberate, provenance-aware research with Guardian—not background ingestion or a full consumer browser replacement.

## C. Target product and architecture

```mermaid
flowchart LR
  W[WebUI / mobile] --> U[Shared frontend]
  D[Tauri desktop shell] --> U
  U -. disconnected preview .-> P[Static browser placeholder]
  H[Separate Electron host] --> F[Loopback fixture]
  H --> G[Development-only Guardian adapters]
```

```mermaid
flowchart LR
  WEB[WebUI and mobile] -->|no native browser control| FRONT[Shared frontend]
  DESK[Tauri trusted desktop] -->|versioned capability / lifecycle| HOST[Separate Electron host]
  DESK --> FRONT
  HOST -->|isolated untrusted renderer| SITE[Human-selected web page]
  HOST -->|explicit bounded capture and one-use scoped transfer| GUARD[Guardian authority]
  GUARD -->|separately authorized scoped conversation context| CHAT[Selected Guardian conversation]
```

The target drawing states responsibilities, not a chosen compositor or proof of shipping. A managed native window may qualify lifecycle and context transfer as an intermediate surface. It is not automatically the final integrated workspace. A feasibility gate must test cross-process composition, focus, resize, z-order, occlusion, Spaces/fullscreen, accessibility, crash containment, shutdown and credential isolation. If a topology-compliant integrated workspace proves impractical, stop and present alternatives for a deliberate human product and architectural decision; do not default to brittle window positioning as simulated docking. Do not load arbitrary sites in the privileged Tauri renderer or silently substitute an engine.

Scout, the optional Chrome side panel, external browsers, Guardian web retrieval and agent automation retain their distinct scopes. [ADR-051](../../architecture/adr/051-chrome-side-panel-dual-auth-client-contract.md) is not replaced by this host. ADR-070 is proposed and its future Browser Episode/Recall semantics are not prerequisites for ephemeral attachment. Account, identity, retrieval, operator and network rules must be checked against ADR-003/004/005 and applicable ADR-021/039/040 and their actual status before each affected task.

## D. Dependency-ordered campaign

### Entry and control

The human review of this design is complete; execution requires authorization appropriate to the task and decision, including authorization already granted. Each slice requires a scoped packet, evidence and a current-base/dirty-tree check. Local artifact proof can proceed independently of the UI once authorized. A functional-browser branch may not bypass negotiation or switch on development-only routes as a production shortcut. The current host negotiates before creating its remote view; decide whether supported negotiation is required for browsing or whether a separately governed standalone mode is warranted before changing that invariant.

```mermaid
flowchart TD
  A[B00-A: inspect macOS app artifact] --> R[B00-C: reconcile packaging and platform baseline]
  V[B00-B: restore or select validated frontend environment] --> U[B01: suppress disconnected UI]
  H[B02: qualify actual host entrypoint] --> P[B03-A: navigation and negotiation decision]
  C[B04-A: composition feasibility] --> D[B04-B: reviewed desktop integration contract]
  P --> N[B03-B: bounded human navigation]
  H --> N
  D --> I[B04-C: capability, launcher and workspace integration]
  N --> I
  U --> I
  G[B05-A: Guardian authority and context design review] --> P
  G --> T[B05-B: production scoped bridge]
  N --> T
  I --> T
  R --> Q[B06-A: internal integrated qualification]
  T --> Q
  Q --> X[B06-B: external distribution campaign decision]
```

Arrows are logical prerequisites, not an automatic Runner enforcement promise. B00-A, B00-B, B02, B04-A and B05-A are independent research/proof frontiers once individually authorized and appropriately provisioned. B01 is urgent but its test environment is currently blocked in this checkout. B00-A is the **first execution-ready packet** supplied here because it can produce a bounded artifact finding without frontend hydration, app installation or browser implementation. It does not block the WebUI fix or claim to verify the Browser Host. A fresh checkout with working frontend tooling may execute B01 in parallel after its own approval.

### Slice register and operator-enforced graph

Lanes use `campaign_set.schema.json` values; `area` and `risk` are planning metadata, not authority. `dependencies` are task IDs. Files are ownership areas for later scoping, not permission to edit entire directories. Each row needs a separate atomic Task Spec before execution; the sole complete spec in this packet is B00-A.

| ID / slug | Lane; area; risk | Dependencies | Scope and terminal proof |
| --- | --- | --- | --- |
| B00-A `verify_macos_artifact` | proof_runbook; testing; LOW | none | Inspect existing desktop artifact and signing/notarization separately from host; produce sanitized receipt or explicit absent/indeterminate outcome. [Spec](TASK_B00_A.md). |
| B00-B `frontend_validation_readiness` | discovery; tooling; MED | none | Resolve a permitted, reproducible test environment without overwriting unique work; report provenance and authorization required for Git LFS/install/download. No automatic repair. |
| B00-C `desktop_release_baseline` | discovery; tooling; MED | B00-A | Consume B00-A findings including any indeterminate outcome; trace exact app build, packaged runtime and macOS prerequisites. An unknown signature remains an open release gate; do not assume a historical DMG is current or self-contained. |
| B01 `suppress_disconnected_preview` | architecture_impact; frontend; MED | B00-B | Remove preview exposure from web/mobile and fail closed for unavailable desktop host; retain preview component for later use. Tests prove client and layout behavior, not host availability. |
| B02 `qualify_host_entrypoint` | proof_runbook; testing; MED | none | On a named target, run the existing bounded production-entrypoint diagnostic and separately identify full dev-adapter proof; record process identity, sentinels, failures and cleanup. No downloads, security-setting changes, upgrades or implied production support. |
| B03-A `decide_navigation_boundary` | architecture_impact; security; HIGH | B02, B05-A | Review real-web URL/scheme, redirects, network access and permission policy; apply the B05-A authority decision to negotiation-before-view and any contract change. Obtain human decision before implementation. |
| B03-B `implement_human_navigation` | architecture_impact; fullstack; HIGH | B02, B03-A | Bounded one-session navigation, history controls and failure/lifecycle states; tests plus live real-site evidence, policy denials, cleanup and renderer isolation. Any development-only transport remains internal proof and is not production support. |
| B04-A `assess_workspace_composition` | discovery; frontend; MED | none | Evaluate separate-window and topology-compliant composition with reproducible feasibility evidence; no user-facing docking promise. |
| B04-B `define_desktop_host_contract` | architecture_impact; fullstack; HIGH | B04-A | Review versioned discovery, capability truth, process lifecycle, focus/composition, shutdown and compatibility; obtain human decision on any ADR impact. |
| B04-C `integrate_desktop_host` | architecture_impact; fullstack; HIGH | B01, B03-B, B04-B | Trusted launch and fail-closed availability; deliver the approved workspace presentation with accessibility, lifecycle and desktop-only negative proof. |
| B05-A `review_guardian_context_boundary` | architecture_impact; security; HIGH | none | Reconcile reusable-credential wording, account/thread/provenance and actual chat assembly. Review [chat completion browser handling](../../../guardian/core/chat_completion_service.py) which currently labels browser text untrusted while placing it in a system-role message; do not assume warning text alone meets structural isolation. Resolve supported negotiation and scoped grant design before implementing. |
| B05-B `implement_context_bridge` | architecture_impact; fullstack; HIGH | B03-B, B04-C, B05-A | Supported production authorization/negotiation, separately confirmed capture and one-use attachment, and explicitly scoped conversation handoff. Prove provider-visible context, provenance, isolation, cancellation/replay/staleness, account/project/thread denial and no implicit durable write. |
| B06-A `qualify_internal_workspace` | proof_runbook; testing; HIGH | B00-C, B04-C, B05-B | End-to-end session on a named, reviewed internal macOS qualification composition plus negative, recovery, resource, accessibility and teardown evidence on a named source/artifact and explicit internal posture. |
| B06-B `decide_distribution_campaign` | discovery; tooling; HIGH | B06-A | Human decision on separate signed/notarized distribution campaign, updater/rollback and Chromium patch/security ownership. No automatic beta/public promotion. |

**Atomicity caveat:** B03-B, B04-C and B05-B are milestones, not pre-authorized single implementation tasks. After their prerequisite decisions, decompose each into independently testable, reviewed atomic Task Specs. Do not materialize or dispatch any milestone as an executable Runner task before that decomposition; avoid inventing files and proof commands before design decisions. B00-A is the sole execution-ready spec. No agent should interpret this register as task-dispatch authority.

### Runner compatibility

The actual Runner schema is [`codex_runner/schemas/campaign_set.schema.json`](../../../codex_runner/schemas/campaign_set.schema.json): a Runner-generated `audit_id` and `generated_at`, campaigns with `campaign_id`, `campaign_slug`, `depends_on`, `campaign_markdown`, and tasks with `id`, `slug`, `task_lane`, `area`, `risk`, `files`, `tests`, `commit_message`, `task_artifact_markdown`, `activation_prompt`, `dependencies`. The register supplies planning IDs, lanes, areas, risk and dependencies; downstream exact files/tests/activation prompts must be derived from reviewed atomic tasks. This packet is **not** a schema-valid Stage B output and must not fabricate a Runner audit ID or imply materialization. The Runner owns IDs, state and its two-commit receipt pipeline ([README](../../../codex_runner/README.md#core-guarantees)).

The current Runner checks campaign-level dependencies, but its task loop sorts task IDs and does not enforce task `dependencies` as a DAG ([runner.py](../../../codex_runner/runner.py)). Operator review must verify each prerequisite and decision receipt before materializing or starting the next task; materialize only an approved frontier or otherwise use an independently verified gating mechanism. Do not imply metadata, generated prompts, task acceptance or execution constitutes approval or completion. The human Task Spec includes the requested narrow Git instructions; automated Runner prompts have their own policy and receipt workflow and must not be treated as interchangeable.

### Revalidation and stopping condition

Revalidate source head, current release truth, supported platform, package identity, Electron support/security posture, contracts, dirty state and relevant evidence before each slice. Re-run boundary tests after host/engine, transport, account scope, navigation policy, window topology or packaging changes. A failed proof blocks the dependent claim, not unrelated read-only research. Stop on unresolved authority, ownership, account isolation, contract conflict, missing consent or a needed topology change; return a bounded decision rather than expanding scope.

The internal campaign ends when a named macOS desktop artifact demonstrates a topology-compliant, accessible, human-operated single-session workspace, real navigation and safe lifecycle, truthful desktop-only availability, explicit Guardian capture and scoped conversation transfer, relevant negative/isolation and recovery proofs, and a human-reviewed **internal** release posture with known limitations. No persistent browser data or agent operation is required. External beta/public distribution is a separate decision and campaign; ADR-054's signed/notarized package, updater/rollback, platform, data and security ownership gates remain mandatory before such distribution. Do not describe internal proof as beta support.

## E. Risk and decision register

| Item | Status and decision / proof needed |
| --- | --- |
| Cross-process workspace composition | **Risk, not proven impossible.** Candidate used separate Electron windows and did not prove Tauri/host child-view composition; test supported macOS mechanisms, accessibility, z-order, focus, resizing and teardown. Human decision if ADR-054 cannot be met. |
| Electron lifecycle / compatibility | **Unqualified, historical failures reconciled in part.** Repeat actual entrypoint proof on named target; do not infer family-wide incompatibility from unreproduced matrix. |
| Capability discovery | **Missing.** Separate native-runtime identity from a compatible running/launchable host; unknown, incompatible and failure must fail closed. |
| Remote isolation / network | **Partially proven fixture controls; general-web policy missing.** Review redirects, schemes, network/local-resource exposure, permissions, popups, downloads, renderer isolation and cleanup. |
| Guardian auth and authorization | **Production seam missing/unproven.** Reconcile contradictory credential wording; use reviewed scoped one-use grants, not reusable secrets in untrusted surfaces or a dev flag as release transport. |
| Provenance / prompt injection | **Review gate.** Existing browser text reaches a system-role message with an untrusted warning; verify actual provider-assembly semantics and structural treatment against contract, plus adversarial proof. A code-path concern is not a demonstrated exploit. Minimize sensitive URL data. |
| Account, project, thread, session | **Unproven end to end.** Bind grants and transfer to authenticated account and explicit target; negative cross-account/project/thread tests and navigation-staleness tests. |
| Browser retention | **First stage ephemeral.** Verify teardown and no implicit durable writes; persistent profiles require separate retention, deletion, export, restore and encryption decisions. |
| macOS app signature and host package | **Unknown current artifact; historical ad hoc proof only.** Verify exact artifact separately from Browser Host package, code-signing identity, strict validation, notarization and provenance; a signed shell cannot qualify an unsigned host. |
| Engine maintenance / updater / rollback | **Release owner and proof unassigned in ADR-054.** Identify responsible owner, vulnerability response, supported versions, package update/rollback and compatibility before external distribution. |
| Release | **Not supported Beta today.** Internal qualification is not release; [current state](../../architecture/00-current-state.md) remains the release gate. No release claim follows a successful task. |

## Documentation and review follow-through

This packet proposes no ADR amendment. Before implementing the production bridge, reconcile credential language and review whether any contract/ADR update is necessary; before choosing a composition topology, obtain an explicit architectural decision. Do not update current-state support claims until the responsible release process accepts proof. Source tests, historic proofs and this design are not present-tense runtime qualification. The specific proof task is [TASK_B00_A.md](TASK_B00_A.md).
