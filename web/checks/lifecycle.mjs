import assert from "node:assert/strict";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { chromium } from "playwright";
import { readInput, signIn } from "./support.mjs";

const { ATLAS_WEB_URL: url, ATLAS_SHOTS: folder } = process.env;
assert.match(url, /^http:\/\/127\.0\.0\.1:\d+$/);
const { credentials, question, files, waitMs } = readInput();
const docs = Object.entries(files).map(([name, content]) => ({
  name,
  buffer: Buffer.from(content, "base64"),
  mimeType: name.endsWith(".pdf")
    ? "application/pdf"
    : "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}));
const browser = await chromium.launch({
  channel: process.env.ATLAS_BROWSER || "chrome",
});

async function exercise(mobile) {
  const size = mobile ? "mobile" : "desktop";
  const context = await browser.newContext({
    viewport: mobile
      ? { width: 390, height: 844 }
      : { width: 1440, height: 900 },
    hasTouch: mobile,
    isMobile: mobile,
    locale: "zh-CN",
  });
  const p = await context.newPage();
  p.setDefaultTimeout(15000);
  const errors = [],
    requests = new Set(),
    streams = [],
    failed = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  p.on("request", (r) => {
    if (r.url().includes("/api/")) requests.add(r);
    if (r.method() === "POST" && r.url().endsWith("/stream")) streams.push(r);
  });
  p.on("requestfinished", (r) => requests.delete(r));
  p.on("requestfailed", (r) => {
    requests.delete(r);
    failed.push(r);
  });
  async function drainRequests() {
    // A membership refresh may start between the last user action and the check.
    const deadline = Date.now() + 5000;
    while (requests.size && Date.now() < deadline) await delay(20);
    assert.deepEqual(
      [...requests].map((r) => new URL(r.url()).pathname),
      [],
    );
  }
  const button = (name) => p.getByRole("button", { name, exact: true });
  const library = async () => {
    if (mobile) await button("打开资料库").click();
  };
  const close = async () => {
    if (mobile) await button("关闭资料库").click();
  };
  const picker = p.getByLabel("资料集合", { exact: true });
  const log = p.getByRole("log");
  const input = p.getByRole("textbox", { name: "提问", exact: true });
  const reader = p.locator("aside.reader");
  const assertWidth = async () =>
    assert(
      await p.evaluate(
        () =>
          document.documentElement.scrollWidth <= innerWidth &&
          Array.from(document.querySelectorAll(".log,.paper,.documents")).every(
            (el) => el.scrollWidth <= el.clientWidth + 1,
          ),
      ),
    );
  const screenshot = async (name) => {
    await assertWidth();
    await p.screenshot({
      path: join(folder, size + "-" + name + ".png"),
      animations: "disabled",
    });
  };
  const questionEntry = async () => {
    const answer = log.locator(".response").last();
    await answer.getByText(/90/).first().waitFor({ timeout: waitMs });
    const text = await answer.innerText();
    assert.match(text, /Finch[^\n]*20\s*秒/);
    assert.match(text, /Heron[^\n]*90\s*秒/);
    assert.equal(await answer.locator(".cite").count(), 2);
    return answer;
  };
  await signIn(p, credentials);
  await library();
  await drainRequests();
  await button("新建集合").click();
  const name = mobile ? "移动录音手册" : "录音设备手册";
  await p.getByLabel("集合名称").fill(name);
  await button("创建集合").click();
  await p.waitForFunction(
    (n) =>
      document.querySelector('select[aria-label="资料集合"]')
        ?.selectedOptions[0]?.textContent === n,
    name,
  );
  await p.getByText("还没有文档", { exact: true }).waitFor();
  const selected = await picker.inputValue();
  const chooser = p.waitForEvent("filechooser");
  await p.locator(".drop").click();
  await (await chooser).setFiles(docs);
  const cards = p.locator("article.doc");
  await cards.nth(1).waitFor();
  const stages = await cards.locator(".state").allTextContents();
  assert.equal(stages.length, 2);
  assert(
    stages.some((s) => /等待处理|读取文件|提取原文|建立索引|处理中/.test(s)),
    JSON.stringify(stages),
  );
  await cards
    .getByText("已就绪", { exact: true })
    .nth(1)
    .waitFor({ timeout: waitMs });
  assert.equal(await cards.count(), 2);
  console.log(size, "observed states", stages, "then two indexed manuals");
  await close();
  await input.fill(question);
  await button("发送问题").click();
  const turn = await questionEntry();
  console.log(size, "both cited durations verified");
  await p.evaluate(() => document.fonts.ready);
  await screenshot("chat");
  for (const [name, number, where] of [
    ["Finch", "20", "物理页 2"],
    ["Heron", "90", "段落块 3"],
  ]) {
    const link = turn.locator("button.cite").filter({ hasText: name });
    await link.click();
    await reader
      .locator("mark")
      .filter({ hasText: number + " seconds" })
      .first()
      .waitFor();
    const panel = await reader.innerText();
    assert(panel.includes(where));
    if (name === "Heron") {
      assert.deepEqual(await reader.locator(".paper h3").allTextContents(), [
        "Heron Recorder / Replay buffer",
        "Heron Recorder / Local export",
      ]);
    }
    console.log(size, name, where, "highlight verified");
    await screenshot(name.toLowerCase());
    await button("返回对话").click();
    await p.waitForFunction(() =>
      document.activeElement?.classList.contains("cite"),
    );
  }
  // Reload just after a membership poll. Otherwise a new status check can
  // start between draining requests and navigation and be aborted by Chrome.
  const poll = await p.waitForResponse("**/api/workspaces");
  assert.equal(poll.status(), 200);
  await poll.finished();
  await drainRequests();
  await p.reload();
  await questionEntry();
  await library();
  await drainRequests();
  await picker.selectOption("1");
  await close();
  await p.locator(".intro").waitFor();
  assert.equal(await p.locator(".turn").count(), 0);
  await library();
  await drainRequests();
  await picker.selectOption(selected);
  await close();
  await questionEntry();

  // Cut one real response in the browser immediately after its first progress event.
  // The server and both model calls remain unmodified.
  await p.evaluate(() => {
    const fetch = window.fetch;
    window.fetch = async (...args) => {
      if (!String(args[0]).endsWith("/stream")) return fetch(...args);
      window.fetch = fetch;
      const upstream = await fetch(...args);
      const source = upstream.body.getReader();
      const decoder = new TextDecoder("utf-8", { fatal: true });
      let data = "";
      while (!data.includes("\n\n")) {
        const { value, done } = await source.read();
        if (done) throw new Error("Missing first SSE frame");
        data += decoder.decode(value, { stream: true });
      }
      const first = data.slice(0, data.indexOf("\n\n") + 2);
      if (!first.includes("event: retrieval\n"))
        throw new Error("Missing retrieval event");
      await source.cancel();
      return new Response(first, {
        headers: { "content-type": "text/event-stream" },
      });
    };
  });
  await input.fill(question);
  await input.press("Enter");
  await log.getByText(/连接中断/).waitFor({ timeout: 30000 });
  await button("重试回答").last().click();
  await log.locator(".response").nth(1).waitFor({ timeout: waitMs });
  await questionEntry();
  assert.equal(await log.locator(".response").count(), 2);
  await assertWidth();
  await drainRequests();
  assert.deepEqual(errors, []);
  assert.equal(streams.length, 3);
  const aborted = failed.map((r) => [
    new URL(r.url()).pathname,
    r.failure()?.errorText,
  ]);
  assert.deepEqual(aborted, [
    [new URL(streams[1].url()).pathname, "net::ERR_ABORTED"],
  ]);
  assert(
    failed[0] === streams[1],
    "Only the deliberately interrupted request may fail",
  );
  console.log(
    size,
    "reload, collection isolation, interrupted stream and retry passed. No pending API requests or console errors. Aborted requests:",
    aborted,
  );
  await context.close();
}

try {
  await exercise(false);
  await exercise(true);
} finally {
  await browser.close();
}
