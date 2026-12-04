# Scout Android Guardian visual conformance audit

Audit date: 19 November 2026
Android source revision audited: `644e13c1292cad3c2917b1ad75ef81bb1cf73105` (branch `codex/scout-android-guardian-workspace`)
iOS specification source revision: `a58f66263abae6f4d546800b40b0537cd669da56`
Specification index SHA-256: `5a339ce564c3359885912a46013900b212679d330ff287a151383ae80309c5fc`
Machine-readable findings: [GUARDIAN_NATIVE_CONFORMANCE_FINDINGS.v1.json](GUARDIAN_NATIVE_CONFORMANCE_FINDINGS.v1.json)

Verdict: **READY WITH OPERATOR DESIGN DECISIONS**

This audit does not modify Android application source, canonical design tokens, or the Scout iOS implementation. It produces an evidence-backed deviation list and a prioritized remediation backlog.

---

## 1. Purpose and scope

The Guardian workspace was translated into Compose before the Scout Native Design Language v1 was extracted from the iOS source. This audit asks a different question from the earlier `GUARDIAN_ANDROID_COMPARISON.md`: not "does Android look like the captured iOS screens", but "does every specified relationship in the frozen design language hold in the Android implementation".

In scope: the Guardian workspace, the navigation drawer, the provider/source selector, the composer, and the shared visual treatments those four surfaces depend on. That is 48 specification components, each of which carries an explicit disposition in the findings index.

Out of scope, per the task: Feed, Library, Spaces and Settings; feature completeness; the canonical token registry; and any change to application code.

The scope boundary matters in one specific way. Several findings describe a component that does not exist in Android at all — the model selector, the pending-reply section, the message bezel. These are recorded as deviations against their specification components, not as feature requests.

---

## 2. Source and specification revisions

| Item | Value |
| --- | --- |
| Android audit baseline | `644e13c1292cad3c2917b1ad75ef81bb1cf73105` |
| Android branch | `codex/scout-android-guardian-workspace` |
| iOS specification source | `a58f66263abae6f4d546800b40b0537cd669da56` |
| Specification status | READY WITH DOCUMENTED DESIGN DECISIONS |
| Resolved index SHA-256 | `5a339ce564c3359885912a46013900b212679d330ff287a151383ae80309c5fc` |
| Design language SHA-256 | `f58935d79241c0c361d434273074abcb0dacc896986929f95516c4ded547e9c4` |
| Evidence ledger SHA-256 | `851339d5a9d58ebaf824838c9b3f779bbf565cfeb13356d6518a683e2e80236d` |

The audit ran in an isolated documentation worktree branched from the baseline commit. The Android implementation worktree was preserved unmodified.

---

## 3. Evidence availability

### 3.1 Specification artifacts

All three supplied artifacts were verified by SHA-256 against the archive's own manifest, and the resolved index JSON was additionally checked for syntax and for its declared source revision. The index's own `source_revision` matches the expected `a58f66263abae6f4d546800b40b0537cd669da56`, and its `specification_status` matches `READY WITH DOCUMENTED DESIGN DECISIONS`. No Git LFS pointer was involved; the JSON was resolved.

### 3.2 Android build and unit tests

```
./gradlew --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process \
    :app:assembleDebug :app:testDebugUnitTest
BUILD SUCCESSFUL in 30s
42 actionable tasks: 42 executed
```

Unit tests: **132 total, 0 failures, 0 errors, 0 skipped** across 26 result files. The same count the prior campaign recorded.

### 3.3 Rendered emulator evidence

Rendered evidence came from an Android 15 (API 35) ARM64 AVD named `scout-api35-guardian-visual`, at build `AE3A.240806.019`.

Provenance was established by hash, not by assumption. The APK installed on the device was pulled and hashed to `a10729de63442fceb872600b29049186acf081d4cd9ce2339678f9e8d22d077f`, which is byte-identical to the debug APK that `GUARDIAN_ANDROID_COMPARISON.md` records for this baseline commit, and to the APK still present in the Android implementation worktree. The renders therefore depict the audited revision.

A debug rebuild from the same source produces a different hash (`31d5d483…`) because Android debug builds are not bit-reproducible; they embed build timestamps and a per-machine debug keystore. The identity claim is therefore against the recorded baseline artifact, which is the artifact that produced the captures, not against a fresh rebuild.

Configurations captured:

| Configuration | Resolution | Density | Logical width | Font scale | Appearance |
| --- | --- | --- | --- | --- | --- |
| compact | 900 × 1960 | 400 dpi | 360 dp | 1.0 | light |
| wide | 1800 × 1200 | 320 dpi | 900 dp | 1.0 | light |
| enlarged text | 900 × 1960 | 400 dpi | 360 dp | 2.0 | light |

Three configurations of the application were captured. No capture of the application in the dark appearance was obtained; §15 records the consequence.

Interaction was driven from the live `uiautomator` semantics tree rather than fixed coordinates, so each capture lands on the intended control.

### 3.4 Evidence integrity: what was excluded and why

The capture directory accumulated two runs with different numbering, and a content hash of every file showed that some names held the same image. Every one of the 21 files was therefore hashed and then inspected individually — a filename was never assumed to describe its content — before any capture was cited.

Twelve files failed verification and were **excluded from the audit's evidence claims**:

| Files | What they actually show | Why excluded |
| --- | --- | --- |
| `07-compact-composer-keyboard.png` | The launcher's application search with the system IME open | Not the application |
| `07-compact-enlarged-text.png` | The device home screen | Not the application |
| `08-compact-enlarged-text.png` | The launcher's application list at enlarged text | Not the application |
| `08-compact-light.png`, `09-compact-dark.png` | The device home screen | Not the application |
| `09-compact-light.png` | The launcher's application list | Not the application |
| `11-compact-dark.png` | The launcher's application list | Not the application |
| `06-compact-composer-keyboard.png` | The empty-Guardian screen; byte-identical to `01-compact-guardian-empty.png` | No keyboard is shown |
| `02-compact-guardian-transcript.png`, `03-compact-drawer-threads.png`, `04-compact-drawer-projects.png` | The empty-Guardian screen; byte-identical to one another | No transcript, Threads drawer or Projects drawer is shown |
| `06-compact-source-selector.png` | The empty-Guardian screen, differing from the three above only in the pressed state of the drawer-toggle button (0.42 percent of the frame) | No source selector is shown |

Seven of the excluded files depict the device launcher rather than the application. Five more are Scout renders that do not show the state their name claims. The remaining nine files depict the Scout application in distinct states and are the only ones cited: `01-compact-guardian-empty.png`, `02-compact-drawer-threads.png`, `03-compact-drawer-projects.png`, `04-compact-drawer-destinations.png`, `05-compact-drawer-destinations.png`, `05-compact-source-selector.png`, `10-wide-guardian.png`, `11-wide-drawer.png` and `12-compact-drawer-enlarged-text.png`.

This is the reason the audit does not claim rendered evidence for the composer-with-keyboard state, for a live transcript, or for a live dark appearance. Those findings are marked on source inspection instead. The excluded files also mean that no rendered claim in this audit rests on a launcher or launcher-list pixel, and that every measured value quoted below is traceable to one of the nine verified files.

### 3.5 What could not be verified

- **Live transcript rendering.** The emulator carried no Guardian profile, so no persisted conversation could be opened. Message-row geometry is assessed from source, not from pixels.
- **Material appearance.** The specification states that Apple's material kernel and backdrop blur are platform-owned and that final composited contrast is unresolved. Android renders an opaque panel, so optical comparison is not possible in principle.
- **Rendered dark canvas.** No capture of the application in the dark appearance exists in the evidence set, so the dark rendering of the canvas gradient cannot be compared with the specification (recorded as `SCA-GUARD-057`, UNVERIFIED). The source-level assessment of the dark branch is `SCA-GUARD-010`.
- **Physical-device quality.** No device evidence, as previously recorded.

---

## 4. Component coverage matrix

All 48 in-scope components have an explicit disposition. The distribution:

| Disposition | Count | Meaning |
| --- | --- | --- |
| DEVIATION | 46 | Differs from a source-backed rule without an approved exception |
| CONFORMANT | 4 | Satisfies the specified relationship |
| PLATFORM_VARIATION | 3 | Differs in mechanism, preserves the intended relationship |
| DESIGN_DECISION_REQUIRED | 2 | Cannot be resolved from the specification alone |
| UNVERIFIED | 2 | Evidence is insufficient to decide |

| Severity | Count |
| --- | --- |
| BLOCKING | 0 |
| MAJOR | 18 |
| MINOR | 30 |
| INFORMATIONAL | 9 |

By area. The component column sums to the 48 in-scope components and the deviation column counts components carrying at least one `DEVIATION` finding; both are computed from the findings index.

| Area | Components | With a deviation | Notes |
| --- | --- | --- | --- | --- |
| Guardian workspace | 13 | 10 | Canvas edge derivation and gradient anchoring, floating-surface shadow, message width ratio, bezel, pending reply |
| Navigation drawer | 12 | 11 | Scrim alpha, edge rim, header placement, action gating, gesture |
| Provider/source selector | 4 | 2 | Brand marks absent, options clipped at compact width |
| Composer | 9 | 8 | Field radius and line count, perimeter and gaps, control diameter, labels, options sheet |
| Shared treatments | 10 | 8 | Panel and selection strokes, accessibility modes, thread and project tiles, thread title |

The full per-component detail is in the findings index. Every entry carries the specification evidence IDs, the Android source path and symbol, the state and viewport it applies to, the expected rule, the observed implementation, a measured difference where one exists, and a recommended resolution.

---

## 5. Guardian workspace findings

### 5.1 The canvas edge is a literal, and in light appearance it is anchored at the wrong end — `SCA-GUARD-010`, `SCA-GUARD-024`

The specification derives the canvas edge colour by starting from a blend of 0.52 in dark or 0.68 in light and decrementing by 0.01 until the edge luminance reaches a target (at most 0.14 in dark, or the luminance of neutral sRGB 0.60 in light). The gradient then runs edge at position 0, base plus 0.21 of the edge difference at 0.19, base at 0.35 and 1.

Android applies a flat `lerp(background, accent, 0.24f)` in dark and `0.22f` in light. There is no luminance-targeted blend, no decrement loop, and no gradient stop structure. That is `SCA-GUARD-010`.

The two appearance branches also disagree with each other about where the accent belongs, and this one is visible in the render. The dark branch builds `Brush.verticalGradient(listOf(wash, colors.background), endY = fadePx)`, which puts the accent wash at gradient position 0 — the top of the canvas, as the specification requires. The light branch builds `Brush.verticalGradient(0.62f to colors.background, 1f to wash)`, which puts the base first and the wash last, so the accent is anchored at the **bottom** of the workspace and the top of the canvas is plain white. That is `SCA-GUARD-024`.

Sampling the verified light-appearance captures confirms it. In `01-compact-guardian-empty.png` the canvas is RGB(255, 255, 255) at every sampled height from 0.02 to 0.62 of the canvas, and the accent wash begins immediately after that point, growing to RGB(236, 246, 255) at 0.90. `10-wide-guardian.png` shows the same shape at a different viewport: white to 0.61, then RGB(254, 255, 255) at 0.62 and RGB(236, 246, 255) at 0.90. The onset falls at 0.62 of the canvas height in both viewports, which is exactly the `0.62f` stop of the light branch, so the rendered result is fully accounted for by the source.

The consequence is that the accent-derived edge that identifies the Guardian canvas is absent from the top of the screen and rendered at the opposite end instead. The specified base at 0.35 is observed as plain white, but the specified base at 1 is not, because the bottom of the canvas carries the accent wash. The visible magnitude is modest — the wash is a 0.22 blend — but the relationship is inverted, and the fix is one brush expression.

The 21-step interaction tint in `ScoutTokenTheme.kt` is by contrast largely correct — it follows the specified step count, direction, 4.5:1 threshold and endpoint fallback — so the specification's tint rule is honoured while its canvas-edge rule is not. The dark appearance could not be confirmed against a render and is recorded separately as `SCA-GUARD-057`.

### 5.2 The user message is not a raised object — `SCA-GUARD-017`

Section 3 of the design language names the raised request as a primary identity trait: "A request reads as a raised object on the trailing side."

The specification gives that treatment precise geometry — a 3 pt bezel, a 0.75 pt or 1.5 pt stroke, three concentric continuous radii of 20, 20 minus the rim inset and 17, 12 pt inner padding, a face gradient from top-leading to bottom-trailing, outer diagonal and reversed rim gradients, and a shadow of radius and offset 1.5.

Android renders a plain `Surface` with a 20 dp corner radius, a `surfaceVariant` fill and a 1 dp outline. None of the bezel geometry, gradients or shadow is present. This is the largest optical gap in the transcript.

The bezel geometry, gradients and shadow are portable. Apple's material kernel and blur are not, and the specification itself assigns those to the platform, so this gap can be closed on Android without reproducing anything Apple-specific.

### 5.3 The user message width does not follow the specified ratio — `SCA-GUARD-016`

The specification has user requests hug their content up to two thirds of the proposed width for regular text, and 85 percent at accessibility text sizes, with a documented responsive rule for the switch.

Android fixes the width at `fillMaxWidth(0.84f)` for all text sizes. At regular text the Android bubble is therefore materially wider than specified, and the accessibility-scale adaptation never occurs. Assistant messages are full-width and leading, which conforms.

### 5.4 Floating controls have no elevation — `SCA-GUARD-020`

The specification gives floating surfaces a black 14 percent shadow of radius 4 and offset 2, hidden only under reduced transparency, plus an inside stroke with a defined priority order.

Android's composer and top controls are flat Material surfaces with a 1 dp outline. The rendered captures show the plus, send and overflow controls without any elevation, so they read as outlined circles rather than raised material.

### 5.5 The pending reply is reduced to a status label — `SCA-GUARD-030`

The specification calls for a distinct transcript section during a pending reply: a leading Guardian headline, a secondary "Reply in progress" caption, selectable verbatim provisional text, 12 pt gaps and padding, and a hidden separator. An empty provisional text uses a waiting indicator, and the progress row is a small spinner hidden from accessibility at a 16 pt gap.

Android surfaces the pending reply as a composer status line. The wording distinction between waiting, preparing and writing is implemented, which is the conformant part; the transcript section, the verbatim selectable text and the spinner are absent.

### 5.6 No draft greeting gap — `SCA-GUARD-023`

The greeting is centred, bold, scrollable and suppressed when the viewport is too short, all conformant. The specified 12 pt gap between the greeting and the status line beneath it is absent.

---

## 6. Navigation drawer findings

### 6.1 The scrim is materially darker than specified — `SCA-GUARD-002`

The specification states the scrim is black at 0.40.

Android uses `Color.Black.copy(alpha = 0.56f)`. Measured over the light canvas, the dimmed region renders RGB(112, 112, 112), an effective alpha of 0.561. The conversation behind the drawer is therefore dimmed 40 percent harder than the specification intends. This is a one-constant change and the highest value-per-effort correction in the audit.

### 6.2 The drawer width uses a different relationship — `SCA-GUARD-001`

The specification's content width is `min(330, 0.82 * W) - 6`, so the painted surface saturates at 330 pt once the viewport passes 402.44 pt.

Android uses `minOf(viewportWidth * 0.83f, 360.dp)`. Measured painted width at 360 dp is 298.8 dp against the specified ratio's 295.2 dp — a 3.6 dp difference at this width. The difference widens as the viewport grows, because the implementation's ceiling is 360 dp against the specification's 330 pt, and the saturation points differ (433.7 against 402.44).

### 6.3 The exposed edge carries no rim — `SCA-GUARD-003`

The specification draws the drawer's exposed edge with two open paths stroked 1.5 pt at 0.75 pt and 3.75 pt insets, with quadratic bends of `max(0, 22 - d)`, an inner stroke at 0.6 rim opacity, and `systemGray3` in light or `semantic.panelBezel` in dark. No drawer shadow or bloom is authored.

Android uses Material's stock `ModalDrawerSheet` with a 40 dp corner radius on the trailing corners and a flat background fill. The double stroke, the quadratic lip and the panelBezel rim are all absent, and Material adds its own sheet elevation, which the specification explicitly does not author.

This is the single most visually defining trait of the iOS drawer, and reproducing it means writing a custom shape rather than configuring Material's. It also carries a live decision: see 6.6.

### 6.4 The header scrolls with the content — `SCA-GUARD-011`

The specification requires a fixed header and divider above the scroll viewport, with the lazy stack below carrying 6 pt gaps, 12 pt vertical, 2 pt leading and 8 pt trailing insets, all clipped to a continuous 20 pt radius.

Android implements the whole drawer as one `LazyColumn` whose first item is the header and divider, so the header scrolls away with the content instead of staying fixed. Item spacing is 8 dp against the specified 6 pt, the column is padded 16 dp horizontally against 2/8 pt, and there is no 20 pt content clip. The tab track also differs: a fully rounded `CircleShape` surface at `surfaceVariant` rather than a 20 pt radius track at 8 percent primary, with no 220 pt width ceiling.

### 6.5 The action row ignores the profile condition — `SCA-GUARD-026`, `SCA-GUARD-039`

The specification says the action row appears when profile data exists or the tab is Threads; with a profile it holds New Thread, the project menu on Threads or a spacer on Projects, and Refresh Threads; without a profile, Threads shows only the project menu and Projects shows no action row at all.

Android renders the row unconditionally on both tabs. Without a stored profile the Threads tab still shows the new-conversation and refresh controls, and the Projects tab shows an action row where the specification calls for none. The rendered Projects capture shows the new-conversation and refresh controls with an empty centre.

### 6.6 Large-display docking is an unresolved design decision — `SCA-GUARD-004`

This is the structural difference the task singled out for judgement.

The specification is unambiguous on the facts: the drawer is an overlay at every width, there is no independent drawer minimum and no regular-width docking branch, and the width saturates at 330 pt. The implementation has a second presentation: above 840 dp the drawer docks as a permanent 320 dp column beside the workspace, and the conversation is padded by the drawer width. The 900 dp capture shows the drawer occupying the leading 320 dp with no scrim.

The specification also states, in its own open-questions section, that whether a large-display implementation should dock "requires a separate design decision", and the extracted review records this as a design decision requiring approval rather than a defect.

The correct disposition is therefore **DESIGN_DECISION_REQUIRED**, not DEVIATION. This audit does not recommend changing Android to overlay mode. What the audit does record is that the two implementations are currently unreconciled, and that the specification's invariant — the frame never docks navigation — is stated in a way that presumes docking is not yet permitted. If the operator approves docking, the specification needs to be extended to describe it; until then the current layout is an unapproved divergence rather than a defect to fix.

The same decision governs the tablet frame (`SCA-GUARD-051`), which the specification scopes to iPad only and which Android does not implement at any width.

### 6.7 Drawer focus and dismissal — `SCA-GUARD-013`, `SCA-GUARD-028`

Focus moves to the drawer's close button rather than the header, and the specified "Application navigation and conversations" region label is absent, so assistive technology cannot identify the drawer as the navigation region. Background-stack accessibility suppression, scrim-tap and Back dismissal, and focus restoration to the sidebar trigger all conform.

Android's `gesturesEnabled` is true only while the drawer is open, so there is no leading-edge swipe to open it, where the specification describes a 12 pt edge recogniser. Dismissal by drag is present with Material's thresholds, which is an acceptable platform variation.

### 6.8 Route and Settings styling — `SCA-GUARD-014`, `SCA-GUARD-032`, `SCA-GUARD-034`, `SCA-GUARD-042`

Route order (Guardian, Feed, Library, Spaces) and the separation of Settings and Server conform. The route rows carry no 18 pt glyph slot at all, the shared route capsule shape is used where a continuous 20 pt radius is specified, and the Settings row is rendered through the same component as the routes rather than in its own plain, rectangular, glyph-bearing style.

---

## 7. Source-selector findings

### 7.1 The brand marks do not exist in the Android resource set — `SCA-GUARD-005`

The specification defines the four options as 44 × 44 capsule targets in the order All (semibold caption), CodexifyMark, OpenAIMark and AnthropicMark, where the three marks are template-tinted images fitted into 18 × 18 and **replace the visible text**. The accessible labels are All, Codexify, ChatGPT and Claude.

Android renders text labels All, Scout, OpenAI and Anthropic. The repository's drawable directory contains exactly two files — `ic_scout_drawer.xml` and `scout_launcher_foreground.xml`. There is no CodexifyMark, OpenAIMark or AnthropicMark asset to tint, so this is an asset-availability gap rather than a rendering difference.

Three of four options therefore substitute visible text for the specified mark, and the second and third accessible labels are Scout and OpenAI where the specification names Codexify and ChatGPT.

### 7.2 The fourth option cannot be selected — `SCA-GUARD-006`

This is the most functionally consequential finding in the selector.

The specification states there is no option scroller and no per-item truncation override, that the track is a zero-gap row with a flexible spacer and four adjacent 44 × 44 targets, and that at accessibility text the entire track is replaced by a native labelled Source picker.

Android's source row is a `horizontalScroll` capsule. At 360 dp the rendered capture reads "Source | All | Scout | OpenAI | Anthro" with the last option cut off by the drawer's trailing edge; the measured track extent is 266.4 dp against the specification's 303.8 pt nominal. At 200 percent font scale the truncation is worse.

A source that cannot be reached by touch is a functional defect, not a cosmetic one. The remedy is to remove the scroller and lay out the four targets so all of them fit, plus add the accessibility-text replacement picker.

### 7.3 Unselected ink — `SCA-GUARD-040`

The specification has each source button supply only shape and selection, so its unselected foreground resolves to primary for the caption and the three marks. Android renders unselected options in the neutral text colour, so the options do not read as accent-tinted controls on the track.

---

## 8. Composer findings

### 8.1 Field geometry — `SCA-GUARD-007`

The specification's composer row has a 12 pt perimeter and 12 pt gaps ordered plus, flexible text, send. The field grows from 1 to 5 lines with 12 pt x padding, 9 pt y padding, a 44 pt minimum height and a **20 pt** default RoundedRectangle radius. The nominal field width is `W - 136` (24 perimeter + 24 gaps + 88 buttons), giving 254 pt at W = 390.

Android uses 8 dp gaps, `maxLines = 3`, and `RoundedCornerShape(scoutRadius * 2)`, which is 40 dp — twice the specified radius. The measured field is 216 dp wide and 56 dp tall at a 360 dp viewport, which matches Android's own arithmetic (360 − 32 − 16 − 96) and not the specified `W - 136` rule, which would give 224 dp at the same width.

### 8.2 Control diameter — `SCA-GUARD-012`

Plus and send are 48 dp against the specified 44 pt. The canonical token `components.handheldControlMinimum` is 44 and is generated into the Android adapter, but these controls bypass it.

48 dp is the Android platform minimum touch target and is a defensible adaptation, but it contradicts the shared token the specification references. This is flagged for an explicit operator decision rather than a unilateral change, since the earlier Android visual contract independently required 48 dp touch targets — the two documents genuinely disagree.

### 8.3 Send affordance and labels — `SCA-GUARD-009`, `SCA-GUARD-043`

The specification calls for a headline `arrow.up` in the send circle, or a working spinner while a turn is working, with the idle label "Send message and request Guardian response", the working label "Sending message" and the spinner label "Sending".

Android uses a chevron rather than an arrow, keeps the chevron during work, and signals the working state through a status line above the row. The send accessible label is the shorter "Send"; the field and plus labels conform exactly.

### 8.4 Options presentation — `SCA-GUARD-019`

The specification describes a native sheet with a grabber, a Done action of at least 44 pt and 240/medium detents. Android uses an anchored `DropdownMenu` carrying exactly the three specified actions, and correctly clears input focus on open. The action set conforms; the presentation is an anchored popup rather than a sheet, which is recorded as a platform variation with the caveat that the operator should confirm it satisfies the options intent.

### 8.5 Composer state — `SCA-GUARD-025`

The phase vocabulary, the pending-disables-sending rule and the working-phase definition all conform. The writable-phase set is broader than specified: `Saved`, `ReplySaved`, `ReplyFailed` and `ReplyCancelled` also admit editing, where the specification names only idle, message rejected and model unconfirmed.

### 8.6 The model rail does not exist — `SCA-GUARD-015`, `SCA-GUARD-044`, `SCA-GUARD-045`, `SCA-GUARD-046`, `SCA-GUARD-047`

The specification defines a model selector with a 44 pt minimum-height trigger, a scrollable catalog in catalog order with a draft Default option, selected rows with a checkmark and semibold body, a restore-focus rule on dismissal, a defined label vocabulary, and a warning glyph for an unconfirmed change. The rail admission rules distinguish a remote-session draft (project chooser plus model trigger), another valid profile (project chooser only) and a saved thread (model scope and confirmed project name).

No model selector, model row, model state or model trigger exists anywhere in the Android implementation. A search for model selector, model trigger, model row and model control across the main source set returns nothing. The composer can express project scope only, so the specified project-plus-model pairing cannot be represented, and the saved-thread rail is entirely absent.

This is the largest single conformance gap and should be scoped as its own slice. It depends on a live model-listing contract that is outside this audit's scope and should be confirmed before scheduling.

---

## 9. Shared geometry and styling findings

### 9.1 Accessibility modes are unimplemented — `SCA-GUARD-037`

The specification treats increased contrast and reduced transparency as first-class rendering inputs, and repeatedly states which treatments change and which stay. Section 16 adds that increased contrast alone retains the floating control's shadow while reduced transparency removes it.

No increased-contrast or reduced-transparency state is read anywhere in the Android implementation; the only appearance switch is `isSystemInDarkTheme`. Every accessibility-mode rule in the specification is therefore currently unreachable on Android.

This is a cross-cutting prerequisite: the floating surface, panel, frame, selection and canvas-edge rules all have accessibility branches. It should be scoped before the findings that depend on it.

### 9.2 Selection treatment — `SCA-GUARD-022`

The selected-item fill uses the raw accent and a contrast-selected ink, which conform. Two differences remain: the inside-stroke alpha is fixed at 0.65 where the specification asks for 0.20 outside increased contrast, and the accent shadow of alpha 0.38 or 0.28 at radius 6 and offset 2 is absent.

### 9.3 Thread tile — `SCA-GUARD-008`

The 20 dp corner radius conforms. Selection, however, changes both the fill and the outline where the specification says outline only; the row renders a two-line title plus a summary where the compact variant is a single tail-truncated line; and the padding is 16 dp on all sides against the specified 8 pt vertical and 12 pt horizontal.

### 9.4 Thread title — `SCA-GUARD-027`

The title is fully rounded rather than a 20 pt continuous radius, uses `titleMedium` rather than a headline, is padded 16/8 pt against 12/6 pt, does not apply the 520 pt maximum width, and carries no refresh action.

### 9.5 Project tiles and picker — `SCA-GUARD-052`, `SCA-GUARD-053`, `SCA-GUARD-033`

The trailing check on the selected project conforms. The tiles lack the folder, the 56 pt minimum height, the 12/6 pt padding and the 4 percent primary face. The picker is an anchored dropdown rather than the specified sheet, and its leading entry reads "All projects" rather than "General".

### 9.6 Search field — `SCA-GUARD-018`

The search field uses a 20 dp radius against the specified 12 pt microRadius, presents its string as a floating label rather than as a placeholder, and omits the trailing ellipsis from the specified "Search threads…" wording. The magnifying glass is correctly hidden from accessibility.

---

## 10. Accessibility and adaptive-layout findings

| Concern | Status |
| --- | --- |
| Increased contrast rendering | Unimplemented (`SCA-GUARD-037`) |
| Reduced transparency rendering | Unimplemented (`SCA-GUARD-037`) |
| Accessibility text replacing the source strip | Unimplemented (`SCA-GUARD-006`) |
| Accessibility text stacking the tab segments | Unimplemented (`SCA-GUARD-038`) |
| Accessibility text stacking the model rail | Unimplemented (`SCA-GUARD-015`) |
| Drawer region accessibility label | Absent (`SCA-GUARD-013`) |
| Drawer focus landing on the header | Focus lands on the close button (`SCA-GUARD-013`) |
| Background stack hidden while the drawer is open | Conformant |
| Focus restored to the sidebar trigger on close | Conformant |
| Composer options clear input focus on open | Conformant |
| Source option accessible labels | Scout and OpenAI rather than Codexify and ChatGPT (`SCA-GUARD-005`) |
| Project name exposed as an accessibility value | Absent (`SCA-GUARD-048`) |
| Composer control labels | Field and plus conform; send shortened (`SCA-GUARD-043`) |
| Enlarged-text adaptation | Options clipped, no replacement picker (`SCA-GUARD-006`) |
| Compact width reachability | Fourth source option unreachable (`SCA-GUARD-006`) |
| Wide viewport | Docked drawer, no content frame (`SCA-GUARD-004`, `SCA-GUARD-051`) |

The most serious accessibility pattern here is systemic rather than per-component: the specification builds several rules on the increased-contrast and reduced-transparency inputs, and neither input exists on Android. Every one of those rules is dormant.

---

## 11. Confirmed conformant properties

The audit confirms the following against source-backed rules:

1. Composer control order (plus, flexible field, send) matches the specification.
2. Composer field and plus accessibility labels match exactly: "Message Guardian" and "Composer options". The idle send label does not match and is recorded as `SCA-GUARD-043`.
3. The composer options list presents exactly the three specified actions.
4. The 21-step accent tint algorithm conforms to `e.component.canvas.tint` apart from its reference set (`SCA-GUARD-036`, `SCA-GUARD-050`).
5. The source identifiers, their order and the All default conform to `e.component.source.options` (`SCA-GUARD-041`).
6. The source filter is correctly restricted to the Threads tab.
7. Drawer dismiss accepts a scrim tap and Back, and restores focus to the sidebar trigger.
8. The drawer's background stack is removed from accessibility while the drawer is open.
9. The thread tile's 20 pt corner radius conforms.
10. The project picker's selected entry carries a trailing check.
11. The composer's enabled and disabled rules follow the specified working-phase definition.
12. The empty-draft greeting is centred, bold and suppressed when the viewport is too short.
13. The wide viewport preserves the conversation while the drawer is present.
14. The route order and the separation of the settings and server surfaces conform (`SCA-GUARD-054`).
15. The specification's preview-only action style has no Android counterpart, and the specification states it does not establish a live action on a primary route (`SCA-GUARD-056`).

---

## 12. Material discrepancies

The discrepancies below are assessed in two separate registers. **Geometry** covers measured dimensions and spatial relationships; **optical and material treatment** covers colour, alpha, luminance and gradient placement. A property can be wrong in one register and correct in the other, so the two are never combined into a single score.

### Geometry

| Property | Specification | Android | Finding |
| --- | --- | --- | --- |
| Content frame at 900 dp | 12 pt inner inset, 20 pt clip, 6 pt outer inset | No content frame; a flat column | `SCA-GUARD-029` |
| Drawer painted width at 360 dp | 295.2 dp (0.82 W, ceiling 330) | 298.8 dp (0.83 W, ceiling 360) | `SCA-GUARD-001` |
| Source track width at 360 dp | 303.8 pt nominal | 266.4 dp measured | `SCA-GUARD-006` |
| Composer field width at 360 dp | 224 dp (W − 136) | 216 dp measured | `SCA-GUARD-007` |
| Composer field corner radius | 20 pt | 40 dp | `SCA-GUARD-007` |
| Composer field line growth | 1 to 5 | 3 | `SCA-GUARD-007` |
| Composer row perimeter and gaps | 12 pt and 12 pt | 16 dp and 8 dp | `SCA-GUARD-007` |
| Floating control diameter | 44 pt | 48 dp | `SCA-GUARD-012` |
| Drawer item gap rhythm | 6 pt | 8 dp | `SCA-GUARD-011` |
| Drawer content insets | 2 pt leading, 8 pt trailing | 16 dp both | `SCA-GUARD-011` |
| User message width | two thirds, 85 percent at scale | 84 percent fixed | `SCA-GUARD-016` |
| Tab track ceiling | 220 pt | none | `SCA-GUARD-038` |
| Project tile minimum height | 56 pt | 48 dp | `SCA-GUARD-052` |

### Optical and material treatment

| Property | Specification | Android | Finding |
| --- | --- | --- | --- |
| Scrim alpha | 0.40 | 0.56 measured | `SCA-GUARD-002` |
| Canvas accent edge position (light) | Accent-derived edge at gradient position 0 | Wash anchored at the bottom from 0.62 of the canvas height, measured | `SCA-GUARD-024` |
| Selection stroke alpha | 0.20, 0.65 under increased contrast | 0.65 fixed | `SCA-GUARD-022` |

---

## 13. Accepted or proposed platform variations

Recorded as platform-owned rather than as defects, on the basis that the specification assigns these to the platform or that the underlying relationship is preserved:

| Variation | Basis |
| --- | --- |
| Composer options as an anchored dropdown rather than a sheet (`SCA-GUARD-019`) | Android's native menu presentation; the three specified actions are present. Operator confirmation requested. |
| Project picker as an anchored dropdown rather than a sheet (`SCA-GUARD-053`) | Android's native menu presentation; selection dismisses as specified. |
| SF Symbol glyph substitutions in the top controls (`SCA-GUARD-035`) | The specification assigns the toolbar's frame, diameter and margins to the platform; Android's icon set has no SF Symbols. |

Two further items were judged **not** to be platform variations, because the underlying relationship is not preserved: the Material sheet edge in place of the specified double-stroke rim (`SCA-GUARD-003`), and the fixed 48 dp control diameter (`SCA-GUARD-012`).

---

## 14. Unresolved design decisions

Two findings cannot be resolved from the specification and require the operator.

### 14.1 Large-display docking — `SCA-GUARD-004`

Should a large-display Android implementation dock the navigation drawer? The specification describes only an overlay, but its own open-questions section defers docking to a separate design decision, and the extracted review agrees. Android currently docks above 840 dp. The audit does not recommend changing it to overlay mode.

The operator's decision determines whether the current layout is approved as a variation, or whether the drawer becomes an overlay at every width and the docked branch is removed.

### 14.2 The 44 pt versus 48 dp control target — `SCA-GUARD-012`

The specification references the shared 44 pt token; the existing Android visual contract independently requires 48 dp touch targets. Both are reasonable and they conflict. The operator should pick one and reconcile the two documents.

Two further items are noted as open but are not blocking: the provenance of the three brand-mark assets (`SCA-GUARD-005`), and whether the iPad-scoped tablet frame applies to Android large screens (`SCA-GUARD-051`).

---

## 15. Rendered verification limitations

| Limitation | Consequence |
| --- | --- |
| No Guardian profile on the emulator | No live transcript; message-row geometry assessed from source |
| The composer-with-keyboard capture failed content verification | No rendered claim for the keyboard state |
| No capture of the application in the dark appearance exists in the evidence set | The dark canvas gradient is UNVERIFIED (`SCA-GUARD-057`); the dark branch is assessed from source only (`SCA-GUARD-010`) |
| Scroll and navigation-bar background suppression is not explicit in the Compose source | Whether the activity theme already suppresses them is UNVERIFIED (`SCA-GUARD-031`) |
| Apple's material kernel is platform-owned | Optical material comparison is not possible in principle |
| No physical device | Device-level visual quality remains unverified |
| No TalkBack service on the AVD | Assistive-technology behaviour is assessed from source, not observed |

None of these is treated as conformance. Unverified items are recorded as UNVERIFIED and are not counted as conforming.

---

## 16. Prioritized remediation backlog

### Priority 1 — defining shape and geometric discrepancies

| # | Correction | Component | Expected | Current | Impact | Scope | Dependencies | Decision needed | Validation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.1 | Restore the double-stroke quadratic drawer rim | `SCA-GUARD-003` | Two 1.5 pt paths at 0.75/3.75 pt with quadratic bends, panelBezel rim, no shadow | Material stock sheet edge | The drawer's defining iOS trait | Custom shape and draw modifier | Resolve with 1.4 | Yes | Renders of the open drawer at 360 dp and 900 dp |
| 1.2 | Correct the composer field radius, line growth, perimeter and gaps | `SCA-GUARD-007` | 20 pt radius, 1 to 5 lines, 12 pt perimeter and gaps | 40 dp, 3 lines, 16/8 dp | The composer's primary surface | `MessageComposer` | None | No | Field width follows W − 136 at 360 and 390 dp |
| 1.3 | Implement the user-message bezel | `SCA-GUARD-017` | 3 pt bezel, three concentric radii, gradients, shadow | Flat outlined panel | Request-as-raised-object identity | Custom drawing | None | No | Transcript render at 360 dp |
| 1.4 | Implement the model selector, rows, state labels and rail admission | `SCA-GUARD-015`, `SCA-GUARD-044` to `SCA-GUARD-047` | Full model component set and rail rules | Absent | Largest conformance gap | New component plus contract work | Live model listing contract | Yes | Composer rail renders in draft and saved states |

### Priority 2 — material and luminance discrepancies

| # | Correction | Component | Expected | Current | Impact | Scope | Dependencies | Decision needed | Validation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2.1 | Set the scrim to 0.40 | `SCA-GUARD-002` | Black at 0.40 | 0.56 | Conversation over-dimmed by 40 percent | One constant | None | No | Measured scrim alpha over the canvas |
| 2.2 | Add the floating-surface shadow and inside stroke | `SCA-GUARD-020` | Black 14 percent, radius 4, offset 2 | No shadow | Controls read as flat | Surface styling | 2.3 | No | Composer and top-control renders |
| 2.3 | Implement increased contrast and reduced transparency | `SCA-GUARD-037` | Both modes honoured across surfaces | Neither read | Every accessibility rule dormant | Platform signal plumbing | Prerequisite for 2.2, 2.4 | No | Renders in both modes |
| 2.4 | Implement the canvas edge derivation and gradient stops | `SCA-GUARD-010`, `SCA-GUARD-024` | Luminance-targeted blend, stops at 0, 0.19, 0.35, 1 | Flat 0.24/0.22 lerp; light branch anchors the wash at the bottom from 0.62 | Accent concentration is a literal, and the light canvas inverts the accent edge | Canvas composable | 2.3 | No | Canvas samples top to bottom in both appearances |
| 2.5 | Correct the selection stroke alpha and add the accent shadow | `SCA-GUARD-022` | 0.20 normally, shadow at 0.38/0.28 | 0.65 fixed, no shadow | Selection reads heavier than specified | Shared selection modifier | 2.3 | No | Selection renders in both appearances |

### Priority 3 — component positioning and spatial rhythm

| # | Correction | Component | Expected | Current | Impact | Scope | Dependencies | Decision needed | Validation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3.1 | Fix the header and divider outside the scroll viewport | `SCA-GUARD-011` | Fixed header, 6 pt gaps, 2/8 pt insets, 20 pt clip | Header scrolls, 8 dp gaps, 16 dp insets | Drawer structure and rhythm | Drawer layout | None | No | Scrolled-drawer render |
| 3.2 | Adopt the drawer width relationship | `SCA-GUARD-001` | min(330, 0.82 W) painted | min(0.83 W, 360 dp) | Drawer proportion, diverging with width | One expression | None | No | Painted width measured at 360 and 600 dp |
| 3.3 | Remove the source scroller and fit four targets; add the accessibility picker | `SCA-GUARD-006` | No scroller, no truncation, replacement picker | Horizontal scroller, fourth option clipped | A source cannot be selected | Source row | 3.5 | No | Compact render shows all four options |
| 3.4 | Move the drawer focus to the header and add the region label | `SCA-GUARD-013` | Header focused, region labelled | Close button focused, no label | Assistive navigation | Focus wiring | None | No | Semantics dump |
| 3.5 | Restyle the tab track | `SCA-GUARD-038` | 20 dp radius, 8 percent primary, 220 dp ceiling, stacking at scale | Capsule, surfaceVariant, no ceiling | Tab identity and width | Tab control | None | No | Tab renders at both text scales |
| 3.6 | Restyle the route rows and the Settings row | `SCA-GUARD-014`, `SCA-GUARD-032`, `SCA-GUARD-034` | 18 dp glyph slots, 12 dp inset, distinct Settings style | No glyphs, shared capsule | Route legibility | Drawer rows | 3.7 | No | Expanded-drawer render |

### Priority 4 — typography and iconography

| # | Correction | Component | Expected | Current | Impact | Scope | Dependencies | Decision needed | Validation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 4.1 | Add the three brand marks and render them as tinted 18 dp images | `SCA-GUARD-005` | CodexifyMark, OpenAIMark, AnthropicMark | Text labels only | Selector identity and the specification's core claim | Assets plus rendering | Asset provenance | Yes | Compact and 200 percent renders |
| 4.2 | Set the source accessible labels | `SCA-GUARD-005` | All, Codexify, ChatGPT, Claude | All, Scout, OpenAI, Anthropic | Screen-reader names | Labels | 4.1 | No | Semantics dump |
| 4.3 | Fix the user message width ratio and the role row | `SCA-GUARD-016` | Two thirds, 85 percent at scale, adaptive row | 84 percent fixed | Bubble proportion | Transcript rows | None | No | Transcript render at both text scales |
| 4.4 | Adopt the specified thread title treatment | `SCA-GUARD-027` | 20 pt radius, headline, 12/6 pt, 520 pt cap, refresh | Fully rounded, titleMedium, 16/8 pt, no cap | Title identity | Transcript title | None | No | Transcript render |
| 4.5 | Restyle the thread and project tiles | `SCA-GUARD-008`, `SCA-GUARD-052` | Outline-only selection, compact one-line, 8/12 pt, 56 pt, folder, 4 percent face | Fill plus outline, two lines, 16 dp | Row density and selection | Drawer rows | None | No | Drawer renders with items |
| 4.6 | Fix the send affordance and the composer labels | `SCA-GUARD-009`, `SCA-GUARD-043` | arrow.up, spinner, full labels | Chevron, status line, "Send" | Send affordance clarity | Composer | None | No | Composer renders in idle and working states |
| 4.7 | Fix the search field radius, placeholder and wording | `SCA-GUARD-018` | 12 dp microRadius, placeholder, ellipsis | 20 dp, floating label | Field consistency | Drawer search | None | No | Drawer render |

### Priority 5 — localized optical refinements

| # | Correction | Component | Expected | Current | Impact | Scope | Dependencies | Decision needed | Validation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5.1 | Fix the panel surfaces and inside-stroke priority | `SCA-GUARD-021` | panelBg/panelSheet/secondarySystemGroupedBackground, priority order | Material surface roles | Panel separation | Surfaces | 2.3 | No | Drawer render |
| 5.2 | Add the draft greeting gap | `SCA-GUARD-023` | 12 pt | 0 | Spacing | Invitation | None | No | Empty-state render |
| 5.3 | Add the pending-reply section and progress spinner | `SCA-GUARD-030`, `SCA-GUARD-055` | Transcript section, verbatim text, spinner at 16 pt | Status line | Reply visibility | Transcript and composer | 1.3 | No | Transcript render during a pending reply |
| 5.4 | Present the refresh notice as a non-intercepting overlay | `SCA-GUARD-049` | Top overlay | In-list row | List interaction | Transcript | None | No | Transcript render with a failure |
| 5.5 | Fix the project menu label, entries and picker chrome | `SCA-GUARD-033`, `SCA-GUARD-053` | "General" first, caption plus chevron, 56 dp | "All projects", combined label | Picker consistency | Project picker | None | No | Picker render |
| 5.6 | Tighten the writable composer phases | `SCA-GUARD-025` | Idle, rejected, unconfirmed | Five extra phases | Send gating | Composer state | None | No | Unit tests |
| 5.7 | Gate the drawer action row on the profile condition | `SCA-GUARD-026`, `SCA-GUARD-039` | Profile or Threads | Unconditional | Empty-state noise | Drawer | None | No | Drawer renders without a profile |

### Ordering note

2.3 (accessibility modes) is a prerequisite for 2.2, 2.4 and 2.5, and 1.4 depends on the model-listing contract. 1.1 and 1.4 both carry operator decisions, so their schedules depend on answers rather than on engineering order. Accessibility and functional correctness override the priority bands in two places: the clipped fourth source option (3.3) is a reachability defect and should be treated as Priority 1 despite sitting in band 3, and 2.3 should be treated as Priority 2 for the same reason.

---

## 17. Recommended first correction slice

**One atomic slice: the source-selector reachability and identity correction (`SCA-GUARD-006` plus the rendering half of `SCA-GUARD-005`).**

Scope:

1. Obtain the three brand-mark assets (CodexifyMark 512², OpenAIMark 64², AnthropicMark 1254²) and add them to the Android drawable set as template-tinted 18 dp images.
2. Replace the four text options in `ScoutGuardianDrawer.kt` with 44 × 44 capsule targets that render those marks, keeping the All option as a semibold caption.
3. Remove the `horizontalScroll` from the source row so all four targets fit at 360 dp, and add the accessibility-text replacement picker.
4. Set the accessible labels to All, Codexify, ChatGPT and Claude.
5. Give the unselected options the primary foreground, per `e.component.provider.ink`.

Why this slice first:

- It is the only finding where a user-facing control is currently unreachable. The fourth source option cannot be selected by touch at compact width.
- It is bounded: one composable, one asset import, one label set, no architectural change, no token change, no runtime or Guardian-state change.
- It removes two findings at once, including the specification's most concrete asset claim.
- It does not depend on either unresolved design decision, so it can start immediately.
- It establishes the pattern for the remaining iconography work, and its 18 dp mark frames become the reference for the drawer rim and floating-surface work in later slices.

It deliberately excludes the 44 versus 48 dp diameter question and the large-display docking question, both of which need the operator first.

Validation after the slice: re-render the source row at 360 dp at font scale 1.0 and 2.0, confirm all four options are visible and selectable, confirm the semantics dump reports the four specified labels, and confirm the existing unit tests still pass.

---

## 18. ADR impact and invariant check

**No ADR impact.** No accepted decision is contradicted, and no new cross-platform invariant is established by this audit. The audit records evidence against an existing candidate specification and proposes no design rule of its own.

Relevant authorities and how the audit honours them:

- **Canonical token philosophy.** Every finding that touches a token-dependent value points at the token rather than proposing a new literal. No canonical token file was modified, and no finding proposes a new token. The one finding that raises a token conflict (44 versus 48 dp) escalates it for the operator instead of resolving it unilaterally.
- **ADR-051 (Chrome side-panel dual-auth client contract).** Out of the audited surface. The audit changed no authentication or client behaviour.
- **ADR-069 (Codexify Beta runtime support boundary).** Respected: no change to supported runtimes, and no claim of Beta readiness. Android remains internal development and Beta remains HOLD.
- **Mobile trust boundaries.** No change to connection scoping, credential handling, or Guardian authority over durable state. The audit is read-only with respect to application behaviour.

Invariants preserved, as required by the task:

- Guardian as the durable-state and authorization authority — untouched.
- Existing Android functional behaviour — no source change.
- Canonical design-token ownership — read-only.
- Platform-native rendering and accessibility — the audit distinguishes renderer-owned behaviour from shared requirements, and only two of the three platform variations require operator confirmation.
- Source evidence separate from design interpretation — each finding cites its specification evidence IDs and its Android source separately.
- Explicit operator authority over unresolved design choices — two decisions are escalated, not decided.
- Privacy of reference screenshots and user data — no capture contains a private thread, a conversation title, a credential, or a user-data field. The captures use the disconnected state and synthetic fixtures only.
- Existing release classification — unchanged.

---

## 19. Validation performed

| Check | Result |
| --- | --- |
| Specification archive integrity (`unzip -t`) | Pass, no errors |
| Specification SHA-256 manifest | Pass, 3 of 3 files match |
| Resolved index SHA-256 | Pass, matches `5a339ce5…c5fc` |
| Specification JSON syntax (`python3 -m json.tool`) | Pass |
| Specification source revision inside the index | Pass, matches `a58f66263abae6f4…` |
| Findings JSON syntax (`python3 -m json.tool`) | Pass |
| Findings index cross-validation against the specification | Pass: every component ID and evidence ID resolves; every Android source path exists; every finding carries an explicit category, severity, confidence and posture; the summary counts match; all 48 in-scope components have a disposition |
| `./gradlew --offline --no-daemon … :app:assembleDebug :app:testDebugUnitTest` | BUILD SUCCESSFUL, 42 tasks |
| Android unit tests | 132 total, 0 failures, 0 errors, 0 skipped |
| `python3 scripts/design_system/generate_codexify_tokens.py --check` | Pass, canonical tokens unchanged |
| Emulator APK provenance | Pass, installed APK SHA-256 matches the recorded baseline build |
| Capture content verification | All 21 capture files hashed and inspected individually; 9 depict the Scout application in distinct states and are the only ones cited, 7 depict the launcher or its application list, and 5 are Scout renders that do not show the state their name claims |
| Pixel-claim provenance check | Every pixel and dimension value quoted in the findings was traced to a verified Scout capture; two findings that had cited launcher files were corrected and one rendered canvas claim was re-derived from a verified capture |
| `git diff --check` | Pass |
| `git diff --cached --check` | Pass |
| `git status --short` | Empty after the commit. The commit contains three paths: the two authorized outputs and the path-scoped `.gitattributes` override described in §19.1 |
| Stray probe file in the audit worktree | A zero-byte `_del_probe.txt` remains in the audit worktree root. It is outside the commit and excluded through the shared repository's `.git/info/exclude`, so `git status --short` stays empty. It cannot be removed from inside the agent sandbox: `unlink` and `rename` both fail with errno 1 (EPERM, "Operation not permitted"), and the sanctioned recoverable deletion (`mavis-trash`) fails with errno 18 (EXDEV) because the Trash is on a different device (`/dev/disk3s5`) from the worktree volume (`/dev/disk5s1`). A same-volume move into the quarantine folder is refused by the same EPERM denial |

No backend tests apply: backend behaviour is unchanged.

### 19.1 Storage note for the findings JSON

The repository's `.gitattributes` routes `*.json` through Git LFS by default, which would have committed the findings index as a pointer. Because the findings index is a small deterministic source artifact that a downstream remediation agent must read directly, it is stored as plaintext via a path-scoped attribute override, matching the existing precedent for audit evidence files such as `docs/audits/generated/*.json` and `schemas/audit/canonical-audit-evidence.schema.json`.

A consequence of the default rule is that `git diff` reports the file as binary; the content is nevertheless plain UTF-8 JSON, and `python3 -m json.tool` validates the committed blob directly:

```
git cat-file -p :mobile/scout-android/design/reference/scout-ios-2026-11-19/GUARDIAN_NATIVE_CONFORMANCE_FINDINGS.v1.json \
  | python3 -m json.tool > /dev/null
```

The `.gitattributes` change is the only file touched beyond the two authorized audit outputs, and it is required to make the second authorized output readable as JSON rather than as a pointer.

---

## 20. Closeout

| Item | Value |
| --- | --- |
| Audit source commit | `644e13c1292cad3c2917b1ad75ef81bb1cf73105` |
| iOS specification revision | `a58f66263abae6f4d546800b40b0537cd669da56` |
| Specification index checksum | `5a339ce564c3359885912a46013900b212679d330ff287a151383ae80309c5fc` |
| Components examined | 48 in scope, all with an explicit disposition |
| Conformant component count | 4 components fully conformant; 15 distinct conformant properties confirmed across the surface |
| Deviations by severity | 0 blocking, 18 major, 30 minor, 9 informational |
| Category distribution | 46 deviations, 3 platform variations, 2 design decisions required, 2 unverified, 4 conformant |
| Accepted platform variations | 3 (composer options sheet, project picker sheet, SF Symbol substitutions) |
| Unresolved design decisions | 2 (large-display docking; 44 pt versus 48 dp control target) |
| Unverified visual properties | 4 (live transcript, rendered dark canvas gradient, material appearance, physical-device quality) |
| Emulator configurations | 3 (compact 360 dp, wide 900 dp, 200 percent text; all light appearance) |
| Most consequential geometry difference | Composer field: 40 dp radius against a specified 20 pt, 3 lines against 1 to 5, and a 216 dp width against the W − 136 rule |
| Most consequential optical difference | The user message bezel is absent, so a request is not a raised object as the design language requires |
| Most consequential functional difference | The fourth source option is clipped and unreachable at compact width |
| Accessibility findings | 2 unimplemented rendering modes, 3 missing text-scale adaptations, 1 missing region label, 1 focus-target mismatch, 2 label mismatches |
| First recommended correction slice | The source-selector reachability and identity correction (`SCA-GUARD-006` plus the rendering half of `SCA-GUARD-005`) |
| Files created | `GUARDIAN_NATIVE_CONFORMANCE_AUDIT.md`, `GUARDIAN_NATIVE_CONFORMANCE_FINDINGS.v1.json`, and a 3-line path-scoped `.gitattributes` override so the findings index is committed as readable JSON rather than an LFS pointer (§19.1) |
| ADR impact | None |
| Remaining blockers | The two operator decisions; brand-asset provenance; the live model-listing contract |

**Overall visual parity is not claimed.** The earlier Guardian implementation passed functional tests and looked close to the captured iOS screens; this audit shows that against the frozen source-backed design language, 46 relationships are not yet satisfied, including one that leaves a control unreachable and one that removes a defining identity trait.

**Verdict: READY WITH OPERATOR DESIGN DECISIONS.**
