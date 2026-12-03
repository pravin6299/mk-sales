# AgencyFlow UI and UX guidelines

Product UI uses React, TypeScript, Vite, Tailwind CSS, shadcn/ui, TanStack Query, Lucide and Chart.js. Follow the [API and authorization contract](ARCHITECTURE.md) and [release scope](IMPLEMENTATION_ROADMAP.md).

## Shell and design

Use a premium minimal light theme, Inter and a clear navigation hierarchy. Main text is `#0F172A`, secondary text `#64748B`, background `#F8FAFC`, surface `#FFFFFF`, border `#E2E8F0`, primary `#2563EB` and hover `#1D4ED8`. Semantic accents are success `#16A34A`, warning `#D97706`, danger `#DC2626` and info `#0284C7`. Pair accent colors with readable status text. Use a 4 px scale, 24 px desktop padding, 16 px tablet and 12–16 px mobile. Main heading is 24–28 px, section heading 18–20 px, body 14–16 px and supporting text 12–13 px. Use 12 px cards, 16 px dialogs and at least 44 px touch targets on mobile. Keep forms labeled and navigable by keyboard.

| Group | Destinations |
| --- | --- |
| Home | Overview, My Work, Notifications |
| Growth | Leads, Clients, Pipeline, Proposals, Contracts, Services |
| Delivery | Projects, Tasks, Campaigns, Content Calendar, Creative Assets, Approvals, optional Outdoor |
| Operations | Inbox, Team, Vendors, Purchase Orders |
| Finance | Invoices, Payments, Bills, Expenses, Costing |
| Workspace | Client Portal, Reports, Automations, Settings |
| Platform | Separate operator console for organizations, allocations, invitations, plans, subscriptions, usage, support and health |

Show only entitled and permitted navigation or actions. Each page has a primary action suited to the user and current record. Use a workspace switcher, breadcrumb, global search by authorized record type, keyboard shortcut, bell/count and profile menu. Quick Add displays permitted actions such as lead, task or expense. Carry client/project context into forms. Limit desktop panels to useful summaries. On mobile, collapse the sidebar into a drawer and show Home, Leads, Projects, Tasks and More as permitted. Pin Quick Add without covering content. Convert wide tables to cards, keep important actions visible and place filters in an accessible sheet. Reflow timeline and chart panels at 360 CSS px. Provide a textual alternative for each chart. Support keyboard and screen-reader focus restoration, reduced motion and visible focus at all widths.

## Role dashboards

| Audience | First screen |
| --- | --- |
| Owner/admin | Date range, total/new leads, active clients/projects, pending tasks, approved revenue/collections, overdue balances, conversion/revenue/status trends, activity and escalations. Hide confidential aggregates unless explicitly permitted. |
| Manager | Projects and campaigns at risk, deadlines, pending approvals, review queue and workload across assigned teams. |
| Sales | Assigned leads, overdue follow-ups, pipeline value, actions and recent conversations. |
| Team member | My Tasks, today's priorities, next deadlines, checklists and time entries. |
| Finance | Approvals, unallocated receipts, overdue invoices/bills, exceptions and margin reports. |
| Client | Explicitly shared projects, approvals, documents, balances and tickets. |

## 360-degree pages and main views

Each 360 page has an identity header, status, owner, key dates, primary action and overview. Load summary first and fetch paginated tabs independently. Deep links preserve workspace, record, tab and URL filters. Provide inline actions within authorized sections.

| Record | Header and related sections |
| --- | --- |
| Lead | Name, contact, source, assignment, stage and next follow-up. Timeline, notes, files, inbox, service interest, deals and conversion. Lead form opens with name/contact/source; budget, email, follow-up and assignment are progressive. Lead list shows these fields plus created date and row actions. |
| Client | Company, status, primary contact and owner. Contacts, service history, communications, deals/proposals/contracts, projects/campaigns, assets, shares, approvals, invoices and tickets. |
| Project | Client, owner, priority, dates, status and progress. Tasks, milestones, team, campaign calendar, media/assets, time, costs, approvals and activity. List, Kanban and calendar keep stable filters. |
| Vendor | Name, categories, active status, contact and terms. Rate cards, purchase orders, receipts, bills, payment status, exceptions, files and activity. Restrict financial tabs. |
| Employee | Name, department, role, manager and availability. Owned/assigned work, workload, schedules, time, optional attendance/leave, access and activity. Restrict personal, pay and cost data. |

Sales pipeline supports list and Kanban with keyboard alternatives to dragging. Content calendar supports month/week/list and timezone display. Creative review exposes version, status and comments. Finance highlights posted vs draft, totals and outstanding, and requires an explicit confirmation for posting/reversal. Inbox presents queue list and thread detail with composer, reply destination and a distinct internal-note control. Automation Center begins with template, WHEN/IF/THEN form, dry run, activate/pause and execution history. R3 builder enhances the same model. Notification bell opens a short list with a link to full history and preferences; read actions update counts and route to permitted objects.

## Interaction requirements

Use skeletons for loading, actionable first-use empties, separate no-results states and retry after recoverable errors. Preserve submitted values and associate field errors with inputs. Announce success only after server confirmation. Keep destructive confirmation specific and allow undo for safe reversible edits. Show stale edit conflicts with reload/review. Offer searchable selectors, stable pagination, useful saved filters and status text with color. No production mock data. i18n-ready strings, workspace timezone and currency formatting apply throughout. Release tests cover keyboard, screen readers, zoom/reflow, Chrome, Firefox and Safari plus mobile browser layouts.

## Automation Center and pilot journey

Show Automation Center only when the workspace has the module and the user can manage definitions. Offer a template selector, plain-language WHEN/IF/THEN fields, a delay, safe dry-run result, enable/disable controls and workspace-scoped executions with failure reasons and retry. Hide condition controls for templates without applicable sample fields. Show only existing connections or internal adapters. React Flow and visual branching belong to a later milestone.

The responsive Deals and delivery screen connects inquiry capture, follow-up, quotation versions, conversion, tasks, staff-recorded client approval evidence and the sandbox ledger. A separate My tasks view lets assigned employees complete work within their workspace. Sandbox invoice and payment actions appear only when explicitly enabled and authorized. In the pilot, approval evidence is recorded by agency staff; direct client portal approval remains a separate gated experience.

### Operations screens

Invited clients enter the project portal. Staff publish access from the existing project detail. Campaign calendars, scan status, creative history and measured results appear together. Vendor and employee views show related work. Profitability distinguishes the quote, invoiced revenue and collections. Date-filtered reports label period figures separately from current workload and lifetime project margin. The template automation view opens by default.

### Pilot interface refinement

Use the grouped sidebar, entitlement-based sections and keyboard skip link. Workspace search jumps to scoped project, client, campaign, vendor or conversation records. Capture inquiry opens the existing progressive intake form. Team members start in My Work. Finance has a dedicated ledger separate from sales navigation. Integration statuses label mock transport explicitly. The [pilot walkthrough](docs/PILOT_DEMO.md) links verified screenshots.

### Connected profiles and adjustment actions

Open a profile from workspace search. Focus moves to the record heading. The overview stays visible while related records expand in labeled disclosure sections. Sections show up to 20 records with a continuation indicator, and an available workflow action opens the domain tool. Private file links reuse the protected download endpoint. Refund requests and approvals appear under their original payment. Preserve focus, visible labels and responsive wrapping.

Use the [WCAG 2.2 AA criteria](https://www.w3.org/TR/WCAG22/) for manual sign-off. Automated axe scans complement keyboard, reflow and assistive technology testing. Track the exact screens and states sampled in build status.

### Owner testing updates

Progressive profile sections paginate only when more than 20 records are available. Opening or paging a section preserves the rest of the profile. The client portal places private support requests apart from exact-version creative decisions. Agency replies appear under the original request, with a clear open or resolved state.
