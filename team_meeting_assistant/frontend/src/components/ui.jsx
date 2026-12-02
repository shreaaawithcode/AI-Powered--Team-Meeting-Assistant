import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, TriangleAlert, X } from "lucide-react";
import { AGENTS } from "../lib/agents";

/* ---------- data loading ---------- */
// Runs `fn` on mount and whenever `deps` change. Exposes reload() for after-mutation refreshes.
export function useAsync(fn, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);

  const run = useCallback(async (quiet = false) => {
    if (!quiet) setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = await fnRef.current();
      if (alive.current) setState({ data, error: null, loading: false });
    } catch (error) {
      if (alive.current) setState((s) => ({ data: quiet ? s.data : null, error, loading: false }));
    }
  }, []);

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { run(); }, deps);
  return { ...state, reload: () => run(true) };
}

/* ---------- layout bits ---------- */
export function PageHeader({ title, subtitle, children }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        {subtitle && <p className="mt-1 max-w-2xl text-sm text-muted">{subtitle}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

export function Spinner({ label = "Loading" }) {
  return (
    <div className="flex items-center gap-2 py-10 text-sm text-muted" role="status">
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> {label}…
    </div>
  );
}

export function ErrorNote({ error, onRetry }) {
  if (!error) return null;
  return (
    <div className="flex items-start gap-3 rounded-lg border border-bad/30 bg-bad-soft p-4 text-sm text-bad" role="alert">
      <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <div className="flex-1">
        <p className="font-medium">{error.message || String(error)}</p>
      </div>
      {onRetry && error.status !== 404 && <button className="btn-secondary py-1" onClick={onRetry}>Try again</button>}
    </div>
  );
}

// Wraps a useAsync result: spinner, then error, then children(data).
export function Loaded({ res, children }) {
  if (res.loading && !res.data) return <Spinner />;
  if (res.error && !res.data) return <ErrorNote error={res.error} onRetry={res.reload} />;
  return children(res.data);
}

export function EmptyState({ title, children, action }) {
  return (
    <div className="px-6 py-10 text-center">
      <p className="font-medium">{title}</p>
      {children && <p className="mx-auto mt-1 max-w-md text-sm text-muted">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Section({ title, right, children, className = "" }) {
  return (
    <section className={`panel ${className}`}>
      {(title || right) && (
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold">{title}</h2>
          {right}
        </header>
      )}
      {children}
    </section>
  );
}

/* ---------- small visual elements ---------- */
const TONES = {
  neutral: "bg-paper text-muted border-line",
  ok: "bg-ok-soft text-ok border-ok/20",
  warn: "bg-warn-soft text-warn border-warn/20",
  bad: "bg-bad-soft text-bad border-bad/20",
  accent: "bg-accent-soft text-accent-dark border-accent/20",
};

export function Badge({ tone = "neutral", children }) {
  return <span className={`inline-flex items-center rounded border px-1.5 py-0.5 text-xs font-medium ${TONES[tone]}`}>{children}</span>;
}

export const statusTone = (s) =>
  ({ done: "ok", completed: "ok", achieved: "ok", resolved: "ok", approved: "ok", ready: "ok",
     in_progress: "accent", running: "accent", active: "bad", blocked: "bad", failed: "bad", missed: "bad", rejected: "neutral",
     high: "warn", critical: "bad", medium: "neutral", low: "neutral", stopped: "warn", proposed: "warn", suggested: "warn", pending: "warn" }[s] || "neutral");

export function ProgressBar({ value, tone = "accent" }) {
  const v = Math.max(0, Math.min(100, Number(value) || 0));
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-full min-w-[60px] overflow-hidden rounded-full bg-line" role="progressbar" aria-valuenow={v} aria-valuemin={0} aria-valuemax={100}>
        <div className={tone === "ok" ? "h-full bg-ok" : "h-full bg-accent"} style={{ width: `${v}%` }} />
      </div>
      <span className="w-9 text-right text-xs tabular-nums text-muted">{v}%</span>
    </div>
  );
}

export function AgentTag({ k }) {
  const a = AGENTS[k];
  if (!a) return <span className="text-sm text-faint">{k === "user" ? "You" : "Unassigned"}</span>;
  return (
    <span className="inline-flex items-center gap-1.5 text-sm">
      <span className="h-2 w-2 rounded-full" style={{ background: a.color }} aria-hidden />
      {a.short}
    </span>
  );
}

/* ---------- forms ---------- */
export function Field({ label, hint, children, htmlFor }) {
  return (
    <div>
      <label className="label" htmlFor={htmlFor}>{label}</label>
      {children}
      {hint && <p className="hint">{hint}</p>}
    </div>
  );
}

export function Modal({ title, onClose, children, wide = false }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/40 p-4 sm:p-10" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title} className={`panel w-full ${wide ? "max-w-2xl" : "max-w-lg"} shadow-xl`}>
        <header className="flex items-center justify-between border-b border-line px-5 py-3.5">
          <h2 className="font-semibold">{title}</h2>
          <button className="btn-quiet" onClick={onClose} aria-label="Close"><X className="h-4 w-4" /></button>
        </header>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}

export function ConfirmButton({ children, onConfirm, message, className = "btn-danger" }) {
  return (
    <button className={className} onClick={() => window.confirm(message) && onConfirm()}>
      {children}
    </button>
  );
}

// A row of figures separated by hairlines; wraps cleanly on narrow screens.
export function StatStrip({ children }) {
  return <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-3 lg:grid-flow-col lg:auto-cols-fr">{children}</div>;
}

export function Stat({ value, label, tone }) {
  return (
    <div className="bg-white px-5 py-4">
      <div className={`text-2xl font-semibold tabular-nums ${tone === "bad" ? "text-bad" : ""}`}>{value}</div>
      <div className="mt-0.5 text-xs text-muted">{label}</div>
    </div>
  );
}

export function Pulse() {
  return (
    <span className="inline-flex gap-1" aria-hidden>
      {[0, 1, 2].map((i) => (
        <span key={i} className="pulse-dot h-1.5 w-1.5 rounded-full bg-muted" style={{ animationDelay: `${i * 0.2}s` }} />
      ))}
    </span>
  );
}
