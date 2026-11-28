# Tighten conversation minimap notch spacing

Workflow lane: standard

## Context

The conversation minimap ships in `main` (PR #956, then #964 for the
latest-follow and keyboard fixes). The rail is visible and usable, but the
**notches are spread too far apart** in the common case of a short or
medium-length thread. The owner supplied a MiniMax reference capture showing
the intended look: notches grouped into a tight cluster rather than distributed
across the full viewport height.

Why this is requested now: the minimap is already merged and in use, and the
spacing is the remaining visible gap between the shipped Codexify rail and the
reference interaction. The owner wants it corrected deliberately rather than
merged blind.

### Measured current behaviour (proven in live runtime)

Measured against the owner's Air deployment at the time of the capture and
reproduced locally in Chromium against `main` at a 1440x900 viewport with a
900px-tall transcript container.

The rail currently distributes notches across the **entire** container height:

| Turns | Notch pitch (CSS px) | Dash size (CSS px) |
| --- | --- | --- |
| 2 | 900 | 6 x 2 |
| 3 | 450 | 6 x 2 |
| 6 | 180 | 6 x 2 |
| 12 | 81.8 | 6 x 2 |

The first and last notches sit at the extreme edges of the container
(`-1px` and `899px` relative to the transcript container top), so the first
notch is partially clipped above the rail.

Live DOM confirms the shipped markup for a 3-turn thread: three
`[data-testid="conversation-minimap-mark"]` buttons, one marked
`data-active="true"` (`Turn 3, currently reading`), with the roving tabindex
from #964 (`tabindex="0"` on the first mark, `-1` on the rest).

### Measured reference geometry (from the supplied MiniMax capture)

The original owner-supplied MiniMax capture is not available to downstream
reviewers as a cleared attachment. The following evidence is a transcription
from the original observer, not independent image verification. Reconstructed
schematic from that transcription (not to scale):

```text
 94–98   ━ active (blue)
123–127  ─
151–156  ─
180–185  ─
209–214  ─
```

For independent pixel or visual-fidelity review, request an owner-approved
crop limited to the rail (no conversation or account details) and link it in
this packet. Until then, do not claim exact visual parity. The bounded CSS
geometry below is the implementation acceptance target and does not depend on
access to the original capture.

Reported row bands (284 × 340 capture):

| Notch | Row band | Pitch to next |
| --- | --- | --- |
| 1 (active, blue) | 94-98 | 29 |
| 2 | 123-127 | 28 |
| 3 | 151-156 | 29 |
| 4 | 180-185 | 29 |
| 5 | 209-214 | - |

Reference notch pitch is therefore ~28-29 px in capture pixels, and the
notches occupy a **compact cluster** spanning roughly 120px, not the full
capture height.

Note on scale: the reference capture is a zoomed crop at an unknown device
pixel ratio, so the ~29px pitch is a **relative** target, not an absolute CSS
value to copy. The recorded measurements describe a tight, evenly pitched
cluster, not MiniMax's internal layout algorithm.

### Root cause (code-path)

`frontend/src/features/chat/components/ConversationMinimap.tsx` positions each
notch as a percentage of the rail height:

```tsx
const position = markCount === 1 ? 50 : (index / (markCount - 1)) * 100;
// ...
style={{
  top: `${position}%`,
  height: `${100 / markCount}%`,
}}
```

With `markCount` notches the pitch is therefore `containerHeight / (markCount - 1)`,
which grows without bound as the thread gets shorter. This is the direct cause
of the 900px and 450px pitches above.

`frontend/src/features/chat/hooks/useConversationNavigation.ts` already
computes a density budget (`CONVERSATION_RAIL_MIN_MARK_SPACING = 12`,
`CONVERSATION_RAIL_MIN_MARKS = 4`, `CONVERSATION_RAIL_MAX_MARKS = 64`) and uses
it to decide how many **entries** to coalesce. That budget controls the count
of marks, not the distance between them, so it does not affect this symptom.

### Known constraints and non-goals

- The rail must stay stationary while the transcript scrolls, must not cover
  the composer, the latest-turn control, message actions, or the workspace, and
  must remain absent on phone viewports. Do not regress any of these.
- The preview, the committed jump, the single **Back to previous position**
  anchor, and the active-position tracking are all existing, merged, and
  covered by tests. This task changes **visual density only**.
- Not in scope: changing what a notch represents, adding a scrollbar-like
  proportional mapping if the bounded option is chosen, changing the density
  coalescing thresholds, or touching the preview contents.
- The backend pagination discrepancy noted in the post-merge review of #956 is
  unrelated and remains out of scope.

### Evidence posture

- Notch pitch, dash size, edge clipping, and the shipped DOM: **proven in live
  runtime** on the deployed Codexify chat, and reproduced locally in Chromium
  against `main`.
- Reference notch pitch and cluster shape: **reported measurements** from
  the supplied capture; original artifact not independently verified here.
- The specific layout algorithm to adopt: **open design decision** — see
  Goal.

## Goal

Make the notches sit close together, matching the reference's tight clustered
look, while keeping every loaded destination reachable and every existing
interaction intact.

Two viable approaches. The implementer should pick one and state the choice:

- **Option A — bounded proportional.** Keep the current percentage positioning
  but clamp the maximum pitch, so a short thread produces a tight cluster while
  a long thread can span the available mark area. Relative position preserves
  projected turn order; it does not measure transcript scroll offset, message
  height, or elapsed time.
- **Option B — compact turn list.** Lay notches out at a fixed pitch
  (independent of thread length), matching the reference most literally.
  The rail remains an ordered list of projected turns with one highlighted.

Either option must:

- keep the active notch visually distinct;
- keep notches in chronological order;
- keep every loaded destination reachable (a range preview must still expose
  its exact destinations);
- confine the first and last visible dashes to the rail and keep all mark
  hit targets clear of the Back control when it is shown.

This change belongs in
frontend/src/features/chat/components/ConversationMinimap.tsx

## Target files

```
Files:
- frontend/src/features/chat/components/ConversationMinimap.tsx
- frontend/src/features/chat/components/ConversationMinimap.module.css
- frontend/src/features/chat/hooks/useConversationNavigation.ts
- frontend/src/features/chat/__tests__/ConversationMinimap.test.tsx
- frontend/src/tests/playwright/conversation-minimap.spec.ts
- docs/dev/conversation-minimap.md
```

Discovery scope is limited to these files plus read-only inspection of
`frontend/src/features/chat/conversationNavigation.ts` and
`frontend/src/features/chat/ChatView.tsx`. Inspect the latter to confirm the
canonical minimap mount and eligibility gates, without editing it. If the
presentation change requires editing either read-only file, stop first. Explain the dependency and request explicit scope approval, or defer
the projection change to a separately authorized follow-up. Do not use the
closeout as a substitute for approval.

## Acceptance criteria

- At a 900px-tall transcript container, adjacent notches in 2-turn and 3-turn
  threads have a center-to-center vertical pitch of at most 32 CSS px and a
  visible vertical edge-to-edge gap of at least 2 CSS px. The gap requirement
  prevents touching or overlapping marks, including taller rendered notches.
  The current 900px and 450px pitches are the failing baseline.
- The dash size stays at least 6 x 2 CSS px so a notch remains visible and
  hoverable.
- Both edge dashes are fully inside the visible rail. The current `-1px`
  top offset is the failing baseline. Reserve space for **Back to previous
  position** whenever it is visible: the last mark's hit target must end
  above or at the button's top edge, and the button must not intercept the
  pointer at the last dash.
- The active notch remains visually distinct from inactive notches.
- Notches remain in chronological order.
- Every loaded destination remains reachable: the dense-history range preview
  still exposes its exact destinations, and the range preview stays a bounded
  scrollable list.
- Hover and focus still open the preview without scrolling or fetching.
- A committed jump still reaches the correct stable message, and **Back to
  previous position** still restores the prior reading position, including
  after older messages are prepended.
- Keyboard operation is unchanged: the rail keeps its single tab stop,
  `Enter`/`Space` enters the preview for the focused mark's range, and
  `Escape` returns focus to the originating mark.
- Phone viewports still show no minimap and no hidden focusable controls.
- The existing phone, tablet-touch, reduced-motion, thread-switch, and
  prepending browser scenarios still pass unchanged.
- Update `docs/dev/conversation-minimap.md` with the chosen spacing behavior
  and the verified status of the previously merged minimap (#956 and #964).
  Replace stale worktree-only claims; distinguish baseline observations on Air
  from the current patch's tested, merged, or deployed state. Do not make a
  release or deployment claim for this correction without corresponding proof.
- No new API calls and no new persistent state.
- The change is confined to presentation. It does not alter the projection
  semantics, message identity, canonical runtime tokens, or the UI token law.

## Validation

```
Validation:
- pnpm --dir frontend/src exec vitest run features/chat/__tests__/conversationNavigation.test.ts features/chat/__tests__/ConversationMinimap.test.tsx features/chat/__tests__/ChatView.navigation.test.tsx features/chat/__tests__/ChatView.loop-guards.test.tsx features/chat/__tests__/GuardianChat.message-pagination.test.tsx
- pnpm --dir frontend/src exec playwright test --config playwright.config.ts tests/playwright/conversation-minimap.spec.ts
- pnpm --dir frontend/src exec eslint --max-warnings=0 features/chat/components/ConversationMinimap.tsx features/chat/hooks/useConversationNavigation.ts
- pnpm run build
- pnpm --dir frontend/src exec tsc -p tsconfig.app.json --noEmit
- git diff --check
```

The Vitest command must report 75 or more passing tests with no failures.
Playwright must pass all 10 existing scenarios unchanged and the new
pitch-measurement scenario: at least 11 passing scenarios, with no failures or
skips.

Run these commands from repository root after installing the pinned dependencies
from the lockfile and hydrating the tracked LFS inputs. ESLint checks only the
TypeScript/TSX files. The repository production build runs Vite's CSS Modules
pipeline on the mounted minimap stylesheet; it must pass without CSS
compilation errors or warnings in the touched stylesheet. It is not a
style-policy linter or a substitute for rendered geometry checks.

Run the same typecheck on the clean implementation base and the candidate with
matching dependencies and compiler options. Capture both diagnostic lists.
Match diagnostics by repository-relative path (or global scope), TypeScript
code, message, and source location, accounting for line shifts using the diff.
Preserve duplicate occurrences when comparing. Any unmatched candidate
diagnostic is a regression, even if the total count stays the same or falls.
The 120 errors observed on `784bbc368` are a historical reference, not an
acceptance threshold.

A regression test must assert the bounded pitch directly, by reading the
rendered notch geometry rather than by asserting on a CSS string, so that a
future change cannot silently re-open the gap. The browser suite must gain a
scenario that measures both center-to-center pitch and the edge-to-edge gap
for each adjacent pair in a real browser. Compare the first dash's top edge
and the last dash's bottom edge against the rail's visible bounds for both
2-turn and 3-turn fixtures. In a dense fixture, commit a jump while Back is
hidden, wait for Back to appear, then compare the final mark's hit-target
bottom with the Back button's top. Hit-test the center of the final rendered
dash with `elementFromPoint` (the hit must be that mark or its descendant) and
verify the final destination can still be selected by pointer. Keep the test
valid for both layout options and avoid forced clicks.

Report environment limitations separately from failures. In a restricted local
runtime, Chromium may only launch with `--single-process`, and that build
cannot be reused across browser contexts, so each Playwright scenario may need
its own invocation to obtain a fresh browser. If that is needed, report it as
an environment limitation and report each scenario's individual result.

## Git add

```
git add frontend/src/features/chat/components/ConversationMinimap.tsx frontend/src/features/chat/components/ConversationMinimap.module.css frontend/src/features/chat/hooks/useConversationNavigation.ts frontend/src/features/chat/__tests__/ConversationMinimap.test.tsx frontend/src/tests/playwright/conversation-minimap.spec.ts docs/dev/conversation-minimap.md
```

## Git commit

```
git commit -m "fix(chat): tighten conversation minimap notch spacing"
```

## Expected closeout fields

- Summary of changes
- Files changed
- Every listed validation command and its status (passed, failed, or not
  run/incomplete), including Vitest and Playwright counts, rendered pitch/gap,
  first/last containment and Back clearance, TypeScript lint, production CSS
  build, paired typecheck diagnostics, and `git diff --check`.
- Documentation follow-through: identify the file updated and state what was
  verified, changed, or explicitly deferred. Report the status of any separately
  requested cleared reference crop.
- Which option (A or B) was chosen, and why
- The measured notch pitch before and after, in CSS px, and the viewport used
- Git commit hash
- What Axis should add to his KB

Warnings must be reported separately from failures. Environment limitations must
not be presented as successful validation.

## Board metadata

- Lane: standard
- Priority: normal
- Owner: Codex
- Target status after completion: Ready for review
- Dependencies/blockers: none
- Review expectation: standard PR review

## Source evidence links

- docs/dev/conversation-minimap.md
- https://github.com/Resonant-Jones/Codexify/pull/956
- https://github.com/Resonant-Jones/Codexify/pull/964
- https://github.com/Resonant-Jones/Codexify/pull/956#issuecomment-6531717934
- frontend/src/features/chat/components/ConversationMinimap.tsx
- frontend/src/features/chat/hooks/useConversationNavigation.ts
