# Chat Runtime Contract

Purpose: Define the normative frontend/shared-runtime contract for provider runtime state, request execution state, transport visibility state, message-versus-attempt identity, UI presentation, replay handling, and request-state transitions.
Last updated: 2026-12-23
Source anchors:
- docs/architecture/chat-runtime-gap-analysis.md
- docs/architecture/adr/038-chat-transport-visibility-and-adaptive-stream-recovery-contract.md
- docs/architecture/runtime-protocol-token-contract.md
- docs/architecture/adr/003-message-identity-vs-request-identity.md
- frontend/src/
- guardian/routes/chat.py
- guardian/core/chat_completion_service.py
- guardian/db/models.py
- guardian/queue/task_events.py
- guardian/workers/chat_worker.py

## Scope

- Frontend and shared runtime vocabulary, with the implemented durable backend
  completion-attempt identity and thread binding described below.
- The full backend request/replay state machine remains unimplemented.

## Completion Acceptance Ownership

The ordinary HTTP completion route and the shared completion acceptance operation have separate responsibilities:

- `guardian/routes/chat.py` authenticates the request, validates and authorizes the thread/account/project, prepares retrieval/context and canonical task input, and serializes the existing HTTP response.
- `guardian/core/chat_completion_service.py::enqueue_chat_completion` owns the reusable acceptance control plane: canonical task identity, thread-scoped turn-lock acquisition and evidence-based stale-lock recovery, publication to `codexify:queue:chat`, `task.created` publication, `accepted` versus `accepted_degraded` calculation, and queue-failure reconciliation.
- `guardian/workers/chat_worker.py` owns dequeue, provider execution, terminal evidence, assistant-message persistence, and worker-side lock release.

Request identity, task identity, authored message identity, and turn-lock identity remain distinct. A new completion caller must reuse the shared acceptance operation and must not implement a parallel queue, lock, or task-event sequence. Hosted Room owner and guest invocation routes construct the bounded `ChatCompletionTask.hosted_room_invocation` context only after route-specific authority checks, then use the same shared acceptance operation. Ordinary tasks bypass Hosted Room validation and persistence provenance.

### Optional acceptance participant

`enqueue_chat_completion` may coordinate one optional typed acceptance
participant without transferring ownership of the acceptance transaction. No
current route opts into this participant, and the participant object is never
serialized into `ChatCompletionTask` or sent to a worker.

The canonical order is:

```text
turn lock acquired
-> canonical Persona selection captured
-> optional participant prepare
-> queue enqueue
-> optional participant commit
-> best-effort task.created
```

Preparation runs only after the service owns the turn lock and before task
serialization or enqueue. If preparation fails, the task is not enqueued, the
service releases the lock, and the failure remains pre-acceptance. If enqueue
fails after successful preparation, the participant receives one best-effort
rollback before the service performs its existing lock reconciliation. A
rollback failure is recorded separately and cannot replace the authoritative
enqueue failure.

Successful enqueue is irreversible acceptance from this service's perspective.
The participant commit attempt therefore runs after enqueue and before
`task.created`. Commit failure never rolls the participant back, releases the
accepted task's turn lock, retries enqueue, or masquerades as queue
non-acceptance. It reuses the existing `accepted_degraded` result and
content-free acceptance-warning mechanism while `task.created` is still
attempted independently. The warning is
`acceptance_participant_commit_failed`; participant-commit and task-event
visibility failures remain separately observable when both occur.

The participant may validate bounded feature-specific ephemeral state and may
mutate only the already-constructed in-memory task during preparation. It must
not enqueue, publish events, manipulate locks, execute providers, bypass route
authorization, or persist messages. This seam is orchestration capability only;
it does not implement a Browser Context reference, store, or Chrome-sidebar
binding.

### Accepted Persona selection

Every newly accepted `ChatCompletionTask` carries a service-owned
`persona_selection_snapshot` (`PersonaSelectionSnapshot`). After acquiring the
turn lock and before participant preparation or queue serialization, acceptance
reads canonical thread `active_profile_id` and `active_profile_revision` and
overwrites any caller-supplied snapshot. An unreadable or invalid pair prevents
enqueue and releases the lock; it cannot become a new unsnapshotted acceptance.

| Representation | Meaning |
| --- | --- |
| Snapshot `null` | Legacy task without an acceptance snapshot |
| `{profile_id: null, profile_revision: null}` | Explicit no-profile selection |
| Profile ID with null revision | Revisionless selection |
| Profile ID with positive integer revision | Exact persisted Persona selection |

The frozen typed pair rejects unknown/missing fields, invalid revisions, and
revision-without-profile. Historical payloads without the snapshot remain
readable as `None`; malformed present snapshots are rejected. The existing
participant authoritative-field guard protects the captured pair from
replacement during preparation, while the value itself rejects in-place edits.
No Persona-specific participant authority is introduced.

The serialized queue payload retains the pair. The existing best-effort
`task.created` payload includes it as acceptance evidence, without becoming a
second acceptance or execution authority. Capture does not resolve the manifest,
grant account access, or change message/request/task identity (ADR-001,
ADR-003, ADR-082).

Shared completion and worker pre-resolution both pass a non-null accepted
snapshot to the same system-profile resolver. The snapshot supplies selection;
the canonical thread owner still supplies account authority. Later thread
selection changes cannot choose a different Persona for this accepted task.
Persisted ID/revision pairs resolve only the exact owned immutable manifest and
project the established five runtime fields. Missing or invalid accepted
revisions fail before provider inference, without current/latest substitution.
Explicit null/null retains no-profile/default semantics; revisionless IDs use
the existing built-in/environment/flow resolver semantics for that identity.

Legacy snapshot `None` alone retains live-thread selection. Worker task copies
and same-task attempts preserve the accepted snapshot; dequeue and re-execution
do not recapture it. A newly accepted task captures the then-current selection.
This does not change existing explicit provider/model routing precedence or
provider rescue policy, and grants no new runtime authority.

Revisionless selections capture an ID only, not built-in/environment/flow
configuration content. Changes to those definitions remain outside the
reproducibility guarantee. No release claim changes.

### Completion task identity context

The optional bounded task context keeps these identities distinct for future
authorization and revalidation:

- `room_id` — Hosted Room identity
- `thread_id` — backing chat thread identity
- `source_message_id` — authored source-message identity
- `actor_participant_id` — resident actor participant identity
- `requester_participant_id` — guest requester participant identity, when present
- `request_id` — completion attempt/request identity
- `task_id` — queued execution identity
- future assistant `message_id` — durable generated-message identity

The context records authority information but grants no authority by itself.
Owner requests omit `requester_participant_id`; guest requests require it.
Routes and the route-neutral preparation service remain responsible for
authentication, authorization, and task construction. The worker revalidates
room, source-message, actor, requester, invitation, and lifecycle state before
model execution and again immediately before assistant persistence. Public
invocation routes expose acceptance only; they do not imply execution or
assistant persistence.

### Task-event SSE authorization

`GET /api/tasks/{task_id}/events` is intentionally a **chat-completion-only**
public read surface under [ADR-098](./adr/098-public-task-event-ingress-as-chat-completion-readback.md)
and the [accepted ingress matrix](./task-event-ingress-matrix.md). It treats
`{task_id}` as the exact completion backend task ID.
Before creating the SSE response, the route authenticates an eligible local or
account principal, or a purpose-scoped Hosted Room guest principal; resolves
the exact ID through `ChatCompletionAttempt.backend_task_id`; and authorizes
the attempt's canonical `thread_id` with `require_thread_read_access`. Redis
remains event transport and is reached only after that policy allows access.
Agent/coding uses owner-authorized dedicated snapshots/thread lists; dedicated
public agent SSE is quarantined. Delegation uses its operator surface; account
import uses owner-scoped job polling. Voice outer tasks and internal warmup
have no generic public admission. Historical Redis publication and client ID
possession do not create a supported reader. No family-dispatch or new task
ownership mapping is introduced. Unknown, moved/quarantined, Redis-only,
request-ID-as-task-ID, and inaccessible resources fail closed. This route-specific guard does not change generic local-first auth
defaults or establish live public-ingress qualification.

## Canonical Provider States

```ts
export const ProviderRuntimeState = {
  OFFLINE: "offline",
  CONNECTING: "connecting",
  RUNTIME_AVAILABLE: "runtime_available",
  MODEL_WARMING: "model_warming",
  READY: "ready",
  GENERATING: "generating",
  DEGRADED: "degraded",
  ERROR: "error",
} as const;

export type ProviderRuntimeState =
  (typeof ProviderRuntimeState)[keyof typeof ProviderRuntimeState];
```

## Canonical Transport Visibility States

```ts
export const ChatTransportVisibilityState = {
  CONNECTED: "connected",
  SUSPECTED_STALLED: "suspected_stalled",
  RECOVERING: "recovering",
  RECOVERED: "recovered",
  FAILED: "failed",
} as const;

export type ChatTransportVisibilityState =
  (typeof ChatTransportVisibilityState)[keyof typeof ChatTransportVisibilityState];
```

Transport visibility state describes whether the frontend can still observe the stream for a specific completion attempt. It is distinct from provider runtime state and request execution state.

A visible stream can become suspected stalled or recoverable even when the provider is still healthy and the request is still running. A later reconnect may surface the terminal event after the original visible stream path broke. That is a transport-observation problem, not automatically a provider or request failure.

## Canonical Request States

```ts
export const ChatRequestState = {
  QUEUED: "queued",
  DISPATCHING: "dispatching",
  AWAITING_ACK: "awaiting_ack",
  AWAITING_MODEL: "awaiting_model",
  AWAITING_FIRST_TOKEN: "awaiting_first_token",
  STREAMING: "streaming",
  COMPLETED: "completed",
  CANCELLED: "cancelled",
  TIMED_OUT: "timed_out",
  FAILED_RETRYABLE: "failed_retryable",
  FAILED_FATAL: "failed_fatal",
  ORPHANED: "orphaned",
  REPLAYED: "replayed",
} as const;

export type ChatRequestState =
  (typeof ChatRequestState)[keyof typeof ChatRequestState];
```

## Message Identity vs Attempt Identity

For newly enqueued backend completions, `requestId` is now persisted as the
durable completion-attempt identity. `backendTaskId` remains the subordinate
execution identifier. The attempt binds to a canonical chat thread in Postgres
before queue visibility; ordinary chat and Hosted Room completion producers
share this acceptance invariant. The complete request-state and replay model
below is still a contract, not a fully persisted backend lifecycle.

After successful-terminal validation, the PostgreSQL chat adapter persists the
canonical assistant message and binds its ID to the exact completion attempt
in one transaction. The binding includes request, backend task, thread, and
turn identity; a retry of the same task reuses the already-linked assistant
instead of creating another. Thread task receipts discover attempts from
Postgres and may report `task.completed` from this durable link when Redis
terminal events are unavailable. Redis remains observation evidence for
attempts without a durable assistant link.

For request-bearing attempts, turn-level duplicate suppression may publish
`task.completed` only after the exact attempt-link write succeeds. Finding a
same-turn assistant alone does not establish that another request attempt
completed; if its link is unavailable, that attempt stays unresolved or keeps
its already-recorded terminal event. Legacy queued tasks without a request ID
retain their preexisting compatibility path.

When a worker controls termination, it attempts to record the canonical
`task.failed` or `task.cancelled` event type on the exact durable attempt before
publishing the Redis terminal event. When that write commits, the first durable
failure/cancellation is immutable for the attempt, and assistant completion
cannot be added afterward. A durable assistant link remains stronger
completion evidence if present. If a later worker step raises after that link
commits, the worker rereads the exact request/task/thread/turn-bound attempt
and publishes completion from the durable message link instead of a conflicting
failure or cancellation. This stores only the terminal event kind:
Redis remains the source for diagnostic payload details. If the database write
fails, Redis remains the observation source until its evidence expires. A
worker disappearing after destructive dequeue still produces no durable
terminal outcome under this bounded implementation; its orphan timing,
ownership proof, and explicit-retry policy remain unresolved.

GuardianChat reads the bounded task-receipt endpoint after thread hydration.
Unknown or nonterminal receipts render as an unconfirmed outcome, never as a
guessed running, failed, or completed phase. Newly observed terminal receipts
refresh canonical messages; the reader never resubmits or replays work. Current
locally tracked tasks remain under their existing lifecycle controls, and
thread or credential changes discard stale reads. The newest 100 attempts are
the observation window. Historical task status is not attached to a specific
authored message when that association is absent from durable data.

```ts
export interface ChatTurnMessage {
  messageId: string; // stable authored turn identity
  threadId: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  logicalState: "submitted_unanswered" | "answered" | "abandoned" | "replayed";
}

export interface ChatTurnAttempt {
  requestId: string; // execution attempt identity
  messageId: string; // parent authored turn
  threadId: string;
  attemptNumber: number;

  provider: string;
  model: string;

  state: ChatRequestState;
  providerRuntimeState?: ProviderRuntimeState;

  queuedAt?: string;
  dispatchedAt?: string;
  ackAt?: string;
  modelAcceptedAt?: string;
  firstTokenAt?: string;
  completedAt?: string;
  cancelledAt?: string;
  timedOutAt?: string;
  failedAt?: string;

  backendTaskId?: string;
  streamId?: string;

  wasReplay: boolean;
  replayOfRequestId?: string;

  errorCode?: string;
  errorMessage?: string;
}
```

### Cancellation and private native Recall on the integration candidate

For an account-owned, request-bearing completion, Guardian authorizes the
task and rechecks the current thread owner and exact attempt under lock.
The cancellation request records `cancel_requested_at` on that attempt.
Commit precedes both the best-effort Redis notification and the
`cancel_requested` acknowledgement. A repeated request preserves the first
timestamp. An already terminal attempt without recorded intent produces
a conflict. If the write cannot be confirmed, Guardian withholds the
acknowledgement and notification. The worker reads canonical intent at
dispatch and during work, including when notification failed. The original
Redis path remains for legacy tasks without a request ID.
Polling from a separate transport thread inherits the original work cutoff.
Structured-document selection observes the same intent and can still wait
for an in-flight queue acceptance marker.

Intent is nonterminal. The worker still owns terminal evidence and the
durable assistant link still establishes completion. A successful request
does not prove that generation stopped.

The local RES-46 candidate binds the ordinary accepted worker loop to
private native Recall for synthetic qualification. Normal worker startup
supplies no reader. The process may supply dedicated read-only sessions
directly to `run_forever`. Each worker slot binds that factory only for
the current task and clears it on exit. The queue cannot supply it.

The worker derives an explicit native grant for the current Project from
the accepted message and revision. It checks the destination and restricted
session before advertising Search. A model may narrow the dates and result
count through the existing schema. Guardian freezes the effective arguments,
rechecks accepted authority and uses the private in-process Command Bus
with the original work deadline. No loopback credential participates.

A read-only role executes the typed Project search. The canonical writer
then checks the live attempt, frozen command, accepted intent, authority,
returned source versions and all relevant assistant bindings under bounded
PostgreSQL locks. The conditional update of `recall_admitted_at` orders the
local decision against cancellation and source writers. It takes effect
only on successful commit. A competing change that wins first withholds
the evidence. Every lock is released before the consumer receives a packet.

Before search and on reuse, Guardian keeps the accepted source row locked
while comparing the authored intent and deriving the grant in one short
transaction. That lock ends before the search. Relative dates on this
private path refer to the original deadline snapshot's `accepted_at` instant.
The current clock still governs expiry. A retry cannot shift the search
window or renew the deadline.

A committed claim permits at most one handoff. An observed revocation,
cancellation or expiry can still stop unsent use. A crash, failed callback
or uncertain commit cannot justify replaying an admitted packet. These
facts establish neither transport receipt nor a completed reply. Changes
after admission cannot retract context already transmitted.

Coverage describes the original final READ COMMITTED statement. Delivery
never certifies current completeness. Observed unrelated drift within the
Project downgrades coverage to partial and an empty packet to
`could_not_confirm`. The reader, grant, budgets and exclusions remain
governed by the [Recall contract](account-history-recall-contract.md).
The [admission proof](proofs/2026-12-22-res45ae-evidence-admission.md)
records the original synthetic boundary.

Only the committed admission callback may send the bounded inert blocks
and coverage in a correlated tool result. The same destination receives
one answer request with no tools, fallback, request capture or persisted
tool transcript. The normal assistant answer and terminal ledger retain
their existing lifecycle. This path adds no memory write, imported-history
access, source opening, serving switch or Preview activation.

## UI Status Mapping

This mapping matters because a reachable runtime that is still warming or delayed must not collapse into `offline`.

```ts
export interface RuntimeStatusPresentation {
  tone: "neutral" | "info" | "warning" | "error";
  title: string;
  detail: string;
}

export function describeProviderState(
  state: ProviderRuntimeState
): RuntimeStatusPresentation {
  switch (state) {
    case "connecting":
      return {
        tone: "info",
        title: "Checking runtime",
        detail: "Codexify is checking the selected model runtime.",
      };
    case "runtime_available":
      return {
        tone: "info",
        title: "Runtime reachable",
        detail: "The provider is reachable.",
      };
    case "model_warming":
      return {
        tone: "warning",
        title: "Loading model",
        detail: "The selected model is loading into memory.",
      };
    case "ready":
      return {
        tone: "neutral",
        title: "Ready",
        detail: "The selected model is ready.",
      };
    case "generating":
      return {
        tone: "neutral",
        title: "Generating",
        detail: "The model is preparing or streaming a response.",
      };
    case "degraded":
      return {
        tone: "warning",
        title: "Response delayed",
        detail: "The runtime is reachable, but slower than expected.",
      };
    case "error":
      return {
        tone: "error",
        title: "Provider error",
        detail: "The runtime responded with an internal error.",
      };
    case "offline":
    default:
      return {
        tone: "error",
        title: "Runtime offline",
        detail: "Codexify cannot reach the selected provider.",
      };
  }
}
```

## Minimal State Transition Rules

These transition rules close the ghost-turn hole by making unresolved or replayed execution attempts explicit.

```ts
export function canTransitionRequestState(
  from: ChatRequestState,
  to: ChatRequestState
): boolean {
  const allowed: Record<ChatRequestState, ChatRequestState[]> = {
    queued: ["dispatching", "failed_retryable", "cancelled"],
    dispatching: [
      "awaiting_ack",
      "failed_retryable",
      "failed_fatal",
      "cancelled",
    ],
    awaiting_ack: [
      "awaiting_model",
      "awaiting_first_token",
      "orphaned",
      "timed_out",
      "failed_retryable",
    ],
    awaiting_model: [
      "awaiting_first_token",
      "timed_out",
      "failed_retryable",
      "cancelled",
      "orphaned",
    ],
    awaiting_first_token: [
      "streaming",
      "timed_out",
      "failed_retryable",
      "cancelled",
      "orphaned",
    ],
    streaming: [
      "completed",
      "cancelled",
      "failed_retryable",
      "failed_fatal",
      "orphaned",
    ],
    completed: [],
    cancelled: [],
    timed_out: ["replayed", "completed", "failed_retryable", "orphaned"],
    failed_retryable: ["replayed"],
    failed_fatal: [],
    orphaned: ["replayed", "completed", "failed_retryable"],
    replayed: [],
  };

  return allowed[from].includes(to);
}
```

## Critical Behavioral Rules

1. Never silently replay.
   If a timed-out or orphaned turn is reissued, create a new attempt object with a new `requestId`, an incremented `attemptNumber`, `wasReplay = true`, and `replayOfRequestId = oldRequestId`.
1. Never map warmup to offline.
   Only use `offline` for transport-unreachable or repeated hard reachability failure.
1. Never mark a user turn `answered` until a specific attempt reaches `completed`.
   That preserves transcript integrity.
1. Never conflate transport stall with request failure.
   A stalled, recovering, or recovered visible stream does not by itself prove that the provider is offline or that the request failed.
1. Never let recovery mint a duplicate turn.
   Recovery may re-establish observation of the original attempt, but it must not create a second assistant message for the same message/request pair.
1. Keep presentation timing policy out of the contract.
   Model/profile-specific TTFT windows, stall thresholds, and reconnect heuristics are future implementation concerns and belong in separate follow-up specs. The server-owned accepted-task execution envelope is not presentation policy; [ADR-087](./adr/087-accepted-chat-task-execution-deadline.md) governs it.
1. Keep observation timeout distinct from authoritative deadline failure.
   `timed_out` means an observer crossed a policy or UI threshold while the backend terminal outcome remains unknown. `CHAT_ACCEPTED_TASK_DEADLINE_EXCEEDED` means the server authoritatively exhausted the immutable accepted-task deadline and terminated the attempt; it emits `task.failed` and maps that attempt to `failed_retryable`. A prior `timed_out` or `orphaned` observation may reconcile to that authoritative state.
1. Preserve deadline failure finality for the same attempt.
   Durable completion already established inside the server envelope wins over an earlier observer timeout. Without durable completion, authoritative deadline exhaustion wins, and that same failed attempt must not later transition to `completed`. Partial streamed output is not durable completion, and replay requires a new request identity.

### Lifecycle evidence

Apply the [ADR-119 lifecycle distinctions](./adr/119-deterministic-execution-and-observational-integrity.md#lifecycle-evidence) to each attempt. Each claim requires evidence from its own boundary.

| Claim | Chat evidence |
| --- | --- |
| Request accepted | Successful enqueue under [completion acceptance ownership](#completion-acceptance-ownership). A pre-enqueue attempt row alone is insufficient. |
| Durable state changed | A canonical commit for the specific effect, such as a recorded cancellation request or an assistant message linked to its exact attempt. |
| Event publication | Evidence that the publisher emitted the event. Publication alone leaves receipt by any particular client unknown. |
| Client observation | An authorized client received or refetched the relevant state for that attempt. Other clients may still have older projections. |
| Verified completion | For a request-bearing reply, the [durable assistant link to the exact attempt](#message-identity-vs-attempt-identity) establishes completion. Readback can establish it before event delivery. |

The worker retains terminal authority. For account-owned, request-bearing completions, a cancellation acknowledgement confirms durable intent. It does not prove execution stopped. Under the [private native Recall rules](#cancellation-and-private-native-recall-on-the-integration-candidate), committed admission permits at most one handoff and proves neither delivery nor a completed reply. Reconciliation preserves the original deadline and cannot replay an admitted packet.

## What To Implement First

For beta shipping, implement this contract in three cuts:

1. Cut 1: frontend contract and UI truth.
   Add shared runtime tokens for provider and request states, change banner logic so warmup/degraded do not render as offline, and add explicit pending states in the per-thread run store.
1. Cut 2: request identity hardening.
   Introduce `messageId` versus `requestId` in frontend state, preserve unresolved attempts as `timed_out` or `orphaned`, and mark replay explicitly.
1. Cut 3: backend event enrichment.
   Emit enough task metadata to distinguish accepted, running, warming, first-token pending, completed, failed, and cancelled states while staying aligned with the canonical runtime token policy.

## Follow-up Implementation Specs

These are intentionally separate tasks. They are not implemented by this contract.

1. First-token expectation windows and model/profile-specific TTFT tuning.
2. Stream stall detection and heartbeat or keepalive policy.
3. Reconnect or resubscribe behavior for transport visibility recovery.
4. Duplicate suppression for late terminal events and recovered streams.
5. User-visible reconnecting or response-delayed banner policy.

## Hosted Room Message Authorship

`ChatMessage` now carries optional Hosted Room participant provenance:

- `hosted_room_participant_id` — nullable FK to `hosted_room_participants.id` (ON DELETE SET NULL)
- `sender_display_name_snapshot` — nullable, bounded (255 chars), immutable after creation

Key rules:

- Hosted Room human messages retain the canonical user/human role.
- Future agent messages retain the canonical assistant role.
- Participant authorship is separate from chat role — roles such as `member`, `owner`, or display names must not become chat roles.
- Message ID remains distinct from participant ID and request ID (ADR-003).
- Participant provenance is either both fields null (ordinary messages) or both non-null with a non-blank snapshot (room messages).
- Sender display name is a durable presentation snapshot, not global identity proof.
- Content remains semantically clean — participant identity is never embedded in message text.
- Participant-room-thread consistency is a worker/service proof obligation for
  metadata-bearing tasks; routes and task producers remain responsible for
  authorization before task construction.
- No message routes are implemented by this contract.
- No mention-triggered agent invocation behavior changes; explicit Guardian
  invocation is defined by the dedicated routes below.

### Canonical message-persistence seam

The canonical `create_message` persistence interface accepts optional structured
Hosted Room provenance through `hosted_room_participant_id` and
`sender_display_name_snapshot`. Ordinary callers omit both parameters and retain
paired NULL provenance. When supplied, both values are validated and inserted
atomically with the message row; provenance is never added through a later
message update.

Participant identity remains separate from the message role and content, and the
persistence layer does not grant or validate room authority. Worker and service
layers remain responsible for participant, room, requester, and lifecycle
authorization before using the seam. When a bounded Hosted Room task is present,
the chat worker passes the validated Guardian participant ID and the canonical
`Guardian` display snapshot in the same assistant insert. The worker does not
change model, prompt, retrieval, retry, queue, or task-schema behavior. Explicit
Hosted Room invocation routes prepare the bounded task context and delegate to
canonical acceptance; no later provenance update is used.

### Hosted Room message routes

Owner routes (authenticated account scope):
- `GET /api/hosted-rooms/{room_id}/messages` — list transcript with cursor pagination
- `POST /api/hosted-rooms/{room_id}/messages` — post human message

Guest routes (room-session cookie):
- `GET /api/hosted-room-session/messages` — list transcript with cursor pagination
- `POST /api/hosted-room-session/messages` — post human message

Explicit Guardian invocation routes:
- `POST /api/hosted-rooms/{room_id}/actors/{participant_id}/invoke` — owner-authorized asynchronous invocation
- `POST /api/hosted-room-session/actors/{participant_id}/invoke` — guest-session-authorized asynchronous invocation

Message behavior:
- Human messages persist as canonical `ChatMessage` rows with role `user`.
- Participant provenance (`hosted_room_participant_id` + `sender_display_name_snapshot`) is mandatory for newly posted room human messages.
- Server resolves room, thread, and participant — clients cannot supply these values.
- Read projection excludes account IDs, `extra_meta` internals, and request/task IDs.
- Pagination: `after_id` (cursor) + `limit` (default 100, max 200), ascending ID order.
- Lifecycle validation: closed rooms, revoked/expired invitations, and removed participants block reads and writes.
- No completion side effect from posting a message: mentions (`@Guardian`, `@Luna`) persist as text; explicit invocation requires one of the two routes above and a source `message_id`.

## Multimodal user content

User image attachments must reach a vision-capable model as image content,
alongside the user's text. Attachment labels and transcript placeholders alone
are not image input. OpenAI-compatible requests use `content` arrays containing
`text` and `image_url` parts; each image retains its options, including `detail`.
The Anthropic adapter translates image data URLs into `image` blocks with a
`base64` source, `media_type`, and `data`; Ollama retains its existing native
`images` adaptation.

The queued worker compatibility entry point applies the same image routing
helper after provider/model resolution and before each dispatch, including
rescue dispatches. Service-only invocation tests are insufficient proof of this
boundary: the worker entry point must also serialize synthetic historical and
fresh images through a mocked final transport. Missing private media refuses
before dispatch; this preparation does not select a different provider/model.

The completion service reads both composer attachment markers and structured
user content preserved in `extra_meta.original_content` or the queued latest
turn. Media stays bound to its authored user message. In the bounded history
sent to a known vision-capable model, prior images remain available for follow-up
questions without being reassigned to the latest user turn. Document text is
rendered through the existing inference renderer, including when combined with
images; document/control markers are not provider input.

Codexify `/media/` images are loaded from `STORAGE_BASE_PATH` (with the legacy
`GUARDIAN_MEDIA_ROOT` fallback) and encoded as image data URLs with MIME types
identified from their bytes. Direct reads require the same media signature as
the serving route, stay beneath that root, and exclude document paths, which
retain their additional account gate. When no root is configured, the internal
HTTP fallback uses `GUARDIAN_INTERNAL_URL` or the existing internal
`GUARDIAN_COMMAND_BUS_LOOPBACK_BASE` when configured and retains the signed
URL's query. An unavailable private image or a
missing source fails with `CHAT_COMPLETE_IMAGE_PAYLOAD_MISSING` before dispatch,
rather than silently losing the image or forwarding a private media signature.
Public image URLs remain valid provider inputs when local conversion is
unavailable.

This is request adaptation under the existing thread and provider authority,
aligned with ADR-003, ADR-069, and ADR-091. It adds no persistence schema,
provider/model selection rule, audio/video input support, or release claim.
The regression tests serialize the GPT-4o adapter request with real fixture
image bytes and mocked transport; they do not prove live provider understanding
or deployment. `00-current-state.md` remains release authority.

## Opt-in provider request inspection

This internal diagnostic slice captures a new actual completion attempt; it
cannot establish the payload of a past request. Release remains **HOLD**. It
adds no provider support, inference replay, retrieval policy, prompt editing,
or frontend viewer. The existing SystemPromptInspector continues to resolve
prompt metadata and estimates independently.

An authenticated account owner enables inspection for one ordinary completion
with `X-Provider-Request-Inspection: true` on
`POST /api/chat/{thread_id}/complete` (or `/chat/{thread_id}/complete`). Guardian
requires a canonical account principal, current thread ownership, and current
Project ownership through `projects.user_id` when the thread has a Project.
A static service key, local user hint, or operator credential alone does not
grant account content access. An independent operator content-read grant is
not implemented in this slice. Inspection is disabled by default.

The shared completion service retains ownership of consent, capture lifecycle,
and canonical request/task/attempt correlation. At each inference dispatch,
`ai_router` observes the final provider body after adapter transformation. The
observer uses `requests`' JSON serializer once and sends those same serialized
bytes as the HTTP body. It observes OpenAI-compatible, Ollama chat/generate,
DeepSeek, and MiniMax OpenAI/Anthropic request construction where these existing
adapters dispatch. Streaming iteration stays inside the observer scope. It
does not observe cancellation, readiness, image-download, or auxiliary model
requests outside that completion attempt.

Readback is `GET /api/chat/{thread_id}/debug/provider-requests/{task_id}`. It
requires the canonical authenticated account principal and rechecks thread
and Project ownership, the durable completion-attempt/task-to-thread binding,
and the original consent scope. A thread moved to another Project or transferred
to another owner invalidates its old capture scope. Cross-account or
cross-Project reads are rejected. Readback is read-only, carries
`Cache-Control: no-store`, and never consults current prompt assembly to invent
a missing capture.

Each capture includes exact UTF-8 `raw_json`, `request_json` parsed from those
same bytes, capture receipt timestamp, canonical request/task/attempt IDs,
provider, logical model, effective body model, and a transport dispatch index
within that canonical attempt. Endpoint fallbacks within one attempt and
subsequent tool-loop/retry attempts remain separate entries; no new attempt
identity is introduced. Model-visible field names (`messages`, `system`,
`prompt`, `tools`, `response_format`) are distinguished from accompanying
parameter field names without rewriting either. Provider-side templates,
tokenization, framing, and hidden defaults remain unobserved. Transport headers,
authentication, API keys, cookies, and endpoint credentials are not captured.
Secrets deliberately present in model-visible account content remain sensitive
account content; the inspection payload must not be exported to public logs.

The API and queue worker normally run in separate processes. The worker checks
existing consent and delivers captured bytes over the existing configured
Guardian internal HTTP base using the existing service capability. The
`GET`/`POST /api/chat/internal/provider-request-captures/{task_id}` endpoints
only check existing consent or accept delivery under that consent; they cannot
create consent or return raw content. They revalidate canonical binding and
ownership. Raw bytes never enter Redis tasks/events, Postgres, memory/search
indexes, analytics, or application logs. The task carries only an advisory
opt-in marker; that marker cannot authorize capture without API-local consent.

Retention is bounded API-process memory only: five minutes from consent,
actively deleted by a process-local timer even without readback. Restart,
expiration, failed delivery, missing consent, or hitting another API replica
returns `CAPTURE_UNAVAILABLE` when no actual captured payload exists. This
initial slice assumes one API process or routing to the process holding consent;
it does not provide replica affinity or a shared capture store. Capture failure
never triggers another inference request or prevents ordinary chat execution.

The limits are 2 MiB per serialized request, 16 MiB total raw capture bytes,
64 concurrent consent records, and 16 transport dispatch records per consent.
Oversized requests are delivered as size metadata without raw bytes; overflow,
size mismatch, invalid JSON, and memory-budget exhaustion produce an explicit
`CAPTURE_UNAVAILABLE` entry with omission reasons and byte-size metadata.
Content is never silently truncated and labeled complete. Additional dispatches
past the record ceiling are not retained; readback reports
`dispatch_limit_exceeded: true` and `capture_dispatch_limit_exceeded`. Missing
records never receive a reconstructed substitute.

This is aligned with ADR-069's distinction between internal diagnostics and
release proof, ADR-081's independent canonical Project/thread ownership, and
ADR-093's separation of Guardian routing authority from provider identity.
Operator analytics under ADR-039/ADR-049 do not gain raw-content access. No
persistent authority surface or new ADR is introduced. Deterministic synthetic
byte-equivalence, ownership, expiry, overflow, concurrency, relay, and chat
regression tests establish only their exercised test surface; supported-path
live qualification and a Raw JSON/Readable frontend viewer remain deferred.

### Ordinary chat thinking effort

On the ADR-052 Tester profile, the ordinary chat catalog advertises native
effort for the discovered DeepSeek Flash model at DeepSeek's native endpoint.
The descriptor requires Think mode. The composer can request provider default,
low, high, or max for the next completion. Admission checks the request against
the saved thread route, mode, and the persisted message ID returned to the composer.
A mismatched or missing receipt rejects a participating send before enqueue.
The accepted task carries the selection and server-resolved message ID across
worker retries and bounded tool calls. Each dispatch applies canonical model
selection, requiring current discovery for effort, and verifies route compatibility
before sending. A changed route can reject the turn and the user can retry at
the new route's default.

Provider default omits the native `reasoning_effort` field. Earlier clients
that omit the completion option retain their existing serializer behavior.
The setting is scoped to a turn and grants no egress, model, tool, or budget
authority. [DeepSeek Thinking Mode](https://api-docs.deepseek.com/guides/thinking_mode/)

The Air preview also advertises positive native effort levels for authorized,
provisioned OpenAI GPT-6 Luna, GPT-6.1 Terra, and GPT-6, 6.1 and 6.2 Sol
on the direct Chat Completions endpoint. In Think mode these routes accept
low, medium, high, xhigh, and max. Provider default omits the override.
The admitted model and provider remain bound across retries and fallbacks.
[OpenAI reasoning guide](https://developers.openai.com/api/docs/guides/reasoning)

For discovered MiniMax-M3.1-Flash on MiniMax's native endpoints, the Air
preview exposes low, medium, high, xhigh, and max in Think mode. Default
omits the override (MiniMax currently defaults to max). The OpenAI-compatible
endpoint takes `reasoning_effort` and the Anthropic-compatible endpoint takes
`output_config.effort`. Degraded discovery does not grant effort controls.
[MiniMax OpenAI API](https://platform.minimax.io/docs/api-reference/text-openai-api)
and [MiniMax Anthropic API](https://platform.minimax.io/docs/api-reference/text-anthropic-api).
