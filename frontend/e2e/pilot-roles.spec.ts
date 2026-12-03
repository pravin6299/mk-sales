import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { randomBytes } from "node:crypto";
import { expect, test } from "@playwright/test";

test("pilot finance and designer see scoped ledgers and personal work", async ({page}) => {
  test.setTimeout(150_000);
  const password = randomBytes(20).toString("hex");
  execFileSync(".venv/bin/python", ["manage.py", "seed_pilot_readiness", "--outdoor"], {
    cwd: "..", encoding: "utf8",
    env: {...process.env, DJANGO_DEBUG: "1", DB_ENGINE: "sqlite", SANDBOX_LEDGER_ENABLED: "1", AGENCYFLOW_PILOT_PASSWORD: password},
  });
  async function signIn(username: string) {
    if (!page.url().endsWith("/login/")) await page.goto("/login/");
    await page.getByLabel(/^Username:?$/).fill(username);
    await page.getByLabel(/^Password:?$/).fill(password);
    await Promise.all([
      page.waitForURL((url) => url.pathname !== "/login/"),
      page.getByRole("button", {name: "Sign in", exact: true}).click(),
    ]);
    await page.goto("/workspace-app/");
  }

  execFileSync(".venv/bin/python", ["manage.py", "shell", "-c", [
    "from django.contrib.auth import get_user_model",
    "from apps.agencies.models import Agency, Membership",
    "restricted = Agency.objects.create(name='ZZ restricted browser lab')",
    "Membership.objects.create(agency=restricted, user=get_user_model().objects.get(username='pilot-owner'), role='owner')",
  ].join("; ")], {cwd: "..", env: {...process.env, DJANGO_DEBUG: "1", DB_ENGINE: "sqlite"}});
  await signIn("pilot-owner");
  const switcher = page.getByRole("combobox", {name: "Workspace", exact: true});
  await switcher.selectOption({label: "ZZ restricted browser lab"});
  await expect(page.getByRole("button", {name: "Sales Pipeline", exact: true})).toHaveCount(0);
  await page.reload();
  await expect(switcher.locator("option:checked")).toHaveText("ZZ restricted browser lab");
  await switcher.selectOption({label: "AgencyFlow Pilot Lab"});
  await page.getByRole("navigation", {name: "Workspace navigation"}).getByRole("button", {name: "Projects", exact: true}).click();
  await page.getByLabel("Search projects").fill("Juniper");
  await page.getByRole("button", {name: "Find records", exact: true}).click();
  await expect(page.getByRole("row").filter({hasText: "Bluebird"})).toHaveCount(0);
  await page.getByRole("button", {name: "Juniper Brand Design", exact: true}).click();
  await expect(page.getByRole("heading", {name: "Juniper Brand Design", exact: true})).toBeVisible();
  const projectLink = page.url();
  await page.reload();
  await expect(page.getByRole("heading", {name: "Juniper Brand Design", exact: true})).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("heading", {name: "Projects", exact: true})).toBeVisible();
  await page.goForward();
  await expect(page).toHaveURL(projectLink);

  await page.getByLabel("Search workspace").fill("Juniper Studio");
  await page.getByRole("button", {name: "Search", exact: true}).click();
  await page.getByRole("button", {name: "Juniper Studio · Client"}).press("Enter");
  await expect(page.getByRole("heading", {name: "Juniper Studio"})).toBeFocused();
  await page.getByRole("button", {name: "Work", exact: true}).press("Enter");
  await expect(page.getByText("Creative proof v2 with brand mark", {exact: true}).last()).toBeVisible();
  if (process.env.AGENCYFLOW_CAPTURE_DIR) {
    await page.screenshot({path: `${process.env.AGENCYFLOW_CAPTURE_DIR}/client-profile-desktop.png`, fullPage: true});
  }
  await page.setViewportSize({width: 360, height: 800});
  expect(await page.locator("html").evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual(360);
  await page.setViewportSize({width: 1280, height: 800});
  const axe = process.env.AGENCYFLOW_AXE_FILE;
  if (axe) {
    const checks: {screen: string; violations: unknown}[] = [];
    async function inspect(screen: string) {
      await expect(page.getByRole("status").filter({hasText: /^Loading/})).toHaveCount(0);
      await page.addScriptTag({path: axe!});
      const violations = await page.evaluate(async () => {
        const scanner = Reflect.get(window, "axe");
        const results = await scanner.run({runOnly: {type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]}});
        return results.violations.map(({id, nodes}: {id: string; nodes: {target: string[]}[]}) =>
          ({id, targets: nodes.map((node) => node.target)}));
      });
      checks.push({screen, violations});
      if (process.env.AGENCYFLOW_CAPTURE_DIR) {
        const filename = screen.toLowerCase().replaceAll(" ", "-");
        await page.screenshot({path: `${process.env.AGENCYFLOW_CAPTURE_DIR}/audit-${filename}.png`, fullPage: true});
      }
    }
    await inspect("Client profile");
    for (const [label, heading] of [
      ["Dashboard", /overview|dashboard/i], ["Sales Pipeline", /sales pipeline/i],
      ["Today’s Work", /my work/i], ["Reports", /^reports$/i],
      ["Campaigns and content", /campaign/i], ["Inbox", /inbox/i],
      ["Vendors and procurement", /vendor|procurement/i], ["Customer ledger", /customer ledger/i],
      ["Project profitability", /project profitability/i], ["Integration Center", /integration center/i],
      ["Automation Center", /automation/i],
    ] as const) {
      const tab = page.getByRole("button", {name: label, exact: true});
      if (await tab.count()) {
        await tab.click();
        await expect(page.getByRole("heading", {name: heading, level: 1})).toBeVisible();
        await inspect(label);
      }
    }
    if (process.env.AGENCYFLOW_A11Y_REPORT) {
      writeFileSync(process.env.AGENCYFLOW_A11Y_REPORT, JSON.stringify(checks, null, 2));
    }
  }
  await page.getByRole("button", {name: "Customer ledger"}).click();
  await page.getByRole("button", {name: "Juniper Brand Design", exact: true}).click();
  await page.getByText(/Payment pilot-payment/).click();
  await page.getByLabel("Refund reference").fill("juniper-pilot-refund");
  await page.getByLabel("Refund amount").fill("40");
  await page.getByLabel("Refund reason").fill("Pilot scope reduction");
  await page.getByLabel("Apply an equal invoice credit on approval").check();
  await page.getByRole("button", {name: "Request sandbox refund"}).click();
  await expect(page.getByText(/Awaiting independent approval.*Pilot scope reduction/)).toBeVisible();
  await page.getByLabel("Refund reference").fill("juniper-pilot-decline");
  await page.getByLabel("Refund amount").fill("10");
  await page.getByLabel("Refund reason").fill("Duplicate pilot adjustment");
  await page.getByRole("button", {name: "Request sandbox refund"}).click();
  await expect(page.getByText(/Awaiting independent approval.*Duplicate pilot adjustment/)).toBeVisible();
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", {name: "Sign out"}).click();
  await page.waitForURL("**/login/");
  await expect(page.getByRole("heading", {name: "Sign in", exact: true})).toBeVisible();

  await signIn("pilot-finance");
  await page.getByRole("button", {name: "Customer ledger"}).click();
  await page.getByRole("button", {name: "Juniper Brand Design", exact: true}).click();
  await page.getByText(/Payment pilot-payment/).click();
  await page.getByRole("listitem").filter({hasText: "Pilot scope reduction"}).getByRole("button", {name: "Approve refund"}).click();
  await expect(page.getByText("INR 975.00 · Collected 935.00 · Outstanding 0.00")).toBeVisible();
  await expect(page.getByText(/Credit 40.00 · Pilot scope reduction/)).toBeVisible();
  const duplicate = page.getByRole("listitem").filter({hasText: "Duplicate pilot adjustment"});
  await duplicate.getByText("Reject refund", {exact: true}).click();
  await duplicate.getByLabel("Rejection reason").fill("Duplicate request");
  await duplicate.getByRole("button", {name: "Confirm rejection"}).click();
  await expect(duplicate.getByText("Duplicate request", {exact: true})).toBeVisible();
  await expect(duplicate).not.toContainText("Linked credit");
  if (process.env.AGENCYFLOW_CAPTURE_DIR) {
    await page.screenshot({path: `${process.env.AGENCYFLOW_CAPTURE_DIR}/sandbox-refund-desktop.png`, fullPage: true});
  }
  await page.getByLabel("Project", {exact: true}).selectOption({label: "Bluebird Studio · Bluebird Print Launch"});
  await expect(page.getByText("INR 975.00 · Collected 400.00 · Outstanding 575.00")).toBeVisible();
  if (process.env.AGENCYFLOW_CAPTURE_DIR) {
    await page.screenshot({path: `${process.env.AGENCYFLOW_CAPTURE_DIR}/customer-ledger-desktop.png`, fullPage: true});
  }
  const settlement = page.locator("details").filter({has: page.getByText("Record sandbox payment", {exact: true})});
  await settlement.locator("summary").click();
  await settlement.getByLabel("Reference", {exact: true}).fill("bluebird-final-payment");
  await settlement.getByLabel("Amount", {exact: true}).fill("575");
  await settlement.getByRole("button", {name: "Save payment"}).click();
  await expect(page.getByText("INR 975.00 · Collected 975.00 · Outstanding 0.00")).toBeVisible();
  await page.getByLabel("Project", {exact: true}).selectOption({label: "Maple Studio · Maple Cancellation"});
  await expect(page.getByText(/Cancellation 975\.00/)).toBeVisible();
  await page.getByRole("button", {name: "Project profitability"}).click();
  await page.getByRole("button", {name: "Bluebird Print Launch", exact: true}).click();
  await expect(page.getByText("Gross profit on invoiced revenue")).toBeVisible();
  await expect(page.getByText("INR 795.00", {exact: true})).toBeVisible();
  if (process.env.AGENCYFLOW_CAPTURE_DIR) {
    await page.screenshot({path: `${process.env.AGENCYFLOW_CAPTURE_DIR}/project-profitability-desktop.png`, fullPage: true});
  }
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", {name: "Sign out"}).click();
  await page.waitForURL("**/login/");
  await expect(page.getByRole("heading", {name: "Sign in", exact: true})).toBeVisible();

  await signIn("pilot-designer");
  await expect(page.getByRole("heading", {name: "My Work"})).toBeVisible();
  await expect(page.getByRole("button", {name: "Customer ledger"})).toHaveCount(0);
  await expect(page.getByText(/Juniper Brand Design/)).toBeVisible();
  await expect(page.getByText(/Meadow Search Campaign/)).toHaveCount(0);
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", {name: "Sign out"}).click();
  await page.waitForURL("**/login/");
  await signIn("pilot-client");
  await page.getByText("Support requests", {exact: true}).click();
  await page.getByLabel("Support subject").fill("Juniper color proof");
  await page.getByLabel("Support message").fill("Can you confirm the final brand color proof?");
  await page.getByRole("button", {name: "Send support request"}).click();
  await expect(page.getByText("Juniper color proof · Open")).toBeVisible();
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", {name: "Sign out"}).click();
  await page.waitForURL("**/login/");
  await signIn("pilot-owner");
  await page.getByLabel("Search workspace").fill("Juniper Brand Design");
  await page.getByRole("button", {name: "Search", exact: true}).click();
  await page.getByRole("button", {name: "Juniper Brand Design · Project", exact: true}).click();
  await page.getByRole("button", {name: "Open workflow"}).click();
  await page.getByRole("button", {name: "Client portal", exact: true}).click();
  await page.getByRole("button", {name: "Support", exact: true}).click();
  await page.getByLabel("Reply to Juniper color proof").fill("The approved second version is the final proof.");
  await page.getByRole("button", {name: "Reply and resolve"}).click();
  await expect(page.getByText("Juniper color proof · Resolved")).toBeVisible();
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", {name: "Sign out"}).click();
  await page.waitForURL("**/login/");
  await signIn("pilot-client");
  await page.getByText("Support requests", {exact: true}).click();
  await expect(page.getByText("Agency reply · The approved second version is the final proof.")).toBeVisible();
  if (process.env.AGENCYFLOW_CAPTURE_DIR) {
    await page.setViewportSize({width: 390, height: 850});
    await page.screenshot({path: `${process.env.AGENCYFLOW_CAPTURE_DIR}/client-support-mobile.png`, fullPage: true});
  }

});
