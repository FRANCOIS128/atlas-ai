import assert from "node:assert/strict";
import test, { type TestContext } from "node:test";
import { streamTurn, type StreamEvent } from "../lib/stream";

const path = "/collections/1/conversations/7/stream";
const body = {
  question: "  录音可保存几秒？ ",
  request_id: "2e038e57-faae-4491-bfb0-0a43ce31f3d7",
};
const message = {
  id: 42,
  conversation_id: 7,
  ...body,
  question: body.question.trim(),
  answer: "可保存 26 秒。 [1]",
  status: "answered",
  citations: [
    {
      source_id: 1,
      document_id: 2,
      version_id: 3,
      chunk_id: 4,
      filename: "Maple.md",
      section: "Replay",
      excerpt: "Replay saves 26 seconds.",
      line_start: 3,
      line_end: 3,
      block: null,
      page: null,
    },
  ],
};
const headers = { "Content-Type": "text/event-stream; charset=utf-8" };

function event(type: string, seq: number, entry?: unknown, id = 42) {
  const payload = JSON.stringify({ type, seq, message_id: id, message: entry });
  return (
    "id: " + id + ":" + seq + "\nevent: " + type + "\ndata: " + payload + "\n\n"
  );
}
const start = event("retrieval", 1);

function receive(
  t: TestContext,
  reply: Response,
  signal = new AbortController().signal,
  events: StreamEvent[] = [],
) {
  t.mock.method(globalThis, "fetch", async (url: string, init: RequestInit) => {
    assert.equal(url, "/api" + path);
    assert.equal(init.method, "POST");
    assert.equal(new Headers(init.headers).get("x-atlas-csrf"), "1");
    assert.equal(init.signal, signal);
    assert.deepEqual(JSON.parse(String(init.body)), body);
    return reply;
  });
  return streamTurn(path, body, signal, (e) => events.push(e));
}

test("UTF-8, CRLF, comments and multiline data can split at every byte", async (t) => {
  const text = (
    ": keepalive\n\n" +
    start +
    event("generation", 2) +
    event("complete", 3, message)
  )
    .replaceAll(',"seq"', ',\ndata: "seq"')
    .replaceAll("\n", "\r\n");
  const stream = new ReadableStream({
    start(controller) {
      for (const byte of new TextEncoder().encode(text))
        controller.enqueue(Uint8Array.of(byte));
      controller.close();
    },
  });
  const events: StreamEvent[] = [];
  assert.deepEqual(
    await receive(t, new Response(stream, { headers }), undefined, events),
    message,
  );
  assert.deepEqual(
    events.map((e) => e.type),
    ["retrieval", "generation"],
  );
});

for (const [type, status] of [
  ["complete", "answered"],
  ["error", "model_timeout"],
  ["cancelled", "cancelled"],
]) {
  test("one terminal event can replay " + status, async (t) => {
    const entry =
      status === "answered"
        ? message
        : { ...message, status, citations: [], answer: "" };
    const events: StreamEvent[] = [];
    assert.deepEqual(
      await receive(
        t,
        new Response(event(type, 1, entry), { headers }),
        undefined,
        events,
      ),
      entry,
    );
    assert.deepEqual(events, []);
  });
}
for (const [reason, text] of [
  ["repeated sequence", start + start],
  ["missing sequence", start + event("generation", 3)],
  ["changed message", start + event("generation", 2, undefined, 43)],
  ["invalid first stage", event("generation", 1)],
  ["mismatched event id", start.replace("42:1", "1:1")],
  ["wrong event label", start.replace("event: retrieval", "event: generation")],
  ["invalid JSON", "event: retrieval\nid: 42:1\ndata: bad\n\n"],
  ["unverified draft", event("retrieval", 1, message)],
  ["missing final message", event("complete", 1)],
  [
    "another request",
    event("complete", 1, { ...message, request_id: "elsewhere" }),
  ],
  [
    "another conversation",
    event("complete", 1, { ...message, conversation_id: 8 }),
  ],
  [
    "nonterminal status",
    event("complete", 1, { ...message, status: "processing" }),
  ],
  ["malformed citation", event("complete", 1, { ...message, citations: [{}] })],
]) {
  test("reject " + reason, async (t) => {
    await assert.rejects(
      receive(t, new Response(text, { headers })),
      /invalid_stream/,
    );
  });
}

test("a cut frame cannot become a completed answer", async (t) => {
  const text = start + event("complete", 2, message).slice(0, -1);
  await assert.rejects(
    receive(t, new Response(text, { headers })),
    /stream_interrupted/,
  );
});

test("HTTP status errors preserve the API reason", async (t) => {
  await assert.rejects(
    receive(t, Response.json({ status: "offline" }, { status: 503 })),
    { code: 503, reason: "offline" },
  );
});

test("a JSON response is not an event stream", async (t) => {
  await assert.rejects(receive(t, Response.json(message)), /invalid_stream/);
});

for (const name of ["TimeoutError", "AbortError"]) {
  test(name + " cancels a pending read", async (t) => {
    const controller = new AbortController();
    let closed = false;
    const stalled = new ReadableStream({
      cancel() {
        closed = true;
      },
    });
    const result = receive(
      t,
      new Response(stalled, { headers }),
      controller.signal,
    );
    setImmediate(() => controller.abort(new DOMException("cancelled", name)));
    await assert.rejects(result, { name });
    assert(closed);
  });
}

test("allow the transport to close after the terminal event", async (t) => {
  let cancelled = false;
  const stream = new ReadableStream({
    start(controller) {
      controller.enqueue(
        new TextEncoder().encode(event("complete", 1, message)),
      );
      setTimeout(() => {
        if (!cancelled) controller.close();
      }, 10);
    },
    cancel() {
      cancelled = true;
    },
  });
  assert.deepEqual(
    await receive(t, new Response(stream, { headers })),
    message,
  );
  assert.equal(cancelled, false);
});

test("reject a second terminal event", async (t) => {
  const end = event("complete", 1, message);
  await assert.rejects(
    receive(t, new Response(end + end, { headers })),
    /invalid_stream/,
  );
});

test("revocation discards the open stream without exposing an entry", async (t) => {
  const reply = new Response(start + event("revoked", 2), { headers });
  await assert.rejects(receive(t, reply), { code: 403, reason: "revoked" });
});
