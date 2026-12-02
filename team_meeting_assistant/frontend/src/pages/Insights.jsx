import { useState } from "react";
import { Link } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { api, fmtDateTime } from "../lib/api";
import { label } from "../lib/agents";
import { Badge, EmptyState, Loaded, PageHeader, Pulse, Section, useAsync } from "../components/ui";
import { useToast } from "../components/Toast";

const TONE = { high: "bad", medium: "warn", low: "neutral" };
const TYPE_LABEL = {
  overdue_task: "Overdue", low_progress: "Low progress", frequent_blocker: "Repeated blocker",
  stale_blocker: "Old blocker", repeated_unresolved: "Unresolved again",
};

export default function Insights() {
  const toast = useToast();
  const [project, setProject] = useState("");
  const [running, setRunning] = useState(false);
  const projects = useAsync(() => api.get("/projects"), []);
  const res = useAsync(() => api.get("/insights", { project }), [project]);

  const generate = async () => {
    setRunning(true);
    try {
      await api.post("/insights/ai", { project: project || null });
      toast.success("AI suggestions updated");
      res.reload();
    } catch (e) {
      toast.error(e);
    } finally {
      setRunning(false);
    }
  };

  return (
    <>
      <PageHeader title="AI Insights"
        subtitle="Two kinds of results, kept apart on purpose: findings checked directly against your stored data, and suggestions written by the local model.">
        <select className="input w-auto" aria-label="Project" value={project} onChange={(e) => setProject(e.target.value)}>
          <option value="">All projects</option>{(projects.data || []).map((p) => <option key={p.name}>{p.name}</option>)}
        </select>
      </PageHeader>

      <Loaded res={res}>
        {(d) => (
          <div className="space-y-6">
            <p className="text-sm text-muted">Based on {d.data_points.tasks} task{d.data_points.tasks === 1 ? "" : "s"}, {d.data_points.blockers} blocker{d.data_points.blockers === 1 ? "" : "s"} and {d.data_points.meetings} meeting{d.data_points.meetings === 1 ? "" : "s"}.</p>

            <Section title="Findings from your data" right={<Badge tone="ok">Verified against stored records</Badge>}>
              {d.findings.length === 0 ? (
                <EmptyState title="Nothing to flag">No overdue tasks, stalled features or repeated blockers were found. Add more tasks and run more meetings to give this page more to work with.</EmptyState>
              ) : (
                <ul>{d.findings.map((f, i) => (
                  <li key={i} className="flex items-start gap-3 border-b border-line px-4 py-3 text-sm last:border-0">
                    <Badge tone={TONE[f.severity]}>{label(f.severity)}</Badge>
                    <div className="min-w-0 flex-1">
                      <div className="font-medium">{f.title}</div>
                      <div className="text-muted">{f.detail}</div>
                      <div className="mt-0.5 text-xs text-faint">{TYPE_LABEL[f.type] || label(f.type)}{f.project ? ` · ${f.project}` : ""}</div>
                    </div>
                  </li>
                ))}</ul>
              )}
            </Section>

            <Section title="Suggested priorities" right={<Badge>Computed from priority, due date and blockers</Badge>}>
              {d.priorities.length === 0 ? <EmptyState title="No open tasks to rank">Create tasks and priorities will be ordered here.</EmptyState> : (
                <ol className="list-decimal space-y-2 pl-9 pr-4 py-3 text-sm">
                  {d.priorities.map((p) => (
                    <li key={p.task_id}><span className="font-medium">{p.title}</span> <span className="text-muted">· {p.project}{p.reason ? ` · ${p.reason}` : ""}</span></li>
                  ))}
                </ol>
              )}
            </Section>

            {d.task_dependencies.length > 0 && (
              <Section title="Tasks held up by blockers">
                <ul>{d.task_dependencies.map((t, i) => (
                  <li key={i} className="border-b border-line px-4 py-3 text-sm last:border-0">
                    <span className="font-medium">{t.title || t.task_title}</span>
                    <span className="text-muted"> · blocked by: {t.blocker || t.description}</span>
                  </li>
                ))}</ul>
              </Section>
            )}

            <Section title="AI suggestions" right={<Badge tone="warn">Suggestions, not verified facts</Badge>}>
              <div className="space-y-4 p-4">
                <p className="text-sm text-muted">The local model reads your open tasks and blockers and proposes priorities and possible dependencies. Treat these as ideas to check. Task numbers it makes up are discarded.</p>
                <button className="btn-primary" onClick={generate} disabled={running}><Sparkles className="h-4 w-4" /> {d.ai ? "Generate again" : "Generate AI suggestions"}</button>
                {running && <div className="flex items-center gap-2 text-sm text-muted" role="status"><Pulse /> Asking the local model. This can take a minute.</div>}
                {d.ai && (
                  <div className="space-y-4 border-t border-line pt-4">
                    <p className="text-xs text-muted">Written by {d.ai.model} on {fmtDateTime(d.ai.generated_at)}</p>
                    <div>
                      <h3 className="text-sm font-semibold">Suggested priorities</h3>
                      {d.ai.priorities.length === 0 ? <p className="mt-1 text-sm text-faint">None suggested.</p> : (
                        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm">{d.ai.priorities.map((p, i) => <li key={i}><b>{p.title}</b>{p.reason ? `: ${p.reason}` : ""}{p.task_ids.length > 0 && <span className="text-muted"> (tasks {p.task_ids.map((id) => `#${id}`).join(", ")})</span>}</li>)}</ul>
                      )}
                    </div>
                    <div>
                      <h3 className="text-sm font-semibold">Possible dependencies</h3>
                      {d.ai.dependencies.length === 0 ? <p className="mt-1 text-sm text-faint">None suggested.</p> : (
                        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm">{d.ai.dependencies.map((x, i) => <li key={i}>Task #{x.task_id} may depend on task #{x.depends_on_task_id}{x.reason ? `: ${x.reason}` : ""}</li>)}</ul>
                      )}
                    </div>
                    <Link className="text-sm text-accent-dark hover:underline" to="/tasks">Open tasks</Link>
                  </div>
                )}
              </div>
            </Section>
          </div>
        )}
      </Loaded>
    </>
  );
}
