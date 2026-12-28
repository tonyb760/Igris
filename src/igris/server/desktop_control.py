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
import math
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
                    }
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
                    "name": {"type": "string"},
                    "app": {"type": "string"},
                    "double": {"type": "boolean"},
                    "right": {"type": "boolean"},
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
                    "field": {"type": "string"},
                    "app": {"type": "string"},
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
                "properties": {"keys": {"type": "string"}, "app": {"type": "string"}},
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
            _user32.keybd_event(vk, 0, 0, 0)
            held.append(vk)
    finally:
        for vk in reversed(held):
            _user32.keybd_event(vk, 0, 2, 0)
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


def _window(app: str) -> Any:
    """Top-level window for *app* (process or title match), or the active one."""
    import uiautomation as auto

    want = (app or "").lower().strip().removesuffix(".exe")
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


def _windows(exes: set[str]) -> list[int]:
    """The user's visible, not minimised windows of these programs (not Igris's own)."""
    out: list[int] = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd: int, _lp: int) -> bool:
        if (
            _user32.IsWindowVisible(hwnd)
            and not _user32.IsIconic(hwnd)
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


def _find_hwnd(want: str, alias: str, min_rank: int = 1) -> int | None:
    cached = _HWNDS.get(want) if min_rank == 1 else None
    if cached and _user32.IsWindow(cached) and _user32.IsWindowVisible(cached):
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


# A window is read in ONE cached UI Automation call (only the controls a screen
# reader can reach, only what's on screen) instead of one COM call per node:
# 3.3 s -> 0.1 s on a Facebook page. Reused for 15 s.
# ponytail: positions can go stale if the window moves within those 15 s; a name
# that isn't found, or a numbered item that moved, triggers a fresh read.
_CACHE: dict[int, tuple[float, list[_El], list[str], set[str] | None]] = {}
_TTL_S = 15
# Name, ControlType, BoundingRectangle, IsOffscreen, IsPassword, LocalizedControlType
_PROPS = (30005, 30003, 30001, 30022, 30019, 30004)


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
                el = _El(
                    name,
                    "Heading" if heading else kind.removesuffix("Control"),
                    (r.left + r.right) // 2,
                    (r.top + r.bottom) // 2,
                    kind == "EditControl" and bool(e.CachedIsPassword),
                    r.right - r.left,
                    r.bottom - r.top,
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
    matches = [
        e
        for e in _snapshot(win, fresh=True)
        if (e.name, e.type) == (was.name, was.type)
        and abs(e.x - was.x) <= 12
        and abs(e.y - was.y) <= 12
    ]
    if len(matches) != 1:
        return None, (
            f"#{n} “{was.name}” is no longer there: the page changed. "
            "Call desktop_elements again and use the new numbers."
        )
    return matches[0], ""


_POINT = (
    "Small numbered red tags mark the clickable things in this screenshot of a window. "
    'Which tag number is on: "{t}"? Reply with only the number, or NONE if it isn\'t there.'
)


def _locate(win: Any, target: str) -> _El | None:
    """Screen point of a described target, by sight. Free vision models can't place
    pixels (1-3 of 12 hits) but can read a number: so every clickable control Windows
    knows, named or not, gets a numbered tag on the screenshot ("set of marks") and the
    model names the tag. Only this window's picture is sent, never logged."""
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
    said = vision_mode.look(
        base64.b64encode(buf.getvalue()).decode(),
        target,
        prompt=_POINT.format(t=target),
        local=False,
        prefer="nano-omni",  # read the right tag 9/12 on real pages; Super VL 3/12
    )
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
        return f"I looked but couldn't see “{target}” in {win.Name}."
    payload = {
        "name": target,
        "app": app,
        "at": [hit.x, hit.y],
        "target_name": hit.name,
        "target_type": hit.type,
        "target_password": hit.password,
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
    """Names of the windows open over *win* (a file picker, a prompt)."""
    try:
        return {
            c.Name for c in win.GetChildren() if c.ControlTypeName == "WindowControl"
        }
    except Exception:  # noqa: BLE001 - the window is closing
        return set()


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


def _focused_info() -> dict[str, Any]:
    """The focused control's name/type and value (never a password value)."""
    try:
        import uiautomation as auto

        focused = auto.GetFocusedControl()
        if focused is None:
            return {}
        kind = (focused.ControlTypeName or "").removesuffix("Control")
        name = (focused.Name or "").strip()[:80]
        info: dict[str, Any] = {}
        if kind:
            info["type"] = kind
        if getattr(focused, "IsPassword", False):
            info["password"] = True
            return info
        if name:
            info["name"] = name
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
                [(e.name, e.type, e.x, e.y) for e in snap],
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


def _find(win: Any, name: str) -> _El | None:
    """Find an item by visible name from a fresh read (never a stale cache).

    Exact names win; then the tightest partial match, with action controls
    preferred over text fields/containers/headings when duplicate names exist."""
    want = _norm_label(name)
    if not want:
        return None
    best_key: tuple[int, int, int] | None = None
    best: _El | None = None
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
        key = (tier, _TYPE_RANK.get(el.type, 20), len(label))
        if best_key is None or key < best_key:
            best_key, best = key, el
        elif key == best_key:
            best = None
    return best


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
                ):
                    return True
            ctrl = ctrl.GetParentControl()
    except Exception:  # noqa: BLE001 - never inject into an unknown changed target
        pass
    return False


# -- tools -------------------------------------------------------------------------


def _background_check(app: str) -> str:
    """Local read-only UIA inspection. Never focus, launch, invoke or fall through."""
    import uiautomation as auto

    key = app.strip().casefold()
    if not key or key in {"this", "active", "current"}:
        return "Name a running app for the background check."

    def candidates() -> list[int]:
        handles = _windows({_APPS.get(key, key)})
        if key == "calculator":
            # UWP Calculator can be hosted by a shared Windows frame process.
            for hwnd in _windows({"applicationframehost"}):
                frame = auto.ControlFromHandle(hwnd)
                if frame and frame.Name.strip().casefold() == key:
                    handles.append(hwnd)
        return handles

    handles = candidates()
    if len(handles) != 1:
        return (
            "I need one visible window for that app. "
            "Do you want to bring it forward? Say switch to followed by its name."
        )
    win = auto.ControlFromHandle(handles[0])
    if not win or win.NativeWindowHandle != handles[0]:
        return "The background window disappeared, so I stopped."
    controls = _snapshot(win, fresh=True)
    if handles != candidates():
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
            page = {"window": win.Name, "elements": items}
            if rich:
                if win.NativeWindowHandle == _front() and (focused := _focused_info()):
                    page["focused"] = focused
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
            else:
                target = str(args.get("name", "")).strip()[:100]
                ctrl = _find(win, target) if target else None
            if ctrl is None:
                return (
                    f"I couldn't find “{target}” in {win.Name}. Try desktop_elements to see "
                    "what's there, or desktop_point to find it by sight."
                )
            payload = {
                "name": ctrl.name,
                "app": app,
                "at": [ctrl.x, ctrl.y],
                "target_type": ctrl.type,
                "target_password": ctrl.password,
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
            text, field = (
                str(args.get("text", ""))[:2000],
                str(args.get("field", "") or "").strip(),
            )
            if re.search(r"pass(word|code)|\bpin\b|otp|cvv|card number", field, re.I):
                return "I don't type passwords, PINs, codes or card numbers. Please type that yourself."
            if args.get("id") is not None:
                ctrl, why = _numbered(win, args["id"])
                if ctrl is None:
                    return why
                field = ctrl.name
            elif field:
                ctrl = _find(win, field)
            expected = None
            if field:
                if ctrl is None:
                    return f"I couldn't find a field called {field} in {win.Name}."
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
        win = _window(args.get("app", ""))
        if action == "keys":
            if win is None:
                return "The target window is gone, so I stopped."
            if not focus(win.NativeWindowHandle):
                return f"Windows wouldn't let me focus {win.Name}."
            if reason := press(args["keys"], win.NativeWindowHandle):
                return reason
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
                )
            else:  # after a "yes": find it again, it may have moved
                ctrl = _find(win, args["name"])
            if ctrl is None:
                return f"“{args['name']}” is no longer there."
            # Talon mode (GLIDE) reads the screen again itself: no checking here,
            # which took ~0.8 s a click.
            before = [] if GLIDE else [e.name for e in _snapshot(win)]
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
            label = args["name"]
            # Say whether it worked, so the brain doesn't report "done" on a click
            # that did nothing. Look a few times: GitHub swaps pages after ~1-2 s.
            # ponytail: a page slower than 2.5 s reads as unchanged.
            changed = False
            for _ in range(0 if GLIDE else 5):
                time.sleep(0.5)
                changed = [e.name for e in _snapshot(win, fresh=True)] != before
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
