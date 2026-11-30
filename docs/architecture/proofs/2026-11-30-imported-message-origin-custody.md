# CX-RECALL-01E · Imported message origin custody

**Local candidate. Stage 1 OPEN. Stage 2 GATED. Private Preview HOLD.**

Evaluated mainline `e0fc70a55fd0ac29560772183f31b0f35efd205a` is the conventional merge of PR #1122. The verified baseline has 155 Alembic revisions and the single head `a9d7c2e4b601`. The candidate adds the single successor `d7a4e912c6b0` and has 156 revisions. The commit containing this receipt identifies the evaluated candidate.

## Authority and representation

The account-import worker obtains the account and selected source from the durable running job. The existing OpenAI export adapter forwards the specific job ID to the canonical normalizer. Those two caller changes carry authority evidence through existing calls. They preserve admission, scheduling, checkpointing, transaction orchestration and derived processing. Direct and legacy import calls without a job retain descriptive behavior.

After placement and before updating an existing thread's metadata, `PgDB.require_saved_openai_import` checks the running job, owner, logical source, existing external conversation lineage and current owned active Project under row locks in the existing conversation transaction. `PgDB.create_imported_openai_message` accepts only that transaction's binding. It writes exact normalized text together with `imported_origin_custody='openai_saved_source_v1'` and `extra_meta.imported_message_origin` at INSERT. Unsupported, internal and ambiguous normalized records follow the compatibility path with NULL custody. Admission does not authenticate an OpenAI account or attest to archive authorship or facts.

The assertion uses version 1 and includes `provider`, `source_id`, `conversation_id`, `external_id`, `identifier_kind`, `source_role`, `role`, `normalization_profile`, `source_at`, `source_time_basis`, `acquired_at` and `content_sha256`. The initial profile is `chatgpt_v1_canonical`. The identifier kind is `mapping_node`, and roles are attributed user or assistant roles on normalized plain text. The source time basis distinguishes the message, a conversation fallback and acquisition fallback. The digest covers only the exact normalized UTF-8 bytes. Message bodies continue to live in canonical messages.

The private `verify_imported_message` entrypoint takes server-resolved account, Project, expected logical source and message locator. A single read-only repeatable-read PostgreSQL snapshot checks current ownership, lifecycle, exclusions, lineage and role before reading content for the digest. The returned disposition distinguishes authority denial, unknown, descriptive, conflicting and verified origin, with a separate original-byte result. A matching revision returns an internal locator. Authorization and source-use policy must be checked at use. Verified origin can coexist with a changed revision. Identical restored bytes on the same row establish byte equivalence.

PostgreSQL checks the nullable column and JSON shape, source lineage and mutual exclusion with native custody. The trigger protects custody, its canonical binding, and the stored imported assertion during updates. Unrelated enrichment and authorized content edits remain available. Physical deletion removes the same-row witness. A populated downgrade is refused. The v11 archive preserves the assertion and the stored discriminator as evidence from the source installation. Restore validates lineage, keeps the descriptive assertion, and writes NULL trusted imported custody. The restore report discloses the loss of local verification. Native custody still refuses generic restore.

## Proof matrix

| Cases | Boundary exercised |
| --- | --- |
| P01–P02 | Same-row user and assistant assertion, digest and discriminator under the canonical normalized importer, read after commit through a separate connection. An existing production account-import worker fixture now also checks the saved-source witness. |
| P03–P05 | Unsupported, synthetic, malformed and conflicting evidence, classifier separation, and rejection of ordinary HTTP custody claims. Legacy and structurally identical descriptive assertions remain unproven. |
| P06–P08 | Two accounts, three logical sources, Project movement and strict Project scope, active/archived Projects and thread modeling exclusion. Stored job and logical-source mismatch fail closed. The mixed-conversation adoption regression verifies the original thread is checked before metadata changes. |
| P09 | PostgreSQL content edits return verified origin with changed evidence and no locator. A second connection edits between scope and digest reads. The first read returns a consistent old snapshot, and the next verification detects the change. |
| P10–P12 | Replay preserves original row identity and assertion after a Project move, rejects conflicting content, and leaves legacy NULL unchanged. A forced mid-conversation error rolls back both message writes and thread creation. |
| P13–P14 | SQL constraint and trigger refusal, ordinary enrichment, downgrade refusal, and deletion with same-ID descriptive recreation. |
| P15–P16 | v11 export, older format refusal, descriptive-only restore, re-export and replay, plus v9/v10 and native restore regressions. |
| P17–P18 | Mixed history and existing worker tests enforce native Recall exclusion and the absence of ordinary history dispatch. Source inspection confirms the new writer and verifier add no exposure, inference, or learning call. Existing import-derived processing remains outside this proof. |

## Commands and environment

The proof used Python 3.11.14, repository-pinned SQLAlchemy 2.0.44 and Alembic 1.17.0, psycopg 3.3.6, psycopg2-binary 2.9.13, pytest 9.2.0, PostgreSQL 17.6 and Redis 8.6.1. FastAPI 0.119.1 and redis-py 7.0.0 matched the earlier proof environment. Only synthetic accounts, archives and credentials were used. Disposable services used `/private/tmp/codexify-recall-01a.1jNoo71z`. The private socket database used port 54491. Older import and archive test helpers required a separate disposable loopback PostgreSQL database on port 54492, and the opt-in chunk test used its separate `chunkproof` database. The Redis test service listened on loopback port 56489.

The proof set `CODEXIFY_DISABLE_DOTENV=1`, `CODEXIFY_CONFIG_SOURCE=core`, `GUARDIAN_ALLOW_DUMMY_SETTINGS=1`, `HF_HUB_OFFLINE=1`, `STORAGE_BASE_PATH` to the scratch media directory, and `REDIS_URL` to the disposable Redis. The canonical Alembic URLs pointed to the selected disposable database. `TEST_DATABASE_URL=postgresql://proof_owner@127.0.0.1:54492/postgres` enabled the legacy test adapters. `CODEXIFY_RECALL_SOURCE_TEST_PG_SOCKET` and `CODEXIFY_RECALL_SOURCE_TEST_PG_PORT` selected the socket-only cluster for the custody migrations. `CODEXIFY_TEST_ACCOUNT_IMPORT_POSTGRES_URL=postgresql://proof_owner@127.0.0.1:54492/chunkproof` enabled the real two-session chunk test.

```sh
python -m pytest -v tests/core/test_imported_message_provenance.py \
  tests/migration/test_imported_message_origin_custody_postgres.py \
  tests/migration/test_openai_export_conversation_import.py \
  tests/core/test_message_origin_classification.py \
  tests/core/test_account_history_recall.py \
  tests/routes/test_account_history_recall.py \
  tests/routes/test_message_origin_custody.py \
  tests/services/test_account_openai_import_archive_roundtrip.py \
  tests/services/test_account_restore_message_origin.py
python -m pytest -v tests/migration/test_native_message_origin_custody_postgres.py \
  tests/migration/test_accepted_chat_intent_revision_postgres.py \
  tests/workers/test_chat_worker_account_isolation.py \
  tests/routes/test_account_import_chunk_routes.py \
  tests/rag/test_account_import_chunks_postgres.py \
  guardian/tests/routes/test_hosted_room_guest.py
python -m alembic -c backend/alembic.ini upgrade head
python -m alembic -c backend/alembic.ini heads
psql -XAt -h "$proof_dir/socket" -p 54491 -U proof_owner -d postgres -c 'select version_num from alembic_version'
python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets tests/qualification
python scripts/knowledge_graph/verify_generated_artifacts.py
python scripts/qualification/generate_registry.py --check
python scripts/qualification/validate_registry.py
bash scripts/verification/deny_invalid_git_paths.sh
git diff --check
git diff --cached --check
git status --short --branch
```

| Validation observed | Result |
| --- | --- |
| Nine-file provenance selection | 294 passed, zero failures, errors or skips |
| Six-file regression selection | 98 passed, zero failures, errors or skips |
| Final standalone v11 and PostgreSQL migration rerun | 5 passed, zero failures, errors or skips |
| Architecture and evidence packets | 890 passed, zero failures, errors or skips |
| Committed-tree architecture, evidence packets and qualification | 932 passed, zero failures, errors or skips |
| Migration and independent PostgreSQL readback | Upgrade from empty and from the parent succeeded. PostgreSQL 17.6 reported `d7a4e912c6b0` with no TCP listener on the canonical proof cluster. |
| Generated artifacts, qualification projection and tracked paths | Passed. The prior Compose receipts are stale with 91 and 309 changed paths. |
| Scoped Ruff and commit hooks | Four new Python files passed Ruff. Compared with the evaluated base, the existing changed Python files added no Ruff diagnostics. Applicable commit hooks passed. |

The first test runs exposed two fixture compatibility issues. The legacy
import helpers encode Unix socket paths in Alembic configuration, and an
older import fixture predates message `user_id`. The disposable loopback
database preserved the helpers' configuration contract. The legacy projection
now reaches the owner on schemas that carry it. An initial native-reader
regression also caught direct dependence on the new column at an older
migration. The final native reader classifies the mandatory imported assertion
and uses its existing metadata guard before fetching excerpts. The first hook
run reformatted touched files and uncovered two existing generator annotations
and one existing lint violation. Those were corrected inside the scoped files.

Independent read-only reviewer `/root/recall_01e_security` recorded **PASS**
on the staged code and proof snapshot `da6fa11dd0428afcf8ce251c2386c81e6fef356a`.
The initial review found that conflicting legacy source metadata could select
an established thread for a different external conversation. The final guard
checks the existing thread and message lineage before changing metadata.
The final review covered the transaction-bound writer, concurrency,
same-row and generic-metadata controls, export/restore, native Recall
quarantine and deletion. The subsequent source adjustments parenthesized an
unchanged DDL string and placed fixture lint annotations on the affected lines.

## Disposition

Positive shared-worker Recall authorization and provider continuation, legacy imported verification, imported treatment and consent, deterministic coverage, Temporal Recollection, and Imprint_Zero remain separate. ADRs 005, 016, 081, 084, 112 and 114 still control. The strict Project boundary is preserved by requiring the current permitted canonical Project for this verifier.

## Candidate files

- `backend/rag/chatgpt_migration.py`
- `backend/rag/openai_export_conversation_import.py`
- `docs/architecture/00-current-state.md`
- `docs/architecture/account-export-restore-contract.md`
- `docs/architecture/account-history-recall-contract.md`
- `docs/architecture/adr/016-continuity-governance-surface-contract.md`
- `docs/architecture/proofs/2026-11-30-imported-message-origin-custody.md`
- `docs/qualification/registry.json`
- `guardian/core/db.py`
- `guardian/core/imported_message_provenance.py`
- `guardian/core/message_origin_classification.py`
- `guardian/core/pgdb.py`
- `guardian/db/migrations/versions/d7a4e912c6b0_imported_message_origin_custody.py`
- `guardian/db/models.py`
- `guardian/routes/chat.py`
- `guardian/services/account_export.py`
- `guardian/services/account_restore.py`
- `guardian/workers/account_import_worker.py`
- `tests/core/test_account_history_recall.py`
- `tests/core/test_imported_message_provenance.py`
- `tests/migration/test_imported_message_origin_custody_postgres.py`
- `tests/migration/test_openai_export_conversation_import.py`
- `tests/routes/test_message_origin_custody.py`
- `tests/services/test_account_openai_import_archive_roundtrip.py`
