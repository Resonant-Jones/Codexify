# Claude import Project routing recovery runbook

Status: rehearsal plan only. No Air, Private Preview, private export, or live
database was accessed for this runbook. A separate explicit approval is
required before any live execution.

## Scope and authority

The supplied Air evidence describes exactly 63 Anthropic-origin threads and
784 messages still assigned to legacy Project `76`; account-owned Project `77`
is empty, and a retry added zero rows. These identifiers and counts are a
requested recovery target, not a fresh measurement by this rehearsal.

The intended action is a placement correction that preserves canonical thread
and message IDs. It does not import source Project records, change titles or
content, alter provenance, or recreate records. The importing account must be
resolved from authenticated account authority and independently confirmed as
the owner of Project `77`. Project name is display metadata, not authority.

## Preconditions

Before an approved live window, use the supported operator's read-only
database connection and verify all of the following without selecting message
content:

1. The database and host are explicitly identified as the intended Air
   environment; this runbook must not be pointed at Private Preview.
2. Project `77` exists, belongs to the resolved importing account, is active,
   and has canonical `system_role = 'imports'`. Project `76` and `77` must not
   be inferred from names.
3. The strict cohort query below returns exactly 63 distinct threads and 784
   messages, all with `origin_system = 'anthropic'`, owned by the resolved
   account, and all currently in Project `76`. Project `76`'s owner is recorded
   separately; its ownership mismatch is evidence of the legacy assignment,
   not authority to widen the cohort.
4. Project `77` has no existing threads or linked import derivatives that
   could collide with the target records. Preserve each thread's archive state.
   If expected counts or the destination ownership check differs, stop.
5. A transactionally consistent backup/snapshot is available and its restore
   path is known. Capture a private recovery manifest of IDs and links; never
   print conversation text or include it in logs, receipts, or this runbook.

## Read-only cohort census

Run this query with `:account_id` bound to the independently resolved account.
It returns counts only:

```sql
WITH selected_threads AS (
    SELECT t.id, t.archived_at, t.project_id
    FROM chat_threads t
    WHERE t.user_id = %(account_id)s
      AND t.project_id = 76
      AND t.origin_system = 'anthropic'
), message_count AS (
    SELECT count(*) AS total
    FROM chat_messages m
    JOIN selected_threads t ON t.id = m.thread_id
)
SELECT (SELECT count(*) FROM selected_threads) AS thread_count,
       (SELECT total FROM message_count) AS message_count,
       (SELECT count(*) FROM selected_threads
        WHERE archived_at IS NOT NULL) AS archived_threads,
       (SELECT p.user_id FROM projects p WHERE p.id = 76)
           AS source_project_owner;
```

Also verify the authenticated account owns every selected thread and owns
active Project `77` with `system_role = 'imports'`. Record Project `76`'s owner
as source evidence. Expected output is 63 threads and 784 messages. Do not use
`title`, `name`, or message content to expand this cohort.

Check the destination is still empty and structurally correct before planning
the move:

```sql
SELECT p.user_id, p.system_role, p.archived_at,
       (SELECT count(*) FROM chat_threads t WHERE t.project_id = p.id)
           AS threads,
       (SELECT count(*) FROM uploaded_documents d WHERE d.project_id = p.id)
           AS uploaded_documents,
       (SELECT count(*) FROM generated_documents d WHERE d.project_id = p.id)
           AS generated_documents,
       (SELECT count(*) FROM media_assets a WHERE a.project_id = p.id)
           AS media_assets,
       (SELECT count(*) FROM uploaded_images i WHERE i.project_id = p.id)
           AS uploaded_images,
       (SELECT count(*) FROM generated_images i WHERE i.project_id = p.id)
           AS generated_images,
       (SELECT count(*) FROM project_document_links l WHERE l.project_id = p.id)
           AS project_document_links
FROM projects p
WHERE p.id = 77;
```

Expected values are the importing account, `imports`, `NULL`, and zero counts.
If Project `77` has been used since the supplied evidence was collected, stop
and rebuild the recovery manifest around the newly observed state.

## Transactional rehearsal and recovery

The repository's executable rehearsal is
`tests/migration/test_claude_import_project_scope_postgres.py::test_exact_cohort_project_recovery_preserves_links_and_reverses`.
It runs through the existing opt-in disposable PostgreSQL fixture and must not
be pointed at Air or Private Preview. The fixture starts with two accounts and
a foreign-owned legacy bucket, imports only synthetic records, and verifies an
exact 63-thread / 784-message set. It creates representative uploaded and
generated documents, media assets, image rows, Gallery aliases, thread-document
edges, project-document links, and an unrelated thread/document control. The
test performs a transaction rollback, commits a synthetic move, reverses only
the captured prior Project IDs, and compares the before-state again.

The invoked rehearsal command is:

```sh
PGUSER=codex_test \
CODEXIFY_RECALL_SOURCE_TEST_PG_SOCKET=/tmp/codexify-recall-01a.<disposable>/socket \
CODEXIFY_RECALL_SOURCE_TEST_PG_PORT=<disposable-port> \
python -m pytest -q \
  tests/migration/test_claude_import_project_scope_postgres.py
```

In a disposable PostgreSQL database, create synthetic Projects with the same
ownership shape and seed 63 threads / 784 messages plus unrelated controls.
Capture the selected thread IDs, message IDs, provenance columns and metadata,
thread-document relationships, document rows and Project-document links,
media/Gallery rows and aliases. Perform the correction inside one transaction:

1. Lock the importing account row and Projects 76 and 77; recheck ownership,
   active state, and the exact cohort counts under those locks.
2. Update only the selected `chat_threads.project_id` values from 76 to 77.
   Preserve `archived_at`, metadata, and every other thread field.
3. For selected thread IDs only, update `project_id` in linked
   `uploaded_documents`, `generated_documents`, `media_assets`,
   `uploaded_images`, and `generated_images` rows whose current project is 76.
   Update matching `project_document_links.project_id` rows only when their
   document ID and type resolve to a derivative linked to a selected thread.
   Keep `thread_documents` rows and their thread/document IDs unchanged.
   Preserve document/media IDs, aliases, bytes, hashes, provenance, import
   lineage, soft-delete state, timestamps, and all attachment/Gallery links.
   Do not move unattached or ambiguously linked records. If the schema cannot
   prove a relationship, stop for a reviewed mapping instead of guessing.
4. Verify the same 63 thread IDs and 784 message IDs remain; provenance and
   message rows are byte-for-byte unchanged; all moved links still resolve;
   unrelated rows retain their original Project; and Project 77 owns every
   selected thread and moved derivative.
5. Roll back the rehearsal, repeat it, then test reversal using the captured
   before-state. Reversal restores only recorded prior Project IDs and links;
   it does not delete or recreate canonical records.

No live SQL is supplied as an executable migration because the link inventory
and exact deployed schema were not inspected. The transaction shape above is
the required review artifact; produce environment-specific statements only
after a disposable rehearsal and independent schema readback.

## Approval gate and post-checks

After synthetic rehearsal, present the exact census, IDs-only manifest hash,
transaction statements, backup/restore reference, and rollback proof for
review. Obtain explicit approval before any Air action. Approval to fix the
importer or rehearse synthetic data does not authorize this recovery.

After a separately approved recovery, verify count and ownership invariants,
preserved IDs and provenance, document/Gallery link resolution, and unrelated
record immutability from a fresh read-only connection. Replaying the same
synthetic or source corpus must add zero thread and message rows. Never report
the recovery as complete from the transaction's affected-row count alone.
