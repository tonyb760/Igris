"""Proactive Autopilot: local triggers that watch and act for Igris.

Rules live in ``~/.igris/autopilot.db`` (SQLite). A background thread checks
due rules, and notifications go through the same event queue the desktop app
speaks/notifies (plus Telegram when configured). Background actions are
deliberately limited to safe built-ins: notify, add a Mission Control task, or
generate a briefing. Anything with wider side effects still needs a direct
request and the Permission Center / confirmation gates.

Rule kinds:
- ``schedule``: at HH:MM on chosen weekdays (``daily`` / ``weekdays`` / ``weekends`` / day list)
- ``interval``: every N minutes
- ``email``: new unread Gmail messages matching from / subject / keyword filters
- ``web_watch``: a web page's text changed, or a keyword appeared on it

Actions: ``notify``, ``add_task``, ``briefing``. Web pages and emails are
treated as untrusted data and never become instructions.
"""

from __future__ import annotations

import hashlib
import html as _html
import json
import logging
import os
import re
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from datetime import time as dtime
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from igris.core.paths import get_config_dir
from igris.server.igris_safety import request_guard

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(request_guard)])

KINDS = ("schedule", "interval", "email", "web_watch")
ACTION_TYPES = ("notify", "add_task", "briefing")
PRIORITIES = ("low", "normal", "high", "urgent")
DEFAULT_CHECK_MINUTES = 5
MAX_WEB_BYTES = 800_000
MAX_RUNS_KEPT = 500

_LOCK = threading.RLock()
_TICK_LOCK = threading.Lock()
_READY = False
_STARTED = False

_DAY_NAMES = {
    "mon": 0,
    "monday": 0,
    "tue": 1,
    "tues": 1,
    "tuesday": 1,
    "wed": 2,
    "wednesday": 2,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "thursday": 3,
    "fri": 4,
    "friday": 4,
    "sat": 5,
    "saturday": 5,
    "sun": 6,
    "sunday": 6,
}
_DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


# -- database --------------------------------------------------------------------


def db_path():
    return get_config_dir() / "autopilot.db"


def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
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
                CREATE TABLE IF NOT EXISTS rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    config TEXT NOT NULL DEFAULT '{}',
                    action TEXT NOT NULL DEFAULT '{}',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    last_run_at REAL NOT NULL DEFAULT 0,
                    last_checked_at REAL NOT NULL DEFAULT 0,
                    last_result TEXT NOT NULL DEFAULT '',
                    last_error TEXT NOT NULL DEFAULT '',
                    run_count INTEGER NOT NULL DEFAULT 0,
                    state TEXT NOT NULL DEFAULT '{}',
                    next_run_at REAL NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rule_id INTEGER NOT NULL,
                    ts REAL NOT NULL,
                    trigger TEXT NOT NULL DEFAULT 'schedule',
                    ok INTEGER NOT NULL DEFAULT 1,
                    result TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_autopilot_runs ON runs(rule_id, ts);
                """
            )
        _READY = True


def _tick_seconds() -> float:
    raw = os.environ.get("IGRIS_AUTOPILOT_TICK", "15")
    try:
        return max(1.0, min(300.0, float(raw)))
    except (TypeError, ValueError):
        return 15.0


def _parse_json(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        data = json.loads(raw or "{}")
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError):
        return {}


# -- validation helpers ----------------------------------------------------------


def _parse_hhmm(raw: Any) -> str:
    text = str(raw or "").strip().lower()
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text)
    if not m:
        raise ValueError("time must be HH:MM (24-hour), e.g. 07:30")
    hour = int(m.group(1))
    minute = int(m.group(2) or 0)
    ampm = m.group(3)
    if ampm:
        if hour < 1 or hour > 12:
            raise ValueError("12-hour time must be between 1 and 12")
        hour = hour % 12 + (12 if ampm == "pm" else 0)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("time must be HH:MM (24-hour), e.g. 07:30")
    return f"{hour:02d}:{minute:02d}"


def _parse_days(raw: Any) -> list[int]:
    if (
        raw is None
        or raw == ""
        or str(raw).strip().lower() in ("daily", "every day", "everyday", "all")
    ):
        return list(range(7))
    text = str(raw).strip().lower()
    if text in ("weekdays", "weekday", "workdays"):
        return [0, 1, 2, 3, 4]
    if text in ("weekends", "weekend"):
        return [5, 6]
    tokens = raw if isinstance(raw, list) else re.split(r"[\s,/]+", text)
    days: set[int] = set()
    for token in tokens:
        tok = str(token).strip().lower()
        if not tok:
            continue
        if tok in _DAY_NAMES:
            days.add(_DAY_NAMES[tok])
        elif tok.isdigit() and 0 <= int(tok) <= 6:
            days.add(int(tok))
        else:
            raise ValueError(
                f"days must be 'daily', 'weekdays', 'weekends' or a day list like 'mon,wed,fri' (got {token!r})"
            )
    if not days:
        raise ValueError("choose at least one day")
    return sorted(days)


def _minutes(
    raw: Any, default: float, name: str, lo: float = 1, hi: float = 1440
) -> float:
    if raw in (None, ""):
        return float(default)
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number of minutes") from exc
    if value != value or value <= 0:  # NaN or non-positive
        raise ValueError(f"{name} must be a positive number of minutes")
    return max(float(lo), min(float(hi), value))


def _normalize_config(kind: str, config: Any) -> dict[str, Any]:
    kind = str(kind or "").strip().lower()
    if kind not in KINDS:
        raise ValueError(f"trigger kind must be one of {', '.join(KINDS)}")
    cfg = _parse_json(config if config is not None else {})
    if kind == "schedule":
        at = _parse_hhmm(cfg.get("at"))
        days = _parse_days(cfg.get("days", "daily"))
        return {"at": at, "days": days}
    if kind == "interval":
        return {
            "every_minutes": _minutes(
                cfg.get("every_minutes"), 60, "every_minutes", 1, 10080
            )
        }
    if kind == "email":
        out = {
            "from": str(cfg.get("from") or "").strip()[:120],
            "subject": str(cfg.get("subject") or "").strip()[:120],
            "keyword": str(cfg.get("keyword") or "").strip()[:120],
            "check_minutes": _minutes(
                cfg.get("check_minutes"),
                DEFAULT_CHECK_MINUTES,
                "check_minutes",
                1,
                1440,
            ),
        }
        return out
    # web_watch
    url = str(cfg.get("url") or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("url must be a full http:// or https:// address")
    if len(url) > 2000:
        raise ValueError("url is too long")
    mode = str(cfg.get("mode") or "change").strip().lower()
    if mode not in ("change", "keyword"):
        raise ValueError("mode must be 'change' or 'keyword'")
    keyword = str(cfg.get("keyword") or "").strip()[:160]
    if mode == "keyword" and not keyword:
        raise ValueError("keyword is required when mode is 'keyword'")
    return {
        "url": url,
        "mode": mode,
        "keyword": keyword,
        "check_minutes": _minutes(
            cfg.get("check_minutes"), DEFAULT_CHECK_MINUTES, "check_minutes", 1, 1440
        ),
    }


def _normalize_action(action: Any) -> dict[str, Any]:
    if isinstance(action, str):
        action = {"type": action}
    act = _parse_json(action if action is not None else {"type": "notify"})
    typ = str(act.get("type") or "notify").strip().lower()
    if typ not in ACTION_TYPES:
        raise ValueError(f"action type must be one of {', '.join(ACTION_TYPES)}")
    if typ == "notify":
        return {
            "type": "notify",
            "message": str(act.get("message") or "").strip()[:600],
        }
    if typ == "add_task":
        priority = str(act.get("priority") or "normal").strip().lower()
        if priority not in PRIORITIES:
            raise ValueError(f"priority must be one of {', '.join(PRIORITIES)}")
        return {
            "type": "add_task",
            "title": str(act.get("title") or "").strip()[:200],
            "notes": str(act.get("notes") or "").strip()[:1000],
            "priority": priority,
            "project": str(act.get("project") or "").strip()[:120],
        }
    scope = str(act.get("scope") or "daily").strip().lower()
    return {"type": "briefing", "scope": "missions" if scope == "missions" else "daily"}


# -- schedule maths --------------------------------------------------------------


def _next_schedule_ts(
    at_hhmm: str, days: list[int], after_ts: float | None = None
) -> float:
    base = time.time() if after_ts is None else float(after_ts)
    now = datetime.fromtimestamp(base)
    hour, minute = (int(x) for x in at_hhmm.split(":"))
    for offset in range(0, 9):
        day = (now + timedelta(days=offset)).date()
        if day.weekday() not in days:
            continue
        cand = datetime.combine(day, dtime(hour, minute))
        cand_ts = cand.timestamp()
        if cand_ts > base + 1:
            return cand_ts
    # Fallback: next week same weekday(s) at the given time.
    fallback_day = datetime.fromtimestamp(base)
    fallback_day = fallback_day.replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    return (fallback_day + timedelta(days=7)).timestamp()


def _initial_next(kind: str, cfg: dict[str, Any], now: float) -> float:
    if kind == "schedule":
        return _next_schedule_ts(cfg["at"], cfg["days"], now)
    if kind == "interval":
        return now + float(cfg["every_minutes"]) * 60
    return now + 2.0  # email/web watch: establish the baseline shortly


def _rule_when(kind: str, cfg: dict[str, Any]) -> str:
    if kind == "schedule":
        days = cfg.get("days") or list(range(7))
        if days == list(range(7)):
            label = "Every day"
        elif days == [0, 1, 2, 3, 4]:
            label = "Weekdays"
        elif days == [5, 6]:
            label = "Weekends"
        else:
            label = "/".join(_DAY_LABELS[d] for d in days if 0 <= d <= 6)
        return f"{label} at {cfg.get('at', '')}"
    if kind == "interval":
        minutes = float(cfg.get("every_minutes") or 60)
        if minutes >= 60 and abs(minutes / 60 - round(minutes / 60)) < 1e-6:
            n = round(minutes / 60)
            return f"Every {n} hour{'s' if n != 1 else ''}"
        return f"Every {minutes:g} min"
    if kind == "email":
        bits = []
        if cfg.get("from"):
            bits.append(f"from '{cfg['from']}'")
        if cfg.get("subject"):
            bits.append(f"subject '{cfg['subject']}'")
        if cfg.get("keyword"):
            bits.append(f"keyword '{cfg['keyword']}'")
        return "New email" + (" — " + ", ".join(bits) if bits else " (any unread)")
    if kind == "web_watch":
        if cfg.get("mode") == "keyword":
            return f"'{cfg.get('keyword', '')}' appears on {cfg.get('url', '')}"
        return f"Page changes: {cfg.get('url', '')}"
    return kind


def _action_text(action: dict[str, Any]) -> str:
    typ = action.get("type")
    if typ == "briefing":
        return (
            "Missions briefing"
            if action.get("scope") == "missions"
            else "Daily briefing"
        )
    if typ == "add_task":
        return f"Add task: {action.get('title') or '(rule name)'}"
    if action.get("message"):
        return f"Notify: {action['message']}"
    return "Notify"


def _auto_name(kind: str, cfg: dict[str, Any], action: dict[str, Any]) -> str:
    typ = action.get("type")
    if kind == "schedule":
        base = (
            "Daily briefing"
            if typ == "briefing"
            else "Scheduled reminder"
            if typ == "notify"
            else "Recurring task"
        )
    elif kind == "interval":
        base = (
            "Recurring briefing"
            if typ == "briefing"
            else "Recurring reminder"
            if typ == "notify"
            else "Recurring task"
        )
    elif kind == "email":
        base = "Email watch"
    else:
        base = "Watch " + (urlparse(cfg.get("url", "")).hostname or "page")
    return base[:120]


def _row_to_rule(row: sqlite3.Row) -> dict[str, Any]:
    rule = dict(row)
    rule["enabled"] = bool(rule.get("enabled"))
    rule["config"] = _parse_json(rule.get("config"))
    rule["action"] = _parse_json(rule.get("action"))
    rule["state"] = _parse_json(rule.get("state"))
    rule["when"] = _rule_when(rule["kind"], rule["config"])
    rule["action_text"] = _action_text(rule["action"])
    return rule


# -- CRUD ------------------------------------------------------------------------


def create_rule(
    name: str = "",
    kind: str = "",
    config: Any = None,
    action: Any = None,
    enabled: bool = True,
    now: float | None = None,
) -> dict[str, Any]:
    _ensure()
    now = float(now or time.time())
    kind = str(kind or "").strip().lower()
    cfg = _normalize_config(kind, config)
    act = _normalize_action(action)
    label = str(name or "").strip()[:120] or _auto_name(kind, cfg, act)
    next_run = _initial_next(kind, cfg, now)
    with _LOCK, _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO rules (name, kind, config, action, enabled, created_at, updated_at, next_run_at)
            VALUES (?,?,?,?,?,?,?,?)
            """,
            (
                label,
                kind,
                json.dumps(cfg),
                json.dumps(act),
                int(bool(enabled)),
                now,
                now,
                next_run,
            ),
        )
        rid = cur.lastrowid
    return get_rule(rid)


def get_rule(rule_id: int) -> dict[str, Any]:
    _ensure()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM rules WHERE id = ?", (int(rule_id),)
        ).fetchone()
    if not row:
        raise ValueError(f"No trigger with id {rule_id}.")
    return _row_to_rule(row)


def list_rules() -> list[dict[str, Any]]:
    _ensure()
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM rules ORDER BY enabled DESC, id").fetchall()
    return [_row_to_rule(r) for r in rows]


def update_rule(rule_id: int, **fields: Any) -> dict[str, Any]:
    _ensure()
    now = time.time()
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM rules WHERE id = ?", (int(rule_id),)
        ).fetchone()
        if not row:
            raise ValueError(f"No trigger with id {rule_id}.")
        rule = _row_to_rule(row)
        sets: dict[str, Any] = {}
        if fields.get("name") is not None:
            name = str(fields["name"]).strip()[:120]
            if not name:
                raise ValueError("trigger name cannot be empty")
            sets["name"] = name
        if fields.get("config") is not None:
            cfg = _normalize_config(rule["kind"], fields["config"])
            sets["config"] = json.dumps(cfg)
            sets["next_run_at"] = _initial_next(rule["kind"], cfg, now)
            sets["state"] = "{}"
            rule["config"] = cfg
        if fields.get("action") is not None:
            act = _normalize_action(fields["action"])
            sets["action"] = json.dumps(act)
            rule["action"] = act
        if fields.get("enabled") is not None:
            enabled = bool(fields["enabled"])
            sets["enabled"] = int(enabled)
            if (
                enabled
                and not rule["enabled"]
                and float(rule.get("next_run_at") or 0) <= now
            ):
                sets["next_run_at"] = _initial_next(rule["kind"], rule["config"], now)
        if sets:
            sets["updated_at"] = now
            cols = ", ".join(f"{k} = ?" for k in sets)
            conn.execute(
                f"UPDATE rules SET {cols} WHERE id = ?", (*sets.values(), int(rule_id))
            )
    return get_rule(rule_id)


def delete_rule(rule_id: int) -> bool:
    _ensure()
    with _LOCK, _connect() as conn:
        cur = conn.execute("DELETE FROM rules WHERE id = ?", (int(rule_id),))
        conn.execute("DELETE FROM runs WHERE rule_id = ?", (int(rule_id),))
        return cur.rowcount > 0


def resolve_rule(rule_id: Any = None, name: Any = None) -> dict[str, Any]:
    """Find a rule by id, or by case-insensitive name (must be unambiguous)."""
    _ensure()
    if rule_id not in (None, ""):
        text = str(rule_id).strip().lstrip("#")
        if text.isdigit():
            return get_rule(int(text))
        name = text if not name else name
    needle = str(name or "").strip().lower()
    if not needle:
        raise ValueError("trigger id or name is required")
    rules = list_rules()
    exact = [r for r in rules if r["name"].lower() == needle]
    matches = exact or [r for r in rules if needle in r["name"].lower()]
    if not matches:
        have = ", ".join(f"#{r['id']} {r['name']}" for r in rules[:8]) or "none yet"
        raise ValueError(f"No trigger matching {needle!r} (triggers: {have}).")
    if len(matches) > 1:
        opts = ", ".join(f"#{r['id']} {r['name']}" for r in matches[:6])
        raise ValueError(f"More than one trigger matches: {opts}. Use the id.")
    return matches[0]


def recent_runs(limit: int = 25) -> list[dict[str, Any]]:
    _ensure()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT r.id, r.rule_id, r.ts, r.trigger, r.ok, r.result, COALESCE(ru.name, '') AS rule_name
            FROM runs r LEFT JOIN rules ru ON ru.id = r.rule_id
            ORDER BY r.id DESC LIMIT ?
            """,
            (max(1, min(int(limit), 100)),),
        ).fetchall()
    return [dict(r) | {"ok": bool(r["ok"])} for r in rows]


def overview() -> dict[str, Any]:
    rules = list_rules()
    active = sum(1 for r in rules if r["enabled"])
    return {
        "rules": rules,
        "runs": recent_runs(25),
        "counts": {
            "total": len(rules),
            "active": active,
            "paused": len(rules) - active,
        },
        "now": time.time(),
        "tick_seconds": _tick_seconds(),
    }


# -- trigger checks & actions ----------------------------------------------------


def _friendly_error(exc: BaseException) -> str:
    text = str(exc).strip() or type(exc).__name__
    return text[:300]


def _fetch_unread(limit: int = 10) -> list[dict[str, Any]]:
    from igris.server import igris_brain

    igris_brain._creds()  # raises a clear error when Gmail is not connected
    data = igris_brain.check_email(limit=limit)
    return [dict(m) for m in (data.get("messages") or [])]


def _fetch_watch(url: str) -> str:
    headers = {"User-Agent": "Igris-Watch/1.0 (personal assistant)"}
    with httpx.stream(
        "GET", url, headers=headers, timeout=httpx.Timeout(15.0), follow_redirects=True
    ) as resp:
        resp.raise_for_status()
        ctype = (resp.headers.get("content-type") or "").lower()
        chunks: list[bytes] = []
        total = 0
        for chunk in resp.iter_bytes():
            chunks.append(chunk)
            total += len(chunk)
            if total >= MAX_WEB_BYTES:
                break
        raw = b"".join(chunks)
        charset = resp.charset_encoding or "utf-8"
    text = raw.decode(charset, errors="replace")
    if "html" in ctype or "<html" in text[:3000].lower():
        text = re.sub(
            r"(?is)<(script|style|noscript|template)[^>]*>.*?</\1>", " ", text
        )
        text = re.sub(r"(?s)<[^>]+>", " ", text)
        text = _html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _email_sig(msg: dict[str, Any]) -> str:
    raw = "|".join(
        str(msg.get(k) or "") for k in ("from", "subject", "date", "preview")
    )
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()


def _email_matches(msg: dict[str, Any], cfg: dict[str, Any]) -> bool:
    sender = str(msg.get("from") or "").lower()
    subject = str(msg.get("subject") or "").lower()
    preview = str(msg.get("preview") or "").lower()
    if cfg.get("from") and cfg["from"].lower() not in sender:
        return False
    if cfg.get("subject") and cfg["subject"].lower() not in subject:
        return False
    if (
        cfg.get("keyword")
        and cfg["keyword"].lower() not in f"{subject} {preview} {sender}"
    ):
        return False
    return True


def _process_rule(
    rule: dict[str, Any], now: float, manual: bool = False
) -> dict[str, Any]:
    kind = rule["kind"]
    cfg = rule["config"]
    state = dict(rule.get("state") or {})
    ctx: dict[str, Any] = {"name": rule["name"]}
    if kind == "schedule":
        return {
            "fired": True,
            "context": ctx,
            "next_run": _next_schedule_ts(cfg["at"], cfg["days"], after_ts=now),
            "state": state,
            "error": "",
            "trigger": "manual" if manual else "schedule",
            "note": "",
        }
    if kind == "interval":
        return {
            "fired": True,
            "context": ctx,
            "next_run": now + float(cfg["every_minutes"]) * 60,
            "state": state,
            "error": "",
            "trigger": "manual" if manual else "interval",
            "note": "",
        }
    next_run = now + float(cfg.get("check_minutes") or DEFAULT_CHECK_MINUTES) * 60
    if kind == "email":
        try:
            messages = _fetch_unread()
        except Exception as exc:
            return {
                "fired": False,
                "context": ctx,
                "next_run": next_run,
                "state": state,
                "error": _friendly_error(exc),
                "trigger": "email",
                "note": "",
            }
        seen = list(state.get("seen") or [])
        seen_set = set(seen)
        initialized = bool(state.get("initialized"))
        fresh: list[dict[str, Any]] = []
        for msg in messages:
            sig = _email_sig(msg)
            if sig in seen_set:
                continue
            seen_set.add(sig)
            seen.append(sig)
            if _email_matches(msg, cfg):
                fresh.append(msg)
        state["seen"] = seen[-200:]
        state["initialized"] = True
        if initialized and fresh:
            first = fresh[0]
            ctx.update(
                {
                    "sender": first.get("from", ""),
                    "from": first.get("from", ""),
                    "subject": first.get("subject", ""),
                    "preview": first.get("preview", ""),
                    "date": first.get("date", ""),
                    "count": str(len(fresh)),
                }
            )
            if len(fresh) > 1:
                ctx["default_message"] = (
                    f"{len(fresh)} new emails. Latest from {first.get('from', '')}: {first.get('subject', '')}"
                )
            return {
                "fired": True,
                "context": ctx,
                "next_run": next_run,
                "state": state,
                "error": "",
                "trigger": "email",
                "note": "",
            }
        note = (
            "Baseline recorded for existing unread mail."
            if not initialized
            else "Checked: no new matching email."
        )
        return {
            "fired": False,
            "context": ctx,
            "next_run": next_run,
            "state": state,
            "error": "",
            "trigger": "email",
            "note": note,
        }
    # web_watch
    try:
        text = _fetch_watch(cfg["url"])
    except Exception as exc:
        return {
            "fired": False,
            "context": ctx,
            "next_run": next_run,
            "state": state,
            "error": _friendly_error(exc),
            "trigger": "web_watch",
            "note": "",
        }
    digest = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
    initialized = bool(state.get("initialized"))
    ctx.update({"url": cfg["url"], "preview": text[:300]})
    mode = cfg.get("mode") or "change"
    if not initialized:
        state.update(hash=digest, initialized=True)
        if mode == "keyword":
            state["matched"] = cfg["keyword"].lower() in text.lower()
        return {
            "fired": False,
            "context": ctx,
            "next_run": next_run,
            "state": state,
            "error": "",
            "trigger": "web_watch",
            "note": "Baseline recorded for the watched page.",
        }
    fired = False
    previous = state.get("hash")
    state["hash"] = digest
    if mode == "keyword":
        keyword = cfg["keyword"]
        present = keyword.lower() in text.lower()
        was = bool(state.get("matched"))
        state["matched"] = present
        if present and not was:
            fired = True
            ctx["keyword"] = keyword
            note = ""
        else:
            note = f"Checked: keyword {'still present' if present else 'not present'}."
    else:
        if previous and digest != previous:
            fired = True
            note = ""
        else:
            note = "Checked: page unchanged."
    ctx.setdefault("keyword", cfg.get("keyword", ""))
    return {
        "fired": fired,
        "context": ctx,
        "next_run": next_run,
        "state": state,
        "error": "",
        "trigger": "web_watch",
        "note": note,
    }


def _render(text: str, ctx: dict[str, Any]) -> str:
    def repl(m: re.Match[str]) -> str:
        return str(ctx.get(m.group(1), m.group(0)))

    return re.sub(r"\{(\w+)\}", repl, str(text or "")).strip()


def _default_message(rule: dict[str, Any], ctx: dict[str, Any]) -> str:
    if ctx.get("default_message"):
        return str(ctx["default_message"])
    kind = rule["kind"]
    name = rule["name"]
    if kind == "email":
        return f"New email from {ctx.get('sender') or 'someone'}: {ctx.get('subject') or '(no subject)'}"
    if kind == "web_watch":
        cfg = rule["config"]
        if cfg.get("mode") == "keyword":
            return (
                f"{name}: '{cfg.get('keyword', '')}' appeared on {cfg.get('url', '')}"
            )
        return f"{name}: the page changed — {cfg.get('url', '')}"
    return name


def _notify(text: str, kind: str = "autopilot") -> None:
    text = str(text or "").strip()
    if not text:
        return
    from igris.server import assistant_tools

    try:
        assistant_tools.push_event(kind, text)
    except Exception:
        logger.warning("Autopilot could not push event", exc_info=True)
    if os.environ.get("TELEGRAM_BOT_TOKEN", "").strip():
        try:
            threading.Thread(
                target=assistant_tools._telegram,
                args=(text,),
                daemon=True,
                name="igris-autopilot-telegram",
            ).start()
        except Exception:
            logger.debug("Autopilot Telegram dispatch failed", exc_info=True)


def _deliver(rule: dict[str, Any], ctx: dict[str, Any]) -> str:
    action = rule["action"]
    typ = action.get("type", "notify")
    name = rule["name"]
    if typ == "notify":
        message = action.get("message") or _default_message(rule, ctx)
        text = _render(message, {**ctx, "name": name})
        _notify(text, "autopilot")
        return text
    if typ == "add_task":
        from igris.server import mission_control

        title = _render(action.get("title") or "{name}", {**ctx, "name": name}) or name
        notes = _render(action.get("notes") or "", ctx)
        task = mission_control.add_task(
            title=title[:200],
            notes=notes[:1000],
            priority=action.get("priority", "normal"),
            project=action.get("project") or None,
        )
        return f"Task added: #{task['id']} {task['title']}"
    if typ == "briefing":
        text = build_briefing(action.get("scope", "daily"))
        _notify(text, "brief")
        return text
    raise ValueError(f"Unknown action type {typ!r}")


def _persist_rule_run(
    rule_id: int,
    result: dict[str, Any],
    *,
    fired: bool,
    result_text: str,
    error: str,
    now: float,
) -> None:
    with _connect() as conn:
        conn.execute(
            """
            UPDATE rules
            SET last_checked_at = ?, last_error = ?, state = ?, next_run_at = ?
            WHERE id = ?
            """,
            (
                now,
                (error or "")[:400],
                json.dumps(result.get("state") or {}),
                float(result.get("next_run") or now),
                rule_id,
            ),
        )
        if fired:
            conn.execute(
                """
                UPDATE rules
                SET last_run_at = ?, last_result = ?, run_count = run_count + 1
                WHERE id = ?
                """,
                (now, (result_text or error)[:500], rule_id),
            )
            conn.execute(
                "INSERT INTO runs (rule_id, ts, trigger, ok, result) VALUES (?,?,?,?,?)",
                (
                    rule_id,
                    now,
                    str(result.get("trigger") or "schedule"),
                    1 if not error else 0,
                    (result_text or error)[:500],
                ),
            )
            conn.execute(
                "DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY id DESC LIMIT ?)",
                (MAX_RUNS_KEPT,),
            )
        conn.commit()


def tick(now: float | None = None) -> list[dict[str, Any]]:
    """Check due triggers once and deliver their actions. Safe to call often."""
    now = float(now or time.time())
    if not _TICK_LOCK.acquire(blocking=False):
        return []
    out: list[dict[str, Any]] = []
    try:
        _ensure()
        with _connect() as conn:
            rows = conn.execute(
                "SELECT * FROM rules WHERE enabled = 1 AND next_run_at <= ? ORDER BY next_run_at, id",
                (now,),
            ).fetchall()
        for row in rows:
            rule = _row_to_rule(row)
            result = _process_rule(rule, now)
            fired = bool(result.get("fired"))
            error = result.get("error") or ""
            result_text = ""
            if fired:
                try:
                    result_text = _deliver(rule, result.get("context") or {})
                except Exception as exc:
                    error = _friendly_error(exc)
                    logger.warning(
                        "Autopilot trigger #%s action failed: %s", rule["id"], exc
                    )
            with _connect() as conn:
                still = conn.execute(
                    "SELECT enabled FROM rules WHERE id = ?", (rule["id"],)
                ).fetchone()
            if not still or not still["enabled"]:
                continue
            _persist_rule_run(
                rule["id"],
                result,
                fired=fired,
                result_text=result_text,
                error=error,
                now=now,
            )
            if fired:
                out.append(
                    {
                        "rule_id": rule["id"],
                        "name": rule["name"],
                        "ok": not error,
                        "result": result_text or error,
                        "error": error,
                        "trigger": result.get("trigger"),
                    }
                )
    finally:
        _TICK_LOCK.release()
    return out


def run_rule_now(rule_id: Any, now: float | None = None) -> dict[str, Any]:
    """Run a trigger immediately (manual test). Returns what happened."""
    now = float(now or time.time())
    _ensure()
    rule = get_rule(int(rule_id))
    manual = rule["kind"] in ("schedule", "interval")
    result = _process_rule(rule, now, manual=manual)
    fired = bool(result.get("fired"))
    error = result.get("error") or ""
    result_text = ""
    if fired:
        try:
            result_text = _deliver(rule, result.get("context") or {})
        except Exception as exc:
            error = _friendly_error(exc)
    _persist_rule_run(
        rule["id"], result, fired=fired, result_text=result_text, error=error, now=now
    )
    return {
        "ok": not error,
        "fired": fired,
        "result": result_text,
        "error": error,
        "note": result.get("note") or "",
        "rule": get_rule(rule["id"]),
    }


# -- briefing --------------------------------------------------------------------


def _gmail_configured() -> bool:
    return bool(
        os.environ.get("GMAIL_ADDRESS", "").strip()
        and os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    )


def build_briefing(scope: str = "daily") -> str:
    """A short local briefing: calendar, unread inbox (if connected), Mission Control."""
    scope = "missions" if str(scope or "").strip().lower() == "missions" else "daily"
    now = datetime.now()
    greeting = (
        "Good morning"
        if now.hour < 12
        else "Good afternoon"
        if now.hour < 18
        else "Good evening"
    )
    lines = [f"{greeting}. It's {now:%A} {now.day} {now:%B}, {now:%H:%M}."]

    if scope == "daily" and os.environ.get(
        "GOOGLE_CALENDAR_ICS", ""
    ).strip().startswith("https://"):
        try:
            from igris.server import assistant_tools

            events = assistant_tools.calendar_events("today", 1)
            if events:
                items = "; ".join(
                    f"{e.get('when', '')} {e.get('title', '')}".strip()
                    for e in events[:4]
                )
                lines.append(f"Calendar today: {items}.")
            else:
                lines.append("Calendar today: nothing scheduled.")
        except Exception as exc:
            logger.debug("Briefing calendar skipped: %s", exc)

    if scope == "daily" and _gmail_configured():
        try:
            from igris.server import igris_brain

            data = igris_brain.check_email(limit=3)
            total = int(data.get("unread_total") or 0)
            messages = data.get("messages") or []
            if total:
                latest = "; ".join(
                    f"{m.get('from', '')}: {m.get('subject', '')}" for m in messages[:2]
                )
                lines.append(f"Inbox: {total} unread. Latest — {latest}.")
            else:
                lines.append("Inbox: no unread mail.")
        except Exception as exc:
            logger.debug("Briefing inbox skipped: %s", exc)

    try:
        from igris.server import mission_control

        ov = mission_control.overview()
        counts = ov.get("counts") or {}
        tasks = ov.get("tasks_open") or []
        if tasks:
            today = now.strftime("%Y-%m-%d")
            overdue = [t for t in tasks if t.get("due_date") and t["due_date"] < today]
            due_today = [t for t in tasks if t.get("due_date") == today]
            top = "; ".join(
                t["title"]
                + (f" (due {t['due_date']})" if t.get("due_date") else "")
                + (" [urgent]" if t.get("priority") == "urgent" else "")
                for t in tasks[:3]
            )
            extra = []
            if overdue:
                extra.append(f"{len(overdue)} overdue")
            if due_today:
                extra.append(f"{len(due_today)} due today")
            flag = f" ({', '.join(extra)})" if extra else ""
            lines.append(
                f"Mission Control: {counts.get('open', len(tasks))} open tasks{flag}. Top: {top}."
            )
        else:
            lines.append("Mission Control: no open tasks.")
        goals = ov.get("goals") or []
        if goals:
            gl = "; ".join(
                g["title"]
                + (
                    f" ({g['task_done']}/{g['task_total']} tasks)"
                    if g.get("task_total")
                    else ""
                )
                for g in goals[:3]
            )
            lines.append(f"Goals: {gl}.")
        if scope == "daily" and ov.get("projects"):
            lines.append(
                "Active projects: "
                + ", ".join(p["name"] for p in ov["projects"][:4])
                + "."
            )
    except Exception as exc:
        logger.debug("Briefing missions skipped: %s", exc)

    return " ".join(lines)[:1400]


def start() -> None:
    """Server startup hook: run the autopilot check loop in a daemon thread."""
    global _STARTED
    if _STARTED:
        return
    _STARTED = True
    try:
        _ensure()
    except Exception:
        logger.warning("Autopilot database init failed", exc_info=True)

    def loop() -> None:
        time.sleep(4)
        while True:
            try:
                tick()
            except Exception:
                logger.warning("Autopilot tick failed", exc_info=True)
            time.sleep(_tick_seconds())

    threading.Thread(target=loop, daemon=True, name="igris-autopilot").start()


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


_ACTION_PROP = {
    "type": "string",
    "enum": ["briefing", "notify", "add_task"],
    "description": "briefing = spoken digest; notify = speak 'message'; add_task = add a Mission Control task.",
}


TOOLS = [
    _fn(
        "autopilot_add_schedule",
        "Create a recurring scheduled trigger in Proactive Autopilot: e.g. a daily morning briefing, a weekday "
        "reminder, or a recurring task. Use for 'brief me every morning at 7:30', 'remind me every Friday at 16:00 "
        "to review tasks', 'every Monday add a task to plan my week'.",
        {
            "name": {
                "type": "string",
                "description": "Short trigger name, e.g. 'Morning brief'.",
            },
            "at": {
                "type": "string",
                "description": "Local time HH:MM (24-hour), e.g. 07:30.",
            },
            "days": {
                "type": "string",
                "description": "daily, weekdays, weekends, or day list like mon,wed,fri. Default daily.",
            },
            "action": _ACTION_PROP,
            "message": {
                "type": "string",
                "description": "Reminder text or task title when action is notify/add_task.",
            },
        },
        ["name", "at"],
    ),
    _fn(
        "autopilot_add_interval",
        "Create a trigger that fires every N minutes (e.g. 'every 2 hours tell me to stretch').",
        {
            "name": {"type": "string"},
            "every_minutes": {
                "type": "integer",
                "description": "Minutes between runs (5 to 10080).",
            },
            "action": _ACTION_PROP,
            "message": {
                "type": "string",
                "description": "Reminder text or task title when action is notify/add_task.",
            },
        },
        ["name", "every_minutes"],
    ),
    _fn(
        "autopilot_watch_email",
        "Watch the user's Gmail inbox and alert them when a new unread email matches sender, subject or keyword "
        "filters (e.g. 'when my boss emails me', 'when an invoice email arrives'). The first check records a silent "
        "baseline; only new matching emails trigger alerts.",
        {
            "name": {"type": "string", "description": "Short trigger name."},
            "from": {
                "type": "string",
                "description": "Sender name or address fragment (optional).",
            },
            "subject": {
                "type": "string",
                "description": "Subject fragment (optional).",
            },
            "keyword": {
                "type": "string",
                "description": "Word in subject/preview/sender (optional).",
            },
            "message": {
                "type": "string",
                "description": "Custom alert message (optional; may use {sender} {subject}).",
            },
            "check_minutes": {
                "type": "integer",
                "description": "How often to check, default 5 minutes.",
            },
        },
        ["name"],
    ),
    _fn(
        "autopilot_watch_web",
        "Watch a web page and alert when its text changes, or when a keyword appears on it. Use for 'watch this "
        "page for changes', 'tell me when X appears on this page'.",
        {
            "name": {"type": "string", "description": "Short trigger name."},
            "url": {
                "type": "string",
                "description": "Full http:// or https:// page address.",
            },
            "mode": {
                "type": "string",
                "enum": ["change", "keyword"],
                "description": "change (default) or keyword.",
            },
            "keyword": {
                "type": "string",
                "description": "Word/phrase to watch for when mode=keyword.",
            },
            "message": {
                "type": "string",
                "description": "Custom alert message (optional; may use {url} {keyword}).",
            },
            "check_minutes": {
                "type": "integer",
                "description": "How often to check, default 5 minutes.",
            },
        },
        ["name", "url"],
    ),
    _fn(
        "autopilot_list_triggers",
        "List the user's Proactive Autopilot triggers with id, enabled state, schedule and last result.",
    ),
    _fn(
        "autopilot_toggle_trigger",
        "Pause or resume a Proactive Autopilot trigger by id or name.",
        {
            "id": {"type": "integer", "description": "Trigger id (or use name)."},
            "name": {"type": "string", "description": "Trigger name if id is unknown."},
            "enabled": {
                "type": "boolean",
                "description": "true to resume, false to pause.",
            },
        },
        ["enabled"],
    ),
    _fn(
        "autopilot_remove_trigger",
        "Delete a Proactive Autopilot trigger by id or name.",
        {
            "id": {"type": "integer"},
            "name": {"type": "string"},
        },
    ),
    _fn(
        "autopilot_run_briefing",
        "Build and return a short briefing now: date, today's calendar (if connected), unread inbox (if connected) "
        "and Mission Control tasks/goals. Use when the user asks for their brief, briefing, or what's on today.",
        {
            "scope": {
                "type": "string",
                "enum": ["daily", "missions"],
                "description": "daily (default) or missions only.",
            },
        },
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS}


def _format_rule(rule: dict[str, Any]) -> str:
    state = "active" if rule["enabled"] else "paused"
    line = f"- #{rule['id']} [{state}] {rule['name']} — {rule['when']} → {rule['action_text']}"
    if rule.get("enabled") and rule.get("next_run_at"):
        next_dt = datetime.fromtimestamp(float(rule["next_run_at"]))
        line += f" · next {next_dt:%a %H:%M}"
    if rule.get("last_run_at"):
        last_dt = datetime.fromtimestamp(float(rule["last_run_at"]))
        tail = f" · last {last_dt:%a %H:%M}"
        if rule.get("last_error"):
            tail += f" (error: {str(rule['last_error'])[:120]})"
        elif rule.get("last_result"):
            tail += f": {str(rule['last_result'])[:140]}"
        line += tail
    return line


def _truthy(value: Any, default: bool | None = None) -> bool:
    if isinstance(value, bool):
        return value
    if value is None and default is not None:
        return default
    return str(value).strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
        "enabled",
        "enable",
        "resume",
    )


def run(name: str, args: dict[str, Any], said: str) -> Any:
    args = args or {}
    try:
        if name == "autopilot_add_schedule":
            label = str(args.get("name") or "").strip()
            at = args.get("at")
            days = args.get("days") or "daily"
            action_type = str(args.get("action") or "briefing").strip().lower()
            message = str(args.get("message") or "").strip()
            action: dict[str, Any] = {"type": action_type}
            if action_type == "notify":
                action["message"] = message or label or "Scheduled reminder"
            elif action_type == "add_task":
                action["title"] = message or label or "Recurring task"
            elif action_type == "briefing":
                action["scope"] = "daily"
            else:
                raise ValueError("action must be briefing, notify or add_task")
            rule = create_rule(
                name=label,
                kind="schedule",
                config={"at": at, "days": days},
                action=action,
            )
            return f"Trigger #{rule['id']} created: {rule['name']} — {rule['when']} → {rule['action_text']}."

        if name == "autopilot_add_interval":
            label = str(args.get("name") or "").strip()
            minutes = args.get("every_minutes")
            action_type = str(args.get("action") or "notify").strip().lower()
            message = str(args.get("message") or "").strip()
            action = {"type": action_type}
            if action_type == "notify":
                action["message"] = message or label or "Reminder"
            elif action_type == "add_task":
                action["title"] = message or label or "Recurring task"
            elif action_type == "briefing":
                action["scope"] = "daily"
            else:
                raise ValueError("action must be notify, add_task or briefing")
            rule = create_rule(
                name=label,
                kind="interval",
                config={"every_minutes": minutes},
                action=action,
            )
            return f"Trigger #{rule['id']} created: {rule['name']} — {rule['when']} → {rule['action_text']}."

        if name == "autopilot_watch_email":
            label = str(args.get("name") or "").strip() or "Email watch"
            message = str(args.get("message") or "").strip()
            cfg = {
                "from": args.get("from") or "",
                "subject": args.get("subject") or "",
                "keyword": args.get("keyword") or "",
                "check_minutes": args.get("check_minutes") or DEFAULT_CHECK_MINUTES,
            }
            action = {"type": "notify", "message": message}
            rule = create_rule(name=label, kind="email", config=cfg, action=action)
            return (
                f"Trigger #{rule['id']} created: {rule['name']} — {rule['when']}. "
                "The first check records existing mail silently; you'll be alerted for new matches."
            )

        if name == "autopilot_watch_web":
            label = str(args.get("name") or "").strip() or "Web watch"
            mode = str(args.get("mode") or "change").strip().lower()
            message = str(args.get("message") or "").strip()
            cfg = {
                "url": args.get("url") or "",
                "mode": mode,
                "keyword": args.get("keyword") or "",
                "check_minutes": args.get("check_minutes") or DEFAULT_CHECK_MINUTES,
            }
            action = {"type": "notify", "message": message}
            rule = create_rule(name=label, kind="web_watch", config=cfg, action=action)
            return (
                f"Trigger #{rule['id']} created: {rule['name']} — {rule['when']}. "
                "The first check records a baseline; you'll be alerted when it matches."
            )

        if name == "autopilot_list_triggers":
            rules = list_rules()
            if not rules:
                return "No Autopilot triggers yet. You can ask me to set a daily briefing, reminder, email watch or page watch."
            active = sum(1 for r in rules if r["enabled"])
            lines = [
                f"Autopilot triggers ({active} active, {len(rules) - active} paused):"
            ]
            lines += [_format_rule(r) for r in rules[:20]]
            return "\n".join(lines)[:3500]

        if name == "autopilot_toggle_trigger":
            rule = resolve_rule(args.get("id"), args.get("name"))
            enabled = _truthy(args.get("enabled"), default=True)
            updated = update_rule(rule["id"], enabled=enabled)
            return f"Trigger #{updated['id']} {updated['name']} is now {'active' if updated['enabled'] else 'paused'}."

        if name == "autopilot_remove_trigger":
            rule = resolve_rule(args.get("id"), args.get("name"))
            delete_rule(rule["id"])
            return f"Removed trigger #{rule['id']}: {rule['name']}."

        if name == "autopilot_run_briefing":
            scope = str(args.get("scope") or "daily").strip().lower()
            return build_briefing(scope)

        return f"Unknown Autopilot tool {name}."
    except ValueError as exc:
        return str(exc)
    except Exception as exc:
        logger.warning("Autopilot tool %s failed: %s", name, exc)
        return f"Autopilot error: {exc}"


# -- HTTP ------------------------------------------------------------------------


class RuleBody(BaseModel):
    name: str = ""
    kind: str
    config: dict[str, Any] = {}
    action: dict[str, Any] | str = {"type": "notify"}
    enabled: bool = True


class RulePatch(BaseModel):
    name: str | None = None
    config: dict[str, Any] | None = None
    action: dict[str, Any] | str | None = None
    enabled: bool | None = None


class BriefingBody(BaseModel):
    scope: str = "daily"


@router.get("/v1/igris/autopilot/overview")
def autopilot_overview() -> dict[str, Any]:
    return overview()


@router.post("/v1/igris/autopilot/rules")
def autopilot_create(body: RuleBody) -> dict[str, Any]:
    try:
        return create_rule(
            name=body.name,
            kind=body.kind,
            config=body.config,
            action=body.action,
            enabled=body.enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/v1/igris/autopilot/rules/{rule_id}")
def autopilot_patch(rule_id: int, body: RulePatch) -> dict[str, Any]:
    try:
        return update_rule(rule_id, **body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/v1/igris/autopilot/rules/{rule_id}")
def autopilot_delete(rule_id: int) -> dict[str, Any]:
    return {"ok": delete_rule(rule_id)}


@router.post("/v1/igris/autopilot/rules/{rule_id}/run")
def autopilot_run_now(rule_id: int) -> dict[str, Any]:
    try:
        return run_rule_now(rule_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/v1/igris/autopilot/briefing")
def autopilot_briefing(body: BriefingBody | None = None) -> dict[str, Any]:
    scope = body.scope if body else "daily"
    return {"scope": scope, "text": build_briefing(scope)}
