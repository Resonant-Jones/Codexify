# Refinement-01 — Scout mobile conversation reading surface

Starting revision `b7472cc9f8287c93c58dd3adbb613a4d82a01e48`, branch `codex/scout-gd01-mainline`. On 2026-12-10 Resonant Jones explicitly ratified bounded GD-03 acceptance for refinement progression with its outstanding limitations and authorized this slice. The operator then approved adding `ScoutTranscriptView.swift` to the exact file boundary. Full GD-03 acceptance remains pending. GD-04 and release remain **HOLD**.

## Ownership and changes

`GuardianChatView.swift` owns the conversation List and message/artifact wrapper. Its message rows now have explicit 16-point horizontal and 8-point vertical insets, with a plain List removing the accumulated grouped-list perimeter. Each row retains a centered maximum reading width of 760 points for larger windows. Narrower layouts use the available safe-area width. Status actions, refresh, message identities and ordering retain their existing paths.

`ScoutVisualStyle.swift` owns GuardianMessageRow and its existing request-width Layout. Compact user messages now use a 78% width cap in place of 85%, retaining right alignment, natural short-message sizing and wrapping. Regular non-accessibility layouts retain the existing two-thirds fraction. Guardian responses retain their broad unframed presentation, speaker attribution and timestamps.

`ScoutTranscriptView.swift` owns Markdown block rendering. Paragraph/block separation now starts at 12 points and prose line spacing at 3 points, both scaled relative to body text. Existing semantic heading fonts, list markers, nested-depth indentation, links, text selection and source actions remain in place. Tables now receive their inset from ScoutPanel alone, removing the additional inner Grid padding. Code and tables retain their horizontal ScrollViews and semantic panel boundaries. Generative artifacts retain their existing renderer dispatch.

The changes are presentation-only. Composer, Dock, keyboard, navigation, scoped preference, authentication, submission, execution and recovery implementations were left intact. Source comparison supplies this boundary evidence. It cannot establish all runtime behavior across devices.

## Automated validation

- `swift test --package-path mobile/scout-ios` passed 207 tests with zero failures. SwiftPM excludes SwiftUI Views, limiting these results to package regression evidence.
- The requested unsigned generic iOS Debug build passed using `/private/tmp/scout-refinement-01-xcode`.
- The existing temporary development project also built successfully with the established signing configuration and widget omission. Updated only `ai.resonantconstructs.codexify.scout.gd01-ipad-proof` on ScoutNode and launched it. Build 118 uses its separate identifier and was not replaced.
- Documentation validation and diff checks are required before the receipt commit.

## Physical observations

Device Hub displayed the existing synthesizer test conversation on ScoutNode, an iPhone 16 Pro running iOS 27.3. No inference was submitted. Screenshots were displayed in the qualification chat without adding private transcript captures to the repository.

Before the update, the dark-appearance numbered response began approximately 37 points inside the phone's visible left content edge. After the update it began approximately 16 points inside that edge. The same existing numbered response occupied visibly more width, with preserved numbering and bold item labels, greater line separation and an unframed Guardian surface. A short user message sized to its text and attribution. A multiline request remained right-aligned and constrained. Long code remained inside its outlined panel and the phone viewport. Vertical transcript scrolling reached both the older long code and the latest existing response. A horizontal code-pan attempt did not establish reliable horizontal scrolling and remains unverified.

Light appearance, increased system text sizing, physical landscape/iPad geometry, a wide table and keyboard cycling remain unverified at this entry. The implementation retains dynamic semantic fonts, scalable prose spacing, horizontal structured-content scrolling and safe-area layout, but those source properties do not substitute for physical checks. Existing GD-03 limitations and the unexplained earlier persistence observation remain in the GD-03 receipt.

## Review boundary

Visual acceptance belongs to the operator. This slice implements the reading-layout portion of the [mobile refinement brief](scout-mobile-refinement-brief.md). Unified composer, Dock geometry, atmosphere, global outlines, haptics and deferred destination/gesture decisions require subsequent scoped work. No ADR amendment or campaign redesign is proposed.
