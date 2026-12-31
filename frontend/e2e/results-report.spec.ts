import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { expect, test } from "@playwright/test";

import {
  accessibilityProblems,
  createInspectionViaUi,
  registerViaUi,
  uniqueEmail,
} from "./helpers";

const backendDir = path.resolve(process.cwd(), "..", "backend");
const workDir = path.join(tmpdir(), "autoinspect-e2e");

/** Stand-in models with fixed rectangles (backend/tests/e2e_analysis.py), not real results. */
function standIn(action: "activate" | "work" | "retire") {
  const python = [
    path.join(backendDir, ".venv", "Scripts", "python.exe"),
    path.join(backendDir, ".venv", "bin", "python"),
  ].find((p) => existsSync(p))!;
  const result = spawnSync(python, ["-m", "tests.e2e_analysis", action], {
    cwd: backendDir,
    encoding: "utf-8",
    env: {
      ...process.env,
      AUTOINSPECT_ENVIRONMENT: "test",
      AUTOINSPECT_DATABASE_URL: `sqlite:///${path.join(workDir, "e2e.db").replaceAll("\\", "/")}`,
      AUTOINSPECT_STORAGE_DIR: path.join(workDir, "uploads"),
      AUTOINSPECT_MODELS_DIR: path.join(workDir, "models"),
      AUTOINSPECT_SECRET_KEY: "only-for-the-stand-in-analysis-of-the-tests",
    },
  });
  expect(result.status, `${result.stdout}\n${result.stderr}`).toBe(0);
}

test.afterAll(() => standIn("retire"));

test("analysis → results → report → PDF download", async ({ page }, testInfo) => {
  await registerViaUi(page, "Report Tester", uniqueEmail("report"));
  const id = await createInspectionViaUi(page, { title: "فحص الباب", photos: 1 });

  // Without a finished analysis there is nothing to report.
  await page.goto(`/inspections/${id}/report`);
  await expect(page.getByText("No reports yet")).toBeVisible();
  await expect(page.getByText("AI analysis not available yet")).toBeVisible();
  await expect(page.getByRole("button", { name: "Create report" })).toBeDisabled();

  standIn("activate");
  await page.goto(`/inspections/${id}`);
  await expect(page.getByText("Not analysed", { exact: true })).toBeVisible();
  await expect(page.getByText("Backend connected", { exact: true })).toBeVisible();
  await expect(page.getByText("AI analysis not available yet")).toHaveCount(0);
  const request = page.getByRole("button", { name: "Request analysis" });
  await request.click();
  await expect(page.getByText("The analysis is waiting for the analysis worker.")).toBeVisible();
  await expect(request).toBeDisabled();

  // The page picks up the finished run without a reload.
  standIn("work");
  const finding = page.getByRole("article", { name: "Damage finding 1" });
  await expect(finding).toContainText("Scratch", { timeout: 20_000 });
  await expect(finding).toContainText("Hood");
  await expect(finding).toContainText("Not assessed");
  await expect(finding).toContainText("Cost model unavailable");
  await expect(page.getByText("Findings (1)")).toBeVisible();
  await expect(request).toBeEnabled();

  // The overlay is drawn where the masks are: part = left half, damage = x 20-60, y 50-80.
  const viewer = page.getByRole("region", { name: "Results viewer" });
  const pixel = (x: number, y: number) =>
    viewer
      .locator("canvas")
      .evaluate(
        (c: HTMLCanvasElement, [px, py]) => [
          ...c.getContext("2d")!.getImageData(px!, py!, 1, 1).data,
        ],
        [x, y],
      );
  await expect.poll(async () => (await pixel(200, 300))[3]).toBeGreaterThan(0);
  expect((await pixel(500, 300))[3]).toBe(0);
  const [red, , blue] = await pixel(40, 65);
  expect(red!).toBeGreaterThan(blue!);
  await viewer.screenshot({ path: testInfo.outputPath("results.png") });
  expect.soft(await accessibilityProblems(page), "results accessibility").toEqual([]);

  await page.goto("/dashboard");
  await expect(page.getByTestId("dashboard-analyses")).toHaveText(
    "Analyses in progress0Analyses completed1Analyses failed0",
  );

  await page.goto(`/inspections/${id}/report`);
  await page.getByRole("button", { name: "Create report" }).click();
  const reports = page.getByRole("list", { name: "Reports" }).getByRole("listitem");
  await expect(reports).toHaveCount(1);

  const waiting = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download PDF, version 1" }).click();
  const download = await waiting;
  expect(download.suggestedFilename()).toBe(`autoinspect-report-${id.slice(0, 8)}-v1.pdf`);
  expect(
    readFileSync(await download.path())
      .subarray(0, 5)
      .toString(),
  ).toBe("%PDF-");

  // Nothing changed, so no second version.
  await page.getByRole("button", { name: "Create report" }).click();
  await expect(page.getByRole("button", { name: "Create report" })).toBeEnabled();
  await expect(reports).toHaveCount(1);
});
