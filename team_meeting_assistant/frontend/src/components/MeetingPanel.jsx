import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Check, RefreshCw, Square, X } from "lucide-react";
import { api, enc, fmtDateTime, fmtTime } from "../lib/api";
import { AGENTS, AGENT_KEYS, agentName, label, PRIORITIES } from "../lib/agents";
import { Badge, ErrorNote, Pulse, Section, Spinner, statusTone } from "./ui";
import { useToast } from "./Toast";

const POLL_MS = 1500;

/* One agent message: the left rail carries the persona's colour. */
function Message({ m }) {
  const a = AGENTS[m.speaker];
  const color = a ? a.color : "#8892A6";
  return (
    <li className="flex gap-3">
      <div className="w-1 shrink-0 rounded-full" style={{ background: color }} aria-hidden />
      <div className="min-w-0 flex-1 pb-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <span className="text-sm font-semibold" style={{ color }}>{m.speaker === "user" ? "You" : agentName(m.speaker)}</span>
          <span className="text-xs text-faint">{fmtTime(m.created_at)}</span>
        </div>
        <p className="mt-1 whitespace-pre-wrap text-[15px] leading-relaxed">{m.content}</p>
      </div>
    </li>
  );
}

function ThinkingRow({ meeting, spoken }) {
  const pool = AGENT_KEYS.filter((k) => !meeting.participants.length || meeting.participants.includes(k));
  const next = pool.length ? pool[spoken % pool.length] : null;
  const a = AGENTS[next];
  return (
    <li className="flex gap-3" aria-live="polite">
      <div className="w-1 shrink-0 rounded-full bg-line" aria-hidden />
      <div className="flex items-center gap-2 py-1 text-sm text-muted">
        <Pulse />
        <span>
          {a ? <b style={{ color: a.color }}>{a.name}</b> : "The next person"} is thinking
          <span className="text-faint"> · response {Math.min(spoken + 1, meeting.turns)} of {meeting.turns}. The local model can take a minute.</span>
        </span>
      </div>
    </li>
  );
}

function List({ title, items, empty }) {
  return (
    <div>
      <h3 className="text-sm font-semibold">{title}</h3>
      {items && items.length ? (
        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm">{items.map((t, i) => <li key={i}>{t}</li>)}</ul>
      ) : (
        <p className="mt-1 text-sm text-faint">{empty}</p>
      )}
    </div>
  );
}

function Summary({ meeting }) {
  const s = meeting.summary;
  if (!s) return null;
  const contributions = Object.entries(s.contributions || {});
  return (
    <Section title="Meeting summary"
      right={<Badge tone={s.generation === "llm" ? "accent" : "warn"}>{s.generation === "llm" ? `Written by ${s.model || "local model"}` : "Basic summary: the model's output could not be read"}</Badge>}>
      <div className="space-y-5 p-4">
        <div>
          <h3 className="text-sm font-semibold">Objective</h3>
          <p className="mt-1 text-sm">{s.objective || "Not stated."}</p>
        </div>
        <div className="grid gap-5 md:grid-cols-2">
          <List title="Key discussion points" items={s.key_points} empty="Nothing recorded." />
          <List title="Unresolved questions" items={s.unresolved} empty="None raised." />
          <List title="Blockers mentioned" items={s.blockers} empty="None mentioned." />
          <List title="Suggested next steps" items={s.next_steps} empty="None suggested." />
        </div>
        {contributions.length > 0 && (
          <div>
            <h3 className="text-sm font-semibold">Who contributed what</h3>
            <ul className="mt-1.5 space-y-1.5 text-sm">
              {contributions.map(([k, v]) => (
                <li key={k}><b style={{ color: AGENTS[k]?.color }}>{agentName(k)}:</b> {v}</li>
              ))}
            </ul>
          </div>
        )}
        <p className="text-xs text-muted">Generated from this transcript. Check it before relying on it.</p>
      </div>
    </Section>
  );
}

/* Everything the AI proposes is shown here and does nothing until a person approves it. */
function Approvals({ meeting, refresh }) {
  const toast = useToast();
  const [busy, setBusy] = useState(null);
  const [projects, setProjects] = useState([]);
  const [chosen, setChosen] = useState({});
  const [priority, setPriority] = useState({});

  const needsProject = !meeting.project && meeting.action_items.some((i) => i.status === "suggested");
  useEffect(() => {
    if (needsProject) api.get("/projects").then(setProjects).catch(() => {});
  }, [needsProject]);

  const act = async (key, path, body, done) => {
    setBusy(key);
    try {
      await api.post(path, body);
      toast.success(done);
      await refresh();
    } catch (e) {
      toast.error(e);
    } finally {
      setBusy(null);
    }
  };

  const { decisions, action_items: actions, suggestions } = meeting;
  if (!decisions.length && !actions.length && !suggestions.length) return null;

  const Row = ({ children, status, buttons }) => (
    <li className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-4 py-3 last:border-b-0">
      <div className="min-w-0 flex-1 text-sm">{children}</div>
      <div className="flex items-center gap-2">
        <Badge tone={statusTone(status)}>{label(status)}</Badge>
        {buttons}
      </div>
    </li>
  );
  const Buttons = ({ k, base, body, doneText, show }) =>
    show ? (
      <>
        <button className="btn-primary py-1" disabled={busy === k} onClick={() => act(k, `${base}/approve`, body, doneText)}><Check className="h-3.5 w-3.5" /> Approve</button>
        <button className="btn-secondary py-1" disabled={busy === k} onClick={() => act(k, `${base}/reject`, {}, "Rejected")}><X className="h-3.5 w-3.5" /> Reject</button>
      </>
    ) : null;

  return (
    <Section title="Needs your approval" right={<span className="text-xs text-muted">AI suggestions only. Nothing changes until you approve.</span>}>
      {decisions.length > 0 && (
        <div>
          <h3 className="border-b border-line bg-paper px-4 py-1.5 text-xs font-medium text-muted">Decisions</h3>
          <ul>{decisions.map((d) => (
            <Row key={d.id} status={d.status} buttons={<Buttons k={`d${d.id}`} base={`/decisions/${d.id}`} body={{}} doneText="Decision approved" show={d.status === "proposed"} />}>{d.text}</Row>
          ))}</ul>
        </div>
      )}
      {actions.length > 0 && (
        <div>
          <h3 className="border-b border-line bg-paper px-4 py-1.5 text-xs font-medium text-muted">Action items (approving creates a task)</h3>
          <ul>{actions.map((a) => {
            const pending = a.status === "suggested";
            const project = meeting.project || chosen[a.id];
            return (
              <Row key={a.id} status={a.status}
                buttons={pending ? (
                  <>
                    <select className="input w-auto py-1" aria-label="Priority" value={priority[a.id] || "medium"} onChange={(e) => setPriority({ ...priority, [a.id]: e.target.value })}>
                      {PRIORITIES.map((p) => <option key={p} value={p}>{label(p)}</option>)}
                    </select>
                    {!meeting.project && (
                      <select className="input w-auto py-1" aria-label="Project for task" value={chosen[a.id] || ""} onChange={(e) => setChosen({ ...chosen, [a.id]: e.target.value })}>
                        <option value="">Project…</option>
                        {projects.map((p) => <option key={p.name} value={p.name}>{p.name}</option>)}
                      </select>
                    )}
                    <button className="btn-primary py-1" disabled={busy === `a${a.id}` || !project}
                      onClick={() => act(`a${a.id}`, `/action-items/${a.id}/approve`, { project: project || null, priority: priority[a.id] || "medium" }, "Task created")}>
                      <Check className="h-3.5 w-3.5" /> Approve
                    </button>
                    <button className="btn-secondary py-1" disabled={busy === `a${a.id}`} onClick={() => act(`a${a.id}`, `/action-items/${a.id}/reject`, {}, "Rejected")}><X className="h-3.5 w-3.5" /> Reject</button>
                  </>
                ) : a.task_id ? <Link className="text-sm text-accent-dark underline" to="/tasks">View task</Link> : null}>
                {a.text} {a.role && <span className="text-muted">· for {agentName(a.role)}</span>}
              </Row>
            );
          })}</ul>
        </div>
      )}
      {suggestions.length > 0 && (
        <div>
          <h3 className="border-b border-line bg-paper px-4 py-1.5 text-xs font-medium text-muted">Progress and blocker updates spotted in the discussion</h3>
          <ul>{suggestions.map((s) => (
            <Row key={s.id} status={s.status} buttons={<Buttons k={`s${s.id}`} base={`/suggestions/${s.id}`} body={{}} doneText={s.kind === "progress" ? "Progress updated" : "Blocker recorded"} show={s.status === "pending"} />}>
              {s.kind === "progress"
                ? <>Set <b>{s.feature}</b> to <b>{s.value}%</b></>
                : <>Record blocker on <b>{s.feature}</b>: {s.value}</>}
              <span className="text-muted"> · suggested by {agentName(s.source)}{s.project ? ` · ${s.project}` : ""}</span>
            </Row>
          ))}</ul>
        </div>
      )}
    </Section>
  );
}

/* Live view of one meeting: polls while it runs, then shows summary and approvals. */
export default function MeetingPanel({ id, onChange }) {
  const toast = useToast();
  const [meeting, setMeeting] = useState(null);
  const [error, setError] = useState(null);
  const [stopping, setStopping] = useState(false);
  const [summarising, setSummarising] = useState(false);
  const messages = useRef([]);
  const [, force] = useState(0);
  const timer = useRef(null);
  const alive = useRef(true);

  const lastSeq = () => (messages.current.length ? messages.current[messages.current.length - 1].seq : -1);

  const load = useCallback(async () => {
    try {
      const m = await api.get(`/meetings/${id}`, { after: lastSeq() });
      if (!alive.current) return null;
      const known = new Set(messages.current.map((x) => x.seq));
      messages.current = [...messages.current, ...(m.messages || []).filter((x) => !known.has(x.seq))];
      setMeeting(m);
      setError(null);
      force((n) => n + 1);
      return m;
    } catch (e) {
      if (alive.current) setError(e);
      return null;
    }
  }, [id]);

  useEffect(() => {
    alive.current = true;
    messages.current = [];
    setMeeting(null);
    setError(null);
    const tick = async () => {
      const m = await load();
      if (!alive.current) return;
      if (m === null) {
        // keep retrying only if we already had the meeting (e.g. server briefly unreachable)
        if (messages.current.length) timer.current = setTimeout(tick, POLL_MS * 2);
        return;
      }
      if (m.status === "running" || m.summary_status === "pending") timer.current = setTimeout(tick, POLL_MS);
      else if (onChange) onChange(m);
    };
    tick();
    return () => { alive.current = false; clearTimeout(timer.current); };
  }, [id, load]); // eslint-disable-line react-hooks/exhaustive-deps

  if (error && !meeting) return <ErrorNote error={error} onRetry={load} />;
  if (!meeting) return <Spinner label="Opening meeting" />;

  const running = meeting.status === "running";
  const spoken = messages.current.filter((m) => m.speaker !== "user").length;

  const stop = async () => {
    setStopping(true);
    try {
      await api.post(`/meetings/${id}/stop`);
      toast.success("Stopping after the current response");
    } catch (e) {
      toast.error(e);
    } finally {
      setStopping(false);
    }
  };

  const summarise = async () => {
    setSummarising(true);
    try {
      await api.post(`/meetings/${id}/summary`);
      await load();
      toast.success("Summary generated");
    } catch (e) {
      toast.error(e);
    } finally {
      setSummarising(false);
    }
  };

  return (
    <div className="space-y-5">
      <Section
        title={meeting.title}
        right={
          <div className="flex items-center gap-2">
            <Badge tone={statusTone(meeting.status)}>{label(meeting.status)}</Badge>
            {running && <button className="btn-danger py-1" onClick={stop} disabled={stopping}><Square className="h-3.5 w-3.5" /> Stop meeting</button>}
          </div>
        }>
        <div className="border-b border-line px-4 py-2.5 text-xs text-muted">
          {fmtDateTime(meeting.created_at)}
          {meeting.project && <> · Project: <Link className="underline" to={`/projects/${enc(meeting.project)}`}>{meeting.project}</Link></>}
          {meeting.model && <> · Model: {meeting.model}</>}
          <> · Participants: {meeting.participants.map(agentName).join(", ")}</>
        </div>

        {meeting.status === "failed" && meeting.error && (
          <div className="p-4"><ErrorNote error={{ message: meeting.error }} /></div>
        )}
        {meeting.status === "stopped" && <p className="px-4 pt-4 text-sm text-warn">You stopped this meeting early.</p>}

        <ol className="space-y-4 p-4" aria-label="Transcript">
          {messages.current.map((m) => <Message key={m.seq} m={m} />)}
          {running && <ThinkingRow meeting={meeting} spoken={spoken} />}
        </ol>
      </Section>

      {meeting.summary_status === "pending" && !meeting.summary && !running && (
        <div className="panel flex items-center gap-2 p-4 text-sm text-muted" role="status"><Pulse /> Writing the summary from the transcript…</div>
      )}
      {meeting.summary_status === "failed" && !meeting.summary && !running && (
        <div className="panel p-4"><ErrorNote error={{ message: "The summary could not be generated." }} /></div>
      )}
      <Summary meeting={meeting} />
      {!running && spoken > 0 && (
        <div>
          <button className="btn-secondary" onClick={summarise} disabled={summarising}>
            <RefreshCw className={`h-4 w-4 ${summarising ? "animate-spin" : ""}`} />
            {meeting.summary ? "Regenerate summary" : "Generate summary"}
          </button>
        </div>
      )}
      <Approvals meeting={meeting} refresh={async () => { await load(); if (onChange) onChange(meeting); }} />
    </div>
  );
}
