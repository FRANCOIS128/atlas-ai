import assert from "node:assert/strict";
import { chromium } from "playwright";
import { readInput, signIn } from "./support.mjs";

const {
  ATLAS_WEB_URL: web,
  ATLAS_API_URL: api,
  ATLAS_UPLOAD_RUN: run,
} = process.env;
assert.match(web, /^http:\/\/127\.0\.0\.1:\d+$/);
assert.match(api, /^http:\/\/127\.0\.0\.1:\d+$/);
assert.match(run, /^atlas_test_[0-9a-f]{32}$/);
const stage = process.argv[2];
const name = "skylark-" + run.slice(-12) + ".pdf";
const { credentials, pdf: data } = readInput();
const pdf = {
  name,
  mimeType: "application/pdf",
  buffer: Buffer.from(data, "base64"),
};
const browser = await chromium.launch({
  channel: process.env.ATLAS_BROWSER || "chrome",
});

try {
  const page = await browser.newPage({
    viewport: { width: 1380, height: 860 },
  });
  page.setDefaultTimeout(15000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (message) => {
    if (message.type() !== "error") return;
    // The deliberately broken DOCX triggers one validation error in Chromium.
    if (
      stage === "ready" &&
      message.location().url.startsWith(web + "/api/imports?") &&
      message.text().includes("422")
    )
      return;
    errors.push([message.location().url, message.text()]);
  });
  const read = async (path) => {
    const response = await page.request.get(api + path);
    assert.equal(response.status(), 200);
    return response.json();
  };
  const current = async () => {
    const docs = await read("/documents");
    return docs.find((doc) => doc.filename === name);
  };
  const card = page.locator("article.doc").filter({ hasText: name });
  const state = (text) =>
    card.getByText(text, { exact: true }).waitFor({ timeout: 150000 });
  const add = page.locator("#add-files");
  const button = (label) =>
    card.getByRole("button", { name: label, exact: true });
  await signIn(page, credentials);
  await add.waitFor({ state: "attached" });

  if (stage === "queue") {
    assert.deepEqual(await read("/documents"), []);
    await add.setInputFiles(pdf);
    await state("等待处理");
    await page.reload();
    await state("等待处理");
    assert.equal((await current()).number, 1);
    console.log("Queued PDF remained visible after refresh.");
  } else if (stage === "ready") {
    await state("已就绪");
    const first = await current();
    const submitted = page.waitForResponse(
      (r) =>
        r.request().method() === "POST" &&
        r.url().startsWith(web + "/api/imports?"),
    );
    await add.setInputFiles(pdf);
    const duplicate = await submitted;
    assert.equal(duplicate.status(), 202);
    const job = await duplicate.json();
    assert.equal(job.version_id, first.version_id);
    assert.equal(job.chunk_count, 2);
    assert.equal((await read("/documents")).length, 1);
    assert.equal(
      (await read("/documents/" + first.id + "/versions")).length,
      1,
    );

    const invalid = page.waitForResponse(
      (r) => r.status() === 422 && r.url().startsWith(web + "/api/imports?"),
    );
    await add.setInputFiles({
      name: "damaged.docx",
      mimeType: "application/octet-stream",
      buffer: Buffer.from("PK\x03\x04broken"),
    });
    await invalid;
    await page.getByText(/damaged\.docx.*失败/).waitFor();
    await page.getByRole("button", { name: "关闭提示" }).click();

    const drop = page.locator("button.drop");
    const dataTransfer = await page.evaluateHandle(() => {
      const dt = new DataTransfer();
      dt.items.add(
        new File(["Elm Recorder stores 13 seconds."], "elm.txt", {
          type: "text/plain",
        }),
      );
      return dt;
    });
    await drop.dispatchEvent("dragover", { dataTransfer });
    await drop.dispatchEvent("drop", { dataTransfer });
    await dataTransfer.dispose();
    await page
      .locator("article.doc")
      .filter({ hasText: "elm.txt" })
      .getByText("已就绪")
      .waitFor({ timeout: 150000 });
    assert.equal((await read("/documents")).length, 2);
    console.log(
      "PDF indexed once with two chunks. Corrupt DOCX rejected. Dropped TXT ready.",
    );
  } else if (stage === "update") {
    await state("已就绪");
    const first = await current();
    const nextFile = page.waitForEvent("filechooser");
    await button("更新版本").click();
    await (await nextFile).setFiles(pdf);
    await state("处理失败");
    await card.getByText("仍使用 v1").waitFor();
    assert.equal((await current()).version_id, first.version_id);
    const versions = await read("/documents/" + first.id + "/versions");
    assert.equal(versions.length, 2);
    console.log("Offline worker failed the update. Version 1 remained active.");
  } else if (stage === "recover") {
    await state("处理失败");
    const first = await current();
    const versions = await read("/documents/" + first.id + "/versions");
    await button("重试处理").click();
    await state("已就绪");
    assert.equal((await current()).version_id, versions[1].version_id);
    const chunks = await read("/documents/" + first.id + "/chunks");
    assert.equal(chunks.length, 2);
    assert.match(chunks[1].text, /58 seconds/);
    await button("删除文档").click();
    const dialog = page.getByRole("dialog");
    assert((await dialog.innerText()).includes(name));
    await dialog.getByRole("button", { name: "确认删除" }).click();
    await card.waitFor({ state: "detached" });
    assert.deepEqual(
      (await read("/documents")).map((doc) => doc.filename),
      ["elm.txt"],
    );
    console.log(
      "Retry published version 2 with two chunks. Deleting the PDF kept the TXT.",
    );
  } else {
    throw new Error("Expected an upload check stage.");
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
