import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { BriefcaseBusiness, ChartNoAxesCombined, ClipboardList, LayoutDashboard, LogOut, Mail, PackageCheck, Plug, ReceiptText, Target, Workflow } from "lucide-react";
import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";

import { ApiError, read, selectWorkspace, signOut, type Overview, type Session, type Workspace } from "./api";
import { AutomationCenter } from "./automation";
import { CustomerLedger } from "./ledger";
import { BusinessProfile } from "./profile";
import { Search } from "./search";
import { Integrations } from "./integrations";
import { Reports } from "./reports";
import { Inbox } from "./inbox";
import { Costing, Procurement } from "./operations";
import { Campaigns } from "./campaigns";
import { ClientPortal } from "./portal";
import { BusinessJourney, MyTasks } from "./journey";
import { Button } from "./components/ui/button";
import "./style.css";

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

function Notice({ title, detail, retry }: { title: string; detail?: string; retry?: () => void }) {
  return (
    <div className="panel" role="status">
      <h2 className="text-lg font-semibold">{title}</h2>
      {detail && <p className="mt-1 text-slate-600">{detail}</p>}
      {retry && <Button className="mt-4" onClick={retry}>Try again</Button>}
    </div>
  );
}

function Dashboard({ workspace }: { workspace: Workspace }) {
  const overview = useQuery({
    queryKey: ["agencyflow", workspace.id, "overview"],
    queryFn: ({ signal }) => read<Overview>(`/workspaces/${workspace.id}/overview`, signal),
  });
  const metrics = overview.data?.lead_metrics;
  return (
    <>
      <header className="mb-6">
        <h1 className="text-3xl font-semibold tracking-tight">Workspace overview</h1>
        <p className="mt-1 text-slate-600">{workspace.name}</p>
      </header>
      {overview.isPending && <Notice title="Loading overview…" />}
      {overview.isError && <Notice title="Overview unavailable" retry={() => void overview.refetch()} />}
      {overview.isSuccess && (metrics ? (
        <section className="grid gap-4 sm:grid-cols-3" aria-label="Lead activity">
          {[
            ["Total leads", metrics.total],
            ["New leads", metrics.new],
            ["Follow-ups due", metrics.due],
          ].map(([label, value]) => (
            <article className="panel" key={label}>
              <h2 className="font-medium text-slate-600">{label}</h2>
              <p className="mt-3 text-3xl font-semibold tabular-nums">{value}</p>
            </article>
          ))}
        </section>
      ) : <Notice title="No overview metrics available" detail="Metrics depend on your workspace access." />)}
    </>
  );
}

function App() {
  const cache = useQueryClient();
  const [section, setSection] = useState<"overview" | "automation" | "journey" | "tasks" | "campaigns" | "procurement" | "costing" | "inbox" | "reports" | "integrations" | "ledger" | "profile">("overview");
  const [target, setTarget] = useState("");
  const [quick, setQuick] = useState(0);
  const [selected, setSelected] = useState<string>();
  const [logoutError, setLogoutError] = useState(false);
  const session = useQuery({
    queryKey: ["agencyflow", "session"],
    queryFn: ({ signal }) => read<Session>("/session", signal),
  });
  const workspace = selectWorkspace(session.data?.workspaces ?? [], selected);
  const canReport = workspace?.views_reports && workspace.modules.includes("crm");
  const canIntegrate = workspace?.manages_integrations && workspace.modules.includes("crm");
  const canInbox = workspace?.views_inbox && workspace.modules.includes("inbox");
  const canProcure = workspace?.manages_procurement && workspace.modules.includes("procurement");
  const canLedger = workspace?.manages_ledger && workspace.modules.includes("finance");
  const canCost = workspace?.manages_costing && workspace.modules.includes("costing");
  const canManageCampaigns = workspace?.manages_campaigns && workspace.modules.includes("campaigns");
  const canUseTasks = workspace?.role !== "client" && workspace?.modules.includes("delivery");
  const canUseJourney = workspace?.manages_journey && workspace.modules.includes("crm");
  const canAutomate = workspace?.manages_automation && workspace.modules.includes("automation");

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[240px_1fr]">
      <a href="#overview" className="sr-only focus:not-sr-only focus:absolute focus:z-30 focus:bg-white focus:p-3">Skip to content</a>
      <aside className="border-b border-slate-200 bg-white p-4 lg:border-r lg:border-b-0 lg:p-6">
        <div className="flex items-center gap-3 text-lg font-semibold">
          <span className="grid size-9 place-items-center rounded-lg bg-blue-600 text-white" aria-hidden="true">A</span>
          AgencyFlow
        </div>
        {workspace && (
          <>
            <label className="mt-5 block text-sm font-medium" htmlFor="workspace">Workspace</label>
            <select id="workspace" className="control mt-1 w-full" value={workspace.id} onChange={(event) => {
              cache.removeQueries({ queryKey: ["agencyflow", workspace.id] });
              setSelected(event.target.value);
              setSection("overview");
              setTarget("");
              setQuick(0);
            }}>
              {session.data?.workspaces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
            {workspace.role !== "client" && <nav className="mt-5 grid grid-cols-2 gap-x-3 gap-y-4 lg:grid-cols-1" aria-label="Workspace navigation">
              {[
                {label: "Workspace", items: [
                  {id: "overview", title: "Overview", visible: true, icon: LayoutDashboard},
                  {id: "tasks", title: "My tasks", visible: canUseTasks, icon: ClipboardList},
                  {id: "reports", title: "Owner dashboard", visible: canReport, icon: ChartNoAxesCombined},
                ]},
                {label: "Agency operations", items: [
                  {id: "journey", title: "Deals and delivery", visible: canUseJourney, icon: BriefcaseBusiness},
                  {id: "campaigns", title: "Campaigns and content", visible: canManageCampaigns, icon: Target},
                  {id: "inbox", title: "Inbox", visible: canInbox, icon: Mail},
                ]},
                {label: "Finance", items: [
                  {id: "procurement", title: "Vendors and procurement", visible: canProcure, icon: PackageCheck},
                  {id: "ledger", title: "Customer ledger", visible: canLedger, icon: ReceiptText},
                  {id: "costing", title: "Project profitability", visible: canCost, icon: ChartNoAxesCombined},
                ]},
                {label: "Workspace tools", items: [
                  {id: "integrations", title: "Integration Center", visible: canIntegrate, icon: Plug},
                  {id: "automation", title: "Automation Center", visible: canAutomate, icon: Workflow},
                ]},
              ].map((group) => group.items.some((item) => item.visible) && <section className="min-w-0" key={group.label}>
                <h2 className="mb-1 px-2 text-xs font-semibold uppercase tracking-wide text-slate-500">{group.label}</h2>
                {group.items.filter((item) => item.visible).map(({id, title, icon: Icon}) => <button type="button" key={id}
                  aria-current={section === id ? "page" : undefined}
                  onClick={() => {setTarget(""); setQuick(0); setSection(id as typeof section);}}
                  className={`flex min-h-10 w-full items-center gap-2 rounded-md px-2 py-2 text-left text-sm font-medium outline-offset-2 ${section === id
                    ? "bg-blue-50 text-blue-800" : "text-slate-700 hover:bg-slate-100"}`}>
                  <Icon aria-hidden="true" className="size-4 shrink-0" /> {title}
                </button>)}
              </section>)}
            </nav>}
          </>
        )}
      </aside>
      <main id="overview" tabIndex={-1} className="mx-auto w-full min-w-0 max-w-7xl p-4 sm:p-6 lg:p-8">
        {session.isSuccess && (
          <div className="mb-5 flex flex-wrap items-center justify-end gap-3">
            {workspace && workspace.role !== "client" && <Search key={workspace.id} workspace={workspace}
              open={(next, id, kind) => {setTarget(next === "profile" ? `${kind}/${id}` : id); setQuick(0); setSection(next);}} />}
            {canUseJourney && workspace?.role !== "client" && <Button onClick={() => {setTarget(""); setQuick(quick + 1); setSection("journey");}}>
              Capture inquiry
            </Button>}
            <span className="text-sm capitalize text-slate-600">{workspace?.role}</span>
            <Button onClick={async () => {
              setLogoutError(false);
              try {
                await signOut();
                cache.clear();
                window.location.assign("/login/");
              } catch {
                setLogoutError(true);
              }
            }}><LogOut size={16} aria-hidden="true" /> Sign out</Button>
          </div>
        )}
        {logoutError && <Notice title="Could not sign out" detail="Try signing out again." />}
        {session.isPending && <Notice title="Loading workspace…" />}
        {session.isError && (
          session.error instanceof ApiError && session.error.status === 401
            ? <div className="panel"><h1 className="mb-4 text-xl font-semibold">Sign in to your workspace</h1><Button asChild variant="primary"><a href="/login/">Sign in</a></Button></div>
            : <Notice title="Workspace unavailable" retry={() => void session.refetch()} />
        )}
        {session.isSuccess && (workspace ? (workspace.role === "client"
          ? <ClientPortal key={workspace.id} workspace={workspace} />
          : section === "profile"
          ? <BusinessProfile workspace={workspace} target={target}
              openProfile={(kind, id) => setTarget(`${kind}/${id}`)}
              openWorkflow={(next, id) => {setTarget(id); setQuick(0); setSection(next);}} />
          : section === "automation" && canAutomate
          ? <AutomationCenter key={workspace.id} workspace={workspace} />
          : section === "journey" && canUseJourney
            ? <BusinessJourney key={`${workspace.id}:${target}:${quick}`} workspace={workspace} initial={target} quick={quick > 0} />
            : section === "reports" && canReport
              ? <Reports workspace={workspace} navigate={(target) => setSection(target)}
                destinations={[
                  ...(canUseJourney ? ["journey" as const] : []),
                  ...(canManageCampaigns ? ["campaigns" as const] : []),
                  ...(canCost ? ["costing" as const] : []),
                  ...(canAutomate ? ["automation" as const] : []),
                ]} />
              : section === "ledger" && canLedger
              ? <CustomerLedger key={workspace.id} workspace={workspace} />
              : section === "integrations" && canIntegrate
              ? <Integrations key={workspace.id} workspace={workspace} />
              : section === "inbox" && canInbox
              ? <Inbox key={`${workspace.id}:${target}`} workspace={workspace} initial={target} />
              : section === "procurement" && canProcure
              ? <Procurement key={`${workspace.id}:${target}`} workspace={workspace} initial={target} />
              : section === "costing" && canCost
              ? <Costing key={workspace.id} workspace={workspace} />
              : section === "campaigns" && canManageCampaigns
              ? <Campaigns key={`${workspace.id}:${target}`} workspace={workspace} initial={target} />
              : section === "tasks" && canUseTasks
              ? <MyTasks key={workspace.id} workspace={workspace} />
              : workspace.role === "team" && canUseTasks
                ? <MyTasks key={workspace.id} workspace={workspace} />
                : <Dashboard key={workspace.id} workspace={workspace} />)
          : <Notice title="Workspace invitation needed" detail="Open the invitation from your workspace administrator." />)}
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode><QueryClientProvider client={queryClient}><App /></QueryClientProvider></StrictMode>,
);
