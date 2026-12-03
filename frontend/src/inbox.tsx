import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { mutate, read, type Workspace } from "./api";
import { Button } from "./components/ui/button";

type Thread = {id: string; title: string; channel: string; unread: boolean};
type Detail = Thread & {
  customer: string | null; lead_id: string | null; project_id: string | null; assignee_id: number | null;
  messages: {id: string; text: string; kind: string; at: string; delivery: string | null}[];
};
type InboxData = {
  mock: boolean; manage: boolean; threads: Thread[]; thread: Detail | null;
  staff: {id: number; user__username: string}[]; leads: {id: string; name: string}[];
  projects: {id: string; title: string}[];
};

export function Inbox({workspace, initial = "", onNavigate}: {workspace: Workspace; initial?: string; onNavigate?: (id: string) => void}) {
  const [selected, updateSelected] = useState(initial);
  const setSelected = onNavigate ?? updateSelected;
  const [unread, setUnread] = useState(false);
  const root = `/workspaces/${workspace.id}/inbox/`;
  const query = useQuery({queryKey: ["agencyflow", workspace.id, "inbox", selected, unread],
    queryFn: ({signal}) => read<InboxData>(`${root}?${new URLSearchParams({thread: selected, unread: unread ? "1" : "0"})}`, signal)});
  const operation = useMutation({
    mutationFn: ({command, payload}: {command: string; payload: unknown}) => mutate<{id: string}>(`${root}${command}/`, payload),
    onSuccess: (row, request) => {
      if (request.command === "start") setSelected(row.id);
      void query.refetch();
    },
  });
  const data = query.data;
  const thread = data?.thread;
  function submit(command: string) {
    return (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const payload: Record<string, unknown> = {thread_id: selected, ...Object.fromEntries(new FormData(event.currentTarget))};
      if (command === "reply") payload.consent = payload.consent === "on";
      if (command === "assign") {
        payload.lead_id = payload.lead_id || null;
        payload.project_id = payload.project_id || null;
      }
      operation.mutate({command, payload});
    };
  }
  return <section className="space-y-4">
    <h1 className="text-3xl font-semibold tracking-tight">Inbox</h1>
    {query.isPending && <p role="status">Loading conversations…</p>}
    {(query.isError || operation.isError) && <p role="alert">The conversation update was unavailable. Check workspace access or the selected links.</p>}
    {data && <>
      <details className="panel"><summary>Record conversation</summary>
        <form className="mt-3 grid gap-2" onSubmit={submit("start")}>
          <label className="grid gap-1">Conversation title<input className="control" name="title" required maxLength={120} /></label>
          <label className="grid gap-1">Channel<select className="control" name="channel">
            <option value="manual">Manual</option>
            {data.mock && <><option value="email">Mock email</option><option value="whatsapp">Mock WhatsApp</option></>}
          </select></label>
          <label className="grid gap-1">Incoming message<textarea className="control" name="text" required maxLength={2000} /></label>
          <Button type="submit" disabled={operation.isPending}>Save conversation</Button>
        </form>
      </details>
      <div className="grid gap-4 lg:grid-cols-[minmax(200px,1fr)_minmax(0,2fr)]">
        <nav className="panel space-y-2" aria-label="Conversations">
          <label className="flex gap-2"><input type="checkbox" checked={unread} onChange={(event) => setUnread(event.target.checked)} /> Unread only</label>
          {data.threads.length === 0 && <p>No matching conversations.</p>}
          {data.threads.map((item) => <Button key={item.id} aria-pressed={item.id === selected} className="w-full justify-start"
            onClick={() => setSelected(item.id)}>{item.title} · {item.channel}{item.unread ? " · Unread" : ""}</Button>)}
        </nav>
        {thread && <article className="panel space-y-3">
          <h2 className="text-xl font-semibold">{thread.title}</h2>
          <p>{thread.channel} · {thread.customer || "No customer linked"}</p>
          <Button onClick={() => operation.mutate({command: "read", payload: {thread_id: thread.id}})} disabled={operation.isPending}>Mark conversation as read</Button>
          {data.manage && <details><summary>Assignment and links</summary><form className="grid gap-2" onSubmit={submit("assign")}>
            <label>Assignee<select className="control" name="assignee_id" defaultValue={thread.assignee_id || ""} required>
              <option value="">Select employee</option>{data.staff.map((row) => <option key={row.id} value={row.id}>{row.user__username}</option>)}
            </select></label>
            <label>Linked lead<select className="control" name="lead_id" defaultValue={thread.lead_id || ""}>
              <option value="">None</option>{data.leads.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
            </select></label>
            <label>Linked project<select className="control" name="project_id" defaultValue={thread.project_id || ""}>
              <option value="">None</option>{data.projects.map((row) => <option key={row.id} value={row.id}>{row.title}</option>)}
            </select></label>
            <Button type="submit" disabled={operation.isPending}>Save assignment and links</Button>
          </form></details>}
          <div className="space-y-2">
            {thread.messages.map((message) => <section key={message.id} className="rounded border border-slate-200 p-3">
              <strong>{message.kind === "note" ? "Internal note" : message.kind === "outbound" ? "Mock reply" : "Received"}</strong>
              <p className="whitespace-pre-wrap break-words">{message.text}</p>
              <small>{new Date(message.at).toLocaleString()}{message.delivery ? ` · ${message.delivery}` : ""}</small>
            </section>)}
          </div>
          <form className="grid gap-2" onSubmit={submit("note")}>
            <label className="grid gap-1">Internal note<textarea className="control" name="text" required maxLength={2000} /></label>
            <Button type="submit" disabled={operation.isPending}>Add internal note</Button>
          </form>
          {data.mock && ["whatsapp", "email"].includes(thread.channel) && <form className="grid gap-2" onSubmit={submit("reply")}>
            <label className="grid gap-1">Mock reply<textarea className="control" name="text" required maxLength={2000} /></label>
            <label><input type="checkbox" name="consent" required /> Confirm consent for this test delivery</label>
            <Button type="submit" disabled={operation.isPending}>Run mock delivery</Button>
          </form>}
          {(thread.lead_id || thread.project_id) && <form className="grid gap-2" onSubmit={submit("follow-up")}>
            <label>Follow-up date<input type="date" className="control" name="date" required /></label>
            <Button type="submit" disabled={operation.isPending}>Schedule lead follow-up</Button>
          </form>}
        </article>}
      </div>
    </>}
  </section>;
}
