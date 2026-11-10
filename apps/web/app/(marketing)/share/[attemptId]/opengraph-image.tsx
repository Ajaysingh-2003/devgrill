import { shareCard } from "@devgrill/api-client";
import { api, unwrap } from "@/lib/api";
import { CARD_SIZE, shareCardImage } from "@/lib/share-card";

export const alt = "A spoiler-free DevGrill result";
export const size = CARD_SIZE;
export const contentType = "image/png";

/** The link preview. Unfurlers don't know the viewer's theme, so it's the light card. */
export default async function ShareImage({ params }: { params: Promise<{ attemptId: string }> }) {
  const card = await unwrap(
    shareCard({ client: await api(), path: { attempt_id: (await params).attemptId } }),
  );
  return shareCardImage(card, "light");
}
