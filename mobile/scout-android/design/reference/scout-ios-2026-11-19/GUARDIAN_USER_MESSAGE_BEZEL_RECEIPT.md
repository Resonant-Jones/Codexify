# Scout Android Guardian user-message bezel receipt

2026-11-20 · VaultNode · Standard native visual correction · Beta HOLD

## Source and findings

The base is `1de055c61f9a09b68a5e7f1ddaf27d718dafa98f` on `codex/scout-android-floating-depth-20261120`. Its lineage includes the canvas correction `d1689345eb41ebe78934ffcf621bea7333582bff`, source selector `b0bc246bc9c843c6aacb2203b9e581af19b64760`, and MiniMax audit `ddc8ace4374d158e4e0b4e5c274a6cf505d474d3`. The result is the commit containing this receipt on `codex/scout-android-message-bezel-20261120`. The exact result SHA, built and installed APK hashes, and capture hashes are in the evidence directory's `source-commit.txt`.

All three frozen packet hashes matched. The resolved JSON names iOS source `a58f66263abae6f4d546800b40b0537cd669da56` and has SHA-256 `5a339ce564c3359885912a46013900b212679d330ff287a151383ae80309c5fc`. The design rule is `e.component.message.bezel`, attributed to `ScoutRaisedRequestMaterial`. The local Swift implementation agrees with the frozen rule. SCA-GUARD-016 and SCA-GUARD-017 were reviewed alongside the floating-control receipt.

## Android rendering

The baseline used a 20 dp rounded Material surface, a flat surface-variant fill, a 1 dp outline, and 16 dp content padding. The raised bezel applies only to messages with role `user`.

| Layer | Inset | Corner radius | Paint |
| --- | --- | --- | --- |
| Outer | 0 dp | 20 dp | Diagonal top-leading to bottom-trailing chip-to-base fill and highlight-to-clear-to-base inside stroke |
| Rim | 2.25 dp | 17.75 dp | Reversed vertical base-to-chip gradient |
| Face | 3 dp | 17 dp | Opaque paper with diagonal top-leading highlight fading to transparent, plus base-color inside stroke |

The insets and radii share the same origin. Android uses concentric rounded-rectangle paths with circular corner arcs as its equivalent to SwiftUI continuous corners. Both inside strokes use the normal 0.75 dp width, half of the existing 1.5 dp frame token. Content is padded 12 dp inside the face. The face and outer diagonal gradients follow layout direction. The user's existing 84% trailing width stays in force, so wide requests still occupy more space than the frozen two-thirds rule.

Dark colors come from `chipBg`, `panelBg`, `panelSheet`, and `panelBezel`. Light maps the UIKit equivalents to the existing Android surface, outline variant, and background roles. The light paper and highlight resolve to the same white, as in the source. Depth in light therefore comes from the rim, inside strokes and shadow. The bezel uses these semantic colors while the existing accent preference continues to drive the canvas and applicable controls.

The shadow uses the semantic panel color and the existing 12% bezel opacity. Four feathered rounded silhouettes approximate the 1.5 dp blur reference at a 1.5 dp downward offset. Their combined opacity over the center is 12%. The bounded footprint remains within the existing row spacing. Android draws the effect without layout or input modifiers. Equal panel and canvas colors account for the very low shadow contrast in parts of the dark transcript.

The message list, ordering, role and timestamp rows, source and selection affordances, assistant transparency and Markdown rendering, pagination, composer, and persistence paths are preserved. No canonical token, focus, drawer, or interaction tint change.

## Emulator proof

Evidence directory `/path/to/historical-workspace/scout-android-message-bezel-evidence-20261120`. Android 15 API 35 ARM64 AVD `scout-message-bezel`, build `AE3A.240806.019`. Both phases used the regular Scout MainActivity, the same fixture and test APK, and matched appearance, font scale, and accent. The fixtures seed six alternating user and assistant rows in a synthetic local profile. `exchange` shows the short request and its reply. `multiline` shows the full multiline request. Separate scroll assertions visited the final request and reply and checked all six ordered IDs and roles.

| Configuration | Capture stem in both `before/` and `after/` |
| --- | --- |
| 360 dp light, 100%, #8EC5FF | `bezel-360-light-100-8EC5FF` |
| 360 dp dark, 100%, #350A45 | `bezel-360-dark-100-350A45` |
| 900 dp light, 100%, #350A45 | `bezel-900-light-100-350A45` |
| 900 dp dark, 100%, #8EC5FF | `bezel-900-dark-100-8EC5FF` |
| 360 dp light, 200%, #350A45 | `bezel-360-light-200-350A45` |

Append `-exchange.png` or `-multiline.png` to each stem. Matched `.bounds.txt`, device settings, and instrumentation logs are in each phase directory. The captures were inspected for the visible Scout transcript, role labels, date, body, source control, and composer. The instrumented text layouts reported no intrinsic or horizontal overflow and the captured body stayed fully visible. The comparison sheet (private evidence) and measurement CSV (private evidence) cover all ten matched pairs. Text sidecars establish the viewport and content anchors. The sampler checked unobstructed pixel runs through the edge and face and measured the shadow against the pinned APK at matched positions. The user-surface width stayed at 689 px at 360 dp and 1,411 px at 900 dp. The multiline request kept four lines at normal scale and eight at 200%. Edge samples distinguished the outer, rim, inner stroke, and face. In dark appearance the sampled diagonal face went from RGB 57/57/59 or 58/58/60 near the top leading corner to 32/32/35 or 31/31/34 near the bottom trailing corner. In light appearance the shadow reached 6–7 px (~2.4–2.8 dp) below the outline at a two-byte RGB darkening threshold. The blue-accent wide dark capture showed three bytes of darkening beside the shape. The lower dark shadow merged with the neutral panel color below the card.

## Validation

Run from `mobile/scout-android`.

```sh
./gradlew --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:testDebugUnitTest :app:lintDebug :app:assembleDebugAndroidTest
```

- Both APKs assembled. 136 unit tests passed across 26 suites with zero failures, errors, or skips. Lint reported zero errors and 16 existing warnings.
- API 35 instrumentation passed five pinned-APK fixture executions and 32 corrected-APK executions, with zero final failures or skips. Four normal-text configurations ran seven cases each. The 200% configuration ran four. The corrected matrix covered source selection and restoration, drawer and floating-control focus, canvas and accent restoration, transcript scrolling and wrapping, keyboard-aware composition, and Activity recreation with the selected project and draft.
- `python3 scripts/design_system/generate_codexify_tokens.py --check`, `git diff --check`, `git diff --cached --check`, and scoped `git status --short` verified the change. No backend tests apply.
- The first 200% fixture extended past the visible list viewport. Shortening its four paragraphs allowed a single full-card frame at 200% while the end-of-transcript check continued to require scrolling. The final harness visits the last user and assistant rows by their own keys. An intermediate 200% frame was discarded when the message body had yet to paint. Both phases were recaptured with a visible-text check before screenshot capture.

The captures and tests prove Android emulator presentation and synthetic transcript behavior. Live Guardian, TalkBack, physical hardware, increased-contrast and reduced-transparency appearance variants, and Apple's rendering kernel were outside the fixture.

## Disposition

| Finding | Disposition |
| --- | --- |
| SCA-GUARD-017 | Normal-appearance bezel closed on the tested Android layouts. Alternate appearance branches remain deferred under SCA-GUARD-037. |
| SCA-GUARD-016 | Open. The existing 84% width and role layout are preserved. |
| SCA-GUARD-020 | Retains its prior partial closure. |
| SCA-GUARD-037 | Open. Authoritative Android appearance mappings for increased contrast and reduced transparency remain deferred. |

No ADR impact. This presentation change preserves runtime identity, authority, persistence, and the canonical token contract.
