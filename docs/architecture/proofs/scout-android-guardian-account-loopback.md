# Scout Android account-session transcript against isolated Guardian

**PASS for authenticated first-message save and transcript readback on an API 35 emulator.** Beta remains **HOLD**.

## Scope and authority

The Android baseline was `431b16e458af830b4cc7c3e8244fc5cfcccf9da2`. The run served Guardian from the same checkout. The last commit touching the evaluated `guardian/` and `backend/` trees was `de30137a7d1390e962394db8dd2c62b7e7a52e5c`. The regular Guardian ASGI application and lifespan used PostgreSQL 15, Redis 7, and the current Alembic head `e723ba9046cd`.

The runner used two new temporary Docker containers on a dedicated bridge. Their host ports and Guardian's TLS listener bound to loopback. Database and Redis storage were disposable. Guardian started from a scratch working directory with dotenv disabled, a fresh session-signing secret, and a loopback-only model URL. The journey required no inference. The emulator used an ADB reverse mapping. Only the instrumented transport trusted the temporary certificate.

The accounts were created and authenticated through Guardian's existing registration and login routes on the disposable runtime. The instrumentation used the returned Guardian account sessions with the native client's existing profile-bound vault and Bearer transport. The public registration and login calls were test setup. There is no new personal-node sign-in UI or issuance path in Scout. The test did not use Private Preview, hosted admission, device accounts, or any existing Guardian credentials.

## Failure and correction

- With a valid account session, the original Android first-message body omitted `user_id`. The running multi-user Guardian returned HTTP 403 with `Requested user_id does not match the authenticated account`. The same account's protected thread-list read returned HTTP 200.
- Guardian's request model defaults an omitted `user_id` to a legacy value. Frozen Scout iOS explicitly encodes it as null. Android now does the same on the new-conversation message route, allowing Guardian to derive ownership from its verified request scope. The existing-thread message and completion bodies retain their prior shape. The JVM test and the threadless device fixture now assert the explicit null.
- The first new device test build used an unsupported OkHttp builder copy method. Using `newBuilder()` on the client resolved compilation. The first device run passed save and cross-account denial but timed out after the test switched the ViewModel to profile B while leaving profile A bound to the screen props. Updating the mounted screen with the same new profile resolved the test timeout.

## Device and database evidence

1. The anonymous request to Guardian's protected thread list returned HTTP 401. Guardian registered and logged in both synthetic accounts. Android stored their two sessions separately.
2. In the native conversation screen, account A created a draft and tapped **Save message only**. Scout promoted the draft to a Guardian thread and displayed the persisted transcript row.
3. The production scoped transport used account B's session to request that same thread. Guardian returned HTTP 403. The mounted account B conversation list loaded successfully without the thread or its message.
4. After Activity recreation and a fresh conversation ViewModel, account A reopened the same thread using its existing Android vault session. The screen showed the same canonical message ID and body.
5. An independent PostgreSQL read confirmed scratch thread `1`, message `1`, one user row owned by account A, and zero completion attempts. The test removed both Android fixture sessions. The runner removed the reverse mapping, Guardian process, containers and temporary network.

```sh
python3 scripts/design_system/generate_codexify_tokens.py --check

# From mobile/scout-android with the recorded Android toolchain selected
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
python3 -B tools/qualify_guardian_account.py \\
  --python /path/to/historical-workspace/Codexify-main/.venv/bin/python \\
  --adb "$ANDROID_HOME/platform-tools/adb" --serial emulator-5580
adb -s emulator-5580 shell am instrument -w -r -e scout_layout compact -e scout_font_scale 1.0 \\
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
python3 -B tools/qualify_cold_process.py --adb "$ANDROID_HOME/platform-tools/adb" --serial emulator-5580
```

Both APKs assembled and 130 JVM tests passed. On `emulator-5580`, the regular run passed 16 tests and skipped the two host-driven cases, which both passed in standalone runs. The canonical token check and `git diff --check` passed. The crash buffer was empty. The application APK requests only INTERNET and has SHA-256 `d59f161fcbe9104416736b3cab5261bfd21cdf535cd6d91643d7bb6a4d4474fb`. The instrumentation APK has SHA-256 `9c720fb0460eaa0b31284445a6c66ee828d9e464fde972fc70f1a71448ca38d4`.

This slice preserves the authority boundaries in ADR-003, ADR-051, ADR-069, ADR-091/092 and the Scout/Vault contract. Guardian still owns issuance, authorization and durable state. End-to-end assistant completion with the Guardian worker, hosted admission and handoff, and physical-device execution remain separate qualification surfaces. [Scout and Vault remote contract](../ios-scout-vault-remote-contract.md) · [External qualification plan](scout-android-live-qualification-plan.md)
