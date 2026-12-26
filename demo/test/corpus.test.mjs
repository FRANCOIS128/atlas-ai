import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { passages } from "../lib/search.mjs";

test("all authorised quotes point back to immutable original lines", () => {
  const seen = new Set();
  assert.deepEqual([...new Set(passages.map((p) => p.file))].sort(), [
    "field-notes.md",
    "finch-r1.md",
    "finch-r2.md",
    "heron.md",
  ]);
  for (const p of passages) {
    const base =
      p.file === "field-notes.md" ? "../manuals/" : "../../examples/";
    const source = readFileSync(
      new URL(base + p.file, import.meta.url),
      "utf8",
    );
    assert.equal(source.split("\n")[p.line - 1], p.text);
    assert.equal(seen.has(p.id), false);
    assert.ok(p.title && p.section && p.version && Object.isFrozen(p));
    assert.doesNotMatch(p.text, /refund/i);
    seen.add(p.id);
  }
});

test("field guide distinguishes battery-saving and transfer instructions", async () => {
  const { search } = await import("../lib/search.mjs");
  assert.match(
    search("How do I prevent clips from being erased?")[0].text,
    /star button/,
  );
  assert.match(search("如何省电？")[0].text, /screen/i);
  assert.match(
    search("What colour indicates a complete transfer?")[0].text,
    /green/i,
  );
});
