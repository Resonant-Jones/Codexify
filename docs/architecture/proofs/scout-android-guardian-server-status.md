# Scout Android Server Status against Guardian

**PASS on the API 35 emulator against isolated Guardian.**

The Android baseline was `44ea4b7d3bf4fb909876cd22b3424629415b569d`. The test uses the [isolated Guardian worker runtime](scout-android-guardian-worker-loopback.md), including PostgreSQL 15, Redis 7, loopback TLS and a deterministic model endpoint. It enters **Server status** through Scout's native Home screen using the synthetic account session from the worker journey. The routed screen takes the app's usual HTTPS transport factory. Standard launches use platform HTTPS.

## Device journey

1. With the local model advertised, the screen shows Guardian core reachability, model health `ok`, the configured model, and its real catalog entry. The transport observes the three canonical diagnostic paths and the selected account Bearer selector.
2. The host replaces the configured model in both local inventory responses with a different model ID. In the same Activity, **Refresh** displays model health `down` and the no-model-path message while Guardian remains reachable.
3. The host restores the inventory. **Refresh** returns model health to `ok` and displays the catalog again.
4. The test selects a distinct profile UUID for the same origin without a stored session. All three sections show credential guidance. The prior core and catalog readings disappear. The network interceptor sees no request for that profile.

The host verifies that the one pre-existing conversation, completion attempt and provider request are still the only ones in the fixture before removing the temporary credentials, loopback mapping and services.

## Observed result

On `emulator-5580`, the core reachability text survived both refreshes. Guardian reported model health `ok`, then `down`, then `ok` after restoration. The healthy catalog displayed **Scout Fixture**. All three panels refused the second profile without a session, and the transport request count stayed unchanged. PostgreSQL retained exactly the fixture's user and assistant messages and one accepted completion attempt. The model saw one inference request before diagnostics began.

## Test corrections

The initial test expected the raw model ID in the catalog. Guardian returned the display label **Scout Fixture** for `scout-fixture`, which the current check reads from the catalog response. A second run used an empty inventory. Guardian's discovery fallback retained the configured model for that response shape. The fixture now advertises a different model, which exercises Guardian's explicit missing-configured-model result.

## Reproduction

From the repository root, run `python3 scripts/design_system/generate_codexify_tokens.py --check`. With the recorded Android build toolchain selected, run the rest from `mobile/scout-android`.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
python3 -B tools/qualify_guardian_worker.py \\
  --python /path/to/historical-workspace/Codexify-main/.venv/bin/python \\
  --adb "$ANDROID_HOME/platform-tools/adb" --serial emulator-5580 --status
adb -s emulator-5580 shell am instrument -w -r -e scout_layout compact -e scout_font_scale 1.0 \\
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

Both APKs assembled and 130 JVM tests passed. The regular API 35 suite passed 16 cases and skipped seven host-driven cases. The targeted worker and diagnostics journey passed. The canonical token and Git diff checks passed. The application requests only INTERNET. Application SHA-256 is `138437e6eb71d39a124367f863b43cf856664ccda33d4c959b73c47d01f9ccee`. Instrumentation APK SHA-256 is `478b26d8957b3b28f249616d25a6000f39ab56c75a16fcdaff725b1ef7fbb634`.

Guardian core health reports reachability. The dedicated LLM section reflects Guardian's model evidence, while account authorization remains scoped to the selected endpoint and credential. This slice preserves the Scout/Vault contract and ADR-051, ADR-069 and ADR-091/092. Beta remains **HOLD**.
