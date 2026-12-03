import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ArrowUpRight, Search as SearchIcon } from "lucide-react";
import { read, type Workspace } from "./api";
import { Button } from "./components/ui/button";

export const directories = {
  leads: ["Leads", "Find inquiries, contact details and follow-ups."],
  journey: ["Sales pipeline", "Open a deal, prepare a quotation or convert an accepted proposal."],
  quotations: ["Quotations", "Find saved versions and see which proposals were accepted."],
  clients: ["Clients", "Open a client profile to find their projects and related work."],
  projects: ["Projects", "Open delivery records, next actions and project details."],
  creative: ["Creative & approvals", "Open projects with submitted creative work and client decisions."],
  team: ["Team", "Open an employee profile to review assigned work."],
  campaigns: ["Campaigns and content", "Find schedules and open calendars, assets and approvals."],
  procurement: ["Vendors and procurement", "Find suppliers and open their quotes, orders and receipts."],
  ledger: ["Customer ledger", "Review sandbox collections and balances by project."],
  costing: ["Project profitability", "Open reviewed project costs, revenue and margin."],
} as const;
export type DirectoryKind = keyof typeof directories;
type Row = {id: string; target: string; title: string; context: string | null; status: string | null; amount: string | null; version: number | null; details: Record<string, string | number | null>};

type Column = [string, (row: Row) => string | number | null | undefined];
const field = (key: string) => (row: Row) => row.details?.[key];
const context = (row: Row) => row.context;
const columns: Record<DirectoryKind, Column[]> = {
  leads: [["Contact", (row) => [row.details?.email, row.details?.phone].filter(Boolean).join(" · ")],
    ["Source", field("source")], ["Assignee", (row) => row.details?.assignee ?? "Unassigned"], ["Next follow-up", context], ["Latest quote", field("deal_value")]],
  journey: [["Client or lead", (row) => row.details?.client ?? row.context], ["Latest quote", field("deal_value")], ["Follow-up", field("follow_up")]],
  quotations: [["Deal", context], ["Valid until", field("expires")], ["Amount", (row) => row.amount]],
  clients: [["Contact email", context], ["Projects", field("projects")], ["Last inquiry update", field("last_change")], ["Receivables", field("balance")]],
  projects: [["Client", context], ["Campaign manager", field("campaign_owner")],
    ["Tasks complete", (row) => `${row.details?.done ?? 0} / ${row.details?.total ?? 0}`],
    ["Next task due", field("next_due")], ["Latest approval", field("approval")]],
  creative: [["Client", context], ["Latest approval", field("approval")], ["Next task due", field("next_due")]],
  team: [["Role", context], ["Open project tasks", field("open_tasks")]],
  campaigns: [["Project", context], ["Type", field("type")], ["Manager", field("manager")], ["Starts", field("starts")], ["Ends", field("ends")]],
  procurement: [["Specialty", context], ["Contact email", field("email")]],
  ledger: [["Client", context], ["Net collected", field("paid")], ["Outstanding", field("balance")]],
  costing: [["Client", context]],
};

function formatCell(value: string | number | null | undefined, column: string, workspace: Workspace) {
  if (value === null || value === undefined || value === "") return "—";
  if (column === "Latest quote") return new Intl.NumberFormat(undefined, {style: "currency", currency: workspace.currency}).format(Number(value));
  if (typeof value === "string" && /^\d{4}-\d\d-/.test(value)) {
    const dateOnly = !value.includes("T");
    return new Intl.DateTimeFormat(undefined, {dateStyle: "medium", timeZone: dateOnly ? "UTC" : workspace.timezone})
      .format(new Date(dateOnly ? `${value}T00:00:00Z` : value));
  }
  return value;
}

export function Directory({workspace, kind, open, create}: {
  workspace: Workspace; kind: DirectoryKind; open: (target: string, id: string) => void; create?: () => void;
}) {
  const [draft, setDraft] = useState("");
  const [term, setTerm] = useState("");
  const [status, setStatus] = useState(() => new URLSearchParams(window.location.search).get("status") ?? "");
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ["agencyflow", workspace.id, "directory", kind, term, status, page],
    queryFn: ({signal}) => read<{records: Row[]; filters: Record<string, string>; more: boolean}>(
      `/workspaces/${workspace.id}/directory/${kind}/?${new URLSearchParams({q: term, status, page: String(page)})}`, signal),
    placeholderData: (previous) => previous,
  });
  const rows = query.data?.records ?? [];
  const [title, description] = directories[kind];
  return <section className="space-y-5">
    <header className="page-heading">
      <div><h1>{title}</h1><p>{description}</p></div>
      {create && <Button variant="primary" onClick={create}>{kind === "leads" ? "Capture inquiry" : kind === "campaigns" ? "Create campaign" : kind === "procurement" ? "Add vendor" : "Open a deal"}</Button>}
    </header>
    <div className="panel directory-panel">
      <form className="flex flex-wrap items-end gap-3 p-4" onSubmit={(event) => {event.preventDefault(); setTerm(draft.trim()); setPage(1);}}>
        <label className="grid flex-1 gap-1">Search {title.toLowerCase()}<input className="control" type="search" maxLength={100} value={draft}
          onChange={(event) => {setDraft(event.target.value); if (!event.target.value) {setTerm(""); setPage(1);}}} /></label>
        {Object.keys(query.data?.filters ?? {}).length > 0 && <label className="grid gap-1">Status
          <select aria-label="Status" className="control" value={status} onChange={(event) => {setStatus(event.target.value); setPage(1);}}>
            <option value="">All statuses</option>{Object.entries(query.data?.filters ?? {}).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
          </select></label>}
        <Button type="submit"><SearchIcon size={16} aria-hidden="true" /> Find records</Button>
      </form>
      {query.isPending && <p className="p-4" role="status">Loading records…</p>}
      {query.isError && <div className="p-4" role="alert">Could not load records. <Button onClick={() => void query.refetch()}>Retry</Button></div>}
      {query.data && rows.length === 0 && <p className="p-4">{term || status ? "No records match these filters." : "No records to show yet."}</p>}
      {rows.length > 0 && <div className="overflow-x-auto">
        <table className="data-table">
          <caption className="sr-only">{title}</caption>
          <thead><tr><th scope="col">Name</th>{columns[kind].map(([label]) => <th scope="col" key={label}>{label}</th>)}
            {Object.keys(query.data?.filters ?? {}).length > 0 && <th scope="col">Status</th>}
          </tr></thead>
          <tbody>{rows.map((row) => <tr key={row.id}>
            <th scope="row"><button className="record-link" onClick={() => open(row.target, row.id)}>{row.title}{row.version && ` · v${row.version}`}<ArrowUpRight size={14} aria-hidden="true" /></button></th>
            {columns[kind].map(([label, value]) => <td key={label}>{formatCell(value(row), label, workspace)}</td>)}
            {Object.keys(query.data?.filters ?? {}).length > 0 && <td><span className="status-pill">{row.status ?? "—"}</span></td>}
          </tr>)}</tbody>
        </table>
      </div>}
      {query.data && (page > 1 || query.data.more) && <div className="flex items-center justify-end gap-3 border-t border-slate-200 p-4">
        <Button disabled={page === 1 || query.isFetching} onClick={() => setPage(page - 1)}>Previous</Button>
        <span role="status">Page {page}</span>
        <Button disabled={!query.data.more || query.isFetching} onClick={() => setPage(page + 1)}>Next</Button>
      </div>}
    </div>
  </section>;
}


export function QuotationRecord({workspace, id, openDeal}: {workspace: Workspace; id: string; openDeal: (id: string) => void}) {
  const query = useQuery({
    queryKey: ["agencyflow", workspace.id, "quotation", id],
    queryFn: ({signal}) => read<{records: Row[]}>(`/workspaces/${workspace.id}/directory/quotations/?${new URLSearchParams({record: id})}`, signal),
  });
  const record = query.data?.records[0];
  if (query.isPending) return <p role="status">Loading quotation…</p>;
  if (!record) return <p role="alert">This quotation is unavailable in the current workspace.</p>;
  return <section className="space-y-4">
    <header className="page-heading"><div><h1>{record.title}</h1><p>Quotation v{record.version} · {record.context}</p></div>
      <Button variant="primary" onClick={() => openDeal(record.target)}>Open deal</Button>
    </header>
    <dl className="panel grid gap-3 sm:grid-cols-3">
      <div><dt>Status</dt><dd className="status-pill">{record.status}</dd></div>
      <div><dt>Amount</dt><dd>{record.amount}</dd></div>
      <div><dt>Valid until</dt><dd>{formatCell(record.details.expires, "Valid until", workspace)}</dd></div>
    </dl>
    <p className="text-sm text-slate-600">Saved versions stay available for reference. Open the deal to create a revision or convert the current accepted quotation.</p>
  </section>;
}
