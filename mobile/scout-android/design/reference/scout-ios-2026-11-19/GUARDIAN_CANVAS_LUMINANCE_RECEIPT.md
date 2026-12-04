# Scout Android Guardian canvas luminance receipt

2026-11-20 · VaultNode · Standard native visual correction · Beta HOLD

## Source and scope

- Source branch `codex/scout-android-source-selector-20261120`, base `b0bc246bc9c843c6aacb2203b9e581af19b64760`. Its parent is the MiniMax audit `ddc8ace4374d158e4e0b4e5c274a6cf505d474d3` on Android implementation `644e13c1292cad3c2917b1ad75ef81bb1cf73105`.
- Result branch `codex/scout-android-canvas-luminance-20261120`. The resulting revision is the commit containing this receipt. The exact SHA and APK binding are in the evidence directory's `source-commit.txt`.
- All three artifacts in the supplied Scout Native packet passed their recorded SHA-256 checks. The resolved JSON names frozen iOS source `a58f66263abae6f4d546800b40b0537cd669da56` and hashes to `5a339ce564c3359885912a46013900b212679d330ff287a151383ae80309c5fc`. Evidence IDs consulted were `e.component.canvas`, `e.component.canvas.tint`, and `e.component.workspace.canvas`.
- The frozen packet and the local Swift `ScoutAccentTheme.canvas` (last path revision `d2d425102b4520e4e328c6bc868e8ed5d26eb448`) both place gradient position zero at the top in dark appearance and at the bottom in light appearance. The audit and authorized Android task request a top edge in light appearance. That conflict was reported before edits. This Android correction follows the task's top edge in both appearances and uses the frozen channels, luminance, and stop values.

## Implemented canvas

The baseline dark brush used a 24% fixed accent blend fading down over 330 dp. Light used a 22% fixed accent blend between 0.62 and 1.00, with the wash at the bottom.

The canvas now uses the raw configured sRGB accent `A` with the existing `semantic.accent` fallback. Base `B` is `semantic.panelBg` (#1B1B1D) in dark and white (#FFFFFF) in light. For each candidate, the encoded channel blend is `E = B + (A - B) * t`. Starting at 0.52 dark and 0.68 light, decrease `t` by 0.01 until the dark edge luminance is at most 0.14 or the light edge luminance is at least the luminance of sRGB neutral 0.60 (approximately 0.318547). If no positive step passes, use the base. Relative luminance uses the sRGB transfer function before applying weights 0.2126, 0.7152, and 0.0722. Stop colors are packed after the blend and luminance checks.

| Top-relative position | Color |
| --- | --- |
| 0.00 | `E` |
| 0.19 | `B + (E - B) * 0.21` |
| 0.35 | `B` |
| 1.00 | `B` |

Both appearances use the same full-height brush at the existing background attachment. The interaction tint continues to use its existing contrast algorithm. The base and fallback use existing token roles. The shared token registry and generated adapters are identical to the base revision.

## Emulator and pixel evidence

Evidence directory `/path/to/historical-workspace/scout-android-canvas-luminance-evidence-20261120`. Android 15 API 35 ARM64 build `AE3A.240806.019`, 100% text. Compact was 900 × 1960 at 400 dpi (360 dp). Wide was 1800 × 1200 at 320 dpi (900 dp). The launch and capture used the regular installed Scout MainActivity and its persisted accent preference, with the Guardian workspace visible and both compact and wide drawers closed. The screenshots show the disconnected development workspace and composer. The test restored the prior accent preference when finished.

The built and installed APK hashes agree in `apks.sha256` and `installed-apks.sha256`. Capture and device metadata sit beside each PNG. All eight final PNGs were visually inspected for the Scout heading, toolbar and composer.

| Appearance and accent | Compact screenshot | Wide screenshot | Chosen blend | Edge luminance |
| --- | --- | --- | --- | --- |
| Light blue #8EC5FF | `canvas-360-light-8EC5FF.png` | `canvas-900-light-8EC5FF.png` | 0.68 | 0.655905 |
| Light plum #350A45 | `canvas-360-light-350A45.png` | `canvas-900-light-350A45.png` | 0.44 | 0.320730 |
| Dark blue #8EC5FF | `canvas-360-dark-8EC5FF.png` | `canvas-900-dark-8EC5FF.png` | 0.46 | 0.135374 |
| Dark plum #350A45 | `canvas-360-dark-350A45.png` | `canvas-900-dark-350A45.png` | 0.52 | 0.011280 |

The instrumentation logged actual on-screen layout bounds and system bar insets. The unobstructed sample line was x=20 px in compact and x=160 px in wide, clear of the wide window's rounded corner. Compact canvas rows were [60, 1840) and wide rows [48, 1088) on the captured windows. Samples used pixel-center position `(y + 0.5 - canvasTop) / canvasHeight`. Rows were 4 dp below the canvas origin, nearest the 0.19, 0.35, and 0.65 positions, and two pixels above the visible canvas bottom. The latter sample excludes navigation-bar compositing. Readings use the measured canvas height.

`measure_canvas.py` independently evaluated the source math, then compared the five sample centers for each PNG and their three neighboring pixels on either side. The allowed difference was two 8-bit values per channel to account for stop quantization, raster interpolation and rounding. `canvas-pixels.csv` records 40 positions with predicted and observed RGB and the neighborhood's largest per-channel difference. The largest observed difference was one 8-bit channel value. Both appearances were at their neutral base by the 0.35 sample and stayed neutral through the visible bottom at both sizes and accent settings.

## Regression and validation

From `mobile/scout-android`:

```sh
./gradlew --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:testDebugUnitTest :app:lintDebug :app:assembleDebugAndroidTest
```

- Debug and test APK assembly passed. 136 unit tests passed across 26 suites, including four focused canvas cases. Zero failures, errors, or skips. Lint passed with zero errors and 16 existing warnings.
- Twenty-seven focused API 35 test executions passed with zero failures or skips. This includes 16 viewport executions for the four blue configurations, four additional plum canvas executions, two selector executions at 200% text, and five existing workspace presentation executions. The source selector passed at both widths and appearances and in the compact 200% text check. The tests exercised all four source choices, selected-state and project retention, drawer open/close, transcript and composer display, activity restoration, and saved custom accent rendering. The existing workspace checks retained the project and draft through recreation in all four default-accent configurations and exercised the keyboard inset, drawer dismiss focus, and synthetic transcript opening at 360 dp/200%.
- The first unit run rejected the exact light neutral boundary because the candidate and reference used different floating-point sums. Both now use the same luminance calculation. The first device proof assumed the canvas covered the entire display. Subsequent attempts identified a compositor transition frame and the effect of the wide rounded window corner. The final proof samples from the measured on-screen layout, awaits the canvas pixels, and excludes the rejected frames.
- `python3 scripts/design_system/generate_codexify_tokens.py --check`, `git diff --check`, `git diff --cached --check` and scoped `git status --short` passed. Backend tests did not apply.

The tests used synthetic app fixtures or the disconnected workspace on the emulator. They establish native canvas, preference and interaction behavior on the listed API 35 configurations. Live Guardian, physical hardware and increased-contrast or reduced-transparency behavior remain outside the evidence.

## Findings and disposition

| Finding | Disposition |
| --- | --- |
| SCA-GUARD-024 | Closed for the authorized Android top-edge behavior. The historical Swift light orientation is recorded above. |
| SCA-GUARD-010 | Partially closed. Default light and dark edge derivation and stops are implemented and measured. Increased-contrast derivation remains open under SCA-GUARD-037. |
| SCA-GUARD-057 | Resolved for the tested default dark canvas, which is now rendered and measured. |
| SCA-GUARD-020, 036, 037, 050 | Open. Floating-surface depth and material treatment, interaction tint reference alignment, and appearance accessibility inputs remain deferred. |

The canvas conforms to the normal light/dark Android task. Existing drawer docking, toolbar and composer structure, conversation selection, persistence and recovery, Guardian requests, source and project filters, connection ownership and authentication paths are preserved. No ADR impact.
