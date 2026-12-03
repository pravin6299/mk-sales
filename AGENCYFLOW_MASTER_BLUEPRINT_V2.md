# AgencyFlow CRM master blueprint v2

Status: product direction approved · 3 December 2026

AgencyFlow is a multi-tenant business management product for advertising, creative, digital, PR, web, SEO, social and production agencies. MK Publicity in Surat is the pilot. The pilot defaults to INR and Asia/Kolkata. Each agency configures its operating locale. The responsive web app serves internal staff, owners and invited clients. The API supports future mobile clients.

[Architecture](ARCHITECTURE.md) · [Database design](DATABASE_DESIGN.md) · [UI/UX](UI_UX_GUIDELINES.md) · [Roadmap](IMPLEMENTATION_ROADMAP.md) · [Acceptance](ACCEPTANCE_CRITERIA.md) · [Build status](BUILD_STATUS.md)

## Product lifecycle

Capture → qualify → follow up → quote → win → deliver → approve → bill → collect → measure profitability. An agency chooses which optional modules appear and can add them as it grows. The workspace keeps shared records such as clients and projects as common references. A 360-degree detail page serves as the entry point for related work, with independent permissions for every section.

## Release scope and original requirement coverage

R1 is **Working MVP**, R2 is **Complete Agency Operations**, and R3 is **Commercial SaaS**. Each row defines ownership of the original capability and its planned expansion.

| Original blueprint area | Scope and release |
| --- | --- |
| §§1–3, 7–9, 12–13, 15–18 · Foundation | R1 repository inspection, status and runbook, custom user, agency memberships, granular object permissions, role-aware navigation, audit, private files, deployment baseline and automated tests. Apply security and tenant checks in every release. R3 completes commercial hardening. |
| §§4.1–4.2 · Accounts and agency setup | R1 invited signup with verified email, sign-in, reset, logout, session revocation, profile, workspace switch, invitations and roles. Authorized control operator provisions pilot agencies. Activation lands on the dashboard immediately. Optional checklist covers logo, address, contacts, industry, services, business hours, working days, timezone, currency, tax defaults, team and notifications. R2 adds provider integration setup. R3 adds commercial provisioning and billing administration. Privileged MFA starts in R1. |
| §§4.3, 11 · Dashboard and navigation | R1 lead counts and conversion, clients, projects, pending tasks, lead follow-ups, activity and daily priorities. R2 adds project-status and revenue charts, collections, approvals, overdue invoices and costing. All metrics use scoped data and date filters. |
| §§4.4–4.5 · Leads and clients | R1 create/view/edit/archive, built-in and custom sources, assignment, stage/status, service interest, budget and expected value, follow-ups, notes, files, activity, duplicate review, search/filter/sort/page and lead-to-deal/client conversion. Client profile covers contacts, company, status, communications and authorized records. R2 adds permissioned import/export, full service history, portal and file sharing. |
| §§4.6–4.8 · Services and sales | R1 service catalog/categories, pipeline/stages, activity, value, owner, close date, win/loss and conversion to client/project. R2 packages/items, billing frequencies, tax and public/internal descriptions, quotations, versioned proposal PDFs, sent/viewed where supported/accepted/rejected/expired states, acceptance evidence, contracts and retainer renewal. |
| §§4.9–4.11 · Delivery | R1 manual/from-deal projects, client, owner/team, dates, priority/status, milestones, linked services, task CRUD, checklists, comments, assignments, private files, progress, timelines and My Tasks. R2 templates, Kanban/calendar, dependencies, recurring tasks, time tracking/timesheets, deliverable versions, sharing and approvals, revision workflows, reminders and escalation. |
| §4.12 · Team | R1 membership, roles and staff roster. R2 employee 360, departments, schedules, holidays, workload and optional attendance/leave. |
| §4.13 · Finance | R1 financial data types, numbering, posting and allocation invariants, with tests. R2 invoice PDF/numbering, tax and GST configuration, invoices and items, partial payments and allocations, expenses/categories, refunds/credits, recurring billing, reminders and finance reports. |
| §§4.14–4.15 · Client portal and support | R2 invitation-based client membership, scoped dashboard, explicitly shared project/milestone/task/document/deliverable, approval and revision actions, invoice/payment status, announcements, support tickets, staff assignments, priority/status, messages/files and private staff notes. SLA reporting is optional R3. Product help tickets are distinct platform records. |
| §§4.16, 5–6 · Alerts and automation | R1 in-app lead alert, unread counts, history, read controls, activity/audit, preferences and durable outbox. R2 template rules, scheduling, logs, replay, enabled/paused states, email and authenticated real-time updates. R3 advanced visual builder, optional Web Push, official WhatsApp, signed allowlisted outbound webhooks and enhanced delivery analytics. See Architecture for event and template inventory. |
| §4.17 · Reporting | R1 conversion and project summaries. R2 lead source, pipeline/wins/losses, revenue and balances, project delivery, task completion/overdue, team workload, client performance, costs and margin, scoped dates and exports. R3 optional advertising/analytics connectors. |
| §§8–10 · Stack and API | R1 Django, DRF, PostgreSQL, Celery, Redis and modular monolith. React/TypeScript/Vite/Tailwind/shadcn/ui/TanStack Query supersede templates/HTMX for the product UI. Chart.js and Lucide remain. R1 versioned APIs, OpenAPI, consistent errors, rate limits and pagination. |
| §14 · Demo | R1 two isolated fictional workspaces. R2 enrich data with campaigns, approvals, finance, vendors, inbox and rules. R3 add a second product allocation and trial/billing fixtures. |
| §§15–17 · Operations and release | R1 clean deploy, CI, backups and restore drill. R2 provider operations, finance and delivery reconciliations. R3 billing, plans/usage, observability, production load tests, privacy/tax review and launch controls. |

## Expanded agency operations

| Capability | Workflow and boundaries |
| --- | --- |
| Campaigns and content calendars · R2 | Create a campaign under one client and project. Record objective, channels, budget, owner, dates and KPIs. Schedule content in workspace time, approve the exact version, and record publication with a URL or provider ID. Internal scheduling and publishing status live in R2. Provider publishing is optional R3. |
| Creative assets · R2 | Upload into private storage, scan, create versions, link assets to campaigns/tasks/deliverables, record rights and expiry, tag and search. A client receives an explicit share scoped to a version. Expired or revoked shares block new downloads. |
| Vendors and procurement · R2 | Manage vendor 360, categories, contacts, rate cards, terms and assessments. Request, approve, issue and receive a PO. Match vendor bills to order/receipt or record a reason and approval for an exception. Credit notes, disputes, partial receipts and partial payments retain their own history. |
| Project costing and profitability · R2 | Budget labor, vendor and other direct costs by project. Calculate committed, actual and forecast separately. Actuals use approved time at snapshotted rate, posted vendor bills and posted direct expenses. Earned revenue for internal margin uses posted project invoice lines net of tax and credits. Cash collections and recoverable tax are displayed separately. Unallocated costs stay visible for finance review. |
| Unified inbox · R2 | Start with transactional email replies and portal support threads. Deduplicate incoming provider records, identify or review contact matches, then explicitly link to lead/client/project. Assign, label, reply, snooze or resolve. Separate internal notes from recipient-visible messages. R3 adds optional official WhatsApp and further providers. No connection means no simulated delivery or empty provider configuration requirement. |
| Outdoor inventory · optional R3 | Catalog sites, faces, formats, locations, availability, rate cards and ownership. Create expiring holds, confirmed bookings and proof of posting. Prevent overlapping active holds or bookings for the same face. Link booked placements and costs to campaign/project. |

## Product and module policy

Core includes identity, workspace, permissions, audit, entitlements, search infrastructure and notifications. Optional modules are named keys with a dependency graph. Product allocation and an active subscription or pilot grant establish the maximum available set. Agency toggles narrow that set. Feature access also requires the applicable permission and record scope. Portal and procurement depend on delivery or finance capabilities as defined in Architecture. Disabling a module preserves records and stops its new actions and automations. Existing financial and contractual obligations can be accessed through a narrowly scoped read/settlement path.

## User journeys

1. **Activate a workspace.** Platform operator provisions an organization and AgencyFlow allocation and sends an owner invitation. The owner verifies identity, enrolls MFA, accepts and lands on the workspace dashboard. They invite a sales executive and open the optional checklist later.
2. **Convert an inquiry.** A salesperson captures a website referral with name, contact and source. The form highlights a possible duplicate. The owner receives a permission-checked alert. Sales assigns a follow-up, records the conversation and starts a deal. Winning the deal resolves its client and optionally creates one project in the same operation.
3. **Deliver a campaign.** A manager creates campaign milestones and content slots. A creative submits a versioned asset. The client opens a share, requests a revision and approves the replacement version. The manager records publication and sees progress in Project 360.
4. **Buy and reconcile.** A manager submits a PO for print production. Finance approves it, records a partial receipt and reviews a quantity mismatch before posting the vendor bill. The posted bill and approved labor update costs. Finance issues an invoice, allocates two payments and checks margin independently of collections.
5. **Handle inbound work.** Staff open a reply in the inbox, resolve an ambiguous contact match, link it to a client/project, add an internal note and reply in the original channel. Client users see the external thread through their explicitly shared access.
6. **Manage access.** Platform staff allocate a second product to the same organization without granting access to its business data. An owner disables a module, reviews affected jobs and confirms. Data is retained. Re-enablement restores authorized access and requires review before rescheduling missed jobs.

## Deferred and optional

R3 advanced automation, subscription billing, public-facing integration endpoints, external calendar/storage/payment/advertising integrations, outdoor inventory, official WhatsApp and browser/mobile push follow the operational release. Native mobile apps, additional SSO methods and AI suggestions follow R3 or a separate approval. AI is off by default and requires a data-processing review, tenant opt-in, tenant-scoped inputs and human confirmation before any write, communication, approval or financial action. Prototype requirements superseded by V2 are the template/HTMX frontend, public self-serve workspace creation and a visual-builder-first rollout.

## Decisions to approve

- **D1** Adopt invitation-only workspace activation and operator provisioning for the pilot. Confirm when commercial self-service provisioning is needed.
- **D2** Approve the shared control-plane boundary, independent product deployments/databases and the production identity provider selection.
- **D3** Confirm pilot tax jurisdiction, invoice numbering and discount/rounding policy, accounting export needs, and the base-currency-only profitability model. Validate with local professionals before live posting.
- **D4** Confirm email provider, permitted inbound/outbound use, deployment region, retention and deletion periods, and backup RPO/RTO targets.
- **D5** Confirm which optional modules and commercial integrations enter each release, including outdoor, attendance, WhatsApp, push, SLA reporting and payment providers.
- **D6** Select prototype reuse or an authorized rebuild after a code and data review. Preserve any existing data until reviewed.

### Implementation authorization and scope precedence

The approved Working MVP includes a connected minimal quotation, version-bound approval, invoice and payment workflow. The [roadmap amendment](IMPLEMENTATION_ROADMAP.md#approved-r1-vertical-slice) takes precedence over the earlier release table where those operations were listed only in R2. R2 expands the same models and services. The product direction is approved; provider and operating-policy decisions recorded in [build status](BUILD_STATUS.md) remain open.

### Native FlowEngine decision

AgencyFlow uses FlowEngine, an internal reusable Django component. Product adapters register supported event contracts, conditions and domain commands. Existing PostgreSQL outbox events feed FlowEngine through Celery and Redis. Celery Beat polls durable scheduled work. No external workflow platform is part of the stack. React Flow is reserved for a later optional visual editor.

The first Automation Center includes lead assignment, round-robin sales assignment and in-app follow-up, quotation, approval and sandbox invoice reminders. Website inquiry intake uses an authenticated connector and existing lead deduplication. Each further template requires its business data, permissions and domain command. Live messaging and financial execution require separate explicit authorization.

### Agency operations rollout

The entitlement-scoped operations increment adds direct client approvals, campaign calendars, creative versions, sandbox procurement and costing, a staff inbox, owner reports and an optional FlowEngine visual editor. Client decisions require the invited identity and exact shared version. The original staff-recorded evidence path remains available for unshared pilot deliverables. Local sandbox verification is separate from operational and commercial acceptance.

### Pilot readiness increment

Locally verified pilot scope now includes multi-line sandbox procurement, independently reviewed receipt discrepancies, order changes, immutable customer credits, configurable sandbox tax and discount snapshots, and an integration management view. Use the [pilot walkthrough](docs/PILOT_DEMO.md) for synthetic scenarios. Production sign-off requires the separate provider, finance and deployment gates.

### Final pilot refinement

Workspace search opens record profiles for leads, clients, projects, campaigns, employees and vendors. Profiles summarize actual records and link to authorized workflows. The sandbox customer ledger records independently approved refunds, optionally with matching credits. Owner reports distinguish gross receipts, refunds and net collections. Hosted and statutory acceptance remain governed by the release gates.
