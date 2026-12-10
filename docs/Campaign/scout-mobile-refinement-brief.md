# Scout mobile refinement brief

Recorded 2026-12-10 at the direction of Resonant Jones. This brief captures the operator-selected mobile design direction for post-GD-03 refinement and subsequent task preparation. The authorized documentation task establishes this reference. Engineering implementation, deferred product decisions, feature acceptance and release promotion require their respective approvals. GD-04 and production release remain **HOLD**.

## What was learned

Physical handling of Scout exposed the importance of readable responses, coordinated composer and Dock placement, and reliable tactile feedback. The operator reported that hard outlines create visual noise and that the light gradient treatment feels too strong and inexpensive. These are operator design reactions. The desired document-like response surface, continuous composer, lower Dock placement and appearance-specific atmosphere are design hypotheses selected for refinement. Their usability and accessibility effects require future implementation and observation.

The recorded device evidence includes Dock/composer separation, keyboard hiding and restoration, navigation restoration, staged preview/list synchronization, drag reorder and insertion, intentional empty Dock, Settings recovery, controlled relaunch, and active-turn customization with response readback. Evidence applies to the observed installation and paths. Bounded GD-01/GD-02 acceptance was explicitly ratified for campaign progression. GD-03 has implementation and qualification evidence with operator acceptance pending. Swipe dismissal, VoiceOver, physical scope-transition dismissal and physical rejected-save feedback retain their recorded limits. The earlier unexplained persistence discrepancy remains unresolved.

These findings derive from the [integrated GD-01/GD-02 qualification](scout-glass-dock-gd01-gd02-integrated-qualification.md) and [GD-03 receipt](scout-glass-dock-gd-03-mainline.md), including their dates, operator reports and proof limitations. Current source ownership resides in the existing Guardian presentation shell, composer flow, navigation owner, typed shortcut registry and scoped preferences. Future work should inspect those owners at its actual starting revision.

## Current design direction

Five principles guide subsequent mobile refinement.

- **Content first.** Guardian responses should read as documents, occupying nearly the available width within comfortable mobile margins. Give prose, lists, code and long answers room to breathe and scroll. Determine exact margins through device review, safe areas and text-size testing.
- **Asymmetric conversation.** Keep user messages constrained and side-aligned, visibly distinct from Guardian's broad reading surface. Preserve clear speaker identity and message boundaries while reducing the visual weight of response containers.
- **Quiet chrome.** Reduce or remove hard outlines around most mobile controls. Use hierarchy, spacing, material, shape and contrast to communicate affordances. Essential focus, selection, status and accessibility cues must remain legible.
- **Atmospheric identity.** Preserve Scout's visual character while giving the reading surface priority. Dark appearance may use deeper, more atmospheric gradients. Light appearance should use a lighter, restrained treatment concentrated away from the main reading area. Tune each appearance independently and check foreground contrast over its actual background.
- **Tactile interaction.** Long-press customization should give haptic confirmation when the interaction is recognized. Record this as a requirement for future interaction work and qualification. Basic customization must remain operable through accessible controls.

The composer should form one continuous bar directly above the Dock. Integrate its controls into that surface while preserving their functions, accessible targets and multiline expansion. Coordinate actual geometry and safe-area layout so the composer, Dock and software keyboard occupy appropriate regions throughout presentation and dismissal.

Nest the Dock visually against the iPhone's bottom bowl and device curvature. Review larger dimensions and a stronger bottom presence on physical hardware. Derive placement from safe areas and available geometry. Preserve the intentional empty state, keyboard-driven hiding and pushed-detail behavior as requirements for later refinement.

This is a mobile-specific adaptation. Reading width, thumb reach, device curvature, keyboard behavior and touch feedback should determine the composition. Desktop styling supplies context, while mobile placement and interaction require their own decisions and proof.

## Immediate refinement candidates for later tasks

A later bounded task may address response width and asymmetric message composition, the single-bar composer, bottom Dock geometry, reduced outlines, and independently tuned light/dark atmosphere. Those tasks should state exact source boundaries and measurable device checks before implementation. Visual targets include readable long responses, clear user-message attribution, accessible composer controls, coordinated multiline and keyboard layout, and recognizable selected destinations in both appearances.

Reuse the GD-01 registry, navigation actions and device-local profile/account preference scope, the GD-02 mounted Dock and layout coordination, and the GD-03 staged editor and commit behavior. Preserve conversation, selected project/thread, draft and accepted-task continuity. Guardian retains account and execution authority. Existing authentication, persistence and navigation contracts continue to govern.

## Deferred interaction and product decisions

Preserve the following for the deliberate design review between customization acceptance and final adaptive qualification.

| Direction | Decision needed before implementation |
| --- | --- |
| Direct rearrangement on the mounted Dock | Define entry, staging, commit/cancel and accessible alternatives while reusing the existing preference foundation. |
| Long-press without drag for customization | Define reliable recognition, haptic confirmation and its relationship to direct manipulation. |
| Press-and-slide destination selection | Define continuous selection feedback, activation timing, cancellation and compatibility with customization gestures. |
| Haptic feedback | Define confirmation and selection events, platform behavior and accessible complementary feedback. |
| Explore as a discovery and customization surface | Decide destination admission, responsibilities and relationship to existing Settings recovery. |
| Dedicated Projects destination alongside the sidebar | Review the current campaign contract, which opens the existing Projects browser, and explicitly approve any navigation change. |

This brief preserves these ideas for review. The original campaign exclusions and accepted navigation contract remain in force until the operator approves a scoped change. Explore and dedicated Projects admission require explicit product decisions. Continuous sliding selection must remain compatible with later customization design.

## Campaign and reference status

This brief informs post-GD-03 refinement within the existing Glass Dock campaign. Existing campaign nodes, acceptance criteria, evidence receipts and unresolved observations retain their authority and history. The deliberate design review precedes final adaptive qualification. GD-04 remains gated and release remains **HOLD**, as governed by [current state](../architecture/00-current-state.md).

The polished mockup direction and physical-device reactions are design references. No immutable mockup asset or pixel specification is attached to this task. Future implementation should identify the selected reference artifact and resolve dimensions, spacing, typography, material and accessibility behavior against actual hardware. This brief establishes direction without claiming pixel-level fidelity or new device qualification.

## Capture validation

This documentation capture requires `python3 scripts/validate_docs.py` and `git diff --check`. Automated application runtime tests do not apply to this docs-only change. No ADR amendment is proposed. Subsequent implementation requires its own bounded authorization and validation.
