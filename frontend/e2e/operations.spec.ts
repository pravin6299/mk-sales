import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

test("owner uses campaign planning, mock inbox, reporting and workflow drafts at tablet width", async ({page}) => {
  test.setTimeout(140_000);
  const invite = execFileSync(".venv/bin/python", ["manage.py", "shell"], {
    cwd: "..", encoding: "utf8", input: readFileSync("../tests/fixtures/operations_browser.py", "utf8"),
    env: {...process.env, DJANGO_DEBUG: "1", DB_ENGINE: "sqlite", SANDBOX_LEDGER_ENABLED: "1"},
  }).trim().split("\n").at(-1)!;
  await page.setViewportSize({width: 1060, height: 1024});
  await page.goto(invite);
  await page.getByRole("button", {name: "Join workspace"}).click();
  await page.goto("/workspace-app/");
  await page.getByRole("combobox", {name: "Workspace", exact: true}).selectOption({label: "Operations Browser Studio"});
  await page.getByRole("button", {name: "Campaigns and content"}).click();
  await page.getByRole("button", {name: "Create campaign", exact: true}).click();
  await page.getByLabel("Campaign title").fill("Tablet campaign");
  await page.getByLabel("Campaign objective").fill("Generate qualified leads");
  await page.getByLabel("Campaign type").fill("Social media");
  await page.getByLabel("Estimated budget").fill("250.00");
  const today = new Date().toISOString().slice(0, 10);
  await page.getByLabel("Start date", {exact: true}).fill(today);
  await page.getByLabel("End date", {exact: true}).fill(today);
  await page.getByRole("button", {name: "Save campaign"}).click();
  await expect(page.getByRole("heading", {name: "Tablet campaign"})).toBeVisible();
  await page.getByRole("button", {name: "week", exact: true}).click();
  await expect(page.getByRole("button", {name: "week", exact: true})).toHaveAttribute("aria-pressed", "true");

  await page.getByRole("button", {name: "Inbox", exact: true}).click();
  await page.getByText("Record conversation", {exact: true}).click();
  await page.getByLabel("Conversation title").fill("Browser email inquiry");
  await page.getByLabel("Channel").selectOption("email");
  await page.getByLabel("Incoming message").fill("Is a campaign available?");
  await page.getByRole("button", {name: "Save conversation"}).click();
  await page.getByLabel("Mock reply").fill("Local test only.");
  await page.getByLabel("Confirm consent for this test delivery").check();
  await page.getByRole("button", {name: "Run mock delivery"}).click();
  await expect(page.getByText("Local test only.", {exact: true})).toBeVisible();

  await page.getByRole("button", {name: "Vendors and procurement"}).click();
  await page.getByRole("button", {name: "Add vendor", exact: true}).click();
  await page.getByLabel("Company").fill("Tablet print supplier");
  await page.getByLabel("Category").fill("Print");
  await page.locator("form").filter({has: page.getByLabel("Company", {exact: true})}).getByRole("button", {name: "Add vendor", exact: true}).click();
  await page.getByRole("combobox", {name: "Vendor", exact: true}).selectOption({label: "Tablet print supplier"});
  await page.locator("summary").filter({hasText: /^Record multi-line vendor quotation$/}).click();
  await page.getByLabel("Quote description").fill("Print run");
  await page.locator('input[name="description-1"]').fill("Flyers");
  await page.locator('input[name="price-1"]').fill("20.00");
  await page.locator('input[name="description-2"]').fill("Poster");
  await page.locator('input[name="price-2"]').fill("35.00");
  const nextDay = new Date(Date.now() + 86_400_000).toISOString().slice(0, 10);
  await page.getByLabel("Quote expiry").fill(nextDay);
  await page.getByRole("button", {name: "Save multi-line quotation", exact: true}).click();
  await page.locator("summary").filter({hasText: /^Draft purchase order$/}).click();
  await page.getByLabel("Delivery due").fill(nextDay);
  await page.getByRole("button", {name: "Draft purchase order", exact: true}).click();
  await page.getByRole("button", {name: "Approve and issue order"}).click();
  await page.locator("summary").filter({hasText: /^Record line delivery$/}).click();
  const receipt = page.locator("details").filter({has: page.locator("summary").filter({hasText: /^Record line delivery$/})});
  await receipt.getByLabel("Reference", {exact: true}).fill("tablet-delivery");
  await receipt.getByLabel("Accepted", {exact: true}).fill("1");
  await receipt.getByRole("button", {name: "Record line delivery", exact: true}).click();
  await expect(page.getByText(/Received 1 of 2/)).toBeVisible();

  await page.getByLabel("Search workspace").fill("Tablet print");
  await page.getByRole("button", {name: "Search", exact: true}).click();
  await page.getByRole("button", {name: "Tablet print supplier · Vendor"}).click();
  await expect(page.getByRole("heading", {name: "Tablet print supplier"})).toBeVisible();
  await page.getByRole("button", {name: "Open workflow"}).click();
  await expect(page.getByText(/Received 1 of 2/)).toBeVisible();
  if (process.env.AGENCYFLOW_CAPTURE_DIR) {
    await page.screenshot({path: `${process.env.AGENCYFLOW_CAPTURE_DIR}/procurement-tablet.png`, fullPage: true});
  }

  await page.getByRole("button", {name: "Integration Center"}).click();
  await page.getByLabel("Integration provider").selectOption("whatsapp");
  await page.getByRole("button", {name: "Add sandbox connection"}).click();
  await expect(page.getByText("Meta WhatsApp Cloud · Mock · Enabled", {exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Test connection"}).last().click();
  await expect(page.getByText("Mock transport test passed. No external request was sent.")).toBeVisible();

  await page.setViewportSize({width: 1440, height: 1000});
  await page.getByRole("button", {name: "Reports", exact: true}).click();
  await expect(page.getByText("Campaigns in period", {exact: true})).toBeVisible();
  await expect(page.getByRole("link", {name: "Export period CSV"})).toBeVisible();
  if (process.env.AGENCYFLOW_CAPTURE_DIR) {
    await page.screenshot({path: `${process.env.AGENCYFLOW_CAPTURE_DIR}/owner-dashboard-desktop.png`, fullPage: true});
  }

  await page.getByRole("button", {name: "Automation Center"}).click();
  await page.getByRole("button", {name: "Open visual editor"}).click();
  await page.getByLabel("Workflow name").fill("Tablet draft");
  await page.getByRole("button", {name: "Add trigger"}).click();
  await page.getByRole("button", {name: "Save draft"}).click();
  await expect(page.getByText("Draft saved.", {exact: true})).toBeVisible({timeout: 20_000});
  if (process.env.AGENCYFLOW_CAPTURE_DIR) {
    await page.screenshot({path: `${process.env.AGENCYFLOW_CAPTURE_DIR}/flowengine-desktop.png`, fullPage: true});
  }
});
