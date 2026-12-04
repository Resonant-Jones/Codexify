# Guardian Android visual comparison

The comparison covers the Guardian workspace, Threads and Projects drawer, and message composer. The reviewed SwiftUI reference is at `c0602606a653d5f2b63abed43aa8c1c5bedb6b31`. The commit carrying this report records the Android presentation source. [SwiftUI references and provenance](README.md) · [Visual contract](SCOUT_ANDROID_VISUAL_CONTRACT.md)

## Emulator captures

Full-screen PNGs were captured with Android UI Automation on the dedicated ARM64 Android 15 API 35 emulator. Each configuration ran the same workspace interaction against synthetic projects, a thread and a two-message Guardian response fixture. All four configurations passed and yielded 24 captures. The PNGs, the two comparison sheets and their SHA-256 manifest are stored locally in `scout-android-guardian-workspace-evidence`. The repo contains the report and implementation.

| Capture prefix | Resolution and density | Appearance |
| --- | --- | --- |
| `compact` | 900 × 1960 at 400 dpi, 360 dp wide | Dark, font scale 1.0, ember fixture accent `#DE351B` |
| `light` | 900 × 1960 at 400 dpi, 360 dp wide | Light, font scale 1.0, indigo fixture accent `#3459BA` |
| `wide` | 1800 × 1200 at 320 dpi, 900 dp wide | Dark, font scale 1.0, ember fixture accent |
| `large` | 900 × 1960 at 400 dpi, 360 dp wide | Dark, font scale 2.0, ember fixture accent |

The values in the matrix are test inputs to the existing accent interface. The app default remains token-derived.

## Side-by-side findings

| Reference | Android evidence | Matches and Android differences |
| --- | --- | --- |
| 01, empty Guardian | `compact-guardian-empty.png`, `compact-guardian-keyboard.png` | The accent washes into a neutral canvas. Small floating controls flank the top, the invitation sits in the usable middle, and project and message controls are anchored at the foot. The composer moves above the Android IME. The invitation re-centers in the remaining space or yields when a full heading line cannot fit. Android supplies the keyboard, navigation bar and inset sizes. |
| 02, Threads | `compact-drawer-threads.png` | The leading drawer covers most of the phone. The conversation remains visible behind the scrim at the trailing edge. Threads and Projects use a segmented control, with search, project and source controls above the rows. Source names can scroll horizontally, and selection has an outline and accessibility semantics. |
| 03, Projects composition | `compact-drawer-projects.png` | The selected project uses a continuous accent-filled row and a checkmark. Search and the create action are distinct. The private source is represented here by its tracked layout description and digest. |
| 04, expanded routes | `compact-drawer-destinations.png` | Opening the Codexify header reveals the route group and separated Connection settings while the thread controls remain below. Android uses labeled destinations and a dedicated close affordance. |
| SwiftUI transcript source | `compact-guardian-transcript.png` | The thread title is centered in a compact capsule. User messages have outlined trailing bubbles. Guardian replies sit on the canvas. Inspector and rename sit beside overflow in the top controls. Existing Android source and rich-content actions remain in the transcript. |
| Responsive and accessibility comparison | `wide-guardian-transcript.png`, `large-guardian-keyboard.png`, `large-drawer-projects.png`, `light-guardian-empty.png` | Wide layout docks the drawer beside the transcript. At 200% scale the invitation and draft wrap, with the composer above the Android keyboard. The light canvas uses a lower accent wash, with darker text and opaque controls. Dark and light appearances use separate Material surface roles through the same token bridge. |

## Build and regression evidence

The isolated toolchain used Temurin 17.0.21+9, Gradle 8.9, Android Gradle Plugin 8.7.3, Kotlin 2.1.20, Compose BOM 2024.12.01 and Android SDK 35 on an arm64 macOS host.

- `./gradlew --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:assembleDebugAndroidTest :app:testDebugUnitTest :app:lintDebug` passed. The JVM suite ran 132 tests with zero failures or skips. Lint reported zero errors.
- The ordinary API 35 instrumented run discovered 36 cases. Twenty executed and passed. Sixteen skipped their cases because the ordinary invocation did not supply their dedicated fixtures. The executed tests covered the new shell, same-scope Activity recreation, transcript position on auxiliary return, pending-reply recovery, and the existing local widget and transcript rendering paths.
- A separate instrumented case restored the selected profile, project and draft after Activity recreation and after resizing the live emulator from 360 dp to 900 dp and back.
- `tools/qualify_cold_process.py` force-stopped Scout and recovered in a new PID against its scoped HTTPS fixture. The run observed one message request, one completion request, one task stream and one persisted readback.
- `tools/qualify_guardian_account.py` passed its transcript and `--document` cases against disposable Guardian and PostgreSQL. The transcript case verified account-scoped write and reopen with one persisted user message and zero completion attempts. The document case verified the protected Library and thread-inspector navigation.
- The `--management` case passed and PostgreSQL matched the project, renamed thread and original message to the correct account. The unmodified reference passed this case with its original fixture. Earlier candidate runs encountered intermittent read failures at different steps over the loopback relay. The final run used a fixture-only connection pool with no idle reuse. Application transport and request scoping are unchanged.
- Debug artifact `mobile/scout-android/app/build/outputs/apk/debug/app-debug.apk`. SHA-256 `a10729de63442fceb872600b29049186acf081d4cd9ce2339678f9e8d22d077f`.
- `python3 scripts/design_system/generate_codexify_tokens.py --check` passed. The generated Kotlin, Swift and TypeScript adapters match the source revision. The manifest change is limited to the existing Activity’s keyboard resize setting. The baseline and candidate APKs produce the same `aapt dump permissions` output.

## Runtime and architecture boundaries

The existing connection and credential scope still governs which project, draft, transcript and task Scout may display or modify. Guardian entry runs the existing project and thread reads for the selected saved connection. The composer calls the existing Guardian write, request and recovery paths. Message rendering and widget activation still use the existing transcript components. The shell uses the canonical Kotlin adapter and current accent preference. Companion routes keep their current layouts.

The dedicated AVD provides Android screenshot, IME and Compose interaction evidence. It has no TalkBack service. TalkBack navigation on a device and physical-device visual quality remain unverified. Visual comparisons used approved package assets or tracked layout descriptions. Local fixture images contain neutral test content.

No ADR changes apply to this presentation slice. Android remains internal development and Beta stays HOLD. Feed, Library, Spaces and Settings redesigns remain separate slices. This branch stays local pending resolution of the reference branch’s LFS history issue.
