# AgencyFlow implementation roadmap

Approval of the [master blueprint](AGENCYFLOW_MASTER_BLUEPRINT_V2.md) precedes code changes. Release dates and staffing follow approval. Complete each phase and its [acceptance gates](ACCEPTANCE_CRITERIA.md) before widening rollout. R1 supports a controlled pilot; R2 supports the agency’s operating lifecycle; R3 supports commercial multi-product operation.

| Phase | Depends on | Deliverables | Verification and exit |
| --- | --- | --- | --- |
| Approval | Stakeholder review | Resolve D1–D6 for R1, select identity/storage/email test environments and decide prototype migration. Record decisions and action owners. | Approved design and a verified test/staging plan; no production data migration without a separate approved plan. |
| R1.1 Foundation | Approval | Separate control/product schemas and deployment boundaries, custom user, OIDC/MFA/CSRF, local membership, entitlement projection, invitation/provisioning, granular permissions, tenant relationships, private files, audit, outbox, durable receipts and financial invariants. Set up CI, container environments and PostgreSQL fixture migrations. | G01–G05 pass for delivered infrastructure; concurrency and rollback tests on real PostgreSQL; test account activate/suspend/recover exercise. |
| R1.2 Working MVP | R1.1 | SPA shell, role dashboards, global search, initial Lead/Client/Project 360s, service catalog, lead follow-up/assignment, sales conversion, projects/tasks, in-app alerts, two demo agencies and operator provisioning. | G01–G07 on staging. Pilot walkthrough records issues and resolves release blockers. Publish operating runbook and restore evidence. |
| R2.1 Commercial documents and finance engine | R1 exit and approved D3 assumptions | Proposal/version/PDF and contract workflow, packages, invoicing, taxes, expenses, allocations, settlements, credits/refunds, recurring billing and throughput/reconciliation tools. | G08 and G11 finance portion. Reconcile fixtures and retry every financial command. |
| R2.2 Complete Agency Operations | R1 exit; R2.1 for procurement, portal invoices and costing | Campaign/content/assets, client approval, team/Employee 360, Vendor 360, POs/vendor bills, project costing, inbox/email, client portal/support, reports, imports/exports and notification realtime. Publish scoped staff/client permissions and setup guidance. | G09–G12 plus R1 regression. Team and client complete the integrated journey from campaign brief to payment. |
| R2.3 Template automation | R1 durable events; each R2 domain’s stable event contract | Template rule activation, dry run, schedule/cancel, retry/dead letters and versioned execution. Enable templates only for delivered modules. | G13. Exercise provider outage, scheduler failover, broker loss and replay in staging. R2 exits once G01–G13 pass and pilot sign-off is recorded. |
| R3 Commercial SaaS | R2 exit and D4/D5 confirmation | Shared Super Admin console, product allocation lifecycle, usage and quotas, commercial billing, upgrades/downgrades, support/health, advanced builder, privacy/compliance operations and hardening. Eligible provider integrations and optional modules land behind separate entitlements after their adapters and tests pass. | G14–G17 and all prior gates. Run multi-product isolation tests with a second product sandbox, commercial billing reconciliation, production-like restore and a monitored rollout. |

### Sequencing and operating handoff

Use additive migrations, then backfill and verify, then constrain or remove obsolete paths in a subsequent release. For D6, inventory prototype tables and data classification first. If reusing records, map user identity, workspace IDs, ownership and notification history explicitly, reconcile counts and relationships in dry runs, and retain a rollback snapshot. Use compatible service/event changes for rolling deployments. Seed data is development/staging only.

Each release ships setup in clear Hinglish with exact project paths and commands, environment variable reference, seed procedure, health and smoke-test commands, migration/rollback steps, private backup/restore, support contacts, alert thresholds, known issues, and release notes. Use feature flags/entitlements for rollout and rollback of optional capabilities. Stable operations require owners for backup, incidents, provider reconciliation, privacy requests and platform support.

### Demo fixture set

| Workspace | Fixtures and intended journey |
| --- | --- |
| MK Publicity Demo · INR · Asia/Kolkata | Fictional owner, manager, seller, designer and finance user. Leads from Instagram, web, WhatsApp, phone and referral, including shared-contact duplicate review. Clients Cedar Court Foods and Daybreak Learning, service packages, won/lost stages, versioned proposal, retainer and project/task examples. R2 campaign with calendar, creative revision and approval, same-thread email and support, printer vendor, partial receipt and matched bill, payments, invoice, cost postings and reminder rules. |
| Sample Creative Studio · INR · Asia/Kolkata | Separate owner, employee and client, different leads, clients and campaigns. Reuse fictional reference strings and file names to exercise workspace uniqueness and search isolation. One staff user may belong to both workspaces with different roles. |
| Second product sandbox · R3 | Same organization allocated to a second product with a distinct tenant ID, DB and store. Trial, paid, past-due and cancelled subscriptions, duplicate webhook deliveries, excess usage on downgrade, disabled modules with historical records, separate operator support cases. |

Use synthetic names and reserved test email domains, safe phone fixtures and provider sandboxes. Seed versioned fixtures idempotently and make timestamps relative to the fixture clock. R2 costing fixture uses net project invoice ₹100,000, direct costs ₹42,000 and margin ₹58,000 before unrelated costs. Separate fixture uses an invoice of ₹118,000 and two payment allocations of ₹40,000 and ₹30,000, leaving ₹48,000 outstanding. These are arithmetic fixtures independent of tax policy approval. Add duplicate events, failed actions and overdue tasks to support a complete test walkthrough.

## Approved R1 vertical slice

The implementation authorization expands Working MVP to include a connected quotation, approval, invoice and payment path. Sequence after R1.1 and the CRM/delivery portion of R1.2: issue and accept a basic versioned quotation, convert the won deal to a client/project, assign a task, submit and approve an exact deliverable version, issue an invoice and record and allocate sandbox/manual payments. R1 exits only after the relevant G08 and G09 scenarios pass for this slice. R2 retains detailed proposal/contract/retainer workflows, campaign and revision tooling, broader portal, recurring billing, vendor settlements and reporting. Live GST posting still requires approved tax policy.

## FlowEngine sequencing

R1.1 verifies OIDC, tenant controls, scanning, PostgreSQL, broker recovery and permissions using local fixtures before production-provider sign-off. Establish FlowEngine's internal adapter contract, versioned database execution and basic Automation Center on the shared outbox. Add signed website intake and lead assignment first, then register event-driven in-app templates alongside available follow-up, quotation, approval and invoice services. The R1 journey uses a lab-only ledger with manual sandbox payments and staff-recorded approval evidence. Remaining service-based task generation, recurring invoices, summaries, escalation, contract and live-provider workflows follow their owning modules. React Flow is a later UI enhancement and uses the same validated rule model.

### Agency operations verification sequence

Rehearse R1 database and private file restoration in disposable services. Verify the client portal, campaign/calendar and creative pipeline, followed by procurement, project costing and the inbox. Verify periodic and visual FlowEngine paths on the shared worker infrastructure. Local delivery is independent of production identity, communications, payments and staged restore approvals.

### Pilot exit evidence

Reconcile the synthetic pilot scenarios in project profitability. Verify line-level vendor matching, independent review, partial payment and adjustment audit. Exercise client and employee roles, restore the database and private files in isolation, and check the browser matrix. Keep production secrets, accounting approval, live provider activation and staged operational sign-off separate from the local pilot.

### Pilot refinement verification

Verify six scoped profiles, two-person sandbox refunds, the signed product audience and normalized signed sandbox inquiry intake before pilot handoff. Measure synthetic query counts and response latency in PostgreSQL. Stage the production callback, second-product deployment, load, disaster recovery and statutory workflows after their required access and business approvals are available.
