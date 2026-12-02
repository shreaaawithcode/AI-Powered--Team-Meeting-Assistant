import { Link } from "react-router-dom";
import { AGENTS, label, TASK_STATUS } from "../lib/agents";
import { api, fmtDateTime } from "../lib/api";
import { Badge, Loaded, PageHeader, ProgressBar, statusTone, useAsync } from "../components/ui";

function Block({ title, empty, children, show }) {
  return (
    <div>
      <h3 className="text-sm font-semibold">{title}</h3>
      {show ? children : <p className="mt-1 text-sm text-faint">{empty}</p>}
    </div>
  );
}

function Profile({ p }) {
  const a = AGENTS[p.key];
  return (
    <article className="panel overflow-hidden" aria-labelledby={`t-${p.key}`}>
      <div className="h-1" style={{ background: a.color }} aria-hidden />
      <div className="space-y-5 p-5">
        <header>
          <h2 id={`t-${p.key}`} className="text-lg font-semibold" style={{ color: a.color }}>{p.name}</h2>
          <p className="mt-1 text-sm text-muted">{p.focus}</p>
          <p className="mt-2 text-xs text-muted">{p.messages} message{p.messages === 1 ? "" : "s"} in {p.meetings} meeting{p.meetings === 1 ? "" : "s"} · {p.completed_tasks} task{p.completed_tasks === 1 ? "" : "s"} completed</p>
        </header>

        <Block title="Responsibilities" show={p.responsibilities.length} empty="None listed.">
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm">{p.responsibilities.map((r) => <li key={r}>{r}</li>)}</ul>
        </Block>

        <Block title="Expertise" show={p.expertise.length} empty="None listed.">
          <div className="mt-1.5 flex flex-wrap gap-1.5">{p.expertise.map((x) => <Badge key={x}>{x}</Badge>)}</div>
        </Block>

        <Block title={`Current tasks (${p.current_tasks.length})`} show={p.current_tasks.length} empty="No open tasks assigned.">
          <ul className="mt-1.5 space-y-1.5 text-sm">{p.current_tasks.slice(0, 5).map((t) => (
            <li key={t.id} className="flex items-start justify-between gap-2"><span>{t.title}</span><Badge tone={statusTone(t.status)}>{TASK_STATUS[t.status] || label(t.status)}</Badge></li>
          ))}</ul>
          {p.current_tasks.length > 5 && <Link className="mt-1 inline-block text-sm text-accent-dark hover:underline" to="/tasks">See all in Tasks</Link>}
        </Block>

        <Block title="Features owned" show={p.owned_features.length} empty="Owns no features yet.">
          <ul className="mt-1.5 space-y-2 text-sm">{p.owned_features.map((f) => (
            <li key={f.project + f.name}><div className="flex justify-between gap-2"><span>{f.name} <span className="text-muted">· {f.project}</span></span></div><ProgressBar value={f.progress} /></li>
          ))}</ul>
        </Block>

        <Block title="Current blockers" show={p.blockers.length} empty="No active blockers.">
          <ul className="mt-1.5 space-y-1.5 text-sm">{p.blockers.map((b) => (
            <li key={b.id} className="flex items-start gap-2"><Badge tone={statusTone(b.severity)}>{label(b.severity)}</Badge><span>{b.description} <span className="text-muted">· {b.project}</span></span></li>
          ))}</ul>
        </Block>

        <Block title="Recent contributions" show={p.recent_contributions.length} empty="Has not spoken in a meeting yet.">
          <ul className="mt-1.5 space-y-3">{p.recent_contributions.map((c, i) => (
            <li key={i} className="border-l-2 pl-3 text-sm" style={{ borderColor: a.color }}>
              <p className="line-clamp-3">{c.content}</p>
              <Link className="text-xs text-muted hover:underline" to={`/history/${c.meeting_id}`}>{c.title} · {fmtDateTime(c.created_at)}</Link>
            </li>
          ))}</ul>
        </Block>
      </div>
    </article>
  );
}

export default function Team() {
  const res = useAsync(() => api.get("/team"), []);
  return (
    <>
      <PageHeader title="AI Team" subtitle="The four AI personas that take part in your meetings. Their roles and prompts are the ones the meeting engine uses." />
      <Loaded res={res}>{(list) => <div className="grid gap-6 md:grid-cols-2">{list.map((p) => <Profile key={p.key} p={p} />)}</div>}</Loaded>
    </>
  );
}
