# Scout visual recovery baseline

**Phase 1 · Standard lane · Operator confirmation pending.** Use the original Scout on ScoutNode as the living visual reference. The five operator-selected captures take precedence over the generated glass mockups. The strongest source match is **`bf8e70556bd59409e3a21272dd028f4eaaf9c7c3`**. Continue engineering on `codex/scout-gd01-mainline`, inspected clean at `19371fea8e4e8362d954eb81b5c4a5d638f1973d`, the direct child of Refinement-03 `af6583299c`. This receipt records discovery. Later edits require approval of a bounded manifest. GD-04 and production release remain **HOLD**.

## Installation and source provenance

Read-only inventory on ScoutNode (physical iPhone 16 Pro) used `xcrun devicectl device info apps --device ScoutNode --include-all-apps --search Scout`. All four matches reported version 1.0. The display name alone is ambiguous.

| Bundle identifier | Build | Correlation |
| --- | ---: | --- |
| `ai.resonantconstructs.codexify.scout` | **118** | Original Codexify Scout. The historical Xcode build request, successful iPhone installation receipt, earlier inventory and live inventory agree on this identity. Reserve this installation for visual comparison. |
| `ai.resonantconstructs.codexify.scout.gd01-ipad-proof` | 1 | Codexify Scout. The [integrated receipt](scout-glass-dock-gd01-gd02-integrated-qualification.md) and [material reconciliation](scout-mobile-refinement-03-materials.md) identify this as the separate iPhone Dock qualification installation, updated with the widget omitted. Its reused build number cannot distinguish successive Dock revisions. |
| `ai.resonantconstructs.codexify.scout.scoped-folder-probe` | 1 | GD01 Task Proof. The task-status proof at `a06439ccba:docs/Campaign/scout-glass-dock-gd-01-task-status-proof.md` identifies this phone bundle as a synthetic fixture. |
| `com.resonantconstructs.codexify.scout` | 1 | Another Codexify Scout. A prior temporary fixture with this ID and version appears in `a06439ccba:docs/architecture/proofs/scout-ipad-mini-build-provenance.md`. Exact source of the currently installed copy is unresolved. |

The historical evidence directory is `/private/tmp/scout-air-model-qualification.fCRSY1`. Four observations connect Git to the installation.

1. The retained Xcode `xcode/Build/Intermediates.noindex/XCBuildData/2467f5fe9920046e51642dc91e530fe1.xcbuilddata/build-request.json` specifies Debug, the original bundle ID, and `CURRENT_PROJECT_VERSION=118`. The candidate's committed Xcode project defaults to build 1. The build override explains that difference.
2. In that same directory tree, `iphone-install.json` records a successful installation from `xcode/Build/Products/Debug-iphoneos/Codexify Scout.app` to ScoutNode with the original identifier. The separately retained `/private/tmp/scout-build118-installed.json` reports 1.0 (118), matching the fresh inventory.
3. The retained `client/mobile/scout-ios/Scout/Views/GuardianChatView.swift` hashes to Git blob `099ca4d19c6759ffc3cebffa7e0547a67fca9d0d`, exactly the candidate's blob. The committed build-118 proof at `a06439ccba:docs/Campaign/scout-glass-dock-gd-01-build118-proof.md` reports a match across all 159 tracked iOS inputs with LFS payload verification. Only the Guardian view remained available among those 159 inputs in this temporary client snapshot during Phase 1. The complete historical comparison cannot be repeated there today.
4. Git identifies `3a9df36c90` as the candidate's parent and `a06439ccba` as its direct GD-01 successor. The candidate and current development HEAD share merge base `c196867ded8083cd08c5131bfc163123bf04716f`. The earlier `e8a7ec5081`-based recovery used an older shell, documented in `a06439ccba:docs/Campaign/scout-glass-dock-gd-01-reconciliation-2026-12-07.md`. A broad restoration would cross divergent histories.

Confidence is high in the build-to-source association and in this revision as a visual starting point. The five captures carry no visible bundle ID or build number. Neighboring revisions share much of the styling. Neither the historical receipt nor today's inventory compares the installed executable with a signed artifact byte for byte. No app was launched, updated, removed or re-signed for this inventory.

## Five visual references

The captions identify each supplied PNG by the first eight characters of its clipboard filename and its SHA-256. The originals were inspected in the order supplied. Temporary clipboard files can disappear. Private conversation text and project names are omitted.

| Capture | Visual evidence | SHA-256 |
| --- | --- | --- |
| 1 · `200a7d51` | Edge-attached light drawer, centered Scout mark, Threads/Projects switch, project context, compact source filter, rounded thread rows with secondary timestamps. | `82de00dfef0a94d5f56a17cf94f4ebc664164d6decbe56e73c3314cf4ca23ea3` |
| 2 · `67daee47` | Right-aligned raised user cards, broad unframed Guardian prose, small role/time hierarchy, sparse header and a low continuous composer above a warm light-mode gradient. | `0e402fcc777f58e376ec615f14659e9b4048b166023612c09b45796a1b376c10` |
| 3 · `2ba6b9f4` | Brain control anchors a Providers popover over the same composer. Its unavailable-model state is an identification clue, with no requirement to reproduce the failure. | `3ae0459eb81d41b6a7ec0a6dc5aa94fb92380a77960cf6fd1d5361bf76f80508` |
| 4 · `bd37f849` | Projects-selected drawer, search, folder glyphs and softly filled project tiles. The drawer leaves the dimmed conversation visible at its trailing edge. | `0e85882d71c3a49601adcdcc0ca7253b543c5b2030add3e82eb395506a997562` |
| 5 · `57ed0f2a` | Expanded destination list above the Projects browser, separate Settings access and vivid selected accent on both the active destination and tab. | `7021867589a8e4f62068fd30242a9fd4b1dc3b2269e7195eecd72f02f4705863` |

These captures show original Scout in light appearance without a Dock. They establish relationships among surfaces. Their crops and scaled phone frames cannot establish native point dimensions, device accessibility settings or the target height for a Dock absent from the pictures.

## Historical and current owners

Paths in this table are relative to `mobile/scout-ios/Scout/`. Historical names refer to `bf8e70556`, current names to `19371fea8e`.

| Surface | Historical evidence | Current owner and restoration boundary |
| --- | --- | --- |
| Sidebar and projects | `Views/GuardianChatView.swift` contains `sidebarHeader`, `sidebarNavigation`, `sidebarTabs`, `sourceFilter` and `projectTile`. The centered mark expands the destination list. Project tiles use a continuous rounded shape, a light tonal fill, a semibold name and a selection check. | The same file owns the drawer and its inline Projects rows. Adapt the labels, row materials and spacing at the current buttons. Keep their selection actions, explicit accessible close and gesture entry. |
| Conversation tiles and message hierarchy | `Views/ScoutVisualStyle.swift` owns `GuardianThreadRow`, `ScoutPanel`, `GuardianMessageRow` and `ScoutRaisedRequestMaterial`. Compact rows pair a semibold title with a caption timestamp. A raised, trailing user card contrasts with leading Guardian prose. Historical user width cap is 85% on compact displays. | Same row/style owners. Current [reading layout](scout-mobile-refinement-01-reading-surface.md) uses a 78% compact cap, 16-point reading margins and a 760-point larger-window cap. Start with these bounds while recovering the card face, edge and hierarchy. Preserve Markdown, structured content and horizontal code scrolling in `Views/ScoutTranscriptView.swift`. |
| Header and composer | `Views/GuardianChatView.swift` contains the scroll-responsive identity, auxiliary menu, `ScoutConversationBar`, adaptive composer layout and conditional model control. The source has the brain glyph, Providers heading and model-load notice seen in capture 3. Historical input uses `Views/ScoutComposerTextInput.swift`. | Current `GuardianChatView.swift` owns the header, composer, multiline SwiftUI field and Dock insets. `Views/ScoutVisualStyle.swift` owns their materials. Recover proportions and visual weight around current actions. Importing the historical model picker, focus/submission bridge, Air restrictions or project editing would be functional work requiring separate review. |
| Color and selection | `Views/ScoutAccentTheme.swift` distinguishes source RGB from contrast-adjusted tint. Historical `ScoutAccentSelection` uses the source color with a computed foreground. Light color originates at the bottom, dark at the top. | Current `ScoutAccentTheme` retains source RGB, computes tint, and uses a top-origin canvas in both appearances. Current tabs and filters fill with adjusted tint. `ContentView.swift` supplies the stored RGB and `Views/SettingsAuthView.swift` owns the full-spectrum picker. Preserve these authorities. Restore faithful selected fills and adapt foregrounds in the later color batch. Keep the light gradient top-origin provisionally until bottom coverage can be compared. |

## Proposed first implementation batch for approval

Restore the original sidebar, project/thread tile and user-card appearance against build 118 first. This gives a recognizable visual comparison without combining geometry, color policy and navigation changes in one review.

| Proposed writable path | Scope |
| --- | --- |
| `mobile/scout-ios/Scout/Views/GuardianChatView.swift` | Sidebar composition, tab and filter styling, project-row layout and presentation at the existing controls. |
| `mobile/scout-ios/Scout/Views/ScoutVisualStyle.swift` | Thread tiles, user-card face and typography. Limit changes to the relevant callers where a shared material also serves unrelated screens. |
| `docs/Campaign/scout-visual-recovery-sidebar-and-tiles.md` | Proposed before/after receipt for that batch. |

Compare the same drawer states and a populated conversation on the original and separate development installations under matched appearance, text size, contrast and transparency settings. Verify project/thread selection, drawer dismissal and draft preservation on the development build. Keep the reported sidebar thread-loading error as an independent functional observation with cause unresolved.

Queue composer and Dock compression as a separate measured batch. Compare composer top to the safe-area bottom, control height and usable transcript height at the same viewport and keyboard state. Compare competitor proportions when equivalent captures and viewport bounds are available. Retain the single coordinated bottom layout, opaque full-width coverage through the home indicator, icon-only unframed Dock, touch targets, keyboard hiding and pushed-detail restoration. Intentional empty order must consume zero Dock height.

Preserve the existing device-local, endpoint/principal-scoped shortcut order, non-navigating staged preview, Cancel/Done, stale-save rejection, accessible names, selected state and independent Settings recovery. Keep the original project/thread, unsent draft, active task, readback and account authorities on the current branch. The [integrated navigation receipt](scout-glass-dock-gd01-gd02-integrated-qualification.md) and [customization receipt](scout-glass-dock-gd-03-mainline.md) retain their bounded evidence and outstanding limitations.

## Decisions left open

Confirm build 118 as the living visual authority against the five captures. Dark appearance, original system accessibility settings and exact capture provenance remain open. Visual recovery can proceed under a later approved manifest without reconstructing the historical backend. Accent sovereignty and measured bottom geometry each require their own comparison. Dedicated Projects and Explore need isolated native prototypes and physical review before any production route change. Until then Projects continues to open the existing browser, and the sidebar remains available. No ADR change, new capability admission or release qualification follows from this baseline.
