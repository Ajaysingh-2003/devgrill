/**
 * What changed, for playtesters (the /changelog page). Newest first; written for players, in
 * their words (docs/design/voice.md). Add an entry with every build a playtester will see.
 */
export type Release = { date: string; title: string; changes: string[] };

export const CHANGELOG: Release[] = [
  {
    date: "2026-11-11",
    title: "The first playtest build",
    changes: [
      "20 drills across ShopKart and Ledger, each with a case file to read first.",
      "After a drill, three quick questions on your results: was it clear, were the clues fair, did the check judge your fix fairly. Every answer is read.",
      "Settings, Your data: download everything DevGrill keeps about you, or delete your account.",
      "Your practice system is locked down harder: no way out to the internet, and limits on CPU, memory, disk and processes. If your code fills the disk, the drill stops and says why.",
      "The privacy notice and terms are up, as drafts for the playtest.",
    ],
  },
];
