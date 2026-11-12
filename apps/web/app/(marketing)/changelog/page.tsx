import type { Metadata } from "next";
import { CHANGELOG } from "@/lib/changelog";

export const metadata: Metadata = {
  title: "What's new",
  description: "What changed in DevGrill, build by build.",
};

/** The playtest changelog (PLAN Phase 8): what changed since you last played. */
export default function ChangelogPage() {
  return (
    <div className="mx-auto flex max-w-[42rem] flex-col gap-8 px-4 py-12 sm:px-6">
      <h1 className="text-heading-lg font-semibold tracking-tight text-fg">What&apos;s new</h1>
      {CHANGELOG.map((release) => (
        <section
          key={release.date}
          aria-labelledby={`release-${release.date}`}
          className="flex flex-col gap-3"
        >
          <h2 id={`release-${release.date}`} className="flex flex-col gap-0.5">
            <span className="text-heading-md font-semibold text-fg">{release.title}</span>
            <time dateTime={release.date} className="text-label font-normal text-fg-muted">
              {new Date(`${release.date}T00:00:00+05:30`).toLocaleDateString("en-IN", {
                day: "numeric",
                month: "long",
                year: "numeric",
                timeZone: "Asia/Kolkata",
              })}
            </time>
          </h2>
          <ul className="flex flex-col gap-2 text-body text-fg">
            {release.changes.map((change) => (
              <li key={change} className="ml-5 list-disc">
                {change}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
