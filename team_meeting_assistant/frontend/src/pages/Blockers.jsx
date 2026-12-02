import { useState } from "react";
import { Plus, Search } from "lucide-react";
import { api, fmtDateTime } from "../lib/api";
import { label, PRIORITIES } from "../lib/agents";
import { Badge, EmptyState, ErrorNote, Field, Loaded, Modal, PageHeader, Section, statusTone, useAsync } from "../components/ui";
import { useToast } from "../components/Toast";
import { Link } from "react-router-dom";

function NewBlocker({ projects, onDone, onCancel }) {
  const [f, setF] = useState({ project: projects[0]?.name || "", description: "", feature: "", severity: "medium" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const features = useAsync(() => (f.project ? api.get(`/projects/${encodeURIComponent(f.project)}`) : Promise.resolve(null)), [f.project]);
  const set = (p) => setF({ ...f, ...p });
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/blockers", { ...f, feature: f.feature || null });
      onDone();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      <Field label="Project" htmlFor="bproj">
        <select id="bproj" className="input" required value={f.project} onChange={(e) => set({ project: e.target.value, feature: "" })}>
          {projects.map((p) => <option key={p.name} value={p.name}>{p.name}</option>)}
        </select>
      </Field>
      <Field label="What is blocking progress?" htmlFor="bdesc"><textarea id="bdesc" className="input min-h-[80px]" required minLength={3} maxLength={500} value={f.description} onChange={(e) => set({ description: e.target.value })} /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Feature affected (optional)" htmlFor="bfeat" hint="Marks the feature as blocked until this is resolved.">
          <select id="bfeat" className="input" value={f.feature} onChange={(e) => set({ feature: e.target.value })}>
            <option value="">None</option>
            {(features.data?.features || []).map((x) => <option key={x.name} value={x.name}>{x.name}</option>)}
          </select>
        </Field>
        <Field label="Severity" htmlFor="bsev">
          <select id="bsev" className="input" value={f.severity} onChange={(e) => set({ severity: e.target.value })}>
            {PRIORITIES.map((p) => <option key={p} value={p}>{label(p)}</option>)}
          </select>
        </Field>
      </div>
      <ErrorNote error={error} />
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onCancel}>Cancel</button>
        <button className="btn-primary" disabled={busy}>{busy ? "Saving…" : "Report blocker"}</button>
      </div>
    </form>
  );
}

export default function Blockers() {
  const toast = useToast();
  const [flt, setFlt] = useState({ q: "", project: "", status: "active", severity: "" });
  const [creating, setCreating] = useState(false);
  const [resolving, setResolving] = useState(null);
  const [resolution, setResolution] = useState("");
  const projects = useAsync(() => api.get("/projects"), []);
  const res = useAsync(() => api.get("/blockers", flt), [flt.q, flt.project, flt.status, flt.severity]);
  const set = (p) => setFlt({ ...flt, ...p });
  const hasProjects = (projects.data || []).length > 0;

  const resolve = async () => {
    try {
      await api.post(`/blockers/${resolving.id}/resolve`, { resolution });
      toast.success("Blocker resolved");
      setResolving(null);
      setResolution("");
      res.reload();
    } catch (e) {
      toast.error(e);
    }
  };
  const reopen = async (b) => {
    try {
      await api.post(`/blockers/${b.id}/reopen`);
      toast.success("Blocker reopened");
      res.reload();
    } catch (e) {
      toast.error(e);
    }
  };

  return (
    <>
      <PageHeader title="Blockers" subtitle="Things that stop work from moving. Blockers spotted in meetings appear here only after you approve them.">
        <button className="btn-primary" disabled={!hasProjects} title={hasProjects ? "" : "Create a project first"} onClick={() => setCreating(true)}><Plus className="h-4 w-4" /> Report blocker</button>
      </PageHeader>

      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-faint" aria-hidden />
          <input className="input pl-9" placeholder="Search blockers" aria-label="Search blockers" value={flt.q} onChange={(e) => set({ q: e.target.value })} />
        </div>
        <select className="input w-auto" aria-label="Status" value={flt.status} onChange={(e) => set({ status: e.target.value })}>
          <option value="active">Active</option><option value="resolved">Resolved</option><option value="">All</option>
        </select>
        <select className="input w-auto" aria-label="Severity" value={flt.severity} onChange={(e) => set({ severity: e.target.value })}>
          <option value="">Any severity</option>{PRIORITIES.map((p) => <option key={p} value={p}>{label(p)}</option>)}
        </select>
        <select className="input w-auto" aria-label="Project" value={flt.project} onChange={(e) => set({ project: e.target.value })}>
          <option value="">All projects</option>{(projects.data || []).map((p) => <option key={p.name}>{p.name}</option>)}
        </select>
      </div>

      <Loaded res={res}>
        {(list) => (
          <Section>
            {list.length === 0 ? (
              <EmptyState title={flt.status === "active" && !flt.q && !flt.project && !flt.severity ? "No active blockers" : "No blockers match these filters"}>
                {flt.status === "active" ? "Nothing is blocking work right now. Report one when something gets stuck." : "Try a different filter."}
              </EmptyState>
            ) : (
              <ul>
                {list.map((b) => (
                  <li key={b.id} className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-4 py-4 last:border-0">
                    <div className="min-w-0 flex-1">
                      <p className="font-medium">{b.description}</p>
                      <p className="mt-1 text-xs text-muted">
                        {b.project}{b.feature ? ` · ${b.feature}` : ""}{b.task_title ? ` · task: ${b.task_title}` : ""} · reported {fmtDateTime(b.created_at)}
                        {b.origin === "ai" && b.meeting_id && <> · from <Link className="underline" to={`/history/${b.meeting_id}`}>a meeting</Link></>}
                      </p>
                      {b.status === "resolved" && <p className="mt-1 text-sm text-ok">Resolved {fmtDateTime(b.resolved_at)}{b.resolution ? `: ${b.resolution}` : ""}</p>}
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge tone={statusTone(b.severity)}>{label(b.severity)}</Badge>
                      <Badge tone={b.status === "active" ? "bad" : "ok"}>{label(b.status)}</Badge>
                      {b.status === "active"
                        ? <button className="btn-secondary py-1" onClick={() => { setResolving(b); setResolution(""); }}>Resolve</button>
                        : <button className="btn-secondary py-1" onClick={() => reopen(b)}>Reopen</button>}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        )}
      </Loaded>

      {creating && (
        <Modal title="Report a blocker" onClose={() => setCreating(false)}>
          <NewBlocker projects={projects.data || []} onCancel={() => setCreating(false)} onDone={() => { toast.success("Blocker reported"); setCreating(false); res.reload(); }} />
        </Modal>
      )}
      {resolving && (
        <Modal title="Resolve blocker" onClose={() => setResolving(null)}>
          <p className="mb-3 text-sm">{resolving.description}</p>
          <Field label="How was it resolved? (optional)" htmlFor="bres"><textarea id="bres" className="input min-h-[70px]" maxLength={500} value={resolution} onChange={(e) => setResolution(e.target.value)} /></Field>
          <div className="mt-4 flex justify-end gap-2">
            <button className="btn-secondary" onClick={() => setResolving(null)}>Cancel</button>
            <button className="btn-primary" onClick={resolve}>Mark resolved</button>
          </div>
        </Modal>
      )}
    </>
  );
}
