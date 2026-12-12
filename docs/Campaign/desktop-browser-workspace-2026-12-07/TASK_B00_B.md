# Establish frontend validation readiness for B01

**Status:** Proposed Task Spec for review; execution is not authorized by this document.
**Campaign:** `2026-12-07::desktop_browser_workspace::001`; slice B00-B `frontend_validation_readiness`.
**Workflow lane:** discovery (Campaign Runner `discovery`; bounded proof, not B01 implementation).
**This change belongs in** `docs/architecture/proofs/2026-12-07-frontend-validation-readiness.md`.

## Objective and terminal outcomes

Determine whether a reproducible, isolated, offline frontend validation environment exists for the later B01 desktop-only preview correction. Prefer the existing matching local LFS object and an already-provisioned, lock-matched dependency tree. If those prerequisites and a confined test run cannot be proved, deliver a **blocked** receipt with the exact failed check and a narrowly described, separately authorized provisioning option. A completed investigation is not a claim that B01 validation is ready.

**Ready for B01 validation** requires all of: an identified source commit; its actual manifest bytes verified against the committed LFS pointer; a complete, attributable dependency tree consistent with that commit's lockfile; an isolated test copy whose resolved dependencies do not escape into the original checkout; and successful focused baseline tests with nonzero test counts. The later B01 task must reapply its own change to an equivalent isolated snapshot and rerun those tests plus its new behavior tests. A baseline result does not prove B01 behavior.

## Current evidence and governing boundaries

At planning head `a3781665c09a97a9de1090425d185d474ef02d24`, `git show HEAD:frontend/src/package.json` and the working file were Git LFS pointers naming SHA-256 `5966e823585fa38130d33f6475f69a91c856be6852f4064f4b3ca3c641bc01cc`, size 1,990 bytes. The same-sized object exists in `.git/lfs/objects/59/66/` and its SHA-256 matched on 2026-12-07. This proves the observed local bytes match that pointer, not that dependencies are complete, a test environment is ready, or a different checkout has the object.

The currently linked `frontend/src/node_modules` resolved Vitest **4.1.5** and Vite **7.3.2**, while the `frontend/src` importer in `pnpm-lock.yaml` specified **4.0.13** and **7.3.1** respectively. Its Vitest/Vite links included absolute paths into this checkout; the checked-in pnpm shim also contained absolute paths. These are dated, read-only observations: recheck rather than reuse them as current facts. `git-lfs` was absent from the observed PATH and the pnpm frontend command previously failed to parse the pointer. Do not assume installing Git LFS is necessary, or that copying a manifest alone fixes the mismatched dependencies.

[Campaign](CAMPAIGN_DESIGN.md) B00-B is a prerequisite for B01, not authorization for B01. The [Task Spec protocol](../../collaborators/task-spec-protocol.md), [agent operations](../../architecture/agent-protocol-operations.md), [current state](../../architecture/00-current-state.md), [ADR-054](../../architecture/adr/054-browser-host-topology-and-release-ownership.md), and relevant AGENTS instructions govern this proof. ADR-054 and release posture remain unchanged. Read the [B00-A receipt](../../architecture/proofs/2026-12-07-desktop-app-artifact-inventory.md) only for the campaign boundary; desktop artifact qualification is independent of this task.

## Authorized files and limits for an eventual execution

Files:
- `docs/architecture/proofs/2026-12-07-frontend-validation-readiness.md` — one new evidence receipt. If already present, stop; do not overwrite it.

Read repository source, `pnpm-lock.yaml`, the exact pointer/object and existing dependency metadata. A fresh task-owned directory under `/private/tmp` may contain an archived copy of tracked inputs, the verified manifest copied into that **temporary** snapshot, copied pre-existing dependencies and test output. Do not modify the original checkout's source, manifest, lockfile, Git configuration, LFS store, dependencies, caches, symlinks or untracked files. No installation, package-manager install, fetch, download, Git LFS hydration, worktree creation, application launch, browser host changes, B01 implementation, security-setting change or network access is authorized. Never use `pnpm`, `npx`, `corepack`, install hooks or other shims that might install or download as part of this task. No user/account credentials or unrelated data may be inspected.

Before execution record `git status --short --branch`, `git rev-parse HEAD`, `git diff --cached --name-status`, and `git ls-files --unmerged`. The index must be empty and have no unmerged entries; otherwise stop and preserve it. Record the current versions of Node and candidate tools. Capture command exit codes and sanitized outputs. If any inspection needs new permissions, network, download, repair or elevated access, stop at that boundary; do not bypass it. Do not assume ignored files or existing worktrees are disposable. Do not write a receipt over an existing file.

## Execution procedure

1. **Re-establish exact inputs.** From the repository root run:

   ```sh
   git show HEAD:frontend/src/package.json
   git check-attr -a -- frontend/src/package.json
   git rev-parse --git-common-dir
   shasum -a 256 pnpm-lock.yaml
   node --version
   command -v git-lfs
   ```

   An unavailable `git-lfs` is an observation, not a repair instruction. Parse the pointer's `oid sha256` and `size` and locate the exact object in the current common Git directory's LFS store without changing it. For the observed pointer the candidate is `.git/lfs/objects/59/66/5966e823585fa38130d33f6475f69a91c856be6852f4064f4b3ca3c641bc01cc`; only use this literal path if the current pointer and common directory still match. Record `wc -c` and `shasum -a 256` and verify both against the pointer; read-only JSON parsing must succeed. If missing, mismatched or unreadable, stop the test path and report blocked. Never substitute a different manifest or edit the original pointer.

2. **Audit local dependencies without executing them.** Record the committed frontend importer from `pnpm-lock.yaml`, the resolved candidate Vitest and Vite package versions, the candidate lock metadata, and each dependency root's real path and symlink posture. For the observed checkout these read-only checks are:

   ```sh
   sed -n '55,205p' pnpm-lock.yaml
   node -p 'JSON.stringify({vitest:require("./frontend/src/node_modules/vitest/package.json").version,vite:require("./frontend/src/node_modules/vite/package.json").version})'
   ls -ld frontend/src/node_modules/vitest frontend/src/node_modules/vite frontend/src/node_modules/react
   cmp -s pnpm-lock.yaml frontend/src/node_modules/.pnpm/lock.yaml
   ```

   Record missing files, mismatches, dangling and absolute links, and exit statuses. Exact Vitest and Vite versions must match their committed lockfile resolutions; matching those two alone is insufficient. Require provenance for the **entire copied dependency graph**, including compatible lockfile metadata, package integrity or an independently verifiable frozen-lock provisioning receipt, plus all transitive links resolved inside the task-owned copy. A byte-identical candidate lockfile is useful evidence of the lockfile input but does not alone verify dependency contents. If lock metadata differs, the graph cannot be attributed, required dependencies are absent, copying would exceed available space, or isolation cannot be demonstrated, report blocked. Do not relink, repair or reuse the existing checkout's packages by reference.

3. **Only if an attributable matching local dependency set is available**, prepare a confined snapshot. First measure the proposed dependency copy and available space; do not proceed if the copy will not fit with reasonable headroom. Create one fresh `/private/tmp` directory with `mktemp -d /private/tmp/codexify-b00b.XXXXXXXX`, record its exact path and identity, and export only tracked source/config inputs from the recorded commit with `git archive` into that directory. Do not use `git worktree add` or copy untracked user files. An executable outline, with `B00B_TMP` set to that fresh directory, is:

   ```sh
   git archive --format=tar --output="$B00B_TMP/source.tar" HEAD frontend/src frontend/package.json package.json pnpm-lock.yaml pnpm-workspace.yaml
   mkdir "$B00B_TMP/snapshot"
   tar -xf "$B00B_TMP/source.tar" -C "$B00B_TMP/snapshot"
   cp <verified-local-lfs-object> "$B00B_TMP/snapshot/frontend/src/package.json"
   shasum -a 256 "$B00B_TMP/snapshot/frontend/src/package.json"
   ```

   Replace the placeholder only with the exact locally verified object. Verify the copy still has the pointer's size/hash and is valid JSON. Copy the already-existing, attributable dependency tree into the snapshot without following links into the original checkout. Inspect every copied symlink's fully resolved target and all required executable/script paths: all must exist and resolve within `"$B00B_TMP/snapshot"`; any absolute or escaping/dangling link blocks the run. Do not run a shim containing hard-coded original-checkout paths. Verify source snapshot identity against the recorded commit and the chosen dependency tree against the lock/provenance evidence. Keep test output and any cache writes inside the task-owned temporary directory; if confinement cannot be established with the available execution environment, stop rather than running tests against shared files. This is a proposed offline path, not a promise that today's available dependencies meet it.

4. **Only after all step 3 checks pass**, invoke the verified snapshot-local Vitest entry point directly through Node, from the snapshot's `frontend/src`, with the snapshot-local config and temp-contained caches/output. Do not use the observed pnpm shim. The target command is:

   ```sh
   node node_modules/vitest/vitest.mjs run --config vitest.config.ts components/persona/layout/__tests__/AppShell.test.tsx components/persona/layout/UnifiedDesktopCompositor.test.tsx
   ```

   Record the exact executable, working directory, Node/Vitest/Vite versions, exit code, test-file and test counts, failures, and evidence that writes and dependencies were confined. A zero exit without positive test counts is not proof. These are **current-baseline** tests: the existing AppShell test expects the browser preview, so this run cannot prove B01's later WebUI exclusion. Any missing dependency, network request, version mismatch, failure or uncertain confinement stops the run and makes readiness blocked; do not install or broaden scope to fix it.

5. Record the task-owned temp directory, any copied materials, and cleanup outcome. Remove only artifacts created by this task after verifying their exact path and ownership; never remove or modify the source dependency trees, existing worktrees or ignored user data. If safe cleanup cannot be established, leave the temporary material in place and report its exact location. Recheck source head and repository status. Write the receipt with observations, commands/statuses, candidate provenance, exact blockers, validation, limits and a recommendation. A blocked result must state the smallest separately authorized next step, such as obtaining a lock-matched isolated dependency set, without performing it.

## Acceptance criteria

- The sole repository change is the new evidence receipt. It identifies the observed source commit, manifest pointer and object hash/size, and whether the exact object was available and valid.
- It compares candidate Vitest/Vite versions with the lockfile and records dependency provenance, graph completeness and isolation evidence, or states precisely why they remain unproven.
- It labels the outcome either **ready for B01 validation** only when all criteria and focused baseline tests above pass, or **blocked** with the failed/missing prerequisite and a concrete separately authorized follow-up. Neither outcome claims that B01 has been implemented or validated.
- It records all command statuses, task-owned temporary outputs and cleanup status. No source, original dependency/cache tree, LFS store or unrelated user data is changed; no installation, network access or B01 work occurs.
- Before staging the index is empty and has no unmerged entries; immediately before committing, it contains exactly the added receipt and no unmerged entries. If not, stop and preserve the index.
- No release, browser-host, artifact-signing, runtime-support or ADR claim changes.

## Validation and closeout

From the repository root, after producing the receipt:

```sh
test -f docs/architecture/proofs/2026-12-07-frontend-validation-readiness.md
rg -n 'pointer|sha256|lock|Vitest|Vite|isolat|blocked|B01|cleanup' docs/architecture/proofs/2026-12-07-frontend-validation-readiness.md
git diff --check -- docs/architecture/proofs/2026-12-07-frontend-validation-readiness.md
git status --short
git diff --cached --name-status
git ls-files --unmerged
```

`git diff --check` does not inspect an untracked receipt; the staged check below is required. Baseline tests are conditional proof inputs, not a prerequisite to writing a truthful blocked receipt. Docs checks are not frontend runtime proof. Inspect the receipt for the exact evidence, statuses, and no secrets before staging.

If the index is still empty and has no unmerged entries, stage only the receipt and inspect the staged diff:

```sh
git add docs/architecture/proofs/2026-12-07-frontend-validation-readiness.md
git diff --cached --check
git diff --cached --stat
git diff --cached -- docs/architecture/proofs/2026-12-07-frontend-validation-readiness.md
git diff --cached --name-status
git ls-files --unmerged
```

Immediately before committing, require exactly `A docs/architecture/proofs/2026-12-07-frontend-validation-readiness.md` in the staged set and no unmerged entries. If another entry appears, a check fails, or concurrent index writes cannot be excluded, stop without unstaging or resetting anyone else's work. After establishing exclusive coordination and the exact staged contents:

```sh
git commit -m "Record frontend validation readiness evidence"
```

Closeout must report the observed source head, readiness/blocked verdict, manifest and dependency provenance, focused test results or why they were not run, commands and exit statuses, temporary cleanup, files changed, ADR impact, documentation follow-through, commit hash, limitations, and an Axis KB recommendation. Do not push, create issues or automatically start B01.

Board metadata:
- Lane: discovery; proof-only frontend environment investigation.
- Priority: B01 prerequisite; independent of B00-C and B02.
- Owner: frontend validation operator.
- Target status after completion: Ready for proof review, with readiness or blocked verdict.
- Dependencies/blockers: explicit execution authorization; sufficient local read access; a verified offline, lock-matched dependency copy for any passing baseline test.
- Review expectation: frontend proof review; no release approval implied.
