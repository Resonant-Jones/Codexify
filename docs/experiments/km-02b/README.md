# KM-02B · Multi-surface material evaluation

**Ready for operator evaluation · Release HOLD**

This experiment continues `experiment/km-02-personal-materials` directly
from [KM-02A at f2a285a](https://github.com/Resonant-Jones/Codexify/commit/f2a285af01a31980648a2ec23b1c827cfdc2c47a).
The [KM-02A receipt](../km-02/README.md) and its images remain unchanged.
Only the isolated lab, its test and this evidence directory changed. No new
production contract, route, material preference, navigation or deployment.

## Run

From the prepared repository root on that branch, identify the evidence commit
and start the loopback lab.

```sh
git log -1 --format='%H %s' -- docs/experiments/km-02b/README.md
pnpm --dir frontend/src exec vite --config dev/kinetic-materials/vite.config.ts
```

Open [the lab](http://127.0.0.1:4176/) on the serving computer or use the
personal Cloud forward to port 4176. The [operating guide](../../../frontend/src/dev/kinetic-materials/README.md)
includes prerequisites and all 13 controls and nine presets.

1. Choose **Workspace** (**All** on small screens) and **Import image**,
   or drop one still PNG, JPEG or WebP onto the lab.
2. Choose **Tilt study** and adjust Roll and Pitch. Use the four checkboxes
   to remove glass from one category at a time. Disabled categories get a
   solid backing without moving. **Content** hides the foreground details.
3. Select **Icon button** or **Control pill** and choose **All states**.
   Return to **Live** for actual pointer and keyboard interactions. A check
   badge marks a selection. A contrasting double ring marks focus.
4. Try **Grid** and **Bend only** in **Compare**. Follow the same line across
   both samples. Use **Custom** to return to the personal image and its crop.
   **Reset** releases it and restores the initial composer.

## Geometry and material

| Fixture | Read-only geometry reference | Lab dimensions in CSS pixels |
| --- | --- | --- |
| Chat composer | KM-02A `Specimen.tsx` and `lab.css` | 152 high, 78% wide up to 1080, 16 px side insets in narrow panes |
| Pill dock | [AppShell](../../../frontend/src/components/persona/layout/AppShell.tsx), [rail](../../../frontend/src/components/persona/layout/AppShell.css), [pill styles](../../../frontend/src/index.css) and [tokens](../../../frontend/src/theme/index.ts) | 490 × 64 maximum, capsule tabs at 34 or 40 high, 15 px desktop labels. Trailing tabs hide as the rail narrows |
| Icon buttons | [Composer send control](../../../frontend/src/features/chat/components/Composer.tsx) and AppShell utility buttons | 32, 36 and 40 diameter on 44 × 44 targets. Workspace uses 40 and 32 |
| Control pills | AppShell `pill-tab` and Focus Chat controls | 112 × 36, reducing to 96 or 82 wide, with 44 high targets |
| Workspace | Experimental arrangement | Dock, two icons, two pills and composer in three rows |

The 64 px rail approximates the shell's 11 px vertical insets, 4 px rail
padding, frame and tab height. These fixtures do not mount the product shell.
The reference pane uses unmodified [LandingComposerGlass](../../../frontend/src/features/chat/components/LandingComposerGlass.tsx)
and [RefractiveGlassCard](../../../frontend/src/components/ui/RefractiveGlassCard.tsx)
with the dock's 0.006 intensity and aberration. Button finishes, spacing
and labels are representative. Additional Original and Compare specimens
are explicitly labeled as fixtures.

Every enabled experimental shape shares one shader, one wallpaper texture,
one light vector and one manual tilt. The renderer places a viewport at each
measured DOM rectangle. Fit and origin are calculated against the whole scene.
A shared transparent canvas covers the group and clips individual rounded
outlines in the shader. The original shaders use their own canvases. In the
workspace the inner reference scene and outer iframe have opposite vertical
transforms. This corrects the original shader's off-center texture coordinates
without flipping visible content. The same spacing is reserved in all views,
including when a view switch does not trigger a resize.

For short side `s`, the scale is `min(1, s / 152)`. It multiplies bend,
dispersion, shoulder and the broad light depth. The sharp highlight has
a 1 px minimum. At maximum shoulder the clear core spans at least 12/76
of the short side. Icons use radius `s / 2`, other shapes use
`min(Radius, s / 2)`. Rounded ends use the same continuous normal as
the composer. The area inside the clear optical center can still include
the separate smoke filter or foreground readability backing.

## Capture index

All inputs were synthetic. Desktop screenshots include below-fold controls.
The two state sheets use device-pixel captures for detail. The icon sheet
is cropped to the examples with 56 CSS px of surrounding context.

| Capture | Actual browser path |
| --- | --- |
| [Composer](captures/composer.jpg) | WebGL 2, Dusk, Balanced |
| [Dock](captures/dock.jpg) | WebGL 2, Dawn, Light, tilted, selected Guardian tab |
| [Icons](captures/icon.jpg) | WebGL 2, Interference, Prismatic, six states |
| [Control pills](captures/pill.jpg) | WebGL 2, Grid, selected Focus control |
| [State sheet](captures/states.jpg) | WebGL 2, Dawn, all six pill states |
| [Workspace](captures/workspace.jpg) | WebGL 2, synthetic JPEG, Cover and Tilt study |
| [Comparison](captures/compare.jpg) | WebGL 2, reference and shared material over the same image |
| [Selective glass](captures/selective.jpg) | WebGL 2, Contain, solid dock and pills |
| [Narrow](captures/narrow.jpg) | WebGL 2, 390 × 844, portrait PNG |
| [Reduced transparency](captures/reduced.jpg) | Emulated system override, both panes opaque, no canvases |
| [Fallback](captures/fallback.jpg) | Separate Chromium launch with WebGL disabled, Automatic, CSS only |

**Visual observations.** In the comparison, the ridge and sun align across
the panes. The reference gives the dock a darker, more uniform surface.
The experimental pane shows more of the ridge through the message area.
The check badge and focus ring are distinct over the interference pattern.
Fine lines and bright details can still compete with the small labels,
particularly at low smoke. These observations are specific to the synthetic
fixtures. Personal wallpaper readability is left to the operator.

## Reproduce the browser proof

Cloud used Debian GNU/Linux 13 x86-64, Python 3.12.14, Playwright 1.62.0,
Pillow 13.0.0 with WebP support and Chromium 156.0.8078.79. The browser was
headless with reduced motion. After the isolated build, run the checks from
the repository root. The optional second command refreshes only this folder's
eleven JPEGs and [timing table](measurements.md).

```sh
python3 -B docs/experiments/km-02b/qualify.py
python3 -Bu docs/experiments/km-02b/qualify.py --capture
```

The [runner](qualify.py) starts a temporary loopback server for the isolated
build. It imports [KM-02A's fixture helpers](../km-02/qualify.py) read-only.
All imported images are generated in memory. The shader checks read the
framebuffer at draw time without changing shader code or context settings.
The timing page is separate and has no alignment readback hooks.

### Measured rendering and alignment

- **Software WebGL 2** used ANGLE over Vulkan on SwiftShader (Subzero)
  at device scale factor 2. **Hardware GPU performance is unmeasured.**
  A separate launch with `--disable-webgl` at scale factor 1 tested CSS.
- **200 combinations** covered five specimens, Dusk, Dawn, Grid, Interference
  and an imported JPEG, 1366 × 768 and 390 × 844 CSS px, both polarities
  and two extreme profiles. The paired shoulder, radius, roll and pitch values
  were (8, 12, −30°, +30°) and (64, 48, +30°, −30°). All 520 enabled
  rectangles had the expected viewport, optical scale, projected light,
  tilt and transparent center and exterior corner. The checks apply to the
  optical layer before the CSS smoke and foreground.
- Across 48 imported-image layouts, a red/green coordinate ramp tested
  landscape JPEG, portrait PNG and square WebP in Lab and Compare, both
  viewports, both fit modes and the two opposing position extremes.
  Four edge samples on each of six Lab shapes used the analytic Bend only
  displacement. The reference used four edges and the center of the dock
  and composer, allowing for their different opacity and bevel. **1,152
  experimental and 240 reference RGBA readbacks** passed, with a largest
  channel error of 3/255 against a tolerance of 6/255. The checks also
  covered a 960 × 745 switch between equally sized Lab and Compare panes.
- All five Original views were exercised. The inherited composer suite
  passed 468 optical, 430 CSS and 72 transparent-center checks, plus 72
  readbacks on rotated and progressive JPEG and lossless and extended WebP.
- Workspace registered six draws per shared Bend update and one per enabled
  shape after category changes. Each individual switch and the all-off case
  were checked. No additional draw occurred in a 600 ms idle observation.
  The [timing receipt](measurements.md) reports medians, p95 and readback
  overhead separately for the composer and workspace.

### Interaction and accessibility

- The browser checked real hover, mouse-down, selection, Space activation
  and focus on a dock tab, icon and compact pill. It also exercised all
  six simulated states. Bounding boxes and fonts stayed fixed as states,
  tilt, material and category switches changed. The draft survived.
- Tab and Shift+Tab reached all visible enabled controls with focus and
  center-point hit testing. Lab and Compare had 60 and 72 controls at
  1366 × 768 and 960 × 660, and 58 and 68 at 390 × 844 and 320 × 680.
  On short screens tall specimens scroll with the page so the switches
  remain visible. Native chooser events were driven from the keyboard.
  Playwright supplied synthetic files. The operating system picker UI and
  assistive technologies remain unqualified.
- Emulated reduced transparency removed all canvases, forced solid surfaces
  on both sides, disabled the rendering selector and restored the requested
  rendering when cleared. Reduced motion had no running document animations.
  A WebGL-disabled launch kept the workspace, category switches and image
  composition usable in CSS. Explicit No WebGL also recorded zero draws.

### Resource lifecycle and privacy

- After six replacements, the Lab retained one live texture. Compare used two
  additional textures, one per unmodified production reference context.
  The source and one shared reference crop accounted for two live object
  URLs, falling to one on return to Lab and zero on removal or Reset.
  These are browser API counts. Physical memory reclamation was not measured.
- The experimental context was deliberately lost. CSS remained available
  during replacement and a category change. Restoring the context redrew
  four enabled surfaces, then all six when icons were re-enabled.
- Changing specimen, mask, theme, pose, sliders or placement did not require
  a new Lab texture upload. Still images retain the KM-02A limits of 20 MiB,
  8192 px per side and 16,777,216 total pixels. Invalid and oversized
  replacements preserved the last good image. The original file remains
  intact. The backing buffer and prepared reference crop cap density at 2×.
- The isolated browser run observed only loopback GETs for static lab files
  and the fixed reference entry. File selection triggered no HTTP requests.
  No external requests, beacons, downloads, WebSockets, Web Storage writes
  or IndexedDB opens were observed on that build. The filename was absent
  from page markup and console output. Vite's development server separately
  uses a loopback live-reload connection. No personal wallpaper was read,
  transmitted, stored in the repository or used for evidence.

## Repository validation

The following checks ran from the repository root in the same Cloud
checkout with Node 20.20.2, pnpm 10.18.2, Vite 7.3.1 and `CI=true`.

| Command | Result |
| --- | --- |
| `pnpm --dir frontend/src test run tests/kinetic-materials.test.tsx` | 28 passed |
| `pnpm --dir frontend/src exec vite build --config dev/kinetic-materials/vite.config.ts` | Passed. Isolated HTML, JS and CSS |
| `pnpm --dir frontend/src exec eslint tests/kinetic-materials.test.tsx` | Passed. A separate TypeScript no-emit check passed on all 13 lab and test entry files |
| `pnpm test` | Passed with 2,826 frontend tests, one existing skip (`thread_documents_rehydration.test.tsx`) and 84 extension tests |
| `pnpm build` | Passed on pinned KM-02A and on KM-02B |
| `git diff --check` and `git diff --cached --check` | Passed |

The first full run exited with an unhandled rejection after the frontend
assertions passed. Vitest attributed a late `setLlmHealth` call in
`GuardianChat.tsx:1665` to `AppShell.glassTreatment.test.tsx` after
`window` became unavailable. That file passed 19/19 in isolation.
An unchanged full rerun passed. After the explicit import change below,
another run reached the provider catalog assertion while the menu still
showed “Loading providers…”. The test in `ProviderSelect.catalog.test.tsx:112`
waits for a request before checking the rendered label. All five tests in
that file passed in isolation. The next run passed those assertions but
reported the same late `setLlmHealth` call in association with
`GuardianChat.runtimeState.test.tsx`. That file passed 16/16 in isolation.

The final run set `VITEST_MAX_WORKERS=2` for `pnpm test` to reduce concurrent
work. It used the same test selection, assertions and error reporting.
These intermittent results remain documented. Neither cause was fixed here.
No production or shared test code changed. The real 11,456-byte
Generative UI corpus matched its Git LFS SHA-256 and all 77 tests in
`GenerativeUI.test.tsx` passed. No validation exception was used.

A module resolution check found that an extensionless `./Surfaces` could
resolve to `surfaces.ts` on a case-insensitive volume. The two component
imports specify `.tsx`. The three isolated assets after this change matched
the captured build byte for byte.

### Production build comparison

The pre-edit build at `f2a285af01a31980648a2ec23b1c827cfdc2c47a` and
the candidate used the same dependency installation, toolchain, environment,
working path and asset availability. All 32 relative paths and file hashes
in `frontend/src/dist` matched. Both sorted manifests have SHA-256
`2870b6f294d8749d85ff98fe36313c9c641be3a08986ff7a32bd92a32954f1cc`.
To reproduce at each revision, run `pnpm build` and then

```sh
find frontend/src/dist -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum
```

An intermediate comparison caught a difference in the production stylesheet
and its asset references. Tailwind's content scan treated a word in the
lab's operating guide as a `.shrink` utility. Rewording that sentence in
the guide eliminated the utility. Rebuilding produced the matching manifest
above without changing production source or Tailwind configuration.

Both builds warned about old browsers data, a duplicate JSX style attribute
in SettingsPanelDock and large chunks. Fourteen unrelated PNG assets remained
LFS pointers in both outputs. The comparison establishes equality under these
conditions. It does not qualify those production assets or change release
status. Production files and the KM-01 and KM-02A evidence trees were untouched.

### Limits

The new fixtures test geometry and material. Their controls have no application
actions. Only the Chromium runs above were measured. Physical devices, hardware
GPUs, Firefox, WebKit, operating system theme changes outside emulation and
formal accessibility conformance remain unqualified. No ADR or release
claim changed. **Release remains HOLD.**
