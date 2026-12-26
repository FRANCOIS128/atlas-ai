import assert from "node:assert/strict";
import { join } from "node:path";
import { chromium } from "playwright";
import { readInput, signIn } from "./support.mjs";

const { credentials, files, questions, waitMs } = readInput();
const {
  ATLAS_PROFILE: profile,
  ATLAS_SHOTS: shots,
  ATLAS_WEB_URL: url,
} = process.env;
assert.match(url, /^http:\/\/127\.0\.0\.1:\d+$/);
assert(profile && shots);
const errors = [];
const launch = () =>
  chromium.launchPersistentContext(profile, {
    channel: process.env.ATLAS_BROWSER || "chrome",
    locale: "zh-CN",
    viewport: { width: 1440, height: 900 },
  });
function observe(context) {
  const page = context.pages()[0];
  page.setDefaultTimeout(15000);
  page.on("pageerror", (e) => errors.push(e.name));
  page.on("console", (m) => {
    if (m.type() === "error" || /hydrat/i.test(m.text())) errors.push(m.type());
  });
  return page;
}

const context = await launch();
try {
  const p = observe(context);
  const button = (name) => p.getByRole("button", { name, exact: true });
  const globe = p.locator(".language-switch");
  const language = () => p.locator("html").getAttribute("lang");
  const composer = p.locator(".composer textarea");
  await p.goto(url);
  await p.getByLabel("Username", { exact: true }).waitFor();
  assert.equal(await language(), "en");
  await signIn(p, credentials, "en");
  await button("New Collection").click();
  await p.getByLabel("Collection name").fill("Finch Recorder");
  await button("Create Collection").click();
  await p.locator(".context").filter({ hasText: "Finch Recorder" }).waitFor();
  const selected = p.locator(".collection-line select");
  const id = await selected.inputValue();
  const navigations = [];
  p.on("framenavigated", (f) => {
    if (f === p.mainFrame()) navigations.push(1);
  });
  // Pause the first upload in transit. Forward the same request and bytes to Atlas.
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const imports = [];
  const streams = [];
  p.on("request", (request) => {
    if (request.method() !== "POST") return;
    const path = new URL(request.url()).pathname;
    if (path === "/api/imports") imports.push(request);
    if (path.endsWith("/stream")) streams.push(request);
  });
  await p.route("**/api/imports?*", async (route) => {
    if (route.request().method() === "POST") await gate;
    await route.continue();
  });
  try {
    const first = p.waitForRequest(
      (r) => r.method() === "POST" && r.url().includes("/api/imports?"),
    );
    await p.locator("#add-files").setInputFiles(
      Object.entries(files).map(([name, body]) => ({
        name,
        mimeType: "text/markdown",
        buffer: Buffer.from(body),
      })),
    );
    await first;
    await p.locator(".transfer").waitFor();
    await globe.click();
    await p.locator(".transfer").waitFor();
    assert.equal(await language(), "zh-CN");
  } finally {
    release();
  }
  const ready = p.locator(".doc .state").filter({ hasText: "已就绪" });
  await ready.nth(1).waitFor({ timeout: waitMs });
  assert.equal(imports.length, 2);
  for (const request of imports) assert((await request.response())?.ok());
  await p.unroute("**/api/imports?*");
  console.log("Real Markdown uploads and indexing survived a language switch.");

  for (const target of ["en", "zh-CN"]) {
    const english = target === "en";
    const source = english ? "zh-CN" : "en";
    if (!english) await button("New Chat").click();
    assert.equal(await language(), source);
    const sent = streams.length;
    await composer.fill(questions[target]);
    await composer.press("Enter");
    // The stage appears only after receiving live SSE progress from FastAPI.
    await p
      .locator(".byline[role=status]")
      .filter({ hasText: english ? /正在生成/ : /Writing the answer/ })
      .waitFor({ timeout: waitMs });
    await globe.click();
    assert.equal(await language(), target);
    const answer = p.locator(".response .answer-copy");
    await answer.waitFor({ timeout: waitMs });
    assert.equal(streams.length, sent + 1);
    const request = streams.at(-1).postDataJSON();
    assert.equal(request.question, questions[target]);
    assert.equal(request.ui_language, source);
    const copy = await answer.innerText();
    assert.match(copy, english ? /R1[^\n]*20[ -]*seconds/i : /R1[^\n]*20\s*秒/);
    assert.match(copy, english ? /R2[^\n]*47[ -]*seconds/i : /R2[^\n]*47\s*秒/);
    assert.equal(await p.locator(".cite").count(), 2);
    for (const name of Object.keys(files)) {
      const original = files[name].split("\n")[4];
      await p.locator(".cite").filter({ hasText: name }).click();
      await p
        .locator(".paper mark")
        .filter({ hasText: original })
        .first()
        .waitFor();
      assert.equal(
        await p.locator(".paper mark").first().textContent(),
        original,
      );
      await p
        .locator(".reader")
        .getByText(english ? /Version 1 · Line 5/ : /版本 1 · 第 5 行/)
        .waitFor();
    }
    const highlight = await p.locator(".paper mark").first().elementHandle();
    await composer.fill("Unsent draft · 尚未发送");
    await globe.click();
    assert.equal(await selected.inputValue(), id);
    assert.equal(await composer.inputValue(), "Unsent draft · 尚未发送");
    assert.equal(await answer.innerText(), copy);
    assert(await highlight.evaluate((el) => el.isConnected));
    await globe.click();
    await composer.fill("");
    await composer.evaluate((el) => el.blur());
    await p.mouse.move(1, 1);
    await p.evaluate(() => document.fonts.ready);
    assert.equal(navigations.length, 0);
    assert.equal(await p.locator(".turn").count(), 1);
    await p.screenshot({
      path: join(shots, "i18n-" + target + ".png"),
      animations: "disabled",
    });
    console.log(
      source,
      "UI to",
      target,
      "question and answer. Two verified original line 5 highlights, draft and collection retained.",
    );
  }
  const last = await p.locator(".answer-copy").innerText();
  await p.reload();
  await p
    .getByRole("log")
    .getByText(questions["zh-CN"], { exact: true })
    .waitFor();
  assert.equal(await p.locator(".answer-copy").innerText(), last);
  assert.equal(await selected.inputValue(), id);
  await button("退出登录").click();
  await p.getByLabel("用户名").waitFor();
  assert.equal(await language(), "zh-CN");
} finally {
  await context.close();
}

// Reopen Chrome using only the throwaway profile, with no storage injection.
const reopened = await launch();
try {
  const page = observe(reopened);
  await page.goto(url);
  await page.getByLabel("用户名").waitFor();
  assert.equal(await page.locator("html").getAttribute("lang"), "zh-CN");
  await signIn(page, credentials);
  await page
    .getByRole("log")
    .getByText(questions["zh-CN"], { exact: true })
    .waitFor();
  await page.locator(".language-switch").click();
  await page.getByLabel("Ask a question", { exact: true }).waitFor();
  assert.equal(
    await page.locator(".question").textContent(),
    questions["zh-CN"],
  );
  assert.deepEqual(errors, []);
  console.log(
    "Reload, logout, full Chrome restart and sign-in preserved preference and original history. No hydration or console errors.",
  );
} finally {
  await reopened.close();
}
