# CX-RECALL-01F-R1 retrospective classification repair

## Disposition and lineage

The original publication preflight placed 01F on HOLD after a checked archive produced an unsupported-record result when its 1 MiB sample ended inside leading whitespace. Independent reviewer `/root/recall_01f_review` confirmed the defect. This receipt covers local implementation and synthetic verification. Publication requires fresh preflight. Stage 1 remains OPEN, Stage 2 remains GATED and Private Preview remains HOLD.

| Revision | Git identity |
| --- | --- |
| Original 01F baseline (PR #1124) | `e79fe7197cac7b712bbcf04f9f713ccdd3cbaa28` |
| Original 01F candidate | `d5b68d02ac87635015a6adb5922a645e58c02ca8` |
| Repair, direct child of 01F | `6affa52f70783f7ba698f605d071a421734c9ddd` |
| PR #1125 mainline | `ed33f01d89d89a14219ce94e64f3523ce8c05ea2` |
| Reviewed source merge | `b27aee3cb295d3ff3e12fbb5a02190f28e1a1802` |

The merge has the repair as first parent and PR #1125 as second parent. The upstream delta covered seven commits and 22 paths. The generated qualification registry was the sole overlap and sole conflict. The merge temporarily carried the repair parent's projection. The canonical generator then evaluated the committed merge. Git blob comparison verified all ten other 01F paths against the repair and all 21 other incoming paths against mainline. The [original 01F receipt](2026-12-02-retrospective-import-verification.md) retains its original 297-test result. Its 184-test publication selection also predates this correction.

## Reproduction and correction

On the clean original candidate, the private verification entrypoint compared a synthetic legacy message with one owner-supplied loose file. The ordinary JSON was 610 bytes. The second archive contained the identical JSON after 1,048,577 ASCII spaces and totaled 1,049,187 bytes. Each independent SQL readback matched the initial rows. The repaired PostgreSQL test uses the same selection and fixture.

| Input | Original candidate | Repaired candidate |
| --- | --- | --- |
| Ordinary JSON | `supplied_record_match / selected_source_corroboration` | Same match |
| Same record after the padded prefix | `unverified / unsupported_source_record`, no match | `incomplete / classification_prefix_exhausted`, no match |

A verification-only classifier raises `ClassificationPrefixExhausted` when its checked sample contains no decisive prefix and the verified handle has unread bytes. The verifier maps that typed outcome to a content-free reason. A visible opening JSON delimiter allows the existing parser to inspect the checked input. The complete file inventory must be classified before a match can escape. File size alone does not determine the outcome.

The 1 MiB classifier sample, 4,096-file ceiling, 16 MiB per-file ceiling and 64 MiB aggregate ceiling are unchanged. The classifier still uses content signatures for recognized media. JSON/JSONL probing, parser failures and the checked loose-file and ZIP handling keep their existing behavior. Ordinary ingestion uses its existing classifier path. Genuine unsupported records and integrity conflicts retain their distinct dispositions.

## Executed proof

| Cases | Evidence on the repaired tree |
| --- | --- |
| R01–R03, R05 | The ordinary record matches. With 1,048,575 leading spaces, the opening delimiter remains visible and the same record matches. With 1,048,576 or 1,048,577 leading spaces, unread JSON yields incomplete. A supported record with 1 MiB of trailing whitespace still matches. |
| R04 | A fully read mapping lacking an original conversation identity yields `unverified / unsupported_source_record`. Large identified PNG and unrelated valid JSON members allow the ordinary match. |
| R06–R07 | A valid matching file and an opaque unresolved sibling yield incomplete in either lexical order. The checked ZIP-member case also yields incomplete. Each returns an empty match. |
| R08 | The real verifier rejects 4,097 files, a file of 16 MiB plus one byte, and a selection totaling 64 MiB plus one byte with incomplete dispositions. |
| R09 | Independent PostgreSQL reads compare complete rows and row versions in `chat_messages`, `chat_threads`, `projects`, `message_audio_assets`, `openai_import_sources` and `openai_account_import_jobs` before and after each positive and incomplete case. The seeded attachment, legacy NULL custody, routing, contents, metadata and job checkpoints survive. |
| R10–R11 | The twelve-file selection exercised 01F, the creation writer, archive v11 and native Recall exclusions. The upstream selections exercised profile activation, Command Bus readback and exact authored-character rendering. |

PostgreSQL remains canonical. The verifier retains its initial authorized read and its separate, fresh read-only snapshot before returning a positive finding. An original-job-linked correspondence still requires independent historical linkage. A supplied match remains corroboration. The change introduces no durable retrospective evidence, creation custody, historical-read permission or consumer. The private, worker-owned scratch assumption, unknown real-corpus coverage, and deferred evidence lifecycle remain in force. ADRs 005, 016, 081, 084, 112 and 114 continue to govern this operation. PR #1125's Guardian Role and Persona Profile authority remain separate.

## Environment and commands

Tests used synthetic files, PostgreSQL 17.6 and Redis 8.6.1 in disposable instances, with Python 3.11.14, pytest 9.2.0, SQLAlchemy 2.0.44, Alembic 1.17.0, psycopg 3.3.6, psycopg2-binary 2.9.13, redis-py 7.0.0 and FastAPI 0.119.1. The [01F environment](2026-12-02-retrospective-import-verification.md) provided the proof services. A fresh database named `r1_fresh` was used for migration. The governed profile readback used a separate disposable database named `readback_proof`, with `READBACK_TEST_DATABASE_URL` directed to its private `/tmp/cfy-readback-*` socket. In the commands below, `python` is the proof interpreter. The original observation also ran in a disposable, external pytest driver before any source edits.

```sh
# Before the merge
python -m pytest -v tests/core/test_retrospective_import_verification.py tests/migration/test_retrospective_import_verification_postgres.py tests/migration/test_openai_export_adapter.py

# After the merge
python -m pytest -v tests/core/test_retrospective_import_verification.py tests/migration/test_retrospective_import_verification_postgres.py tests/core/test_import_materialization_binding.py tests/migration/test_openai_export_adapter.py tests/migration/test_openai_export_conversation_import.py tests/migration/test_imported_message_origin_custody_postgres.py tests/core/test_imported_message_provenance.py tests/workers/test_account_import_worker.py tests/services/test_account_openai_import_archive_roundtrip.py tests/services/test_account_restore_message_origin.py tests/core/test_account_history_recall.py tests/routes/test_account_history_recall.py
python -m pytest -v tests/core/test_chat_completion_service_identity_wiring.py tests/routes/test_chat_profile_state.py tests/routes/test_command_bus_phase1_invoke.py tests/system_prompt/test_system_prompt_builder.py
python -m pytest -o addopts= -q tests/routes/test_chat_profile_state.py tests/routes/test_command_bus_phase1_invoke.py tests/tasks/test_chat_completion_profile_snapshot.py tests/cognition/test_system_profile_resolver.py tests/routes/test_command_bus_readback_db.py tests/core/test_chat_completion_enqueue_service.py tests/routes/test_account_history_recall.py tests/routes/test_chat_routes.py::test_shared_completion_attempt_captures_real_adapter_request
python -m pytest -q tests/system_prompt

# Historical baseline diagnostic, run separately
python -m pytest -o addopts= -q guardian/tests/test_persona_profile_runtime.py::test_chat_completion_task_uses_backend_temperature_through_completion_routing

pnpm install --offline --frozen-lockfile --ignore-scripts
VITEST_MAX_WORKERS=3 pnpm --dir frontend/src exec vitest run --config vitest.config.ts features/personaStudio/__tests__/personaStudioStore.persistence.test.tsx features/settings/SettingsView.test.tsx features/settings/__tests__/SettingsView.profile-awareness.test.tsx features/settings/__tests__/SettingsView.test.tsx features/settings/components/__tests__/MyGuardianPanel.test.tsx

# Set DATABASE_URL and GUARDIAN_DATABASE_URL to the fresh disposable database
python -m alembic -c backend/alembic.ini upgrade head
python -m alembic -c backend/alembic.ini heads
python -c 'from alembic.config import Config; from alembic.script import ScriptDirectory; print(len(list(ScriptDirectory.from_config(Config("backend/alembic.ini")).walk_revisions())))'
psql -XAt -h "$d/socket" -p 54491 -U proof_owner -d r1_fresh -c 'SELECT version_num FROM alembic_version'

python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets tests/qualification
python scripts/knowledge_graph/verify_generated_artifacts.py
python scripts/qualification/generate_registry.py --check
python scripts/qualification/validate_registry.py
bash scripts/verification/deny_invalid_git_paths.sh
python -m ruff check backend/rag/openai_export_adapter.py guardian/core/retrospective_import_verification.py tests/migration/test_retrospective_import_verification_postgres.py
git diff --check
git diff --cached --check
git status --short --branch
```

## Results and independent review

| Selection | Observed result |
| --- | --- |
| Pre-repair paired observation | 1 passed against the original candidate, reproducing both original dispositions and unchanged SQL readback. |
| Three-file repair selection before reconciliation | 56 passed, including 18 retrospective PostgreSQL cases, with zero errors, failures or skips. |
| Twelve-file combined-tree regression | 300 passed, including all 18 retrospective and 20 creation-custody PostgreSQL cases, with zero errors, failures or skips. |
| Four upstream backend files | 49 passed with zero skips after configuring the disposable readback URL. The first invocation had 48 passed and one missing-URL skip. |
| Eight upstream activation and snapshot selectors | 130 passed with zero skips, including governed activation and owned PostgreSQL receipt readback. |
| Complete system-prompt suite | 29 passed. The four-file selection also exercised exact authored-character rendering through the completion path. |
| Five requested frontend selectors | 72 passed across all five files, using the pinned Vitest 4.0.13 in the frontend/src workspace, pnpm 10.13.1 and Node 22.17.0. This count covers the five requested selectors. |
| Fresh migration and independent SQL readback | Source graph has one head, `d7a4e912c6b0`, and 156 revisions. The fresh database independently returned the same revision from `alembic_version`. |

The suites above overlap. The separate previously documented fake-database diagnostic reproduced its existing failure. Its `_FakeChatLogDB` lacks `_sa_session`, resulting in `tool_checkpoint_unavailable`. The same failure was recorded before PR #1125. The disposable PostgreSQL receipt selectors passed.

Scoped Ruff on the three repair paths returned 16 pre-existing adapter diagnostics. Comparison of per-file code, message and multiplicity against the original candidate found zero additions. The verifier and PostgreSQL test file passed with zero diagnostics. Standard Git commit hooks passed on the repair. During the first attempt Black wrapped the new return expression, and the hook running under the proof interpreter environment reported missing Redis stubs. The formatted line was staged and the full configured hooks passed from the repository's normal Git environment.

**Independent security and architecture review PASS.** Reviewer `/root/recall_01f_review` evaluated source merge `b27aee3cb295d3ff3e12fbb5a02190f28e1a1802` and confirmed closure of the original classifier-prefix finding. The review checked decisive and exhausted prefixes, genuine unsupported input, sibling ordering and ZIP scope, checked bytes, read-only authority, six-table readback, source-parent equivalence, the regenerated qualification projection and release posture. The reviewer inspected the pre-repair observation and focused JUnit result. The executor ran the tests. Both previous Compose receipts retain stale freshness. Human publication and release decisions remain separate.

The architecture, evidence-packet and qualification suites passed 932 tests with zero failures, errors or skips on the combined tree. After the suites restored their fixtures, generated-artifact verification passed, the registry matched the canonical projection, the registry validator reported zero issues, and the tracked-path check passed. The final committed projection and contract suites are also checked during closeout.

The R1-specific files are the shared adapter, private verifier, retrospective PostgreSQL test, Recall contract, current-state document, this receipt and the generated registry. All other candidate and mainline paths were inherited through their existing commits. Publication stays on HOLD pending new preflight against the then-current mainline.
