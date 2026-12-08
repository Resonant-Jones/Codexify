# Qualify Node 20 and continue the frontend baseline

**Status:** Proposed for review; this Task Spec does not itself authorize execution.
**Campaign:** `2026-12-07::desktop_browser_workspace::001`, B00-B toolchain qualification and baseline continuation.
**Workflow lane:** proof (Runner `proof_runbook`); no B01 implementation.
**This change belongs in** `docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md`.

## Objective

Reuse the retained, frozen-lockfile frontend environment to determine whether a suitable macOS arm64 Node 20 can load the installed Rollup native module and run both focused baseline test files under the existing network-denied test profile. Inspect existing local Node 20 candidates first; if none is suitable or a suitable candidate fails the native load, the task permits one pinned official Node 20 archive to be downloaded and unpacked **only inside the task-owned directory**. A successful native-module load is an intermediate check, not a passing baseline. A successful macOS Node 20 baseline is not CI equivalence or B01 feature proof.

## Current evidence and boundaries

- [Existing proof receipt](../../architecture/proofs/2026-12-07-frontend-provisioned-baseline.md): the frozen install exited 0 with pnpm 9.12.1; Vitest 4.0.13 and Vite 7.3.1 matched; 3,911 symlinks resolved within the task directory. The baseline under `/Applications/ChatGPT.app/Contents/Resources/node` v24.22.3 failed **before collection** with `ERR_DLOPEN_FAILED`; macOS reported different Team IDs for the Node process and Rollup native module. The prior install and all earlier blocked attempts are evidence to preserve, not invitations to reinstall.
- The retained environment is `/private/tmp/codexify-b00bp.06reQDx1`; its source snapshot commit is `9f2e30c4e28c49dbe8bc051cca9279b569b8f0d1`, lock SHA-256 `a50991f6b918dac018d8efdac4dfeb32bf0b93e3a6a95969242291fc2221cf96`. It is temporary, may be removed by the OS and must be revalidated before use.
- Read-only package metadata in that snapshot reports Vite 7.3.1 `^20.19.0 || >=22.12.0`, jsdom 27.2.0 `^20.19.0 || ^22.12.0 || >=24.0.0`, Vitest 4.0.13 `^20.0.0 || ^22.0.0 || >=24.0.0`, and Rollup 4.52.0 `>=18.0.0`. The Node 20 candidate must be **20.19.0 or later and below 21.0.0**, macOS arm64. Recheck the installed package metadata at execution; do not force an incompatible version.
- CI's [frontend workflow](../../../.github/workflows/guardian-ci.yml) selects Node major 20 and pnpm 9. A bounded local search on 2026-12-08 found no Node 20 in the explicitly named locations below; this is not an exhaustive machine inventory and must be rechecked.
- Node.js lists [Node 20 as end-of-life](https://nodejs.org/en/about/previous-releases). The optional pinned archive is for this isolated, network-denied validation only, not adoption as a supported product runtime. Node.js's [20.20.2 release notice](https://nodejs.org/en/blog/release/v20.20.2) publishes the macOS arm64 archive and SHA-256 listed below. This website is a dated evidence source, not a claim that its signed checksum was independently PGP-verified.
- [Campaign](CAMPAIGN_DESIGN.md), [B00-B provisioning spec](TASK_B00_B_PROVISION.md), [current state](../../architecture/00-current-state.md), [ADR-054](../../architecture/adr/054-browser-host-topology-and-release-ownership.md), [Task Spec protocol](../../collaborators/task-spec-protocol.md) and applicable AGENTS instructions govern the task. ADR-054 and release posture do not change.

## Exact authorized files and prohibited changes

Files:
- `docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md` — **append** a dated Node 20 qualification and baseline continuation. Preserve all prior text, including failed attempts.

The existing `/private/tmp/codexify-b00bp.06reQDx1` may receive a fresh uniquely named task-owned subdirectory for the optional Node archive, binary, monitor/test logs and result metadata. Retain the 821 MiB provisioned environment and earlier logs. Do not alter, reinstall, relink, delete or replace its `node_modules`, pnpm store, lockfile, reconstructed inputs, baseline source, previous results or sandbox profiles. Test-created caches/output must remain under the task directory; if this cannot be guaranteed, stop.

Do not modify the original checkout's application source, existing dependency trees, lockfile, LFS store, Git configuration or unrelated worktrees. Do not install Git LFS, system Node, Homebrew packages or any other host software. Do not use an installer, sudo, package-manager install, dependency download/reinstall, lockfile update, `git clean`, re-signing, altered entitlements, disabled library validation, disabled Gatekeeper, changed security policy, or a replacement Rollup implementation. Do not launch Codexify, change architecture or release claims, or start B01. Never answer host-software consent prompts on the user's behalf.

Upon explicit execution authorization, the **only** permitted network download is `https://nodejs.org/dist/v20.20.2/node-v20.20.2-darwin-arm64.tar.gz`, and only after the bounded local candidate search shows that a suitable Node 20 is unavailable or has failed the minimal native-load check. Do not follow redirects, use a different host/version, or fetch dependency packages. Baseline tests and native-load checks must run with enforced network denial. Do not pass ambient credentials or user npm configuration to the candidate process.

## Preconditions and retained-environment verification

From repository root record exact commands/statuses for `git status --short --branch`, `git rev-parse HEAD`, `git diff --cached --name-status`, `git ls-files --unmerged`, `uname -m`, `df -h /private/tmp`, and the receipt's unstaged diff. Require an empty index, no unmerged entries, and a clean existing receipt; stop and preserve other work if not. Verify `2d0e73b4ff0b6517638e7ea27703b2304adf85e8` remains an ancestor and record current source head; compare the archived source scope against the snapshot commit. If source inputs, lockfile, workspace definition or tests have changed, stop and report drift rather than silently claim the old environment represents them.

Recheck task-directory canonical path, ownership and non-symlink root; require the original archive SHA-256 `9389ac5ebf1d89f93f3ff5de5fa39385a2e7285ca9a31068dfd9c621729a7049` and both snapshot/original lockfile hashes equal the value above. Revalidate all archived tracked blobs against the snapshot commit, allowing only the 11 previously verified LFS reconstructions, using the retained `lfs-inventory.json` and `lfs-reconstruction.json`; check each reconstructed hash/size and reject extra source files outside task-generated dependency/cache directories. Verify the selected installed importer metadata, Vitest 4.0.13, Vite 7.3.1, Rollup 4.52.0 and the complete dependency symlink graph remain confined to the retained task directory with no dangling links. Record counts and identities. If any required artifact, input, provenance, profile or dependency is missing or inconsistent, stop; do not reconstruct, reinstall or repair it as part of this task.

Verify the retained test profile's SHA-256 is `f1b6eaf3bb89bd87afb65110cf0389fc4dbfda752c5a9c84f16f9842b3aaafe2`. Re-run a positive local-listener control and sandboxed connection-denial check, plus a task-owned inside-write success and an outside-sentinel write denial with unchanged sentinel hash/identity. The sentinel must be a fresh task-created file under `/private/tmp`, removed only after its identity is checked. Use `sandbox-exec -D TASK_DIR=/private/tmp/codexify-b00bp.06reQDx1 -f /private/tmp/codexify-b00bp.06reQDx1/test.sb` and `env -i` for candidate checks and tests. If the network or write boundary cannot be demonstrated, stop. Do not alter the retained profiles or system security settings.

Maintain the existing **8 GiB task-directory limit** and **10 GiB minimum free-space floor**; require at least 15 GiB free before any optional download. Use a monitor that records `du -sk` statuses/stderr and free space, permits up to three consecutive measurement failures, and terminates the task-owned process if measurements remain unavailable, the task exceeds 8 GiB, or free space falls below 10 GiB. Record diagnostics and observed peaks; do not call sampled results a guaranteed quota. Leave other files and existing stores untouched.

## 1. Search for an existing Node 20

Inspect only executable candidates returned by `command -v node` and these conventional paths/patterns:

```text
/opt/homebrew/opt/node@20/bin/node
/usr/local/opt/node@20/bin/node
~/.nvm/versions/node/v20.*/bin/node
~/.fnm/node-versions/v20.*/installation/bin/node
~/.asdf/installs/nodejs/20.*/bin/node
/opt/homebrew/bin/node
/usr/local/bin/node
```

Record path, resolved path, file owner, SHA-256, `file` architecture, `codesign -dv --verbose=4` and `codesign --verify --strict --verbose=2` exit/result (a signature result is evidence, not permission to modify it). Run each bounded candidate's `--version` in the network-denied sandbox using a sanitized environment. Select a candidate only if its origin and path are attributable to the named local installation, it is executable arm64 Node 20.19.0–20.x, and its own version check passes. Do not read credentials or other user data. If several qualify, choose the highest compatible patch and record why. A missing or ad-hoc-signed candidate is not evidence that no other candidate exists outside the bounded search.

## 2. Qualify Rollup native loading

For a selected candidate, from the retained `snapshot/` root run under the tested network-denied profile and `env -i` with task-owned `TMPDIR` and cache directories:

```sh
"$B00N_NODE" -e 'const n=require("./node_modules/.pnpm/rollup@4.52.0/node_modules/rollup/dist/native.js"); if(typeof n.parse!=="function") process.exit(2); console.log("rollup native parse export loaded")'
```

`B00N_NODE` is the exact selected candidate path; pass it as an argument within the sandbox rather than putting any user path or credential in the environment. Record the exact sandbox command, candidate hash/version, exit status, stdout/stderr and native-module path/hash. Success requires exit 0 and the printed sentinel. A Team-ID error, crash, sandbox denial or other failure is not a missing-dependency diagnosis and must not trigger re-signing, security changes, dependency repair or a test claim.

If an attributable local Node 20 passes, proceed to baseline without downloading a runtime. If no suitable local candidate exists, or the selected suitable local candidate fails this native-load check, one isolated official fallback is allowed by the execution authorization below. Record the local search/failure first; do not try an open-ended sequence of runtimes.

## 3. Optional isolated Node 20 fallback

Only when the local-candidate condition above is met, download the official macOS arm64 tarball into a fresh task-owned subdirectory using the existing **write-confined provisioning profile** and sanitized environment:

```text
https://nodejs.org/dist/v20.20.2/node-v20.20.2-darwin-arm64.tar.gz
SHA-256 466e05f3477c20dfb723054dfebffe55bc74660ee77f612166fca121dacb65b6
```

This is the exact digest published in the [Node.js 20.20.2 release notice](https://nodejs.org/en/blog/release/v20.20.2). Record URL, TLS download result, archive size and `shasum -a 256`; require the pinned hash before reading/extracting any archive member. Do not follow redirects or fetch other assets. Comparing with the HTTPS-published checksum is provenance evidence, **not** independent PGP signature verification.

Extract **only** the regular archive member `node-v20.20.2-darwin-arm64/bin/node` into a newly created file under the fresh task subdirectory. Use Python `tarfile` to locate that exact member; reject missing, duplicate, symlink, hardlink, non-regular or unexpected-name matches. Copy its bytes to a fresh file with exclusive creation and set owner-executable file permission; do not extract other archive paths, execute install scripts, run `.pkg`, alter the binary or re-sign it. Record its SHA-256, `file` architecture, signing-display and strict-verification statuses, and `--version` under the network-denied profile. An unsigned/ad-hoc signature observation is not automatically Gatekeeper/notarization proof; if macOS refuses execution, record the failure and stop.

Set `B00N_NODE` to this exact isolated binary and repeat the native-load command in step 2. If it fails, stop; do not download another runtime, use a different package, or change any security control.

## 4. Focused baseline and B01 handoff

Only after the **same candidate binary** passes the native-load check, execute from `snapshot/frontend/src` using the existing no-network profile, `env -i`, task-owned temp/cache paths, `CI=true` and `VITEST_MAX_WORKERS=3`:

```sh
"$B00N_NODE" node_modules/vitest/vitest.mjs run --config vitest.config.ts components/persona/layout/__tests__/AppShell.test.tsx components/persona/layout/UnifiedDesktopCompositor.test.tsx
```

Retain the exact command, environment keys (no secret values), process exit, complete sanitized log, test-file names and positive counts, resource-monitor results and node/native-module hashes. Both files must be collected and pass; a zero exit without positive counts is insufficient. If native loading or tests fail, do not proceed to B01 or modify dependencies/tests to manufacture success.

For a passing baseline, the receipt must identify the retained snapshot, baseline commit, source/manifest/lock hashes, package versions, exact Node binary path/hash/version/provenance, test profile hash, graph verification, logs and command. Describe the existing [B01 handoff](TASK_B00_B_PROVISION.md#b01-validation-handoff): after separate authorization, revalidate the retained environment, transfer and hash **only** B01-authorized changes into a task-owned validation copy, and run both baseline and new B01 behavior tests with network denied. The initial baseline does not validate B01.

## Acceptance, validation and closeout

- Append to the existing receipt without deleting or rewriting historical findings. Record the bounded candidate search and every command/status, optional download/hash/provenance, sandbox and network checks, native-load result, baseline test counts or failure, disk monitoring, retained directory and limitations. If the Node archive is not downloaded, say so.
- **Ready for B01 validation** requires a verified retained graph and confinement, a compatible Node 20 and successful native-load check, and both baseline files passing with nonzero counts under enforced network denial. Any missing input, unsafe isolation, hash mismatch, failed load or failed baseline yields **blocked**. A local macOS run is not a Linux CI run, a Node 20 EOL waiver, B01 behavior proof, or release qualification.
- Preserve original source, dependencies, store, lockfile, LFS objects, previous logs, security controls, unrelated files and Git index. No `git-lfs` installation, dependency reinstall, B01 action, ADR change or release promotion. Retain task-owned results; temporary files may disappear on OS cleanup and no general cleanup is authorized.
- From the repository root run `git diff --check -- docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md`, `git status --short`, `git diff --cached --name-status` and `git ls-files --unmerged`. Also inspect the receipt diff and confirm it appends only. Stop if unrelated entries are staged or unmerged.
- Stage and commit only the receipt after validation:

```sh
git add docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md
git diff --cached --check
git diff --cached --stat
git diff --cached -- docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md
git diff --cached --name-status
git ls-files --unmerged
```

Immediately before commit the staged set must contain **only** `M docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md`, with no unmerged entries. If this cannot be established or concurrent index writes cannot be excluded, stop without resetting or unstaging other work. After exclusive coordination:

```sh
git commit -m "Qualify Node 20 frontend baseline"
```

Closeout: verdict, source head, candidate inventory/provenance, Node version/hash and download if any, native-module proof, both test counts/results or exact blocker, sandbox/network evidence, disk/retention, commands/statuses, ADR impact, documentation follow-through, commit hash, CI and Node EOL limitations, and Axis KB recommendation. Do not push, create issues or begin B01.

Board metadata:
- Lane: proof; local frontend toolchain qualification and baseline continuation.
- Priority: direct B01 validation prerequisite.
- Owner: frontend validation operator.
- Target status: Ready for proof review, with passing baseline or blocked verdict.
- Dependencies: separate execution authorization for bounded Node candidate inspection and, only if needed, the named isolated Node download; retained environment and macOS sandbox; resource headroom.
- Review: frontend proof review; no release promotion.
