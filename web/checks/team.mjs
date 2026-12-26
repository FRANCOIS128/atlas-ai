import assert from "node:assert/strict";
import { chromium } from "playwright";
import { readInput, signIn } from "./support.mjs";

const { owner, member, first, second, question, waitMs } = readInput();
const api = process.env.ATLAS_WEB_URL + "/api";
const members = "/workspaces/" + first.workspace + "/members";
const documentPath = "/documents/" + first.document;
const button = (page, name) => page.getByRole("button", { name, exact: true });
const field = (page, name) => page.getByLabel(name, { exact: true });
const browser = await chromium.launch({
  channel: process.env.ATLAS_BROWSER || "chrome",
});
const errors = [];
async function session(account) {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    locale: "zh-CN",
  });
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  page.on("pageerror", (error) => errors.push(error.name));
  await signIn(page, account);
  await page
    .locator(".doc .filename")
    .filter({ hasText: "Finch.md" })
    .waitFor();
  return page;
}

async function submit(page, name, path, method = "POST") {
  const [result] = await Promise.all([
    page.waitForResponse(
      (r) => r.url() === api + path && r.request().method() === method,
    ),
    button(page, name).click(),
  ]);
  assert.equal(result.status(), method === "DELETE" ? 204 : 200);
  return result;
}

async function assign(page, role) {
  await button(page, "成员管理").click();
  await field(page, "成员用户名").fill(member.username);
  await field(page, "角色").selectOption(role);
  const result = await submit(page, "保存成员", members);
  const record = await result.json();
  assert.equal(record.role, role);
  return record.user_id;
}

async function grant(page, access) {
  await button(page, "文档权限").click();
  await field(page, "限制访问").check();
  await field(page, member.username + " 的文档权限").selectOption(access);
  await submit(page, "保存权限", documentPath + "/permissions");
}

async function switchTo(page, target) {
  await field(page, "工作区").selectOption(String(target.workspace));
  await page.waitForFunction(
    (id) =>
      document.querySelector('select[aria-label="资料集合"]')?.value ===
      String(id),
    target.collection,
  );
  await page
    .locator(".doc .filename")
    .filter({ hasText: "Finch.md" })
    .waitFor();
  await page.locator(".intro").waitFor();
  assert.equal(await field(page, "提问").inputValue(), "");
  assert.equal(await page.locator(".turn, .paper").count(), 0);
}

async function ask(page, seconds) {
  const input = field(page, "提问");
  await input.fill(question);
  await button(page, "发送问题").click();
  await page.locator(".response .cite").first().click({ timeout: waitMs });
  const source = page.locator(".paper .evidence");
  await source.waitFor();
  assert((await source.textContent()).includes(seconds + " seconds"));
  assert(
    (await page.locator(".response").innerText()).includes(String(seconds)),
  );
}

async function signOut(page) {
  await button(page, "退出登录").click();
  await button(page, "登录").waitFor();
  assert.equal(await page.locator(".doc,.turn,.paper").count(), 0);
  assert.equal((await page.request.get(api + "/auth/me")).status(), 401);
}

async function checkRevoked(page) {
  await page.getByText("无可用工作区", { exact: true }).waitFor();
  assert.equal(await page.locator(".doc,.turn,.paper").count(), 0);
  assert(
    !/Finch|20 seconds|47 seconds/.test(
      await page.locator("body").textContent(),
    ),
  );
  assert.equal(
    (await page.request.get(api + documentPath + "/chunks")).status(),
    403,
  );
}

try {
  const admin = await session(owner);
  await field(admin, "提问").fill("Unsent draft");
  // Hold the first upload while switching. Never replay file two in the new scope.
  const uploads = [];
  let release;
  const hold = new Promise((resolve) => {
    release = resolve;
  });
  const route = "**/api/imports?*";
  await admin.route(route, async (r) => {
    if (r.request().method() !== "POST") return r.continue();
    uploads.push(r.request().headers()["x-atlas-workspace"]);
    await hold;
    await r.abort().catch(() => {});
  });
  const started = admin.waitForRequest(
    (r) => r.method() === "POST" && r.url().includes("/api/imports?"),
  );
  await admin.locator("#add-files").setInputFiles(
    ["one.txt", "two.txt"].map((name) => ({
      name,
      mimeType: "text/plain",
      buffer: Buffer.from("Draft."),
    })),
  );
  await started;
  await switchTo(admin, second);
  release();
  await admin.unroute(route);
  assert.deepEqual(uploads, [String(first.workspace)]);
  await ask(admin, 47);
  await switchTo(admin, first);
  const memberId = await assign(admin, "editor");
  const reader = await session(member);
  await button(reader, "更新版本").waitFor();
  await assign(admin, "viewer");
  await reader.bringToFront();
  await reader.locator(".doc .state").filter({ hasText: "只读" }).waitFor();
  assert.equal(await reader.locator("#add-files,.drop").count(), 0);
  for (const label of [
    "更新版本",
    "新建集合",
    "删除文档",
    "文档权限",
    "成员管理",
  ])
    assert.equal(await button(reader, label).count(), 0);

  const read = () => reader.request.get(api + documentPath + "/chunks");
  assert.equal((await read()).status(), 200);
  const headers = {
    "X-Atlas-CSRF": "1",
    "X-Atlas-Workspace": String(first.workspace),
  };
  // The same session and CSRF headers must work for an allowed POST.
  const search = await reader.request.post(api + "/search", {
    headers,
    data: {
      query: "Finch",
      strategy: "keyword",
      collection_id: first.collection,
    },
  });
  assert.equal(search.status(), 200);
  const hits = await search.json();
  assert(
    hits.length > 0 && hits.every((hit) => hit.document_id === first.document),
  );
  const denied = await reader.request.delete(api + documentPath, { headers });
  assert.equal(denied.status(), 403);
  const hidden = await reader.request.get(api + "/collections", {
    headers: { "X-Atlas-Workspace": String(second.workspace) },
  });
  assert.equal(hidden.status(), 403);

  await grant(admin, "none");
  await reader.bringToFront();
  await reader.getByText("还没有文档", { exact: true }).waitFor();
  assert.equal((await read()).status(), 404);
  await grant(admin, "read");
  await reader.bringToFront();
  await reader.locator(".doc .state").filter({ hasText: "只读" }).waitFor();
  assert.equal((await read()).status(), 200);
  await ask(reader, 20);
  // Reuse the same cookie jar and local storage. The second account should
  // start without the member's conversation, even in the same collection.
  await signOut(reader);
  await signIn(reader, owner);
  await reader.locator(".intro").waitFor();
  assert.equal(await reader.locator(".turn,.paper").count(), 0);
  await signOut(reader);
  await signIn(reader, member);
  await reader.locator(".response .cite").first().click();
  await reader.locator(".paper .evidence").waitFor();
  await button(admin, "成员管理").click();
  const remove = button(admin, "移除 " + member.username);
  await remove.click();
  await button(admin, "取消").click();
  assert.equal((await read()).status(), 200);
  await remove.click();
  await submit(admin, "移除", members + "/" + memberId, "DELETE");
  await reader.bringToFront();
  await checkRevoked(reader);
  await reader.reload();
  await checkRevoked(reader);
  // If logout fails, focus must not reveal the old view. Retry binds to the same ID.
  const logoutPath = api + "/auth/logout";
  const accounts = [];
  await admin.route(logoutPath, (r) => {
    accounts.push(r.request().headers()["x-atlas-account"]);
    return accounts.length === 1
      ? r.fulfill({ status: 503, json: { status: "offline" } })
      : r.continue();
  });
  await button(admin, "退出登录").click();
  await button(admin, "重试退出").waitFor();
  await admin.evaluate(() => window.dispatchEvent(new Event("focus")));
  await button(admin, "重试退出").click();
  await button(admin, "登录").waitFor();
  assert(accounts[0] && accounts[1] === accounts[0]);
  assert.equal((await admin.request.get(api + "/auth/me")).status(), 401);
  assert.deepEqual(errors, []);
  console.log(
    "Two isolated sessions passed. Workspace switch cleared draft, answer and source. Same filename yielded 47s and 20s.",
  );
  console.log(
    "Editor to viewer, delete 403, other workspace 403, document 200/404/200, revoked 403 live and after reload, logout 401.",
  );
} finally {
  await browser.close();
}
