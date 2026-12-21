"""Auto-update for source installs: check remote, fast-forward, backup branch, rollback."""

from __future__ import annotations

import json
import logging
import subprocess
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from igris.core.paths import get_config_dir
from igris.server.igris_safety import request_guard

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(request_guard)])

REPO_ROOT = Path(__file__).resolve().parents[3]


def _state_path() -> Path:
    return get_config_dir() / "update_state.json"


def _load_state() -> dict[str, Any]:
    try:
        return json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_state(state: dict[str, Any]) -> None:
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _git(
    repo: Path | str, args: list[str], timeout: float = 90.0
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
    )


def _is_git(repo: Path | str) -> bool:
    try:
        return (
            _git(repo, ["rev-parse", "--is-inside-work-tree"]).stdout.strip() == "true"
        )
    except Exception:
        return False


def _dirty(repo: Path | str) -> bool:
    try:
        out = _git(repo, ["status", "--porcelain"]).stdout.strip()
        return bool(out)
    except Exception:
        return False


def current_info(repo: Path | str | None = None) -> dict[str, Any]:
    repo = REPO_ROOT if repo is None else repo
    if not _is_git(repo):
        return {
            "repo": str(repo),
            "git": False,
            "current": "",
            "branch": "",
            "dirty": False,
        }
    head = _git(repo, ["rev-parse", "HEAD"]).stdout.strip()
    branch = _git(repo, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    subject = _git(repo, ["log", "-1", "--format=%s"]).stdout.strip()
    return {
        "repo": str(repo),
        "git": True,
        "current": head,
        "current_short": head[:7],
        "branch": branch,
        "subject": subject[:160],
        "dirty": _dirty(repo),
    }


def check_for_update(
    repo: Path | str | None = None, remote: str = "origin", branch: str = "main"
) -> dict[str, Any]:
    repo = REPO_ROOT if repo is None else repo
    info = current_info(repo)
    if not info["git"]:
        raise RuntimeError(
            "This install is not a git checkout, so git-based updates are unavailable."
        )
    try:
        probe = _git(repo, ["ls-remote", remote, f"refs/heads/{branch}"], timeout=30)
    except Exception as exc:
        raise RuntimeError(f"Could not reach the update server: {exc}") from exc
    if probe.returncode != 0 or not probe.stdout.strip():
        raise RuntimeError(
            f"Could not check {remote}/{branch}: {(probe.stderr or 'no remote branch').strip()[:200]}"
        )
    latest = probe.stdout.split()[0]
    available = latest != info["current"]
    notes = ""
    if available:
        have = _git(repo, ["cat-file", "-e", f"{latest}^{{commit}}"]).returncode == 0
        if have:
            notes = _git(repo, ["log", "-1", "--format=%s", latest]).stdout.strip()[
                :200
            ]
    return {
        **info,
        "latest": latest,
        "latest_short": latest[:7],
        "available": available,
        "notes": notes,
        "checked_at": time.time(),
    }


def _trigger_restart() -> None:
    try:
        from igris.server import igris_brain

        igris_brain._RESTART["at"] = time.time()
    except Exception:
        logger.warning("Could not signal desktop restart", exc_info=True)


def apply_update(
    repo: Path | str | None = None,
    *,
    restart: bool = True,
    remote: str = "origin",
    branch: str = "main",
) -> dict[str, Any]:
    repo = REPO_ROOT if repo is None else repo
    info = current_info(repo)
    if not info["git"]:
        raise ValueError("This install is not a git checkout.")
    if info["dirty"]:
        raise ValueError(
            "You have uncommitted local changes; commit or stash them before updating."
        )
    latest = check_for_update(repo, remote, branch)
    if not latest["available"]:
        return {
            "updated": False,
            "reason": "Already up to date.",
            "current": info["current"],
            "latest": latest["latest"],
        }
    before = info["current"]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = f"igris-backup-{stamp}"
    _git(repo, ["branch", "-f", backup, "HEAD"])
    fetch = _git(repo, ["fetch", remote, branch], timeout=120)
    if fetch.returncode != 0:
        raise ValueError(
            f"git fetch failed: {(fetch.stderr or fetch.stdout).strip()[:300]}"
        )
    merge = _git(repo, ["merge", "--ff-only", "FETCH_HEAD"])
    if merge.returncode != 0:
        raise ValueError(
            f"Update could not be applied cleanly (fast-forward failed): {(merge.stderr or merge.stdout).strip()[:300]}"
        )
    after = _git(repo, ["rev-parse", "HEAD"]).stdout.strip()
    state = {
        "before": before,
        "after": after,
        "backup_branch": backup,
        "applied_at": time.time(),
        "status": "applied",
    }
    _save_state(state)
    restarted = False
    if restart:
        _trigger_restart()
        restarted = True
    return {
        "updated": True,
        "before": before,
        "after": after,
        "backup_branch": backup,
        "restarting": restarted,
        **state,
    }


def rollback_update(
    repo: Path | str | None = None, *, restart: bool = True
) -> dict[str, Any]:
    repo = REPO_ROOT if repo is None else repo
    state = _load_state()
    before = str(state.get("before") or "")
    if not before:
        raise ValueError("No previous update to roll back.")
    info = current_info(repo)
    if not info["git"]:
        raise ValueError("This install is not a git checkout.")
    if info["dirty"]:
        raise ValueError(
            "You have uncommitted local changes; commit or stash them before rolling back."
        )
    res = _git(repo, ["reset", "--hard", before])
    if res.returncode != 0:
        raise ValueError(f"Rollback failed: {(res.stderr or res.stdout).strip()[:300]}")
    state.update(
        status="rolled_back", rolled_back_at=time.time(), after=info["current"]
    )
    _save_state(state)
    restarted = False
    if restart:
        _trigger_restart()
        restarted = True
    return {"rolled_back": True, "current": before, "restarting": restarted, **state}


def status(repo: Path | str | None = None) -> dict[str, Any]:
    repo = REPO_ROOT if repo is None else repo
    state = _load_state()
    try:
        check = check_for_update(repo)
        return {
            "ok": True,
            "update": check,
            "state": state,
            "can_rollback": bool(state.get("before")),
        }
    except Exception as exc:
        info = current_info(repo)
        return {
            "ok": False,
            "error": str(exc),
            "update": {**info, "available": False},
            "state": state,
            "can_rollback": bool(state.get("before")),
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
    _fn("check_updates", "Check whether a newer Igris version is available on GitHub."),
    _fn(
        "apply_update",
        "Download and install the available Igris update, then restart the desktop app. Only use when the user asks to update.",
    ),
    _fn(
        "rollback_update",
        "Roll back the last installed update to the previous version (only when the user asks).",
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS}


def run(name: str, args: dict[str, Any], said: str) -> Any:
    try:
        if name == "check_updates":
            res = check_for_update()
            if res["available"]:
                return (
                    f"Update available: {res['current_short']} → {res['latest_short']}"
                    + (f" — {res['notes']}" if res.get("notes") else ".")
                )
            return f"Igris is up to date ({res['current_short']})."
        if name == "apply_update":
            res = apply_update(restart=True)
            if not res.get("updated"):
                return "Igris is already up to date."
            return f"Updated to {str(res['after'])[:7]} (backup branch {res['backup_branch']}). Restarting now; I'll be back shortly."
        if name == "rollback_update":
            res = rollback_update(restart=True)
            return f"Rolled back to {str(res['current'])[:7]}. Restarting now."
        return f"Unknown update tool {name}."
    except ValueError as exc:
        return str(exc)
    except Exception as exc:
        return f"Update error: {exc}"


# -- HTTP ------------------------------------------------------------------------


class ApplyBody(BaseModel):
    restart: bool = True


@router.get("/v1/igris/updates/status")
def updates_status() -> dict[str, Any]:
    return status()


@router.post("/v1/igris/updates/apply")
def updates_apply(body: ApplyBody | None = None) -> dict[str, Any]:
    try:
        return apply_update(restart=body.restart if body else True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/v1/igris/updates/rollback")
def updates_rollback(body: ApplyBody | None = None) -> dict[str, Any]:
    try:
        return rollback_update(restart=body.restart if body else True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def start() -> None:
    try:
        state = _load_state()
        if state.get("status") == "applied" and _is_git(REPO_ROOT):
            head = _git(REPO_ROOT, ["rev-parse", "HEAD"]).stdout.strip()
            if head == state.get("after"):
                state["status"] = "running"
                state["verified_at"] = time.time()
                _save_state(state)
    except Exception:
        logger.debug("Update verify skipped", exc_info=True)
