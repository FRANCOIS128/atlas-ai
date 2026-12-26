import assert from "node:assert/strict";
import { chromium } from "playwright";

const url = process.env.ATLAS_WEB_URL;
assert.match(url, /^http:\/\/127\.0\.0\.1:\d+$/);
const browser = await chromium.launch({
  channel: process.env.ATLAS_BROWSER || "chrome",
});
try {
  for (const width of [1440, 375]) {
    const context = await browser.newContext({
      locale: "zh-CN",
      viewport: { width, height: 830 },
    });
    const p = await context.newPage(),
      errors = [];
    p.on("pageerror", (e) => errors.push(e.name));
    p.on("console", (m) => {
      if (m.type() === "error" || /hydrat/i.test(m.text()))
        errors.push(m.type());
    });
    await context.route("**/api/auth/status", (r) =>
      r.fulfill({ json: { user: null } }),
    );
    await p.goto(url);
    const toggle = p.locator(".language-switch");
    assert.equal(await p.locator("html").getAttribute("lang"), "en");
    assert.equal(await p.locator("h1").innerText(), "Sign in to Atlas AI");
    assert.equal(await toggle.innerText(), "中文");
    const username = p.locator('input[name="username"]');
    await p.getByRole("button", { name: "Sign In", exact: true }).click();
    await p
      .getByText("Please fill in this field.", { exact: true })
      .waitFor({ timeout: 3000 });
    assert(await username.evaluate((el) => el === document.activeElement));
    await toggle.click();
    await p.getByText("请填写此项。").waitFor();
    await toggle.click();
    await username.fill("sample");
    await p
      .locator("form")
      .getByRole("alert")
      .waitFor({ state: "detached", timeout: 3000 });
    await toggle.focus();
    await p.keyboard.press("Enter");
    await p.getByText("登录阅读工作区").waitFor();
    assert.equal(await username.inputValue(), "sample");
    assert.equal(await p.title(), "Atlas AI · 阅读工作区");
    await p.reload();
    await p.getByLabel("用户名").waitFor();
    assert.equal(await p.locator("html").getAttribute("lang"), "zh-CN");
    const saved = (await context.cookies()).find(
      (c) => c.name === "atlas_locale",
    );
    assert.ok(saved.expires > Date.now() / 1000 + 86400);
    assert.equal(await toggle.innerText(), "English");
    await toggle.click();
    await p.getByLabel("Username").waitFor();
    assert.equal(await p.title(), "Atlas AI · Reading Workspace");
    assert.deepEqual(errors, []);
    await context.close();
    console.log(
      "English first, keyboard switch, retained input, metadata, reload and switch back",
      width,
    );
  }
} finally {
  await browser.close();
}
