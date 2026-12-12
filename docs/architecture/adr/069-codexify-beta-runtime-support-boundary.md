# ADR-069: Codexify Beta Runtime Support Boundary

## Status

Accepted.

Amended 2026-12-11 by Resonant Jones. The original Context records the
2026-08-14 rationale. The amendment supersedes its local-first positioning
and any product-wide preference for local inference. The supported install
and provider exposure remain unchanged. **Release remains HOLD.**

## Date

2026-08-14

## Human approver

Resonant Jones

## Canonicalization History

- ADR-066 was already allocated before this decision to the Campaign Engine
  Runtime Recovery Contract.
- ADR-067 was already allocated on `main` to Operator-Approved Derived Chroma
  Retirement.
- A duplicate ADR-067 identity was separately identified for reconciliation.
- ADR-068 was intentionally reserved by Resonant Jones for that collision
  repair.
- ADR-069 was explicitly allocated to the Codexify Beta Runtime Support
  Boundary.
- This task does not resolve or renumber any other ADR.
- Future agents must not move ADR-069 backward merely because ADR-068 was
  temporarily absent from one repository revision.

## Context

Codexify's prior release narrative conflated three orthogonal properties —
evidence maturity, support posture, and runtime participation — and treated the
narrow subset of Codexify with the strongest live-proof receipts as if it were
the entirety of the Beta promise. In practice, the supported runtime profile,
the enabled routes, the implemented persona/import/repository/tool surfaces,
and the authority-bounded command-bus surface together describe a coherent
local-first product that is intentionally shipped and supportable, even where
individual evidence receipts are still maturing. Recording that intent in a
governing ADR is necessary so the release boundary, the canonical
Product Architecture Assertion layer, the supported runtime profile, and the
human-readable `00-current-state.md` cannot drift apart silently.

The human architecture decision has already been taken on 2026-08-14 by
Resonant Jones:

- Codexify Beta should represent the coherent Codexify experience intentionally
  shipped and operated, not only the tiny subset with the strongest live-proof
  receipts.
- Evidence maturity must remain distinct from support posture.
- Bounded / conditional Beta support is legitimate where authority and limits
  are explicit.
- TTS / voice execution and federation remain outside Beta.
- Dangerous, unrestricted, or authority-ambiguous execution surfaces remain
  outside Beta.
- Coding Loop, Hosted Rooms, private-preview / DeepSeek, and similar
  near-boundary surfaces may be represented as qualification-pending rather
  than erased from the product model.

ADR-057 previously established the Product Architecture Ontology as the
vocabulary and assertion layer that extends the DLG. ADR-057 was correct at
its acceptance that no canonical posture assertion corpus existed. ADR-069
activates the first bounded canonical posture corpus for present Beta support
without rewriting ADR-057's historical acceptance record.

## Decision

## Definition of Beta

Codexify is a local-capable, provider-neutral cognitive workspace. Beta covers
the experience intentionally shipped and supported within declared boundaries.
Local and cloud inference participate in the same Guardian-governed selection
and execution architecture. Local inference remains first-class. No provider
has universal precedence. Offline use is supported where the chosen capabilities
and reachable services permit it.

Beta is **not** a synonym for production-grade proof maturity. Bugs
and incomplete polish are compatible with Beta. Unknown, unrestricted, or
authority-ambiguous execution surfaces are not compatible with Beta. A Beta
capability may carry `proven-test` or `proven-code-path` evidence where the
architecture decision intentionally accepts that maturity for Beta, while
authority-sensitive, destructive, remote-trust, or multi-user surfaces may
remain qualification-pending regardless of how mature their implementation
appears.

## Release Classes

ADR-069 defines five human-facing release classes used in `00-current-state.md`
and the canonical posture assertions. They are **release interpretations over
the orthogonal Product Architecture Assertion dimensions plus explicit scope,
not a replacement token domain.** The existing assertion schema dimensions
remain canonical:

- `support_posture`
- `runtime_participation`
- `ownership_state`
- `strategy_state`
- `integration_state`
- `evidence_class`
- `assertion_scope`

The five release classes are:

1. **Beta Supported** — intentionally shipped as part of the normal Codexify
   Beta experience and support promise.
2. **Beta Bounded / Conditional** — intentionally part of Beta, but only inside
   an explicit authority, topology, provider, mode, or capability boundary.
3. **Internal** — real operational substrate or operator / developer mechanism
   that may support Beta behavior but is not itself a public / user-facing
   release promise.
4. **Qualification Pending** — intended or plausible Beta surface with
   implementation present, but a specifically named proof / authority /
   operational gate remains open.
5. **Out of Beta** — explicitly excluded from the present Beta promise.

ADR-069 does **not** add the five strings as new Product Architecture
Assertion schema enums. The existing orthogonal dimensions already encode
the underlying state; the five classes are human-facing release
interpretations.

## Evidence vs Support Doctrine

ADR-069 establishes the following doctrine explicitly:

- `supported` does not mean `proven-live-runtime`.
- `proven-live-runtime` does not automatically mean `supported`.
- Evidence maturity and support posture are orthogonal.
- A Beta capability may carry `proven-test` or `proven-code-path` evidence
  where the architecture decision intentionally accepts that maturity for
  Beta.
- A capability requiring stronger evidence because of authority, destructive
  behavior, remote trust, or multi-user semantics may remain
  qualification-pending even when the code path is mature.
- Future promotion or demotion of any capability must update canonical
  posture assertions and `00-current-state.md`.
- A change to the meaning of the release classes themselves requires ADR-level
  review.

## Canonical Authority Hierarchy

The release boundary must follow this hierarchy:

1. Accepted ADRs define durable release doctrine and semantics.
2. Canonical Product Architecture Assertions record temporal support /
   runtime / integration posture for stable architecture concepts.
3. Supported profiles (`config/supported_profiles/*.yaml`) constrain actual
   runtime exposure, topology, and provider posture.
4. `00-current-state.md` is the human-readable current release interpretation
   and active blocker surface.
5. Proofs, tests, and code provide evidence and must not silently redefine
   support posture.

If these disagree, the conflict must be surfaced and reconciled. No source
silently chooses whichever source is more convenient.

## Provider selection and authority

These requirements govern qualification and promotion. They confer no new
runtime permission. Apply them through existing Guardian and profile controls.

Resolve each dimension independently, then enforce their combined constraints.

| Dimension | Decision for each supported configuration |
| --- | --- |
| Application deployment | Where Guardian, workers and the client run and which trust boundaries they cross. Self-hosting does not require local inference. Cloud inference does not require hosted deployment. |
| Inference execution | Where the chosen provider and model process the request, with a verified route and capability set. A remote workspace needs a reachable, authorized route to user hardware. |
| Data custody | The account owns its workspace, continuity and permitted export/restore. Identify storage, processing destination, permitted payload and retention separately. Sending authorized input to a cloud model transfers no workspace authority and implies no guarantee of zero provider retention. |
| Credential custody | Identify the account or service custodian, revocable reference, authorized principal, purpose and payer. Neither host location nor data ownership supplies a credential grant. |
| Connectivity and egress | Apply the effective offline setting, destination restrictions, source policy and operation-specific grants. Any applicable denial wins. |

### Selection and readiness

Offer eligible choices explicitly. Honor a saved user selection only while it
remains permitted. If the user has made no selection, ask them to choose.
When no provider is eligible, report the blocking requirement and preserve access
to available workspace functions. Never select a replacement provider, explicit
model, credential or payer silently. Changing future turns preserves the same
account, Project, Thread, artifacts, provenance and authorized history. It
cannot retarget accepted work or transfer opaque provider sessions.

Qualify cloud chat without requiring a local chat daemon or downloaded local
chat model. Report core readiness, inference readiness and ingestion/retrieval
readiness separately. Keep required frontend, backend, database, Redis, chat
worker, document embedding worker and migration lifecycle obligations. Declare
the embedding runtime, model, vector store, durable storage and any network
dependencies independently. A cloud chat selection confers no cloud embedding
permission. A missing required service blocks the affected claim even when
chat works.

### Credential and funding authority

Deployment settings constrain routes. For each account invocation, Guardian
must bind the original owner, task and
attempt to the requested provider, model, endpoint, capability, credential
reference, authorized purpose, funding route and applicable usage limits.
User-managed local inference may require no secret. For cloud inference,
distinguish a user-owned credential billed under that user's arrangement from
a service-owned credential used under an explicit Codexify-managed account
entitlement. Record the actual custodian and payer, including authorized
included or metered use. Require eligibility, revocation and usage enforcement
before advertising either mode. No ambient operator fallback, credential pooling,
personal subscription resale or transfer of service ownership to the account.
Subscription OAuth is outside the minimum requirement.

Revalidate ownership, authority, expiry, revocation, funding, destination and
content policy immediately before each attempt, retry or continuation. Workers
use Guardian's authorized binding. Keep secrets and bearer grants out of queues,
prompts, logs, provenance, artifacts and portable exports. Retain secret-free
attribution and reauthorize after restore. Missing or conflicting authority
prevents dispatch.

### External operations and restricted context

Govern inference and connector access separately.
A local turn may consult an authorized connector under a profile permitting
that destination. A cloud turn may have no connector access at all. Check the
specific operation, account, resource, approval, payload and result destination.
Permission to read a connector does not authorize forwarding its result to a
model. Apply restrictions to discovery, probes, tool results and retries as
well as inference. Preserve user-selectable offline and restricted-egress modes.
Offline forbids external traffic, including implicit fallback and deferred sends.

Preserve the approved-local processing rules of ADR-016 and ADR-084. They
cover imported transcript content and import-derived Personal Facts through
embedding, reranking, context assembly, tool results, continuations and retries.
Mixed context inherits the strictest applicable restriction. Provider switching
preserves account history without expanding disclosure rights.

Guardian must withhold ineligible content and tell the user what kind of
context could not be used, how that limits the answer and which permitted
choice could help, without revealing protected material. Never present a
partial answer as comprehensive. If the task requires the withheld input,
stop and request an eligible choice.

## Current Beta Envelope

The intended current Beta envelope is the union of the surfaces below. If the
required pre-read reveals a direct current-code contradiction, the
architecture decision in this ADR is preserved and the contradicted surface is
classified as Qualification Pending with the exact gap documented.

### Beta Supported

**A. Runtime and lifecycle**

- Local Docker Compose remains the supported application deployment.
- Whoosh'd / local inference retains its existing scope on the restricted
  `v1-local-core-web-mcp` profile. Its default applies to that profile only.
- No additional hosting topology is admitted. Existing local limits on
  repository intelligence, desktop clients, migration and retrieval remain.
- Core startup / migration lifecycle.
- Queue-backed chat completion lifecycle.
- Durable thread / message / task persistence.
- Supported health and runtime diagnostics.

**B. Digital Cognitive Workspace core**

- Ordinary chat.
- Threads and durable conversation history.
- Projects.
- Project / thread / workspace navigation.
- Documents and media ingestion on currently implemented supported formats.
- Embedding and private retrieval / RAG.
- Workspace-scoped retrieval.
- Obsidian / local workspace ingestion and retrieval.
- Bounded verified personal-facts / personalization behavior already used by
  ordinary chat.
- Core settings that configure currently supported runtime behavior.

**C. Identity and ownership**

- Codexify-native identity / authentication boundaries.
- Account-scoped ownership behavior already required by supported workspace
  surfaces.
- Migration / upgrade behavior already part of the supported local lifecycle.
- Operator-visible health / configuration truth required to run the
  self-hosted node.

**D. Operator experience**

- Dashboard / admin / health surfaces that truthfully expose supported runtime
  state.
- Model inventory / readiness surfaces.
- Queue / worker / runtime diagnostic visibility where the UI reflects real
  Guardian state.
- Unrestricted control-plane mutation is not promoted merely because
  diagnostic UI exists.

### Beta Bounded / Conditional

**A. Persona Studio**

The bounded Persona Studio core is Beta Bounded / Conditional:

- profile creation / editing
- profile persistence
- profile selection
- application of supported persona / profile configuration to ordinary chat

Excluded from this promotion:

- TTS / voice execution
- unsupported permission authoring
- unsupported retrieval-policy execution
- claims that preview UI equals enforcement
- any future Studio feature that lacks a current implementation seam

Persona Studio being Beta must not implicitly make every control visible in
Studio Beta-supported.

**B. Import / continuity entry surfaces**

Currently implemented and bounded:

- OpenAI / ChatGPT export import
- Task Prompt Archive
- owner-scoped retry / recovery behavior already implemented
- account export / restore only to the exact extent supported by the existing
  contract and implementation

Not claimed:

- every historical corpus, provider export format, or migration shape.

**C. Repository intelligence**

On the supported local single-user path:

- repository candidate discovery
- explicit repository import
- account / Project `RepositoryBinding`
- direct Project-bound repository search
- ordinary-chat repository search exposure only when Guardian resolves exactly
  one valid active binding and existing authority checks pass

The model must not gain authority from supplying Project ID, repository root,
binding ID, account ID, cwd, mount path, credentials, or equivalent
authority-bearing data.

Remote / multi-user / Hosted-Room repository authority remains outside this
bounded Beta claim.

**D. Bounded Guardian tool execution**

Beta supports allowlisted, Guardian-authorized bounded tool execution for
explicitly supported capabilities. At minimum:

- read-only health capability
- bounded Project repository search where current eligibility / authority
  checks pass

Preserve:

- advertised-subset authority gate
- Guardian-owned execution authority
- exact capability eligibility
- bounded command count
- continuation / persistence semantics
- provider capability checks

Do not promote:

- arbitrary tools
- arbitrary write operations
- generic shell / filesystem execution
- recursive multi-command agents
- public Command Bus HTTP
- generic `/tools` or `/api/tools` exposure

**E. MCP / extensibility**

The public MCP extension posture may be described as part of Beta only as a
bounded extension interface.

Not claimed:

- every MCP server is trusted
- every plugin is supported
- plugin SDK internals are public Beta API
- arbitrary plugin execution bypasses Guardian policy
- a general plugin marketplace is released

**F. Desktop / Tauri client**

If current `main` still contains the functioning local desktop / Tauri
presentation layer, classify it as Beta Bounded / Conditional when used as a
client of the same supported local Guardian node.

Not claimed:

- packaged production desktop distribution
- auto-update support
- an independent desktop persistence / runtime authority
- a separate release topology not currently proven

### Internal

The following remain explicitly internal:

- direct Command Bus HTTP / control-plane API
- plugin SDK internals
- generic tools / API tools surfaces currently marked internal / quarantined
- developer-only diagnostics
- unsafe operator mutation surfaces
- implementation / control-plane mechanisms that support Beta behavior
  without being user-facing promises

## Qualification-Pending Doctrine

Local inference on user hardware, OpenAI, MiniMax and DeepSeek are first-class
Beta qualification targets. Apply the same admission criteria to each. Publish
the supported models, credential modes and capabilities separately. Equal
eligibility requires neither identical features nor identical authentication.
Retain existing local support only in its recorded scope. Wider local claims and
each external inference claim require the profile, authority, live proof and
promotion steps below. Keep implemented but unqualified claims pending with
the exact open gate named. Target selection assigns no release class by itself.

At minimum:

- **Coding Loop** — open gate: adapter execution plus terminal durable result
  plus source-thread readback on the claimed profile.
- **Hosted Rooms** — open gate: clean supported / tester startup plus owner /
  guest live semantic proof after migration repair.
- **OpenAI, MiniMax and DeepSeek inference** — each requires its own
  authorized credential or entitlement, aligned supported profile,
  authenticated live inference with persisted readback and explicit promotion.
- **Private Preview** — retain separate deployment, eligibility and proof
  gates. General Beta DeepSeek qualification and Preview qualification cannot
  promote one another.
- **Browser side-panel / Browser Host release surface** — open gate: whichever
  current host / auth / release proof remains open after reading current
  `main`.
- Any desktop packaging behavior not covered by the bounded local-client
  claim.

Qualification-pending surfaces must name the specific remaining gate rather
than only saying "not supported."

### Out of Beta

Explicitly excluded from the present Beta promise:

- TTS / voice execution
- federation
- unrestricted autonomous / recursive agent execution
- arbitrary write-capability tool use
- generic shell / filesystem execution through ordinary Beta chat
- public Command Bus exposure
- generic cron / unattended automation
- generic connectors without separate qualification
- graph-write / Neo4j-derived-write behavior where the supported path remains
  flagged off or quarantined
- remote / multi-user repository execution not covered by a separately
  accepted authority contract and live proof

TTS / voice and federation are **not** classified as qualification-pending in
this ADR. They are intentionally Out of Beta.

## Promotion and Demotion Rules

Promotion of a surface from one release class to another requires:

- explicit human selection;
- governing ADR or contract alignment where one exists;
- canonical Product Architecture Assertions added or amended with the new
  posture, evidence class, and `assertion_scope`;
- a matching update to `00-current-state.md`;
- supported-profile adjustment where runtime exposure changes;
- evidence class appropriate to the new claim.

Demotion follows the same shape. A change to the meaning of the release
classes themselves requires a new ADR.

External inference promotion requires live provider-specific evidence.
No claim inherits another provider's, credential mode's or deployment's proof.
A new profile, isolated test, catalog entry, accepted request or live receipt
alone cannot promote a surface.

## Product Architecture Assertion Relationship

The canonical posture assertion set for present Beta support is recorded in
`docs/knowledge-graph/assertions/codexify-beta-support-posture.v1.json`. That
corpus:

- uses the existing schema dimensions only;
- records honest evidence classes;
- is bounded to current Beta support posture and does not invent a
  repository-wide source-subsystem or relationship corpus;
- references ADR-057 and ADR-069 as governing ADRs;
- uses `codexify:doc:architecture:current-state` as current release authority
  where appropriate;
- records `repository_revision` as the audited pre-change full HEAD SHA.

## Supported Runtime Profile Relationship

Supported runtime profiles (`config/supported_profiles/*.yaml`) remain the
binding surface for runtime exposure. The current restricted Beta baseline
is `v1-local-core-web-mcp`. Its settings and route restrictions remain in force.

- `CODEXIFY_LOCAL_ONLY_MODE=true`
- `ALLOW_CLOUD_PROVIDERS=false`
- `LLM_PROVIDER=local`
- Empty `CODEXIFY_EGRESS_ALLOWLIST`
- public extension: `mcp`
- internal extensions: `command_bus_http`, `plugin_sdk`
- `command_bus` remains `internal_only`
- `tools` and `api_tools` remain `quarantined`
- `voice` and `federation` remain `quarantined`

If a profile change is required for a future release-class move, that change
is a separate task with its own proof.

A future accepted profile must declare permitted providers, model and
capability constraints, allowed credential modes, service requirements,
endpoints, connector permissions and egress limits separately from the active
selection. Unspecified access is denied. No setup, upgrade, catalog, credential
discovery or health probe may enable cloud access implicitly.

### Configuration, execution and release reporting

Make six independent decisions. More than one condition may apply at a time.

| Decision | Authority and required behavior |
| --- | --- |
| Profile compliance | Compare effective settings with the accepted manifest. Fail closed on a missing, invalid or unverifiable profile or a mismatch. Identify drift without disclosing secrets. Explicit cloud configuration remains drift where forbidden. Cloud capability alone is no violation under a profile that permits it. |
| Configuration eligibility | Check the selected provider, model, route and capability against the permitted set. Refuse unsupported or unknown combinations. Without a trustworthy profile, authorize no provider dispatch. |
| Execution authorization | Guardian checks the account, operation, credential, funding and disclosure policy on each attempt. Refuse before disclosure. Correct refusal can pass a negative test. Unauthorized execution or disclosure blocks release until remediated and proven again. |
| Runtime availability | Report actual readiness, outages, degraded capabilities and missing dependencies. Preserve work and explain recovery. A failed required scenario blocks its gate. |
| Qualification | Missing, stale or insufficient evidence keeps the affected gate open. Trials require explicit authorization and an approved test configuration. |
| Release disposition | Only explicit human approval can lift HOLD. Healthy services, compliant configuration and passing tests cannot confer release approval. |

**Compatibility clarification.** The existing `release_hold` field retains
its current implementation semantics pending a dedicated audit of consumers,
including health projections, clients and proof tooling. Retention, change of
meaning, replacement, migration or retirement requires a separately authorized
contract decision. This amendment prescribes no mapping of that field to the
six decisions. Neither value establishes human release disposition. Surface
conflicting or unknown observations explicitly.

## Proof / Test Relationship

Proof receipts (`docs/architecture/proofs/`) and tests provide evidence.
They are not independently authorized to redefine the release boundary. A
proof may justify a future promotion; it does not itself perform the
promotion. The Canonical Authority Hierarchy (§4) governs how a proof is
translated into a posture assertion.

### Provider qualification requirements

For each advertised startup, provider, credential mode and claimed capability,
record the frozen source, image, migration, profile, policy, rubric, model,
execution location, data scope and funding class. Correlate authenticated
selection with redacted Guardian decisions, queue and worker attempts,
actual destination and provider observation, terminal persistence, independent
account readback and visible result. Verify both execution and non-execution
using independent observations. Never include credentials or private content.

| Required proof | Observable acceptance condition |
| --- | --- |
| Local offline | With external access disabled and required local dependencies provisioned, complete a local turn, retrieve permitted local material and reopen after restart. Observe zero external requests. |
| OpenAI | Correlate an authorized live OpenAI turn with the selected endpoint, effective model, provider receipt or trace and durable answer. |
| MiniMax | Independently correlate live MiniMax execution, authorized credential mode, effective model and persisted result. API-key success supplies no subscription evidence. |
| DeepSeek | Independently correlate live DeepSeek execution and persisted result on the profile under qualification. Tester or Preview evidence cannot substitute. |
| Startup without local chat | For each cloud target, start without a local chat runtime, select it explicitly and complete a turn. Identify any separate embedding dependency and prove required ingestion and retrieval. |
| Continuity | Change providers on one Thread, interrupt, resume and verify ownership, message identity, artifact readback and actual route per turn. Exercise account export/restore within its supported scope without restoring grants. |
| Refusal and degradation | Exercise unset selection, unavailable model, unsupported capability, revoked grant and provider outage. Observe no unauthorized dispatch, substitution, fabricated success or loss of work. Distinguish pre-dispatch refusals from failed live attempts. |
| Account and billing isolation | Alternate two accounts on one worker. Revoke between acceptance and retry. Prove no credential, cache, context, charge or result crosses accounts. Verify grant limits and attribution for each managed mode claimed. |
| Independent connectors | Demonstrate an approved connector operation with local inference in a permitted configuration. Deny the same operation with cloud inference and no connector grant. Verify the external outcome or absence and separately check onward disclosure. |
| Egress and diagnostics | Deny a destination, restricted mixed context and forbidden retries. Observe no prohibited traffic. Verify that restricted content stays local and that users see the resulting context limits. Compare health, catalog and worker decisions for permitted cloud, prohibited configuration, missing profile and unavailable credentials. |

Keep separate launcher and stock receipts. Keep the integrated eight-gate run
on one frozen revision and runtime instance and the independent human gate.
A missing observation remains unproven. Keep historical local-only results at
their original revision, profile, startup and freshness.

## Governing and aligned ADRs

- **ADR-057** (Product Architecture Ontology as a Document Lifecycle Graph
  Extension) — supplies the vocabulary and assertion schema.
- **ADR-061** (Capability-Oriented Mesh Architecture) — supplies the
  capability authorization boundary.
- **ADR-065** (Guardian-Managed Repository Onboarding Boundary) — supplies
  the bounded repository intelligence authority boundary.
- ADR-005 (Runtime Mode and Account Boundary Invariants) — Codexify-native
  identity authority.
- ADR-020 (Guardian Mediated Coding Agent Execution Contract) — coding-agent
  authority boundary.
- ADR-022 (Guardian Intent Spine and Cross-Surface Control Plane) — chat /
  cross-surface dispatch boundary.
- ADR-024 (Context Command and Active Connector Semantics) — connector /
  active-connector boundary.
- ADR-039 (Operator / User Access Boundary) — operator / user distinction.
- ADR-041 (VaultNode Canonical Machine and Audit Authority) and ADR-042
  (Canonical Audit Evidence Contract) — proof / evidence authority.
- ADR-048 (Guardian Three-Channel Delegation Topology) — peer execution
  channel boundary.
- ADR-049 (Admin Account Observability and Invite Attribution) — account
  observability boundary.
- ADR-052 (Whoosh'd and Approved DeepSeek Startup Profile) — local inference
  startup profile boundary.
- ADR-053 (Node-Hosted Room Access Boundary) — hosted-room authority boundary.
- ADR-054 (Browser Host Topology and Release Ownership) — browser-host
  topology boundary.
- ADR-055 (ThreadSpace ↔ WhisperMesh Managed-Service Boundary) — managed
  service boundary.
- ADR-056 (Document Lifecycle Graph Control Plane) — DLG identity and
  lifecycle authority.
- ADR-062 (Provider Capability Model Contract) remains proposed and grants
  no release authority.
- [ADR-074](074-tester-provider-model-configuration-authority.md) and ADR-052
  retain their named Tester and startup defaults.
- [ADR-092](092-credential-purpose-and-mixed-principal-authentication-boundary.md),
  [ADR-093](093-native-execution-channel-and-inference-routing-contract.md)
  and [ADR-094](094-account-scoped-execution-credential-authority.md) separate
  principals, routing, placement, funding and credential custody. Establish
  ordinary-chat authority explicitly before enabling managed execution.
  A coding-worker binding supplies no ordinary-chat grant.
- [ADR-016](016-continuity-governance-surface-contract.md),
  [ADR-084](084-unified-account-owned-memory-store.md) and
  [ADR-112](112-trusted-worker-account-bound-dispatch.md) retain content
  restrictions and account-bound revalidation for accepted work.

## Acceptance record

- Proposed: 2026-08-14
- Accepted: 2026-08-14
- Human approver: Resonant Jones
- Acceptance scope: the canonical Codexify Beta support boundary, the five
  release classes, the evidence-vs-support doctrine, the canonical authority
  hierarchy, and the first canonical posture assertion corpus for present Beta
  support. Acceptance does not modify runtime behavior, the default supported
  profile, the supported provider posture, the persistent store, the migration
  graph, or any authority contract. ADR-057 remains historically valid;
  ADR-069 activates a bounded posture corpus on top of the vocabulary ADR-057
  already accepted.

## Documentation Follow-through

This ADR is accompanied by the ADR index registration, the current-state
release-boundary reconciliation, the Architecture README navigation update,
the Product Architecture Ontology prose reconciliation, the bounded canonical
Beta support-posture assertion corpus, and architecture drift tests. Runtime
implementation, supported-profile changes, complete source-subsystem
inventory, and qualification of pending surfaces are explicitly deferred.

## Amendment record · 2026-12-11

Resonant Jones accepted the provider-neutral amendment with the
`release_hold` compatibility clarification. The clarification above supersedes
the field mapping in the [review proposal](../../Campaign/2026-12-beta-closure-adr-069-amendment-proposal.md).
The original acceptance record and its documentation follow-through remain
historical records of the 2026-08-14 decision.

The amendment changes the Beta definition, provider authority, lifecycle and
qualification requirements, profile interpretation, promotion evidence and
diagnostic boundaries. It preserves the five release classes, authority
hierarchy, assertion dimensions, evidence rules and unrelated exclusions.

Users can change providers while retaining their workspace and continuity.
Operators can distinguish denied access from a provider outage. Each
advertised combination adds live proof, revocation and funding checks.
Restricted inputs can limit the context available to a selected provider.

The current-state and assertion documents still describe the earlier local-first
posture. Their reconciliation, profile changes, consumer audit, implementation
and qualification require separate work. Existing runtime behavior and local
support remain in force. No provider or deployment is promoted. Release remains
HOLD.

## Related Documents

- [`00-current-state.md`](../00-current-state.md)
- [`adr-index.md`](./adr-index.md)
- [`product-lanes-and-boundaries.md`](../product-lanes-and-boundaries.md)
- [`config/supported_profiles/v1-local-core-web-mcp.yaml`](../../../config/supported_profiles/v1-local-core-web-mcp.yaml)
- [`codexify-beta-support-posture.v1.json`](../../knowledge-graph/assertions/codexify-beta-support-posture.v1.json)
- [`test_beta_release_boundary.py`](../../../tests/architecture/test_beta_release_boundary.py)

## Consequences

### Positive

- Release boundary, posture assertions, supported profile, and current-state
  truth can no longer drift apart silently.
- The five release classes give humans a stable vocabulary for "what is Beta".
- Evidence-vs-support separation prevents the inverse failure modes where
  maturity is treated as authority, or authority is treated as maturity.
- The canonical posture corpus is bounded and reproducible from ontology +
  authority documents.

### Negative

- The canonical posture corpus requires discipline; stale assertions must be
  refreshed when posture changes.
- Five release classes add a small layer of release interpretation on top of
  the orthogonal schema dimensions.

### Neutral

- Runtime behavior is unchanged.
- Repository layout is unchanged.
- The default supported profile is unchanged.
- ADR-057 remains historically valid.

## Non-goals

- No runtime code behavior change.
- No supported-profile schema redesign.
- No runtime profile capability projection generation.
- No automatic release projection tooling.
- No source-subsystem inventory.
- No complete Product Architecture relationship assertion corpus.
- No Coding Loop, Hosted Room, private-preview / DeepSeek, or Browser Host
  promotion in this task.
- No TTS / voice, federation, arbitrary tools, cron / connectors, or
  autonomous agent promotion.

## Explicit Exclusions

TTS / voice execution, federation, unrestricted autonomous or recursive
execution, arbitrary write-capability tools, generic shell or filesystem
mutation, public Command Bus exposure, generic cron or unattended automation,
unqualified connectors, quarantined graph writes, and remote or multi-user
repository execution without separately accepted authority and proof are
explicitly Out of Beta.

## Explicitly deferred work

- Runtime feature implementation.
- Supported-profile schema redesign.
- Runtime profile capability projection generation.
- Automatic release projection tooling.
- Source-subsystem inventory.
- Complete Product Architecture relationship assertion corpus.
- Coding Loop qualification.
- Hosted Room qualification.
- General Beta DeepSeek promotion and separate Private Preview qualification.
- Browser Host promotion.
- TTS / voice.
- Federation.
- Arbitrary tools.
- Cron / connectors / autonomous agent promotion.
