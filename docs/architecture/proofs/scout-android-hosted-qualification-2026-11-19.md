# Scout Android hosted qualification attempt

**November 19, 2026 · Scoped hosted conversation verified · Beta HOLD**

## Initial account recheck

The operator approved `https://preview.codexify.space`, one disposable account, one test thread and up to two synthetic replies. The operator completed sign-in in Firefox and reported a protected read confirmation. The subsequent Scout checks below were run before creating any test data.

| Check | Observed result |
| --- | --- |
| Selected endpoint | Scout displayed the fixed Preview URL and remote account-session mode. |
| Test connection | Scout displayed **A valid Guardian account session is required.** This notice maps to a missing or expired session during local request preparation. The check supplied no hosted Guardian health response. |
| Check stored ingress | Scout displayed **Hosted ingress was confirmed. Guardian sign-in is separate.** |
| Check account session | Scout displayed **Guardian did not confirm a protected thread read. Check your sign-in.** |
| Conversation, recovery and logout | Held at the failed account check. Zero test threads, message writes and reply requests were submitted. Logout and Access revocation were left untouched. |

The checks ran around 12:00 UTC on the signed debug app built from `df694c664757b28de9fc42d71d18f3b6e8c3a53c` on `codex/scout-android-campaign`. APK SHA-256 was `752d50eb5c357ad1552e11eb4e70636c407a4276b64e1a850539744eb9061245`. The test used the dedicated ARM64 Android 15 emulator, API 35 build `AE3A.240806.019`, and Firefox 160.0.1. The operator handled sign-in. The verification read only known Scout labels and retained no credentials, callback data or private content. The deployed Guardian revision was unavailable from the observed surface. [Device preflight](scout-android-live-qualification-plan.md#device-preflight)

The account check only reports success when Scout receives a valid account-scoped thread page. The exact cause of the initial session failure remains undetermined. [Endpoint contract](../scout-endpoint-configuration-contract.md) · [ADR-069](../adr/069-codexify-beta-runtime-support-boundary.md)

## Follow-up after Guardian sign-in

After the operator completed a fresh Guardian sign-in and returned to Scout, **Check account session** displayed **Guardian confirmed an account-scoped thread read.** The Android runtime, Firefox build and signed candidate were the same as in the initial attempt. A device-side hash of the installed APK matched the preflight hash.

| Check | Observed result |
| --- | --- |
| First save at 13:20 UTC | **Save message only** produced **Guardian saved the message.** The new thread displayed one copy of the synthetic user message and offered **Request a reply**. The client called the reply action separately. |
| First reply at 13:20 UTC | Guardian accepted the task, and Thread Inspector displayed one `nonterminal` receipt with task fingerprint `50838970b967`. |
| Cold recovery at 13:22 UTC | ADB force-stopped only Scout. PID `2349` exited and PID `6134` began a cold launch. Scout reopened the same test thread, displayed the persisted user message once, and showed **The reply task failed.** Inspector returned one `task.failed` receipt with the same task fingerprint and reason `durable_terminal_outcome_recorded`. Recovery found the original task without another submission. |
| Server diagnostics | Scout confirmed Guardian reachability. The LLM health and model catalog reads both returned HTTP 400. These responses leave model readiness and the specific cause of the task failure unconfirmed. |
| Second reply at 13:26–13:27 UTC | One **Send** in the same thread saved the second synthetic user message and produced a task acceptance. Scout stayed on PID `6134` until it displayed **Guardian saved the reply.** Inspector returned exactly two receipts in the thread with no next page, the original failure and `task.completed` for task fingerprint `3fb5510856fe`. The completed receipt carried reason `durable_completion_recorded`. |
| Durable readback at 13:29 UTC | Scout cold-launched as PID `7234`. The same thread returned exactly two visible user rows, one for each marker, and one assistant row containing the exact requested second reply. Scout offered no next transcript page. This was post-completion readback. The first reply exercised recovery from a nonterminal task to a terminal failure, and the second completed while Scout remained running. |
| Inspector and Feed | Inspector showed both terminal receipts and retrieval evidence availability after the second completion. Guardian Feed showed both matching test receipts and reported a partial result set. No hosted Library fixture was in scope. |
| Guardian logout at 13:30 UTC | Scout reported Guardian accepted logout and denied a protected request with the former session. The subsequent account check could not confirm a protected read. A separate Access check still confirmed ingress. The Access grant and synthetic thread were retained. |

One test thread and two reply requests used the full approved write scope. The first task failed and the second completed. The hosted observations came from the installed Scout UI and Guardian's account-scoped responses. No direct hosted database, serving revision, task event stream delivery, or provider diagnostic was verified. Task fingerprints are truncated SHA-256 values of the displayed synthetic task identifiers. This proof supports the bounded internal hosted conversation path. Android's Beta support classification remains HOLD. [Campaign audit](scout-android-campaign-completion-audit.md)
