# GD-03 staged Dock customization receipt

**Starting revision:** `27395a96a2f0304e7fabe82b0ea87faf92e74d79`. **Status:** implementation candidate; physical qualification incomplete and operator review pending. GD-04 and release remain HOLD.

The operator ratified bounded GD-01/GD-02 acceptance for campaign progression and authorized GD-03 plus one test inference for active-turn qualification. Existing evidence limits remain, including the operator-reported Library interval and unqualified adaptive/accessibility behavior.

The candidate adds a shared staged editor opened from a Dock long press or Settings. It presents a non-navigating Dock preview, eligible shortcuts, drag targets and labeled add, move and remove controls. Done calls the existing scoped preference commit and dismisses only on success; Cancel and other dismissals do not save. Reset changes only the staged order. Endpoint or account-generation change invalidates and dismisses the session. An intentional empty order can be saved and the Settings entry remains independent of the Dock. The existing registry, navigation and credential authority are unchanged.

Focused Dock tests passed 13/13; full Scout package tests passed 207/207. The unsigned native iOS build succeeded. SwiftPM excludes SwiftUI views, so these are not mounted interaction proof. A separate signed development build omitting the widget was installed on ScoutNode under `ai.resonantconstructs.codexify.scout.gd01-ipad-proof`; build 118 was not replaced.

On the initial device candidate, long press opened the editor. The operator reported using arrow controls to reorder, cancel, and reopen; the reopened editor visibly displayed the original order. The operator then reported a preview drag lifted but did not reorder. Subsequent builds still allowed icons to move without changing the staged order. Device Hub reproduced the failed drop while an arrow control updated both views.

The corrected editor measures each stationary preview slot and the preview bounds directly with SwiftUI geometry callbacks. On ScoutNode, Settings → Customize Dock opened with Guardian, Projects, Library. Dragging the Projects preview icon onto Guardian changed both the preview and rows to Projects, Guardian, Library. Done dismissed the editor to Settings. Opening Customize Dock again showed the saved order in both views. This verifies same-session save and reopen. Automated long presses during this run did not open the editor, so this check used Settings.

### Physical qualification on ScoutNode, 2026-12-10

Tested the separate development installation from implementation commit `800ebab28e` through Device Hub on the iPhone 16 Pro.

| Check | Outcome | Observation |
| --- | --- | --- |
| Cold relaunch | PASS on controlled repeat | The first launch displayed defaults in both the Dock and editor, differing from the previous session's last recorded order. Intervening state is unknown. In a controlled sequence, Done saved Projects first, the root showed it first, and terminating and relaunching the app retained that order. |
| Add by drag | PASS | Removed Library, dragged its available row onto the first slot, and observed Library first in both preview and list. |
| Empty Dock and Settings recovery | PASS | Removed all three, saved, and observed the Guardian root without a Dock. Re-entered Customize Dock through the root menu and Settings. Reset populated Guardian, Projects, Library. Reordering and saving restored a populated root Dock. |
| Reset and swipe dismissal | PARTIAL | Reset visibly populated the staged preview. Two Device Hub downward drags did not establish a sheet dismissal. Discard by swipe remains unverified. Explicit Cancel discarded an arrow reorder. |
| Active-turn customization and readback | PASS for observed Scout behavior | Submitted the one authorized request in the designated synthesizer conversation. After a staged edit and Cancel, Scout showed the request waiting. Opened Settings again, reordered, saved with Done and returned. The root Dock reflected the save and Scout displayed Guardian writing. The same thread then showed the eight-item response, requested GD03-END marker and “Task completed. Messages refreshed.” No retry. |
| VoiceOver | UNVERIFIED | Labeled controls and pointer operation have evidence. Spoken labels, focus traversal and activation with VoiceOver have no physical observation. |
| Scope transition and rejected save | PARTIAL | The existing session tests exercise invalidation and rejected commits. Settings presents the editor modally over the connection and sign-out controls. No supported concurrent scope transition or failing commit was induced on this installation. Physical dismissal and failure feedback remain unverified. |

The final saved Dock order was Guardian, Projects, Library. The earlier unexplained launch observation remains recorded. GD-03 acceptance belongs to the operator.

The operator expressed a preference for rearranging icons directly on the Dock and selected finishing the staged editor first; direct manipulation remains for subsequent design review. The deferred Dock material, size, bottom integration, continuous sliding selection and dedicated Projects destination remain outside this change. No backend, migration or ADR change is intended. This receipt does not accept GD-03 or qualify release.

### Remaining bounded review

The mounted editor's Done action calls the scoped commit. Success dismisses the editor. Rejection sets saveFailed, retains the staged editor, and renders “Changes could not be saved. Check your connection and try again.” This is source inspection of the mounted view. Physical rejection feedback remains unverified because no safe reproduction through the supported interface was available.

The editor observes the stored endpoint profile and account-session generation. Either change invalidates its staged session and calls dismiss. The iPhone Settings sheet presents the editor modally over the existing connection and sign-out controls, preventing their use while that editor is open. Physical transition-driven dismissal remains unverified. Existing preference tests provide rejection and invalidation evidence at the service layer.

The operator requested a deliberate product-design review after customization acceptance and before GD-04. Its agenda includes direct rearrangement of the mounted Dock, continuous sliding selection, haptic feedback, larger dimensions and bottom placement, optical glass material, Explore as a discovery and customization surface, and dedicated Projects navigation alongside the sidebar. These are review proposals requiring subsequent decisions and authorization. The campaign graph and existing destination contract remain governing.

For the operator-selected post-GD-03 visual direction and deferred interaction review agenda, see the [Scout mobile refinement brief](scout-mobile-refinement-brief.md).
