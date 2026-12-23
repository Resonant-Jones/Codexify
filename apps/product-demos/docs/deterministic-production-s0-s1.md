# Deterministic production: S0/S1 source custody and execution hold

Status: source reconciliation verified; S0 execution checks blocked; S1 runtime proof not started.
Date: 2026-12-22 UTC.
Campaign branch: `campaign/deterministic-showcase-s0-s1`.

Local continuation: [AxisNode S0/S1 evidence](deterministic-production-local-s0-s1.md)
records completed package validation and genuine device-local frontend
choreography. The Cloud failures below remain historical environment evidence;
the local proof preserves the hosted account-admission boundary and makes no
account-sync, deployment or release-qualification claim.

## Authorized boundary

The user accepted the external production runner, existing appearance authority,
file-based Remotion boundary, disposable worktrees, synthetic fixtures and
reconstruction packet. Only bounded S0/S1 is authorized before generalization.
No production frontend/runtime changes, deployment, mainline merge, publication
or release qualification are part of this work.

The earlier discovery is a historical snapshot. Its two-composition inventory
predates the newer local source reconciled here. This receipt supersedes that
inventory for campaign source selection, without converting source inspection
into runtime proof.

## Original source and preservation

The original checkout was inspected through AxisNode at:

```text
/Users/resonant_jones/Keep/Resonant_Constructs/codexify-showcase-studio
```

Observed original HEAD: `0bdfc1925fd02cc90df03b911c692d020c3d77a2`.
Parent: `288fa54876e6d0711e5022f32e7f07d270eeacb1`.
Recovery base: `757d7a4d0e39662cc78f13565e2f50b5b1d03ddb`.

The newer commit adds the 45-second `CodexifyHomepageShowcase`, three reusable
feature clips, three poster registrations and their README instructions. Its
authored composition, reusable scenes, original compositions, dependency
manifest and npm lockfile were imported unchanged.

Exactly one tracked original modification was present:

```diff
+Config.setPublicLicenseKey('free-license');
```

That line was carried into this campaign's `remotion.config.ts`. The original
modified file and the campaign copy both hash to Git blob
`922d360ab21d76b5c6e0465f88ec4e5831c6ba29`; their SHA-256 is
`47d82c2ae612f96beb4d1aff7b3797a5825fc83bd3f9853f54ae848934087dfb`.
This establishes byte preservation only. Compatibility of the configuration
with the pinned Remotion version is not validated while dependency installation
is blocked, and this receipt makes no licensing determination.

Cloud Git cannot fetch GitHub, and the GitHub connector returns HTTP 422 for
the newer local-only commit. Instead of reconstructing its files, a genuine Git
bundle containing the original two commits was exported from the original
checkout, with the recovery base as its prerequisite, and transferred through
the source connector. The bundle is 55,932 bytes with SHA-256:

```text
065f613b9d5a4cb2899b53e2198ebb42f3b8d50ca5efcedf5c5ca21ebde7ed09
```

`git bundle verify` passed in Cloud. The bundle was fetched locally and its
original history merged into the temporary campaign at
`250c7feeb1b3ada0dbd76588e90b581f08b59cee`. No remote push or mainline merge
occurred. Original commit IDs remain in the campaign ancestry; none of the
newer work was replaced by the earlier recovery version.

The original checkout's HEAD and tracked status were checked again after the
transfer: HEAD remained the newer commit, and the same single config edit
remained uncommitted. No tracked original file was modified or committed by
this task. Export artifacts were written only under its ignored `.scratch/`
directory. Ignored public screenshots, private captures, dependency directories,
credentials and other local runtime state were not transferred.

Cloud retains the source bundle and a machine-readable reconciliation receipt
under ignored `.scratch/showcase-source-0bdfc1925f/`. Preserve that directory
until a reviewed source integration makes the original commits retrievable
elsewhere. It is a source-evidence packet, not a production-session environment.

## Observed execution blockers

| Check | Observed result | Consequence |
| --- | --- | --- |
| `git ls-remote origin refs/heads/codex/showcase-studio-recovery` | CONNECT tunnel HTTP 503 | Cloud Git transport remains unavailable. Exact bundle transfer resolved source custody, not network readiness. |
| Scoped `git lfs pull` for the existing product inputs | Service Unavailable | Required frontend `tsconfig.json`, `tsconfig.app.json` and `tsconfig.node.json` remain LFS pointers in the current Cloud workspace. |
| `npm ping --fetch-retries=0 --fetch-timeout=10000` | HTTP 503 from the configured npm registry | Online package installation is unavailable. |
| `npm --prefix apps/product-demos ci --offline --no-audit --no-fund` | `ENOTCACHED` for the locked `zod-4.6.7.tgz` | The existing local cache cannot complete the original locked Studio install. No dependency version or lock entry was changed. |
| Cloud Python dependency presence | `sqlalchemy`, `psycopg` and `redis` unavailable; `fastapi` and `uvicorn` available | The actual Guardian backend cannot be launched from this interpreter with its existing prerequisites. |
| Local Docker image inventory | `pgvector/pgvector:pg15` and `redis:7-alpine` only | There is no cached source-matched application image to substitute for the missing application dependencies. No image build or pull was attempted. |

Studio typechecking, composition discovery and rendering have not run.
No Codexify frontend/backend service, database container, browser capture or
production session was started. The cached database images and available Docker
daemon are prerequisite observations, not application runtime evidence.

No alternate dependency versions, generated package manifests, fake services,
illustrated product panels or existing personal screenshots were used to
present a successful S1. Air and Private Preview were not inspected or changed.

Completed validation: all 18 original package files match their original Git
blobs, with the one config file matching the separately preserved modified
blob; original source history is in the campaign ancestry; the transferred
bundle digest matches. `python3 scripts/validate_docs.py`,
`node --check apps/product-demos/scripts/studio.cjs`, report link/fence/whitespace
checks and `git diff --check` passed. These are source/static/documentation
checks. They do not replace the blocked install, typecheck, composition
discovery or application runtime proof.

## Runtime choreography and editorial transitions

The four-look dissolve is the accepted minimum editorial proof. It is not the
long-term capture contract. The eventual runner must retain a timed sequence
of supported application actions: live presentation changes, navigation,
panel interactions and other ordinary UI actions. Those actions must execute
against the actual frontend under its ordinary authority and be recordable as
genuine runtime footage.

Keep runtime-action requests and their observations separate from editorial
operations. A runtime record should preserve the requested timing, target,
dispatch, readiness/completion evidence, actual observed timing and associated
capture interval. A separate editorial recipe should describe holds, cuts,
dissolves, crops and output-frame timing. A Remotion dissolve cannot be
reported as an application animation, and successful capture cannot be reported
as successful account persistence without its own readback.

For bounded S1, first prove the existing appearance controller in one owned
browser document, with synthetic content and A/B/C/D/A readback. Record genuine
application changes and document/navigation identity independently of any
editorial preview. Do not generalize the runner or commit a broad action SDK
until that proof establishes the usable seam and timing constraints.

The existing homepage composition and media scenes remain available as authored
source. Their publication attestation is not authorized by this campaign and
must not be set merely to remove draft markings or manufacture proof.

## Resume order

1. Restore Cloud's configured Git/LFS and package-registry connectivity, or
   supply authentic missing source/dependency artifacts with verified provenance.
   Retain the existing lockfile and the preserved config delta.
2. Complete `npm ci`, `npm run typecheck` and `npm run compositions` in this
   package. Check the preserved config against the pinned library. Compare the
   imported source with the original commit; resolve any discovered source
   defect without discarding newer work.
3. Make the real product's LFS inputs and backend prerequisites available.
   Resolve an isolated, source-matched runtime using its existing infrastructure;
   never retarget an Air, Preview or tester environment.
4. Create a revision-pinned disposable production worktree and synthetic
   fixture. Prove four live appearance changes without a page reload where
   supported, with controller/server/DOM evidence, stable geometry and recorded
   runtime actions. Preserve a reconstruction packet and retire only owned
   resources.
5. Return S0/S1 evidence and constraints for review before lifecycle
   generalization. Reusable instructions reach main only through reviewed
   integration. Individual production sessions remain disposable.

ADR impact: no accepted production contract changed. The existing ADR-046,
ADR-064, ADR-069 and constitutional-heuristic boundaries still apply. This
receipt records source custody, accepted scope and failed prerequisites; it is
not a release or runtime qualification.
