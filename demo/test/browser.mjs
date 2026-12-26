// Local UI regression only. Intercept all inference requests and use public passages as fixtures.
import assert from "node:assert/strict";
import { chromium } from "../../web/node_modules/playwright/index.mjs";
import { method, search } from "../lib/search.mjs";

const origin = "http://127.0.0.1:34188";
const question = "What changed between Finch Recorder R1 and R2?";
const hits = search(question);
const pair = hits.slice(0, 2);
const stream = [
  { type: "retrieval" },
  { type: "generation" },
  {
    type: "complete",
    result: {
      status: "answered",
      model: "Browser fixture",
      method,
      language: "en",
      retrievalMs: 1,
      generationMs: 2,
      hits,
      claims: pair.map(({ id, text }) => ({ id, text })),
      delta: {
        value: 27,
        unit: "seconds",
        higher: "Finch Recorder R2",
        lower: "Finch Recorder R1",
      },
    },
  },
]
  .map((row) => JSON.stringify(row) + "\n")
  .join("");

async function checkLayout(page) {
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  assert.ok(width <= page.viewportSize().width, `Page overflows at ${width}px`);
}

async function checkReader(browser, viewport, isMobile) {
  const page = await browser.newPage({ viewport, isMobile, locale: "zh-CN" });
  page.setDefaultTimeout(5000);
  const errors = [];
  const requests = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" && !message.text().includes("429"))
      errors.push(message.text());
  });
  await page.route("**/api/ask", (route) => {
    const request = route.request();
    requests.push([request.method(), request.postDataJSON()]);
    if (requests.length === 2)
      return route.fulfill({ status: 429, json: { error: "rate" } });
    return route.fulfill({ contentType: "application/x-ndjson", body: stream });
  });
  if (isMobile)
    await page.addInitScript(() =>
      Object.defineProperty(window, "localStorage", {
        get() {
          throw new DOMException("blocked", "SecurityError");
        },
      }),
    );
  await page.goto(origin);
  const suggestion = page.locator(".suggestion").filter({ hasText: question });
  await suggestion.waitFor();
  assert.equal(await page.locator("html").getAttribute("lang"), "en");
  assert.equal(await page.locator("#files button").count(), 4);
  await checkLayout(page);

  await suggestion.click();
  await page
    .locator("#thread")
    .getByText(/27 seconds/)
    .waitFor();
  assert.equal(await page.locator("[data-cite]").count(), 2);
  for (const [index, source] of pair.entries()) {
    const cite = page
      .locator("[data-cite]")
      .getByText(`[${index + 1}]`, { exact: true });
    await cite.click();
    const mark = page.locator("#viewer mark");
    await mark.waitFor();
    assert.equal(await mark.innerText(), source.text);
    assert.equal(
      await page.locator("#viewer .filename").innerText(),
      source.file,
    );
    assert.match(await page.locator("#viewer .line").innerText(), /Line 5/);
    await checkLayout(page);
    if (isMobile) {
      await page.locator("#back").click();
      assert.ok(
        await cite.evaluate((button) => document.activeElement === button),
      );
    }
  }
  await page.locator("summary").click();
  await page.getByText(method, { exact: true }).waitFor();
  await checkLayout(page);
  await page.locator("#clear").click();
  await suggestion.waitFor();
  assert.equal(await page.locator("#thread").innerText(), "");
  assert.equal(await page.locator("#viewer mark").count(), 0);

  const input = page.locator("#question");
  const markup = '<img data-probe src="invalid"> ' + "a".repeat(180);
  await input.fill(markup);
  await page.locator("#language").click();
  assert.equal(await input.inputValue(), markup);
  await page.locator("#send").click();
  await page.getByText(/过于频繁/).waitFor();
  assert.equal(await page.locator("#thread .ask").innerText(), markup);
  assert.equal(await page.locator("[data-probe]").count(), 0);
  assert.ok(await page.locator("#send").isEnabled());
  await checkLayout(page);
  assert.deepEqual(requests, [
    ["POST", { question }],
    ["POST", { question: markup }],
  ]);
  assert.deepEqual(errors, []);
  await page.close();
  console.log(
    `${viewport.width}x${viewport.height} reader passed with mocked inference and 429`,
  );
}

const browser = await chromium.launch({ channel: "chrome" });
try {
  await checkReader(browser, { width: 1440, height: 900 }, false);
  await checkReader(browser, { width: 375, height: 812 }, true);
} finally {
  await browser.close();
}
