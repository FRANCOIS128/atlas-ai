import assert from "node:assert/strict";
import test from "node:test";
import { en, zh, resolveLocale, formatters, translate } from "../lib/i18n";

test("English is the default even for malformed preferences", () => {
  for (const value of [undefined, "", "zh", "zh-TW", "fr", "__proto__"])
    assert.equal(resolveLocale(value), "en");
  assert.equal(resolveLocale("zh-CN"), "zh-CN");
  assert.equal(translate("zh-CN", "pageTitle", {}, {}), en.pageTitle);
});
test("Both dictionaries have matching keys and placeholders", () => {
  assert.deepEqual(Object.keys(zh).sort(), Object.keys(en).sort());
  const fields = (s: string) => s.match(/\{\w+\}/g)?.sort() ?? [];
  for (const k of Object.keys(en) as (keyof typeof en)[]) {
    assert.ok(en[k].trim() && zh[k].trim(), k);
    assert.deepEqual(fields(zh[k]), fields(en[k]), k);
  }
});
test("Use Australian and Chinese formatting, with locale-specific plurals", () => {
  const au = formatters("en"),
    cn = formatters("zh-CN");
  assert.equal(au.number(12345), "12,345");
  assert.equal(au.plural(1), "one");
  assert.equal(cn.plural(1), "other");
  const d = new Date(2026, 9, 25, 14, 15);
  assert.match(au.dateTime(d), /Oct/);
  assert.match(cn.dateTime(d), /10/);
});
