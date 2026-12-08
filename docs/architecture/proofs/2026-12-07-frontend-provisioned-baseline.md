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
