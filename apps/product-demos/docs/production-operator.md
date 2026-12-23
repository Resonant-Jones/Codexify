# Showcase production operator

Scope: genuine captures of the actual frontend, local device appearance and
synthetic state. Hosted account presentation, inference and production-bundle
qualification remain outside this campaign. Preserve the real provider banner.
No publishing/deployment is implied by a render.

## Author

Copy an existing [scene](../scenes/personalization-and-workspace.json) and edit its
allowlisted appearance/Workspace/checkpoint actions. Keep requested milliseconds,
observed completion and editorial frames separate. Use a versioned synthetic
fixture. [Scene instructions](production-scenes.md) describe ranges and waits.

Create a JSON file in `productions/` using
[personalization-loop.json](../productions/personalization-loop.json) or
[workspace-recording.json](../productions/workspace-recording.json).
Bind each shot to a take alias and either a checkpoint ID or recording index.
`durationFrames` includes its outgoing dissolve; four 180-frame slots total
720 frames. Video `sourceStartFrame` uses the **output-fps clock**; native
recording fps may differ. Incoming video preroll continues across a dissolve
without restarting at the next slot. Source duration bounds are validated.

Only full-frame holds/dissolves are supported. No masks, crops, status hiding,
illustrations, arbitrary scripts or external asset URLs are accepted. The
24-second reference is one recipe; other bounded lengths and mixed genuine
recordings/checkpoints use the same composition.

## Execute a fresh session

Run from the repository root containing `apps/product-demos/`. Use a full committed source SHA and the
available immutable dependency-image ID recorded in the preceding receipts.

```sh
python3 apps/product-demos/scripts/production-session.py create --revision FULL_COMMIT_SHA
python3 apps/product-demos/scripts/production-session.py prepare /absolute/session
python3 apps/product-demos/scripts/production-session.py start /absolute/session --dependency-image sha256:IMAGE_ID
python3 apps/product-demos/scripts/production-session.py capture /absolute/session --scene apps/product-demos/scenes/personalization-and-workspace.json
```

Creation prints the session path. Capture prints the session status; the take
path is in `artifacts/take-*/receipt.json`. Select a **passed** receipt.
The API loader initializes synthetic content, reuses only an exactly matching
synthetic project and creates a new thread per take. See the
[session runbook](production-sessions.md) for ownership, interruption and capacity.

## Prepare, preview and render

The pinned production worktree needs Studio's original npm lock dependencies.
Install with `npm --prefix /session/source/apps/product-demos ci --offline --no-audit --no-fund`.
Warm its default Remotion browser cache from an authentic cache of the same
pinned package, using `production-render.mjs warm-browser --cache /absolute/cache`.
The tool verifies the expected default executable and never overwrites a
different existing cache. No recording browser is substituted.

```sh
node apps/product-demos/scripts/production-render.mjs prepare --recipe apps/product-demos/productions/personalization-loop.json --take main=/absolute/session/artifacts/take-ID --output .scratch/new-production
node apps/product-demos/scripts/production-render.mjs validate --packet .scratch/new-production
node apps/product-demos/scripts/production-studio.cjs .scratch/new-production 5183
```

The output directory must be fresh, inside this checkout and Git-ignored. Multiple
`--take alias=/path` bindings are supported. Preparation verifies successful
receipts, checksums, actual stream geometry and source length; it copies only
the referenced original media plus provenance and the editorial recipe.

Studio runs loopback-only with `--no-open`; open
`http://127.0.0.1:5183/CodexifyPersonalizationLoop` when ready to preview.
CLI input props select the packet; timing comes from the manifest and is not a
source-editable JSX clip timeline. Existing Studio authoring remains available.
Stop this foreground Studio with Ctrl-C. Its ownership record is
`studio-owner.json` in the packet if an interrupted launch needs inspection.

```sh
node apps/product-demos/scripts/production-render.mjs render --packet .scratch/new-production --name reference.mp4
node apps/product-demos/scripts/production-render.mjs render --packet .scratch/new-production --name selected.mp4 --frames 0-59
```

Rendering uses Remotion's bundled browser and local assets, with external HTTP/
fetch denied in Node and Chromium. Missing caches/assets fail instead of being
downloaded or replaced. Each render has a receipt recording its range, geometry,
fps, input digest, browser fingerprint, network observations and output hash.
Review renders make no licensing or publication determination.

## Inspect, reconstruct and retire

Check output with ffprobe for decoded frame count, geometry, fps and duration.
Decode stable holds, transition midpoints and both sides of the loop boundary;
inspect text and provider status. A dissolve is editorial footage treatment,
not a claimed product animation. Lossy encoding can introduce boundary noise.

Keep `public/`, `inputs/`, `packet.json`, `props.json` and receipts together.
Preserve the pinned source commit, locks, scene/fixture bytes, operator
instructions and authentic toolchain references/cache before removing a
worktree. In another disposable checkout of that commit, install the locked
dependencies offline, restore the bundled-browser cache, and render the same
packet with a fresh output name. Compare hashes and decoded frames. No running
frontend or database is required for this retained-asset reconstruction.

The S5 packet also retains an authentic installed Studio dependency archive and
the separate bundled-browser cache. Verify their recorded hashes before restoring
them into an empty Studio `node_modules` directory; extract with Python's
`tarfile` data filter, then use `warm-browser` with the retained cache. This
allows offline replay without relying on a surviving session or npm registry.
The archive is bound to its recorded platform/toolchain, not a cross-platform
substitute. Hydrate authentic root LFS build inputs as needed; if hydration
causes the documented zero-content executable-mode delta, apply only the
existing narrowly checked correction before proceeding with a clean worktree.

```sh
python3 apps/product-demos/scripts/production-session.py retain /absolute/session --mode all
python3 apps/product-demos/scripts/production-session.py retire /absolute/session --remove-source
```

The manifest owns only its recorded resources. Wrong identity, edits or unknown
resources stop retirement for inspection. Keep packets/media outside Git;
`checkpoints` retention explicitly discards WebM/MP4 with hash records.
Instructions, fixtures, scene/production recipes and tooling remain tracked
independently of disposable sessions.

`retain` leaves its packet inside the session directory. Before retiring an
invoking checkout or deleting a session directory, copy the complete selected
packet, original referenced captures, pinned source bundles, locks and authentic
toolchain inputs into an operator-owned archive **outside every Git worktree**.
Keep its relative layout and SHA-256 inventory. Verify the destination bytes and
run `production-render.mjs validate --packet /absolute/archive/reference` from
the integrated repository; a successful render there checks retained-asset replay.
An ignored directory inside a worktree is temporary storage, not durable custody.
The accepted reference packet's verified custody and mainline validation are
recorded in the [integration receipt](deterministic-production-integration.md).
Local filesystem custody does not imply an off-device backup.

The accepted campaign proves editorial reconstruction from retained genuine
captures. It does not prove pixel-identical fresh application recapture,
account-backed synchronization, production-bundle qualification or inference
availability. Merge still requires operator approval; publication/deployment
remain separately unauthorized.
