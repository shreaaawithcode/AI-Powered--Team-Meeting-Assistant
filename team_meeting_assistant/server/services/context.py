"""Builds the shared prompt context for web meetings from JSON files + live database rows."""
from typing import List, Optional

from context_loader import load_static_context
from db import Database
from server.services.common import rows

MAX_CONTEXT_CHARS = 7000


def build_meeting_context(db: Database, project: Optional[str] = None) -> str:
    static = load_static_context()
    sql, args = "SELECT name, description, status, due_date FROM projects WHERE status != 'archived'", []
    if project:
        sql += " AND name = ?"; args.append(project)
    projects = rows(db.conn.execute(sql + " ORDER BY name", args))

    parts: List[str] = ["## Projects"]
    for p in projects:
        s = static.get(p["name"], {})
        parts.append(f"### {s.get('title', p['name'])} ({p['name']}) - status: {p['status']}"
                     + (f", due {p['due_date']}" if p["due_date"] else ""))
        desc = p["description"] or s.get("description", "")
        if desc:
            parts.append(desc)
        if s.get("tech"):
            parts.append("Tech used (not a list of finished work): " + ", ".join(s["tech"]))
        parts += [f"- {n}" for n in s.get("notes", [])]
    if not projects:
        parts.append("(no projects yet)")

    names = [p["name"] for p in projects]
    ph = ",".join("?" * len(names)) or "''"

    parts.append("\n## Feature progress (from database)")
    feats = rows(db.conn.execute(
        f"SELECT project, name, status, progress, blockers FROM features WHERE project IN ({ph}) "
        "ORDER BY project, name", names))
    parts += [f"- [{f['project']}] {f['name']}: {f['status']}, {f['progress']}%"
              + (f" | blocker: {f['blockers']}" if f["blockers"] else "") for f in feats] or ["(none)"]

    parts.append("\n## Open tasks")
    tasks = rows(db.conn.execute(
        f"SELECT id, project, title, status, priority, assignee, due_date FROM tasks "
        f"WHERE status != 'done' AND project IN ({ph}) "
        "ORDER BY CASE priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, id "
        "LIMIT 25", names))
    parts += [f"- [{t['project']}] #{t['id']} {t['title']} ({t['status']}, {t['priority']} priority, "
              f"assignee: {t['assignee'] or 'unassigned'}"
              + (f", due {t['due_date']}" if t["due_date"] else "") + ")" for t in tasks] or ["(none)"]

    parts.append("\n## Active blockers")
    blockers = rows(db.conn.execute(
        f"SELECT project, feature, description, severity FROM blockers WHERE status='active' "
        f"AND project IN ({ph}) ORDER BY id DESC LIMIT 15", names))
    parts += [f"- [{b['project']}] {b['feature'] or 'general'}: {b['description']} ({b['severity']})"
              for b in blockers] or ["(none)"]

    decisions = rows(db.conn.execute(
        "SELECT d.text FROM decisions d JOIN meetings m ON m.id = d.meeting_id "
        "WHERE d.status = 'approved'" + (" AND m.project = ?" if project else "") +
        " ORDER BY d.id DESC LIMIT 5", [project] if project else []))
    if decisions:
        parts.append("\n## Recently approved decisions")
        parts += [f"- {d['text']}" for d in decisions]

    text = "\n".join(parts)
    if len(text) > MAX_CONTEXT_CHARS:
        text = text[:MAX_CONTEXT_CHARS] + "\n...(context truncated)"
    return text
