"""Mission Control: local tasks, goals and projects for Igris.

Stored in ``~/.igris/mission_control.db`` (SQLite, WAL). Voice tools and the
HUD's Missions panel share the same small API. Nothing here leaves the PC.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
import time
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from igris.core.paths import get_config_dir
from igris.server.igris_safety import request_guard

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(request_guard)])

_LOCK = threading.RLock()
_READY = False
_PRIORITIES = ("low", "normal", "high", "urgent")


def _db_path():
    return get_config_dir() / "mission_control.db"


def _now() -> float:
    return time.time()


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _ensure() -> None:
    global _READY
    if _READY:
        return
    with _LOCK:
        if _READY:
            return
        with _connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    color TEXT NOT NULL DEFAULT '#8b9dff',
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS goals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
                    target_date TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    completed_at REAL
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
                    goal_id INTEGER REFERENCES goals(id) ON DELETE SET NULL,
                    priority TEXT NOT NULL DEFAULT 'normal',
                    status TEXT NOT NULL DEFAULT 'open',
                    due_date TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    completed_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
                CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id);
                CREATE INDEX IF NOT EXISTS idx_tasks_goal ON tasks(goal_id);
                """
            )
        _READY = True


def _clean_date(raw: Any) -> str:
    """Accept YYYY-MM-DD (or an empty value); raise ValueError otherwise."""
    text = str(raw or "").strip()
    if not text:
        return ""
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError as exc:
        raise ValueError("date must be YYYY-MM-DD") from exc


def _clean_priority(raw: Any) -> str:
    value = str(raw or "normal").strip().lower()
    if value not in _PRIORITIES:
        raise ValueError(f"priority must be one of {', '.join(_PRIORITIES)}")
    return value


# -- projects --------------------------------------------------------------------


def list_projects(include_archived: bool = False) -> list[dict[str, Any]]:
    _ensure()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT p.*,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status = 'open') AS open_tasks,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status = 'done') AS done_tasks,
              (SELECT COUNT(*) FROM goals g WHERE g.project_id = p.id AND g.status = 'active') AS active_goals
            FROM projects p
            WHERE p.status = 'active' OR ?
            ORDER BY p.status = 'active' DESC, p.name COLLATE NOCASE
            """,
            (1 if include_archived else 0,),
        ).fetchall()
    return [dict(r) for r in rows]


def _find_project(conn: sqlite3.Connection, ref: Any) -> int | None:
    """Project id from an id, name (case-insensitive) or None."""
    if ref is None or str(ref).strip() == "":
        return None
    text = str(ref).strip()
    if text.isdigit():
        row = conn.execute(
            "SELECT id FROM projects WHERE id = ?", (int(text),)
        ).fetchone()
        if row:
            return int(row["id"])
    row = conn.execute(
        "SELECT id FROM projects WHERE lower(name) = lower(?) ORDER BY status = 'active' DESC, id LIMIT 1",
        (text,),
    ).fetchone()
    if row:
        return int(row["id"])
    names = [
        r["name"]
        for r in conn.execute(
            "SELECT name FROM projects ORDER BY name COLLATE NOCASE"
        ).fetchall()
    ]
    hint = (
        f" Existing projects: {', '.join(names)}."
        if names
        else " Add one first with mission_add_project."
    )
    raise ValueError(f"No project named {text!r}.{hint}")


def add_project(name: str, description: str = "", color: str = "") -> dict[str, Any]:
    _ensure()
    name = str(name or "").strip()
    if not name:
        raise ValueError("project name is required")
    now = _now()
    with _LOCK, _connect() as conn:
        existing = conn.execute(
            "SELECT * FROM projects WHERE lower(name) = lower(?) AND status = 'active'",
            (name,),
        ).fetchone()
        if existing:
            raise ValueError(f"Project {name!r} already exists (id {existing['id']}).")
        cur = conn.execute(
            "INSERT INTO projects (name, description, color, created_at, updated_at) VALUES (?,?,?,?,?)",
            (name, str(description or "").strip(), color or "#8b9dff", now, now),
        )
        row = conn.execute(
            "SELECT * FROM projects WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    return dict(row)


def update_project(project_id: int, **fields: Any) -> dict[str, Any]:
    _ensure()
    allowed = {"name", "description", "color", "status"}
    updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if "name" in updates:
        updates["name"] = str(updates["name"]).strip()
        if not updates["name"]:
            raise ValueError("project name is required")
    if "status" in updates and updates["status"] not in ("active", "archived"):
        raise ValueError("project status must be active or archived")
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        if not row:
            raise ValueError(f"No project with id {project_id}.")
        if updates:
            updates["updated_at"] = _now()
            cols = ", ".join(f"{k} = ?" for k in updates)
            conn.execute(
                f"UPDATE projects SET {cols} WHERE id = ?",
                (*updates.values(), project_id),
            )
        row = conn.execute(
            "SELECT * FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
    return dict(row)


def delete_project(project_id: int) -> bool:
    _ensure()
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT id FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        if not row:
            return False
        conn.execute(
            "UPDATE tasks SET project_id = NULL, updated_at = ? WHERE project_id = ?",
            (_now(), project_id),
        )
        conn.execute(
            "UPDATE goals SET project_id = NULL, updated_at = ? WHERE project_id = ?",
            (_now(), project_id),
        )
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    return True


# -- goals -----------------------------------------------------------------------


def _goal_rows(
    conn: sqlite3.Connection, where: str = "", params: tuple = ()
) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT g.*, p.name AS project_name,
          (SELECT COUNT(*) FROM tasks t WHERE t.goal_id = g.id) AS task_total,
          (SELECT COUNT(*) FROM tasks t WHERE t.goal_id = g.id AND t.status = 'done') AS task_done
        FROM goals g LEFT JOIN projects p ON p.id = g.project_id
        {where}
        ORDER BY g.status = 'active' DESC, g.id DESC
        """,
        params,
    ).fetchall()
    return [dict(r) for r in rows]


def list_goals(status: str = "active") -> list[dict[str, Any]]:
    _ensure()
    with _connect() as conn:
        if status in ("active", "done", "paused"):
            return _goal_rows(conn, "WHERE g.status = ?", (status,))
        return _goal_rows(conn)


def add_goal(
    title: str,
    description: str = "",
    project: Any = None,
    target_date: str = "",
) -> dict[str, Any]:
    _ensure()
    title = str(title or "").strip()
    if not title:
        raise ValueError("goal title is required")
    target = _clean_date(target_date)
    now = _now()
    with _LOCK, _connect() as conn:
        project_id = _find_project(conn, project)
        cur = conn.execute(
            "INSERT INTO goals (title, description, project_id, target_date, created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (title, str(description or "").strip(), project_id, target, now, now),
        )
        gid = cur.lastrowid
        return _goal_rows(conn, "WHERE g.id = ?", (gid,))[0]


def _find_goal(
    conn: sqlite3.Connection, goal_id: Any = None, title: Any = None
) -> sqlite3.Row:
    if goal_id not in (None, ""):
        row = conn.execute(
            "SELECT * FROM goals WHERE id = ?", (int(goal_id),)
        ).fetchone()
        if not row:
            raise ValueError(f"No goal with id {goal_id}.")
        return row
    needle = str(title or "").strip().lower()
    if not needle:
        raise ValueError("goal id or title is required")
    rows = conn.execute(
        "SELECT * FROM goals WHERE lower(title) LIKE ? ORDER BY status = 'active' DESC, id",
        (f"%{needle}%",),
    ).fetchall()
    if not rows:
        raise ValueError(f"No goal matching {title!r}.")
    if len(rows) > 1:
        opts = ", ".join(f"#{r['id']} {r['title']}" for r in rows[:5])
        raise ValueError(f"More than one goal matches: {opts}. Use the id.")
    return rows[0]


def complete_goal(goal_id: Any = None, title: Any = None) -> dict[str, Any]:
    _ensure()
    now = _now()
    with _LOCK, _connect() as conn:
        row = _find_goal(conn, goal_id, title)
        conn.execute(
            "UPDATE goals SET status = 'done', completed_at = ?, updated_at = ? WHERE id = ?",
            (now, now, row["id"]),
        )
        return _goal_rows(conn, "WHERE g.id = ?", (row["id"],))[0]


def delete_goal(goal_id: int) -> bool:
    _ensure()
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT id FROM goals WHERE id = ?", (goal_id,)).fetchone()
        if not row:
            return False
        conn.execute(
            "UPDATE tasks SET goal_id = NULL, updated_at = ? WHERE goal_id = ?",
            (_now(), goal_id),
        )
        conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
    return True


# -- tasks -----------------------------------------------------------------------


def _task_rows(
    conn: sqlite3.Connection, where: str = "", params: tuple = (), limit: int = 200
) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT t.*, p.name AS project_name, g.title AS goal_title
        FROM tasks t
        LEFT JOIN projects p ON p.id = t.project_id
        LEFT JOIN goals g ON g.id = t.goal_id
        {where}
        ORDER BY
          CASE t.status WHEN 'open' THEN 0 ELSE 1 END,
          CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END,
          CASE WHEN t.due_date = '' THEN 1 ELSE 0 END, t.due_date,
          CASE WHEN t.status = 'done' THEN -t.completed_at ELSE t.created_at END
        LIMIT ?
        """,
        (*params, max(1, min(int(limit), 500))),
    ).fetchall()
    return [dict(r) for r in rows]


def list_tasks(
    status: str = "open", project: Any = None, limit: int = 200
) -> list[dict[str, Any]]:
    _ensure()
    clauses: list[str] = []
    params: list[Any] = []
    if status in ("open", "done", "cancelled"):
        clauses.append("t.status = ?")
        params.append(status)
    elif status != "all":
        raise ValueError("status must be open, done, all or cancelled")
    with _connect() as conn:
        if project not in (None, ""):
            project_id = _find_project(conn, project)
            clauses.append("t.project_id = ?")
            params.append(project_id)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        return _task_rows(conn, where, tuple(params), limit=limit)


def add_task(
    title: str,
    notes: str = "",
    project: Any = None,
    goal: Any = None,
    priority: str = "normal",
    due_date: str = "",
) -> dict[str, Any]:
    _ensure()
    title = str(title or "").strip()
    if not title:
        raise ValueError("task title is required")
    prio = _clean_priority(priority)
    due = _clean_date(due_date)
    now = _now()
    with _LOCK, _connect() as conn:
        project_id = _find_project(conn, project)
        goal_id = None
        if goal not in (None, ""):
            if str(goal).isdigit():
                goal_id = int(_find_goal(conn, goal_id=goal)["id"])
            else:
                goal_id = int(_find_goal(conn, title=goal)["id"])
        cur = conn.execute(
            """
            INSERT INTO tasks (title, notes, project_id, goal_id, priority, due_date, created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?)
            """,
            (title, str(notes or "").strip(), project_id, goal_id, prio, due, now, now),
        )
        tid = cur.lastrowid
        return _task_rows(conn, "WHERE t.id = ?", (tid,))[0]


def _find_task(
    conn: sqlite3.Connection, task_id: Any = None, title: Any = None
) -> sqlite3.Row:
    if task_id not in (None, ""):
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (int(task_id),)
        ).fetchone()
        if not row:
            raise ValueError(f"No task with id {task_id}.")
        return row
    needle = str(title or "").strip().lower()
    if not needle:
        raise ValueError("task id or title is required")
    rows = conn.execute(
        "SELECT * FROM tasks WHERE lower(title) LIKE ? ORDER BY status = 'done', id DESC LIMIT 6",
        (f"%{needle}%",),
    ).fetchall()
    if not rows:
        raise ValueError(f"No task matching {title!r}.")
    if len(rows) > 1:
        exact = [r for r in rows if r["title"].lower() == needle]
        if len(exact) == 1:
            return exact[0]
        opts = ", ".join(f"#{r['id']} {r['title']}" for r in rows[:5])
        raise ValueError(f"More than one task matches: {opts}. Use the id.")
    return rows[0]


def update_task(task_id: int, **fields: Any) -> dict[str, Any]:
    _ensure()
    allowed = {"title", "notes", "priority", "due_date", "status", "project", "goal"}
    updates: dict[str, Any] = {}
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise ValueError(f"No task with id {task_id}.")
        for key, value in fields.items():
            if key not in allowed or value is None:
                continue
            if key == "title":
                value = str(value).strip()
                if not value:
                    raise ValueError("task title is required")
                updates["title"] = value
            elif key == "priority":
                updates["priority"] = _clean_priority(value)
            elif key == "due_date":
                updates["due_date"] = _clean_date(value)
            elif key == "status":
                if value not in ("open", "done", "cancelled"):
                    raise ValueError("status must be open, done or cancelled")
                updates["status"] = value
                updates["completed_at"] = _now() if value == "done" else None
            elif key == "project":
                updates["project_id"] = _find_project(conn, value)
            elif key == "goal":
                if value in (None, ""):
                    updates["goal_id"] = None
                elif str(value).isdigit():
                    updates["goal_id"] = int(_find_goal(conn, goal_id=value)["id"])
                else:
                    updates["goal_id"] = int(_find_goal(conn, title=value)["id"])
            else:
                updates[key] = str(value)
        if updates:
            updates["updated_at"] = _now()
            cols = ", ".join(f"{k} = ?" for k in updates)
            conn.execute(
                f"UPDATE tasks SET {cols} WHERE id = ?", (*updates.values(), task_id)
            )
        return _task_rows(conn, "WHERE t.id = ?", (task_id,))[0]


def complete_task(task_id: Any = None, title: Any = None) -> dict[str, Any]:
    _ensure()
    now = _now()
    with _LOCK, _connect() as conn:
        row = _find_task(conn, task_id, title)
        conn.execute(
            "UPDATE tasks SET status = 'done', completed_at = ?, updated_at = ? WHERE id = ?",
            (now, now, row["id"]),
        )
        return _task_rows(conn, "WHERE t.id = ?", (row["id"],))[0]


def delete_task(task_id: int) -> bool:
    _ensure()
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return True


def overview() -> dict[str, Any]:
    _ensure()
    with _connect() as conn:
        tasks_open = _task_rows(conn, "WHERE t.status = 'open'", (), limit=50)
        tasks_done = _task_rows(conn, "WHERE t.status = 'done'", (), limit=8)
        goals = _goal_rows(conn, "WHERE g.status = 'active'")
        projects = [
            dict(r)
            for r in conn.execute(
                """
            SELECT p.*,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status = 'open') AS open_tasks,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status = 'done') AS done_tasks,
              (SELECT COUNT(*) FROM goals g WHERE g.project_id = p.id AND g.status = 'active') AS active_goals
            FROM projects p WHERE p.status = 'active' ORDER BY p.name COLLATE NOCASE
            """
            ).fetchall()
        ]
        counts = {
            "open": conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE status = 'open'"
            ).fetchone()[0],
            "done": conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE status = 'done'"
            ).fetchone()[0],
            "goals": conn.execute(
                "SELECT COUNT(*) FROM goals WHERE status = 'active'"
            ).fetchone()[0],
            "projects": conn.execute(
                "SELECT COUNT(*) FROM projects WHERE status = 'active'"
            ).fetchone()[0],
        }
    return {
        "tasks_open": tasks_open,
        "tasks_done": tasks_done,
        "goals": goals,
        "projects": projects,
        "counts": counts,
    }


# -- voice tools -----------------------------------------------------------------


def _fn(
    name: str,
    desc: str,
    props: dict[str, Any] | None = None,
    required: list[str] | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {"type": "object", "properties": props or {}}
    if required:
        params["required"] = required
    return {
        "type": "function",
        "function": {"name": name, "description": desc, "parameters": params},
    }


TOOLS = [
    _fn(
        "mission_overview",
        "Summarize the user's Mission Control: open tasks, active goals and projects. Use for 'what's on my plate', 'my tasks', 'my goals'.",
    ),
    _fn(
        "mission_add_task",
        "Add a task to the user's local Mission Control task list.",
        {
            "title": {"type": "string", "description": "Short task title."},
            "notes": {"type": "string", "description": "Optional details."},
            "project": {
                "type": "string",
                "description": "Existing project name or id (optional).",
            },
            "goal": {
                "type": "string",
                "description": "Existing goal id or title (optional).",
            },
            "priority": {
                "type": "string",
                "enum": list(_PRIORITIES),
                "description": "Default normal.",
            },
            "due_date": {
                "type": "string",
                "description": "Due date as YYYY-MM-DD (optional).",
            },
        },
        ["title"],
    ),
    _fn(
        "mission_list_tasks",
        "List tasks from Mission Control, by default the open ones.",
        {
            "status": {
                "type": "string",
                "enum": ["open", "done", "all"],
                "description": "Default open.",
            },
            "project": {
                "type": "string",
                "description": "Optional project name or id filter.",
            },
        },
    ),
    _fn(
        "mission_complete_task",
        "Mark a Mission Control task as done, by task id or title.",
        {
            "id": {
                "type": "integer",
                "description": "Task id from mission_list_tasks.",
            },
            "title": {"type": "string", "description": "Task title if id is unknown."},
        },
    ),
    _fn(
        "mission_add_project",
        "Create a project in Mission Control.",
        {
            "name": {"type": "string"},
            "description": {"type": "string", "description": "Optional summary."},
        },
        ["name"],
    ),
    _fn("mission_list_projects", "List active projects with open task counts."),
    _fn(
        "mission_add_goal",
        "Add a goal in Mission Control.",
        {
            "title": {"type": "string"},
            "description": {"type": "string"},
            "project": {
                "type": "string",
                "description": "Existing project name or id (optional).",
            },
            "target_date": {
                "type": "string",
                "description": "Target date as YYYY-MM-DD (optional).",
            },
        },
        ["title"],
    ),
    _fn(
        "mission_list_goals",
        "List Mission Control goals with task progress.",
        {
            "status": {
                "type": "string",
                "enum": ["active", "done", "all"],
                "description": "Default active.",
            }
        },
    ),
    _fn(
        "mission_complete_goal",
        "Mark a Mission Control goal as done, by id or title.",
        {
            "id": {"type": "integer"},
            "title": {"type": "string"},
        },
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS}


def _format_task(t: dict[str, Any], marker: str = "-") -> str:
    bits = [f"{marker} #{t['id']} [{t.get('priority', 'normal')}] {t['title']}"]
    extra = []
    if t.get("project_name"):
        extra.append(f"project {t['project_name']}")
    if t.get("goal_title"):
        extra.append(f"goal {t['goal_title']}")
    if t.get("due_date"):
        extra.append(f"due {t['due_date']}")
    if extra:
        bits.append("(" + ", ".join(extra) + ")")
    if t.get("status") == "done":
        bits.append("[done]")
    if t.get("notes"):
        bits.append(f"— {str(t['notes'])[:160]}")
    return " ".join(bits)


def run(name: str, args: dict[str, Any], said: str) -> Any:
    args = args or {}
    try:
        if name == "mission_overview":
            ov = overview()
            c = ov["counts"]
            lines = [
                f"Open tasks: {c['open']}, done: {c['done']}, active goals: {c['goals']}, projects: {c['projects']}."
            ]
            if ov["tasks_open"]:
                lines.append("Open tasks:")
                lines += [_format_task(t) for t in ov["tasks_open"][:10]]
            if ov["goals"]:
                lines.append("Active goals:")
                for g in ov["goals"][:6]:
                    prog = (
                        f" ({g['task_done']}/{g['task_total']} tasks)"
                        if g.get("task_total")
                        else ""
                    )
                    due = f", target {g['target_date']}" if g.get("target_date") else ""
                    lines.append(f"- goal #{g['id']}: {g['title']}{prog}{due}")
            if ov["projects"]:
                lines.append(
                    "Projects: "
                    + ", ".join(
                        f"{p['name']} (id {p['id']})" for p in ov["projects"][:10]
                    )
                )
            if not (ov["tasks_open"] or ov["goals"] or ov["projects"]):
                lines.append(
                    "Mission Control is empty. Add a task or goal to get started."
                )
            return "\n".join(lines)[:3500]

        if name == "mission_add_task":
            t = add_task(
                title=args.get("title", ""),
                notes=args.get("notes", ""),
                project=args.get("project"),
                goal=args.get("goal"),
                priority=args.get("priority", "normal"),
                due_date=args.get("due_date", ""),
            )
            return f"Task added: #{t['id']} {t['title']}." + (
                f" Due {t['due_date']}." if t.get("due_date") else ""
            )

        if name == "mission_list_tasks":
            status = str(args.get("status") or "open").lower()
            tasks = list_tasks(status=status, project=args.get("project"), limit=40)
            if not tasks:
                return f"No {status if status != 'all' else ''} tasks in Mission Control.".replace(
                    "  ", " "
                )
            lines = [_format_task(t) for t in tasks]
            return (f"Tasks ({len(tasks)}):\n" + "\n".join(lines))[:3500]

        if name == "mission_complete_task":
            t = complete_task(task_id=args.get("id"), title=args.get("title"))
            return f"Completed task #{t['id']}: {t['title']}."

        if name == "mission_add_project":
            p = add_project(
                name=args.get("name", ""), description=args.get("description", "")
            )
            return f"Project created: #{p['id']} {p['name']}."

        if name == "mission_list_projects":
            projects = list_projects()
            if not projects:
                return "No projects in Mission Control yet."
            return "\n".join(
                f"- #{p['id']} {p['name']} ({p['open_tasks']} open, {p['done_tasks']} done)"
                for p in projects
            )[:2500]

        if name == "mission_add_goal":
            g = add_goal(
                title=args.get("title", ""),
                description=args.get("description", ""),
                project=args.get("project"),
                target_date=args.get("target_date", ""),
            )
            return f"Goal added: #{g['id']} {g['title']}."

        if name == "mission_list_goals":
            status = str(args.get("status") or "active").lower()
            goals = list_goals(status="all" if status == "all" else status)
            if not goals:
                return "No goals in Mission Control yet."
            return "\n".join(
                f"- #{g['id']} {g['title']} ({g['status']}"
                + (
                    f", {g['task_done']}/{g['task_total']} tasks"
                    if g.get("task_total")
                    else ""
                )
                + (f", target {g['target_date']}" if g.get("target_date") else "")
                + ")"
                for g in goals[:25]
            )[:3000]

        if name == "mission_complete_goal":
            g = complete_goal(goal_id=args.get("id"), title=args.get("title"))
            return f"Completed goal #{g['id']}: {g['title']}."

        return f"Unknown Mission Control tool {name}."
    except ValueError as exc:
        return str(exc)
    except Exception as exc:
        logger.warning("Mission Control tool %s failed: %s", name, exc)
        return f"Mission Control error: {exc}"


# -- HTTP ------------------------------------------------------------------------


class TaskIn(BaseModel):
    title: str
    notes: str = ""
    project: Any = None
    goal: Any = None
    priority: str = "normal"
    due_date: str = ""


class TaskPatch(BaseModel):
    title: str | None = None
    notes: str | None = None
    project: Any = None
    goal: Any = None
    priority: str | None = None
    due_date: str | None = None
    status: str | None = None


class GoalIn(BaseModel):
    title: str
    description: str = ""
    project: Any = None
    target_date: str = ""


class ProjectIn(BaseModel):
    name: str
    description: str = ""
    color: str = ""


class ProjectPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    color: str | None = None
    status: str | None = None


@router.get("/v1/igris/missions/overview")
def missions_overview() -> dict[str, Any]:
    return overview()


@router.get("/v1/igris/missions/tasks")
def missions_tasks(status: str = "open", project: str | None = None) -> dict[str, Any]:
    try:
        return {"tasks": list_tasks(status=status, project=project, limit=300)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/v1/igris/missions/tasks")
def missions_add_task(body: TaskIn) -> dict[str, Any]:
    try:
        return add_task(**body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/v1/igris/missions/tasks/{task_id}")
def missions_patch_task(task_id: int, body: TaskPatch) -> dict[str, Any]:
    try:
        return update_task(task_id, **body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/v1/igris/missions/tasks/{task_id}/complete")
def missions_complete_task(task_id: int) -> dict[str, Any]:
    try:
        return complete_task(task_id=task_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/v1/igris/missions/tasks/{task_id}")
def missions_delete_task(task_id: int) -> dict[str, Any]:
    return {"ok": delete_task(task_id)}


@router.get("/v1/igris/missions/goals")
def missions_goals(status: str = "all") -> dict[str, Any]:
    try:
        return {"goals": list_goals(status=status)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/v1/igris/missions/goals")
def missions_add_goal(body: GoalIn) -> dict[str, Any]:
    try:
        return add_goal(**body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/v1/igris/missions/goals/{goal_id}/complete")
def missions_complete_goal(goal_id: int) -> dict[str, Any]:
    try:
        return complete_goal(goal_id=goal_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/v1/igris/missions/goals/{goal_id}")
def missions_delete_goal(goal_id: int) -> dict[str, Any]:
    return {"ok": delete_goal(goal_id)}


@router.get("/v1/igris/missions/projects")
def missions_projects() -> dict[str, Any]:
    return {"projects": list_projects()}


@router.post("/v1/igris/missions/projects")
def missions_add_project(body: ProjectIn) -> dict[str, Any]:
    try:
        return add_project(**body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/v1/igris/missions/projects/{project_id}")
def missions_patch_project(project_id: int, body: ProjectPatch) -> dict[str, Any]:
    try:
        return update_project(project_id, **body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/v1/igris/missions/projects/{project_id}")
def missions_delete_project(project_id: int) -> dict[str, Any]:
    return {"ok": delete_project(project_id)}
