import { shareQuickfire } from "@devgrill/api-client";
import { api, unwrap } from "@/lib/api";
import { CARD_SIZE, quickfireCardImage } from "@/lib/share-card";

export const alt = "A DevGrill Quick Fire score";
export const size = CARD_SIZE;
export const contentType = "image/png";

/** The link preview. Unfurlers don't know the viewer's theme, so it's the light card. */
export default async function ShareImage({ params }: { params: Promise<{ runId: string }> }) {
  const run = await unwrap(shareQuickfire({ client: await api(), path: { run_id: (await params).runId } }));
  return quickfireCardImage(run, "light");
}
