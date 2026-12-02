import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Search } from "lucide-react";
import { api, fmtDateTime } from "../lib/api";
import { agentName, label } from "../lib/agents";
import { Badge, EmptyState, Loaded, PageHeader, Section, statusTone, useAsync } from "../components/ui";
import MeetingPanel from "../components/MeetingPanel";

export default function MeetingHistory() {
  const { id } = useParams();
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [project, setProject] = useState("");
  const projects = useAsync(() => api.get("/projects"), []);
  const res = useAsync(() => api.get("/meetings", { q, status, project }), [q, status, project]);

  if (id) {
    return (
      <>
        <PageHeader title="Meeting record">
          <button className="btn-secondary" onClick={() => nav("/history")}><ArrowLeft className="h-4 w-4" /> All meetings</button>
        </PageHeader>
        <MeetingPanel id={id} key={id} />
      </>
    );
  }

  return (
    <>
      <PageHeader title="Meeting History" subtitle="Every meeting is saved with its transcript, summary, decisions and action items." >
        <Link className="btn-primary" to="/meeting">New meeting</Link>
      </PageHeader>

      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-faint" aria-hidden />
          <input className="input pl-9" placeholder="Search title or topic" aria-label="Search meetings" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <select className="input w-auto" aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Any status</option>
          {["running", "completed", "stopped", "failed"].map((s) => <option key={s} value={s}>{label(s)}</option>)}
        </select>
        <select className="input w-auto" aria-label="Filter by project" value={project} onChange={(e) => setProject(e.target.value)}>
          <option value="">All projects</option>
          {(projects.data || []).map((p) => <option key={p.name} value={p.name}>{p.name}</option>)}
        </select>
      </div>

      <Loaded res={res}>
        {(list) => (
          <Section>
            {list.length === 0 ? (
              <EmptyState title={q || status || project ? "No meetings match these filters" : "No meetings yet"}
                action={!(q || status || project) && <Link className="btn-primary" to="/meeting">Start your first meeting</Link>}>
                {q || status || project ? "Clear a filter to see more." : "Meetings you run in the AI Meeting Room are saved here."}
              </EmptyState>
            ) : (
              <div className="overflow-x-auto">
                <table className="tbl">
                  <thead><tr><th>Meeting</th><th>When</th><th>Participants</th><th>Status</th><th>Decisions</th><th>Actions</th></tr></thead>
                  <tbody>
                    {list.map((m) => (
                      <tr key={m.id}>
                        <td className="max-w-xs">
                          <Link className="font-medium text-accent-dark hover:underline" to={`/history/${m.id}`}>{m.title}</Link>
                          {m.project && <div className="text-xs text-muted">{m.project}</div>}
                        </td>
                        <td className="whitespace-nowrap text-muted">{fmtDateTime(m.created_at)}</td>
                        <td className="text-muted">{m.participants.map((k) => agentName(k).split(" ")[0]).join(", ")}</td>
                        <td><Badge tone={statusTone(m.status)}>{label(m.status)}</Badge></td>
                        <td className="tabular-nums">{m.decision_count}</td>
                        <td className="tabular-nums">{m.action_item_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>
        )}
      </Loaded>
    </>
  );
}
