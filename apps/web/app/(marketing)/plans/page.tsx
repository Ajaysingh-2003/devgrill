import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { listPlans, type PlanLimitsOut } from "@devgrill/api-client";
import { PageSkeleton } from "@/components/page-skeleton";
import { api, unwrap } from "@/lib/api";
import { duration, perPeriod, playsText, sessionText, timeText } from "@/lib/plans";

export const metadata: Metadata = {
  title: "Plans",
  description:
    "Quick Fire cards and case files are free for everyone. Live drills come with a weekly allowance on the free plan, and most of the library on Pro.",
};

type Row = { name: string; detail?: string; free: string; pro: string };

function rows(free: PlanLimitsOut, pro: PlanLimitsOut, drills: number, freeDrills: number): Row[] {
  return [
    {
      name: "Quick Fire cards",
      detail: "30-second evidence questions, on any device",
      free: "Unlimited",
      pro: "Unlimited",
    },
    {
      name: "Case files",
      detail: "Recorded incidents: name the cause and the fix",
      free: "Unlimited",
      pro: "Unlimited",
    },
    {
      name: "Live drills",
      detail: "A real broken system to investigate and fix",
      free: `${freeDrills} free drills, and every Daily`,
      pro: `All ${drills}`,
    },
    { name: "Live drill plays", free: playsText(free), pro: playsText(pro) },
    { name: "Practice time", free: timeText(free), pro: timeText(pro) },
    { name: "Longest session", free: sessionText(free), pro: sessionText(pro) },
    {
      name: "Teammate replies and nudges",
      detail: "AI teammates in the team chat",
      free: perPeriod(free.ai_messages_per_day, "day"),
      pro: perPeriod(pro.ai_messages_per_day, "day"),
    },
    {
      name: "Write-up reviews",
      detail: "What happened, in your words, checked against the drill's rubric",
      free: perPeriod(free.postmortem_reviews, free.postmortem_reviews_period),
      pro: perPeriod(pro.postmortem_reviews, pro.postmortem_reviews_period),
    },
    {
      name: "When free play is full",
      detail: "Free play has a shared daily limit",
      free: "Live drills pause until midnight",
      pro: "Not affected",
    },
  ];
}

async function Comparison() {
  const data = await unwrap(listPlans({ client: await api() }));
  const free = data.plans.find((p) => p.tier === "free")!.limits;
  const pro = data.plans.find((p) => p.tier === "pro")!.limits;
  return (
    <>
      {data.on_sale ? null : (
        <p role="note" className="rounded-md border border-border-strong bg-surface p-4 text-body text-fg">
          <span className="font-semibold">Pro isn&apos;t for sale yet.</span> During the beta it&apos;s given
          to playtesters, and to colleges and bootcamps that run a cohort. There&apos;s nothing to pay and no
          card to add.
        </p>
      )}
      <table className="w-full table-fixed border-collapse text-left text-body">
        <caption className="sr-only">What the free plan and Pro include</caption>
        <colgroup>
          <col className="w-[40%]" />
          <col className="w-[30%]" />
          <col className="w-[30%]" />
        </colgroup>
        <thead>
          <tr className="border-b-2 border-fg">
            <td className="pb-3" />
            <th scope="col" className="px-2 pb-3 align-bottom sm:px-4">
              <span className="block font-display text-heading-md font-bold text-fg">Free</span>
              <span className="text-label font-normal text-fg-muted">Sign in with GitHub</span>
            </th>
            <th scope="col" className="px-2 pb-3 align-bottom sm:px-4">
              <span className="block font-display text-heading-md font-bold text-brand-text">Pro</span>
              <span className="text-label font-normal text-fg-muted">Most of the library</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows(free, pro, data.live_drills, data.free_live_drills).map((r) => (
            <tr key={r.name} className="border-b border-border align-top">
              <th scope="row" className="py-3 pr-2 font-normal">
                <span className="block font-semibold text-fg">{r.name}</span>
                {r.detail ? <span className="text-label text-fg-muted">{r.detail}</span> : null}
              </th>
              <td className="px-2 py-3 text-fg sm:px-4">{r.free}</td>
              <td className="px-2 py-3 text-fg sm:px-4">{r.pro}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-label text-fg-muted">
        Both plans run one live drill at a time. Sessions end after {duration(free.idle_minutes)} without
        input on free and {duration(pro.idle_minutes)} on Pro.
      </p>
    </>
  );
}

/** T1 marketing: the plan comparison (Phase 9A, ADR 025). The numbers are the enforced ones. */
export default function PlansPage() {
  return (
    <div className="mx-auto flex max-w-[52rem] flex-col gap-8 px-4 py-12 sm:px-6 sm:py-16">
      <header className="flex flex-col gap-3">
        <h1 className="font-display text-[clamp(2.25rem,5vw,3.25rem)] leading-[1.05] font-extrabold tracking-[-0.03em] text-fg">
          Plans
        </h1>
        <p className="max-w-[38rem] text-body-lg text-fg-muted">
          Cards and case files are free for everyone, with no limits. A live drill boots a whole practice
          system for you, so the free plan includes an allowance of them, and Pro includes most of the
          library.
        </p>
      </header>
      <Suspense fallback={<PageSkeleton label="Loading the plans" />}>
        <Comparison />
      </Suspense>
      <section aria-labelledby="how-limits-work" className="flex flex-col gap-3">
        <h2 id="how-limits-work" className="text-heading-md font-semibold text-fg">
          How the limits work
        </h2>
        <ul className="flex max-w-[38rem] flex-col gap-2 text-body text-fg">
          <li className="ml-5 list-disc">
            Days start at midnight India time, and weeks start on Monday, the same as streaks.
          </li>
          <li className="ml-5 list-disc">
            Practice time counts from when your system is ready until it shuts down. Waiting for it to start
            doesn&apos;t count.
          </li>
          <li className="ml-5 list-disc">
            When you reach a limit, DevGrill says which one and when it resets. Cards and case files stay
            open.
          </li>
        </ul>
      </section>
      <div className="flex flex-wrap items-center gap-3">
        <Link
          href="/try"
          className="inline-flex h-11 items-center rounded-sm bg-brand px-5 text-body font-semibold text-on-brand hover:bg-brand-hover"
        >
          Try a 5-minute drill
        </Link>
        <Link
          href="/settings#plan"
          className="inline-flex h-11 items-center rounded-sm px-4 text-body font-medium text-fg hover:bg-raised"
        >
          See what you&apos;ve used
        </Link>
      </div>
    </div>
  );
}
