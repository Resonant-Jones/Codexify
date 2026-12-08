# Provision an isolated frontend baseline

**Status:** Proposed for review. Preparing this Task Spec does not authorize its execution.
**Campaign:** `2026-12-07::desktop_browser_workspace::001`, controlled-provisioning follow-up to B00-B.
**Workflow lane:** proof (Runner `proof_runbook`); environment provisioning and baseline validation, not B01 implementation.
**This change belongs in** `docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md`.

## Objective and evidence

Create a fresh, task-owned, lock-matched frontend environment and run the existing focused baseline tests. Preserve the original checkout and all existing dependency trees. Record enough information to reproduce the environment and decide whether B01 can be validated in it. A failed or blocked attempt must produce a truthful receipt; it does not unlock B01.

The [B00-B receipt](../../architecture/proofs/2026-12-07-frontend-validation-readiness.md) observed a valid local LFS manifest object but Vitest 4.1.5 / Vite 7.3.2 in the active dependency tree versus 4.0.13 / 7.3.1 in the committed frontend lockfile. It did not prove the full graph or run tests. Do not repair or reuse that tree by reference.

At preparation head `8e2e6ea93684e6eb82368dc257fc7af743cc6f96`, the frontend CI uses Node 20 and pnpm 9 ([workflow](../../../.github/workflows/guardian-ci.yml)); the workspace WebUI Dockerfile pins pnpm 9.12.1 and uses `--frozen-lockfile --ignore-scripts` ([Dockerfile](../../../frontend/Dockerfile.webui.workspace)). A different production Dockerfile pins pnpm 10.18.2. The observed desktop Node is 24.22.3 and the bundled pnpm package is 11.25.0; neither observation proves CI equivalence. This task uses the observed Node 24.22.3 and an isolated pnpm **9.12.1**, and labels any result a local macOS proof, not CI or supported-release proof. If the specified Node executable or version is not available at execution, stop rather than install host software.

The workspace contains two relevant LFS-pointer manifests. At preparation both local objects existed with their pointer hashes:

| Tracked file | Object SHA-256 | Size |
| --- | --- | ---: |
| `frontend/src/package.json` | `5966e823585fa38130d33f6475f69a91c856be6852f4064f4b3ca3c641bc01cc` | 1,990 |
| `edge/cloudflare-worker/package.json` | `54f45e680b876423467827b844c72b8e4d327f19896c72a71361daec2197eed7` | 292 |

The edge manifest is needed to read the existing workspace definition; installing or testing the edge project is outside scope. Reverify the pointer, object and lockfile at execution. Do not fetch missing LFS objects or change the checkout's pointer.

The observed SHA-256 values are `a50991f6b918dac018d8efdac4dfeb32bf0b93e3a6a95969242291fc2221cf96` for `pnpm-lock.yaml` and `0e3102f00fc35a99decc9a2016fcc89da27ce089ec164f07b5f54e805e04f429` for `pnpm-workspace.yaml`. Compare these with the exact execution commit and the snapshot, rather than assuming the preparation checkout is current.

The lockfile also names `https://codeload.github.com/dmarcos/three-bmfont-text/tar.gz/eed4878795be9b3e38cf6aec6b903f56acd1f695` as an `aframe` dependency and does **not** record an integrity digest for that tarball. Its immutable-looking commit URL is a lockfile reference, not independent verification of downloaded archive contents. The task must record that source and, if the actual archive bytes used by the install are available, their SHA-256; otherwise it must say the archive hash was not observed. Explicitly retain this integrity limitation and do not claim that every dependency was verified against an SRI digest. An unavailable or changed URL is a stop condition; do not substitute a different dependency or amend the lockfile.

Governing sources: the accepted [campaign](CAMPAIGN_DESIGN.md), [B00-B Task Spec](TASK_B00_B.md), [Task Spec protocol](../../collaborators/task-spec-protocol.md), [agent operations](../../architecture/agent-protocol-operations.md), [current-state release truth](../../architecture/00-current-state.md), and [ADR-054](../../architecture/adr/054-browser-host-topology-and-release-ownership.md). ADR-054 and release claims remain unchanged.

## Explicit scope if separately authorized

The sole repository file to create and stage is `docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md`. Stop if it already exists. The operator may create **one** fresh `/private/tmp/codexify-b00bp.XXXXXXXX` directory, plus one task-created outside-sandbox sentinel solely for the confinement check described below. The task directory may contain a tracked-source snapshot, locally verified LFS object copies, a downloaded pinned pnpm tool, a fresh pnpm store, installed snapshot-local dependencies, caches, test logs and a sandbox profile. No source, manifest, lockfile, `.git`, LFS store, existing `node_modules`, existing pnpm store, Git configuration, application data or unrelated worktree may be altered. Do not run the self-healing script, `scripts/setup`, Git LFS hydration, `pnpm` fallback shim, `corepack`, `npx`, global installs, `sudo`, or lifecycle scripts; do not launch the application or execute B01.

**Network scope upon execution authorization:** HTTPS reads of the public npm registry `https://registry.npmjs.org/` for pnpm 9.12.1 metadata/tarball and lockfile-resolved packages, and the one exact `codeload.github.com` tarball URL identified above if required by the selected frozen graph. No private registry, tokens, credentials, environment secrets or other external service is authorized. Configure the registry explicitly, inspect the frozen lockfile's external resolutions, capture sanitized package-manager output, and stop on an observed request for another endpoint. Do not claim exhaustive network enforcement unless it was actually demonstrated. The only installs are pnpm's extracted tool and workspace dependencies inside the task-owned directory. Any separate host software install, host consent prompt, extra repository/network endpoint, change of Node or pnpm version, lifecycle/build script, repair of the lockfile or original checkout, or destructive cleanup is a stop condition requiring a new decision. An executed task is not authorization to continue to B01.

## Preconditions and isolation

1. Record `git status --short --branch`, `git rev-parse HEAD`, `git diff --cached --name-status`, `git ls-files --unmerged`, `node --version`, `command -v node`, `command -v sandbox-exec`, `python3 --version`, `df -h /private/tmp`, `git show HEAD:frontend/src/package.json`, `git show HEAD:edge/cloudflare-worker/package.json`, and `shasum -a 256 pnpm-lock.yaml pnpm-workspace.yaml`. Record command statuses. Set `B00BP_NODE` to the exact verified result of `command -v node` and retain it for the same shell session. Require the index to have no staged or unmerged entries and the receipt to be absent. Stop and preserve the index if either condition fails. Preserve all untracked and ignored data. Confirm the source commit still contains the approved B00-B result; record the exact execution head. If the pointer hashes, sizes, lockfile, workspace definition, required tests or toolchain differ from this task's evidence, stop and return the drift for review rather than silently retargeting.
2. Check both locally available LFS objects with `wc -c`, `shasum -a 256`, and JSON parsing against the committed pointers. For the observed common directory `.git`, paths are `.git/lfs/objects/59/66/5966e823585fa38130d33f6475f69a91c856be6852f4064f4b3ca3c641bc01cc` and `.git/lfs/objects/54/f4/54f45e680b876423467827b844c72b8e4d327f19896c72a71361daec2197eed7`. Derive paths from `git rev-parse --git-common-dir` and the actual pointer; require exact size and SHA-256. A missing or invalid object is a blocked result; do not fetch or modify it.
3. Record free space before work. Require at least 15 GiB available on the `/private/tmp` filesystem. Limit the task's retained data, including downloaded packages and snapshot, to 8 GiB; monitor the task directory during provisioning and stop the process if it exceeds that budget or free space drops below 10 GiB. These are operating limits, not a prediction of actual usage or guaranteed filesystem quota. Do not move or clean existing files to make space.
4. Create a fresh task directory via `mktemp -d /private/tmp/codexify-b00bp.XXXXXXXX`; record its exact canonical path, owner and creation time. Put all generated files there. Use `git archive` of the recorded execution head to export `frontend/src`, `edge/cloudflare-worker/package.json`, `frontend/package.json`, `package.json`, `pnpm-lock.yaml`, and `pnpm-workspace.yaml` into its `snapshot/` directory. Do not export or copy any existing `node_modules`, untracked files or ignored data. Replace **only the two temporary snapshot pointer files** with their individually verified local LFS object bytes, then recheck snapshot hashes, sizes and JSON syntax. Verify archived tracked inputs and lock hash against that exact commit; record all hashes. If a required LFS asset or other input remains an unreadable pointer, stop and report it rather than hydrating the original checkout or fetching additional data.
5. Enforce filesystem confinement for the install and tests using the existing `/usr/bin/sandbox-exec`. Create a task-owned sandbox profile that allows ordinary reads required by the toolchain, denies file writes except inside the canonical task directory and `/dev/null`, and denies writes to the checkout, user's dependency stores and other locations. Do not set or repurpose `HOME` or `CODEX_HOME`; invoke child tools with `env -i`, a minimal system `PATH`, task-owned `TMPDIR` and task-owned npm/pnpm cache, config and store locations. Do not pass ambient credentials or user npm configuration. The network profile may allow the explicitly scoped registry access during tool/package download only; run the later test phase with network denied.

   The profile templates below are a starting point; create both in the task directory, set `B00BP_DIR` to its canonical path, and pass that path as the `TASK_DIR` parameter to `sandbox-exec`:

   ```scheme
   ; provision.sb
   (version 1)
   (allow default)
   (deny file-write*)
   (allow file-write* (subpath (param "TASK_DIR")))
   (allow file-write* (literal "/dev/null"))
   ```

   ```scheme
   ; test.sb: same filesystem rules, with all network operations denied
   (version 1)
   (allow default)
   (deny file-write*)
   (allow file-write* (subpath (param "TASK_DIR")))
   (allow file-write* (literal "/dev/null"))
   (deny network*)
   ```

   Invoke commands with `sandbox-exec -D TASK_DIR="$B00BP_DIR" -f "$B00BP_DIR/provision.sb" env -i ...` or the corresponding `test.sb`; supply the minimal `PATH` and task-owned temp/config/cache variables explicitly. The provision profile does **not** itself enforce the network allowlist; apply the registry and lockfile checks above and document whether any independent egress enforcement or audit was available. Before provisioning, test the profile using a uniquely created task-owned sentinel **outside** the task directory under `/private/tmp`: verify an attempted append inside the sandbox fails, the sentinel hash is unchanged, and a task-directory write succeeds. For the test profile, also verify an attempted connection to a task-owned local listener is denied. Record results; remove only the exact sentinel after checking identity and close the listener. If `sandbox-exec` is unavailable, profile compilation fails, a negative write unexpectedly succeeds, network restrictions cannot be enforced for the test phase, or other isolation cannot be demonstrated, stop. Do not relax the profile, write into the checkout or assume a temporary path alone provides isolation. Preserve any failed sentinel evidence if safe cleanup cannot be shown.

## Isolated provisioning and baseline

All commands below run only after the preceding gates succeed, inside the confinement profile with a sanitized environment. Record exact commands, statuses and sanitized outputs. Use the task-owned directory variable `B00BP_DIR`; do not reuse `$HOME` or other system variables as task-specific variables.

1. **Obtain pinned pnpm locally.** Fetch `https://registry.npmjs.org/pnpm/9.12.1` and the exact `https://registry.npmjs.org/pnpm/-/pnpm-9.12.1.tgz` into the task directory over HTTPS. After the `provision.sb` write controls and registry scope are verified, the download commands are:

   ```sh
   sandbox-exec -D TASK_DIR="$B00BP_DIR" -f "$B00BP_DIR/provision.sb" env -i PATH=/usr/bin:/bin TMPDIR="$B00BP_DIR/tmp" /usr/bin/curl --fail --silent --show-error --proto '=https' --max-time 120 --max-filesize 33554432 --output "$B00BP_DIR/pnpm-9.12.1.json" https://registry.npmjs.org/pnpm/9.12.1
   sandbox-exec -D TASK_DIR="$B00BP_DIR" -f "$B00BP_DIR/provision.sb" env -i PATH=/usr/bin:/bin TMPDIR="$B00BP_DIR/tmp" /usr/bin/curl --fail --silent --show-error --proto '=https' --max-time 120 --max-filesize 33554432 --output "$B00BP_DIR/pnpm-9.12.1.tgz" https://registry.npmjs.org/pnpm/-/pnpm-9.12.1.tgz
   ```

   Do not follow redirects or retry through an unauthorized endpoint. Require metadata name/version and tarball URL to match those values, and verify the downloaded tarball's SHA-512 against the registry metadata `dist.integrity` before extracting. Record metadata URL, tarball URL, integrity and verification result. Extract into the task directory only after rejecting absolute paths, `..`, symlinks, hardlinks and special-file entries in the archive. Use Python's standard `tarfile` only after explicit member validation; do not execute archive scripts. Confirm the extracted `package/bin/pnpm.cjs` reports version 9.12.1 via the observed Node executable. Registry metadata and tarball share the same source; this verifies correspondence, not an independent signature. For example, the integrity and archive check after download can run inside `provision.sb` with `B00BP_DIR` passed as an argument:

   ```sh
   python3 - "$B00BP_DIR" <<'PY'
   import base64, hashlib, hmac, json, pathlib, sys, tarfile
   root = pathlib.Path(sys.argv[1]).resolve(strict=True)
   metadata = json.loads((root / 'pnpm-9.12.1.json').read_text())
   archive = root / 'pnpm-9.12.1.tgz'
   expected_url = 'https://registry.npmjs.org/pnpm/-/pnpm-9.12.1.tgz'
   assert metadata['name'] == 'pnpm' and metadata['version'] == '9.12.1'
   assert metadata['dist']['tarball'] == expected_url
   integrity = metadata['dist']['integrity']
   assert integrity.startswith('sha512-')
   observed = 'sha512-' + base64.b64encode(hashlib.sha512(archive.read_bytes()).digest()).decode()
   assert hmac.compare_digest(integrity, observed)
   destination = root / 'tool'
   destination.mkdir()
   with tarfile.open(archive, 'r:gz') as tf:
       for member in tf.getmembers():
           name = pathlib.PurePosixPath(member.name)
           if name.is_absolute() or '..' in name.parts or not (member.isfile() or member.isdir()):
               raise ValueError(f'unsafe archive member: {member.name}')
       tf.extractall(destination)
   print('verified pnpm 9.12.1 archive:', observed)
   PY
   ```
2. **Install only into the snapshot.** From the snapshot root invoke the extracted pnpm through Node, with explicit isolated store/config/cache paths and with lifecycle scripts disabled. The scoped command shape is:

   ```sh
   "$B00BP_NODE" "$B00BP_DIR/tool/package/bin/pnpm.cjs" --dir "$B00BP_DIR/snapshot" --store-dir "$B00BP_DIR/store" --filter './frontend/src' --filter . install --frozen-lockfile --ignore-scripts
   ```

   Supply task-owned `TMPDIR`, cache, npm user/global config and XDG locations in the sanitized child environment. Configure the registry as `https://registry.npmjs.org/`; capture sanitized install output and document any independent network audit, without claiming that the filesystem sandbox enforces egress. Verify the pnpm 9 CLI recognizes the options and that filtering selects the root and `frontend/src` importers; do not modify the frozen workspace definition or lockfile. If the command needs a flag change, lifecycle script, private registry, dependency not represented by the lockfile, or any write outside the confined directory, stop and report the exact failure. Record before/after lockfile hash and confirm no modification. A failed install is a blocked result; do not retry with unfrozen mode or bypass integrity checks.
3. **Verify the provisioned graph and containment.** Record the source head, both LFS object hashes, lock hash, tool versions, platform and pnpm install receipt. Verify snapshot-local Vitest resolves to **4.0.13** and Vite to **7.3.1**, and that the selected importer resolutions in pnpm's installed lock metadata agree with the frozen input. Inspect the complete snapshot `node_modules` symlink graph using `os.walk(..., followlinks=False)` and `os.path.realpath`: links must be non-dangling and their fully resolved targets must be inside the task directory; the executable and config must not resolve into the original checkout or an existing store. Record provenance, package integrity results and all failures. If the exact GitHub tarball is fetched, record the lockfile URL and explicitly state that the lock has no corresponding digest. Record an archive hash only if the actual bytes fetched for the install are available for hashing; a separate fetch is not proof of those bytes, and a newly computed hash is not an independently verified value. If graph attribution or confinement cannot be verified, stop before tests. A matching version pair alone does not establish graph integrity.
4. **Run existing baseline tests with network denied.** Invoke the snapshot-local Vitest entry point directly, under a no-network sandbox profile, from `snapshot/frontend/src`:

   ```sh
   "$B00BP_NODE" node_modules/vitest/vitest.mjs run --config vitest.config.ts components/persona/layout/__tests__/AppShell.test.tsx components/persona/layout/UnifiedDesktopCompositor.test.tsx
   ```

   Capture test names/counts, exit status, failures, Node/Vitest/Vite versions and logs inside the task directory. Both specified test files must be collected and pass with nonzero tests; zero tests, missing input, failure or unverified confinement is blocked. The current baseline may still expect the browser preview; it does not validate the future B01 behavior. Do not change tests or source to make them pass.
5. Record source head and Git status again. Keep the successful isolated environment under the recorded task directory for a later separately authorized B01 handoff; it is temporary and may be removed by the operating system. Record the directory path, ownership, size, contents, hashes, test logs and no-network proof. If blocked, retain the task-owned directory and logs for review; do not delete it or any existing data. The sentinel may be removed only after its identity and confinement result have been recorded. Future disposal requires a separately scoped decision. Write the single proof receipt with all outcomes and remaining limitations.

### B01 validation handoff

The receipt must identify the retained snapshot's baseline commit, manifest and lockfile hashes, Node and pnpm paths/versions, sandbox profiles, dependency-store location and the exact successful baseline command. It must describe this later sequence; describing it does not authorize or execute B01:

1. After B01 is separately authorized, verify that the retained task directory and dependency graph still exist, are confined, and match the recorded hashes and toolchain. Recheck the B01 starting commit and the manifest/lockfile against the baseline. If any relevant input or the toolchain changed, or `/private/tmp` was cleared, reprovision or revalidate under a separately scoped task rather than claiming continuity.
2. Prepare a task-owned validation copy of the retained snapshot with enough measured free space. Preserve its self-contained dependency links, then verify their resolved targets again. Transfer only the B01-authorized tracked diff and any new B01 test files into that copy; enumerate and hash each transferred file and compare it with the actual B01 working-tree content. Do not copy unrelated untracked or ignored files or mutate the retained baseline.
3. Under the recorded no-network test profile, run the two baseline files **and** the new B01 tests covering wide WebUI, mobile, and desktop without a verified host. Record source/diff and test-file hashes, exact commands, positive counts and results. A prior baseline pass does not substitute for these post-change checks. Dispose of the later B01 validation copy only within the scope authorized for that later task.

## Acceptance criteria and stopping conditions

- The new receipt is the only repository change. It records exact source identity, pointer/object and lockfile hashes, toolchain and registry provenance, confinement checks, scoped commands/statuses, disk usage and retained path.
- **Ready for B01 validation** requires a successful frozen install with scripts disabled, an attributable lock-matched and confined dependency graph, and both specified baseline files passing with positive counts under a no-network test profile. State the Node 24 versus CI Node 20 limitation, disclose any fetched GitHub tarball's absent lockfile integrity digest, and do not claim CI equivalence or independent integrity proof for that tarball. A local baseline is not B01 implementation or feature proof.
- Any precondition, download/integrity, install, graph, filesystem isolation, no-network, test or storage failure yields a **blocked** receipt with exact evidence. If the receipt itself cannot be written or the Git index is occupied, stop and report the boundary without touching unrelated work. Do not weaken the gates to manufacture readiness.
- The original source, user and checkout dependencies, stores, caches, lockfile, Git config and LFS objects are preserved. No global or host software installation, unattended host-consent response, application launch, source edit, B01 execution, ADR or release-claim change occurs.

## Validation and Git closeout

From the repository root, after writing the receipt:

```sh
test -f docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md
rg -n 'lock|pnpm|Vitest|Vite|isolation|network|baseline|blocked|B01|retained' docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md
git diff --check -- docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md
git status --short
git diff --cached --name-status
git ls-files --unmerged
```

Record all results; `git diff --check` does not inspect an untracked file. If the index is empty and no entries are unmerged, stage only the receipt:

```sh
git add docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md
git diff --cached --check
git diff --cached --stat
git diff --cached -- docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md
git diff --cached --name-status
git ls-files --unmerged
```

Immediately before commit require exactly `A docs/architecture/proofs/2026-12-07-frontend-provisioned-baseline.md` and no unmerged entries; if any other entry appears or concurrent index writes cannot be excluded, stop and preserve the index. After exclusive coordination:

```sh
git commit -m "Record isolated frontend baseline evidence"
```

Closeout must report ready/blocked, source head and exact environment, commands/statuses, downloads and integrity, baseline test counts or blocker, confinement and retained artifacts, index safety, ADR impact, documentation follow-through, commit hash, limitations and any Axis KB recommendation. Do not push or start B01.

Board metadata:
- Lane: proof; scoped controlled provisioning and baseline validation.
- Priority: B00-B follow-up, prerequisite to B01 validation.
- Owner: frontend validation operator.
- Target status: Ready for proof review with ready or blocked verdict.
- Dependencies: explicit execution authorization covering the isolated registry downloads and snapshot-local package installation; existing Node 24.22.3 and macOS sandbox facility; valid local LFS objects; 15 GiB initial free space.
- Review expectation: frontend proof and environment review; no release approval.
