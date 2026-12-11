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

This is the operator-selected product target. The [release authority](../architecture/00-current-state.md)
still supports local-first Docker Compose. The target exceeds that envelope.
**The first product decision is how to admit and qualify opt-in external work while preserving
a functioning local-only default.** No approved distribution configuration covering
the entire target was found. Without that decision and its implementation, even
four fresh registry passes would leave this campaign on HOLD.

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

### G01–G04 · Decisions and exit

| Gate | Owner and bounded deliverable | Acceptance still needed |
| --- | --- | --- |
| G00 | Release engineering compares the two source identities, runs and owners above. | Resolve candidate lineage before relying on a common tree. Keep prior failures visible. |
| G01 | Product authority freezes the capability list and minimum operations in BETA-02, including exact write target, repository source, provider combinations and auth choices. | The named products are selected. The proposed minima and distribution posture require sign-off. No silent substitution or removal. |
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
| OpenAI | Text via `call_openai` and compatible chat transport, `OPENAI_API_KEY`. Registry and [guardian/providers/openai_adapter.py](../../guardian/providers/openai_adapter.py) are distinct from actual router invocation. | `proven-code-path`. [tests/core/test_ai_router.py](../../tests/core/test_ai_router.py), [tests/core/test_supported_profile_provider.py](../../tests/core/test_supported_profile_provider.py), [tests/core/test_chat_completion_service_image_routing.py](../../tests/core/test_chat_completion_service_image_routing.py) | Approved opt-in key and model, one persisted response, revoked-key denial, no substitution. Prove actual endpoint/model and return to local. ChatGPT sign-in conveys no API grant. |
| MiniMax | `call_minimax`, `MINIMAX_API_KEY`, `MINIMAX_API_BASE` and explicit `MINIMAX_API_FLAVOR` (Anthropic or OpenAI-compatible). Related [guardian/providers/minimax_adapter.py](../../guardian/providers/minimax_adapter.py). | `proven-code-path`. [guardian/tests/test_minimax_provider.py](../../guardian/tests/test_minimax_provider.py) and router failure cases in [tests/core/test_ai_router.py](../../tests/core/test_ai_router.py) | Select and record one approved API flavor, complete a turn, surface missing key, transport and provider errors. Test each advertised flavor. Subscription OAuth parked. |
| DeepSeek | `call_deepseek`, `DEEPSEEK_API_KEY`, [guardian/providers/deepseek_adapter.py](../../guardian/providers/deepseek_adapter.py) builds and normalizes native tool exchanges. ADR-052 is a separate deployment posture. | `proven-code-path` for chat, [bounded transport comparison](../architecture/proofs/2026-08-10-deepseek-whooshd-tool-turn-convergence-proof.md) at starting revision `14f9699e1` is `proven-test` only. [tests/providers/test_deepseek_adapter.py](../../tests/providers/test_deepseek_adapter.py) | Prove opt-in text, denial on revoked authorization and a permitted read if advertised. Neither Preview nor a normalized tool decision proves default-profile execution. |

All three cloud rows require approved configuration, credential custody, provider
policy, egress and actual execution proof. Specify which provider/workflow pairs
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
  A["BETA-00 · reconcile and accept scope"] --> R["BETA-01 · identity, startup and NX-1 runtime proof"]
  R --> C["Finish BETA-01 · recovery, retrieval and diagnostics"]
  R --> T["BETA-02 G06 · NX-2 read trace, NX-3 authority and shared controls"]
  T --> K["G01 and G02 · scoped reads, approval, writes and delivery"]
  T --> M["G04 · governed external tool"]
  R --> P["G00 and G03 · inference and research policy and proof"]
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
| [ADR-069](../architecture/adr/069-codexify-beta-runtime-support-boundary.md), ADR-052 and ADR-074 | Preserve the local default. Select an explicit opt-in support posture, allowed egress, costs, setup and negative controls for each external operation. A tester or Preview overlay cannot confer support. Promotion needs human selection, contract alignment, profile changes where applicable, updated [product assertions](../knowledge-graph/assertions/codexify-beta-support-posture.v1.json), release truth and matching proof. |
| ADR-001–005, 081, 087, 089, 091, 092 and [chat state](../architecture/chat-runtime-state-contract.md) | Keep request, message, attempt, user, Project and credential purpose distinct. Preserve deadlines, transcript authority, scoped retrieval and owner checks. Resolve how two-account isolation can be exercised within the approved runtime. |
| ADR-071, 072, [075](../architecture/adr/075-connections-knowledge-category-and-content-capabilities.md), [112](../architecture/adr/112-trusted-worker-account-bound-dispatch.md) | Keep one catalog. Reconcile NX-3, new setup exposure, new read tools, grants, mutation semantics and shared dispatch before promotion. ADR-112's trusted Preview reads do not authorize cross-profile writes, arbitrary MCP tools or generic worker authority. |
| ADR-093 and ADR-094 | Distinguish inference, execution, model, funding and credential selection. ADR-094 governs account-scoped execution. Explicitly resolve applicability to ordinary cloud chat and service funding. Ambient worker keys supply no account grant. |
| ADR-047, proposed ADR-021, [web intake](../architecture/web-evidence-intake-gate-contract.md), MCP and tool contracts above | Settle outbound grants, sender custody, approval and delivery semantics. Approve managed research and external MCP trust, authentication, result limits and egress. Resolve new capability vocabulary and any loop-depth change through the contract owners. |
| ADR-016, 084, 112 and 114 | Keep imported source eligibility, consent, Project restrictions and recall distinct from ordinary thread readback. No blanket historical exposure or automatic promotion. Inactive policy persistence confers no live enforcement. |

The release record also leaves ADR-113 promotion or explicit deferral open.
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
| Provider portability · Routing | Continue one brief across local, OpenAI, MiniMax, DeepSeek and back to local. | Silent fallback, credential reuse, context loss, unsupported tool use or dispatch against consent occurs. | Per-turn provider/model evidence, redacted authorization source, stable thread and artifact IDs, failed-switch control. |
| Onboarding · UX and identity | A non-developer connects an allowed provider and creates a first saved brief. | Hidden operator steps or intervention are required for the proposed independent path. | Observed session, assistance level, first result, saved artifact and recovery notes. |
| Progressive disclosure · Settings | Find an integration by category and search, locate installed entries and explain why one is unavailable. | An unavailable item appears executable, search bypasses policy or the user cannot rediscover setup. | UI recording or notes, catalog response, effective grant and disabled-state comparison. |

Exit after all ten are accepted on an integrated build and the independent UX
findings are resolved, bounded or explicitly dispositioned. An unavailable audit leaves no reusable observations. Record fresh observations if prior findings lack
traceable inputs. Only then freeze the release candidate.

## BETA-04 · Final release qualification

| Gate | Required evidence and owner |
| --- | --- |
| G00 · Release engineering | Freeze one commit, distribution artifacts and digests, supported profiles and options, Compose layers, model inventory, migrations, clients, rubric versions and approved limitations. Record how each tested environment corresponds to what will ship. |
| G01 · Runtime | Refresh the [source-matched launcher](../qualification/rubrics/supported-compose.md) on that commit. Demonstrate each required check including refusal before execution, attribution, browser and restart. |
| G02 · Packaging | Independently qualify [stock startup](../qualification/rubrics/supported-compose-stock.md) on the same commit without the launcher. Verify image/source agreement, migration refusal controls and direct database readback. |
| G03 · Runtime and data | Run the eight gates together on one isolated instance. Observe queue depth and claim, real deadline terminalization, graceful stop, exclusive lock, migration deployment, browser versus durable state, natural provider export through recall and distinct-account isolation. Requalify the integrated workflows and each advertised opt-in path on the frozen build under the approved posture. |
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

## First recommended atomic proof

**Reuse NX-1, with NX-0 as its preflight, to refresh supported local runtime
closure.** After human selection, pin a clean verified upstream revision in
isolation, record branch, routes, profile, image and source identity, and check
capacity and Preview isolation. Use the source-matched launcher rubric. Capture
health and model inventory, trace one authenticated turn through queue, lock,
terminal persistence, independent readback and browser, then exercise attributed
retrieval, explicit model refusal and restart. Record a single revision-bound
receipt under the existing rubric with any missing NX observations called out.
Stop at the first blocking condition and report the bounded gap. The release record prioritizes a stock refresh. This first proof follows the
NX dependency for a source-matched baseline. Stock remains independently required
at G02 of BETA-04. No stock-path verdict, connector activation, external operation, Preview change or final
candidate freeze follows from this diagnostic proof.
