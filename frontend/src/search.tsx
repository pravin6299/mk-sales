import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { read, type Workspace } from "./api";
import { Button } from "./components/ui/button";

export type SearchSection = "journey" | "campaigns" | "procurement" | "inbox";
type Result = {id: string; section: SearchSection | "profile"; kind: string; label: string};

export function Search({workspace, open}: {workspace: Workspace; open: (section: SearchSection | "profile", id: string, kind: string) => void}) {
  const [draft, setDraft] = useState("");
  const [term, setTerm] = useState("");
  const input = useRef<HTMLInputElement>(null);
  function close() {
    setTerm("");
    input.current?.focus();
  }
  const results = useQuery({
    queryKey: ["agencyflow", workspace.id, "search", term],
    queryFn: ({signal}) => read<{results: Result[]}>(`/workspaces/${workspace.id}/search/?q=${encodeURIComponent(term)}`, signal),
    enabled: term.length >= 2,
  });
  return <div className="relative min-w-0 grow" onKeyDown={(event) => {
    if (term && event.key === "Escape") {
      event.preventDefault();
      close();
    }
  }}>
    <form className="flex flex-wrap items-center gap-2" onSubmit={(event) => { event.preventDefault(); setTerm(draft.trim()); }}>
      <label htmlFor="workspace-search" className="sr-only">Search workspace</label>
      <input ref={input} id="workspace-search" name="q" type="search" className="control min-w-32 flex-1"
        placeholder="Search workspace" maxLength={80} minLength={2} value={draft}
        onChange={(event) => {setDraft(event.target.value); if (!event.target.value) setTerm("");}} />
      <Button type="submit" disabled={draft.trim().length < 2}>Search</Button>
    </form>
    {term && <div className="panel absolute z-20 mt-2 max-h-80 w-full overflow-y-auto shadow-sm">
      {results.isPending && <p role="status">Searching…</p>}
      {results.isError && <p role="alert">Search unavailable.</p>}
      {results.data?.results.length === 0 && <p>No matching records.</p>}
      <ul className="space-y-1">
        {results.data?.results.map((item) => <li key={`${item.kind}:${item.id}`}>
          <Button className="h-auto min-h-10 w-full justify-start whitespace-normal break-words text-left" onClick={() => {open(item.section, item.id, item.kind.toLowerCase()); setDraft(""); setTerm("");}}>
            {item.label} · {item.kind}
          </Button>
        </li>)}
      </ul>
      <Button className="mt-2" onClick={close}>Close search</Button>
    </div>}
  </div>;
}
