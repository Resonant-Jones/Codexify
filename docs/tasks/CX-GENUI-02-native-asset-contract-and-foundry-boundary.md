# CX-GENUI-02 — Native asset authority and the Foundry boundary

**[RES-159](https://linear.app/resonant-constructs/issue/RES-159/cx-genui-02-reconcile-governing-contracts-and-ratify-foundry-boundary) · Architecture-impact · Internal Foundry boundary ratified · 2026-12-26**

**Operator decision.** On 2026-12-26, Resonant Jones
[ratified the native asset boundary](https://linear.app/resonant-constructs/issue/RES-159/cx-genui-02-reconcile-governing-contracts-and-ratify-foundry-boundary#comment-008f23eb)
for an isolated, internal, read-only Foundry using synthetic data and existing
native rendering. Codexify owns semantic identity across frameworks and its
existing tokens govern appearance. Qualification requires evidence. Agent
discovery requires explicit admission. Production admission and release remain
**HOLD**.

> **Presentation capability does not confer operational authority.** Guardian
> may compose a supported view of already authorized information. Showing an
> approval request cannot approve it.

## Evidence and corrections

**Review record.** The [published candidate](https://github.com/Resonant-Jones/Codexify/commit/b38eec41666c10a9bba88a115b08b97f4cfafa35)
is `b38eec41666c10a9bba88a115b08b97f4cfafa35`, tree
`b1ba7b561895a2036e6549430b1f4e307bedd8b7`. The operator decision recorded
insufficient evidence for independent commit review while the candidate was
unpublished. This follow-up records that decision against the unchanged
candidate. Independent reconciliation and formal RES-159 acceptance remain open.

The clean worktree matched GitHub `main` at
[`2d6929712188e97ceb672562dac4b730984dd7ca`](https://github.com/Resonant-Jones/Codexify/commit/2d6929712188e97ceb672562dac4b730984dd7ca),
tree `ef9ca5a3a370eade9bd5fc9d56dc3274d343accb`.
[Current state](../architecture/00-current-state.md) governs support and release.
The evidence below covers documented decisions and source paths only.

**Bounded discovery accepted.** Axis independently inspected the published
[CX-GENUI-01 inventory](./CX-GENUI-01-native-asset-inventory.md) and selected
consequential source paths. [PR #1170](https://github.com/Resonant-Jones/Codexify/pull/1170)
merged inventory head `bbd893279ab7c968c9813ced42ebbae678a52090`. GitHub lists
no submitted review. That gap in the review record leaves Axis's independent
assessment intact. The PR discloses skipped hooks on the last two inventory
commits. Exhaustive enumeration remains deferred and implementation unqualified.

The [Generative UI Contract](../architecture/generative-ui-contract.md) has
two factual corrections. Its existing runtime semantics are unchanged.

- **Saved Widgets.** [ADR-102](../architecture/adr/102-saved-widget-identity-and-revision-boundary.md)
  was accepted on 2026-10-25. Its November clarification permits explicit
  Library launch of an authorized immutable revision without implicit conversation
  context. The [Saved Widget Contract](../architecture/saved-widget-contract.md)
  governs promotion. Its older implementation notes do not override current state,
  which distinguishes gated client launch from outstanding server-side invocation
  and lifecycle qualification.
- **Web bindings.** The [binding table](../architecture/generative-ui-contract.md#library-version-2--codexify-foundation-pack)
  traces `--card-pad`, `--card-radius` (via `--radius-tile`), `--radius-micro`
  and `--shell-gap`. [Web startup](../../frontend/src/main.tsx) calls
  [`injectCssVars`](../../frontend/src/theme/index.ts) with no arguments. It
  uses `BASE_VARS`, declared separately from the
  [generated map](../../frontend/src/theme/generated/codexifyTokens.ts).
  [AppShell](../../frontend/src/components/persona/layout/AppShell.tsx)
  can override gap and padding for narrower viewports. The
  [dated proof](../architecture/proofs/runtime/2026-10-17-openui-foundation-pack-proof.md),
  source comments and `OPENUI_UNDECLARED_TOKEN_DEPENDENCIES` assertion describe
  an earlier finding. The [test](../../frontend/src/features/chat/components/generativeUi/openuiFoundationLibrary.test.tsx)
  checks the names, leaving mounted resolution and fallback use open.

**Verification.** Static checks matched the seven ADR titles and statuses,
followed all four bindings through the token source and web declarations,
and traced the registered render path to the eight foundation names. The
repository references and section links resolved at the inspected revision.
The three candidate files below were absent. No asset was qualified or
admitted to agent discovery by this work.

## Ratified native asset boundary for the internal Foundry

### Who controls an operation

The client may render bounded data within its authorized audience. A read that
obtains new data, a disclosure to a model and a change of state each require their
own authority. Neither a visible control nor a model-supplied ID, label, callback,
receipt or claim of consent satisfies that requirement.

| Family | Reusable presentation | Separately governed operation |
| --- | --- | --- |
| Media | Image, gallery or file preview from authorized content | Fetch bytes, download, delete or set wallpaper |
| Workspace | Project, thread or document reference | Open a protected resource, grant Guardian access or mutate it |
| Interaction | Button, selector or form appearance and descriptive state | Bind a handler, submit, dispatch a tool or persist a choice |
| Operations | Progress, receipt, error or approval request from attributable evidence | Confirm, execute, retry, cancel or transition state |

A generated summary may describe a request. Only trusted host controls may
capture a decision. Only authoritative domain evidence may establish approval,
execution or completion. Preserve pending, failed, stale and unavailable states.
A generated lookalike cannot stand in for a trusted receipt or confirmation.

Treat provider output, restored payloads and client assertions as untrusted
across the model, web or Scout device, account, Guardian and sandbox boundaries.
The host validates presentation. Guardian or the owning service must independently
check the authenticated actor, current policy and grant, operation, target,
scope and any required human confirmation at execution time. Local device
operations remain subject to host and platform permissions. Missing, expired or
conflicting authority denies the operation. Rendering, replay and reconnect
never dispatch or retry it. The preview needs no network service or shared state.

### Admission and identity

| Distinction | Evidence required | Limit |
| --- | --- | --- |
| **Existing component** | An implementation exists in Codexify. | Source presence or framework registration only establishes an implementation path. |
| **Foundry specimen** | A deliberately selected implementation and synthetic fixture can be inspected internally. | Inspection and experimentation grant no product exposure. |
| **Qualified asset** | A versioned semantic contract, token bindings, mounted accessibility and compatibility with safe fallback are established for named clients and variants. | Qualification is bounded to that evidence. |
| **Agent-discoverable asset** | Explicit admission of a qualified version to bounded composition for the relevant client, audience and context. | Discovery grants no additional data access or operational authority. |

These concepts introduce no database, registry or runtime state machine.
Registration never promotes a component automatically. OpenUI admission
validates one payload. It cannot qualify an asset for general model composition.
All existing renderer registrations remain unchanged.

**One semantic identity per meaning.** A reviewed Codexify contract owns the
stable semantic identifier and version. Layout, framework names, component
symbols, envelope versions and library versions are separate mapping details.
OpenUI is the strongest initial substrate. Native views, [structured documents](../../frontend/src/features/workspace/components/StructuredDocument.tsx)
and other approved mechanisms may implement the same meaning under their own
validation and [content ownership](../architecture/structured-content-contract.md)
rules. Each mapping needs its own evidence. No universal adapter coverage is required.

Consider a metric with a label, value and optional detail.
[OpenUI v1](../../frontend/src/features/chat/components/generativeUi/openuiNative.tsx)
calls the label `title` and requires a root metric.
[OpenUI v2](../../frontend/src/features/chat/components/generativeUi/openuiFoundationLibrary.tsx)
calls it `label` and embeds the metric as a leaf. Neither mapping changes
persisted v1 programs. A renderer unable to preserve the meaning must fall back.

The minimum **descriptor** is a review record, with no new wire schema.

| Concern | What a reviewer must be able to determine |
| --- | --- |
| Meaning | Stable ID, semantic version, purpose, bounded inputs, required fields and allowed variants. An incompatible meaning or input change needs explicit version review. |
| Composition | Permitted parents, children, depth and size limits. Reuse validated `component` and `props` contracts where applicable. |
| Presentation | Existing token roles, native bindings, accessibility and reading-order obligations, user overrides and known limitations. |
| Compatibility | Approved adapter, component, framework and client versions, supported subset, rejection behavior and safe fallback. |
| Authority | Interaction type, data scope, separately required operation and enforcing owner. Read-only presentation grants no operation. |
| Provenance | Implementation path and symbol, source revision, evidence for each supported combination and explicit admission scope if granted. |

### Native presentation and state ownership

- **Visual authority.** The [UI Token Constitution](../dev/ARTIFACT1—UI-Token-Constitution.md),
  [token source](../../design-system/codexify.tokens.json) and
  [generator](../../scripts/design_system/generate_codexify_tokens.py) remain the
  design system. Components bind existing roles. Local literals, fallback values
  and the experimental typography workshop establish no parallel authority.
- **Preferences and composition.** A Familiar may influence supported expression
  within user-approved bounds. Guardian is the intended conversational interface
  for configuration. Users retain inspection, precise adjustment and intervention.
  Persistent changes require an explicit user decision and an authorized write.
  Observations and generated turns alone change no profile. The model may select
  admitted variants and bounded arrangements. It cannot supply arbitrary native
  CSS, tokens, code, network targets or handlers.
- **Platform and reader.** The client chooses physical layout and material while
  preserving meaning and reading order. Reader accessibility constraints win
  over model, Familiar and visual preferences without rewriting saved settings.
  Preserve status contrast, text scaling, reduced motion and reduced transparency.
  Paper Tone applies only in light mode under ADR-064.
- **Transcript and resources.** Canonical message content owns the in-message
  `cfy-ui` artifact. Rendering, rejection and replay leave message truth and
  request identity intact. Asset qualification is independent of ADR-102's
  Presentation Artifact, Widget Candidate and Saved Widget categories. No view
  creates a widget, appends a revision, grants cognitive access or changes ownership.
- **Containment.** Preserve the existing native and sandbox envelope, independent
  rendering and emission gates, provider stripping and [sandbox bridge](../architecture/generative-ui-contract.md#host-bridge).
  Existing sandbox HTML, CSS and JavaScript stay inside their opaque, CSP-constrained
  frames. `resize` remains bounded and `send_prompt` prefills a draft for human
  submission. Native refusal never selects a sandbox as a fallback.
- **Context and failure.** For any later discovery decision, prefer lightweight
  family awareness and on-demand definitions through approved context paths.
  Ordinary turns need no full catalog. Intersect explicitly admitted assets with
  actual client support, version and scope. Revalidate at render time. For a
  disabled gate, invalid graph, unsupported version or stale capability, omit
  the unsupported view and preserve readable surrounding content. Never guess
  a version, fetch replacement data or replay an operation.

[Guardian tool exposure](../../guardian/tools/chat_exposure.py) and
[gated artifact guidance](../../guardian/cognition/generative_ui_prompt.py)
are separate precedents. Neither establishes an asset discovery service.
The [tool loop](../architecture/agent-tool-loop-contract.md) and
[provider turn boundary](../architecture/provider-tool-turn-boundary-contract.md)
continue to govern invocation. No prompt, tool, route or policy change follows.

## First Foundry preview within the ratified boundary

**Select a separate developer-only web entry.** The existing
[proof page](../../frontend/src/generative-ui-harness.html) mounts
[ChatBubble and a sandbox calculator](../../frontend/src/generative-ui-harness.tsx).
Keep that proof independent. A sibling page can exercise the real registered
renderer without chat boot, live messages, sandbox execution, new leaf exports
or an application route. [GuardianStylePreview](../../mobile/scout-ios/Scout/Views/GuardianStylePreview.swift)
is a precedent for local synthetic examples only.

| Future candidate file, absent at this revision | Sole responsibility |
| --- | --- |
| `frontend/src/generative-ui-foundry.html` | Isolated development document under the existing [Vite root](../../frontend/src/vite.config.ts). No production entry or navigation link. |
| `frontend/src/generative-ui-foundry.tsx` | Development-only mount, fixed synthetic specimens, local inspection controls and provenance. |
| `frontend/src/tests/generative-ui-foundry.test.tsx` | Exercise the real renderer, fixture restrictions and failure paths under the [existing test include](../../frontend/src/vitest.config.ts). |

**Exact path through existing code.** Require development mode and keep the
`VITE_GENERATIVE_UI` render gate off by default. Leave `GUARDIAN_GENERATIVE_UI`
untouched. Start from fixed local data only. Use
[`validateUiArtifact`](../../frontend/src/features/chat/components/generativeUi/artifactCodec.ts)
and explicitly require envelope version 1, `kind` of `native`, component
`openui.program` and `props` limited to `libraryVersion` 2 and `program`.
The codec alone also accepts sandbox payloads. Pass only the narrowed fixtures to
[`GenerativeUIRenderer`](../../frontend/src/features/chat/components/generativeUi/GenerativeUIRenderer.tsx)
without callbacks. [`resolveNativeUiComponent`](../../frontend/src/features/chat/components/generativeUi/nativeRegistry.tsx)
routes through `OpenUiNative` and `admitOpenUiProgram` to
[`admitOpenUiFoundationProgram`](../../frontend/src/features/chat/components/generativeUi/openuiProgramAdmission.ts).
Keep its existing literal, structural and size checks. Do not mount raw library
leaves or accept pasted programs, arbitrary URLs or query-supplied content.

**One composition can cover all eight components.** A `CodexifyStack` contains
a `CodexifyHeading` and a `CodexifyCard`. The card holds `CodexifyText`,
`CodexifyBadge`, `CodexifyMetric`, `CodexifyProgress` and `CodexifyList`
using a fictional reading goal of three books out of five. Show variants through fixed fixtures,
including stack direction and wrap, text emphasis, badge tone and list order.
Expose source, version, binding, variant, client coverage and unknowns beside
the preview. Controls change only local inspection state. No model, account
data, service requests, storage, save, dispatch or approval.

**Preview fidelity.** Load [base styles](../../frontend/src/index.css) and call
`injectCssVars` once in the isolated document. Compare narrow and wide containers.
Show which properties resolve and which use fallbacks. Use existing
[material resolution](../../frontend/src/theme/glassTreatment.ts) and
[theme helpers](../../frontend/src/theme/paperTone.ts) only within their scope.
`resolveGlassMaterial` can report effective treatment under reduced transparency.
It cannot supply the full palette derived in `AppShell`. Only offer light, dark
or material previews whose bindings can be reproduced through existing code.
Label the rest unavailable. A theme class alone cannot establish parity. Stop
for separate scope if faithful projection requires extracting shell logic.
Do not copy a palette, boot the application or change a saved preference.

## Proof gates and ADR impact

Future preview proof must show all eight components, no actions or sandbox frames
in the specimen, rejection of invalid or non-native fixtures, gate-off behavior,
preserved surrounding prose and exclusion from production builds. No runtime
tests apply to this documentation change. Asset admission needs separate proof.

| Open gate | Evidence needed before the corresponding claim |
| --- | --- |
| Token coverage | Trace each role through aliases, cascade and overrides to mounted computed values per viewport and treatment. Identify literal and fallback use. |
| Accessibility | Inspect mounted names, reading order, contrast, progress range, zoom and reader overrides. Check ordered-list meaning explicitly. The current web list uses `ul` with decimal styling. |
| Compatibility | Prove each named client and version, narrow layout and local fallback with unsupported or malformed input. Web rendering cannot qualify Scout. |
| Operational authority | Before admitting interaction, identify the enforcing owner and prove target binding, consent, denial, revocation and replay behavior independently of presentation. |

**ADR impact.** The two factual corrections, the presentation boundary and
the internal preview design align with the
[existing decisions](../architecture/adr/adr-index.md)
and [constitutional heuristic](../architecture/codexify-constitutional-heuristic.md).
No conflict or need for a new ADR or amendment was identified for this limited
scope. These accepted decisions retain their respective boundaries.

| Accepted decision | Boundary retained |
| --- | --- |
| [ADR-003 · Message Identity vs Request Identity](../architecture/adr/003-message-identity-vs-request-identity.md) | Rendering creates no transcript or execution identity. |
| [ADR-058 · Imprint UI Deprecation and Identity Ownership](../architecture/adr/058-imprint-ui-deprecation-and-identity-ownership.md) and [ADR-082 · Persona Profile Manifest and Binding Authority](../architecture/adr/082-persona-profile-manifest-and-binding-authority.md) | User-authored intent, derived presentation and server binding remain separate. |
| [ADR-064 · Orthogonal UI Material Personalization](../architecture/adr/064-orthogonal-ui-material-personalization.md) | Existing material axes and accessibility constraints govern. |
| [ADR-069 · Codexify Beta Runtime Support Boundary](../architecture/adr/069-codexify-beta-runtime-support-boundary.md) | Internal inspection grants no release support. |
| [ADR-077 · Sandbox Execution Authority and Provider Boundary](../architecture/adr/077-sandbox-execution-authority-and-provider-boundary.md) | Provider-side execution authority stays separate from browser iframe containment. |
| [ADR-102 · Saved Widget Identity, Classification, and Revision Boundary](../architecture/adr/102-saved-widget-identity-and-revision-boundary.md) | Explicit human promotion, server provenance, account ownership and immutable revisions remain intact. |

**Execution remains gated.** RES-160 requires independent reconciliation of
the published candidate, formal RES-159 acceptance, clearance of its blocking
dependency and an implementation baseline containing the accepted receipt.
Ratification alone grants no execution authority. Production asset admission,
discovery, capability negotiation, persistent preferences or interactive
execution require separately scoped architecture review and an explicit ADR
disposition before altering any governing boundary.
This receipt changes no ADR, runtime, release record or qualification result.
