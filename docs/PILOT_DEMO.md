# AgencyFlow sandbox pilot walkthrough

## Start a disposable pilot

From the project root, use Python 3.12 and Node 22.12+. Install from the repository lockfiles if the environment is fresh. Set the sandbox database path before seeding. The pilot seed has the safeguards needed to avoid overwriting an existing workspace or username.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci --prefix frontend
export DJANGO_DEBUG=1 DB_ENGINE=sqlite SANDBOX_LEDGER_ENABLED=1
export SQLITE_PATH="$(mktemp /tmp/agencyflow-pilot-demo.XXXXXX)"
.venv/bin/python manage.py migrate --noinput
read -rsp 'Local demo password: ' AGENCYFLOW_PILOT_PASSWORD
printf '\n'
export AGENCYFLOW_PILOT_PASSWORD
.venv/bin/python manage.py seed_pilot_readiness --outdoor
unset AGENCYFLOW_PILOT_PASSWORD
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

In another terminal run `npm run dev --prefix frontend -- --host 127.0.0.1` and open `http://127.0.0.1:5173/workspace-app/`. The browser login uses the debug-only local password flow for this fixture. Set PostgreSQL connection variables and omit `DB_ENGINE` and `SQLITE_PATH` for an isolated PostgreSQL lab. Use the same sandbox database and environment for Django, the worker and Beat. Start Redis separately and run these in two terminals from the project root. Prefer the isolated PostgreSQL setup for a concurrent worker and web process.

```bash
.venv/bin/celery -A config worker --loglevel=INFO
.venv/bin/celery -A config beat --loglevel=INFO --schedule "$(mktemp -d /tmp/agencyflow-pilot-beat.XXXXXX)/schedule"
```

To exercise mock delivery, set these variables before starting Django and the worker. Keep the generated key consistent across processes for the lifetime of the fixture.

```bash
export SANDBOX_COMMUNICATIONS_ENABLED=1
export CONNECTOR_ENCRYPTION_KEY="$(.venv/bin/python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
```

Configure the scanner separately to release scanned previews.

| Account | Open first |
| --- | --- |
| pilot-owner | Owner dashboard, global search and Automation Center |
| pilot-manager | Deals and delivery, task reassignment |
| pilot-sales | Assigned lead scope and sales commands |
| pilot-designer | My Work |
| pilot-finance | Customer ledger, procurement and project profitability |
| pilot-buyer | Vendors and procurement, delivery entry |
| pilot-client | Shared Juniper project and its exact-version client review |

Each account uses the local password supplied when seeding. Keep these synthetic users in the disposable database.

## Demonstration

1. As owner, click **Capture inquiry**. Enter a synthetic name, phone and follow-up date. Open the deal, save a versioned quotation, and convert it into a client and project. Search by a project or client name to reopen its connected records.
2. Open **Harbor Social Retainer**. The case includes an initial paid invoice, campaign, approved labor, a monthly sandbox invoice schedule and an enabled FlowEngine rule. Beat evaluates monthly due dates and the worker posts the single eligible sandbox invoice for that occurrence.
3. As the client, open **Juniper Brand Design**. Review the first version's revision request and the second version's direct approval. The decision is attributed to the fictional client account. Existing fixture results are immutable; use a newly shared version to demonstrate a fresh decision.
4. As procurement staff, select **Bluebird Press**. Inspect the two-line quotation, the partial receipt including damaged units, the independent review, the amendment and the matched bill. Finance recorded a partial vendor payment, and the client invoice is past due with a partial customer payment. Open **Project profitability** to distinguish gross posted amounts, revenue excluding tax, cash and payables.
5. Open **Meadow Search Campaign**. The recorded task assignment changed from the fictional designer to the manager. Use new uncompleted work to demonstrate reassignment when an employee is unavailable. Inspect the digital campaign calendar and performance views.
6. Open **Maple Cancellation** in Customer ledger. The original invoice number, face amount and audit event are preserved. Its cancellation credit closes the outstanding balance. An invoice with collected funds first requires a sandbox refund. An independently approved refund paired with a full credit closes both cash and receivables.
7. **Lighthouse Outdoor Placement** demonstrates an outdoor campaign classification only. Booking and inventory capacity remain separate optional capabilities.
8. Open **Integration Center** in the communications sandbox, add a mock provider and test it. The connection, consent totals and delivery history stay scoped to the workspace. Use the default template editor or the separately entitled visual editor to test a rule, review attempts, and pause future processing.

## Close the loop in a live sandbox walkthrough

Use the existing synthetic cases to show the connection between roles. Creating a fresh inquiry gives operators their own record while leaving the original fixtures available for comparison.

1. As `pilot-owner`, capture an inquiry and select a follow-up date. Open a deal, save a quotation and convert it to a client and project. Search for the new client. Open the summary, then its project workflow.
2. As `pilot-manager`, add a campaign, a task and a creative proof. In Juniper's seeded case, the signed client decisions show a revision request followed by approval of the next version. For a fresh client decision, share the new proof and grant access to the client account.
3. As `pilot-buyer`, show Bluebird's two-line purchase order and partial receipt. Review the damaged quantity independently using the Finance account, then show the matched vendor bill and remaining payable.
4. In Bluebird's customer ledger, inspect the recorded INR 400.00 partial payment. Record INR 575.00 with a fresh sandbox receipt reference. Expected outstanding becomes INR 0.00, net cash becomes INR 975.00 and gross profit stays INR 795.00. Inspect the payment audit and check that queued invoice reminders became obsolete.
5. To show a refund, open Juniper's original payment as the owner. Request INR 40.00 with a reason, a fresh reference, and a matching invoice credit. Sign in as Finance for approval. The invoice face remains INR 975.00, the credit is INR 40.00, net cash is INR 935.00 and outstanding is INR 0.00. Use a separate request to exercise **Reject refund**, which records the review and releases its reservation.
6. In Automation Center, enable an inquiry assignment template before creating another inquiry. Follow the execution to success with the worker running. The Harbor recurring invoice template uses the same worker and schedule. Review history before using emergency pause because pausing cancels queued and waiting execution.

The amounts below describe a fresh seed before the illustrative settlement and refund.

## Expected reconciliation

These INR amounts were checked against the seeded project profitability service. The script posts initial documents and payments. A future Harbor recurring occurrence increases the invoice amount only after its sandbox schedule runs.

| Project | Adjusted invoices | Cash collected | Customer receivable | Vendor payable | Reported gross profit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Harbor Social Retainer | 975.00 | 975.00 | 0.00 | 0.00 | 885.00 |
| Juniper Brand Design | 975.00 | 975.00 | 0.00 | 0.00 | 885.00 |
| Bluebird Print Launch | 975.00 | 400.00 | 575.00 | 60.00 | 795.00 |
| Meadow Search Campaign | 975.00 | 975.00 | 0.00 | 0.00 | 885.00 |
| Maple Cancellation | 0.00 | 0.00 | 0.00 | 0.00 | Unavailable |
| Lighthouse Outdoor Placement | 975.00 | 975.00 | 0.00 | 0.00 | 885.00 |

Maple retains 90.00 in actual expenses. Its cancelled invoice leaves zero recognized revenue, so the current margin calculation displays Unavailable.

## Production prerequisites

| Area | Required input and check |
| --- | --- |
| Identity and web | Select the production OIDC issuer, register the exact HTTPS redirect, load secrets from the approved secret store, and enforce the configured MFA claim. Confirm TLS, secure cookies, CSRF origins, proxy headers and release host allowlists. |
| Database and storage | Supply PostgreSQL credentials and least-privilege roles, private MinIO bucket policy and credentials, scanner definitions, retention policy and staging restore targets. Verify encrypted backup and staged restore before pilot sign-off. |
| Workers | Configure Redis credentials and TLS as needed. Use separate queues for each product deployment, supervised workers, one Beat scheduler and alerts for stalled outbox rows or quarantined files. |
| Communications | Verify provider ownership, credentials, existing customer consent, production callback signatures, replay and delivery reconciliation. The Integration Center currently exercises mock providers and signed sandbox website intake. |
| Finance | Obtain local accounting approval for production tax, document numbering, payment reconciliation, refund and retention rules. Keep real payment execution and live GST invoicing disabled until authorized. |
| Platform | Keep organization and subscription snapshots signed from the future shared control plane. Use a distinct signing key and set `PLATFORM_PRODUCT_SLUG` in each product deployment. Agency customer invoices remain inside the AgencyFlow ledger. |

## Screenshots

- [Owner dashboard, desktop](pilot-screenshots/owner-dashboard-desktop.png)
- [FlowEngine, desktop](pilot-screenshots/flowengine-desktop.png)
- [Procurement, tablet](pilot-screenshots/procurement-tablet.png)
- [Client portal, mobile](pilot-screenshots/client-portal-mobile.png)
- [Customer ledger, desktop](pilot-screenshots/customer-ledger-desktop.png)
- [Approved sandbox refund, desktop](pilot-screenshots/sandbox-refund-desktop.png)
- [Project profitability, desktop](pilot-screenshots/project-profitability-desktop.png)

The accessibility and screen captures also cover [Deals and delivery](pilot-screenshots/audit-deals-and-delivery.png), [Campaigns and content](pilot-screenshots/audit-campaigns-and-content.png), [Inbox](pilot-screenshots/audit-inbox.png), [Integration Center](pilot-screenshots/audit-integration-center.png) the [client profile](pilot-screenshots/client-profile-desktop.png), [My Work](pilot-screenshots/audit-my-tasks.png) and the [seeded owner dashboard](pilot-screenshots/audit-owner-dashboard.png).

## Authorized staging rehearsal

Run the same scenarios on synthetic data using production-shaped ingress and separately scoped PostgreSQL, Redis, storage and scanner credentials. Capture p50/p95 latency, concurrency, errors, query counts, worker memory, queue age and scheduled action lag through the test. Define acceptance thresholds and stopping conditions with the operator before running the workload.

Restore from a chosen backup into an isolated database and private bucket with outbound adapters disabled. Compare record and file counts, hashes, tenant authorization and pending workflow timing with the source manifest. Record recovery point and elapsed recovery time, then verify a controlled worker restart. Keep the restored environment isolated until the operator approves any traffic cutover.
