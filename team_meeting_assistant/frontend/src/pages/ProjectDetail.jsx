import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Pencil, Plus } from "lucide-react";
import { api, enc, fmtDate } from "../lib/api";
import { AGENT_KEYS, AGENTS, label, TASK_STATUS } from "../lib/agents";
import { AgentTag, Badge, EmptyState, ErrorNote, Field, Loaded, Modal, PageHeader, ProgressBar, Section, Stat, StatStrip, statusTone, useAsync } from "../components/ui";
import { useToast } from "../components/Toast";
import { ProjectForm } from "./Projects";

function FeatureRow({ project, f, onSaved }) {
  const toast = useToast();
  const [progress, setProgress] = useState(f.progress);
  const [owner, setOwner] = useState(f.owner || "");
  const dirty = Number(progress) !== f.progress || owner !== (f.owner || "");
  const save = async () => {
    try {
      const body = {};
      if (Number(progress) !== f.progress) body.progress = Number(progress);
      if (owner !== (f.owner || "")) body.owner = owner || null;
      await api.patch(`/projects/${enc(project)}/features/${enc(f.name)}`, body);
      toast.success(`"${f.name}" updated`);
      onSaved();
    } catch (e) {
      toast.error(e);
    }
  };
  return (
    <tr>
      <td className="font-medium">{f.name}{f.blockers && <div className="text-xs font-normal text-bad">Blocker: {f.blockers}</div>}</td>
      <td><Badge tone={statusTone(f.status)}>{label(f.status)}</Badge></td>
      <td className="w-40"><ProgressBar value={f.progress} /></td>
      <td>
        <input type="number" min={0} max={100} className="input w-20 py-1" aria-label={`Progress for ${f.name}`} value={progress} onChange={(e) => setProgress(e.target.value)} />
      </td>
      <td>
        <select className="input w-auto py-1" aria-label={`Owner of ${f.name}`} value={owner} onChange={(e) => setOwner(e.target.value)}>
          <option value="">Unassigned</option>
          {AGENT_KEYS.map((k) => <option key={k} value={k}>{AGENTS[k].short}</option>)}
        </select>
      </td>
      <td>{dirty && <button className="btn-primary py-1" onClick={save}>Save</button>}</td>
    </tr>
  );
}

function AddFeature({ project, onAdded }) {
  const toast = useToast();
  const [name, setName] = useState("");
  const [owner, setOwner] = useState("");
  const [error, setError] = useState(null);
  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    try {
      await api.post(`/projects/${enc(project)}/features`, { name, owner: owner || null });
      toast.success(`Feature "${name}" added`);
      setName("");
      setOwner("");
      onAdded();
    } catch (err) {
      setError(err);
    }
  };
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2 border-t border-line p-4">
      <Field label="New feature" htmlFor="fname"><input id="fname" className="input w-64" required maxLength={80} value={name} onChange={(e) => setName(e.target.value)} /></Field>
      <Field label="Owner" htmlFor="fowner">
        <select id="fowner" className="input w-auto" value={owner} onChange={(e) => setOwner(e.target.value)}>
          <option value="">Unassigned</option>
          {AGENT_KEYS.map((k) => <option key={k} value={k}>{AGENTS[k].short}</option>)}
        </select>
      </Field>
      <button className="btn-secondary"><Plus className="h-4 w-4" /> Add feature</button>
      {error && <div className="basis-full"><ErrorNote error={error} /></div>}
    </form>
  );
}

function Milestones({ project, items, onChanged }) {
  const toast = useToast();
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");
  const add = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/projects/${enc(project)}/milestones`, { title, due_date: due || null });
      toast.success("Milestone added");
      setTitle("");
      setDue("");
      onChanged();
    } catch (err) {
      toast.error(err);
    }
  };
  const setStatus = async (m, status) => {
    try {
      await api.patch(`/milestones/${m.id}`, { status });
      onChanged();
    } catch (err) {
      toast.error(err);
    }
  };
  return (
    <Section title="Milestones">
      {items.length === 0 ? <EmptyState title="No milestones yet">Add checkpoints such as "Beta release" with a due date.</EmptyState> : (
        <ul>{items.map((m) => (
          <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3 text-sm">
            <div><span className="font-medium">{m.title}</span><span className="ml-2 text-muted">{m.due_date ? `due ${fmtDate(m.due_date)}` : "no due date"}</span></div>
            <select className="input w-auto py-1" aria-label={`Status of ${m.title}`} value={m.status} onChange={(e) => setStatus(m, e.target.value)}>
              {["open", "achieved", "missed"].map((s) => <option key={s} value={s}>{label(s)}</option>)}
            </select>
          </li>
        ))}</ul>
      )}
      <form onSubmit={add} className="flex flex-wrap items-end gap-2 border-t border-line p-4">
        <Field label="New milestone" htmlFor="mt"><input id="mt" className="input w-64" required maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} /></Field>
        <Field label="Due date" htmlFor="md"><input id="md" type="date" className="input" value={due} onChange={(e) => setDue(e.target.value)} /></Field>
        <button className="btn-secondary"><Plus className="h-4 w-4" /> Add milestone</button>
      </form>
    </Section>
  );
}

export default function ProjectDetail() {
  const { name } = useParams();
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const res = useAsync(() => api.get(`/projects/${enc(name)}`), [name]);
  const tasks = useAsync(() => api.get("/tasks", { project: name }), [name]);

  const save = async (body) => {
    await api.patch(`/projects/${enc(name)}`, { description: body.description, status: body.status, start_date: body.start_date, due_date: body.due_date });
    toast.success("Project updated");
    setEditing(false);
    res.reload();
  };

  return (
    <>
      <Link className="mb-3 inline-flex items-center gap-1 text-sm text-muted hover:text-ink" to="/projects"><ArrowLeft className="h-4 w-4" /> All projects</Link>
      <Loaded res={res}>
        {(p) => (
          <div className="space-y-6">
            <PageHeader title={p.name} subtitle={p.description || "No description yet. Add one so the AI team knows what this project is."}>
              <Badge tone={statusTone(p.status)}>{label(p.status)}</Badge>
              <button className="btn-secondary" onClick={() => setEditing(true)}><Pencil className="h-4 w-4" /> Edit</button>
              <Link className="btn-primary" to="/meeting">Discuss in a meeting</Link>
            </PageHeader>

            <StatStrip>
              <Stat value={`${p.progress}%`} label="Overall progress" />
              <Stat value={`${p.tasks_done}/${p.task_count}`} label="Tasks done" />
              <Stat value={p.active_blockers} label="Active blockers" tone={p.active_blockers ? "bad" : undefined} />
              <Stat value={p.meeting_count} label="Meetings" />
              <Stat value={fmtDate(p.due_date) || "—"} label="Due" />
            </StatStrip>

            <Section title="Features">
              {p.features.length === 0 ? <EmptyState title="No features yet">Add the first feature below, then update its progress as work moves forward.</EmptyState> : (
                <div className="overflow-x-auto">
                  <table className="tbl">
                    <thead><tr><th>Feature</th><th>Status</th><th>Progress</th><th>Set %</th><th>Owner</th><th /></tr></thead>
                    <tbody>{p.features.map((f) => <FeatureRow key={f.name + f.progress + f.owner} project={p.name} f={f} onSaved={res.reload} />)}</tbody>
                  </table>
                </div>
              )}
              <AddFeature project={p.name} onAdded={res.reload} />
            </Section>

            <Milestones project={p.name} items={p.milestones} onChanged={res.reload} />

            <Section title="Tasks" right={<Link className="text-sm text-accent-dark hover:underline" to="/tasks">Manage tasks</Link>}>
              {!tasks.data || tasks.data.length === 0 ? <EmptyState title="No tasks in this project" /> : (
                <ul>{tasks.data.slice(0, 8).map((t) => (
                  <li key={t.id} className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5 text-sm last:border-0">
                    <span className={t.status === "done" ? "text-muted line-through" : ""}>{t.title}</span>
                    <span className="flex items-center gap-3"><AgentTag k={t.assignee} /><Badge tone={statusTone(t.status)}>{TASK_STATUS[t.status] || label(t.status)}</Badge></span>
                  </li>
                ))}</ul>
              )}
            </Section>

            {editing && (
              <Modal title={`Edit ${p.name}`} onClose={() => setEditing(false)}>
                <ProjectForm initial={{ description: p.description, status: p.status, start_date: p.start_date || "", due_date: p.due_date || "" }} onSubmit={save} onCancel={() => setEditing(false)} submitLabel="Save changes" />
              </Modal>
            )}
          </div>
        )}
      </Loaded>
    </>
  );
}
