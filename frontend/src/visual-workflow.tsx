import { addEdge, Background, Controls, Handle, Position, ReactFlow, useEdgesState, useNodesState,
  type Connection, type Edge, type Node, type NodeProps } from "@xyflow/react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import "@xyflow/react/dist/style.css";

import { mutate, read, type Workspace } from "./api";
import { Button } from "./components/ui/button";

const kinds = ["trigger", "condition", "action", "delay", "branch", "approval"] as const;
type Kind = typeof kinds[number];
type Config = {key?: string; field?: string; equals?: string; seconds?: number; prompt?: string; parameters?: { assignee?: number; title?: string }};
type FlowNode = Node<{kind: Kind; config: Config}, "flow">;
type Graph = {
  name: string; nodes: {id: string; type: Kind; config: Config; x: number; y: number}[];
  edges: {source: string; target: string; port: "next" | "yes" | "no"}[];
};
type Template = {action: string; label: string; trigger: string; when: string; fields: {source?: string[]}};
type Draft = {id: string; graph: Graph; published: boolean; enabled: boolean};

function FlowCard({data}: NodeProps<FlowNode>) {
  return <div className="min-w-24 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm">
    {data.kind !== "trigger" && <Handle type="target" position={Position.Top} />}
    <p className="font-semibold capitalize">{data.kind}</p>
    {data.kind === "branch" ? <div className="flex justify-between gap-4 text-xs">
      <span>Yes</span><span>No</span>
      <Handle id="yes" type="source" position={Position.Bottom} style={{left: "25%"}} />
      <Handle id="no" type="source" position={Position.Bottom} style={{left: "75%"}} />
    </div> : <Handle id="next" type="source" position={Position.Bottom} />}
  </div>;
}
const nodeTypes = {flow: FlowCard};

export function VisualWorkflow({workspace, templates, assignees, onPublished}: {
  workspace: Workspace; templates: Template[]; assignees: {id: number; label: string}[]; onPublished: () => void;
}) {
  const root = `/workspaces/${workspace.id}/automations/graphs/`;
  const [draftId, setDraftId] = useState("");
  const [name, setName] = useState("");
  const [selected, setSelected] = useState("");
  const [sample, setSample] = useState("");
  const [message, setMessage] = useState("");
  const [nodes, setNodes, onNodesChange] = useNodesState<FlowNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const query = useQuery({queryKey: ["agencyflow", workspace.id, "graphs"], queryFn: ({signal}) => read<Draft[]>(root, signal)});
  const trigger = nodes.find((node) => node.data.kind === "trigger")?.data.config.key;
  const compatible = templates.filter((row) => row.trigger === trigger);
  const availableSources = compatible[0]?.fields.source ?? [];
  const current = nodes.find((node) => node.id === selected);
  const action = useMutation({
    mutationFn: (mode: "draft" | "publish" | "dry-run") => {
      const graph: Graph = {
        name, nodes: nodes.map(({id, data, position}) => ({id, type: data.kind, config: data.config, x: position.x, y: position.y})),
        edges: edges.map(({source, target, sourceHandle}) => ({source, target, port: (sourceHandle || "next") as Graph["edges"][number]["port"]})),
      };
      return mutate<{id?: string; steps?: {type: string; node: string}[]}>(root, {
        id: draftId || undefined, graph, mode, sample: sample ? {source: sample} : {},
      });
    },
    onSuccess: (result, mode) => {
      if (result.id) setDraftId(result.id);
      setMessage(result.steps ? (result.steps.map((step) => step.type).join(" → ") || "No actions match the sample.")
        : mode === "publish" ? "Workflow version published. Use the Automation Center to enable it." : "Draft saved.");
      void query.refetch();
      if (mode === "publish") onPublished();
    },
    onError: () => setMessage("Could not save or validate the workflow. Check connections and node settings."),
  });

  function load(id: string) {
    const found = query.data?.find((row) => row.id === id);
    setDraftId(id);
    setSelected("");
    setName(found?.graph.name ?? "");
    setNodes(found?.graph.nodes.map((node): FlowNode => ({
      id: node.id, type: "flow", position: {x: node.x, y: node.y}, data: {kind: node.type, config: node.config},
    })) ?? []);
    setEdges(found?.graph.edges.map((edge) => ({
      id: `${edge.source}:${edge.port}`, source: edge.source, target: edge.target, sourceHandle: edge.port,
      label: edge.port === "next" ? undefined : edge.port,
    })) ?? []);
  }

  function setConfig(partial: Config) {
    setNodes((items) => items.map((node) => node.id === selected ? {...node, data: {...node.data, config: {...node.data.config, ...partial}}} : node));
  }

  function add(kind: Kind) {
    if (nodes.length >= 20 || (kind === "trigger" && !!nodes.find((row) => row.data.kind === "trigger"))) return;
    const id = crypto.randomUUID();
    setNodes((rows) => [...rows, {id, type: "flow", position: {x: 80 + (rows.length % 3) * 170, y: 60 + Math.floor(rows.length / 3) * 120},
      data: {kind, config: kind === "trigger" ? {key: templates[0]?.trigger} : {}}}]);
    setSelected(id);
  }

  function valid(link: Connection | Edge) {
    return link.source !== link.target &&
      !edges.some((edge) => edge.source === link.source && edge.sourceHandle === link.sourceHandle);
  }

  return <section className="panel space-y-4">
    <h2 className="text-xl font-semibold">Visual workflow editor</h2>
    <div className="flex flex-wrap gap-3">
      <label>Workflow draft <select className="control" value={draftId} onChange={(event) => load(event.target.value)}>
        <option value="">New draft</option>{query.data?.map((row) => <option value={row.id} key={row.id}>{row.graph.name}{row.published ? " · Published" : " · Draft"}</option>)}
      </select></label>
      <label>Workflow name <input className="control" value={name} onChange={(event) => setName(event.target.value)} maxLength={120} /></label>
    </div>
    <div className="flex flex-wrap gap-2">{kinds.map((kind) => <Button key={kind} onClick={() => add(kind)}
      disabled={nodes.length >= 20 || (kind === "trigger" && Boolean(nodes.find((row) => row.data.kind === "trigger")))}>Add {kind}</Button>)}</div>
    <div className="h-96 overflow-hidden rounded-lg border border-slate-200 bg-slate-50">
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} onNodesChange={onNodesChange} onEdgesChange={onEdgesChange}
        onNodeClick={(_, node) => setSelected(node.id)} isValidConnection={valid}
        onConnect={(link) => setEdges((rows) => addEdge({...link, label: link.sourceHandle === "next" ? undefined : link.sourceHandle}, rows))}>
        <Background /><Controls />
      </ReactFlow>
    </div>
    {current && <div className="space-y-2">
      <h3 className="font-semibold capitalize">{current.data.kind} settings</h3>
      {current.data.kind === "trigger" && <label>Trigger<select className="control" value={current.data.config.key || ""} onChange={(event) => setConfig({key: event.target.value})}>
        {[...new Map(templates.map((row) => [row.trigger, row])).values()].map((row) => <option key={row.trigger} value={row.trigger}>{row.when}</option>)}
      </select></label>}
      {current.data.kind === "action" && <>
        <label>Action<select className="control" value={current.data.config.key || ""} onChange={(event) => setConfig({key: event.target.value, parameters: {}})}>
          <option value="">Choose action</option>{compatible.map((row) => <option key={row.action} value={row.action}>{row.label}</option>)}
        </select></label>
        {current.data.config.key === "deal.won.task" && <label>Generated task title<input className="control" maxLength={120} value={current.data.config.parameters?.title || ""} onChange={(event) => setConfig({parameters: {title: event.target.value}})} /></label>}
        {current.data.config.key === "lead.assign" && <label>Workflow assignee<select className="control"
          value={current.data.config.parameters?.assignee ?? ""} onChange={(event) => setConfig({parameters: {assignee: Number(event.target.value)}})}>
          <option value="">Select employee</option>{assignees.map((row) => <option key={row.id} value={row.id}>{row.label}</option>)}
        </select></label>}
      </>}
      {(current.data.kind === "condition" || current.data.kind === "branch") &&
        <label>Lead source equals<select className="control" value={current.data.config.equals || ""} onChange={(event) => setConfig({field: "source", equals: event.target.value})}>
          <option value="">Choose source</option>{availableSources.map((source) => <option key={source}>{source}</option>)}
        </select></label>}
      {current.data.kind === "delay" && <label>Wait seconds<input className="control" type="number" min={1} max={604800}
        value={current.data.config.seconds || ""} onChange={(event) => setConfig({seconds: Number(event.target.value)})} /></label>}
      {current.data.kind === "approval" && <label>Approval prompt<input className="control" maxLength={160}
        value={current.data.config.prompt || ""} onChange={(event) => setConfig({prompt: event.target.value})} /></label>}
      <Button onClick={() => {
        setNodes((rows) => rows.filter((row) => row.id !== selected));
        setEdges((rows) => rows.filter((row) => row.source !== selected && row.target !== selected));
        setSelected("");
      }}>Remove selected node</Button>
    </div>}
    {availableSources.length > 0 && <label>Dry-run source <select className="control" value={sample} onChange={(event) => setSample(event.target.value)}>
      <option value="">No source</option>{availableSources.map((source) => <option key={source}>{source}</option>)}
    </select></label>}
    <div className="flex flex-wrap gap-2">
      <Button disabled={!name.trim() || action.isPending} onClick={() => action.mutate("draft")}>Save draft</Button>
      <Button disabled={!name.trim() || action.isPending} onClick={() => action.mutate("dry-run")}>Dry-run graph</Button>
      <Button variant="primary" disabled={!name.trim() || action.isPending} onClick={() => action.mutate("publish")}>Publish version</Button>
    </div>
    {message && <p role="status">{message}</p>}
  </section>;
}
