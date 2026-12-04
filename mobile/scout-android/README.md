# Codexify Scout for Android

Scout is a native Kotlin and Jetpack Compose client for Guardian. Android is an internal development surface under ADR-069. The Beta gate remains **HOLD**.

## Open and build

Open `mobile/scout-android` in Android Studio Ladybug or another version supporting AGP 8.7. Select JDK 17 as the Gradle JDK. For shell builds, set `JAVA_HOME` and point `ANDROID_HOME` at an SDK with Platform 35, Build Tools 34.0.0 and Platform Tools.

| Tool or target | Version |
| --- | --- |
| JDK / JVM bytecode | 17 |
| Gradle wrapper / Android Gradle Plugin | 8.9 / 8.7.3 |
| Kotlin Android / Compose compiler plugin | 2.1.20 |
| Compose BOM | 2024.12.01, with UI and Foundation 1.7.6 and Material 3 1.3.1 |
| Activity Compose | 1.10.1 |
| AndroidX WebKit | 1.11.0 |
| compileSdk / targetSdk / minSdk | 35 / 35 / 23 |

Run the wrapper from `mobile/scout-android`.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest
```

The wrapper checks the Gradle distribution SHA-256 before use. First-time dependency resolution requires network access on the build machine. The debug APK is at `app/build/outputs/apk/debug/app-debug.apk`.

## Run and validate

Select the `app` configuration and an emulator or device in Android Studio. To install with ADB, set `scout_serial` to a device serial shown by `adb devices`.

```sh
adb -s "$scout_serial" install -r app/build/outputs/apk/debug/app-debug.apk
adb -s "$scout_serial" shell am start -W -n ai.resonantconstructs.codexify.scout/.MainActivity
```

Without a saved endpoint, Scout opens its disconnected development screen. API 35 proof covers launch and rotation, Settings, appearance preference, offline Guardian admission gating, compact and expanded conversation layouts at default and enlarged text, native transcript fixtures, Mermaid, WebView widget containment and mute controls, and local completion journal storage. The device receipts distinguish fixture behavior, unexercised hardware, and live Guardian authorization. [API 35 emulator evidence](../../docs/architecture/proofs/scout-android-emulator-smoke-2026-11-18.md) · [Android campaign record](SCOUT_ANDROID_CAMPAIGN.md)

Build and run the instrumentation suite on the chosen emulator.

```sh
./gradlew --no-daemon :app:assembleDebugAndroidTest
adb -s "$scout_serial" install -r -t app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s "$scout_serial" shell am instrument -w ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

## Connect to Guardian

Connection settings saves an HTTPS endpoint and explicit authentication mode. Personal nodes can use the local API-key mode selected by the operator. The optional key belongs to that profile and origin. Endpoint validation and health checks report configuration and reachability. [Scout endpoint contract](../../docs/architecture/scout-endpoint-configuration-contract.md) · [Android request-auth policy](../../docs/architecture/scout-android-endpoint-auth-policy.md)

For the fixed hosted composition, select **Use hosted Codexify**, save the profile, authorize hosted ingress in the system browser, and choose **Sign in to Guardian**. Continue from the canonical Guardian web login to Scout. **Check stored ingress** and **Check account session** report separate evidence. Guardian logout and hosted ingress revocation are separate actions. Android uses the existing public registration and keeps admission and account material in distinct scoped Android Keystore-backed records. Personal-node account-session provisioning has no Android entry point yet. The approved Preview run verified browser return, a protected thread read, a persisted reply after cold relaunch and Guardian logout with Access still valid. The run did not exercise live Access revocation. [Scout and Vault remote contract](../../docs/architecture/ios-scout-vault-remote-contract.md) · [Hosted qualification receipt](../../docs/architecture/proofs/scout-android-hosted-qualification-2026-11-19.md)

## Client behavior

Scout mounts Conversations, Guardian Feed, Library, Spaces and Server Status. Composing a turn uses separate Guardian message persistence, completion acceptance and task readback. Pending completion recovery carries only the original local locator and uses Guardian's receipts and persisted transcript for disposition. Process loss before a message receipt can still leave the write uncertain. Spaces displays its unavailable state.

Library can resolve exact saved-widget revisions under a Guardian account session. A widget starts after an explicit launch. Widget sound requires provider mute support and an explicit opt-in. Launcher shortcuts ask for device confirmation and keep results inside Scout. Guardian remains the authority for accounts, durable application data, task outcomes and widget eligibility. [Saved Widget contract](../../docs/architecture/saved-widget-contract.md)

## Design tokens

Run generation from the repository root with Python and `jsonschema`.

```sh
python3 scripts/design_system/generate_codexify_tokens.py
python3 scripts/design_system/generate_codexify_tokens.py --check
```

Edit canonical values in `design-system/codexify.tokens.json`. The generator updates the web, Swift and Kotlin adapters. Android compiles the checked-in Kotlin adapter and maps semantic roles to Compose. The local accent preference uses the generated default and adapts user-entered sRGB values for contrast. Scout iOS and Android are separate native clients sharing the same design and Guardian contracts. [Canonical token philosophy](../../docs/architecture/canonical-token-philosophy.md)

## Native visual translation references

The [SwiftUI-to-Android visual reference](design/reference/scout-ios-2026-11-19/README.md)
describes eleven private source captures. The images and their manifest are not
included in the public repository.
The [visual translation contract](design/reference/scout-ios-2026-11-19/SCOUT_ANDROID_VISUAL_CONTRACT.md)
defines layout and emulator comparison criteria. Android visual qualification is pending.

The first visual implementation slice is Guardian's workspace shell, Threads and
Projects drawer, and IME-aware composer. It reuses the existing Android conversation
state and configurable accent. Feed, Library, Spaces and Settings have separate
visual slices.

## Conversation-origin marks

The Threads drawer uses the canonical web Source-picker mapping from
`frontend/src/components/sidebar/sidebarPresentation.ts`: `codexify` is Codexify,
`openai` is ChatGPT, and `anthropic` is Claude. These identify **where a thread
originated**, not which model is currently selected to answer it. Unknown or absent
origins do not receive a guessed logo.

- `res/drawable-nodpi/scout_origin_codexify.png` is the byte-identical existing
  Source-picker badge, used temporarily until the replacement Codexify SVG is
  supplied and converted to an Android vector drawable.
- `res/drawable/scout_origin_openai.xml` is an Android VectorDrawable traced from
  the alpha silhouette of the web picker's 64x64 `openai-official.png`. It avoids
  upscaling that small raster; it is a trace, not an original vector master.
- `res/drawable-nodpi/scout_origin_anthropic.png` is byte-identical to the web
  picker's `anthropic/Rusty-Butthole.png` mark (renamed for Android resources).

OpenAI and Anthropic are monochrome and use Compose `LocalContentColor` tint so
they remain legible in both app themes and on the selected accent. The filled
Codexify badge is intentionally untinted. Source chips place the mark above the
visible label to retain the existing 48dp minimum hit target and the compact
four-choice row; the enlarged-text dropdown shows the same marks next to labels.
Thread rows show the same mark when the canonical origin is known, with an
accessible source description. To install the replacement Codexify SVG, convert
it to Android VectorDrawable XML using its real path data, remove the temporary
PNG, and reuse the resource name `scout_origin_codexify`.
