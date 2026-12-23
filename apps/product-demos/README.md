# Codexify Showcase Studio

A standalone local Remotion authoring workspace preserving the recovered Codexify scenes and adding capture-only production. Studio composition reads local media; the separate, explicitly invoked production-session tooling launches an isolated actual frontend with authenticated synthetic state. See the [operator runbook](docs/production-operator.md) for that lifecycle.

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

To recover the tool, use the integrated `apps/product-demos/` directory at the selected committed revision, run `npm ci` again, and launch from this directory. Keep optional media in a separate private backup. A native-arm64 macOS setup was tested; other operating systems were not qualified. If upgrading Remotion, recheck the loopback bind as well as composition discovery and rendering.

## Homepage product showcase (private draft)

The 45-second `CodexifyHomepageShowcase` uses a separate warm onyx/amber stage
and seven independently timed scenes: desktop/mobile opening, Guardian,
Feed, project context, Lenses, Scout, and the closing product view.
The original two compositions are unchanged.

The `Homepage-Assets` folder exposes six reusable outputs:

| ID | Format |
| --- | --- |
| `CodexifyGuardianFeature` | 7s |
| `CodexifyFeedFeature` | 8s |
| `CodexifyPersonalizationFeature` | 6s |
| `CodexifyHeroPoster` | Still |
| `CodexifyDesktopPoster` | Still |
| `CodexifyMobilePoster` | Still |

All outputs are 1920×1080; video runs at 30 fps, silent. In the Studio,
select the named scene or composition. Captions and timing are authored in
`src/compositions/CodexifyHomepageShowcase.tsx`.

### Private capture intake

Copy original screenshots into the ignored directory
`public/demo/codexify/homepage/`. Use these exact filenames:

| File | Required for |
| --- | --- |
| `guardian-desktop.png` | Opening, conversation, closing |
| `scout-mobile.png` | Opening, mobility, closing |
| `feed-desktop.png` | Feed |
| `guardian-project.png` | Working context |
| `lenses-desktop.png` | Personalization |
| `library-desktop.png` | Website explorer |
| `spaces-desktop.png` | Optional website explorer follow-up |

`guardian-archive.jpg` is an optional, explicitly marked archival fallback
for private layout review. It is not a substitute for the new capture.
Missing images display an honest, named placeholder in the draft only.
The `approvedForPublication` prop defaults to false; every draft is marked
PRIVATE DRAFT. Setting it true is an explicit operator attestation that every
capture has been reviewed and approved for public use. The full composition
then refuses to render if any of its five required originals are absent.
This flag is not an automated privacy review. Never set it true just to remove
the draft mark. Review the frame content and the product availability
language separately before publication.

### Private QA commands

Run from this package in a normal macOS Terminal if the coding harness
cannot bind the Studio port or launch bundled Chromium:

```sh
npm run typecheck
npm run compositions
npm run dev
```

Open http://127.0.0.1:5181/CodexifyHomepageShowcase.
In another Terminal, render representative draft frames and the requested
short smoke clip (no approval prop needed):

```sh
npx remotion still src/index.ts CodexifyHeroPoster out/homepage-hero-draft.png
npx remotion still src/index.ts CodexifyDesktopPoster out/homepage-desktop-draft.png
npx remotion still src/index.ts CodexifyMobilePoster out/homepage-mobile-draft.png
npm run render -- CodexifyHomepageShowcase out/homepage-smoke-draft.mp4 --frames=0-59 --is-production=false
npm run render -- CodexifyHomepageShowcase out/homepage-scenes-draft --frames=90,240,480,720,900,1080,1260 --image-format=png --is-production=false
```

After visual review and approval, pass
`--props='{"approvedForPublication":true}'` to the full video,
poster and feature render commands. Omit that flag for private review
renders. Do not publish drafts, screenshots, or render outputs.

### Capture custody and review

Supplied WebP originals are preserved in ignored `out/source-originals/`.
The PNG working copies in `public/demo/codexify/homepage/` decode those
files without resampling. The Scout working copy has its personalized
name removed, with the original kept separately. Its greeting reads
“Let’s get back to work.” Guardian, Feed, Scout and Lenses are available
for private review. The project-with-documents capture and Library are
still needed, and Spaces remains optional. Feed includes visible thread
and document titles that require review before public use.

Render the 45-second walkthrough and standalone feature clips in private
review mode using `npm run render -- <composition-id> out/<filename>.mp4
--is-production=false`. The three poster stills and seven representative
frames can be rendered with the commands above. All render outputs and
capture originals are ignored by Git.

### Website integration handoff

The website implementation is in the existing local
`codexify-space-product-review` checkout of Resonant-Jones/Codexify.Space,
based on `77551058fa782c28a7ed687fc142eea2e3e8b90e`. At that baseline,
the root page renders a different product-first landing page and
`/codexify` redirects to `/`. The Onyx and Ember component has been wired
into the root for a private development review, preserving the current
homepage until the reviewed showcase is activated.

The preview uses the ignored `public/home/showcase-draft/` folder in the
marketing checkout. From that checkout, run:

```sh
CODEXIFY_SHOWCASE_REVIEW=1 npm run dev -- --hostname 127.0.0.1 --port 5182
```

Open http://127.0.0.1:5182/. Draft media includes the neutral Scout
capture, Guardian, Feed, Lenses, the poster and the silent walkthrough.
Missing screenshots are labeled. The preview uses static WebP files and
an MP4 with native controls, independent of the Studio process.

After all public captures have been reviewed, populate
`public/home/showcase/` with Guardian desktop, Scout mobile, Feed, project,
Library and Lens WebPs plus `hero-poster.webp` and `homepage-showcase.mp4`.
A Spaces capture is optional. The `CODEXIFY_SHOWCASE_APPROVED=1` build
setting activates the new homepage only when all required media exists.
Review and regenerate the publication renders without the draft mark;
never copy placeholder renders into the approved path. No publication,
push, merge or deployment is authorized by this handoff.

## Deterministic production sessions

The [session runbook](docs/production-sessions.md) provisions disposable,
revision-pinned instances of the actual frontend with synthetic content.
See the [S2/S3 evidence receipt](docs/deterministic-production-s2-s3.md) for
observed behavior and limits. Session state and media stay outside Git.
The [scene instructions](docs/production-scenes.md) cover declarative appearance
and Workspace actions, continuous recording and settled checkpoints.
The [operator runbook](docs/production-operator.md) covers capture-only Remotion
packets, Studio preview, offline rendering, reconstruction and retirement.
The [S4/S5 evidence](docs/deterministic-production-s4-s5.md) records the rendered
reference, retained-asset reconstruction and proposed mainline scope.

The [mainline integration receipt](docs/deterministic-production-integration.md)
records source lineage, archive custody, reconciled validation and the review gate.
