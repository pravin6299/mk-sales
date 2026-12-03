import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { mutate, read, type Workspace } from "./api";
import { Button } from "./components/ui/button";

type Bill = {id: string; currency: string; number: string; amount: string; balance: string; paid: string;
  refunded: string;
  payments: {id: string; amount: string; reference: string; refunds: {
    id: string; amount: string; reason: string; approved_at: string | null; reconcile_credit: boolean;
    rejected_at: string | null; rejection_reason: string; reviewable: boolean;
  }[]}[];
  due_on: string | null; credits: {number: string; reason: string; amount: string; cancellation: boolean}[]};
type Ledger = {
  sandbox: boolean; projects: {id: string; title: string; client__company: string}[];
  selected: {title: string; client: string; deal: string; approved_deliverable: string | null; initial_issued: boolean; invoices: Bill[]} | null;
};

export function CustomerLedger({workspace}: {workspace: Workspace}) {
  const [project, setProject] = useState("");
  const path = `/workspaces/${workspace.id}/customer-ledger/`;
  const query = useQuery({queryKey: ["agencyflow", workspace.id, "customer-ledger", project],
    queryFn: ({signal}) => read<Ledger>(`${path}?project=${project}`, signal)});
  const action = useMutation({
    mutationFn: ({command, body}: {command: string; body: unknown}) =>
      mutate(`/workspaces/${workspace.id}/journey/${command}/`, body),
    onSuccess: () => {void query.refetch();},
  });
  const selected = query.data?.selected;
  return <section className="space-y-4">
    <h1 className="text-3xl font-semibold tracking-tight">Customer ledger</h1>
    {query.isPending && <p role="status">Loading customer ledger…</p>}
    {(query.isError || action.isError) && <p role="alert">Could not apply the financial operation. Check the amount and current balance.</p>}
    {action.isSuccess && <p role="status">Sandbox ledger updated.</p>}
    {query.data && <>
      <label htmlFor="ledger-project" className="block">Project</label>
      <select id="ledger-project" className="control" value={project} onChange={(event) => setProject(event.target.value)}>
        <option value="">Choose project</option>
        {query.data.projects.map((row) => <option value={row.id} key={row.id}>{row.client__company} · {row.title}</option>)}
      </select>
    </>}
    {selected && <>
      <h2 className="text-xl font-semibold">{selected.title}</h2>
      {!selected.initial_issued && !selected.approved_deliverable && <p>Wait for an approved deliverable before invoicing.</p>}
      {!selected.initial_issued && selected.approved_deliverable && query.data?.sandbox &&
        <form className="panel grid gap-3 sm:grid-cols-2" onSubmit={(event) => {
          event.preventDefault();
          const values = new FormData(event.currentTarget);
          action.mutate({command: "invoice", body: {
            deal_id: selected.deal, deliverable_id: selected.approved_deliverable,
            discount: values.get("discount") || "0", tax_rate: values.get("tax_rate") || "0",
            rounding: values.get("rounding"), due_on: values.get("due_on") || undefined,
          }});
        }}>
          <label>Discount<input name="discount" inputMode="decimal" className="control block" /></label>
          <label>Sandbox tax rate (%)<input name="tax_rate" inputMode="decimal" className="control block" /></label>
          <label>Rounding<select name="rounding" className="control block"><option value="half_up">Half up</option><option value="half_even">Half to even</option></select></label>
          <label>Due date<input name="due_on" type="date" className="control block" /></label>
          <Button type="submit" variant="primary" disabled={action.isPending}>Issue sandbox invoice</Button>
        </form>}
      {selected.invoices.map((item) => <article key={item.id} className="panel space-y-3">
        <h3 className="font-semibold">{item.number}</h3>
        <p>{item.currency} {item.amount} · Collected {item.paid} · Outstanding {item.balance}</p>
        {item.due_on && <p>Due {item.due_on}</p>}
        {Number(item.refunded) > 0 && <p>Refunded {item.refunded} · Collections above are net of refunds.</p>}
        {item.payments.map((payment) => <details key={payment.id}>
          <summary>Payment {payment.reference} · {item.currency} {payment.amount}</summary>
          <ul className="space-y-2">
            {payment.refunds.map((refund) => <li key={refund.id}>
              {refund.approved_at ? "Approved" : refund.rejected_at ? "Rejected" : "Awaiting independent approval"} · {refund.amount} · {refund.reason}
              {refund.reconcile_credit && (refund.approved_at ? " · Linked credit" : refund.rejected_at ? "" : " · Credit requested")}
              {refund.rejected_at && <p>{refund.rejection_reason}</p>}
              {!refund.approved_at && !refund.rejected_at && refund.reviewable && query.data?.sandbox && <>
                <Button disabled={action.isPending} onClick={() =>
                action.mutate({command: "approve-refund", body: {deal_id: selected.deal, refund_id: refund.id}})}>
                Approve refund
                </Button>
                <details className="mt-2">
                  <summary>Reject refund</summary>
                  <form className="mt-2 space-y-2" onSubmit={(event) => {
                    event.preventDefault();
                    const values = new FormData(event.currentTarget);
                    action.mutate({command: "reject-refund", body: {deal_id: selected.deal, refund_id: refund.id,
                      reason: values.get("reason")}});
                  }}>
                    <label>Rejection reason<input name="reason" required maxLength={240} className="control block" /></label>
                    <Button type="submit" disabled={action.isPending}>Confirm rejection</Button>
                  </form>
                </details>
              </>}
            </li>)}
          </ul>
          {query.data?.sandbox && <form className="mt-2 grid gap-2 sm:grid-cols-2" onSubmit={(event) => {
            event.preventDefault();
            const values = new FormData(event.currentTarget);
            action.mutate({command: "refund", body: {deal_id: selected.deal, payment_id: payment.id,
              reference: values.get("reference"), amount: values.get("amount"), reason: values.get("reason"),
              reconcile_credit: values.has("reconcile_credit")}});
          }}>
            <label>Refund reference<input name="reference" required maxLength={80} className="control block" /></label>
            <label>Refund amount<input name="amount" inputMode="decimal" required className="control block" /></label>
            <label>Refund reason<input name="reason" required maxLength={240} className="control block" /></label>
            <label><input name="reconcile_credit" type="checkbox" /> Apply an equal invoice credit on approval</label>
            <Button type="submit" disabled={action.isPending}>Request sandbox refund</Button>
          </form>}
        </details>)}
        {item.credits.map((note) => <p key={note.number}>{note.number} · {note.cancellation ? "Cancellation" : "Credit"} {note.amount} · {note.reason}</p>)}
        {query.data?.sandbox && Number(item.balance) > 0 && ["payment", "credit"].map((command) => <details key={command}>
          <summary>{command === "payment" ? "Record sandbox payment" : "Post sandbox credit"}</summary>
          <form className="mt-2 grid gap-2 sm:grid-cols-2" onSubmit={(event) => {
            event.preventDefault();
            const values = new FormData(event.currentTarget);
            action.mutate({command, body: {deal_id: selected.deal, invoice_id: item.id,
              reference: values.get("reference"), amount: values.get("amount") || undefined,
              ...(command === "credit" ? {reason: values.get("reason"), cancel: values.has("cancel")} : {}),
            }});
          }}>
            <label>Reference<input name="reference" required maxLength={80} className="control block" /></label>
            <label>Amount<input name="amount" inputMode="decimal" required={command === "payment"} className="control block" /></label>
            {command === "credit" && <label>Reason<input name="reason" required maxLength={240} className="control block" /></label>}
            {command === "credit" && Number(item.paid) === 0 && <label><input name="cancel" type="checkbox" /> Cancel unpaid invoice</label>}
            <Button type="submit" disabled={action.isPending}>{command === "payment" ? "Save payment" : "Save credit"}</Button>
          </form>
        </details>)}
      </article>)}
    </>}
  </section>;
}
