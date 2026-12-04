# Scout Android Guardian adaptive message layout receipt

2026-11-20 · VaultNode · Standard native UI correction · Beta HOLD

## Source and scope

The pinned source is `7e1e044f6981d3e42d917805afff88356d4b2615` on `codex/scout-android-message-bezel-20261120`. The independent correction worktree is on `codex/scout-android-message-layout-20261120`. The result is the commit containing this receipt. Its exact SHA and the installed APK and capture digests are recorded in the evidence directory's `source-commit.txt`.

The three frozen packet checksums matched. The resolved evidence index has SHA-256 `5a339ce564c3359885912a46013900b212679d330ff287a151383ae80309c5fc` and pins iOS revision `a58f66263abae6f4d546800b40b0537cd669da56`. `e.component.message` identifies `GuardianMessageRow`, content-hugging measurement, trailing alignment, and fit-based metadata. `e.component.message.bezel` identifies the retained rendering contract. The locally inspected Swift view also predicates its two-thirds cap on the regular horizontal size class. This Android slice applies the requested two-thirds cap at normal text in both tested window classes.

## Layout behavior

The parent gave every user surface 84% of the row width and stacked the role and date. The updated width modifier caps the child's incoming maximum width and reports the child's measured dimensions. The row remains trailing-aligned. The cap is based on the transcript's measured width after workspace and inset constraints. It includes the bezel, content padding, text, metadata, and source action.

- Android `LocalDensity.fontScale` below `1.50` gives the request a two-thirds ceiling, rounded down to whole pixels.
- Font scale `1.50` or higher gives the request an 85% ceiling. This is a Scout Android translation for enlarged text. Android reports a font-scale value and SwiftUI has separate Dynamic Type accessibility categories. Device tests straddle the transition at 149% and 150%.
- Metadata measures the existing role and timestamp with the inner constraints. If both labels and the 16 dp gap fit, they share a vertically centered row. Otherwise they stack with 2 dp spacing. Both modes retain existing text styles. A missing date leaves the role on its own.
- The bezel drawing code is identical to the base. Its paths receive the new measured surface size. The 20, 17.75, and 17 dp concentric radii, 3 dp bezel inset, 12 dp inner padding, 0.75 dp strokes, gradients, and shadow are preserved.
- The assistant surface stays full-width, leading-aligned and transparent. Assistant metadata, Markdown, and widget handling keep the existing presentation. Message identity, attribution, timestamps, text selection, ordering, pagination, scroll ownership, and persistence paths remain as before.

## Emulator proof

The API 35 Android 15 ARM64 emulator used build `AE3A.240806.019`. Both APKs ran the same instrumentation APK on real Scout MainActivity with the same synthetic endpoint and messages. Fixtures include a one-word request, a short one-line request, a multiline body, a long URL, and alternating requests and replies. The narrow 220 dp case places the actual `You` label and `Sep 30, 2026` timestamp under a severe width constraint to exercise stacking. Four requested viewport states per required configuration were photographed with drawer closed. Test sidecars have the transcript, text, metadata, and surface bounds. For the pinned APK they infer surface geometry from its trailing anchor, known content padding, and source action's minimum interactive height. The corrected APK exposes the measured surface through Compose test semantics.

Evidence directory `/path/to/historical-workspace/scout-android-message-layout-evidence-20261120`. Look in `before/` and `after/` for PNGs, bounds, emulator settings, and instrumentation logs.

| Width | Appearance | Font scale | Accent | Captured states |
| --- | --- | --- | --- | --- |
| 360 dp | Light | 100% | #8EC5FF | Exchange, short, multiline, token |
| 360 dp | Dark | 100% | #350A45 | Exchange, short, multiline, token |
| 360 dp | Light | 200% | #350A45 | Exchange, short, multiline, token |
| 360 dp | Dark | 200% | #8EC5FF | Exchange, short, multiline, token |
| 900 dp | Light | 100% | #350A45 | Exchange, short, multiline, token |
| 900 dp | Dark | 100% | #8EC5FF | Exchange, short, multiline, token |
| 360 dp | Light | 149% and 150% | #8EC5FF | Boundary URL at each scale |
| 220 dp | Light | 200% | #350A45 | Metadata stack |

| Configuration | Transcript width | Pinned card width | Corrected cap | Corrected “Thanks” | Corrected short request |
| --- | ---: | ---: | ---: | ---: | ---: |
| 360 dp, 100% | 820 px | 689 px | 546 px | 347 px | 385 px |
| 360 dp, 200% | 820 px | 689 px | 697 px | 577 px | 616 px |
| 900 dp, 100% | 1,680 px | 1,411 px | 1,120 px | 284 px | 306 px |

Light and dark matched these widths. The trailing surface edge stayed at x=860 px on the 360 dp capture and x=1,740 px on the wide capture. The URL reached the configured cap in every corrected viewport. Its measured width at 360 dp was 546 px at 149% and 697 px at 150%. Its body went from seven lines to four across the transition. At 200%, the multiline body occupied eight lines and the URL seven, each fully visible inside the bezel.

The row spacing measured 40 px at 2.5 px/dp and 32 px at 2 px/dp. In the 220 dp fixture the available 470 px of transcript gave the request a 399 px cap. The labels stacked with a 5 px gap, and the date's year wrapped to a second line. The assistant surface was measured separately at the full transcript width, with its existing leading text inset.

The 27 matched capture pairs were inspected in Scout. Samples perpendicular to the top straight edge distinguished 7–11 RGB values across the first 6 dp, and the light shadow darkened the pixel directly under the bezel by up to 27 RGB levels relative to the clear canvas 4 dp below. Resizing the painted surface changes absolute gradient sampling positions. The dark shadow remains subtle where the canvas and shadow are close in color. The comparison uses the named request in each frame and the checked assistant reply in exchange frames. Incidental rows near the viewport edge can still be partly visible or awaiting content paint.

Short and exchange captures (private evidence) · Multiline and URL captures (private evidence) · Threshold and stack captures (private evidence) · Geometry and bezel pixel samples (private evidence)

## Validation

The Gradle command ran from `mobile/scout-android`.

```sh
./gradlew --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:testDebugUnitTest :app:lintDebug :app:assembleDebugAndroidTest
```

- Both APKs assembled. 136 unit tests across 26 suites passed with zero failures, errors, or skips. Lint reported zero errors and 16 pre-existing warnings.
- The pinned APK passed 9 fixture executions. The corrected APK passed 39 executions, with seven in each of four normal-text configurations, four in each of two 200% configurations, and one in each boundary or narrow-metadata configuration. The final matrices had zero failures and zero skips.
- The fixture asserts the full text is laid out without truncation, line edges stay within their measured width, and text and surface bounds stay in the viewport. Longer rows are visited through actual lazy-list scrolling. Exploratory runs exposed a date metrics assertion that used the aggregate overflow flag and a URL capture too close to the end of the list to show the entire card at enlarged text. The final fixture uses character and line bounds and leaves additional alternating rows below that capture.
- Canvas and accent, floating controls and drawer focus/dismissal, source selection and Activity restoration, keyboard-aware composer, selected project, and draft retention passed the focused regressions.
- `python3 scripts/design_system/generate_codexify_tokens.py --check`, `git diff --check`, `git diff --cached --check`, and `git status --short` verified the scoped change.
- The proof covers synthetic local fixtures in the Android emulator. Live Guardian, additional locales, hardware and TalkBack were outside this run. Increased-contrast and reduced-transparency appearance modes retain their existing limitation.

## Findings disposition

| Finding | Disposition |
| --- | --- |
| SCA-GUARD-016 | Closed for the tested Android contract. Content hugging, both limits and the threshold, trailing alignment, wrapped content, and both metadata arrangements were exercised. |
| SCA-GUARD-017 | Normal-appearance closure retained. The established bezel renderer and geometry are intact. |
| SCA-GUARD-020 | Prior partial closure retained. |
| SCA-GUARD-037 | Open. Android accessibility appearance variants remain separate work. |

No ADR impact. The change preserves the canonical tokens and runtime contracts for authority, identity, and persistence.
