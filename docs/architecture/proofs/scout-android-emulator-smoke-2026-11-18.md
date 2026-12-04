# Scout Android emulator smoke test

**Device smoke PASS.** Tested campaign revision `5bc83181b8dc7868f2dc5304b928673c07c26bb1` on `codex/scout-android-campaign`. Android remains internal under ADR-069. The Beta gate remains **HOLD**.

## Artifact and environment

| Item | Observed value |
| --- | --- |
| APK | `mobile/scout-android/app/build/outputs/apk/debug/app-debug.apk` |
| APK SHA-256 | `220de9dfc0eea9ef9f3c199b59cb39bb1515c72fa3b1b1a048f135fd47c19676` |
| SDK | `/path/to/historical-workspace/tools/scout-android-qualification/sdk` |
| Emulator | 37.2.13, `scout-api35-proof`, ADB serial `emulator-5580` |
| System image | API 35, default, arm64-v8a, revision 2 |
| Android build | `Android/sdk_phone64_arm64/emu64a:15/AE3A.240806.019/12368160:userdebug/test-keys` |
| Display | 320 × 640 at 160 dpi, portrait and landscape |

The SDK emulator and image were installed in the isolated qualification directory under the already accepted Android SDK license. The first AVD creation attempt ran before image installation finished and could not resolve the image path. Creation succeeded after installation completed.

## Reproduction and observations

Using the SDK's `adb` against the isolated emulator:

```sh
adb -s emulator-5580 shell getprop sys.boot_completed
adb -s emulator-5580 install -r mobile/scout-android/app/build/outputs/apk/debug/app-debug.apk
adb -s emulator-5580 shell am start -W -n ai.resonantconstructs.codexify.scout/.MainActivity
adb -s emulator-5580 shell uiautomator dump /sdcard/scout-proof.xml
adb -s emulator-5580 shell input tap 85 198
adb -s emulator-5580 shell settings put system accelerometer_rotation 0
adb -s emulator-5580 shell settings put system user_rotation 1
adb -s emulator-5580 shell uiautomator dump /sdcard/scout-rotation.xml
adb -s emulator-5580 logcat -d -b events -s wm_on_create_called wm_on_destroy_called wm_on_resume_called
adb -s emulator-5580 shell input keyevent KEYCODE_BACK
adb -s emulator-5580 shell settings put system user_rotation 0
adb -s emulator-5580 shell input tap 109 260
adb -s emulator-5580 shell uiautomator dump /sdcard/scout-settings.xml
adb -s emulator-5580 logcat -d -b crash -v brief
```

- Boot completed and APK installation succeeded. Activity Manager reported `Status: ok` and `LaunchState: COLD`. The UI tree contained **Codexify Scout** and the disconnected development message.
- Spaces opened and showed its unavailable message. Rotation changed the UI hierarchy rotation to `1` and preserved the Spaces route. The Android events buffer reported destroy, create, and resume callbacks for `MainActivity` at 18:51:01.
- System Back returned to the foundation route. After restoring portrait, Connection settings opened with profile name and Guardian URL inputs and separate transport and authentication controls.
- The crash buffer was empty after the exercised journey. Package Manager listed only `android.permission.INTERNET` as a requested permission.

## Local credential Settings smoke

On the same installed APK and isolated emulator, Settings saved the `ScoutFixture` profile for `https://scout-fixture.invalid` with Custom transport and Local API key mode. With a dummy key, **Store key** returned **Key stored for this profile**. A path-only `adb shell run-as ai.resonantconstructs.codexify.scout ls -l no_backup/scout-credentials` showed one 56-byte mode-0600 record. The record was still present after `am force-stop` and a cold launch, and the foundation screen restored the saved profile. After **Remove key**, the credential directory was empty. The crash buffer was empty. The fixture never invoked **Test connection** and the key value was omitted from this receipt.

This exercised native storage and deletion through Settings. Decryption for transport, locked-device behavior, Guardian reachability, live authentication, conversation continuity, Mermaid rendering, and larger-screen journeys remain open.

## Rich transcript instrumentation

**PASS on API 35.** The application and instrumentation APKs were built from the test slice based on `406aeac6116d2257b07e9c5ffbf5596963d3bf1a`. The same emulator provided Android System WebView 124.0.6367.219. The test harness mounted the production transcript component in `MainActivity` with fixture content. It required no Guardian instance or credentials.

| Artifact | SHA-256 |
| --- | --- |
| `app/build/outputs/apk/debug/app-debug.apk` | `729636f9d94a0297690f35f33ed6228a2582c2257a9e4cb57c65a703bdae2b3a` |
| `app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk` | `e67a5f553185e9d465c6e74e65c0ba044ed9fabe6c09db95c618047d60a6dfb8` |

From `mobile/scout-android` using the isolated SDK and JDK:

```sh
./gradlew --no-daemon :app:assembleDebug :app:assembleDebugAndroidTest :app:testDebugUnitTest
adb -s emulator-5580 install -r app/build/outputs/apk/debug/app-debug.apk
adb -s emulator-5580 install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s emulator-5580 shell am instrument -w -r \
  -e class ai.resonantconstructs.codexify.scout.ScoutRichContentDeviceTest \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

- Native table cells and an OpenUI metric displayed alongside transcript prose. Encoded markers were visible in canonical source inspection.
- The Mermaid WebView signaled readiness and contained an SVG graph group. Its Android settings denied network, file and content loads. The diagram source action opened readable native text.
- An invalid diagram displayed the preview failure and kept its source readable. The crash buffer remained empty.
- The first run rendered the SVG and failed a test assertion that matched both the dialog text and the underlying Markdown. Restricting the assertion to the dialog resolved the test ambiguity. The final run reported `OK (3 tests)`. The JVM suite still reports 94 passing tests, and the application APK requests only INTERNET.

The device evidence covers fixture rendering and source inspection. Live Guardian receipt, deployed WebView coverage and widget execution remain open.

## Conversation viewport and text scaling

**PASS on API 35.** The viewport slice is based on `72c9fe11a26d67b81f2125cab1be06e8802162c3`. On the same arm64 emulator with density 160, the test mounted the production conversation screen in `MainActivity` with one in-memory thread and an assistant message. It checked single-pane or split-pane presentation, scrolled to the persisted-message fixture and typed an unsubmitted draft. It used a reserved `.invalid` endpoint and invoked no Guardian operations.

| Viewport in pixels | Font scale | Result |
| --- | --- | --- |
| 320×640 | 1.0 | Full suite passed, seven tests |
| 320×640 | 1.5 | Focused viewport test passed |
| 1280×800 | 1.0 | Focused viewport test passed |
| 1280×800 | 1.5 | Focused viewport test passed |

The first narrow run expected the assistant message to fit above the fold. After the test exercised scrolling, the enlarged-text run exposed a viewport crowded by fixed controls. The pane heading, refresh and status now scroll with the content while the composer stays separate. The first wide run matched both panes by the thread title. Scoping scrolling to the transcript resolved the ambiguity. A full-suite run immediately after restoring font scale failed the message visibility assertion. After the configuration settled, the focused and full runs both passed with the same artifacts.

```sh
./gradlew --no-daemon :app:assembleDebug :app:assembleDebugAndroidTest :app:testDebugUnitTest
adb -s emulator-5580 install -r app/build/outputs/apk/debug/app-debug.apk
adb -s emulator-5580 install -r -t app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s emulator-5580 shell wm size 1280x800
adb -s emulator-5580 shell settings put system font_scale 1.5
adb -s emulator-5580 shell am instrument -w \
  -e class ai.resonantconstructs.codexify.scout.ScoutConversationViewportTest \
  -e scout_layout wide -e scout_font_scale 1.5 \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
adb -s emulator-5580 shell wm size reset
adb -s emulator-5580 shell settings put system font_scale 1.0
adb -s emulator-5580 shell am instrument -w -e scout_layout compact -e scout_font_scale 1.0 \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

| Artifact | SHA-256 |
| --- | --- |
| `app/build/outputs/apk/debug/app-debug.apk` | `0b3a36c44d296a23ea92e7f6a7a22384910745c89af51db52ab50b5c7f4a4f50` |
| `app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk` | `574d6fc533f6b7be641f4145acb13c42d9532fd0044fbcf72baafcf1b69da355` |

The JVM suite passed all 126 tests. The canonical generator check passed. The application APK requested only INTERNET. The emulator returned to its 320×640 default and font scale 1.0 and showed no crash-buffer entries. Physical tablets, live Guardian and authenticated continuity remain unverified. Android remains internal and the Beta gate remains **HOLD**.

### Repeatability follow-up

With the system consistently at 320×640 and 1.0× text, three of five diagnostic runs failed before the assistant paragraph became visible. The semantics tree showed the selected message card inside the scrollable viewport. In two failed runs the content container still had zero size, and in the third the paragraph appeared between the assertion and the diagnostic dump. Assistant Markdown formatting runs on `Dispatchers.Default` after lazy composition.

The viewport test now waits up to five seconds for the **actual paragraph to be displayed** following the same key-based scroll. No production layout changed in this follow-up. On API 35, five consecutive full-suite runs passed all seven tests at 320×640 with font scale 1.0. The focused test also passed at 320×640 with font scale 1.5 and at 1280×800 with font scales 1.0 and 1.5. The emulator returned to 320×640 and 1.0.

The application APK SHA-256 was `4dc3444845d26fa52ce3b30f2756a6ed79f2832cfc63f9bf50327b2eed328f5c` and the instrumentation APK SHA-256 was `534973b4de769e3d721672ae3d8e77c337b5a839d7c231f3cecdca3376333088`. Both APKs assembled, the JVM suite remained at 128 passing tests, and the token check passed.

## Widget focus and playback continuity

**PASS on API 35.** This slice starts at `4106a5cd2ebc99a4fa276b71bc5e748ca61ff60a`. The added test launched a local sandbox fixture through the production transcript action, expanded it, returned to fit, and closed it. It measured the mounted WebView, confirmed a larger viewport followed by its original size, and observed the same WebView instance throughout. A JavaScript counter inside the opaque iframe advanced from one to three across both transitions. The test-only message exchange confirmed the iframe's opaque origin. Native mute stayed on, and closing removed the WebView. The shared dialog also serves saved revisions from Library.

The full API 35 suite passed all eight tests at 320×640 with font scale 1.0. The focused widget case also passed at 320×640 with scale 1.5 and at 1280×800 with scales 1.0 and 1.5. The emulator was restored to 320×640 at scale 1.0 and its crash buffer was empty.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
adb -s emulator-5580 install -r app/build/outputs/apk/debug/app-debug.apk
adb -s emulator-5580 install -r -t app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s emulator-5580 shell am instrument -w -e scout_layout compact -e scout_font_scale 1.0 \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
adb -s emulator-5580 shell am instrument -w \
  -e class 'ai.resonantconstructs.codexify.scout.ScoutRichContentDeviceTest#widgetFocusResizesTheSamePlaybackAndPreservesFrameState' \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

| Artifact | SHA-256 |
| --- | --- |
| `app/build/outputs/apk/debug/app-debug.apk` | `ceb1f4fffc1d8eb8125b2244b76edfbb12a9d89cce1ca17efc9be3cebf28006d` |
| `app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk` | `ade70e666a61439c9a5149631cfb553aaacca4693cbeebdb7c61b02c94a79c0b` |

All 128 JVM tests passed. The canonical token check passed and the app requested only INTERNET. The widget dialog retains its local, explicit-launch behavior. The fixture did not use Guardian or a saved account. Inline widget playback, thumbnail previews, physical audio and live saved-revision journeys remain outside this proof.

## Hosted credential custody on Android

**PASS on API 35.** Starting at `bbaea25581601111405491eed7b370da2a09c9f1`, an instrumentation test used the app's real credential vault with fresh fixture profile UUIDs and dummy values. It wrote separate backup-excluded ciphertext files for Guardian and Access and reopened both through AndroidKeyStore. The key exposed no encoded bytes. Copies of the dummy ciphertext placed in a different profile's slot or the other credential class's slot failed to decode. Reads in a mismatched origin did not return the credential.

The local request policy prepared the two distinct hosted headers from the reopened values. It refused preparation after the Guardian session was removed while Access remained. Conditional Access renewal and revocation preserved the replacement grant and cleaned up independently. The test removed its own fixture files. It performed no network requests and used no real account, live Access grant or locked-device scenario.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
adb -s emulator-5580 install -r -t app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s emulator-5580 shell am instrument -w \
  -e class ai.resonantconstructs.codexify.scout.ScoutHostedCustodyDeviceTest \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
adb -s emulator-5580 shell am instrument -w -e scout_layout compact -e scout_font_scale 1.0 \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

The focused test and all nine API 35 instrumentation tests passed. Both APKs assembled, the canonical token check passed, and all 128 JVM tests passed. Application SHA-256 is `ceb1f4fffc1d8eb8125b2244b76edfbb12a9d89cce1ca17efc9be3cebf28006d`. Instrumentation APK SHA-256 is `ab4a4676d217274041447e04f5c708216b195ff9f8fdfda430fd4804e3b4c536`. The app requests only INTERNET. The evidence establishes fixture custody and local selection on the emulator. Hosted sign-in, server authorization, locked-device behavior and hardware-backed storage remain unverified.

## Static saved-widget thumbnails

**PASS on API 35.** From `9407a2bd153a845f585b8831309d0bd954314418`, Library now reads the exact current revision for each visible saved-widget card using its existing account-scoped client. The card retains only a bounded in-memory bitmap. A two-slot queue covers reads and rendering, and interactive playback has its own explicit launch action.

The initial script-disabled nested document returned a visual-ready callback and produced uniformly blank snapshots, including after retries. The thumbnail now uses an HTTP-CSP-sandboxed main document served by the same local-only WebView client. Its document denies scripts, media and network, and the WebView keeps JavaScript disabled. The interactive iframe path stays separate. [Android WebView visual-state API](https://developer.android.com/reference/android/webkit/WebView#postVisualStateCallback(long,%20android.webkit.WebView.VisualStateCallback))

The emulator fixture verified that a hidden card acquired no renderer, the displayed bitmap contained the intended green CSS region, inline script and the separate script field produced no red region, and the WebView was released with its slot returned. The Kotlin test verifies the thumbnail document preserves HTML and CSS and excludes the executable field. The authenticated Library data read was not exercised on the emulator.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
adb -s emulator-5580 install -r app/build/outputs/apk/debug/app-debug.apk
adb -s emulator-5580 install -r -t app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s emulator-5580 shell am instrument -w \
  -e class 'ai.resonantconstructs.codexify.scout.ScoutRichContentDeviceTest#savedWidgetThumbnailRendersAnInertBitmapAndReleasesItsWebView' \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
adb -s emulator-5580 shell am instrument -w -e scout_layout compact -e scout_font_scale 1.0 \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

Both APKs assembled. The focused case and all ten emulator tests passed, as did 129 JVM tests and the canonical token check. The app requested only INTERNET. Application SHA-256 is `c71682dc24e12f68cf6e29fdfef1d424c71751ac111e69f463ceddeadd6582f7`. Instrumentation APK SHA-256 is `4e85219efd056ecf63cf32daceb27683d629a2e9d44a553ca4bdd271a90a78a0`. The crash buffer was empty. Other WebView providers, live saved revisions and hosted Guardian authentication remain unverified.

## Widget audio focus

**Native focus handling PASS on API 35.** From `5bb1757087e83b49c26d2938c5277d2483d8ebf3`, a widget asks Android for foreground audio focus on explicit opt-in. A negative focus change immediately remutes the WebView and releases the opt-in. A noisy-output notification and lifecycle pause use the same muting path. Focus denial, delayed focus and focus regain leave sound off. [Android audio focus](https://developer.android.com/media/optimize/audio-focus) · [Output changes](https://developer.android.com/media/platform/output)

The focused emulator test requested competing Android audio focus, observed native WebView mute and verified that the sound stayed muted after the competing request ended. A fresh explicit opt-in acquired focus again. The existing fixture also rechecked the Activity pause path. A separate experimental attempt with a trusted-input Web Audio tone timed out before the browser signaled playback. The headless emulator showed a white widget panel while its fixture button was present in the accessibility hierarchy. The focus test retains the native callback assertions. Audible output, physical route removal and interactive content painting remain unverified by this run.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
adb -s emulator-5580 shell am instrument -w \
  -e class 'ai.resonantconstructs.codexify.scout.ScoutRichContentDeviceTest#androidAudioFocusLossRemutesWidgetUntilTheNextExplicitOptIn' \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
adb -s emulator-5580 shell am instrument -w -e scout_layout compact -e scout_font_scale 1.0 \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

Both APKs assembled, and 129 JVM tests, 11 emulator tests and the canonical generator check passed. The app requests only INTERNET. Application SHA-256 is `75902946460e1b69b46516b8eefaddb0e7d6235462b0d28f1cd1660acb801906`. Instrumentation APK SHA-256 is `7c15ba30366dfa2ddf479663c1ff1c06381e73a273c97a74e22d64aef0c03557`.

## Interactive widget pixels and trusted input

**PASS on two API 35 emulator instances.** Starting at `e3af899a6509dd951b362dbeb7a36e4d338997e6`, the blank panel reproduced on the primary renderer and an independently booted AVD using `-gpu swiftshader -feature -Vulkan`. The alternate instance used the same installed image and separate device data. A software layer and a viewport-CSS change also failed. The diagnostic found a 256×220 native WebView with a 256×0 iframe. Android WebView's wrap-content height handling can force the layout viewport to zero. Scout now uses explicit match-parent native layout parameters within the bounded Compose viewport. The iframe then measured 256×220, using the original HTML and sandbox policy. [Chromium WebView layout sizing](https://chromium.googlesource.com/chromium/src/%2B/HEAD/android_webview/java/src/org/chromium/android_webview/AwLayoutSizer.java)

A local fixture verified the actual green control pixels on the screen, enabled sound explicitly, and sent a real Android tap to the control. The opaque child acknowledged the trusted click and reported a running Web Audio context that started a short fixture oscillator. Both emulators ran with host audio disabled. Physical audibility and hardware output-route changes remain unverified.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
adb -s emulator-5580 shell am instrument -w \
  -e class 'ai.resonantconstructs.codexify.scout.ScoutRichContentDeviceTest#widgetPaintsItsControlAndStartsAudioFromATrustedAndroidTap' \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
adb -s emulator-5580 shell am instrument -w -e scout_layout compact -e scout_font_scale 1.0 \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

The focused test and all 12 instrumentation tests passed on both `emulator-5580` and `emulator-5582` at 320×640, density 160 and font scale 1.0. Both APKs assembled, 129 JVM tests passed and the canonical token check passed. The app requests only INTERNET. Application SHA-256 is `6c1854cf2fd08f1865846836ace5c9d483ed54b88018ec708bcf4054a6d9c0ec`. Instrumentation APK SHA-256 is `3c81736a7085da78b9d72f90abf9efe2f2796fb42328a678277ff6f9db492bbd`. The alternate device was restored and stopped after validation. Live Guardian and the Beta gate remain outside this proof.

## Inline widget playback and focus

**PASS on API 35.** From `c5de688a07d4868dcb8504d4c630097b5dc84bf9`, **Open** starts a transcript widget inline. **Focus widget** moves the current WebView into the fit and expanded presentation. **Return to conversation** restores it to the measured inline slot. Closing the widget or stopping the Activity releases the renderer and audio focus. The Saved Widget caller still uses its separate explicit-launch dialog. [Android WebView lifecycle API](https://developer.android.com/reference/android/webkit/WebView.html)

The fixture saw no WebView before Open. The same WebView and its opaque iframe counter survived inline, focus, expansion, fit and return. The original inline size was restored, and closing removed the player. A distinct fixture mounted the saved-widget dialog and verified renderer disposal when the Activity stopped. The trusted-input and audio-focus regression cases also passed with the inline launch.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
adb -s emulator-5580 shell am instrument -w -e scout_layout compact -e scout_font_scale 1.0 \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
adb -s emulator-5580 shell am instrument -w \
  -e class 'ai.resonantconstructs.codexify.scout.ScoutRichContentDeviceTest#inlineWidgetPreservesPlaybackThroughFocusAndReturn' \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

Both APKs assembled, 129 JVM tests and all 13 instrumentation tests passed, and the token check passed. The focused transfer test also passed at 320×640 with scale 1.5 and at 1280×800 with scales 1.0 and 1.5. Emulator size and font scale were restored and the crash buffer was empty. The app requests only INTERNET. Application SHA-256 is `de5b972b64d37603a0ab7b932c1735679420b167f9eafd6f811a87ce68af118f`. Instrumentation APK SHA-256 is `9da3c4cfb3607a6bc325666b591470247eac3b02a44787fb6f7587a849308726`. The run used local content. Live saved revisions, physical audio and hosted authentication remain unverified.

## Conversation reconnect over fixture TLS

**PASS on API 35 with a loopback fixture.** From `944d3bec5539e9e52a35aabb5ceb1f8b664f0406`, the instrumentation test mounted the production Compose conversation screen and browser in `MainActivity`. It used Android Keystore for a dummy account selector and a server bound to `127.0.0.1` with a test-only certificate and trust configuration. The fixture checked the exact routes and request bodies, required the scoped Bearer header, and rejected the key and hosted-session headers. The regular app constructor retains its default trust and transport behavior.

- Scout opened the fixture thread and saved one user message without creating a completion. It then sent one separate completion with a generated turn ID. The fixture recorded the turn and disconnected before sending a response.
- Scout held the uncertain turn ID in the Android journal. The test discarded its original ViewModel and recreated the Activity, then reopened the thread with a fresh browser. The browser recovered the same task ID and opened the exact task-event stream once.
- The fixture returned stream progress and a terminal receipt while withholding the assistant row. Scout kept the journal and showed no saved reply or transient stream text. After the fixture exposed the correlated assistant row, Scout displayed it and cleared the journal. The run observed one message write, one completion write, one event stream, and zero unexpected requests. Cleanup removed the fixture credential.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
adb -s emulator-5580 install -r app/build/outputs/apk/debug/app-debug.apk
adb -s emulator-5580 install -r -t app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s emulator-5580 shell am instrument -w \
  -e class ai.resonantconstructs.codexify.scout.ScoutConversationContinuityDeviceTest \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
adb -s emulator-5580 shell am instrument -w -e scout_layout compact -e scout_font_scale 1.0 \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

The focused case and all 14 instrumentation tests passed. Both APKs assembled, 129 JVM tests passed, and the canonical token and permission checks passed. The app requests only INTERNET. Application SHA-256 is `787aab07b1607656c687cb5440d4cc8712e030f9d1b8e4b54ac2499119fa73ab`. Instrumentation APK SHA-256 is `9ab4522eab2c6335fc6d3a7c4f553652a8f3914e367cb0f7377c5409cdc3c269`. The emulator crash buffer was empty. Actual process death and live Guardian authentication, authorization and persistence remain unverified. [Live qualification plan](scout-android-live-qualification-plan.md)


## Review and discard after an unconfirmed message save

From `993848b92a127e6e13a64fac4a59f1d46ccc8278`, two new API 35 cases used the scoped loopback TLS fixture to drop the first message-save response.

- In an existing thread, **Send** produced an unconfirmed save. Scout blocked editing and completion. **Refresh transcript** read Guardian’s transcript route and displayed the fixture’s saved user row while the draft remained unconfirmed. Cancel preserved the hold. Confirming **Discard held draft** cleared the local composer and left the transcript row visible.
- For a new conversation, **Review conversations** issued a fresh read of the conversation list. Returning to the new-conversation composer retained the same held draft. Confirming discard restored an empty composer.
- Each case recorded one message write, zero completion writes and zero unexpected requests. An additional JVM test checked that discard applies only to the exact current held turn and that stale callbacks cannot affect its replacement.

The first instrumented build identified a missing Compose matcher import in the test. Adding the import resolved the compilation error. Both APK builds and the JVM and instrumentation suites used the commands in [Conversation reconnect over fixture TLS](#conversation-reconnect-over-fixture-tls).

Both APKs assembled, 130 JVM tests passed, and the focused class passed all three tests. The full suite passed all 16 tests on `emulator-5580` at 320×640 and font scale 1.0. The token generator check passed and the APK requests only INTERNET. Application SHA-256 is `c79e35f3c8a8018f8265f88271199421c348fd5cd565771fdc652d4ebddfa8b0`. Instrumentation APK SHA-256 is `1019e8bb30ba2db49e3d119cb72356afeecbd0a2bff1ece211c8732a69193fb5`.

The hold is in memory and survives navigation in the same connection and thread scope. Attribution of a first-message write after lost acknowledgment and process death remains unproven. No live Guardian was involved. [Live qualification plan](scout-android-live-qualification-plan.md)

## Reply recovery after Android process death

**PASS on API 35 with loopback TLS.** Starting from `8adb7e1e1b860d1e4fb31eab881debae1a4a290c`, the host fixture kept its state while ADB terminated Scout. ADB forwarded a fresh emulator loopback port to a host loopback listener. An ephemeral certificate was trusted only by the instrumentation transport. The fixture required the scoped dummy account Bearer selector and refused the local-key and hosted-session headers.

1. The first instrumentation session opened the production conversation screen, saved one user message, and requested a reply. The fixture recorded acceptance and dropped the completion response. Scout displayed uncertainty and the test verified the durable journal held the exact fixture turn with no task ID.
2. The host verified the first PID was alive before running `am force-stop` and verified the package had no process afterward. A second instrumentation session ran under a different PID. It opened the existing Android Keystore session and journal without creating either record again.
3. The fresh process reopened the same thread. It recovered the task from the scoped receipt, observed its event stream, displayed the persisted correlated assistant row and cleared the journal. Each of three standalone runs observed one message write, one completion, one task stream, one persisted readback and no unexpected requests. The final run moved from PID 18520 to 18587, preserving turn `d7f8c61f-1ad4-4c41-b90d-09f9269f409f` and task `00000000-0000-0000-0000-000000000051`. Cleanup verified both fixture records were absent and removed the ADB reverse mapping.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
python3 -B tools/qualify_cold_process.py --adb "$ANDROID_HOME/platform-tools/adb" --serial emulator-5580
adb -s emulator-5580 shell am instrument -w -e scout_layout compact -e scout_font_scale 1.0 \
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

The first standalone attempt timed out waiting for the saved-message receipt. The fixture now declares connection closure on every HTTP response. The repeat runs above used that correction. Both APKs assembled and 130 JVM tests passed. The full API 35 suite passed its 16 ordinary tests. JUnit counted 17 entries because it skipped the host-driven case without an explicit phase. Token verification passed. The unchanged application APK requests only INTERNET and has SHA-256 `c79e35f3c8a8018f8265f88271199421c348fd5cd565771fdc652d4ebddfa8b0`. The instrumentation APK has SHA-256 `1ab7bd797c7da6a7831f67c32f14b9b9c40e29e40fce044bb224eb33707ba59b`. The emulator crash buffer was empty.

This exercises Android recovery of a completion locator after the first message has been acknowledged. A lost first-message acknowledgment still lacks a durable correlation identifier. Live Guardian authentication, authorization and persistence remain unverified. Beta remains **HOLD**. [Live qualification plan](scout-android-live-qualification-plan.md)
