# Scout Android Guardian fixed drawer header receipt

2026-11-21 · VaultNode · Standard native layout correction · Beta HOLD

## Source

The base is `74a091ecdeb74da5ca81f8e6194805103a906cc2` on `codex/scout-android-drawer-width-20261120`. This receipt is part of the result commit on `codex/scout-android-fixed-drawer-header-20261121`. The resulting SHA, built and installed APK digests, and capture checksums are recorded in the evidence manifest (private evidence).

The verified frozen iOS packet pins `a58f66263abae6f4d546800b40b0537cd669da56`. The resolved evidence index has SHA-256 `5a339ce564c3359885912a46013900b212679d330ff287a151383ae80309c5fc`. The `e.component.navigation.drawer` record covers drawer placement and modal input handling. For SCA-GUARD-011, `e.component.drawer.content` and `e.component.drawer.order` place the heading and divider above the scroll viewport. The audit records that Android put both in the first lazy item.

## Layout

`ScoutGuardianDrawer` now uses one column with the existing heading, chevron, and Close button in its first row, followed immediately by the divider. A weighted `LazyColumn` uses the remaining height and retains the existing 8 dp opening gap as top content padding. It holds the existing ordered items, 8 dp inter-item gaps, and keyed thread and project rows. Both the compact modal and wide docked drawer use this layout and retain the existing 16 dp side insets.

The close button owns the existing initial focus requester. Its focus target now composes with the header independently of which lazy rows are visible. The heading semantics, destination state, Close name, and navigation callbacks stay on their existing controls. The parent conversation screen continues to own the drawer state, modal accessibility boundary, and trigger focus restoration.

## Scrolling and bounds

Android 15 API 35 on the VaultNode emulator exercised 40 threads and 40 projects in Scout's MainActivity. The 360 dp matrix covered both appearances at 100% and 200% text. The 900 dp matrix covered both appearances with docked navigation at 100%. Each APK was captured at the start, after intermediate swipes, and at the end of Threads and Projects with destinations collapsed and expanded.

Coordinates below are screen pixels as `left, top, right, bottom`. The header rectangle spans the heading and close controls across the content width. Compose semantics report the control and viewport bounds. The horizontal stroke in the screenshots confirms the divider rectangle, which ends where the list viewport starts.

| Configuration | Fixed header row | Divider | Scrolling viewport |
| --- | --- | --- | --- |
| 360 dp, light and dark, 100% | 40, 60, 698, 200 | 40, 200, 698, 203 | 40, 203, 698, 1840 |
| 360 dp, light and dark, 200% | 40, 60, 698, 225 | 40, 225, 698, 228 | 40, 228, 698, 1840 |
| 900 dp, light and dark, 100% | 32, 48, 608, 160 | 32, 160, 608, 162 | 32, 162, 608, 1088 |

The corrected heading, Close control, and divider moved 0 px across 72 scroll captures. Visible rows stayed within the list viewport, and the divider pixels matched at the start, middle, and end. In all 48 pinned middle and end frames the header and divider scrolled out with the list.

The initial and subsequent visible rows are recorded with each frame. Expanded destinations can fill the first visible list area at larger text sizes, with Guardian first and data rows available below. The corrected runs took four to ten touch swipes to reach Thread 40 or the end of Projects with Project 40 and the New Project action visible. The long-list fixture used Close from the end of Threads, reopened the drawer, switched tabs, selected Project 02, collapsed the expanded destinations from deep in the list, and opened Spaces through the existing destination callback.

360 dp light at 100% (private evidence) · 360 dp dark at 100% (private evidence) · 360 dp light at 200% (private evidence) · 360 dp dark at 200% (private evidence) · 900 dp light (private evidence) · 900 dp dark (private evidence) · Bounds and visible rows (private evidence)

## Focus and geometry regressions

The compact drawer kept focus on Close at initial open and hid the transcript and composer from the modal accessibility tree. The existing interaction fixture verified button, scrim, Back, and drag dismissal plus focus return to the trigger. A scrim tap at the underlying Rename position dismissed the drawer without activating Rename.

The saved-open fixture captured the production conversation screen's Compose state and supplied it to the fixed-header implementation in a new Activity. The expanded destination state returned with the open drawer, Close received focus, and dismissing it returned focus to the trigger. The wide fixture restored expanded destinations in the docked drawer. The existing MainActivity lifecycle tests also exercised source choice across recreation and workspace draft and project retention. That source fixture can reopen the drawer after recreation, so its result covers retained selection and safe reentry. Automatic retention of a deeply scrolled modal in the full synthetic workspace was not established by the exploratory runs.

The separate geometry captures showed the same 738 px compact painted edge at 2.5 px/dp (295.2 dp) and the same 640 px docked edge at 2 px/dp (320 dp). The search field bounds and central straight rim pixels matched the pinned APK. Compact canvas samples fit the 40% black scrim within 0.4 of an 8-bit RGB level, with the larger fitted alpha variance in dark appearance coming from low-value channel rounding. The docked gutter had zero dimming. The normal and 200% source tests selected all four choices and checked the existing project and source filters. The transcript, composer, and project selection also passed their focused regressions. Drawer geometry and scrim samples (private evidence)

## Validation

Run from `mobile/scout-android`.

```sh
./gradlew --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:testDebugUnitTest :app:lintDebug :app:assembleDebugAndroidTest
```

- Both debug APKs assembled. All 136 unit tests across 26 suites passed with zero failures, errors, or skips. Lint reported zero errors and 16 existing warnings. Gradle log (private evidence)
- The final matrix passed 12 pinned-build device executions and 46 corrected-build executions. The corrected total includes 12 capture executions and 34 focused regression executions. The final docked smoke run passed two additional executions. There were zero failures or skips in those final runs. Pinned matrix (private evidence) · Corrected matrix (private evidence) · Regression matrix (private evidence) · Docked smoke (private evidence)
- The first offline run had two unit failures caused by pointer-only LFS fixtures. The cached originals were checked out and compared against the pinned worktree. The canonical token check also used the cached canonical JSON and schema. The hydrated inputs matched the pinned tracked content.
- The archived exploratory device logs contain 78 passes, 15 failures, zero skips, and one start without a completion record during a superseded capture run. Those iterations exposed fixture setup, baseline assertions, duplicate wide Close labels, and the limits of the synthetic workspace's automatic drawer restoration. The final counts above use the corrected harness and complete matrix.
- `python3 scripts/design_system/generate_codexify_tokens.py --check`, `git diff --check`, and `git diff --cached --check` passed. `git status --short` confirmed a clean correction worktree after commit.

The evidence covers synthetic emulator fixtures and Compose accessibility semantics. Physical devices, TalkBack, and a live Guardian connection are outside this validation.

## Findings disposition

| Finding | Result |
| --- | --- |
| SCA-GUARD-011 | Fixed-header and divider scrolling portion closed for the tested layouts. Spacing, insets, clipping treatment, and the tab track remain open. |
| SCA-GUARD-001 | Compact painted-width closure and the documented internal-content limitation carry forward. |
| SCA-GUARD-002 / SCA-GUARD-003 | Scrim and rim closure retained. |
| SCA-GUARD-004 | Large-display presentation remains an operator decision. |
| SCA-GUARD-037 | Accessibility appearance variants remain open. |

No ADR impact. Beta remains HOLD.
