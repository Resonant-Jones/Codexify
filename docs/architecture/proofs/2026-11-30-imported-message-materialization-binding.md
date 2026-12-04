# CX-RECALL-01E-R1 · Imported message materialization binding

**Local repair. Publication HOLD. Stage 1 OPEN. Stage 2 GATED. Private Preview HOLD.**

The repair is a direct successor to `a6c8d9a88598d984216ad4b520d6b51129268e5d`.
The evaluated mainline baseline is `e0fc70a55fd0ac29560772183f31b0f35efd205a`.
The [original 01E receipt](2026-11-30-imported-message-origin-custody.md) records the parent candidate's proof. At publication preflight, independent reviewer `/root/recall_01e_security` put it on HOLD. The writer could verify a running job's account, logical source, and current Project while processing normalized records supplied directly by the caller. Job identity alone did not establish derivation from the job's verified archive.

## Authority through materialization

The staging service issues an execution-local object after verifying every admitted manifest entry against its job locator, expected size and SHA-256. It binds the canonical job, account, logical source, manifest and the verified file set. The worker releases the signing key on every exit. Resume loads the durable job and verifies its materialization again.

A selected-source parser copies each contributing file to an anonymous temporary file in bounded chunks, compares its size and digest, and reads the verified handle. The selected-source file inventory requires exact membership. Directory and file opens reject symbolic links. ZIP extraction consumes a verified archive handle and measures and hashes the member bytes as it writes them. The parser rechecks those member bytes before reading them. Existing extraction traversal, duplicate, symlink, file count, and expanded-size checks still apply. Classification and parsing each use verified reads.

The worker uses one in-memory random signing key per materialization. It authenticates parser output written to the message and conversation ordering spools, including row identity and the fields used to order and select records. The importer verifies those rows before reconstruction or normalization. The normalizer consumes the authenticated conversation payload and seals its actual output, including external conversation and mapping identities, attributed and canonical roles, normalization profile, exact UTF-8 text, and source time with its basis. A candidate with synthetic mapping-node identity remains descriptive. No key or credential is durable. Scratch rows contain job-local integrity tags and provide no durable checkpoint authority.

Within the existing conversation transaction, PostgreSQL checks the active job, manifest and locator, account and source, thread and conversation lineage, and current owned active Project. The writer verifies the exact record and profile before minting the existing same-row assertion. A supplied mismatched binding aborts the governed operation before its durable checkpoint. A direct caller with IDs alone can import descriptive records. A witnessed replay requires a fresh verified materialization with compatible lineage and preserves the stored row, original acquisition time, custody, and legitimate Project placement.

The implementation adds disk I/O for checked reads and keeps the existing bounded streaming, per-conversation synthesis, and batch shape. A verified file is held in temporary storage while consumed. The repair adds no durability beyond the existing PostgreSQL custody and job checkpoint. The trust boundary includes the Guardian worker and parser code and canonical PostgreSQL. Arbitrary trusted-process execution and privileged SQL compromise are outside the execution proof.

## Result matrix

| Scope | Observed evidence |
| --- | --- |
| R01–R02 | The real account-import worker staged, admitted and processed synthetic loose files, ZIP shards, and the existing selected-source shard fixture. Independent PostgreSQL readback verified the exact stored message digest and source. |
| R03–R05 | The same descriptive entrypoint with a valid running job and source left custody NULL. Unrelated records with a valid materialization were refused. PostgreSQL writer tests refused altered conversation and mapping identities, roles, text, and source-time basis. |
| R06–R08 | The worker rejected changed loose input, changed expanded ZIP members, additional files, aliases and changed rows in both SQLite spools. The snapshot unit test also verified that an already-checked handle kept the original bytes when the path changed. |
| R09–R10 | Independent materializations used independent keys. Wrong job, account, and source failed scope checks. A refused conversation left the durable checkpoint empty. A failure during the second insert rolled back the entire conversation. |
| R11–R12 | Interruption after a committed conversation and before the durable checkpoint left the same job running. Fresh verified materialization resumed it, committed the checkpoint, and preserved the complete message rows. Existing NULL custody remained NULL on replay. |
| R13–R14 | Existing independent PostgreSQL write guards, deletion and downgrade proof, v11 export and descriptive restore, and native Recall imported-evidence exclusion were retained. |

The archive v11 fixture imports through the admitted worker now. Its previous direct-ingestion fixture could only produce descriptive source metadata under the repaired boundary. The original proof receipt is kept as the historical evidence for its evaluated parent.

## Validation

Python 3.11.14, pytest 9.2.0, psycopg 3.3.6, PostgreSQL 17.6, Redis 8.6.1, SQLAlchemy 2.0.44, Alembic 1.17.0, FastAPI 0.119.1, redis-py 7.0.0 and psycopg2-binary 2.9.13 were used for the disposable proof. The test environment used the socket-only PostgreSQL cluster on 54491, an isolated loopback PostgreSQL cluster on 54492 for legacy helpers and a separate chunk-proof database, and Redis on loopback port 56489. The proof followed the [01E environment configuration](2026-11-30-imported-message-origin-custody.md#commands-and-environment). Both clusters were initialized from the source migration chain. An initial run used a disposable directory name rejected by the existing Recall fixture. The rerun created a new disposable cluster under the exact fixture prefix.

```sh
python -m pytest -v \
  tests/core/test_import_materialization_binding.py \
  tests/workers/test_account_import_worker.py \
  tests/migration/test_openai_export_adapter.py \
  tests/migration/test_openai_export_conversation_import.py \
  tests/migration/test_imported_message_origin_custody_postgres.py \
  tests/core/test_imported_message_provenance.py \
  tests/routes/test_account_import_chunk_routes.py \
  tests/rag/test_account_import_chunks_postgres.py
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
python -m pytest -v tests/rag/test_openai_export_account_import.py
python -m alembic -c backend/alembic.ini upgrade head
python -m alembic -c backend/alembic.ini heads
psql -XAt -h "$proof_dir/socket" -p 54491 -U proof_owner -d postgres \
  -c 'select version_num from alembic_version'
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
| Eight-file materialization authority selection | 108 passed, zero failures or skips |
| Original nine-file 01E provenance selection | 311 passed, zero failures or skips |
| Original six-file regression selection | 98 passed, zero failures or skips |
| Staged intake compatibility selection | 49 passed, zero failures or skips |
| Disposable PostgreSQL migration and readback | Fresh source-chain upgrades succeeded. PostgreSQL reported `d7a4e912c6b0`, matching the single Alembic head across 156 revisions. |
| Generated artifacts, registry and tracked paths | Generated artifacts and tracked paths passed. The canonically regenerated qualification projection retains the stale dispositions for the two prior Compose receipts. |
| Scoped Ruff and commit hooks | The new modules pass Ruff. Scoped comparison against the repair parent found no additional diagnostics in the previously tracked Python files. The repository's applicable hooks pass. |

The selections overlap. The initial PostgreSQL iterations also caught a canonical temporary-path alias on macOS, two expected-diagnostic mismatches, and a remaining unbound metadata-initializer fixture. The final runs use the canonical workspace path and the staged worker for the initializer witness. The first hook run reformatted touched files and exposed a ZIP stream type annotation that was corrected.

## Independent review

**PASS.** Independent reviewer `/root/recall_01e_security` evaluated local snapshot `20956614567255548bb36dc97eb9cf97b6071438`, tree `bfcc8fad69d15160cd2153d46f7cd5d063788bca`. The reviewer inspected the complete authority chain, negative proof cases, canonical write and replay, and v11 compatibility. The review closed the original job-to-record finding. The review also identified an unbound ZIP extraction compatibility drift. The corrected snapshot retains the original resolved write target for unbound extraction and the stricter alias refusal and exclusive creation for bound extraction.

The reviewer confirmed the final correction and reported no actionable finding. The committed runtime and test files match the reviewed snapshot byte for byte. The reviewer inspected source and proof assertions independently. The validation results above come from executor runs.

Write-time staging and extraction still assume the worker-owned private workspace. The evidence does not qualify containment under hostile concurrent replacement of a directory during a write. Parser reads independently verify file membership and the exact bytes before custody is eligible.

## Disposition

**Local repair PASS.**

ADRs 005, 016, 081, 084, 112 and 114 still govern the boundary.
PostgreSQL custody records derivation from the owner-selected archive.
Source attribution carries no external identity certification.
Current account, Project, source-use and consent checks remain independent.
Archive v11 retains descriptive restore semantics. Alembic has one head,
`d7a4e912c6b0`, and 156 revisions.

Legacy imported-history verification, imported Recall authorization, deterministic traversal and coverage, positive shared-worker Recall authorization, Temporal Recollection and Imprint_Zero remain outside this repair. Publication requires fresh preflight evaluation.
