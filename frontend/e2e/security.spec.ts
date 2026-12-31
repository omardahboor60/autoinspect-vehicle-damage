import { expect, test } from "@playwright/test";

import {
  API_ORIGIN,
  createInspectionViaUi,
  loginViaUi,
  registerViaUi,
  signOut,
  uniqueEmail,
} from "./helpers";

test("anonymous visitors are redirected to sign-in", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login\?next=%2Fdashboard$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("invalid login shows a generic error and stays signed out", async ({ page }) => {
  const email = uniqueEmail("badlogin");
  await registerViaUi(page, "Bad Login", email);
  await signOut(page);

  await loginViaUi(page, email, "Wrong-Password-99");
  await expect(page.getByRole("alert").filter({ hasText: "Could not sign in" })).toContainText(
    "Email or password is incorrect",
  );
  await expect(page).toHaveURL(/\/login$/);

  // The same message for an account that does not exist (no account enumeration).
  await loginViaUi(page, uniqueEmail("nobody"), "Wrong-Password-99");
  await expect(page.getByRole("alert").filter({ hasText: "Could not sign in" })).toContainText(
    "Email or password is incorrect",
  );
});

test("registration validates the password policy in the browser", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Weak Password");
  await page.getByLabel("Email").fill(uniqueEmail("weak"));
  await page.getByLabel("Password", { exact: true }).fill("short");
  await page.getByLabel("Confirm password").fill("short");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Use at least 10 characters.")).toBeVisible();
  await expect(page).toHaveURL(/\/register$/);

  // Password visibility toggle.
  const field = page.getByLabel("Password", { exact: true });
  await expect(field).toHaveAttribute("type", "password");
  await page.getByRole("button", { name: "Show password" }).first().click();
  await expect(field).toHaveAttribute("type", "text");
});

test("invalid photo files are rejected before upload", async ({ page }) => {
  await registerViaUi(page, "Upload Checker", uniqueEmail("upload"));
  await page.goto("/inspections/new");
  await page.locator('input[type="file"]').setInputFiles([
    { name: "fake.jpg", mimeType: "image/jpeg", buffer: Buffer.from("this is not an image") },
    { name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("hello") },
  ]);
  const alert = page.getByRole("alert").filter({ hasText: "files were not added" });
  await expect(alert).toContainText("fake.jpg");
  await expect(alert).toContainText("could not be read as an image");
  await expect(alert).toContainText("Unsupported format");

  // Saving without photos is blocked.
  await page.getByRole("button", { name: "Save inspection" }).click();
  await expect(page.getByText("Add at least one photo of the vehicle.")).toBeVisible();
});

test("an ended session sends the user back to sign-in", async ({ page, context }) => {
  await registerViaUi(page, "Session Ender", uniqueEmail("expiry"));
  // Simulate expiry/revocation: the browser no longer holds valid session cookies.
  await context.clearCookies();
  await page.getByRole("link", { name: "Inspections", exact: true }).first().click();
  await expect(page).toHaveURL(/\/login\?next=%2Finspections&reason=expired$/);
  await expect(page.getByText("Your session has ended")).toBeVisible();
});

test("backend outage is reported instead of showing empty data", async ({ page }) => {
  await registerViaUi(page, "Outage Viewer", uniqueEmail("outage"));
  await page.route(`${API_ORIGIN}/**`, (route) => route.abort("connectionrefused"));
  await page.reload();
  await expect(page.getByRole("heading", { name: "The backend is not reachable" })).toBeVisible();
  await page.unroute(`${API_ORIGIN}/**`);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Dashboard" })).toBeVisible();
});

test("two users cannot see each other's inspections", async ({ page }) => {
  const alice = uniqueEmail("alice");
  await registerViaUi(page, "Alice Owner", alice);
  const id = await createInspectionViaUi(page, {
    title: "Alice private inspection",
    make: "Kia",
    photos: 1,
    seed: 7,
  });
  const photoUrl = `${API_ORIGIN}/api/v1/inspections/${id}/images`;
  await signOut(page);

  await registerViaUi(page, "Bob Other", uniqueEmail("bob"));
  // Bob's history does not include Alice's inspection.
  await page.goto("/inspections");
  await expect(page.getByText("No inspections yet")).toBeVisible();
  // Opening Alice's inspection URL directly reveals nothing.
  await page.goto(`/inspections/${id}`);
  await expect(page.getByRole("heading", { name: "Inspection not found" })).toBeVisible();
  await expect(page.getByText("Alice private inspection")).toHaveCount(0);
  // The API itself refuses Bob (404, not 403, so existence is not revealed).
  const res = await page.request.get(photoUrl);
  expect(res.status()).toBe(404);
});
