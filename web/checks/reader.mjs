import assert from "node:assert/strict";
import { chromium } from "playwright";
import { readInput, signIn } from "./support.mjs";

// Synthetic, untrusted conversation history for reader rendering checks.
const filename = "<b data-probe>Maple</b>.pdf";
const inline = "<i data-probe>检查</i>";
const source = "<em data-probe>Manual</em>";
const citation = (n, file, quote, location) => ({
  source_id: n,
  document_id: 20 + n,
  version_id: 70 + n,
  chunk_id: 300 + n,
  filename: file,
  section: "",
  page: null,
  block: null,
  line_start: null,
  line_end: null,
  ...location,
  excerpt: source + " " + quote + " See appendix.",
  quotes: [quote],
});
const citations = [
  citation(1, filename, "Maple stores 26 seconds.", { page: 2 }),
  citation(2, "robin.docx", "Robin stores 73 reports.", {
    block: 3,
    section: "Robin / Offline storage",
  }),
  citation(3, "finch.md", "Finch stores 20 seconds.", {
    line_start: 5,
    line_end: 5,
    section: "Finch / Replay",
  }),
  citation(4, "heron.txt", "Heron stores 90 seconds.", {
    line_start: 7,
    line_end: 7,
  }),
  citation(5, "retired.pdf", "Retired excerpt.", { page: 9 }),
];
const thread = { id: 123, title: "Example", collection_id: 1 };
const entry = {
  id: 456,
  conversation_id: thread.id,
  request_id: "89c54025-2e07-4a61-80c7-7f1998b42ca9",
  question: "请核对五处原文。",
  status: "answered",
  retrieval: { used: "rrf", degraded: "model_unavailable" },
  citations,
  answer: inline + " Maple [1]\nRobin [2]\nFinch [3]\nHeron [4]\nRetired [5]",
};
const path = (c) =>
  "/api/documents/" +
  c.document_id +
  "/versions/" +
  c.version_id +
  "/chunks/" +
  c.chunk_id +
  "/context";
const browser = await chromium.launch({
  channel: process.env.ATLAS_BROWSER || "chrome",
});
try {
  const page = await browser.newPage({
    viewport: { width: 1380, height: 860 },
  });
  page.setDefaultTimeout(8000);
  const errors = [];
  const lookups = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() !== "error") return;
    if (
      (m.location().url.endsWith(path(citations[4])) ||
        m.location().url.endsWith("/versions/71/file")) &&
      m.text().includes("410")
    )
      return;
    errors.push(m.text());
  });
  await page.route("**/api/collections/1/conversations", (r) =>
    r.fulfill({ json: [thread] }),
  );
  await page.route("**/api/collections/1/conversations/123/messages", (r) =>
    r.fulfill({ json: [entry] }),
  );
  await page.route("**/api/documents/*/versions/**", (route) => {
    const url = new URL(route.request().url()).pathname;
    lookups.push(url);
    const c = citations.find((item) => path(item) === url);
    if (!c)
      return route.fulfill({
        status: 404,
        json: { detail: "Unexpected source path." },
      });
    if (c.source_id === 5)
      return route.fulfill({
        status: 410,
        json: { detail: "Document deleted." },
      });
    const {
      filename,
      section,
      page,
      block,
      line_start,
      line_end,
      version_id,
      chunk_id,
      excerpt,
    } = c;
    return route.fulfill({
      json: {
        number: 1,
        focus_id: chunk_id,
        passages: [
          {
            id: chunk_id,
            position: 1,
            filename,
            section,
            page,
            block,
            line_start,
            line_end,
            version_id,
            text: excerpt,
          },
          ...(c.source_id === 2
            ? [2, 3].map((position) => ({
                filename,
                version_id,
                id: 400 + position,
                position,
                block: position + 3,
                section: "Robin / Local export",
                text: "Export option " + position,
              }))
            : []),
        ],
      },
    });
  });
  await signIn(page, readInput().credentials);
  await page.getByRole("button", { name: "历史对话", exact: true }).click();
  await page.getByRole("button", { name: thread.title, exact: true }).click();
  const panel = page.locator("aside.reader");
  const button = (name) => panel.getByRole("button", { name, exact: true });
  const link = (n) =>
    page.getByRole("button", { name: "引用 " + n, exact: true });
  const show = async (n, where) => {
    const c = citations[n - 1];
    await panel.getByText(where).first().waitFor();
    const mark = panel.locator("mark").filter({ hasText: c.quotes[0] }).first();
    await mark.waitFor();
    assert.equal(await mark.textContent(), c.quotes[0]);
    assert((await panel.innerText()).includes(c.filename));
    assert((await panel.innerText()).includes(source));
    assert(lookups.includes(path(c)));
    assert.equal(await page.locator("[data-probe]").count(), 0);
  };
  await page.getByText("重排不可用，已使用 RRF 检索。").waitFor();
  await page.getByText(inline).first().waitFor();
  await link(1).click();
  await show(1, "物理页 2");
  await page.route("**/versions/71/file", (r) =>
    r.fulfill({ status: 410, json: { detail: "Missing original" } }),
  );
  await panel.getByText("下载此版本原件").click();
  await panel.getByText("此版本未保留原文件。").waitFor();
  await button("下一条引用").click();
  await show(2, "段落块 3");
  assert.deepEqual(await panel.locator(".paper h3").allTextContents(), [
    citations[1].section,
    "Robin / Local export",
  ]);
  assert.equal(
    await panel.locator(".paper h3 + p").last().textContent(),
    "Export option 2",
  );
  assert(!(await panel.innerText()).includes("物理页"));
  await button("上一条引用").click();
  await show(1, "物理页 2");
  await link(3).click();
  await show(3, "第 5 行");
  await link(4).click();
  await show(4, "第 7 行");
  await link(5).click();
  await panel.getByText("版本已不可用").first().waitFor();
  assert.equal(await panel.locator("mark").count(), 0);
  assert(!(await panel.innerText()).includes(citations[4].excerpt));
  assert.equal(lookups.at(-1), path(citations[4]));
  assert(lookups.every((url) => citations.some((c) => path(c) === url)));

  await page.setViewportSize({ width: 375, height: 740 });
  await page.reload();
  await link(1).click();
  await show(1, "物理页 2");
  assert(await panel.evaluate((el) => el.scrollWidth <= el.clientWidth));
  await button("返回对话").click();
  await page.waitForFunction(
    () => document.activeElement?.getAttribute("aria-label") === "引用 1",
  );
  assert(await link(1).evaluate((el) => el === document.activeElement));
  assert.deepEqual(errors, []);
  console.log(
    "Synthetic reader checks passed for PDF, DOCX, Markdown, TXT, navigation, literal markup, unavailable versions and mobile focus.",
  );
} finally {
  await browser.close();
}
