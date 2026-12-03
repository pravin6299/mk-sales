import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useEffect, useRef } from "react";
import { read, type Workspace } from "./api";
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
type Profile = {title: string; summary: Record<string, ReactNode>;
  navigation: {section: SearchSection; id: string} | null;
  sections: {title: string; more: boolean; rows: ProfileRow[]}[]};

export function BusinessProfile({workspace, target, openProfile, openWorkflow}: {
  workspace: Workspace; target: string;
  openProfile: (kind: string, id: string) => void;
  openWorkflow: (section: SearchSection, id: string) => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  const path = `/workspaces/${workspace.id}`;
  const query = useQuery({queryKey: ["agencyflow", workspace.id, "profile", target],
    queryFn: ({signal}) => read<Profile>(`${path}/profiles/${target}/`, signal)});
  const data = query.data;
  useEffect(() => {heading.current?.focus();}, [data]);
  if (query.isPending) return <p role="status">Loading profile…</p>;
  if (!data) return <div role="alert">Could not open this profile. <Button onClick={() => void query.refetch()}>Retry</Button></div>;
  const navigation = data.navigation;
  return <section className="space-y-4">
    <h1 ref={heading} tabIndex={-1} className="text-3xl font-semibold tracking-tight">{data.title}</h1>
    <dl className="panel grid gap-3 sm:grid-cols-2">
      {Object.entries(data.summary).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{display(value, workspace.timezone)}</dd></div>)}
    </dl>
    {navigation && <Button onClick={() => openWorkflow(navigation.section, navigation.id)}>Open workflow</Button>}
    {data.sections.length === 0 && <p>No related records are available.</p>}
    {data.sections.map((group) => <details key={group.title} className="panel">
      <summary className="min-h-6 cursor-pointer font-semibold">{group.title} ({group.rows.length}{group.more && "+"})</summary>
      <ul className="mt-3 divide-y divide-slate-200">
        {group.rows.map((row) => <li key={row.id} className="break-words py-2">
          {row.destination === "file" ? <a className="underline" href={`/api/v1${path}/leads/${row.details.lead_id}/attachments/${row.id}/`}>{row.label}</a>
            : row.destination === "inbox" ? <Button className="h-auto min-h-10 whitespace-normal text-left" onClick={() => openWorkflow("inbox", row.id)}>{row.label}</Button>
            : row.destination ? <Button className="h-auto min-h-10 whitespace-normal text-left" onClick={() => openProfile(row.destination!, row.id)}>{row.label}</Button>
            : <span className="font-medium">{row.label}</span>}
          <dl className="grid gap-1 text-sm sm:grid-cols-2">{Object.entries(row.details).filter(([key]) => key !== "lead_id").map(([label, value]) =>
            <div key={label}><dt className="capitalize">{label.replaceAll("_", " ")}</dt><dd>{display(value, workspace.timezone)}</dd></div>)}</dl>
        </li>)}
      </ul>
      {group.more && <p>Showing the first 20 records.</p>}
    </details>)}
  </section>;
}
