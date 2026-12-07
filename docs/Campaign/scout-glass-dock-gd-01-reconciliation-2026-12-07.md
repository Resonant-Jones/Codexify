# GD-01 reconciliation: local build and test receipt

Date: 2026-12-07. This is test and build evidence, not GD-01 acceptance or mounted-application proof. Release remains HOLD.

## Evaluated source

The candidate reconciles GD-01 `f329525126f9379d70ca848bbd482fce07d6255f` with `e8a7ec5081e988ffdaef0ac20d89e09bcdb42bda`, after restoring the independent wallpaper campaign in `634f855002`. Their common source base was `0ae52cf7b1854152cc74fa13d7ea53aee6c1df85`. The two textual conflicts in `Package.swift` and `GuardianChatView.swift` were resolved by preserving both the dock state additions and later Scout package entries and Air read-only input. The task scope and remaining gate are recorded in [the reconciliation task](scout-glass-dock-gd-01-reconciliation-task.md).

The tests and build ran on the uncommitted candidate later recorded with this receipt. The temporary iOS build source was compared file-by-file to the candidate's `mobile/scout-ios` tree, with LFS pointers normalized to their hash-verified local objects: 135 files matched, normalized tree SHA-256 `fc58531d792e59a8120aaebabd85b38a51b742898bc9e25060dc362326004731`. The comparison establishes source equivalence for this build; it does not establish device behavior.

## Results on AxisNode

- Focused macOS tests: nine dock/navigation/scope cases passed with SwiftPM.
- Full macOS package suite: `swift test --disable-sandbox --package-path mobile/scout-ios --scratch-path /private/tmp/gd01-core-swiftpm`, with temporary module caches and normal Keychain access, passed **203 tests, 0 failures**. The first run failed the shared generative-UI corpus test because its checked-out JSON was a Git LFS pointer. For the passing run the already-cached object was supplied temporarily and the original pointer was restored afterward. Successful log SHA-256: `9fd2b30657d4a77a8d5f48cb149b71453acbc2f414ac8d888c6292b70db09ef6`.
- Generic unsigned iOS app: `xcodebuild -project /private/tmp/gd01-reconciled-source/CodexifyScout.xcodeproj -scheme 'Codexify Scout' -configuration Debug -destination 'generic/platform=iOS' -derivedDataPath /private/tmp/gd01-reconciled-xcode-hydrated CODE_SIGNING_ALLOWED=NO build` passed with App Intents deprecation and interface-orientation warnings. The first build against the checkout failed because asset catalog JSON files were LFS pointers. The passing build used a temporary copy with eight locally cached, SHA-256-verified LFS objects restored. Successful log SHA-256: `0c634e1474fb37d351e970fccba9489b8e40d4ecc6b98478c1c8f15a57b75d76`.
- Full logs are retained locally under `output/scout-gd01-2026-12-07/`; that directory is Git-ignored and is not a durable repository receipt by itself.

## Remaining proof

No app was installed or exercised for this receipt. On a safely isolated or otherwise authorized mounted build, open Projects and dismiss it while recording the selected project ID, thread ID and composer state before and after; exercise Guardian and Library on the same build. Verify current app data and account boundaries are preserved. The original dock mockup remains outstanding. GD-01 stays open pending that evidence and review; GD-02 remains dependent on its acceptance. These tests and the unsigned build do not qualify the later dock, wallpaper, any device matrix, or release.

## Baseline correction

The operator identified the fixture interface as outdated. Subsequent source comparison found that the installed Scout build 118 was built from a retained source snapshot matching `bf8e70556bd59409e3a21272dd028f4eaaf9c7c3` across all 159 tracked Scout iOS inputs, with LFS objects compared by their declared hashes. That source has a materially newer sidebar, composer, project state and model controls than the candidate above. The historical installation receipt identifies that snapshot's signed build as installed on ScoutNode; the current device reports build 118, but device-side byte identity was not independently read back.

Consequently, the package and build results above remain valid only for the older `e8a7ec...`-based candidate. They do **not** establish preservation of the build-118 interface and cannot accept GD-01 for the current Scout composition. Reconcile the GD-01 behavior against the build-118 source and re-run its proof. In particular, its existing Guardian sidebar/Home action can start a new General draft after confirmation; a dock Guardian action must preserve the current conversation and draft instead of calling that Home action. The temporary old-source synthetic app was removed from the iPhone; no old-source screenshot is counted as campaign qualification.
