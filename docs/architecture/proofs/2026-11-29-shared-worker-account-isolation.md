# CX-RECALL-01C · Shared-worker accepted-work isolation

**Disposition — partial runtime proof. Stage 1 OPEN. Stage 2 gated. Private Preview HOLD.**

On 2026-11-29, one Guardian worker processed ordinary chat for two authenticated synthetic accounts on a fresh PostgreSQL cluster and Redis server. Three successive health-command turns ran A → B → A. A separate A turn stopped after its command completed, B finished its own turn, and A's redelivery reused the original result. A further terminal redelivery produced no additional answer or command execution. Positive shared-worker Recall remains unqualified.

**Source evaluated** `8971c2c1ec51070f4f31957eb204683ab8087009`. Git ancestry verifies that [PR #1107](https://github.com/Resonant-Jones/Codexify/pull/1107) merged at `91eb014af9d1ca2f1f070e930a3311435813530a` and is included in this revision. The Stage 1B integration-candidate wording in the release document is stale for merge status. Its Preview HOLD still governs. [Current state](../00-current-state.md) · [Stage 1A custody](2026-11-27-accepted-chat-source-custody.md) · [Stage 1B custody](2026-11-27-native-message-origin-custody.md)

## Execution boundary

The [qualification test](../../../tests/workers/test_chat_worker_account_isolation.py) starts a Unix-socket-only PostgreSQL cluster, migrates it from empty using the repository's Alembic configuration, and starts a separate loopback Redis process with persistence disabled. Redis server PID readback must match the process the fixture started. The API and worker run outside pytest's globally patched Redis client. The worker runs in its own OS process with `CHAT_WORKER_CONCURRENCY=1`. The fixture uses the normal chat queue, original serialized payloads, Guardian's durable chat and Command Bus stores, and the real HTTP health handler.

Two different usernames under `example.invalid` registered and logged in through the production auth routes. Each account used its own Redis-backed session token to post a native user message and submit its exact message receipt to the production completion route. Setup used the PostgreSQL adapter to create owned Projects and threads. Each test message includes a unique synthetic account and turn marker. Every delivered item had been durably acknowledged before the worker consumed it. The queue-publication/acceptance-acknowledgement race is outside this result.

The only provider double implements the outbound HTTP call for a DeepSeek-formatted response. The real router, adapter, tool manifest, opaque aliases, decision parsing, checkpoint writer, Command Bus, result reinjection and final writer all ran. A synthetic manifest boot key satisfies Guardian startup. Account requests use their own bearer sessions. The driver and worker restrict Python TCP connections to the two fixture ports. No model service, serving Preview database, or connector was used. The registration, login and chat routers run through FastAPI TestClient. The health handler runs over a real loopback HTTP socket.

The test observes worker entry and exit without changing the task or its return value. A controlled fault at the second provider call interrupts one executor task after the health result reaches the continuation boundary. The worker process stays alive and its existing cleanup runs. The driver explicitly republishes the original envelope with `redis_queue.enqueue`. Production uses destructive Redis `BRPOP`. Automatic recovery after process loss was outside this run.

## Independent readback

A separate autocommit psycopg connection joins `chat_completion_attempts` to `projects`, `chat_threads`, the accepted `chat_messages` source and the linked final assistant message. It compares the account, backend task, request, turn, exact source, ownership and original deadline with the route receipt, queue payload and provider calls. It counts assistant rows by request or thread/turn and also counts every assistant row in the disposable database.

The frozen tool turn, command, canonical argument hash and checkpoint timestamp are read from the attempt. The matching `command_runs` row supplies the actor, subject, session, idempotency key, hash, run ID, completion status and actual inline result. The test compares that result with the tool message delivered to the provider. It counts executions independently at the HTTP handler. The generic health run uses the request ID as its audit subject. Its link to the accepting account is through the canonical attempt.

| Observed in the isolated run | Count |
| --- | ---: |
| OS worker processes / execution slots for provider-eligible work | 1 / 1 |
| Deliveries entering the worker lifecycle, including retries and refusals | 12 |
| Outbound calls reaching the deterministic provider transport | 15 |
| Completed PostgreSQL CommandRuns / handler-observed health GETs | 5 / 5 |
| Durable final assistant answers | 5 |
| Successful tool answers carrying a saved provider replay transcript | 0 of 4 |
| History CommandRuns | 0 |

Three ordinary A/B/A health turns account for three runs and three answers. The interrupted A turn accounts for one run and one answer across three deliveries. B's intervening text-only turn accounts for one answer. A separate interrupted B turn accounts for one completed health run, followed by a changed-arguments refusal and zero final answers. The worker's inline pre-dispatch cancellation uses the same process and may run on its dequeue thread.

## Proof matrix

| Outcome | Boundary | Evidence and limit |
| --- | --- | --- |
| PASS | Sequential A → B → A on one worker | Both accounts reached the same PID and executor thread. PostgreSQL verified the distinct accepted source, account, request, task, turn, Project and frozen decision. Each provider payload was checked for the other account's markers and command run IDs. |
| PASS | Interruption, B execution and A redelivery | The interrupted attempt had a completed CommandRun, frozen checkpoint, null final link and no terminal event. A's identical redelivery retained the original deadline, checkpoint timestamp, tool turn, command, hash and run ID. The same result reached A's continuation. No second health call occurred. Terminal redelivery left one final answer. |
| PASS | Conflicting argument and command identity | Changing arguments on redelivery failed the real worker with `tool_decision_conflict`. Independent readback retained the original run and checkpoint. A separate direct call to the canonical checkpoint writer refused a different command for A's frozen turn. |
| PASS | Authenticated admission and result reuse | A's own session received HTTP 403 for B's thread and 409 for B's source receipt on A's thread. The attempt count stayed fixed. B's real bearer session presented A's health-run idempotency key to the Command Bus invoke route and received only HTTP 403 `idempotency_key_not_permitted`. |
| PASS | Worker cancellation and expired original deadline | A real Redis cancellation yielded `task.cancelled`. For expiry, only the admission clock was set back by 722 seconds. Guardian built and persisted its normal 720-second work budget. The worker used real time, refused with `CHAT_ACCEPTED_TASK_DEADLINE_EXCEEDED`, and retained the original snapshot. Both attempts had zero provider calls, checkpoints, runs and answers. |
| PASS | Direct durable custody resolver | A held, undelivered fixture resolved the exact live identity. Substituted account, another account's actual message, mismatched thread or request, a conflicting legacy Project owner, revoked synthetic Preview allowlist eligibility, and legacy missing source or account custody all returned the bounded refusal. PostgreSQL itself rejected erasure of existing source custody. Positive frozen-account resolution was separately observed on A's interrupted attempt. These are resolver or database results; the worker does not call either accepted-custody resolver for Recall. |
| PASS | Shared-worker Recall quarantine | The production local-transport predicate refused both real A/B envelopes. The first-turn model only saw the health tool on this profile. A provider attempt to select the unadvertised history name failed during alias/decision validation, ahead of dispatch. PostgreSQL contained zero history runs. The history executor's post-grant denial was never reached by that call. |
| FAIL | Additional claim that the queued worker saved a reusable provider transcript on its successful tool answers | Independent PostgreSQL readback found `provider_replay_state` absent on all four. A diagnostic assertion requiring that key failed. The live bounded second call and reconstruction on retry passed. The provider contract leaves broader persistence subject to an explicit contract. This observation does not require storing raw provider state. |
| UNPROVEN | Live shared-worker Recall authorization and protected-result reuse | No Recall grant was issued, exercised, revoked or reauthorized in a shared worker. Original accepting-account and source substitution after queue delivery, live Project/eligibility changes on a granted read, and result reauthorization immediately before provider exposure have no positive end-to-end evidence here. The health subject check covers only its generic run. |
| UNPROVEN | Recall continuation and remaining work budget | No search → original-source-open sequence, provider handoff with protected history, or reconstruction of an authorized evidence budget after interruption occurred. Only the original deadline and the single generic command effect were verified. |
| BLOCKED | ADR-112 positive shared-worker dispatch | The evaluated source lacks the accepted-work consumer and governed continuation described below. Local-only execution and the ordinary-chat advertisement gate prevent a positive run under the authorized topology. |

## Missing production integration and subsequent prerequisites

1. **Bind the accepted intent before advertisement.** The methods `resolve_accepted_chat_work_identity` and `resolve_accepted_chat_account` exist in [chat account custody](../../../guardian/core/chat_account_custody.py). Neither has a production call site on this revision. The ordinary worker's `_attempt_matches_task` correlates request, backend task, thread and turn. The generic checkpoint writer checks current thread ownership. Shared-worker Recall still needs Guardian to consume original custody and reconcile live ownership, eligibility, cancellation, terminal state, purpose, scope, exclusions, policy and deadline before advertising or dispatching a history read. [Worker](../../../guardian/workers/chat_worker.py) · [Checkpoint writer](../../../guardian/core/db.py)
2. **Enforce the grant on dispatch, reuse and disclosure.** `_prepare_chat_tool_exposure` checks local transport. `_resolve_ordinary_chat_tools` withholds the Recall grant from the ordinary manifest. The history branch of `_execute_bounded_tool_turn_completion` requires the authorized local transport. The Command Bus can return an existing generic run after comparing subject, command, key and arguments. Positive Recall needs current resource and content-use authorization on retrieval, on completed-result reuse and before provider exposure, including revocation. A worker credential or a queue field cannot supply that authority. [Completion service](../../../guardian/core/chat_completion_service.py) · [Command Bus invoke](../../../guardian/command_bus/invoke.py) · [ADR-112](../adr/112-trusted-worker-account-bound-dispatch.md)
3. **Reconstruct an authorized continuation.** The real worker uses `_run_chat_completion_task_compat`. Its atomic assistant metadata omits the provider replay field written by the separate completion-service writer. The observed retry re-ran the first decision, reconciled its frozen identity and reused the health result. A governed Recall continuation must revalidate the accepted source revision, selected results, current permissions and remaining step, evidence and time budgets before reusing evidence or opening an original. Provider-private state alone cannot authorize it. [Tool-loop contract](../agent-tool-loop-contract.md) · [Provider contract](../provider-tool-turn-boundary-contract.md)
4. **Keep the source revision and other Stage 1 dependencies open.** Stage 1A binds the accepted message ID. Intent-bearing contents can change under that ID. Stage 2 must bind the content revision accepted originally and revalidate it before deriving historical-read intent. Positive imported-message provenance, mixed/unknown-origin handling, strict Project exclusions and deterministic traversal beyond 500 threads with truthful partial coverage also remain open. GOV-01 and GOV-02 Revision 2 continue to govern the campaign. [Stage 1A prerequisite](2026-11-27-accepted-chat-source-custody.md) · [Recall contract](../account-history-recall-contract.md) · [Ratified stages](../README.md#guardian-recall-temporal-recollection-and-imprint_zero)

## Reproduction and validation

Host for this run was macOS 27.2.1 arm64. Dependencies were Python 3.11.14, PostgreSQL 17.6, Redis server 8.6.1, psycopg 3.3.6, SQLAlchemy 2.1.6, Alembic 1.20.1, Redis client 7.0.0, FastAPI 0.119.1, Starlette 0.48.0, Pydantic 2.14.1, httpx 0.28.1, Uvicorn 0.54.0 and pytest 9.2.0. The surrounding regression environment included fakeredis 2.39.0 and lupa 2.8. The new integration launches in a clean child interpreter and requires the native server binaries on PATH. The fixture tears down its PostgreSQL, Redis and worker on exit. The schema graph contains 154 revisions with the single head `c4e9b1a7d263`. Independent SQL against the migrated validation database returned that same head.

From the repository root, with the repository Python dependencies and the PostgreSQL server utilities, run the following. The first test provisions its own services regardless of ambient database URLs. For the surrounding selection, this run pointed the validation environment at a second disposable local pair. The following records the effective paths and arguments for the focused run. The temporary paths identify this run and can be replaced with fresh local paths for reproduction.

```sh
proof_repo=/private/tmp/codexify-cx-recall-01c-8971
proof_data=/private/tmp/codexify-01c-services.zbZbc1IV
proof_python=/Volumes/Dev_SSD/Codexify-main/.worktrees/feat-auto-20261023-5ef3356f/.qual-venv311/bin/python
export PYTHONPATH="$proof_repo:$proof_data/deps"
export CODEXIFY_DISABLE_DOTENV=1 GUARDIAN_ALLOW_DUMMY_SETTINGS=1
export STORAGE_BASE_PATH="$proof_data/media" REDIS_URL=redis://127.0.0.1:56489/0
export TEST_DATABASE_URL="postgresql://proof_owner@/recall_01c_validations?host=$proof_data/socket&port=54489"
export DATABASE_URL="postgresql+psycopg://proof_owner@/recall_01c_validations?host=$proof_data/socket&port=54489"
export GUARDIAN_DATABASE_URL="$DATABASE_URL"
cd "$proof_repo"
"$proof_python" -m alembic -c backend/alembic.ini upgrade head
```

Below, `python` denotes that interpreter. The focused invocation supplied `PYTEST_ADDOPTS="--junitxml=$proof_data/packet-focused.xml -rA"`. The architecture and qualification invocations used their own JUnit files for counts.

```sh
python -m pytest -v \
  tests/workers/test_chat_worker_account_isolation.py \
  tests/workers/test_chat_worker_tool_loop.py \
  tests/workers/test_chat_worker_command_bus_store.py \
  tests/core/test_chat_account_custody.py \
  tests/core/test_chat_completion_service_tool_loop.py
python -m alembic -c backend/alembic.ini heads
bash scripts/verification/deny_invalid_git_paths.sh
python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets
python scripts/knowledge_graph/verify_generated_artifacts.py
python -m pytest -q --disable-warnings tests/qualification
python scripts/qualification/generate_registry.py --check
python scripts/qualification/validate_registry.py
ruff check tests/workers/test_chat_worker_account_isolation.py
git diff --check
git diff --cached --check
git status --short
```

| Check | Result |
| --- | --- |
| Requested five-file pytest selection | 129 passed, 0 failed, 0 skipped, 4 warnings. Counts by file in command order were 1, 6, 4, 62 and 56. The new integration supplies the real shared-worker evidence. The four existing files include SQLite custody fixtures, mocked tool-loop paths and store-wiring checks. |
| Architecture and evidence packet tests | 890 passed, 0 failed, 0 skipped. |
| Qualification tests | 42 passed, 0 failed, 0 skipped. |
| Alembic head, tracked paths, generated graph and registry | Passed. The tracked-path gate checked 26,352 staged paths. The registry reported pre-existing stale supported-compose and supported-compose-stock receipts. Registry validation reported zero issues. |
| Scoped lint, diff checks and status | Passed. Only the new test and this proof are included in the change. |

During setup, a sandbox shared-memory denial required running the private database with local service permissions. The client-only Homebrew `initdb` and a missing startup locale each stopped a fixture startup. The test selects the server utilities and sets `LC_ALL=C`. Preliminary provider probes recorded configuration refusals before the deterministic profile and manifest startup settings were complete. A too-broad HTTP counter, empty-argument representation, attempted erasure of immutable custody and duplicate synthetic Project names were corrected in the fixture. The committed assertions count actual health GETs, compare the typed command arguments, exercise the immutability trigger, and allocate unique Projects. The initial architecture run had two failures because the sandbox denied its temporary calibration worktrees. The complete gate passed with those worktrees available. The separate failed transcript observation is retained in the matrix.

ADR alignment covers [005](../adr/005-runtime-mode-and-account-boundary-invariants.md), [016](../adr/016-continuity-governance-surface-contract.md), [081](../adr/081-project-ownership-authority.md), [084](../adr/084-unified-account-owned-memory-store.md) and [112](../adr/112-trusted-worker-account-bound-dispatch.md). This packet changes the test and the dated evidence only. The release authority remains [current state](../00-current-state.md). **Private Preview HOLD.**
