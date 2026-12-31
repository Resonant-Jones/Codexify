# KM-01 · Baseline and interactive scaffold

[Campaign P-RES-10](https://linear.app/resonant-constructs/project/codexify-kinetic-materials-lab-8c64f6999bb0) · [RES-267](https://linear.app/resonant-constructs/issue/RES-267) · [RES-268](https://linear.app/resonant-constructs/issue/RES-268) · 26 December 2026 · **Release HOLD**

The isolated scaffold runs on `experiment/km-01-kinetic-materials` at
[d7b7dc2b9](https://github.com/Resonant-Jones/Codexify/commit/d7b7dc2b913b6607daf8a549a4d8a63a12140491).
This receipt records the evidence at that revision. The full frontend suite had one
unresolved failure, reproduced on unchanged main. The model here is provisional.
No operator assessment or adoption decision has taken place.

## Operator exception · RES-268 only

On 26 December 2026 the operator [accepted the scaffold evidence](https://linear.app/resonant-constructs/issue/RES-268/km-01b-scaffold-isolated-kinetic-materials-workshop-and-live-controls#comment-6ec90d0f)
for advancement to RES-269. The one-time exception covers the passing scoped suites,
isolated runtime checks, successful builds and byte-for-byte production build comparison.
The full-suite failure on the unavailable Git LFS corpus remains unresolved. The same
failure occurred on unchanged main. The canonical corpus and failing test remain untouched.

This exception ends at the RES-268 gate. Every later issue retains its own proof requirements.
Complete frontend qualification, production integration and deployment remain outside this
decision. Release remains **HOLD**.

![The running scaffold with the Dusk scene, editable text and Balanced controls](captures/B-scaffold.jpg)

## Reproduce the scaffold

For a historical replay use a checkout at `d7b7dc2b913b6607daf8a549a4d8a63a12140491`.
See [setup and controls](../../../frontend/src/dev/kinetic-materials/README.md)
for dependencies on a fresh checkout. In the prepared Cloud workspace, run from the repository root with Node 20 and pnpm on PATH.

```sh
pnpm --dir frontend/src exec vite --config dev/kinetic-materials/vite.config.ts
```

Open [the loopback server](http://127.0.0.1:4176/) on the same computer.
Stop with Ctrl+C. This entry has its own HTML, Vite configuration and CSS.
It reads local samples and runs without a server API, credentials, inference or sensors.
The reference has its own centered, same-origin viewport because the existing shader
maps samples in window coordinates. Its artwork and text match the experimental pane.
The editable text, backing and toolbar are synthetic. Turn **Text** off to inspect the material alone.

1. Select **Compare**, **Grid** and switch off **Text**. Compare straight lines in the two panes.
2. From **Balanced**, move one slider at a time. The reference stays fixed. **Flat control** removes bend, dispersion, light, smoke and elevation.
3. Turn **Text** on. Select **Dawn**, **Dusk** or **Interference**. Type in either pane or use the plus button to cycle samples.
4. Select **No WebGL** or **Solid**. A system reduced-transparency preference takes precedence. **Reset** returns to the initial specimen.

![Grid with the original layer on the left and scaffold on the right](captures/B-compare.jpg)

### Parameter record at the scaffold commit

The [control registry](../../../frontend/src/dev/kinetic-materials/material.ts) contains the steps and preset definitions.
Optical distances and shadow dimensions use CSS pixels. Roll and pitch are simulated values.
This version has a provisional tint tied to the fixture palette. Independent smoke and final optical response remain unevaluated.

| Control | Range | Balanced |
| --- | --- | --- |
| Bend | 0–28 px | 14 px |
| Shoulder | 8–64 px | 38 px |
| Falloff | 1–4× | 1.8× |
| Dispersion | 0–6 px | 0.8 px |
| Radius | 12–48 px | 24 px |
| Light angle | 0–360° | 310° |
| Intensity | 0–100% | 76% |
| Elevation | 0–28 px | 12 px |
| Softness | 0–60 px | 32 px |
| Smoke | 0–100% | 32% |
| Roll and pitch | −30 to 30° each | 0°, 0° |

| Preset | Changes from Balanced |
| --- | --- |
| Clear lens | Bend 20 px, shoulder 48 px, smoke 0%, dispersion 0 px |
| Prismatic | Bend 10 px, dispersion 4 px, light angle 30°, intensity 60% |
| Smoked | Bend 9 px, smoke 79%, elevation 18 px, softness 44 px |
| Flat control | Bend, dispersion, smoke, elevation and intensity all zero |

## RES-267 · Baseline and isolation

Main resolved to [2d6929712](https://github.com/Resonant-Jones/Codexify/commit/2d6929712188e97ceb672562dac4b730984dd7ca).
The checkout and index were clean before work. Preflight was read-only.
`git status --short --branch`, staged and unstaged `git diff --exit-code` and `git diff --check` confirmed the boundary.
[Current state](../../architecture/00-current-state.md) and [ADR-064](../../architecture/adr/064-orthogonal-ui-material-personalization.md)
remain unchanged. Only the standalone [lab](../../../frontend/src/dev/kinetic-materials/)
and its [test](../../../frontend/src/tests/kinetic-materials.test.tsx) changed in the scaffold commit.

| Main source | Verified behavior or constraint |
| --- | --- |
| [RefractiveGlassCard](../../../frontend/src/components/ui/RefractiveGlassCard.tsx) | WebGL 2 and WebGL 1 shaders default to radius 16, intensity 0.012, aberration 0.35 and pane opacity 0. The distance weight is `clamp(1 − abs(sdf) / radius, 0, 1)`. Red and blue sample on opposite sides of the base coordinate by normal × weight × intensity × aberration. Green samples the base. |
| [LandingComposerGlass](../../../frontend/src/features/chat/components/LandingComposerGlass.tsx) | Overrides radius to 24, intensity and aberration to 0.006 each, and pane opacity to 0.83. The peak channel offset is 0.000036 in normalized image coordinates. The pane uses the larger of 0.95 times the two-pixel edge term and 0.83 times source alpha. A separate CSS inset bevel and 10% sheet tint participate in the result. |
| [GuardianChat](../../../frontend/src/features/chat/GuardianChat.tsx) | The landing presentation mounts the layer within a rounded, clipped composer. The standard desktop fixture references its 24 px corners, 1,080 px maximum width and 140 px minimum height. |
| [glassTreatment](../../../frontend/src/theme/glassTreatment.ts) | Reduced transparency resolves to solid. Without WebGL the surrounding CSS treatment can remain visible without refraction. |
| [UITunePad](../../../frontend/src/dev/ui-tune/UITunePad.tsx) | Existing tuning writes `uiTuneVars:v1`. This experiment does not use that route or its storage. |

These four direct captures used main's unmodified material layer in a temporary centered
fixture with synthetic text, a gradient and curved calibration lines. The viewport was
960 × 340 at DPR 1 with a 768 × 140 CSS px shell. No signed-in application was used.

| Bright · 2 draws | Dark · 2 draws |
| --- | --- |
| ![Bright preflight fixture](captures/baseline-bright.jpg) | ![Dark preflight fixture](captures/baseline-dark.jpg) |
| **WebGL disabled · 0 draws** | **Reduced transparency · 0 draws** |
| ![Preflight CSS path](captures/baseline-no-gl.jpg) | ![Preflight solid path](captures/baseline-solid.jpg) |

## RES-268 · Checks and measured results

Selected Codexify Cloud environment, Node 20.20.2, pnpm 10.18.2, Vite 7.3.1,
Vitest 4.0.13 and headless Debian Chromium 156.0.8078.79.
The observed WebGL 2 renderer was ANGLE with Vulkan SwiftShader software rendering.
All captures came from that environment. The JPEGs are visual records. Pixel equality checks used lossless browser captures.

| Check from repository root | Result |
| --- | --- |
| `pnpm --dir frontend/src test run tests/kinetic-materials.test.tsx` | Passed 4/4 |
| Seven-file run below | Passed 88/88, including the four lab tests |
| `pnpm --dir frontend test:chrome-extension` | Passed 84/84, invoked separately because the root run stopped early |
| `pnpm --dir frontend/src exec eslint tests/kinetic-materials.test.tsx` | Passed after import ordering was corrected |
| `pnpm --dir frontend/src exec tsc -p <temporary-config>` | Passed with the frontend tsconfig extended to include the lab and its test, unused locals and parameters checked |
| `pnpm --dir frontend/src exec vite build --config dev/kinetic-materials/vite.config.ts` | Passed. Served the generated entry on loopback and tested all four viewport configurations below |
| `pnpm build` | Passed. SHA-256 lists matched for all 32 output files against the pre-edit build. Existing duplicate style, browser data, chunking and dynamic import warnings remained |
| `pnpm test` on unchanged main export | Exit 1 · 2,797 passed, 1 failed, 1 skipped |
| `pnpm test` on scaffold | Exit 1 · 2,801 passed, 1 failed, 1 skipped |

```sh
pnpm --dir frontend/src test run \
  tests/kinetic-materials.test.tsx \
  components/ui/__tests__/RefractiveGlassCard.treatment.test.tsx \
  components/ui/__tests__/refractive-glass-card.guard.test.tsx \
  theme/glassTreatment.test.ts \
  features/chat/__tests__/GuardianChat.composer-posture.test.tsx \
  components/persona/layout/__tests__/AppShell.glassTreatment.test.tsx \
  features/settings/__tests__/SettingsView.glassTreatment.test.tsx
```

**Full-suite blocker.** Both runs failed in
[GenerativeUI.test.tsx](../../../frontend/src/features/chat/components/__tests__/GenerativeUI.test.tsx#L909)
when `JSON.parse` saw a 130-byte Git LFS pointer at `docs/architecture/generative-ui-marker-corpus.json`.
The isolated failing test on the unchanged baseline reproduced the same error.
The existing skip was `test/thread_documents_rehydration.test.tsx` in both runs.
The local LFS cache lacked the corpus. Git HTTPS returned 503 and the GitHub file API returned the pointer.
The required original is 11,456 bytes with SHA-256
`29e5bc381aa3bb130f2f7b670b52d20e65dfc3e2c8844c73e171982e01b1d17c`.
No test, corpus, dependency or application files were changed to work around it.

When the original object is accessible, rerun these commands in order.

```sh
git lfs pull --include='docs/architecture/generative-ui-marker-corpus.json' --exclude=''
sha256sum docs/architecture/generative-ui-marker-corpus.json
pnpm test
```

### Interaction and fallback evidence

- In the **Grid** scene with **Text** off, moving each of 12 sliders to its maximum changed the rendered stage. Returning each value restored the initial stage byte for byte. The top-level WebGL counters went from 2 to 26 draws, with one program, one texture and two uploads throughout.
- Switching scenes five times brought uploads to seven. Reset released the previous texture and restored **Balanced**. After deliberate WebGL context loss, a scene change and context restoration, the Grid stage matched the initial capture.
- The instrumented sweep recorded zero top-level `Storage.setItem` calls and empty session and local storage after reset. No off-origin HTTP request or page error was observed in those runs.
- [Keyboard comparison](captures/B-keyboard.jpg) shows real keyboard focus in the first text area. Tab, Enter and Space reached Compare and Light. Entering “KM-01” updated both panes. Tab continued through samples, scene, rendering, preset and sliders. Home, End and arrows changed values. Enter on Reset restored the initial fixture.
- [WebGL disabled at launch](captures/B-no-webgl.jpg) produced zero GL draws. The CSS fallback accepted text and scene changes while Bend was disabled. [Emulated reduced transparency](captures/B-solid.jpg) removed the canvases in both panes. The rendering selector reflected the override.
- [Narrow layout](captures/B-narrow.jpg) shows the single specimen above the controls. Compare stacked its panes on narrow views. All four built-entry runs had equal comparison pane widths and no horizontal page overflow.

| Emulated viewport | DPR | Lab canvas pixels | Width of each comparison pane in CSS px | Reduced transparency |
| --- | --- | --- | --- | --- |
| 1366 × 768 | 1 | 690 × 152 | 409 | No canvases |
| 390 × 844 | 2 | 660 × 304 | 330 | No canvases |
| 320 × 680 | 3, capped to 2 for drawing | 520 × 304 | 260 | No canvases |
| 1024 × 768 | 1.25 | 604 × 190 | 483 | No canvases |

**Visual observation.** In the Grid comparison, line displacement was easier to see near the
experimental pane boundary than in the original. The backing behind the text changes how much
wallpaper detail is visible. Use the Text toggle before judging the optics.

**Limits.** Draw counts do not establish frame rate or power use. The build comparison uses the
same Cloud asset availability on both sides, including unhydrated LFS assets. It does not qualify
packaging. Hardware GPU, real devices, other browsers, assistive technology, quantitative
contrast, the final optical model and operator readability judgments remain unqualified here.
No production integration, persisted preference, permission request or release change was made.
