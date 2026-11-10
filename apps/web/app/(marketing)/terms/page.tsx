import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage } from "@/components/legal-page";

export const metadata: Metadata = {
  title: "Terms",
  description: "The rules for using DevGrill and its practice systems.",
};

/** Draft terms of use (PLAN Phase 8), published with hosting after review. */
export default function TermsPage() {
  return (
    <LegalPage title="Terms" updated="10 November 2026">
      <section>
        <h2>What DevGrill is</h2>
        <p>
          A place to practise being on call: each drill gives you a small broken system of your own, for a
          limited time, to investigate and fix. It is practice, not a real service, and scores are a guide,
          not a certificate.
        </p>
      </section>

      <section>
        <h2>Your practice system</h2>
        <ul>
          <li>It is yours alone while it runs, and it is deleted when the drill ends.</li>
          <li>
            It has limits on CPU, memory, disk and processes, and no way out to the internet. Going over a
            limit stops it, and the drill ends.
          </li>
          <li>
            Don&apos;t try to break out of it, reach other players&apos; systems or DevGrill itself, or use it
            to attack anything. That ends your session and can close your account.
          </li>
        </ul>
      </section>

      <section>
        <h2>What you write</h2>
        <p>
          Your fixes, notes and write-ups stay yours. You let DevGrill store them to score and show your
          drills, and, with names removed, use how people solved a drill to improve its feedback (a new way to
          fix it, for example).
        </p>
      </section>

      <section>
        <h2>AI feedback</h2>
        <p>
          Reviews and the coach are written by an AI model. They can be wrong: the checks that score a drill
          run on the system itself, not on what the AI says.
        </p>
      </section>

      <section>
        <h2>Your account</h2>
        <p>
          You sign in with GitHub and must be 18 or over. You can delete your account at any time from{" "}
          <Link href="/settings#your-data" className="text-brand-text underline underline-offset-2">
            Settings
          </Link>
          ; the{" "}
          <Link href="/privacy" className="text-brand-text underline underline-offset-2">
            privacy notice
          </Link>{" "}
          says what is kept and for how long.
        </p>
      </section>

      <section>
        <h2>No guarantees</h2>
        <p>
          The playtest runs on one machine and may be slow, change or stop without notice. DevGrill is
          provided as it is, without warranties, as far as the law allows.
        </p>
      </section>
    </LegalPage>
  );
}
