import type { Metadata } from "next";
import { Suspense } from "react";
import { TriangleAlert } from "lucide-react";
import { adminFeedback } from "@devgrill/api-client";
import { refusal } from "@/components/admin/forbidden";
import { PageSkeleton } from "@/components/page-skeleton";
import { api } from "@/lib/api";

export const metadata: Metadata = { title: "Player feedback" };

/** Means under this on any question are worth a look (the playtest's P1 bar). */
const LOW = 3;

const QUESTIONS = [
  ["story_clear", "Clear"],
  ["clues_fair", "Clues fair"],
  ["check_fair", "Check fair"],
] as const;

async function Feedback() {
  const { data, response } = await adminFeedback({ client: await api() });
  if (!data) return refusal(response, "Player feedback");
  if (!data.length) {
    return (
      <p className="text-body text-fg-muted">
        Nobody has answered yet. Players see the questions on their results.
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      <p className="text-body text-fg-muted">
        After each drill, players answer three questions from 1 (no) to 5 (yes). Worst first; a mean under{" "}
        {LOW} on any of them is flagged.
      </p>
      {data.map((d) => {
        const low = QUESTIONS.filter(([key]) => d[key] < LOW);
        return (
          <section
            key={d.slug}
            aria-labelledby={`fb-${d.slug}`}
            className="flex flex-col gap-3 rounded-md border border-border bg-surface p-4"
          >
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id={`fb-${d.slug}`} className="text-body font-semibold text-fg">
                {d.title} <span className="font-mono text-mono font-normal text-fg-subtle">{d.slug}</span>
              </h2>
              <span className="text-caption text-fg-subtle">
                {d.responses} {d.responses === 1 ? "answer" : "answers"}
              </span>
            </div>
            <dl className="flex flex-wrap gap-x-6 gap-y-1">
              {QUESTIONS.map(([key, label]) => (
                <div key={key} className="flex items-baseline gap-1.5">
                  <dt className="text-label text-fg-muted">{label}</dt>
                  <dd className="font-mono text-mono text-fg tabular-nums">{d[key].toFixed(1)}</dd>
                </div>
              ))}
            </dl>
            {low.length ? (
              <p className="inline-flex items-center gap-1.5 text-label text-warning-text">
                <TriangleAlert className="size-4 shrink-0" aria-hidden="true" />
                Warning: low on {low.map(([, label]) => label.toLowerCase()).join(" and ")}
              </p>
            ) : null}
            {d.notes.length ? (
              <ul className="flex flex-col gap-2 border-t border-border pt-3">
                {d.notes.map((n) => (
                  <li key={n.at} className="flex flex-col gap-0.5">
                    <p className="text-body text-fg">{n.note}</p>
                    <p className="font-mono text-caption text-fg-subtle">
                      {n.story_clear} · {n.clues_fair} · {n.check_fair},{" "}
                      {new Date(n.at).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}
                    </p>
                  </li>
                ))}
              </ul>
            ) : null}
          </section>
        );
      })}
    </div>
  );
}

/** What playtesters said after each drill (Phase 8). */
export default function FeedbackPage() {
  return (
    <>
      <h1 className="text-heading-lg font-semibold tracking-tight text-fg">Player feedback</h1>
      <Suspense fallback={<PageSkeleton label="Loading feedback" />}>
        <Feedback />
      </Suspense>
    </>
  );
}
