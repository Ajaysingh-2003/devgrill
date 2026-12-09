import { expect, test, type Page } from "@playwright/test";
import { signIn, sql, uniqueLogin } from "./helpers";
import { ADMIN_LOGIN } from "./stack.mjs";

// Phase 9A (ADR 025): the plans page, the quiet upgrade link at a refusal, Settings > Your plan,
// and an admin giving a playtest group Pro.
test.describe.configure({ timeout: 120_000 });

/** A playable Pro drill in the library that has never been a Daily (the Daily is open to
 * every plan). Real outages (9D) are Pro too, but hidden until shown: never this one. */
async function proDrill(): Promise<string> {
  const [row] = await sql<{ slug: string; track: string }>(
    `SELECT s.slug, t.slug AS track
       FROM app.scenarios s
       JOIN app.tracks t ON t.id = s.track_id
       JOIN app.scenario_versions v ON v.id = s.current_version_id
      WHERE s.access = 'pro' AND s.status = 'published' AND NOT s.real_outage
        AND (v.spec->>'playable')::boolean IS NOT FALSE
        AND s.current_version_id NOT IN (SELECT scenario_version_id FROM app.challenges)
      ORDER BY s.slug LIMIT 1`,
  );
  expect(row, "a Pro drill to test with").toBeDefined();
  return `/drills/${row!.track}/${row!.slug}`;
}

async function grantPro(page: Page, handles: string[]): Promise<void> {
  await page.goto("/admin/plans");
  await page.getByLabel(/GitHub handles/).fill(handles.join("\n"));
  await page.getByLabel("Why (in the audit log)").fill("e2e playtest group");
  await page.getByRole("button", { name: `Save for ${handles.length} handles` }).click();
  await expect(page.getByRole("status").filter({ hasText: "Saved for" })).toContainText(handles[0]!);
}

test("the plans page shows both plans and says Pro isn't for sale", async ({ page }) => {
  await page.goto("/plans");
  await expect(page.getByRole("heading", { level: 1, name: "Plans" })).toBeVisible();
  const table = page.getByRole("table", { name: "What the free plan and Pro include" });
  await expect(table.getByRole("columnheader", { name: /Free/ })).toBeVisible();
  await expect(table.getByRole("columnheader", { name: /Pro/ })).toBeVisible();
  // The numbers are the enforced ones (ADR 013's free allowance).
  await expect(table.getByRole("row", { name: /Live drill plays/ })).toContainText("3 a week");
  await expect(page.getByRole("note")).toContainText("Pro isn't for sale yet");
});

test("a free player gets the free alternative first, then a quiet link to the plans", async ({ page }) => {
  const drill = await proDrill();
  await signIn(page, uniqueLogin("plan-free"), drill);
  await expect(page.getByText("You can't start this one right now")).toBeVisible();
  const status = page.getByRole("status").filter({ hasText: "part of Pro" });
  const links = status.getByRole("link");
  await expect(links).toHaveText(["Read the free case files", "What Pro includes"]);
  await links.last().click();
  await expect(page).toHaveURL(/\/plans$/);

  await page.goto("/settings#plan");
  const plan = page.getByRole("region", { name: "Your plan" });
  await expect(plan).toContainText("You're on Free");
  await expect(plan).toContainText("Live drill plays");
  await expect(plan).toContainText("0 of 3 this week");
});

test("an admin gives a playtest group Pro, and the drill opens for them", async ({ browser }) => {
  test.slow(); // three sign-ins
  const drill = await proDrill();
  const one = uniqueLogin("plan-one");
  const two = uniqueLogin("plan-two");
  // Grants go to people who have signed in at least once.
  const player = await browser.newPage();
  await signIn(player, one, "/settings");
  const other = await browser.newPage();
  await signIn(other, two, "/settings");
  await other.close();

  const admin = await browser.newPage();
  await signIn(admin, ADMIN_LOGIN, "/drills");
  await grantPro(admin, [one, two]);
  const table = admin.getByRole("table", { name: "Everyone given a plan other than free" });
  await expect(table.getByRole("row", { name: new RegExp(one) })).toContainText("e2e playtest group");
  await admin.close();

  await player.reload(); // already on /settings: a #plan link alone wouldn't reload it
  await expect(player.getByRole("region", { name: "Your plan" })).toContainText("You're on Pro");
  await player.goto(drill);
  await expect(player.getByRole("heading", { name: "How do you want to play?" })).toBeVisible();
  await expect(player.getByRole("link", { name: "What Pro includes" })).toHaveCount(0);
  const [audit] = await sql<{ n: string }>(
    "SELECT count(*) AS n FROM app.audit_log WHERE action = 'user.plan' AND target = $1",
    [`user:${one}`],
  );
  expect(Number(audit!.n)).toBe(1);
});
