import type { NextRequest } from "next/server";
import { shareQuickfire } from "@devgrill/api-client";
import { api } from "@/lib/api";
import { quickfireCardImage, type CardTheme } from "@/lib/share-card";

/** A Quick Fire result as an image: `?theme=dark`, and `?download=1` to save it. */
export async function GET(request: NextRequest, ctx: RouteContext<"/share/quickfire/[runId]/card">) {
  const { runId } = await ctx.params;
  const theme: CardTheme = request.nextUrl.searchParams.get("theme") === "dark" ? "dark" : "light";
  const { data } = await shareQuickfire({ client: await api(), path: { run_id: runId } });
  if (!data) return new Response("No such result.", { status: 404 });
  const headers: Record<string, string> = { "Cache-Control": "public, max-age=3600" };
  if (request.nextUrl.searchParams.get("download") === "1") {
    headers["Content-Disposition"] = `attachment; filename="devgrill-quickfire-${theme}.png"`;
  }
  return quickfireCardImage(data, theme, { headers });
}
