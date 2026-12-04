# CX-RECALL-01D · Accepted chat intent revision

**Local implementation and disposable PostgreSQL proof. Stage 1 OPEN. Stage 2 gated. Private Preview HOLD.**

The branch `codex/recall-01d-accepted-intent-revision` was evaluated from mainline `8971c2c1ec51070f4f31957eb204683ab8087009`. The parent contains PR #1107 at `91eb014af9d1ca2f1f070e930a3311435813530a`. The earlier 01C shared-worker receipt was available on the separate local candidate `3b8e366636f0c22617839b6c8a8b81b50e2ccafd`. Its integration test is absent from this tree. The present evaluation covers the bounded intent prerequisite only. The commit containing this receipt identifies the candidate.

## What Guardian binds

The existing Recall interpreter loads one accepted user message by ID. It derives request form, quotation, negation, hypothetical language, subject and temporal phrasing from **`ChatMessage.content` alone**. The verifier covers every UTF-8 byte of that PostgreSQL text, including whitespace, line endings, case, Unicode composition and quoted passages. Text processing used to interpret intent happens after this boundary. Attachments, structured `extra_meta.original_content`, embedding status, queue context, model text, and historical evidence supply no bytes to the verifier. Account, thread, role, kind, native origin, current Project ownership and Preview eligibility are eligibility inputs. Project names used for disambiguation, current policy and the clock used to interpret relative time remain live inputs.

`ChatCompletionAttempt.accepted_intent_revision` is a nullable, deferred PostgreSQL `bytea`. Version 1 is one version byte (1) plus 32 bytes of SHA-256. The input to SHA-256, in order, is the ASCII domain `codexify/accepted-chat-intent/v1` followed by a NUL byte, the four-byte unsigned big-endian length of the UTF-8 request ID, the request ID bytes, then the complete UTF-8 content. The request ID separates otherwise equal text on different attempts. The attempt stores no message body. The digest is internal, unkeyed and content-derived. This receipt records its format and boolean checks only. The supported trust boundary includes Guardian and canonical PostgreSQL. The fingerprint proves byte equivalence on the bound source. Cryptographic authorship, a sequence of edits and recovery of the original text are outside that evidence.

The canonical message writers inspected expose no monotonic content revision or requirement to detect an intervening edit that restored the exact bytes. The PostgreSQL proof changes text, observes denial, restores the original bytes on the same live row, and observes equivalence again. Physical deletion has a different outcome.

## Acceptance, resolution and erasure

- **At acceptance**, the ordinary chat route supplies the authenticated account and selected authored turn. The attempt transaction locks and checks the canonical thread and account, takes the existing shared lock on the selected authored message, and includes its native creation custody in that read. The existing body-free source-identity check still runs. Only an eligible ordinary user source with durable native-user creation custody gets a verifier. The fingerprint uses the text from the locked authored row. The attempt and its custody commit together before queue publication. Queue acknowledgement remains a separate lifecycle write.
- **At use**, `resolve_accepted_chat_intent` locks the original attempt and checks its account, request, backend task, thread, turn, source ID, acceptance, terminal state and original deadline. It takes `FOR SHARE NOWAIT` locks on the current thread, account and owned Project while checking live authority. A competing write or erasure can proceed after the resolver refuses contention and releases its attempt lock. The resolver requires a native thread, exact eligible ordinary user source, valid native creation custody and matching revision. One canonical message query supplies both the text compared and the immutable string returned. It checks cancellation and the original work deadline before handing off that string. A later invocation repeats the checks. Missing custody, an unavailable canonical store or a mismatch yields a bounded refusal. Pending acceptance retains its existing retryable refusal.
- **At rest**, the check constraint enforces the supported representation and positive source/account custody. An update guard freezes a populated revision and its identity tuple. Ordinary updates cannot populate a legacy NULL, replace a binding or clear a verifier. The existing deadline and lifecycle contracts still apply. The body-free identity resolver can serve accepted legacy work and omits the revision column. Direct and unbound completions retain their existing lifecycle. Hosted-room and voice work retain their exclusions.
- **On erasure**, one statement-level PostgreSQL deletion trigger clears matching verifiers in the same transaction as a physical message deletion. A partial index supports this lookup. The attempt may retain its Stage 1A source ID. A committed deletion removes the ability to compare guesses against the surviving attempt, even if a later row uses the same numeric ID and text. Rollback restores both source and custody. Thread and account deletion also remove their attempts through existing cascades. The scope is the live canonical database. The account export/restore path does not serialize this attempt verifier. Permanent erasure of UMS records, backups and replicas belongs to the existing retention and erasure contracts.
- **On schema rollback**, the downgrade locks both tables and refuses with SQLSTATE `23514` while any verifier is populated. The failed downgrade retains the source, revision column, guards and Alembic head. After legitimate source erasure leaves zero populated revisions, downgrade and re-upgrade succeed. Migration, retry, redelivery and restoration do not backfill custody.

Migration `a9d7c2e4b601` extends `c4e9b1a7d263`. The evaluated parent had 154 revisions and one head. The candidate has 155 and one head. The PostgreSQL metadata initializer installs the same revision constraint, index and trigger definitions. The ordinary unbound ORM insert now omits the existing optional native-origin column when no value was supplied, preserving the older Stage 1A schema. Explicit native writes keep their previous meaning.

## Observed proof

| Outcome | Boundary | Observation |
| --- | --- | --- |
| PASS | Authenticated HTTP message creation and completion | A synthetic account registered and logged in through Guardian, created an owned Project and ordinary thread, authored a native user message and submitted it with its bearer session. An independent psycopg connection saw the original account, exact source and populated revision before the real enqueue adapter published the task. The acknowledgement was still NULL at this point and populated afterward. The response and queue projection omit the private field. The ordinary provider-transport fixture also omits it. |
| PASS | Migrated PostgreSQL independent readback and SQL writes | A second connection recomputed the documented representation from synthetic bytes. Changed text refused, ordinary metadata enrichment passed, and legacy/direct and marker-only sources retained NULL. SQL attempted short, long and unknown-version representations, missing source/account, retroactive promotion, replacement, clearing and request/task/thread/turn rebinding. PostgreSQL rejected each prohibited write. Checkpoint and terminal writes still succeeded. |
| PASS | Concurrent acceptance and edit | Two independent connections exercised both lock orderings. A third connection observed a real blocker through `pg_blocking_pids`. When acceptance held the source lock first, it bound the original bytes and a retry after the edit refused. When the editor held the lock first, acceptance waited, bound the committed edited bytes and resolved them. |
| PASS | Concurrent resolution and edit | A test observer paused after the production source SELECT. A separate connection committed an edit before comparison finished. The resolver returned the original text from the verified statement. The next resolution refused. The observer controlled scheduling only. |
| PASS | Concurrent resolution and thread erasure | A separate erasure transaction held the thread row. The resolver refused while that lock was still held. The erasure then deleted the thread and its attempt in the same transaction. |
| PASS | Erasure, rollback, schema initialization and downgrade | SQL verified that deletion clears all attempts for that source, preserves a separate source with identical text and rolls back atomically. It also verified refusal after same-ID re-creation, account and thread cascades, immutable writes on the metadata-created attempt table, refusal of a populated downgrade, successful empty downgrade and NULL on re-upgrade. |
| PASS | Ineligible cases and compatibility | Portable resolver tests exercised malformed custody, source or task substitutions, missing original bindings, changed ownership, imported origin, Preview eligibility changes, cancellation, pending and terminal work, expiry, and database failure. Existing ordinary route, attempt, tool-loop and worker tests also passed. These portable tests supply refusal semantics. Locking, migration and durability evidence comes from PostgreSQL. |
| UNPROVEN | Shared-worker Recall authorization and delivery | No production caller consumes the new seam. The existing local history authorizer still performs its own message read. Positive shared-worker grants, revocation at dispatch, result reauthorization, provider continuation and serving qualification remain open. 01C's separate worker test was not imported or rerun here. |

## Reproduction and results

The evaluation ran on macOS 27.2.1 arm64. Python 3.11.14, PostgreSQL 17.6 (Homebrew), psycopg 3.3.6, SQLAlchemy 2.1.6, Alembic 1.20.1, pytest 9.2.0, Pydantic 2.14.1, FastAPI 0.119.1, Starlette 0.48.0, httpx 0.28.1, redis-py 7.0.0, fakeredis 2.39.0 and lupa 2.8. Only synthetic data was created. Real PostgreSQL served a private Unix socket. The route tests used the production authentication, session and queue code with fakeredis. The provider suite used a transport double. The run contacted no serving Preview database or provider.

From the repository root with these dependencies and PostgreSQL server binaries on PATH, the validation environment is reproducible with the following commands. The `01a` directory prefix and socket variables are required by the existing Stage 1A fixture. Each migration test creates its own database.

```sh
export LC_ALL=C
proof_dir=$(mktemp -d /tmp/codexify-recall-01a.XXXXXXXX)
mkdir -p "$proof_dir/socket" "$proof_dir/media"
initdb -D "$proof_dir/pgdata" --auth-local=trust --auth-host=reject \
  --no-locale --encoding=UTF8 --username=proof_owner
pg_ctl -D "$proof_dir/pgdata" -l "$proof_dir/postgres.log" \
  -o "-h '' -k $proof_dir/socket -p 54491" -w start
export PGUSER=proof_owner
export CODEXIFY_RECALL_SOURCE_TEST_PG_SOCKET="$proof_dir/socket"
export CODEXIFY_RECALL_SOURCE_TEST_PG_PORT=54491
export TEST_DATABASE_URL="postgresql://proof_owner@/postgres?host=$proof_dir/socket&port=54491"
export DATABASE_URL="postgresql+psycopg://proof_owner@/postgres?host=$proof_dir/socket&port=54491"
export GUARDIAN_DATABASE_URL="$DATABASE_URL"
export CODEXIFY_DISABLE_DOTENV=1 CODEXIFY_CONFIG_SOURCE=core GUARDIAN_ALLOW_DUMMY_SETTINGS=1
export STORAGE_BASE_PATH="$proof_dir/media"
python -m alembic -c backend/alembic.ini upgrade head
python -m alembic -c backend/alembic.ini heads
psql -XAt -h "$proof_dir/socket" -p 54491 -U proof_owner -d postgres \
  -c "select current_setting('server_version'),current_setting('listen_addresses'),version_num from alembic_version"
python -m pytest -v \
  tests/core/test_chat_accepted_intent_revision.py \
  tests/core/test_chat_account_custody.py \
  tests/core/test_chat_account_custody_persistence.py \
  tests/core/test_chat_account_custody_handoff.py \
  tests/core/test_chat_completion_attempt_persistence.py \
  tests/routes/test_chat_authored_turn.py \
  tests/routes/test_chat_complete_latest_turn_integrity.py \
  tests/migration/test_accepted_chat_intent_revision_postgres.py \
  tests/migration/test_accepted_chat_source_custody_postgres.py \
  tests/core/test_chat_completion_service_tool_loop.py \
  tests/workers/test_chat_worker_tool_loop.py
python -m pytest -v tests/migration/test_native_message_origin_custody_postgres.py
python -m pytest -v tests/core/test_account_history_recall.py tests/routes/test_account_history_recall.py
python -m pytest -v guardian/tests/routes/test_hosted_room_guest.py
python -m pytest -v tests/architecture
python -m pytest -q --disable-warnings tests/evidence_packets
python -m pytest -q --disable-warnings tests/qualification
python scripts/qualification/generate_registry.py --check
python scripts/qualification/validate_registry.py
python scripts/knowledge_graph/verify_generated_artifacts.py
bash scripts/verification/deny_invalid_git_paths.sh
git diff --check
git diff --cached --check
git status --short
pg_ctl -D "$proof_dir/pgdata" -m fast -w stop
```

| Check | Result |
| --- | --- |
| Eleven-file selection above | 227 passed, 0 failures, 0 errors, 0 skips, 38 warnings. The file counts in command order were 34, 63, 26, 11, 7, 15, 2, 6, 1, 56 and 6. |
| Additional native-origin PostgreSQL regression | 24 passed, 0 failures, 0 errors, 0 skips, 63 warnings. |
| Existing Recall and Hosted Room regressions | 123 Recall tests passed (4 warnings) and 59 Hosted Room guest tests passed (49 warnings). Both runs had zero failures, errors or skips. |
| Repository-pinned SQLAlchemy 2.0.44 and Alembic 1.17.0 | A second run of the six new PostgreSQL tests and 59 Hosted Room guest tests passed all 65 tests with zero failures, errors or skips and 70 warnings. |
| Architecture, evidence packets and qualification | The separate runs passed 590, 300 and 42 tests respectively, with zero failures, errors or skips. |
| Alembic and independent SQL | A fresh database upgraded from empty with the repository-pinned Alembic. PostgreSQL readback reported version 17.6, an empty TCP listen configuration and the same single head as Alembic, `a9d7c2e4b601`. |
| Registry, generated artifacts and tracked paths | The registry projection and validator passed. The two Compose surfaces remain stale with 89 and 307 changed paths. The generated-artifact gate passed. All 26,354 tracked paths passed. |
| Git and hooks | Diff whitespace and the installed commit hooks passed. The final candidate contains only authorized paths. |

The pinned rerun placed SQLAlchemy 2.0.44 and Alembic 1.17.0 ahead of the original environment on `PYTHONPATH` and ran `python -m pytest -v tests/migration/test_accepted_chat_intent_revision_postgres.py guardian/tests/routes/test_hosted_room_guest.py`. The final full migration used a second empty disposable database with the same socket and PostgreSQL server. All reported test runs recorded per-file results in pytest's JUnit XML.

During development, the pre-Stage-1B migration test failed on the unmodified parent because the ORM inserted an absent native-origin column as NULL. It passed after preserving omission on unbound inserts. An initial migration fixture reused a Project name and two cases stopped at the uniqueness constraint. Distinct synthetic Project names fixed the setup. An initial eleven-file run had 225 passes and one failed mocked latest-turn regression. Reusing the locked authored-row read and retaining the identity-only query fixed it. The first supplemental Recall and Hosted Room runs stopped during SQLite fixture schema creation. The ORM now compiles the same revision check with the correct binary literal for each dialect, including metadata copied into a fixture. All final PostgreSQL evidence used the PostgreSQL migration or metadata initializer.

Black and isort applied their repository-wide formatting rules to the two previously unformatted, authorized database modules. Pyupgrade removed redundant forward-reference quoting in an existing model annotation. The first hook pass reported those rewrites. The subsequent commit ran the hooks with their default selection.

## Campaign disposition

ADRs 005, 016, 081, 084 and 112 continue to govern runtime/account scope, lifecycle and erasure, Project ownership, authorized account history and trusted worker dispatch. Guardian determines live authority. The attempt owns accepted work and the message owns its content. The revision resolver supplies only the verified user text to a future internal interpreter. Queue fields, native provenance and prior execution supply no Recall grant. The user-facing history tool and Command Bus path retain their local restrictions.

A subsequent reviewed Guardian integration must consume the verified string before deriving a live grant or advertising the history tool. It must apply current policy and ownership at dispatch, reauthorize completed results before reuse and provider exposure, and reconcile the original scope, deadline and remaining budget on retry. Stage 1 also requires positive imported-message provenance and deterministic traversal beyond 500 threads with truthful partial coverage. The 01C ordinary-worker proof still needs separate review and integration. Release remains **HOLD**.
