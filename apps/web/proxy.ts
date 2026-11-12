import { getSessionCookie } from "better-auth/cookies";
import { NextResponse, type NextRequest } from "next/server";
import { contentSecurityPolicy, SECURITY_HEADERS } from "./lib/csp";
import { publicOrigin } from "./lib/site";

/** Pages that only make sense signed in (an optimistic check; the page and API check again). */
const SIGNED_IN = ["/settings", "/admin"];

/**
 * Every page request:
 * - gets a fresh nonce and a strict Content-Security-Policy (Phase 8): only scripts carrying
 *   the nonce run, so injected markup can't run script. Next.js reads the nonce from the
 *   request's CSP header and puts it on its own scripts.
 * - is sent to sign-in first if it needs an account and has no session cookie. This only
 *   checks the cookie exists; the page (and the API) still validate the session for real.
 */
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (SIGNED_IN.some((p) => pathname === p || pathname.startsWith(`${p}/`))) {
    if (!getSessionCookie(request, { cookiePrefix: "devgrill" })) {
      const url = new URL("/sign-in", publicOrigin(request));
      url.searchParams.set("next", pathname + search);
      return NextResponse.redirect(url);
    }
  }
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const policy = contentSecurityPolicy(nonce);
  const headers = new Headers(request.headers);
  headers.set("x-nonce", nonce);
  headers.set("Content-Security-Policy", policy);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", policy);
  for (const [name, value] of SECURITY_HEADERS) response.headers.set(name, value);
  return response;
}

export const config = {
  matcher: [
    {
      // Pages only: not the API door, auth, static files, images or icons.
      source: "/((?!api/|_next/static|_next/image|favicon.ico|icon.svg|opengraph-image).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
