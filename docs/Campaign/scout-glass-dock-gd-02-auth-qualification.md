# GD-02 development authentication qualification

**Task:** `CX-SCOUT-GD02-AUTH-QUALIFICATION-2026-12-09`

**Source:** `5eebb014c8c5dfe41d9632e16b0ffc581679c77f` (GD-02), with GD-01 `ac87d28a40ea2026b6e3c24e28fee7662a7c580d`.

**Status:** account entry and authenticated qualification pending operator interaction. Release and GD-03 remain **HOLD**.

## Diagnosis and existing path

The operator reported that Settings did not show account sign-in. The source explains a concrete visibility condition: `SettingsAuthView` renders its Account section only when the draft connection uses `remoteSession`. A fresh empty draft defaults to `localAPIKey`. A Sign in button for remote mode is disabled unless the saved profile matches a supported hosted registration. On an unconfigured build without Air configuration, Settings → Change connection contains **Use hosted Codexify**; its implementation saves the existing hosted preview profile with remote-session mode. This establishes a source-backed explanation for the fresh default state, not an observation of the operator's exact Settings state. Mounted confirmation of the entry after selecting that profile is pending.

The existing Sign in action first calls `ScoutAccessSignIn.ensureAuthorized` for hosted ingress, then `ScoutAccountSignIn` for the Guardian account handoff, or checks an existing account session. Guardian issues and validates the account session; ingress and account credentials remain separate. Account login and callback completion were not exercised. The operator has been asked to inspect the hosted option without entering credentials or sharing them in chat; the appropriate authorized endpoint and any subsequent authentication remain operator-controlled.

The app code uses the public native ingress registration and an `ASWebAuthenticationSession` callback at `ai.resonantconstructs.codexify.scout://access-callback`. The installed build's Info.plist declares `codexify-scout` for task links, but does not list the authentication scheme. The effect on the in-session callback has not been tested and must not be asserted as a failure or as proven safe for this separate installation. No callback values were recorded.

## Build and isolation

Starting worktree `codex/scout-gd01-mainline` was clean at the source above. `xcodebuild -list` reports application target and scheme **Codexify Scout**, widget target/scheme **ScoutTaskWidget**, and Debug/Release configurations. The repository Debug settings use automatic Apple Development signing and `DEBUG`; the application's repository bundle ID is `ai.resonantconstructs.codexify.scout`. The installed qualification app is the earlier Debug build of the same Scout sources, signed with a development profile and separate bundle ID `ai.resonantconstructs.codexify.scout.gd01-ipad-proof`. The temporary project omitted the widget, so it is not a distribution-equivalent package. No rebuild was performed in this task.

The signed qualification app has its own application identifier, development debugging entitlement and team identifier; no explicit shared keychain-access-groups entitlement is present. Its credential stores use scoped Keychain records and do not specify an access group in their queries. No credential was copied, extracted, injected or logged. Device inventory confirmed original `ai.resonantconstructs.codexify.scout` build **118** and the separate qualification app both installed; inventory does not independently establish installed bytes. No original app replacement or uninstall was performed.

The built plist contains empty Air account enablement, issuer, client and audience fields. `ScoutAirAccountConfiguration` therefore does not activate Air for this build; no claim is made that this proves the cause of the operator's Settings observation. Supported source modes are local API key for an explicitly configured personal connection and remote account session for the supported hosted preview or a separately configured and validated Air registration. Enabling Air requires the established valid build configuration and server configuration agreement, which have not been supplied or verified here. No alternate authority or authentication fallback was introduced.

## Physical qualification and remaining work

Device Hub showed the separately installed application on ScoutNode (iPhone 16 Pro, iOS 27.3), at **Choose a conversation**, with the Dock mounted. The actual Settings page and sign-in entry were not observed during this investigation. No account sign-in, Guardian protected read, inference or result was performed. Build 118 remains installed.

After the initial receipt, the operator reported being logged in. A subsequent Device Hub observation showed the conversation chooser and Dock, but did not show account status or a protected read; the report is not yet independent authentication proof. The operator was asked to confirm the in-app account status and select a test conversation. Authorization for a test inference was requested separately and remains pending.

### Integrated qualification continuation

The operator subsequently authorized one inference in a designated test conversation. On ScoutNode, the separate app showed that conversation selected, with Guardian selected in the Dock. The conversation content is omitted from this receipt. The message area displayed **“Messages request timed out after 5 seconds.”** A screenshot observation also showed the Dock overlapping the composer at rest; the requirement that the composer sit above the Dock **failed** in this observed layout. The timeout's cause and the scope of the overlap across devices are not established. No application code was changed.

The following outcomes were not demonstrated in this continuation: Guardian restoration after another destination; Projects activation; Library activation; selected project and thread preservation across those transitions; unsent draft preservation; live inference continuity; completed result readback; software keyboard show/hide; and pushed-detail Dock hiding and root restoration. The operator was asked to activate Projects; the last observed screen remained on the conversation. No inference was submitted in this continuation while the conversation read was timing out. The single inference authorization was granted but not consumed. Account sign-in was operator-reported; a protected read or account status has not been independently verified.

Device inventory at this continuation still listed the original `ai.resonantconstructs.codexify.scout` build 118 and the separate qualification installation. Inventory establishes installation metadata, not byte identity. Recent Dock design feedback remains deferred, and the observed composer overlap requires a separately authorized fix. GD-03 and release remain **HOLD**.

Each integrated check remains pending: Guardian workspace restoration; Projects browser; Library; project/thread preservation; unsent draft; authorized active inference; result readback in the originating thread; keyboard presentation/dismissal; and Dock hiding for pushed details and restoration at root. The operator must select an authorized connection and complete the existing authentication flow before these can be assessed. No inference should be submitted without explicit authorization. The operator's recent visual and interaction feedback remains deferred product-design input, outside this task.

## Governance and validation

ADR-088 and ADR-092 remain governing: Guardian owns account identity and session validity, ingress admission remains distinct, and development signing grants no new authority. No ADR, source, entitlements, Xcode project or backend changes were made. The current missing-entry explanation is conditional on the default mode; callback behavior and the active device profile require mounted evidence. `git rev-parse HEAD`, `git status --short`, `xcodebuild -list`, and Debug `-showBuildSettings` were inspected. Documentation and diff validation are recorded in the task closeout; no application tests were run because application source was unchanged.

## Failed-task continuity reconciliation

**Primary disposition: D. Inconclusive.** The existing Scout Task Status detail showed task `407ba62d-39fa-4aeb-a0d1-8c2f87605b1d`, a closed stream and `task.failed`. Its event list showed `task.created`, `task.running`, awaiting model and awaiting first token, followed by failure. The visible state events identify thread `2` and show a null `attempt_id`; the failure event reports `first_output_observed: 0`, with a provider-failure field truncated by the interface. The queued timestamp shown was `2026-12-09T22:55:14.739075+00:00`; awaiting model and first token were at approximately `22:56:06.584` UTC. Provider, model, complete failure code and attempt identity were not visible. No cause can be inferred from the generic failure text or truncated provider field.

The operator opened this detail from the failed response in the test conversation after a Library round trip. The Dock was absent in the pushed detail; pressing Back returned to the same visibly identified conversation, restored the Dock and retained the displayed failure. This supports presentation continuity for the observed path. Task events displayed by Scout are Guardian event-stream evidence, but no separate durable attempt record, authoritative thread receipt, or complete terminal payload was independently inspected. The screen alone cannot rule out another task, establish no cancellation was initiated, or prove continuous execution while Library was visible. Source inspection of `ScoutComposerFlow.terminal` maps `task.failed` to the displayed failure; the Dock and layout diffs do not directly modify submission, streaming or recovery services. These facts do not rule out an indirect lifecycle effect. ADR-038 and the chat runtime contract distinguish task, attempt and message identities, observation and execution; no ADR changes are proposed.

### Current integrated ledger

| Check | Status | Evidence or gap |
| --- | --- | --- |
| Dock at rest and composer separation | PASS | Observed on ScoutNode after layout correction; operator accepted this as partial GD-02 evidence. |
| Multiline and software keyboard | PASS | Multiline composer visible above keyboard with Dock hidden; Dock and draft visible after dismissal. Limited to observed device and state. |
| Projects | PASS | Existing browser opened with current project selected; internal project ID was not independently compared. |
| Library and Guardian return | PASS | Library appeared selected; Guardian returned to the same visibly identified conversation and draft. Internal thread identity across transitions not independently compared. |
| Pushed detail and root return | PASS | Dock hidden in existing Task Status; Back restored Dock and same visible conversation/failure. This single path does not qualify all destinations or devices. |
| Failed-task identity and continuity | PARTIAL | Same displayed task detail and failed event after reported Library round trip; thread 2 appears in events. Independent attempt and durable receipt correlation, duplicate exclusion and cancellation evidence remain unavailable. |
| Successful inference continuity | UNVERIFIED | One authorized inference ended in failure; no successful execution was observed. |
| Successful response readback | FAIL | Scout reported failure and no synthesized assistant response for the test. |
| Empty Dock, accessibility, adaptive devices and broader scrolling | UNVERIFIED | Preference tests cover empty order; mounted device checks are missing. |

No additional inference was submitted and no runtime configuration or application source changed during reconciliation. The smallest next action is an authorized read-only inspection of the existing task's complete Guardian event/attempt receipt through the same account-scoped supported interface, if the operator can provide access without transferring credentials. A separately authorized inference retry could test successful response continuity, but would not by itself identify the cause of this failure or prove the absence of an indirect Dock regression. Preserve all deferred Dock design observations. GD-03 and release remain HOLD.

### Browser receipt access follow-up

On 2026-12-10 the operator confirmed the same account was signed in to the in-app browser. The browser displayed the visibly matching test conversation at `/chat/2`. A read-only navigation to the existing account-scoped `/api/chat/threads/2/tasks` route returned `Account session required`; the browser application exposed no page-defined receipt tool. This does not establish that the account lacks access or explain the application's authentication composition. No credential was copied or extracted, and the complete task event and durable attempt receipt remain uninspected. The primary disposition remains **D. Inconclusive**; no new inference was submitted.
