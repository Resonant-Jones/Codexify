# Declarative genuine-application capture (S3)

Use [production sessions](production-sessions.md) to prepare and start an owned
local runtime, then run from the repository root:

```sh
python3 apps/product-demos/scripts/production-session.py capture /absolute/session --scene apps/product-demos/scenes/personalization-and-workspace.json
python3 apps/product-demos/scripts/production-session.py capture /absolute/session --scene apps/product-demos/scenes/workspace-continuous.json
```

The capture command holds the lifecycle lock, verifies source revision,
read-only mounts, resource ownership, loopback ingress, local-auth configuration
and the owned Vite process, then runs the Studio browser adapter. Each take uses
a new Chromium profile under session runtime state and synthetic API-seeded
content. It cannot reuse a personal profile. Current execution resolves the
frontend's locked Playwright 1.56.1 dependency; no new product dependency is added.

The [scene validator](../scripts/production-scene.mjs) accepts only bounded JSON
data. It rejects unknown fields/actions, arbitrary scripts/URLs, unsupported
appearance fields, invalid IDs/ranges/timing, absent preset/checkpoint references
and file/symlink escapes. Scenes and fixtures must be ordinary JSON files inside
Studio's authored directories. This is a narrow external adapter for the proven
development-runtime seam, not a general automation SDK or production API.

## Authored inputs

[Personalization and Workspace](../scenes/personalization-and-workspace.json)
records the four supported presets A/B/C/D/A and real Workspace open/close
interactions, retaining continuous footage plus individual checkpoints.
[Workspace continuous](../scenes/workspace-continuous.json) reuses the same
fixture and adapter with a shorter pane-only sequence and no still-image recipe.

A scene contains:

- `version`, stable `id` and a versioned synthetic `fixture` reference.
- `capture`: explicit mode, viewport, DPR, locale, timezone, motion preference
  and color scheme. Modes are `both`, `continuous` and `checkpoints`.
- `timing.maxLatenessMs` and ordered `actions` with stable IDs and integral
  `atMs`, relative to scene zero after application readiness.
- `editorial.fps` and `shots` with checkpoint IDs, integral `durationFrames`
  and optional `dissolveToNextFrames`. These are unapplied editorial data.

Only three action kinds exist:

| Action | Execution and confirmation |
| --- | --- |
| `appearance` | Resolve a fixture preset and call the existing epoch-scoped appearance controller through Vite's source module. Confirm exact controller settings after a device-storage reread, then DOM accent, depth, warmth and glass. |
| `workspace` | Click the actual Workspace button when needed; observe the real pane visible or absent. Never replace the pane with generated markup. |
| `checkpoint` | Observe actual state and optionally record the current browser image. Stable checkpoint IDs become asset references. |

Appearance and Workspace actions require bounded `settleTimeoutMs` and
`postSettleHoldMs`. Post-settle holds are authored capture waits, not proof of
intrinsic animation duration or complete visual quiescence. The adapter waits
for actual font readiness, records effective font faces and fails on font errors.
It dismisses an optional introduction using its rendered Skip for now button.

## Three separate timing domains

1. **Requested application timing:** `atMs` describes the earliest intended
   dispatch relative to a monotonic scene clock. Actions execute serially. They
   are never reordered or concurrently applied to recover missed time.
2. **Observed application timing:** each event records requested, dispatched,
   completion-observed, capture-ready and completed milliseconds as appropriate.
   The receipt names the completion condition. Dispatch lateness beyond the
   authored budget fails the take and preserves its diagnostic capture.
3. **Editorial frames:** shot durations, dissolve lengths and output fps do not
   dispatch application actions. No editorial cut, dissolve, crop, mask or
   rendered loop is applied by this stage.

Continuous footage includes real navigation/setup and application transitions.
The receipt records recording setup and scene-zero observations; it does not
claim an exact video-frame-to-action-time mapping. Inspect native media timing
with ffprobe before later composition. The recorder's native fps can differ
from editorial output fps. Frame-exact composition belongs to S4.

All settings/actions are confirmed in one document and controller epoch.
Unexpected navigation, authority change, frontend exception, failed setting,
missing pane or missed time budget fails the take. Measured dock/content
geometry is checked within one CSS pixel across appearance observations with
the same pane state. Pane opening may legitimately alter layout. Live clocks
and asynchronous status remain real; no bit-identical loop claim is made.

## Observed outputs and retirement

Each `artifacts/take-*/` holds a receipt, actual PNGs when requested and unedited
WebM when requested. `packet/take-*/` preserves exact scene, fixture, driver and
contract bytes; the session packet also preserves their original directory
layout. Receipts record source revision, hashes, browser/capture conditions,
fixture IDs/readback, action observations, asset digests and separate editorial
instructions with `editorialApplied: false`.

The real Provider degraded banner is observed in checkpoint receipts and stays
in captures. There is no banner-hiding, provider simulation, DOM cloning or
generative UI path. A false banner-visibility observation is not a claim of
provider health. Inference and hosted account presentation remain unqualified.

A failed take never becomes a successful artifact merely because media exists.
Its receipt retains failed/interrupted status. No trace or HTTP-header dump is
saved. Generated request credentials are redacted from diagnostics. Retention
policies remain explicit; profile directories and capture temp state are removed
at retirement.

Capture process ownership is recorded separately from Vite. The lifecycle lock
prevents ordinary capture/retirement races. After an interrupted parent, an
active capture is signalled only after PID/start/command ownership checks; its
browser closes before runtime resources are retired. An incomplete launch
record or identity mismatch stops retirement for inspection.

```sh
node --test apps/product-demos/scripts/test-production-scene.mjs
python3 -m unittest discover -s apps/product-demos/scripts -p test_production_session.py -v
```

See the [S2/S3 receipt](deterministic-production-s2-s3.md) for observed evidence.
Stop after S3 for review. Remotion composition, loop seam inspection, S5
reconstruction rehearsal, main integration and publication remain unauthorized.
