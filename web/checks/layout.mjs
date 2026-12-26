import assert from "node:assert/strict";
import { join } from "node:path";
import { chromium } from "playwright";
import { readInput, signIn } from "./support.mjs";

const browser = await chromium.launch({
  channel: process.env.ATLAS_BROWSER || "chrome",
});
const issues = new Set();
try {
  const page = await browser.newPage({ locale: "zh-CN" });
  page.setDefaultTimeout(10000);
  const toggle = page.locator(".language-switch");
  const check = async (scope) => {
    const label = await page.locator("html").getAttribute("lang");
    const width = page.viewportSize().width;
    const errors = await page.evaluate((scope) => {
      const bad = [];
      const globe = document
        .querySelector(".language-switch")
        .getBoundingClientRect();
      for (const el of document.querySelectorAll(scope)) {
        const r = el.getBoundingClientRect();
        if (
          !r.width ||
          !r.height ||
          getComputedStyle(el).visibility === "hidden"
        )
          continue;
        if (
          el.scrollWidth > el.clientWidth + 1 ||
          r.right > innerWidth + 1 ||
          r.left < 0
        )
          bad.push("overflow " + el.tagName + "." + el.className);
        if (
          el.closest("header") &&
          el.tagName === "BUTTON" &&
          r.right + 8 > globe.left &&
          r.top < globe.bottom &&
          r.bottom > globe.top
        )
          bad.push(
            "insufficient switch clearance " + el.getAttribute("aria-label"),
          );
      }
      return bad;
    }, scope);
    for (const error of errors) issues.add([label, width, error].join(" "));
  };
  await signIn(page, readInput().credentials);
  const frames = () =>
    page.evaluate(
      () =>
        new Promise((resolve) =>
          requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
        ),
    );
  const capture = async (name) => {
    if (process.env.ATLAS_LAYOUT_SHOTS)
      await page.screenshot({
        path: join(process.env.ATLAS_LAYOUT_SHOTS, name + ".png"),
      });
  };
  for (const width of [1440, 1080, 901, 768, 390, 320]) {
    await page.setViewportSize({ width, height: width === 320 ? 568 : 860 });
    for (const locale of ["en", "zh-CN"]) {
      await toggle.press("Space");
      await frames();
      assert.equal(await page.locator("html").getAttribute("lang"), locale);
      assert(await toggle.evaluate((el) => document.activeElement === el));
      if (locale === "en" && [1440, 320, 901].includes(width))
        await capture("workspace-" + width);
      await check(
        "body,.language-switch,header,header button,.examples,.examples button,.composer,.composer small,.shelf,.documents,.team-account,.team-switch",
      );
      if (width <= 900) {
        await page.locator(".chat-header .mobile").click();
        await page.locator(".shelf.open .brand button").waitFor();
        await check(
          ".brand,.brand button,.shelf,.documents,.team-account,.team-switch",
        );
        if (width === 320 && locale === "en") await capture("drawer");
      }
      if (width === 320 || width === 901) {
        await page.locator(".collection-line .new").click();
        await check("dialog[open],dialog[open] form,dialog[open] button");
        const form = page.locator("dialog[open] form");
        await form.locator("input").fill("   ");
        await form.locator("input").press("Enter");
        await form.getByRole("alert").waitFor();
        await page.keyboard.press("Escape");
        await page.locator(".collection-line .new").click();
        await form.getByRole("alert").waitFor({ state: "detached" });
        await page.keyboard.press("Escape");
      }
      if (width <= 900) {
        await page.locator(".shelf .brand button").click();
        await frames();
      }
    }
  }
  assert.deepEqual([...issues], []);
  console.log(
    "Both languages fit six viewports from 320 to 1440 px, including keyboard focus, drawers and dialogs.",
  );
} finally {
  await browser.close();
}
