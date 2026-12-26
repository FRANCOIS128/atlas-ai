import { test } from "node:test";
import assert from "node:assert/strict";
import { reserve, release } from "../lib/limit.mjs";
import { serve } from "../api/ask.js";
function memory() {
  let data,
    version = 0;
  return {
    async read() {
      return { data: structuredClone(data), etag: version };
    },
    async write(next, etag) {
      if (etag !== version) return false;
      version++;
      data = structuredClone(next);
      return true;
    },
  };
}
const ip = "192.0.2.42";
test("two simultaneous leases, optimistic races and expiry", async () => {
  const db = memory();
  const a = await Promise.all([1, 2, 3].map(() => reserve(db, ip, 100)));
  assert.equal(a.filter((i) => i.id).length, 2);
  assert.equal(a.filter((i) => i.error === "busy").length, 1);
  assert.ok((await reserve(db, ip, 100001)).id);
  assert.doesNotMatch(JSON.stringify(await db.read()), /192\.0\.2/);
});
test("four per minute and 24 per UTC day, even after release", async () => {
  const db = memory();
  for (let i = 0; i < 24; i++) {
    const now = Math.floor(i / 4) * 61000;
    const { id } = await reserve(db, ip, now);
    assert.ok(id);
    await release(db, id);
    if (i === 3) assert.equal((await reserve(db, ip, now)).error, "rate");
  }
  assert.equal((await reserve(db, ip, 500000)).error, "daily");
  assert.ok((await reserve(db, ip, 86400001)).id);
});
const origin = "https://reader.example";
function request(body, headers = {}, method = "POST") {
  return new Request(origin + "/api/ask", {
    method,
    headers: {
      "content-type": "application/json",
      origin,
      "x-vercel-forwarded-for": ip,
      ...headers,
    },
    body: JSON.stringify(body),
  });
}
test("validate origin, MIME, input and verb before touching storage", async () => {
  const data = { question: "test" };
  for (const [req, status] of [
    [request(data, { origin: "https://invalid.example" }), 403],
    [request(data, { "content-type": "text/plain" }), 415],
    [request(data, {}, "DELETE"), 405],
    [request({ ...data, role: "owner" }), 400],
    [request({ question: "a".repeat(321) }), 400],
    [request({ question: " ".repeat(2200) }), 413],
  ]) {
    assert.equal((await serve(req, {})).status, status);
  }
});
test("outage fails closed, progress and final refusal share one uncacheable stream", async () => {
  const data = { question: "What is the refund policy?" };
  assert.equal(
    (
      await serve(request(data), {
        read() {
          throw Error("sensitive");
        },
      })
    ).status,
    503,
  );
  const response = await serve(request(data), memory());
  assert.match(response.headers.get("cache-control"), /no-store/);
  const rows = (await response.text())
    .trim()
    .split("\n")
    .map((i) => JSON.parse(i));
  assert.deepEqual(
    rows.map((i) => i.type),
    ["retrieval", "complete"],
  );
  assert.equal(rows[1].result.status, "insufficient");
});

test("rolling rate window survives the UTC counter reset", async () => {
  const db = memory();
  for (let i = 0; i < 4; i++)
    await release(db, (await reserve(db, ip, 86399990)).id);
  assert.equal((await reserve(db, ip, 86400005)).error, "rate");
  assert.ok((await reserve(db, ip, 86460010)).id);
});
