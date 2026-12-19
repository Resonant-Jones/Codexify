# Codexify Showcase Studio

A standalone Remotion workspace for two existing Codexify demos. It does not start Codexify, load its credentials, connect to its database, or capture a live app.

## Start from a clean checkout

Use Node.js 22+ and npm. The first install needs registry access; Remotion's first CLI composition check or render may download its compatible Chromium.

```sh
cd apps/product-demos
npm ci
npx tsc --noEmit
npx remotion compositions
npm run dev
```

Open http://127.0.0.1:5181 and choose a composition in the sidebar. Ctrl+C stops the Studio. Use the loopback URL even if Remotion prints a Network URL. The Studio listens on loopback only; stop the process using port 5181 if it is occupied rather than exposing Studio on a different interface. From the repository root, `./apps/product-demos/scripts/launch.sh` launches the same server after installation.

| Composition ID | Duration | Format |
| --- | --- | --- |
| `CodexifyInterfaceCloseups` | 60 seconds (1,800 frames) | 1920×1080, 30 fps |
| `CodexifyPersonalizedPresentation` | 100 seconds (3,000 frames) | 1920×1080, 30 fps |

## Author a new composition

1. Put the scene component in `src/compositions/`. Use Remotion's frame hooks and sequences for animation; do not import production app components or call live services.
2. In `src/Root.tsx`, import the component and add one `<Composition>` with a unique ID, `component`, `durationInFrames`, `fps`, `width`, and `height`. Keep the ID stable so render commands keep working.
3. Keep media for that scene in its own directory under `public/`. Use `staticFile("my-scene/asset.png")` for a required file or use the recovered scenes' file-inventory approach for optional assets and fallbacks. Leave sensitive inputs untracked.
4. Run `npm run dev`, select the new ID in the sidebar, and scrub the timeline to preview. Run `npx remotion compositions` to confirm registration, then `npm run render -- NewCompositionId out/new-composition.mp4`.

The package and lockfile are the durable authoring environment. The scenes are reusable storytelling assets registered by it. The Showcase Studio skill is optional discovery and launch convenience; you do not need it to author, preview, or render.

## Render

Run from this package:

```sh
mkdir -p out
npm run render -- CodexifyInterfaceCloseups out/interface-closeups.mp4
npm run render -- CodexifyPersonalizedPresentation out/personalized.mp4
# Optional short smoke render:
npm run render -- CodexifyInterfaceCloseups out/smoke.mp4 --frames=0-59
```

The render script uses `src/index.ts`; a Codexify checkout is not needed outside this package's files. Outputs and dependency directories are ignored.

## Optional local captures

No captured workspace data or screenshots are required. Each composition has its own built-in fallback panels. If you choose to add screenshots, use only scrubbed media in this package's ignored `public/demo/codexify/` directory:

- Interface Closeups: `dashboard.png`, `guardian.png`, `workspace.png`, `persona-studio.png`, and `documents.png`.
- Personalized Presentation: subdirectory `personalized/`, with `wallpaper.png`, `appearance.png`, `persona.png`, `imports.png`, and `thread.png`.

Preview and render can include whatever local files you put in `public/`. Keep this Studio private and review generated videos before sharing. Do not force-add those files to Git.

## Recovery and provenance

- `fa41a3acb`: original Personalized Presentation composition and [handoff](docs/PersonalizedPresentation-handoff.md).
- `61eed2000`: original Interface Closeups composition and [handoff](docs/InterfaceCloseups-handoff.md).
- Both compositions were copied from those exact Git snapshots. Their shot maps and scene designs are preserved. Package-local copies adapt optional media lookup to Remotion's public-file inventory so missing images take the existing fallback path.
- The original authoring app was not found. Package files, entrypoint, registration, launcher, local-server restriction, and configuration were reconstructed here. The sources outside this package were not changed.

To recover the tool, check out this branch, run `npm ci` again, and launch from this directory. Keep optional media in a separate private backup. A native-arm64 macOS setup was tested; other operating systems were not qualified. If upgrading Remotion, recheck the loopback bind as well as composition discovery and rendering.
