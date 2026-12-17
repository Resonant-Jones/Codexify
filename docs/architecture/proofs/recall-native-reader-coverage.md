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
