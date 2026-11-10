import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage } from "@/components/legal-page";

export const metadata: Metadata = {
  title: "Privacy notice",
  description: "What DevGrill keeps about you, why, for how long, and how to get it or delete it.",
};

/**
 * Draft privacy notice (PLAN Phase 8): India's DPDP Act 2023 and GDPR basics. The retention
 * periods are the ones the daily job enforces (devgrill/infra/privacy.py, ADR 022): change
 * them there and here together.
 */
export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy notice" updated="10 November 2026">
      <section>
        <h2>In short</h2>
        <p>
          DevGrill keeps what it needs to run your drills and show your progress. Nothing is sold, there are
          no ads and no trackers. You can download everything or delete your account at any time from{" "}
          <Link href="/settings#your-data" className="text-brand-text underline underline-offset-2">
            Settings
          </Link>
          .
        </p>
      </section>

      <section>
        <h2>What we keep</h2>
        <ul>
          <li>
            <strong>Your GitHub sign-in:</strong> your name, GitHub login, email and avatar, as GitHub gives
            them. Nothing else from your GitHub account, and never your repositories.
          </li>
          <li>
            <strong>What you do in a drill:</strong> the commands you type in the practice terminal, the files
            you change, what you write to your teammates and in your write-up, and the timeline of the
            incident. It is how a drill is scored and how its debrief shows you what happened.
          </li>
          <li>
            <strong>Your progress:</strong> ratings, streak, case file answers and your settings.
          </li>
          <li>
            <strong>Without an account:</strong> a guest&apos;s drills are kept against a random token in a
            cookie, not against a person.
          </li>
          <li>
            <strong>To keep the service safe:</strong> request limits keep your IP address for up to an hour.
            Server logs keep request ids, not what you typed.
          </li>
        </ul>
      </section>

      <section>
        <h2>Why</h2>
        <p>
          To run the drills you start, score them, show your progress, send the daily email if you turn it on,
          and stop abuse. Your consent, given when you sign in and start a drill, is the basis for this; you
          can withdraw it by deleting your account.
        </p>
      </section>

      <section>
        <h2>Who else sees it</h2>
        <ul>
          <li>
            <strong>OpenAI</strong> reads your write-ups and drill timeline when you ask for an AI review or
            the coach&apos;s notes, to write them. Under OpenAI&apos;s API terms, it isn&apos;t used to train
            their models.
          </li>
          <li>
            <strong>GitHub</strong> handles signing in.
          </li>
          <li>
            Your profile is public only if you turn that on. Ratings and history are private by default.
          </li>
        </ul>
      </section>

      <section>
        <h2>How long</h2>
        <ul>
          <li>Your account and progress: until you delete them.</li>
          <li>A guest&apos;s drills: 30 days.</li>
          <li>Terminal recordings: 90 days.</li>
          <li>The timeline of each drill: 13 months; your score and debrief stay.</li>
          <li>Records of AI use (no content, for cost limits): 13 months.</li>
          <li>Records of emails sent: 90 days.</li>
          <li>AI debugging traces, when on: 30 days.</li>
        </ul>
      </section>

      <section>
        <h2>Your rights</h2>
        <ul>
          <li>
            <strong>Get a copy:</strong> Settings, &ldquo;Download my data&rdquo; gives you everything, in one
            file.
          </li>
          <li>
            <strong>Correct it:</strong> change your profile and settings any time.
          </li>
          <li>
            <strong>Delete it:</strong> Settings, &ldquo;Delete my account&rdquo; removes it all at once,
            including your sign-in and recordings.
          </li>
          <li>
            <strong>Complain:</strong> write to the person running your playtest. A contact address and a
            grievance officer are named before the public launch.
          </li>
        </ul>
      </section>

      <section>
        <h2>Where</h2>
        <p>
          During the playtest, everything is stored on the DevGrill machine you play on, in India. DevGrill is
          for people aged 18 and over.
        </p>
      </section>

      <section>
        <h2>Cookies</h2>
        <p>
          Only the ones that make the site work: your sign-in session, a guest token if you play without an
          account, and your theme. No analytics or advertising cookies.
        </p>
      </section>
    </LegalPage>
  );
}
