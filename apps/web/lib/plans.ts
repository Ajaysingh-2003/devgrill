import type { AllowanceOut, PlanLimitsOut } from "@devgrill/api-client";

/** Plan wording (ADR 025). Every number comes from the API, which enforces the same limits. */

type Period = PlanLimitsOut["live_starts_period"];

const PER: Record<Period, string> = { day: "a day", week: "a week", ever: "in total" };

export function perPeriod(amount: number, period: Period): string {
  return `${amount} ${PER[period]}`;
}

/** "2 hours", "90 minutes", "1 hour". */
export function duration(minutes: number): string {
  if (minutes >= 60 && minutes % 60 === 0) {
    const hours = minutes / 60;
    return `${hours} ${hours === 1 ? "hour" : "hours"}`;
  }
  return `${minutes} minutes`;
}

export function playsText(l: PlanLimitsOut): string {
  return `${perPeriod(l.live_starts, l.live_starts_period)}${l.live_starts_period === "day" ? " (fair use)" : ""}`;
}

export function timeText(l: PlanLimitsOut): string {
  return `${duration(l.sandbox_minutes)} ${PER[l.sandbox_minutes_period]}`;
}

export function sessionText(l: PlanLimitsOut): string {
  const longest = duration(l.ttl_minutes);
  if (!l.max_extends || !l.extend_minutes) return longest;
  const times = l.max_extends === 1 ? "once" : l.max_extends === 2 ? "twice" : `${l.max_extends} times`;
  return `${longest}, and you can add ${l.extend_minutes} minutes ${times}`;
}

export const ALLOWANCE_NAME: Record<AllowanceOut["key"], string> = {
  live_starts: "Live drill plays",
  sandbox_minutes: "Practice time",
  ai_messages: "Teammate replies and nudges",
  postmortem_reviews: "Write-up reviews",
};

/** "1 of 3", "45 of 120 minutes". */
export function usedText(a: AllowanceOut): string {
  const used = Math.round(a.used);
  return a.key === "sandbox_minutes" ? `${used} of ${a.limit} minutes` : `${used} of ${a.limit}`;
}

/** "this week", "today". */
export function periodName(period: Period): string {
  return period === "day" ? "today" : period === "week" ? "this week" : "in total";
}

export const PLAN_NAME: Record<string, string> = { free: "Free", pro: "Pro", team: "Team", guest: "Guest" };
