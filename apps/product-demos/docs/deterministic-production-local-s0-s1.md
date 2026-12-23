# Deterministic production: local S0/S1 evidence

Status: S0 package validation passed; bounded S1 device-local runtime proof passed.
Date: 2026-12-22 UTC. Interaction mode: EXECUTE -> PROOF.
Review gate: S2–S5 remain unstarted. No deployment or release qualification.

This continues the [Cloud source-custody receipt](deterministic-production-s0-s1.md)
and [accepted discovery](../../../docs/architecture/inspections/deterministic-showcase-discovery-and-campaign.md).
Cloud's Git/LFS/npm failures were environmental blockers. Local execution
established the result below without replacing dependencies or illustrating UI.

## Source custody

The recovered branch `campaign/deterministic-showcase-s0-s1` contains the exact
commits `250c7feeb1b3ada0dbd76588e90b581f08b59cee` and
`ad1d43f3090f5e0f3b6b8d3544bcfebe0a85fda2`. A verified Git bundle transferred
the genuine campaign objects back to AxisNode; its SHA-256 is
`b3dbc8a0db771fbd562089fd8e732f1058ecaa2cea218102449938350b019000`.
The original Studio commits, including `0bdfc1925fd02cc90df03b911c692d020c3d77a2`,
remain in ancestry.

The isolated sparse worktree is
`/Users/resonant_jones/Keep/Resonant_Constructs/codexify-showcase-studio/.worktrees/showcase-local-s1`,
on temporary branch `campaign/deterministic-showcase-axis-s1`. The application
source at capture was pinned to `ad1d43f3090f5e0f3b6b8d3544bcfebe0a85fda2`.
Only Studio fixture/driver files were added for the proof. Guardian mounted
that source read-only; tracked product runtime files had no diff.

The original checkout remained at `0bdfc1925f`, with its sole existing dirty
`remotion.config.ts` edit preserved. Its SHA-256 remained
`47d82c2ae612f96beb4d1aff7b3797a5825fc83bd3f9853f54ae848934087dfb`.
The newer homepage and reusable scenes were executed as recovered, not rebuilt.
No original tracked file, shared runtime or other worktree was repurposed.
All 18 original Studio payloads were compared locally, accounting only for the
preserved config delta and this task's fixture Git attribute.

## S0 observations

| Check | Observed result |
| --- | --- |
| Studio `npm ci --prefer-offline --no-audit --no-fund --fetch-retries=0 --fetch-timeout=15000` | Passed; 242 packages, original npm lock retained. |
| Studio `npm run typecheck` | Passed. |
| Studio `npm run compositions` | Passed after authentic LFS hydration; all nine registrations discovered. |
| Frontend `pnpm --filter guardian-monorepo install --frozen-lockfile --ignore-scripts --prefer-offline` | Passed; original lock retained. |
| `pnpm --dir frontend/src exec playwright install chromium --only-shell` | Passed; Playwright 1.56.1 / Chromium 141.0.7390.37. |
| Actual Guardian migrations on owned PostgreSQL 15 | Passed; database readback `c43a20261217`. |

The nine registrations were `CodexifyInterfaceCloseups`,
`CodexifyPersonalizedPresentation`, `CodexifyHomepageShowcase`,
`CodexifyGuardianFeature`, `CodexifyFeedFeature`,
`CodexifyPersonalizationFeature`, `CodexifyHeroPoster`,
`CodexifyDesktopPoster` and `CodexifyMobilePoster`.
Remotion 4.0.550 accepted the preserved configuration. Composition discovery
does not attest publication, licensing or successful final-media rendering.

An initial composition attempt encountered a root manifest still represented
by an LFS pointer. Authentic local LFS payloads resolved it; no manifest,
dependency version or application component was reconstructed.
The pre-existing Vite duplicate-style warning in `SettingsPanelDock.tsx`
was observed and left unchanged.

## S1 observations

The [versioned synthetic fixture](../fixtures/s1-personalization.json) contains
one project, one thread and three explicitly synthetic user messages. Ordinary
authenticated APIs created them in the owned database. Independent API readback
confirmed thread 6 belongs to synthetic project 7. No model response was
fabricated and the driver made no completion request.

The [bounded external driver](../scripts/s1-personalization-proof.mjs) loaded the
actual Vite frontend at `http://127.0.0.1:5179/chat/6` in a fresh browser context:
1920 × 1080, DPR 1, en-US, UTC, reduced motion, service workers blocked, explicit
font readiness and pointer placement. Browser HTTP requests to other origins
were denied; none were observed in the successful take.

The driver imported the existing
[appearance controller](../../../frontend/src/features/settings/accountPresentation.ts)
through Vite's existing source-module serving and called its normal epoch-scoped
`update`. No frontend hook, injected rendering component, Guardian demonstration
route or production command surface was added.

| Look | Theme / accent | Background depth / fade | Surface depth / warmth | Glass |
| --- | --- | --- | --- | --- |
| A | dark / #5F8F95 | 0.65 / 0.25 | 55 / -20 | refractive |
| B | light / #567F9A | 0.25 / 0.70 | 40 / -30 | frosted |
| C | light / #A27945 | 0.30 / 0.65 | 50 / 75 | solid |
| D | dark / #83729E | 0.75 / 0.15 | 70 / 25 | frosted |

Observed sequence: **A -> B -> C -> D -> A**.

- All five checkpoints had ready, settled, error-free controller state with
  exact settings, device-storage reread and corresponding DOM tokens/material.
- Document time origin, controller epoch and thread route stayed constant.
  There were zero top-level navigations during the appearance sequence.
- The measured top dock and first fixture-text bounding boxes were identical
  at all five checkpoints; the assertion allowed at most one CSS pixel.
- The actual Workspace button opened the real pane and closed it in the same
  document. This is recorded application interaction, not an editorial effect.
- Four captures were visually inspected: the content and layout remain
  recognizable while theme, accent and material change. No page errors occurred.

Appearance dispatch-to-captured-checkpoint intervals were 1274, 1280, 1214, 1290
and 1231 ms, including a deliberate 900 ms capture hold and screenshot work.
These are observed wall-clock timings, not frame-accurate scheduling or
measurements of intrinsic product-animation duration.

The unedited Playwright WebM is VP8, 1920 × 1080, 25 fps, 13.92 seconds,
1,205,291 bytes. It includes real startup/settling and UI actions. There are no
editorial transitions in this take. The accepted four-look editorial dissolve
and seamless Remotion loop belong to later reviewed stages and were not made.
Full video decoding with ffmpeg completed without errors.

## Newly established constraints

**This proves authenticated device-local appearance, not account sync.**
The initial ordinary account-backed attempt reached the real frontend and auth
APIs, but GET/PATCH of Scout presentation requires
[hosted admission](../../../guardian/routes/scout_auth.py):
`private_preview`, the designated hosted origin and a verified Access assertion.
A local request returned HTTP 400, `Hosted Scout composition required`.
No hostname, admission header or hosted authority was forged. Preview was not
used, reconfigured or weakened.

The successful take used existing local API-key authentication and the existing
device-local controller path (`signedIn && !token && authMode === "local"`).
Its seven appearance keys were reread from device storage. Server persistence,
cross-device synchronization, account switching and hosted appearance writes
remain unproven here. The discovery's proposed account-backed local readback
must not be treated as an available local contract.

The proof used the existing operator profile loader with a session-only,
unqualified capture profile advertising the mounted auth/chat/project routes.
It added no shipped support profile or route implementation. The cached image
`mica-appliance01-proof:runtime` supplied Python dependencies only; the running
application source came from the pinned read-only mount. Dependency image ID:

`sha256:64e1efe7b7972c8baaf66120122c1743aea0c4c873a01b6c73c18c88dca34ecb`.

This profile is not a qualified product installation. Actual captures retain
the real **Provider degraded** banner with inference unavailable by design.
The sidebar remains on its default General selection; the synthetic thread's
project association was verified through the API, not sidebar-navigation proof.
The proof does not attest inference, provider health, navigation coverage,
wallpaper, workspace tint, production bundles or every personalization option.

The source-module import is a usable development-runtime seam. A production
bundle has no guaranteed equivalent module URL. It must not be generalized
into a deployed command API. Later choreography may use ordinary UI actions
or a revision-bound external adapter after review.

Returning to A restored settings and geometry, not identical pixels: the two
A screenshot hashes differ. Live clocks, asynchronous state, fonts and rendering
variation still need the later capture contract. No cross-platform bit identity,
loop-seam quality or formal release qualification is claimed.

## Evidence and reconstruction packet

All generated state is outside tracked source under the original checkout's
ignored `.scratch/showcase-local-s1/`. The successful take is:

`session/proof-2026-12-22T17-40-04-001Z/`

It contains `0-A.png`, `1-B.png`, `2-C.png`, `3-D.png`, `4-A.png`,
`workspace-open.png`, `receipt.json` and
`raw-video/93127281943b528d13d105dc90584dce.webm`.
Earlier failed attempts remain marked failed and are excluded from success.

| Preserved input/artifact | SHA-256 |
| --- | --- |
| Fixture v1 | `af99cbaddb70bf97d34facb6ca76a008dab5b66276475146e7e94914713c54b1` |
| Executed proof driver | `8e482ba26c99f70ec59c0c9099675e10916c006bbf0e8a59b9cdd54e5b2131c2` |
| Successful receipt | `d7b59ca8ba245ceab08ccd2b42ad8f6c3bd0cad8b1c6995417d508076774aefa` |
| Raw video | `217c04564ef210584986ef78ccf5fe62e4e1dda99fac91338ee71dc2999a371c` |
| Reconstruction metadata | `76406ef6fd184e9a23ac2bc8afb1d93bb38f1b805d83af0fddf411b67f779087` |

`session/reconstruction/` preserves fixture/driver bytes, backend launcher,
fixed-target relay, operator profile, sanitized environment recipe and
`reconstruction.json`. It records source and lockfile hashes, exact image IDs,
dependency versions, migration head, mounts, resource limits, browser/video
metadata, fixture association, asset paths and all eight artifact digests.
`session/resources.json` records ownership; `session/retirement.json` records
cleanup. Historical one-session provisioning scripts remain in the ignored
parent directory as evidence, not a reusable lifecycle interface. A database
snapshot and generated credentials were deliberately not retained.

To repeat S1, first provision a fresh owned runtime from the pinned source with
the preserved dependency/image/profile recipe and newly generated credentials.
Allocate and check free loopback ports; this bounded driver currently expects
frontend 5179 and the manifest's backend port. Install the exact locked frontend
and Studio dependencies, hydrate authentic LFS inputs, then run from that source:

```sh
node apps/product-demos/scripts/s1-personalization-proof.mjs /absolute/owned/session
```

The driver requires matching source realpath/revision, owned backend/relay
labels, loopback backend binding, owned Vite process and local auth mode.
Do not reuse this session manifest to target another environment. IDs/timestamps
are observed state, not immutable fixture IDs. A turnkey reprovision command,
general lifecycle failure tests and portable image build are deferred to S2.

## Isolation and retirement

Owner nonce: `showcase-s1-a2143c85`; label: `codexify.showcase.session`.
PostgreSQL and Redis had separate disposable state on an internal Docker network.
The actual backend had a read-only source mount and session-only writable paths.
A session-owned fixed-target TCP relay exposed only `127.0.0.1:18895`; it
carried no account credentials or application commands. Vite bound only
`127.0.0.1:5179`. No personal browser profile, workspace database, .env file,
Air resource or Preview runtime was mounted or changed.

Retirement checked the frontend PID's recorded start time, command and process
group before signalling it. Each exact container, network and PostgreSQL volume
was checked against the owner label before removal. All five owned containers,
both networks and the owned database volume were removed; both ports closed.
Generated credential files were removed, retained text was checked for those
secrets, and unrelated container IDs remained present. Browser contexts had
already closed. Source worktree and ignored evidence remain for review.

## Validation, documentation and review gate

S0 package/type/composition checks and the real browser proof above passed.
`node --check apps/product-demos/scripts/s1-personalization-proof.mjs`,
`python3 scripts/validate_docs.py`, the 44 report-local link/fence/whitespace
checks and `git diff --check` also passed. The first documentation check found omitted sparse-checkout
targets under docs/Ops and docs/guardian; restoring those tracked documents
resolved it without source edits. No production-source tests were added or changed: the
integration proof directly exercises the modified tooling's purpose.

Changes are limited to this receipt, historical receipt/discovery continuation
links, a Studio-local Git attribute, the synthetic fixture and bounded browser
driver. No accepted ADR or production contract changed; ADR-046, ADR-064,
ADR-069 and the constitutional heuristic remain governing boundaries.

Recommended Axis KB follow-through: distinguish local appearance from
hosted-gated account presentation; retain the Vite module seam's development
scope; preserve real runtime status in evidence; keep runtime actions separate
from Remotion editorial operations. General runner/choreography/render work
and reviewed integration of reusable instructions onto main are deferred.
No push or main merge was performed. **Review S1 before authorizing S2–S5.**
