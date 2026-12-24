import assert from "node:assert/strict";
import test from "node:test";
import { NextRequest } from "next/server";
import { POST } from "../app/api/[...path]/route";
import { json, post, selectScope } from "../lib/api";

const host = "127.0.0.1:3000";
const sameOrigin = { host, origin: "http://" + host, "X-Atlas-CSRF": "1" };

function send(headers: Record<string, string>) {
  const path = ["auth", "login"];
  return POST(
    new NextRequest("http://" + host + "/api/auth/login", {
      method: "POST",
      headers,
    }),
    { params: Promise.resolve({ path }) },
  );
}

test("only container mode routes to api:8000 and accepts mapped loopback ports", async (t) => {
  const previous = process.env;
  process.env = { ...previous, ATLAS_PORT: "8123", ATLAS_CONTAINER_WEB: "0" };
  t.after(() => {
    process.env = previous;
  });
  const upstream = t.mock.method(
    globalThis,
    "fetch",
    async () => new Response(),
  );
  await send(sameOrigin);
  assert.equal(
    String(upstream.mock.calls[0].arguments[0]),
    "http://127.0.0.1:8123/auth/login",
  );
  process.env.ATLAS_CONTAINER_WEB = "1";
  const mapped = {
    ...sameOrigin,
    host: "127.0.0.1:3102",
    origin: "http://127.0.0.1:3102",
  };
  await send(mapped);
  assert.equal(
    String(upstream.mock.calls[1].arguments[0]),
    "http://api:8000/auth/login",
  );
  for (const headers of [
    { ...mapped, host: "api:8000", origin: "http://api:8000" },
    { ...mapped, origin: sameOrigin.origin },
    { ...mapped, "X-Atlas-CSRF": "0" },
  ]) {
    assert.equal((await send(headers)).status, 403);
  }
  assert.equal(upstream.mock.callCount(), 2);
});

test("rejects unsafe proxy requests before contacting the API", async (t) => {
  const upstream = t.mock.method(
    globalThis,
    "fetch",
    async () => new Response(),
  );
  for (const headers of [
    { host },
    { ...sameOrigin, origin: "http://localhost:3000" },
    { ...sameOrigin, "sec-fetch-site": "same-site" },
    { ...sameOrigin, "X-Atlas-CSRF": "0" },
  ]) {
    const response = await send(headers);
    assert.equal(response.status, 403);
    assert.equal(response.headers.get("cache-control"), "no-store");
  }
  assert.equal(upstream.mock.callCount(), 0);
});

test("only forwards the session cookie and explicit CSRF header", async (t) => {
  const sample = "A".repeat(43);
  const upstream = t.mock.method(globalThis, "fetch", async () => {
    const headers = new Headers();
    headers.append("Set-Cookie", "other=test");
    headers.append(
      "Set-Cookie",
      "atlas_session=; Path=/; Max-Age=0; HttpOnly; SameSite=strict",
    );
    return new Response(null, { status: 204, headers });
  });
  const response = await send({
    ...sameOrigin,
    cookie: "other=test; atlas_session=" + sample,
    authorization: "private",
    "X-Atlas-Workspace": "7",
    "X-Atlas-Account": "8",
  });
  assert.equal(response.status, 204);
  const sent = new Headers(upstream.mock.calls[0].arguments[1]?.headers);
  assert.equal(sent.get("x-atlas-workspace"), "7");
  assert.equal(sent.get("x-atlas-account"), "8");
  assert.equal(sent.get("cookie"), "atlas_session=" + sample);
  assert.equal(sent.get("x-atlas-csrf"), "1");
  assert.equal(sent.has("authorization"), false);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.deepEqual(response.headers.getSetCookie(), [
    "atlas_session=; Path=/; Max-Age=0; HttpOnly; SameSite=strict",
  ]);
});

test("JSON writes send the guard and tolerate empty logout replies", async (t) => {
  t.mock.method(
    globalThis,
    "fetch",
    async (_url: string, init: RequestInit) => {
      const sent = new Headers(init.headers);
      assert.equal(sent.get("x-atlas-csrf"), "1");
      return new Response(null, { status: 204 });
    },
  );
  await post("/auth/logout", {});
  await json("/documents/2", { method: "DELETE" });
});

test("a workspace switch cancels requests and replaces both scope headers", async (t) => {
  const calls = t.mock.method(
    globalThis,
    "fetch",
    async (_url: string, init: RequestInit) =>
      new Response(null, { status: 204 }),
  );
  selectScope(3, 5);
  await json("/documents");
  const first = calls.mock.calls[0].arguments[1]!;
  assert.equal(new Headers(first.headers).get("X-Atlas-Workspace"), "5");
  assert.equal(new Headers(first.headers).get("X-Atlas-Account"), "3");
  assert.equal(first.signal!.aborted, false);
  selectScope(4, 7);
  assert.equal(first.signal!.aborted, true);
  await post("/collections", { name: "Atlas" });
  const next = new Headers(calls.mock.calls[1].arguments[1]!.headers);
  assert.equal(next.get("X-Atlas-Workspace"), "7");
  assert.equal(next.get("X-Atlas-Account"), "4");
  selectScope();
});
