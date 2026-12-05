# G01A — Accepted chat Persona attribution

**Proven-test for the prequeue admission transaction and canonical attempt readback.**
Task `CX-DELEGATION-G01A-ACCEPTED-PERSONA-CUSTODY-2026-12-04` ran on the
`work` checkout. Initial HEAD matched the inspected baseline
`8a9888498d7dfcebf8a1de6fef7c85b8e700d29c` and the worktree was clean.
The attached campaign plan supplied context. The scoped commit containing
this receipt owns the eleven G01A paths.

## Durable evidence

The existing turn-lock capture supplies the queue's two fields. The existing
attempt transaction records version 1, that exact pair, and the subject and
binding IDs when authenticated ordinary-account custody supports them. The
binding must cover the attempt's database creation time. The existing User
row lock, owned revision and canonical source binding govern first use.
`ensure_persona_subject` runs in the same transaction. The attempt retains
the IDs as historical evidence without introducing a deletion dependency on
the mutable profile.

| Observation | Evidence |
| --- | --- |
| Prequeue ordering and readback | The enqueue callback opened a new PgDB connection and read the committed pair and binding before acknowledgement. The pair matched the queued snapshot. After a second revision was authored and selected, another PgDB recovered the original evidence by task ID and by thread, independently of Redis. A separately admitted, already captured revision 1 still resolved while revision 2 was current. |
| Concurrent first use | Two Python threads admitted different attempts on two chat threads using independent PostgreSQL backend PIDs. An observer saw the second backend's User-row `FOR UPDATE` blocked by the first PID via `pg_blocking_pids`. After release both transactions committed. The fixture account had exactly one subject, the profile exactly one binding, and both attempts stored those exact IDs. |
| Ownership and rollback | A missing profile binding blocked publication in the shared enqueue service. Missing and foreign ownership or revision, closed or discontinuous history, and a future binding were refused. A failed attempt insert rolled back first-use subject and binding creation. |
| Compatibility | A predecessor attempt kept SQL NULL. Explicit no-profile and revisionless selections round-tripped as distinct records. Hosted Room owner, Hosted Room guest and ordinary account-less admissions stored the pair with null subject and binding IDs, even when the queue user was the thread owner. |
| Native enforcement | Direct inserts with malformed shape or mismatched source kind, profile, revision, account, subject, binding or time failed. PostgreSQL rejected direct updates that replaced or erased evidence or backfilled the historical row. PostgreSQL returned identical parsed shape checks for the model and the migrated table. |
| Migration and lifecycle | Alembic upgraded the populated predecessor, repeated the upgrade, downgraded with only historical NULL, and upgraded again. A later downgrade with populated custody was refused. The queue-failure and degraded-acknowledgement tests retained their established outcomes. The existing injected-failure, success and retry test passed for the atomic assistant/result link. |

## Validation

Ran from the repository root using Python 3.12.14 in the Codexify environment.
The database fixture created and dropped random `codexify_attempt_*` databases
on a dedicated loopback-only PostgreSQL 15.19 container using psycopg 3 and
Alembic. Queue and lock callbacks were test doubles. No provider ran.

```sh
python -m alembic -c backend/alembic.ini heads
git diff --check

python -m pytest -o addopts='' -v \
  tests/core/test_chat_persona_attribution.py \
  tests/core/test_chat_completion_attempt_persistence.py \
  tests/core/test_chat_account_custody_handoff.py \
  tests/core/test_chat_account_custody_persistence.py \
  tests/core/test_chat_completion_enqueue_service.py \
  tests/core/test_persona_subjects.py \
  tests/tasks/test_chat_completion_profile_snapshot.py

python -m pytest -o addopts='' -v \
  tests/db/test_chat_persona_attribution_migration.py \
  tests/db/test_chat_completion_attempt_migration.py::test_assistant_and_attempt_success_link_commit_atomically
```

| Gate | Result |
| --- | --- |
| Alembic heads | One predecessor `4f89a1c72e6d`; proposed revision was unused. One final head `f2a6b1c9d704`. |
| Patch whitespace | Passed |
| Focused admission and compatibility | 120 passed, 0 failed, 0 skipped |
| Migrated PostgreSQL | 7 passed, 0 failed, 0 skipped, including concurrent first use and the existing atomic linkage test |

The pre-change controls passed all 115 existing focused cases and the one
atomic linkage case. An intermediate fixture assertion counted unrelated
seeded subjects across all accounts. The final counts use the synthetic
account and profile under test.

## Architectural disposition

ADR-082 supplies profile revision and ownership authority. ADR-084 and the
UMS contract supply stable subject and binding semantics. ADR-091 and the
Identity Precedence Contract now describe durable accepted custody. The
thread still governs access, and the native attempt owns its result link.
G01A has no unresolved blocker or file-boundary adjustment.

**G01B is deferred.** Worker corroboration and actual completed-execution
attribution need their own proof. Delegation, provider execution, a live
installation, and portable history remain outside this receipt. The release
gate remains HOLD.

## Independent integration reconciliation

The implementation commit was `6d1821ee3a30b5f74156b5253b610585657ab868`.
GitHub main matched its parent at review. The original implementation reran
at **120 focused passes and 7 migrated PostgreSQL passes**, with zero failures
or skips.

Two existing historical migration tests then exposed an integration regression.
The ORM selected or inserted `accepted_persona_attribution` while those tests
were exercising the schema at `e4b7c2d9a601` or `a9d7c2e4b601`. Both failed
with PostgreSQL `UndefinedColumn` on the implementation commit, and both passed
on its parent in a detached worktree on the same disposable server.

The reconciliation commit leaves the mapped attribute unset on snapshot-less
inserts and defers it on general attempt loads. Both canonical G01A readers
explicitly load it in their attempt query. Admission with a captured selection
still requires a successful database write. The migration and its downgrade
guard are identical to the original implementation.

On the corrected branch, the two G01A commands above passed **120/120** and
**7/7** again. The following additional command passed **7/7** using the
historical fixtures' required private, Unix-socket-only PostgreSQL 15.19 server.
All three suites finished with zero failures and zero skips.

```sh
python -m pytest -o addopts='' -v \
  tests/migration/test_accepted_chat_source_custody_postgres.py \
  tests/migration/test_accepted_chat_intent_revision_postgres.py
```

The Alembic head remained `f2a6b1c9d704`. The patch whitespace check passed.
Code inspection also confirmed that the existing thread task-list route
authorizes the thread before listing attempts. Its receipt projection includes
the new field. The scope of the proof remains admission and canonical readback.

## G01A-R2 ORM compatibility reconciliation

At PR #1128 head `363fc9f578e79c17b426bd71068b62bfacc1310b`,
Architecture Contracts passed. Backend Tests failed while the unchanged
accepted-intent fixture was building portable SQLite metadata. The container
migration job was skipped because it depends on Backend Tests.
[Backend CI failure](https://github.com/Resonant-Jones/Codexify/actions/runs/47392929371/job/145251010993)

The fixture calls `as_generic()` on the mapped column type. SQLAlchemy 2.1.8
infers the bare `TypeDecorator` as the generic type and attempts to
instantiate it. The assertion about the missing `impl` comes from that
base-class instance. The mapped subclass already has an implementation.

The repair delegates `as_generic()` to the wrapped type, which yields
portable JSON with `none_as_null=True`. The original fixture and the new
single-column SQLite regression both failed before the repair and passed
after it. The regression distinguishes SQL NULL from JSON null in the
database and round-trips populated attribution. The mapped type still uses
JSONB on PostgreSQL and omits unassigned attribution on historical inserts.
General ORM loads defer the field, and canonical readers explicitly load it.

The clean backend run also reached a G01A SQLite schema-copy failure in the
Hosted Room invitation fixture. SQLAlchemy copies the CHECK expression but
drops its `ddl_if` condition, which sent PostgreSQL JSONB syntax to SQLite.
The mapped expression now compiles to an object-or-NULL shape check in SQLite,
including in copied metadata. PostgreSQL still compiles the full migration
expression. The mixed-principal invitation case and existing schema-projection
assertion both passed without changes to their fixtures.

| Local validation | Result |
| --- | --- |
| Focused regression and compatibility | 218 passed, zero failures or skips |
| Disposable PostgreSQL 15.19 custody, concurrent first use, atomic linkage and historical migration suites | 14 passed, zero failures or skips |
| Published migration claim | 1 passed |
| Alembic graph and patch checks | Single head `f2a6b1c9d704` across 158 revisions, whitespace clean |

The correction preserves the existing PostgreSQL constraints and triggers,
historical unknowns, and the account and Persona binding authority. ADR-091
continues to govern the attempt. Release remains HOLD.

The local backend CI-equivalent command ran with Python 3.12.14 in a
clean worktree and with disposable PostgreSQL. It reached both ORM
regressions successfully. A workspace-only provider configuration affected
the first run, and the clean run later reached a checkpoint fixture that
requires writable `/var/tmp`. That case passed with write access. The run
resumed from that case and stopped at
`tests/qualification/test_qualification_registry.py::test_committed_registry_is_current`.
The registry generator check passed at the original G01A parent
`8a9888498` and reported drift at the original G01A commit `6d1821ee3`
and the R1 head `363fc9f57`. The registry is outside the R2 file boundary.
The full backend gate and its dependent container migration check require
their own passing CI results on the published head.
