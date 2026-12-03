import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { BriefcaseBusiness, ChartNoAxesCombined, ClipboardList, LayoutDashboard, LogOut, Menu, Users, FileText, NotebookTabs, CircleHelp, ChevronRight, PanelLeftClose, X, Mail, PackageCheck, Plug, ReceiptText, Target, Workflow } from "lucide-react";
import { StrictMode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";

import { ApiError, read, selectWorkspace, signOut, type Overview, type Session, type Workspace } from "./api";
import { AutomationCenter } from "./automation";
import { CustomerLedger } from "./ledger";
import { BusinessProfile } from "./profile";
import { Directory, directories, QuotationRecord, type DirectoryKind } from "./directory";
import { HelpCenter } from "./help";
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

function readRoute() {
  const [section = "overview", ...parts] = window.location.hash.slice(2).split("/");
  return {section: section || "overview", target: parts.join("/")};
}

function App() {
  const cache = useQueryClient();
  const [{section, target}, setRoute] = useState(readRoute);
  const [quick, setQuick] = useState(0);
  const [selected, setSelected] = useState<string | undefined>(() => new URLSearchParams(window.location.search).get("workspace") ?? undefined);
  const [compact, setCompact] = useState(false);
  const [mobileNav, setMobileNav] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  function closeMobileNav() {
    setMobileNav(false);
    menuButton.current?.focus();
  }
  useEffect(() => {
    if (mobileNav) closeButton.current?.focus();
  }, [mobileNav]);
  const [logoutError, setLogoutError] = useState(false);
  useEffect(() => {
    function sync() {
      setRoute(readRoute());
      setSelected(new URLSearchParams(window.location.search).get("workspace") ?? undefined);
      setMobileNav(false);
    }
    window.addEventListener("popstate", sync);
    window.addEventListener("hashchange", sync);
    return () => {window.removeEventListener("popstate", sync); window.removeEventListener("hashchange", sync);};
  }, []);
  function navigate(next: string, id = "", workspaceId = workspace?.id ?? selected, status?: string) {
    const url = new URL(window.location.href);
    if (workspaceId) url.searchParams.set("workspace", workspaceId);
    else url.searchParams.delete("workspace");
    if (status) url.searchParams.set("status", status);
    else url.searchParams.delete("status");
    url.hash = `/${next}${id ? `/${id}` : ""}`;
    if (url.href !== window.location.href) window.history.pushState(null, "", url);
    setRoute({section: next, target: id});
    if (workspaceId !== selected) setSelected(workspaceId);
    setMobileNav(false);
  }
  const session = useQuery({
    queryKey: ["agencyflow", "session"],
    queryFn: ({signal}) => read<Session>("/session", signal),
  });
  const workspace = selected ? session.data?.workspaces.find((item) => item.id === selected) : selectWorkspace(session.data?.workspaces ?? []);
  const client = workspace?.role === "client";
  const has = (module: string) => Boolean(workspace?.modules.includes(module));
  const crm = Boolean(workspace?.manages_journey && has("crm"));
  const delivery = Boolean(crm && has("delivery") && workspace?.manages_delivery);
  const reports = Boolean(workspace?.views_reports && has("crm"));
  const inbox = Boolean(workspace?.views_inbox && has("inbox"));
  const campaigns = Boolean(workspace?.manages_campaigns && has("campaigns"));
  const procurement = Boolean(workspace?.manages_procurement && has("procurement"));
  const ledger = Boolean(workspace?.manages_ledger && has("finance"));
  const costing = Boolean(workspace?.manages_costing && has("costing"));
  const automation = Boolean(workspace?.manages_automation && has("automation"));
  const integrations = Boolean(workspace?.manages_integrations && has("crm"));
  const groups = [
    {label: "Workspace", items: [
      {id: "overview", title: "Dashboard", show: true, icon: LayoutDashboard},
      {id: "tasks", title: "Today’s Work", show: has("delivery"), icon: ClipboardList},
      {id: "inbox", title: "Inbox", show: inbox, icon: Mail},
    ]},
    {label: "Sales & CRM", items: [
      {id: "leads", title: "Leads", show: crm, icon: Users},
      {id: "journey", title: "Sales Pipeline", show: crm, icon: BriefcaseBusiness},
      {id: "quotations", title: "Quotations", show: crm, icon: FileText},
      {id: "clients", title: "Clients", show: delivery, icon: Users},
    ]},
    {label: "Operations", items: [
      {id: "projects", title: "Projects", show: delivery, icon: BriefcaseBusiness},
      {id: "campaigns", title: "Campaigns and content", show: campaigns, icon: Target},
      {id: "creative", title: "Creative & Approvals", show: delivery, icon: FileText},
    ]},
    {label: "Business Management", items: [
      {id: "procurement", title: "Vendors and procurement", show: procurement, icon: PackageCheck},
      {id: "ledger", title: "Customer ledger", show: ledger, icon: ReceiptText},
      {id: "costing", title: "Project profitability", show: costing, icon: ChartNoAxesCombined},
      {id: "team", title: "Team", show: delivery, icon: Users},
      {id: "reports", title: "Reports", show: reports, icon: ChartNoAxesCombined},
    ]},
    {label: "Workspace Tools", items: [
      {id: "automation", title: "Automation Center", show: automation, icon: Workflow},
      {id: "integrations", title: "Integration Center", show: integrations, icon: Plug},
      {id: "help", title: "Help Center", show: true, icon: CircleHelp},
    ]},
  ].map((group) => ({...group, items: group.items.filter((item) => item.show)})).filter((group) => group.items.length);
  const allowed = groups.flatMap((group) => group.items);
  const current = allowed.find((item) => item.id === section);
  const header = section === "profile" ? "Record details" : current?.title ?? "Dashboard";
  const destinations = [
    ...(crm ? ["journey" as const] : []), ...(campaigns ? ["campaigns" as const] : []),
    ...(costing ? ["costing" as const] : []), ...(automation ? ["automation" as const] : []),
    ...(crm ? ["leads" as const] : []), ...(delivery ? ["projects" as const, "creative" as const] : []),
  ];
  function renderWorkspace(workspace: Workspace) {
    if (client) return <ClientPortal key={workspace.id} workspace={workspace} />;
    if (section === "profile") return <BusinessProfile key={`${workspace.id}:${target}`} workspace={workspace} target={target} onArchive={() => navigate("leads")}
      openProfile={(kind, id) => navigate("profile", `${kind}/${id}`)}
      openWorkflow={(next, id) => navigate(next, id)} />;
    if (!current) return <Notice title="Page unavailable" detail="Check your workspace and permissions." />;
    if (section in directories && !target) {
      const kind = section as DirectoryKind;
      return <Directory key={`${workspace.id}:${kind}`} workspace={workspace} kind={kind}
        create={kind === "leads" ? () => {setQuick(quick + 1); navigate("leads", "new");} : kind === "journey" ? () => navigate("journey", "new") : kind === "campaigns" || kind === "procurement" ? () => navigate(kind, "new") : undefined}
        open={(id, recordId) => {
          if (kind === "quotations") {navigate("quotations", recordId); return;}
          const profileKind = {leads: "lead", clients: "client", projects: "project", team: "employee"}[kind as "leads" | "clients" | "projects" | "team"];
          if (profileKind) navigate("profile", `${profileKind}/${id}`);
          else navigate(kind, id);
        }} />;
    }
    if (section === "quotations") return <QuotationRecord workspace={workspace} id={target} openDeal={(id) => navigate("journey", id)} />;
    if (section === "journey" || section === "creative" || section === "leads") {
      return <BusinessJourney key={`${workspace.id}:${section}:${target}:${quick}`} workspace={workspace}
        initial={target.startsWith("new/") || target === "new" ? "" : target} lead={target.startsWith("new/") ? target.slice(4) : undefined} quick={section === "leads"}
        focus={section === "creative" ? "creative" : undefined}
        onDeal={(id) => navigate("journey", id)} onLead={(id) => navigate("profile", `lead/${id}`)} />;
    }
    if (section === "automation") return <AutomationCenter key={workspace.id} workspace={workspace} />;
    if (section === "reports") return <Reports workspace={workspace} navigate={(destination, status) => navigate(destination, "", undefined, status)} destinations={destinations} />;
    if (section === "ledger") return <CustomerLedger key={`${workspace.id}:${target}`} workspace={workspace} initial={target} onNavigate={(id) => navigate("ledger", id)} />;
    if (section === "integrations") return <Integrations key={workspace.id} workspace={workspace} />;
    if (section === "inbox") return <Inbox key={`${workspace.id}:${target}`} workspace={workspace} initial={target} onNavigate={(id) => navigate("inbox", id)} />;
    if (section === "procurement") return <Procurement key={`${workspace.id}:${target}`} workspace={workspace} initial={target === "new" ? "" : target} onNavigate={(id) => navigate("procurement", id)} />;
    if (section === "costing") return <Costing key={`${workspace.id}:${target}`} workspace={workspace} initial={target} onNavigate={(id) => navigate("costing", id)} />;
    if (section === "campaigns") return <Campaigns key={`${workspace.id}:${target}`} workspace={workspace} initial={target === "new" ? "" : target} onNavigate={(id) => navigate("campaigns", id)} />;
    if (section === "tasks") return <MyTasks key={workspace.id} workspace={workspace} />;
    if (section === "help") return <HelpCenter available={allowed} navigate={navigate} />;
    if (workspace.role === "team" && has("delivery") && !procurement) return <MyTasks key={workspace.id} workspace={workspace} />;
    if (workspace.role === "finance" && ledger) return <CustomerLedger key={workspace.id} workspace={workspace} />;
    if (procurement && workspace.role === "team") return <Procurement key={workspace.id} workspace={workspace} />;
    return <div className="space-y-5">
      <GettingStarted workspace={workspace} canSell={crm} navigate={navigate} />
      {reports ? <Reports dashboard workspace={workspace} navigate={(destination, status) => navigate(destination, "", undefined, status)} destinations={destinations}
        openProfile={(kind, id) => navigate("profile", `${kind}/${id}`)} />
        : <Dashboard key={workspace.id} workspace={workspace} />}
    </div>;
  }

  return <div className={`app-shell ${compact ? "app-shell-compact" : ""}`}>
    <a href="#main-content" onClick={(event) => {event.preventDefault(); document.getElementById("main-content")?.focus();}}
      className="sr-only focus:not-sr-only focus:absolute focus:z-40 focus:bg-white focus:p-3">Skip to content</a>
    {workspace && <aside className={`sidebar ${mobileNav ? "sidebar-open" : ""}`} onKeyDown={(event) => {if (event.key === "Escape" && mobileNav) closeMobileNav();}}>
      <div className="brand"><span className="brand-symbol" aria-hidden="true">A</span><span>AgencyFlow</span>
        <button type="button" className="sidebar-toggle" onClick={() => setCompact(!compact)} aria-label={compact ? "Expand sidebar" : "Collapse sidebar"}>
          <PanelLeftClose size={17} aria-hidden="true" /></button>
        <button type="button" className="mobile-sidebar-close" ref={closeButton} aria-label="Close navigation" onClick={closeMobileNav}><X size={20} aria-hidden="true" /></button></div>
      <div className="workspace-picker">
        <label htmlFor="workspace">Workspace</label>
        <select id="workspace" className="control" value={workspace.id} onChange={(event) => {
          cache.removeQueries({queryKey: ["agencyflow", workspace.id]});
          navigate("overview", "", event.target.value);
        }}>{session.data?.workspaces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
      </div>
      {!client && <nav id="workspace-navigation" aria-label="Workspace navigation">
        {groups.map((group) => <details className="nav-group" key={group.label} open>
          <summary>{group.label}</summary>
          {group.items.map(({id, title, icon: Icon}) => <button type="button" key={id} title={title} aria-label={title}
            aria-current={section === id ? "page" : undefined} className="nav-item" onClick={() => navigate(id)}>
            <Icon size={17} aria-hidden="true" /><span>{title}</span></button>)}
        </details>)}
      </nav>}
    </aside>}
    <div className="app-body">
      {session.isSuccess && <header className="topbar">
        {workspace && <Button ref={menuButton} className="mobile-nav-toggle" aria-expanded={mobileNav} aria-controls={client ? undefined : "workspace-navigation"}
          onClick={() => setMobileNav(!mobileNav)}><Menu size={18} aria-hidden="true" /> Menu</Button>}
        {workspace && !client && <Search key={workspace.id} workspace={workspace}
          open={(next, id, kind) => navigate(next, next === "profile" ? `${kind}/${id}` : id)} />}
        {crm && !client && section !== "leads" && <Button className="quick-action" variant="primary" onClick={() => {setQuick(quick + 1); navigate("leads", "new");}}>Capture inquiry</Button>}
        {workspace && !client && has("crm") && <Button asChild><a href="/notifications/"><NotebookTabs size={16} aria-hidden="true" /> Notifications</a></Button>}
        <details className="account-menu">
          <summary aria-label="Account menu"><span className="account-avatar" aria-hidden="true">{session.data.user.username.charAt(0).toUpperCase()}</span>
          <span className="account-label">{session.data.user.username}</span></summary>
          <div className="account-popover"><p className="capitalize">{workspace?.role}</p><Button onClick={async () => {
            setLogoutError(false);
            try {await signOut(); cache.clear(); window.location.assign("/login/");}
            catch {setLogoutError(true);}
          }}><LogOut size={16} aria-hidden="true" /> Sign out</Button></div>
        </details>
      </header>}
      <main id="main-content" tabIndex={-1} className="workspace-content">
        {workspace && !client && <nav className="breadcrumb" aria-label="Breadcrumb">
          <button onClick={() => navigate("overview")}>{workspace.name}</button>
          <ChevronRight size={14} aria-hidden="true" />
          {target && current ? <><button onClick={() => navigate(section)}>{header}</button><ChevronRight size={14} aria-hidden="true" /><span>Record</span></> : <span>{header}</span>}
        </nav>}
        {logoutError && <Notice title="Could not sign out" detail="Try signing out again." />}
        {session.isPending && <Notice title="Loading workspace…" />}
        {session.isError && (session.error instanceof ApiError && session.error.status === 401
          ? <div className="panel"><h1>Sign in to your workspace</h1><Button asChild variant="primary"><a href="/login/">Sign in</a></Button></div>
          : <Notice title="Workspace unavailable" retry={() => void session.refetch()} />)}
        {session.isSuccess && (workspace ? renderWorkspace(workspace)
          : <Notice title="Workspace invitation needed" detail="Open the invitation from your workspace administrator." />)}
      </main>
    </div>
  </div>;
}

function GettingStarted({workspace, canSell, navigate}: {workspace: Workspace; canSell: boolean; navigate: (section: string) => void}) {
  const key = `agencyflow-guide:${workspace.id}`;
  const [dismissed, setDismissed] = useState(() => localStorage.getItem(key) === "dismissed");
  const overview = useQuery({
    queryKey: ["agencyflow", workspace.id, "overview"], enabled: canSell && !dismissed,
    queryFn: ({signal}) => read<Overview>(`/workspaces/${workspace.id}/overview`, signal),
  });
  if (dismissed || !canSell || overview.data?.lead_metrics?.total !== 0) return null;
  return <aside className="panel flex flex-wrap items-center justify-between gap-3">
    <div><h2 className="font-semibold">Get started</h2><p>Record your first inquiry to begin tracking follow-ups.</p></div>
    <Button onClick={() => navigate("help")}>Open guide</Button>
    <Button onClick={() => {localStorage.setItem(key, "dismissed"); setDismissed(true);}}>Dismiss</Button>
  </aside>;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode><QueryClientProvider client={queryClient}><App /></QueryClientProvider></StrictMode>,
);
