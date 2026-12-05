// @vitest-environment node
import { generateKeyPairSync, sign } from "node:crypto";
import { readFileSync } from "node:fs";
import { mkdtemp, rm } from "node:fs/promises";
import { createServer, request, type IncomingHttpHeaders } from "node:http";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { resolve } from "node:path";

import { preview, type PreviewServer } from "vite";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

const VITE_CONFIG_PATH = resolve(__dirname, "..", "vite.config.ts");

function readViteConfig(): string {
  return readFileSync(VITE_CONFIG_PATH, "utf8");
}

describe("vite.config proxy preserves canonical /api/* routes", () => {
  it("forwards /api/health/llm through the general /api proxy rule", () => {
    const source = readViteConfig();
    // The general /api proxy rule is what serves canonical LLM health;
    // no rewrite must strip the /api prefix for catalog or health.
    expect(source).toMatch(/['"]\/api['"]\s*:\s*\{/);
    expect(source).not.toMatch(
      /rewrite\s*:\s*\(p\)\s*=>\s*p\.replace\(\s*\/\\\/api\\\/catalog/i
    );
    // The proxy target must remain configurable via VITE_PROXY_TARGET or
    // VITE_BACKEND_URL so the docker-compose override can pin it to the
    // backend service DNS name in the tester netns.
    expect(source).toMatch(/VITE_PROXY_TARGET|VITE_BACKEND_URL/);
  });

  it("forwards /health explicitly so it survives a custom baseURL", () => {
    const source = readViteConfig();
    expect(source).toMatch(/\/health\(\?=\/\|\$\)/);
    // changeOrigin must be enabled so Host: matches the backend in the tester
    // netns.
    expect(source).toMatch(/changeOrigin\s*:\s*true/);
  });

  it("forwards /llm/catalog through the general /api rule (no path rewrite)", () => {
    const source = readViteConfig();
    expect(source).not.toMatch(
      /rewrite\s*:\s*\(p\)\s*=>\s*p\.replace\(\s*\/\\\/api\\\/catalog/i
    );
  });

  it("keeps /health same-origin for browser-side preflight", () => {
    const source = readViteConfig();
    expect(source).toMatch(/\/health\(\?=\/\|\$\)/);
    expect(source).toMatch(/changeOrigin\s*:\s*true/);
  });
});

describe("Personal Air proxy", () => {
  const air = "air.codexify.space";
  const account = { "X-Guardian-Account-Session": "fixture-account" };
  const observed: { method?: string; path?: string; headers: IncomingHttpHeaders }[] = [];
  const origin = createServer((req, res) => {
    observed.push({ method: req.method, path: req.url, headers: req.headers });
    res.writeHead(204).end();
  });
  let proxy: PreviewServer;
  let dist: string;
  let targetHost: string;
  let assertion: string;

  beforeAll(async () => {
    const key = generateKeyPairSync("rsa", { modulusLength: 2048 }).privateKey;
    const now = Math.floor(Date.now() / 1000);
    const claims = { iss: "https://access.example.test", aud: ["a".repeat(64)], iat: now, exp: now + 300 };
    const input = [{ alg: "RS256" }, claims].map(part => Buffer.from(JSON.stringify(part)).toString("base64url")).join(".");
    assertion = input + "." + sign("RSA-SHA256", Buffer.from(input), key).toString("base64url");

    await new Promise<void>(done => origin.listen(0, "127.0.0.1", done));
    targetHost = "127.0.0.1:" + (origin.address() as AddressInfo).port;
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("VITE_GUARDIAN_AUTH_MODE", "remote");
    vi.stubEnv("VITE_PRIVATE_PREVIEW", "true");
    vi.stubEnv("__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS", air);
    vi.stubEnv("VITE_PROXY_TARGET", "http://" + targetHost);
    vi.stubEnv("VITE_GUARDIAN_DEV_API_KEY", "must-stay-out-of-native-requests");
    dist = await mkdtemp(resolve(tmpdir(), "vite-air-projects-"));
    proxy = await preview({
      configFile: VITE_CONFIG_PATH, envFile: false, logLevel: "silent",
      build: { outDir: dist }, preview: { host: "127.0.0.1", port: 0, open: false },
    });
  });

  afterAll(async () => {
    try {
      await proxy?.close();
    } finally {
      await new Promise<void>(done => origin.close(() => done()));
      vi.unstubAllEnvs();
      if (dist) await rm(dist, { recursive: true, force: true });
    }
  });

  async function forward(method: string, path: string, headers: Record<string, string>) {
    const port = (proxy.httpServer.address() as AddressInfo).port;
    const status = await new Promise<number | undefined>((done, reject) => {
      request({ host: "127.0.0.1", port, method, path, headers, agent: false }, res => {
        res.on("error", reject).on("end", () => done(res.statusCode)).resume();
      }).on("error", reject).end();
    });
    expect(status).toBe(204);
    expect(observed).toHaveLength(1);
    return observed.pop()!;
  }

  it.each([
    [air, "/api/projects", undefined],
    [air + ":443", "/api/projects?limit=2", "Bearer oauth:fixture"],
  ] as const)("preserves the native read through %s%s", async (host, path, authorization) => {
    const received = await forward("GET", path, {
      Host: host, ...account, "Cf-Access-Jwt-Assertion": assertion,
      ...(authorization && { Authorization: authorization }),
    });
    expect(received.path).toBe(path);
    expect(received.headers.host).toBe(host);
    expect(received.headers["cf-access-jwt-assertion"] === assertion).toBe(true);
    expect(received.headers["x-guardian-account-session"]).toBe("fixture-account");
    expect(received.headers.authorization).toBe(authorization);
    expect(received.headers["x-api-key"]).toBeUndefined();
    expect(received.headers["x-guardian-key"]).toBeUndefined();
  });

  it.each([
    [air, "/api/auth/scout/handoff", air],
    ["localhost", "/api/auth/scout/handoff", undefined],
    [air, "/api/auth/scout/profile", undefined],
  ])("preserves Air host only for its native transport on %s%s", async (host, path, expectedHost) => {
    const received = await forward("GET", path, { Host: host, "Cf-Access-Jwt-Assertion": assertion });
    expect(received.path).toBe(path);
    expect(received.headers.host).toBe(expectedHost ?? targetHost);
    expect(received.headers["cf-access-jwt-assertion"]).toBe(assertion);
  });

  it.each([
    ["GET", "/api/projects", { Host: air, Cookie: "gc_session=browser-fixture" }, "/projects"],
    ["GET", "/api/projects?limit=2", { Host: air }, "/api/projects?limit=2"],
    ["POST", "/api/projects", { Host: air, Cookie: "gc_session=browser-fixture" }, "/projects"],
    ["POST", "/api/projects", { Host: air, ...account }, "/projects"],
    ["PATCH", "/api/projects/31", { Host: air, ...account }, "/projects/31"],
    ["GET", "/api/projects/31", { Host: air, ...account }, "/projects/31"],
    ["GET", "/api/projects", { Host: "localhost", "X-Forwarded-Host": air, ...account }, "/projects"],
  ] as const)("keeps the existing upstream route for %s %s", async (method, path, headers, expectedPath) => {
    const received = await forward(method, path, headers);
    expect(received.method).toBe(method);
    expect(received.path).toBe(expectedPath);
    expect(received.headers.host).toBe(targetHost);
  });
});
