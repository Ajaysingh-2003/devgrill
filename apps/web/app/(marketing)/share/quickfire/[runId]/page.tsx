import type { Metadata } from "next";
import Link from "next/link";
import { Suspense, cache } from "react";
import { shareQuickfire, type QuickfireShareOut } from "@devgrill/api-client";
import { PageSkeleton } from "@/components/page-skeleton";
import { api, unwrap } from "@/lib/api";
import { lengthName, points } from "@/lib/quickfire";

const load = cache(async (runId: string) =>
  unwrap(shareQuickfire({ client: await api(), path: { run_id: runId } })),
);

function line(run: QuickfireShareOut): string {
  const where = run.track_title ? `, ${run.track_title}` : ", every track";
  return `${points(run.points)} points: ${run.right} right in ${lengthName(run.length)}${where}`;
}

export async function generateMetadata({ params }: PageProps<"/share/quickfire/[runId]">): Promise<Metadata> {
  const run = await load((await params).runId);
  return {
    title: `${points(run.points)} points in Quick Fire`,
    description: `${line(run)}. Can you beat it?`,
    // A personal result: shareable by link, never indexed.
    robots: { index: false },
  };
}

async function ShareContent({ params }: { params: PageProps<"/share/quickfire/[runId]">["params"] }) {
  const { runId } = await params;
  const run = await load(runId);
  const src = (theme: "light" | "dark") => `/share/quickfire/${runId}/card?theme=${theme}`;
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-8 px-4 py-16 sm:px-6">
      <div className="flex flex-col gap-3">
        <h1 className="font-display text-[clamp(2.5rem,7vw,4rem)] leading-none font-extrabold tracking-[-0.03em] text-fg tabular-nums">
          {points(run.points)} points in Quick Fire
        </h1>
        <p className="text-body-lg text-fg-muted">
          {run.right} right in {lengthName(run.length)}
          {run.track_title ? `, on ${run.track_title}` : ", across every track"}. Each card is a real-looking
          incident: read the evidence, name the cause. Three wrong and the run ends.
        </p>
      </div>
      <figure className="flex flex-col gap-3">
        {/* eslint-disable-next-line @next/next/no-img-element -- a generated PNG, no optimisation to gain */}
        <img
          src={src("light")}
          alt={`Quick Fire card: ${line(run)}`}
          width={1200}
          height={630}
          loading="lazy"
          className="h-auto w-full rounded-md border border-border dark:hidden"
        />
        {/* eslint-disable-next-line @next/next/no-img-element -- as above */}
        <img
          src={src("dark")}
          alt={`Quick Fire card: ${line(run)}`}
          width={1200}
          height={630}
          loading="lazy"
          className="hidden h-auto w-full rounded-md border border-border dark:block"
        />
        <figcaption className="flex flex-wrap gap-x-4 gap-y-1 text-label">
          <a href={`${src("light")}&download=1`} className="font-medium text-brand-text hover:underline">
            Download the light card
          </a>
          <a href={`${src("dark")}&download=1`} className="font-medium text-brand-text hover:underline">
            Download the dark card
          </a>
        </figcaption>
      </figure>
      <Link
        href="/quickfire"
        className="inline-flex h-12 w-fit items-center rounded-sm bg-volt px-5 font-display text-body font-extrabold text-on-volt hover:brightness-95"
      >
        Play Quick Fire
      </Link>
    </div>
  );
}

/** A shared Quick Fire score (public by link, never indexed): the score, never the cards. */
export default function QuickfireSharePage({ params }: PageProps<"/share/quickfire/[runId]">) {
  return (
    <Suspense fallback={<PageSkeleton label="Loading the result" />}>
      <ShareContent params={params} />
    </Suspense>
  );
}
