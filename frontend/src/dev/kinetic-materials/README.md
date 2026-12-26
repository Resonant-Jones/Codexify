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

The shader in the scaffold is provisional. The comparison has its own centered
window because the original shader uses viewport coordinates. Its scene and
polarity are isolated from all lab sliders.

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
