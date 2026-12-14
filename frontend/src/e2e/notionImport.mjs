import { chromium, expect } from "@playwright/test";
import { createServer } from "vite";
import { access as fileAccess, mkdir, writeFile } from "node:fs/promises";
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
  if (
    r.status() >= 400 ||
    path.endsWith("/events") ||
    /\/api\/chat|guardian-access|imports|connections|notion|structured|auth\/login/.test(path)
  )
    console.log(r.status(), path);
});
await page.route("**/*", (route) => {
  const url = new URL(route.request().url());
  return url.protocol.startsWith("http") && url.hostname !== "127.0.0.1"
    ? route.abort()
    : route.continue();
});
async function journey() {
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
  if (process.env.S3D) {
    // Seed only an empty, existing Project conversation. All turns, document
    // choices, permission changes and completion requests go through the UI.
    const created = await page.request.post(origin + "api/chat/threads", {
      headers,
      data: {
        title: "Ridge survey",
        project_id: Number(process.env.Q5B_PROJECT),
        source_mode: "project",
      },
    });
    expect(created.ok()).toBe(true);
    const { id } = await created.json();
    await page.goto(origin + "chat/" + id);
    const composer = page.getByTestId("composer-textarea");
    await expect(page.getByText("This thread is ready. Start the conversation below.")).toBeVisible(
      { timeout: 20000 }
    );
    await page.getByTestId("sidebar-projects-tab").click();
    await page.getByText("Fieldwork", { exact: true }).first().click();
    await expect(page.getByText("Ridge survey", { exact: true }).first()).toBeVisible();
    const question = "What is South count?";
    await composer.fill(question);
    const dlg = page.getByRole("dialog", { name: "Spaces document" });
    const askButton = dlg.getByRole("button", { name: "Ask Guardian" });
    const permitted = dlg.getByRole("checkbox", { name: "Available to Guardian in Fieldwork" });
    const tile = page.getByRole("region", { name: "Selected for this question" });
    const continuity = Boolean(process.env.S4);
    const steps = [];
    const sent = [];
    const changes = [];
    page.on("request", (r) => {
      const path = new URL(r.url()).pathname;
      if (r.method() === "POST" && path === "/api/chat/" + id + "/complete")
        sent.push(r.postDataJSON());
      if (r.method() === "PUT" && path.endsWith("guardian-access"))
        changes.push(r.postDataJSON().enabled);
    });
    async function visit() {
      await page
        .getByRole("button", { name: "Library", exact: true })
        .first()
        .click({ timeout: 8000 });
      const shelf = page.getByTestId("library-primary-frame");
      await page.getByTestId("sidebar-projects-tab").click();
      await page.getByText("Fieldwork", { exact: true }).first().click();
      await shelf.getByTestId("library-filter-documents").click();
      await shelf
        .locator("[data-spaces-root]")
        .filter({
          has: page.getByRole("button", { name: /^(Open )?Expedition journal( in Workspace)?$/ }),
        })
        .getByRole("button", { name: "Open in Spaces" })
        .click({ timeout: 10000 });
      await dlg.getByRole("button", { name: "Work", exact: true }).click();
      const link = dlg.getByRole("button", { name: "North ridge", exact: true });
      await link.waitFor();
      const key = await link.getAttribute("data-document-target");
      await link.click();
      await expect(dlg).toContainText("PRIVATE_PROBE");
      return key;
    }
    const north = await visit();
    // Repeat the same authenticated journey with the reader, composer,
    // results and final Library return all at the narrow breakpoint.
    const narrow = continuity && process.env.S5_NARROW === "1";
    if (narrow) await page.setViewportSize({ width: 390, height: 844 });
    const mark = (name) => writeFile(output + "/" + name, "");
    const gate = (name) =>
      expect
        .poll(
          () =>
            fileAccess(output + "/" + name).then(
              () => true,
              () => false
            ),
          { timeout: 45000 }
        )
        .toBe(true);
    const back = dlg.getByRole("button", { name: "Back", exact: true });
    const toChat = async () => {
      await dlg.getByRole("button", { name: "Back to Guardian" }).click();
      await expect(dlg).toHaveCount(0);
      await expect(tile).toHaveCount(0);
      expect(new URL(page.url()).pathname).toBe("/chat/" + id);
    };
    async function returnToDocument(phase) {
      console.log("S4 step", phase);
      const read = page.waitForResponse(
        (r) =>
          r.ok() && new URL(r.url()).pathname === "/api/media/documents/" + north + "/structured"
      );
      await page.getByRole("button", { name: /Return to document/ }).click();
      expect((await (await read).json()).id).toBe(north);
      await expect(dlg.getByRole("heading", { name: "North ridge" })).toBeVisible();
      await expect(dlg).toContainText("PRIVATE_PROBE");
      await expect(back).toBeVisible();
      await expect(permitted).toBeVisible();
      steps.push({ phase, id: north, width: page.viewportSize().width });
      await shot("return-" + phase);
    }
    expect(north).toBeTruthy();
    await expect(permitted).not.toBeChecked();
    await expect(askButton).toBeDisabled();
    expect(changes).toEqual([]);
    await shot("reading");
    await permitted.click();
    await expect(dlg).toContainText("Indexing pending");
    await expect(askButton).toBeDisabled();
    await shot("pending");
    await writeFile(output + "/start-indexing", "");
    await expect(dlg).toContainText("Index ready", { timeout: 60000 });
    await expect(askButton).toBeEnabled();
    await dlg.getByRole("button", { name: "Back", exact: true }).click();
    await dlg.getByRole("button", { name: "South ridge", exact: true }).click();
    await expect(permitted).not.toBeChecked();
    await permitted.click();
    await expect(dlg).toContainText("Index ready", { timeout: 60000 });
    await dlg.getByRole("button", { name: "Back", exact: true }).click();
    await dlg.getByRole("button", { name: "North ridge", exact: true }).click();
    const disconnected = await page.request.post(origin + "api/connect/notion/disconnect", {
      headers,
    });
    expect(disconnected.ok()).toBe(true);
    await writeFile(output + "/disconnected", "");
    async function handoff() {
      await expect(askButton).toBeEnabled();
      await shot("ready");
      await askButton.click();
      await expect(tile).toContainText("North ridge", { timeout: 10000 });
      await expect(tile).toContainText("Fieldwork");
      if (page.viewportSize().width > 600)
        await expect(page.getByText("Fieldwork", { exact: true }).first()).toBeVisible();
      expect(new URL(page.url()).pathname).toBe("/chat/" + id);
      await expect(composer).toHaveValue(question);
    }
    await handoff();
    await shot("review");
    await button("Remove selected document").click();
    await expect(tile).toHaveCount(0);
    await expect(composer).toHaveValue(question);
    expect(changes).toEqual([true, true]);
    expect(sent).toEqual([]);
    if (continuity) {
      await returnToDocument("removed");
      await expect(permitted).toBeChecked();
    } else expect(await visit()).toBe(north);
    await handoff();
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(tile).toBeVisible();
    await expect(page.getByRole("button", { name: /Return to document/ })).toBeVisible({
      timeout: 15000,
    });
    await expect(page.getByText("This thread is ready. Start the conversation below.")).toBeVisible(
      { timeout: 15000 }
    );
    await shot("narrow-review");
    if (continuity) {
      await returnToDocument("narrow");
      await toChat();
      await expect(composer).toHaveValue(question);
      await returnToDocument("reselect");
      await handoff();
    }
    if (narrow) {
      await expect(tile).toContainText("Fieldwork");
    } else {
      await page.setViewportSize({ width: 1500, height: 1050 });
      // Allow the desktop conversation and its thread history to remount.
      await expect(page.getByText("Fieldwork", { exact: true }).first()).toBeVisible();
    }
    await expect(
      page.getByText("This thread is ready. Start the conversation below.")
    ).toBeVisible();
    await expect(tile).toContainText("North ridge");
    const receipts = [];
    async function send(text, selected) {
      await expect(button("Send")).toBeEnabled({ timeout: 15000 });
      await expect(composer).toHaveValue(text);
      const posted = (suffix) =>
        page.waitForResponse(
          (r) =>
            new URL(r.url()).pathname === "/api/chat/" + id + suffix &&
            r.request().method() === "POST",
          { timeout: 20000 }
        );
      const [turn, response] = await Promise.all([
        posted("/messages"),
        posted("/complete"),
        button("Send").click(),
      ]);
      expect(turn.ok(), "authored message " + turn.status()).toBe(true);
      expect(turn.request().postDataJSON().content).toBe(text);
      const mid = (await turn.json()).message.id;
      expect(response.ok(), await response.text()).toBe(true);
      const requested = response.request().postDataJSON();
      if (selected) {
        expect(requested.structured_document).toEqual({ document_id: north });
        expect(requested.expected_message_id).toBe(mid);
      } else expect(requested.structured_document).toBeUndefined();
      const { task_id, request_id } = await response.json();
      const receipt = { mid, task_id, request_id, requested };
      receipts.push(receipt);
      console.log("Browser receipt", JSON.stringify(receipt));
      await expect(tile).toHaveCount(0);
      await expect(composer).toHaveValue("");
    }
    if (continuity) {
      // Hold the real outbound POST. Forward it once without changing its body.
      const pending = Promise.withResolvers();
      const resume = Promise.withResolvers();
      await page.route(
        "**/api/chat/" + id + "/complete",
        async (route) => {
          pending.resolve();
          await resume.promise;
          await route.continue();
        },
        { times: 1 }
      );
      const sending = send(question, true);
      await Promise.race([pending.promise, sending]);
      await returnToDocument("admission");
      await toChat();
      resume.resolve();
      await sending;
      // The worker cannot consume this accepted task until the UI returns.
      await returnToDocument("queued");
      await back.click();
      await expect(dlg.getByRole("button", { name: "North ridge", exact: true })).toBeFocused();
      await expect(dlg.getByRole("heading", { name: "Survey log" })).toBeVisible();
      await shot("restored-table");
      await toChat();
      await mark("start-chat");
      await gate("streaming");
      await returnToDocument("streaming");
      await mark("finish-stream");
      await expect
        .poll(
          async () =>
            (
              await (
                await page.request.get(origin + "api/chat/" + id + "/messages", { headers })
              ).json()
            ).messages.some((m) => m.role === "assistant" && m.content === "Captured"),
          { timeout: 30000 }
        )
        .toBe(true);
      await expect(dlg).toBeVisible();
      await toChat();
    } else await send(question, true);
    await expect(page.getByText(/Evidence used · North ridge · values\/Count/)).toBeVisible({
      timeout: 30000,
    });
    await shot("evidence");
    if (narrow) {
      // The receipt can arrive while the thread is still hydrating.
      await expect(page.getByTestId("chat-loading")).toHaveCount(0);
      await expect(page.getByText("Captured", { exact: true })).toHaveCount(1);
      await shot("settled-evidence");
    }
    if (continuity) {
      await returnToDocument("completed");
      await toChat();
      await expect(page.getByText(/Evidence used · North ridge · values/)).toBeVisible();
    }
    await composer.fill(question);
    await send(question, false);
    // A blank composer does not prove completion. Await both saved replies
    // before leaving the tab and attempting another authored turn.
    await expect
      .poll(
        async () => {
          const history = await page.request.get(origin + "api/chat/" + id + "/messages", {
            headers,
          });
          return (await history.json()).messages?.filter(
            (m) => m.role === "assistant" && m.content === "Captured"
          ).length;
        },
        { timeout: 45000 }
      )
      .toBe(2);
    await composer.fill(question);
    await expect(button("Send")).toBeEnabled({ timeout: 30000 });
    if (continuity) await returnToDocument("ordinary");
    else expect(await visit()).toBe(north);
    await handoff();
    await composer.fill("Quasar?");
    await send("Quasar?", true);
    await expect(page.getByText(/No relevant passage fit/).first()).toBeVisible({ timeout: 25000 });
    await expect(page.getByText(/Provider error: try again/i)).toHaveCount(0);
    await shot("insufficient");
    expect(sent).toHaveLength(3);
    let transcript;
    await composer.fill(question);
    await expect(button("Send")).toBeEnabled({ timeout: 15000 });
    if (continuity) {
      await returnToDocument("failed");
      await handoff();
      await send(question, true);
      await gate("cancelling");
      const cancelled = page.waitForResponse((r) =>
        r.url().endsWith("/api/tasks/" + receipts[3].task_id + "/cancel")
      );
      await button("Stop").click();
      // The unmodified internal profile exposes task events, but no Stop POST.
      // A refused Stop must leave the request active and observable.
      expect((await cancelled).status()).toBe(404);
      await expect(page.getByText(/stop request could not be confirmed/i)).toBeVisible();
      await shot("stop-unconfirmed");
      await mark("finish-cancel");
      await expect(page.getByText("Question cancelled.", { exact: true })).toBeVisible({
        timeout: 20000,
      });
      await shot("transport-cancelled");
      await returnToDocument("cancelled");
      const history = await page.request.get(origin + "api/chat/" + id + "/messages", { headers });
      transcript = (await history.json()).messages.map(({ id, role, content }) => ({
        id,
        role,
        content,
      }));
      expect(transcript.filter((m) => m.role === "user").map((m) => m.id)).toEqual(
        receipts.map((r) => r.mid)
      );
      expect(transcript.filter((m) => m.role === "assistant").map((m) => m.content)).toEqual([
        "Captured",
        "Captured",
      ]);
    } else expect(await visit()).toBe(north);
    await writeFile(
      output + "/receipts.json",
      JSON.stringify({ north, id, receipts, transcript, steps }, null, 2)
    );
    await expect(permitted).toBeChecked();
    await permitted.click();
    await expect(dlg).toContainText("Reading only");
    await expect(askButton).toBeDisabled();
    await expect(dlg).toContainText("PRIVATE_PROBE");
    await shot("withdrawn");
    if (continuity) {
      await toChat();
      await returnToDocument("withdrawn");
      await expect(permitted).not.toBeChecked();
      await expect(askButton).toBeDisabled();
    }
    await dlg.getByRole("button", { name: "Back", exact: true }).click();
    await dlg.getByRole("button", { name: "South ridge", exact: true }).click();
    await expect(permitted).toBeChecked();
    await permitted.click();
    await expect(dlg).toContainText("Reading only");
    expect(changes).toEqual([true, true, false, false]);
    if (continuity) {
      await dlg.getByRole("button", { name: "Back to Library" }).click();
      const shelf = page.getByTestId("library-primary-frame");
      await expect(shelf.getByTestId("library-filter-documents")).toHaveAttribute(
        "aria-selected",
        "true"
      );
      await expect(
        shelf
          .locator("[data-spaces-root]")
          .filter({ hasText: "Expedition journal" })
          .getByRole("button", { name: "Open in Spaces" })
      ).toBeFocused();
      await shot("returned-library");
      expect(sent).toHaveLength(4);
    }
    return;
  }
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
  const access = article.getByRole("checkbox", { name: "Available to Guardian in Fieldwork" });
  await expect(access).not.toBeChecked();
  await expect(article).toContainText("Reading only");
  const question = "What is North count?";
  async function ask(content, label) {
    const created = await page.request.post(origin + "api/chat/threads", {
      headers,
      data: {
        title: label,
        project_id: Number(process.env.Q5B_PROJECT),
        source_mode: "project",
      },
    });
    expect(created.ok(), await created.text()).toBeTruthy();
    const { id } = await created.json();
    console.log("asking", label, id);
    const chat = page;
    try {
      // Wait for the app's own thread hydration before editing its draft.
      const [history] = await Promise.all([
        chat.waitForResponse(
          (r) =>
            new URL(r.url()).pathname === `/api/chat/${id}/messages` &&
            r.request().method() === "GET"
        ),
        chat.goto(origin + "chat/" + id),
      ]);
      expect(history.ok()).toBe(true);
      await expect(
        chat.getByText("This thread is ready. Start the conversation below.")
      ).toBeVisible();
      const composer = chat.getByTestId("composer-textarea");
      await composer.fill(content);
      await expect(button("Send")).toBeEnabled();
      await expect(composer).toHaveValue(content);
      const completed = chat.waitForResponse(
        (r) => new URL(r.url()).pathname === `/api/chat/${id}/complete`,
        { timeout: 20000 }
      );
      await composer.press("Enter");
      const result = await completed;
      expect(result.ok(), await result.text()).toBeTruthy();
      await expect
        .poll(
          async () => {
            const history = await page.request.get(origin + `api/chat/${id}/messages`, { headers });
            return (await history.json()).messages?.some(
              (m) => m.role === "assistant" && m.content === "Captured"
            );
          },
          { timeout: 45000 }
        )
        .toBe(true);
    } catch (e) {
      console.log((await chat.locator("body").innerText()).slice(-800));
      await chat.screenshot({ path: output + "/chat-failure.png" });
      throw e;
    }
  }
  async function reopenRecord() {
    await page.goto(origin + "library");
    const shelf = page.getByTestId("library-primary-frame");
    await shelf.getByTestId("library-filter-documents").click();
    await shelf.getByLabel("Expedition journal", { exact: true }).first().click();
    await button("Work").click();
    await button("North ridge").click();
    await expect(article).toContainText("PRIVATE_PROBE");
  }
  if (process.env.Q5B_PROJECT) {
    await button("Work").click();
    await button("North ridge").click();
    await expect(article.getByRole("heading", { name: "North ridge" })).toBeVisible();
    await expect(article).toContainText("Reading only");
    await shot("before");
    await ask(question, "Before selection");
    await reopenRecord();
    await access.click();
    await expect(article).toContainText("Index ready", { timeout: 60000 });
    await shot("ready");
  }
  const disconnected = await page.request.post(origin + "api/connect/notion/disconnect", {
    headers,
  });
  expect(disconnected.ok()).toBe(true);
  await writeFile(output + "/disconnected", "");
  if (process.env.Q5B_PROJECT) {
    await ask(question, "Selected");
    await ask("Was North visited?", "Boolean");
    await ask("What are North instructions?", "Untrusted");
    await reopenRecord();
    await expect(access).toBeChecked();
    await access.click();
    await expect(article).toContainText("Reading only");
    await shot("withdrawn");
    await ask(question, "Withdrawn");
  }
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
  if (process.env.Q5B_PROJECT) {
    await button("Work").click();
    await button("North ridge").click();
    await expect(article).toContainText("PRIVATE_PROBE");
    await expect(article).toContainText("Reading only");
  }
}

try {
  await journey();
} catch (error) {
  await shot("failure");
  console.log((await page.locator("body").innerText()).slice(-1000));
  throw error;
} finally {
  await browser.close();
  await server.close();
}
