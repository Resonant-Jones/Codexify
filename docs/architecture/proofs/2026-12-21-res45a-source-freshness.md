# RES-45A source-specific delivery freshness — local candidate receipt

**Historical freshness proof · Public edition.** This receipt covers the separately authorized follow-up to RES-45A-B on disposable synthetic fixtures. RES-46, ordinary-chat exposure and release remained gated.

## Baseline, allowlist and source identity

Preflight verified detached clean `ba15ce1e8a6ca3e77df5399e7cecd4de251df745`, tree `31badc78511bffef6bc47751aefbf0f3dca56768`. There was no rebase or substituted base. Local `main` remains `967a09f8f4ae7d516690d0f6d3f978be8d67e62f`.

The file allowlist was declared before editing and stayed exactly:

- `guardian/native_tools/handlers/history_recall.py`
- `tests/workers/test_private_history_recall_worker.py`
- this receipt, `docs/architecture/proofs/2026-12-21-res45a-source-freshness.md`

No runner or other fixture source changed. The qualified code tree before adding this receipt is `76e9383323744f65a7033cbbe04248c93b957458`; the committed candidate differs from it only by this receipt. Its exact runtime/test blobs are:

| Qualified file | Git blob |
| --- | --- |
| `guardian/native_tools/handlers/history_recall.py` | `651a1012b79374b2f27adfdd1469fb4e1b34d4dd` |
| `tests/workers/test_private_history_recall_worker.py` | `527e22aaa85c34da4977e429184da1c724ace6a2` |

The unchanged reader remains blob `463733a6e6e272995eea3ba77950a384fb496570`; route `c8d4c3687228bb7737535b555c8125f0f38446b7`, model `b8344748ed661687a396a0cb8ca24422c1feea5b`, and witness migration `bd14df8dc74454ca5c79dfd246873dcc90c92245` also match the baseline. The runner checked all nine existing implementation/proof source hashes before/after qualification and reported `QUALIFIED_SOURCE stable`.

The final local commit and final tree are reported in closeout; embedding their own hashes in this committed receipt would be self-referential. The baseline and qualified source tree above identify the actual evaluated code.

## Change and governing boundaries

ADR impact: aligned with ADR-112, ADR-084 and GOV-01. No new ADR, schema migration, release claim, command token or model tool advertisement was introduced. The original typed-reader call, `authorize`, `_readonly` and `_versions` executable bodies were compared with the pinned base using Python ASTs and remain unchanged (the coverage snapshot docstring was clarified).

Execution still performs the same initial bounded historical retrieval and original whole-Project before/after verification. After that read, one bounded metadata statement captures the returned message and thread row versions, owning Project version and all applicable assistant-witness bindings. Every captured dependency must belong to the original bounded read manifest. The additive `source_versions` field lives in the existing private CommandRun result JSON, not a new table or store. Old/incomplete packets without that dependency field fail closed; they are not refreshed by another retrieval or given a fallback grant.

Delivery separately reconstructs live accepted account, canonical task/attempt/checkpoint, exact source/fingerprint, current Project, Recall purpose/scope, original deadline and current grant. Cached query and time window must match that current grant. Dedicated read-only role and the original Project-wide caps remain enforced. The exact returned message IDs are locators only: a single statement re-reads their scoped headers, current ownership/thread eligibility, provenance metadata and complete global assistant-binding set. Native classification and the typed reader's witness eligibility predicate are applied again. Message, relevant thread, Project and witness versions must match the saved dependencies; changed, deleted, moved, newly ineligible, ambiguous or incomplete sources are withheld.

Global witness lookup is intentionally not filtered to successful/owned attempts first. An invalid, failed, wrong-thread or additional binding cannot disappear from validation. The message row version binds every metadata field, including columns not individually projected. Absence of a witness is also part of a returned assistant's saved dependency set.

Whole-Project coverage is evaluated separately. If only that broader snapshot drifts and the exact source dependencies and live authority still pass, delivery uses a copy of the original inert-evidence packet, preserves `read_at` and historical traversal counts, and adds `coverage.stale=true`. It sets `consistency_verified=false`, `window_exhausted=false` and `continuation_available=false`. Empty stale packets also set `could_not_confirm=true`; they cannot support a definitive no-match. The copy's response-byte count is recomputed under the unchanged response budget; the committed cache is not mutated. Fresh other-Project controls retain the original coverage payload exactly.

This is source validity plus coverage freshness, not authority derived from cached content. Independent authorization is repeated immediately before the callback. No provider, ordinary-chat producer, source-click/open or import path was added.

## Runtime and commands

Run from repository root:

```sh
PYTHONPYCACHEPREFIX="${CACHE_DIR:?provide an isolated writable cache}" python3 -m py_compile guardian/native_tools/handlers/history_recall.py tests/workers/test_private_history_recall_worker.py
python3 tests/workers/run_private_history_recall_proof.py
git diff --check
```

The unchanged runner executes a fresh Alembic upgrade, both worker tests, then the same focused regression set:

```sh
python -m alembic -c backend/alembic.ini upgrade head
python -m pytest -p no:cacheprovider -v -s tests/workers/test_private_history_recall_worker.py
python -m pytest -o addopts= -p no:cacheprovider -q -ra --disable-warnings tests/core/test_chat_completion_service_tool_loop.py tests/core/test_chat_tool_exposure.py tests/command_bus tests/native_tools tests/routes/test_command_bus_phase1_invoke.py tests/routes/test_command_bus_internal_surface.py tests/workers/test_chat_worker_command_bus_store.py
```

Final validation: **2 worker tests passed** in 38.21 seconds, **296 focused regressions passed** in 14.50 seconds, **zero skipped tests, zero final failures**. Nine nonfatal regression warnings were reported. Bytecode, Black check and scoped diff checks passed. An initial run failed because the new fixture timing observer omitted its `time` import; that test-only defect was corrected and all checks rerun. No runtime authorization, deadline, cap or fixture safety gate was disabled to obtain the pass.

Runtime: Python 3.11.14; PostgreSQL 15.20 (Debian 15.20-1.pgdg13+1); Redis server 7.4.12; SQLAlchemy 2.0.44; redis-py 7.0.0; psycopg 3.3.9; pytest 8.4.2. Migration head is `c43a20261217`.

Cached image identities:

- backend `sha256:96333629ea34d1bde85e5a6a940b13700b5723a664dcb929a3e531eef7e4d379`
- PostgreSQL `sha256:868b5ee219026c0f34c99d696d4494ccb3705cf1a18bed1e0b9de64d9c011ccd`
- Redis `sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe`

Only cached images were used, with `--pull=never`; no image build, dependency download or LFS hydration occurred. Each run used a unique Docker internal network, no published host ports, tmpfs PostgreSQL data, isolated Redis and a temporary Unix-socket volume. The scenario/worker socket audit guard allowed only those disposable services and demonstrated blocking of an outside destination. Synthetic account sessions established admission; a manifest boot key or queue identity was not used as account authority.

The unchanged `recall_reader` role has SELECT on the same four reader tables, no superuser/create-role/create-database/bypass-RLS privilege and default read-only transactions. A write under READ WRITE mode was denied by role privilege; the actual reader transaction reported read-only and rejected an UPDATE with SQLSTATE 25006. The new wrong-role delivery test used the disposable owner role and was refused by the unchanged role check. No serving database role changed.

## Actual shared-worker proof

The existing worker test remains a separate sequential regression suite: ten cases, sixteen worker entries, ten retrieval invocations, twenty retrieval SQL statements and five authorized delivery callbacks. It retains alternating accounts, accepted account/source/task/attempt mismatch probes, current account eligibility, native source scope, original-deadline and latest-fingerprint refusals, cached revoke/cancel, immediate pre-delivery revoke/cancel, terminal replay, cached permission-profile denial and generic readback suppression. These tests passed again.

The new freshness suite uses **one real shared Guardian worker process with concurrency one** across **35 cells / 79 actual worker entries**. It begins A/B/A on the same execution slot. Both suites are sequential; each has its own worker process, not a claim that one process handled both suites. Admission is via authenticated native-message/completion routes, then real Redis and the production `_run_chat_task` lifecycle. The only substituted boundary is the existing synthetic completion driver, which invokes the actual private worker entry, Command Bus, native handler and typed reader. It never substitutes a historical-search route for worker execution.

Between a committed read and delivery, a fixture handshake pauses outside the retrieval transaction. Ordinary unrelated appends go through an authenticated message route into a separate pre-existing thread. The target message, its thread, Project, accepted thread and accepted source row versions are asserted unchanged for the append controls. No lock, concurrent-write rule or authority check is bypassed. The corresponding same-account other-Project append is the control.

The callback checks the exact expected original source ID, preserving native provenance; no source/account/message identifiers or content are included here. Synthetic provider/continuation observers separately check that payload. They count zero matches for empty packets. **A callback is not proof of one live provider continuation, exactly-once provider processing or a persisted reply.** All new accepted tasks retain no persisted assistant completion.

| Source/coverage case | Initial T/M/W | Final T/M/W | Per-attempt result |
| --- | --- | --- | --- |
| same_project_append | 3/2/0 | 3/3/0 | attempt 1: partial evidence, R=1, SQL=2, callbacks=1; attempt 2: partial evidence, R=0, SQL=0, callbacks=1 |
| other_project_append | 3/2/0 | 3/2/0 | attempt 1: unchanged evidence, R=1, SQL=2, callbacks=1; attempt 2: unchanged evidence, R=0, SQL=0, callbacks=1 |
| stale_empty | 3/2/0 | 3/3/0 | attempt 1: incomplete / could not confirm, R=1, SQL=1, callbacks=1; attempt 2: incomplete / could not confirm, R=0, SQL=0, callbacks=1 |
| complete_empty | 3/2/0 | 3/2/0 | attempt 1: genuine no-match, R=1, SQL=1, callbacks=1 |
| unchanged_legacy_assistant | 3/2/1 | 3/2/1 | attempt 1: unchanged evidence, R=1, SQL=2, callbacks=1; attempt 2: unchanged evidence, R=0, SQL=0, callbacks=1 |
| unchanged_native_assistant | 3/2/0 | 3/2/0 | attempt 1: unchanged evidence, R=1, SQL=2, callbacks=1; attempt 2: unchanged evidence, R=0, SQL=0, callbacks=1 |

For `stale_empty`, both callbacks have zero matches, `stale=true`, `could_not_confirm=true`, `consistency_verified=false` and `window_exhausted=false`. `complete_empty` has zero matches with verified/exhausted complete coverage and no stale flag. They are explicitly distinct outcomes.

## Initial caps unchanged

T/M/W counts below include the accepted fixture turn. These boundary cells have no intervening writes. One-over refusal occurs before reader invocation and is not an empty successful search:

| Boundary | Scoped T/M/W | Retrievals | Retrieval SQL | Callbacks | Outcome |
| --- | --- | --- | --- | --- | --- |
| messages_1000 | 2/1000/0 | 1 | 2 | 1 | partial evidence |
| messages_1001 | 2/1001/0 | 0 | 0 | 0 | refused before search; not no-match |
| witnesses_1000 | 2/3/1000 | 1 | 2 | 1 | unchanged evidence |
| witnesses_1001 | 2/3/1001 | 0 | 0 | 0 | refused before search; not no-match |
| threads_2000 | 2000/2/0 | 1 | 2 | 1 | partial evidence |
| threads_2001 | 2001/2/0 | 0 | 0 | 0 | refused before search; not no-match |

Exactly 1,000 messages and 2,000 threads preserve the typed reader's partial-positive coverage behavior. The latter scans 1,980 threads with the target placed early. No exhaustive coverage claim is made. Witness-count isolation uses schema-permitted multiple legacy attempt rows referencing one nonmatching legacy assistant message (three scoped messages including target and accepted turn). It tests the snapshot witness cap, not retrieval of 1,000 distinct eligible assistant messages. No FK, constraint or custody trigger was disabled. RES-45A-B's separate distinct-message combined-boundary observation remains only its earlier proof, not a newly expanded claim here.

## Per-attempt counts and denials

Reruns of a committed read add no historical retrieval. Retrieval SQL counts candidate/content-matching and excerpt hydration statements; `source SQL` counts the new metadata-only dependency statement separately. Total authorization SELECT/CTE counts include those source queries and the existing custody, grant, role and worker lifecycle metadata; they are not additional historical searches. Reader metadata overlaps authorization counts, so categories must not be summed.

The unchanged-source user case is 190 authorization reads on its fresh attempt and 116 on retry: the earlier 188/115 path plus the required source capture/delivery metadata statements. No latency optimization or removal of authority checks occurred.

“Fixture hold” means the first read committed but the test deliberately did not call delivery yet. Mutated cached sources are then tested on two separate retries; both withhold with zero new retrieval. Worker/custody/terminal refusal also supplies no evidence. These are never presented as no-match.

| Cell | Attempt | Retrieval calls | Retrieval SQL | Source SQL | Authorization reads | Callbacks | Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- |
| unchanged_user | 1 | 1 | 2 | 2 | 190 | 1 | unchanged evidence |
| unchanged_user | 2 | 0 | 0 | 1 | 116 | 1 | unchanged evidence |
| unchanged_legacy_assistant | 1 | 1 | 2 | 2 | 191 | 1 | unchanged evidence |
| unchanged_legacy_assistant | 2 | 0 | 0 | 1 | 116 | 1 | unchanged evidence |
| same_project_append | 1 | 1 | 2 | 2 | 190 | 1 | partial evidence |
| same_project_append | 2 | 0 | 0 | 1 | 116 | 1 | partial evidence |
| other_project_append | 1 | 1 | 2 | 2 | 190 | 1 | unchanged evidence |
| other_project_append | 2 | 0 | 0 | 1 | 116 | 1 | unchanged evidence |
| stale_empty | 1 | 1 | 1 | 2 | 190 | 1 | incomplete / could not confirm |
| stale_empty | 2 | 0 | 0 | 1 | 116 | 1 | incomplete / could not confirm |
| complete_empty | 1 | 1 | 1 | 2 | 190 | 1 | genuine no-match |
| changed_source | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| changed_source | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| changed_source | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| deleted_source | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| deleted_source | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| deleted_source | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| moved_source_thread | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| moved_source_thread | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| moved_source_thread | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| diary_source_thread | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| diary_source_thread | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| diary_source_thread | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| imported_source_thread | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| imported_source_thread | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| imported_source_thread | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| changed_source_policy | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| changed_source_policy | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| changed_source_policy | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| conflicting_provenance | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| conflicting_provenance | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| conflicting_provenance | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| excluded_source_kind | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| excluded_source_kind | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| excluded_source_kind | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| missing_cached_dependencies | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| missing_cached_dependencies | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| missing_cached_dependencies | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| missing_cached_window | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| missing_cached_window | 2 | 0 | 0 | 0 | 92 | 0 | delivery withheld |
| missing_cached_window | 3 | 0 | 0 | 0 | 92 | 0 | delivery withheld |
| deleted_witness | 1 | 1 | 2 | 1 | 140 | 0 | committed; fixture hold |
| deleted_witness | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| deleted_witness | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| failed_witness | 1 | 1 | 2 | 1 | 140 | 0 | committed; fixture hold |
| failed_witness | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| failed_witness | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| changed_witness_metadata | 1 | 1 | 2 | 1 | 140 | 0 | committed; fixture hold |
| changed_witness_metadata | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| changed_witness_metadata | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| moved_witness_reference | 1 | 1 | 2 | 1 | 140 | 0 | committed; fixture hold |
| moved_witness_reference | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| moved_witness_reference | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| ambiguous_witnesses | 1 | 1 | 2 | 1 | 140 | 0 | committed; fixture hold |
| ambiguous_witnesses | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| ambiguous_witnesses | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| wrong_thread_witness | 1 | 1 | 2 | 1 | 140 | 0 | committed; fixture hold |
| wrong_thread_witness | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| wrong_thread_witness | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| unchanged_native_assistant | 1 | 1 | 2 | 2 | 191 | 1 | unchanged evidence |
| unchanged_native_assistant | 2 | 0 | 0 | 1 | 116 | 1 | unchanged evidence |
| added_witness_to_native_assistant | 1 | 1 | 2 | 1 | 140 | 0 | committed; fixture hold |
| added_witness_to_native_assistant | 2 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| added_witness_to_native_assistant | 3 | 0 | 0 | 1 | 98 | 0 | delivery withheld |
| pre_delivery_revoked | 1 | 1 | 2 | 1 | 154 | 0 | delivery withheld |
| pre_delivery_cancelled | 1 | 1 | 2 | 1 | 144 | 0 | delivery withheld |
| cached_revoked | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| cached_revoked | 2 | 0 | 0 | 0 | 20 | 0 | worker/custody/terminal refusal |
| cached_revoked | 3 | 0 | 0 | 0 | 2 | 0 | worker/custody/terminal refusal |
| cached_cancelled | 1 | 1 | 2 | 1 | 139 | 0 | committed; fixture hold |
| cached_cancelled | 2 | 0 | 0 | 0 | 4 | 0 | worker/custody/terminal refusal |
| cached_cancelled | 3 | 0 | 0 | 0 | 2 | 0 | worker/custody/terminal refusal |
| wrong_delivery_role | 1 | 1 | 2 | 1 | 167 | 0 | delivery withheld |
| messages_1000 | 1 | 1 | 2 | 2 | 190 | 1 | partial evidence |
| messages_1001 | 1 | 0 | 0 | 0 | 106 | 0 | refused before search; not no-match |
| witnesses_1000 | 1 | 1 | 2 | 2 | 190 | 1 | unchanged evidence |
| witnesses_1001 | 1 | 0 | 0 | 0 | 106 | 0 | refused before search; not no-match |
| threads_2000 | 1 | 1 | 2 | 2 | 199 | 1 | partial evidence |
| threads_2001 | 1 | 0 | 0 | 0 | 106 | 0 | refused before search; not no-match |

Freshness-suite totals: **32 retrieval invocations**, **62 retrieval SQL statements**, **80 source-metadata statements**, **16 callbacks** and **37 explicit delivery refusals**. Thirteen callbacks carry the one expected original source; three carry empty packets (two stale/incomplete, one complete no-match). Pre-search/terminal refusals are separate from delivery-refusal counts. Every retry has zero retrieval invocations, zero retrieval SQL and zero reader SQL. The existing suite separately adds 10 retrievals / 20 retrieval SQL / 15 source SQL / 5 callbacks.

Covered denials include changed/deleted message, moved/diary/imported/policy-changed thread, conflicting provenance and excluded message kind; deleted/failed/changed/wrong-thread/moved/ambiguous witness dependencies; a newly added witness on a same-row native assistant; missing source-dependency metadata, missing cached window, revoked access, cancellation and a non-reader role. Both witnessed legacy assistants and same-row native assistants have positive cases. Missing metadata never creates a fallback read or fresh authority.

## Cleanup, limitations and documentation follow-through

The runner removed the disposable runtime, PostgreSQL and Redis containers, socket volume and internal network in `finally`, including after failed runs. A final inventory found no remaining proof resources. Synthetic accounts and records disappeared with the temporary database. Cached images were retained. Diagnostics remain private.

This qualifies the tested source and controlled sequential cuts, including the unchanged original worker regression. It does not qualify concurrent multiworker/race behavior, restart or crash recovery, exhaustive source/metadata shapes, real account history, live providers, actual provider continuation, UI receipt, persisted ordinary-chat replies or serving deployment. Source validity remains conservative: any returned message/thread/Project/witness revision change can withhold, even if a particular changed field would be harmless. The private cache is not a durable grant; older cache entries without the new complete dependency stamp are withheld. Cap-crossing during delivery still refuses under the original cap checks. No new automatic refresh is supplied. The private handler mirrors the existing witness eligibility predicate; future reader-policy changes need corresponding review and qualification here.

Documentation follow-through is this receipt only. Current-state, qualification registry, ADRs and the earlier receipts were not rewritten. Independent review, RES-43, Stage 1, runtime/release HOLDs and the separate RES-46/ordinary-chat gate remain in force. No push, merge, rollout, Air/Preview, source-click/import or release/issue-state change occurred. Recommended Axis KB addition after independent review: link this exact local candidate and its source-versus-coverage distinction without widening any runtime or release claim. No personal memory update was authorized or made.
