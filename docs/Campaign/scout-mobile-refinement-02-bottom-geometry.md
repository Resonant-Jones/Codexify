# Refinement-02 — unified composer and bottom Dock geometry

Starting revision `a12ea3d23d99e6a2c127a2f45dfc2885e3cd85db` on `codex/scout-gd01-mainline`. Operator review of the mounted composition remains pending. GD-04 and release remain **HOLD**.

## References and ownership

The primary polished composition reference is `/Users/resonant_jones/Downloads/Smoothdock.png`. Supporting concepts are `/Users/resonant_jones/Downloads/Lightmode.svg` and `/Users/resonant_jones/Downloads/darkmode.svg`. These supplied read-only files are external to the repository and have no repository-relative asset paths. The [mobile refinement brief](scout-mobile-refinement-brief.md) governs functional direction. The PNG supplies continuous-composer and unenclosed-Dock direction; the SVGs supply supporting composition context. Their gradient ideas remain for later material review.

`GuardianChatView.swift` owns ScoutConversationBar, the mounted Dock and its conditional bottom safe-area inset. The inset remains inside the existing NavigationStack root workspace, outside the existing thread and draft composer insets, following the GD-02 correction. `ScoutVisualStyle.swift` owns the shared floating-surface drawing. ContentView needs no edit.

## Implementation

The composer now has a single continuous rounded surface with 16-point horizontal margins, a 760-point maximum width, four-point internal and vertical spacing, and a 28-point continuous corner radius. The options button and multiline input share this surface. The existing send control retains localized emphasis. Separate options and text-field backgrounds are removed. Control minimums, semantic fonts, input focus, enabled conditions and all action closures remain intact.

The inspected composer exposes options, message input and a send/progress control. Its options sheet retains send-only, request-response and applicable pending-response status actions. No independent microphone, model picker or stop control was present in this composer owner. Existing capabilities were preserved through their current paths.

Dock destinations distribute across the available width, capped at 760 points. The enclosing surface and its inset padding are removed. Selected destinations retain localized capsule emphasis. Four points above the Dock and zero extra bottom padding replace the outer capsule padding and bottom margin. The system bottom safe area remains authoritative, without model-specific offsets or ignored gesture regions. The composer and Dock continue using the existing nested safe-area layout, with their actual view heights determining space. Multiline input remains limited to five visible lines before internal input scrolling.

Keyboard-visible, pushed-path and intentional-empty-order conditions are unchanged. The mounted Dock retains its registry, preference ordering, accessible labels, selected traits and customization actions. The staged editor retains its existing illustrative preview; it shares identity and order semantics rather than the mounted Dock's new outer geometry.

The floating surface gains an opt-in border suppression argument used only by the composer and its send control. All prior callers retain their default border behavior. Increased Contrast retains a visible boundary. Existing Reduce Transparency fallback remains in force. No new animation or motion behavior was added. Refinement-01 message margins, width caps and Markdown changes are preserved.

## Validation and physical evidence

Focused Dock tests passed 13/13 and the full Scout package suite passed 207/207. The requested unsigned Debug generic iOS build passed using `/private/tmp/scout-refinement-02-xcode`. The established temporary widget-omitting project also built with existing development signing, updated the separate `ai.resonantconstructs.codexify.scout.gd01-ipad-proof` installation on ScoutNode and launched successfully. SwiftPM excludes SwiftUI Views, so package results supply regression evidence only.

Earlier Device Hub screenshots from Refinement-01 show separate options/input/send islands and the narrow enclosed Dock. After this update Device Hub showed the saved Projects, Guardian, Library order distributed across the bottom region, localized Guardian selection and no outer Dock capsule. Opening the existing thread showed the continuous composer with its options and send controls. A subsequent landscape view also displayed that composition. The phone changed orientation during observation, preventing a reliable same-position vertical measurement. No numerical improvement is claimed. No inference was submitted.

Multiline/keyboard cycles, touch handling across all controls, empty-order geometry, pushed-detail return, light appearance and increased text sizing remain pending physical verification. The existing saved-order and customization entry were visible. Broader iPad, landscape and accessibility qualification remains open. These observations do not establish all requested physical acceptance criteria.

Documentation validation and diff checks are required before commit. The [GD-03 receipt](scout-glass-dock-gd-03-mainline.md) retains its outstanding observations, including the earlier persistence discrepancy.

## Boundaries and review

The source diff changes presentation geometry and the two targeted surfaces. Navigation, authentication, scoped preference storage, draft ownership, submission, execution and recovery implementations retain their existing authority. No ADR amendment is proposed. Source preservation and package regression results do not prove every live runtime path.

Refinement-03 gradient placement, optical glass, broader outlines and atmospheric material remain deferred. Direct manipulation, continuous sliding selection, haptics, Explore, dedicated Projects and Glyph Mode require separate decisions and authorization. This receipt requests operator visual review and establishes no feature acceptance or release promotion.
