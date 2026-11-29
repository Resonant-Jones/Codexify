# Scout Android source selector correction receipt

Date 2026-11-20 · VaultNode · Standard native UI correction · Beta HOLD

## Baseline and scope

- Branch `codex/scout-android-source-selector-20261120` starts at audit commit `ddc8ace4374d158e4e0b4e5c274a6cf505d474d3`. Its direct parent is the Android Guardian implementation `644e13c1292cad3c2917b1ad75ef81bb1cf73105`.
- The attached design archive's three files matched the audit's SHA-256 records. Its resolved evidence index identifies frozen iOS source `a58f66263abae6f4d546800b40b0537cd669da56`. The design and ledger were read from that verified archive because the iOS commit object is absent from this local Git store.
- The two committed audit artifacts and the archive supplied design evidence. The approved task supplied the implementation scope, including text labels, Android touch targets, and deferral of brand artwork and composer changes.

## Baseline interaction

On the original app build at 360 dp and 100% text, the horizontal strip initially showed a clipped **Anthropic** label. A left swipe inside the strip revealed the full label. A touch on it selected **Anthropic** and showed the selected accent. The baseline probe passed on API 35. The defect was reliance on a clipped and undiscoverable horizontal gesture.

## Correction and selection evidence

The Threads drawer shows a labelled single-row selector when the four text labels fit. It measures the labels with the active typography and reserves at least 48 dp of touch width and height per option. The separate label keeps the choices visible at 360 dp. At 200% text or when measured choices exceed the available width, an outlined button opens a focusable Material dropdown. The button exposes **Conversation source** and the current value. The choices expose radio-button roles, accessible names and selected state. Both presentations use the browser's existing source state.

Touch selected each choice in the 360 dp row, the 360 dp enlarged menu and the 900 dp docked row. Tests confirmed each resulting fixture set for the selected project.

| Accessible choice | Existing source | Fixture rows returned |
| --- | --- | --- |
| All | `all` (no origin predicate) | Native fixture, ChatGPT fixture, Claude fixture |
| Codexify | `codexify` | Native fixture |
| ChatGPT | `openai` | ChatGPT fixture |
| Claude | `anthropic` | Claude fixture |

The device checks verified visible bounds, non-overlapping 48 dp targets, selected feedback, close and reopen, and selector absence in Projects. The same browser selection survived switching presentations and recreating the activity. A separate probe changed the Android system font from 100% to 200% and back using the regular MainActivity and its retained view model. Claude remained selected. That probe exposed an early focus request while restoring an open drawer. A focus attachment on the stable list handles that timing and preserves the close button as the normal opening focus target.

Source provenance, project selection, conversation persistence, Guardian requests, provider routing, model selection, drawer docking, composer structure, authentication and connection ownership retained their existing paths. There is no ADR or token change.

## Finding disposition

| Finding | Disposition |
| --- | --- |
| SCA-GUARD-006 | Closed for compact reachability, selected state and enlarged-text adaptation. |
| SCA-GUARD-005 | Partially closed. Delivered the four accessible names and Conversation source group identity. Visual parity for CodexifyMark, OpenAIMark and AnthropicMark remains deferred pending Android asset provenance and reuse approval. |
| 44 pt versus 48 dp | The platform-specific Android hit-target minimum remains 48 dp. Cross-platform geometry remains an operator decision. |

## Emulator evidence

Android 15 (API 35), ARM64, build `AE3A.240806.019`. The evidence directory is `/path/to/historical-workspace/scout-android-source-selector-evidence-20261120`. The APK hashes and device configurations are recorded there with the test logs. The frames below were inspected and show the Scout Threads drawer.

| State | Screenshot filename | Semantics or interaction evidence |
| --- | --- | --- |
| Baseline 360 dp, 100%, before swipe | `baseline-360-before-swipe.png` | Clipped Anthropic label |
| Baseline 360 dp, 100%, after swipe and selection | `baseline-360-after-swipe.png`, `baseline-360-anthropic-selected.png` | `baseline-device.log` |
| Corrected 360 dp, 100% | `selector-360-dp-100-claude.png` | `selector-360-dp-100-claude.semantics.txt` |
| Corrected 360 dp, 200%, open menu | `selector-360-dp-200-menu.png` | `selector-360-dp-200-menu.semantics.txt` |
| Corrected 360 dp, 200%, selected value | `selector-360-dp-200-claude.png` | `selector-360-dp-200-claude.semantics.txt` |
| Corrected 900 dp, 100%, docked drawer | `selector-900-dp-100-claude.png` | `selector-900-dp-100-claude.semantics.txt` |
| System font change and return | `lifecycle-360-dp-100-before.png`, `lifecycle-360-dp-200-after.png` | `lifecycle-device.log` and `lifecycle-360-dp-100-restored.semantics.txt` |

The probe's PNG immediately after restoring 100% duplicated the preceding 200% frame. It is excluded from the visual evidence. The probe asserted the restored activity's font scale, retained view model and selected source, and the restored semantics show Claude selected in the row.

These checks ran the real Android UI against synthetic projects, threads and transcript data. Compose semantics and touch input were exercised on the emulator. TalkBack, physical hardware and a live Guardian connection were outside this fixture.

## Validation

From `mobile/scout-android`:

```sh
./gradlew --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:testDebugUnitTest :app:lintDebug :app:assembleDebugAndroidTest
```

- Debug app and instrumentation APKs assembled. Unit tests passed, 132 tests across 26 suites, 0 failures, 0 errors, 0 skipped. Lint passed with 0 errors and 16 warnings outside the correction.
- Focused `ScoutConversationViewportTest` on API 35 passed at 360 dp/100%, 360 dp/200% and 900 dp/100%, with 3 tests per configuration, 9 passes total, 0 failures and 0 skipped. The existing transcript and composer test ran in every configuration.
- Baseline swipe and the separate Android system font-scale round-trip probe each passed on their final run. The first font-scale probe failure is preserved in `lifecycle-open-drawer-focus-failure.log`.
- `python3 scripts/design_system/generate_codexify_tokens.py --check`, `git diff --check` and `git diff --cached --check` passed. The change is limited to the drawer, localized strings, viewport instrumentation and this receipt.
