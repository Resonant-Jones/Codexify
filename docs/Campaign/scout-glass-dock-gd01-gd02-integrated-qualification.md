# GD-01 / GD-02 integrated qualification

**Disposition:** operator review pending; successful response readback not demonstrated. GD-03 and production release remain **HOLD**.

**Source:** GD-01 `ac87d28a40ea2026b6e3c24e28fee7662a7c580d`, GD-02 `5eebb014c8c5dfe41d9632e16b0ffc581679c77f`, layout correction `fd3f58474a1892d4810210c41c704dbd4387c273`. The physical device was ScoutNode, iPhone 16 Pro, iOS 27.3. The separate development app used `ai.resonantconstructs.codexify.scout.gd01-ipad-proof`; its temporary signing project omitted the widget. Device inventory listed original build 118 separately; installed bytes were not compared. Conversation contents and credentials are excluded from this receipt.

## Evidence

| Check | Outcome and limit |
| --- | --- |
| Defaults and preference foundation | GD-01/GD-02 focused tests passed 11; full package passed 205; unsigned native build succeeded. Package tests do not mount SwiftUI. Intentional empty Dock was tested at preference level, not physically in this session. |
| Resting Dock and composer | On the updated build, the single-line composer and Dock were visibly separated. The operator accepted this as partial GD-02 evidence. |
| Multiline and keyboard | A multiline draft appeared above the software keyboard while the Dock was hidden. After dismissal, the Dock returned and the draft remained visible above it. Touch targets, scrolling and additional device sizes were not fully qualified. |
| Projects | Dock activation opened the existing Projects sidebar. The displayed current project remained selected; no independent project identifier comparison was captured. |
| Library | Dock activation displayed the existing Library destination with Library selected. |
| Guardian and draft | Guardian returned to the same visibly identified conversation after Projects and Library; the unsent multiline draft remained visible. Exact internal thread identity was not independently captured. |
| Pushed detail and root return | Pending. The response-status link was visible after failure, but its detail and return were not observed. |
| Authenticated session | Operator reported signing in. Conversation messages loaded in the separate app; no credential or account-status proof was captured. The earlier five-second message-read timeout did not recur on the later successful display; its cause remains unresolved. |
| Active task | The operator submitted the one authorized inference and reported opening Library during processing. After returning, Scout displayed “Waiting for Guardian,” later “Guardian is preparing a reply.” The observer did not independently see task state while Library was visible; uninterrupted server execution is not proven. |
| Result readback | **Not passed.** The originating conversation displayed “Response failed. No assistant message was synthesized.” No completed assistant response was shown. No second inference was submitted. |

The five-second read timeout and the terminal inference failure are separate observations; their causes and any relationship are unknown. No application code or architecture was changed during this qualification. Greater Dock presence, bottom integration, optical material, sliding feedback, and a dedicated Projects destination remain deferred product-design observations. The existing [layout receipt](scout-glass-dock-gd-02-layout-correction.md) and [authentication receipt](scout-glass-dock-gd-02-auth-qualification.md) retain prior source and proof limits.

## Additional authorized inference — 2026-12-10

The operator accepted the historical failure investigation as inconclusive and authorized one additional test. On ScoutNode, the operator submitted a short request in the same visibly identified test conversation. Scout first displayed a waiting state; at the next observation, an assistant response was visible in that conversation. The response appeared complete between observations. No navigation occurred before first visible output. The operator was asked to perform a Library round trip, but it had not been observed at the time of this entry. No response content or credentials are recorded here.

This supports successful response readback in the originating visible conversation before navigation. It does **not** establish execution continuity while Library was visible, or readback after returning from Library. The earlier failed-task and pushed-detail observations remain as recorded in the authentication receipt. **Recommendation: HOLD integrated acceptance** until the required active-execution round trip and response readback are demonstrated and reviewed; GD-03 and release remain HOLD. The test was not repeated automatically and the historical failure was not further investigated.

## Operator-authorized active round trip — 2026-12-10

The operator authorized one further test inference, submitted it and reported switching to Library while Guardian was still working. Device Hub independently showed Library, but that screen did not expose task status; execution while Library was displayed is therefore operator-reported rather than independently observed. On return to Guardian, Scout displayed “Task completed. Messages refreshed.” The latest request and the beginning of the following Guardian response were visible together in the same visibly identified conversation. Response content is intentionally omitted. This supports successful response readback after the reported active round trip; it does not independently establish uninterrupted server execution, exact task identity or account-scoped durable attempt correlation.

The prior failed-task investigation remains accepted as inconclusive. Build 118 and the separate qualification app remain listed in device inventory; inventory does not verify installed bytes. No credentials were extracted, debugging infrastructure introduced, or further inference submitted. **Recommendation:** present the bounded GD-01/GD-02 evidence for operator acceptance, explicitly retaining the independent execution-observation and broader adaptive/accessibility gaps. This is not self-acceptance. GD-03 and release remain HOLD pending operator decision. Deferred Dock size, material, interaction and Projects design observations remain unchanged.
