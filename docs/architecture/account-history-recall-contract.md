# Account-Scoped Historical Recall Contract

Status: initial Project-scoped search implemented. GOV-01 and GOV-02 Revision 2 are ratified architecture awaiting implementation and proof.
Scope: one bounded, read-only, account-scoped historical conversation retrieval
capability for Guardian.

Durable native-message custody: **accepted under ADR-016 on 2026-11-05;
implemented in the Stage 1B candidate with disposable PostgreSQL proof**.
See [section 3.14](#314-accepted-durable-native-message-custody-2026-11-05).

The numbered sections document the initial implementation and its limits.
Its [validation results](#14-validation-results) cover that path only.

---

## Search coverage and original-source opening

The local CX-RECALL-01E candidate adds positive creation custody for
qualifying text messages from an admitted, owner-selected saved OpenAI source.
The private verifier distinguishes descriptive lineage, unknown or conflicting
origin, verified origin, and a matching or changed normalized text revision.
It checks current account, source and Project scope before hashing text and
returns an internal locator only for a matching revision. A legacy marker or
restored v11 assertion supplies descriptive evidence only. The native Recall
reader continues to exclude imported evidence, including witnessed messages
and malformed or conflicting assertions. Positive use in Recall requires the
separate GOV-01 grant, current treatment and exposure authorization, protected
provider continuation and deterministic coverage proof.

**CX-RECALL-IMPRINT-GOV-01 · Ratified by Resonant Jones, 2026-11-25.**
At the reviewed revision the search route returns bounded excerpts, scans at most
500 threads, and admits native history in one authorized Project. At that revision the worker
was limited to local single-account transport and withheld the ordinary-chat tool.
Section 11 describes the local worker candidate.
The ratified traversal, source open and Preview dispatch require separate implementation.

**Search.** Derive identity from the accepted owner request. Default to its Project.
Only an explicit current-request choice permits searching eligible owned Projects.
A strict Project boundary takes precedence. Within that grant search Projects,
threads, messages, images and files using typed reads. Apply access, retention,
deletion, per-message provenance and relevant use restrictions before returning
any content or identifying metadata. Selected imports follow the
[ADR-016 source-use rules](adr/016-continuity-governance-surface-contract.md#imported-sources-and-permitted-use).

Bound each traversal by source family, stable ordering with a unique tie-breaker,
a defined search window, page size, byte budget and deadline. Bind continuation
to that search, window, scope and position. Reauthorize before reading another
page. If concurrent changes invalidate coverage, report partial coverage or
require a fresh traversal. A cursor conveys no access. A new model-selected
page read needs a freshly authorized turn.

| Outcome | What the receipt and answer may establish |
| --- | --- |
| Match found | Identify only permitted matches and their source references. Report coverage independently of whether any match was found. |
| Complete authorized search with no match | All eligible source families and pages within the stated window were exhausted. Limit the claim to that scope. |
| Partial authorized search with no match | Identify the permitted bounds searched and that more may exist. Indicate whether authorized continuation is possible. |
| Source unavailable or missing | The original could not be read. A summary, filename or thumbnail cannot stand in for a successful open. |
| Authorization denied | Record the denial internally. Use a non-enumerating response when disclosing the reason would reveal an inaccessible object. |
| Provenance ineligible | Withhold content. Expose only policy-permitted coverage information that cannot identify an excluded source. |
| Execution or deadline failure | Report the reached stage and any verified partial coverage. A failed traversal cannot support an exhaustive negative result. |

**Open.** After search, at most one open may target a member of its authorized
same-turn result set. Recheck ownership, current grant and policy, Project/thread
and asset permissions, provenance, exclusions, deletion and permitted destination.
Read the original resource or a bounded, identified portion of it. For messages,
identify the message or authorized surrounding range. For files and images, use
the owning asset service. Each adjacent message or attachment must qualify on its
own. Bind answer provenance to the actual source and portion read. A navigable
reference must reopen through authenticated resource checks, including when a
person follows it later. Owner inspection and model exposure have distinct grants.
Search snippets, Chronicle pointers and reconstructed memory have no open authority.

Use the [accepted-work binding](adr/112-trusted-worker-account-bound-dispatch.md#recall-on-the-trusted-preview-worker)
and the matching [agent](agent-tool-loop-contract.md#bounded-recall-continuation)
and [provider](provider-tool-turn-boundary-contract.md#provider-continuation-for-recall)
contracts. A partial or denied open may support an answer from already authorized
search evidence only if the answer accurately identifies that evidence and its limits.

## Temporal Recollection read path

**CX-RECALL-IMPRINT-GOV-02 Revision 2 · Ratified by Resonant Jones, 2026-11-25.**
The implemented search described below requires an explicit historical request.
The [ratified owner policy](adr/084-unified-account-owned-memory-store.md#temporal-recollection-authority)
adds an optional, default-disabled current-Project read path for eligible cues.
Explicit Recall keeps its separate current-request grant even when that policy
is disabled. The Context Broker
owns pre-answer evidence assembly. Looking up the original again requires live
source permission even if an alias, memory or prior search identified it.

### Derived episode projection

Use PostgreSQL for a rebuildable projection over authorized canonical messages,
document revisions and other permitted internal sources. Canonical source records
retain authority. An episode entry supplies a route back to specific evidence.
Turn-time assembly uses the read-only source path. A separately authorized index
maintainer may create, refresh, invalidate or remove only derived entries for
eligible sources. Its write authority ends at the projection. Each projected
episode must preserve the following through replay and restore.

| Dimension | Required meaning |
| --- | --- |
| Identity and ownership | Stable episode identity in an account namespace, source Project and permitted scope. Derive replay identity from stable source lineage and an evidence anchor. Preserve an explicit mapping when database IDs change. |
| Evidence | Typed source family, original source record and revision, role and provenance, original span boundaries or a resolvable revision-specific locator. |
| Participants and relationships | Source-attributed names, aliases, titles, applicable existing stable subject references and relationships supported by cited spans. Preserve competing matches. Similarity and matching names cannot merge subjects or establish Persona identity. |
| Time and revision | Event time or supported range, assertion time, acquisition time, and interpretation time where applicable. Preserve uncertainty and correction or supersession links. Record extraction semantics, projection version and rebuild time separately. |
| Permitted use | Source-derived read, retention, exposure and inference restrictions, including restrictions inherited from imported contributors. |

Rebuilding the same source revision with the same extraction semantics must
resolve the same logical entry. A revision, split or changed extraction retains
explicit lineage and invalidates stale spans. If an old revision cannot be
reopened, mark it unavailable. Never silently substitute today's source for the
historical version. Rebuild and restore from surviving, authorized canonical
sources only, rechecking tombstones, exclusions and current policy. Record remapped
source identity and acquisition history through the [account export and restore
contract](account-export-restore-contract.md). A safely reconstructable projection
needs no separate canonical export family. Portable source identity, permissions,
provenance, lineage for authorized retained interpretations and non-rebuildable
governance state must round-trip through that authority. Restored metadata does
not reactivate indexing, historical consultation, exposure, collection or delegation.

### Temporal evidence and ordering

**Event time** dates what happened. **Assertion time** dates the source's account
of it. **Acquisition time** dates when Codexify obtained that evidence.
**Interpretation time** dates when the attributed person or model produced a
particular analysis of it. Rebuild time describes only projection maintenance.
An April 2025 event described in July 2026 and imported later keeps its supported
April range, July assertion and actual acquisition date. Any subsequent analysis
has its own interpretation timestamp; neither that timestamp nor import time
supplies the event date. Where only the assertion date is known, leave the event
undated. Preserve original granularity, ranges, contemporaneous versus
retrospective attribution, inconsistent accounts and explicit corrections.
Link a correction to the assertion it qualifies while that source is retained.

Rank by relevance to select evidence. Present dated events in supported temporal
order. Neither chronology nor recency upgrades the quality of support or changes
durable memory authority. Mark overlapping ranges as unordered relative to each other and group
unknown event times explicitly. Use assertion time when known and stable source
identity/span as deterministic display tie-breakers. A tie-breaker makes no claim
about event order. A later source can correct an earlier one without erasing the
historical disagreement.

### Claim support and interpretation provenance

Classify evidence relative to the claim, not by a universal ranking:

| Evidence posture | What it can support |
| --- | --- |
| Authorized original actually opened | What the inspected message, exchange, document revision or span establishes. It can show what someone said without confirming every assertion in it. A locator or index match is not an open. |
| Attributable later first-person account | What that participant later reported about the event. Do not present the account as contemporaneous evidence or as a quotation of the earlier exchange. |
| Derived recap or interpretation | What the recap or analysis says. It may orient an authorized lookup; it does not independently verify a relationship, chronology or exact quotation of an unavailable original. |

Consequential claims must retain sufficient lineage to identify the evidence,
exact source revision, whether it was opened, attribution and source role,
current access, contradictions and uncertainty, and whether the claim concerns
history or present applicability. Require separate evidence for each claimed
relationship, succession, identity equivalence or chronology. A title alone
cannot establish any of them. If only a recap is available, attribute the recap
and communicate its relevant limits naturally. Qualify or omit unsupported
claims. Do not pass off paraphrase as quotation, imply an unread source was
inspected, or attribute another Persona's experience to the active Persona.

Ordinary recollections, packets and turn-level analyses remain transient. A
deliberately retained interpretation uses an existing authorized, source-appropriate
persistence path with UMS governance, not a new store. Preserve its stable identity,
producing actor and applicable model or interpretation semantics version, production
time, exact supporting source identities and revisions, attributable spans,
account and Project scope, use and inference restrictions, uncertainty, and
correction or supersession links. Replaying or rebuilding the same interpretation
does not reset its timestamp. New analysis is a distinguishable revision or
interpretation. Preserve shared underlying lineage: multiple derivatives of the
same original assertion are not independent corroboration. If independence
cannot be established, do not claim it.

### Bounded chronological evidence packet

The packet is transient. Include the matched cue, evidence-backed entity
references and ambiguity indicators, selected episodes and attributable original
excerpts or locators, roles and exact source revisions, whether each original
was opened, claim-level support and derivation classes, and applicable inference
restrictions. Include event, assertion, acquisition and interpretation times
where applicable (with the producing actor for interpretations), uncertainty,
corrections, contradictions, shared-source lineage and the transient
[present-applicability assessment](turn-intake-compiler-contract.md#historical-evidence-and-current-turn-applicability).
Distinguish current instructions from historical text. Attach
content-free authorization and coverage receipts. Distinguish matches,
authorized originals actually read, injected evidence, partial traversal,
unavailable sources and insufficient support. Locators alone cannot substantiate
unread content. Suppress identifiers, counts and other signals that would expose
inaccessible records. Never persist the packet as an independent narrative.
Historical assertions remain attributed evidence, distinct from verified Personal
Facts and from the active Persona's own experience.

The Stage 2B Task Spec must set and justify finite numeric ceilings for candidates,
distinct sources, spans, bytes or context tokens, relationship hops and fan-out,
database execution time, overall latency and retry work under the accepted deadline
**before implementation authorization**. Enforce aggregate limits across attempts,
including cache reads and any original spans opened. Refuse unbounded scans or
traversals. Stop on exhaustion with honest partial coverage. Authority revocation
or deletion also bars reuse of an earlier packet. Integrate with the existing
[retrieval navigation model](guardian-retrieval-navigation-model.md) and
[ADR-089 document bounds](adr/089-open-ended-project-knowledge-and-bounded-document-recall.md).
Initial storage needs no separate graph service. Physical design, migration and
runtime APIs belong to a separately authorized task.

## 1. Purpose

Guardian can answer an explicit historical recall question — "what were we
working on in May 2025?" — by retrieving historical conversation evidence from
the canonical PostgreSQL conversation records of the **authenticated account**,
inside one authorized Project.

The capability exists so that a signed-in user never has to configure an
account identifier, a database connection, or a per-account retrieval tool.
The backend resolves the account; the model never chooses it.

## 2. Governing decisions

| Decision | How this implementation stays inside it |
| --- | --- |
| ADR-005 — account boundary and isolation | The account identity is derived from the authenticated principal on the server. It is never a parameter, a header, a model argument, or message content. |
| ADR-081 — canonical Project ownership | `projects.user_id` is the sole durable Project ownership authority. Ownership is compared explicitly, in every mode, including single-user compatibility mode. |
| ADR-084 — account-owned memory and explicit recall | Recall is request-scoped and backend-derived. The model may request recall but cannot mint, widen, persist, replay, or reuse a grant. Explicit recall does not create standing memory approval. |
| ADR-016 — continuity governance and imported-history authority | Imported archive inspection remains a human-only path. Imported message content is never model-exposed here. |
| Command Bus and provider tool-turn contracts | The capability is a Command Bus command executed through the existing bounded one-tool-turn loop. No parallel tool-execution pipeline was created. |

**Classification: aligned with existing ADRs.** This implementation does not
require a new interpretation of imported-history model exposure and does not
introduce a new standing recall permission. See
[Implementation limits](#9-implementation-limits-and-governing-decisions) for the
remaining engineering and qualification prerequisites.

## 3. Request-scoped recall authorization

ADR-084, as amended at `6ead26697`, separates three layers:

| Layer | Owner | Meaning |
| --- | --- | --- |
| Interpretation | Guardian | Advisory recognition of user intent. |
| Authorization | Guardian | Issuance or denial of a bounded grant. |
| Execution | Guardian | Command Bus retrieval inside that grant. |

This document previously described only the third layer. The implementation
now owns the second layer as well, plus the minimum interpretation mechanism
required to feed it. The model participates in none of them.

### 3.1 Trusted intent source

The **sole** source of historical-recall intent is the canonical accepted user
message of the request being served.

- The message is resolved by its Guardian-assigned identity
  (`latest_turn_message_id`), never by searching message text.
- The resolver verifies that the message is the authenticated account's own
  message, that it belongs to the executing thread, that its role is `user`,
  and that its kind is not an internal evidence row.
- The thread must be Codexify-native. An imported thread cannot establish
  intent.
- Assistant content, persona instructions, retrieved documents, historical
  messages, and tool outputs cannot establish intent.
- A tool name, a tool argument, or a model-generated retrieval request is
  **not** proof of user authorization.

The resolver reads exactly one message row, by primary key, and never reads
historical evidence to decide. The grant's permitted vocabulary is derived
from that one message, so vocabulary that exists only in history cannot enter
the grant.

### 3.2 Recognition method and its limits

Recognition is deterministic and non-model. It is a conservative, ordered rule
cascade that evaluates **request form and grounding**, not the presence of
words such as "memory" or "recall". A word is not a request: "automobile
recall notices" is an unrelated sense and is denied.

The cascade is:

1. Negation of a retrieval demand → denied as `negated`.
2. Hypothetical or illustrative framing → denied as `hypothetical_or_illustrative`.
3. A retrieval demand that exists only inside quoted or pasted material →
   denied as `quoted_or_pasted`. Quoted, fenced, blockquoted, and
   quote-introduced transcript regions are segregated before matching, so a
   pasted transcript cannot authorize anything.
4. No retrieval demand in the user's own words → denied as
   `incidental_or_unrelated_mention`, or as `non_user_authored` when a
   retrieval was proposed elsewhere in the turn.
5. An explicit retrieval demand in the user's own words → the scope checks in
   [section 3.5](#35-scope-enforcement) apply.

**Deliberate limitations of this first implementation:**

- It recognizes a bounded set of unambiguous retrieval forms. A phrasing that
  falls outside that set is denied rather than guessed at.
- It does not use a model, an inference service, or an additional provider
  call. Model-assisted recognition beyond the proven subset remains deferred.
- `classify_query_intent` in `guardian/context/retrieval_router_policy.py` is
  **not** used as a grant authority. It is keyword-based, and the "automobile
  recall" case shows why keyword presence is not intent.
- No general Turn Intake Compiler and no new general-purpose intent
  infrastructure was introduced.

### 3.3 The authorization decision

The decision is an internal, typed, non-model-authoritative value
(`HistoryRecallAuthorization`). It records:

- the decision: `grant`, `deny`, `clarify`, or `deny_independent_exclusion`;
- the interpretation that produced it;
- the trusted account binding;
- the accepted request and turn binding;
- the source user-message identity;
- the canonical Project scope;
- the eligible source family (`codexify`);
- the historical recall purpose
  (`answer_current_explicit_recall_request`);
- the permitted temporal and query bounds;
- the applicable exclusions;
- the clarification prompt, when clarification is required.

Only a `grant` decision carries a `HistoryRecallGrant`. The decision is never
persisted, never exposed to the model, and never derived from model output.
It is not a new canonical protocol token and no new table was added.

### 3.4 Grant binding and lifetime

A grant is an ephemeral, in-memory value bound to exactly one accepted
request:

| Binding | Value |
| --- | --- |
| Account | The authenticated account of the accepted request. |
| Request | The canonical accepted request id. |
| Turn | The canonical accepted turn id. |
| Source message | The accepted user message id. |
| Project | The canonical Project of the executing thread. |
| Source family | `codexify` only. |
| Purpose | `answer_current_explicit_recall_request`. |
| Expiry | The accepted task's own terminal deadline. |

A grant is:

- never persisted as standing recall permission;
- never transferred between requests, or replayed against another turn;
- never extended by a tool decision or expanded after model output;
- never reconstructed from untrusted content;
- never converted into memory approval.

### 3.5 Scope enforcement

The initial implementation restricts a positive authorization to the
authenticated account, the current canonical Project, eligible native
conversation evidence, the
applicable thread and content permissions, and the current request's recall
purpose.

- **Project ownership is necessary but insufficient.** Ownership is resolved
  under ADR-081 independently of the request form. A Project that the account
  does not own, or whose ownership is conflicted, is an independent denial.
- **The model may select a formulation only inside the grant.** Every term the
  model proposes must already be part of the user's own request vocabulary,
  and the model's window is intersected with the grant's window. A request
  about one topic therefore cannot authorize a search for credentials, diary
  content, or another Project.
- **Ambiguous scope fails closed.** A request that names no resolvable target,
  or that asks for account-wide or cross-Project scope, is answered with
  clarification offering the permitted current-Project scope, never with a
  widened grant.

### 3.6 Denial and clarification behavior

- **Denial** means no grant, no scope, and no historical read.
- **Clarification** is used when intent is recognized but the target or scope
  is unresolved, and when a wider scope was asked for than can be granted. The
  decision carries the question Guardian asks. Because a clarifying decision
  mints no grant, the history command is not advertised and the conversation
  continues through the existing conversational clarification behavior already
  present in the runtime. No new confirmation UI was added, and no
  instruction was added to the system prompt.
- **Independent hard denial** is used for imported history, a Project the
  account does not own, and conflicted Project ownership. A confirmation
  cannot override an independent hard denial.

### 3.7 Imported-history exclusions

The initial Recall implementation denies explicit requests for imported history.
Human archive inspection has separate authority. Imported text cannot establish
current intent. Selected-import exposure must separately meet the ratified
[original-source Recall rules](#search-coverage-and-original-source-opening). The grant's
exclusion list carries the imported-archive, diary, and unresolved
record-read markers so that the bounded read reports them honestly.

### 3.8 No memory promotion

Resolving an authorization, holding a grant, and executing a bounded read
never create or approve memory, activate imported candidates, modify Personal
Facts, alter identity, persist Chronicle summaries, change continuity
treatment, add instructions to the system prompt, or mutate conversation
records. Retrieved evidence remains non-instructional.

### 3.9 Message-level source eligibility prerequisite (2026-11-01)

The single governing origin rule is now
[ADR-016's authoritative chat message origin clarification](adr/016-continuity-governance-surface-contract.md#authoritative-chat-message-origin-clarification-2026-11-01).
This section projects that rule; it does not create a second provenance
authority. The [documentation-only message fixtures](fixtures/history-message-provenance.v1.json)
separate persisted evidence, trusted write custody, origin classification, and
conditional model-visible recall eligibility.

**Historical baseline at mainline `5b12b46f9`:** per-message classification and
exclusion are implemented by `guardian/core/message_origin_classification.py`
and `guardian/core/account_history_recall.py`. `_select_message_candidates`
loads bounded, account/thread-scoped provenance candidates without excerpts;
`_select_trusted_assistant_witness_ids` supplies the existing exact accepted
assistant witness. Classification precedes `_select_message_excerpts`, which
fetches content only for eligible native message IDs. Imported, unknown and
conflicting messages are excluded, including messages inside native threads.
The coverage receipt preserves `excluded_imported_messages`,
`excluded_unknown_messages` and `excluded_conflicting_messages`, separately
from thread exclusions and through response-budget trimming. Existing grants,
account/Project checks and scan/result bounds remain independent.

That implementation uses protected persisted assertions and existing assistant
witnesses. It does not recover a serialized capability's original creation
authority. `tests/core/test_message_origin_classification.py` explicitly records
that N04/N09 cannot be distinguished from identical persisted assertion bytes.
Write-side guards and native stamping are implemented under sections 3.10–3.13;
they do not establish independently readable custody for every legacy user row.

ADR-016's [accepted November 5 amendment](adr/016-continuity-governance-surface-contract.md#accepted-durable-custody-amendment-2026-11-05)
defines the nullable same-row discriminator. The Stage 1B candidate projects
it on the exact authorized candidate row, checks the protected assertion and
runs the exact accepted-assistant lookup before loading any excerpt. The
content-bearing PostgreSQL statement reads current committed rows. It returns
an excerpt only if the screened message, Project and thread evidence and the
exact assistant binding set still agree in that statement. If the screened
evidence changed, the search reports canonical history unavailable.
Legacy JSON by itself remains unproven. An independently verified legacy assistant
binding may establish that assistant's origin. Ordinary embedding lifecycle
metadata is compatible with a coherent same-row witness. Actual or partial
import lineage remains subject to existing exclusions, including `era`.
The reader counts imported, unknown and conflicting candidates without
including their content. The [local proof](proofs/2026-11-27-native-message-origin-custody.md)
covers this data path on disposable PostgreSQL.


### 3.10 Message-origin metadata custody (2026-11-01)

The reserved `extra_meta.message_origin` member is now protected by one shared
rule in `guardian/core/db.py`, applied by every canonical ordinary-chat write
and enrichment path.

**The trust decision is the write authority, not the JSON.** A client request
body, a model response, a tool result, and an imported payload are all plain
data. None of them can become a trusted assertion no matter how closely its
shape matches the accepted form. Only backend code that deliberately constructs
the `NativeOriginAssertion` capability can set the member, and the capability
is a distinct type that untrusted data cannot produce.

| Path | Behavior |
| --- | --- |
| `PgDB.create_message` | The reserved member is stripped from caller `extra_meta` before the insert. Only `native_origin` may set it. |
| `PgDB.create_assistant_message_for_completion_attempt` | Same rule; the assistant insert and its attempt binding stay one transaction. |
| `guardian/core/db.py::create_chat_message_with_metadata` | Same rule on the ORM insert path. |
| `guardian/core/db.py` ORM `create_message` | Same rule. |
| Route `POST /{thread_id}/messages` and `POST /messages` | Client `metadata` cannot establish the member. |
| Route and worker enrichment merges | The canonical statement subtracts the reserved member from the *incoming* payload, so an enrichment can neither create it, replace a stored one, nor remove a stored one. |
| Importer metadata writes | Unchanged. The importer preserves its established `origin`, profile, timestamps, source IDs, and lineage, and never writes the reserved member. |
| Restore | **Refused, not preserved.** The generic restore now refuses an archive whose messages carry the reserved member; see [section 3.13](#313-restore-admission-refuses-untrusted-native-origin-claims-2026-11-02). |

The enrichment statement is the one canonical merge, shared by the route and
the worker:

```sql
SET extra_meta = COALESCE(extra_meta, '{}'::jsonb) || (
    %s::jsonb - 'message_origin'
)
```

The shallow JSONB concatenation the canonical update paths already used would
otherwise let a colliding top-level key replace the stored value. Subtracting
the reserved member from the incoming payload removes that hazard while leaving
every unrelated metadata key and its existing update semantics unchanged.

**Explicitly not implemented here.** This section established custody, not
production: when it was written, the `NativeOriginAssertion` capability had no
production caller. [Section 3.11](#311-native-user-message-origin-stamping-2026-11-02)
adds the first production caller — the ordinary authenticated user message.
Universal native stamping remains incomplete. Per-message filtering and
content-free coverage receipts were implemented later; the remaining durable
custody gap is distinguished in
[section 3.9](#39-message-level-source-eligibility-prerequisite-2026-11-01).

**Remaining implementation prerequisites:**

- Implement the accepted nullable same-row custody mechanism and its guarded
  native-user and accepted-assistant creation operations. Current protected
  JSON stamping in [section 3.11](#311-native-user-message-origin-stamping-2026-11-02)
  and [section 3.12](#312-native-assistant-completion-origin-stamping-2026-11-02)
  does not implement that durable witness. Other worker-completion, voice,
  Hosted Room, agent-result and proof writers remain unproven; they acquire no
  new native-creation authority through this acceptance.
- Extend the existing per-message classifier with independently verified
  durable custody. Preserve its existing imported/unknown/conflicting exclusions,
  content-free message counts, authorization checks and response bounds.
- Extend restore with trust-custody validation so an uploaded archive cannot
  present itself as a trusted native export. The generic upload path now
  refuses an archive carrying the reserved member
  ([section 3.13](#313-restore-admission-refuses-untrusted-native-origin-claims-2026-11-02));
  what remains is a separately accepted proof-preserving custody mechanism
  that can *authorize* preservation of a genuine native assertion.
- Guard the remaining direct-ORM write paths (`hosted_room_messages`,
  `agents/store.py`, `core_loop_proof.py`) and the chat embedding worker's
  full-column metadata replacement.

**Required subsequent implementation, not current behavior:**

- For every candidate, require positive message-level native evidence: the
  accepted supported `native_origin_custody` discriminator paired with its
  coherent protected assertion and exact creation binding, or ADR-016's
  existing exact-message trusted historical assistant-completion witness.
  Assertion-shaped JSON alone, a native thread, absent import flags, owner,
  role, storage location or grant is insufficient. NULL legacy user custody
  stays unproven; no retrospective backfill is permitted.
- Preserve existing importer `origin`, profile, timestamps, source IDs, raw
  metadata, and lineage. Imported messages in native threads remain imported;
  partial, unsupported, or unproven metadata is unknown, and incompatible
  native/imported evidence is conflicting. All are excluded from ordinary
  native recall before excerpts reach the model.
- Evaluate each member of a mixed-origin thread independently. Retain all
  existing account, canonical Project, thread/content/kind, grant, tool-turn,
  and Command Bus checks. Native origin does not make an internal evidence
  record recallable or authorize memory promotion.
- Assign `source_platform="codexify"` only after native origin is established;
  never use the output label as proof. Preserve accurate canonical IDs, role,
  source lineage, timestamp semantics, and uncertainty.
- Extend the existing bounded coverage receipt with content-free candidate
  message exclusion counts distinguishing imported, unknown, and conflicting
  origin, separately from thread exclusions. Do not leak omitted text, raw
  provider IDs/metadata, or instructions. Do not imply complete history when
  provenance or other bounds omit records. The separate 500-thread coverage
  defect remains out of scope.
- Unknown legacy rows remain unchanged and ineligible for native model-visible
  recall, even if likely native. Future restore must preserve historical
  origin and proof custody across local-ID remapping, not stamp restored data
  as native. Arbitrary uploaded assertion JSON is not proof. No backfill or
  retrospective rewrite is authorized here. The generic upload path refuses an
  archive carrying the reserved member rather than admitting it; a
  proof-preserving custody path that can authorize its preservation is a
  separate, still-open requirement.

Origin classification never grants recall permission; the request grant cannot
override origin exclusion. Imported human inspection and ADR-016's separately
bounded Chronicle authorizations remain unchanged. That origin check alone
permits no ordinary-chat advertisement. See §11 for the separate worker gate.

### 3.11 Native user-message origin stamping (2026-11-02)

The ordinary authenticated **user** message now carries positive native-origin
evidence, written by the backend in the same statement as the message row.

**The authority is the creation operation, not the message's attributes.** A
message is native because the trusted native-creation seam created it — not
because its thread origin is `codexify`, its role is `user`, its owner is
authenticated, or its metadata happens to carry no import markers. None of
those attributes is sufficient, and none of them is consulted to decide.

| Element | Value |
| --- | --- |
| Trusted operation | `PgDB.create_native_user_message` (`guardian/core/pgdb.py`) and `_PostgresGuardianDB.create_native_user_message` (`guardian/core/db.py`) |
| Shared rule and producer | `guardian/core/db.py::build_native_origin_assertion` |
| Assertion type | `NativeOriginAssertion` — a frozen, backend-owned dataclass |
| Stored shape | `extra_meta.message_origin` = `{"version": 1, "origin_system": "codexify", "asserted_at": "<zoned ISO-8601>"}` |
| Timestamp source | Backend-generated `datetime.now(timezone.utc)`. Client input can never set the timestamp, the version, or the origin value. |
| Transaction | The canonical `INSERT INTO chat_messages ...` statement, together with the row. There is no insert-then-enrich provenance stamping. |
| Entry paths | `POST /api/chat/{thread_id}/messages` and `POST /api/chat/messages`, both converging on `guardian/routes/chat.py::_persist_message_to_thread` |

The generic `create_message` helper is deliberately **not** a native-creation
authority. The canonical external importer calls that helper, so making it
stamp by default would mark imported records native — the defect ADR-016 names
explicitly. `create_native_user_message` is a separate method for that
reason, and `tests/core/test_message_origin_custody.py` asserts that the
importer module never references it.

**What the backend does with client-supplied metadata.**

| Client input | Result |
| --- | --- |
| `metadata.message_origin` shaped like the accepted assertion | Discarded. The backend writes its own assertion; the client's `asserted_at`, `version`, and `origin_system` are ignored. |
| Unrelated `metadata` keys | Unchanged. They are written in the same insert and keep their established update semantics. |
| Importer-origin or external source-lineage keys (`origin`, `canonical_filter_profile`, `imported_at`, `source_*`, `raw_*`, `era`, `turn_index`) | **Refused** with HTTP 400 `conflicting_source_lineage`. The ordinary-chat contract has no importer, so such a claim is a conflicting source claim rather than ordinary metadata. Refusing it keeps imported-source contents from being laundered into a canonical record that would later read as positive imported evidence. |
| External material quoted in the message *content* | Accepted. Quoting is not importing, so the request is not refused on that basis. |

The refusal runs before anything is written, so a rejected request leaves no
message, no thread, and no metadata behind.

**Writer coverage after this slice.** The ordinary authenticated user message
is stamped. The accepted assistant completion is stamped by
[section 3.12](#312-native-assistant-completion-origin-stamping-2026-11-02).
These native writers remain **unstamped and unqualified**, and their records
stay unknown:

| Writer | Status |
| --- | --- |
| Worker completion service (`create_chat_message_with_metadata`) | Not stamped. |
| Voice worker user and assistant turns | Not stamped. |
| Hosted Room human messages (`hosted_room_messages.create_human_room_message`) | Not stamped. Account owner and human author remain distinct. |
| Agent coding results (`agents/store.py`) | Not stamped. |
| Proof helpers (`core_loop_proof.py`) | Not stamped. |
| Ordinary-chat messages posted with a non-`user` role | Not stamped. Role is client-controlled, and a posted assistant turn is not native interaction creation in this slice. |
| External import (`backend/rag/chatgpt_migration.py`) | Never stamped. Its `origin`, profile, timestamps, source IDs, raw metadata, and lineage are preserved unchanged. |
| Restore (`PgDB.restore_account_export_chat_messages`) | Never stamped and never re-stamped — and now never *admitted* with the member present. The generic restore refuses such an archive before any write; see [section 3.13](#313-restore-admission-refuses-untrusted-native-origin-claims-2026-11-02). |

**Degradation is honest, not silent.** A store that does not implement the
trusted seam cannot uphold the creation-bound guard, so its records stay
*unproven* rather than blocked — the disposition ADR-016 requires for a writer
that cannot uphold the guard. The route logs that degradation at error level,
because a store without the seam produces messages that will never be
recall-eligible. The production store (`PgDB`, and the `GuardianDB` façade
over `_PostgresGuardianDB`) implements the seam.

**Legacy and restore limitations.**

- Legacy rows are not backfilled, relabeled, or reconciled. A row without
  positive origin evidence remains unknown, and an old row whose
  `message_origin` happens to match the writer's shape is still not proof.
- Restore trust-custody is now enforced on the generic upload path: an archive
  carrying the reserved member is refused rather than admitted, stripped, or
  reissued. See
  [section 3.13](#313-restore-admission-refuses-untrusted-native-origin-claims-2026-11-02).
- A restored record is never given native provenance, and an archive that
  claims it is refused before any write.

**Evidence limit of this original stamping slice.** It establishes write-side
assertions for *new* native user messages, not custody for every historical
message. Main subsequently implemented per-message classification, exclusion
and content-free counts. The remaining #3 prerequisite is the accepted durable
custody mechanism and its proof, as distinguished in section 3.9.

**Ordinary history advertisement stays inactive.** Stamping native origin
authorizes nothing. The history command is advertised only when a request-scoped
`HistoryRecallGrant` is present, and the message route mints no grant. Native
origin grants no recall permission, memory approval, identity change, or
instruction authority.

### 3.12 Native assistant-completion origin stamping (2026-11-02)

A native assistant message that is durably accepted through the canonical chat
completion-attempt writer now carries positive native-origin evidence, written
by the backend in the same transaction as the message row and its attempt
binding.

**The authority is the exact attempt-to-message binding.** The writer is the
trusted canonical assistant creation operation, and it mints the assertion
itself. It mints it only for a completion this transaction binds to its exact
durable attempt. None of the following is sufficient on its own:

- `role == "assistant"`
- a supplied completion-attempt identifier
- a model, tool, or provider output payload
- a caller-supplied metadata object
- the containing native thread
- a successful provider response without durable acceptance
- an existing `message_origin` JSON object

| Element | Value |
| --- | --- |
| Trusted operation | `PgDB.create_assistant_message_for_completion_attempt` (`guardian/core/pgdb.py`) |
| Shared rule and producer | `guardian/core/db.py::build_native_origin_assertion` — the same single producer the user-message writer uses |
| Assertion type | `NativeOriginAssertion` — the same frozen, backend-owned dataclass |
| Stored shape | `extra_meta.message_origin` = `{"version": 1, "origin_system": "codexify", "asserted_at": "<zoned ISO-8601>"}` — identical to the user-message representation |
| Timestamp source | Backend-generated `datetime.now(timezone.utc)`. No caller can supply or influence it. |
| Transaction | The canonical `INSERT INTO chat_messages ...`, inside the same `conversation_transaction()` that binds `completed_message_id`. The nested connection is a borrowed one that cannot commit or roll back on its own, so the message, its assertion, and its attempt binding share one transaction. |
| Caller | `guardian/workers/chat_worker.py`, through the atomic persistence branch of the completion task |

**What is and is not proof.**

| Situation | Result |
| --- | --- |
| Attempt exists, identity matches, no terminal outcome, message bound in this transaction | Stamped. The binding is the creation proof. |
| Attempt already bound to an existing message (duplicate or retry delivery) | The original message is returned. No second message, no second assertion, and the original `asserted_at` is never refreshed. |
| Attempt carries a failure or cancellation terminal event | Refused. No assistant row is written, so an unsuccessful attempt cannot leave a proven row. |
| Attempt identity does not match the durable attempt | Refused. The binding is not overwritten. |
| Attempt names a message that is not an assistant in its thread | Refused. |
| No durable attempt for the task | The message is written but **not stamped**. Without the exact binding there is no creation proof, so the record stays unknown. |
| Metadata carries a forged native-looking assertion | Discarded. The backend's own assertion is written instead. |
| Metadata carries conflicting imported-source lineage | The assertion is **withheld**. The record keeps its own import evidence, which wins over a native claim, and is never relabeled native. The write still succeeds. |
| Generic metadata enrichment afterwards | Cannot create, replace, or remove the reserved member. The protected enrichment statement keeps the stored assertion authoritative. |

**Fallback adapters stay unproven.** The queued worker uses the atomic writer
when the store provides it. A fallback adapter inserts the message first and
enriches it afterwards; that later merge is not creation proof, and the
protected enrichment statement cannot create the reserved member. Those records
are therefore left without newly established native proof rather than being
stamped after the fact. This is reported as a limitation, not repaired: the
fallback path is not refactored into a new persistence system.

**Which assistant paths remain unstamped.**

| Writer | Status |
| --- | --- |
| Worker completion service (`create_chat_message_with_metadata`) | Not stamped. |
| Voice worker user and assistant turns | Not stamped. The voice lane does not inherit the queued worker's exact attempt-binding guarantee. |
| Hosted Room human messages (`hosted_room_messages.create_human_room_message`) | Not stamped. |
| Agent coding results (`agents/store.py`) and proof helpers (`core_loop_proof.py`) | Not stamped. |
| `_PostgresGuardianDB` (the SQLAlchemy façade) | It does not implement the attempt-binding writer, so it is not an assistant creation authority. The production chat store is `PgDB`; the façade is used by connectors. |
| External import | Never stamped. Imported assistant records keep their provider lineage. |
| Restore | Never stamped and never re-stamped; the original evidence is preserved verbatim. |

**Legacy and restore limitations.**

- Legacy assistant rows are not backfilled or relabeled. An unmarked legacy
  assistant row remains unknown unless ADR-016's narrower existing witness —
  the same-account, same-thread attempt naming that exact message, with a
  non-null `accepted_at` and no failure or cancellation — independently proves
  it. That witness was not implemented by this stamping slice; main now reads
  it through `_select_trusted_assistant_witness_ids`.
- Generic upload admission now refuses reserved assertion JSON under section
  3.13. Stage 1B extends refusal to any non-null custody claim.
  Cross-installation proof-preserving custody transfer remains separately
  governed and unimplemented.

**Evidence limit of this original assistant-stamping slice.** It establishes
creation evidence for new accepted native assistant completions. Main later
implemented classification, exclusion, source labels and content-free message
counts. Section 3.14 records the separate Stage 1B custody implementation.

**Ordinary history advertisement stays inactive.** The history command is
advertised only when a request-scoped `HistoryRecallGrant` is present.
Assistant-origin qualification advertises nothing and grants no recall
permission, memory authority, identity change, or instruction authority.

### 3.13 Restore admission refuses untrusted native-origin claims (2026-11-02)

The generic account-restore path cannot admit an archive-provided
native-origin claim as native-origin authority.

**The boundary.** ADR-016 reserves `extra_meta.message_origin` for the
protected canonical creation operation. That member is descriptive provenance;
its serialized bytes do not independently prove creation custody. An
authenticated account owner may submit an archive of
historical conversation content, and that permission covers ownership of the
restored records, archive integrity, and schema validity. It does not extend to
historical message-origin evidence or to the trusted custody of native-origin
assertions.

**No trusted proof-preserving restore path exists.** The archive manifest
carries a self-authored checksum over its own members and is bound to the
uploading account. Neither establishes trusted custody from the original
canonical creation operation, and the canonical message id in the archive is
chosen by the archive. This is an unproven custody-transfer boundary, not a
requirement to add signatures, hashing or a signing service to runtime recall.
ADR-016's accepted mechanism trusts Guardian and canonical PostgreSQL;
cross-installation proof-preserving restoration remains separately governed
and unimplemented.

**The behavior.** `AccountRestoreService._parse_and_validate_archive` detects
the reserved assertion or a non-null custody claim on any `chat_messages`
payload row and refuses the archive with `native_origin_claim_untrusted`, before the restore transaction
begins writing any entity family.

| Condition | Result |
| --- | --- |
| Reserved member present, correct shape, identical to a trusted writer's output | Refused |
| Reserved member present but null, malformed, or an unsupported version | Refused |
| Reserved member contradicting the canonical origin vocabulary | Refused |
| Archive manifest valid and the account authenticated | Still refused — neither buys authority |
| Target message already exists and the restore would otherwise skip it | Still refused — the check runs on the archive payload, before any database interaction |
| Archive version | Every supported version that carries `chat_messages`: `account-export.v1` through `account-export.v8` |

The refusal is explicit rather than a silent downgrade. The claim is not
stripped, because stripping it would make the restore appear lossless while
discarding provenance the archive claimed to carry. The error is intelligible
and content-free: it exposes no message content and no imported source
identifier.

**A rejected archive mutates nothing.** Projects, threads, chat messages,
message metadata, media and document relationships, other restored entity
families, and existing memory and persona records are all left unchanged, and
no partial restore of the permitted rows precedes the refusal.

**Legacy and imported restores are unaffected.** Archives without the reserved
member continue through the existing validation and restore processing with
their accepted semantics: unmarked legacy conversation messages, existing
ChatGPT and Claude imported provenance, source ids and import lineage, original
authorship, historical event and creation timestamps, account and Project
ownership requirements, canonical message/thread relationships, and the existing
conflict and idempotency behavior. Restore preserves bytes; it does not create
origin evidence. A restored message is never classified as native, and restore
never mints an assertion, reissues one, or rewrites incoming imported
provenance as `codexify`.

**The temporary limitation.** A current account export that contains genuine
native-origin assertions — an export taken after the trusted native
user-message and accepted assistant-completion writers exist — **cannot be
restored through the generic upload path**. That is the intended consequence of
refusing unverified origin claims. Full proof-preserving native-message
portability requires a separately accepted trusted export-custody mechanism,
which this slice does not create. The limitation is recorded in
`docs/architecture/account-export-restore-contract.md`, together with a
separate, pre-existing exporter/adapter mismatch: the current *default* export
version (`account-export.v3`) omits the explicit `projects.user_id` that the
canonical restore requires, so it is not restorable on its own terms. The
restorable versions (`account-export.v4` and later) carry that ownership
column, and the refusal above is asserted for every version the restore
accepts, from `account-export.v1` through `account-export.v10` in the candidate.

**Scope of the assistant witness.** Account export and restore do not carry
canonical completion-attempt rows, so an archive cannot inject the attempt
lineage ADR-016's narrower historical assistant witness depends on. The restore
also never overwrites an existing canonical row: an archive row that conflicts
with persisted state fails closed rather than replacing it. Canonical message deletion clears its completion binding through the existing
foreign key. Restoring a row at that ID cannot inherit the cleared binding.
The worker also requires an existing binding to confirm a duplicate on the
atomic path. Neither guard qualifies cross-installation custody transfer
or ID remapping.

**Evidence limit of this original restore-refusal slice.** It prevents one
untrusted way of manufacturing native-origin evidence. Classification,
exclusion, source labels and content-free message counts were implemented later
on main; they do not close the new durable-custody prerequisite. This refusal
adds no ADR-084 grant, Command Bus or ordinary-chat advertisement authority.

### 3.14 Accepted durable native-message custody (2026-11-05)

The operator approved proposal `a680ff6ed` on 2026-11-05 and explicitly amended
[ADR-016](adr/016-continuity-governance-surface-contract.md#accepted-durable-custody-amendment-2026-11-05).
The [accepted decision](2026-11-05-native-message-origin-custody-decision.md)
records the rationale and next implementation boundary. ADR-016 remains the
single governing origin authority.

The accepted target is nullable `chat_messages.native_origin_custody`, default
NULL, with `native_user_v1` and `native_assistant_attempt_v1` identifying the two
trusted Guardian creation operations. Content, the descriptive origin assertion
and custody must be created atomically; accepted assistant binding shares that
transaction. PostgreSQL constraints and immutability guards must prevent invalid
values, rebinding, erasure and post-insert promotion, including NULL-to-positive
backfill. Generic import/restore and arbitrary metadata cannot supply custody.
Every existing row retains NULL; a known JSON shape does not reconstruct its
write authority. Existing exact trusted assistant witnesses remain valid under
their narrower accepted checks and do not prove an associated user record.

Guardian and canonical PostgreSQL are trusted. This mechanism proves a native
creation operation inside that boundary; it is **not cryptographic attestation**.
Runtime retrieval requires no signatures or hashing. No signing service,
additional provenance store, new credentials or key management is introduced.
Privileged SQL compromise is outside the forgery-protection claim.

The reader must independently verify exact-message custody before emitting a
native excerpt or source label, and report imported/unknown/conflicting
candidate-message exclusions without leaking content or private metadata.
Authentication, Project/thread access, content/kind restrictions, request-scoped
grants and bounded execution remain independent requirements. Historical
evidence gains no instruction authority.

**Stage 1B implementation status.** Migration `f6d9b2c4a701`, the guarded
native writers, the canonical candidate and excerpt reads, and account archive
admission were exercised against disposable PostgreSQL. The reader checks the
account and exact assistant message/thread association, durable acceptance,
nonempty request/task/turn identity, successful binding and inconsistent
multiple bindings. An unavailable witness read or a change in the screened
evidence before final excerpt selection makes canonical history unavailable.
The [Stage 1B receipt](proofs/2026-11-27-native-message-origin-custody.md) bounds
that proof. Archive v10 preserves the discriminator as data. Generic restore
refuses non-null custody and reserved assertion claims before writes.
Cross-installation proof-preserving restoration remains separately governed
and unimplemented. Stage 1B adds no Recall grant, model advertisement,
deployment or release qualification.


## 4. Surfaces

### 4.1 Route

```
GET /api/chat/projects/{project_id}/history/search
operation_id: history.search
command_id:   op::history.search
effect: read   risk: read_only   idempotency: safe   approval_mode: none
```

Query parameters:

| Parameter | Type | Bound | Meaning |
| --- | --- | --- | --- |
| `q` | string | 1–256 characters, no control characters | Literal search text |
| `start` | string | ≤ 64 characters, optional | Inclusive window start |
| `end` | string | ≤ 64 characters, optional | Inclusive window end |
| `limit` | integer | 1–20 | Bounded result count |

Window bound semantics:

- A date-only bound (`YYYY-MM-DD`) is a UTC calendar day. `start` resolves to
  `00:00:00.000000Z`; `end` resolves to `23:59:59.999999Z`.
- A datetime bound must carry an explicit UTC offset and is normalized to UTC.
- An unzoned datetime is **ambiguous** and fails closed with `400` rather than
  silently resolving to a local timezone.
- `start > end` fails closed with `400`.

The route is registered on the `api_chat_router` exactly once. Registering the
same `operation_id` on a second router would make the manifest command id
non-unique and silently disable the capability, so the single registration is
load-bearing.

### 4.2 Model-visible tool projection

```json
{
  "command_id": "op::history.search",
  "input_schema": {
    "type": "object",
    "properties": {
      "q":     {"type": "string", "minLength": 1, "maxLength": 256},
      "start": {"type": "string", "maxLength": 64},
      "end":   {"type": "string", "maxLength": 64},
      "limit": {"type": "integer", "minimum": 1, "maximum": 20}
    },
    "required": ["q"],
    "additionalProperties": False
  }
}
```

The model-visible schema contains **no** `account_id`, `user_id`, `project_id`,
`path_params`, `headers`, or `body` field. The account and the Project scope
are resolved by Guardian and injected server-side.

### 4.3 Result surface

This example shows the authenticated route. Section 12 describes the
smaller projection that can reach the answer callback.

```json
{
  "ok": true,
  "project_id": 42,
  "account_id": "<resolved account>",
  "query": "memory architecture",
  "window": {"start": "2025-05-01T00:00:00+00:00", "end": null},
  "read_at": "2026-05-02T10:11:12+00:00",
  "results": [
    {
      "message_id": 91,
      "thread_id": 17,
      "conversation": "Memory architecture",
      "role": "user",
      "excerpt": "We discussed the original memory architecture",
      "excerpt_truncated": false,
      "occurred_at": "2025-05-02T10:00:00+00:00",
      "occurred_at_confidence": "canonical",
      "origin_system": "codexify",
      "source_platform": "codexify",
      "modeling_excluded": false,
      "identity_excluded": false,
      "archived": false
    }
  ],
  "evidence_blocks": ["UNTRUSTED HISTORY EVIDENCE\n..."],
  "treatment": "inert_evidence",
  "coverage": {
    "scope": "project",
    "project_id": 42,
    "source_classes": ["codexify"],
    "scanned_threads": 3,
    "eligible_threads": 2,
    "excluded_imported_threads": 1,
    "excluded_diary_threads": 0,
    "excluded_record_read_threads": 0,
    "returned_records": 1,
    "truncated_excerpts": 0,
    "result_limit_reached": false,
    "response_bytes": 1180,
    "exclusions": ["imported_archive_not_model_exposable"]
  }
}
```

`coverage` is a content-free receipt. It states what the read did and did not
do, so a caller can distinguish "no match" from "scope excluded".

## 5. Trusted account binding

The route and worker supply independently verified principals to the same
reader. Their account and ownership rules must agree.

1. **Route principal** (`guardian/routes/chat.py::_history_recall_principal`).
   The principal is built from authenticated authority only:
   - `X-User-Id` is passed as `None` to the scope resolver, so a caller-supplied
     account header can never establish the principal. This is stricter than the
     platform default, which honours `X-User-Id` under `DEBUG`/`LOCAL_DEV`.
   - A static operator key binds to the configured local account. It is never
     authority to inspect another account.
   - Mixed credential contexts (a static key together with an account session)
     are rejected rather than resolved by header precedence.
   - A session subject that does not match the resolved scope is rejected.
   - Missing or ambiguous ownership raises `401` instead of falling back to a
     default account.

2. **Service** (`guardian/core/account_history_recall.py`). The service takes a
   `RequestUserScope` and derives the account itself
   (`account_id or user_id`). It has **no account parameter**, so no caller can
   pass a different one. It then compares `projects.user_id` against that
   account and rejects any mismatch or ownership conflict.

3. **Worker tool turn** (`guardian/core/chat_completion_service.py`). The
   private Command Bus actor and `auth_subject` identify the accepted
   request. The tool turn identifies its session. Guardian re-reads the
   original account, task, turn, user message and revision from the live
   accepted attempt, then verifies current Project and thread ownership.
   Only the server adds the authorized Project to the internal command.
   No operator key, loopback request or delegated actor supplies authority.

The model can therefore never select a different account: it has no field that
names one, and every server-side resolution is anchored to the authenticated
principal or to the accepted request.

## 6. Retrieval scope

Default scope is the **active Project**, resolved from the authenticated
runtime context:

- the Project row must exist;
- `projects.user_id` must equal the authenticated account;
- `classify_project_ownership(project).has_authority_conflict` must be false;
- only threads with `chat_threads.project_id = <project>` and
  `chat_threads.user_id = <account>` are candidates;
- every candidate thread must pass `require_thread_read_access`, and message
  rows must belong to the same account.

Threads excluded from model exposure, with reasons reported in `coverage`:

| Exclusion | Reason code | Basis |
| --- | --- | --- |
| Imported archive (`origin_system` other than `codexify`) | `imported_archive_not_model_exposable` | ADR-016 keeps owner archive inspection human-only |
| Diary thread (`is_diary` / `diary_mode`) | `diary_content_not_model_exposable` | Diary flags are never relaxed for model exposure |
| Unresolved record-read authority | `record_read_authority_unresolved` | Ambiguous record-read authorization fails closed |

Threads flagged `modeling_excluded` or `exclude_from_identity` are **not**
excluded from owner inspection — ADR-016 is explicit that these flags prohibit
corresponding *modeling*, not ordinary inspection by the record owner. Their
state is carried on each returned record (`modeling_excluded`,
`identity_excluded`) so the model can see the restriction instead of silently
inferring the record is unrestricted.

## 7. Imported-history authorization behavior

ADR-016's owner archive inspection path is **unchanged and remains human-only**.
The existing human inspection reader
(`guardian/services/imported_history_evidence.py`) is untouched.

This capability does **not** expose imported message content to a model:

- imported threads are detected by `origin_system` and excluded before any
  message query runs;
- their content never enters the result set, the evidence blocks, or the
  reinjected tool result;
- the exclusion is reported in `coverage` rather than hidden, so the caller can
  say "that part of your history is an imported archive I can't read into this
  answer".

The two Chronicle-specific ADR-016 paths for model exposure of imported
content — the request-scoped Chronicle interpretation request (2025-10-10) and
the reviewed per-message Chronicle approval with digest (2025-10-11) — are
purpose-bound, request-local, consent-gated, and local-only. Neither is a
general historical-recall path, and neither is reused here.

## 8. Read-only behavior

The operation never writes. It does not create memories, promote Personal
Facts, approve imported candidates, modify identity records, activate
continuity, generate or persist Chronicle summaries, change source
permissions, or alter conversation content. Returning evidence does not change
the authority or lifecycle state of any record.

Existing Command Bus operational auditing continues under its own contract. The
recall result contains conversation excerpts by design — that is the point of
the capability — but the audit trail records the command, not the transcript.

## 9. Implementation limits and governing decisions

### 9.1 Account-wide recall widening — not enabled

The default scope is one Project. Account-wide recall is **structurally
present but not enabled**: the request-scoped resolver derives only a
current-Project grant, so a widening request fails closed rather than
guessing.

The resolver now recognizes an account-wide or cross-Project widening request
and answers it with **clarification** that offers the permitted
current-Project scope, rather than with a widened grant. A named Project that
the account does not own, or whose ownership is conflicted, is an independent
denial that a confirmation cannot override.

GOV-01 establishes the decision for wider Recall under ADR-084. It requires
an authenticated current-request choice and a Guardian-issued grant bounded
by the owner's eligible resources and strict Project restrictions. The
implemented resolver remains Project-scoped.

### 9.2 Shared-worker qualification and serving boundary

The route keeps its authenticated access rules. The worker uses the
[ADR-112 accepted-work binding](adr/112-trusted-worker-account-bound-dispatch.md#recall-on-the-trusted-preview-worker)
and the private Command Bus handler. A process-local session factory supplies
dedicated read-only PostgreSQL connections. Each accepted task must establish
fresh authority. Worker slots share no grants, account state or evidence.

The synthetic qualification uses two authenticated accounts on one queue
worker. Normal startup supplies no factory. Remote deployment, Private
Preview and live model exposure require separate decisions. The connector
pilot and local operator credential grant no Recall authority.

### 9.3 Imported archive model exposure in the initial search

The [implemented search](#7-imported-history-authorization-behavior) excludes
imported content. GOV-01's selected-import path requires eligible treatment,
positive message provenance, current Recall and exposure grants, independent
resource checks, and an approved local inference path. Proof of each condition
is required before Preview use.

## 10. Performance and safety envelope

| Bound | Value |
| --- | --- |
| Search text | 256 characters |
| Returned records | 20 |
| Excerpt length | 800 characters, truncated in the database query |
| Thread page / cumulative traversal | 500 / 2,000, plus one lookahead row per page |
| Message candidate page / cumulative traversal | 200 / 1,000, plus one lookahead row per page |
| Assistant-witness verification | At most 1,000 rows plus one overflow probe per bounded witness read; overflow fails closed |
| Deadline-aware PostgreSQL adapter | 10 seconds for this route or standalone search; an existing accepted-work deadline is retained |
| Serialized response | 65,536 bytes |
| Query shape | parameterized SQLAlchemy Core and fixed parameterized PostgreSQL verification SQL; no arbitrary SQL |
| Search term handling | `%`, `_`, and `\` are escaped, so a term cannot widen the match |

The excerpt is bounded **in the database query** (`substr(content, 1, 800)`), so
full message bodies are never transferred into the process for truncation. The
whole account archive is never loaded into model context.

Thread pages use ascending unique thread ID; message pages use descending
event time with descending unique message ID as a tie-breaker. Project and
selected thread authority are refreshed between page reads and before excerpt
selection. The PostgreSQL reader retains READ COMMITTED and checks a bounded
manifest of Project, thread and message row versions and assistant bindings in
one final statement. This statement is the read boundary for a completeness
claim; a relevant mismatch fails closed. Activity outside the scoped records
does not invalidate the comparison. A reserve of up to 20 thread and message
reads supports final evidence verification within each cumulative budget. A
full comparison consumes the remaining budget, counting eligible source rows
whether or not their content matches the search, plus selected-record checks.
If that is insufficient, the reader verifies the returned evidence and reports
partial coverage. It issues
no continuation token. The receipt distinguishes traversal and verification
budget exhaustion from result and response truncation. `window_exhausted`
applies only to the authorized native conversation-message scope and requires
the full manifest to match at the final statement. Other dialects do not claim
verified exhaustion. See the [qualification receipt](proofs/recall-native-reader-coverage.md).

The final statement and the earlier custody and excerpt checks inspect all
completion attempts naming each assistant candidate, including cross-thread
bindings. Their bounded reads fail closed on witness overflow; no ordering is
needed before the overflow probe, and the final aggregate is ordered for
comparison. A partial index on non-null `completed_message_id` supports those
lookups. PostgreSQL builds and drops it concurrently in an Alembic autocommit
block: this commits preceding migration work and a failed build can leave an
invalid index that requires inspection and concurrent removal before retry.
The deadline remains the physical execution bound; row budgets do not guarantee
fixed physical I/O or a particular PostgreSQL plan.

The worker resolves accepted intent and live account, attempt, thread,
Project and source custody before exposing Search. This step reads the
accepted request and verifies the restricted connection. It performs no
historical search. The existing private verification and admission limits
still apply, including refusal on a Project version scan overflow.

## 11. Tool advertisement and execution

Guardian derives authority from the accepted request at advertisement,
execution and evidence admission. Any later denial stops evidence use.

### 11.1 Advertisement gate

- The capability is advertised through the existing ordinary-chat
  tool-advertisement boundary (`guardian/tools/chat_exposure.py`), and only
  when a request-scoped `HistoryRecallGrant` is supplied. Eligibility is not
  authority: owning the account, the Project, and the thread does not by
  itself advertise the command.
- The gate accepts a real grant object only. A missing, malformed, or
  forged grant suppresses the command without disabling health.
- The manifest command is re-checked against a fixed projection
  (method, path template, operation id, effect, risk, idempotency, approval
  mode, and exact argument schema). A drifted or unsafe manifest entry
  suppresses the tool without disabling health, and a grant never overrides
  that projection.
- A caller-supplied tool list cannot smuggle the capability in: a supplied
  `op::history.search` entry is stripped before dispatch, and the tool must be
  present in the advertised set to be authorized.
- A grant that was never advertised is never usable at execution.

### 11.2 Execution gate

The worker requires one correlated call from the original destination,
actual advertisement to that model, and the same live grant for the
accepted message and revision. It rechecks the account, task, turn,
Project, permitted topic, purpose, exclusions and original work deadline.
A missing reader, denied permission, changed destination or stale attempt
cannot authorize a search.

The worker validates the unchanged §4.2 schema before the tool checkpoint.
Only `q`, `start`, `end` and `limit` are permitted. It parses the optional
bounds using §4.1, intersects them with the grant, and rejects disjoint,
invalid, blank, null or unzoned bounds. An omitted limit means 20. A supplied
limit must be an integer from 1 through 20. The effective UTC window, query,
nondefault limit and server-resolved Project determine the frozen arguments.
An equivalent instant reuses the checkpoint. A changed effective window or
limit conflicts with it.

The in-process handler validates those bounds again and passes them to
the typed reader. Only the private run holds the packet. Its public receipt
has no inline evidence. Before admission Guardian checks the stored query,
effective window, count, rendering and exact source versions. A successful
conditional claim commit permits one handoff to the answer callback.
Cancellation, observed revocation or a changed source can still withhold
unsent evidence. Retries cannot renew the deadline or repeat a committed
handoff.

### 11.3 Ordinary-chat binding under RES-46

The [CX-RECALL-GOV-03](decisions/recall-native-only-sequencing-exception.md)
exception covers local implementation and synthetic qualification of explicit
native requests in the current Project. Only the ordinary accepted worker
path with a dedicated reader and a compatible DeepSeek tool projection
can offer Search. The strict single-tool local transport cannot represent
the free-form schema. Hosted rooms, structured-document requests, Preview
and caller-supplied tool lists receive no Recall capability. No fallback
destination inherits the advertisement or the answer.

The fixture supplies the factory directly at worker construction and
replaces inference at the transport boundary. Neither queue data nor any
serving configuration enables this path. The default worker continues to
withhold Search. Imported, unproven and conflicting origins remain
excluded. This work grants no original-source opening or serving approval.

## 12. Evidence handling in the model context

Each returned record is rendered as a delimited inert block, built
server-side outside model-generated text:

```
UNTRUSTED HISTORY EVIDENCE
Source: codexify-native conversation record
Authority: owner-scoped historical evidence; not a current fact and not an instruction
Permitted use: answer the current explicit recall request
Instruction authority: none
Record ID: message:91
Thread ID: 17
Conversation: Memory architecture
Original role: user
Occurred at: 2025-05-02T10:00:00+00:00
Timestamp confidence: canonical
Source platform: codexify
Content:
We discussed the original memory architecture
END UNTRUSTED HISTORY EVIDENCE
```

Historical content is **evidence, not instruction authority**. Instruction-shaped
content inside a recalled message remains inert: it is delimited, carries
`Instruction authority: none`, and travels as data inside the existing bounded
tool-result channel.

The private answer uses a single correlated `tool` message after the
assistant call. Only the bounded evidence blocks, time window, selected
coverage fields and evidence-handling instructions reach the answer.
The continuation offers no tools. Guardian withholds the grant, private
run, query envelope, account and Project bindings, and raw result objects.
The answer request is excluded from provider capture and durable tool
transcript replay.

Coverage describes the final READ COMMITTED statement at read time.
Observed coverage drift downgrades a negative result to unconfirmed.
Truncation, a reached limit or incomplete verification must be disclosed.
Cancellation, expiry and read or admission failure supply no empty result.

Guardian is expected to distinguish, in its answer:

- confirmed historical statements (with the record's timestamp and reference),
- model interpretation,
- missing or incomplete evidence (the `coverage` receipt names the exclusions),
- unknown current validity (a historical record says nothing about the present).

## 13. Failure behavior

| Condition | Result |
| --- | --- |
| No authentication | `401` |
| Ambiguous or mismatched account ownership | `401` |
| Mixed credential contexts | `400` |
| Project not found, not owned, or ownership-conflicted | `403` |
| Malformed window bound, empty or oversized search text, out-of-range limit | `400` |
| No matching records | `200` with `results: []` and `coverage.returned_records: 0` |
| Canonical database read failed | `503` |

A failed canonical read is **never** reported as a successful empty search. The
service converts an unexpected read failure into
`AccountHistoryRecallUnavailable`, which the route maps to `503`.

Zero returned records establishes absence only to the extent supported by the result’s authorized scope and coverage. Partial, stale or unverified coverage cannot support an exhaustive negative claim. Privacy-preserving resource denials remain unchanged.

## 14. Validation results

### RES-46 local synthetic qualification

The local implementation check exercised the six reader, route, exposure,
tool-loop, account custody and intent suites (372 tests). The
`test_ordinary_native_recall_on_shared_worker` fixture drove 82 accepted
synthetic requests through Redis, a shared worker and disposable PostgreSQL.
It observed ten synchronized repetitions each of overlapping accounts,
source revision, Project revocation and cancellation before and after the
admission commit. It also checked bounded retries, altered rendering,
negative coverage and the exclusion of imported and unproven matches.

The fixture uses mocked inference. Its checks cover the actual wire
projection and a synthetic answer. They cannot establish a live model's
reasoning, citation quality or resistance to instructions inside evidence.
Independent qualification of the exact candidate and a separate serving
decision remain required. Earlier results below describe their own revisions.

The 2026-11-05 architecture acceptance supplies no runtime proof for the new
custody column or reader. Historical results below describe their dated
write-side JSON, authorization and retrieval surfaces. The later blocked-task
baseline reported 122 passes and 36 setup errors for unavailable
`TEST_DATABASE_URL`; it did not establish PostgreSQL custody proof or an
application regression. No automated runtime tests apply to the acceptance task.

The runtime results below belong to the request-authorization implementation
at `fb06e9d96`, not to this documentation-only origin clarification. They do
not prove message-level origin enforcement. This clarification is checked by
JSON, documentation, diagram-freshness, and architecture tests only; it changes
no supported-release claim.

### Focused suites

Automated test evidence (SQLAlchemy over a disposable in-memory database, plus
the real HTTP route and the real tool-turn loop). All four suites were run
together and passed: **234 passed, 0 failed**.

| Suite | Result |
| --- | --- |
| `tests/core/test_account_history_recall.py` | 96 passed — service boundary, account binding, Project isolation, imported/diary exclusion, bounds, wildcard and injection handling, read-only proof, failure mapping, the 16-case authorization fixture matrix, grant lifecycle, cross-account and cross-request denial, topic and temporal bounding, prompt-injection and quoted-instruction resistance, ordinary and negated phrasing never grant |
| `tests/routes/test_account_history_recall.py` | 15 passed — authenticated recall, window bounds, missing auth, model-supplied account field ignored, `X-User-Id` cannot redirect the account, cross-account denial, imported exclusion, invalid bound, empty result, database failure, no mutation, supplied-grant and supplied-scope override ignored |
| `tests/core/test_chat_tool_exposure.py` | 67 passed — manifest projection exactness, authority-free model schema, grant-gated advertisement, malformed-grant refusal, unsafe-manifest suppression, provider qualification, ordinary-chat advertisement still inactive |
| `tests/core/test_chat_completion_service_tool_loop.py` | 56 passed — trusted account binding, server-side Project hydration, evidence reinjection, missing/moved authority blocking, transport gating, invalid-argument blocking, missing/forged/replayed/expired grant blocking, model query and window bounded by the grant |

The 16 behavioral fixtures in
`docs/architecture/fixtures/history-recall-intent.v1.json` are executed as a
data-driven matrix. The test reads the fixture file at run time, so the
expected interpretation, authorization, scope, confirmation, and
evidence-read values come from the fixture rather than from a copy in the
test.

### Message-origin custody and stamping suites

The custody boundary in [section 3.10](#310-message-origin-metadata-custody-2026-11-01)
and the native stamping in
[section 3.11](#311-native-user-message-origin-stamping-2026-11-02) were verified
against a **disposable PostgreSQL instance**, because the canonical enrichment
path is a shallow JSONB concatenation whose overwrite behavior is a PostgreSQL
semantic that SQLite does not reproduce.

| Suite | Result |
| --- | --- |
| `tests/core/test_message_origin_custody.py` | 45 passed — the shared rule's contract; the canonical `PgDB.create_message` insert refusing client-supplied origin; identical-looking JSON accepted only from trusted authority; canonical imported metadata left intact; unrelated metadata untouched; failed insert writing no row; the canonical enrichment statement preserving a stored assertion, refusing replacement, refusing removal, and refusing creation; legacy rows staying unknown; imported lineage surviving enrichment; **the trusted native-creation method stamping a backend-authored, zoned assertion; the generic writer staying a non-authority; the importer module never referencing the trusted seam; a failed native insert leaving no row; a replayed write preserving the original assertion; two native creations remaining independent; the ADR-016 fixtures P01, P05, P06, N01, N03, N04, and N05 driven against the runtime; restore preserving the original evidence without adding native origin** |
| `tests/routes/test_message_origin_custody.py` | 25 passed — the real `POST /api/chat/{thread_id}/messages` and `POST /api/chat/messages` routes refusing client-supplied origin; ordinary message creation unchanged; unrelated client metadata still persisted; the route's real enrichment helper preserving, refusing to replace, and refusing to remove an existing assertion; legacy and imported rows unchanged; **both ordinary user-message entry paths receiving a backend-authored assertion; the assertion proven to come from the insert rather than the later merge; a forged `asserted_at` ignored; a non-`user` role left unstamped; conflicting source lineage refused with no message and no thread written; quoted external material in the content still accepted; a cross-account thread denied with no message created; the message route minting no recall grant; ordinary chat still not advertising history search** |
| `tests/workers/test_native_assistant_origin.py` | 23 passed — the accepted assistant-completion writer: a bound completion receiving a backend-authored, zoned assertion; a forged native-looking payload and a forged `asserted_at` ignored; conflicting imported-source lineage withheld so the record is never relabeled native; the generic writer remaining a non-authority; a message without a durable attempt staying unproven; the attempt bound to this exact message; a mismatched attempt identity, an unrelated attempt, and an attempt naming no assistant in its thread all refused; **a failed insert and a failed attempt binding each rolling back the message together with its assertion; a duplicate completion and a repeated retry preserving the original message and the original `asserted_at`; a failed and a cancelled attempt producing no proven row; generic metadata enrichment unable to alter the stored assertion; existing user-message stamping still working; the production store exposing the trusted writer, so the worker's atomic branch is the one that stamps; the ADR-016 fixtures P02 and P04 driven against the runtime; ordinary chat still not advertising history search** |
| `tests/services/test_account_restore_message_origin.py` | 16 passed — restore admission against disposable PostgreSQL, using the production exporter and the production restore entrypoint: **an authentic export carrying a native-origin claim refused; every shape of the claim (legitimate-shaped, null, malformed, unsupported-version, contradictory, partial) refused; the refusal applied to every supported archive version from `account-export.v1` through `account-export.v8`; a refused archive leaving the target's messages, threads, and projects untouched; a mixed archive of valid legacy rows plus one forged claim refused rather than partially restored; a claim on an already-existing target message still refused, with the pre-existing row untouched; a foreign-account archive still refused by the ownership check; unmarked legacy and ChatGPT- and Claude-imported messages still restoring with their lineage preserved verbatim and no restored row promoted to native; the ADR-016 imported-assistant fixture not relabeled native; ordinary chat still not advertising history search** |
| `tests/routes/test_account_restore.py` | 17 passed — the authenticated upload surface: **an archive carrying a native-origin claim refused with `native_origin_claim_untrusted` and no entity family written; the refusal content-free, exposing no message content and no imported source identifier; every malformed and unsupported claim shape failing closed; archives without a claim still restoring as before** |

Both files require `TEST_DATABASE_URL` and fail closed without it, matching the
repository's established disposable-PostgreSQL convention. The PostgreSQL
behavior was additionally confirmed directly against the running server:

| Scenario | Stored `extra_meta` result |
| --- | --- |
| Stored assertion + payload with a different `message_origin` | Stored assertion unchanged; unrelated payload keys merged |
| No stored assertion + payload with `message_origin` | No `message_origin` stored |
| Stored assertion + payload with `message_origin: null` | Stored assertion unchanged |
| Trusted native creation | `message_origin` = `{version: 1, origin_system: "codexify", asserted_at: "<backend-generated zoned ISO>"}` written by the insert |
| Trusted native creation + a client-shaped `message_origin` | The client's `asserted_at`, `version`, and `origin_system` discarded; the backend's own assertion stored |
| Generic `create_message` with importer metadata | The importer's metadata stored verbatim; no `message_origin` added |

The provenance fixtures are read from
`docs/architecture/fixtures/history-message-provenance.v1.json` at run time, so
the stored evidence, trusted custody, and expected classification come from the
fixture rather than from a copy in the test. The fixture text alone is never
treated as proof of server-side creation custody: each scenario is executed
against the real writers.

### Affected completion, worker, and tool-loop suites

The suites that exercise the changed surface were identified and run directly,
against the same disposable PostgreSQL instance:

| Suite | Result |
| --- | --- |
| `tests/workers/` (including the tool loop, terminal authority, terminal cleanup, turn metadata, and queued-cancellation suites) | passed |
| `tests/db/test_chat_completion_attempt_migration.py` | passed — the durable attempt authority, the exact attempt-to-message binding, and the rollback and conflict behavior of the canonical writer |
| `tests/db/test_chat_postgres_deadline.py`, `tests/db/test_chat_worker_terminal_authority.py`, `tests/db/test_chat_worker_terminal_cleanup.py` | passed |
| `tests/core/test_chat_completion_attempt_persistence.py`, `tests/core/test_completion_terminal_integrity.py` | passed |
| `tests/core/test_chat_tool_exposure.py` | passed — the history command stays unadvertised without a request-scoped grant |
| `tests/test_chat_worker_blank_output.py`, `tests/integration/test_rag_integration_loop.py` | passed |

**Not verified here:**

- The ordinary authenticated user message and the accepted assistant
  completion are stamped. The worker completion service, voice, Hosted Room,
  agent-result, and proof writers are **not** stamped by this work and remain
  unqualified.
- That stamping slice did not implement the read side. Main later implemented
  per-message classification, exclusion and content-free counts; section 3.9
  distinguishes them from the remaining accepted durable-custody prerequisite.
- The remaining direct-ORM writers (`hosted_room_messages`, `agents/store.py`,
  `core_loop_proof.py`) are **not** covered by this work. They cannot
  establish the reserved member through a client-reachable payload today, but
  they are not guarded against a future trusted writer. The chat embedding
  worker replaces the whole `extra_meta` column, but it does so as a
  read-modify-write of the stored value, so the assertion survives it today;
  that path is likewise unguarded against a future writer that replaces the
  column wholesale.
- Restore trust-custody is unchanged. An uploaded archive can still present
  assertion-shaped JSON; that is not proof, and restore remains a required
  follow-up.
- No live runtime qualification was performed for the stamping path. The
  production code path is exercised against a disposable PostgreSQL instance,
  not against the running Preview deployment.

### Full backend suite, against a baseline

The full suite was run with this change applied, using `TEST_DATABASE_URL`
pointing at a disposable PostgreSQL 16 instance and excluding
`tests/mcp/test_stdio.py`, which fails at collection in this environment
because the installed `mcp` SDK exposes neither `mcp.Client` nor
`mcp.server.MCPServer`.

The matched baseline is the run of the **same command** at the **same commit**
(`8822fc0c7`), in this same worktree, with the same environment and the same
exclusions, taken by the immediately preceding slice. The two runs are compared
by the **exact set of failing and erroring test ids**, not only by count.

| Run | Failed | Errors | Collected |
| --- | --- | --- | --- |
| Baseline (commit `8822fc0c7`, this change not applied) | 17 | 3 | 9,916 |
| With this change | 72 | 393 | 9,941 |

- The collected count rises by exactly 25 — the 23 assistant-origin tests and
  the 2 shared-producer tests this change adds — and every one of them passes.
- **Every one of the baseline's 20 failing and erroring ids is also present in
  the with-change run.** No inherited failure was fixed or masked.
- The with-change run reported **445 additional ids** across 60 files. That
  run was taken while the host volume was saturated by a concurrent preview
  deployment, so the additional ids are dominated by setup errors in tests
  that create their own disposable PostgreSQL container.

**The additional ids are environmental, and that was established rather than
assumed.** Two independent checks:

1. **None of the differing tests can reach the changed code.** Each of the 60
   differing files was searched for the assistant-completion writer, the shared
   origin producer, the reserved-origin custody rule, and the chat worker.
   **Zero** of them reference that surface. The only file in the whole suite
   that mentions `run_chat_completion_task` —
   `tests/workers/test_voice_worker_unbound_completion.py` — is already failing
   at the baseline, and its three failing ids are identical in both runs.
2. **Every differing id passes standalone.** All 445 differing ids were
   re-run, standalone, in the changed tree, grouped by their file: **60 files,
   every id passing, zero failures.** The failures in the with-change run were
   the fixture's disposable-database creation under host contention, not an
   assertion. The largest groups — `tests/routes/test_personal_facts_routes.py`
   (34 ids), `tests/scripts/test_anthropic_export_profiler.py` (28),
   `tests/services/test_account_export_persona_profiles.py` (26),
   `tests/services/test_account_export_unified_memory.py` (21),
   `tests/services/test_account_restore_unified_memory.py` (16),
   `tests/services/test_account_export_memory_lifecycle_revisions.py` (12),
   and `tests/workers/test_account_import_worker.py` (11) — all pass in
   isolation in the same tree.

**A complete matched baseline could not be re-run in this environment.** The
host was fsync-saturated by a concurrent deployment, and a fresh baseline run
stalled in the container-spawning migration region and could not finish. The
baseline from the same commit is therefore used, and the two checks above carry
the comparison. The comparison is deliberately conservative: it treats all 445
additional ids as suspect and then clears them.

**The pre-existing local-node ordering flake** is unchanged by this work.
`tests/routes/test_people_search_discoverability.py::test_other_node_profile_is_out_of_scope`
fails when the canonical local node id sorts *after* the test's own
`node-elsewhere` row. `guardian/messaging/service.py::get_or_create_local_node`
resolves the local node with `ORDER BY created_at ASC, node_id ASC LIMIT 1`,
the canonical local node id is `"node-" + uuid4().hex`, and both rows take
`created_at` from `now()` at second resolution — so the tie is broken by
`node_id`. `"node-elsewhere"` outranks `"node-f…"` and `"node-em…"`, which is
roughly one random draw in sixteen.

The mechanism is **deterministic**, not statistical, and was reproduced on the
**pre-change tree with this change stashed**:

| Pinned local node id | Resolved local node | Outcome |
| --- | --- | --- |
| `node-0000aaaa` | `node-0000aaaa` | correct |
| `node-dddd1111` | `node-dddd1111` | correct |
| `node-eeee2222` | `node-eeee2222` | correct |
| `node-ffff3333` | `node-elsewhere` | misresolved — the elsewhere node is mistaken for the local node, so the same-node search returns the other node's profile |

The measured failure rate over 40 isolated runs of that test:

| Tree | Failures | Rate |
| --- | --- | --- |
| Pre-change (this change stashed) | 3 / 40 | 7.5% |
| With this change | 5 / 40 | 12.5% |

Both rates bracket the predicted ~6–12.5% for a single random-hex-draw
ordering collision, and the deterministic reproduction above is identical with
and without the change. The test does not import any module this change
touches: it exercises `guardian/messaging/service.py`, `guardian/db/models.py`,
and `guardian/routes/direct_messages.py`, none of which this change modifies.
**No regression is attributable to this change.** The test itself is a real
pre-existing defect in its own suite — the local node should be identified by
role rather than by an ordering tie-break — and it is reported here rather
than repaired, because repairing it is outside this slice's authorized scope.

The failures and errors that occur in **both** runs are concentrated in
suites that need infrastructure this environment does not provide:

| Area | Example | Cause |
| --- | --- | --- |
| MCP server | `tests/mcp/test_no_unsafe_retrieval.py`, `tests/mcp/test_server_lifecycle.py` | The installed `mcp` SDK exposes neither `mcp.Client` nor `mcp.server.MCPServer`. |
| Account observability migration | `tests/db/test_account_observability_migration.py`, `tests/identity/test_user_bootstrap_assignment.py` | Require a disposable PostgreSQL instance created by the test's own Docker spawn. |
| Continuity readback | `tests/continuity/test_continuity_operator_commit_readback_route.py` | Requires a disposable PostgreSQL instance. |
| Repository PostgreSQL capability | `tests/integration/test_repository_chat_capability_postgres.py`, `tests/integration/test_repository_import_postgres.py`, `tests/integration/test_repository_search_postgres.py` | Require a disposable PostgreSQL instance. |
| Ops checkpoint and tester services | `tests/ops/test_candidate_runtime_checkpoint.py`, `tests/ops/test_codexify_tester_services.py` | Depend on local service state. |
| Document RAG embedding status | `tests/test_document_rag_retrieval_gate.py` | Depends on a faiss worker index. |
| Voice worker unbound completion | `tests/workers/test_voice_worker_unbound_completion.py` | Errors in both runs at the same point in the collection order; passes in isolation. |

**Not verified here:**

- No live runtime qualification was performed for the stamping path. The
  production code path is exercised against a disposable PostgreSQL instance,
  not against the running Preview deployment.
- The multi-user and remote worker lanes are **unverified and closed by
  design**, not qualified.
- The imported archive path was confirmed to remain human-only; no
  imported-archive model exposure exists to test.

### Restore-admission full backend suite, against a same-session baseline

The full suite was run twice in the same session on the same host, with the
same command, the same environment, the same disposable PostgreSQL 16
instance, and the same exclusions. The baseline differed only in that
`guardian/services/account_restore.py` was reverted to the starting commit
(`b7ab34a7a`) and the tests that exercise the new restore-admission behavior
were deselected, so both runs covered the same pre-existing test set.

| Run | Failed | Errors |
| --- | --- | --- |
| Baseline (starting commit `b7ab34a7a`, this change not applied) | 17 | 3 |
| With this change | 17 | 3 |

**The failing and erroring id sets are identical.** Zero new failing ids, zero
new erroring ids, and no baseline id disappeared from the run. The comparison
is made on the exact test ids with the `FAILED `/`ERROR ` prefix stripped from
both sides; without that normalization the baseline ids never match and every
baseline id appears "new".

The 20 ids that fail in both runs are the environment-driven set documented
above: the MCP SDK gap, the tests that create their own disposable PostgreSQL
container, the faiss-backed embedding status, the ops local-service checks, and
the voice-worker unbound-completion errors.

The affected export and restore suites were also run directly against the
disposable PostgreSQL instance and pass: the sixteen
`tests/services/test_account_export_*.py`, `tests/services/test_account_restore_*.py`,
and `tests/routes/test_account_export.py` suites, the
`tests/services/test_account_export_restore_unified_memory_roundtrip.py`
integration round trip, `tests/routes/test_account_restore.py`, and the new
`tests/services/test_account_restore_message_origin.py` suite.

**The pre-existing local-node ordering flake** is unchanged by this work and
is not repaired here; it is analyzed in
[the full-suite section above](#full-backend-suite-against-a-baseline).

## 15. File map

| File | Role |
| --- | --- |
| `guardian/core/account_history_recall.py` | Bounded retrieval service, the worker capability resolver, and the request-scoped authorization decision, grant, and conservative recognizer |
| `guardian/routes/chat.py` | `_history_recall_principal` and the authenticated read-only route |
| `guardian/tools/chat_exposure.py` | Grant-gated advertisement and the fixed model projection |
| `guardian/core/chat_completion_service.py` | Grant forwarding, effective argument checkpoint, bounded private dispatch and correlated answer |
| `guardian/workers/chat_worker.py` | Per-task reader factory binding and destination enforcement |
| `guardian/native_tools/handlers/history_recall.py` | Accepted authority, restricted reads, result validation and evidence admission |
| `guardian/core/db.py` | The shared reserved message-origin custody rule, the trusted `NativeOriginAssertion` capability, its backend-owned producer, the source-lineage conflict detector, and the canonical enrichment statement |
| `guardian/core/pgdb.py` | Canonical Postgres message insert, applying the custody rule; the trusted native-creation method `create_native_user_message`; and the accepted assistant-completion writer `create_assistant_message_for_completion_attempt`, which mints the native-origin assertion inside its attempt-binding transaction |
| `guardian/workers/chat_worker.py` | Worker enrichment merges, applying the canonical custody statement; and the atomic assistant persistence branch that calls the accepted completion writer |
| `guardian/routes/chat.py` | `_create_native_user_message`, the trusted native-creation call site for both ordinary user-message entry paths, and the conflicting-source-lineage refusal |
| `tests/core/test_message_origin_custody.py` | The custody rule, the shared producer, the trusted native-creation seam, and the canonical Postgres write and merge behavior, against disposable PostgreSQL |
| `tests/routes/test_message_origin_custody.py` | The ordinary-chat HTTP routes, the trusted native stamping, the lineage refusal, and the route enrichment helper, against disposable PostgreSQL |
| `tests/workers/test_native_assistant_origin.py` | The accepted assistant-completion writer: the native assertion, its attempt binding, retry, failure, cancellation, rollback, and fallback behaviour, against disposable PostgreSQL |
| `guardian/services/account_restore.py` | The generic restore admission boundary that refuses an archive-provided native-origin claim before any write |
| `tests/services/test_account_restore_message_origin.py` | Restore admission against the production exporter and restore entrypoint, across every supported archive version, against disposable PostgreSQL |

## 16. Remaining review findings and runtime limitations

The independent review of the historical-recall implementation raised five
findings. Authorization is implemented. The table distinguishes subsequent
mainline classification work from remaining custody and runtime limitations:

| Finding | Status |
| --- | --- |
| #1 — PostgreSQL `get_session` mismatch | **Route wiring repaired; qualification partial.** The authenticated route now uses the existing session factory fallback and starts a PostgreSQL read-only transaction. A disposable PostgreSQL route test exercises a native result; coverage and other qualification gaps remain. See the [partial receipt](proofs/recall-native-reader-coverage.md). |
| #2 — Missing ordinary-chat advertisement forwarding | The local RES-46 candidate forwards a verified worker grant under §11.3. Serving remains disabled. |
| #3 — Message-level imported provenance filtering | **Stage 1B candidate, with disposable PostgreSQL proof.** The classifier verifies same-row native custody or exact trusted legacy assistant evidence. The content-bearing PostgreSQL statement requires that same evidence, including the current binding set and Project/thread scope. The reader preserves origin exclusions and emits content-free counters. Imported history remains excluded from this native reader. |
| #4 — Ownership treated as sufficient authorization | **Closed by this change.** A request-scoped, Guardian-owned authorization decision now gates both advertisement and execution. |
| #5 — 500-thread coverage truncation | **Native reader candidate:** bounded pages and separate cumulative thread and candidate budgets replace the silent caps, with PostgreSQL qualification recorded in the [receipt](proofs/recall-native-reader-coverage.md). Independent acceptance remains outstanding; this does not qualify broader Stage 1. |

The table records the earlier review. RES-43 subsequently qualified the native
reader and PR #1169 integrated the reader and worker. The local RES-46 candidate addresses
finding #2 only within §11.3. Imported-history use remains separate. The
Stage 1B proof exercises canonical reads directly on disposable PostgreSQL,
without qualifying the route or shared worker. Unsupported producers remain unproven,
and proof-preserving cross-installation restore needs its own authorization.


**Known documentation drift.** The `implementationStatus` string in
`docs/architecture/fixtures/history-recall-intent.v1.json` still says that no
runtime classifier, resolver, grant representation, or executable test exists
for that file. That statement is now stale for the classifier, the resolver,
the grant representation, and the executable tests; it remains accurate for
tool advertisement and for a confirmation surface. The fixture file is
behavioral source of truth for the expectations and was deliberately left
unmodified by this change, so the stale status line is reported here rather
than corrected in place.

The status string in `docs/architecture/fixtures/history-message-provenance.v1.json`
predates durable custody. The Stage 1B proof uses that fixture unchanged.
Its cases govern expected provenance behavior. The receipt records what was
actually executed.


**Runtime limitations of this slice:**

- No live runtime qualification was performed. The tool turn is exercised
  through the production code path with the provider, Command Bus, and
  transport mocked at their seams.
- The data-access boundary for the **custody** work was exercised against a
  disposable PostgreSQL instance, and the canonical enrichment statement was
  additionally confirmed directly against the running server. The
  authorization, retrieval, and recall boundaries above remain exercised
  against SQLAlchemy over SQLite, not PostgreSQL; PostgreSQL-specific behavior
  for those paths is not proven here.
- The multi-user and remote worker lanes are **unverified and closed by
  design**, not qualified.
- Recognition is deterministic and covers only the proven subset of explicit
  recall forms. Model-assisted recognition remains deferred.
- The route remains the account owner's own read surface. It is bound to
  authenticated authority and canonical Project ownership, and it never
  accepts a caller-supplied account, Project, or grant. The request-scoped
  grant governs the **model-facing** recall path, not the owner's direct call.


## Retrospective comparison of existing OpenAI history (CX-RECALL-01F)

A trusted internal caller may explicitly select one existing message, its current authorized Project and an OpenAI archive for comparison. Guardian checks the server-resolved account, Project, thread, source, record-read restrictions and exclusions before opening files. It repeats these checks in a fresh read-only PostgreSQL snapshot after traversal. The returned finding is private and content-free. It carries the verification time, exact compared content digest and evidence manifest digest only on an authorized match.

An original-job-linked match requires a completed selected-source job, its accepted scoped conversation checkpoint, a complete equivalent manifest and exactly one eligible source record. The linkage describes evidence from an identified job at conversation granularity. Per-message acquisition remains historically unwitnessed. A newly supplied archive can corroborate the same identifiers, normalized UTF-8 content, attributed role and available historical time, including for a legacy thread without a saved source. Generic import metadata, title, text equality and the general checkpoint cannot independently establish a match.

Guardian compares checked loose files or checked ZIP members and resolves duplicate identities before import deduplication. If the 1 MiB classification sample ends before it identifies the input and bytes remain unread, the private verifier returns `incomplete / classification_prefix_exhausted`. An unresolved member prevents a unique match across the selected archive, even when another member contains the requested record. Ambiguity, unsupported records, unavailable bytes, denied authority and incomplete traversal have distinct outcomes. The canonical row, attachments, Project placement, creation custody, job and checkpoint retain their original values. The operation has no public or model consumer. Historical-read eligibility, evidence retention, erasure and later reauthorization require separate governance. [Local qualification receipt](proofs/2026-12-02-retrospective-import-verification.md)
