# Private macOS Safari session qualification · 2026-11-28

**HOLD.** Evaluated clean AxisNode branch `codex/scout-safari-browser-companion` at `e977ad67d2822eefd483f62ab0087aa3e8a86c1b`, macOS 27.2.1 and Safari 27.2. No credentials were used. The operator confirms installation and opening of the corrected popup. No new native screenshot or installed-resource inspection was available in this run.

| Gate | Status | Evidence |
|---|---|---|
| 1. Native authority | BLOCKED | Operator observed the corrected popup and an all-websites browsing-history warning. Safari Settings grants, popup API readback, single-host grant/revoke, session lifecycle and cross-profile isolation remain unverified. The host command process reported no Accessibility or screen-capture access. |
| 2. Amendment | PASS | The operator explicitly accepted the proposal at `ee77541be011996a3946b692b3a48da34e4124d8` on 2026-11-28, subject to its native qualification gates. Scout retains its independent dispatch restriction and release posture remains HOLD. |
| 3. Desktop build activation | NOT RUN | No desktop-private target or output was created. Chrome and Scout retain their existing manifests and CSP. |
| 4. Persisted conversation | NOT RUN | No login, chat submission, accepted attempt, dismissal recovery, cross-client ID comparison or disconnect was exercised. |

## Authority evidence

The prior native WebKit reader reported storage only, zero requested host patterns and no injected or background content. The rebuilt Scout manifest requests only storage and sets `connect-src 'none'`. Its SHA-256 is `c90541113c7d42b902f12e0a216f53e7c2c65b80a555411af231459bbad788fc`; the generated popup references `sidepanel-DQ4hRPuT.js` and `sidepanel-nbRMdqaV.css`. In Safari Settings use Show in Finder to confirm the temporary installation points to this worktree's `frontend/dist/safari-extension`, then compare those resource names in the popup inspector. The operator report establishes presentation, not the installed bytes or effective permissions.

Apple documents user choices for site access, and Safari 18.4 fixed extension-page CORS to respect granted per-site permissions. Neither the Settings warning nor static manifest inspection determines the effective grants on this installation. The cause of the warning remains unresolved. Keep unrestricted access off. [Safari permissions](https://developer.apple.com/documentation/safariservices/managing-safari-web-extension-permissions) · [Safari 18.4](https://developer.apple.com/documentation/safari-release-notes/safari-18_4-release-notes)

## Operator-assisted proof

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
