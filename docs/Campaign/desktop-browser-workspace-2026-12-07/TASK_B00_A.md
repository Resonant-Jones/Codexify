# Verify the existing macOS desktop artifact

**Status:** Reviewed as part of the accepted campaign design. Do not execute without separate authorization.
**Campaign slice:** B00-A `verify_macos_artifact`
**Workflow lane:** `proof` (Runner planning lane `proof_runbook`)
**This change belongs in** `docs/architecture/proofs/2026-12-07-desktop-app-artifact-inventory.md`.

## Objective and context

Produce a bounded, sanitized, reproducible receipt of which existing Codexify **Tauri desktop app** artifacts are visible on the authorized Mac and what their actual signature and notarization evidence shows. Distinguish a Developer ID signature, ad hoc signature, structural validity, Gatekeeper assessment, notarization evidence and unknowns. This task does not assess the separate Browser Host package or demonstrate the installed app works.

The 2026-04-16 [DMG proof](../../architecture/2026-04-16-dmg-ritual-proof.md#signing--gatekeeper--trust-friction-result) was ad hoc signed and not notarized. On 2026-12-07 this checkout had an LFS-pointer frontend manifest and three historical DMG paths, but no app was found in a bounded prior search. These are dated observations, not a current exhaustive inventory. The [Tauri bundle config](../../../src-tauri/tauri.conf.json) establishes build configuration, not the provenance or trust of an existing artifact. Current release truth is [00-current-state](../../architecture/00-current-state.md). Browser Host topology is governed by [ADR-054](../../architecture/adr/054-browser-host-topology-and-release-ownership.md); its package and release qualification are independent of this shell inspection.

## Exact authorized repository file

Files:
- `docs/architecture/proofs/2026-12-07-desktop-app-artifact-inventory.md` — create one proof receipt. If it already exists or has unrelated changes, stop rather than overwrite it.

No other repository file may be changed or staged. The task may read the existing source, metadata, and candidate artifacts named below and create a temporary mount point under `/private/tmp`. It may inspect one existing DMG through a read-only, non-browsing temporary mount, then detach it. Do not install, open or execute the app; do not build, sign, notarize, modify quarantine, alter trust services or security policy, download, fetch, repair, search user data, or change an existing artifact. Do not inspect credentials, app data or Keychain contents. Do not claim current source lineage without independently verifiable evidence. The macOS system may consult trust services for assessment; if a required assessment is blocked by the execution environment, record the result and do not bypass the boundary.

## Procedure and stopping conditions

1. From the repository root capture `git status --short --branch`, `git rev-parse HEAD`, macOS version and architecture. Verify that the receipt path is absent and the Git index has no staged or unmerged changes using `git diff --cached --name-status` and `git ls-files --unmerged`. If either output is nonempty or the checks fail, stop and preserve the index; do not unstage, reset or commit another agent's work. Read the current [desktop qualification procedure](../../desktop-qualification.md), the campaign design and relevant AGENTS instructions. Do not hydrate LFS or install a tool.
2. Restrict discovery to `/Applications/Codexify.app`, `~/Applications/Codexify.app`, `src-tauri/target/release/bundle/macos/Codexify.app`, and `src-tauri/target/release/bundle/dmg/Codexify_0.1.0_aarch64.dmg`. Record absent paths. Ignore `rw.*.dmg` temporary-looking images; do not delete them. If multiple `.app` candidates exist, inspect each separately and do not assert they are equivalent. Record relevant version, bundle identifier, architecture and a SHA-256 of the DMG if present; record candidate file timestamps as observations, not source lineage.
3. For each existing `.app`, record exact command and exit status for `codesign -dv --verbose=4`, `codesign --verify --deep --strict --verbose=2`, `spctl --assess --type execute --verbose=4`, and, if available, `xcrun stapler validate`. Record enough sanitized output to distinguish a Developer ID identity/team, ad hoc signature, missing signature, verification failure, assessment failure, staple validation, or inability to decide. A successful structural verification alone is not Developer ID signing, notarization, or Gatekeeper acceptance. A failed `spctl` or unavailable stapler is not proof that no signed artifact exists elsewhere. Assess only the app itself; DMG assessment is not a substitute.
4. If the named DMG exists, record `hdiutil imageinfo` and its SHA-256, make a fresh empty `/private/tmp` mount directory, attach with `hdiutil attach -readonly -nobrowse -mountpoint <fresh-dir> -plist <dmg>`, inspect the root for `Codexify.app`, and apply step 3 to that specific mounted app. Record image-attach output safely, actual mount/device identity, and detach that exact task-created mount with `hdiutil detach`; confirm detachment and remove only the empty directory created by this task. Never detach a pre-existing mount. If mounting, assessment or cleanup fails, stop and record the exact failure and any remaining mount; do not force-detach or attempt repair. If the DMG is absent or cannot be mounted, document that the artifact question is indeterminate rather than inventing a result.
5. The receipt must include date, source head, bounded search scope, candidate paths and hashes, commands and statuses, sanitized observations, signature/notarization assessment, cleanup status, provenance limits, and explicit non-claims about runtime functionality, Browser Host signing, current release and artifacts outside the search. If the app's signing status remains unknown, say so. No changed runtime behavior or release status follows from this task.

The receipt may truthfully close the bounded inspection with an **indeterminate** finding when no inspectable artifact is present; this is not a pass for signing, notarization, or distribution. If permissions, external access or a system consent prompt is required, stop at that boundary and report it. Do not answer consent prompts on anyone's behalf. A macOS host with standard Apple command-line tools and permission to read the named paths is an entry condition; otherwise stop with an environment-blocked outcome.

## Acceptance criteria

- The sole created repository file records the bounded inventory and precise signature/notarization findings, or a supported indeterminate outcome, with commands and exit statuses.
- The receipt distinguishes the shell from the Browser Host, evidence from inference, signature validity from signing identity, and notarization from Gatekeeper assessment.
- Any mount was read-only, task-created, identified and detached, or the failure and residual mount are explicitly reported. No app was launched or installed and no security settings or artifact were modified.
- No architecture contract, runtime code, release claim, existing proof, unrelated user file, or current-state document changed.
- The index contained no staged or unmerged changes before staging, and immediately before committing it contains exactly the one task receipt and no unmerged entries. If this cannot be established, no commit is made and the existing index is preserved.
- Evidence is sufficient for a reviewer to decide whether a later packaging proof is needed; this task does not approve distribution.

## Validation

From the repository root:

```sh
test -f docs/architecture/proofs/2026-12-07-desktop-app-artifact-inventory.md
rg -n 'scope|codesign|spctl|notar|Browser Host|cleanup|indeterminate' docs/architecture/proofs/2026-12-07-desktop-app-artifact-inventory.md
git diff --check -- docs/architecture/proofs/2026-12-07-desktop-app-artifact-inventory.md
git status --short
```

Because a new untracked file does not appear in `git diff --check`, after staging also run `git diff --cached --check` and inspect `git diff --cached --stat` and `git diff --cached -- docs/architecture/proofs/2026-12-07-desktop-app-artifact-inventory.md`. The actual inspection commands and their status are proof inputs and must appear in the receipt. No automated runtime tests apply. A tooling or assessment failure must be reported as such, not hidden as a passing trust claim.

## Git and closeout

Only after the receipt is reviewed and the checks above pass, recheck that the index is empty and contains no unmerged entries. If it does not, stop without altering it. Stage the exact task-scoped file:

```sh
git add docs/architecture/proofs/2026-12-07-desktop-app-artifact-inventory.md
git diff --cached --check
git diff --cached --stat
git diff --cached -- docs/architecture/proofs/2026-12-07-desktop-app-artifact-inventory.md
```

Immediately before committing, run `git diff --cached --name-status` and `git ls-files --unmerged`. Proceed only if the former reports exactly one added file, `docs/architecture/proofs/2026-12-07-desktop-app-artifact-inventory.md`, and the latter is empty. If a check fails, another entry appears, or concurrent index writes cannot be excluded, stop and preserve the index; do not reset or unstage unrelated work. After establishing exclusive coordination and the exact staged contents, commit:

```sh
git commit -m "Record macOS desktop artifact signing evidence"
```

If the Git index cannot be written, report the permission boundary; do not stage other files. Closeout must include the finding and exact observed artifact, files changed, commands/results including failed or indeterminate checks, cleanup state, ADR impact (proof-only; ADR-054 unchanged), documentation follow-through, commit hash, limitations and any recommended Axis KB addition. Do not push, create an issue, publish, or launch another task.

Board metadata:
- Lane: proof
- Priority: independent first executable frontier; the WebUI correction remains urgent after its validation environment is ready.
- Owner: desktop proof operator.
- Target status after completion: Ready for proof review.
- Dependencies/blockers: human execution authorization; macOS and read access to candidate locations. Signature result may remain indeterminate.
- Review expectation: proof and desktop release engineering review; no release approval implied.
