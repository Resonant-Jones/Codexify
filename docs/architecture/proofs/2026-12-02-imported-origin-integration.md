# Imported-origin custody and Guardian Role integration

**Local reconciliation PASS. Stage 1 OPEN. Stage 2 GATED. Private Preview HOLD.**

The original baseline was `e0fc70a55fd0ac29560772183f31b0f35efd205a`. The [01E implementation receipt](2026-11-30-imported-message-origin-custody.md) covers `a6c8d9a88598d984216ad4b520d6b51129268e5d`. The [R1 repair receipt](2026-11-30-imported-message-materialization-binding.md) covers its direct successor `6515c353ac0bdbb762b811d9b7a5290cc118e619`. The earlier publication review found that a running job and matching scope could be paired with unrelated normalized records. R1 bound the verified materialization to each eligible normalized record and updated the v11 round-trip fixture to obtain its witness through the real worker. R1 runtime and tests match security review snapshot `20956614567255548bb36dc97eb9cf97b6071438`.

## Source reconciliation

Merge `35be6f7a07ab1b3856b0405de349ea83140cf892` has R1 as its first parent and PR #1123 mainline `cd9ba8934a56d1befde9f5598214272d03e5631f` as its second. The mainline delta matched all ten expected paths. Both lineages touched the qualification registry. The source merge temporarily retained the R1 projection. Every other blob in the 29-path cumulative custody delta and the ten-path Guardian Role delta matched its respective parent. This includes the historical receipts and all runtime, migration and test changes. The evidence commit records the canonical projection generated against the committed merge. Both Compose receipts remain stale.

## Fresh combined-tree proof

| Selection | Passed | Failed | Errors | Skipped |
| --- | ---: | ---: | ---: | ---: |
| Twenty-file custody, account, native Recall, archive and Guardian Role selection | 454 | 0 | 0 | 0 |
| Completion-service and worker tool loops | 62 | 0 | 0 | 0 |
| Architecture, evidence packets and qualification | 932 | 0 | 0 | 0 |

The real staged import worker read verified loose inputs and ZIP shards into canonical PostgreSQL. Authentication of parser output, both SQLite spools and normalized records survived integration. Direct ingestion with matching job IDs left custody NULL. Substituted inputs failed, and interruption between conversation commit and checkpoint resumed under the same job while preserving the witness. The locked writer still checks current job, account, logical source, thread and Project authority. Archive v11 exports descriptive lineage and generic restore writes NULL trusted custody. Native Recall continues to exclude imported evidence.

Guardian's protective role is platform-owned. The identity and prompt tests exercise persona presentation and fallback composition. Prompt assembly supplies no import credential, accepted-work identity or Recall grant. ADRs 005, 016, 058, 081, 084, 112 and 114 continue to govern.

## Environment and commands

Disposable PostgreSQL 17.6 used a private Unix socket on port 54491 and a separate loopback cluster on 54492 for legacy helpers, including a dedicated chunkproof database. Redis 8.6.1 listened on loopback port 56489. Python 3.11.14, pytest 9.2.0, SQLAlchemy 2.0.44, Alembic 1.17.0, psycopg 3.3.6, psycopg2-binary 2.9.13, FastAPI 0.119.1 and redis-py 7.0.0 matched the prior proof. The environment used the [original receipt's explicit disposable connection settings](2026-11-30-imported-message-origin-custody.md#commands-and-environment). Both empty clusters upgraded successfully. Independent PostgreSQL readback returned `d7a4e912c6b0`, matching the sole Alembic head across 156 revisions.

```sh
git merge --no-ff --no-commit cd9ba8934a56d1befde9f5598214272d03e5631f
python scripts/qualification/generate_registry.py
python -m alembic -c backend/alembic.ini upgrade head
python -m alembic -c backend/alembic.ini heads
psql -XAt -h "$d/socket" -p 54491 -d postgres -c 'select version_num from alembic_version'
python -m pytest -v \
  tests/core/test_import_materialization_binding.py \
  tests/workers/test_account_import_worker.py \
  tests/migration/test_openai_export_adapter.py \
  tests/migration/test_openai_export_conversation_import.py \
  tests/migration/test_imported_message_origin_custody_postgres.py \
  tests/core/test_imported_message_provenance.py \
  tests/core/test_message_origin_classification.py \
  tests/core/test_account_history_recall.py \
  tests/routes/test_account_history_recall.py \
  tests/routes/test_message_origin_custody.py \
  tests/services/test_account_openai_import_archive_roundtrip.py \
  tests/services/test_account_restore_message_origin.py \
  tests/migration/test_native_message_origin_custody_postgres.py \
  tests/migration/test_accepted_chat_intent_revision_postgres.py \
  tests/workers/test_chat_worker_account_isolation.py \
  tests/routes/test_account_import_chunk_routes.py \
  tests/rag/test_account_import_chunks_postgres.py \
  guardian/tests/routes/test_hosted_room_guest.py \
  tests/core/test_chat_completion_service_identity_wiring.py \
  tests/system_prompt/test_system_prompt_builder.py --junitxml="$d/s0.xml"
python -m pytest -v \
  tests/core/test_chat_completion_service_tool_loop.py \
  tests/workers/test_chat_worker_tool_loop.py --junitxml="$d/s1.xml"
python -m pytest -q --disable-warnings \
  tests/architecture \
  tests/evidence_packets \
  tests/qualification --junitxml="$d/s2.xml"
python scripts/knowledge_graph/verify_generated_artifacts.py
python scripts/qualification/generate_registry.py --check
python scripts/qualification/validate_registry.py
bash scripts/verification/deny_invalid_git_paths.sh
git diff --check
git diff --cached --check
git status --short --branch
```

The generated-artifact check initially overlapped the architecture test that deliberately inserts a temporary `hand_edited` marker. Running the verifier after that test restored the fixture produced a clean PASS. Registry validation reported zero issues. Applicable commit hooks and tracked-path checks ran locally.

## Independent review and remaining gates

Independent reviewer `/root/recall_01e_security` reported **PASS** for merge `35be6f7a07ab1b3856b0405de349ea83140cf892`, tree `f6dca1fdd99772be59412f80930b0fecb71fba78`. The reviewer checked both parent lineages, the original job-to-record finding, the writer, replay, v11 restore, Guardian Role fallback, actor identity, Recall exclusion, registry projection and release posture. The reviewer performed read-only source and registry inspection. The test results above come from executor runs.

Write-time staging and extraction assume a worker-owned private workspace. Hostile concurrent directory replacement during a write remains outside the proof. Source roles remain historical attribution. Existing imported history still requires independent verification. Deterministic traversal, positive shared-worker Recall authorization and integrated Stage 1 qualification remain open. Publication, human merge approval and release qualification are separate gates.
