# Production sessions (S2)

This Studio-only CLI provisions a revision-pinned **local capture environment**.
It uses the actual frontend and ordinary Guardian routes with authenticated
device-local appearance. It adds no product command surface or qualified
support profile. Hosted account presentation, production bundles, inference,
Air/Private Preview, deployments and release qualification are outside scope.

Run from the repository root with Python 3.11+ on POSIX, Git/LFS, Node 22, pnpm
10, Docker and the frontend's locked Playwright 1.56.1 Chromium installation.
Use authentic local LFS/cache inputs. Preparation uses frozen, offline pnpm
installation and never substitutes missing assets or dependency versions.

## Lifecycle

```sh
python3 apps/product-demos/scripts/production-session.py create --revision FULL_40_CHARACTER_COMMIT
python3 apps/product-demos/scripts/production-session.py prepare /absolute/session
python3 apps/product-demos/scripts/production-session.py start /absolute/session --dependency-image sha256:IMMUTABLE_LOCAL_IMAGE_ID
python3 apps/product-demos/scripts/production-session.py status /absolute/session
python3 apps/product-demos/scripts/production-session.py retain /absolute/session --mode all
python3 apps/product-demos/scripts/production-session.py retire /absolute/session --remove-source
```

Creation returns the session path and ports. Sessions default to the invoking
checkout's ignored `.scratch/production-sessions/`; another root must be inside
that checkout and Git-ignored. Every production source worktree is detached,
sparse and pinned to the full commit. No new branch, repository, source reset
or merge is involved. The original Studio checkout remains untouched.

Creation allocates distinct names and ports under a parent lock. Startup
rechecks free ports, local image presence, clean source, disk headroom (2 GiB)
and observed Docker memory headroom (2.5 GiB). It refuses conflicts and pressure;
it never stops another listener/container or prunes caches. Docker dependencies
use their resolved immutable image IDs and `--pull=never`.

The dependency image must supply the S1 backend Python prerequisites; it is a
dependency substrate, not a claim of source-matched application packaging.
Actual source mounts at `/app` read-only. PostgreSQL 15 and Redis 7 have owned
resources on an internal network. A fixed-target, session-owned TCP relay
exposes only loopback ingress. Native Vite also binds loopback with a strict
port. The relay carries bytes; it has no application commands or credentials.

The `production/` templates reuse S1's existing operator-profile loader and
local authentication. Generated secrets are mode 600 and never command-line
arguments. Environment discovery is disabled for Guardian; Vite receives an
explicit session environment in a new source worktree. No personal .env,
workspace DB, browser profile or account credential is imported. Provider
inference stays unavailable; the real Provider degraded banner stays visible.

## State, interruption and ownership

`session.json` is the mutable lifecycle ledger, not a product authority.
It records phase, source revision, owner nonce, root hash, ports, resource names,
IDs and observations. Resource allocation journals the planned exact name
before Docker creation, then records its returned ID. Interruption between
those writes can be reconciled by the planned name **only after both ownership
labels match**. CLI commands hold a session lock.

A failed prepare may be retried while source remains unchanged. A failed or
interrupted start must be retired and recreated; it cannot silently adopt
existing resources. Missing daemon access is an error, not proof of absence.
Unexpected owned resources, wrong labels/IDs, symlinks, changed source or a
missing frontend ownership record stop retirement for inspection.

The native frontend writes its PID, start time, command and session identity
before exec into Vite. Retirement compares that identity and its process group
before signalling it. Docker retirement preflights every recorded resource
and rejects unjournaled resources. It removes only those exact IDs after label
checks. No broad kill, force remove, prune or shared-runtime repair is used.

`--remove-source` removes only a clean, owned worktree through Git. Without it,
source remains available for review; a later retirement call may remove it.
Edits cause refusal and are preserved. Ignored dependency directories and
generated session files are disposable; preserve wanted inputs as described
below before retirement. A retired session is not restarted.

Preparation narrowly restores a known local LFS/dependency mode-only change to the tracked
vendored `@aws-sdk/types/package.json` (755 -> 644). It does so only for the
exact path, expected mode delta and zero content diff in a previously clean
new worktree. Other tracked changes remain blocking.

## Reconstruction and retention

- `packet/tooling/` snapshots the exact external templates, fixture and S1
  driver; their hashes and the controller checkout revision are recorded.
  `packet/invocations/` preserves each executed lifecycle-runner version.
- `runtime/` holds credentials, local runtime/profile state and the frontend
  ownership record. It is never included in the artifact retention allowlist.
- `artifacts/` holds capture receipts, real PNG/WebM captures and private
  diagnostics. `retain --mode all` preserves footage and checkpoints;
  `--mode checkpoints` explicitly removes WebM footage and retains stills.
- `packet/artifacts.json` records relative asset references, sizes and SHA-256.
  Explicit footage discards are journaled with original hashes before deletion;
  capture receipts remain historical observations, and retention records explain
  which originally captured assets were discarded.
  `packet/session.json` preserves the source, dependency image IDs, lock hashes,
  topology and admission evidence. `packet/retirement.json` records removal.
  Generated credentials are removed after runtime retirement; exact generated
  values are scrubbed from retained JSON/log diagnostics first.

Raw media, credentials, browser state, runtime ledgers, logs and packets stay
outside Git. A synthetic database snapshot is unnecessary: the versioned fixture
recreates content. Reconstruct with the pinned Git source, captured tooling
bytes, locked dependencies, referenced image IDs and new credentials. IDs,
ports, clocks and observed timings may differ. This is not a cross-platform
bit-identical or qualified-install promise.

## Validation and next boundary

```sh
python3 -m unittest discover -s apps/product-demos/scripts -p test_production_session.py -v
```

Failure tests cover wrong owner/root/ID, interrupted allocation, daemon failure,
PID reuse, port collision, symlink escape, edited worktrees, capacity refusal,
known mode normalization and selective credential-free artifact retention.
Real lifecycle evidence is in the [S2/S3 receipt](deterministic-production-s2-s3.md).

[S3 scene instructions](production-scenes.md) add declarative appearance and
Workspace actions with separate requested application timing, observed settling
and editorial frames. Capture holds the session lock; interrupted capture
processes receive the same PID/start/command ownership checks as Vite. Browser
profiles and capture temp state are removed at retirement. S4 composition and
S5 reconstruction/render rehearsal require the next review.
