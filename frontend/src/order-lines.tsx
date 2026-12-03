import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "./components/ui/button";

export type Line = {id: string; title: string; ordered: number; accepted: number; billed: number};
type Option = {id: string; title: string};
type Submit = (command: string, fields: Record<string, unknown>) => void;

function NumberField({name, label, zero = false}: {name: string; label: string; zero?: boolean}) {
  return <label>{label}<input className="control block w-full" type="number" name={name}
    min={zero ? 0 : 1} max={1000000} defaultValue={zero ? 0 : 1} required /></label>;
}

export function MultiLineQuote({vendorId, projects, pending, submit}: {
  vendorId: string; projects: Option[]; pending: boolean; submit: Submit;
}) {
  const [rows, setRows] = useState([1, 2]);
  const [next, setNext] = useState(3);
  return <details className="rounded border border-slate-200 p-3">
    <summary>Record multi-line vendor quotation</summary>
    <form className="mt-3 grid gap-3" onSubmit={(event) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      submit("quote", {
        vendor_id: vendorId, project_id: data.get("project"), description: data.get("description"),
        valid_until: data.get("valid_until"), lines: rows.map((id) => ({
          description: data.get(`description-${id}`), quantity: Number(data.get(`quantity-${id}`)),
          unit_price: data.get(`price-${id}`),
        })),
      });
    }}>
      <label>Project<select name="project" className="control block">{projects.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
      <label>Quote description<input name="description" className="control block" required maxLength={160} /></label>
      <label>Quote expiry<input name="valid_until" type="date" className="control block" required /></label>
      {rows.map((id, index) => <fieldset key={id} className="grid gap-2 rounded border border-slate-200 p-2 sm:grid-cols-3">
        <legend>Line {index + 1}</legend>
        <label>Description<input name={`description-${id}`} className="control block w-full" required maxLength={160} /></label>
        <NumberField name={`quantity-${id}`} label="Quantity" />
        <label>Unit price<input inputMode="decimal" name={`price-${id}`} className="control block w-full" required /></label>
        {rows.length > 1 && <Button type="button" onClick={() => setRows(rows.filter((row) => row !== id))}>Remove line {index + 1}</Button>}
      </fieldset>)}
      <div className="flex flex-wrap gap-2">
        <Button type="button" disabled={rows.length >= 40} onClick={() => { setRows([...rows, next]); setNext(next + 1); }}>Add quotation line</Button>
        <Button type="submit" variant="primary" disabled={pending}>Save multi-line quotation</Button>
      </div>
    </form>
  </details>;
}

function Entry({title, fields, onSave, pending}: {
  title: string; fields: ReactNode; onSave: (data: FormData) => void; pending: boolean;
}) {
  return <details className="rounded border border-slate-200 p-3"><summary>{title}</summary>
    <form className="mt-3 grid gap-2 sm:grid-cols-2" onSubmit={(event: FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      onSave(new FormData(event.currentTarget));
    }}>
      <label>Reference<input name="reference" required maxLength={80} className="control block" /></label>
      {fields}
      <Button type="submit" disabled={pending}>{title}</Button>
    </form>
  </details>;
}

export function LineOrderControls({lines, orderId, issued, canPost, canCancel, pending, submit}: {
  lines: Line[]; orderId: string; issued: boolean; canPost: boolean; canCancel: boolean; pending: boolean; submit: Submit;
}) {
  const [line, setLine] = useState(lines[0]?.id ?? "");
  const select = <label>Order line<select className="control block" name="line" value={line} onChange={(event) => setLine(event.target.value)}>
    {lines.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
  </select></label>;
  const reason = <label>Reason<input name="reason" required maxLength={240} className="control block" /></label>;
  return <>
    {lines.map((item) => <p key={item.id}>{item.title} · {item.accepted}/{item.ordered} accepted · {item.billed} billed</p>)}
    {issued && lines.length > 0 && <Entry title="Record line delivery" pending={pending}
      fields={<>{select}<NumberField name="accepted" label="Accepted" zero /><NumberField name="damaged" label="Damaged" zero />
        <NumberField name="rejected" label="Rejected" zero />
        <label>Discrepancy explanation<input name="explanation" maxLength={240} className="control block" /></label></>}
      onSave={(data) => submit("receive-lines", {order_id: orderId, reference: data.get("reference"), lines: [{
        line_id: line, accepted: Number(data.get("accepted")), damaged: Number(data.get("damaged")),
        rejected: Number(data.get("rejected")), explanation: data.get("explanation"),
      }]})} />}
    {issued && canPost && lines.some((item) => item.accepted > item.billed) && <Entry title="Post matched line bill" pending={pending}
      fields={<>{select}<NumberField name="quantity" label="Billable quantity" />
        <label>Due date<input name="due_on" type="date" required className="control block" /></label></>}
      onSave={(data) => submit("bill-lines", {order_id: orderId, reference: data.get("reference"), due_on: data.get("due_on"),
        lines: [{line_id: line, quantity: Number(data.get("quantity"))}],
      })} />}
    {canPost && lines.length > 0 && <Entry title="Amend order quantity" pending={pending}
      fields={<>{select}<NumberField name="quantity" label="New quantity" zero />{reason}</>}
      onSave={(data) => submit("order-change", {order_id: orderId, reference: data.get("reference"),
        reason: data.get("reason"), lines: [{line_id: line, quantity: Number(data.get("quantity"))}],
      })} />}
    {canPost && canCancel && <Entry title="Cancel purchase order" pending={pending} fields={reason}
      onSave={(data) => submit("order-change", {order_id: orderId, reference: data.get("reference"), reason: data.get("reason"), cancel: true})} />}
  </>;
}
