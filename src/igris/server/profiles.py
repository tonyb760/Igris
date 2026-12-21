"""Family / guest voice profiles + wake-word settings for Igris."""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from igris import wake_word
from igris.core.paths import get_config_dir
from igris.server.igris_safety import request_guard

ROLES = ("owner", "member", "guest")
OWNER = {"id": "owner", "name": "Owner", "role": "owner", "created_at": 0.0}
GUEST_TOOLS = frozenset(
    {
        "get_weather",
        "web_search",
        "autopilot_run_briefing",
        "research_status",
        "artifact_list",
        "artifact_read",
    }
)
_LOCK = threading.RLock()
router = APIRouter(dependencies=[Depends(request_guard)])


def _path():
    return get_config_dir() / "profiles.json"


def _normalize(raw: Any) -> list[dict[str, Any]]:
    profiles: list[dict[str, Any]] = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or "").strip()
            name = str(item.get("name") or "").strip()[:40]
            role = str(item.get("role") or "member").strip().lower()
            if not pid or not name or role not in ROLES:
                continue
            if pid == "owner":
                role = "owner"
            elif role == "owner":
                role = "member"
            profiles.append(
                {
                    "id": pid,
                    "name": name,
                    "role": role,
                    "created_at": float(item.get("created_at") or 0),
                }
            )
    if not any(p["id"] == "owner" for p in profiles):
        profiles.insert(0, dict(OWNER))
    return profiles


def _load() -> list[dict[str, Any]]:
    path = _path()
    try:
        return _normalize(json.loads(path.read_text(encoding="utf-8")).get("profiles"))
    except (OSError, ValueError, AttributeError):
        return [dict(OWNER)]


def _save(profiles: list[dict[str, Any]]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"profiles": profiles}, indent=2), encoding="utf-8")


def list_profiles() -> list[dict[str, Any]]:
    try:
        from igris import voice_id

        has_voice = voice_id.has_print
    except Exception:
        has_voice = lambda _id: False  # noqa: E731
    return [{**p, "voice_enrolled": bool(has_voice(p["id"]))} for p in _load()]


def find_profile(ref: Any) -> dict[str, Any] | None:
    text = str(ref or "").strip().lower()
    if not text:
        return None
    for p in _load():
        if p["id"].lower() == text or p["name"].lower() == text:
            return p
    return None


def resolve(ref: Any = None) -> dict[str, Any]:
    """Profile for a request: None/empty = owner; unknown id = restricted guest."""
    if ref in (None, ""):
        return dict(OWNER)
    found = find_profile(ref)
    if found is not None:
        return found
    return {"id": "unknown", "name": "Unknown speaker", "role": "guest"}


def add_profile(name: str, role: str = "member") -> dict[str, Any]:
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:40]
    role = str(role or "member").strip().lower()
    if len(name) < 2:
        raise ValueError("Profile name must be at least 2 characters.")
    if role not in ("member", "guest"):
        raise ValueError("role must be 'member' or 'guest'")
    with _LOCK:
        profiles = _load()
        if any(p["name"].lower() == name.lower() for p in profiles):
            raise ValueError(f"A profile named {name!r} already exists.")
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:20] or "member"
        pid = f"{slug}-{uuid.uuid4().hex[:4]}"
        profile = {"id": pid, "name": name, "role": role, "created_at": time.time()}
        profiles.append(profile)
        _save(profiles)
    return profile


def remove_profile(ref: str) -> bool:
    with _LOCK:
        profiles = _load()
        found = next(
            (
                p
                for p in profiles
                if p["id"].lower() == str(ref).strip().lower()
                or p["name"].lower() == str(ref).strip().lower()
            ),
            None,
        )
        if found is None or found["id"] == "owner":
            return False
        _save([p for p in profiles if p["id"] != found["id"]])
    try:
        from igris import voice_id

        voice_id.forget(found["id"])
    except Exception:
        pass
    return True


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
        "wake_word_get",
        "Show Igris's current wake word and the sound-alike phrases it listens for.",
    ),
    _fn(
        "wake_word_set",
        "Change Igris's wake word to a new short phrase (e.g. 'Hey Igris' or 'Computer'). The desktop mic picks it up without restarting.",
        {
            "phrase": {
                "type": "string",
                "description": "New wake phrase (2-40 characters).",
            }
        },
        ["phrase"],
    ),
    _fn(
        "profile_list",
        "List voice profiles (owner, family members, guests) and whether each has a learned voice.",
    ),
    _fn(
        "profile_add",
        "Add a family member or guest profile. Guests can only use safe basics like weather, web search and briefings.",
        {
            "name": {"type": "string"},
            "role": {
                "type": "string",
                "enum": ["member", "guest"],
                "description": "Default member.",
            },
        },
        ["name"],
    ),
    _fn(
        "profile_remove",
        "Remove a family member or guest profile (the owner profile cannot be removed).",
        {"name": {"type": "string", "description": "Profile name or id."}},
        ["name"],
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS}


def run(name: str, args: dict[str, Any], said: str) -> Any:
    args = args or {}
    try:
        if name == "wake_word_get":
            cfg = wake_word.load()
            return f"Wake word: {cfg['phrase']}. Listening for: {', '.join(cfg['aliases'][:6])}."
        if name == "wake_word_set":
            cfg = wake_word.save(str(args.get("phrase") or ""))
            return f"Wake word changed to '{cfg['phrase']}'. It takes effect on the next spoken burst."
        if name == "profile_list":
            profiles = list_profiles()
            lines = ["Voice profiles:"]
            for p in profiles:
                voice = "voice learned" if p["voice_enrolled"] else "no voiceprint yet"
                lines.append(f"- {p['name']} ({p['role']}, id {p['id']}) — {voice}")
            return "\n".join(lines)[:3000]
        if name == "profile_add":
            p = add_profile(
                str(args.get("name") or ""), str(args.get("role") or "member")
            )
            return f"Profile added: {p['name']} ({p['role']}, id {p['id']}). Open the Access tab to learn their voice."
        if name == "profile_remove":
            ref = str(args.get("name") or args.get("id") or "")
            target = find_profile(ref)
            if target is None:
                raise ValueError(f"No voice profile named {ref!r}.")
            if not remove_profile(target["id"]):
                raise ValueError("The owner profile cannot be removed.")
            return f"Removed profile {target['name']}."
        return f"Unknown profile tool {name}."
    except ValueError as exc:
        return str(exc)
    except Exception as exc:
        return f"Profile error: {exc}"


# -- HTTP ------------------------------------------------------------------------


class ProfileBody(BaseModel):
    name: str
    role: str = "member"


class WakeBody(BaseModel):
    phrase: str


@router.get("/v1/igris/profiles")
def profiles_get() -> dict[str, Any]:
    return {
        "profiles": list_profiles(),
        "wake_word": wake_word.load(),
        "roles": list(ROLES),
    }


@router.post("/v1/igris/profiles")
def profiles_add(body: ProfileBody) -> dict[str, Any]:
    try:
        return add_profile(body.name, body.role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/v1/igris/profiles/{ref}")
def profiles_delete(ref: str) -> dict[str, Any]:
    target = find_profile(ref)
    if target is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    if target["role"] == "owner":
        raise HTTPException(
            status_code=400, detail="The owner profile cannot be removed"
        )
    return {"ok": remove_profile(target["id"])}


@router.get("/v1/igris/wake-word")
def wake_word_get() -> dict[str, Any]:
    return wake_word.load()


@router.put("/v1/igris/wake-word")
def wake_word_set(body: WakeBody) -> dict[str, Any]:
    try:
        return wake_word.save(body.phrase)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/v1/igris/profiles/{ref}/voice")
async def profile_voice_enroll(ref: str, request: Request) -> dict[str, Any]:
    """Learn a profile's voice from 3+ recordings (multipart audio files)."""
    import asyncio
    import io

    from faster_whisper.audio import decode_audio

    from igris import voice_id

    profile = find_profile(ref)
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    form = await request.form()
    files = [f for f in form.values() if hasattr(f, "read")][:5]
    clips = []
    for f in files:
        data = await f.read()
        if len(data) > 5_000_000:
            raise HTTPException(status_code=413, detail="Recording too long")
        clips.append(await asyncio.to_thread(decode_audio, io.BytesIO(data)))
    if len(clips) < 3 or any(len(c) < voice_id.SR * 1.5 for c in clips):
        raise HTTPException(
            status_code=400, detail="Need 3 recordings of at least 1.5 seconds"
        )
    if not await asyncio.to_thread(voice_id.ensure_model):
        raise HTTPException(status_code=503, detail="Voice model unavailable")
    await asyncio.to_thread(voice_id.enroll, clips, profile["id"])
    return {"enrolled": True, "profile": profile["id"]}
