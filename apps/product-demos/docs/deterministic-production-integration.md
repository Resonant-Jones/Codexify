# Showcase Studio mainline integration receipt

Date: 2026-12-23 UTC. Status: validated candidate for operator approval.
Mode: EXECUTE -> PROOF. No merge, deployment or public media publication.

## Reconciliation and scope

Fetched and rechecked remote `main` at
`8a473a1d86fb591365b2e69fbb96fc393c8cd170` (PR #1165).
Created a separate worktree on temporary branch `integration/showcase-studio`.
Imported the accepted Studio snapshot from
`f5b1acc7587ed5fbdbd8b848080598fda59b9336`, not the campaign's historical
repository base or unrelated commits. Current main had no Studio package;
there was no path-content merge conflict.

The candidate changes only `apps/product-demos/` and
`docs/architecture/inspections/deterministic-showcase-discovery-and-campaign.md`.
That covers the preserved authoring package/compositions, standalone production
scripts/templates, synthetic fixture, scene/edit recipes, tests and campaign
documentation. Generated media, dependency/cache trees, credentials, sessions,
worktrees and reconstruction packets are excluded. No frontend, Guardian,
root dependency, authentication, runtime profile or release-truth file changes.

All 47 campaign Studio files were copied. Code, package/lock, presets, contracts,
fixtures and recipes are byte-identical to the accepted snapshot. Integration
edits are documentation only: README scope/recovery wording, integrated operator
paths and durable custody instructions, the complete Git-bundle prerequisite
list in S4/S5 evidence, and this receipt. The commit containing this receipt is
the integration candidate; the operator's external review record also records
its exact commit and Git tree after commit hooks.

## Complete source lineage

| Source | Verification |
| --- | --- |
| `61eed2000` Interface Closeups | Compared original generated TSX with the package copy. Differences are the recorded React import and optional local asset-inventory adaptation; shot map/design retained. |
| `fa41a3acb` Personalized Presentation | Same comparison: only React import and optional asset lookup adaptation. |
| `288fa54876e6d0711e5022f32e7f07d270eeacb1` | Recovery commit, parent `757d7a4d0e39`; standalone Studio and two source-preserved scenes. |
| `0bdfc1925fd02cc90df03b911c692d020c3d77a2` | Direct child of `288fa54876`; recovered homepage and six reusable outputs retained. All original 18 package files survive: 14 exact blobs; four expected changes to attributes, README, config and registration. All three original composition modules are unchanged. |
| `250c7feeb1b3ada0dbd76588e90b581f08b59cee` | Merge has `0bdfc1925f` as second parent; reconciles newer Studio into campaign. |
| `ad1d43f3090f5e0f3b6b8d3544bcfebe0a85fda2` | Preserves original local config delta. |
| `62bc6a9c48eed9f84c7b4e888bd8576417e54237` | Accepted S0/S1 proof. |
| `a7742fa8cb44c14aca9736f8335048f734cda525` / `9e193ecc43679b1b9367855da039cbd1b56a7e8b` | Accepted S2 lifecycle / S3 scenes. |
| `72a1a567daba817bfe3ee115060f960716dc37e4` / `f5b1acc7587ed5fbdbd8b848080598fda59b9336` | S4 capture-only code / accepted final S5 evidence. |

The original `codexify-showcase-studio` checkout remains at `0bdfc1925f`.
Its sole uncommitted `remotion.config.ts` delta remains intact; SHA-256 is
`47d82c2ae612f96beb4d1aff7b3797a5825fc83bd3f9853f54ae848934087dfb`.
The reconciled line is retained in the candidate without modifying that checkout.
It makes no new licensing/publication determination. The old private-draft
compositions retain their authoring fallbacks; the new capture-only composition
requires genuine sources and never uses those fallbacks.

## Durable reconstruction custody

Operator-local archive, a sibling of the original checkout and integration
worktree:

```text
../showcase-production-archive/personalization-reference-2026-12-23/
  reconstruction-packet.tar.gz
  reference-loop.mp4
  export-index.json
  custody-receipt.json
  reconstruction/
  integration-review/
```

Resolved this path against every registered Git worktree: it is outside all of
them. Copied the original archive/master/index, extracted with the tar data
filter, rejected links and escaping paths, and checked every one of the 4,691
inventory files against SHA-256 and size. No archive content was rewritten.
The original ignored campaign export is now a redundant copy, not sole custody.
The accepted campaign worktree is preserved pending operator retirement choice.

- Archive: 215,251,247 bytes; SHA-256
  `9da419873d1b6bfdc4c95a47dc021c9a7fd174e54e003d9ad356553c6ea0764e`.
- Reference master: 840,085 bytes; SHA-256
  `75f36909c72a6f756221586cdcebca320ceea3dee24802dcb3f1b6f3fd3e8363`.
- Both retained Git bundles verify. The source bundle requires **both**
  `757d7a4d0e39662cc78f13565e2f50b5b1d03ddb` and
  `eacd417c6cd7ddde5edac868e7eca9f1d4f2e6af`; both are ancestors of the fetched
  current main. The final-review bundle requires `72a1a567daba` supplied by the
  first bundle. The older receipt named only one source prerequisite; this
  complete list supersedes that omission. Bundles are incremental, not a full
  independent repository backup. Root LFS build inputs remain an authentic
  repository prerequisite, as documented in the operator runbook.

Custody is local filesystem preservation, not an off-device backup. The packet
contains authentic macOS arm64 dependencies/browser software, not personal
profiles, credentials, database state or private conversations.

## Validation on the reconciled candidate

Commands ran from its repository root on macOS arm64, Node `22.23.2`, npm
`10.9.8`, Python `3.14.3`, Remotion `4.0.550` and the accepted bundled browser.

| Check | Observed result |
| --- | --- |
| `npm --prefix apps/product-demos ci --no-audit --no-fund` | Passed, 242 packages, unchanged package/lock. Initial `--offline` attempt failed on an absent cached zod archive; normal locked installation resolved that environment limitation. |
| `node --test apps/product-demos/scripts/test-capture-edit.mjs apps/product-demos/scripts/test-production-scene.mjs` | 20/20 passed. |
| `python3 -m unittest discover -s apps/product-demos/scripts -p test_production_session.py -v` | 20/20 passed. |
| `npm --prefix apps/product-demos run typecheck` | Passed. |
| `npm --prefix apps/product-demos run compositions` | Passed: all nine prior registrations plus capture-only loop. Homepage/features/posters retained. |
| `python3 scripts/validate_docs.py` | Passed. |
| Studio/campaign Markdown links, fences and operator command/path checks | Passed; all referenced local targets resolve. |
| `git diff --check` and scoped path/source comparisons | Passed. |
| External archive `production-render.mjs validate` | Passed for 720-frame reference and 270-frame mixed packet. |
| Offline `production-render.mjs render` from candidate | Both outputs passed with no external request attempts. |

The runbook's `prepare`, `validate`, `warm-browser`, `render` and
`production-studio.cjs` paths resolve in the integrated package. Lifecycle help
exposes its documented commands. The package typecheck/inventory verifies the
Studio entrypoint; no user browser was opened and no app/DB was started for this
integration proof. Preview and fresh application capture remain the accepted
S0–S5 evidence at their original pinned revisions, not renewed current-main
runtime qualification.

Prepared copies of the retained packets live under external `integration-review/`.
Reference: silent H264, 720 decoded frames, 24.000 seconds, 1920 x 1080, 30 fps.
Mixed recording/checkpoint edit: 270 frames, 9.000 seconds, same geometry/fps.
Both new files are byte-identical to accepted outputs. Reference hash is above;
mixed hash is `71e8deae94abeca6a78e114b76d2611d853f7e7c663ac43465208d5ab3101d58`.
Thus retained-source geometry, timing and decoded seam are unchanged from the
accepted [S4/S5 inspection](deterministic-production-s4-s5.md). Render receipts,
media metadata and source fingerprints are retained in the external review
record; no media is attached to GitHub.

## Review and architectural boundary

[Operator runbook](production-operator.md) now uses the integrated repository
paths and explicitly distinguishes temporary session retention from durable
archive custody. The source bundles, hashes and final review record survive
independently of the disposable worktrees.

ADR impact: aligned with existing ADR-046, ADR-064, ADR-069 and constitutional
boundaries; no new ADR, production contract, command surface or release claim.
Existing appearance authority and hosted authentication rejection remain intact;
the appearance controller and hosted auth source match the accepted campaign.
The Provider degraded banner remains in genuine captures without concealment.

Evidence establishes reproducible editorial reconstruction from retained genuine
captures on the recorded toolchain. It does not establish pixel-identical fresh
application recapture, account-backed synchronization, production-bundle
qualification or inference availability. Current-state HOLD remains unchanged.
Recommended Axis KB follow-through: durable archive location/hash, complete
bundle prerequisites, integrated operator paths and platform-bound replay limits.

Stop for operator approval before merge. No deployment or public media
publication is authorized.
