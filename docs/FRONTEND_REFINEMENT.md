# AgencyFlow frontend refinement

[Open the local sandbox](http://127.0.0.1:5174/login/). Use the existing [demo accounts](OWNER_UAT.md#accounts).

## Functionality map

Routes below are under `/workspace-app/#/`. The workspace selector writes the workspace query parameter for subsequent navigation. Page and record links use browser history. API authorization stays independent of the route and menu.

| Group | Page and route | Connected functionality |
| --- | --- | --- |
| Workspace | Dashboard `overview`, Today’s Work `tasks`, Inbox `inbox[/id]` | Owner reporting and attention lists, role entry points, assigned tasks and existing conversation controls |
| Sales & CRM | Leads `leads`, Sales Pipeline `journey`, Quotations `quotations`, Clients `clients` | Searchable server-paged directories, supported pipeline stages, version history, inquiry capture, follow-up, quotation and conversion |
| Sales record actions | `leads/new`, `journey/new`, `journey/<deal>`, `quotations/<deal>` | Existing inquiry, scheduling, deal, quote and conversion commands |
| Operations | Projects `projects`, Campaigns `campaigns[/id]`, Creative & Approvals `creative[/deal]` | Project profiles, campaign workflows and submitted creative; project work grouped into Tasks, Creative, Client portal and Billing |
| Connected records | `profile/<kind>/<id>` | Lead, client, project, campaign, employee and vendor profiles, paged related records and links to authorized workflows |
| Business Management | `procurement[/id]`, `ledger[/project]`, `costing[/project]`, `team`, `reports` | Vendors and purchase orders, customer ledger and recurring schedules, costing, staff profiles and date-filtered reporting |
| Workspace Tools | `automation`, `integrations`, `help` | Native templates grouped by purpose, existing advanced Flow editor, sandbox connection management and a searchable role-aware guide |
| Client | Workspace entry for an invited client | Only the existing authorized portal; shared projects, exact-version approval, billing and private support |
| Existing web pages | `/notifications/`, `/login/`, invitation routes | Existing notification history, account entry and scoped invitations |

## Preservation and known limits

The directory and overview changes are read surfaces over existing workspace scopes. The entitlement and permission checks are still enforced on the server. All writes continue through the existing journey, ledger, procurement, portal, automation and integration commands. The existing sandbox database, role accounts and encryption keys were retained when reloading the application. No database migrations were added for the frontend restructure.

Directories cover leads, deals, quotation versions, clients, projects, submitted creative and team. Campaign, vendor and finance workspaces still use their existing selectors with linkable selections. The pipeline reflects recorded deals, saved quotations and converted projects. It does not imply drag-and-drop stages, e-signatures or send tracking. The dashboard shows actual due work, financial balances and reviewed profitability. It has no cross-module unified activity feed. Project section selection and directory filters are local UI state. Administrative Settings and guided tours remain outside the implemented routes.

External blockers remain production OIDC and provider verification, live payments and finance policy approval, statutory GST, and hosted capacity and recovery drills. Owner sign-off and manual assistive-technology testing remain pending. Release 3 has not started.

## Before and after

| Area | Before | After |
| --- | --- | --- |
| Owner dashboard | [Previous dashboard](owner-uat-screenshots/owner-dashboard.png) | [Unified dashboard](frontend-refinement/dashboard.png) |
| Sales | [Combined deals and delivery](owner-uat-screenshots/deals-and-delivery.png) | [Leads](frontend-refinement/leads.png), [Pipeline](frontend-refinement/pipeline.png), [Quotations](frontend-refinement/quotations.png), [Clients](frontend-refinement/clients.png) |
| Delivery | [Combined workflow](owner-uat-screenshots/deals-and-delivery.png) | [Projects](frontend-refinement/projects.png), [Project profile](frontend-refinement/project-profile.png), [Task workflow](frontend-refinement/delivery-workflow.png) |
| Finance | [Previous ledger](owner-uat-screenshots/customer-ledger.png) | [Finance workspace](frontend-refinement/finance.png) |
| Support | [Previous client portal](owner-uat-screenshots/client-portal-mobile.png) | [Client portal on mobile](frontend-refinement/client-mobile.png), [Help Center](frontend-refinement/help.png) |

Other running screens include [campaigns](frontend-refinement/campaigns.png), [inbox](frontend-refinement/inbox.png), [procurement](frontend-refinement/procurement.png), [FlowEngine](frontend-refinement/automation.png), [integrations](frontend-refinement/integrations.png) and [mobile navigation](frontend-refinement/mobile-navigation.png).

## Reproduce verification

From the project root, use the project virtual environment and Node 22.12 or later.

```bash
npm run build --prefix frontend
npm run test --prefix frontend
env -u PYTHONPATH DJANGO_DEBUG=1 DJANGO_ALLOWED_HOSTS=testserver DB_ENGINE=sqlite \
  PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p django -q
```

For the PostgreSQL run, configure a disposable database through `POSTGRES_*`, omit `DB_ENGINE` and run the same pytest command. For the browser matrix, keep ports 5173, 8000 and 8765 free. The running owner sandbox remains on 5174 and 8001.

```bash
cd frontend
npx playwright install chromium firefox webkit
for browser in chromium firefox webkit; do
  AGENCYFLOW_BROWSER="$browser" SQLITE_PATH="$(mktemp /tmp/agencyflow-ui-test.XXXXXX)" \
    npm run test:e2e -- --reporter=line
done
```

The Playwright fixture uses only loopback services and synthetic credentials. It covers the existing inquiry-to-payment flow, permissions, automation, procurement, portal approval and support. The pilot test also checks directory search, record reload, browser Back and Forward, and workspace switching. Set `AGENCYFLOW_AXE_FILE` to the path of axe-core 4.10.3 for the optional automated accessibility sweep.

### Actual results

PostgreSQL passed 56 tests and 20 subtests, including directory paging, visibility and status checks, with no migration drift. SQLite passed 51 tests and 20 subtests with five PostgreSQL-specific skips. The frontend build and Vitest passed. Each browser passed eight Playwright scenarios across Chromium, Firefox and WebKit. A separate axe-core scan against the running sandbox reported zero violations on 18 sampled owner pages. A deliberate keyboard check opened mobile navigation, focused its close button and returned focus to Menu on Escape. These checks are evidence for owner acceptance and do not establish full accessibility conformance.

## Commercial usability pass

[Open the Operations Lab directly](http://127.0.0.1:5174/workspace-app/?workspace=6c0f34d8-5a94-41e6-96e0-4a92456a8aaa#/overview). Sign in using the existing [pilot credentials](OWNER_UAT.md#accounts). From another workspace select **Pilot Operations Lab**. A clean database can recreate the same types of records with `.venv/bin/python manage.py seed_operations_lab` after creating the six pilot cases. The actual workspace ID will differ on a fresh database.

| Area | Usable from the interface |
| --- | --- |
| Owner dashboard | Date presets, open/quoted/converted pipeline counts, follow-ups, overdue and upcoming tasks, pending client reviews, recent scoped activity, automation health and financial reporting. Period collections and current receivables/payables are separate. |
| Leads and clients | Contact and assignment columns, requirements and notes, scoped lead editing and archiving before deal creation, client company/contact edits and associated finance where authorized. |
| Quotes and projects | Direct access to exact saved quote versions. Progress is based on completed tasks, with the next open task date and most recent creative review. Campaign manager appears when a campaign provides one. |
| Campaigns, suppliers and finance | Searchable directories open record workspaces. Finance displays invoice status, balances, payment, credit and refund controls, and recurring schedules. Vendor and campaign selectors remain available inside their detail workspaces. |
| Profile | Overview, Work, Finance, Activity and Documents appear only when applicable. The overview displays related work immediately. The timeline merges authorized audit and execution entries by date. |
| Automation | Template gallery, compact setup dialog, minutes/hours/days delay input, dry run, activation, execution history and the existing advanced editor, retry and emergency pause controls. |
| Demo dataset | Separate Operations Lab includes unassigned inquiries, due work, open quotes, overdue and upcoming tasks, pending approval, issued supplier order, unpaid and partially paid invoices. The successful and expired executions were produced by the native engine with a simulated deadline in the seed command. |

The application still lacks independently assigned project managers and project-level deadlines. The displayed campaign manager and next task due date are existing data, with distinct labels. Activity uses supported audit records rather than a full communications archive. Platform-level settings, hosted readiness, production integrations, statutory GST and full assistive-technology sign-off remain open. No schema migration was needed for this pass.

### Running screenshots

[Dashboard](commercial-ux/dashboard.png) · [Leads](commercial-ux/leads.png) · [Lead profile](commercial-ux/lead-profile.png) · [Lead editor](commercial-ux/lead-editor.png) · [Pipeline](commercial-ux/pipeline.png) · [Quotations](commercial-ux/quotations.png) · [Clients](commercial-ux/clients.png) · [Client profile](commercial-ux/client-profile.png) · [Projects](commercial-ux/projects.png) · [Project profile](commercial-ux/project-profile.png) · [Campaigns](commercial-ux/campaigns.png) · [Team](commercial-ux/team.png) · [Vendors](commercial-ux/vendors.png) · [Finance](commercial-ux/finance.png) · [Automation templates](commercial-ux/automation-templates.png) · [Mobile client portal](commercial-ux/client-mobile.png).

### Live owner acceptance evidence

The fresh acceptance case **Visible UAT Inquiry 72196** was captured and completed through visible UI controls in the Operations Lab. The original pilot cases were untouched. A revised INR 1,200.00 quotation was accepted and converted after retrieval of its first saved version. The settled sandbox invoice shows the INR 400.00 and INR 800.00 payments. The reviewed INR 200.00 direct expense gives INR 1,000.00 profitability and 83.33% gross margin.

[Settled invoice](commercial-ux/fresh-settled-invoice.png) · [Reviewed profitability](commercial-ux/fresh-profitability.png).
