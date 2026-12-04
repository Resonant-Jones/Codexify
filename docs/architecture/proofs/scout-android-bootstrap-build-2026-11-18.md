# Scout Android bootstrap build qualification · 2026-11-18

**BUILD PASS.** The original Kotlin/Compose candidate compiled, produced a signed debug APK, and passed its two JVM unit tests without a source or configuration repair. **DEVICE LAUNCH UNVERIFIED.** Android remains internal development. The Beta release gate is **HOLD**.

## Source and environment

- Verified the source worktree at `/path/to/historical-workspace/codexify-scout-android-bootstrap` was clean on `codex/scout-android-bootstrap`. Its HEAD was `c042e784e2836ee286880b33081d3c611c1530e7` and its direct parent was the token adapter commit `22cb31cf779f58e3da47e7b580054dbf0756a1a8`.
- Created `codex/scout-android-build-qualification` from that exact HEAD at `/path/to/historical-workspace/codexify-scout-android-build-qualification`. The application inputs at build time were identical to the source candidate.
- Host was macOS 27.2.1 (26B131), arm64. The initial host inventory found no registered Java runtime or usable Android SDK. Installed Eclipse Temurin 17.0.21+9 for macOS aarch64 from Adoptium after verifying the archive SHA-256. The project wrapper downloaded Gradle 8.9 with its pinned checksum.
- Installed Google's command-line tools 13.0 and used SDK Manager to install Platform 35 revision 2, Build Tools 34.0.0 and Platform Tools 37.0.1. The operator explicitly accepted the Android SDK License Agreement for this installation. ADB initialized its standard user directory to enumerate devices.
- Project configuration selected Android Gradle Plugin 8.7.3, Kotlin Android and Compose compiler plugins 2.1.20, Compose BOM 2024.12.01, compile/target SDK 35 and minimum SDK 23.

The toolchain and caches are outside Git. To select this installation in a shell:

```sh
toolchain=/path/to/historical-workspace/tools/scout-android-qualification
export JAVA_HOME="$toolchain/jdk-17.0.21+9/Contents/Home"
export ANDROID_HOME="$toolchain/sdk"
export ANDROID_USER_HOME="$toolchain/android-user"
export GRADLE_USER_HOME="$toolchain/gradle"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$PATH"
```

## Build and test evidence

From the qualification worktree root, `python3 scripts/design_system/generate_codexify_tokens.py --check` exited 0. Git reported no diff for the registry or generated Kotlin, Swift and TypeScript adapters.

| Command from `mobile/scout-android` | Observed result |
| --- | --- |
| `./gradlew --no-daemon :app:assembleDebug` | Exit 0 in 2m 55s. All 35 actionable tasks executed, including Kotlin compilation, dexing, debug signing validation and APK packaging. |
| `./gradlew --no-daemon :app:testDebugUnitTest` | Exit 0 in 18s. The test compiler and test runner executed. JUnit XML reported 2 tests, 0 failures, 0 errors and 0 skipped. |

Compiler outputs under `app/build/tmp/kotlin-classes/debug` include `CodexifyDesignTokens.class`, `ScoutTokenThemeKt.class`, `ScoutFoundationScreenKt.class` and `MainActivity.class`. The APK DEX files contain the adapter and launcher type descriptors.

The tests were `colorBridgePreservesSrgbChannelsAndAlpha` and `canvasUsesSemanticGeometryAndColors`. Local evidence includes `app/build/test-results/testDebugUnitTest/TEST-ai.resonantconstructs.codexify.scout.ScoutTokenThemeTest.xml` and the console logs `assemble-first.log` and `test.log` under the toolchain directory above.

The initial sandboxed ADB enumeration could not initialize its user directory. Enumeration succeeded with user-directory access. Gradle reported unavailable filesystem watching and metrics initialization, and packaged the AndroidX graphics path library with symbols. Neither Gradle command failed.

## Debug APK inspection

- File relative to the Android project: `app/build/outputs/apk/debug/app-debug.apk`, 8,787,625 bytes. SHA-256 for this signed artifact: `150832c473306f2e4be0800c74350d69fb6a3b2e94aa524a1524fc0bb577ddcb`.
- Build Tools 34.0.0 `aapt dump badging` reported application ID `ai.resonantconstructs.codexify.scout`, label `Codexify Scout`, launcher `ai.resonantconstructs.codexify.scout.MainActivity`, version 0.1 (1), minimum SDK 23 and target SDK 35. `apksigner verify --verbose` verified the debug APK with v1 and v2 signatures.
- `aapt dump permissions` reported only the package name. The packaged APK requests **zero permissions**. The merged manifest at `app/build/intermediates/merged_manifests/debug/processDebugManifest/AndroidManifest.xml` also contained no permission requests. Its exported AndroidX profile installer receiver requires its **caller** to hold `android.permission.DUMP`.
- Inspected all 146 archive entries for credential-bearing filenames and scanned decompressed content for private-key headers and common AWS, GitHub, OpenAI and Google API key signatures. No matches were found. This is a bounded static inspection. The debug signing keystore stayed outside the repository and APK.

To repeat the artifact checks from the Android project:

```sh
apk=app/build/outputs/apk/debug/app-debug.apk
shasum -a 256 "$apk"
"$ANDROID_HOME/build-tools/34.0.0/aapt" dump badging "$apk"
"$ANDROID_HOME/build-tools/34.0.0/aapt" dump permissions "$apk"
"$ANDROID_HOME/build-tools/34.0.0/apksigner" verify --verbose "$apk"
```

## Device and architecture boundary

`adb devices -l` succeeded with an empty list. No installed emulator or configured AVD was found. Installation, title and message rendering, startup stability, rotation and Activity recreation remain unverified.

This receipt qualifies the debug build and focused JVM tests at the named revision. The canonical design registry remains the value source and Guardian retains durable state and authorization. The qualification adds no client behavior or ADR. Authentication, connectivity and Beta support remain outside this proof under ADR-051 and ADR-069.
