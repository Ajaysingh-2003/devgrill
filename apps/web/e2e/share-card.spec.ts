import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { signIn, sql, uniqueLogin } from "./helpers";

/** The share card (PLAN Phase 7 gate): renders in light and dark, and gives nothing away. */
test("a result's card shows in the viewer's theme, with no spoilers", async ({ page, request }) => {
  const login = uniqueLogin("share");
  await signIn(page, login);
  const [row] = await sql<{ id: string }>(
    `INSERT INTO app.attempts (user_id, scenario_version_id, mode, state, started_at, active_at, resolved_at, ended_at, hints_used)
     SELECT p.user_id, s.current_version_id, 'guided', 'resolved',
            now() - interval '20 minutes', now() - interval '19 minutes', now() - interval '7 minutes', now(), 1
     FROM app.profiles p, app.scenarios s WHERE p.handle = $1 AND s.slug = 'ttl-zero'
     RETURNING id`,
    [login],
  );
  const id = row!.id;

  for (const theme of ["light", "dark"] as const) {
    await page.evaluate((t) => localStorage.setItem("devgrill-theme", t), theme);
    await sql(
      `UPDATE app.profiles SET prefs = prefs || jsonb_build_object('theme', $2::text) WHERE handle = $1`,
      [login, theme],
    );
    await page.goto(`/share/${id}`);
    await expect(page.locator("html")).toHaveClass(new RegExp(theme));
    const card = page.getByRole("img", { name: /^Result card: SEV4 fixed in 12:00 with 1 hint/ });
    await expect(card).toBeVisible();
    await expect(card).toHaveAttribute("src", `/share/${id}/card?theme=${theme}`);
    await expect.poll(() => card.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(1200);

    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .exclude("nextjs-portal")
      .analyze();
    expect(results.violations.map((v) => v.id)).toEqual([]);
  }

  // Both renders are real PNGs, and the download link saves one.
  for (const theme of ["light", "dark"]) {
    const res = await request.get(`/share/${id}/card?theme=${theme}&download=1`);
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toBe("image/png");
    expect(res.headers()["content-disposition"]).toContain(`devgrill-result-${theme}.png`);
  }
  expect((await request.get(`/share/00000000-0000-0000-0000-000000000000/card`)).status()).toBe(404);

  // The page and the card's text say nothing about what broke or how it was fixed.
  const text = await page.locator("main, body").first().innerText();
  // (The drill's own name, "TTL zero", is public: it's on every list.)
  for (const spoiler of ["CACHE_TTL_SECONDS", "app.env", "disables caching", "roll back"]) {
    expect(text).not.toContain(spoiler);
  }
});
