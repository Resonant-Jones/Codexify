import { randomUUID } from 'node:crypto'
import { defineConfig } from 'vite'
import type { IncomingMessage } from 'node:http'
import react from '@vitejs/plugin-react'
import { resolve } from 'path'
import { VitePWA } from 'vite-plugin-pwa'

// https://vite.dev/config/
const IS_DEV = process.env.NODE_ENV !== 'production';
const IS_TAURI_BUILD =
  Boolean(process.env.TAURI_ENV_PLATFORM) ||
  Boolean(process.env.TAURI_ENV_ARCH) ||
  Boolean(process.env.TAURI_ENV_TARGET_TRIPLE);

function readDevApiKey() {
  const explicitDevKey = (process.env.VITE_GUARDIAN_DEV_API_KEY ?? '').trim();
  if (explicitDevKey) return explicitDevKey;
  return (process.env.VITE_GUARDIAN_API_KEY ?? '').trim();
}

const DEV_API_KEY = IS_DEV ? readDevApiKey() : '';
const DEV_API_HEADERS = DEV_API_KEY ? { 'X-API-Key': DEV_API_KEY } : {};
const PROXY_TARGET =
  process.env.VITE_PROXY_TARGET ||
  process.env.VITE_BACKEND_URL ||
  'http://localhost:8888';

const ADDITIONAL_ALLOWED_HOSTS = (
  process.env.__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS ?? ''
)
  .split(',')
  .map((host) => host.trim())
  .filter(Boolean);
const PRESERVE_PERSONAL_AIR_HOST =
  !IS_DEV &&
  process.env.VITE_GUARDIAN_AUTH_MODE === 'remote' &&
  process.env.VITE_PRIVATE_PREVIEW === 'true' &&
  ADDITIONAL_ALLOWED_HOSTS.includes('air.codexify.space');

const AIR_BUILD_ID = !IS_DEV && !IS_TAURI_BUILD && process.env.VITE_PRIVATE_PREVIEW === 'true'
  ? randomUUID()
  : '';

function personalAirHost(req: IncomingMessage): string | undefined {
  const host = req.headers.host;
  return host === 'air.codexify.space' || host === 'air.codexify.space:443' ? host : undefined;
}

// The account header selects transport. Guardian validates the assertion and session.
function nativeAirProjectHost(req: IncomingMessage): string | undefined {
  if (req.method === 'GET' && req.headers['x-guardian-account-session'] !== undefined) {
    return personalAirHost(req);
  }
}

const DEV_ALLOWED_HOSTS = Array.from(
  new Set([
    'axisnode',
    'vaultnode',
    '100.100.42.37',
    'codexify-test-1.tail6b75da.ts.net',
    ...ADDITIONAL_ALLOWED_HOSTS,
  ])
);

export default defineConfig({
  root: resolve(__dirname),

  envDir: resolve(__dirname, '..'),

  envPrefix: ['VITE_'],

  // Both reading surfaces share this static chunk. Keep the web entry below
  // Workbox's 2 MiB per-file precache limit without dropping offline assets.
  build: IS_TAURI_BUILD ? undefined : {
    rollupOptions: {
      output: {
        manualChunks: {
          'structured-document': [resolve(__dirname, 'features/workspace/components/StructuredDocument.tsx')],
        },
      },
    },
  },

  define: { __AIR_BUILD_ID__: JSON.stringify(AIR_BUILD_ID) },

  plugins: [
    {
      name: 'air-build-refresh',
      apply: 'build',
      generateBundle() {
        if (AIR_BUILD_ID) this.emitFile({
          type: 'asset', fileName: 'air-build.json', source: JSON.stringify({ id: AIR_BUILD_ID }),
        });
      },
    },
    {
      name: 'air-preview-cache-headers',
      configurePreviewServer(server) {
        if (!AIR_BUILD_ID) return;
        server.middlewares.use((req, res, next) => {
          const path = req.url?.split('?')[0] ?? '';
          if (path === '/air-build.json' || path === '/sw.js' ||
              (req.headers.accept?.includes('text/html') && !/^\/api(?:\/|$)/.test(path)) ||
              path === '/index.html') {
            res.setHeader('Cache-Control', 'no-store');
          }
          next();
        });
      },
    },
    react(),
    {
      name: 'inject-guardian-key',
      configureServer(server) {
        if (!IS_DEV || !DEV_API_KEY) return;
        server.middlewares.use((req, _res, next) => {
          // Node lowercases header names; add the expected API key header for all /api* routes
          if (req.url && req.url.startsWith('/api')) {
            if (!req.headers['x-api-key']) req.headers['x-api-key'] = DEV_API_KEY;       // primary, matches OpenAPI
            if (!req.headers['x-guardian-key']) req.headers['x-guardian-key'] = DEV_API_KEY; // optional legacy header
          }
          next();
        });
      },
    },
    VitePWA({
      disable: IS_DEV || IS_TAURI_BUILD,
      registerType: 'autoUpdate',
      includeAssets: ['favicon.ico', 'icons/*.png'],
      manifest: {
        name: 'Codexify',
        short_name: 'Codexify',
        description: 'Your AI-powered chat & docs workspace',
        icons: [
          { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png' }
        ],
        theme_color: '#00FF00',
        background_color: '#000000',
        display: 'standalone',
        start_url: '/'
      },
      workbox: {
        mode: 'development',
        ...(AIR_BUILD_ID ? { navigateFallback: null, globIgnores: ['**/index.html'] } : {}),

        runtimeCaching: [
          ...(AIR_BUILD_ID ? [{
            urlPattern: ({ request, url, sameOrigin }: { request: Request; url: URL; sameOrigin: boolean }) =>
              sameOrigin && request.mode === 'navigate' && !/^\/api(?:\/|$)/.test(url.pathname),
            handler: 'NetworkOnly' as const,
            options: { fetchOptions: { cache: 'no-store' as const } },
          }] : []),
          {
            urlPattern: /^https:\/\/fonts\.googleapis\.com\/.*/,
            handler: 'CacheFirst',
            options: { cacheName: 'google-fonts' }
          },
          ...(!AIR_BUILD_ID ? [{
            urlPattern: /\.(?:js|css|html|png|svg|jpg|jpeg)$/,
            handler: 'StaleWhileRevalidate' as const,
            options: { cacheName: 'assets' }
          }] : [])
        ]
      }
    })
  ],

  resolve: {
    alias: {
      '@': resolve(__dirname),
    },
    dedupe: ['react', 'react-dom'],
  },

  server: {
    port: Number(process.env.VITE_DEV_SERVER_PORT ?? 5173),
    host: '0.0.0.0',
    allowedHosts: DEV_ALLOWED_HOSTS,
    strictPort: false,
    proxy: {
      // Pass the Air Tunnel's Host and credentials to Guardian without rewriting
      // the request or adding a development key. Guardian verifies Access.
      ...(PRESERVE_PERSONAL_AIR_HOST ? {
        '^/api/(?:auth/(?:scout/(?:air-configuration|handoff|exchange)|logout)|chat/(?:threads|[1-9][0-9]*/messages))(?=\\?|$)': {
          target: PROXY_TARGET,
          changeOrigin: true,
          secure: false,
          configure(proxy) {
            proxy.on('proxyReq', (upstream, req) => {
              const host = personalAirHost(req);
              if (host) upstream.setHeader('Host', host);
            });
          },
        },
        '^/api/projects(?=\\?|$)': {
          target: PROXY_TARGET,
          changeOrigin: true,
          secure: false,
          bypass(req) {
            // The existing Projects proxy rewrites only the bare collection to /projects.
            if (req.url === '/api/projects' && !nativeAirProjectHost(req)) {
              req.url = '/projects';
            }
          },
          configure(proxy) {
            proxy.on('proxyReq', (upstream, req) => {
              const host = nativeAirProjectHost(req);
              if (host) upstream.setHeader('Host', host);
            });
          },
        },
      } : {}),

      // SSE: proxy to backend without rewriting path; backend supports /api/events
      '/api/events': {
        target: PROXY_TARGET,
        changeOrigin: true,
        secure: false,
        proxyTimeout: 0,
        timeout: 0,
        headers: {
          ...DEV_API_HEADERS,
          'accept': 'text/event-stream',
          'cache-control': 'no-cache',
          'connection': 'keep-alive',
        },
        configure: (proxy) => {
          proxy.on('proxyReq', (proxyReq) => {
            if (DEV_API_KEY) {
              try { proxyReq.setHeader('X-API-Key', DEV_API_KEY); } catch {}
            }
          });
          proxy.on('error', (err) => {
            console.error('[vite-proxy] /api/events error:', err?.message || err);
          });
        }
      },

      // The backend owns both WebSocket routes at their browser-visible paths.
      // Keep these ahead of the general /api proxy: Vite only upgrades entries
      // explicitly marked as WebSocket proxies, and rewriting /api/ws breaks the
      // backend's canonical route.
      '^/api/ws(?=/|$)': {
        target: PROXY_TARGET.replace(/^http/, 'ws'),
        ws: true,
        changeOrigin: true,
        secure: false,
        headers: DEV_API_HEADERS,
      },
      '^/api/collab/ws(?=/|$)': {
        target: PROXY_TARGET.replace(/^http/, 'ws'),
        ws: true,
        changeOrigin: true,
        secure: false,
        headers: DEV_API_HEADERS,
      },

      // Startup readiness is intentionally lightweight. It must remain
      // same-origin so a scoped Tailscale browser never sees the backend host.
      '^/health(?=/|$)': {
        target: PROXY_TARGET,
        changeOrigin: true,
        secure: false,
        headers: DEV_API_HEADERS,
      },

      // Compatibility bridges: map some legacy '/api/*' routes to unprefixed backend paths
      // Chat (backend serves /api/chat/*)
      '^/api/chat(?=/|$)': {
        target: PROXY_TARGET,
        changeOrigin: true,
        secure: false,
        headers: DEV_API_HEADERS,
      },
      // Threads alias (/api/threads -> /threads, /api/thread -> /thread)
      '^/api/threads(?=/|$)': {
        target: PROXY_TARGET,
        changeOrigin: true,
        secure: false,
        headers: DEV_API_HEADERS,
        rewrite: (p) => p.replace(/^\/api\//, '/'),
      },
      '^/api/thread(?=/|$)': {
        target: PROXY_TARGET,
        changeOrigin: true,
        secure: false,
        headers: DEV_API_HEADERS,
        rewrite: (p) => p.replace(/^\/api\//, '/'),
      },
      // Projects
      '^/api/projects(?=/|$)': {
        target: PROXY_TARGET,
        changeOrigin: true,
        secure: false,
        headers: DEV_API_HEADERS,
        rewrite: (p) => p.replace(/^\/api\//, '/'),
      },

      // Some clients build URLs as `${base}/api/...` where base is already `/api`.
      // Collapse `/api/api/*` -> `/api/*` to avoid 404s.
      '^/api/api(?=/|$)': {
        target: PROXY_TARGET,
        changeOrigin: true,
        secure: false,
        headers: DEV_API_HEADERS,
        rewrite: (p) => p.replace(/^\/api\/api/, '/api'),
      },

      // General API: /api/* -> backend /api/* (do not rewrite; backend serves /api/*)
      '/api': {
        target: PROXY_TARGET,
        changeOrigin: true,
        secure: false,
        headers: {
          ...DEV_API_HEADERS,
        },

        // Let Vite serve source files itself instead of proxying them
        bypass: (req) => {
          if (req.url && /\.(ts|tsx|js|jsx)(\?.*)?$/.test(req.url)) {
            return req.url;
          }
        },

        configure: (proxy) => {
          proxy.on('proxyReq', (proxyReq) => {
            if (DEV_API_KEY) {
              try {
                proxyReq.setHeader('X-API-Key', DEV_API_KEY);
              } catch {}
            }
          });
          proxy.on('error', (err) => {
            console.error('[vite-proxy] /api error:', err?.message || err);
          });
        },
      },

      // Signed media assets are served from the backend at /media/*.
      // Keep the path and query string intact so signature validation continues to work.
      '/media': {
        target: PROXY_TARGET,
        changeOrigin: true,
        secure: false,
      },

      // Convenience routes so you can open docs directly via Vite dev server
      '/openapi.json': {
        target: process.env.VITE_PROXY_TARGET ?? 'http://localhost:8888',
        changeOrigin: true,
        secure: false,
      },
      '/docs': {
        target: process.env.VITE_PROXY_TARGET ?? 'http://localhost:8888',
        changeOrigin: true,
        secure: false,
      },
      '/redoc': {
        target: process.env.VITE_PROXY_TARGET ?? 'http://localhost:8888',
        changeOrigin: true,
        secure: false,
      },

    },
  }
})
