# GD-03 staged Dock customization receipt

**Starting revision:** `27395a96a2f0304e7fabe82b0ea87faf92e74d79`. **Status:** implementation candidate; physical qualification incomplete and operator review pending. GD-04 and release remain HOLD.

The operator ratified bounded GD-01/GD-02 acceptance for campaign progression and authorized GD-03 plus one test inference for active-turn qualification. Existing evidence limits remain, including the operator-reported Library interval and unqualified adaptive/accessibility behavior.

The candidate adds a shared staged editor opened from a Dock long press or Settings. It presents a non-navigating Dock preview, eligible shortcuts, drag targets and labeled add, move and remove controls. Done calls the existing scoped preference commit and dismisses only on success; Cancel and other dismissals do not save. Reset changes only the staged order. Endpoint or account-generation change invalidates and dismisses the session. An intentional empty order can be saved and the Settings entry remains independent of the Dock. The existing registry, navigation and credential authority are unchanged.

Focused Dock tests passed 13/13; full Scout package tests passed 207/207. The unsigned native iOS build succeeded. SwiftPM excludes SwiftUI views, so these are not mounted interaction proof. A separate signed development build omitting the widget was installed on ScoutNode under `ai.resonantconstructs.codexify.scout.gd01-ipad-proof`; build 118 was not replaced.

On the initial device candidate, long press opened the editor. The operator reported using arrow controls to reorder, cancel, and reopen; the reopened editor visibly displayed the original order. The operator then reported a preview drag lifted but did not reorder. Subsequent builds still allowed icons to move without changing the staged order. Device Hub reproduced the failed drop while an arrow control updated both views.

The corrected editor measures each stationary preview slot and the preview bounds directly with SwiftUI geometry callbacks. On ScoutNode, Settings → Customize Dock opened with Guardian, Projects, Library. Dragging the Projects preview icon onto Guardian changed both the preview and rows to Projects, Guardian, Library. Done dismissed the editor to Settings. Opening Customize Dock again showed the saved order in both views. This verifies same-session save and reopen. Automated long presses during this run did not open the editor, so this check used Settings.

Cold relaunch, adding by drag, empty-Dock Settings recovery, reset, swipe dismissal, VoiceOver, physical scope transitions, rejected-save UI and active-turn qualification remain open. No inference has been submitted in GD-03.

The operator expressed a preference for rearranging icons directly on the Dock and selected finishing the staged editor first; direct manipulation remains for subsequent design review. The deferred Dock material, size, bottom integration, continuous sliding selection and dedicated Projects destination remain outside this change. No backend, migration or ADR change is intended. This receipt does not accept GD-03 or qualify release.
