"use client";

import { outagePage, outageShown, type OutagePageOut } from "@devgrill/api-client";
import { Siren, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { browserApi } from "@/lib/browser-api";
import { outageDate } from "@/lib/real-outages";

/** Never interrupt these (A5): onboarding, and the admin console's own layout doesn't mount it. */
const QUIET_PATHS = ["/onboarding"];

/**
 * A real outage (9D, ADR 027), on a day the player can't predict: the company, the date and
 * what users saw, never the cause. Pro starts the drill; free players get an upgrade link
 * instead. Asked once per page load; the API decides whether one is due today and records the
 * showing, so closing it is fine: another one comes on another day.
 */
export function RealOutageModal() {
  const pathname = usePathname();
  const dialog = useRef<HTMLDialogElement>(null);
  const [outage, setOutage] = useState<OutagePageOut | null>(null);

  useEffect(() => {
    if (QUIET_PATHS.some((p) => pathname.startsWith(p))) return;
    let live = true;
    void outagePage({ client: browserApi() }).then(({ data }) => {
      if (live && data?.outage) setOutage(data.outage);
    });
    return () => {
      live = false;
    };
    // Once per page load, not on every navigation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!outage) return;
    dialog.current?.showModal();
    void outageShown({ client: browserApi(), path: { slug: outage.slug } });
  }, [outage]);

  if (!outage) return null;
  const close = () => dialog.current?.close();
  return (
    <dialog
      ref={dialog}
      aria-labelledby="real-outage-name"
      aria-describedby="real-outage-symptom"
      className="m-auto w-[min(32rem,calc(100vw-2rem))] overflow-hidden rounded-lg border border-border-strong bg-surface p-0 text-fg shadow-float backdrop:bg-overlay"
    >
      <div className="flex items-center gap-2 border-b border-border bg-danger-subtle px-5 py-3">
        <Siren className="size-4 text-danger-text" aria-hidden="true" />
        <p className="flex-1 text-label font-semibold text-danger-text">A real outage</p>
        <button
          type="button"
          onClick={close}
          aria-label="Close"
          className="grid size-8 place-items-center rounded-sm text-danger-text hover:bg-raised"
        >
          <X className="size-4" aria-hidden="true" />
        </button>
      </div>
      <div className="flex flex-col gap-4 p-5">
        <div className="flex flex-col gap-1">
          <h2 id="real-outage-name" className="font-serif text-display-lg text-fg">
            {outage.name}
          </h2>
          <p className="text-label text-fg-muted">{outageDate(outage.occurred_on)}</p>
        </div>
        <p id="real-outage-symptom" className="text-body-lg text-fg">
          {outage.symptom}
        </p>
        <p className="text-body text-fg-muted">
          We rebuilt it on ShopKart. Can you find out why, and fix it?
        </p>
        {outage.playable ? (
          <Link
            href={`/drills/${outage.track_slug}/${outage.slug}`}
            onClick={close}
            className="inline-flex h-11 items-center justify-center rounded-sm bg-brand px-5 text-body font-semibold text-on-brand hover:bg-brand-hover"
          >
            Start the drill
          </Link>
        ) : (
          <div className="flex flex-col gap-2">
            <p className="text-label text-fg-muted">Real outages are part of Pro.</p>
            <Link
              href="/plans"
              onClick={close}
              className="inline-flex h-11 items-center justify-center rounded-sm bg-brand px-5 text-body font-semibold text-on-brand hover:bg-brand-hover"
            >
              Upgrade to play
            </Link>
          </div>
        )}
        <p className="text-caption text-fg-subtle">{outage.disclaimer}</p>
      </div>
    </dialog>
  );
}
