import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { signIn, sql, uniqueLogin } from "./helpers";

// Settings > Your data (ADR 022): download everything, delete everything.
test.describe.configure({ timeout: 90_000 });

test("download my data gives one JSON file with the account in it", async ({ page }) => {
  const login = uniqueLogin("erin");
  await signIn(page, login, "/settings");
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download my data" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(new RegExp(`^devgrill-${login}-\\d{8}\\.json$`));
  const data = JSON.parse(await readFile(await file.path(), "utf8"));
  expect(data.format).toBe("devgrill-export@1");
  expect(data.tables.profiles[0].handle).toBe(login);
});

test("deleting the account removes the data and the sign-in", async ({ page }) => {
  const login = uniqueLogin("frank");
  await signIn(page, login, "/settings");
  const [before] = await sql<{ user_id: string }>("SELECT user_id FROM app.profiles WHERE handle = $1", [
    login,
  ]);
  expect(before).toBeDefined();

  await page.getByRole("button", { name: "Delete my account" }).click();
  const confirm = page.getByRole("button", { name: "Delete my account" });
  // Nothing happens until the handle is typed exactly.
  await expect(confirm).toBeDisabled();
  await page.getByLabel(/Type your handle/).fill(`${login}x`);
  await expect(confirm).toBeDisabled();
  await page.getByLabel(/Type your handle/).fill(login);
  await confirm.click();

  await page.waitForURL((url) => url.pathname === "/", { timeout: 30_000 });
  await expect(page.getByRole("link", { name: "Sign in" })).toBeVisible();
  const profiles = await sql("SELECT 1 FROM app.profiles WHERE user_id = $1", [before!.user_id]);
  const users = await sql('SELECT 1 FROM auth."user" WHERE id = $1', [before!.user_id]);
  const sessions = await sql('SELECT 1 FROM auth."session" WHERE "userId" = $1', [before!.user_id]);
  expect([profiles.length, users.length, sessions.length]).toEqual([0, 0, 0]);
});

test("deleting needs a sign-in from the last day", async ({ page }) => {
  const login = uniqueLogin("gina");
  await signIn(page, login, "/settings");
  // The session is two days old: a borrowed, long-open laptop can't delete the account.
  await sql(
    `UPDATE auth."session" SET "createdAt" = now() - interval '2 days'
     WHERE "userId" = (SELECT id FROM auth."user" WHERE "githubLogin" = $1)`,
    [login],
  );
  await page.getByRole("button", { name: "Delete my account" }).click();
  await page.getByLabel(/Type your handle/).fill(login);
  await page.getByRole("button", { name: "Delete my account" }).click();
  // (Next.js also has a role="alert" route announcer: pick ours by its text.)
  await expect(page.getByRole("alert").filter({ hasText: "sign in again first" })).toHaveText(
    "For your safety, sign in again first, then delete.",
  );
  await expect(page.getByRole("button", { name: "Sign in again" })).toBeVisible();
  const profiles = await sql("SELECT 1 FROM app.profiles WHERE handle = $1", [login]);
  expect(profiles).toHaveLength(1);
});
