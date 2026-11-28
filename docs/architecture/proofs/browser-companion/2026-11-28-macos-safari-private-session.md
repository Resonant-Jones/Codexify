# Private macOS Safari session qualification · 2026-11-28

**HOLD.** Evaluated clean AxisNode branch `codex/scout-safari-browser-companion` at `e977ad67d2822eefd483f62ab0087aa3e8a86c1b`, macOS 27.2.1 and Safari 27.2. No credentials were used. The operator confirms installation and opening of the corrected popup. No new native screenshot or installed-resource inspection was available in this run.

| Gate | Status | Evidence |
|---|---|---|
| 1. Native authority | BLOCKED | Operator-assisted native storage and single-host fixture checks passed as detailed below. The installed Companion's effective grants under the reported warning and the ordered disable/re-enable observation remain open. |
| 2. Amendment | PASS | The operator explicitly accepted the proposal at `ee77541be011996a3946b692b3a48da34e4124d8` on 2026-11-28, subject to its native qualification gates. Scout retains its independent dispatch restriction and release posture remains HOLD. |
| 3. Desktop build activation | NOT RUN | No desktop-private target or output was created. Chrome and Scout retain their existing manifests and CSP. |
| 4. Persisted conversation | NOT RUN | No login, chat submission, accepted attempt, dismissal recovery, cross-client ID comparison or disconnect was exercised. |

## Operator-assisted native Safari results

Evidence received after ADR acceptance at `d99bbe0e22249724cb3ab476db3fbc75f202cb85`. The operator executed the probes in Safari. The available evidence is the operator's report; a raw console transcript and screenshots did not accompany it.

| Observation | Status | Result |
|---|---|---|
| Documented non-secret storage probe | PASS | Operator reports all four values true. The documented procedure checks distinct session custody, requests trusted-context access, and checks marker readback and absence from local storage. |
| Popup dismissal and profile isolation | PASS | The session marker survived dismissal and reopening. It was absent in the second Safari profile tested. |
| Explicit session removal | PASS | The operator removed the marker successfully. |
| Single-host permission fixture | PASS | Grant, readback, revocation and explicit denial succeeded. Unrelated-host access remained false throughout. |
| Installed Companion permission reconciliation | BLOCKED | The fixture has its own extension identity. The actual installed Companion's resource identity, Settings choices and popup permission inventory are still needed to interpret its browsing-history warning. |
| Disable/re-enable | BLOCKED | The sequence relative to explicit marker removal was not established. Capture a fresh marker immediately before disabling, and read it after re-enabling before any cleanup or rewrite. |
| Port-specific grant semantics | NOT RUN | The host fixture does not establish isolation between ports. Exact normalized scheme, host and port checks at application dispatch remain mandatory. |
| Relaunch | NOT RUN | No controlled relaunch observation was supplied. Temporary installation removal cannot demonstrate permanent-install session cleanup. |

Record only the Companion's permission names, number of effective origins and whether unrestricted access is enabled in the test profile. Use Show in Finder and the popup's loaded asset names to identify the installed bundle. If the grant inventory conflicts with Settings, keep the discrepancy open. If the marker survives disable/re-enable, record retention explicitly and require an effective reauthorization boundary before handling credentials.

## Authority evidence

The prior native WebKit reader reported storage only, zero requested host patterns and no injected or background content. The rebuilt Scout manifest requests only storage and sets `connect-src 'none'`. Its SHA-256 is `c90541113c7d42b902f12e0a216f53e7c2c65b80a555411af231459bbad788fc`; the generated popup references `sidepanel-DQ4hRPuT.js` and `sidepanel-nbRMdqaV.css`. In Safari Settings use Show in Finder to confirm the temporary installation points to this worktree's `frontend/dist/safari-extension`, then compare those resource names in the popup inspector. The operator report establishes presentation, not the installed bytes or effective permissions.

Apple documents user choices for site access, and Safari 18.4 fixed extension-page CORS to respect granted per-site permissions. Neither the Settings warning nor static manifest inspection determines the effective grants on this installation. The cause of the warning remains unresolved. Keep unrestricted access off. [Safari permissions](https://developer.apple.com/documentation/safariservices/managing-safari-web-extension-permissions) · [Safari 18.4](https://developer.apple.com/documentation/safari-release-notes/safari-18_4-release-notes)

## Direct Safari access on AxisNode

At `dd94424de5ac75cb62caa87abdc058677a4c6b7b`, Safari 27.2 was running in the local Aqua login session. Selecting Safari through AxisNode’s native computer-use connector returned `Sky Computer Use native pipe startup failed`, including after a clean connector-session reset. A second check used the system Accessibility API directly. Asking for attribute names on the Safari application element returned `kAXErrorAPIDisabled` (−25211) before any window or tab contents were read. Both Accessibility trust and screen-capture preflight returned false for the command process, launched by the signed `dev.codexify` host.

These observations establish a host-side blocker. They provide no new evidence about the Companion’s website permissions or session invalidation. No toggle sequence was started. The outstanding observations require access to the dedicated test profile. The operator can authorize the signed AxisNode host through macOS Accessibility for supervised direct inspection; the two operator-assisted observations below remain available if preferred.

The continuation reran all 121 extension tests, both existing builds and the Scout staging comparison successfully. Each emitted manifest matched its source. Desktop-private activation and canonical conversation readback remain pending Gate 1.

## Native probe procedure

1. Use a dedicated test profile on a blank tab. Capture the extension's exact warning and website-access choices with personal sites redacted. In the popup inspector compare the reported origins and permissions from `await browser.permissions.getAll()` with Settings. Record only test-origin grants and whether unrelated grants exist. Do not inspect browsing history.
2. In that extension context run the snippet below with a fresh, non-secret marker name for this run. It checks that the session area is distinct, that trusted-only access can be set, and that the marker is absent from local storage. Record booleans or errors only.

```js
const key = "cx11-probe-REPLACE-WITH-UNIQUE-SUFFIX";
const { local, session } = browser.storage;
if (!session || session === local) throw Error("No separate session area");
await session.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" });
await session.set({ [key]: "fixture" });
console.log((await session.get(key))[key] === "fixture", !(key in await local.get(key)));
```

3. Dismiss and reopen the popup. Read the same key in a fresh inspector context. Check the same key from a second clean test profile before writing anything there. Disable and re-enable the extension and read again. Record each observation independently. Exercise explicit removal with a fresh marker using `await browser.storage.session.remove(key)` and confirm absence. Quit and relaunch only in a controlled test session; record temporary installation removal separately from marker loss. Permanent-install restart behavior remains unqualified. [WebKit session storage](https://webkit.org/blog/13966/webkit-features-in-safari-16-4/#session-storage) · [WebKit trusted contexts](https://webkit.org/blog/14735/webkit-features-in-safari-17-1/#safari-extensions-updates)
4. The gated artifact declares no optional hosts. Use a separate credential-free controlled fixture declaring just one test HTTPS host. From a popup button request that declared host. Record the actual prompt, denial, explicit grant, `permissions.contains`, `getAll`, removal and post-removal denial. Check an unrelated fixture host remains ungranted throughout. Record whether the pattern distinguishes ports. Do not use all-sites access, credentials or page scripts. Require application-level port enforcement independently.

## Reconciliation and validation

Remote main was verified with `git ls-remote origin refs/heads/main` at `3e97365f1005ff7ccc5df740732107bdbfa05ec8`, matching the local tracking ref. ADRs 005, 038, 051, 091, 092 and 098 matched across revisions. The upstream chat-runtime change covers ordinary chat thinking effort. Neither the updated indexes nor local Chrome client notes grant Safari account authority. Release posture remains HOLD.

The shared request layer covers login, logout, project and thread reads, message and completion writes, profile preferences, approvals, cancellation and task events. Guardian login/logout and task-event consumers remain authoritative. Existing fixture tests exercise the Safari pre-dispatch gate, session storage checks, redirect rejection, account switching and late-response rejection. These checks do not exercise a Safari grant dialog or prove a persisted Safari conversation.

Commands executed from the evaluated worktree:

```sh
git merge-base --is-ancestor e977ad67d2822eefd483f62ab0087aa3e8a86c1b HEAD
git status --short --branch
pnpm --dir frontend test:chrome-extension
pnpm --dir frontend build:chrome-extension
pnpm --dir frontend build:safari-extension
cmp frontend/dist/chrome-extension/manifest.json frontend/chrome-extension/manifest.json
cmp frontend/dist/safari-extension/manifest.json frontend/chrome-extension/manifest.safari.json
scout_tmp=$(mktemp -d)
mobile/scout-ios/scripts/stage-safari-extension.sh "$scout_tmp/resources"
diff -qr frontend/dist/safari-extension "$scout_tmp/resources"
git diff --check
```

PASS for ancestry, all 121 extension tests, both existing builds, both manifest comparisons, fresh Scout staging and the diff check. Chrome retains its side panel, storage and optional host declarations with the default MV3 CSP. The Scout artifact retains its gated popup. The proposed desktop build and its CSP inspection await Gate 1. No TypeScript-wide check was run.

At the evidence update, the 121 extension tests, both existing builds, manifest comparisons, fresh Scout staging comparison and diff check passed again. Gate 2 remains accepted. No desktop activation or authenticated proof was exercised.
