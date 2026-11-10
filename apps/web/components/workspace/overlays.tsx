"use client";

import { CircleCheck, Clock, Compass, Copy, Lightbulb, LoaderCircle, RotateCcw, WifiOff } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { BootSequence, type BootStep } from "@devgrill/ui/components/devgrill/boot-sequence";
import { ProbeTable, type Probe } from "@devgrill/ui/components/devgrill/probe-table";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@devgrill/ui/components/ui/dialog";
import { useAction, useIncident, useSource, useTelemetry } from "./context";
import { ENDED, type IncidentSnapshot } from "./model";

// ------------------------------------------------------------------------------- boot

const BOOT: { id: string; label: string; detail?: string }[] = [
  { id: "sandbox", label: "Setting up your practice system", detail: "a private network, just for you" },
  { id: "services", label: "Starting the system", detail: "api, worker, Postgres, the cache, Toxiproxy" },
  { id: "source", label: "Cloning the source", detail: "with its git history" },
  { id: "history", label: "Shipping the latest deploys" },
  { id: "traffic", label: "Starting traffic" },
];

function isResetting({ events, boot, state }: IncidentSnapshot): boolean {
  return (
    state !== "provisioning" &&
    boot.length < BOOT.length &&
    events.some((e) => e.type === "sandbox" && e.payload.action === "reset" && e.payload.status === "started")
  );
}

/** True while the boot or ended overlay covers the workspace (which is then inert). */
export function useOverlayShown(): boolean {
  const incident = useIncident();
  return incident.state === "provisioning" || ENDED.has(incident.state) || isResetting(incident);
}

/** Real progress from the workflow's boot events; never a fake progress bar. */
export function BootOverlay() {
  const incident = useIncident();
  const { state, boot } = incident;
  const resetting = isResetting(incident);
  if (state !== "provisioning" && !resetting) return null;
  const lastSeen = BOOT.reduce((n, step, i) => (boot.includes(step.id) ? i : n), -1);
  const steps: BootStep[] = BOOT.map((step, i) => ({
    ...step,
    state:
      i < lastSeen ? "done" : i === lastSeen ? "active" : i === 0 && lastSeen === -1 ? "active" : "pending",
  }));
  return (
    <div className="absolute inset-0 z-30 grid place-items-center bg-canvas/95 px-6">
      <div className="w-full max-w-md rounded-md border border-border bg-surface p-6 shadow-lg">
        <BootSequence steps={steps} title={resetting ? "Starting over" : "Getting your drill ready"} />
        <p className="text-caption text-fg-muted">
          Usually under 30 seconds. The clock starts when you are paged.
        </p>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------------ ended

const ENDINGS: Record<string, { title: string; body: string }> = {
  resolved: { title: "Fixed", body: "Every check passed. Your results are ready." },
  expired: {
    title: "Time's up",
    body: "This run reached its time limit, so your practice system shut down.",
  },
  abandoned: { title: "You left this drill", body: "Your practice system has shut down." },
  failed: {
    title: "Your practice system stopped working",
    body: "Something on our side went wrong, not your fix.",
  },
  // Over a resource limit: the body is the worker's reason, which names the limit.
  limited: { title: "Your practice system was stopped", body: "" },
};

export function EndedOverlay({ briefingHref }: { briefingHref: string }) {
  const { info } = useSource();
  const { state, endedReason } = useIncident();
  const [copied, setCopied] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const ended = ENDED.has(state);
  // The workspace behind goes inert, so focus moves to what replaced it.
  useEffect(() => {
    if (ended) heading.current?.focus();
  }, [ended]);
  if (!ended) return null;
  // A resource limit (disk) stopped it: the worker's reason says what, in the player's words.
  const limited = state === "failed" && /MB limit/.test(endedReason ?? "");
  const ending = ENDINGS[limited ? "limited" : state] ?? ENDINGS.failed!;
  const body =
    state === "expired" && endedReason === "idle timeout"
      ? "Nothing happened for a while, so your practice system shut down to save resources."
      : limited
        ? `${endedReason}.`
        : ending.body;
  return (
    <div className="absolute inset-0 z-30 grid place-items-center bg-canvas/95 px-6">
      <section
        aria-labelledby="ended-title"
        className="w-full max-w-md rounded-md border border-border bg-surface p-6 shadow-lg"
      >
        <h2
          id="ended-title"
          ref={heading}
          tabIndex={-1}
          className="text-heading-lg font-semibold text-fg focus:outline-none"
        >
          {ending.title}
        </h2>
        <p className="mt-2 text-body text-fg-muted">{body}</p>
        <div className="mt-5 flex flex-wrap gap-2">
          {state === "resolved" ? (
            <Link
              href={`/incident/${info.attempt.id}/debrief`}
              className="inline-flex h-10 items-center rounded-sm bg-brand px-4 text-body font-semibold text-on-brand hover:bg-brand-hover"
            >
              See your results
            </Link>
          ) : (
            <>
              <Link
                href={briefingHref}
                className="inline-flex h-10 items-center gap-1.5 rounded-sm bg-brand px-4 text-body font-semibold text-on-brand hover:bg-brand-hover"
              >
                <RotateCcw className="size-4" aria-hidden="true" />
                Back to the briefing
              </Link>
              {state !== "failed" ? (
                <Link
                  href={`/incident/${info.attempt.id}/debrief`}
                  className="inline-flex h-10 items-center rounded-sm border border-border-input px-4 text-body font-medium text-fg hover:bg-raised"
                >
                  See what happened
                </Link>
              ) : null}
            </>
          )}
          {state === "failed" ? (
            <button
              type="button"
              onClick={async () => {
                // Support details, pasted into a bug report: internal names on purpose.
                const details = `attempt ${info.attempt.id}\nscenario ${info.attempt.scenario_slug}\nreason ${endedReason ?? "unknown"}\nat ${new Date().toISOString()}`; // copy-ok
                try {
                  await navigator.clipboard.writeText(details);
                  setCopied(true);
                } catch {
                  setCopied(false);
                }
              }}
              className="inline-flex h-10 items-center gap-1.5 rounded-sm border border-border-input px-4 text-body font-medium text-fg hover:bg-raised"
            >
              <Copy className="size-4" aria-hidden="true" />
              {copied ? "Details copied" : "Copy details for a report"}
            </button>
          ) : null}
        </div>
      </section>
    </div>
  );
}

// ----------------------------------------------------------------------------- banners

function useNow(everyMs: number) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), everyMs);
    return () => clearInterval(id);
  }, [everyMs]);
  return now;
}

/** T-5 and T-1 minute warnings, with Extend while the plan allows it. */
export function ExpiryBanner() {
  const { actions, info } = useSource();
  const { expiresAt, state, extendsLeft } = useIncident();
  const now = useNow(5000);
  const extend = useAction(actions.extend);
  if (!expiresAt || ENDED.has(state) || state === "provisioning") return null;
  const left = expiresAt - now;
  if (left > 5 * 60_000) return null;
  const minutes = Math.max(0, Math.ceil(left / 60_000));
  return (
    <div
      role="status"
      className="flex items-center gap-3 border-b border-warning-text/30 bg-warning-subtle px-4 py-2 text-body text-warning-text"
    >
      <Clock className="size-4 shrink-0" aria-hidden="true" />
      <span>
        {minutes <= 1 ? "Less than a minute left" : `${minutes} minutes left`} before your practice system
        shuts down.
      </span>
      {extendsLeft > 0 && info.extend_minutes > 0 ? (
        <button
          type="button"
          onClick={() => void extend.run()}
          disabled={extend.busy}
          className="ml-auto inline-flex h-8 items-center rounded-sm bg-brand px-3 text-label font-semibold text-on-brand hover:bg-brand-hover disabled:opacity-60"
        >
          {extend.busy ? "Extending…" : `Extend by ${info.extend_minutes} min`}
        </button>
      ) : (
        <span className="ml-auto text-caption">No extensions left on your plan.</span>
      )}
      {extend.error ? <span className="text-caption">{extend.error}</span> : null}
    </div>
  );
}

/**
 * A minute before the idle timeout (WCAG 2.2.1): any key, click or scroll keeps the sandbox,
 * and the banner goes away.
 */
export function IdleBanner({ lastTouch }: { lastTouch: number }) {
  const { info } = useSource();
  const { state } = useIncident();
  const now = useNow(5000);
  const idleMs = info.idle_minutes * 60_000;
  if (!idleMs || ENDED.has(state) || state === "provisioning") return null;
  if (now < lastTouch + idleMs - 60_000) return null;
  return (
    <div
      role="status"
      className="flex items-center gap-3 border-b border-warning-text/30 bg-warning-subtle px-4 py-2 text-body text-warning-text"
    >
      <Clock className="size-4 shrink-0" aria-hidden="true" />
      <span>
        Still there? Your practice system shuts down after {info.idle_minutes} minutes without activity. Press
        any key or click anywhere to keep it.
      </span>
    </div>
  );
}

/** Losing the network never blanks the panels: they keep their data and say so. */
export function NetworkBanner() {
  const { eventsDownSince } = useIncident();
  const { downSince } = useTelemetry();
  const [online, setOnline] = useState(true);
  const now = useNow(1000);
  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);
  // Only after 3 s of reconnecting: a blip isn't worth a banner.
  const since = [eventsDownSince, downSince].filter((t): t is number => t !== null);
  const stale = since.length > 0 && now - Math.min(...since) > 3000;
  if (online && !stale) return null;
  return (
    <div
      role="status"
      className="flex items-center gap-2 border-b border-border bg-raised px-4 py-2 text-body text-fg"
    >
      <WifiOff className="size-4 shrink-0 text-warning-text" aria-hidden="true" />
      {online
        ? "Reconnecting… your practice system keeps running meanwhile."
        : "You're offline. Your practice system keeps running; we'll reconnect when you're back."}
    </div>
  );
}

// ------------------------------------------------------------------------------ verify

/**
 * A verify run, live (ADR 015): every probe queued, then running, then passed or failed, from
 * the run's progress events. `previousRun` is the run already on screen when this one was
 * asked for, so a reopened dialog never shows the last verdict as if it were new.
 */
export function VerifyDialog({
  open,
  onOpenChange,
  previousRun,
  error: requestError,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  previousRun: string | null;
  error: string | null;
}) {
  const { info } = useSource();
  const incident = useIncident();
  const verify = incident.verify && incident.verify.runId !== previousRun ? incident.verify : null;
  const probes: Probe[] = (verify?.probes ?? []).map((p) => ({
    key: p.key,
    name: p.title,
    how: p.detail ?? "",
    target: "",
    outcome:
      p.status === "passed"
        ? "pass"
        : p.status === "failed"
          ? "fail"
          : p.status === "running"
            ? "running"
            : p.status === "skipped"
              ? "skipped"
              : "queued",
  }));
  const done = verify?.done ?? false;
  const passed = done && verify?.passed === true && !verify.error;
  const total = verify?.probes.length ?? 0;
  const finished = verify?.probes.filter((p) => p.status === "passed" || p.status === "failed").length ?? 0;
  const running = verify?.probes.find((p) => p.status === "running");
  const title = !verify
    ? "Starting the check"
    : !done
      ? "Checking your fix"
      : verify.error
        ? "The check couldn't finish"
        : passed
          ? "Your fix works"
          : "Not fixed yet";
  const description = !done
    ? "Replaying real traffic, then testing the fix: a cold cache, failures, correctness checks. Two to four minutes; the clock is paused meanwhile."
    : verify?.error
      ? `${verify.error} Your practice system is back as it was; check again when you're ready.`
      : passed
        ? "Your fix held up under real traffic and every check. The drill is done."
        : "Some checks failed. Your practice system is still running: keep going and check again.";
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent instant className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        {requestError ? <p className="text-body text-danger-text">{requestError}</p> : null}
        {/* One polite line for progress; the table below is read on demand, not announced. */}
        <p className="flex items-center gap-2 text-body text-fg-muted" role="status">
          {!done ? (
            <>
              <LoaderCircle className="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
              {running
                ? `Checking ${running.title} (${Math.min(finished + 1, total)} of ${total})`
                : verify
                  ? `${finished} of ${total} checks done`
                  : "Starting the check…"}
            </>
          ) : (
            `${probes.filter((p) => p.outcome === "pass").length} of ${total} checks passed.`
          )}
        </p>
        {probes.length ? <ProbeTable probes={probes} caption="Checks" /> : null}
        {done && !verify?.error ? (
          passed ? (
            <Link
              href={`/incident/${info.attempt.id}/debrief`}
              className="inline-flex h-10 items-center gap-1.5 self-start rounded-sm bg-brand px-4 text-body font-semibold text-on-brand"
            >
              <CircleCheck className="size-4" aria-hidden="true" />
              See your results
            </Link>
          ) : null
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------- hints

export function HintsDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { actions, info } = useSource();
  const { hints, events } = useIncident();
  const take = useAction(actions.hint);
  const ask = useAction(actions.nudge);
  const next = hints.length + 1;
  const guided = info.attempt.mode === "guided" || info.attempt.mode === "tutorial";
  const nudges = events.filter((e) => e.type === "nudge");
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent instant className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Hints</DialogTitle>
          <DialogDescription>
            Each one is more direct than the last. Hints are part of your score, so take them when they save
            you time.
          </DialogDescription>
        </DialogHeader>
        <ol className="flex flex-col gap-3" aria-live="polite">
          {hints.map((h) => (
            <li key={h.tier} className="rounded-sm border border-border bg-raised p-3">
              <p className="text-caption font-semibold text-brand-text">Hint {h.tier}</p>
              <p className="mt-1 text-body text-fg">{h.text}</p>
            </li>
          ))}
        </ol>
        {next <= info.hints_total ? (
          <button
            type="button"
            onClick={() => void take.run()}
            disabled={take.busy}
            className="inline-flex h-10 items-center gap-1.5 self-start rounded-sm border border-border-input px-4 text-body font-medium text-fg hover:bg-raised disabled:opacity-60"
          >
            <Lightbulb className="size-4" aria-hidden="true" />
            {take.busy ? "Revealing…" : `Reveal hint ${next} of ${info.hints_total}`}
          </button>
        ) : (
          <p className="text-body text-fg-muted">
            {info.hints_total ? "That's every hint for this drill." : "This drill has no hints."}
          </p>
        )}
        {take.error ? <p className="text-body text-danger-text">{take.error}</p> : null}
        {guided ? (
          <section aria-labelledby="nudges-title" className="flex flex-col gap-3 border-t border-border pt-4">
            <h3 id="nudges-title" className="text-label font-semibold text-fg">
              Nudges
            </h3>
            <p className="text-body text-fg-muted">
              A nudge points at your next step from what you&apos;ve tried so far, without the answer. Nudges
              don&apos;t cost score.
            </p>
            {/* Always rendered: a live region must exist before the first nudge lands. */}
            <ol aria-live="polite" aria-label="Nudges so far" className="flex flex-col gap-2 empty:hidden">
              {nudges.map((n) => (
                <li key={n.id} className="rounded-sm border border-border p-3 text-body text-fg">
                  {String(n.payload.text)}
                </li>
              ))}
            </ol>
            <button
              type="button"
              onClick={() => void ask.run()}
              disabled={ask.busy}
              className="inline-flex h-10 items-center gap-1.5 self-start rounded-sm border border-border-input px-4 text-body font-medium text-fg hover:bg-raised disabled:opacity-60"
            >
              <Compass className="size-4" aria-hidden="true" />
              {ask.busy ? "Thinking…" : "Get a nudge"}
            </button>
            {ask.error ? (
              <p role="status" className="text-body text-fg-muted">
                {ask.error}
              </p>
            ) : null}
          </section>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
