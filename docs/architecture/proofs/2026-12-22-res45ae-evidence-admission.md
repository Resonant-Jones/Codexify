# Native Recall admission and cancellation qualification

**RES-45A-E · Architecture-Impact · Historical author proof, public edition**

The operator authorized this correction on 2026-12-22. The author ran the
tests on 2026-12-23 UTC. The original frozen candidate was
`e5c3e30565b4b1e1481304f65a4999138ce6bf0a`. Independent qualification was
recorded separately. Integration and release require human decisions.
Ordinary-chat Recall, imported history, Air and Preview remain gated.

## Recovery and comparison

| Input | Identity | Disposition |
| --- | --- | --- |
| Main at qualification | `8a473a1d86fb591365b2e69fbb96fc393c8cd170` | Base of the integration candidate |
| Frozen R1 | `fbb96067b955b6ec6be84047a651c2ac1f4df8b9` | Parent of R4 |
| R4 | `22bb2c88a9b9477050ec7b07610fccf3923e087c` | Accepted reader, contract, index and proof fixtures |
| [Private worker](2026-12-21-res45a-private-command-bus-recall.md) | `ba15ce1e8a6ca3e77df5399e7cecd4de251df745` | Recovered tree `31badc78511bffef6bc47751aefbf0f3dca56768` |
| [Freshness](2026-12-21-res45a-source-freshness.md) | `b4152552bb3437cd05889317c60c0026693399a1` | Recovered tree `858d0becc77fbb45c5eb52f18fe7c51792f0fd8d` |
| Interrupted E | Seven recorded edits | Reconstructed tree `1a7f2130b4f8837e3e44264402630508dcd5d274` |

The original checkout was unavailable. Replaying the recorded changes
reproduced both earlier Git trees before the seven unfinished edits were
reconciled. Later unrecorded edits cannot be ruled out. The earlier worker
receipts describe their own revisions. The at-most-once claim deliberately
changes repeat delivery.

The unchanged C reproduction on the recovered freshness tree produced one
typed search, two retrieval SQL statements and one stale callback following
a committed edit in the unprotected interval. That reproduced the C/D HOLD.
The separate original uncaptured R1 503 is still unclassified.

Main's history contains both the earlier reader and its source revert.
The new tree restores the R4 reader blob
`463733a6e6e272995eea3ba77950a384fb496570` and witness migration blob
`bd14df8dc74454ca5c79dfd246873dcc90c92245`. The [Recall contract](../account-history-recall-contract.md),
[reader proof](recall-native-reader-coverage.md), core and route unit tests
and strengthened witness-index test match R4. The PostgreSQL route fixture
also applies the current head. Main's newer route, structured-document
features and ORM additions remain present. Historical R5 counts belong to
RES-43. The results below belong to the original frozen candidate.

## What is ordered

Guardian reauthorizes the accepted account, exact attempt, authored source
and frozen tool decision. During grant resolution it holds the accepted
message stable across verification and interpretation, then releases that
transaction before retrieval. A relative request uses the original accepted
deadline snapshot's instant. Current policy, eligibility and expiration are
still checked live. The terminal reserve never funds a new search.

The [chat runtime contract](../chat-runtime-contract.md) defines admission.
The typed reader stays read-only. The single conditional update of the
existing attempt orders local admission against canonical writers. The
decision takes effect only on successful commit. No lock spans callback,
transport or inference. Cancellation records nonterminal intent before
notification and acknowledgement. Only the worker arbitrates terminal
outcomes. There is no second execution ledger or provider receipt.

| Canonical writer or dependency | Protection during admission |
| --- | --- |
| Account eligibility, Project owner, authority conflict and deletion | Exact user and owned Project rows under shared locks, live custody and grant checks |
| Thread move, ownership, diary, origin, delete | Shared locks on current and selected threads, live reauthorization of the current thread and version checks on selected source threads |
| Authored intent, selected edits, deletes and provenance | Locked canonical messages, immutable intent verifier and exact selected row versions |
| Existing legacy assistant completion, terminal, removal or rebind | All applicable witnesses across threads under shared locks and a bounded overflow probe |
| New duplicate or cross-thread binding | Parent message update lock conflicts with the foreign-key check, then a fresh witness read |
| Attempt terminal, cancellation, deadline, checkpoint and concurrent replay | Exact attempt update lock, current CommandRun and packet equality, database clock and conditional one-time claim |

Admission locks dependency classes in a fixed sequence. Thread and
message IDs are ordered. Witness rows use NOWAIT without a pre-limit
sort and are compared as a complete sorted set after checking overflow.
Each short grant or admission transaction has a five-second physical
cutoff, a two-second statement cap and a 500 ms lock timeout. The whole
operation inherits the original accepted work deadline. A conflict,
failed write or unknown commit withholds the callback. Cancellation uses a separate bounded request transaction.
A successful cancellation request does not prove a stopped generation.
A committed but unsent claim stays consumed after a crash or failed callback.
A later cancellation or edit cannot withdraw evidence already transmitted.

Coverage remains as of the R4 final READ COMMITTED statement. Delivery
does not certify present completeness. An observed unrelated write in the
same Project preserves valid sources with partial coverage. A stale empty
packet reports `could_not_confirm`. A different Project does not alter
scoped coverage. The original 500/200 page sizes, 2,000/1,000 traversal caps,
1,000-witness limit plus overflow probe, 20-result limit and 65,536-byte
envelope remain in force. Metadata validation has finite row budgets.
Neither locks nor timings imply a universal physical I/O bound.

## Author runtime evidence

Independent review found that the first receipt mislabeled the total
unrelated attempts as non-null bindings. The same review identified two
empty anonymous Docker volumes left behind by the mounted proof run.
The final runner removes anonymous volumes with the fixture containers
and deletes the named socket volume separately. I recorded the resource
IDs and verified cleanup after the full run, the repeat and the nonzero
baseline comparison. Application code and test assertions remain identical
to the first reviewed commit `8da9f3fd34939774c0eafe9ad051053cef0339e3`.

The frozen runtime tree was `20c1bae140a40cbdf0a5f647726ac59de679bfd6`. Only this receipt was
added after that freeze. The run used Python 3.11.14, pytest 9.2.0,
SQLAlchemy 2.1.10, psycopg 3.3.10, PostgreSQL 15.20 with pgvector and
Redis 7.4.12. The checked-in runner mounted a cached virtual environment
read-only and used a private internal Docker network, disposable storage,
synthetic accounts and no host ports. A restricted login had SELECT on
only the four history tables. Both a write-capable transaction under that
login and the actual read-only reader transaction refused writes.

```sh
python -B tests/workers/run_private_history_recall_proof.py --mounted-python \
  --suite worker --suite migration --suite compatibility \
  --suite reader --suite extended --suite regressions
```

| Checked-in proof group | Passed | Elapsed (s) |
| --- | ---: | ---: |
| Synchronized worker and fake sink | 1 | 84.49 |
| Worker and source freshness | 2 | 144.42 |
| Populated migration, parity and graph | 8 | 40.92 |
| Attempt and account migration regressions | 15 | 51.49 |
| Structured selection and Persona | 9 | 50.57 |
| Hosted-room, provider resolution and dequeue | 34 | 15.06 |
| Reader core and routes | 127 | 14.23 |
| Reader PostgreSQL and witness lifecycle | 54 | 221.02 |
| Worker, terminal and custody regressions | 181 | 78.15 |
| Cancellation, custody and physical deadlines | 198 | 35.75 |
| Command Bus, native tools and loop | 320 | 93.61 |
| Socket-only source and intent custody | 9 | 44.94 |
| Worker isolation and Redis deadlines | 52 | 67.18 |
| Task access, persistence, web policy and R5 probes | 125 | 13.29 |
| **Scoped total** | **1135** | |

The socket-only migration fixtures used an isolated PostgreSQL cluster with
TCP disabled, a private temporary directory and the explicit disposable
socket and port variables required by those tests. A separate worker and
Redis run used temporary local services. The table counts pytest cases.
Iterations and simulated submissions are reported separately.

The runner verified 949 tests and the separate checks verified 186.
The scoped run had zero failures and zero skips. A first parallel run
of an earlier tree missed a 350 ms local HTTP setup deadline. The
unchanged file and five further repetitions of its four deadline cases
passed in isolation. The next run exposed a stale cancellation test double
in the simulated retrieval loop. Moving the two affected doubles to the
database port retained the real deadline check. All 27 focused tests and
the final regression suites passed.

A separate comparison explicitly included five files from the normally
ignored `guardian/tests` directory. Both clean main and this candidate
had the same 49 passes and 12 failures. Nine completion-semantics tests
and three turn-metadata tests lack the durable attempt expected by the
worker. These are disclosed baseline exceptions outside the scoped
count. The hosted-room fixture now uses the canonical cancellation seam.
This receipt makes no full-repository pass claim.

### Ordering and recovery

Across 36 synchronized scenarios the worker entered 42 times, invoked
the typed reader 34 times and issued 67 retrieval SQL statements. There
were 18 committed claims, 14 callbacks, 13 simulated submissions and 13
simulated continuations. No provider received a request. Five claims had
no simulated submission. Three post-commit invalidations and one crash
prevented callbacks. One more claim stopped inside the callback before
simulated submission. A concurrent matching retry
used a single query result and produced one continuation. Restart in another
process after a committed claim caused neither retrieval nor submission.

A held selected row led to refusal in 17.305 ms. While the conditional
update remained provisional, a cancellation attempt returned 503 in
529.166 ms without a wakeup. Two idempotent requests including
their checks and simulated notification failures took 68.849 ms before
admission and 45.038 ms during simulated inference. These are
single controlled observations. They establish no service target.

The existing private worker fixture ran ten cases and 16 entries. Its
10 searches produced 20 retrieval statements and four deliveries.
The 35 freshness cases exercised 79 entries, 32 searches, 62 retrieval
statements and ten callbacks. The cap checks included exactly 2,000
threads, 1,000 messages and 1,000 witnesses and their one-over controls.
The positive authorization control, seven custody probes, account and
Project probes and cached policy denial ran under the original budget.

A second author run on fresh services repeated all 36 cases and matched
every per-case outcome and counter. It is excluded from the test total.

The admission suite includes edited and deleted sources, movement,
provenance loss, changed accepted text, Project and account changes, terminal
writes, command drift, witness deletion, duplicate and cross-thread bindings,
lost notifications, rollback and real expiry. Each writer that won before
the conditional claim prevented use. The synchronized control exercised all
13 competing writer classes during an uncommitted claim. A different thread
in the same Project remained writable. A source update and cancellation
committed while the simulated provider was paused after submission.

A fresh independent source review of the first proposed tree held four
cases. The corrected tests show that a committed pre-search intent edit
performs zero retrievals. An overlapping edit cannot broaden a verified
window. A cached seven-day request excludes an older matching record and
uses exactly one search. Ordinary structured selection waits through the
actual queue acceptance update. A separate monitor thread observes the
shorter original work bound and starts no PostgreSQL observation after
expiry. The independent source recheck cleared those findings.

### Reader and schema

The 13 synchronized reader cases each ran ten times. Foreign-account,
other-Project and continuous unrelated traffic preserved stable results.
Relevant changes, including changes after excerpt selection, failed closed.
The actual manifest was measured at 10,000 and 100,000 unrelated
completion attempts. The strengthened R4 fixture binds every even-numbered
attempt to one unrelated message. That yields 5,000 and 50,000 non-null
unrelated bindings. Each population adds one matching witness, then one
conflicting witness from another thread.

| Unrelated attempts | Case | Index rows | Index hits / reads | Full plan hits / reads | Execution (ms) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 10,000 | Match | 1 | 3 / 0 | 14 / 0 | 0.428 |
| 10,000 | Cross-thread conflict | 2 | 3 / 0 | 10 / 0 | 0.157 |
| 100,000 | Match | 1 | 3 / 0 | 14 / 0 | 0.458 |
| 100,000 | Cross-thread conflict | 2 | 3 / 0 | 10 / 0 | 0.372 |

Every witness node used `ix_chat_completion_attempts_recall_witness` with
an index scan. The overflow probe precedes deterministic comparison.
The observed times and buffers describe synthetic fixtures only.

The single head `e45a20261222` joins `28f81267de53` with `c43a20261217`.
The witness branch still descends from `7be58bd22104`. Populated upgrades
from each parent preserved all 100 original attempts per fixture and left
the witness index valid and ready. Removing the admission revision before
use exposed both parents. Re-upgrade succeeded. Once either control fact is
stored, rollback refuses to discard it. Explicit ORM creation and migration
install the same PostgreSQL guard. The R4 concurrent create/drop and
re-upgrade test passed. A failed concurrent build may leave an invalid
index requiring inspection and concurrent removal before retry. No
production recovery or live migration was attempted.

## Scope and remaining limits

ADR-005, ADR-016, ADR-081, ADR-084, ADR-087, ADR-112 and ratified GOV-01
and GOV-02 Revision 2 remain in force. Guardian grants historical reads.
UMS retains durable memory authority. PostgreSQL history supplies inert
evidence only. The private Command Bus binding uses existing custody,
keeps packets out of public receipts and never advertises a new command.
Imported and unproven history remain withheld. No new ADR was required.

The test uses authenticated acceptance, Redis delivery, the shared worker,
canonical PostgreSQL and a simulated model boundary. It establishes neither
live provider receipt nor an installed UI, production load capacity, dynamic
cross-process Preview policy reload or release readiness. No real archive,
deployment, merge, public activation or change to RES-44 or RES-46 occurred.
The next proposed task is human review of the exact integration diff and
migration plan against a freshly checked main. A change of base calls for
qualification of the new result.
