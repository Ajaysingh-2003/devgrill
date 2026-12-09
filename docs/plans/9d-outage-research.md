# Wave 9D research: the four real outages

Research from the primary sources, 2026-11-14 (an agent read each company's own write-up in full). Used for the drills and retellings in 9D; see docs/plans/9d-real-outages.md. Personal names are removed: player copy names no individuals (ADR 027).

# Outage research for DevGrill drills (primary-source notes)

Researched 2026-11-14. Every primary source below was read in full. I downloaded the page or PDF and read the extracted text, not a summary, except where noted.

Labels used throughout:
- **[P]**: stated in the primary source (verbatim quotes are in quotation marks).
- **[S]**: from a secondary source, named each time.
- **[I]**: my own inference or design suggestion.
- **[!]**: a discrepancy or something I could not verify.

---

## 1. Cloudflare, 2 July 2019: global 502s from a WAF managed rule

### Primary sources
- **Detailed post-mortem:** "Details of the Cloudflare outage on July 2, 2019", Cloudflare Blog, published 2019-07-12 (page metadata). https://blog.cloudflare.com/details-of-the-cloudflare-outage-on-july-2-2019/ Read directly.
- **Initial post, same day:** "Cloudflare outage caused by bad software deploy (updated)", Cloudflare Blog, published 2019-07-02, with an "Update at 2009 UTC". https://blog.cloudflare.com/cloudflare-outage/ Read directly.

### What users saw (safe to show before play; does not reveal the cause)
Websites behind Cloudflare returned "502 Bad Gateway" error pages worldwide for about half an hour. Cloudflare's own dashboard and API were also unreachable.

### Timeline (UTC) [P]
| Time | Event |
|---|---|
| 13:31 | An engineer merges the pull request containing the rule change, after approval. |
| 13:37 | TeamCity builds the rules and runs the tests. Green. |
| 13:42 | TeamCity automatically begins deploying the change globally (via Quicksilver). This is the start of the outage. |
| ~13:45 | First PagerDuty page ("Three minutes later"): a synthetic WAF test. It is followed by many end-to-end test failures, a global traffic-drop alert, widespread 502s, and CPU-exhaustion reports from PoPs. SRE declares a P0. People initially speculate it is a novel attack. |
| 14:00 | The WAF is identified as the cause, and an attack is ruled out. Evidence: live CPU data, `strace`, and WAF error logs. |
| 14:02 | Team proposes a "global terminate" (a built-in mechanism to disable one component worldwide). |
| 14:07 | The global WAF termination is executed. It was delayed by an inability to reach internal tools (see contributing factors). |
| 14:09 | Traffic and CPU are back to expected levels worldwide. |
| 14:52 | WAF re-enabled globally after negative and positive tests in a single city, with paying customers' traffic removed from that location. |

[!] The initial post says "At 1402 UTC we understood what was happening and decided to issue a 'global termination' … That occurred at 1409 UTC." The detailed post separates execution (14:07) from recovery (14:09). Use the detailed post's times.

### Root cause and trigger [P]
- **Trigger:** A routine WAF Managed Rules change, a "minor change to the rules for XSS detection". Per the initial post it was meant "to improve the blocking of inline JavaScript that is used in attacks". It was deployed in "simulate" mode.
- **The regex, verbatim:**
  `(?:(?:\"|'|\]|\}|\\|\d|(?:nan|infinity|true|false|null|undefined|symbol|math)|\`|\-|\+)+[)]*;?((?:\s|-|~|!|{}|\|\||\+)*.*(?:.*=.*)))`
- **The critical part:** `.*(?:.*=.*)`, which the post simplifies to `.*.*=.*`. Two adjacent greedy "match anything" terms force a backtracking engine to try every way of splitting the input between them, and the work grows super-linearly with input length.
- **Engine:** "The Lua WAF uses PCRE internally, and it uses backtracking for matching and has no mechanism to protect against a runaway expression."
- **Effect:** CPU was exhausted "on every CPU core that handles HTTP/HTTPS traffic on the Cloudflare network worldwide", and HTTP-serving CPUs spiked to nearly 100%. The 502s came from "the front line Cloudflare web servers that still had CPU cores available but were unable to reach the processes that serve HTTP/HTTPS traffic". This brought down core proxying, the CDN and the WAF.
- **Why it hit everywhere at once:** WAF rules go out through Quicksilver, Cloudflare's global key-value store (on average about 350 changes per second, and a p99 of 2.29 s to reach every machine worldwide). The SOP for a WAF rule change "specifically allows it to be pushed globally". Normal software instead goes through the DOG, PIG and Canary PoPs before going global.
- **Simulate mode did not help:** "even in the simulate mode the rules actually need to execute and in this case the rule contained a regular expression that consumed excessive CPU."
- **Backtracking numbers from the appendix [P]:**
  - `.*.*=.*` takes 23 steps on `x=x`, 33 on `x=xx`, and 45 on `x=xxx`.
  - It takes 555 steps on `x=` followed by 20 x's, and 4,067 steps to fail on 20 x's with no `=`.
  - `.*.*=.*;` takes 90 steps on `x=x` and 5,353 on `x=` followed by 20 x's.
  - The lazy version `.*?.*?=.*?` takes 11 steps on both inputs.
  - [!] The appendix then says the lazy semicolon variant `.*?.*?=.*?;` "x=x still takes 555 steps". That contradicts the 90 steps it gives earlier for `x=x`, and looks like an error in the post. Don't cite that number.
  - The post's real fix is a linear-time NFA (Thompson, 1968), i.e. re2 or the Rust regex crate.

### Contributing factors (the post's "What went wrong" list, verbatim) [P]
1. "An engineer wrote a regular expression that could easily backtrack enormously."
2. "A protection that would have helped prevent excessive CPU use by a regular expression was removed by mistake during a refactoring of the WAF weeks prior—a refactoring that was part of making the WAF use less CPU."
3. "The regular expression engine being used didn't have complexity guarantees."
4. "The test suite didn't have a way of identifying excessive CPU consumption." The post also says build logs showed "no increase in test suite run time" with the bad rule.
5. "The SOP allowed a non-emergency rule change to go globally into production without a staged rollout."
6. "The rollback plan required running the complete WAF build twice taking too long."
7. "The first alert for the global traffic drop took too long to fire."
8. "We didn't update our status page quickly enough."
9. "We had difficulty accessing our own systems because of the outage and the bypass procedure wasn't well-trained on." Cloudflare Access was down, so the team couldn't log in to the internal control panel. Jira and the build system were reachable only through a rarely used bypass.
10. "SREs had lost access to some systems because their credentials had been timed out for security reasons." Credentials were disabled after a period of not using the control panel.
11. "Our customers were unable to access the Cloudflare Dashboard or API because they pass through the Cloudflare edge."

There is also context [P]: 476 change requests for WAF Managed Rules in the previous 60 days, about one every 3 hours. Everything up to deployment was done "correctly": PR, approval, CI, a change request with rollout and rollback plans.

### Mitigation [P]
- Stop the bleeding: a **global terminate** of the WAF (the Managed Rulesets). The rest of Cloudflare's protections kept running.
- How long it took:
  - Root cause identified about 18 minutes after the deploy (13:42 to 14:00).
  - Kill executed 7 minutes after that (14:07). The delay was tool access.
  - Recovery at 14:09, so 27 minutes of outage.
- Restore: the specific rules were rolled back and tested (negative and positive tests) in one city, and the WAF was re-enabled at 14:52.

### Durable fixes and lessons [P]
- All WAF release work stopped.
- The removed CPU-protection was re-introduced. (Done)
- All 3,868 WAF Managed Rules were inspected manually for excessive backtracking. (Inspection complete)
- Performance profiling for all rules added to the test suite. (ETA July 19)
- Switch to re2 or the Rust regex engine, which have run-time guarantees. (ETA July 31)
- SOP changed to staged rollouts for rules, keeping emergency global deploy for active attacks.
- An emergency ability to take the Dashboard and API off Cloudflare's edge.
- Automated Status page updates.
- Longer term: move away from the Lua WAF to the new firewall engine.

### People
- The rule author is "an engineer" / "an engineer working on the firewall team". The person who ran the kill is "a team member". Others are referred to as "a leader in our Solutions Engineering group", "the Performance Team" and "SRE".
- **Do not use in player copy:** The detailed post is written in the first person by its bylined author, Cloudflare's then-CTO. That person also bylines the initial post, and states that he wrote the Lua WAF years earlier. The opening anecdote quotes a 2010 email exchange with a Cloudflare co-founder by name. Neither should be named in DevGrill.

### Numbers [P]
- **Duration:**
  - Detailed post: 27 minutes (13:42 to 14:09).
  - Initial post: "For about 30 minutes".
  - Full WAF restoration at 14:52.
- **Traffic drop:**
  - Detailed post: "we had lost 80% of our traffic" (as relayed by a Solutions Engineering leader during the incident).
  - Initial post: "At its worst traffic dropped by 82%."
  - [!] The two figures differ. The 82% is the formal figure. The 80% is an in-the-moment remark.
- **CPU:** "nearly 100%" (detailed post); "100%" (initial post).
- **Network:** more than 180 cities. Quicksilver averages about 350 changes/s, with a p99 of 2.29 s globally.
- **Rules:** 3,868 rules inspected. 476 change requests in 60 days.
- **History:** "we haven't had a global outage for six years."

### Quotes (verbatim)
1. "We know how much this hurt our customers. We're ashamed it happened." (Detailed post, section "The events of July 2".)
2. "the real story of how the Cloudflare service went down for 27 minutes is much more complex than "a regular expression went bad"" (Detailed post, introduction, just after the regex.)

### Mechanism for a small-scale rebuild [I]
**What reproduces faithfully:**
- **The app:** a Python web app sits behind a front proxy. Requests pass through a "WAF" middleware that runs every enabled rule, including rules marked `mode=simulate`, against the request body or query string.
- **Rule storage and push:** rules live in Postgres and are pushed to every worker at once through Redis pub/sub or a Redis key watched by all workers. That is the Quicksilver analogue: instant, global, no canary.
- **The trigger:** a seeded "routine" rule change, in simulate mode, whose regex contains `.*(?:.*=.*)`. Python's `re` is itself a backtracking engine, so the pathology is real rather than simulated.
- **The symptom:** a long `=`-free or `=`-late input of a few KB pins the worker. A regex match in CPython does not release the GIL, so a single-process worker stops serving everything. The proxy then returns 502s once the upstream times out, which is the same "front line has CPU but can't reach the HTTP processes" shape.
- **The decoys:**
  - Make the change look correct: CI green, PR approved, change ticket with a rollback plan.
  - Make "simulate mode" a red herring.
  - Make a legitimate "global WAF off" kill switch the fastest fix, with a slower "rebuild rules twice" rollback as the tempting slow path.
  - Optionally make the kill switch sit behind an auth path that depends on the broken service, with a documented break-glass route.
- **Durable fixes the player can apply:**
  - A per-match time or step budget: the `regex` module's `timeout=`, or running matches in a subprocess with a deadline.
  - A linear-time engine (`google-re2` bindings).
  - A CI perf test that times each rule on adversarial inputs.
  - Staged rollout: a canary worker first.

**What can't or shouldn't be reproduced:**
- Global scale, PCRE/Lua specifics, and the 180-city topology.
- Real CPU exhaustion should be confined to the drill sandbox with cgroup CPU limits, so the drill can't starve the host or other players.
- Don't reproduce credential lockout literally. A short "break-glass" step is enough.

---

## 2. Knight Capital, 1 August 2012: SMARS / Power Peg

### Primary sources
- **SEC order:** "In the Matter of Knight Capital Americas LLC". Order Instituting Administrative and Cease-and-Desist Proceedings, Pursuant to Sections 15(b) and 21C of the Securities Exchange Act of 1934, Making Findings, and Imposing Remedial Sanctions and a Cease-and-Desist Order. Securities Exchange Act Release No. 70694, 16 October 2013, Administrative Proceeding File No. 3-15570. 18 pages. https://www.sec.gov/litigation/admin/2013/34-70694.pdf
  - Read in full. A direct `curl` got HTTP 403 from SEC; WebFetch obtained the PDF and I extracted its text.
  - Knight consented to the order "without admitting or denying the findings".
- **Supplementary primary source** (Knight's own press release): Form 8-K Exhibit 99.1, 2 August 2012, "Knight Capital Group Provides Update Regarding August 1st Disruption to Routing in NYSE-Listed Securities". https://www.sec.gov/Archives/edgar/data/0001060749/000119312512332176/d391111dex991.htm
  - It says the disruption "was related to Knight's installation of trading software", and reports "a realized pre-tax loss of approximately $440 million".

### What users saw (safe to show before play)
In the first minutes after the US market opened, a large broker's order router began sending a flood of orders into the market. Over about 45 minutes the firm piled up billions of dollars of stock positions it never meant to hold, and prices in dozens of stocks swung sharply.

For a drill, an internal-view variant: "At the open, the risk screen shows a catch-all account filling with positions no desk claims."

### Timeline [P unless marked]
| When | Event |
|---|---|
| 2003 | Knight stops using the "Power Peg" functionality. The code stays on production servers, "present and callable". |
| 2005 | Knight moves the cumulative-quantity (shares-filled) tracking out of the Power Peg path to an earlier point in the SMARS code sequence. Power Peg is not retested. |
| From 27 Jul 2012 | New RLP (NYSE Retail Liquidity Program) code is deployed to SMARS in stages, on a limited number of servers on successive days. One technician does not copy it to one of the eight servers, and no second-person review catches it. |
| 1 Aug, ~8:01 a.m. ET | Pre-market RLP orders produce automated "BNET reject" e-mails referencing SMARS with the error "Power Peg disabled". 97 are sent to a group of personnel before the 9:30 open. None are acted on. |
| 1 Aug, 9:30 a.m. ET (market open) | RLP-eligible orders carrying the repurposed flag hit the eighth server, which activates the old Power Peg code. Child orders stream out continuously. Senior personnel see large positions accruing in the "33 Account" at the open. |
| During the event | The technology team tries to diagnose live while the system stays connected. In one attempt they uninstall the new RLP code from the seven correct servers. This "worsened the problem": incoming parent orders then activated Power Peg on those servers too. |
| ~45 minutes after the open | Knight stops sending the orders. [!] The SEC gives the duration ("approximately 45 minutes"), not a clock time for the stop. A stop around 10:15 a.m. ET is an inference from 9:30 plus 45 minutes. |
| 2 Aug 2012 | Knight's press release: about $440M realized pre-tax loss; the software has been removed. |
| 16 Oct 2013 | SEC order: censure, cease-and-desist, $12M penalty, independent consultant. |

### Root cause and trigger [P]
- **What SMARS is:** an "automated, high speed, algorithmic router". It receives "parent" orders and sends one or more "child" orders to venues based on available liquidity.
- **Dead code left callable:** The Power Peg code had been unused since 2003 but was still "present and callable".
- **Flag reuse:** The new RLP code "repurposed a flag that was formerly used to activate the Power Peg code". Knight intended to delete Power Peg, so that setting the flag to "yes" would engage RLP instead.
- **Broken stop condition (latent since 2005):** In Power Peg, a cumulative-quantity function counted shares executed and "instructed the code to stop routing child orders after the parent order had been filled completely". In 2005 that tracking was moved earlier in the code sequence, which silently disabled the stop condition inside Power Peg. It was never retested.
- **Partial deployment:** One of the eight SMARS servers kept the old code (Power Peg present, RLP absent). There were no written deployment procedures for SMARS and no second-technician review.
- **The trigger:** On 1 Aug, orders with the repurposed flag reached the eighth server, which ran Power Peg. Because the fill tracking had moved, it "continuously sent child orders, in rapid sequence, for each incoming parent order without regard to the number of share executions Knight had already received". Another part of Knight's system knew the parents were filled, but "this information was not communicated to SMARS".
- **The rollback made it worse:** Uninstalling RLP from the seven good servers left the repurposed flag pointing at Power Peg everywhere.

### Contributing factors (as found by the SEC) [P]
- **No pre-trade controls at the router:** no controls immediately before orders left SMARS. There was no comparison of orders leaving SMARS with those entering it, and no procedure to halt SMARS on its own aberrant activity.
- **A price-collar control with gaps:** It capped limit prices at 9.5% from the NBBO, but didn't stop errors when prices moved less than 9.5%. It also didn't apply to the 212 orders, which were pre-open orders intended for the opening auction.
- **No firm-wide capital thresholds linked to automated order blocking.** Position limits ignored exposure from outstanding orders.
- **The "33 Account":** a catch-all holding account (including executions that couldn't be matched to unfilled parent quantity). It had a $2M gross position limit that was not linked to any automated control. Because it mixed sources, staff "could not quickly determine the nature or source of the positions".
- **PMON, the main risk monitor, was post-execution and human-only:**
  - It had no automated alerts.
  - It did not display limits; the viewer had to know them.
  - It lagged during high volume, "resulting in reports that were inaccurate".
- **No written code development or deployment procedures for SMARS, no second-technician review, and no protocol for retesting dead code that had been accessed.**
- **Alerts that weren't alerts:** The 97 BNET-reject e-mails were "not design[ed] … to be system alerts". Staff "generally did not review them".
- **No incident-response supervisory procedures,** and no guidance on "when to disconnect a malfunctioning system from the market". The system stayed connected while staff debugged.
- **Earlier warnings handled narrowly:** In an October 2011 incident, test data from a disaster-recovery test drove live quotes and cost nearly $7.5M. Knight fixed only that exact problem. The SEC: "Knight reacted to the events narrowly".
- **Compliance failures:** Reviews and the written description of controls were incomplete. The 2012 CEO certification certified "processes" rather than compliance, which the SEC calls a drafting error.
- **Collateral:** short sales were mis-marked "long" and had no locates (Regulation SHO violations), and there were net capital problems.

### Mitigation [P]
- Not well documented as a sequence. The order says staff worked "to identify and resolve the issue" while "Knight remained connected to the markets and continued to send orders".
- The one specific action described, uninstalling RLP from seven servers, made things worse.
- About 45 minutes elapsed before orders stopped. The SEC does not describe what finally stopped them.
- Knight then "traded out of its erroneous position" (press release).
- [!] Secondary accounts that claim a specific final action (for example "they shut the router off") are not in the SEC order. Treat them as unverified.

### Durable fixes and lessons [P]
The SEC order mainly states what was missing. Its undertakings require an independent consultant to review:
- the software development lifecycle for all business-critical systems;
- deployment of new software and code;
- order routers;
- firm-wide capital thresholds and their "linkage, on an automated, pre-trade basis … to the entry of orders";
- incident response protocols.

Knight must then implement the consultant's recommendations. The SEC's own counterfactuals:
- "a written procedure requiring a simple double-check of the deployment of the RLP code could have identified that a server had been missed and averted the events of August 1."
- Integrating the BNET reject messages into monitoring "likewise could have prevented the events of August 1."
- Retesting Power Peg in 2005 "could have identified" the disabled cumulative-quantity function.

Knight's own post-event remediation is mentioned only generically ("remedial acts … the Commission considered").

### People
- The deployer is "one of Knight's technicians". Others are "Knight personnel", "senior Knight personnel", "Knight's technology team", and "Knight's CEO". The CEO is identifiable by role; the SEC says the certification error "was not intentional".
- **Do not use in player copy:** The order names SEC staff in its procedural sections: the Assistant Director and the Chief of the Market Abuse Unit, and the Commission Secretary. No Knight employee is named.

### Numbers [P]
- **Orders:** 212 parent orders caused "millions" of child orders and "over 4 million executions in 154 stocks for more than 397 million shares", in about 45 minutes.
- **Positions:** a net long of about $3.5 billion in 80 stocks, and a net short of about $3.15 billion in 74 stocks.
- **Loss:**
  - SEC: "lost over $460 million" (Introduction) / "realized a $460 million loss" (¶17).
  - [!] Knight's 2 Aug 2012 press release says "approximately $440 million" pre-tax, and the brief's "$440M+" comes from there. Per the brief, use the SEC's **$460 million**, and mention that Knight's early estimate was about $440M if needed.
- **Market impact:** In 75 stocks Knight was more than 20% of volume and contributed to price moves above 5%. In 37 of those, prices moved more than 10% and Knight was more than 50% of volume.
- **Alerts:** 97 "Power Peg disabled" e-mails before the 9:30 open, starting about 8:01 a.m. ET.
- **Infrastructure:** 8 SMARS servers, with the code missing on 1.
- **33 Account:** $2 million gross position limit.
- **Market share:** Knight was about 10% of US listed equity trading, and SMARS alone about 1% or more.
- **Penalty:** $12,000,000.
- **Earlier incident:** nearly $7.5M loss in October 2011.

### Quotes (verbatim)
1. "a written procedure requiring a simple double-check of the deployment of the RLP code could have identified that a server had been missed and averted the events of August 1." (SEC order ¶41, p.12.)
2. "the speed with which automated trading systems enter orders into the marketplace can turn an otherwise manageable error into an extreme event" (SEC order ¶3, p.2.)

### Mechanism for a small-scale rebuild [I]
**What reproduces faithfully:**
- **The service:** a "router" service runs as N worker instances (8 is easy with processes or containers). It takes parent orders from a Redis queue and sends child orders to a mock exchange, which fills them and returns executions.
- **Fills:** Fills are recorded in Postgres. The fill tracker updates parent `filled_qty` in a different component from the router.
- **The flag:** `flag_x` means "new RLP path" in v2 and "legacy Power Peg path" in v1.
- **Seed state:**
  - The deploy log shows v2 rolled out to 7 of 8 workers. One worker silently stays on v1, and nothing in the deploy tooling compares versions.
  - The legacy v1 path never checks `filled_qty`, because "that check was moved upstream years ago". So it keeps sending children for every parent.
- **Signals the player can find:**
  - A pre-open stream of "legacy_path disabled" reject log lines or e-mails in a low-priority channel, the BNET analogue.
  - Per-worker version or `/healthz` build hashes.
  - Child/parent order ratios per worker.
  - A catch-all "unmatched executions" account growing in fake dollars, with a limit shown nowhere on the dashboard.
- **The trap:** "Roll back v2 everywhere" makes all 8 workers take the legacy path and multiplies the damage. That faithfully reproduces the ¶27 finding.
- **Correct moves:**
  - Disconnect or kill the router (stop order flow first).
  - Find the odd-one-out worker.
  - Redeploy v2 consistently.
  - Durable: a pre-trade exposure limit enforced in the order path; a parent/child reconciliation guard ("stop when children's filled qty ≥ parent qty"); deleting dead code instead of reusing its flag; deploy verification across all instances; turning reject e-mails into alerts.

**What can't or shouldn't be reproduced:**
- Real markets, real money, price impact on other participants, and Regulation SHO or compliance aspects. These are narrative only.
- Use fake dollars and a mock exchange, and cap the simulation so the "loss" counter is bounded and the queue can't grow without limit in the sandbox.
- Avoid teaching "rollback is always wrong". Frame the lesson as rolling back without understanding what the old code does with today's flag.

---

## 3. GitLab, 31 January 2017: database removal and failed backups

### Primary sources
- **Postmortem:** "Postmortem of database outage of January 31", GitLab blog, published 10 February 2017. Read directly. The original URL https://about.gitlab.com/blog/2017/02/10/postmortem-of-database-outage-of-january-31/ now redirects to https://about.gitlab.com/blog/postmortem-of-database-outage-of-january-31/
- **Same-day incident post:** "GitLab.com Database Incident", GitLab blog, published 1 February 2017. Read directly. https://about.gitlab.com/blog/2017/02/01/gitlab-dot-com-database-incident/ now redirects to https://about.gitlab.com/blog/gitlab-dot-com-database-incident/
  - It includes the incident log and the "Update 6:14pm UTC: GitLab.com is back online".
  - It references a public live Google Doc and a YouTube live stream. I did not read those.

### What users saw (safe to show before play)
GitLab.com became slow and unstable during the evening. Many users could not post comments on issues and merge requests. Then the site was taken offline for "emergency database maintenance" and stayed down for most of the next day.

### Timeline (UTC, 31 Jan to 1 Feb 2017)
| Time | Event |
|---|---|
| ±17:20 | Before starting load-balancer (pgpool-II) work in staging, an engineer takes a manual LVM snapshot of the production DB to load into staging. The automatic daily one runs at 01:00. This becomes the restore point. [P, postmortem] |
| ±19:00 | DB load rises, suspected to be spam. Many users can't post comments. Part of the load is a background job hard-deleting a GitLab employee's account, which had been wrongly flagged for abuse after a troll's report. [P, postmortem] The incident post gives slightly different times: spam detected 18:00, write lockup 21:00. It also says a user was removed for using a repo as a CDN, with "47 000 IPs signing in using the same account". [P, incident post] |
| ±23:00 | Secondary replication falls behind and fails: the WAL segments it needed "were already removed from the primary". There is no WAL archiving. The incident post says they were paged at about 22:00 for replication lag, about 4 GB behind. To re-seed, engineers wipe the secondary's data directory and run `pg_basebackup`, which hangs silently. [P] |
| ~23:00–23:30 | Debugging: `pg_basebackup` complains about too few replication connections. `max_wal_senders` is raised from 3 to 32, then PostgreSQL won't restart ("too many semaphores"). `max_connections` is cut from 8000 to 2000. `pg_basebackup` still hangs; `strace` shows it waiting in `poll`. [P] |
| ±23:30 | An engineer, thinking leftover files in the data directory are the problem, wipes the PostgreSQL data directory, "errantly thinking they were doing so on the secondary". It was the primary (db1). They stop it "a second or two" after noticing. The incident post puts the termination at 23:27, by which time "Of around 300 GB only about 4.5 GB is left." [P] |
| After that | The team searches for backups. The pg_dump S3 bucket is empty, there are no Azure disk snapshots for the DB, and the LVM snapshots are not designed for DR. GitLab.com is taken offline. They decide to restore from the 17:20 LVM snapshot held in staging. [P] |
| 1 Feb 00:36–01:18 | Restore begins. Staging data is backed up, staging is mounted on production, and the remaining production data is tarred up for safekeeping. [P, incident post] |
| 1 Feb ~17:00 | Database restored, without webhooks. [P, postmortem] |
| 1 Feb ~18:00 (18:14 update) | Final steps done: webhooks restored, sequences bumped. "GitLab.com is back online". [P] |

[!] Small internal inconsistencies between the two GitLab posts:
- **When the load started:** the postmortem says ±19:00 load; the incident post says 18:00 spam and a 21:00 lockup.
- **When the deletion happened:** the postmortem says ±23:30; the incident post says "11pm-ish" with termination at 23:27.
- **The lost-data window:** see Numbers below.

### Root cause and trigger [P]
- **The setup:** a single primary (db1.cluster.gitlab.com) and a single hot-standby secondary (db2.cluster.gitlab.com), used only for failover.
- **The chain (the postmortem's 5 Whys, condensed):**
  1. Spam plus a hard-delete of a wrongly-flagged employee account spiked DB load.
  2. The primary removed WAL segments before the secondary replicated them. With no WAL archiving, replication broke and had to be rebuilt manually: empty the secondary's data directory, then run `pg_basebackup`.
  3. Re-seeding is manual, "not automated, nor was it documented properly".
  4. `pg_basebackup`'s silent wait for the primary looked like a hang. That behaviour "was not clearly documented in our engineering runbooks nor in the official pg_basebackup document". The incident post adds that it "can take up to 10 minutes".
  5. While trying to fix it, the data directory was removed on the **primary** instead of the secondary.
- **Why recovery failed (Problem 2):**
  - **pg_dump backups:** A daily pg_dump to S3 ran on an application server with no PostgreSQL data directory, so the Omnibus package couldn't detect the version (`$PGDIR/PG_VERSION`). It fell back to pg_dump **9.2** against a **9.6** server and errored on every run. Old backups had been auto-pruned; the incident post says "Fog gem may have cleaned out older backups". The bucket was empty.
  - **Failure alerts:** Cron-failure alerts went by e-mail, but "DMARC was not enabled for the cronjob emails, resulting in them being rejected by the receiver". Nobody knew the backups were failing.
  - **Azure disk snapshots** were enabled for the NFS servers but not the DB servers, "as we assumed that our other backup procedures were sufficient". Cross-storage-account restores can take hours or days; once it took over a week.
  - **LVM snapshots** existed only for staging refreshes, daily plus one manual snapshot about 6 hours earlier. They were never intended for DR, and the staging copy has webhooks stripped.
  - **Replication** was the fifth "technique", and it was the thing that had broken.
  - **No ownership:** "Why was the backup procedure not tested on a regular basis? - Because there was no ownership, as a result nobody was responsible for testing this procedure."

### Contributing factors [P]
- Single-primary DB as a known single point of failure; three earlier incidents are listed.
- No WAL archiving.
- `max_connections` set to 8000, "way too high", applied almost a year earlier. It caused the semaphore failure when `max_wal_senders` was raised.
- An unclear runbook and a misleading `pg_basebackup` UX.
- Hosts not visually distinguishable. The fix was "Update PS1 across all hosts to more clearly differentiate between hosts and environments".
- Late-night fatigue: the incident post notes the engineer had meant to sign off around 23:00 local time.
- The abuse tooling made it "too easy to overlook the details of those reported", and it hard-deleted users.
- Backups never tested; failure notifications silently dropped (DMARC); wrong binary version.
- Staging on cheap Azure classic storage: network disks throttled to about 60 Mbps, the main restore bottleneck.
- The incident post, verbatim: "The replication procedure is super fragile, prone to error, relies on a handful of random shell scripts, and is badly documented".
- The public monitoring site dashboards.gitlab.com could not handle the outage-time load.

### Mitigation [P]
- **First actions:** stop the deletion, which was stopped within a second or two but after about 295 GB was gone. Take GitLab.com offline. Look for backups and ask for help on Slack. Preserve what remained of production (tarred, including pg_xlog). Choose the 6-hour-old LVM snapshot over the 24-hour one to minimise loss.
- **The restore:**
  1. Copy the staging data directory (which has no webhooks) to production.
  2. In parallel, set up a separate DB from the snapshot to recover the webhooks.
  3. Increment all sequences by 100,000 so IDs used before the outage aren't reused.
  4. Re-enable the site gradually.
- **How long it took:** The staging-to-production copy took "around 18 hours". The DB was restored at about 17:00 on 1 Feb, and the site fully back at about 18:00–18:14 on 1 Feb.
- **Communication:** a public Google Doc, a YouTube live stream (peak about 5,000 viewers, "#2 live stream on YouTube for several hours"), and Twitter (@gitlabstatus).

### Durable fixes and lessons [P]
The postmortem lists these issues and actions:
- PS1 host/environment differentiation (#1094)
- Prometheus monitoring for backups (#1095)
- A sane `max_connections` (#1096)
- Investigate point-in-time recovery and continuous archiving (#1097)
- Hourly LVM snapshots (#1098), already done by publication time
- Azure disk snapshots for production DBs (#1099)
- Move staging to ARM (#1100)
- Recover production replicas (#1101)
- **Automated testing of recovering PostgreSQL backups (#1102)**
- Better replication runbooks (#1103)
- Investigate pgbarman (#1105) and WAL-E (#494)
- Streaming database restore
- **"Assign an owner for data durability"**
- Multiple secondaries with pgpool-II load balancing
- A public backup-monitoring dashboard
- An abuse system that doesn't hard-delete users

Stated philosophy: focus on recovery and on making it obvious which host you're on, "instead of preventing production engineers from running certain commands". For example, aliasing `rm` would only protect against `rm -rf /important-data`, "not against disk corruption or any of the many other ways you can lose data".

### People
- The person who deleted the data is "an engineer" / "the engineer in question" / "our engineer" (postmortem). The same-day post's log now reads "team-member-1", with "team-member-2" and "team-member-3" for others, and uses "he".
- The apology is written in the first person "as GitLab's CEO", which is identifiable by role. Don't name them.
- The postmortem says the original live Google Doc contained the deleting engineer's name, added by the engineer themselves, and that "we will redact names in future cases".
- [S/!] Contemporary coverage and early copies used the engineer's initials. Do not use them. DevGrill should treat this person as "an engineer".
- The employee whose account was wrongly scheduled for deletion is "a GitLab employee". Not named.

### Numbers [P]
- **Data removed:** about 300 GB of the primary's data directory had been removed before the engineer stopped it (postmortem). The incident post says "Of around 300 GB only about 4.5 GB is left."
- **Data lost:**
  - The postmortem summary says "roughly 5,000 projects, 5,000 comments and 700 new user accounts". The data-loss section says "at least 5000 projects, 5000 comments, and roughly 700 users".
  - Git repositories and wikis were not affected, and nor were self-managed, Enterprise or GitHost customers.
- **Lost-data window:**
  - [!] Postmortem intro: "between 17:20 and 00:00 UTC on January 31".
  - Postmortem data-loss section: "between January 31st 17:20 UTC and 23:30 UTC".
  - Incident post: "between 5:20pm UTC and 11:25pm UTC".
  - The incident post also says "We lost six hours of database data". Use "about six hours (17:20 to roughly 23:30 UTC)".
- **Downtime:** "GitLab.com was down for about 18 hours." Restoration "took over 18 hours"; the data copy took about 18 hours at about 60 Mbps.
- **Config values:** `max_wal_senders` 3 → 32; `max_connections` 8000 → 2000.
- **Backups and recovery:** sequences incremented by 100,000. Backup techniques: "out of five backup/replication techniques deployed none are working reliably or set up in the first place" (incident post). The LVM snapshot used was about 6 hours old; the alternative was about 24 hours old.
- **Other:** about 5,000 peak stream viewers; Azure storage-account limit about 30 TB; one past snapshot restore took over a week; 47,000 IPs on one account (incident post).

### Quotes (verbatim)
1. "So in other words, out of five backup/replication techniques deployed none are working reliably or set up in the first place." (Same-day "GitLab.com Database Incident" post, "Problems encountered".)
2. "Losing production data is unacceptable." (Both posts. Postmortem, second paragraph.) Alternative: "An ideal environment is one in which you can make mistakes but easily and quickly recover from them with minimal to no impact." (Postmortem, "Improving recovery procedures".)

### Mechanism for a small-scale rebuild [I]
**What reproduces faithfully, with real Postgres:**
- **The setup:** a primary plus a streaming replica in the sandbox. Set a tiny `wal_keep_size` and turn off WAL archiving. A load generator (a "spam" job plus a heavy hard-delete background job) makes the replica fall behind until it errors with "requested WAL segment … has already been removed".
- **The re-seed:** `pg_basebackup` against a primary with a low `max_wal_senders` gives the replication-slots/connections error. Raising it while `max_connections` is huge can fail on semaphores; this is OS-dependent, so it may need to be simulated with a scripted error. `pg_basebackup` waiting on a checkpoint (use `--checkpoint=spread`) reproduces the "silent hang".
- **The hosts:** two hosts with near-identical prompts and hostnames (`db1` / `db2`). The PS1 fix is a nice durable action.
- **The backups:** a cron "backup" job that runs `pg_dump` from a mismatched client major version and exits non-zero. Its failure notifications go to a channel that silently drops them, the DMARC analogue. The "S3" bucket (MinIO, or a directory) is empty.
- **The player's real job:**
  1. Notice the replica broke and why.
  2. Re-seed it safely, on the right host.
  3. Discover the backups are broken before they're needed.
  4. Durable fixes: WAL archiving or PITR, alerting on backup *absence* (heartbeat or dead-man's switch, not failure e-mails), automated restore tests, a version-pinned pg_dump, an owner.

**What can't or shouldn't be reproduced:**
- Don't make players destroy data, even fake data, as the "expected" path, and don't build a drill around a human slip of the wrong terminal.
- If the wipe is part of the story, make it a **pre-staged event**: the drill opens after the narrated mistake, and the player does the recovery and the backup audit. Alternatively, give the drill a guarded command that refuses on the primary as one possible fix.
- Any destructive step must run only on an ephemeral sandbox DB with synthetic data, never on a shared or persistent volume.
- The 18-hour, throttled-disk restore can be compressed into a progress bar. Webhook-stripping can be included as a recovery gotcha (restore from snapshot without webhooks, then recover them).
- Abuse-tooling and human-factors aspects (fatigue, troll reports) are narrative only.

---

## 4. Facebook, 23 September 2010: the configuration-verification feedback loop

### Primary sources
- **The note:** "More Details on Today's Outage", Facebook Engineering, posted 23 September 2010.
  - Read in full from Meta's own republication on its engineering blog: https://engineering.fb.com/2010/09/23/uncategorized/more-details-on-today-s-outage/ (page: "POSTED ON SEPTEMBER 23, 2010", with the author's byline).
  - Original location, per TechCrunch's link: http://www.facebook.com/notes/facebook-engineering/more-details-on-todays-outage/431441338919 (also `facebook.com/note.php?note_id=431441338919`).
  - Wayback Machine snapshots exist: https://web.archive.org/web/20101007094911/http://www.facebook.com/notes/facebook-engineering/more-details-on-todays-outage/431441338919, confirmed by the Wayback availability API.
  - [!] I could not open the archived copy (rate-limited, and the fetch tool is blocked from archive.org), so I could not word-diff it against the engineering.fb.com text. The engineering.fb.com text matches the quotes in 2010 secondary coverage (TechCrunch, Data Center Knowledge).
- The note is **short (7 paragraphs) and has no timestamps, no root-cause name for the config value, and no list of contributing factors.** Everything beyond what it says is secondary or inferred.

### What users saw (safe to show before play)
Facebook was down or unreachable for many people for about two and a half hours. Pages failed to load or showed server errors. Facebook "Like" buttons and Facebook-powered logins on other websites stopped working too.

[S] TechCrunch, 23 Sep 2010 12:28 PM PDT ("Facebook Down, Like Buttons Vanish, Internet Implodes"): the reporter got what looked like a DNS failure, later described as "actually an Akamai server error". Like buttons, Connect and Platform were down. The Platform status page said "API Latency Issues". Facebook's statement: "We're currently experiencing some site issues causing Facebook to be slow or unavailable for some users." https://techcrunch.com/2010/09/23/facebook-down/

### Timeline
The primary source gives none beyond "Early today … for approximately 2.5 hours". Sequence of events [P], in order, without clock times:
1. A change is made to the persistent copy of a configuration value, and that value is interpreted as invalid.
2. Every client sees the invalid value and tries to "fix" it by querying a database cluster, which gets hundreds of thousands of queries per second.
3. Query errors are treated as invalid values, so cache keys are deleted and more queries follow. This is the feedback loop.
4. The original problem is fixed, but the loop continues.
5. All traffic to the database cluster is stopped, which means turning off the site.
6. The databases recover. The root cause is fixed, and people are slowly let back on.
7. The automated config-correction system is turned off "for now".

Secondary clock times [S, unverified against the primary]:
- TechCrunch reported the site down at its 12:28 PM PDT post, and "after well over an hour, Facebook is finally back" in a later update. Its follow-up post-mortem article is timestamped 6:43 PM PDT on 23 Sep (https://techcrunch.com/2010/09/23/facebook-downtime/).
- Data Center Knowledge says "Thursday afternoon" (https://datacenterknowledge.com/outages/technical-details-of-facebook-outage).
- TechCrunch notes similar problems "yesterday for a few hours" (22 Sep). The note does not connect the two.
- [!] The note says "Early today", but press reports place the outage around midday to afternoon Pacific time. I could not establish exact start and end times.

### Root cause and trigger [P]
- **The system's intent:** "check for configuration values that are invalid in the cache and replace them with updated values from the persistent store. This works well for a transient problem with the cache, but it doesn't work when the persistent store is invalid."
- **The trigger:** "we made a change to the persistent copy of a configuration value that was interpreted as invalid. This meant that every single client saw the invalid value and attempted to fix it." The fix involved querying a database cluster, which "was quickly overwhelmed by hundreds of thousands of queries a second."
- **The amplifier:** "every time a client got an error attempting to query one of the databases it interpreted it as an invalid value, and deleted the corresponding cache key. This meant that even after the original problem had been fixed, the stream of queries continued. As long as the databases failed to service some of the requests, they were causing even more requests to themselves."
- **The note's own framing:** "The key flaw that caused this outage to be so severe was an unfortunate handling of an error condition."

### Contributing factors
- **[P]** Only the mechanism above. The self-healing system trusted the persistent store as always correct, treated "error" the same as "invalid", and its repair deleted the cache.
- **[I, not stated in the note]:**
  - A thundering herd: all clients repairing simultaneously with no coalescing, single-flight, rate limit or backoff.
  - No circuit breaker on the repair path.
  - The change to the persistent value apparently wasn't validated by the same rule the clients used.
  - Mark these as inference if used in the retelling.

### Mitigation [P]
- **Stop the bleeding:** "we had to stop all traffic to this database cluster, which meant turning off the site." This was described as "quite painful".
- **Then:** let the databases recover, fix the root cause, and "slowly allowed more people back onto the site".
- **How long it took:** about 2.5 hours of total outage. No breakdown is given.

### Durable fixes and lessons [P]
- "for now we've turned off the system that attempts to correct configuration values."
- "We're exploring new designs for this configuration system following design patterns of other systems at Facebook that deal more gracefully with feedback loops and transient spikes."
- No specific later redesign is documented in this source.

### People
- The author is named in the byline (the brief itself names him). TechCrunch identifies him as Director of Software Engineering. Do not name him in DevGrill copy; use "Facebook's engineering team" or "a Facebook engineering lead".
- No other individuals are mentioned. The person who made the config change is not identified ("we made a change").

### Numbers [P]
- About 2.5 hours down or unreachable.
- "worst outage we've had in over four years".
- "hundreds of thousands of queries a second" to the DB cluster.
- [S] TechCrunch: the Like button was "embedded on over 350,000 sites". This is not in the note.

### Quotes (verbatim, from the note)
1. "An automated system for verifying configuration values ended up causing much more damage than it fixed." (Paragraph 2.)
2. "We had entered a feedback loop that didn't allow the databases to recover." (Paragraph 5.)

### Mechanism for a small-scale rebuild [I]
This is the most faithful of the four to rebuild at small scale.

**Data and request path:**
- A `config` row lives in Postgres (the persistent store) and is cached in Redis.
- Every request handler (or a per-worker "config verifier") reads the key from Redis and validates it.
- If the value is "invalid", the handler deletes the Redis key and queries Postgres to repair it.
- **Bug 1:** the Postgres-side value is itself the one considered invalid (e.g. a schema change made a value that validators reject), so every repair re-fetches an invalid value. The loop is: delete, query, still invalid, delete.
- **Bug 2:** any DB error or timeout is treated as "invalid", which also deletes the key.

**The load:**
- Postgres has a small `max_connections` or pool and a statement timeout, so the herd produces errors.
- The errors cause more deletes and more queries. The loop sustains itself even **after** the player fixes the bad value, which is the key teaching moment.

**Expected player path:**
1. Notice that DB QPS is far above the request rate and the cache-miss/delete rate is pinned.
2. Fix the persistent value, and see that it doesn't help.
3. Shed load: put the site into maintenance mode, or block the repair path with a feature flag.
4. Let Postgres drain, then ramp traffic back gradually.

**Durable fixes:**
- Distinguish errors from invalid values, and never delete the cache on an error.
- Request coalescing or single-flight for repairs.
- Backoff with jitter, and a circuit breaker on the repair path.
- Validate config on write.
- Serve last-known-good config.
- A kill switch for the auto-repair system.

**What can't or shouldn't be reproduced:**
- Facebook scale (hundreds of thousands of qps); scale it down to hundreds of qps against a deliberately tiny pool.
- Real site-wide downtime for other players. The sandbox must be per-player and rate-capped so the drill's load generator can't affect shared infrastructure.
- The note doesn't say which config value or what made it "invalid". The drill's specific value is our invention and should be presented as illustrative.

---

## Cross-cutting notes for retellings

**Naming:** No retelling should name an individual. Use the sources' own terms:
- Cloudflare: "an engineer", "a team member".
- Knight: "one of Knight's technicians".
- GitLab: "an engineer". Never the initials from early coverage.
- Facebook: "Facebook's engineers".

GitLab explicitly committed to redacting names in future, which is a good norm to cite.

**Figures to use** (primary-source versions):
| Outage | Figure | Note |
|---|---|---|
| Cloudflare | 27 minutes; up to 82% traffic drop | Not 80%, and not "about 30 minutes" |
| Knight | $460 million loss; about 45 minutes | Not $440M; that was Knight's early pre-tax estimate |
| GitLab | about 18 hours down; about 6 hours of DB data lost | About 5,000 projects, 5,000 comments, 700 users |
| Facebook | about 2.5 hours | |

**Unverified items:**
- Knight: the exact clock time orders stopped, and the final action that stopped them.
- Facebook: exact outage start and end times, and a word-for-word match between the archived 2010 note and Meta's republication.
- GitLab: the contents of the live Google Doc and the stream, which I did not read.
