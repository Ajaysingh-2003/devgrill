import type { NextRequest } from "next/server";
import { shareCard } from "@devgrill/api-client";
import { api } from "@/lib/api";
import { shareCardImage, type CardTheme } from "@/lib/share-card";

/**
 * The result card as an image, in either theme: `?theme=dark`, and `?download=1` to save it.
 * The share page shows the one matching the viewer's theme; the link preview stays light.
 */
export async function GET(request: NextRequest, ctx: RouteContext<"/share/[attemptId]/card">) {
  const { attemptId } = await ctx.params;
  const theme: CardTheme = request.nextUrl.searchParams.get("theme") === "dark" ? "dark" : "light";
  const { data } = await shareCard({ client: await api(), path: { attempt_id: attemptId } });
  if (!data) return new Response("No such result.", { status: 404 });
  const headers: Record<string, string> = { "Cache-Control": "public, max-age=3600" };
  if (request.nextUrl.searchParams.get("download") === "1") {
    headers["Content-Disposition"] = `attachment; filename="devgrill-result-${theme}.png"`;
  }
  return shareCardImage(data, theme, { headers });
}
