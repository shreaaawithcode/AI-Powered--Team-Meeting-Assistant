import { useState } from "react";
import { Pencil, Plus, Search, Trash2 } from "lucide-react";
import { api, fmtDate } from "../lib/api";
import { AGENT_KEYS, AGENTS, label, PRIORITIES, TASK_STATUS } from "../lib/agents";
import { AgentTag, Badge, EmptyState, ErrorNote, Field, Loaded, Modal, PageHeader, Section, statusTone, useAsync } from "../components/ui";
import { useToast } from "../components/Toast";

function TaskForm({ initial, projects, onSubmit, onCancel }) {
  const editing = !!initial;
  const [f, setF] = useState({ project: projects[0]?.name || "", title: "", description: "", status: "todo", priority: "medium", assignee: "", due_date: "", ...initial });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (p) => setF({ ...f, ...p });
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSubmit({ ...f, assignee: f.assignee || null, due_date: f.due_date || null });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      {!editing && (
        <Field label="Project" htmlFor="tproj">
          <select id="tproj" className="input" required value={f.project} onChange={(e) => set({ project: e.target.value })}>
            {projects.map((p) => <option key={p.name} value={p.name}>{p.name}</option>)}
          </select>
        </Field>
      )}
      <Field label="Title" htmlFor="ttitle"><input id="ttitle" className="input" required maxLength={200} value={f.title} onChange={(e) => set({ title: e.target.value })} /></Field>
      <Field label="Description" htmlFor="tdesc"><textarea id="tdesc" className="input min-h-[70px]" maxLength={2000} value={f.description} onChange={(e) => set({ description: e.target.value })} /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Status" htmlFor="tstatus">
          <select id="tstatus" className="input" value={f.status} onChange={(e) => set({ status: e.target.value })}>
            {Object.entries(TASK_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Field label="Priority" htmlFor="tprio">
          <select id="tprio" className="input" value={f.priority} onChange={(e) => set({ priority: e.target.value })}>
            {PRIORITIES.map((p) => <option key={p} value={p}>{label(p)}</option>)}
          </select>
        </Field>
        <Field label="Assigned to" htmlFor="tassign">
          <select id="tassign" className="input" value={f.assignee || ""} onChange={(e) => set({ assignee: e.target.value })}>
            <option value="">Unassigned</option>
            {AGENT_KEYS.map((k) => <option key={k} value={k}>{AGENTS[k].name}</option>)}
          </select>
        </Field>
        <Field label="Due date" htmlFor="tdue"><input id="tdue" type="date" className="input" value={f.due_date || ""} onChange={(e) => set({ due_date: e.target.value })} /></Field>
      </div>
      <ErrorNote error={error} />
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onCancel}>Cancel</button>
        <button className="btn-primary" disabled={busy}>{busy ? "Saving…" : editing ? "Save changes" : "Create task"}</button>
      </div>
    </form>
  );
}

export default function Tasks() {
  const toast = useToast();
  const [flt, setFlt] = useState({ q: "", project: "", status: "", priority: "", assignee: "", overdue: "" });
  const [modal, setModal] = useState(null); // {task?}
  const projects = useAsync(() => api.get("/projects"), []);
  const res = useAsync(() => api.get("/tasks", flt), [flt.q, flt.project, flt.status, flt.priority, flt.assignee, flt.overdue]);
  const set = (p) => setFlt({ ...flt, ...p });
  const filtered = Object.values(flt).some(Boolean);

  const create = async (body) => {
    await api.post("/tasks", body);
    toast.success("Task created");
    setModal(null);
    res.reload();
  };
  const update = (id) => async (body) => {
    const { project, ...rest } = body; // project cannot be changed
    await api.patch(`/tasks/${id}`, rest);
    toast.success("Task updated");
    setModal(null);
    res.reload();
  };
  const quickStatus = async (t, status) => {
    try {
      await api.patch(`/tasks/${t.id}`, { status });
      res.reload();
    } catch (e) {
      toast.error(e);
    }
  };
  const remove = async (t) => {
    if (!window.confirm(`Delete task "${t.title}"? This cannot be undone.`)) return;
    try {
      await api.del(`/tasks/${t.id}`);
      toast.success("Task deleted");
      res.reload();
    } catch (e) {
      toast.error(e);
    }
  };

  const hasProjects = (projects.data || []).length > 0;

  return (
    <>
      <PageHeader title="Tasks" subtitle="Assign work to the AI team members, track status and priority, and see what is overdue.">
        <button className="btn-primary" disabled={!hasProjects} title={hasProjects ? "" : "Create a project first"} onClick={() => setModal({})}><Plus className="h-4 w-4" /> New task</button>
      </PageHeader>

      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-faint" aria-hidden />
          <input className="input pl-9" placeholder="Search tasks" aria-label="Search tasks" value={flt.q} onChange={(e) => set({ q: e.target.value })} />
        </div>
        <select className="input w-auto" aria-label="Project" value={flt.project} onChange={(e) => set({ project: e.target.value })}>
          <option value="">All projects</option>{(projects.data || []).map((p) => <option key={p.name}>{p.name}</option>)}
        </select>
        <select className="input w-auto" aria-label="Status" value={flt.status} onChange={(e) => set({ status: e.target.value })}>
          <option value="">Any status</option>{Object.entries(TASK_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select className="input w-auto" aria-label="Priority" value={flt.priority} onChange={(e) => set({ priority: e.target.value })}>
          <option value="">Any priority</option>{PRIORITIES.map((p) => <option key={p} value={p}>{label(p)}</option>)}
        </select>
        <select className="input w-auto" aria-label="Assignee" value={flt.assignee} onChange={(e) => set({ assignee: e.target.value })}>
          <option value="">Anyone</option><option value="unassigned">Unassigned</option>
          {AGENT_KEYS.map((k) => <option key={k} value={k}>{AGENTS[k].short}</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm text-muted"><input type="checkbox" checked={flt.overdue === "true"} onChange={(e) => set({ overdue: e.target.checked ? "true" : "" })} /> Overdue only</label>
      </div>

      <Loaded res={res}>
        {(list) => (
          <Section>
            {list.length === 0 ? (
              <EmptyState title={filtered ? "No tasks match these filters" : "No tasks yet"}
                action={!filtered && hasProjects && <button className="btn-primary" onClick={() => setModal({})}>Create a task</button>}>
                {filtered ? "Clear a filter to see more." : hasProjects ? "Tasks can also be created from action items the AI suggests in meetings." : "Create a project first, then add tasks to it."}
              </EmptyState>
            ) : (
              <div className="overflow-x-auto">
                <table className="tbl">
                  <thead><tr><th>Task</th><th>Project</th><th>Assigned to</th><th>Priority</th><th>Due</th><th>Status</th><th /></tr></thead>
                  <tbody>
                    {list.map((t) => (
                      <tr key={t.id}>
                        <td className="max-w-sm">
                          <div className={`font-medium ${t.status === "done" ? "text-muted line-through" : ""}`}>{t.title}</div>
                          {t.origin === "ai" && <Badge tone="accent">From a meeting, approved by you</Badge>}
                        </td>
                        <td className="text-muted">{t.project}</td>
                        <td><AgentTag k={t.assignee} /></td>
                        <td><Badge tone={statusTone(t.priority)}>{label(t.priority)}</Badge></td>
                        <td className="whitespace-nowrap">{t.due_date ? <span className={t.overdue ? "font-medium text-bad" : "text-muted"}>{fmtDate(t.due_date)}{t.overdue ? " (overdue)" : ""}</span> : <span className="text-faint">—</span>}</td>
                        <td>
                          <select className="input w-auto py-1" aria-label={`Status of ${t.title}`} value={t.status} onChange={(e) => quickStatus(t, e.target.value)}>
                            {Object.entries(TASK_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                          </select>
                        </td>
                        <td className="whitespace-nowrap text-right">
                          <button className="btn-quiet" aria-label={`Edit ${t.title}`} onClick={() => setModal({ task: t })}><Pencil className="h-4 w-4" /></button>
                          <button className="btn-quiet hover:text-bad" aria-label={`Delete ${t.title}`} onClick={() => remove(t)}><Trash2 className="h-4 w-4" /></button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>
        )}
      </Loaded>

      {modal && (
        <Modal title={modal.task ? "Edit task" : "New task"} onClose={() => setModal(null)}>
          <TaskForm initial={modal.task} projects={projects.data || []} onCancel={() => setModal(null)} onSubmit={modal.task ? update(modal.task.id) : create} />
        </Modal>
      )}
    </>
  );
}
