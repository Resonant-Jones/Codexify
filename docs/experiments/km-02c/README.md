# KM-02C · Clear glass and readability

**Clear glass material ready for operator evaluation. Release remains HOLD.**

Branch `experiment/km-02-personal-materials` continues directly from
[KM-02B at 9f0ab76c983379ba7801ced0b2289e80ab986f19](https://github.com/Resonant-Jones/Codexify/commit/9f0ab76c983379ba7801ced0b2289e80ab986f19).
The [lab guide](../../../frontend/src/dev/kinetic-materials/README.md) lists
all controls, installation prerequisites and the limits for local images.

## Evaluate

From the prepared checkout, identify the evidence commit and start Vite.

```sh
git log -1 --format='%H %s' -- docs/experiments/km-02c/README.md
pnpm --dir frontend/src exec vite --config dev/kinetic-materials/vite.config.ts
```

Use [loopback port 4176](http://127.0.0.1:4176/) on the serving computer
or its personal Cloud forward. Choose **Workspace** (**All** on small
screens), **Crystal Clear** and **Interference**. Try **Light** and **Dark**
with **Content** off, then on. To compare a personal image, use **Import
image** or drop a still PNG, JPEG or WebP onto the lab. Nothing is saved
between sessions. The evidence below uses synthetic files only.

## What colors the glass

The shared optical renderer, projection, shadows and geometry are unchanged.
[Material definitions](../../../frontend/src/dev/kinetic-materials/material.ts)
and [specimen composition](../../../frontend/src/dev/kinetic-materials/Specimen.tsx)
pass two independent layers to the lab styles.

| Layer | Operator control | Behavior |
| --- | --- | --- |
| Glass tint | Tint character and Tint opacity, 0–100% in 1% steps | One pigment over the rendered glass, under the content. Graphite smoke is RGB (32, 39, 53), White frost is (255, 255, 255) and Warm tint is (255, 210, 161). Neutral / clear has no pigment at any setting. Zero is transparent for every choice. |
| Contrast behind content | Backing, 0–100% in 1% steps | The feathered composer backing uses the chosen center opacity. Light uses white behind dark ink. Dark uses RGB (14, 18, 32) behind white ink. Hiding content suspends the backing while retaining the setting. |
| Interaction | Live or simulated state | Keyboard rings, selection checks, hover, pressed and disabled cues are drawn separately. Focus adds a contrasting ring outside the composer field. |

At backing fraction `b`, label shadows, the dock's brand plate and icon halos
use strength `min(1, b / 0.66)`. The compact radial wash peaks at
`b × 0.60 / 0.66`. All vanish at zero. The CSS fallback has a fine rim
and uses the same strength for up to 12 px of blur. In KM-02C, hiding
content also hides this fallback blur. The reference pane keeps its original
material. Explicit solid surfaces and the system transparency override
remain opaque.

**Crystal Clear** starts at zero pigment, backing, dispersion and shadow.
Bend is 20 px, Shoulder 48 px, Falloff 1.8×, Radius 24 px, Light angle 310°
and Intensity 95%. Elevation is 12 px and Softness 32 px, ready for a
nonzero shadow. Both tilt axes start level. The default and Reset remain
**Balanced**.

## Rendered comparisons

These are losslessly encoded browser captures. The runner checks the decoded
RGB bytes of every WebP against its source screenshot. Stage crops retain
device pixels. Full-page views use CSS resolution. No diagnostic style is
active in the saved views.

| WebGL 2 workspace | Dark polarity | Light polarity |
| --- | --- | --- |
| Black PNG | [White ink](captures/black-dark.webp) | [Low contrast](captures/black-light.webp) |
| White PNG | [White on white](captures/white-dark.webp) | [Dark ink](captures/white-light.webp) |
| Interference | [Clear, white ink](captures/detail-dark.webp) | [Clear, dark ink](captures/detail-light.webp) |

Compare the dark Interference view with [35% warm tint alone](captures/tint.webp),
[100% backing alone](captures/backing.webp) and [the inherited Balanced preset](captures/balanced.webp).
The [state sheet](captures/states.webp) shows six simulated states. The
[narrow view](captures/narrow.webp) uses a synthetic portrait import.

Separate paths include [the emulated reduced-transparency override](captures/reduced.webp)
and [Chromium launched with WebGL disabled](captures/fallback.webp).

**Visual observations.** On black, a bright shoulder remains visible
toward the upper right. White highlights disappear against solid white.
On Interference, stripes bend through the edges and continue undisturbed
through the center. Busy stripes compete with letter strokes. Raising the
backing restores separation at the cost of detail behind the labels.

**Legibility limits.** The white-on-white frame is intentionally almost
blank. Excluding 48 device pixels around the outside of that capture, all
1,173,200 pixels were RGB (255, 255, 255). The nominal contrast of white
ink on white is 1:1. For Light ink (#111323) on black it is about 1.14:1.
The opposite combinations are 21:1 and about 18.40:1. These are sRGB
relative-luminance calculations for uniform backgrounds. They do not
characterize a moving highlight, antialiased text or an arbitrary wallpaper.
The lab warns at zero backing and leaves the operator's selection intact.

## Measured browser checks

[qualify.py](qualify.py) launches a temporary loopback server for the isolated
build and runs two headless Chromium processes. It reuses the [KM-02A
fixtures](../km-02/qualify.py) and [KM-02B optical probes](../km-02b/qualify.py)
read-only. The normal run checks the current build without writing captures.
Use the second command to refresh the 13 synthetic WebPs.

```sh
pnpm --dir frontend/src exec vite build --config dev/kinetic-materials/vite.config.ts
python3 -B docs/experiments/km-02c/qualify.py
python3 -Bu docs/experiments/km-02c/qualify.py --capture
```

Cloud used Debian GNU/Linux 13 x86-64, Chromium 156.0.8078.79, Python
3.12.14, Playwright 1.62.0 and Pillow 13.0.0 with WebP support.
Chromium reported Liberation Sans in the specimen and DejaVu Sans Mono
for slider values. The WebGL 2 context used ANGLE over Vulkan 1.3 on
**software SwiftShader (Subzero)**. The second launch used
`--disable-webgl`. Both used reduced motion.

### Zero-layer test

Each renderer ran 60 cases covering all five specimens, black and white
imported PNGs, Interference, Light and Dark, and 1366 × 768 and 390 × 844
CSS px. The workspace counts as six lenses in each case.

| Path | Device scale | Surface observations | Solid-background core pixels | Largest channel error |
| --- | ---: | ---: | ---: | ---: |
| WebGL 2 | 2 | 156 | 1,629,344 | 0/255 |
| CSS fallback | 1 | 156 | 400,720 | 0/255 |

The core rectangle is inset from each edge by 36% of the lens height,
beyond the 48/152 shoulder. Every core pixel on black and white matched
the imported color. The WebGL probes also checked transparent shader centers
before CSS composition. The whole stage matched across polarities with content
hidden, including the patterned background.

A separate diagnostic left the foreground mounted and made only the ink
transparent with a temporary test stylesheet. It left the CSS backgrounds,
shadows, filters and pseudo-elements in place. Each resulting stage matched
its **Content off** counterpart. The runner removed the test stylesheet
after each comparison. This check isolates the material and readability
layers from foreground ink. Hover, focus and selection have dedicated tests.

### Optical independence

With content hidden over Interference, the runner toggled Bend and Intensity
against a flat image at the same coordinates. The ranges show the **peak
absolute channel difference** per lens across all six lenses, in 8-bit values.

| WebGL workspace | Bend alone | Light alone | Both | Core difference |
| --- | ---: | ---: | ---: | ---: |
| 1366 × 768 | 188–240 | 124–169 | 202–240 | 0 |
| 390 × 844 | 180–240 | 135–175 | 199–240 | 0 |

Each lens changed independently of a tint fill. Adding dispersion and shadow
also changed the frame. Removing them returned the same pixels. A solid color
has no detail to displace, so the patterned trial supplies the refraction proof.

- In both renderers every tint at zero matched Neutral exactly. At 100%,
  all six cores matched the selected RGB or remained clear for Neutral.
  A 35% warm tint stayed identical across polarities with content hidden.
  At 100% backing the composer's core matched the chosen contrast paper,
  and the compact control centers changed. The original comparison pane
  retained identical pixels after changing tint and backing.
- Tint and backing changes produced no additional experimental texture
  uploads or draw calls. Hit rectangles and fonts were stationary. Full-page
  capture dispatches a Chromium resize, so the runner takes full-page
  pictures outside the counter comparison. It does not suppress resize events.
- The file tests covered keyboard import, drop, placement and reset, invalid
  and oversized files, nine successive replacements, context loss and
  restoration. All 1,152 Lab and 240 reference readbacks passed across
  JPEG, PNG and WebP layouts, with maximum channel error 3/255.
  The isolated build generated only loopback GETs for static assets and
  the fixed reference entry. No uploads, external HTTP requests, WebSocket
  connections, beacons, downloads, Web Storage writes or IndexedDB opens
  were observed. Vite separately uses a live-reload connection.
- The runner exercised hover, mouse-down, selection, Space and visible
  keyboard focus. Forward and reverse Tab traversal with an import reached
  62 Lab and 74 Compare controls at 1366 × 768 and 960 × 660, and 60 and
  70 respectively at 390 × 844 and 320 × 680. The system preference was
  emulated. It removed the canvases, disabled the tint, backing and
  rendering controls and restored the previous zero settings when cleared.

### Frozen presets

The [baseline table](baseline.tsv) records SHA-256 over decoded RGB bytes
from the KM-02B workspace stage at device scale 2 on Interference with
content visible. All 36 renders matched on KM-02C, spanning nine presets,
both themes and both primary viewport sizes. This comparison is specific to
the renderer, fonts and dimensions above.

| KM-02B preset | Graphite opacity in KM-02C | Backing |
| --- | ---: | ---: |
| Balanced, Prismatic | 32% | 66% |
| Smoked | 79% | 66% |
| Tilt study | 15% | 66% |
| Clear lens, Flat control, Bend only, Dispersion only, Light only | 0% | 66% |

To independently reproduce the table, use a separate clean checkout at
the pinned KM-02B commit. Run its isolated build from that root, then
invoke this revision's `qualify.py` by absolute path with `--baseline`.
It prints the TSV and checks the predecessor revision and lab diff.
The candidate run reads the existing hashes. It never refreshes them.

## Repository validation

Commands ran from the repository root on Node 20.20.2, pnpm 10.18.2 and
Vite 7.3.1 with `CI=true`. The checkout contained the 11,456-byte
Generative UI corpus. Its SHA-256 matched the Git LFS object
`29e5bc381aa3bb130f2f7b670b52d20e65dfc3e2c8844c73e171982e01b1d17c`.
No validation exception was used.

| Command | Observed result |
| --- | --- |
| `pnpm --dir frontend/src test run tests/kinetic-materials.test.tsx` | Passed 34/34 |
| `pnpm --dir frontend/src exec vite build --config dev/kinetic-materials/vite.config.ts` | Passed. The three isolated files matched the ones used for browser qualification |
| `pnpm --dir frontend/src exec eslint tests/kinetic-materials.test.tsx` | Passed. A separate TypeScript check with no emit passed on all 13 lab and test entry files |
| `python3 -Bu docs/experiments/km-02c/qualify.py --capture` | Passed both browser paths and saved 13 synthetic captures |
| `pnpm test` with `VITEST_MAX_WORKERS=2` | Passed 2,832 frontend tests and 84 extension tests. The existing duplicate alias in `test/thread_documents_rehydration.test.tsx` was skipped. All 77 tests in `GenerativeUI.test.tsx` passed |
| `pnpm build` | Passed on the pinned predecessor and the candidate |
| `git diff --check` and `git diff --cached --check` | Passed |

A separate Chromium check against the running Vite server used a synthetic
portrait in Contain and Compare. Tab and Shift+Tab returned to the composer
field with a 2 px ink outline over a 6 px contrasting outer shadow in both
polarities. End set tint opacity to 100% while a single right arrow set
backing to 1%. Both values survived a view and polarity change. Reset
returned to Balanced and removed the import.

### Production output

The pre-edit KM-02B and final KM-02C production builds used the same Cloud
checkout path, environment, dependencies and available assets. All 32
paths and SHA-256 file hashes in `frontend/src/dist` matched. The SHA-256
of each sorted manifest was
`2870b6f294d8749d85ff98fe36313c9c641be3a08986ff7a32bd92a32954f1cc`.
To reproduce the digest after each build, run

```sh
find frontend/src/dist -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum
```

Both builds warned about stale Browserslist data, a duplicate JSX
`style` attribute in SettingsPanelDock and large chunks. Fourteen
unrelated PNGs were Git LFS pointers in both outputs. The comparison
establishes byte equality for this checkout. Those production images
remain unqualified.

### Scope and limits

The experiment changed only the lab, its test and this evidence directory.
The production rendering path, appearance preferences, ADRs and earlier
evidence remain untouched. No integration, deployment or release change
is part of this result.

The browser checks used synthetic input, a software renderer and emulated
viewports. They do not qualify hardware GPUs, physical devices, Firefox,
WebKit, the native file dialog, system settings outside emulation or
assistive technologies. Keyboard and contrast observations are specific
to the tested cases. No general accessibility or readability claim follows.
The CSS path has no optical displacement or directional shader lighting.
