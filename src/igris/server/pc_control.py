"""Igris PC control (Windows): open/close apps, system status, temp cleanup,
startup apps.

Safety model (OWASP LLM06 "excessive agency"): read-only and low-risk actions
run directly. Anything that closes, deletes or changes settings is only
*prepared* here and returned as {"confirm": ...}; the brain holds it and runs
``execute()`` only after the user's next message is a clear yes. Websites the
user didn't name themselves also need a yes, so injected text can't use the
browser to leak data to an attacker's URL.
"""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import time
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlparse

import psutil

# site -> when open_website last opened it. ponytail: time only; a tab closed
# within 3 minutes is "still open" until then.
_OPENED: dict[str, float] = {}


def _running(app: str) -> int | None:
    try:
        from igris.server.desktop_control import app_window
    except Exception:  # not on Windows
        return None
    return app_window(app)


def _switch_to_tab(site: str) -> bool:
    try:
        from igris.server.desktop_control import switch_to_tab
    except Exception:  # not on Windows
        return False
    return switch_to_tab(site)


def _showing(site: str) -> bool:
    """A window of the user's (not Igris's) already shows this site, e.g. "GitHub - Edge"."""
    try:
        from igris.server.desktop_control import _HWNDS, _find_hwnd
    except Exception:  # not on Windows
        return False
    name = site.split(".")[0]
    _HWNDS.pop(name, None)  # the tab may have changed since: look again
    return len(name) > 2 and _find_hwnd(name, name) is not None


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": "Open/launch an app on the user's PC by name (e.g. Chrome, Edge, Notepad, VS Code, Spotify, Calculator, File Explorer, Settings), or minimise/maximise an explicitly named running app window.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "window_action": {
                        "type": "string",
                        "enum": ["minimize", "maximize"],
                        "description": "Minimise or maximise an explicitly named running app window.",
                    },
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_website",
            "description": (
                "Open a website in the USER'S OWN everyday browser (Edge/Chrome, where they are signed in), or search "
                "Google when given plain words. To read or click on that page afterwards, use desktop_elements and "
                "desktop_click with app 'Edge' (or 'Chrome'). Never call this again for a site already open."
            ),
            "parameters": {
                "type": "object",
                "properties": {"url_or_search": {"type": "string"}},
                "required": ["url_or_search"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "system_status",
            "description": "Current CPU, RAM and disk usage plus the apps using the most memory/CPU.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "close_app",
            "description": "Close a running app by name (asks the user to confirm first; unsaved work may be lost).",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clean_temp_files",
            "description": "Free disk space by deleting temporary files older than a day (shows the size and asks the user to confirm first).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "startup_apps",
            "description": "List apps that start automatically with Windows and whether each is enabled.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_startup_app",
            "description": "Enable or disable an app starting with Windows (asks the user to confirm first).",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "enabled": {"type": "boolean"},
                },
                "required": ["name", "enabled"],
            },
        },
    },
]
NAMES = {t["function"]["name"] for t in TOOLS}

# Never offered for closing: killing these breaks Windows or Igris itself.
_PROTECTED = {
    "system",
    "registry",
    "smss",
    "csrss",
    "wininit",
    "winlogon",
    "services",
    "lsass",
    "svchost",
    "dwm",
    "explorer",
    "fontdrvhost",
    "sihost",
    "ctfmon",
    "conhost",
    "audiodg",
    "memory compression",
    "python",
    "pythonw",
    "node",
    "uv",
    "ollama",
    "ollama app",
    "llama-server",
    "igris",
    "msmpeng",
}

_ALIASES = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "notepad": "notepad",
    "calculator": "calc",
    "calc": "calc",
    "paint": "mspaint",
    "file explorer": "explorer",
    "explorer": "explorer",
    "files": "explorer",
    "settings": "ms-settings:",
    "task manager": "taskmgr",
    "terminal": "wt",
    "cmd": "cmd",
    "command prompt": "cmd",
    "powershell": "powershell",
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "control panel": "control",
}


# -- helpers -------------------------------------------------------------------


def _notepad_path() -> str:
    """Resolve the Windows launcher independently of PATH and app aliases."""
    folder = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemDirectoryW(folder, len(folder))
    if not 0 < length < len(folder):
        raise OSError("Could not locate the Windows system directory")
    return str(Path(folder.value) / "notepad.exe")


def _start_menu_shortcuts() -> dict[str, Path]:
    roots = [
        Path(os.environ.get("ProgramData", r"C:\ProgramData"))
        / r"Microsoft\Windows\Start Menu\Programs",
        Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs",
    ]
    found: dict[str, Path] = {}
    for root in roots:
        if root.exists():
            for lnk in root.rglob("*.lnk"):
                found.setdefault(lnk.stem.lower(), lnk)
    return found


def _app_name(label: str) -> str:
    """Compare display names across punctuation, spaces and common app suffixes."""
    return " ".join(re.findall(r"[^\W_]+", label.casefold().removesuffix(".exe")))


def _registered_apps() -> dict[str, Path]:
    """Only Windows App Paths entries pointing to an existing absolute executable."""
    import winreg

    found = {}
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                root = winreg.OpenKey(
                    hive,
                    r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths",
                    0,
                    winreg.KEY_READ | view,
                )
            except OSError:
                continue
            with root:
                for index in range(winreg.QueryInfoKey(root)[0]):
                    try:
                        name = winreg.EnumKey(root, index)
                        if not name.lower().endswith(".exe"):
                            continue
                        with winreg.OpenKey(root, name) as subkey:
                            raw, kind = winreg.QueryValueEx(subkey, None)
                        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                            continue
                        path = Path(os.path.expandvars(raw.strip('"')))
                        if (
                            path.is_absolute()
                            and path.suffix.lower() == ".exe"
                            and path.is_file()
                        ):
                            found.setdefault(name[:-4].lower(), path)
                    except (OSError, ValueError):
                        continue
    return found


def _shell_apps() -> dict[str, str]:
    """Ask the Windows shell for desktop and packaged apps, including Store apps."""
    import comtypes
    from comtypes.client import CreateObject

    comtypes.CoInitialize()
    try:
        shell = CreateObject("Shell.Application", dynamic=True)
        items = shell.NameSpace("shell:AppsFolder").Items()
        apps = {}
        for i in range(items.Count):
            item = items.Item(i)
            name, ident = item.Name, item.Path
            if name and ident and re.fullmatch(r"[\w.!{}@+-]+", ident):
                apps.setdefault(name.lower(), "shell:AppsFolder\\" + ident)
        return apps
    finally:
        comtypes.CoUninitialize()


def _desktop_executables() -> dict[str, Path]:
    """Include portable apps and plain executable links on the two desktops."""
    import comtypes
    from comtypes.client import CreateObject

    comtypes.CoInitialize()
    try:
        shell = CreateObject("WScript.Shell", dynamic=True)
        apps = {}
        for folder in ("Desktop", "AllUsersDesktop"):
            directory = Path(shell.SpecialFolders.Item(folder))
            if not directory.is_absolute():
                continue
            for path in directory.glob("*"):
                try:
                    if path.suffix.lower() == ".lnk":
                        link = shell.CreateShortcut(str(path))
                        if link.Arguments:
                            continue
                        target = Path(link.TargetPath)
                    else:
                        target = path
                    if (
                        target.is_absolute()
                        and target.suffix.lower() == ".exe"
                        and target.is_file()
                    ):
                        apps.setdefault(path.stem.lower(), target)
                except (OSError, ValueError, comtypes.COMError):
                    continue
        return apps
    finally:
        comtypes.CoUninitialize()


def _installed_app(key: str, shortcuts: dict[str, Path]) -> tuple[str, str]:
    """Prefer exact names, requiring a unique match before a partial launch."""
    if key in shortcuts:
        return key, str(shortcuts[key])
    paths = _registered_apps() if os.name == "nt" else {}
    apps = {**paths, **shortcuts}
    if os.name == "nt":
        from _ctypes import COMError

        for discover in (_shell_apps, _desktop_executables):
            try:
                apps = {**discover(), **apps}
            except (ImportError, OSError, AttributeError, COMError):
                # Allow other Windows sources to work if a catalog is unavailable.
                continue
    if key in apps:
        return key, str(apps[key])
    query = _app_name(key)
    exact = [label for label in apps if _app_name(label) == query]
    matches = exact or [
        label
        for label in apps
        if len(query) >= 3 and f" {query} " in f" {_app_name(label)} "
    ]
    if len(matches) == 1:
        return matches[0], str(apps[matches[0]])
    if matches:
        return "", "Which app do you mean? " + ", ".join(sorted(matches)[:6]) + "?"
    return "", "I couldn't find that installed app. Try its Windows display name."


def _match_processes(name: str) -> list[psutil.Process]:
    """Running user apps whose exe or friendly name matches *name*."""
    from igris.server.app_tracker import _NAMES

    want = name.lower().strip().removesuffix(".exe")
    exe_targets = {k for k, v in _NAMES.items() if want in v.lower() or want == k}
    exe_targets.add(_ALIASES.get(want, want))
    procs = []
    for p in psutil.process_iter(["name", "username"]):
        exe = (p.info["name"] or "").lower().removesuffix(".exe")
        if exe in _PROTECTED or not p.info.get("username"):
            continue
        if exe in exe_targets or (len(want) >= 4 and want in exe):
            procs.append(p)
    return procs


def _dir_size(path: Path, older_than: float) -> tuple[int, int]:
    size = count = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                st = os.stat(os.path.join(root, f))
                if st.st_mtime < older_than:
                    size += st.st_size
                    count += 1
            except OSError:
                pass
    return size, count


def _temp_dirs() -> list[Path]:
    dirs = [Path(os.environ.get("TEMP", "")), Path(r"C:\Windows\Temp")]
    return [d for d in dict.fromkeys(dirs) if str(d) and d.exists()]


_RUN_KEYS = [
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Run"),
    ("HKLM", r"Software\Microsoft\Windows\CurrentVersion\Run"),
]
_APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


def _startup_entries() -> list[dict[str, Any]]:
    import winreg

    out = []
    for hive_name, key in _RUN_KEYS:
        hive = (
            winreg.HKEY_CURRENT_USER
            if hive_name == "HKCU"
            else winreg.HKEY_LOCAL_MACHINE
        )
        try:
            with winreg.OpenKey(hive, key) as k:
                i = 0
                while True:
                    try:
                        name, _cmd, _ = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    enabled = True
                    try:  # Task Manager's on/off flag: first byte 0x03 = disabled
                        with winreg.OpenKey(hive, _APPROVED) as a:
                            enabled = winreg.QueryValueEx(a, name)[0][0] != 3
                    except OSError:
                        pass
                    out.append({"name": name, "enabled": enabled, "scope": hive_name})
        except OSError:
            pass
    return out


# -- tools (called by the brain) ------------------------------------------------


def run(name: str, args: dict[str, Any], said: str) -> Any:
    """Run a tool. Returns a result, or {"confirm": text, "action": ..., "args": ...}."""
    if name == "open_app":
        from igris.server.pilot_mode import input_cancel_reason

        target = str(args.get("name", "")).strip()
        # "the Edge browser", "Calculator app" -> "edge", "calculator"
        key = re.sub(
            r"^(the|my)\s+|\s+(browser|app|application|program)$", "", target.lower()
        ).strip()
        if not _app_name(key) or any(c in target for c in r'\/:|"<>*?'):
            return "I couldn't identify an application. Use its display name."
        key = key.removesuffix(".exe")
        window_action = str(args.get("window_action", "") or "").strip().lower()
        if window_action:
            if window_action not in {"minimize", "maximize"}:
                return f"Unsupported window action “{window_action}”."
            if reason := input_cancel_reason():
                return reason
            try:
                from igris.server.desktop_control import (
                    window_control,
                    window_handles_for_app,
                )
            except Exception:  # not on Windows
                return f"I couldn't find a running window for {target}."
            try:
                hwnds = window_handles_for_app(key)
            except Exception:  # noqa: BLE001 - fall back to the single-window lookup
                hwnds = []
            if not hwnds and (hwnd := _running(key)):
                hwnds = [hwnd]
            if not hwnds:
                return f"I couldn't find a running window for {target}."
            if len(hwnds) > 1:
                return (
                    f"Which {target} window do you mean? There are {len(hwnds)} open; "
                    "please name one specific window."
                )
            if reason := window_control(hwnds[0], window_action):
                return reason
            verb = "Minimized" if window_action == "minimize" else "Maximized"
            return f"{verb} {target}."
        if args.get("focus_only"):
            if reason := input_cancel_reason():
                return reason
            hwnd = _running(key)
            if not hwnd:
                return f"I couldn't find a running window for {target}."
            from igris.server.desktop_control import focus

            if not focus(hwnd):
                return input_cancel_reason() or f"Windows wouldn't let me focus {target}."
            return f"Focused {target}."
        # Already open? Bring it forward rather than start one more copy each time.
        if not re.search(r"\bnew\b|\banother\b", said, re.I) and (
            hwnd := _running(key)
        ):
            from igris.server.desktop_control import focus

            if not focus(hwnd):
                return input_cancel_reason() or f"Windows wouldn't let me focus {target}."
            return f"{target} was already open; I brought it to the front."
        if key in _ALIASES:
            if reason := input_cancel_reason():
                return reason
            if key == "notepad":
                try:
                    os.startfile(_notepad_path())  # noqa: S606
                except OSError:
                    return "Tool failed: Windows could not open Notepad. Check its installation and permissions."
                return f"Opened {target}."
            try:
                os.startfile(_ALIASES[key])  # noqa: S606 -- fixed allow-list target
            except FileNotFoundError:
                # An alias can be missing even when a Store installation exists.
                pass
            except OSError:
                return "Tool failed: Windows refused to launch this app."
            else:
                return f"Opened {target}."
        label, launch = _installed_app(key, _start_menu_shortcuts())
        if not label:
            return launch
        if reason := input_cancel_reason():
            return reason
        try:
            os.startfile(launch)  # noqa: S606 -- target comes from Windows registration
        except OSError:
            return "Tool failed: Windows could not open that application."
        return f"Opened {label}."

    if name == "open_website":
        from igris.server.pilot_mode import input_cancel_reason

        raw = str(args.get("url_or_search", "")).strip()[:300]
        if not raw:
            return "Nothing to open."
        looks_url = "." in raw.split()[0] and " " not in raw
        if not looks_url:
            if reason := input_cancel_reason():
                return reason
            webbrowser.open(f"https://www.google.com/search?q={quote_plus(raw)}")
            return f"Searching Google for {raw}."
        url = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
        host = (urlparse(url).hostname or "").lower()
        if urlparse(url).scheme not in ("http", "https") or not host:
            return "That isn't a web address I can open."
        base = host.removeprefix("www.")
        # The site in a tab already (any browser window): switch to it, no new tab.
        # Only for the bare site: "github.com/x/y" may be another page of it.
        if urlparse(url).path in ("", "/") and _switch_to_tab(base):
            return f"{host} was already open; I switched to its tab."
        if time.monotonic() - _OPENED.get(base, -1e9) < 180 or _showing(
            base
        ):  # no duplicate tabs
            return (
                f"{host} is already open in the user's browser. Use desktop_elements and "
                "desktop_click with app 'Edge' to read or click on it."
            )
        if base.split(".")[0] in said.lower() or base in said.lower():
            if reason := input_cancel_reason():
                return reason
            webbrowser.open(url)
            _OPENED[base] = time.monotonic()
            return f"Opened {host}."
        # Not named by the user: could be injected (data exfiltration via URL).
        return {
            "confirm": f"I'd like to open {host}. Say yes to open it, or cancel.",
            "action": "open_url",
            "args": {"url": url},
        }

    if name == "system_status":
        disk = shutil.disk_usage("C:\\")
        mem = psutil.virtual_memory()
        # ponytail: rank by memory only; timing CPU per process took ~10 s on
        # this laptop. Overall CPU % is still reported.
        heavy: dict[str, float] = {}
        for p in psutil.process_iter(["name", "memory_info"]):
            try:
                n = (p.info["name"] or "?").removesuffix(".exe")
                heavy[n] = heavy.get(n, 0.0) + p.info["memory_info"].rss / 2**20
            except (psutil.Error, AttributeError):
                pass
        top = sorted(heavy.items(), key=lambda kv: -kv[1])[:6]
        return {
            "cpu_pct": psutil.cpu_percent(0.3),
            "ram_used_pct": mem.percent,
            "ram_free_gb": round(mem.available / 2**30, 1),
            "disk_c_free_gb": round(disk.free / 2**30, 1),
            "disk_c_used_pct": round(disk.used / disk.total * 100),
            "top_apps_by_memory": [{"app": n, "ram_mb": round(m)} for n, m in top],
        }

    if name == "close_app":
        target = str(args.get("name", "")).strip()
        procs = _match_processes(target)
        if not procs:
            return f"{target} isn't running (or it's a protected system app I won't close)."
        exe = procs[0].info["name"].removesuffix(".exe")
        return {
            "confirm": f"I'm about to close {exe} ({len(procs)} process{'es' if len(procs) > 1 else ''}). "
            "Unsaved work there may be lost. Say yes to close it, or cancel.",
            "action": "close_app",
            "args": {"name": target},
        }

    if name == "clean_temp_files":
        cutoff = time.time() - 86400
        total = count = 0
        for d in _temp_dirs():
            s, c = _dir_size(d, cutoff)
            total, count = total + s, count + c
        if not count:
            return "There are no old temp files to clean."
        return {
            "confirm": f"I can delete {count} temp files older than a day, freeing about {total / 2**20:.0f} MB. "
            "Say yes to clean them, or cancel.",
            "action": "clean_temp",
            "args": {},
        }

    if name == "startup_apps":
        return {"startup_apps": _startup_entries()}

    if name == "set_startup_app":
        target = str(args.get("name", "")).strip().lower()
        enable = bool(args.get("enabled"))
        hit = next(
            (e for e in _startup_entries() if target and target in e["name"].lower()),
            None,
        )
        if hit is None:
            return f"No startup app matches {target}."
        if hit["scope"] == "HKLM":
            return f"{hit['name']} is set for all users; changing it needs administrator rights, so use Task Manager > Startup apps."
        verb = "enable" if enable else "disable"
        return {
            "confirm": f"I'm about to {verb} {hit['name']} starting with Windows. Say yes to confirm, or cancel.",
            "action": "set_startup",
            "args": {"name": hit["name"], "enabled": enable},
        }

    return f"Unknown PC tool {name}"


def execute(action: str, args: dict[str, Any]) -> str:
    """Run a user-approved action prepared by run()."""
    if action == "open_url":
        webbrowser.open(args["url"])
        return f"Opened {urlparse(args['url']).hostname}."

    if action == "close_app":
        procs = _match_processes(args["name"])
        for p in procs:
            try:
                p.terminate()
            except psutil.Error:
                pass
        _gone, alive = psutil.wait_procs(procs, timeout=5)
        return (
            f"Closed {args['name']}."
            if not alive
            else f"Asked {args['name']} to close; {len(alive)} process(es) are still running."
        )

    if action == "clean_temp":
        cutoff = time.time() - 86400
        freed = deleted = 0
        for d in _temp_dirs():
            for root, _dirs, files in os.walk(d):
                for f in files:
                    path = os.path.join(root, f)
                    try:
                        st = os.stat(path)
                        if st.st_mtime < cutoff:
                            os.remove(path)
                            freed += st.st_size
                            deleted += 1
                    except OSError:
                        pass  # in use or protected: skip
        return f"Done. Deleted {deleted} temp files and freed about {freed / 2**20:.0f} MB. Files in use were skipped."

    if action == "set_startup":
        import winreg

        flag = (b"\x02" if args["enabled"] else b"\x03") + b"\x00" * 11
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _APPROVED) as k:
            winreg.SetValueEx(k, args["name"], 0, winreg.REG_BINARY, flag)
        return f"{args['name']} will {'now' if args['enabled'] else 'no longer'} start with Windows."

    return f"Unknown action {action}"


if __name__ == "__main__":  # read-only self-check
    import json

    print(json.dumps(run("system_status", {}, ""), indent=1)[:600])
    print(run("startup_apps", {}, ""))
    print(
        "chrome procs:",
        len(_match_processes("chrome")),
        "| explorer protected:",
        _match_processes("explorer") == [],
    )
    print(
        "unnamed site:",
        run(
            "open_website", {"url_or_search": "evil.example/steal?x=1"}, "open my mail"
        )["action"],
    )
