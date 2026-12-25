import type { NextRequest } from "next/server";

/**
 * Same-origin proxy to FastAPI. The browser only ever talks to the Next origin, so the
 * refresh cookie stays first-party and the backend never needs a public port.
 * BACKEND_URL is read at request time so the same build works in any environment.
 */

export const dynamic = "force-dynamic";

const FORWARD_REQ_HEADERS = ["authorization", "content-type", "cookie", "user-agent", "x-requested-with"];
const OUR_NAME = "localhost"; // put your own domain here when you put the app online
const MAX_BODY = 10_000; // bytes. The biggest thing the app sends is a short form
const DROP_RES_HEADERS = new Set(["content-encoding", "content-length", "transfer-encoding", "connection", "set-cookie"]);

async function proxy(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const backend = process.env.BACKEND_URL ?? "http://localhost:8000";
  const { path } = await ctx.params;

  // Any website can point its own name at this machine (DNS rebinding). Its pages could then use the app like our own.
  // Not even 127.0.0.1: Juice Shop is opened under that name, and would be handed our login cookie.
  if (req.headers.get("host")?.split(":")[0] !== OUR_NAME) {
    return Response.json({ detail: `This app only works under the name ${OUR_NAME}` }, { status: 400 });
  }

  // Only forward clean path segments; blocks ../ tricks into other backend routes.
  if (path.some((seg) => seg === ".." || seg === "." || seg.includes("/") || seg.includes("\\"))) {
    return Response.json({ detail: "Bad path" }, { status: 400 });
  }

  // Checked before reading it, or big uploads would fill up the memory. A "chunked" one doesn't say how big it is.
  const size = req.headers.has("transfer-encoding") ? Infinity : Number(req.headers.get("content-length") ?? 0);
  if (size > MAX_BODY) return Response.json({ detail: "Too much data" }, { status: 413 });

  const target = new URL(`/api/${path.map(encodeURIComponent).join("/")}`, backend);
  target.search = req.nextUrl.search;

  const headers = new Headers();
  for (const h of FORWARD_REQ_HEADERS) {
    const v = req.headers.get(h);
    if (v) headers.set(h, v);
  }

  const hasBody = !["GET", "HEAD"].includes(req.method);
  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: req.method,
      headers,
      body: hasBody ? await req.arrayBuffer() : undefined,
      redirect: "manual",
      cache: "no-store",
    });
  } catch {
    return Response.json({ detail: "Backend unavailable" }, { status: 502 });
  }

  const out = new Headers();
  upstream.headers.forEach((v, k) => {
    if (!DROP_RES_HEADERS.has(k)) out.set(k, v);
  });
  for (const c of upstream.headers.getSetCookie()) out.append("set-cookie", c);

  return new Response(upstream.status === 204 ? null : upstream.body, { status: upstream.status, headers: out });
}

export { proxy as GET, proxy as POST, proxy as PATCH, proxy as DELETE };
