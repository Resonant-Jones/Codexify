# Scout Android Guardian floating surface receipt

2026-11-20 · VaultNode · Standard native visual correction · Beta HOLD

## Source and scope

- Base `d1689345eb41ebe78934ffcf621bea7333582bff` on `codex/scout-android-canvas-luminance-20261120`, with source-selector correction `b0bc246bc9c843c6aacb2203b9e581af19b64760` and historical conformance audit `ddc8ace4374d158e4e0b4e5c274a6cf505d474d3` in its lineage.
- Result branch `codex/scout-android-floating-depth-20261120`. The result is the commit containing this receipt. The exact result SHA and APK hashes are in the evidence directory's `source-commit.txt`.
- Verified all three artifacts in the frozen packet. The resolved JSON names iOS source `a58f66263abae6f4d546800b40b0537cd669da56` and hashes to `5a339ce564c3359885912a46013900b212679d330ff287a151383ae80309c5fc`. Consulted `e.component.surface.floating`, `e.component.selection`, `e.component.canvas.tint`, and audit findings SCA-GUARD-020, 037, and 050.

## Control ownership

All three live call sites use a 48 dp circle with a nested Material `IconButton` that owns click, enabled state, ripple, focus and accessible name. The baseline outer Material `Surface` used its `surface` face, a 1 dp outline or outline variant, and zero shadow elevation. The ready Send face uses the configured raw accent and its existing contrast-selected ink. The stock Material border already fits within the surface shape; the correction makes the inside placement and focus priority explicit.

| Control | State and semantics |
| --- | --- |
| Drawer toggle in Guardian toolbar | Enabled. “Open Scout drawer” or “Close Scout drawer” follows drawer state. The active endpoint remains a state description when applicable. The existing focus requester restores focus after closure. |
| Message options in the composer | “Message options”; enabled for an active workspace while no turn is working. The plus glyph and menu actions use the existing IconButton and callbacks. |
| Send in the composer | “Send”; enabled and emphasized when the editable draft contains text. The disabled face keeps its existing icon and outline roles. |

The toolbar overflow group, drawer choices, composer field, transcript panels and message tiles have their own surfaces. The correction applies to `ScoutRoundControl` only.

## Android rendering

The control keeps its existing Material face, including the configured accent on ready Send. A Compose draw modifier paints a circular black shadow behind the face, with peak opacity 0.14 and vertical offset 2 dp. For the SwiftUI 4 pt blur reference, Android uses a radial gradient across a 4 dp falloff centered on the offset silhouette, with opacity 0.07 at that silhouette and zero at the outer edge. The fringe reaches at most 2 dp sideways and 4 dp below the face. Its upper extent meets the top of the face, which avoids cutting a shadow at the toolbar's upper boundary. This uses Compose-native drawing rather than a platform elevation kernel. The gradient makes the platform translation explicit and keeps the layout, clipping shape and touch region separate from the shadow.

A 1 dp ring is centered half a stroke width inside the face perimeter. It uses the existing outline and disabled outline variant. On focus it uses the existing contrast-adjusted Material primary, or the contrast-selected foreground when the face is filled with the raw accent. The current interaction tint algorithm and the canonical tokens remain in use. Android keeps its existing opaque Material surface. Apple's regular-material compositor and accessibility-dependent variants remain deferred.

## Emulator and measurements

Evidence directory `/path/to/historical-workspace/scout-android-floating-depth-evidence-20261120`. API 35, Android 15 ARM64 build `AE3A.240806.019`. Captures used the real Scout MainActivity with a synthetic profile, the same persisted accent and matched display settings on both builds, and the drawer closed. Each case has an `idle` capture with focused Drawer and disabled Send, and a `ready` capture with focused Drawer and accent-filled Send after inserting an unsent fixture draft. Source and project behavior was exercised separately by the viewport regressions.

| Configuration | Capture stem in both `before/` and `after/` |
| --- | --- |
| 360 dp light, 900 × 1960 at 400 dpi, #8EC5FF | `floating-360-light-8EC5FF` |
| 360 dp dark, 900 × 1960 at 400 dpi, #350A45 | `floating-360-dark-350A45` |
| 900 dp light, 1800 × 1200 at 320 dpi, #350A45 | `floating-900-light-350A45` |
| 900 dp dark, 1800 × 1200 at 320 dpi, #8EC5FF | `floating-900-dark-8EC5FF` |

Append `-idle.png` or `-ready.png` to each stem. The phase directories include matching bounds, display settings, instrumented logs and built/installed APK checksums. Both phases used identical test APK bytes. All eight before/after pairs were inspected. One original wide dark baseline ready capture still showed disabled Send. It was excluded, and the final harness checked the rendered accent face before writing each ready frame.

`floating-measurements.csv` and `floating-controls-contact-sheet.png` cover 24 control comparisons. Every paired control kept identical coordinates and 48 dp dimensions (120 px compact, 96 px wide). A centerline sample below the face measured a 2.4–4.0 dp (5–10 px) contiguous fringe at a two-byte RGB darkening threshold. Peak darkening was 27–34 RGB byte values in light and 4–11 in dark. It tapered away from the face and returned to the baseline at sampled exterior corners. The corrected inset Drawer ring changed from outline to tint on focus. Its sampled contrast against the face was 3.87:1–11.96:1. Sampled enabled glyph contrast reached at least 11.34:1, and the disabled Send samples retained their baseline contrast. The full frames can also be reviewed together in `floating-workspace-overview.png`. The inspected compact and wide pairs showed continuous circles without visible rectangular artifacts or clipped rings.

## Validation and disposition

From `mobile/scout-android`:

```sh
./gradlew --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:testDebugUnitTest :app:lintDebug :app:assembleDebugAndroidTest
```

- Both APK builds passed. 136 unit tests passed across 26 suites with zero failures, errors or skips. Lint reported zero errors and 16 existing warnings.
- Baseline capture tests passed four executions. The corrected build passed 27 API 35 executions, six in each matrix configuration and three additional 360 dp/200% tests. Zero final failures or skips. The tests exercised the canvas pixel checks, all four source choices, selected state and retention, drawer open/close and focus, transcript and keyboard-aware composer, draft and project retention, and activity recreation. The correction kept canvas direction and luminance, composer geometry, drawer docking, hit targets, and endpoint and message paths.
- `python3 scripts/design_system/generate_codexify_tokens.py --check`, `git diff --check`, `git diff --cached --check`, and `git status --short` verified the scoped change. Backend validation did not apply. The device evidence covers normal Android light/dark on the emulator with synthetic data. Live Guardian, TalkBack and physical hardware were outside this fixture.

| Finding | Disposition |
| --- | --- |
| SCA-GUARD-020 | Partially closed. Normal-appearance depth, inset edge and drawer focus tint measured on API 35. Accessibility-dependent optics and the private Apple material renderer remain outside this proof. |
| SCA-GUARD-037 | Open. Authoritative equivalent increased-contrast and reduced-transparency appearance inputs are absent. |
| SCA-GUARD-050 | Open. The current interaction tint reference and accessibility branch are preserved. |
| SCA-GUARD-017 | Open. The user-message bezel remains a separate slice. |

No ADR impact. The diff is presentation-only and preserves runtime authority, identity, persistence, authentication, model selection and the canonical tokens.
