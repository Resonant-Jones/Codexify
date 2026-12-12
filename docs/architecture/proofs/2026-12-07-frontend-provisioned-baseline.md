# Isolated frontend baseline provisioning receipt

## Verdict

**Blocked before provisioning.** The isolated snapshot contains a Git LFS
pointer at `frontend/src/tsconfig.json`, a TypeScript project configuration
relevant to the planned Vite/Vitest baseline. It is not readable JSON in the
snapshot. The authorized Task Spec requires stopping when a required input
remains an unreadable LFS pointer and permits replacing only the two specified
package manifests in the temporary snapshot. No dependency downloads,
installation, sandbox qualification or baseline tests were performed.

This is a task-level blocked result, not a finding that Git LFS installation is
necessary or that the original checkout is corrupt. B01 validation readiness
is **not established**. The exact behavior of the locked Vite version against
this pointer was not tested.

## Scope and preconditions

- Campaign `2026-12-07::desktop_browser_workspace::001`, B00-B controlled
  provisioning follow-up. User authorized the reviewed Task Spec as written.
- Observation: 2026-12-08, approximately 09:41–09:42 EST.
- Execution head, unchanged through inspection:
  `9f2e30c4e28c49dbe8bc051cca9279b569b8f0d1`.
- Node `v24.22.3` at `/Applications/ChatGPT.app/Contents/Resources/node`;
  Python `3.9.6`; `/usr/bin/sandbox-exec` present. Node 24 is not the Node 20
  used by frontend CI. The task did not establish CI equivalence.
- `git status --short --branch` showed `main` nine commits ahead of
  `origin/main` and unrelated pre-existing untracked files. At entry,
  `git diff --cached --name-status` and `git ls-files --unmerged` exited 0
  with empty output. The proof receipt was absent before work. No unrelated
  files were staged or modified.
- `/private/tmp` initially reported 144 GiB available, above the 15 GiB
  minimum; after stopping it still reported 144 GiB available. This is an
  observed filesystem figure, not a reclaimable-space estimate.

## Verified source and manifest inputs

| Command or check | Exit | Result |
| --- | --- | --- |
| `git rev-parse HEAD` | 0 | Head shown above. |
| `git merge-base --is-ancestor 8e2e6ea93684e6eb82368dc257fc7af743cc6f96 HEAD` | 0 | B00-B receipt commit is an ancestor. |
| `git diff 8e2e6ea93684e6eb82368dc257fc7af743cc6f96 HEAD -- frontend/src edge/cloudflare-worker/package.json frontend/package.json package.json pnpm-lock.yaml pnpm-workspace.yaml` | 0 | Empty; tracked inputs in this scope did not change since the B00-B receipt. |
| `git show HEAD:frontend/src/package.json` | 0 | LFS pointer SHA-256 `5966e823585fa38130d33f6475f69a91c856be6852f4064f4b3ca3c641bc01cc`, size 1,990. |
| `git show HEAD:edge/cloudflare-worker/package.json` | 0 | LFS pointer SHA-256 `54f45e680b876423467827b844c72b8e4d327f19896c72a71361daec2197eed7`, size 292. |
| `git rev-parse --git-common-dir` | 0 | `.git`. |
| `wc -c` and `shasum -a 256` on the two specified local LFS objects | 0 each | Both sizes and hashes matched their committed pointers. |
| Python `json.load` of both specified LFS objects | 0 | Names `guardian-monorepo` and `@codexify/cloudflare-edge`. |
| `shasum -a 256 pnpm-lock.yaml pnpm-workspace.yaml` | 0 | Lockfile `a50991f6b918dac018d8efdac4dfeb32bf0b93e3a6a95969242291fc2221cf96`; workspace `0e3102f00fc35a99decc9a2016fcc89da27ce089ec164f07b5f54e805e04f429`. |
| `git diff -- pnpm-lock.yaml pnpm-workspace.yaml frontend/src/package.json edge/cloudflare-worker/package.json` | 0 | Empty. |
| `test -f` for both Task Spec baseline test files | 0 | Both tracked test files exist. |

## Snapshot and stop condition

`mktemp -d /private/tmp/codexify-b00bp.XXXXXXXX` exited 0 and created the
task-owned, mode `drwx------`, directory
`/private/tmp/codexify-b00bp.06reQDx1`. `stat` reported owner `resonantjones`
and creation at 2026-12-08 09:41:04 EST. The directory is retained for review;
`du -sh` reported approximately 18 MiB. No sentinel was created.

The following exact archive command exited 0:

```sh
git archive --format=tar --output=/private/tmp/codexify-b00bp.06reQDx1/source.tar 9f2e30c4e28c49dbe8bc051cca9279b569b8f0d1 frontend/src edge/cloudflare-worker/package.json frontend/package.json package.json pnpm-lock.yaml pnpm-workspace.yaml
```

The archive SHA-256 was
`9389ac5ebf1d89f93f3ff5de5fa39385a2e7285ca9a31068dfd9c621729a7049`.
`tar -xf` into the task's `snapshot/` exited 0. The two authorized package
manifest objects were copied into that snapshot only; both `cp` commands
exited 0. Snapshot `shasum -a 256` and JSON checks exited 0 and confirmed the
two manifest hashes/sizes and both lock/workspace hashes above. A read-only
comparison of archived files against `git ls-tree` blob hashes and executable
bits checked 792 tracked blobs, separately checked the two hydrated manifests,
and reported zero issues. No original source or LFS object was changed.

The comparison command, which exited 0, was:

```sh
python3 - <<'PY'
import hashlib, os, stat, subprocess
from pathlib import Path
root=Path('/private/tmp/codexify-b00bp.06reQDx1/snapshot')
paths=['frontend/src','edge/cloudflare-worker/package.json','frontend/package.json','package.json','pnpm-lock.yaml','pnpm-workspace.yaml']
cmd=['git','ls-tree','-rz','9f2e30c4e28c49dbe8bc051cca9279b569b8f0d1','--']+paths
raw=subprocess.check_output(cmd)
skip={'frontend/src/package.json','edge/cloudflare-worker/package.json'}
issues=[]; checked=0
for item in raw.split(b'\0'):
    if not item: continue
    meta, name=item.split(b'\t',1)
    mode, kind, oid=meta.decode().split()
    name=os.fsdecode(name)
    if kind!='blob': issues.append(f'unsupported {name}'); continue
    if name in skip: continue
    p=root/name
    try:
        data=os.fsencode(os.readlink(p)) if mode=='120000' else p.read_bytes()
        observed=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
        if observed != oid: issues.append(f'content mismatch {name}')
        if mode in ('100644','100755'):
            executable=bool(p.stat().st_mode & stat.S_IXUSR)
            if executable != (mode=='100755'): issues.append(f'mode mismatch {name}')
        checked+=1
    except OSError as e: issues.append(f'{name}: {e}')
print('tracked blobs checked:',checked,'hydrated manifests separately verified:',len(skip),'issues:',len(issues))
for x in issues[:25]: print(x)
raise SystemExit(bool(issues))
PY
```

`rg -l --text '^version https://git-lfs.github.com/spec/v1$'
/private/tmp/codexify-b00bp.06reQDx1/snapshot/frontend/src` exited 0 and
identified additional LFS pointers, including `tsconfig.json`,
`tsconfig.app.json`, `tsconfig.node.json`, image assets and fixtures. Their
presence alone does not establish that every one is needed for these tests.

The root `frontend/src/tsconfig.json` is the project TypeScript configuration
in the directory containing the planned TypeScript Vite configuration and
tests. `cat` of the snapshot file exited 0 and showed this pointer:

```text
version https://git-lfs.github.com/spec/v1
oid sha256:895931f51f8cef3e4b36a822048c4b294bd92cf9c03616d45ac4500b9ee06e31
size 1107
```

`python3 -m json.tool /private/tmp/codexify-b00bp.06reQDx1/snapshot/frontend/src/tsconfig.json`
exited 1: `Expecting value: line 1 column 1 (char 0)`. Read-only inspection of
the existing, different-version Vite installation showed code for locating and
parsing the nearest `tsconfig.json`; that observation is not a live proof of
locked Vite 7.3.1. Given the unreadable project configuration and the explicit
Task Spec stop condition, the attempt stopped conservatively without assuming
that this input could be ignored. No additional LFS object was inspected,
copied or fetched after this boundary.

## Provisioning, isolation and test status

- Filesystem confinement profiles and negative probes: **not attempted**;
  the input stop occurred first. No confinement claim is made.
- pnpm 9.12.1 metadata or tarball: **not downloaded**; no pnpm tool or
  dependencies were installed. The planned registry scope was not exercised.
- Frozen-lockfile install, Vitest/Vite version checks and baseline tests:
  **not run**. There are no test counts, no network-denied test proof and no
  successful B01 validation environment or handoff.
- The committed lockfile's `codeload.github.com` dependency has no recorded
  integrity digest; it was not fetched and no archive hash is claimed.
- The original checkout, existing dependency trees, pnpm stores, lockfile,
  LFS store and Git configuration were not modified. No Git LFS installation,
  application launch, B01 implementation or release promotion occurred.

The retained task directory contains the archive, verified snapshot and empty
task-owned directories. It is temporary and may be removed by the operating
system; this receipt does not authorize any cleanup or reuse. No existing
ignored files or other worktrees were treated as disposable.

## Follow-through and validation

A narrowly scoped follow-up could authorize verifying and copying the local
LFS object for the required TypeScript configuration into an isolated snapshot,
then address any additional required pointer only as evidence warrants. This
does not assume the object is locally present and does not require installing
Git LFS by default. A change to the authorized scope and any missing inputs must
be resolved before continuing; this receipt does not authorize another task.

Receipt existence, required-content, staged-diff and index checks are
documentation validation only; no automated runtime tests apply to this
blocked closeout. ADR-054 and the release posture remain unchanged. Suggested
Axis KB addition: record the dated snapshot stop, the unhydrated
`tsconfig.json` pointer and the fact that the baseline was never started.


---

# 2026-12-08 scope amendment: continuation results

## Continuation verdict

**Blocked: isolated dependency installation did not finish.** Under the user's
explicit scope amendment, the previously blocked `tsconfig.json` and eight
other inputs were reconstructed in the retained snapshot from verified local
LFS objects. The sandbox passed the specified filesystem and no-network
negative probes. Pinned pnpm 9.12.1 was fetched, integrity-matched to its
registry metadata, and started a frozen, script-disabled installation in the
isolated snapshot. The operator's resource-monitor wrapper then terminated
that install with SIGTERM after `du -sk` returned nonzero. Its diagnostic
output was not retained, so the cause is **unknown**. The install did not
complete and was not retried. The full dependency graph, installed Vitest/Vite
versions and focused baseline tests remain **unproven**. B01 is still blocked.

This continuation preserves the prior blocked attempt above as historical
record. The additional user authorization applied only to reconstructing
locally available LFS-backed inputs in the isolated snapshot and continuing the
original provisioning gates; it did not authorize B01, source edits, Git LFS
installation, missing-object fetch, broader package permissions or changes to
architecture and release claims.

## Revalidation and complete archived LFS inventory

On 2026-12-08 the continuation began at repository head
`984a0137326680931e15f99997e39c4290be83f0`. The retained task directory
`/private/tmp/codexify-b00bp.06reQDx1` resolved to itself, had owner UID 501
matching the operator and mode `drwx------`; `snapshot/` was not a symlink.
The source archive SHA-256 remained
`9389ac5ebf1d89f93f3ff5de5fa39385a2e7285ca9a31068dfd9c621729a7049`.
`git diff 9f2e30c4e28c49dbe8bc051cca9279b569b8f0d1 HEAD --` for the archived
inputs was empty. A fresh comparison against that archived commit verified all
794 tracked blobs, the two previously reconstructed manifests, modes and
absence of unexpected snapshot entries. `pnpm-lock.yaml` and
`pnpm-workspace.yaml` retained hashes
`a50991f6b918dac018d8efdac4dfeb32bf0b93e3a6a95969242291fc2221cf96` and
`0e3102f00fc35a99decc9a2016fcc89da27ce089ec164f07b5f54e805e04f429`.
The source head and original checkout remain separate from the snapshot.

All 36 LFS pointers in the archived inputs were inventoried. The table gives
the pointer's committed SHA-256 and expected byte size; a corresponding local
object path existed for every row, but the 25 unresolved objects were not
individually hashed. For each of the nine newly reconstructed rows the archive
pointer and `git show` at the archived commit agreed; the local object and
snapshot destination matched both recorded SHA-256 and size, and the destination
was confirmed within the snapshot. The two prior rows were independently
verified in the original attempt and rechecked in the retained snapshot. The
remaining rows were not reconstructed; their necessity for a completed test run
was not established. A path's omission here would not imply it is disposable.
The complete machine-readable inventory and nine-object verification record are
retained as `lfs-inventory.json` and `lfs-reconstruction.json` inside the task
directory.

| Archived input | Bytes | Pointer SHA-256 | Continuation status |
| --- | ---: | --- | --- |
| `edge/cloudflare-worker/package.json` | 292 | `54f45e680b876423467827b844c72b8e4d327f19896c72a71361daec2197eed7` | Reconstructed in prior attempt; snapshot hash reverified |
| `frontend/package.json` | 1595 | `b817e49aab31bbe965fc63eb1d27ff73a8e44d5e8b835a2d319e246c2355ad8d` | Reconstructed this continuation; all checks passed |
| `frontend/src/.prettierrc.json` | 134 | `8752d13197e43d79bb3f53416f1c2084251c36bdc84653cb6352a0273739368f` | Unresolved; not shown necessary before stop |
| `frontend/src/assets/brands/anthropic/RB1.png` | 1231836 | `f1ef8e7eb14eabd051909b737b41c89d32951302ee02dcda477500be694d13ba` | Unresolved; not shown necessary before stop |
| `frontend/src/assets/brands/anthropic/RB2.png` | 1014566 | `f062ccbf6f368289b6db5a877816e7a645ba7286aefbd2bf2e0c98bd549cfde0` | Unresolved; not shown necessary before stop |
| `frontend/src/assets/brands/anthropic/Rusty-Butthole.png` | 422016 | `b29b84041da90ff6ac5e15bc270b507e5c779e7222b629caf64866f1bc844bb8` | Reconstructed this continuation; all checks passed |
| `frontend/src/assets/brands/codexify/codexify-appicon-big.png` | 912095 | `fa371e60af273009cd99737f7a46e715a5033534c4c4758654b98c2e2b9b7427` | Unresolved; not shown necessary before stop |
| `frontend/src/assets/brands/codexify/codexify-mark.png` | 5945 | `38557ab937e04c328c9c4e6cf14155038e87741937446eb32984027d39832703` | Reconstructed this continuation; all checks passed |
| `frontend/src/assets/brands/codexify/codexify-sidebar-mark.png` | 6912 | `f3fb94cf699320ae3c4ac2275e93ef274a1970346922328a5111b0f6da6ad95c` | Reconstructed this continuation; all checks passed |
| `frontend/src/assets/brands/google/google-official.png` | 3945 | `f358757134c1b1f9d4c0212b40b63f241e99ca0a283a26c8ae4d3a371321de17` | Unresolved; not shown necessary before stop |
| `frontend/src/assets/brands/openai/openai-official.png` | 3038 | `54e6255c2788f7abd840520c47e15965829eae0c4e9b4a04b36e0a932b1eee80` | Reconstructed this continuation; all checks passed |
| `frontend/src/cypress/fixtures/example.json` | 155 | `1800ff4b34f25a4a02d9e697a1724e84b2483faa85b7cf7812036916d6f6982b` | Unresolved; not shown necessary before stop |
| `frontend/src/cypress/screenshots/chat_infinite_scroll.cy.ts/Chat infinite scroll -- loads messages and supports infinite scroll -- before each hook (failed).png` | 75129 | `d20be5caf75797b8245fa79bf4abca887e9b997fbed51284631cd3d9c74a2a6c` | Unresolved; not shown necessary before stop |
| `frontend/src/dev/ui-tune/presets.json` | 690 | `495394945afcdc7096977ccd16983d77eab0e5a5f2f4ccf26ae8af5e6012920c` | Unresolved; not shown necessary before stop |
| `frontend/src/package.json` | 1990 | `5966e823585fa38130d33f6475f69a91c856be6852f4064f4b3ca3c641bc01cc` | Reconstructed in prior attempt; snapshot hash reverified |
| `frontend/src/public/icons/apple-touch-icon.png` | 14605 | `d747816dbe23dbdf702445d0b3260f83001fa6c1c837c12d9ab0a18273dfc343` | Unresolved; not shown necessary before stop |
| `frontend/src/public/icons/icon-128.png` | 9016 | `ba7557a0d86e6cf11eca0bc1ba7293f24a7b4b052b9712149d53d03d8381f15a` | Unresolved; not shown necessary before stop |
| `frontend/src/public/icons/icon-16.png` | 743 | `60aa614278ccee7d9c51f18dfeec80a147260007a3f5adfc1d8c8854587367dc` | Unresolved; not shown necessary before stop |
| `frontend/src/public/icons/icon-192.png` | 16116 | `6ab6b7091628f6ca9ec3ad19048b4a8b957292a5015e17b6298ab4e76bfc0a73` | Unresolved; not shown necessary before stop |
| `frontend/src/public/icons/icon-32.png` | 1640 | `256f3c01283d0d35ca3862f34901fb9e61ba25859a9a39113ed8be8138fe05ee` | Unresolved; not shown necessary before stop |
| `frontend/src/public/icons/icon-48.png` | 2744 | `15bd9b59cfc081c0a582703842962ada1d58f84d004464a6769eb056c668e330` | Unresolved; not shown necessary before stop |
| `frontend/src/public/icons/icon-512.png` | 205895 | `207b23c5cd1f216e89cc3e2b37d57b1fae5c5304935d62e9cee6e4bfb3dba79c` | Unresolved; not shown necessary before stop |
| `frontend/src/public/peekaboo-demo/abstract-signal-study.png` | 2154785 | `5a5ccebba9c97ec39b0e6e5986a22dc638f3f0c8629b8a162598d7f10fb8e725` | Unresolved; not shown necessary before stop |
| `frontend/src/public/peekaboo-demo/field-notes-map.png` | 3536825 | `02894e62ce44e88e7ad475690c7dd8fbac16a9e2605be18369485a6591ebe33f` | Unresolved; not shown necessary before stop |
| `frontend/src/public/peekaboo-demo/interface-moodboard.png` | 2668203 | `691cf5f9d3b36b82d8a59aa88f95a4a61845caa4199670effc8df16c7b5d4375` | Unresolved; not shown necessary before stop |
| `frontend/src/screenshots/01-dashboard.png` | 220929 | `568a7c807bfbd24671c0541a2d2d14e18fc05182351765dadfb6c7dc371d53ca` | Unresolved; not shown necessary before stop |
| `frontend/src/screenshots/02-appshell.png` | 220929 | `568a7c807bfbd24671c0541a2d2d14e18fc05182351765dadfb6c7dc371d53ca` | Unresolved; not shown necessary before stop |
| `frontend/src/screenshots/03-settings.png` | 148678 | `b013e42556cdbb543a9a03fe0721f02c08722db5776c41b0c85d47622561a6b9` | Unresolved; not shown necessary before stop |
| `frontend/src/screenshots/04-light-theme.png` | 220925 | `3e36435f4eb2c95c80a8fda9394a2b27a9bf3e548a08ac599a43767b665f2150` | Unresolved; not shown necessary before stop |
| `frontend/src/screenshots/05-dark-theme.png` | 204783 | `166aedde67bdc1925bcc847a1ad800623f2fd6420fe803ccc268359d72e71aa8` | Unresolved; not shown necessary before stop |
| `frontend/src/test-results/.last-run.json` | 46 | `fff6299efb51ba9ef550e500ecc967e972c83e86be387042c360caea7fdbae29` | Unresolved; not shown necessary before stop |
| `frontend/src/tests/playwright/fixtures/chatgpt_export_sample.json` | 738 | `bb5711024c985cb28975ef44dc8f558cf20c427b9ea264838c90bc3098d6c99b` | Unresolved; not shown necessary before stop |
| `frontend/src/tsconfig.app.json` | 657 | `44d030cf37bce9f167a7eaa048b401510da9194e8bab1a67d890b8a6270557b8` | Reconstructed this continuation; all checks passed |
| `frontend/src/tsconfig.json` | 1107 | `895931f51f8cef3e4b36a822048c4b294bd92cf9c03616d45ac4500b9ee06e31` | Reconstructed this continuation; all checks passed |
| `frontend/src/tsconfig.node.json` | 253 | `06cb72446009dc15cf2761229822f69f10e98a404926bc40d227bd3eee41df3a` | Reconstructed this continuation; all checks passed |
| `package.json` | 1205 | `5f0e107d207c43456c39b94fc62729c7cb4a1d3432d4a0f486b43d2bdd58d5a6` | Reconstructed this continuation; all checks passed |

The five configuration/manifest inputs were selected for workspace and
TypeScript/Vite configuration. The four image inputs were selected because
frontend source imports them. A preliminary verification script exited 1 while
attempting strict JSON parsing of a TypeScript configuration; no files were
copied in that attempt. Inspection showed the configuration contains
TypeScript-supported comments, so the verification was corrected to apply
strict JSON parsing to package manifests only; the successful copy still
required matching committed pointer, SHA-256, size and destination containment.
This explains the command failure without treating matching JSON-with-comments
bytes as a corrupt object.

## Sandbox and toolchain evidence

The task-owned `provision.sb` and `test.sb` profiles were created without
modifying host security settings. Both profiles allowed a write inside the
task directory (exit 0) and denied an append to the task-created external
sentinel (exit 1, `Operation not permitted`). The sentinel's inode, UID, zero
size and empty-file SHA-256 were unchanged; it was then removed. A local
listener accepted a control connection outside the sandbox, while the test
profile's connection attempt returned errno 1 and the expected child exit 42.
Thus the tested local network connection was denied; this is not a claim of
complete independent egress auditing for the install phase.

Using the task-owned provisioning profile and a sanitized environment, HTTPS
reads of pnpm 9.12.1 metadata and tarball from `registry.npmjs.org` both exited
0. The downloaded tarball matched the registry metadata's SHA-512 integrity:
`sha512-5aflKkGDoC1ZMQV/eg2/+dXpzjFh4z+miuOSElt5KCqKikcKUd/IoO2GIhRC6y+1cBmwmQ7ST6tRm/DhvFzPxA==`.
Archive members were checked for absolute/traversal paths, links and special
files before extraction. The snapshot-local pnpm reported **9.12.1** under
Node **24.22.3**. This registry metadata verification establishes agreement
with metadata from the same source, not an independent signature. CI's Node 20
remains a separate evidence obligation.

A preliminary filter query launched from the repository working directory
reported no matching projects despite exit 0. Repeating the same project
selection from the Task Spec's required snapshot-root working directory listed
both `snapshot/` and `snapshot/frontend/src`; no install flags were changed.

## Frozen installation and monitoring failure

The task-owned `pnpm-install-result.json` records the full sanitized command
and `pnpm-install.log` records output. The substantive pnpm arguments were:

```sh
node tool/package/bin/pnpm.cjs --dir snapshot --store-dir store --filter './frontend/src' --filter . install --frozen-lockfile --ignore-scripts
```

The actual invocation used absolute paths, `sandbox-exec`, `env -i`,
`npm_config_registry=https://registry.npmjs.org/`, and task-owned temp,
configuration, cache and store directories. pnpm reported two of three
workspace projects, the lockfile up to date, and at its last progress line
214 downloads and 213 added. Its log reported fetching the exact lockfile
GitHub codeload URL and warned that the git-hosted package's build scripts were
ignored. The lockfile contains no independent integrity digest for that
archive; the exact fetched archive bytes were not separately available for
hashing. Package-manager output and registry configuration do not prove
exhaustive destination enforcement during installation.

The resource watchdog ran `/usr/bin/du -sk` against the task directory and
terminated the task-owned process when that measurement returned nonzero.
The watchdog discarded `du`'s stderr and did not record its numeric exit code;
therefore its cause cannot be established. The wrapper's `pnpm-install-result.json`
records `stop_reason: cannot measure task directory` and process exit **-15**
(SIGTERM). Its last successful observed task size was 44,654,592 bytes, not a
reliable peak. A subsequent independent `du -sh` exited 0 and reported
approximately 303 MiB, with `df -h /private/tmp` showing 143 GiB available.
A process-list check found zero matching task-owned pnpm processes. These later
measurements do not explain the earlier `du` failure. The operator introduced
this conservative stop; pnpm's own completion or failure was not observed.

The original Task Spec requires stopping after an unsuccessful install. No
retry, dependency repair, alternative flags, unfrozen installation or B01
work was attempted. Snapshot and checkout lockfile hashes still matched the
committed value after termination. The partial environment and logs are
retained under `/private/tmp/codexify-b00bp.06reQDx1`; no cleanup of existing
stores or other files was performed.

## Baseline, handoff and closeout limits

The install is incomplete, so lock-matched graph attribution and transitive
symlink containment were not qualified; installed Vitest 4.0.13 and Vite 7.3.1
were not verified. Neither focused baseline file was run. Test count: **not
run**, not zero passed. There is no passing baseline or B01 validation handoff,
and the partial snapshot must not be described as ready. The tested sandbox
profiles and partial artifacts remain available for review, subject to the
normal temporary-directory lifetime.

A separately authorized continuation can address the monitor failure and
rebuild or resume the isolated environment within a reviewed scope; this
receipt does not authorize retrying. A robust monitor should capture `du`'s
status and stderr and distinguish a transient concurrent-file observation
from a confirmed capacity limit, while still respecting the approved 8 GiB
and free-space limits. This is a recommendation, not proof of the failure's
cause. ADR-054 and release posture remain unchanged. No push, application
launch, Git LFS installation, original dependency modification or B01
execution occurred. Suggested Axis KB addition: the reconstructed-object
inventory, passed scoped negative sandbox probes, and operator-induced
monitoring stop with unknown underlying `du` diagnostic.

---

# 2026-12-08 authorized install retry and baseline result

## Verdict

**Frozen installation passed; baseline blocked before test collection.** The
user authorized one retry of the isolated install with corrected resource
monitoring and the two baseline tests if installation succeeded, while
excluding B01. The install exited 0 and the selected lockfile importer
resolutions and requested Vitest/Vite versions matched. The baseline exited 1
before either test file was collected: macOS rejected the Rollup native module
for use in the chosen Node process because their signing Team IDs differed.
No baseline test counts are available, and B01 validation readiness is not
established.

The earlier blocked attempts above remain historical evidence. This retry
started from repository head `e3aec56254d6334f689f4544dd328869fa5d85be` and
the retained snapshot archived from
`9f2e30c4e28c49dbe8bc051cca9279b569b8f0d1`. It did not modify the original
checkout's application source or dependency trees.

## Retry preflight and monitoring

The task directory `/private/tmp/codexify-b00bp.06reQDx1` still had the
original owner UID 501 and mode `drwx------`. The archive and snapshot lockfile
hashes matched the previous receipt. A fresh comparison verified all 794
archived tracked files, including the 11 reconstructed LFS inputs, with zero
hash or mode mismatches. The locally held pnpm tarball still matched its
recorded registry metadata SHA-512; 901 extracted pnpm files were compared with
the tarball and had zero mismatches. Node remained `v24.22.3`; the original
provision and no-network test sandbox profiles were unchanged.

The retry used the same snapshot-local pnpm 9.12.1 command, filters, isolated
store, `--frozen-lockfile`, `--ignore-scripts`, `sandbox-exec` provisioning
profile and sanitized environment recorded in the prior continuation. The
corrected watchdog captured each `/usr/bin/du -sk` exit status, stdout and
stderr, checked free space independently, and allowed up to three consecutive
measurement failures while enforcing the 8 GiB task-size and 10 GiB free-space
limits. `pnpm-install-retry-result.json` records install exit **0**, no stop
reason, two measurement errors (maximum two consecutive), a peak sampled size
of 861,052,928 bytes, and 153,375,625,216 free bytes after the run. The two
recorded `du` diagnostics each reported `No such file or directory` for a
store file during the active install; a later measurement succeeded. This
explains these two recorded transient observations, not the unrecorded error
from the earlier attempt. `pnpm-install-retry.log` reported the lockfile up to
date, two workspace projects selected and completion in 9.3 seconds.

The install reused data within the task-owned partial store. Package-manager
output and explicit registry configuration do not prove exhaustive network
egress enforcement. The lockfile's exact GitHub codeload tarball lacks a
recorded integrity digest, as disclosed above; no independent archive
integrity claim is made. Registry metadata and the pnpm tarball came from the
same source and do not establish an independent signature.

## Graph and baseline checks

The checkout and snapshot lockfile SHA-256 both remained
`a50991f6b918dac018d8efdac4dfeb32bf0b93e3a6a95969242291fc2221cf96`.
The installed pnpm lock metadata is a filtered lockfile and differs bytewise
from the full workspace lockfile; direct comparisons of the root and
`frontend/src` importer sections both matched. The isolated package metadata
reported **Vitest 4.0.13** and **Vite 7.3.1**. A read-only traversal inspected
3,911 snapshot symlinks with zero dangling or task-directory-escaping links;
Vitest's entry point, Vite's package metadata and the test config all resolved
inside the task directory. These checks and pnpm's frozen install establish the
stated local provenance/containment evidence, subject to the tarball and
network limitations above.

The baseline ran with the previously tested no-network sandbox profile,
`env -i`, task-owned temp/cache paths, `CI=true`, and
`VITEST_MAX_WORKERS=3`, from `snapshot/frontend/src`:

```sh
/Applications/ChatGPT.app/Contents/Resources/node node_modules/vitest/vitest.mjs run --config vitest.config.ts components/persona/layout/__tests__/AppShell.test.tsx components/persona/layout/UnifiedDesktopCompositor.test.tsx
```

`vitest-baseline-result.json` records test process exit **1**, with no resource
monitor stop. `vitest-baseline.log` shows Rollup's wrapper reporting a missing
optional module, but its nested cause is more specific: `ERR_DLOPEN_FAILED`
for the existing `rollup.darwin-arm64.node`, with macOS reporting that the
mapping process and mapped non-platform file have different Team IDs. Neither
file was collected and no test count was reported. The wrapper's suggestion to
remove files and reinstall was not followed. No signing, Gatekeeper, security
settings or host software were changed. The error is evidence of this specific
Node/native-module load failure, not proof of a wider application defect or of
the behavior of another Node distribution.

## Retention and closeout

The environment, profiles and logs remain under
`/private/tmp/codexify-b00bp.06reQDx1`; final measured size was approximately
821 MiB with approximately 143 GiB free on that filesystem. Relevant retained
logs include `pnpm-install-retry.log`, `pnpm-retry-monitor.jsonl`,
`pnpm-install-retry-result.json`, `vitest-baseline.log`,
`vitest-monitor.jsonl` and `vitest-baseline-result.json`. The temporary location
may be removed by the OS; this receipt does not authorize disposal or further
execution. No original dependencies, lockfiles, LFS store or source were
changed; no Git LFS installation, application launch, B01 implementation,
ADR-054 amendment, release promotion or push occurred.

The smallest follow-up is a separately reviewed toolchain/host qualification
that can load the lockfile's native Rollup module without weakening system
security, then re-run the baseline under the approved isolation and resource
limits. Do not infer a passing test from the successful package install. A
local Node 24 result, even if later successful, would not by itself prove
Node 20 CI equivalence. Suggested Axis KB addition: the retry's successful
frozen install and graph checks, followed by the distinct native-module
Team-ID load failure before test collection.

---

# 2026-12-08 authorized Node 20 qualification and baseline continuation

## Verdict

**B00-B frontend baseline passed; ready for separately authorized B01
validation.** The retained dependency environment was reused without
reinstallation or changes to its lockfile, store, reconstructed source inputs,
or dependency tree. A bounded search found no suitable local Node 20. The
authorized single Node.js 20.20.2 macOS arm64 archive was downloaded into the
task-owned directory and matched its published SHA-256. That binary passed
strict code-signature verification, ran as Node v20.20.2, loaded Rollup's
native module under the network-denied profile, and ran both focused baseline
files: **2 files passed, 77 tests passed**. This establishes the local B00-B
baseline criterion only; it is not Linux CI equivalence, B01 behavior proof,
release qualification, or a recommendation to adopt end-of-life Node 20 as a
product runtime. No B01 work was started.

## Authorization, source, and retained-environment revalidation

Execution was explicitly authorized for `TASK_B00_B_NODE20.md`, including its
conditional isolated Node download. The repository HEAD at execution was
`4c2a34245248ffc4c3c610fe2069934fe239bd5c`; prior proof commit
`2d0e73b4ff0b6517638e7ea27703b2304adf85e8` remained an ancestor. `git diff`
from archived source commit `9f2e30c4e28c49dbe8bc051cca9279b569b8f0d1` to
HEAD for `pnpm-lock.yaml`, `pnpm-workspace.yaml`, and `frontend/src` was clean.
The root lock SHA-256 remained
`a50991f6b918dac018d8efdac4dfeb32bf0b93e3a6a95969242291fc2221cf96`; the
workspace definition SHA-256 remained
`0e3102f00fc35a99decc9a2016fcc89da27ce089ec164f07b5f54e805e04f429`.

The retained task root `/private/tmp/codexify-b00bp.06reQDx1` resolved to
itself, was owned by UID 501, and had mode `0700`. `source.tar` matched recorded
SHA-256
`9389ac5ebf1d89f93f3ff5de5fa39385a2e7285ca9a31068dfd9c621729a7049`.
All 794 archived tracked files matched the committed Git blobs and the
retained snapshot; the only content differences were the previously recorded
11 LFS payloads (9 reconstructed during the earlier continuation and 2
already hydrated). The 36-pointer inventory therefore remains: 11 verified
payloads and 25 pointers not hydrated for this frontend task. All 3,911
dependency symlinks resolved, with zero dangling or task-root-escaping links.
The installed snapshot metadata still reported Vitest **4.0.13**, Vite
**7.3.1**, and Rollup **4.52.0**. The no-network profile SHA-256 remained
`f1b6eaf3bb89bd87afb65110cf0389fc4dbfda752c5a9c84f16f9842b3aaafe2`.

Two initial read-only audit script attempts used incorrect assumptions about
archive path prefixes and the distinction between Git LFS pointer blobs and
payload hashes; each stopped at its assertion before any write or runtime
execution. The corrected comparison directly checked every archived file
against its committed blob and every snapshot file against either that blob
or its authorized LFS payload; it found zero mismatches. These checker errors
did not indicate source drift.

## Candidate search and conditional archive

The bounded local search covered `command -v node`,
`/opt/homebrew/opt/node@20/bin/node`,
`/usr/local/opt/node@20/bin/node`, the specified nvm, fnm and asdf Node 20
patterns, `/opt/homebrew/bin/node`, and `/usr/local/bin/node`. No local Node 20
candidate was present. The PATH candidate was the symlink
`/Applications/ChatGPT.app/Contents/Resources/node`, SHA-256
`fc9fe6415d4708934b41ae64626d7f466faf189508ebdac788d2da8f4b1a6927`, arm64,
v24.22.3. Its displayed Developer ID signature and strict verification both
exited 0; the signature Team ID was `2DC432GLL2`. It did not qualify for this
Node 20 check and was not altered.

The sole authorized URL,
`https://nodejs.org/dist/v20.20.2/node-v20.20.2-darwin-arm64.tar.gz`, was
requested with curl under the write-confined provisioning profile, with
redirect following disabled and a sanitized environment. Curl exited 0 with
no stderr. The archive size was **41,511,345 bytes** and SHA-256 was
`466e05f3477c20dfb723054dfebffe55bc74660ee77f612166fca121dacb65b6`, matching
the digest published in the Node.js 20.20.2 release notice. This comparison
does not independently verify a PGP signature. Only the single regular member
`node-v20.20.2-darwin-arm64/bin/node` was present under that exact name and
was copied with exclusive file creation to
`/private/tmp/codexify-b00bp.06reQDx1/node20-qualification-20261208/node`.
No installer or other archive member was run or extracted.

The binary was a Mach-O arm64 executable, SHA-256
`38de4fc456c0c439bac48c727d378f749abb4e31f4116703bb1ee9a746fccbb6`. Its
signature displayed `Developer ID Application: Node.js Foundation`
(Team ID `HX7739G8FX`); `codesign --verify --strict --verbose=2` exited 0 and
reported valid on disk and satisfying its designated requirement. In the
network-denied sandbox, `--version` exited 0 and printed `v20.20.2`.

## Sandbox qualification and native-module proof

The retained test profile was unchanged. Its write probe created a file under
the task root (exit 0). A fresh outside sentinel write attempt exited 1 with
`Operation not permitted`; the sentinel inode, size (22 bytes), and SHA-256
`506098f69320becc8902800b54d63a2ab2c1300e2ec0521117fb3bdc663574c1` were
unchanged before removal. A positive control connected to a local listener;
the sandboxed connection to a second local listener exited 0 after
`PermissionError` errno 1, and that listener accepted no connection. This
demonstrates the tested profile's local network denial and write boundary for
these probes, not a general operating-system security guarantee.

From `/private/tmp/codexify-b00bp.06reQDx1/snapshot`, using the exact Node
binary above, `env -i`, task-owned `TMPDIR`/cache paths and `test.sb`, the
authorized native-load command was:

```sh
"/private/tmp/codexify-b00bp.06reQDx1/node20-qualification-20261208/node" -e 'const n=require("./node_modules/.pnpm/rollup@4.52.0/node_modules/rollup/dist/native.js"); if(typeof n.parse!=="function") process.exit(2); console.log("rollup native parse export loaded")'
```

The full invocation used `sandbox-exec -D
TASK_DIR=/private/tmp/codexify-b00bp.06reQDx1 -f
/private/tmp/codexify-b00bp.06reQDx1/test.sb /usr/bin/env -i` with only
task-owned temp/cache variables before the binary. It exited 0 and printed
`rollup native parse export loaded`; stderr was empty. This is native-module
load evidence only, distinct from the baseline result below.

## Focused baseline result

From
`/private/tmp/codexify-b00bp.06reQDx1/snapshot/frontend/src`, the exact test
command used the same Node binary, the same network-denied profile and
sanitized environment, with `CI=true` and `VITEST_MAX_WORKERS=3`:

```sh
"/private/tmp/codexify-b00bp.06reQDx1/node20-qualification-20261208/node" node_modules/vitest/vitest.mjs run --config vitest.config.ts components/persona/layout/__tests__/AppShell.test.tsx components/persona/layout/UnifiedDesktopCompositor.test.tsx
```

The full command was wrapped in `sandbox-exec` with `TASK_DIR` and the retained
`test.sb`. It exited **0**. Vitest reported **2 test files passed and 77 tests
passed**. The complete sanitized output is retained at
`node20-qualification-20261208/logs/frontend-baseline-node20.log`, SHA-256
`76be806af8e7b1f9507cf0770023506153d32249e576b45137fac31cc8668fab`. The run
showed expected application/test warnings about relative `/api/onboarding`
URL parsing and React updates not wrapped in `act`; they did not fail tests.
The tests ran with network access denied by the tested profile.

## Resource monitoring, retention, and next boundary

Before the archive download, free space was above the required 15 GiB. The
corrected monitor retained `du` status/stdout/stderr and filesystem free-space
measurements. For the download, the peak sampled task-root size was
879,382,528 bytes; native loading sampled 992,428,032 bytes; and the test run
sampled a peak of 999,317,504 bytes. The lowest sampled free-space value was
151,804,289,024 bytes. There were no monitor measurement failures, limit
breaches, or forced stops. The final `du -sk` result was 969,376 KiB, about
947 MiB, with about 141 GiB available on `/private/tmp`. These are sampled
measurements, not a guaranteed quota. The task root, original provisioned
environment, archive, binary, sandbox probes and logs remain in place; no
cleanup is authorized.

The proof receipt was the only intended repository change. Before recording
this continuation, the index was empty, there were no unmerged entries, and
the receipt had no pre-existing diff. Existing unrelated untracked paths were
left untouched. After the receipt is committed, a separate execution
authorization is still required for B01. The existing B01 handoff applies:
revalidate this retained environment, validate only B01-authorized changes in
a task-owned copy, and run both baseline and B01 behavior tests with network
denied. This baseline does not prove B01 behavior. ADR-054, architecture, and
release posture are unchanged. Node 20 is end-of-life and was used only for
this isolated CI-major-alignment check; CI runs on a different operating
system, so CI equivalence remains unproven. No Git LFS installation,
dependency reinstall, security-policy change, application launch, push, or
B01 work occurred.

Suggested Axis KB addition: the Node 20.20.2 native Rollup load and 77-test
local baseline pass, with the archive checksum provenance, Node 20 EOL and
macOS-versus-Linux limitations retained alongside the evidence.
