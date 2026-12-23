import { NextRequest } from "next/server";

async function proxy(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> },
) {
  const { path } = await params;
  const port = Number(process.env.ATLAS_PORT || 8000);
  if (
    !Number.isInteger(port) ||
    port < 1 ||
    port > 65535 ||
    !path.every((part) => /^[a-z0-9_-]+$/.test(part))
  ) {
    return new Response(null, { status: 400 });
  }
  const origin = request.headers.get("origin");
  const host = request.headers.get("host");
  if (
    !host ||
    !/^(127\.0\.0\.1|localhost)(:\d+)?$/.test(host) ||
    (origin && origin !== "http://" + host)
  ) {
    return new Response(null, { status: 403 });
  }
  const target = new URL("http://127.0.0.1:" + port + "/" + path.join("/"));
  target.search = request.nextUrl.search;
  const headers = new Headers();
  const type = request.headers.get("content-type");
  if (type) headers.set("content-type", type);
  try {
    const upstream = await fetch(target, {
      method: request.method,
      headers,
      body: request.body,
      duplex: "half",
      cache: "no-store",
      signal: request.signal,
      redirect: "error",
    } as RequestInit);
    const responseHeaders = new Headers({
      "cache-control": "no-store",
      "x-content-type-options": "nosniff",
    });
    for (const name of [
      "content-type",
      "content-disposition",
      "x-atlas-retrieval",
      "x-atlas-degraded",
    ]) {
      const value = upstream.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    return new Response(upstream.body, {
      status: upstream.status,
      headers: responseHeaders,
    });
  } catch {
    return Response.json({ status: "offline" }, { status: 503 });
  }
}
export { proxy as GET, proxy as POST, proxy as DELETE };
