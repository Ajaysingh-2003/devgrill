"use server";

import { getMe, patchMe, setLeave, type Prefs, type PrefsPatch } from "@devgrill/api-client";
import { APIError } from "better-auth/api";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { ApiError, api, unwrap } from "@/lib/api";
import { auth } from "@/lib/auth";

/** Show or hide the public profile (/u/handle). */
export async function saveVisibility(isPublic: boolean): Promise<boolean> {
  const me = await unwrap(patchMe({ client: await api(), body: { is_public: isPublic } }));
  return me.is_public;
}

/** Save preference changes to the profile (merged server-side; omitted keys are kept). */
export async function savePrefs(patch: PrefsPatch): Promise<Prefs> {
  const me = await unwrap(patchMe({ client: await api(), body: { prefs: patch } }));
  return me.prefs;
}

/** Replace the on-call leave booked from today on; returns what is booked now. */
export async function saveLeave(days: string[]): Promise<string[]> {
  try {
    return (await unwrap(setLeave({ client: await api(), body: { days } }))).days;
  } catch (err) {
    // Server actions lose error classes on the way to the client: send the API's own words.
    throw new Error(err instanceof ApiError ? err.message : "Couldn’t save that. Try again.");
  }
}

export type DeleteRefused = { reason: "mismatch" | "reauth" | "failed"; message: string };

/**
 * Delete the account (ADR 022): DevGrill's data, then the sign-in. Better Auth refuses unless
 * the player signed in within the last day, so a borrowed, long-open session can't do it.
 * On success the player lands on the home page, signed out.
 */
export async function deleteAccount(typed: string): Promise<DeleteRefused> {
  const me = await unwrap(getMe({ client: await api() }));
  if (typed.trim() !== me.handle) {
    return { reason: "mismatch", message: `Type ${me.handle} to confirm.` };
  }
  try {
    await auth.api.deleteUser({ headers: await headers(), body: {} });
  } catch (err) {
    const code = err instanceof APIError ? (err.body as { code?: string } | undefined)?.code : undefined;
    if (code === "SESSION_EXPIRED") {
      return { reason: "reauth", message: "For your safety, sign in again first, then delete." };
    }
    return {
      reason: "failed",
      message:
        err instanceof APIError && err.message
          ? err.message
          : "Your account couldn’t be deleted. Nothing was removed; try again.",
    };
  }
  redirect("/?account=deleted");
}
