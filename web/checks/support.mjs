import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Only the isolated test harness supplies these values, through a private pipe.
export function readInput() {
  try {
    return JSON.parse(readFileSync(0, "utf8"));
  } catch {
    throw new Error("Expected browser test inputs on stdin.");
  }
}

export async function signIn(page, credentials, locale = "zh-CN") {
  const url = process.env.ATLAS_WEB_URL;
  assert.match(url, /^http:\/\/127\.0\.0\.1:\d+$/);
  await page.goto(url);
  // Existing regression flows explicitly exercise the Chinese interface.
  const [user, password, submit, collections] = {
    "zh-CN": ["用户名", "密码", "登录", "资料集合"],
    en: ["Username", "Password", "Sign In", "Collections"],
  }[locale];
  if ((await page.locator("html").getAttribute("lang")) !== locale)
    await page.locator(".language-switch").click();
  await page.getByLabel(user, { exact: true }).fill(credentials.username);
  // Playwright's error call log for fill() can contain its argument.
  try {
    await page.getByLabel(password, { exact: true }).fill(credentials.password);
  } catch {
    throw new Error("Unable to fill the local password field.");
  }
  const [response] = await Promise.all([
    page.waitForResponse(url + "/api/auth/login"),
    page.getByRole("button", { name: submit, exact: true }).click(),
  ]);
  assert.equal(response.status(), 200);
  await page
    .getByLabel(collections, { exact: true })
    .waitFor({ state: "attached" });
}
