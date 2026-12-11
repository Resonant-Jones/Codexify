# Refinement-03 — atmosphere, glass and quiet chrome

Starting revision `56b34b509122052134982da487a68c609b197509` on `codex/scout-gd01-mainline`. Resonant Jones approved the corrected manifest and supplied the latest references. Candidate implementation and available physical evidence are recorded below. Operator visual acceptance remains pending. GD-04 and release remain **HOLD**.

## Reference status

Primary material reference, with the operator's lower-luminance, directional-gradient and soft-shadow corrections, is `/Users/resonant_jones/Downloads/a_polished_ultra_detailed_dark_ios_style_ui_mocku.png`. The supplied `/Users/resonant_jones/Downloads/a_high_quality_photorealistic_ui_mockup_showing_t.png` is a supporting comparison of the same Guardian and customization composition. Earlier `/Users/resonant_jones/Downloads/Smoothdock.png`, `Lightmode.svg` and `darkmode.svg` supply supporting geometry context. All are external read-only references. Their depicted Feed/Spaces admission, maximum shortcut count and editor text confer no implementation authority. Existing eligible shortcuts and empty-order semantics govern.

## Owners and implementation

`ScoutAccentTheme.swift` retains user-selected accent authority, tint contrast calculation and the existing dark directional treatment. Light gradient strength is reduced from 0.68 to 0.22 in normal contrast and from 0.40 to 0.12 in increased contrast, blending toward its neutral base. Both appearances now start at the top and fade to neutral by the existing 35% stop. The exposed readingBackground derives from the same canvas base, without introducing a separate palette or preference. No wallpaper behavior or new background mode is added.

`ScoutVisualStyle.swift` remains the shared material owner. Floating surfaces default to soft shadows and a very low-opacity directional highlight over native regularMaterial. Explicit filled controls retain their fill. Focused controls and Increased Contrast retain boundaries. Reduce Transparency and Increased Contrast select the existing opaque fallback. User-message surfaces now reuse this style instead of accumulating separate rim, bezel, highlight and perimeter layers. Ordinary ScoutPanels use tonal separation and soft shadow; selection, Increased Contrast and secondary structured panels retain boundaries. Native toolbar controls continue using system styling.

`GuardianChatView.swift` retains layout ownership. The composer and Dock reserved regions use the same opaque canvas-base background, extended through the lower container safe area. Their adjacent backgrounds form continuous full-width coverage without a new overlay or inset reservation. The composer remains above the Dock. Empty order, keyboard and pushed-path conditions retain their previous control flow. Existing reading margins and width constraints remain intact.

The mounted Dock and staged preview are icon-only. Mounted buttons retain their textual accessibility labels and selected traits, and selected destinations retain a localized shape in addition to tint. Preview icons gain explicit accessible names. Catalog text, arrow operations and all session operations remain. The preview loses its enclosing capsule. Catalog operation rows use the shared floating material. The editor canvas follows the same directional accent theme. Done/Cancel, drag logic, reset, scoped commit guards and invalidation observers are unchanged.

The navigation bar now requests visible native material. The title inset has full-width system-background coverage behind its existing title chip, avoiding transcript interference without adding header height. Existing header actions remain. ContentView and ScoutTranscriptView require no edits. Markdown semantics, code/table scrolling and response control implementations are preserved.

ADR-064's separation of material expression, accessibility and persistence responsibilities is retained. No material control, new appearance authority or ADR amendment is introduced. No new motion is introduced.

## Validation

Focused Dock tests passed 13/13; the full Swift package suite passed 207/207. The requested unsigned generic iOS Debug build passed with `/private/tmp/scout-refinement-03-xcode`. SwiftPM excludes SwiftUI Views, so tests are regression evidence rather than visual qualification.

The established signed widget-omitting development project built successfully and updated only `ai.resonantconstructs.codexify.scout.gd01-ipad-proof` on ScoutNode. Device inventory continues listing the separate original Scout build 118. Inventory establishes installation metadata, not byte identity. No inference was submitted.

Documentation validation and diff checks are required before commit.

## Physical observations and limits

Device Hub showed the updated app in light appearance. The root canvas had a restrained top accent fading into white, with an icon-only unframed Dock and localized Guardian selection. The designated existing synthesizer conversation loaded. User messages, attribution and structured code remained visible, with the broad Guardian reading surface intact. Vertical scrolling moved long code behind the bottom reserved area; transcript content was absent behind the composer and Dock. Header actions and title remained readable with background coverage.

Settings opened the existing editor. Its icon-only preview and named catalog remained visible. Dragging Library from third onto first updated both preview order and catalog rows. Cancel returned to Settings and the same conversation, preserving the saved configuration. Screenshots were displayed in the qualification chat; private conversation captures were not added to the repository.

Earlier Refinement-02 observations and its receipt provide the before state, including the outlined surfaces and icon-plus-label Dock. These are dated comparisons, not measured pixel-fidelity or contrast proof. The mockups establish design direction only.

Active Increase Contrast and Reduce Transparency settings have not yet been independently established. The operator was asked to confirm them. Visible borders therefore cannot be attributed to default styling. Physical default-outline quality, dark appearance, accessibility fallback switching, larger text, spoken navigation names, multiline/keyboard cycles, intentional empty-order geometry, Library material behavior and pushed-detail return remain unverified in this pass. iPad and broader landscape combinations remain for GD-04. No newly observed functional failure was established in the inspected light conversation and editor paths.

## Remaining review

The operator must review material quality and the mounted composition, including default and accessibility appearances. Existing GD-03 qualification limits and the earlier persistence discrepancy remain recorded in the original receipt. Source edits preserve execution, navigation, authentication, preference and staged-session authority; source inspection cannot establish every live invariant.

Direct manipulation, sliding selection, haptics, Explore, dedicated Projects, Feed/Spaces admission, Glyph Mode and wallpaper remain deferred to their separately scoped decisions. GD-04 and production release remain **HOLD**.
