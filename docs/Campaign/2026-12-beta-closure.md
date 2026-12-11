# Codexify Beta Closure Campaign

**CX-CAMP-BETA-CLOSURE-2026-12** · 11 December 2026 · Architecture-impact planning · **Release HOLD**

| Division | Decision | Exit |
| --- | --- | --- |
| [BETA-00](#beta-00--scope-and-evidence-reconciliation) | What exactly will ship? | Accepted operation list, dependencies and owners |
| [BETA-01](#beta-01--runtime-and-continuity-closure) | Can people trust the workspace? | Success, isolation and recovery observed |
| [BETA-02](#beta-02--connectors-and-governed-work) | Can Guardian do the promised work? | Each advertised operation verified through its authorized path |
| [BETA-03](#beta-03--integrated-product-qualification) | Can people finish realistic tasks? | Ten integrated scenarios accepted |
| [BETA-04](#beta-04--final-release-qualification) | Is the distributed build qualified? | Current evidence and explicit human GO |

## What counts as finished

A non-developer can start Codexify, choose an authorized inference provider, gather
attributed evidence, produce and reopen a useful document, approve a specific
external action, verify its outcome and resume the same work later. Another account
cannot see or use that work or its credentials. Failure, interruption and provider
changes preserve the transcript and leave a comprehensible recovery path.

### Operator decision · One provider-neutral workspace

**Codexify is local-capable.** On December 11, Resonant Jones superseded
local-first product positioning and the mandatory local inference default.
Users choose an eligible provider independently of where Codexify runs.
Cloud inference is an ordinary choice. External connectors are ordinary workspace
capabilities with their own explicit grants. No provider selection activates a
connector or authorizes disclosure of workspace data.

| First-class option | Inference executes on | Credential custody target |
| --- | --- | --- |
| Local inference | User's hardware | User-managed runtime and any endpoint credential |
| OpenAI | Provider cloud | User-owned credential or authorized managed entitlement |
| MiniMax | Provider cloud | User-owned credential or authorized managed entitlement |
| DeepSeek | Provider cloud | User-owned credential or authorized managed entitlement |

Resolve three independent questions for each operation.

1. **Application deployment** identifies where the workspace services run and
   how the client reaches them. Hosting supplies no inference preference or grant.
2. **Inference execution** identifies the selected provider, endpoint, model
   and required capabilities. A locally hosted workspace can use a cloud model.
   A remotely hosted workspace can use user hardware only through a reachable,
   authorized route. Neither combination implies a new supported deployment.
3. **Data and credential custody** identifies who owns the records, where they
   persist, which content may cross which boundary, and who can use the
   credential. Changing models preserves the user's account, projects, threads,
   artifacts, continuity and export/restore rights. Keep secrets out of exports,
   prompts and receipts. Reauthorize credentials after transfer.

**Evidence class** · `documented-contract` for the selected product direction.
The [current release record](../architecture/00-current-state.md) and ADR-069
still bind shipped support to local-only Compose. This campaign changes the
target. It grants no new supported route. All four options require qualification
under the revised contract before the intended Beta can ship.

Resonant Jones owns product selection and the final decision. Axis steers scope
and task specifications. Mica / Codex execute separately approved work. Independent
review checks evidence against the stated claim. Astra, persistent execution and
Campaign Runner are optional execution resources. This document grants no execution,
spend, deployment, credential, external communication or release authority.
The divisions below reference existing work. They create no second queue, registry,
issue set, runner manifest or automatic gate transitions.

### Scope limits

- Day one includes ordinary account-owned conversation, durable tasks, supported
  document ingestion and retrieval, user-directed resumption, saved artifacts,
  the integrations below and the minimum governed operations needed for the ten
  scenarios. Interactive engineering is desirable. Repository inspection requires
  no code edits, branch operations or autonomous engineering.
- Park MiniMax subscription OAuth, general BYOS expansion, a marketplace, dedicated
  web-provider configuration, long-tail first-party exposure, unrestricted coding,
  comprehensive browser automation, Hermes-inspired architecture and model-specific
  infrastructure. Preserve all adapters. Specialized entries can surface later on
  demand or through plugins. Whether Web remains a separate settings category is open.
- Private Preview, hosted ingress, native clients, voice, federation, full mailbox
  management and the broader memory and widget programs retain separate decisions.
  A shared defect affecting a required workflow remains in scope. Existing release
  obligations survive these exclusions until changed by their governing authority.

## BETA-00 · Scope and evidence reconciliation

### G00 · Reconcile the sources

The source comparison below records the initial planning pass, before campaign
commit `723545a7b`. This doctrine review starts at that commit. The earlier
19-commit difference is historical.

The December 9 Axis/Mica Orientation Receipt in this chat supplies the starting
inventory at `891e83264`. Its recommendation to freeze immediately is superseded
**for this proposed product sequence** by BETA-03 before BETA-04. Earlier diagnostic
runs still pin their inputs. No tracked replacement orientation or existing campaign
owning this complete baseline was found in the inspected local and upstream trees.

| Observation on December 11 | Consequence |
| --- | --- |
| Local `main` at `891e83264c43d24fc1ce3ff10723e315d8ba2480` had unrelated untracked files. Remote `main` matched `origin/main` at `757d7a4d0e39662cc78f13565e2f50b5b1d03ddb`. There were 19 local-only and 32 upstream-only commits. | No common candidate selected. Use clean, freshly identified upstream source for NX-0. Reconcile desired local work through its owners before freezing. This inventory describes local source unless stated otherwise. |
| Both release records say HOLD. The November 28 header predates some entries. The local record names `d8f127a9ce60` (159 revisions), upstream names `7be58bd22104` (164). | These are published source claims. Verify the chosen graph, baked migration source and actual PostgreSQL revision separately. Neither value identifies the serving Preview. |
| The committed [registry](../qualification/registry.json) reports 105 changed launcher paths and 358 stock paths locally, 111 and 367 upstream. Both have zero current surfaces. | These are snapshot counts. Regenerate and check the projection on the eventual integrated tree under the [registry rules](../qualification/README.md). Refreshing counts cannot qualify a run. |
| The release record cites a full green Guardian CI sample at `d1f5e677e` and two different failures in [GuardianChat.turn-lock-lifecycle.test.tsx](../../frontend/src/features/chat/__tests__/GuardianChat.turn-lock-lifecycle.test.tsx) at `e9eb0cae8` and `2bddad1136`. | Current repeatability is unknown. Reconcile the boundary validator work at `a24f7c4cc` against [tests/architecture/test_beta_release_boundary.py](../../tests/architecture/test_beta_release_boundary.py) before duplicating it. Resolve or explicitly quarantine the flake and review at least two candidate CI runs. CI and runtime verdicts remain independent. |

The [ADR index](../architecture/adr/adr-index.md), [architecture map](../architecture/README.md)
and [operations protocol](../architecture/agent-protocol-operations.md) govern
interpretation after current state. Use accepted contracts for authority, the
specific code and dated evidence for behavior, then older task packets for intent.
The [constitutional preflight](../architecture/codexify-constitutional-heuristic.md)
applies to each follow-up. Guardian derives the account, grants and attempt from
authenticated, durable state. Model suggestions, catalog entries, remote content,
browser fingerprints and queue IDs are evidence only. The authorized account owns
the artifact and transcript. Persist scoped results and redacted receipts in the
owning system. Check external effects at the destination and local results by
independent readback. An agent's completion statement cannot close a gate.

### Evidence carried forward

Use `proven-live-runtime` only for a directly observed behavior in the named
environment, `proven-test` for an executed test recorded in a receipt,
`proven-code-path` for inspected implementation, `documented-contract` for rules,
`working-theory` for an inference, `aspirational` for an unimplemented target and
`unknown` for missing evidence. A test filename identifies coverage to inspect.
It carries no pass verdict. Support classification and run verdict are separate.

All four historical runs below concern the local `v1-local-core-web-mcp` profile.
Their observed checks are `proven-live-runtime` only at the cited revisions.

| Registry surface and receipt | Exact evaluated revision | Reusable finding and limit |
| --- | --- | --- |
| [Supported Compose, Sep 22](../qualification/runs/2026-09-22-supported-compose-current-tip.md) | `5da79431fa059b7da80688380550cf29d4854b18` | HOLD. The unavailable explicit model check failed. Preserve the negative control. |
| [Source-matched launcher, Nov 3](../qualification/runs/2026-11-03-supported-compose-69ef035a.md) | `69ef035a4320724b9a53279d2fabd6bac0c6e98f` | PASS, stale. Explicit rejection before execution, durable chat, attributed retrieval, browser events and restart. Launcher only. |
| [Stock Compose, Nov 5](../qualification/runs/2026-11-05-supported-compose-stock-456da46b8.md) | `456da46b8a0549ea1d2bd440971f7477efa1669b` | FAIL. Embedding dimension mismatch broke retrieval. Browser evidence incomplete. Preserve the failure. |
| [Stock Compose, Nov 5 rerun](../qualification/runs/2026-11-05-supported-compose-stock-844b35599ed6.md) | `844b35599ed67123ed7e6434bb4a302728ef52b2` | PASS, stale. Stock migration readback, health, local chat, retrieval, browser, events and restart. No launcher or cloud qualification. |
| [Release-readiness gates v3](../qualification/rubrics/release-readiness-gates.md) and [Onboarding and People v2](../qualification/rubrics/onboarding-and-people.md) | No evaluated revision for either | HOLD for each. No registered run, zero recorded human testers. Rubrics are `documented-contract`. Results are `unknown`. |

### G01 · Provider policy and implementation dependencies

Use the same Guardian decision for all four providers. Start with the user's
explicit choice or previously saved preference. Intersect it with deployment
restrictions, account permissions, source disclosure policy, effective model
capabilities, credential or entitlement scope and current availability. Apply
these checks to discovery, execution, retries and continuations as appropriate.
Revalidate the accepted binding before dispatch. A missing choice prompts
selection. A denied, unavailable or incompatible route explains the limitation
and preserves the work. Never silently change the provider or explicit model.

A managed route must resolve a named custodian and a grant for the invoking
account and purpose, with revocation and applicable funding limits. No credential
pooling, implicit operator key, cross-account fallback or provider-owned workspace
state. Record the effective provider, model, authorization source class and
outcome without secret material. Tools, vision, streaming and offline support
may differ by provider and model. Publish and verify each advertised capability.

Users can restrict individual external operations or disable external access.
The stricter applicable restriction wins. A local model can work with a separately
permitted connector. A cloud model can be authorized while connectors remain
blocked. Offline, preserve work available on the device and allow only reachable,
permitted capabilities. Explain unavailable dependencies and require a fresh
authorization check before any later dispatch. Never turn loss of connectivity
into a provider switch or a deferred external send. A remote workspace may
itself be unreachable offline.

#### Contract and configuration changes to plan

| Current authority or implementation | Required follow-through after approval |
| --- | --- |
| [ADR-069](../architecture/adr/069-codexify-beta-runtime-support-boundary.md) defines Beta as local-first and names a local-only default. | **Amend the definition, supported envelope, provider exclusions and profile relationship** to distinguish the four selected options from their qualification status. Preserve release classes and promotion rules. A change to class meanings would require a new ADR. |
| [ADR-052](../architecture/adr/ADR-052-whooshd-deepseek-dual-provider-startup-profile.md), [ADR-074](../architecture/adr/074-tester-provider-model-configuration-authority.md) and ADR-110 govern particular startup, Tester, Preview and voice choices. | Retain those scoped choices. Amend their local-primary, roster or allowlist clauses only if changing the deployments they govern. The [dual-provider manifest](../../config/supported_profiles/v1-whooshd-deepseek-web.yaml) and [friends-and-family manifest](../../config/supported_profiles/v1-friends-family-web.yaml) have different defaults. Neither defines the general Beta. |
| ADR-061 and [ADR-093](../architecture/adr/093-native-execution-channel-and-inference-routing-contract.md) separate capability, route, model, placement and funding. ADR-092 and [ADR-094](../architecture/adr/094-account-scoped-execution-credential-authority.md) govern credential purpose and execution authority. | Retain these boundaries. Specify the ordinary-chat application of account-bound user and managed grants explicitly. Extend or supplement ADR-094 if existing execution scope does not cover it. A coding-worker binding cannot establish chat authority. |
| [ADR-016](../architecture/adr/016-continuity-governance-surface-contract.md#imported-sources-and-permitted-use), ADR-084 and ADR-112 constrain sensitive content. | Preserve approved-local processing for restricted imports, derived facts and mixed context, including retries. Withhold restricted input and explain the limitation on an incompatible route. Any relaxation needs separate human amendments and proof. Retain ADR-005 account mode independently of provider switching. |
| Proposed ADR-039, ADR-040, ADR-062 and ADR-101, the [capability plan](../architecture/provider-capability-contract.md) and [model-chain policy](../architecture/model-chain-workflows-and-cloud-escalation-policy.md) | Reconcile assumptions about topology, provider precedence, cloud escalation and local-only readiness before adoption. Keep explicit disclosure controls. Align [bootstrap readiness](../../contracts/bootstrap/readiness.v1.json) with the selected route. Core readiness may precede inference readiness. |
| [Configuration and operations](../architecture/config-and-ops.md#provider-governance-and-beta-operator-workflow), [providers](../architecture/providers.md), [settings](../../guardian/core/config.py), [environment template](../../.env.example) and [Compose](../../docker-compose.yml) | Current defaults select `local`, disable cloud, enable local-only mode and leave egress empty. Compose also sets `VITE_DEFAULT_LLM_PROVIDER` to local. Reconcile setup, UI, backend and worker selection together. Respect existing explicit choices and offline restrictions on upgrade. Fresh setup must permit any eligible first choice without requiring a local daemon or granting cloud access automatically. |
| [Profile validator](../../guardian/core/supported_profile.py) compares the active manifest's expected values. [Provider registry](../../guardian/core/provider_registry.py) uses distinct discovery strategies, treats local as authorized at the provider level and sets `release_hold` on profile mismatch **or** cloud-capable configuration. | Define a binding profile contract for allowed choices, independent from the active choice. Preserve strict validation of restricted configurations. Detect policy drift without treating permitted cloud configuration as failure. Keep runtime diagnostics separate from human release HOLD. Align catalog, health, router, workers and ADR-095 inspection. |
| [Egress guard](../../guardian/core/egress.py), [external transport policy](../../guardian/connectors/external_transport_policy.py), Connections and Command Bus | Preserve fail-closed local-only, target allowlist and cloud checks until approved replacements exist. Specify independent inference and connector grants, including destination and payload restrictions. No blanket access, wildcard expansion or bypass through setup, probes or retries. |

### G01–G04 · Decisions and exit

| Gate | Owner and bounded deliverable | Acceptance still needed |
| --- | --- | --- |
| G00 | Release engineering compares the two source identities, runs and owners above. | Resolve candidate lineage before relying on a common tree. Keep prior failures visible. |
| G01 | Product authority freezes the capability list and minimum operations in BETA-02, including exact write target, repository source, provider combinations and auth choices. | Provider neutrality and all four providers are selected. Confirm operation minima, permitted credential paths and distribution configurations under the decision below. No silent substitution or removal. |
| G02 | Guardian, Connections and provider owners use the inventory below to distinguish route, auth, dispatch, result and display. | Confirm the same mounts and policies on the selected source, including any separately reviewed branch work. |
| G03 | Runtime and integration owners classify each unresolved item as missing implementation, missing authority, missing evidence or separately governed. | Attach an owner, a bounded remedy and a proof to each required gap. Escalate conflicts to the contract owner. |
| G04 | Axis and independent reviewer check the dependency order below against the existing graphs. | Accept dependencies and unresolved decisions explicitly before advancing affected work. No downstream implementation is approved here. |

Exit when every required outcome has an accepted owner, operation boundary,
evidence class and completion path. Unresolved authority or a disputed dependency
keeps the affected gate open. This plan is the input to that review.

## Existing work and ownership

| Existing source | Evidence to reuse | Remaining obligation and disposition |
| --- | --- | --- |
| [January retrieval](CAMPAIGN_2026_01_20_LOOP_CLOSURE_RAG.md), [core loop](CAMPAIGN_2026_01_23_CORE_LOOP_ROADMAP.md), [auth defaults](CAMPAIGN_2026_02_06_LOOP_INTEGRITY_AUTH_AND_DEFAULTS.md), [environment plan](CAMPAIGN_2026_02_06_LOOP_INTEGRITY_PLAN_ENV_AND_VALIDATION.md) | The retrieval packet marks its original loop complete. The other planning records describe embeddings, generation, auth parity and deployment checks. Current acceptance from those records is `unknown`. | Reuse positive and negative cases in G00–05 of BETA-01. Observe a saved artifact and a scoped retrieval today. These records do not authorize historical memory exposure, graph writes or image generation. |
| [Beta1 Core Stability](CAMPAIGN_BETA1_CORE_STABILITY.md), [March 11 sweep](CAMPAIGN_2026_03_11_BETA_STABILIZATION_SWEEP.md), [BS packets](../tasks/BETA_STABILIZATION/), [March 24 stabilization](CAMPAIGN_2026_03_24_BETA_STABILIZATION.md) | Narrow parser mapping, six regression packets and eight stabilization tasks. The March 24 tracker is unchecked. Individual acceptance is `unknown`. | Carry terminal lock, transcript, retrieval, health, project/thread lifecycle and selected-provider failure cases into BETA-01. Reopen only demonstrated defects. Other vendor and runner work stays deferred. |
| [Guardian Maturity map](guardian-maturity/01-campaign-map.md), [dependencies](guardian-maturity/02-domain-dependency-graph.md), [proof gates](guardian-maturity/03-proof-gates.md) | The map's blanket planned status predates the [C00 health recheck](guardian-maturity/campaigns/C00-truth-gate/proof-pack.md), [C11 route audit](guardian-maturity/campaigns/C11-guardian-api-route-audit/proof-pack.md) and [C02 chat evidence](guardian-maturity/campaigns/C02-chat-runtime-state/proof-pack.md). The first two record scoped go decisions. C02 distinguishes an orphan signal from UI receipt. | BETA-01 owns fresh authenticated terminal, recovery and UI proof. Reuse C01 diagnostics and C12–14 session, SSE and frontend criteria where applicable. Current completion of those packets is `unknown`. |
| [Post-C07 selection](guardian-maturity/wave-4-selection-after-c07.md) | C03–08 are recorded closed within their own scopes, including C05 observability, C06 read-only workspace and C08 local model identity. C04 was bounded invocation validation. | Reuse these contracts. The later C09 Pi/Coder selection and C10/11 labels differ from the earlier map. Keep their execution work separate. No delegation dependency for ordinary Beta work. |
| [Workspace Baseline Convergence](workspace-baseline-convergence/README.md), [capability ledger](workspace-baseline-convergence/capability-ledger.md), [frozen NX graph](workspace-baseline-convergence/2026-08-21-next-phase-execution-graph.md) | G0 sweep frozen. [NX-1 startup](../architecture/proofs/2026-08-23-current-tip-nx1-startup-boundary-proof.md) at `7aae18074` cleared the earlier memory import problem but blocked on configuration. Later Compose passes are dated evidence. | Reuse G1–7 for runtime, attempt reconstruction, authority, guarded work, recovery, legibility and revalidation. No current NX-1 or NX-2 through NX-11 acceptance established. Preserve the graph below, including its write and approval prerequisites. |
| [Provider state ledger](CAMPAIGN_2026_02_17_INFERENCE_PROVIDER_STATE_LEDGER.md) and [inference budget coverage](../Plans/2026-11-14-inference-budget-coverage.md) | Tasks 001–007 define state, catalog, probes, routing, telemetry, optional UI and regression work. Current code has provider paths. The default-off ledger is no spend guarantee. | BETA-01 G04/G06 and BETA-02 G00 need actual model, credential source class, failure and egress evidence. Funding and enforcement require a separate decision before any funded claim. |
| [Public launch security](CAMPAIGN_2026_10_19_PUBLIC_LAUNCH_SECURITY.md) | W1–4 identify event, cancel, session and operator boundaries. Branch findings are dated. | Prove owner and foreign-account behavior for Beta. Hosted perimeter, production storage and public ingress remain separately gated. |
| [Import transfer](../tasks/imports/2026-11-16-bounded-account-import-file-transport.md), [recovery follow-up](../tasks/import-review-followup-20261118.md), [R4](../architecture/proofs/2026-09-23-natural-account-import-recall-proof-r4.md), [October synthetic run](../architecture/proofs/2026-10-09-synthetic-account-import-recall-qualification.md) | R4 at `25a0c9a48` used synthetic bytes through real browser/Compose and stopped after embedding. At `82971cc92` provisional integration proved synthetic materialization only. | BETA-01 G02/G03 requires real export, interrupted transfer and recovery, correct placement, recall and foreign denial. Neither receipt satisfies release gate 7. |
| [Continuity sequence](../architecture/README.md#guardian-recall-temporal-recollection-and-imprint_zero), [01C/D](../architecture/proofs/2026-11-30-recall-01cd-integration.md), [01E-R1](../architecture/proofs/2026-12-02-imported-origin-integration.md), [01F repair](../architecture/proofs/2026-12-02-retrospective-classification-repair.md) | Stage 0 ratified. Stages 1A/B, accepted intent, shared-worker isolation and new import provenance have bounded evidence. Retrospective classification review at `b27aee3cb` covers a synthetic prefix repair. | Stage 1 remains open on coverage, legacy provenance and positive authorization. Beta needs permitted owner recall and ordinary resumption. Resolve eligibility before gate 7. Preview separately requires Stage 2, Stage 2B, selected imports and later governance and lifecycle proofs. |
| [UMS graph](unified-memory-store/README.md), [personal facts](personal-facts-guardrails-campaign-index.md), [G01B-Q1](../architecture/proofs/2026-12-04-chat-result-persona-corroboration.md) | UMS-11 closure and UMS-12 packet disagree on authorization. No UMS-12 pass inferred. Q1 at `27e8eaa49` proved Persona linkage, mismatch refusal and replay on isolated local inference with synthetic inputs. | Preserve consent, portability, erasure and account controls. Resolve UMS status in its owner program before dependent work. Full automated learning and Persona expansion stay separate. Q1 cannot qualify queued Compose. |
| [Email campaign](codexify-email-agent-native-campaign-index.md), [Connections contract](../architecture/connections-control-plane.md) | ADR-047 accepted the domain boundary. The proposed campaign's earlier ADR task needs reconciliation. No full user-mail execution receipt established. | Reuse 01–07 authority and custody prerequisites, 15–19 drafting, immutable approval, send, reconciliation and failure handling. Resolve upstream dependencies explicitly before extracting a send-only slice. Broader inbox, staging and cutover remain with that campaign. |
| [Temporal integrity](CAMPAIGN_2026_02_08_TEMPORAL_MEMORY_INTEGRITY.md), [accepted Persona](../architecture/proofs/2026-12-04-chat-persona-attribution-custody.md) and [People runtime](../architecture/proofs/2026-09-01-people-messaging-runtime-qualification-proof.md) | Preserve import order and attribution. People recorded a bounded runtime PASS starting at `15be16bc2` on `v1-friends-family-web` with qualification accounts. | Check truthful ordering in ordinary resumption and preserve accepted-turn identity. The People run cannot satisfy the independent human gate. Broader delegation and Temporal Recollection remain separate. |
| [Campaign Engine closure](campaign-engine-supervised-usability-closure.md) | CE-L1/L2 record supervised single-task execution and evaluation. | Leave CE-L3–L5 progression with the engine owner. Its proof cannot advance any product gate. |
| [Desktop workspace](desktop-browser-workspace-2026-12-07/CAMPAIGN_DESIGN.md), [B02 receipt](../architecture/proofs/browser-host/2026-12-08-b02-entrypoint-qualification.md) | B02 at `3a4bd04e4` stopped before Electron launch on missing npm. Independent UX audit artifact and tested build are `unknown` in this checkout. | Keep B03 dependencies with Desktop. BETA-03 uses ordinary WebUI and may reuse identified UX findings as test hypotheses. No Browser Host dependency. |

## BETA-01 · Runtime and continuity closure

Each row is required. Its owner accepts only evidence naming the source, profile,
observed success and failure paths. Prior PASS results constrain regression work.
Repeat changed or uncovered behavior and reserve release verdicts for BETA-04.

| Gate and implementation owner | Starting evidence | Required exit observation |
| --- | --- | --- |
| G00 · Identity and sessions, [guardian/core/dependencies.py](../../guardian/core/dependencies.py), [guardian/core/session_store.py](../../guardian/core/session_store.py), [guardian/core/task_event_access.py](../../guardian/core/task_event_access.py) | `proven-code-path`, [shared-worker controls](../architecture/proofs/2026-11-29-shared-worker-account-isolation.md) partial at `8971c2c1e` | Own read/cancel/events succeed. Foreign account, stale session, logout and reassigned or replayed work cannot read, cancel, dispatch or inherit a secret. Exercise two genuine account scopes, record where single-user mode cannot supply them. |
| G01 · Chat and WebUI, [guardian/core/chat_completion_service.py](../../guardian/core/chat_completion_service.py), [guardian/workers/chat_worker.py](../../guardian/workers/chat_worker.py), [frontend/src/features/chat/GuardianChat.tsx](../../frontend/src/features/chat/GuardianChat.tsx) | Dated Compose `proven-live-runtime`, [chat contract](../architecture/chat-runtime-contract.md) | Trace new thread and follow-up from authored message to accepted attempt, queue, claim, provider, terminal state, canonical message and rendered readback. Cancel, timeout, duplicate submit and late events leave one honest outcome and release the lock. |
| G02 · Persistence and recovery, [guardian/core/pgdb.py](../../guardian/core/pgdb.py), [guardian/db/models.py](../../guardian/db/models.py), [guardian/queue/turn_lock.py](../../guardian/queue/turn_lock.py) | Dated restart `proven-live-runtime`, wider lifecycle `unknown` | Interrupt before and after external success. Reopen after worker/backend restart, reconnect two event consumers and compare task, transcript, artifact and receipt. No loss or duplicate effect. Prove supported project/thread lifecycle, export/restore and retention limits under the [account contract](../architecture/account-export-restore-contract.md). Decide outbox retention without losing resume. |
| G03 · Documents and imports, [guardian/routes/documents.py](../../guardian/routes/documents.py), [guardian/workers/document_embed_worker.py](../../guardian/workers/document_embed_worker.py), [guardian/services/openai_account_import.py](../../guardian/services/openai_account_import.py), [guardian/core/openai_import_routing.py](../../guardian/core/openai_import_routing.py), [guardian/core/account_history_recall.py](../../guardian/core/account_history_recall.py) | Earlier ingestion `proven-live-runtime`, routing and transfer `proven-code-path` | Save, reopen, ingest, embed, retrieve with message-level `retrieval_provenance`, exclude foreign sources and recover or visibly fail abandoned embeddings. Obtain dated **separate findings** for selection fingerprint and retained legacy job recovery, source-bound grouped Project vs ungrouped General placement and unresolved refusal. Trace a natural export to the same recalled row. |
| G04 · Router and model inventory, [guardian/core/provider_registry.py](../../guardian/core/provider_registry.py), [guardian/core/ai_router.py](../../guardian/core/ai_router.py) | Bounded local `proven-live-runtime`, cloud paths below | Reject unavailable explicit models before provider execution, distinguish warming, offline and denied, prove no silent fallback. Close the existing image obligation with a real vision-capable turn, verified input and inaccessible private-image refusal. The default profile selects no vision model. Resolve profile eligibility first. |
| G05 · Operations, [docker-compose.yml](../../docker-compose.yml), [backend/scripts/docker/run_migrator.py](../../backend/scripts/docker/run_migrator.py) | Both startup passes stale | Rehearse frozen-lockfile frontend installation, clean start and upgrade, verify immutable image and mounted source, database head and stale-image refusal. Demonstrate recoverability by restoring isolated data and comparing owned records and required media. |
| G06 · Diagnostics, [guardian/guardian_api.py](../../guardian/guardian_api.py), [guardian/command_bus/tool_turn_observability.py](../../guardian/command_bus/tool_turn_observability.py) | Scoped C00/C05/C06/C08 evidence | Compare health, model inventory, queue age/depth, worker heartbeat, command outcomes, persisted state and browser against independent observations. Make degraded, pending, interrupted and unknown states distinguishable without leaking credentials. |

BETA-01 G00 and startup prerequisites precede shared work. G01 feeds G02 and G03.
G04 can use independent provider fixtures once identity and configuration are
settled. G06 reconciles all six. Exit requires traceable successes, denials and
recovery for the selected workspace and resolution of the three outstanding
release receipts (transfer recovery, routing and image input).

## BETA-02 · Connectors and governed work

The matrix separates observed operations from proposed acceptance examples.
**BETA-00 G01 scope recommendation** is discovery and attributed reads for all three
Knowledge systems, plus one approved GitHub sandbox issue creation as the minimum
external update. This follows NX-7. Notion and Docs writes, editing an existing
record and remote GitHub file access require explicit operation and scope decisions.
If the owner requires any of them, name the operation and its proof before G01
of BETA-00 closes. No current read grant confers a write. No intended integration
has a current end-to-end Beta receipt in the registry.

### G00 · Inference

The [local profile](../../config/supported_profiles/v1-local-core-web-mcp.yaml)
requires `LLM_PROVIDER=local`, `CODEXIFY_LOCAL_ONLY_MODE=true`,
`ALLOW_CLOUD_PROVIDERS=false` and empty provider egress. The Guardian chat worker
and completion service pass selected inference to [guardian/core/ai_router.py](../../guardian/core/ai_router.py).
The functions and settings below are source evidence. Configuration presence
does not establish account ownership. Resolve the authorized credential for each
invocation and retry. No pooling, borrowing another account's key or implicit
operator fallback. Distinguish subscription, API key and funding route.

| Provider | Operation, auth and implementation | Evidence and nearest test | Minimum qualification and gap |
| --- | --- | --- | --- |
| Local | Ordinary text and streaming via configured local gateway, `LOCAL_BASE_URL`, `LOCAL_API_KEY`, advertised model and [guardian/providers/whooshd_control_plane.py](../../guardian/providers/whooshd_control_plane.py) | `proven-live-runtime` at the two November passes only. [tests/core/test_ai_router.py](../../tests/core/test_ai_router.py), [tests/providers/test_whooshd_endpoint_health_semantics.py](../../tests/providers/test_whooshd_endpoint_health_semantics.py) | Start without cloud credentials, complete and reopen a thread, reject an absent model with zero inference POSTs. Refresh both startup paths. |
| OpenAI | Text via `call_openai` and compatible chat transport, `OPENAI_API_KEY`. Registry and [guardian/providers/openai_adapter.py](../../guardian/providers/openai_adapter.py) are distinct from actual router invocation. | `proven-code-path`. [tests/core/test_ai_router.py](../../tests/core/test_ai_router.py), [tests/core/test_supported_profile_provider.py](../../tests/core/test_supported_profile_provider.py), [tests/core/test_chat_completion_service_image_routing.py](../../tests/core/test_chat_completion_service_image_routing.py) | Approved credential or entitlement and model, one persisted response, revoked-key denial, no substitution. Prove actual endpoint/model and an explicit switch to another eligible route. ChatGPT sign-in conveys no API grant. |
| MiniMax | `call_minimax`, `MINIMAX_API_KEY`, `MINIMAX_API_BASE` and explicit `MINIMAX_API_FLAVOR` (Anthropic or OpenAI-compatible). Related [guardian/providers/minimax_adapter.py](../../guardian/providers/minimax_adapter.py). | `proven-code-path`. [guardian/tests/test_minimax_provider.py](../../guardian/tests/test_minimax_provider.py) and router failure cases in [tests/core/test_ai_router.py](../../tests/core/test_ai_router.py) | Select and record one approved API flavor, complete a turn, surface missing key, transport and provider errors. Test each advertised flavor. Subscription OAuth parked. |
| DeepSeek | `call_deepseek`, `DEEPSEEK_API_KEY`, [guardian/providers/deepseek_adapter.py](../../guardian/providers/deepseek_adapter.py) builds and normalizes native tool exchanges. ADR-052 is a separate deployment posture. | `proven-code-path` for chat, [bounded transport comparison](../architecture/proofs/2026-08-10-deepseek-whooshd-tool-turn-convergence-proof.md) at starting revision `14f9699e1` is `proven-test` only. [tests/providers/test_deepseek_adapter.py](../../tests/providers/test_deepseek_adapter.py) | Prove selected text inference, denial on revoked authorization and a permitted read if advertised. Preview and normalization evidence leave Beta execution unproven. |

Every row requires approved configuration, credential custody, applicable egress
policy and actual execution proof. The API settings above describe existing code.
Managed entitlements remain unproven until separately authorized and exercised. Specify which provider/workflow pairs
support tools. Exercise each advertised pair and a truthful unsupported case.
Provider portability means preservation of state, with explicit capability changes.

### G01 · Knowledge

[guardian/guardian_api.py](../../guardian/guardian_api.py) controls registration. The local profile enables
`connections`, `notion_knowledge` and `google_drive_knowledge`. Setup for the
latter two is internal. GitHub Knowledge labels are absent and default-off.
Legacy `connectors` and `google_connect` are quarantined. Check effective mounts,
feature flags and runtime grants independently.

[Read pilot](../architecture/proofs/2026-11-13-knowledge-pilot-local-candidate.md)
and [OAuth integration](../architecture/proofs/2026-11-13-knowledge-oauth-pilot.md)
give `proven-test` evidence for local candidates (pilot base `a01a34005`, OAuth
integration based on `663d14990`, disposable PostgreSQL). No live provider or
shared-worker grant follows. [guardian/connections/knowledge_oauth.py](../../guardian/connections/knowledge_oauth.py) and
[guardian/connections/oauth_store.py](../../guardian/connections/oauth_store.py) gate opt-in account flows with
`CODEXIFY_ENABLE_KNOWLEDGE_OAUTH`, provider app registration and encrypted
server custody. Local disconnect must invalidate pending use. Provider revocation
is a separate observation. See [tests/connections/test_knowledge_oauth_flow.py](../../tests/connections/test_knowledge_oauth_flow.py).

| Connection | Current operations, ownership and auth | Evidence and test anchors | Minimum proof and missing path |
| --- | --- | --- | --- |
| Notion | [guardian/connections/notion/router.py](../../guardian/connections/notion/router.py), [guardian/connections/notion/service.py](../../guardian/connections/notion/service.py), [guardian/connections/notion/credentials.py](../../guardian/connections/notion/credentials.py) implement bounded page search and selected block-text read. Account integration token or opt-in browser OAuth with read-only page selection. | Pilot `proven-test`. [tests/connections/test_notion_connection.py](../../tests/connections/test_notion_connection.py), [tests/connections/test_notion_read_bounds.py](../../tests/connections/test_notion_read_bounds.py) | Find an authorized project brief, open it, cite page identity and content, reject an unshared page and reread after disconnect. Prove supported Guardian dispatch. Legacy export grants no edit authority. |
| Google Drive / Docs | [guardian/connections/google_drive/router.py](../../guardian/connections/google_drive/router.py), [guardian/connections/google_drive/service.py](../../guardian/connections/google_drive/service.py), [guardian/connections/google_drive/oauth.py](../../guardian/connections/google_drive/oauth.py). Node OAuth client ID, secret and redirect, browser consent, per-user encrypted grants for `drive.metadata.readonly` and `documents.readonly`. Drive metadata search and native Doc text read. | `proven-code-path`. [tests/connections/test_google_drive_connection.py](../../tests/connections/test_google_drive_connection.py). Live Guardian receipt `unknown`. | Search by title, select the right Doc among duplicates, quote with ID/link, deny revoked access and unsupported types. Absent from the chat pilot. Needs approved tool projection, invocation and return. No blanket file access. |
| GitHub | [guardian/connections/github/router.py](../../guardian/connections/github/router.py), [guardian/connections/github/service.py](../../guardian/connections/github/service.py), [guardian/connections/github/credentials.py](../../guardian/connections/github/credentials.py). Fine-grained read token or GitHub App user OAuth with explicit installation and 1–20 selected repositories. Bounded issue/PR phrase search and body read only. | Pilot `proven-test`. [tests/connections/test_github_connection.py](../../tests/connections/test_github_connection.py), [tests/connections/test_github_read_adapter.py](../../tests/connections/test_github_read_adapter.py). | Read a selected issue with repository and number, deny another repository. Require `CODEXIFY_ENABLE_GITHUB_KNOWLEDGE_ROUTES` and approved posture. Code, diff, comment and write access are outside the pilot. NX-7 needs a distinct authorized write and independent readback. |

### G02 · Messaging

[guardian/connections/catalog.py](../../guardian/connections/catalog.py) marks Slack and Discord partial with no
execution capabilities. [guardian/channels/router.py](../../guardian/channels/router.py) handles inbound replies.
An adapter's `send_message` return can contain an ID while `send` returns no
durable outcome. No production Guardian outbound mount or live delivery receipt
was established. Require an immutable approved sender, destination and content,
per-account authority, rejection without side effects, expiry, deduplication and
reconciliation after an ambiguous timeout. Show only the highest observed state
(drafted, approved, accepted, independently observed, failed or unknown).

| Channel | Current owner and authentication | Evidence and tests | Smallest live proof required |
| --- | --- | --- | --- |
| Slack | [guardian/channels/adapters/slack.py](../../guardian/channels/adapters/slack.py) posts to `chat.postMessage` using server `GUARDIAN_SLACK_BOT_TOKEN` and channel. | `proven-code-path`. [guardian/tests/channels/test_slack_adapter.py](../../guardian/tests/channels/test_slack_adapter.py), [guardian/tests/channels/test_channel_router_outbound.py](../../guardian/tests/channels/test_channel_router_outbound.py). | Bind bot workspace and approved channel to the account, send once, match timestamp and destination readback, deny a second channel. |
| Discord | [guardian/channels/adapters/discord.py](../../guardian/channels/adapters/discord.py) posts text to a fixed secret `GUARDIAN_DISCORD_WEBHOOK_URL`. The URL determines the destination. | `proven-code-path`. [guardian/tests/channels/test_discord_adapter.py](../../guardian/tests/channels/test_discord_adapter.py). | Bind webhook and account, verify one post in a controlled channel. An empty success response cannot supply a message ID. Require independent verification and truthful uncertainty. |
| Email | Catalog placeholder. ADR-047 and the Email index own routing identity and mailbox policy. Google Workspace is proposed. Sender consent, authentication scheme and send scope remain undecided. | `documented-contract`. User-mail adapter, send tests and live receipt `unknown`. Security mail is a separate purpose. | Resolve owned sender and provider authorization, approve one draft, reconcile provider ID and Sent copy, verify controlled recipient receipt and surface rejection. Block until implementation, tests and recovery evidence exist. |

### G03–G05 · Research, extensibility and presentation

| Gate | Existing boundary and evidence | Required closure |
| --- | --- | --- |
| G03 · Web | Chat calls [guardian/web/remote_recall.py](../../guardian/web/remote_recall.py), [guardian/web/groq_search_adapter.py](../../guardian/web/groq_search_adapter.py) and [guardian/web/evidence_gate.py](../../guardian/web/evidence_gate.py). `REMOTE_RECALL_ENABLED`, provider selection, `GROQ_WEB_SEARCH_ENABLED`, `GROQ_API_KEY` and egress policy bound the Groq path. `proven-code-path`. [tests/web/test_remote_recall_policy.py](../../tests/web/test_remote_recall_policy.py), [tests/web/test_groq_search_adapter_contract.py](../../tests/web/test_groq_search_adapter_contract.py), [tests/web/test_web_evidence_gate.py](../../tests/web/test_web_evidence_gate.py). | Provide managed search, retrieve underlying evidence, synthesize and link checkable sources. Prove two current sources and a blocked or insufficient result. Search snippets alone cannot prove source retrieval. Select managed credential/funding policy and demonstrate a self-managed substitution under the [adapter contract](../architecture/web-search-provider-adapter-contract.md). No second live backend established. Treat page instructions as untrusted. |
| G04 · MCP | [Memory adapter](../architecture/mcp-memory-adapter-v1.md), [guardian/mcp_memory/server.py](../../guardian/mcp_memory/server.py), [guardian/mcp_memory/client.py](../../guardian/mcp_memory/client.py), [guardian/mcp_memory/config.py](../../guardian/mcp_memory/config.py) expose a local read-only stdio server calling loopback Guardian via `CODEXIFY_MCP_API_KEY` or Guardian key. `proven-test` for bounded adapter behavior, see [tests/mcp/test_stdio.py](../../tests/mcp/test_stdio.py), [tests/mcp/test_client.py](../../tests/mcp/test_client.py). | Outbound Guardian client, external transport, account authentication and invocation receipt are `unknown`. Approve one server and auth method. Authenticate, discover, select one allowlisted read, validate arguments/result, ingest bounded output with provenance, deny an ungranted tool and revoke. No implicit trust, arbitrary server execution or reuse of the local Guardian key. |
| G05 · Connections | [guardian/routes/connections.py](../../guardian/routes/connections.py) projects the authenticated read-only catalog into [frontend/src/features/connectors/connectionCatalog.ts](../../frontend/src/features/connectors/connectionCatalog.ts), [frontend/src/features/connectors/ConnectorConfigModal.tsx](../../frontend/src/features/connectors/ConnectorConfigModal.tsx) and [frontend/src/features/settings/SettingsView.tsx](../../frontend/src/features/settings/SettingsView.tsx). [Round 3](../architecture/proofs/2026-08-18-connections-browser-qa-round-3.md) at `6386231aa` is `proven-live-runtime` for local browser discovery with a contrast finding. [tests/routes/test_connections.py](../../tests/routes/test_connections.py), [frontend/src/features/connectors/__tests__/ConnectionsCatalog.test.tsx](../../frontend/src/features/connectors/__tests__/ConnectionsCatalog.test.tsx). | Curate first-class entries in existing Messaging, Web, Inference and Knowledge categories. Keep search, category filters and installed integrations. Demonstrate an installed account connection, a revoked one and an unavailable adapter. Distinguish visible, configured, authorized, healthy and executable. Retain all unselected implementations internally. Resolve MCP placement without inventing a parallel catalog. |

### G06 · Shared execution before dependent qualification

The worker delegates the turn to the completion service. With
`CODEXIFY_ENABLE_KNOWLEDGE_CHAT_PILOT`, [guardian/connections/chat_pilot.py](../../guardian/connections/chat_pilot.py)
projects only Notion and GitHub search/read for eligible DeepSeek turns.
The local transport requires the configured single owner, local auth and no
Preview. The service rechecks the advertised command and connection, hydrates
arguments and uses the governed invocation boundary in [guardian/command_bus/invoke.py](../../guardian/command_bus/invoke.py).
A second tool decision stops at `tool_turn_limit_reached`. See
[tests/core/test_knowledge_tool_execution.py](../../tests/core/test_knowledge_tool_execution.py), [tests/connections/test_knowledge_chat_pilot.py](../../tests/connections/test_knowledge_chat_pilot.py),
[tests/core/test_chat_completion_service_tool_loop.py](../../tests/core/test_chat_completion_service_tool_loop.py) and
[tests/workers/test_chat_worker_tool_loop.py](../../tests/workers/test_chat_worker_tool_loop.py). The current local-only profile
cannot supply that DeepSeek combination. The [agent contract](../architecture/agent-tool-loop-contract.md)
and [provider contract](../architecture/provider-tool-turn-boundary-contract.md)
reserve the ratified continuation exception for Recall.

Review the separate [private read handoff at 6e113b88d](https://github.com/Resonant-Jones/Codexify/blob/6e113b88df4d5d55e6718c7a9ec27530e35aa343/docs/architecture/accepted-knowledge-chat-integration-handoff.md)
before reimplementing transport. It describes an off-branch account-bound
interface for four reads. It leaves chat integration to the tool-loop owner.
Its presence on that branch establishes neither merged dispatch nor write authority.

1. Trace a single eligible read from authenticated thread, accepted attempt and
   exact command through policy, credential resolution, provider result,
   redacted command run, tool result and persisted final message. Compare
   `messageId`, `requestId`, `taskId`, `toolTurnId` and `commandRunId`.
   Deny forged, mismatched, revoked and stale inputs before egress.
2. Freeze the operation, arguments, target, connection identity, grant version,
   approval and idempotency identity per attempt. Recheck live authority at
   execution and retry. A settings change cannot retarget work. Revocation stops it.
   PostgreSQL owns durable decisions. Redis coordinates delivery.
3. Demonstrate search, user selection and read across explicit turns, preserving
   selected source identity and reauthorizing each operation. This is the minimum
   proposed workflow. If a scenario needs several calls in one turn, stop that
   dependency for an explicit post-NX-11 bounded continuation decision. Define
   budgets, checkpoints, stop reasons and replay proof before changing contracts.
4. For mutations and sends, show the exact sanitized proposal, per-call approval,
   rejection, expiry, cancel, restart, duplicate delivery and uncertain outcome.
   Reconcile at the provider before retry. A successful external effect must have
   a correlated durable receipt, independent readback and source-thread result.
   Never convert enqueue, a timeout or provider acceptance into delivery.

**Exit for BETA-02** requires every selected operation to pass on an approved
distribution configuration through Guardian, including failure, revocation,
cross-account denial and visible outcomes. A missing runtime owner, unsupported
provider combination or unapproved transport keeps the corresponding operation open.

## Dependency order and contract decisions

```mermaid
flowchart TD
  A["BETA-00 · provider-neutral decision"] --> B["Reconcile ADR-069, profiles, NX scope and rubrics"]
  B --> D["Implement authorized selection, custody and enforcement"]
  D --> R["BETA-01 · NX-0 preflight and NX-1 runtime proof"]
  R --> C["Finish BETA-01 · recovery, retrieval and diagnostics"]
  R --> T["BETA-02 G06 · NX-2 read trace, NX-3 authority and shared controls"]
  T --> K["G01 and G02 · scoped reads, approval, writes and delivery"]
  T --> M["G04 · governed external tool"]
  R --> P["G00 and G03 · provider and research qualification"]
  K --> U["G05 · reconcile discovery with executable operations"]
  M --> U
  P --> U
  C --> I["BETA-03 · integrated scenarios and independent review"]
  U --> I
  I --> F["BETA-04 · freeze, requalify, human decision"]
```

Arrows require accepted prerequisite evidence. The graph shows joins, with
the [NX ledger and serialization rules](workspace-baseline-convergence/2026-08-21-next-phase-execution-graph.md)
controlling detailed order. G06 contributes checks throughout that graph.

- The existing NX graph still prescribes a local Compose proof. Obtain the
  graph owner's steering decision before using a broader NX-1 result. Preserve
  its internal order. BETA-00 sets external prerequisites for this campaign.
  A local-only run under the unchanged graph remains evidence for that configuration.
- NX-0 preflight belongs to NX-1. NX-2 identifies the actual GitHub read owner.
  An operator observation or an issue-body read cannot close code inspection.
  NX-3 requires an accepted Connection Definition/Instance decision or explicit
  amendment. ADR-075's taxonomy alone does not satisfy it.
- NX-4A and read-only NX-4B may split after NX-3 with disjoint ownership.
  Join before NX-5 freezes authority. NX-6A durable approval and NX-6B shared
  UI state must converge before NX-7. Preserve the existing sidebar requirement
  or obtain a steering decision. NX-7 proves one approved sandbox issue, NX-8
  injects recovery failures. Reuse the approval and recovery findings for
  messaging only after equivalence review and channel-specific proof.
- After NX-8, NX-9N and NX-9G may run independently before NX-10 onboarding
  and NX-11 revalidation. Map existing adapters to those criteria before
  authoring implementation. No legacy dual writes or competing credential stores.
  A different sequence requires explicit steering from the graph owner.
- Independent provider, research and runtime work can overlap only after their
  identity, routing and policy prerequisites pass. Serialize shared tokens,
  migration history, connection authority, completion service, worker, Command
  Bus, approval/resume state, supported profiles and release claims. Never run a
  heavy proof alongside live Preview on the same constrained host. Follow the
  runbook's Preview pause precondition under separate operator authorization.

### Where later authorization is needed

| Governing source | Decision before a dependent change |
| --- | --- |
| ADR-069 and [product assertions](../knowledge-graph/assertions/codexify-beta-support-posture.v1.json) | Follow the G01 amendment path above. Publish only the combinations selected by humans, implemented in binding profiles, covered by matching evidence and reflected in release truth. Keep Tester and Preview decisions separate. |
| ADR-001 through ADR-005, ADR-081, ADR-087, ADR-089, ADR-091, ADR-092 and [chat state](../architecture/chat-runtime-state-contract.md) | Keep request, message, attempt, user, Project and credential purpose distinct. Preserve deadlines, transcript authority, scoped retrieval and owner checks. Resolve how two-account isolation can be exercised within the approved runtime. |
| ADR-071, ADR-072, [ADR-075](../architecture/adr/075-connections-knowledge-category-and-content-capabilities.md), [ADR-112](../architecture/adr/112-trusted-worker-account-bound-dispatch.md) | Keep one catalog. Reconcile NX-3, new setup exposure, new read tools, grants, mutation semantics and shared dispatch before promotion. ADR-112's trusted Preview reads do not authorize cross-profile writes, arbitrary MCP tools or generic worker authority. |
| ADR-093 and ADR-094 | Distinguish inference, execution, model, funding and credential selection. ADR-094 governs account-scoped execution. Explicitly resolve applicability to ordinary cloud chat and service funding. Ambient worker keys supply no account grant. |
| ADR-047, proposed ADR-021, [web intake](../architecture/web-evidence-intake-gate-contract.md), MCP and tool contracts above | Settle outbound grants, sender custody, approval and delivery semantics. Approve managed research and external MCP trust, authentication, result limits and egress. Resolve new capability vocabulary and any loop-depth change through the contract owners. |
| ADR-016, ADR-084, ADR-112 and ADR-114 | Keep imported source eligibility, consent, Project restrictions and recall distinct from ordinary thread readback. No blanket historical exposure or automatic promotion. Inactive policy persistence confers no live enforcement. |

The release record mentions an unpublished principal-binding proposal (number
113). It is absent from this tree's ADR index and supplies no governing authority.
Confirm the published principal-binding decision before depending on it. Keep
operator-key revocation verification, continuity documentation drift and
Preview-specific operational checks with their existing owners. Escalate any
dependency that affects the approved distribution before acceptance.

No ADR change is made here. If a target cannot fit the accepted contract,
obtain an explicit amendment or new decision and its implementation proof before
claiming it. In particular, an approved operation list must identify which writes
are allowed, the recipient and resource classes, supported auth methods, the
repository source, the managed and self-managed research configurations and
the external MCP transport. Unknown choices block the corresponding proof.

## BETA-03 · Integrated product qualification

All scenarios start **unqualified**. Use a realistic project such as preparing
a release brief from a team's decision log, repository and research. Record the
build, user role, client, profile, model, authorization and assistance. Have an
independent reviewer compare redacted traces and authoritative readbacks with
what the user saw. Verify the negative control as part of each success.

| Scenario and owner | Observable result | Fail or hold when | Required proof surface |
| --- | --- | --- | --- |
| Connected research · Knowledge | Reconcile a Notion decision with a Google Doc and trace each claim back to its source. | A title or snippet substitutes for the selected body, or a revoked source is used. | Browser selections, command IDs, authorized source IDs, excerpts, links and saved answer. |
| Artifact production · Documents | Turn the research into an editable brief, save and reopen it after restart. | Only the chat text exists, content changes unexpectedly or another account can read it. | Document ID, owner, thread link, content comparison and fresh-session readback. See [tests/routes/test_documents_autosave.py](../../tests/routes/test_documents_autosave.py). |
| External update · Connections | Review a proposed follow-up and create one sandbox GitHub issue under NX-7 if accepted as the specimen. | Rejection sends anything, payload changes after approval, replay duplicates or the destination differs. | Approval snapshot, durable run, issue ID, independent repository read and source-thread link. |
| Repository exploration · Repository owner | Explain where a real request is validated and cite the selected revision, file and symbol. | An issue summary substitutes for code, evidence is stale or access crosses a repository boundary. | Bound Project and revision, search and file evidence, cited answer. [guardian/core/repository_search.py](../../guardian/core/repository_search.py) and [tests/routes/test_repository_search_command_bus.py](../../tests/routes/test_repository_search_command_bus.py) cover a separate local path. Resolve local versus remote scope first. |
| Communication · Channels and Email | Deliver a reviewed summary once to each designated Slack, Discord and Email test destination. | Any wrong recipient, duplicate, preapproval send or unsupported claim of delivery occurs. | Per-channel approval, provider receipt, independent destination observation, rejected run and restart trace. |
| Web research · Research | Check a current claim against two sources, explain disagreement and cite both. | Links do not support claims, source content changes authority, or network denial is concealed. | Retrieval times, URLs, evidence decisions, cited answer and blocked-egress trace in each selected configuration. |
| Work resumption · Chat | Leave mid-task, reopen the same thread, document and action state, then continue. | Lost, duplicated or foreign work appears, or a pending effect silently runs again. | Before/after durable IDs, event replay, visible state, provider effect count and second account denial. |
| Provider portability · Routing | Continue one brief across all four providers in a user-chosen order, including a cloud-to-cloud switch. | Silent fallback, credential reuse, context loss, unsupported tool use or dispatch against consent occurs. | Per-turn provider/model evidence, redacted authorization source, stable thread and artifact IDs, failed-switch control. |
| Onboarding · UX and identity | A non-developer chooses an eligible provider and saves a first brief. Include a cloud start with no local inference runtime and an offline local start. | Hidden operator steps or intervention are required for the proposed independent path. | Observed session, assistance level, first result, saved artifact and recovery notes. |
| Progressive disclosure · Settings | Find an integration by category and search, locate installed entries and explain why one is unavailable. | An unavailable item appears executable, search bypasses policy or the user cannot rediscover setup. | UI recording or notes, catalog response, effective grant and disabled-state comparison. |

Exit after all ten are accepted on an integrated build and the independent UX
findings are resolved, bounded or explicitly dispositioned. An unavailable audit leaves no reusable observations. Record fresh observations if prior findings lack
traceable inputs. Only then freeze the release candidate.

## BETA-04 · Final release qualification

### Qualification contract changes required before NX-1

The current launcher and stock rubrics explicitly require local inference, no
cloud credentials and an empty allowlist. The eight-gate rubric names a
local-first runtime and tracks the current local manifest. Version the affected
rubrics and update their tracked paths and proof tooling through separate review.
Retain all original receipts, verdicts, tested revisions, startup distinctions
and freshness labels. Do not reinterpret a historical local PASS as a pass for
another provider. The generated registry remains the sole qualification index.

| Required evidence under the revised rules | Observable pass condition |
| --- | --- |
| Startup and choice | Qualify launcher and stock independently. Exercise each advertised first choice on its supported startup paths. Cloud inference completes without local model provisioning. Local inference works with external access disabled. Missing configuration yields actionable setup with no implicit dispatch. |
| Selection, capability and custody | For each of the four providers and each advertised credential mode, correlate authenticated selection, effective endpoint and model, policy decision, provider observation and durable response. Reject a wrong owner, revoked grant, unsupported capability and unavailable explicit model before inference. No secret material in receipts. |
| Independent restrictions | Demonstrate local inference with an allowed connector, cloud inference with that connector denied, and offline local work with zero external requests. A blocked or disconnected route must preserve state, identify the restriction and avoid substitution. Verify restricted imported context never reaches a disallowed endpoint. |
| Continuity and portability | Switch providers, interrupt and resume, then export and restore permitted account data. Compare transcript, document ownership, source provenance and task outcomes. A second account cannot reuse credentials or read results. |
| Integrated and human gates | Retain all eight checks on one frozen revision and instance. Record which route and policy each check exercised. Add provider-specific evidence for every promised combination without stitching different revisions into one pass. Retain the separate two-person People rubric. Add provider choice to product onboarding and record assistance separately. |

Record deployment, inference location, data scope, credential owner class,
effective restrictions, startup, build identity and rubric version per run.
An unsupported combination must be identified before the run. Missing evidence
for an advertised combination keeps release on HOLD.

### Frozen candidate gates

| Gate | Required evidence and owner |
| --- | --- |
| G00 · Release engineering | Freeze one commit, distribution artifacts and digests, supported profiles and options, Compose layers, model inventory, migrations, clients, rubric versions and approved limitations. Record how each tested environment corresponds to what will ship. |
| G01 · Runtime | Refresh the [source-matched launcher](../qualification/rubrics/supported-compose.md) on that commit. Demonstrate each required check including refusal before execution, attribution, browser and restart. |
| G02 · Packaging | Independently qualify [stock startup](../qualification/rubrics/supported-compose-stock.md) on the same commit without the launcher. Verify image/source agreement, migration refusal controls and direct database readback. |
| G03 · Runtime and data | Run the eight gates together on one isolated instance. Observe queue depth and claim, real deadline terminalization, graceful stop, exclusive lock, migration deployment, browser versus durable state, natural provider export through recall and distinct-account isolation. Requalify the integrated workflows and each advertised provider, credential and capability combination on the frozen build under the approved rules. |
| G04 · Human research | Follow the [session runbook](../Ops/private-preview-human-qualification-sessions.md) on the separate friends-and-family tester stack at the same commit. Two distinct non-developers, independent sessions, at least one unguided critical path, optional onboarding, skip/resume, pseudonym choice, unaided People discovery, A → B → A and both rediscover the conversation. Record raw counts, assistance, wrong turns and privacy outcomes. No agent substitutes. |
| G05 · Independent review | Reconcile evidence with the distributed build, registry freshness, CI, UX, operator instructions, recovery, credential revocation, known limitations and support assertions. Record dated receipts under [existing run rules](../qualification/runs/README.md). Keep supplementary proofs linked to their source. Do not hand-edit the registry or promote People from an internal route because a human test passed. |
| G06 · Resonant Jones | Record explicit GO or HOLD with exact candidate, supported operations, accepted residual limits and decision date. Only GO with all mandatory evidence current completes release approval. |

G03 and G04 may overlap on isolated runtimes after G00 with one immutable
candidate. The live Preview is never the human tester stack. The older Preview
database checkpoint at `ab71d5ce9604` is [PostgreSQL-only recovery evidence](../architecture/proofs/runtime/2026-11-10-openai-project-materialization-backup-proof.md).
Preview writer identity, current backup, share-link expiry/revocation, cross-browser
read-state evidence and any deployment remain with that lane.

**Stop rules.** Hold for missing or stale evidence, an unidentified or changed
candidate, divergence between tested and distributed configuration, an unapproved
surface, unresolved mandatory scope, missing independent usability evidence or
any unproven blocking check. Record reproducible contradictions as FAIL. Stop
immediately for cross-account exposure, secret leakage, unapproved egress,
unapproved or duplicate effects, unrecoverable data loss or false success.
Record only redacted evidence. Assign one bounded correction to the failing
owner and repeat affected proofs. A changed candidate requires both machine
and human receipts again and refreshed startup and product evidence. Reconcile
unchanged evidence by identity and scope. No waiver by silence, CI, release
metadata or agent assertion. A HOLD ends that decision attempt with named gaps.

## Next atomic task and order of work

**First task · Draft a targeted ADR-069 amendment for human review.** Define
Beta as one local-capable workspace with four first-class inference choices.
Replace the mandatory local default with explicit selection under bounded policy.
Specify how the three independent dimensions, offline restrictions, credentials
and capability-specific proof determine eligibility. Preserve existing release
classes and distinguish intended eligibility from current support. The deliverable
is one reviewable decision with old and proposed clauses, examples of permitted
and refused combinations and the evidence required for promotion. Stop for human
acceptance before changing any binding profile or implementation.

After acceptance, proceed through separately authorized work in this order.

1. **Contract owners** specify ordinary-chat credential and egress precedence,
   reconcile the supported-profile schema and setup contract, and obtain NX
   steering and rubric version decisions. Resolve the permitted combinations of
   provider, model, credential source and capability before coding.
2. **Profile and setup owners** align validation, settings, environment templates,
   Compose, setup and UI selection. Preserve existing restrictions on upgrade.
   Keep unimplemented options unavailable. Check [profile validation cases](../../tests/core/test_supported_profile_provider.py)
   and [bootstrap contracts](../../tests/contracts/test_bootstrap_readiness_contract.py).
3. **Guardian and credential owners** bind the account's selection and authority
   to each request, check data and destination policy at dispatch and on retry,
   and expose explicit failures. Reconcile the registry's cloud-presence HOLD
   heuristic, catalog, health and worker behavior against the approved profile.
   Update [registry coverage](../../guardian/tests/core/test_provider_registry.py)
   without weakening denial cases. Enable no path before its enforcement exists.
4. **Qualification owners** implement the approved rubric and evidence changes.
   Run NX-0 as the clean-source preflight within NX-1. Pin the source, profile,
   image, migration identity and policy. Trace authenticated selection through
   enqueue, worker claim, lock, inference, terminal persistence, readback, browser,
   retrieval, refusal and restart. Cover each required inference choice under the
   revised NX scope. Record any unproven combination and stop dependent work.
5. **Integration owners** continue NX-2 onward after accepted NX-1 evidence.
   Complete BETA-02 and BETA-03 before the BETA-04 freeze. Repeat applicable
   qualification on the actual distribution and reconcile release documentation
   and assertions before the human decision.

This sequence replaces the earlier recommendation to begin immediately with a
local launcher proof. No ADR, profile, runtime, qualification or Preview change
is authorized by this reconciliation. **Release remains HOLD.**
