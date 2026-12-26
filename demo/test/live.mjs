// Opt in explicitly. Four real questions consume the shared daily allowance.
import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import { chromium } from "../../web/node_modules/playwright/index.mjs";
import corpus from "../lib/corpus.mjs";

if (!process.argv.includes("--live"))
  throw Error("Pass --live to spend four public demo requests");
const origin = "https://atlas-ai-reader.vercel.app";
const out = new URL("../.cache/captures/", import.meta.url);
mkdirSync(out, { recursive: true });
const proxy = process.env.DEMO_TEST_PROXY;
const browser = await chromium.launch({
  channel: "chrome",
  ...(proxy ? { proxy: { server: proxy } } : {}),
});
const errors = [];
const requests = new Set();
async function visit(width, height) {
  const p = await browser.newPage({
    viewport: { width, height },
    locale: "zh-CN",
    isMobile: width < 600,
  });
  p.on("pageerror", (error) => errors.push(error.message));
  p.on("console", (msg) => {
    if (msg.type() === "error" && !msg.text().includes("429"))
      errors.push(msg.text().slice(0, 120));
  });
  p.on("request", (r) => requests.add(r));
  p.on("requestfinished", (r) => requests.delete(r));
  p.on("requestfailed", (r) =>
    errors.push("Failed " + new URL(r.url()).pathname),
  );
  p.on("response", (r) => {
    if (r.status() >= 400 && r.status() !== 429)
      errors.push(r.status() + ": " + new URL(r.url()).pathname);
  });
  const main = await p.goto(origin);
  assert.equal(main.status(), 200);
  assert.equal(p.url(), origin + "/");
  assert.equal(await p.locator("html").getAttribute("lang"), "en");
  assert.equal(await p.locator("#files button").count(), 4);
  await fits(p);
  return p;
}
async function fits(p) {
  assert.ok(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  );
}
async function shot(p, file) {
  await fits(p);
  await p.screenshot({
    path: decodeURIComponent(new URL(file + ".png", out).pathname),
  });
}
async function ask(p, q, status = 200) {
  const response = p.waitForResponse((r) => r.url() === origin + "/api/ask", {
    timeout: 90000,
  });
  const t = Date.now();
  if (typeof q === "number") await p.locator(".suggestion").nth(q).click();
  else {
    await p.locator("#question").fill(q);
    await p.locator("#send").click();
  }
  const raw = await response;
  assert.equal(raw.status(), status);
  assert.match(raw.headers()["cache-control"], /no-store/);
  await p.waitForFunction(
    () => !document.querySelector("#send").disabled,
    null,
    { timeout: 90000 },
  );
  const ms = Date.now() - t;
  const card = p.locator("article").last();
  await fits(p);
  if (status === 429) {
    assert.equal((await raw.json()).error, "rate");
    assert.match(await card.innerText(), /request limit/);
    console.log("Expected 429", ms);
    return;
  }
  const events = (await raw.text())
    .trim()
    .split("\n")
    .map((s) => JSON.parse(s));
  assert.equal(events[0].type, "retrieval");
  const result = events.at(-1).result;
  assert.ok(result);
  console.log(
    JSON.stringify({
      question: q,
      status: result.status,
      ms,
      retrieval: result.retrievalMs,
      generation: result.generationMs,
      events: events.map((e) => e.type),
      text: await card.innerText(),
    }),
  );
  if (result.status === "answered") {
    assert.ok(result.model.startsWith("Qwen"));
    assert.ok(
      result.generationMs > 0 && events.some((e) => e.type === "generation"),
    );
    for (const c of result.claims) {
      const a = result.hits.find((h) => h.id === c.id),
        b = corpus.find((h) => h.id === c.id);
      assert.ok(a && b && a.text === b.text && a.line === b.line);
    }
  }
  return card;
}
async function check(p, card, version) {
  const expected = corpus.find((h) => h.version === version);
  await card.locator('[data-cite="' + expected.id + '"]').click();
  assert.equal(await p.locator("mark").innerText(), expected.text);
  assert.equal(await p.locator(".filename").innerText(), expected.file);
  assert.match(await p.locator(".line").innerText(), /5/);
  await fits(p);
}
try {
  const desktop = await visit(1440, 900);
  const mobile = await visit(390, 844);
  await shot(desktop, "home");
  const first = await ask(desktop, 2);
  for (const value of ["20 seconds", "47 seconds", "27 seconds"])
    assert.ok((await first.innerText()).includes(value));
  await check(desktop, first, "R1");
  await check(desktop, first, "R2");
  await first.locator("summary").click();
  await shot(desktop, "comparison");
  assert.equal(await mobile.locator("article").count(), 0);
  await mobile.locator("#language").click();
  const cn = await ask(mobile, "我刚按下回放，R2 能保留前几秒的视频？");
  assert.match(await cn.innerText(), /47\s*秒/);
  await check(mobile, cn, "R2");
  await shot(mobile, "mobile-source");
  await mobile.locator("#back").click();
  await shot(mobile, "mobile");
  assert.equal(await desktop.locator("article").count(), 1);
  const third = await ask(
    desktop,
    "If I take the current clip off a Heron recorder, what format will it export?",
  );
  assert.match(await third.innerText(), /WebM/i);
  await third.locator("[data-cite]").click();
  assert.equal(
    await desktop.locator("mark").innerText(),
    corpus.find((p) => p.file === "heron.md" && p.line === 9).text,
  );
  const refusal = await ask(
    desktop,
    "What is the refund policy for Finch Recorder?",
  );
  assert.match(await refusal.innerText(), /Insufficient evidence/i);
  assert.equal(await refusal.locator("[data-cite]").count(), 0);
  await ask(desktop, "What is the return window?", 429);
  await desktop.locator("#clear").click();
  assert.equal(await desktop.locator("article").count(), 0);
  assert.equal(await desktop.locator("mark").count(), 0);
  assert.equal(await mobile.locator("article").count(), 1);
  await desktop.reload();
  assert.equal(await desktop.locator("article").count(), 0);
  await desktop.waitForLoadState("networkidle");
  assert.deepEqual(errors, []);
  assert.equal(requests.size, 0);
  console.log(
    "Anonymous production checks passed, no unexpected errors or pending requests",
  );
} finally {
  await browser.close();
}
