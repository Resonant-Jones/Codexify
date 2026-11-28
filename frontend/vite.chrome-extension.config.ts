import { readFileSync } from "node:fs"
import { dirname, resolve } from "node:path"
import { fileURLToPath } from "node:url"
import react from "@vitejs/plugin-react"
import type { Plugin } from "vite"
import { defineConfig } from "vitest/config"

const frontendRoot = dirname(fileURLToPath(import.meta.url))
const extensionRoot = resolve(frontendRoot, "chrome-extension")

function configuredDesktopOrigin(): URL | null {
  const raw = process.env.CODEXIFY_SAFARI_PRIVATE_ORIGIN?.trim()
  if (!raw) return null
  // Restrict the input to one origin before it enters either a CSP or a Safari match pattern.
  if (!/^https:\/\/(?:[a-z0-9.-]+|\[[a-f0-9:]+\])(?::[0-9]+)?\/?$/iu.test(raw)) {
    throw new Error("CODEXIFY_SAFARI_PRIVATE_ORIGIN must be one HTTPS origin without a path or wildcard.")
  }
  const url = new URL(raw)
  if (url.hostname.endsWith(".") || url.hostname === "preview.codexify.space") {
    throw new Error("Select a private server with a canonical hostname. Hosted Preview is unavailable.")
  }
  return url
}

function emitExtensionAssets(manifest: string, desktopOrigin: URL | null): Plugin {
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
      let source = readFileSync(resolve(extensionRoot, manifest), "utf8")
      if (desktopOrigin) {
        const configured = JSON.parse(source)
        configured.optional_host_permissions = [`https://${desktopOrigin.hostname}/*`]
        configured.content_security_policy.extension_pages =
          `script-src 'self'; object-src 'none'; connect-src ${desktopOrigin.origin}`
        source = JSON.stringify(configured, null, 2) + "\n"
      }
      this.emitFile({
        type: "asset",
        fileName: "manifest.json",
        source,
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
  const desktop = mode === "safari-desktop"
  const safari = mode === "safari" || desktop
  const desktopOrigin = desktop ? configuredDesktopOrigin() : null
  const target = desktop ? "safari-desktop" : safari ? "safari" : "chrome"
  const manifest = safari ? `manifest.${target}.json` : "manifest.json"
  return {
    root: extensionRoot,
    base: safari ? "./" : "/",
    publicDir: false,
    ...(desktop ? {
      define: { "import.meta.env.VITE_SAFARI_PRIVATE_ORIGIN": JSON.stringify(desktopOrigin?.origin ?? "") },
    } : {}),
    plugins: [
      react(),
      emitExtensionAssets(manifest, desktopOrigin),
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
      outDir: resolve(frontendRoot, `dist/${target}-extension`),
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
