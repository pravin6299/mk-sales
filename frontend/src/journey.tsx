import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { mutate, read, type Workspace } from "./api";
import { StaffPortal } from "./portal";
import { Button } from "./components/ui/button";

type Identified = { id: string };
type Quote = Identified & { version: number; description: string; amount: string; currency: string; expires_on: string };
type Task = Identified & { assignee_id?: number; due_on?: string; overdue?: boolean; title: string; completed_at: string | null };
type Deliverable = Identified & { version: number; description: string; accepted: boolean; shared: boolean };
type Invoice = Identified & { number: string; currency: string; amount: string; balance: string; paid: string; due_on?: string;
  pricing: {tax?: string; discount?: string}; credits: {number: string; amount: string; reason: string; cancellation: boolean}[] };
type Schedule = { amount: string; day: number; begins_on: string; ends_on: string | null; enabled: boolean };
type Project = Identified & { billing_schedule: Schedule | null; monthly_invoices: (Invoice & Identified & {recurring_on: string})[]; campaigns: string[]; conversations: string[]; contracts: string[]; milestones: {title: string; due_on: string; completed: boolean}[]; title: string; client: string; tasks: Task[]; deliverable: Deliverable | null; invoice: Invoice | null };
type Deal = Identified & { title: string; lead: string; quote: Quote | null; project: Project | null };
type JourneyData = {
  unscheduled: (Identified & { name: string })[];
  leads: (Identified & { name: string; follow_up: string })[];
  deals: (Identified & { title: string; client?: string })[];
  members: { id: number; label: string }[];
  delivery: boolean;
  sandbox_ledger: boolean;
  selected: Deal | null;
};

function Field({ name, label, type = "text", maxLength = 120 }: {
  name: string; label: string; type?: string; maxLength?: number;
}) {
  return <label className="grid gap-1">{label}<input className="control" name={name} type={type}
    maxLength={maxLength} inputMode={name === "amount" ? "decimal" : undefined} required /></label>;
}

export function BusinessJourney({workspace, initial = "", quick = false}: {workspace: Workspace; initial?: string; quick?: boolean}) {
  const [selected, setSelected] = useState(initial);
  const [message, setMessage] = useState("");
  const path = `/workspaces/${workspace.id}/journey/`;
  const query = useQuery({
    queryKey: ["agencyflow", workspace.id, "journey", selected],
    queryFn: ({ signal }) => read<JourneyData>(`${path}${selected ? `?deal=${encodeURIComponent(selected)}` : ""}`, signal),
  });
  const data = query.data;
  const deal = data?.selected;
  const project = deal?.project;
  const quote = deal?.quote;
  const deliverable = project?.deliverable;
  const invoice = project?.invoice;
  const mutation = useMutation({
    mutationFn: ({ command, body }: { command: string; body: Record<string, string> }) =>
      mutate<Identified>(`${path}${command}/`, body),
    onSuccess: (result, values) => {
      setMessage("Saved.");
      if (values.command === "open") setSelected(result.id);
      else void query.refetch();
    },
    onError: () => setMessage("Could not save. Check the required values and the current stage."),
  });

  function submit(command: string, fixed: Record<string, string> = {}) {
    return (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const fields = Object.fromEntries(Array.from(form.entries(), ([key, value]) => [key, String(value)]));
      if (command === "task" && !fields.due_on) delete fields.due_on;
      if (command === "credit" && !fields.amount) delete fields.amount;
      if (command === "invoice") {
        if (!fields.discount) delete fields.discount;
        if (!fields.tax_rate) delete fields.tax_rate;
        if (!fields.due_on) delete fields.due_on;
      }
      if (command === "billing-schedule") {
        if (!fields.ends_on) delete fields.ends_on;
        fields.enabled = form.has("enabled") ? "true" : "false";
      }
      mutation.mutate({ command, body: { deal_id: selected, ...fixed, ...fields } });
    };
  }

  function credits(row: Invoice) {
    return <div className="space-y-2">
      {row.credits.map((note) => <p key={note.number}>{note.number} · {note.cancellation ? "Cancelled" : "Credited"} {row.currency} {note.amount} · {note.reason}</p>)}
      {Number(row.balance) > 0 && <details>
        <summary>Credit or cancel invoice</summary>
        <form className="grid gap-2 sm:grid-cols-2" onSubmit={submit("credit", {invoice_id: row.id})}>
          <Field name="reference" label="Credit reference" maxLength={80} />
          <Field name="reason" label="Credit reason" maxLength={240} />
          <label>Credit amount<input name="amount" inputMode="decimal" className="control block" /></label>
          {Number(row.paid) === 0 && <label><input name="cancel" value="true" type="checkbox" /> Cancel this unpaid invoice</label>}
          <Button type="submit" disabled={mutation.isPending}>Post sandbox credit</Button>
        </form>
      </details>}
    </div>;
  }
  return <section className="space-y-4">
    <h1 className="text-3xl font-semibold tracking-tight">Deals and delivery</h1>
    {message && <p role="status">{message}</p>}
    {query.isPending && <p role="status">Loading deals…</p>}
    {query.isError && <Button onClick={() => void query.refetch()}>Reload deals</Button>}
    {data && <>
      <label className="grid gap-1">Deal or client<select className="control" value={selected} onChange={(event) => setSelected(event.target.value)}>
        <option value="">Open a new deal</option>
        {data.deals.map((item) => <option key={item.id} value={item.id}>{item.client ? `${item.client} · ${item.title}` : item.title}</option>)}
      </select></label>
      {!deal && <details className="panel" open={quick || undefined}>
        <summary>Capture an inquiry</summary>
        <form className="mt-3 grid gap-3" onSubmit={submit("capture")}>
          <Field name="name" label="Inquiry name" />
          <Field name="phone" label="Inquiry phone" maxLength={40} />
          <Field name="follow_up" label="Inquiry follow-up date" type="date" />
          <Button type="submit" disabled={mutation.isPending}>Capture lead</Button>
        </form>
      </details>}
      {!deal && data.unscheduled.length > 0 && <details className="panel">
        <summary>Schedule an existing lead</summary>
        <form className="mt-3 grid gap-3" onSubmit={submit("follow-up")}>
          <label className="grid gap-1">Unscheduled lead<select className="control" name="lead_id" required>
            {data.unscheduled.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select></label>
          <Field name="follow_up" label="Follow-up date" type="date" />
          <Button type="submit" disabled={mutation.isPending}>Schedule follow-up</Button>
        </form>
      </details>}
      {!deal && (data.leads.length ? <form className="panel grid gap-3" onSubmit={submit("open")}>
        <label className="grid gap-1">Lead<select className="control" name="lead_id" required>
          {data.leads.map((item) => <option key={item.id} value={item.id}>{item.name} · Follow-up {item.follow_up}</option>)}
        </select></label>
        <Field name="title" label="Deal name" />
        <Button type="submit" variant="primary" disabled={mutation.isPending}>Open deal</Button>
      </form> : <p>Schedule a follow-up on a lead to open a deal.</p>)}
      {deal && <div className="panel space-y-2">
        <h2 className="text-xl font-semibold">{deal.title}</h2><p>Lead · {deal.lead}</p>
        {quote && <p>Quotation v{quote.version} · {quote.description} · {quote.currency} {quote.amount} · Valid through {quote.expires_on}</p>}
        {project && <>
          <p>Client · {project.client} | Project · {project.title}</p>
          {project.campaigns.length > 0 && <p>Campaigns · {project.campaigns.join(", ")}</p>}
          {project.conversations.length > 0 && <p>Conversations · {project.conversations.join(", ")}</p>}
          {project.contracts.length > 0 && <p>Contracts · {project.contracts.join(", ")}</p>}
          {project.milestones.map((row, index) => <p key={index}>{row.title} · {row.due_on} · {row.completed ? "Complete" : "Upcoming"}</p>)}
        </>}
      </div>}
      {deal && !project && <>
        <form className="panel grid gap-3" onSubmit={submit("quote")}>
          <h2 className="font-semibold">Quotation</h2>
          <Field name="description" label="Quotation description" maxLength={240} />
          <Field name="amount" label="Quotation amount" />
          <Field name="expires_on" label="Expires on" type="date" />
          <Button type="submit" variant="primary" disabled={mutation.isPending}>Save quotation version</Button>
        </form>
        {quote && data.delivery && <form className="panel grid gap-3" onSubmit={submit("win", { quote_id: quote.id })}>
          <h2 className="font-semibold">Convert accepted quotation</h2>
          <Field name="company" label="Client company" />
          <Field name="project_title" label="Project name" />
          <Button type="submit" variant="primary" disabled={mutation.isPending}>Create client and project</Button>
        </form>}
      </>}
      {project && <section className="panel space-y-3">
        <h2 className="font-semibold">Project tasks</h2>
        {project.tasks.map((task) => <div key={task.id} className="flex flex-wrap items-center justify-between gap-2">
          <span>{task.title} · {task.completed_at ? "Complete" : "Assigned"}</span>
          {!task.completed_at && <form onSubmit={submit("complete", { task_id: task.id })}>
            <Button type="submit" disabled={mutation.isPending}>Complete {task.title}</Button>
          </form>}
          {!task.completed_at && data.members.length > 1 && <details>
            <summary>Reassign task</summary>
            <form className="flex flex-wrap gap-2" onSubmit={submit("reassign", {task_id: task.id})}>
              <label>New assignee<select name="assignee_id" className="control" defaultValue={task.assignee_id}>
                {data.members.map((member) => <option key={member.id} value={member.id}>{member.label}</option>)}
              </select></label>
              <Button type="submit" disabled={mutation.isPending}>Save reassignment</Button>
            </form>
          </details>}
        </div>)}
        {!deliverable && <form className="grid gap-3" onSubmit={submit("task")}>
          <Field name="title" label="Task name" />
          <label className="grid gap-1">Task due date<input className="control" type="date" name="due_on" /></label>
          <label className="grid gap-1">Assign task to<select className="control" name="assignee_id" required>
            {data.members.map((member) => <option key={member.id} value={member.id}>{member.label}</option>)}
          </select></label>
          <Button type="submit" disabled={mutation.isPending}>Assign task</Button>
        </form>}
      </section>}
      {project && project.tasks.length > 0 && project.tasks.every((task) => task.completed_at) && !invoice &&
        <form className="panel grid gap-3" onSubmit={submit("submit")}>
          <Field name="description" label="Deliverable description" maxLength={240} />
          <Button type="submit" disabled={mutation.isPending}>Submit deliverable version</Button>
        </form>}
      {deliverable && <section className="panel space-y-3">
        <h2 className="font-semibold">Deliverable v{deliverable.version}</h2>
        <p>{deliverable.description} · {deliverable.accepted ? "Approved" : "Awaiting approval"}</p>
        {!deliverable.accepted && !deliverable.shared && <form className="grid gap-3" onSubmit={submit("approve", { deliverable_id: deliverable.id })}>
          <Field name="evidence" label="Client approval reference" maxLength={240} />
          <Button type="submit" disabled={mutation.isPending}>Record client approval</Button>
        </form>}
        {deliverable.accepted && data.sandbox_ledger && !invoice &&
          <form onSubmit={submit("invoice", { deliverable_id: deliverable.id })} className="space-y-2">
            <details><summary>Sandbox pricing options</summary><div className="grid gap-2 sm:grid-cols-2">
              <label>Discount<input name="discount" inputMode="decimal" className="control block" /></label>
              <label>Tax rate (%)<input name="tax_rate" inputMode="decimal" className="control block" /></label>
              <label>Payment due<input type="date" name="due_on" className="control block" /></label>
              <label>Tax rounding<select name="rounding" className="control block">
                <option value="half_up">Half up</option><option value="half_even">Half to even</option>
              </select></label>
            </div></details>
            <Button type="submit" disabled={mutation.isPending}>Issue sandbox invoice</Button>
          </form>}
      </section>}
      {project && workspace.manages_portal && workspace.modules.includes("portal") && <StaffPortal workspace={workspace} projectId={project.id} />}
      {invoice && workspace.modules.includes("automation") && <details className="panel">
        <summary>Recurring sandbox billing</summary>
        <p className="my-2">Enable the scheduled sandbox invoice template in Automation Center to run this schedule.</p>
        <form className="grid gap-2 sm:grid-cols-2" onSubmit={submit("billing-schedule")}>
          <label>Recurring amount<input name="amount" required inputMode="decimal" className="control block" defaultValue={project?.billing_schedule?.amount} /></label>
          <label>Monthly issue day (1–28)<input type="number" name="day" required min={1} max={28} className="control block" defaultValue={project?.billing_schedule?.day} /></label>
          <label>Billing begins<input name="begins_on" required type="date" className="control block" defaultValue={project?.billing_schedule?.begins_on} /></label>
          <label>Billing ends<input name="ends_on" type="date" className="control block" defaultValue={project?.billing_schedule?.ends_on || ""} /></label>
          <label><input type="checkbox" name="enabled" defaultChecked={project?.billing_schedule?.enabled ?? true} /> Enable monthly schedule</label>
          <Button type="submit" disabled={mutation.isPending}>Save billing schedule</Button>
        </form>
      </details>}
      {project?.monthly_invoices.map((row) => <section key={row.id} className="panel space-y-2">
        <h2 className="font-semibold">Monthly sandbox invoice {row.number}</h2>
        <p>{row.recurring_on} · {row.currency} {row.amount} · Balance {row.currency} {row.balance}</p>
        {credits(row)}
        {Number(row.balance) > 0 && <form className="grid gap-2" onSubmit={submit("payment", {invoice_id: row.id})}>
          <Field name="reference" label="Monthly payment reference" maxLength={80} /><Field name="amount" label="Monthly payment amount" />
          <Button type="submit" disabled={mutation.isPending}>Record monthly sandbox payment</Button>
        </form>}
      </section>)}
      {invoice && <section className="panel space-y-3">
        <h2 className="font-semibold">Sandbox invoice {invoice.number}</h2>
        <p>{invoice.currency} {invoice.amount} · Balance {invoice.currency} {invoice.balance}</p>
        {invoice.due_on && <p>Due {invoice.due_on}</p>}
        {!!Number(invoice.pricing.tax) && <p>Tax included · {invoice.currency} {invoice.pricing.tax}</p>}
        {!!Number(invoice.pricing.discount) && <p>Discount applied · {invoice.currency} {invoice.pricing.discount}</p>}
        {credits(invoice)}
        {Number(invoice.balance) > 0 && <form className="grid gap-3" onSubmit={submit("payment")}>
          <Field name="reference" label="Payment reference" maxLength={80} />
          <Field name="amount" label="Payment amount" />
          <Button type="submit" disabled={mutation.isPending}>Record sandbox payment</Button>
        </form>}
      </section>}
    </>}
  </section>;
}

export function MyTasks({ workspace }: { workspace: Workspace }) {
  const path = `/workspaces/${workspace.id}/my-tasks/`;
  const tasks = useQuery({
    queryKey: ["agencyflow", workspace.id, "my-tasks"],
    queryFn: ({ signal }) => read<(Task & { project: string })[]>(path, signal),
  });
  const complete = useMutation({
    mutationFn: (id: string) => mutate<Identified>(`${path}${id}/complete/`, {}),
    onSuccess: () => { void tasks.refetch(); },
  });
  return <section className="space-y-4">
    <h1 className="text-3xl font-semibold tracking-tight">My Work</h1>
    {tasks.data && <p>{tasks.data.filter((task) => !task.completed_at).length} open · {tasks.data.filter((task) => task.overdue).length} overdue</p>}
    {tasks.isPending && <p role="status">Loading tasks…</p>}
    {tasks.isError && <Button onClick={() => void tasks.refetch()}>Reload tasks</Button>}
    {complete.isError && <p role="status">Could not complete the task. Reload and try again.</p>}
    {tasks.data?.length === 0 && <p>No tasks assigned.</p>}
    {tasks.data?.map((task) => <div key={task.id} className="panel flex flex-wrap items-center justify-between gap-2">
      <div><h2 className="font-semibold">{task.title}</h2><p>{task.project} · {task.completed_at ? "Complete" : task.overdue ? "Overdue" : "Assigned"}{task.due_on ? ` · Due ${task.due_on}` : ""}</p></div>
      {!task.completed_at && <Button disabled={complete.isPending} onClick={() => complete.mutate(task.id)}>Complete {task.title}</Button>}
    </div>)}
  </section>;
}
