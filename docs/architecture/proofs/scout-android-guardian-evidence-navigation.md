# Scout Android Guardian Feed and Thread Inspector navigation

**PASS on the API 35 emulator against isolated Guardian.**

The Android baseline was `0814d8cc1476d6d344789ca9e28bb842efca34df`. The Android journey uses the [isolated Guardian worker run](scout-android-guardian-worker-loopback.md) on API 35. The account sessions come from Guardian's registration and login routes on the disposable server. PostgreSQL 15, Redis 7, the actual Guardian API and worker, and a deterministic loopback model supply the completed turn. The test uses the native navigation root and its ordinary screens with the selected profile supplied through in-memory settings. The emulator's saved endpoint file and platform trust configuration stay outside test custody.

## Transport wiring

Initial mounted runs opened the completed thread through Feed and then timed out waiting for the Inspector trace. A direct scoped request returned HTTP 200. Inspector was creating its own client with platform trust, so it now uses the browser's existing transport factory. Standard app construction still uses platform HTTPS. The next diagnostic confirmed that the compact transcript's Inspector control had been clipped below the viewport. The test scrolls the transcript to bring the control into view before tapping it.

## Device journey

1. From Home, account A opens **Guardian Feed**. Its clickable row has the completed task's exact ID, thread title, and `task.completed` status. Selecting it opens the same thread with its persisted assistant reply.
2. **Thread Inspector** reads the same task receipt and Guardian's retrieval trace. The fixture has no linked documents, and the screen shows the empty-document state.
3. The same root returns Home and switches to a second synthetic account at the same origin. That account's Feed loads successfully and displays **No recent task receipts.** The other account's task and title are absent. Guardian also returns HTTP 403 when the second account requests the first account's trace.
4. The host rechecks one user row, one assistant row, one accepted completion attempt and a single model request. The test clears its fixture sessions and the runner removes its reverse mapping and disposable services.

## Observed result

On `emulator-5580`, the Feed row and Inspector both showed task `de08fd83-6dc4-479f-bc5d-70ee774b3768` for scratch thread `1`. Guardian classified retrieval trace as available and did not return a structured `retrieval_provenance` object for this turn. The Inspector showed **Trace available** and the empty linked-document state. Account B received HTTP 403 for the trace. PostgreSQL retained user row `1`, assistant row `2`, and their one completion attempt.

## Reproduction

From the repository root, run `python3 scripts/design_system/generate_codexify_tokens.py --check`. With the recorded Android toolchain selected, run the rest from `mobile/scout-android`.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
python3 -B tools/qualify_guardian_worker.py \\
  --python /path/to/historical-workspace/Codexify-main/.venv/bin/python \\
  --adb "$ANDROID_HOME/platform-tools/adb" --serial emulator-5580 --inspect
adb -s emulator-5580 shell am instrument -w -r -e scout_layout compact -e scout_font_scale 1.0 \\
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

Both APKs assembled and 130 JVM tests passed. The regular API 35 suite passed 16 cases and skipped four host-driven cases. The targeted worker and Inspector phases passed in the standalone run. The canonical token and Git diff checks passed. The application requested only INTERNET and the emulator crash buffer was empty. Application SHA-256 is `dbae28c51819efcd57573bf9039df82f785f5d0b0a1b10da9e4836e596512f04`. Instrumentation APK SHA-256 is `54a9ab836b669fc494499c0a15212016855f4cd1068c56691e79153814a6d8c6`.

The navigation proof covers the Inspector's empty linked-document state, a completed task receipt, and a returned trace in the isolated environment. Linked-document detail, Library artifacts, hosted sessions and hardware execution have separate evidence requirements. Guardian retains authority for all records and access decisions. ADR-003, ADR-051, ADR-069 and ADR-091/092 retain their existing boundaries. Beta remains **HOLD**.
