# ADR-119: Deterministic Execution and Observational Integrity

**Status:** Accepted

**Decision authority:** Resonant Jones ratified CX-DET-02 (RES-171) on 2026-12-24.

**Proposal baseline:** `c74461bffeec074bc2a4922519d3de6ac98221ca`

**Recording baseline:** `688086355e658f552d04a439be10f8e84226ac3b`

## Context

CX-DET-01 (RES-170, disposition A) examined which workspace operations can run without inference. A Project list illustrates why execution and observation belong in one decision. A successful search with no matches and a failed database read can both leave a client with nothing to display. Only the successful observation can support an absence claim, and only within its coverage.

The accepted discovery at `a40ec7ad5827e14ac70047356f08004f99a9c0ac` and the operator’s dispositions establish the basis for this decision. [Current State](../00-current-state.md) governs support and release claims. The [native-only Recall sequencing exception](../decisions/recall-native-only-sequencing-exception.md) remains in force with its own prerequisites and limits.

## Decision

### Deterministic execution

Codexify is a governed workspace with access to reasoning. Inference is a replaceable service used for unresolved cognitive work within an authorized capability.

Explicit operations, established policies, previously authorized workflows and known state transitions must not require inference merely to execute. Software resolves known context, binds authority and credentials, validates typed inputs, enforces preconditions, executes the operation and verifies its effects.

A workflow may contain an explicitly authorized cognitive or ML-dependent step. That dependency belongs to the step and must not become an incidental prerequisite for unrelated deterministic operations. Model output remains untrusted intent or evidence; it cannot establish identity, permission, consent, resource ownership or successful execution.

### Observational integrity

Observational integrity is an application invariant applying to domain services, persistence adapters, APIs, workers, connectors, caches, client projections and cognitive consumers.

An observation must preserve the scope, provenance, completeness, freshness and failure meaning needed by its consumers. Successful empty, partial, stale, unavailable and unknown observations must not be collapsed where that changes a subsequent decision.

Absence may be asserted only within an authorized, successfully observed scope whose completeness and freshness are sufficient for the intended decision. Insufficient observation cannot authorize an absence-dependent effect. The operation must abstain, clarify, retry under explicit policy, or establish the necessary predicate atomically at the authoritative mutation boundary.

Authorization disclosures remain privacy-safe. An externally indistinguishable denial or unavailable-resource response does not establish global absence. These requirements define semantics, not a mandatory universal response envelope or new protocol-token set.

### Interface-independent authority

Guardian governs application operations through the applicable authentication, policy, domain-service and persistence boundaries. Guardian is neither synonymous with its cognitive component nor limited to Command Bus mechanics.

The browser, Scout, Atlas Wing, terminal-native clients and authorized external interfaces consume governed capabilities. Different consumers may use different admission, approval and delegation procedures while preserving the same applicable domain invariants.

Shared code does not imply shared credentials or privileges. Operator-only capabilities remain outside ordinary agent capability exposure. Existing manifests, constrained projections and domain services must be evaluated before another registry, intermediary or authority layer is proposed. Whoosh’d retains its inference-runtime ownership.

### Mutation and lifecycle integrity

Mutations must bind the authorized operation, exact target and applicable preconditions to the authoritative state transition. Retries must preserve intent, scope and accepted-work bounds. Unknown outcomes must be reconciled before an operation is repeated when repetition could duplicate or overwrite effects.

Request acceptance, durable state change, event publication, client observation and verified completion are separate claims. Each claim requires evidence from its owning boundary. No earlier claim implies a later claim, and later observations must not erase the historical evidence of an earlier committed effect.

### Inference Zero

IZ-A prohibits generative inference. IZ-B prohibits all ML inference, including embeddings, reranking and other model execution.

Qualification is specific to a capability, operation, invocation path, runtime composition and profile. It must declare remaining dependencies and demonstrate zero attempted prohibited inference calls, including startup work, background work, retries and fallback.

An attempted prohibited call fails the profile even if it is blocked, fails, or is followed by successful deterministic execution. Unavailable cognitive functionality must be reported truthfully rather than simulated or presented as empty success.

### Cross-client coherence and proof boundary

Authorized committed resource changes must become observable through the capability’s declared account-scoped observation mechanism and convergence bounds. Event delivery, replay, refetch and invalidation are mechanisms to assess and reuse; an operator/global stream is not a substitute for account authorization.

Acceptance of this ADR establishes required semantics. It does not establish implementation conformance, activate Recall, qualify a runtime, expand supported clients or remove any release HOLD. Every implementation and qualification slice requires separate bounded authorization.

## Proof requirements

### Observational integrity acceptance criteria

Completeness, freshness and availability are dimensions, not necessarily mutually exclusive statuses. A result can be both partial and stale.

| Criterion | Required behavior |
|---|---|
| **O-AC1 — Scoped claims** | State the account/resource/query/page or other scope needed to interpret the result. A page is not silently represented as the whole collection |
| **O-AC2 — Authentic empty** | Report successful empty only after a successful authorized observation. State whether it establishes exhaustion of the relevant scope |
| **O-AC3 — Failure propagation** | Database, provider, decoding and projection failures do not become `ok: true` empty collections or false `has_more: false` |
| **O-AC4 — Partial results** | Preserve applicable limits, truncation and unobserved coverage. No total or exhausted claim is fabricated |
| **O-AC5 — Freshness** | Distinguish current observations from retained or as-of-read data where the distinction matters. Cache refresh failure does not refresh the evidence timestamp |
| **O-AC6 — Unknown** | Missing evidence remains unknown. Credential presence, catalog declaration and model confidence do not establish readiness or resource state |
| **O-AC7 — Privacy** | Preserve existing indistinguishable denial/not-found behavior where required. Do not expose inaccessible identifiers, counts or ownership details |
| **O-AC8 — Absence-dependent effects** | Reject, clarify or reconcile insufficient observations. Alternatively, establish the required absence predicate atomically through an authorized domain operation |
| **O-AC9 — Propagation** | APIs, caches, clients and tool projections preserve the distinctions on which their consumers rely |
| **O-AC10 — Independent controls** | Test genuine empty, nonempty, partial, stale, unavailable, unknown and denied cases independently; assert canonical effects and absence of unauthorized writes |

A `create-if-absent` operation may use a canonical uniqueness constraint or equivalent atomic predicate. It need not enumerate an entire collection first, and an incomplete client listing cannot substitute for that predicate.

### Mutation, conflict and lifecycle semantics

| Concern | Governing rule |
|---|---|
| Target and authority | Software binds canonical principal, target and scope. A display name, client selection, model-supplied identifier or queue field does not establish authority |
| Preconditions | State-dependent mutations use an authoritative revision, immutable version or equivalent atomic domain predicate. No universal revision table or version format is required |
| Conflict | A stale precondition produces a conflict without the requested partial effect. Do not silently rebase user intent onto newer state |
| No-change mutation | A no-op requires valid current authority and applicable preconditions. Matching the desired value does not automatically erase a stale-base conflict |
| Atomicity | Commit the domain effects required to be atomic together. Recheck locally governed authority at that boundary. Declare external effects that cannot participate atomically |
| Idempotency | Bind any retry identity to principal, operation, target, arguments and relevant preconditions. Reusing it for different intent conflicts |
| Retry | Retry only within the declared policy and original accepted-work bounds. Reauthorize; never infer continuing permission from an earlier success |
| Unknown commit or response loss | Reconcile canonical state/receipt before repeating a potentially duplicating or overwriting effect |
| Verification | Verify the operation-specific postcondition against authoritative state or an applicable durable receipt. Report when later changes supersede the observed result |
| Cancellation | Acknowledged cancellation intent is not proof of stopped execution. The execution owner determines terminal state under its governing contract |
| Notification failure | A committed mutation remains committed if notification fails. Recover observation without blindly repeating the mutation |
| External side effects | Use existing provider idempotency/readback where applicable; otherwise retain uncertainty and require a bounded reconciliation decision |

Existing Lens and UMS revision mechanisms are precedents, not transferable authority. A memory intent receipt cannot authorize a Project mutation.

#### Lifecycle evidence

| Claim | Required evidence | Does not establish |
|---|---|---|
| Request accepted | Acceptance evidence defined by the owning operation | Execution or commit |
| Durable state changed | Confirmed canonical commit and applicable resulting identity/version | Event publication or client refresh |
| Event publication | Evidence from the publishing mechanism | Delivery to a particular client |
| Client observation | Authorized receipt, refetch or other observation tied to relevant state | That another client observed it |
| Verified completion | The capability’s required effects and postconditions, with stated scope | Operator acceptance, release approval or unrelated outcomes |

These facts do not require one linear state machine. Readback may verify an effect before event delivery. An outbox row records publication intent until its delivery contract establishes more.

For capabilities promising cross-client coherence, the implementation must define transaction-to-notification consistency through an existing transactional mechanism or a bounded recovery/refetch contract. It must not claim an atomic database/provider/client transaction that does not exist.

### Capability-specific Inference Zero admission

Baseline assessment and qualification require separate authorization.

- **Baseline assessment:** characterize the existing baseline, including failures and unknowns. Prior correction completion is not required, but isolation, authority and instrumentation prerequisites remain mandatory.
- **Qualification:** claim that the admitted capability satisfies specified criteria. Relevant discrepancies must be corrected or satisfied by accepted existing evidence.

Every admitted scope must name:

| Admission item | Required declaration |
|---|---|
| Capability | Exact operations, direct/delegated/automation path and clients |
| Baseline | Commit, relevant source identity, schema, configuration, worker versions and initial queue/index state |
| Profile | IZ-A or IZ-B; IZ-A explicitly lists any permitted embedding or other ML dependency |
| Remaining dependencies | PostgreSQL, Redis, storage, network/provider APIs, authentication, credentials and derived state |
| Invariants | Applicable observation, mutation, isolation, lifecycle and coherence criteria |
| Background boundary | Startup warmup, embedding queues, recovery jobs, retries and fallback reachable from the admitted workload |
| Instrumentation | Provider/local-model adapters, embedding/reranking and other relevant ML invocation boundaries; coverage gaps remain unknown |
| Verification | Independent canonical-state and authorized-client observations; positive and negative controls |
| Prerequisites | Relevant correction/coherence receipts, accepted existing evidence, or justified non-applicability |
| Verdict | Qualified, limited, failed or unknown, separately for each capability/profile/path |

An inference attempt is counted when execution enters an operation intended to invoke ML, including an adapter or SDK call that subsequently fails or is denied. Refusal must occur before that invocation to satisfy zero attempted calls.

Queueing is recorded separately: prohibited work cannot be left pending outside the measurement interval and presented as inference independence. The workload must be observed through its declared background completion/refusal boundary; a timeout or unobserved worker is not a successful zero-call result.

Instrumentation self-tests must be recorded separately from the admitted workload. Counters must not be reset to conceal attempts inside that workload.

| Candidate scope | Important admission condition |
|---|---|
| Project/Thread browsing | False-empty and pagination semantics corrected or explicitly measured as baseline failures |
| Explicit Project rename | Accepted conflict contract, authoritative precondition and independent effect readback |
| Exact native Recall | Existing grant/source/coverage boundaries; no inferred source-opening or activation authority |
| Vault exact reads | Applicable canonical/compatibility projection and ownership rules |
| Imports | Canonical materialization distinguished from embedding/index readiness; background attempts included |
| Existing automation | Exact previously authorized job type and execution authority |
| Cross-client observation | Relevant CX-DET-06 receipt if convergence forms part of the claimed capability |

A read-only capability need not wait for unrelated mutation corrections. A single-client claim may exclude cross-client convergence explicitly; it cannot imply that convergence was qualified.

Cognitive model benchmarking is a separate inference-enabled activity. It cannot be placed inside an IZ workload and then excluded from that workload’s counts.

## Scope and prerequisite dispositions

RES-171 remains the governing gate until the repository record passes independent review and is accepted. Dependencies apply to the scope of the claim. Planning records alone confer no execution authority.

| Candidate child scope | Hard prerequisites |
|---|---|
| IZ baseline assessment | RES-171 plus approved isolation/instrumentation specification |
| IZ qualification for capability *C* | RES-171 plus only the applicable correction/coherence slices for *C* |
| Cognitive-interface design | RES-171 and accepted discovery findings |
| Cognitive implementation/effect qualification for *C* | Accepted design, applicable domain corrections and accepted deterministic-effect qualification for *C* |
| Coherence implementation/proof | Its accepted mechanism assessment and applicable observation-contract prerequisites |

A prerequisite can close as **satisfied by existing evidence** without implementation. Its disposition must identify the exact scope, baseline applicability, criteria, evidence grade, limitations and operator acceptance. “Not applicable to this scope” is a separate exclusion, not proof of functionality.

## Relationship to existing contracts

- [ADR-093](093-native-execution-channel-and-inference-routing-contract.md#review-state) records the interface-independent authority amendment. [ADR-061](061-capability-oriented-mesh-architecture.md) permits reuse of existing routing contracts.
- [ADR-005](005-runtime-mode-and-account-boundary-invariants.md), [ADR-081](081-project-ownership-authority.md) and [ADR-092](092-credential-purpose-and-mixed-principal-authentication-boundary.md) retain their runtime-mode, ownership and credential boundaries. [ADR-095](095-configuration-inspector-operator-control-plane-boundary.md) limits configuration observations to their actual scope.
- [ADR-082](082-persona-profile-manifest-and-binding-authority.md) supplies the Lens revision precedent. [ADR-084](084-unified-account-owned-memory-store.md) and the [UMS contract](../unified-memory-store-contract.md) retain their approval, receipt and mutation requirements.
- [ADR-087](087-accepted-chat-task-execution-deadline.md), [ADR-091](091-durable-chat-completion-attempt-authority.md) and [ADR-112](112-trusted-worker-account-bound-dispatch.md) retain the original accepted-work deadline, exact attempt linkage and trusted-worker authority boundaries.
- [ADR-069](069-codexify-beta-runtime-support-boundary.md) governs the Beta support boundary. [ADR-022](022-guardian-intent-spine-and-cross-surface-control-plane.md), [ADR-039](039-operator-user-access-boundary.md) and [ADR-104](104-agent-run-cancellation-intent-and-worker-observation.md) remain Proposed.
