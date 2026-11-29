# Scout Android visual translation contract

November 19, 2026. Internal presentation reference. The eleven original Scout SwiftUI captures are private. [Reviewed subset and provenance](README.md)

## 1. Purpose and boundary

Bring the proven Kotlin/Jetpack Compose Scout client into the same coherent visual and interaction family as native Scout on iOS. Preserve the current Android Guardian/API, authentication, task, transcript, widget, and asset pathways. This is a presentation translation, not a second implementation of Guardian or a change in the canonical contract.

Use accepted architecture and current source to resolve runtime behavior. Guardian owns durable account state, conversations, tasks and Library data. Current Android code and receipts establish existing client behavior. Current SwiftUI source explains the interaction intent, and the captures show visual composition. Use synthetic data in fixtures. Record discrepancies before changing an existing interaction. [Scout/Vault remote contract](../../../../../docs/architecture/ios-scout-vault-remote-contract.md) · [Android completion audit](../../../../../docs/architecture/proofs/scout-android-campaign-completion-audit.md)

The red/orange accent shown in these captures is a configurable instance of Scout's accent theme, not a brand identity constant. Both light and dark screenshots are authoritative for material behavior. The objective is functional/visual coherence, not pixel-perfect transplantation of iOS system widgets into Android.

## 2. Source capture inventory

The private ZIP defines the eleven captures and their stable IDs. Each is 941 × 2048 px. The separate Codex conversation capture and material outside the package manifest are excluded. The package includes no existing-transcript, keyboard-open, wide Android or second-accent image. Capture those states for visual QA on Android using synthetic fixtures and the current SwiftUI interaction source. [Source digest and publication map](ASSET_MANIFEST.tsv)

| ID | File in private pack | Surface | Visual contract | Publication caution |
| --- | --- | --- | --- | --- |
| 01 | `01-guardian-empty-dark.png` | Empty Guardian | Full-bleed gradient canvas, small upper-corner controls, centered empty-state invitation, project selector above bottom composer | Low-risk layout reference; still operator-provided |
| 02 | `02-drawer-threads-dark.png` | Threads drawer | Full-height left overlay, underlying conversation visible/dimmed at right, segmented Threads/Projects, search, project selector, source filters, rounded thread rows | Contains actual thread titles |
| 03 | `03-drawer-projects-dark.png` | Projects drawer | Same drawer, Projects selected, selected-project row in accent and clear project creation action | Reveals project names |
| 04 | `04-drawer-navigation-dark.png` | Expanded navigation drawer | Primary Guardian/Feed/Library/Spaces route group, Settings separated, thread browser beneath | Reveals thread titles |
| 05 | `05-feed-loading-dark.png` | Feed | Shared top rail, load/refresh cards, clear labeling of deferred surfaces rather than fake data | Relatively low-risk |
| 06 | `06-library-gallery-dark.png` | Gallery | Title/subtitle and refresh, scrollable filter pills, two-column rounded media cards, secondary metadata | Includes personal/gallery imagery |
| 07 | `07-library-documents-dark.png` | Documents | Same Library chrome, vertically stacked rounded document rows, file icon, name, provenance and chevron | Contains opaque document identifiers |
| 08 | `08-library-widgets-dark.png` | Widgets | Same Library chrome, bounded saved-widget preview tiles, title and version metadata, activation separate from static preview | Contains widget content/labels |
| 09 | `09-spaces-unavailable-dark.png` | Spaces | Centered honest unavailable state on shared gradient shell | Relatively low-risk |
| 10 | `10-settings-dark.png` | Settings | Sheet-like grouped controls, account, appearance, connection and advanced authentication, with visible Done and section spacing | Contains connection/account state |
| 11 | `11-library-gallery-light.png` | Light Gallery | Independent light-material treatment with comparable hierarchy, outlines and gradient placement | Includes personal/gallery imagery |

## 3. Shared visual grammar

**Canvas.** Fill the viewport behind content. Use an accent-aware gradient and distinguish light and dark base surfaces. The dark capture concentrates the accent near the top and the light Library capture near the bottom. Compose owns the gradient rendering and Android owns system chrome. Use semantic roles from the generated Kotlin adapter, the existing user accent preference and native contrast-aware surface derivation. The current Compose theme exposes a dark scheme only. The future shell must supply a verified light treatment in the same theme bridge. Escalate any genuinely missing shared role to the canonical registry through a separate authorized change. [Canonical token philosophy](../../../../../docs/architecture/canonical-token-philosophy.md) · [Compose token bridge](../../../app/src/main/java/ai/resonantconstructs/codexify/scout/design/ScoutTokenTheme.kt)

**Chrome.** The mobile top rail uses compact, floating circular left/right controls rather than a permanent title-heavy Android toolbar. The left affordance opens the drawer and the right presents currently implemented auxiliary actions. Secondary routes show a compact centered title. Controls must sit within real Android safe insets, not at hardcoded iPhone screenshot coordinates.

**Layers and materials.** Differentiate the open canvas, a modal/overlay drawer, grouped settings panels, outlined document rows, gallery/widget tiles, selected pills, and active focus states. The drawer is an overlay, not a replacement destination. Material shape, translucency, stroke, and elevation must degrade gracefully when reduce-transparency or high-contrast settings demand opaque rendering.

**Typography.** Establish three distinct scales: an expressive but sparse empty-state phrase, route/section heading text, and legible body/secondary metadata. Honor Android font scaling rather than fixed screenshot pixel dimensions. Avoid clipping important labels at 200% text scaling. Truncate long titles thoughtfully, and keep full content available from the actual detail screen.

**Color.** Selected controls use the current accent; unselected controls remain neutral. At least two accent choices and both light/dark modes must be tested. Color alone must never encode selection, authorization, loading, or failure.

**Density.** Drawer, overflow, composer options and send require at least 48 dp touch targets even when their visible icons are smaller. Use generated spacing and radius roles. Compose dp and Android window insets determine geometry at each density. One token registry governs shared design values.

## 4. Guardian workspace (first implementation slice)

**Entry.** Guardian is the primary starting surface. Replace the full-page navigation index with the conversation canvas and keep Feed, Library, Spaces, Server Status and Settings reachable. An unsaved or unauthenticated connection must present an appropriate route to Settings and use the existing send and read gating.

**Empty conversation.** In the empty/draft state, keep the invitation near the perceptual center of the usable content area. When the soft keyboard appears, avoid letting the invitation or navigation obstruct the composer. An active thread replaces this empty state with the real persisted transcript, not sample text.

**Composer.** Anchor it above Android's IME and navigation inset. Keep the project picker directly above it and keep the selected project and draft when opening or closing the drawer, visiting an auxiliary screen or recreating the Activity within the same restored connection scope. Existing profile and account changes retain their current clearing rules. The SwiftUI plus opens message options. On Android expose the existing **Save message only**, **Request a reply** and **Check reply status** actions when applicable. Send has a labeled, disabled state for an empty or unavailable draft and follows the existing send-and-request path. Preserve pending-task feedback, write acknowledgment and duplicate guards. [SwiftUI composer and drawer](../../../../scout-ios/Scout/Views/GuardianChatView.swift)

**Transcript.** Use as much width as the device safely permits, with appropriate readable text bounds. Existing Markdown, tables, code, Mermaid, OpenUI and widget surfaces keep their rendering and security semantics. On scroll, messages may travel under translucent top chrome with a legible fade/scrim, but controls must remain reachable and accessible. No layout transition may recreate an active widget merely to change its container.

**Drawer.** On compact phones, open a left full-height overlay sized to the available window (with a constrained maximum appropriate to the width) and dim the underlying conversation. Show a header, the optional primary route group, a Threads/Projects segmented control, a search field, a project selector, source filters when relevant, and a scrollable list. Preserve the nested navigation hierarchy. Dismiss with Back, outside tap or the existing supported gesture. Keep accessibility focus inside while open, restore focus on dismissal, and prevent taps reaching the conversation beneath. Switching the Threads/Projects segment resets only segment-specific search, not account, draft, or transcript state.

**Project and source states.** Selected project and source have a distinct shape/stroke plus accent fill. When a thread list is filtered or empty, show a truthful state without inventing results. Project creation and thread creation use the existing authorized commands and confirmation pattern.

**Adaptive larger screens.** Prefer a side-by-side navigation plus workspace arrangement where the current Android implementation supports it; do not lock the phone overlay design to tablets. Resizing should not discard the active draft, task observation, or widget instance. Keep single source-of-truth conversation state.

### First-slice source ownership

| Responsibility | Current owner and boundary |
| --- | --- |
| Entry and route state | [MainActivity.kt](../../../app/src/main/java/ai/resonantconstructs/codexify/scout/MainActivity.kt) mounts the token theme and `ScoutConnectionRoot`. The root in [ScoutConnectionSettingsScreen.kt](../../../app/src/main/java/ai/resonantconstructs/codexify/scout/ui/ScoutConnectionSettingsScreen.kt) coordinates route, auxiliary destination, Back, and connection-scoped state. [ScoutFoundationScreen.kt](../../../app/src/main/java/ai/resonantconstructs/codexify/scout/ui/ScoutFoundationScreen.kt) owns the current landing index. |
| Shared top controls and drawer | [ScoutWorkspaceActions.kt](../../../app/src/main/java/ai/resonantconstructs/codexify/scout/ui/ScoutWorkspaceActions.kt) owns current Back and overflow controls. The future drawer uses the root's destination routing and the existing thread and project controls below. |
| Threads, transcript and composer | [ScoutConversationScreen.kt](../../../app/src/main/java/ai/resonantconstructs/codexify/scout/ui/ScoutConversationScreen.kt) owns the thread pane, transcript, draft and composer. [ScoutConversationBrowser.kt](../../../app/src/main/java/ai/resonantconstructs/codexify/scout/conversation/ScoutConversationBrowser.kt) owns the scoped client state, sends and recovery. [ScoutComposer.kt](../../../app/src/main/java/ai/resonantconstructs/codexify/scout/conversation/ScoutComposer.kt) owns the draft and phase rules. Reuse them when rearranging surfaces. |
| Theme | [ScoutTokenTheme.kt](../../../app/src/main/java/ai/resonantconstructs/codexify/scout/design/ScoutTokenTheme.kt) maps generated tokens to Compose. [ScoutAppearance.kt](../../../app/src/main/java/ai/resonantconstructs/codexify/scout/design/ScoutAppearance.kt) owns the configurable accent preference. |

## 5. Other routes (reference contract for subsequent slices)

**Feed.** Reuse the top rail, canvas and panel materials. Show persisted task receipts and inspectable navigation where supported. Distinguish loading, empty, error, partial and successful reads. The capture shows a rounded wait panel, a separate deferred-capability panel and an inactive refresh affordance while loading. Use current Guardian and Android evidence for what is actually deferred. The capture's legacy wording does not supersede the existing receipt and task observation paths. [SwiftUI Feed](../../../../scout-ios/Scout/Views/ActivityStreamView.swift)

**Library.** Use the route title and a separate Library heading, supporting metadata, refresh action, horizontally scrollable category pills (`All`, `Gallery`, `Documents`, `Widgets`) and a clear selected state. A section heading may carry a trailing count when the current projection supplies one. Gallery uses inset, aspect-respecting media frames inside rounded two-column phone cards with the title and secondary origin label below the frame. The light treatment keeps this nested geometry with a light card surface, a distinct inset media surface and darker text. Documents use full-width rounded outlined rows, a leading file icon, a title that wraps, quiet provenance beneath and a trailing chevron. Saved Widgets use bounded outlined tiles with an inset preview above the title and version. Require explicit activation, preserve sandbox and account boundaries, and keep sound opt-in. All data values, media and labels inside the content slots come from the current Library projection. [SwiftUI Library](../../../../scout-ios/Scout/Views/ArtifactsView.swift) · [SwiftUI visual style](../../../../scout-ios/Scout/Views/ScoutVisualStyle.swift)

**Spaces.** Center an unavailable icon, heading and supporting text in the shared canvas. The surface describes the current unavailable state. [SwiftUI Spaces](../../../../scout-ios/Scout/Views/SpacesView.swift)

**Settings.** Use a grouped sheet or corresponding Android-native modal destination, with a visible Done or Close action. The Account panel groups session status and sign-out when applicable. Appearance groups the accent picker and reset. Connection groups server, reachability status and change-connection actions. Advanced authentication is a separate navigable row. A raw hex input belongs in an advanced editing flow if supported. Derive account status from current evidence and keep Guardian sign-out, Access admission and transport reachability distinct. [SwiftUI Settings](../../../../scout-ios/Scout/Views/SettingsAuthView.swift)

## 6. Accessibility, transitions and state

Verify content and functional controls at standard and 200% font scale; in light and dark; with at least two distinct accents; with the software keyboard shown/hidden; in compact phone width and a wider viewport. Ensure controls remain visible above system bars; horizontal filter pills can scroll rather than shrink labels into illegibility. Honor reduced motion/transparency, large touch targets, TalkBack labels and focus management.

Route changes, drawer expansion, activity recreation, process relaunch and keyboard transitions must not change Guardian task authority or incorrectly report successful persistence. Existing evidence-backed Android state and credential flows must be preserved.

## 7. Explicit quality gates

Capture these states on a real Android emulator with neutral test content. Combine states when the resulting capture shows each asserted detail. Record Android API level, viewport in dp, density, font scale, theme, accent, IME state and source revision in the comparison report.

| Capture | Visual and interaction checks |
| --- | --- |
| Empty Guardian, IME hidden | At 320–360 dp portrait, Guardian is the starting view, with the invitation centered in the usable area and a project selector immediately above the bottom composer. The inset-safe upper controls remain reachable. Send is disabled for an empty draft. Compare ID 01. |
| Empty Guardian, IME shown | Focus the field and type a synthetic draft. The entire field and send control remain above the visible keyboard. Close and reopen the drawer and keyboard, then verify the same project and draft. |
| Existing persisted transcript | Open a thread using fixture-backed Guardian data. Keep its title, messages and composer distinct while scrolling. Verify that selecting the row opens the matching thread and retains existing message and completion actions. Compare the current SwiftUI transcript source, since the package has no transcript capture. |
| Threads drawer | At compact width, see the dimmed conversation at the trailing edge. Verify search and project/source filters, visible selected states, and row selection. Back and a tap outside dismiss and restore focus to the drawer control. A tap on the scrim must not activate underlying controls. Compare ID 02. |
| Projects drawer | Verify segment selection, project search, accent fill plus a check or equivalent non-color indication, and the existing creation action. Select a project and verify the composer uses that scope. Switching segments affects the search only. Compare ID 03's description or the operator-held source. |
| Expanded route navigation | Visit Guardian, Feed, Library, Spaces and Settings via the drawer or its auxiliary actions. Verify the active destination is evident and close Settings or Server Status back to the existing draft. Compare ID 04. |
| Enlarged text | At 200% font scale and compact width the drawer can scroll, essential controls and selected states remain readable, every key action has a usable target, and the composer still clears the keyboard. Verify TalkBack focus stays in the modal drawer and returns on dismissal. |
| Wide viewport | At 840 dp or wider, check side-by-side navigation and conversation for clipping and usable reading width. Resize back to compact with a draft and verify profile, thread, project and draft state survive in scope. |
| Dark and light | Capture the same shell state in each mode. Check gradient direction, surface separation, contrast for text and actionable icons, and opaque alternatives with reduced transparency or increased contrast. |
| At least two accents | Capture the same selected controls and canvas with two distinct accent values. Verify the accent changes the intended controls and gradient, and that icons, labels, strokes and selected-state cues remain legible. |

Exercise Activity recreation with a drawer, selected project and draft. Verify the existing pending-reply recovery and acknowledgment tests still cover submission and readback semantics. Compare the paired views by screenshot and interaction state, identify matches and intentional Android differences, and record any failed checks. Keep private comparison material local. A green build verifies compilation. The emulator captures and interactions establish visual acceptance, while separate runtime receipts establish Guardian communication.

For subsequent Library/Settings work, compare the relevant screenshots separately, including Gallery cards, Documents rows, Widgets version cards, dark/light material differences and Settings sections. Preserve live Guardian and account-scope proof separately; no screenshot test establishes backend behavior.

## 8. Privacy, provenance and repository policy

The Codexify repository is public and tracks PNG through Git LFS. Raw screenshots 02, 03, 04, 06, 07, 08, 10 and 11 can reveal conversation titles, personal images, file names or account state. Treat all 11 as non-public until explicitly reviewed. Do not commit these original bytes, the private ZIP, or private UI fixtures to any public branch.

The recommended durable repository location for the **approved/sanitized** reference set is:

`mobile/scout-android/design/reference/scout-ios-2026-11-19/`

The [README](README.md) provides the text-only reference map and lineage. The image package and manifest are retained privately.

Do not replace private imagery with public AI-generated content that could be mistaken for actual Scout screenshots. Use synthetic/neutral demo text in any repo-visible screenshot. Review the staged patch and `git lfs ls-files` before commit. The design contract may be committed as text once reviewed, without committing screenshots that contain user data.

## 9. Out of scope

No Guardian backend, account/authentication, persistence, API schema, chat task semantics, task recovery, route semantics, widget execution authority, release posture or supported-Beta changes. No new global UI token source. No third-party concept image reference. No claim of iOS pixel identity. No need for a complete visual overhaul in the first slice: Guardian shell, drawer and composer precede other screens.

## 10. Completion interpretation

A successful first Guardian visual slice provides a default transcript-first entry surface, reference-grounded top chrome, functional overlay drawer, accessible IME-safe composer, dark/light and accent responsiveness, and preserved existing Android functional tests. It should visibly resemble the source SwiftUI composition while behaving naturally on Android. Gallery, Feed, Spaces and Settings visual follow-through are separate bounded slices, not hidden acceptance criteria for the first slice.
