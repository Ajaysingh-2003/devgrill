import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { signIn, sql, uniqueLogin } from "./helpers";

// 9D (ADR 027): a real outage arrives as a modal on a due day. The company, the date and the
// symptom (never the cause); Pro starts it, free gets an upgrade link; closing it is fine.
test.describe.configure({ timeout: 120_000 });

const OUTAGE = "502s-everywhere";

/** A player who joined days ago, has finished a drill, and has a real outage due today. */
async function dueToday(login: string, plan: "free" | "pro"): Promise<void> {
  const [row] = await sql<{ user_id: string }>("SELECT user_id FROM app.profiles WHERE handle = $1", [login]);
  const user = row!.user_id;
  await sql("UPDATE app.profiles SET created_at = now() - interval '5 days' WHERE user_id = $1", [user]);
  await sql(
    `INSERT INTO app.attempts (user_id, scenario_version_id, mode, state, started_at, ended_at)
     SELECT $1, current_version_id, 'guided', 'expired', now() - interval '20 minutes', now()
       FROM app.scenarios WHERE slug = 'ttl-zero'`,
    [user],
  );
  await sql(
    `INSERT INTO app.outage_schedules (user_id, next_on) VALUES ($1, current_date - 1)
     ON CONFLICT (user_id) DO UPDATE SET next_on = current_date - 1, last_shown_on = NULL`,
    [user],
  );
  // The other outages count as shown long ago, so never-shown Cloudflare comes first whatever
  // order the seed published them in.
  await sql(
    `INSERT INTO app.outage_deliveries (user_id, scenario_id, first_shown_at, last_shown_at)
     SELECT $1, id, now() - interval '60 days', now() - interval '60 days'
       FROM app.scenarios WHERE real_outage AND slug <> $2
     ON CONFLICT DO NOTHING`,
    [user, OUTAGE],
  );
  if (plan === "pro") await sql("UPDATE app.entitlements SET plan = 'pro' WHERE user_id = $1", [user]);
}

async function openModal(page: Page): Promise<ReturnType<Page["getByRole"]>> {
  await page.goto("/drills");
  const modal = page.getByRole("dialog", { name: "Cloudflare" });
  await expect(modal).toBeVisible();
  return modal;
}

test("a free player sees the outage, its symptom, and an upgrade link", async ({ page }) => {
  const login = uniqueLogin("ro-free");
  await signIn(page, login, "/drills");
  await dueToday(login, "free");
  const modal = await openModal(page);
  await expect(modal).toContainText("2 July 2019");
  await expect(modal).toContainText("502 Bad Gateway");
  await expect(modal).not.toContainText(/regex|regular expression/i);
  await expect(modal).toContainText("Not affiliated with or endorsed by Cloudflare");
  await expect(modal.getByRole("link", { name: "Upgrade to play" })).toHaveAttribute("href", "/plans");
  await expect(modal.getByRole("link", { name: "Start the drill" })).toHaveCount(0);
  const results = await new AxeBuilder({ page })
    .include("dialog")
    .withTags(["wcag2a", "wcag2aa", "wcag22aa"])
    .analyze();
  expect(results.violations.map((v) => v.id)).toEqual([]);
  // Escape closes it, and it doesn't come back the same day.
  await page.keyboard.press("Escape");
  await expect(modal).toBeHidden();
  await page.reload();
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("dialog", { name: "Cloudflare" })).toHaveCount(0);
});

test("a Pro player starts it from the modal and the briefing says what it was rebuilt from", async ({
  page,
}) => {
  const login = uniqueLogin("ro-pro");
  await signIn(page, login, "/drills");
  await dueToday(login, "pro");
  const modal = await openModal(page);
  await modal.getByRole("link", { name: "Start the drill" }).click();
  await expect(page).toHaveURL(new RegExp(`/drills/memory/${OUTAGE}$`));
  await expect(page.getByText(/^Rebuilt from a real outage: Cloudflare, 2 July 2019/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "How do you want to play?" })).toBeVisible();
});

test("real outages stay out of the library until they've been shown", async ({ page }) => {
  await signIn(page, uniqueLogin("ro-hidden"), "/drills/memory");
  await expect(page.getByRole("link", { name: /Every page, all at once/ })).toHaveCount(0);
  // The page streams, so the not-found page arrives with the response already started.
  await page.goto(`/drills/memory/${OUTAGE}`);
  await expect(page.getByText("This page isn't on the map")).toBeVisible();
  await expect(page.getByText(/Rebuilt from a real outage/)).toHaveCount(0);
});
