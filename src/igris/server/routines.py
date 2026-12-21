"""Teachable Routines (Talon 2.0): record a sequence of actions once, replay by voice.

While a routine is being recorded in a conversation, successful calls to
replayable tools are stored as steps. Running a routine replays those tools
in order, skipping steps denied in Permission Center, and returns a summary.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from igris.core.paths import get_config_dir
from igris.server.igris_safety import request_guard

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(request_guard)])

REPLAYABLE = frozenset(
    {
        "open_app",
        "open_website",
        "media_control",
        "set_brightness",
        "browser_open",
        "autopilot_run_briefing",
        "mission_overview",
        "connector_status",
        "rss_latest",
        "second_brain_search",
        "artifact_list",
        "research_status",
    }
)
_LOCK = threading.RLock()
_CTX = threading.local()
_RECORDING: dict[str, dict[str, Any]] = {}
_READY = False


def set_conversation(conv: str) -> None:
    _CTX.conv = conv


def _connect() -> sqlite3.Connection:
    path = get_config_dir() / "routines.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure() -> None:
    global _READY
    if _READY:
        return
    with _LOCK:
        if _READY:
            return
        with _connect() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS routines (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                    steps TEXT NOT NULL DEFAULT '[]', created_at REAL NOT NULL, updated_at REAL NOT NULL,
                    run_count INTEGER NOT NULL DEFAULT 0, last_run_at REAL NOT NULL DEFAULT 0, last_result TEXT NOT NULL DEFAULT ''
                )"""
            )
        _READY = True


def _row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    try:
        data["steps"] = json.loads(data.get("steps") or "[]")
    except ValueError:
        data["steps"] = []
    return data


def list_routines() -> list[dict[str, Any]]:
    _ensure()
    with _connect() as conn:
        return [
            _row(r)
            for r in conn.execute("SELECT * FROM routines ORDER BY id").fetchall()
        ]


def get_routine(routine_id: int) -> dict[str, Any]:
    _ensure()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM routines WHERE id = ?", (int(routine_id),)
        ).fetchone()
    if not row:
        raise ValueError(f"No routine with id {routine_id}.")
    return _row(row)


def resolve_routine(ref: Any) -> dict[str, Any]:
    _ensure()
    text = str(ref or "").strip()
    if not text:
        raise ValueError("routine name or id is required")
    routines = list_routines()
    if text.lstrip("#").isdigit():
        for r in routines:
            if r["id"] == int(text.lstrip("#")):
                return r
    low = text.lower()
    exact = [r for r in routines if r["name"].lower() == low]
    matches = exact or [r for r in routines if low in r["name"].lower()]
    if not matches:
        have = ", ".join(r["name"] for r in routines) or "none yet"
        raise ValueError(f"No routine matching {text!r} (routines: {have}).")
    if len(matches) > 1:
        raise ValueError(
            "More than one routine matches: "
            + ", ".join(f"#{r['id']} {r['name']}" for r in matches)
            + ". Use the id."
        )
    return matches[0]


def _clean_steps(steps: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not isinstance(steps, list):
        raise ValueError("steps must be a list")
    for step in steps:
        if not isinstance(step, dict):
            continue
        tool = str(step.get("tool") or "").strip()
        if tool not in REPLAYABLE:
            raise ValueError(f"Tool {tool!r} cannot be used in a routine.")
        args = step.get("args") if isinstance(step.get("args"), dict) else {}
        out.append({"tool": tool, "args": args})
    if not out:
        raise ValueError("A routine needs at least one step.")
    return out


def save_routine(
    name: str, steps: Any, description: str = "", routine_id: int | None = None
) -> dict[str, Any]:
    _ensure()
    name = str(name or "").strip()[:80]
    if len(name) < 2:
        raise ValueError("Routine name must be at least 2 characters.")
    clean = _clean_steps(steps)
    now = time.time()
    with _LOCK, _connect() as conn:
        if routine_id is not None:
            if not conn.execute(
                "SELECT id FROM routines WHERE id = ?", (int(routine_id),)
            ).fetchone():
                raise ValueError(f"No routine with id {routine_id}.")
            conn.execute(
                "UPDATE routines SET name=?, description=?, steps=?, updated_at=? WHERE id=?",
                (
                    name,
                    str(description or "").strip()[:300],
                    json.dumps(clean),
                    now,
                    int(routine_id),
                ),
            )
            rid = int(routine_id)
        else:
            dup = conn.execute(
                "SELECT id FROM routines WHERE lower(name) = lower(?)", (name,)
            ).fetchone()
            if dup:
                raise ValueError(f"A routine named {name!r} already exists.")
            cur = conn.execute(
                "INSERT INTO routines (name, description, steps, created_at, updated_at) VALUES (?,?,?,?,?)",
                (
                    name,
                    str(description or "").strip()[:300],
                    json.dumps(clean),
                    now,
                    now,
                ),
            )
            rid = cur.lastrowid
        conn.commit()
    return get_routine(rid)


def delete_routine(routine_id: int) -> bool:
    _ensure()
    with _LOCK, _connect() as conn:
        cur = conn.execute("DELETE FROM routines WHERE id = ?", (int(routine_id),))
        conn.commit()
        return cur.rowcount > 0


def start_recording(conv: str, name: str, description: str = "") -> str:
    _ensure()
    name = str(name or "").strip()[:80]
    if len(name) < 2:
        raise ValueError("Routine name must be at least 2 characters.")
    with _LOCK:
        existing = next(
            (r for r in list_routines() if r["name"].lower() == name.lower()), None
        )
        _RECORDING[conv] = {
            "name": name,
            "description": str(description or "")[:300],
            "steps": [],
            "routine_id": existing["id"] if existing else None,
        }
    return f"Teaching routine '{name}'. Do the actions you want me to learn, then say 'save the routine'."


def stop_recording(conv: str, cancel: bool = False) -> str:
    with _LOCK:
        rec = _RECORDING.pop(conv, None)
    if not rec:
        return "I'm not recording a routine right now."
    if cancel:
        return f"Cancelled recording '{rec['name']}'."
    if not rec["steps"]:
        return f"No replayable actions were recorded for '{rec['name']}'. Try opening an app or asking for a briefing, then save."
    routine = save_routine(
        rec["name"], rec["steps"], rec["description"], routine_id=rec.get("routine_id")
    )
    names = ", ".join(s["tool"] for s in routine["steps"])
    return f"Saved routine '{routine['name']}' with {len(routine['steps'])} step{'s' if len(routine['steps']) != 1 else ''}: {names}."


def note_tool_call(conv: str, name: str, args: dict[str, Any], result: Any) -> None:
    """Called by the brain after a tool runs: record replayable actions while recording."""
    if name not in REPLAYABLE:
        return
    text = str(result or "")
    if text.startswith(
        (
            "Tool failed",
            "Denied:",
            "Unknown tool",
            "Prepared but NOT done",
            "Permission Center",
        )
    ):
        return
    with _LOCK:
        rec = _RECORDING.get(conv)
        if not rec:
            return
        step = {"tool": name, "args": dict(args or {})}
        # Avoid immediate duplicates (e.g. retried calls).
        if not rec["steps"] or rec["steps"][-1] != step:
            rec["steps"].append(step)


def recording_status(conv: str) -> dict[str, Any] | None:
    with _LOCK:
        rec = _RECORDING.get(conv)
        return {"name": rec["name"], "steps": len(rec["steps"])} if rec else None


def run_routine(ref: Any) -> str:
    from igris.server import igris_brain, permissions

    routine = resolve_routine(ref)
    lines: list[str] = []
    ran = 0
    for idx, step in enumerate(routine["steps"], 1):
        tool = step["tool"]
        args = step.get("args") or {}
        if tool not in REPLAYABLE:
            lines.append(f"{idx}. {tool} — skipped (not replayable)")
            continue
        if permissions.policy(tool) == "deny":
            lines.append(f"{idx}. {tool} — skipped (denied in Permission Center)")
            continue
        module = next(
            (m for m in igris_brain._modules() if tool in getattr(m, "NAMES", set())),
            None,
        )
        if module is None:
            lines.append(f"{idx}. {tool} — skipped (not available)")
            continue
        try:
            out = module.run(tool, args, "")
            if isinstance(out, dict):
                out = (
                    out.get("confirm")
                    or out.get("final")
                    or json.dumps(out, default=str)
                )
            out = str(out)
        except Exception as exc:
            out = f"error: {exc}"
        ran += 1
        first = " ".join(out.split())[:220]
        lines.append(f"{idx}. {tool} → {first}")
    summary = "\n".join(lines)
    with _LOCK, _connect() as conn:
        conn.execute(
            "UPDATE routines SET run_count = run_count + 1, last_run_at = ?, last_result = ? WHERE id = ?",
            (time.time(), summary[:400], routine["id"]),
        )
        conn.commit()
    head = f"Ran routine '{routine['name']}' ({ran}/{len(routine['steps'])} steps):"
    return (head + "\n" + summary)[:3000]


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
        "routine_start_recording",
        "Start teaching a new voice routine: actions the user does next are recorded. Use when the user says 'teach a routine called Work Mode' or 'record a routine'.",
        {
            "name": {"type": "string", "description": "Routine name, e.g. Work Mode."},
            "description": {"type": "string", "description": "Optional description."},
        },
        ["name"],
    ),
    _fn(
        "routine_stop_recording",
        "Finish and save the routine being recorded (or cancel it).",
        {
            "cancel": {
                "type": "boolean",
                "description": "Set true to discard the recording instead of saving.",
            }
        },
    ),
    _fn("routine_list", "List the user's teachable routines."),
    _fn(
        "routine_run",
        "Run a saved routine by name or id (e.g. 'run Work Mode').",
        {"name": {"type": "string", "description": "Routine name or id."}},
        ["name"],
    ),
    _fn(
        "routine_delete",
        "Delete a saved routine by name or id.",
        {"name": {"type": "string", "description": "Routine name or id."}},
        ["name"],
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS}


def _format(r: dict[str, Any]) -> str:
    steps = ", ".join(s["tool"].replace("_", " ") for s in r["steps"][:6])
    tail = (
        f" · last run {time.strftime('%d %b %H:%M', time.localtime(r['last_run_at']))}"
        if r["last_run_at"]
        else ""
    )
    return f"- #{r['id']} {r['name']} ({len(r['steps'])} steps: {steps}{'…' if len(r['steps']) > 6 else ''}){tail}"


def run(name: str, args: dict[str, Any], said: str) -> Any:
    args = args or {}
    conv = getattr(_CTX, "conv", "") or "voice"
    try:
        if name == "routine_start_recording":
            return start_recording(
                conv, str(args.get("name") or ""), str(args.get("description") or "")
            )
        if name == "routine_stop_recording":
            return stop_recording(conv, cancel=bool(args.get("cancel")))
        if name == "routine_list":
            routines = list_routines()
            if not routines:
                return "No routines yet. Say 'teach a routine called Work Mode', do a few actions, then say 'save the routine'."
            return ("Your routines:\n" + "\n".join(_format(r) for r in routines))[:3000]
        if name == "routine_run":
            return run_routine(args.get("name") or args.get("id"))
        if name == "routine_delete":
            r = resolve_routine(args.get("name") or args.get("id"))
            delete_routine(r["id"])
            return f"Deleted routine '{r['name']}'."
        return f"Unknown routine tool {name}."
    except ValueError as exc:
        return str(exc)
    except Exception as exc:
        logger.warning("Routine tool %s failed: %s", name, exc)
        return f"Routine error: {exc}"


# -- HTTP ------------------------------------------------------------------------


class RoutineBody(BaseModel):
    name: str
    description: str = ""
    steps: list[dict[str, Any]] | None = None


@router.get("/v1/igris/routines")
def routines_list() -> dict[str, Any]:
    return {"routines": list_routines()}


@router.post("/v1/igris/routines")
def routines_create(body: RoutineBody) -> dict[str, Any]:
    try:
        return save_routine(body.name, body.steps or [], body.description)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/v1/igris/routines/{routine_id}/run")
def routines_run(routine_id: int) -> dict[str, Any]:
    try:
        r = get_routine(routine_id)
        return {"ok": True, "text": run_routine(r["id"])}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/v1/igris/routines/{routine_id}")
def routines_delete(routine_id: int) -> dict[str, Any]:
    return {"ok": delete_routine(routine_id)}
