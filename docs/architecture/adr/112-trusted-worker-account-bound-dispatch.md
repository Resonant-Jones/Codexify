# ADR-112: Trusted Worker Account-Bound Dispatch

- Status: Accepted architecture decision; G2.4a dispatch, G2.4b staging/publication, and G2.4c restart recovery implemented and proven on the candidate branch
- Date / accepted: 2026-11-13
- Decision owner and human approver: Resonant Jones
- Scope: trusted Private Preview GitHub/Notion read-only connector pilot and independently authorized continuity reads under GOV-01 and GOV-02 Revision 2. The G2.4 amendment below separately designates the existing Guardian account-import worker for explicitly admitted structured imports.
- Evidence posture: documented-contract / scripted-provider / PostgreSQL runtime proof for G2.4a–G2.4c
- Release posture: HOLD unchanged

The candidate branch implements governed acquisition, private staging, atomic PostgreSQL publication, and fresh-process restart recovery for the structured-import worker. The G2.4c recovery proof uses scripted provider transport and disposable PostgreSQL, including abrupt process termination at eight interruption boundaries. It does not qualify live Notion behavior, Redis delivery/acknowledgment, user-visible import activation, or release readiness. This branch evidence does not change release posture.

## Explicitly admitted structured imports on the Guardian import worker

The G2.4 decision authorizes the existing Guardian account-import worker to resume the reads of one explicitly admitted structured import. Guardian authenticates the accepting account and records the destination Project, operation, exact selected resources, logical connection and authorization epoch (or equivalent invalidation marker). On every execution attempt Guardian resolves that admission and its fenced attempt from canonical storage. A queue delivery identifies work to inspect. It grants no access to credentials or content.

Before each outbound request, including pagination, locator renewal and retries, verify the original accepting account, current Project ownership and availability, original selection, permitted operation and resource scope, current logical connection and grant, cancellation, current attempt ownership and any original deadline. Use the existing Command Bus and provider-specific checks. Keep credentials, signed locators and raw transport envelopes out of durable intent, receipts and logs. Routine credential refresh can continue within the same authorization identity. Disconnect, replacement, reconnection, credential-type changes and loss of required scope deny further access under the old grant. The worker cannot impersonate an HTTP account session or fall back to an operator credential.

Verified private staged bytes may be reused after checking their integrity, original selection and provenance and revalidating current authority. At the first user-visible materialization, one PostgreSQL transaction must fence uniqueness and serialize publication against takeover, cancellation and locally recorded changes to authority. Commit the materialization, original provenance and terminal import receipt together. Listings, indexes and notifications must respect that boundary. External Notion revocation cannot participate atomically in PostgreSQL. Enforce provider outcomes at fetch and recheck local authority at publication. After commit, recover the existing receipt under current visibility authorization without repeating source reads or publication.

The G2.4b implementation uses the existing account-import job checkpoint and isolated import-staging storage for the bounded staged manifest, without creating a separate document or custody authority. Normalized bodies and verified attachment bytes remain outside ordinary media access until canonical storage and the corresponding Guardian records are published. Provider requests and byte verification occur outside the SQL transaction. A single PostgreSQL transaction writes documents, memberships, mappings, attachment assets and occurrence custody, immutable snapshot provenance, explicit incomplete outcomes and the durable terminal execution result. SQL publication may be partial with respect to attachment acquisition when the recorded occurrence outcomes are truthful; authority failures still reject publication. Canonical storage writes are external to PostgreSQL and are guarded by verification and unreferenced-object cleanup, not represented as an atomic distributed transaction. The existing post-publication custody resolver remains valid.

G2.4c exercises the existing startup re-enqueue and worker entry path in fresh OS processes against durable PostgreSQL state. Abrupt termination after admission, during provider traversal and attachment acquisition, after normalization, after verified staging, before publication commit, after commit and before worker return recovers or refuses according to current durable state. Recovered attempts revalidate current account, Project, Connection, selection, cancellation and attempt fencing. A stale worker's failure outcome is fenced by its attempt generation and cannot fail a newer attempt. A terminal receipt prevents reacquisition on repeated delivery. The proof also rejects changed source content and tampered staged bytes without publication, and reads committed content after Notion disconnect and provider HTTP disablement. Provider transport is scripted and queue enqueue/ack transport is harness-controlled; the proof does not establish live Notion qualification or Redis delivery guarantees. Source traversal completeness remains distinct from provider point-in-time consistency. Release posture remains HOLD.

This exception does not authorize connector writes, a scheduler, alternate import executors, production download origins or public activation. The archive worker retains its existing staged-export lifecycle. The G2.3 snapshot receipt remains immutable and current attachment custody remains separately governed. The first-visibility requirement applies to the whole admitted operation, including its selected attachments. Implementation and release qualification require separate proof. Release posture remains HOLD.

For the G2.4a slice, the existing worker invokes the internal `internal::guardian.structured_import.acquire` Command Bus operation with only a durable job ID and fenced attempt generation. Guardian reloads the admitted owner, active Project, exact selection, operation posture, logical Connection continuity, cancellation state and current attempt from durable state before acquisition and before each provider request. The operation is included only in the trusted worker command manifest, requires an ephemeral in-process worker context, and is not an HTTP route or general Connection capability. The normalized acquisition result remains transient to that worker context; this slice publishes no documents, attachment bindings or binary assets. Routine authorized credential refresh preserves the logical Connection binding. This implementation detail records the G2.4a boundary and does not satisfy the later publication or recovery proofs.

## Recall on the trusted Preview worker

**CX-RECALL-IMPRINT-GOV-01 · Ratified by Resonant Jones, 2026-11-25.**
The accepted pilot below covers GitHub and Notion reads. GOV-01 reuses its
in-process, account-bound Command Bus topology for a separately authorized Recall
operation. Connector permissions, the operator key, an authenticated HTTP route
and queue-supplied account fields cannot establish worker authority for Recall.

Before advertising a Recall operation, Guardian must establish the original
accepting account, accepted request and user message, canonical task, live attempt,
Recall grant and purpose, permitted operation and source scope, applicable policy
revisions, exclusions and original deadline. Verify current account eligibility,
Project and thread ownership, resource policy, cancellation and terminal state.
For a potential open, establish the permitted result set before advertisement
and resolve the exact selected object before dispatch. Bind the canonical command
and arguments to the accepted attempt at execution. Command Bus enforces the grant
for every model-selected operation.

Repeat authorization at execution and on every retry. Reconstruct authority only
from canonical accepted-work records and current policy within the original scope
and deadline. Deny stale, revoked, incomplete or mismatched authority, including
on replay of a completed result. Sequential requests from different accounts on a
shared worker must never share grants, results or provider continuation state.

Use a dedicated read-only PostgreSQL role, read-only transactions and bounded,
typed reads. Guardian independently enforces account, Project, resource, purpose
and content-use restrictions. Arbitrary SQL is outside this authority. Verify
asset-store permissions at original-source open.

[Recall](../account-history-recall-contract.md#search-coverage-and-original-source-opening)
owns the evidence grant. The [tool loop](../agent-tool-loop-contract.md#bounded-recall-continuation)
owns sequencing and replay. A two-account shared-worker proof is required before
any Preview worker can exercise this extension.

## Accepted work for recollection

**CX-RECALL-IMPRINT-GOV-02 Revision 2 · Ratified by Resonant Jones, 2026-11-25.**
For an enabled ambient historical read on the trusted Preview worker, bind
Guardian's decision to the original accepting account, canonical task, user
message, turn and live attempt, current Project, source families, recollection
purpose, current policy revisions and original deadline. The standing owner
policy is an input to that decision. Neither background-worker identity nor a
previous grant or provider continuation is sufficient. A missing canonical
binding denies the historical read.

The Context Broker can assemble a bounded set of internal source spans under
that grant. Reauthorize at retrieval, at each original resource and immediately
before provider handoff. On retry, reconcile the accepted task and checkpoint,
remaining budgets, source revisions and current permissions. Discard stale
evidence and deny on revocation, cancellation, expiry or mismatch. Reentry must
preserve one final answer and must never restart the time or work budget.
Prove alternating accounts on the same worker cannot reuse each other's grant,
index candidates, cached packets or provider state. Model-selected operations
still require the GOV-01 Command Bus path. Connector and browser access require
their own authority.

## Context and decision

Guardian-verified, account-bound **in-process Command Bus dispatch** is the
selected mechanism for this bounded pilot. A short-lived worker bearer
credential is not required for this trusted topology. Independently deployed
services or machine/network trust boundaries may justify a separately governed
capability later; no credential protocol is selected here.

Acceptance selects architecture, not an implemented dispatcher, sufficient
existing worker authority, deployment permission, or Private Preview
qualification. The operator approved this decision on 2026-11-13 and explicitly
limited this task to documentation and accepted-job prerequisite reconciliation.
ADR-112 was absent from the canonical index and numbered directory at the
inspected `origin/main` revision before allocation.

## Authorities and evidence

| Concern | Authority | What is not sufficient |
| --- | --- | --- |
| Account identity | Guardian's authenticated canonical account at original request acceptance | Operator key, worker/service identity, account-shaped string |
| Accepted work ownership | Canonical persisted account-to-job relationship and unambiguous request/job/attempt identity, resolved server-side | Queue payload, possession of a job ID, connector ID, caller-supplied account |
| Connector permission | Current owner-scoped connection authorization and provider-specific resource permissions | Catalog visibility, configuration presence, previous successful read |
| Execution authority | Guardian's current eligibility decision for that exact accepted attempt and read command, enforced through Command Bus | A previous attempt, a model request, or an audit record alone |

The worker acts **on behalf of** an account. Processing a job does not turn the
worker into an account principal. Queue delivery is evidence of delivery, not
execution authorization. Guardian remains the authorization authority; user
grants and revocations remain authoritative inputs to its decision.

## Required account-binding boundary

Before any connector credentials or protected data are used, Guardian must:

1. Establish authenticated account authority at original request acceptance.
2. Persist and subsequently resolve the authoritative account-to-job relationship
   and exact job/attempt identity. Do not reconstruct ownership from queue fields.
3. Verify original ownership against current canonical account, thread and,
   where relevant, Project ownership. Missing, stale or conflicting authority
   fails closed; current placement alone cannot silently reassign accepted work.
4. Verify current job/attempt eligibility, including acceptance, terminal state,
   cancellation, deadline and retry/duplicate posture.
5. Verify current account eligibility, permitted scope, connector ownership,
   authorization and revocation, provider-specific resource permissions, and the
   exact read-only command and arguments.
6. Preserve a bounded, secret-free account/request/attempt lineage in the existing
   Command Bus run/event/result and authorized readback surfaces.

These checks apply independently at **each execution attempt**, including a
retry. Prior execution is not continuing authority. No account-to-account,
account-to-operator, or ambient service-credential fallback is permitted.
A warm worker must not retain another account's credential, connection selection,
session, SDK cache or execution context when switching accounts.
Credential material stays outside task records, logs and CommandRun provenance.

## Command Bus orchestration is not HTTP execution

The existing Command Bus remains authoritative for manifest/command eligibility,
invocation policy, permission evaluation, idempotency, CommandRun persistence,
events, result provenance and readback authorization. This decision creates no
independent execution or audit pipeline and modifies no public invocation API.

`guardian/command_bus/invoke.py::execute_invoke` accepts `auth_subject` and
validates actor claims relative to it. It does not independently authenticate
that supplied subject. Its internal branch calls
`guardian/command_bus/internal_dispatch.py::execute_internal_command`; ordinary
HTTP-backed commands instead call
`guardian/command_bus/loopback_http_adapter.py::execute_loopback_request`.
Calling `execute_invoke` in-process therefore does **not** remove the second
HTTP authentication boundary for a normal OpenAPI-backed operation.

The future bounded implementation must connect verified accepted-work authority
to the provider's existing ownership/scope/revocation checks without laundering a
shared operator key into an account session, bypassing route-specific
authorization, or dropping Command Bus/network policy. The current internal
command dispatch is a mechanical precedent, not an authorization grant for all
provider calls. This ADR does not select a generalized ASGI dispatch framework,
new internal authentication protocol, or bearer-token mechanism.

## Accepted-job prerequisite reconciliation

Inspected base: `origin/main` at
`a01a3400549596692930eb54544d3af7501d2d55` (2026-11-13).
These are **code-inspection findings**, not tests or live execution receipts.

**Overall classification: PARTIAL.** The accepted-chat lifecycle has useful
canonical persisted request/attempt/thread binding, but no sufficient complete
Preview connector execution authorization boundary is established. The legacy
GitHub sync path is specifically a **GAP**, not the authority to reuse.

| Source and exact anchor | Finding | Missing authority or checks |
| --- | --- | --- |
| `guardian/routes/chat.py::chat_complete`; `guardian/core/chat_completion_service.py::enqueue_chat_completion` | Authenticated chat acceptance supplies account scope and checks thread access; the enqueue path commits a `ChatCompletionAttempt` before Redis and marks acceptance after enqueue. | This establishes a source path to inspect, not an authorization grant for every queue task or connector. Acceptance-record failure is explicitly handled; row existence alone is not accepted eligibility. Publication precedes accepted_at, so the subsequent implementation must handle that race without assuming atomic acceptance. |
| `guardian/db/models.py::ChatCompletionAttempt`; `guardian/core/db.py::create_chat_completion_attempt`, `mark_chat_completion_attempt_accepted` | PARTIAL canonical candidate: request ID, unique backend task ID, thread ID, turn ID, accepted timestamp, terminal/completion state, deadline/lock snapshot and frozen tool decision. | No direct persisted accepting-account/principal field or connector grant. Account ownership is currently reached through the thread; original-account custody and ownership-change/conflict handling must be demonstrated rather than inferred from a current join. No new table is authorized here. |
| `guardian/core/db.py::_accepted_tool_attempt`, `get_chat_tool_checkpoint`, `freeze_chat_tool_decision` | Checks exact request/task/thread/turn and compares current `ChatThread.user_id` to supplied account; locks the attempt and freezes first command/argument hash. | This helper itself does not check accepted_at, terminal eligibility, deadline, current account status or connector permission/revocation. Comparing a supplied account to a row is not independent original-account proof. |
| `guardian/workers/chat_worker.py::_attempt_matches_task`, `_run_chat_task`; `guardian/core/chat_completion_service.py` tool loop | Existing worker terminal/deadline handling and checkpoint correlation are reusable evidence. | Tuple matcher omits user ID. Queue task identity fields are not account authority. There is no general connector authorizer combining canonical account resolution, live eligibility and provider scope at dispatch. Unbound/direct tasks cannot inherit this pilot authority; no reachable authentication bypass is claimed. |
| `guardian/routes/connectors.py::_schedule_github_sync`, `_run_github_sync`, `connector_sync`; `guardian/db/models.py::ConnectorConfig`, `ConnectorRun` | GAP for accepted account-bound work: in-memory scheduled task, run created as execution begins; run records config/status/timestamps. Existing GitHub sync uses ambient `GITHUB_TOKEN` and writes raw documents. | Neither config nor run records canonical accepting account, prior accepted request/attempt or invocation-scoped connector authorization. This is a distinct legacy ingestion owner, not the read-only pilot job authority. |
| `guardian/connections/notion/router.py::_configured_client`, read routes; `guardian/connections/notion/credentials.py`; `guardian/connections/notion/service.py` | Foreground account-session routes resolve account-owned credential access and bounded provider reads. | No separate authoritative background accepted-job binding; HTTP session authorization cannot simply be skipped in-process. Credential configuration is not job authority. |
| `guardian/command_bus/contracts.py::InvokeRequest`; `guardian/command_bus/invoke.py::execute_invoke`; `guardian/db/models.py::CommandRun`; `guardian/routes/command_bus.py` | Command Bus records subject/actor, arguments hash and idempotency; route readback is subject-bound. | Audit of a supplied subject does not prove the upstream account acceptance. Invocation metadata is not a new accepted-job ownership authority. |

The isolated GitHub Knowledge/local Guardian pilot at commit
`8f731fabcb99c87ce29888d0ec0254f196232fd7` is **not this mainline baseline**.
Its account-scoped GitHub credential/read seam, bounded operations and local-only
tool exposure do not prove Preview worker authority or change the classification.
It preserves the remote/multi-user quarantine; no implementation from that branch
is merged by this documentation task. Inspection anchors include `tests/connections/test_notion_connection.py`
(account-scoped setup/read/disconnect and Command Bus registration),
`tests/core/test_chat_completion_service_tool_loop.py` (grant/checkpoint
boundaries), and the isolated pilot
`tests/connections/test_github_read_adapter.py` and
`tests/core/test_knowledge_tool_execution.py`. They do not prove the proposed
Preview binding; no runtime tests were executed for this documentation task.

### Narrow first implementation prerequisite

Reconcile and prove the existing accepted-chat attempt ownership chain as the
pilot's admission source before wiring provider execution: server-resolve the
canonical owner rather than trusting task.user_id, demonstrate original
account-authenticated acceptance and fail closed on missing/conflicting custody,
and combine accepted/terminal/cancel/deadline/current-account eligibility with
exact attempt/command/argument binding. Then recheck the current provider-owned
connection scope and revocation through the Command Bus boundary.

If the existing attempt/thread chain cannot establish original accepting-account
custody, identify the minimum change to that **existing canonical authority** in
a subsequent bounded task; do not manufacture a parallel authority store or
backfill original acceptance from an arbitrary current account string. This ADR
implements neither persistence changes nor that resolver. Standalone legacy
sync jobs are not admitted by this selection.

The remaining implementation trust-boundary question is how the verified
accepted-work context reaches the existing provider authorization checks while
retaining Command Bus policy and avoiding HTTP account impersonation. The
in-process topology is settled; the detailed adapter and proof remain pending.

## Connector and history boundaries

The connector pilot covers only trusted Private Preview GitHub/Notion `content_search` and
`content_read`. Preserve their provider-specific execution, credential and
resource-permission owners; the legacy GitHub sync owner remains separate.
No connector writes, repository mutations, ingestion/synchronization, memory or
identity mutations, background scheduling, global connector authorization or
default Beta route promotion are introduced.

This mechanism may be reusable, but permission never follows reuse automatically.
The [history recall contract](../account-history-recall-contract.md) retains
request-bound grants, canonical ownership and per-message provenance checks.
The initial runtime excludes imports from its Recall path. The independently
ratified continuity reads at the top of this ADR require their own authority
and shared-worker proof. Selected imported content requires ADR-016 and ADR-084
authorization and approved local inference. Connector approval supplies no
Recall, recollection or imported-content permission.

## Alignment and consequences

- ADR-005 preserves canonical account isolation; ADR-081 preserves independent
  canonical Project and thread ownership, including conflict refusal.
- ADR-024 preserves turn-scoped consultation and user-governed grants.
- ADR-061 keeps transport beneath identity and capability authorization.
- ADR-071 preserves Connections as projection, not a new execution owner.
- ADR-075 preserves bounded Knowledge reads and provider-specific credentials.
- ADR-092 preserves account/operator/service purpose separation.
- ADR-094 supplies invocation-specific revalidation and shared-worker isolation
  principles. Its subject is coding execution credentials; it neither mandates
  connector bearer transport nor grants connector authority.
- ADR-016 and ADR-084 govern consent and source use independently of the connector pilot.

None of these decisions is superseded. The smaller trusted topology avoids an
unnecessary credential service but requires a carefully proven canonical-state
resolver and isolation boundary. Missing proof continues to deny execution.

## Subsequent implementation proof requirements

These future proofs apply to the GitHub/Notion connector pilot. Continuity
proofs are governed by the [campaign gates](../README.md#guardian-recall-temporal-recollection-and-imprint_zero).

1. Account A executes only its authorized read.
2. Account B cannot reuse A's job or connector.
3. Missing/conflicting job ownership fails closed.
4. Revocation before execution blocks the read.
5. Duplicate delivery cannot duplicate effects or widen authority.
6. Retry revalidates current authority rather than inheriting it.
7. Same-worker sequential A/B work preserves credential/context isolation.
8. CommandRun/events retain truthful account and attempt lineage without secrets.
9. Command Bus manifest, policy and permission checks cannot be bypassed.
10. Connector execution excludes imported-history content.

No runtime, migration, configuration, test, deployment or release qualification
is established by this decision. HOLD and both release lanes remain unchanged.
