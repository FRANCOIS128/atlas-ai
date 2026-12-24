import { NextRequest } from "next/server";

async function proxy(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> },
) {
  const responseHeaders = new Headers({
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
  });
  const { path } = await params;
  const container = process.env.ATLAS_CONTAINER_WEB === "1";
  const port = container ? 8000 : Number(process.env.ATLAS_PORT || 8000);
  if (
    !Number.isInteger(port) ||
    port < 1 ||
    port > 65535 ||
    !path.every((part) => /^[a-z0-9_-]+$/.test(part))
  ) {
    return new Response(null, { status: 400, headers: responseHeaders });
  }
  const origin = request.headers.get("origin");
  const host = request.headers.get("host");
  const csrf = request.headers.get("x-atlas-csrf");
  const site = request.headers.get("sec-fetch-site");
  if (
    !host ||
    !/^(127\.0\.0\.1|localhost)(:\d+)?$/.test(host) ||
    (origin !== null && origin !== "http://" + host) ||
    (request.method !== "GET" &&
      (csrf !== "1" ||
        (site !== null && site !== "same-origin" && site !== "none")))
  ) {
    return new Response(null, { status: 403, headers: responseHeaders });
  }
  const upstreamHost = container ? "api" : "127.0.0.1";
  const target = new URL(`http://${upstreamHost}:${port}/${path.join("/")}`);
  target.search = request.nextUrl.search;
  const headers = new Headers();
  if (csrf === "1") headers.set("x-atlas-csrf", csrf);
  for (const name of ["x-atlas-workspace", "x-atlas-account"]) {
    const id = request.headers.get(name);
    if (id !== null) {
      if (!/^[1-9][0-9]{0,9}$/.test(id) || Number(id) > 2147483647)
        return new Response(null, { status: 422, headers: responseHeaders });
      headers.set(name, id);
    }
  }
  const session = request.cookies.get("atlas_session")?.value;
  if (session && /^[A-Za-z0-9_-]{43}$/.test(session))
    headers.set("cookie", "atlas_session=" + session);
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
    for (const cookie of upstream.headers.getSetCookie()) {
      if (cookie.startsWith("atlas_session="))
        responseHeaders.append("set-cookie", cookie);
    }
    for (const name of [
      "content-type",
      "content-disposition",
      "retry-after",
      "x-atlas-retrieval",
      "x-atlas-degraded",
      "x-atlas-region",
    ]) {
      const value = upstream.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    return new Response(upstream.body, {
      status: upstream.status,
      headers: responseHeaders,
    });
  } catch {
    return Response.json(
      { status: "offline" },
      { status: 503, headers: responseHeaders },
    );
  }
}
export { proxy as GET, proxy as POST, proxy as DELETE };
