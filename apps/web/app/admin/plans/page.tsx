import type { Metadata } from "next";
import { Suspense } from "react";
import { adminMe, adminPlans } from "@devgrill/api-client";
import { refusal } from "@/components/admin/forbidden";
import { GrantMany } from "@/components/admin/plan-editor";
import { PageSkeleton } from "@/components/page-skeleton";
import { api } from "@/lib/api";

export const metadata: Metadata = { title: "Plans" };

const DAY = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "Asia/Kolkata",
});

/** valid_until is the moment after the last day: show the last day itself. */
function lastDay(iso: string | null | undefined): string {
  return iso ? DAY.format(new Date(new Date(iso).getTime() - 1)) : "No end";
}

async function Grants() {
  const client = await api();
  const { data, response } = await adminPlans({ client });
  if (!data) return refusal(response, "Plans");
  if (!data.length) return <p className="text-body text-fg-muted">Nobody has been given Pro yet.</p>;
  return (
    <div className="overflow-x-auto rounded-md border border-border bg-surface">
      <table className="w-full min-w-[56rem] text-left text-body">
        <caption className="sr-only">Everyone given a plan other than free</caption>
        <thead className="border-b border-border text-caption text-fg-subtle">
          <tr>
            {["Handle", "Plan", "Last day", "Status", "Why", "Given by", "Changed"].map((h) => (
              <th key={h} scope="col" className="px-3 py-2 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.map((g) => (
            <tr key={g.user_id} className="border-b border-border last:border-b-0">
              <th scope="row" className="px-3 py-2 font-mono text-mono font-medium text-fg">
                {g.handle}
              </th>
              <td className="px-3 py-2 text-fg">{g.plan}</td>
              <td className="px-3 py-2 text-fg-muted">{lastDay(g.valid_until)}</td>
              <td className="px-3 py-2">
                {g.active ? (
                  <span className="text-fg">Active</span>
                ) : (
                  <span className="text-fg-muted">Ended (on free)</span>
                )}
              </td>
              <td className="px-3 py-2 text-fg-muted">{g.note ?? "–"}</td>
              <td className="px-3 py-2 font-mono text-mono text-fg-muted">{g.granted_by ?? "–"}</td>
              <td className="px-3 py-2 text-fg-muted">
                <time dateTime={g.updated_at}>{g.updated_at.slice(0, 10)}</time>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

async function Form() {
  const { data } = await adminMe({ client: await api() });
  return data?.permissions.includes("manage_users") ? <GrantMany /> : null;
}

/** Admins give Pro to founders, playtesters and cohorts until billing exists (ADR 025). */
export default function PlansAdminPage() {
  return (
    <>
      <h1 className="text-heading-lg font-semibold tracking-tight text-fg">Plans</h1>
      <p className="max-w-[48rem] text-body text-fg-muted">
        Nothing is for sale yet, so Pro is given here. A grant runs through its last day (India time), then
        the player is on free again. Every change is in the audit log. To change one person, use Users.
      </p>
      <Suspense fallback={null}>
        <Form />
      </Suspense>
      <Suspense fallback={<PageSkeleton label="Loading grants" />}>
        <Grants />
      </Suspense>
    </>
  );
}
