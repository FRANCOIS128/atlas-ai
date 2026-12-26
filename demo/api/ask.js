import { isIP } from "node:net";
import { ledger, reserve, release } from "../lib/limit.mjs";
import { answer } from "../lib/answer.mjs";

const common = {
  "cache-control": "no-store, no-transform",
  "x-content-type-options": "nosniff",
};
function deny(status, error = "invalid", wait) {
  return Response.json(
    { error },
    {
      status,
      headers: { ...common, ...(wait ? { "retry-after": String(wait) } : {}) },
    },
  );
}

export async function serve(req, db) {
  if (req.method !== "POST") return deny(405);
  const url = new URL(req.url);
  const h = req.headers;
  if (
    url.protocol !== "https:" ||
    url.search ||
    h.get("origin") !== url.origin ||
    !["same-origin", null].includes(h.get("sec-fetch-site"))
  )
    return deny(403);
  if (h.get("content-type")?.split(";")[0] !== "application/json")
    return deny(415);
  if (Number(h.get("content-length")) > 2048) return deny(413);
  const ip = h.get("x-vercel-forwarded-for")?.split(",")[0].trim();
  if (!ip || !isIP(ip)) return deny(403);
  let question;
  try {
    let body = "";
    for await (const bytes of req.body) {
      body += Buffer.from(bytes).toString("latin1");
      if (body.length > 2048) return deny(413);
    }
    const parsed = JSON.parse(
      new TextDecoder("utf-8", { fatal: true }).decode(
        Buffer.from(body, "latin1"),
      ),
    );
    if (
      Object.keys(parsed).length !== 1 ||
      typeof parsed.question !== "string" ||
      parsed.question.length > 320
    )
      return deny(400);
    question = parsed.question.trim();
    if (!question || /[\u0000-\u0008\u000b-\u001f]/.test(question))
      return deny(400);
  } catch {
    return deny(400);
  }
  let slot;
  try {
    slot = await reserve(db, ip);
  } catch {
    console.warn("budget_unavailable");
    return deny(503, "busy", 15);
  }
  if (slot.error) return deny(429, slot.error, slot.wait);
  const controller = new AbortController();
  const signal = AbortSignal.any([
    req.signal,
    controller.signal,
    AbortSignal.timeout(65000),
  ]);
  const stream = new ReadableStream({
    async start(output) {
      const write = (event) =>
        output.enqueue(new TextEncoder().encode(JSON.stringify(event) + "\n"));
      try {
        const result = await answer(question, {
          signal,
          progress: (type) => write({ type }),
        });
        signal.throwIfAborted();
        write({ type: "complete", result });
      } catch {
        console.warn(signal.aborted ? "answer_aborted" : "generation_failed");
        if (!controller.signal.aborted) write({ type: "error" });
      } finally {
        try {
          await release(db, slot.id);
        } catch {
          console.warn("lease_expiring");
        }
        if (!controller.signal.aborted) output.close();
      }
    },
    cancel() {
      controller.abort();
    },
  });
  return new Response(stream, {
    headers: {
      ...common,
      "content-type": "application/x-ndjson; charset=utf-8",
    },
  });
}

export default {
  fetch(req) {
    return serve(req, ledger);
  },
};
