# B00-B frontend validation readiness

## Verdict

**Blocked.** The locally resolved frontend dependency set does not match the
committed lockfile, and its complete provenance, integrity and isolation have
not been established. No focused baseline tests were run. B00-B's investigation
reached its specified blocked outcome; B01 validation readiness is not proven.

The exact committed frontend manifest object is available locally and its
size, SHA-256 and JSON syntax match the pointer. This removes the need to
assume that Git LFS installation is the only way to obtain those bytes; it
does not make the currently linked dependency graph reproducible or safe to use.

## Scope and preconditions

- Campaign: `2026-12-07::desktop_browser_workspace::001`, B00-B.
- Observed 2026-12-07, approximately 17:18 EST; source head before and after
  inspection: `b1b73bcb521a8da61d97e4daf25e4a20c3163458`.
- User authorized B00-B as written and explicitly excluded installation,
  repair, provisioning and B01 execution.
- At entry, `git status --short --branch` exited 0: `main` was six commits
  ahead of `origin/main`, with unrelated pre-existing untracked files.
  `git diff --cached --name-status` and `git ls-files --unmerged` both exited
  0 with empty output. The receipt did not already exist: `test ! -e
  docs/architecture/proofs/2026-12-07-frontend-validation-readiness.md`
  exited 0. Unrelated files were not staged or changed.
- `git rev-parse HEAD` exited 0 before and after inspection with the same head.
  `git diff -- frontend/src/package.json pnpm-lock.yaml` exited 0 with empty
  output. These checks do not assert the state of ignored dependency content.

## Manifest pointer and local object

| Command | Exit | Result |
| --- | --- | --- |
| `git show HEAD:frontend/src/package.json` | 0 | Git LFS pointer: SHA-256 `5966e823585fa38130d33f6475f69a91c856be6852f4064f4b3ca3c641bc01cc`; size 1,990 bytes. |
| `git check-attr -a -- frontend/src/package.json` | 0 | `filter`, `diff` and `merge` are `lfs`; `text` is unset. |
| `git rev-parse --git-common-dir` | 0 | `.git`. |
| `wc -c .git/lfs/objects/59/66/5966e823585fa38130d33f6475f69a91c856be6852f4064f4b3ca3c641bc01cc` | 0 | 1,990 bytes. |
| `shasum -a 256 .git/lfs/objects/59/66/5966e823585fa38130d33f6475f69a91c856be6852f4064f4b3ca3c641bc01cc` | 0 | `5966e823585fa38130d33f6475f69a91c856be6852f4064f4b3ca3c641bc01cc`; matches the pointer. |
| Python `json.load` on that object, read-only | 0 | Valid JSON; package name `guardian-monorepo`. |
| `command -v git-lfs` | 1 | Not found on this execution PATH. |
| `command -v node` | 0 | `/Applications/ChatGPT.app/Contents/Resources/node`. |
| `node --version` | 0 | `v24.22.3`. |

The exact JSON check was:

```sh
python3 -c 'import json; p=".git/lfs/objects/59/66/5966e823585fa38130d33f6475f69a91c856be6852f4064f4b3ca3c641bc01cc"; data=json.load(open(p)); print("JSON valid; package:", data.get("name"))'
```

## Lockfile and dependency evidence

`sed -n '55,205p' pnpm-lock.yaml` exited 0 and showed the `frontend/src`
importer resolves Vitest **4.0.13** and Vite **7.3.1**. The read-only command
below exited 0 and reported `{"vitest":"4.1.5","vite":"7.3.2"}` for the
currently resolved candidate:

```sh
node -p 'JSON.stringify({vitest:require("./frontend/src/node_modules/vitest/package.json").version,vite:require("./frontend/src/node_modules/vite/package.json").version})'
```

| Command | Exit | Result |
| --- | --- | --- |
| `shasum -a 256 pnpm-lock.yaml` | 0 | `a50991f6b918dac018d8efdac4dfeb32bf0b93e3a6a95969242291fc2221cf96` |
| `shasum -a 256 frontend/src/node_modules/.pnpm/lock.yaml` | 0 | `86b86c96583799e35080157704ad534027647961df29e246bf8bc53adea787ce` |
| `cmp -s pnpm-lock.yaml frontend/src/node_modules/.pnpm/lock.yaml` | 1 | Files differ. |
| `ls -ld frontend/src/node_modules/vitest frontend/src/node_modules/vite frontend/src/node_modules/react` | 0 | All three are symlinks; Vitest and Vite use absolute paths into this checkout, React uses `../../node_modules/react`. |
| Python real-path/existence inspection below | 0 | All four inspected paths existed; the three package links resolved within existing checkout dependency directories. |

The real-path inspection was:

```sh
python3 - <<'PY'
import os
paths = ['frontend/src/node_modules', 'frontend/src/node_modules/vitest', 'frontend/src/node_modules/vite', 'frontend/src/node_modules/react']
for path in paths:
    print(f'{path}\tresolved={os.path.realpath(path)}\texists={os.path.exists(path)}\tsymlink={os.path.islink(path)}')
PY
```

The candidate root resolved to
`/Volumes/Dev_SSD/Codexify-main/frontend/src/node_modules`; Vitest and Vite
resolved into that root's `.pnpm` directory, and React resolved to
`/Volumes/Dev_SSD/Codexify-main/frontend/node_modules/react`. These observations
do not establish the full transitive graph, its package integrity or a
frozen-lock provisioning history. Other candidate trees were not exhaustively
inventoried, so this result does not establish that no trustworthy local tree
exists anywhere.

## Tests, isolation and cleanup

The specified stop condition was met: both named package versions differ from
the lockfile, and candidate lock metadata differs. No dependency copy or
isolated snapshot was prepared, no Vitest baseline tests were run, and no
task-owned temporary directory was created; cleanup is therefore not
applicable. No test counts or B01 behavior claims are made. No package manager,
installer, download, network access, LFS hydration, dependency repair, source
edit or Browser Host change was performed.

The smallest recommended next step is a **separately authorized controlled
provisioning task** to obtain a lock-matched, isolated dependency set and
record its provenance; that task must state its installation, download, storage
and cleanup scope explicitly. After provisioning, revalidate the isolated
baseline before proceeding to B01. This receipt does not authorize that work.

## Validation and documentation follow-through

The receipt is the sole authorized repository change. Receipt existence,
required-content, Git index and diff checks are documentation validation;
they are not frontend runtime proof. No automated runtime tests apply to this
blocked documentation closeout. ADR-054 and the current release posture remain
unchanged. Suggested Axis KB addition: record the manifest object's verified
hash, the observed lock/version mismatch and the blocked test verdict, all
dated to the source head above.
