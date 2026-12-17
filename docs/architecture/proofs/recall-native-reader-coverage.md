# Native PostgreSQL Recall reader: partial execution receipt

**Result: HOLD.** This receipt records a route wiring repair and limited runtime
proof, not completion of RES-43 or permission to activate Recall. The source
baseline is `757d7a4d0` (merge of PR #1139); the enclosing commit contains the
route and test changes described here. The checkout was clean before this work.

## Reconciliation and scope

The `_read_only_session_factory` fallback added for the capability resolver was
not used by the HTTP history search route. The route asked only for `get_session`,
which `PgDB` does not expose. An authenticated route test against `PgDB`
returned 503 before the repair and 200 after using the existing fallback. The
route now starts a PostgreSQL `READ ONLY` transaction before searching; session
closure rolls the transaction back. This does not resolve the 500-thread cap.

The disposable test uses PostgreSQL 15.20, the `pgvector/pgvector:pg15` image,
and the existing native custody fixture's independently created and dropped
per-test database. The fixture upgrades the native custody parent
`e4b7c2d9a601`, independent ORM branches `57d4c1a98e26` and `1b6c8d9e2f40`,
and native custody revision `f6d9b2c4a701`. It seeds synthetic accounts, a
Project, a native message and a second account's Project. No Air or Preview
store or real archive content was used.

The actual authenticated HTTP route and `PgDB` return the same native message
ID for the synthetic query. A supplied foreign account parameter does not grant
access to the foreign Project; the route returns 403 without its title. During
the route's search, `SHOW transaction_read_only` returned `on` and an attempted
Project update failed with PostgreSQL SQLSTATE `25006` inside a savepoint. This
is evidence for this transaction, not a proof of every mutation or authority
boundary requested by RES-43.

Existing limits remain: 500 selected threads, 200 message candidates, 20
returned records, 800 characters per excerpt and 65,536 response bytes. The
existing reader does not report whether its thread or candidate limits exhausted
coverage. Neither deterministic retrieval beyond 500 threads nor truthful
partial/no-match coverage is established by this receipt.

## Validation and remaining work

- Recall core and route regressions: 124 passed.
- The added PostgreSQL route test: 1 passed, no skips, including the read-only
  transaction and foreign Project checks above.
- The combined PostgreSQL route and native custody command passed 25 tests,
  no skips; the subsequently strengthened route test passed separately. The
  earlier accepted custody receipt remains
  [2026-11-27 native custody](2026-11-27-native-message-origin-custody.md).
- Still required: bounded deterministic traversal beyond 500 with truthful
  coverage under concurrent change; exhaustive two-account, excluded Project,
  deleted/revoked source and origin-isolation cases; deadline/database failure
  and traversal-boundary reauthorization on the actual PostgreSQL route; and
  proof of no durable history or memory mutation for the full operation.

UMS remains canonical, Guardian remains the authorization authority, imported
history stays withheld, and historical evidence carries no instruction authority.
No shared-worker dispatch, ordinary-chat activation, deployment or release
claim is established. Air and Private Preview remain HOLD. No new ADR is
proposed; the work is intended to align with ADR-005, ADR-016, ADR-081,
ADR-084 and ADR-112, subject to independent acceptance of the remaining work.

## R1 continuation — deterministic native-reader candidate (2026-12-17 UTC)

**Result: HOLD.** The required suites passed on the final candidate, but an
earlier boundary-test request returned an unexplained 503 and another required
run received a snapshot-change 503. Independent evaluation must resolve the
availability risk before accepting the continuation.

The R1 candidate is based on `55803004281fcd5160b4cf7be420f76932935c4f`,
which is retained as the parent of the enclosing commit. The earlier HOLD
receipt above is preserved as historical evidence; it is not independent
acceptance of this continuation.

The reader keyset-pages account-owned Project threads by ascending unique ID,
then matching message candidates by descending `(event_at, id)`. A page is at
most 500 threads or 200 messages, with one lookahead row to detect more work.
A traversal admits at most 2,000 threads and 1,000 matching candidates; these
are cumulative across pages. Project and previously eligible thread authority
are rechecked before further pages and before content selection. Origin
classification and the guarded content-bearing statement remain independent
of thread labels. At most 20 records, 800 characters per excerpt and 65,536
response bytes are allowed; the byte check reserves the route envelope.

The qualified HTTP route opens a PostgreSQL READ COMMITTED, read-only `PgDB`
session inside a 10-second physical operation scope, including connection
acquisition. Standalone service use obtains the same scope unless it already
runs inside an accepted PostgreSQL deadline, which it preserves. Physical
enforcement depends on the deadline-aware adapter; other adapters are not
qualified here. The reader compares PostgreSQL
snapshots at the beginning and end of the traversal. A changed snapshot fails
closed instead of returning stale evidence or an exhaustive result. This is
conservative: writes elsewhere in the PostgreSQL cluster can cause an unavailable
response even if they cannot affect the selected Project. There is no cursor or
continuation capability in this slice. SQLite and other dialects do not claim
verified exhaustion.

The coverage payload retains existing fields and independently reports
`window_exhausted`, `thread_budget_exhausted`, `candidate_budget_exhausted`,
`result_limit_reached`, `response_budget_reached`, `consistency_verified`, and
`continuation_available`. Exhaustion concerns only native conversation messages
in the stated Project and window; it is independent of output trimming. A
deadline, database failure or detected source change returns failure rather
than a successful empty result. Result and response limits do not authorize
continued reads.

The PostgreSQL fixture uses the same disposable PostgreSQL 15.20 image and
migration revisions described above. It seeds over 500 eligible threads, over
200 matching candidates with unknown origin, and two native targets with tied
timestamps beyond those earlier limits. Repeated authenticated searches check
the unique ID tie-break, source IDs, service/route agreement, exhausted
no-match and result limiting independent of exhaustion. Reduced cumulative
budgets test partial no-match independently for
threads and candidates. Two synthetic accounts and multiple Projects exercise
foreign and excluded Project isolation, account override refusal, and native,
unknown, imported, conflicting and deleted message handling. Foreign and
nonexistent Project requests receive the same denial response. Concurrent
message deletion and revision, insertion into a no-match search, thread movement
and Project ownership revocation fail closed; a revocation between candidate
pages prevents the next page read.
A route transaction rejects a write with SQLSTATE `25006`;
fingerprints of synthetic conversation and memory tables are unchanged by the
read. A real PostgreSQL sleep exercises deadline failure; an injected storage
failure is not an empty success. No provider is invoked or real archive used.

This proof covers this bounded native current-Project reader only. Snapshot
comparison can conservatively reject searches under concurrent unrelated writes;
it is not a continuation protocol or a shared-worker proof. Ordinary-chat
advertisement, selected-import exposure, shared-worker dispatch, account-wide
Recall, Temporal Recollection and integrated Air/Preview qualification remain
outside scope. UMS remains canonical; Guardian remains the authorization
boundary; retrieved evidence carries no instruction authority. No new ADR is
proposed; ADR-005, ADR-016, ADR-081, ADR-084 and ADR-112 remain governing.
Independent evaluation is required, and the release posture remains HOLD.

One additional boundary-test run returned an unexpected 503 without capturing
the response detail. Its cause was not established; the next twelve executions
of that test passed. A later combined run returned the explicit snapshot-change
503 during its first route test (33 passed, 1 failed); five subsequent isolated
executions of that route test passed. A controlled write to an unrelated Project
was separately shown to trigger the snapshot-change 503. That controlled result
demonstrates the availability tradeoff but does not prove the source of either
observed change. Availability under concurrent production load remains unqualified.

### R1 validation

- `python -m pytest -v tests/core/test_account_history_recall.py tests/routes/test_account_history_recall.py`: **126 passed**.
- `TEST_DATABASE_URL=<disposable PostgreSQL URL> python -m pytest -v tests/routes/test_account_history_recall_postgres.py tests/migration/test_native_message_origin_custody_postgres.py`: **34 passed, no skips** on a second disposable PostgreSQL instance after the final code changes. An earlier run on the first instance had **33 passed, 1 failed** because the route returned a snapshot-change 503.
- The earlier run with an incorrect fixture fingerprint query failed; the query was corrected and the combined command above passed. A deadline cleanup failure was also corrected and verified before the combined run.

These results establish the stated native-reader candidate, subject to independent
review. They do not change the campaign or release HOLD.

## R2 independent evaluation and scoped consistency candidate (2026-12-17 UTC)

**Execution disposition: HOLD.** The tested prototype removes the global
snapshot dependency, but its additional assistant-witness verification can
scan the whole completion-attempt table. That violates the task's prohibition
on unbounded verification scans. The prototype is not installed or committed;
the runtime in this commit remains the R1 candidate. Independent R1 source
review and an architectural disposition of the scan-bound issue remain open.

The evaluated source is based on `5657eaf44e9cac1443cda4d7b759ddd8f3fb9108`,
which retains `55803004281fcd5160b4cf7be420f76932935c4f` in its ancestry.
The R1 HOLD and its failed runs above remain part of this receipt.
This technical re-evaluation was performed in the same agent session that
authored R1; it is not independent human or external reviewer acceptance.
The tested prototype diff against that baseline is preserved in the task
workspace as `res43r2-tested-prototype.patch`, SHA-256
`b70d04db934cf070f16867166cfbfcc261cbb851e08563ba27112ae27f6ce727`.
It includes code that must not be treated as an accepted implementation.

R1 compared the PostgreSQL transaction snapshot before and after a search.
An unrelated transaction acquiring or completing a write transaction ID could
change that snapshot even when no Project, thread, message, permission or
witness relevant to the search changed. The controlled unrelated-Project test
confirmed the resulting 503. The earlier 503 whose response detail was not
captured cannot be retrospectively attributed; R2 does not claim to have
reconstructed its cause.

The uncommitted R2 prototype removed snapshot equality as a success predicate.
In that prototype the traversal retained
READ COMMITTED and its existing keyset order. The final PostgreSQL statement
compares the observed authorized Project row version, scoped thread IDs and
row versions, matching message IDs and row versions, and assistant-attempt
binding aggregates with current canonical rows. The statement's own snapshot
is the boundary of a complete claim. In a full comparison, a change to a
relevant row, membership, matching set or witness fails closed. In a partial
comparison, selected evidence and its authority must still match. A commit
after that statement's snapshot is outside this read boundary; later use must
reauthorize. Previously selected threads are
reauthorized before page reads and evidence selection; the final row-version
comparison binds returned excerpts and the current thread-access inputs to that
boundary. This qualification covers the current account/Project/thread policy;
future policy inputs need their own final-boundary checks. There is no global lock,
new persisted revision authority, cursor authority or retry.

The prototype retained 500-thread and 200-candidate page sizes, 2,000-thread
and 1,000-candidate cumulative limits, the 20-result limit, response-byte limit
and original operation deadline. Up to 20 thread and candidate reads were reserved for final
returned-evidence verification, so the maximum initial traversal is 1,980
threads and 980 candidates. Full manifest verification counts against the
remaining respective budgets, including eligible source rows that do not match
the query and the additional selected-record checks. A complete claim needs room for both the
initial traversal and its comparison; if not, returned evidence receives the
bounded selected-record check and `verification_budget_exhausted` reports
partial coverage. One extra row per page or manifest query is a lookahead
probe. Existing per-page authority rereads remain separately bounded by the
finite number of pages and the original deadline. The witness comparison is
limited to 1,000 rows plus an overflow probe; overflow fails closed. The
verification count fields exclude the lookahead probes. No non-PostgreSQL
dialect is claimed to have verified exhaustion.

The row budgets cap materialized verification rows, not PostgreSQL's physical
pages or rows examined while applying filters and ordering. The deadline bounds
execution time; a fixed physical I/O ceiling and production-scale query plan
are not established by these fixtures.

An additional disposable-database plan check seeded 10,000 unrelated
completion attempts and one matching attempt. `EXPLAIN (ANALYZE, BUFFERS)`
on the prototype's witness-selection and grouping shape chose a sequential
scan, removed 10,000 rows by the `completed_message_id` filter, and touched
104 shared buffers despite `LIMIT 1001`. The 10-second deadline limits time,
not the number of physical rows examined. The canonical schema in this fixture
has indexes on attempt `thread_id`, `request_id`, and `backend_task_id`, but
none on `completed_message_id`. Filtering witnesses by the selected thread
would hide conflicting cross-thread bindings and is not an authorized repair.

As an isolated experiment only, a temporary partial index on
`(completed_message_id, request_id) WHERE completed_message_id IS NOT NULL`,
with witness selection no longer sorting before its limit, produced an index-only
plan for the same one-match fixture (one heap fetch, five buffers). This is a
candidate design, not a guarantee of a bounded physical scan under every plan
or workload. The temporary index and database were dropped. A repository
migration, model/index declarations if needed, and their tests are outside this
task's authorized files; persistent new infrastructure is also a stated
non-goal. An explicit architectural disposition is needed before pursuing it.

Prototype service and route failure diagnostics emitted only controlled stage,
category and elapsed-time diagnostics; they do not log source text, account,
Project or request identifiers. A synthetic exception test checks the content
boundary. The original 10-second deadline is inherited rather than reset.

The controlled fixtures use synthetic accounts and Projects on disposable
PostgreSQL 15.20. Event barriers place writes after a candidate page or after
excerpt selection. They cover another account, another Project, continuing
out-of-scope writes, and scoped insertions before a traversed position,
revisions, deletion, movement, ownership and read-permission changes,
provenance changes, page-boundary revocation and revocation after excerpt
selection, plus message revision and deletion after excerpt selection. The
out-of-scope cases require unchanged authorized results and
complete coverage; the relevant-change cases require denial or failure without
evidence. Budget-edge cases require partial coverage. The historical R1
uncaptured 503 remains unclassified; prototype diagnostics would enable failures to
be dispositioned without exposing content. Production-load availability,
shared-worker dispatch and imported-history use are not qualified by this
fixture. A scoped row rewrite can conservatively cause a refusal even when its
user-visible values are unchanged. PostgreSQL `xmin` is used only as an
ephemeral consistency marker, never as authorization or a persisted revision.

ADR-005, ADR-016, ADR-081, ADR-084 and ADR-112 remain governing. UMS remains
the canonical memory authority, Guardian retains authorization, native custody
and imported-history exclusions remain in force, and evidence is not an
instruction. No provider or production archive is used. Ordinary-chat Recall,
Air and Preview remain unchanged and release posture remains HOLD.

### R2 measured work and timing

In the synthetic beyond-boundary fixture, traversal read 502 threads and 207
matching candidates. Final verification counted 502 threads and 211 message
reads, including nonmatching source rows and selected-record rechecks; totals
were 1,004 and 418 before lookahead probes. A no-match fixture with more
nonmatching source rows than its reduced verification budget reported partial
coverage instead of a complete negative result.

The timed route fixtures ran ten consecutive iterations for each unrelated
writer case and each relevant-change case. Foreign-account writes took
43.8–111.7 ms, same-account other-Project writes 51.9–105.3 ms, and continuous
writes 56.7–102.6 ms in the combined run. A strengthened continuous-write barrier
rerun measured 70.1–335.8 ms. Relevant-change cases in the combined run ranged
from 49.9–147.9 ms per request. Additional after-excerpt revision and deletion
trials measured 71.1–594.0 ms and 92.7–318.8 ms, respectively, while another
PostgreSQL suite was active. These are synthetic HTTP request wall times on this
disposable instance, not production latency guarantees.

### R2 validation history

An initial R2 route run failed one insertion test because its expected error
text assumed the manifest check would run; the concurrent writer had already
changed the thread, so the earlier authority recheck correctly failed closed.
The test was corrected, then strengthened with ten phantom insertions that leave
the thread row unchanged and require the manifest mismatch. An initial
diagnostics test also failed because the repository's log sanitizer redacted
the proposed field names. The implementation now uses allowlisted metadata
fields, and the content-exclusion diagnostic test passes. These development
failures are distinct from the historical R1 failures above.

- Prototype `python -m pytest -v tests/core/test_account_history_recall.py tests/routes/test_account_history_recall.py`: **127 passed**.
- Prototype `TEST_DATABASE_URL=<disposable PostgreSQL URL> python -m pytest -v tests/routes/test_account_history_recall_postgres.py tests/migration/test_native_message_origin_custody_postgres.py`: **50 passed, no skips**. A separate timed combined run passed 48 tests before two additional after-excerpt cases were added; those two cases each passed ten synchronized iterations, and the final 50-test command included them.
- Ten synchronized iterations were run for each of three unrelated-write cases and ten relevant-change cases; page-boundary revocation was also repeated ten times. The strengthened continuous-write case was rerun separately for ten iterations. No unexplained R2 failure occurred in those runs.
- The synthetic sequential-scan plan above is a failed scan-bound qualification even though the functional tests passed. It is the reason the prototype was withdrawn rather than committed as a fix.

## R4 indexed scoped consistency candidate — 2026-12-17

**Qualification: PASS for the isolated candidate; independent acceptance and
release remain HOLD.** This section does not erase the R1 HOLD or turn the
withdrawn R2 prototype into accepted runtime. The R4 branch starts at
`fbb96067b955b6ec6be84047a651c2ac1f4df8b9`; its recovered prototype had SHA-256
`b70d04db934cf070f16867166cfbfcc261cbb851e08563ba27112ae27f6ce727`.
The source-matched runtime SHA-256 values are:

- `guardian/core/account_history_recall.py`: `b459aaeed729e12cebb58d4e6153d80e44dc873e43c8497490156bbaed795411`.
- `guardian/routes/chat.py`: `de92d9b000d01675f1c4ad5e6d4df8bb842b1b0d5f1e8f223339b78ff4c4b3de`.
- `guardian/db/models.py`: `2bacf138de12374eec034f8fc5827f14f41a525dc6f2686863a022089b3569d0`.
- `guardian/db/migrations/versions/c43a20261217_add_recall_witness_lookup_index.py`: `ae6dd7f35c68894169e31a7b88d3f645ff97d6af08454f95353e6d614bb75527`.
- `tests/migration/test_recall_witness_index_postgres.py`: `80589ca8d0691cbcc34c07878de7ed5d3a8336b4ebff776c5a4f98ed7d814f63`.

The reader no longer compares database-wide snapshots. It uses the scoped
manifest described in the contract, verifies selected evidence and canonical
witnesses at one final READ COMMITTED statement snapshot, and fails closed on
relevant discrepancies. Later commits are outside that read boundary; later
uses require fresh authorization. Partial verification cannot claim an exhausted
window. The historical unexplained R1 503 remains unclassified.

Thread/candidate pages remain 500/200 and cumulative limits 2,000/1,000,
including manifest rows. Up to 20 rows in each budget are reserved for evidence
checks; each witness read takes at most 1,001 rows and fails on overflow.
The 20-result limit, response-byte limit, and inherited 10-second physical
operation deadline remain. Authority rereads are separately bounded by the
finite pages and deadline. Result and response truncation do not imply corpus
exhaustion. Diagnostics report controlled stage, category and duration only.

The index is a PostgreSQL partial B-tree on `completed_message_id WHERE
completed_message_id IS NOT NULL`. The final manifest query removes the
unnecessary pre-limit `request_id` sort; its aggregate remains ordered for
comparison, and overflowing 1,000 witnesses fails closed. Initial screening
and excerpt screening also use bounded witness reads. No thread predicate
hides duplicate or cross-thread conflicts. A second index column was not needed
for the observed access path; this is not a universal planner or I/O guarantee.

The pre-change graph had one head, `7be58bd22104`; the reserved revision was
unused. Revision `c43a20261217` descends from that head and matches the ORM
index declaration. PostgreSQL uses `CREATE INDEX CONCURRENTLY` and `DROP INDEX
CONCURRENTLY` in Alembic autocommit blocks. This avoids a prolonged write-blocking
index build but can wait on old transactions and take short metadata locks; it
also commits preceding migration work. An interrupted concurrent build may leave
an invalid index; inspect `pg_index.indisvalid` and remove an invalid index
concurrently before retrying. Storage and writes to indexed non-null rows incur
index overhead. Populated upgrade, index validity and definition, preservation
of 10,000 existing attempts, downgrade and re-upgrade passed on the disposable
instance. No production migration or restore was performed.

### Synthetic plan and concurrency evidence

On disposable PostgreSQL 15.20, the test captured `EXPLAIN (ANALYZE, BUFFERS,
FORMAT JSON)` for the actual final manifest SQL executed by the authenticated
route. At 10,000 and 100,000 unrelated attempts, half carrying non-null unrelated
message bindings, its witness CTE used the new index scan. One matching row
required three shared hits and zero reads at both sizes, with witness-node times
0.010 and 0.012 ms and full-statement times 0.330 and 0.507 ms respectively.
With a second, conflicting cross-thread binding the scan returned two rows,
three hits and zero reads at both sizes; full statement times were 0.149 and
0.166 ms, and the conflicting evidence was withheld. These are warm-cache
synthetic observations, with other tests active for part of the run; they do
not predict production latency or bound physical work for every plan.

Ten barrier-synchronized repetitions per case passed for writes in another
account, another Project, and continuing outside-scope writes (observed request
ranges 59.4–136.4, 52.8–110.3 and 63.4–124.3 ms). Ten repetitions each also
passed for matching insertion, revision, deletion, thread movement, Project
revocation, read-permission and provenance changes, and revocation, revision
and deletion after excerpt selection (combined observed range 63.1–210.9 ms).
Page-boundary revocation was repeated ten times. Relevant changes denied or
failed closed without stale excerpts. The tests also cover two-account and
Project isolation, complete and partial no-match results, deterministic ordering,
finite limits, witness overflow, the inherited deadline, database failures,
read-only transaction enforcement, and no durable history mutation. They do
not establish production-load behavior, worker dispatch or imported exposure.

### Validation record

- `python -m pytest -v tests/core/test_account_history_recall.py tests/routes/test_account_history_recall.py`: **127 passed** in 8.38 s.
- `TEST_DATABASE_URL=<disposable PostgreSQL> python -m pytest -v -s tests/routes/test_account_history_recall_postgres.py tests/migration/test_native_message_origin_custody_postgres.py tests/migration/test_recall_witness_index_postgres.py`: **54 passed, no skips** in 302.70 s. This integrated run used the initial sparse-index plan fixture; the strengthened non-null and cross-thread plan fixture was subsequently run separately against the same runtime.
- `TEST_DATABASE_URL=<disposable PostgreSQL> python -m pytest -v -s tests/migration/test_recall_witness_index_postgres.py`: **3 passed, no skips** in 21.30 s with the strengthened fixture. The first development run had two fixture-setup errors caused by a missing fixture import; after correction all three passed.
- `git diff --check`: passed before commit. Tests used synthetic data only and no external provider.

ADR-005, ADR-016, ADR-081, ADR-084 and ADR-112 remain governing; no new ADR or
new durable authority is introduced. UMS remains canonical, Guardian authorizes
reads, native custody and import exclusions remain, and history remains evidence
without instruction authority. Independent review and the remaining campaign
prerequisites are still required. Air, Preview, ordinary-chat activation and
release remain HOLD.
