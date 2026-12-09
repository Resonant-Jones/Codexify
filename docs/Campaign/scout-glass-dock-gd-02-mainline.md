# GD-02 mainline implementation receipt

**Source base:** `ac87d28a40ea2026b6e3c24e28fee7662a7c580d` (GD-01), based on mainline `d2be33d032dd026b9383bceadd7aa9ebaab0d55e`. **Status:** implementation candidate; integrated qualification and operator review pending. Release remains **HOLD**.

The operator accepted the GD-01 foundation, automated validation, native build and synthetic physical navigation-model proof, and authorized GD-02 ahead of production continuity proof. This sequencing decision does not waive that proof; GD-03 remains gated on integrated review.

## Implementation

`GuardianChatView` mounts one bottom safe-area inset using the existing floating material, tokens and accent theme. It loads the GD-01 device-local, connection and principal scoped order through `ScoutDockPreferences.standard`; the intentional empty array renders no Dock. Buttons use the existing registry and `activateDockShortcut` navigation owner. Guardian selects the existing workspace, Projects opens the existing sidebar browser, and Library selects its existing route. No shortcut creates a thread or submits work.

The Dock hides for software keyboard notifications and when the existing `NavigationPath` contains a pushed detail. The operator selected this behavior after review of the existing stack: switching a root route beneath a pushed detail would leave the detail covering the destination. Returning to the root restores the Dock; no suspended path or new navigation authority is introduced. The existing composer safe-area inset is above the outer Dock inset. Actual keyboard geometry, detail transitions and continuity require mounted verification.

The surface uses `ScoutFloatingSurface`, which supplies opaque treatment under Reduce Transparency and increased contrast. Each button has a label and selected accessibility trait. Existing sidebar and auxiliary Settings/account access remain independent of Dock order. No credential, server, migration or account presentation code changed.

## Validation

- Focused `swift test --package-path mobile/scout-ios --filter 'ScoutDockNavigationTests|ScoutDockPreferencesTests'`: 11 passed, zero failures.
- Full `swift test --package-path mobile/scout-ios`: 205 passed, zero failures.
- Unsigned generic iOS `xcodebuild` using the requested project, scheme and derived-data location: succeeded. The build emitted the interface-orientation warning on the initial run.
- SwiftPM excludes SwiftUI views. Passing package tests do not prove mounted Dock, keyboard, composer or live-task behavior.
- An initial command wrapper failed because `status` is read-only in zsh; the affected focused and build commands were rerun with correct exit handling and passed.

## Device evidence and limitations

ScoutNode (iPhone 16 Pro, iOS 27.3) launched a separately signed build compiled from this candidate's actual Scout sources under `ai.resonantconstructs.codexify.scout.gd01-ipad-proof`. The temporary Xcode project omitted the widget to avoid a development provisioning mismatch; it is not a complete distribution build. The distinct bundle ID preserved installed build 118. The Dock was visibly mounted with the default three shortcuts on the unauthenticated “Choose a conversation” screen. No private conversation contents were recorded.

An initial signed build applied the same bundle ID to app and widget; device installation was rejected for duplicate identifiers. The successful temporary build used a distinct app bundle and omitted the widget. Its install replaced the disposable synthetic qualifier under that bundle ID, not build 118.

The separate installation did not have an authorized Guardian session at observation. Guardian restoration, Projects and Library routing with selected project and thread, unsent draft preservation, active inference, result readback, keyboard dismissal, pushed-detail behavior and accessibility remain **pending** on the production app interaction path. No live inference was submitted by the agent. The prior standalone synthetic qualifier is model evidence only.

## Architecture and remaining gates

This change is intended to align with ADR-064's local presentation and material boundary, ADR-069's qualification boundary, ADR-081 project ownership, ADR-088 account authority and ADR-092 credential-purpose separation. It changes no ADR. Guardian remains authoritative for identity and resource access; the existing navigation state and device-local scoped preferences retain their respective authority. Actual continuity, visual, keyboard and accessibility behavior remains unproven until mounted checks are recorded.

GD-03 remains **HOLD** pending integrated GD-01/GD-02 qualification and operator review. This receipt is not campaign acceptance or release qualification.
