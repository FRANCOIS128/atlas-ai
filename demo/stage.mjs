import {
  copyFileSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";
import { join } from "node:path";
import "./compile.mjs";

const root = fileURLToPath(new URL(".", import.meta.url));
export function stage() {
  const cache = join(root, ".cache");
  mkdirSync(cache, { recursive: true });
  const out = mkdtempSync(join(cache, "deployment-"));
  for (const dir of ["lib", "api", "public"]) mkdirSync(join(out, dir));
  for (const path of [
    "vercel.json",
    "api/ask.js",
    "lib/answer.mjs",
    "lib/model.mjs",
    "lib/search.mjs",
    "lib/limit.mjs",
    "lib/corpus.mjs",
    "public/atlas.svg",
    "public/copy.js",
    "public/index.html",
    "public/reader.js",
    "public/recorder.svg",
    "public/style.css",
  ])
    copyFileSync(join(root, path), join(out, path));
  copyFileSync(join(root, "lib/corpus.mjs"), join(out, "public/corpus.mjs"));

  // Install just the pinned CPU backend for Vercel Linux. Skip optional GPU binaries.
  const read = (name) => JSON.parse(readFileSync(join(root, name), "utf8"));
  const manifest = read("package.json");
  const lock = read("package-lock.json");
  delete manifest.scripts;
  const cpu = "@node-llama-cpp/linux-x64";
  const backend = lock.packages["node_modules/" + cpu];
  if (backend.version !== manifest.dependencies["node-llama-cpp"])
    throw Error("Mismatched native backend");
  delete backend.optional;
  manifest.dependencies[cpu] = backend.version;
  lock.packages[""].dependencies = manifest.dependencies;
  writeFileSync(join(out, "package.json"), JSON.stringify(manifest, null, 2));
  writeFileSync(join(out, "package-lock.json"), JSON.stringify(lock, null, 2));
  return out;
}
if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url)
  console.log(stage());
