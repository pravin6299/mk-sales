import { expect, test } from "@playwright/test";

test("sign-in screen and mobile layout", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/workspace-app/");
  await expect(page.getByRole("heading", { name: "Sign in to your workspace" })).toBeVisible();
  await page.getByRole("link", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Sign in", exact: true })).toBeVisible();
});

test("shows authorized workspace metrics and signs out", async ({ page }) => {
  const credentials = `browser-user-${Date.now()}`;
  await page.goto("/signup/");
  await page.getByLabel("Username").fill(credentials);
  await page.getByLabel(/^Password:?$/).fill("local-browser-test-password-67534");
  await page.getByLabel("Password confirmation").fill("local-browser-test-password-67534");
  await page.getByRole("button", { name: "Sign up" }).click();
  // The existing template workspace form lives on the Django origin during development.
  await page.getByLabel("Agency name").fill("Browser Test Studio");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await page.goto("/workspace-app/");
  await expect(page.getByRole("heading", { name: /^(Workspace overview|Dashboard)$/ })).toBeVisible();
  await expect(page.getByText(/^(Total leads|Leads received)$/)).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Workspace", exact: true })).toContainText("Browser Test Studio");
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in", exact: true })).toBeVisible();
});

test("keyboard can reach the workspace entry", async ({page}) => {
  await page.goto("/workspace-app/");
  await expect(page.getByRole("link", {name: "Sign in", exact: true})).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", {name: "Skip to content"})).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", {name: "Sign in", exact: true})).toBeFocused();
});
