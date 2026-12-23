import assert from "node:assert/strict";
import { chromium } from "playwright";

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
  await page.goto(process.env.ATLAS_WEB_URL);
  const picker = page.getByLabel("资料集合", { exact: true });
  const button = (name) => page.getByRole("button", { name, exact: true });
  await picker.waitFor();
  await page.getByText("还没有文档", { exact: true }).waitFor();
  assert.equal(await picker.inputValue(), "1");
  await button("新建集合").click();
  const input = page.getByLabel("集合名称");
  assert(await input.evaluate((el) => el === document.activeElement));
  await input.fill("录音设备");
  await input.press("Enter");
  await page.waitForFunction(
    () => document.querySelector("select")?.value !== "1",
  );
  const id = await picker.inputValue();
  assert(Number(id) > 1);
  await page.reload();
  await picker.waitFor();
  assert.equal(await picker.inputValue(), id);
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
  await picker.selectOption("1");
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
  assert.deepEqual(errors, []);
  console.log(
    "Collection creation, switch, persistence, mobile drawer, focus and reconnect passed.",
  );
} finally {
  await browser.close();
}
