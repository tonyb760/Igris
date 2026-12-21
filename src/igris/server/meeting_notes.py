"""Meeting & Lecture Copilot + Live Translation.

Chunks of audio are transcribed locally with faster-whisper, appended to a
live transcript, optionally translated with the brain model for live captions,
and summarized on stop into an artifact + Mission Control tasks. Audio chunks
are never stored.
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
import sqlite3
import threading
import time
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from igris.core.paths import get_config_dir
from igris.server.igris_safety import request_guard

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(request_guard)])

_LOCK = threading.RLock()
_READY = False
_MODEL: Any = None
_MODEL_KEY = ""


def _connect() -> sqlite3.Connection:
    path = get_config_dir() / "meetings.db"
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
            conn.execute(
                """CREATE TABLE IF NOT EXISTS meetings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'meeting',
                    translate_to TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'recording',
                    transcript TEXT NOT NULL DEFAULT '', translation TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL DEFAULT '',
                    action_items TEXT NOT NULL DEFAULT '[]', artifact_id INTEGER, created_at REAL NOT NULL,
                    started_at REAL NOT NULL, ended_at REAL NOT NULL DEFAULT 0
                )"""
            )
        _READY = True


def _row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    try:
        data["action_items"] = json.loads(data.get("action_items") or "[]")
    except ValueError:
        data["action_items"] = []
    return data


def _now() -> float:
    return time.time()


def get_meeting(meeting_id: int) -> dict[str, Any]:
    _ensure()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM meetings WHERE id = ?", (int(meeting_id),)
        ).fetchone()
    if not row:
        raise ValueError(f"No meeting with id {meeting_id}.")
    return _row(row)


def list_meetings(limit: int = 20) -> list[dict[str, Any]]:
    _ensure()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM meetings ORDER BY id DESC LIMIT ?",
            (max(1, min(int(limit or 20), 60)),),
        ).fetchall()
    return [_row(r) for r in rows]


def start_meeting(
    title: str = "", kind: str = "meeting", translate_to: str = ""
) -> dict[str, Any]:
    _ensure()
    kind = str(kind or "meeting").strip().lower()
    if kind not in ("meeting", "lecture"):
        kind = "meeting"
    title = (
        re.sub(r"\s+", " ", str(title or "")).strip()[:120]
        or f"{kind.title()} — {datetime.now():%d %b %H:%M}"
    )
    translate_to = str(translate_to or "").strip()[:40]
    now = _now()
    with _LOCK, _connect() as conn:
        cur = conn.execute(
            "INSERT INTO meetings (title, kind, translate_to, status, created_at, started_at) VALUES (?,?,?,?,?,?)",
            (title, kind, translate_to, "recording", now, now),
        )
        mid = cur.lastrowid
        conn.commit()
    return get_meeting(mid)


# -- speech / model helpers ------------------------------------------------------


def _transcribe(audio_bytes: bytes) -> str:
    global _MODEL, _MODEL_KEY
    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio

    name = os.environ.get("IGRIS_MEETING_STT", "base.en")
    if _MODEL is None or _MODEL_KEY != name:
        _MODEL = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=4)
        _MODEL_KEY = name
    audio = decode_audio(io.BytesIO(audio_bytes))
    segments, _info = _MODEL.transcribe(audio, vad_filter=True, beam_size=1)
    return " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()


def _ask_model(messages: list[dict[str, str]], max_tokens: int = 600) -> str:
    from igris.server import igris_brain

    return igris_brain._chat_text(messages, max_tokens=max_tokens, timeout=45.0)


def _translate(text: str, target: str) -> str:
    if not text.strip() or not target.strip():
        return ""
    try:
        return _ask_model(
            [
                {
                    "role": "system",
                    "content": f"Translate the user's text into {target}. Output only the translation, no notes.",
                },
                {"role": "user", "content": text[:2000]},
            ],
            max_tokens=500,
        ).strip()
    except Exception as exc:
        logger.debug("Meeting translation failed: %s", exc)
        return ""


def _summarize(
    title: str, kind: str, transcript: str, translation: str = ""
) -> dict[str, Any]:
    text = transcript[:8000]
    raw = _ask_model(
        [
            {
                "role": "system",
                "content": (
                    "You summarize meeting/lecture transcripts. Reply with ONLY a JSON object: "
                    '{"summary": "2-4 sentence summary", "key_points": ["..."], "action_items": ["clear task with owner if said"]}. '
                    "Use an empty array when there are no action items. Never invent facts not in the transcript."
                ),
            },
            {
                "role": "user",
                "content": f"{kind.title()}: {title}\n\nTranscript:\n{text}",
            },
        ],
        max_tokens=800,
    )
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.S)
    start, end = raw.find("{"), raw.rfind("}")
    data: dict[str, Any] = {}
    if start >= 0 and end > start:
        try:
            data = json.loads(raw[start : end + 1])
        except ValueError:
            data = {}
    summary = str(data.get("summary") or raw)[:1200]
    key_points = [
        str(x).strip()[:240] for x in (data.get("key_points") or []) if str(x).strip()
    ][:8]
    actions = [
        str(x).strip()[:200] for x in (data.get("action_items") or []) if str(x).strip()
    ][:6]
    return {"summary": summary, "key_points": key_points, "action_items": actions}


# -- live processing -------------------------------------------------------------


def add_chunk(meeting_id: int, audio_bytes: bytes) -> dict[str, Any]:
    meeting = get_meeting(meeting_id)
    if meeting["status"] != "recording":
        raise ValueError("This meeting is already finished.")
    if not audio_bytes or len(audio_bytes) < 800:
        return meeting
    text = ""
    try:
        text = _transcribe(audio_bytes)
    except Exception as exc:
        logger.warning("Meeting %s transcription failed: %s", meeting_id, exc)
        raise RuntimeError(f"Transcription failed: {exc}") from exc
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return meeting
    stamp = int(max(0.0, _now() - float(meeting["started_at"] or _now())))
    label = f"[{stamp // 60:02d}:{stamp % 60:02d}]"
    transcript = (
        meeting["transcript"]
        + ("\n" if meeting["transcript"] else "")
        + f"{label} {text}"
    ).strip()
    translation = meeting["translation"]
    if meeting["translate_to"]:
        trans = _translate(text, meeting["translate_to"])
        if trans:
            translation = (
                translation + ("\n" if translation else "") + f"{label} {trans}"
            ).strip()
    with _LOCK, _connect() as conn:
        conn.execute(
            "UPDATE meetings SET transcript = ?, translation = ? WHERE id = ?",
            (transcript, translation, int(meeting_id)),
        )
        conn.commit()
    return get_meeting(meeting_id)


def stop_meeting(meeting_id: int) -> dict[str, Any]:
    meeting = get_meeting(meeting_id)
    if meeting["status"] != "recording":
        return meeting
    transcript = meeting["transcript"].strip()
    action_items: list[str] = []
    summary = "No speech was captured."
    key_points: list[str] = []
    if transcript:
        try:
            result = _summarize(
                meeting["title"], meeting["kind"], transcript, meeting["translation"]
            )
            summary = result["summary"] or summary
            key_points = result["key_points"]
            action_items = result["action_items"]
        except Exception as exc:
            logger.warning("Meeting summary failed: %s", exc)
            summary = "Transcript saved (summary model unavailable)."
    tasks_created = 0
    artifact_id = None
    try:
        from igris.server import assistant_tools, deep_research, mission_control

        lines = [
            f"# {meeting['kind'].title()} notes: {meeting['title']}",
            "",
            f"Recorded {datetime.fromtimestamp(meeting['started_at']):%d %B %Y, %H:%M}",
            "",
            "## Summary",
            summary,
            "",
        ]
        if key_points:
            lines += ["## Key points", *[f"- {p}" for p in key_points], ""]
        if action_items:
            lines += ["## Action items", *[f"- {a}" for a in action_items], ""]
        lines += ["## Transcript", transcript or "(none)"]
        if meeting["translation"]:
            lines += ["", "## Translation", meeting["translation"]]
        art = deep_research.create_artifact(
            title=f"{meeting['kind'].title()} notes: {meeting['title']}"[:160],
            content="\n".join(lines),
            kind="note",
            topic=meeting["title"],
            meta={"meeting_id": meeting_id, "action_items": action_items},
        )
        artifact_id = art["id"]
        for item in action_items[:5]:
            try:
                mission_control.add_task(
                    title=item, notes=f"From {meeting['kind']}: {meeting['title']}"
                )
                tasks_created += 1
            except Exception:
                pass
        assistant_tools.push_event(
            "meeting",
            f"{meeting['kind'].title()} notes ready: {meeting['title']}. {summary[:200]}"
            + (
                f" ({tasks_created} task{'s' if tasks_created != 1 else ''} added.)"
                if tasks_created
                else ""
            ),
        )
    except Exception as exc:
        logger.warning("Meeting wrap-up partially failed: %s", exc)
    with _LOCK, _connect() as conn:
        conn.execute(
            "UPDATE meetings SET status='done', summary=?, action_items=?, artifact_id=?, ended_at=? WHERE id=?",
            (summary, json.dumps(action_items), artifact_id, _now(), int(meeting_id)),
        )
        conn.commit()
    out = get_meeting(meeting_id)
    out["tasks_created"] = tasks_created
    return out


def delete_meeting(meeting_id: int) -> bool:
    _ensure()
    with _LOCK, _connect() as conn:
        cur = conn.execute("DELETE FROM meetings WHERE id = ?", (int(meeting_id),))
        conn.commit()
        return cur.rowcount > 0


def overview() -> dict[str, Any]:
    meetings = list_meetings(12)
    active = [m for m in meetings if m["status"] == "recording"]
    return {
        "meetings": meetings,
        "counts": {"recording": len(active), "total": len(meetings)},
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
        "meeting_start",
        "Start a meeting or lecture notes session in the HUD Meeting tab. Audio is transcribed locally; optional translate_to adds live translated captions. Tell the user to open Meeting (N) and click Start if not already recording.",
        {
            "title": {"type": "string"},
            "kind": {"type": "string", "enum": ["meeting", "lecture"]},
            "translate_to": {
                "type": "string",
                "description": "Optional target language for live translation, e.g. English or Hindi.",
            },
        },
        [],
    ),
    _fn(
        "meeting_stop",
        "Stop the current meeting/lecture recording, summarize it, save notes as an artifact and add action items to Mission Control.",
        {
            "id": {
                "type": "integer",
                "description": "Optional meeting id; latest recording by default.",
            }
        },
        [],
    ),
    _fn(
        "meeting_status",
        "Show recent meeting/lecture notes sessions and summaries.",
        {"id": {"type": "integer"}},
    ),
    _fn(
        "translate_text",
        "Translate short text into a target language (for live spoken translation).",
        {"text": {"type": "string"}, "to_language": {"type": "string"}},
        ["text", "to_language"],
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS}


def run(name: str, args: dict[str, Any], said: str) -> Any:
    args = args or {}
    try:
        if name == "meeting_start":
            m = start_meeting(
                str(args.get("title") or ""),
                str(args.get("kind") or "meeting"),
                str(args.get("translate_to") or ""),
            )
            extra = (
                f", live translation to {m['translate_to']}"
                if m["translate_to"]
                else ""
            )
            return f"Meeting notes session #{m['id']} '{m['title']}' started{extra}. Open the Meeting tab and click Start to capture audio."
        if name == "meeting_stop":
            mid = args.get("id")
            if mid in (None, ""):
                active = [m for m in list_meetings(10) if m["status"] == "recording"]
                if not active:
                    return "No meeting is currently recording."
                mid = active[0]["id"]
            m = stop_meeting(int(mid))
            return (
                f"Meeting #{m['id']} '{m['title']}' finished. Summary: {m['summary'][:400]}"
                + (
                    f" ({m.get('tasks_created', 0)} tasks added)"
                    if m.get("tasks_created")
                    else ""
                )
            )
        if name == "meeting_status":
            if args.get("id") not in (None, ""):
                m = get_meeting(int(args["id"]))
                return f"#{m['id']} [{m['status']}] {m['title']}: {m['summary'] or 'recording…'}"[
                    :1000
                ]
            ms = list_meetings(8)
            if not ms:
                return "No meetings or lectures recorded yet."
            return "\n".join(
                f"- #{m['id']} [{m['status']}] {m['kind']}: {m['title']}"
                + (f" — {m['summary'][:140]}" if m["summary"] else "")
                for m in ms
            )[:3000]
        if name == "translate_text":
            text = str(args.get("text") or "").strip()
            target = str(args.get("to_language") or "").strip()
            if not text or not target:
                return "I need text and a target language to translate."
            out = _translate(text, target)
            return out or "Translation failed."
        return f"Unknown meeting tool {name}."
    except ValueError as exc:
        return str(exc)
    except Exception as exc:
        return f"Meeting error: {exc}"


# -- HTTP ------------------------------------------------------------------------


class StartBody(BaseModel):
    title: str = ""
    kind: str = "meeting"
    translate_to: str = ""


class TranslateBody(BaseModel):
    text: str
    to: str = ""


@router.get("/v1/igris/meetings/overview")
def meetings_overview() -> dict[str, Any]:
    return overview()


@router.post("/v1/igris/meetings")
def meetings_start(body: StartBody) -> dict[str, Any]:
    return start_meeting(body.title, body.kind, body.translate_to)


@router.get("/v1/igris/meetings/{meeting_id}")
def meetings_get(meeting_id: int) -> dict[str, Any]:
    try:
        return get_meeting(meeting_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/v1/igris/meetings/{meeting_id}/chunk")
async def meetings_chunk(meeting_id: int, request: Request) -> dict[str, Any]:
    try:
        get_meeting(meeting_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    form = await request.form()
    upload = form.get("audio")
    if upload is None or not hasattr(upload, "read"):
        raise HTTPException(status_code=400, detail="audio file field is required")
    data = await upload.read()
    if len(data) > 15_000_000:
        raise HTTPException(status_code=413, detail="Audio chunk too large")
    try:
        import asyncio

        return await asyncio.to_thread(add_chunk, meeting_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/v1/igris/meetings/{meeting_id}/stop")
def meetings_stop(meeting_id: int) -> dict[str, Any]:
    try:
        return stop_meeting(meeting_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/v1/igris/meetings/{meeting_id}")
def meetings_delete(meeting_id: int) -> dict[str, Any]:
    return {"ok": delete_meeting(meeting_id)}


@router.post("/v1/igris/translate")
def translate_endpoint(body: TranslateBody) -> dict[str, Any]:
    if not body.text.strip() or not body.to.strip():
        raise HTTPException(
            status_code=400, detail="text and target language are required"
        )
    return {"text": _translate(body.text, body.to)}


def start() -> None:
    try:
        _ensure()
    except Exception:
        logger.warning("Meetings DB init failed", exc_info=True)
