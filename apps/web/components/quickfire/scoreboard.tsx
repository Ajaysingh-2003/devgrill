import { cn } from "@devgrill/ui/lib/utils";
import { LOW_SECONDS, clock, points as fmt } from "@/lib/quickfire";

/**
 * The run's scoreboard: time left (the one big number), strikes, points and the run of right
 * answers. A bar under it drains with the clock; the last 15 seconds turn to Flare. The bar's
 * movement uses the duration tokens, so reduced motion makes it step instead of glide.
 */
export function Scoreboard({
  secondsLeft,
  totalSeconds,
  strikesLeft,
  points,
  streak,
}: {
  secondsLeft: number;
  totalSeconds: number;
  strikesLeft: number;
  points: number;
  streak: number;
}) {
  const low = secondsLeft <= LOW_SECONDS;
  const used = 3 - strikesLeft;
  return (
    <section aria-label="Scoreboard" className="overflow-hidden rounded-sm border-2 border-fg bg-surface">
      <div className="flex items-stretch divide-x-2 divide-fg">
        <p className="flex flex-1 flex-col justify-center px-3 py-2">
          <span className="text-caption text-fg-muted">Time left</span>
          <span
            role="timer"
            aria-live="off"
            className={cn(
              "font-display text-[2.5rem] leading-none font-extrabold tabular-nums",
              low ? "text-flare-text" : "text-fg",
            )}
          >
            {clock(secondsLeft)}
          </span>
        </p>
        <div className="flex flex-col justify-center gap-1.5 px-3 py-2">
          <span className="text-caption text-fg-muted">Strikes</span>
          <span className="flex gap-1.5">
            <span className="sr-only">{`${used} of 3 used`}</span>
            {[0, 1, 2].map((i) => (
              <span
                key={i}
                aria-hidden="true"
                className={cn(
                  "size-4 rounded-xs border-2",
                  i < used ? "border-flare bg-flare" : "border-fg-muted bg-transparent",
                )}
              />
            ))}
          </span>
        </div>
        <p className="flex flex-col items-end justify-center px-3 py-2">
          <span className="text-caption text-fg-muted">{streak >= 2 ? `${streak} in a row` : "Points"}</span>
          <span className="font-display text-heading-lg leading-none font-extrabold text-fg tabular-nums">
            {fmt(points)}
          </span>
        </p>
      </div>
      <div aria-hidden="true" className="h-1.5 bg-sunken">
        <div
          className={cn(
            "h-full origin-left [transition:transform_var(--duration-base-in)_linear]",
            low ? "bg-flare" : "bg-volt",
          )}
          style={{ transform: `scaleX(${Math.max(0, Math.min(1, secondsLeft / totalSeconds))})` }}
        />
      </div>
    </section>
  );
}
