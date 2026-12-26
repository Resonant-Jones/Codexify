# RF-02-T01: Record Familiar architectural decisions

[RES-67](https://linear.app/resonant-constructs/issue/RES-67) · [RES-69](https://linear.app/resonant-constructs/issue/RES-69) · [Frozen RF-02-T01](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#rf-02-t01) · [Published RF-01 evidence](https://github.com/Resonant-Jones/Codexify/blob/7f48935103dc91daf526546c311d7a8af614fab6/docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md)

## Task Prompt

### Context

`2026-12-21::cx_familiar_studio::001` · `slug: ratify_familiar_boundaries` · `task_lane: architecture_impact` · `area: docs` · `risk: HIGH` · `dependencies: ["RF-01-T01"]`

This change belongs in `docs/tasks/TASK_2026_12_21_002_ratify_familiar_boundaries.md`

Record the operator’s architecture decisions. Christopher Castillo / Resonant Jones submitted the instruction for this one decision record after independent architectural review by Axis (AI). Preserve the accepted Campaign and the published RF-01 receipt unchanged. Treat all product implementation and runtime qualification as unproven.

**Governing ADRs.** ADR-005, ADR-010, ADR-058, ADR-061, ADR-065, ADR-069, ADR-071, ADR-081, ADR-082, ADR-084, ADR-086, ADR-092, ADR-094, ADR-100, ADR-105, ADR-114. Apply the [operating rules](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#operating-rules) and [ratification register](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#ratification-register).

**Pre-read.** `docs/architecture/adr/adr-index.md`, `docs/architecture/persona-studio.md`, `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/account-export-restore-contract.md`, `docs/architecture/connections-control-plane.md`, `docs/iddb_policy_v1.md`, `docs/architecture/identity-precedence-contract.md`, `docs/architecture/execution-ledger-gate-artifacts-contract.md`. Also read `AGENTS.md`, the Axis Node orientation and collaboration rules, `docs/architecture/00-current-state.md`, `docs/architecture/README.md`, the first-read and Runner protocols, the accepted Campaign, the complete published RF-01 evidence and all records named by D1–D9.

### Instructions

Work in the existing checkout at the reviewed evidence commit. Verify the prior result and human decision before writing. Use Level 0 for a single local receipt. Reconcile upstream read-only against a freshly resolved revision and distinguish the current source graph from a serving database. Trace affected specs, preserve the Recall history and structured content work, and return a candidate for explicit acceptance. Keep every dependency and gate in order. No product, schema, ADR, migration, Campaign or RF-01 edit. No integration, publication, deployment, qualification or downstream action.

### Task Description

**Required change.** Await the named human before creating this receipt. Present the RF-01 findings and every decision in the ratification register. Require an attributable operator disposition for each, binding the exact architecture, implementation limits and tasks. Link the accepted governing records and any separately approved supersession.

**Acceptance criteria.** Verify who decided, when, on which revision and for which scope. Each decision matches the frozen packet sequence and references an effective record. Explicitly test the decision table for unresolved entries and conflicts with accepted ADRs. Bind discovery acceptance to the exact evidence, reviewer, operator and UTC time. Separate the decisions from unresolved design and enforcement details. Name exact proposed record paths without allocating ADR numbers. Identify scope requiring reacceptance, preserve the stated invariants and report remaining blockers.

**Non-goals.** No self-ratification, ADR assignment, code or inferred consent.

**Stop conditions.** Stop for any new or changed ADR, rejected choice or scope mismatch until the operator supplies the required decision, exact document authority and any reaccepted revision. The submitted authorization covers recording and validating open matters in this receipt. Stop before RF-02-T02. This receipt cannot resolve its own proof gate.

### Expected Output

One decision register, traceable to the submitted instruction, effective records and frozen Task Specs. Include source and evidence hashes, read-only migration analysis, authority gaps, validation, negative permissions and next decisions. Record the acceptance digest here and report the receipt commit and proof mapping externally.

## Allowed Files

- Task artifact `docs/tasks/TASK_2026_12_21_002_ratify_familiar_boundaries.md`

## Checks to Run

```bash
git rev-parse HEAD
git ls-files --error-unmatch -- docs/architecture/adr/adr-index.md docs/architecture/persona-studio.md docs/architecture/persona-studio-spec.md docs/architecture/design/persona-studio-design-contract.md docs/architecture/account-export-restore-contract.md docs/architecture/data-and-storage.md docs/architecture/repository-onboarding-authority-contract.md docs/architecture/connections-control-plane.md docs/guardian/iddb_policy_v1.md
python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets
make PYTHON=python3 docs
git diff --check
git status --short
git diff --exit-code cb91310494a2e0184d26485391960284c2d5303e HEAD -- docs/Campaign/cx-familiar-studio.md
git diff --exit-code 7f48935103dc91daf526546c311d7a8af614fab6 -- docs/Campaign/cx-familiar-studio.md docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md
sha256sum docs/Campaign/cx-familiar-studio.md docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md
```

## Commit Mode

`one-commit` · authorized host only · local only

## Commit Messages

```bash
git add -- docs/tasks/TASK_2026_12_21_002_ratify_familiar_boundaries.md
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-02-T01: record Familiar architectural decisions"
git rev-parse HEAD
git status --porcelain
```

The operator’s submitted Git block supplies the subject for this receipt in place of the frozen packet’s “record the operator’s architecture decisions”. Only the wording changes. The original packet remains byte-identical.

## Summary

**RF-01 discovery accepted. RF-02-T01 records the operator’s decisions. RF-02-T02 is blocked. Release remains HOLD.**

[Decision register](#decision-register) · [Governing records](#governing-records) · [Upstream reconciliation](#upstream-reconciliation) · [Affected task specs](#affected-task-specs) · [Reacceptance and stop](#reacceptance-and-stop) · [Validation](#validation)

### Scope and authority

- **Actor and lane.** Codex, direct Level 0, Architecture-Impact, one documentation attempt on `campaign/2026-12-21/cx_familiar_studio-001` at `7f48935103dc91daf526546c311d7a8af614fab6`. The published branch and local HEAD matched at entry. Both porcelain checks were empty. No existing RF-02-T01 artifact, matching commit, other local worktree or in-progress Git operation was found. The preceding receipt and operator’s explicit decision establish a proven prefix of one task. RES-69 is the sole next candidate, with RES-68 as predecessor and RES-70 as successor.
- **Intent and limits** (`intent_scope`). The operator decides, Axis supplies independent AI review, and Codex records and checks the decision. The repository governs execution. Linear mirrors coordination. No Guardian run, work order, attempt ID, continuation envelope or authenticated administrator action is asserted for this direct record. No budget, retries, new approval credentials or live execution rights are implied.
- **Plan and recovery** (`implementation_plan`). Verify the source identities, reconcile all nine decisions with the accepted records and affected packets, resolve the independent upstream graph, check the file boundary, run the prescribed checks and commit this file alone. On interruption reconcile existing evidence, status and history before any retry. Any correction after commit requires a separately authorized record. No product rollback or database change belongs to this task.

### Decision register

**Decision owner** — Christopher Castillo / Resonant Jones. **Decision time** — `2026-12-26T18:12:46Z`, the UTC session timestamp for the explicit operator submission. The instruction headed “RF-02-T01 — Record Familiar architectural decisions” in this RES-67 working conversation supplies the decision and the authorization to record it. No separate signature or earlier approval time is asserted.

**Independent review** — Axis, an AI architectural reviewer, as identified in the submitted instruction. The human operator accepts the evidence and decides D1–D9. No separate Axis approval, human identity, review timestamp or final qualification is attributed to the model.

| Binding | Accepted identity or outcome |
| --- | --- |
| Campaign | `2026-12-21::cx_familiar_studio::001` · [Resonant-Jones/Codexify](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md) · `cb91310494a2e0184d26485391960284c2d5303e` |
| Frozen Campaign SHA-256 | `7f850582c72e69689f21b16d0fe3ce1c9a421bfd082b62e96cea955afc755491` |
| Predecessor | [RF-01-T01 / RES-68](https://linear.app/resonant-constructs/issue/RES-68) · [complete reviewed receipt](https://github.com/Resonant-Jones/Codexify/blob/7f48935103dc91daf526546c311d7a8af614fab6/docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md) · `7f48935103dc91daf526546c311d7a8af614fab6` |
| RF-01 tree and receipt blob | `4e3d185a290cde03419307cf6c1bc56d24412822` · `1a680c4e0110b722ceee07790c39579ac4927985` |
| RF-01 receipt SHA-256 | `3c45dd1d9ee52e2235bc3bcd3212fde3f77f63313f19231a0c2f7b3257cc9190` |
| Discovery disposition | `proof_accepted` for RF-01-T01 discovery **only**. The successful terminal evidence is the single published receipt, its [checks and criteria](https://github.com/Resonant-Jones/Codexify/blob/7f48935103dc91daf526546c311d7a8af614fab6/docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md#L358-L381), the independent review and this attributable operator acceptance. |
| Scope of acceptance | The seven-step synthetic trace, 31 reuse findings, 89 named test paths, original reference identities, source graph and gaps were reviewed at the pinned revisions. The old `proof_pending` text remains historical. Neither runtime behavior nor a later mainline tree inherits this acceptance. |
| Authorized consequence | Record and check RF-02-T01 locally, with read-only mainline reconciliation. No authority to integrate, implement, allocate ADRs, modify the frozen packet, dispatch work, publish this commit, deploy or release. |

The following dispositions apply to the [nine frozen questions](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#ratification-register) and [Axis-reviewed findings](https://github.com/Resonant-Jones/Codexify/blob/7f48935103dc91daf526546c311d7a8af614fab6/docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md#L296-L357). “Accept” is an architectural direction within the stated limits. Each row preserves its separate governing and proof requirements.

| ID | Operator disposition | Decision and limits |
| --- | --- | --- |
| D1 | **ACCEPT** | Retain bounded Level 0 execution and independent proof. No spend, retry, downstream dispatch, promotion or continuation right arises from the plan, this decision, a passing check or a tracker state. |
| D2 | **ACCEPT WITH CONSTRAINTS** | Pin the RF-01 [single-character 1.0.0 subset](https://github.com/Resonant-Jones/Runtime-Familiars/blob/24be6f06882b5e1153212ef5dee0660dbf6b2411/SPEC.md) at `24be6f06882b5e1153212ef5dee0660dbf6b2411`. Keep original bytes independent of parsed, normalized and runtime fields. Permit incomplete inert drafts. Require strict validation for valid exchange and again for activation. Retain unsupported safe input inertly or reject it explicitly. Never silently discard it. Fix concrete parser and container limits before implementation. |
| D3 | **CONDITIONAL ACCEPTANCE** | Preserve immutable lineage, exact historical conversation pins and unknown legacy provenance. Restore an earlier revision by appending a new one with both prior head and restoration source. Distinguish ordinary mutation from authorized erasure. Resolve retention, deletion and recovery before schema work. Preserve the Recall revert and structured content work. Inspect mainline read-only and return the exact base, graph and scope for approval before any integration. |
| D4 | **ACCEPT** | Guardian retains runtime authority. At activation verify the reviewed owned revision and prior conversation selection atomically before writing the pair. Keep identity, Project, model and capability precedence intact. Imported content grants no rights. Never silently truncate required behavioral boundaries. Preserve the accepted revision through dispatch and result attribution. |
| D5 | **AMEND** | Permit individual approval and explicit, revocable, default-off standing Autopilot grants. An eligible revision of the named Familiar may append without another manual approval. Bind grant scope, eligible components, operations, budgets, use limits, expiry and revocation. Exclude activation, restoration, identity retrieval, expansion of authority and external publication. Consume approval or grant use and append in one transaction. An exact completed retry returns the recorded outcome without another append or charge. |
| D6 | **ACCEPT** | Preserve deterministic local Build/Test, the current frames, controls and Codexify presentation contracts. Separately invoked assistance in Lens Editor and Guardian Chat shares one governed proposal and review operation. Keep draft, acknowledged saved head and conversation pin visibly distinct. |
| D7 | **AMEND** | Allow request-specific consent and separately explicit, revocable standing consent for eligible IDDB personalization. Bind both to purpose, account, eligible categories, recipient, applicable Project/profile and duration. Authorizing retrieval does not authorize incorporating private information into portable wording. Require separate authority for that use. Block alternate-context bypasses and keep ordinary authoring available without IDDB. |
| D8 | **ACCEPT WITH CONSTRAINTS** | Separate optional local synchronization, remote reading and remote publication. No implicit network activity, inherited credentials, force updates or Git-driven activation. Treat incoming bytes as untrusted package input. Require independently scoped publication authority and verify the actual remote outcome. |
| D9 | **ACCEPT** | Keep release on HOLD. Require evidence on the specified revision and environment, independent reconciliation and final operator acceptance. No qualification transfers from discovery, a different profile, upstream CI or this record. |

**Acceptance digest** — SHA-256 `2eecf11d5a88df8c25d7318be78f141684929dd52c322ac747ee4f999c5566c5`. Hash the UTF-8 body between the line `### Decision register` and this digest paragraph, excluding both delimiters. Trim only leading and trailing LF characters, then append one LF. This identifies the recorded decision text. It is separate from both Git object identities and the operator’s authority.

### Governing records

The [ADR index](../architecture/adr/adr-index.md) locates the records. Each link below resolves under `docs/architecture/adr/` at the reviewed base. I checked the status in every cited file. The 32 distinct records in the nine rows are accepted there. For direct execution and review, read `docs/Ops/Runner_Protocol.md` and `docs/Ops/codex-development-operator-goal.md` together with the [Campaign engine](../architecture/campaign-engine-contract.md), [control plane](../architecture/campaign-control-plane-contract.md), [intention packet](../architecture/campaign-runner-intention-packet-contract.md) and [gate artifacts](../architecture/execution-ledger-gate-artifacts-contract.md) contracts. Classification describes the authority still needed for the proposed behavior. Recording the decisions alone has **No ADR impact**. No supersession has been supplied or inferred.

| ID | Classification and governing records | Alignment, conflict or unresolved limit |
| --- | --- | --- |
| D1 | **Aligned with existing ADR(s)** · [020](../architecture/adr/020-guardian-mediated-coding-agent-execution-contract.md), [028](../architecture/adr/028-execution-ledger-campaign-runner-contract.md), [066](../architecture/adr/066-campaign-engine-runtime-recovery-contract.md), [068](../architecture/adr/068-campaign-engine-live-role-execution-contract.md), [100](../architecture/adr/100-campaign-continuation-authority-contract.md), [105](../architecture/adr/105-operator-actor-identity-and-human-approval-provenance.md) | Keep direct operator work distinct from Guardian execution. ADR-028 §§ Gate Semantics and Acceptance Criteria require proof. ADR-068’s bounded lifecycle supplies no chain dispatch. ADR-100 requires an explicit current envelope for covered actions. ADR-105 (lines 204–237) requires canonical administrator provenance for such approvals. This chat record creates no Guardian credential or continuation grant. |
| D2 | **Requires new ADR** · [005](../architecture/adr/005-runtime-mode-and-account-boundary-invariants.md), [058](../architecture/adr/058-imprint-ui-deprecation-and-identity-ownership.md), [081](../architecture/adr/081-project-ownership-authority.md), [082](../architecture/adr/082-persona-profile-manifest-and-binding-authority.md), [086](../architecture/adr/086-legacy-unbound-persona-profile-retirement.md) | Retain the strict account-bound manifest, owned Project and server binding. ADR-082 lines 49–81 and 253–267 establish authored intent and five runtime fields. Lossless package custody and its versioned mapping require explicit coverage before RF-03. Do not alter legacy meaning or promote new fields by implication. |
| D3 | **Requires new ADR** · [082](../architecture/adr/082-persona-profile-manifest-and-binding-authority.md), [084](../architecture/adr/084-unified-account-owned-memory-store.md), [086](../architecture/adr/086-legacy-unbound-persona-profile-retirement.md) | ADR-082 lines 402–432 and 450–469 require immutable saves, pin preservation and compatible full recovery. ADR-086 lines 365–380 forbids invented ownership and indiscriminate cleanup. ADR-084 separates memory identity. New history protection versus erasure, evidence retention and rollback need a governing decision before RF-04. |
| D4 | **Aligned with existing ADR(s)** · [001](../architecture/adr/001-queue-based-completion-acceptance-model.md), [003](../architecture/adr/003-message-identity-vs-request-identity.md), [058](../architecture/adr/058-imprint-ui-deprecation-and-identity-ownership.md), [082](../architecture/adr/082-persona-profile-manifest-and-binding-authority.md), [087](../architecture/adr/087-accepted-chat-task-execution-deadline.md), [091](../architecture/adr/091-durable-chat-completion-attempt-authority.md), [112](../architecture/adr/112-trusted-worker-account-bound-dispatch.md), [114](../architecture/adr/114-project-memory-ceiling-and-dispatch-policy.md) | ADR-082 lines 423–448 support exact selection and model precedence. Strengthen the comparison before writing, including public aliases. Preserve accepted task identity, original deadline and durable result evidence. ADR-114 lines 84–104 require current dispatch checks. Only the existing five-field projection is covered. D2 must govern any new compilation of components before RF-08. |
| D5 | **Requires new ADR** · [010](../architecture/adr/010-self-extending-agent-plugin-system.md), [024](../architecture/adr/024-context-command-active-connector-semantics.md), [061](../architecture/adr/061-capability-oriented-mesh-architecture.md), [092](../architecture/adr/092-credential-purpose-and-mixed-principal-authentication-boundary.md), [093](../architecture/adr/093-native-execution-channel-and-inference-routing-contract.md), [094](../architecture/adr/094-account-scoped-execution-credential-authority.md), [105](../architecture/adr/105-operator-actor-identity-and-human-approval-provenance.md) | Plugin lifecycle, connector access, account capability, execution credential and administrator authentication have different purposes. None establishes an owned proposal, authorization spend or delegated Familiar append. RF-07 and RF-13 need explicit decision custody. Keep the Chat model proposal-only even where Guardian may later commit under a live grant. |
| D6 | **Aligned with existing ADR(s)** · [058](../architecture/adr/058-imprint-ui-deprecation-and-identity-ownership.md), [064](../architecture/adr/064-orthogonal-ui-material-personalization.md), [082](../architecture/adr/082-persona-profile-manifest-and-binding-authority.md) | Keep Guardian identity and token-driven materials. The product documents explicitly limit the existing editor to local, non-conversational use. Adding separately invoked assistance needs the RF-02-T02 contract change and D5 authority. Never turn Build or Test into a provider or save path. |
| D7 | **Requires new ADR** · [004](../architecture/adr/004-retrieval-policy-as-control-plane.md), [013](../architecture/adr/013-verified-personal-facts-context-injection.md), [016](../architecture/adr/016-continuity-governance-surface-contract.md), [058](../architecture/adr/058-imprint-ui-deprecation-and-identity-ownership.md), [084](../architecture/adr/084-unified-account-owned-memory-store.md), [112](../architecture/adr/112-trusted-worker-account-bound-dispatch.md), [114](../architecture/adr/114-project-memory-ceiling-and-dispatch-policy.md) | Retrieval policy, verified active facts and source lifecycle remain independent filters. ADR-084 lines 13–47 limit delegated preference promotion to UMS. ADR-114 preserves explicit history grants and the strictest applicable Project ceiling. Neither confers standing Familiar access. The frozen one-request rule conflicts with D7’s new standing option. |
| D8 | **Requires new ADR** · [065](../architecture/adr/065-guardian-managed-repository-onboarding-boundary.md), [071](../architecture/adr/071-connections-control-plane-boundary.md), [075](../architecture/adr/075-connections-knowledge-category-and-content-capabilities.md), [081](../architecture/adr/081-project-ownership-authority.md), [092](../architecture/adr/092-credential-purpose-and-mixed-principal-authentication-boundary.md), [094](../architecture/adr/094-account-scoped-execution-credential-authority.md), [112](../architecture/adr/112-trusted-worker-account-bound-dispatch.md) | ADR-065 requires a canonical Project binding. ADR-071 lines 43–74 separate setup, access, health and server custody. ADR-075 lines 63–77 cover bounded discovery/read only. No existing grant extends to an arbitrary worktree, fetch transport or remote write. RF-14 and RF-15 require explicit direction-specific authority. |
| D9 | **Aligned with existing ADR(s)** · [069](../architecture/adr/069-codexify-beta-runtime-support-boundary.md) | The release register and ADR-069 control claims per surface and environment. RF-16 qualification, RF-17 independent replay and the final human decision remain required. The operating profile and separately gated Preview cannot be promoted by this receipt. |

**Status qualifications.** ADR-082 line 232 reflects the earlier proposed status of ADR-058. ADR-058 lines 27–44 explicitly record its later acceptance on 2026-09-05. ADR-061 is a principle, ADR-091 is bounded, ADR-092 records partial implementation, and ADR-112 says implementation pending at the evidence revision. The later ADR-112 amendment on main applies only within its own limits. The six records [022](../architecture/adr/022-guardian-intent-spine-and-cross-surface-control-plane.md), [036](../architecture/adr/036-campaign-runner-provider-adapter-contract.md), [037](../architecture/adr/037-campaign-runner-pi-provider-broker.md), [039](../architecture/adr/039-operator-user-access-boundary.md), [050](../architecture/adr/050-event-driven-campaign-control-plane.md), [062](../architecture/adr/062-provider-capability-model-contract.md) remain **Proposed** at the reviewed base and cannot authorize these changes.

#### Exact proposed paths for the open decisions

These five paths are **proposals for review**, each classified **Requires new ADR** for the uncovered part. The directory exists on both trees. None of the five files exists on either tree. No number, path approval, draft, accepted replacement, index change or write permission is implied. The operator must confirm the actual record paths and effective revisions through the governing process. Any change to existing accepted meaning requires an explicit **Supersedes existing ADR** decision naming the affected record and scope first.

| Applies to | Proposed path | Minimum decision needed |
| --- | --- | --- |
| D2 and the uncovered part of D4 | `docs/architecture/adr/proposed/familiar-package-and-guidance.md` | Resolve the protocol, safe container/parser limits, source retention, host schema, guidance compilation, ordering, budget and failure rules. |
| D3 | `docs/architecture/adr/proposed/familiar-revision-custody-and-recovery.md` | Define immutable custody, lawful erasure, retention, dependent pins, lineage, archive compatibility, recovery and refusal of unsafe rollback. |
| D5 | `docs/architecture/adr/proposed/familiar-mutation-and-autopilot.md` | Specify proposal identity, real actors, decision lifecycle, revocation ordering, one-use spend, standing grant ceilings, transactional append and durable replay. |
| D7 | `docs/architecture/adr/proposed/familiar-iddb-consent-and-portability.md` | Define separate consent modes, eligible inputs, recipient and purpose, standing policy custody, revalidation, withdrawal, private derivation and separately authorized portable wording. |
| D8 | `docs/architecture/adr/proposed/familiar-git-synchronization.md` | Separate local read/write, remote fetch and conditional publication. Specify targets, non-bearing credential references, conflict handling, revocation and outcome reconciliation. |

### Upstream reconciliation

**D3 remains open.** The working base is the reviewed RF-01 commit. The exact candidate for review is [main `2d6929712188e97ceb672562dac4b730984dd7ca`](https://github.com/Resonant-Jones/Codexify/commit/2d6929712188e97ceb672562dac4b730984dd7ca), tree `ef9ca5a3a370eade9bd5fc9d56dc3274d343accb`, observed 2026-12-26 UTC. It preserves the revert in history and the structured content work. It also contains a subsequent, independently introduced Recall index with the same bytes. It does **not** preserve the absence of that index. Accepting this candidate therefore requires an explicit interpretation of the revert requirement.

I read `refs/heads/main` with `git ls-remote`, fetched the exact object with `git fetch --quiet --no-tags --no-write-fetch-head --no-recurse-submodules origin 2d6929712188e97ceb672562dac4b730984dd7ca`, and inspected the two histories without checking out either candidate. The [GitHub comparison](https://github.com/Resonant-Jones/Codexify/compare/7f48935103dc91daf526546c311d7a8af614fab6...2d6929712188e97ceb672562dac4b730984dd7ca) and local `git merge-base` agree on `eacd417c6cd7ddde5edac868e7eca9f1d4f2e6af`. Before this receipt, the histories had two Campaign-only and 22 main-only commits. The three-dot comparison covers 213 changed paths from their common ancestor on main. The direct tree comparison covers 215, including the two branch-only documents. Neither is a fast-forward of the other. No merge, rebase, reset, cherry-pick, migration, publication or branch switch occurred.

#### Source graph

For each of nine snapshots I resolved `backend/alembic.ini` to `guardian/db/migrations/versions/`, enumerated the tracked Python blobs with `git ls-tree -r`, read them with `git cat-file --batch` and parsed the literal revision assignments with Python AST. Each graph had unique IDs, no missing parents, no extra dependency edges, a complete topological order, one root and one head matching that revision’s published count and head. This verifies source ancestry only.

| Observed revision | Head / count | Significance |
| --- | --- | --- |
| Construction `eacd417c6cd7ddde5edac868e7eca9f1d4f2e6af`, accepted Campaign `cb91310494a2e0184d26485391960284c2d5303e`, RF-01 `7f48935103dc91daf526546c311d7a8af614fab6` | `c43a20261217` / 165 | #1157 introduced the witness index after `7be58bd22104`, itself the join of `d8f127a9ce60` and `8e31d6af409b`. The two documentation commits leave the graph unchanged. |
| #1160 `5321544795b6df02c79608ca000371cfd7ef82c4` | `7be58bd22104` / 164 | The revert removed the unqualified #1157 work. Preserve that historical disposition. |
| #1144 `d3bc85e23f253062915d938e9157a9f72bd82ddd` | `28f81267de53` / 168 | The RF-01 upstream observation. The structured branch runs from `4f89a1c72e6d` through `f4b73d8a2c10`, `fb390e27d614`, `c1a2b3d4e5f6`. The graph-only join attaches that tip to `7be58bd22104`. |
| [Last first-parent revision before #1169](https://github.com/Resonant-Jones/Codexify/commit/32ae49521141ca24548051d39b1610c6bb0b1f2f) · `32ae49521141ca24548051d39b1610c6bb0b1f2f` | `28f81267de53` / 168 | Structured content present and the reverted index absent. This is a comparison point for a strict absence requirement, never an automatic fallback. |
| #1169 `a40ec7ad5827e14ac70047356f08004f99a9c0ac` | `e45a20261222` / 170 | `144059ef2cfb12509cf8809af8477cef509a241d` reintroduced `c43a20261217`. [The new join](https://github.com/Resonant-Jones/Codexify/blob/2d6929712188e97ceb672562dac4b730984dd7ca/guardian/db/migrations/versions/e45a20261222_add_chat_evidence_admission.py) has parents `28f81267de53` and `c43a20261217` and adds attempt controls. |
| #1172 `688086355e658f552d04a439be10f8e84226ac3b`, #1174 `2d6929712188e97ceb672562dac4b730984dd7ca` | `e45a20261222` / 170 | The GOV-03 sequencing exception and ordinary-chat binding retain that graph. [Current phase](https://github.com/Resonant-Jones/Codexify/blob/2d6929712188e97ceb672562dac4b730984dd7ca/docs/architecture/00-current-state.md#L30) agrees. |

All 165 RF-01 migration blobs, including the [index](https://github.com/Resonant-Jones/Codexify/blob/2d6929712188e97ceb672562dac4b730984dd7ca/guardian/db/migrations/versions/c43a20261217_add_recall_witness_lookup_index.py) at `bd14df8dc74454ca5c79dfd246873dcc90c92245`, match the new tip. The five added revisions are the three structured revisions, their merge and the attempt-control merge. No parent was rewritten. The latter adds monotonic `cancel_requested_at` and `recall_admitted_at` facts and refuses downgrade if either would be lost. Do not reapply #1157, synthesize a second merge, drop a parent or stamp around a divergence.

**Decision needed before integration.** If preserving #1160 means honoring its history and the later gated reintroduction, explicitly accept the current candidate and its changed scope. If it requires the index to stay absent, reject that candidate and decide separately whether to authorize the older comparison point or a different verified base. The older tree omits subsequent work, including GOV-03 and the ordinary-chat binding. It cannot safely be assumed compatible with a database already stamped at the index or newer join. Recheck the selected source, physical database lineage, readers, protected facts, restore and rollback on authorized disposable infrastructure before affected work. No database was contacted.

The proposed IDs `5c8d7ffb7db6` (RF-04-T01), `2c81de3cecf8` (RF-07-T02) and `9d98ca36b748` (RF-13-T01) were absent from all nine graphs. They remain unreserved. Only if the 170-revision graph is accepted and unchanged would the first transition extend `e45a20261222`. Resolve each live parent and count again at its own gate.

### Affected Task Specs

I checked the 75 packets in frozen order, including predecessors, `Allowed Files`, pre-reads, explicit check paths, directories and named ADRs. The 194 distinct authorized targets comprise 63 accepted files, 56 planned product, test or contract files and 75 receipts. All 39 target directories exist. Both upstream comparisons retained the existing inputs and had no filename collision with any planned creation. The reviewed tree contains 26,420 tracked paths and the mainline candidate 26,524. The RF-01 receipt exists on the Campaign branch alone. All 89 named test paths were available or scheduled for creation no later than their first required check.

**Current candidate.** Across the 73 tasks after this receipt, 14 changed edit targets and seven other changed literal inputs affect 40 distinct tasks. This table lists writers once, then any additional readers or checks. File overlap triggers reinspection, not a claim of a textual conflict. Shared first reads such as the release register and architecture README apply to all tasks.

| Changed path relative to the reviewed tree | Later writers | Other explicit pre-reads or checks |
| --- | --- | --- |
| `docs/architecture/00-current-state.md` | RF-04-T01, RF-07-T02, RF-13-T01 | RF-02-T02, RF-05-T03, RF-17-T01, RF-17-T02, RF-17-T03 |
| `docs/architecture/account-export-restore-contract.md` | RF-17-T02 | RF-04-T01, RF-04-T02, RF-04-T04, RF-04-T05, RF-05-T03, RF-06-T03, RF-07-T02, RF-07-T05, RF-07-T07, RF-09-T07, RF-12-T03, RF-13-T01, RF-14-T01, RF-16-T01, RF-16-T02, RF-17-T01 |
| `docs/architecture/adr/adr-index.md` | — | RF-02-T02, RF-17-T03 |
| `docs/architecture/chat-runtime-contract.md` | — | RF-07-T08, RF-08-T01, RF-08-T02, RF-08-T03, RF-08-T04, RF-09-T08, RF-11-T02, RF-11-T04, RF-11-T05, RF-16-T04, RF-16-T07, RF-17-T01 |
| `docs/architecture/data-and-storage.md` | — | RF-04-T01, RF-04-T02, RF-04-T03, RF-04-T04, RF-04-T05, RF-05-T03, RF-07-T02, RF-07-T05, RF-07-T07, RF-10-T01, RF-13-T01, RF-13-T03, RF-13-T04, RF-16-T02 |
| `frontend/src/components/persona/layout/AppShell.tsx` | — | RF-09-T01, RF-09-T04 |
| `frontend/src/features/chat/GuardianChat.tsx` | RF-11-T05, RF-12-T04 | RF-16-T07 |
| `guardian/command_bus/invoke.py` | — | RF-07-T06, RF-07-T08, RF-11-T04 |
| `guardian/command_bus/manifest.py` | — | RF-07-T06 |
| `guardian/command_bus/store.py` | — | RF-07-T02, RF-07-T03 |
| `guardian/core/chat_completion_service.py` | RF-08-T03, RF-11-T02, RF-11-T04 | — |
| `guardian/core/pgdb.py` | RF-04-T04, RF-04-T05, RF-07-T08, RF-08-T04 | — |
| `guardian/db/models.py` | RF-04-T01, RF-07-T02, RF-13-T01 | RF-04-T02 |
| `guardian/protocol_tokens.py` | RF-03-T01 | — |
| `guardian/routes/chat.py` | RF-07-T08 | RF-09-T08 |
| `guardian/services/account_export.py` | RF-04-T04 | — |
| `guardian/services/account_restore.py` | RF-04-T05 | RF-16-T02 |
| `guardian/tasks/types.py` | RF-08-T03 | RF-16-T04 |
| `guardian/workers/chat_worker.py` | RF-08-T04 | RF-16-T04 |
| `tests/core/test_chat_completion_service_tool_loop.py` | RF-11-T02, RF-11-T04 | RF-16-T04 |
| `tests/core/test_chat_tool_exposure.py` | RF-11-T04 | — |

**ADR and comparison coverage.** [ADR-112 on main](https://github.com/Resonant-Jones/Codexify/blob/2d6929712188e97ceb672562dac4b730984dd7ca/docs/architecture/adr/112-trusted-worker-account-bound-dispatch.md#L12-L27) is the only changed ADR named explicitly by the downstream packets. Recheck RF-08-T03, RF-08-T04, RF-11-T01, RF-11-T02, RF-11-T04, RF-12-T01, RF-12-T02, RF-12-T03, RF-15-T01, RF-15-T02, RF-15-T03, RF-16-T04. Six of these are additional to the table (RF-11-T01, RF-12-T01, RF-12-T02 and RF-15-T01 through RF-15-T03), bringing explicit overlap to **46 distinct downstream specs**. The standing D1 and D9 gates still apply to all 73.

Under the older `32ae49521141` comparison, the changed-input list excludes `docs/architecture/chat-runtime-contract.md`, `guardian/command_bus/store.py` and both test files above. It has 12 changed edit targets and five other literal inputs. RF-07-T03, RF-08-T01 and RF-08-T02 drop out of the direct comparison, leaving 37 directly affected and 43 including ADR-112. This comparison does not discharge any ratification, decision or proof gate.

#### What must survive the base decision

- **Account recovery.** Compare the [reviewed archive contract](../architecture/account-export-restore-contract.md) lines 365–367 and 554–581 with [main’s v12 extension](https://github.com/Resonant-Jones/Codexify/blob/2d6929712188e97ceb672562dac4b730984dd7ca/docs/architecture/account-export-restore-contract.md#L1050-L1069). Structured snapshots, document mappings and attachment custody extend v11. A snapshot selects v12 and must survive full recovery. Do not reuse that version number for Familiar data. Preserve v1/v2 Lens history, explicit old pins, unknown provenance and independent user erasure. Portable export and full account recovery have different contents.
- **Runtime and permissions.** The [GOV-03 decision](https://github.com/Resonant-Jones/Codexify/blob/2d6929712188e97ceb672562dac4b730984dd7ca/docs/architecture/decisions/recall-native-only-sequencing-exception.md), [Recall contract §11.3](https://github.com/Resonant-Jones/Codexify/blob/2d6929712188e97ceb672562dac4b730984dd7ca/docs/architecture/account-history-recall-contract.md#L1225) and [chat contract](https://github.com/Resonant-Jones/Codexify/blob/2d6929712188e97ceb672562dac4b730984dd7ca/docs/architecture/chat-runtime-contract.md#L340-L373) narrow one native current-Project path. Normal worker startup supplies no private reader. Do not transfer that sequencing exception, its Command Bus path, one-handoff admission or synthetic proofs to Familiar personalization. Preserve cancellation ordering, accepted source revision, deadline, private run redaction, structured document selection and the thread-bound result witness. A completed mutation retry reads a recorded outcome. It cannot replay admitted private evidence.
- **Editor and support.** Reconcile Spaces navigation, selected documents, composer changes, identity and existing Lens controls against the selected tree. The [two original references](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#visual-references) remain bound to RES-67 as REF-01 `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` for navigation and inspection and REF-02 `285c1630-24f2-4831-8ee7-bfc1c30e0041` for Codexify presentation and configuration. [RF-01 records the verified digests](https://github.com/Resonant-Jones/Codexify/blob/7f48935103dc91daf526546c311d7a8af614fab6/docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md#L93-L106). Neither dictates architecture. No UI work here. Retrieve, verify and inspect the originals again at each applicable packet. Stop on unavailable evidence.
- **Qualification.** The upstream [ADR-067 amendment](https://github.com/Resonant-Jones/Codexify/blob/2d6929712188e97ceb672562dac4b730984dd7ca/docs/architecture/adr/067-operator-approved-derived-chroma-retirement.md#L5-L23) affects the Compose environment, outside the explicit ADR count above. Respect single-owner Chroma, changed worker configuration, the internal structured-content profile and all existing quarantine boundaries. The [current release register](../architecture/00-current-state.md) retains local Docker Compose `v1-local-core-web-mcp` with local inference and cloud disabled. Its omitted profile route and quarantined IDDB prevent assuming a mounted full-studio witness. An approved isolated target, real proof resources, independent reviewer and separate external test authority are still needed for the corresponding gates.

### Reacceptance and stop

**D7 requires a revised, explicitly reaccepted scope.** [RF-12-T01](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#rf-12-t01) permits one short-lived choice for exactly one request and denies authority from an old decision. It cannot implement standing consent as written. Preserve that one-shot guarantee. Keep participation off by default. A live standing policy would need a separate affirmative, revocable decision and an eligibility check for each use. A stored earlier request must never become standing consent.

| Boundary | Required resolution before progression |
| --- | --- |
| Consent custody and recovery | Reconcile RF-04-T04, RF-04-T05 and RF-07-T02 with a distinct, versioned source of consent, time limits, withdrawal ordering, evidence retention and inactive recovery. RF-12-T01 covers `guardian/services/familiar_personalization.py`, `guardian/routes/persona_profiles.py`, `tests/services/test_familiar_personalization.py` and `tests/routes/test_iddb_settings_routes.py` plus its receipt. RF-13-T01 comes later and governs mutation grants. Neither licenses a new consent table. If existing custody is insufficient, return exact model, migration, recovery and test paths for reacceptance before any write. |
| Consent enforcement | Revise RF-12-T01 for both modes. Reconcile RF-12-T02, RF-12-T03 and RF-12-T04 for live rechecks before read and handoff, recipient or target change, retry, expiry, revocation, sign-out, separate portability review and both surfaces. Review RF-11-T02 through RF-11-T05 and RF-13-T02 through RF-13-T05 for separation of model proposals, consent and mutation. |
| Denials and publication | Reaccept changed cases in RF-16-T03 and RF-16-T07. Recheck RF-06-T03, RF-09-T07, RF-14-T01, RF-15-T03, RF-16-T02, RF-16-T05 and RF-16-T08 for restored authority, canary leakage or unreviewed portable derivatives. RF-17-T01 through RF-17-T03 must use the reaccepted baseline. These checks stay within the existing sequence. |

**D5 is distinct.** The [frozen decision and commit rules](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#state-and-authority-invariants) and RF-13-T01 through RF-13-T05 already anticipate bounded delegation. RF-07-T01 through RF-07-T07 retain the ordinary review and restoration path. RF-09-T06, RF-10-T04 and RF-11-T01 through RF-11-T05 preserve explicit user review and proposal-only model tools. RF-13-T04 permits a live eligible grant to replace repeated manual approval for a bounded revision only. It must reuse RF-07-T05’s transaction. A human decides grant issuance. A model cannot approve, commit or grant itself authority. A grant never covers creation, mixed or sensitive edits, restoration, identity reads, activation or Git. Exact eligible operations, size, use, cost, time, lock ordering, withdrawal and audit rules still require the D5 record. Reaccept any change to these packets, their paths or proof before use.

**Remaining decision boundaries**

- **D2 and D4.** RF-03-T01 through RF-03-T03, RF-05, RF-06, RF-07-T08, RF-08, RF-09-T08 and RF-16-T01/T04 require a closed file grammar, supported container list, parser depth, file count, byte and expansion caps, encoding and collision policy. Reconcile the introduction, manifest, license and install-profile rules in the [pinned comparison](https://github.com/Resonant-Jones/Codexify/blob/7f48935103dc91daf526546c311d7a8af614fab6/docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md#L162-L175). No automatic adoption of 1.1 composition. Decide the host mapping, allowed roles, placement of 05, delimiters and budget refusal. Preserve ADR-082’s five fields, v1 compatibility and v2 inheritance. If a boundary does not fit, refuse the affected operation or require revised input. Never silently omit it.
- **D3.** RF-04, RF-05-T03, RF-07-T02/T05/T07, RF-10, RF-13-T01 and RF-16-T02 depend on the selected graph, retention and recovery. Resolve who may erase what and when, how to handle dependent pins, tombstones, backups, evidence and cascades, and how to prevent resurrection. Compare [the data model](../architecture/data-and-storage.md), [recovery and retention decision](../architecture/account-recovery-and-conversation-retention-decision.md) and [archive contract](../architecture/account-export-restore-contract.md) with `guardian/db/models.py` lines 5211–5359 at RF-01. Ordinary history protection cannot cancel erasure rights. Keep attribution where lawfully retained. Never manufacture a missing actor, ancestor or binding.
- **D6.** [RF-02-T02](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#rf-02-t02) may align only `docs/architecture/persona-studio.md`, `docs/architecture/persona-studio-spec.md`, `docs/architecture/design/persona-studio-design-contract.md` and its own receipt after clearance. Their current limits at lines 19–36, 29–43 and 37–94 respectively remain effective. RF-09 through RF-11, RF-12-T04 and RF-16-T06/T07 must preserve existing frames, materials, canonical tokens, account isolation, local drafts and non-persistent previews. The shared operation needs separate invocation, visible source, authorship, correction, refusal and verified readback.
- **D7.** Apply both `docs/iddb_policy_v1.md` and `docs/guardian/iddb_policy_v1.md` (identical at RF-01), the [identity precedence contract](../architecture/identity-precedence-contract.md) and the [account history contract](../architecture/account-history-recall-contract.md). Determine eligible categories, source states, duration, audience, proof of consent, revocation, restricted derivation and disposal. Deny access through hidden history, summaries, tools, model context or alternate retrieval. A standing grant for personalization cannot replace a required explicit history grant or authorize committing or exporting a private fact.
- **D8.** RF-14, RF-15, RF-16-T05 and RF-16-T08 need an authorized account and Project binding, contained subtree, clean target and reviewed base, direction, repository, ref, action, audience, expiry and revocation. Define partial-effect recovery, object closure and exact readback before retry. [Repository onboarding](../architecture/repository-onboarding-authority-contract.md) and [Connections](../architecture/connections-control-plane.md) cannot supply these new rights. Keep offline operation viable. No approved disposable external destination or publication right is inferred.

#### Invariant check and gate result

These are decision-level checks against the frozen register and the effective records. The proposed implementation still owes both successful and refusal witnesses.

| Invariant tested | Disposition on a conflicting input | Future witness |
| --- | --- | --- |
| Guardian owns runtime behavior. Import carries no authority. | Reject any package-selected owner, grant, executable adapter or override of Guardian, user identity, safety or current policy. Preserve the existing priority of independent conversation/model inputs. | RF-03-T03, RF-08-T02 through RF-08-T04, RF-16-T01/T04 |
| Draft, commit and activation are separate. | A preview or consent cannot append. A saved head cannot move an existing pin. A changed head or prior pair fails activation before mutation. | RF-07-T05/T08, RF-09-T06/T08, RF-16-T04/T06 |
| IDDB informs only. | No applicable current consent means no retrieval for this purpose. Retrieval alone cannot authorize a portable rewrite, approval, append or sharing. No alternate context source can recover denied material. | RF-12-T01 through RF-12-T04, RF-16-T03/T05/T07 |
| Standing authority cannot expand itself. | A revoked, expired, exhausted, changed or overbroad grant cannot spend. An exact completed retry reads the old outcome. It cannot resurrect withdrawn authority or mint another right. | RF-13-T01 through RF-13-T05, RF-16-T03/T07 |
| Git is optional and never controls runtime. | No binding or no scoped action means no transfer. A moved ref, ambiguous write or unapproved input cannot force an update, append or activate. | RF-14, RF-15, RF-16-T05/T08 |
| Preserve attribution and user erasure rights. | Reject pointer rewind, ordinary history deletion, fabricated legacy attribution and authority replay on restore. Resolve authorized retention and erasure conflicts explicitly before storage changes. | RF-04, RF-07-T07, RF-10-T04, RF-16-T02 |
| Release remains HOLD. | Reject promotion based on architectural consent, passing repository checks, an inactive route or another environment’s results. | RF-16 and RF-17, including RF-17-T03 human acceptance |

**Gate result.** All nine operator dispositions are present. Five governing proposals remain open. D3 lacks a selected integration base and D7 conflicts with the current request-only scope. D6 requires explicit contract alignment. No accepted ADR is superseded. New requirements, additional paths or changed meanings need an attributable decision and an exact reaccepted revision with its digest, limits, checks and unchanged serial dependencies. Preserve the 75 approved identities and 74 edges. Do not create extra work lanes or infer approval from this inventory.

The next node is [RF-02-T02 / RES-70](https://linear.app/resonant-constructs/issue/RES-70), blocked. Require independent disposition on this exact receipt, effective approved governing records, the operator’s base and integration decision, acceptance of revised scope and explicit authority to proceed. The current instruction specifically withholds automatic continuation even after green checks.

### Validation

**Executor evidence for RF-02-T01.** This is a check of the decision record. No automated product-runtime checks apply to this documentation-only change. The exact validation commands and one-file Git block appear above.

| Acceptance criterion | Result | Evidence |
| --- | --- | --- |
| Attribute and bind the predecessor decision | passed | Matched both full published documents to repository content, their SHA-256 values and the RF-01 tree. Verified the named operator, independent AI reviewer, submission time, discovery-only disposition and reproducible acceptance digest. |
| Record and reconcile D1–D9 | passed | Parsed the decision rows in order and compared all nine labels with the submitted dispositions. Matched every row’s ADR links to the frozen register and verified 32 accepted and six proposed statuses. Verified five proposed names are unused on both trees. |
| Test unresolved conditions and conflicts | passed | Compared D5 with the existing RF-13-T04 transactional path, D7 with RF-12-T01’s single-use restriction, D6 with the local-only editor documents and D4 with ADR-082’s projection ceiling. Tested that the receipt carries the conflict, open decisions and withheld permissions. The checks confirm the stop. They do not satisfy the missing gates. |
| Return the exact integration question | passed | Confirmed nine source graphs, matched every existing migration blob and enumerated direct and ADR overlap from the frozen packets for both comparisons. Checked 75 task IDs and 74 immediate predecessor links. The checkout stayed at RF-01 throughout reconciliation. |
| Preserve scope and release | passed | Preflight clean. Only the named receipt at validation. No code, schema, ADR, Campaign or RF-01 change. No RF-02-T02 artifact. The qualified-release boundary remains HOLD. |

**Commands and diagnostics**

1. `git rev-parse HEAD` returned `7f48935103dc91daf526546c311d7a8af614fab6` before commit. The prescribed `git ls-files --error-unmatch` found all nine input paths.
2. `python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets` first exited 1 in the pointer-only checkout. Of 890 cases, 749 passed, 104 failed and 37 had setup errors. At `tests/architecture/test_guardian_evidence_packet_bridge_fixture.py:63`, `json.loads` received a Git LFS pointer beginning with `version https://git-lfs.github.com/spec/v1`. The evidence validators needed the JSON payloads.
3. Used a separate local validation clone at the same commit and tree. Verified the SHA-256 and byte length of every one of 724 JSON paths (683 distinct cached objects), materialized them with `git lfs checkout "*.json"` and verified the bytes again. Confirmed a clean checkout, then copied only this receipt and compared it byte for byte. The same frozen pytest command **passed all 890 cases** there with no skips or weakened assertions. Pytest also emitted a deprecation warning for unset `asyncio_default_fixture_loop_scope`. No dependency, test, Git LFS pointer or source file in the Campaign checkout was edited to obtain the pass.
4. `make PYTHON=python3 docs` passed both document validation and diagram freshness in both checkouts. The prescribed `git diff --check` was clean. `git status --short` showed only `?? docs/tasks/TASK_2026_12_21_002_ratify_familiar_boundaries.md`. The staged whitespace and name checks in the Git block cover the new file.
5. Both frozen-file comparisons returned no diff. The two SHA-256 values match the decision register. At closeout, record the one local commit, its parent, tree, receipt digest and final clean status outside this file to avoid self-reference.

**Documentation follow-through.** This receipt is the only repository change. No product symbol or governing document changed. The three Persona Studio documents await RF-02-T02 clearance. Keep verified product and account-recovery documentation at RF-17-T02 after independent reconciliation. This operator record does not confer an administrator token, Familiar grant, IDDB consent, Git credential, deploy authority or release acceptance.

**Completion proof** (`completion_proof`). The executor submits this receipt as `proof_pending` for RF-02-T01 under the [gate artifact contract](../architecture/execution-ledger-gate-artifacts-contract.md). Preserve the distinct `proof_accepted` disposition for RF-01 discovery. No later work is eligible under this instruction.
