# Kinetic Materials Lab · KM-01

An isolated, in-memory composer fixture on `experiment/km-01-kinetic-materials`.
Release remains **HOLD**. The experiment has no product route, server calls, account
data, saved controls, sensors or inference. The comparison uses the unmodified
`LandingComposerGlass` layer from the checkout. The text, toolbar and wallpapers
are local samples.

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

The comparison has its own centered window because the original shader uses
viewport coordinates. Its scene and polarity are isolated from all lab sliders.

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
```

The standalone build goes to the lab's ignored `dist/`. The last two
commands exercise the wider repository. The shared Generative UI test reads
the real LFS JSON corpus named above. A Git LFS pointer will fail that test.
