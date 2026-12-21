import process from "node:process";
import console from "node:console";
import { URL } from "node:url";
// Driven by test_structured_document_view_postgres.py. Vite supplies only the
// development boot entry. AppShell, routing, Library and media reads are real.
import { chromium, expect } from "@playwright/test";
import { createServer } from "vite";
import { mkdir, readFile, writeFile } from "node:fs/promises";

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
 import Focused from "/features/workspace/components/FocusedDocumentView.tsx"
 window.presentSelection = (id) => {
      const host = document.body.appendChild(document.createElement("div"));
      const root = createRoot(host);
      const show = resume => root.render(React.createElement(Focused, {
        id, scope: {kind:"project", projectId:1, threadId:null}, resume, onReturn: () => root.unmount(),
        ask: {projectId:1, async open(target, _signal, visits) {
          host.dataset.s3d = JSON.stringify(target);
          root.render(React.createElement("button", {
            style: {position:"fixed",top:12,left:12,zIndex:10000},
            onClick: () => show({projectId:target.projectId,visits})
          },"Resume fixture"));
          return true;
        }},
      }));
      show();
 }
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
async function journey() {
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
  const link = (name) => dialog.getByRole("button", { name, exact: true });
  const rootId = await trigger.locator("..").getAttribute("data-spaces-root");
  const pathFor = (id) => "/api/media/documents/" + id + "/structured";
  const presented = async (name) => {
    await expect(dialog.getByRole("heading", { name, exact: true })).toBeVisible();
    expect(new URL(page.url()).pathname).toBe("/library");
  };
  const openLink = async (label, title) => {
    const id = await link(label).getAttribute("data-document-target");
    expect(id).toBeTruthy();
    const response = page.waitForResponse((res) => new URL(res.url()).pathname === pathFor(id));
    await link(label).press("Enter");
    const view = await (await response).json();
    expect(view.id).toBe(id);
    expect(view.title).toBe(title);
    await presented(title);
    return view;
  };

  if (process.env.S3D_PROJECTION) {
    // Exercise the production focus and eligibility controls against the
    // development media fixture. No chat endpoints run in this fixture.
    await trigger.waitFor();
    const key = await trigger.locator("..").getAttribute("data-spaces-root");
    await page.evaluate((id) => globalThis.presentSelection(id), key);
    await presented("Expedition journal");
    await openLink("Work", "Survey log");
    await page.setViewportSize({ width: 390, height: 812 });
    const table = dialog.getByRole("region", { name: "Survey log records" });
    await table.evaluate((node) => {
      node.scrollLeft = 24;
    });
    expect(await table.evaluate((node) => node.scrollLeft)).toBe(24);
    const record = await openLink("North ridge", "North ridge");
    await shot("selected-record");
    await link("Ask Guardian").click();
    await expect(dialog).toHaveCount(0);
    const resume = page.getByRole("button", { name: "Resume fixture" });
    await expect(resume).toBeInViewport();
    const [current] = await Promise.all([
      page.waitForResponse((res) => new URL(res.url()).pathname === pathFor(record.id)),
      resume.click(),
    ]);
    expect(current.ok()).toBe(true);
    expect((await current.json()).id).toBe(record.id);
    await presented("North ridge");
    await shot("returned-record");
    await link("Back").click();
    await presented("Survey log");
    await expect(link("North ridge")).toBeFocused();
    expect(await table.evaluate((node) => node.scrollLeft)).toBe(24);
    await shot("returned-position");
    await link("Back").click();
    await presented("Expedition journal");
    await expect(link("Work")).toBeFocused();
    expect((await session()).drafts[before.activeTabId]).toBe("Remember the ridge");
    const selected = JSON.parse(await page.locator("[data-s3d]").last().getAttribute("data-s3d"));
    expect(selected.id).toBe(record.id);
    expect(selected.title).toBe(record.title);
    await writeFile(output + "/selection.json", JSON.stringify(selected));
    await shot("returned-root");
    return;
  }
  for (const size of ["desktop", "narrow"]) {
    const desktop = size === "desktop";
    if (!desktop) {
      // Let the responsive Library remount and finish its own discovery
      // before recording the requests initiated by focused interaction.
      const listed = page.waitForResponse((response) =>
        response.url().includes("/media/document-artifacts?")
      );
      await page.setViewportSize({ width: 390, height: 812 });
      await listed;
    }
    await trigger.waitFor();
    requests.length = 0;
    page.on("request", record);
    const initial = page.waitForResponse((res) => new URL(res.url()).pathname === pathFor(rootId));
    await trigger.press("Enter");
    const rootView = await (await initial).json();
    expect(rootView.id).toBe(rootId);
    await expect(focusedHeading).toBeFocused();
    await shot("spaces-" + size);
    const notes = await openLink("Notes", "Field notes");
    expect(notes.id).toBe(rootView.blocks[3].target.id);
    await expect(dialog.getByRole("cell")).toHaveText("Basalt");
    await shot("spaces-" + size + "-nested");
    if (desktop) await page.goBack();
    else await link("Back").click();
    await expect(link("Notes")).toBeFocused();

    const database = await openLink("Work", "Survey log");
    expect(database.kind).toBe("database");
    const table = dialog.getByRole("region");
    await expect(table).toContainText("Unresolved reference");
    await expect(table.getByText(/Unresolved reference/).getByRole("button")).toHaveCount(0);
    for (const name of ["false", "0", "7", "Null", "Empty", "Unavailable"]) {
      await expect(table.getByRole("cell", { name, exact: true })).toBeVisible();
    }
    await shot("spaces-" + size + "-database");
    const scroll = await table.evaluate((node) => {
      node.scrollLeft = 24;
      return node.scrollLeft;
    });
    if (!desktop) expect(scroll).toBeGreaterThan(0);
    const recordView = await openLink("North ridge", "North ridge");
    expect(recordView.id).toBe(database.tables[0].records[0].page.id);
    await expect(dialog).toContainText("read me");
    await shot("spaces-" + size + "-record");
    await link("Back").click();
    await expect(link("North ridge")).toBeFocused();
    expect(await table.evaluate((node) => node.scrollLeft)).toBe(scroll);
    const related = await openLink("Field notes", "Field notes");
    expect(related.id).toBe(notes.id);
    expect(related.id).toBe(database.tables[0].records[0].cells[0].links[0].id);
    await link("Return to root").click();
    await expect(link("Work")).toBeFocused();

    const file = rootView.blocks.find((block) => block.asset?.name === "Reference copy.pdf").asset;
    const attachmentPath = pathFor(rootId) + "/attachments/" + file.key;
    const downloaded = page.waitForEvent("download");
    await link("Download Reference copy.pdf").click();
    const pdf = await downloaded;
    expect(pdf.suggestedFilename()).toBe(file.name);
    expect((await readFile(await pdf.path())).toString()).toBe(
      "%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
    );
    await expect(dialog).toContainText("Unavailable (policy excluded)");
    await expect(link("Download Map.pdf")).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(trigger).toBeFocused();
    await expect(library.getByTestId("library-filter-all")).toHaveAttribute(
      "aria-selected",
      "true"
    );
    page.off("request", record);
    // Only scoped discovery, canonical reads and existing shell health and event polling.
    const allowed = new Set([
      "/api/events",
      "/api/health/llm",
      "/api/health/chat",
      "/api/media/document-artifacts",
      attachmentPath,
      ...[rootId, notes.id, database.id, recordView.id].map(pathFor),
    ]);
    expect(requests.filter(([method, path]) => method !== "GET" || !allowed.has(path))).toEqual([]);
    expect(requests.filter(([, path]) => path === attachmentPath)).toHaveLength(1);
    expect(
      requests.filter(([, path]) => path === "/api/media/document-artifacts").length
    ).toBeGreaterThanOrEqual(6);
    expect(await session()).toEqual(before);
  }
  const desktopListing = page.waitForResponse((response) =>
    response.url().includes("/media/document-artifacts?")
  );
  await page.setViewportSize({ width: 1540, height: 1020 });
  await desktopListing;
  await library.getByTestId("library-filter-documents").click();
  await trigger.waitFor();
  await trigger.click();
  await expect(focusedHeading).toBeVisible();
  await page.setViewportSize({ width: 390, height: 812 });
  await expect(returnButton).toBeInViewport();
  await expect(focusedHeading).toBeInViewport();
  expect(await dialog.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
  await shot("spaces-resized");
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

  // Deliver an actual response after its focused visit is retired.
  async function hold(url, start, retire) {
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
      url,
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
    await start();
    await pending;
    await retire();
    resume();
    await finished;
  }
  await trigger.click();
  await presented("Expedition journal");
  const notesId = await link("Notes").getAttribute("data-document-target");
  await hold(
    "**" + pathFor(notesId) + "?offset=0",
    () => link("Notes").click(),
    async () => {
      await link("Back").click();
      await expect(link("Notes")).toBeFocused();
      await openLink("Work", "Survey log");
    }
  );
  await presented("Survey log");
  await link("Return to root").click();
  await expect(link("Work")).toBeFocused();
  const retiredDownloads = [];
  const onDownload = (download) => retiredDownloads.push(download.suggestedFilename());
  page.on("download", onDownload);
  await hold(
    "**/documents/*/structured/attachments/*",
    () => link("Download Field guide.pdf").click(),
    async () => {
      await openLink("Notes", "Field notes");
    }
  );
  await presented("Field notes");
  await returnButton.click();
  await expect(trigger).toBeFocused();
  await hold(
    "**/documents/*/structured?offset=0",
    () => trigger.click(),
    async () => {
      await page.goBack();
      await expect(dialog).toHaveCount(0);
    }
  );
  await expect(trigger).toBeFocused();
  await expect(article).toHaveCount(0);
  page.off("download", onDownload);
  expect(retiredDownloads).toEqual([]);
  expect(await session()).toEqual(before);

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
  await openLink("Notes", "Field notes");
  await page.evaluate(async () => {
    const auth = await import("/lib/authState.ts");
    auth.markAuthUnauthenticatedFrom401();
  });
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("Field notes", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Expedition journal", { exact: true })).toHaveCount(0);
  expect(external.filter((host) => host.endsWith(".invalid") || host.includes("notion"))).toEqual(
    []
  );
  expect(errors).toEqual([]);
}

try {
  await journey();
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
