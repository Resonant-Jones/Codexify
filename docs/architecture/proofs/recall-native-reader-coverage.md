# Native PostgreSQL Recall reader: partial execution receipt

**Result: HOLD.** This receipt records a route wiring repair and limited runtime
proof, not completion of RES-43 or permission to activate Recall. The source
baseline is `757d7a4d0` (merge of PR #1139); the enclosing commit contains the
route and test changes described here. The checkout was clean before this work.

## Reconciliation and scope

The `_read_only_session_factory` fallback added for the capability resolver was
not used by the HTTP history search route. The route asked only for `get_session`,
which `PgDB` does not expose. An authenticated route test against `PgDB`
returned 503 before the repair and 200 after using the existing fallback. The
route now starts a PostgreSQL `READ ONLY` transaction before searching; session
closure rolls the transaction back. This does not resolve the 500-thread cap.

The disposable test uses PostgreSQL 15.20, the `pgvector/pgvector:pg15` image,
and the existing native custody fixture's independently created and dropped
per-test database. The fixture upgrades the native custody parent
`e4b7c2d9a601`, independent ORM branches `57d4c1a98e26` and `1b6c8d9e2f40`,
and native custody revision `f6d9b2c4a701`. It seeds synthetic accounts, a
Project, a native message and a second account's Project. No Air or Preview
store or real archive content was used.

The actual authenticated HTTP route and `PgDB` return the same native message
ID for the synthetic query. A supplied foreign account parameter does not grant
access to the foreign Project; the route returns 403 without its title. During
the route's search, `SHOW transaction_read_only` returned `on` and an attempted
Project update failed with PostgreSQL SQLSTATE `25006` inside a savepoint. This
is evidence for this transaction, not a proof of every mutation or authority
boundary requested by RES-43.

Existing limits remain: 500 selected threads, 200 message candidates, 20
returned records, 800 characters per excerpt and 65,536 response bytes. The
existing reader does not report whether its thread or candidate limits exhausted
coverage. Neither deterministic retrieval beyond 500 threads nor truthful
partial/no-match coverage is established by this receipt.

## Validation and remaining work

- Recall core and route regressions: 124 passed.
- The added PostgreSQL route test: 1 passed, no skips, including the read-only
  transaction and foreign Project checks above.
- The combined PostgreSQL route and native custody command passed 25 tests,
  no skips; the subsequently strengthened route test passed separately. The
  earlier accepted custody receipt remains
  [2026-11-27 native custody](2026-11-27-native-message-origin-custody.md).
- Still required: bounded deterministic traversal beyond 500 with truthful
  coverage under concurrent change; exhaustive two-account, excluded Project,
  deleted/revoked source and origin-isolation cases; deadline/database failure
  and traversal-boundary reauthorization on the actual PostgreSQL route; and
  proof of no durable history or memory mutation for the full operation.

UMS remains canonical, Guardian remains the authorization authority, imported
history stays withheld, and historical evidence carries no instruction authority.
No shared-worker dispatch, ordinary-chat activation, deployment or release
claim is established. Air and Private Preview remain HOLD. No new ADR is
proposed; the work is intended to align with ADR-005, ADR-016, ADR-081,
ADR-084 and ADR-112, subject to independent acceptance of the remaining work.
