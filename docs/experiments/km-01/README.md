# KM-01 · Kinetic Materials Lab

**LABORATORY READY FOR OPERATOR EVALUATION** · 26 December 2026 · **Release HOLD**

[Campaign P-RES-10](https://linear.app/resonant-constructs/project/codexify-kinetic-materials-lab-8c64f6999bb0) · [Experimental branch](https://github.com/Resonant-Jones/Codexify/tree/experiment/km-01-kinetic-materials) · [Operator review](https://linear.app/resonant-constructs/issue/RES-272)

The seven experiments below are available at [49802f376](https://github.com/Resonant-Jones/Codexify/commit/49802f376024ccfb7dfe773df2caf345fbc164f4). The lab renders local samples and keeps the controls and draft in memory. The operator has yet to assess depth, clarity and reading comfort. No adoption or production decision has been made.

![Tilt study in the working lab with a dark sample over Dawn](captures/D-tilt.jpg)

## Start and compare

From the root of `experiment/km-01-kinetic-materials` with Node 20, pnpm and the frontend dependencies available, run

```sh
pnpm --dir frontend/src exec vite --config dev/kinetic-materials/vite.config.ts
```

Open [the local lab](http://127.0.0.1:4176/) on the same computer. It binds to loopback and needs no backend. See the [lab guide](../../../frontend/src/dev/kinetic-materials/README.md) for fresh checkout preparation, all 13 ranges, units and fallback behavior. **Reset** returns to Balanced, Dusk, Dark, Composing and Automatic. **Level** zeros Roll and Pitch while preserving the draft. Press Tab to reach a slider, then use arrows, Home or End.

In **Compare**, the original is first, on the left or above. It mounts the unchanged [landing material](../../../frontend/src/features/chat/components/LandingComposerGlass.tsx) in a centered viewport so its window-relative sampling remains aligned. Both panes use the same local wallpaper, text and readability backing. This tests the original material in the fixture. It does not reproduce the entire signed-in composer. Turn **Text** off to expose raw optics.

## Seven checks for the operator

Each row starts from **Reset**. The linked JPEGs are direct Cloud browser captures. C shows the optical model at [122310b70](https://github.com/Resonant-Jones/Codexify/commit/122310b7063c85814aebe6e8a4f4a05d202a484e), D and E show the final implementation at [49802f376](https://github.com/Resonant-Jones/Codexify/commit/49802f376024ccfb7dfe773df2caf345fbc164f4). Pixel measurements used lossless captures or framebuffer values before JPEG encoding.

| Dimension | Reproduce | Evidence and question for review |
| --- | --- | --- |
| 1 · Nonlinear falloff | Grid, Text off, Bend only. Set Falloff to 1× and then 4×. Try Shoulder from 8 through 64 px. | [Broad](captures/C-falloff-1.jpg) · [Tight](captures/C-falloff-4.jpg). Follow one grid line inward. Does it straighten smoothly? |
| 2 · Clear center and convex shoulders | Compare, Grid, Text off, Bend only. Try Dispersion only, then add 4 px dispersion to Bend only. | [Original and bend](captures/C-comparison.jpg) · [Split alone](captures/C-grid-split.jpg) · [Fine detail](captures/C-detail.jpg) · [Wide shoulder at narrow width](captures/C-narrow-corners.jpg). Check corners and the undisturbed face separately. |
| 3 · Directional illumination | Dusk, Text off, Light only. Rotate Light angle from 310° to 130°. Change shoulder and falloff independently. | [310°](captures/C-light-310.jpg) · [130°](captures/C-light-130.jpg). Does the highlight change sides without a continuous bright band? |
| 4 · Elevation and softness | Dawn, Text off, Smoke 15%. Start at Elevation 0 and Shadow 0%. Set Elevation 20 px, Softness 32 px and Shadow 62%. Try Softness 4 px. | [No shadow](captures/D-flat-shadow.jpg) · [Raised](captures/D-raised.jpg). Judge depth and the shadow boundary. |
| 5 · Density and polarity | Dawn, Text off. Compare Smoke 0% and 79% under both Light and Dark. Restore Text and repeat. | [Clear](captures/D-smoke-0.jpg) · [Dense](captures/D-smoke-79.jpg). Distinguish the graphite filter from the backing under the text. |
| 6 · Simulated orientation | Dawn, Tilt study. Level, return to the preset, then set Roll −30° and Pitch +30°. Try a draft. | [Level](captures/D-level.jpg) · [Preset](captures/D-tilt.jpg) · [Opposite roll](captures/D-opposite.jpg). Watch the bend, highlight and cast shadow while text and targets stay still. |
| 7 · Reading | Compare, Clear lens, both themes. Try Idle, Focus and Composing. Use + for the fine-stroke sample. Tab to the draft to type. | [Dawn idle](captures/E-dawn-idle.jpg) · [Dusk focus](captures/E-dusk-focus.jpg) · [Dense pattern](captures/E-detail-composing.jpg) · [Narrow tilt](captures/E-narrow.jpg). Compare the placeholder, similar glyphs and small caption. |

## Frozen settings

The [parameter definitions](../../../frontend/src/dev/kinetic-materials/material.ts) and [shader](../../../frontend/src/dev/kinetic-materials/renderer.ts) are on this branch. Distances use CSS px. The light angle increases clockwise from the right. The five values in the depth column are elevation, softness, shadow opacity, smoke and radius, in that order.

| Preset | Bend / shoulder / falloff / dispersion | Light angle / intensity | Depth and density / radius | Roll / pitch |
| --- | --- | --- | --- | --- |
| Balanced | 14 / 38 / 1.8× / 0.8 | 310° / 76% | 12 / 32 / 42% / 32% / 24 | 0° / 0° |
| Clear lens | 20 / 48 / 1.8× / 0 | 310° / 76% | 12 / 32 / 42% / 0% / 24 | 0° / 0° |
| Prismatic | 10 / 38 / 1.8× / 4 | 30° / 60% | 12 / 32 / 42% / 32% / 24 | 0° / 0° |
| Smoked | 9 / 38 / 1.8× / 0.8 | 310° / 76% | 18 / 44 / 42% / 79% / 24 | 0° / 0° |
| Tilt study | 16 / 38 / 1.8× / 0.8 | 270° / 95% | 12 / 32 / 42% / 15% / 24 | 24° / 16° |
| Flat control | 0 / 38 / 1.8× / 0 | 310° / 0% | 0 / 32 / 0% / 0% / 24 | 0° / 0° |

**Bend only**, **Dispersion only** and **Light only** start at Flat control and change one value to 18 px bend, 4 px dispersion or 100% intensity respectively. For the narrow C capture use Bend 28 px, Shoulder 64 px, Falloff 1× and Radius 48 px. For the C detail comparison use Interference, Clear lens and Text off.

## Measured in the selected Cloud environment

Debian 13, headless Chromium 156.0.8078.79, WebGL 2 through ANGLE Vulkan SwiftShader software rendering. The isolated Vite build ran on loopback. Playwright drove native controls, watched for errors and checked that HTTP requests stayed on the fixture origin. The calibration readbacks also loaded the isolated development entry. Sizes and device pixel ratios below are emulated.

### Optical and interaction results

With Text off and Grid selected, reset the scroll origin before every PNG sample. Flat control matched the wallpaper with the canvas hidden. Compare Bend only, Dispersion only, both, 1× falloff and 4× falloff with Flat control. For the rounded interior, move 2 CSS px inside the 38 px contour to allow for fractional screenshot crops. **Every tested interior pixel matched in all five comparisons** in the final build. Adding 4 px dispersion to Bend only changed zero green pixels. In Compare, changing the lab settings changed zero reference pixels.

| Viewport / DPR | Lab drawing buffer | Interior pixels per comparison | Stage pixels changed by Tilt study vs Level | Result |
| --- | --- | ---: | ---: | --- |
| 1366 × 768 / 1 | 690 × 152 | 43,864 | 76,070 | PASS |
| 1024 × 768 / 1.25 | 604 × 190 | 45,356 | 103,083 | PASS |
| 390 × 844 / 2 | 660 × 304 | 71,500 | 162,693 | PASS |
| 320 × 680 / 3 | 520 × 304 | 115,516 | 308,824 | PASS |

The backing resolution caps at 2×. The mobile samples in the earlier C run used slightly different crop heights. This table uses the rerun after the D caption correction.

| Probe | Observed result |
| --- | --- |
| PASS · Falloff | Use a 320 × 152 canvas at 1× centered over a 448 × 256 ramp with RGB equal to row number. At the top midpoint with Bend 18 px, Shoulder 38 px and Falloff 1.8×, approximate sample offsets were 18, 14, 5 and 0 px at inward depths 0.5, 9.5, 19.5 and 38.5 px. Maximum residual over six width and exponent pairs was 0.979 of one 8-bit step relative to the expected curve including the final 0.75 px fade. |
| PASS · Channel independence | Signed RGB shifts on the first row were (−18, −18, −18) for bend, (−4, 0, +4) for dispersion and (−22, −18, −14) together. |
| PASS · Corners and center | At shoulder 64 and radii 12, 24, 32, 45 and 48, every RGBA component in the analytic inner contour was zero with no crop allowance. This leaves the wallpaper exposed. Across a two-pixel diagonal step the largest change was 2 px per axis. All four corners displaced in the built Grid capture at radii 12, 24 and 48. |
| PASS · Alpha | Clear, half-alpha and opaque uniform textures over slate, with bend 28 and dispersion 6, stayed within 0.86 of one 8-bit step per composited channel. No bright or dark ring was apparent on the uniform probes. |
| PASS · Directionality | Light only at 0°, 90°, 180° and 270° yielded alpha 197/255 at the facing edge midpoint and zero at the other three. Changing Shoulder to 64 and Falloff to 4× left the light-only image identical. |
| PASS · Orientation | On Dawn at Level, then (+30, 0), (0, −30), (−30, +30), (+30, −30), (−30, −30), (+30, +30) and (+24, +16) degrees, 56 records of position, size, typography, transform, padding and pointer behavior stayed fixed per viewport. Returning to the preset restored every stage pixel. The separate desktop Compare check held 63 records fixed. Flat control stayed flat when tilted. |
| PASS · Smoke and depth | Text off, Dawn, Balanced. The raw image matched across polarities at smoke 0% and 79% in all views, also 32% and 100% at desktop. At 100% the interior was exactly RGB (32, 39, 53). Raising the shadow in check 4 changed 69,723 desktop stage pixels. Changing softness alone changed the result. Removing the shadow restored the flat-shadow capture. |

The optical profile is a geometric approximation. The shared displacement follows `(1 − smoothstep(0, shoulder, depth)) ^ falloff`. Tilt biases it by 60% of the sine vector. A separate lobe controls light. No real index of refraction, device motion or physical elevation was measured.

### Readability, keyboard and fallback

At 1366 × 768, DPR 1, use Compare with Clear lens, Text on and zero smoke. For each wallpaper and polarity, try Idle, the simulated Focus outline, and Composing with the second sample containing **Il1, O0 and 8B**. The pointer was away and actual focus cleared. Both panes shared the draft. The two themes used separate ink and a 66% backing, retained even at idle.

For the contrast screen, read computed foreground colors, including the placeholder when empty. Temporarily hide only the content children while keeping their layout and the backing. Sample the lossless rendered background beneath each complete control or text rectangle. Linearize sRGB and use relative luminance weights 0.2126, 0.7152 and 0.0722. Divide the lighter luminance plus 0.05 by the darker plus 0.05. Repeat with a 5 px expansion for the outline. Thresholds were 4.5 for text and caption, 3 for icons and focus. This conservative screen excludes glyph antialiasing, human acuity and reading speed.

**Minimum message or placeholder ratios** were identical across all three postures within each cell. Higher is better.

| Wallpaper | Original light | Lab light | Original dark | Lab dark | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| Dawn | 11.626 | 11.014 | 6.343 | 6.350 | PASS |
| Dusk | 9.818 | 9.197 | 9.685 | 9.459 | PASS |
| Interference | 8.983 | 8.154 | 6.390 | 6.117 | PASS |
| Grid | 9.872 | 8.640 | 6.776 | 6.113 | PASS |

| Check | Coverage and minimum ratios for message / caption / icons / outline | Result |
| --- | --- | --- |
| Clear lens | 24 lab pane states at 6.113 / 6.117 / 6.113 / 6.113 and 24 reference states at 6.343 / 6.410 / 6.390 / 6.267 | PASS |
| [System solid](captures/E-solid.jpg) | Interference, both panes, Light idle and Dark composing. Four states at 18.401 / 18.401 / 18.401 / 18.401 | PASS |
| No WebGL selected | Interference, Light idle and Dark composing in both panes at 9.488 / 10.937 / 9.600 / 9.488 | PASS |
| [WebGL disabled at launch](captures/E-no-webgl.jpg) | Interference, Tilt study, Light composing and Dark idle. Two lab states at 9.262 / 11.194 / 10.244 / 9.262 | PASS |
| Narrow Compare | Dawn, 390 × 844 at 2×, Tilt study, Light composing. Two states at 10.618 / 9.783 / 9.250 / 9.250 | PASS |
| D tilt sweep | 24 separate lab states at 1366 and 320 widths, Dawn, Dusk and Interference, both polarities, smoke 0% and 79%. Minima 6.117 / 6.117 / 6.111 / 6.111 | PASS |

- **PASS · [Real keyboard focus](captures/E-keyboard.jpg)**. At each of the four sizes Tab reached 33 enabled targets and Shift+Tab traversed 32 steps back. Each had a solid outline of at least 2 px and remained unobstructed at the top, middle and bottom of its centerline. Arrow keys changed and restored Roll. The desktop draft accepted typing. The main sample uses 16 px text. The toolbar caption itself is 13 px on desktop and 12 px at widths up to 370 px.
- **PASS · Reduced preferences**. Emulated reduced motion required no animation. Live reduced transparency removed canvases from both panes, removed smoke and blur, forced opaque surfaces and locked Rendering. Clearing the override restored Automatic or the requested CSS path. Both views remained usable in the emulation.
- **PASS · Recovery**. With Chromium launched using `--disable-webgl`, Automatic reported CSS fallback, optical controls disabled and zero GL draws. Text entry and Reset worked. The selector's No WebGL option mounted no canvas. A separate WebGL loss test changed the scene during fallback and recovered on context restoration.
- **PASS · Scope**. During the instrumented runs there were no storage writes, sensor listener registrations or permission queries detected. No saved appearance setting or native motion input is part of the experiment.

### Rendering cost and low-power considerations

**Measured with software WebGL.** Three fresh Chromium runs used Lab, Dark, Interference, Tilt study and emulated reduced motion. There was no test suite running during timing. For each row reset the preset and scroll to the top. Observe 60 idle requestAnimationFrame intervals or warm up the native range input, settle for eight frames, then send one bubbling input event per callback for 120 changes. Sweep Roll from −30° to +30° and back in single steps, or Smoke or Shadow from 0% to 60% and back. The timing harness alone requested the frames.

Pool the three runs. Values are **median / 95th percentile / maximum** in milliseconds, using the nearest rank for p95. Interval is wall time between successive callbacks. Dispatch measures the synchronous value setter and event dispatch. Neither measures presentation latency or GPU time.

| CSS width · rendering · input | Samples | Interval, ms | Dispatch, ms | Intervals over 50 ms | GL draws |
| --- | ---: | --- | --- | ---: | ---: |
| 1366 · WebGL 2 · idle | 180 | 16.7 / 16.9 / 21.0 | — | 0 | 0 |
| 1366 · WebGL 2 · Roll | 360 | 16.7 / 17.6 / 48.6 | 1.9 / 4.2 / 8.1 | 0 | 360 |
| 1366 · WebGL 2 · Smoke | 360 | 16.7 / 17.2 / 36.7 | 0.8 / 1.6 / 5.1 | 0 | 0 |
| 1366 · No WebGL · Smoke | 360 | 16.7 / 17.0 / 32.7 | 0.7 / 1.2 / 8.1 | 0 | 0 |
| 1366 · Solid · Shadow | 360 | 16.7 / 16.9 / 46.4 | 0.7 / 1.0 / 12.9 | 0 | 0 |
| 390 · WebGL 2 · idle | 180 | 16.7 / 16.9 / 19.8 | — | 0 | 0 |
| 390 · WebGL 2 · Roll | 360 | 16.7 / 29.6 / 45.9 | 1.6 / 2.4 / 13.7 | 0 | 360 |
| 390 · WebGL 2 · Smoke | 360 | 16.7 / 16.9 / 59.9 | 0.7 / 1.1 / 33.9 | 1 | 0 |
| 390 · No WebGL · Smoke | 360 | 16.7 / 17.0 / 31.3 | 0.7 / 1.1 / 6.6 | 0 | 0 |
| 390 · Solid · Shadow | 360 | 16.7 / 17.0 / 36.2 | 0.7 / 1.0 / 5.1 | 0 | 0 |

The narrow 2× run had more variable intervals during tilt. One narrow smoke interval reached 59.9 ms even with no GL draw. No cause was isolated. There were zero new programs, textures or image uploads in the timed windows. A separate 13-slider sweep held one program and one texture, scene changes reused the texture, and Reset released the previous one. The 2× resolution cap and absence of an idle draw loop bound work. CSS blur, shadow and high pixel density still have costs. No hardware power, thermals, battery life or sustained frame rate was established.

## Visual observations and limits

These are observations from the captured renders. Direct operator observation remains pending.

- **Strengths.** On Grid the bent lines converge toward an unchanged center. With dispersion isolated, colored shoulders are easier to distinguish from actual displacement. The Dawn ridge, glint and offset shadow make the tilt and elevation controls easier to see than the Dusk sky alone.
- **Moderate perceptual risk.** On Interference with Clear lens the fine stripes compete with **Il1**, **O0** and the caption in both panes. Measured contrast passed. Whether that level of visual activity is suitable for sustained text entry is unresolved. Compare Smoked and Solid before judging. The lab does not establish suitability for production text surfaces.
- **Low visual limitations.** High bend softens dense stripes on the shoulders. The backing protects ink but reduces wallpaper detail. Heavy smoke obscures the optics entirely at 100%. Extreme shadows can terminate at the scene boundary, which keeps the adjacent reference uncontaminated.
- **No observed blocking legibility defect** in the sampled states. Other settings, fonts, user content, sustained reading, zoom, screen readers, real mobile keyboards, physical devices, hardware GPUs, battery behavior and other engines remain unqualified. This is a sampled accessibility screen. It cannot establish WCAG conformance or complete frontend qualification.

## Validation and history

| Step | Git and proof |
| --- | --- |
| [RES-267](https://linear.app/resonant-constructs/issue/RES-267) | Main [2d6929712](https://github.com/Resonant-Jones/Codexify/commit/2d6929712188e97ceb672562dac4b730984dd7ca). Read-only inspection and baseline screenshots. No runtime test requirement for the inspection. See [baseline and scaffold](scaffold.md). |
| [RES-268](https://linear.app/resonant-constructs/issue/RES-268) | Scaffold [d7b7dc2b9](https://github.com/Resonant-Jones/Codexify/commit/d7b7dc2b913b6607daf8a549a4d8a63a12140491), evidence [8f9debaf3](https://github.com/Resonant-Jones/Codexify/commit/8f9debaf377c2c1c5f540adc4784035f1be391fc), operator exception [89539196c](https://github.com/Resonant-Jones/Codexify/commit/89539196ca2398b5d3056acdddfa99321fc3017b). See the historical failure below. |
| [RES-269](https://linear.app/resonant-constructs/issue/RES-269) | Optical model [122310b70](https://github.com/Resonant-Jones/Codexify/commit/122310b7063c85814aebe6e8a4f4a05d202a484e). PASS 94 focused tests including 10 lab tests. Root suite passed 2,808 frontend and 84 extension tests, one existing skip. Both builds passed. |
| [RES-270](https://linear.app/resonant-constructs/issue/RES-270) | Frozen implementation [49802f376](https://github.com/Resonant-Jones/Codexify/commit/49802f376024ccfb7dfe773df2caf345fbc164f4). PASS 97 focused including 13 lab tests. Root suite passed 2,811 frontend and 84 extension tests, one existing skip. Both builds passed. |
| [RES-271](https://linear.app/resonant-constructs/issue/RES-271) | This receipt and 22 captures only. Repeated 97 focused tests and the unchanged root command at [49802f376](https://github.com/Resonant-Jones/Codexify/commit/49802f376024ccfb7dfe773df2caf345fbc164f4). PASS 2,811 frontend and 84 extension tests with the same skip. The Linear receipt pins this evidence commit. |
| [RES-272](https://linear.app/resonant-constructs/issue/RES-272) | Operator review pending. A decision-only review requires documentary link checks. No automated runtime tests apply to that decision. |

**RES-268 exception and subsequent recovery.** The original full-suite runs remain recorded as **FAIL**. The unchanged main export had 2,797 passes, one failure and one skip. The scaffold had 2,801 passes, one failure and one skip. The same Generative UI test read an LFS pointer. The operator accepted the scoped tests, builds, rendered scaffold and production comparison for RES-268 alone. No later task used that exception.

Under separate permission, the original `docs/architecture/generative-ui-marker-corpus.json` was read from VaultNode. Cloud verified 11,456 bytes and SHA-256 `29e5bc381aa3bb130f2f7b670b52d20e65dfc3e2c8844c73e171982e01b1d17c` against Git before materializing it through LFS. The tracked pointer and test stayed unchanged. All 77 tests in that suite passed on the later Cloud runs. Fresh environments still need the actual object. The sole existing skip was `test/thread_documents_rehydration.test.tsx`.

### Commands and boundaries

Run at repository root in the prepared checkout. The [focused suite](../../../frontend/src/tests/kinetic-materials.test.tsx) runs with the six adjacent suites below. The full and focused counts overlap.

```sh
pnpm --dir frontend/src test run \
  tests/kinetic-materials.test.tsx \
  components/ui/__tests__/RefractiveGlassCard.treatment.test.tsx \
  components/ui/__tests__/refractive-glass-card.guard.test.tsx \
  theme/glassTreatment.test.ts \
  features/chat/__tests__/GuardianChat.composer-posture.test.tsx \
  components/persona/layout/__tests__/AppShell.glassTreatment.test.tsx \
  features/settings/__tests__/SettingsView.glassTreatment.test.tsx
pnpm test
pnpm --dir frontend/src exec eslint tests/kinetic-materials.test.tsx
pnpm --dir frontend/src exec vite build --config dev/kinetic-materials/vite.config.ts
pnpm build
git diff --check
```

- Node 20.20.2 and pnpm 10.18.2. Scoped ESLint and TypeScript passed for C and D. For `pnpm --dir frontend/src exec tsc -p <temporary-config>`, the temporary project extended `frontend/src/tsconfig.json`, included the lab TS and TSX files and its test, and enabled unused-local and unused-parameter checks. The product build still reported existing duplicate-style, browser-data, import and chunk-size warnings. Existing test stderr diagnostics remain visible.
- Compared sorted SHA-256 manifests for every file in `frontend/src/dist` after `pnpm build` with the same checkout before scaffolding. All 32 paths and digests matched in C and D. Some unrelated assets remained LFS pointers on both sides. Equality here gives no packaging or release assurance.
- During C a reserved GLSL name triggered fallback. After correction the optical runs explicitly checked WebGL. A stress case initially changed 11,316 reference pixels through shadow spill. Clipping each scene reduced the count to zero. An initial rectangular center probe included curved shoulder pixels and was replaced with the rounded contour. During D a fractional caption line height shifted one CSS px after narrow sticky scrolling. Integral line heights restored identical captures. The reported checks use the corrected builds.
- Implementation stays under [the isolated entry](../../../frontend/src/dev/kinetic-materials/) and its single test. Evidence stays in this directory. No changes to product routes, rendering, sensors, permissions, appearance persistence, dependencies, [release truth](../../architecture/00-current-state.md) or [ADR-064](../../architecture/adr/064-orthogonal-ui-material-personalization.md). No deployment or merge.

**Operator record.** Direct observations and disposition are open in [RES-272](https://linear.app/resonant-constructs/issue/RES-272). Available choices are adopt as a future candidate, iterate in a separately approved campaign, park or reject. None is selected. Release remains **HOLD**.
