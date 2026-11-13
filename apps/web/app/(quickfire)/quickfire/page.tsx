import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { X } from "lucide-react";
import { listTracks, myQuickfire } from "@devgrill/api-client";
import { StartRun } from "@/components/quickfire/start-run";
import { api, unwrap } from "@/lib/api";
import { getViewer } from "@/lib/viewer";
import { lengthName, points } from "@/lib/quickfire";

export const metadata: Metadata = {
  title: "Quick Fire",
  description: "Read the evidence, name the cause. 30-second incident cards against the clock, free.",
};

/** Your Quick Fire numbers, or what signing in would keep. */
async function Standing() {
  const viewer = await getViewer();
  if (!viewer) {
    return (
      <p className="text-body text-fg-muted">
        Play without an account.{" "}
        <Link
          href="/sign-in?next=/quickfire"
          className="font-medium text-brand-text underline underline-offset-2"
        >
          Sign in
        </Link>{" "}
        to keep a rating, your best scores and your streak.
      </p>
    );
  }
  const stats = await unwrap(myQuickfire({ client: await api() }));
  if (stats.rating === null) {
    return <p className="text-body text-fg-muted">Your first run sets your Quick Fire rating.</p>;
  }
  const best = [
    ["Rating", points(stats.rating)],
    [`Best, ${lengthName("3m")}`, stats.best_3m ? points(stats.best_3m) : "None yet"],
    [`Best, ${lengthName("5m")}`, stats.best_5m ? points(stats.best_5m) : "None yet"],
  ];
  return (
    <dl className="grid grid-cols-3 divide-x-2 divide-border-strong rounded-sm border-2 border-border-strong">
      {best.map(([name, value]) => (
        <div key={name} className="flex flex-col gap-0.5 px-3 py-2">
          <dt className="text-caption text-fg-muted">{name}</dt>
          <dd className="font-display text-heading-md font-bold text-fg tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

async function Start({ searchParams }: { searchParams: PageProps<"/quickfire">["searchParams"] }) {
  const tracks = await unwrap(listTracks({ client: await api() }));
  const wanted = (await searchParams).track;
  const initial = typeof wanted === "string" && tracks.some((t) => t.slug === wanted) ? wanted : undefined;
  return <StartRun tracks={tracks.map((t) => ({ slug: t.slug, title: t.title }))} initialTrack={initial} />;
}

/** T8 Quick Fire: pick a run (Arcade layer, mobile first). No sandbox, free for everyone. */
export default function QuickFirePage({ searchParams }: PageProps<"/quickfire">) {
  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-md flex-col gap-6 px-4 py-5">
      <header className="flex items-center gap-3">
        <Link
          href="/drills"
          aria-label="Back to the drills"
          className="grid size-10 place-items-center rounded-sm text-fg-muted hover:bg-raised"
        >
          <X className="size-5" aria-hidden="true" />
        </Link>
      </header>
      <main id="main" className="flex flex-1 flex-col gap-6">
        <div className="flex flex-col gap-2">
          <h1 className="font-display text-[2.75rem] leading-none font-extrabold tracking-[-0.03em] text-fg">
            Quick Fire
          </h1>
          <p className="text-body-lg text-fg-muted">
            Read the evidence, name the cause. Right answers score more when they&apos;re quick and in a row.
            Three wrong and the run ends.
          </p>
        </div>
        <Suspense fallback={<div className="h-16 rounded-sm bg-raised" />}>
          <Standing />
        </Suspense>
        <Suspense fallback={<div className="h-64 rounded-sm bg-raised" />}>
          <Start searchParams={searchParams} />
        </Suspense>
      </main>
    </div>
  );
}
