import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { mutate, read, type Workspace } from "./api";
import { Button } from "./components/ui/button";

type Center = {
  can_configure: boolean; providers: {id: string; label: string}[];
  connections: {id: string; provider: string; enabled: boolean; mode: string; label: string; endpoint?: string}[];
  receipts: {external_id: string; status: string; created_at: string; connection__provider: string}[];
  deliveries: {id: string; status: string; attempts: number; connection__provider: string}[];
  consent: {granted: number; revoked: number};
};
export function Integrations({workspace}: {workspace: Workspace}) {
  const root = `/workspaces/${workspace.id}/integrations/`;
  const query = useQuery({queryKey: ["agencyflow", workspace.id, "integrations"],
    queryFn: ({signal}) => read<Center>(root, signal)});
  const [notice, setNotice] = useState("");
  const [secret, setSecret] = useState("");
  const action = useMutation({
    mutationFn: ({suffix, payload}: {suffix: string; payload: unknown}) =>
      mutate<{status?: string; generated_secret?: string}>(`${root}${suffix}`, payload),
    onMutate: () => { setSecret(""); setNotice(""); },
    onSuccess: (result) => {
      setNotice(result?.status ?? "Integration updated.");
      setSecret(result?.generated_secret ?? "");
      void query.refetch();
    },
  });
  const data = query.data;
  return <section className="space-y-4">
    <h1 className="text-3xl font-semibold tracking-tight">Integration Center</h1>
    <p className="text-slate-600">Sandbox connections and delivery history</p>
    {query.isPending && <p role="status">Loading integrations…</p>}
    {(query.isError || action.isError) && <p role="alert">Integration action unavailable. Check workspace access and sandbox configuration.</p>}
    {notice && <p role="status">{notice}</p>}
    {secret && <label className="grid gap-1">Sandbox signing secret · Copy it now
      <input className="control" readOnly value={secret} /></label>}
    {data && <>
      {data.can_configure && <form className="panel flex flex-wrap items-end gap-3" onSubmit={(event) => {
        event.preventDefault();
        action.mutate({suffix: "", payload: {provider: new FormData(event.currentTarget).get("provider")}});
      }}>
        <label className="grid gap-1">Integration provider<select className="control" name="provider">
          {data.providers.map((provider) => <option key={provider.id} value={provider.id}>{provider.label}</option>)}
        </select></label>
        <Button type="submit" variant="primary" disabled={action.isPending}>Add sandbox connection</Button>
      </form>}
      <section className="panel space-y-3"><h2 className="font-semibold">Connections</h2>
        {data.connections.length === 0 && <p>No connections configured.</p>}
        {data.connections.map((link) => <div className="space-y-2 rounded border border-slate-200 p-3" key={link.id}>
          <p>{link.label} · {link.mode} · {link.enabled ? "Enabled" : "Disabled"}</p>
          {link.endpoint && <p className="break-all text-sm">{link.endpoint}</p>}
          {link.enabled && <div className="flex flex-wrap gap-2">
            <Button disabled={action.isPending} onClick={() => action.mutate({suffix: `${link.id}/test/`, payload: {}})}>Test connection</Button>
            <Button disabled={action.isPending} onClick={() => {
              if (window.confirm("Disable this connection?")) action.mutate({suffix: `${link.id}/disable/`, payload: {}});
            }}>Disable connection</Button>
            <Button disabled={action.isPending} onClick={() => {
              if (window.confirm("Revoke active consent for this connection?")) action.mutate({suffix: `${link.id}/revoke-consent/`, payload: {}});
            }}>Revoke consent</Button>
          </div>}
        </div>)}
      </section>
      <section className="panel space-y-2"><h2 className="font-semibold">Recent activity</h2>
        <p>{data.consent.granted} active consents · {data.consent.revoked} revoked</p>
        {data.receipts.length === 0 && data.deliveries.length === 0 && <p>No receipts or deliveries recorded.</p>}
        {data.receipts.map((item, index) => <p key={index}>{item.connection__provider} · {item.external_id} · {item.status}</p>)}
        {data.deliveries.map((item) => <p key={item.id}>Mock {item.connection__provider} · {item.status} · {item.attempts} attempts</p>)}
      </section>
    </>}
  </section>;
}
