import corpus from "./corpus.mjs";
import { copy } from "./copy.js";
const $ = (s) => document.querySelector(s);
const all = (s) => document.querySelectorAll(s);
const paths = {
  globe:
    "M3 12a9 9 0 1 0 18 0 9 9 0 1 0 -18 0M3 12h18M12 3Q4 12 12 21Q20 12 12 3",
  library: "M4 4v16M8 4v16M12 6v14M16 4l5 15",
  chat: "M21 11a9 8 0 0 1-12 7.5L3 21l1.5-6A9 8 0 1 1 21 11Z",
  book: "M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5Q16 3 12 6v14",
  back: "M20 12H4l7-7m-7 7 7 7",
  close: "M6 6l12 12M6 18 18 6",
  reset: "M4 4v6h6M4 10a8 8 0 1 1 1 7",
  send: "M12 20V4m-7 7 7-7 7 7",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3",
  layers: "M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
  file: "M5 2h9l5 5v15H5zM14 2v6h5M9 12h6m-6 4h5",
  arrow: "M5 18 18 5M7 5h11v11",
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS(svg.namespaceURI, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", paths[name]);
  svg.append(path);
  return svg;
}
function el(tag, text, cls) {
  const n = document.createElement(tag);
  if (text != null) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
function button(text, fn, cls) {
  const n = el("button", text, cls);
  n.onclick = fn;
  return n;
}
const mobile = matchMedia("(max-width: 960px)");
let locale = "en";
try {
  if (localStorage.getItem("atlas-language") === "zh") locale = "zh";
} catch {
  /* Browser storage is optional. */
}
let t,
  active,
  focusTarget,
  selected = corpus[0],
  highlight = false;
const q = $("#question"),
  thread = $("#thread"),
  scroll = $("#scroll");
const docs = [...new Map(corpus.map((row) => [row.file, row])).values()];
function documentView() {
  for (const item of all("#files button"))
    item.setAttribute(
      "aria-pressed",
      String(item.dataset.file === selected.file),
    );
  const paper = $(".paper");
  const meta = el("div", selected.file, "filename");
  meta.prepend(icon("file"));
  paper.replaceChildren(
    meta,
    el("h3", selected.title),
    el("div", t.version + " " + selected.version, "edition"),
  );
  for (const row of corpus.filter((row) => row.file === selected.file)) {
    const section = el("section");
    const match = highlight && row.id === selected.id;
    const line = el("span", t.line + " " + row.line, "line");
    const body = el("p");
    body.append(el(match ? "mark" : "span", row.text));
    section.append(line, el("h4", row.section), body);
    paper.append(section);
    if (match)
      $(".hint").textContent =
        t.source + " · " + row.file + " · " + line.textContent;
  }
  if (!highlight) $(".hint").textContent = t.hint;
}
function show(row, highlighted, event) {
  selected = row;
  highlight = highlighted;
  focusTarget = event.currentTarget;
  document.body.dataset.panel = "viewer";
  documentView();
  const paper = $(".paper");
  paper.focus({ preventScroll: true });
  paper.scrollTop = 0;
  $("mark")?.scrollIntoView({ block: "nearest" });
}
function back() {
  document.body.dataset.panel = "chat";
  const focus = focusTarget?.offsetWidth ? focusTarget : q;
  focus.focus();
}
function language() {
  t = copy[locale];
  document.documentElement.lang = locale === "zh" ? "zh-CN" : "en";
  document.title = "Atlas AI · " + t.live;
  for (const n of all("[data-i]")) n.textContent = t[n.dataset.i];
  for (const id of ["back", "open", "close", "send", "question"]) {
    const n = $("#" + id);
    n.title = t[id];
    n.setAttribute("aria-label", t[id]);
  }
  q.placeholder = t.question;
  $("#questions").replaceChildren(
    ...t.questions.map((text) => {
      const n = button(text, () => submit(text), "suggestion");
      n.append(icon("arrow"));
      return n;
    }),
  );
  documentView();
}
function label(tag, key, cls) {
  const n = el(tag, t[key], cls);
  n.dataset.i = key;
  return n;
}
function render(n, r) {
  n.replaceChildren();
  const tag = el("div", null, "speaker");
  tag.append(el("b", "Atlas AI"));
  if (r.model) tag.append(el("span", r.model));
  n.append(tag);
  if (r.status === "answered") {
    r.claims.forEach(({ text, id }, i) => {
      const hit = r.hits.find((h) => h.id === id);
      const b = button(
        "[" + (i + 1) + "]",
        (event) => show(hit, true, event),
        "cite",
      );
      b.dataset.cite = id;
      b.title = hit.file + " · " + hit.line;
      const p = el("p", text);
      p.append(" ", b);
      n.append(p);
    });
    if (r.delta) {
      const { value, higher, lower, unit } = r.delta;
      n.append(
        el(
          "p",
          r.language === "zh"
            ? higher + " 比 " + lower + " 多保存 " + value + " 秒。"
            : higher +
                " saves " +
                value +
                " " +
                unit +
                " more than " +
                lower +
                ".",
          "delta",
        ),
      );
    }
  } else {
    if (r.status === "insufficient") n.append(label("b", "insufficient"));
    n.append(label("p", r.status === "insufficient" ? "gap" : "unverified"));
  }
  const details = el("details");
  details.append(label("summary", "details"), el("strong", r.method));
  const timing = el("p");
  timing.append(
    label("span", "time"),
    " " + r.retrievalMs.toFixed(2) + " ms · ",
    label("span", "gen"),
    " " + r.generationMs.toFixed(0) + " ms",
  );
  details.append(timing);
  r.hits.forEach((hit) => {
    const link = button(
      hit.file + " · L" + hit.line + " · " + hit.score.toFixed(3),
      (e) => show(hit, true, e),
    );
    details.append(link, el("p", hit.text));
  });
  n.append(details);
}
function fail(n, key, question) {
  n.replaceChildren(label("span", key));
  const b = button(t.again, () => submit(question), "retry");
  b.dataset.i = "again";
  n.append(b);
}
async function submit(question) {
  if (active || !question.trim()) return;
  const controller = (active = new AbortController());
  const timer = setTimeout(() => controller.abort(), 85000);
  $("#welcome").hidden = true;
  $("#clear").hidden = false;
  $("#send").disabled = true;
  if (question === q.value) q.value = "";
  const card = el("article");
  thread.append(el("p", question, "ask"), card);
  card.append(label("span", "retrieval", "loading"));
  scroll.scrollTop = scroll.scrollHeight;
  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question }),
      signal: controller.signal,
    });
    if (!response.ok) {
      const { error } = await response.json();
      return fail(
        card,
        ["daily", "busy", "rate"].includes(error) ? error : "error",
        question,
      );
    }
    const reader = response.body
      .pipeThrough(new TextDecoderStream())
      .getReader();
    let buffer = "",
      result;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines.filter(Boolean)) {
        const row = JSON.parse(line);
        if (result || row.type === "error") throw Error();
        if (row.type === "complete") result = row.result;
        else if (row.type === "generation")
          card.replaceChildren(label("span", "generation", "loading"));
      }
    }
    if (!result || buffer.trim()) throw Error();
    if (controller === active) render(card, result);
  } catch {
    if (controller === active) fail(card, "error", question);
  } finally {
    clearTimeout(timer);
    if (active === controller) {
      active = null;
      $("#send").disabled = false;
      scroll.scrollTop = scroll.scrollHeight;
    }
  }
}
for (const n of all("[data-icon]")) n.append(icon(n.dataset.icon));
for (const row of docs) {
  const b = button(null, (event) => show(row, false, event));
  b.dataset.file = row.file;
  const info = el("span", row.title);
  info.append(el("small", row.file));
  b.append(icon("file"), info);
  $("#files").append(b);
}
$("#language").onclick = () => {
  locale = locale === "en" ? "zh" : "en";
  try {
    localStorage.setItem("atlas-language", locale);
  } catch {
    /* Keep this tab usable in private mode. */
  }
  language();
};
$("#open").onclick = (event) => {
  focusTarget = event.currentTarget;
  document.body.dataset.panel = "library";
  $("#close").focus();
};
$("#close").onclick = $("#back").onclick = back;
document.onkeydown = (e) => {
  if (e.key === "Escape" && mobile.matches) back();
};
$("form").onsubmit = (e) => {
  e.preventDefault();
  submit(q.value);
};
q.onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    submit(q.value);
  }
};
$("#clear").onclick = () => {
  active?.abort();
  active = null;
  $("#send").disabled = false;
  $("#welcome").hidden = false;
  $("#clear").hidden = true;
  thread.replaceChildren();
  selected = corpus[0];
  highlight = false;
  focusTarget = null;
  documentView();
  scroll.scrollTop = 0;
  q.value = "";
  q.focus();
};
language();
