# CX-RECALL-01F retrospective OpenAI record verification

Evaluated mainline `e79fe7197cac7b712bbcf04f9f713ccdd3cbaa28` includes the conventional merge of PR #1124. This local candidate introduces a private comparison operation on the branch `codex/recall-01f-retrospective-import-verification`. Stage 1 remains OPEN, Stage 2 GATED and Private Preview HOLD.

## Claims and authority

`guardian.core.retrospective_import_verification.verify_existing_imported_message` compares one canonical message with a record selected by its original conversation and mapping-node identity. The caller provides a server-resolved principal, Project, message, selected files or retained job, a monotonic deadline and a trusted record-read policy resolver. Each of two fresh PostgreSQL repeatable-read, read-only transactions invokes the resolver for the actual canonical thread. The resolver must return a decision for that principal object, Project and thread, explicitly allowing source, record and diary reads. The operation separately checks canonical owners, Project ownership conflict and archival state, thread exclusions, source ownership, message kind, raw-envelope restrictions, and incompatible native evidence. No public route, model tool or worker consumes the result.

An **original-job-linked record match** identifies an eligible job whose complete archived input contains the exact record and whose selected-source checkpoint accepted that conversation. A completed or completed-with-warnings job must bind the same account, OpenAI source and conversation. The historical acquisition metadata and the descriptive writer's event time must fall in its recorded execution window. Overlapping accepted jobs that fit the historical acquisition time preclude this stronger attribution. The general checkpoint includes skips. A conversation acceptance and matching archive cannot establish which writer first inserted a pre-existing message. The test deliberately uses the descriptive writer within a synthetic job window.

A **supplied record match** corroborates identity, attributed role, normalized UTF-8 text and available historical times from an explicitly selected archive. An exact supplied copy can meet the stronger class only with independent historical linkage. Manifest comparison covers normalized relative paths, sizes and SHA-256 for every staged member, including the container bytes of a ZIP. Repackaging changes the manifest. A recognized partial original manifest yields incomplete verification. Rows carrying a separate descriptive assertion or creation witness are outside this initial legacy comparator. An unscoped legacy row can be corroborated under its current owner and Project, without creating or assigning a saved source. Missing identities, unknown normalization, unavailable staging, conflicting records, denied scope and incomplete traversal cannot yield a positive result.

## Files, normalization and comparison

Local retained staging must have a canonical job locator, the complete manifest and readable objects at the corresponding storage locators. Each object is read in checked, bounded chunks through the shared materialization reader. Supplied streams are copied into a private operation directory with bounded size and normalized paths. The existing safe extractor derives its member inventory from the verified ZIP handle. Both the classifier and the parser consume freshly verified handles. The verification reader and the import-time signer are sibling types. The verification reader cannot establish a running-job scope or authenticate a normalized record to the canonical writer.

The shared adapter scans every eligible file, including opaque shards and multiple legacy files, with strict identity checks before conversation deduplication, message synthesis and JSON key collapse. Unsupported or overlapping record containers cannot confer uniqueness. Checked JSON takes precedence over weak media signatures. A match requires exhaustive traversal of the selected input under the configured limit or the smaller verification ceiling of 4,096 files, 16 MiB per file and 64 MiB total, including ZIP expansion. Larger evidence sets require a separately evaluated processing budget. Temporary files and the authenticated message-ordering spool are local to the invocation. The operating assumption is a private, process-owned scratch directory.

The canonical mainline selector and `chatgpt_v1_canonical` text/role normalizer run with fact extraction disabled. The verifier excludes internal/hidden records, missing explicit source roles, conflicting aliases and known generated identity formats. The legacy descriptive writer can put source time in `created_at` while `event_at` records insertion time. The verifier compares historical time and the preserved raw message time with the same canonical row and uses its original acquisition time for a source-time fallback. Where acquisition and conversation fallback are indistinguishable, the result preserves that uncertainty. The verification timestamp comes from the final database snapshot.

The initial transaction ends before archive I/O. A fresh authorized read detects intervening edits, moves, deletion, restrictive policy, job changes and conflicting lineage. A positive digest identifies only the exact text seen in that final snapshot. It conveys neither external authorship nor continuing authority. No canonical writes, secret export, excerpt, inference, learning or history-tool activation occur.

## Disposable proof

The environment reproduced the [01E-R1 integration environment](2026-12-02-imported-origin-integration.md). Python 3.11.14, pytest 9.2.0, PostgreSQL 17.6, Redis 8.6.1, SQLAlchemy 2.0.44, Alembic 1.17.0, psycopg 3.3.6, psycopg2-binary 2.9.13, redis-py 7.0.0 and FastAPI 0.119.1 were used. A private Unix-socket PostgreSQL cluster on port 54491 hosted generated proof databases. A second disposable loopback cluster used port 54492 and loopback Redis used 56489. The suite used synthetic records, two accounts, distinct Projects and logical sources. No serving database, production staging or real archive was inspected.

| Cases | Executed proof surface |
|---|---|
| P01–P04 | Eligible retained staged bytes, an exact owner-supplied copy, a repackaged ZIP and an unbound legacy Imports thread. Job status/checkpoint and complete manifest come from PostgreSQL. |
| P05–P07 | Same text under a different conversation, duplicate conversations, mapping keys, original aliases, ambiguous synthetic inputs, partial manifests, corrupt retained bytes, unavailable storage and malformed trailing input. |
| P08–P11 | Owner, source, Project and read restrictions, committed edit/move/deletion between reads, synthetic IDs, unsupported normalization and contradictory origin metadata. |
| P12–P13 | Loose and expanded ZIP member substitutions refused; actual canonical writer and job binding refuse a verification-only reader in a conversation transaction. |
| P14–P16 | Independent before/after SQL compared complete message, thread, Project, saved source, import job and message-linked audio asset rows including their PostgreSQL row versions. Successful comparisons preserve both custody columns and all associations. Side-effect tripwires cover canonical writes, fact extraction and embedding. |
| P17–P18 | Deadline, input size and incomplete traversal can never authorize uniqueness. Existing native Recall regression tests exercise exclusions for imported threads, imported rows and malformed or witnessed origin assertions. |

## Reproduction and validation

From the isolated checkout, use the disposable environment exports in the [01E proof](2026-11-30-imported-message-origin-custody.md) and a socket directory with the fixture's explicit `codexify-recall-01a.` safety prefix. In the commands below, `python` is the proof interpreter and `$d` is the disposable proof directory.

```sh
python -m alembic -c backend/alembic.ini upgrade head
python -m alembic -c backend/alembic.ini heads
python -c 'from alembic.config import Config; from alembic.script import ScriptDirectory; print(len(list(ScriptDirectory.from_config(Config("backend/alembic.ini")).walk_revisions())))'
psql -XAt -h "$d/socket" -p 54491 -U proof_owner -d postgres -c 'SELECT version_num FROM alembic_version'
python -m pytest -v \
  tests/core/test_retrospective_import_verification.py \
  tests/migration/test_retrospective_import_verification_postgres.py \
  tests/core/test_import_materialization_binding.py \
  tests/migration/test_openai_export_adapter.py \
  tests/migration/test_openai_export_conversation_import.py \
  tests/migration/test_imported_message_origin_custody_postgres.py \
  tests/core/test_imported_message_provenance.py \
  tests/workers/test_account_import_worker.py \
  tests/services/test_account_openai_import_archive_roundtrip.py \
  tests/services/test_account_restore_message_origin.py \
  tests/core/test_account_history_recall.py \
  tests/routes/test_account_history_recall.py --junitxml="$d/final-suite.xml"
python -m pytest -q --disable-warnings tests/architecture tests/evidence_packets tests/qualification --junitxml="$d/arch.xml"
python scripts/knowledge_graph/verify_generated_artifacts.py
python scripts/qualification/generate_registry.py --check
python scripts/qualification/validate_registry.py
bash scripts/verification/deny_invalid_git_paths.sh
git diff --check
git diff --cached --check
git status --short --branch
```

The fresh database reached the sole source head `d7a4e912c6b0` across 156 revisions. No migration or archive format changed.

The twelve-file selection passed **297 tests**, with zero failures, errors or skips (118 warnings). Within that total, 24 are 01F core tests, 15 are 01F disposable PostgreSQL tests, and 20 are the existing 01E PostgreSQL regressions. The archive round-trip and restore selections passed 2 and 32 tests respectively. The canonical preservation coverage includes a legacy row inserted before the custody migration as well as post-migration descriptive rows. The architecture, evidence-packet and qualification selection passed **932 tests** with zero failures, errors or skips on the reviewed tree. An early development run failed on the incorrect assumption that the descriptive writer always puts source time in `event_at`. The final tests use the fields written by that path.

After those tests restored their scratch fixtures, the generated-artifact check passed. The canonical registry projection matched, registry validation returned zero issues, and the tracked-path gate passed for 26,371 paths. Both Compose receipts retained stale freshness. The reviewed source and test blobs match the submitted candidate. The only post-review edit records validation and review in this receipt.

```sh
python -m ruff check $(git diff --cached --name-only -- '*.py') --output-format concise
python -m ruff check guardian/core/retrospective_import_verification.py tests/core/test_retrospective_import_verification.py tests/migration/test_retrospective_import_verification_postgres.py
pre-commit run
```

Repository-configured Ruff over all seven changed Python paths exited 1 with 192 findings in three inherited modules. The same paths at the base yielded 193. Comparing diagnostic code, message and multiplicity per file found zero additions. The new verifier and both new test modules passed Ruff. The applicable repository hooks passed, including Black, isort, scoped flake8, mypy, Bandit, secret scanning and path validation. No hook was bypassed.

## Independent review and remaining work

Reviewer `/root/recall_01f_review` placed implementation snapshot `5c65bee632c8b344ed4648214e49da18efd42001` on HOLD. The review identified synthesized attribution, concealed duplicate or unsupported record shapes, generated identity look-alikes, time fallback ambiguity, unbounded retained-object copying and malformed archive handling. These findings led to stricter verification-mode parsing, bounded checked reads of local retained objects and regression cases.

The reviewer withheld approval on `804b4de7e9bbcb2a414f174f13dfc3ddf621838d` for conflicting child-conversation and role fields, and on `5f4bbfcd0a68e07253e2e8104c4aba2fb3653138` for a mapping named only by an alias. The strict adapter now checks all available original conversation identities before rewriting and refuses defaulted roles that conflict with any explicit role. Tests include a second mapping for the target named only through `thread_id` or `chat_id`.

**Independent security and architecture review PASS** on `b4a3a9e126344926bfa5df8635f8acb8d8de4029` by `/root/recall_01f_review`. The reviewer inspected the complete source, test and documentation delta, with specific reconsideration of uniqueness, attribution, checked input, authority, time uncertainty and creation-purpose separation. No substantive finding remained. The review was read-only. The executor ran the PostgreSQL tests. The SHA-256 of the sorted Git tree entries for the seven changed Python files at review is `518cbffacac7018c9f522cff6e39c89a3e5320051f34ae7eeed520f822ea1f24`.

Durable retrospective evidence requires a separate lifecycle decision. An account-scoped observation could bind the canonical message and its verified content revision, the source evidence class and manifest digest, original identifiers, normalization profile, time basis and verification timestamp. Retention, export/restore treatment, erasure, invalidation on change and live authority revalidation need explicit governance before such an observation becomes durable or usable by Recall. Historical source availability across the real corpus remains unknown. Deterministic search coverage, positive shared-worker Recall authorization and integrated Stage 1 qualification remain open.
