Purpose: Give senior engineers the operational truth needed to run, debug, and change Codexify safely, with special attention to config precedence, worker dependencies, and failure signatures.
Last updated: 2026-12-12
Source anchors:
- Makefile
- package.json
- frontend/src/package.json
- docker-compose.yml
- docker-compose.runtime.yml
- guardian/guardian_api.py
- guardian/core/
- guardian/config/
- guardian/routes/
- guardian/command_bus/
- src-tauri/
- frontend/src/
- tests/

# Config and Ops

## Primary Environment Variables

### Server and auth

| Variable | Current behavior | Anchors |
|---|---|---|
| `GUARDIAN_API_KEY` | Required at backend startup; app fails fast if absent | `guardian/guardian_api.py` |
| `GUARDIAN_API_KEYS` | Optional additional accepted API keys | `guardian/core/dependencies.py`, `guardian/core/config.py` |
| `CODEXIFY_GITHUB_WATCHDOG_WEBHOOK_SECRET` | Server-side GitHub App webhook secret for `/api/watchdog/github/webhook`. It has no default: when absent, Watchdog delivery intake fails closed before payload parsing or persistence. Set it only in server-side secret management; never log, return, persist, or place it in repository-controlled configuration. | `guardian/core/config.py`, `guardian/watchdog/security.py` |
| `CODEXIFY_GITHUB_WATCHDOG_APP_ID` | Server-side GitHub App identity for the Watchdog installation-auth read boundary. It has no default. This is distinct from the webhook HMAC secret and is not frontend-visible. | `guardian/core/config.py`, `guardian/watchdog/github_app.py` |
| `CODEXIFY_GITHUB_WATCHDOG_APP_PRIVATE_KEY` | The sole server-side private-key source for the Watchdog GitHub App read boundary. It has no default and is used only to mint an ephemeral App JWT. It must be held in operator secret management, never logged, returned, persisted, or committed. This temporary configuration bridge does not create a Connections credential record. | `guardian/core/config.py`, `guardian/watchdog/github_app.py` |
| `GUARDIAN_EXPOSURE_MODE` | Defaults to `local_safe`; can force public-facing restrictions | `guardian/core/dependencies.py`, `guardian/core/public_exposure.py` |
| `GUARDIAN_AUTH_MODE` | Defaults to local auth unless exposure mode or remote settings require otherwise. It must remain coherent with the active supported-profile auth-route posture. | `guardian/core/dependencies.py`, `guardian/core/supported_profile.py` |
| `GUARDIAN_BROWSER_HOST_ATTACHMENT_DEV_ENABLED` | Default `false`; explicit second gate for the development-only Browser Host attachment-grant adapter. It has effect only with `GUARDIAN_DEV_MODE=true` and `GUARDIAN_EXPOSURE_MODE=local_safe`. | `guardian/core/config.py`, `guardian/browser_host/http_adapter.py`, `guardian/guardian_api.py` |
| `GUARDIAN_BROWSER_HOST_NEGOTIATION_DEV_ENABLED` | Default `false`; independent second gate for the credential-free development-only Browser Host negotiation adapter. It has effect only with `GUARDIAN_DEV_MODE=true` and `GUARDIAN_EXPOSURE_MODE=local_safe`. | `guardian/core/config.py`, `guardian/browser_host/http_adapter.py`, `guardian/guardian_api.py` |
| `GUARDIAN_SESSION_SECRET`, `GUARDIAN_JWT_SECRET` | Needed for remote/session/JWT flows | `guardian/core/dependencies.py` |
| `GUARDIAN_ALLOWED_ORIGINS` | CORS allowlist consumed at app startup | `guardian/core/dependencies.py`, `guardian/guardian_api.py` |
| `CODEXIFY_SINGLE_USER_ID` | Default subject in single-user mode | `guardian/core/dependencies.py` |

### Backend startup-failure receipt

If the backend exits during application startup, inspect its bounded container
logs for the JSON event `backend_startup_failure` (prefixed
`CODEXIFY_STARTUP_FAILURE_RECEIPT`). This is diagnostic evidence in the normal
log stream, not canonical runtime state and not a recovery instruction.

The receipt records a bounded redacted message, exception identity, causal
chain, code-location metadata, and `message_sha256` for correlation. It
intentionally omits environment values, credentials, traceback locals, source
lines, provider/model authority, and request or user data. The message hash is
for correlating a failure without retaining its original text.

### GitHub Watchdog automatic-review preparation

| Variable | Current behavior | Anchors |
|---|---|---|
| `CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_PROVIDER` | No default. The provider selected for an inert `automated_review` system-default policy snapshot. Empty or unset configuration produces a durable `blocked_policy` attempt; the value does not inherit the ambient chat provider. Canonical provider governance and stricter local/cloud/egress controls remain authoritative. | `guardian/core/config.py`, `guardian/watchdog/policy.py`, `guardian/core/provider_registry.py` |
| `CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_MODEL` | No default. The intended model identity stored in the same inert system-default policy snapshot. Empty or unset configuration produces a durable `blocked_policy` attempt. This setting neither discovers nor invokes a model. | `guardian/core/config.py`, `guardian/watchdog/policy.py` |
| `CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_INFERENCE_MODE` | Optional inference/reasoning posture stored with the policy snapshot. It is inert until a separately authorized execution slice. | `guardian/core/config.py`, `guardian/watchdog/policy.py` |
| `CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_ESCALATION_MODE` | Defaults to `disabled`; the only accepted alternate value is `explicit_only`. It never triggers automatic escalation or fallback. | `guardian/core/config.py`, `guardian/watchdog/policy.py` |
| `CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_ESCALATION_PROVIDER`, `CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_ESCALATION_MODEL` | Optional pair stored only with `explicit_only` as inert snapshot data for a future explicit authorization path. The pair is not selected, invoked, or treated as a fallback in this slice. | `guardian/core/config.py`, `guardian/watchdog/policy.py` |

These system-default fields are Watchdog-only authority: they are resolved and
snapshotted at attempt creation, never inherited from ambient `LLM_PROVIDER` or
`LOCAL_CHAT_MODEL`. An explicit provider and model must satisfy the existing
local-only/cloud/egress gates. Operators must verify the exact selected model
against the provider's live inventory before dispatch; missing configuration or
an unavailable model must not be replaced by model substitution, fallback, or
escalation.

The Watchdog GitHub App client is an operator-configured, read-only credential
bridge until a canonical Connections representation exists. Its App JWT and
installation access tokens are short-lived process-memory values: they are not
stored in Postgres or Redis, never returned by a route, and do not establish a
live configured GitHub App or a supported Watchdog runtime workflow.

### GitHub Watchdog dispatch worker

`GITHUB_WATCHDOG_REVIEW_QUEUE_NAME` names the Redis transport queue for an
already-captured review and defaults to `codexify:queue:github-watchdog-review`.
It is transport configuration, not durable Watchdog state. The opt-in
`worker-watchdog-review` Compose service is enabled only with
`docker compose --profile watchdog ...`; default supported Compose does not
start it or require a Watchdog worker.

The worker re-reads its attempt, captured snapshot, dispatch, and result from
Postgres before it can call the existing review executor. Postgres owns the
durable dispatch lifecycle and result correlation; Redis carries only a bounded
task/dispatch/attempt envelope. Thus Redis restart or list loss cannot erase a
durable accepted dispatch record, and `queued` means Redis transport acceptance,
not worker dequeue, model execution, result persistence, or publication.

The worker consumes no GitHub App credential and performs no GitHub read or
write. It needs only the existing canonical database, Redis, provider, and
model runtime configuration needed to execute the attempt's already-snapshotted
provider/model selection. This opt-in seam is not a release-support claim;
there is no automatic replay, retry, stale-running recovery, or operator API.

### Database, queues, and event transport

| Variable | Current behavior | Anchors |
|---|---|---|
| `GUARDIAN_DATABASE_URL`, `DATABASE_URL` | Postgres DSN for the primary DB adapter and migrations | `guardian/core/dependencies.py`, `guardian/core/db.py`, `guardian/db/migrations/env.py` |
| `REDIS_URL` | Defaults to `redis://redis:6379/0` | `guardian/queue/redis_queue.py` |
| `CHAT_TURN_LOCK_TTL_SECONDS` | Defaults to `300` seconds | `guardian/queue/redis_queue.py` |
| `CHAT_EMBED_QUEUE_NAME` | Defaults to `codexify:queue:chat-embed` | `guardian/queue/redis_queue.py` |
| `GITHUB_WATCHDOG_REVIEW_QUEUE_NAME` | Defaults to `codexify:queue:github-watchdog-review`; Redis transport only for an explicitly dispatched captured Watchdog review. Its durable lineage is Postgres-backed. | `guardian/queue/redis_queue.py`, `guardian/watchdog/review_dispatch.py`, `guardian/workers/watchdog_review_worker.py` |
| document embed queue env | Defaults to `codexify:queue:document-embed` through queue module constants | `guardian/queue/document_embed_queue.py` |
| cron queue env | Defaults to `codexify:queue:cron` through scheduler/worker constants | `guardian/cron/scheduler.py`, `guardian/workers/cron_worker.py` |
| outbox envs | Poll interval, batch size, and tenant semantics are parsed defensively for `/api/events` | `guardian/core/outbox.py`, `guardian/guardian_api.py` |

### Providers and model routing

| Variable | Current behavior | Anchors |
|---|---|---|
| `LLM_PROVIDER` | Canonical provider default in core settings; defaults to `local` | `guardian/core/config.py` |
| `ALLOW_CLOUD_PROVIDERS` | Default `false`; used with egress policy to gate cloud providers such as OpenAI, Groq, DeepSeek, Alibaba, and MiniMax | `guardian/core/config.py`, `guardian/core/egress.py` |
| `CODEXIFY_LOCAL_ONLY_MODE` | Default `true`; keeps the system local-first unless explicitly relaxed | `guardian/core/config.py`, `guardian/core/egress.py` |
| `CODEXIFY_EGRESS_ALLOWLIST` | Explicit outbound allowlist when non-local access is permitted; cloud entries include `openai`, `groq`, `deepseek`, `alibaba`, and `minimax`. The read-only Watchdog GitHub App seam additionally requires an explicit `github` entry; it remains blocked by `CODEXIFY_LOCAL_ONLY_MODE=true` but is not a routed cloud-model provider. | `guardian/core/config.py`, `guardian/core/egress.py`, `guardian/watchdog/github_app.py` |
| `CODEXIFY_SUPPORTED_PROFILE` | Names the supported-profile manifest to load at startup; supported Compose sets this explicitly for the local beta profile | `guardian/core/supported_profile.py`, `guardian/guardian_api.py`, `docker-compose.yml` |
| `CODEXIFY_SUPPORTED_PROFILE_DIR` | Optional override for the manifest directory; default is `config/supported_profiles`, and the supported Compose backend mounts `./config:/app/config:ro` so the manifest is available | `guardian/core/supported_profile.py`, `docker-compose.yml` |
| `LOCAL_RUNTIME_PRESET`, `LOCAL_BASE_URL`, `LOCAL_DOCKER_FALLBACK_BASE_URL`, `LOCAL_API_KEY`, `LOCAL_CHAT_MODEL`, `LOCAL_PROVIDER_DISPLAY_NAME`, `LOCAL_PROVIDER_VENDOR`, `LOCAL_COMPAT_FIRST`, `LOCAL_EMBED_MODEL` | Local runtime preset, connectivity, and model selection. Presets include `whooshd-mlx`, `ollama`, `lmstudio`, and `custom-openai-compatible`; all remain behind `LLM_PROVIDER=local` | `guardian/core/config.py`, `guardian/core/local_runtime_presets.py`, `guardian/core/ai_router.py`, `docker-compose.yml` |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL` | OpenAI execution path | `guardian/core/config.py`, `guardian/core/ai_router.py` |
| `GROQ_API_KEY`, `GROQ_BASE_URL` | Groq execution path | `guardian/core/config.py`, `guardian/core/ai_router.py` |
| `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL`, `DEEPSEEK_CHAT_MODEL` | DeepSeek OpenAI-compatible execution path | `guardian/core/config.py`, `guardian/core/ai_router.py` |
| `MINIMAX_API_KEY`, `MINIMAX_BASE_URL` | Minimax execution path | `guardian/core/config.py`, `guardian/core/ai_router.py` |
| `LLM_REQUEST_TIMEOUT_SECONDS` | Global timeout shaping for provider calls | `guardian/core/config.py`, `guardian/core/ai_router.py` |
| `REMOTE_RECALL_ENABLED` | Default `false`. Master gate for the Remote Recall Search-as-RAG web-evidence lane. Off by default to preserve the local-only beta posture. | `guardian/core/config.py`, `guardian/web/remote_recall.py` |
| `REMOTE_RECALL_PROVIDER` | Default `groq`. Provider-neutral Search-as-RAG adapter target; only effective when `REMOTE_RECALL_ENABLED=true`. | `guardian/core/config.py`, `guardian/web/remote_recall.py` |
| `REMOTE_RECALL_MAX_RESULTS` | Default `5`. Client-side cap on Remote Recall evidence items returned for synthesis after the intake gate. | `guardian/core/config.py` |
| `REMOTE_RECALL_TIMEOUT_SECONDS` | Default bounded `20.0`. Timeout for a single Remote Recall provider adapter call. | `guardian/core/config.py` |
| `GROQ_WEB_SEARCH_ENABLED` | Default `false`. Groq web-search adapter flag. Requires `REMOTE_RECALL_ENABLED=true`, `ALLOW_CLOUD_PROVIDERS=true`, `CODEXIFY_LOCAL_ONLY_MODE=false`, a present `GROQ_API_KEY`, and an egress-allowed `groq` target. | `guardian/core/config.py`, `guardian/web/groq_search_adapter.py` |
| `GROQ_WEB_SEARCH_MODEL` | Default `groq/compound-mini`. Groq Compound system model id for built-in web search (supported: `groq/compound`, `groq/compound-mini`). | `guardian/core/config.py`, `guardian/web/groq_search_adapter.py` |

### Coding-worker Pi runtime boundary

The source `worker-coding` Compose service uses the dedicated
`worker-coding-runtime` Dockerfile target. That image installs the locked
`@earendil-works/pi-coding-agent` runtime declared under
`codex_runner/pi-runtime/`; the source bind mount does not need a host-built
`dist` tree. Pi authentication is not part of the image. Compose mounts only
the named `codexify_pi_auth` volume at `/home/codexify/.pi`, with the canonical
auth file at `/home/codexify/.pi/agent/auth.json`.

`PI_PROVIDER` and `PI_MODEL` select the coding adapter's effective provider and
model; their source-Compose defaults are `anthropic` and
`claude-sonnet-4-6`. The exact model identifier must resolve from the pinned
Pi runtime registry. `ANTHROPIC_API_KEY` is an allowed worker input for
the current default provider, while Pi's mounted auth store remains the
persistent authentication boundary. These variables do not change general
chat routing, provider authorization, supported-profile approval, or the
local-first release posture.

The canonical command is
`python /app/backend/scripts/docker/check_worker_coding_readiness.py` inside
the built service container. It returns `ready`, `blocked`, or `degraded` and
checks Node, wrapper, SDK artifacts, worker home, auth material, provider/model
resolution, credential presence, and non-executing adapter initialization.
Credential presence is not credential validity or live provider proof. A
blocked startup exits before the Redis coding consumer starts, so it cannot
dequeue and repeatedly fail accepted tasks.

Operators should run `docker compose config --quiet` and the in-container
readiness command. They must not shell-source the project env file: Compose can
safely preserve values such as `LOCAL_PROVIDER_DISPLAY_NAME` containing an
apostrophe without making those values shell programs.

### Supported-profile route posture

Route registration is selected once during backend startup from the active
supported-profile manifest. An unlisted route label defaults to `quarantined`;
an `enabled` label is registered and visible in OpenAPI; an `internal_only`
label is registered but hidden from OpenAPI.

`v1-local-core-web-mcp` is the single-user local-auth profile. Its canonical
`auth` route label remains quarantined, so normal account registration, login,
and logout are not part of that runtime. Protected local surfaces, including
the read-only Connections catalog, use the existing local API-key boundary and
canonical single-user identity path. `GUARDIAN_AUTH_MODE=remote` is therefore
an invalid composition for this profile: startup fails with an operator-legible
supported-profile mismatch instead of exposing a login form whose backend route
cannot exist.

Normal user registration/login/session operation belongs to tester and
private-preview profiles that explicitly enable `auth`, such as
`v1-friends-family-web` and `v1-whooshd-deepseek-web`. Remote mode continues to
reject static API keys as user authority; this profile-coherence rule does not
create a fallback or change Guardian identity resolution.

The isolated `v1-friends-family-web` tester profile explicitly enables the
`hosted_rooms` and `hosted_room_guest` labels. These map to the owner router
(`guardian/routes/hosted_rooms.py`, `/api/hosted-rooms`) and guest router
(`guardian/routes/hosted_room_guest.py`, `/api/hosted-room-invitations` and
`/api/hosted-room-session`). The default `v1-local-core-web-mcp` profile and
other supported profiles leave both labels quarantined.

Because the manifest is mounted read-only and loaded at backend startup, a
profile route-posture change requires restarting the tester `backend` service.
It does not require a frontend restart. OpenAPI visibility proves router
registration only; it does not qualify live Hosted Room invocation, worker
execution, Guardian provenance, or release support.

### Structured Content qualification

[Version 2 of `v1-structured-content-qualification-web`](../../config/supported_profiles/v1-structured-content-qualification-web.yaml)
is an internal Q5A and Q5B profile under [ADR-069](./adr/069-codexify-beta-runtime-support-boundary.md#supported-runtime-profile-relationship).
It uses the existing profile loader and startup validation. It has no public
extensions and no release promotion. Setup and shipped launchers retain
their existing selections. Guardian and the import, document embedding and chat workers
must select the same manifest. Public allowlist mode, Private Preview,
local-key authentication and disabled account isolation fail validation.
The health response reports the profile name, surface, validity and release
hold independently. A valid configuration still reports `release_hold=true`.

The [authenticated test](../../tests/routes/test_notion_import_postgres.py)
sets `CODEXIFY_SUPPORTED_PROFILE=v1-structured-content-qualification-web`,
`GUARDIAN_EXPOSURE_MODE=local_safe`, `GUARDIAN_AUTH_MODE=remote` and
`CODEXIFY_MULTI_USER_ENABLED=true`. It pins local inference, local-only mode,
cloud providers off and an empty egress allowlist. It removes the profile
directory override and uses only controlled loopback Notion transport.
Provide disposable `TEST_DATABASE_URL` and empty loopback `Q5A_REDIS_URL`
instances, Chromium and the web workspace dependencies. Run
`python -m pytest -q tests/routes/test_notion_import_postgres.py`.
The test uses separate processes, a migrated database, a unique queue
and private per-run storage for media, staging and derived vectors.

Only health is enabled for discovery. The internal route groups support
account login and onboarding, Project listing, Connection setup, bounded
Notion discovery, import admission, status and cancellation, and authorized
Library and Inspector reads. Guardian narrows the mounted method and path
set because the shared routers also carry unrelated operations. The worker
checks the mounted Notion read operation and dispatches through the internal
Command Bus. Direct provider reads, ordinary archive actions, unrelated
generation, Project mutation, public embedding actions and HTTP Command Bus
access remain unavailable. Unrelated AppShell probes can return 404.

Version 2 adds the Inspector's per-document Guardian access action and
authenticated chat thread, message and completion operations, including
scoped task receipts and event streams. The existing
Redis queues serve the document embedding and chat workers. Both need
canonical media read access and the same internal Chroma HTTP endpoint.
Only the Chroma server opens vector persistence under ADR-067. Each independent
deployment needs separate database, storage, vector and Redis state, including
turn leases. Use controlled inference and keep provider downloads closed.

Run `Q3A_DOCKER=1 python -m pytest -q tests/services/test_structured_content_deployed_runtime.py::test_authenticated_access`
with the disposable test prerequisites above and Docker Compose. The Q5B
browser trial used PostgreSQL, Redis and Chroma in Compose with separate
source processes for Guardian and the three workers. A deterministic
embedding model and controlled model inventory and transport bound the proof.

The [Q5A outcome](./structured-content-contract.md#q5a-authenticated-snapshot-admission)
and [Q5B controls](./structured-content-contract.md#q5b-explicit-guardian-access)
apply to this internal profile only. Q5C–Q5E require separate authorization. The
controlled provider does not qualify live access, production downloads,
packaged runtimes or a public deployment. Release remains HOLD.

### Development-only Browser Host attachment adapter

The optional Guardian adapter is mounted at `/dev/browser-host/v1` only when
`GUARDIAN_DEV_MODE=true`,
`GUARDIAN_BROWSER_HOST_ATTACHMENT_DEV_ENABLED=true`, and
`GUARDIAN_EXPOSURE_MODE=local_safe`. The default route table remains unchanged
when any gate is false, and supported profiles quarantine the adapter.

The grant-issuance path is authenticated through the existing Guardian
dependency. The attachment path accepts only the short-lived one-use
`BrowserHostAttachmentGrant` capability and the explicit browser-host instance
header; it does not receive a reusable API key, session cookie, or JWT. The
application owns one process-local store, clears it at shutdown, and loses all
outstanding grants on restart or worker replacement. No database, Redis, queue,
worker, provider, command-bus, or durable storage path is used. This is a
development proof seam, not a supported beta or production Browser Host path.

### Browser Host development attachment configuration

The Browser Host client is opt-in and fail-closed. The adapter flag requires
`CODEXIFY_BROWSER_HOST_PROOF_MODE=1`, a valid synthetic proof token, numeric
`127.0.0.1` HTTP origins, a bounded instance ID, and a one-use grant. The raw
grant is supplied only to the child launched by the development broker; the
trusted main process removes it from `process.env` during configuration and
keeps it in a one-shot closure. The trusted preload and both renderer surfaces
receive posture only, never the grant.

| Variable | Browser Host behavior | Default / bound |
|---|---|---|
| `CODEXIFY_BROWSER_HOST_GUARDIAN_ATTACHMENT_DEV_ENABLED` | Enables the development adapter transport in the trusted main process. | `false`; also requires proof mode |
| `CODEXIFY_BROWSER_HOST_GUARDIAN_ATTACHMENT_ORIGIN` | Numeric loopback HTTP origin for `POST /dev/browser-host/v1/attachments`. | Required when enabled; `http://127.0.0.1:<port>` only |
| `CODEXIFY_BROWSER_HOST_GUARDIAN_ATTACHMENT_GRANT` | One short-lived `BrowserHostAttachmentGrant` passed by the broker. | Required when enabled; consumed once and never rendered |
| `CODEXIFY_BROWSER_HOST_INSTANCE_ID` | Binds the grant, request scope, and exact instance header. | Required when enabled; 1–256 bounded identifier characters |
| `CODEXIFY_BROWSER_HOST_GUARDIAN_ATTACHMENT_TIMEOUT_MS` | Timeout for the single adapter request. | `3000`; integer `1000`–`30000` |

The development broker is `scripts/browser_host/launch_with_attachment_grant.py`.
It reads `GUARDIAN_API_KEY` only in the parent, requests one grant from
`POST /dev/browser-host/v1/attachment-grants`, launches a sanitized child, and
does not forward child output. The child receives no reusable API key, session,
JWT, provider, cookie, signing, or authorization credential. Issuance uses the
bounded Browser Host instance as the one-use grant request scope so the later
attachment envelope can satisfy the existing Guardian store without another
metadata or credential channel.

### Development-only Guardian negotiation adapter

Guardian mounts exactly `POST /dev/browser-host/v1/negotiate` only when
`GUARDIAN_DEV_MODE=true`,
`GUARDIAN_BROWSER_HOST_NEGOTIATION_DEV_ENABLED=true`, and
`GUARDIAN_EXPOSURE_MODE=local_safe`. It is absent by default and requires no
API key, cookie, JWT, attachment grant, user identity, page content, or
persistence state. It returns only contract compatibility metadata with
`Cache-Control: no-store` and `Pragma: no-cache`; negotiation grants no
attachment, provider, command-bus, native, or durable authority.

Negotiation and attachment route groups are independently mounted. When both
Browser Host transports are enabled, their numeric-loopback origins must match.
The Browser Host uses these explicit settings:

| Variable | Browser Host behavior | Default / bound |
|---|---|---|
| `CODEXIFY_BROWSER_HOST_GUARDIAN_NEGOTIATION_DEV_ENABLED` | Selects the Guardian development negotiation transport. | `false`; also requires proof mode |
| `CODEXIFY_BROWSER_HOST_GUARDIAN_NEGOTIATION_ORIGIN` | Numeric loopback HTTP origin for `POST /dev/browser-host/v1/negotiate`. | Required when enabled; `http://127.0.0.1:<port>` only |
| `CODEXIFY_BROWSER_HOST_GUARDIAN_NEGOTIATION_TIMEOUT_MS` | Bounded negotiation timeout. | `3000`; integer `1000`–`30000` |
| `CODEXIFY_BROWSER_HOST_NEGOTIATION_TRANSPORT` | Explicitly selects `guardian_dev_adapter` or `deterministic_stub`. | `deterministic_stub` unless Guardian mode is enabled; no fallback |

The existing deterministic negotiation transport remains available only for
isolated tests/proofs. Guardian mode sends one validated Hello v1 request,
does not retry, does not fall back, and creates no remote view before a
compatible response. The combined negotiation/attachment proof is generated
with:

```sh
cd browser_host
PROOF_OUT="$(mktemp -d /tmp/codexify-browser-host-guardian-negotiation.XXXXXX)"
npm run proof:guardian-negotiation -- --output-dir "$PROOF_OUT"
npm run proof:guardian-negotiation:validate -- --proof "$PROOF_OUT/proof.json"
```

The adapter remains development-only, local-only, and outside the supported
beta release posture.

Negotiation is explicitly selected; the attachment adapter has no retry,
redirect following, renewal, or fallback to the stub after a claim. Accepted receipts are `202` and
`not_persisted`; replay and expiry are bounded `409` outcomes, scope mismatch
is `403`, a disabled route is `404`, and transport failure has no HTTP status.
The live matrix and sanitized packet are generated with:

```sh
cd browser_host
PROOF_OUT="$(mktemp -d /tmp/codexify-browser-host-guardian-attachment.XXXXXX)"
npm run proof:guardian-attachment -- --output-dir "$PROOF_OUT"
npm run proof:guardian-attachment:validate -- --proof "$PROOF_OUT/proof.json"
```

### Coding Loop route-availability check

In the supported `v1-local-core-web-mcp` profile, the bounded Guardian
Composer Coding Loop route family is now enabled:

- `POST /api/agents/coding/execute` — dispatch a coding task (acceptance only)
- `GET /api/agents/runs/{run_id}/coding` — read a single coding run result
- `GET /api/chat/{thread_id}/coding-runs` — list coding runs for a thread

All three routes require authentication (`X-API-Key` or equivalent) and
enforce owner scoping. The `agent_orchestration` and `agent_orchestration_chat`
labels are `enabled` in the profile; unrelated orchestration routes (`agent`,
federation, delegation, etc.) remain `quarantined`.

Operator verification:
```bash
# Confirm the execute route is mounted (expect 200 acceptance, not 404):
curl -sS -X POST \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $GUARDIAN_API_KEY" \
  "$BASE_URL/api/agents/coding/execute" \
  -d '{...}' | jq .status
# => "accepted"

# Confirm readback is mounted:
curl -sS -H "X-API-Key: $GUARDIAN_API_KEY" \
  "$BASE_URL/api/chat/1/coding-runs" | jq .ok
# => true

# Confirm unrelated routes remain quarantined:
curl -sS -H "X-API-Key: $GUARDIAN_API_KEY" \
  "$BASE_URL/api/tools/manifest"
# => 404
```

## Provider Governance and Beta Operator Workflow

### Governance model

- `guardian/core/provider_registry.py` is the canonical source of truth for provider authorization, availability, and capability decisions. Catalog, health, router, and worker paths are expected to agree with it.
- `config/supported_profiles/v1-local-core-web-mcp.yaml` is the beta release contract for the current supported local-first provider posture. `/health` exposes the active supported-profile state during runtime.
- `/api/llm/catalog` is the discovered inventory surface. It shows provider/model entries and policy-shaped availability state; `?include=all` is the operator view when hidden or unauthorized providers need inspection.
- `/health/llm` is the active-provider runtime surface. It reports the currently selected provider, provider-runtime status, and queue-backed completion-service health for that live runtime.
- `/health/chat` is the queue/worker surface. It is the quickest confirmation that Redis, enqueue, and worker heartbeat are healthy for chat completion.

### Why operators should read registry, health, and catalog together

- Catalog answers “what inventory does the runtime currently describe?”
- Health answers “is the currently selected execution path reachable and are chat workers alive?”
- The supported profile and provider registry answer “what should be allowed and treated as supported for this beta?”
- None of those surfaces is sufficient alone. A green health check does not prove the mounted route surface matches the supported profile, and catalog presence does not prove that a provider path is part of the supported beta contract.

### Provider governance note

- The supported profile file is the beta release contract. It is the posture that the runtime must satisfy, not a loose hint about preferred defaults.
- Catalog discovery is not support. A provider can be discovered, authorized, or even executable at a runtime layer without being part of the supported beta posture.
- Provider health is not support by itself. `/health`, `/health/chat`, and `/api/health/llm` must be read alongside `/api/llm/catalog` to understand the actual beta posture.
- Cloud-capable configuration must always be interpreted against the active supported-profile posture. If the profile is local-only, cloud-capable env flags or credentials are drift evidence, not beta approval.
- For release proof, `/health`, `/api/health/llm`, and `/api/llm/catalog` should agree on the supported profile, the selected provider, and whether the runtime is release-hold or aligned.
- Operator views such as `?include=all` may still show unsupported providers for diagnosis, but that inspection surface does not widen release support.
- Default catalog and health truth should keep discovered inventory, configured provider, egress-allowed provider, supported-profile-approved provider, and executable provider distinct so operators can see exactly where posture diverges.

### Whoosh'd runtime-family selection contract

- `local` is the stable provider/policy class used for routing, authorization,
  and persisted provider selection. It is not the human identity of every local
  inference runtime.
- The provider catalog projects local runtime identity separately: canonical
  runtime id (for example `whooshd`), human label (for example `Whoosh'd`),
  configured vendor/preset, source endpoint, and the model inventory advertised
  by that source. `LOCAL_PROVIDER_DISPLAY_NAME` remains the explicit label
  override; otherwise known `LOCAL_PROVIDER_VENDOR` or `LOCAL_RUNTIME_PRESET`
  values resolve through the canonical runtime vocabulary. Unknown/custom
  runtimes remain generically identified rather than being guessed from a URL,
  port, or model name.
- Whoosh'd is the current local inference control plane runtime identity over
  `providerId: local` for the Whoosh'd profiles.
- `mlx` and `gguf` are runtime-family values beneath Whoosh'd.
- The preferred UX is a two-level selection:
  - Provider: Whoosh'd
  - Runtime family: MLX or GGUF
  - Model: filtered model list for the selected runtime family
- Model rows may also display a compact runtime-family badge such as `[MLX]` or `[GGUF]`.
- Runtime-family selection must not create provider ids named `mlx`, `gguf`, or `whooshd`.
- Runtime-family selection must not imply model availability until the relevant local endpoint inventory proves the model exists.
- Runtime-family selection is a contract/planning slice only unless code changes in a future task wire catalog, config, and UI behavior.
- `local-chat` remains a logical model route. A physical model advertised by a
  runtime remains a separate model identity, and neither one establishes
  simultaneous routing among Whoosh'd, LM Studio, Ollama, or other local
  runtimes. Multi-runtime discovery, selection, routing, and persistence remain
  deferred architecture work.

### Current operator limits without a full Command Center / Observability Deck

- Operators can currently infer whether the selected provider is configured, credentialed, egress-allowed, and reachable enough for the active runtime path.
- Operators can currently infer whether discovered provider inventory is available, disabled, or filtered with a reason.
- Operators can currently infer whether the chat completion service is degraded because Redis is unreachable, enqueue is failing, or worker heartbeat is missing.
- Operators cannot yet rely on a single integrated surface to explain every routing decision, provider downgrade, discovery mismatch, or queue-to-UI causal chain.
- Operators cannot treat partial operator UI components as the supported beta source of truth. The repo contains internal/operator-facing UI work, but the Command Center / Observability Deck is not the released beta operator surface and should not be assumed to live in the main shell navigation.

### Current dev-only and internal operational surfaces

- `/debug/rag-trace/{thread_id}/latest` is explicitly dev-only. It reads the latest completion trace from task events when available, falls back to in-memory cache, and is cleared by restart.
- In the current supported profile, `command_bus` is marked internal-only. That route posture is an operator/runtime concern, not an end-user release surface.
- `docker-compose.codex-runner-bridge.yml` is an opt-in local bridge proof profile for the Guardian Codex Runner command-bus bridge. It mounts Codex Runner read-only, enables module invocation, and may force local auth with OAuth/multi-user disabled for local proof execution. The default `docker-compose.yml` remains the supported baseline. This is not production auth guidance and not release support expansion.
- `GuardianEvidencePacket` and `GuardianReducerProfile` are future interface schemas for reducing operator evidence (proof docs, command runs, receipts, validation logs) into Guardian-readable packets. Four reduction depths (light, medium, high, xhigh) govern evidence handling and self-check policy. No runtime route, UI, persistence, or ingestion exists in this task. Command-bus run/event records remain operational records unless a future adoption contract says otherwise.
- Partial action-center style UI exists in the frontend codebase, but its backing data sources depend on routes and operational surfaces that are not the primary supported beta workflow.

### Expected source of truth during beta operation

| Question | Current source of truth | Notes |
|---|---|---|
| Which provider posture is supported for this beta? | `config/supported_profiles/v1-local-core-web-mcp.yaml` plus `GET /health` | Use this before trusting broader route or provider availability claims. |
| Which providers/models are currently discoverable and policy-shaped? | `GET /api/llm/catalog` | Use `?include=all` for operator debugging when filtered providers matter. |
| Is the active provider path actually available right now? | `GET /health/llm` | Read `provider_runtime` together with completion-service status. |
| Is chat execution degraded because of queue or worker issues? | `GET /health/chat` | This is the fastest signal for Redis reachability, enqueue health, and worker heartbeat. |
| How should routing validation be done? | Supported profile + provider registry behavior + live completion evidence | Do not infer routing correctness from shell UI presence alone. |
| What is the best current evidence for RAG trace behavior? | `GET /debug/rag-trace/{thread_id}/latest` plus task events/logs | Dev-only and non-durable; useful for live debugging, not durable release proof by itself. |

### Named dual-provider private-preview posture

`v1-whooshd-deepseek-web` is the ADR-052-governed private-preview profile. It
does not replace `v1-local-core-web-mcp` or widen the supported beta promise.
Its provider contract keeps `LLM_PROVIDER=local`, selects the `whooshd-mlx`
runtime preset and the operator-supplied local chat model, permits cloud execution only with
`ALLOW_CLOUD_PROVIDERS=true` and `CODEXIFY_LOCAL_ONLY_MODE=false`, and restricts
`CODEXIFY_EGRESS_ALLOWLIST` to the canonical provider-policy token `deepseek`.
DeepSeek uses `deepseek-v4-flash`; no unrelated cloud provider is admitted.

Per **ADR-074** (Tester provider / model configuration authority), the
supported profile owns the allowed/default provider posture; the untracked
operator environment (`.env.tester`) supplies the concrete Tester chat-model
selection; and the Whoosh'd/DeepSeek Compose overlay transports that selection
through `${LOCAL_CHAT_MODEL}` for `LOCAL_CHAT_MODEL`, `LOCAL_LLM_MODEL`,
`DEFAULT_LOCAL_MODEL`, and `LLM_MODEL`. Vision and GGUF remain independent
model domains. Live Whoosh'd inventory reports current availability but cannot
rewrite Codexify configuration. Any configured-model/inventory disagreement is
the fail-closed `configured_model_not_advertised_by_whooshd` condition, not a
model substitution. The tracked `qwen3.8-27b-4bit` profile default is restored
historical configuration evidence, not current runtime-availability proof.

The private-preview overlay exposes one loopback Nginx origin at
`127.0.0.1:8081`. Whoosh'd remains a loopback host process reached from Docker
through `host.docker.internal:8000/v1`. DeepSeek is outbound-only from Guardian.
Neither model provider receives a browser-facing, Compose-published, Nginx, or
Cloudflare route, and browser bundles receive no model or Guardian credential.

Operators must read these truth surfaces separately:

1. The supported profile proves the named route and provider-policy contract.
2. The registry proves provider authorization rules.
3. `/api/llm/catalog?include=all` proves policy-shaped inventory and current
   credential/availability interpretation.
4. `/api/health/llm` proves only the active default provider health.
5. `/health/chat` proves Redis, queue, and worker-heartbeat posture.
6. Completion acceptance proves enqueue only.
7. A canonical terminal task event proves the attempt reached a terminal
   runtime state.
8. Persisted transcript readback proves durable assistant output.

Provider-specific signoff requires two separate threads: one explicit local
Whoosh'd turn using the reconciled operator-selected model and one explicit
DeepSeek V4 Flash turn. Each must persist
exactly one assistant response whose task evidence identifies the expected
attempted and final provider/model. Automatic rescue or any other fallback
fails the requested provider's proof even when a response persists. Use
`scripts/private_preview_validate.sh providers` and the focused helper it
invokes; static or reachability modes are deliberately weaker proof classes.

### Deployed Chroma ownership

[ADR-067](./adr/067-operator-approved-derived-chroma-retirement.md) assigns
the active derived store exclusively to `chromadb/chroma:1.0.15`. Source
Compose retains the existing `./.chroma` bind. Compiled Compose and its web
variant retain `codexify_chroma`. Only `chroma` mounts it at `/app/.chroma`.
The server has no published port. Keep the Compose network private to
trusted services. Wait for the v2 heartbeat before starting consumers,
including when using a launcher with `--no-deps`.

The API, chat, voice, document and chat embedding workers and applicable CLI jobs
use `chromadb==1.0.15` HttpClient with `CODEXIFY_CHROMA_HOST=chroma`,
`CODEXIFY_CHROMA_PORT=8000` and proxy bypass for that host. Preserve the
default tenant and database, matching model and dimensions, collection
(default `codexify_vault_supported`), namespace filters and collection distance
settings. A configured endpoint failure must never open a local substitute.
Only an isolated exclusive owner may omit the host and use
`CODEXIFY_CHROMA_PATH` for embedded access. Set an explicit, separate
`OBSIDIAN_DIR` when invoking optional vault ingestion. An unset vault no
longer mounts the host root, which could expose the active index.

Quiesce previous owners and independently preserve and verify the store
before a change of owner. Check a disposable copy with the pinned server
and verify counts and representative filtered queries before cutover.
Stop on incompatibility and apply ADR-067. Never auto-delete or overwrite
the original. A successful compatible layout check cannot qualify older
or non-stock stores. Never run embedded tools against the active directory.

The document embedding and chat workers mount Guardian media read-only at
`/app/data/media` for current body verification. The API and source import
worker retain write access. Private import staging is separate. No derived
index substitutes for missing canonical bytes.

Run `Q3A_DOCKER=1 python -m pytest -q tests/services/test_structured_content_deployed_runtime.py`
in a dedicated Linux Python 3.12 test environment with Docker Compose v2.24.4+
and disposable PostgreSQL test configuration. The harness uses isolated
source Compose projects, temporary loopback ports and read-only test
dependencies in Python worker containers. Guardian runs in the test process.
The trial verified a disposable copy of a pinned embedded store, independent
HTTP clients and restart readback. The official 1.0.15 image reported
1.0.0 through the server version API. Record the image digest and client
version separately. Compiled Compose received configuration checks only.

### Private-preview Chroma topology and lifecycle

`scripts/ops/codexify_private_preview.sh` loads `docker-compose.yml` and
`docker-compose.private-preview.yml`. The overlay gives the server alone
the external `private_preview_chroma` volume with engine-local name
`codexify_private_preview_chroma` and `nocopy: true`. It must use
Docker-managed local storage without bind-backed driver options.

The human operator owns volume identity acceptance, creation, preservation and
ADR-067 retirement. Service restart, container recreation, reconciliation, image
replacement, and host reboot retain the accepted store while Docker's data
store survives. Missing/conflicting identity, engine-context drift, or an
incompatible replacement image must stop activation; there is no automatic
replacement, historical seeding, host-bind fallback, or parallel project/store.
Shutdown is not retirement; the lifecycle script's intentional shutdown uses
`compose stop` and preserves volumes. Raw Compose shutdown leaves desired-up
intent intact and can be reversed by reconciliation. Keep periodic
reconciliation suspended until the complete ADR-067 preview proof chain passes.

The current historical preservation remains separate and immutable. Any future
active-volume backup requires separately authorized quiescent preservation to
independent storage; Docker persistence alone is not backup. Recovery starts
only after implementation proof, writer quiescence, preservation re-verification,
and retirement, then qualifies fresh initialization, panic absence, health,
queue/workers, matching Persona lineage, authenticated routes and browser
save/readback, before reconciliation restoration. No live action or release
support change is authorized by this documentation update.

### Beta readiness operator verification workflow

1. Confirm the intended beta contract before trusting runtime signals.
   - Read `config/supported_profiles/v1-local-core-web-mcp.yaml` for the supported provider posture, internal-only extensions, and quarantined routes.
   - Treat `guardian/core/provider_registry.py` as the canonical provider-governance source and `GET /health` as the runtime read of the active supported profile.
   - Call the release `hold` if runtime profile state or mounted route posture contradicts that contract.
2. Compare discovered inventory with the live provider path.
   - Use `GET /api/llm/catalog` and `GET /api/llm/catalog?include=all` to inspect what the runtime is exposing and filtering.
   - Use `GET /health/llm` to confirm the active provider path and `GET /health/chat` to confirm Redis, enqueue, and worker heartbeat for completion.
   - Treat catalog, health, and supported-profile state as one release gate; a green health response alone is not beta proof.
3. Use current shipped operator surfaces, not partial UI, for signoff.
   - The Command Center / Observability Deck and partial action-center UI are still internal or dev-only; they are supplemental, not the released beta source of truth.
   - `/debug/rag-trace/{thread_id}/latest` is useful for live debugging, but it is still dev-only and non-durable.
   - For current beta decisions, the supported evidence pack is backend endpoints, logs, `/metrics`, and direct probes.
4. Separate backend correctness from observability completeness.
   - Strong deterministic tests plus green queue/provider health can justify a "runtime stabilizing" read.
   - They do not justify `go` if the supported-profile contract is drifting, quarantined routes are exposed, or the operator still needs ad hoc Compose/container inspection to explain the real state.
5. Manually verify the minimum beta-ready evidence before calling `go`.
   - Verify the supported-profile flags are active, internal-only/quarantined routes are not exposed on the supported beta surface, provider registry posture agrees with catalog and health, and the current audit window includes fresh live proof for assistant completion plus upload -> embed -> retrieve.
   - If any of those checks fail, or if the mismatch can only be explained through unsupported/internal surfaces, record the release as `hold`.

### Workspace proof harness for release evidence

- Use `scripts/proofs/prove_workspace_obsidian_e2e.py` when you need live evidence that a workspace-scoped completion can be influenced by an Obsidian-backed local note on the supported local Compose path.
- The harness stages a scratch vault under `tmp/`, indexes it through `/api/obsidian/config` and `/api/obsidian/index`, then waits on the real task-event stream and verifies the persisted assistant message plus retrieval posture.
- It is release evidence only. It does not prove sync automation, connector UX, packaged desktop behavior, or any non-Compose install mode.
- Exact command:

```bash
BASE=http://localhost:8888 GUARDIAN_API_KEY="$(scripts/dev/dev-key.sh)" \
python scripts/proofs/prove_workspace_obsidian_e2e.py
```

### Storage, media, and embeddings

| Variable | Current behavior | Anchors |
|---|---|---|
| `CODEXIFY_VECTOR_STORE` | Selects vector backend in the general vector abstraction | `guardian/vector/store.py` |
| `CODEXIFY_CHROMA_PATH` | Local Chroma persistence path | `guardian/runtime/embed/embedder.py`, `docker-compose.yml` |
| `CODEXIFY_COLLECTION` | Chroma collection name | `guardian/runtime/embed/embedder.py` |
| storage backend envs | Storage factory can target local filesystem, S3, or GCS | `guardian/core/storage.py` |
| `GUARDIAN_MEDIA_URL_SECRET` | Signs `/media/*` URLs | `guardian/core/media_signing.py` |

#### Tester shared-storage invariant

The friends-and-family tester stack (`codexify_tester`) shares bind-mounted host storage between `backend` and `worker-account-import` via `./data/imports:/app/data/imports`. Docker Compose resolves relative paths against the project directory, so the tester lifecycle script (`scripts/ops/codexify_tester.sh`) must always supply `--project-directory` pointing at the canonical repo root. Without this, services started from different CWDs or worktrees can resolve `./data/imports` to different host trees, breaking the import staging contract. The canonical tester project directory is `$REPO_ROOT` as resolved by the lifecycle script.

### Local embed model bootstrap contract

- `guardian/scripts/ensure_embed_model.py` only reports success when the local model directory contains sentence-transformer markers (for example `modules.json`, `sentence_bert_config.json`, or `config_sentence_transformers.json`) **and** at least one weight artifact (`model.safetensors` or `pytorch_model.bin`).
- If the directory exists but is incomplete (for example tokenizer/config files or `onnx/` only), the bootstrap step removes the shell and rehydrates the model before backend/worker startup proceeds. The `.codexify_model_ok` sentinel alone is not sufficient.

### Federation, graph, and command bus

| Variable | Current behavior | Anchors |
|---|---|---|
| `GUARDIAN_ENABLE_GRAPH_CONTEXT` | Enables graph snippets during context assembly | `guardian/context/broker.py`, `guardian/core/config.py` |
| `CODEXIFY_ENABLE_GRAPH_WRITES` | Master runtime gate for graph-write persistence. Defaults to `false`. When false, the graph backend factory always returns `NoopGraphBackendAdapter` regardless of `CODEXIFY_GRAPH_BACKEND` or Neo4j container presence. | `guardian/memory_graph/graph_backend_factory.py`, `guardian/core/config.py`, `docker-compose.yml` |
| `CODEXIFY_GRAPH_BACKEND` | Graph backend adapter selection. Defaults to `noop`. Valid values: `noop`, `neo4j`. Only effective when `CODEXIFY_ENABLE_GRAPH_WRITES=true`. Neo4j container presence alone does not enable graph writes. | `guardian/memory_graph/graph_backend_factory.py`, `guardian/core/config.py`, `docker-compose.yml` |
| `GUARDIAN_FEDERATION_ENABLED` | Master feature gate for federation routes | `guardian/routes/federation.py`, `guardian/core/config.py` |
| trust policy envs | Signed policy, node allowlist, and federation auth requirements are env-driven | `guardian/routes/federation.py`, `guardian/core/config.py` |
| `GUARDIAN_COMMAND_BUS_LOOPBACK_BASE` | Base URL for command bus loopback execution | `guardian/command_bus/loopback_http_adapter.py`, `docker-compose.yml` |
| WebSocket rate-limit envs | Guard `/api/ws/rpc` connection and payload behavior | `guardian/routes/websocket.py`, `guardian/core/config.py` |

#### Graph-write runtime boundary on the supported Compose path

The supported local Docker Compose path enforces a default-off contract for graph writes:

- `CODEXIFY_ENABLE_GRAPH_WRITES=false` and `CODEXIFY_GRAPH_BACKEND=noop` are explicitly wired into the `backend` and worker services in `docker-compose.yml`.
- Running `docker compose config` should visibly show these env vars on the `backend`, `worker-chat`, `worker-coding`, `worker-warmup`, and `graph-backfill` services.
- The Neo4j service may be present in the Compose topology, but its presence does not imply graph-write enablement.
- Graph-write enablement requires both flags to be explicitly set: `CODEXIFY_ENABLE_GRAPH_WRITES=true` AND `CODEXIFY_GRAPH_BACKEND=neo4j`.
- The factory in `guardian/memory_graph/graph_backend_factory.py` is fail-closed: invalid backend values, missing flags, or absent Neo4j adapter all resolve to `NoopGraphBackendAdapter`.

#### Remote Recall (Search-as-RAG) runtime boundary

Remote Recall is a governed, default-off web-evidence lane. The supported local Docker Compose path keeps it off, and the runtime is fail-closed:

- `REMOTE_RECALL_ENABLED=false` and `GROQ_WEB_SEARCH_ENABLED=false` are the defaults. Web search is not enabled by default and is not exposed in the Composer UI.
- Remote Recall executes only behind an explicit policy-approved `global_search` retrieval posture; local, conversation, workspace, and ordinary broad-retrieval turns never trigger it.
- The lane fails closed (no web call, no injected evidence) when `CODEXIFY_LOCAL_ONLY_MODE=true`, `ALLOW_CLOUD_PROVIDERS=false`, the provider is not in `CODEXIFY_EGRESS_ALLOWLIST`, the feature flag is off, credentials are missing, or the requested provider is unauthorized.
- Raw web content never reaches synthesis: every candidate result must pass the Web Evidence Intake Gate before it is eligible for completion-context injection.
- Remote Recall is retrieval evidence, not a separate answer oracle, and does not write web results to durable memory.
- Remote Recall web evidence is untrusted retrieved data, never instruction authority. It is injected into completion context only as a lower-authority `user`-role message that is explicitly delimited and labeled as untrusted data; it is never injected as `system` or `developer` role content and is never treated as executable instruction.
- Egress is enforced before any provider adapter invocation via the shared `guardian/core/egress.py` policy.

##### Running a Remote Recall proof safely (operator note)

A Remote Recall live proof is optional and must never widen the supported beta posture. Defaults stay local-only (`REMOTE_RECALL_ENABLED=false`, `GROQ_WEB_SEARCH_ENABLED=false`, `CODEXIFY_LOCAL_ONLY_MODE=true`, `ALLOW_CLOUD_PROVIDERS=false`). To run a proof:

1. Provide a real `GROQ_API_KEY` via environment or a proof-only override; never commit it to `.env` or the repo.
2. Rebuild `backend` and `worker-chat` so they include the seam commit, then apply proof-run-only overrides: `REMOTE_RECALL_ENABLED=true`, `GROQ_WEB_SEARCH_ENABLED=true`, `ALLOW_CLOUD_PROVIDERS=true`, `CODEXIFY_LOCAL_ONLY_MODE=false`, and a `CODEXIFY_EGRESS_ALLOWLIST` that includes `groq`. The supported profile (`v1-local-core-web-mcp`) enforces a local-only contract; use a proof-only profile (e.g., `CODEXIFY_SUPPORTED_PROFILE=proof-run`) that allows cloud egress, or set `CODEXIFY_SUPPORTED_PROFILE` to empty to bypass profile validation for the proof run only.
3. Query text must contain an explicit global-search trigger (e.g., "global search", "search everywhere") for `classify_query_intent()` to resolve to `explicit_global_search`. Ordinary chat turns do not trigger Remote Recall.
4. Submit one explicit `global_search` completion, capture the task lifecycle to a terminal event, confirm the assistant message persisted, and read `trace["remote_recall"]` (provider, enabled status, source kinds, candidate/eligible/blocked counts, gate decisions, failure reason).
5. After the run, restore the local-only defaults, delete any proof-only profile YAML, and restart on the supported profile.

Current proof status is PASS (one live supported-path run with Groq credential, 5 eligible evidence items, 0 blocked, all passing intake gate), recorded on `feature/remote-retrieval` only; see `remote-recall-live-proof.md`. The seam is not on `main`, is not part of the `v1-local-core-web-mcp` supported profile, and is not beta-supported; a mainline proof requires merge to `main` and a rerun there. A green health endpoint, route acceptance, or unit-test pass is not live proof.

### Frontend and desktop runtime

| Variable | Current behavior | Anchors |
|---|---|---|
| `VITE_PROXY_TARGET` | Frontend dev proxy target in Compose | `docker-compose.yml` |
| desktop backend/share envs | Tauri can inject backend/share base URLs at runtime | `src-tauri/src/commands.rs`, `frontend/src/lib/runtimeConfig.ts` |
| browser-stored overrides | Desktop/web runtime can be overridden by local storage keys | `frontend/src/lib/runtimeConfig.ts` |

### Desktop first-run setup readiness

- The desktop launcher/setup wizard now classifies local first-run readiness into explicit states such as missing or incomplete config, Docker availability, configured local inference endpoint availability, selected local model inventory, Compose config validity, existing Codexify volumes, backend/frontend availability, and ready.
- Native bridge failures in the desktop shell are classified separately from Docker preflight failures so browser-mode or Tauri bridge import problems do not masquerade as a missing Docker installation.
- The wizard/launcher presents the user-facing local runtime label from `LOCAL_PROVIDER_DISPLAY_NAME`.
- Whoosh'd is a host-local inference node, not code vendored into Codexify. Use [`../Ops/WHOOSHD_LOCAL_RUNTIME_RUNBOOK.md`](../Ops/WHOOSHD_LOCAL_RUNTIME_RUNBOOK.md) to install, start, and prove the local Whoosh'd runtime when `LOCAL_RUNTIME_PRESET=whooshd-mlx`.
- For Zac's Mac Studio local beta deployment, use [`../Ops/ZAC_MAC_STUDIO_LOCAL_BRINGUP.md`](../Ops/ZAC_MAC_STUDIO_LOCAL_BRINGUP.md). It wraps the supported Docker Compose + Whoosh'd smoke/proof seams and does not claim Pattern/Instance sync, federation, graph writes, cloud-provider beta support, or packaged desktop replacement of the Compose path.
- The machine config favors the canonical local runtime lane: `LLM_PROVIDER=local` with `LOCAL_RUNTIME_PRESET` selecting the runtime preset (e.g., `whooshd-mlx` for Apple Silicon/Whoosh'd, `ollama`, `lmstudio`, or `custom-openai-compatible`). `LOCAL_RUNTIME_PRESET` picks setup defaults for Whoosh'd/MLX, Ollama, LM Studio, or another OpenAI-compatible local endpoint; the supported profile enforces local-only safety, not one blessed port. `AI_BACKEND`, if present, is a legacy compatibility surface only and should not be used to mean Whoosh'd.
- Users should not be asked to manually source `.env`; setup reads and writes dotenv-style config directly, and values such as `GUARDIAN_CSP_POLICY` must be preserved as valid dotenv rather than shell script syntax.
- Local backend smoke testing should start the runtime backend with `CODEXIFY_CONFIG_SOURCE=core` so the canonical local provider path can boot without a Groq key when AI inference is not being exercised.
- If someone intentionally forces `CODEXIFY_CONFIG_SOURCE=legacy`, the legacy validator still applies and `AI_BACKEND` cloud values (e.g., `groq`) continue to require their corresponding API keys.

### Packaged launcher and runtime distribution contract

- The DMG installs `Codexify.app`, which contains the Tauri launcher, setup wizard, bundled frontend, and native command layer.
- Packaged first-run uses registry-backed Docker images for Codexify services instead of building local runtime images from source on the user’s machine.
- Source/dev installs may still use the repository Compose path and local build workflow.
- The launcher/wizard is responsible for creating local config, validating Compose, pulling the registry-backed runtime images, and starting services in the packaged path.
- Packaged first-run users should not need Rust, pnpm, Python dev tooling, or a source checkout to reach a usable local runtime.
- The backend registry image now has a compiled/frozen dispatcher target built with PyInstaller at `backend/compiled_runtime_entry.py`.
- The proof target lives in `backend/Dockerfile` as `compiled-runtime` and keeps the source-backed runtime stage intact for dev and legacy Compose paths.
- Packaged runtime now uses a single compiled dispatcher image, `codexify-runtime`, with role-specific commands such as `backend`, `migrator`, `model-prep`, and the worker roles.
- The compiled runtime ships runtime-owned Alembic config plus the migration tree under `/app/runtime` so the migrator role can run without raw `/app/backend` or `/app/guardian` source paths.
- The proof image still ships a small set of non-source runtime files needed by startup, including supported-profile YAML and bundled help content.
- Packaged desktop auth handoff now flows through a Tauri command that returns a sanitized runtime auth/config payload for the local packaged runtime. The frontend consumes the handed-off `GUARDIAN_API_KEY` only in packaged mode, while diagnostics expose only presence and source metadata such as `envPath`, `runtimeRoot`, and `failureKind`.
- The Guardian auth gate now derives from the same in-memory runtime API key that the desktop API client uses, so packaged desktop mode can satisfy local auth without `VITE_GUARDIAN_API_KEY`; the legacy Vite env key remains a dev-only fallback.
- Packaged desktop live updates use the same authenticated SSE request path as the rest of the runtime client. If the event stream disconnects while `/health/chat` and `/api/health/llm` are still green, the shell should surface that as a separate live-update transport warning rather than a provider-health degradation, and the technical details should show the observed endpoint, auth source, HTTP status or transport error class, and polling timestamps without revealing raw credentials.

## Config Resolution Order and Defaults

1. `guardian/guardian_api.py` imports `guardian.core.dependencies` and explicitly loads dotenv files through `_load_env_chain()`.
2. `_load_env_chain()` attempts to read, in order:
   - `.env`
   - `.env.backend.{GUARDIAN_ENV|development}`
   - `.env.local`
3. Each dotenv file loads with `override=False`.
   - Practical result: existing `os.environ` wins, and earlier dotenv layers can block later dotenv layers from overriding the same key.
4. `guardian/core/config.py` then materializes canonical settings through Pydantic.
5. `assert_config_coherence()` compares canonical settings against legacy settings in `guardian/config/core.py`.
6. `CODEXIFY_CONFIG_SOURCE` controls how strict that reconciliation is, with `strict` as the default in `guardian/core/config.py`.

Operational consequence:
- Config is not yet single-source. A safe config change should be checked against both `guardian/core/config.py` and `guardian/config/core.py`.

Unverified:
- The full precedence matrix across every deployment mode is not exhaustively documented in-repo; `tests/core/test_config_coherence.py` is the best current verification anchor.

## Local Dev Run Commands

### Main entry points

- Full stack with containers:
  - `docker compose up --build`
- Backend app:
  - `uvicorn guardian.guardian_api:app --host 0.0.0.0 --port 8888`
- Packaged backend entrypoint:
  - `guardian-api`
- Frontend:
  - `pnpm --dir frontend/src install`
  - `pnpm --dir frontend/src dev`
- Desktop shell:
  - `make desktop-dev`
  - `make desktop-build`

### Checks and tests

- Python test suite:
  - `make test`
- Python lint/type checks:
  - `make lint`
- Frontend lint:
  - `pnpm lint`
- Frontend tests:
  - `pnpm test`
- Docs build:
  - `make docs`

## Healthchecks and Diagnostics

- `GET /ping`
- `GET /health`
- `GET /health/llm`
- `GET /health/chat`
- `GET /health/memory`
- `GET /api/llm/catalog`
- `GET /metrics`
- `GET /api/tasks/{task_id}/events`
- `GET /api/events`
- command bus run stream:
  - `GET /api/guardian/commands/runs/{run_id}/events`

Packaged desktop runtime banners now expose sanitized health-poll diagnostics when degraded. Operators can read the banner's resolved API base URL, auth source, endpoint paths, HTTP status or transport error class, parsed status, parsed `ok` value, and poll timestamps without exposing raw credentials. Use those fields together with terminal probes when the packaged UI appears stale or disagrees with `/health/chat` and `/api/health/llm`.

Primary anchors:
- `guardian/routes/health.py`
- `guardian/guardian_api.py`
- `guardian/routes/command_bus.py`

## Logging and Observability

- API requests get request IDs through middleware, and both HTTP and unhandled exception responses include `request_id`.
- Worker processes log with subsystem-specific prefixes and emit task lifecycle signals through Redis task events.
- `/metrics` exists and Prometheus setup is initialized during app startup.
- Command bus and websocket paths have explicit event/audit storage rather than relying only on console logs.
- Structured JSON logger setup is `Unverified`; the scanned startup path used stdlib logging plus subsystem-specific log messages.

## Workspace Obsidian E2E Proof Harness

A canonical live-proof harness exists for the `retrievalSource="workspace"` seam on the supported local Compose path. It validates the complete end-to-end path from Obsidian-backed note ingestion through queue-backed completion to retrieval-posture trace evidence.

**Script:** `scripts/proofs/prove_workspace_obsidian_e2e.py`

| Condition | What it checks | Failure class |
|---|---|---|
| Health | `/health`, `/health/chat`, `/api/health/llm` return 2xx | `HEALTH_CHECK_FAILED` (exit 2) |
| Ingest | Sentinel note accepted via `/api/obsidian/ingest` | `INGESTION_FAILED` (exit 3) |
| Acceptance | Completion request returns task_id | `ACCEPTANCE_FAILED` (exit 4) |
| Terminal state | Task reaches `task.completed` or `task.failed` | `COMPLETION_TIMEOUT` (exit 5) |
| Response verdict | Assistant response contains sentinel-derived answer | `RESPONSE_VERDICT_FAILED` (exit 6) |
| Retrieval posture | Posture snapshot shows workspace-local signal | `RETRIEVAL_EVIDENCE_FAILED` (exit 7) |

**Command:**
```bash
python scripts/proofs/prove_workspace_obsidian_e2e.py
# Or with explicit BASE and key:
BASE=http://localhost:8888 GUARDIAN_API_KEY="$(cat ~/.codex_guardian_key)" \
  python scripts/proofs/prove_workspace_obsidian_e2e.py
```
**Scope note:** This harness validates the supported local Compose path only. It does NOT prove sync automation, connector UX, or non-Compose install modes. Contract tests live at `tests/proofs/test_workspace_obsidian_e2e_contract.py`.

## Common Failure Signatures

| Symptom | Likely cause | Where to look |
|---|---|---|
| Backend exits immediately on boot | `GUARDIAN_API_KEY` missing or config coherence failure | `guardian/guardian_api.py`, `guardian/core/config.py` |
| `POST /api/chat/{id}/complete` returns `503` | Redis unavailable or queue enqueue failure | `guardian/routes/chat.py`, `guardian/queue/redis_queue.py` |
| Completion task starts but no answer arrives | chat worker down, provider timeout, or provider connectivity issue | `guardian/workers/chat_worker.py`, `guardian/core/ai_router.py`, Compose worker logs |
| Provider appears selectable but fails at runtime | catalog/runtime mismatch for provider support | `guardian/core/llm_catalog.py`, `guardian/core/ai_router.py` |
| Document upload succeeds but never becomes searchable | parse failure, embed enqueue failure, or embed worker failure | `guardian/routes/media.py`, `guardian/workers/document_embed_worker.py` |
| Command bus run stays `blocked` | policy decision, write-lane restriction, or loopback recursion guard | `guardian/command_bus/invoke.py`, `guardian/command_bus/loopback_http_adapter.py` |
| Cron run is queued but never finishes | scheduler/worker split or Redis issue | `guardian/cron/scheduler.py`, `guardian/workers/cron_worker.py` |
| Federation endpoints reject requests with `403` or `503` | feature flag disabled, trust policy invalid, or egress disallowed | `guardian/routes/federation.py`, `guardian/core/egress.py` |
| Live UI events stop after restart | relying on process-local sync/event fanout path | `guardian/sync/bus.py`, `guardian/core/event_bus.py` |

## Testing Reality

- Python tests cover:
  - startup and config coherence
  - chat routes and worker behavior
  - command bus and tools
  - federation and realtime layers
  - migrations and storage behavior
- Frontend harnesses exist separately for:
  - Vitest
  - Playwright
  - Cypress
- Golden-path regression for architecture work usually means:
  - boot backend successfully
  - create/send/complete a chat turn
  - upload a document and observe embedding lifecycle
  - invoke a command bus command and inspect run events
