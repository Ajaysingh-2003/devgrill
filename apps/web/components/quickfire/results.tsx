import type { QuickfireRunOut, QuickfireSummaryOut } from "@devgrill/api-client";
import { ArrowDown, ArrowUp, Check, X } from "lucide-react";
import Link from "next/link";
import { ShareRun } from "@/components/quickfire/share-run";
import { endedBecause, lengthAdjective, lengthName, points } from "@/lib/quickfire";

/**
 * The end of a run: why it ended, the score, a new best, the rating change, and every card
 * answered wrong with the reason (that's where the learning is). No celebration motion: those
 * belong to verify and the debrief.
 */
export function QuickFireResults({
  run,
  summary,
  signedIn,
}: {
  run: QuickfireRunOut;
  summary: QuickfireSummaryOut;
  signedIn: boolean;
}) {
  const missed = summary.missed ?? [];
  const again = run.track_slug ? `/quickfire?track=${run.track_slug}` : "/quickfire";
  const delta =
    summary.rating_before !== null && summary.rating_before !== undefined && summary.rating_after
      ? summary.rating_after - summary.rating_before
      : null;
  return (
    <div className="flex flex-col gap-6">
      <section aria-labelledby="qf-results" className="flex flex-col gap-3">
        <p className="text-body font-semibold text-fg-muted">
          {endedBecause(summary.end_reason)}. {lengthName(run.length)}
          {run.track_title ? `, ${run.track_title}` : ", every track"}.
        </p>
        <h1
          id="qf-results"
          className="font-display text-[3.5rem] leading-none font-extrabold tracking-[-0.03em] text-fg tabular-nums"
        >
          {points(summary.points)} <span className="text-heading-lg font-bold text-fg-muted">points</span>
        </h1>
        <p className="text-body-lg text-fg">
          {summary.right} right out of {summary.answered}
          {summary.best_streak >= 2 ? `, ${summary.best_streak} in a row at best` : ""}.
        </p>
        {summary.personal_best ? (
          <p className="self-start rounded-sm border-2 border-fg bg-volt px-3 py-1.5 font-display text-body font-extrabold text-on-volt">
            Your best {lengthAdjective(run.length)} run
            {summary.best_before ? ` (was ${points(summary.best_before)})` : ""}
          </p>
        ) : null}
        {delta !== null ? (
          <p className="inline-flex items-center gap-1.5 text-body text-fg">
            Quick Fire rating {points(summary.rating_before!)} to{" "}
            <span className="font-semibold tabular-nums">{points(summary.rating_after!)}</span>
            <span className="inline-flex items-center gap-0.5 text-fg-muted">
              {delta >= 0 ? (
                <ArrowUp className="size-4" aria-hidden="true" />
              ) : (
                <ArrowDown className="size-4" aria-hidden="true" />
              )}
              {delta >= 0 ? `up ${delta}` : `down ${-delta}`}
            </span>
          </p>
        ) : null}
        {!signedIn ? (
          <p className="text-body text-fg-muted">
            <Link
              href={`/sign-in?next=${encodeURIComponent(again)}`}
              className="font-medium text-brand-text underline underline-offset-2"
            >
              Sign in
            </Link>{" "}
            to keep a rating, your best scores and your streak.
          </p>
        ) : null}
        <div className="flex flex-wrap items-center gap-3">
          <Link
            href={again}
            className="inline-flex h-12 items-center rounded-sm bg-volt px-5 font-display text-body font-extrabold text-on-volt hover:brightness-95"
          >
            Play again
          </Link>
          <ShareRun runId={run.id} points={summary.points} />
        </div>
      </section>

      {missed.length ? (
        <section aria-labelledby="qf-missed" className="flex flex-col gap-3">
          <h2 id="qf-missed" className="text-heading-md font-semibold text-fg">
            Cards to learn from
          </h2>
          <ol className="flex flex-col gap-3">
            {missed.map((m) => (
              <li
                key={m.prompt}
                className="flex flex-col gap-2 rounded-sm border border-border bg-surface p-3"
              >
                <p className="text-caption text-fg-muted">{m.track_title}</p>
                <p className="-mt-1 text-body font-semibold text-fg">{m.prompt}</p>
                <pre className="rounded-xs bg-sunken p-2 font-mono text-mono-sm leading-5 wrap-anywhere whitespace-pre-wrap text-fg">
                  {m.evidence.join("\n")}
                </pre>
                <p className="flex items-start gap-1.5 text-label text-fg">
                  <X className="mt-0.5 size-4 shrink-0 text-danger-text" aria-hidden="true" />
                  <span>
                    <span className="font-semibold text-danger-text">You picked: </span>
                    {m.picked}
                  </span>
                </p>
                <p className="flex items-start gap-1.5 text-label text-fg">
                  <Check className="mt-0.5 size-4 shrink-0 text-success-text" aria-hidden="true" />
                  <span>
                    <span className="font-semibold text-success-text">Answer: </span>
                    {m.answer}
                  </span>
                </p>
                <p className="text-label text-fg-muted">{m.explanation_md}</p>
              </li>
            ))}
          </ol>
        </section>
      ) : summary.answered ? (
        <p className="text-body text-fg-muted">No wrong answers this run.</p>
      ) : null}
    </div>
  );
}
