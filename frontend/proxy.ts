import { NextRequest, NextResponse } from "next/server";
import { isOurs, underOurName } from "@/lib/name";

/**
 * Tells the browser which scripts may run: only ours. Each page view gets a new random code (nonce), and the browser
 * runs an inline script only if it carries that code. A script that someone smuggles into the page doesn't have it.
 */
export function proxy(req: NextRequest) {
  const host = req.headers.get("host");
  if (!isOurs(host)) return NextResponse.redirect(underOurName(req.nextUrl, host));

  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const isDev = process.env.NODE_ENV !== "production";
  const csp = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDev ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' ${isDev ? "'unsafe-inline'" : `'nonce-${nonce}'`}`,
    "img-src 'self' data:",
    `connect-src 'self'${isDev ? " ws:" : ""}`,
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
  ].join("; ");

  const headers = new Headers(req.headers);
  headers.set("Content-Security-Policy", csp); // Next.js reads the nonce from here and puts it on its own scripts
  const res = NextResponse.next({ request: { headers } });
  res.headers.set("Content-Security-Policy", csp);
  return res;
}

export const config = { matcher: "/((?!api/|_next/static/).*)" };
