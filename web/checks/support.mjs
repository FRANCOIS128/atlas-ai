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

export async function signIn(page, credentials) {
  const url = process.env.ATLAS_WEB_URL;
  assert.match(url, /^http:\/\/127\.0\.0\.1:\d+$/);
  await page.goto(url);
  // Existing regression flows explicitly exercise the Chinese interface.
  if ((await page.locator("html").getAttribute("lang")) !== "zh-CN")
    await page.locator(".language-switch").click();
  await page.getByLabel("用户名", { exact: true }).fill(credentials.username);
  // Playwright's error call log for fill() can contain its argument.
  try {
    await page.getByLabel("密码", { exact: true }).fill(credentials.password);
  } catch {
    throw new Error("Unable to fill the local password field.");
  }
  const [response] = await Promise.all([
    page.waitForResponse(url + "/api/auth/login"),
    page.getByRole("button", { name: "登录", exact: true }).click(),
  ]);
  assert.equal(response.status(), 200);
  await page
    .getByLabel("资料集合", { exact: true })
    .waitFor({ state: "attached" });
}
