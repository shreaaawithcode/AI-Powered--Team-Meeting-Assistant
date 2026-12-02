import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { api, enc, fmtDate } from "../lib/api";
import { label } from "../lib/agents";
import { Badge, EmptyState, ErrorNote, Field, Loaded, Modal, PageHeader, ProgressBar, Section, statusTone, useAsync } from "../components/ui";
import { useToast } from "../components/Toast";

export function ProjectForm({ initial, onSubmit, onCancel, submitLabel }) {
  const [f, setF] = useState({ name: "", description: "", status: "active", start_date: "", due_date: "", ...initial });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const editing = !!initial;
  const set = (p) => setF({ ...f, ...p });
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSubmit({ ...f, start_date: f.start_date || null, due_date: f.due_date || null });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      {!editing && (
        <Field label="Project name" htmlFor="pname" hint="Letters, numbers, spaces, dots, dashes. 2 to 60 characters.">
          <input id="pname" className="input" required minLength={2} maxLength={60} value={f.name} onChange={(e) => set({ name: e.target.value })} />
        </Field>
      )}
      <Field label="Description" htmlFor="pdesc" hint="The AI team reads this, so describe what the project is and its tech.">
        <textarea id="pdesc" className="input min-h-[90px]" maxLength={2000} value={f.description} onChange={(e) => set({ description: e.target.value })} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Status" htmlFor="pstatus">
          <select id="pstatus" className="input" value={f.status} onChange={(e) => set({ status: e.target.value })}>
            {["active", "on_hold", "completed", "archived"].map((s) => <option key={s} value={s}>{label(s)}</option>)}
          </select>
        </Field>
        <Field label="Start date" htmlFor="pstart"><input id="pstart" type="date" className="input" value={f.start_date || ""} onChange={(e) => set({ start_date: e.target.value })} /></Field>
        <Field label="Due date" htmlFor="pdue"><input id="pdue" type="date" className="input" value={f.due_date || ""} onChange={(e) => set({ due_date: e.target.value })} /></Field>
      </div>
      <ErrorNote error={error} />
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onCancel}>Cancel</button>
        <button className="btn-primary" disabled={busy}>{busy ? "Saving…" : submitLabel}</button>
      </div>
    </form>
  );
}

export default function Projects() {
  const toast = useToast();
  const [q, setQ] = useState("");
  const [archived, setArchived] = useState(false);
  const [creating, setCreating] = useState(false);
  const res = useAsync(() => api.get("/projects", { q, include_archived: archived ? "true" : "" }), [q, archived]);

  const create = async (body) => {
    await api.post("/projects", body);
    toast.success(`Project "${body.name}" created`);
    setCreating(false);
    res.reload();
  };

  return (
    <>
      <PageHeader title="Projects" subtitle="Each project has features with progress, milestones, tasks and blockers.">
        <button className="btn-primary" onClick={() => setCreating(true)}><Plus className="h-4 w-4" /> New project</button>
      </PageHeader>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-faint" aria-hidden />
          <input className="input pl-9" placeholder="Search projects" aria-label="Search projects" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <label className="flex items-center gap-2 text-sm text-muted"><input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} /> Show archived</label>
      </div>

      <Loaded res={res}>
        {(list) => (
          <Section>
            {list.length === 0 ? (
              <EmptyState title={q ? "No projects match your search" : "No projects yet"}
                action={!q && <button className="btn-primary" onClick={() => setCreating(true)}>Create your first project</button>}>
                {q ? "Try a different word." : "A project holds your features, tasks, blockers and the context the AI team uses."}
              </EmptyState>
            ) : (
              <div className="overflow-x-auto">
                <table className="tbl">
                  <thead><tr><th>Project</th><th>Status</th><th className="w-48">Progress</th><th>Tasks</th><th>Blockers</th><th>Meetings</th><th>Due</th></tr></thead>
                  <tbody>
                    {list.map((p) => (
                      <tr key={p.name}>
                        <td className="max-w-xs">
                          <Link className="font-medium text-accent-dark hover:underline" to={`/projects/${enc(p.name)}`}>{p.name}</Link>
                          {p.description && <div className="line-clamp-1 text-xs text-muted">{p.description}</div>}
                        </td>
                        <td><Badge tone={statusTone(p.status)}>{label(p.status)}</Badge></td>
                        <td><ProgressBar value={p.progress} /></td>
                        <td className="tabular-nums">{p.tasks_done}/{p.task_count}</td>
                        <td className={`tabular-nums ${p.active_blockers ? "font-medium text-bad" : ""}`}>{p.active_blockers}</td>
                        <td className="tabular-nums">{p.meeting_count}</td>
                        <td className="whitespace-nowrap text-muted">{fmtDate(p.due_date) || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>
        )}
      </Loaded>

      {creating && (
        <Modal title="New project" onClose={() => setCreating(false)}>
          <ProjectForm onSubmit={create} onCancel={() => setCreating(false)} submitLabel="Create project" />
        </Modal>
      )}
    </>
  );
}
