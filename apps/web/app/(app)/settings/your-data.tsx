"use client";

import { Download, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useState, useTransition } from "react";
import { Button } from "@devgrill/ui/components/ui/button";
import { authClient } from "@/lib/auth-client";
import { deleteAccount, type DeleteRefused } from "./actions";

/** A destructive action in the danger colour, with text that passes contrast in both themes. */
const DANGER = "border-danger-text text-danger-text hover:bg-danger-subtle";

/** Settings > Your data: download everything, or delete the account (ADR 022). */
export function YourData({ handle }: { handle: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [refused, setRefused] = useState<DeleteRefused | null>(null);
  const [pending, start] = useTransition();
  const inputId = useId();
  const hintId = useId();

  function submit() {
    setRefused(null);
    start(async () => {
      // On success the action redirects home, signed out; it only returns a refusal.
      setRefused(await deleteAccount(typed));
    });
  }

  async function signInAgain() {
    await authClient.signOut();
    router.push(`/sign-in?next=${encodeURIComponent("/settings#your-data")}`);
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-1.5">
        <a
          href="/api/v1/me/export"
          download
          className="inline-flex h-9 w-fit items-center gap-1.5 rounded-sm border border-border-input px-3 text-label font-medium text-fg hover:bg-raised"
        >
          <Download className="size-4" aria-hidden="true" />
          Download my data
        </a>
        <p className="text-label text-fg-subtle">
          One JSON file: your profile, every drill you played with its timeline, your ratings, streak and case
          files.
        </p>
      </div>

      <div className="flex flex-col gap-2 border-t border-border pt-4">
        {open ? (
          <form
            className="flex flex-col gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              submit();
            }}
          >
            <p className="text-body text-fg">
              This deletes your profile, drill history, ratings, streak and recordings, and your sign-in. It
              can’t be undone.
            </p>
            <label htmlFor={inputId} className="text-label font-medium text-fg">
              Type your handle, <span className="font-mono">{handle}</span>, to confirm
            </label>
            <input
              id={inputId}
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              autoComplete="off"
              spellCheck={false}
              aria-describedby={refused ? hintId : undefined}
              aria-invalid={refused?.reason === "mismatch" || undefined}
              className="h-9 max-w-xs rounded-sm border border-border-input bg-sunken px-2.5 font-mono text-label text-fg"
            />
            {refused ? (
              <p id={hintId} role="alert" className="text-label text-danger-text">
                {refused.message}
              </p>
            ) : null}
            <div className="flex flex-wrap gap-2">
              {refused?.reason === "reauth" ? (
                <Button type="button" variant="outline" onClick={() => void signInAgain()}>
                  Sign in again
                </Button>
              ) : (
                <Button
                  type="submit"
                  variant="outline"
                  className={DANGER}
                  disabled={pending || typed.trim() !== handle}
                >
                  <Trash2 aria-hidden="true" />
                  {pending ? "Deleting…" : "Delete my account"}
                </Button>
              )}
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setOpen(false);
                  setTyped("");
                  setRefused(null);
                }}
              >
                Cancel
              </Button>
            </div>
          </form>
        ) : (
          <Button type="button" variant="outline" className={`w-fit ${DANGER}`} onClick={() => setOpen(true)}>
            <Trash2 aria-hidden="true" />
            Delete my account
          </Button>
        )}
      </div>
    </div>
  );
}
