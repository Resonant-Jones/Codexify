# KM-04A · Wallpaper-driven environmental illumination

**For operator evaluation in the isolated lab. Release remains HOLD.**

The same material can be seen under the manual reference, a light derived from
the visible wallpaper, or a blend. No production consumer uses this code.

- **Base** · [KM-02C](../km-02c/README.md) at `6bbebaabf71949bc73f74c4ec49e483a9134f6ec`.
  The preserved lab branch and its remote head agreed. The six existing paths
  were present. The KM-03A Air worktree stays separate.
- **Candidate** · The commit introducing this receipt on
  `experiment/km-04a-environmental-illumination`. Obtain the immutable ID with
  `git log -1 --diff-filter=A --format=%H -- docs/experiments/km-04a/README.md`.
- **Scope** · In [the lab](../../../frontend/src/dev/kinetic-materials/), changes
  to `Lab.tsx`, `renderer.ts`, `wallpaper.ts`, `lab.css` and `README.md`, plus
  `illumination.ts` and `IlluminationControls.tsx`. The remaining paths are
  `frontend/src/tests/kinetic-materials.test.tsx`,
  `frontend/src/tests/kinetic-illumination.test.ts`, this receipt and
  [qualify.py](qualify.py). No new app dependency.
- **Contracts** · Aligned with [ADR-064](../../architecture/adr/064-orthogonal-ui-material-personalization.md),
  [appearance personalization](../../Codexify/PERSONALIZE_APPEARANCE.md) and
  the existing [glass treatment](../../../frontend/src/theme/glassTreatment.ts).
  Light, foreground theme, pigment and readability remain independent.
  Surface Temperature, Surface Depth, Paper Tone, preference storage and
  migration are untouched. The system accessibility overrides still win.
  [Release scope](../../architecture/00-current-state.md) is unchanged.

## Run and compare

From this branch in the prepared Cloud checkout, use Node 20 and the existing
workspace dependencies. See [setup and controls](../../../frontend/src/dev/kinetic-materials/README.md)
for Git LFS and fresh checkout instructions.

```sh
cd /workspace/Codexify
export PATH=/workspace/.codexify-dev/node/node_modules/.bin:$PATH
pnpm --dir frontend/src exec vite --config dev/kinetic-materials/vite.config.ts
```

Open [the operator workspace](http://127.0.0.1:4176/?operator=1) on the host.
For a private Cloud preview, forward loopback port 4176 and use `/?operator=1`
on the local URL assigned by Codex. No backend is needed. The URL selects an
initial fixture. It writes no preference.

1. Start in **Workspace** on Dusk. Switch between **Manual** and **Wallpaper**
   without moving the image. Watch the composer rim and the dock shadow.
2. Drop a still PNG, JPEG or WebP, or use **Import image**. Explore **Cover**,
   **Contain** and position. Try a bright window at one side. Change to
   **Compare** to see the unmodified reference alongside the experiment.
   The new pane proportions can change the estimated direction.
3. Try **Blended** at 0%, 50% and 100%. **Color mix** at zero leaves a
   white highlight. Try 100% to exaggerate a warm or cool cue. Adjust
   **Roll** and **Pitch** last, then use **Level**.
4. **Load recipe** restores the operator material only. **Reset** and the bare
   root URL return to Balanced, Dusk, Manual and the chat composer. A reload
   discards the import. The existing limits are 20 MiB, 8192 px per side and
   16,777,216 pixels in total.

### Operator Candidate 01

The launch configuration is **Custom**. All ten named presets including
**Crystal Clear** remain as they were. For this experiment the initial
color contribution is 35%, and Blended starts at 50%.

| Independent input | Value |
| --- | --- |
| Pigment and readability | Neutral / clear, tint opacity 8% with no pigment, backing 44% |
| Optical profile | Bend 7 px, shoulder 34 px, falloff 2.9, dispersion 1.3 px, radius 48 px |
| Manual lamp | 292° at 95% |
| Depth | Elevation 14 px, softness 21 px, shadow weighting 100% |
| Orientation | Roll 0°, pitch 0° |

An ephemeral light feeds the experimental pane. It never writes the manual
settings. Existing size scaling is `min(1, shortSide / 152)` for bend,
shoulder, dispersion and broad highlight depth. Circular radius is half the
short side. Other radii are capped there. The Codexify foreground mark owns
its solid near-black capsule and white lettering independently of all washes.
Hiding Content hides both. State rings, check marks and disabled indicators
retain their existing roles.

## What the estimate means

The pure [estimator](../../../frontend/src/dev/kinetic-materials/illumination.ts)
takes 4,096 opaque sRGB samples and the normalized crop. Its inputs exclude
material, theme, elapsed time and orientation. Its outputs are perceptual
cues. Confidence describes spatial support in this image, with no claim of
physical reconstruction or probability calibration.

1. **Crop** · Use the experimental scene's measured CSS box, including the
   narrower pane in Compare. The same `imageRect` used for refraction maps
   the decoded image to a detached 64 × 64 canvas. CSS percentage positions
   act on the remaining space, including negative space in Cover. The slate
   matte `#152032` fills empty and transparent pixels. Contain bars and
   partially occupied boundary cells do not vote on direction. The visible
   matte contributes to mean ambient and the 16 × 16 diagnostic map.
2. **Luminance** · Apply the inverse sRGB transfer per channel, then
   `Y = .2126 R + .7152 G + .0722 B`. Clip the brightest tail at the 99th
   percentile of image samples. With clipped luminance `v` and cap `c`,
   use `w = max(0, v − mean(v) − .0015) × v / c`, with zero weight for
   zero cap. Spatial support matters more than an isolated peak.
3. **Bearing** · Coordinates start at the visible center, x right and y
   down. Sum the weighted position vectors of the cell centers to get
   `(mx, my)`. A usable source points toward
   `atan2(my, mx × viewportWidth / viewportHeight)`, clockwise from right
   at 0°. Down is 90°, left 180°, up 270°. The arrow shows this raw bearing.
   The applied readout includes fallback and blend, before tilt.
4. **Confidence** · For `N = 4096` and mass `M = Σw`, energy is `M/N`,
   effective area is `M²/(N Σw²)`, agreement is `length(Σwp)/Σ(w length(p))`
   in normalized sample space. Empty fields score zero. Multiply cubic
   smoothsteps for these three quantities. Opposite lobes cancel, a central
   bright field has little agreement, and a speck has little effective area.
   Strength is `clamp01(sqrt(energy / .09) × agreement)`.
5. **Color** · Compute the weighted linear RGB, scaling outlier contributions
   down by the cap. Without directional mass use the image mean. Normalize
   the peak channel to one, convert back to sRGB and use white at black.
   Color mix interpolates from white. Only the two shoulder highlight
   profiles receive this color. The displacement, tint and readability
   functions receive no environmental color.

| Centralized threshold | Lower | Upper |
| --- | ---: | ---: |
| Energy | .001 | .018 |
| Effective area | .015 | .075 |
| Agreement | .22 | .73 |
| Confidence to environment weight | .18 | .72 |

At or below .18, or if pixels are unavailable, a white **studio** lamp at
292° and 76% with zero ambient rim takes over. The conventional upper-right
bearing keeps the shadow near the manual reference. The lower intensity
leaves room for stronger sources. No arrow is shown without a usable cue.
Above .18, smoothstep toward a lamp at the estimated angle, intensity
`52 + 48 × strength` percent and an ambient edge contribution of
`.08 × sqrt(ambient)`. At .72 and above the full estimate applies.
Blended combines the manual light and this resolved light, with exact
endpoints. All angle interpolation uses the shorter arc.

The order for a future equivalent implementation is visible crop, estimate,
studio weighting, operator blend, bounded transition, then orientation.
WebGL adds `(sin(roll), sin(pitch))` to the unit source vector and normalizes
once for all lenses. CSS offsets the cast shadow by the negative projected
direction times elevation. Blur and weight still come from the material.
Tilt's existing bend bias is independent of the estimate. CSS fallback
retains the opposing shadow at level orientation without chromatic highlights,
refraction or tilt. Reduced transparency suppresses glass entirely.

### Lifetime and privacy

One current reading is keyed by source identity and normalized image rectangle
plus aspect, rounded to four decimals. The app samples a decoded new source
immediately and coalesces crop changes for 70 ms. An unchanged crop incurs
no read, including the observer notification after a denied read. A different
crop or source can recover. Old timers, observers and image listeners are
removed on change. The existing import cancellation and URL ownership stay
in force. Analysis stays in the tab. There is no telemetry, persistence,
scheduler, pointer tracking, inference or sensor API.

A new reading interpolates from the displayed light for 220 ms with cubic
easing. A replacement interrupts the old path. Reduced motion applies the
target directly, including changes to that preference during a transition.
The clock and media listener are removed at completion. Mode switches and
slider edits are immediate. A single lab context, texture and program serve
the enabled surfaces. The separate production reference retains its own
contexts.

## Reproduce the checks

Use the repository root and a checkout with the canonical LFS fixtures.
The Cloud run used Debian 13 x86-64, Node 20.20.2, pnpm 10.18.2, Vitest 4.0.13,
Vite 7.3.1, Python 3.12.14, Playwright 1.62.0, Pillow 13.0.0 and system
Chromium 156.0.8078.79 headless. The existing prepared dependency trees
matched the pinned workspace manifests and lockfile. The 11,456-byte
Generative UI corpus was present with SHA-256
`29e5bc381aa3bb130f2f7b670b52d20e65dfc3e2c8844c73e171982e01b1d17c`.

```sh
export CI=1 VITEST_MAX_WORKERS=2
export NODE_PATH="$PWD/frontend/src/node_modules${NODE_PATH:+:$NODE_PATH}"
pnpm --dir frontend/src exec vitest run tests/kinetic-illumination.test.ts tests/kinetic-materials.test.tsx
pnpm --dir frontend/src exec vite build --config dev/kinetic-materials/vite.config.ts
python3 -Bu docs/experiments/km-02c/qualify.py
OUT="$(mktemp -d)"
python3 -Bu docs/experiments/km-04a/qualify.py --capture "$OUT"
pnpm test
pnpm build
git diff --check
```

The new harness serves the built target on ephemeral loopback. Run it
without a concurrent build or another browser test for timing. By default
it locates two existing sample photos through the local scikit-learn package
metadata (here 1.8.0). Alternatively pass `--photos /path/to/images` containing
the same two digest-checked files. No Python model runs. No assets are fetched.
Synthetic PNGs are made in memory and imported via the native file input.
The harness never scans for personal images. Omit `--capture` for a run with
no screenshot or JSON output. The directory must be outside the checkout.

Photo credits under [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/)
apply to the cropped, overlaid browser captures of
[china.jpg by danielbuechele](https://www.flickr.com/photos/danielbuechele/6061409035/sizes/z/in/photostream/)
and [flower.jpg from vultilion](https://www.flickr.com/photos/vultilion/6056698931/sizes/z/in/photostream/).
The two photos enter through the existing import path. Dusk, Dawn, Grid
and Interference are the four built-in scenes.

### Rendered evidence index

Use the file stems below with `.webp` in the capture directory. They are
lossless browser captures. The directory also includes `results.json` with
measurements. No screenshots or imported image files are tracked.

| Question | Compare |
| --- | --- |
| How does the operator lamp differ from the wallpaper? | `manual`, `blended`, `wallpaper` on the same upper-left field. Also `dusk-manual` and `dusk` |
| Where is the light? | `gradient-left` and `gradient-right`, then `before-replacement` and `after-replacement` |
| How much does color change the optical edge? | `warm` and `cool` at 100% color mix. `tilted` uses the cool field with roll +22°, pitch +26° |
| What happens with weak evidence? | `diffuse`, `white`, `opposing` and `competing` |
| What about busy scenes? | `dawn`, `china-manual` and `china`, `flower-manual` and `flower` |
| What changes with size or accessibility? | `narrow` shows the resized stage. `reduced-motion` records the endpoint. `reduced-transparency` shows six solid surfaces |
| What happens with WebGL disabled? | `css-fallback` in a second Chromium process with `--disable-webgl` |

The large ellipses and gradients are source fixtures. The lab draws no
artificial source onto an imported image. Motion and lifecycle assertions
come from instrumentation, since stills cannot establish them.

## Measurements

Chromium reported **WebGL 2 on ANGLE Vulkan SwiftShader (Subzero)**. This
was CPU software rendering in Cloud. There was no exposed hardware graphics
device. The new harness used 1440 × 900 at DPR 1, a 932.44 × 470 CSS px
scene and a 390 × 844 resize check. The operator entry was also checked on
the live Vite server at 1491 × 962. No physical handset or hardware GPU
measurement was possible.

### Direction and fallback

The browser imported 16 synthetic fields. Angular error uses the shortest
distance from the nominal screen-space bearing. Percentages in this table
are rounded as displayed. The raw algorithm tests also check repeated
identical arrays, exact zero confidence on uniform input, intermediate gray
in linear light, bounded output and gradients with competing tiny peaks.

| Input | Target | Measured | Error | Confidence |
| --- | ---: | ---: | ---: | ---: |
| Upper left | 225° | 224.764° | 0.236° | 100% |
| Upper right | 315° | 315.273° | 0.273° | 100% |
| Across zero, start | 342° | 341.772° | 0.228° | 100% |
| Across zero, end | 18° | 18.279° | 0.279° | 100% |
| Warm | 315° | 315.273° | 0.273° | 100% |
| Cool | 315° | 315.265° | 0.265° | 100% |
| Brighter toward right | 0° | 0° | 0° | 100% |
| Brighter toward left | 180° | 180° | 0° | 100% |
| Solid white, black, saturated pink | None | Studio | — | 0% each |
| Centered diffuse, two equal opposing sources | None | Studio | — | 0% each |
| Isolated speck, dim field, four competing regions | None | Studio | — | 0% each |

The largest error was **0.2794°** against a 15° limit. A solid pink image
reported `#FF0099` as its color, yet the actual fallback lamp was white.
Reimporting the same field gave the same estimate. The estimator is
deterministic for identical RGBA and frame inputs. Timing varies, and
different decoders, color management or resamplers can change the samples.

### Integration checks

- One three-panel panorama gave no cue at center, **224.72°** at the
  left crop and **315.32°** at the right. A burst of 100 horizontal inputs
  caused one analysis. The unused vertical axis caused none. Sliding a
  bright panel in Contain gave 89.63° below and 270.35° above. An off-center
  white source with slate bars retained zero confidence. The smaller pair
  of bright patches at one-third scale had insufficient support and fell
  back. The actual Compare and narrow crop readings were 233.95° and
  233.58°, both within 15° of the projected positions. Restoring Lab and
  desktop dimensions restored the prior estimate.
- All five specimens and four separate category switches shared the light
  without resampling or uploading again at fixed crop. For every enabled
  Workspace pass, the harness checked direction, intensity, tilt, ambient
  and highlight uniforms plus the per-size optical inputs. Shadow offset
  matched the opposing vector to within .001 CSS px. Roll +22° and pitch
  +26° projected the cool source from 315.26° to **346.25°**, without
  changing the raw estimate or control rectangles.
- The 0% and 100% Blended stage screenshots matched Manual and Wallpaper
  pixel for pixel. A 50% mix followed the short arc. Warm and cool
  highlights at full color measured `#FFA344` and `#44AEFF`. At 0% the
  shader received white with unchanged direction and shadow. The six
  interior crops, inset 32% of lens height, were pixel-identical across
  the color change. The illuminated edges changed.
- The badge sampled RGB (16, 16, 19) and white ink on Light with zero
  backing, Dark with 100% and Dark with 44%. Keyboard focus, a separate
  selection mark, the draft and stationary hit targets were checked.
- Invalid input preserved the scene. A deliberately delayed decode lost
  to the newer import. A denied pixel read settled at studio with one
  attempt. The next image recovered. Forced WebGL loss showed CSS fallback,
  then restored the light with one new upload and no new analysis.
  Emulated reduced transparency removed the WebGL canvas, made all six
  surfaces solid and restored them on exit. The separate WebGL-disabled
  process showed direction-dependent CSS shadows, no draws and no uploads.
- Reduced motion gave only the previous and final angles, 341.77° and
  18.28°. An interrupted transition followed the newer image, including a
  live switch to reduced motion. Normal changes crossed 0° on the short
  arc with no reversal.

### Performance and custody

| Built lab on SwiftShader | Samples | Median | p95 | Max |
| --- | ---: | ---: | ---: | ---: |
| 64 × 64 sampling and estimation | 40 | 2.0 ms | 2.3 ms | 3.5 ms |
| Six surface draws through synchronous readback | 112 | 7.6 ms | 10.5 ms | 15.5 ms |
| Interval between transition passes | 104 | 16.8 ms | 19.8 ms | 23.0 ms |
| Replacement draw to final lighting draw | 8 | 244.8 ms | 249.1 ms | 249.1 ms |

Analysis uses `performance.now()` around canvas allocation, compositing,
readback and the pure estimator, excluding decode, layout, debounce and UI
paint. Four warmups preceded 40 alternating 932 × 470 synthetic replacements.
The transition probe discarded two warmups and timed eight changes. It
measured the first WebGL draw through a one-pixel readback after draw six,
excluding the initial upload pass from draw-cost statistics. Each change
then had 14 six-surface passes. The longer elapsed span includes replacement,
scheduling and the final frame after the 220 ms interpolation. Percentiles
use nearest rank. The readback forces synchronization and adds overhead.
These timings do not measure hardware GPU time, full compositor latency or
performance on maximum-size personal photos. An earlier run reached a
47.9 ms single-pass maximum, so smooth frame delivery is not guaranteed.

The 40 replacements caused exactly 40 reads, 40 uploads, 40 textures
created and deleted, 40 URLs issued and revoked and no program churn.
There were 480 draws in that reduced-motion sample, one six-lens upload
pass and one six-lens lighting update per change. After settling, **zero
draws, reads or uploads in five seconds**. After removal and switching
to Original the instrumented run balanced all 90 object URLs, 93 textures
and three programs. These counts describe API calls. Driver memory was not profiled.

Observed requests were nine static local GETs in WebGL and three in the
disabled process. No other HTTP destinations, WebSocket activity, beacons,
downloads, Web Storage writes or IndexedDB opens were recorded in the built
lab. No personal pixels or filenames were used in evidence. Vite's own
local development connection is outside this static-build measurement.
In a separate test on the running Vite route an in-memory WebP drop gave
a left-facing source (180°) and a 14 px rightward shadow. Switching Manual
and Wallpaper with the keyboard preserved the draft. During that interaction
no HTTP request or outbound socket frame was observed. Removal and Reset
returned to Balanced.

## Perceptual review

The numbers below are measured at the desktop crop. The remarks are visual
observations from the rendered lab, pending the operator's judgment.

| Scene | Raw cue, confidence | Observation |
| --- | --- | --- |
| Dusk | 329.86°, 65% | The upper-right edge and lower-left shadow make sense with the bright disk. The reflected strip in the lake weakens the cue. |
| Dawn | 250.00°, 56% | A failure if the sun is the expected source. The pale sky to the left outweighs the small upper-right disk, so the light moves toward the sky. |
| Grid | No bearing, 0% | The regular pattern leaves the studio lamp stable. |
| Interference | 184.51°, 75% | Bright strands can suggest a light even when the artwork has no physical lamp. Confidence is not semantic recognition. |
| china.jpg | 321.25°, 100% | The open sky is a plausible broad source. The shadow helps separate the dock, while white tab labels can be hard to see across the sky. |
| flower.jpg | No bearing, 0% | The roughly centered petals suggest warm color, but no clear side. The studio fallback loses that warmth by design. |

The mirrored gradients make the opposite shadow easiest to compare. The
warm and cool difference is clearest on a dark rim at 100% color mix.
A white or saturated edge may obscure it. A single vector cannot represent
two lights, local blockers or reflected light from overlapping windows.
This experiment does not perform automatic contrast correction.

### Corrections during qualification

- An early layout change moved the preview into a sticky desktop layer
  and changed frozen pixels. Only the controls panel now scrolls separately
  on desktop. The identity capsule travels with foreground ink. In CSS
  fallback it keeps its inner edge without an outer badge glow that changed
  the dock filter boundary. The dock's cast shadow is unchanged in Manual.
  The frozen comparisons and the zero-backing checks were rerun unchanged.
- A preliminary 98th-percentile clip suppressed the Dusk cue. The 99th
  percentile retained it while the area and energy checks still rejected
  the speck, weak and symmetric fields. The 15° acceptance limit stayed fixed.
- The first denied-read probe found a redundant observer retry. Recording
  the failed crop as settled fixed it. The harness now verifies a single
  attempt and recovery on replacement.

## Repository checks

| Validation | Result |
| --- | --- |
| Scoped Vitest | 55 passed across two files, including 18 pure estimator and composition tests |
| Scoped static checks | ESLint passed with ignores disabled on all seven TS/TSX changes. TypeScript reported zero diagnostics for the lab and tests (17 entry files, no emit) |
| Isolated Vite build | Passed. Three output file hashes were checked again after both browser procedures |
| Unchanged KM-02C browser checks | Passed on the base and candidate. All 36 historical RGB hashes matched. WebGL at DPR 2 and CSS fallback at DPR 1 each covered 60 cases and 156 panes. The alignment checks sampled 1,152 lab and 240 reference pixels with peak channel difference 3. Keyboard checks covered Lab and Compare at 1366 × 768, 390 × 844, 320 × 680 and 960 × 660 |
| Environmental browser checks | Passed on software WebGL 2 and the separate disabled process |
| `pnpm test` | 2,853 frontend and 84 extension tests passed. The pre-existing duplicate alias `test/thread_documents_rehydration.test.tsx` was skipped. Its canonical spec and all 77 Generative UI tests passed |
| `pnpm build` | Passed at both revisions. The existing Browserslist, mixed `runtimeAuth.ts` imports and large chunk warnings were the same |
| `git diff --check` | Passed, also checked the staged diff including new paths |

### Production comparison

At the pinned base before editing and again on the candidate, the
same checkout path, installed tools, environment and root `pnpm build`
were used. Capture a separate manifest after each build from the root. Set `OUT` to the same external directory for both.

```sh
find frontend/src/dist -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > "$OUT/base.manifest"
# After building the candidate in the same location
find frontend/src/dist -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > "$OUT/candidate.manifest"
cmp "$OUT/base.manifest" "$OUT/candidate.manifest"
sha256sum "$OUT/base.manifest" "$OUT/candidate.manifest"
```

Both sorted manifests contained 32 files and matched byte for byte,
including the service worker. Their SHA-256 was
`2870b6f294d8749d85ff98fe36313c9c641be3a08986ff7a32bd92a32954f1cc`.
The isolated lab writes to a different ignored `dist` directory. Application
source, package scripts and production defaults did not change.

**Limit of this proof** · Browser emulation and software rendering do not
qualify physical devices, assistive technologies, other browser engines,
native sensors or production rollout. Air adoption, Scout equivalence and
operator acceptance remain open. No merge or deployment. **Release HOLD.**
