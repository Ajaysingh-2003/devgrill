/**
 * What changed, for playtesters (the /changelog page). Newest first; written for players, in
 * their words (docs/design/voice.md). Add an entry with every build a playtester will see.
 */
export type Release = { date: string; title: string; changes: string[] };

export const CHANGELOG: Release[] = [
  {
    date: "2026-12-07",
    title: "Three more real outages",
    changes: [
      "Three more real outages can turn up now, one on a payments system. If you've fixed one, the next comes on another day.",
    ],
  },
  {
    date: "2026-11-15",
    title: "Real outages",
    changes: [
      "Some days, a real outage turns up: a famous incident a real company wrote about publicly, rebuilt on ShopKart for you to fix. You see who and when, and what users saw, never the cause.",
      "When you finish, your results tell the real story, with a link to the company's own write-up.",
      "Real outages you fix go into a collection on your profile.",
      "One drill has left the library to become a real outage.",
    ],
  },
  {
    date: "2026-11-14",
    title: "Quick Fire, finished",
    changes: [
      "Quick Fire runs last 3 or 5 minutes, on every track or one. Quick right answers, and right answers in a row, score more. Three wrong and the run ends.",
      "154 cards, 22 per track, and the next card follows how you're doing.",
      "Quick Fire has its own rating and best scores, and they show on your profile.",
      "At the end: every card you missed, with the reason. And a card to share your score, never the questions.",
      "Play without an account. Sign in to keep your rating, bests and streak.",
    ],
  },
  {
    date: "2026-11-13",
    title: "Plans",
    changes: [
      "A plans page shows what the free plan and Pro include. Pro isn't for sale yet: during the beta it's given to playtesters.",
      "Settings, Your plan: how many plays, how much practice time, teammate replies and write-up reviews you've used, and when each resets.",
      "When you reach a limit, DevGrill says which one, when it resets, and what you can do meanwhile.",
    ],
  },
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
