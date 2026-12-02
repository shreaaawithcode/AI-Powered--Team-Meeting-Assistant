import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  BarChart3, FolderKanban, History, LayoutDashboard, Lightbulb, ListChecks, Menu, MessagesSquare,
  Settings, TriangleAlert, Users, X,
} from "lucide-react";
import { api } from "../lib/api";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/projects", label: "Projects", icon: FolderKanban },
  { to: "/meeting", label: "AI Meeting Room", icon: MessagesSquare },
  { to: "/team", label: "AI Team", icon: Users },
  { to: "/tasks", label: "Tasks", icon: ListChecks },
  { to: "/blockers", label: "Blockers", icon: TriangleAlert },
  { to: "/history", label: "Meeting History", icon: History },
  { to: "/insights", label: "AI Insights", icon: Lightbulb },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

function OllamaStatus() {
  const [h, setH] = useState(null);
  useEffect(() => {
    let live = true;
    const check = () => api.get("/health").then((d) => live && setH(d)).catch(() => live && setH({ ollama: { ok: false }, down: true }));
    check();
    const t = setInterval(check, 20000);
    return () => { live = false; clearInterval(t); };
  }, []);
  if (!h) return null;
  const o = h.ollama || {};
  const ready = !h.down && o.ok && o.model_installed;
  const text = h.down ? "Server offline" : !o.ok ? "Ollama not running" : !o.model_installed ? `Model ${o.model} missing` : o.model;
  return (
    <div className="border-t border-line px-4 py-3 text-xs text-muted" title={o.error || ""}>
      <div className="flex items-center gap-2">
        <span className={`h-2 w-2 rounded-full ${ready ? "bg-ok" : "bg-bad"}`} aria-hidden />
        <span className="font-medium text-ink">{ready ? "Local model ready" : "Model unavailable"}</span>
      </div>
      <div className="mt-0.5 truncate pl-4">{text}</div>
    </div>
  );
}

export default function Layout() {
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  useEffect(() => setOpen(false), [loc.pathname]);

  const sidebar = (
    <nav className="flex h-full flex-col" aria-label="Main">
      <div className="px-5 py-5">
        <div className="text-base font-semibold leading-tight">Team Meeting<br />Assistant</div>
        <div className="mt-1 text-xs text-muted">Runs on your computer</div>
      </div>
      <ul className="flex-1 space-y-0.5 overflow-y-auto px-3 pb-3">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <li key={to}>
            <NavLink to={to} end={end}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors ${isActive ? "bg-accent-soft font-medium text-accent-dark" : "text-muted hover:bg-paper hover:text-ink"}`}>
              <Icon className="h-4 w-4 shrink-0" aria-hidden /> {label}
            </NavLink>
          </li>
        ))}
      </ul>
      <OllamaStatus />
    </nav>
  );

  return (
    <div className="min-h-screen lg:pl-60">
      <aside className="fixed inset-y-0 left-0 hidden w-60 border-r border-line bg-white lg:block">{sidebar}</aside>

      <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-line bg-white px-4 py-3 lg:hidden">
        <button className="btn-quiet" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
        <span className="font-semibold">Team Meeting Assistant</span>
      </header>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-ink/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 bg-white shadow-xl">
            <button className="btn-quiet absolute right-2 top-3" onClick={() => setOpen(false)} aria-label="Close menu"><X className="h-5 w-5" /></button>
            {sidebar}
          </aside>
        </div>
      )}

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <Outlet />
      </main>
    </div>
  );
}
