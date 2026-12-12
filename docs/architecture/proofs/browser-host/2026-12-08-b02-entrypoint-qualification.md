# B02 Browser Host Entrypoint Qualification

**Campaign:** `2026-12-07::desktop_browser_workspace::001`
**Task:** B02 / `qualify_host_entrypoint`
**Outcome:** **Blocked before runtime execution**
**Evidence posture:** Local macOS preflight only
**ADR impact:** ADR-054 unchanged
**Date:** 2026-12-09

## Result

B02 stopped at dependency-tool preflight. The required `npm` executable and
`npm-cli.js` were not present on `PATH` or in the bounded local toolchain
locations inspected. The Task Spec requires a complete `npm ls --all` graph
and comparison of installed package paths and versions with the committed
lockfile before Electron launch. That graph could not be inspected, so the
production-entrypoint diagnostic was not run.

This is a blocked B02 reporting outcome. It does **not** qualify the Browser
Host and does **not** automatically satisfy B03-A's B02 dependency. Read-only
architecture research can continue independently; dependent implementation
remains gated until the B02 evidence is reviewed and the campaign dependency
status is explicitly reconciled.

## Source and Git preflight

- Repository: `/Volumes/Dev_SSD/Codexify-main`
- Branch: `main`
- Source HEAD: `3a4bd04e45cdd9f38803b7f35d2840934a1a0b23`
- Authorized Task Spec commit ancestry check: passed (exit 0).
- Browser Host tracked and staged diffs: empty (commands exit 0).
- Git index: no staged entries and no unmerged entries.
- The authorized receipt path was absent before creation (`test -e` exit 1).
- Existing unrelated untracked paths were left untouched.

## Host and Node observations

- `sw_vers`: macOS `27.2.1`, build `26B131` (exit 0).
- `uname -m`: `arm64` (exit 0).
- `command -v node`: `/Applications/ChatGPT.app/Contents/Resources/node` (exit 0).
- Node `process.execPath`: `/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node`.
- Node version/platform/architecture: `v24.22.3`, `darwin`, `arm64` (exit 0).
- Node executable SHA-256: `fc9fe6415d4708934b41ae64626d7f466faf189508ebdac788d2da8f4b1a6927`.
- The manifest declares Node `>=20`; the locked Electron package metadata declares `>=22.12.0`. The observed Node version meets those version floors, but this does not resolve the missing npm preflight.

Package and lockfile SHA-256 values:

| File | SHA-256 |
| --- | --- |
| `browser_host/package.json` | `fc234794bbfb9505bb0e5036cb05bfb3e3e3b5b8662114df2cb7f8a0b9bf545a` |
| `browser_host/package-lock.json` | `7c28e84a6c8aa092127becfb0b2c163e4a85835646184e2bcc01bf50468540f3` |
| `browser_host/contracts/package.json` | `7c0e1a97ac46b7e0b8960c045f14d452b3d375c7e6fea58271138fc60cbd7470` |
| `browser_host/contracts/package-lock.json` | `fdefd7f3d7753a4383c589265be2bcb344f61e9b93f1ccf73a46ede39abcd29d` |

These are input identities only. The installed graph and installed package
content integrity were not qualified.

## Blocker and command results

The following toolchain checks ran from `browser_host/`:

| Command | Result |
| --- | --- |
| `command -v npm` | Exit 1; no executable path returned. |
| `npm --version` | Exit 127; `npm: command not found`. |
| Bounded npm/npm-cli search in PATH, nvm, Volta, mise, asdf, Homebrew, `/usr/local`, ChatGPT app resources, `browser_host/node_modules`, and the retained B00-B tool directory | Exit 0; no npm executable or `npm-cli.js` found. |
| `npm ls --all --json --long` | Not run: required npm executable is absent. |
| Installed-to-lockfile package-path and version comparison | Not performed. |

Corepack and a pnpm tool were present, but were not substituted. No package
manager or dependencies were installed, downloaded, or changed. No source,
manifest, lockfile, or dependency tree was modified.

## Network and timeout safeguards

- The deterministic Guardian stub and fixture bind to `127.0.0.1` on
  task-selected ephemeral ports. External network access remained prohibited.
- The B00-B blanket network-denied profile was inspected but not applied; no
  B02 network-control policy was tested or applied. External-egress prevention
  was not independently enforced or qualified. No B02 network requests were
  made. The diagnostic's macOS assessment includes `spctl --assess`, whose
  possible external trust-service behavior was not tested; this remains a
  pre-launch boundary to resolve if B02 is retried.
- `/usr/bin/timeout` was available. A bounded `sleep` process-group probe
  returned timeout exit 124 and the child was absent afterward. This verifies
  the supervisor's basic timeout behavior for that probe only; it does not
  qualify a Browser Host run or its profile cleanup.
- Runner source inspection confirmed per-operation timeouts but no overall
  wall-clock deadline. Some Playwright waits and close operations lack explicit
  timeouts. The direct-launch timeout sends SIGTERM and resolves without
  observing child exit; its profile removal is attempted in `finally`, but
  its `temporaryProfileRemaining: false` field is set before removal and is
  not rechecked. The Playwright profile has a post-removal existence check.
  These are source-level findings; no Electron process was started.

The first timeout-probe wrapper exited 1 because zsh reserves the variable
`status`; the corrected probe produced the result above. The test child was
absent afterward.

## Runtime, cleanup, and evidence boundary

- `run-live-electron-launch-proof.js`: not run.
- `validate-live-electron-launch-proof.js`: not run.
- `test/live-electron-launch.test.js`: not run.
- Electron/Browser Host process preflight (`pgrep -x Electron`): exit 1, no
  matching process.
- No fixture or stub server, Electron child, or Browser Host temporary profile
  was created. No runtime cleanup was required.
- No runner-generated proof JSON, cleanup record, or screenshot exists.
- Retained preflight record: `/private/tmp/codexify-b02-entrypoint-20261209.Wajg9Y/preflight.md`.
- Preflight record SHA-256: `55c66c549edafeb836d4476f0e7c667171c03e3b22e5312d3877aafc35d21075`.

Historical evidence remains distinct: the 2026-08-02 entrypoint packet was
`next-proof-needed` after Electron aborted before trusted-window creation. The
2026-08-04 reconciliation recorded 18 clean exits; readiness/window/page-load
sentinels were observed in 12 attempts, while six LaunchServices child
sentinels were not captured. Neither establishes current production-entrypoint
qualification.

## ADR and documentation follow-through

ADR-054 remains unchanged. This receipt records a preflight blocker only; it
does not widen Browser Host, desktop, Guardian, signing, packaging, or release
claims. Production Guardian authentication, arbitrary-web navigation,
desktop-to-host integration, Browser Workspace availability, and release
qualification remain unproven.

## Closeout

The B02 task stopped before runtime at the missing npm dependency-graph
preflight. The receipt is eligible for task-level reporting review, but B02
host qualification and the B03-A dependency remain unresolved. No subsequent
campaign task was started.
