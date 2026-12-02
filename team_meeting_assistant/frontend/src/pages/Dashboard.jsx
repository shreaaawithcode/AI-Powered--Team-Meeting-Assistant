import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, enc, fmtDateTime } from "../lib/api";
import { AGENTS, agentColor, label } from "../lib/agents";
import { Badge, EmptyState, Loaded, PageHeader, Section, Stat, StatStrip, statusTone, useAsync } from "../components/ui";
import { useToast } from "../components/Toast";

const SEVERITY_TONE = { high: "bad", medium: "warn", low: "neutral" };

export default function Dashboard() {
  const toast = useToast();
  const res = useAsync(() => api.get("/dashboard"), []);

  const loadDemo = async () => {
    try {
      await api.post("/admin/demo-data");
      toast.success("Sample project data loaded");
      res.reload();
    } catch (e) {
      toast.error(e);
    }
  };

  return (
    <>
      <PageHeader title="Dashboard" subtitle="A live summary of your projects, meetings and team. Every number comes from the database." />
      <Loaded res={res}>
        {(d) => {
          const t = d.totals;
          const empty = t.projects === 0 && t.meetings === 0;
          if (empty) {
            return (
              <Section>
                <EmptyState title="Nothing here yet"
                  action={<div className="flex justify-center gap-2"><Link className="btn-primary" to="/projects">Create a project</Link><button className="btn-secondary" onClick={loadDemo}>Load sample data</button></div>}>
                  Create a project and run a meeting, or load clearly-labelled sample data to explore the app.
                </EmptyState>
              </Section>
            );
          }
          return (
            <div className="space-y-6">
              <StatStrip>
                <Stat value={t.projects} label="Projects" />
                <Stat value={t.meetings} label="Meetings" />
                <Stat value={t.tasks_completed} label="Tasks completed" />
                <Stat value={t.tasks_pending} label="Tasks pending" />
                <Stat value={t.active_blockers} label="Active blockers" tone={t.active_blockers ? "bad" : undefined} />
                <Stat value={`${t.features_done}/${t.features_total}`} label="Features done" />
              </StatStrip>

              {t.pending_approvals > 0 && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warn/30 bg-warn-soft px-4 py-3 text-sm">
                  <span><b>{t.pending_approvals}</b> AI suggestion{t.pending_approvals === 1 ? "" : "s"} waiting for your approval.</span>
                  <Link className="font-medium underline" to="/history">Review in Meeting History</Link>
                </div>
              )}

              <div className="grid gap-6 lg:grid-cols-2">
                <Section title="Project progress">
                  {d.project_progress.length === 0 ? <EmptyState title="No projects yet" /> : (
                    <div className="h-64 p-3">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={d.project_progress} layout="vertical" margin={{ left: 10, right: 20 }}>
                          <CartesianGrid horizontal={false} stroke="#E2E6ED" />
                          <XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 12 }} />
                          <YAxis type="category" dataKey="project" width={90} tick={{ fontSize: 12 }} />
                          <Tooltip formatter={(v) => `${v}%`} />
                          <Bar isAnimationActive={false} dataKey="progress" fill="#0F766E" radius={[0, 4, 4, 0]} name="Progress" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </Section>

                <Section title="Team activity" right={<span className="text-xs text-muted">Messages in meetings</span>}>
                  {d.team_activity.every((a) => !a.messages) ? (
                    <EmptyState title="No team activity yet">Run a meeting and each team member's contributions will show here.</EmptyState>
                  ) : (
                    <div className="h-64 p-3">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={d.team_activity.map((a) => ({ ...a, name: AGENTS[a.agent].short }))} margin={{ right: 10 }}>
                          <CartesianGrid vertical={false} stroke="#E2E6ED" />
                          <XAxis dataKey="name" interval={0} tick={{ fontSize: 12 }} />
                          <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                          <Tooltip />
                          <Bar isAnimationActive={false} dataKey="messages" name="Messages" radius={[4, 4, 0, 0]}>
                            {d.team_activity.map((a) => <Cell key={a.agent} fill={agentColor(a.agent)} />)}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </Section>
              </div>

              <div className="grid gap-6 lg:grid-cols-2">
                <Section title="Recent meetings" right={<Link className="text-sm text-accent-dark hover:underline" to="/history">All meetings</Link>}>
                  {d.recent_meetings.length === 0 ? (
                    <EmptyState title="No meetings yet" action={<Link className="btn-primary" to="/meeting">Start a meeting</Link>} />
                  ) : (
                    <ul>{d.recent_meetings.map((m) => (
                      <li key={m.id} className="flex items-start justify-between gap-3 border-b border-line px-4 py-3 last:border-0">
                        <div className="min-w-0">
                          <Link className="font-medium hover:underline" to={`/history/${m.id}`}>{m.title}</Link>
                          <div className="text-xs text-muted">{fmtDateTime(m.created_at)}{m.project ? ` · ${m.project}` : ""}</div>
                        </div>
                        <Badge tone={statusTone(m.status)}>{label(m.status)}</Badge>
                      </li>
                    ))}</ul>
                  )}
                </Section>

                <Section title="Recent project updates">
                  {d.recent_updates.length === 0 ? <EmptyState title="No updates yet" /> : (
                    <ul>{d.recent_updates.map((u, i) => (
                      <li key={i} className="border-b border-line px-4 py-3 text-sm last:border-0">
                        <div>{u.description}</div>
                        <div className="text-xs text-muted">{fmtDateTime(u.ts)}{u.project ? ` · ${u.project}` : ""}</div>
                      </li>
                    ))}</ul>
                  )}
                </Section>
              </div>

              <Section title="What the data shows" right={<Link className="text-sm text-accent-dark hover:underline" to="/insights">All insights ({d.insight_total})</Link>}>
                {d.insights.length === 0 ? (
                  <EmptyState title="No issues detected">Overdue tasks, low-progress features and repeated blockers appear here when the stored data shows them.</EmptyState>
                ) : (
                  <ul>{d.insights.map((f, i) => (
                    <li key={i} className="flex items-start gap-3 border-b border-line px-4 py-3 text-sm last:border-0">
                      <Badge tone={SEVERITY_TONE[f.severity]}>{label(f.severity)}</Badge>
                      <div><div className="font-medium">{f.title}</div><div className="text-muted">{f.detail}</div></div>
                    </li>
                  ))}</ul>
                )}
                <p className="border-t border-line px-4 py-2 text-xs text-muted">These are rule-based checks on your stored data, not predictions.</p>
              </Section>
            </div>
          );
        }}
      </Loaded>
    </>
  );
}
