# Scout Android Guardian drawer width receipt

2026-11-20 · VaultNode · Standard native layout correction · Beta HOLD

## Source

The base is `3b82edfb85831278fbea69f962fcfd3e88a1c9f1` on `codex/scout-android-drawer-scrim-20261120`. This receipt is part of the result commit on `codex/scout-android-drawer-width-20261120`. Its exact revision and the built APK, installed APK, and evidence digests are in the evidence manifest (private evidence).

The frozen Scout Native packet checksums matched. The resolved evidence index has SHA-256 `5a339ce564c3359885912a46013900b212679d330ff287a151383ae80309c5fc` and pins iOS source `a58f66263abae6f4d546800b40b0537cd669da56`. The evidence for SCA-GUARD-001 is `e.component.navigation.drawer` in `GuardianChatView.body`. The iOS content proposal is `min(330, 0.82 × W) − 6`. Extending the background by 6 yields painted width `min(330, 0.82 × W)`. `e.component.drawer.edge` specifies the stroked path geometry independently. `e.component.drawer.content` describes further insets inside the content proposal.

## Implementation

The baseline compact formula was `minOf(screenWidthDp.dp * 0.83f, 360.dp)`. The Material modal now receives `minOf(maxWidth * 0.82f, 330.dp)` from the containing Compose `BoxWithConstraints`. Its `maxWidth` is the drawer host's available layout width before applying the existing drawer content insets. Saturation starts at about 402.44 dp. The window configuration still determines docking from 840 dp, where the existing dock reserves 320 dp.

The Android content column retains 16 dp horizontal padding plus its existing window insets. The search field spans that column and supplies the measured content bounds below. The 6 dp in the iOS formula is an allowance for extending the background past its content proposal. The Android content constraint would have to change to match it, so this correction leaves that portion of SCA-GUARD-001 open.

The Android inner rim envelope in the table is measured from the sheet's leading edge to the content-facing edge of the straight inner stroke. That stroke sits at a 3.75 dp centerline inset with 0.75 dp of half-width, giving a boundary 4.5 dp inside the painted edge. The envelope tracks the rim geometry independently of the content padding.

## API 35 measurements

Android 15 API 35 ARM64, build `AE3A.240806.019`, rendered the synthetic **Reading log** fixture in Scout's MainActivity. The two app APKs used the same instrumentation APK, verified on the emulator by SHA-256. The matrix used #8EC5FF and #350A45 accents. All 36 accepted screenshots were inspected. The compact captures pair the closed and open drawer over the same transcript. The wide captures pair docked and undocked navigation.

The measured parent width comes from the Compose root's screen coordinates. The compact pane bounds come from Material's drawer semantics. The wide bounds come from the full-width search field and its trailing inset. The raster cross-check finds the terminal outer-stroke pixel on a straight run. The pixel immediately beyond it matches the exposed backdrop. Painted bounds start at x=0 in every capture. At 390 dp the 319.8 dp target equals 799.5 px at 2.5 px/dp and rounds to 800 px. All measurements fit within half a physical pixel of their targets.

| Parent width and settings | Presentation | Before painted dp | Target dp | After painted dp (px) | After inner rim envelope dp | Android content x bounds dp (width) | iOS content proposal dp |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: |
| 320 dp light, 100% | Modal | 265.6 | 262.4 | 262.4 (656) | 257.9 | 16–246.4 (230.4) | 256.4 |
| 360 dp light/dark, 100%, and light, 200% | Modal | 298.8 | 295.2 | 295.2 (738) | 290.7 | 16–279.2 (263.2) | 289.2 |
| 390 dp light, 100% | Modal | 323.6 | 319.8 | 320.0 (800) | 315.5 | 16–304 (288) | 313.8 |
| 600 dp light, 100% | Modal | 360.0 | 330.0 | 330.0 (660) | 325.5 | 16–314 (298) | 324.0 |
| 839 dp light, 100% | Modal | 360.0 | 330.0 | 330.0 (660) | 325.5 | 16–314 (298) | 324.0 |
| 840 dp light, 100% | Docked | 320.0 | 320.0 | 320.0 (640) | 315.5 | 16–304 (288) | — |
| 900 dp dark, 100% | Docked | 320.0 | 320.0 | 320.0 (640) | 315.5 | 16–304 (288) | — |

A separate constrained-parent test supplied a 320 dp container with a 600 dp window configuration and verified that the drawer measured 82% of that container, approximately 262.4 dp. The search field stayed fully visible horizontally in each matrix row, with 16 dp of actual inset on each side. At 200% text, the enlarged search label wraps inside the field.

Drawer comparisons (private evidence) · Workspace comparisons (private evidence) · Full bounds and raster measurements (private evidence) · Pinned PNGs and logs (private evidence) · Corrected PNGs and logs (private evidence)

### Rim and scrim

Relative to the measured edge, the straight rim pixels match across APKs in the central app band after a 22 dp margin from each end of that band. At 2.0 and 2.5 px/dp, the outer and inner raster centerlines were 0.750–0.762 dp and 3.746–3.750 dp inside the bound. Widths were 1.499–1.504 dp and 1.482–1.503 dp. The appearance-specific stroke colors and the 60% inner opacity remain in the existing renderer. Across both APKs, 2,394 visible scanline measurements fitted the existing quadratic profiles with a maximum error of 0.607 px. System chrome or insufficient ink signal obscured some curve samples, including portions of the lower rim at 600 and 900 dp.

The scrim fit used 192 to 330 matched samples per frame pair in the app gutter, 4, 8, and 12 dp from the viewport's trailing edge. The sampled closed canvas pixels match across APKs, as do the corresponding open pixels. The black-overlay fit `1 − Σ(closed × visible) / Σ(closed²)` measured 0.399966–0.400015 in light and 0.405815 on the dark fixture. The latter includes 8-bit rounding at low channel values. Every gutter channel was within 0.4 of an RGB level of the 40% prediction. For example, the neutral light pixel goes from 255/255/255 to 153/153/153, and the dark pixel goes from 27/27/29 to 16/16/17. At least 99.96% of exposed app pixels across all compact pairs were within two RGB levels of the predicted blend. The 840 and 900 dp docked gutters showed zero dimming. The docked and undocked app regions each matched their respective baseline frames pixel-for-pixel in the measured band. System bars and taskbars were excluded from the scrim fit.

Rim samples (private evidence) · Quadratic curve samples (private evidence) · Scrim samples (private evidence)

## Validation

Run from `mobile/scout-android`.

```sh
./gradlew --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:testDebugUnitTest :app:lintDebug :app:assembleDebugAndroidTest
```

- Both APKs assembled. All 136 unit tests across 26 suites passed with zero failures, errors, or skips. Lint reported zero errors and 16 existing warnings. Build log (private evidence)
- API 35 passed nine baseline capture executions and 39 corrected executions. The corrected total includes nine capture executions, 29 focused regression executions, and one initial 360 dp smoke test. There were zero device-test failures and skips. Pinned matrix (private evidence) · Corrected matrix (private evidence) · Regression matrix (private evidence)
- Each width exercised drawer visibility, Threads/Projects switching, and project selection. Compact checks covered the close button, outside tap, Back, a closing drag, and focus restoration. A scrim tap over the enabled Rename control closed the drawer without activating Rename. Closing preserved the selected thread and project.
- All four sources were selected by touch at each tested size and checked against the existing provenance filters. The four-option strip fits at 360 dp and above at normal text size. The measured-fit menu works at 320 dp at normal size and at 360 dp at 200%. Each option kept its accessibility name and at least a 48 dp touch target in the fixture. Selection survived the text-scale switch and drawer reopening. Activity recreation checks also covered source selection and the existing workspace draft/project state.
- The 360 and 900 dp normal-text regressions also checked the adaptive transcript, bezel, floating controls, canvas, composer, and Activity recreation. The 360 dp enlarged-text pass exercised transcript adaptation and draft and project state.
- `python3 scripts/design_system/generate_codexify_tokens.py --check`, `git diff --check`, and `git diff --cached --check` passed. `git status --short` confirmed a clean correction worktree after commit.

The device evidence covers synthetic local fixtures on the API 35 emulator. Physical devices, TalkBack sessions, and live Guardian connectivity are outside this proof.

## Disposition

| Finding | Result |
| --- | --- |
| SCA-GUARD-001 | Compact painted width closed for the tested layouts. The iOS 6 dp content proposal remains open under the existing Android content layout. |
| SCA-GUARD-002 / SCA-GUARD-003 | Scrim and rim closures retained. |
| SCA-GUARD-004 | Docking remains an operator decision. |
| SCA-GUARD-011 / SCA-GUARD-037 | Header scrolling and accessibility appearance remain separate findings. |

No ADR impact. The existing state, authority, persistence, canonical tokens, and release posture are preserved. Beta remains HOLD.
