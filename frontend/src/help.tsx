import { useState } from "react";
import { Button } from "./components/ui/button";

const guides = [
  {route: "leads", title: "Capture and follow up an inquiry", text: "Open Leads and capture an inquiry. Set a follow-up date, then open the Sales Pipeline to create a deal."},
  {route: "journey", title: "Prepare a quotation and start delivery", text: "Open a deal, save a quotation version and convert the accepted version into a client and project."},
  {route: "projects", title: "Assign work and share a project", text: "Open the project profile, then Open workflow. Use tasks to assign work and client sharing to manage portal invitations."},
  {route: "tasks", title: "Find the work assigned to you", text: "Today’s Work lists personal tasks. Check due dates and mark finished work complete."},
  {route: "creative", title: "Request or record creative approval", text: "Submit a project deliverable, then share the intended version or record the approval reference."},
  {route: "ledger", title: "Review and settle a customer balance", text: "Choose the project in the customer ledger. Record sandbox payments or request a refund against its original payment."},
  {route: "procurement", title: "Receive supplier work and match bills", text: "Choose a vendor, record the delivery against the issued purchase order and resolve receipt discrepancies before matching the bill."},
  {route: "automation", title: "Use an automation template", text: "Choose a business action, dry-run the setup, save it and activate it when the result is correct. Review execution history after the trigger."},
  {route: "integrations", title: "Test a sandbox connection", text: "Add a sandbox connection and test its status before registering any synthetic inquiry."},
];

export function HelpCenter({available, navigate}: {available: {id: string; title: string}[]; navigate: (next: string) => void}) {
  const [term, setTerm] = useState("");
  const allowed = new Set(available.map((item) => item.id));
  const matches = guides.filter((guide) => allowed.has(guide.route) && `${guide.title} ${guide.text}`.toLowerCase().includes(term.trim().toLowerCase()));
  return <section className="space-y-5">
    <header className="page-heading"><div><h1>Help Center</h1><p>Find a workflow guide or open a module available to your role.</p></div></header>
    <label className="grid max-w-lg gap-1">Search guides<input className="control" type="search" value={term} onChange={(event) => setTerm(event.target.value)} /></label>
    {matches.map((guide) => <article className="panel space-y-2" key={guide.route}><h2 className="font-semibold">{guide.title}</h2>
      <p>{guide.text}</p><Button onClick={() => navigate(guide.route)}>Open {available.find((item) => item.id === guide.route)?.title}</Button></article>)}
    {!matches.length && <p>No guides match your search.</p>}
    {!term && <section className="panel"><h2 className="mb-3 font-semibold">Your modules</h2>
      <div className="flex flex-wrap gap-2">{available.filter((item) => item.id !== "help").map((item) =>
        <Button key={item.id} onClick={() => navigate(item.id)}>{item.title}</Button>)}</div></section>}
  </section>;
}
