# Kinetic Materials Lab · KM-04A

Evaluate one material under changing wallpaper illumination across multiple surfaces
on `experiment/km-04a-environmental-illumination`.
Release remains **HOLD**. This isolated fixture has no product route, account,
saved controls, sensors or inference. It retains KM-01's four calibration scenes,
with ten material presets, 14 material sliders and a tint selector. See the
[environmental illumination receipt](../../../../docs/experiments/km-04a/README.md)
for rendered comparisons, measurement methods and limitations. The
[KM-02C receipt](../../../../docs/experiments/km-02c/README.md) covers the
predecessor's tint and backing controls.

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

## Evaluate the operator material

Open [the operator workspace](http://127.0.0.1:4176/?operator=1) or append
`?operator=1` to your private preview URL. This starts on **Workspace**,
**Wallpaper**, **Dusk**, the **Dark** sample theme and **Custom**. The ordinary
root URL and **Reset** still give the Balanced composer under **Manual** light.

1. Switch between **Manual** and **Wallpaper** on the same scene. Look at
   which rim catches the light and where the dock and composer cast shadows.
   **Manual** uses the angle and intensity in **Light & depth**. **Wallpaper**
   keeps those two values for your return to Manual. It measures only the
   current visible crop, shared by every active lens.
2. Compare **Dusk** with **Dawn** or drop in your own image. Pan a bright
   area across the scene with **Horizontal** or **Vertical**. The diagnostic
   arrow points toward the estimated source. The readout below the controls
   gives the applied light before tilt. The raw estimate stays visible even
   when Manual is in use.
3. **Blended** mixes the two lights. At 0% the result is Manual, at 100%
   Wallpaper. **Color mix** starts at 35%. At zero, highlights stay white
   while direction adapts. Raising it colors the rim, leaving the central
   glass, pigment, backing, text and badge alone. Try this against warm
   evening light or a cool sky.
4. **Load recipe** under Material restores Operator Candidate 01 without
   changing the current scene, environment settings or draft. It is a
   custom material separate from the named **Crystal Clear** preset.
   Choose **Manual** to see it under the reference lamp.

| Operator Candidate 01 | Values |
| --- | --- |
| Transmission | Neutral / clear, tint opacity 8%, backing 44% |
| Geometry | Bend 7 px, shoulder 34 px, falloff 2.9, dispersion 1.3 px, radius 48 px |
| Reference lamp | 292° at 95%, zero roll and pitch |
| Shadow | 14 px elevation, 21 px softness, 100% weight |

The 64 × 64 local sample is reduced to a 16 × 16 luminance display.
Direction is clockwise in screen coordinates, from right at 0° through
down at 90°. **Studio fallback** means no usable bearing, including on a
uniform field or if a read fails. Its white lamp is 292° at 76%.
**Partial studio** blends toward that lamp at lower confidence. A bright
sky or reflection can outweigh a small sun. The estimate describes visual
cues and cannot identify a physical light source. No personal image, map
or measurement is saved.

## Try clear glass

1. Choose **Manual**, **Workspace**, then **Crystal Clear** in the Material menu.
   Use **Interference** to see the shoulders bend the stripes. Switch
   between **Light** and **Dark**. With **Content** off, the optical
   material should look identical.
2. Turn **Content** back on. Raise **Backing** for contrast behind the
   text and icons. Set it to zero again to inspect the same image with
   ink alone. **Text** is the corresponding switch on the composer.
3. Choose **Graphite smoke**, **White frost** or **Warm tint** and raise
   **Tint opacity**. The tint is shared by all enabled glass. Selecting
   **Neutral / clear** removes the pigment and keeps the opacity setting
   ready for the next color.
4. Change **Intensity** with **Bend** at zero, then try the reverse. Add
   **Dispersion** or **Shadow** if wanted. These controls remain available
   with both color layers at zero when WebGL 2 is active.

**Check legibility on your wallpaper.** Dark mode uses white ink. Light mode
uses dark ink. With no backing, matching colors or busy lines can obscure the
controls and message. The lab leaves the chosen values in place. A system
request for reduced transparency temporarily makes the surfaces opaque.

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
  **Original** locks the lab settings. Both panes share the draft. Only the
  experimental side follows the tint and backing controls. Switch **Text**
  or **Content** off to examine the glass without readability aids.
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
tint, backing, tilt and shadow controls stay shared. Circular buttons always use
radius `s / 2`. Other shapes use `min(Radius, s / 2)`. The same continuous
rounded contour transitions from straight sides into the end caps.

The two production reference layers each own their own WebGL context and
texture in Compare. They share one prepared source URL. The adapter reverses
the vertical coordinate system inside the workspace frame and cancels that
flip at the frame boundary. This compensates for the stock shader combining
a top-origin viewport offset with bottom-origin texture coordinates. The
visible image, labels, layout and hit targets stay upright and stationary.

## Inspect the optics

Choose **Manual**, **Compare** and **Grid** with **Text** off. On narrow screens, scroll
between the original above and the experiment below. The original stays fixed.
Use **Lab** for a larger single specimen. The four presets below start at
24 px radius, 38 px shoulder, 1.8× falloff and zero tilt, tint and elevation.

| Preset | What to look for |
| --- | --- |
| Flat control | The wallpaper continues uninterrupted across the pane. |
| Bend only | All three channels move together by up to 18 CSS px. Follow the circle across the boundary. Change Shoulder from 8 to 64 px, then Falloff from 1 to 4×. |
| Dispersion only | Red and blue move 4 px in opposite directions. Green stays at the original coordinate. Add bend to move all three together. |
| Light only | Turn the light through 0°, 90°, 180° and 270° to visit right, bottom, left and top. Change shoulder and falloff with bend and dispersion at zero. The light stays put. |

For **Clear lens**, check fine details against **Interference**. For **Prismatic**,
compare the colored shoulders with the same settings at zero **Dispersion**.
**Clear lens** retains the earlier 66% backing and 42% shadow.
**Crystal Clear** has the same 20 px bend, 48 px shoulder and zero
dispersion, with 95% intensity and zero tint, backing and shadow.

The lab uses a geometric approximation. The normal follows nested rounded
rectangles with progressively smaller corners. At inward depth `d`, the
displacement fraction is `(1 − smoothstep(0, shoulder, d)) ^ falloff`.
The slope reaches zero at both ends. Greater falloff concentrates the bend
near the outer edge. The center contributes transparent black, leaving the
underlying wallpaper visible at its native sampling. Each displaced color
sample accounts for source transparency over the scene's slate background.
The last 0.75 CSS px of displacement fades into the unmodified scene.

The manual white highlight uses a separate directional lobe and two soft depth
profiles. Its angle is clockwise from the right edge. A width or falloff
change does not move it. Texture filtering can soften dense stripes on the
shoulders, especially at narrow widths and high bend. This model does not
simulate a measured index of refraction. Optical distances stay in CSS pixels
while the canvas backing resolution is capped at 2×.

## Evaluate tint, backing, depth and tilt

The renderer bends the wallpaper and lights the shoulder. A separate layer
places the chosen pigment over it. Zero opacity contributes no color for any
choice. At 100% a colored tint obscures the optics below it. Neither control
changes the refraction or lighting calculations.

| Tint character | Fixed sRGB color |
| --- | --- |
| Neutral / clear | No pigment at any opacity |
| Graphite smoke | RGB (32, 39, 53) |
| White frost | RGB (255, 255, 255) |
| Warm tint | RGB (255, 210, 161) |

**Backing** controls the existing feathered contrast layer behind the
composer content. Its center opacity tracks the slider. Its color follows
the ink for contrast, white in Light and RGB (14, 18, 32) in Dark. The same
control scales the compact washes, label shadows and icon halos.
At zero those aids contribute no color. The Codexify mark always uses an
opaque near-black capsule with white lettering. Hiding content suspends the aids
and retains the chosen value. Focus rings, selection marks and other
interaction states are still drawn when applicable.

All nine KM-02B presets use **Graphite smoke** at the previous Smoke value
and 66% backing. **Balanced** remains the startup and reset preset.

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
| Tint opacity | 0–100% | Opacity of the selected pigment |
| Backing | 0–100% | Readability aids behind foreground content |
| Roll and pitch | −30° to 30° each | Manual horizontal and vertical tilt, positive right and down |

Roll and pitch contribute their sines to the projected light direction. The
shadow falls opposite that direction. Tilt also biases the coherent bend by
60% of the tilt vector, preserving zero displacement when Bend and Dispersion
are zero. A new environment moves along the shortest angular path over
220 ms, then stops. Reduced motion skips interpolation. Manual controls
remain direct. There are no sensors, permission prompts or idle loops.
The CSS fallback retains the level shadow, a fine edge, tint and readability
aids. The fallback blur follows the aids up to 12 px and disappears when
the backing is zero or content is hidden. Solid mode suppresses the glass
layers. The reference retains its original settings.

## Checks

```sh
pnpm --dir frontend/src exec vitest run tests/kinetic-illumination.test.ts tests/kinetic-materials.test.tsx
pnpm --dir frontend/src exec vite build --config dev/kinetic-materials/vite.config.ts
pnpm test
pnpm build
git diff --check
```

The standalone build goes to the lab's ignored `dist/`. The root test and
build commands exercise the wider repository. The shared Generative UI test
requires the actual LFS JSON corpus named above. A pointer will fail that test.

After the isolated build, with Python Playwright, Pillow and Chromium
available, run `python3 -B docs/experiments/km-02c/qualify.py` from the repository
root. The script serves just the isolated build on a temporary loopback port,
uses synthetic inputs and leaves the saved screenshots alone. It reuses
the frozen KM-02A and KM-02B browser helpers read-only. The receipt lists
the exact browser and fonts environment used for pixel comparisons and
the command to refresh the KM-02C screenshots. Run the new environmental
checks separately with `python3 -Bu docs/experiments/km-04a/qualify.py`.
The [KM-04A receipt](../../../../docs/experiments/km-04a/README.md) lists the two
hash-checked sample photos and how to record evidence outside the checkout.
