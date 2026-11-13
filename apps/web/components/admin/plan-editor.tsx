"use client";

import { adminGrantMany, adminSetPlan, type PlanGrantIn } from "@devgrill/api-client";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";
import { ProblemError, browserApi, call } from "@/lib/browser-api";

const FIELD = "h-8 rounded-sm border border-border-input bg-surface px-2 text-label text-fg";
const BUTTON =
  "h-8 rounded-sm border border-border-input px-3 text-label font-medium text-fg hover:bg-raised disabled:opacity-50";

/** Today in India, as YYYY-MM-DD (grants run through their last day, India time). */
function istToday(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date());
}

function useGrant(initial: PlanGrantIn["plan"] = "pro") {
  const [plan, setPlan] = useState<PlanGrantIn["plan"]>(initial);
  const [until, setUntil] = useState("");
  const [note, setNote] = useState("");
  const body = (): PlanGrantIn => ({
    plan,
    until: plan === "pro" && until ? until : null,
    note: note.trim(),
  });
  return { plan, setPlan, until, setUntil, note, setNote, body, ready: note.trim().length > 0 };
}

function GrantFields({ grant }: { grant: ReturnType<typeof useGrant> }) {
  return (
    <>
      <label className="flex flex-col gap-1 text-caption text-fg-muted">
        Plan
        <select
          value={grant.plan}
          onChange={(e) => grant.setPlan(e.target.value as PlanGrantIn["plan"])}
          className={FIELD}
        >
          <option value="pro">Pro</option>
          <option value="free">Free (take Pro away)</option>
        </select>
      </label>
      {grant.plan === "pro" ? (
        <label className="flex flex-col gap-1 text-caption text-fg-muted">
          Last day (empty: no end)
          <input
            type="date"
            min={istToday()}
            value={grant.until}
            onChange={(e) => grant.setUntil(e.target.value)}
            className={FIELD}
          />
        </label>
      ) : null}
      <label className="flex flex-col gap-1 text-caption text-fg-muted">
        Why (in the audit log)
        <input
          value={grant.note}
          maxLength={200}
          required
          placeholder="Playtest group 1"
          onChange={(e) => grant.setNote(e.target.value)}
          className={`${FIELD} w-48`}
        />
      </label>
    </>
  );
}

/** One user's plan: grant Pro (until a day, or for good) or take it away. Audited. */
export function PlanEditor({ userId, handle, plan }: { userId: string; handle: string; plan: string }) {
  const router = useRouter();
  // Offer the change that makes sense: Pro for someone on free, free for someone on Pro.
  const grant = useGrant(plan === "free" ? "pro" : "free");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const legend = useId();

  async function save() {
    setBusy(true);
    setMessage("");
    try {
      const out = await call(
        adminSetPlan({ client: browserApi(), path: { user_id: userId }, body: grant.body() }),
      );
      setMessage(`Now on ${out.plan}.`);
      router.refresh();
    } catch (err) {
      setMessage(err instanceof ProblemError ? err.message : "That didn't work. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <fieldset aria-labelledby={legend} className="flex flex-wrap items-end gap-2">
      <legend id={legend} className="sr-only">
        Plan for {handle}
      </legend>
      <GrantFields grant={grant} />
      <button type="button" disabled={!grant.ready || busy} onClick={() => void save()} className={BUTTON}>
        Save plan
      </button>
      <span role="status" className="text-caption text-fg-muted">
        {message}
      </span>
    </fieldset>
  );
}

/** The same grant for a group of handles at once (a playtest group, at most 50). */
export function GrantMany() {
  const router = useRouter();
  const grant = useGrant();
  const [handles, setHandles] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const list = handles
    .split(/[\s,]+/)
    .map((h) => h.replace(/^@/, "").trim())
    .filter(Boolean);

  async function save() {
    setBusy(true);
    setMessage("");
    try {
      const out = await call(
        adminGrantMany({ client: browserApi(), body: { ...grant.body(), handles: list } }),
      );
      const done = out.granted.length ? `Saved for ${out.granted.join(", ")}.` : "Nobody was changed.";
      const missing = out.unknown.length
        ? ` Not signed in yet, so not changed: ${out.unknown.join(", ")}.`
        : "";
      setMessage(done + missing);
      router.refresh();
    } catch (err) {
      setMessage(err instanceof ProblemError ? err.message : "That didn't work. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
      className="flex flex-col gap-3 rounded-md border border-border bg-surface p-4"
    >
      <label className="flex flex-col gap-1 text-label text-fg-muted">
        GitHub handles, separated by spaces, commas or new lines (50 at most)
        <textarea
          rows={3}
          value={handles}
          onChange={(e) => setHandles(e.target.value)}
          spellCheck={false}
          autoComplete="off"
          className="rounded-sm border border-border-input bg-surface px-2 py-1.5 font-mono text-mono text-fg"
        />
      </label>
      <div className="flex flex-wrap items-end gap-2">
        <GrantFields grant={grant} />
        <button
          type="submit"
          disabled={!grant.ready || busy || list.length === 0 || list.length > 50}
          className={BUTTON}
        >
          Save for {list.length} {list.length === 1 ? "handle" : "handles"}
        </button>
      </div>
      <p role="status" className="text-label text-fg-muted">
        {message}
      </p>
    </form>
  );
}
