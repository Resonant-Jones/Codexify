# RF-01-T01: Reconcile the Lens lifecycle at the execution base

[Canonical Task Spec](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#rf-01-t01) · [RES-68](https://linear.app/resonant-constructs/issue/RES-68) · [RES-67](https://linear.app/resonant-constructs/issue/RES-67)

## Task Prompt

### Context

`slug: reconcile_familiar_inventory` · `task_lane: discovery` · `area: docs` · `risk: HIGH` · `dependencies: []`

This change belongs in `docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md`

**Governing ADRs.** ADR-028, ADR-058, ADR-066, ADR-069, ADR-082, ADR-084, ADR-086, ADR-100, ADR-105. Apply the [operating rules](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#operating-rules) and [ratification register](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#ratification-register).

**Pre-read.** `docs/architecture/00-current-state.md`, `docs/architecture/adr/adr-index.md`, `docs/architecture/campaign-engine-contract.md`, `docs/architecture/persona-studio.md`, `docs/architecture/design/persona-studio-design-contract.md`, `docs/architecture/account-export-restore-contract.md`, `docs/guardian/iddb_policy_v1.md`, `docs/architecture/repository-onboarding-authority-contract.md`.

**Originals.** [REF-01](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` · [REF-02](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio) `285c1630-24f2-4831-8ee7-bfc1c30e0041`. Retrieve, verify and inspect using [Visual references](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#visual-references) before work. Stop if unavailable.

### Instructions

Work from the accepted revision in the existing checkout. Observe `AGENTS.md`, the Axis Node source hierarchy, the sequential Runner protocol, the development operator goal, ADR-020 and ADR-068 in addition to the local records above. Use the four Campaign and ledger contracts, the frozen evidence register, linked protocol revision, authentic reference images and actual mounted code. Separate source observations, proposals, proof and release claims. Verify the scope and plan before this one discovery attempt. Stop on loss of authority, conflicting durable state, unavailable originals, unapproved paths or incomplete required checks.

Read only synthetic examples into this report. Preserve current behavior, approved order and all human gates. No provider dispatch, product data mutation, migration, worktree integration, new ADR, release action or additional task. Validate the single receipt from repository root, inspect the staged paths and commit locally only within the declared Git block. Report its hash separately. Require attributable proof acceptance before advancing and stop before RF-02 even with passing checks.

### Task Description

**Required change.** Trace a synthetic Lens from shell through save, restore, selection, enqueue and result. Compare the evidence register against the accepted tree, protocol pin and current upstream. Inventory every reader, writer, permission boundary, test, token owner and migration head. List any drift by later task ID.

**Acceptance criteria.** Every RF-02 decision has path, symbol or line, revision, confidence, owner and proposed disposition. Distinguish unproven behavior from absence. Reconcile the Recall revert, the two screenshot identities and all future target directories.

**Non-goals.** No implementation, adjudication or schema edit.

**Stop conditions.** Stop on a missing original, ambiguous execution base or changed file boundary. Carry identified design choices to RF-02 only.

### Expected Output

**Evidence and closeout.** Attach the capability and write-path matrix, active head/count, release baseline, reference digests, gap list and decision questions. Complete the [receipt](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#reading-a-packet) and link the subsequent proof decision to its hashes.

## Allowed Files

- Task artifact `docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md`

## Checks to Run

```bash
git rev-parse HEAD
git ls-files --error-unmatch -- guardian/cognition/system_profiles/manifest.py guardian/cognition/system_profiles/store.py guardian/cognition/system_profiles/resolver.py guardian/routes/persona_profiles.py guardian/db/models.py guardian/core/pgdb.py guardian/services/account_export.py guardian/services/account_restore.py guardian/routes/chat.py frontend/src/features/personaStudio/PersonaStudioPage.tsx frontend/src/features/personaStudio/personaStudioApi.ts frontend/src/features/personaStudio/personaStudioStore.ts guardian/routes/iddb.py guardian/core/repository_authority.py guardian/connections/github/service.py guardian/protocol_tokens.py guardian/core/capability_tokens.py frontend/src/contracts/runtimeTokens.ts guardian/agents/execution_credentials.py
python -m pytest -q tests/architecture/test_published_migration_head_claim.py
make PYTHON=python3 docs
git diff --check
git status --short
```

## Commit Mode

`one-commit` · authorized host only

## Commit Messages

```bash
git add -- docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md
git diff --cached --check
git diff --cached --name-only
git commit -m "RF-01-T01: reconcile the Lens lifecycle at the execution base"
git rev-parse HEAD
git status --porcelain
```

## Summary

### Scope, authority and plan

- The chat operator accepted `cb91310494a2e0184d26485391960284c2d5303e` on 2026-12-21 at 21:23 UTC and authorized publication of that commit, serial registration and bounded execution through RF-01. The subsequent resume request preserved those limits. The operator retains proof disposition and architecture decisions. No separate spend, duration, attempt or expiry allowance was supplied. This direct action ends at the RF-02 stop. No independent reviewer or downstream authority was supplied.
- Direct Codex host, Level 0, first local discovery attempt for `2026-12-21::cx_familiar_studio::001` / RF-01-T01. The checkout is `/workspace/Codexify` on `campaign/2026-12-21/cx_familiar_studio-001`. Accepted tree `487acdf7a5676a3f9f93e1d64f2c3897e55f2d19`. Campaign SHA-256 `7f850582c72e69689f21b16d0fe3ce1c9a421bfd082b62e96cea955afc755491`. Remote branch tip and frozen GitHub blob verified before entry. No earlier matching receipt, commit, active local attempt or proven predecessor. The first node has no predecessor.
- `intent_scope` covers one source inventory for operator review. Guardian owns runtime decisions. The repository defines the scope, the operator authorizes this work and Linear coordinates it. No Guardian run, work-order or attempt ID was issued for the direct protocol. No supervised execution proof, continuation envelope, credentials for downstream dispatch, paid action, retry allowance or release authority assumed.
- `implementation_plan` binds this attempt to the file and checks above. Re-resolve both attachments, trace one synthetic Lens, classify seams and proof gaps, compare the pinned protocol and Git graphs, enumerate later path impacts, then map all nine RF-02 decisions to sources, owners, confidence and recommendations. Recheck clean scope and preserve other work. Recovery is to reconcile this receipt and Git history before any retry. A separately authorized revert of this one receipt would have no product or database effect.

### Findings for the operator

**Keep the existing profile registry, account binding, exact thread pin and narrow runtime projection.** Introduce source fidelity, review and history only through a ratified extension of those seams. The immediate migration question is which *tree* to approve. The active branch includes a Recall migration that upstream later reverted. It also predates upstream’s v12 archive. Taking just a newer migration parent would leave the source, account recovery and test contracts inconsistent.

[Scope and sources](#sources-and-registration) · [Graph reconciliation](#migration-and-target-reconciliation) · [Protocol](#package-evidence) · [Synthetic trace](#synthetic-lens-trace) · [Reuse matrix](#implementation-reuse-matrix) · [Decisions](#decisions-reserved-for-rf-02) · [Checks](#validation-and-disposition)

| Review question | Finding | Decision |
| --- | --- | --- |
| What can we reuse? | Of 31 entries, retain 13, extend 10 and adapt seven. End-to-end qualification remains unknown. No replacement is justified. | D1, D9 |
| Can the native profile preserve all package bytes? | Profile writes normalize data. The protocol, validator and sample disagree on required content. Preserve original source and derive reviewed fields separately. | D2 |
| Which schema should change? | The two trees have different heads and recovery contracts. Profile deletion can cascade to history. Set the base, lineage and erasure rules first. | D3 |
| Can a user activate exactly what they reviewed? | A save leaves the current thread pin intact. A later switch can select a newer revision before the UI detects the mismatch. Compare both the target and prior pair at the write. | D4 |
| Can assisted authoring reuse current permissions? | Tool approval, capability rights and memory settings have narrower purposes. Define a shared proposal and review path, with separate decisions for delegation and personal data. | D5–D7 |
| Can existing Git access publish a package? | Repository binding and connector reads establish no package write authority. Keep local, fetch and publish decisions separate. | D8 |

### Sources and registration

**Evidence key.** Unless a row says otherwise, paths and line numbers resolve against [the accepted tree](https://github.com/Resonant-Jones/Codexify/tree/cb91310494a2e0184d26485391960284c2d5303e). **High** means direct source, graph, asset or contract inspection. **Medium** means an inference across those seams requiring an execution witness. **Unknown** means the scoped search cannot establish the capability. Test references identify potential witnesses. Only commands in the validation record were run as task checks. No product runtime was exercised.

- Codex/Axis, `EXECUTE` then `PROOF`, Axis Node manifest v1.0.0. Read `docs/axis-node/{README,axis-node-contract,invocation-protocol,knowledge-source-map}.md`, the manifest and the first-read set in `AGENTS.md`. The release register overrides older plans, followed by accepted decisions and contracts, the frozen packet, then path-specific evidence. Inspect code to establish implementation. The supported profile remains local Docker Compose `v1-local-core-web-mcp` with local inference, local-only mode and cloud providers disabled. `docs/architecture/00-current-state.md` lines 17–25 and “Current supported reality” keep release on **HOLD**. The two startup proofs are stale, Preview is separate, and neither source head measures a serving database.
- The published Campaign blob `d3b82ec74f199ddadc04d435a1cebd474179a941` was resolved at the accepted commit and all 75 fragments checked. Pre-registration reconciliation covered 67 RES issues including 14 Done and four Canceled, 153 comments and attachments, zero archived and zero children. No task, outcome or evidence match. Rechecked before each create. Read back all pages, matching full descriptions after Markdown normalization, each parent, ID, anchor, receipt and applicable reference. Verified 75 children RES-68 through RES-142 and 74 unique `blocks` IDs against their inverse records. Following the sole successor visited every issue once. No forks, cycles, extras or parallel lanes. RES-141’s initial inverse read was inconclusive. Re-reading both endpoints and all 73 existing edges resolved it without replaying the write.
- Registration snapshot at 2026-12-22 00:06:17 UTC, SHA-256 `f408c6b5c7f78379076d946149c37ebacd345109eaaa081fe866cc3e7012ebac`. The durable map is the ordered [RES-67 children](https://linear.app/resonant-constructs/issue/RES-67/cx-familiar-studio-runtime-familiar-studio). Task number in the receipt path plus 67 gives the observed RES number for this registration only. RF-01 is [RES-68](https://linear.app/resonant-constructs/issue/RES-68). [RES-69](https://linear.app/resonant-constructs/issue/RES-69) is still blocked.
- Retrieved both live Linear attachment records by UUID, verified their titles and parent, and matched each ID to the SHA-256 recorded in RES-67. Reopened the operator’s original PNGs from the task uploads, verified their bytes against the frozen sizes and digests, and visually inspected them. Construction had verified the Linear downloads byte for byte. This pass used the original uploads for image data because the API credential is restricted to the API host. No fresh download from the separate upload host is claimed.

| Visual evidence | Verified original | Observed constraint |
| --- | --- | --- |
| REF-01 · `53b7cb0d-8c60-484d-a90b-c1ae553c41a8` | 1093 × 898, 200,799 bytes · SHA-256 `6edaff507c5ba97d2667f8bee7a6a739c6275fc8ed428517dfd23d1cf314cf9a` | Moss groups 11 character files, two metadata files and four adapters. Focus selects an ordered component with status and a single source detail showing version and frontmatter. Expose manifest and license. Derive counts from validated input. The reference governs navigation and inspection. Codexify owns the theme and the ratified protocol governs valid filenames and content. |
| REF-02 · `285c1630-24f2-4831-8ee7-bfc1c30e0041` | 1638 × 871, 494,762 bytes · SHA-256 `3cfb6cf030af20a657b85cc933e2f8dd9c7ceeebdd93edecc7d7be4f1dcdbbf4` | Preserve the narrower local Build/Test assistant and wider Lens Editor over the scene. The selector, draft state, Revert, Save, name, description, prompt, style and directives are visible. Verify below-fold surfaces in code. Both images remain design evidence only. |

### Migration and target reconciliation

On 2026-12-22 UTC, `git fetch --no-tags --quiet origin main`, `git merge-base HEAD origin/main`, first-parent history and the tree diff identified the following states. For each revision, resolve `backend/alembic.ini` → `guardian/db/migrations/versions/`, enumerate tracked Python blobs with `git ls-tree -r`, and parse the literal `revision` and `down_revision` assignments with Python AST. Reject duplicate revisions, missing parents or cycles. Subtract all parents from the ID set and compare the sole remaining head and count to that revision’s Current phase claim. All four comparisons matched. No migration executed.

| Source | Head / files | Observed ancestry |
| --- | --- | --- |
| Construction base and merge base `eacd417c6cd7ddde5edac868e7eca9f1d4f2e6af` | `c43a20261217` / 165 | #1157 adds the Recall witness lookup index after `7be58bd22104`, the join of `d8f127a9ce60` and `8e31d6af409b`. |
| Accepted `cb91310494a2e0184d26485391960284c2d5303e` | `c43a20261217` / 165 | Only the Campaign Markdown was added. This is the active RF-01 baseline. |
| Revert `5321544795b6df02c79608ca000371cfd7ef82c4` | `7be58bd22104` / 164 | #1160 removes the index migration, Recall coverage receipt and PostgreSQL witnesses. The model, chat route, recall reader and claims also change. |
| Fetched main `d3bc85e23f253062915d938e9157a9f72bd82ddd` | `28f81267de53` / 168 | #1144 grows a side history from `4f89a1c72e6d` through `f4b73d8a2c10` → `fb390e27d614` → `c1a2b3d4e5f6`. The empty merge revision joins it to `7be58bd22104`. It does not include `c43a20261217`. |

**Consequence.** No shared revision changed parents. Combining both histories without resolving the revert would give two tips. Keep this inventory pinned. Prefer explicit operator-approved integration onto a freshly verified mainline and reaccept any revised packet before affected work. Alternatively retain this base in isolation with an explicit reconciliation decision before integration. A database already stamped at the reverted revision needs a separately reviewed forward or recovery plan. No stamp, downgrade, merge, rebase, new migration or count edit here. Re-resolve the actual graph and disposable database before each transition. Proposed IDs `5c8d7ffb7db6` (RF-04-T01), `2c81de3cecf8` (RF-07-T02) and `9d98ca36b748` (RF-13-T01) occur in neither tree’s migration sources. That observation reserves nothing.

**File boundary.** Compared all 75 Allowed Files sections, pre-reads and literal check paths against 26,419 accepted and 26,458 upstream tracked paths. The union has 194 targets across 39 existing directories. There are 63 existing files, 56 proposed non-receipt files and 75 literal receipt paths. The 100 distinct edit targets include 37 prior creations. No early edit, missing input, duplicate creation, missing directory or reserved filename collision. The one RF-01 receipt was absent at preflight. All 131 proposed paths were absent from both Git trees. No new file is implied by a directory check.

| Directory receiving new files | Count | First creation or task range |
| --- | ---: | --- |
| `frontend/src/features/personaStudio/__tests__/` | 9 | RF-09-T01, RF-09-T02, RF-09-T04, RF-09-T06, RF-10-T02, RF-11-T03, RF-12-T04, RF-13-T05, RF-14-T05 |
| `frontend/src/features/personaStudio/components/` | 9 | RF-09-T01, RF-09-T02, RF-09-T04, RF-09-T06, RF-10-T02, RF-11-T03, RF-12-T04, RF-13-T05, RF-14-T05 |
| `frontend/src/tests/playwright/` | 3 | RF-16-T06, RF-16-T07, RF-16-T08 |
| `guardian/cognition/system_profiles/` | 5 | RF-03-T01, RF-06-T01, RF-06-T03, RF-07-T01, RF-11-T01 |
| `guardian/db/migrations/versions/` | 3 | RF-04-T01, RF-07-T02, RF-13-T01 |
| `guardian/services/` | 7 | RF-07-T03, RF-07-T04, RF-07-T05, RF-12-T01, RF-13-T02, RF-14-T02, RF-15-T01 |
| `tests/cognition/` | 5 | RF-03-T01, RF-06-T01, RF-06-T03, RF-07-T01, RF-11-T01 |
| `tests/integration/` | 5 | RF-16-T01, RF-16-T02, RF-16-T03, RF-16-T04, RF-16-T05 |
| `tests/migration/` | 3 | RF-04-T01, RF-07-T02, RF-13-T01 |
| `tests/services/` | 7 | RF-07-T03, RF-07-T04, RF-07-T05, RF-12-T01, RF-13-T02, RF-14-T02, RF-15-T01 |
| `docs/tasks/` | 75 | RF-01-T01 through RF-17-T03, one per authorized node |

**Overlap with fetched main.** The 128-file comparison includes the Campaign itself, absent upstream. Twelve existing edit targets and five additional explicit read/check inputs diverge. IDs below follow the frozen packet. Ambient first reads apply to every node. A shared filename calls for reinspection and does not by itself show a conflicting edit.

| Changed path | Later edits | Later explicit pre-reads or checks beyond those edits |
| --- | --- | --- |
| `docs/architecture/00-current-state.md` | RF-04-T01, RF-07-T02, RF-13-T01 | RF-02-T02, RF-05-T03, RF-17-T01, RF-17-T02, RF-17-T03 |
| `docs/architecture/account-export-restore-contract.md` | RF-17-T02 | RF-02-T01, RF-04-T01, RF-04-T02, RF-04-T04, RF-04-T05, RF-05-T03, RF-06-T03, RF-07-T02, RF-07-T05, RF-07-T07, RF-09-T07, RF-12-T03, RF-13-T01, RF-14-T01, RF-16-T01, RF-16-T02, RF-17-T01 |
| `docs/architecture/adr/adr-index.md` | — | RF-02-T01, RF-02-T02, RF-17-T03 |
| `docs/architecture/data-and-storage.md` | — | RF-02-T01, RF-04-T01, RF-04-T02, RF-04-T03, RF-04-T04, RF-04-T05, RF-05-T03, RF-07-T02, RF-07-T05, RF-07-T07, RF-10-T01, RF-13-T01, RF-13-T03, RF-13-T04, RF-16-T02 |
| `frontend/src/components/persona/layout/AppShell.tsx` | — | RF-09-T01, RF-09-T04 |
| `frontend/src/features/chat/GuardianChat.tsx` | RF-11-T05, RF-12-T04 | RF-16-T07 |
| `guardian/command_bus/invoke.py` | — | RF-07-T06, RF-07-T08, RF-11-T04 |
| `guardian/command_bus/manifest.py` | — | RF-07-T06 |
| `guardian/core/chat_completion_service.py` | RF-08-T03, RF-11-T02, RF-11-T04 | — |
| `guardian/core/pgdb.py` | RF-04-T04, RF-04-T05, RF-07-T08, RF-08-T04 | — |
| `guardian/db/models.py` | RF-04-T01, RF-07-T02, RF-13-T01 | RF-04-T02 |
| `guardian/protocol_tokens.py` | RF-03-T01 | — |
| `guardian/routes/chat.py` | RF-07-T08 | RF-09-T08 |
| `guardian/services/account_export.py` | RF-04-T04 | — |
| `guardian/services/account_restore.py` | RF-04-T05 | RF-16-T02 |
| `guardian/tasks/types.py` | RF-08-T03 | RF-16-T04 |
| `guardian/workers/chat_worker.py` | RF-08-T04 | RF-16-T04 |

- **Storage.** Upstream adds account-export.v12 for structured snapshots, mappings and attachment custody over the inherited v11 families. Revisit version selection, conflict handling and the portable/private split wherever the export contract appears above. Avoid preassigning v12 to Familiar data.
- **Authority.** ADR-112 on main adds a narrowly fenced structured import worker, scripted provider evidence and restart tests. Preserve the separate read-only ceiling. It supplies no Familiar or Git authority. Recheck RF-02 and the explicit ADR-112 packets RF-08-T03, RF-08-T04, RF-11-T01, RF-11-T02, RF-11-T04, RF-12-T01, RF-12-T02, RF-12-T03, RF-15-T01, RF-15-T02, RF-15-T03, RF-16-T04. Reinspect route registration, supported profile, worker-only commands, changed provider and context assembly even where they are read-only dependencies.
- **Runtime and UI.** Reconcile the added `StructuredDocumentSelection` payload, structured context, attachment custody tokens, Spaces navigation, selected documents and composer handling before modifying the listed chat and shell seams. Keep original user-message identity, deadlines and lens selection distinct. Verify RF-09-T01/T04 and RF-16-T06/T07 on the selected mounted tree. No proof transfers between bases.

### Package evidence

Pinned [Runtime Familiars source](https://github.com/Resonant-Jones/Runtime-Familiars/tree/24be6f06882b5e1153212ef5dee0660dbf6b2411) at `24be6f06882b5e1153212ef5dee0660dbf6b2411`, clean at inspection. The following conflicts are high-confidence source findings. The proposed treatments require operator decisions D2 and D4 below.

| Question | Competing evidence at the pin | Proposed treatment |
| --- | --- | --- |
| Which format applies? | `SPEC.md:3` and `tools/validate.py:109` say 1.0.0. `docs/phase-4-migration-notes.md:3–17` describes 1.1.0. Sections 10–15 already discuss composition, modes, field operations and provenance. No standalone schema file was found. | Pin a single-character 1.0.0 source subset. Treat the example schema URI as data. Neither fetch it nor execute compositional instructions. Require an explicit disposition for unsupported major versions, nested fields and reserved slots 11–39. |
| Which artifacts are required? | `SPEC.md:56–97,240–389,881–907` require 00 introduction, 01 core, 02 voice/language, 05 boundaries and 09 example dialogue. Slots 03/04/06/07/08 are optional, 10 recommended. `tools/validate.py:53–64` treats 00 as recommended. `SPEC.md:473` requires the full license. | Keep partial input inert and show separate missing, malformed, unsupported and optional states. Require the five roles and `LICENSE.md` for a valid character export. No invented introduction or license. |
| What is a manifest? | `SPEC.md:73,195–235,408,422–443,892–906` moves from recommended metadata and optional adapters to a valid `PACKAGE.json` and at least one install profile for checklist validity. Four profiles are a quality target. The validator warns on a missing manifest at lines 267–273. | Use §17 for complete exchange and a separate draft diagnosis. Keep the host manifest separate. Require real, bounded, referenced installation text for valid exchange. No silent generation or execution of adapters. |
| How is 00 identified? | §4.2’s type list omits `read_me_first`. Moss has that value in `packs/moss/00_READ_ME_FIRST.md:2`, but its `PACKAGE.json` component map starts at 01. §4.2 makes the name conditional while validator lines 94–105 require it across listed roles. | Recognize the physical introduction separately and require consistency with any declared role. Specify presence by pack kind. Diagnose broken references, duplicate roles and name/slug contradictions. Preserve distinct package SemVer, per-file version, host API version and server revision. |
| What executes? | §4 uses YAML headers and Markdown bodies. §§7–9 separate installation, license and neutral source. §7.4 lists 05 before 06–09 then asks for boundaries last among behavioral components. | Preserve ordered raw files and parsed meaning separately. Lock down duplicates, canonical path collisions, links, expansion, encoding, depth and resource limits. Render as inert text. Review a separate allowlist and deterministic projection order, with verified size behavior. Never elevate a component to Guardian policy. |

A tracked source search for Runtime Familiars, protocol-specific component names and the schema host in `guardian/`, `frontend/src/`, `tests/` and `docs/architecture/` found no such implementation at the accepted revision. The older compiler proposal and a rendered example cannot establish a round trip. Existing manifest validators trim and normalize values, so serializing the host model alone would lose source fidelity.

### Synthetic Lens trace

This is a source walk using invented account A, profile P, conversation C, owned Project J, user message M, turn T and request R. No row, queue entry, provider call, browser event or production observation was generated. Numbers are illustrative. All code references resolve to the accepted tree.

1. **Enter and isolate.** On an eligible shell, `frontend/src/components/persona/layout/AppShell.tsx:329,353–354,4582–4590` selects `/persona-studio` outside a hosted room after startup. `PersonaStudioPage.tsx:326,588–765` owns two frames. A local Build edit changes a draft. Test creates an ephemeral reply. Switching the editor selection does not select a conversation Lens. `personaStudioStore.ts:685–717,765–777,815–870` starts without saved authority and reconciles an acknowledged list without rolling back later edits. The storage key is origin-local with no account suffix in this hook. Verify logout, account changes and delayed responses before putting private proposals there.
2. **Create and save.** A supplies P with v1 explicit settings or a v2 model intent. On a permitted mount the account session reaches `guardian/routes/persona_profiles.py:147–252`. `store.py:353–423` writes registry, owner binding and server revision 1 together. An acknowledged v2 edit at base 1 takes the bound row lock, compares the head and appends revision 2 only on a substantive change. Equal authored data returns the existing snapshot. A competing stale base yields a conflict. A foreign account cannot read the exact revision through the binding. An edit does not update C.
3. **Retain and recover.** Suppose C already pinned P/1 before the edit. The account bundle carries P’s current pointer 2, both validated manifests, the binding to A and the explicit C → P/1 pair. Restore rebuilds the projection from 2 while preserving C → P/1 on supported inputs. No unowned profile, new decision or live grant follows from those bytes. A separate author request to restore revision 1 as a new head would require a new reviewed append with parent 2 and source 1. That operation is unproven.
4. **Select deliberately.** My Guardian sends P and an attempt UUID. The server derives the account and looks up the current revision. The owned-selection route invokes `op::guardian.profile.switch`, verifies a durable receipt and reads C back. An ordinary success pins P/2. If revision 3 appears after the user reviewed 2, today’s server can select the newer head. The UI detects a disagreement after the write. A second thread change can race the readback. Require atomic expected-head and prior-pair checks at the write for any ratified stronger guarantee.
5. **Admit and dispatch.** The ordinary account-bound path from `guardian/routes/chat.py:2940,3217,5492` reaches `enqueue_chat_completion`. Under turn admission the service reads C’s P/2 into a server snapshot, ties R to backend task, T, M, owner and deadline where applicable, and records attempt evidence before publishing to the completion queue. The admission transaction verifies the owned revision and, for the canonical account path, captures subject and temporal binding. The queue carries a reference. A subsequent switch of C does not authorize reselection for R. The thread read and durable capture are separate steps. Scope any stronger “at acceptance” atomicity claim accordingly.
6. **Resolve and observe.** The worker compares queue selection to durable attribution, projects P/2 through the thread owner, and verifies the same selection at assembly. `INHERIT` supplies no provider/model/temperature overrides. A nonempty conversation configuration takes precedence over conflicting turn inputs. Otherwise the ordinary authorized request and defaults apply. Profile settings fill eligible gaps at the worker, subject to validation and the separate multimodal path. See ADR-082 lines 423–442 and `guardian/core/chat_completion_service.py:3261–3323`. Dispatch checks the assembled system message and attempt identity. A missing owned revision, tampered queue pair or mismatched projection cannot silently use P/3. A legacy attempt with SQL NULL attribution follows a distinct compatibility path.
7. **Corroborate the result.** A qualifying native assistant write links the exact completed message to R, checks the observation and supplies a request-bound witness. `read_completed_persona_attribution` requires matching account, thread, accepted request, assistant role, no terminal failure, unique completion and matching witness. Imported, uncorroborated or unrelated records cannot stand in for the result. A live inference result and survival of all guidance under prompt budget pressure require separate proof.

### Implementation reuse matrix

The first two columns identify the owner and its present read/write path. All rows use the accepted source with **high** confidence in the cited behavior at the code or contract level. Proposed reuse is **medium** confidence until ratification and focused proof. **UNKNOWN** marks missing proof. No inspected path justifies **REPLACE**. Use `G/` for `guardian/`, `S/` for `guardian/cognition/system_profiles/`, `F/` for `frontend/src/` and `E/` for `frontend/src/features/personaStudio/` in these tables. Test paths are expanded in the witness inventory.

#### Shell, clients and endpoint admission

| Owner and disposition | Path and operation | Preserve, extend or prove |
| --- | --- | --- |
| Shell · RETAIN | `F/components/persona/layout/AppShell.tsx:329,354,3881–3884,4502,4582–4590` routes the Dock and Settings to Lens. `F/components/surface/FrameCard.tsx`, `AppShell.css` beside the shell and `F/index.css` own frames, scene and responsive materials. | RF-09-T01/T04 keep one shell and keyboard/pointer focus. Whole-page drop needs the same validation as file selection. Prove cancellation, scrolling and navigation in RF-16-T06. |
| Editor · ADAPT | `E/PersonaStudioPage.tsx:88–242,326–461,588–765` maps strict host JSON to one draft and owns form, buffer, disclosure and status. `E/lib/personaStudioConfigurator.ts:99` applies bounded Build changes. `E/PersonaPreviewPanel.tsx:142,219,332` renders a local reply. | Keep identity, behavior, Voice, advanced model tuning, Capabilities, Retrieval, Activation & Bindings, Manifest and Effective. Preserve invalid buffers and unknown effective values. Separate package source, host config and reviewed projection. No provider, save or thread for local Build/Test. |
| Voice · RETAIN | `E/components/PersonaVoicePanel.tsx:74–203,211–251` handles discovery, route availability, preset selection and authored settings. A separate voice preview is distinct from local Test. | Preserve enabled, provider, preset, speed, wake word and interruption data. Check provider-list refresh and missing presets for unintended draft changes. Keep unavailable routes honest. |
| Draft and acknowledgments · EXTEND | `E/personaStudioStore.ts:95,630–736,751–783,815–870,965–1075,1109–1138` reads/writes cache, seeds, selected ID, tab and drafts. Confirmed manifests remain session-only. `persistProfile` serializes by ID within the hook, uses the base for v2, preserves absent sections, handles character-only updates and accepts matching replies. | Reuse for RF-05 and RF-09. A fixed local storage key and reset generation do not establish account isolation. Prove account switch, tab races, stale list/write, invalid draft, reset and separate unsaved edits. Keep private inputs and acknowledgments out of persistent cache. |
| HTTP client · EXTEND | `E/personaStudioApi.ts:155,183,237,275,389–477` validates version, identity and responses. GET list/detail, POST create, PATCH update and separate conversation read/select. `F/features/settings/components/MyGuardianPanel.tsx:113–171,264–302` saves via the same hook, applies only deliberately and re-reads. | Keep v1 prompt-only saves, v2 inherited creation, explicit edits and unknown outcomes. An acknowledged write cannot imply activation. RF-09-T08 must compare the reviewed revision before mutation as well as after it. |
| Mount and principal · RETAIN | `G/guardian_api.py:267–307,1320–1324` gates the router by posture, core mode and `CODEXIFY_ENABLE_PERSONA_PROFILE_ROUTES`. `G/core/supported_profile.py:51–59` quarantines omitted labels. `G/core/dependencies.py:1142,1274` and `G/routes/persona_profiles.py:20–47` require account session and server-derived scope despite legacy alias names. | `config/supported_profiles/v1-local-core-web-mcp.yaml` omits `persona_profiles`, enables `api_chat`, keeps Command Bus and Memory Vault internal and quarantines IDDB, tools, flows, voice and exports. `v1-whooshd-deepseek-web.yaml:50–95` enables profile routes but still quarantines IDDB. A visible client path cannot qualify the backend. RF-02 must specify the permitted isolated witness and no label promotion. |
| Client readers · RETAIN | `F/features/chat/GuardianChat.tsx:2484,2547,3019`, `F/components/persona/layout/GuardianChatWithSidebar.tsx:1003,1933`, `F/lib/liveEventsHub.ts:61` and `F/features/commandCenter/commandCenterObservability.ts:820` observe state, switch events and trace labels. | Do not promote an ID, an emitted event or a label to proof of the selected revision or the assistant’s attribution. Use the durable pair and exact result. |

#### Authored state, recovery and historical identity

| Owner and disposition | Path and operation | Preserve, extend or prove |
| --- | --- | --- |
| Manifest · RETAIN | `S/manifest.py:13–176,184–236` separates strict client writes from server revisions. v1 requires an explicit model. v2 discriminates `EXPLICIT` from `INHERIT` using three null projection values for inheritance. | Keep profile identity, name, description, prompt, style, directives, model and sampling fields, optional voice, capabilities and retrieval. Unknown fields are forbidden, strings trimmed and provider normalized. RF-03 needs separate byte-preserving source and a versioned compatibility map. Never encode owner, grant or credential as authored content. |
| Read API · EXTEND | `G/routes/persona_profiles.py:147–169` calls `S/store.py:218–350`. Join owner binding and pointed revision for reads. `get_persona_profile_revision_manifest` validates an exact owned tuple independently of the head. Serialization omits binding. | Reuse owned reads for RF-04-T03 and RF-10. Public list/detail expose current snapshots only in this router. No authorized ancestry, component diff or historical paging API established. Reject missing, cross-account and inconsistent versions. |
| Write API · EXTEND | `G/routes/persona_profiles.py:65–141,170–252` rejects mixed writes. `S/store.py:105–207,353–423,425–562` handles flat compatibility fields, creation, patch, projection, flush, acknowledgment and commit. Owner/user existence and profile-ID uniqueness precede creation. | A supplied expectation is checked under lock. v2 requires it and disallows v1/flat downgrade. v1/legacy can omit it. Preserve conflict, no-op, forbidden authority and suspended-write behavior. Integrate future review and single consumption **before** the existing commit. A second transaction cannot guarantee one spend per revision. |
| Relational custody · EXTEND | `G/db/models.py:5211–5359` defines registry, revision key, manifest, timestamps and binding. Profile deletes cascade to history and binding. User deletes can cascade to bindings. Thread pin checks and composite FK are at 1594–1609. | No storage-level blanket update/delete denial, explicit parent, restore source or full human decision proof identified here. Resolve account erasure, orphan risk and pinned dependencies before RF-04-T01. Preserve unknown legacy authorship. ADR-086 excludes inferred ownership or blanket cleanup. |
| Stable subject · RETAIN | `G/db/models.py:5375,5429,5950,8157` separates Persona, subject, temporal subject binding and memory link. `G/core/persona_subjects.py:49,98,130,155` checks source and account, validates binding history and ensures stable identity in the caller’s transaction. | Keep profile revision, subject and owner distinct. `G/routes/memory_vault.py:780` and `G/services/memory_vault_mutation.py:490` write attribution links only. Never create a new memory owner per revision. |
| Account export · EXTEND | `G/routes/api_exports.py:288–324` requires the authenticated user. `G/core/pgdb.py:6000–6052,6366–6399,6744–6759,6914–6926` scopes registry, all revisions and bindings through the account. `G/services/account_export.py:39–66,155–167,634–703,1769,1887` selects format and validates the archive. | Preserve full recovery independently of portable file export. v3 introduced the three required families. v1/v2 cannot fabricate them. Preserve staged memory and v9–v11 origin/restore restrictions. Confirm supported schema selection and complete ancestry in RF-04-T04/T05 and RF-16-T02. |
| Account restore · EXTEND | `G/routes/migration.py:861–915` delegates to `G/services/account_restore.py:506,2117–2317,2496–2527,3032–3075`. `G/core/pgdb.py:4673–4801` supplies registry, revision and binding writes. Validate IDs, versions, timestamps, account, current pointer and explicit pins before writing. | Existing identical rows may replay, conflicting history must fail. Missing old v3 pin can derive the archived current revision only for the unambiguous owned, non-override case. An explicit null is distinct from absent. The pin preparer clears revisions outside the v3/import schema set. Confirm all version cases, full contiguous ancestry, lineage references and rollback. Do not replay grants or decisions. |
| Schema history · RETAIN | In `G/db/migrations/versions/`, `b7c8d9e0f1a2` creates the profile table, `c3d9e1f4a6b8` adds manifests and binding, `d4e0f2a5b7c9` pins threads and `4f89a1c72e6d` permits inheritance. `e5a9c2f7b4d1` covers subject identity, `f2a6b1c9d704` accepted attribution and `d8f127a9ce60` result evidence. | Drain writers including restore and inspect **all** history before rollback. Any v2 revision needs compatible API, worker, frontend, recovery reader and schema. The `lens_recovery_v1_writes` suspension path in `S/store.py:185–205` yields a 503 for suspended writes. It does not convert history. |
| Other readers · RETAIN | `G/routes/hosted_rooms.py:313–319` reads a profile name by ID for display. `G/hosted_rooms/actor_tokens.py:98` records the display convention. `G/routes/imprint.py:471–490` and `F/features/settings/hooks/useSystemPromptInspector.ts:77–93` inspect selection. `G/routes/chat.py:4829–4850` can fill debug fields from a live resolution. None is an execution witness. `G/cognition/identity_resolution.py:93,152` resolves separate Persona and Imprint inputs. | Review caller authorization and rendered fields before expanding disclosure. A name, identity hint or guest token cannot authorize package access. No hosted-room expansion is in scope. |

#### Selection, execution and result evidence

| Owner and disposition | Path and operation | Preserve, extend or prove |
| --- | --- | --- |
| Canonical activation · ADAPT | `G/routes/chat.py:606–625,3444–3505,5962–6046` binds authenticated principal, owned thread and an account/attempt idempotency key to a durable command. `_OwnedLensSwitchTarget` rejects revisionless setters. The handler distinguishes blocked, pending, failed and verified applied outcomes. | Preserve 202 as pending and re-read the exact pair. RF-07-T08 needs atomic comparison with the reviewed target and prior pair, including same-attempt conflicts, revoked/rebound ownership and concurrent selection. A client-supplied arbitrary revision must never become the pin. |
| Other switches · ADAPT | `G/routes/chat.py:3369–3441,3469–3567,5515–5549` expose profile read and PATCH aliases. `F/features/chat/GuardianChat.tsx:2611–2705,3790,4473` invokes a generic switch with a thread/profile key and refreshes. `G/routes/flows.py:211–268` calls `S/resolver.py:611–629` for revisionless flow overrides. | Guard both PATCH paths and catalog/override collision behavior. A deterministic chat key lacks reviewed revision and distinct per-selection attempt. Preserve legacy behavior and never permit a parallel package switch. Stop before any newly required change to a file outside that node. |
| Selection storage · ADAPT | `S/resolver.py:414–462,515–610,631–670` consults owned latest on switch, handles catalog and flow precedence and resolves exact historical pairs. `G/core/chat_db.py:140–192` defines the interface. `G/core/pgdb.py:825–973,1007–1097` and `G/core/db.py:1445–1485,1592–1669` read and write pair/override fields. | Both fields change together and revisionless writes clear the pin. The PostgreSQL setter filters by thread ID, with ownership checked earlier. A single two-field write is weaker than owner, prior-pair and head comparison under one lock. Keep the compatibility adapter visible in RF-02 scope review. |
| Admission · EXTEND | `G/core/chat_completion_service.py:1018,1103–1118,1229–1270`, `G/tasks/types.py:739–764,804` and `G/core/db.py:597–720` capture an exact selection, attempt, deadline and source identity. `G/core/chat_persona_attribution.py:26–84` locks through the owner and resolves a valid subject binding where eligible. | Treat invalid pairs and lost prerequisites as admission failures. Retain messages independently of request/turn IDs, lock cleanup and deadline. A saved attempt precedes enqueue. Enqueue, acceptance and completed output are distinct. Preserve legacy null provenance without inventing a witness. |
| Resolution and model · RETAIN | `S/resolver.py:194–244,321–359,554–610` and `S/store.py:312–350` resolve exact historical source with the thread owner. `G/workers/chat_worker.py:1590–1748,1922–1955` handles model choice and projection. | Revisionless accepted selection uses built-ins/environment and overrides, never the mutable account catalog. Preserve ordinary conversation precedence, explicit request checks, inherited nulls, provider availability, multimodal precedence and failure for an unavailable pin. RF-08 must prove switching during queue wait and retry. |
| Assembly · EXTEND | `G/cognition/system_prompt_builder.py:37–84,139–236` and `G/cognition/prompts.py:81–106` put profile guidance in a budgeted scratchpad alongside other inputs. `G/core/chat_completion_service.py:5635–5678,5997–5998,1875–1923` resolves the accepted snapshot, records assembly and verifies dispatch. | The canonical projection is name, prompt, provider, model and temperature plus identity metadata. Style, directives, voice, sampling extras, permissions, tools and retrieval requests confer no new effect. Resolve ordering, truncation/refusal and revision-to-projection evidence at D4. |
| Worker and result · EXTEND | `G/core/chat_persona_attribution.py:87–165` verifies source, pair and message. `G/workers/chat_worker.py:1922,2593–2624,3214–3271` checks deadline, attribution, observed attempt and resets local context. `G/core/pgdb.py:2200,2358–2392` persists qualifying native output. `G/core/db.py:1025–1055` reads the completed witness. | Compare queue, observed projection, assembled content, dispatched attempt and persisted result. A `v1:` witness ties an eligible native result to its request. It does not certify every component, a model’s interpretation, all producers or a UI indication. Use RF-08-T04 and RF-16-T04 for adversarial and restart evidence. |

#### Mutation, consent, credentials and optional transport

| Owner and disposition | Path and operation | Preserve, extend or prove |
| --- | --- | --- |
| Guardian commands · RETAIN | `G/command_bus/manifest.py:23,75` discovers commands. `permission_profiles.py:71` and `invoke.py:66,109,163,191,308` in that directory check actor, subject, task, Project, command and replay as applicable. `redaction_policy.py:37–54` handles canonical arguments, hashes and redaction. `store.py:29–185,267` stores runs/events, with memory fallback. | Reuse subject-scoped durable receipts and current policy. Reject non-durable decisions, changed arguments on replay and uncertain outcomes. Distinguish route visibility, permission and proof of applied state. A tool event cannot authorize a profile append. |
| Tool review · ADAPT | `G/runtime/tools/registry.py:216` declares the switch. `G/tools/policy.py:17–24,73–130` specifically permits the controlled profile operation and path aliases in this policy layer. `G/tools/approval_tokens.py:36,97–136,201–236` binds actor, tool, arguments, policy, audience and time. `F/features/chat/components/GuardianThreadApprovalRail.tsx:24,91–128` renders generic review. | Do not extend the switch exception to commits. Reuse visual review patterns and argument validation. No single transaction tying an exact base/diff, one-use owner decision, revision append and replay outcome is established here. RF-07 and RF-11 need one mutation authority for manual, imported, restored and assisted content. |
| Grants · ADAPT | `G/core/capability_tokens.py:8–40` defines account scope and `CapabilityFamily.PERSONA_PROFILE`. `capability_issuance.py:214`, `capability_grants.py:149,257` and `capability_policy.py:282,350–394` issue, filter and evaluate tier rights. `G/extensions/resolver.py:39–75,153` intersects registered active bindings with owner/Project/profile inputs. | Entitlement and plugin availability lack a demonstrated component-specific spending right. RF-13 must prove bounded grant issuance, stale-policy denial, revocation under race, expiry and atomic usage accounting. No delegated access to private identity, selection, restoration, grant edits or Git. |
| IDDB consent · ADAPT | `G/routes/iddb.py:13,32,44–105` and `G/services/iddb_settings_service.py:140,170,291–354` scope settings and explicit automatic-memory consent to the account. Consent ignores the shared default and checks actor equality. `G/protocol_tokens.py:197` owns its state. | Never reinterpret automatic collection, memory mode, Recall or tier status as a Familiar request. RF-12 needs a purpose-bound, revocable request with deadline, recipient, permissible sources and an independent portable text review. |
| Evidence collection · RETAIN | `G/services/memory_vault_read.py:287,328,380` reads a scoped projection. `G/cognition/prompts.py:119–157,315` formats eligible facts/context. `G/services/imprint_proposal_service.py:190–270` computes a candidate from an Imprint snapshot. `G/routes/imprint.py:283` is a separate proposal surface. | Keep source eligibility, modeling exclusions, current Project ceiling and identity separate. ADR-114 policy persistence is inactive for ordinary dispatch at this base. Check authorization at retrieval and use. Keep raw context, references and identifying metadata out of authored bytes, logs and Git. Prove refusal and omission with private synthetic canaries. |
| Repository authority · RETAIN | `G/core/repository_authority.py:205,327,500,561,614` resolves managed directory, validates Git root, checks ownership, creates and resolves a Project binding. `G/core/repository_containment.py:60,71` checks sensitive paths and contained regular-file reads. | The onboarding contract’s older gap wording predates these helpers. Neither discovery, a Project association nor contained-file reading grants writes. RF-14 needs per-operation authority, safe subtree writes, expected base and content checks, isolated staging, failure cleanup and a no-Git path. |
| Connector and secret custody · RETAIN | `G/connections/github/credentials.py:28,49,76,112,132` handles owned configuration, validation, disconnect and status. `service.py:51–111,144,196` in that directory scopes read requests. `G/core/secret_broker.py:39–55` is environment-backed. `G/agents/execution_credentials.py:63,172,198,218,251` concerns invocation-scoped coding credentials. | GitHub Knowledge reads, a web login, the development checkout and coding leases confer no product sync permission. RF-15 needs a separate target, ref, action, identity continuity and revocation model. Refuse changed base and reconcile uncertain publication by exact readback. Only an independently authorized disposable remote could qualify this. |
| End-to-end support · UNKNOWN | No demonstrated source path here joins lossless package intake, component editing, review, revision, active execution, export, scoped delegation and conditional Git publication. | RF-16 must qualify each affirmative and refusal case on a source-matched isolated stack. RF-17 requires an independent replay and explicit final acceptance. No enabled lane is inferred. |

#### Canonical vocabularies and execution gates

- **Wire values.** `docs/architecture/canonical-token-philosophy.md` §§3–4 and `runtime-protocol-token-contract.md` govern token ownership. Preserve `guardian/protocol_tokens.py` for shared acceptance, terminal, event, approval and consent values and `frontend/src/contracts/runtimeTokens.ts` for client projections. Use the existing manifest discriminator and model intent in `S/manifest.py` and `E/personaStudioApi.ts`. Any approved new domain term belongs beside its typed owner. Shared public changes require backend and frontend parity checks first. No new vocabulary added.
- **Permission values.** Account grants belong to `guardian/core/capability_tokens.py`. Proposal scope, install and activation enums remain in `guardian/extensions/tokens.py:8–125`. Do not treat extension lifecycle values or the five inventory dispositions as new Familiar wire values.
- **Presentation.** Follow `docs/dev/ARTIFACT1—UI-Token-Constitution.md:38–59,175–195,261–269` and ADR-064. Matched actual LFS content to the pointers for `design-system/codexify.tokens.json` (17,810 bytes), `design-system/codexify.tokens.schema.json` (14,951) and `docs/axis-node/source-manifest.json` (13,247). The generator’s sorted compact JSON digest `c95f1174a19716c7d6109600926e87fc4c5d2e1ae2c3adb47917a3531a486b71` matches `frontend/src/theme/generated/codexifyTokens.ts:2`. Keep generated tokens, CSS variables, frames, material and focus semantics. No theme replacement.
- **Execution.** The four contracts in `docs/architecture/` are `campaign-engine-contract.md`, `campaign-control-plane-contract.md`, `execution-ledger-gate-artifacts-contract.md` and `campaign-runner-intention-packet-contract.md`. `guardian/agents/execution_ledger_tokens.py:11–55` and `execution_ledger_contracts.py:49,100,168,235,317` define criteria and gates. `execution_ledger_store.py:37–189` persists work-order metadata. `campaign_runner_store.py:211–312,321–487,542–669` separates goals, campaigns, continuation approval/revocation and attempts. `campaign_continuation_authority.py:23–75` separates promotion and retry/dispatch permissions. These are source observations only. No live Guardian ledger was claimed or populated.
- **Dispatch.** `codex_runner/runner.py:816–841,2212,2333` checks Campaign dependencies and uses task ordering/prior successes. It cannot supply accepted predecessor proof or the RF-02 human decision. No full run, generated alternative state or new execution lane. The sequential artifact and attributable review govern recovery at this level.

### Witness inventory and remaining proof

Checked each explicitly named pytest, Vitest and Playwright file in the 75 frozen check lists against both Git trees and the earlier-or-same-node creation order. The inventory contains **57 existing files and 32 proposed files**. The listed future names do not imply that tests already exist or pass. Directory-wide checks also cover `tests/architecture`, `tests/evidence_packets` and the editor feature. Refer to each frozen command for exact selection, type checks and environment.

| Directory | Existing files | Files required from later work |
| --- | --- | --- |
| `codex_runner/tests/` | `test_campaign_task_lane_schema.py`, `test_intention_packet_prompting.py` | — |
| `frontend/src/contracts/__tests__/` | `runtimeTokens.test.ts` | — |
| `frontend/src/features/chat/__tests__/` | `GuardianChat.test.tsx`, `GuardianThreadApprovalRail.test.tsx` | — |
| `frontend/src/features/personaStudio/__tests__/` | `PersonaStudioPage.persistence.test.tsx`, `PersonaStudioPage.render-safety.test.tsx`, `PersonaStudioPage.test.tsx`, `PersonaStudioShell.test.tsx`, `PersonaStudioTwoPaneLayout.test.tsx`, `persona-studio-effective-config-preview-boundary.test.tsx`, `persona-studio-permission-retrieval-preview-boundary.test.tsx`, `persona-studio-profile-draft-validation-boundary.test.tsx`, `persona-studio-route-navigation-boundary.test.tsx`, `personaStudioApi.test.ts`, `personaStudioConfigurator.test.ts`, `personaStudioStore.persistence.test.tsx` | `FamiliarAuthoring.test.tsx`, `FamiliarComponentEditor.test.tsx`, `FamiliarDelegation.test.tsx`, `FamiliarExplorer.test.tsx`, `FamiliarHistory.test.tsx`, `FamiliarIntake.test.tsx`, `FamiliarPersonalization.test.tsx`, `FamiliarReview.test.tsx`, `FamiliarSync.test.tsx` |
| `frontend/src/features/settings/components/__tests__/` | `MyGuardianPanel.test.tsx` | — |
| `frontend/src/tests/playwright/` | — | `familiar-chat.spec.ts`, `familiar-studio.spec.ts`, `familiar-sync.spec.ts` |
| `guardian/tests/core/` | `test_pgdb_account_export.py` | — |
| `guardian/tests/` | `test_persona_profile_runtime.py`, `test_persona_profiles.py` | — |
| `tests/agents/` | `test_execution_ledger_store.py` | — |
| `tests/architecture/` | `test_published_migration_head_claim.py` | — |
| `tests/codex_runner/` | `test_runner_v2.py` | — |
| `tests/cognition/` | `test_system_profile_resolver.py` | `test_familiar_archive.py`, `test_familiar_authoring.py`, `test_familiar_diff.py`, `test_familiar_package.py`, `test_familiar_portability.py` |
| `tests/command_bus/` | `test_invoke_permission_profile_enforcement.py`, `test_manifest.py` | — |
| `tests/connections/` | `test_github_connection.py`, `test_github_read_adapter.py` | — |
| `tests/contracts/` | `test_capability_tokens.py`, `test_execution_ledger_tokens.py`, `test_protocol_tokens.py` | — |
| `tests/core/` | `test_chat_completion_service.py`, `test_chat_completion_service_tool_loop.py`, `test_chat_persona_attribution.py`, `test_chat_tool_exposure.py`, `test_persona_subjects.py`, `test_prompts_personal_facts.py`, `test_repository_authority.py` | — |
| `tests/db/` | `test_chat_result_persona_corroboration.py` | — |
| `tests/identity/` | `test_capability_grants_contract.py`, `test_capability_issuance_contract.py`, `test_capability_policy_contract.py` | — |
| `tests/integration/` | — | `test_familiar_authority.py`, `test_familiar_chat.py`, `test_familiar_portability.py`, `test_familiar_recovery.py`, `test_familiar_sync.py` |
| `tests/migration/` | `test_inherited_lens_model_projection.py`, `test_persona_profile_manifest_binding_migration.py`, `test_persona_subject_identity_migration.py`, `test_thread_persona_profile_revision_migration.py` | `test_familiar_decisions.py`, `test_familiar_delegation.py`, `test_familiar_revision_custody.py` |
| `tests/routes/` | `test_account_restore.py`, `test_chat_profile_state.py`, `test_command_bus_phase1_invoke.py`, `test_iddb_settings_routes.py` | — |
| `tests/services/` | `test_account_export_persona_profiles.py`, `test_iddb_settings_scoping.py`, `test_memory_vault_read_projection.py` | `test_familiar_approval.py`, `test_familiar_autopilot.py`, `test_familiar_commit.py`, `test_familiar_git.py`, `test_familiar_personalization.py`, `test_familiar_proposals.py`, `test_familiar_remote.py` |
| `tests/tasks/` | `test_chat_completion_profile_snapshot.py` | — |
| `tests/` | `test_persona_prompt_wiring.py` | — |
| `tests/workers/` | `test_chat_worker_persona_corroboration.py` | — |

The following are additional trace points and negative cases from source inspection. The only test executed for RF-01 is the migration publication check.

| Boundary | Existing positive and negative examples | Missing proof to retain |
| --- | --- | --- |
| Route and UI | `tests/core/test_supported_profile.py:374–401` and `test_supported_profile_quarantine.py:1215–1268` in the same directory check admission, disabled routes, 401 and 404. The editor tests cover form, navigation, persistence, rendering and local previews. | RF-05-T02/T03, RF-09 and RF-16-T06/T07 need cross-account drafts, all original controls, keyboard, responsive frame, drop/chooser parity, conflicting edits, no implicit calls and actual mounted recovery. |
| Registry and SQL | `guardian/tests/test_persona_profiles.py:140,246,328,413` covers account scope, broad fields, unknown input and revision preconditions. Migration suites cover zero/single/multiple owners and `test_inherited_lens_model_projection.py:22,111` covers downgrade and concurrent editors. | RF-04 and RF-05 require empty and populated PostgreSQL upgrades, legacy compatibility, direct mutation refusal, conflicting appends and account-lifecycle protection. |
| Backup and portability | `tests/services/test_account_export_persona_profiles.py:400,496,510,529,540,646,680,710,736,889` covers complete history, invalid owner/version/pin, ambiguous old pins, conflicts and PostgreSQL pin recovery. | RF-06 and RF-16-T01/T02 require independent byte/meaning checks, duplicate and unsafe input refusal, mixed schemas, transaction rollback, verified re-export, restart and no revived authority. |
| Activation and admission | `tests/routes/test_chat_profile_state.py:75–203`, `tests/cognition/test_system_profile_resolver.py:124–194` and `tests/core/test_chat_completion_attempt_persistence.py:137–180` cover pin/reselect, foreign/unavailable source, caller revision denial, missing durable store, commit before queue and failed publication. | RF-07-T08 and RF-16-T04 require races against both reviewed head and prior thread pin, alternate route parity and exact readback. Test older queued and explicit no-profile cases separately. |
| Dispatch and result | `guardian/tests/workers/test_chat_worker_provider_resolution.py:357,392,458` covers retries and unavailable revisions. `tests/workers/test_chat_worker_persona_corroboration.py:48,117–171` and `tests/db/test_chat_result_persona_corroboration.py:118,136` test altered resolution, historical unknown, witness reuse and replay. `scripts/proofs/chat_result_persona_corroboration.py` is an existing proof harness. | RF-08 and RF-16-T04 must verify model precedence, prompt content, accepted deadline, restart, revocation and one attributable persisted message on the actual stack. ADR-082’s isolated 2026-12-02 proof is historical. |
| Authority and privacy | Command, grant, consent, memory, repository and GitHub tests above constrain the adjacent owners. `tests/routes/test_imprint_proposal_routes.py`, `tests/services/test_imprint_proposal_service.py` and `tests/routes/test_command_bus_readback_ownership.py` cover related proposals and receipt access. | RF-07, RF-11–15 and RF-16-T03/T05/T07/T08 need decline, withdrawal, stale grant, single consumption, contention, malicious or private bytes, failure isolation, no-Git, scoped external target and verified remote outcome. A mock cannot close the external gate. |

**Unproved at this gate.** No live route, browser, database upgrade, archive restore, provider, Git sync or production test. No broader support claim. If an isolated eligible mount, dual-session database, trusted worker, independent reviewer or authorized disposable external target is unavailable, the corresponding future gate stays open.

### Decisions reserved for RF-02

**HUMAN_DECISION_REQUIRED.** All nine entries below remain open. These are recommendations for review, without ratification, authority to draft an ADR or a new task. Decision owner for each is the named human operator under the Axis collaboration protocol. Each entry identifies the responsible implementation area. The operator must identify the decider and reviewer, record time and revision, choose a disposition for each item, cite effective authority and define the exact permitted actions and limits. No consent is inferred from a default, an operator key or acceptance of the plan.

The authority list follows the [frozen ratification register](https://github.com/Resonant-Jones/Codexify/blob/cb91310494a2e0184d26485391960284c2d5303e/docs/Campaign/cx-familiar-studio.md#ratification-register). ADR numbers below resolve under `docs/architecture/adr/` at the accepted revision. The 32 governing records were accepted there. ADR-092 states partial implementation and ADR-112 states implementation pending at that revision. ADR-112’s later amendment is scoped as described above. Proposed ADRs 022, 036, 037, 039, 050 and 062 confer no authority. For each row the cited line or symbol and controlling rule have **high** confidence. The proposed engineering choice is **medium** confidence where unqualified. Any unproved enforcement remains **unknown**.

#### D1 · Execution and human proof

**Owner** — development operator and independent proof reviewer. **Applies to** RF-01 closeout and every later task. **Proposed classification** — Aligned with existing ADR(s) 020, 028, 066, 068, 100 and 105.

ADR-028 §1 and ADR-100 §§1–10 keep work-order identity, approvals, terminal evidence, reauthorization and promotion separate. ADR-105 lines 27–46 requires canonical account-admin provenance for Guardian’s human continuation authority. `guardian/agents/execution_ledger_contracts.py:235,317` and `campaign_continuation_authority.py:23–75` are the contract anchors. Confirm the exact working base, accepted RF-01 hash and proof reviewer. Retain single-task Level 0 while the supervised path is unqualified. A separately proven supervised lifecycle can replace direct operation subject to its existing gates. Decide scope, budgets, expiry, retry limits and whether any later dispatch is allowed. No automatic dispatch, retries, spend or promotion can be derived from this receipt.

#### D2 · Package grammar, projection and compatibility

**Owner** — Persona Profile and package contract maintainers. **Applies to** RF-03, RF-05, RF-06 and RF-14-T01. **Proposed classification** — Aligned with existing ADR(s) 005, 058, 081, 082 and 086 for custody. Requires new ADR if widening accepted schema or projection authority.

Use ADR-082 §§“Canonical authored object” and “Accepted extension”, `S/manifest.py:120–184` and the pinned specification §§2, 4–9 and 16–17. Choose the format, allowed container and roles, 00 handling, license, install and manifest precedence from the package table. Prefer incomplete inert drafts and strict valid export. Decide whether unsupported content is retained inertly or rejected, never silently discarded. Specify file count, depth, compressed and expanded size, per-entry limits, expansion ratio, parser limits, encoding, duplicate/case normalization and unsupported-version policy. Prefer an additive, version-discriminated host representation preserving raw files separately from normalized fields. Ratify host identity/name/description and prompt mapping, presence vs null, edit ownership, and explicit conflict reporting. Never infer voice hardware, model rights, memory settings or capabilities from prose.

#### D3 · Migration base, immutable custody and recovery

**Owner** — persistence, migrations and account recovery. **Applies to** RF-04, RF-05, RF-07-T02/T05/T07, RF-10, RF-13-T01 and RF-16-T02. **Proposed classification** — Aligned with existing ADR(s) 082, 084 and 086 for the aggregate. Requires new ADR if introducing new retention or deletion authority.

Choose the integration base explicitly from the graph comparison. Prefer a reviewed mainline reconciliation, preserving the Recall revert and structured content work. Recheck new head, supported readers, actual database lineage and affected paths before any migration. A changed scope or meaning requires reacceptance. `G/db/models.py:5274–5359` and `docs/architecture/account-export-restore-contract.md:90–98,365–367,554–581` support owned history and recovery but leave conflicts between immutability, cascades and erasure. Decide database enforcement, who may erase and when, treatment of pinned references and retained evidence, same-profile earlier parent/source constraints, actor/rationale/digest format, unknown legacy provenance, archive version, forward recovery and refusal of lossy downgrade. Prefer restoration by append with both parent and source, never pointer rewind or replay of authority.

#### D4 · Guardian guidance, activation and execution

**Owner** — profile resolver, command, completion and worker maintainers. **Applies to** RF-07-T08, RF-08, RF-09-T08 and RF-16-T04. **Proposed classification** — Aligned with existing ADR(s) 001, 003, 058, 082, 087, 091, 112 and 114 for exact selection and attribution. Requires new ADR for projection beyond the accepted boundary unless an existing effective record explicitly covers it.

Preserve `docs/architecture/identity-precedence-contract.md:31–47,163–202`, ADR-082 lines 423–442, `G/routes/chat.py:5962–6046` and `G/core/pgdb.py:1052–1076`. Decide whether reviewed roles compile into the existing prompt or require new fields. Fix the role allowlist, precedence of 05, delimiters, token/byte caps and refusal if required guidance cannot fit. Prefer explicit refusal over silent removal of boundaries. Require server-side comparison of the reviewed owned head and previous thread pair in one authorized write, guarding both aliases and retries. Define accepted reference and observed-result evidence under the original deadline, live ownership, Project policy and model precedence. No installation files, credential references, private identity data or imported directives can override Guardian.

#### D5 · Proposal, approval, commit and Autopilot

**Owner** — Guardian command, capability, account and revision owners. **Applies to** RF-07-T01–T07, RF-10, RF-11, RF-13 and RF-16-T03/T07. **Proposed classification** — Requires new ADR for uncovered decision and delegation custody. ADRs 010, 024, 061, 092, 093, 094 and 105 govern the adjacent boundaries.

`G/tools/approval_tokens.py:109–136,201–236` and `G/core/capability_tokens.py:8–40` supply different, narrower rights. Ratify the storage and retirement of proposals, exact target or pre-creation identity, authenticated owner, creator/author/approver distinctions, immutable diff and base, rationale, purpose-specific expiration, withdrawal, idempotency, lock ordering and one transaction for consumption plus append. Require an exact completed retry to return its recorded outcome. Select per-use review or an explicit, default-off bounded grant for eligible revisions only. Define component/operation allowlists, change size, spend, use and time ceilings, issuer, revocation order, denial history and post-restore handling. A grant cannot expand itself or include restoration, activation, identity reads, authority changes or Git.

#### D6 · Lens Editor and conversational authoring

**Owner** — Lens Editor, My Guardian and Chat maintainers. **Applies to** RF-02-T02, RF-09–11, RF-12-T04, RF-13-T05, RF-14-T05, RF-15-T04 and mounted proof. **Proposed classification** — Aligned with existing ADR(s) 058, 064 and 082 for identity and material. Explicit design contract change required.

`docs/architecture/persona-studio.md:17–38,90–106` and `docs/architecture/design/persona-studio-design-contract.md:37–94,146–187` bind a local editor. Choose an explicitly invoked assisted surface within the existing frames alongside direct Chat review, preserving local Build/Test, or defer and reaccept a narrower scope. Prefer one shared proposal/review view bound to the same server operation, visible authorship and private-source warnings, a deliberate separate activation control and three visible states for draft, saved head and conversation pin. Set account-switch cache policy and accessible navigation constraints. RF-02-T02 permits only its listed three product documents and receipt. Any wider contract change needs separate authority.

#### D7 · IDDB and portable wording

**Owner** — memory governance, Project policy and authoring maintainers. **Applies to** RF-12 and RF-16-T03/T05/T07. **Proposed classification** — Requires new ADR for request-specific personalization unless an effective existing record supplies that purpose. Adjacent ADRs 004, 013, 016, 058, 084, 112 and 114 remain binding.

`docs/iddb_policy_v1.md` and `docs/guardian/iddb_policy_v1.md` are byte-identical at the base. Sections 1–3 and `G/services/iddb_settings_service.py:291–354` distinguish memory and consent. Decide which eligible categories, recipients, review states and models can participate, for which account/Project/profile/request, and for how long. Prefer per-request opt-in, checks before retrieval and delivery, withdrawal on context change, minimal derivation and an independent decision on portable wording. Specify evidence retention, redaction and disposal after denial, expiry or revocation. Keep ordinary authoring available without consent. A blocked source cannot be recovered through broader context.

#### D8 · Optional local and remote Git

**Owner** — Project binding, Connections and credential custodians. **Applies to** RF-14, RF-15 and RF-16-T05/T08. **Proposed classification** — Requires new ADR for uncovered local write or remote publish rights. Preserve ADRs 065, 071, 075, 081, 092, 094 and 112.

`G/core/repository_authority.py:614` and `G/connections/github/service.py:51–111` establish different boundaries. Decide local subtree, supported operations, clean/dirty handling, change preview, checked base/ref update and recovery from partial effects. Separately define permitted transport, host/repository/ref/path, direction, non-bearing credential reference, audience, revocation, object closure, opt-out and readback after a lost reply. Prefer distinct explicit local, fetch and publish decisions with no initial traffic. Incoming bytes re-enter untrusted review. Never force-update or make Git canonical. An independently authorized disposable external target and proof owner are still needed. Without them external qualification stays open.

#### D9 · Qualification and release ceiling

**Owner** — human operator and independent qualification reviewer. **Applies to** every module, especially RF-16 and RF-17. **Proposed classification** — Aligned with existing ADR(s) 069. Retain HOLD.

`docs/architecture/00-current-state.md:17–25`, `G/core/supported_profile.py:51–59` and the profile manifests require environment-specific evidence. Confirm the isolated source-matched host, approved active routes, synthetic identities, temporary PostgreSQL, worker/queue, authorized inference identity, independent reviewer and finite release criteria. A different profile may be used only within approved posture. A required posture edit would need new scope. Freeze product output after RF-15, proof inputs after RF-16, then require independent replay and final human acceptance. Deployment, release, merge and further publication require their own authority.

**Decision record needed.** Bind the RF-01 proof outcome to the reported commit and evidence. Supply an attributable determination for D1–D9, including exact base and limits. For any new or superseding decision, supply the approved record and exact path through the governing process, plus any reaccepted scope. A rejection, deferral, missing record or conflicting disposition leaves RF-02 blocked. Do not assign numbers or create its receipt in advance.

### Validation and disposition

**Discovery evidence.** These are the executor’s results for RF-01. They describe the inventory and leave the human decision open.

| Criterion | Result | Evidence |
| --- | --- | --- |
| Reconcile accepted source, upstream, recovery and target directories | passed | Four single-head graphs, 194 paths across 39 directories, 17 changed inputs with downstream IDs, plus cross-cutting differences. No base or schema change. |
| Confirm both reference identities and their distinct use | passed | Two live IDs, original PNG bytes, dimensions, digests and inspected controls in [Sources and registration](#sources-and-registration). |
| Trace one Lens and identify the owners of reads, writes, checks and permissions | passed | [Seven source steps](#synthetic-lens-trace), [31 reuse entries](#implementation-reuse-matrix), canonical token owners and [89 named test paths](#witness-inventory-and-remaining-proof). Runtime proof remains open. |
| Reconcile protocol and prepare every decision for review | passed | [Package conflicts](#package-evidence) and [D1–D9](#decisions-reserved-for-rf-02) map the register to revisions, source anchors, confidence, owners, tasks and proposed dispositions. No decision taken. |
| Keep work inside the authorized boundary | passed | Only this RF-01 artifact. No affected product symbol, schema, contract, token, Campaign or RF-02 artifact. |

**Checks.** The exact six commands are in [Checks to Run](#checks-to-run). Executed from the repository root on the accepted base. Both initial porcelain checks were clean. The pre-validation porcelain check showed only this new receipt. No required command skipped.

1. `git rev-parse HEAD` returned the accepted `cb91310494a2e0184d26485391960284c2d5303e`.
2. `git ls-files --error-unmatch` with the listed arguments found all 19 tracked paths.
3. `python -m pytest -q tests/architecture/test_published_migration_head_claim.py` passed its one test, `test_current_phase_publishes_the_resolved_migration_head_and_count`. It verified one source head and the published count. Pytest reported an unset default asyncio fixture loop scope as a deprecation warning.
4. `make PYTHON=python3 docs` passed document validation and the diagram freshness check.
5. `git diff --check` exited zero. The new receipt was untracked here. The host Git block checks its staged content separately.
6. `git status --short` listed only `?? docs/tasks/TASK_2026_12_21_001_reconcile_familiar_inventory.md`.

**ADR impact and documentation.** No ADR impact from this discovery receipt. It records existing evidence and proposals without amending accepted meaning. RF-02-T02 depends on the actual decisions and explicit document authority. Verified product documentation remains assigned to RF-17-T02. Keep release on HOLD.

**Closeout.** One local receipt commit. The exact commit, tree, receipt digest and clean-tree result belong in the external RF-01-T01 mapping to avoid self-reference. The [review issue](https://linear.app/resonant-constructs/issue/RES-68) mirrors the evidence. Record an attributable decision against those hashes outside the frozen Campaign. The executor’s disposition is `proof_pending`. RF-02-T01 remains blocked on accepted predecessor proof and explicit human ratification. No later dispatch, publication, deployment or release is authorized by this record.
