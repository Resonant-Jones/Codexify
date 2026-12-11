# Scout visual recovery 01 — sidebar and tiles

Build 118 is the operator-approved living visual reference. Starting revision on `codex/scout-gd01-mainline` was `a0b189f2b79583b668ae1809c42943b4dab93baa` (clean). Historical SwiftUI source was `bf8e70556bd59409e3a21272dd028f4eaaf9c7c3`. The [baseline receipt](scout-visual-baseline-recovery.md) identifies the five original captures and limits of the source attribution.

## Recovery boundary

- `mobile/scout-ios/Scout/Views/GuardianChatView.swift` restores the original edge-attached drawer geometry, trailing rim, centered 42.4-point mark, scroll margins, search boundary, route icons, tab and source-filter selection treatment, and rounded project rows. The current explicit close button, focus target, accessibility escape, typed tabs, route actions and project selection handlers continue to own interaction. Project tiles use the folder glyph available in the current model. The historical optional project icon and editing controls would require functional changes.
- `mobile/scout-ios/Scout/Views/ScoutVisualStyle.swift` restores the compact thread tile's historical border, face and spacing and the user card's nested face, shallow bevel and shadow. The change is local to compact thread rows and the user-message branch. The sidebar selection modifier uses the current tint and computed foreground. Shared panels and floating surfaces continue to serve Library, widgets, composer and customization through their existing paths.
- The third changed file is this receipt. Current reading geometry (including the compact 78% user width cap), sidebar route glyph identities, composer, Dock and gradient direction are carried forward. The sidebar's default, focus and increased-contrast edges remain distinct. The drawer has an opaque fallback and the request card suppresses its surface highlight with Reduce Transparency. Its face uses a primary-color edge with Increase Contrast.

## Physical comparison

Device Hub captured expanded Projects views on the same ScoutNode, an iPhone 16 Pro in portrait, at 1206 × 2622 pixels. Build 118's native color picker reported sRGB **FF962A**. For these pairs, the qualification process received `-scout.appearance.systemAccentRGB 16750122` at launch. A subsequent normal launch restored its prior teal appearance. Increase Contrast and Reduce Transparency were both off in system settings for the pairs. No appearance setting or account data was copied between applications.

| Inspection | Observation |
| --- | --- |
| Light and dark Projects drawers | The drawer edge, centered mark, route rows, Settings row, tab switch and search field line up at the same viewport positions in both builds. The development app retains the visible close button and current Guardian/Library glyphs. |
| Selected color | The original uses a vivid orange face in both appearances. With the same input RGB, the candidate shows brown in light appearance and pale cream in dark appearance. The current color owner computes a contrast-adjusted tint for fills. Accent policy is an explicit later batch. |
| Project and thread tiles | The candidate loaded folder tiles whose rounded faces and semibold names correspond to baseline captures 4–5. Threads showed compact bordered rows, secondary timestamps and the source filter as in capture 1. Build 118 reported that Cloudflare Access sign-in was required for its project and thread reads. The live pair therefore compares drawer chrome; populated historical comparisons use the operator captures. The access message is a separate runtime observation. |
| User cards and navigation | In the designated existing test conversation, short and multiline user messages appeared as raised, trailing cards and Guardian prose remained unframed in light and dark appearances. Opening Projects and closing its drawer returned to the same conversation. Navigating to Library and back to Guardian restored the same thread and the temporary unsent draft. The check text was cleared without sending. |
| Accessibility | With both system toggles temporarily enabled, the light drawer had an opaque face, search had a visible boundary and user cards retained their face, stronger edge and readable text. Both settings were returned to their observed off values. The device returned to light appearance. This combined check covers neither each setting in isolation nor the broader VoiceOver, large-text or iPad matrix. |

### Local captures for operator review

Device Hub saved the following PNGs in the operator's Desktop folder. Images stay outside Git. The two qualification images contain populated project rows.

| Appearance | Capture | Filename | SHA-256 |
| --- | --- | --- | --- |
| Light | Build 118 | Screenshot ScoutNode 12-11-2026 at 12.36.38 PM.png | `83e93184f8272b7961fab20fd018044b461b4ec188431c9258d365aec0ee286f` |
| Light | Recovery | Screenshot ScoutNode 12-11-2026 at 12.36.58 PM.png | `fe5b7c1d0c65b6ec290e3817f78a0335f0c8fcc901c4d73f9b01851a18fcf141` |
| Dark | Build 118 | Screenshot ScoutNode 12-11-2026 at 12.36.23 PM.png | `c89a92dbe95e84ee7fa2fb9e2cfe0d436b46f4a7350cf6095144286d` |
| Dark | Recovery | Screenshot ScoutNode 12-11-2026 at 12.35.48 PM.png | `bc4e3473bcd2e2537bfb2ff7cf405880faeebeb7bf95ecb1fb78a566a736ca2b` |

## Validation and gate

- Focused `swift test --package-path mobile/scout-ios --filter 'ScoutDockPreferencesTests|ScoutDockNavigationTests'` passed 13/13. Full `swift test --package-path mobile/scout-ios` passed 207/207. The package excludes mounted SwiftUI views.
- Unsigned native build passed with `xcodebuild -project mobile/scout-ios/CodexifyScout.xcodeproj -scheme 'Codexify Scout' -configuration Debug -destination 'generic/platform=iOS' -derivedDataPath /private/tmp/scout-axis-material-reconciliation-xcode CODE_SIGNING_ALLOWED=NO build`.
- The established temporary widget-omitting device project built against this worktree. Signature verification and bundle ID check passed before installation. Device inventory after installation listed both `ai.resonantconstructs.codexify.scout.gd01-ipad-proof` 1.0 (1) and the original `ai.resonantconstructs.codexify.scout` 1.0 (118). Only the former received an installation.
- Documentation and Git whitespace checks passed. No authentication, execution, navigation or persistence owner changed. Existing GD-03 proof limits and the earlier unexplained persistence observation remain in the [customization receipt](scout-glass-dock-gd-03-mainline.md).

**Operator visual review pending.** After review, the next proposed batch measures and compresses the composer/Dock region on the qualification app. Compare the same resting and keyboard states before choosing dimensions. The selected-fill discrepancy is recorded for the subsequent accent-sovereignty decision. GD-04 and production release remain **HOLD**.
