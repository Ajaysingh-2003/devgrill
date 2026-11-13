"use client";

import { Check, Share2 } from "lucide-react";
import { useState } from "react";

/**
 * Share a finished run: the link opens a card with the score, the length and the track; never
 * who played or which cards came up. Uses the system share sheet where there is one.
 */
export function ShareRun({ runId, points }: { runId: string; points: number }) {
  const [copied, setCopied] = useState(false);

  async function share() {
    const url = `${window.location.origin}/share/quickfire/${runId}`;
    if (navigator.share) {
      try {
        await navigator.share({ title: `${points} points in Quick Fire on DevGrill`, url });
        return;
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
      }
    }
    await navigator.clipboard.writeText(url);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2500);
  }

  return (
    <>
      <button
        type="button"
        onClick={() => void share()}
        className="inline-flex h-12 items-center gap-2 rounded-sm border-2 border-fg px-4 text-body font-semibold text-fg hover:bg-raised"
      >
        {copied ? (
          <Check className="size-4 text-success-text" aria-hidden="true" />
        ) : (
          <Share2 className="size-4" aria-hidden="true" />
        )}
        Share
      </button>
      <span aria-live="polite" className="basis-full text-label text-fg-muted">
        {copied ? "Link copied. It shows your score, never the cards." : ""}
      </span>
    </>
  );
}
