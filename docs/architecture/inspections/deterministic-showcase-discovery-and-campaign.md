# Deterministic Showcase: discovery and proposed campaign

Status: historical discovery proposal; subsequent authorized execution is linked below. No release qualification.
Inspection date: 2026-12-22 UTC.
Scope: actual Codexify frontend capture and Showcase Studio production tooling.

Review follow-up: the user accepted the architectural direction and authorized
bounded S0/S1, with newer source preservation and genuine runtime choreography
as explicit requirements. The discovery-time observations below are retained
as a historical snapshot. See the [S0/S1 execution receipt](../../../apps/product-demos/docs/deterministic-production-s0-s1.md)
for the reconciled newer commit, preserved config delta and execution blockers.

Local implementation follow-through: [AxisNode S0/S1 evidence](../../../apps/product-demos/docs/deterministic-production-local-s0-s1.md)
records successful package validation and A/B/C/D/A on the actual frontend,
without a reload or new production command surface. This proves the existing
authenticated device-local path. Local account-backed presentation requests
were rejected by the existing hosted-admission requirement, which was preserved.
This narrows the proposed local account-readback seam below; hosted persistence
remains unproven. S2–S5 await review of that bounded result.

Final campaign follow-through: after S0–S3 review and S4/S5 authorization, the
[S4/S5 evidence](../../../apps/product-demos/docs/deterministic-production-s4-s5.md)
records genuine capture, the 720-frame reference loop, offline reconstruction
and retirement. The original discovery observations below remain historical.
Mainline integration, publication and deployment await final review.

## Recommendation

Extend the existing standalone Showcase Studio with an external production runner, a small revision-bound browser adapter, versioned synthetic fixtures, and one capture-only loop composition. Keep application rendering in the actual frontend. Pass captured assets to Remotion across a file boundary. No production frontend change or new runtime authority appears necessary for the first four appearance configurations, but this is code-path evidence requiring an isolated proof.

Studio is on a recovery branch, not in the selected checkout. Integrating that existing package is a prerequisite, not authorization to rebuild it. Its existing scenes contain fallback illustrations and cannot serve as the genuine-UI-only campaign composition without a different asset policy. Add a composition that refuses missing captures rather than silently rendering invented product panels.

The smallest useful implementation sequence is: reconcile Studio source, prove isolated fixture loading and live appearance changes, then implement the reusable session lifecycle and render the loop. Stop for human review if any step needs a production bridge, changed authentication, new frontend preference semantics, or new runtime routes.

## Source boundary and evidence

The findings use two explicitly separate source revisions:

| Source | Observed revision | Evidence boundary |
| --- | --- | --- |
| Selected Cloud checkout, initially branch `work` | `eacd417c6cd7ddde5edac868e7eca9f1d4f2e6af` | Frontend, Guardian, Compose, fixtures, tests and current-state inspection. Clean before this report. |
| Local `origin/main` ref | `757d7a4d0e39662cc78f13565e2f50b5b1d03ddb` | An ancestor of the selected checkout; a local ref, not proof of today's remote tip. |
| Remote `codex/showcase-studio-recovery` | `288fa54876e6d0711e5022f32e7f07d270eeacb1` | GitHub connector inspection of the package and its commit. Parent is `757d7a4d0e39662cc78f13565e2f50b5b1d03ddb`. The commit adds only 17 files under `apps/product-demos/`. Not checked out or executed here. |

`git diff HEAD origin/main` was empty for the inspected Settings directory, AppShell, App, appearance route/service/tokens, demo scripts and base Compose file. In particular, the appearance controller, AppShell and Scout auth route have identical Git blobs at both local revisions. This supports combining those specific code-path observations with the recovered Studio package; it does not establish equivalence of the entire runtimes.

Evidence labels in this report:

- `proven-code-path`: readable implementation and mount/import tracing at the revisions above.
- `documented-contract`: an accepted contract or a documented tool workflow, not observed execution.
- `test-source`: existing assertions were inspected; they were not run in this discovery.
- `proposed`: a campaign design awaiting review and implementation.
- `unknown`: source, dependency, platform or live behavior not established.

There is no new `proven-live-runtime` evidence. No product server, database, browser capture, inference worker or renderer was started. No Air or Private Preview runtime was inspected or changed. The current release gate remains `HOLD` under [current state](../00-current-state.md); a successful demonstration would not change it.

Git transport could not verify the current remote main: `git ls-remote origin refs/heads/main` failed with CONNECT HTTP 503. A scoped Git LFS pull failed with Service Unavailable. Root/frontend package manifests, the Axis source manifest, and the old demo JSON fixture remain LFS pointers. Their payloads were not inferred. The GitHub connector independently located Studio and returned its pinned text sources. A main-branch package lookup returned 404; local tree inspection also found no `apps/`. The remote Studio commit is the positive evidence, rather than an inference from the 404.

## Existing reusable capabilities

### Showcase Studio

Pinned package evidence: [README](https://github.com/Resonant-Jones/Codexify/blob/288fa54876e6d0711e5022f32e7f07d270eeacb1/apps/product-demos/README.md), [package.json](https://github.com/Resonant-Jones/Codexify/blob/288fa54876e6d0711e5022f32e7f07d270eeacb1/apps/product-demos/package.json), [Root.tsx](https://github.com/Resonant-Jones/Codexify/blob/288fa54876e6d0711e5022f32e7f07d270eeacb1/apps/product-demos/src/Root.tsx), [asset resolver](https://github.com/Resonant-Jones/Codexify/blob/288fa54876e6d0711e5022f32e7f07d270eeacb1/apps/product-demos/src/demo-assets.ts), [launcher](https://github.com/Resonant-Jones/Codexify/blob/288fa54876e6d0711e5022f32e7f07d270eeacb1/apps/product-demos/scripts/studio.cjs), and [Remotion config](https://github.com/Resonant-Jones/Codexify/blob/288fa54876e6d0711e5022f32e7f07d270eeacb1/apps/product-demos/remotion.config.ts).

| Capability | Existing implementation | Reuse or gap |
| --- | --- | --- |
| Independent authoring environment | Node >=22, npm lockfile, React 19.2.3, Remotion/CLI 4.0.550, TypeScript 5.9.3 | Keep this package independent from the frontend's pnpm dependency graph. |
| Composition registration | `src/index.ts` registers `ShowcaseStudio`; `src/Root.tsx` registers two compositions | Register the new campaign composition here. |
| Frame-based storytelling | `SHOT_MAP`, `Sequence`, `useCurrentFrame`, interpolation and springs | Reuse frame-based composition concepts; no need for a separate timeline engine. |
| Formats | Interface Closeups: 1,800 frames; Personalized Presentation: 3,000 frames; both 1920×1080 at 30 fps | Neither is currently the requested four-look seamless loop. |
| Local assets | `demoAsset()` inventories files through `getStaticFiles()` under `demo/codexify/` | Useful asset boundary; add required-asset validation for this campaign. |
| Rendering | `typecheck`, `compositions`, `render` package scripts | Retain the existing render entrypoint. Browser capture is absent. |
| Private Studio | Dedicated launcher restricts HTTP listening to `127.0.0.1:5181`, rejects CLI overrides; disables Ask AI and Git source UI | Preserve the bind boundary. The README's suggestion to stop a conflicting listener must not override ownership-aware handling: fail on an unrelated occupied port. |
| Transient media | Package ignores public media, outputs, caches, dependencies and environment files; build-input JSON is exempted from LFS | Extend this narrowly for new small fixture/manifest source files. Preserve the npm lockfile. |

The [Closeups composition](https://github.com/Resonant-Jones/Codexify/blob/288fa54876e6d0711e5022f32e7f07d270eeacb1/apps/product-demos/src/compositions/CodexifyInterfaceCloseups.tsx) accepts partial asset overrides, but `ScreenshotPlane` draws a `FallbackCodexifyPanel` when media is absent. Workspace and Continuity shots also draw illustrative panels even when screenshots exist. Some shots add filters and crops. The [Personalized composition](https://github.com/Resonant-Jones/Codexify/blob/288fa54876e6d0711e5022f32e7f07d270eeacb1/apps/product-demos/src/compositions/CodexifyPersonalizedPresentation.tsx) uses a fixed asset map and an explicit placeholder when media is absent. Their source existence and the README's historical macOS setup claim are not current Cloud execution proof.

Keep those recovered compositions intact. The campaign should use required genuine captures, neutral framing and explicit editorial dissolves. It should not import production React components into Remotion or use the fallback panels as product evidence.

### Frontend presentation ownership

Mounted path: [App.tsx](../../../frontend/src/App.tsx) renders [AppShell](../../../frontend/src/components/persona/layout/AppShell.tsx), which imports [the active SettingsView](../../../frontend/src/features/settings/SettingsView.tsx). The similarly named `components/settings/SettingsView.tsx` is not the Settings component imported by AppShell.

[AccountPresentationController](../../../frontend/src/features/settings/accountPresentation.ts) owns the shared observable appearance state. AppShell subscribes through `useAccountPresentationSession()`. Settings callbacks call `accountPresentation.update()` with the current session epoch. AppShell derives its material tokens from those settings and passes the effective glass treatment to real components. These changes use React state subscriptions, not page navigation or a reload.

| Current field | Accepted values | Ownership and timing |
| --- | --- | --- |
| `theme_mode` | `system`, `light`, `dark` | Account controller; System also depends on OS media state. Use explicit Light/Dark in the campaign. |
| `base_color` | Six-digit hex color | Shared accent and background derivation; not an arbitrary stylesheet. |
| `background_depth`, `background_fade` | Numbers in 0..1 | Backdrop treatment; the active controls use 0.01 steps. |
| `surface_depth` | Integer 0..100 | Shared material density/lightness. |
| `surface_warmth` | Integer -100..100 | Current cool/warm control; positive Light values use the paper curve. |
| `glass_treatment` | `refractive`, `frosted`, `solid` | Saved preference is distinct from the effective accessibility result. |
| Wallpaper | Separate upload/clear operation | Account-owned blob or explicit device-local storage; asynchronous decoding must settle. |

Server validation is in [scout_auth.py](../../../guardian/routes/scout_auth.py), with defaults in [presentation_tokens.py](../../../guardian/presentation_tokens.py) and storage in [account_presentation.py](../../../guardian/services/account_presentation.py). Mounted routes are included with the auth routers in [guardian_api.py](../../../guardian/guardian_api.py):

- `GET/PATCH /api/auth/scout/profile/presentation`, using a browser-workspace UUID.
- `GET/PUT /api/auth/scout/profile/presentation/wallpaper`.
- Account greeting is a separate profile operation, not an appearance preset or identity inference.

Ordinary account sessions establish the canonical owner. Operator API keys are not a substitute for account authority on these routes; conflicting transports are rejected. Account settings follow the account unless an explicit browser-workspace override is selected. This workspace UUID is not the selected Project or a Git worktree identity.

The controller applies optimistic state, serializes patches, merges pending intent, and rolls back on failure. `update()` returns no completion receipt. It must not be treated as a successful save. Capture must await ready state, settled writes, no error, effective DOM state and, for account mode, server readback. Account changes advance an epoch and invalidate stale work. Focus/visibility and a 30-second refresh also matter to capture timing.

Device-local appearance is a distinct existing path: authenticated local API-key mode without an account bearer reads the `cfy.*` device keys and listens for storage changes. Remote logout and account mode do not inherit those values. Setting localStorage alone is therefore not a general personalization interface. The older `useThemeController` hook and screenshot tests must not be mistaken for the active account-owned AppShell path.

[glassTreatment.ts](../../../frontend/src/theme/glassTreatment.ts) can resolve a saved optical treatment to Solid when reduced transparency is requested. [paperTone.ts](../../../frontend/src/theme/paperTone.ts) implements today's shared Surface Warmth behavior. [ADR-064](../adr/064-orthogonal-ui-material-personalization.md) specifies a future separation of Surface Temperature and Paper Tone; it is explicitly not implementation proof. There is no independent Paper Tone field in the inspected controller/server schema. Do not add or advertise that independent control in this campaign. Any reconciliation of that design/code gap is separate architecture work.

### Fixtures, automation and isolation

| Existing source | Reusable capability | Limit requiring attention |
| --- | --- | --- |
| [scripts/demo](../../../scripts/demo/seed_demo_workspace.py) and [Makefile demo targets](../../../Makefile) | Synthetic account registration/login, thread/message loading, media uploads, count/order verification | Scripts load `.env.tester` and `.env.demo`, default to ports 8889/5174 and DB 5434, and reset all listed content of the configured account. No session ownership gate. Do not run unchanged. |
| [style_demo.mjs](../../../scripts/demo/style_demo.mjs) | Headless Playwright, real Settings interaction, explicit 1920×1080 viewport and screenshot | Uses old `Base color` and index-based sliders, old blur/preset assumptions, tester env fallback, tracked-tree output paths and a reload. Active UI instead exposes System Accent, named Depth/Fade controls and material controls. |
| [demo packet README](../../../Demo-Assets/peekaboo-demo/README.md) | Fictional workspace and historical repeat instructions | JSON payloads/assets require availability and provenance review. Existing captures/renders are historically tracked; do not use that retention model for new sessions. |
| [render_cinematic.py](../../../scripts/demo/render_cinematic.py) and [manifest validator](../../../scripts/demo/validate_cinematic_manifest.py) | Manifest-driven frame durations, finite camera/treatment ranges, source existence checks | FFmpeg still-image renderer, not Remotion orchestration or live capture. Its manifest contains capabilities the renderer does not fully consume, and it uses temporary/output paths unsuitable for the new lifecycle. Borrow validation patterns, not a second render authority. |
| [Playwright config](../../../frontend/src/playwright.config.ts) | Chromium project, viewport, external base URL, optional server start/reuse | Capture must disable accidental server reuse, use its owned base URL and independent browser context. Existing screenshot tests reload and sometimes tolerate missing selectors; they are not campaign acceptance proof. |
| [top chrome geometry](../../../frontend/src/tests/playwright/top_chrome_geometry.spec.ts) and [presentation readback](../../../frontend/src/tests/playwright/account_import_presentation_readback.spec.ts) | Useful DOM anchors, geometry checks, fresh-context/readback patterns | Reuse assertions selectively; do not run an import campaign or rely on network-idle while SSE is open. |
| [controller tests](../../../frontend/src/features/settings/accountPresentation.test.tsx), [shell material tests](../../../frontend/src/components/persona/layout/__tests__/AppShell.glassTreatment.test.tsx), [route tests](../../../tests/identity/test_account_presentation.py) | Source coverage for rollback, stale epochs, ownership, transport restrictions and effective material | Mocked controller/shell and route test sources, not browser execution evidence from this investigation. |
| [base Compose](../../../docker-compose.yml) | Parameterized frontend/backend/PostgreSQL ports, project-scoped volumes, migrator, genuine frontend service, E2E container | Mutable bind mounts, default env files, image tags and application state still require explicit isolation. A project name alone is insufficient. |
| [tester overlay](../../../docker-compose.tester.yml) | Example of session-auth environment and same-origin proxy | Fixed DB/backend ports, Tailscale identity/state, tester secrets and DeepSeek worker override make it unsuitable as a disposable production-session template. |
| [source-matched launcher](../../../scripts/whooshd_docker_smoke_up.sh) | Source/image/migration checks, explicit Compose project and project-scoped cleanup | May ensure a host Whoosh'd instance; expects inference inventory, defaults a project, uses temporary state and optional teardown. Do not invoke as the capture provisioner unchanged. |
| [Browser Host harness](../../../scripts/browser_host_harness/runtime.py) | Versioned fixtures, run manifest, separate credential file, bounded logging and cleanup patterns | Serves test origins and a Guardian stub. It is not the Codexify frontend runtime or an acceptable substitute. |
| [worktree discovery](../../../guardian/worktrees/service.py) and [worker leases](../../../guardian/agents/worktree_leases.py) | Read-only inventory and existing worker ownership concepts | Discovery deliberately cannot provision. Coding-worker leases belong to Guardian work orders; don't attach media sessions to that authority or database. Use ordinary Git worktrees in the external runner. |

## Minimum demonstration adapter

Proposed first choice: a Playwright-side adapter in Studio tooling, bound to one pinned source revision and one owned browser page. During an isolated Vite session it can import the existing `accountPresentation` module and invoke the same `update(settings, epoch)` path used by Settings. This is an internal-module dependency, not an existing public automation API; prove that Vite resolves the same singleton before treating it as viable.

The adapter needs only apply-current-appearance and observe-settled-appearance operations. It validates the seven existing fields, confirms the page origin and expected account/epoch, waits for readiness, applies a complete preset, and observes controller state plus rendered tokens and material attributes. It performs no account switching, schema writes, content edits, provider selection or arbitrary manifest-supplied JavaScript. The controller retains ordinary session authorization and persistence rules.

Keep the adapter script outside the frontend entrypoints. Add no `window.__demo`, query-string authority, build flag, unauthenticated route, exported production bridge or theme bypass. Its ability to import a module exists only in the owned development server/browser used for production. A normal built frontend may not support this import path; that is an explicit compatibility limit.

If internal-module reuse fails, ordinary rendered Settings interaction remains an available proof path. It may require returning to the same content view between looks, which is weaker spatial continuity. An account API patch also needs an explicit refresh of the already-mounted controller; HTTP success alone cannot prove live projection. Do not solve either limitation by adding production authority. Return the exact missing contract for review first. Device-local storage automation is an alternative only if the campaign deliberately selects that existing local mode and labels its persistence scope accurately.

## Proposed production lifecycle

```mermaid
flowchart LR
  A[Approved source SHA and scene recipe] --> B[Owned worktree and isolated runtime]
  B --> C[Synthetic fixture and real frontend]
  C --> D[Playwright choreography and capture]
  D --> E[Verified local capture assets]
  E --> F[Showcase Studio composition and render]
  F --> G[Preserved reconstruction packet]
  G --> H[Ownership-checked retirement]
```

All lifecycle steps belong to one external Studio runner. Git owns source, the fixture owns synthetic content definitions, the real frontend/controller owns supported presentation semantics, Guardian owns any account persistence, and Remotion owns editorial frame composition. No additional service, queue, database schema or general demonstration SDK is proposed.

1. **Resolve and pin.** Begin implementation on a temporary campaign branch after review. Reconcile the recovered package into that campaign without unrelated branch changes. Merge reusable tooling through normal review to main; do not auto-merge. For a production session, resolve an approved commit SHA once and create a detached, disposable Git worktree. Record product and Studio/tooling SHAs separately if they differ. Refuse dirty source, unavailable LFS payloads or floating package/image inputs. A worktree shares Git objects/config and is not a filesystem or credential sandbox.
2. **Allocate owned state.** Use ignored coordinator paths such as `.scratch/showcase/<session>/` and `.worktrees/showcase-<session>/`. Keep the run registry and preserved packet outside the disposable worktree. Atomically claim a unique session ID; record canonical repository/worktree paths, source SHAs, owner nonce, process start identities, Compose project, resource IDs and allocated ports. Credentials go in a separate restricted file, never the scene manifest or a command-line argument. Do not load ambient `.env`, `.env.tester`, Preview config, browser profiles or host application data.
3. **Resolve isolation before launch.** Use base Compose plus a narrowly scoped capture override. Specify project name, env-file and compose file list on every operation; disable implicit local overrides. Allocate free loopback frontend/backend ports, an optional isolated DB port, browser debugging only if needed, and Studio's required 5181. Start no service on a reserved Cloud system port. Require strict frontend port selection so Vite cannot silently increment. Abort on an occupied unrelated listener. Review the resolved configuration privately, with a separate redacted receipt.
4. **Create fresh runtime state.** Use fresh project-owned PostgreSQL and Redis, project networks, media/import/vector directories, dependency caches and any application home directories. Replace every mutable bind mount that could lead outside the worktree/session root; never inherit a shared `.chroma`, user home, model state, credentials or Docker socket. Source-match application images, record digests and migration content, migrate only the owned DB, then query its actual Alembic revision. Reuse immutable caches only when identified and excluded from teardown. The initial capture topology may omit inference workers because it only displays seeded content; if it differs from the profile's required services, record it as a capture-only topology, not a supported-Compose qualification. If visible product health requires workers, start the genuine declared services after capacity admission; do not fabricate healthy status.
5. **Seed synthetic content.** Version a small fictional Project, thread and document fixture with fixed text, dates and ordering. Use existing authenticated content routes where they fit. Create an ordinary synthetic account/session in the isolated DB if account mode is selected; verify canonical account ID rather than assuming username equals ownership. Fail if the database is not the newly owned empty fixture target. Record returned IDs in a fixture receipt, resolve them into route/action references and verify the visible counts/text. Do not submit completions. Any unavoidable direct fixture DB operation must be explicit, owner-scoped, confined to this DB and verified; no new product seeding endpoint. Default to fresh environments rather than deleting an existing account's content.
6. **Prepare and choreograph.** Start a new browser process/context with explicit viewport 1920×1080, device scale 1, Chromium build, locale, timezone, color scheme, reduced motion/transparency behavior and font inventory. Disable service workers for capture, stage all required local assets, and restrict browser/runtime egress to the declared topology. Record actual enforcement rather than merely a requested policy. Open one synthetic thread, keep route, Project, thread, scroll, workspace panes and sidebar geometry fixed, and move the pointer to a neutral position. Dismiss startup UI through existing controls. Wait for specific shell/content readiness, fonts and image decode, not global network-idle. Reject error banners and unresolved state instead of painting over them.
7. **Capture with receipts.** Validate a declarative frame schedule and field allowlist. Apply presets in one document without reload when the adapter proof supports it. Observe matching effective settings and stable layout before each capture. Log desired cue, dispatch, save/readback and settled-frame times separately. Count top-level navigation/document identity to prove continuity. Capture genuine full-viewport checkpoints and a sequential capture trace; continuous browser video may be retained for review. Do not claim wall-clock video recording is frame deterministic. Pin all timing inputs and use controlled clock/frame stepping only after verifying that the installed browser API and app timers support it; shader, compositor and animation behavior need separate observation.
8. **Compose offline.** Stage only the selected, hashed captures into the worktree's ignored `apps/product-demos/public/demo/codexify/runs/<session>/` namespace. Pass an asset index/scene recipe to a new registered composition. Rendering must not connect to the live app, carry account credentials, infer fixture data or choose placeholder imagery. Required inputs must exist and match the asset index before rendering. Retain source color and geometry; any crop, caption or dissolve is an explicit editorial operation.
9. **Preserve and retire.** Verify the final frame count/format and loop seam, then write a retention receipt before teardown. Stop only owned process groups and exact Compose resources whose recorded identities still match. Remove a clean, correctly registered session worktree with Git. Refuse force-removal, mismatched ownership, unexpected edits, symlink escapes or uncertainty; retain a blocked-cleanup receipt for inspection. Remove only recorded disposable volumes and directories, with no global prune, broad process-name kill or unrelated listener shutdown. Cleanup is idempotent and resumable after a partial failure.

### Reconstruction and retention contract

Retain a compact packet outside tracked source containing: source/tooling commit IDs and a way to recover them; fixture version and content digest; exact resolved scene manifest and four full presets; synthetic ID map and fixed time inputs; lockfile digests; image/browser/font/tool versions; redacted topology and capture settings; asset provenance, immutable references and hashes; capture/readback receipts; composition ID, render props and frame range; final media and checksum; validation and cleanup results.

Keep all input captures/assets required to rerender the accepted video in a selected private artifact location. A hash without retrievable bytes is insufficient. Preserve source reachability through mainline commits or a scoped source bundle if necessary. Retention is explicit: final output, required source captures and recipe are the minimum for exact editorial reconstruction; alternate takes, raw video and diagnostics are optional; database volumes, browser state, tokens and environment secrets are discarded by default. A reduced packet without capture inputs supports recreating a production attempt, not exact rerendering of its original imagery.

Durable reusable instructions, fixtures, presets and choreography contracts belong under `apps/product-demos/` on main after review. New small JSON sources need package-local `.gitattributes` exemptions from the repository's broad JSON LFS rule. Generated media and session state remain ignored and absent from the index. Do not migrate or delete historical demo assets as a side effect.

## Minimum viable four-look loop

Use one real synthetic thread and stable shell geometry throughout. No wallpaper is necessary for this proof; it avoids asset provenance and asynchronous wallpaper changes while exercising existing material and background controls. These are campaign recipes, not new shipped preset products. Values below fit the current schema; their aesthetic and accessibility quality is unproven until browser review.

| Recipe | Theme | Accent | Background depth/fade | Surface depth/warmth | Glass preference |
| --- | --- | --- | --- | --- | --- |
| A: cool dark | dark | `#5F8F95` | 0.65 / 0.25 | 55 / -20 | refractive |
| B: cool light | light | `#567F9A` | 0.25 / 0.70 | 40 / -30 | frosted |
| C: warm light | light | `#A27945` | 0.30 / 0.65 | 50 / 75 | solid |
| D: warm dark | dark | `#83729E` | 0.75 / 0.15 | 70 / 25 | frosted |

Suggested editorial duration: 720 frames at 30 fps, or 24 seconds. Each 180-frame slot contains a 156-frame hold and a 24-frame eased dissolve into the next genuine capture. Order is A → B → C → D → A. The final dissolve returns to the exact initial A capture, geometry, crop and overlays; render frames 0..719, with the virtual frame 720 equal to frame 0. Use zero-slope easing at the boundaries and verify the decoded seam. This is an editorial dissolve, not a claim that Codexify animates a smooth material morph itself.

Capture and editorial timing are separate. Application changes may settle asynchronously; the capture log records those actual timings. The Remotion manifest assigns accepted capture checkpoints to exact output frames. Under the accepted review amendment, the long-term production design must also choreograph and record actual application behavior, including live presentation changes, navigation, panel interactions and other supported UI actions. The four-look dissolve is only the minimum editorial proof. Keep recorded runtime actions distinct from editorial transitions; promote controlled browser-clock capture only after its timing proof, and do not stretch a wall-clock recording and call it deterministic.

MVD acceptance requires all seven requested steps: actual isolated frontend launch; verified synthetic content; four visibly distinct current settings; same-document changes where supported; genuine sequence capture; a reviewed seamless Studio loop; and owned environment retirement with reconstruction instructions intact. A rendered loop alone cannot prove the frontend switched without reload.

## Proposed implementation campaign

These are sequenced review slices, not issued tasks or authorization to execute them. No GitHub issues or board entries were created.

| Slice | Proposed affected files | Exit evidence and dependency |
| --- | --- | --- |
| S0: reconcile recovered Studio | Existing 17-file `apps/product-demos/` package; its README if needed | Retrieve the pinned recovery commit, compare with current main, preserve lockfile/launcher behavior, run package checks. Depends on source access; no product edits. |
| S1: prove fixture and live settings seam | `apps/product-demos/scripts/` browser proof and fixture loader; small `fixtures/` and `presets/` source definitions | One fresh owned runtime, real synthetic content, A/B/C/D/A in one document, controller/server/DOM readback and preserved geometry. No new frontend API. Gate before general lifecycle work. |
| S2: reusable session lifecycle | `apps/product-demos/scripts/` runner and capture Compose override; `docs/production-lifecycle.md`; bounded lifecycle tests | Provision two distinct resource namespaces without starting two heavy stacks, reject wrong targets, survive interrupted setup, selectively preserve and safely retire a session. Depends on S1 and host capacity. |
| S3: declarative choreography and capture | `apps/product-demos/src/production/` data contracts/validation if useful, `scripts/` capture driver, `scenes/` recipe, package-local attributes | Validate allowlisted settings, stable IDs, integer frame ranges, asset containment, bounded waits and complete capture receipts. Reuse S1 adapter; no generalized SDK. |
| S4: capture-only loop composition | `apps/product-demos/src/compositions/CodexifyPersonalizationLoop.tsx`, `src/Root.tsx`, required-asset validation, package scripts only as needed | New stable composition ID; fail on absent media; exact frame count; source captures unaltered except reviewed framing/dissolves; no fallback panels. |
| S5: production rehearsal and retirement | Runbook/README and a scrubbed proof receipt; generated output in ignored artifact storage | Reconstruct from the packet, rerender offline, inspect loop seam/legibility, verify safe teardown and clean Git index. Review presentation claims against current state. |

Existing frontend/Guardian files are inspection and regression surfaces, not intended implementation targets. Potential dependency changes belong only in Studio's `package.json` and npm lockfile. Reusing frontend Playwright requires explicit version resolution; otherwise pin a tooling dependency in Studio rather than depending silently on a neighboring install. Do not add Remotion to the product dependency graph.

## Missing contracts and architectural risks

| Gap or risk | Required resolution |
| --- | --- |
| Studio is a recovery-branch package, absent locally | Reconcile source before implementation. Do not silently promote branch code or make current-main execution claims. |
| No capture/session/choreography contract exists | Define one small recipe plus session/asset receipts in Studio. Separate immutable authored inputs from secrets and observed results. |
| No public live automation adapter or settled-save acknowledgment | First prove reuse of the existing controller and observe completion externally. Any production export/bridge needs a new review. |
| Optimistic updates, polling and account changes | Wait for settled same-epoch state and actual readback; abort on rollback or auth changes. Never capture a failed optimistic look as a saved configuration. |
| Existing demo reset/DB/environment assumptions | Require owned targets, explicit environment inputs and fresh fixture databases. Never point old scripts at tester/Preview state. |
| Fallback product drawings and historical claim text | Use a dedicated required-capture composition. Scope copy to demonstrated presentation capabilities; do not carry import, voice or memory claims from old scenes. |
| ADR-064 future axes differ from today's schema | Use current Surface Warmth behavior and state the limitation. Do not implement independent Paper Tone as campaign plumbing. |
| Git worktree and Compose names can look more isolated than they are | Audit mounts, image tags, env discovery, shared caches, browser state and process ownership. Restrict network at an enforced boundary when available. |
| Browser nondeterminism | Pin versions, fonts, media preferences, fixture time and layout. Record effective GPU/rendering environment. Repeat captures; quantify acceptable visual variation. Do not promise cross-platform bit identity. |
| Status polling, caret, hover, dock collapse, animations and clocks | Choose stable content/layout and explicit pointer/focus state, observe settling, preserve actual status. Any suppression affecting visible product behavior requires an explicit editorial decision. |
| Teardown races and partial failures | Persist owned resource IDs before advancing, validate identity again at cleanup, refuse unknown resources, preserve failure evidence. |
| Artifact references outlive disposable state | Keep the essential input bytes in the reconstruction packet before deleting volumes/worktrees. Check hashes and path containment. |
| Resource contention | Admit capacity before a run. Current-state records a historical Docker memory-pressure incident. Never stop or resize Air/Preview to create capacity for this campaign. |

The constitutional preflight is resolved as follows: Git/source and the ordinary presentation state are authoritative within their scopes; screenshots/logs/model suggestions are evidence only; the requested capability is isolated synthetic production; the user authorizes this discovery, while implementation remains a human-reviewed follow-up; reusable definitions become reviewed repository source and session artifacts remain owner-scoped private data; completion requires observed capture, composition, reconstruction and retirement receipts. No model output confers authentication or deployment authority.

ADR impact: this report changes no accepted contract. [ADR-046](../adr/046-axis-node-portable-reasoning-interface-contract.md), [ADR-064](../adr/064-orthogonal-ui-material-personalization.md), [ADR-069](../adr/069-codexify-beta-runtime-support-boundary.md), and the [constitutional heuristic](../codexify-constitutional-heuristic.md) bound the proposal. [ADR-096](../adr/096-adaptive-application-sidebar-posture-and-shell-boundary.md) is relevant if a later scene changes shell posture; its design must not be treated as proof of every implemented posture. Guardian coding-worker delegation/leases are outside this tooling boundary.

Stop and return for explicit review if discovery/proof requires: changing a production appearance schema or persistence meaning; adding a frontend demo command surface; weakening account transport/auth checks; moving orchestration into Guardian; introducing fixture authority into a deployed runtime; or changing release/support claims. Axis review is advisory; final implementation/architecture approval remains with the authorized human decision owner.

## Validation strategy

Discovery validation is documentation-only. No automated runtime tests apply to this report. The repository docs validator and report link/diff checks establish document consistency only. Failed Git/LFS access is a source-access limitation, not a failing product test.

Observed checks for this deliverable:

| Check | Result |
| --- | --- |
| `python3 scripts/validate_docs.py` | Passed; existing architecture entrypoint/link/heading checks. This validator does not inspect every report link. |
| Report-local evidence link, fence and whitespace check | Passed; all 35 relative file targets exist. |
| Source comparison for the inspected frontend, appearance, demo and Compose paths | Passed; no differences between the selected source and the recovery commit's parent for those paths. |
| Studio package/typecheck/composition checks | Not run; recovery source was inspected through the connector, not installed in this checkout. |
| Application/browser/render proof | Not run; deferred to the reviewed campaign. |
| Git/LFS source retrieval | Blocked by HTTP 503/Service Unavailable; connector text inspection recovered Studio evidence only. |

After S0, existing package checks are runnable from the repo root:

```sh
npm --prefix apps/product-demos ci
npm --prefix apps/product-demos run typecheck
npm --prefix apps/product-demos run compositions
```

For the later new composition, after its assets and registration exist:

```sh
npm --prefix apps/product-demos run render -- CodexifyPersonalizationLoop out/loop-smoke.mp4 --frames=0-59
```

The composition ID above is proposed, not currently registered. A final render must use the accepted manifest/props and all 720 frames. Run `ffprobe` on its resolved artifact path and inspect decoded boundary frames and two consecutive loop cycles. Studio remains loopback-only; offer a preview after a build and open it only on request.

Focused existing regression surfaces, if the adapter/fixture integration makes them relevant and manifests are available:

```sh
pnpm --dir frontend/src exec vitest run --config vitest.presentation.config.ts features/settings/accountPresentation.test.tsx components/persona/layout/__tests__/AppShell.glassTreatment.test.tsx
python3 -m pytest tests/identity/test_account_presentation.py
```

These are future checks, not results from this investigation. Backend tests may require their disposable PostgreSQL fixture prerequisites. Use a dedicated production-runner test configuration for new browser proof rather than changing the product's normal Playwright server-reuse policy.

Campaign validation must include meaningful failure cases: wrong origin/resource ownership, conflicting account transport, account-epoch switch, failed appearance save/rollback, unknown preset field, missing asset, unavailable font/readiness timeout, port collision, interrupted setup, and cleanup encountering an unrelated process or edited worktree. Verify that a second session cannot inherit the first session's browser/DB state or delete its resources. Compare repeated checkpoints under the pinned environment and report visual/timing variation separately from frame-count determinism.

## Axis review and follow-through

Review the source reconciliation, external adapter boundary, capture-only topology, retention minimum, and four-look editorial recipe. The next useful selected task is S0 followed by the bounded S1 proof; do not approve a general demonstration framework first.

This report is the only tracked change in this discovery. Production implementation, runtime qualification, standalone fixture contracts, source recovery integration, and campaign proof receipts are explicitly deferred. Suggested KB additions after review are the location/revision of recovered Studio, the account/device appearance distinction, the lack of a settled-save API, the current Surface Warmth/ADR-064 distinction, and the requirement that genuine-UI campaigns refuse fallback imagery.

### Orientation record

```text
axis_role: Axis reasoning interface for a review report
harness: Codex
interaction_mode: ORIENT -> REPORT
repository_root: /workspace/Codexify
initial_branch: work
report_branch: campaign/deterministic-showcase-discovery
source_head: eacd417c6cd7ddde5edac868e7eca9f1d4f2e6af
axis_node_schema_version: unknown; manifest payload unavailable through Git LFS
files_successfully_read: Axis README, invocation protocol, contract, knowledge source map,
  character directive, collaboration protocol; current state, architecture entrypoint,
  ADR index, agent operations, constitutional heuristic, issue/template and compiler
  protocols; task-relevant implementation, test sources and ADRs cited above
required_files_unavailable: docs/axis-node/source-manifest.json payload (LFS access failure)
current_supported_reality: local-first Beta; separately gated Preview; release HOLD
authority_hierarchy: current state for release truth; accepted ADRs/contracts for decisions;
  task scope; code/tests for specific implementation; older planning last
non_runtime_or_unproven_boundaries: Axis is docs-backed; Studio runtime and adapter proof
  unexecuted here; future material axes are not implementation
relevant_blockers: source/package availability; no owned capture-runtime proof
granted_working_scope: discovery and this written proposal, with docs verification/commit
unavailable_or_prohibited_capabilities: no deployments, Air/Preview mutation, personal
  workspace capture, production demo authority, or implementation in this deliverable
human_decisions_required: review source reconciliation and select a bounded implementation
  task; separately approve any material production contract/authority change
highest_confidence_next_action: reconcile pinned Studio source, then prove the existing
  live appearance seam in an isolated synthetic runtime
recommendation_evidence_classification: code-path and documented-contract; proposed,
  not proven-live-runtime
```
