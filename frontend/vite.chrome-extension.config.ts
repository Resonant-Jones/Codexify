import { readFileSync } from "node:fs"
import { dirname, resolve } from "node:path"
import { fileURLToPath } from "node:url"
import react from "@vitejs/plugin-react"
import type { Plugin } from "vite"
import { defineConfig } from "vitest/config"

const frontendRoot = dirname(fileURLToPath(import.meta.url))
const extensionRoot = resolve(frontendRoot, "chrome-extension")

function emitExtensionAssets(manifest: string): Plugin {
  return {
    name: "emit-extension-assets",
    apply: "build",
    buildStart() {
      for (const size of [16, 32, 48, 128]) {
        const fileName = `icons/icon-${size}.png`
        this.emitFile({
          type: "asset",
          fileName,
          source: readFileSync(resolve(frontendRoot, "src/public", fileName)),
        })
      }
      this.emitFile({
        type: "asset",
        fileName: "manifest.json",
        source: readFileSync(resolve(extensionRoot, manifest), "utf8"),
      })
    },
  }
}

function safariPopupHtml(): Plugin {
  return {
    name: "safari-popup-html",
    transformIndexHtml(html) {
      return html
        .replace('<html lang="en">', '<html lang="en" data-browser-surface="popup">')
        .replace('initial-scale=1.0"', 'initial-scale=1.0, viewport-fit=cover"')
        .replace('name="color-scheme" content="dark"', 'name="color-scheme" content="light dark"')
        .replace('href="/icons/', 'href="./icons/')
        .replace("<title>Codexify Side Panel</title>", "<title>Codexify Browser Companion</title>")
    },
  }
}

export default defineConfig(({ mode }) => {
  const safari = mode === "safari"
  return {
    root: extensionRoot,
    base: safari ? "./" : "/",
    publicDir: false,
    plugins: [
      react(),
      emitExtensionAssets(safari ? "manifest.safari.json" : "manifest.json"),
      ...(safari ? [safariPopupHtml()] : []),
    ],
    resolve: {
      alias: {
        react: resolve(frontendRoot, "src/node_modules/react"),
        "react-dom": resolve(frontendRoot, "src/node_modules/react-dom"),
        "@testing-library/react": resolve(
          frontendRoot,
          "src/node_modules/@testing-library/react",
        ),
      },
      dedupe: ["react", "react-dom"],
    },
    build: {
      outDir: resolve(frontendRoot, safari ? "dist/safari-extension" : "dist/chrome-extension"),
      ...(safari ? { target: "safari17.4" } : {}),
      emptyOutDir: true,
      sourcemap: false,
      rollupOptions: {
        input: {
          sidepanel: resolve(extensionRoot, "sidepanel.html"),
          ...(safari ? {} : { "service-worker": resolve(extensionRoot, "service-worker.ts") }),
        },
        output: {
          entryFileNames: (chunk) =>
            chunk.name === "service-worker"
              ? "service-worker.js"
              : "assets/[name]-[hash].js",
          chunkFileNames: "assets/[name]-[hash].js",
          assetFileNames: "assets/[name]-[hash][extname]",
        },
      },
    },
    test: {
      globals: true,
      environment: "jsdom",
      setupFiles: resolve(frontendRoot, "src/test/setup.ts"),
      css: true,
      include: ["src/__tests__/**/*.{test,spec}.{ts,tsx}"],
    },
  }
})
