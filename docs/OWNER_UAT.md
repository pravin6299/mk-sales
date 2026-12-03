# AgencyFlow owner acceptance

Open [AgencyFlow sign-in](http://127.0.0.1:5174/login/) on this computer. The [workspace](http://127.0.0.1:5174/workspace-app/) uses the disposable **AgencyFlow Pilot Lab** database. Accounts and balances are synthetic. Record only fictional names, contact details and files.

## Accounts

The running fixture uses the shared local password `AgencyFlow-UAT-26!Sandbox`. These accounts are scoped to the sandbox.

| Username | Role | First check |
| --- | --- | --- |
| `pilot-owner` | Owner | Owner dashboard, workspace search and Automation Center |
| `pilot-manager` | Manager | Deals, delivery, task assignment and campaign planning |
| `pilot-sales` | Sales | Assigned inquiry, follow-up and quotation |
| `pilot-designer` | Designer | My tasks and restricted finance access |
| `pilot-finance` | Finance | Customer ledger, refunds and project profitability |
| `pilot-buyer` | Procurement staff | Supplier records, purchase orders and receipts |
| `pilot-client` | Client | Shared Juniper project, decisions and support requests |

## Exact startup

These commands create a fresh fixture. Keep the terminal open while testing. Press Ctrl+C to stop it. The launcher prints its temporary database and log directory. Run from the project root with Python 3.12, Node 22.12 or later, PostgreSQL binaries on `pg_config --bindir`, `curl`, Redis 7 or later, and `redis-cli`.

```bash
cd /home/admin-/Documents/mk
export PATH="/home/admin-/.nvm/versions/node/v22.12.0/bin:$PATH"
export AGENCYFLOW_REDIS_SERVER="$(cat /tmp/agencyflow-redis7-binary)"
bash scripts/owner-uat.sh
```

Enter the shared sandbox password above if reproducing this fixture. On a host where Redis 7 is the default executable, omit `AGENCYFLOW_REDIS_SERVER`. If the local dependencies are absent, install them first with the project locks.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci --prefix frontend
```

The launcher binds Vite on 5174 and Django on 8001, both on loopback. PostgreSQL and Redis use private Unix sockets. It runs migrations, seeds the workspace and starts the native Celery worker and Beat. Provider connections and money movement use sandbox mode. Files on this launch remain quarantined. For a disposable launch with a configured local ClamAV executable and current signatures, set `AGENCYFLOW_UAT_SCANNER` to the executable path before starting the script. The separate ClamAV/MinIO evidence is linked in [build status](../BUILD_STATUS.md).

## Owner-led testing

Use a private browsing window for each role switch, or sign out before switching. Record the case number, role, observed result, and any screenshot or error. Repeatable sample figures below describe the fresh fixture.

| Case | Actions | Expected result |
| --- | --- | --- |
| 1. Owner dashboard and search | Sign in as owner. Open **Owner dashboard**. Search for **Juniper Studio**, choose the client, open approvals, then follow **Projects** to **Juniper Brand Design**. | The client profile shows two decisions, including the approved second proof. The project has an **Open workflow** action. Use **Next** and **Previous** when a related section exceeds 20 records. |
| 2. Inquiry to delivery | As owner capture an inquiry using a new fictional name and phone. Schedule a follow-up, open a deal, save a quotation and convert to a project. As manager add and assign a task. As designer open **My tasks**. | The new project is linked to the client and quote. Only the assigned employee sees the new personal task. Finance controls are absent for the Designer. |
| 3. Client approval and support | As the client open **Juniper Brand Design**, review its revision history, expand **Support requests**, and submit a unique subject. As owner, open Juniper in **Deals and delivery**, expand **Client sharing**, and select **Reply and resolve** for that subject. Sign back in as the client. | The requester sees the agency reply and **Resolved**. Another client does not see that ticket, even if they can open a different project. |
| 4. Campaign and creative | As manager open **Campaigns and content**, select a seeded campaign, switch day or week view, and inspect its deadlines. For a new approval journey, submit a new proof, publish it from **Client sharing**, then approve or request revision from the authorized client seat. | Deadlines stay on the selected dates. The decision is attributed to the client and applies to the exact version they opened. |
| 5. Procurement | As procurement staff, inspect **Bluebird Press** and its quote, partial receipt and damaged units. Inspect the matched bill and partial vendor payment with Finance. | Vendor payable is INR 60.00. A supplier receipt and its independent review remain separate records. |
| 6. Customer payment and margin | As Finance select **Bluebird Print Launch** in **Customer ledger**. Start at INR 400.00 collected and INR 575.00 outstanding. Record a sandbox payment of INR 575.00 with reference `owner-uat-bluebird-final`. Open **Project profitability**. | The balance reaches INR 0.00. Gross profit stays INR 795.00. Repeating the same reference and amount leaves only one posted payment. |
| 7. Financial exception | As owner request a INR 40.00 sandbox refund against Juniper’s original payment and select matching credit. As Finance approve it, then independently reject a separate test request with a reason. | Juniper shows INR 935.00 net collected and INR 0.00 outstanding. The first invoice and payment are retained. Only the approved request posts a linked credit. |
| 8. Native automation | As owner open **Automation Center**, create the inquiry assignment template for **pilot-sales**, dry-run it, save and enable, then capture a fresh inquiry. Review execution history and use emergency pause only after the check. | Dry-run changes no records. The worker assigns the new lead and records one successful execution. The default local dispatch and due-action intervals are 15 seconds. Allow up to a minute under load. Resume processing after the pause check. |
| 9. Sandbox integrations | As owner, add a WhatsApp or email sandbox connection in **Integration Center**, choose **Test connection**, then disable it. | The enabled connection is labeled **Mock**, the test reports mock transport success and the disabled connection reads **Disconnected**. No customer is contacted. |
| 10. Access and accessibility | As client check that staff finance routes deny access. As owner use Tab and Enter to follow search, open a profile and reach a form. Repeat on a phone-sized viewport. Use the screen reader available on your computer to repeat the same checks. | Focus reaches each action in order, remains visible, and headings, field labels and state changes are announced. Log any blocked task or unclear announcement for triage. |

For broader checks and seeded balances, see [pilot walkthrough](PILOT_DEMO.md). Use [the gate audit](../BUILD_STATUS.md) to classify owner results. Before Release 3, record owner acceptance or a defect for each applicable case and keep hosted, legal and live-provider gates pending until approved.

## Screens from the running sandbox

- [Owner dashboard](owner-uat-screenshots/owner-dashboard.png)
- [Deals and delivery](owner-uat-screenshots/deals-and-delivery.png)
- [Campaigns and content](owner-uat-screenshots/campaigns.png)
- [Inbox](owner-uat-screenshots/inbox.png)
- [My Work](owner-uat-screenshots/my-work.png)
- [Procurement](owner-uat-screenshots/procurement.png)
- [Customer ledger](owner-uat-screenshots/customer-ledger.png)
- [Client portal, mobile](owner-uat-screenshots/client-portal-mobile.png)
- [FlowEngine](owner-uat-screenshots/flowengine.png)
- [Integration Center](owner-uat-screenshots/integration-center.png)

## Redesigned navigation

Use **Dashboard** for the owner summary and **Reports** for the period report. Open **Leads** to record an inquiry, then **Sales Pipeline → Open a deal** to select a lead with a scheduled follow-up. The **Quotations**, **Clients** and **Projects** directories provide direct paths to their records. On a project profile, choose **Open workflow**, then **Tasks**, **Creative**, **Client portal** or **Billing** for the next operation. Client portal controls separate **Access**, **Approvals**, **Milestones & contracts** and **Support**. Recurring sandbox billing is in **Customer ledger**. On smaller screens use **Menu** to open the sidebar. Sign out from the account menu.

See the [route map and before-and-after captures](FRONTEND_REFINEMENT.md).

## Commercial UX acceptance

Choose **Pilot Operations Lab** on the workspace picker. The original **AgencyFlow Pilot Lab** remains available with its original six cases. The operations workspace purposely shows incomplete and upcoming work. Automated examples include a successful lead assignment and an expired run produced by FlowEngine.

1. Open Dashboard. Compare the **Last 7 days** and **This month** totals. Verify that outstanding balances stay under **Current balances**, and use **Needs attention** to open a due item.
2. In Leads open **Oakline Product Inquiry**. Choose **Edit inquiry** to change a contact, set an Assignee, record notes and set the next follow-up. Save. Open **Activity** to see recent changes. A lead without a deal also offers **Open a deal** or **Schedule a follow-up** based on its state.
3. Find **Aster Launch Proposal** in the pipeline. Inspect its saved quotation in Quotations. Use **Open deal** to create another version, or convert the accepted current version into a client and project. Previous versions remain viewable.
4. Open **Cedar Editorial Launch** in Projects. Inspect open tasks and dates. Choose **Open workflow** to manage tasks, creative and client portal settings. **Lotus Brand Approval** provides a separate example awaiting its exact-version client decision.
5. In Finance select **Willow Unpaid Invoice** or **Indigo Partial Invoice**. Filter by invoice status and record a synthetic payment if desired. Review the resulting balances and use **Project profitability** after actual sandbox costs are reviewed.
6. Open Automation Center. Choose **Configure Assign new lead** to see its inputs, human-readable delay settings and dry run. Inspect the Operations Lab's execution history for a completed run and one expired run.
7. To exercise a complete fresh case, capture a new fictional inquiry, edit the record, open a deal, save and revise a quote, then convert the accepted quotation. Assign and complete a task, submit and approve a proof, issue a sandbox invoice, record two payments, and review costs and margin. Use unique fictional contact details and payment references.

See [the commercial screenshots and module status](FRONTEND_REFINEMENT.md#commercial-usability-pass).
