# CX-FAMILIAR-STUDIO · Runtime Familiar Studio

**Construction packet CX-FAMILIAR-STUDIO-00 · Awaiting operator acceptance**

[RES-67 in Linear](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) · [Operating rules](#operating-rules) · [Visual references](#visual-references) · [Evidence register](#evidence-register) · [Ratification register](#ratification-register) · [Qualification](#qualification) · [Construction checks](#construction-checks) · [Task Specs](#task-specs)

Evolve Codexify’s Lens Editor so an author can inspect a Familiar, edit individual components, review a change, commit it and explicitly select a saved revision for a conversation. Guardian continues to decide what may run. The author can also review Guardian suggestions in Chat, recover previous work and take the supported package away without a Codexify service or Git account.

**Stop here at construction.** The operator must accept the exact Campaign revision before registration or RF-01. No acceptance, ratification, implementation, production action or release qualification is recorded by this file. Keep the frozen packet as the contract and record decisions and progress separately.

| Field | Value |
| --- | --- |
| Canonical source | `docs/Campaign/cx-familiar-studio.md` |
| `campaign_id` | `2026-12-21::cx_familiar_studio::001` |
| `campaign_slug` | `cx_familiar_studio` |
| `depends_on` | `[]` |
| Workflow | Architecture-Impact · Campaign construction · documented contracts and inspected code paths |
| Construction base | `work` at `eacd417c6cd7ddde5edac868e7eca9f1d4f2e6af` |
| Operator review | One objective, 75 Task Specs, 74 immediate predecessor edges, one active task maximum |
| Start and finish | [RF-01-T01](#rf-01-t01) through [RF-17-T03](#rf-17-t03) |

## Linear sequence

Within each row, follow the linked task numbers left to right. The first task depends on the previous row’s last task. The first row has an external acceptance gate and no predecessor. Milestones, checkpoints and Linear registration do not add nodes.

| Milestone | Prerequisite | Ordered Task Specs | Required outcome |
| --- | --- | --- | --- |
| **RF-01** Architecture reconciliation and implementation inventory | Acceptance and registration | [T01](#rf-01-t01) | Reproducible source inventory and questions for the operator. |
| **RF-02** Architecture ratification and governing ADR alignment | RF-01-T01 | [T01](#rf-02-t01) → [T02](#rf-02-t02) | Attributable decisions and consistent governing text before code. |
| **RF-03** Canonical Runtime Familiar package contract | RF-02-T02 | [T01](#rf-03-t01) → [T02](#rf-03-t02) → [T03](#rf-03-t03) | Typed, lossless authored source with an explicit Lens mapping. |
| **RF-04** Native revision persistence and lineage | RF-03-T03 | [T01](#rf-04-t01) → [T02](#rf-04-t02) → [T03](#rf-04-t03) → [T04](#rf-04-t04) → [T05](#rf-04-t05) | Owned immutable revisions, reads and account recovery. |
| **RF-05** Existing Lens compatibility and migration posture | RF-04-T05 | [T01](#rf-05-t01) → [T02](#rf-05-t02) → [T03](#rf-05-t03) | Proven legacy reads, saves, drafts and lossless upgrade posture. |
| **RF-06** Safe package ingestion, draft preparation and export | RF-05-T03 | [T01](#rf-06-t01) → [T02](#rf-06-t02) → [T03](#rf-06-t03) | Bounded untrusted input and independent portable output. |
| **RF-07** Governed proposal, mutation, approval, commit, restoration and activation | RF-06-T03 | [T01](#rf-07-t01) → [T02](#rf-07-t02) → [T03](#rf-07-t03) → [T04](#rf-07-t04) → [T05](#rf-07-t05) → [T06](#rf-07-t06) → [T07](#rf-07-t07) → [T08](#rf-07-t08) | One reviewed write path and a separate verified thread switch. |
| **RF-08** Guardian runtime resolution and revision integration | RF-07-T08 | [T01](#rf-08-t01) → [T02](#rf-08-t02) → [T03](#rf-08-t03) → [T04](#rf-08-t04) | The accepted pin survives dispatch and matches the result. |
| **RF-09** Lens Editor reconstruction | RF-08-T04 | [T01](#rf-09-t01) → [T02](#rf-09-t02) → [T03](#rf-09-t03) → [T04](#rf-09-t04) → [T05](#rf-09-t05) → [T06](#rf-09-t06) → [T07](#rf-09-t07) → [T08](#rf-09-t08) | Mounted explorer, editable sources, retained controls and whole-page intake. |
| **RF-10** Revision dashboard, provenance, diffs and restoration | RF-09-T08 | [T01](#rf-10-t01) → [T02](#rf-10-t02) → [T03](#rf-10-t03) → [T04](#rf-10-t04) | Inspectable ancestry and reviewed restoration by append. |
| **RF-11** Guardian conversational authoring | RF-10-T04 | [T01](#rf-11-t01) → [T02](#rf-11-t02) → [T03](#rf-11-t03) → [T04](#rf-11-t04) → [T05](#rf-11-t05) | Editor and Chat share proposal, review and commit. |
| **RF-12** Authorized IDDB personalization | RF-11-T05 | [T01](#rf-12-t01) → [T02](#rf-12-t02) → [T03](#rf-12-t03) → [T04](#rf-12-t04) | Consent, minimized context and a private review boundary. |
| **RF-13** Bounded Autopilot and revocation | RF-12-T04 | [T01](#rf-13-t01) → [T02](#rf-13-t02) → [T03](#rf-13-t03) → [T04](#rf-13-t04) → [T05](#rf-13-t05) | A traceable, limited owner grant with atomic enforcement. |
| **RF-14** Deterministic serialization and optional local Git | RF-13-T05 | [T01](#rf-14-t01) → [T02](#rf-14-t02) → [T03](#rf-14-t03) → [T04](#rf-14-t04) → [T05](#rf-14-t05) | Reproducible files, contained local sync and conflict review. |
| **RF-15** Optional authorized external Git | RF-14-T05 | [T01](#rf-15-t01) → [T02](#rf-15-t02) → [T03](#rf-15-t03) → [T04](#rf-15-t04) | Explicitly scoped remote reads and conditional publication. |
| **RF-16** Integrated qualification | RF-15-T04 | [T01](#rf-16-t01) → [T02](#rf-16-t02) → [T03](#rf-16-t03) → [T04](#rf-16-t04) → [T05](#rf-16-t05) → [T06](#rf-16-t06) → [T07](#rf-16-t07) → [T08](#rf-16-t08) | Reproducible safety, persistence, runtime, portability and browser evidence. |
| **RF-17** Independent reconciliation and operator acceptance | RF-16-T08 | [T01](#rf-17-t01) → [T02](#rf-17-t02) → [T03](#rf-17-t03) | Independent replay, accurate documentation and a finite human decision. |

## Operating rules

### Acceptance and Linear registration

1. Record the operator, time, accepted commit and file digest, repository and working base, authorized scope, permitted execution level, proof authority and any spend, attempt or expiry limits. Distinguish acceptance of the plan from permission for a particular action. Acknowledge the per-task artifact paths and narrow local commits. Record any withheld permissions. The operator retains RF-02 and final acceptance.
2. **Only after acceptance**, re-read [RES-67](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) and all paginated children, including archived, cancelled and completed work. Search the team for each exact task ID, title, slug, canonical path or anchor, equivalent outcomes and linked evidence. Resolve an existing match by scope and identity before creating anything. Reuse a unique matching issue. Preserve its history and unrelated relationships. Stop on competing matches, conflicting parents or links, or unverifiable past closure. Re-read after an uncertain write before retrying.
3. Register one child per approved spec in the order below. Use the ID and imperative title, workflow, concise scope and acceptance, exact source link, predecessor, proof location and applicable attachment IDs. Point to the frozen spec for the full executable packet. Keep user-authored issue history intact. Use the accepted, reachable repository blob URL at `https://github.com/Resonant-Jones/Codexify/blob/<accepted-commit>/docs/Campaign/cx-familiar-studio.md#rf-01-t01`, replacing the commit and fragment for the actual spec. Verify access and anchor. If the commit is local only, stop for an authorized repository link or publication. Never invent a URL or push to make one.
4. Set the parent to RES-67. The first child has no Campaign blocker. Each later child is **blocked by** exactly the previous child. Verify the inverse **blocks** relationship, IDs, anchors, count, both endpoints and absence of duplicates, cycles and forks by reading back all pages. Reconcile before each create and retain the issue-to-task mapping in Linear. No separate gate, milestone or parallel child. Resolve conflicts with existing work through the operator.
5. Mirror readiness, work, review, accepted proof and blockers using the team’s existing statuses. Include redacted proof links and hashes. Issue status cannot start work, approve it, change scope or cure a missing receipt. Correct drift from the repository contract and verified execution record. Keep RES-67 open through the final acceptance gate.

### Persistent execution and recovery

**Authority.** Follow `AGENTS.md`, `docs/Ops/Runner_Protocol.md` and `docs/Ops/codex-development-operator-goal.md`. Apply ADR-020, ADR-028, ADR-066, ADR-068, ADR-069, ADR-100 and ADR-105 to every packet. Read `docs/architecture/campaign-engine-contract.md`, `docs/architecture/campaign-control-plane-contract.md`, `docs/architecture/execution-ledger-gate-artifacts-contract.md` and `docs/architecture/campaign-runner-intention-packet-contract.md`. The symbols in `guardian/agents/execution_ledger_tokens.py` and contracts in `guardian/agents/execution_ledger_contracts.py` govern gate vocabulary. Inspect `guardian/agents/execution_ledger_store.py`, `guardian/agents/campaign_runner_store.py` and `guardian/agents/campaign_continuation_authority.py` for current persistence boundaries. An internal helper does not establish a mounted or autonomous path.

**One operator loop.** Astra uses the highest proven, permitted level for the current task. Level 0 permits direct bounded work within explicit operator scope. At Level 1 prefer a qualified supervised single task with Guardian mediation and independent read-only evaluation. Require separate proof and authority before entrusting a chain to Level 2. Retain the same gates at every level. Never downgrade to bypass a denial. A fresh human decision is unnecessary for routine choices inside an already approved packet.

**Runner limit.** In this tree, `codex_runner/runner.py` checks campaign-level `depends_on` at selection. Its execution loop sorts task IDs and skips prior successes. The zero-padded IDs match that order, but sorting and the stored `dependencies` arrays cannot enforce human decisions or accepted predecessor proof. Do not invoke a full `--execute` pass for this gated chain. Use the existing sequential protocol or a proven, separately authorized single-task lifecycle and apply the gates below before every dispatch. No new scheduler is required.

1. On entry or recovery, read the frozen Campaign and acceptance record, current branch, HEAD, tree, durable task receipts, proof dispositions, prior attempts, blocker and any active envelope. In Guardian reconcile `campaign_goals`, `campaigns`, `coding_work_orders` and `campaign_execution_attempts` with their runs and commit mapping. Preserve work-order identity across attempts. Where the sequential protocol operates directly, reconcile committed task summaries and the attributable review record. Never synthesize Guardian state from Markdown or Linear.
2. Find the longest contiguous proven prefix in frozen order. The **only candidate** is the immediate successor, or the same incomplete task after safe reconciliation. Require accepted predecessor proof, no contradictory evidence, the exact accepted scope, a valid plan, an authorized actor, permitted action classes and unexhausted budget. A recommendation alone grants nothing. Never regenerate the Campaign, silently revise a spec, apply a new base, run ahead or skip a blocked task.
3. Use the existing `intent_scope` and `implementation_plan` gates before execution. Record the candidate’s owner, assumptions, affected boundaries, exact checks, rollback and criterion-to-proof map. A human-only gate stays human. Where downstream dispatch or retry relies on ADR-100, verify an explicit current, unrevoked Campaign-scoped envelope permitting **that** action, bounds, route, funding, credentials and spend. Recheck immediately before dispatch. Green tests and an operator key cannot supply approval.
4. Announce the exact task, files, receipt, checks and commit mode. Run `git status --porcelain` and `git status --porcelain -uall`. Require a clean authorized tree with no other active attempt. After the gate and clean preflight, create the named underscore task artifact from this entry if absent **before edits or tests**. If it exists, verify the prompt, accepted source and attempt history. Never overwrite discrepancies. Keep edits to the explicit file list and this artifact. Check `git status --porcelain` again before validation. Preserve other people’s work.
5. Run the stated checks from repository root on the actual changes. Compare observed positive and negative results with every criterion. Run `git diff --check`. Only the authorized host or runner stages and commits using the task’s Git block. Check each staged list against the intended phase before continuing. Stop at any error. Capture each hash with `git rev-parse HEAD`. Require clean `git status --porcelain` after the last commit.
6. Reconcile `completion_proof` for this exact work order, attempt, tree and evidence. Each required criterion needs `passed` and supporting evidence. Require an attributable successful terminal outcome and `proof_accepted` under the governing review process. Preserve `proof_pending`, `proof_rejected`, `follow_up_required` and `evidence_incomplete` as distinct non-advancing outcomes. A commit, executor summary, test pass or UI status alone never satisfies this gate. Record the review decision outside the frozen packet. Re-evaluate eligibility immediately and persist through the next authorized node.
7. If interrupted, reconcile the current attempt, side effects, partial staging, implementation hash, receipt phase and proof before retry. Preserve an existing implementation commit if only its summary is pending. Do not repeat a write, grant, publication or issue creation with an uncertain result. A permitted mechanical retry keeps the work order and binding, receives a new attempt identity and honors the existing ceiling. Failure of proof, policy or scope requires human resolution. Escalate uncertain or dirty recovery states without discarding work.

### Mandatory stops

Use the exact `<BLOCKER_PROMPT>` format in `docs/Ops/Runner_Protocol.md` with task, run, branch, evidence, missing inputs or exact paths, options, recommendation and next action. Freeze the current node and await the operator. Preserve evidence, redact secrets and do not weaken a check. This applies in addition to each local stop.

- Stop before RF-01 pending Campaign acceptance and registration, at RF-02 for architecture ratification and at RF-17 for an independent reviewer and final human acceptance.
- Stop for a new architectural seam, a required new or superseding ADR, a change to accepted meaning, unresolved protocol conflict, scope drift, unapproved path, lost original, dirty tree, unclear eligibility or conflicting durable state.
- Stop for permissions, repository access, external credentials, destructive actions, unapproved cost or exhausted limits. Production access, deployment, push, merge and release promotion are outside this construction. An authorized synthetic Git test target is distinct from the Codexify repository.
- Stop on a failed, skipped, incomplete, contradictory or ambiguous required proof, unsupported migration, potential loss, identity or credential leak, missing independent reviewer or uncertain side effect. No silent repair, weaker assertion, manufactured evidence, substitute validator or inferred approval.
- End at RF-17-T03. Only independent qualification and explicit final acceptance of the implemented lifecycle complete this Campaign. Leave unmet criteria open. Do not convert gaps into unrequested campaigns.

## Visual references

Open [RES-67 → Resources](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) with authorized Linear access. Retrieve the attachment by UUID, compare the original bytes and SHA-256, then open and inspect the image. The two original PNGs were inspected and verified after upload during construction. Repeat retrieval and visual inspection for every applicable task, including after recovery. Record the ID, digest, observations and affected controls in the receipt. Stop the affected task on missing access, mismatch or unreadable content. A cached description, a thumbnail or a generated lookalike cannot substitute.

### REF-01

[Runtime Familiar Package Explorer · RES-67](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) · PNG · 1093 × 898 px · 200,799 bytes

- Linear attachment `53b7cb0d-8c60-484d-a90b-c1ae553c41a8`
- SHA-256 `6edaff507c5ba97d2667f8bee7a6a739c6275fc8ed428517dfd23d1cf314cf9a`

Use the Moss example for information architecture. Its grouped, ordered component list shows requirement labels, package metadata, license and installation guides. Focus and selection lead to one source detail with frontmatter, version and orientation. Preserve the ability to inspect the manifest. Derive counts and roles from validated input. The example’s dark palette, fonts, sample character and filenames impose no Codexify styling or policy.

### REF-02

[Existing Lens Editor · RES-67](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) · PNG · 1638 × 871 px · 494,762 bytes

- Linear attachment `285c1630-24f2-4831-8ee7-bfc1c30e0041`
- SHA-256 `3cfb6cf030af20a657b85cc933e2f8dd9c7ceeebdd93edecc7d7be4f1dcdbbf4`

Use the current Lens Editor as the visual baseline. A narrower Lens Assistant has local Build and Test with a bounded draft action. The wider Lens Editor has the selector, unsaved status, Revert, Save, identity, description, prompt, style notes and directives. Preserve the scene, native materials, compact controls and responsive frame ownership. The code and design contract establish the below-fold settings. The screenshot alone cannot establish their behavior.

Both references are design evidence. Only the repository’s governing contracts and accepted decisions determine behavior and authority. Use stable issue links and UUIDs throughout. Never store signed download URLs or tokens in receipts.

## Evidence register

### Source precedence and planning conventions

Read `AGENTS.md`, the applicable Axis Node orientation, `docs/architecture/00-current-state.md`, `docs/architecture/README.md`, `docs/architecture/adr/adr-index.md`, `docs/architecture/agent-protocol-operations.md` and `docs/architecture/codexify-constitutional-heuristic.md` before the local pre-read in each packet. Verify the actual path and neighboring tests at the chosen revision. For operational claims, current state prevails, then accepted ADRs and contracts, then the packet, specific code and tests, and older plans. For implementation details, trace the mounted path. Record discrepancies.

- The inspected `work` tree includes PR #1157. Its published source graph has one Alembic head `c43a20261217` across 165 revisions. The upstream `main` observation at `5321544795b6df02c79608ca000371cfd7ef82c4` reverted #1157 via #1160 and has `7be58bd22104` across 164. These are source observations only. Re-resolve the accepted base and head before any migration. Do not transplant a parent or count.
- Current release posture remains `HOLD`. The supported local Docker Compose profile is `v1-local-core-web-mcp` with local inference. Private Preview has separate gates. Source availability, local tests, dated CI and mounted proof each establish different facts. This plan changes no claim about support, production, connectors or live execution.
- The tracked tree has no literal `Prompts/Campaigns` path. The authoring sources used are `docs/Collaborators/task-spec-protocol.md`, `docs/Ops/codexify-issue-template-contract.md`, `docs/Ops/docs-to-issue-compiler-protocol.md`, `docs/workflows/codexify-task-template-standard.md`, `docs/workflows/codexify-architecture-impact-task-template.md` and `docs/skills/codexify-task-prompt-normalizer/SKILL.md`. Compare `docs/Campaign/templates/campaign-runner-intention-packet-template.md` and `docs/Campaign/fixtures/milestone-a-ordinary-single-task.md`. Reconcile any separately supplied governing guideline before applying it.
- The single-file ordered list follows `docs/Ops/Runner_Protocol.md` at the operator-specified path. The gated receipt is a derived record. `codex_runner/README.md`, `codex_runner/prompts/mega_audit.md`, `codex_runner/prompts/audit_report_to_campaign_runner.md`, `codex_runner/prompts/task_file_template.md`, `codex_runner/schemas/mega_audit_output.schema.json` and `codex_runner/schemas/campaign_set.schema.json` describe the distinct audit, compilation and materialization path. An intention packet alone does not load frozen execution state. Never ask a provider to recompile the accepted order on resume.

### Protocol evidence

Use the immutable Runtime Familiars revision [24be6f06882b](https://github.com/Resonant-Jones/Runtime-Familiars/blob/24be6f06882b5e1153212ef5dee0660dbf6b2411/SPEC.md), [validator](https://github.com/Resonant-Jones/Runtime-Familiars/blob/24be6f06882b5e1153212ef5dee0660dbf6b2411/tools/validate.py), [Moss metadata](https://github.com/Resonant-Jones/Runtime-Familiars/blob/24be6f06882b5e1153212ef5dee0660dbf6b2411/packs/moss/PACKAGE.json) and [migration notes](https://github.com/Resonant-Jones/Runtime-Familiars/blob/24be6f06882b5e1153212ef5dee0660dbf6b2411/docs/phase-4-migration-notes.md). Read sections 2, 4–9 and 16–17 and any referenced field definitions. The inspected revision contains no standalone package JSON Schema. The example `$schema` URL supplies no authority to download an external schema or execute a reference.

- Sections 2 and 5 require `00_READ_ME_FIRST.md`, `01_CHARACTER_CORE.md`, `02_VOICE_AND_LANGUAGE.md`, `05_BOUNDARIES.md` and `09_EXAMPLE_DIALOGUE.md`. The package also needs `LICENSE.md`. Roles 03, 04, 06, 07 and 08 are optional. `10_STARTER_SCENARIOS.md` is recommended.
- Section 2 recommends `PACKAGE.json` and individual `INSTALL/` guides. Section 17 requires a valid manifest and at least one installation profile. The validator treats missing manifest as a warning and lists `00_READ_ME_FIRST.md` as recommended. Resolve authoring diagnostics versus valid export at RF-02. Show omissions honestly in an inert draft.
- The heading reports 1.0.0. The Phase 4 notes discuss 1.1.0, including composition, modes and provenance. Record the supported subset, versions and unsupported-field behavior explicitly. A file example or mode definition cannot activate stacking, field operations, policy, permissions or external tools. The earlier `docs/specs/persona-compiler-service-v1.md` proposal does not establish a compatible implementation.

### Reuse and gaps

These dispositions classify planning work only. The referenced code establishes seams at the inspected revision. RF-01 rechecks them against the execution base. **UNKNOWN** means the inspected evidence cannot establish the capability. **REPLACE** has no justified target. Preserve a working path until the operator approves and qualifies any migration.

| Disposition | Inspected evidence | Consequence |
| --- | --- | --- |
| RETAIN | `guardian/cognition/system_profiles/manifest.py` defines strict versioned writes and server-assigned revisions. `guardian/db/models.py` separates `PersonaProfile`, `PersonaProfileRevision`, `PersonaProfileBinding` and `PersonaSubject`. | The profile remains the authored aggregate. The subject carries stable attribution. Binding and account or Project authority stay outside the package. Schema version, package version and revision are different values. |
| EXTEND | `guardian/cognition/system_profiles/store.py` has scoped reads, create, update, row locking, expected-revision conflict and no-op handling. `guardian/routes/persona_profiles.py` mounts through `guardian/guardian_api.py` at `/api/persona-profiles`. | Extend the existing append path for source, lineage, review and provenance. A composite key and append convention alone do not prove physical immutability. Audit older optional preconditions before enabling package writes. |
| RETAIN | `guardian/db/migrations/versions/c3d9e1f4a6b8_persist_persona_profile_manifest_binding.py`, `guardian/db/migrations/versions/4f89a1c72e6d_allow_inherited_lens_model_projection.py` and `guardian/db/migrations/versions/d4e0f2a5b7c9_pin_thread_persona_profile_revision.py` | v1 explicit settings and v2 `EXPLICIT` or `INHERIT` survive. Inheritance means three null inference fields. Preserve exact historical pins. Never switch to v1-only readers while v2 exists. ADR-086 grants no bulk unbound-profile cleanup. |
| EXTEND | `guardian/services/account_export.py`, `guardian/services/account_restore.py` and `guardian/core/pgdb.py` already handle the profile registry, revision family, binding and pinned thread. | Preserve validated full-account recovery including older versions and pins. Portable output is a separate allowlisted view. Neither restore nor import grants authority. |
| ADAPT | `guardian/routes/chat.py` exposes `api_chat_select_lens` and `op::guardian.profile.switch`. `guardian/cognition/system_profiles/resolver.py` resolves a thread pair and selects an owned current profile. `frontend/src/features/settings/components/MyGuardianPanel.tsx` invokes selection and reads it back. | Compare the reviewed head and prior state atomically. Never let an arbitrary client revision become the pin. Guard the alternative profile endpoint too. `docs/architecture/thread-lenses-view-layer-contract.md` concerns thread views. |
| EXTEND | `guardian/core/chat_completion_service.py`, `guardian/tasks/types.py`, `guardian/core/chat_persona_attribution.py`, `guardian/workers/chat_worker.py` and `guardian/cognition/system_prompt_builder.py` carry and interpret profile state. | Corroborate `PersonaSelectionSnapshot` and persisted result. The narrow projection carries name, prompt, provider, model and temperature. Broader voice, permissions and retrieval intent require separate effective authority. |
| RETAIN | `frontend/src/components/persona/layout/AppShell.tsx` mounts `/persona-studio`. `frontend/src/components/surface/FrameCard.tsx`, `frontend/src/components/persona/layout/AppShell.css` and `frontend/src/index.css` own shell and material conventions. | Preserve the Dock, scene, spacing, responsive layout and existing controls. No second module shell or global token reset. |
| ADAPT | `frontend/src/features/personaStudio/PersonaStudioPage.tsx`, `frontend/src/features/personaStudio/PersonaPreviewPanel.tsx`, `frontend/src/features/personaStudio/components/PersonaVoicePanel.tsx` and `frontend/src/features/personaStudio/lib/personaStudioConfigurator.ts` | Keep the two frames. Maintain non-provider, draft-only Build and ephemeral Test. Separate explicit Guardian assistance from local actions. Preserve form, host Manifest, Effective and Advanced. |
| EXTEND | `frontend/src/features/personaStudio/personaStudioApi.ts`, `frontend/src/features/personaStudio/personaStudioStore.ts`, `frontend/src/features/chat/GuardianChat.tsx` and `frontend/src/features/chat/components/GuardianThreadApprovalRail.tsx` | Preserve session isolation, acknowledgments and last confirmed revision. Share review components. A generic tool approval is insufficient to authorize a Familiar change. |
| ADAPT | `guardian/core/capability_tokens.py`, `guardian/core/capability_grants.py`, `guardian/core/capability_issuance.py`, `guardian/core/capability_policy.py`, `guardian/extensions/resolver.py`, `guardian/tools/policy.py` and `guardian/tools/approval_tokens.py` | Reuse `CapabilityFamily.PERSONA_PROFILE`, current policy, audience and expiry checks. Existing account-tier grants do not establish scoped revision delegation. |
| RETAIN | `guardian/command_bus/manifest.py`, `guardian/command_bus/permission_profiles.py`, `guardian/command_bus/invoke.py`, `guardian/command_bus/store.py` and `guardian/command_bus/redaction_policy.py` | Check route discovery, permission, exact arguments, attempt, redaction and replay. Separate tool exposure, account decisions, operator decisions and consumed authorization. |
| ADAPT | `guardian/routes/iddb.py`, `guardian/services/iddb_settings_service.py`, `guardian/services/memory_vault_read.py`, `guardian/cognition/prompts.py` and `guardian/services/imprint_proposal_service.py` | Automatic memory consent, a default memory mode, a projection and an Imprint proposal supply no permission to personalize. A separate purpose and policy check is required. |
| RETAIN | `guardian/core/repository_authority.py` resolves a Project binding. `guardian/core/repository_containment.py` checks reads. `guardian/connections/github/credentials.py` and `guardian/connections/github/service.py` cover owned GitHub Knowledge reads. | Neither read containment nor an existing connector authorizes Git writes. The environment-backed `guardian/core/secret_broker.py` and coding-specific `guardian/agents/execution_credentials.py` establish no Git authorization. Revalidate destination, identity, operation and outbound content under separately ratified scope. |
| UNKNOWN | Native protocol support including a lossless parser, portable export, an enforceable one-use Familiar decision, per-component delegation, authorized sync transport and live end-to-end behavior remain unproven in the examined paths. | Reconcile before extending. If a proven implementation already covers an outcome, reuse it and re-scope any conflicting frozen file list with the operator. |

**Token ownership.** Apply `docs/architecture/canonical-token-philosophy.md` and `docs/architecture/runtime-protocol-token-contract.md`. Search `guardian/protocol_tokens.py`, `guardian/core/capability_tokens.py`, `guardian/extensions/tokens.py`, `guardian/agents/execution_ledger_tokens.py` and `frontend/src/contracts/runtimeTokens.ts` before introducing a domain value. Preserve exact wire spellings and tests. Keep package-specific domain terms beside the typed package model. For ratified public statuses, lifecycle states, events or errors, extend the current protocol registry first and verify `tests/contracts/test_protocol_tokens.py` and `frontend/src/contracts/__tests__/runtimeTokens.test.ts`. Do not create a second vocabulary. The five reuse labels never enter runtime registries.

**Presentation.** Retain Lens as the existing product label, Persona in internal identifiers and Persona Profile for canonical custody. Use Familiar for the package and its lifecycle. Read `docs/dev/ARTIFACT1—UI-Token-Constitution.md`, `design-system/codexify.tokens.json`, `design-system/codexify.tokens.schema.json` and `frontend/src/theme/generated/codexifyTokens.ts`. Use the existing generated projection, CSS variables and native primitives. Inspect actual LFS contents, never rely on pointer text. No edits to generated libraries, theme or shell are proposed.

## Ratification register

**Construction classification — Aligned with existing ADR(s).** Only the planning contract is created. No architecture is ratified or superseded. These are proposals to test against the records below. At RF-02 classify each decision as `No ADR impact`, `Aligned with existing ADR(s)`, `Requires new ADR` or `Supersedes existing ADR`. Record the reason and responsible human. If new authority or changed meaning is required, stop for the actual decision, assigned path and explicit scope. Never edit an accepted ADR in place to authorize its own change. No ADR number is reserved here.

| Existing authority | Decision required before implementation |
| --- | --- |
| [ADR-020](../architecture/adr/020-guardian-mediated-coding-agent-execution-contract.md), [ADR-028](../architecture/adr/028-execution-ledger-campaign-runner-contract.md), [ADR-066](../architecture/adr/066-campaign-engine-runtime-recovery-contract.md), [ADR-068](../architecture/adr/068-campaign-engine-live-role-execution-contract.md), [ADR-100](../architecture/adr/100-campaign-continuation-authority-contract.md), [ADR-105](../architecture/adr/105-operator-actor-identity-and-human-approval-provenance.md) | Confirm the allowed execution level, active scope and proof reviewer. Keep operator identity, human approval and downstream dispatch separate. A recommendation or a stored envelope alone cannot perform dispatch. |
| [ADR-005](../architecture/adr/005-runtime-mode-and-account-boundary-invariants.md), [ADR-058](../architecture/adr/058-imprint-ui-deprecation-and-identity-ownership.md), [ADR-081](../architecture/adr/081-project-ownership-authority.md), [ADR-082](../architecture/adr/082-persona-profile-manifest-and-binding-authority.md), [ADR-086](../architecture/adr/086-legacy-unbound-persona-profile-retirement.md) | **Align** profile ownership, typed authored intent and binding separation. **Ratify** the protocol version and subset, introduction/manifest/install precedence, presence and error states, archive limits, field mapping, lossless raw representation and host schema evolution. Resolve any conflict without altering legacy Lens behavior. |
| [ADR-082](../architecture/adr/082-persona-profile-manifest-and-binding-authority.md), [ADR-084](../architecture/adr/084-unified-account-owned-memory-store.md), [ADR-086](../architecture/adr/086-legacy-unbound-persona-profile-retirement.md) | **Ratify** additive lineage and immutable enforcement including deletion policy, parent and restoration ancestry, unknown legacy evidence, archive format, retention, migration and rollback. Reconcile stable Persona attribution. Preserve active historical pins and full recovery without reissuing authority. |
| [ADR-001](../architecture/adr/001-queue-based-completion-acceptance-model.md), [ADR-003](../architecture/adr/003-message-identity-vs-request-identity.md), [ADR-058](../architecture/adr/058-imprint-ui-deprecation-and-identity-ownership.md), [ADR-082](../architecture/adr/082-persona-profile-manifest-and-binding-authority.md), [ADR-087](../architecture/adr/087-accepted-chat-task-execution-deadline.md), [ADR-091](../architecture/adr/091-durable-chat-completion-attempt-authority.md), [ADR-112](../architecture/adr/112-trusted-worker-account-bound-dispatch.md), [ADR-114](../architecture/adr/114-project-memory-ceiling-and-dispatch-policy.md) | **Ratify** the permitted guidance projection, order, size, refusal rules, model precedence, exact activation check, snapshot and result evidence. Preserve acceptance, deadline, attempt ownership and Project ceilings. Never let a Familiar become the speaking authority. |
| [ADR-010](../architecture/adr/010-self-extending-agent-plugin-system.md), [ADR-024](../architecture/adr/024-context-command-active-connector-semantics.md), [ADR-061](../architecture/adr/061-capability-oriented-mesh-architecture.md), [ADR-092](../architecture/adr/092-credential-purpose-and-mixed-principal-authentication-boundary.md), [ADR-093](../architecture/adr/093-native-execution-channel-and-inference-routing-contract.md), [ADR-094](../architecture/adr/094-account-scoped-execution-credential-authority.md), [ADR-105](../architecture/adr/105-operator-actor-identity-and-human-approval-provenance.md) | **Requires new ADR** where existing decisions do not cover scoped proposal storage, human decision custody, commit/replay, per-purpose expiry, Autopilot issuance, spend and revocation. Set the concrete limits and lifecycle. Restrict delegated work to bounded revision edits. Exclude grant changes, activation, restoration, Git and identity reads. A human can decline or withdraw. |
| [ADR-058](../architecture/adr/058-imprint-ui-deprecation-and-identity-ownership.md), [ADR-064](../architecture/adr/064-orthogonal-ui-material-personalization.md), [ADR-082](../architecture/adr/082-persona-profile-manifest-and-binding-authority.md) | **Ratify the contract change** for assisted authoring in the current non-conversational editor and direct Chat review. Decide integration, activation affordance and provenance disclosure. Keep local Build and Test deterministic. Use the same approved mutation for manual, imported and assisted content. |
| [ADR-004](../architecture/adr/004-retrieval-policy-as-control-plane.md), [ADR-013](../architecture/adr/013-verified-personal-facts-context-injection.md), [ADR-016](../architecture/adr/016-continuity-governance-surface-contract.md), [ADR-058](../architecture/adr/058-imprint-ui-deprecation-and-identity-ownership.md), [ADR-084](../architecture/adr/084-unified-account-owned-memory-store.md), [ADR-112](../architecture/adr/112-trusted-worker-account-bound-dispatch.md), [ADR-114](../architecture/adr/114-project-memory-ceiling-and-dispatch-policy.md) | **Requires new ADR** if existing policy does not cover request-specific IDDB personalization. Decide request-specific consent, recipients, minimum sources, revocation, privacy tracking and reviewed portable wording. Never infer permission from memory mode, account visibility, Recall or a model response. |
| [ADR-065](../architecture/adr/065-guardian-managed-repository-onboarding-boundary.md), [ADR-071](../architecture/adr/071-connections-control-plane-boundary.md), [ADR-075](../architecture/adr/075-connections-knowledge-category-and-content-capabilities.md), [ADR-081](../architecture/adr/081-project-ownership-authority.md), [ADR-092](../architecture/adr/092-credential-purpose-and-mixed-principal-authentication-boundary.md), [ADR-094](../architecture/adr/094-account-scoped-execution-credential-authority.md), [ADR-112](../architecture/adr/112-trusted-worker-account-bound-dispatch.md) | **Requires new ADR** for any ungoverned local write or remote publish authority. Decide destination and credential custody, exact Git actions, conflict model, opt-out and independently authorized disposable target. Separate local sync, remote read and remote write. Scope changes require reacceptance. |
| [ADR-069](../architecture/adr/069-codexify-beta-runtime-support-boundary.md) | **Retain** support posture. Correlate claims to the tested revision and environment. No automatic promotion of Beta, Preview or production status. |

Read the actual status in each ADR. [ADR-022](../architecture/adr/022-guardian-intent-spine-and-cross-surface-control-plane.md), [ADR-036](../architecture/adr/036-campaign-runner-provider-adapter-contract.md), [ADR-037](../architecture/adr/037-campaign-runner-pi-provider-broker.md), [ADR-039](../architecture/adr/039-operator-user-access-boundary.md), [ADR-050](../architecture/adr/050-event-driven-campaign-control-plane.md), [ADR-062](../architecture/adr/062-provider-capability-model-contract.md) are proposed in the inspected tree. They do not grant authority. ADR-092 and ADR-112 also require checking implementation coverage within their bounded domains. In particular, a trusted read path does not authorize a new write. Use the accepted extension in ADR-082 for model intent and corroborate the current code over historical gap descriptions.

### State and authority invariants

| State or event | Owner and admissible change | Must remain unchanged |
| --- | --- | --- |
| Draft or import preview | A user edits one local draft. The server validates inert bytes. | Account profile, permissions, memory, active selection and Git. |
| Proposal | Guardian computes the bounded before/after change against a known base and records attribution. | Head and active pin. A request or explanation conveys no authority. |
| Decision | The authenticated owner approves that exact change or a live bounded grant covers it under the ratified policy. | No append until the transactional check. No change can increase its own authority. |
| Commit | The server checks ownership, content, policy and expected base, consumes authorization once and appends immutable history. | Older revisions, server-owned binding authority and current thread pins. |
| Restoration | A fresh decision permits an append referencing both current parent and historical source. | Original bytes, historical decisions and active state. No older grant revives. |
| Activation | The owner explicitly selects a committed target for one conversation. Guardian verifies the command and reads the actual pair back. | Other threads and accepted work already in flight. Current policy can still deny execution. |
| Portable export or Git sync | A separate deliberate action transports only reviewed portable files. Incoming files return through untrusted intake and proposal review. | Native history remains authoritative. No private IDDB evidence, authority material or secrets leave through this path. |

## Qualification

Use synthetic identities, synthetic private canaries, disposable data and isolated targets throughout. Never run qualification on real accounts, production data, a user’s working repository or an unapproved service. Product code freezes at RF-15 exit. RF-16 adds focused tests only. After its last proof, freeze the implementation and test inputs for independent replay at RF-17. Record any intervening test-only and documentation-only deltas. A changed implementation invalidates affected evidence.

| Required observation | First focused evidence | Integrated witness |
| --- | --- | --- |
| Legacy Lens settings, exact historical pin, safe upgrade and recovery | RF-04 and RF-05 | [Recovery](#rf-16-t02) and [editor](#rf-16-t06) |
| Valid import, malformed and unsafe rejection, byte-preserved supported files, offline portable export | RF-03 and RF-06 | [Independent round trip](#rf-16-t01) |
| Dirty drafts, decline and preview cannot affect active configuration | RF-07 and RF-09 | [Runtime](#rf-16-t04) and [editor](#rf-16-t06) |
| Explicit decision, concurrent conflict, immutable provenance, restore and restart | RF-04, RF-07 and RF-10 | [Recovery](#rf-16-t02) and [authority](#rf-16-t03) |
| Guardian, exact pin, accepted snapshot, observed execution and attributed reply | RF-08 | [Runtime](#rf-16-t04) |
| Create and revise from both Chat and Lens Editor | RF-11 | [Runtime](#rf-16-t04) and [mounted review](#rf-16-t07) |
| IDDB purpose, narrow retrieval, withdrawal and no private or credential disclosure | RF-12 | [Authority](#rf-16-t03), [review](#rf-16-t07) and [transport](#rf-16-t05) |
| Bounded authorization, race-safe spend, expiry, revocation and refusal to widen | RF-13 | [Authority](#rf-16-t03) and [review](#rf-16-t07) |
| Offline use, opt-in Git, denied writes, interrupted transfer, contention and verified readback | RF-14 and RF-15 | [Git](#rf-16-t05) and [mounted sync](#rf-16-t08) |
| End-to-end keyboard, pointer, responsive and failure states against both references | RF-09 through RF-15 | [Editor](#rf-16-t06), [authoring](#rf-16-t07) and [sync](#rf-16-t08) |
| Independent reconciliation and finite acceptance | All predecessor receipts | [Independent replay](#rf-17-t01) → [documentation](#rf-17-t02) → [operator](#rf-17-t03) |

**Test conditions.** Use the repository’s supported Python environment, installed frontend dependencies and hydrated source assets. Resolve `TEST_DATABASE_URL` only to approved disposable PostgreSQL with appropriate temporary DB permissions. Prevent fallback to a shared `DATABASE_URL`. Use real Alembic lineage from `backend/alembic.ini` for migration evidence. Exercise competing sessions and restart with persisted storage. A skipped fixture or in-memory stand-in does not satisfy a database gate.

For mounted checks set `PW_BASE_URL` to the verified isolated source-matched application under `frontend/src/playwright.config.ts`. Confirm frontend, API, DB, queue, worker and required authorized inference identity before use. Check mounted routes and durable state with Chromium in sequence. Preserve sanitized evidence outside the working tree in the existing proof record. Keep secrets, personal content, bearer tokens and raw traces out of Git and Linear. Use disposable test cleanup owned by the fixture after evidence capture. Stop if the required environment cannot be identified or isolated. Unit doubles may characterize a boundary but cannot prove live execution.

Git is optional for the author. The requested capability and its failure cases still require proof. A disconnected mock cannot close an external proof gate. Obtain separately authorized, revocable, least-privilege test access before the first action requiring it. Keep both sync directions disabled by default. No marketplace, new persona service, broader memory product, autonomous agent, Campaign infrastructure, production migration, connector onboarding or release work belongs here.

## Construction checks

**2026-12-21 · CX-FAMILIAR-STUDIO-00 only.** The checks below concern the planning document. They grant no product proof, execution authority or approval. No automated product runtime tests apply during construction.

| Command from the repository root | Observed result |
| --- | --- |
| `git diff --check` | Passed. The staged whitespace check also covers the newly created file. |
| `git status --short` | Only `docs/Campaign/cx-familiar-studio.md` appeared before commit. |
| `python -m pytest -q tests/codex_runner/test_runner_v2.py codex_runner/tests/test_campaign_task_lane_schema.py codex_runner/tests/test_intention_packet_prompting.py` | 40 passed. |
| `make PYTHON=python3 docs` | Documentation validation and diagram freshness passed. |
| `bash scripts/verification/deny_invalid_git_paths.sh` | Tracked path rules passed. |
| `python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets` | 890 passed in an isolated copy at the same base with the identical Campaign and hydrated Git LFS fixtures. The initial shared checkout run failed on JSON pointer text. |
| `python scripts/knowledge_graph/verify_generated_artifacts.py` | Generated knowledge projections and packets were current at their recorded calibration revision. |
| `git diff --cached --check` and `git diff --cached --name-only` | Whitespace clean and only the authorized Campaign staged. |

The Runner has no standalone validator for the hand-authored ordered Markdown list. The exact provider-free check used its fixture mode in a clean disposable clone. A temporary schema-shaped audit fixture and Campaign projection used the same fixture ID. The projection took its metadata, prompts, paths, commands and dependencies from the actual entries below. Temporary paths in this record identify the check environment only.

```bash
python3 codex_runner/runner.py --repo-root /workspace/scratch/RES-67-runner/repo --base-ref HEAD --materialize-from-fixtures --audit-json-file /workspace/scratch/RES-67-runner/audit.json --campaign-json-file /workspace/scratch/RES-67-runner/campaign.json --intention-packet-file /workspace/Codexify/docs/Campaign/cx-familiar-studio.md --no-auto-commit
```

The Runner selected this Campaign, skipped provider invocation and produced one derived Campaign plus 75 task files and 75 review prompts. Readback matched the input for every task. All 75 stayed pending. Manual reconciliation found 17 ordered milestones, 74 immediate predecessor edges, one root, one terminal task, unique slugs and receipts, and no branch or cycle. Existing source paths and linked ADR filenames were checked against the tree. Future creation paths have existing parent directories. Generated Runner paths were verified in the disposable copy. No fixture or generated task entered the shared worktree.

## Task Specs

### Reading a packet

The rules above are part of every Task Spec. Each heading is a stable fragment for a Linear child. Each `dependencies` list names only the immediate predecessor. A task’s `task_lane` classifies the work. It never permits concurrent execution. `architecture_impact` maps to the Architecture-Impact workflow, `standard` to Standard, `discovery` to bounded inventory, `proof_runbook` to proof, and `docs_only` to docs. Use Architecture-Impact review for any contract question. Nothing here authorizes execution before acceptance.

- **Context and instructions.** Re-read the governing register, predecessor proof, local contract files, applicable ADRs and current code. Answer what is authoritative, what is evidence, what capability is requested, who authorizes it, what persists under whose scope and what would prove completion. Record current truth, ADR classification and reason, invariants, scope, planned proof and safe recovery. Resolve ambiguity before changing state. Use the named, ratified existing seam. No speculative adjacent work.
- **Strict paths.** Only paths under Allowed Files may change. `Create` denotes a proposed future file in a verified existing directory. `Edit` denotes a base file or one made by an earlier task. The task artifact is always included. Numbered migration filenames are proposed output paths only. Verify unused IDs and the live parent first. Restrict any current-state change during migration to the verified source graph head and count. Stop for a collision, missing input, wrong owner, additional path or mismatch with RF-02. No new file is assumed to exist before its creating task.
- **Validation.** Commands are relative to the repository root. Extend the named tests with the stated assertions before running them. A newly named test file is an explicit deliverable of that node. Check actual case collection and assertions, including refusals. Receipt-only nodes use the source, documentation or proof checks specified there. No automated product runtime tests apply to documentation-only changes. For every failure, retain the command, result and bounded diagnostic. Apply the mandatory stops.
- **Receipt.** Derive `# <TASK-ID>: <title>` with `## Task Prompt` (Context, Instructions, Task Description and Expected Output), `## Allowed Files`, `## Checks to Run`, `## Commit Mode`, `## Commit Messages` and `## Summary` in the exact task artifact. Expand the common conditions and the local packet. Record the acceptance source, run and attempt references, changed files and symbols, actor, decision boundary, evidence per criterion, exact commands, results and skips, status, ADR impact, documentation delta, limitations, recovery and proof disposition. Defer consolidated product documentation to RF-17-T02 so it describes only independently verified behavior. Do not defer an immediate governing change needed for safety.
- **Host Git only.** Each host block supplies the exact commit messages and paths. Stop if a staged set includes anything outside that phase. A one-commit task has only the receipt. For two-phase work, capture the implementation hash, finish Summary with that hash and rerun the artifact checks before staging only the receipt. Record `TASK-ID -> [implementation hash, finalize hash]` or `TASK-ID -> hash` in the completion mapping. Report the receipt’s own hash externally to avoid a self-reference. Leave the accepted Campaign untouched. No provider or evaluator stages, commits or edits mappings.

### Runner artifact boundary

This file is the only repository output during construction. Under the sequential Runner protocol, each spec supplies its future exact `docs/tasks/TASK_2026_12_21_NNN_<slug>.md` path. The date is the packet date. The literal sequence and slug in each task artifact path resolve the naming pattern without guessing. Do not create them during construction or during Linear registration.

The existing compiler in `codex_runner/runner.py` uses a different layout. For this ID it materializes `docs/Campaign/CAMPAIGN_2026_12_21_CX_FAMILIAR_STUDIO_001.md` and, per literal slug below, `docs/tasks/cx_familiar_studio_2026_12_21_001/TASK_<slug>_2026_12_21.md` and `docs/tasks/cx_familiar_studio_2026_12_21_001/PROMPT_<slug>_2026_12_21.md`. It also writes `docs/_campaign_runs/state/state.json`, `docs/_campaign_runs/state/state_transitions.jsonl`, `docs/_audits/<UTC-date>/<audit_id>/` and `docs/_campaign_runs/<UTC-date>/cx_familiar_studio/<run_id>/`. These are derived outputs. Keep these outputs outside the shared worktree during construction. If that mode is required later, report the resolved paths and obtain explicit scope before any writes. Do not maintain both layouts as independent sources of execution state.

For provider-free schema and materialization checks, use an isolated clean copy. Map each spec’s ID, slug, lane, area, risk, authorized paths, ordered checks, first commit message, prompt text, activation instruction and dependency list to the existing schema. Keep the host Git block out of model instructions. A validation fixture is neither a work order nor a production audit. Keep runner-owned outputs and mapping edits in the disposable copy only.

## RF-01 · Architecture reconciliation and implementation inventory

### RF-01-T01

**Reconcile the Lens lifecycle at the execution base**

`slug: reconcile_familiar_inventory` · `task_lane: discovery` · `area: docs` · `risk: HIGH` · `dependencies: []`

#### Task Prompt

This change belongs in `docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md`

**Governing ADRs.** ADR-028, ADR-058, ADR-066, ADR-069, ADR-082, ADR-084, ADR-086, ADR-100, ADR-105. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/00-current-state.md`, `docs/architecture/adr/adr-index.md`, `docs/architecture/campaign-engine-contract.md`, `docs/architecture/persona-studio.md`, `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/account-export-restore-contract.md`, `docs/guardian/iddb_policy_v1.md`, `docs/architecture/repository-onboarding-authority-contract.md`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Trace a synthetic Lens from shell through save, restore, selection, enqueue and result. Compare the evidence register against the accepted tree, protocol pin and current upstream. Inventory every reader, writer, permission boundary, test, token owner and migration head. List any drift by later task ID.

**Acceptance criteria.** Every RF-02 decision has path, symbol or line, revision, confidence, owner and proposed disposition. Distinguish unproven behavior from absence. Reconcile the Recall revert, the two screenshot identities and all future target directories.

**Non-goals.** No implementation, adjudication or schema edit.

**Stop conditions.** Stop on a missing original, ambiguous execution base or changed file boundary. Carry identified design choices to RF-02 only.

#### Allowed Files

- Task artifact `docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md`

#### Checks to Run

```bash
git rev-parse HEAD
git ls-files --error-unmatch -- guardian/cognition/system_profiles/manifest.py guardian/cognition/system_profiles/store.py guardian/cognition/system_profiles/resolver.py guardian/routes/persona_profiles.py guardian/db/models.py guardian/core/pgdb.py guardian/services/account_export.py guardian/services/account_restore.py guardian/routes/chat.py frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/personaStudioStore.ts guardian/routes/iddb.py guardian/core/repository_authority.py guardian/connections/github/service.py guardian/protocol_tokens.py guardian/core/capability_tokens.py frontend/src/contracts/runtimeTokens.ts guardian/agents/execution_credentials.py
python -m pytest -q tests/architecture/test_published_migration_head_claim.py
make PYTHON=python3 docs
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Attach the capability and write-path matrix, active head/count, release baseline, reference digests, gap list and decision questions. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`one-commit` · authorized host only

#### Commit Messages

```bash
git add -- docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-01-T01: reconcile the Lens lifecycle at the execution base"
git rev-parse HEAD
git status --porcelain
```

## RF-02 · Architecture ratification and governing ADR alignment

### RF-02-T01

**Record the operator’s architecture decisions**

`slug: ratify_familiar_boundaries` · `task_lane: architecture_impact` · `area: docs` · `risk: HIGH` · `dependencies: ["RF-01-T01"]`

#### Task Prompt

This change belongs in `docs/tasks/TASK_2026_12_21_002_ratify_familiar_boundaries.md`

**Governing ADRs.** ADR-005, ADR-010, ADR-058, ADR-061, ADR-065, ADR-069, ADR-071, ADR-081, ADR-082, ADR-084, ADR-086, ADR-092, ADR-094, ADR-100, ADR-105, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/adr/adr-index.md`, `docs/architecture/persona-studio.md`, `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/account-export-restore-contract.md`, `docs/architecture/connections-control-plane.md`, `docs/iddb_policy_v1.md`, `docs/architecture/identity-precedence-contract.md`, `docs/architecture/execution-ledger-gate-artifacts-contract.md`.

**Required change.** Await the named human before creating this receipt. Present the RF-01 findings and every decision in the ratification register. Require an attributable operator disposition for each, binding the exact architecture, implementation limits and tasks. Link the accepted governing records and any separately approved supersession.

**Acceptance criteria.** Verify who decided, when, on which revision and for which scope. Each decision matches the frozen packet sequence and references an effective record. Explicitly test the decision table for unresolved entries and conflicts with accepted ADRs.

**Non-goals.** No self-ratification, ADR assignment, code or inferred consent.

**Stop conditions.** Stop for any new or changed ADR, rejected choice or scope mismatch until the operator supplies the required decision, exact document authority and any reaccepted revision.

#### Allowed Files

- Task artifact `docs/tasks/TASK_2026_12_21_002_ratify_familiar_boundaries.md`

#### Checks to Run

```bash
git ls-files --error-unmatch -- docs/architecture/adr/adr-index.md docs/architecture/persona-studio.md docs/architecture/persona-studio-spec.md docs/architecture/design/persona-studio-design-contract.md docs/architecture/account-export-restore-contract.md docs/architecture/data-and-storage.md docs/architecture/repository-onboarding-authority-contract.md docs/architecture/connections-control-plane.md docs/guardian/iddb_policy_v1.md
python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets
make PYTHON=python3 docs
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record the operator evidence reference, decision table, applicable ADR statuses, negative permissions, remaining prohibitions and acceptance digest. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`one-commit` · authorized host only

#### Commit Messages

```bash
git add -- docs/tasks/TASK_2026_12_21_002_ratify_familiar_boundaries.md
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-02-T01: record the operator’s architecture decisions"
git rev-parse HEAD
git status --porcelain
```

### RF-02-T02

**Align the Persona Studio contract with ratified boundaries**

`slug: align_familiar_contracts` · `task_lane: architecture_impact` · `area: docs` · `risk: HIGH` · `dependencies: ["RF-02-T01"]`

#### Task Prompt

This change belongs in `docs/architecture/persona-studio.md`

**Governing ADRs.** ADR-058, ADR-064, ADR-069, ADR-082, ADR-084, ADR-105. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/persona-studio.md`, `docs/architecture/persona-studio-spec.md`, `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/00-current-state.md`, `docs/architecture/adr/adr-index.md`.

**Required change.** Document only the decisions ratified in RF-02-T01 at the Persona Studio integration boundary. Link governing records and label each future interface as planned. Retain the explicit local Build and Test contract alongside separately invoked assistance.

**Acceptance criteria.** An independent reader can identify the package owner, mapping limits, draft and pin distinction, mutation path, private-data boundary, exclusions and proof gates. Cross-links resolve and present-tense claims remain traceable.

**Non-goals.** No ADR edit, release statement, inferred schema, extra doctrine or implementation.

**Stop conditions.** Stop if alignment requires another owning document, generated projection changes or an unapproved seam.

#### Allowed Files

- Edit `docs/architecture/persona-studio.md`
- Edit `docs/architecture/persona-studio-spec.md`
- Edit `docs/architecture/design/persona-studio-design-contract.md`
- Task artifact `docs/tasks/TASK_2026_12_21_003_align_familiar_contracts.md`

#### Checks to Run

```bash
make PYTHON=python3 docs
python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets
python scripts/knowledge_graph/verify_generated_artifacts.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Give a decision-to-paragraph map with cited approval, current versus target truth and link checks. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- docs/architecture/persona-studio.md docs/architecture/persona-studio-spec.md docs/architecture/design/persona-studio-design-contract.md
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-02-T02: align the Persona Studio contract with ratified boundaries"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_003_align_familiar_contracts.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-02-T02 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-03 · Canonical Runtime Familiar package contract

### RF-03-T01

**Define the typed portable component vocabulary**

`slug: familiar_package_vocabulary` · `task_lane: architecture_impact` · `area: fullstack` · `risk: HIGH` · `dependencies: ["RF-02-T02"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/familiar_package.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-058, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/canonical-token-philosophy.md`, `docs/architecture/runtime-protocol-token-contract.md`, `docs/architecture/persona-studio-spec.md`, `guardian/cognition/system_profiles/manifest.py`, `guardian/protocol_tokens.py`, `frontend/src/contracts/runtimeTokens.ts`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Define the approved package roles, requirements, version, source bytes and typed diagnostics beside the existing profile types. Reuse existing tokens. For any ratified public diagnostics, use the canonical protocol registry, corresponding typed frontend exports and paired tests. Keep host schema and revision distinct.

**Acceptance criteria.** Every role has a stable meaning. Test required and optional entries, missing metadata and supported versions. Unknown versions stay inert. Backend and frontend agree on each approved diagnostic. No package value can supply an account, binding, policy or actor.

**Non-goals.** No archive reader, runtime enum for planning labels, new identity or invented schema.

**Stop conditions.** Stop on unresolved protocol precedence or duplicate token ownership.

#### Allowed Files

- Create `guardian/cognition/system_profiles/familiar_package.py`
- Create `tests/cognition/test_familiar_package.py`
- Edit `guardian/protocol_tokens.py`
- Edit `tests/contracts/test_protocol_tokens.py`
- Edit `frontend/src/contracts/runtimeTokens.ts`
- Edit `frontend/src/contracts/__tests__/runtimeTokens.test.ts`
- Task artifact `docs/tasks/TASK_2026_12_21_004_familiar_package_vocabulary.md`

#### Checks to Run

```bash
python -m pytest -q tests/cognition/test_familiar_package.py guardian/tests/test_persona_profiles.py tests/contracts/test_protocol_tokens.py
pnpm --dir frontend/src exec vitest run contracts/__tests__/runtimeTokens.test.ts
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Include the pinned clause-to-type matrix and representative accepted and denied vectors. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/familiar_package.py tests/cognition/test_familiar_package.py guardian/protocol_tokens.py tests/contracts/test_protocol_tokens.py frontend/src/contracts/runtimeTokens.ts frontend/src/contracts/__tests__/runtimeTokens.test.ts
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-03-T01: define the typed portable component vocabulary"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_004_familiar_package_vocabulary.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-03-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-03-T02

**Validate source and metadata without rewriting them**

`slug: validate_familiar_components` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-03-T01"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/familiar_package.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-058, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/canonical-token-philosophy.md`, `docs/architecture/runtime-protocol-token-contract.md`, `guardian/cognition/system_profiles/familiar_package.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Parse bounded inert UTF-8 and safe frontmatter against the ratified field and path rules. Cross-check versions, component identities, required files, manifest references, declared hashes where supported, license and limits. Keep original bytes separate from parsed views.

**Acceptance criteria.** Positive fixtures preserve Unicode, order, unknown permitted data, whitespace and CRLF exactly. Missing required entries, duplicate keys, excessive alias expansion, unsafe YAML tags, dangling or external references, invalid encodings and mismatched declarations yield precise inert diagnostics.

**Non-goals.** No download, execution, implicit composition, repair, lossy reserialization or write.

**Stop conditions.** Stop on an undecided extension or unbounded parser.

#### Allowed Files

- Edit `guardian/cognition/system_profiles/familiar_package.py`
- Edit `tests/cognition/test_familiar_package.py`
- Task artifact `docs/tasks/TASK_2026_12_21_005_validate_familiar_components.md`

#### Checks to Run

```bash
python -m pytest -q tests/cognition/test_familiar_package.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record fixture digests, byte comparisons, validation reasons, limits and the zero-fetch assertion. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/familiar_package.py tests/cognition/test_familiar_package.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-03-T02: validate source and metadata without rewriting them"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_005_validate_familiar_components.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-03-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-03-T03

**Project approved package intent into the typed Lens manifest**

`slug: map_familiar_manifest` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-03-T02"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/manifest.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-058, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/persona-studio-spec.md`, `docs/architecture/identity-precedence-contract.md`, `guardian/cognition/system_profiles/manifest.py`, `guardian/cognition/system_profiles/familiar_package.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Attach the approved authored representation to PersonaProfileManifest under the ratified version boundary. Map supported fields explicitly and preserve raw components separately from trimmed display values. Keep host intent, binding and server-assigned revision distinct.

**Acceptance criteria.** Round trips preserve untouched components, v1 explicit values and v2 inheritance. Invalid partial model tuples, forged revision or capability grants fail. Missing mappings remain visible and inert. A package name cannot change the subject.

**Non-goals.** No database, legacy rewrite, runtime application or automatic default promotion.

**Stop conditions.** Stop if the mapping cannot be made lossless under ADR-082.

#### Allowed Files

- Edit `guardian/cognition/system_profiles/manifest.py`
- Edit `guardian/cognition/system_profiles/familiar_package.py`
- Edit `tests/cognition/test_familiar_package.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Task artifact `docs/tasks/TASK_2026_12_21_006_map_familiar_manifest.md`

#### Checks to Run

```bash
python -m pytest -q tests/cognition/test_familiar_package.py guardian/tests/test_persona_profiles.py guardian/tests/test_persona_profile_runtime.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Supply a field-by-field mapping and inverse examples showing unsupported content, legacy equality and denied authority. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/manifest.py guardian/cognition/system_profiles/familiar_package.py tests/cognition/test_familiar_package.py guardian/tests/test_persona_profiles.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-03-T03: project approved package intent into the typed Lens manifest"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_006_map_familiar_manifest.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-03-T03 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-04 · Native revision persistence and lineage

### RF-04-T01

**Extend the existing revision row and enforce immutability**

`slug: extend_revision_custody` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-03-T03"]`

#### Task Prompt

This change belongs in `guardian/db/models.py`

**Governing ADRs.** ADR-005, ADR-081, ADR-082, ADR-084, ADR-086. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/data-and-storage.md`, `docs/architecture/account-export-restore-contract.md`, `guardian/cognition/system_profiles/manifest.py`, `guardian/cognition/system_profiles/store.py`, `guardian/db/models.py`, `docs/architecture/00-current-state.md`.

**Required change.** Add one additive Alembic transition for the ratified revision evidence on PersonaProfileRevision. Bind parent and optional restoration source within the same profile to earlier revisions, and record content identity, actor, author, time, reason and authorization reference. Reject ordinary update and deletion at the storage boundary. Update only the source migration graph claim.

**Acceptance criteria.** Upgrade populated and empty disposable PostgreSQL databases. Existing manifests, bindings, thread pins, timestamps and unknown historical provenance survive. Duplicate, cross-profile, cyclic or dangling edges and direct history rewrites fail. Demonstrate approved account lifecycle behavior and safe refusal of a lossy downgrade.

**Non-goals.** No second revision table, application writer, fabricated historical actor, owner backfill or live migration.

**Stop conditions.** Stop on a changed head, incompatible cascade semantics or destructive rollback.

#### Allowed Files

- Edit `guardian/db/models.py`
- Create `guardian/db/migrations/versions/5c8d7ffb7db6_extend_persona_revision_custody.py`
- Create `tests/migration/test_familiar_revision_custody.py`
- Edit `docs/architecture/00-current-state.md`
- Task artifact `docs/tasks/TASK_2026_12_21_007_extend_revision_custody.md`

#### Checks to Run

```bash
python -m pytest -q tests/migration/test_familiar_revision_custody.py tests/architecture/test_published_migration_head_claim.py tests/migration/test_persona_profile_manifest_binding_migration.py tests/migration/test_inherited_lens_model_projection.py
make PYTHON=python3 docs
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Include parent and new heads, graph count, before/after row digests, constraint results and recovery rehearsal. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/db/models.py guardian/db/migrations/versions/5c8d7ffb7db6_extend_persona_revision_custody.py tests/migration/test_familiar_revision_custody.py docs/architecture/00-current-state.md
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-04-T01: extend the existing revision row and enforce immutability"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_007_extend_revision_custody.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-04-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-04-T02

**Append a revision under one locked head**

`slug: append_owned_revision` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-04-T01"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/store.py`

**Governing ADRs.** ADR-005, ADR-081, ADR-082, ADR-084, ADR-086. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/data-and-storage.md`, `docs/architecture/account-export-restore-contract.md`, `guardian/cognition/system_profiles/manifest.py`, `guardian/cognition/system_profiles/store.py`, `guardian/db/models.py`.

**Required change.** Extend the existing create and update transaction with a server-derived evidence input. Lock the owned head, compare expected base, assign the next revision, append evidence and refresh the approved projection atomically. Keep new package writes inaccessible to ordinary legacy callers pending RF-07.

**Acceptance criteria.** With two sessions on the same base exactly one new revision wins. A stale, unbound, cross-owner, forged or suspended write leaves no row. Equal content is idempotent. Injected failure after append rolls back projection and evidence together.

**Non-goals.** No public mutation endpoint, new authority grant, pin move or write of unknown provenance.

**Stop conditions.** Stop if an existing writer can bypass the guard.

#### Allowed Files

- Edit `guardian/cognition/system_profiles/store.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Edit `tests/migration/test_familiar_revision_custody.py`
- Task artifact `docs/tasks/TASK_2026_12_21_008_append_owned_revision.md`

#### Checks to Run

```bash
python -m pytest -q guardian/tests/test_persona_profiles.py tests/migration/test_familiar_revision_custody.py guardian/tests/test_persona_profile_runtime.py tests/core/test_persona_subjects.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show transaction traces, replay and concurrent results, inherited tuple checks and unchanged thread pins. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/store.py guardian/tests/test_persona_profiles.py tests/migration/test_familiar_revision_custody.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-04-T02: append a revision under one locked head"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_008_append_owned_revision.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-04-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-04-T03

**Expose account-scoped revision history and source detail**

`slug: read_revision_history` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-04-T02"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/store.py`

**Governing ADRs.** ADR-005, ADR-081, ADR-082, ADR-084, ADR-086. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/data-and-storage.md`, `docs/architecture/identity-precedence-contract.md`, `guardian/routes/persona_profiles.py`, `guardian/cognition/system_profiles/store.py`.

**Required change.** Add bounded ordered history and exact revision detail to the existing profile reads. Revalidate account and binding per lookup. Return source and safe lineage with explicitly unknown legacy fields, distinguishing current head from a requested historical snapshot.

**Acceptance criteria.** Pagination tolerates later appends without duplicates. An older component remains byte-identical. Missing and foreign IDs do not disclose existence. Neither listings nor errors contain credentials, raw approval material or private rationale beyond approved visibility.

**Non-goals.** No diff, write, activation or client-selected identity.

**Stop conditions.** Stop if ownership or disclosure cannot be verified.

#### Allowed Files

- Edit `guardian/cognition/system_profiles/store.py`
- Edit `guardian/routes/persona_profiles.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Task artifact `docs/tasks/TASK_2026_12_21_009_read_revision_history.md`

#### Checks to Run

```bash
python -m pytest -q guardian/tests/test_persona_profiles.py guardian/tests/test_persona_profile_runtime.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Include synthetic response shapes, pagination, owner-denial parity and unchanged row counts. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/store.py guardian/routes/persona_profiles.py guardian/tests/test_persona_profiles.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-04-T03: expose account-scoped revision history and source detail"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_009_read_revision_history.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-04-T03 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-04-T04

**Preserve revision evidence in the account archive**

`slug: preserve_account_export` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-04-T03"]`

#### Task Prompt

This change belongs in `guardian/core/pgdb.py`

**Governing ADRs.** ADR-005, ADR-081, ADR-082, ADR-084, ADR-086. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/account-export-restore-contract.md`, `docs/architecture/data-and-storage.md`, `guardian/services/account_export.py`, `guardian/core/pgdb.py`.

**Required change.** Extend the registered Persona families and their owned queries for the current account archive. Validate a complete chain, schema/version, current head, binding, safe provenance and older exact thread pins before producing the archive.

**Acceptance criteria.** An export includes only the owner’s revisions, in dependency order and covered by counts and integrity checks. Reject gaps, partial heads, unsupported target formats and inconsistent evidence. Exclude live approvals, tokens, credentials and standing grants.

**Non-goals.** No portable package output, restore mutation, new identity family or undocumented archive break.

**Stop conditions.** Stop if the account contract needs another version decision.

#### Allowed Files

- Edit `guardian/core/pgdb.py`
- Edit `guardian/services/account_export.py`
- Edit `tests/services/test_account_export_persona_profiles.py`
- Edit `guardian/tests/core/test_pgdb_account_export.py`
- Task artifact `docs/tasks/TASK_2026_12_21_010_preserve_account_export.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_account_export_persona_profiles.py guardian/tests/core/test_pgdb_account_export.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Attach family counts, revision and pin digest matrix, exclusion scan and invalid-archive outcomes. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/core/pgdb.py guardian/services/account_export.py tests/services/test_account_export_persona_profiles.py guardian/tests/core/test_pgdb_account_export.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-04-T04: preserve revision evidence in the account archive"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_010_preserve_account_export.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-04-T04 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-04-T05

**Restore account revision custody after full preflight**

`slug: restore_account_lineage` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-04-T04"]`

#### Task Prompt

This change belongs in `guardian/services/account_restore.py`

**Governing ADRs.** ADR-005, ADR-081, ADR-082, ADR-084, ADR-086. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/account-export-restore-contract.md`, `docs/architecture/data-and-storage.md`, `guardian/services/account_restore.py`, `guardian/core/pgdb.py`.

**Required change.** Extend the existing account restore preflight and insertion path for the exported revision family. Check every owner, reference, content digest, binding and historical thread pin before effects. Preserve opaque historical authorization evidence without reviving authority.

**Acceptance criteria.** Restore and re-export into clean PostgreSQL. Compare logical rows, lineage and an older explicit pin. v1/v2 account archives fabricate no Persona state. Distinguish omitted and null v3 pins under the contract. Tampering, foreign edges, collisions and mid-restore faults leave no partial state. Repeat follows existing conflict semantics.

**Non-goals.** No single-profile restoration by overwrite, automatic grants, production import or lossy fallback.

**Stop conditions.** Stop if rollback or legacy compatibility cannot be shown.

#### Allowed Files

- Edit `guardian/services/account_restore.py`
- Edit `guardian/core/pgdb.py`
- Edit `tests/services/test_account_export_persona_profiles.py`
- Edit `tests/routes/test_account_restore.py`
- Task artifact `docs/tasks/TASK_2026_12_21_011_restore_account_lineage.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_account_export_persona_profiles.py tests/routes/test_account_restore.py guardian/tests/core/test_pgdb_account_export.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Provide round-trip row comparisons, conflict and rollback evidence, source archive versions and proof live permissions remain empty. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/account_restore.py guardian/core/pgdb.py tests/services/test_account_export_persona_profiles.py tests/routes/test_account_restore.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-04-T05: restore account revision custody after full preflight"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_011_restore_account_lineage.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-04-T05 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-05 · Existing Lens compatibility and migration posture

### RF-05-T01

**Preserve the existing Lens API and model semantics**

`slug: protect_legacy_lens` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-04-T05"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/manifest.py`

**Governing ADRs.** ADR-005, ADR-058, ADR-082, ADR-086. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/persona-studio.md`, `docs/architecture/persona-studio-spec.md`, `guardian/cognition/system_profiles/manifest.py`, `guardian/routes/persona_profiles.py`, `guardian/cognition/system_profiles/store.py`.

**Originals.** [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Keep legacy flat inputs and owned manifest create, list, get and update semantics. Translate valid explicit settings without defaulting inherited models. Protect package-backed revisions against a partial legacy save that would discard source or bypass review.

**Acceptance criteria.** Compare synthetic pre-change responses, status codes and normalized data. v1 explicit and v2 INHERIT and EXPLICIT survive. Invalid tuples and stale conditional writes fail. Existing unbound profiles stay isolated. A lossy patch produces a safe conflict and no append.

**Non-goals.** No silent conversion, bulk edit, forced rebind or invented authority.

**Stop conditions.** Stop for any incompatible previously supported client behavior.

#### Allowed Files

- Edit `guardian/cognition/system_profiles/manifest.py`
- Edit `guardian/cognition/system_profiles/store.py`
- Edit `guardian/routes/persona_profiles.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Edit `guardian/tests/test_persona_profile_runtime.py`
- Task artifact `docs/tasks/TASK_2026_12_21_012_protect_legacy_lens.md`

#### Checks to Run

```bash
python -m pytest -q guardian/tests/test_persona_profiles.py guardian/tests/test_persona_profile_runtime.py tests/cognition/test_system_profile_resolver.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Attach the client/version/field compatibility grid and before/after revision and pin evidence. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/manifest.py guardian/cognition/system_profiles/store.py guardian/routes/persona_profiles.py guardian/tests/test_persona_profiles.py guardian/tests/test_persona_profile_runtime.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-05-T01: preserve the existing Lens API and model semantics"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_012_protect_legacy_lens.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-05-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-05-T02

**Keep legacy drafts and acknowledgements intact**

`slug: retain_lens_drafts` · `task_lane: standard` · `area: frontend` · `risk: MED` · `dependencies: ["RF-05-T01"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/types.ts`

**Governing ADRs.** ADR-005, ADR-058, ADR-082, ADR-086. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/persona-studio-spec.md`, `frontend/src/features/personaStudio/personaStudioApi.ts`, `frontend/src/features/personaStudio/personaStudioStore.ts`, `frontend/src/features/personaStudio/lib/personaStudioConfigurator.ts`.

**Originals.** [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Adapt the existing browser types, wire decoding and scoped draft cache for the approved extension. Preserve dirty fields, omitted versus null settings, acknowledged base, selection and local recovery. Hold unsupported snapshots read-only with a clear diagnostic.

**Acceptance criteria.** Refresh, switch, sign-out and concurrent save tests prove scoped isolation. Newer edits survive a late response. A failed, mismatched or stale save cannot clear the draft or advance its base. Legacy drafts and deterministic Build still round trip.

**Non-goals.** No new cache of truth, autosave, provider or shell change.

**Stop conditions.** Stop on storage collision or normalization loss.

#### Allowed Files

- Edit `frontend/src/features/personaStudio/types.ts`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Edit `frontend/src/features/personaStudio/personaStudioStore.ts`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_013_retain_lens_drafts.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/personaStudioApi.test.ts features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx features/personaStudio/__tests__/persona-studio-profile-draft-validation-boundary.test.tsx features/personaStudio/__tests__/personaStudioConfigurator.test.ts
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Include serialized field comparisons, session teardown and ordered stale response observations. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/types.ts frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/personaStudioStore.ts frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts frontend/src/features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-05-T02: keep legacy drafts and acknowledgements intact"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_013_retain_lens_drafts.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-05-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-05-T03

**Rehearse the legacy transition without conversion**

`slug: rehearse_lens_upgrade` · `task_lane: proof_runbook` · `area: testing` · `risk: HIGH` · `dependencies: ["RF-05-T02"]`

#### Task Prompt

This change belongs in `tests/migration/test_familiar_revision_custody.py`

**Governing ADRs.** ADR-005, ADR-058, ADR-082, ADR-086. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/account-export-restore-contract.md`, `docs/architecture/data-and-storage.md`, `docs/architecture/00-current-state.md`, `guardian/cognition/system_profiles/manifest.py`, `guardian/cognition/system_profiles/store.py`.

**Originals.** [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Exercise the approved additive upgrade using synthetic bound profiles, multiple old revisions, inherited and explicit models, an older active thread and a separate unbound obstruction. Compare a restored copy with the execution-base fixture. Rehearse writer suspension and the historical version check before considering older readers.

**Acceptance criteria.** Read and re-export after upgrade and restart. All supported authored fields, revisions, stable subjects, ownership and pins agree. An ambiguous owner blocks without edits. Verify a reversible recovery by disposable copy restore.

**Non-goals.** No data cleanup, unfounded historical provenance, deletion or production rehearsal.

**Stop conditions.** Stop on any unexplained mismatch or skipped database case.

#### Allowed Files

- Edit `tests/migration/test_familiar_revision_custody.py`
- Task artifact `docs/tasks/TASK_2026_12_21_014_rehearse_lens_upgrade.md`

#### Checks to Run

```bash
python -m pytest -q tests/migration/test_familiar_revision_custody.py tests/migration/test_persona_profile_manifest_binding_migration.py tests/migration/test_persona_subject_identity_migration.py tests/migration/test_inherited_lens_model_projection.py tests/migration/test_thread_persona_profile_revision_migration.py tests/services/test_account_export_persona_profiles.py guardian/tests/test_persona_profiles.py
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/personaStudioApi.test.ts features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** File a field census, row and pin hashes, blocked unbound case, migration posture and recovery results. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- tests/migration/test_familiar_revision_custody.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-05-T03: rehearse the legacy transition without conversion"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_014_rehearse_lens_upgrade.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-05-T03 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-06 · Safe package ingestion, draft preparation and export

### RF-06-T01

**Contain untrusted package input before parsing**

`slug: bound_familiar_intake` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-05-T03"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/familiar_archive.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/persona-studio-spec.md`, `docs/architecture/canonical-token-philosophy.md`, `guardian/cognition/system_profiles/familiar_package.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Implement one bounded in-memory intake for approved package containers and file sets. Enforce count, depth, per-entry, total expanded and ratio limits while streaming. Normalize and compare paths before opening entries. Deny unsafe types, nested archives and external resources.

**Acceptance criteria.** Accept a valid root and supported folder wrapper. Deny traversal, absolute or drive paths, NULs, separator tricks, duplicate normalized or case-folded names, links, device files, hidden Git controls, encrypted archives, truncated data and decompression bombs. Reads stay within the bound even for dishonest headers.

**Non-goals.** No filesystem extraction, external fetch, parser execution, draft or database write.

**Stop conditions.** Stop if resource use or containment is ambiguous.

#### Allowed Files

- Create `guardian/cognition/system_profiles/familiar_archive.py`
- Create `tests/cognition/test_familiar_archive.py`
- Task artifact `docs/tasks/TASK_2026_12_21_015_bound_familiar_intake.md`

#### Checks to Run

```bash
python -m pytest -q tests/cognition/test_familiar_archive.py tests/cognition/test_familiar_package.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** List boundary values and measured reads for each adversarial vector plus zero-write and zero-network checks. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/familiar_archive.py tests/cognition/test_familiar_archive.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-06-T01: contain untrusted package input before parsing"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_015_bound_familiar_intake.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-06-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-06-T02

**Prepare an inert draft with diagnostics**

`slug: preview_familiar_package` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-06-T01"]`

#### Task Prompt

This change belongs in `guardian/routes/persona_profiles.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/persona-studio-spec.md`, `docs/architecture/agent-tool-loop-contract.md`, `guardian/routes/persona_profiles.py`, `guardian/cognition/system_profiles/familiar_package.py`, `guardian/cognition/system_profiles/familiar_archive.py`, `guardian/command_bus/permission_profiles.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Mount an authenticated, size-limited preview on the profile router. Feed the single intake and validator, then return a draft, component listing, manifest status, unsupported items, field mapping and loss report. Bind any comparison to the owned expected base. Keep unsafe content inert through rendering.

**Acceptance criteria.** Valid input produces a preview with no profile, proposal, grant, persisted draft or pin change. Invalid input gives bounded location-specific errors. Empty input, cancellation, oversize requests and foreign bases have no effects. Command discovery cannot grant a write.

**Non-goals.** No implicit overwrite, save, activation, trust in authored instructions or retained upload.

**Stop conditions.** Stop on raw content leakage in errors, logs or generated command surfaces.

#### Allowed Files

- Edit `guardian/routes/persona_profiles.py`
- Edit `guardian/cognition/system_profiles/familiar_archive.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Edit `tests/cognition/test_familiar_archive.py`
- Task artifact `docs/tasks/TASK_2026_12_21_016_preview_familiar_package.md`

#### Checks to Run

```bash
python -m pytest -q tests/cognition/test_familiar_archive.py tests/cognition/test_familiar_package.py guardian/tests/test_persona_profiles.py tests/command_bus/test_invoke_permission_profile_enforcement.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show response and denial examples, request size enforcement, event counts and before/after database state. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/routes/persona_profiles.py guardian/cognition/system_profiles/familiar_archive.py guardian/tests/test_persona_profiles.py tests/cognition/test_familiar_archive.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-06-T02: prepare an inert draft with diagnostics"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_016_preview_familiar_package.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-06-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-06-T03

**Export only reviewed portable source**

`slug: portable_familiar_export` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-06-T02"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/familiar_portability.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/persona-studio-spec.md`, `docs/architecture/account-export-restore-contract.md`, `guardian/routes/persona_profiles.py`, `guardian/cognition/system_profiles/familiar_package.py`, `guardian/cognition/system_profiles/familiar_archive.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Produce the approved portable directory/archive from an owned exact revision or validated explicitly chosen draft. Include required source, license, permitted metadata and install guides. Preserve unedited bytes. Separate host-only intent and provide a visible exclusions report. Reuse the intake path to check output.

**Acceptance criteria.** An offline reader can unpack and inspect the result with no host service. Reimport compares every supported file byte-for-byte. Missing license, unresolved private taint, embedded secret, unknown sensitive field or traversal fails closed. No binding, approval, private provenance or credentials are serialized.

**Non-goals.** No account backup substitution, silent redaction of supported source, Git publication or runtime switch.

**Stop conditions.** Stop when preserving source and required privacy would conflict.

#### Allowed Files

- Create `guardian/cognition/system_profiles/familiar_portability.py`
- Edit `guardian/routes/persona_profiles.py`
- Create `tests/cognition/test_familiar_portability.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Task artifact `docs/tasks/TASK_2026_12_21_017_portable_familiar_export.md`

#### Checks to Run

```bash
python -m pytest -q tests/cognition/test_familiar_portability.py tests/cognition/test_familiar_package.py tests/cognition/test_familiar_archive.py guardian/tests/test_persona_profiles.py tests/services/test_account_export_persona_profiles.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record portable inventory, hashes before/after, standalone read, exclusion report and synthetic secret scan. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/familiar_portability.py guardian/routes/persona_profiles.py tests/cognition/test_familiar_portability.py guardian/tests/test_persona_profiles.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-06-T03: export only reviewed portable source"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_017_portable_familiar_export.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-06-T03 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-07 · Governed proposal, mutation, approval, commit, restoration and activation

### RF-07-T01

**Compute the exact reviewable change set**

`slug: diff_familiar_components` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-06-T03"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/familiar_diff.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-061, ADR-082, ADR-092, ADR-094. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/persona-studio-spec.md`, `docs/architecture/canonical-token-philosophy.md`, `guardian/cognition/system_profiles/manifest.py`, `guardian/cognition/system_profiles/familiar_package.py`.

**Required change.** Compute a stable, bounded change set for two normalized package and Lens states. Distinguish add, remove, edit, metadata, license and host-setting changes. Compare exact source as well as typed values. Bind the base and result content identities to the complete change set.

**Acceptance criteria.** Adding, deleting, Unicode-only, whitespace-only, metadata-only and inherited-model changes are distinguishable. Equal input yields an empty set. Display truncation never hides that review is incomplete or changes the underlying identity.

**Non-goals.** No grant, persistence, fuzzy rename inference or execution of markup.

**Stop conditions.** Stop on a digest collision in fixtures, incomplete review or non-deterministic output.

#### Allowed Files

- Create `guardian/cognition/system_profiles/familiar_diff.py`
- Create `tests/cognition/test_familiar_diff.py`
- Task artifact `docs/tasks/TASK_2026_12_21_018_diff_familiar_components.md`

#### Checks to Run

```bash
python -m pytest -q tests/cognition/test_familiar_diff.py tests/cognition/test_familiar_package.py tests/cognition/test_familiar_portability.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Give ordered change vectors, content identifiers, no-op and overflow results. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/familiar_diff.py tests/cognition/test_familiar_diff.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-07-T01: compute the exact reviewable change set"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_018_diff_familiar_components.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-07-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-07-T02

**Add durable custody for proposal decisions**

`slug: persist_familiar_decisions` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-07-T01"]`

#### Task Prompt

This change belongs in `guardian/db/models.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-061, ADR-082, ADR-092, ADR-094. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/data-and-storage.md`, `docs/architecture/account-export-restore-contract.md`, `guardian/db/models.py`, `guardian/tools/approval_tokens.py`, `guardian/command_bus/store.py`, `docs/architecture/00-current-state.md`.

**Required change.** Add one ratified Alembic transition for account-bound proposals and single-use decision evidence, including pre-creation targets, expected base, exact change identity, actor, reason, deadline, replay identity and immutable outcome linkage. Keep revision custody in PersonaProfileRevision. Restrict sensitive payload lifetime.

**Acceptance criteria.** PostgreSQL upgrades preserve history. Ownership, target, proposal and decision uniqueness hold across competing inserts and restart. Invalid transitions and duplicate consumption fail. Expired draft data can be retired without erasing audit references. Only the source head/count changes in current state.

**Non-goals.** No new approval engine, issuer, automatic decision, mutation or transferable proof.

**Stop conditions.** Stop on a reusable existing store that invalidates this ratified plan, changed head or archive ambiguity.

#### Allowed Files

- Edit `guardian/db/models.py`
- Create `guardian/db/migrations/versions/2c81de3cecf8_record_familiar_decisions.py`
- Create `tests/migration/test_familiar_decisions.py`
- Edit `docs/architecture/00-current-state.md`
- Task artifact `docs/tasks/TASK_2026_12_21_019_persist_familiar_decisions.md`

#### Checks to Run

```bash
python -m pytest -q tests/migration/test_familiar_decisions.py tests/migration/test_familiar_revision_custody.py tests/architecture/test_published_migration_head_claim.py
make PYTHON=python3 docs
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Include graph check, upgrade/recovery, uniqueness race, retention behavior and account-export disposition. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/db/models.py guardian/db/migrations/versions/2c81de3cecf8_record_familiar_decisions.py tests/migration/test_familiar_decisions.py docs/architecture/00-current-state.md
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-07-T02: add durable custody for proposal decisions"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_019_persist_familiar_decisions.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-07-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-07-T03

**Stage an owned create or revision proposal**

`slug: propose_familiar_change` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-07-T02"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_proposals.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-061, ADR-082, ADR-092, ADR-094. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/persona-studio-spec.md`, `docs/architecture/agent-tool-loop-contract.md`, `guardian/routes/persona_profiles.py`, `guardian/cognition/system_profiles/familiar_diff.py`, `guardian/command_bus/store.py`, `guardian/command_bus/permission_profiles.py`.

**Required change.** Build the common server proposal boundary for manual, import and later assisted changes. Authenticate principal and scope. Validate target or new-profile intent, base, source, affected components, rationale and permissible data. Compute the diff server-side. Bind an idempotency key to this exact request.

**Acceptance criteria.** Owner can inspect a proposal and its complete diff after restart. Same request returns its identity, different arguments with that key conflict. Forged actors, unsupported operations, empty edits, foreign targets and stale bases cannot produce a committable proposal. No profile or pin changes.

**Non-goals.** No delegate grant, decision, commit, tool exposure or provider call.

**Stop conditions.** Stop for an unowned draft or unsafe exposure through the command manifest.

#### Allowed Files

- Create `guardian/services/familiar_proposals.py`
- Edit `guardian/routes/persona_profiles.py`
- Create `tests/services/test_familiar_proposals.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Task artifact `docs/tasks/TASK_2026_12_21_020_propose_familiar_change.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_proposals.py tests/cognition/test_familiar_diff.py guardian/tests/test_persona_profiles.py tests/command_bus/test_invoke_permission_profile_enforcement.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Supply create/update examples, scoped read denial, replay and no-effect evidence. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_proposals.py guardian/routes/persona_profiles.py tests/services/test_familiar_proposals.py guardian/tests/test_persona_profiles.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-07-T03: stage an owned create or revision proposal"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_020_propose_familiar_change.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-07-T03 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-07-T04

**Bind a human decision to one proposed change**

`slug: decide_familiar_change` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-07-T03"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_approval.py`

**Governing ADRs.** ADR-005, ADR-061, ADR-082, ADR-092, ADR-094, ADR-105. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/agent-tool-loop-contract.md`, `docs/architecture/provider-tool-turn-boundary-contract.md`, `guardian/routes/persona_profiles.py`, `guardian/services/familiar_proposals.py`, `guardian/tools/approval_tokens.py`, `guardian/command_bus/permission_profiles.py`.

**Required change.** Support explicit authenticated review, approve, decline and withdrawal. Bind the decision to account, human actor, operation, target, expected base, full diff and result identity, policy context and expiry. Re-read ownership and decision state. Record who decided and why without persisting a reusable secret.

**Acceptance criteria.** Approval of the displayed proposal is verifiable. Edited, stale, expired, withdrawn, foreign, mixed-principal, model-generated or replayed decisions fail. A decision alone changes neither the committed revision nor the pin. Rejection remains terminal for that proposal.

**Non-goals.** No approval from chat prose, tool output, operator key, IDDB, tests or a generic tool token.

**Stop conditions.** Stop if a genuine user decision cannot be distinguished from an agent call.

#### Allowed Files

- Create `guardian/services/familiar_approval.py`
- Edit `guardian/routes/persona_profiles.py`
- Create `tests/services/test_familiar_approval.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Task artifact `docs/tasks/TASK_2026_12_21_021_decide_familiar_change.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_approval.py tests/services/test_familiar_proposals.py guardian/tests/test_persona_profiles.py tests/command_bus/test_invoke_permission_profile_enforcement.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Include actor and audience matrix, tamper tests, expiry and withdrawal traces and zero append count. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_approval.py guardian/routes/persona_profiles.py tests/services/test_familiar_approval.py guardian/tests/test_persona_profiles.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-07-T04: bind a human decision to one proposed change"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_021_decide_familiar_change.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-07-T04 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-07-T05

**Consume a decision and append exactly once**

`slug: commit_familiar_revision` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-07-T04"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_commit.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-061, ADR-082, ADR-092, ADR-094. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/data-and-storage.md`, `docs/architecture/account-export-restore-contract.md`, `guardian/services/familiar_proposals.py`, `guardian/services/familiar_approval.py`, `guardian/cognition/system_profiles/store.py`.

**Required change.** Within the existing owned transaction, reload the approved proposal, lock decision and head consistently, recheck current authority, expiry, policy, base and diff, consume once and append with authored and approving actors, rationale and immutable evidence. Return the same result for exact completed retries.

**Acceptance criteria.** Concurrent commits and revoke-versus-commit produce one ordered outcome. Changed content, stale base, denial, failed policy and fault between consumption and append leave no partial effect. An authorized create binds once. Readback matches the exact reviewed bytes and preserves active pins.

**Non-goals.** No public shortcut, generic save token, partial batch, implicit activation or blind retry on conflict.

**Stop conditions.** Stop if consumption and append cannot share the transaction.

#### Allowed Files

- Create `guardian/services/familiar_commit.py`
- Edit `guardian/services/familiar_approval.py`
- Edit `guardian/cognition/system_profiles/store.py`
- Create `tests/services/test_familiar_commit.py`
- Edit `tests/services/test_familiar_approval.py`
- Task artifact `docs/tasks/TASK_2026_12_21_022_commit_familiar_revision.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_commit.py tests/services/test_familiar_approval.py tests/services/test_familiar_proposals.py tests/migration/test_familiar_revision_custody.py tests/migration/test_familiar_decisions.py guardian/tests/test_persona_profiles.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record competing outcomes, authorization linkage, no-op behavior, stored bytes and injected rollback. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_commit.py guardian/services/familiar_approval.py guardian/cognition/system_profiles/store.py tests/services/test_familiar_commit.py tests/services/test_familiar_approval.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-07-T05: consume a decision and append exactly once"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_022_commit_familiar_revision.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-07-T05 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-07-T06

**Route every public package write through the same commit**

`slug: guard_familiar_writes` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-07-T05"]`

#### Task Prompt

This change belongs in `guardian/routes/persona_profiles.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-058, ADR-061, ADR-082, ADR-092, ADR-094. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/agent-tool-loop-contract.md`, `docs/architecture/provider-tool-turn-boundary-contract.md`, `guardian/routes/persona_profiles.py`, `guardian/command_bus/invoke.py`, `guardian/command_bus/permission_profiles.py`, `guardian/tools/policy.py`, `guardian/command_bus/redaction_policy.py`, `guardian/command_bus/manifest.py`.

**Required change.** Expose the governed commit on the existing profile router with restrictive tool policy, permission classification and redaction. Audit direct POST, PATCH and command paths. Preserve previously valid legacy-only saves while preventing replacement, downgrade or package attachment without the same validated proposal and decision.

**Acceptance criteria.** The owner can commit the reviewed create or update and read it back. Direct package patches, forged legacy replacements, alternate verbs, tool discovery and delegated calls cannot bypass review. No proposal bytes, credentials or authority material appear in command logs.

**Non-goals.** No new command bus, implicit legacy authority, activation or broad agent exposure.

**Stop conditions.** Stop on any alternate writer or new command lacking a deny-by-default policy.

#### Allowed Files

- Edit `guardian/routes/persona_profiles.py`
- Edit `guardian/services/familiar_commit.py`
- Edit `guardian/tools/policy.py`
- Edit `guardian/command_bus/permission_profiles.py`
- Edit `guardian/command_bus/redaction_policy.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Edit `tests/routes/test_command_bus_phase1_invoke.py`
- Task artifact `docs/tasks/TASK_2026_12_21_023_guard_familiar_writes.md`

#### Checks to Run

```bash
python -m pytest -q guardian/tests/test_persona_profiles.py tests/services/test_familiar_commit.py tests/services/test_familiar_approval.py tests/routes/test_command_bus_phase1_invoke.py tests/command_bus/test_invoke_permission_profile_enforcement.py guardian/tests/test_persona_profile_runtime.py tests/command_bus/test_manifest.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Attach route-to-guard coverage, redacted command receipt, successful readback and denial logs. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/routes/persona_profiles.py guardian/services/familiar_commit.py guardian/tools/policy.py guardian/command_bus/permission_profiles.py guardian/command_bus/redaction_policy.py guardian/tests/test_persona_profiles.py tests/routes/test_command_bus_phase1_invoke.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-07-T06: route every public package write through the same commit"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_023_guard_familiar_writes.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-07-T06 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-07-T07

**Stage a historical revision as a new proposal**

`slug: restore_familiar_revision` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-07-T06"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_proposals.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-061, ADR-082, ADR-092, ADR-094. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/account-export-restore-contract.md`, `docs/architecture/data-and-storage.md`, `guardian/routes/persona_profiles.py`, `guardian/cognition/system_profiles/store.py`, `guardian/services/familiar_proposals.py`, `guardian/services/familiar_commit.py`.

**Required change.** Load an owned immutable historical revision, validate it against current safety policy and compare it to the current head. Propose its supported authored state with both parent and restoration source. Use the same review and approved commit with fresh authorization.

**Acceptance criteria.** Restoring revision 1 from 3 produces 4 with parent 3 and source 1. Revisions 1 through 3 stay identical and the thread retains its pin. No prior grant, secret, owner or binding is resurrected. A stale or invalid source, denial and conflict do nothing.

**Non-goals.** No destructive rewind, direct database restore, authorization replay or activation.

**Stop conditions.** Stop for unmappable legacy content or ambiguous source lineage.

#### Allowed Files

- Edit `guardian/services/familiar_proposals.py`
- Edit `guardian/routes/persona_profiles.py`
- Edit `tests/services/test_familiar_proposals.py`
- Edit `tests/services/test_familiar_commit.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Task artifact `docs/tasks/TASK_2026_12_21_024_restore_familiar_revision.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_proposals.py tests/services/test_familiar_commit.py guardian/tests/test_persona_profiles.py tests/services/test_account_export_persona_profiles.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** List the four content hashes, lineage links, fresh decision and stable binding and pin. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_proposals.py guardian/routes/persona_profiles.py tests/services/test_familiar_proposals.py tests/services/test_familiar_commit.py guardian/tests/test_persona_profiles.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-07-T07: stage a historical revision as a new proposal"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_024_restore_familiar_revision.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-07-T07 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-07-T08

**Activate only the reviewed thread target**

`slug: guard_lens_activation` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-07-T07"]`

#### Task Prompt

This change belongs in `guardian/routes/chat.py`

**Governing ADRs.** ADR-005, ADR-024, ADR-058, ADR-081, ADR-082, ADR-091, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/chat-runtime-contract.md`, `docs/architecture/chat-runtime-state-contract.md`, `docs/architecture/identity-precedence-contract.md`, `guardian/cognition/system_profiles/resolver.py`, `guardian/routes/chat.py`, `guardian/core/pgdb.py`, `guardian/command_bus/invoke.py`.

**Required change.** Extend the owned lens-selection and guardian.profile.switch path to compare the reviewed committed head and prior thread state at the write boundary. Revalidate owner, binding and policy, pin the server-resolved pair atomically and read it back. Preserve existing default, catalog and clear semantics.

**Acceptance criteria.** Explicit selection affects exactly one authorized conversation. A race with another selection or head update requires review again. Forged client revisions, drafts, wrong account, command replay mismatch and failed readback cannot report success. Existing pinned conversations stay unchanged.

**Non-goals.** No global activation, direct client pinning, repinning on save or runtime execution grant.

**Stop conditions.** Stop if the public and command switch paths diverge.

#### Allowed Files

- Edit `guardian/routes/chat.py`
- Edit `guardian/cognition/system_profiles/resolver.py`
- Edit `guardian/core/pgdb.py`
- Edit `tests/routes/test_chat_profile_state.py`
- Edit `tests/cognition/test_system_profile_resolver.py`
- Edit `tests/routes/test_command_bus_phase1_invoke.py`
- Task artifact `docs/tasks/TASK_2026_12_21_025_guard_lens_activation.md`

#### Checks to Run

```bash
python -m pytest -q tests/routes/test_chat_profile_state.py tests/cognition/test_system_profile_resolver.py tests/routes/test_command_bus_phase1_invoke.py guardian/tests/test_persona_profile_runtime.py tests/migration/test_thread_persona_profile_revision_migration.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Provide the command receipt, two-thread before/after readback, competing switch outcomes and failed-read reconciliation. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/routes/chat.py guardian/cognition/system_profiles/resolver.py guardian/core/pgdb.py tests/routes/test_chat_profile_state.py tests/cognition/test_system_profile_resolver.py tests/routes/test_command_bus_phase1_invoke.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-07-T08: activate only the reviewed thread target"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_025_guard_lens_activation.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-07-T08 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-08 · Guardian runtime resolution and revision integration

### RF-08-T01

**Resolve an owned exact revision in Guardian**

`slug: resolve_familiar_pin` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-07-T08"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/resolver.py`

**Governing ADRs.** ADR-001, ADR-005, ADR-058, ADR-081, ADR-082, ADR-091, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/chat-runtime-contract.md`, `docs/architecture/chat-runtime-state-contract.md`, `docs/architecture/identity-precedence-contract.md`, `guardian/cognition/system_profiles/resolver.py`, `guardian/cognition/system_profiles/store.py`.

**Required change.** Resolve the server-owned profile and revision pair at the existing resolver. Select only the ratified runtime projection, applying profile, Project and account precedence within live policy. Keep catalog, flow and unselected defaults and explicit versus inherited model behavior distinct.

**Acceptance criteria.** With revision N active and N+1 saved, resolve N reproducibly. Foreign, corrupt or missing explicit pins fail closed without selecting latest. A clean default remains usable. No authored permission, voice, tool or retrieval request becomes effective solely by loading it.

**Non-goals.** No new runtime principal, alias assignment, silent fallback or account grant.

**Stop conditions.** Stop if the existing precedence contract cannot explain a choice.

#### Allowed Files

- Edit `guardian/cognition/system_profiles/resolver.py`
- Edit `guardian/cognition/system_profiles/store.py`
- Edit `tests/cognition/test_system_profile_resolver.py`
- Edit `guardian/tests/test_persona_profile_runtime.py`
- Task artifact `docs/tasks/TASK_2026_12_21_026_resolve_familiar_pin.md`

#### Checks to Run

```bash
python -m pytest -q tests/cognition/test_system_profile_resolver.py guardian/tests/test_persona_profile_runtime.py tests/routes/test_chat_profile_state.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record pin-to-manifest-to-projection values and permitted and denied fallback cases. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/resolver.py guardian/cognition/system_profiles/store.py tests/cognition/test_system_profile_resolver.py guardian/tests/test_persona_profile_runtime.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-08-T01: resolve an owned exact revision in Guardian"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_026_resolve_familiar_pin.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-08-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-08-T02

**Render only the ratified guidance projection**

`slug: bound_familiar_guidance` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-08-T01"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_prompt_builder.py`

**Governing ADRs.** ADR-004, ADR-005, ADR-013, ADR-082, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/chat-runtime-contract.md`, `docs/architecture/personal-facts-guardrails-contract.md`, `docs/architecture/router-decision-table.md`, `guardian/cognition/system_prompt_builder.py`, `guardian/cognition/system_profiles/resolver.py`.

**Required change.** Map only approved component roles in the ratified order into the existing profile guidance block. Enforce size, delimiters and priority. Exclude package metadata, install instructions, IDDB evidence, raw authorization and private host fields. Preserve existing deterministic Lens prompt semantics.

**Acceptance criteria.** Golden synthetic requests show unchanged legacy output, stable supported guidance and explicit overflow behavior. Adversarial content cannot become a system role, tool instruction with authority, extra turn or retrieval permission. Excluded canaries are absent from traces.

**Non-goals.** No new prompt stack, implicit stacking, code execution, policy override or broad context injection.

**Stop conditions.** Stop for an unapproved role or silent truncation of a required boundary.

#### Allowed Files

- Edit `guardian/cognition/system_prompt_builder.py`
- Edit `guardian/cognition/system_profiles/resolver.py`
- Edit `tests/test_persona_prompt_wiring.py`
- Edit `tests/cognition/test_system_profile_resolver.py`
- Task artifact `docs/tasks/TASK_2026_12_21_027_bound_familiar_guidance.md`

#### Checks to Run

```bash
python -m pytest -q tests/test_persona_prompt_wiring.py tests/cognition/test_system_profile_resolver.py guardian/tests/test_persona_profile_runtime.py tests/core/test_prompts_personal_facts.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Include bounded prompt comparisons, order, exclusions and policy negative controls. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_prompt_builder.py guardian/cognition/system_profiles/resolver.py tests/test_persona_prompt_wiring.py tests/cognition/test_system_profile_resolver.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-08-T02: render only the ratified guidance projection"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_027_bound_familiar_guidance.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-08-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-08-T03

**Freeze revision identity at chat acceptance**

`slug: capture_familiar_selection` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-08-T02"]`

#### Task Prompt

This change belongs in `guardian/core/chat_completion_service.py`

**Governing ADRs.** ADR-001, ADR-003, ADR-082, ADR-087, ADR-091, ADR-112, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/chat-runtime-contract.md`, `docs/architecture/chat-runtime-state-contract.md`, `guardian/tasks/types.py`, `guardian/core/chat_completion_service.py`, `guardian/core/chat_persona_attribution.py`.

**Required change.** Bind the accepted PersonaSelectionSnapshot and attribution to the resolved owned revision or its existing exact reference before enqueue. Preserve message versus request identity, account, Project ceiling and deadline. Carry only minimum safe provenance.

**Acceptance criteria.** After acceptance, a head change or thread switch never rewrites queued work. Legacy default tasks still decode. Mismatched identities, forged snapshots and cross-account input fail closed. Payloads contain neither raw private source nor authority.

**Non-goals.** No second queue, implicit reselection, extending deadlines or new attribution store.

**Stop conditions.** Stop for incompatible queued payloads or a required storage migration.

#### Allowed Files

- Edit `guardian/core/chat_completion_service.py`
- Edit `guardian/tasks/types.py`
- Edit `guardian/core/chat_persona_attribution.py`
- Edit `tests/tasks/test_chat_completion_profile_snapshot.py`
- Edit `tests/core/test_chat_persona_attribution.py`
- Task artifact `docs/tasks/TASK_2026_12_21_028_capture_familiar_selection.md`

#### Checks to Run

```bash
python -m pytest -q tests/tasks/test_chat_completion_profile_snapshot.py tests/core/test_chat_persona_attribution.py tests/core/test_chat_completion_service.py tests/cognition/test_system_profile_resolver.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Compare sanitized acceptance, durable attempt and queue identities before and after a competing edit. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/core/chat_completion_service.py guardian/tasks/types.py guardian/core/chat_persona_attribution.py tests/tasks/test_chat_completion_profile_snapshot.py tests/core/test_chat_persona_attribution.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-08-T03: freeze revision identity at chat acceptance"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_028_capture_familiar_selection.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-08-T03 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-08-T04

**Corroborate the accepted revision at execution and completion**

`slug: corroborate_familiar_execution` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-08-T03"]`

#### Task Prompt

This change belongs in `guardian/workers/chat_worker.py`

**Governing ADRs.** ADR-001, ADR-003, ADR-082, ADR-087, ADR-091, ADR-112, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/chat-runtime-contract.md`, `docs/architecture/chat-runtime-state-contract.md`, `guardian/workers/chat_worker.py`, `guardian/core/chat_persona_attribution.py`, `guardian/core/pgdb.py`.

**Required change.** Use existing trusted dispatch and completion corroboration to execute only the accepted snapshot under current ceilings. Attribute the persisted result to the revision actually used. Recheck revoked access and terminal attempt ownership on retry.

**Acceptance criteria.** A delayed job uses the accepted revision after a newer save. Revocation, mismatched owner, absent revision, stale lease or inconsistent completion produces no wrongly attributed successful message. Retries cannot duplicate the result. Existing default work remains valid.

**Non-goals.** No worker authority widening, automatic rebind or success inferred from enqueue.

**Stop conditions.** Stop if runtime evidence and durable attribution differ.

#### Allowed Files

- Edit `guardian/workers/chat_worker.py`
- Edit `guardian/core/chat_persona_attribution.py`
- Edit `guardian/core/pgdb.py`
- Edit `tests/workers/test_chat_worker_persona_corroboration.py`
- Edit `tests/db/test_chat_result_persona_corroboration.py`
- Task artifact `docs/tasks/TASK_2026_12_21_029_corroborate_familiar_execution.md`

#### Checks to Run

```bash
python -m pytest -q tests/workers/test_chat_worker_persona_corroboration.py tests/db/test_chat_result_persona_corroboration.py tests/core/test_chat_persona_attribution.py tests/tasks/test_chat_completion_profile_snapshot.py tests/test_persona_prompt_wiring.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show acceptance-to-worker-to-result correlation, denial paths and single terminal outcome. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/workers/chat_worker.py guardian/core/chat_persona_attribution.py guardian/core/pgdb.py tests/workers/test_chat_worker_persona_corroboration.py tests/db/test_chat_result_persona_corroboration.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-08-T04: corroborate the accepted revision at execution and completion"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_029_corroborate_familiar_execution.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-08-T04 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-09 · Lens Editor reconstruction

### RF-09-T01

**Mount package navigation inside the current editor**

`slug: mount_familiar_explorer` · `task_lane: standard` · `area: frontend` · `risk: MED` · `dependencies: ["RF-08-T04"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/PersonaStudioPage.tsx`

**Governing ADRs.** ADR-058, ADR-064, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/design/native-presentation-sdk-contract.md`, `docs/architecture/design/module-header-design-and-secondary-pill-nav-contract.md`, `frontend/src/components/persona/layout/AppShell.tsx`, `frontend/src/components/surface/FrameCard.tsx`, `frontend/src/features/personaStudio/PersonaStudioPage.tsx`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Use the existing /persona-studio route and two FrameCards. Place a collapsible grouped navigator in the editor, with ordered components, role and requirement labels, metadata, license, install guides and visible PACKAGE.json status. Couple one selection to a readable source pane.

**Acceptance criteria.** Keyboard, focus return, selected state and narrow stacked layout work for populated, absent-manifest, empty and read-only packages. Both Lens panels, scene, Dock and compact header remain intact. Counts derive from actual files. No clipping, horizontal overflow or copied Moss theme.

**Non-goals.** No replacement shell, global styling, new route, third top-level frame or save.

**Stop conditions.** Stop if an original is unavailable or token-compatible composition is impossible.

#### Allowed Files

- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Create `frontend/src/features/personaStudio/components/FamiliarExplorer.tsx`
- Create `frontend/src/features/personaStudio/__tests__/FamiliarExplorer.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/PersonaStudioTwoPaneLayout.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/PersonaStudioShell.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_030_mount_familiar_explorer.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarExplorer.test.tsx features/personaStudio/__tests__/PersonaStudioTwoPaneLayout.test.tsx features/personaStudio/__tests__/PersonaStudioShell.test.tsx features/personaStudio/__tests__/persona-studio-route-navigation-boundary.test.tsx features/personaStudio/__tests__/PersonaStudioPage.render-safety.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show the two source reference IDs, layout assertions, selected source correspondence, accessibility and narrow viewport results. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/components/FamiliarExplorer.tsx frontend/src/features/personaStudio/__tests__/FamiliarExplorer.test.tsx frontend/src/features/personaStudio/__tests__/PersonaStudioTwoPaneLayout.test.tsx frontend/src/features/personaStudio/__tests__/PersonaStudioShell.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-09-T01: mount package navigation inside the current editor"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_030_mount_familiar_explorer.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-09-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-09-T02

**Edit a selected component in the acknowledged draft**

`slug: edit_familiar_source` · `task_lane: standard` · `area: frontend` · `risk: MED` · `dependencies: ["RF-09-T01"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/components/FamiliarComponentEditor.tsx`

**Governing ADRs.** ADR-058, ADR-064, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/design/native-presentation-sdk-contract.md`, `frontend/src/features/personaStudio/personaStudioStore.ts`, `frontend/src/features/personaStudio/components/FamiliarExplorer.tsx`, `guardian/cognition/system_profiles/familiar_package.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Bind raw component editing, validation and keyboard navigation to the same selected local draft. Keep untouched bytes, diagnostics, unsaved edits and selection per profile. Treat source and manifest text as untrusted and allow a safe revert.

**Acceptance criteria.** Editing one component changes only its pending bytes. Invalid input remains inspectable and unsaveable. Switching files preserves buffered work. Removal is visible in review. Script tags, unsafe links and embedded media never execute or fetch. No backend write occurs.

**Non-goals.** No HTML injection, independent document store, inferred fixes or auto-rendered instructions.

**Stop conditions.** Stop if selecting another component discards edits.

#### Allowed Files

- Create `frontend/src/features/personaStudio/components/FamiliarComponentEditor.tsx`
- Edit `frontend/src/features/personaStudio/components/FamiliarExplorer.tsx`
- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioStore.ts`
- Create `frontend/src/features/personaStudio/__tests__/FamiliarComponentEditor.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_031_edit_familiar_source.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarComponentEditor.test.tsx features/personaStudio/__tests__/FamiliarExplorer.test.tsx features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx features/personaStudio/__tests__/PersonaStudioPage.render-safety.test.tsx features/personaStudio/__tests__/persona-studio-profile-draft-validation-boundary.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Give field and byte differences, keyboard checks, invalid-buffer retention and a zero-request trace. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/components/FamiliarComponentEditor.tsx frontend/src/features/personaStudio/components/FamiliarExplorer.tsx frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/personaStudioStore.ts frontend/src/features/personaStudio/__tests__/FamiliarComponentEditor.test.tsx frontend/src/features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-09-T02: edit a selected component in the acknowledged draft"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_031_edit_familiar_source.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-09-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-09-T03

**Keep Lens settings and both inspection surfaces on one draft**

`slug: retain_lens_controls` · `task_lane: standard` · `area: frontend` · `risk: MED` · `dependencies: ["RF-09-T02"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/PersonaStudioPage.tsx`

**Governing ADRs.** ADR-058, ADR-064, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/persona-studio-spec.md`, `frontend/src/features/personaStudio/components/PersonaVoicePanel.tsx`, `frontend/src/features/personaStudio/lib/personaStudioConfigurator.ts`, `frontend/src/features/personaStudio/PersonaPreviewPanel.tsx`, `frontend/src/features/personaStudio/personaStudioStore.ts`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Keep the common identity, behavior and voice path, local Build and Test, profile menu, duplicate, status, Revert and Save. Reconcile the single Advanced disclosure with model intent and tuning, permissions, tools, skills, retrieval, observational Activation & Bindings, editable host Manifest and honest Effective inspection. Separate the portable metadata view.

**Acceptance criteria.** Round-trip valid form and JSON edits on the same draft. Invalid JSON, foreign IDs and grant fields do not mutate it. Inherited values, unsaved advanced controls and voice survive navigation. Build reveals its changed control. Test stays ephemeral. Unresolved intent is never displayed as granted.

**Non-goals.** No new provider call, fake effectiveness, binding editor or hidden deletion.

**Stop conditions.** Stop if a legacy control, validation path or local-only behavior is lost.

#### Allowed Files

- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioStore.ts`
- Edit `frontend/src/features/personaStudio/types.ts`
- Edit `frontend/src/features/personaStudio/__tests__/PersonaStudioPage.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/persona-studio-effective-config-preview-boundary.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/persona-studio-permission-retrieval-preview-boundary.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_032_retain_lens_controls.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/PersonaStudioPage.test.tsx features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx features/personaStudio/__tests__/persona-studio-effective-config-preview-boundary.test.tsx features/personaStudio/__tests__/persona-studio-permission-retrieval-preview-boundary.test.tsx features/personaStudio/__tests__/persona-studio-profile-draft-validation-boundary.test.tsx features/personaStudio/__tests__/personaStudioConfigurator.test.ts features/personaStudio/__tests__/PersonaStudioTwoPaneLayout.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Supply the before/after control map, accessible toggle checks, request counts and inheritance comparisons. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/personaStudioStore.ts frontend/src/features/personaStudio/types.ts frontend/src/features/personaStudio/__tests__/PersonaStudioPage.test.tsx frontend/src/features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx frontend/src/features/personaStudio/__tests__/persona-studio-effective-config-preview-boundary.test.tsx frontend/src/features/personaStudio/__tests__/persona-studio-permission-retrieval-preview-boundary.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-09-T03: keep Lens settings and both inspection surfaces on one draft"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_032_retain_lens_controls.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-09-T03 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-09-T04

**Accept package drops across the mounted page**

`slug: preview_whole_page_drop` · `task_lane: standard` · `area: frontend` · `risk: MED` · `dependencies: ["RF-09-T03"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/PersonaStudioPage.tsx`

**Governing ADRs.** ADR-058, ADR-064, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/design/native-presentation-sdk-contract.md`, `frontend/src/components/persona/layout/AppShell.tsx`, `frontend/src/features/personaStudio/PersonaStudioPage.tsx`, `guardian/routes/persona_profiles.py`, `guardian/cognition/system_profiles/familiar_archive.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Handle file drag enter, leave, drop and cancellation across both frames, their whitespace and nested targets. Suppress file navigation only for applicable drops. Provide the same preview through a labelled keyboard file chooser. Use the bounded RF-06 endpoint and one accessible progress and error surface.

**Acceptance criteria.** A drop in each region triggers one validation request. Text drags keep native behavior. Invalid, excessive, mixed, repeated, cancelled or late responses preserve the existing dirty draft and selection. Keyboard and screen reader users can reach and dismiss the same report.

**Non-goals.** No app-wide interception, permanent overlay, implicit apply, background upload or hidden write.

**Stop conditions.** Stop if the whole mounted page cannot be covered within this boundary.

#### Allowed Files

- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Create `frontend/src/features/personaStudio/components/FamiliarIntake.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Create `frontend/src/features/personaStudio/__tests__/FamiliarIntake.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts`
- Edit `frontend/src/features/personaStudio/__tests__/PersonaStudioTwoPaneLayout.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_033_preview_whole_page_drop.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarIntake.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts features/personaStudio/__tests__/PersonaStudioTwoPaneLayout.test.tsx features/personaStudio/__tests__/PersonaStudioPage.render-safety.test.tsx features/personaStudio/__tests__/persona-studio-route-navigation-boundary.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record a hit-region map, event/request counts, focus recovery and failure-state assertions. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/components/FamiliarIntake.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/__tests__/FamiliarIntake.test.tsx frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts frontend/src/features/personaStudio/__tests__/PersonaStudioTwoPaneLayout.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-09-T04: accept package drops across the mounted page"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_033_preview_whole_page_drop.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-09-T04 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-09-T05

**Apply an inspected package to the local draft only**

`slug: apply_familiar_preview` · `task_lane: standard` · `area: frontend` · `risk: MED` · `dependencies: ["RF-09-T04"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/components/FamiliarIntake.tsx`

**Governing ADRs.** ADR-058, ADR-064, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `frontend/src/features/personaStudio/personaStudioStore.ts`, `frontend/src/features/personaStudio/components/FamiliarIntake.tsx`, `guardian/cognition/system_profiles/manifest.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Show component and manifest changes, omissions, warnings and target before applying a preview. Require explicit draft replacement or a new draft choice. Recheck draft identity and base on apply. Preserve applicable runtime settings and allow cancellation or revert.

**Acceptance criteria.** Successful application changes one draft only. Dirty replacement requires explicit confirmation. A changed target, blocked diagnostic or obsolete response leaves both drafts intact. No confirmation here approves, commits or activates a revision.

**Non-goals.** No automatic overwrite, persisted save, grant or silent metadata repair.

**Stop conditions.** Stop if excluded or conflicting fields cannot be explained.

#### Allowed Files

- Edit `frontend/src/features/personaStudio/components/FamiliarIntake.tsx`
- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioStore.ts`
- Edit `frontend/src/features/personaStudio/__tests__/FamiliarIntake.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_034_apply_familiar_preview.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarIntake.test.tsx features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx features/personaStudio/__tests__/persona-studio-profile-draft-validation-boundary.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show preview-versus-draft equivalence, retained settings and absence of commit or selection requests. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/components/FamiliarIntake.tsx frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/personaStudioStore.ts frontend/src/features/personaStudio/__tests__/FamiliarIntake.test.tsx frontend/src/features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-09-T05: apply an inspected package to the local draft only"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_034_apply_familiar_preview.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-09-T05 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-09-T06

**Review a proposal before an acknowledged save**

`slug: review_familiar_save` · `task_lane: architecture_impact` · `area: frontend` · `risk: HIGH` · `dependencies: ["RF-09-T05"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/components/FamiliarReview.tsx`

**Governing ADRs.** ADR-005, ADR-058, ADR-064, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/persona-studio-spec.md`, `guardian/routes/persona_profiles.py`, `guardian/services/familiar_proposals.py`, `guardian/services/familiar_approval.py`, `guardian/services/familiar_commit.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Use Save on package drafts to request the RF-07 proposal. Show target, base, full diff, authorship, consequences and rationale. Capture explicit approval or rejection, then issue the separate governed commit. Refresh the acknowledged baseline only from verified same-attempt readback.

**Acceptance criteria.** Rejection causes no append. Stale base, network loss and double-click preserve work and allow safe reconciliation. Status never predicts a revision. Edits since review invalidate approval. Legacy Save, Duplicate and Revert still work. The active pin does not move.

**Non-goals.** No auto-approval, direct package PATCH or success from a pending response.

**Stop conditions.** Stop on incomplete review, stale authorization or missing authoritative readback.

#### Allowed Files

- Create `frontend/src/features/personaStudio/components/FamiliarReview.tsx`
- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Edit `frontend/src/features/personaStudio/personaStudioStore.ts`
- Create `frontend/src/features/personaStudio/__tests__/FamiliarReview.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts`
- Task artifact `docs/tasks/TASK_2026_12_21_035_review_familiar_save.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarReview.test.tsx features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx features/personaStudio/__tests__/persona-studio-profile-draft-validation-boundary.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show the ordered request and response sequence, revision labels, denial and changed-after-review cases. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/components/FamiliarReview.tsx frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/personaStudioStore.ts frontend/src/features/personaStudio/__tests__/FamiliarReview.test.tsx frontend/src/features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-09-T06: review a proposal before an acknowledged save"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_035_review_familiar_save.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-09-T06 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-09-T07

**Offer an explicit portable export in the editor**

`slug: download_portable_familiar` · `task_lane: standard` · `area: frontend` · `risk: MED` · `dependencies: ["RF-09-T06"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/PersonaStudioPage.tsx`

**Governing ADRs.** ADR-058, ADR-064, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/account-export-restore-contract.md`, `frontend/src/features/personaStudio/personaStudioApi.ts`, `guardian/cognition/system_profiles/familiar_portability.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Add a compact export action for an unambiguous saved revision or expressly selected validated draft. Show exact source, omissions and privacy warnings before requesting the portable output. Handle denial and release temporary download references.

**Acceptance criteria.** The downloaded name and bytes match the selected revision and validated source. A sensitive or invalid package does not download. Cancellation and a stale selection do not leak a prior response or alter the draft, active pin or account archive.

**Non-goals.** No account backup, silent upload, Git dependency or inclusion of private diagnostics.

**Stop conditions.** Stop if displayed exclusions and actual content disagree.

#### Allowed Files

- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Edit `frontend/src/features/personaStudio/__tests__/PersonaStudioPage.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts`
- Task artifact `docs/tasks/TASK_2026_12_21_036_download_portable_familiar.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/PersonaStudioPage.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts features/personaStudio/__tests__/PersonaStudioPage.render-safety.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Provide requested identity, downloaded digest check, rejection cases and state comparisons. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/__tests__/PersonaStudioPage.test.tsx frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-09-T07: offer an explicit portable export in the editor"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_036_download_portable_familiar.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-09-T07 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-09-T08

**Confirm and read back conversation activation**

`slug: select_committed_familiar` · `task_lane: architecture_impact` · `area: frontend` · `risk: HIGH` · `dependencies: ["RF-09-T07"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/PersonaStudioPage.tsx`

**Governing ADRs.** ADR-005, ADR-058, ADR-064, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/chat-runtime-contract.md`, `frontend/src/features/settings/components/MyGuardianPanel.tsx`, `frontend/src/features/personaStudio/personaStudioApi.ts`, `guardian/routes/chat.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Reuse the My Guardian conversation selection client for an explicit thread and committed target. Display draft, saved head and active pin distinctly. Confirm the target and verify command outcome against a fresh thread read. Keep the binding inspector observational.

**Acceptance criteria.** Pending, lost and conflicting responses never mark a revision active prematurely. Only the intended thread changes. No-thread mode explains the missing target. Draft, revoked target and foreign thread are ineligible. Existing selection remains available from settings.

**Non-goals.** No global switch, editable server binding, implicit commit or fabricated active indicator.

**Stop conditions.** Stop if both entry points cannot use the governed switch.

#### Allowed Files

- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Edit `frontend/src/features/settings/components/MyGuardianPanel.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/PersonaStudioPage.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts`
- Edit `frontend/src/features/settings/components/__tests__/MyGuardianPanel.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_037_select_committed_familiar.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/PersonaStudioPage.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx features/personaStudio/__tests__/persona-studio-effective-config-preview-boundary.test.tsx features/settings/components/__tests__/MyGuardianPanel.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Capture pending versus confirmed presentation, attempt identity, readback unchanged second thread and passing Settings regression checks. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/settings/components/MyGuardianPanel.tsx frontend/src/features/personaStudio/__tests__/PersonaStudioPage.test.tsx frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts frontend/src/features/settings/components/__tests__/MyGuardianPanel.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-09-T08: confirm and read back conversation activation"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_037_select_committed_familiar.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-09-T08 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-10 · Revision dashboard, provenance, diffs and restoration

### RF-10-T01

**Compare two owned revisions with the review engine**

`slug: compare_owned_revisions` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-09-T08"]`

#### Task Prompt

This change belongs in `guardian/routes/persona_profiles.py`

**Governing ADRs.** ADR-005, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/data-and-storage.md`, `docs/architecture/persona-studio-spec.md`, `guardian/routes/persona_profiles.py`, `guardian/cognition/system_profiles/store.py`, `guardian/cognition/system_profiles/familiar_diff.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Expose bounded historical comparison using the RF-07 comparator. Resolve both references inside the same account and profile. Return ordered per-component changes and approved Lens-setting changes with intelligible truncation and private-field treatment.

**Acceptance criteria.** Adding, deleting, restoring and editing files or tuning distinguishes each change. Reversing endpoints inverts the delta. A missing, foreign or mismatched endpoint returns no side-channel data. No persisted revision is changed.

**Non-goals.** No duplicated comparison engine, cross-profile comparison, restore or raw secret disclosure.

**Stop conditions.** Stop for uncertain row ownership or incomplete source.

#### Allowed Files

- Edit `guardian/routes/persona_profiles.py`
- Edit `guardian/cognition/system_profiles/familiar_diff.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Edit `tests/cognition/test_familiar_diff.py`
- Task artifact `docs/tasks/TASK_2026_12_21_038_compare_owned_revisions.md`

#### Checks to Run

```bash
python -m pytest -q guardian/tests/test_persona_profiles.py tests/cognition/test_familiar_diff.py tests/services/test_familiar_proposals.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show exact comparison identities, expected delta ordering, bounded rendering metadata and denials. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/routes/persona_profiles.py guardian/cognition/system_profiles/familiar_diff.py guardian/tests/test_persona_profiles.py tests/cognition/test_familiar_diff.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-10-T01: compare two owned revisions with the review engine"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_038_compare_owned_revisions.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-10-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-10-T02

**Render revision history and provenance in the editor**

`slug: inspect_familiar_history` · `task_lane: standard` · `area: frontend` · `risk: MED` · `dependencies: ["RF-10-T01"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/components/FamiliarHistory.tsx`

**Governing ADRs.** ADR-005, ADR-058, ADR-064, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/persona-studio-spec.md`, `guardian/routes/persona_profiles.py`, `guardian/cognition/system_profiles/store.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Mount a bounded, accessible history view within the established editor. Show revision, parent, restoration source, authored time, author, decision actor and authority type, source, rationale and active versus committed status. Treat missing historical provenance honestly.

**Acceptance criteria.** Pagination and focus work with long histories. One selected revision shows immutable detail. Late responses after account or profile switches cannot appear. Legacy unknowns are labelled. No sensitive receipt, active credential or inferred attribution appears.

**Non-goals.** No parallel history cache, typography change, edit of historical source or optimistic activation.

**Stop conditions.** Stop for unverifiable provenance.

#### Allowed Files

- Create `frontend/src/features/personaStudio/components/FamiliarHistory.tsx`
- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Create `frontend/src/features/personaStudio/__tests__/FamiliarHistory.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts`
- Task artifact `docs/tasks/TASK_2026_12_21_039_inspect_familiar_history.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarHistory.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts features/personaStudio/__tests__/PersonaStudioPage.render-safety.test.tsx features/personaStudio/__tests__/PersonaStudioTwoPaneLayout.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show loading, empty, error, legacy and paged views with expected attribution, role checks and selection isolation. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/components/FamiliarHistory.tsx frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/__tests__/FamiliarHistory.test.tsx frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-10-T02: render revision history and provenance in the editor"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_039_inspect_familiar_history.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-10-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-10-T03

**Show component and setting differences**

`slug: review_revision_diff` · `task_lane: standard` · `area: frontend` · `risk: MED` · `dependencies: ["RF-10-T02"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/components/FamiliarHistory.tsx`

**Governing ADRs.** ADR-005, ADR-058, ADR-064, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `frontend/src/features/personaStudio/components/FamiliarHistory.tsx`, `guardian/cognition/system_profiles/familiar_diff.py`, `guardian/routes/persona_profiles.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Let an author choose two revisions, navigate the server comparison and inspect escaped before and after content with a non-color change label. Expose omitted or truncated material and retain exact revision identifiers while paging.

**Acceptance criteria.** Add, delete, edit, rename-as-delete/add, unchanged, metadata-only and host-setting differences match RF-10-T01. Stale results are discarded. Inaccessible or truncated input cannot be mistaken for an empty diff.

**Non-goals.** No inferred merge, client canonical comparison, fetching remote references or decision.

**Stop conditions.** Stop if a display hides a consequential change.

#### Allowed Files

- Edit `frontend/src/features/personaStudio/components/FamiliarHistory.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Edit `frontend/src/features/personaStudio/__tests__/FamiliarHistory.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts`
- Task artifact `docs/tasks/TASK_2026_12_21_040_review_revision_diff.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarHistory.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts features/personaStudio/__tests__/PersonaStudioPage.render-safety.test.tsx features/personaStudio/__tests__/FamiliarExplorer.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Provide keyboard navigation, accessible labels, synthetic delta comparisons and injection checks. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/components/FamiliarHistory.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/__tests__/FamiliarHistory.test.tsx frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-10-T03: show component and setting differences"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_040_review_revision_diff.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-10-T03 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-10-T04

**Restore through a reviewed new revision**

`slug: review_familiar_restoration` · `task_lane: architecture_impact` · `area: frontend` · `risk: HIGH` · `dependencies: ["RF-10-T03"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/components/FamiliarHistory.tsx`

**Governing ADRs.** ADR-005, ADR-058, ADR-064, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `frontend/src/features/personaStudio/components/FamiliarHistory.tsx`, `frontend/src/features/personaStudio/components/FamiliarReview.tsx`, `guardian/services/familiar_proposals.py`, `guardian/services/familiar_commit.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Start restoration from immutable detail, show the current target, historical source, consequences and full diff, then use the same human decision and commit UI. Preserve a dirty draft until explicitly reconciled. Refresh lineage after confirmed readback.

**Acceptance criteria.** The user can cancel without effects. Approval appends one new head and retains both ancestry links and prior active pin. A stale head, missing source, expired decision or rejection cannot replace the draft or display success.

**Non-goals.** No destructive rewind, implicit activation or history edit.

**Stop conditions.** Stop if source, target or authorization is ambiguous.

#### Allowed Files

- Edit `frontend/src/features/personaStudio/components/FamiliarHistory.tsx`
- Edit `frontend/src/features/personaStudio/components/FamiliarReview.tsx`
- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Edit `frontend/src/features/personaStudio/__tests__/FamiliarHistory.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/FamiliarReview.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_041_review_familiar_restoration.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarHistory.test.tsx features/personaStudio/__tests__/FamiliarReview.test.tsx features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Include lineage before/after, cancelled and stale attempts, exact endpoint sequence and stable pin. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/components/FamiliarHistory.tsx frontend/src/features/personaStudio/components/FamiliarReview.tsx frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/__tests__/FamiliarHistory.test.tsx frontend/src/features/personaStudio/__tests__/FamiliarReview.test.tsx frontend/src/features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-10-T04: restore through a reviewed new revision"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_041_review_familiar_restoration.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-10-T04 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-11 · Guardian conversational authoring

### RF-11-T01

**Constrain Guardian output to a typed proposal**

`slug: compile_guardian_proposal` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-10-T04"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/familiar_authoring.py`

**Governing ADRs.** ADR-001, ADR-005, ADR-010, ADR-061, ADR-082, ADR-091, ADR-092, ADR-112. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/persona-studio-spec.md`, `docs/architecture/provider-tool-turn-boundary-contract.md`, `guardian/services/familiar_proposals.py`, `guardian/cognition/system_profiles/familiar_package.py`, `guardian/cognition/system_profiles/familiar_diff.py`.

**Required change.** Define the single authoring adapter for explicit create or revise intent, selected base, allowed scope, typed edits and rationale. Feed validated candidate output to the same proposal interface. Treat provider prose, package content and tool output as untrusted data.

**Acceptance criteria.** Valid create and revision examples preserve unrelated components and settings. Invalid paths, hidden capabilities, extra instructions, forged actor/approval, oversized output and repeated requests cannot produce a mutation. Ambiguous targets require clarification.

**Non-goals.** No provider selection, direct writes, autonomous loop, IDDB use or authority in generated text.

**Stop conditions.** Stop on a second authoring representation.

#### Allowed Files

- Create `guardian/cognition/system_profiles/familiar_authoring.py`
- Create `tests/cognition/test_familiar_authoring.py`
- Task artifact `docs/tasks/TASK_2026_12_21_042_compile_guardian_proposal.md`

#### Checks to Run

```bash
python -m pytest -q tests/cognition/test_familiar_authoring.py tests/cognition/test_familiar_package.py tests/cognition/test_familiar_diff.py tests/services/test_familiar_proposals.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Include input/output vectors, diagnostic dispositions and unchanged revision counts. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/familiar_authoring.py tests/cognition/test_familiar_authoring.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-11-T01: constrain Guardian output to a typed proposal"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_042_compile_guardian_proposal.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-11-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-11-T02

**Mediate a requested authoring turn in Guardian**

`slug: mediate_guardian_authoring` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-11-T01"]`

#### Task Prompt

This change belongs in `guardian/core/chat_completion_service.py`

**Governing ADRs.** ADR-001, ADR-005, ADR-058, ADR-082, ADR-087, ADR-091, ADR-092, ADR-093, ADR-094, ADR-112. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/chat-runtime-contract.md`, `docs/architecture/agent-tool-loop-contract.md`, `docs/architecture/provider-tool-turn-boundary-contract.md`, `guardian/core/chat_completion_service.py`, `guardian/cognition/system_profiles/familiar_authoring.py`, `guardian/services/familiar_proposals.py`.

**Required change.** Route an explicit editor authoring turn through Guardian’s existing authorized completion boundary. Supply only selected source and user instruction with request lineage and budget. Parse the result through the bounded adapter and return a proposal handle for review. Support a follow-up correction as a fresh proposal.

**Acceptance criteria.** An authorized synthetic request produces an inspectable proposal without append. Missing provider authority, timeout, cancellation, stale head, replay and incompatible output fail safely. No tool, connector or ambient personal context enters the turn. A correction invalidates any prior approval for its changed result.

**Non-goals.** No private provider client, ambient credentials, hidden conversation creation, generic chat changes or automatic approval.

**Stop conditions.** Stop if no ratified invocation path or cancellation boundary exists.

#### Allowed Files

- Edit `guardian/core/chat_completion_service.py`
- Edit `guardian/cognition/system_profiles/familiar_authoring.py`
- Edit `guardian/routes/persona_profiles.py`
- Edit `tests/cognition/test_familiar_authoring.py`
- Edit `tests/core/test_chat_completion_service.py`
- Edit `tests/core/test_chat_completion_service_tool_loop.py`
- Task artifact `docs/tasks/TASK_2026_12_21_043_mediate_guardian_authoring.md`

#### Checks to Run

```bash
python -m pytest -q tests/cognition/test_familiar_authoring.py tests/core/test_chat_completion_service.py tests/core/test_chat_completion_service_tool_loop.py tests/services/test_familiar_proposals.py guardian/tests/test_persona_profiles.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record redacted Guardian request lineage, actor and observed response type, bounded retry, exclusions and mutation counts. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/core/chat_completion_service.py guardian/cognition/system_profiles/familiar_authoring.py guardian/routes/persona_profiles.py tests/cognition/test_familiar_authoring.py tests/core/test_chat_completion_service.py tests/core/test_chat_completion_service_tool_loop.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-11-T02: mediate a requested authoring turn in Guardian"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_043_mediate_guardian_authoring.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-11-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-11-T03

**Offer explicit Guardian assistance inside Lens Editor**

`slug: assist_in_lens_editor` · `task_lane: architecture_impact` · `area: frontend` · `risk: HIGH` · `dependencies: ["RF-11-T02"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/components/FamiliarAuthoring.tsx`

**Governing ADRs.** ADR-005, ADR-058, ADR-064, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/design/native-presentation-sdk-contract.md`, `frontend/src/features/personaStudio/PersonaPreviewPanel.tsx`, `frontend/src/features/personaStudio/lib/personaStudioConfigurator.ts`, `guardian/cognition/system_profiles/familiar_authoring.py`, `frontend/src/features/personaStudio/components/FamiliarReview.tsx`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Add an explicitly labelled assisted interaction in the approved assistant frame. Show what source will be sent, support create, revise, follow-up, cancel and inspect. Hand the returned proposal to the existing review component. Keep Build and Test visibly local and independent.

**Acceptance criteria.** Only the assisted action can send the selected input. Changing the target cancels or invalidates a pending result. Local modes retain zero-provider behavior and truthful labels. Reject preserves the draft. Only reviewed approval and commit can change history.

**Non-goals.** No automatic send, implicit consent, replacement assistant shell or provider fallback.

**Stop conditions.** Stop if the ratified presentation contract or reference originals cannot be honored.

#### Allowed Files

- Create `frontend/src/features/personaStudio/components/FamiliarAuthoring.tsx`
- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Edit `frontend/src/features/personaStudio/components/FamiliarReview.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Create `frontend/src/features/personaStudio/__tests__/FamiliarAuthoring.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioConfigurator.test.ts`
- Edit `frontend/src/features/personaStudio/__tests__/FamiliarReview.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_044_assist_in_lens_editor.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarAuthoring.test.tsx features/personaStudio/__tests__/personaStudioConfigurator.test.ts features/personaStudio/__tests__/FamiliarReview.test.tsx features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx features/personaStudio/__tests__/PersonaStudioTwoPaneLayout.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Capture local and assisted request counts, both intent paths, cancellation and shared review evidence. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/components/FamiliarAuthoring.tsx frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/components/FamiliarReview.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/__tests__/FamiliarAuthoring.test.tsx frontend/src/features/personaStudio/__tests__/personaStudioConfigurator.test.ts frontend/src/features/personaStudio/__tests__/FamiliarReview.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-11-T03: offer explicit Guardian assistance inside Lens Editor"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_044_assist_in_lens_editor.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-11-T03 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-11-T04

**Permit only the proposal action from Chat**

`slug: propose_from_chat` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-11-T03"]`

#### Task Prompt

This change belongs in `guardian/core/chat_completion_service.py`

**Governing ADRs.** ADR-001, ADR-005, ADR-010, ADR-024, ADR-058, ADR-061, ADR-082, ADR-091, ADR-092, ADR-112. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/agent-tool-loop-contract.md`, `docs/architecture/provider-tool-turn-boundary-contract.md`, `docs/architecture/chat-runtime-contract.md`, `guardian/core/chat_completion_service.py`, `guardian/command_bus/invoke.py`, `guardian/command_bus/permission_profiles.py`, `guardian/tools/policy.py`, `guardian/cognition/system_profiles/familiar_authoring.py`.

**Required change.** Register only the ratified proposal action through existing Chat tool discovery and invocation. Bind an explicit user turn to account, thread, live attempt, target and operation. Use the same adapter for create and revise. Return a safe typed review reference with no bearer power.

**Acceptance criteria.** Both intents create one proposal under the initiating account. A prompt injection, unrelated turn, foreign thread, expired attempt, duplicate delivery or guessed ID cannot bypass policy. The model cannot advertise or invoke approval, commit, activation, IDDB, Git or delegation operations.

**Non-goals.** No generic write tool, text-as-approval, extra loop or new dispatch authority.

**Stop conditions.** Stop if the trusted turn cannot be reconstructed on retry or payload redaction fails.

#### Allowed Files

- Edit `guardian/core/chat_completion_service.py`
- Edit `guardian/routes/persona_profiles.py`
- Edit `guardian/tools/policy.py`
- Edit `guardian/command_bus/permission_profiles.py`
- Edit `guardian/command_bus/redaction_policy.py`
- Edit `tests/core/test_chat_completion_service_tool_loop.py`
- Edit `tests/core/test_chat_tool_exposure.py`
- Edit `tests/command_bus/test_invoke_permission_profile_enforcement.py`
- Task artifact `docs/tasks/TASK_2026_12_21_045_propose_from_chat.md`

#### Checks to Run

```bash
python -m pytest -q tests/core/test_chat_completion_service_tool_loop.py tests/core/test_chat_tool_exposure.py tests/command_bus/test_invoke_permission_profile_enforcement.py tests/cognition/test_familiar_authoring.py tests/routes/test_command_bus_phase1_invoke.py tests/services/test_familiar_proposals.py tests/command_bus/test_manifest.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Give the advertised operation list, command policy matrix, correlation IDs, negative cases and no-append proof. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/core/chat_completion_service.py guardian/routes/persona_profiles.py guardian/tools/policy.py guardian/command_bus/permission_profiles.py guardian/command_bus/redaction_policy.py tests/core/test_chat_completion_service_tool_loop.py tests/core/test_chat_tool_exposure.py tests/command_bus/test_invoke_permission_profile_enforcement.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-11-T04: permit only the proposal action from Chat"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_045_propose_from_chat.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-11-T04 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-11-T05

**Complete a reviewed Familiar change directly in Chat**

`slug: review_familiar_in_chat` · `task_lane: architecture_impact` · `area: frontend` · `risk: HIGH` · `dependencies: ["RF-11-T04"]`

#### Task Prompt

This change belongs in `frontend/src/features/chat/GuardianChat.tsx`

**Governing ADRs.** ADR-005, ADR-058, ADR-064, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/chat-runtime-contract.md`, `docs/architecture/agent-tool-loop-contract.md`, `frontend/src/features/chat/GuardianChat.tsx`, `frontend/src/features/chat/components/GuardianThreadApprovalRail.tsx`, `frontend/src/features/personaStudio/components/FamiliarReview.tsx`, `frontend/src/features/personaStudio/personaStudioApi.ts`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Mount the same review component for an authenticated proposal reference on the owning conversation. Allow inspection, correction, explicit decision and governed commit for create or revision without leaving Chat. Display canonical revision readback and a link to inspect it in Lens Editor.

**Acceptance criteria.** A user can finish both paths directly in Chat. Quoted text, stale or pasted references, wrong account, changed target or a reopened conversation cannot automatically approve or replay. Refusal leaves history intact. The editor sees the exact same result and unchanged active selection.

**Non-goals.** No chat-only write path, repurposed generic approval token, implicit switch or raw tool output rendering.

**Stop conditions.** Stop if the existing rail cannot distinguish the new review.

#### Allowed Files

- Edit `frontend/src/features/chat/GuardianChat.tsx`
- Edit `frontend/src/features/chat/ChatView.tsx`
- Edit `frontend/src/features/personaStudio/components/FamiliarReview.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Edit `frontend/src/features/chat/__tests__/GuardianChat.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/FamiliarReview.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_046_review_familiar_in_chat.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/chat/__tests__/GuardianChat.test.tsx features/personaStudio/__tests__/FamiliarReview.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts features/chat/__tests__/GuardianThreadApprovalRail.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Supply a two-surface request comparison, real action versus quoted text controls, focus checks and revision readback. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/chat/GuardianChat.tsx frontend/src/features/chat/ChatView.tsx frontend/src/features/personaStudio/components/FamiliarReview.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/chat/__tests__/GuardianChat.test.tsx frontend/src/features/personaStudio/__tests__/FamiliarReview.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-11-T05: complete a reviewed Familiar change directly in Chat"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_046_review_familiar_in_chat.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-11-T05 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-12 · Authorized IDDB personalization

### RF-12-T01

**Bind one personalization request to explicit consent**

`slug: authorize_identity_context` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-11-T05"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_personalization.py`

**Governing ADRs.** ADR-004, ADR-005, ADR-013, ADR-016, ADR-058, ADR-082, ADR-084, ADR-112, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/iddb_policy_v1.md`, `docs/guardian/iddb_policy_v1.md`, `docs/architecture/personal-facts-guardrails-contract.md`, `docs/architecture/unified-memory-store-contract.md`, `docs/architecture/router-decision-table.md`, `guardian/services/iddb_settings_service.py`, `guardian/services/memory_vault_read.py`.

**Required change.** Capture a separate, purpose-bound, short-lived human choice for this account, profile or creation target, Project ceiling, selected evidence categories, proposed use, recipient and request. Support withdrawal and recheck before use. Reuse ratified decision custody without changing general memory settings.

**Acceptance criteria.** Off by default. A matching explicit choice enables exactly its request. Deep mode, automatic memory consent, a generic session, Autopilot, an old decision, wrong recipient and user-authored instructions confer no access. Revocation, expiry and retry are deterministic and audited without raw data.

**Non-goals.** No personal read, long-lived blanket scope, generic IDDB toggle change or approval of output.

**Stop conditions.** Stop if purpose or revocation cannot be represented.

#### Allowed Files

- Create `guardian/services/familiar_personalization.py`
- Edit `guardian/routes/persona_profiles.py`
- Create `tests/services/test_familiar_personalization.py`
- Edit `tests/routes/test_iddb_settings_routes.py`
- Task artifact `docs/tasks/TASK_2026_12_21_047_authorize_identity_context.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_personalization.py tests/routes/test_iddb_settings_routes.py tests/services/test_iddb_settings_scoping.py tests/services/test_familiar_proposals.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Provide a purpose-by-actor consent table, withdrawal timing, replay checks and zero-read evidence. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_personalization.py guardian/routes/persona_profiles.py tests/services/test_familiar_personalization.py tests/routes/test_iddb_settings_routes.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-12-T01: bind one personalization request to explicit consent"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_047_authorize_identity_context.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-12-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-12-T02

**Read only permitted, reviewable identity evidence**

`slug: minimize_identity_retrieval` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-12-T01"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_personalization.py`

**Governing ADRs.** ADR-004, ADR-005, ADR-013, ADR-016, ADR-058, ADR-082, ADR-084, ADR-112, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/iddb_policy_v1.md`, `docs/guardian/iddb_policy_v1.md`, `docs/architecture/personal-facts-guardrails-contract.md`, `docs/architecture/unified-memory-store-contract.md`, `docs/architecture/router-decision-table.md`, `guardian/services/iddb_settings_service.py`, `guardian/services/memory_vault_read.py`.

**Required change.** Intersect current owner consent with live account, Project, persona, source, modeling and exclusion policy immediately before retrieval. Use the approved canonical bounded read and return only minimum reviewable facts with non-bearing provenance. Recheck on retry and before handoff.

**Acceptance criteria.** Allowed synthetic facts can inform the chosen purpose. Diary, excluded or deleted sources, unverified candidates, unrelated personas, restricted Projects, another account and denied categories yield no usable evidence. Revocation between selection and dispatch discards the result.

**Non-goals.** No new identity store, broad Recall, inferred sensitive traits, memory writes or treating a read projection as authority.

**Stop conditions.** Stop if exclusions or attribution cannot be proven.

#### Allowed Files

- Edit `guardian/services/familiar_personalization.py`
- Edit `tests/services/test_familiar_personalization.py`
- Edit `tests/services/test_memory_vault_read_projection.py`
- Task artifact `docs/tasks/TASK_2026_12_21_048_minimize_identity_retrieval.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_personalization.py tests/services/test_memory_vault_read_projection.py tests/core/test_prompts_personal_facts.py tests/services/test_iddb_settings_scoping.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Include synthetic allow/deny sentinels, effective scope, retrieval count and revocation trace. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_personalization.py tests/services/test_familiar_personalization.py tests/services/test_memory_vault_read_projection.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-12-T02: read only permitted, reviewable identity evidence"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_048_minimize_identity_retrieval.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-12-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-12-T03

**Keep personalized suggestions private through review**

`slug: personalize_familiar_proposal` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-12-T02"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_personalization.py`

**Governing ADRs.** ADR-004, ADR-005, ADR-013, ADR-016, ADR-058, ADR-082, ADR-084, ADR-112, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/personal-facts-guardrails-contract.md`, `docs/guardian/iddb_policy_v1.md`, `docs/architecture/account-export-restore-contract.md`, `guardian/services/familiar_personalization.py`, `guardian/cognition/system_profiles/familiar_authoring.py`, `guardian/services/familiar_proposals.py`, `guardian/cognition/system_profiles/familiar_portability.py`.

**Required change.** Feed only approved minimal context to the authorized proposal turn. Separate evidence and rationale from authored bytes. Mark affected changes for deliberate review and preserve privacy restrictions through copy, correction, restore and export. Require an explicitly reviewed portable rewrite or block sensitive output.

**Acceptance criteria.** A relevant suggestion shows a safe explanation without raw facts. Refusal or withdrawal prevents reuse. Approval of the proposal alone never authorizes sharing the source. Canaries are absent from portable files, diagnostics, tool payloads, denied provider handoffs and public provenance.

**Non-goals.** No unapproved recipient, silent export downgrade, generic consent escalation or independent persistence.

**Stop conditions.** Stop on unverifiable information flow or missing provenance.

#### Allowed Files

- Edit `guardian/services/familiar_personalization.py`
- Edit `guardian/cognition/system_profiles/familiar_authoring.py`
- Edit `guardian/services/familiar_proposals.py`
- Edit `guardian/cognition/system_profiles/familiar_portability.py`
- Edit `tests/services/test_familiar_personalization.py`
- Edit `tests/cognition/test_familiar_authoring.py`
- Edit `tests/cognition/test_familiar_portability.py`
- Task artifact `docs/tasks/TASK_2026_12_21_049_personalize_familiar_proposal.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_personalization.py tests/cognition/test_familiar_authoring.py tests/services/test_familiar_proposals.py tests/cognition/test_familiar_portability.py tests/services/test_account_export_persona_profiles.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Supply a synthetic evidence-to-suggestion trace, authorized recipient, private versus portable comparison and exclusion tests. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_personalization.py guardian/cognition/system_profiles/familiar_authoring.py guardian/services/familiar_proposals.py guardian/cognition/system_profiles/familiar_portability.py tests/services/test_familiar_personalization.py tests/cognition/test_familiar_authoring.py tests/cognition/test_familiar_portability.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-12-T03: keep personalized suggestions private through review"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_049_personalize_familiar_proposal.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-12-T03 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-12-T04

**Show informed choice and withdrawal on both surfaces**

`slug: control_personalization` · `task_lane: architecture_impact` · `area: frontend` · `risk: HIGH` · `dependencies: ["RF-12-T03"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/components/FamiliarPersonalization.tsx`

**Governing ADRs.** ADR-005, ADR-013, ADR-058, ADR-064, ADR-082, ADR-084, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/guardian/iddb_policy_v1.md`, `docs/architecture/personal-facts-guardrails-contract.md`, `frontend/src/features/personaStudio/components/FamiliarAuthoring.tsx`, `frontend/src/features/personaStudio/components/FamiliarReview.tsx`, `frontend/src/features/chat/GuardianChat.tsx`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Expose shared off-by-default scope, purpose, recipient and withdrawal controls in the two authoring entry points. Distinguish consent to read, review of proposed wording, commit and portable disclosure. Clear pending context on revocation, target change and sign-out.

**Acceptance criteria.** Each surface supports refusal, narrow opt-in and withdrawal without losing the ordinary authoring path. No pre-consent read, raw evidence in the draft, stale response after withdrawal or automatic approval. Portable restrictions and a safe rewrite path are visible.

**Non-goals.** No new settings product, browser identity cache or implied permission from selecting a Lens.

**Stop conditions.** Stop if the user cannot inspect or retract the actual scope.

#### Allowed Files

- Create `frontend/src/features/personaStudio/components/FamiliarPersonalization.tsx`
- Edit `frontend/src/features/personaStudio/components/FamiliarAuthoring.tsx`
- Edit `frontend/src/features/personaStudio/components/FamiliarReview.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Edit `frontend/src/features/chat/GuardianChat.tsx`
- Create `frontend/src/features/personaStudio/__tests__/FamiliarPersonalization.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/FamiliarAuthoring.test.tsx`
- Edit `frontend/src/features/chat/__tests__/GuardianChat.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_050_control_personalization.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarPersonalization.test.tsx features/personaStudio/__tests__/FamiliarAuthoring.test.tsx features/personaStudio/__tests__/FamiliarReview.test.tsx features/chat/__tests__/GuardianChat.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show keyboard actions, consent and request order, switch isolation and disabled export reasons. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/components/FamiliarPersonalization.tsx frontend/src/features/personaStudio/components/FamiliarAuthoring.tsx frontend/src/features/personaStudio/components/FamiliarReview.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/chat/GuardianChat.tsx frontend/src/features/personaStudio/__tests__/FamiliarPersonalization.test.tsx frontend/src/features/personaStudio/__tests__/FamiliarAuthoring.test.tsx frontend/src/features/chat/__tests__/GuardianChat.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-12-T04: show informed choice and withdrawal on both surfaces"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_050_control_personalization.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-12-T04 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-13 · Bounded Autopilot and revocation

### RF-13-T01

**Bind finite delegation evidence to existing authority**

`slug: persist_familiar_delegation` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-12-T04"]`

#### Task Prompt

This change belongs in `guardian/db/models.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-061, ADR-082, ADR-092, ADR-094. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/data-and-storage.md`, `docs/architecture/account-export-restore-contract.md`, `guardian/db/models.py`, `guardian/core/capability_grants.py`, `guardian/core/capability_issuance.py`, `docs/architecture/00-current-state.md`.

**Required change.** Add one approved Alembic transition for the narrow Familiar delegation constraints, revocation state and spend references linked to existing authority. Require a single owner and target, allowed component and operation set, bounded changes and uses, validity, policy version and attributable issuer. Preserve the existing grant source.

**Acceptance criteria.** PostgreSQL upgrade and recovery retain tier grants and decisions. Unbounded, orphaned, foreign or duplicate spending references fail constraints. A restored account cannot revive authority. Update only graph head and count in current state.

**Non-goals.** No second entitlement system, standing default, issuer, spender or grant backfill.

**Stop conditions.** Stop for a changed graph or unsupported authority link.

#### Allowed Files

- Edit `guardian/db/models.py`
- Create `guardian/db/migrations/versions/9d98ca36b748_bound_familiar_delegation.py`
- Create `tests/migration/test_familiar_delegation.py`
- Edit `docs/architecture/00-current-state.md`
- Task artifact `docs/tasks/TASK_2026_12_21_051_persist_familiar_delegation.md`

#### Checks to Run

```bash
python -m pytest -q tests/migration/test_familiar_delegation.py tests/migration/test_familiar_decisions.py tests/migration/test_familiar_revision_custody.py tests/architecture/test_published_migration_head_claim.py tests/identity/test_capability_grants_contract.py
make PYTHON=python3 docs
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record head and count, constraint tests, recovery and absence of account export authority. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/db/models.py guardian/db/migrations/versions/9d98ca36b748_bound_familiar_delegation.py tests/migration/test_familiar_delegation.py docs/architecture/00-current-state.md
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-13-T01: bind finite delegation evidence to existing authority"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_051_persist_familiar_delegation.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-13-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-13-T02

**Issue an explicit, limited Autopilot authorization**

`slug: issue_familiar_delegation` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-13-T01"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_autopilot.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-058, ADR-061, ADR-082, ADR-092, ADR-094. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/agent-tool-loop-contract.md`, `guardian/db/migrations/versions/9d98ca36b748_bound_familiar_delegation.py`, `guardian/core/capability_grants.py`, `guardian/core/capability_issuance.py`, `guardian/core/capability_policy.py`, `guardian/services/familiar_approval.py`, `guardian/routes/persona_profiles.py`.

**Required change.** Require an authenticated product owner decision after a readable scope preview. Validate the exact grant against existing policy and entitlement. Allow only bounded proposals to revise the named Familiar within selected components, budget, time and change limits. Return a non-bearing owner-scoped receipt.

**Acceptance criteria.** Owner can inspect grant scope, remaining uses and expiry. Cross-account, stale or overbroad requests fail. No agent, import, generic tier, operator credential or existing delegation can issue, renew, widen or chain a grant. Default stays off.

**Non-goals.** No spending, general capability mint, standing IDDB reads, restore, activation or Git authority.

**Stop conditions.** Stop if existing identity and capability checks cannot be composed.

#### Allowed Files

- Create `guardian/services/familiar_autopilot.py`
- Edit `guardian/routes/persona_profiles.py`
- Create `tests/services/test_familiar_autopilot.py`
- Edit `guardian/tests/test_persona_profiles.py`
- Task artifact `docs/tasks/TASK_2026_12_21_052_issue_familiar_delegation.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_autopilot.py guardian/tests/test_persona_profiles.py tests/identity/test_capability_grants_contract.py tests/identity/test_capability_issuance_contract.py tests/identity/test_capability_policy_contract.py tests/command_bus/test_invoke_permission_profile_enforcement.py tests/contracts/test_capability_tokens.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show explicit issuance, rejected scopes, issuer attribution and redacted grant data. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_autopilot.py guardian/routes/persona_profiles.py tests/services/test_familiar_autopilot.py guardian/tests/test_persona_profiles.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-13-T02: issue an explicit, limited Autopilot authorization"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_052_issue_familiar_delegation.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-13-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-13-T03

**Revoke or expire delegation before further use**

`slug: revoke_familiar_delegation` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-13-T02"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_autopilot.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-061, ADR-082, ADR-092, ADR-094. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/data-and-storage.md`, `guardian/services/familiar_autopilot.py`, `guardian/core/capability_grants.py`, `guardian/services/familiar_approval.py`, `guardian/routes/persona_profiles.py`.

**Required change.** Implement owner-scoped inspection and irreversible revocation for the chosen grant with live expiry checks. Preserve denial and usage history. Ensure pending references, retries and old caches consult canonical status again.

**Acceptance criteria.** Revoking twice is safe. Expiry and revocation survive restart, block future use and cannot erase prior revisions. Foreign revoke and attempts to extend a grant fail. A replacement requires a fresh owner decision.

**Non-goals.** No revocation of unrelated tier rights, background scheduler, retroactive history edit or implicit renewal.

**Stop conditions.** Stop on stale positive caches or indistinguishable actors.

#### Allowed Files

- Edit `guardian/services/familiar_autopilot.py`
- Edit `guardian/routes/persona_profiles.py`
- Edit `tests/services/test_familiar_autopilot.py`
- Edit `tests/migration/test_familiar_delegation.py`
- Task artifact `docs/tasks/TASK_2026_12_21_053_revoke_familiar_delegation.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_autopilot.py tests/migration/test_familiar_delegation.py tests/identity/test_capability_grants_contract.py tests/command_bus/test_invoke_permission_profile_enforcement.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Attach a time-bound status timeline, restart readback and cross-account controls. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_autopilot.py guardian/routes/persona_profiles.py tests/services/test_familiar_autopilot.py tests/migration/test_familiar_delegation.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-13-T03: revoke or expire delegation before further use"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_053_revoke_familiar_delegation.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-13-T03 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-13-T04

**Consume scoped authority in the existing commit transaction**

`slug: spend_familiar_delegation` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-13-T03"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_autopilot.py`

**Governing ADRs.** ADR-005, ADR-010, ADR-061, ADR-082, ADR-092, ADR-094. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/data-and-storage.md`, `docs/architecture/agent-tool-loop-contract.md`, `guardian/services/familiar_commit.py`, `guardian/services/familiar_approval.py`, `guardian/services/familiar_autopilot.py`, `guardian/services/familiar_proposals.py`.

**Required change.** For an eligible pending Guardian revision only, recheck live owner, policy, exact base and diff under the revocation lock. Atomically charge a single permitted use with the same RF-07 append. Label the real author, delegating human, grant, rationale and budget. Leave out-of-scope changes for explicit review.

**Acceptance criteria.** One allowed edit appends once. Exhaustion, expiry, revocation before commit, mixed edits, sensitive content, authority changes, changed policy or target and concurrent spends fail safely. Retry, rollback and crash do not double-charge. No grant can modify its own bounds.

**Non-goals.** No autonomous loop, bypass of the proposal service, self-authorization, new operation class or activation.

**Stop conditions.** Stop on any non-atomic grant and revision outcome.

#### Allowed Files

- Edit `guardian/services/familiar_autopilot.py`
- Edit `guardian/services/familiar_approval.py`
- Edit `guardian/services/familiar_commit.py`
- Edit `guardian/services/familiar_proposals.py`
- Edit `tests/services/test_familiar_autopilot.py`
- Edit `tests/services/test_familiar_commit.py`
- Edit `tests/migration/test_familiar_delegation.py`
- Task artifact `docs/tasks/TASK_2026_12_21_054_spend_familiar_delegation.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_autopilot.py tests/services/test_familiar_commit.py tests/services/test_familiar_approval.py tests/services/test_familiar_proposals.py tests/migration/test_familiar_delegation.py tests/identity/test_capability_policy_contract.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Give race ordering, commit-to-spend reconciliation, fail-closed vectors and unchanged pin and grant scope. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_autopilot.py guardian/services/familiar_approval.py guardian/services/familiar_commit.py guardian/services/familiar_proposals.py tests/services/test_familiar_autopilot.py tests/services/test_familiar_commit.py tests/migration/test_familiar_delegation.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-13-T04: consume scoped authority in the existing commit transaction"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_054_spend_familiar_delegation.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-13-T04 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-13-T05

**Make standing authority inspectable and revocable**

`slug: control_familiar_autopilot` · `task_lane: architecture_impact` · `area: frontend` · `risk: HIGH` · `dependencies: ["RF-13-T04"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/components/FamiliarDelegation.tsx`

**Governing ADRs.** ADR-005, ADR-058, ADR-061, ADR-064, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `guardian/services/familiar_autopilot.py`, `guardian/routes/persona_profiles.py`, `frontend/src/features/personaStudio/components/FamiliarHistory.tsx`, `frontend/src/features/personaStudio/personaStudioApi.ts`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Show the owner the exact bounded changes, excluded actions, expiry and uses before opt-in. Provide status refresh, revocation, denial reasons and history attribution. Treat a pending or uncertain revocation as unsafe. Keep settings distinct from package content.

**Acceptance criteria.** Off is the initial state. No broad defaults or prechecked grant. Owner can verify a delegated revision and revoke without losing drafts. Expiry, failed requests, multi-tab staleness and account switch do not render false active authority.

**Non-goals.** No client-side grant source, silent renewal, embedded bearer or global automation switch.

**Stop conditions.** Stop for mismatch between displayed and enforced scope.

#### Allowed Files

- Create `frontend/src/features/personaStudio/components/FamiliarDelegation.tsx`
- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Edit `frontend/src/features/personaStudio/components/FamiliarHistory.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Create `frontend/src/features/personaStudio/__tests__/FamiliarDelegation.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/FamiliarHistory.test.tsx`
- Task artifact `docs/tasks/TASK_2026_12_21_055_control_familiar_autopilot.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarDelegation.test.tsx features/personaStudio/__tests__/FamiliarHistory.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record accessible confirmation, server-versus-view scope, history and revoke readback. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/components/FamiliarDelegation.tsx frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/components/FamiliarHistory.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/__tests__/FamiliarDelegation.test.tsx frontend/src/features/personaStudio/__tests__/FamiliarHistory.test.tsx
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-13-T05: make standing authority inspectable and revocable"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_055_control_familiar_autopilot.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-13-T05 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-14 · Deterministic serialization and optional local Git

### RF-14-T01

**Make portable trees deterministic and Git-compatible**

`slug: serialize_familiar_tree` · `task_lane: architecture_impact` · `area: backend` · `risk: MED` · `dependencies: ["RF-13-T05"]`

#### Task Prompt

This change belongs in `guardian/cognition/system_profiles/familiar_portability.py`

**Governing ADRs.** ADR-005, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/persona-studio-spec.md`, `docs/architecture/account-export-restore-contract.md`, `guardian/cognition/system_profiles/familiar_portability.py`, `guardian/cognition/system_profiles/familiar_package.py`.

**Required change.** Reuse the portable export allowlist to emit a stable relative path, mode and byte map. Fix ordering, generated metadata representation and permitted wrapper timestamps. Preserve original supported files, including their line endings. Derive the tree identity independently of absolute host paths.

**Acceptance criteria.** Repeat under different locales, time zones, working directories and input order. Equal source yields identical files and tree identity. A one-component edit changes the expected paths only. Independent validation works offline without Git installed.

**Non-goals.** No new serialization format, repository write, normalization of untouched authored text or host metadata.

**Stop conditions.** Stop on nondeterminism, lossy conversion or an accidental secret.

#### Allowed Files

- Edit `guardian/cognition/system_profiles/familiar_portability.py`
- Edit `tests/cognition/test_familiar_portability.py`
- Task artifact `docs/tasks/TASK_2026_12_21_056_serialize_familiar_tree.md`

#### Checks to Run

```bash
python -m pytest -q tests/cognition/test_familiar_portability.py tests/cognition/test_familiar_package.py tests/cognition/test_familiar_archive.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show comparison hashes, normalized generated metadata, original byte equality and offline readback. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/cognition/system_profiles/familiar_portability.py tests/cognition/test_familiar_portability.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-14-T01: make portable trees deterministic and Git-compatible"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_056_serialize_familiar_tree.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-14-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-14-T02

**Check local destination and a single requested operation**

`slug: authorize_local_familiar_sync` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-14-T01"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_git.py`

**Governing ADRs.** ADR-005, ADR-065, ADR-081, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/repository-onboarding-authority-contract.md`, `guardian/core/repository_authority.py`, `guardian/core/repository_containment.py`, `guardian/services/familiar_approval.py`.

**Required change.** Resolve the existing account-owned Project RepositoryBinding and exact working tree. Require opt-in and ratified per-operation authority for the fixed package subtree, action, source digest, expected Git base and revision. Validate canonical containment again at use, including absent leaves and ancestor swaps.

**Acceptance criteria.** An owned clean disposable target passes the authorized operation only. A sibling worktree, unbound Project, stale or changed root, link, traversal, sensitive path, conflicting tracked or untracked content and implicit write authority fail. The check itself has no filesystem effect.

**Non-goals.** No repository discovery, creation, shell execution, wider read permission or general write capability.

**Stop conditions.** Stop without approved write-containment semantics.

#### Allowed Files

- Create `guardian/services/familiar_git.py`
- Create `tests/services/test_familiar_git.py`
- Task artifact `docs/tasks/TASK_2026_12_21_057_authorize_local_familiar_sync.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_git.py tests/core/test_repository_authority.py tests/cognition/test_familiar_portability.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record sanitized binding identity, expected base, deny matrix and no-effect assertions. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_git.py tests/services/test_familiar_git.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-14-T02: check local destination and a single requested operation"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_057_authorize_local_familiar_sync.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-14-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-14-T03

**Synchronize an approved revision to a local Git tree**

`slug: publish_local_familiar_tree` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-14-T02"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_git.py`

**Governing ADRs.** ADR-005, ADR-065, ADR-081, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/repository-onboarding-authority-contract.md`, `guardian/core/repository_authority.py`, `guardian/core/repository_containment.py`, `guardian/cognition/system_profiles/familiar_portability.py`, `guardian/services/familiar_git.py`.

**Required change.** Export only the confirmed clean package subtree at the reviewed local base. Stage the exact file set in isolation, prevent hooks, filters, helpers and ambient Git configuration from executing, and apply the ratified local commit with checked ref movement. Verify readback and recover partial filesystem effects safely.

**Acceptance criteria.** One authorized sync records a local commit for only the selected paths. Repeat is a no-op. A concurrent edit, dirty index, changed ref, path swap, failed write or lost reply never clobbers unrelated files, claims false success or changes runtime state. No network request occurs.

**Non-goals.** No blanket staging, credential use, force update, repository cleanup, destructive deletion or push.

**Stop conditions.** Stop if unrelated work, secure writes or recovery cannot be protected.

#### Allowed Files

- Edit `guardian/services/familiar_git.py`
- Edit `guardian/routes/persona_profiles.py`
- Edit `tests/services/test_familiar_git.py`
- Task artifact `docs/tasks/TASK_2026_12_21_058_publish_local_familiar_tree.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_git.py tests/cognition/test_familiar_portability.py tests/core/test_repository_authority.py tests/command_bus/test_invoke_permission_profile_enforcement.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Attach synthetic tree and index comparisons, local object IDs, rollback and offline operation evidence. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_git.py guardian/routes/persona_profiles.py tests/services/test_familiar_git.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-14-T03: synchronize an approved revision to a local Git tree"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_058_publish_local_familiar_tree.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-14-T03 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-14-T04

**Bring local Git changes back as an untrusted proposal**

`slug: inspect_local_familiar_tree` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-14-T03"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_git.py`

**Governing ADRs.** ADR-005, ADR-065, ADR-081, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/repository-onboarding-authority-contract.md`, `guardian/services/familiar_git.py`, `guardian/core/repository_containment.py`, `guardian/cognition/system_profiles/familiar_archive.py`, `guardian/services/familiar_proposals.py`.

**Required change.** Read only the approved package tree at a pinned local object. Reuse path bounds, validation and the common proposal path. Compare local and current committed identities and present divergences for explicit reconciliation. Recheck both bases before any subsequent decision.

**Acceptance criteria.** An external edit creates a reviewable diff with source attribution. No-op, malformed content, symlink, filter, submodule, moving base or competing native change cannot silently import, overwrite history or move the active pin.

**Non-goals.** No automatic merge, checkout over user work, direct append, binding import or model execution.

**Stop conditions.** Stop for unknown path or ambiguous authority.

#### Allowed Files

- Edit `guardian/services/familiar_git.py`
- Edit `guardian/routes/persona_profiles.py`
- Edit `tests/services/test_familiar_git.py`
- Edit `tests/services/test_familiar_proposals.py`
- Task artifact `docs/tasks/TASK_2026_12_21_059_inspect_local_familiar_tree.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_git.py tests/cognition/test_familiar_archive.py tests/services/test_familiar_proposals.py tests/services/test_familiar_commit.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Provide pinned read, divergent heads, review receipt and rejection with intact state. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_git.py guardian/routes/persona_profiles.py tests/services/test_familiar_git.py tests/services/test_familiar_proposals.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-14-T04: bring local Git changes back as an untrusted proposal"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_059_inspect_local_familiar_tree.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-14-T04 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-14-T05

**Expose optional local Git controls and conflicts**

`slug: control_local_familiar_sync` · `task_lane: architecture_impact` · `area: frontend` · `risk: HIGH` · `dependencies: ["RF-14-T04"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/components/FamiliarSync.tsx`

**Governing ADRs.** ADR-005, ADR-064, ADR-065, ADR-081, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/repository-onboarding-authority-contract.md`, `guardian/services/familiar_git.py`, `frontend/src/features/personaStudio/components/FamiliarReview.tsx`, `frontend/src/features/personaStudio/personaStudioApi.ts`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Offer opt-in local sync for an eligible Project. Show destination, operation, exact revision, path changes and conflicts before confirmation. Reuse review for incoming proposals. Explain no-Git and disconnected states without blocking local work.

**Acceptance criteria.** Offline authoring, restore and download remain available. A declined write, dirty tree, disabled binding or stale result cannot display success. Opt-out stops further operations without removing local files or native history.

**Non-goals.** No implicit initialization, polling service, token entry, remote contact or conflict auto-resolution.

**Stop conditions.** Stop for unverified destination or misleading state.

#### Allowed Files

- Create `frontend/src/features/personaStudio/components/FamiliarSync.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Edit `frontend/src/features/personaStudio/PersonaStudioPage.tsx`
- Create `frontend/src/features/personaStudio/__tests__/FamiliarSync.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts`
- Task artifact `docs/tasks/TASK_2026_12_21_060_control_local_familiar_sync.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarSync.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts features/personaStudio/__tests__/FamiliarReview.test.tsx features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Capture opt-in and off states, scope display, failure recovery and offline actions. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/components/FamiliarSync.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/__tests__/FamiliarSync.test.tsx frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-14-T05: expose optional local Git controls and conflicts"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_060_control_local_familiar_sync.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-14-T05 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-15 · Optional authorized external Git

### RF-15-T01

**Resolve purpose-bound remote authority**

`slug: authorize_remote_familiar_sync` · `task_lane: architecture_impact` · `area: security` · `risk: HIGH` · `dependencies: ["RF-14-T05"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_remote.py`

**Governing ADRs.** ADR-005, ADR-024, ADR-058, ADR-065, ADR-071, ADR-075, ADR-081, ADR-082, ADR-092, ADR-094, ADR-112. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/repository-onboarding-authority-contract.md`, `docs/architecture/connections-control-plane.md`, `guardian/core/repository_authority.py`, `guardian/connections/github/service.py`, `guardian/connections/github/credentials.py`, `guardian/services/familiar_git.py`, `guardian/core/secret_broker.py`, `guardian/agents/execution_credentials.py`.

**Required change.** Gate access on the separately ratified and explicitly authorized remote transport and existing server custodian. Resolve a non-bearing reference for one account, destination, repository, ref, path, direction and attempt. Verify host, operation, expiry, revocation and current policy immediately before use.

**Acceptance criteria.** An explicitly authorized synthetic scope succeeds only for its target. Knowledge reads, a local binding, operator session, ambient Git helper, user URL, delegated revision or unrelated credential cannot authorize a push. Revocation and principal mismatch fail before transport. Diagnostics contain no secret.

**Non-goals.** No live connection setup, widening of the read adapter, custom credential store or automatic fallback.

**Stop conditions.** Stop for missing repository permission, credential custody or new connector seam. Escalate before any live access.

#### Allowed Files

- Create `guardian/services/familiar_remote.py`
- Create `tests/services/test_familiar_remote.py`
- Task artifact `docs/tasks/TASK_2026_12_21_061_authorize_remote_familiar_sync.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_remote.py tests/connections/test_github_connection.py tests/connections/test_github_read_adapter.py tests/services/test_familiar_git.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Attach credential-free purpose and destination decisions, denied calls, redaction scan and operator authorization reference. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_remote.py tests/services/test_familiar_remote.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-15-T01: resolve purpose-bound remote authority"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_061_authorize_remote_familiar_sync.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-15-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-15-T02

**Fetch a bounded remote snapshot for review**

`slug: inspect_remote_familiar_change` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-15-T01"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_remote.py`

**Governing ADRs.** ADR-005, ADR-065, ADR-071, ADR-075, ADR-081, ADR-082, ADR-092, ADR-094, ADR-112. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/connections-control-plane.md`, `docs/architecture/repository-onboarding-authority-contract.md`, `guardian/services/familiar_remote.py`, `guardian/services/familiar_git.py`, `guardian/cognition/system_profiles/familiar_archive.py`, `guardian/services/familiar_proposals.py`.

**Required change.** Fetch only the explicitly approved remote ref and package subtree at a verified object identity. Limit bytes, redirects, depth and time. Pass the result through the existing untrusted read and proposal path. Surface local, remote and native divergence separately.

**Acceptance criteria.** A permitted remote fixture yields a review against a known base. Invalid paths, ref changes, redirect to another origin, revoked scope, timeout, malformed content and size overflow leave the local checkout, native history and selection unchanged.

**Non-goals.** No checkout, merge, hidden fetch, unauthenticated fallback, credential forwarding or push.

**Stop conditions.** Stop for unpinned response or unavailable external authorization.

#### Allowed Files

- Edit `guardian/services/familiar_remote.py`
- Edit `guardian/routes/persona_profiles.py`
- Edit `tests/services/test_familiar_remote.py`
- Task artifact `docs/tasks/TASK_2026_12_21_062_inspect_remote_familiar_change.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_remote.py tests/services/test_familiar_git.py tests/cognition/test_familiar_archive.py tests/services/test_familiar_proposals.py tests/connections/test_github_read_adapter.py tests/command_bus/test_invoke_permission_profile_enforcement.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Include redacted transport scope, object identity, request bounds, proposed changes and denial outcomes. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_remote.py guardian/routes/persona_profiles.py tests/services/test_familiar_remote.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-15-T02: fetch a bounded remote snapshot for review"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_062_inspect_remote_familiar_change.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-15-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-15-T03

**Publish one reviewed portable change with a base check**

`slug: publish_remote_familiar_change` · `task_lane: architecture_impact` · `area: backend` · `risk: HIGH` · `dependencies: ["RF-15-T02"]`

#### Task Prompt

This change belongs in `guardian/services/familiar_remote.py`

**Governing ADRs.** ADR-005, ADR-065, ADR-071, ADR-075, ADR-081, ADR-082, ADR-092, ADR-094, ADR-112. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/connections-control-plane.md`, `docs/architecture/repository-onboarding-authority-contract.md`, `guardian/services/familiar_remote.py`, `guardian/cognition/system_profiles/familiar_portability.py`, `guardian/services/familiar_git.py`, `guardian/services/familiar_approval.py`.

**Required change.** Require explicit outbound confirmation for a reviewed public-safe tree, target and exact prior remote ref. Revalidate the scope, secret exclusions and transmitted object closure. Send only the approved delta using the ratified conditional update. Verify the new remote tree or reconcile a lost reply before retry.

**Acceptance criteria.** Authorized publish reads back the intended tree. Concurrent movement, rejected or expired permission, uncertain response, timeout and retry do not force-push, duplicate, disclose other Git history or advance native authority. Incoming divergence returns to review.

**Non-goals.** No background retry, arbitrary ref update, whole-repository push, private ancestry, automatic grant or real remote without approval.

**Stop conditions.** Stop on any exposure risk or unverifiable outcome.

#### Allowed Files

- Edit `guardian/services/familiar_remote.py`
- Edit `guardian/routes/persona_profiles.py`
- Edit `tests/services/test_familiar_remote.py`
- Task artifact `docs/tasks/TASK_2026_12_21_063_publish_remote_familiar_change.md`

#### Checks to Run

```bash
python -m pytest -q tests/services/test_familiar_remote.py tests/services/test_familiar_git.py tests/cognition/test_familiar_portability.py tests/services/test_familiar_personalization.py tests/command_bus/test_invoke_permission_profile_enforcement.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Show expected and observed remote objects, transmitted-path and canary checks, race refusal and idempotent recovery. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- guardian/services/familiar_remote.py guardian/routes/persona_profiles.py tests/services/test_familiar_remote.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-15-T03: publish one reviewed portable change with a base check"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_063_publish_remote_familiar_change.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-15-T03 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-15-T04

**Make remote direction and consequences explicit**

`slug: control_remote_familiar_sync` · `task_lane: architecture_impact` · `area: frontend` · `risk: HIGH` · `dependencies: ["RF-15-T03"]`

#### Task Prompt

This change belongs in `frontend/src/features/personaStudio/components/FamiliarSync.tsx`

**Governing ADRs.** ADR-005, ADR-064, ADR-065, ADR-071, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/connections-control-plane.md`, `frontend/src/features/personaStudio/components/FamiliarSync.tsx`, `frontend/src/features/personaStudio/personaStudioApi.ts`, `guardian/services/familiar_remote.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Extend optional Git controls with the authorized remote identity, named ref and direction. Distinguish preview, fetch for review, explicit publish, verified completion, uncertain outcome, conflict, revoked and disconnected states. Offer safe retry after reconciliation and disablement.

**Acceptance criteria.** No traffic on initial load or while disabled. An account or destination change clears pending authority. Offline and rejected actions preserve drafts and the native head. Users cannot confuse local commit, remote publication, saved revision or activation.

**Non-goals.** No token collection, implicit link, automatic upload, forced resolution or Git-dependent authoring.

**Stop conditions.** Stop if the destination or approval cannot be shown accurately.

#### Allowed Files

- Edit `frontend/src/features/personaStudio/components/FamiliarSync.tsx`
- Edit `frontend/src/features/personaStudio/personaStudioApi.ts`
- Edit `frontend/src/features/personaStudio/__tests__/FamiliarSync.test.tsx`
- Edit `frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts`
- Task artifact `docs/tasks/TASK_2026_12_21_064_control_remote_familiar_sync.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarSync.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts features/personaStudio/__tests__/FamiliarReview.test.tsx features/personaStudio/__tests__/PersonaStudioPage.persistence.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record direction-specific confirmations, stale-response guards, verified readback and offline behavior. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/features/personaStudio/components/FamiliarSync.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/__tests__/FamiliarSync.test.tsx frontend/src/features/personaStudio/__tests__/personaStudioApi.test.ts
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-15-T04: make remote direction and consequences explicit"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_064_control_remote_familiar_sync.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-15-T04 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-16 · Integrated qualification

### RF-16-T01

**Qualify import, hostile inputs and portable round trips**

`slug: qualify_portability` · `task_lane: proof_runbook` · `area: testing` · `risk: HIGH` · `dependencies: ["RF-15-T04"]`

#### Task Prompt

This change belongs in `tests/integration/test_familiar_portability.py`

**Governing ADRs.** ADR-005, ADR-069, ADR-082, ADR-086. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/persona-studio-spec.md`, `docs/architecture/account-export-restore-contract.md`, `guardian/cognition/system_profiles/familiar_archive.py`, `guardian/cognition/system_profiles/familiar_portability.py`, `guardian/cognition/system_profiles/familiar_package.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Exercise the mounted intake and export with the pinned protocol, a synthetic independent reader, accepted optional files, Unicode, unknown permitted fields, absence of recommended metadata and every ratified size boundary. Include malicious and misleading inputs.

**Acceptance criteria.** Each supported file survives two export/import cycles byte-for-byte, with stable tree identity. Rejected content never mutates a draft, history or pin or causes an external fetch. Independent offline extraction needs no Codexify account. Privacy and credential canaries stay absent.

**Non-goals.** No production pack edits or reliance on the same decoder as the sole oracle.

**Stop conditions.** Stop on a skipped vector, loss, leakage, parser disagreement or unexplained normalization.

#### Allowed Files

- Create `tests/integration/test_familiar_portability.py`
- Task artifact `docs/tasks/TASK_2026_12_21_065_qualify_portability.md`

#### Checks to Run

```bash
python -m pytest -q tests/integration/test_familiar_portability.py tests/cognition/test_familiar_archive.py tests/cognition/test_familiar_package.py tests/cognition/test_familiar_portability.py guardian/tests/test_persona_profiles.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Index the corpus, rejection reasons, independent file lists, input and output digests, zero-effect checks and bounds. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- tests/integration/test_familiar_portability.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-16-T01: qualify import, hostile inputs and portable round trips"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_065_qualify_portability.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-16-T01 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-16-T02

**Prove compatibility, immutable lineage and recovery**

`slug: qualify_familiar_recovery` · `task_lane: proof_runbook` · `area: testing` · `risk: HIGH` · `dependencies: ["RF-16-T01"]`

#### Task Prompt

This change belongs in `tests/integration/test_familiar_recovery.py`

**Governing ADRs.** ADR-005, ADR-069, ADR-082, ADR-086. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/data-and-storage.md`, `docs/architecture/account-export-restore-contract.md`, `guardian/cognition/system_profiles/store.py`, `guardian/services/account_restore.py`, `guardian/cognition/system_profiles/resolver.py`.

**Originals.** [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** On real disposable PostgreSQL, upgrade a populated legacy fixture, edit with conflicting clients, restore an older revision by append, export the account, fault the restore and retry into a clean instance. Restart the service and reconnect to the persisted database.

**Acceptance criteria.** Legacy values, stable owner and exact older pin survive. One competing append wins. Direct rewrite and foreign restore fail. Preflight and mid-write failure are atomic. Parent, source, rationale and authorization evidence survive restart with no grant resurrection.

**Non-goals.** No in-memory substitute, production snapshot or schema repair.

**Stop conditions.** Stop on incomplete recovery or any unsupported field loss.

#### Allowed Files

- Create `tests/integration/test_familiar_recovery.py`
- Task artifact `docs/tasks/TASK_2026_12_21_066_qualify_familiar_recovery.md`

#### Checks to Run

```bash
python -m pytest -q tests/integration/test_familiar_recovery.py tests/migration/test_familiar_revision_custody.py tests/migration/test_persona_profile_manifest_binding_migration.py tests/migration/test_inherited_lens_model_projection.py tests/migration/test_persona_subject_identity_migration.py tests/migration/test_thread_persona_profile_revision_migration.py tests/services/test_account_export_persona_profiles.py tests/routes/test_account_restore.py guardian/tests/test_persona_profile_runtime.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Give graph, row counts, revision and pin hashes, conflict timing, process restart evidence and archive round trip. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- tests/integration/test_familiar_recovery.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-16-T02: prove compatibility, immutable lineage and recovery"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_066_qualify_familiar_recovery.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-16-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-16-T03

**Prove decision, privacy and revocation boundaries**

`slug: qualify_familiar_authority` · `task_lane: proof_runbook` · `area: testing` · `risk: HIGH` · `dependencies: ["RF-16-T02"]`

#### Task Prompt

This change belongs in `tests/integration/test_familiar_authority.py`

**Governing ADRs.** ADR-005, ADR-013, ADR-061, ADR-082, ADR-084, ADR-092, ADR-105, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/guardian/iddb_policy_v1.md`, `docs/architecture/personal-facts-guardrails-contract.md`, `docs/architecture/agent-tool-loop-contract.md`, `guardian/services/familiar_approval.py`, `guardian/services/familiar_commit.py`, `guardian/services/familiar_personalization.py`, `guardian/services/familiar_autopilot.py`.

**Required change.** Challenge the mounted mutation path with two accounts, different Projects, a model and a product owner. Race decision, base, expiry, consent withdrawal, grant revocation and concurrent use. Inspect actual persistence, diagnostics, queues and portable outputs for synthetic sensitive markers.

**Acceptance criteria.** Only the exact authorized manual change and bounded delegated edit append. Scope escalation, confused principal, replay, stale or withdrawn consent and revoked or exhausted grants fail without spend. No unapproved IDDB read, private transfer or credential leakage occurs.

**Non-goals.** No effective authority inferred from a successful request.

**Stop conditions.** Stop on missing denial evidence, opaque spending order or leakage.

#### Allowed Files

- Create `tests/integration/test_familiar_authority.py`
- Task artifact `docs/tasks/TASK_2026_12_21_067_qualify_familiar_authority.md`

#### Checks to Run

```bash
python -m pytest -q tests/integration/test_familiar_authority.py tests/services/test_familiar_proposals.py tests/services/test_familiar_approval.py tests/services/test_familiar_commit.py tests/services/test_familiar_personalization.py tests/services/test_familiar_autopilot.py tests/migration/test_familiar_decisions.py tests/migration/test_familiar_delegation.py tests/command_bus/test_invoke_permission_profile_enforcement.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Attach a decision matrix with before/after rows, trace correlations, read counts, canary scan and revoke-versus-spend ordering. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- tests/integration/test_familiar_authority.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-16-T03: prove decision, privacy and revocation boundaries"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_067_qualify_familiar_authority.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-16-T03 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-16-T04

**Trace accepted Chat work to a persisted response**

`slug: qualify_familiar_runtime` · `task_lane: proof_runbook` · `area: testing` · `risk: HIGH` · `dependencies: ["RF-16-T03"]`

#### Task Prompt

This change belongs in `tests/integration/test_familiar_chat.py`

**Governing ADRs.** ADR-001, ADR-003, ADR-005, ADR-082, ADR-087, ADR-091, ADR-093, ADR-112, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/chat-runtime-contract.md`, `docs/architecture/chat-runtime-state-contract.md`, `docs/architecture/agent-tool-loop-contract.md`, `guardian/tasks/types.py`, `guardian/workers/chat_worker.py`, `guardian/core/chat_persona_attribution.py`, `guardian/cognition/system_profiles/familiar_authoring.py`.

**Required change.** Use the mounted authenticated API, durable queue, worker and permitted test inference path. Create then revise through real Chat actions, reject one proposal, select a committed target explicitly, edit again while a turn waits and compare final attribution with the exact selected source.

**Acceptance criteria.** Editor and Chat see the same commits. Unsaved, declined and later committed edits never change the running pin. Enqueue, actual guidance, worker and assistant row agree on the revision and owner. Retry emits one result. Revoked, stale and foreign work fail safely.

**Non-goals.** No mocked completion passed off as live execution, new provider authorization or release qualification.

**Stop conditions.** Stop on missing observed execution or ambiguous attribution.

#### Allowed Files

- Create `tests/integration/test_familiar_chat.py`
- Task artifact `docs/tasks/TASK_2026_12_21_068_qualify_familiar_runtime.md`

#### Checks to Run

```bash
python -m pytest -q tests/integration/test_familiar_chat.py tests/routes/test_chat_profile_state.py tests/tasks/test_chat_completion_profile_snapshot.py tests/core/test_chat_persona_attribution.py tests/workers/test_chat_worker_persona_corroboration.py tests/db/test_chat_result_persona_corroboration.py tests/core/test_chat_completion_service_tool_loop.py tests/cognition/test_familiar_authoring.py tests/cognition/test_system_profile_resolver.py tests/test_persona_prompt_wiring.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Provide redacted account, thread, attempt, revision and result linkage, observed execution channel, cancellation and retry controls. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- tests/integration/test_familiar_chat.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-16-T04: trace accepted Chat work to a persisted response"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_068_qualify_familiar_runtime.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-16-T04 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-16-T05

**Qualify offline use, synchronization conflicts and privacy**

`slug: qualify_familiar_git` · `task_lane: proof_runbook` · `area: testing` · `risk: HIGH` · `dependencies: ["RF-16-T04"]`

#### Task Prompt

This change belongs in `tests/integration/test_familiar_sync.py`

**Governing ADRs.** ADR-005, ADR-065, ADR-069, ADR-071, ADR-075, ADR-081, ADR-082, ADR-092, ADR-094. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/repository-onboarding-authority-contract.md`, `docs/architecture/connections-control-plane.md`, `guardian/services/familiar_git.py`, `guardian/services/familiar_remote.py`, `guardian/cognition/system_profiles/familiar_portability.py`.

**Required change.** Use disposable repositories with distinct local and separately authorized external targets. Start disconnected and complete the native lifecycle. Reconnect explicitly, publish and fetch, race a competing edit and simulate interruption, credential revocation and a lost acknowledgment. Inspect transferred objects as well as the checkout.

**Acceptance criteria.** Offline work needs no Git or connectivity. Only approved package paths transfer. Incoming changes wait for review. Divergence blocks replacement. Unknown outcomes reconcile without duplicate publish. No sibling paths, private canary, credential, native binding or unauthorized ancestry crosses the boundary.

**Non-goals.** No real user repository, production credential or substitution of a local fake for required external proof.

**Stop conditions.** Stop if remote scope or disposable access is missing.

#### Allowed Files

- Create `tests/integration/test_familiar_sync.py`
- Task artifact `docs/tasks/TASK_2026_12_21_069_qualify_familiar_git.md`

#### Checks to Run

```bash
python -m pytest -q tests/integration/test_familiar_sync.py tests/services/test_familiar_git.py tests/services/test_familiar_remote.py tests/cognition/test_familiar_portability.py tests/services/test_familiar_personalization.py tests/connections/test_github_connection.py tests/connections/test_github_read_adapter.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** File object identities, divergence and retry outcomes, offline operation ledger, canary scan and remote readback. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- tests/integration/test_familiar_sync.py
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-16-T05: qualify offline use, synchronization conflicts and privacy"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_069_qualify_familiar_git.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-16-T05 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-16-T06

**Exercise the mounted editor with real persistence**

`slug: qualify_mounted_editor` · `task_lane: proof_runbook` · `area: testing` · `risk: HIGH` · `dependencies: ["RF-16-T05"]`

#### Task Prompt

This change belongs in `frontend/src/tests/playwright/familiar-studio.spec.ts`

**Governing ADRs.** ADR-005, ADR-058, ADR-064, ADR-069, ADR-082. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/design/native-presentation-sdk-contract.md`, `frontend/src/features/personaStudio/PersonaStudioPage.tsx`, `frontend/src/features/personaStudio/components/FamiliarHistory.tsx`, `frontend/src/features/settings/components/MyGuardianPanel.tsx`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Run Chromium against the source-matched isolated stack. Exercise wide and narrow keyboard navigation, selection, editing, all retained controls, Build and Test, drop regions and chooser, rejection, cancel, approval, export, reload, historical compare, restore and explicit selection. Compare against both originals.

**Acceptance criteria.** Accessible focus, labels and material match the baseline. Explorer, manifest and source stay coherent. No draft or preview changes a saved or active revision. Reload and a second thread confirm distinct head and pin. Browser download matches server bytes.

**Non-goals.** No component-only substitute, stubbed API, golden screenshot as sole proof or production session.

**Stop conditions.** Stop for unavailable originals, clipping, untested drop regions or an unexplained state change.

#### Allowed Files

- Create `frontend/src/tests/playwright/familiar-studio.spec.ts`
- Task artifact `docs/tasks/TASK_2026_12_21_070_qualify_mounted_editor.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec playwright test tests/playwright/familiar-studio.spec.ts --project=chromium --workers=1 --reporter=line
pnpm --dir frontend/src exec vitest run features/personaStudio
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Link sanitized viewport captures and accessibility notes, request timeline, server readback and download digest. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/tests/playwright/familiar-studio.spec.ts
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-16-T06: exercise the mounted editor with real persistence"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_070_qualify_mounted_editor.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-16-T06 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-16-T07

**Exercise real review in Chat and Lens Editor**

`slug: qualify_mounted_authoring` · `task_lane: proof_runbook` · `area: testing` · `risk: HIGH` · `dependencies: ["RF-16-T06"]`

#### Task Prompt

This change belongs in `frontend/src/tests/playwright/familiar-chat.spec.ts`

**Governing ADRs.** ADR-005, ADR-013, ADR-061, ADR-064, ADR-082, ADR-084, ADR-092, ADR-114. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/chat-runtime-contract.md`, `docs/guardian/iddb_policy_v1.md`, `frontend/src/features/chat/GuardianChat.tsx`, `frontend/src/features/personaStudio/components/FamiliarReview.tsx`, `guardian/services/familiar_autopilot.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Drive both creation and revision from Chat and assisted Editor on the same owned data. Decline, correct, explicitly approve, withdraw a narrow IDDB selection, use a bounded grant once and revoke it. Reload each surface and switch accounts.

**Acceptance criteria.** Two entry points produce the same inspected ancestry. Unapproved suggestions, quoted approval text and another session cannot commit. Personalized context is excluded unless deliberately authorized. Revocation stops further edits and no operation activates implicitly.

**Non-goals.** No fake review buttons, mocked responses, real identity data or conflated consent.

**Stop conditions.** Stop on disagreement with database or durable authorization evidence.

#### Allowed Files

- Create `frontend/src/tests/playwright/familiar-chat.spec.ts`
- Task artifact `docs/tasks/TASK_2026_12_21_071_qualify_mounted_authoring.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec playwright test tests/playwright/familiar-chat.spec.ts --project=chromium --workers=1 --reporter=line
pnpm --dir frontend/src exec vitest run features/chat/__tests__/GuardianChat.test.tsx features/personaStudio/__tests__/FamiliarReview.test.tsx features/personaStudio/__tests__/FamiliarAuthoring.test.tsx features/personaStudio/__tests__/FamiliarPersonalization.test.tsx features/personaStudio/__tests__/FamiliarDelegation.test.tsx features/chat/__tests__/GuardianThreadApprovalRail.test.tsx
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Capture role-based interactions, redacted request sequence, account isolation, consent and grant transitions, and canonical history. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/tests/playwright/familiar-chat.spec.ts
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-16-T07: exercise real review in Chat and Lens Editor"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_071_qualify_mounted_authoring.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-16-T07 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-16-T08

**Verify optional sync and offline recovery in the browser**

`slug: qualify_mounted_sync` · `task_lane: proof_runbook` · `area: testing` · `risk: HIGH` · `dependencies: ["RF-16-T07"]`

#### Task Prompt

This change belongs in `frontend/src/tests/playwright/familiar-sync.spec.ts`

**Governing ADRs.** ADR-005, ADR-064, ADR-065, ADR-069, ADR-071, ADR-082, ADR-092. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/repository-onboarding-authority-contract.md`, `docs/architecture/connections-control-plane.md`, `frontend/src/features/personaStudio/components/FamiliarSync.tsx`, `guardian/services/familiar_remote.py`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** Exercise disabled, disconnected and authorized local and remote flows through the mounted controls. Review an inbound proposal, decline a publish, verify a confirmed publish and recover from a conflicting or revoked target. Inspect archive download and network destinations.

**Acceptance criteria.** No external traffic precedes authorization. Offline editing and export remain usable. A verified remote object matches the reviewed package. Conflicts retain unsaved edits. Uncertain outcomes never appear synchronized and secrets are absent from client-visible evidence.

**Non-goals.** No real customer repo, hidden authorization, simulated external success or release claim.

**Stop conditions.** Stop if the original references, approved disposable external target or readback is unavailable.

#### Allowed Files

- Create `frontend/src/tests/playwright/familiar-sync.spec.ts`
- Task artifact `docs/tasks/TASK_2026_12_21_072_qualify_mounted_sync.md`

#### Checks to Run

```bash
pnpm --dir frontend/src exec playwright test tests/playwright/familiar-sync.spec.ts --project=chromium --workers=1 --reporter=line
pnpm --dir frontend/src exec vitest run features/personaStudio/__tests__/FamiliarSync.test.tsx features/personaStudio/__tests__/personaStudioApi.test.ts
pnpm --dir frontend/src run typecheck
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Provide sanitized UI transitions, browser request destinations, tree identity and denied and disconnected cases. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- frontend/src/tests/playwright/familiar-sync.spec.ts
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-16-T08: verify optional sync and offline recovery in the browser"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_072_qualify_mounted_sync.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-16-T08 summary"
git rev-parse HEAD
git status --porcelain
```

## RF-17 · Independent reconciliation and operator acceptance

### RF-17-T01

**Independently reconcile the frozen implementation**

`slug: reconcile_familiar_proof` · `task_lane: proof_runbook` · `area: testing` · `risk: HIGH` · `dependencies: ["RF-16-T08"]`

#### Task Prompt

This change belongs in `docs/tasks/TASK_2026_12_21_073_reconcile_familiar_proof.md`

**Governing ADRs.** ADR-028, ADR-058, ADR-066, ADR-069, ADR-082, ADR-084, ADR-100, ADR-105. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/00-current-state.md`, `docs/architecture/execution-ledger-gate-artifacts-contract.md`, `docs/Ops/codex-development-operator-goal.md`, `docs/architecture/account-export-restore-contract.md`, `docs/architecture/chat-runtime-contract.md`, `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/repository-onboarding-authority-contract.md`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](#visual-references) before work. Stop if unavailable.

**Required change.** After RF-16, freeze the tested implementation and test content. A reviewer independent of the implementer inspects the diff from the accepted base and replays the integrated suites in a fresh disposable environment. Trace every requirement through its decisions, implementation, denial tests and observed proof.

**Acceptance criteria.** Every criterion has reproducible primary evidence for the same tree. The reviewer reconciles all scopes, receipts, commit mappings and Linear links and finds no unapproved behavior, architectural drift or unexplained variance. All product proofs run in sequence.

**Non-goals.** No self-review, speculative follow-up, product fix or narrowed proof.

**Stop conditions.** Stop for absent independence, stale evidence, blocked external proof or discrepancy. A correction requires explicit disposition and renewed affected proof.

#### Allowed Files

- Task artifact `docs/tasks/TASK_2026_12_21_073_reconcile_familiar_proof.md`

#### Checks to Run

```bash
git rev-parse HEAD
python -m pytest -q tests/integration/test_familiar_portability.py tests/integration/test_familiar_recovery.py tests/integration/test_familiar_authority.py tests/integration/test_familiar_chat.py tests/integration/test_familiar_sync.py
pnpm --dir frontend/src exec playwright test tests/playwright/familiar-studio.spec.ts tests/playwright/familiar-chat.spec.ts tests/playwright/familiar-sync.spec.ts --project=chromium --workers=1 --reporter=line
pnpm --dir frontend/src exec vitest run features/personaStudio
pnpm --dir frontend/src run typecheck
python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets
python scripts/knowledge_graph/verify_generated_artifacts.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record reviewer identity and independence, frozen hashes, matrix, independent observations, deviations and decision. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`one-commit` · authorized host only

#### Commit Messages

```bash
git add -- docs/tasks/TASK_2026_12_21_073_reconcile_familiar_proof.md
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-17-T01: independently reconcile the frozen implementation"
git rev-parse HEAD
git status --porcelain
```

### RF-17-T02

**Reconcile governing documentation with demonstrated behavior**

`slug: document_familiar_lifecycle` · `task_lane: docs_only` · `area: docs` · `risk: MED` · `dependencies: ["RF-17-T01"]`

#### Task Prompt

This change belongs in `docs/architecture/persona-studio.md`

**Governing ADRs.** ADR-028, ADR-058, ADR-066, ADR-069, ADR-082, ADR-084, ADR-100, ADR-105. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/00-current-state.md`, `docs/architecture/persona-studio.md`, `docs/architecture/persona-studio-spec.md`, `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/account-export-restore-contract.md`.

**Required change.** Update the existing Persona Studio, design and account recovery documents only where independently demonstrated behavior warrants it. Document the user lifecycle, preserved Lens settings, authority separation, recovery, conflict handling, consent, portable exclusions and optional Git limits. Link the accepted decisions and dated proof.

**Acceptance criteria.** Each changed claim cites its implementation and proof scope. A reader can distinguish local preview, reviewed commit, conversation activation, historical restoration, portable export and account recovery. No deployment, support or release assertion changes.

**Non-goals.** No new policy, accepted ADR edit, release promotion or unrelated document cleanup.

**Stop conditions.** Stop if a different owning document or generated file must change.

#### Allowed Files

- Edit `docs/architecture/persona-studio.md`
- Edit `docs/architecture/persona-studio-spec.md`
- Edit `docs/architecture/design/persona-studio-design-contract.md`
- Edit `docs/architecture/account-export-restore-contract.md`
- Task artifact `docs/tasks/TASK_2026_12_21_074_document_familiar_lifecycle.md`

#### Checks to Run

```bash
make PYTHON=python3 docs
python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets
python scripts/knowledge_graph/verify_generated_artifacts.py
bash scripts/verification/deny_invalid_git_paths.sh
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** List claim-to-evidence links, original versus revised scope and explicit release exclusions. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`two-phase` · authorized host only

#### Commit Messages

```bash
git add -- docs/architecture/persona-studio.md docs/architecture/persona-studio-spec.md docs/architecture/design/persona-studio-design-contract.md docs/architecture/account-export-restore-contract.md
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-17-T02: reconcile governing documentation with demonstrated behavior"
git rev-parse HEAD
# Finalize the task summary with the implementation hash before staging it.
git add -- docs/tasks/TASK_2026_12_21_074_document_familiar_lifecycle.md
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(task): finalize RF-17-T02 summary"
git rev-parse HEAD
git status --porcelain
```

### RF-17-T03

**Record final operator acceptance and stop**

`slug: accept_familiar_lifecycle` · `task_lane: proof_runbook` · `area: docs` · `risk: HIGH` · `dependencies: ["RF-17-T02"]`

#### Task Prompt

This change belongs in `docs/tasks/TASK_2026_12_21_075_accept_familiar_lifecycle.md`

**Governing ADRs.** ADR-028, ADR-058, ADR-066, ADR-069, ADR-082, ADR-084, ADR-100, ADR-105. Apply the [operating rules](#operating-rules) and [ratification register](#ratification-register).

**Pre-read.** `docs/architecture/00-current-state.md`, `docs/architecture/execution-ledger-gate-artifacts-contract.md`, `docs/architecture/campaign-engine-contract.md`, `docs/Ops/codex-development-operator-goal.md`, `docs/architecture/adr/adr-index.md`.

**Required change.** Present the independent reconciliation, final documentation, accepted architecture, complete task-to-commit mapping through RF-17-T02 and residual limitations. Pause for explicit final operator acceptance of that exact tree and proof set before creating this receipt. Reconcile the terminal receipt after its own commit.

**Acceptance criteria.** An attributable operator accepts the requested lifecycle at the reviewed revision. Verify final changes since independent review are the approved documentary delta only. Record terminal proof and the full mapping including this receipt. Complete the Linear projection only after the final decision and proof are durable.

**Non-goals.** No implicit success, merge, deployment, extension, production action or release promotion.

**Stop conditions.** Stop pending the operator, on rejection or on any changed code, authorization, omitted proof or stale documentation.

#### Allowed Files

- Task artifact `docs/tasks/TASK_2026_12_21_075_accept_familiar_lifecycle.md`

#### Checks to Run

```bash
git rev-parse HEAD
git log -1 --format="%H %s"
make PYTHON=python3 docs
python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets
python scripts/knowledge_graph/verify_generated_artifacts.py
python -m pytest -q tests/codex_runner/test_runner_v2.py codex_runner/tests/test_campaign_task_lane_schema.py codex_runner/tests/test_intention_packet_prompting.py tests/contracts/test_execution_ledger_tokens.py tests/agents/test_execution_ledger_store.py
git diff --check
git status --short
```

#### Summary

**Evidence and closeout.** Record who accepted what and when, evidence references, any bounded limitations, terminal receipt and no successor. Complete the [receipt](#reading-a-packet) and link the subsequent proof decision to its hashes.

#### Commit Mode

`one-commit` · authorized host only

#### Commit Messages

```bash
git add -- docs/tasks/TASK_2026_12_21_075_accept_familiar_lifecycle.md
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-17-T03: record final operator acceptance and stop"
git rev-parse HEAD
git status --porcelain
```
