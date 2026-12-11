# ADR-069 amendment proposal · Provider-neutral Beta boundary

**For human review · Nonnormative · Release HOLD · 2026-12-11**

[Beta Closure Campaign](2026-12-beta-closure.md) · `CX-CAMP-BETA-CLOSURE-2026-12` · BETA-00 · Architecture-Impact

**Decision requested.** Amend [ADR-069](../architecture/adr/069-codexify-beta-runtime-support-boundary.md)
to make local inference, OpenAI, MiniMax and DeepSeek first-class qualification
targets for one workspace. Judge configuration against the accepted profile
and execution against the authority for that operation. Keep release approval
with humans. No provider, default, profile or deployment is approved by this text.

## Review baseline

Local `main` at `0fbb1e41851949221412eb92500026a50a5b225f` included the campaign
reconciliation. The index and tracked tree were clean before drafting, with
unrelated untracked files. Compared with Axis's reviewed revision
`757d7a4d0e39662cc78f13565e2f50b5b1d03ddb` (local `origin/main`), 21 commits
were unique to local and 32 to upstream. Neither is a selected release candidate.

- ADR-069, the adjacent decisions reviewed below, provider registry, profile,
  posture assertions, health code and release rubric match across those revisions.
  The campaign document exists only on the local side of this comparison.
- [Current state](../architecture/00-current-state.md) records different source
  migration heads (local `d8f127a9ce60`, upstream `7be58bd22104`). The
  [qualification registry](../qualification/registry.json) differs in changed-path
  counts since launcher and stock runs (105 and 358 locally, 111 and 367 upstream).
  Both report stale Compose passes and missing release-readiness and human runs.
  Re-anchor source, image and migration identity before collecting evidence.
  These observations establish no serving revision.

### Current authority and implementation conflicts

| Basis | What the reviewed tree establishes | Consequence for the amendment |
| --- | --- | --- |
| `documented-contract` · ADR-069, [architecture guide](../architecture/README.md), [ADR index](../architecture/adr/adr-index.md) and current state | The accepted definition privileges local inference. Local Docker Compose is the named supported install. Private Preview is separately gated. | Change prospective product doctrine. Retain today's exposure and HOLD until separately reconciled. |
| `documented-contract` · [posture corpus](../knowledge-graph/assertions/codexify-beta-support-posture.v1.json) | `beta-dcw-v1` names local-first. Node, provider/tool, local inference and Whoosh'd scopes refer to local support. `beta-deepseek-v1` couples pending DeepSeek to Preview. | Distinguish product direction, narrow historical support and future provider-specific assertions. There is no general OpenAI or MiniMax inference promotion here. |
| `documented-contract` · [local manifest](../../config/supported_profiles/v1-local-core-web-mcp.yaml) and [configuration contract](../architecture/config-and-ops.md) | `LLM_PROVIDER=local`, `CODEXIFY_LOCAL_ONLY_MODE=true`, `ALLOW_CLOUD_PROVIDERS=false`, empty egress allowlist. Cloud configuration is drift here. | Retain this restricted configuration. It cannot qualify external inference or a local model with external connectors. |
| `proven-code-path` · [profile validator](../../guardian/core/supported_profile.py) and [provider registry](../../guardian/core/provider_registry.py) | Validation compares expected settings. `supported_profile_posture` returns HOLD for a missing manifest, derives selected-provider support from validity and computes `release_hold` as `bool((not valid) or cloud_capable)`. `provider_authorized` accepts local at provider level and checks configuration for the selected cloud families. | Even valid permitted cloud configuration would trip the predicate. Configuration checks cannot establish account, funding, payload or attempt authority. |
| `proven-code-path` · [provider truth](../../guardian/core/provider_truth.py) and [health routes](../../guardian/routes/health.py) | Top-level health uses a separate configuration predicate. Nested profile reporting uses the registry. For example, with cloud enabled but no configured cloud provider, the registry counts the flag and the health helper does not. The LLM health path also uses cloud configuration in `models_available`. | Changing one Boolean leaves conflicting diagnostics. A configured credential cannot establish live model availability. |
| `proven-code-path` · [settings](../../guardian/core/config.py), [Compose](../../docker-compose.yml) and [egress guard](../../guardian/core/egress.py) | Local selection defaults extend into Compose. Embeddings separately default to `local_api`. Local-only mode blocks outbound targets even when listed. | Changing chat selection alone cannot unblock a connector, qualify embeddings or prove a cloud-only chat startup. Preserve existing denials. |
| `proven-code-path` · [release boundary tests](../../tests/architecture/test_beta_release_boundary.py) | Checks pin local-first phase wording, the current local profile and DeepSeek's exclusion from supported posture. | Reconcile wording checks with a future accepted amendment. Retain profile-specific and anti-promotion protections. No tests were executed here. |

## Proposed text for ADR-069

The following edits are keyed to existing headings. **Only this section proposes
normative wording.** Retain all unmentioned clauses. Preserve the original
Context as dated rationale, Canonicalization History, acceptance by Resonant
Jones on 2026-08-14, original non-goals and historical consequences. If accepted,
append a separately dated amendment record with approver, scope and effective
clauses. Never backdate the new doctrine or rewrite earlier evidence.

### Definition of Beta · replace the first sentence and retain the maturity rules

Codexify is a local-capable, provider-neutral cognitive workspace. Beta covers
the experience intentionally shipped and supported within declared boundaries.
Local and cloud inference participate in the same Guardian-governed selection
and execution architecture. Local inference remains first-class. No provider
has universal precedence. Offline use is supported where the chosen capabilities
and reachable services permit it.

### Current Beta Envelope · replace the provider clauses of Beta Supported A

**Runtime and lifecycle.** Local Docker Compose remains the supported application
deployment. Retain startup, migration, queue-backed completion, durable records,
health and diagnostics. Whoosh'd on the current restricted local profile retains
its existing scope. A profile-specific default creates no product-wide default.
No additional hosting topology is admitted. Keep the local limits on repository
intelligence, desktop clients, migration and workspace retrieval.

Resolve each dimension independently, then enforce their combined constraints.

| Dimension | Decision for each supported configuration |
| --- | --- |
| Application deployment | Where Guardian, workers and the client run and which trust boundaries they cross. Self-hosting permits an eligible remote model. |
| Inference execution | Where the chosen provider and model process the request, with a verified route and capability set. A remote workspace needs a reachable, authorized route to user hardware. |
| Data custody | The account owns its workspace, continuity and permitted export/restore. Identify storage, processing destination, permitted payload and retention separately. Sending authorized input to a cloud model transfers no workspace authority and implies no guarantee of zero provider retention. |
| Credential custody | Identify the account or service custodian, revocable reference, authorized principal, purpose and payer. Neither host location nor data ownership supplies a credential grant. |
| Connectivity and egress | Apply the effective offline setting, destination restrictions, source policy and operation-specific grants. Any applicable denial wins. |

**Selection and readiness.** Offer eligible choices explicitly. Honor a saved
user selection only while it remains permitted. When no choice exists, request
one. When none is eligible, report the blocking requirement and preserve access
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

**Credential and funding authority.** Deployment settings constrain routes.
For each account invocation Guardian must bind the original owner, task and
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

**External operations.** Govern inference and connector access separately.
A local turn may consult an authorized connector under a profile permitting
that destination. A cloud turn may have no connector access at all. Check the
specific operation, account, resource, approval, payload and result destination.
Permission to read a connector does not authorize forwarding its result to a
model. Apply restrictions to discovery, probes, tool results and retries as
well as inference. Preserve user-selectable offline and restricted-egress modes.
Offline forbids external traffic, including implicit fallback and deferred sends.
Withhold restricted inputs on an incompatible route and explain the limitation.
If the task depends on that input, stop and request an eligible choice.

### Qualification-Pending Doctrine · replace the combined DeepSeek / Preview bullet

Local inference on user hardware, OpenAI, MiniMax and DeepSeek are first-class
Beta qualification targets. Apply the same admission criteria to each. Publish
the supported models, credential modes and capabilities separately. Equal
eligibility requires neither identical features nor identical authentication.
Retain existing local support only in its recorded scope. Wider local claims and
each external inference claim require the profile, authority, live proof and
promotion steps below. Keep implemented but unqualified claims pending with
the exact open gate named. Target selection assigns no release class by itself.

Qualify DeepSeek for general Beta independently of Private Preview. Preview
keeps its own deployment, eligibility and proof gates. Neither lane can promote
the other. Retain all other pending items and exclusions.

### Supported Runtime Profile Relationship · replace the default-as-product rule

Supported profiles remain binding for exposure. Keep the existing
`v1-local-core-web-mcp` settings and extension and route restrictions as the
current restricted baseline. A future accepted profile must declare permitted
providers, model and capability constraints, allowed credential modes, service
requirements, endpoints, connector permissions and egress limits separately
from the active selection. Unspecified access is denied. No setup, upgrade,
catalog, credential discovery or health probe may enable cloud access implicitly.

**Configuration, execution and release reporting.** Determine runtime profile
compliance from the accepted manifest and effective settings. Fail closed when
the manifest is absent, invalid or unverifiable, an effective setting violates
its constraints, or the selected route falls outside the permitted set. Count
explicit cloud settings as drift wherever the profile forbids them. A permitted
cloud capability creates no violation by itself. Apply these decisions
independently, even when several conditions coexist.

| Observation | Required behavior and reporting |
| --- | --- |
| Valid supported configuration with permitted local or cloud route | Report profile alignment. Dispatch only with current Guardian authorization and readiness. No global verdict follows. |
| Invalid, unknown or unsupported configuration | Report the exact mismatch without secrets. Block affected execution and qualification. With no trustworthy profile, authorize no provider dispatch. |
| Missing, stale or insufficient evidence | Keep the affected promotion or release gate open. Preserve historical scope. Qualification trials require separate explicit authorization and an approved test configuration. |
| Policy denial or violation | Refuse a disallowed request before disclosure and record the reason. A correctly enforced denial can pass a negative test. Actual unauthorized execution or disclosure blocks release and requires remediation and fresh proof. |
| Outage, missing dependency or degraded model | Report availability and affected functions separately. Preserve the request and explain recovery. No silent fallback. A failed required scenario blocks its gate. |
| Global release disposition | Only an explicit human decision can change HOLD. No runtime field sets GO, lifts HOLD or substitutes for a qualification receipt. |

If retained for compatibility, the runtime profile `release_hold` field must
indicate failed or indeterminate profile compliance only. Use the same result
in nested and top-level projections. Expose reasons, per-attempt authorization,
live readiness, evidence freshness and human disposition separately according
to their authority and audience. Unknown information stays unknown. A false
profile flag cannot attest to the other decisions.

### Release Classes, Evidence vs Support Doctrine and Canonical Authority Hierarchy · retain

Keep **Beta Supported**, **Beta Bounded / Conditional**, **Internal**,
**Qualification Pending** and **Out of Beta** with their existing meanings.
They interpret `support_posture`, `runtime_participation`, `ownership_state`,
`strategy_state`, `integration_state`, `evidence_class` and `assertion_scope`.
Add no enum, classification system or registry. Changing class meanings
requires a new ADR.

Accepted ADRs govern durable doctrine. Canonical Product Architecture Assertions
record temporal posture. Supported profiles bind runtime exposure. Current
state reports the release interpretation and blockers. Proofs, tests and code
supply evidence. Surface disagreements before promotion. Keep the existing
distinction between evidence maturity and support, including explicitly accepted
lower evidence classes for other claims.

### Promotion and Demotion Rules, assertion and proof relationships · add

Retain explicit human selection, contract alignment, scoped temporal assertions
with audited revision and evidence, current-state reconciliation and matching
profiles for promotion and demotion. Require live provider-specific evidence
for external inference promotion. A new profile, successful isolated test,
catalog entry, accepted request or live receipt alone promotes nothing.
No claim inherits another provider's, credential mode's or deployment's proof.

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
| DeepSeek | Independently correlate live DeepSeek execution and persisted result on the proposed Beta profile. Tester or Preview evidence cannot substitute. |
| Startup without local chat | For each cloud target, start without a local chat runtime, select it explicitly and complete a turn. Identify any separate embedding dependency and prove required ingestion and retrieval. |
| Continuity | Change providers on one Thread, interrupt, resume and verify ownership, message identity, artifact readback and actual route per turn. Exercise account export/restore within its supported scope without restoring grants. |
| Refusal and degradation | Exercise unset selection, unavailable model, unsupported capability, revoked grant and provider outage. Observe no unauthorized dispatch, substitution, fabricated success or loss of work. Distinguish pre-dispatch refusals from failed live attempts. |
| Account and billing isolation | Alternate two accounts on one worker. Revoke between acceptance and retry. Prove no credential, cache, context, charge or result crosses accounts. Verify grant limits and attribution for each managed mode claimed. |
| Independent connectors | Demonstrate an approved connector operation with local inference in a permitted configuration. Deny the same operation with cloud inference and no connector grant. Verify the external outcome or absence and separately check onward disclosure. |
| Egress and diagnostics | Deny a destination, restricted mixed context and forbidden retries. Observe no prohibited traffic. Compare health, catalog and worker decisions for permitted cloud, prohibited configuration, missing profile and unavailable credentials. |

Keep separate launcher and stock receipts. Keep the integrated eight-gate run
on one frozen revision and runtime instance and the independent human gate.
A missing observation remains unproven. Keep historical local-only results at
their original revision, profile, startup and freshness.

## Compatibility review and consequences

The direct doctrinal amendment is confined to ADR-069. No adjacent accepted
decision needs supersession for this scope.

| Governing source | Boundary to retain or resolve |
| --- | --- |
| [ADR-005](../architecture/adr/005-runtime-mode-and-account-boundary-invariants.md) and [ADR-092](../architecture/adr/092-credential-purpose-and-mixed-principal-authentication-boundary.md) | Preserve native account scope, purpose-specific credentials, isolation and portability. A provider switch cannot change live database mode or turn an operator into an account principal. |
| [ADR-024](../architecture/adr/024-context-command-active-connector-semantics.md) and [ADR-061](../architecture/adr/061-capability-oriented-mesh-architecture.md) | Preserve turn-scoped consultation, capability authorization and trust domains. Active connections need no automatic consultation. No new tool loop or transport grant. |
| [ADR-057](../architecture/adr/057-product-architecture-ontology-dlg-integration.md) and [ADR-062](../architecture/adr/062-provider-capability-model-contract.md) | Retain stable identities and temporal assertions. ADR-062 is proposed. Reconcile its local-only anchors and capability evidence rules before adoption. It supplies no release authority. |
| [ADR-093](../architecture/adr/093-native-execution-channel-and-inference-routing-contract.md) and [ADR-094](../architecture/adr/094-account-scoped-execution-credential-authority.md) | Preserve channel, placement, model, funding and credential separation. Explicitly contract ordinary-chat authority before implementation. Supplement ADR-094 if extending coding execution scope. Its bounded operator exception gives ordinary chat no implicit grant. |
| [ADR-112](../architecture/adr/112-trusted-worker-account-bound-dispatch.md), [ADR-016](../architecture/adr/016-continuity-governance-surface-contract.md) and [ADR-084](../architecture/adr/084-unified-account-owned-memory-store.md) | Keep accepted-work revalidation and bounded dispatch. Imported transcript content, import-derived facts and restricted mixed context require approved local processing through embedding, reranking, continuation and retries. Any relaxation requires separate amendment and proof. |
| [ADR-052](../architecture/adr/ADR-052-whooshd-deepseek-dual-provider-startup-profile.md) and [ADR-074](../architecture/adr/074-tester-provider-model-configuration-authority.md) | Local primacy and bounded DeepSeek apply to the named startup and Tester configurations. Changing those deployments would require targeted review of those clauses. General Beta qualification grants neither a Tester nor a Preview change. |

**Benefits.** Users can retain one workspace across provider changes. Operators
can distinguish blocked access from outages and unqualified capabilities.
A restricted local installation remains independently testable.

**Costs.** Each supported combination adds live proof, credential revocation,
cost attribution and diagnostic obligations. A remote model may have less
usable context than a local one. Provider outages and funding limits can
interrupt work. Separating the health fields requires a migration for consumers
that currently interpret them as a release decision.

**Unchanged exclusions.** Preserve all ADR-069 bounded, internal, pending and
excluded surfaces outside the proposed provider clauses. This includes voice,
federation, unrestricted agents, arbitrary writes, shell and filesystem access,
public Command Bus, unattended automation, unqualified connectors, quarantined
graph writes and unauthorized remote or multi-user repository execution.
No Coding Loop, Hosted Rooms, Browser Host or desktop packaging promotion.

## Follow-through after human acceptance

Each row is a separately scoped follow-up. Require acceptance of each prerequisite
before relying on it. Keep existing controls active through the transition.

| Order | Owner and bounded outcome |
| --- | --- |
| 1 | Architecture records the accepted delta and date in ADR-069 and its index. Preserve the original record. Align guide wording and drift tests without widening current runtime claims. |
| 2 | Architecture and release owners reconcile current-state wording and version affected assertions at the audited revision. Preserve local support and pending gates. Resolve missing concept identities under ADR-057 before adding claims. |
| 3 | Guardian owners specify ordinary-chat credential references, managed funding, disclosure rules, attempt binding and denial precedence. Obtain any necessary adjacent decision before implementation. |
| 4 | Profile owners define permitted selections separately from active choice, required services and restricted upgrades. Validate positive and negative configurations. Keep new exposure disabled outside approved qualification. |
| 5 | Guardian owners enforce account and credential checks, revocation, funding and [egress policy](../../guardian/core/egress.py) on dispatch and retry. Prove refusal before enabling selection. |
| 6 | Registry and health owners align profile validation, provider truth, catalog and health projections. Cover divergent predicates and preserve local-only drift detection. |
| 7 | Setup owners separate core, chat and embedding readiness. Configuration and UX owners then align setup, saved selection, Compose and worker behavior with explicit failure and recovery. |
| 8 | Qualification owners obtain [NX steering](workspace-baseline-convergence/2026-08-21-next-phase-execution-graph.md) and version the [launcher](../qualification/rubrics/supported-compose.md), [stock](../qualification/rubrics/supported-compose-stock.md) and [eight-gate](../qualification/rubrics/release-readiness-gates.md) rubrics and tracked inputs under the [qualification contract](../qualification/README.md). Preserve [human qualification](../qualification/rubrics/onboarding-and-people.md) with two distinct non-developer testers. |
| 9 | Execute NX-0 as the clean current-main preflight within NX-1. Record revision, routes, images, policy and migration identity. Under approved scope, observe inventory, enqueue, worker claim, turn lock, terminal persistence, readback, browser, retrieval, refusal and restart for each required route. Hold NX-2 until accepted. No tool qualification follows from chat proof. |
| 10 | Complete dependent product work and integrated scenarios before candidate freeze. Refresh applicable startup, provider, integrated and human evidence against the distribution. Regenerate the existing registry from receipts. Reconcile profile exposure, assertions and current state for each explicit human promotion before the final human GO or HOLD. |

The [existing launcher receipt](../qualification/runs/2026-11-03-supported-compose-69ef035a.md)
at `69ef035a4320724b9a53279d2fabd6bac0c6e98f` and
[stock receipt](../qualification/runs/2026-11-05-supported-compose-stock-844b35599ed6.md)
at `844b35599ed67123ed7e6434bb4a302728ef52b2` remain stale local PASS results.
The frozen NX graph still specifies local Compose. Without steering approval,
a local NX-1 result can establish only that scope.

## Decisions reserved to humans

1. Accept, revise or decline this ADR-069 delta and its proposed interpretation
   of the compatibility field. Decide whether to retain or retire that field.
2. Select the profile structure and permitted combinations, including embedding
   dependencies and offline guarantees. No universal default is selected.
3. Approve the exact models, capabilities, credential modes, payers, managed
   limits and disclosure conditions to advertise. Resolve ordinary-chat
   credential contract ownership before enabling managed execution.
4. Approve revised NX scope, qualification matrix and candidate identity before
   execution. A later release decision requires current evidence and explicit
   acceptance of limitations.

**Stop for human review.** This document records a proposal only. ADR-069,
the support envelope, runtime, Private Preview and release HOLD remain unchanged.
