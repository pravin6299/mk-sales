import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { mutate, read, type Workspace } from "./api";
import { Button } from "./components/ui/button";

type Review = {
  id: string; version: number; title: string; shared_at: string; file: boolean; preview: boolean; closed: boolean;
  decision: { choice: string; comment: string; at: string } | null;
  comments: { text: string; from_client: boolean; created_at: string }[];
};
type Ticket = {id: string; subject: string; message: string; reply: string; resolved_at: string | null};

type Project = { id: string; title: string; client: string };
type ProjectDetail = {
  title: string; unread: number; client: string;
  progress: { completed: number; total: number };
  milestones: { id: string; title: string; due_on: string; completed: boolean }[];
  quote: { number: number; description: string; currency: string; amount: string; expires_on: string } | null;
  contracts: { title: string; summary: string; renewal_on: string | null }[];
  invoice: { number: string; currency: string; amount: string; balance: string; refunded: string; credits: {number: string; amount: string; cancellation: boolean}[];
    payments: { reference: string; amount: string; received_at: string }[] } | null;
  monthly_invoices: NonNullable<ProjectDetail["invoice"]>[];
  reviews: Review[];
  tickets: Ticket[];
};
type AdminData = {
  published: boolean; show_quote: boolean; show_billing: boolean;
  deliverables: { id: string; version: number; description: string }[];
  attachments: { id: string; filename: string }[];
  milestones: { id: string; title: string; completed: boolean }[];
  grants: { id: number; active: boolean; member__user__federatedidentity__verified_email: string | null }[];
  reviews: Review[];
  tickets: Ticket[];
};

function usePortalWrite<T>(path: string, refresh: () => void, success?: (data: T) => void) {
  return useMutation({
    mutationFn: ({ route, payload }: { route: string; payload: unknown }) => mutate<T>(`${path}${route}`, payload),
    onSuccess: (data) => { success?.(data); refresh(); },
  });
}

function CommentForm({ onSend, pending }: { onSend: (text: string) => void; pending: boolean }) {
  const [text, setText] = useState("");
  return <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); onSend(text); }}>
    <label className="grid grow gap-1">Comment <input required maxLength={1000} className="control" value={text} onChange={(event) => setText(event.target.value)} /></label>
    <Button type="submit" disabled={pending}>Post comment</Button>
  </form>;
}

export function ClientPortal({ workspace }: { workspace: Workspace }) {
  const root = `/workspaces/${workspace.id}/portal/`;
  const [selected, setSelected] = useState("");
  const [preview, setPreview] = useState("");
  const projects = useQuery({
    queryKey: ["agencyflow", workspace.id, "client-projects"],
    queryFn: ({ signal }) => read<{ projects: Project[] }>(root, signal),
  });
  const share = projects.data?.projects.find((item) => item.id === selected) ?? projects.data?.projects[0];
  const path = `${root}${share?.id}/`;
  const query = useQuery({
    queryKey: ["agencyflow", workspace.id, "client-project", share?.id],
    enabled: Boolean(share),
    queryFn: ({ signal }) => read<ProjectDetail>(path, signal),
  });
  const operation = usePortalWrite(path, () => { void query.refetch(); });
  const project = query.data;

  return <section className="space-y-4">
    <h1 className="text-3xl font-semibold tracking-tight">Client portal</h1>
    {projects.isPending && <p role="status">Loading shared projects…</p>}
    {(projects.isError || query.isError) && <p role="alert">This project is unavailable.</p>}
    {projects.data?.projects.length === 0 && <p>No projects have been shared with this account.</p>}
    {share && <div>
      <label htmlFor="shared-project" className="block">Shared project</label>
      <select id="shared-project" className="control" value={share.id} onChange={(event) => {setSelected(event.target.value); setPreview("");}}>
        {projects.data?.projects.map((item) => <option value={item.id} key={item.id}>{item.title}</option>)}
      </select>
    </div>}
    {project && <>
      <div className="panel space-y-2">
        <h2 className="text-xl font-semibold">{project.title}</h2>
        <p>{project.client} · {project.progress.total ? `${project.progress.completed} of ${project.progress.total} milestones complete` : "No milestones shared yet"}</p>
        {project.milestones.map((item) => <p key={item.id}>{item.title} · {item.due_on} · {item.completed ? "Complete" : "Upcoming"}</p>)}
        {project.unread > 0 && <Button disabled={operation.isPending} onClick={() => operation.mutate({route: "read/", payload: {}})}>
          Mark {project.unread} review {project.unread === 1 ? "notification" : "notifications"} as read
        </Button>}
      </div>
      {project.quote && <section className="panel">
        <h2 className="font-semibold">Quotation v{project.quote.number}</h2>
        <p>{project.quote.description} · {project.quote.currency} {project.quote.amount} · Expires {project.quote.expires_on}</p>
      </section>}
      {project.contracts.map((contract, index) => <section className="panel" key={index}>
        <h2 className="font-semibold">{contract.title}</h2>
        <p className="whitespace-pre-wrap">{contract.summary}</p>
        {contract.renewal_on && <p>Renews {contract.renewal_on}</p>}
      </section>)}
      <ClientTickets key={share?.id} path={path} rows={project.tickets} refresh={() => void query.refetch()} />
      <h2 className="text-xl font-semibold">Deliverables and activity</h2>
      {project.reviews.length === 0 && <p>No deliverables have been shared.</p>}
      {project.reviews.map((review, index) => <section className="panel space-y-3" key={review.id}>
        <h3 className="font-semibold">{review.title} · v{review.version}</h3>
        <p>Shared {new Date(review.shared_at).toLocaleString()}</p>
        {review.file && <div className="flex flex-wrap gap-2">
          <Button asChild><a href={`/api/v1${path}reviews/${review.id}/file/`}>Download file</a></Button>
          {review.preview && <Button onClick={() => setPreview(preview === review.id ? "" : review.id)}>{preview === review.id ? "Hide image preview" : "Image preview"}</Button>}
          {preview === review.id && <img className="max-h-96 max-w-full rounded-lg object-contain" alt={review.title}
                   src={`/api/v1${path}reviews/${review.id}/file/?preview=1`}
                   onError={() => setPreview("")} />}
        </div>}
        {review.decision ? <p>Client decision · {review.decision.choice} · {review.decision.comment}</p> :
          !review.closed && index === 0 && <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => {
            event.preventDefault();
            operation.mutate({ route: `reviews/${review.id}/decision/`, payload: Object.fromEntries(new FormData(event.currentTarget)) });
          }}>
            <label className="grid gap-1">Decision <select name="choice" className="control">
              <option value="approved">Approve</option><option value="revision">Request revision</option><option value="rejected">Reject</option>
            </select></label>
            <label className="grid grow gap-1">Decision notes <input className="control" name="comment" maxLength={1000} /></label>
            <Button type="submit" variant="primary" disabled={operation.isPending}>Submit decision</Button>
          </form>}
        {review.comments.map((comment, index) => <p key={index}>{comment.from_client ? "Client" : "Agency"} · {comment.text}</p>)}
        <CommentForm pending={operation.isPending} onSend={(text) => operation.mutate({route: `reviews/${review.id}/comments/`, payload: { text }})} />
      </section>)}
      {project.invoice && <section className="panel space-y-2">
        <h2 className="font-semibold">Sandbox invoice {project.invoice.number}</h2>
        <p>{project.invoice.currency} {project.invoice.amount} · Balance {project.invoice.balance}</p>
        {Number(project.invoice.refunded) > 0 && <p>Refunded {project.invoice.currency} {project.invoice.refunded}</p>}
        {project.invoice.credits.map((item) => <p key={item.number}>{item.number} · {item.cancellation ? "Cancelled" : "Credit"} · {item.amount}</p>)}
        {project.invoice.payments.map((payment) => <p key={payment.reference}>
          Payment {payment.reference} · {project.invoice?.currency} {payment.amount}
        </p>)}
      </section>}
      {project.monthly_invoices.map((row) => <section className="panel space-y-2" key={row.number}>
        <h2 className="font-semibold">Monthly sandbox invoice {row.number}</h2><p>{row.currency} {row.amount}</p>
        {Number(row.refunded) > 0 && <p>Refunded {row.currency} {row.refunded}</p>}
        {row.payments.map((payment) => <p key={payment.reference}>Payment {payment.reference} · {row.currency} {payment.amount}</p>)}
      </section>)}
      {operation.isError && <p role="alert">Could not save. The version may be closed or the notes may be missing.</p>}
    </>}
  </section>;
}

export function StaffPortal({ workspace, projectId }: { workspace: Workspace; projectId: string }) {
  const path = `/workspaces/${workspace.id}/portal-admin/${projectId}/`;
  const [invite, setInvite] = useState("");
  const [area, setArea] = useState("Access");
  const query = useQuery({
    queryKey: ["agencyflow", workspace.id, "portal-admin", projectId],
    queryFn: ({ signal }) => read<AdminData>(path, signal),
  });
  const action = usePortalWrite<{ path?: string }>(path, () => { void query.refetch(); }, (result) => {
    if (result?.path) setInvite(new URL(result.path, window.location.origin).href);
  });
  const data = query.data;
  function submit(route: string, transform?: (values: FormData) => unknown) {
    return (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const values = new FormData(event.currentTarget);
      action.mutate({ route: `${route}/`, payload: transform ? transform(values) : Object.fromEntries(values) });
    };
  }
  return <section className="panel">
    <h2 className="mb-3 font-semibold">Client sharing</h2>
    <nav className="record-sections" aria-label="Client sharing sections">
      {["Access", "Approvals", "Milestones & contracts", "Support"].map((name) =>
        <Button key={name} aria-pressed={area === name} onClick={() => setArea(name)}>{name}</Button>)}
    </nav>
    {query.isPending && <p role="status">Loading sharing controls…</p>}
    {query.isError && <p role="alert">Sharing controls unavailable.</p>}
    {data && <div className="mt-4 space-y-4">
      {area === "Support" && <section aria-label="Client support requests" className="space-y-3">
        <h3 className="font-semibold">Client support requests</h3>
        {data.tickets.length === 0 && <p>No support requests.</p>}
        {data.tickets.map((ticket) => <article key={ticket.id} className="rounded-md border border-slate-200 p-3">
          <TicketText ticket={ticket} />
          {!ticket.resolved_at && <form className="mt-2 grid gap-2" onSubmit={submit(`tickets/${ticket.id}`)}>
            <label className="grid gap-1">Reply to {ticket.subject}<textarea className="control" required maxLength={2000} name="reply" /></label>
            <Button type="submit" disabled={action.isPending}>Reply and resolve</Button>
          </form>}
        </article>)}
      </section>}
      {area === "Access" && <><form className="work-form grid gap-2" onSubmit={submit("publish", (values) => Object.fromEntries(
        ["published", "show_quote", "show_billing"].map((field) => [field, values.has(field)]),
      ))}>
        <label><input type="checkbox" name="published" defaultChecked={data.published} /> Publish project to invited clients</label>
        <label><input type="checkbox" name="show_quote" defaultChecked={data.show_quote} /> Share accepted quotation</label>
        <label><input type="checkbox" name="show_billing" defaultChecked={data.show_billing} /> Share sandbox invoice and payments</label>
        <Button type="submit" disabled={action.isPending}>Save sharing settings</Button>
      </form>
      <form className="grid gap-2" onSubmit={submit("invite")}>
        <label className="grid gap-1">Client invitation email<input className="control" required type="email" name="email" /></label>
        <Button type="submit" disabled={action.isPending}>Create client invitation link</Button>
      </form>
      {invite && <label className="grid gap-1">Private invitation link<input className="control" readOnly value={invite} /></label>}
      {data.grants.map((grant) => <div key={grant.id} className="flex flex-wrap items-center gap-2">
        <span>{grant.member__user__federatedidentity__verified_email || "Client member"} · {grant.active ? "Active" : "Revoked"}</span>
        {grant.active && <Button disabled={action.isPending} onClick={() => action.mutate({route: `revoke/${grant.id}/`, payload: {}})}>Revoke access</Button>}
      </div>)}</>}
      {area === "Approvals" && <>
      {data.deliverables.length > 0 && <form className="grid gap-2" onSubmit={submit("review", (values) => ({
        deliverable_id: values.get("deliverable_id"), attachment_id: values.get("attachment_id") || null,
      }))}>
        <label className="grid gap-1">Deliverable version<select className="control" name="deliverable_id">
          {data.deliverables.map((item) => <option value={item.id} key={item.id}>v{item.version} · {item.description}</option>)}
        </select></label>
        <label className="grid gap-1">Preview file<select className="control" name="attachment_id">
          <option value="">No file</option>{data.attachments.map((item) => <option value={item.id} key={item.id}>{item.filename}</option>)}
        </select></label>
        <Button type="submit" disabled={action.isPending}>Share for client review</Button>
      </form>}
      {data.reviews.map((review) => <section key={review.id} className="space-y-2">
        <h3 className="font-semibold">{review.title} · {review.decision?.choice || "Awaiting client"}</h3>
        {review.decision?.comment && <p>{review.decision.comment}</p>}
        {review.comments.map((comment, index) => <p key={index}>{comment.from_client ? "Client" : "Agency"} · {comment.text}</p>)}
        <CommentForm pending={action.isPending} onSend={(text) => action.mutate({route: `comment/${review.id}/`, payload: { text }})} />
      </section>)}</>}
      {area === "Milestones & contracts" && <>
      <form className="work-form grid gap-2" onSubmit={submit("milestone")}>
        <label className="grid gap-1">Milestone name<input className="control" name="title" required maxLength={120} /></label>
        <label className="grid gap-1">Milestone due date<input className="control" name="due_on" type="date" required /></label>
        <Button type="submit" disabled={action.isPending}>Add shared milestone</Button>
      </form>
      {data.milestones.map((item) => <div key={item.id} className="flex flex-wrap items-center gap-2">
        <span>{item.title} · {item.completed ? "Complete" : "Upcoming"}</span>
        {!item.completed && <Button disabled={action.isPending} onClick={() => action.mutate({route: `complete/${item.id}/`, payload: {}})}>Complete milestone</Button>}
      </div>)}
      <form className="grid gap-2" onSubmit={submit("contract", (values) => ({
        title: values.get("title"), summary: values.get("summary"), renewal_on: values.get("renewal_on") || null,
      }))}>
        <label className="grid gap-1">Contract title<input className="control" name="title" required maxLength={120} /></label>
        <label className="grid gap-1">Contract summary<textarea className="control" name="summary" required maxLength={2000} /></label>
        <label className="grid gap-1">Renewal date<input className="control" name="renewal_on" type="date" /></label>
        <Button type="submit" disabled={action.isPending}>Share contract summary</Button>
      </form>
      </>}
      {action.isError && <p role="alert">Could not save the sharing update.</p>}
      {action.isSuccess && <p role="status">Sharing updated.</p>}
    </div>}
  </section>;
}


function TicketText({ticket}: {ticket: Ticket}) {
  return <>
    <p className="break-words font-medium">{ticket.subject} · {ticket.resolved_at ? "Resolved" : "Open"}</p>
    <p className="whitespace-pre-wrap break-words">{ticket.message}</p>
    {ticket.reply && <p className="whitespace-pre-wrap break-words">Agency reply · {ticket.reply}</p>}
  </>;
}

function ClientTickets({path, rows, refresh}: {path: string; rows: Ticket[]; refresh: () => void}) {
  const [draft, setDraft] = useState({subject: "", message: "", reference: ""});
  const action = usePortalWrite(path, refresh, () => setDraft({subject: "", message: "", reference: ""}));
  return <details className="panel space-y-3">
    <summary className="cursor-pointer font-semibold">Support requests</summary>
    {rows.length === 0 && <p>No support requests.</p>}
    {rows.map((ticket) => <article key={ticket.id} className="rounded-md border border-slate-200 p-3"><TicketText ticket={ticket} /></article>)}
    <form className="grid gap-2" onSubmit={(event) => {
      event.preventDefault();
      const reference = draft.reference || crypto.randomUUID();
      setDraft({...draft, reference});
      action.mutate({route: "tickets/", payload: {...draft, reference}});
    }}>
      <label className="grid gap-1">Support subject<input className="control" required maxLength={120} value={draft.subject}
        onChange={(event) => setDraft({...draft, subject: event.target.value, reference: ""})} /></label>
      <label className="grid gap-1">Support message<textarea className="control" required maxLength={2000} value={draft.message}
        onChange={(event) => setDraft({...draft, message: event.target.value, reference: ""})} /></label>
      <Button type="submit" disabled={action.isPending}>Send support request</Button>
    </form>
    {action.isError && <p role="alert">Could not send the request. Check your project access and try again.</p>}
    {action.isSuccess && <p role="status">Support request sent.</p>}
  </details>;
}
