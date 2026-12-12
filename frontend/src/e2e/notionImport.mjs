import { chromium, expect } from "@playwright/test";
import { createServer } from "vite";
import { mkdir, writeFile } from "node:fs/promises";
import process from "node:process";
import console from "node:console";
import { URL } from "node:url";

const output = process.argv[2];
await mkdir(output, { recursive: true });
const server = await createServer({
  cacheDir: output + "/.vite",
  server: { host: "127.0.0.1", port: 5188, open: false },
});
await server.listen();
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH || "/usr/bin/chromium",
});
const page = await browser.newPage({ viewport: { width: 1500, height: 1050 } });
page.setDefaultTimeout(30000);
const shot = (name) =>
  page.screenshot({ path: output + "/" + name + ".png", animations: "disabled" });
const button = (name) => page.getByRole("button", { name, exact: true });
const origin = server.resolvedUrls.local[0];
page.on("pageerror", (e) => console.log(e.message));
page.on("response", (r) => {
  const path = new URL(r.url()).pathname;
  if (r.status() >= 400 || /imports|connections|notion|structured|auth\/login/.test(path))
    console.log(r.status(), path);
});
await page.route("**/*", (route) => {
  const url = new URL(route.request().url());
  return url.protocol.startsWith("http") && url.hostname !== "127.0.0.1"
    ? route.abort()
    : route.continue();
});
try {
  await page.goto(origin + "login");
  await page.locator("#login-username").fill("reader@example.org");
  await page.locator("#login-password").fill("fixture-password");
  await button("ENTER WORKSPACE").click();
  await page.waitForURL(origin);
  await button("Skip for now").click();
  await page.getByTestId("settings-utility-toggle").click({ timeout: 30000 });
  await page.getByRole("tab", { name: "Connectors" }).click();
  await button("Show Notion details").click();
  await expect(page.getByText(/There is no live sync/).first()).toBeVisible();
  await page.getByLabel("Search Notion").fill("survey");
  await button("Search Notion").click();
  await page.getByLabel("Expedition journal · Page").check();
  await page.getByLabel("Survey log · Entire database").check();
  await expect(button("Import selection")).toBeDisabled();
  const destination = page.getByLabel("Destination Project");
  await expect(destination).not.toContainText("Private");
  await expect(destination).not.toContainText("Past");
  await destination.selectOption({ label: "Fieldwork" });
  await shot("selected");
  const submitted = page.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().endsWith("/api/imports/notion")
  );
  await button("Import selection").click();
  const response = await submitted;
  expect(response.status()).toBe(202);
  const accepted = await response.json();
  expect(accepted.status).toBe("queued");
  expect(accepted.replayed).toBe(false);
  await expect(page.getByText("Completed with warnings")).toBeVisible({ timeout: 30000 });
  await expect(page.getByText("Some attachments are unavailable.")).toBeVisible();
  await expect(page.getByText("Some content could not be captured.")).toBeVisible();
  await shot("published");
  const payload = response.request().postDataJSON();
  const headers = { Authorization: await response.request().headerValue("authorization") };
  const replay = await page.request.post(response.url(), { headers, data: payload });
  expect(await replay.json()).toMatchObject({
    job_id: accepted.job_id,
    replayed: true,
    status: "completed_with_warnings",
  });
  expect(
    (
      await page.request.post(response.url(), {
        headers,
        data: { ...payload, roots: payload.roots.slice(1) },
      })
    ).status()
  ).toBe(409);
  const localRead = () =>
    page.waitForResponse(
      (r) => r.ok() && /\/api\/media\/documents\/[^/]+\/structured$/.test(new URL(r.url()).pathname)
    );
  const firstRead = localRead();
  await button("Open Expedition journal").click();
  const canonical = new URL((await firstRead).url()).pathname;
  const article = page.locator("article.structured-document");
  await expect(article).toContainText("April survey");
  await shot("inspector");
  const disconnected = await page.request.post(origin + "api/connect/notion/disconnect", {
    headers,
  });
  expect(disconnected.ok()).toBe(true);
  await writeFile(output + "/disconnected", "");
  await page.goto(origin + "library");
  const library = page.getByTestId("library-primary-frame");
  await library.getByTestId("library-filter-documents").click();
  await expect(library.getByLabel("ordinary.txt", { exact: true }).first()).toBeVisible();
  const offlineRead = localRead();
  await library.getByLabel("Expedition journal", { exact: true }).first().click();
  await expect(article).toContainText("April survey");
  expect(new URL((await offlineRead).url()).pathname).toBe(canonical);
  await expect(article).toContainText("Map.pdf");
  await shot("offline");
} catch (error) {
  await shot("failure");
  console.log((await page.locator("body").innerText()).slice(-1000));
  throw error;
} finally {
  await browser.close();
  await server.close();
}
