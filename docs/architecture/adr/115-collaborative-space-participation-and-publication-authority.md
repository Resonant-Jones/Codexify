# ADR-115: Collaborative Space Participation and Publication Authority

## Status

**Status:** Accepted

**Accepted:** 2026-12-24 by Resonant Jones under CX-COLLAB-C0-A. Axis reviewed the complete [published ADR-115 at `1c9c00f1556e45a461d30a77933da5c8ec4fa231`](https://github.com/Resonant-Jones/Codexify/blob/1c9c00f1556e45a461d30a77933da5c8ec4fa231/docs/architecture/adr/115-collaborative-space-participation-and-publication-authority.md) and recommended acceptance. Resonant Jones formally accepted that exact text and authorized documentation-only ratification.

Resonant Jones approved D1–D5 on 2026-12-23 following Axis review of the [published C0 record](https://github.com/Resonant-Jones/Codexify/blob/1f8d84e823617d20e1c93039834c9f7ee09d0107/docs/tasks/CX-COLLAB-C0-architecture-convergence.md). The operator's C0-R Task Spec records that approval. C0 retains its original historical disposition. No accepted decision is superseded. No runtime work, schema, credential, deployment or qualification is authorized. [Release HOLD](../00-current-state.md) remains unchanged.

## Why a decision is needed

A person can read a private document or join a guest conversation without establishing that a second account can edit one published resource. The [C0 evidence matrix](../../tasks/CX-COLLAB-C0-architecture-convergence.md#capability-reconciliation) identifies separate gaps in admission, continuing access, conflict handling and context isolation. The [product contract](../library-projects-spaces-product-surface-contract.md#adr-impact) requires an ADR for publication and revocation storage. This ADR specifies the smallest shared environment using existing domain authorities. A screen, socket or second document copy cannot supply these guarantees.

## D1. One governed workshop

A Space is a governed environment. Conversation is one possible activity. For this milestone Guardian derives one workshop from one durable Hosted Room on one eligible host. The declarative manifest identifies the owner, admission and publication policy, explicit capabilities and a one-entry Room directory. The server resolves the hosting authority, canonical Room ID and provenance of the derivation, marks it `derived_compat` and reconstructs the view from current policy, durable roster and publication records. An unresolved or conflicting source blocks admission. No client-minted identity, standalone Space persistence or implicit grant from a manifest.

Keep the Room's unique backing thread and canonical message store. A owns the Room and the active Project. Verify thread ownership independently and require consistent document, Project and thread bindings. Reject missing, ambiguous or mismatched ownership. Hosting supplies compute only. The [ThreadSpace blueprint](../threadspace-integration-blueprint.md) describes a read-only compatibility projection. All writes here go through independently authorized domain commands. The Room provides a foundation for this experiment only. A first-class Space lifecycle requires a separate approved decision and migration contract.

## D2. Admission and continuing rights

Use one eligible multi-user authority and two independently authenticated humans. [ADR-005](005-runtime-mode-and-account-boundary-invariants.md) keeps each request scoped to its authenticated account. Under [ADR-081](081-project-ownership-authority.md) only the Project's owner column establishes Project ownership. B acts as B against an explicit disclosure. Never impersonate A, traverse A's private corpus or widen generic thread or Project reads. Enforce [ADR-092](092-credential-purpose-and-mixed-principal-authentication-boundary.md) credential purpose and reject mixed lanes before protected lookup. A guest, invitation token, Contact, node or operator credential cannot establish B's account.

1. A issues a private, expiring, single-use invitation naming B's account, workshop and requested rights. Store a verifier and lineage. Delivery and opening grant nothing. Show B the audience, purpose, retention and consequences before consent.
2. Verify current issuer authority, recipient, scope, expiry and non-consumption. Serialize acceptance against cancellation, expiry and competing consumers. Record one terminal acceptance. Resolve a separate scoped participant, then explicitly activate membership and applicable rights. Each decision must be distinguishable even when committed together. An unresolved invitation never permits access.
3. A manages admission, publication and withdrawal. B may read and post in this Room and read and edit only the published note within the current grant. B cannot invite, republish, administer, invoke, approve, retrieve private material or execute tools. Neither participant gains operator privileges. Ordinary messages and mentions trigger no model work.
4. Guardian and the owning service require the current session, active participant, open Room, exact action, target, applicable publication and current policy at every protected effect. Deny on block, expiry, missing evidence or uncertainty. Restrict previews, search, counts, metadata and receipts equally. Do not reveal hidden existence.
5. Track each connection separately. Derive permitted presence from short-lived connections, aggregate tabs by participant and expire abandoned leases. Neither foreground attention nor agent activity establishes presence. Disconnect alone leaves membership unchanged.

## D3. One live note

A explicitly publishes one existing `GeneratedDocument.id` by typed reference. Preserve its UUID, source family, original owner and Project. Record the publisher, Room, audience, purpose, allowed actions, policy generation, validity and withdrawal. Check both publication and participant rights. Show that future revisions are live to that audience before publishing or editing. Withdraw first for private edits. A Project attachment, a thread link, a Library key and an Atlas appearance each convey only their authorized context. Never resolve a colliding uploaded ID by guessing. Unpublishing ends shared access without deleting the source or necessarily closing chat.

**Commit rule.** Every writer, including owner edits, autosave, imports, background work and approved proposals, must use the same domain contract for this target or be prevented from changing it. Serialize deletion, replacement and withdrawal against writes. Bind a durable operation identity to the authenticated actor, authority, typed target, context, expected revision and exact intent. Recheck current authority and compare the expected base in the committing transaction. Atomically persist content, next monotonic revision, contribution history, operation outcome and outbox record in Postgres. Rollback leaves no partial success. Preserve actor, authorizer, writer, time and proposal or attempt provenance without exposing private identifiers or secrets.

**Conflict rule.** At most one distinct edit wins from the same base. Return an explicit conflict to the other authorized writer and preserve the unsent draft for deliberate review and rebase. A revised submission uses a new operation. Never overwrite silently. A lost reply is indeterminate until authorized readback. Identical retries recover the recorded outcome without another effect. Reject changed input under an existing identity. Recheck access before returning any result, including conflicts. After the retry horizon require reconciliation before resubmission.

Whole-note revision checks suffice for two online contributors. Exclude offline merge, CRDTs, operational transformation, duplicate documents and a second synchronization service.

## D4. One resident Familiar

Use one enabled resident Guardian participant presented as the Familiar. Only A may explicitly invoke it for this workshop. Resolve the actor and source message server-side. Preserve [ADR-091](091-durable-chat-completion-attempt-authority.md) request, durable attempt, task and canonical thread binding through Guardian intake, queue, worker and result writer. Keep requester, execution identity and audience separate. B sees only an authorized Room result and gains no access to A's task stream. A display name, persona or accepted task never grants execution rights.

- **Input.** Allow only the selected published revision, authorized Room request and explicitly bounded shared turns. Check cognitive use separately from reading. Exclude both accounts' private history, facts, memory, summaries, sibling resources, private persona instructions, credentials and prior provider sessions. No fallback to ambient owner context.
- **Transfer and disclosure.** Require independent permission for provider transfer, credential use, cost and disclosure to each audience. Show consequences before dispatch. Recheck at intake, dequeue, retrieval, provider send, resume, tool boundary, each delivery and persistence. No general tools or delegated effects. Filter or withhold responses, partial streams, summaries, citations, errors, previews, tool results, patches and persisted derivatives whenever eligibility cannot be established.
- **No implicit learning.** Keep shared derivatives under equal or narrower scope. Prevent silent writes to either person's private memory, facts, Recall candidates, summaries or indexes, including through enabled Project links, background processing and restore. Defer personal transfer. Private retrieval never implies shared disclosure.
- **Approval.** The Familiar proposes one bounded edit. Show A the immutable diff, target, audience, base revision and expiry. Bind one explicit approval to that exact proposal. Recheck actor, authorizer, target, publication, generation, expiry and base at apply under D3. Reject altered, stale, withdrawn or consumed approvals. Record the Familiar as proposer, A as authorizer and the domain writer separately. A completion alone cannot mutate the note.

Owner invocation and exact approval constrain this milestone only. Delegation requires a further decision on authority, consent, credentials, cost and disclosure. Preserve the [collaboration identity](../collab-chat-identity-contract.md), [participant](../contacts-circles-and-collaboration-identity.md) and [sovereign node](../hosted-room-sovereign-node-contract.md) distinctions.

## Withdrawal and recovery

**Order at the authority.** Membership revocation, policy reduction, expiry, closure and unpublication invalidate the affected rights. Preserve accepted invitation history. Fence the old grant generation against every protected effect. If withdrawal commits first, no later effect under that grant may succeed. If the authorized effect commits first, it remains history. Order the final check through commit or irreversible dispatch. A prior check, queue entry or buffered packet is insufficient. Do not acknowledge withdrawal while a competing delivery can still cross that boundary under stale authority.

Apply this rule to reads, mutations, snapshots, replay, open subscriptions, cached reuse, retry, resume, queued and in-flight work, retrieval, provider dispatch, generated output, persistence and outstanding approvals. Stop affected streams, discard buffered and late results, invalidate approvals and cancel dependent work where possible. If an earlier external call cannot be cancelled, suppress further unauthorized effects. Rejoining needs a fresh binding. Closing the sole Room ends workshop participation while retaining the transcript under its retention policy.

Server enforcement has no grace period. Retire affected client views, caches, pending reads and presence within a declared, measured bound for connected clients. A disconnected client must treat state as stale, disable writes and revalidate before reuse. No promise can recall bytes already handed off or human recollection. Prove both orders with synchronized barriers at commit and dispatch, including delayed workers, buffered messages, lost replies and policy changes during replay. Observe the last authorized handoff independently of UI purge time.

| Boundary | Required behavior |
| --- | --- |
| Transport reconnect | Authenticate again. Bind snapshot and coherent cursor to authority, participant generation, policy and typed resource. Deduplicate, handle late commits and repair gaps or expired cursors from a fresh authorized snapshot. Never assume numeric outbox allocation gives commit order. |
| Process restart | Postgres retains Room membership and grant state, publication and withdrawal, note identity and revisions, contributions, operation outcomes, transcript and actor provenance. Rebuild projections, expire dead connections and reconcile attempts from durable records. Invalidate interrupted pending approvals and check for committed outcomes before fresh review. Redis and client caches cannot reconstruct authority. |
| Archive restore | Validate ownership, references and lineage. Preserve or explicitly remap identities under the [restore contract](../account-export-restore-contract.md). Keep restored membership, publications and grants inactive. Never reactivate invitations, credentials, approvals or live sessions. Require fresh admission and authorization. |

### Operational decisions required before C5

| Accountable owner | Policy and evidence required |
| --- | --- |
| Identity and Room maintainers | Invitation, session, grant and approval expiry, renewal, blocking and fresh admission rules. Test expiry during each protected action. |
| Document and storage maintainers | Retention and deletion of revisions, quotes, transcript, attribution, outcomes and outbox. Set retry and deduplication horizons together and prove archive behavior and late retry safety. |
| Delivery and client maintainers | Bound payloads, queues, replay, retries, lease expiry, stream teardown and client purge. Measure worst observed delay under process loss, multiple tabs and slow clients. |
| Guardian and qualification owners | Freeze provider eligibility, consent, cost, cancellation, redaction and test profile. Record selected limits, rationale and observed failures before qualification. |

## D5. Experimental qualification

Adopt all fourteen steps of the [C0 integrated proof contract](../../tasks/CX-COLLAB-C0-architecture-convergence.md#integrated-proof-contract), including its controls and evidence requirements. Freeze an isolated eligible multi-user revision, profile, services, migrations, flags and synthetic fixtures. Require two independently authenticated humans in separate sessions and an independent observer. Scripted clients alone cannot establish acceptance.

| C0 step | Positive observation | Required refusal or fault |
| --- | --- | --- |
| 1 Create | A opens one derived workshop with the correct Project and thread | Forged ownership or partial creation grants nothing |
| 2 Invite | A targets B with expiring rights | Delivery confers no access and B cannot widen scope |
| 3 Join | B authenticates and activates once | Wrong account, mixed lanes, guest, expiry and double consumption fail |
| 4 Read | Both resolve one published UUID and revision | Hide sibling, unrelated Room and colliding upload |
| 5 Contribute | Each sees the other's committed edit | Reject spoofing and rollback success. Mentions stay inert |
| 6 Conflict | One winner, one visible conflict and deliberate rebase | Lost reply, duplicate, changed payload and outbox failure produce no duplicate or partial write |
| 7 Familiar | A invokes and approves one exact patch | Reject B invocation, disabled actor, changed diff, stale base and reused approval |
| 8 Attribute | Correlate contributors, proposer, authorizer, writer and attempt | Rename, removal and replay cannot rewrite history |
| 9 Isolate | Observe the permitted shared marker at each authorized boundary | Private markers never enter shared processing and shared markers never leak into private learning |
| 10 Reconnect | Both converge after disconnect and two tabs count once | Inject gaps, late commits, stale policy and dead connections |
| 11 Restart | Restart application, worker and delivery against durable state | Interrupt after commit and during review without duplicate effect or inferred approval |
| 12 Recover | Reauthenticate and recover the same roster, history and note | Remove caches, expire a grant and rehearse inactive archive restore |
| 13 Revoke | A withdraws B during activity and observes bounded teardown | Race both orders against writes, delivery and work. Withdraw publication during generation |
| 14 Deny | A retains custody through restart and later unpublication | B cannot list, read, post, edit, retry, subscribe, resume, retrieve or invoke through any stale path |

Bind redacted observations to revision, policy generation, actor, operation, attempt, cursor and ordered decisions. Distinguish acceptance, execution, commit, dispatch and both human readbacks. Missing or failed evidence leaves the gate open. This ADR qualifies no runtime.

## Reconciliation receipt

The following scope applies only to this workshop. All three earlier records remain Proposed. No unrelated provision is adopted.

| Proposal and overlapping provisions | Resolution within D1–D4 |
| --- | --- |
| [ADR-044](044-invite-lifecycle-and-storage-model.md) invite lifecycle, Space and permission mapping, expiry and revocation | Preserve terminal acceptance and lineage. Before acceptance revoke the invitation. Afterwards withdraw continuing grants independently. No token, link or permission row alone activates membership. |
| [ADR-045](045-space-participant-resolution-model.md) resolution lifecycle, account and node identity, role bundles and presence | Keep acceptance, resolution, activation and capability decisions distinct. Require account binding for both humans. Exclude guest substitution, role-only authority and presence-based grants. |
| [ADR-053](053-node-hosted-room-access-boundary.md) sections 4–6, 8, 11–13 and deferred editing | Preserve one thread and resident execution. Guest exchange remains a separate compatibility path. Withhold member invocation of enabled agents from B. Require explicit A invocation and separate note publication and edit grants. The editing exception covers only D3. |

### Invariants retained from C0

1. Show audience, cost, persistence and consequences without exposing infrastructure.
2. Preserve one resource across authorized contexts.
3. The map conveys no authority.
4. Participation transfers no ownership.
5. Let people express intent without knowing topology. Guardian and canonical services enforce the same decisions across surfaces.
6. Separate private retrieval from shared disclosure.
7. Require conflict safety independently of persistence.
8. Enforce revocation through every continuing effect.
9. Familiar identity conveys no execution rights.
10. Projections follow current authority. Limit qualification and release claims to observed evidence.

## Campaign limits

C0 and C0-R are complete, published and reviewed. CX-COLLAB-C0-A records formal acceptance of ADR-115. Each implementation phase still requires separately authorized atomic Task Specs. C1 covers membership and revocation, C2 artifact correctness, C3 Familiar isolation, C4 participation and recovery UX, and C5 experimental qualification in that order. C6 conversational management requires separate admission.

Atlas proceeds independently through A1 source review, A2 authorized Library projection and A3 native destination qualification. Only separate authorization after both C5 and A3 may admit collaborative projection. Keep [Room entry proof](../atlas-v0-1-interaction-contract.md) distinct. Defer federation, distributed execution, managed connectivity, arbitrary plugins, live cursors and autonomous delegation. No change to Recall, Familiar Studio or release posture.
