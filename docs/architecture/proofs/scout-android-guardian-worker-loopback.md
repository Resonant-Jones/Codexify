# Scout Android reply continuity through the local Guardian worker

**PASS on the API 35 emulator against the isolated Guardian runtime.**

## Test boundary

The Android baseline was `6a2b037553f5b9cd4a7509547d8c696c869f7c16`. The evaluated Guardian and backend trees last changed at `de30137a7d1390e962394db8dd2c62b7e7a52e5c`. The [account transcript test](scout-android-guardian-account-loopback.md) supplies the disposable PostgreSQL 15, Redis 7, Guardian configuration, and emulator-only TLS trust. The normal Guardian chat worker ran from the same checkout and used the scratch database at Alembic head `e723ba9046cd`.

The test substitutes a deterministic OpenAI-compatible model endpoint on host loopback. Guardian still authenticates account and task requests, owns durable task and transcript state, runs the worker, and serves task events from Redis. The production Android composer, scoped HTTP transport, Android Keystore and reply journal remain in use. The test uses a synthetic account issued through the disposable server's normal registration and login routes. No deployed service, existing account or model credential is involved.

## Assertions

1. The emulator saved a user message in a new conversation and requested one reply. The Android screen showed **Guardian is writing a reply…** and the durable journal contained the accepted turn and task. The model had sent only its initial text, so Android showed no saved reply.
2. The host force-stopped only Scout and checked that PID exited. The test reopened the same profile, verified the existing session and journal, and reopened the thread in a different PID. It observed the same task's writing state again. The host checked PostgreSQL for zero assistant rows before releasing the remainder of the model stream.
3. Scout waited for Guardian's terminal receipt and displayed the matching assistant row. The journal cleared. An independent PostgreSQL query checked that the account owned the thread, both transcript rows and the one durable attempt, and that the attempt's completed message ID matched the row displayed in Scout. The model request carried the same task ID exactly once.

## Final correlation

On `emulator-5580`, Scout PID `19926` exited and PID `19992` observed the same task `df8b3e90-17df-4ab7-897e-a1fe1d7341ed` for turn `b299f4f8-3871-407c-8a61-1ac53ccb60d3`. Scratch PostgreSQL matched thread `1`, its single user row `1`, assistant row `2`, and one completed attempt. The model fixture recorded one streaming request for that task. The test removed its device session and journal, and the harness removed the reverse mapping and disposable services.

## Reproduction

From the repository root, run `python3 scripts/design_system/generate_codexify_tokens.py --check`. With the recorded toolchain selected, run the rest from `mobile/scout-android`.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
python3 -B tools/qualify_guardian_worker.py \\
  --python /path/to/historical-workspace/Codexify-main/.venv/bin/python \\
  --adb "$ANDROID_HOME/platform-tools/adb" --serial emulator-5580
adb -s emulator-5580 shell am instrument -w -r -e scout_layout compact -e scout_font_scale 1.0 \\
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
python3 -B tools/qualify_guardian_account.py \\
  --python /path/to/historical-workspace/Codexify-main/.venv/bin/python \\
  --adb "$ANDROID_HOME/platform-tools/adb" --serial emulator-5580
python3 -B tools/qualify_cold_process.py --adb "$ANDROID_HOME/platform-tools/adb" --serial emulator-5580
```

The first two runs reached recovery but the host harness was missing database arguments. The first failed while checking for an assistant row before release and again during device cleanup. The two identified fixture files were removed from the dedicated emulator. The second displayed the saved reply but failed before issuing the independent PostgreSQL query. Its fixture cleanup succeeded. Both harness errors were corrected before recording the final verdict.

Both APKs assembled and 130 JVM tests passed. The regular API 35 suite passed 16 tests and skipped three host-driven cases. The worker case, the account transcript case, and the earlier lost-acknowledgment fixture each passed in their standalone runs. The canonical token and Git diff checks passed. The emulator crash buffer was empty. The application APK requests only INTERNET and its SHA-256 remains `d59f161fcbe9104416736b3cab5261bfd21cdf535cd6d91643d7bb6a4d4474fb`. The instrumentation APK has SHA-256 `e51dded55a0ffafaf5ac3fda626946d819aca249c54c6311de93df129e383cc0`.

This evidence covers Android process death after confirmed acceptance. The earlier [fixture proof](scout-android-emulator-smoke-2026-11-18.md#conversation-reconnect-over-fixture-tls) separately covers a lost completion acknowledgment. Hosted OAuth and Guardian handoff, hardware execution, and a worker run with actual model inference remain outside this receipt. ADR-003, ADR-051, ADR-069, and ADR-091/092 retain their existing boundaries. Beta remains **HOLD**.
