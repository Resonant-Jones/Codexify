# Scout SwiftUI to Android visual references (2026-11-19)

Reviewed SwiftUI presentation references for Scout Android UI work. Android visual qualification is pending. Beta remains HOLD.

## Source and ownership

- Eleven operator-supplied Scout SwiftUI captures dated November 19, 2026, each 941 × 2048 px. IDs 01–10 are dark and 11 is light. The accent is one user-selectable configuration.
- The Android reference branch starts at campaign revision `bca3db962cd93c3a37f3a68e089cf2120b244fe6`, which already contains the first reference commit. Its parent `e5ad679e51dfaecdcf962f3bb01540d5fabc7604` records the completed functional campaign.
- The verified iOS source tree is `2daaf3ad76b8b087447e1f0a2131e4ee7244456c`. It identifies the code consulted for the translation. The private package does not identify the build that produced the screenshots.
- Original captures, derivatives and their asset manifest are retained privately; this public map is text only.
- The [visual contract](SCOUT_ANDROID_VISUAL_CONTRACT.md) defines the composition and emulator checks for the first Guardian slice.

## Reference map

| ID | Reference | What the Android translation must preserve |
| --- | --- | --- |
| 01 | Guardian empty, dark | Edge-to-edge accent canvas, floating top controls, centered invitation, project chooser, bottom composer |
| 02 | Drawer: Threads | Full-height overlay; segmented tab, search, project/source filtering, round rows, conversation beneath |
| 03 | Projects drawer · text only | Project segment, selected row state with continuous accent fill, new-project action and consistent drawer geometry |
| 04 | Expanded drawer navigation | Guardian, Feed, Library, Spaces and Settings hierarchy, with thread browsing below |
| 05 | Feed loading | Top rail, loading panel, deferred surfaces displayed truthfully |
| 06 | Library Gallery, dark · text only | Category pills, section metadata, two-column media containers and captions |
| 07 | Library Documents · text only | Repeating full-width rounded document rows, icons, labels and provenance |
| 08 | Library Widgets · text only | Bounded widget preview cards, saved version labels and explicit activation |
| 09 | Spaces unavailable | Honest centered unavailable state on the shared shell |
| 10 | Settings · text only | Grouped account, appearance, connection and advanced authentication controls |
| 11 | Library Gallery, light · text only | Independent light-theme surfaces, contrast, stroke, captions and gradient placement |

## Privacy and interpretation

The five approved derivatives were inspected against their sources. IDs **02 and 04** replace thread titles and row dates with neutral examples. IDs **01, 05 and 09** retain generic app content and were re-encoded without metadata. Use the derivatives as presentation evidence. Use synthetic data for future Android fixtures.

IDs **03, 06, 07, 08, 10 and 11** use descriptions and source digests. Their inherited derivatives either obscure the selected project treatment or retain account-specific Library counts, widget content, or Settings state. Obtain the private sources from the operator for visual comparison when needed.

Public integration intentionally excludes the reference images, their manifest, and the original off-main Git ancestry.

## Implementation sequence

The first implementation owns Guardian's transcript-first shell, overlay drawer, and IME-aware composer. The [source ownership and QA sections](SCOUT_ANDROID_VISUAL_CONTRACT.md#4-guardian-workspace-first-implementation-slice) identify the Android entry points and state owners. Feed, Library, Spaces, and Settings keep their own follow-on visual slices.

This presentation reference is subordinate to accepted Codexify architecture, canonical design tokens, Scout endpoint and account contracts, and ADR-069.
