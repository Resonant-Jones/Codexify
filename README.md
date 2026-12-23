<img width="1983" alt="Codexify brand banner" src="https://github.com/user-attachments/assets/deff1db0-28f7-4a01-8b1a-fce3249cb350" />

# Codexify

**A persistent, local-first AI workspace built around continuity, ownership, and human agency.**

Codexify gives AI work a place to live across sessions. Projects organize
threads and documents so you can return to the work, find the source material,
and continue with the context you choose to make available.

**Guardian** is the shared orchestration backend. It checks account and resource
access, coordinates workers and model calls, and records results. Codexify is
the persistent working environment surrounding inference.

Models supply inference; they do not own the workspace. Guardian routes requests
to configured model runtimes, while Codexify keeps its own conversation and
Project records. The architecture accommodates local runtimes and explicitly
authorized cloud providers, subject to configuration and policy. The current
Beta support boundary is local-only.

> The future of AI work is not just better models.\
> It is better boundaries.

**Release gate · HOLD.** Codexify is in local-first Beta hardening. Private
Preview has its own access and qualification gates. The stock Compose and
source-matched launcher paths each have a historical `PASS`, marked stale in
the qualification registry. See [current release state](docs/architecture/00-current-state.md)
and [qualification evidence](docs/qualification/README.md).

## Workspace Experience

Start a Project for a piece of work, organize its conversations and documents,
and return to it in another session without starting from an empty chat. With
local inference and embeddings configured, Guardian can use eligible workspace
material to inform a reply.

WebUI is the primary workspace. Desktop and Scout are separate client surfaces
built around the same Guardian backend: the goal is to carry the work forward,
not to bind it to one device or one model. Each client has its own supported
capabilities, access requirements, and proof boundaries.

<p align="center">
  <img src="docs/assets/codexify-ui-personalization.gif" alt="Codexify WebUI walkthrough showing appearance settings, workspace navigation, Persona Studio, and Documents" width="960" />
</p>

*Earlier WebUI walkthrough illustrating personalization and workspace navigation.
It is not a capture of the latest interface or evidence of cross-client parity.*

## Architectural Principles

- **Local-first operation.** The supported profile runs the workspace on a local
  Docker Compose node with cloud inference disabled. First setup may need
  internet access. Chat and retrieval depend on the relevant local services
  and model assets being ready.
- **Account and Project boundaries.** Guardian resolves who is requesting work
  and which resources that account can use. Client views, retrieved material,
  and model output carry no authority to widen that access.
- **Durable records with derived retrieval.** PostgreSQL is the canonical
  application authority for ownership and records such as Projects, threads,
  messages, and tasks. Retrieval indexes are derived from eligible sources and
  can be rebuilt from supported inputs. Redis coordinates queues, locks, and task
  events. [Data and storage](docs/architecture/data-and-storage.md) · [ADR-067](docs/architecture/adr/067-operator-approved-derived-chroma-retirement.md)
- **Verifiable execution.** Work can be accepted into a queue before it runs.
  Worker events report progress. Durable readback establishes whether the result
  was recorded. [System overview](docs/architecture/system-overview.md)

## Architecture at a Glance

The core chat path runs through Guardian. The dashed client connections show
separately scoped paths to the same backend.

```mermaid
flowchart TB
    Web["WebUI"] --> Guardian["Guardian API · account and policy checks"]
    Desktop["Desktop · Tauri"] -.-> Guardian
    Scout["Scout · iOS Preview"] -.-> Guardian
    Android["Scout · Android Internal"] -.-> Guardian
    Guardian -->|application records| Postgres[("PostgreSQL · canonical")]
    Guardian <-->|tasks and events| Redis[("Redis")]
    Redis -->|queued work| Workers["Chat and ingestion workers"]
    Workers -->|persist results| Postgres
    Workers -->|search and index| Retrieval[("Derived retrieval indexes")]
    Workers -->|chat inference| Model["Configured local model runtime"]
    linkStyle default stroke:#6e7781
```

## Capabilities and Maturity

The [Beta support boundary](docs/architecture/adr/069-codexify-beta-runtime-support-boundary.md)
defines the release scope. The evidence below applies to the named paths and
tested revisions.

| Surface | Scope and evidence |
| --- | --- |
| **WebUI and local core** | The Beta Supported envelope covers local inference, ordinary chat, durable threads, messages and tasks, supported document ingestion, workspace retrieval, account ownership, migrations, and diagnostics. Historical Compose runs observed browser chat, durable readback, retrieval, and restart recovery. Both receipts are stale. [Qualification registry](docs/qualification/README.md) |
| **Desktop** | The macOS-first Tauri shell presents the WebUI against Guardian. Its conditional Beta scope is as a client of the supported local node. Adapter and WebUI build evidence is bounded. Packaged desktop release qualification remains open. [Tauri parity checklist](docs/desktop/TAURI_PARITY_CHECKLIST.md) · [Bootstrap evidence](docs/architecture/adr/101-clone-to-ready-bootstrap-and-readiness.md) |
| **Scout iOS** | Native SwiftUI Preview client for Guardian chat, server status, and activity. The repository records a build proof. Hosted account access is Preview-gated, and Scout is outside the supported Compose qualification scope. [Scout iOS client and build evidence](mobile/scout-ios/README.md) |
| **Scout Android** | Native Kotlin and Jetpack Compose client integrated on `main` as an internal development surface under ADR-069. Historical emulator and hosted-path receipts are bounded to their evaluated revisions. The integrated client is not qualified for Beta or Private Preview release. [Scout Android client and evidence](mobile/scout-android/README.md) |
| **Campaign Runner** | Internal CLI/TUI and tooling for planned execution, evaluation, and receipts. A historical live run proved one supervised task through execution and independent evaluation at its recorded revision. The supported-profile Coding Loop remains qualification pending. [Runner guide](codex_runner/README.md) · [Supervised task proof](docs/architecture/proofs/runtime/2026-09-28-campaign-engine-milestone-a-single-task-supervised-usability-proof.md) |
| **Continuity** | Account-scoped history search has code and test coverage. Accepted-chat source custody has a focused disposable-PostgreSQL proof. Operator continuity routes are confined to the test-only profile, and automatic historical consultation in ordinary chat remains disabled. The integrated continuity Preview gate is open. [History recall contract](docs/architecture/account-history-recall-contract.md) · [Custody evidence](docs/architecture/proofs/2026-11-27-accepted-chat-source-custody.md) |
| **Imports and portability** | OpenAI/ChatGPT export import, owner-scoped recovery, and account export/restore are conditional within supported formats and scope. New staged transfer and Project routing have code, route, and disposable-database test evidence. Live qualification for the new routing and end-to-end import-to-recall proof remain open. [How to import a ChatGPT export](docs/Codexify/CHATGPT_IMPORT_RUNBOOK.md#webui-account-import-current-path) · [Import routing](docs/architecture/openai-import-project-routing-contract.md) · [Export and restore](docs/architecture/account-export-restore-contract.md) |
| **Integrations** | MCP is a bounded extension interface. Local Project-bound repository search is conditional on Guardian resolving the authorized binding. GitHub/Notion connector work has isolated preflight and setup evidence. Live activation and connector invocation remain outside those receipts. [Beta boundary](docs/architecture/adr/069-codexify-beta-runtime-support-boundary.md) · [Preview OAuth readiness](docs/Ops/private-preview-oauth-setup-readiness.md) |

## Getting Started

On macOS or Linux, start Docker with Compose v2 and have Python 3.10 or newer available.
Clone the repository and run the source setup entrypoint from its root.

```sh
git clone https://github.com/Resonant-Jones/Codexify.git
cd Codexify
./scripts/setup
```

Setup checks prerequisites, fills missing local defaults, acquires required
application assets, runs migrations, and reports the workspace URL when core
services are ready. Configure and verify a local provider and model before
chatting. Setup leaves host software installation, provider and model choice,
and inference downloads to you.

- Use `./scripts/setup --inspect` for prerequisites only or
  `./scripts/setup --json --no-open` for machine-readable output. After an
  interruption, rerun setup to recheck and resume from observed state.
- The named runtime profile is `v1-local-core-web-mcp` with `LLM_PROVIDER=local`,
  `CODEXIFY_LOCAL_ONLY_MODE=true`, and `ALLOW_CLOUD_PROVIDERS=false`. Follow the
  [operator configuration and diagnostics guide](docs/architecture/config-and-ops.md)
  or the [local Whoosh’d runbook](docs/Ops/WHOOSHD_LOCAL_RUNTIME_RUNBOOK.md)
  for provider setup and troubleshooting.
- [ADR-101 is Proposed](docs/architecture/adr/101-clone-to-ready-bootstrap-and-readiness.md).
  Its recorded bootstrap observations are branch-scoped. Independent Linux-host
  and packaged desktop qualification remain open.

### Credentials and Exposure

- Keep `.env`, API keys, and storage credentials local and out of Git. If setup
  finds existing data without its configuration, recover the original storage
  credentials before proceeding.
- Keep personal setup on loopback. Reserve `VITE_GUARDIAN_API_KEY` for trusted
  local use and leave it unset on shared or hosted builds. Any non-local
  deployment requires `GUARDIAN_AUTH_MODE=remote` with per-user session or JWT
  authentication before exposure. [Authentication boundary](docs/security/auth-boundary-decision.md)

## Documentation Map

- [Current release state](docs/architecture/00-current-state.md)
- [Architecture knowledge base](docs/architecture/README.md)
- [System overview](docs/architecture/system-overview.md)
- [Data and storage](docs/architecture/data-and-storage.md)
- [Architecture decision index](docs/architecture/adr/adr-index.md)
- [Qualification registry](docs/qualification/README.md)
- [Runtime configuration and diagnostics](docs/architecture/config-and-ops.md)
- [Local inference setup](docs/Ops/WHOOSHD_LOCAL_RUNTIME_RUNBOOK.md)
- [Security policy and reporting](SECURITY.md)
- [Authentication and exposure policy](docs/security/auth-boundary-decision.md)
- [Contributor workflow](CONTRIBUTING.md)
- [Collaborator onboarding](docs/Collaborators/README.md)
- [Source-available license](LICENSE)

### Contributor Checks

From an isolated Python environment at the repository root, install the CI
dependencies and run the documentation and README checks.

```sh
python -m pip install -r backend/requirements-ci.txt
make docs
python -m pytest -q tests/architecture/test_readme_claims.py tests/architecture/test_repo_structure_claims.py
```

## Repo Structure

- `frontend/` for WebUI, `src-tauri/` for desktop, and `mobile/` for Scout.
- `apps/product-demos/` for internal Showcase Studio production tooling, separate from deployed product runtime surfaces.
- `guardian/` for the API and workers, `backend/` for backend packaging, and `sql/` for database inputs.
- `codex_runner/` for Campaign Runner, with `skills/` and `tools/` for developer tooling.
- `browser_host/` for browser host development, `edge/` for edge adapters, `services/` for service adapters, and `flows/` for workflows.
- `config/` for runtime profiles, `docker/` for container wiring, and `scripts/` for operator commands.
- `docs/` for documentation, `tests/` for verification, and `.github/` for CI.

## Longer-Term Direction

### Ratified Continuity Design

Guardian Recall is intended to open authorized original evidence. Temporal
Recollection is intended to use eligible evidence to reconstruct a bounded
chronology for the current turn. Imprint_Zero is intended to propose learning
under consent, with the Unified Memory Store owning durable memory decisions.

The ratified design treats archive selection, model exposure, and learning as
independent owner decisions. Historical consultation defaults off. Explicit Recall
may request broader scope, while automatic original-source consultation stays
within the current Project when enabled. Trusted workers must revalidate the
original account, accepted work, and live authorization on execution and retry.
Integrated proof, including Temporal Recollection and selected imported
history, is required for the continuity Private Preview.
[ADR-016](docs/architecture/adr/016-continuity-governance-surface-contract.md) · [ADR-084](docs/architecture/adr/084-unified-account-owned-memory-store.md) · [ADR-112](docs/architecture/adr/112-trusted-worker-account-bound-dispatch.md)

### Beyond the Current Beta Scope

Selective cross-node collaboration and federation are longer-term directions.
Connected work across devices must preserve ownership, explicit permissions,
and source provenance. See the [architecture knowledge base](docs/architecture/README.md)
for the contracts and open proof gates.
