"""Igris desktop control: real mouse clicks and key presses in any Windows app.

Igris finds *where* to click with Windows UI Automation (the accessibility
tree screen readers use: every button's name and on-screen rectangle), then
moves the real mouse there and clicks, like a person would. That also works on
the browser's own prompts (e.g. Edge's "Open DevTools?") and native apps.

Safety (OWASP LLM06): clicking anything that sounds destructive or outbound
(delete, send, buy, install, ...) and risky key combos (Alt+F4, Shift+Delete,
...) are only *prepared* ({"confirm": ...}) and run after the user's "yes".
Password fields (flagged by Windows itself) are never typed into.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import functools
import hashlib
import json
import math
import os
import re
import time
from typing import Any, Callable, NamedTuple

import psutil

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "desktop_elements",
            "description": "List the buttons, links, menus, fields and section headings visible in a desktop app window "
            "(any app, incl. the browser's own prompts), numbered in page order. Use before desktop_click. The numbers are only ids: "
            "'the first result/video' is the first one under the matching heading, not #1.",
            "parameters": {
                "type": "object",
                "properties": {
                    "app": {
                        "type": "string",
                        "description": "App name, e.g. Edge, File Explorer, Settings, Notepad; empty = the active window",
                    },
                    "background": {
                        "type": "boolean",
                        "description": "Read a specific background window via UI Automation without taking focus or using the mouse/keyboard.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_click",
            "description": "Really click (with the mouse) an item in a desktop app window: its number "
            "from desktop_elements (id, preferred: exact) or its visible name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "element_id": {
                        "type": "string",
                        "description": "Stable id from desktop_elements details",
                    },
                    "name": {"type": "string"},
                    "app": {"type": "string"},
                    "double": {"type": "boolean"},
                    "right": {"type": "boolean"},
                    "background": {
                        "type": "boolean",
                        "description": "Use a supported semantic UI Automation pattern in the bound background window instead of the mouse.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_point",
            "description": "Last resort, by sight: when what you need isn't in desktop_elements (an icon "
            "without a name, a picture, something only visible) or clicks there do nothing, describe "
            "it and Igris looks at the window and clicks it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "description": "What it looks like and where, e.g. 'the heart icon under the video'",
                    },
                    "app": {"type": "string"},
                    "double": {"type": "boolean"},
                    "right": {"type": "boolean"},
                },
                "required": ["target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_type",
            "description": "Type text with the real keyboard into a field (its number from desktop_elements "
            "as id, or its name) or the focused field of a desktop app.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "id": {"type": "integer"},
                    "element_id": {
                        "type": "string",
                        "description": "Stable id from desktop_elements details",
                    },
                    "field": {"type": "string"},
                    "app": {"type": "string"},
                    "background": {
                        "type": "boolean",
                        "description": "Set the value with ValuePattern in the bound background window instead of typing with the keyboard.",
                    },
                    "replace": {
                        "type": "boolean",
                        "description": "Explicit replacement intent for background text entry. Required before replacing a non-empty field and still requires confirmation.",
                    },
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_keys",
            "description": "Press a real key or shortcut in a desktop app, e.g. 'f12', 'ctrl+s', 'ctrl+shift+i', 'enter', 'alt+tab'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "keys": {"type": "string"},
                    "app": {"type": "string"},
                    "background": {
                        "type": "boolean",
                        "description": "Use a semantic UI Automation pattern in the bound background window instead of physical keys.",
                    },
                },
                "required": ["keys"],
            },
        },
    },
]
NAMES = {t["function"]["name"] for t in TOOLS}

_RISKY = re.compile(
    r"\b(delete|remove|erase|format|uninstall|install|send|post|publish|submit|buy|pay|purchase|order|"
    r"transfer|empty recycle|reset|sign out|log ?out|shut ?down|restart|turn off|allow|grant|accept|agree)\b"
    r"|^close( tab| window)?$",  # the browser's own Close shuts every tab
    re.I,
)
_TEXT_BOXES = {"Edit", "Document", "ComboBox"}
_RISKY_KEYS = {
    "alt+f4",
    "ctrl+w",
    "ctrl+shift+w",
    "shift+delete",
    "delete",
    "ctrl+shift+delete",
    "ctrl+alt+delete",
    "win+l",
}

_VK = {
    "ctrl": 0x11,
    "control": 0x11,
    "shift": 0x10,
    "alt": 0x12,
    "win": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "tab": 0x09,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "pageup": 0x21,
    "pagedown": 0x22,
    "home": 0x24,
    "end": 0x23,
    "insert": 0x2D,
    "printscreen": 0x2C,
}
_VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})
# Arrows/navigation keys must carry the extended-key flag or some apps treat
# them as numpad keys / ignore Alt+Left back navigation.
_EXTENDED_KEYS = {
    0x21,
    0x22,
    0x23,
    0x24,
    0x25,
    0x26,
    0x27,
    0x28,
    0x2D,
    0x2E,
}

_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32


# -- real input --------------------------------------------------------------------


def focus(hwnd: int) -> bool:
    """Bring a window to the foreground reliably.

    Windows only lets the app that owns the foreground take focus. Attaching
    our thread's input to the foreground thread for a moment makes us part of
    that owner, so SetForegroundWindow is honoured (no Alt-key trick needed).
    """
    if _input_blocked():
        return False
    if _user32.IsIconic(hwnd):
        _user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    fg = _user32.GetForegroundWindow()
    if fg == hwnd:
        return True
    me = _kernel32.GetCurrentThreadId()
    fg_thread = _user32.GetWindowThreadProcessId(fg, None)
    target_thread = _user32.GetWindowThreadProcessId(hwnd, None)
    for t in {fg_thread, target_thread} - {me}:
        _user32.AttachThreadInput(me, t, True)
    try:
        _user32.BringWindowToTop(hwnd)
        _user32.SetForegroundWindow(hwnd)
        _user32.SetFocus(hwnd)
    finally:
        for t in {fg_thread, target_thread} - {me}:
            _user32.AttachThreadInput(me, t, False)
    time.sleep(0.15)
    if _user32.GetForegroundWindow() != hwnd:  # last resort: the Alt-tap unlock
        if _input_blocked():
            return False
        _user32.keybd_event(0x12, 0, 0, 0)
        _user32.keybd_event(0x12, 0, 2, 0)
        _user32.SetForegroundWindow(hwnd)
        time.sleep(0.15)
    return _user32.GetForegroundWindow() == hwnd


def _input_blocked(
    hwnd: int | None = None, expected: tuple[int, int] | None = None
) -> str:
    """Stop before another native input if Talon is cancelled or focus is lost."""
    from igris.server import pilot_mode

    reason = ""
    if hwnd is not None and _user32.GetForegroundWindow() != hwnd:
        reason = "The foreground window changed, so I stopped."
    return pilot_mode.input_cancel_reason(expected, reason=reason)


def press(combo: str, hwnd: int | None = None) -> str | None:
    """Press e.g. 'f12', 'ctrl+shift+i' with real key events."""
    keys = [k.strip().lower() for k in combo.split("+") if k.strip()]
    vks = []
    for k in keys:
        if k in _VK:
            vks.append(_VK[k])
        elif len(k) == 1 and k.isalnum():
            vks.append(ord(k.upper()))
        else:
            raise ValueError(f"Unknown key: {k}")
    held = []
    try:
        for vk in vks:
            if reason := _input_blocked(hwnd):
                return reason
            flags = 0x0001 if vk in _EXTENDED_KEYS else 0  # KEYEVENTF_EXTENDEDKEY
            _user32.keybd_event(vk, 0, flags, 0)
            held.append(vk)
    finally:
        for vk in reversed(held):
            flags = 0x0001 if vk in _EXTENDED_KEYS else 0
            _user32.keybd_event(vk, 0, flags | 0x0002, 0)
    return None


GLIDE = (
    False  # Talon mode: the pointer flies to its target so the user sees where it acts
)


# Talon's floating cursor (drawn by pilot_cursor): where it is and what it shows.
CURSOR: dict[str, Any] = {
    "x": 0.0,
    "y": 0.0,
    "state": "idle",
    "verb": "",
    "label": "",
    "step": 0,
    "typed": "",
    "target": None,
    "target_t": 0.0,
    "click_t": 0.0,
    "hidden": False,
    "linger": 0.0,
}


def aim(el: Any) -> None:
    """Talon: lock the cursor's brackets onto a control before acting on it."""
    if GLIDE and el.w and el.h:
        CURSOR.update(
            target=(el.x - el.w / 2, el.y - el.h / 2, el.x + el.w / 2, el.y + el.h / 2),
            target_t=time.time(),
        )


def _glide(x: int, y: int, hwnd: int | None = None) -> str | None:
    """Fly the pointer and Talon's cursor on a distance-scaled arc (150-300 ms)."""
    from igris.cursor_render import flight

    pt = (ctypes.c_long * 2)()
    _user32.GetCursorPos(pt)
    p0 = (pt[0], pt[1])
    duration = (150 + min(150, math.dist(p0, (x, y)) / 8)) / 1000
    CURSOR["state"] = "flying"
    started = time.monotonic()
    expected = p0
    # The overlay renders at 60 Hz. Use elapsed time rather than sleeping once
    # for each of 30 points: Windows scheduling can otherwise stretch the arc.
    while True:
        if reason := _input_blocked(hwnd, expected):
            return reason
        progress = min(1.0, (time.monotonic() - started) / duration)
        px, py = (x, y) if progress == 1.0 else flight(p0, (x, y), progress)
        CURSOR.update(x=px, y=py)
        expected = (int(px), int(py))
        _user32.SetCursorPos(*expected)
        if progress == 1.0:
            return None
        time.sleep(min(1 / 60, duration * (1 - progress)))


def click_at(
    x: int,
    y: int,
    *,
    double: bool = False,
    right: bool = False,
    hwnd: int | None = None,
    validate: Callable[[], bool] | None = None,
) -> str | None:
    """Move the real mouse to screen point (x, y) and click."""
    down, up = (0x0008, 0x0010) if right else (0x0002, 0x0004)
    if GLIDE:
        if reason := _glide(int(x), int(y), hwnd):
            return reason
        CURSOR.update(x=x, y=y, state="click", click_t=time.time())
    else:
        if reason := _input_blocked(hwnd):
            return reason
        _user32.SetCursorPos(int(x), int(y))
    # The curved glide already gives Windows time to settle the pointer. Keep a
    # short settle here, followed by fresh validation and the cancellation gate.
    time.sleep(0.02 if GLIDE else 0.05)
    for _ in range(2 if double else 1):
        if reason := _input_blocked(hwnd, (int(x), int(y))):
            return reason
        if validate is not None and not validate():
            from igris.server import pilot_mode

            return pilot_mode.input_cancel_reason(
                reason="The target changed before the click, so I stopped."
            )
        if reason := _input_blocked(hwnd, (int(x), int(y))):
            return reason
        if hwnd is not None:
            pt = (ctypes.c_long * 2)()
            _user32.GetCursorPos(pt)
            if (pt[0], pt[1]) != (int(x), int(y)):
                from igris.server import pilot_mode

                return pilot_mode.input_cancel_reason(
                    reason="The pointer moved before the click, so I stopped."
                )
        _user32.mouse_event(down, 0, 0, 0, 0)
        _user32.mouse_event(up, 0, 0, 0, 0)
        time.sleep(0.05)
    return _input_blocked(hwnd, (int(x), int(y))) or None


def type_text(
    text: str,
    hwnd: int | None = None,
    expected: tuple[int, int] | None = None,
    validate: Callable[[], bool] | None = None,
) -> str | None:
    """Type any Unicode text with real key events (no clipboard involved)."""
    from igris.server import pilot_mode

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", w.WORD),
            ("wScan", w.WORD),
            ("dwFlags", w.DWORD),
            ("time", w.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", w.LONG),
            ("dy", w.LONG),
            ("mouseData", w.DWORD),
            ("dwFlags", w.DWORD),
            ("time", w.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", w.DWORD), ("wParamL", w.WORD), ("wParamH", w.WORD)]

    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", w.DWORD), ("u", _U)]

    if expected is None:
        pt = (ctypes.c_long * 2)()
        _user32.GetCursorPos(pt)
        expected = (pt[0], pt[1])
    for ch in text.replace("\r\n", "\n").replace("\r", "\n"):
        if reason := _input_blocked(hwnd, expected):
            return reason
        if validate is not None and not validate():
            return pilot_mode.input_cancel_reason(
                reason="The focused field changed or became protected, so I stopped."
            )
        if reason := _input_blocked(hwnd, expected):
            return reason
        if GLIDE:  # Talon's chip shows the text as it goes in
            CURSOR.update(state="typing", typed=CURSOR["typed"] + ch)
        if ch == "\n":
            if reason := press("enter", hwnd):
                return reason
            continue
        units = ch.encode("utf-16-le")
        events = [
            INPUT(
                type=1,
                u=_U(
                    ki=KEYBDINPUT(
                        0, int.from_bytes(units[i : i + 2], "little"), flags, 0, 0
                    )
                ),
            )
            for i in range(0, len(units), 2)
            for flags in (0x0004, 0x0004 | 0x0002)
        ]
        inputs = (INPUT * len(events))(*events)
        sent = _user32.SendInput(len(inputs), inputs, ctypes.sizeof(INPUT))
        if sent != len(inputs):
            if 0 < sent < len(inputs) and sent % 2:
                _user32.SendInput(1, ctypes.byref(inputs[sent]), ctypes.sizeof(INPUT))
            return pilot_mode.input_cancel_reason(
                reason="Windows did not accept the complete text input. I stopped."
            )
        # Modern Windows editors can corrupt rapidly queued Unicode packets even
        # when SendInput reports success. Pace complete character pairs.
        time.sleep(0.025)
    return None


# -- UI Automation -----------------------------------------------------------------


# Opaque window target tokens: a title can change or be shared by several windows,
# so Talon and desktop tools carry this token between observations and actions.
# A token is valid only while its original window handle, process and process
# start time still agree and the window is still visible.
_TARGETS: dict[str, dict[str, Any]] = {}
_TARGET_LIMIT = 64
_TARGET_PREFIX = "win-"


def _window_pid(hwnd: int) -> int:
    pid = w.DWORD()
    try:
        _user32.GetWindowThreadProcessId(int(hwnd), ctypes.byref(pid))
    except Exception:  # noqa: BLE001 - invalid/synthetic handles in tests
        return 0
    return int(pid.value)


def _process_start(pid: int) -> int:
    if pid <= 0:
        return 0
    try:
        return int(psutil.Process(pid).create_time() * 1000)
    except Exception:  # noqa: BLE001 - process may have exited
        return 0


def _register_window_token(win: Any) -> str:
    """Return an opaque token for *win*, remembering hwnd+process identity."""
    hwnd = int(getattr(win, "NativeWindowHandle", 0) or 0)
    if hwnd <= 0:
        return ""
    pid = _window_pid(hwnd)
    created = _process_start(pid)
    digest = hashlib.sha1(f"{hwnd}:{pid}:{created}".encode()).hexdigest()[:16]
    token = _TARGET_PREFIX + digest
    _TARGETS.pop(token, None)
    _TARGETS[token] = {
        "hwnd": hwnd,
        "pid": pid,
        "created": created,
        "title": str(getattr(win, "Name", "") or "")[:120],
    }
    while len(_TARGETS) > _TARGET_LIMIT:
        _TARGETS.pop(next(iter(_TARGETS)))
    return token


def _target_problem(app: str) -> str:
    """Explain why an opaque target token is no longer safe, or return ''."""
    text = str(app or "").strip()
    if not text.startswith(_TARGET_PREFIX):
        return ""
    info = _TARGETS.get(text)
    if not info:
        return (
            "That window reference is stale or unknown, so I stopped. "
            "Call desktop_elements again to get the current window."
        )
    hwnd = int(info["hwnd"])
    try:
        if not _user32.IsWindow(hwnd) or not _user32.IsWindowVisible(hwnd):
            return "The target window is gone or hidden, so I stopped."
    except Exception:  # noqa: BLE001
        return "The target window could not be checked, so I stopped."
    pid = _window_pid(hwnd)
    if info["pid"] and pid != info["pid"]:
        return "The target window changed to another process, so I stopped."
    if info["created"] and _process_start(pid) != info["created"]:
        return "The target window's process was replaced, so I stopped."
    return ""


def _window(app: str) -> Any:
    """Top-level window for *app* (target token, process/title match, or active)."""
    import uiautomation as auto

    text = (app or "").strip()
    if text.startswith(_TARGET_PREFIX):
        if _target_problem(text):
            return None
        hwnd = int(_TARGETS[text]["hwnd"])
        try:
            control = auto.ControlFromHandle(hwnd)
            if control is not None and control.NativeWindowHandle == hwnd:
                return control
        except Exception:  # noqa: BLE001 - treated as stale by callers
            return None
        return None
    want = text.lower().removesuffix(".exe")
    if not want or want in {"active", "current", "this"}:
        return auto.ControlFromHandle(_front())
    hwnd = _find_hwnd(want, _APPS.get(want, want))
    return auto.ControlFromHandle(hwnd) if hwnd else None


def _ours(hwnd: int) -> bool:
    """Igris's own window: the HUD (titled "Igris"), or the orb, pill and cursor
    (this process)."""
    pid = w.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    buf = ctypes.create_unicode_buffer(64)
    _user32.GetWindowTextW(hwnd, buf, 64)
    return buf.value == "Igris" or pid.value == _kernel32.GetCurrentProcessId()


def _front() -> int:
    """The window in front, skipping Igris's own: the user just typed into the HUD,
    but means the page behind it."""
    fg = _user32.GetForegroundWindow()
    if not _ours(fg):
        return fg
    found: list[int] = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd: int, _lp: int) -> bool:  # top to bottom, in z-order
        if (
            _user32.IsWindowVisible(hwnd)
            and not _user32.IsIconic(hwnd)
            and _user32.GetWindowTextLengthW(hwnd)
            and not _user32.GetWindowLongW(hwnd, -20) & 0x80  # WS_EX_TOOLWINDOW
            and not _ours(hwnd)
        ):
            found.append(hwnd)
            return False
        return True

    _user32.EnumWindows(each, 0)
    return found[0] if found else fg


def app_window(app: str) -> int | None:
    """The app's own window if it is already open (never a browser tab that only
    mentions it), so "open Calculator" can reuse it instead of starting another."""
    want = app.lower().strip().removesuffix(".exe")
    return _find_hwnd(want, _APPS.get(want, want), min_rank=2) if want else None


_BROWSERS = {"msedge", "chrome", "firefox", "brave", "opera", "vivaldi"}
_NAVIGABLE = _BROWSERS | {"explorer"}


def active_window_info() -> dict[str, Any]:
    """Identity/kind of the active (non-Igris) window for deterministic routing."""
    hwnd = _front()
    pid = _window_pid(hwnd)
    try:
        exe = psutil.Process(pid).name().lower().removesuffix(".exe") if pid else ""
    except psutil.Error:
        exe = ""
    n = _user32.GetWindowTextLengthW(hwnd) if hwnd else 0
    buf = ctypes.create_unicode_buffer(n + 1)
    if hwnd:
        _user32.GetWindowTextW(hwnd, buf, n + 1)
    return {
        "hwnd": int(hwnd or 0),
        "title": buf.value,
        "exe": exe,
        "is_browser": exe in _BROWSERS,
        "navigation_supported": exe in _NAVIGABLE,
    }


def window_handles_for_app(app: str) -> list[int]:
    """Visible top-level windows belonging to an app (including minimised ones).

    Matches both process-name aliases and UWP-hosted windows whose exact title
    is the app name (Calculator/Settings run under ApplicationFrameHost).
    """
    want = (app or "").lower().strip().removesuffix(".exe")
    if not want or want in {"active", "current", "this"}:
        return []
    alias = _APPS.get(want, want)
    found: list[tuple[int, int]] = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd: int, _lp: int) -> bool:
        n = _user32.GetWindowTextLengthW(hwnd)
        if not n or not _user32.IsWindowVisible(hwnd):
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        _user32.GetWindowTextW(hwnd, buf, n + 1)
        if buf.value == "Igris" or _ours(hwnd):
            return True
        pid = _window_pid(hwnd)
        if pid and _automated(pid):
            return True
        try:
            exe = psutil.Process(pid).name().lower().removesuffix(".exe")
        except psutil.Error:
            exe = ""
        title = buf.value.lower()
        exe_hit = exe == alias or bool(alias and alias in exe)
        rank = (
            4
            if exe_hit and want in title
            else 3
            if title == want
            else 2
            if exe_hit
            else 0
        )
        if rank >= 2:
            found.append((rank, hwnd))
        return True

    _user32.EnumWindows(each, 0)
    found.sort(key=lambda item: -item[0])
    return [hwnd for _rank, hwnd in found]


def window_control(hwnd: int, action: str) -> str:
    """Minimise or maximise an explicit window and verify Windows applied it."""
    if action not in {"minimize", "maximize"}:
        return f"Unsupported window action “{action}”."
    from igris.server import pilot_mode

    if reason := pilot_mode.input_cancel_reason():
        return reason
    hwnd = int(hwnd)
    try:
        if not _user32.IsWindow(hwnd) or not _user32.IsWindowVisible(hwnd):
            return "The target window is gone, so I stopped."
        command = 6 if action == "minimize" else 3  # SW_MINIMIZE / SW_MAXIMIZE
        _user32.ShowWindow(hwnd, command)
        time.sleep(0.15)
        if action == "minimize":
            verified = bool(_user32.IsIconic(hwnd))
        else:
            verified = bool(_user32.IsZoomed(hwnd))
    except Exception:  # noqa: BLE001 - fail closed on any Win32 error
        return f"Windows wouldn't let me {action} that window."
    if not verified:
        return f"Windows didn't {action} that window, so I stopped."
    return ""


def switch_to_tab(site: str) -> bool:
    """Bring forward a browser tab already showing *site* ("github.com" -> a tab named
    "... GitHub"); False if none. ponytail: matches the tab title, not its URL."""
    name = site.lower().removeprefix("www.").split(".")[0]
    if len(name) < 3:
        return False
    import uiautomation as auto

    for hwnd in _windows(_BROWSERS):
        win = auto.ControlFromHandle(hwnd)
        for e in _snapshot(win, fresh=True):
            if e.type == "TabItem" and name in e.name.lower():
                if not focus(hwnd):
                    raise RuntimeError("Windows wouldn't let me focus the browser.")
                if reason := click_at(
                    e.x, e.y, hwnd=hwnd, validate=lambda: _target_at(e)
                ):
                    # Do not fall through to opening another tab after a stop.
                    raise RuntimeError(reason)
                return True
    return False


_APPS = {
    "edge": "msedge",
    "microsoft edge": "msedge",
    "chrome": "chrome",
    "file explorer": "explorer",
    "explorer": "explorer",
    "settings": "systemsettings",
    "vs code": "code",
    "vscode": "code",
    "calculator": "calculatorapp",
    "notepad": "notepad",
    "excel": "excel",
    "word": "winword",
    "winword": "winword",
    "powerpoint": "powerpnt",
    "powerpnt": "powerpnt",
    "outlook": "outlook",
    "onenote": "onenote",
    "snipping tool": "snippingtool",
    "terminal": "windowsterminal",
}


# Enumerating windows through UI Automation took ~4 s per call here; the plain
# Win32 window list is milliseconds. Matches remembered per app name.
_HWNDS: dict[str, int] = {}


@functools.lru_cache(maxsize=64)
def _automated(pid: int) -> bool:
    """A browser Igris drives itself (Playwright starts it with a debugging pipe)."""
    try:
        return "--remote-debugging-pipe" in " ".join(psutil.Process(pid).cmdline())
    except psutil.Error:
        return False


def _windows(exes: set[str], include_minimized: bool = False) -> list[int]:
    """The user's visible windows of these programs (not Igris's own)."""
    out: list[int] = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd: int, _lp: int) -> bool:
        if (
            _user32.IsWindowVisible(hwnd)
            and (include_minimized or not _user32.IsIconic(hwnd))
            and _user32.GetWindowTextLengthW(hwnd)
        ):
            pid = w.DWORD()
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            try:
                exe = psutil.Process(pid.value).name().lower().removesuffix(".exe")
            except psutil.Error:
                return True
            if exe in exes and not _automated(pid.value):
                out.append(hwnd)
        return True

    _user32.EnumWindows(each, 0)
    return out


def _hwnd_still_matches(hwnd: int, want: str, alias: str) -> bool:
    """A cached handle is only usable while its window still matches the app."""
    try:
        if not _user32.IsWindow(hwnd) or not _user32.IsWindowVisible(hwnd):
            return False
        n = _user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        _user32.GetWindowTextW(hwnd, buf, n + 1)
        title = buf.value.lower()
        if buf.value == "Igris" or _ours(hwnd):
            return False
        pid = _window_pid(hwnd)
        if pid and _automated(pid):
            return False
        try:
            exe = psutil.Process(pid).name().lower().removesuffix(".exe")
        except psutil.Error:
            exe = ""
        return (
            bool(title)
            and (exe == alias or bool(alias and alias in exe) or want in title)
            and bool(title or exe)
        )
    except Exception:  # noqa: BLE001 - any doubt means re-enumerate
        return False


def _find_hwnd(want: str, alias: str, min_rank: int = 1) -> int | None:
    cached = _HWNDS.get(want) if min_rank == 1 else None
    if cached and _hwnd_still_matches(cached, want, alias):
        return cached
    fg = _user32.GetForegroundWindow()
    exes: dict[int, str] = {}
    best: list[tuple[int, int]] = []  # (rank, hwnd)

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd: int, _lp: int) -> bool:
        n = _user32.GetWindowTextLengthW(hwnd)
        if not n or not _user32.IsWindowVisible(hwnd):
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        _user32.GetWindowTextW(hwnd, buf, n + 1)
        pid = w.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in exes:
            try:
                exes[pid.value] = (
                    psutil.Process(pid.value).name().lower().removesuffix(".exe")
                )
            except psutil.Error:
                exes[pid.value] = ""
        exe = exes[pid.value]
        if buf.value == "Igris" or _automated(pid.value):
            return True  # Igris's own HUD window or its own browser, never "the user's Edge"
        # UWP apps (Calculator, Settings) live in an ApplicationFrameHost window
        # titled with the app's name, so the title match covers them.
        # The app itself beats a window that only mentions it in its title (a browser
        # tab "calculator - Search" is not Calculator), and its main window beats its
        # helpers (Calculator's process also owns a "PopupHost" window). The one in
        # front breaks ties. 4: the process and the title, 3: the exact title,
        # 2: the process only, 1: only the title mentions it.
        title = buf.value.lower()
        exe_hit = exe == alias or bool(alias and alias in exe)
        rank = (
            4
            if exe_hit and want in title
            else 3
            if title == want
            else 2
            if exe_hit
            else 1
            if want in title
            else 0
        )
        if rank >= min_rank and (
            not best or rank > best[0][0] or (rank == best[0][0] and hwnd == fg)
        ):
            best[:] = [(rank, hwnd)]
        return True

    _user32.EnumWindows(each, 0)
    if best:
        if min_rank == 1:
            _HWNDS[want] = best[0][1]
        return best[0][1]
    return None


_CLICKABLE = {
    "ButtonControl",
    "HyperlinkControl",
    "MenuItemControl",
    "TabItemControl",
    "ListItemControl",
    "CheckBoxControl",
    "RadioButtonControl",
    "TreeItemControl",
    "SplitButtonControl",
    "EditControl",
    "ComboBoxControl",
    "DocumentControl",
}


class _El(NamedTuple):
    name: str
    type: str
    x: int  # screen point to click (centre of the control)
    y: int
    password: bool
    w: int = 0  # size, for the numbered tag drawn in its corner
    h: int = 0
    eid: str = ""  # opaque-ish stable id for this snapshot/session
    enabled: bool = True
    offscreen: bool = False
    actions: tuple[str, ...] = ()
    region: str = ""  # rough position inside the window (top-left, center...)
    patterns: tuple[str, ...] = ()  # actual UIA patterns reported by the provider


# A window is read in ONE cached UI Automation call (only the controls a screen
# reader can reach, only what's on screen) instead of one COM call per node:
# 3.3 s -> 0.1 s on a Facebook page. Reused for 15 s.
# ponytail: positions can go stale if the window moves within those 15 s; a name
# that isn't found, or a numbered item that moved, triggers a fresh read.
_CACHE: dict[int, tuple[float, list[_El], list[str], set[str] | None]] = {}
_TTL_S = 15
# Name, ControlType, BoundingRectangle, IsOffscreen, IsPassword,
# LocalizedControlType, IsEnabled, AutomationId, plus pattern availability flags.
_PROPS = (
    30005,
    30003,
    30001,
    30022,
    30019,
    30004,
    30010,
    30011,
    30031,
    30036,
    30041,
    30043,
    30028,
    30034,
)


def _cached_flag(e: Any, prop: int, default: bool = False) -> bool:
    try:
        getter = getattr(e, "GetCachedPropertyValue", None)
        if callable(getter):
            value = getter(prop)
            if value is not None:
                return bool(value)
    except Exception:  # noqa: BLE001 - providers may not expose every pattern
        pass
    return default


def _relative_region(rect: Any, box: Any) -> str:
    try:
        cx, cy = (rect.left + rect.right) / 2, (rect.top + rect.bottom) / 2
        width = max(1.0, float(box.right - box.left))
        height = max(1.0, float(box.bottom - box.top))
        hx = (
            "left"
            if cx < box.left + width / 3
            else "right"
            if cx > box.left + 2 * width / 3
            else "center"
        )
        vy = (
            "top"
            if cy < box.top + height / 3
            else "bottom"
            if cy > box.top + 2 * height / 3
            else "middle"
        )
        return "center" if (hx, vy) == ("center", "middle") else f"{vy}-{hx}"
    except Exception:  # noqa: BLE001
        return ""


def _actions_for(e: Any, kind: str, enabled: bool, local: str) -> tuple[str, ...]:
    if not enabled:
        return ()
    clickable = kind in _CLICKABLE or (kind == "GroupControl" and local)
    acts: list[str] = []
    if clickable or _cached_flag(
        e, 30031, kind in {"ButtonControl", "HyperlinkControl"}
    ):
        acts.append("click")
    if kind in {"EditControl", "DocumentControl", "ComboBoxControl"} or _cached_flag(
        e, 30043, False
    ):
        acts.extend(["type", "set_value"])
    if _cached_flag(e, 30041, kind in {"CheckBoxControl", "RadioButtonControl"}):
        acts.append("toggle")
    if _cached_flag(
        e, 30036, kind in {"TabItemControl", "ListItemControl", "RadioButtonControl"}
    ):
        acts.append("select")
    if _cached_flag(e, 30028, False) or kind in {"MenuItemControl", "ComboBoxControl"}:
        acts.append("expand")
    return tuple(dict.fromkeys(acts))


_PATTERN_PROPS = (
    (30031, "invoke"),
    (30043, "value"),
    (30036, "select"),
    (30041, "toggle"),
    (30028, "expand_collapse"),
    (30034, "scroll"),
)


def _patterns_for(e: Any) -> tuple[str, ...]:
    """Actual pattern availability flags from the provider (not type guesses)."""
    return tuple(name for prop, name in _PATTERN_PROPS if _cached_flag(e, prop, False))


def _element_id(e: Any, kind: str, name: str, rect: Any) -> str:
    auto_id = str(getattr(e, "CachedAutomationId", "") or "")
    runtime = ""
    try:
        getter = getattr(e, "GetCachedPropertyValue", None)
        if callable(getter):
            value = getter(30000)  # RuntimeIdProperty
            if value is not None:
                runtime = str(value)
    except Exception:  # noqa: BLE001
        pass
    raw = runtime or "|".join(
        (
            auto_id,
            kind,
            name,
            str((rect.left, rect.top, rect.right, rect.bottom)),
        )
    )
    return "el-" + hashlib.sha1(raw.encode()).hexdigest()[:12]


def _snapshot(win: Any, fresh: bool = False, unnamed: bool = False) -> list[_El]:
    """The window's items, page first. *unnamed* also keeps clickable controls with no
    name (icon buttons) for the marks drawn on a screenshot; that read isn't cached."""
    from uiautomation import uiautomation as U

    hwnd, now = win.NativeWindowHandle, time.monotonic()
    hit = _CACHE.get(hwnd)
    if hit and not fresh and not unnamed and now - hit[0] < _TTL_S:
        return hit[1]
    iu = U._AutomationClient.instance().IUIAutomation
    req = iu.CreateCacheRequest()
    for prop in _PROPS:
        req.AddProperty(prop)
    req.TreeScope = 7  # the element and everything under it
    # Raw view: the control view hides Edge's own address bar and Back/Forward.
    req.TreeFilter = iu.CreateAndCondition(
        iu.RawViewCondition, iu.CreatePropertyCondition(30022, False)
    )
    # Edge calls a long page's far-down links "not offscreen": keep what's in the window.
    box = win.BoundingRectangle
    # A browser's page itself isn't a target: clicking its middle hits whatever is
    # there, and as item #1 a small model took it for "the first result".
    browser = win.ClassName == "Chrome_WidgetWin_1"
    els: list[_El] = []
    web: list[_El] = []  # a browser's web page: its links come before tabs and toolbars
    texts: list[str] = []
    dialogs: set[str] | None = set()
    visited = 0
    seen_ids: dict[str, int] = {}
    try:  # a window closing mid-read raises a COM error: keep what was read
        stack = [(win.Element.BuildUpdatedCache(req), False, 0)]
        while stack and len(els) + len(web) < 400:
            e, in_page, depth = stack.pop()
            visited += 1
            kind = U.ControlTypeNames.get(e.CachedControlType, "")
            r = e.CachedBoundingRectangle
            on_screen = (
                r.right > r.left
                and r.bottom > r.top
                and box.left <= (r.left + r.right) // 2 <= box.right
                and box.top <= (r.top + r.bottom) // 2 <= box.bottom
            )
            in_page = in_page or (kind == "DocumentControl" and on_screen)
            name, local = e.CachedName or "", e.CachedLocalizedControlType or ""
            if depth and on_screen and kind == "WindowControl":
                dialogs.add(name)
            text = name.strip()
            if (
                visited <= 401
                and depth <= 15
                and len(texts) < 25
                and on_screen
                and kind == "TextControl"
                and not e.CachedIsPassword
                and len(text) <= 120
                and any(ch.isalnum() for ch in text)
                and text not in texts
            ):
                texts.append(text)
            if (
                not name
                and kind == "GroupControl"
                and re.search(r"video|audio", local, re.I)
            ):
                # A video has no name; clicking it plays or pauses (Facebook, YouTube).
                name = local[:1].upper() + local[1:]
            # Headings mark the page's sections ("Results", "Comments"), so "the first
            # result" means the first link after the Results heading, not above it.
            heading = kind == "TextControl" and local == "heading"
            into = web if in_page else els
            if (
                (name or (unnamed and kind in _CLICKABLE))
                and on_screen
                and (kind in _CLICKABLE or heading or name != e.CachedName)
                and not (browser and kind == "DocumentControl")
            ):
                el_type = "Heading" if heading else kind.removesuffix("Control")
                raw_eid = _element_id(e, kind, name, r)
                count = seen_ids.get(raw_eid, 0) + 1
                seen_ids[raw_eid] = count
                eid = raw_eid if count == 1 else f"{raw_eid}-{count}"
                is_enabled = bool(getattr(e, "CachedIsEnabled", True))
                is_offscreen = bool(getattr(e, "CachedIsOffscreen", False))
                el = _El(
                    name,
                    el_type,
                    (r.left + r.right) // 2,
                    (r.top + r.bottom) // 2,
                    kind == "EditControl" and bool(e.CachedIsPassword),
                    r.right - r.left,
                    r.bottom - r.top,
                    eid,
                    is_enabled,
                    is_offscreen or not on_screen,
                    _actions_for(e, kind, is_enabled, local),
                    _relative_region(r, box),
                    _patterns_for(e),
                )
                if not name or not (
                    into
                    and into[-1].name == name
                    and into[-1].x == el.x
                    and into[-1].y == el.y
                ):
                    into.append(el)
                elif (
                    not heading
                ):  # a list item or heading, then its own link: keep the link
                    into[-1] = el
            kids = e.GetCachedChildren()
            if kids:  # reversed onto the stack, so children come out in page order
                stack += [
                    (kids.GetElement(i), in_page, depth + 1)
                    for i in range(kids.Length - 1, -1, -1)
                ]
        if stack:  # the bounded walk was cut off before all direct children
            dialogs = None
    except Exception:  # noqa: BLE001, S110 - partial is better than nothing
        texts = []  # fall back to the independent text read on a partial tree
        dialogs = None
    els = web + els
    if not unnamed:
        _CACHE[hwnd] = (now, els, texts, dialogs)
    return els


def _texts(win: Any, limit: int = 15, browser: bool = False) -> list[str]:
    """Short text the window shows (Calculator's "Display is 42", a dialog's message):
    the controls list only has things to click, so results would be invisible.
    *browser* also walks a browser page's text for Talon, which reads only UIA."""
    import uiautomation as auto

    if (
        win.ClassName == "Chrome_WidgetWin_1" and not browser
    ):  # a browser page: the browser tools read it
        return []
    # desktop_elements has just refreshed this window's cached UIA tree. Read
    # its visible labels from that same pass instead of a second COM tree walk.
    hit = _CACHE.get(win.NativeWindowHandle)
    if hit and time.monotonic() - hit[0] < 2 and (hit[2] or hit[3] is not None):
        return hit[2][:limit]
    # Only retry incomplete observations. A complete empty tree is valid.
    out: list[str] = []
    for n, (c, _depth) in enumerate(auto.WalkControl(win, maxDepth=15)):
        if n > 400 or len(out) >= limit:
            break
        name = (c.Name or "").strip()
        if (
            c.ControlTypeName == "TextControl"
            and not getattr(c, "IsOffscreen", False)
            and not getattr(c, "IsPassword", False)
            and len(name) <= 120
            and any(ch.isalnum() for ch in name)  # not an icon glyph
            and name not in out
        ):
            out.append(name)
    return out


def _elements(win: Any, limit: int = 120) -> list[_El]:
    return _snapshot(win, fresh=True)[:limit]


def _invalidate(win: Any | int | None = None) -> None:
    """Drop cached UIA observations after a state-changing action."""
    if win is None:
        _CACHE.clear()
        return
    hwnd = win if isinstance(win, int) else getattr(win, "NativeWindowHandle", None)
    if hwnd:
        _CACHE.pop(int(hwnd), None)


# What desktop_elements last showed the model per window: "#12" means this list.
_SHOWN: dict[int, list[_El]] = {}


def _numbered(win: Any, n: Any) -> tuple[_El | None, str]:
    """Item #n as last shown, re-read now: refused (stale) if it moved or went away."""
    shown = _SHOWN.get(win.NativeWindowHandle) or []
    if not isinstance(n, int) or not 1 <= n <= len(shown):
        return (
            None,
            f"There is no item #{n}. Call desktop_elements to see the numbered list.",
        )
    was = shown[n - 1]
    current = _snapshot(win, fresh=True)
    if was.eid:
        matches = [e for e in current if e.eid == was.eid]
    else:
        matches = [e for e in current if (e.name, e.type) == (was.name, was.type)]
    matches = [
        e
        for e in matches
        if abs(e.x - was.x) <= 12 and abs(e.y - was.y) <= 12
    ]
    if len(matches) != 1:
        return None, (
            f"#{n} “{was.name}” is no longer there: the page changed. "
            "Call desktop_elements again and use the new numbers."
        )
    return matches[0], ""


def _el_by_id(win: Any, eid: str) -> tuple[_El | None, str]:
    """Resolve a stable element id against a fresh observation."""
    edge = str(eid or "").strip()
    if not edge:
        return None, "No element id was given."
    matches = [e for e in _snapshot(win, fresh=True) if e.eid == edge]
    if not matches:
        return None, (
            f"Element {edge} is stale: it is no longer on screen. "
            "Call desktop_elements again."
        )
    if len(matches) > 1:
        return None, f"Element {edge} is ambiguous on the current screen. Use the number instead."
    return matches[0], ""


_CLOUD_POINT_ENV = "IGRIS_SCREEN_CLOUD_VISION"


def _point_cloud_enabled() -> bool:
    """Explicit opt-in only: screen pictures stay local by default."""
    return os.environ.get(_CLOUD_POINT_ENV, "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


_POINT = (
    "Small numbered red tags mark the clickable things in this screenshot of a window. "
    'Which tag number is on: "{t}"? Reply with only the number, or NONE if it isn\'t there.'
)


def _locate(win: Any, target: str, allow_cloud: bool | None = None) -> _El | None:
    """Screen point of a described target, by sight. Free vision models can't place
    pixels (1-3 of 12 hits) but can read a number: so every clickable control Windows
    knows, named or not, gets a numbered tag on the screenshot ("set of marks") and the
    model names the tag. Local-only unless IGRIS_SCREEN_CLOUD_VISION explicitly opts in;
    only this window's picture is used, never logged."""
    if allow_cloud is None:
        allow_cloud = _point_cloud_enabled()
    import base64
    import io

    from PIL import ImageDraw, ImageFont, ImageGrab

    from igris.server import vision_mode

    r = win.BoundingRectangle
    sw, sh = _user32.GetSystemMetrics(0), _user32.GetSystemMetrics(1)
    box = (max(r.left, 0), max(r.top, 0), min(r.right, sw), min(r.bottom, sh))
    # The picture is of the screen: another app may cover it if focus fails.
    if not focus(win.NativeWindowHandle):
        return None
    CURSOR["hidden"] = True  # Talon's cursor must not be in the picture
    time.sleep(0.3)
    try:
        controls = _snapshot(win, fresh=True, unnamed=True)
        if any(e.password for e in controls) or _input_blocked(win.NativeWindowHandle):
            return None
        marks = [e for e in controls if e.type != "Heading"][:150]
        img = ImageGrab.grab(bbox=box).convert("RGB")
    finally:
        CURSOR["hidden"] = False
    if _input_blocked(win.NativeWindowHandle):
        return None
    draw, font = ImageDraw.Draw(img), ImageFont.load_default(size=15)
    for n, e in enumerate(marks, 1):
        # in the control's top-left corner: a tag on its centre hid small icons (the
        # bell became "Account menu" 3/3)
        x, y = e.x - e.w // 2 - box[0], e.y - e.h // 2 - box[1]
        tw = draw.textlength(str(n), font=font)
        draw.rectangle((x, y, x + tw + 4, y + 16), fill=(220, 0, 0))
        draw.text((x + 2, y), str(n), fill="white", font=font)
    k = min(1.0, 1600 / img.width)  # ponytail: 1600 px keeps the tags readable
    if k < 1:
        img = img.resize((round(img.width * k), round(img.height * k)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    if _input_blocked(win.NativeWindowHandle):
        return None
    try:
        said = vision_mode.look(
            base64.b64encode(buf.getvalue()).decode(),
            target,
            prompt=_POINT.format(t=target),
            local=True,
            prefer="nano-omni",
            allow_cloud=bool(allow_cloud),
        )
    except Exception:  # noqa: BLE001 - local model absent/unavailable: fail closed
        said = ""
    m = re.search(r"\d+", said or "")
    if not m or not 1 <= int(m[0]) <= len(marks):
        return None
    return marks[int(m[0]) - 1]


def _point(win: Any, app: str, args: dict[str, Any]) -> Any:
    """Find a described target by sight and click it, like Open Skydive's point command."""
    target = str(args.get("target", "")).strip()[:200]
    if not target:
        return "Say what to click."
    if any(e.password for e in _snapshot(win, fresh=True)):
        return "A password field is on screen, so I won't send a picture of it. Click it yourself."
    hit = _locate(win, target)
    if hit is None:
        extra = (
            ""
            if _point_cloud_enabled()
            else f" Cloud screen vision is off; set {_CLOUD_POINT_ENV}=1 to opt in."
        )
        return f"I looked locally but couldn't see “{target}” in {win.Name}.{extra}"
    if not hit.enabled:
        return f"“{hit.name or target}” is disabled, so I won't click it."
    payload = {
        "name": target,
        "app": app,
        "at": [hit.x, hit.y],
        "target_name": hit.name,
        "target_type": hit.type,
        "target_password": hit.password,
        "target_enabled": hit.enabled,
        "target_eid": hit.eid,
        "hwnd": win.NativeWindowHandle,
        "double": bool(args.get("double")),
        "right": bool(args.get("right")),
    }
    if _RISKY.search(target) or _RISKY.search(hit.name):
        return {
            "confirm": f"I'm about to click “{target}” in {win.Name}. That may delete, send, buy, "
            "install or change something. Say yes to click it, or cancel.",
            "action": "click",
            "args": payload,
        }
    return execute("click", payload)


def _dialogs(win: Any) -> set[str]:
    """Names of the dialogs/popups open over *win* (file picker, menu, prompt)."""
    names: set[str] = set()
    try:
        names = {
            c.Name for c in win.GetChildren() if c.ControlTypeName == "WindowControl"
        }
    except Exception:  # noqa: BLE001 - the window is closing
        names = set()
    hwnd = int(getattr(win, "NativeWindowHandle", 0) or 0)
    if hwnd:
        try:

            @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
            def each(other: int, _lp: int) -> bool:
                if other == hwnd or not _user32.IsWindowVisible(other):
                    return True
                if _user32.GetWindow(other, 4) != hwnd:  # GW_OWNER
                    return True
                n = _user32.GetWindowTextLengthW(other)
                if n:
                    buf = ctypes.create_unicode_buffer(n + 1)
                    _user32.GetWindowTextW(other, buf, n + 1)
                    if buf.value and buf.value != "Igris":
                        names.add(buf.value)
                return True

            _user32.EnumWindows(each, 0)
        except Exception:  # noqa: BLE001 - best-effort popup scan
            pass
    return names


def _visible_dialogs(win: Any) -> set[str]:
    """Visible dialogs from the just-completed observation, not action validation."""
    hit = _CACHE.get(win.NativeWindowHandle)
    if hit and time.monotonic() - hit[0] < 2 and hit[3] is not None:
        return hit[3]
    return _dialogs(win)


def shown_name(app: str, n: Any) -> str:
    """The name of item #n as last listed for *app* (for logs and tests)."""
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        win = _window(app)
        shown = _SHOWN.get(win.NativeWindowHandle, []) if win else []
    return shown[n - 1].name if isinstance(n, int) and 1 <= n <= len(shown) else ""


_SETTLE_MIN_S = 0.12  # let the action register before checking the screen
_SETTLE_STABLE_S = 0.16  # controls unchanged this long = settled
_SETTLE_MAX_S = 1.2


def _focused_info(hwnd: int | None = None) -> dict[str, Any]:
    """The focused control's name/type/value and context (never a password value)."""
    try:
        import uiautomation as auto

        focused = auto.GetFocusedControl()
        if focused is None:
            return {}
        if hwnd is not None:
            try:
                fh = int(getattr(focused, "NativeWindowHandle", 0) or 0)
                if fh:
                    root = int(_user32.GetAncestor(fh, 2) or fh)  # GA_ROOT
                    target_root = int(_user32.GetAncestor(int(hwnd), 2) or int(hwnd))
                    if root not in {int(hwnd), target_root}:
                        return {}  # focus belongs to another window, not our target
            except Exception:  # noqa: BLE001 - fail closed on identity doubt
                return {}
        full_kind = focused.ControlTypeName or ""
        kind = full_kind.removesuffix("Control")
        name = (focused.Name or "").strip()[:80]
        info: dict[str, Any] = {}
        if kind:
            info["type"] = kind
        if getattr(focused, "IsPassword", False):
            info["password"] = True
            return info
        if name:
            info["name"] = name
        enabled = bool(getattr(focused, "IsEnabled", True))
        info["enabled"] = enabled
        actions: list[str] = []
        if enabled:
            if full_kind in _CLICKABLE:
                actions.append("click")
            if kind in {"Edit", "Document", "ComboBox"}:
                actions.extend(["type", "set_value"])
            if kind in {"CheckBox", "RadioButton"}:
                actions.append("toggle")
            if kind in {"TabItem", "ListItem", "RadioButton"}:
                actions.append("select")
            if kind in {"MenuItem", "ComboBox"}:
                actions.append("expand")
        if actions:
            info["actions"] = list(dict.fromkeys(actions))
        rect = getattr(focused, "BoundingRectangle", None)
        if rect is not None:
            try:
                info["bounds"] = [rect.left, rect.top, rect.right, rect.bottom]
                box = rect
                if hwnd is not None:
                    try:
                        box = auto.ControlFromHandle(int(hwnd)).BoundingRectangle
                    except Exception:  # noqa: BLE001
                        box = rect
                if region := _relative_region(rect, box):
                    info["region"] = region
                identity = "|".join(
                    (
                        str(getattr(focused, "AutomationId", "") or ""),
                        full_kind,
                        name,
                        str((rect.left, rect.top, rect.right, rect.bottom)),
                    )
                )
                info["id"] = "el-" + hashlib.sha1(identity.encode()).hexdigest()[:12]
            except Exception:  # noqa: BLE001
                pass
        try:
            pattern = (
                focused.GetValuePattern()
                if hasattr(focused, "GetValuePattern")
                else focused.GetPattern(auto.PatternId.ValuePattern)
            )
            value = pattern.Value if pattern is not None else ""
        except Exception:  # noqa: BLE001 - most controls have no value pattern
            value = ""
        if value:
            info["value"] = str(value).strip()[:200]
        return info
    except Exception:  # noqa: BLE001 - focused control can vanish mid-read
        return {}


def _focused_for_window(win: Any) -> dict[str, Any]:
    """Call _focused_info with the target identity, staying test-stub friendly."""
    hwnd = int(getattr(win, "NativeWindowHandle", 0) or 0)
    try:
        return _focused_info(hwnd or None)
    except TypeError:  # legacy/monkeypatched zero-arg form
        return _focused_info()


def _settle_window(app: str, win: Any) -> tuple[Any, list[_El] | None]:
    """Wait until the target/active window's visible controls stop changing.

    After an action, a dialog can open and take the foreground: for the active
    window (empty *app*) this follows the new foreground window so Talon reads
    the new screen instead of the stale one."""
    start = time.monotonic()
    time.sleep(_SETTLE_MIN_S)
    last = None
    last_els: list[_El] | None = None
    stable_since = time.monotonic()
    current = win
    while time.monotonic() - start < _SETTLE_MAX_S:
        if not app:
            try:
                current = _window("") or current
            except Exception:  # noqa: BLE001 - window vanished mid-read
                pass
        try:
            snap = _snapshot(current, fresh=True)
            sig = (
                current.NativeWindowHandle,
                [
                    (e.eid, e.name, e.type, e.x, e.y, e.enabled, e.actions)
                    for e in snap
                ],
            )
            last_els = snap
        except Exception:  # noqa: BLE001 - window closing
            return current, last_els
        now = time.monotonic()
        if sig != last:
            last = sig
            stable_since = now
        elif now - stable_since >= _SETTLE_STABLE_S:
            return current, last_els
        time.sleep(0.08)
    return current, last_els


def _norm_label(text: str) -> str:
    text = (text or "").replace("&", " ").strip().lower()
    text = re.sub(r"(?:\.{3}|\u2026)$", "", text).strip()
    return re.sub(r"\s+", " ", text)


_TYPE_RANK = {
    "Button": 0,
    "SplitButton": 1,
    "Hyperlink": 2,
    "MenuItem": 3,
    "TabItem": 4,
    "CheckBox": 5,
    "RadioButton": 6,
    "Edit": 7,
    "ComboBox": 8,
    "ListItem": 9,
    "TreeItem": 10,
    "Document": 11,
    "Heading": 12,
}


def _find_checked(win: Any, name: str) -> tuple[_El | None, str]:
    """Find an item by name from a fresh read, explaining ambiguity when present."""
    want = _norm_label(name)
    if not want:
        return None, ""
    best_key: tuple[int, int, int, int] | None = None
    best: _El | None = None
    tied = False
    for el in _snapshot(win, fresh=True):
        label = _norm_label(el.name)
        if not label:
            continue
        if label == want:
            tier = 0
        elif want in label:
            tier = 1
        elif len(label) >= 3 and label in want:
            tier = 2
        else:
            continue
        key = (
            tier,
            _TYPE_RANK.get(el.type, 20),
            0 if el.enabled else 1,
            len(label),
        )
        if best_key is None or key < best_key:
            best_key, best, tied = key, el, False
        elif key == best_key:
            best, tied = None, True
    if best is None and tied:
        return (
            None,
            f"Multiple controls match “{name}”. Use its number or element id from desktop_elements.",
        )
    return best, ""


def _find(win: Any, name: str) -> _El | None:
    """Find an item by visible name from a fresh read (never a stale cache).

    Exact names win; then the tightest partial match, with action controls
    preferred over text fields/containers/headings when duplicate names exist."""
    return _find_checked(win, name)[0]


def _structure_sig(els: list[_El]) -> tuple[Any, ...]:
    """Structural screen signature for before/after change recognition."""
    return tuple(
        (e.eid or "", e.name, e.type, e.x, e.y, e.enabled, e.password) for e in els
    )


def _target_at(target: _El) -> bool:
    """Revalidate the element under the pointer after the animated movement."""
    import uiautomation as auto

    try:
        ctrl = auto.ControlFromPoint(target.x, target.y)
        for _ in range(8):  # the point may be over a child label of a button
            if ctrl is None:
                return False
            kind = ctrl.ControlTypeName.removesuffix("Control")
            name = ctrl.Name or ""
            if not name and kind == "Group":
                name = ctrl.LocalizedControlType or ""
            if kind == target.type and _norm_label(name) == _norm_label(target.name):
                rect = ctrl.BoundingRectangle
                if (
                    abs((rect.left + rect.right) // 2 - target.x) <= 12
                    and abs((rect.top + rect.bottom) // 2 - target.y) <= 12
                    and (kind != "Edit" or bool(ctrl.IsPassword) == target.password)
                    and (not target.enabled or bool(getattr(ctrl, "IsEnabled", True)))
                ):
                    return True
            ctrl = ctrl.GetParentControl()
    except Exception:  # noqa: BLE001 - never inject into an unknown changed target
        pass
    return False


# -- background mode (UI Automation patterns only, no input injection) -------------


_PATTERN_IDS = {
    "invoke": 10000,
    "value": 10002,
    "expand_collapse": 10005,
    "scroll": 10004,
    "select": 10010,
    "toggle": 10015,
}
_BACKGROUND_PATTERN_HINTS = (
    "Would you like me to switch to visible Talon mode? "
    "Say 'use visible mode' to switch, then repeat the request."
)


# Providers below activate/raise their app window when semantic patterns run.
# Background Mode refuses them before execution instead of stealing foreground.
_FOCUS_ACTIVATING_APPS = {
    "excel.exe",
    "winword.exe",
    "powerpnt.exe",
    "outlook.exe",
    "onenote.exe",
    "msedge.exe",
    "chrome.exe",
    "brave.exe",
    "firefox.exe",
    "opera.exe",
    "vivaldi.exe",
}


def _background_exe(win: Any) -> str:
    try:
        hwnd = int(getattr(win, "NativeWindowHandle", 0) or 0)
        pid = _window_pid(hwnd)
        return psutil.Process(pid).name().lower() if pid > 0 else ""
    except Exception:  # noqa: BLE001 - unknown/synthetic window
        return ""


def _foreground_window() -> int:
    try:
        return int(_user32.GetForegroundWindow() or 0)
    except Exception:  # noqa: BLE001
        return 0


# Background mutations are allowlisted by qualified app + operation. Unknown
# providers must not be called even once: a pattern may steal focus before any
# post-action check can observe it.
_BACKGROUND_MUTATION_RULES: dict[str, frozenset[str]] = {
    "notepad": frozenset({"type", "scroll"}),
    "calculator": frozenset({"click"}),
}
_BACKGROUND_TEXT_LIMIT = 2000


def _background_qualified_app(win: Any) -> str:
    exe = _background_exe(win)
    if exe == "notepad.exe":
        return "notepad"
    if exe in {"calculatorapp.exe", "calculator.exe"}:
        return "calculator"
    if exe == "applicationframehost.exe":
        title = str(getattr(win, "Name", "") or "").strip().casefold()
        if title == "calculator":
            return "calculator"
    return ""


def _background_focus_guard(win: Any, before: int | None = None) -> str:
    """Preflight known focus-stealing providers and verify focus didn't change."""
    if before is None:
        exe = _background_exe(win)
        if exe in _FOCUS_ACTIVATING_APPS:
            return (
                f"{exe} activates its window when UI Automation patterns run, so "
                "Background Mode won't use those patterns without foreground focus. "
                + _BACKGROUND_PATTERN_HINTS
            )
        return ""
    if not before:
        return (
            "Background Mode stopped: I couldn't verify which window had foreground "
            "focus before the background action, so I won't run it. "
            + _BACKGROUND_PATTERN_HINTS
        )
    after = _foreground_window()
    if not after:
        return (
            "Background Mode stopped: I couldn't verify the foreground window after "
            "the background action, so I won't continue. "
            + _BACKGROUND_PATTERN_HINTS
        )
    if after != before:
        return (
            f"Background Mode stopped: {getattr(win, 'Name', 'the app')} took "
            "foreground focus while the UI Automation pattern ran, so I won't "
            "continue as a background action. " + _BACKGROUND_PATTERN_HINTS
        )
    return ""


def _background_mutation_guard(win: Any, operation: str) -> tuple[int, str]:
    """Allow only qualified background mutations and require foreground identity."""
    if refusal := _background_focus_guard(win):
        return 0, refusal
    app = _background_qualified_app(win)
    allowed = _BACKGROUND_MUTATION_RULES.get(app, frozenset())
    if operation not in allowed:
        exe = _background_exe(win) or "this app"
        if app:
            return 0, (
                f"Background Mode doesn't support background {operation} in {app}; "
                "only qualified background actions are allowed. "
                + _BACKGROUND_PATTERN_HINTS
            )
        return 0, (
            f"Background Mode doesn't support background {operation} in {exe}; "
            "this app isn't qualified for background changes without foreground "
            "focus. " + _BACKGROUND_PATTERN_HINTS
        )
    before = _foreground_window()
    if not before:
        return 0, (
            "Background Mode stopped: I couldn't verify the foreground window "
            "before the background action, so I won't change anything. "
            + _BACKGROUND_PATTERN_HINTS
        )
    return before, ""


def _background_cancel() -> str:
    from igris.server import pilot_mode

    return pilot_mode.input_cancel_reason()


def _background_candidates(app: str) -> list[int]:
    """Visible, non-minimised windows belonging to *app* (no focus/launch)."""
    want = (app or "").strip()
    if not want or want.casefold() in {"active", "current", "this"}:
        return []
    out: list[int] = []
    seen: set[int] = set()
    for hwnd in window_handles_for_app(want):
        h = int(hwnd)
        if h in seen:
            continue
        seen.add(h)
        try:
            if (
                _user32.IsWindow(h)
                and _user32.IsWindowVisible(h)
                and not _user32.IsIconic(h)
            ):
                out.append(h)
        except Exception:  # noqa: BLE001 - closed mid-enumeration
            continue
    return out


def _background_window(app: str) -> tuple[Any | None, str]:
    """Resolve a bound token or a unique named window without taking focus."""
    import uiautomation as auto

    text = str(app or "").strip()
    if text.startswith(_TARGET_PREFIX):
        if problem := _target_problem(text):
            return None, problem
        try:
            hwnd = int(_TARGETS[text]["hwnd"])
            win = auto.ControlFromHandle(hwnd)
            if win is not None and int(win.NativeWindowHandle) == hwnd:
                return win, ""
        except Exception:  # noqa: BLE001 - treated as gone
            pass
        return None, "The background window disappeared, so I stopped."
    if not text or text.casefold() in {"active", "current", "this"}:
        return (
            None,
            "Background Mode needs a specific app name and never uses the active window.",
        )
    handles = _background_candidates(text)
    if not handles:
        return (
            None,
            f"I couldn't find one visible running window for {text}. "
            "Background Mode does not launch apps or take focus.",
        )
    if len(handles) > 1:
        return (
            None,
            f"I found {len(handles)} visible windows for {text}. Background Mode needs "
            "one specific window; close the extra windows or use visible Talon mode.",
        )
    win = auto.ControlFromHandle(handles[0])
    if win is None or int(win.NativeWindowHandle) != handles[0]:
        return None, "The background window disappeared, so I stopped."
    return win, ""


def _live_controls(win: Any):
    """Yield live UIA Control wrappers under *win* (same UIA tree, fresh)."""
    import uiautomation as auto

    try:
        items = auto.WalkControl(win, maxDepth=15)
    except Exception:  # noqa: BLE001 - closed window
        return
    for item in items:
        yield item[0] if isinstance(item, tuple) else item


def _live_matches(c: Any, target: _El) -> bool:
    try:
        kind = (getattr(c, "ControlTypeName", "") or "").removesuffix("Control")
        expected_kind = "Text" if target.type == "Heading" else target.type
        if kind != expected_kind:
            return False
        name = (getattr(c, "Name", "") or "").strip()
        if _norm_label(name) != _norm_label(target.name):
            return False
        r = getattr(c, "BoundingRectangle", None)
        if r is None:
            return False
        cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
        if abs(cx - target.x) > 12 or abs(cy - target.y) > 12:
            return False
        if expected_kind == "Edit" and bool(getattr(c, "IsPassword", False)) != target.password:
            return False
        return True
    except Exception:  # noqa: BLE001 - provider node vanished
        return False


def _find_live_control(win: Any, target: _El) -> Any | None:
    for c in _live_controls(win):
        if _live_matches(c, target):
            return c
    return None


def _live_pattern(control: Any, name: str) -> Any | None:
    import uiautomation as auto

    pid = _PATTERN_IDS.get(name)
    if pid is None:
        return None
    getter = getattr(control, "GetPattern", None)
    if callable(getter):
        try:
            pattern = getter(pid)
            if pattern is not None:
                return pattern
        except Exception:  # noqa: BLE001 - unsupported/broken provider
            return None
    raw = getattr(control, "Element", control)
    getter = getattr(raw, "GetCurrentPattern", None) or getattr(raw, "GetPattern", None)
    if not callable(getter):
        return None
    try:
        raw_pattern = getter(pid)
        if raw_pattern is None:
            return None
        create = getattr(auto, "CreatePattern", None)
        return create(pid, raw_pattern) if callable(create) else raw_pattern
    except Exception:  # noqa: BLE001 - provider doesn't support the pattern
        return None


def _pattern_ok(result: Any) -> bool:
    if isinstance(result, bool):
        return result
    if result is None:
        return False
    try:
        return int(result) == 0
    except Exception:  # noqa: BLE001
        return False


def _background_control(control: Any, target: _El) -> tuple[Any | None, str]:
    if target is None:
        return None, "I couldn't find that control in the background window."
    if not target.enabled:
        return None, f"“{target.name}” is disabled, so I won't operate on it."
    if target.password:
        return None, "That's a password field, so I won't operate on it. Please do that yourself."
    if control is None:
        return None, "The background control changed or is no longer there, so I stopped."
    if getattr(control, "IsEnabled", True) is False:
        return None, f"“{target.name}” is disabled, so I won't operate on it."
    if target.password or getattr(control, "IsPassword", False):
        return None, "That's a password field, so I won't operate on it. Please do that yourself."
    return control, ""


def _background_resolve(win: Any, args: dict[str, Any]) -> tuple[_El | None, str]:
    if args.get("id") is not None:
        return _numbered(win, args["id"])
    if args.get("element_id"):
        return _el_by_id(win, str(args["element_id"]))
    name = str(args.get("name") or args.get("field") or "").strip()
    if name:
        return _find_checked(win, name)
    return None, ""


def _background_values(win: Any, shown: list[_El]) -> dict[int, str]:
    """Current ValuePattern values for non-password fields in a background read."""
    needed = [
        (i, e)
        for i, e in enumerate(shown, 1)
        if "value" in e.patterns and not e.password and e.enabled
    ]
    if not needed:
        return {}
    live = list(_live_controls(win))
    values: dict[int, str] = {}
    for i, target in needed:
        control = next((c for c in live if _live_matches(c, target)), None)
        if control is None or getattr(control, "IsPassword", False):
            continue
        pattern = _live_pattern(control, "value")
        if pattern is None:
            continue
        try:
            value = getattr(pattern, "Value", None)
        except Exception:  # noqa: BLE001
            value = None
        if isinstance(value, str) and value:
            values[i] = value
    return values


def _background_elements(win: Any, app: str, args: dict[str, Any]) -> dict[str, Any] | str:
    rich = bool(args.get("rich"))
    settled = None
    if args.get("settle"):
        win, settled = _settle_window(app, win)
    if app.startswith(_TARGET_PREFIX):
        if problem := _target_problem(app):
            return problem
    else:
        handles = _background_candidates(app)
        if handles != [int(win.NativeWindowHandle)]:
            return "The background window changed, so I stopped."
    shown = _SHOWN[int(win.NativeWindowHandle)] = (
        settled[:120] if settled is not None else _elements(win)
    )
    items = [f"#{i} {e.type} {e.name[:60]}" for i, e in enumerate(shown, 1)]
    token = _register_window_token(win)
    values = _background_values(win, shown)
    page: dict[str, Any] = {
        "window": win.Name,
        "elements": items,
        "background": True,
    }
    if token:
        page["target"] = token
    if rich:
        disabled = [
            f"#{i} {e.type} {e.name[:60]}"
            for i, e in enumerate(shown, 1)
            if not e.enabled
        ]
        if disabled:
            page["disabled"] = disabled
        details = []
        for i, e in enumerate(shown, 1):
            bits = [f"{i}:"]
            if e.eid:
                bits.append(e.eid)
            if e.region:
                bits.append(e.region)
            bits.append("patterns=" + (",".join(e.patterns) if e.patterns else "none"))
            if not e.enabled:
                bits.append("disabled")
            if e.offscreen:
                bits.append("offscreen")
            if i in values:
                bits.append("value=" + json.dumps(values[i][:500]))
            details.append(" ".join(bits))
        if details:
            page["details"] = details
        if dialogs := sorted(_visible_dialogs(win)):
            page["dialogs"] = dialogs
    if texts := _texts(win, limit=25 if rich else 15, browser=rich):
        page["text"] = texts
    return {"page": page}


def _background_click(
    win: Any, app: str, args: dict[str, Any], confirmed: bool = False
) -> Any:
    if reason := _background_cancel():
        return reason
    target, why = _background_resolve(win, args)
    if target is None:
        if why:
            return why
        wanted = str(args.get("name") or "").strip()
        if wanted:
            return (
                f"I couldn't find a background-accessible control named “{wanted}” in "
                f"{win.Name}. Background Mode can't use the mouse or act on "
                "custom-rendered controls that UI Automation doesn't expose. "
                + _BACKGROUND_PATTERN_HINTS
            )
        return f"Name a control to click in the background window. {_BACKGROUND_PATTERN_HINTS}"
    if args.get("double") or args.get("right"):
        return (
            "Background Mode only supports semantic single clicks, not right-click or "
            "double-click. " + _BACKGROUND_PATTERN_HINTS
        )
    control = _find_live_control(win, target)
    control, why = _background_control(control, target)
    if control is None:
        return why
    _fg_before, refusal = _background_mutation_guard(win, "click")
    if refusal:
        return refusal
    if not confirmed and target.type not in _TEXT_BOXES and _RISKY.search(
        target.name or str(args.get("name") or "")
    ):
        payload = {
            "background": True,
            "app": app,
            "id": args.get("id"),
            "element_id": target.eid or str(args.get("element_id") or ""),
            "name": target.name,
            "double": False,
            "right": False,
        }
        return {
            "confirm": f"I'm about to click “{target.name}” in {win.Name} in the background. "
            "That may delete, send, buy, install or change something. Say yes to click it, or cancel.",
            "action": "click",
            "args": payload,
        }
    preferred = (
        ["toggle", "invoke", "select"]
        if target.type == "CheckBox"
        else ["select", "toggle", "invoke"]
        if target.type in {"RadioButton", "TabItem", "ListItem", "TreeItem"}
        else ["expand_collapse", "invoke", "select", "toggle"]
        if target.type in {"MenuItem", "ComboBox"}
        else ["invoke", "select", "toggle", "expand_collapse"]
    )
    for name in preferred:
        pattern = _live_pattern(control, name)
        if pattern is None:
            continue
        fg_before, refusal = _background_mutation_guard(win, "click")
        if refusal:
            return refusal
        try:
            if name == "invoke":
                if not callable(getattr(pattern, "Invoke", None)):
                    continue
                ok = _pattern_ok(pattern.Invoke())
                verb = f"Clicked “{target.name}” in {win.Name} in the background using InvokePattern."
            elif name == "select":
                if not callable(getattr(pattern, "Select", None)):
                    continue
                ok = _pattern_ok(pattern.Select())
                verb = f"Selected “{target.name}” in {win.Name} in the background using SelectionItemPattern."
            elif name == "toggle":
                if not callable(getattr(pattern, "Toggle", None)):
                    continue
                ok = _pattern_ok(pattern.Toggle())
                verb = f"Toggled “{target.name}” in {win.Name} in the background using TogglePattern."
            else:
                state = getattr(pattern, "ExpandCollapseState", None)
                if state in (1, 2):
                    if not callable(getattr(pattern, "Collapse", None)):
                        continue
                    ok = _pattern_ok(pattern.Collapse())
                    verb = f"Collapsed “{target.name}” in {win.Name} in the background using ExpandCollapsePattern."
                else:
                    if not callable(getattr(pattern, "Expand", None)):
                        continue
                    ok = _pattern_ok(pattern.Expand())
                    verb = f"Expanded “{target.name}” in {win.Name} in the background using ExpandCollapsePattern."
        except Exception:  # noqa: BLE001 - provider raised: try the next safe pattern
            continue
        if refusal := _background_focus_guard(win, fg_before):
            return refusal
        if ok:
            if reason := _background_cancel():
                return reason
            _invalidate(win)
            return verb
    return (
        f"This control doesn't support background click (no supported Invoke, "
        f"SelectionItem, Toggle or ExpandCollapse pattern). {_BACKGROUND_PATTERN_HINTS}"
    )


def _norm_text(text: Any) -> str:
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n")


def _looks_like_main_text_field(target: _El, win: Any) -> bool:
    """Only infer a target for text entry when it is clearly the main editor."""
    if target.type == "Document":
        return True
    name = (target.name or "").casefold()
    if any(
        word in name
        for word in ("text editor", "document", "content", "message body")
    ):
        return True
    try:
        box = win.BoundingRectangle
        window_area = max(1, (box.right - box.left) * (box.bottom - box.top))
        return target.w * target.h >= window_area * 0.2
    except Exception:  # noqa: BLE001
        return False


_BACKGROUND_APPROVAL_TTL_S = 120


def _text_fingerprint(text: str) -> str:
    """Fingerprint normalized text without retaining or logging its contents."""
    return hashlib.sha256(_norm_text(text).encode("utf-8")).hexdigest()[:32]


def _background_window_fingerprint(win: Any) -> str:
    hwnd = int(getattr(win, "NativeWindowHandle", 0) or 0)
    if hwnd <= 0:
        raw = f"instance:{id(win)}"
    else:
        pid = _window_pid(hwnd)
        raw = f"{hwnd}:{pid}:{_process_start(pid)}"
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def _background_control_fingerprint(control: Any, target: _El) -> str:
    rid: Any = None
    try:
        getter = getattr(control, "GetRuntimeId", None)
        if callable(getter):
            value = getter()
            if value:
                rid = tuple(str(x) for x in value)
    except Exception:  # noqa: BLE001 - provider identity unavailable
        rid = None
    auto_id = ""
    for attr in ("AutomationId", "CachedAutomationId"):
        try:
            value = getattr(control, attr, None)
        except Exception:  # noqa: BLE001
            value = None
        if value:
            auto_id = str(value)
            break
    kind = str(getattr(control, "ControlTypeName", "") or "")
    name = str(getattr(control, "Name", "") or "")
    try:
        r = control.BoundingRectangle
        rect: Any = [int(r.left), int(r.top), int(r.right), int(r.bottom)]
    except Exception:  # noqa: BLE001
        rect = None
    # Tests/synthetic providers without UIA identity still bind to the exact
    # object; real UIA controls use their stable runtime/automation identity.
    instance = "" if (rid or auto_id) else hex(id(control))
    parts = [
        rid,
        auto_id,
        instance,
        kind,
        name,
        rect,
        target.eid,
        target.type,
        target.name,
        target.x,
        target.y,
        target.password,
    ]
    return "ctl-" + hashlib.sha256(repr(parts).encode()).hexdigest()[:24]


def _replacement_approval(
    win: Any, target: _El, control: Any, existing: str
) -> dict[str, Any]:
    return {
        "content": _text_fingerprint(existing),
        "window": _background_window_fingerprint(win),
        "control": _background_control_fingerprint(control, target),
        "at": time.time(),
    }


def _approval_problem(
    approval: Any,
    *,
    existing: str,
    win: Any,
    target: _El,
    control: Any,
) -> str:
    if not isinstance(approval, dict):
        return "rejected"
    try:
        at = float(approval.get("at"))
    except (TypeError, ValueError):
        return "rejected"
    now = time.time()
    if at <= 0 or at > now + 5 or now - at > _BACKGROUND_APPROVAL_TTL_S:
        return "expired"
    if approval.get("window") != _background_window_fingerprint(win):
        return "window"
    if approval.get("control") != _background_control_fingerprint(control, target):
        return "control"
    if approval.get("content") != _text_fingerprint(existing):
        return "content"
    return ""


def _replacement_confirmation(
    win: Any,
    app: str,
    args: dict[str, Any],
    target: _El,
    control: Any,
    field: str,
    existing: str,
    text: str,
    *,
    problem: str = "",
) -> dict[str, Any]:
    label = target.name or field or win.Name
    payload: dict[str, Any] = {
        "background": True,
        "app": app,
        "text": text,
        "replace": True,
        "approval": _replacement_approval(win, target, control, existing),
    }
    if args.get("id") is not None:
        payload["id"] = args["id"]
    if args.get("element_id"):
        payload["element_id"] = str(args["element_id"])
    if field:
        payload["field"] = field
    elif target.eid:
        payload["element_id"] = target.eid
    elif target.name:
        payload["field"] = target.name
    reason = {
        "content": (
            "The field contents changed after the replacement approval was "
            "requested, so the old approval was invalidated. "
        ),
        "window": (
            "The target window changed after the replacement approval was "
            "requested, so the old approval was invalidated. "
        ),
        "control": (
            "The target control changed after the replacement approval was "
            "requested, so the old approval was invalidated. "
        ),
        "expired": (
            "The earlier replacement approval expired, so I need fresh confirmation. "
        ),
        "rejected": (
            "The earlier replacement approval was invalid or rejected, so I need "
            "fresh confirmation. "
        ),
    }.get(problem, "")
    return {
        "confirm": (
            f"{reason}“{label}” already contains text in {win.Name}. Say yes to "
            "replace its current contents in the background, or cancel; otherwise "
            "use visible Talon mode."
            if _norm_text(existing) != ""
            else f"{reason}“{label}” is now empty in {win.Name}. Say yes to enter "
            "the text in the background, or cancel; otherwise use visible Talon mode."
        ),
        "action": "type",
        "args": payload,
    }


def _background_type(
    win: Any, app: str, args: dict[str, Any], confirmed: bool = False
) -> Any:
    if reason := _background_cancel():
        return reason
    raw_text = args.get("text", "")
    text = "" if raw_text is None else str(raw_text)
    if len(text) > _BACKGROUND_TEXT_LIMIT:
        return (
            f"That text is {len(text)} characters; background text entry is limited "
            f"to {_BACKGROUND_TEXT_LIMIT} characters and I won't truncate it. Split "
            "the text or use visible Talon mode. " + _BACKGROUND_PATTERN_HINTS
        )
    field = str(args.get("field") or args.get("name") or "").strip()
    if re.search(r"pass(word|code)|\bpin\b|otp|cvv|card number", field, re.I):
        return "I don't type passwords, PINs, codes or card numbers. Please type that yourself."
    target, why = _background_resolve(win, args)
    if (
        target is None
        and not why
        and not field
        and args.get("id") is None
        and not args.get("element_id")
    ):
        snapshot = _snapshot(win, fresh=True)
        candidates = [
            e for e in snapshot if e.enabled and not e.password and "value" in e.patterns
        ]
        if len(candidates) == 1 and _looks_like_main_text_field(candidates[0], win):
            target = candidates[0]
        elif len(candidates) == 1:
            return (
                "Name the field to type into in the background; I won't guess a "
                "toolbar or browser field. " + _BACKGROUND_PATTERN_HINTS
            )
        elif not candidates:
            return (
                "This window has no writable field with a ValuePattern, so I can't enter "
                "text in the background. " + _BACKGROUND_PATTERN_HINTS
            )
        else:
            return (
                "More than one writable field is available in the background window; "
                "tell me which field by number, element id, or name."
            )
    elif target is None:
        if why:
            return why
        return (
            f"I couldn't find a field called {field} in {win.Name}. Background Mode "
            "can't use the mouse or act on controls that UI Automation doesn't expose. "
            + _BACKGROUND_PATTERN_HINTS
        )
    if target is None:
        if why:
            return why
        return f"I couldn't find a field called {field} in {win.Name}."
    if target.password or re.search(
        r"pass(word|code)|\bpin\b|otp|cvv|card number", target.name or "", re.I
    ):
        return "That's a password field, so I won't type into it. Please type it yourself."
    if not target.enabled:
        return f"“{target.name or field}” is disabled, so I won't type into it."
    control = _find_live_control(win, target)
    control, why = _background_control(control, target)
    if control is None:
        return why
    _fg_before, refusal = _background_mutation_guard(win, "type")
    if refusal:
        return refusal
    pattern = _live_pattern(control, "value")
    if pattern is None:
        return (
            "This control doesn't support background text entry (ValuePattern is "
            "unavailable). " + _BACKGROUND_PATTERN_HINTS
        )
    try:
        if bool(getattr(pattern, "IsReadOnly", False)):
            return (
                f"“{target.name or field}” is read-only, so I can't change it in the "
                "background. " + _BACKGROUND_PATTERN_HINTS
            )
    except Exception:  # noqa: BLE001 - SetValue will fail closed if unsupported
        pass
    label = target.name or field or win.Name
    try:
        existing = getattr(pattern, "Value", None)
    except Exception:  # noqa: BLE001 - cannot establish existing content safely
        existing = None
    if not isinstance(existing, str):
        return (
            f"I couldn't read the existing content of {label} safely, so I won't "
            "change it in the background. " + _BACKGROUND_PATTERN_HINTS
        )
    replace = args.get("replace") is True
    has_existing = _norm_text(existing) != ""
    if not confirmed:
        if has_existing:
            if not replace:
                return (
                    f"“{label}” already contains text in {win.Name}. I won't overwrite "
                    "existing content without explicit replacement intent; ask me to "
                    "replace it, or use visible Talon mode. "
                    + _BACKGROUND_PATTERN_HINTS
                )
            return _replacement_confirmation(
                win, app, args, target, control, field, existing, text
            )
    else:
        if replace:
            problem = _approval_problem(
                args.get("approval"),
                existing=existing,
                win=win,
                target=target,
                control=control,
            )
            if problem:
                return _replacement_confirmation(
                    win,
                    app,
                    args,
                    target,
                    control,
                    field,
                    existing,
                    text,
                    problem=problem,
                )
        elif has_existing:
            return (
                f"“{label}” already contains text in {win.Name}. I won't overwrite "
                "existing content without explicit replacement intent; ask me to "
                "replace it, or use visible Talon mode. "
                + _BACKGROUND_PATTERN_HINTS
            )
    fg_before = _foreground_window()
    if not fg_before:
        return (
            "Background Mode stopped: I couldn't verify the foreground window "
            "before the background action, so I won't change anything. "
            + _BACKGROUND_PATTERN_HINTS
        )
    try:
        result = pattern.SetValue(text)
    except Exception:  # noqa: BLE001
        return "Background text entry failed, so I stopped."
    if refusal := _background_focus_guard(win, fg_before):
        return refusal
    if not _pattern_ok(result):
        return f"Windows didn't accept background text entry in {win.Name}, so I stopped."
    if reason := _background_cancel():
        return reason
    _invalidate(win)
    try:
        fresh_control = _find_live_control(win, target) or control
        fresh_pattern = _live_pattern(fresh_control, "value") or pattern
        value = getattr(fresh_pattern, "Value", None)
    except Exception:  # noqa: BLE001
        value = None
    if not isinstance(value, str):
        return (
            f"Windows accepted background input into {label}, but I couldn't verify "
            "the resulting text, so please check the field."
        )
    if _norm_text(value) == _norm_text(text):
        return f"Typed into {label} in the background and verified the resulting text."
    return (
        f"Windows accepted the background input into {label}, but the resulting "
        "text did not match. Please check the field."
    )

def _background_scroll(win: Any, direction: str) -> str:
    if reason := _background_cancel():
        return reason
    _fg_before, refusal = _background_mutation_guard(win, "scroll")
    if refusal:
        return refusal
    best_pat = None
    best_area = -1
    best_name = ""
    for control in _live_controls(win):
        pattern = _live_pattern(control, "scroll")
        if pattern is None:
            continue
        try:
            if not bool(getattr(pattern, "VerticallyScrollable", False)):
                continue
        except Exception:  # noqa: BLE001
            continue
        rect = getattr(control, "BoundingRectangle", None)
        try:
            area = (rect.right - rect.left) * (rect.bottom - rect.top)
        except Exception:  # noqa: BLE001
            area = 0
        if area > best_area:
            best_area, best_pat = area, pattern
            best_name = (getattr(control, "Name", "") or "").strip()
    if best_pat is None:
        return (
            "This window doesn't support background scrolling (no vertically "
            "scrollable ScrollPattern). " + _BACKGROUND_PATTERN_HINTS
        )
    try:
        before = getattr(best_pat, "VerticalScrollPercent", None)
    except Exception:  # noqa: BLE001
        before = None
    amount = 0 if direction == "up" else 3  # LargeDecrement / LargeIncrement
    fg_before, refusal = _background_mutation_guard(win, "scroll")
    if refusal:
        return refusal
    try:
        result = best_pat.Scroll(2, amount)  # NoAmount horizontally
    except Exception:  # noqa: BLE001
        return "Background scrolling failed, so I stopped."
    if refusal := _background_focus_guard(win, fg_before):
        return refusal
    if not _pattern_ok(result):
        return "Windows didn't scroll that window in the background, so I stopped."
    if reason := _background_cancel():
        return reason
    _invalidate(win)
    try:
        after = getattr(best_pat, "VerticalScrollPercent", None)
    except Exception:  # noqa: BLE001
        after = None
    label = best_name or win.Name
    if before is not None and after is not None and abs(float(after) - float(before)) < 0.01:
        return (
            f"Scrolled {direction} in {win.Name} in the background using ScrollPattern "
            f"(position stayed at {after})."
        )
    return f"Scrolled {direction} in {label} in the background using ScrollPattern."


def _background_keys(win: Any, app: str, args: dict[str, Any]) -> str:
    if reason := _background_cancel():
        return reason
    combo = str(args.get("keys", "")).strip().lower().replace(" ", "")
    if combo in {"pageup", "scrollup", "up"}:
        return _background_scroll(win, "up")
    if combo in {"pagedown", "scrolldown", "down"}:
        return _background_scroll(win, "down")
    return (
        "Background Mode can't send keyboard keys without taking focus. "
        + _BACKGROUND_PATTERN_HINTS
    )


# -- tools -------------------------------------------------------------------------


def _background_check(app: str) -> str:
    """Local read-only UIA inspection. Never focus, launch, invoke or fall through."""
    import uiautomation as auto

    key = app.strip().casefold()
    if not key or key in {"this", "active", "current"}:
        return "Name a running app for the background check."
    handles = _background_candidates(app)
    if len(handles) != 1:
        return (
            "I need one visible window for that app. "
            "Do you want to bring it forward? Say switch to followed by its name."
        )
    win = auto.ControlFromHandle(handles[0])
    if not win or int(win.NativeWindowHandle) != handles[0]:
        return "The background window disappeared, so I stopped."
    controls = _snapshot(win, fresh=True)
    if handles != _background_candidates(app):
        return "The background window changed, so I stopped."
    if not controls:
        return "No accessible controls found. May I switch to that app?"
    buttons = sum(el.type == "Button" for el in controls)
    return f"{app} is open. I found {len(controls)} controls including {buttons} buttons."


def run(name: str, args: dict[str, Any], said: str) -> Any:
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        app = str(args.get("app", "") or "")
        if name == "desktop_elements" and args.get("background_check") is True:
            return _background_check(app)
        if args.get("background"):
            win, why = _background_window(app)
            if win is None:
                return why
            if name == "desktop_elements":
                return _background_elements(win, app, args)
            if name == "desktop_click":
                return _background_click(win, app, args)
            if name == "desktop_type":
                return _background_type(win, app, args)
            if name == "desktop_keys":
                return _background_keys(win, app, args)
            return f"Background Mode doesn't support the {name.replace('_', ' ')} tool."
        if problem := _target_problem(app):
            return problem
        if name == "desktop_keys":
            combo = str(args.get("keys", "")).strip().lower().replace(" ", "")
            if combo in _RISKY_KEYS:
                return {
                    "confirm": f"I'm about to press {combo} in {app or 'the active window'}. That can close or delete "
                    "things. Say yes to press it, or cancel.",
                    "action": "keys",
                    "args": {"keys": combo, "app": app},
                }
            return execute("keys", {"keys": combo, "app": app})

        win = _window(app)
        if win is None:
            return f"I can't see a window for {app}. Is it open?"

        if name == "desktop_elements":
            rich = bool(args.get("rich"))  # Talon: more screen context for the model
            settled = None
            if args.get("settle"):
                win, settled = _settle_window(app, win)
            shown = _SHOWN[win.NativeWindowHandle] = (
                settled[:120] if settled is not None else _elements(win)
            )
            items = [f"#{i} {e.type} {e.name[:60]}" for i, e in enumerate(shown, 1)]
            token = _register_window_token(win)
            page: dict[str, Any] = {"window": win.Name, "elements": items}
            if token:
                page["target"] = token
            if rich:
                if win.NativeWindowHandle == _front() and (
                    focused := _focused_for_window(win)
                ):
                    page["focused"] = focused
                disabled = [
                    f"#{i} {e.type} {e.name[:60]}"
                    for i, e in enumerate(shown, 1)
                    if not e.enabled
                ]
                if disabled:
                    page["disabled"] = disabled
                details = []
                for i, e in enumerate(shown, 1):
                    bits = [f"{i}:"]
                    if e.eid:
                        bits.append(e.eid)
                    if e.region:
                        bits.append(e.region)
                    if e.actions:
                        bits.append("actions=" + ",".join(e.actions))
                    if not e.enabled:
                        bits.append("disabled")
                    if e.offscreen:
                        bits.append("offscreen")
                    if len(bits) > 1:
                        details.append(" ".join(bits))
                if details:
                    page["details"] = details
                if dialogs := sorted(_visible_dialogs(win)):
                    page["dialogs"] = dialogs
            if texts := _texts(win, limit=25 if rich else 15, browser=rich):
                page["text"] = texts
            return {"page": page}  # untrusted, like a web page

        if name == "desktop_click":
            if args.get("id") is not None:
                ctrl, why = _numbered(win, args["id"])
                if ctrl is None:
                    return why
                target = ctrl.name
            elif args.get("element_id"):
                ctrl, why = _el_by_id(win, args["element_id"])
                if ctrl is None:
                    return why
                target = ctrl.name
            else:
                target = str(args.get("name", "")).strip()[:100]
                ctrl, why = _find_checked(win, target) if target else (None, "")
                if ctrl is None and why:
                    return why
            if ctrl is None:
                return (
                    f"I couldn't find “{target}” in {win.Name}. Try desktop_elements to see "
                    "what's there, or desktop_point to find it by sight."
                )
            if not ctrl.enabled:
                return f"“{ctrl.name or target}” is disabled, so I won't click it."
            payload = {
                "name": ctrl.name,
                "app": app,
                "at": [ctrl.x, ctrl.y],
                "target_type": ctrl.type,
                "target_password": ctrl.password,
                "target_enabled": ctrl.enabled,
                "target_eid": ctrl.eid,
                "hwnd": win.NativeWindowHandle,
                "double": bool(args.get("double")),
                "right": bool(args.get("right")),
            }
            # A text box named "Post body" only takes typing; buttons and links act.
            if ctrl.type not in _TEXT_BOXES and _RISKY.search(ctrl.name or target):
                return {
                    "confirm": f"I'm about to click “{ctrl.name}” in {win.Name}. That may delete, send, buy, install "
                    "or change something. Say yes to click it, or cancel.",
                    "action": "click",
                    "args": payload,
                }
            aim(ctrl)
            return execute("click", payload)

        if name == "desktop_point":
            return _point(win, app, args)

        if name == "desktop_type":
            raw_text = args.get("text", "")
            text = "" if raw_text is None else str(raw_text)
            if len(text) > _BACKGROUND_TEXT_LIMIT:
                return (
                    f"That text is {len(text)} characters; desktop text entry is "
                    f"limited to {_BACKGROUND_TEXT_LIMIT} characters and I won't "
                    "truncate it. Split the text or use another method."
                )
            field = str(args.get("field", "") or "").strip()
            if re.search(r"pass(word|code)|\bpin\b|otp|cvv|card number", field, re.I):
                return "I don't type passwords, PINs, codes or card numbers. Please type that yourself."
            if args.get("id") is not None:
                ctrl, why = _numbered(win, args["id"])
                if ctrl is None:
                    return why
                field = ctrl.name
            elif args.get("element_id"):
                ctrl, why = _el_by_id(win, args["element_id"])
                if ctrl is None:
                    return why
                field = ctrl.name
            elif field:
                ctrl, why = _find_checked(win, field)
                if ctrl is None and why:
                    return why
            expected = None
            if field:
                if ctrl is None:
                    return f"I couldn't find a field called {field} in {win.Name}."
                if not ctrl.enabled:
                    return f"“{ctrl.name or field}” is disabled, so I won't type into it."
                if ctrl.password:
                    return "That's a password field, so I won't type into it. Please type it yourself."
                if not focus(win.NativeWindowHandle):
                    return f"Windows wouldn't let me focus {win.Name}."
                aim(ctrl)
                if reason := click_at(
                    ctrl.x,
                    ctrl.y,
                    hwnd=win.NativeWindowHandle,
                    validate=lambda: _target_at(ctrl),
                ):
                    return reason
                expected = (ctrl.x, ctrl.y)
            elif not focus(win.NativeWindowHandle):
                return f"Windows wouldn't let me focus {win.Name}."
            focused = auto.GetFocusedControl()
            if focused is None:
                return "I couldn't verify the focused field, so I stopped."
            if getattr(focused, "IsPassword", False):
                return "The focused field is a password field, so I won't type into it."
            if GLIDE and not field:  # Talon: fly to the field
                r = focused.BoundingRectangle
                if r.right > r.left:
                    el = _El(
                        "",
                        "",
                        (r.left + r.right) // 2,
                        (r.top + r.bottom) // 2,
                        False,
                        r.right - r.left,
                        r.bottom - r.top,
                    )
                    aim(el)
                    if reason := _glide(el.x, el.y, win.NativeWindowHandle):
                        return reason
                    expected = (el.x, el.y)
                    # Recheck after the animation; focus can change during it.
                    current = auto.GetFocusedControl()
                    if current is None or getattr(current, "IsPassword", False):
                        return "The focused field is protected or unavailable, so I stopped."
                    if (
                        not auto.ControlsAreSame(current, focused)
                        or current.BoundingRectangle != r
                    ):
                        return "The focused field changed, so I stopped."

            def same_field() -> bool:
                try:
                    current = auto.GetFocusedControl()
                    return (
                        current is not None
                        and not current.IsPassword
                        and auto.ControlsAreSame(current, focused)
                    )
                except Exception:  # noqa: BLE001 - fail closed when focus cannot be verified
                    return False

            def field_value() -> str | None:
                try:
                    pattern = focused.GetValuePattern()
                    return pattern.Value if pattern is not None else None
                except Exception:  # noqa: BLE001 - many controls do not expose a value
                    return None

            before_value = field_value()
            if reason := type_text(text, win.NativeWindowHandle, expected, same_field):
                return reason
            _invalidate(win)
            if before_value == "" and same_field():
                after_value = field_value()
                if after_value is not None:
                    if after_value.replace("\r\n", "\n").replace(
                        "\r", "\n"
                    ) == text.replace("\r\n", "\n").replace("\r", "\n"):
                        return f"Typed into {field or win.Name}. Verified the resulting text."
                    return "Windows accepted the input, but the resulting text did not match. Please check the field."
            return f"Typed input into {field or win.Name}. Windows accepted the input; verify the resulting text."

    return f"Unknown desktop tool {name}"


def execute(action: str, args: dict[str, Any]) -> str:
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        app = str(args.get("app", "") or "")
        if args.get("background"):
            win, why = _background_window(app)
            if win is None:
                return why
            if action == "click":
                return _background_click(win, app, args, confirmed=True)
            if action == "type":
                return _background_type(win, app, args, confirmed=True)
            if action == "keys":
                return _background_keys(win, app, args)
            return f"Background Mode doesn't support {action}."
        if problem := _target_problem(app):
            return problem
        win = _window(app)
        if action == "keys":
            if win is None:
                return "The target window is gone, so I stopped."
            if not focus(win.NativeWindowHandle):
                return f"Windows wouldn't let me focus {win.Name}."
            if reason := press(args["keys"], win.NativeWindowHandle):
                return reason
            _invalidate(win)
            return f"Pressed {args['keys']} in {win.Name}."
        if action == "click":
            if win is None:
                return "That window is gone."
            if args.get("hwnd") is not None and win.NativeWindowHandle != args["hwnd"]:
                return "The target window changed, so I stopped."
            if args.get("at"):  # the exact item asked for, including its identity
                ctrl = _El(
                    args.get("target_name", args["name"]),
                    args.get("target_type", ""),
                    *args["at"],
                    bool(args.get("target_password")),
                    eid=str(args.get("target_eid", "") or ""),
                    enabled=bool(args.get("target_enabled", True)),
                )
            else:  # after a "yes": find it again, it may have moved
                ctrl, why = _find_checked(win, args["name"])
                if ctrl is None and why:
                    return why
            if ctrl is None:
                return f"“{args['name']}” is no longer there."
            if not ctrl.enabled:
                return f"“{ctrl.name or args['name']}” is disabled, so I won't click it."
            # Talon mode (GLIDE) reads the screen again itself: no checking here,
            # which took ~0.8 s a click.
            before = () if GLIDE else _structure_sig(_snapshot(win))
            dialogs = _dialogs(win)
            if not focus(win.NativeWindowHandle):
                return f"Windows wouldn't let me focus {win.Name}."
            if reason := click_at(
                ctrl.x,
                ctrl.y,
                double=args.get("double", False),
                right=args.get("right", False),
                hwnd=win.NativeWindowHandle,
                validate=(lambda: _target_at(ctrl)) if ctrl.type else None,
            ):
                return reason
            _invalidate(win)
            label = args["name"]
            # Say whether it worked, so the brain doesn't report "done" on a click
            # that did nothing. Look a few times: GitHub swaps pages after ~1-2 s.
            # ponytail: a page slower than 2.5 s reads as unchanged.
            changed = False
            for _ in range(0 if GLIDE else 5):
                time.sleep(0.5)
                changed = _structure_sig(_snapshot(win, fresh=True)) != before
                if changed:
                    break
            new = _dialogs(win) - dialogs
            if new:  # e.g. Facebook's "Reel" opens Windows' file picker over the page
                return (
                    f"Clicked “{label}”; a window “{sorted(new)[0]}” opened over the page. If "
                    "the user didn't ask for that, close it with desktop_keys esc."
                )
            if GLIDE:
                return f"Clicked “{label}” in {win.Name}."
            return f"Clicked “{label}” in {win.Name}" + (
                "; the page changed. If that was all the user asked, stop and say so."
                if changed
                else ", but nothing on the page changed."
            )
    return f"Unknown desktop action {action}"


if __name__ == "__main__":  # read-only self-check: what's in the active window?
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        win = _window("")
        print("active window:", win.Name if win else None)
        print([e.name for e in _elements(win, 15)] if win else [])
        print(
            "press parse:",
            [k for k in ("f12", "ctrl+shift+i", "alt+f4")],
            "risky alt+f4:",
            "alt+f4" in _RISKY_KEYS,
        )
