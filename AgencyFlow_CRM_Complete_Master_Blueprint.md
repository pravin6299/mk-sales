# AgencyFlow CRM --- Complete Master Project Blueprint

## Product Requirements, Technical Architecture, Automation Engine & Premium UI/UX Specification

**Document purpose:** Master implementation brief for Claude or a
development team.\
**Product:** AgencyFlow CRM\
**Initial pilot:** MK Publicity, Surat, Gujarat, India\
**Product model:** Multi-tenant SaaS for service agencies\
**Initial platform:** Responsive web application (desktop, tablet and
mobile browsers), API-ready for future native mobile apps\
**Design:** Premium Minimal, Light Theme, Left Sidebar, Balanced
Dashboard\
**Default demo locale:** Asia/Kolkata timezone and INR currency

------------------------------------------------------------------------

# PART 1 --- MASTER INSTRUCTIONS FOR THE IMPLEMENTING AI

You are the lead software architect and senior full-stack Django
engineer responsible for implementing AgencyFlow CRM.

Before writing code:

1.  Inspect the existing repository, installed packages, operating
    environment and current project structure.
2.  Read this entire specification.
3.  Identify what already exists and what is missing.
4.  Create or update `BUILD_STATUS.md` with milestones, completed work,
    pending work, known issues and exact run commands.
5.  Do not overwrite working code without understanding it.
6.  Build in milestones. Do not generate a huge collection of
    disconnected files in one response.
7.  Write actual working code, migrations, templates, tests and
    configuration. Do not leave pseudocode, TODO-only implementations or
    fake buttons.
8.  Run tests and fix errors after each milestone.
9.  Never hardcode credentials, API keys, secrets or production URLs.
10. Enforce tenant isolation in every query, API, background job, file
    access and notification.
11. Use database transactions and reliable event handling for critical
    workflows.
12. Keep the implementation understandable and maintainable for a
    developer learning Django.
13. Explain important setup commands and file locations in clear
    Hinglish when providing implementation guidance.
14. Do not silently omit requirements. If a feature must be deferred,
    record it in `BUILD_STATUS.md` and explain why.
15. Start with repository inspection and the foundation milestone.

The project must be a production-oriented modular monolith, not a
microservices system.

------------------------------------------------------------------------

# PART 2 --- PRODUCT VISION

## 2.1 What AgencyFlow does

AgencyFlow is an all-in-one CRM and agency operations platform. It helps
service agencies manage their complete business lifecycle:

Lead → Follow-up → Deal → Client → Proposal/Contract → Project → Tasks →
Deliverables/Approvals → Invoice → Payment → Reports.

The product should reduce manual work, make agency operations visible,
and help owners understand what needs attention.

## 2.2 Target customers

-   Advertising and marketing agencies
-   Digital marketing agencies
-   Social media management agencies
-   Creative and branding studios
-   Web development agencies
-   SEO agencies
-   Design agencies
-   PR and publicity agencies
-   Video and production agencies
-   Other service-based agencies

## 2.3 Product principles

-   Easy for non-technical agency owners.
-   Minimal clicks and simple language.
-   One source of truth for leads, clients, projects and payments.
-   Automations should reduce repetitive work.
-   Each agency's data must remain private.
-   Responsive web experience from day one.
-   Configurable workflows without requiring coding.
-   Role-based access and clear accountability.

## 2.4 Initial pilot

Use MK Publicity as the initial demo/pilot agency. Do not hardcode it as
the only agency. The system must support multiple unrelated agencies
from the beginning.

------------------------------------------------------------------------

# PART 3 --- USERS, TENANTS AND PERMISSIONS

## 3.1 Tenant model

An Agency is a tenant. Every agency-owned business record must be
associated with the correct agency.

A user may belong to one or more agencies through Membership records.
The active agency/workspace must be explicit.

## 3.2 Roles

Suggested built-in roles:

1.  SaaS Super Admin --- platform-level administration.
2.  Agency Owner --- full control over their agency.
3.  Agency Admin --- manages agency operations and settings as
    permitted.
4.  Manager --- manages assigned teams, leads and projects.
5.  Sales Executive --- leads, follow-ups and deals.
6.  Team Member --- assigned tasks and projects.
7.  Finance Staff --- invoices, payments and expenses.
8.  Client User --- limited client portal access.

Support granular permissions, not only hardcoded role-name checks.

## 3.3 Permission requirements

-   Enforce permissions on the server, not only by hiding UI elements.
-   Scope all agency queries by active agency membership.
-   Prevent users from guessing IDs to access another tenant's records.
-   Restrict financial and employee information to authorized roles.
-   Client users may only access records explicitly shared with their
    client account.
-   Record important permission and administrative changes in audit
    logs.

------------------------------------------------------------------------

# PART 4 --- PRODUCT MODULES

## 4.1 Authentication and accounts

-   Sign up and sign in.
-   Secure password reset.
-   Email verification.
-   Logout and session management.
-   Custom Django user model created before the first migration.
-   Agency invitations.
-   Membership management.
-   User profile and preferences.
-   Optional future MFA.
-   Secure session and CSRF settings.

## 4.2 Agency onboarding and settings

-   Create agency/workspace.
-   Agency name, logo and contact information.
-   Industry and services.
-   Timezone and currency.
-   Business hours and working days.
-   Default tax configuration.
-   Team invitations.
-   Notification preferences.
-   Integrations setup.
-   Onboarding checklist.

Default demo values: Asia/Kolkata and INR. Each agency must be able to
configure its own timezone and currency.

## 4.3 Dashboard

Provide a balanced dashboard with:

-   Total leads.
-   New leads.
-   Active clients.
-   Active projects.
-   Pending tasks.
-   Revenue and payments received.
-   Lead conversion chart.
-   Revenue chart.
-   Project status chart.
-   Recent activity.
-   Today's priorities.
-   Upcoming follow-ups.
-   Pending client approvals.
-   Overdue invoices.

Dashboard content must respect permissions. Owners/managers can see
agency-level metrics as authorized; employees see their assigned work.

## 4.4 Lead management

-   Create, view, edit and archive leads.
-   Lead sources: website, Instagram, Facebook, WhatsApp, referral,
    phone, manual, advertisement and configurable custom sources.
-   Lead status and pipeline stages.
-   Lead assignment and reassignment.
-   Interested service.
-   Budget and expected value.
-   Follow-up date and reminders.
-   Notes and attachments.
-   Activity timeline.
-   Duplicate detection by normalized phone/email where appropriate.
-   Convert lead into client/deal.
-   Import/export with permission checks.
-   Search, filters, sorting and pagination.

Essential lead form fields should be short: name, phone, source.
Secondary information should be optional or expandable.

## 4.5 Contacts and clients

-   Client profile and contact persons.
-   Company/client details.
-   Contact information.
-   Service history.
-   Associated deals, projects and invoices.
-   Notes and communication history.
-   Client status.
-   Client portal access.
-   Client-specific documents.

## 4.6 Services, packages and pricing

-   Service categories.
-   Agency services.
-   Packages and package items.
-   Pricing and billing frequency.
-   Optional tax configuration.
-   Internal descriptions and client-facing descriptions.
-   Active/inactive state.

## 4.7 Sales pipeline, deals and proposals

-   Configurable sales pipelines and stages.
-   Deal value and expected close date.
-   Deal owner.
-   Deal activity.
-   Proposal and quotation creation.
-   Proposal versions.
-   Proposal PDF generation.
-   Proposal status: draft, sent, viewed where supported, accepted,
    rejected, expired.
-   Client acceptance tracking.
-   Deal won/lost reason.
-   Convert won deal into client/project/contract using controlled
    workflow.

## 4.8 Contracts and retainers

-   Contract details and dates.
-   Services included.
-   Retainer amount and billing frequency.
-   Start/end dates.
-   Renewal date.
-   Renewal reminders.
-   Contract document storage.
-   Status and audit history.

## 4.9 Project management

-   Create projects manually or from won deals.
-   Project templates.
-   Project owner and team.
-   Client association.
-   Project start and due dates.
-   Status and priority.
-   Milestones.
-   Project services.
-   Progress calculation.
-   Files and deliverables.
-   Project activity timeline.
-   List, Kanban and calendar views.

## 4.10 Task management

-   Create and assign tasks.
-   Task priority, status and due date.
-   Checklist items.
-   Comments.
-   Attachments.
-   Dependencies.
-   Recurring tasks where needed.
-   My Tasks and team task views.
-   Overdue task handling.
-   Time tracking.
-   Task reminders and escalation.

## 4.11 Client approvals and revisions

-   Share deliverables with clients.
-   Versioned deliverables.
-   Approve/reject/request revision.
-   Approval comments.
-   Revision request tracking.
-   Approval due dates.
-   Reminder automation.
-   Audit history.

## 4.12 Team management

-   Team members and departments.
-   Employee profiles.
-   Work schedules.
-   Attendance and leave management if enabled.
-   Workload visibility.
-   Assigned projects and tasks.
-   Role and permission management.

## 4.13 Finance

-   Invoices and invoice items.
-   Invoice numbering per agency.
-   Tax/GST configuration appropriate to agency jurisdiction.
-   Payments and partial payments.
-   Payment allocation.
-   Outstanding balances.
-   Refunds and credit notes where required.
-   Expenses and expense categories.
-   Recurring billing.
-   Invoice PDF.
-   Payment reminders.
-   Finance reports.

Do not present the application as a substitute for professional
tax/accounting advice. Keep tax rules configurable and obtain
jurisdiction-specific review before production use.

## 4.14 Client portal

-   Secure client login.
-   Client dashboard.
-   Shared projects and milestones.
-   Tasks/deliverables explicitly shared with client.
-   Approval and revision actions.
-   Invoices and payment status.
-   Shared documents.
-   Support tickets.
-   Announcements.
-   Strict client-level access boundaries.

## 4.15 Support tickets

-   Ticket creation.
-   Priority and status.
-   Assigned staff.
-   Client/staff messages.
-   Attachments.
-   Internal notes not visible to clients.
-   SLA fields and reports where needed.

## 4.16 Notifications and activity

-   In-app notifications.
-   Unread count.
-   Mark read / mark all read.
-   Notification preferences.
-   Email notifications.
-   Optional browser/mobile Web Push.
-   Optional official WhatsApp Business notifications.
-   Activity timeline.
-   Audit logs for sensitive actions.

## 4.17 Reports and analytics

-   Lead source performance.
-   Lead conversion.
-   Sales pipeline.
-   Deal win/loss.
-   Revenue and outstanding invoices.
-   Project status and delivery.
-   Task completion and overdue work.
-   Team workload.
-   Client performance reports.
-   Date filters and export permissions.

------------------------------------------------------------------------

# PART 5 --- AUTOMATION ENGINE

## 5.1 Purpose

Automation should reduce repetitive agency work without making the
product difficult to use.

Common use cases: - Automatically assign new leads. - Notify owner when
a new lead arrives. - Remind sales staff about follow-ups. - Follow up
on proposals. - Create project and tasks after a deal is won. - Remind
clients about approvals. - Remind finance staff/clients about
invoices. - Notify owner about payments. - Remind about retainer
renewals. - Send scheduled weekly/monthly reports.

## 5.2 Recommended architecture

Use: - Django service layer for business operations. - Domain events for
meaningful business changes. - Transactional Outbox pattern for reliable
event publishing. - Celery workers for background execution. - Redis as
Celery broker/cache where appropriate. - Celery Beat for scheduled
jobs. - PostgreSQL for automation rules, execution records and durable
state. - Notification providers for in-app, email, Web Push and
WhatsApp.

Do not put complex business logic inside Django signals. Use explicit
service functions such as `create_lead()`, `mark_deal_won()` and
`record_payment()` that validate permissions, write records and emit
domain events transactionally.

## 5.3 Event flow

1.  A user or integration creates a lead through a Django service.
2.  The service saves the lead and an outbox event in the same database
    transaction.
3.  An outbox dispatcher publishes the event to background processing.
4.  The automation engine finds enabled rules for that agency and
    trigger.
5.  It evaluates conditions.
6.  It executes actions.
7.  It records each execution and action result.
8.  Failed transient actions may retry safely.
9.  The UI displays success/failure history.

A notification failure must not delete or roll back a valid lead.
Critical notifications should be retried and failures visible.

## 5.4 Trigger types

-   lead.created
-   lead.assigned
-   lead.status_changed
-   followup.due
-   deal.won
-   deal.lost
-   proposal.sent
-   proposal.accepted
-   proposal.expiring
-   client.created
-   contract.renewal_due
-   project.created
-   project.status_changed
-   task.created
-   task.due
-   task.overdue
-   approval.pending
-   approval.completed
-   revision.requested
-   invoice.created
-   invoice.due
-   invoice.overdue
-   payment.received
-   expense.created
-   scheduled.daily
-   scheduled.weekly
-   scheduled.monthly

## 5.5 Conditions

Examples: - Lead source equals Instagram. - Lead status equals New. -
Lead budget is greater than a configured amount. - Assigned employee
equals a selected team member. - Invoice balance is greater than zero. -
Invoice due date is within a time window. - Project status equals In
Progress. - Task priority equals High. - Client service matches a
selected service. - Contract renewal date is approaching. - Current time
is within agency business hours.

Build a safe, allowlisted condition system. Never execute arbitrary
Python or user-supplied code.

## 5.6 Actions

-   Create in-app notification.
-   Send email.
-   Send approved WhatsApp Business message.
-   Assign/reassign lead.
-   Create follow-up.
-   Create task.
-   Create project from approved template.
-   Update status through validated domain services.
-   Notify manager/owner.
-   Send client reminder.
-   Generate and send scheduled report.
-   Add activity note.
-   Call allowlisted, signed webhook endpoint.

External messaging must respect consent, opt-out preferences, provider
rules and applicable law. Do not send unsolicited marketing messages.
Use approved WhatsApp templates where required.

## 5.7 Automation builder UX

Use a simple visual sequence:

**WHEN → IF → THEN**

-   WHEN: choose trigger.
-   IF: add optional conditions.
-   THEN: add one or more actions.
-   Test: run against safe sample data or dry-run.
-   Activate: enable the rule.

Provide a simple form-based setup for beginners and a visual builder for
advanced users. Explain each trigger/action in plain language.

## 5.8 Automation management screens

-   All automations.
-   Active automations.
-   Paused automations.
-   Templates.
-   Builder.
-   Test results.
-   Execution history.
-   Failed actions.
-   Retry controls.
-   Pause all agency automations.
-   Per-rule enable/disable.
-   Owner/manager permission controls.

## 5.9 Prebuilt automation templates

1.  New lead acknowledgement.
2.  Assign new lead.
3.  Lead follow-up reminder.
4.  Stale lead alert.
5.  Proposal follow-up.
6.  Deal won onboarding.
7.  New project checklist.
8.  Task due reminder.
9.  Overdue task escalation.
10. Client approval reminder.
11. Invoice due reminder.
12. Overdue invoice escalation.
13. Payment received notification.
14. Retainer renewal alert.
15. Weekly agency summary.
16. Monthly client report.

## 5.10 Reliability and safety

-   Tenant ID must be validated at every stage.
-   Idempotency keys prevent duplicate actions.
-   Retry transient failures with backoff.
-   Do not retry permanent failures indefinitely.
-   Record execution and action logs.
-   Provide failure reason and timestamps.
-   Apply provider rate limits.
-   Respect agency timezone and quiet hours.
-   Allow users to pause a rule.
-   Keep audit history of rule edits and activation.
-   Never let a rule execute against another agency's data.

------------------------------------------------------------------------

# PART 6 --- NEW LEAD ALERT SYSTEM

## 6.1 How the owner learns about a new lead

When a new lead is successfully created, the CRM should create an in-app
notification for authorized recipients.

Example:

**New Lead Received!**\
Rahul Sharma submitted an inquiry.\
Source: Instagram\
Status: New\
Action: View Lead

## 6.2 Notification channels

### A. In-app notification --- required first

-   Bell icon in top header.
-   Unread badge.
-   Dropdown with latest notifications.
-   Full notification history page.
-   Clicking notification opens the relevant lead.
-   Mark read and mark all read.

### B. Real-time dashboard alert

Use Django Channels/WebSockets to update an authenticated user's
notification UI without refreshing the page. If a WebSocket is
disconnected, the client should fetch unread notifications on reconnect.

### C. Browser/mobile Web Push

Use Web Push API, service worker and a push provider/library. Ask for
browser permission only after explaining the benefit and preferably
after a user action. Support depends on browser, device and installation
context. Do not promise delivery when the browser/device/provider cannot
support it.

### D. Email

Use a transactional email provider or configured SMTP. Send only to the
user's verified/configured email and respect preferences.

### E. WhatsApp

Use the official WhatsApp Business Platform or an approved provider.
Store consent and provider message IDs. Respect template and messaging
rules.

## 6.3 Notification preferences

Each user can configure: - New lead alerts on/off. - In-app alerts
on/off where appropriate. - Email alerts on/off. - Browser push
on/off. - WhatsApp alerts on/off. - Quiet hours. - Which event types
they want. - Whether they receive alerts for all agency leads or only
assigned/authorized leads.

Agency owners can configure default policies, but user-level preferences
and mandatory operational alerts must be handled consistently.

## 6.4 Recipient rules

Possible recipients: - Agency Owner. - Agency Admin. - Assigned Sales
Executive. - Selected Manager.

Do not automatically expose every lead to every employee. Apply role
permissions and lead visibility rules.

------------------------------------------------------------------------

# PART 7 --- DATABASE ARCHITECTURE

The following is a logical model inventory. Refine relationships and
fields during implementation. Avoid creating every model before the core
workflows are understood.

## 7.1 Accounts and SaaS

-   User
-   Agency
-   Membership
-   Role
-   Permission
-   Invitation
-   Plan
-   Subscription
-   SubscriptionEvent
-   UsageCounter

## 7.2 CRM and sales

-   Lead
-   LeadSource
-   LeadActivity
-   FollowUp
-   Contact
-   Client
-   ClientContact
-   SalesPipeline
-   PipelineStage
-   Deal
-   DealActivity
-   Proposal
-   ProposalVersion
-   ProposalItem
-   ProposalAcceptance
-   Quotation
-   Contract
-   ContractService
-   ContractRenewal

## 7.3 Services and delivery

-   ServiceCategory
-   Service
-   Package
-   PackageItem
-   Project
-   ProjectService
-   ProjectTemplate
-   TemplateTask
-   Milestone
-   Task
-   TaskChecklistItem
-   TaskComment
-   TaskDependency
-   TimeEntry
-   Timesheet
-   Deliverable
-   DeliverableVersion
-   Approval
-   ApprovalComment
-   RevisionRequest
-   ProjectFile

## 7.4 Team

-   Department
-   EmployeeProfile
-   Attendance
-   LeaveRequest
-   HolidayCalendar
-   WorkSchedule

## 7.5 Finance

-   Invoice
-   InvoiceItem
-   Payment
-   PaymentAllocation
-   Refund
-   ExpenseCategory
-   Expense
-   TaxRate
-   RecurringBilling
-   CreditNote

## 7.6 Client portal and support

-   ClientPortalMembership
-   SharedDocument
-   SupportTicket
-   TicketMessage
-   TicketAttachment
-   ClientAnnouncement

## 7.7 Platform, notifications and automation

-   Notification
-   NotificationPreference
-   NotificationLog
-   ActivityLog
-   AuditLog
-   Document
-   Integration
-   WebhookEndpoint
-   WebhookDelivery
-   AutomationRule
-   AutomationAction
-   AutomationExecution
-   AutomationActionLog
-   DomainEvent / OutboxEvent
-   ScheduledOccurrence
-   WebPushSubscription

## 7.8 Model standards

-   Use UUIDs where public identifiers and security benefit from them.
-   Add created_at and updated_at.
-   Track created_by/updated_by where meaningful.
-   Add agency foreign key to tenant-owned records.
-   Use database constraints for important invariants.
-   Add indexes for common tenant-scoped filters and searches.
-   Define deliberate on_delete behavior.
-   Use DecimalField for money, never float.
-   Store currency code with financial records.
-   Store timestamps in UTC and render in agency/user timezone.
-   Do not trust tenant IDs supplied by the browser without membership
    validation.

------------------------------------------------------------------------

# PART 8 --- DJANGO PROJECT STRUCTURE

Use a modular monolith with apps such as:

``` text
agencyflow/
    manage.py
    config/
        settings/
        urls.py
        asgi.py
        wsgi.py
        celery.py
    apps/
        accounts/
        agencies/
        subscriptions/
        dashboard/
        crm/
        services/
        sales/
        projects/
        tasks/
        approvals/
        team/
        finance/
        client_portal/
        documents/
        support/
        notifications/
        integrations/
        automation/
        reports/
    templates/
        base/
        components/
        dashboard/
        crm/
        projects/
        automation/
    static/
        css/
        js/
        images/
    tests/
    requirements/
    Dockerfile
    docker-compose.yml
    .env.example
    BUILD_STATUS.md
```

The exact structure may be adjusted after inspecting an existing
repository. Avoid unnecessary apps or circular imports.

------------------------------------------------------------------------

# PART 9 --- TECHNOLOGY STACK

## 9.1 Backend

-   Python: supported stable release.
-   Django: supported stable/LTS release compatible with dependencies.
-   Django REST Framework: versioned API.
-   PostgreSQL: production relational database.
-   Redis: Celery broker/cache as appropriate.
-   Celery: background tasks.
-   Celery Beat: scheduled tasks.
-   Django Channels: WebSockets/realtime updates.
-   ASGI server for production.

## 9.2 Frontend

Recommended initial approach: - Django Templates. - Tailwind CSS. - HTMX
for partial page updates. - Vanilla JavaScript for focused
interactions. - Chart.js for charts. - Lucide icons.

Do not introduce React by default. Consider React only if a genuinely
complex client-side interaction justifies the additional architecture.

## 9.3 Storage and documents

-   Private S3-compatible object storage for production files.
-   Local private storage for development.
-   Signed/authorized downloads.
-   PDF generation library for invoices, proposals and reports.
-   File type/size validation and malware scanning strategy for
    production.

## 9.4 Quality and deployment

-   pytest and Django test utilities.
-   Docker and Docker Compose for reproducible development.
-   Nginx/reverse proxy and HTTPS in production.
-   Separate web, Celery worker and Celery Beat processes.
-   Error monitoring and structured logs.
-   Automated database backups.
-   CI checks for formatting, linting and tests.

Use compatible, pinned dependency versions and document upgrade policy.

------------------------------------------------------------------------

# PART 10 --- API DESIGN

Use `/api/v1/` for versioned APIs.

Example endpoint groups:

-   `/api/v1/auth/`
-   `/api/v1/agencies/`
-   `/api/v1/leads/`
-   `/api/v1/clients/`
-   `/api/v1/deals/`
-   `/api/v1/projects/`
-   `/api/v1/tasks/`
-   `/api/v1/invoices/`
-   `/api/v1/notifications/`
-   `/api/v1/automations/`
-   `/api/v1/reports/`

API requirements: - Authentication and authorization. - Tenant
scoping. - Pagination. - Filtering and search. - Validation errors in
consistent format. - Idempotency for sensitive create/payment/webhook
operations. - Rate limiting. - OpenAPI schema. - Never trust
client-supplied agency ownership.

------------------------------------------------------------------------

# PART 11 --- PREMIUM MINIMAL UI/UX DESIGN SYSTEM

## 11.1 Final design decisions

-   Visual style: Premium Minimal.
-   Navigation: Left sidebar.
-   Dashboard: Balanced.
-   Theme: Light.
-   Responsive: Desktop, tablet and mobile browser.
-   Primary objective: A non-technical agency owner should understand
    the product with minimal training.

## 11.2 Design principles

1.  Every screen should be clean and uncluttered.
2.  Each page should have one obvious primary action.
3.  Show essential information first; hide advanced settings until
    needed.
4.  Minimize clicks and repetitive data entry.
5.  Use consistent components across modules.
6.  Give clear feedback after every important action.
7.  Provide loading, empty, error, success and permission-denied states.
8.  Use realistic backend data, not production mock data.
9.  Respect accessibility and keyboard navigation.
10. Avoid excessive gradients, animations, shadows and decorative
    elements.

## 11.3 Design tokens

Colors: - Primary: `#2563EB` - Primary hover: `#1D4ED8` - Background:
`#F8FAFC` - Surface: `#FFFFFF` - Main text: `#0F172A` - Secondary text:
`#64748B` - Border: `#E2E8F0` - Success: `#16A34A` - Warning:
`#D97706` - Danger: `#DC2626` - Info: `#0284C7`

Typography: - Font: Inter. - Page heading: 24--28px. - Section heading:
18--20px. - Body: 14--16px. - Supporting text: 12--13px.

Spacing and components: - 4px spacing scale. - Main content padding:
24px desktop, 16px tablet, 12--16px mobile. - Card radius: 12px. - Modal
radius: 16px. - Input height: about 42px. - Default button height: about
40px. - Use Lucide icons consistently. - Status badges use subtle
backgrounds.

## 11.4 Application shell

Create: - Collapsible left sidebar. - Top header. - Agency/workspace
switcher. - Global search. - Notification bell with unread count. - User
profile menu. - Quick Add action. - Breadcrumbs on deeper pages. - Main
content area.

Sidebar: - Dashboard - Leads - Clients - Sales - Services - Projects -
Tasks - Approvals - Team - Finance - Client Portal - Automations -
Reports - Settings

Use role-based navigation and hide unauthorized modules/actions.

## 11.5 Dashboard design

Include: - Welcome message and agency name. - Date range filter. -
Global search and Quick Add. - KPI cards: Total Leads, New Leads, Active
Clients, Active Projects, Pending Tasks, Revenue/Payments. - Lead
conversion chart. - Revenue chart. - Project status chart. - Recent
activity. - Today's priorities. - Pending approvals. - Upcoming
follow-ups. - Overdue invoices.

Owners/managers see agency-level metrics as permitted. Employees see
their assigned work.

## 11.6 Leads screen

Build: - Leads list. - Search and filters. - Add Lead button. - Lead
detail page. - Activity timeline. - Follow-up scheduling. -
Assignment. - Status updates. - Notes and attachments. - Conversion to
client/deal.

Columns: - Lead name - Contact details - Source - Interested service -
Assigned employee - Status - Next follow-up - Created date - Actions

The Add Lead form should prioritize name, phone and source. Make
secondary fields optional/expandable. Support duplicate detection and
clear validation.

## 11.7 Clients and sales screens

Clients: - Client list. - Client profile. - Contacts. - Service
history. - Projects. - Invoices. - Activity timeline.

Sales: - Deals pipeline with Kanban and list views. - Deal details. -
Proposals. - Quotations. - Contracts. - Deal value and expected closing
date.

## 11.8 Projects screen

Project cards/list should show: - Project name. - Client. - Project
manager. - Start and due date. - Completion percentage. - Status.

Project detail tabs: - Overview - Tasks - Milestones - Files - Team -
Activity - Time Tracking

Support List, Kanban and Calendar views.

## 11.9 Tasks screen

-   My Tasks.
-   All Tasks according to permissions.
-   Kanban, List and Calendar.
-   Priority, due date, assignee and status.
-   Checklists and comments.
-   Attachments and dependencies.
-   Clear overdue state.

## 11.10 Automation Center screen

-   Automation overview.
-   Templates.
-   Visual builder.
-   Trigger selector.
-   Condition builder.
-   Action builder.
-   Test mode.
-   Enable/pause controls.
-   Execution history.
-   Failed execution logs and safe retry.

Builder should show: `WHEN (Trigger) → IF (Conditions) → THEN (Actions)`

Make advanced configuration optional. Explain each trigger and action in
plain language.

## 11.11 Finance screen

-   Finance overview.
-   Invoices.
-   Invoice details.
-   Payments.
-   Expenses.
-   Recurring billing.
-   Tax summaries.
-   Outstanding payment overview.

Show the agency-configured currency.

## 11.12 Notification Center

-   Notification bell.
-   Unread count.
-   Dropdown.
-   Full notification history.
-   Mark as read.
-   Mark all as read.
-   Notification preferences.

Support in-app first, then browser/mobile Web Push, email and official
WhatsApp Business integration.

## 11.13 Mobile layout

-   Sidebar becomes a mobile drawer.
-   Bottom navigation: Home, Leads, Projects, Tasks, More.
-   Floating Quick Add button.
-   Cards instead of wide tables.
-   Filters in drawers/bottom sheets.
-   Full-width forms.
-   Responsive charts.
-   Comfortable touch targets.
-   Push notifications where supported and permissioned.
-   Avoid horizontal scrolling except where necessary.

## 11.14 UX details

-   Skeleton loaders.
-   Useful empty states with next action.
-   Confirm destructive actions.
-   Undo where practical.
-   Preserve form values after validation errors.
-   Toast feedback.
-   Searchable dropdowns.
-   Pagination or controlled infinite loading.
-   Tooltips for unclear icons.
-   Sensible defaults.
-   Remember useful filters where appropriate.
-   Never show fake success for an action that failed.

------------------------------------------------------------------------

# PART 12 --- SECURITY, PRIVACY AND COMPLIANCE

-   Tenant isolation on every request and background task.
-   Server-side permissions.
-   CSRF protection.
-   XSS-safe template rendering.
-   Secure password handling.
-   Secure cookies and HTTPS.
-   Environment-based secrets.
-   Rate limiting.
-   Audit logs for sensitive actions.
-   Private file storage and authorized downloads.
-   Webhook signature verification.
-   Safe outbound webhook allowlists.
-   Idempotent payment and webhook processing.
-   Backup and restore procedures.
-   Data export and deletion workflows.
-   Consent and opt-out for messaging.
-   Privacy policy and terms review before launch.
-   India-specific privacy, tax and messaging compliance review by
    qualified professionals.

Do not log passwords, tokens, full payment credentials or unnecessary
personal data.

------------------------------------------------------------------------

# PART 13 --- TESTING STRATEGY

## 13.1 Core tests

-   Authentication and membership.
-   Tenant isolation.
-   Role permissions.
-   Lead CRUD and duplicate detection.
-   Lead-to-client conversion.
-   Deal won workflow.
-   Project/task creation.
-   Invoice and partial payment calculations.
-   Notification creation and read status.
-   Automation trigger/condition/action.
-   Idempotency and retry.
-   Webhook validation.
-   Client portal access.
-   File authorization.
-   API permissions.

## 13.2 Tenant isolation test

Create at least two agencies: - MK Publicity Demo. - Sample Creative
Studio.

Create separate users and data. Prove that a user in one agency cannot
read, edit, export or receive notifications for the other agency's
records.

## 13.3 UI tests

-   Desktop and mobile responsive checks.
-   Navigation and form validation.
-   Empty/loading/error/success states.
-   Keyboard accessibility.
-   Role-based navigation.
-   Notification interaction.

------------------------------------------------------------------------

# PART 14 --- DEMO DATA

Seed realistic fictional data for: - MK Publicity Demo. - Sample
Creative Studio.

Use fake names, emails and phone numbers. Do not use real client
personal information.

Seed: - Leads from different sources. - Clients. - Services and
packages. - Sales pipeline stages. - Deals and proposals. - Projects and
tasks. - Invoices and payments. - Automation templates. - Notifications.

------------------------------------------------------------------------

# PART 15 --- DEPLOYMENT AND OPERATIONS

Development: - Local environment. - `.env` configuration. -
PostgreSQL. - Redis. - Django web process. - Celery worker. - Celery
Beat.

Production: - Dockerized services. - Managed PostgreSQL where
practical. - Redis service. - ASGI-capable server. - Nginx/reverse
proxy. - HTTPS. - Private object storage. - Scheduled backups. - Error
monitoring. - Structured logs. - Separate worker and scheduler
processes. - Staging environment before production.

Never use Django's development server as the production server.

------------------------------------------------------------------------

# PART 16 --- IMPLEMENTATION MILESTONES

## Milestone 0: Repository inspection

-   Inspect existing files and environment.
-   Document current state.
-   Create BUILD_STATUS.md.
-   Confirm dependency and migration state.

## Milestone 1: Foundation

-   Project configuration.
-   Custom user model.
-   Agency and membership.
-   Tenant middleware/context strategy.
-   PostgreSQL configuration.
-   Base tests.

## Milestone 2: UI foundation

-   Tailwind setup.
-   Design tokens.
-   Base layout.
-   Sidebar/header.
-   Responsive shell.
-   Reusable buttons, forms, cards, tables and badges.

## Milestone 3: CRM and sales

-   Leads.
-   Contacts and clients.
-   Pipelines and deals.
-   Proposals and contracts.
-   Search and filters.

## Milestone 4: Service delivery

-   Projects.
-   Tasks.
-   Milestones.
-   Deliverables.
-   Approvals and revisions.

## Milestone 5: Finance

-   Invoices.
-   Invoice items.
-   Payments and allocations.
-   Expenses.
-   Financial summaries.

## Milestone 6: Client portal

-   Client authentication/membership.
-   Shared project information.
-   Approvals.
-   Invoices.
-   Support tickets.

## Milestone 7: Notifications and automation

-   Notification center.
-   Domain events and outbox.
-   Celery and Redis.
-   Automation rules and actions.
-   Visual builder.
-   Execution history and retry.
-   In-app real-time alerts.
-   Email integration.
-   Optional Web Push and WhatsApp integration.

## Milestone 8: SaaS subscriptions

-   Plans.
-   Subscriptions.
-   Usage limits.
-   Billing integration.
-   Platform administration.

## Milestone 9: Integrations and analytics

-   Calendar integration.
-   Storage integration.
-   Payment provider integration.
-   Advertising/analytics integrations where authorized.
-   Reports and exports.

## Milestone 10: Hardening and launch

-   Security review.
-   Tenant isolation tests.
-   Performance checks.
-   Backup/restore test.
-   Responsive QA.
-   Deployment documentation.
-   Production checklist.

------------------------------------------------------------------------

# PART 17 --- RELEASE ACCEPTANCE CRITERIA

The product is not complete merely because pages render.

A release candidate must demonstrate:

1.  A user can sign up, create an agency and invite team members.
2.  Tenant data is isolated and tested.
3.  A lead can be captured, assigned and followed up.
4.  A deal can be converted into a client/project.
5.  Tasks can be assigned and tracked.
6.  Clients can review shared deliverables and respond.
7.  Invoices and partial payments are recorded correctly.
8.  Owner receives a new-lead in-app alert.
9.  Automation rules can be created, tested, activated and paused.
10. Automation executions are logged and failures are visible.
11. Duplicate background actions are prevented.
12. The application works on desktop and mobile browsers.
13. Role permissions are enforced on the server.
14. Critical workflows have automated tests.
15. Setup, backup and deployment instructions are documented.

------------------------------------------------------------------------

# PART 18 --- FINAL PRODUCT DECISIONS

Use these as the initial defaults:

-   Product name: AgencyFlow CRM.
-   Initial pilot: MK Publicity.
-   Product audience: service agencies.
-   Architecture: Django modular monolith.
-   Database: PostgreSQL.
-   Background jobs: Celery + Redis.
-   Scheduled jobs: Celery Beat.
-   Real-time alerts: Django Channels/WebSockets.
-   Frontend: Django Templates + Tailwind CSS + HTMX + JavaScript.
-   Charts: Chart.js.
-   UI: Premium Minimal, light theme.
-   Navigation: left sidebar.
-   Dashboard: balanced.
-   Initial currency/timezone: INR / Asia-Kolkata for demo agency.
-   Multi-tenant SaaS: required from the start.
-   Initial delivery: responsive web app, API-ready for future native
    apps.

## How to begin

Start by inspecting the repository. Do not assume it is empty. Report: -
Existing framework and version. - Current directory structure. -
Existing models and migrations. - Existing templates and static files. -
Installed dependencies. - Missing configuration. - Risks or conflicts
with this specification.

Then implement Milestone 0 and Milestone 1. Update `BUILD_STATUS.md`
after each meaningful step. Continue milestone by milestone, with tests
and working code.
