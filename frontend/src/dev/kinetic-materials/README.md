# Kinetic Materials Lab · KM-02B

Evaluate one material across multiple surfaces in a single tab on `experiment/km-02-personal-materials`.
Release remains **HOLD**. This isolated fixture has no product route, account,
saved controls, sensors or inference. It retains KM-01's four calibration scenes,
nine material presets and 13 material controls. Read the
[KM-02B evidence receipt](../../../../docs/experiments/km-02b/README.md) for the
tested environment, comparison images and limits of the proof.

## Run from the repository root

Use the checked-out branch, Node 20 and pnpm with the existing frontend
dependencies. Git LFS must have materialized the package manifests and TypeScript
configs. In a fresh checkout with repository access, prepare them with

```sh
git lfs pull --include="package.json,frontend/package.json,frontend/src/package.json,frontend/src/tsconfig*.json,edge/cloudflare-worker/package.json,docs/architecture/generative-ui-marker-corpus.json"
pnpm install --frozen-lockfile
```

In the prepared Cloud checkout the dependencies are already installed. Run

```sh
pnpm --dir frontend/src exec vite --config dev/kinetic-materials/vite.config.ts
```

Open [the lab](http://127.0.0.1:4176/) on that computer. The isolated server
binds to loopback. It does not use the WebUI's proxy, PWA, environment files or
public assets. Stop it with Ctrl+C. No backend is needed.

## Evaluate the five specimens

Choose a specimen in the top row. The lab opens on the original chat
composer. A change of specimen keeps the draft, wallpaper crop, material,
polarity and orientation. **Reset** returns to the initial composer.

| Specimen | What to look for |
| --- | --- |
| Composer | The original 152 px high pane, text postures and editable draft |
| Pill dock | A 64 px high rail with capsule tabs. The outer corner radius stops at 32 px |
| Icon button | Three circular lenses, 40, 36 and 32 px across, each with a 44 px hit target |
| Control pill | Two 36 px high capsules with 44 px high hit targets |
| Workspace | A dock, two icons, two compact pills and a composer at different wallpaper coordinates |

On a phone the same choices read **Chat**, **Dock**, **Icon**, **Pill** and
**All**. The dock drops trailing tabs as space narrows. The compact pills
narrow from 112 to 96 or 82 px wide. The fixtures have no application actions.

1. Import an image or choose **Grid**. Switch to **Workspace**, select
   **Tilt study**, then adjust Roll and Pitch. All six panes share the same
   virtual lamp, tilt, material and wallpaper. The four checkboxes below
   the scene switch individual categories to a solid backing. They leave
   the other categories and standalone specimens alone.
2. Select **Compare**. The reference uses the unmodified production glass
   layers for the composer and dock. Tabs and button finishes are local
   representations. The additional comparisons are labeled **fixture**.
   **Original** locks the experimental settings. Workspace controls never
   navigate, send text, invoke a model or store preferences.
3. Leave **State** on **Live** to hover, press or select a sample by clicking
   it or using Enter or Space. Use Tab for real keyboard focus. A check badge
   marks selection, a double ring shows focus and a dashed rim and minus badge
   indicate disabled samples. State previews apply to the Guardian tab and
   standalone buttons. Disabled affects all dock tabs.
4. Choose **All states** under **Icon button** or **Control pill** for six
   labeled samples. The gallery previews are visual examples. Switch back
   to **Live** for interactive selection. Use **Content** to hide labels
   and inspect the optics. **Text** has the same role on the composer.

## Try a personal wallpaper

1. Choose **Import image** with a click, Enter or Space, or drop one file
   onto the lab. Pick a still PNG, JPEG or WebP. The limits are **20 MiB**,
   **8192 px on either side** and **16,777,216 pixels total**. Animated PNG
   and WebP are unsupported. An error leaves the previous image and crop intact.
2. **Custom** appears beside the four calibration scenes. Its thumbnail is
   a centered preview. Switch to a calibration scene and back to **Custom**
   to compare without losing the position. **Replace** selects a new image
   at centered Cover. **Remove** returns to the last calibration scene.
3. **Cover** fills the specimen and crops the excess. **Contain** shows
   the entire image over a slate background. Both preserve aspect ratio.
   Set **Horizontal** or **Vertical** with the sliders or arrow keys.
   Home is 0% (left or top), End is 100% (right or bottom) and 50% is center.
   Only an axis with cropping or padding moves. The other value is retained
   for a resize or a change of fit.
4. **Reset position** centers both axes and retains the fit, draft, posture
   and material. The header's **Reset** removes the import and restores
   KM-01's Dusk, Lab, Balanced, Dark, Composing and Automatic defaults.
   The system transparency preference still wins.

The file stays in the browser tab. The lab uses a temporary object URL for
the original file. It neither sends the file or its name to a server nor
saves a copy or preference. Reloading discards the import and draft.
Use only synthetic images for screenshots intended for sharing.

## Operate

- **Compare** places the reference first. Narrow views stack the two fixtures.
  **Original** locks the lab settings. Both samples use the same text and
  readability backing. Switch **Text** off to examine just the material.
- **Grid** exposes alignment and transparent gaps. **Interference** stresses
  fine detail. **Dawn** and **Dusk** give bright and dark backdrops.
- **Idle**, **Focus** and **Composing** load sample postures. Focus simulates
  an outline. Tab to test real focus. Type in either sample, use + to cycle the
  text, or use the circular arrow inside the sample to clear it.
- Change one slider at a time with arrows, Home and End. Choose a preset to
  replace just the material. **Reset** restores the entire initial fixture.
- **Automatic** uses WebGL 2 if available. **No WebGL** exercises the CSS path.
  **Solid** removes optical processing. The system reduced-transparency
  preference overrides all three until it clears. No animation is necessary.

The visible image, shader and comparison use the same fit and position.
The Lab renderer samples the full decoded source. It can fall back to CSS
if the device cannot allocate that texture. The unmodified
`LandingComposerGlass` reference expects a centered, window-sized image.
For a personal wallpaper the lab draws a temporary transparent PNG at the
reference viewport size, capped at 2× device density, and passes it to a
same-origin frame. The reference can take a moment to redraw after moving
the image. The source file stays intact. Both views use slate behind
transparent or uncovered pixels. A resize or comparison changes the
available viewport, so the crop is recalculated for each pane.

## Scaling and sampling

The Lab side uses one transparent WebGL 2 canvas around the measured surface
bounds. One shader, program and wallpaper texture serve every enabled surface.
Each draw sets a viewport for the actual DOM rectangle and computes its
offset relative to the full scene. Changing the category mask, material or
position reuses the current source. The renderer redraws on changes only.

For short side `s` in CSS pixels the profile multiplier is `min(1, s / 152)`.
Bend, dispersion, shoulder and broad highlight depth use this multiplier.
The sharp highlight has a 1 px minimum. The 64 px maximum shoulder therefore
reaches only 64/76 of the distance to the center. Falloff, light direction,
smoke, tilt and shadow controls stay shared. Circular buttons always use
radius `s / 2`. Other shapes use `min(Radius, s / 2)`. The same continuous
rounded contour transitions from straight sides into the end caps.

The two production reference layers each own their own WebGL context and
texture in Compare. They share one prepared source URL. The adapter reverses
the vertical coordinate system inside the workspace frame and cancels that
flip at the frame boundary. This compensates for the stock shader combining
a top-origin viewport offset with bottom-origin texture coordinates. The
visible image, labels, layout and hit targets stay upright and stationary.

## Inspect the optics

Choose **Compare** and **Grid** with **Text** off. On narrow screens, scroll
between the original above and the experiment below. The original stays fixed.
Use **Lab** for a larger single specimen. The four controls below start at
24 px radius, 38 px shoulder, 1.8× falloff and zero tilt, smoke and elevation.

| Preset | What to look for |
| --- | --- |
| Flat control | The wallpaper continues uninterrupted across the pane. |
| Bend only | All three channels move together by up to 18 CSS px. Follow the circle across the boundary. Change Shoulder from 8 to 64 px, then Falloff from 1 to 4×. |
| Dispersion only | Red and blue move 4 px in opposite directions. Green stays at the original coordinate. Add bend to move all three together. |
| Light only | Turn the light through 0°, 90°, 180° and 270° to visit right, bottom, left and top. Change shoulder and falloff with bend and dispersion at zero. The light stays put. |

For **Clear lens**, check fine details against **Interference**. For **Prismatic**,
compare the colored shoulders with the same settings at zero **Dispersion**.
The **Text** switch adds a separate readability backing, so leave it off for
an optical comparison.

The lab uses a geometric approximation. The normal follows nested rounded
rectangles with progressively smaller corners. At inward depth `d`, the
displacement fraction is `(1 − smoothstep(0, shoulder, d)) ^ falloff`.
The slope reaches zero at both ends. Greater falloff concentrates the bend
near the outer edge. The center contributes transparent black, leaving the
underlying wallpaper visible at its native sampling. Each displaced color
sample accounts for source transparency over the scene's slate background.
The last 0.75 CSS px of displacement fades into the unmodified scene.

The white highlight uses a separate directional lobe and two soft depth
profiles. Its angle is clockwise from the right edge. A width or falloff
change does not move it. Texture filtering can soften dense stripes on the
shoulders, especially at narrow widths and high bend. This model does not
simulate a measured index of refraction. Optical distances stay in CSS pixels
while the canvas backing resolution is capped at 2×.

## Evaluate density, depth and tilt

Use **Dawn** with **Text** off first. Changing **Light** to **Dark** should
leave the experimental material identical. Change **Smoke** and repeat. Turn
**Text** back on to see the separate theme-dependent ink and backing. The backing
is present at idle, during typing and while focused. It reduces the detail
visible under text. At 100% smoke the opaque filter hides the optical detail.

Choose **Tilt study**, then **Level**. Adjust **Roll** and **Pitch** with the
pointer or arrow keys. Compare the light, displaced lines and shadow against
the stationary text and buttons. **Level** resets both angles and preserves
the other settings and draft. **Reset** restores the entire fixture.

| Control | Range | Effect |
| --- | --- | --- |
| Bend | 0–28 px | Shared sample offset at the edge when level |
| Shoulder | 8–64 px | Depth of the refracted region |
| Falloff | 1–4× | Power applied to the smooth profile |
| Dispersion | 0–6 px | Extra outward red and inward blue offset |
| Radius | 12–48 px | Shape of the pane and its nested contours |
| Light angle | 0–360° | Direction of the highlight and opposing shadow |
| Intensity | 0–100% | Strength of the directional highlight |
| Elevation | 0–28 px | Shadow offset distance, with fixed pane geometry |
| Softness | 0–60 px | Shadow blur radius |
| Shadow | 0–100% | Shadow opacity, independent of distance and softness |
| Smoke | 0–100% | Opacity of a graphite filter, RGB (32, 39, 53) |
| Roll and pitch | −30° to 30° each | Manual horizontal and vertical tilt, positive right and down |

Roll and pitch contribute their sines to the projected light direction. The
shadow falls opposite that direction. Tilt also biases the coherent bend by
60% of the tilt vector, preserving zero displacement when Bend and Dispersion
are zero. The shader runs on changes. There is no animation clock, inertia,
motion sensor or permission prompt. Reduced motion uses the same static path.
The CSS fallback retains the level shadow, smoke and readability backing.
Solid mode also removes smoke and blur from the pane. Shadow softness still
controls the shadow outside it. The reference retains its original settings.

## Checks

```sh
pnpm --dir frontend/src test run tests/kinetic-materials.test.tsx
pnpm --dir frontend/src exec vite build --config dev/kinetic-materials/vite.config.ts
pnpm test
pnpm build
git diff --check
```

The standalone build goes to the lab's ignored `dist/`. The root test and
build commands exercise the wider repository. The shared Generative UI test
requires the actual LFS JSON corpus named above. A pointer will fail that test.

After the isolated build, with Python Playwright, Pillow and Chromium
available, run `python3 -B docs/experiments/km-02b/qualify.py` from the repository
root. The script serves just the isolated build on a temporary loopback port,
uses synthetic inputs and leaves the saved screenshots alone. It reuses
the frozen KM-02A fixtures and composer assertions read-only. See the
receipt for the explicit screenshot and timing regeneration command.
