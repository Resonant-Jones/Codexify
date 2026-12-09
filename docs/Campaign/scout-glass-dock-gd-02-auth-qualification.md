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
