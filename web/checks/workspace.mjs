import assert from "node:assert/strict";
import { chromium } from "playwright";
import { readInput, signIn } from "./support.mjs";

const browser = await chromium.launch({
  channel: process.env.ATLAS_BROWSER || "chrome",
});
try {
  const page = await browser.newPage({
    viewport: { width: 1380, height: 860 },
  });
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await signIn(page, readInput().credentials);
  const picker = page.getByLabel("资料集合", { exact: true });
  const button = (name) => page.getByRole("button", { name, exact: true });
  await picker.waitFor();
  await page.getByText("还没有文档", { exact: true }).waitFor();
  assert.equal(await picker.inputValue(), "1");
  await page.locator("#add-files").waitFor({ state: "attached" });
  await page.locator("#add-files").setInputFiles({
    name: "bad.docx",
    mimeType: "application/octet-stream",
    buffer: Buffer.from("broken"),
  });
  await page.getByText(/上传失败/).waitFor();
  await button("关闭提示").click();
  await button("新建集合").click();
  const input = page.getByLabel("集合名称");
  assert(await input.evaluate((el) => el === document.activeElement));
  await input.fill("录音设备");
  await input.press("Enter");
  await page.waitForFunction(
    () =>
      Number(document.querySelector('select[aria-label="资料集合"]')?.value) >
      1,
  );
  const id = await picker.inputValue();
  assert(Number(id) > 1);
  await page.reload();
  await picker.waitFor();
  assert.equal(await picker.inputValue(), id);
  await button("新建集合").click();
  await input.fill("资料库");
  await input.press("Enter");
  await picker
    .locator("option")
    .filter({ hasText: "资料库（默认）" })
    .waitFor({ state: "attached" });
  assert.equal(await picker.locator("option:checked").textContent(), "资料库");
  const longName = "Atlas Workbook ".repeat(12) + ".pdf";
  await page.route("**/api/documents?collection_id=1", (route) =>
    route.fulfill({
      json: [
        {
          id: 5,
          filename: longName,
          version_id: 2,
          number: 1,
          ocr_pages: [],
          status: "indexed",
          model: null,
        },
      ],
    }),
  );
  let failed = true;
  const job = {
    id: 99,
    document_id: 5,
    version_id: 2,
    number: 2,
    filename: longName,
    retryable: true,
    step: "dispatch",
    attempts: 1,
    ocr_pages: [],
    chunk_count: 0,
  };
  await page.route("**/api/imports?collection_id=1", (route) =>
    route.fulfill({
      json: [
        {
          ...job,
          status: failed ? "failed" : "ready",
          error: failed ? "Broker unavailable." : null,
        },
      ],
    }),
  );
  await page.route("**/api/imports/99/retry", (route) => {
    failed = false;
    return route.fulfill({ json: job });
  });
  await picker.selectOption("1");
  await button("重试处理").click();
  await page.getByText("已就绪", { exact: true }).waitFor();
  assert.equal(failed, false);
  await button("删除文档").click();
  await button("取消").click();
  await page.getByText(longName, { exact: true }).waitFor();
  assert(
    await page
      .locator(".documents")
      .evaluate((el) => el.scrollWidth <= el.clientWidth),
  );
  await page.setViewportSize({ width: 375, height: 720 });
  await button("打开资料库").click();
  await picker.selectOption(id);
  await page.keyboard.press("Escape");
  await button("打开资料库").waitFor();
  await page.waitForFunction(
    () => document.activeElement?.getAttribute("aria-label") === "打开资料库",
  );
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await page.route("**/api/collections", (route) => route.abort());
  await page.reload();
  await button("重新连接").waitFor();
  await page.unroute("**/api/collections");
  await button("重新连接").click();
  await button("打开资料库").click();
  await picker.waitFor();
  const waiting = [
    { id: 102, filename: "first.pdf" },
    { id: 103, filename: "second.pdf" },
  ];
  await page.route(
    "**/api/documents/cleanup-pending?collection_id=" + id,
    (r) => r.fulfill({ json: waiting }),
  );
  await page.route("**/api/documents/102", (r) => {
    assert.equal(r.request().method(), "DELETE");
    waiting.shift();
    return r.fulfill({ json: { status: "deleted", cleanup_pending: false } });
  });
  await page.reload();
  await button("打开资料库").click();
  const warnings = page.locator(".warning");
  await warnings.filter({ hasText: "second.pdf" }).waitFor();
  await warnings.filter({ hasText: "first.pdf" }).getByRole("button").click();
  await warnings.filter({ hasText: "first.pdf" }).waitFor({ state: "hidden" });
  assert.equal(waiting.length, 1);
  await picker.selectOption("1");
  await page.getByText("已就绪", { exact: true }).waitFor();
  assert.equal(await warnings.count(), 0);
  await picker.selectOption(id);
  await warnings.filter({ hasText: "second.pdf" }).waitFor();
  assert.equal(await warnings.count(), 1);
  assert.deepEqual(errors, []);
  console.log(
    "Collection creation, switch, persistence, mobile drawer, focus and reconnect passed.",
  );
} finally {
  await browser.close();
}
