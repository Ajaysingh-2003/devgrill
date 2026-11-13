import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { X } from "lucide-react";
import { getRun } from "@devgrill/api-client";
import { QuickFireRun } from "@/components/quickfire-run";
import { api } from "@/lib/api";
import { getViewer } from "@/lib/viewer";

export const metadata: Metadata = { title: "Quick Fire run", robots: { index: false } };

async function Run({ params }: { params: PageProps<"/quickfire/[runId]">["params"] }) {
  const { runId } = await params;
  const [{ data }, viewer] = await Promise.all([
    getRun({ client: await api(), path: { run_id: runId } }),
    getViewer(),
  ]);
  // Not yours (or not a run at all): the same answer either way.
  if (!data) notFound();
  return <QuickFireRun key={data.id} initial={data} signedIn={viewer !== null} />;
}

/** T8 Quick Fire: a run in progress, then its results (a refresh resumes; the clock kept going). */
export default function QuickFireRunPage({ params }: PageProps<"/quickfire/[runId]">) {
  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-md flex-col gap-4 px-4 py-4">
      <header className="flex items-center gap-3">
        <Link
          href="/quickfire"
          aria-label="Leave the run"
          className="grid size-10 place-items-center rounded-sm text-fg-muted hover:bg-raised"
        >
          <X className="size-5" aria-hidden="true" />
        </Link>
        <p className="font-display text-heading-md font-extrabold tracking-tight text-fg">Quick Fire</p>
      </header>
      <main id="main" className="flex flex-1 flex-col gap-4">
        <Suspense fallback={<p className="text-body text-fg-muted">Dealing the cards…</p>}>
          <Run params={params} />
        </Suspense>
      </main>
    </div>
  );
}
