# Durable native-message origin custody

**CX-RECALL-01B · 2026-11-27 · Local implementation receipt.** The evaluated
base was `b3e18a0305c37877a1726e20e36f05e9772e63e9`, the integrated Stage 1A
revision from PR #1106. Its verified mainline CI completed successfully.
The candidate branch is `codex/recall-01b-native-origin-custody`.
Evaluated runtime and tests commit: `c9727a6cd4ff62cc78db6db50c8e64bd4b4f7b63`.
Release remains **HOLD**.

## Creation and storage boundary

Migration `f6d9b2c4a701` extends `e4b7c2d9a601`. It is the single head
across 145 migrations. It adds nullable `chat_messages.native_origin_custody`
with no positive default and no backfill. PostgreSQL enforces the two
discriminators' role and paired assertion requirements, including a numeric
version and a zoned timestamp. The update trigger prevents custody changes
on any row and prevents rebinding the ID, thread, account, role or reserved
assertion of a witnessed row. Content edits and unrelated metadata updates
retain their existing authority. Deleting the canonical row deletes custody.
Downgrade holds the table lock through its witness check and refuses to remove
the mechanism while a positive witness exists.

| Inspected path | Source custody disposition |
| --- | --- |
| Both ordinary POST routes in `guardian/routes/chat.py` | Pass the resolved canonical account into the guarded user writer. A distinct authentication subject carries no ownership authority. Reject top-level custody fields in the body and metadata before insertion. Legacy local scopes without canonical authentication retain ordinary authored-turn behavior with NULL custody. Non-user roles use generic insertion. |
| `PgDB.create_native_user_message` and `_PostgresGuardianDB.create_native_user_message` | Verify user role, ordinary producer and locked canonical thread owner, reject incompatible source lineage, and insert content, protected assertion and `native_user_v1` atomically for an authenticated account. |
| `PgDB.create_assistant_message_for_completion_attempt` and the queued chat worker | Lock and verify the exact attempt, account/thread linkage, durable acceptance and nonterminal state. Insert the accepted assistant, assertion and `native_assistant_attempt_v1`, then bind its exact ID in the conversation transaction. Duplicate delivery can verify the stored binding and reuse its unchanged row. Turn metadata and a cached completion anchor cannot establish a new binding on the atomic path. |
| Generic `create_message`, `create_chat_message_with_metadata`, completion-service fallback and unbound assistant writes | Omit the positive column. Generic inputs cannot create an authoritative custody field. Receipt linkage on a non-atomic adapter does not stamp custody. |
| `backend/rag/chatgpt_migration.py` import, deduplication, temporal metadata and embedding replay | Generic insertion and import-specific metadata updates keep provider lineage and NULL custody. These paths do not copy the column or replace a native row's content. PostgreSQL prevents overwriting a witnessed assertion. |
| `guardian/core/hosted_room_messages.py`, `guardian/workers/voice_worker.py`, `guardian/agents/store.py`, `guardian/core/core_loop_proof.py` | Hosted Room, voice, coding-result/internal evidence and synthetic proof use direct ordinary/generic inserts. They acquire no positive same-row custody. Participant IDs and sender snapshots exclude hosted messages from the historical reader. |
| Ordinary metadata, embedding worker, content edit, Project move and message/thread/account deletion | Enrichment preserves the protected member. Ordinary embedding updates do not change custody. Content edits do not prove revision identity. Project placement is resolved independently. Existing canonical deletion removes the row and the assistant foreign key clears its binding. |
| Export snapshot, archive parser and low-level restore | Archive v10 carries descriptive custody. Claim-free generic restore may create unproven rows. It refuses positive claims and witnessed destination collisions, including when insertion encounters a concurrent row. |

## Historical screening and portability

The existing candidate query projects custody before fetching any excerpt.
A same-row witness must match the role and protected assertion. A NULL row's
identical assertion JSON does not establish native origin. The accepted
legacy assistant path requires one exact canonical completed-message binding
with valid account/thread identity, request/task/turn identity, acceptance
and no failure/cancellation. A contradictory binding denies. The reader
still excludes imported, unknown and conflicting candidates without sending
their text to the excerpt query. A verified same-row witness resolves
ordinary embedding status, while partial source lineage and `era` still
exclude. The prior grant, Project, thread, result and byte boundaries apply.

The canonical account export selects v10 from the same snapshot that reads
the stored witness. v10 preserves v9 logical OpenAI import sources, Project
mappings and lifecycle state. Explicit v3 through v9 requests refuse to
drop a positive witness. Generic restore refuses the reserved assertion or
any non-null custody claim before writes across v1–v10. Valid ZIP digests,
owner identity, and original-looking IDs grant no creation authority.

## Executed proof

- **Focused suites:** 615 passed, with 85 warnings and no failures, errors
  or skips on Python 3.11.15. This includes 18 custody PostgreSQL tests,
  account A → B → A, exact accepted-source replay, stale-turn HTTP 409,
  queue acknowledgement and deadline checks, and unchanged checkpoint and
  advertisement boundaries. An additional message-route and duplicate-turn
  selection passed 25 tests with 68 deselected and 10 warnings.
- **Migration and writers:** Disposable PostgreSQL 17.6 exercised real
  Alembic upgrade from `e4b7c2d9a601`, model-created schema checks, both
  trusted user adapters, malformed values, all mutation refusals, enrichment,
  deletion and downgrade with and without witnesses. A failed assistant bind
  rolled back the message; provisional, wrong-identity, failed and cancelled
  attempts could not establish custody. Retry preserved both a witnessed row
  and a legacy NULL row.
- **Provenance fixtures and reader:** The hydrated fixture was unchanged.
  Real inserts distinguish P01 and the identical legacy N04 JSON. P08 remains
  eligible only on its exact canonical assistant binding. The reader
  withholds imported and conflicting rows, malformed or unsupported custody,
  attached-to-the-wrong-attempt candidates, foreign accounts and internal
  evidence, and loads only eligible excerpts. Imported/unknown/conflicting
  counts remain content-free.
- **Portability:** Real PostgreSQL export and restore retained v9 Project and
  logical source data in a mixed v10 account. Old versions refused to omit
  custody. Genuine, forged, malformed and unsupported custody claims and
  witnessed destination collisions were refused. Unproven and imported
  round trips remained supported.
- **Lint and formatting:** Ruff introduced zero findings relative to the
  base. Flake8, mypy, Bandit and the tracked-path commit hook passed. Pinned
  Black 26.5.1, isort 5.12.0 and pyupgrade 3.4.0 were run against base and
  candidate. They still report pre-existing whole-file differences, which
  were preserved. Only these three formatter hooks were omitted during the
  source commit after the scoped comparisons.
- **Architecture and evidence packets:** 890 passed with one warning. No failures, errors or skips.
- **Qualification and generated artifacts:** 42 qualification tests passed
  with one warning and no failures, errors or skips. The generated registry
  matches the candidate. Only the Compose changed-path blocker counts changed.
  Both Compose receipts remain stale, and both HOLD verdicts remain in force.
  Knowledge-graph artifact verification and changed documentation links passed.

## Remaining obligations

- Stage 1A authored-turn receipts keep their established compatibility check.
  Accepted account and source IDs identify a request and source. They do not
  establish content revision identity, message provenance or permission to
  retrieve that source after a Project move.
- A worker can still outrun the existing durable acceptance acknowledgement.
  A provisional attempt now refuses the assistant write through the existing
  persistence failure path. No queue scheduling or lifecycle change was
  made. The known psycopg 3 string-ID limitation remains. The real embedding
  proof exercises its canonical numeric-ID database mutation.
- Historical coverage, broader Preview dispatch, imported model exposure,
  cross-installation proof-preserving restore and full campaign qualification
  remain future work. Stage 1C did not start. No publication, deployment,
  serving-database migration, ordinary-chat historical reads or memory
  capability activation was authorized or performed.

[ADR-016](../adr/016-continuity-governance-surface-contract.md) remains the
authority for origin. ADRs 005, 081, 084 and 112 continue to govern account,
Project, memory and accepted-work execution boundaries.

## Changed files

### Runtime

- `guardian/db/models.py`
- `guardian/db/migrations/versions/f6d9b2c4a701_native_message_origin_custody.py`
- `guardian/core/db.py`
- `guardian/core/pgdb.py`
- `guardian/core/message_origin_classification.py`
- `guardian/core/account_history_recall.py`
- `guardian/routes/chat.py`
- `guardian/workers/chat_worker.py`
- `guardian/services/account_export.py`
- `guardian/services/account_restore.py`

### Tests

- `tests/migration/test_native_message_origin_custody_postgres.py`
- `tests/core/test_message_origin_custody.py`
- `tests/core/test_message_origin_classification.py`
- `tests/core/test_account_history_recall.py`
- `tests/routes/test_message_origin_custody.py`
- `tests/routes/test_chat_authored_turn.py`
- `tests/db/test_chat_postgres_deadline.py`
- `tests/db/test_chat_completion_attempt_migration.py`
- `tests/services/test_account_restore_message_origin.py`
- `tests/services/test_account_openai_import_archive_roundtrip.py`

### Documentation and projection

- `docs/architecture/00-current-state.md`
- `docs/architecture/account-history-recall-contract.md`
- `docs/architecture/account-export-restore-contract.md`
- `docs/architecture/2026-11-05-native-message-origin-custody-decision.md`
- `docs/architecture/adr/016-continuity-governance-surface-contract.md`
- `docs/architecture/adr/adr-index.md`
- `docs/architecture/proofs/2026-11-27-native-message-origin-custody.md`
- `docs/qualification/registry.json`
