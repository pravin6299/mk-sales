import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { mutate, read, type Workspace } from "./api";
import { Button } from "./components/ui/button";

type EditorData = {values: Record<string, string | number | null>; choices: Record<string, [string, string][]>;
  assignees: {id: number; name: string}[] | null};
type ClientData = {company: string; contact_email: string};

export function RecordEditor({workspace, action, id, close, saved}: {
  workspace: Workspace; action: string; id: string; close: () => void; saved: (archived: boolean) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const editingClient = action === "edit-client";
  const archive = action === "archive-lead";
  const base = `/workspaces/${workspace.id}/${editingClient ? "client" : "lead"}-editor/${id}/`;
  const {data, isError, isPending} = useQuery({
    queryKey: ["agencyflow", workspace.id, "record-editor", action, id],
    queryFn: ({signal}) => read<EditorData | ClientData>(base, signal),
    enabled: !archive,
  });
  const operation = useMutation({
    mutationFn: (body: Record<string, FormDataEntryValue>) => mutate(archive ? `${base}archive/` : base, body, archive ? "POST" : "PUT"),
    onSuccess: () => saved(archive),
  });
  useEffect(() => {
    const element = dialog.current;
    const opener = document.activeElement;
    element?.showModal();
    return () => {
      if (element?.open) element.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  const title = archive ? "Archive lead" : editingClient ? "Edit client" : "Edit inquiry";
  const lead = data && "values" in data ? data : null;
  const client = data && "company" in data ? data : null;
  function text(label: string, name: string, required = false, type = "text", maxLength = 120) {
    return <label className="grid gap-1">{label}<input className="control" type={type} name={name} required={required}
      maxLength={maxLength} defaultValue={String(lead?.values[name] ?? "")} /></label>;
  }
  return <dialog ref={dialog} aria-labelledby="record-editor-title" className="commercial-dialog" onCancel={(event) => {event.preventDefault(); close();}}>
    <h2 id="record-editor-title" className="text-xl font-semibold">{title}</h2>
    {!archive && isPending && <p role="status">Loading record…</p>}
    {isError && <p role="alert">This record cannot be edited.</p>}
    {(data || archive) && <form className="mt-4 grid gap-3 sm:grid-cols-2" onSubmit={(event) => {
      event.preventDefault();
      operation.mutate(Object.fromEntries(new FormData(event.currentTarget)));
    }}>
      {archive && <p className="sm:col-span-2">This removes the lead from active listings and keeps its audit history.</p>}
      {client && <>
        <label className="grid gap-1">Company name<input name="company" required maxLength={120} className="control" defaultValue={client.company} /></label>
        <label className="grid gap-1">Client email<input name="contact_email" type="email" className="control" defaultValue={client.contact_email} /></label>
      </>}
      {lead && <>
        {text("Lead name", "name", true)}{text("Phone", "phone", true, "tel", 40)}{text("Email", "email", false, "email", 254)}
        {text("Next follow-up", "follow_up", false, "date")}
        {(["source", "status"] as const).map((key) => <label className="grid gap-1 capitalize" key={key}>{key}
          <select className="control" name={key} defaultValue={String(lead.values[key] ?? "")}>{lead.choices[key].map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
        </label>)}
        {lead.assignees && <label className="grid gap-1">Assignee<select aria-label="Assignee" className="control" name="assignee" defaultValue={String(lead.values.assignee ?? "")}>
          <option value="">Unassigned</option>{lead.assignees.map((person) => <option key={person.id} value={person.id}>{person.name}</option>)}</select></label>}
        {text("Requirements", "interested_service")}
        <label className="grid gap-1 sm:col-span-2">Notes<textarea className="control min-h-24 py-2" name="notes" defaultValue={String(lead.values.notes ?? "")} /></label>
      </>}
      {operation.isError && <p role="alert" className="sm:col-span-2">Could not save the record. Check required fields, duplicate contacts and workspace access.</p>}
      <div className="flex gap-2 sm:col-span-2">
        <Button type="button" onClick={close}>Cancel</Button>
        <Button type="submit" variant="primary" disabled={operation.isPending}>{archive ? "Archive lead" : "Save changes"}</Button>
      </div>
    </form>}
    {!data && !archive && <Button className="mt-3" onClick={close}>Close</Button>}
  </dialog>;
}
