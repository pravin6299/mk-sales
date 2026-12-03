import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { read, type Workspace } from "./api";
import { RecordEditor } from "./record-editor";
import { Button } from "./components/ui/button";
import type { SearchSection } from "./search";

function display(value: ReactNode, timezone: string) {
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}T/.test(value)) {
    return new Intl.DateTimeFormat(undefined, {dateStyle: "medium", timeStyle: "short", timeZone: timezone})
      .format(new Date(value));
  }
  return value === null || value === undefined || value === "" ? "—" : value;
}

type ProfileRow = {id: string; label: string; destination: string | null; details: Record<string, ReactNode>};
type ProfileGroup = {title: string; page: number; more: boolean; rows: ProfileRow[]};
type Profile = {title: string; summary: Record<string, ReactNode>;
  navigation: {section: SearchSection; id: string; label?: string} | null;
  actions?: string[]; sections: ProfileGroup[]};

const groupName = (title: string) => {
  if (/timeline|activity|conversation|follow-up|support/i.test(title)) return "Activity";
  if (/invoice|payment|bill|cost/i.test(title)) return "Finance";
  if (/document|file|asset/i.test(title)) return "Documents";
  return "Work";
};

export function BusinessProfile({workspace, target, openProfile, openWorkflow, onArchive}: {
  workspace: Workspace; target: string;
  onArchive?: () => void;
  openProfile: (kind: string, id: string) => void;
  openWorkflow: (section: SearchSection, id: string) => void;
}) {
  const [tab, setTab] = useState("Overview");
  const [editor, setEditor] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const path = `/workspaces/${workspace.id}`;
  const query = useQuery({queryKey: ["agencyflow", workspace.id, "profile", target],
    queryFn: ({signal}) => read<Profile>(`${path}/profiles/${target}/`, signal)});
  const data = query.data;
  useEffect(() => {heading.current?.focus();}, [data]);
  if (query.isPending) return <p role="status">Loading profile…</p>;
  if (!data) return <div role="alert">Could not open this profile. <Button onClick={() => void query.refetch()}>Retry</Button></div>;
  const navigation = data.navigation;
  const tabs = ["Overview", "Work", "Finance", "Activity", "Documents"].filter((name) =>
    name === "Overview" || data.sections.some((section) => groupName(section.title) === name));
  const featured = ["Projects", "Client approvals", "Open tasks", "Campaigns", "Quotations"];
  const shown = tab === "Overview"
    ? data.sections.filter((item) => featured.includes(item.title)).slice(0, 3)
    : data.sections.filter((item) => groupName(item.title) === tab);
  return <section className="space-y-4">
    <header className="page-heading">
      <div><h1 ref={heading} tabIndex={-1}>{data.title}</h1>
        {data.summary.Status && <p><span className="status-pill">{data.summary.Status}</span></p>}</div>
      <div className="flex flex-wrap gap-2">
        {navigation && <Button variant="primary" onClick={() => openWorkflow(navigation.section, navigation.id)}>{navigation.label ?? "Open workflow"}</Button>}
        {data.actions?.map((action) => <Button key={action} onClick={() => setEditor(action)}>
          {action === "edit-lead" ? "Edit inquiry" : action === "edit-client" ? "Edit client" : "Archive"}
        </Button>)}
      </div>
    </header>
    <nav className="record-sections" aria-label="Record sections">
      {tabs.map((name) => <Button key={name} aria-pressed={tab === name} onClick={() => setTab(name)}>{name}</Button>)}
    </nav>
    {tab === "Overview" && <dl className="panel grid gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">
      {Object.entries(data.summary).map(([label, value]) => <div key={label}><dt className="text-sm text-slate-600">{label}</dt><dd className="break-words whitespace-pre-wrap">{display(value, workspace.timezone)}</dd></div>)}
    </dl>}
    {shown.map((group) => <ProfileSection key={`${workspace.id}:${target}:${group.title}`}
      initial={group} workspace={workspace} target={target} openProfile={openProfile} openWorkflow={openWorkflow} compact={tab === "Overview"} />)}
    {tab !== "Overview" && !shown.length && <p>No records in this section.</p>}
    {editor && <RecordEditor workspace={workspace} action={editor} id={target.split("/")[1]} close={() => setEditor("")}
      saved={(archived) => {setEditor(""); if (archived) onArchive?.(); else void query.refetch();}} />}
  </section>;
}

function ProfileSection({initial, workspace, target, openProfile, openWorkflow, compact}: {
  compact: boolean; initial: ProfileGroup; workspace: Workspace; target: string;
  openProfile: (kind: string, id: string) => void;
  openWorkflow: (section: SearchSection, id: string) => void;
}) {
  const [page, setPage] = useState(1);
  const path = `/workspaces/${workspace.id}`;
  const query = useQuery<ProfileGroup>({
    queryKey: ["agencyflow", workspace.id, "profile", target, initial.title, page],
    enabled: page > 1,
    placeholderData: (previous) => previous,
    queryFn: async ({signal}) => {
      const result = await read<Profile>(`${path}/profiles/${target}/?section=${encodeURIComponent(initial.title)}&page=${page}`, signal);
      return result.sections[0];
    },
  });
  const group = page === 1 ? initial : query.data ?? initial;
  return <section className="panel">
      <h2 className="font-semibold">{group.title}{!compact && ` (${group.rows.length}${group.more ? "+" : ""})`}</h2>
      <ul className="mt-3 divide-y divide-slate-200">
        {(compact ? group.rows.slice(0, 3) : group.rows).map((row) => <li key={row.id} className="break-words py-2">
          {row.destination === "file" ? <a className="underline" href={`/api/v1${path}/leads/${row.details.lead_id}/attachments/${row.id}/`}>{row.label}</a>
            : row.destination === "inbox" ? <Button className="h-auto min-h-10 whitespace-normal text-left" onClick={() => openWorkflow("inbox", row.id)}>{row.label}</Button>
            : row.destination ? <Button className="h-auto min-h-10 whitespace-normal text-left" onClick={() => openProfile(row.destination!, row.id)}>{row.label}</Button>
            : <span className="font-medium">{row.label}</span>}
          <dl className="grid gap-1 text-sm sm:grid-cols-2">{Object.entries(row.details).filter(([key]) => key !== "lead_id").map(([label, value]) =>
            <div key={label}><dt className="capitalize">{label.replaceAll("_", " ")}</dt><dd>{display(value, workspace.timezone)}</dd></div>)}</dl>
        </li>)}
      </ul>
      {group.rows.length === 0 && <p>No records on this page.</p>}
      {query.isError && <p role="alert">Could not load this page. <Button onClick={() => void query.refetch()}>Retry</Button></p>}
      {query.isPending && page > 1 && <p role="status">Loading records…</p>}
      {!compact && (page > 1 || group.more) && <div className="mt-3 flex flex-wrap items-center gap-2" aria-label={`${group.title} pagination`}>
        <Button disabled={page === 1 || query.isFetching} onClick={() => setPage(page - 1)}>Previous</Button>
        <span role="status">Page {group.page}</span>
        <Button disabled={!group.more || query.isFetching} onClick={() => setPage(page + 1)}>Next</Button>
      </div>}
  </section>;
}
