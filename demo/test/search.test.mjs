import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { search } from "../lib/search.mjs";

function checkSource(hit, file, line) {
  assert.equal(hit.file, file);
  assert.equal(hit.line, line);
  const original = readFileSync(
    new URL(`../../examples/${file}`, import.meta.url),
    "utf8",
  );
  assert.equal(hit.text, original.split(/\r?\n/)[line - 1]);
  for (const field of ["title", "version", "section"]) {
    assert.ok(hit[field], `Missing ${field} for ${file}`);
  }
}

for (const question of [
  "What changed between Finch Recorder R1 and R2?",
  "How many seconds of video does each version save?",
  "Which version has a longer replay buffer, and by how much?",
  "请比较两个版本的 Replay 功能。",
  "两个版本各能保存多少秒的视频？",
]) {
  test(`both Finch passages outrank Heron for “${question}”`, () => {
    const pair = search(question).slice(0, 2);
    assert.equal(pair.length, 2);
    pair.sort((a, b) => a.file.localeCompare(b.file));
    checkSource(pair[0], "finch-r1.md", 5);
    checkSource(pair[1], "finch-r2.md", 5);
    assert.match(pair[0].text, /20 seconds/);
    assert.match(pair[1].text, /47 seconds/);
  });
}

test("an explicit product and edition take priority", () => {
  checkSource(
    search("How long is the finch r1 replay buffer?")[0],
    "finch-r1.md",
    5,
  );
  checkSource(search("Finch R2 回放可以保存几秒？")[0], "finch-r2.md", 5);
  checkSource(
    search("What format does Heron export clips in?")[0],
    "heron.md",
    9,
  );
});

test("no term overlap produces no candidates", () => {
  assert.deepEqual(search("xylophone quasar zx0987"), []);
});

test("retrieved passages are stable, unique and ranked by positive scores", () => {
  const query = "Finch R1 R2 and Heron Recorder Replay replay export";
  const hits = search(query);
  assert.ok(hits.length >= 3 && hits.length <= 5);
  assert.deepEqual(search(query), hits);
  assert.equal(new Set(hits.map((hit) => hit.id)).size, hits.length);
  assert.equal(
    new Set(hits.map((hit) => `${hit.file}:${hit.line}`)).size,
    hits.length,
  );
  for (const [i, hit] of hits.entries()) {
    assert.ok(hit.id != null);
    assert.ok(Number.isFinite(hit.score) && hit.score > 0);
    if (i) assert.ok(hits[i - 1].score >= hit.score);
  }
});

test("shared product terms do not introduce invented policy evidence", () => {
  const hits = search("What is the refund policy for Finch Recorder?");
  for (const hit of hits) {
    assert.doesNotMatch(hit.text, /refund|money back/i);
  }
});
