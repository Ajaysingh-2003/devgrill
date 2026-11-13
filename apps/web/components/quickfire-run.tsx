"use client";

import {
  answerInRun,
  getRun,
  type QuickfireAnswerOut,
  type QuickfireRunOut,
  type QuickfireServedOut,
} from "@devgrill/api-client";
import { useEffect, useRef, useState } from "react";
import { QuickFireCard } from "@/components/quickfire-card";
import { QuickFireResults } from "@/components/quickfire/results";
import { Scoreboard } from "@/components/quickfire/scoreboard";
import { ProblemError, browserApi, call } from "@/lib/browser-api";

/** How long after the clock hits zero to ask for the results (the server's grace is 3 s). */
const SETTLE_MS = 3500;

/**
 * A Quick Fire run (ADR 026). The server owns the clock, the deck and the score; this shows the
 * card in play, sends each answer, and reveals why before moving on. The countdown runs from
 * the server's deadline, corrected for the difference between the two clocks.
 */
export function QuickFireRun({ initial, signedIn }: { initial: QuickfireRunOut; signedIn: boolean }) {
  const [run, setRun] = useState(initial);
  // The card on screen: kept after answering (to show why) until "Next card".
  const [shown, setShown] = useState<QuickfireServedOut | null>(initial.current);
  const [after, setAfter] = useState<QuickfireRunOut | null>(null);
  const [result, setResult] = useState<QuickfireAnswerOut | null>(null);
  const [earned, setEarned] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const offset = useRef(Date.parse(initial.server_now) - Date.now());
  const [now, setNow] = useState(() => Date.now() + offset.current);

  const left = (Date.parse(run.ends_at) - now) / 1000;
  const timeUp = !run.finished && left <= 0;

  useEffect(() => {
    if (run.finished) return;
    const id = window.setInterval(() => setNow(Date.now() + offset.current), 250);
    return () => window.clearInterval(id);
  }, [run.finished]);

  // Out of time: wait out the server's grace, then fetch the results.
  useEffect(() => {
    if (!timeUp) return;
    const id = window.setTimeout(() => void refresh(), SETTLE_MS);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [timeUp]);

  async function refresh() {
    try {
      const fresh = await call(getRun({ client: browserApi(), path: { run_id: run.id } }));
      setRun(fresh);
      setShown(fresh.current);
      setAfter(null);
      setResult(null);
    } catch {
      setError("Couldn't load the results. Reload the page.");
    }
  }

  async function pick(key: string) {
    if (!shown || result || busy || timeUp) return;
    setPicked(key);
    setBusy(true);
    setError("");
    try {
      const out = await call(
        answerInRun({
          client: browserApi(),
          path: { run_id: run.id },
          body: { position: shown.position, choice: key as "a" | "b" | "c" | "d" },
        }),
      );
      setResult(out.result);
      setEarned(out.earned);
      setAfter(out.run);
    } catch (err) {
      setPicked(null);
      if (err instanceof ProblemError && err.code === "run_over") return void refresh();
      setError(err instanceof ProblemError ? err.message : "Couldn't send that answer. Try again.");
    } finally {
      setBusy(false);
    }
  }

  function next() {
    if (!after) return;
    setRun(after);
    setShown(after.current);
    setAfter(null);
    setResult(null);
    setPicked(null);
  }

  // Keys 1-4 answer, Enter moves on (instant: keyboard actions never animate).
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey || run.finished) return;
      const n = Number(event.key);
      if (shown && !result && n >= 1 && n <= shown.card.options.length) {
        void pick(shown.card.options[n - 1]!.key);
      } else if (result && event.key === "Enter" && !(event.target instanceof HTMLButtonElement)) {
        next();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  if (run.finished && run.summary) {
    return <QuickFireResults run={run} summary={run.summary} signedIn={signedIn} />;
  }

  const live = after ?? run;
  const lastCard = after?.finished === true;
  return (
    <div className="flex flex-1 flex-col gap-4">
      <Scoreboard
        secondsLeft={Math.max(0, left)}
        totalSeconds={run.length === "5m" ? 300 : 180}
        strikesLeft={live.strikes_left}
        points={live.points}
        streak={live.streak}
      />
      {timeUp ? (
        <p role="status" className="font-display text-heading-lg font-extrabold text-fg">
          Time&apos;s up. Adding up your score…
        </p>
      ) : shown ? (
        <>
          <QuickFireCard
            card={shown.card}
            picked={picked}
            result={result}
            busy={busy}
            onPick={(k) => void pick(k)}
          />
          {error ? (
            <p role="alert" className="text-body text-danger-text">
              {error}
            </p>
          ) : null}
          {result ? (
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={next}
                aria-keyshortcuts="Enter"
                className="inline-flex h-12 flex-1 items-center justify-center rounded-sm bg-brand px-5 text-body font-semibold text-on-brand hover:bg-brand-hover"
              >
                {lastCard ? "See your result" : "Next card"}
              </button>
              {earned > 0 ? (
                <span className="font-display text-heading-md font-extrabold text-fg tabular-nums">
                  +{earned}
                </span>
              ) : null}
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
