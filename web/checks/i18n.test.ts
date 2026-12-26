import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync, readdirSync } from "node:fs";
import ts from "typescript";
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

test("English copy has no untranslated Chinese strings", () => {
  for (const [key, value] of Object.entries(en))
    assert.doesNotMatch(value, /\p{Script=Han}/u, key);
});

test("Keep visible JSX copy and control labels in the catalogues", () => {
  const labels = new Set(["aria-label", "title", "placeholder", "alt"]);
  for (const file of readdirSync("app").filter((name) =>
    /^[a-z-]+\.tsx$/.test(name),
  )) {
    const source = ts.createSourceFile(
      file,
      readFileSync("app/" + file, "utf8"),
      ts.ScriptTarget.Latest,
      true,
    );
    function inspect(node: ts.Node) {
      const text = ts.isJsxText(node)
        ? node.text.trim()
        : ts.isJsxAttribute(node) &&
            labels.has(node.name.getText()) &&
            node.initializer &&
            ts.isStringLiteral(node.initializer)
          ? node.initializer.text
          : "";
      if (text !== "Atlas AI")
        assert.doesNotMatch(
          text,
          /[a-zA-Z]{2,}|\p{Script=Han}/u,
          file + " " + text,
        );
      ts.forEachChild(node, inspect);
    }
    inspect(source);
  }
});

test("Only technical terms and names stay in English in the Chinese interface", () => {
  const known = new Set(
    "TXT MD PDF DOCX MiB Markdown Redis UTF OCR Atlas AI API Ollama Dense RRF Finch Recorder Enter Shift".split(
      " ",
    ),
  );
  for (const [key, value] of Object.entries(zh)) {
    for (const word of value.replace(/\{\w+\}/g, "").match(/[A-Za-z]{2,}/g) ??
      [])
      assert.ok(known.has(word), key + " " + word);
  }
});

test("Upload errors are translated at render time and never echo server text", async () => {
  const { importIssue } = await import("../lib/imports");
  const issue = importIssue(
    "No extractable text. Upload a text PDF.",
    "docService",
  );
  assert.equal(translate("en", issue), en.docNoText);
  assert.equal(translate("zh-CN", issue), zh.docNoText);
  assert.equal(
    importIssue("unexpected server detail", "docService"),
    "docService",
  );
});
