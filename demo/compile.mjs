import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { basename } from "node:path";

// Keep this list explicit. No directory traversal, uploads or evaluation data.
const files = [
  ["../examples/finch-r1.md", "R1"],
  ["../examples/finch-r2.md", "R2"],
  ["../examples/heron.md", "1.0"],
  ["manuals/field-notes.md", "1.0"],
];

const rows = files.flatMap(([path, version]) => {
  const file = basename(path);
  const body = readFileSync(new URL(path, import.meta.url), "utf8");
  const digest = createHash("sha256").update(body).digest("hex");
  const lines = body.split("\n");
  const title = lines[0].slice(2);
  let section;
  return lines.flatMap((text, index) => {
    if (text.startsWith("## ")) section = text.slice(3);
    if (!index || !text || text.startsWith("## ")) return [];
    if (!section || text.length > 800 || !lines[0].startsWith("# "))
      throw Error(file);
    const line = index + 1;
    return [
      {
        id: digest.slice(0, 16) + "-" + line,
        file,
        title,
        version,
        section,
        line,
        text,
      },
    ];
  });
});
writeFileSync(
  new URL("lib/corpus.mjs", import.meta.url),
  "export default " + JSON.stringify(rows, null, 2) + "\n",
);
