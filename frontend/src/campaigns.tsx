import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";

import { mutate, read, uploadPrivateFile, type Workspace } from "./api";
import { Button } from "./components/ui/button";

type Named = { id: string; title: string };
type Staff = { id: number; user__username: string };
type Catalog = { campaigns: Named[]; projects: Named[]; staff: Staff[] };
type Entry = Named & { channel: string; deadline: string; status: string };
type Version = { id: string; number: number; file: string; filename: string; note: string };
type Detail = Named & {
  client: string; project: string; kind: string; objective: string; currency: string; budget: string;
  starts_on: string; ends_on: string; lead_id: string; content: Entry[];
  assets: (Named & { tags: string[]; versions: Version[] })[];
  files: { id: string; filename: string }[];
  uploads: { id: string; filename: string; scan_state: string }[];
  deliverables: { id: string; version: number; description: string }[];
  metrics: { id: string; metric: string; value: string; observed_on: string }[];
};

function Field({ name, label, type = "text" }: {name: string; label: string; type?: string}) {
  return <label className="grid gap-1">{label}<input className="control" required name={name} type={type} /></label>;
}

function Select({ label, name, children, required = true }: { label: string; name: string; children: ReactNode; required?: boolean }) {
  return <label className="grid gap-1">{label}<select className="control" name={name} required={required}>{children}</select></label>;
}

function staffOptions(staff: Staff[]) {
  return staff.map((user) => <option value={user.id} key={user.id}>{user.user__username}</option>);
}

function dateKey(value: Date) {
  const iso = new Date(value.getTime() - value.getTimezoneOffset() * 60000).toISOString();
  return iso.slice(0, 10);
}

function calendarDays(mode: "month" | "week" | "list", anchor: string) {
  if (mode === "list" || !anchor) return [];
  const start = new Date(`${anchor}T12:00:00`);
  if (Number.isNaN(start.getTime())) return [];
  if (mode === "month") start.setDate(1);
  else start.setDate(start.getDate() - (start.getDay() + 6) % 7);
  const days = mode === "week" ? 7 : new Date(start.getFullYear(), start.getMonth() + 1, 0).getDate();
  return Array.from({ length: days }, (_, index) => {
    const day = new Date(start);
    day.setDate(start.getDate() + index);
    return dateKey(day);
  });
}

export function Campaigns({workspace, initial = "", onNavigate}: {workspace: Workspace; initial?: string; onNavigate?: (id: string) => void}) {
  const [selected, updateSelected] = useState(initial);
  const setSelected = onNavigate ?? updateSelected;
  const [view, setView] = useState<"month" | "week" | "list">("list");
  const [anchor, setAnchor] = useState(dateKey(new Date()));
  const [search, setSearch] = useState("");
  const [tag, setTag] = useState("");
  const root = `/workspaces/${workspace.id}/campaigns/`;
  const days = calendarDays(view, anchor);
  const filter = new URLSearchParams({ q: search, tag });
  if (days.length) { filter.set("from", days[0]); filter.set("to", days[days.length - 1]); }
  const catalog = useQuery({ queryKey: ["agencyflow", workspace.id, "campaigns"], queryFn: ({signal}) => read<Catalog>(root, signal) });
  const query = useQuery({ queryKey: ["agencyflow", workspace.id, "campaign", selected, filter.toString()],
    enabled: !!selected, queryFn: ({signal}) => read<Detail>(`${root}${selected}/?${filter}`, signal) });
  const operation = useMutation({
    mutationFn: ({path, data}: {path: string; data: unknown}) => mutate<{ id: string }>(path, data),
    onSuccess: (result, args) => {
      if (args.path === root) { setSelected(result.id); void catalog.refetch(); }
      else void query.refetch();
    },
  });
  const detail = query.data;
  const upload = useMutation({
    mutationFn: (file: File) => uploadPrivateFile(`/workspaces/${workspace.id}/leads/${detail?.lead_id}/attachments/`, file),
    onSuccess: () => { void query.refetch(); },
  });
  const staff = catalog.data?.staff ?? [];

  function submit(route: string, convert?: (fields: Record<string, FormDataEntryValue>) => unknown) {
    return (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const fields = Object.fromEntries(new FormData(event.currentTarget));
      operation.mutate({path: route ? `${root}${selected}/${route}/` : root, data: convert ? convert(fields) : fields});
    };
  }

  const entry = (row: Entry) => <div key={row.id} className="rounded-lg border border-slate-200 p-2">
    <strong>{row.title}</strong><p>{row.channel} · {row.status}</p>
    {row.status === "planned" && !!detail?.assets.some((asset) => asset.versions.length) &&
      <form className="grid gap-2" onSubmit={submit("advance", (fields) => ({
        item_id: row.id, action: "review", version_id: fields.version_id, deliverable_id: fields.deliverable_id || null,
      }))}>
        <Select label="Creative version" name="version_id">{detail.assets.flatMap((asset) => asset.versions.map((version) =>
          <option key={version.id} value={version.id}>{asset.title} · v{version.number}</option>))}</Select>
        <Select label="Required client review" name="deliverable_id" required={false}>
          <option value="">Internal review only</option>
          {detail.deliverables.map((item) => <option key={item.id} value={item.id}>v{item.version} · {item.description}</option>)}
        </Select>
        <Button type="submit" disabled={operation.isPending}>Start internal review</Button>
      </form>}
    {row.status === "review" && <Button disabled={operation.isPending} onClick={() => operation.mutate({
      path: `${root}${selected}/advance/`, data: {item_id: row.id, action: "approve"},
    })}>Approve internally</Button>}
    {row.status === "approved" && <Button disabled={operation.isPending} onClick={() => operation.mutate({
      path: `${root}${selected}/advance/`, data: {item_id: row.id, action: "publish"},
    })}>Record publication</Button>}
  </div>;

  return <section className="space-y-4">
    <h1 className="text-3xl font-semibold tracking-tight">Campaigns and content</h1>
    {(catalog.isPending || query.isFetching) && <p role="status">Loading campaign data…</p>}
    {(catalog.isError || query.isError || operation.isError) && <p role="alert">Campaign action unavailable. Check the selected dates, files, and approval state.</p>}
    {catalog.data && <>
      <label htmlFor="active-campaign" className="block">Campaign</label>
      <select id="active-campaign" className="control" value={selected} onChange={(event) => setSelected(event.target.value)}>
        <option value="">Select a campaign</option>{catalog.data.campaigns.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
      </select>
      {catalog.data.projects.length > 0 && <details className="panel" open={selected ? undefined : true}><summary>Create campaign</summary>
        <form className="mt-3 grid gap-2 sm:grid-cols-2" onSubmit={submit("")}>
          <Field label="Campaign title" name="title" /><Field label="Campaign objective" name="objective" />
          <label className="grid gap-1">Campaign type<input required className="control" name="kind" list="campaign-types" />
            <datalist id="campaign-types">{["Digital marketing", "Social media", "Branding", "Print advertising", "Outdoor advertising"].map((kind) => <option key={kind} value={kind} />)}</datalist>
          </label>
          <Select label="Linked project" name="project_id">{catalog.data.projects.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</Select>
          <Select label="Campaign manager" name="manager_id">{staffOptions(staff)}</Select>
          <Field label="Estimated budget" name="budget" /><Field label="Start date" name="starts_on" type="date" />
          <Field label="End date" name="ends_on" type="date" /><Button type="submit" disabled={operation.isPending}>Save campaign</Button>
        </form>
      </details>}
    </>}
    {detail && <>
      <header className="panel"><h2 className="text-xl font-semibold">{detail.title}</h2>
        <p>{detail.kind} · {detail.client} · {detail.project}</p><p>{detail.objective}</p>
        <p>{detail.starts_on} to {detail.ends_on} · Budget {detail.currency} {detail.budget}</p>
      </header>
      <details className="panel"><summary>Plan content</summary>
        <form className="mt-3 grid gap-2 sm:grid-cols-2" onSubmit={submit("content", (fields) => ({
          ...fields, deadline: new Date(String(fields.deadline)).toISOString(),
        }))}>
          <Field label="Content title" name="title" /><Field label="Channel" name="channel" />
          <Field label="Deadline (device time)" name="deadline" type="datetime-local" />
          <Select label="Content assignee" name="assignee_id">{staffOptions(staff)}</Select>
          <Button type="submit" disabled={operation.isPending}>Add content</Button>
        </form>
      </details>
      <section className="panel space-y-3">
        <h2 className="font-semibold">Content calendar</h2>
        <div className="flex flex-wrap gap-2">
          {(["month", "week", "list"] as const).map((mode) => <Button key={mode} aria-pressed={view === mode}
            onClick={() => setView(mode)}>{mode}</Button>)}
          {view !== "list" && <label>Calendar date <input className="control" type="date" value={anchor} onChange={(event) => setAnchor(event.target.value)} /></label>}
        </div>
        {view === "list" ? (detail.content.length ? detail.content.map(entry) : <p>No content scheduled.</p>) :
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{days.map((day) => <div key={day} className="rounded border border-slate-200 p-2">
            <strong>{day}</strong>{detail.content.filter((row) => row.deadline.startsWith(day)).map(entry)}
          </div>)}</div>}
      </section>
      <section className="panel space-y-3">
        <h2 className="font-semibold">Creative library</h2>
        <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => {
          event.preventDefault();
          const file = new FormData(event.currentTarget).get("creative");
          if (file instanceof File && file.size) upload.mutate(file);
        }}>
          <label className="grid gap-1">Private creative file<input type="file" name="creative" accept="application/pdf,image/png,image/jpeg" required /></label>
          <Button type="submit" disabled={upload.isPending}>Upload for scanning</Button>
        </form>
        {upload.isError && <p role="alert">Upload failed. Choose a PDF, PNG or JPEG up to 8 MB.</p>}
        {detail.uploads.length > 0 && <details><summary>File scan status</summary>
          {detail.uploads.map((file) => <p key={file.id}>{file.filename} · {file.scan_state}</p>)}
          <Button onClick={() => void query.refetch()}>Refresh file status</Button>
        </details>}
        <div className="flex flex-wrap gap-2">
          <label>Search creative assets <input className="control" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
          <label>Filter by tag <input className="control" value={tag} onChange={(event) => setTag(event.target.value)} /></label>
        </div>
        <details><summary>Add asset</summary><form className="grid gap-2" onSubmit={submit("asset", (fields) => ({
          title: fields.title, tags: String(fields.tags).split(",").map((value) => value.trim()).filter(Boolean),
        }))}>
          <Field label="Asset title" name="title" /><label>Tags separated by commas <input className="control" name="tags" /></label>
          <Button type="submit" disabled={operation.isPending}>Create asset</Button>
        </form></details>
        {detail.assets.map((asset) => <section className="space-y-2 rounded border border-slate-200 p-3" key={asset.id}>
          <h3 className="font-semibold">{asset.title}</h3><p>{asset.tags.join(", ")}</p>
          {asset.versions.map((version) => <p key={version.id}>
            <a className="underline" href={`/api/v1/workspaces/${workspace.id}/leads/${detail.lead_id}/attachments/${version.file}/`}>v{version.number} · {version.filename}</a> {version.note}
          </p>)}
          {detail.files.length ? <form className="grid gap-2" onSubmit={submit("version", (fields) => ({...fields, asset_id: asset.id}))}>
            <Select label="Scanned project file" name="file_id">{detail.files.map((file) => <option key={file.id} value={file.id}>{file.filename}</option>)}</Select>
            <label>Revision note <input className="control" name="revision_note" /></label>
            <Button type="submit" disabled={operation.isPending}>Add asset version</Button>
          </form> : <p>Upload a file and wait for a clean scan before adding a version.</p>}
        </section>)}
      </section>
      <section className="panel space-y-3">
        <h2 className="font-semibold">Campaign performance</h2>
        {detail.metrics.map((row) => <p key={row.id}>{row.observed_on} · {row.metric} · {row.value}</p>)}
        <details><summary>Record a metric</summary><form className="grid gap-2" onSubmit={submit("metric")}>
          <Field label="Metric name" name="metric" /><Field label="Observation date" name="observed_on" type="date" />
          <Field label="Measured value" name="value" /><Button type="submit" disabled={operation.isPending}>Save metric</Button>
        </form></details>
      </section>
    </>}
  </section>;
}
