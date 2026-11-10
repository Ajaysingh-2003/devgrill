import type { ReactNode } from "react";

/** A plain, readable document page (the privacy notice and terms), marked as a draft. */
export function LegalPage({
  title,
  updated,
  children,
}: {
  title: string;
  updated: string;
  children: ReactNode;
}) {
  return (
    <article className="mx-auto flex max-w-[42rem] flex-col gap-6 px-4 py-12 text-body text-fg sm:px-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-heading-lg font-semibold tracking-tight text-fg">{title}</h1>
        <p className="text-label text-fg-muted">
          Draft for the local playtest, last changed {updated}. It is reviewed before DevGrill opens to the
          public.
        </p>
      </header>
      <div className="flex flex-col gap-6 leading-relaxed [&_h2]:text-heading-md [&_h2]:font-semibold [&_li]:ml-5 [&_li]:list-disc [&_section]:flex [&_section]:flex-col [&_section]:gap-2">
        {children}
      </div>
    </article>
  );
}
