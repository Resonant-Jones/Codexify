import { resolve } from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Separate HTML entry. Never load the app's env, API proxy, PWA or public assets.
export default defineConfig({
  root: __dirname,
  envDir: false,
  publicDir: false,
  plugins: [react()],
  resolve: { alias: { "@": resolve(__dirname, "../..") } },
  css: { postcss: { plugins: [] } },
  server: { host: "127.0.0.1", port: 4176, strictPort: true },
});
