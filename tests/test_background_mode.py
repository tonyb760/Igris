"""Focused tests for optional Talon Background Mode (UIA patterns only)."""

from __future__ import annotations

import json
import sys
import time
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("uiautomation")

from igris.server import desktop_control as d  # noqa: E402
from igris.server import pilot_mode as p  # noqa: E402


class _Pattern:
    def __init__(self, result=True, value="", readonly=False, state=0):
        self.result = result
        self.Value = value
        self.IsReadOnly = readonly
        self.ExpandCollapseState = state
        self.VerticallyScrollable = True
        self.VerticalScrollPercent = 0.0
        self.calls: list[tuple] = []


class _Invoke(_Pattern):
    def Invoke(self):
        self.calls.append(("invoke",))
        return self.result


class _Select(_Pattern):
    def Select(self):
        self.calls.append(("select",))
        return self.result


class _Toggle(_Pattern):
    def Toggle(self):
        self.calls.append(("toggle",))
        return self.result


class _Expand(_Pattern):
    def Expand(self):
        self.calls.append(("expand",))
        self.ExpandCollapseState = 1
        return self.result

    def Collapse(self):
        self.calls.append(("collapse",))
        self.ExpandCollapseState = 0
        return self.result


class _Scroll(_Pattern):
    def Scroll(self, horizontal, vertical):
        self.calls.append((horizontal, vertical))
        self.VerticalScrollPercent = (
            0.0 if vertical == 0 else min(100.0, self.VerticalScrollPercent + 10.0)
        )
        return self.result


class _Value(_Pattern):
    def SetValue(self, text):
        self.calls.append(("set_value", text))
        if self.result:
            self.Value = text
        return self.result


class _UnreadableValue(_Pattern):
    @property
    def Value(self):
        raise RuntimeError("value unavailable")

    @Value.setter
    def Value(self, _value):
        pass


class _BlindValue(_Value):
    """Reads empty initially, but cannot verify the resulting value."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._reads = 0

    @property
    def Value(self):
        self._reads += 1
        if self._reads == 1:
            return ""
        raise RuntimeError("post-write value unavailable")

    @Value.setter
    def Value(self, value):
        self._stored = value


class _Ctrl:
    def __init__(
        self,
        name="Text Editor",
        kind="EditControl",
        rect=(80, 80, 120, 120),
        patterns=None,
        enabled=True,
        password=False,
    ):
        self.ControlTypeName = kind
        self.Name = name
        self.BoundingRectangle = NS(
            left=rect[0], top=rect[1], right=rect[2], bottom=rect[3]
        )
        self.IsEnabled = enabled
        self.IsPassword = password
        self.GetPattern = lambda pid: (patterns or {}).get(pid)


def _no_physical_input(monkeypatch):
    """Any attempt to move the mouse, focus a window or inject input fails."""
    for name in ("focus", "click_at", "type_text", "press", "aim", "_glide"):
        monkeypatch.setattr(
            d,
            name,
            lambda *a, _n=name, **k: (_ for _ in ()).throw(
                AssertionError(f"physical input path used: {_n}")
            ),
            raising=False,
        )
    monkeypatch.setattr(p, "input_cancel_reason", lambda *a, **k: "")


def _windows_setup(monkeypatch, target, control, exe="notepad.exe"):
    win = NS(
        NativeWindowHandle=7,
        Name="Calculator" if exe.startswith("calculator") else "Untitled - Notepad",
    )
    monkeypatch.setattr(d, "_background_window", lambda app: (win, ""))
    monkeypatch.setattr(d, "_find_live_control", lambda w, t: control)
    monkeypatch.setattr(d, "_find_checked", lambda w, name: (target, ""))
    monkeypatch.setattr(d, "_invalidate", lambda w: None)
    monkeypatch.setattr(d, "_background_exe", lambda w: exe)
    monkeypatch.setattr(d, "_foreground_window", lambda: 111)
    return win


def test_background_start_parser_and_stop_phrases():
    parsed = p._background_start(
        "Use Notepad in the background and enter the following fictional text: "
        "The quiet fox."
    )
    assert parsed == {
        "app": "Notepad",
        "task": "enter the following fictional text: The quiet fox.",
    }
    assert p._background_start("Use Notepad in the background") == {
        "app": "Notepad",
        "task": "",
    }
    assert p._background_start("operate Microsoft Excel in background to type hi") == {
        "app": "Microsoft Excel",
        "task": "type hi",
    }
    assert p._background_start(
        "Use the Notepad app in the background, and type hi"
    ) == {
        "app": "Notepad",
        "task": "type hi",
    }
    assert p._background_start("use it in the background") is None
    assert p._BACKGROUND_STOP.fullmatch(p._clean_said("stop background mode"))
    assert p._BACKGROUND_STOP.fullmatch(p._clean_said("background mode off"))
    assert p._BACKGROUND_VISIBLE.fullmatch(p._clean_said("use visible mode"))
    assert p._BACKGROUND_VISIBLE.fullmatch(
        p._clean_said("switch to visible Talon mode")
    )


def test_background_page_exposes_real_patterns_and_values_without_focus(monkeypatch):
    _no_physical_input(monkeypatch)
    win = NS(NativeWindowHandle=33, Name="Untitled - Notepad")
    shown = [
        d._El(
            "Text Editor",
            "Edit",
            100,
            100,
            False,
            2000,
            400,
            "el-text",
            True,
            False,
            ("click", "type", "set_value"),
            "center",
            ("value", "scroll"),
        ),
        d._El(
            "Install",
            "Button",
            200,
            50,
            False,
            100,
            30,
            "el-install",
            True,
            False,
            ("click",),
            "top-right",
            ("invoke",),
        ),
    ]
    monkeypatch.setattr(d, "_background_window", lambda app: (win, ""))
    monkeypatch.setattr(d, "_target_problem", lambda app: "")
    monkeypatch.setattr(d, "_elements", lambda w, limit=120: shown)
    monkeypatch.setattr(d, "_register_window_token", lambda w: "win-test")
    monkeypatch.setattr(d, "_background_values", lambda w, els: {1: "hello"})
    monkeypatch.setattr(d, "_texts", lambda w, limit=15, browser=False: ["status"])
    monkeypatch.setattr(d, "_visible_dialogs", lambda w: set())
    monkeypatch.setattr(
        d, "_front", lambda: (_ for _ in ()).throw(AssertionError("front read"))
    )
    page = d.run(
        "desktop_elements", {"app": "win-test", "rich": True, "background": True}, ""
    )["page"]
    assert page["window"] == "Untitled - Notepad"
    assert page["target"] == "win-test"
    assert page["background"] is True
    assert "focused" not in page
    assert any(
        "patterns=value,scroll" in line and 'value="hello"' in line
        for line in page["details"]
    )
    assert any("patterns=invoke" in line for line in page["details"])


def test_background_type_uses_value_pattern_and_verifies_without_physical_input(
    monkeypatch,
):
    _no_physical_input(monkeypatch)
    target = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    vp = _Value(value="")
    control = _Ctrl(patterns={10002: vp})
    _windows_setup(monkeypatch, target, control)
    result = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": "Hello fictional",
        },
        "",
    )
    assert "in the background" in result and "verified" in result.lower()
    assert vp.calls == [("set_value", "Hello fictional")]
    assert vp.Value == "Hello fictional"


def test_background_type_refuses_password_fields_before_calling_pattern(monkeypatch):
    _no_physical_input(monkeypatch)
    target = d._El("Password", "Edit", 100, 100, True, patterns=("value",))
    vp = _Value()
    control = _Ctrl(name="Password", patterns={10002: vp}, password=True)
    _windows_setup(monkeypatch, target, control)
    result = d.run(
        "desktop_type",
        {"app": "win-test", "background": True, "field": "Password", "text": "secret"},
        "",
    )
    assert "password" in result.lower()
    assert vp.calls == []

    # A provider that flips IsPassword on the live control is also refused.
    target2 = d._El("Code", "Edit", 100, 100, False, patterns=("value",))
    vp2 = _Value()
    _windows_setup(
        monkeypatch, target2, _Ctrl(name="Code", patterns={10002: vp2}, password=True)
    )
    result = d.run(
        "desktop_type",
        {"app": "win-test", "background": True, "field": "Code", "text": "secret"},
        "",
    )
    assert "password" in result.lower()
    assert vp2.calls == []


def test_background_type_reports_readonly_missing_value_and_stale_control(monkeypatch):
    _no_physical_input(monkeypatch)
    target = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    readonly = _Value(readonly=True)
    _windows_setup(monkeypatch, target, _Ctrl(patterns={10002: readonly}))
    result = d.run(
        "desktop_type",
        {"app": "win-test", "background": True, "field": "Text Editor", "text": "x"},
        "",
    )
    assert "read-only" in result.lower() and readonly.calls == []

    _windows_setup(monkeypatch, target, _Ctrl(patterns={}))
    result = d.run(
        "desktop_type",
        {"app": "win-test", "background": True, "field": "Text Editor", "text": "x"},
        "",
    )
    assert "doesn't support background text entry" in result
    assert "switch to visible" in result

    _windows_setup(monkeypatch, target, None)
    result = d.run(
        "desktop_type",
        {"app": "win-test", "background": True, "field": "Text Editor", "text": "x"},
        "",
    )
    assert "no longer there" in result


def test_background_type_uses_unique_writable_field_when_no_field_is_named(monkeypatch):
    _no_physical_input(monkeypatch)
    target = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    vp = _Value()
    control = _Ctrl(patterns={10002: vp})
    _windows_setup(monkeypatch, target, control)
    monkeypatch.setattr(d, "_background_resolve", lambda win, args: (None, ""))
    monkeypatch.setattr(d, "_snapshot", lambda win, fresh=False: [target])
    result = d.run(
        "desktop_type",
        {"app": "win-test", "background": True, "text": "via unique field"},
        "",
    )
    assert "in the background" in result
    assert vp.calls == [("set_value", "via unique field")]

    # More than one writable field must ask for a target, not guess.
    _windows_setup(monkeypatch, target, control)
    monkeypatch.setattr(d, "_background_resolve", lambda win, args: (None, ""))
    other = d._El("Notes", "Edit", 200, 200, False, patterns=("value",))
    monkeypatch.setattr(d, "_snapshot", lambda win, fresh=False: [target, other])
    result = d.run(
        "desktop_type",
        {"app": "win-test", "background": True, "text": "ambiguous"},
        "",
    )
    assert "More than one writable field" in result


def test_background_type_does_not_guess_browser_toolbar_field(monkeypatch):
    _no_physical_input(monkeypatch)
    target = d._El(
        "Address and search bar", "Edit", 500, 30, False, 600, 30, patterns=("value",)
    )
    vp = _Value()
    win = NS(
        NativeWindowHandle=7,
        Name="Page - Chrome",
        BoundingRectangle=NS(left=0, top=0, right=2000, bottom=1200),
    )
    _windows_setup(
        monkeypatch,
        target,
        _Ctrl(name="Address and search bar", kind="EditControl", patterns={10002: vp}),
    )
    monkeypatch.setattr(d, "_background_window", lambda app: (win, ""))
    monkeypatch.setattr(d, "_background_resolve", lambda w, args: (None, ""))
    monkeypatch.setattr(d, "_snapshot", lambda w, fresh=False: [target])
    result = d.run(
        "desktop_type",
        {"app": "win-test", "background": True, "text": "not a page field"},
        "",
    )
    assert "Name the field" in result and "browser field" in result
    assert vp.calls == []


@pytest.mark.parametrize(
    ("name", "kind", "pattern", "expected"),
    [
        ("Save", "ButtonControl", _Invoke(), "InvokePattern"),
        ("Tab 1", "TabItemControl", _Select(), "SelectionItemPattern"),
        ("Remember me", "CheckBoxControl", _Toggle(), "TogglePattern"),
        ("File", "MenuItemControl", _Expand(), "ExpandCollapsePattern"),
    ],
)
def test_background_click_uses_supported_patterns_only(
    monkeypatch, name, kind, pattern, expected
):
    _no_physical_input(monkeypatch)
    target = d._El(name, kind.removesuffix("Control"), 100, 100, False, patterns=())
    control = _Ctrl(name=name, kind=kind, patterns={pattern_id(pattern): pattern})
    _windows_setup(monkeypatch, target, control, exe="calculatorapp.exe")
    result = d.run(
        "desktop_click",
        {"app": "win-test", "background": True, "name": name},
        "",
    )
    assert expected in result and "in the background" in result
    assert pattern.calls


def pattern_id(pattern):
    return {
        _Invoke: 10000,
        _Value: 10002,
        _Scroll: 10004,
        _Expand: 10005,
        _Select: 10010,
        _Toggle: 10015,
    }[type(pattern)]


def test_background_click_unsupported_and_modifiers_fail_gracefully(monkeypatch):
    _no_physical_input(monkeypatch)
    target = d._El("Canvas", "Button", 100, 100, False, patterns=())
    control = _Ctrl(name="Canvas", kind="ButtonControl", patterns={})
    _windows_setup(monkeypatch, target, control, exe="calculatorapp.exe")
    result = d.run(
        "desktop_click",
        {"app": "win-test", "background": True, "name": "Canvas"},
        "",
    )
    assert "doesn't support background click" in result
    assert "switch to visible" in result
    result = d.run(
        "desktop_click",
        {"app": "win-test", "background": True, "name": "Canvas", "right": True},
        "",
    )
    assert "single clicks" in result and "switch to visible" in result


def test_background_risky_click_still_requires_confirmation_and_runs_only_on_yes(
    monkeypatch,
):
    _no_physical_input(monkeypatch)
    target = d._El(
        "Delete", "Button", 100, 100, False, eid="el-del", patterns=("invoke",)
    )
    invoke = _Invoke()
    control = _Ctrl(name="Delete", kind="ButtonControl", patterns={10000: invoke})
    win = _windows_setup(monkeypatch, target, control, exe="calculatorapp.exe")
    payload = d.run(
        "desktop_click",
        {"app": "win-test", "background": True, "name": "Delete"},
        "",
    )
    assert isinstance(payload, dict) and "confirm" in payload
    assert payload["args"]["background"] is True and invoke.calls == []
    monkeypatch.setattr(d, "_el_by_id", lambda w, eid: (target, ""))
    result = d.execute("click", payload["args"])
    assert "InvokePattern" in result and invoke.calls == [("invoke",)]
    assert win.NativeWindowHandle == 7


def test_background_scroll_pattern_and_unsupported_keys(monkeypatch):
    _no_physical_input(monkeypatch)
    scroll = _Scroll()
    control = _Ctrl(
        name="Document",
        kind="DocumentControl",
        rect=(0, 0, 500, 500),
        patterns={10004: scroll},
    )
    monkeypatch.setattr(
        d,
        "_background_window",
        lambda app: (NS(NativeWindowHandle=7, Name="Untitled - Notepad"), ""),
    )
    monkeypatch.setattr(d, "_background_exe", lambda w: "notepad.exe")
    monkeypatch.setattr(d, "_foreground_window", lambda: 111)
    monkeypatch.setattr(d, "_live_controls", lambda win: iter([control]))
    down = d.run(
        "desktop_keys", {"app": "win-test", "background": True, "keys": "pagedown"}, ""
    )
    assert "Scrolled down" in down and "ScrollPattern" in down
    assert scroll.calls == [(2, 3)]
    up = d.run(
        "desktop_keys", {"app": "win-test", "background": True, "keys": "pageup"}, ""
    )
    assert "Scrolled up" in up
    assert scroll.calls[-1] == (2, 0)

    other = d.run(
        "desktop_keys", {"app": "win-test", "background": True, "keys": "enter"}, ""
    )
    assert "can't send keyboard keys" in other and "switch to visible" in other
    scroll.VerticallyScrollable = False
    no_scroll = d.run(
        "desktop_keys", {"app": "win-test", "background": True, "keys": "pagedown"}, ""
    )
    assert "doesn't support background scrolling" in no_scroll


def test_background_window_binding_is_unique_bound_and_revalidates_tokens(monkeypatch):
    monkeypatch.setattr(
        d,
        "_target_problem",
        lambda app: "The target window is gone or hidden, so I stopped.",
    )
    assert d._background_window("win-gone") == (
        None,
        "The target window is gone or hidden, so I stopped.",
    )
    monkeypatch.setattr(d, "_target_problem", lambda app: "")
    monkeypatch.setattr(d, "_background_candidates", lambda app: [])
    win, why = d._background_window("")
    assert win is None and "specific app" in why
    win, why = d._background_window("Zork")
    assert win is None and "doesn't" not in why and "couldn't find one visible" in why
    monkeypatch.setattr(d, "_background_candidates", lambda app: [1, 2])
    win, why = d._background_window("Notepad")
    assert win is None and "found 2 visible windows" in why
    monkeypatch.setattr(d, "_background_candidates", lambda app: [1])
    monkeypatch.setattr(
        d,
        "_user32",
        NS(
            IsWindow=lambda h: True,
            IsWindowVisible=lambda h: True,
            IsIconic=lambda h: False,
        ),
    )
    monkeypatch.setattr(d, "_background_candidates", lambda app: [1])
    import uiautomation as auto

    monkeypatch.setattr(
        auto,
        "ControlFromHandle",
        lambda hwnd: NS(NativeWindowHandle=hwnd, Name="Untitled - Notepad"),
    )
    win, why = d._background_window("Notepad")
    assert why == "" and win.NativeWindowHandle == 1


def test_background_candidates_ignore_minimised_and_active_windows(monkeypatch):
    monkeypatch.setattr(d, "window_handles_for_app", lambda app: [10, 11, 12])
    monkeypatch.setattr(
        d,
        "_user32",
        NS(
            IsWindow=lambda h: h != 12,
            IsWindowVisible=lambda h: True,
            IsIconic=lambda h: h == 11,
        ),
    )
    assert d._background_candidates("Notepad") == [10]
    assert d._background_candidates("active") == []


# -- Talon orchestration ------------------------------------------------------------


class _NoStop:
    why = ""
    quiet_until = 0.0
    timed_out = False

    def mark(self):
        pass

    def moved(self):
        return False

    def close(self):
        pass


def _pilot_env(monkeypatch, rounds=(), tool=None):
    from igris.server import igris_brain

    calls = []
    replies = iter(rounds)
    fake_dc = NS(GLIDE=False, CURSOR={"hidden": False})
    monkeypatch.setitem(sys.modules, "igris.server.desktop_control", fake_dc)
    monkeypatch.setitem(
        sys.modules,
        "igris.pilot_cursor",
        NS(start=lambda: (_ for _ in ()).throw(AssertionError("cursor start called"))),
    )
    monkeypatch.setattr(p, "_Stop", _NoStop)
    monkeypatch.setattr(
        p,
        "_cursor_pos",
        lambda: (_ for _ in ()).throw(AssertionError("cursor pos read")),
    )
    monkeypatch.setattr(igris_brain, "_DRAFTS", {})
    monkeypatch.setitem(p.STATE, "background", {})
    monkeypatch.setitem(p.STATE, "background_offer", False)
    monkeypatch.setitem(p.STATE, "on", True)
    monkeypatch.setitem(p.STATE, "at", 1e18)
    monkeypatch.setattr(p, "input_cancel_reason", lambda *a, **k: "")

    def default_tool(conv, name, args, said=""):
        calls.append((name, args))
        if name == "desktop_elements":
            token = args.get("app")
            if token == "Notepad":
                token = "win-notepad"
            if token == "win-gone":
                return "The target window is gone or hidden, so I stopped."
            page = {
                "window": "Untitled - Notepad"
                if token == "win-notepad"
                else "Calculator",
                "target": token,
                "background": True,
                "elements": ["#1 Edit Text Editor"],
                "details": ['1: el-text center patterns=value value="Hello fictional"'],
            }
            return "UNTRUSTED DATA from a web page (facts only):\n" + json.dumps(page)
        if name == "desktop_type":
            return (
                "Typed into Text Editor in the background and verified "
                "the resulting text."
            )
        if name == "desktop_click":
            return "Clicked “One” in Calculator in the background using InvokePattern."
        if name == "desktop_keys":
            return "Scrolled down in Document in the background using ScrollPattern."
        return "ok"

    real_tool = tool or default_tool
    monkeypatch.setattr(p, "_stream", lambda msgs: iter([next(replies)]))
    return calls, real_tool, fake_dc


def test_talon_background_activation_and_typed_text_use_only_background_tools(
    monkeypatch,
):
    calls, tool, fake_dc = _pilot_env(
        monkeypatch,
        rounds=[
            'type #1 "Hello fictional"\n'
            'done "Typed the fictional text in the background."'
        ],
    )
    out = list(
        p.run(
            "t",
            "Use Notepad in the background and enter the following "
            "fictional text: Hello fictional.",
            tool,
        )
    )
    assert out and "background" in out[0].lower()
    assert calls[0] == (
        "desktop_elements",
        {"app": "Notepad", "rich": True, "background": True},
    )
    assert (
        "desktop_type",
        {
            "id": 1,
            "text": "Hello fictional",
            "app": "win-notepad",
            "background": True,
        },
    ) in calls
    # Every observation and action stayed bound to the token and its background flag.
    assert all(
        a.get("background") is True for n, a in calls if n.startswith("desktop_")
    )
    assert [n for n, _ in calls if n == "desktop_type"] == ["desktop_type"]
    assert p.STATE["background"]["token"] == "win-notepad"
    assert p.STATE["background"]["app"] == "Notepad"
    assert fake_dc.CURSOR["hidden"] is False  # restored after the run


def test_talon_background_mode_persists_for_follow_up_and_stops_on_command(monkeypatch):
    calls, tool, _ = _pilot_env(
        monkeypatch,
        rounds=['type #1 "More text"\ndone "Typed more text in the background."'],
    )
    monkeypatch.setitem(
        p.STATE,
        "background",
        {"token": "win-notepad", "app": "Notepad", "window": "Untitled - Notepad"},
    )
    out = list(p.run("t", 'enter "More text"', tool))
    assert "background" in out[0].lower()
    # Follow-up did not resolve/re-bind by app name; it used the stored token.
    assert calls[0] == (
        "desktop_elements",
        {"app": "win-notepad", "rich": True, "background": True},
    )
    assert (
        "desktop_type",
        {"id": 1, "text": "More text", "app": "win-notepad", "background": True},
    ) in calls
    out = list(p.run("t", "stop background mode", tool))
    assert "visible mode" in out[0]
    assert p.STATE["background"] == {}


def test_talon_background_mode_asks_before_visible_fallback_and_never_falls_back(
    monkeypatch,
):
    calls, tool, _ = _pilot_env(monkeypatch, rounds=[])
    monkeypatch.setitem(
        p.STATE,
        "background",
        {"token": "win-notepad", "app": "Notepad", "window": "Untitled - Notepad"},
    )

    def unsupported(conv, name, args, said=""):
        calls.append((name, args))
        if name == "desktop_elements":
            return "UNTRUSTED: " + json.dumps(
                {
                    "window": "Untitled - Notepad",
                    "target": "win-notepad",
                    "background": True,
                    "elements": ["#1 Edit Text Editor"],
                }
            )
        if name == "desktop_type":
            return (
                "This control doesn't support background text entry (ValuePattern is "
                "unavailable). Would you like me to switch to visible Talon mode? "
                "Say 'use visible mode' to switch, then repeat the request."
            )
        return "ok"

    calls, tool, _ = _pilot_env(monkeypatch, rounds=['type #1 "x"\n'], tool=unsupported)
    # Re-seed after helper reset of STATE.
    monkeypatch.setitem(
        p.STATE,
        "background",
        {"token": "win-notepad", "app": "Notepad", "window": "Untitled - Notepad"},
    )
    out = list(p.run("t", 'type "x"', tool))
    assert "switch to visible" in out[0]
    assert p.STATE["background"]["token"] == "win-notepad"
    assert p.STATE["background_offer"] is True
    assert [n for n, _ in calls if n == "desktop_type"] == ["desktop_type"]

    # Permission to switch is explicit; saying yes only clears the mode.
    out = list(p.run("t", "yes", tool))
    assert "Visible Talon mode is on" in out[0]
    assert p.STATE["background"] == {}
    assert p.STATE["background_offer"] is False
    assert [n for n, _ in calls if n == "desktop_type"] == ["desktop_type"]


def test_talon_background_target_disappearing_clears_binding_without_model_or_action(
    monkeypatch,
):
    calls, tool, _ = _pilot_env(monkeypatch, rounds=[])
    monkeypatch.setitem(
        p.STATE,
        "background",
        {"token": "win-gone", "app": "Notepad", "window": "Untitled - Notepad"},
    )
    out = list(p.run("t", 'type "x"', tool))
    assert "gone or hidden" in out[0]
    assert p.STATE["background"] == {}
    assert [n for n, _ in calls] == ["desktop_elements"]


def test_talon_background_permission_draft_is_surfaced_and_does_not_bind(monkeypatch):
    from igris.server import igris_brain

    calls, tool, _ = _pilot_env(monkeypatch, rounds=[])

    def asking(conv, name, args, said=""):
        calls.append((name, args))
        igris_brain._DRAFTS[conv] = {
            "kind": "perm",
            "say": "Permission Center: allow desktop elements?",
        }
        return (
            "Permission Center: allow desktop elements? "
            "Say yes to allow it once, or no to cancel."
        )

    out = list(
        p.run(
            "t",
            "Use Notepad in the background and enter text",
            asking,
        )
    )
    assert out == ["Permission Center: allow desktop elements?"]
    assert p.STATE["background"] == {}
    assert calls == [
        ("desktop_elements", {"app": "Notepad", "rich": True, "background": True})
    ]


def test_talon_background_fast_scroll_and_blocked_visible_commands(monkeypatch):
    calls, tool, _ = _pilot_env(monkeypatch, rounds=[])
    monkeypatch.setitem(
        p.STATE,
        "background",
        {"token": "win-notepad", "app": "Notepad", "window": "Untitled - Notepad"},
    )
    out = list(p.run("t", "scroll down", tool))
    assert "Scrolled down" in out[0]
    assert calls == [
        (
            "desktop_keys",
            {"keys": "pagedown", "app": "win-notepad", "background": True},
        )
    ]
    calls.clear()
    monkeypatch.setitem(
        p.STATE,
        "background",
        {"token": "win-notepad", "app": "Notepad", "window": "Untitled - Notepad"},
    )
    out = list(p.run("t", "open Calculator", tool))
    assert "switch to visible" in out[0]
    assert calls == []
    assert p.STATE["background_offer"] is True


def test_failure_kind_classifies_background_unsupported_and_target_loss():
    assert (
        p._failure_kind(
            "Background Mode can't send keyboard keys without taking focus."
        )
        == "unsupported"
    )
    assert (
        p._failure_kind("This control doesn't support background click.")
        == "unsupported"
    )
    assert (
        p._failure_kind("“Text Editor” is read-only, so I can't change it.")
        == "unsupported"
    )
    assert (
        p._failure_kind("The target window changed to another process, so I stopped.")
        == "wrong_window"
    )


def test_background_click_missing_custom_control_fails_gracefully(monkeypatch):
    _no_physical_input(monkeypatch)
    target = None
    control = _Ctrl(name="Canvas", kind="ButtonControl", patterns={})
    _windows_setup(monkeypatch, target, control)
    monkeypatch.setattr(d, "_find_checked", lambda w, name: (None, ""))
    result = d.run(
        "desktop_click",
        {"app": "win-test", "background": True, "name": "Canvas"},
        "",
    )
    assert "couldn't find a background-accessible control" in result
    assert "Background Mode can't use the mouse" in result
    assert "switch to visible" in result


def test_background_click_on_unexposed_browser_page_does_not_guess(monkeypatch):
    _no_physical_input(monkeypatch)
    _windows_setup(
        monkeypatch, None, _Ctrl(name="Click me", kind="ButtonControl", patterns={})
    )
    monkeypatch.setattr(
        d,
        "_find_checked",
        lambda w, name: (None, "Multiple controls match “Click me”."),
    )
    result = d.run(
        "desktop_click",
        {"app": "win-test", "background": True, "name": "Click me"},
        "",
    )
    assert "Multiple controls match" in result
    assert p._failure_kind(result) == "missing_control"


def test_background_preflight_refuses_focus_activating_office_and_browser_providers(
    monkeypatch,
):
    _no_physical_input(monkeypatch)
    target = d._El("Font Size", "Edit", 100, 100, False, patterns=("value",))
    vp = _Value()
    _windows_setup(monkeypatch, target, _Ctrl(name="Font Size", patterns={10002: vp}))
    for exe in ("excel.exe", "winword.exe", "chrome.exe"):
        monkeypatch.setattr(d, "_background_exe", lambda w, _e=exe: _e)
        result = d.run(
            "desktop_type",
            {"app": "win-test", "background": True, "field": "Font Size", "text": "12"},
            "",
        )
        assert "activates its window" in result and "switch to visible" in result
        assert "Name the field" not in result
        assert vp.calls == []
    monkeypatch.setattr(d, "_background_exe", lambda w: "notepad.exe")
    assert "in the background" in d.run(
        "desktop_type",
        {"app": "win-test", "background": True, "field": "Font Size", "text": "12"},
        "",
    )


def test_background_runtime_focus_guard_stops_and_reports_unexpected_provider_focus(
    monkeypatch,
):
    _no_physical_input(monkeypatch)
    target = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    vp = _Value()
    _windows_setup(monkeypatch, target, _Ctrl(patterns={10002: vp}))
    monkeypatch.setattr(d, "_background_exe", lambda w: "notepad.exe")
    values = iter([111, 111, 222])
    monkeypatch.setattr(d, "_foreground_window", lambda: next(values))
    result = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": "Hello",
        },
        "",
    )
    assert "took foreground focus" in result and "switch to visible" in result
    assert "Verified" not in result and "verified" not in result
    assert vp.calls == [("set_value", "Hello")]
    assert p._failure_kind(result) == "unsupported"


def test_background_type_refuses_populated_field_without_replacement_intent(
    monkeypatch,
):
    _no_physical_input(monkeypatch)
    target = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    vp = _Value(value="existing document text")
    _windows_setup(monkeypatch, target, _Ctrl(patterns={10002: vp}))
    result = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": "new",
        },
        "",
    )
    assert "already contains text" in result
    assert "replace" in result.lower() and "switch to visible" in result
    assert vp.calls == []
    assert vp.Value == "existing document text"

    # Even a direct execute without the explicit replace flag cannot overwrite.
    direct = d.execute(
        "type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": "new",
        },
    )
    assert "already contains text" in direct
    assert vp.calls == []


def test_background_replacement_confirms_and_preserves_unicode_multiline(
    monkeypatch,
):
    _no_physical_input(monkeypatch)
    target = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    vp = _Value(value="previous text")
    _windows_setup(monkeypatch, target, _Ctrl(patterns={10002: vp}))
    text = "héllo\n第二行\n🙂 line three"
    result = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": text,
            "replace": True,
        },
        "",
    )
    assert isinstance(result, dict) and "confirm" in result
    assert "replace" in result["confirm"].lower()
    assert result["action"] == "type"
    assert result["args"]["replace"] is True
    assert result["args"]["text"] == text
    assert vp.calls == []
    assert vp.Value == "previous text"

    confirmed = d.execute("type", result["args"])
    assert "verified" in confirmed.lower()
    assert vp.calls == [("set_value", text)]
    assert vp.Value == text


def test_background_type_unreadable_existing_content_is_refused(monkeypatch):
    _no_physical_input(monkeypatch)
    target = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    vp = _UnreadableValue()
    _windows_setup(monkeypatch, target, _Ctrl(patterns={10002: vp}))
    result = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": "new",
            "replace": True,
        },
        "",
    )
    assert "couldn't read the existing content" in result
    assert "switch to visible" in result
    assert vp.calls == []


def test_background_type_oversized_input_is_refused_without_truncation(monkeypatch):
    _no_physical_input(monkeypatch)
    target = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    vp = _Value(value="")
    _windows_setup(monkeypatch, target, _Ctrl(patterns={10002: vp}))
    text = "x" * 2001
    result = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": text,
        },
        "",
    )
    assert "too long" in result or "won't truncate" in result
    assert "2000" in result
    assert vp.calls == []

    # Oversized pre-existing content is treated as populated, never truncated.
    big = _Value(value="y" * 5000)
    _windows_setup(monkeypatch, target, _Ctrl(patterns={10002: big}))
    blocked = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": "small",
        },
        "",
    )
    assert "already contains text" in blocked
    assert big.calls == []


def test_background_type_empty_field_preserves_unicode_and_multiline(monkeypatch):
    _no_physical_input(monkeypatch)
    target = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    vp = _Value(value="")
    _windows_setup(monkeypatch, target, _Ctrl(patterns={10002: vp}))
    text = "naïve café\n日本語\nemoji 🙂"
    result = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": text,
        },
        "",
    )
    assert "verified" in result.lower()
    assert vp.calls == [("set_value", text)]
    assert vp.Value == text


def test_background_type_requires_verifiable_result(monkeypatch):
    _no_physical_input(monkeypatch)
    target = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    vp = _BlindValue()
    _windows_setup(monkeypatch, target, _Ctrl(patterns={10002: vp}))
    result = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": "new",
        },
        "",
    )
    assert "couldn't verify" in result
    assert "verified the resulting" not in result.lower()
    assert vp.calls == [("set_value", "new")]


def test_background_mutations_are_limited_to_qualified_app_operation_pairs(
    monkeypatch,
):
    _no_physical_input(monkeypatch)
    # Notepad is qualified for text entry/scroll, not button clicks.
    target = d._El("Save", "Button", 100, 100, False, patterns=("invoke",))
    invoke = _Invoke()
    _windows_setup(
        monkeypatch,
        target,
        _Ctrl(name="Save", kind="ButtonControl", patterns={10000: invoke}),
        exe="notepad.exe",
    )
    result = d.run(
        "desktop_click",
        {"app": "win-test", "background": True, "name": "Save"},
        "",
    )
    assert "doesn't support background click" in result
    assert "switch to visible" in result
    assert invoke.calls == []

    # Calculator is qualified for click, not text entry.
    target2 = d._El("Display", "Edit", 100, 100, False, patterns=("value",))
    vp = _Value(value="")
    _windows_setup(
        monkeypatch,
        target2,
        _Ctrl(name="Display", patterns={10002: vp}),
        exe="calculatorapp.exe",
    )
    result = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Display",
            "text": "42",
        },
        "",
    )
    assert "doesn't support background type" in result
    assert "switch to visible" in result
    assert vp.calls == []

    # Unknown providers are refused before any pattern call (even if they expose one).
    target3 = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    vp3 = _Value(value="")
    _windows_setup(
        monkeypatch, target3, _Ctrl(patterns={10002: vp3}), exe="unknownapp.exe"
    )
    result = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": "x",
        },
        "",
    )
    assert "isn't qualified" in result and "switch to visible" in result
    assert vp3.calls == []

    scroll = _Scroll()
    control = _Ctrl(
        name="Document",
        kind="DocumentControl",
        rect=(0, 0, 500, 500),
        patterns={10004: scroll},
    )
    win = NS(NativeWindowHandle=7, Name="Some App")
    monkeypatch.setattr(d, "_background_window", lambda app: (win, ""))
    monkeypatch.setattr(d, "_background_exe", lambda w: "unknownapp.exe")
    monkeypatch.setattr(d, "_foreground_window", lambda: 111)
    monkeypatch.setattr(d, "_live_controls", lambda w: iter([control]))
    result = d.run(
        "desktop_keys",
        {"app": "win-test", "background": True, "keys": "pagedown"},
        "",
    )
    assert "doesn't support background scroll" in result
    assert "switch to visible" in result
    assert scroll.calls == []


def test_background_mutation_refuses_when_foreground_identity_unavailable(monkeypatch):
    _no_physical_input(monkeypatch)
    target = d._El("Text Editor", "Edit", 100, 100, False, patterns=("value",))
    vp = _Value(value="")
    _windows_setup(monkeypatch, target, _Ctrl(patterns={10002: vp}))
    monkeypatch.setattr(d, "_foreground_window", lambda: 0)
    result = d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": "x",
        },
        "",
    )
    assert "couldn't verify" in result
    assert "foreground" in result and "switch to visible" in result
    assert vp.calls == []

    target2 = d._El("One", "Button", 100, 100, False, patterns=("invoke",))
    invoke = _Invoke()
    _windows_setup(
        monkeypatch,
        target2,
        _Ctrl(name="One", kind="ButtonControl", patterns={10000: invoke}),
        exe="calculatorapp.exe",
    )
    monkeypatch.setattr(d, "_foreground_window", lambda: 0)
    result = d.run(
        "desktop_click",
        {"app": "win-test", "background": True, "name": "One"},
        "",
    )
    assert "couldn't verify" in result and "foreground" in result
    assert invoke.calls == []


def test_background_replace_command_passes_explicit_replace_flag():
    assert p.parse('replace #1 "New text"') == (
        "replace",
        {"text": "New text", "id": 1},
    )
    calls = []

    def tool(conv, name, args, said=""):
        calls.append((name, args))
        return "Prepared but NOT done yet; the user must confirm."

    stop = NS(why="", quiet_until=0.0, timed_out=False)
    out = p._do(
        "t",
        "replace",
        {"text": "New text", "id": 1},
        "replace text",
        stop,
        tool,
        "win-notepad",
        background="win-notepad",
    )
    assert "Prepared but NOT done" in out
    assert calls == [
        (
            "desktop_type",
            {
                "text": "New text",
                "app": "win-notepad",
                "background": True,
                "id": 1,
                "replace": True,
            },
        )
    ]



def _replacement_setup(monkeypatch, value="previous text"):
    _no_physical_input(monkeypatch)
    target = d._El(
        "Text Editor", "Edit", 100, 100, False, eid="el-editor", patterns=("value",)
    )
    vp = _Value(value=value)
    control = _Ctrl(patterns={10002: vp})
    win = _windows_setup(monkeypatch, target, control)
    return target, vp, control, win


def _request_replacement(text):
    return d.run(
        "desktop_type",
        {
            "app": "win-test",
            "background": True,
            "field": "Text Editor",
            "text": text,
            "replace": True,
        },
        "",
    )


def test_replacement_approval_rejects_content_changed_before_approval(monkeypatch):
    target, vp, control, win = _replacement_setup(monkeypatch)
    old = "old confidential contents 445566"
    vp.Value = old
    result = _request_replacement("replacement text")
    assert isinstance(result, dict) and "confirm" in result
    assert old not in str(result)
    approval = result["args"]["approval"]
    assert isinstance(approval, dict)
    assert old not in repr(approval)

    vp.Value = "different contents after approval request"
    stale = d.execute("type", result["args"])
    assert isinstance(stale, dict) and "confirm" in stale
    assert "contents changed" in stale["confirm"].lower()
    assert vp.calls == []
    assert stale["args"]["approval"]["content"] != approval["content"]

    # A fresh approval bound to the new content executes once.
    fresh = d.execute("type", stale["args"])
    assert "verified" in fresh.lower()
    assert vp.calls == [("set_value", "replacement text")]


def test_replacement_approval_rejects_content_cleared_before_approval(monkeypatch):
    target, vp, control, win = _replacement_setup(monkeypatch)
    vp.Value = "contents that will be cleared"
    result = _request_replacement("fresh text")
    assert isinstance(result, dict) and "confirm" in result
    vp.Value = ""
    stale = d.execute("type", result["args"])
    assert isinstance(stale, dict) and "confirm" in stale
    assert "contents changed" in stale["confirm"].lower()
    assert "now empty" in stale["confirm"].lower()
    assert vp.calls == []

    fresh = d.execute("type", stale["args"])
    assert "verified" in fresh.lower()
    assert vp.calls == [("set_value", "fresh text")]


def test_replacement_approval_rejects_target_control_replaced(monkeypatch):
    target, vp, control, win = _replacement_setup(monkeypatch)
    result = _request_replacement("new text")
    assert isinstance(result, dict) and "confirm" in result

    replacement_vp = _Value(value="previous text")
    replacement_ctrl = _Ctrl(patterns={10002: replacement_vp})
    monkeypatch.setattr(d, "_find_live_control", lambda w, t: replacement_ctrl)
    stale = d.execute("type", result["args"])
    assert isinstance(stale, dict) and "confirm" in stale
    assert "control changed" in stale["confirm"].lower()
    assert vp.calls == [] and replacement_vp.calls == []
    assert stale["args"]["approval"]["control"] != result["args"]["approval"]["control"]

    fresh = d.execute("type", stale["args"])
    assert "verified" in fresh.lower()
    assert replacement_vp.calls == [("set_value", "new text")]


def test_replacement_approval_rejects_target_window_replaced(monkeypatch):
    target, vp, control, win = _replacement_setup(monkeypatch)
    result = _request_replacement("new text")
    assert isinstance(result, dict) and "confirm" in result

    new_win = NS(NativeWindowHandle=8, Name="Untitled - Notepad")
    monkeypatch.setattr(d, "_background_window", lambda app: (new_win, ""))
    stale = d.execute("type", result["args"])
    assert isinstance(stale, dict) and "confirm" in stale
    assert "window changed" in stale["confirm"].lower()
    assert vp.calls == []
    assert stale["args"]["approval"]["window"] != result["args"]["approval"]["window"]

    fresh = d.execute("type", stale["args"])
    assert "verified" in fresh.lower()
    assert vp.calls == [("set_value", "new text")]


def test_replacement_approval_rejects_missing_and_expired_approval(monkeypatch):
    target, vp, control, win = _replacement_setup(monkeypatch)
    result = _request_replacement("new text")
    assert isinstance(result, dict) and "confirm" in result

    missing = dict(result["args"])
    missing.pop("approval", None)
    stale = d.execute("type", missing)
    assert isinstance(stale, dict) and "confirm" in stale
    assert "invalid or rejected" in stale["confirm"].lower()
    assert vp.calls == []

    expired_args = dict(result["args"])
    expired_args["approval"] = dict(result["args"]["approval"])
    expired_args["approval"]["at"] = 1.0
    expired = d.execute("type", expired_args)
    assert isinstance(expired, dict) and "confirm" in expired
    assert "expired" in expired["confirm"].lower()
    assert vp.calls == []

    fresh = d.execute("type", expired["args"])
    assert "verified" in fresh.lower()
    assert vp.calls == [("set_value", "new text")]


def test_rejected_replacement_approval_is_cancelled_and_stale_approval_redrafts(
    monkeypatch,
):
    from igris.server import igris_brain as b

    target, vp, control, win = _replacement_setup(monkeypatch)
    result = _request_replacement("new text")
    assert isinstance(result, dict) and "confirm" in result
    draft = {
        "ts": time.time(),
        "kind": "pc",
        "mod": "igris.server.desktop_control",
        "say": result["confirm"],
        "action": "type",
        "args": result["args"],
    }
    assert b._approved("t", draft, "no") == "Okay, cancelled."
    assert vp.calls == []

    monkeypatch.setattr(b, "log_action", lambda *a, **k: None)
    monkeypatch.setattr(b, "_DRAFTS", {})
    vp.Value = "changed before approval"
    reply = b._approved("t", draft, "yes")
    assert isinstance(reply, str) and "contents changed" in reply.lower()
    assert "t" in b._DRAFTS and vp.calls == []

    fresh = b._approved("t", b._DRAFTS.pop("t"), "yes")
    assert isinstance(fresh, str) and "verified" in fresh.lower()
    assert vp.calls == [("set_value", "new text")]
