# ADR-091: Durable Chat Completion Attempt Authority

**Status:** Accepted for this bounded implementation — 2026-09-26

## Context

The shared `enqueue_chat_completion` service accepts ordinary chat, Hosted Room owner, and Hosted Room guest completions. A Redis task ID previously had no durable pre-execution binding to the chat resource that governs access. This blocks task-event authorization: knowledge of a task ID is not permission to read its events. ADR-003 already separates authored message identity from per-attempt request identity.

## Decision

Each new chat completion has a Postgres `chat_completion_attempts` row keyed by its canonical `request_id`, with a unique subordinate `backend_task_id` and a foreign key to its canonical chat thread. The shared acceptance service commits this row after acquiring its turn lock and before publishing the task to Redis. Queue failure retains the row with null `accepted_at`; successful enqueue records `accepted_at`. Failure to record that timestamp after enqueue degrades the acceptance receipt and is logged without denying already accepted work.

The same transaction stores the server-captured Persona profile ID and revision on the attempt. A revisioned ordinary selection with authenticated account custody also carries the subject and exact source-binding IDs valid at attempt creation under ADR-082 and ADR-084. Hosted Room and account-less selections remain descriptive. An absent historical record stays SQL NULL. Both canonical attempt readers return the original evidence. The queue snapshot retains its two fields, and worker execution and the canonical assistant result have their existing owners.

The thread is the authorization resource. Future task-scoped readers resolve `backend_task_id -> attempt -> thread` and then apply the existing thread or Hosted Room access policy. Ordinary thread ownership may resolve through `chat_threads.user_id`; a Hosted Room guest is not recast as that owner. Initiator metadata, if later retained, is provenance rather than authority.

Redis queues, locks, event streams and payloads, replaceable debug fields, and ephemeral acceptance participants do not establish ownership. A missing durable mapping must fail closed for protected task-scoped reads. Historical tasks are not backfilled from those sources.

## Scope and consequences

The shared service owns this invariant for all current completion producers. This decision does not implement the complete replay/orphan/request-state model or additional account identity. The task-event SSE route resolves `backend_task_id` through the durable attempt, authorizes its canonical `thread_id` through `require_thread_read_access`, and reaches Redis only after that decision succeeds. Unknown and Redis-only task IDs fail closed. This focused code/test qualification does not establish live public-ingress safety; the public-ingress proof remains HOLD, and no release support claim changes.

## Completed Persona execution evidence

The trusted native assistant writer may store a versioned request identity on
the result it inserts. For this evidence, the worker compares the original
attempt selection to both profile resolutions, checks the assembled system
message at dispatch and correlates the successful inference attempt to the
result. The writer rechecks admission custody under the locked attempt and
commits the witness with the exact assistant link. Historical rows retain SQL
NULL. PostgreSQL rejects witness changes after insertion.

The internal account-scoped reader joins the owned thread, accepted attempt
and exact native assistant. It rejects ambiguous links and checks the witness
against the request. The immutable admission record supplies any subject and
binding IDs. Generic metadata, old successful results, Hosted Room and
account-less requests supply no completed Persona witness. This adds no route,
queue field, access permission or release qualification.
