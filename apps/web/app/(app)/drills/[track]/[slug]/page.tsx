import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Fragment, Suspense, cache } from "react";
import { CircleCheck, CircleDot } from "lucide-react";
import { getScenario, type SystemNode as Node } from "@devgrill/api-client";
import { SevBadge } from "@devgrill/ui/components/devgrill/sev-badge";
import { ServiceIcon } from "@devgrill/ui/icons";
import { ModePicker } from "@/components/mode-picker";
import { outageDate } from "@/lib/real-outages";
import { PageSkeleton } from "@/components/page-skeleton";
import { PageTransition } from "@/components/page-transition";
import { api, sevNumber, unwrap } from "@/lib/api";

const loadScenario = cache(async (slug: string) =>
  unwrap(getScenario({ client: await api(), path: { slug } })),
);

export async function generateMetadata({ params }: PageProps<"/drills/[track]/[slug]">): Promise<Metadata> {
  const { slug } = await params;
  const s = await loadScenario(slug);
  return { title: s.title, description: s.summary };
}

function SystemNode({ node }: { node: Node }) {
  return (
    <span className="flex items-center gap-2.5 rounded-sm border border-border bg-surface px-3 py-2">
      <ServiceIcon kind={node.kind} className="text-fg-muted" />
      <span className="flex flex-col">
        <span className="font-mono text-mono font-medium text-fg">{node.name}</span>
        <span className="text-caption text-fg-subtle">{node.note}</span>
      </span>
    </span>
  );
}

/** T4 Briefing (Field Manual layer). Story, system and goals come from the scenario spec. */
async function BriefingContent({ params }: { params: PageProps<"/drills/[track]/[slug]">["params"] }) {
  const { track: trackSlug, slug } = await params;
  const s = await loadScenario(slug);
  if (s.track_slug !== trackSlug) notFound();

  const system = s.briefing.system ?? [];
  const path = system.filter((n) => n.role !== "side");
  const side = system.filter((n) => n.role === "side");
  const solveRate = s.stats.solve_rate_pct;

  return (
    <div className="grid gap-10 lg:grid-cols-[1fr_20rem]">
      <article className="flex max-w-[42rem] flex-col gap-8">
        <nav aria-label="Breadcrumb" className="text-label text-fg-muted">
          <Link href="/drills" transitionTypes={["nav-back"]} className="hover:text-fg">
            Drills
          </Link>
          <span aria-hidden="true" className="px-1.5 text-fg-subtle">
            /
          </span>
          <Link href={`/drills/${s.track_slug}`} transitionTypes={["nav-back"]} className="hover:text-fg">
            {s.track_title}
          </Link>
          <span aria-hidden="true" className="px-1.5 text-fg-subtle">
            /
          </span>
          <span aria-current="page" className="text-fg">
            {s.title}
          </span>
        </nav>

        <header className="flex flex-col gap-4">
          <p className="flex flex-wrap items-center gap-2 text-label text-fg-muted">
            <SevBadge sev={sevNumber(s.difficulty)} showName />
            {s.progress === "solved" ? (
              <span className="inline-flex items-center gap-1 rounded-xs bg-success-subtle px-1.5 py-0.5 font-medium text-success-text">
                <CircleCheck className="size-3.5" aria-hidden="true" />
                Solved
              </span>
            ) : s.progress === "attempted" ? (
              <span className="inline-flex items-center gap-1 rounded-xs bg-warning-subtle px-1.5 py-0.5 font-medium text-warning-text">
                <CircleDot className="size-3.5" aria-hidden="true" />
                Not solved yet
              </span>
            ) : null}
            <span>About {s.est_minutes} minutes</span>
            {solveRate !== null && solveRate !== undefined ? (
              <>
                <span aria-hidden="true">/</span>
                <span>{solveRate}% of players resolve it</span>
              </>
            ) : null}
          </p>
          <h1 className="font-serif text-display-xl text-fg">{s.title}</h1>
          {s.real_outage ? (
            <div className="flex flex-col gap-1 rounded-md border border-border-strong bg-surface p-4">
              <p className="text-body font-semibold text-fg">
                Rebuilt from a real outage: {s.real_outage.name}, {outageDate(s.real_outage.occurred_on)}
              </p>
              <p className="text-body text-fg">{s.real_outage.symptom}</p>
              <p className="text-caption text-fg-subtle">
                {s.real_outage.disclaimer} You play it on ShopKart; what really happened is on your results.
              </p>
            </div>
          ) : null}
          <p className="text-body-lg text-fg-muted">{s.briefing.story}</p>
        </header>

        {path.length ? (
          <section aria-labelledby="system-title" className="flex flex-col gap-3">
            <h2 id="system-title" className="text-heading-md font-semibold text-fg">
              The system you’re on call for
            </h2>
            <div role="group" className="flex flex-wrap items-center gap-2" aria-label="Request path">
              {path.map((node, i) => (
                <Fragment key={node.name}>
                  {i > 0 ? (
                    <span aria-hidden="true" className="text-fg-subtle">
                      →
                    </span>
                  ) : null}
                  <SystemNode node={node} />
                </Fragment>
              ))}
            </div>
            {side.length ? (
              <p className="flex flex-wrap items-center gap-2 text-label text-fg-muted">
                <span>Also running:</span>
                {side.map((node) => (
                  <SystemNode key={node.name} node={node} />
                ))}
              </p>
            ) : null}
            <p className="text-label text-fg-subtle">
              A real copy of this system runs just for you while you play. Nothing you do here affects anyone
              else.
            </p>
          </section>
        ) : null}

        <section aria-labelledby="goals-title" className="flex flex-col gap-3">
          <h2 id="goals-title" className="text-heading-md font-semibold text-fg">
            Your goals, in order
          </h2>
          <ol className="flex flex-col gap-3">
            {(s.briefing.goals ?? []).map((goal, i) => (
              <li key={goal.title} className="grid grid-cols-[1.75rem_1fr] gap-3">
                <span className="grid size-7 place-items-center rounded-full bg-raised font-mono text-mono-sm font-semibold text-fg-muted">
                  {i + 1}
                </span>
                <span className="flex flex-col">
                  <span className="text-body-lg font-semibold text-fg">{goal.title}</span>
                  <span className="text-body text-fg-muted">{goal.detail}</span>
                </span>
              </li>
            ))}
          </ol>
        </section>

        <aside className="rounded-md bg-brand-subtle px-5 py-4">
          <h2 className="text-body-lg font-semibold text-fg">There is no single right answer</h2>
          <p className="mt-1 text-body text-fg-muted">
            You are graded on what the system does, not on matching our code. Any fix that keeps the service
            on target while we replay the traffic passes. Afterwards you can compare your fix with the other
            ways to fix it.
          </p>
        </aside>
      </article>

      <aside className="flex flex-col gap-4 lg:sticky lg:top-20 lg:self-start">
        <ModePicker scenarioSlug={s.slug} solved={s.progress === "solved"} />
        {s.playable === false ? null : (
          <div className="rounded-md border border-border bg-surface p-4">
            <h2 className="text-body font-semibold text-fg">Just want to read it?</h2>
            <p className="mt-2 text-label text-fg-muted">
              This drill is also a case file: its real logs, charts and code, and three questions. It&apos;s
              free, and it gives the drill away.
            </p>
            <p className="mt-2 text-body">
              <Link href={`/case-files/${s.slug}`} className="text-brand-text hover:underline">
                Open the case file
              </Link>
            </p>
          </div>
        )}
        {s.warmup ? (
          <div className="rounded-md border border-border bg-surface p-4">
            <h2 className="text-body font-semibold text-fg">Not ready yet?</h2>
            <p className="mt-2 text-body">
              <Link
                href={`/drills/${s.warmup.track_slug}/${s.warmup.slug}`}
                className="text-brand-text hover:underline"
              >
                Warm up with {s.warmup.title}
              </Link>{" "}
              <SevBadge sev={sevNumber(s.warmup.difficulty)} />
            </p>
          </div>
        ) : null}
      </aside>
    </div>
  );
}

export default function BriefingPage({ params }: PageProps<"/drills/[track]/[slug]">) {
  return (
    <PageTransition>
      <Suspense fallback={<PageSkeleton label="Loading briefing" />}>
        <BriefingContent params={params} />
      </Suspense>
    </PageTransition>
  );
}
