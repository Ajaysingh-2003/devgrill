import { expect, test, type Page } from "@playwright/test";
import { signIn, uniqueLogin } from "./helpers";

// Phase 8 gate: a strict CSP (nonce, no 'unsafe-inline' scripts) that the app runs under.
// Every page must load with no violation, and hydrate (a script-driven control works).
test.describe.configure({ timeout: 90_000 });

const PUBLIC = [
  "/",
  "/drills",
  "/drills/caching/big-sale-meltdown",
  "/daily",
  "/try",
  "/privacy",
  "/case-files",
];
const SIGNED_IN = ["/settings", "/case-files/big-sale-meltdown", "/incident/demo"];

async function watch(page: Page): Promise<string[]> {
  const violations: string[] = [];
  page.on("console", (msg) => {
    if (/Content.Security.Policy|Refused to (execute|load|apply|connect)/i.test(msg.text())) {
      violations.push(msg.text());
    }
  });
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (e) => {
      console.warn(`Content-Security-Policy violation: ${e.violatedDirective} ${e.blockedURI}`);
    });
  });
  return violations;
}

test("pages send a strict CSP and run under it", async ({ page }) => {
  const violations = await watch(page);
  for (const route of PUBLIC) {
    const res = await page.goto(route);
    const csp = res?.headers()["content-security-policy"] ?? "";
    expect(csp, route).toMatch(/script-src 'self' 'nonce-[A-Za-z0-9+/=]+' 'sha256-[^']+' 'strict-dynamic'/);
    expect(csp, route).not.toMatch(/script-src[^;]*'unsafe-inline'/);
    expect(csp, route).toContain("frame-ancestors 'none'");
    expect(res?.headers()["x-content-type-options"], route).toBe("nosniff");
    await page.waitForLoadState("networkidle");
  }
  // Hydrated: the theme switch in the command menu is a client component.
  await page.goto("/drills");
  await page.waitForLoadState("networkidle");
  await page.getByRole("button", { name: /Search or jump to/ }).click();
  await expect(page.getByRole("combobox")).toBeVisible();
  expect(violations).toEqual([]);
});

test("signed-in pages and the workspace run under the CSP", async ({ page }) => {
  const violations = await watch(page);
  await signIn(page, uniqueLogin("csp"));
  for (const route of SIGNED_IN) {
    await page.goto(route);
    await page.waitForLoadState("networkidle");
  }
  expect(violations).toEqual([]);
});

test("an injected inline script doesn't run", async ({ page }) => {
  await page.goto("/privacy");
  await page.waitForLoadState("networkidle");
  // What an XSS would do: get markup with an inline handler into the page.
  const ran = await page.evaluate(async () => {
    (window as unknown as { pwned?: boolean }).pwned = false;
    const div = document.createElement("div");
    div.innerHTML = `<img src="/missing.png" onerror="window.pwned = true">`;
    document.body.appendChild(div);
    await new Promise((r) => setTimeout(r, 500));
    return (window as unknown as { pwned?: boolean }).pwned;
  });
  expect(ran).toBe(false);
});
