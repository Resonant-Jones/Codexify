# Scout Android saved-widget revisions against Guardian

**PASS on the API 35 emulator against isolated Guardian.**

The Android baseline was `75706bdf2fc459473bc11dc7d24ddd7647bd1a3a`. The test uses the [isolated Guardian worker](scout-android-guardian-worker-loopback.md) with PostgreSQL 15, Redis 7, and a deterministic loopback model. The model supplies two self-contained sandbox candidates in a single ordinary assistant reply. Guardian accepts the completion, persists the reply, and owns candidate validation and widget revisions. The Android save dialog's widget picker uses the browser's existing HTTPS transport factory. Standard app construction retains platform HTTPS.

## Device journey

1. The worker completes the owner’s request. Scout reopens the persisted conversation and saves the first candidate to Library. Guardian returns version 1.
2. From the second candidate, Scout selects the same widget with the displayed edit base **after version 1**. Guardian appends version 2. Android opens the widget from Library and launches both stored revisions, displaying their distinct control labels in the confined WebView.
3. A second account at the same origin sees an empty Saved Widgets list. Guardian returns HTTP 404 for both direct revision requests.
4. PostgreSQL independently checks the single widget owner, active revision pointer, both immutable artifact snapshots, their edit bases and source marker indices, and the exact accepted completion and assistant message that supplied them. The model receives one request and the transcript retains one user row and one assistant row.

## Observed result

On `emulator-5580`, Guardian stored widget `sw_3a1f44c600684a91bdb24ac20d07f00d` from assistant message `2` in scratch thread `1`. Both revisions reference the same accepted completion attempt. Revision 1 retains marker index `0` and has no edit base. Revision 2 retains marker index `1` and has edit base `1`. The active pointer is `2`. Both snapshots matched the fixture byte-for-byte for HTML and JavaScript, and Android displayed the respective control labels. Guardian returned 404 to the other account for each revision.

The initial test selected the transcript by a header that scrolled out of the compact viewport. The harness now addresses the scrollable transcript directly while navigating the candidate controls. Both runs used the same production auth, rendering and persistence paths.

## Reproduction

From the repository root, run `python3 scripts/design_system/generate_codexify_tokens.py --check`. With the recorded toolchain selected, run the rest from `mobile/scout-android`.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
python3 -B tools/qualify_guardian_worker.py \\
  --python /path/to/historical-workspace/Codexify-main/.venv/bin/python \\
  --adb "$ANDROID_HOME/platform-tools/adb" --serial emulator-5580 --widgets --inspect
adb -s emulator-5580 shell am instrument -w -r -e scout_layout compact -e scout_font_scale 1.0 \\
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

Both APKs assembled and 130 JVM tests passed. The regular API 35 suite passed 16 cases and skipped six host-driven cases. The worker, Feed, Inspector and saved-widget phases passed in the combined run. The separate plain-reply worker regression passed. The canonical token and Git diff checks passed. The application requests only INTERNET. Application SHA-256 is `1ab7b09400b0aa3cfdb2dbe61515090d99a9d9ea7d23f5f830b455dd15ced776`. Instrumentation APK SHA-256 is `6e1a7e245cd869f2b1f740724d155a955ed2b13913056c717a1cf11e882bf840`.

This slice preserves the Saved Widget Contract and ADR-102 along with the existing account and endpoint boundaries. The fixture validates isolated Guardian and Android rendering, with deterministic inference and synthetic accounts. Hosted sign-in, physical audio and external model execution have separate evidence requirements. Beta remains **HOLD**.
