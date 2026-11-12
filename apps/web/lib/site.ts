/**
 * The site's public origin, as browsers see it (https://devgrill.localhost behind Caddy).
 *
 * Behind a reverse proxy, a request's own URL carries the server's bind address
 * (`0.0.0.0:3000`), not the site's: redirects built from it send the browser nowhere, and an
 * Origin check against it refuses every same-site write. BETTER_AUTH_URL is the configured
 * public origin (dev, e2e and prod-local all set it); the request's origin is the fallback.
 */
export function publicOrigin(request: { nextUrl: { origin: string } }): string {
  const configured = process.env.BETTER_AUTH_URL;
  if (configured) {
    try {
      return new URL(configured).origin;
    } catch {
      // fall through to the request's own
    }
  }
  return request.nextUrl.origin;
}
