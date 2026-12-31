import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const PASSWORD = "Sturdy-Lantern-58";
export const API_ORIGIN = "http://localhost:8100";

let counter = 0;
export function uniqueEmail(prefix: string): string {
  counter += 1;
  return `${prefix}.${Date.now().toString(36)}${counter}@example.test`;
}

/**
 * Synthetic test photo (a coloured gradient drawn on a canvas in the browser). No real vehicle
 * photographs are used by the tests.
 */
export async function makePhoto(
  page: Page,
  seed: number,
  width = 640,
  height = 480,
): Promise<Buffer> {
  const base64 = await page.evaluate(
    ({ seed, width, height }) => {
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext("2d")!;
      const g = ctx.createLinearGradient(0, 0, width, height);
      g.addColorStop(0, `hsl(${(seed * 47) % 360} 70% 45%)`);
      g.addColorStop(1, `hsl(${(seed * 47 + 120) % 360} 70% 30%)`);
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, width, height);
      ctx.fillStyle = "#fff";
      ctx.font = "48px sans-serif";
      ctx.fillText(`test ${seed}`, 40, 80);
      return canvas.toDataURL("image/png").split(",")[1]!;
    },
    { seed, width, height },
  );
  return Buffer.from(base64, "base64");
}

export async function registerViaUi(page: Page, name: string, email: string) {
  await page.goto("/register");
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByTestId("current-user")).toHaveText(name);
}

export async function loginViaUi(page: Page, email: string, password = PASSWORD) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

export async function signOut(page: Page) {
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
}

export async function createInspectionViaUi(
  page: Page,
  opts: {
    title: string;
    notes?: string;
    make?: string;
    model?: string;
    photos: number;
    seed?: number;
  },
): Promise<string> {
  await page.goto("/inspections/new");
  await page.getByLabel("Inspection title").fill(opts.title);
  if (opts.notes) await page.getByLabel("Notes").fill(opts.notes);
  if (opts.make) await page.getByLabel("Make").fill(opts.make);
  if (opts.model) await page.getByLabel("Model", { exact: true }).fill(opts.model);
  const files = [];
  for (let i = 0; i < opts.photos; i += 1) {
    files.push({
      name: `photo-${i + 1}.png`,
      mimeType: "image/png",
      buffer: await makePhoto(page, (opts.seed ?? 1) * 10 + i),
    });
  }
  await page.locator('input[type="file"]').setInputFiles(files);
  await expect(
    page.getByRole("list", { name: "Selected images" }).getByRole("listitem"),
  ).toHaveCount(opts.photos);
  await page.getByRole("button", { name: "Save inspection" }).click();
  await expect(page).toHaveURL(/\/inspections\/[0-9a-f-]{36}\?saved=1$/, { timeout: 30_000 });
  return new URL(page.url()).pathname.split("/").pop()!;
}

/** Accessibility problems axe can detect (WCAG 2 A and AA), one line per rule. */
export async function accessibilityProblems(page: Page): Promise<string[]> {
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  return violations.map(
    (v) => `${v.id}: ${v.nodes.map((n) => `${n.target} ${n.any[0]?.message ?? ""}`).join(" | ")}`,
  );
}
