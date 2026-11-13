import type { QuickfireSummaryOut } from "@devgrill/api-client";

/** Quick Fire wording and numbers (ADR 026), shared by the run, the results and the share card. */

export const LENGTHS = [
  { id: "3m", name: "3 minutes", seconds: 180 },
  { id: "5m", name: "5 minutes", seconds: 300 },
] as const;

export type Length = (typeof LENGTHS)[number]["id"];

export function lengthName(length: string): string {
  return LENGTHS.find((l) => l.id === length)?.name ?? length;
}

/** "3-minute", as in "your best 3-minute run". */
export function lengthAdjective(length: string): string {
  return length === "5m" ? "5-minute" : "3-minute";
}

/** "2:05". */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

const NUMBER = new Intl.NumberFormat("en-IN");

export function points(n: number): string {
  return NUMBER.format(n);
}

export function endedBecause(reason: QuickfireSummaryOut["end_reason"]): string {
  switch (reason) {
    case "strikes":
      return "Three strikes";
    case "deck":
      return "You went through every card";
    case "replaced":
      return "You started another run";
    default:
      return "Time's up";
  }
}

/** The last stretch of the clock, when the scoreboard turns to Flare. */
export const LOW_SECONDS = 15;
