# Scout Android Library and linked-document navigation

**PASS on the API 35 emulator against isolated Guardian.**

The Android baseline was `fe1f4ba5dbd3637eb004c40dff2e9251a6644530`. The test uses the [disposable Guardian runtime](scout-android-guardian-account-loopback.md) with PostgreSQL 15, Redis 7, temporary storage and loopback TLS. Two synthetic accounts use Guardian's normal registration and login routes. The native app uses the same selected-account transport in Library as it uses in the conversation browser. Standard app construction retains platform HTTPS. The test keeps its selected profiles in memory.

## Device journey

1. Account A creates a project in Scout and saves a new conversation in it. A fixture uploads a text document through the existing Guardian API and links it to that project and thread. Upload is test setup.
2. In **Library → Documents**, Scout opens the matching document ID. The first page shows the opening marker. **Next page** shows the continuation and **Previous page** returns to the opening.
3. In **Thread Inspector**, Scout opens the same linked document and shows Guardian's bounded preview. The continuation appears only after **Read full document** and **Next page**.
4. A second account at the same origin sees an empty Documents list. Guardian returns HTTP 404 for the private Library artifact and HTTP 403 for direct access to the thread's attachments and document preview.
5. Independent PostgreSQL readback checks that the project, thread, uploaded document and attachment agree with the Android IDs and belong to one account. Exactly one document and zero completion attempts remain in the scratch database before teardown.

## Observed result

On `emulator-5580`, Android read document `09e5d84e-e18c-4fc0-920b-1b32bbd6c466` in scratch project `1` and thread `1`. The bounded Inspector preview ended before the continuation marker. Library matched the full fixture text by artifact ID and displayed the continuation on its second local page. The full Inspector read also displayed the continuation on page two. Guardian enforced account B’s expected 404 and 403 defenses. PostgreSQL confirmed one attachment and zero completion attempts. Android fixture credentials and all temporary services were removed.

## Reproduction

From the repository root, run `python3 scripts/design_system/generate_codexify_tokens.py --check`. With the recorded build toolchain selected, run the rest from `mobile/scout-android`.

```sh
./gradlew --no-daemon :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
python3 -B tools/qualify_guardian_account.py \\
  --python /path/to/historical-workspace/Codexify-main/.venv/bin/python \\
  --adb "$ANDROID_HOME/platform-tools/adb" --serial emulator-5580 --document
adb -s emulator-5580 shell am instrument -w -r -e scout_layout compact -e scout_font_scale 1.0 \\
  ai.resonantconstructs.codexify.scout.test/androidx.test.runner.AndroidJUnitRunner
```

The initial test created the project and then could not reach the draft save control. An independent loopback request confirmed Guardian accepts the project-scoped message. On the compact emulator, the save control was enabled but clipped after text entry. The draft pane now scrolls so users can reach its actions. A subsequent upload attempt returned HTTP 400 with the string-based multipart body. The fixture now sends the same UTF-8 bytes with Guardian’s exact accepted media type, `text/plain`. The first regular device run also exposed a clipped **Review conversations** action in the existing unconfirmed-draft test. The test now scrolls the draft controls into view and retains its hold and no-replay assertions.

Both APKs assembled and 130 JVM tests passed. The regular API 35 suite passed 16 tests and skipped five host-driven cases. The targeted document journey and the Guardian Feed and Inspector regression passed separately. The canonical token and Git diff checks passed. The application requests only INTERNET. Application SHA-256 is `219b85eecdd208f19eb8da9029af3f7955a97e91b23961b7666e6d3ab95d29bc`. Instrumentation APK SHA-256 is `e110ad09bd80137949cc1f1dead0683d7647ba15d1d128fcfbff0e1616c46140`.

Guardian continues to own the project, document, and attachment. ADR-051, ADR-069, ADR-091/092 and the project-ownership boundary are preserved. Beta remains **HOLD**.
