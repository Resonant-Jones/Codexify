# GD-01 mainline adaptation receipt

**Task:** `CX-SCOUT-GD01-MAINLINE-2026-12-09`
**Campaign:** `CX-CAMP-SCOUT-GLASS-DOCK-2026-12-03`
**Evaluated source:** `d2be33d032dd026b9383bceadd7aa9ebaab0d55e` plus this task's scoped changes
**Status:** implementation candidate; not GD-01 acceptance. Release remains **HOLD**.

## Baseline and recovered references

Canonical HTTPS remote verification returned `origin/main` at `d2be33d032dd026b9383bceadd7aa9ebaab0d55e`; main had not advanced beyond the feasibility assessment baseline. Work was performed in isolated worktree `/Users/resonant_jones/Keep/Resonant_Constructs/scout-gd01-mainline/Codexify`, branch `codex/scout-gd01-mainline`. The operator's existing dirty checkout was left unchanged.

The feasibility assessment at commit `974ad3d9661ce8b1ed94ee58e4a4b51a1d476639` was read from its separate worktree, not merged. Recovery commit `f329525126f9379d70ca848bbd482fce07d6255f`, build-118 source `bf8e70556bd59409e3a21272dd028f4eaaf9c7c3`, GD-01 candidate `a06439ccba2dbfc20d9d14c0341f19699473d8f3`, recovery tip `7fe3d4cb56b6a4bcfbe7c54ddfa2832c4fa6871e`, and independent validation commit `757e42d0dce2ebf59e25a575f51e9bd77bd7bc4b` were available as Git objects. The original campaign and candidate receipts were read from the recovery history. Their limitations remain: these records do not establish installed-device byte identity, current mounted behavior, or acceptance. The credential and custody stop receipts were not needed for this change; the prior assessment records that their commit objects were unavailable.

The recovered original implementation placed `ScoutDockShortcut` and `ScoutDockPreferences` in separate files and modified `Package.swift`. Current main's SwiftPM target explicitly enumerates production sources, while this task does not authorize `Package.swift`. To keep the authorized boundary and ensure package tests compile the implementation, the typed registry and preference type are declared in the already-listed `ScoutAppRoute.swift` and `ScoutThreadActions.swift`. No new implementation files or package manifest changes were needed. The iOS Xcode target uses a synchronized Scout source group.

## Implementation

- `ScoutAppRoute.swift` now owns one `ScoutNavigationState`, typed route/sidebar actions, and the stable Dock shortcut registry. Shortcut IDs are `guardian`, `projects`, and `library`; defaults are Guardian → Projects → Library. Feed and Spaces remain existing routes but are not Dock cases. Projects maps to `.browseProjects`, an action that opens the existing Projects browser without becoming a canonical route.
- `GuardianChatView.swift` now uses that state as the owner of selected route, visited routes, sidebar tab and sidebar visibility. Legacy sidebar route actions retain their prior stack-clearing and focus behavior. The Dock activation seam changes navigation state only and deliberately leaves the `NavigationStack` path and conversation/project/draft/composer/task state in their existing owners.
- `ScoutThreadActions.swift` now owns `ScoutDockPreferences`. The scoped key uses `ScoutThreadActionContext.scope`, which already represents endpoint profile, canonical origin/base path, authentication mode and account principal without placing credentials in the key. Local API-key connections use the existing operator-connection identity; no account subject is inferred. UserDefaults stores only the ordered shortcut IDs as JSON data.
- Missing, unreadable, corrupt and wholly ineligible values resolve to defaults. Valid values preserve eligible order and first occurrence; an empty array remains an intentional empty Dock. Saves require the captured endpoint/account scope and account-session generation to match, and revalidate the captured in-memory thread-action context before writing. Credentials are never persisted as preference identifiers or keys.
- Settings remains independently available through the existing shell, including when the saved order is empty. A Settings editor entry, visual Dock, keyboard behavior, staged editor and adaptive layout are deferred to GD-02/GD-03.

## Evidence

Focused validation:

```text
swift test --package-path mobile/scout-ios --filter 'ScoutDockPreferencesTests|ScoutDockNavigationTests'
10 tests passed, 0 failures
```

Full package validation:

```text
swift test --package-path mobile/scout-ios
205 tests passed, 0 failures
```

Native application build:

```text
xcodebuild -project mobile/scout-ios/CodexifyScout.xcodeproj \
  -scheme 'Codexify Scout' -configuration Debug \
  -destination 'generic/platform=iOS' \
  -derivedDataPath /private/tmp/scout-gd01-mainline-xcode \
  CODE_SIGNING_ALLOWED=NO build
BUILD SUCCEEDED
```

The build emitted the existing interface-orientation warning. SwiftPM tests exercise default registry mapping, eligible routes, Projects overlay/selection semantics, route activation, preference normalization, duplicate/unknown handling, empty order, store reconstruction, endpoint/account isolation, stale scope/generation rejection and unscoped refusal. One preference test constructs real `ScoutThreadActionContext` values to verify endpoint/account scope separation, ensures token bytes do not enter the stored key/value, and rejects a save after account-session generation changes. Synthetic scope-provider tests exercise isolated storage behavior. Tests do not mount `GuardianChatView` or run a device.

## Continuity and proof limits

Source-level behavior is that `activateDockShortcut` only applies a `ScoutDockShortcut` to `ScoutNavigationState`; it does not call `startNewThread`, `selectProject`, composer mutation, cancellation, network dispatch or `navigationPath.removeLast`. The Projects action changes the sidebar to Projects while preserving the selected route; closing it exposes the previous route again. Guardian selects the existing Guardian route and does not invoke the separate sidebar Home/new-draft action. The exact mainline `GuardianChatView` compiles in the unsigned application build.

The executable tests validate the state model, not a mounted button callback or live continuity. No on-device or simulator observation was performed. Selected project/thread IDs, unsent draft contents, active task observation, recovery context and result readback therefore remain to be demonstrated on a safe mounted build before GD-01 can be accepted. The dock itself is not mounted. The prior recovered device observations were synthetic, bounded and inconclusive for some Guardian-return/draft outcomes; they are not substituted for this current-main proof.

## Architecture alignment and boundaries

No ADR or backend changes. The implementation aligns with ADR-064's bounded local presentation choices, ADR-069's separation of implementation from support qualification, ADR-081's project ownership, ADR-088's authentication authority and ADR-092's credential-purpose separation. Navigation state is presentation state; Guardian remains authority for identity and resources. Preferences are device-local, endpoint/account scoped and unsynchronized. No credential lifecycle, migration, accepted-chat custody, local inference binding or server behavior changed.

## Remaining GD-01 evidence and GD-02 entry

GD-01 remains open pending operator review and a mounted current-main continuity check covering Guardian, Projects and Library with known selected project/thread, draft, active task and result-readback context. Confirm Settings remains reachable with an empty saved order. Record device/build identity, process continuity and before/after identifiers. This task does not establish release support.

GD-02 may begin only after GD-01 review/acceptance. Its separate scope must mount the native Glass Dock, use the current shortcut registry/navigation owner, preserve safe-area and composer behavior, hide the dock while the software keyboard is visible, and add visual/keyboard proof. GD-03's accessible staged editor and GD-04 adaptive qualification remain subsequent gates.
