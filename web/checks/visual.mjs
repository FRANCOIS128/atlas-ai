import assert from "node:assert/strict";
import { chromium } from "playwright";
import { readInput, signIn } from "./support.mjs";

const { owner, viewer, pdfs, enabled, query, target } = readInput();
const api = process.env.ATLAS_WEB_URL + "/api";
const headers = { "X-Atlas-CSRF": "1", "X-Atlas-Workspace": "1" };
const browser = await chromium.launch({
  channel: process.env.ATLAS_BROWSER || "chrome",
});
const errors = [];
const button = (p, name) => p.getByRole("button", { name, exact: true });
async function session(account) {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
  });
  const p = await context.newPage();
  p.setDefaultTimeout(45000);
  p.on("pageerror", (e) => errors.push(e.name));
  await signIn(p, account);
  return p;
}
async function publish(p, name, suffix = "") {
  const result = await p.request.post(
    api + (enabled ? "/visual/import" : "/documents") + suffix,
    {
      headers,
      multipart: {
        file: {
          name,
          buffer: Buffer.from(pdfs[name], "base64"),
          mimeType: "application/pdf",
        },
      },
      timeout: 90000,
    },
  );
  assert.equal(result.status(), 200);
  return result.json();
}
async function ask(p) {
  await p.getByLabel("提问", { exact: true }).fill(query);
  await button(p, "发送问题").click();
  await p.locator(".response .cite").last().waitFor({ timeout: 180000 });
}
async function open(p, doc) {
  const response = p.waitForResponse((r) => r.url().includes("/api/visual/"));
  await p.locator(".response .cite").first().click();
  const result = await response;
  assert.equal(result.status(), 200);
  assert.equal(result.headers()["cache-control"], "no-store");
  const meta = JSON.parse(result.headers()["x-atlas-region"]);
  assert.equal(meta.document_id, doc.id);
  assert.equal(meta.version_id, doc.version_id);
  assert.equal(meta.page, target.page);
  assert.equal(meta.method, "ocr");
  for (const [i, x] of meta.box.entries())
    assert(Math.abs(target.box[i] - x) < 0.01);
  const image = p.locator("img.ocr-page");
  await image.waitFor();
  const data = await image.evaluate(async (el, box) => {
    await el.decode();
    const canvas = document.createElement("canvas");
    canvas.width = el.naturalWidth;
    canvas.height = el.naturalHeight;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(el, 0, 0);
    return [
      canvas.width,
      canvas.height,
      ...ctx.getImageData(box[0], box[1], 1, 1).data,
    ];
  }, meta.display_box);
  assert.deepEqual(data.slice(0, 2), [meta.width, meta.height]);
  assert(data[2] > 170 && data[3] < 115 && data[4] < 30);
  const rotated = doc.number === 2;
  assert.equal(meta.rotation, rotated ? 90 : 0);
  assert.deepEqual(
    meta.display_box,
    rotated ? [348, 92, 464, 1108] : [92, 336, 1108, 452],
  );
  assert.match(
    await p.locator(".paper .evidence").innerText(),
    rotated ? /57 seconds/ : /24 seconds/,
  );
  const zoom = p.locator(".ocr-zoom");
  await zoom.click();
  assert.equal(await zoom.getAttribute("aria-pressed"), "true");
  await zoom.click();
  assert.equal(await zoom.getAttribute("aria-pressed"), "false");
  console.log(
    "Verified visible highlight",
    meta.page,
    meta.box,
    meta.display_box,
  );
  return result.url();
}
try {
  const admin = await session(owner);
  const doc = await publish(admin, enabled ? "guide-a.pdf" : "leaf-a.pdf");
  if (!enabled) {
    await admin.reload();
    await admin.locator("article.doc").first().waitFor();
    await ask(admin);
    await admin.locator(".response .cite").first().click();
    await admin
      .locator(".paper .evidence")
      .filter({ hasText: "24 seconds" })
      .waitFor();
    assert.equal(await admin.locator("img.ocr-page").count(), 0);
    assert.equal(
      (await admin.request.get(api + "/visual/1/1/1")).status(),
      404,
    );
    console.log("Disabled extension, native 24 seconds and no visual route");
  } else {
    const add = await admin.request.post(api + "/workspaces/1/members", {
      headers,
      data: { username: viewer.username, role: "viewer" },
    });
    assert.equal(add.status(), 200);
    const p = await session(viewer);
    await p.locator("article.doc").first().waitFor();
    await ask(p);
    const url = await open(p, doc);
    await p.screenshot({ path: "../.cache/nacre-browser.png" });
    const v2 = await publish(admin, "guide-b.pdf", "?document_id=" + doc.id);
    assert.equal(v2.number, 2);
    await p.reload();
    await p.locator(".response .cite").first().waitFor();
    assert.equal(await open(p, doc), url);
    await admin.reload();
    await admin.locator("article.doc").first().waitFor();
    await ask(admin);
    assert.notEqual(await open(admin, v2), url);
    const policy = await admin.request.post(
      api + "/documents/" + doc.id + "/permissions",
      {
        headers,
        data: { restricted: true, grants: [] },
      },
    );
    assert.equal(policy.status(), 200);
    assert.equal((await p.request.get(url)).status(), 404);
    await p.reload();
    await p.getByText("还没有文档", { exact: true }).waitFor();
    assert.equal(await p.locator(".ocr-page,.response .cite").count(), 0);
    assert(!(await p.locator("body").innerText()).includes("24 seconds"));
    console.log(
      "Version 1 pinned after replacement. Revoked viewer denied source and history.",
    );
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
