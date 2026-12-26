import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync, readdirSync } from "node:fs";
import { stage } from "../stage.mjs";
test("deployable tree includes one endpoint and no local configuration or model", () => {
  const out = stage();
  const files = readdirSync(out, { recursive: true });
  assert.deepEqual(
    files.filter((x) => x.startsWith("api/")),
    ["api/ask.js"],
  );
  assert.ok(
    !files.some((x) =>
      /(^|\/)\.|\.env|\.gguf|\.py$|tests?|\.cache|node_modules/.test(x),
    ),
  );
  assert.deepEqual(
    files.filter((x) => x.startsWith("public/")).sort(),
    [
      "atlas.svg",
      "copy.js",
      "corpus.mjs",
      "index.html",
      "reader.js",
      "recorder.svg",
      "style.css",
    ].map((x) => "public/" + x),
  );
  const manifest = JSON.parse(readFileSync(out + "/package.json"));
  assert.equal(
    manifest.dependencies["@node-llama-cpp/linux-x64"],
    manifest.dependencies["node-llama-cpp"],
  );
});

test("headers and icon rewrites occupy separate routing blocks", () => {
  const cfg = JSON.parse(
    readFileSync(new URL("../vercel.json", import.meta.url)),
  );
  assert.ok(cfg.headers.every((rule) => !("rewrites" in rule)));
  assert.deepEqual(
    cfg.rewrites.map((r) => r.destination),
    ["/atlas.svg", "/atlas.svg"],
  );
});
