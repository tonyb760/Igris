"""Custom wake word configuration + matching helpers (used by server & desktop)."""

from __future__ import annotations

import json
import re
import threading
from typing import Any

from igris.core.paths import get_config_dir

DEFAULT = "Igris"
DEFAULT_ALIASES = [
    "igris",
    "igriss",
    "igres",
    "igress",
    "igrees",
    "egris",
    "egress",
    "egres",
    "ingris",
    "iggris",
    "igrus",
    "eegris",
    "eegress",
    "i gris",
    "e gris",
]
_FILLERS = {"hey", "hi", "he", "ok", "okay", "yo"}
_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {"path": None, "mtime": None, "data": None}


def _path():
    return get_config_dir() / "wake_word.json"


def _aliases_for(phrase: str) -> list[str]:
    low = re.sub(r"\s+", " ", phrase.strip().lower())
    if low == DEFAULT.lower():
        return list(DEFAULT_ALIASES)
    words = [w for w in re.split(r"[\s\-_]+", low) if w]
    core = list(words)
    while core and core[0] in _FILLERS:
        core.pop(0)
    core = core or words
    out: list[str] = [low, " ".join(core), "".join(core)]
    if len(core) <= 2:
        out += [w for w in core if len(w) >= 4]
    return list(dict.fromkeys(a for a in out if len(a) >= 3))


def _default() -> dict[str, Any]:
    return {"phrase": DEFAULT, "aliases": list(DEFAULT_ALIASES), "updated_at": 0.0}


def load() -> dict[str, Any]:
    path = _path()
    with _LOCK:
        try:
            mtime = path.stat().st_mtime
        except OSError:
            mtime = None
        if (
            _CACHE["path"] == str(path)
            and _CACHE["mtime"] == mtime
            and mtime is not None
        ):
            return _CACHE["data"]
        data = _default()
        if mtime is not None:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                phrase = re.sub(r"\s+", " ", str(raw.get("phrase") or "")).strip()[:40]
                if phrase:
                    aliases = [
                        str(a).strip().lower()
                        for a in (raw.get("aliases") or [])
                        if str(a).strip()
                    ]
                    data = {
                        "phrase": phrase,
                        "aliases": aliases or _aliases_for(phrase),
                        "updated_at": float(raw.get("updated_at") or 0),
                    }
            except Exception:
                pass
        _CACHE.update(path=str(path), mtime=mtime, data=data)
        return data


def save(phrase: str) -> dict[str, Any]:
    phrase = re.sub(r"\s+", " ", str(phrase or "")).strip()[:40]
    if len(phrase) < 2:
        raise ValueError("Wake word must be at least 2 characters.")
    if not re.search(r"[a-zA-Z]", phrase):
        raise ValueError("Wake word must contain letters.")
    data = {
        "phrase": phrase,
        "aliases": _aliases_for(phrase),
        "updated_at": __import__("time").time(),
    }
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    with _LOCK:
        try:
            mtime = path.stat().st_mtime
        except OSError:
            mtime = None
        _CACHE.update(path=str(path), mtime=mtime, data=data)
    return data


def _alts(cfg: dict[str, Any]) -> str:
    aliases = cfg.get("aliases") or [cfg.get("phrase") or DEFAULT]
    escaped = [re.escape(a).replace(r"\ ", r"[\s\-_]*") for a in aliases]
    return "(?:" + "|".join(sorted(set(escaped), key=len, reverse=True)) + ")"


def any_regex(cfg: dict[str, Any] | None = None):
    cfg = cfg or load()
    return re.compile(r"(?<!\w)" + _alts(cfg) + r"(?!\w)", re.I)


def prefix_regex(cfg: dict[str, Any] | None = None):
    cfg = cfg or load()
    return re.compile(
        r"^\W*(?:(?:hey|hi|he|okay|ok|yo)\W+)?\W*" + _alts(cfg) + r"\b\W*", re.I
    )
