"""Permission Center: per-tool allow / ask / deny policy for Igris's voice tools.

Policy lives in ``~/.igris/permissions.json`` (never in the repo). Defaults keep
today's behaviour: every tool is allowed unless the user changes it, and the
existing confirmation gates (email draft -> "send", risky PC actions) still run
before anything happens.

``ask`` holds the tool call in ``igris_brain._DRAFTS`` (kind ``"perm"``) and
runs it once only after the user clearly approves. ``deny`` refuses the call.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from igris.core.paths import get_config_dir
from igris.server.igris_safety import request_guard

logger = logging.getLogger(__name__)

POLICIES = ("allow", "ask", "deny")
router = APIRouter(dependencies=[Depends(request_guard)])

_LOCK = threading.RLock()
_CACHE: dict[str, Any] = {"path": None, "mtime": None, "data": None}


def _file():
    return get_config_dir() / "permissions.json"


def _defaults() -> dict[str, Any]:
    return {"default": "allow", "tools": {}, "updated_at": 0.0}


def _normalize(data: Any) -> dict[str, Any]:
    out = _defaults()
    if not isinstance(data, dict):
        return out
    if data.get("default") in POLICIES:
        out["default"] = data["default"]
    tools = data.get("tools")
    if isinstance(tools, dict):
        for name, policy in tools.items():
            if isinstance(name, str) and policy in POLICIES:
                out["tools"][name] = policy
    try:
        out["updated_at"] = float(data.get("updated_at") or 0.0)
    except (TypeError, ValueError):
        out["updated_at"] = 0.0
    return out


def _load() -> dict[str, Any]:
    path = _file()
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
        if mtime is None:
            data = _defaults()
        else:
            try:
                data = _normalize(json.loads(path.read_text(encoding="utf-8")))
            except Exception as exc:
                logger.warning(
                    "Permission Center file unreadable (%s); using defaults", exc
                )
                data = _defaults()
        _CACHE.update(path=str(path), mtime=mtime, data=data)
        return data


def _save(data: dict[str, Any]) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _normalize(data)
    data["updated_at"] = time.time()
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)
    with _LOCK:
        try:
            mtime = path.stat().st_mtime
        except OSError:
            mtime = None
        _CACHE.update(path=str(path), mtime=mtime, data=data)


def policy(tool: str) -> str:
    """Effective policy for *tool*: ``allow``, ``ask`` or ``deny``."""
    data = _load()
    return data["tools"].get(tool, data["default"])


def set_policy(tool: str, policy_name: str) -> dict[str, Any]:
    """Set a per-tool override, or the global default when *tool* is ``*``."""
    if not isinstance(tool, str) or not tool.strip():
        raise ValueError("tool is required")
    if policy_name not in POLICIES:
        raise ValueError(f"policy must be one of {', '.join(POLICIES)}")
    tool = tool.strip()
    with _LOCK:
        data = _normalize(_load())
        if tool in ("*", "default"):
            data["default"] = policy_name
        else:
            data["tools"][tool] = policy_name
        _save(data)
        return data


def reset() -> dict[str, Any]:
    with _LOCK:
        data = _defaults()
        _save(data)
        return data


def snapshot() -> dict[str, Any]:
    data = _load()
    return {
        "default": data["default"],
        "tools": dict(data["tools"]),
        "updated_at": data["updated_at"],
    }


def ask_prompt(tool: str, args: dict[str, Any] | None = None) -> str:
    """Short spoken question for a pending ``ask`` approval."""
    pretty = json.dumps(args or {}, ensure_ascii=False, default=str)
    if len(pretty) > 220:
        pretty = pretty[:217] + "…"
    label = tool.replace("_", " ")
    if pretty in ("{}", ""):
        return f"Permission Center: allow {label}?"
    return f"Permission Center: allow {label} with {pretty}?"


def tool_catalog() -> list[dict[str, Any]]:
    """Every voice tool the brain can offer, with its effective policy."""
    from igris.server import igris_brain

    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(tool: dict[str, Any], module: str) -> None:
        fn = tool.get("function") or {}
        name = str(fn.get("name") or "").strip()
        if not name or name in seen:
            return
        seen.add(name)
        out.append(
            {
                "name": name,
                "description": str(fn.get("description") or ""),
                "module": module,
                "policy": policy(name),
            }
        )

    for tool in igris_brain.TOOLS:
        add(tool, "brain")
    try:
        modules = igris_brain._modules()
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Permission Center could not list tool modules: %s", exc)
        modules = ()
    for mod in modules:
        mod_name = getattr(mod, "__name__", "tools").rsplit(".", 1)[-1]
        for tool in getattr(mod, "TOOLS", []) or []:
            add(tool, mod_name)
    try:
        from igris.server import connector_hub

        for tool in connector_hub.brain_tools():
            add(tool, "mcp")
    except Exception as exc:
        logger.debug("Permission Center could not list MCP tools: %s", exc)
    add(
        {
            "function": {
                "name": "selection_cloud",
                "description": "Confirm each cloud selection request. "
                "Local-only mode blocks external requests.",
            }
        },
        "quick_actions",
    )
    return out


# -- HTTP ------------------------------------------------------------------------


class PolicyBody(BaseModel):
    tool: str
    policy: str


@router.get("/v1/igris/permissions")
def permissions_get() -> dict[str, Any]:
    snap = snapshot()
    return {
        **snap,
        "policies": list(POLICIES),
        "catalog": tool_catalog(),
    }


@router.post("/v1/igris/permissions")
def permissions_set(body: PolicyBody) -> dict[str, Any]:
    try:
        data = set_policy(body.tool, body.policy)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "ok": True,
        "tool": body.tool,
        "policy": body.policy if body.tool not in ("*", "default") else data["default"],
        **data,
    }


@router.post("/v1/igris/permissions/reset")
def permissions_reset() -> dict[str, Any]:
    return {"ok": True, **reset()}
