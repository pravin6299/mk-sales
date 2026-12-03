import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { read, type Workspace } from "./api";
import { Button } from "./components/ui/button";

type Destination = "journey" | "campaigns" | "costing" | "automation" | "leads" | "projects" | "creative" | "ledger";
type Summary = {
  attention?: {follow_ups: {id: string; name: string; follow_up: string}[];
    deliveries: {title: string; due_on: string; project_id: string; project__title: string}[];
    approvals?: {description: string; project_id: string; project__title: string}[]};
  today?: string; pipeline?: Record<string, number>; automation_health?: Record<string, number>;
  recent_activity?: {id: number; action: string; created_at: string}[];
  from: string; to: string; metrics: Record<string, number>;
  currency: (Record<string, string> & { currency: string })[];
  workload: { assignee_id: number; assignee__user__username: string; tasks: number; overdue: number }[];
  verified_projects: { title: string; currency: string; lifetime_profit: string; margin: string }[];
};

type Employee = { name: string; role: string; active: boolean; open_tasks: number;
  tasks: {title: string; due_on: string | null; completed_at: string | null; project__title: string}[] };
const metrics: Record<string, [string, Destination?]> = {
  active_projects: ["Projects with open tasks"],
  leads_received: ["Leads received", "leads"],
  deals_opened: ["Deals opened", "journey"],
  overdue_tasks_now: ["Overdue tasks now", "projects"],
  pending_approvals_now: ["Pending approvals now", "creative"],
  campaigns_in_period: ["Campaigns in period", "campaigns"],
  failed_automations_in_period: ["Failed automations in period", "automation"],
};
const financeLabels: Record<string, string> = {
  receivable: "Outstanding receivables", vendor_payable: "Outstanding vendor payables",
  invoiced: "Gross invoices issued", credits_issued: "Credits issued", collected: "Gross cash received", refunded: "Cash refunded", net_collected: "Net cash collected", vendor_expenses: "Posted vendor bills",
  direct_expenses: "Direct expenses", internal_time_cost: "Approved internal time cost",
};

export function Reports({workspace, destinations, navigate, dashboard, openProfile}: {
  dashboard?: boolean; openProfile?: (kind: string, id: string) => void;
  workspace: Workspace; destinations: Destination[]; navigate: (destination: Destination, status?: string) => void;
}) {
  const [employee, setEmployee] = useState<number>();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const filter = new URLSearchParams();
  if (from) filter.set("from", from);
  if (to) filter.set("to", to);
  const base = `/workspaces/${workspace.id}/reports/overview/`;
  const url = `${base}?${filter}`;
  const query = useQuery({
    queryKey: ["agencyflow", workspace.id, "reports", from, to],
    queryFn: ({signal}) => read<Summary>(url, signal),
  });
  const profile = useQuery({
    queryKey: ["agencyflow", workspace.id, "employee-profile", employee],
    enabled: Boolean(employee),
    queryFn: ({signal}) => read<Employee>(`/workspaces/${workspace.id}/reports/employees/${employee}/`, signal),
  });
  const data = query.data;
  function preset(value: string) {
    if (!data?.today) return;
    if (value === "30") {setFrom(""); setTo(""); return;}
    if (value === "month") {setFrom(`${data.today.slice(0, 7)}-01`); setTo(data.today); return;}
    const date = new Date(`${data.today}T00:00:00Z`);
    date.setUTCDate(date.getUTCDate() - 6);
    setFrom(date.toISOString().slice(0, 10)); setTo(data.today);
  }
  return <section className="space-y-4">
    <header className="page-heading"><div><h1>{dashboard ? "Dashboard" : "Reports"}</h1>
      <p>{dashboard ? "Follow-ups, delivery and financial health for your workspace." : "Review a reporting period and download its totals."}</p></div></header>
    <div className="flex flex-wrap items-end gap-3">
      {data?.today && <div className="flex flex-wrap gap-2" aria-label="Date presets">
        <Button onClick={() => preset("7")}>Last 7 days</Button>
        <Button onClick={() => preset("30")}>Last 30 days</Button>
        <Button onClick={() => preset("month")}>This month</Button>
      </div>}
      <label className="grid gap-1">From<input className="control" type="date" value={from} onChange={(event) => setFrom(event.target.value)} /></label>
      <label className="grid gap-1">To<input className="control" type="date" value={to} onChange={(event) => setTo(event.target.value)} /></label>
    </div>
    {query.isPending && <p role="status">Loading report…</p>}
    {query.isError && <p role="alert">Report unavailable. Check the date range or workspace permissions.</p>}
    {data && <>
      <p>{data.from} to {data.to}</p>
      <Button asChild><a href={`/api/v1${base}?${new URLSearchParams({...Object.fromEntries(filter), download: "csv"})}`}>Export period CSV</a></Button>
      {dashboard && data.attention && <section className="panel space-y-4">
        <h2 className="font-semibold">Needs attention</h2>
        <div className="grid gap-4 lg:grid-cols-3">
          <div><h3 className="mb-2 text-sm font-semibold">Due follow-ups</h3>
            {data.attention.follow_ups.length === 0 && <p>No follow-ups due.</p>}
            {data.attention.follow_ups.map((row) => <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 py-2" key={row.id}>
              <button className="record-link" onClick={() => openProfile?.("lead", row.id)}>{row.name}</button><span>{row.follow_up}</span>
            </div>)}</div>
          <div><h3 className="mb-2 text-sm font-semibold">Overdue and next seven days</h3>
            {data.attention.deliveries.length === 0 && <p>No upcoming due tasks.</p>}
            {data.attention.deliveries.map((row, index) => <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 py-2" key={index}>
              <button className="record-link" onClick={() => openProfile?.("project", row.project_id)}>{row.title}</button><span>{row.due_on}</span>
            </div>)}</div>
          {data.attention.approvals && <div><h3 className="mb-2 text-sm font-semibold">Awaiting client approval</h3>
            {data.attention.approvals.length === 0 && <p>No pending client approvals.</p>}
            {data.attention.approvals.map((row) => <div className="border-t border-slate-100 py-2" key={row.project_id}>
              <button className="record-link" onClick={() => openProfile?.("project", row.project_id)}>{row.project__title}</button>
              <p className="text-sm text-slate-600">{row.description}</p>
            </div>)}</div>}
        </div>
      </section>}
      {dashboard && <div className="grid gap-4 xl:grid-cols-3">
        {data.pipeline && <section className="panel space-y-2">
          <h2 className="font-semibold">Sales pipeline</h2>
          {Object.entries(data.pipeline).map(([label, count]) => <div className="flex items-center justify-between gap-3 border-t border-slate-100 pt-2" key={label}>
            {destinations.includes("journey")
              ? <button className="record-link" onClick={() => navigate("journey", label === "Open deals" ? "open" : label === "Converted" ? "project" : "quoted")}>{label}</button>
              : <span>{label}</span>}
            <strong>{count}</strong>
          </div>)}
          {destinations.includes("journey") && <Button onClick={() => navigate("journey")}>Open sales pipeline</Button>}
        </section>}
        <section className="panel space-y-2">
          <h2 className="font-semibold">Recent activity</h2>
          {!data.recent_activity?.length && <p>No recent activity.</p>}
          {data.recent_activity?.map((entry) => <p className="border-t border-slate-100 pt-2 text-sm" key={entry.id}>
            <span className="capitalize">{entry.action.replaceAll(".", " ")}</span>
            <span className="ml-2 text-slate-600">{new Intl.DateTimeFormat(undefined, {dateStyle: "medium", timeZone: workspace.timezone}).format(new Date(entry.created_at))}</span>
          </p>)}
        </section>
        {destinations.includes("automation") && <section className="panel space-y-2">
          <h2 className="font-semibold">Automation health</h2>
          <p>{data.automation_health?.succeeded ?? 0} completed in period</p>
          <p>{data.automation_health?.dead ?? 0} require review in period</p>
          <Button onClick={() => navigate("automation")}>Inspect automations</Button>
        </section>}
      </div>}
      <section className="panel">
        <h2 className="mb-4 font-semibold">Workspace signals</h2>
        <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {Object.entries(data.metrics).map(([key, value]) => {
            const [label, target] = metrics[key] ?? [key];
            return <div key={key}><h3 className="text-sm text-slate-600">{label}</h3><p className="text-xl font-semibold tabular-nums">{value}</p>
              {target && destinations.includes(target) && <button className="record-link text-sm" onClick={() => navigate(target)}>View {target === "journey" ? "pipeline" : target}</button>}</div>;
          })}
        </div>
      </section>
      {data.currency.map(({currency, ...amounts}) => <section className="panel" key={currency}>
        <h2 className="font-semibold">Financial summary · {currency}</h2>
        <div className="mt-3 grid gap-5 md:grid-cols-2">
          <div><h3 className="mb-2 text-sm font-semibold text-slate-600">Selected period</h3>
            {Object.entries(amounts).filter(([key]) => key !== "receivable" && key !== "vendor_payable")
              .map(([key, value]) => <p className="flex justify-between gap-3 border-t border-slate-100 py-1.5" key={key}><span>{financeLabels[key] ?? key}</span><strong className="tabular-nums">{new Intl.NumberFormat(undefined, {style: "currency", currency}).format(Number(value))}</strong></p>)}
          </div>
          {("receivable" in amounts || "vendor_payable" in amounts) && <div>
            <h3 className="mb-2 text-sm font-semibold text-slate-600">Current balances · all dates</h3>
            {Object.entries(amounts).filter(([key]) => key === "receivable" || key === "vendor_payable")
              .map(([key, value]) => <p className="flex justify-between gap-3 border-t border-slate-100 py-1.5" key={key}><span>{financeLabels[key]}</span><strong className="tabular-nums">{new Intl.NumberFormat(undefined, {style: "currency", currency}).format(Number(value))}</strong></p>)}
          </div>}
        </div>
      </section>)}
      {data.workload.length > 0 && <section className="panel">
        <h2 className="font-semibold">Current employee workload</h2>
        {data.workload.map((row) => <div key={row.assignee_id} className="flex flex-wrap items-center gap-2">
          <Button onClick={() => setEmployee(employee === row.assignee_id ? undefined : row.assignee_id)}>{row.assignee__user__username}</Button>
          <span>{row.tasks} active · {row.overdue} overdue</span>
        </div>)}
        {employee && profile.isPending && <p>Loading employee profile…</p>}
        {employee && profile.isError && <p role="alert">Employee profile unavailable.</p>}
        {employee && profile.data && <section className="mt-4 space-y-2">
          <h3 className="font-semibold">{profile.data.name}</h3>
          <p>{profile.data.role} · {profile.data.open_tasks} open tasks</p>
          {profile.data.tasks.map((task, index) => <p key={index}>
            {task.project__title} · {task.title} · {task.completed_at ? "Complete" : task.due_on || "No due date"}
          </p>)}
        </section>}
      </section>}
      {data.verified_projects.length > 0 && <section className="panel">
        <h2 className="font-semibold">Confirmed project profitability</h2>
        {data.verified_projects.map((row, index) => <p key={index}>{row.title} · Lifetime profit {row.currency} {row.lifetime_profit} · {row.margin}% margin</p>)}
      </section>}
    </>}
  </section>;
}
