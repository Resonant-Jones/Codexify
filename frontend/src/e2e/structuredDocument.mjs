import process from "node:process";
import console from "node:console";
import { URL } from "node:url";
// Driven by test_structured_document_view_postgres.py. Vite supplies only the
// development boot entry. AppShell, routing, Library and media reads are real.
import { chromium, expect } from "@playwright/test";
import { createServer } from "vite";
import { mkdir, readFile } from "node:fs/promises";

const output = process.argv[2];
await mkdir(output, { recursive: true });
const server = await createServer({
  server: { host: "127.0.0.1", port: 5179, open: false },
  plugins: [
    {
      name: "structured-reading-proof",
      configureServer(vite) {
        vite.middlewares.use(async (req, res, next) => {
          if (req.url !== "/library") return next();
          res.setHeader("Content-Type", "text/html");
          res.end(
            await vite.transformIndexHtml(
              "/library",
              `<!doctype html><html><body><div id="root"></div>
 <script type="module">
 import "/index.css"
 import "/styles/interaction.css"
 import React from "react"
 import {createRoot} from "react-dom/client"
 import {injectCssVars} from "/theme/index.ts"
 import {resolveAuthStateOnBoot} from "/lib/authState.ts"
 import AppShell from "/components/persona/layout/AppShell.tsx"
 injectCssVars()
 resolveAuthStateOnBoot()
 createRoot(document.getElementById("root")).render(React.createElement(AppShell))
 </script></body></html>`
            )
          );
        });
      },
    },
  ],
});
await server.listen();
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH || "/usr/bin/chromium",
});
const page = await browser.newPage({
  viewport: { width: 1540, height: 1020 },
  colorScheme: "light",
});
page.setDefaultTimeout(12000);
page.setDefaultNavigationTimeout(60000);
const shot = (name) =>
  page.screenshot({ path: output + "/" + name + ".png", animations: "disabled" });
const errors = [];
page.on("pageerror", (e) => errors.push(e.stack || e.message));
page.on("response", (res) => {
  if (res.status() >= 400 || res.url().includes("/media/")) console.log(res.status(), res.url());
});
const article = page.locator("article.structured-document");
const button = (name) => article.getByRole("button", { name, exact: true });
const heading = (name) =>
  expect(article.getByRole("heading", { name, exact: true })).toBeVisible({ timeout: 12000 });
const external = [];
await page.route("**/*", async (route) => {
  const url = new URL(route.request().url());
  if (url.protocol.startsWith("http") && url.hostname !== "127.0.0.1") {
    external.push(url.hostname);
    return route.abort();
  }
  return route.continue();
});
try {
  await page.goto(server.resolvedUrls.local[0] + "library");
  const library = page.getByTestId("library-primary-frame");
  const root = library.getByLabel("Expedition journal", { exact: true }).first();
  await root.waitFor({ timeout: 35000 });
  const dialog = page.getByRole("dialog", { name: "Spaces document" });
  const trigger = library
    .locator("[data-spaces-root]")
    .filter({
      has: page.getByRole("button", { name: /^(Open )?Expedition journal( in Workspace)?$/ }),
    })
    .getByRole("button", { name: "Open in Spaces" });
  const session = () =>
    page.evaluate(async () => {
      const { SessionSpine } = await import("/state/session/SessionSpine.ts");
      return SessionSpine.getRegisteredSpine().getSnapshot();
    });
  // The G4 Guardian fixture mounts Projects and media only. Exercise a real
  // registered chat session without requiring a chat or persistence endpoint.
  await page.evaluate(async () => {
    const { SessionSpine } = await import("/state/session/SessionSpine.ts");
    const { InMemorySessionStateStore } = await import("/state/session/SessionStateStore.ts");
    const spine = new SessionSpine({
      userId: "a",
      deviceId: "browser",
      store: new InMemorySessionStateStore(),
    });
    await spine.hydrate({ threadId: "42", title: "Unsent notes" });
    spine.tabSetDraft(spine.getActiveTabId(), "Remember the ridge");
  });
  const before = await session();
  expect(before.drafts[before.activeTabId]).toBe("Remember the ridge");
  const requests = [];
  const record = (request) => {
    const url = new URL(request.url());
    if (url.pathname.startsWith("/api/")) requests.push([request.method(), url.pathname]);
  };
  const focusedHeading = dialog.getByRole("heading", { name: "Expedition journal" });
  const returnButton = dialog.getByRole("button", { name: "Back to Library" });
  await trigger.waitFor();
  await expect(
    library
      .locator("[data-spaces-root]")
      .filter({ has: page.getByLabel("ordinary.txt", { exact: true }) })
  ).toHaveCount(0);
  page.on("request", record);
  await trigger.press("Enter");
  await expect(focusedHeading).toBeFocused();
  await shot("spaces-desktop");
  await dialog.getByRole("button", { name: "Notes", exact: true }).press("Enter");
  await expect(dialog.getByRole("status")).toContainText("Library preview");
  await expect(focusedHeading).toBeVisible();
  expect(new URL(page.url()).pathname).toBe("/library");
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await expect(library.getByTestId("library-filter-all")).toHaveAttribute("aria-selected", "true");
  page.off("request", record);
  // The shell independently reconnects the existing event stream.
  expect(
    requests.filter(([method, path]) => !(method === "GET" && path === "/api/events"))
  ).toEqual([
    ["GET", "/api/media/document-artifacts"],
    ["GET", expect.stringMatching(/^\/api\/media\/documents\/[^/]+\/structured$/)],
  ]);
  await library.getByTestId("library-filter-documents").click();
  await trigger.waitFor();
  await trigger.click();
  await expect(focusedHeading).toBeVisible();
  await page.setViewportSize({ width: 390, height: 812 });
  await expect(returnButton).toBeInViewport();
  await expect(focusedHeading).toBeInViewport();
  expect(await dialog.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
  await shot("spaces-narrow");
  await returnButton.click();
  await expect(trigger).toBeFocused();
  await expect(library.getByTestId("library-filter-documents")).toHaveAttribute(
    "aria-selected",
    "true"
  );
  expect(await session()).toEqual(before);
  await trigger.click();
  await expect(focusedHeading).toBeVisible();
  await page.setViewportSize({ width: 1540, height: 1020 });
  await returnButton.click();
  await expect(trigger).toBeFocused();
  await expect(library.getByTestId("library-filter-documents")).toHaveAttribute(
    "aria-selected",
    "true"
  );

  // Hold a real Guardian response across dismissal. It may never reopen the retired root.
  let resume;
  const held = new Promise((resolve) => {
    resume = resolve;
  });
  let delivered;
  const finished = new Promise((resolve) => {
    delivered = resolve;
  });
  let received;
  const pending = new Promise((resolve) => {
    received = resolve;
  });
  await page.route(
    "**/documents/*/structured?offset=0",
    async (route) => {
      const response = await route.fetch();
      expect(response.ok()).toBe(true);
      received();
      await held;
      await route.fulfill({ response });
      delivered();
    },
    { times: 1 }
  );
  await trigger.click();
  await pending;
  await page.goBack();
  await expect(dialog).toHaveCount(0);
  resume();
  await finished;
  await expect(trigger).toBeFocused();
  await expect(article).toHaveCount(0);

  await root.waitFor();
  await shot("library");
  await root.click();
  await heading("Expedition journal");
  await expect(article).toContainText("Unsupported block");
  await expect(article).toContainText("Map.pdf");
  await expect(article).toContainText("Unavailable");
  await expect(article).toContainText("Edition 2");
  await expect(article.getByRole("checkbox")).toBeChecked();
  await expect(article.locator("strong")).toHaveText("Observations");
  await expect(page.locator("html")).not.toHaveClass(/dark/);
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(button("Notes")).toBeFocused();
  await shot("light-keyboard");
  const downloaded = page.waitForEvent("download");
  await button("Download Reference copy.pdf").click();
  const download = await downloaded;
  expect(download.suggestedFilename()).toBe("Reference copy.pdf");
  expect((await readFile(await download.path())).toString()).toBe(
    "%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
  );
  await download.saveAs(output + "/verified.pdf");
  await button("Notes").press("Enter");
  await heading("Field notes");
  await expect(article.getByRole("cell")).toHaveText("Basalt");
  await expect(article.locator("pre code")).toContainText("<script>");
  await expect(article.locator("script")).toHaveCount(0);
  await shot("nested");
  await button("← Back to Expedition journal").click();
  await heading("Expedition journal");
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(page.locator("html")).toHaveClass(/dark/);
  await shot("dark");
  await button("Work").click();
  await heading("Survey log");
  await expect(article).toContainText("Unresolved reference");
  await expect(article.getByRole("cell", { name: "false" })).toBeVisible();
  for (const label of ["Empty", "0", "7", "Unavailable"]) {
    await expect(article.getByRole("cell", { name: label, exact: true })).toBeVisible();
  }
  await shot("database");
  const region = article.getByRole("region");
  await region.focus();
  await region.press("End");
  await expect(article.getByRole("cell", { name: "Null", exact: true })).toBeVisible();
  await region.evaluate((element) => {
    element.scrollLeft = element.scrollWidth;
  });
  await shot("properties");
  await button("North ridge").press("Enter");
  await heading("North ridge");
  await expect(article).toContainText("read me");
  await shot("record");
  await page.getByLabel("ordinary.txt", { exact: true }).first().click();
  await expect(page.getByTestId("workspace-document-text")).toHaveText("Hello");
  await shot("ordinary");
  await page.goto(server.resolvedUrls.local[0] + "library");
  await root.click({ button: "right" });
  await page.getByRole("menuitem", { name: "Open in Spaces" }).click();
  await expect(focusedHeading).toBeVisible();
  await page.evaluate(async () => {
    const auth = await import("/lib/authState.ts");
    auth.markAuthUnauthenticatedFrom401();
  });
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("Expedition journal", { exact: true })).toHaveCount(0);
  expect(external.filter((host) => host.endsWith(".invalid") || host.includes("notion"))).toEqual(
    []
  );
  expect(errors).toEqual([]);
} catch (e) {
  console.error(
    errors,
    await page
      .locator("body")
      .innerText()
      .then((t) => t.slice(0, 900))
  );
  await shot("failed");
  throw e;
} finally {
  await browser.close();
  await server.close();
}
