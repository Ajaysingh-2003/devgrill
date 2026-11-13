import Link from "next/link";
import type { AllowanceOut, MyPlanOut } from "@devgrill/api-client";
import { ALLOWANCE_NAME, PLAN_NAME, periodName, usedText } from "@/lib/plans";

const IST_DAY = new Intl.DateTimeFormat("en-IN", {
  weekday: "short",
  day: "numeric",
  month: "short",
  timeZone: "Asia/Kolkata",
});

/** "Resets Mon, 17 Nov": the first moment of the next period, as a calendar day in India. */
function resets(a: AllowanceOut): string | null {
  if (!a.resets_at) return null;
  return a.period === "day" ? "Resets at midnight" : `Resets ${IST_DAY.format(new Date(a.resets_at))}`;
}

/** The last day a granted plan covers (valid_until is the moment after it ends). */
function lastDay(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  }).format(new Date(new Date(iso).getTime() - 1));
}

/** Settings: the player's plan and how much of each allowance is used (ADR 025). */
export function YourPlan({ plan }: { plan: MyPlanOut }) {
  const free = plan.tier === "free";
  return (
    <div className="flex flex-col gap-4">
      <p className="text-body text-fg">
        You&apos;re on <span className="font-semibold">{PLAN_NAME[plan.tier]}</span>
        {plan.valid_until ? <>, until the end of {lastDay(plan.valid_until)}</> : null}.{" "}
        {plan.valid_until ? "After that you're on the free plan, and your history and ratings stay." : null}
      </p>
      <ul className="flex flex-col gap-3">
        {plan.allowances.map((a) => {
          const share = a.limit > 0 ? Math.min(1, a.used / a.limit) : 1;
          const reset = resets(a);
          return (
            <li key={a.key} className="flex flex-col gap-1.5">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                <span className="text-body text-fg">{ALLOWANCE_NAME[a.key]}</span>
                <span className="font-mono text-mono text-fg-muted tabular-nums">
                  {usedText(a)} {periodName(a.period)}
                </span>
              </div>
              <div aria-hidden="true" className="h-1.5 overflow-hidden rounded-full bg-sunken">
                <div
                  className={share >= 1 ? "h-full bg-warning-text" : "h-full bg-brand"}
                  style={{ width: `${Math.round(share * 100)}%` }}
                />
              </div>
              {reset ? <span className="text-caption text-fg-subtle">{reset}</span> : null}
            </li>
          );
        })}
      </ul>
      <p className="text-label text-fg-muted">
        Quick Fire cards and case files don&apos;t count towards any of these.{" "}
        <Link href="/plans" className="font-medium text-brand-text underline underline-offset-2">
          {free ? "What Pro includes" : "Compare the plans"}
        </Link>
      </p>
    </div>
  );
}
