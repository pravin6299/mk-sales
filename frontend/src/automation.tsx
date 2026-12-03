import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useEffect, useRef, useState } from "react";

import { mutate, read, type Workspace } from "./api";
import { Button } from "./components/ui/button";

const VisualWorkflow = lazy(() => import("./visual-workflow").then((module) => ({default: module.VisualWorkflow})));

type Rule = {
  id: string;
  name: string;
  enabled: boolean;
  visual: boolean;
  version: number;
  action: string;
  condition: { equals?: string };
  parameters: { assignee?: number; title?: string };
  delay_seconds: number;
};
type Template = { action: string; label: string; trigger: string; when: string; fields: { source?: string[] } };
type Run = { id: string; rule: string; status: string; error: string; attempts: number; approval_prompt?: string | null };
function templateGroup(template: Template) {
  const action = template.action;
  if (action.startsWith("lead.")) return "Lead assignment and follow-up";
  if (action.startsWith("invoice.")) return "Invoices and payment reminders";
  if (action.startsWith("portal.review")) return "Client approvals";
  if (action.startsWith("deal.") || action.startsWith("task.")) return "Projects and tasks";
  if (action.includes("renew")) return "Contract renewal";
  return "Operational notifications";
}
type Step = { attempt: number; outcome: string; code: string };
type Center = {
  workspace_paused: boolean;
  rules: Rule[];
  templates: Template[];
  executions: Run[];
  assignees: { id: number; label: string }[];
  integrations: { name: string; status: string }[];
};

export function AutomationCenter({ workspace }: { workspace: Workspace }) {
  const cache = useQueryClient();
  const key = ["agencyflow", workspace.id, "automations"];
  const path = `/workspaces/${workspace.id}/automations/`;
  const query = useQuery({ queryKey: key, queryFn: ({ signal }) => read<Center>(path, signal) });
  const [showVisual, setShowVisual] = useState(false);
  const [configuring, setConfiguring] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const [delayUnit, setDelayUnit] = useState(60);
  useEffect(() => {
    const current = dialog.current;
    if (configuring && current && !current.open) current.showModal();
    else if (!configuring && current?.open) current.close();
  }, [configuring]);
  const [inspected, setInspected] = useState<string>();
  const history = useQuery({
    queryKey: [...key, inspected],
    enabled: Boolean(inspected),
    queryFn: ({ signal }) => read<{ steps: Step[] }>(`${path}executions/${inspected}/`, signal),
  });
  const [editing, setEditing] = useState<string>();
  const [name, setName] = useState("");
  const [action, setAction] = useState("lead.assign");
  const [taskTitle, setTaskTitle] = useState("");
  const [assignee, setAssignee] = useState("");
  const [source, setSource] = useState("");
  const [sample, setSample] = useState("");
  const [delay, setDelay] = useState(0);
  const [message, setMessage] = useState("");
  const template = query.data?.templates.find((item) => item.action === action);
  const valid = Boolean(name.trim() && template && (action !== "lead.assign" || assignee) && (action !== "deal.won.task" || taskTitle.trim()));
  const rule = {
    name, action, delay_seconds: delay,
    condition: source ? { field: "source", equals: source } : {},
    parameters: action === "lead.assign" ? { assignee: Number(assignee) } : action === "deal.won.task" ? {title: taskTitle} : {},
  };
  const operation = useMutation({
    mutationFn: async ({ address, payload, method }: { address: string; payload: unknown; method?: string }) =>
      mutate<{ matches?: boolean }>(address, payload, method),
    onSuccess: (result) => {
      setMessage(result?.matches === undefined ? "Automation updated." : result.matches ? "Sample matches the rule." : "Sample does not match.");
      void cache.invalidateQueries({ queryKey: key });
    },
    onError: () => setMessage("The request failed. Check your inputs and workspace access."),
  });

  function selectRule(row: Rule) {
    setEditing(row.id);
    setName(row.name);
    setAction(row.action);
    setSource(row.condition.equals ?? "");
    setAssignee(String(row.parameters.assignee ?? ""));
    setTaskTitle(row.parameters.title ?? "");
    setDelay(row.delay_seconds);
    setDelayUnit([86400, 3600, 60, 1].find((unit) => row.delay_seconds % unit === 0 && row.delay_seconds > 0) ?? 60);
    setConfiguring(true);
    setMessage("");
  }

  return (
    <section aria-labelledby="automation-title" className="space-y-5">
      <h1 id="automation-title" className="text-3xl font-semibold tracking-tight">Automation Center</h1>
      {query.isPending && <p role="status">Loading automations…</p>}
      {query.isError && <Button onClick={() => void query.refetch()}>Retry loading automations</Button>}
      {query.data && <>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span>{query.data.workspace_paused ? "All workspace automations paused" : "Workspace automations available"}</span>
          <Button disabled={operation.isPending} onClick={() => {
            if (!query.data?.workspace_paused && !window.confirm("Pause all automation and cancel pending executions?")) return;
            operation.mutate({address: `${path}pause/`, payload: {paused: !query.data?.workspace_paused}});
          }}>{query.data.workspace_paused ? "Resume future automations" : "Emergency pause"}</Button>
        </div>
        {workspace.modules.includes("visual_automation") && <Button onClick={() => setShowVisual(!showVisual)}>
          {showVisual ? "Simple template editor" : "Open visual editor"}
        </Button>}
        {showVisual && workspace.modules.includes("visual_automation") && <Suspense fallback={<p role="status">Loading visual editor…</p>}><VisualWorkflow workspace={workspace}
          templates={query.data.templates} assignees={query.data.assignees}
          onPublished={() => { void query.refetch(); }} /></Suspense>}
        {!showVisual && <section className="space-y-3" aria-label="Available templates">
          <h2 className="text-lg font-semibold">Business templates</h2>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {query.data.templates.map((item) => {
              const rules = query.data.rules.filter((entry) => entry.action === item.action);
              return <article key={item.action} className="panel flex flex-col gap-2">
                <p className="text-xs font-medium text-slate-600">{templateGroup(item)}</p>
                <h3 className="font-semibold">{item.label}</h3>
                <p className="text-sm text-slate-600">{item.when}</p>
                <p className="text-sm">{rules.some((entry) => entry.enabled) ? "Active rule exists" : "No active rule"}</p>
                <Button className="mt-auto self-start" onClick={() => {
                  setEditing(undefined); setAction(item.action); setName(item.label); setAssignee(""); setTaskTitle("");
                  setSource(""); setSample(""); setMessage(""); setDelayUnit(60);
                  setDelay(["lead.followup.escalate", "portal.review.escalate"].includes(item.action) ? 86400 : 0);
                  setConfiguring(true);
                }}>Configure {item.label}</Button>
              </article>;
            })}
          </div>
        </section>}
        {!showVisual && <dialog ref={dialog} className="commercial-dialog" aria-labelledby="configure-automation" onCancel={(event) => {
          event.preventDefault(); setConfiguring(false);
        }}><form className="grid gap-4" onSubmit={(event) => {
          event.preventDefault();
          operation.mutate({ address: editing ? `${path}${editing}/` : path, payload: rule, method: editing ? "PUT" : "POST" });
        }}>
          <h2 id="configure-automation" className="text-xl font-semibold">{editing ? "Edit automation" : "Configure template"}</h2>
          <label className="grid gap-1">Name<input className="control" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} /></label>
          <p>{template?.when}</p>
          {template?.fields.source && <label className="grid gap-1">If lead source is
            <select className="control" value={source} onChange={(e) => setSource(e.target.value)}>
              <option value="">Any source</option>{template?.fields.source?.map((value) => <option key={value}>{value}</option>)}
            </select>
          </label>}
          <div className="grid gap-1"><label htmlFor="automation-action">Then</label>
            <select id="automation-action" className="control" value={action} onChange={(e) => { setAction(e.target.value); setSource(""); setSample(""); setDelay(["lead.followup.escalate", "portal.review.escalate"].includes(e.target.value) ? 86400 : 0); }}>
              {[...new Set(query.data.templates.map(templateGroup))].map((group) =>
                <optgroup key={group} label={group}>{query.data.templates.filter((item) => templateGroup(item) === group)
                  .map((item) => <option key={item.action} value={item.action}>{item.label}</option>)}</optgroup>)}
            </select>
          </div>
          {action === "lead.assign" && <div className="grid gap-1"><label htmlFor="automation-assignee">Assignee</label>
            <select id="automation-assignee" required className="control" value={assignee} onChange={(e) => setAssignee(e.target.value)}>
              <option value="">Select an assignee</option>{query.data.assignees.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
            </select>
          </div>}
          {action === "deal.won.task" && <label className="grid gap-1">Generated task title<input className="control" required maxLength={120} value={taskTitle} onChange={(event) => setTaskTitle(event.target.value)} /></label>}
          <div className="grid grid-cols-2 gap-2">
            <label className="grid gap-1">Delay<input className="control" type="number" min={0} max={604800 / delayUnit} step="any"
              value={delay / delayUnit} onChange={(event) => setDelay(Math.round(Number(event.target.value) * delayUnit))} /></label>
            <label className="grid gap-1">Delay unit<select aria-label="Delay unit" className="control" value={delayUnit} onChange={(event) => setDelayUnit(Number(event.target.value))}>
              <option value="60">Minutes</option><option value="3600">Hours</option><option value="86400">Days</option><option value="1">Seconds</option>
            </select></label>
          </div>
          {template?.fields.source && <label className="grid gap-1">Dry-run sample source
            <select className="control" value={sample} onChange={(e) => setSample(e.target.value)}>
              <option value="">No source</option>{template?.fields.source?.map((value) => <option key={value}>{value}</option>)}
            </select>
          </label>}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" disabled={!valid || operation.isPending}>Save automation</Button>
            <Button type="button" disabled={!valid || operation.isPending} onClick={() => operation.mutate({
              address: `${path}dry-run/`, payload: { rule, sample: sample ? { source: sample } : {} },
            })}>Dry run</Button>
            <Button type="button" onClick={() => setConfiguring(false)}>Close</Button>
          </div>
          {message && <p role="status">{message}</p>}
        </form></dialog>}
        <section className="panel space-y-3">
          <h2 className="font-semibold">Automations</h2>
          {query.data.rules.length === 0 && <p>No automations yet.</p>}
          {query.data.rules.map((item) => <div key={item.id} className="flex flex-wrap items-center gap-2">
            <span className="mr-auto">{item.name} · Version {item.version} · {item.enabled ? "Enabled" : "Disabled"}</span>
            {!item.visual && <Button onClick={() => selectRule(item)}>Edit {item.name}</Button>}
            <Button disabled={operation.isPending} onClick={() => operation.mutate({
              address: `${path}${item.id}/`, payload: { enabled: !item.enabled }, method: "PATCH",
            })}>{item.enabled ? "Disable" : "Enable"} {item.name}</Button>
          </div>)}
        </section>
        <section className="panel space-y-3">
          <h2 className="font-semibold">Recent executions</h2>
          {query.data.executions.length === 0 && <p>No executions yet.</p>}
          {query.data.executions.map((run) => <div className="flex flex-wrap items-center gap-2" key={run.id}>
            <span>{run.rule} · {run.status} · {run.attempts} attempts {run.error && `· ${run.error.replaceAll("_", " ")}`}</span>
            <Button onClick={() => setInspected(inspected === run.id ? undefined : run.id)}>
              {inspected === run.id ? "Hide attempts" : "View attempts"}
            </Button>
            {run.status === "waiting" && <div className="basis-full space-x-2">
              <span>{run.approval_prompt}</span>
              {[true, false].map((approved) => <Button key={String(approved)} disabled={operation.isPending}
                onClick={() => operation.mutate({address: `${path}executions/${run.id}/decision/`, payload: {approved}})}>
                {approved ? "Approve workflow step" : "Decline workflow step"}
              </Button>)}
            </div>}
            {run.status === "dead" && <Button disabled={operation.isPending} onClick={() => operation.mutate({
              address: `${path}executions/${run.id}/retry/`, payload: {},
            })}>Retry {run.rule}</Button>}
            {inspected === run.id && <div className="basis-full">
              {history.isPending && <p>Loading attempts…</p>}
              {history.isError && <p>Could not load attempts.</p>}
              {history.data?.steps.length === 0 && <p>No attempts yet.</p>}
              {history.data?.steps.map((step) => <p key={step.attempt}>
                Attempt {step.attempt} · {step.outcome} {step.code && `· ${step.code.replaceAll("_", " ")}`}
              </p>)}
            </div>}
          </div>)}
        </section>
        <section className="panel">
          <h2 className="font-semibold">Connections</h2>
          {query.data.integrations.map((item) => <p key={item.name}>{item.name} · {item.status}</p>)}
        </section>
      </>}
    </section>
  );
}
