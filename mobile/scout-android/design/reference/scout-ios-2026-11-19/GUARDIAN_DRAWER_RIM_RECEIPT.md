# Scout Android Guardian drawer rim receipt

2026-11-20 · VaultNode · Standard native visual correction · Beta HOLD

## Source

The pinned base is `03d588e0c3fd7f7d9a552bf1c0a66b70c3b5fb5c` on `codex/scout-android-message-layout-20261120`. This receipt is part of the result commit on `codex/scout-android-drawer-rim-20261120`. Its exact SHA, APK provenance, and evidence digests are in the source and evidence manifest (private evidence).

All three frozen reference files matched their hashes. The resolved JSON index has SHA-256 `5a339ce564c3359885912a46013900b212679d330ff287a151383ae80309c5fc` and pins iOS revision `a58f66263abae6f4d546800b40b0537cd669da56`. `e.component.drawer.edge` records `ScoutDrawerRightEdge` and its full path coordinates. `e.component.navigation.drawer` records the overlay and safe-area placement. The committed audit covers the missing Android rim in SCA-GUARD-003 and separately records the docking decision in SCA-GUARD-004.

## Geometry and materials

The compact baseline used a Material modal with 40 dp rounded trailing corners and the default 1 dp tonal elevation. The pinned Material3 implementation supplies zero shadow elevation for the sheet. The wide baseline used a flat 320 dp surface with a 1 dp perimeter outline.

The corrected face and rim share one quadratic path builder. In the source, `d` is the stroke centerline inset. Let `b = max(0, 22 − d)`, `R = xMax − d`, `T = yMin − 6 + d`, and `B = yMax + 6 − d`. The left-to-right path follows these points.

1. Move to `(R − b, T)`.
2. Use the quadratic control point `(R, T)` and end at `(R, T + b)`.
3. Run straight to `(R, B − b)`.
4. Use the quadratic control point `(R, B)` and end at `(R − b, B)`.

Android's reference rectangle sits 6 dp inside the drawable sheet at the top and bottom. This incorporates the source's 6 dp bleed within the existing bounds. The translated turns start at `sheet.top + d` and end at `sheet.bottom − d`. The fill uses the zero-inset path closed along the leading side. The two open strokes are 1.5 dp wide with centerlines inset 0.75 and 3.75 dp and bends of 21.25 and 18.25 dp. The renderer mirrors the paths with layout direction and caches them for the measured sheet size.

- In light appearance the rim uses the existing Material `outlineVariant` (`#CAC4D0`) as the Android counterpart to `systemGray3`. The inner ink uses 60% opacity. In dark appearance the rim uses semantic `panelBezel`, white at 12% alpha. The inner alpha is 7.2%.
- The compact face and rim draw together within Material's predictive Back transforms. The transparent host sheet uses zero tonal elevation and preserves its native semantics and hit bounds. The same `DrawerDefaults.windowInsets` pad the navigation contents. Width, the 0.56 scrim, drawer state, gestures and focus callbacks are preserved.
- The docked surface applies the same face and strokes to the exposed workspace edge in place of its perimeter outline. The 840 dp threshold, 320 dp reservation, content insets, and navigation ownership are preserved.
- The native face stays opaque. Light uses white and dark uses semantic `panelBg`. The rim supplies depth without shadow or bloom. SwiftUI material translucency and accessibility-dependent appearance are outside this slice.

## Emulator evidence

Android 15 API 35 ARM64, build `AE3A.240806.019`, ran on VaultNode. Same-test-APK captures use the actual Scout MainActivity, an active transcript and a synthetic profile with two projects.

| Width | Appearance | Font scale | Accent | Presentation |
| --- | --- | --- | --- | --- |
| 360 dp | Light | 100% | #8EC5FF | Open modal |
| 360 dp | Dark | 100% | #350A45 | Open modal |
| 360 dp | Light | 200% | #350A45 | Open modal |
| 360 dp | Dark | 200% | #8EC5FF | Open modal |
| 900 dp | Light | 100% | #350A45 | Docked |
| 900 dp | Dark | 100% | #8EC5FF | Docked |

Raw PNGs, window and drawer bounds, system insets, and instrumentation logs are in `/path/to/historical-workspace/scout-android-drawer-rim-evidence-20261120/before/` and `/path/to/historical-workspace/scout-android-drawer-rim-evidence-20261120/after/`. Supplemental pairs at 360 dp light/100%, 360 dp dark/200%, and 900 dp dark/100% temporarily hid emulator system bars. These expose the curve sections covered by status icons, navigation-bar compositing, or the tablet taskbar in the standard frames. The fixture restored the bars before exercising interactions. It waits for the drawer to lay out and checks that system bar pixels have cleared. The same AVD restarted after the pinned run, and the final comparison matched dimensions, insets, appearance, accent, and instrumentation APK across both phases.

All nine matched pairs were inspected. The trailing edge stayed at x=747 px (298.8 dp) at 360 dp and x=640 px (320 dp) at 900 dp. Mid-sheet scans found zero stroke runs in the pinned modal and one in the pinned docked drawer. Both corrected presentations had two.

| Raster measurement | Observed |
| --- | --- |
| Outer centerline | 0.750–0.762 dp inside the trailing edge |
| Inner centerline | 3.746–3.750 dp inside the trailing edge |
| Outer stroke width | 1.499–1.504 dp |
| Inner stroke width | 1.482–1.503 dp |
| Light outer and inner composite RGB | 202/196/208 and 223/220/227 |
| Dark outer and inner composite RGB | 55/55/56 and 44/44/46 |
| Inner to outer contrast signal | 0.597 in light and 0.614 in dark |

The scanner used pixel-weighted centroids at 2.5 px/dp and 2.0 px/dp. It fitted 1,106 visible scanlines across 30 curve traces to the quadratic centerlines, with a maximum error of 0.759 px. The supplemental frames confirmed all 12 near-shoulder endpoint samples. System chrome masked six traces in the standard frames, and the matching supplemental frames covered those portions. The straight exterior samples were identical across the two APKs at the tested points, with zero RGB delta from 1 px to 7 dp beyond the rim. The docked workspace crops also matched pixel-for-pixel outside the drawer.

Before-and-after captures (private evidence) · Upper and lower corners (private evidence) · Straight-edge measurements (private evidence) · Curve measurements (private evidence)

## Validation

Run from `mobile/scout-android`.

```sh
./gradlew --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:testDebugUnitTest :app:lintDebug :app:assembleDebugAndroidTest
```

- Both APKs assembled. All 136 unit tests across 26 suites passed with zero failures, errors or skips. Lint reported zero errors and the same 16 existing warnings as the pinned build.
- The pinned APK passed 6 device executions. The corrected APK passed 42 matrix executions (8 each at four regular-text configurations and 5 each at two enlarged-text configurations) plus 1 targeted wide-dark recapture. The final runs had zero failures and zero skips. Exploratory captures with the full-screen tutorial, fading bars, or a still-painting transcript were discarded.
- The drawer fixture exercised touch near the rim, scrim dismissal, Back, a closing swipe, the close button, reopening, and focus restoration. Both layouts switched Threads and Projects and selected a project. The wide fixture also checked concurrent drawer, transcript and composer visibility.
- The focused regressions exercised source selection at 100% and 200% and Activity restoration, adaptive transcripts and bezels, canvas and accent restoration, floating controls, keyboard-aware composition, and draft and project retention.
- The canonical token generator check, staged and unstaged whitespace checks, and scoped Git status checks passed. The receipt and the two Kotlin files are the only committed paths.

The proof covers synthetic emulator fixtures in left-to-right layout. Physical devices, TalkBack, live Guardian, and interactive predictive Back progress in gesture navigation were outside the run. Android density, antialiasing and system bar compositing affect raster measurements.

## Findings disposition

| Finding | Disposition |
| --- | --- |
| SCA-GUARD-003 | Closed for the tested Android modal and docked presentations. |
| SCA-GUARD-004 | Operator decision remains open. Existing Android docking is preserved. |
| SCA-GUARD-001 / 002 / 011 | Open. Width, scrim alpha, and header scrolling are separate work. |
| SCA-GUARD-016 | Closure retained. |
| SCA-GUARD-017 | Normal-appearance closure retained. |
| SCA-GUARD-037 | Open. Android accessibility appearance variants remain separate work. |

No ADR impact. Runtime contracts, canonical tokens, and release posture are preserved.
