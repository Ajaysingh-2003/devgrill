import type { RealOutageRevealOut } from "@devgrill/api-client";
import { ExternalLink } from "lucide-react";
import { outageDate } from "@/lib/real-outages";

/**
 * The debrief's "What really happened" (9D, ADR 027): our retelling of the real outage this
 * drill was rebuilt from, its timeline, what the company changed, and their own write-up. Only
 * on the debrief, so it never spoils the run.
 */
export function RealOutageReveal({ outage }: { outage: RealOutageRevealOut }) {
  return (
    <section
      aria-labelledby="real-outage-title"
      className="flex flex-col gap-4 rounded-md border border-border-strong bg-surface p-5"
    >
      <div className="flex flex-col gap-1">
        <h2 id="real-outage-title" className="text-heading-lg font-semibold tracking-tight text-fg">
          What really happened
        </h2>
        <p className="text-body text-fg-muted">
          {outage.name}, {outageDate(outage.occurred_on)}. {outage.symptom}
        </p>
      </div>
      <div className="flex max-w-3xl flex-col gap-3 text-body text-fg">
        {outage.retelling.split(/\n\s*\n/).map((para) => (
          <p key={para.slice(0, 40)}>{para}</p>
        ))}
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="flex flex-col gap-2">
          <h3 className="text-body font-semibold text-fg">The timeline</h3>
          <ol className="flex flex-col gap-1.5 text-label text-fg">
            {outage.timeline.map((line) => (
              <li key={line} className="border-l-2 border-border-strong pl-3">
                {line}
              </li>
            ))}
          </ol>
        </div>
        <div className="flex flex-col gap-2">
          <h3 className="text-body font-semibold text-fg">What they changed</h3>
          <p className="text-label text-fg">{outage.they_changed}</p>
          {outage.sources.length ? (
            <ul className="mt-2 flex flex-col gap-1.5">
              {outage.sources.map((s) => (
                <li key={s.url}>
                  <a
                    href={s.url}
                    rel="noopener noreferrer"
                    className="inline-flex items-start gap-1.5 text-label font-medium text-brand-text underline underline-offset-2"
                  >
                    {s.title}
                    <ExternalLink className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
                  </a>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </div>
      <p className="text-caption text-fg-subtle">
        {outage.disclaimer} The drill you played rebuilds the mechanism on ShopKart, not their systems.
      </p>
    </section>
  );
}
