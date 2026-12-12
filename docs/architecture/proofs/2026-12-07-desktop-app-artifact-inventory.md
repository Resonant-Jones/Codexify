# B00-A macOS desktop artifact inventory

## Finding

**Indeterminate.** The bounded inventory found the named Codexify DMG but no
`.app` at the three specified standalone paths. The DMG's image information
and read-only attach both failed with `Device not configured`, so its contents
and any app inside it could not be inspected. No current signing identity,
signature validity, Gatekeeper acceptance or notarization conclusion follows.
This receipt is observational evidence, not signing, runtime or distribution
qualification. It does not establish whether another artifact exists outside
the specified scope.

## Scope and preconditions

- Campaign: `2026-12-07::desktop_browser_workspace::001`, slice B00-A.
- Observation: 2026-12-07, approximately 16:23 EST; macOS 27.2.1, build
  `26B131`, arm64.
- Repository head at observation: `3a5b8fb2919607d0712b02deb9142b4c6cfda1d6`.
- User granted B00-A execution authorization. The accepted campaign and
  Task Spec limit discovery to the four paths below and allow one read-only,
  non-browsing DMG attachment. The receipt path was absent before work.
- At entry, `git diff --cached --name-status` and `git ls-files --unmerged`
  both exited 0 with empty output. `git status --short --branch` exited 0 and
  showed `main` ahead of `origin/main` by four commits and pre-existing,
  unrelated untracked files. Those files were not changed or staged.

| Precondition command | Exit | Observation |
| --- | --- | --- |
| `git status --short --branch` | 0 | No staged changes; unrelated untracked files existed. |
| `git rev-parse HEAD` | 0 | Head recorded above. |
| `git diff --cached --name-status` | 0 | Empty. |
| `git ls-files --unmerged` | 0 | Empty. |
| `test ! -e docs/architecture/proofs/2026-12-07-desktop-app-artifact-inventory.md` | 0 | Receipt absent. |
| `sw_vers` | 0 | macOS 27.2.1, build `26B131`. |
| `uname -m` | 0 | `arm64`. |

## Bounded artifact inventory

| Inspection command | Exit | Observation |
| --- | --- | --- |
| `ls -ldT /Applications/Codexify.app` | 1 | No such file or directory. |
| `ls -ldT "$HOME/Applications/Codexify.app"` | 1 | No such file or directory at `/Users/resonantjones/Applications/Codexify.app`. |
| `ls -ldT src-tauri/target/release/bundle/macos/Codexify.app` | 1 | No such file or directory. |
| `ls -ldT src-tauri/target/release/bundle/dmg/Codexify_0.1.0_aarch64.dmg` | 0 | Regular file; 9,122,472 bytes; modification time Apr 29 20:29:44 2026 as displayed by `ls -ldT`. |
| `shasum -a 256 src-tauri/target/release/bundle/dmg/Codexify_0.1.0_aarch64.dmg` | 0 | SHA-256 `2564fa8c20f578aab379dc1a18589b65d86261e0b3ab459b874784ee45f74d8c`. |

The filename suggests a version and architecture; neither the contained app's
version, bundle identifier, executable architecture nor source revision was
verified. The file timestamp is an observation, not source or build lineage.
Other images, including `rw.*.dmg`, were not inspected or modified.

## DMG attempt and cleanup

| Inspection or cleanup command | Exit | Observation |
| --- | --- | --- |
| `hdiutil imageinfo src-tauri/target/release/bundle/dmg/Codexify_0.1.0_aarch64.dmg` | 1 | Deprecation warning, then `hdiutil: imageinfo failed - Device not configured`. No image metadata obtained. |
| `mktemp -d /private/tmp/codexify-b00a-mount.XXXXXXXX` | 0 | Created `/private/tmp/codexify-b00a-mount.K7b380L2`. |
| `hdiutil attach -readonly -nobrowse -mountpoint /private/tmp/codexify-b00a-mount.K7b380L2 -plist src-tauri/target/release/bundle/dmg/Codexify_0.1.0_aarch64.dmg` | 1 | Deprecation warning, then `hdiutil: attach failed - Device not configured`. No device or mount identity was returned. |
| `/sbin/mount`, inspected by a Python wrapper for the exact task mountpoint | 0 | The wrapper exited 0 and reported zero entries at the task mountpoint. |
| `rmdir /private/tmp/codexify-b00a-mount.K7b380L2` | 0 | Removed the empty task-created directory. |
| `test ! -e /private/tmp/codexify-b00a-mount.K7b380L2` | 0 | The task mount directory was absent after cleanup. |

The failed attachment was not retried or repaired. No task-created mount was
observed, so no detach was performed. No app was opened, executed or installed;
no artifact, trust service, quarantine state or security setting was changed.
The cause of `Device not configured` has not been established.

The exact mount-list check (Python exit 0) was:

```sh
python3 - <<'PY'
import subprocess
mountpoint = '/private/tmp/codexify-b00a-mount.K7b380L2'
p = subprocess.run(['/sbin/mount'], text=True, capture_output=True)
print(f'/sbin/mount exit: {p.returncode}')
if p.returncode:
    print(p.stderr.strip())
    raise SystemExit(p.returncode)
matches = [line for line in p.stdout.splitlines() if f' on {mountpoint} (' in line]
print('task mount entries:', len(matches))
for line in matches:
    print(line)
raise SystemExit(1 if matches else 0)
PY
```

## Signing, notarization and evidence limits

No app bundle was available for assessment. Consequently `codesign -dv
--verbose=4`, `codesign --verify --deep --strict --verbose=2`, `spctl --assess
--type execute --verbose=4`, and `xcrun stapler validate` were **not run**.
Developer ID versus ad hoc signing, structural signature validity, Gatekeeper
assessment and stapled notarization are each **unknown** for this DMG's app.
The historical April proof of an ad hoc-signed, non-notarized app is not a
current assessment of this image.

This task inspected the Tauri desktop artifact only. It did not inspect or
qualify the separate Electron Browser Host package, prove that a packaged or
installed app functions, identify source lineage, or change Codexify's current
release posture. A subsequent authorized proof on an environment able to inspect
the image, or on a separately identified app artifact, is needed to establish
its signing and notarization status.

## Validation and ADR impact

The requested receipt existence, content, Git diff and staged-file checks
are closeout validation, not runtime evidence. No automated runtime tests
apply. ADR-054 remains unchanged; this proof makes no architecture or release
claim. The receipt is the only authorized documentation follow-through.
