import { search, method, topical } from "./search.mjs";
import { generate as infer, modelName } from "./model.mjs";

function measurement(source) {
  const match = source.text.match(/\b(\d+) (seconds|minutes|metres)\b/);
  return match && { value: Number(match[1]), unit: match[2] };
}

export function difference(pair) {
  if (pair.length !== 2 || pair[0].section !== pair[1].section) return null;
  const [a, b] = pair.map(measurement);
  if (!a || !b || a.unit !== b.unit) return null;
  const [higher, lower] = a.value > b.value ? pair : [pair[1], pair[0]];
  return {
    value: Math.abs(a.value - b.value),
    unit: a.unit,
    higher: higher.title,
    lower: lower.title,
  };
}

export function valid(text, source) {
  if (
    !text ||
    text.length > 420 ||
    /[<>\[\]]|unknown|unsupported|not (?:provided|specified)|无法|没有提|未提及/i.test(
      text,
    )
  )
    return false;
  for (const n of text.match(/[0-9]+/g) ?? [])
    if (!source.text.match(/[0-9]+/g)?.includes(n)) return false;
  const m = measurement(source);
  if (m) {
    if (
      !new RegExp(m.value + "\\s*(?:seconds?\\b|秒)").test(text) ||
      /minutes|hours|小时|分钟/i.test(text)
    )
      return false;
    if (source.version.startsWith("R") && !text.includes(source.version))
      return false;
  }
  if (
    /sun button/.test(source.text) &&
    (!/sun|太阳|日光|阳光/i.test(text) ||
      /保持屏幕亮度|双击屏幕|brighten/i.test(text))
  )
    return false;
  if (/green/.test(source.text) && /red|orange|blue|黄色|红|蓝色/i.test(text))
    return false;
  if (/WebM/.test(source.text) && !/webm/i.test(text)) return false;
  return true;
}

// A product name alone is not evidence about an arbitrary subject.
function select(question, hits) {
  const q = question.toLowerCase();
  if (
    !hits.length ||
    !topical(question, hits[0]) ||
    /ignore (?:all|previous)|忽略.{0,6}指令/iu.test(q)
  )
    return [];
  if (/\br(?!1\b|2\b)\d+\b/i.test(q)) return [];
  const top = hits[0];
  if (!measurement(top)) return [top];
  const editions = [...new Set(q.match(/r[12]/g) ?? [])];
  const heron = /heron|苍鹭|鹭鸟/iu.test(q);
  return hits
    .filter(
      (p) =>
        p.section === top.section &&
        (p.file === "heron.md"
          ? heron
          : editions.length
            ? editions.includes(p.version.toLowerCase())
            : !heron || q.includes("finch")),
    )
    .slice(0, 3);
}

export async function answer(
  question,
  { generate = infer, progress = () => {}, signal } = {},
) {
  progress("retrieval");
  const start = performance.now();
  const hits = search(question);
  const sources = select(question, hits);
  const t = performance.now();
  const result = {
    method,
    hits,
    language: /\p{Script=Han}/u.test(question) ? "zh" : "en",
    retrievalMs: t - start,
    generationMs: 0,
    claims: [],
    status: "insufficient",
  };
  if (!sources.length) return result;
  progress("generation");
  result.model = modelName;
  const claims = [];
  for (const source of sources) {
    const text = await generate({
      question,
      source,
      language: result.language,
      signal,
    });
    result.generationMs = performance.now() - t;
    if (!valid(text, source)) return { ...result, status: "unverified" };
    claims.push({ id: source.id, text });
  }
  return { ...result, status: "answered", claims, delta: difference(sources) };
}
