// Driven by tests/proofs/cx_det_06b.py. No injected account or Project behavior.
import assert from "node:assert/strict";
import console from "node:console";
import { performance } from "node:perf_hooks";
import process from "node:process";
import { createInterface } from "node:readline";
import { URL } from "node:url";
import { chromium, expect } from "@playwright/test";
import { createServer } from "vite";

const input = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
async function receive(command) {
  if (command) console.log("@" + command);
  const line = await input.next();
  assert(!line.done);
  return JSON.parse(line.value);
}
const tokens = await receive();
assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(process.env.VITE_PROXY_TARGET));
process.chdir("frontend/src");
const entry = `<!doctype html><html><body><div id="root" style="width:360px;height:900px"></div>
<script type="module">
import "/index.css"
import React from "react"
import {createRoot} from "react-dom/client"
import {injectCssVars} from "/theme/index.ts"
import {resolveAuthStateOnBoot, getAuthState} from "/lib/authState.ts"
import {getBackendOutageRemainingMs} from "/lib/api.ts"
import SidebarRoot from "/components/sidebar/SidebarRoot.tsx"
import useProjectsCache from "/components/sidebar/useProjectsCache.ts"
function Mounted() {
  const cache = useProjectsCache()
  React.useLayoutEffect(() => {
    window.observed = {
      auth: getAuthState().status,
      rows: cache.projectList.map(row => ({
        id: Number(row.id), name: row.name, revision: row.updated_at, owner: row.user_id
      })),
      account: cache.accountId, stamp: cache.lastSuccessfulAt, stale: cache.projectsStale
    }
  })
  return React.createElement(SidebarRoot, {
    threads: [], activeId: null, onSelect() {}, onNewChat() {}, projectCache: cache
  })
}
window.fuse = getBackendOutageRemainingMs
injectCssVars()
resolveAuthStateOnBoot()
createRoot(document.getElementById("root")).render(React.createElement(Mounted))
</script></body></html>`;
const server = await createServer({
  logLevel: "error",
  server: { host: "127.0.0.1", port: 0, open: false, hmr: false },
  plugins: [{
    name: "project-observation-fixture",
    configureServer(vite) {
      vite.middlewares.use(async (req, res, next) => {
        if (req.url !== "/observe") return next();
        res.setHeader("Content-Type", "text/html");
        res.end(await vite.transformIndexHtml("/observe", entry));
      });
    },
  }],
});
await server.listen();
const origin = "http://127.0.0.1:" + server.httpServer.address().port;
const browser = await chromium.launch({
  executablePath: "/usr/bin/chromium",
  args: ["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
});
const now = () => Math.round(performance.now());
const log = (...items) => console.log(JSON.stringify([now(), ...items]));
const errors = [];
const traffic = [];
const clients = [];
const R0 = "Copper draft", R1 = "Copper approved", R2 = "Copper complete", other = "Indigo private";
const scope = row => ({ id: row.id, name: row.name, revision: row.revision, owner: row.owner });
const sql = () => receive("sql");

async function client(key) {
  const context = await browser.newContext({ serviceWorkers: "block" });
  const page = await context.newPage();
  page.setDefaultTimeout(10000);
  const user = { page, key, context };
  clients.push(user);
  await page.addInitScript(token => {
    globalThis.sessionStorage.setItem("guardian.auth.token", token);
    globalThis.localStorage.setItem("cfy.sidebarTab", "projects");
  }, tokens[key]);
  page.on("pageerror", e => errors.push(e.name + " " + e.message.slice(0, 175)));
  await context.route("**/*", async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) {
      errors.push("non-fixture request " + url.hostname);
      return route.abort();
    }
    if (!url.pathname.startsWith("/api/")) return route.continue();
    const who = user.key;
    const method = request.method();
    if (!["/api/projects", "/api/projects/1"].includes(url.pathname) ||
        request.headers().authorization !== "Bearer " + tokens[who]) {
      errors.push("unexpected resource or session " + url.pathname);
      return route.abort();
    }
    const event = { who, method, sent: now(), path: url.pathname };
    traffic.push(event);
    const response = await route.fetch({ maxRedirects: 0, timeout: 5000 });
    event.status = response.status();
    event.received = now();
    const data = await response.json();
    if (method === "GET" && response.ok()) {
      event.rows = data.map(r => ({
        id: r.id, owner: r.user_id, name: r.name, revision: r.updated_at,
      }));
      if (data.length !== 1 || data[0].user_id !== who[0].toLowerCase() ||
          (who.startsWith("B") ? JSON.stringify(data).includes("Copper") : JSON.stringify(data).includes("Indigo"))) {
        errors.push("account disclosure");
      }
    }
    if (method === "GET" && !response.ok()) {
      if (/Copper|Indigo|updated_at/.test(JSON.stringify(data))) errors.push("denied details");
    }
    if (method === "PATCH") {
      event.payload = request.postDataJSON();
      if (response.ok()) assert.equal(data.ok, true);
      if (who === "B" && /Copper|updated_at/.test(JSON.stringify(data))) errors.push("foreign detail");
      if (user.lose) {
        user.lose = false;
        event.lost = true;
        log("dropped after response", event);
        return route.abort("failed");
      }
    }
    if (method === "GET" && user.hold) {
      const hold = user.hold;
      user.hold = null;
      hold.captured(event);
      await hold.release;
    }
    event.released = now();
    log("http", event);
    await route.fulfill({ response });
  });
  await page.goto(origin + "/observe", { timeout: 45000 });
  await page.waitForFunction(() => globalThis.window.observed?.stamp, null, { timeout: 30000 });
  assert(await page.evaluate(() => globalThis.document.visibilityState === "visible" && globalThis.navigator.onLine));
  return user;
}

async function observed(user, row, start, limit = 8000) {
  const expected = scope(row);
  const page = user.page;
  await page.waitForFunction(expected => {
    const view = globalThis.window.observed;
    const names = [...globalThis.document.querySelectorAll(".project-tile__label")];
    return view?.auth === "authenticated" && !view.stale && view.account === expected.owner &&
      view.rows.length === 1 && Object.entries(expected).every(([k, v]) => view.rows[0][k] === v) &&
      names.length === 1 && names[0].textContent === expected.name && names[0].offsetWidth > 0;
  }, expected, { timeout: Math.max(1, limit - (now() - start)) });
  const view = await page.evaluate(() => globalThis.window.observed);
  const dom = await page.locator(".project-tile__label").allTextContents();
  const elapsed = now() - start;
  log("cache and DOM", user.key, view, dom, { elapsed, limit });
  assert.deepEqual(dom, [row.name]);
  assert.deepEqual(view.rows, [expected]);
  const read = traffic.findLast(e => e.who === user.key && e.released && e.rows?.[0].revision === row.revision);
  assert(read && read.received - read.sent <= 2000);
  assert(elapsed <= limit);
}

const dialog = user => user.page.getByRole("dialog", { name: "Rename Project" });
async function edit(user, title, next) {
  await user.page.getByRole("button", { name: "Project actions for " + title }).click();
  await user.page.getByText("Rename", { exact: true }).click();
  const field = dialog(user).getByLabel("Name", { exact: true });
  await expect(field).toHaveValue(title, { timeout: 2000 });
  await field.fill(next);
}
async function save(user) {
  await dialog(user).getByRole("button", { name: "Save", exact: true }).click();
}
async function rename(user, old, next, lost = false) {
  await edit(user, old.name, next);
  user.lose = lost;
  const start = now();
  log("pre-submit", user.key, start, old.revision);
  const response = user.page.waitForEvent(lost ? "requestfailed" : "response", event =>
    (lost ? event : event.request()).method() === "PATCH"
  );
  await save(user);
  const result = await response;
  if (!lost) assert.equal(result.status(), 200);
  const patch = traffic.findLast(e => e.method === "PATCH");
  assert.equal(patch.status, 200);
  assert.deepEqual(patch.payload, { name: next, expected_updated_at: old.revision });
  const [row, privateRow] = await sql();
  assert.equal(row.owner, "a");
  assert.equal(row.id, 1);
  assert.equal(row.name, next);
  assert.notEqual(row.xmin, old.xmin);
  assert(Date.parse(row.revision) > Date.parse(old.revision));
  log("committed", row, { elapsed: now() - start, publication: "unclaimed" });
  return { start, row, privateRow };
}
async function control(user, name, revision, expected) {
  const status = await user.page.evaluate(async payload => {
    const { default: api } = await import("/lib/api.ts");
    try {
      return (await api.patch("/api/projects/1", payload)).status;
    } catch (e) {
      return e.response?.status;
    }
  }, { name, expected_updated_at: revision });
  assert.equal(status, expected);
}
async function exercise() {
  const [r0, b0] = await sql();
  assert.equal(r0.name, R0);
  assert.equal(b0.name, other);
  const a1 = await client("A1"), a2 = await client("A2"), b = await client("B");
  await Promise.all([observed(a1, r0, now()), observed(a2, r0, now()), observed(b, b0, now())]);
  await edit(a2, R0, "Obsolete edit");
  const first = await rename(a1, r0, R1);
  assert.deepEqual(first.privateRow, b0);
  // No focus, refresh, visibility or connectivity hint to either session.
  await Promise.all([a1, a2].map(u => observed(u, first.row, first.start)));
  assert.equal(await dialog(a2).getByLabel("Name", { exact: true }).inputValue(), "Obsolete edit");
  await save(a2);
  await dialog(a2).getByText(/Project changed/).waitFor();
  assert(!traffic.some(e => e.method === "PATCH" && e.who === "A2"));
  await dialog(a2).getByText("Cancel").click();
  await control(a1, R1, first.row.revision, 200);
  await control(a2, "Stale write", r0.revision, 409);
  await control(b, "Foreign edit", first.row.revision, 403);
  assert.deepEqual(await sql(), [first.row, b0]);
  log("no-op, stale editor, stale HTTP and foreign HTTP left both rows unchanged");

  // Capture a real pre-commit read, then disconnect while it is in flight.
  let release;
  const captured = new Promise(resolve => {
    a2.hold = { captured: resolve, release: new Promise(r => { release = r; }) };
  });
  const delayed = await Promise.race([
    captured, a2.page.waitForTimeout(8000).then(() => null),
  ]);
  assert.equal(delayed?.rows[0].revision, first.row.revision);
  await a2.context.setOffline(true);
  await a2.page.waitForFunction(() => !globalThis.navigator.onLine && globalThis.window.observed.stale);
  const offline = await a2.page.evaluate(() => globalThis.window.observed);
  const second = await rename(a1, first.row, R2, true);
  assert.deepEqual(second.privateRow, b0);
  assert.deepEqual(await a2.page.evaluate(() => globalThis.window.observed), offline);
  assert.deepEqual(offline.rows, [scope(first.row)]);
  const reconnect = now();
  await a2.context.setOffline(false);
  await a2.page.evaluate(() => {
    for (const name of ["online", "online", "offline", "online"]) globalThis.window.dispatchEvent(new globalThis.Event(name));
    globalThis.document.dispatchEvent(new globalThis.Event("visibilitychange"));
  });
  await observed(a2, second.row, reconnect);
  release();
  await a2.page.waitForFunction(() => !globalThis.window.observed.stale);
  const until = await a1.page.evaluate(() => globalThis.window.fuse());
  assert(until <= 30000);
  log("lost PATCH response, outage fuse ms remaining", until);
  const enabledBy = now() + until;
  await observed(a1, second.row, second.start, 38000);
  assert(now() - enabledBy <= 8000);
  assert(delayed.released > reconnect && delayed.received < second.start);
  assert(traffic.some(e => e.who === "A2" && e.sent >= reconnect &&
    e.released < delayed.released && e.rows?.[0].revision === second.row.revision));
  await observed(a2, second.row, now());
  assert.equal(traffic.filter(e => e.method === "PATCH" && e.payload.name === R2).length, 1);
  assert.deepEqual(await sql(), [second.row, b0]);

  await edit(a2, R2, "Unsubmitted draft");
  const revoke = now();
  assert.equal(await receive("revoke"), true);
  await a2.page.waitForFunction(() => !globalThis.window.observed.rows.length &&
    !globalThis.window.observed.stamp && !globalThis.document.querySelector(".project-tile__label, [role=dialog]") &&
    !globalThis.document.body.textContent.includes("Copper"), null, { timeout: 8000 });
  const elapsed = now() - revoke;
  log("revoked A2 cache, DOM and preview purged", elapsed, await a2.page.evaluate(() => globalThis.window.observed));
  assert(elapsed <= 8000 && traffic.some(e => e.who === "A2" && [401, 403].includes(e.status)));
  a2.key = "B2";
  const change = now();
  await a2.page.evaluate(async token => {
    const { setAuthToken } = await import("/lib/api.ts");
    setAuthToken(token);
  }, tokens.B2);
  await observed(a2, b0, change);
  await observed(b, b0, now());
  await observed(a1, second.row, now());
  assert.deepEqual(await sql(), [second.row, b0]);
  assert.equal(traffic.filter(e => e.method === "PATCH").length, 5);
  assert.deepEqual(errors, []);
  log("PASS two Web sessions, foreign session, recovery and revocation", traffic.length, "requests");
}
try {
  await exercise();
} catch (err) {
  log("failures", errors, "requests", traffic.length);
  for (const { key, page } of clients) {
    log(key, await page.evaluate(() => [globalThis.window.observed, globalThis.document.body.innerText.slice(0, 300)]).catch(() => null));
  }
  throw err;
} finally {
  await browser.close();
  await server.close();
  process.stdin.destroy();
}
