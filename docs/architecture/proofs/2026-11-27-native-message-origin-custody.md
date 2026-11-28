# Durable native-message origin custody

**CX-RECALL-01B · 2026-11-27 · Local implementation receipt.** The evaluated
base was `b3e18a0305c37877a1726e20e36f05e9772e63e9`, the integrated Stage 1A
revision from PR #1106. Its verified mainline CI completed successfully.
The candidate branch is `codex/recall-01b-native-origin-custody`.
Evaluated runtime and tests commit: `c9727a6cd4ff62cc78db6db50c8e64bd4b4f7b63`.
Release remains **HOLD**.

## Creation and storage boundary

Migration `f6d9b2c4a701` extends `e4b7c2d9a601`. It is the single head
across 145 migrations. It adds nullable `chat_messages.native_origin_custody`
with no positive default and no backfill. PostgreSQL enforces the two
discriminators' role and paired assertion requirements, including a numeric
version and a zoned timestamp. The update trigger prevents custody changes
on any row and prevents rebinding the ID, thread, account, role or reserved
assertion of a witnessed row. Content edits and unrelated metadata updates
retain their existing authority. Deleting the canonical row deletes custody.
Downgrade holds the table lock through its witness check and refuses to remove
the mechanism while a positive witness exists.

| Inspected path | Source custody disposition |
| --- | --- |
| Both ordinary POST routes in `guardian/routes/chat.py` | Pass the resolved canonical account into the guarded user writer. A distinct authentication subject carries no ownership authority. Reject top-level custody fields in the body and metadata before insertion. Legacy local scopes without canonical authentication retain ordinary authored-turn behavior with NULL custody. Non-user roles use generic insertion. |
| `PgDB.create_native_user_message` and `_PostgresGuardianDB.create_native_user_message` | Verify user role, ordinary producer and locked canonical thread owner, reject incompatible source lineage, and insert content, protected assertion and `native_user_v1` atomically for an authenticated account. |
| `PgDB.create_assistant_message_for_completion_attempt` and the queued chat worker | Lock and verify the exact attempt, account/thread linkage, durable acceptance and nonterminal state. Insert the accepted assistant, assertion and `native_assistant_attempt_v1`, then bind its exact ID in the conversation transaction. Duplicate delivery can verify the stored binding and reuse its unchanged row. Turn metadata and a cached completion anchor cannot establish a new binding on the atomic path. |
| Generic `create_message`, `create_chat_message_with_metadata`, completion-service fallback and unbound assistant writes | Omit the positive column. Generic inputs cannot create an authoritative custody field. Receipt linkage on a non-atomic adapter does not stamp custody. |
| `backend/rag/chatgpt_migration.py` import, deduplication, temporal metadata and embedding replay | Generic insertion and import-specific metadata updates keep provider lineage and NULL custody. These paths do not copy the column or replace a native row's content. PostgreSQL prevents overwriting a witnessed assertion. |
| `guardian/core/hosted_room_messages.py`, `guardian/workers/voice_worker.py`, `guardian/agents/store.py`, `guardian/core/core_loop_proof.py` | Hosted Room, voice, coding-result/internal evidence and synthetic proof use direct ordinary/generic inserts. They acquire no positive same-row custody. Participant IDs and sender snapshots exclude hosted messages from the historical reader. |
| Ordinary metadata, embedding worker, content edit, Project move and message/thread/account deletion | Enrichment preserves the protected member. Ordinary embedding updates do not change custody. Content edits do not prove revision identity. Project placement is resolved independently. Existing canonical deletion removes the row and the assistant foreign key clears its binding. |
| Export snapshot, archive parser and low-level restore | Archive v10 carries descriptive custody. Claim-free generic restore may create unproven rows. It refuses positive claims and witnessed destination collisions, including when insertion encounters a concurrent row. |

## Historical screening and portability

The existing candidate query projects custody before fetching any excerpt.
A same-row witness must match the role and protected assertion. A NULL row's
identical assertion JSON does not establish native origin. The accepted
legacy assistant path requires one exact canonical completed-message binding
with valid account/thread identity, request/task/turn identity, acceptance
and no failure/cancellation. A contradictory binding denies. The reader
still excludes imported, unknown and conflicting candidates without sending
their text to the excerpt query. A verified same-row witness resolves
ordinary embedding status, while partial source lineage and `era` still
exclude. The prior grant, Project, thread, result and byte boundaries apply.

The canonical account export selects v10 from the same snapshot that reads
the stored witness. v10 preserves v9 logical OpenAI import sources, Project
mappings and lifecycle state. Explicit v3 through v9 requests refuse to
drop a positive witness. Generic restore refuses the reserved assertion or
any non-null custody claim before writes across v1–v10. Valid ZIP digests,
owner identity, and original-looking IDs grant no creation authority.

## Executed proof

- **Focused suites:** 615 passed, with 85 warnings and no failures, errors
  or skips on Python 3.11.15. This includes 18 custody PostgreSQL tests,
  account A → B → A, exact accepted-source replay, stale-turn HTTP 409,
  queue acknowledgement and deadline checks, and unchanged checkpoint and
  advertisement boundaries. An additional message-route and duplicate-turn
  selection passed 25 tests with 68 deselected and 10 warnings.
- **Migration and writers:** Disposable PostgreSQL 17.6 exercised real
  Alembic upgrade from `e4b7c2d9a601`, model-created schema checks, both
  trusted user adapters, malformed values, all mutation refusals, enrichment,
  deletion and downgrade with and without witnesses. A failed assistant bind
  rolled back the message; provisional, wrong-identity, failed and cancelled
  attempts could not establish custody. Retry preserved both a witnessed row
  and a legacy NULL row.
- **Provenance fixtures and reader:** The hydrated fixture was unchanged.
  Real inserts distinguish P01 and the identical legacy N04 JSON. P08 remains
  eligible only on its exact canonical assistant binding. The reader
  withholds imported and conflicting rows, malformed or unsupported custody,
  attached-to-the-wrong-attempt candidates, foreign accounts and internal
  evidence, and loads only eligible excerpts. Imported/unknown/conflicting
  counts remain content-free.
- **Portability:** Real PostgreSQL export and restore retained v9 Project and
  logical source data in a mixed v10 account. Old versions refused to omit
  custody. Genuine, forged, malformed and unsupported custody claims and
  witnessed destination collisions were refused. Unproven and imported
  round trips remained supported.
- **Lint and formatting:** Ruff introduced zero findings relative to the
  base. Flake8, mypy, Bandit and the tracked-path commit hook passed. Pinned
  Black 26.5.1, isort 5.12.0 and pyupgrade 3.4.0 were run against base and
  candidate. They still report pre-existing whole-file differences, which
  were preserved. Only these three formatter hooks were omitted during the
  source commit after the scoped comparisons.
- **Architecture and evidence packets:** 890 passed with one warning. No failures, errors or skips.
- **Qualification and generated artifacts:** 42 qualification tests passed
  with one warning and no failures, errors or skips. The generated registry
  matches the candidate. Only the Compose changed-path blocker counts changed.
  Both Compose receipts remain stale, and both HOLD verdicts remain in force.
  Knowledge-graph artifact verification and changed documentation links passed.

## Remaining obligations

- Stage 1A authored-turn receipts keep their established compatibility check.
  Accepted account and source IDs identify a request and source. They do not
  establish content revision identity, message provenance or permission to
  retrieve that source after a Project move.
- A worker can still outrun the existing durable acceptance acknowledgement.
  A provisional attempt now refuses the assistant write through the existing
  persistence failure path. No queue scheduling or lifecycle change was
  made. The known psycopg 3 string-ID limitation remains. The real embedding
  proof exercises its canonical numeric-ID database mutation.
- Historical coverage, broader Preview dispatch, imported model exposure,
  cross-installation proof-preserving restore and full campaign qualification
  remain future work. Stage 1C did not start. No publication, deployment,
  serving-database migration, ordinary-chat historical reads or memory
  capability activation was authorized or performed.

[ADR-016](../adr/016-continuity-governance-surface-contract.md) remains the
authority for origin. ADRs 005, 081, 084 and 112 continue to govern account,
Project, memory and accepted-work execution boundaries.

## PR #1107 local corrections

This follow-through starts from published HEAD
`11b1413d19f722712575f59f0b80f342588da341` and stays within the same Stage 1B
file boundary. The published branch and its CI receipts remain pinned to
that revision.

- The generic PostgreSQL insert again supplies a SQL string with bound
  values. The Hosted Room test continues to check both provenance fields in
  the initial insert and a single transaction.
- PostgreSQL schema creation installs the same assertion check as Alembic
  through PostgreSQL-only DDL. SQLite metadata clones retain the portable role
  check and no longer inherit PostgreSQL assertion syntax. Ordinary ORM
  reads leave custody unloaded and the history query selects it explicitly.
- The authenticated static-key path can mint local native-user custody only
  for the configured single-user principal using the verified HTTP credential.
  A header override, a direct legacy call without a request, and an unbound
  remote scope cannot supply that authority. Explicit authenticated accounts
  still use their canonical account IDs. Unbound writer calls keep their
  existing call shape. PostgreSQL authored-turn selection keeps the same
  JSONB lineage predicates when SQLite test metadata has been cloned or
  temporarily adapted.
- A rejected advisory duplicate binding preserves the exact-binding guard.
  It uses the existing worker failure path for a durably acknowledged
  attempt. The guarded terminal write rechecks acknowledgement under the
  attempt lock. A provisional attempt acquires no terminal outcome from
  this path.
- The v10 manifest and generic restore share the same archive claim
  predicate, including reserved assertions on legacy NULL-custody rows.
- PostgreSQL history search screens and reads excerpts in one MVCC snapshot.
  A fresh search uses repeatable-read and read-only transaction settings.
  An existing PostgreSQL transaction without a consistent snapshot fails
  closed. This change does not activate model-facing historical reads.

Local validation on Python 3.11 and disposable PostgreSQL 17.6 passed
655 focused tests with 89 warnings, 932 architecture, evidence and
qualification tests with one warning, and the real migration contract
with two warnings. The voice, mixed-principal and PostgreSQL ORM schema
compatibility selection ran 144 tests with 37 warnings. Those selections
reported no failures or skips.
The migration graph remains single-headed at `f6d9b2c4a701`. The scope
comparison found no new formatter or Ruff findings.

The producer can still publish a queue delivery before durable acceptance is
visible. The actual Stage 1A/Stage 1B comparison confirmed that Stage 1B
introduced loss of a generated completion in that window. A complete
correction requires authorized acknowledgement settlement across enqueue,
delivery ownership and durable acceptance under ADR-087. This slice leaves
the native-custody guard and that separate lifecycle HOLD in place.
The PR remains blocked pending that correction and fresh branch and
merge-result CI, including the container migration and smoke-boot steps.
Gate O and release HOLD remain in effect.

### Correction paths

- `docs/architecture/proofs/2026-11-27-native-message-origin-custody.md`
- `guardian/core/account_history_recall.py`
- `guardian/core/db.py`
- `guardian/core/pgdb.py`
- `guardian/db/models.py`
- `guardian/routes/chat.py`
- `guardian/services/account_export.py`
- `guardian/services/account_restore.py`
- `guardian/workers/chat_worker.py`
- `tests/db/test_chat_completion_attempt_migration.py`
- `tests/migration/test_native_message_origin_custody_postgres.py`
- `tests/routes/test_message_origin_custody.py`
- `tests/services/test_account_restore_message_origin.py`

## Changed files

### Runtime

- `guardian/db/models.py`
- `guardian/db/migrations/versions/f6d9b2c4a701_native_message_origin_custody.py`
- `guardian/core/db.py`
- `guardian/core/pgdb.py`
- `guardian/core/message_origin_classification.py`
- `guardian/core/account_history_recall.py`
- `guardian/routes/chat.py`
- `guardian/workers/chat_worker.py`
- `guardian/services/account_export.py`
- `guardian/services/account_restore.py`

### Tests

- `tests/migration/test_native_message_origin_custody_postgres.py`
- `tests/core/test_message_origin_custody.py`
- `tests/core/test_message_origin_classification.py`
- `tests/core/test_account_history_recall.py`
- `tests/routes/test_message_origin_custody.py`
- `tests/routes/test_chat_authored_turn.py`
- `tests/db/test_chat_postgres_deadline.py`
- `tests/db/test_chat_completion_attempt_migration.py`
- `tests/services/test_account_restore_message_origin.py`
- `tests/services/test_account_openai_import_archive_roundtrip.py`

### Documentation and projection

- `docs/architecture/00-current-state.md`
- `docs/architecture/account-history-recall-contract.md`
- `docs/architecture/account-export-restore-contract.md`
- `docs/architecture/2026-11-05-native-message-origin-custody-decision.md`
- `docs/architecture/adr/016-continuity-governance-surface-contract.md`
- `docs/architecture/adr/adr-index.md`
- `docs/architecture/proofs/2026-11-27-native-message-origin-custody.md`
- `docs/qualification/registry.json`

## Integration correction · 2026-11-28

`CX-RECALL-01B-CORRECT-01` evaluates the published PR #1107 revision
`11b1413d19f722712575f59f0b80f342588da341` and preserves its two
commits plus the earlier local follow-through `ba58dc50246893a964394306312e1864002bc191`.
The runtime and test correction is `378cf828f895c9d7c09bf4a30179c4688403786c`.
The evaluated mainline `3111b0c4d6846f1bcedcd2e600223856e789949f`
is one unrelated documentation commit beyond the Stage 1A baseline
`b3e18a0305c37877a1726e20e36f05e9772e63e9`.

Published branch run `46147303248` and merge-result run `46147295401`
failed backend validation and skipped the container migration jobs.
The reported Hosted Room provenance-insert failure reproduced on the
published revision. The managed security scan could not assess the linked
worktree. Its diagnostic was “Review changes requires a non-bare Git
worktree with a resolvable HEAD.” Both GitHub P1 threads are still open
against the published revision.

### Corrected boundaries

- **Producer acknowledgement.** Publishing a queue delivery before
  acknowledging it in PostgreSQL predates Stage 1B. The Stage 1A/Stage 1B
  comparison confirmed that Stage 1B newly discarded a generated reply
  when its atomic writer met a provisional attempt. The writer now surfaces
  an internal pending disposition after rolling back. The worker retries
  only that write with the original generated response. Polls are 50 ms
  apart for up to two seconds, matching the default producer transport
  operation bound. Retry admission stops five seconds before the original
  terminal end. Each retry limits its PostgreSQL statement and lock waits
  and inherits the original accepted-task resource envelope. A retry checks
  cancellation, exact attempt identity, ownership, durable acknowledgement
  and terminal truth. The producer owns acknowledgement.
- **Duplicate handling.** Both worker checks project an existing exact
  durable outcome, discard advisory-only hints when the original work
  envelope permits execution, and fail the current attempt on a conflicting
  durable completion. The atomic writer checks for another binding on
  the same turn under the thread lock. A post-write lookup is diagnostic
  and the durable assistant ID drives terminal events, cache, metadata,
  evaluation, graph candidates and audio. Legacy attempts without a frozen
  deadline keep the guarded refusal for an unverifiable hint.
- **Single-user and Hosted Room compatibility.** A verified local request
  uses the configured canonical owner in both ordinary routes, including
  actual creation of a new thread through create-on-send. The writer
  still verifies the thread owner under lock. The Hosted Room persistence
  suite verifies both provenance values in the initial insert, the single
  transaction, absence of a compensating update, and existing call shapes.
  Hosted Room writes retain NULL native custody.
- **Archive correctness.** The v10 manifest and restore admission share
  one origin-claim check. Prohibited claims report unsupported restore
  with the evidence preserved, including legacy assertion JSON with NULL
  custody and a present reserved member with JSON null. Unproven and
  imported v10 controls keep their existing generic restore eligibility.
- **Final excerpt read.** This correction supersedes the earlier local
  repeatable-read approach described above. The PostgreSQL content-bearing
  statement compares the current canonical message, account, Project and
  thread, origin discriminator and stored metadata, and exact assistant
  witness set against the screened evidence. It forwards no excerpt for a
  mismatched row. The reader reports canonical history unavailable when
  screened evidence has changed. Existing query, time and result bounds
  still apply.

### Proof boundary

Disposable PostgreSQL transactions and synchronization barriers placed
the worker's first persistence attempt before the producer's real
acknowledgement. The provisional attempt had no assistant, success binding or
custody. The original response persisted once after acknowledgement, with
one provider call and an unchanged deadline. The comparison also covered
absent acknowledgement, cancellation, elapsed retry budget, concurrent
terminalization, wrong attempt identity and replay of an existing binding.
The cancellation input and elapsed scheduling time were controlled by the
test harness. PostgreSQL persisted the resulting attempt outcomes.

Independent database connections changed canonical evidence between screening
and the content-bearing query. Replacement of a deleted ID with an unproven
row, witness loss, a contradictory binding, conflicting import lineage,
thread eligibility change and Project ownership change were all excluded
from the raw excerpt result. Unchanged native and legacy-assistant controls
were returned. The migration still has one head, `f6d9b2c4a701`, with
parent `e4b7c2d9a601` and 145 revisions. Legacy NULL and downgrade refusal
remain covered. The known psycopg 3 string-ID limitation remains.

The correction adds no ADR decision. ADR-016 still governs native origin
and ADR-087 still governs the original attempt deadline and terminal
authority. Accepted content revision, Stage 1E recovery, Stage 1C, live
qualification and any enablement of ordinary-chat historical reads remain
outside this evidence. Gate O and the separate lifecycle HOLD remain in
effect. Fresh branch and merge-result CI, executed container migration and
backend smoke boot, independent review, and explicit security findings
disposition are publication follow-through. Local evidence does not
establish security clearance or release qualification.

### Local validation

- The combined correction and original Stage 1B selections passed 721 tests
  with 101 warnings, zero failures, errors or skips. All 24 PostgreSQL
  migration cases and all 35 assistant custody cases ran. The Hosted Room
  persistence file passed all 26 tests. The selection also includes Stage 1A
  compatibility and historical-tool non-advertisement assertions.
- Architecture and evidence packets passed 890 tests. Qualification passed
  42 tests. Both selections reported zero failures, errors and skips and
  emitted the pytest-asyncio fixture-loop-scope deprecation warning.
- Alembic head and revision-count verification, changed local links,
  generated knowledge artifacts, registry freshness, tracked paths and
  whitespace checks passed. Registry regeneration produced identical bytes
  and retained every verdict.
- Pinned Black 26.5.1, isort 5.12.0 and pyupgrade 3.4.0 still report
  whole-file differences that are present on the baseline. The comparison
  found no new formatter differences or Ruff findings. Those three
  formatter hooks were omitted for the runtime commit. Flake8, mypy,
  Bandit, secret detection and the tracked-path commit hook passed.
- The backend selection initially stopped when the stripped environment hid
  Docker, then stopped when the isolated Docker configuration lacked the
  Compose plugin. Adding the installed Docker binary to the test PATH and
  registering Compose in the temporary configuration resolved both issues.
  The 268-test operations selection passed with 14 warnings and four
  deselections using that configuration.
- The full Guardian CI backend selection (`tests -m "not integration" -k
  "not cli"`, with `--maxfail=1`) exited zero. It reported 11,408 passed,
  122 skipped, 416 deselected, 25 expected failures, three unexpected
  passes, 994 warnings, zero failures and zero errors. The 122 skips were
  73 agent snapshot URL, 24 explicit PostgreSQL socket, eight account
  import URL, five readback URL, one Recall source socket, ten chromadb and
  one torch prerequisites. The required Stage 1B PostgreSQL proofs had
  zero skips in the focused run.

## 2026-11-28 — Stage 1B local mainline reconciliation

Merge `adbea0cfe2fa41b94501548c3969700efada663d` joins the corrected
candidate `c63ef7629655dddbd7718f6979d4505eb9bbe597` (first parent)
and verified main `3e97365f1005ff7ccc5df740732107bdbfa05ec8`
(second parent). The published PR #1107 revision at reconciliation was
`11b1413d19f722712575f59f0b80f342588da341`.

The merge inherits PR #1103's external assistant Markdown image safeguard
in ChatBubble.tsx, ChatBubble.test.tsx and mediaUrl.ts. The full frontend
tree and the inherited conversation-minimap handoff document match main.
The guardian and tests directory trees match the evaluated first parent
byte for byte, including the migration. The candidate retains the same
31 paths relative to main as its pre-merge inventory. Task-owned changes
in this reconciliation cover the generated qualification registry and
this proof receipt.

The registry was the sole merge conflict. The canonical generator read
an unreferenced two-parent projection commit built from the combined
index. Comparing hydrated JSON from both parents with the generated result
showed changes only in the rubric-scoped path counts.

| Qualification surface | Corrected candidate | Main | Combined |
| --- | ---: | ---: | ---: |
| Supported Compose | 73 | 72 | 73 |
| Supported Compose stock | 245 | 244 | 247 |

Both Compose receipts retain their historical PASS and stale freshness.
Onboarding and People and Release Readiness Gates retain HOLD. Receipts,
rubrics and tested revisions are unchanged.

With Python 3.11.15, the prospective checkout and actual merge commit
each passed 42 qualification tests and 890 architecture and evidence
tests with zero skips or failures. Pytest emitted its existing asyncio
fixture-loop deprecation warning. The canonical registry check passed
at the prospective tip and merge commit. Generated knowledge artifacts,
tracked paths (26,153), and staged and unstaged whitespace checks passed.
Alembic reports 145 revisions and one head, `f6d9b2c4a701`, with
parent `e4b7c2d9a601`. The earlier 11,408 passing backend tests apply
to the evaluated runtime tree. This reconciliation ran the documentation
and qualification suites.

Publication requires separate authorization. Fresh branch and merge-result
CI, executed container migration and backend smoke boot, independent
implementation and security review, explicit security disposition, and
human merge approval remain outstanding. Historical reads remain disabled.
Stage 1C has not started. Gate O, the lifecycle gate and release remain HOLD.

## 2026-11-28 — Live Hosted Room authority and bounded assistant persistence retry

This isolated R1 correction applies to published PR #1107 revision
`815550984d77247423210568a98cc235a1f7f4d4` on the evaluated mainline
`3e97365f1005ff7ccc5df740732107bdbfa05ec8`. Runtime and test commit
`2382f3abe840b0cb16d49f131722045feab0a314` addresses both findings from
the independent review of the published head. Review and security clearance
of this local revision remain open.

### Authorization and terminal truth

The production writer uses the existing Hosted Room validator with the ORM
session that owns the assistant transaction. It locks the thread and exact
attempt before final authorization. Shared row locks on the room, source,
participants and applicable invitations protect the witnesses through the
insert, binding and commit. The source invitation's expiry is checked again
after acquiring the requester and actor locks. Only a fresh successful
validation supplies participant attribution. Pre-generation validation and
ordinary-chat custody retain their existing contracts.

In the production enqueue/worker test, synchronization events held a generated
reply after the provisional attempt released its locks. An independent
PostgreSQL transaction closed the room or revoked the source invitation before
the producer committed acknowledgement. Each case retained its specific
Hosted Room failure code, produced zero assistants and zero successful bindings,
and published no completion. In the valid control the thread received one
assistant with the original response, resident participant, sender snapshot and
NULL native custody. Each run invoked the synthetic provider once.

A separate case committed the exact assistant and then injected loss of the
caller's acknowledgement. The worker observed and projected the original durable
ID. The terminal failure write could not overwrite it. No second assistant,
contradictory failure event or second provider call occurred. This injected
acknowledgement loss exercises worker reconciliation separately from the real
blocked-COMMIT measurement below. Existing terminal-observation tests also
cover an unavailable authoritative read.

### Physical retry bounds

The first persistence attempt uses the original terminal envelope. Following
a matching provisional attempt, a single monotonic cutoff limits all retries
to the earlier of two seconds from observation and five seconds before the
original terminal deadline. Both physical adapters enter this cutoff before
polling or cancellation I/O. Nested cutoffs take the minimum and unwind on
exit. Redis retains the original task-owned client identity. PostgreSQL
bounds its connection, native wait and transaction exit. Only the generated
reply is retried. The five-second reserve applies at retry admission.

| Physical operation | Configured child interval | Observed elapsed |
| --- | ---: | ---: |
| Raw PostgreSQL handshake held by local TCP peer | 250 ms | 251 ms |
| ORM PostgreSQL handshake held by local TCP peer | 250 ms | 252 ms |
| Established Redis cancellation probe with held response | 250 ms | 252 ms |
| PostgreSQL COMMIT blocked by a deferred test constraint and independent advisory lock | 350 ms | 351 ms |

These measurements come from isolated runs on PostgreSQL 17.6 and local TCP
fixtures using Python 3.11.15. The connection and probe tests observed peer
closure and tested a wider nested scope. All four measured cases checked
that more than five seconds remained on the enclosing test deadline.
Scheduling tolerances are encoded in the tests (650 ms for connection and
cancellation tests, 800 ms for COMMIT). The commit test reads the exact
attempt and assistant count before checking whether a failure write may win.

### Local validation and integration boundary

- The specified R1 selection passed 418 tests, with 81 warnings. The expanded
  original Stage 1B selection passed 767 tests, with 103 warnings. Both had
  zero failures, errors or skips. The selections overlap.
- Qualification passed 42 tests with one warning. Architecture and evidence
  passed 890 tests with one warning. Generated knowledge projections, the
  26,153-path check, and whitespace checks passed.
- The local migration graph retains 145 revisions and one head,
  `f6d9b2c4a701` (parent `e4b7c2d9a601`). The regenerated registry records
  76 changed paths for supported Compose and 251 for stock Compose. Both
  retain stale freshness. Onboarding and People and Release Readiness Gates
  retain HOLD.
- Pinned Black and isort retain inherited whole-file differences. Comparison
  with the published revision found zero new formatter differences. Those
  two mutating hooks were omitted at commit. Pyupgrade, Flake8, mypy, Bandit,
  secret detection and path validation passed. Ruff retained baseline
  diagnostics with zero new findings.
- A full backend attempt stopped at the DNS error-classification test with
  4,673 passed, one failed, 17 skipped, 417 deselected, one expected
  failure and 47 warnings. That test passed on its own module run. A
  different startup timing assertion initially missed its bound under load.
  The unchanged DNS module subsequently passed all 21 tests with three warnings.
- A second broad attempt stopped at built-in help retrieval with 5,330
  passed, one failed, 17 skipped, 417 deselected, one expected failure
  and 136 warnings. The sentinel text matched, but the first result lacked
  the expected source_tag. The unchanged golden test passed independently.
  Both attempts exposed the migrated proof database as an application DSN.
  Guardian CI supplies test and budget DSNs for its disposable service.
  The final broad selection uses those two DSNs and a fresh database.
  Two exploratory runs were interrupted to align revision or environment.
- The final Guardian CI backend selection exited zero in 1,168.73 seconds
  with 11,400 passed, 137 skipped, 417 deselected, 25 expected failures,
  three unexpected passes, 994 warnings, zero failures and zero errors.
  The skips comprised 73 agent-snapshot DSN, 24 disposable PostgreSQL
  socket, 15 application PostgreSQL availability, ten ChromaDB, eight
  account-import DSN, five readback DSN, one Recall-source socket and one
  Torch prerequisite. Required R1 proofs executed separately with zero skips.

### Scope and outstanding gates

The fetched mainline advanced through PR #1108 to
`f1368044e6e17b3acfb576651f54e8480ced2eb6`. Its migration
`8db7efa11401` and this candidate's `f6d9b2c4a701` share parent
`e4b7c2d9a601`. A prospective merge also conflicts in
`guardian/core/pgdb.py`, `docs/architecture/00-current-state.md` and
`docs/qualification/registry.json`. Current-main integration requires
separate reconciliation. The stage remains held for authorization,
fresh branch and merge-result CI, independent review and explicit
security clearance. The release and lifecycle HOLDs continue.
Historical reads remain disabled. Durable delivery and exclusive generation
remain deferred.

The incremental corrections relative to `815550984` affect these 12 paths.

- docs/architecture/proofs/2026-11-27-native-message-origin-custody.md
- docs/qualification/registry.json
- guardian/core/chat_postgres_deadline.py
- guardian/core/chat_redis_deadline.py
- guardian/core/hosted_room_completion_context.py
- guardian/core/pgdb.py
- guardian/tests/workers/test_chat_worker_hosted_room_invocation.py
- guardian/workers/chat_worker.py
- tests/db/test_chat_postgres_connect_deadline.py
- tests/db/test_chat_postgres_deadline.py
- tests/queue/test_chat_redis_deadline.py
- tests/workers/test_native_assistant_origin.py

The cumulative candidate relative to evaluated mainline `3e97365f1`
contains these 37 paths.

- docs/architecture/00-current-state.md
- docs/architecture/2026-11-05-native-message-origin-custody-decision.md
- docs/architecture/account-export-restore-contract.md
- docs/architecture/account-history-recall-contract.md
- docs/architecture/adr/016-continuity-governance-surface-contract.md
- docs/architecture/adr/adr-index.md
- docs/architecture/proofs/2026-11-27-native-message-origin-custody.md
- docs/qualification/registry.json
- guardian/core/account_history_recall.py
- guardian/core/chat_postgres_deadline.py
- guardian/core/chat_redis_deadline.py
- guardian/core/db.py
- guardian/core/hosted_room_completion_context.py
- guardian/core/message_origin_classification.py
- guardian/core/pgdb.py
- guardian/db/migrations/versions/f6d9b2c4a701_native_message_origin_custody.py
- guardian/db/models.py
- guardian/routes/chat.py
- guardian/services/account_export.py
- guardian/services/account_restore.py
- guardian/tests/workers/test_chat_worker_hosted_room_invocation.py
- guardian/workers/chat_worker.py
- tests/core/test_account_history_recall.py
- tests/core/test_message_origin_classification.py
- tests/core/test_message_origin_custody.py
- tests/db/test_chat_completion_attempt_migration.py
- tests/db/test_chat_postgres_connect_deadline.py
- tests/db/test_chat_postgres_deadline.py
- tests/migration/test_native_message_origin_custody_postgres.py
- tests/queue/test_chat_redis_deadline.py
- tests/routes/test_chat_authored_turn.py
- tests/routes/test_message_origin_custody.py
- tests/services/test_account_openai_import_archive_roundtrip.py
- tests/services/test_account_restore_message_origin.py
- tests/test_chat_worker_turn_integrity.py
- tests/workers/test_chat_worker_queue_deadline.py
- tests/workers/test_native_assistant_origin.py
