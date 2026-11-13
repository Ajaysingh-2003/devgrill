import { gzipSync } from "node:zlib";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { signIn, sql, uniqueLogin } from "./helpers";

// Phase 9B (ADR 026): Quick Fire runs on a phone. The server owns the clock and the deck.
test.describe.configure({ timeout: 120_000 });
test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

const RUN_URL = /\/quickfire\/[0-9a-f-]{36}$/;

/** The card in play and its answer, read from the database (the page never has the answer). */
async function inPlay(page: Page): Promise<{ answer: string; keys: string[] }> {
  const runId = page.url().split("/").at(-1)!;
  const [row] = await sql<{ answer: string; options: { key: string }[] }>(
    `SELECT c.answer, c.options FROM app.quickfire_run_cards rc
       JOIN app.quickfire_cards c ON c.id = rc.card_id
      WHERE rc.run_id = $1 ORDER BY rc.position DESC LIMIT 1`,
    [runId],
  );
  return { answer: row!.answer, keys: row!.options.map((o) => o.key) };
}

/** Answer the card in play, right or wrong, by tapping its option. */
async function answer(page: Page, right: boolean): Promise<void> {
  const prompt = await page.locator("#qf-prompt").textContent();
  const { answer: key, keys } = await inPlay(page);
  const index = right ? keys.indexOf(key) : keys.findIndex((k) => k !== key);
  await page.getByRole("group").getByRole("button").nth(index).tap();
  await expect(page.getByRole("button", { name: /Next card|See your result/ })).toBeVisible();
  expect(await page.locator("#qf-prompt").textContent()).toBe(prompt);
}

async function next(page: Page): Promise<void> {
  await page.getByRole("button", { name: /Next card|See your result/ }).tap();
}

test("a guest plays without an account until three strikes, then learns from the misses", async ({
  page,
}) => {
  await page.goto("/quickfire");
  await expect(page.getByText("Play without an account.")).toBeVisible();
  await page.getByRole("button", { name: "Start the clock" }).tap();
  await expect(page).toHaveURL(RUN_URL);
  const board = page.getByRole("region", { name: "Scoreboard" });
  await expect(board.getByRole("timer")).toHaveText(/^[23]:\d\d$/);
  for (let i = 0; i < 3; i++) {
    await answer(page, false);
    await next(page);
  }
  await expect(page.getByText(/^Three strikes\./)).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^0\s*points$/);
  await expect(page.getByRole("heading", { name: "Cards to learn from" })).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: "You picked:" })).toHaveCount(3);
  await expect(page.getByRole("link", { name: "Sign in" })).toBeVisible();
  // A refresh shows the same results: the run lives on the server.
  await page.reload();
  await expect(page.getByText(/^Three strikes\./)).toBeVisible();
});

test("a signed-in run scores, keeps a best and a rating, and shares a card", async ({ page }) => {
  const login = uniqueLogin("qf");
  // The sign-in helper waits for the app's own header; Quick Fire is full screen.
  await signIn(page, login, "/drills");
  await page.goto("/quickfire");
  await expect(page.getByText("Your first run sets your Quick Fire rating.")).toBeVisible();
  await page.getByText("5 minutes", { exact: true }).tap();
  await page.getByText("Caching", { exact: true }).tap();
  await page.getByRole("button", { name: "Start the clock" }).tap();
  await expect(page).toHaveURL(RUN_URL);
  await expect(page.getByText("Caching").first()).toBeVisible();
  await answer(page, true);
  await expect(page.getByText(/^\+\d+$/)).toBeVisible(); // the points that answer earned
  await next(page);
  await answer(page, true);
  await next(page);
  await expect(page.getByRole("region", { name: "Scoreboard" })).toContainText("2 in a row");

  // The clock runs out (moved back on the server): the results come from the server.
  const runId = page.url().split("/").at(-1)!;
  await sql("UPDATE app.quickfire_runs SET ends_at = now() - interval '30 seconds' WHERE id = $1", [runId]);
  await page.reload();
  await expect(page.getByText(/^Time's up\. 5 minutes, Caching\./)).toBeVisible();
  await expect(page.getByText(/^Your best 5-minute run/)).toBeVisible();
  await expect(page.getByText(/^Quick Fire rating/)).toContainText("up");

  const share = await page.request.get(`/share/quickfire/${runId}`);
  expect(share.status()).toBe(200);
  const image = await page.request.get(`/share/quickfire/${runId}/card?theme=dark`);
  expect([image.status(), image.headers()["content-type"]]).toEqual([200, "image/png"]);
  await page.goto(`/share/quickfire/${runId}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/points in Quick Fire$/);
  await expect(page.getByRole("link", { name: "Play Quick Fire" })).toBeVisible();

  await page.goto("/quickfire");
  await expect(page.getByRole("definition").first()).not.toHaveText("None yet");
});

test("the run page is accessible on a phone and fits the screen", async ({ page }) => {
  await page.goto("/quickfire");
  await page.getByRole("button", { name: "Start the clock" }).tap();
  await expect(page).toHaveURL(RUN_URL);
  await page.evaluate(() => document.fonts.ready);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
  for (const step of ["question", "answered"]) {
    if (step === "answered") await answer(page, true);
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    expect(results.violations.map((v) => `${step} ${v.id}`)).toEqual([]);
  }
});

test("the phone budget: route JS, tap response, and slow 4G (phase gate)", async ({ page, context }) => {
  // A mid-range Android: 4x slower CPU, and a slow 4G link (1.6 Mbps down, 150 ms round trip).
  async function asPhone(p: Page): Promise<void> {
    const cdp = await context.newCDPSession(p);
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
    await cdp.send("Network.enable");
    await cdp.send("Network.emulateNetworkConditions", {
      offline: false,
      latency: 150,
      downloadThroughput: (1.6 * 1024 * 1024) / 8,
      uploadThroughput: (750 * 1024) / 8,
    });
  }
  /**
   * The JS a fresh load of `url` needs, gzipped (PLAN Phase 9 gate: 180 KB per route): every
   * script loaded by the page's load event. Later scripts are Next prefetching other routes
   * in idle time, which isn't this route's cost (and on a fast machine finishes sooner).
   */
  async function routeJs(url: string): Promise<{ page: Page; kb: number; ms: number }> {
    const fresh = await context.newPage();
    const sizes = new Map<string, number>();
    const reads: Promise<void>[] = [];
    let counting = true;
    fresh.on("response", (res) => {
      if (!counting || res.request().resourceType() !== "script" || !res.ok()) return;
      reads.push(
        res.body().then(
          (body) => void sizes.set(res.url(), gzipSync(body).length),
          () => undefined,
        ),
      );
    });
    await asPhone(fresh);
    const started = Date.now();
    await fresh.goto(url, { waitUntil: "load" });
    counting = false;
    await Promise.all(reads);
    const kb = [...sizes.values()].reduce((a, b) => a + b, 0) / 1024;
    console.log(`${new URL(url).pathname}: ${kb.toFixed(1)} KB gz JS in ${sizes.size} files`);
    return { page: fresh, kb, ms: Date.now() - started };
  }

  // A run to load (the guest session lives in the context's cookie).
  await page.goto("/quickfire");
  await page.getByRole("button", { name: "Start the clock" }).click();
  await expect(page).toHaveURL(RUN_URL);
  const runUrl = page.url();
  await page.close();

  const start = await routeJs(new URL("/quickfire", runUrl).toString());
  expect(start.kb).toBeLessThanOrEqual(180);
  await start.page.close();
  const run = await routeJs(runUrl);
  expect(run.kb).toBeLessThanOrEqual(180);
  // Usable on slow 4G: the card is up and answerable within a few seconds.
  await expect(run.page.locator("#qf-prompt")).toBeVisible();
  expect(run.ms).toBeLessThan(8_000);

  // INP: the slowest tap's processing, from the Event Timing API.
  const phone = run.page;
  await phone.evaluate(() => {
    (window as unknown as { __inp: number }).__inp = 0;
    new PerformanceObserver((list) => {
      for (const e of list.getEntries()) {
        const w = window as unknown as { __inp: number };
        w.__inp = Math.max(w.__inp, e.duration);
      }
    }).observe({ type: "event", buffered: true, durationThreshold: 16 } as PerformanceObserverInit);
  });
  const { answer: key, keys } = await inPlay(phone);
  await phone.getByRole("group").getByRole("button").nth(keys.indexOf(key)).tap();
  await expect(phone.getByRole("button", { name: /Next card|See your result/ })).toBeVisible();
  await phone.getByRole("button", { name: /Next card|See your result/ }).tap();
  await expect(phone.locator("#qf-prompt")).toBeVisible();
  const inp = await phone.evaluate(() => (window as unknown as { __inp: number }).__inp);
  console.log(`quickfire INP (4x CPU): ${Math.round(inp)} ms`);
  expect(inp).toBeLessThan(200);
});
