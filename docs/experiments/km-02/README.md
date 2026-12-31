# KM-02A · Personal wallpapers

**Ready for operator evaluation · Release HOLD**

The successor branch is `experiment/km-02-personal-materials`. Its parent is
[the frozen KM-01 receipt](https://github.com/Resonant-Jones/Codexify/commit/5dd71ec163a734d14ab58568b4ccf7675e72172c).
The last KM-01 implementation is
[49802f3](https://github.com/Resonant-Jones/Codexify/commit/49802f376024ccfb7dfe773df2caf345fbc164f4).
KM-01 remains on `experiment/km-01-kinetic-materials`. This standard-lane
experiment changes only the standalone lab, its test and this evidence directory.
No change to the production reference, architecture, release posture or RES-272.
Operator judgment remains open.

## Run the experiment

From the repository root on the successor branch, use the prepared frontend
dependencies. The [lab guide](../../../frontend/src/dev/kinetic-materials/README.md)
covers fresh checkouts, controls, limits and presets.

```sh
git log -1 --format='%H %s' -- docs/experiments/km-02/README.md
pnpm --dir frontend/src exec vite --config dev/kinetic-materials/vite.config.ts
```

Open [the loopback lab](http://127.0.0.1:4176/) on the machine running Vite,
or use the private Cloud forward to port 4176. No backend is needed.
Use **Import image** or drop one still PNG, JPEG or WebP. Select **Compare**,
turn off **Text**, and use **Bend only** to follow a distinctive line across
the glass. Switch between **Cover** and **Contain**, try both ends of each
position slider, then use **Reset position**. Only a cropped or padded axis
moves. Turn **Text** on to check the same draft over the selected detail.

**Replace** starts a new image centered at Cover. A rejected file preserves
the current selection and position. **Remove** releases the custom image and
returns to the last calibration scene. **Reset** restores the full KM-01
fixture, including Dusk, Balanced, Dark and the original sample text.

## Rendered evidence

These are direct Chromium JPEG captures of synthetic inputs. The two narrow
images crop to the stage using the browser's element screenshot. Desktop
images include controls below the fold. No personal files were used.

| Capture | Renderer and setup |
| --- | --- |
| [Landscape JPEG](captures/landscape-cover.jpg) | WebGL 2, Lab, Cover, 80% horizontal and 25% vertical |
| [Portrait PNG](captures/portrait-contain.jpg) | WebGL 2, Lab, Contain at 70% horizontal |
| [Square WebP](captures/square-compare.jpg) | WebGL 2, Original left and Lab right, Cover at 25% vertical |
| [Narrow Cover](captures/narrow-cover.jpg) | WebGL 2, Lab, landscape at 80% horizontal |
| [Narrow Contain](captures/narrow-contain.jpg) | WebGL 2, stacked Compare, landscape at 80% vertical |
| [Recovery](captures/invalid.jpg) | WebGL 2, oversized header rejected with the previous square image still selected |
| [Reduced transparency](captures/reduced.jpg) | System preference emulated, both panes solid, both canvases absent |
| [CSS fallback](captures/css-fallback.jpg) | Chromium launched with WebGL disabled, Automatic selected, portrait and editable text |

**Visual observations.** In the square comparison the sun, vertical marker
and horizontal guide occupy corresponding positions on both sides. The
reference softens the ridge beneath the text. The Lab sample leaves more
detail visible in the center. In the narrow comparison, slate padding is
visible on the same sides in both panes. These observations describe the
captures and do not establish readability for an operator's photo.

## Reproduce the browser checks

Cloud ran Debian GNU/Linux 13, Python 3.12, Playwright 1.62.0, Pillow 13.0.0
with WebP support and headless Chromium 156.0.8078.79. WebGL 2 reported ANGLE
over Vulkan 1.3.0 on SwiftShader (Subzero), a software renderer. WebGL tests
used device scale factor 2. A second launch used `--disable-webgl` and scale
factor 1. Both used reduced motion.

Build the isolated entry first. The [browser checks](qualify.py) start a
temporary loopback server for that build. The first command leaves the
screenshots unchanged. Use the second only to regenerate the eight images
from the synthetic fixtures.

```sh
python3 docs/experiments/km-02/qualify.py
python3 docs/experiments/km-02/qualify.py --capture
```

## Measurements and checks

- The 72 layouts combine **1440 × 720 JPEG**, **720 × 1200 PNG** and
  **960 × 960 WebP**, Lab and Compare, 1366 × 768 and 390 × 844 CSS pixels,
  both fits and (0%, 100%), (50%, 50%), (100%, 0%) position pairs.
  Each run resizes the same page and changes views with the import active.
- A synthetic gradient encodes source coordinates in red and green. The
  checker calculates the expected fit, origin and bend independently of
  the lab. With Text off and Bend only it reads four displaced edge pixels
  about 6 CSS px into the Lab pane, and four edges plus the center of each
  Original pane using that shader's opacity and highlight. All **468**
  RGBA comparisons passed. The largest absolute per-channel error was
  **2/255** against a **6/255** tolerance. All 72 Lab center pixels were
  transparent. A separate 430 samples of the rendered CSS background
  below the panes passed the same tolerance, excluding points within
  2 px of an image boundary.
- A further 72 readbacks checked a JPEG rotated by EXIF orientation 6, a
  progressive JPEG, a lossless WebP and an extended WebP. Animated PNG
  and WebP were rejected. These checks used encoded synthetic files.
- Changing fit and position left the recorded bounding boxes, transforms
  and fonts for the pane and controls unchanged. It preserved the draft
  and Tilt study preset and caused no new Lab texture uploads.
  Position reset returned both values to 50%. All four calibration scenes
  rendered after removal. The original 13 material sliders and nine preset
  choices were present before import.
- Tab and Enter opened Import. Space opened Replace. Playwright supplied
  synthetic files to the native chooser event. Drag and drop used browser
  `File`, `DataTransfer` and drag events on the stage. Forward and reverse
  Tab traversed 41 enabled controls in Lab and 44 in Compare at 1366 × 768,
  390 × 844, 320 × 680 and 960 × 660. Focus visibility and center hit
  testing were checked at each step. The OS dialog itself was not automated.
- A live reduced-transparency override removed the canvases in both panes.
  Clearing it restored WebGL. Induced context loss in Lab switched to CSS,
  accepted a replacement image and recovered WebGL on restore. The separate
  disabled-WebGL run retained editable text and positioning and recorded
  no optical draws. The explicit No WebGL choice was also exercised.

## Privacy and resource checks

The lab uses one browser object URL for the original file. It reads the
header before decoding and rechecks decoded dimensions. Limits are 20 MiB,
8192 px per side and 16,777,216 pixels total. It rejects files outside those
limits without downsampling the original. The Lab texture uses the source
image, with CSS fallback if the context cannot fit it. Both optical
backing stores and the temporary Original crop are capped at twice the
viewport's CSS pixel density. The same fit and origin feed the visible
background, the Lab shader and the viewport-sized PNG supplied to the
unchanged reference. The latter can briefly redraw while a new crop encodes.

- After nine consecutive replacements in Compare, the browser reported
  one live texture per pane and two active URLs (source and Original crop).
  Lab alone retained one URL. Remove and global Reset returned the live URL
  count to zero. The test counts WebGL calls and URL ownership. It does
  not measure driver memory or the browser's garbage collection.
- Truncated PNG data, unrecognized bytes, a 20 MiB + 1 byte file and an
  8193 px header produced recoverable errors. The earlier scene, URL and
  position were retained. Unit tests also cover pixel area, multiple files,
  pending decode cancellation, URL disposal and restoring the prior scene.
- The isolated build made only loopback GETs for static assets and the fixed
  reference entry (42 GETs on the WebGL run and 6 on the CSS run).
  No file selection caused an HTTP request. No third-party
  requests, downloads, WebSockets, beacons, Web Storage writes or IndexedDB
  opens were observed. The input was cleared after selection. The synthetic
  filename was absent from page markup and console output. Source inspection
  found no upload, telemetry, account, preference or filesystem write path
  for the image. The Vite development server separately uses a loopback
  connection for live reload. Browser caches and OS internals were not audited.
- A separate Chromium smoke check on the running Vite entry at 1280 × 880
  exercised Import, Contain at 12% horizontal, Compare, Remove and Reset.
  Both frames showed the same CSS placement and the status was WebGL 2.
  Only same-origin HTTP GETs were observed.

## Repository validation

Cloud ran these commands from the repository root with `CI=true`, Node
20.20.2, pnpm 10.18.2 and Vite 7.3.1.

| Command | Result |
| --- | --- |
| `pnpm --dir frontend/src test run tests/kinetic-materials.test.tsx` | 23 passed |
| `pnpm --dir frontend/src exec vite build --config dev/kinetic-materials/vite.config.ts` | Passed, separate lab dist |
| `pnpm test` | 2,821 frontend tests passed, one existing skip in `thread_documents_rehydration.test.tsx`. All 84 extension tests passed |
| `pnpm build` | Passed before and after the changes |
| `git diff --check` and `git diff --cached --check` | Passed |
| `pnpm --dir frontend/src exec eslint tests/kinetic-materials.test.tsx` | Passed |

A scoped no-emit TypeScript compiler check over 11 lab and test entry files
also passed. The canonical Generative UI corpus was already present in
Cloud at 11,456 bytes with SHA-256
`29e5bc381aa3bb130f2f7b670b52d20e65dfc3e2c8844c73e171982e01b1d17c`.
All 77 Generative UI tests passed. No fixture retrieval or exception was used.

### Production identity

Both builds used the same checkout, dependency tree, working directory,
environment and command. The first ran on the pinned parent before edits.
For each build, the sorted list of every path and SHA-256 in
`frontend/src/dist` was compared in memory. **32 of 32 matched**, including
the web manifest and service worker. The digest of the newline-terminated
manifest was identical in both runs.

```sh
find frontend/src/dist -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum
# 2870b6f294d8749d85ff98fe36313c9c641be3a08986ff7a32bd92a32954f1cc
```

Both builds emitted the existing duplicate `style` warning in
`SettingsPanelDock.tsx`, stale browser data notice and large chunk warning.
Fourteen unrelated production PNGs were LFS pointers in both outputs.
The comparison establishes byte identity for this checkout only. It does
not qualify production packaging, hardware GPUs, mobile devices, other
browsers, assistive technologies, all image profiles or release readiness.
