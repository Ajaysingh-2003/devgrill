/**
 * The Content-Security-Policy and other security headers for every page (Phase 8, ASVS 14.4).
 *
 * Scripts: only those carrying this request's nonce, and what they load ('strict-dynamic').
 * No 'unsafe-inline' and, outside development, no 'unsafe-eval'. Styles keep
 * 'unsafe-inline': React and Motion set style attributes, and a style can't run script.
 */

import { createHash } from "node:crypto";
import { themeInitScript } from "@devgrill/ui/theme";

const isDev = process.env.NODE_ENV === "development";

/**
 * The theme script runs before paint, in the static shell of every page: a nonce would make
 * every page dynamic, so it is allowed by its hash instead (CSP3 keeps hashes under
 * 'strict-dynamic').
 */
const THEME_SCRIPT_HASH = `'sha256-${createHash("sha256").update(themeInitScript).digest("base64")}'`;

function origin(url: string | undefined): string | null {
  if (!url) return null;
  try {
    return new URL(url).origin;
  } catch {
    return null;
  }
}

/** The gateway's WebSocket origin (the workspace terminal and telemetry). */
function gatewayOrigin(): string | null {
  return origin(
    process.env.NEXT_PUBLIC_GATEWAY_URL ?? process.env.GATEWAY_PUBLIC_URL ?? "ws://localhost:8100",
  );
}

function secureSite(): boolean {
  return (process.env.NEXT_PUBLIC_SITE_URL ?? process.env.BETTER_AUTH_URL ?? "").startsWith("https:");
}

export function contentSecurityPolicy(nonce: string): string {
  const connect = ["'self'", gatewayOrigin()].filter(Boolean).join(" ");
  const directives = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' ${THEME_SCRIPT_HASH} 'strict-dynamic'${isDev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    // GitHub avatars; share cards and charts are same-origin or blob/data.
    "img-src 'self' blob: data: https://avatars.githubusercontent.com",
    "font-src 'self'",
    `connect-src ${connect}`,
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    ...(secureSite() ? ["upgrade-insecure-requests"] : []),
  ];
  return directives.join("; ");
}

export const SECURITY_HEADERS: [string, string][] = [
  ["X-Content-Type-Options", "nosniff"],
  ["Referrer-Policy", "strict-origin-when-cross-origin"],
  ["X-Frame-Options", "DENY"],
  ["Cross-Origin-Opener-Policy", "same-origin"],
  ["Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()"],
  ...(secureSite()
    ? ([["Strict-Transport-Security", "max-age=31536000; includeSubDomains"]] as [string, string][])
    : []),
];
