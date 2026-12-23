# Native Recall mainline integration qualification

**RES-45A-I02 · 2026-12-23 UTC · Architecture-Impact · UMS Continuity Activation**

**Historical I02 disposition · A. QUALIFIED — awaiting owner acceptance and publication at issuance.**

The original integration merge preserved both inputs. All 1,135 required
tests passed without skips. Independent review covered the frozen second
parent. Both main and the merge reproduced the same 12 legacy failures.
[Release status](../00-current-state.md) remains **HOLD**.

This public edition omits machine paths and private operating details.
The identifiers and measurements below describe the original qualification.
The public candidate uses separate history rooted at the same main revision.
Its publication and any later release require separate decisions.
See [owner decisions at qualification](#owner-decisions-at-qualification).

## Revision and custody

| Object | Git identity |
| --- | --- |
| Common base and sole parent of each input | `8a473a1d86fb591365b2e69fbb96fc393c8cd170` |
| First parent, [GitHub main after #1166](https://github.com/Resonant-Jones/Codexify/pull/1166) | `32ae49521141ca24548051d39b1610c6bb0b1f2f` |
| Second parent, frozen native reader and worker | `e5c3e30565b4b1e1481304f65a4999138ce6bf0a` |
| Frozen tree | `5624d2c94ad3efcfd53ed2c96fcd22f610bbc6f0` |
| **Tested integration commit** | `73bfecc322691b8feac0341804c73934d46efd96` |
| **Tested integration tree** | `b479b7ce02be47d398dea8607e4dd2e525c11242` |

The GitHub commit API and `git ls-remote origin refs/heads/main` agreed at
20:33 UTC. The frozen branch and bundle prerequisite matched.
All 51 delivery checksums and 11 independent checksums passed. All 52 ZIP
members matched the handoff files. Both frozen checkouts were clean.
Four required Git LFS objects matched their recorded SHA-256 values
in both frozen checkouts, the detached main comparison and the
integration checkout.

| Retained evidence | SHA-256 |
| --- | --- |
| Frozen Git bundle | `4edb053156b750ad44c894c5b8dee60ffbc9b1df1f3a9fc01c4001ea52bdca85` |
| Private handoff | `5929cbe4dfb11c541908e6923b86d7c6688f55931b9de25c721615eea3f255af` |
| Independent qualification | `1647202db8d1b20f79ab14f8a244801bdb0ba4e45bf566d1c102114b021eb2a8` |
| Integration review | `f2a17da598c359421063245effa35ebdd581b01879d542626163091f0388c05b` |
| Owner compatibility review | `617835d3503bd978b9cac10c67aedb9839ccbd72636728a2145b293a08f8e8b4` |
| Original command record | `9bec987331065755311665f6508a34ca5c587b0f4447bdc3b7a6676180de7947` |

### Source preservation

GitHub’s PR file list and commit comparison agreed with the local one-commit
Showcase delta (+10,941, −0). The two complete `git diff --name-status`
lists had **zero shared paths**. Each list reproduced exactly from the
opposite parent to the merge. The digests cover raw tab-separated Git output.

| Change from common base | Paths | SHA-256 |
| --- | ---: | --- |
| `RES-45A/files.txt` | 13 added, 33 modified | `7160bebf0d4b38380215a1fd05a09f417a7e8348a2e59e628e74d63db2cdfe17` |
| Showcase | 49 added, 1 modified | `7ef26f76d7c5c76641345bfeb0e31c9e7001919fb2a489e6459bc3dce802711b` |

Showcase added 48 files under `apps/product-demos/`, an inspection document
and a README entry. It left Guardian, Recall, cancellation, worker authority,
schema, migration scripts and the application migration process unchanged.
The separate [Showcase launcher](../../../apps/product-demos/production/backend.py)
calls Alembic `upgrade head` on demand against a [session-owned database](../../../apps/product-demos/scripts/production-session.py)
with its own settings, private network and volume. Its documented
`c43a20261217` readback belongs to the older pinned Showcase session.
I did not run Showcase.

I created the isolated branch from main and ran `git merge --no-ff --no-commit`
with the frozen candidate. Before committing, I compared `git write-tree`
with both complete parent trees. All 26,521 recursive entries matched the
expected union, including modes and object IDs. All 96 changed files on disk
also matched their source blobs. The committed tree passed the same comparisons.
There were no conflicts, manual resolutions or source edits.

All 46 frozen paths survived, including 16 implementation and migration
files, 22 test and proof-runner files and eight documentation and registry
files. The runner confirmed all 38 Python blobs and stable source. This
preserves the full tests and assertions. The [reader](../../../guardian/core/account_history_recall.py),
[witness migration](../../../guardian/db/migrations/versions/c43a20261217_add_recall_witness_lookup_index.py)
and [strengthened plan test](../../../tests/migration/test_recall_witness_index_postgres.py)
also match R4 `22bb2c88a9b9477050ec7b07610fccf3923e087c`. The route fixture's
upgrade to the current schema was already present in the frozen candidate.

## Execution on the merge

I ran the [checked-in proof runner](../../../tests/workers/run_private_history_recall_proof.py)
from the clean integration checkout. All 11 pytest argument lists matched
the retained independent run. The runner checks subprocess success,
requires nonempty JUnit results and rejects skipped tests. The three
supplemental groups matched the prior test names. The retained helper
scripts and R5 probes were byte-identical to the handoff copies.

The environment used Python 3.11.14, pytest 9.2.0, SQLAlchemy 2.1.10,
psycopg 3.3.10, PostgreSQL 15.20 with pgvector and Redis 7.4.12. The
cached Docker images used the same IDs as the frozen run. The runner
mounted source and Python read-only on internal networks without host
ports. Supplemental services used private PostgreSQL sockets and isolated
Redis. Tests used synthetic accounts, Projects and history. Model inventory
and transport were simulated. No real archive, provider or live database
was accessed.

| Required group | Passed | Seconds |
| --- | ---: | ---: |
| Synchronized admission | 1 | 81.04 |
| Worker and source freshness | 2 | 121.42 |
| Populated migrations, ORM and graph | 8 | 39.93 |
| Attempt and account migrations | 15 | 49.58 |
| Structured selection and Persona | 9 | 50.37 |
| Hosted rooms, provider resolution and dequeue | 34 | 14.43 |
| Reader core and routes | 127 | 14.99 |
| PostgreSQL reader, custody and witness lifecycle | 54 | 270.18 |
| Worker, terminal and custody regressions | 181 | 83.01 |
| Cancellation, custody and physical deadlines | 198 | 40.74 |
| Command Bus, native tools and loop | 320 | 104.11 |
| Socket-only source and intent custody | 9 | 43.336 |
| Worker isolation and Redis deadlines | 52 | 65.359 |
| Task access, persistence, web policy and three R5 probes | 125 | 17.921 |
| **Required total** | **1,135** | — |

**Zero required failures, errors or skips.** The first 11 rows are runner
measurements. The 949-test command took
898.408 s including service startup and cleanup. The last three rows show
individual command wall times. Some commands overlapped.

Three outer shell sessions reported status 1 after the runner, source-migration
and isolation commands had each returned 0. A successful empty subshell
followed by an explicit outer `exit 0` under `set -e` reproduced
the reporting discrepancy. I repeated those commands serially with
direct status reporting. All three commands and their shells returned 0
(830.114, 41.932 and 60.842 s) with matching test counts,
no skips and unchanged source. Repeats are excluded from the total.

All five proof networks, 15 containers and 15 volumes were absent on
final inspection. The older main-comparison helper left two anonymous
volumes. After matching their IDs to the recorded mounts, verifying they
were new and checking that no container used them, I removed them.
The pre-existing volume inventory was unchanged.

### Additional controls

- Registry generation matched the committed projection. Contract and schema
  validation found zero issues. The two existing stale proof warnings remain
  for `supported-compose` (125 reasons) and `supported-compose-stock` (420).
- All 43 registry and published-head checks passed in 5.975 s with no skips.
  One check overlaps the required matrix. Targeted Ruff passed with a
  configuration deprecation warning. The retained wider scan recorded
  782 pre-existing diagnostics. This run repeated the targeted check only.
- The separate admission run used fresh services and passed its one pytest
  case in 109.847 s of command time. All 36 outcomes and non-timing counters
  matched the matrix and the retained independent receipt.

### Legacy failures retained

The explicit five-module comparison returned exit 1 on both main (58.926 s)
and the merge (54.377 s). Each ran the same 61 cases with **49 passes,
12 failures and zero skips**. Both pass lists and both failure lists matched
the frozen comparison. All 12 failures had the same test locations and
`durable_attempt_unconfirmed` diagnostics on both revisions. Nine were
in `test_chat_worker_completion_semantics.py` and three in
`test_chat_worker_turn_metadata.py` under `guardian/tests/workers/`.
The other three files cover hosted-room invocation, dequeue resilience
and provider resolution. Their required coverage stayed in the matrix.
No additional test was excluded. These results preclude a repository-wide
pass claim.

The SHA-256 of the sorted failed pytest node IDs, one per line with a final
newline, was `29838bf4716ea0cb7236caac623b0807750d07013f50523d43355285883bcc1e`
for each run.

## What the runtime checks established

### Project-scoped native reader

The reader stayed stable in all 30 synchronized iterations across foreign
accounts, other Projects and continuous unrelated writes. All 100 relevant
changes returned 403 or 503 without evidence. Each of ten cases ran ten
times. They covered insertion, revision, deletion, thread movement, Project
revocation, thread ownership and provenance changes, plus revocation,
revision and deletion after excerpt selection. Another ten between-page
revocations withheld the second page.

The final READ COMMITTED statement defines the verified snapshot.
The separate reader login refused writes even in a write-capable
transaction. The route kept its ten-second database budget and inherited
an existing accepted-work budget unchanged. Pages remain bounded at
500 threads and 200 messages, traversal at 2,000 threads and 1,000
candidates, witness verification at 1,000 plus an overflow probe, and
output at 20 matches and 65,536 bytes. Only verified exhaustion supports
an exhaustive negative. Partial verification, truncation and storage
failure stayed distinguishable. The R5 diagnostics probe exposed no
fixture content or identifiers.

The strengthened fixture bound half the unrelated attempts to a non-null
message. `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` executed the captured
manifest statement with its actual parameters. Each plan used one
`Index Scan` on `ix_chat_completion_attempts_recall_witness` with one loop.
The last column is
whole-statement execution time. Buffers are shared hits / reads.

| Unrelated attempts | Non-null | Case | Index rows | Index buffers | Plan buffers | ms |
| ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 10,000 | 5,000 | Match | 1 | 3 / 0 | 14 / 0 | 0.482 |
| 10,000 | 5,000 | Cross-thread conflict | 2 | 3 / 0 | 10 / 0 | 0.299 |
| 100,000 | 50,000 | Match | 1 | 3 / 0 | 14 / 0 | 0.489 |
| 100,000 | 50,000 | Cross-thread conflict | 2 | 3 / 0 | 10 / 0 | 0.231 |

The repeat had the same index, loops, rows and buffer counts. Its execution
times in table order were 0.396, 0.182, 0.399 and 0.192 ms.
The lookup considers all bindings for each selected assistant ID.
The overflow probe needs no ordering before its limit. Deterministic
comparison rejects duplicate and cross-thread bindings as proof of
native origin. These synthetic measurements give no production latency
or universal I/O guarantee.

### Account authority, admission and cancellation

All 36 synchronized admission cases matched the frozen results. Across 42 worker entries
there were 34 searches, 67 retrieval SQL statements, 18 committed claims,
14 callbacks, 13 simulated submissions and 13 continuations. In the
worker and freshness cohorts, 10 and 35 cases respectively produced
16 and 79 entries. None of the 50 follow-up entries repeated retrieval
or delivery.

Guardian rechecked canonical accepted work, live permission, source
versions and witness bindings. The attempt update takes effect on commit.
Earlier cancellation or invalidation withheld evidence. Missed Redis
notification did not undo committed intent. A lock on a selected message
caused admission to fail closed in 12.961 ms. During a provisional claim,
a competing cancellation returned 503 in 530.169 ms without notification.
A different source in the
same Project remained writable. A matching concurrent retry yielded one
continuation. An unsent claim can remain consumed after a crash. Replaying
it would violate the at-most-once boundary. A later cancellation cannot
retract transmitted context.

### Ordinary-chat compatibility

I repeated the owner review's five `python -B -` probes with only the
expected commit changed, in a clean environment against disposable services.
The in-process FastAPI harness used authenticated acceptance, cancellation
and receipt routes, Redis dequeue, worker dispatch and `_run_chat_task`.
A synthetic transport controlled the stream and its synchronization points.

| Boundary | Observed result |
| --- | --- |
| Normal / interrupted stream | One linked reply / failure with no reply |
| Queued, before first token, after first chunk | All cancelled with no reply after the Redis marker was removed |
| After the final check, before persistence | Stop acknowledged, then one linked completion |
| After a completed link with no earlier intent | Stop returned HTTP 409 and completion stood |
| Redis marker alone on request-bearing work | Completed, demonstrating the mixed-version risk |

All eight cases released the turn lock, preserved durable receipts after
event removal, resisted repeat execution and created no Recall admission
or Command Bus run. Three retry scenarios covered cancellation before
dequeue, active cancellation and incomplete output. An in-flight replacement
returned 429. After termination, fresh requests produced one linked reply
each. Stale packets did not repeat it. Repeated Stop after terminal
cancellation preserved the timestamp but recreated a Redis marker without
expiry. This remains an operational consideration.

The eight-case, retry and pre-dequeue commands took 24.407, 23.237
and 32.196 s respectively. A separate
`pytest.main` probe ran `tests/db/test_chat_recovery_controller.py` and
`tests/db/test_chat_postgres_maintenance_deadline.py::test_real_reconciliation_row_lock_is_bounded_without_sliding_original_deadline`.
All five passed with zero skips in 22.853 s of pytest time (28.990 s for
the full probe). These
probes are additional to the required count.

### Migration and recovery

All 168 main revisions survived. The structured main head `28f81267de53`
joins `c1a2b3d4e5f6` and `7be58bd22104`. The witness revision `c43a20261217`
branches from `7be58bd22104`. The [admission migration](../../../guardian/db/migrations/versions/e45a20261222_add_chat_evidence_admission.py)
joins `28f81267de53` and `c43a20261217` at sole head `e45a20261222` across
170 revisions. Both populated parent paths retained 100 of 100 attempts.
The partial index was valid and ready. The ORM and migrations agreed on
the index, nullable control timestamps and monotonic guard.

A separate PostgreSQL recovery probe took 17.950 s and used another
100 synthetic attempts. Two controlled lock failures returned `55P03`. Both left the
old main stamp and no control columns. Blocking concurrent creation left
an invalid, unready index. Blocking the later ALTER left a **valid, ready
index**. Blind retries failed with `42P07` in both cases. The two-second
ALTER lock timeout does not bound a concurrent index build.

After verifying the exact definition and absence of a running build, I
dropped only the unrecorded fixture index concurrently outside a transaction
and retried. All original rows survived. Before control use, downgrading to
`28f81267de53` exposed both parents. A branch-specific second step to
`c43a20261217@7be58bd22104` restored the main head alone and retained
structured schema. Re-upgrade passed. Both cancellation-only and
admission-only cases refused destructive downgrade.

On the old schema the new worker's intent read and the API's intent write
failed with `42703`. A SELECT-only observer could read intent on the new
schema. The writer failed with `42501` until it had the required attempt
update and thread row-lock privileges. The restricted history reader
remained separate.

## Architecture and scope

The measured boundaries agree with [ADR-005](../adr/005-runtime-mode-and-account-boundary-invariants.md),
[ADR-016](../adr/016-continuity-governance-surface-contract.md),
[ADR-081](../adr/081-project-ownership-authority.md),
[ADR-084](../adr/084-unified-account-owned-memory-store.md) and
[ADR-112](../adr/112-trusted-worker-account-bound-dispatch.md).
Guardian remains responsible for account-bound authorization and live
Project ownership. UMS retains durable memory authority. The read-only
[history search](../account-history-recall-contract.md) provides evidence
with no instruction authority. Imported and unproven origins stay excluded.
The private binding stays confined to qualification. Recall remains inactive
in ordinary chat, Air and Private Preview.
[ADR-087](../adr/087-accepted-chat-task-execution-deadline.md) still gives
accepted work 720 seconds plus 60 seconds for terminal handling from
the original acceptance clock. No ADR changed.

## Owner decisions at qualification

Both decisions were pending when the original receipt was issued.

1. **Chat owner** — Decide whether to accept the [Stop semantics](../chat-runtime-contract.md#cancellation-and-private-native-recall-on-the-integration-candidate)
   across accepted chat, including structured selection. Acknowledgement
   confirms durable intent. The worker owns terminal cancellation and
   a durable assistant link can still establish completion.
2. **Database owner** — Decide whether to accept the recovery and coordinated
   restart procedure. Check migration state, index validity and active builds
   before recovery. Avoid blind retries, drops or stamping. Preserve recorded
   control facts and original deadlines. A coordinated cutover requires
   draining old work, verifying the schema and permissions, then starting a
   matching API and worker together. Mixed versions are unsupported.
   No live restart was attempted.

Before publication, obtain both decisions and explicit publication authority.
Verify the original parents and tested tree against protected evidence.
Recheck the proposed history and live main. Reconcile any base drift.
Follow the [campaign PR process](../campaign-control-plane-contract.md#pr-lineage)
with exactly one approved GitHub child covering the complete change set.
Retain the frozen, independent, compatibility and integration evidence for
protected review. Verify applicable branch protection and required GitHub
checks. A human must authorize any merge separately.

During I02 no branch was pushed, issue changed or PR opened. No mainline
merge, deployment, production migration or activation occurred. RES-44,
RES-46 and release remained **HOLD**.

## Command record

Both ancestry checks and all whitespace checks passed in the original
checkout. Its only successor added the original receipt. The following
commands describe that private comparison. `BUNDLE` refers to the protected
input bundle, which stays outside the public repository.

```sh
base=8a473a1d86fb591365b2e69fbb96fc393c8cd170
main=32ae49521141ca24548051d39b1610c6bb0b1f2f
frozen=e5c3e30565b4b1e1481304f65a4999138ce6bf0a
merge=73bfecc322691b8feac0341804c73934d46efd96
git bundle verify "${BUNDLE:?protected input required}"
git bundle list-heads "$BUNDLE"
git diff --name-status "$base" "$main"
git diff --name-status "$base" "$frozen"
git diff --name-status "$main" "$merge"
git diff --name-status "$frozen" "$merge"
git rev-parse HEAD HEAD^1 HEAD^2 HEAD^{tree}
git merge-base --is-ancestor "$frozen" HEAD
git merge-base --is-ancestor "$main" HEAD
git diff --check
git diff --check "$main" "$merge"
git diff --check "$frozen" "$merge"
git status --short
```

These commands describe the historical run using portable path variables.
The retained proof tools, R5 probes and raw logs stay private. Use a separate
output directory and isolated synthetic services. The five-file legacy
comparison also ran on the detached main revision with the same harness.

```sh
umask 077
q="${PROOF_TOOLS:?retained proof tools required}"
e="${PROOF_OUTPUT:?fresh private output directory required}"
export PATH="${PROOF_PATH:?isolated Python and database tools required}:$PATH"
unset PYTHONPATH DATABASE_URL GUARDIAN_DATABASE_URL GUARDIAN_DB_DSN GUARDIAN_CHATLOG_DSN TEST_DATABASE_URL REDIS_URL
export PYTHONDONTWRITEBYTECODE=1 CODEXIFY_DISABLE_DOTENV=1 CODEXIFY_CONFIG_SOURCE=core
export CODEXIFY_EMBEDDINGS_BACKEND=mock GUARDIAN_ALLOW_DUMMY_SETTINGS=1 HF_HUB_OFFLINE=1 OPENBLAS_NUM_THREADS=1
python -B tests/workers/run_private_history_recall_proof.py --mounted-python \
  --suite worker --suite migration --suite compatibility --suite reader --suite extended --suite regressions
env -u PYTHONPATH python -B "$q/source-migrations.py"
python -B -m pytest -p no:cacheprovider -o addopts= -v -ra --junitxml="$e/standalone.xml" \
  tests/workers/test_chat_worker_account_isolation.py tests/queue/test_chat_redis_deadline.py
python -B -m pytest -p no:cacheprovider -o addopts= -v -ra --junitxml="$e/aux.xml" \
  tests/identity/test_task_event_family_authorization.py tests/identity/test_task_event_sse_authorization.py \
  tests/identity/test_task_event_stream_authorization.py tests/routes/test_chat_task_event_stream_bounds.py \
  tests/routes/test_chat_task_events_lifecycle.py tests/core/test_chat_completion_attempt_persistence.py \
  tests/web/test_remote_recall_policy.py tests/web/test_remote_recall_authority_boundary.py \
  "${R5_PROBES:?retained R5 probes required}"
python -B "$q/extra.py" --mounted-python --suite admission
python -B scripts/qualification/generate_registry.py --check
python -B scripts/qualification/validate_registry.py --json
python -B -m pytest -p no:cacheprovider -o addopts= -v -ra --junitxml="$e/registry.xml" \
  tests/qualification tests/architecture/test_published_migration_head_claim.py
python -B -m ruff check --no-cache \
  guardian/db/migrations/versions/e45a20261222_add_chat_evidence_admission.py \
  guardian/native_tools/handlers/history_recall.py tests/workers/run_private_history_recall_proof.py \
  tests/workers/test_private_history_recall_admission.py tests/workers/test_private_history_recall_worker.py \
  tests/migration/test_chat_evidence_admission_postgres.py guardian/core/task_event_access.py \
  tests/identity/test_task_cancel_authorization.py tests/services/test_structured_content_retrieval_postgres.py
# Five separate runs used this form with probe set to migration, chat, retry, queued or recovery.
# These local probes require the clean tested revision and the retained synthetic fixtures.
# env -i PATH="$PROOF_PATH" \
#   LC_ALL=C.UTF-8 CODEXIFY_DISABLE_DOTENV=1 CODEXIFY_CONFIG_SOURCE=core CODEXIFY_EMBEDDINGS_BACKEND=mock \
#   GUARDIAN_ALLOW_DUMMY_SETTINGS=1 HF_HUB_OFFLINE=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 \
#   GIT_OPTIONAL_LOCKS=0 GIT_NO_LAZY_FETCH=1 python -B - < "$e/focus-$probe.py"
# Expected nonzero comparison, executed separately in each checkout
python -B "$q/extra.py" --mounted-python --suite guardian
```
