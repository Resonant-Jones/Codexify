# CX-RECALL-01CD · Shared-worker isolation and accepted-intent custody

**Local integration PASS. Stage 1 OPEN. Stage 2 GATED. Private Preview HOLD.**

## Source and lineage

The evaluated common base was `8971c2c1ec51070f4f31957eb204683ab8087009`. The exact 01C and 01D commit objects each have that direct parent. The worktree branch `codex/recall-01cd-reconciliation` started at 01D `50b0b791155756065e4ba0284b384f7559f23dc6`. `git cherry-pick --no-commit 3b8e366636f0c22617839b6c8a8b81b50e2ccafd` applied the original 01C commit, which adds only its worker test and dated receipt. The two files initially matched the original commit byte for byte. The 01D commit is the integration commit's parent and supplies all production, migration, test and documentation changes inherited from that candidate.

The tested runtime and test sources are in Git tree `2a28965b54f084b99113eccda61d544b3a0f365e`, which precedes the addition of this receipt. The commit containing this receipt identifies the local integration candidate. The original receipts retain the findings for their own revisions. [01C receipt](2026-11-29-shared-worker-account-isolation.md) · [01D receipt](2026-11-29-accepted-chat-intent-revision.md)

The exact cherry-pick initially failed the worker test in both its standalone and five-file runs. PostgreSQL refused the attempted clearing of the accepted source with SQLSTATE `23514`. The inherited 01D immutability guard ran first and emitted `Accepted intent binding is immutable`. The original test expected the earlier source-custody message. The single test adaptation requires psycopg `CheckViolation` and either exact immutability diagnostic. It still verifies that the original identity resolves after the refused write. The integration delta adds the two 01C files and this receipt. The prior registry projection remains valid.

## Combined evidence

| Disposition | Boundary | Evidence |
| --- | --- | --- |
| PASS | Ordinary shared-worker isolation | Authenticated A → B → A work reached one real worker and the checks for account, source, Project, provider payload and CommandRun isolation passed on PostgreSQL migrated to the 01D head. Interrupted A work reused its frozen result and original deadline after B's turn. Terminal redelivery was idempotent. The provider transport was deterministic. |
| PASS | Accepted-intent custody and current authority | The independent acceptance and database tests checked that fingerprint custody commits before enqueue, covers the exact accepted UTF-8 bytes, and remains separate from current authorization. The resolver used one source read for verification and return, refused ineligible requests, and respected the original deadline. The standalone worker proof checks identity and isolation on this schema. The authored-turn and migration selections directly verify the fingerprint. |
| PASS | PostgreSQL migration and erasure | A fresh cluster upgraded through the real ancestry. The database reported the single head `a9d7c2e4b601`. The graph has 155 revisions. SQL tests covered legacy NULL, forbidden rebinding, edit races, source erasure and rollback, same-ID recreation, thread and account cascades, and guarded downgrade. The fingerprint establishes byte equivalence. An edit followed by restoration of identical bytes on the same live row remains compatible. |
| PASS | Recall gating | The worker test confirmed that its ordinary tool manifest withheld Recall and produced zero history CommandRuns. The inherited accepted-intent resolver has no production caller. |
| OPEN | Remaining Stage 1 and Stage 2 proof | Positive shared-worker Recall requires a live grant consumer, authorization at dispatch, reauthorization before result reuse and provider exposure, and continuation under the original scope, deadline and remaining budget. Positive imported-message provenance and deterministic coverage beyond 500 threads remain open. |

## Validation

The run used macOS 27.2.1 arm64, Python 3.11.14, PostgreSQL 17.6, Redis 8.6.1, psycopg 3.3.6, SQLAlchemy 2.1.6, Alembic 1.20.1, pytest 9.2.0, FastAPI 0.119.1, Starlette 0.48.0, Pydantic 2.14.1, httpx 0.28.1, redis-py 7.0.0, Uvicorn 0.54.0, fakeredis 2.39.0 and lupa 2.8. The pinned rerun and full migration used SQLAlchemy 2.0.44 and Alembic 1.17.0.

The standalone worker and five-file selection each started fixture-owned socket-only PostgreSQL and loopback Redis, a real worker, and synthetic accounts. The other PostgreSQL proofs used a separate disposable socket-only cluster with no TCP listener. The outer run also used a separate loopback-only Redis. Some route fixtures used fakeredis as in 01D. The disposable services contained synthetic data only.

From the integration worktree, with the recorded Python dependencies and PostgreSQL server binaries first on `PATH`, the environment and commands were as follows. `proof_dir` was `/private/tmp/codexify-recall-01a.OP4YC8l3` for the run. The per-command JUnit files recorded case counts and dispositions.

```sh
export LC_ALL=C
proof_dir=$(mktemp -d /private/tmp/codexify-recall-01a.XXXXXXXX)
mkdir -p "$proof_dir/socket" "$proof_dir/media"
initdb -D "$proof_dir/pgdata" --auth-local=trust --auth-host=reject \
  --no-locale --encoding=UTF8 --username=proof_owner
pg_ctl -D "$proof_dir/pgdata" -l "$proof_dir/postgres.log" \
  -o "-h '' -k $proof_dir/socket -p 54491" -w start
redis-server --bind 127.0.0.1 --port 56489 --save '' --appendonly no \
  --dir "$proof_dir" --pidfile "$proof_dir/redis.pid" \
  --logfile "$proof_dir/redis.log" --daemonize yes
export PGUSER=proof_owner REDIS_URL=redis://127.0.0.1:56489/0
export CODEXIFY_DISABLE_DOTENV=1 CODEXIFY_CONFIG_SOURCE=core GUARDIAN_ALLOW_DUMMY_SETTINGS=1
export HF_HUB_OFFLINE=1 STORAGE_BASE_PATH="$proof_dir/media"
export CODEXIFY_RECALL_SOURCE_TEST_PG_SOCKET="$proof_dir/socket"
export CODEXIFY_RECALL_SOURCE_TEST_PG_PORT=54491
export TEST_DATABASE_URL="postgresql://proof_owner@/postgres?host=$proof_dir/socket&port=54491"
export DATABASE_URL="postgresql+psycopg://proof_owner@/postgres?host=$proof_dir/socket&port=54491"
export GUARDIAN_DATABASE_URL="$DATABASE_URL"
export PYTHONPATH="$PWD:$proof_dir/deps"
PYTHONPATH="$PWD:$proof_dir/pinned:$proof_dir/deps" python -m alembic -c backend/alembic.ini upgrade head
psql -XAt -h "$proof_dir/socket" -p 54491 -U proof_owner -d postgres \
  -c "select current_setting('server_version'),current_setting('listen_addresses'),version_num from alembic_version"
python -m alembic -c backend/alembic.ini heads
rg --files guardian/db/migrations/versions -g '*.py' | wc -l
python -m pytest -v tests/workers/test_chat_worker_account_isolation.py
python -m pytest -v tests/workers/test_chat_worker_account_isolation.py \
  tests/workers/test_chat_worker_tool_loop.py \
  tests/workers/test_chat_worker_command_bus_store.py \
  tests/core/test_chat_account_custody.py \
  tests/core/test_chat_completion_service_tool_loop.py
python -m pytest -v tests/core/test_chat_accepted_intent_revision.py \
  tests/core/test_chat_account_custody.py \
  tests/core/test_chat_account_custody_persistence.py \
  tests/core/test_chat_account_custody_handoff.py \
  tests/routes/test_chat_authored_turn.py \
  tests/migration/test_accepted_chat_intent_revision_postgres.py
python -m pytest -v tests/core/test_chat_accepted_intent_revision.py \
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
python -m pytest -v tests/core/test_account_history_recall.py \
  tests/routes/test_account_history_recall.py
python -m pytest -v guardian/tests/routes/test_hosted_room_guest.py
PYTHONPATH="$PWD:$proof_dir/pinned:$proof_dir/deps" python -m pytest -v tests/migration/test_accepted_chat_intent_revision_postgres.py \
  guardian/tests/routes/test_hosted_room_guest.py
python -m pytest -v tests/architecture
python -m pytest -q --disable-warnings tests/evidence_packets
python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets
python -m pytest -q --disable-warnings tests/qualification
python scripts/knowledge_graph/verify_generated_artifacts.py
python scripts/qualification/generate_registry.py --check
python scripts/qualification/validate_registry.py
bash scripts/verification/deny_invalid_git_paths.sh
python -m ruff check tests/workers/test_chat_worker_account_isolation.py
git diff --check
git diff --cached --check
git status --short --branch
```

| Check | Final result |
| --- | --- |
| Standalone worker / complete 01C | 1 / 130 passed |
| Requested six-file 01D / complete eleven-file 01D | 155 / 227 passed |
| Native-origin PostgreSQL / Recall / Hosted Room | 24 / 123 / 59 passed |
| Repository-pinned migration and Hosted Room rerun | 65 passed |
| Architecture / evidence packets / combined 01C gate / qualification | 590 / 300 / 890 / 42 passed |
| Fresh PostgreSQL and source graph | Readback `17.6 (Homebrew)\|\|a9d7c2e4b601`. One head, 155 revisions. |
| Generated artifacts, qualification registry and tracked paths | Passed. The Compose surfaces retain their stale qualification status at 89 and 307 changed paths. No registry refresh was needed. |
| Scoped Ruff, diff checks, and commit hooks | Passed. |

The final test selections had zero failures, errors or skips. Selections overlap. The original-cherry-pick runs recorded one failed assertion in each of the two 01C invocations before the diagnostic assertion was reconciled.

## Independent review and ADRs

A separate read-only agent reviewer reported **PASS** for local reconciliation. The reviewer independently checked the commit and file boundaries, the migration graph, locked acceptance, the resolver's same-read verification, the erasure and downgrade paths, and the worker proof's account and CommandRun assertions. A follow-up review confirmed the revised assertion still requires the database check violation from a specific immutability guard and preserves the subsequent original-identity check. This was independent code and proof-boundary review. Human release approval remains separate.

ADRs 005, 016, 081, 084 and 112 continue to govern account scope, source lifecycle and erasure, Project ownership, Recall authority, and trusted worker dispatch. PostgreSQL is canonical. Durable custody preserves the original request lineage while live authorization remains a separate decision. The release authority remains the [current state](../00-current-state.md).
