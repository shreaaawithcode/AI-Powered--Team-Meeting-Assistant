import { useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api } from "../lib/api";
import { AGENTS, agentColor, TASK_STATUS } from "../lib/agents";
import { EmptyState, Loaded, PageHeader, Section, useAsync } from "../components/ui";

const GRID = "#E2E6ED";
const STATUS_COLOR = { todo: "#8892A6", in_progress: "#0F766E", blocked: "#B42318", done: "#15803D" };
const tick = { fontSize: 12, fill: "#58647A" };
const shortDate = (d) => (d ? d.slice(5) : d);

function Chart({ title, note, block, children, height = 260 }) {
  return (
    <Section title={title} right={note && <span className="text-xs text-muted">{note}</span>}>
      {block.has_data ? (
        <div className="p-3" style={{ height }}>
          <ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer>
        </div>
      ) : (
        <EmptyState title="Not enough data yet">This chart fills in as you use the app. Nothing is estimated in the meantime.</EmptyState>
      )}
    </Section>
  );
}

export default function Analytics() {
  const [days, setDays] = useState(30);
  const [project, setProject] = useState("");
  const projects = useAsync(() => api.get("/projects"), []);
  const res = useAsync(() => api.get("/analytics", { days, project }), [days, project]);

  return (
    <>
      <PageHeader title="Analytics" subtitle="Charts drawn from stored tasks, meetings and blockers.">
        <select className="input w-auto" aria-label="Project" value={project} onChange={(e) => setProject(e.target.value)}>
          <option value="">All projects</option>{(projects.data || []).map((p) => <option key={p.name}>{p.name}</option>)}
        </select>
        <select className="input w-auto" aria-label="Time range" value={days} onChange={(e) => setDays(Number(e.target.value))}>
          {[7, 14, 30, 90].map((n) => <option key={n} value={n}>Last {n} days</option>)}
        </select>
      </PageHeader>

      <Loaded res={res}>
        {(a) => (
          <div className="grid gap-6 lg:grid-cols-2">
            <Chart title="Project completion" note="Average feature progress" block={a.project_completion}>
              <BarChart data={a.project_completion.data} margin={{ right: 10 }}>
                <CartesianGrid vertical={false} stroke={GRID} />
                <XAxis dataKey="project" tick={tick} />
                <YAxis domain={[0, 100]} unit="%" tick={tick} />
                <Tooltip formatter={(v) => `${v}%`} />
                <Bar isAnimationActive={false} dataKey="progress" name="Progress" fill="#0F766E" radius={[4, 4, 0, 0]} />
              </BarChart>
            </Chart>

            <Chart title="Task status" note={`${a.task_status.total} tasks`} block={a.task_status}>
              <BarChart data={a.task_status.data.map((d) => ({ ...d, name: TASK_STATUS[d.status] }))} margin={{ right: 10 }}>
                <CartesianGrid vertical={false} stroke={GRID} />
                <XAxis dataKey="name" tick={tick} />
                <YAxis allowDecimals={false} tick={tick} />
                <Tooltip />
                <Bar isAnimationActive={false} dataKey="count" name="Tasks" radius={[4, 4, 0, 0]}>
                  {a.task_status.data.map((d) => <Cell key={d.status} fill={STATUS_COLOR[d.status]} />)}
                </Bar>
              </BarChart>
            </Chart>

            <Chart title="Meetings over time" block={a.meetings_over_time}>
              <BarChart data={a.meetings_over_time.data} margin={{ right: 10 }}>
                <CartesianGrid vertical={false} stroke={GRID} />
                <XAxis dataKey="date" tickFormatter={shortDate} tick={tick} minTickGap={24} />
                <YAxis allowDecimals={false} tick={tick} />
                <Tooltip />
                <Bar isAnimationActive={false} dataKey="meetings" name="Meetings" fill="#2F5FD0" radius={[3, 3, 0, 0]} />
              </BarChart>
            </Chart>

            <Chart title="Blockers over time" block={a.blockers_over_time}>
              <LineChart data={a.blockers_over_time.data} margin={{ right: 10 }}>
                <CartesianGrid vertical={false} stroke={GRID} />
                <XAxis dataKey="date" tickFormatter={shortDate} tick={tick} minTickGap={24} />
                <YAxis allowDecimals={false} tick={tick} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line isAnimationActive={false} type="monotone" dataKey="reported" name="Reported" stroke="#B42318" strokeWidth={2} dot={false} />
                <Line isAnimationActive={false} type="monotone" dataKey="resolved" name="Resolved" stroke="#15803D" strokeWidth={2} dot={false} />
              </LineChart>
            </Chart>

            <Chart title="Task completion trend" note="Cumulative tasks completed" block={a.task_completion_trend}>
              <LineChart data={a.task_completion_trend.data} margin={{ right: 10 }}>
                <CartesianGrid vertical={false} stroke={GRID} />
                <XAxis dataKey="date" tickFormatter={shortDate} tick={tick} minTickGap={24} />
                <YAxis allowDecimals={false} tick={tick} />
                <Tooltip />
                <Line isAnimationActive={false} type="stepAfter" dataKey="cumulative" name="Completed" stroke="#0F766E" strokeWidth={2} dot={false} />
              </LineChart>
            </Chart>

            <Chart title="Team activity" note="Messages and tasks per person" block={a.team_activity}>
              <BarChart data={a.team_activity.data.map((d) => ({ ...d, name: AGENTS[d.agent].short }))} margin={{ right: 10 }}>
                <CartesianGrid vertical={false} stroke={GRID} />
                <XAxis dataKey="name" interval={0} tick={tick} />
                <YAxis allowDecimals={false} tick={tick} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar isAnimationActive={false} dataKey="messages" name="Meeting messages" radius={[4, 4, 0, 0]}>
                  {a.team_activity.data.map((d) => <Cell key={d.agent} fill={agentColor(d.agent)} />)}
                </Bar>
                <Bar isAnimationActive={false} dataKey="tasks_done" name="Tasks done" fill="#8892A6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </Chart>
          </div>
        )}
      </Loaded>
    </>
  );
}
