# Scout Android live qualification plan

**Scoped hosted conversation verified. Beta HOLD.** Isolated Guardian qualifies account-session and personal-node API-key continuity on Android. The API 35 hosted fixture qualifies Android's browser intents, callbacks and separate credential lifecycles over offline TLS. [Current Android audit](scout-android-campaign-completion-audit.md) · [Historical iOS continuity receipt](../../../mobile/scout-ios/SCOUT_LIVE_CONTINUITY_2026-10-04.md)

On November 19 the operator's fresh Guardian sign-in restored the protected read after an initial session failure. The one-thread run recovered the first task's terminal failure after process death, persisted the second reply, reread the transcript after a cold launch and verified Guardian logout independently of Access. LLM health and catalog returned HTTP 400. [Hosted qualification receipt](scout-android-hosted-qualification-2026-11-19.md)

## Environment and authorization

- On November 19, 2026, the operator authorized the fixed Preview origin, one disposable account, one test thread and up to two synthetic replies. Keep both replies in that thread. The operator will handle browser sign-in. Record the serving Guardian revision if it is available through an approved surface.
- For the existing hosted composition, Android uses the fixed public registration for `https://preview.codexify.space`. Complete Access and Guardian sign-in in an authorized standalone browser under operator control. Keep credentials, one-time codes and callback data within the browser and app. A personal-node API-key journey can qualify its own scope. Personal Guardian account-session provisioning has no mounted Android entry point. [Endpoint configuration contract](../scout-endpoint-configuration-contract.md) · [Scout and Vault remote contract](../ios-scout-vault-remote-contract.md)
- Use the signed debug APK from the selected Android source commit. Record the full commit, APK SHA-256, OS build/API, device type, and browser version. Install over a dedicated test profile and confirm device launch before adding an endpoint. The [Android README](../../../mobile/scout-android/README.md) gives the build and install commands.

## Device preflight

The signed debug APK at source `df694c664757b28de9fc42d71d18f3b6e8c3a53c` matched SHA-256 `752d50eb5c357ad1552e11eb4e70636c407a4276b64e1a850539744eb9061245` and passed signature verification. It cold-launched on the dedicated read-only ARM64 emulator `scout-api35-hosted-qualification` running Android 15 API 35 build `AE3A.240806.019`. Android resolved the Preview HTTPS intent to Firefox 160.0.1 from Mozilla's signed ARM64 release. The operator accepted Mozilla's terms for this installation. Scout saved the fixed hosted profile in remote account-session mode and displayed its hosted sign-in controls. [Mozilla release archive](https://archive.mozilla.org/pub/fenix/releases/160.0.1/android/fenix-160.0.1-android-arm64-v8a/)

## Minimum live journey

| Step | Evidence required |
| --- | --- |
| Connect | Save the explicitly approved profile and mode. Record reachability separately. For hosted, select **Authorize hosted ingress**, verify **Check stored ingress**, complete **Sign in to Guardian**, and verify **Check account session** confirms a protected thread read. Stop on any unexpected issuer, origin, selector or returned scope. |
| Read | Open Conversations. Confirm account- or connection-scoped thread listing and read one approved fixture transcript. Use only test metadata in the receipt. |
| Persist a message | Start a disposable conversation and select **Save message only** with a unique synthetic marker. Verify one matching user row through Guardian readback and record the thread and message identifiers. Confirm no task was accepted from this action. |
| Request a reply | Select **Request a reply** once. Record the accepted task and turn correlation from Guardian when available. Observe task progress or a terminal event and confirm the matching terminal receipt and the persisted assistant row in the selected transcript. |
| Resume | Use the second authorized reply on the same test thread with another marker. After acceptance is known, force-stop only Scout before readback if timing allows. Relaunch with the same profile and reopen the same thread. Confirm read-only recovery against the original Guardian task and turn. Verify both turns still have a single user row and a single completion attempt each. If the terminal reply was visible before interruption, record cold relaunch readback and leave in-flight hosted recovery unverified. |
| Inspect | Open the selected thread's **Thread Inspector**, **Guardian Feed**, and a pre-existing authorized fixture in **Library**. Record only the evidence classes and projection results. Where content is unavailable, preserve that classification. |
| Logout | On hosted, select **Log out of Guardian**. Record local removal, remote logout and subsequent protected denial as separate observations. Verify that ingress remains independently checkable. If approval covers revocation of this dedicated test grant, run **Revoke hosted ingress** and record its separate result. |

If the first write loses its acknowledgment, stop that journey. Use **Refresh transcript** for an open thread or **Review conversations** for a new conversation and inspect Guardian’s records with the operator. Scout keeps the draft on hold during review. **Discard held draft** requires confirmation and clears only Scout’s local draft. The current message API cannot prove attribution of an unacknowledged request across process loss. If completion acceptance or outcome is uncertain, preserve the original attempt and use **Check reply status**. Stop on an authorization mismatch or duplicate. Keep task acceptance, terminal receipt, and durable assistant readback distinct.

An intentional lost-acknowledgment experiment requires separate authorization. With the original turn ID alone, Scout should recover only an unambiguous task receipt in the selected thread. For an active task, confirm it reconnects to the corresponding event stream and retains the same locator across relaunch. For a terminal task, confirm the terminal receipt and applicable persisted assistant message. In either case, verify there was one completion attempt.

## Evidence to retain

Record UTC timestamps and the scoped pass, fail, blocked or unverified disposition for each step. Use redacted fixture thread, message and task identifiers approved for the receipt. Record the terminal classification, observed app lifecycle, duplicate counts and source of readback. Omit tokens, login screens, callback URLs, authorization headers, private transcripts, and account data. A missing browser or account blocks the live run. The campaign's fixture and emulator evidence remains independently inspectable. [Android campaign record](../../../mobile/scout-android/SCOUT_ANDROID_CAMPAIGN.md)
