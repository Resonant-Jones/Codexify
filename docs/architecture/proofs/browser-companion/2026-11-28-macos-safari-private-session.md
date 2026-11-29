# Private macOS Safari session qualification · 2026-11-28

**Release HOLD.** Gate 1 passed on AxisNode in macOS 27.2.1 and Safari 27.2. The operator accepted the bounded ADR-051 amendment at `d99bbe0e22249724cb3ab476db3fbc75f202cb85`. The native observations below used a temporary extension, a dedicated Safari profile and non-secret fixture values.

| Gate | Status | Evidence |
|---|---|---|
| 1. Native permission and credential custody | PASS | The installed gated Companion exposed only storage and zero origins. A fresh trusted-session marker cleared during a controlled disable/re-enable sequence. The operator separately tested profile isolation and a single optional host. |
| 2. ADR-051 amendment | PASS | Operator approval applies to the manually installed desktop client and one explicitly selected private HTTPS origin. |
| 3. Desktop build activation | PASS | Separate desktop output, one-host fixture manifest, exact-origin CSP and shared UI/API passed automated checks. Native WebKit also parsed the configured manifest. Authenticated Safari dispatch belongs to Gate 4. |
| 4. Persisted conversation | BLOCKED | A disposable private Guardian origin, account and thread have not been designated for this run. Login, acceptance, dismissal and canonical cross-client readback still require a live test. |

## Installed Companion in native Safari

At `dbbabfa41` the operator enabled macOS Accessibility for the signed AxisNode host and authenticated Safari’s temporary installation prompt locally. In Safari Settings, Show in Finder resolved to this worktree’s `frontend/dist/safari-extension/`. The selected extension was **Codexify Browser Companion 0.2.0**. The test used the actual toolbar popup on a blank tab in the dedicated **CX11 Qualification** profile.

| Observation | Status | Native evidence |
|---|---|---|
| Effective permissions | PASS | Safari Settings said the Companion did not have permission to read, alter or transmit content from any webpages. In the popup’s Web Inspector, `browser.permissions.getAll()` returned only `storage` and zero origins. `typeof browser.history` returned `undefined`. |
| Trusted session custody | PASS | The popup had distinct session and local areas. Setting `TRUSTED_CONTEXTS` succeeded. A fresh non-secret marker read back correctly in session and was absent from local. |
| Desktop runtime APIs in the installed gated popup | PASS | At `22febb5bdd95926134357dd43c1972d6ec13226b`, the operator reopened the CX11 Qualification profile. In the Companion popup’s Web Inspector, `navigator.locks.request` acquired and released a fresh named lock. A `browser.storage.onChanged` listener received the matching session-area event for a new non-secret fixture key. Removing the listener and key succeeded, and readback confirmed the key absent. |
| Permission-loss listener availability | PASS | In the same probe, both listener methods on `browser.permissions.onRemoved` were present. No website grant was changed in this check. |
| Disable/re-enable invalidation | PASS | Closed Inspector and popup, toggled the installed Companion from enabled to disabled and back to enabled, then reopened the popup in the same profile. The first session read found the marker absent. The sequence involved no reload, quit, removal, cleanup, rewrite or profile switch. |
| Temporary installation on relaunch | PASS | Safari exited during creation of the dedicated profile before the marker experiment. After relaunch the previous temporary extensions were absent. The operator authenticated reinstallation of the gated Companion. The other temporary extensions were not reinstalled during this check. |
| Permanent installation on restart | NOT RUN | A permanently installed extension was unavailable. |
| Native separation between ports | NOT RUN | The host-permission fixture demonstrated hostname grants. The application must independently compare the exact normalized origin, including its effective port. |

The earlier browsing-history warning remains unexplained. Settings, the installed manifest and the popup’s effective grants agreed for this profile at the time of inspection. No test required opening browsing history or enabling all websites. This observation applies to the gated Companion. A configured desktop artifact has its own manifest and requires a separate consent and network exercise. No native screenshot was captured in this sequence.

## Earlier operator-assisted native Safari results

The operator executed these probes in Safari before the direct inspection above. The report was recorded at `dd94424de5ac75cb62caa87abdc058677a4c6b7b`. Raw console output and screenshots did not accompany it.

| Observation | Status | Result |
|---|---|---|
| Documented non-secret storage probe | PASS | Operator reports all four values true. The documented procedure checks distinct session custody, requests trusted-context access, and checks marker readback and absence from local storage. |
| Popup dismissal and profile isolation | PASS | The session marker survived dismissal and reopening. It was absent in the second Safari profile tested. |
| Explicit session removal | PASS | The operator removed the marker successfully. |
| Single-host permission fixture | PASS | Grant, readback, revocation and explicit denial succeeded. Unrelated-host access remained false throughout. |

The operator report left the installed resource, effective grants, disable/re-enable order and relaunch open. The later native observations above address those points for the temporary installation.

## Authority evidence

The prior native WebKit reader reported storage only, zero requested host patterns and no injected or background content. The rebuilt Scout manifest requests only storage and sets `connect-src 'none'`. Its SHA-256 is `c90541113c7d42b902f12e0a216f53e7c2c65b80a555411af231459bbad788fc`; the generated popup references `sidepanel-DQ4hRPuT.js` and `sidepanel-nbRMdqaV.css`. Those asset names identify the earlier build. Later direct inspection verified the install directory and effective grants as described above. The popup assets can change with each rebuild.

Apple documents user choices for site access, and Safari 18.4 fixed extension-page CORS to respect granted per-site permissions. Neither the Settings warning nor static manifest inspection determines the effective grants on this installation. The cause of the warning remains unresolved. Keep unrestricted access off. [Safari permissions](https://developer.apple.com/documentation/safariservices/managing-safari-web-extension-permissions) · [Safari 18.4](https://developer.apple.com/documentation/safari-release-notes/safari-18_4-release-notes)

## Initial direct-access attempt on AxisNode

At `dd94424de5ac75cb62caa87abdc058677a4c6b7b`, Safari 27.2 was running in the local Aqua login session. Selecting Safari through AxisNode’s native computer-use connector returned `Sky Computer Use native pipe startup failed`, including after a clean connector-session reset. A second check used the system Accessibility API directly. Asking for attribute names on the Safari application element returned `kAXErrorAPIDisabled` (−25211) before any window or tab contents were read. Both Accessibility trust and screen-capture preflight returned false for the command process, launched by the signed `dev.codexify` host.

The operator subsequently granted Accessibility, allowing the native inspection recorded above. The marker experiment began after that grant.

The continuation reran all 121 extension tests, both existing builds and the Scout staging comparison successfully. Each emitted manifest matched its source. At that revision the outstanding Gate 1 checks had blocked activation and readback.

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

## Baseline reconciliation and validation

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

PASS for ancestry, all 121 extension tests, both existing builds, both manifest comparisons, fresh Scout staging and the diff check. Chrome retains its side panel, storage and optional host declarations with the default MV3 CSP. The Scout artifact retains its gated popup. At that revision the proposed desktop build and its CSP inspection awaited Gate 1. No TypeScript-wide check was run.

At the evidence update, the 121 extension tests, both existing builds, manifest comparisons, fresh Scout staging comparison and diff check passed again. Gate 2 remains accepted. No desktop activation or authenticated proof was exercised.

## Desktop build and regression evidence

The implementation was evaluated as scoped changes on top of `dbbabfa41` in the original AxisNode worktree. The three builds share the React application. Chrome retains its existing side panel and optional host declarations. The Scout build still uses `connect-src 'none'`, has zero host declarations and is the only source for the Scout staging script. An unconfigured desktop build also has zero host declarations and blocks network access.

| Check | Status | Evidence and limits |
|---|---|---|
| Private Desktop temporary install and toolbar popup | PASS | At `65c13b96b0c24085db53ae0e00fe8d2207c4f0f1`, Safari 27.2 on AxisNode (macOS 27.2.1) accepted `frontend/dist/safari-desktop-extension/` through **Settings → Developer → Add Temporary Extension**. Settings listed **Codexify Browser Companion (Private Desktop) 0.2.0**. Its checkbox was enabled in **Profiles → CX11 Qualification → Extensions**. Opening its own toolbar action displayed the popup and the no-private-server setup notice. This installed artifact matched the unconfigured desktop manifest and declared zero hosts. |
| Configured desktop manifest | PASS | With the reserved fixture origin `https://guardian.example.test:9443`, the desktop artifact declared only `storage` and optional `https://guardian.example.test/*`. CSP allowed only the configured HTTPS origin and port. macOS WebKit parsed the MV3 manifest with no errors, required hosts, background execution or injected content. |
| Match-pattern granularity | PASS | The native WebKit matcher accepted both 9443 and 9555 on the fixture HTTPS host. It rejected HTTP and a different hostname. The extension regressions separately rejected a different effective port before dispatch. Installed Safari consent across ports was not exercised. |
| Request and custody isolation | PASS | Fixture tests cover grant denial, explicit host and port selection, redirect rejection, expired or replaced credentials, login, protected reads and task observation. The two-listener loopback redirect test recorded zero requests at the second listener. Web Locks and storage-change notifications are required for the desktop target to admit a connection. |
| Recovery after dismissal in regression fixture | PASS | Reopening restored the scoped accepted attempt, read its correlated terminal receipt and checked for its linked persisted assistant message. A missing or differently identified reply did not satisfy completion. Recovery used readback and observation without submission or cancellation. |
| Session invalidation and disconnect | PASS | Under regression, an ordinary route denial preserved the session. Guardian’s explicit invalid-session signal required a fresh login. A disconnect marker in session storage stopped ordinary dispatch before remote logout and survived dismissal during cleanup. A retained grant produced a Safari Settings notice. |
| Private sign-in form in WebKit | PASS | At `7c23d6f18374`, a nonpersistent `WKWebExtensionController` loaded each production bundle with storage permission and zero website grants. The installed, unconfigured bundle rendered the no-server notice. A separate build pinned to the tester from the operations runbook rendered the server address, username, password and submit controls. Neither bundle showed a local API-key input. No form was submitted. |
| Private Safari login and persisted turn | BLOCKED | The documented tester hostname failed to resolve from AxisNode. Tailscale's resolver returned `RCodeNameError` for both A and AAAA. The installed desktop artifact still has no origin, and no disposable account or thread has been designated. No login, accepted attempt or persisted reply has been observed in Safari. |
| Native screenshots | NOT RUN | Screen Recording preflight was false. The actual popup and Settings observations above were obtained using Accessibility and Web Inspector. |

The open desktop popup listens for permission loss. On reopening, the client checks the effective grant before protected access. Removal and regrant entirely while the popup is unloaded cannot be distinguished from an uninterrupted grant with the available evidence. Restart of a permanent installation remains untested. Safari supplied Web Locks and session-change notifications in the installed gated popup. The installed desktop popup has no configured origin. The live run requires rebuilding for the designated private origin, reloading in Safari and signing in with a disposable account. The desktop build checks these capabilities before admitting a connection.

AxisNode’s local setup inspection (`./scripts/setup --json --inspect --no-open`) found the host prerequisites. Its Docker engine had no Codexify Guardian backend or chat worker, and the documented local development and tester ports had no listeners. The VaultNode management connector was unavailable during inspection. Its status does not establish whether the tester is running. The separate desktop build stayed in a temporary directory while the choice of private server was pending. [Tester topology](../../../Ops/friends-family-tester-runtime.md) · [Documented tester endpoint](../../../Ops/tailscale-scoped-load-fix.md)

The live proof still needs a baseline and final readback of the same disposable thread. Its messages route supplies the canonical user and assistant message IDs. The thread’s task receipts supply the thread, request, turn and task IDs plus the terminal attempt’s `completed_message_id`. Compare the before/after IDs against one uniquely marked submission, then repeat readback to establish stable counts. The expected evidence is one new authored message, one accepted attempt and one linked persisted assistant message after popup dismissal. Record only sanitized IDs and counts. No such IDs have been observed for this target.

Desktop checks executed from the worktree included:

```sh
pnpm --dir frontend test:chrome-extension
pnpm --dir frontend build:chrome-extension
pnpm --dir frontend build:safari-extension
env -u CODEXIFY_SAFARI_PRIVATE_ORIGIN pnpm --dir frontend build:safari-desktop-extension
CODEXIFY_SAFARI_PRIVATE_ORIGIN=https://guardian.example.test:9443 pnpm --dir frontend build:safari-desktop-extension
xcrun clang -fobjc-arc -fmodules -framework Foundation -framework WebKit /tmp/cx11-wk-reader.oJW2TEhd/read.m -o /tmp/cx11-wk-reader.oJW2TEhd/read
/tmp/cx11-wk-reader.oJW2TEhd/read "$PWD/frontend/dist/safari-desktop-extension"
git diff --exit-code e977ad67d2822eefd483f62ab0087aa3e8a86c1b -- frontend/chrome-extension/manifest.json frontend/chrome-extension/manifest.safari.json mobile/scout-ios/scripts/stage-safari-extension.sh
cmp frontend/dist/chrome-extension/manifest.json frontend/chrome-extension/manifest.json
cmp frontend/dist/safari-extension/manifest.json frontend/chrome-extension/manifest.safari.json
stage=$(mktemp -d /private/tmp/cx11-scout-staging.XXXXXX)
mobile/scout-ios/scripts/stage-safari-extension.sh "$stage/resources"
diff -qr frontend/dist/safari-extension "$stage/resources"
pnpm --dir frontend typecheck
git diff --check
```

All **148 extension tests** and all three production builds passed. Both baseline manifest comparisons, the unconfigured desktop manifest comparison, fresh Scout resource staging, ancestry and diff checks passed. The on-disk desktop output was rebuilt without a live origin.

The frontend-wide typecheck returned exit 2 and included the existing TS2366 at `frontend/src/contracts/runtimeTokens.ts:131`. An isolated typecheck of the popup application entry also reported that diagnostic. The extension test runner and production builds have separate results.

The configured fixture manifest had SHA-256 `eb65de2f06caae87e359e6c22aa59b0a23fc9eecc63dd878815146b5b0f37ddc`. The final desktop output can be rebuilt without an origin to restore the default closed configuration. The project-wide typecheck failed with 120 diagnostics, including TS2366 at `frontend/src/contracts/runtimeTokens.ts:131`. A separate shared-popup entry typecheck reproduced that diagnostic. TypeScript contract changes were outside scope.
