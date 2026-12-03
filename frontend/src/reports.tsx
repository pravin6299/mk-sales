import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { read, type Workspace } from "./api";
import { Button } from "./components/ui/button";

type Destination = "journey" | "campaigns" | "costing" | "automation";
type Summary = {
  from: string; to: string; metrics: Record<string, number>;
  currency: (Record<string, string> & { currency: string })[];
  workload: { assignee_id: number; assignee__user__username: string; tasks: number; overdue: number }[];
  verified_projects: { title: string; currency: string; lifetime_profit: string; margin: string }[];
};

type Employee = { name: string; role: string; active: boolean; open_tasks: number;
  tasks: {title: string; due_on: string | null; completed_at: string | null; project__title: string}[] };
const metrics: Record<string, [string, Destination?]> = {
  leads_received: ["Leads received", "journey"],
  deals_opened: ["Deals opened", "journey"],
  overdue_tasks_now: ["Overdue tasks now", "journey"],
  pending_approvals_now: ["Pending approvals now", "journey"],
  campaigns_in_period: ["Campaigns in period", "campaigns"],
  failed_automations_in_period: ["Failed automations in period", "automation"],
};
const financeLabels: Record<string, string> = {
  invoiced: "Gross invoices issued", credits_issued: "Credits issued", collected: "Gross cash received", refunded: "Cash refunded", net_collected: "Net cash collected", vendor_expenses: "Posted vendor bills",
  direct_expenses: "Direct expenses", internal_time_cost: "Approved internal time cost",
};

export function Reports({workspace, destinations, navigate}: {
  workspace: Workspace; destinations: Destination[]; navigate: (destination: Destination) => void;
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
  return <section className="space-y-4">
    <h1 className="text-3xl font-semibold tracking-tight">Owner dashboard</h1>
    <div className="flex flex-wrap gap-3">
      <label className="grid gap-1">From<input className="control" type="date" value={from} onChange={(event) => setFrom(event.target.value)} /></label>
      <label className="grid gap-1">To<input className="control" type="date" value={to} onChange={(event) => setTo(event.target.value)} /></label>
    </div>
    {query.isPending && <p role="status">Loading report…</p>}
    {query.isError && <p role="alert">Report unavailable. Check the date range or workspace permissions.</p>}
    {data && <>
      <p>{data.from} to {data.to}</p>
      <Button asChild><a href={`/api/v1${base}?${new URLSearchParams({...Object.fromEntries(filter), download: "csv"})}`}>Export period CSV</a></Button>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {Object.entries(data.metrics).map(([key, value]) => {
          const [label, target] = metrics[key] ?? [key];
          return <article className="panel space-y-2" key={key}>
            <h2>{label}</h2><p className="text-2xl font-semibold">{value}</p>
            {target && destinations.includes(target) && <Button onClick={() => navigate(target)}>View {target === "journey" ? "deals and delivery" : target}</Button>}
          </article>;
        })}
      </div>
      {data.currency.map(({currency, ...amounts}) => <section className="panel" key={currency}>
        <h2 className="font-semibold">Period totals · {currency}</h2>
        {Object.entries(amounts).map(([key, value]) => <p key={key}>{financeLabels[key] ?? key} · {value}</p>)}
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
