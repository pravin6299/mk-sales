import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

test("an invited client at mobile width directly approves the shared version", async ({page}) => {
  const path = execFileSync(".venv/bin/python", ["manage.py", "shell"], {
    cwd: "..", encoding: "utf8", input: readFileSync("../tests/fixtures/client_portal_browser.py", "utf8"),
    env: {...process.env, DJANGO_DEBUG: "1", DB_ENGINE: "sqlite"},
  }).trim().split("\n").at(-1)!;
  const fixture = await page.request.post("http://127.0.0.1:8765/fixture/next-client");
  expect(fixture.ok()).toBeTruthy();
  await page.setViewportSize({width: 390, height: 844});
  await page.goto(path);
  await page.getByRole("button", {name: "Join workspace"}).click();
  await expect(page.getByRole("heading", {name: "Client portal"})).toBeVisible();
  await expect(page.getByRole("heading", {name: "Brand concept · v1"})).toBeVisible();
  await expect(page.getByRole("button", {name: "Deals and delivery"})).toHaveCount(0);
  await page.getByLabel("Decision notes").fill("Client accepts this version.");
  await page.getByRole("button", {name: "Submit decision"}).click();
  await expect(page.getByText("Client decision · approved · Client accepts this version.")).toBeVisible();
  if (process.env.AGENCYFLOW_CAPTURE_DIR) {
    await page.screenshot({path: `${process.env.AGENCYFLOW_CAPTURE_DIR}/client-portal-mobile.png`, fullPage: true});
  }
});
