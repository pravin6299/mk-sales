import { execFileSync } from "node:child_process";
import { expect, test } from "@playwright/test";

function django(...args: string[]) {
  return execFileSync(".venv/bin/python", ["manage.py", ...args], {
    cwd: "..", encoding: "utf8",
    env: { ...process.env, DJANGO_DEBUG: "1", DB_ENGINE: "sqlite", SANDBOX_LEDGER_ENABLED: "1" },
  }).trim();
}

test("local OIDC invitation, automation, and inquiry-to-payment journey", async ({ page }) => {
  test.setTimeout(60_000);
  const invite = django("provision_pilot", "OIDC Browser Studio", "browser-owner@example.test");
  await page.goto(invite);
  await expect(page.getByRole("heading", { name: "Accept workspace invitation" })).toBeVisible();
  await page.getByRole("button", { name: "Join workspace" }).click();
  await page.goto("/workspace-app/");
  await expect(page.getByRole("heading", { name: /^(Workspace overview|Dashboard)$/ })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Workspace", exact: true })).toContainText("OIDC Browser Studio");
  await page.getByRole("button", { name: "Automation Center" }).click();
  await page.getByRole("button", {name: "Configure Assign new lead", exact: true}).click();
  await page.getByLabel("Name", { exact: true }).fill("Assign browser lead");
  await page.getByLabel("Assignee", { exact: true }).selectOption({ index: 1 });
  await page.getByRole("button", { name: "Dry run", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Sample matches the rule.");
  await page.getByRole("button", { name: "Save automation" }).click();
  await expect(page.getByRole("dialog")).toContainText("Automation updated.");
  await page.getByRole("button", {name: "Close", exact: true}).click();
  await page.getByRole("button", { name: "Enable Assign browser lead" }).click();
  await expect(page.getByRole("button", { name: "Disable Assign browser lead" })).toBeVisible();

  await page.goto("/leads/new/");
  await page.getByLabel(/^Name:?$/).fill("Website browser inquiry");
  await page.getByLabel(/^Phone:?$/).fill("202-555-0167");
  await page.getByRole("button", { name: "Create lead" }).click();
  await expect(page.getByText("Website browser inquiry", { exact: true }).first()).toBeVisible();
  django("shell", "-c", [
    "from apps.platform_core.tasks import deliver_lead_created",
    "from apps.platform_core.models import OutboxEvent",
    "from apps.flowengine.tasks import run_due",
    "event = OutboxEvent.objects.get(agency__name='OIDC Browser Studio', type='lead.created')",
    "deliver_lead_created.run(event.pk)",
    "run_due.run()",
  ].join("; "));
  await page.goto("/workspace-app/");
  await page.getByRole("button", { name: "Automation Center" }).click();
  await expect(page.getByText(/Assign browser lead · succeeded/)).toBeVisible();
  await page.getByRole("button", {name: "Capture inquiry", exact: true}).click();
  const tomorrow = new Date(Date.now() + 86_400_000).toISOString().slice(0, 10);
  await page.getByLabel("Inquiry name").fill("Design prospect");
  await page.getByLabel("Inquiry phone").fill("202-555-0168");
  await page.getByLabel("Inquiry follow-up date").fill(tomorrow);
  await page.getByRole("button", { name: "Capture lead" }).click();
  await expect(page.getByRole("heading", {name: "Design prospect", exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Edit inquiry", exact: true}).click();
  await page.getByLabel("Email", {exact: true}).fill("design.prospect@example.test");
  await page.getByLabel("Requirements", {exact: true}).fill("Brand launch");
  await page.getByLabel("Notes", {exact: true}).fill("Client requested a launch concept.");
  await page.getByLabel("Assignee", {exact: true}).selectOption({index: 1});
  await page.getByRole("button", {name: "Save changes", exact: true}).click();
  await expect(page.getByText("Client requested a launch concept.", {exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Open a deal", exact: true}).click();
  await page.getByLabel("Deal name").fill("Creative package");
  await page.getByRole("button", { name: "Open deal" }).click();
  await page.getByLabel("Quotation description").fill("Creative design package");
  await page.getByLabel("Quotation amount").fill("125.00");
  await page.getByLabel("Expires on").fill(tomorrow);
  await page.getByRole("button", { name: "Save quotation version" }).click();
  await page.getByLabel("Client company").fill("Browser Design Client");
  await page.getByLabel("Project name").fill("Creative launch");
  await page.getByRole("button", { name: "Create client and project" }).click();
  await page.getByLabel("Task name").fill("Prepare concept");
  await page.getByRole("button", { name: "Assign task" }).click();
  await page.getByRole("button", { name: "Complete Prepare concept" }).click();
  await page.getByLabel("Deliverable description").fill("Concept version one");
  await page.getByRole("button", { name: "Submit deliverable version" }).click();
  await page.getByLabel("Client approval reference").fill("Fictional client recorded approval");
  await page.getByRole("button", { name: "Record client approval" }).click();
  await page.getByRole("button", { name: "Issue sandbox invoice" }).click();
  await page.getByLabel("Payment reference").fill("test-receipt-partial");
  await page.getByLabel("Payment amount").fill("25.00");
  await page.getByRole("button", { name: "Record sandbox payment" }).click();
  await expect(page.getByText("INR 125.00 · Balance INR 100.00")).toBeVisible();
  await page.locator("summary").filter({hasText: /^Credit or cancel invoice$/}).click();
  await page.getByLabel("Credit reference").fill("fixture-credit-1");
  await page.getByLabel("Credit reason").fill("Scope adjustment");
  await page.getByLabel("Credit amount").fill("10.00");
  await page.getByRole("button", {name: "Post sandbox credit"}).click();
  await expect(page.getByText("INR 125.00 · Balance INR 90.00")).toBeVisible();
  await page.getByLabel("Payment reference").fill("test-receipt-final");
  await page.getByLabel("Payment amount").fill("90.00");
  await page.getByRole("button", { name: "Record sandbox payment" }).click();
  await expect(page.getByText("INR 125.00 · Balance INR 0.00")).toBeVisible();
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in", exact: true })).toBeVisible();
});

test("rejects an invalid ID token signature", async ({ page }) => {
  const armed = await page.request.post("http://127.0.0.1:8765/fixture/next-invalid-signature");
  expect(armed.ok()).toBeTruthy();
  await page.goto("/auth/oidc/start/");
  await expect(page.getByText("Sign-in could not be verified.")).toBeVisible();
  const session = await page.request.get("/api/v1/session");
  expect(session.status()).toBe(401);
});
