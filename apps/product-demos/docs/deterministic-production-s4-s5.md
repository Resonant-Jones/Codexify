# Deterministic production S4/S5 evidence

Date: 2026-12-23 UTC. Starting commit:
`9e193ecc43679b1b9367855da039cbd1b56a7e8b`.
Branch: `campaign/deterministic-showcase-axis-s1`.
Mode: EXECUTE -> PROOF. No main merge, publication or deployment authorized.

## S4 capture-only composition

Passed. `CodexifyPersonalizationLoop` is a manifest-driven composition supporting
full-frame settled PNG captures and continuous silent recordings. Its metadata
is derived from a validated file manifest; the reference's 24 seconds is not a
permanent composition limit. All nine previous registrations remain available.

The [operator runbook](production-operator.md) and
[reference recipe](../productions/personalization-loop.json) describe operation.
The reference has four 180-frame slots, each ending in a 20-frame full-frame
linear dissolve, including D -> A. Total: 720 frames, 1920 x 1080, 30 fps.
Holds are 160 frames (5.33 seconds). No source rescale, crop, mask, banner overlay,
UI illustration or generative reconstruction is used.

Source media came only from the accepted passed S3 receipts. Preparation and
render admission verify contained files, source/receipt hashes, actual geometry,
silent media streams, frame trims and retrievability. Browser metadata resolution
also fetches, hashes and decodes required assets. Missing/invalid input fails;
selecting the new composition without a packet produces an explicit error.
Other compositions can still be inventoried without production assets.

Observed outputs under ignored `.scratch/showcase-s4/`:

| Output | Observed result |
| --- | --- |
| `reference/reference-final.mp4` | H264, 720 decoded frames, 24.000 seconds, 1920 x 1080, 30 fps; SHA-256 `66c8e6e5e5f6f6745445929d225b8a4673c0a9d5b021d8147f5f99c30e5b7428`. |
| `continuous/continuous.mp4` | H264, 240 decoded frames, 8.000 seconds; real Workspace pane visible in decoded footage. |
| `reference/selected-second.mp4` | Selected inclusive range 0–29 rendered successfully. |
| `reference/two-cycles.mp4` | Stream-copy repetition: 1440 decoded frames, 48 seconds, for boundary review. |

The reference's decoded frame 719 returns to the same source A as frame 0.
Decoded RGB mean absolute difference is 0.399/255, compared with 0.012/255
between a stable A hold and frame 0. This is small lossy compression variation,
not pixel identity. Source selection is exact at the seam. Decoded holds and
boundary frames were visually inspected: application layout/content remain
recognizable and provider state remains visible. Full-frame dissolves briefly
blend text/colors; legibility is strongest in the long stable holds. No special
provider-status editorial treatment was added.

Offline renders used pinned Remotion 4.0.550 and its bundled Chrome Headless
Shell 158 cache. Executable SHA-256:
`b4fb48ee33315590e84eb03c454c41ed6843d86a370d0defbfdec8b5109abdba`.
Node HTTP/fetch and Chromium request interception denied non-loopback traffic;
passed receipts show no external requests. An initial attempt looked for its
cache from the repo root and was blocked from downloading; package-relative
cache lookup fixed that environment issue without changing browsers/dependencies.

Studio preview loaded the actual capture with 24-second metadata using the
loopback packet launcher. A headless fresh browser inspected it; no user browser
was opened. The owned server was retired. Remotion rewrites its process title;
the first retirement check stopped, then original PID/start/PGID, package cwd
and the sole loopback listener established identity. The launcher now records
a packet-specific title and ownership receipt for future inspection.

Validation from repo root:

- `node --test apps/product-demos/scripts/test-capture-edit.mjs`: 9 checks passed,
  including 720-frame coverage, seam source selection, video preroll, invalid
  geometry/provenance/paths, missing sources and unsupported editorial fields.
- `npm --prefix apps/product-demos run typecheck`: passed.
- `npm --prefix apps/product-demos run compositions`: passed, 10 registrations.
- Preparation/validation, offline full/continuous/selected renders, ffprobe and
  decoded-frame inspection: passed.
- Real missing-asset test refused rendering before creating any output.
- Existing lifecycle/scene tests and scoped source/docs checks run at commit.

No dependency or lockfile version changed. Continuous footage is resampled from
native recorder timing to output fps; no exact mapping to app-action timestamps
is invented. Remotion dissolves are editorial, separate from real recorded UI
changes. Hosted account presentation, inference and production bundles remain
unqualified; Provider degraded is preserved.

## S5 complete rehearsal and reconstruction

Passed after S4 validation, using immutable source
`72a1a567daba817bfe3ee115060f960716dc37e4`.

Fresh session `showcase-72c654260ca85b27` used loopback ports 54155 / 54156.
The actual frontend/Guardian launched from a detached clean worktree after
authentic LFS hydration, offline frozen frontend preparation and offline
`npm ci` (242 original Studio packages). Its default bundled browser cache
was restored from the authentic package cache and matched the executable hash
above; no browser path override or substitute dependencies were used.

Declarative take `take-2026-12-23T14-00-16-397Z-d47427` passed 13 actions,
five A/B/C/D/A updates and six checkpoints with zero reloads. Maximum dispatch
lateness was 3.207 ms. The real provider banner was visible at every checkpoint.
Synthetic project/thread initialization and project association readback passed.
All content was the versioned fixture; no inference was dispatched.

The pinned production worktree prepared and rendered:

| Output | Observed result |
| --- | --- |
| Final reference loop | 720 decoded frames, 24.000 seconds, 1920 x 1080, 30 fps, silent H264; 840,085 bytes. |
| Mixed-input validation | 270 frames / 9 seconds combining original recording trims and a settled checkpoint with editorial dissolves. |
| Fresh Studio preview | Correct capture and 24-second metadata loaded in a fresh headless browser; the packet-specific title/ownership record was verified before stopping the loopback server. |

Final loop SHA-256:

```text
75f36909c72a6f756221586cdcebca320ceea3dee24802dcb3f1b6f3fd3e8363
```

The final decoded frame 719 / frame 0 seam has RGB mean absolute difference
0.411/255 from lossy encoding. Both select the same original A checkpoint.
Source/output geometry is 1:1. Stable holds, transition frames and the decoded
boundary were inspected, without cropping or status treatment. The 20-frame
dissolves remain visibly editorial, distinct from recorded product behavior.

The application, five containers, two networks, database volume, native Vite,
browser profiles, credentials and original production worktree were then retired.
A second detached worktree, `showcase-dd7143bd63836d0e`, used the same immutable
source solely for reconstruction. It never launched a database or application.

Reconstruction verified the retained source bundle and used its pinned revision
from the existing repository. It restored the original 61,976,411-byte installed
Studio dependency archive, lockfile and 4,596-entry browser-cache inventory.
No registry access or dependency fabrication was used.
Authentic root LFS hydration again exposed the known vendored manifest mode
change (755 -> 644, zero content delta); the existing narrow correction restored
it and Git confirmed clean pinned content. This also narrows the earlier causal
description: LFS preparation alone can trigger the mode issue, not just pnpm.

The original source directory and application runtime were absent before the
second worktree rendered the retained packet. The reconstructed MP4 has the
same SHA-256 as the master, and **all 720 decoded frame checksums match**.
This is demonstrated replay on the recorded macOS arm64/toolchain with retained
assets, not a promise of byte-identical recapture or cross-platform rendering.
The render-only worktree was retired after comparison.

The retained reconstruction packet includes:

- Passed capture receipt, original PNG/WebM assets and scene/fixture/driver bytes.
- Editorial recipe, capture manifest, relative source references and hashes.
- Locked Studio package metadata, authentic installed dependency archive and
  bundled-browser cache with file fingerprints.
- Verified Git bundle containing campaign source through the S4 code revision,
  with prerequisites `757d7a4d0e39662cc78f13565e2f50b5b1d03ddb` and
  `eacd417c6cd7ddde5edac868e7eca9f1d4f2e6af` in this existing repository;
  no additional repository was created. The integration receipt records the
  complete prerequisite list verified against current main.
- Operator instructions, render receipts, reconstruction comparison and safe
  retirement evidence. No credential files, database snapshot or personal
  browser/workspace state are retained.

Final exports live outside session folders under ignored
`.scratch/showcase-productions/personalization-reference-2026-12-23/`.
`reference-loop.mp4` is the reference master; `reconstruction/` is the
retrievable packet, and `reconstruction-packet.tar.gz` is its archive.
Export integrity and final campaign revision are recorded in
`export-index.json`. Transient Webpack bundles were discarded.

Observed tooling corrections are retained honestly: abbreviated source SHAs
were rejected before provisioning; Git bundle creation needed the named HEAD
reference; and reconstruction stopped on the known mode-only hydration delta
before the checked correction. These were production-tooling/environment
observations, not defects in hosted admission or production appearance authority.

## Proposed mainline integration scope

This is a proposal for final review, not merge authorization.

1. Integrate the source-preserved standalone `apps/product-demos/` package,
   including the original newer Studio work, existing nine compositions,
   capture-only composition, locked package inputs, fixture, operator templates,
   scene/production contracts, lifecycle/capture/render scripts, tests and docs.
2. Include the campaign discovery inspection under
   `docs/architecture/inspections/deterministic-showcase-discovery-and-campaign.md`
   and its evidence follow-through. Keep generated media, caches, captures,
   credentials, worktrees and session packets excluded from Git.
3. Rebase/port this scoped surface onto freshly verified main for review;
   do not merge the entire historical campaign base wholesale. The local main
   ref was `757d7a4d0e39` and local origin/main snapshot `41497f3bd131`; neither
   contains Studio. No fetch established today's remote tip. The inspected
   appearance-controller and hosted-auth files match that origin/main snapshot,
   but integration still needs the focused checks on the selected main revision.
4. Preserve the original `0bdfc1925f` checkout and its config delta during
   reconciliation. Review license applicability and legacy presentation claims
   before any later publication; this campaign makes neither determination.

No frontend/Guardian runtime edits, new command authority, root product
dependency changes, hosted renderer, editor, production profile qualification,
main merge, push, publication or deployment are proposed in this integration.
All reusable instructions survive independently of disposable sessions.

Final validation is surface-specific: manifest/scene/lifecycle tests, typecheck,
composition discovery, real capture, offline renders, decoded inspection,
reconstruction and retirement. It is not formal release qualification.
Recommended Axis KB additions are the packet replay procedure, platform/cache
pins, local LFS mode-only correction and distinction between application timing
and editorial frames. **Stop for final campaign review.**



ADR impact: no accepted production contract changes. The existing ADR-046,
ADR-064, ADR-069 and constitutional-heuristic boundaries remain in force.
