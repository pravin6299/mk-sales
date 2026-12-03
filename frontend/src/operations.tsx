import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { mutate, read, type Workspace } from "./api";
import { LineOrderControls, MultiLineQuote, type Line } from "./order-lines";
import { Button } from "./components/ui/button";

type Option = { id: number | string; label: string };
type Field = { name: string; label: string; type?: string; options?: Option[]; optional?: boolean };
type Command = (command: string, fields: Record<string, unknown>) => void;

function ActionForm({ title, command, fields, fixed = {}, pending, submit, expanded }: {
  title: string; command: string; fields: Field[]; fixed?: Record<string, string>; pending: boolean; submit: Command; expanded?: boolean;
}) {
  return <details open={expanded} className="rounded border border-slate-200 p-3">
    <summary>{title}</summary>
    <form className="mt-3 grid gap-2 sm:grid-cols-2" onSubmit={(event) => {
      event.preventDefault();
      const values = new FormData(event.currentTarget);
      const payload = Object.fromEntries(fields.map((field) => [field.name,
        field.type === "checkbox" ? values.has(field.name) :
        field.options && field.optional ? String(values.get(field.name) || "") || null :
        String(values.get(field.name) ?? ""),
      ]));
      submit(command, {...fixed, ...payload});
    }}>
      {fields.map((field) => <label className="grid gap-1" key={field.name}>{field.label}
        {field.options ? <select className="control" name={field.name} required={!field.optional}>
          {field.optional && <option value="">None</option>}
          {field.options.map((entry) => <option value={entry.id} key={entry.id}>{entry.label}</option>)}
        </select> : <input className={field.type === "checkbox" ? "size-4" : "control"} type={field.type || "text"}
                           name={field.name} required={!field.optional && field.type !== "checkbox"} />}
      </label>)}
      <Button type="submit" disabled={pending}>{title}</Button>
    </form>
  </details>;
}

const reference = { name: "reference", label: "Reference" };
const quantity = { name: "quantity", label: "Quantity", type: "number" };
const amount = { name: "amount", label: "Amount" };
const deadline = { name: "due_on", label: "Due date", type: "date" };
type Named = { id: string; title: string };
type Vendor = { id: string; company: string };
type VendorDetail = Vendor & {
  email: string; category: string; quotes: { id: string; description: string; unit_price: string; quantity: number; lines: {description: string; quantity: number; unit_price: string}[] }[];
  orders: {id: string; description: string; status: string; due: string; ordered: number; received: number;
    lines: Line[]; changes: {reference: string; reason: string}[];
    discrepancies: {id: string; reference: string; reviewed: boolean; can_review: boolean;
      lines: {line__source__description: string; damaged: number; rejected: number; explanation: string}[]}[];
    bills: {id: string; reference: string; amount: string; balance: string; due_on: string}[]}[];
};
type ProcurementData = {
  sandbox: boolean; can_post: boolean; vendors: Vendor[]; projects: Named[];
  campaigns: (Named & {project_id: string})[]; vendor: VendorDetail | null;
};
type CostingData = {
  sandbox: boolean; projects: Named[]; staff: {id: number; user__username: string}[];
  numbers: (Record<string, string | null> & {currency: string}) | null;
};

function useCommand(workspace: Workspace, refresh: () => void) {
  return useMutation({
    mutationFn: ({command, fields}: {command: string; fields: Record<string, unknown>}) =>
      mutate(`/workspaces/${workspace.id}/procurement/${command}/`, fields),
    onSuccess: refresh,
  });
}

export function Procurement({workspace, initial = "", onNavigate}: {workspace: Workspace; initial?: string; onNavigate?: (id: string) => void}) {
  const [selected, updateSelected] = useState(initial);
  const setSelected = onNavigate ?? updateSelected;
  const root = `/workspaces/${workspace.id}/procurement/`;
  const query = useQuery({queryKey: ["agencyflow", workspace.id, "procurement", selected],
    queryFn: ({signal}) => read<ProcurementData>(`${root}${selected ? `?vendor=${selected}` : ""}`, signal)});
  const action = useCommand(workspace, () => { void query.refetch(); });
  const submit: Command = (command, fields) => action.mutate({command, fields});
  const data = query.data;
  const vendor = data?.vendor;
  const projectChoices = data?.projects.map((row) => ({id: row.id, label: row.title})) ?? [];
  const fields = {pending: action.isPending, submit};
  return <section className="space-y-4">
    <h1 className="text-3xl font-semibold tracking-tight">Vendors and procurement</h1>
    {query.isPending && <p>Loading procurement…</p>}
    {(query.isError || action.isError) && <p role="alert">Procurement update unavailable. Check approvals, quantities, and remaining balance.</p>}
    {action.isSuccess && <p role="status">Procurement updated.</p>}
    {data && <>
      <label htmlFor="selected-vendor" className="block">Vendor</label>
      <select id="selected-vendor" className="control" value={selected} onChange={(event) => setSelected(event.target.value)}>
        <option value="">Select vendor</option>{data.vendors.map((row) => <option value={row.id} key={row.id}>{row.company}</option>)}
      </select>
      {data.sandbox && <ActionForm title="Add vendor" command="vendor" expanded={selected ? undefined : true} fields={[
        {name: "company", label: "Company"}, {name: "category", label: "Category"}, {name: "email", label: "Email", type: "email", optional: true},
      ]} {...fields} />}
      {vendor && <div className="panel space-y-4">
        <h2 className="text-xl font-semibold">{vendor.company}</h2><p>{vendor.category} · {vendor.email || "No email recorded"}</p>
        {data.sandbox && projectChoices.length > 0 && <ActionForm title="Record vendor quotation" command="quote"
          fixed={{vendor_id: selected}} fields={[
            {name: "project_id", label: "Project", options: projectChoices},
            {name: "campaign_id", label: "Campaign", options: data.campaigns.map((row) => ({id: row.id, label: row.title})), optional: true},
            {name: "description", label: "Description"}, quantity, {name: "unit_price", label: "Unit price"},
            {name: "valid_until", label: "Valid until", type: "date"},
          ]} {...fields} />}
        {data.sandbox && data.projects.length > 0 && <MultiLineQuote vendorId={selected} projects={data.projects}
          pending={action.isPending} submit={submit} />}
        <h3 className="font-semibold">Vendor quotations</h3>
        {vendor.quotes.map((quote) => <div className="space-y-2" key={quote.id}>
          <p>{quote.description}</p>
          {quote.lines.length ? quote.lines.map((line, index) => <p key={index}>{line.description} · {line.quantity} × {line.unit_price}</p>) :
            <p>{quote.quantity} × {quote.unit_price}</p>}
          {data.sandbox && <ActionForm title="Draft purchase order" command="draft" fixed={{quote_id: quote.id}} fields={[
            {name: "delivery_due", label: "Delivery due", type: "date"},
          ]} {...fields} />}
        </div>)}
        <h3 className="font-semibold">Purchase orders</h3>
        {vendor.orders.map((order) => <section key={order.id} className="space-y-2 rounded border border-slate-200 p-3">
          <p>{order.description} · {order.status} · Due {order.due} · Received {order.received} of {order.ordered}</p>
          {data.sandbox && order.status !== "cancelled" && <LineOrderControls lines={order.lines} orderId={order.id}
            issued={order.status === "issued"} canPost={data.can_post} canCancel={order.received === 0 && !order.bills.length}
            pending={action.isPending} submit={submit} />}
          {order.changes.map((change) => <p key={change.reference}>{change.reference} · {change.reason}</p>)}
          {order.discrepancies.map((row) => <section className="rounded border border-amber-200 p-2" key={row.id}>
            <p>Receipt {row.reference} · {row.reviewed ? "Reviewed" : "Discrepancy pending review"}</p>
            {row.lines.filter((line) => line.damaged || line.rejected).map((line, index) => <p key={index}>
              {line.line__source__description} · {line.damaged} damaged · {line.rejected} rejected · {line.explanation}
            </p>)}
            {data.sandbox && row.can_review && !row.reviewed && <ActionForm title="Review discrepancy" command="review-discrepancy"
              fixed={{receipt_id: row.id}} fields={[{name: "reason", label: "Review reason"}]} {...fields} />}
          </section>)}
          {data.sandbox && order.status !== "cancelled" && (order.status === "draft"
            ? data.can_post && <Button disabled={action.isPending} onClick={() => submit("issue", {order_id: order.id})}>Approve and issue order</Button>
            : <>
              {order.lines.length === 0 && order.received < order.ordered && <ActionForm title="Record delivery" command="receive" fixed={{order_id: order.id}} fields={[reference, quantity]} {...fields} />}
              {order.lines.length === 0 && data.can_post && order.received > 0 && <ActionForm title="Post sandbox vendor bill" command="bill" fixed={{order_id: order.id}}
                fields={[reference, quantity, deadline]} {...fields} />}
            </>)}
          {order.bills.map((bill) => <div key={bill.id} className="space-y-2">
            <p>Bill {bill.reference} · {bill.amount} · Outstanding {bill.balance} · Due {bill.due_on}</p>
            {data.sandbox && Number(bill.balance) > 0 && <ActionForm title="Record sandbox vendor payment" command="pay"
              fixed={{bill_id: bill.id}} fields={[reference, amount]} {...fields} />}
          </div>)}
        </section>)}
      </div>}
    </>}
  </section>;
}

const metrics = [
  ["quoted", "Accepted quote"], ["invoiced", "Adjusted invoices"], ["net_revenue", "Revenue excluding tax"], ["collected", "Cash collected"],
  ["budget", "Estimated cost budget"], ["vendor_cost", "Posted vendor costs"], ["direct_cost", "Direct expenses"],
  ["labor_cost", "Approved internal time cost"], ["actual_cost", "Recorded actual costs"],
  ["receivable", "Customer receivable"], ["payable", "Vendor payable"], ["profit", "Gross profit on invoiced revenue"],
] as const;

export function Costing({workspace, initial = "", onNavigate}: {workspace: Workspace; initial?: string; onNavigate?: (id: string) => void}) {
  const [selected, updateSelected] = useState(initial);
  const setSelected = onNavigate ?? updateSelected;
  const root = `/workspaces/${workspace.id}/costing/`;
  const query = useQuery({queryKey: ["agencyflow", workspace.id, "costing", selected],
    queryFn: ({signal}) => read<CostingData>(`${root}${selected ? `?project=${selected}` : ""}`, signal)});
  const action = useCommand(workspace, () => { void query.refetch(); });
  const submit: Command = (command, fields) => action.mutate({command, fields});
  const numbers = query.data?.numbers;
  const staff = query.data?.staff.map((row) => ({id: row.id, label: row.user__username})) ?? [];
  const fields = {pending: action.isPending, submit, fixed: {project_id: selected}};
  return <section className="space-y-4">
    <h1 className="text-3xl font-semibold tracking-tight">Project profitability</h1>
    {query.isPending && <p>Loading project costing…</p>}
    {(query.isError || action.isError) && <p role="alert">Could not complete this cost update.</p>}
    {action.isSuccess && <p role="status">Cost update saved.</p>}
    {query.data && <>
      <label htmlFor="cost-project" className="block">Project</label>
      <select id="cost-project" className="control" value={selected} onChange={(event) => setSelected(event.target.value)}>
        <option value="">Select project</option>{query.data.projects.map((row) => <option key={row.id} value={row.id}>{row.title}</option>)}
      </select>
    </>}
    {numbers && <>
      <dl className="panel grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {metrics.map(([key, label]) => <div key={key}><dt>{label}</dt><dd className="font-semibold">
          {numbers[key] === null ? "Unavailable" : `${numbers.currency} ${numbers[key]}`}
        </dd></div>)}
        <div><dt>Gross margin</dt><dd>{numbers.margin === null ? "Unavailable" : `${numbers.margin}%`}</dd></div>
      </dl>
      {numbers.profit === null && <p>Gross profit requires an invoice and a confirmed review of actual project costs.</p>}
      <Button asChild><a href={`/api/v1${root}?project=${selected}&download=csv`}>Export project costing CSV</a></Button>
      {query.data?.sandbox && <>
        <ActionForm title="Save cost budget or confirm coverage" command="plan" fields={[
          {name: "budget", label: "Cost budget"}, {name: "confirm", label: "All actual costs have been checked", type: "checkbox"},
        ]} {...fields} />
        <ActionForm title="Record direct project expense" command="expense" fields={[
          {name: "title", label: "Expense description"}, amount, {name: "incurred_on", label: "Expense date", type: "date"},
        ]} {...fields} />
        <ActionForm title="Set internal cost rate" command="rate" fields={[
          {name: "member_id", label: "Team member", options: staff}, {name: "per_hour", label: "Cost per hour"},
        ]} {...fields} />
        <ActionForm title="Post approved employee time" command="labor" fields={[
          {name: "member_id", label: "Team member", options: staff}, reference,
          {name: "worked_on", label: "Work date", type: "date"}, {name: "minutes", label: "Approved minutes", type: "number"},
        ]} {...fields} />
      </>}
    </>}
  </section>;
}
