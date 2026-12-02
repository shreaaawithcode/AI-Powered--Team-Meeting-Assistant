import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Play } from "lucide-react";
import { api } from "../lib/api";
import { AGENTS, AGENT_KEYS } from "../lib/agents";
import { ErrorNote, Field, PageHeader, Section, useAsync } from "../components/ui";
import MeetingPanel from "../components/MeetingPanel";
import { useToast } from "../components/Toast";

function NewMeetingForm({ projects, onStarted }) {
  const toast = useToast();
  const [form, setForm] = useState({ topic: "", title: "", project: "", turns: 4, participants: [], auto_summary: true });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  const toggle = (k) => set({ participants: form.participants.includes(k) ? form.participants.filter((x) => x !== k) : [...form.participants, k] });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const m = await api.post("/meetings", {
        topic: form.topic, title: form.title, project: form.project || null,
        turns: Number(form.turns), participants: form.participants, auto_summary: form.auto_summary,
      });
      toast.success("Meeting started");
      onStarted(m.id);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-4 p-4">
      <Field label="Topic or question" htmlFor="topic" hint="You can address people with @pm, @backend, @frontend or @mobile.">
        <textarea id="topic" className="input min-h-[96px]" required minLength={3} maxLength={2000} value={form.topic}
          onChange={(e) => set({ topic: e.target.value })} placeholder="For example: What is blocking the payment webhooks, and who should unblock it?" />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Project" htmlFor="project" hint="Gives the team this project's context.">
          <select id="project" className="input" value={form.project} onChange={(e) => set({ project: e.target.value })}>
            <option value="">All projects</option>
            {projects.map((p) => <option key={p.name} value={p.name}>{p.name}</option>)}
          </select>
        </Field>
        <Field label="Responses" htmlFor="turns" hint="How many replies the meeting runs for.">
          <input id="turns" type="number" min={1} max={12} className="input" value={form.turns} onChange={(e) => set({ turns: e.target.value })} />
        </Field>
      </div>
      <Field label="Meeting title (optional)" htmlFor="title">
        <input id="title" className="input" maxLength={120} value={form.title} onChange={(e) => set({ title: e.target.value })} placeholder="Defaults to the start of the topic" />
      </Field>
      <fieldset>
        <legend className="label">Who takes part</legend>
        <div className="flex flex-wrap gap-2">
          {AGENT_KEYS.map((k) => {
            const on = form.participants.includes(k);
            return (
              <label key={k} className={`flex cursor-pointer items-center gap-2 rounded-md border px-3 py-1.5 text-sm ${on ? "border-ink bg-white" : "border-line bg-white text-muted"}`}>
                <input type="checkbox" className="sr-only" checked={on} onChange={() => toggle(k)} />
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: AGENTS[k].color }} aria-hidden />
                {AGENTS[k].short}
                {on && <span className="text-xs text-muted">✓</span>}
              </label>
            );
          })}
        </div>
        <p className="hint">Leave all unchecked to include everyone. @mentions in the topic also select people.</p>
      </fieldset>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.auto_summary} onChange={(e) => set({ auto_summary: e.target.checked })} />
        Write a summary when the meeting ends
      </label>
      <ErrorNote error={error} />
      <button className="btn-primary" disabled={busy}><Play className="h-4 w-4" /> {busy ? "Starting…" : "Start meeting"}</button>
    </form>
  );
}

export default function MeetingRoom() {
  const { id } = useParams();
  const nav = useNavigate();
  const projects = useAsync(() => api.get("/projects"), []);

  return (
    <>
      <PageHeader title="AI Meeting Room"
        subtitle="Ask a question and the four AI team members discuss it one after another, using your saved project data. Every reply comes from the local model." >
        {id && <button className="btn-secondary" onClick={() => nav("/meeting")}>New meeting</button>}
      </PageHeader>
      {id ? (
        <MeetingPanel id={id} key={id} />
      ) : (
        <Section title="Start a meeting">
          <NewMeetingForm projects={projects.data || []} onStarted={(newId) => nav(`/meeting/${newId}`)} />
        </Section>
      )}
    </>
  );
}
