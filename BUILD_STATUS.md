# AgencyFlow CRM build status

Updated 3 December 2026 · Owner UAT handoff and local verification

## Specification delivered

- [Master blueprint v2](AGENCYFLOW_MASTER_BLUEPRINT_V2.md) includes original requirement mapping, expanded product scope, journeys, deferrals and decisions D1–D6.
- [Architecture](ARCHITECTURE.md), [database design](DATABASE_DESIGN.md) and [UI/UX guidelines](UI_UX_GUIDELINES.md) define boundaries, contracts, permissions and interactions.
- [Implementation roadmap](IMPLEMENTATION_ROADMAP.md) and [acceptance criteria](ACCEPTANCE_CRITERIA.md) define the three releases and their exit tests.

The original [blueprint](AgencyFlow_CRM_Complete_Master_Blueprint.md) and [supplemental UI brief](new.txt) remain available as source references. The approved V2 set governs current implementation.

## Existing workspace

The workspace originally contained specifications only. The previous turn created a partial Django prototype with a custom user, signup/workspace flows, membership checks, template/CSS dashboards and lead screens, lead CRUD, owner alerts, migrations, demo seed command and PostgreSQL Compose config. The prototype also has a local SQLite database and a Python virtual environment. The shell default is Python 3.8 with legacy Django; the prototype uses Python 3.12 and the pins in `requirements.txt`.

Six prototype tests passed using SQLite before blueprint revision. The temporary PostgreSQL test attempt could not bind its local Unix socket in the sandbox. A subsequent escalated tool call was interrupted. That earlier PostgreSQL attempt was unconfirmed. The subsequent audit and verification below supersede it. Prototype tests do not certify V2 release gates. Existing files have been preserved and no application code was generated during the revision.

If reviewing the existing prototype locally, use these commands from the repository root. `DJANGO_DEBUG=1` aur `DB_ENGINE=sqlite` sirf local prototype review ke liye hain.

```bash
DJANGO_DEBUG=1 DB_ENGINE=sqlite .venv/bin/python manage.py test
DJANGO_DEBUG=1 DB_ENGINE=sqlite .venv/bin/python manage.py migrate --noinput
DJANGO_DEBUG=1 DB_ENGINE=sqlite .venv/bin/python manage.py runserver
```

## Gates and pending approvals

| Item | Status |
| --- | --- |
| Source review and V2 documents | Reviewed and amended for the authorized R1 scope |
| D1–D6 | Product direction approved. Provider and operating policy decisions are listed below. |
| R1 Working MVP | Foundation implementation in progress. |
| R2 Complete Agency Operations | Planned. Depends on R1 and approved pilot finance policy. |
| R3 Commercial SaaS | Planned. Depends on R2, commercial operating targets and integration approvals. |
| G01–G17 | See the gate review and local verification below. |

Capture approval date, decision owners, scope commitments and any approved deferrals here. Record build commands and gate evidence as implementation progresses. Keep the current prototype and demo data available for the D6 reuse review.

## Implementation authorization and preflight audit

The implementation authorization supersedes the blueprint's initial approval hold and adds a minimal quotation → approval → invoice → payment path to R1. The master, roadmap and gate amendments record that scope. All seven documents were reviewed. G01–G17 form a consecutive, unique gate list with evidence requirements. Definitions were reviewed, which does not imply gates passed.

| Decision | Audit outcome |
| --- | --- |
| D1 · Onboarding | Invitation-only pilot approved. Local operator pilot provisioning can issue a one-time link. The product can apply a signed allocation snapshot and authorized staff can generate invitation paths. Central registry publishing and commercial activation remain to implement. |
| D2 · Isolation and identity | Control-plane/product split and unique product business databases approved. OIDC code path requires a configured issuer and verified MFA ACR. Provider selection and provider-specific integration testing remain open. |
| D3 · Financial policy | INR, configurable GST, partial payments and vendor costs approved. Fiscal series/rounding, permitted corrections, tax locality and live posting approval remain open. Use synthetic sandbox finance fixtures until resolved. |
| D4 · Operations | MinIO/S3-compatible private storage approved. Hosting region, retention, recovery targets and email provider remain open. |
| D5 · Optional modules | Approved core R1 journey takes precedence. Outdoor, external publishing, provider billing and other optional integrations remain release-gated. |
| D6 · Prototype reuse | Reuse custom Django user, memberships, tenant-filtered lead behavior and notification workflow. Replace legacy entry points incrementally. Existing SQLite data remains in place. No repository metadata is available to create milestone commits. |

Environment: Python 3.12 virtualenv with Django 5.2.20, PostgreSQL server 14.24 and a separately installed Node 22.12.0 for the frontend. Installer commands use lockfiles and an isolated venv. The host injects a ROS pytest plugin through PYTHONPATH, so test commands unset it. No existing PostgreSQL credentials were required. A private temporary Unix socket and fresh database were used for verification. The first psql invocation omitted its explicit socket and failed authentication on the default socket; the corrected run applied the original migrations and passed all six baseline tests. No application environment secrets were printed.

## R1.1 foundation progress

- Added server-side session, CSRF, logout, scoped overview and module endpoints. Applied lead entitlement checking to prototype entry points and notification visibility. Added an audit entry and transactional outbox record on lead creation, and connected lead-created delivery to Celery with durable consumer receipts and stale-publish reconciliation.
- Added a data migration preserving CRM access for existing workspaces and a PostgreSQL composite lead-assignee foreign key. Existing legacy owner alerts still use their established compatibility path.
- Added a server-side OIDC code/PKCE integration and sandbox-tested claim handling. A local administrative command creates a pilot workspace and prints a one-time invitation path for manual delivery. No real external messages were sent. The production browser callback still needs a configured provider and end-to-end verification.
- Added a responsive React/Tailwind overview backed by the live session and scoped metrics APIs. The Vite shell is served at `/workspace-app/` during development. Existing templates remain in their prior routes. The shared Button follows the shadcn/ui component pattern. Full grouped navigation remains pending.
- Main changes are in `apps/accounts/`, `apps/agencies/`, `apps/platform_core/`, `apps/crm/`, `apps/notifications/`, `config/`, `frontend/` and `pytest.ini`.

R1.1 is in progress. The foundation includes a signed product allocation receiver and a local provisioning command. Central registry publishing, cross-product deployment validation, provider-backed identity testing, storage/scanner integration, finance allocations and the complete security and recovery gates remain pending. The approved end-to-end business journey is not implemented. No complete V2 acceptance gate is signed off. G01–G05 and G07 have partial evidence. Next milestone remains R1.1 until these foundations and their applicable checks are complete.


### Additional verification and scope

- Private lead uploads validate a format signature and size, use randomized keys and stay quarantined until a configured ClamAV scan records a clean result. Downloads enforce current workspace and lead scope. Local filesystem and mocked scan tests passed. A MinIO/S3 bucket and actual ClamAV deployment still need smoke tests.
- Financial foundations include strict decimal parsing and transaction-bound document number reservation scoped to workspace, series and period. Legal numbering, tax rules, immutable invoice posting, payment allocations and settlement are still pending.
- A signed allocation applies a monotonic product projection, is replay-safe and preserves workspace and module rows on revocation. The starter integration assumes a distinct HMAC key per product deployment and TLS; it does not provision or authorize any other product.
- Redis 6.0 on the host rejected Redis 6.2+ commands used by the pinned Kombu version. A separate Redis 7.4.2 build under /tmp passed the Celery broker smoke test with ten unique notification receipts across two workspaces. Compose configuration targets Redis 7.
- The initial browser checks uncovered a Vite development CSRF origin mismatch and overly broad test locators. The corrected Chromium suite passed mobile sign-in and desktop workspace overview/logout. Firefox and Safari were not exercised. Frontend build and Vitest passed. npm reported no advisories after the test dependency update.
- Externally signed OIDC tokens, an actual scanner deployment, staging backup/restore and live financial rules were not exercised. No external messages or financial transactions were issued.

### Local verification commands

Repository root se backend run karein. Set a temporary SQLite path to keep the existing demo database separate. To use PostgreSQL instead, set the POSTGRES variables and omit DB_ENGINE=sqlite.

```bash
env -u PYTHONPATH DJANGO_DEBUG=1 DB_ENGINE=sqlite PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p django -q
DJANGO_DEBUG=1 DB_ENGINE=sqlite .venv/bin/python manage.py makemigrations --check --dry-run
DJANGO_DEBUG=1 DB_ENGINE=sqlite .venv/bin/python manage.py runserver 127.0.0.1:8000
```

Use Node 22.12 or newer for the frontend. The dev server proxies Django auth and API routes on loopback.

```bash
npm ci --prefix frontend
npm run build --prefix frontend
npm test --prefix frontend
npm run dev --prefix frontend -- --host 127.0.0.1
```

For browser tests, set SQLITE_PATH to a fresh temporary file and run npm run test:e2e from frontend. Use Playwright's installed Chromium or set PLAYWRIGHT_CHROMIUM_EXECUTABLE to a compatible local Chrome path. For local Celery, configure CELERY_BROKER_URL, then use .venv/bin/celery -A config worker and .venv/bin/celery -A config beat in separate processes.

### Latest test evidence

| Check | Result |
| --- | --- |
| PostgreSQL 14.24 clean migration | Applied all migrations including federated identity, invitations, allocation projection, private lead files, invoice series, platform core and same-workspace assignee. Migration drift check reported no changes. |
| Prototype upgrade | Migrated a temporary copy of the existing SQLite database. Preserved IDs for 2 users, 2 agencies, 10 leads and 10 notifications. Existing CRM grants were backfilled. The original database was left in place. |
| Backend pytest on PostgreSQL | 22 passed, 5 subtests passed. Includes cross-workspace foreign key rejection, invitation and signed allocation checks, document numbering under concurrency, scoped downloads, entitlements, audit and duplicate notification delivery. |
| Backend pytest on SQLite | 20 passed and 2 PostgreSQL-only checks skipped, with 5 subtests passed. |
| Broker smoke | Redis 7.4.2 and Celery worker completed a seeded two-workspace run with 10 consumer receipts and 10 notifications. |
| Frontend | TypeScript/Vite production build passed, Vitest 1 passed and Playwright Chromium 2 passed. |
| Compose | Config rendered with a throwaway password supplied for validation. The full Compose deployment was not started. |

An intermediate smoke run picked up a newer model after migrating an older schema while implementation was still underway. The clean run with the final migration set passed. No deployment or live provider credentials were used.

## Native FlowEngine implementation

Changed areas include `apps/flowengine/`, `apps/crm/`, `apps/notifications/`, `apps/platform_core/`, `apps/integrations/`, `apps/journey/`, `apps/accounts/tests.py`, `apps/agencies/`, `config/`, `frontend/` and `tests/fixtures/`. No existing prototype records were edited during verification.

- Added the internal FlowEngine registry, immutable rule versions, one execution per rule version/event, database-backed delays, dry runs, attempt history, recovery retries and cancellation. Assignment and owner/assignee reminder adapters use workspace-scoped CRM and journey services. Registered templates currently cover lead assignment, round-robin, lead follow-up, quotation expiry, approval reminder and sandbox invoice due. Other templates remain tied to their corresponding delivery phase.
- Added a signed website inquiry endpoint with encrypted credentials, replay receipts, duplicate lead detection and a per-connection intake limit. The HTTPX outbound connector is mock-only and checks purpose-scoped consent, idempotency, rate limits and status.
- Added the pilot journey for inquiry and follow-up, deal and quotation, client and project, assigned tasks, staff-recorded version approval, and opt-in sandbox invoice and payments. Live ledger/GST rules, direct client portal approval, production provider adapters and later commercial milestones remain open.
- The Automation Center and Deals and delivery screens use the scoped backend. Playwright now includes a test-only loopback OIDC provider that issues signed test tokens with a PKCE exchange, plus an invalid-signature case. Production issuer, client registration and MFA configuration have not been supplied. Local ClamAV 1.5.4 scanned clean and harmless test-signature uploads and denied cross-workspace downloads. A private local MinIO bucket was verified end to end. Production bucket and scanner configuration remain independent handoff items.


### Current verification and gate status

| Check | Result |
| --- | --- |
| PostgreSQL 14.24 | Fresh migrations applied and zero drift. 34 pytest tests and 5 subtests passed, including duplicate concurrent workers, tenant isolation, expired sessions and invitations, permission checks, paused automations, payment cancellation of pending reminders, and sandbox consent revocation. |
| Prototype upgrade | Applied all new migrations to a temporary copy. Original user, workspace, lead and notification IDs matched the upgraded copy. |
| Redis 7.4.2 and Celery | Stopped the worker after the initial run, staged an event with a stale publish lease, and restarted the worker. One execution assigned the lead and one notification was delivered. |
| Local OIDC | Browser fixture exercised discovery, JWKS signature verification, state and nonce, PKCE exchange, signed invitation activation, invalid-signature rejection and logout. The backend denies reads with an expired database session. |
| MinIO + ClamAV | Ran MinIO from official release source and ClamAV 1.5.4 in temporary local services. Clean upload opened only through the authorized route; the harmless scanner marker was blocked and cross-workspace access returned 404. Anonymous object requests to MinIO returned 403. |
| Frontend | TypeScript and Vite build passed, Vitest 1 passed and Chromium Playwright 4 passed. Browser evidence includes a connected lead-to-sandbox-payment journey with a partial payment and final zero balance. |

Local checks cover the relevant portions of G01–G09 and G13. Production OIDC configuration, staged restore rehearsal, broader browser coverage and launch review remain open. The sandbox journey uses staff-recorded approval and a manual ledger. The direct client portal, fiscal/GST invoice requirements, real payment processing, later template actions and React Flow editor remain on the approved roadmap. No live external messages or financial transactions were performed.

Run backend tests with `env -u PYTHONPATH DJANGO_DEBUG=1 DB_ENGINE=sqlite PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p django -q` or omit the SQLite selector with a configured PostgreSQL test database. Use `npm run build --prefix frontend`, `npm test --prefix frontend`, and run `npm run test:e2e` from `frontend/` with a fresh `SQLITE_PATH`. Browser verification starts the loopback provider from `tests/fixtures/oidc_provider.py`. Use `tests/fixtures/storage_smoke.py` and `tests/fixtures/broker_recovery.py` only with disposable local services and data.

## Agency operations increment and Release 1 audit

The PostgreSQL pg_dump/pg_restore rehearsal restored a separate database and private MinIO bucket. Restored fixtures retained record IDs, file checksums, scan states, tenant-scoped download access and the pending FlowEngine timestamp. The restored database ran without an outbound worker. Source and target services were disposable.

Changes span apps/portal, apps/campaigns, apps/procurement, apps/inbox, apps/flowengine, apps/journey, apps/platform_core, apps/documents, frontend and tests/fixtures. The invoice migration preserves IDs while extending the original single-invoice model with unique initial and monthly records. No original workspace records were edited during verification.

### Gate review

| Gate | Current evidence and outstanding criteria |
| --- | --- |
| G01 | Signed local OIDC and owner and project-specific client invitations. Production provider integration remains open. |
| G02 | Portal isolation, grant revocation, scoped files and PostgreSQL tenant constraints tested. Second product and full matrix remain open. |
| G03 | Local entitlement checks and workflow cancellation. Commercial plans and quotas remain open. |
| G04 | Concurrent event checks, sandbox ledger constraints and local worker recovery. Hosted failover and wider concurrency remain open. |
| G05 | Local PostgreSQL/MinIO restore passed with ClamAV scan state and file hashes. Hosted recovery targets and incident review remain open. |
| G06 | Browser inquiry-to-sandbox-payment journey, due dates and shared milestones. Preferences and broader sales reports remain open. |
| G07 | Chromium mobile, tablet and desktop smoke scenarios. Firefox/Safari, assistive technology and full design review remain open. |
| G08 | Versioned quotation and partial, recurring and idempotent sandbox billing. Legal GST numbering, PDF issuance, refunds and credits remain open. |
| G09 | Signed client decisions, revisions, comments, milestones, scoped previews and content calendar. Ticketing and provider publishing remain open. |
| G10 | Sandbox vendor quote, PO issue, partial receipt, matching and payments. Multi-line and exception approval remain open. |
| G11 | Vendor, direct and approved labor cost, explicit review and scoped exports. Wider accounting and finance controls remain open. |
| G12 | Website intake and mock inbox, assignments, notes, unread and consent. Live providers and reconnect behavior remain open. |
| G13 | Templates and graph, delay/branch/human approval, recurring invoices and worker restart. Connector-specific production checks remain open. |
| G14 | Commercial billing and usage quota gate remains planned. |
| G15 | Existing signed projection retained. Central registry and second product remain planned. |
| G16 | Visual editor has a separate entitlement. Outdoor and live external channels remain optional and disabled. |
| G17 | Local restore recorded. Staged load, monitoring, restore objectives and production reviews remain open. |

### Local setup and production prerequisites

On a local demo database, migrate and run the Django management command configure_operations_sandbox with the exact workspace name and selected modules, such as portal campaigns procurement costing inbox visual_automation. It requires DJANGO_DEBUG=1 and preserves records. SANDBOX_LEDGER_ENABLED=1 permits sandbox payments. SANDBOX_COMMUNICATIONS_ENABLED=1 and a generated Fernet CONNECTOR_ENCRYPTION_KEY permit mock replies. Run the scanner, Celery worker and Beat for automatic scanning and scheduled workflows.

Production OIDC requires the chosen provider's OIDC_DISCOVERY_URL, exact OIDC_ISSUER, OIDC_CLIENT_ID, client secret supplied via deployment secrets, registered HTTPS OIDC_REDIRECT_URI, and a policy that supplies the expected OIDC_MFA_ACR, recent auth_time and verified email. The loopback issuer and insecure transport flag are test-only. Production storage and scanner configuration, live adapter consent and accounting/GST policy are separate inputs.

### Final local verification

- PostgreSQL 14.24 applied the current migrations with zero drift. Pytest passed 42 tests and 5 subtests. A disposable Redis 7.4.2 broker and restarted Celery worker recovered a stale publish lease and produced one workflow execution.
- Playwright passed 6 Chromium scenarios at desktop, tablet and mobile widths. The browser suite includes local OIDC login and invalid signatures, direct client approval, the existing two-part sandbox payment journey, campaign/calendar controls, mock delivery, a vendor quotation/PO/partial receipt, report navigation and visual draft saving.
- TypeScript/Vite production build, Vitest, Django system checks and Compose configuration validation passed. Python verification uses the existing pytest configuration. Run browser tests from frontend with a fresh SQLITE_PATH and a local Chromium installation or PLAYWRIGHT_CHROMIUM_EXECUTABLE. The OIDC, storage, restore and worker probes are under tests/fixtures.
- A migrated copy of the original SQLite database retained user, workspace, lead and notification IDs. The sandbox setup command enabled the requested modules on MK Publicity Demo without enabling procurement in the other demo workspace. The original database was untouched.

No production credentials were supplied or used. No real messages, vendor payments or customer payments were sent.

## Release 2 pilot-readiness audit

The local code has been refined for pilot verification. Production readiness and complete Release 2 acceptance remain open. The original workspace data was not used for payment, provider or restore tests. The restore rehearsal used newly created PostgreSQL databases and MinIO buckets, matched restored private file hashes and scan states and verified tenant access and pending automation timing.

### Modules and tested behavior

| Module | Local implementation and limits |
| --- | --- |
| CRM and delivery | Workspace search and quick intake, scoped deals and quotations, project and client context, task reassignment and personal My Work. Historical completed tasks are preserved. |
| Client portal | Direct signed-client decisions, revisions, private previews, milestones and sandbox invoices, payments and credits. Production issuer still needs integration. |
| Campaigns and creative | Calendar and creative library, scoped search and tags, private scanning and in-app reminders. Provider publication and outdoor inventory remain separate. |
| Procurement | Multi-line quotes and orders, partial deliveries, damaged/rejected units, independent review, quantity amendments, eligible cancellation, matched bills and partial sandbox payments. Quantity amendments stay within the signed quotation. Separate exceptions and new quotes are needed to authorize increases. |
| Customer ledger | Due dates, per-document sandbox discount, tax and rounding, immutable credit notes and unpaid cancellations. Refunding collected money and legal invoice output are pending. |
| Project costing | Reviewed financial figures distinguish invoiced gross, adjusted balance, tax-exclusive revenue, collected funds and actual costs. Procurement, direct expenses and approved labor are included. |
| Automation | Existing template and graph runtime, local retry and restart tests, emergency workspace pause, and stale event protection on resume. Provider-specific production reconciliation remains open. |
| Integration Center and inbox | Encrypted credentials, connection history, consent revocation, test status and mock delivery. Signed website sandbox intake and the existing sandbox provider tests cover replay, rate limiting and failure. Production provider adapters and credentials are pending. |
| Shared platform compatibility | Signed allocation lifecycle and subscription fields, effective access gating, and tenant-scoped usage counts. Billing remains outside the agency customer ledger. Central registry and cross-product tests remain open. |

### Acceptance gate evidence

| Gate | Current result and remaining acceptance |
| --- | --- |
| G01 | Local signed owner and client logins, expiry and invitations verified. Production issuer and identity administration remain. |
| G02 | Seven-role API matrix, client isolation, scoped search and private files verified locally. Independent product deployment remains. |
| G03 | Signed suspension and reinstatement, entitlement revocation, and queued workflow cancellation tested. Commercial quotas remain. |
| G04 | PostgreSQL clean migrations, concurrent payment/credit exclusion, duplicate event processing and worker restart passed. Hosted failover remains. |
| G05 | Local PostgreSQL and MinIO restore passed, including private checksums, permissions and automation state. Staged restore policy and incident review remain. |
| G06 | Inquiry through sandbox payment verified with realistic seed data and browser coverage. Broader team preferences and communications production work remain. |
| G07 | Responsive and keyboard smoke evidence captured in the browser suite. Full accessibility audit and every screen/state remain open. |
| G08 | Quote, tax/discount rounding, recurring and partial payments, credit and unpaid cancellation verified. Live GST, PDFs, refunds and statutory document rules remain. |
| G09 | Direct client decisions, revisions, private previews and campaign calendar retained. SLA/ticketing and provider publishing remain. |
| G10 | Multi-line PO/receipt, discrepancy review, amendments, matched bill and partial sandbox payment verified. Production vendor settlement remains. |
| G11 | Verified margin after costs and credits, CSV access and tenant-scope tests. Accounting export and wider reconciliation remain. |
| G12 | Mock inbox and Integration Center, unread state, notes and consent retained. Live delivery and reconnect behavior remain. |
| G13 | Templates, graph and human decisions, cancellation, emergency pause, retry and recovery tested locally. Production provider outage reconciliation remains. |
| G14 | Lifecycle projection tested locally. Commercial billing, quota reconciliation and subscription operations remain. |
| G15 | Signed product allocation retained, without a duplicate Super Admin. A second product and control-plane tests remain. |
| G16 | Outdoor campaign classification and opt-in visual workflow available. Outdoor inventory and additional live adapters remain gated. |
| G17 | Isolated restore and local deployment requirements documented. Production readiness, load tests, compliance and operational sign-off remain. |

See the [pilot instructions and screenshots](docs/PILOT_DEMO.md). Demo accounts use an operator-supplied local password. No live GST invoicing, live payments or live external messages were enabled.

### Open pilot and production work

- Complete the screen-by-screen usability and accessibility review, including assistive technology and all loading, empty and error states. The browser suite covers representative workflows. Full combined activity, conversation and finance histories on every profile remain open.
- Run each seeded case through a fresh inquiry-to-close walkthrough with an agency operator. The seed supplies six realistic cases and the automated suite covers representative end-to-end flows and reconciliation.
- Define paid-invoice refunds, legal tax documents and production reconciliation with the accounting owner before enabling live settlement. Confirm the production issuer, external providers and callback monitoring before a live pilot.
- Finish hosted load and recovery checks and the shared control-plane trial with a second product before commercial sign-off.

### Pilot verification commands and results

Run from the repository root with the documented virtual environment and Node version. For PostgreSQL, supply the connection variables for a disposable test instance and leave `DB_ENGINE` unset. The database role needs permission to create the pytest database.

```bash
export DJANGO_DEBUG=1 DJANGO_ALLOWED_HOSTS=testserver
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py check
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p django -q
DB_ENGINE=sqlite PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p django -q
npm run build --prefix frontend
npm run test --prefix frontend
POSTGRES_PASSWORD=local-compose-fixture docker compose --env-file .env.example config --quiet
```

- PostgreSQL 14.24 passed 49 tests and 12 subtests. The SQLite fallback passed 45 tests and 12 subtests, with four PostgreSQL-specific skips. Migration drift and Django system checks passed. A disposable copy of the original SQLite data retained existing record IDs after migration.
- The TypeScript/Vite production build, Vitest and Compose configuration validation passed.
- The Redis and Celery rehearsal ran `manage.py shell < tests/fixtures/broker_recovery.py` against the disposable broker and restarted worker. The stale publication recovered and produced one execution.
- The restore rehearsal ran `manage.py shell < tests/fixtures/storage_smoke.py`, `RESTORE_REHEARSAL_PHASE=backup manage.py shell < tests/fixtures/restore_probe.py`, `pg_dump -Fc`, `pg_restore --exit-on-error --no-owner` and the restore probe with `RESTORE_REHEARSAL_PHASE=restore`. Source and target used separate PostgreSQL databases and private MinIO buckets. ClamAV fixture scan decisions, object checksums, tenant authorization and the pending automation timestamp passed the restore check.

Run each browser against a fresh SQLite fixture with loopback ports 5173, 8000 and 8765 available. Install the Playwright browsers and their system dependencies first. Set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` only when using a system Chromium executable.

```bash
cd frontend
npx playwright install chromium firefox webkit
for browser in chromium firefox webkit; do
  SQLITE_PATH="$(mktemp /tmp/agencyflow-browser.XXXXXX)" \
    AGENCYFLOW_BROWSER="$browser" npm run test:e2e -- --reporter=line
done
```

Chromium, Firefox and WebKit each passed all eight browser scenarios, including the seeded Finance and Designer views. Keyboard navigation and responsive smoke checks ran on each engine. Browser assertions reconcile the Bluebird customer invoice and margin, show the Maple cancellation credit and verify the designer's restricted access. The walkthrough links to six captures from the running UI and records the verified finance totals for all six seeded projects.

Key source evidence includes the [procurement scenarios](apps/procurement/tests.py), [customer ledger and concurrency tests](apps/journey/test_release2_ledger.py), [seven-role permissions matrix](apps/platform_core/test_pilot_roles.py), [FlowEngine verification](apps/flowengine/tests.py), [Integration Center tests](apps/integrations/tests.py) and [browser scenarios](frontend/e2e).

## Final product refinement gate audit

The following classifications use the complete criteria in [acceptance criteria](ACCEPTANCE_CRITERIA.md) and supersede the historical gate tables above. Each result names the scope of its evidence.

| Gate | Classification | Evidence and outstanding work |
| --- | --- | --- |
| G01 | Partially passed | Signed OIDC fixture and scoped invitations pass. Production issuer, account recovery coverage and hosted lifecycle remain open. |
| G02 | Partially passed | Six profile types and direct-ID denial join the seven-role API matrix. Independently deployed products, queues and storage remain to be exercised. |
| G03 | Passed | Entitlement dependency and queue cancellation tests plus signed suspension and preserved data. Commercial quotas remain under G14. |
| G04 | Passed | Transactional PostgreSQL tests, unique references, concurrent financial reservation, durable outbox and prior Redis recovery. Hosted failure modes remain under G17. |
| G05 | Partially passed | Local OIDC, private-object policy and restore evidence exist. Hosted TLS, monitoring, scanning policy and recovery targets remain open. |
| G06 | Partially passed | Inquiry through payment and delivery browser flows pass locally. Broader configurable alert preferences and all workflow states still need coverage. |
| G07 | Partially passed | Six summary profiles, keyboard focus, reflow and representative browser screens. Profile sections now paginate. Screen-reader and full state-by-state coverage remain open. |
| G08 | Partially passed | Sandbox invoice pricing, payment, independent refund and credit reconciliation implemented. Statutory numbering, tax validation, legal PDFs and unapplied receipt reconciliation remain open. |
| G09 | Partially passed | Calendar, private previews and signed approval/revision are implemented. The owner UAT pass adds portal ticket submission and agency resolution. Live publishing approval stays open. |
| G10 | Passed | Multi-line sandbox quotes, amendments, partial receipts, independent discrepancy review, bill matches and partial payments verified. |
| G11 | Partially passed | Lifetime costing and net collections reflect refunds. Broader accounting import, exports and costing controls remain open. |
| G12 | Partially passed | Mock integrations and normalized signed inquiry intake run locally. Actual provider transport, reconnect and production consent assurance remain open. |
| G13 | Partially passed | Native templates and editor share execution. Existing tests cover pause, replay, versioning, delayed execution, expiry, retry and worker restart. Full provider outage reconciliation and timezone fixtures remain open. |
| G14 | Partially passed | Signed subscription projections gate access and cancel unavailable work. Commercial billing plans and quotas remain open. |
| G15 | Partially passed | Isolated sibling projection uses its own process, database, audience, key and allocation. Hosted control-plane services, queues, object stores and support elevation remain open. |
| G16 | Partially passed | Optional visual automation and outdoor campaign classification exist. Outdoor inventory and production provider adapters remain deferred. |
| G17 | Partially passed | Disposable PostgreSQL query timings and prior recovery drills are recorded. Hosted workload, monitoring and disaster-recovery sign-off remain open. |

### Module changes

| Module | Local status | Remaining work |
| --- | --- | --- |
| Workspace and identity | Role-scoped session and provisioning, effective entitlement checks and local OIDC browser evidence | Production issuer, invitations and account-operation coverage |
| Sales and connected profiles | Search opens six record profiles. Existing lead quotation and conversion remain connected to delivery. | More complete relationships and additional profile entry points |
| Delivery and client portal | Assigned work, milestones, exact-version client decisions, scanned previews, billing and private support requests | Richer collaboration and broader lifecycle coverage |
| Campaigns and creative | Calendar and asset relationships, scoped plan and approvals | Live publishing and optional outdoor inventory |
| Procurement | Multi-line sandbox PO, receipt discrepancies, independent review, bill matching and partial payment | Production vendor settlement and accounting export |
| Finance and costing | Immutable sandbox invoices, credits, receipt-linked refunds, independent decisions, net cash and profitability | Statutory GST, fiscal documents, unapplied receipts and production reconciliation |
| Inbox and Integration Center | Mock connection checks, consent and tracking. Website, Meta and webhook routes accept signed normalized sandbox inquiries. | Production connectors, actual payment callbacks and reconnect handling |
| FlowEngine | Native templates, React Flow validation, execution history, retries, emergency pause and worker restart | Hosted monitoring, wider timing and provider reconciliation cases |
| Shared platform | Signed audience, isolated logical projections, lifecycle, entitlement snapshots and usage report | Hosted product boundary, plans, quotas, support and commercial billing |
| Operations | Disposable restore, worker recovery, measured reads and attachment limit, sampled accessibility sweep | Hosted load and disaster recovery, manual screen-reader review and production sign-off |

### Reproduce the final local checks

Use a disposable PostgreSQL database and preserve the original workspace database. The [pilot walkthrough](docs/PILOT_DEMO.md) gives the fixture startup and accounts. The benchmark adds 2,000 synthetic leads and submits files at the size limit.

```bash
export DJANGO_DEBUG=1 DJANGO_ALLOWED_HOSTS=testserver SANDBOX_LEDGER_ENABLED=1
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py check
env -u PYTHONPATH PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p django -q
env -u PYTHONPATH DB_ENGINE=sqlite PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p django -q
.venv/bin/python tests/fixtures/control_plane_simulator.py
.venv/bin/python manage.py shell < tests/fixtures/profile_performance.py
npm run build --prefix frontend
npm run test --prefix frontend
```

The worker and backup drills use the earlier recorded `broker_recovery.py` and `restore_probe.py` commands. For a delayed restart measurement, set `BROKER_SMOKE_TIMINGS=1` in all worker-probe phases. Both drills were repeated after the refund migration. Redis/Celery recovered a stale event once, and the PostgreSQL/MinIO drill restored private hashes, scan status, scheduled state and tenant access.

For the browser sweep, reuse the `AGENCYFLOW_BROWSER` matrix earlier in this document. To add automated accessibility results, set `AGENCYFLOW_AXE_FILE` to the local `axe.min.js` from `axe-core@4.10.3` and set `AGENCYFLOW_A11Y_REPORT` to a temporary JSON path. The pilot role test writes screen-specific violations and can capture screenshots using `AGENCYFLOW_CAPTURE_DIR`.

### Verified platform and financial behavior

- Disposable PostgreSQL applied both refund migrations with zero drift. A read-only snapshot of the original SQLite workspace upgraded with the same two user IDs, two workspace IDs and ten lead IDs. The suite passed 54 tests and 20 subtests. SQLite passed 49 tests and 20 subtests, with five PostgreSQL-specific skips. The frontend type check, production build and Vitest passed.
- A separate database and process for each simulated product validated the signed audience, invalid and expired signatures, allocation idempotency, product-specific entitlements, active usage, subscription suspension and audit. The AgencyFlow-only fixture did not appear in the sibling database. [Run the simulator](tests/fixtures/control_plane_simulator.py).
- The Finance browser walkthrough requested refunds as the owner, approved one and rejected a separate request as a different Finance employee, then reconciled the credit and net collections. No live channels or payments were enabled.

### Accessibility findings

Chromium with axe-core 4.10.3 reported zero violations on 12 sampled screens. These included Client profile, Overview, Deals and delivery, My Work, Owner dashboard, Campaigns and content, Inbox, Vendors and procurement, Customer ledger, Project profitability, Integration Center and Automation Center. Keyboard assertions confirmed search activation, record-heading focus and opening a disclosure. The client profile reflowed without document overflow at 360 CSS pixels. The compact navigation, visible focus ring, responsive record buttons and protected-file links remain keyboard accessible in those states.

The automated sweep covers sampled states and cannot establish WCAG conformance. Manual screen-reader operation, alternate zoom and high-contrast modes, populated error states, date pickers and the visual editor canvas still need review. The validation reference is [W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/).

### Measured local operations

The [PostgreSQL benchmark](tests/fixtures/profile_performance.py) used 2,000 synthetic leads plus the six-project pilot, 19 timed requests per path and Django's in-process HTTP client. These figures measure local application and database work. Hosted TLS, network delay and production traffic are outside this run.

| Request | SQL queries | Median | p95 |
| --- | ---: | ---: | ---: |
| Scoped lead search, 10 matches | 19 | 33.6 ms | 67.4 ms |
| Lead list, page 20 | 17 | 44.0 ms | 62.7 ms |
| Project 360 | 27 | 57.0 ms | 297.4 ms |
| Customer ledger | 19 | 17.5 ms | 19.9 ms |
| Project profitability | 20 | 19.0 ms | 23.5 ms |

- Four threads completed 100 mixed requests in 1.69 s, with 59.0 requests/s, a 63.0 ms median and a 103.4 ms p95. The 27-query profile path and its observed tail remain candidates for optimization with larger profile histories.
- Private local storage accepted and quarantined an 8 MiB attachment in 36.0 ms. An attachment one byte larger was rejected with HTTP 400 in 25.8 ms. The separate MinIO rehearsal verified scans and restore hashes.
- Redis/Celery acknowledged ten synthetic lead events in 1.09 s at one-second polling resolution. A delayed action completed 3.13 s after the restart probe began and was observed 1.82 s after its scheduled time. The restarted solo worker's RSS snapshot was 103,060 KiB.

### Remaining pilot limitations

Profiles include real related records through existing domain relations. Some older domains lack record links for vendor correspondence, multiple contacts and project-specific finance adjustments. Profile sections paginate, while historical event coverage follows the connected records already present in the data model. Profile sections return up to 20 authorized records per request. Pending refund requests reserve balances until independent approval or rejection. Rejection releases the reservation and preserves its review history. A requester withdrawal action remains open. Sales ticketing beyond the client portal, provider-specific callbacks, live integrations, statutory GST release and hosted scale checks still require the relevant implementation or approval recorded in the gate table.

### External release blockers

Production identity and provider callback verification require approved issuer and provider credentials. Statutory GST and legal invoice output require approved tax components, numbering, jurisdiction and reconciliation decisions. Hosted performance, recovery targets and control-plane separation require an authorized staging environment. Keep production deployment, real sends and payment execution gated until those approvals and rehearsals are complete.

### Browser execution results

The eight-scenario suite passed on Chromium and Firefox with independent refund approval and rejection in the pilot flow. WebKit passed all eight on the preceding refinement build. The later full WebKit invocation stalled during the test's sign-out/sign-in navigation. After removing the duplicate login navigation, the complete Finance and Designer scenario passed separately on Chromium and WebKit. Both targeted runs covered the rejected-credit label and recorded Bluebird's final INR 575.00 payment. The final customer receivable was zero and project gross profit stayed INR 795.00.

## Owner UAT handoff

The [owner testing guide](docs/OWNER_UAT.md) contains the local address, seven role accounts, launcher commands and ten numbered owner scenarios. The application runs with Vite, Django, isolated PostgreSQL, Redis 7, the Celery worker and Beat. Business records in the running fixture were left at their seeded state. The live browser smoke signed in as each of the seven roles and verified the client's finance API denial. Ten [running-application captures](docs/OWNER_UAT.md#screens-from-the-running-sandbox) are linked in the guide.

- Profile sections now provide independent 20-record pages. The test verifies nonoverlapping pages and direct-ID restrictions. The client support request feature covers submission replay, private visibility even on a shared project, staff reply and resolution, and denial after grant revocation. The [client support illustration](docs/pilot-screenshots/client-support-mobile.png) comes from the isolated browser acceptance run.
- PostgreSQL passed 55 tests and 20 subtests with no migration drift. SQLite passed 50 tests and 20 subtests with five PostgreSQL-specific skips. The portal migration applied to the new live UAT database.
- Native queue and scheduled action processing are available. Redis 6 on this host failed to run the worker. The launcher now requires Redis 7 or later, and the ongoing application uses Redis 7.4.2. The launch leaves private uploads quarantined unless an operator supplies a configured local scanner.
- Release 3 remains outside this milestone. Owner sign-off, remaining local refinements in the gate audit, and external release conditions remain separate from the automated test results.

Latest owner-pass results also include eight Playwright scenarios each on Chromium, Firefox and WebKit, a successful TypeScript/Vite build, one Vitest test, and zero axe violations across 12 sampled Chromium screens. Browser tests reached the new client ticket, staff reply and requester confirmation on every engine. The matrix used its own disposable data and did not settle balances in the running owner fixture.

## Frontend product restructuring

The [frontend refinement audit](docs/FRONTEND_REFINEMENT.md) maps the role-filtered navigation to existing modules, permissions, read routes and write workflows. The redesigned sandbox is running on loopback port 5174 with the previous demo database. All seven previously established demo seats still authenticate.

The restructure adds linked browser-history routes, a collapsible shell, a unified role entry point, real owner attention and financial summaries, and separately paged sales and delivery directories. The client-sharing workspace separates access, approvals, milestones/contracts and support. Recurring schedules are managed from the sandbox customer ledger, and the native automation editor remains available. The owner guide now documents the new entry points.

No production deployment, live financial transaction or external message was used. The [before-and-after screenshots](docs/FRONTEND_REFINEMENT.md#before-and-after) document the changes. Remaining gaps and owner sign-off are recorded in the refinement audit.

PostgreSQL passed 56 tests and 20 subtests without schema drift. SQLite passed 51 tests and 20 subtests with five PostgreSQL-specific skips. The frontend build and Vitest passed. Chromium, Firefox and WebKit each passed eight browser scenarios. The final live axe scan found zero violations across 18 sampled pages, and mobile keyboard focus returned to Menu after Escape. The running sandbox was reloaded from its existing database and all seven demo accounts were verified again.

## Commercial CRM usability and live owner path

The [commercial UX handoff](docs/FRONTEND_REFINEMENT.md#commercial-usability-pass) documents the directories, profiles, financial controls, template-first automation and separate Operations Lab. The six original pilot scenarios remain in their original workspace. Both workspaces are sandbox-only on local port 5174.

- The operational directories expose business-specific columns and profile links. The app can edit inquiry contact, assignee, requirements, follow-up and notes through a scoped dialog. Archive confirmation applies to leads without deals. It leaves historical deals intact. Client contact edits and exact quotation-version views are available without rewriting financial records.
- The owner dashboard separates the reporting period, current balances and lifetime reviewed project margin. Activity uses actual audit rows. The Operations Lab adds active work and an expired execution from the native engine under a simulated fixture clock.
- All seven roles authenticated in the Operations Lab. A fresh owner-operated acceptance case used only visible controls in the running application. The owner edited and assigned the inquiry, saved and opened two quote versions, converted the current quote, assigned and completed a task, recorded proof approval, issued the invoice, and posted two payments. INR 1,200.00 was collected, with INR 0.00 outstanding. A separate INR 200.00 sandbox expense and cost review showed INR 1,000.00 gross profit and 83.33% margin. [Invoice evidence](docs/commercial-ux/fresh-settled-invoice.png) and [profitability evidence](docs/commercial-ux/fresh-profitability.png).
- PostgreSQL passed 57 tests and 20 subtests without migration drift. The frontend type check, production build and Vitest passed. The scope and role tests reject foreign assignment and contact edits. No production deployment, live connector or real payment was used.

The final source passed 52 SQLite tests and 20 subtests with five PostgreSQL-specific skips, plus TypeScript/Vite and Vitest. Chromium and WebKit each passed all eight browser scenarios. Chromium axe scans reported zero violations across 12 sampled screens. Three additional live checks covered the filtered pipeline, inquiry editor and automation setup dialog. Keyboard checks opened a record, preserved the pipeline filter on reload, and returned focus after Escape.

Firefox passed seven scenarios in the matrix. Its inquiry form was cleared during a Vite hot reload. The same end-to-end case passed on an isolated Firefox rerun with stable assets. The owner sandbox returned HTTP 200 after verification.
