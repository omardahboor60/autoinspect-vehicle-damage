import { expect, test } from "@playwright/test";

import {
  accessibilityProblems,
  createInspectionViaUi,
  registerViaUi,
  uniqueEmail,
} from "./helpers";

const SIZES = [
  { width: 360, height: 740 },
  { width: 768, height: 1024 },
  { width: 1366, height: 768 },
];

/** Every page has one main heading, fits phone, tablet and laptop screens, logs no errors and has
 * no accessibility problem that axe can detect (WCAG 2 A and AA). */
test("all pages fit every screen and are accessible", async ({ page }) => {
  for (const path of ["/login", "/register"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 }), path).toHaveCount(1);
    expect.soft(await accessibilityProblems(page), `${path} accessibility`).toEqual([]);
  }
  await registerViaUi(page, "Page Tester", uniqueEmail("pages"));
  const id = await createInspectionViaUi(page, { title: "Phone check", photos: 1 });
  test.slow();

  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`${page.url()} ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(`${page.url()} ${m.text()}`);
  });

  for (const path of [
    "/",
    "/research",
    "/dashboard",
    "/inspections",
    "/inspections/new",
    `/inspections/${id}`,
    `/inspections/${id}/report`,
    "/settings",
  ]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 }), path).toHaveCount(1);
    await page.waitForLoadState("networkidle");
    for (const size of SIZES) {
      await page.setViewportSize(size);
      // Elements that stick out, unless a parent scrolls or clips them.
      const tooWide = await page.evaluate(() => {
        const width = document.documentElement.clientWidth;
        if (document.documentElement.scrollWidth <= width) return [];
        return [...document.querySelectorAll("body *")]
          .filter((e) => e.getBoundingClientRect().right > width + 0.5)
          .filter((e) => {
            for (let p = e.parentElement; p && p !== document.body; p = p.parentElement)
              if (getComputedStyle(p).overflowX !== "visible") return false;
            return true;
          })
          .map((e) => `${e.tagName} "${e.textContent?.trim().slice(0, 40)}" ${e.className}`)
          .slice(0, 6);
      });
      expect.soft(tooWide, `${path} is wider than ${size.width} px`).toEqual([]);
    }
    expect.soft(await accessibilityProblems(page), `${path} accessibility`).toEqual([]);
  }
  expect(errors).toEqual([]);
});
