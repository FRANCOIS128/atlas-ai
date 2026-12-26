import rows from "./corpus.mjs";

export const passages = Object.freeze(rows.map(Object.freeze));
export const method = "BM25 · bilingual terms";
const stop = new Set(
  "how many the does do of per in on a for and is an to have i it when what was which are each between both by how much can at my from about please if where this".split(
    " ",
  ),
);
const synonyms = [
  [
    /保存|回放|回看|重播|回溯|预录|回放缓存|重放|回录|倒带|回播|缓冲|缓存|\b(?:rewind|recorded|save|retrospective|pre-roll|prebuffer|retains?|preceding|longer|extra|duration)\b/iu,
    "replay",
  ],
  [
    /两版|两个版本|版本|旧版|新版|区别|比较|对比|差异|相差|\b(?:versions?|editions?|changed|changes|compare|difference|differs?|upgrade)\b/iu,
    "r1 r2",
  ],
  [/视频|录像|影像|画面|\bfootage\b/iu, "video"],
  [/秒|多久|时长|\b(?:secs?|second|long)\b/iu, "seconds"],
  [/导出|格式|文件类型|\b(?:exports?|format|codec)\b/iu, "export"],
  [
    /传输|拷贝|传送|电脑|连接|\b(?:transfers?|move|copy|download|transferring|laptop|cable)\b/iu,
    "transfer",
  ],
  [/完成|指示灯|颜色|绿灯|\b(?:colou?r|finished|done)\b/iu, "light"],
  [
    /屏幕|亮度|省电|节电|电池|调暗|\b(?:dim|battery|power|display|brightness)\b/iu,
    "screen",
  ],
  [
    /命名|编号|文件名|午夜|序号|\b(?:filename|named|naming|numbering)\b/iu,
    "sequence",
  ],
  [
    /保护|锁定|删除|星标|\b(?:delete[ds]?|deletion|protect(?:ed|ion)?|lock|erase[ds]?|prevent)\b/iu,
    "protect",
  ],
  [/按下|按钮|按键/iu, "press"],
  [/苍鹭|鹭鸟/iu, "heron"],
  [/雀鸟|雀录/iu, "finch"],
];

function terms(text) {
  return (text.toLowerCase().match(/[a-z0-9]+/g) ?? []).filter(
    (t) => !stop.has(t),
  );
}

const index = passages.map((p) =>
  terms([p.title, p.section, p.text].join(" ")),
);
const mean = index.flat().length / index.length;
const weights = new Map(
  [...new Set(index.flat())].map((term) => {
    const df = index.filter((doc) => doc.includes(term)).length;
    return [term, Math.log(1 + (index.length - df + 0.5) / (df + 0.5))];
  }),
);

function expand(question) {
  const query = new Set(terms(question));
  for (const [pattern, expansion] of synonyms) {
    if (pattern.test(question)) {
      if (
        expansion === "r1 r2" &&
        (query.has("heron") || query.has("r1") || query.has("r2"))
      )
        continue;
      for (const term of expansion.split(" ")) query.add(term);
    }
  }
  // The two numbered editions form the default scope for an unqualified replay question.
  if (
    !query.has("heron") &&
    !query.has("r1") &&
    !query.has("r2") &&
    (query.has("replay") || query.has("seconds") || query.has("video"))
  )
    query.add("finch");
  return query;
}

// Require content overlap beyond the document title, or an edition comparison.
export function topical(question, hit) {
  // Duration and product names alone cannot establish a policy or commercial term.
  if (
    /refund|warrant(y|ies)|money back|return (policy|window)|price|退款|保修|退货|价格/iu.test(
      question,
    ) &&
    !/refund|warranty|return (policy|window)|price/iu.test(hit.text)
  )
    return false;
  const subject = terms(hit.title);
  const query = expand(question);
  const content = terms(hit.section + " " + hit.text);
  return (
    content.some((t) => !subject.includes(t) && query.has(t)) ||
    (query.has("r1") &&
      query.has("r2") &&
      /compar|difference|chang|upgrade|vs\b|比较|区别|变化|对比|不同/iu.test(
        question,
      ))
  );
}

function relevantProduct(question, passage) {
  const finch = /finch|雀鸟|雀录|\br[12]\b/iu.test(question);
  const heron = /heron|苍鹭|鹭鸟/iu.test(question);
  if (finch === heron) return true;
  return passage.title.startsWith(heron ? "Heron" : "Finch");
}

export function search(question) {
  const query = expand(question);
  return passages
    .map((p, i) => {
      let score = 0;
      for (const term of query) {
        const freq = index[i].filter((t) => t === term).length;
        if (freq)
          score +=
            (weights.get(term) * freq * 2.2) /
            (freq + 1.2 * (0.25 + (0.75 * index[i].length) / mean));
      }
      return { ...p, score };
    })
    .filter((p) => p.score > 0 && relevantProduct(question, p))
    .sort(
      (a, b) =>
        b.score - a.score || a.file.localeCompare(b.file) || a.line - b.line,
    )
    .slice(0, 5);
}
