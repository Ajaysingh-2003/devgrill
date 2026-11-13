"use client";

import { startRun, type QuickfireRunIn } from "@devgrill/api-client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { cn } from "@devgrill/ui/lib/utils";
import { ProblemError, browserApi, call } from "@/lib/browser-api";
import { LENGTHS, type Length } from "@/lib/quickfire";

type Track = { slug: string; title: string };

const CHOICE =
  "flex cursor-pointer items-center rounded-sm border-2 border-border-strong text-fg has-[:checked]:border-fg has-[:checked]:bg-fg has-[:checked]:text-fg-inverse has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-focus-ring has-[:focus-visible]:ring-offset-2 has-[:focus-visible]:ring-offset-canvas";

/**
 * Pick a length and a track, then start: the server starts the clock and deals the first card.
 * Not signed in: a guest session starts first (no account needed to play).
 */
export function StartRun({ tracks, initialTrack }: { tracks: Track[]; initialTrack?: string }) {
  const router = useRouter();
  const [length, setLength] = useState<Length>("3m");
  const [track, setTrack] = useState(initialTrack ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function start() {
    setBusy(true);
    setError("");
    const body: QuickfireRunIn = { length, track: track || null };
    const begin = () => call(startRun({ client: browserApi(), body }));
    try {
      let run;
      try {
        run = await begin();
      } catch (err) {
        if (!(err instanceof ProblemError) || err.status !== 401) throw err;
        const guest = await fetch("/api/guest", { method: "POST" });
        if (guest.status === 429) {
          throw new ProblemError(
            429,
            "guest_limit",
            null,
            "Too many new guest sessions from this network for now. Sign in to play, or try again in an hour.",
          );
        }
        if (!guest.ok) throw err;
        run = await begin();
      }
      router.push(`/quickfire/${run.id}`);
    } catch (err) {
      setBusy(false);
      setError(err instanceof ProblemError ? err.message : "Couldn't start a run. Try again.");
    }
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void start();
      }}
      className="flex flex-col gap-5"
    >
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-body font-semibold text-fg">How long</legend>
        <div className="grid grid-cols-2 gap-2">
          {LENGTHS.map((l) => (
            <label
              key={l.id}
              className={cn(CHOICE, "h-14 justify-center font-display text-heading-md font-bold")}
            >
              <input
                type="radio"
                name="length"
                value={l.id}
                checked={length === l.id}
                onChange={() => setLength(l.id)}
                className="sr-only"
              />
              {l.name}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-body font-semibold text-fg">Which cards</legend>
        <div className="flex flex-wrap gap-2">
          {[{ slug: "", title: "Every track" }, ...tracks].map((t) => (
            <label key={t.slug || "all"} className={cn(CHOICE, "h-10 px-3 text-label font-medium")}>
              <input
                type="radio"
                name="track"
                value={t.slug}
                checked={track === t.slug}
                onChange={() => setTrack(t.slug)}
                className="sr-only"
              />
              {t.title}
            </label>
          ))}
        </div>
      </fieldset>
      <button
        type="submit"
        disabled={busy}
        className="inline-flex h-14 items-center justify-center rounded-sm bg-volt font-display text-heading-md font-extrabold text-on-volt hover:brightness-95 disabled:opacity-70"
      >
        {busy ? "Dealing the first card…" : "Start the clock"}
      </button>
      <p aria-live="polite" className="text-body text-danger-text">
        {error}
      </p>
    </form>
  );
}
