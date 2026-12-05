# Scout Android Guardian drawer scrim receipt

2026-11-20 · VaultNode · Standard native visual correction · Beta HOLD

## Source

The pinned base was `172c3b3518b8a53f875d83ac3e6523e5fbcfe63b` on `codex/scout-android-drawer-rim-20261120`. The result is the commit containing this receipt on `codex/scout-android-drawer-scrim-20261120`. Its exact SHA and the installed APK and capture digests are in the evidence manifest (private evidence).

The frozen Scout Native packet checksums matched. The resolved evidence index has SHA-256 `5a339ce564c3359885912a46013900b212679d330ff287a151383ae80309c5fc` and pins iOS source `a58f66263abae6f4d546800b40b0537cd669da56`. Evidence `e.component.navigation.drawer` records the black 0.40 scrim from `GuardianChatView.body`. SCA-GUARD-002 in the MiniMax audit records Android's previous 0.56 constant and roughly 0.561 effective opacity over white.

The only production change sets the existing Material `ModalNavigationDrawer` scrim to `Color.Black.copy(alpha = 0.40f)`. The rim, drawer widths, docked surface, 840 dp docking threshold, canvas gradient, tokens, and interaction code stay as before.

## Emulator proof

Android 15 API 35 ARM64, build `AE3A.240806.019`, ran the synthetic **Reading log** transcript in Scout's actual MainActivity on VaultNode. Both APKs used the same instrumentation APK. The compact fixture captured the drawer closed and then open over the same transcript, project, composer, and accent. The 900 dp fixture captured the same workspace docked and undocked. All 20 accepted frames were inspected. One closed frame retained a transient dim layer during the multi-test run and was replaced by an isolated recapture on the same APKs.

The compact drawer's right edge stayed at x=747 px at 2.5 px/dp. The workspace has 16 dp horizontal content padding, so x=870, 880, and 890 were inside the bare canvas gutter and outside the drawer and its controls. The scanner took 330 positions per phase from these columns every 16 px within the app band, y=70 through 1829. This band excludes the system insets and a 4 dp margin. The undimmed RGB values at the sampled positions matched across APKs.

For an opaque background, the expected channel value under black is the closed value multiplied by `1 − α`. The reported fit uses `1 − Σ(closed × open) / Σ(closed²)` across the RGB channels and matched positions. Each gutter channel had to be within one 8-bit level of the continuous prediction to allow raster rounding. The corrected frames' maximum error was 0.400 of an RGB level in every compact configuration. The fit is slightly above 0.40 on dark colors because the channels are small integers. At (880, 950), an undimmed dark pixel of 27/27/29 became 12/12/13 before and 16/16/17 after. Both corrected light configurations rendered the neutral white pixel at that point as 153/153/153, giving alpha 0.400000.

Representative upper-canvas pixels at (880, 176) and the fitted opacities over the full gutter follow.

| 360 dp configuration | Accent | Closed RGB | Pinned open RGB | Corrected open RGB | Pinned fitted alpha | Corrected fitted alpha |
| --- | --- | --- | --- | --- | ---: | ---: |
| Light, 100% | #8EC5FF | 206/230/255 | 90/101/112 | 124/138/153 | 0.560781 | 0.400015 |
| Dark, 100% | #350A45 | 37/20/44 | 16/9/19 | 22/12/26 | 0.556944 | 0.405815 |
| Light, 200% | #350A45 | 190/176/195 | 83/77/86 | 114/106/117 | 0.560790 | 0.400001 |
| Dark, 200% | #8EC5FF | 60/75/94 | 26/33/41 | 36/45/56 | 0.558669 | 0.403014 |

Every pixel in the measured exposed app rectangle, x=752 through 899 in the same y band, was within two RGB levels of the predicted scrim in all compact pairs. The straight rim scans matched exactly across APKs. At 900 dp light/100% with #350A45, the leading docked drawer stayed 320 dp wide. All 192 gutter samples matched exactly between docked and undocked states, giving alpha 0.000000. The entire in-app band was pixel-identical across APKs in each corresponding wide state.

### System bars

The app comparison excludes the status and navigation bands. For example, the corrected 360 dp light/100% frame at (880, 30) showed the dimmed app canvas behind the transparent status area, changing from 183/218/255 to 110/131/153. At (880, 1900), raster color changed from white to 245/245/245 in the platform-composited three-button navigation band. In the corrected dark/100% frame both sampled system-band pixels stayed the same on open. These observations are separate from the app-area alpha measurement.

Raw PNGs, bounds, device settings, and logs are in `/path/to/historical-workspace/scout-android-drawer-scrim-evidence-20261120/before/` and `/path/to/historical-workspace/scout-android-drawer-scrim-evidence-20261120/after/`. Closed and open captures (private evidence) · Opacity and coverage measurements (private evidence) · Individual pixel readings (private evidence)

## Validation

Run from `mobile/scout-android`.

```sh
./gradlew --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:testDebugUnitTest :app:lintDebug :app:assembleDebugAndroidTest
```

- Both APKs assembled. The final command passed all 136 unit tests across 26 suites with zero failures, errors, or skips. Lint reported zero errors and 16 existing warnings.
- The API 35 matrix passed 5 pinned-build device executions and 34 corrected-build executions. The corrected matrix ran 8 checks in each of three regular-text configurations and 5 in each enlarged-text configuration. One initial capture smoke run passed on each APK, and the targeted corrected recapture passed one additional execution. The device runs had zero failures or skips.
- The scrim intercepted a tap at the enabled Rename button's measured position. The drawer closed, the rename dialog stayed absent, and focus returned to the trigger. Close, reopen, Back, and drag dismissal preserved the selected thread and project. Threads/Projects and project selection passed in both presentations.
- The existing device checks covered the source selector at 100% and 200%, Activity recreation, transcripts, the raised message bezel, canvas, floating controls, keyboard-aware composition, and draft and project retention.
- The canonical token generator, staged and unstaged whitespace checks, and scoped Git status checks passed.

Evidence covers synthetic fixtures on the existing emulator. Platform system-bar compositing, physical devices, TalkBack, and other display configurations are outside the alpha conformance claim.

## Findings disposition

| Finding | Disposition |
| --- | --- |
| SCA-GUARD-002 | Closed for the tested compact app-area scrim in light and dark. |
| SCA-GUARD-003 | Closure retained. |
| SCA-GUARD-001 / 011 / 037 | Open. |
| SCA-GUARD-004 | Operator decision remains open. |

No ADR impact. Runtime contracts, governance, and Beta HOLD are preserved.
