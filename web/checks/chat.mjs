import assert from "node:assert/strict";
import { chromium } from "playwright";
import { readInput, signIn } from "./support.mjs";

const { ATLAS_WEB_URL: web, ATLAS_API_URL: api } = process.env;
assert.match(web, /^http:\/\/127\.0\.0\.1:\d+$/);
assert.match(api, /^http:\/\/127\.0\.0\.1:\d+$/);

const browser = await chromium.launch({
  channel: process.env.ATLAS_BROWSER || "chrome",
});
try {
  const page = await browser.newPage({
    viewport: { width: 1380, height: 860 },
  });
  page.setDefaultTimeout(10000);
  const button = (name) => page.getByRole("button", { name, exact: true });
  const question = page.getByRole("textbox", { name: "提问", exact: true });
  const text = (value) =>
    page.getByRole("log").getByText(value, { exact: true }).first();
  const empty = text("暂无已索引的资料。");
  const threads = "/collections/1/conversations";
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  const read = async (path) => {
    const response = await page.request.get(api + path);
    assert.equal(response.status(), 200);
    return response.json();
  };
  const send = async (value) => {
    await question.fill(value);
    await question.press("Enter");
  };
  const stream = "**/api/**/stream";
  const stop = button("停止生成");
  const initial = "回放能保存几秒？";
  const interrupted = "断线后的问题";
  await signIn(page, readInput().credentials);
  assert.deepEqual(await read(threads), []);
  const toggle = page.locator(".language-switch");
  await button("哪个版本的回放缓冲时间更长？").click();
  await toggle.click();
  const composer = page.getByLabel("Ask a question", { exact: true });
  assert.equal(await composer.inputValue(), "哪个版本的回放缓冲时间更长？");
  await composer.fill("");
  await button("What changed between Finch Recorder R1 and R2?").click();
  assert.equal(
    await composer.inputValue(),
    "What changed between Finch Recorder R1 and R2?",
  );
  await toggle.click();
  assert.equal(
    await question.inputValue(),
    "What changed between Finch Recorder R1 and R2?",
  );
  assert.deepEqual(await read(threads), []);
  await send(initial);
  await empty.waitFor();
  const [thread] = await read(threads);
  assert.equal(thread.title, initial);
  const history = threads + "/" + thread.id + "/messages";
  const [first] = await read(history);
  assert.equal(first.status, "empty_library");
  assert.equal(first.question, initial);
  await page.reload();
  await empty.waitFor();
  await text(initial).waitFor();
  await button("新建对话").click();
  await empty.waitFor({ state: "hidden" });
  await button("历史对话").click();
  await page.getByRole("button", { name: initial }).click();
  await empty.waitFor();
  console.log(
    "An empty-library answer survived reload and history navigation.",
  );

  // Close a simulated SSE body after the first event, midway through a final frame.
  let interruptedId;
  await page.route(
    stream,
    async (route) => {
      interruptedId = route.request().postDataJSON().request_id;
      await route.fulfill({
        contentType: "text/event-stream",
        body: 'id: 700:1\nevent: retrieval\ndata: {"type":"retrieval","message_id":700,"seq":1}\n\nid: 700:2\nevent: complete\ndata: {"message":{"answer":"unverified-draft"',
      });
    },
    { times: 1 },
  );
  await send(interrupted);
  await page
    .getByText(/连接中断/)
    .first()
    .waitFor();
  assert.equal(await page.getByText("unverified-draft").count(), 0);
  const realRetry = page.waitForResponse(stream);
  await button("重试回答").last().click();
  const response = await realRetry;
  assert.equal(response.status(), 200);
  const retry = response.request().postDataJSON();
  assert.equal(retry.question, interrupted);
  assert.notEqual(retry.request_id, interruptedId);
  // Assert the new terminal result in the transcript, not just an HTTP 200 header.
  await page
    .getByRole("log")
    .getByText("暂无已索引的资料。", { exact: true })
    .nth(1)
    .waitFor();
  await stop.waitFor({ state: "hidden" });
  const recovered = await read(history);
  assert.equal(recovered.length, 2);
  assert.equal(recovered[1].request_id, retry.request_id);
  assert.equal(recovered[1].status, "empty_library");
  console.log(
    "Simulated early EOF hid the draft. A fresh request completed through FastAPI.",
  );

  // Hold a real response after the database commit. FastAPI can still resolve
  // cancellation against the same UUID while the browser is waiting.
  async function delay(value, action) {
    let release;
    const gate = new Promise((resolve) => {
      release = resolve;
    });
    let ready;
    const upstream = new Promise((resolve) => {
      ready = resolve;
    });
    let requests = 0;
    const hold = async (route) => {
      requests++;
      const response = await route.fetch();
      ready(route.request().postDataJSON().request_id);
      await gate;
      await route.fulfill({ response });
    };
    await page.route(stream, hold);
    try {
      await question.fill(value);
      await question.press("Enter");
      await page.keyboard.press("Enter");
      await stop.waitFor();
      const id = await upstream;
      await action(id);
    } finally {
      release();
      await page.unrouteAll({ behavior: "wait" });
    }
    await stop.waitFor({ state: "hidden" });
    assert.equal(requests, 1);
  }

  const stopped = "停止等待回答";
  await delay(stopped, async (id) => {
    const cancelled = page.waitForResponse("**/messages/" + id + "/cancel");
    await stop.click();
    assert.equal((await cancelled).status(), 200);
  });
  assert.equal(
    (await read(history)).filter((row) => row.question === stopped).length,
    1,
  );

  const late = "旧对话的迟到回答";
  await delay(late, async () => button("新建对话").click());
  const current = "新对话的问题";
  await send(current);
  await empty.waitFor();
  assert.equal(await text(late).count(), 0);
  const [newThread] = await read(threads);
  assert.equal(newThread.title, current);
  const newHistory = await read(threads + "/" + newThread.id + "/messages");
  assert.deepEqual(
    newHistory.map((entry) => entry.question),
    [current],
  );
  assert.equal(
    await page.getByText("暂无已索引的资料。", { exact: true }).count(),
    1,
  );
  console.log(
    "Rapid Enter sent one request. Stop and new chat isolated delayed responses.",
  );

  await button("新建集合").click();
  const name = page.getByLabel("集合名称");
  await name.fill("阅读测试");
  await name.press("Enter");
  const picker = page.getByLabel("资料集合", { exact: true });
  await page.waitForFunction(
    () =>
      Number(document.querySelector('select[aria-label="资料集合"]')?.value) >
      1,
  );
  await text(current).waitFor({ state: "hidden" });
  await empty.waitFor({ state: "hidden" });
  await picker.selectOption("1");
  await text(current).waitFor();
  await empty.waitFor();
  const log = page.getByRole("log");
  for (let i = 0; i < 10; i++) {
    const response = await page.request.post(
      api + threads + "/" + newThread.id + "/messages",
      {
        headers: { "X-Atlas-CSRF": "1" },
        data: { question: "Earlier question " + i },
      },
    );
    assert.equal(response.status(), 200);
  }
  await page.reload();
  await text("Earlier question 9").waitFor();
  const frame = () =>
    page.evaluate(
      () =>
        new Promise((resolve) =>
          requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
        ),
    );
  await delay("在翻阅上文时收到回答", async () => {
    await frame();
    assert(await log.evaluate((el) => el.scrollTop > el.clientHeight));
    await log.focus();
    await log.evaluate((el) => (el.scrollTop = 0));
    await frame();
  });
  await frame();
  assert.deepEqual(
    await log.evaluate((el) => [el.scrollTop, document.activeElement === el]),
    [0, true],
  );
  await send("Continue at the bottom");
  await text("Continue at the bottom").waitFor();
  await stop.waitFor({ state: "hidden" });
  await frame();
  assert(await log.evaluate((el) => el.scrollTop > el.clientHeight));
  console.log("Delayed answers preserved reading position and focus.");
  const scope = { document_ids: [], top_k: 2, strategy: "keyword" };
  const selected = threads + "/" + newThread.id;
  const previous = {
    ...first,
    conversation_id: newThread.id,
    status: "interrupted",
    answer: "",
    retrieval: { options: scope },
  };
  await page.route(
    "**/api" + selected + "/messages",
    (route) => route.fulfill({ json: [previous] }),
    { times: 1 },
  );
  await page.reload();
  const resumed = page.waitForResponse(stream);
  await button("重试回答").click();
  const replay = await resumed;
  assert.equal(replay.status(), 200);
  const {
    request_id,
    question: retried,
    ...sent
  } = replay.request().postDataJSON();
  assert.notEqual(request_id, previous.request_id);
  assert.equal(retried, previous.question);
  assert.deepEqual(sent, { ...scope, ui_language: "zh-CN" });
  await empty.waitFor();
  const final = (await read(selected + "/messages")).at(-1);
  assert.deepEqual(final.retrieval.options, scope);
  assert.equal(final.retrieval.used, "keyword");
  console.log("A retry preserved the document filter, strategy and limit.");
  assert.deepEqual(errors, []);
  console.log("Collection switching restored only its own conversation.");
} finally {
  await browser.close();
}
