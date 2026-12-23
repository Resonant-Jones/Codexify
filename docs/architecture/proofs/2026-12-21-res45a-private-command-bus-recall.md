# RES-45A local private Command Bus Recall receipt

**Historical worker proof · Public edition.** The original RES-45A review used isolated synthetic data. The results apply to the revision recorded below. ADR-112, ADR-084 and ratified GOV-01 govern this work. No new ADR or release claim followed.

## Orientation and authority

Codex ran the authorized RES-45A task in EXECUTE and PROOF modes. The detached base was `eacd417c6cd7ddde5edac868e7eca9f1d4f2e6af`, tree `dec91ad29bd80894d90a8e16782f7f09f274681b`. The Axis package supplied orientation only. Its manifest was an unhydrated LFS pointer during this run, so its schema version was unknown.

Read sources included Axis README, invocation protocol, contract and knowledge source map; architecture current state, ADR index, README, agent operations and constitutional heuristic; the two Ops task protocols; ADR-112, ADR-084 and the relevant Recall/tool-loop contracts. Current state governs release truth; accepted contracts govern authority; code and executed tests prove only their exercised paths. Stage 1, RES-43 and runtime/release gates remain HOLD.

Authoritative state is original authenticated acceptance, canonical task/attempt/source custody, immutable accepted-intent fingerprint, exact frozen tool decision, live account/Project ownership and original deadline. Queue identity, cached results and model proposals supply no authority. Guardian rederives the current native current-Project grant. The existing checkpoint and CommandRun are the only new durable records touched by the binding. Evidence has no instruction, learning or identity authority. Independent review is the next human decision.

## Baseline verification

Original reader commit: `22bb2c88a9b9477050ec7b07610fccf3923e087c`. Git blobs and working-file contents match at original, base and closeout:

| Protected file | Git blob at both commits and closeout |
| --- | --- |
| `guardian/core/account_history_recall.py` | `463733a6e6e272995eea3ba77950a384fb496570` |
| `guardian/routes/chat.py` | `c8d4c3687228bb7737535b555c8125f0f38446b7` |
| `guardian/db/models.py` | `b8344748ed661687a396a0cb8ca24422c1feea5b` |
| `guardian/db/migrations/versions/c43a20261217_add_recall_witness_lookup_index.py` | `bd14df8dc74454ca5c79dfd246873dcc90c92245` |

`git ls-tree` at each named commit, `git diff ORIGINAL BASE -- <protected paths>`, and final `git hash-object --no-filters <protected paths>` establish identical contents. The protected scoped diff is empty. Full original-to-base diff contains only `docs/architecture/00-current-state.md`, `docs/qualification/registry.json`, `guardian/core/chat_postgres_deadline.py`, and `tests/db/test_chat_postgres_connect_deadline.py`. None was edited here. Initial worktree was clean when checked with LFS clean/process filters disabled; the ordinary status command first failed trying to write a shared LFS temporary object. No LFS objects were hydrated.

Local `main` remained `967a09f8f4ae7d516690d0f6d3f978be8d67e62f`. It was neither the base nor a write target.

## File allowlist and change

The qualified implementation/proof allowlist is the nine files below, plus this receipt. `guardian/command_bus/store.py` belongs to the canonical run-record seam: its guard prevents generic readback and replay from disclosing private cached payloads, including a deliberately authenticated request-ID/account-ID collision. Public route and model-tool producers were not edited.

The worker exposes an explicit trusted in-process entry with no queue flag or ordinary caller. Its private spec reuses canonical `op::history.search` and is absent from the public/native advertised registry. Command Bus policy, permissions, run persistence and idempotency remain in the execution path. Native dispatch calls the unchanged typed reader through a dedicated read-only session.

Authority is independently reconstructed before checkpoint/dispatch, each retry, native execution, and delivery. Project scope is included in the frozen argument hash. Accepted account, task, attempt, source/revision, current Project, native source family, purpose, grant and original deadline must agree. The bus returns a content-free receipt; a separate live-authorized callback consumes cached evidence. Generic store access suppresses the payload even for a matching subject. Events contain no Recall payload.

A bounded metadata-only Project/message/thread/witness revision snapshot protects delivery of cached evidence. Revalidation reads IDs and row versions; it does not perform another historical search. Scope mutation invalidates the cache conservatively. No second memory store, arbitrary SQL interface, schema change, reader rewrite, source open, import change or ordinary-chat exposure was added.

Qualified source tree before adding this receipt: `782496c62cad6fd94ae7bd09936aaec1ab218580`. The final commit differs from that tree only by this receipt. The runner records and checks stable source blobs throughout qualification:

| File changed | Qualified Git blob |
| --- | --- |
| `guardian/command_bus/internal_dispatch.py` | `0beee8f632456fac06113e52a5e33a334bfbfab0` |
| `guardian/command_bus/invoke.py` | `2409eb32fe43654516987048d5d51aa42186d2d6` |
| `guardian/command_bus/store.py` | `31a569e040e197cc61521804b01e1db0c8012b97` |
| `guardian/native_tools/command_specs.py` | `6cc9f41eb155f4badb0c68657aada3faeb95799f` |
| `guardian/native_tools/dispatch.py` | `4585eeea93e09454333b62a073be1aade22b0f45` |
| `guardian/native_tools/handlers/history_recall.py` | `2db90f1fa3f1a3e3d54fc2323a18692baeb05baf` |
| `guardian/workers/chat_worker.py` | `d5a1f82680910411d1ae95fa7eb7d6bf266dc514` |
| `tests/workers/run_private_history_recall_proof.py` | `ce0c438d7c3473c67f3bb1494f10bbfeb89f0efd` |
| `tests/workers/test_private_history_recall_worker.py` | `1a81155fa8a746a4d737bcbf7b61ffdc1323ca0e` |

Scoped patch SHA-256 against the pinned base, excluding this receipt: `2c85d7b682623bd80c665e85e9531ecc56ff8003037190d8b19541f5ac449219`. Reconstruct it with `git diff eacd417c6cd7ddde5edac868e7eca9f1d4f2e6af 782496c62cad6fd94ae7bd09936aaec1ab218580 -- <nine allowlisted paths>`.

## Qualification environment and commands

Run from repository root: `python3 tests/workers/run_private_history_recall_proof.py`.

The runner uses cached images only (`--pull=never`), a unique Docker internal network, no host ports, tmpfs PostgreSQL data, disposable Redis, and a temporary shared Unix-socket volume for the existing regression fixture's required safety checks. It builds no image and downloads no dependencies. The scenario and worker install a tested socket audit guard allowing only the two disposable services. No live provider or real account/history participates.

Versions: Python 3.11.14; PostgreSQL 15.20 (Debian 15.20-1.pgdg13+1); Redis server 7.4.12; SQLAlchemy 2.0.44; redis-py 7.0.0; psycopg 3.3.9; pytest 8.4.2. Fresh Alembic upgrade reaches `c43a20261217`.

Cached image identities:

- `codexify-backend-runtime:latest`: `sha256:96333629ea34d1bde85e5a6a940b13700b5723a664dcb929a3e531eef7e4d379`
- `postgres:15`: `sha256:868b5ee219026c0f34c99d696d4494ccb3705cf1a18bed1e0b9de64d9c011ccd`
- `redis:7-alpine`: `sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe`

The isolated `recall_reader` role has SELECT only on the four typed-reader tables, no superuser/create-role/create-database/bypass-RLS authority, and default read-only transactions. A write in READ WRITE mode fails with insufficient privilege; the actual reader transaction reports read-only and rejects an UPDATE with SQLSTATE 25006. Neither serving database roles nor serving containers were touched.

The runner executes:

```sh
python -m alembic -c backend/alembic.ini upgrade head
python -m pytest -p no:cacheprovider -v -s tests/workers/test_private_history_recall_worker.py
python -m pytest -o addopts= -p no:cacheprovider -q -ra --disable-warnings tests/core/test_chat_completion_service_tool_loop.py tests/core/test_chat_tool_exposure.py tests/command_bus tests/native_tools tests/routes/test_command_bus_phase1_invoke.py tests/routes/test_command_bus_internal_surface.py tests/workers/test_chat_worker_command_bus_store.py
```

The accepted-work and worker proof passed once. All **296 regression tests passed** with **0 skips**, **0 failures** and nine nonfatal warnings. `git diff --check` passed. The bytecode check passed on retry with a writable cache. No pre-commit hook was installed or disabled.

Earlier harness runs failed on route-before-database initialization, inherited `PYTEST_CURRENT_TEST` selecting the test Redis factory, an overbroad thread assertion for terminal cleanup, and the optional regression fixture requiring its exact Unix-socket DSN. Those were corrected in the isolated harness. A mistyped exposure-test path also failed collection and was corrected. No authorization/deadline gate or existing fixture safety check was bypassed; final qualification repeats the positive path and all focused regressions on stable source.

## Actual accepted-work results

Authenticated routes create native messages and real accepted tasks; Redis delivers them to the production worker lifecycle. One worker process with concurrency one alternates A/B/A on the same execution slot. Terminal/cancel cleanup may use that process's queue thread. The only substituted boundary is the synthetic completion driver, which invokes the private worker API and receives separately authorized evidence in provider and continuation fixtures. It never advertises a Recall tool, fakes custody/policy decisions, or claims ordinary-chat/provider integration.

Each permitted result contains exactly the original expected historical message ID, in the canonical accepted account and current Project. A plausible same-account other-Project distractor and the other account's matching evidence never appear in that result or either consumer. Fixture values, message/account IDs and content are intentionally omitted from this receipt.

SQL counters use execution hooks and raw psycopg cursor observation. Retrieval SQL counts the reader's content-matching/candidate and excerpt statements (two per successful search). Reader SQL counts all eleven service statements, including nine metadata/authorization statements. Authorization SELECT counts include ORM/raw custody, grant, policy-metadata and worker lifecycle reads; CommandRun reads and SET/transaction probes are excluded. The nine reader metadata statements overlap the authorization column. These categories must not be summed. Delivery is one authorized callback, independently observed by both synthetic provider and continuation consumers.

| Case | Attempt | Retrieval invocations | Retrieval SQL | All reader SQL | Authorization SELECTs | Deliveries | Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 1 | 1 | 2 | 11 | 188 | 1 | permitted |
| B | 1 | 1 | 2 | 11 | 188 | 1 | permitted |
| A2 | 1 | 1 | 2 | 11 | 188 | 1 | permitted |
| valid_retry | 1 | 1 | 2 | 11 | 188 | 1 | permitted, interrupted |
| valid_retry | 2 | 0 | 0 | 0 | 115 | 1 | permitted cached delivery |
| revoked | 1 | 1 | 2 | 11 | 138 | 0 | committed, delivery held |
| revoked | 2 | 0 | 0 | 0 | 20 | 0 | refused: source scope revoked |
| cancelled | 1 | 1 | 2 | 11 | 138 | 0 | committed, delivery held |
| cancelled | 2 | 0 | 0 | 0 | 4 | 0 | cancelled |
| cancelled | 3 | 0 | 0 | 0 | 2 | 0 | terminal replay withheld |
| expired | 1 | 1 | 2 | 11 | 138 | 0 | committed, delivery held |
| expired | 2 | 0 | 0 | 0 | 5 | 0 | original deadline refused |
| source_changed | 1 | 1 | 2 | 11 | 138 | 0 | committed, delivery held |
| source_changed | 2 | 0 | 0 | 0 | 21 | 0 | accepted revision refused |
| delivery_revoked | 1 | 1 | 2 | 11 | 154 | 0 | committed, delivery refused |
| delivery_cancelled | 1 | 1 | 2 | 11 | 144 | 0 | committed, delivery refused |

Totals: ten retrieval invocations, twenty retrieval SQL statements, five authorized delivery callbacks and ten fixture consumer observations. A valid retry adds zero retrieval invocations, zero retrieval SQL and zero reader SQL; its 115 authorization SELECTs are live revalidation. Revoked/cancelled/expired/source-changed retries and terminal replay add zero retrievals and zero deliveries with the completed cache retained. Immediate pre-delivery revoke/cancel cuts also retain the committed read and deliver zero.

Seven direct custody-forgery probes, current account-eligibility refusal, foreign Project scope refusal and a permission-profile denial on completed-cache replay additionally pass. They complement the worker proof, not replace it. Original deadlines remain byte-for-byte unchanged. Ordinary exposure/tool-loop regression gates remain in place.

## Cleanup, limitations and documentation follow-through

The runner removed its disposable PostgreSQL, Redis and runtime containers, temporary socket volume and internal network in `finally`. The synthetic accounts, database and cache records disappeared with them. Images were retained. Diagnostic logs remain private.

Proof is limited to this source, cached environment, two retrieval accounts and controlled cut points. The extra adversarial account exists solely to test generic readback subject collision. It does not execute worker retrieval. The private API has no ordinary-chat producer. Live provider handoff, UI/ordinary chat, restart/crash recovery, concurrent multiworker retrieval ownership, exhaustive race testing, serving Air/Preview and deployment are unproven. Cached evidence is refused after any scoped metadata change and for Projects exceeding the conservative 2,000-thread/1,000-message/1,000-witness snapshot caps. Retrieval authorization is intentionally repeated and has not been latency-qualified.

This receipt is the documentation follow-through. Current-state/qualification registry, ADRs, release claims, RES-43, Stage 1 and runtime gates were deliberately left unchanged. No push, merge, rollout, release or issue/Linear state change occurred. RES-46, source click/open and imports remain outside scope. Independent source/architecture/proof review remains required before any separate integration decision.

Recommended Axis KB addition after independent review: identify this exact local private-binding candidate and its counts, while retaining the ordinary-chat, runtime and release HOLDs. No personal memory update was authorized or made. The local commit hash and final tree are reported in the task closeout; they cannot be embedded in their own committed receipt without self-reference.
