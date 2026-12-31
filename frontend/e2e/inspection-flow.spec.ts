import { expect, test } from "@playwright/test";

import { createInspectionViaUi, makePhoto, registerViaUi, signOut, uniqueEmail } from "./helpers";

const ANALYSIS_MESSAGE =
  "Automated damage analysis is not available yet. Your inspection and photographs have been saved successfully.";

test("full inspection lifecycle: register → create → upload → view → history → delete → logout", async ({
  page,
}) => {
  const email = uniqueEmail("flow");
  await registerViaUi(page, "Flow Tester", email);

  // Dashboard shows real (empty) statistics, not invented numbers.
  const stats = page.getByTestId("dashboard-stats");
  await expect(stats.getByText("Inspections", { exact: true })).toBeVisible();
  await expect(page.getByText("No inspections yet")).toBeVisible();

  // Create an inspection with a new vehicle and two photos.
  const id = await createInspectionViaUi(page, {
    title: "Rear bumper scrape",
    notes: "Noticed after parking",
    make: "Toyota",
    model: "Corolla",
    photos: 2,
  });

  // Detail page: saved notice with the required wording, status, vehicle, photos.
  await expect(page.getByRole("heading", { level: 1, name: "Rear bumper scrape" })).toBeVisible();
  await expect(page.getByText(ANALYSIS_MESSAGE)).toBeVisible();
  await expect(page.getByTestId("inspection-vehicle")).toContainText("Toyota Corolla");
  await expect(page.getByText("Photos (2 of 20)")).toBeVisible();
  await expect(page.locator('img[src^="blob:"]').first()).toBeVisible();
  await expect(page.getByText("Ready", { exact: true }).first()).toBeVisible();

  // Requesting analysis is honest: the API answers 503 and the UI says so.
  await page.getByRole("button", { name: "Request analysis" }).click();
  await expect(page.getByText(ANALYSIS_MESSAGE).nth(1)).toBeVisible();

  // Persistence: a full reload restores the session and the inspection from the backend.
  await page.goto(`/inspections/${id}`);
  await expect(page.getByRole("heading", { level: 1, name: "Rear bumper scrape" })).toBeVisible();
  await expect(page.getByText("Noticed after parking")).toBeVisible();

  // A second inspection that reuses the saved vehicle.
  await page.goto("/inspections/new");
  await page.getByLabel("Inspection title").fill("Door dent");
  await page.getByLabel("Vehicle", { exact: true }).selectOption({ label: "Toyota Corolla" });
  await expect(page.getByLabel("Make")).toHaveCount(0);
  await page.locator('input[type="file"]').setInputFiles({
    name: "door.png",
    mimeType: "image/png",
    buffer: await makePhoto(page, 99),
  });
  await page.getByRole("button", { name: "Save inspection" }).click();
  await expect(page).toHaveURL(/\?saved=1$/, { timeout: 30_000 });
  await expect(page.getByTestId("inspection-vehicle")).toContainText("Toyota Corolla");

  // History: both inspections, search and filter.
  await page.goto("/inspections");
  const table = page.getByRole("table");
  await expect(table.getByRole("link", { name: "Rear bumper scrape", exact: true })).toBeVisible();
  await expect(table.getByRole("link", { name: "Door dent", exact: true })).toBeVisible();
  await page.getByLabel("Search inspections").fill("bumper");
  await expect(table.getByRole("link", { name: "Door dent", exact: true })).toHaveCount(0);
  await expect(table.getByRole("link", { name: "Rear bumper scrape", exact: true })).toBeVisible();
  await page.getByLabel("Search inspections").fill("no-such-inspection");
  await expect(page.getByText("No matching inspections")).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await page.getByLabel("Status").selectOption("draft");
  await expect(page.getByText("No matching inspections")).toBeVisible();
  await page.getByLabel("Status").selectOption("");

  // Dashboard statistics reflect the real data.
  await page.goto("/dashboard");
  await expect(stats.getByText("2", { exact: true }).first()).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Recent inspections" }).getByRole("listitem"),
  ).toHaveCount(2);

  // Delete with confirmation.
  await page.goto("/inspections");
  await page.getByRole("button", { name: "Delete Door dent" }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText("permanently deleted");
  await dialog.getByRole("button", { name: "Delete inspection" }).click();
  await expect(page.getByText("“Door dent” and its photos were deleted.")).toBeVisible();
  await expect(table.getByRole("link", { name: "Door dent", exact: true })).toHaveCount(0);
  await expect(table.getByRole("link", { name: "Rear bumper scrape", exact: true })).toBeVisible();

  // Logout ends the session server-side; protected pages redirect to sign-in.
  await signOut(page);
  await page.goto("/inspections");
  await expect(page).toHaveURL(/\/login\?next=%2Finspections/);

  // Sign back in and land on the requested page.
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("Sturdy-Lantern-58");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/inspections$/);
  await expect(
    page.getByRole("table").getByRole("link", { name: "Rear bumper scrape", exact: true }),
  ).toBeVisible();

  // Clean up through the UI as well.
  await page.goto(`/inspections/${id}`);
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete inspection" }).click();
  await expect(page).toHaveURL(/\/inspections$/);
  await expect(page.getByText("No inspections yet")).toBeVisible();
});
