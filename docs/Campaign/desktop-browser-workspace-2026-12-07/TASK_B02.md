# B02 — Qualify the Browser Host Production Entrypoint

**Status:** Prepared for review; do not execute without separate human authorization.
**Campaign:** `2026-12-07::desktop_browser_workspace::001`
**Task ID:** B02 / `qualify_host_entrypoint`
**Workflow:** `proof_runbook`
**Task kind:** Bounded runtime qualification
**Evidence posture:** Local macOS process and fixture proof
**Risk:** MED
**ADR impact:** ADR-054 unchanged.

## Objective

On one named macOS target, rerun the existing bounded diagnostic against the
production-owned `browser_host/src/main.js` entrypoint using the repository's
already-installed Browser Host dependency graph. Record each evidence boundary
separately: Electron binary/minimal launch, production entrypoint resolution,
trusted shell readiness, isolated remote renderer behavior, deterministic
loopback negotiation, fixture navigation after compatibility, and process and
temporary-profile cleanup.

This is a proof task. A blocked or indeterminate result is acceptable and must
be recorded honestly. Do not modify source, provision dependencies, repair the
environment, change macOS security settings, or infer release readiness.

## Evidence reconciled before execution

- The package manifest declares Node `>=20`, pins Electron `43.2.0` and
  Playwright `1.62.1`, and has a committed `browser_host/package-lock.json`.
- `browser_host/README.md` describes the canonical source root and says its
  current posture is development/internal unsigned proof. It documents
  `diagnose:live-electron`, `proof:live-electron`, and its validator.
- The diagnostic resolves and launches the production `src/main.js` entrypoint
  through Playwright Electron, observes the trusted window/preload/state,
  negotiates with a deterministic local stub before fixture loading, checks
  remote renderer authority denial, and records cleanup. It does not perform
  capture or attachment.
- The existing committed live-entrypoint packet at
  `docs/architecture/proofs/browser-host/2026-08-02-live-electron-launch/`
  is `next-proof-needed`: Electron aborted before the trusted window was
  created; temporary-profile cleanup passed. This is historical evidence for
  its recorded source and machine only.
- The 2026-08-04 Electron reconciliation reports 18 clean exits; readiness,
  window, and page-load sentinels were observed in 12 attempts. Six
  LaunchServices child sentinels were not captured. It explicitly does not
  claim production Browser Host qualification. This bounded evidence does not
  substitute for this task's current entrypoint run.
- A separate development Guardian negotiation/attachment path exists. It is
  not the deterministic loopback proof below and cannot establish production
  Guardian authentication or release support.

## Governing sources

Read the current versions before execution:

1. `AGENTS.md` and any applicable nested instructions.
2. `docs/architecture/00-current-state.md`.
3. `docs/architecture/adr/adr-index.md` and
   `docs/architecture/README.md`.
4. `docs/architecture/adr/054-browser-host-topology-and-release-ownership.md`.
5. `docs/architecture/browser-authority-and-context-boundary-contract.md`.
6. `docs/architecture/browser-host-guardian-contract.md`.
7. `docs/Campaign/desktop-browser-workspace-2026-12-07/CAMPAIGN_DESIGN.md`.
8. `browser_host/README.md`, `browser_host/package.json`,
   `browser_host/package-lock.json`, the diagnostic and validator scripts, and
   the historical proof packets named above.

## Authorized files and artifacts

The only authorized repository change during execution is creation of:

`docs/architecture/proofs/browser-host/2026-12-08-b02-entrypoint-qualification.md`

Do not overwrite it if it already exists or has changes. Do not modify the
campaign, ADRs, Browser Host source, manifests, lockfiles, generated proof
runners, frontend, Tauri, Guardian, or any other repository file.

Place the diagnostic runner's generated output in a task-owned directory under
`/private/tmp/codexify-b02-entrypoint-<unique>/`. Preserve the generated
`manifest.json`, `proof.json`, `proof.md`, `cleanup.json`, generated
`delegation-receipt.json`, and any screenshot until closeout review. Record
their paths and SHA-256 hashes in the repository receipt. Do not copy raw
diagnostic output, screenshots, machine usernames, environment dumps, crash
reports, protocol bodies, secrets, credentials, grants, cookies, or page
content into the repository. The runner-generated delegation receipt is
metadata about its own invocation only; it is not Browser Host runtime proof.

## Scope and safety boundaries

- Use only the existing repository checkout and installed
  `browser_host/node_modules`. Permit task-owned loopback HTTP communication
  bound to `127.0.0.1` on task-selected ephemeral ports, as used by the
  deterministic Guardian stub and fixture. All external network access is
  prohibited.
- Do not apply the B00-B blanket network-denied profile if it blocks the
  required loopback connections. Before launch, inspect the proof path for
  network destinations. If an independently enforced egress control is
  available without changing system security settings, configure and verify
  that it permits only the task's loopback endpoints while denying external
  egress; record the control and its probe results. If there is no such
  control, describe external-egress prevention as procedural, not enforced.
  If the diagnostic or macOS trust assessment might attempt an external
  connection and that attempt cannot be safely denied, stop before launch and
  record the blocker. Never infer enforcement from the absence of a logged
  external request.
- Do not run `npm install`, `npm ci`, package-manager repair, Electron download,
  version migration, re-signing, quarantine removal, `sudo`, Gatekeeper/SIP
  changes, or Electron sandbox bypass flags.
- Do not select Node based on its origin alone. First record the exact selected
  Node executable path, SHA-256, version, architecture, and the package's
  declared Node requirement. The selected binary must satisfy `>=20`, be
  locally present, and be an executable regular file. The selection may be an
  existing system, project, or isolated runtime, including the previously
  qualified Node 20 binary only if it still passes identity checks. Do not
  assume ChatGPT's bundled Node or the B00-B binary is appropriate without
  checking it.
- Inspect the complete installed dependency graph and compare each applicable
  installed package resolution with the committed package lock before launch.
  No lockfile or dependency-tree mutation is permitted. Matching installed
  metadata to lockfile metadata does not cryptographically verify installed
  package contents.
- The diagnostic must use its existing production entrypoint, trusted-shell
  settings, and deterministic loopback Guardian stub/fixture. No real website,
  production Guardian, production credential, account, capture, or attachment
  is in scope.
- Do not infer that a Node process launched, Electron `--version` worked, or a
  minimal Electron app launched from a different proof as evidence that this
  production Browser Host entrypoint is ready.
- A `next-proof-needed`, failed launch, sandbox/environment block, or
  indeterminate milestone is an acceptable terminal outcome. Do not make
  repeated attempts, try alternate Electron versions, or change the host to
  force a pass.

## Preflight and stop conditions

From the repository root, record:

```sh
git rev-parse HEAD
git status --short --branch
git diff --cached --name-status
git ls-files --unmerged
git diff -- browser_host
git diff --cached -- browser_host
sw_vers
uname -m
```

Stop before runtime execution if the index has staged or unmerged entries; if
Browser Host tracked files have unexplained changes; if the receipt already
exists; if the accepted campaign/ADR no longer permits this proof; if required
local tools or installed packages are absent or inconsistent; if the selected
Node is below the declared requirement; or if external network permission,
system security changes, download, installation, permission elevation, or a
system prompt would be needed. A task-owned loopback-only connection is
permitted as specified above; external network access remains prohibited.
Preserve all existing work and report the precise blocker.

Record the exact Node executable and hash without printing its environment:

```sh
command -v node
node --version
node -p 'JSON.stringify({execPath:process.execPath,version:process.version,platform:process.platform,arch:process.arch})'
shasum -a 256 "$(command -v node)"
```

Use the resolved executable path explicitly for all Node-backed B02 commands.
Inspect only non-secret dependency metadata. Verify that the `npm` executable
is locally present, record its path and version, and ensure its shebang resolves
through the selected Node path (put the selected Node directory first in the
task's `PATH` and verify `command -v node` resolves to `B02_NODE`):

```sh
command -v npm
npm --version
npm ls --all --json --long > "$B02_OUT/npm-ls.json"
node -p 'JSON.stringify({node:require("./package.json").engines.node,electron:require("electron/package.json").version,playwright:require("playwright/package.json").version,contracts:require("./contracts/package.json").version})'
shasum -a 256 package.json package-lock.json contracts/package.json contracts/package-lock.json
```

Run these from `browser_host/`. Record each command and exit status. `B02_OUT`
must already be a verified task-owned directory. Capture the complete
`npm ls --all --json --long` output there. Compare every installed package path
and version reported by that graph with the corresponding `packages` entry in
`package-lock.json`; check the lockfile's `resolved`, `integrity`, and `link`
metadata where applicable, including nested resolutions and the local
contracts link. Stop if the graph is incomplete, invalid, extraneous, or
cannot be mapped unambiguously to the lockfile. Do not run a command that
resolves, downloads, or updates packages. This is a metadata correspondence
check; it does not prove that installed files match the package tarball's
cryptographic integrity digest.

## Runtime proof procedure

Before package inspection, create a unique output directory under
`/private/tmp`; verify it is new and owned by this task. Capture start time and
baseline Browser Host/Electron process inventory using bounded process
matching. Do not log unrelated command lines or terminate unrelated
processes. The fixture and Guardian stub bind only to `127.0.0.1` on ephemeral
ports. The runner creates temporary profile directories with `fs.mkdtempSync`
before each Electron launch and has cleanup in `finally` blocks. Snapshot the
relevant profile-name inventory before and after execution so any newly
created task-owned profiles can be checked; do not delete a path unless this
run's ownership is established.

The existing runner has bounded timeouts on several operations: its Electron
binary check uses 10 seconds; its direct launch waits 2.5 seconds before
sending SIGTERM; Playwright launch uses 30 seconds; negotiation state waits use
3 and 15 seconds; and `spawnSync` commands default to 5 seconds. These do not
bound the whole runner: no explicit timeout is set for `app.firstWindow()`,
`waitForLoadState()`, renderer evaluations, `app.close()`, or fixture/stub
close calls, and no overall wall-clock deadline is implemented. On direct
launch timeout, the helper sends SIGTERM and resolves immediately without
waiting to observe the child close. Its profile is removed in `finally`, but
the reported `temporaryProfileRemaining: false` is set before that removal
and is not checked afterward. The Playwright profile is also removed in
`finally` and has an explicit post-removal existence check. Do not present
these as stronger process or cleanup evidence than the code provides.

Before launch, establish whether an already available, task-owned supervisor
can impose a finite overall deadline on the runner without modifying it and
without weakening loopback-only network policy. If no such supervisor is
available, record that the runner has some bounded internal waits but no
established overall timeout and stop before launch. If the supervisor must
terminate a timed-out run, inspect the process and profile inventories and
clean only newly created, positively identified task-owned profile paths;
otherwise report process termination and residual cleanup as indeterminate.

From `browser_host/`, run the existing proof runner once with the selected
absolute Node executable, followed by its validator:

```sh
"$B02_NODE" scripts/run-live-electron-launch-proof.js --output-dir "$B02_OUT"
"$B02_NODE" scripts/validate-live-electron-launch-proof.js --proof-dir "$B02_OUT"
```

`B02_NODE` and `B02_OUT` are task-local variables set to the verified absolute
paths. The proof runner invokes the diagnostic internally; do not invoke the
diagnostic a second time. Capture stdout, stderr, and exit status for each
command in the task output directory. Do not alter the runner if the command
line or its output differs from this spec; stop and report the mismatch for
review.

The proof receipt must report these milestones independently, with the exact
source commit and machine OS/architecture:

1. **Toolchain/package preflight:** selected Node identity; manifest/lockfile
   hashes; installed package versions; Electron binary version and
   architecture; dependency graph result; and whether external-egress
   prevention was procedurally specified or independently enforced.
2. **Minimal Electron launch:** binary check and direct launch result from the
   diagnostic, including exit code or signal. This does not prove the host
   entrypoint.
3. **Production entrypoint:** whether the diagnostic resolved and used
   `browser_host/src/main.js`; report the entrypoint sentinel.
4. **Trusted shell readiness:** `whenReady`, trusted `BrowserWindow`, local
   `file://` URL, preload API, and readable state as separate booleans.
5. **Remote renderer/isolation:** whether remote fixture content loaded, and
   the recorded `node`, `electron`, bridge, and IPC denial results. Do not
   infer a separate renderer-creation event if the proof does not expose one;
   do not claim arbitrary-web navigation.
6. **Fixture negotiation/navigation:** identify the transport as deterministic
   loopback stub, whether compatibility was observed, whether any fixture
   request happened before compatibility, and whether fixture content loaded
   only afterward.
7. **Teardown:** Electron exit code/signal, cleanup result, temporary profile
   absence, and bounded pre/post-run process inventory. The current runner
   awaits fixture and stub closure but suppresses their close errors; report
   this as attempted cleanup, not independently verified successful closure.
   Distinguish the Playwright profile's post-removal check from the direct
   launch profile's unverified post-removal state. Report any overall timeout
   supervisor separately from the runner's internal timeouts.
8. **Separate development Guardian proof:** identify the existing
   `proof:guardian-negotiation` and `proof:guardian-attachment` entrypoints and
   their committed evidence/status as separate development-only paths. Do not
   describe deterministic loopback proof as Guardian-adapter proof, do not
   execute those additional proofs in B02, and do not infer production support.

Record failures and missing sentinels rather than flattening the run into a
single pass/fail. The runner's final `status` and `rootCauseClassification`
must be copied exactly. Completing the B02 reporting task with a blocked,
failed, or indeterminate receipt does not qualify the Browser Host and does
not by itself satisfy B03-A's B02 prerequisite. A successful deterministic
fixture run is evidence only for this bounded local entrypoint path on the
named target; an operator must review the receipt and explicitly reconcile
campaign dependency status. Read-only architecture research may continue
independently, while dependent implementation remains gated.

## Acceptance criteria

- Toolchain prerequisites were verified without modifying dependencies or
  making external network requests, or a specific blocked outcome was
  recorded. Only the task-owned loopback communications are permitted.
- The production `src/main.js` entrypoint diagnostic and its validator ran on
  the same identified Node and installed dependency graph, or the precise
  reason they could not run is recorded.
- Completing the receipt is not automatically equivalent to Browser Host
  qualification or satisfaction of B03-A's dependency; campaign status is
  reconciled separately against the recorded evidence.
- Every milestone above is reported independently, including negative and
  unavailable sentinels.
- Temporary fixture, stub, process, and profile cleanup is explicitly
  recorded; cleanup failure stops the task and must not trigger broad process
  termination.
- Development Guardian negotiation/attachment, production Guardian,
  arbitrary-web navigation, Browser Workspace integration, signing, packaging,
  and release claims remain explicitly separate.
- The sole repository change is the authorized proof receipt; ADR-054 and
  product source remain unchanged.
- No staged or unmerged changes existed before execution. Immediately before
  commit, the staged set contains only the proof receipt.

## Validation and Git

From the repository root:

```sh
test -f docs/architecture/proofs/browser-host/2026-12-08-b02-entrypoint-qualification.md
git diff --check -- docs/architecture/proofs/browser-host/2026-12-08-b02-entrypoint-qualification.md
git status --short
git diff --cached --name-status
git ls-files --unmerged
```

No source tests apply to this proof-only task. The existing diagnostic and its
proof validator are the runtime evidence surfaces. Report all command
statuses, including steps not reached after a blocked prerequisite.

Immediately before staging, verify the index is empty and has no unmerged
entries. If not, preserve it and stop at the commit boundary. Stage only:

```sh
git add docs/architecture/proofs/browser-host/2026-12-08-b02-entrypoint-qualification.md
git diff --cached --check
git diff --cached --stat
git diff --cached --name-status
git ls-files --unmerged
git diff --cached -- docs/architecture/proofs/browser-host/2026-12-08-b02-entrypoint-qualification.md
```

Commit only if the staged name-status contains exactly the authorized proof
receipt and no unmerged entries exist:

```sh
git commit -m "Record Browser Host entrypoint qualification evidence"
```

Do not push or modify the index to remove someone else's work.

## Closeout

Report the exact source commit, macOS version/architecture, Node binary path
and SHA-256, package/lock hashes, installed dependency versions, each runtime
milestone and command status, proof-runner status/classification, output
artifact hashes, cleanup and temporary-profile state, warnings/failures, proof
receipt commit hash, and documentation follow-through. State explicitly that
production Guardian authentication, real-web navigation, desktop integration,
Browser Workspace availability, and release qualification remain unproven.

Stop after B02. Do not execute B03-A, B03-B, B04, B05, B00-C, or any other
campaign slice automatically.
