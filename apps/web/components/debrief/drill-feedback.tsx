"use client";

import { getDrillFeedback, saveDrillFeedback, type DrillFeedbackIn } from "@devgrill/api-client";
import { useEffect, useId, useState } from "react";
import { browserApi, call } from "@/lib/browser-api";

type Key = "story_clear" | "clues_fair" | "check_fair";

/** The playtest's three questions, in the player's words (PLAN §7's content checklist). */
const QUESTIONS: { key: Key; text: string }[] = [
  { key: "story_clear", text: "Was it clear what was going on and what you were asked to do?" },
  { key: "clues_fair", text: "Could the evidence lead you to the cause?" },
  { key: "check_fair", text: "Did the final check judge your fix fairly?" },
];
const SCALE = [1, 2, 3, 4, 5] as const;

/** "How was this drill?": three 1-5 answers and a note, saved per attempt (Phase 8). */
export function DrillFeedback({ attemptId }: { attemptId: string }) {
  const [scores, setScores] = useState<Partial<Record<Key, number>>>({});
  const [note, setNote] = useState("");
  const [state, setState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const noteId = useId();

  // An answer given earlier is shown, to change.
  useEffect(() => {
    let live = true;
    void getDrillFeedback({ client: browserApi(), path: { attempt_id: attemptId } }).then(({ data }) => {
      if (!live || !data) return;
      setScores({ story_clear: data.story_clear, clues_fair: data.clues_fair, check_fair: data.check_fair });
      setNote(data.note ?? "");
      setState("saved");
    });
    return () => {
      live = false;
    };
  }, [attemptId]);

  const ready = QUESTIONS.every((q) => scores[q.key]);

  async function save() {
    setState("saving");
    try {
      await call(
        saveDrillFeedback({
          client: browserApi(),
          path: { attempt_id: attemptId },
          body: { ...(scores as Pick<DrillFeedbackIn, Key>), note: note.trim() || null },
        }),
      );
      setState("saved");
    } catch {
      setState("error");
    }
  }

  return (
    <section aria-labelledby="feedback-title" className="flex flex-col gap-3 border-t border-border pt-4">
      <h2 id="feedback-title" className="text-body font-semibold text-fg">
        How was this drill?
      </h2>
      <form
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (ready) void save();
        }}
      >
        {QUESTIONS.map((q) => (
          <fieldset key={q.key} className="flex flex-col gap-1.5">
            <legend className="pb-1 text-label text-fg">{q.text}</legend>
            <div className="flex items-center gap-1">
              <span className="text-caption text-fg-subtle" aria-hidden="true">
                No
              </span>
              {SCALE.map((n) => (
                <label
                  key={n}
                  className="grid size-8 cursor-pointer place-items-center rounded-sm border border-border text-label text-fg hover:bg-raised has-[:checked]:border-brand has-[:checked]:bg-brand-subtle has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-focus-ring"
                >
                  <input
                    type="radio"
                    name={q.key}
                    value={n}
                    checked={scores[q.key] === n}
                    onChange={() => {
                      setScores((s) => ({ ...s, [q.key]: n }));
                      setState("idle");
                    }}
                    className="sr-only"
                  />
                  <span aria-hidden="true">{n}</span>
                  <span className="sr-only">
                    {n} of 5{n === 1 ? ", not at all" : n === 5 ? ", completely" : ""}
                  </span>
                </label>
              ))}
              <span className="text-caption text-fg-subtle" aria-hidden="true">
                Yes
              </span>
            </div>
          </fieldset>
        ))}
        <div className="flex flex-col gap-1">
          <label htmlFor={noteId} className="text-label text-fg">
            Anything confusing or unfair? (optional)
          </label>
          <textarea
            id={noteId}
            rows={3}
            maxLength={2000}
            value={note}
            onChange={(e) => {
              setNote(e.target.value);
              setState("idle");
            }}
            className="rounded-sm border border-border-input bg-sunken px-2.5 py-2 text-label text-fg"
          />
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="submit"
            disabled={!ready || state === "saving"}
            className="inline-flex h-9 items-center rounded-sm border border-border-input px-3 text-label font-medium text-fg hover:bg-raised disabled:opacity-60"
          >
            {state === "saving" ? "Sending…" : state === "saved" ? "Update" : "Send"}
          </button>
          <p role="status" className="text-label text-fg-muted">
            {state === "saved"
              ? "Thanks. It helps make this drill fairer."
              : state === "error"
                ? "That didn’t send. Try again."
                : ""}
          </p>
        </div>
      </form>
    </section>
  );
}
