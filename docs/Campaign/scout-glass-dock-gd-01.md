# GD-01 Scout navigation and dock preferences

Standard lane. The operator delegated GD-01 from the proposal at `57ff20a01`. The registry and preference code are ready for review. Native proof is pending, and GD-02 awaits GD-01. The release gate is **HOLD**. [Campaign proposal](scout-glass-dock-campaign.md) · [Current state](../architecture/00-current-state.md)

## Decisions for the dock and editor

- The default order is **Guardian → Projects → Library**. Guardian and Library select their existing routes and use their existing glyphs. Projects uses the folder glyph and reveals the existing Projects sidebar browser over the current route. While the Projects browser is open it is the selected destination. Closing it restores the current route's selected state. [Dock shortcuts](../../mobile/scout-ios/Scout/Models/ScoutDockShortcut.swift) · [Route and sidebar state](../../mobile/scout-ios/Scout/Models/ScoutAppRoute.swift)
- Users may remove every shortcut. GD-03 must provide a **Customize Dock** entry in Settings that opens the same editor even when the dock is empty. The editor stages its order until Done and discards the draft on Cancel or a scope change.
- GD-02 must hide the dock when the software keyboard appears and restore it when the keyboard dismisses. The composer stays anchored to the keyboard for both new and existing threads.

The dock can reuse `activateNavigation(shortcut.action)` in the navigation owner. The current Projects tab already calls it with the same action. That branch changes the sidebar tab and visibility, leaving the underlying route, its detail path, selected project and thread IDs, draft, and composer alone. Project selection remains an explicit row action. The sidebar's existing route buttons share the route activation branch. The resulting presentation uses the existing product surface contract and native connection scope. [Guardian navigation owner](../../mobile/scout-ios/Scout/Views/GuardianChatView.swift) · [Product surface contract](../architecture/library-projects-spaces-product-surface-contract.md) · [Scout and Vault contract](../architecture/ios-scout-vault-remote-contract.md)

## Preference scope and recovery

`ScoutDockPreferences.standard` resolves Scout's selected thread-action context. Its non-secret scope includes profile identity, canonical endpoint origin and base path, auth mode, and the Guardian account subject for remote sessions. Local API-key connections use the existing operator-connection scope, so key rotation preserves this order. With no valid selected context, the store shows defaults and has no storage scope for Done. [Context and binding](../../mobile/scout-ios/Scout/Services/ScoutThreadActions.swift)

UserDefaults stores the ordered shortcut IDs as JSON data under one versioned key per scope. A valid empty array records a deliberate removal. Readback keeps the first occurrence of each eligible ID in order and uses defaults for missing, unreadable, or entirely ineligible data. Saving a staged order requires its captured scope and account session generation to match the current selection. The editor must dismiss or reload on a selection change. The store fits existing device-local preference and account ownership boundaries. [Dock preferences](../../mobile/scout-ios/Scout/Services/ScoutDockPreferences.swift) · [Account presentation contract](../architecture/account-presentation-contract.md)

## Evidence and remaining gate

- Eight XCTest cases passed with Swift 6.2.1 on Linux. The temporary SwiftPM harness built the production route, registry, and preference files with the repository's `ScoutDockTests.swift`. It exercised the existing route transitions, the Projects transition over Library, defaults, duplicate and ineligible ID recovery, corrupt data, intentional removals, scope isolation and stale saves. [Focused tests](../../mobile/scout-ios/Tests/ScoutTests/ScoutDockTests.swift)
- `swiftc -frontend -parse` passed on the changed Swift files. The SwiftUI binding and the absence of conversation mutations on the Projects action were inspected in source.
- `swift test --package-path mobile/scout-ios` stopped during compilation on Linux because the package imports Apple's `AppIntents` module. Run the full suite on macOS, including the new persistence test that uses real thread-action context construction to exercise profile, endpoint, and account changes. [Context isolation test](../../mobile/scout-ios/Tests/ScoutTests/ScoutThreadIntentTests.swift)
- Open Projects from the existing sidebar on an iOS build with a selected project and thread. Record the IDs and composer state before and after opening and dismissing the browser. Exercise the existing Guardian and Library routes in the same build. Package tests cover the transition logic. This simulator check supplies the mounted behavior evidence required to pass GD-01. [Scout iOS CI](../../.github/workflows/scout-ios-ci.yml)
- The original dock mockup still needs to be attached as the campaign's design reference.

A 2026-12-07 [reconciliation receipt](scout-glass-dock-gd-01-reconciliation-2026-12-07.md) records passing macOS package tests and an unsigned iOS build against the integrated candidate. Mounted route and continuity proof, the original mockup, and GD-01 review remain open.
