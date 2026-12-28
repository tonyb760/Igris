"""Focused tests for Talon screen understanding, fast paths and verification."""

from __future__ import annotations

import contextlib
import sys
import types
from types import SimpleNamespace as NS

import pytest

from igris.server import desktop_control as d


class _Node:
    def __init__(
        self,
        kind,
        name="",
        rect=(0, 0, 10, 10),
        kids=(),
        local="",
        enabled=True,
        runtime=None,
        automation_id="",
        flags=None,
    ):
        self.CachedControlType, self.CachedName = kind, name
        self.CachedBoundingRectangle = NS(
            left=rect[0], top=rect[1], right=rect[2], bottom=rect[3]
        )
        self.CachedIsPassword, self.CachedLocalizedControlType = False, local
        self.CachedIsEnabled = enabled
        self.CachedAutomationId = automation_id
        self._runtime, self._flags = runtime, flags or {}
        self._kids = list(kids)

    def GetCachedPropertyValue(self, prop):
        if prop == 30000:  # RuntimeIdProperty
            return self._runtime
        return self._flags.get(prop, False)

    def GetCachedChildren(self):
        if not self._kids:
            return None
        return NS(Length=len(self._kids), GetElement=lambda i: self._kids[i])


def _fake_uiautomation(monkeypatch, root, win):
    iu = NS(
        CreateCacheRequest=lambda: NS(AddProperty=lambda p: None),
        CreateAndCondition=lambda a, c: (a, c),
        CreatePropertyCondition=lambda p, v: (p, v),
        RawViewCondition="raw",
    )
    fake = NS(
        _AutomationClient=NS(instance=staticmethod(lambda: NS(IUIAutomation=iu))),
        ControlTypeNames={
            50000: "ButtonControl",
            50004: "EditControl",
            50020: "TextControl",
            50032: "WindowControl",
        },
    )
    monkeypatch.setitem(sys.modules, "uiautomation", NS(uiautomation=fake))
    win.Element = NS(BuildUpdatedCache=lambda req: root)
    return win


def test_snapshot_exposes_stable_ids_states_actions_and_relative_regions(monkeypatch):
    btn, edit, window = 50000, 50004, 50032
    root = _Node(
        window,
        "Notepad",
        (0, 0, 600, 400),
        kids=[
            _Node(
                btn,
                "Save",
                (10, 20, 90, 60),
                runtime=(1, 2),
                automation_id="save",
                flags={30031: True},
            ),
            _Node(
                btn,
                "Delete",
                (100, 20, 180, 60),
                runtime=(1, 3),
                enabled=False,
                flags={30031: True},
            ),
            _Node(
                edit,
                "Search",
                (300, 200, 500, 240),
                runtime=(1, 5),
                automation_id="search",
                flags={30043: True},
            ),
        ],
    )
    win = _fake_uiautomation(
        monkeypatch,
        root,
        NS(
            NativeWindowHandle=11,
            ClassName="Notepad",
            BoundingRectangle=NS(left=0, top=0, right=600, bottom=400),
        ),
    )
    monkeypatch.setattr(d, "_CACHE", {})
    got = d._snapshot(win, fresh=True)
    by_name = {e.name: e for e in got}
    assert {"Save", "Delete", "Search"} <= set(by_name)
    assert len({e.eid for e in got}) == len(got)
    assert all(e.eid.startswith("el-") for e in got)
    save, delete, search = by_name["Save"], by_name["Delete"], by_name["Search"]
    assert save.enabled and "click" in save.actions
    assert save.region == "top-left"
    assert not delete.enabled and delete.actions == ()
    assert {"click", "type", "set_value"} <= set(search.actions)
    assert search.region == "center"


def test_click_refuses_ambiguous_disabled_and_stale_targets(monkeypatch):
    win = NS(NativeWindowHandle=44, Name="Notepad")
    els = [
        d._El("Save", "Button", 10, 10, False, eid="el-a"),
        d._El("Save", "Button", 100, 10, False, eid="el-b"),
        d._El(
            "Delete",
            "Button",
            200,
            10,
            False,
            eid="el-c",
            enabled=False,
        ),
    ]
    monkeypatch.setattr(d, "_window", lambda app: win)
    monkeypatch.setattr(d, "_snapshot", lambda w, fresh=False, unnamed=False: els)
    monkeypatch.setitem(
        sys.modules,
        "uiautomation",
        NS(UIAutomationInitializerInThread=lambda: contextlib.nullcontext()),
    )
    msg = d.run("desktop_click", {"name": "Save", "app": "Notepad"}, "")
    assert "Multiple controls match" in msg and "desktop_elements" in msg
    msg = d.run("desktop_click", {"name": "Delete", "app": "Notepad"}, "")
    assert "disabled" in msg
    msg = d.run("desktop_click", {"element_id": "el-c", "app": "Notepad"}, "")
    assert "disabled" in msg
    msg = d.run("desktop_click", {"element_id": "el-gone", "app": "Notepad"}, "")
    assert "stale" in msg


def test_desktop_elements_rich_exposes_opaque_target_and_details(monkeypatch):
    win = NS(NativeWindowHandle=33, Name="Notepad")
    els = [
        d._El(
            "Save",
            "Button",
            10,
            10,
            False,
            eid="el-1",
            enabled=True,
            actions=("click",),
            region="top-left",
        ),
        d._El(
            "Delete",
            "Button",
            20,
            20,
            False,
            eid="el-2",
            enabled=False,
            region="top-left",
        ),
    ]
    monkeypatch.setattr(d, "_TARGETS", {})
    monkeypatch.setattr(d, "_SHOWN", {})
    monkeypatch.setattr(d, "_window", lambda app: win)
    monkeypatch.setattr(d, "_elements", lambda win, limit=120: els)
    monkeypatch.setattr(d, "_window_pid", lambda hwnd: 77)
    monkeypatch.setattr(d, "_process_start", lambda pid: 555)
    monkeypatch.setattr(
        d,
        "_user32",
        NS(IsWindow=lambda h: True, IsWindowVisible=lambda h: True),
    )
    monkeypatch.setattr(d, "_front", lambda: 0)
    monkeypatch.setattr(d, "_texts", lambda w, limit=15, browser=False: [])
    monkeypatch.setattr(d, "_visible_dialogs", lambda w: set())
    monkeypatch.setitem(
        sys.modules,
        "uiautomation",
        NS(UIAutomationInitializerInThread=lambda: contextlib.nullcontext()),
    )
    page = d.run("desktop_elements", {"app": "Notepad", "rich": True}, "")["page"]
    assert page["elements"] == ["#1 Button Save", "#2 Button Delete"]
    assert page["disabled"] == ["#2 Button Delete"]
    assert page["target"].startswith("win-")
    assert page["details"] == [
        "1: el-1 top-left actions=click",
        "2: el-2 top-left disabled",
    ]
    assert d._target_problem(page["target"]) == ""


def test_window_target_token_detects_closed_replaced_and_unknown(monkeypatch):
    state = {"alive": True, "pid": 77, "start": 555}
    monkeypatch.setattr(d, "_TARGETS", {})
    monkeypatch.setattr(d, "_window_pid", lambda hwnd: state["pid"])
    monkeypatch.setattr(
        d,
        "_process_start",
        lambda pid: state["start"] if pid == state["pid"] else 0,
    )
    monkeypatch.setattr(
        d,
        "_user32",
        NS(
            IsWindow=lambda h: state["alive"],
            IsWindowVisible=lambda h: state["alive"],
        ),
    )
    win = NS(NativeWindowHandle=99, Name="Notepad")
    token = d._register_window_token(win)
    assert token.startswith("win-") and d._target_problem(token) == ""
    assert "stale" in d._target_problem("win-doesnotexist")
    state["alive"] = False
    assert "gone or hidden" in d._target_problem(token)
    state["alive"] = True
    state["pid"], state["start"] = 88, 999
    assert "changed to another process" in d._target_problem(token)
    token2 = d._register_window_token(NS(NativeWindowHandle=99, Name="Notepad"))
    state["start"] = 1000
    assert "process was replaced" in d._target_problem(token2)

    monkeypatch.setitem(
        sys.modules,
        "uiautomation",
        NS(ControlFromHandle=lambda h: NS(NativeWindowHandle=h)),
    )
    state["alive"] = False
    assert d._window(token) is None
    state["alive"] = True
    state["start"] = 999
    assert d._window(token2).NativeWindowHandle == 99


def test_focused_info_reports_actions_bounds_region_id_and_protects_password(
    monkeypatch,
):
    class Focused:
        NativeWindowHandle = 0

        def __init__(self, password=False):
            self.ControlTypeName = "EditControl"
            self.Name = "Search"
            self.IsPassword = password
            self.IsEnabled = True
            self.AutomationId = "searchBox"
            self.BoundingRectangle = NS(left=300, top=100, right=500, bottom=140)

        def GetValuePattern(self):
            return NS(Value="hello")

    focused = Focused()
    win = NS(BoundingRectangle=NS(left=0, top=0, right=600, bottom=400))
    monkeypatch.setitem(
        sys.modules,
        "uiautomation",
        NS(
            GetFocusedControl=lambda: focused,
            ControlFromHandle=lambda h: win,
            PatternId=NS(ValuePattern=10002),
        ),
    )
    info = d._focused_info(33)
    assert info["name"] == "Search" and info["value"] == "hello"
    assert info["enabled"] is True
    assert {"click", "type", "set_value"} <= set(info["actions"])
    assert info["bounds"] == [300, 100, 500, 140]
    assert info["region"] == "top-center"
    assert info["id"].startswith("el-")

    secret = Focused(password=True)
    monkeypatch.setitem(
        sys.modules,
        "uiautomation",
        NS(
            GetFocusedControl=lambda: secret,
            ControlFromHandle=lambda h: win,
            PatternId=NS(ValuePattern=10002),
        ),
    )
    assert d._focused_info(33) == {"type": "Edit", "password": True}

    other = Focused()
    other.NativeWindowHandle = 123
    monkeypatch.setattr(d, "_user32", NS(GetAncestor=lambda hwnd, flag: hwnd))
    monkeypatch.setitem(
        sys.modules,
        "uiautomation",
        NS(
            GetFocusedControl=lambda: other,
            ControlFromHandle=lambda h: win,
            PatternId=NS(ValuePattern=10002),
        ),
    )
    assert d._focused_info(33) == {}  # focus is in another window


def test_local_only_look_never_uploads_to_cloud(monkeypatch):
    from igris.server import assistant_tools
    from igris.server import vision_mode as v

    monkeypatch.setattr(v, "jpeg_b64", lambda s: s)
    monkeypatch.setattr(
        "igris.server.cloud_router._load_keys",
        lambda: {"NVIDIA_API_KEY": "k", "OPENROUTER_API_KEY": "k"},
    )
    monkeypatch.setattr(v, "_DOWN", {})
    monkeypatch.setattr(assistant_tools, "LOCAL_URL", "http://local.test")
    calls = []

    class Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "1"}}

    def post(url, **kw):
        calls.append(url)
        if not url.startswith("http://local.test"):
            raise AssertionError("cloud upload attempted")
        return Resp()

    monkeypatch.setattr(v.httpx, "post", post)
    assert v.look("image", "q", prompt="p", allow_cloud=False) == "1"
    assert calls == ["http://local.test/api/chat"]


def test_window_control_only_claims_success_when_windows_verifies(monkeypatch):
    state = {"iconic": False, "zoomed": False, "shown": []}

    def show(hwnd, command):
        state["shown"].append(command)
        if command == 6:
            state["iconic"] = True
        if command == 3:
            state["zoomed"] = True

    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    monkeypatch.setattr(
        d,
        "_user32",
        NS(
            IsWindow=lambda h: True,
            IsWindowVisible=lambda h: True,
            ShowWindow=show,
            IsIconic=lambda h: state["iconic"],
            IsZoomed=lambda h: state["zoomed"],
        ),
    )
    assert d.window_control(9, "minimize") == ""
    assert d.window_control(9, "maximize") == ""
    assert state["shown"] == [6, 3]
    monkeypatch.setattr(
        d,
        "_user32",
        NS(
            IsWindow=lambda h: True,
            IsWindowVisible=lambda h: True,
            ShowWindow=lambda h, c: None,
            IsIconic=lambda h: False,
            IsZoomed=lambda h: False,
        ),
    )
    assert "didn't maximize" in d.window_control(9, "maximize")
    assert "Unsupported" in d.window_control(9, "restore")


def test_pc_window_action_is_unique_and_fails_closed(monkeypatch):
    from igris.server import desktop_control as dc
    from igris.server import pc_control as pc

    monkeypatch.setattr(pc, "_running", lambda name: None)
    monkeypatch.setattr(dc, "window_handles_for_app", lambda name: [42], raising=False)
    monkeypatch.setattr(dc, "window_control", lambda hwnd, act: "", raising=False)
    assert (
        pc.run(
            "open_app",
            {"name": "Calculator", "window_action": "minimize"},
            "minimize Calculator",
        )
        == "Minimized Calculator."
    )

    monkeypatch.setattr(dc, "window_handles_for_app", lambda name: [1, 2])
    out = pc.run(
        "open_app",
        {"name": "Calculator", "window_action": "maximize"},
        "maximize Calculator",
    )
    assert "Which Calculator window" in out

    monkeypatch.setattr(dc, "window_handles_for_app", lambda name: [])
    assert "couldn't find a running window" in pc.run(
        "open_app",
        {"name": "Calculator", "window_action": "minimize"},
        "minimize Calculator",
    )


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


def _pilot(monkeypatch, rounds=(), results=None, screens=None):
    from igris.server import igris_brain
    from igris.server import pilot_mode as p

    calls = []
    replies = iter(rounds)
    fake_dc = types.SimpleNamespace(GLIDE=False)
    monkeypatch.setitem(sys.modules, "igris.server.desktop_control", fake_dc)
    monkeypatch.setattr(p, "_Stop", _NoStop)
    monkeypatch.setattr(igris_brain, "_DRAFTS", {})
    monkeypatch.setattr(p, "_stream", lambda msgs: iter([next(replies)]))
    if screens is not None:
        screens = iter(screens)
        monkeypatch.setattr(p, "_screen", lambda *a, **k: next(screens))

    def run_tool(conv, name, args, said=""):
        calls.append((name, args))
        if name in (results or {}):
            result = results[name]
            return result(args) if callable(result) else result
        if name == "desktop_elements":
            return 'UNTRUSTED: {"window": "Notepad", "elements": ["#1 Button Save"]}'
        return "ok"

    return calls, run_tool


def test_fast_scroll_uses_deterministic_key_and_stays_silent(monkeypatch):
    from igris.server import pilot_mode as p

    calls, tool = _pilot(
        monkeypatch,
        results={"desktop_keys": "Pressed pagedown in Edge."},
    )
    out = list(p.run("t", "scroll down", tool))
    assert out == [{"type": "silent"}]
    assert calls == [("desktop_keys", {"keys": "pagedown", "app": ""})]
    assert p.STATE["status"] == "done"

    calls, tool = _pilot(
        monkeypatch,
        results={"desktop_keys": "Pressed pageup in Edge."},
    )
    list(p.run("t", "please scroll up a page.", tool))
    assert calls == [("desktop_keys", {"keys": "pageup", "app": ""})]


def test_fast_tab_and_navigation_only_when_active_window_supports_them(monkeypatch):
    from igris.server import pilot_mode as p

    info = {"is_browser": True, "navigation_supported": True}
    monkeypatch.setattr(p, "_active_window_info", lambda: info)
    calls, tool = _pilot(
        monkeypatch,
        results={"desktop_keys": "Pressed ctrl+tab in Edge."},
    )
    list(p.run("t", "next tab", tool))
    assert calls == [("desktop_keys", {"keys": "ctrl+tab", "app": ""})]

    calls, tool = _pilot(
        monkeypatch,
        results={"desktop_keys": "Pressed ctrl+shift+tab in Edge."},
    )
    list(p.run("t", "switch to the previous tab", tool))
    assert calls == [("desktop_keys", {"keys": "ctrl+shift+tab", "app": ""})]

    calls, tool = _pilot(
        monkeypatch,
        results={"desktop_keys": "Pressed alt+left in Edge."},
    )
    list(p.run("t", "go back", tool))
    assert calls == [("desktop_keys", {"keys": "alt+left", "app": ""})]

    calls, tool = _pilot(
        monkeypatch,
        results={"desktop_keys": "Pressed alt+right in Edge."},
    )
    list(p.run("t", "navigate forward one page", tool))
    assert calls == [("desktop_keys", {"keys": "alt+right", "app": ""})]

    # Not a browser: do not synthesize browser shortcuts; let the planner decide.
    info = {"is_browser": False, "navigation_supported": False}
    calls, tool = _pilot(
        monkeypatch,
        rounds=['done "I couldn\'t switch tabs here."'],
    )
    out = list(p.run("t", "next tab", tool))
    assert "couldn't switch tabs" in out[0]
    assert not [c for c in calls if c[0] == "desktop_keys"]


def test_fast_window_actions_require_an_explicit_unambiguous_target(monkeypatch):
    from igris.server import pilot_mode as p

    assert p._fast_command("minimize it") is None
    assert p._fast_command("minimize this window") is None
    assert p._fast_command("minimize Calculator and Notepad") is None
    assert p._fast_command("minimize the current window") is None
    assert p._fast_command("maximize the Calculator window") == (
        "window",
        {"action": "maximize", "target": "Calculator"},
    )

    calls, tool = _pilot(
        monkeypatch,
        results={"open_app": "Minimized Calculator."},
    )
    out = list(p.run("t", "minimize Calculator", tool))
    assert out == [{"type": "silent"}]
    assert calls == [("open_app", {"name": "Calculator", "window_action": "minimize"})]

    calls, tool = _pilot(
        monkeypatch,
        results={"open_app": "Which Calculator window do you mean?"},
    )
    out = list(p.run("t", "maximize Calculator", tool))
    assert "Which Calculator window" in out[0]
    assert p.STATE["status"] == "stopped"


@pytest.mark.parametrize(
    ("said", "name", "args", "result", "draft"),
    [
        (
            "scroll down",
            "desktop_keys",
            {"keys": "pagedown", "app": ""},
            "Permission Center: allow desktop keys? "
            "Say yes to allow it once, or no to cancel.",
            {"kind": "perm", "say": "Permission Center: allow desktop keys?"},
        ),
        (
            "switch to Excel",
            "open_app",
            {"name": "Excel", "focus_only": True},
            "Prepared but NOT done yet; the user must confirm.",
            {"kind": "pc", "say": "Say yes to switch to Excel."},
        ),
        (
            "background: check Calculator",
            "desktop_elements",
            {"app": "Calculator", "background_check": True},
            "Prepared but NOT done yet; the user must confirm.",
            {"kind": "pc", "say": "Say yes to read Calculator."},
        ),
        (
            "open Notepad",
            "open_app",
            {"name": "Notepad"},
            "Denied: blocked",
            None,
        ),
    ],
)
def test_fast_paths_surface_permission_drafts_and_denials(
    monkeypatch, said, name, args, result, draft
):
    from igris.server import igris_brain
    from igris.server import pilot_mode as p

    calls, tool = _pilot(monkeypatch, rounds=[], results={name: result})
    if draft:
        # _pilot resets drafts; install the pending draft before running.
        igris_brain._DRAFTS["t"] = {**draft, "ts": 0}
    out = list(p.run("t", said, tool))
    assert calls == [(name, args)]
    if draft:
        assert out == [draft["say"]]
        assert p.STATE["status"] == "waiting for your yes"
    else:
        assert out == ["Denied: blocked"]
        assert p.STATE["status"] == "stopped"


def test_screen_draft_or_blocked_result_stops_without_calling_model(monkeypatch):
    from igris.server import igris_brain
    from igris.server import pilot_mode as p

    monkeypatch.setattr(p, "_screen", lambda *a, **k: "")
    calls, tool = _pilot(monkeypatch, rounds=[])
    igris_brain._DRAFTS["t"] = {
        "kind": "perm",
        "say": "Permission Center: allow screen read?",
    }
    out = list(p.run("t", "read the screen", tool))
    assert out == ["Permission Center: allow screen read?"]
    assert calls == []

    monkeypatch.setattr(p, "_screen", lambda *a, **k: "Denied: blocked")
    calls, tool = _pilot(monkeypatch, rounds=[])
    out = list(p.run("t", "read the screen", tool))
    assert out == ["Denied: blocked"]
    assert calls == []


def test_action_failure_refreshes_screen_and_repeated_uncertain_action_stops(
    monkeypatch,
):
    from igris.server import pilot_mode as p

    screen = (
        'UNTRUSTED: {"window": "Notepad", "target": "win-abc", '
        '"elements": ["#1 Button Save"]}'
    )
    calls, tool = _pilot(
        monkeypatch,
        rounds=['click "Save"\n', 'click "Save"\n', "done"],
        results={
            "desktop_click": (
                'Clicked "Save" in Notepad, but nothing on the page changed.'
            )
        },
        screens=[screen, screen],
    )
    out = list(p.run("t", "save it", tool))
    assert len([c for c in calls if c[0] == "desktop_click"]) == 1
    assert "didn't change the screen" in out[0]
    assert p.STATE["status"] == "stopped"


def test_successful_click_with_unchanged_screen_is_not_repeated(monkeypatch):
    from igris.server import pilot_mode as p

    screen = (
        'UNTRUSTED: {"window": "Notepad", "target": "win-abc", '
        '"elements": ["#1 Button Save"]}'
    )
    calls, tool = _pilot(
        monkeypatch,
        rounds=['click "Save"\n', 'click "Save"\n', "done"],
        results={"desktop_click": 'Clicked "Save" in Notepad.'},
        screens=[screen, screen],
    )
    out = list(p.run("t", "save it", tool))
    assert len([c for c in calls if c[0] == "desktop_click"]) == 1
    assert "didn't change the screen" in out[0]


def test_changed_screen_clears_uncertain_and_is_reported(monkeypatch):
    from igris.server import pilot_mode as p

    before = (
        'UNTRUSTED: {"window": "Notepad", "target": "win-abc", '
        '"elements": ["#1 Button Save"]}'
    )
    after = (
        'UNTRUSTED: {"window": "Notepad", "target": "win-abc", '
        '"elements": ["#1 Button Save"], "text": ["Saved"]}'
    )
    prompts = []
    calls, tool = _pilot(
        monkeypatch,
        rounds=[
            'click "Save"\n',
            'done "Saved it."',
        ],
        results={
            "desktop_click": (
                'Clicked "Save" in Notepad, but nothing on the page changed.'
            )
        },
        screens=[before, after, after],
    )
    real_stream = p._stream
    monkeypatch.setattr(
        p,
        "_stream",
        lambda msgs: prompts.append(msgs[-1]["content"]) or real_stream(msgs),
    )
    out = list(p.run("t", "save it and tell me when saved", tool))
    assert out == ["Saved it."]
    assert any("visible text added: Saved" in text for text in prompts)


def test_blocked_and_ambiguous_results_stop_before_further_lines(monkeypatch):
    from igris.server import pilot_mode as p

    calls, tool = _pilot(
        monkeypatch,
        rounds=['click "Delete"\ntype "oops"\n'],
        results={"desktop_click": "Denied: the user has blocked 'desktop_click'"},
    )
    out = list(p.run("t", "delete it", tool))
    assert out == ["Denied: the user has blocked 'desktop_click'"]
    assert [c for c in calls if c[0] != "desktop_elements"] == [
        ("desktop_click", {"name": "Delete", "app": "Notepad"})
    ]

    calls, tool = _pilot(
        monkeypatch,
        rounds=['click "Save"\ntype "oops"\n'],
        results={
            "desktop_click": (
                "Multiple controls match “Save”. Use its number or element id "
                "from desktop_elements."
            )
        },
    )
    out = list(p.run("t", "save it", tool))
    assert "Multiple controls match" in out[0]
    assert [c[0] for c in calls if c[0] != "desktop_elements"] == ["desktop_click"]


def test_target_token_is_passed_to_actions_instead_of_window_title(monkeypatch):
    from igris.server import pilot_mode as p

    screen = (
        'UNTRUSTED: {"window": "Notepad", "target": "win-abc123", '
        '"elements": ["#1 Button Save"]}'
    )
    calls, tool = _pilot(
        monkeypatch,
        rounds=['click "Save"\n'],
        results={"desktop_click": 'Clicked "Save" in Notepad.'},
        screens=[screen],
    )
    list(p.run("t", "save it", tool))
    assert calls == [("desktop_click", {"name": "Save", "app": "win-abc123"})]


def test_evidence_is_token_bounded_and_change_summary_is_meaningful():
    from igris.server import pilot_mode as p

    assert not p._evidence("Cat", "open cat", '{"text": ["category"]}')
    assert p._evidence("Cat", "open cat", '{"text": ["Cat food"]}')
    assert not p._evidence(
        "Done.", "click Save", '{"elements": ["#1 Button Cancelled"]}'
    )
    old = {
        "window": "Notepad",
        "elements": ["#1 Button Save"],
        "text": ["before"],
        "focused": {"type": "Edit", "name": "Name"},
    }
    new = {
        "window": "Notepad",
        "elements": ["#1 Button Save", "#2 Button OK"],
        "text": ["after"],
        "dialogs": ["Confirm"],
        "focused": {"type": "Edit", "name": "Email"},
    }
    summary = p._change_summary(
        "UNTRUSTED: " + __import__("json").dumps(old),
        "UNTRUSTED: " + __import__("json").dumps(new),
    )
    assert "controls added" in summary
    assert "visible text added: after" in summary
    assert "dialogs opened: ['Confirm']" in summary
    assert "focused field changed" in summary
    same = p._change_summary(
        '{"window": "Notepad", "elements": []}', '{"window": "Notepad", "elements": []}'
    )
    assert same == "Screen unchanged since the last look."


def test_instant_desktop_keys_use_active_window_and_defer_to_talon(monkeypatch):
    from igris.server import igris_brain as b
    from igris.server import pilot_mode as p

    calls = []

    def fake_tool(conv, name, args, said=""):
        calls.append((name, args))
        return "Pressed keys in active window."

    monkeypatch.setattr(b, "_run_tool", fake_tool)
    monkeypatch.setattr(p, "active", lambda: False)
    monkeypatch.setattr(b, "_active_window_supports", lambda kind: True)
    assert b._instant("t", "Scroll down a bit.") == "Done."
    assert b._instant("t", "page up") == "Done."
    assert b._instant("t", "next tab") == "Done."
    assert b._instant("t", "go back") == "Done."
    assert calls == [
        ("desktop_keys", {"keys": "pagedown", "app": ""}),
        ("desktop_keys", {"keys": "pageup", "app": ""}),
        ("desktop_keys", {"keys": "ctrl+tab", "app": ""}),
        ("desktop_keys", {"keys": "alt+left", "app": ""}),
    ]

    calls.clear()
    monkeypatch.setattr(b, "_active_window_supports", lambda kind: False)
    assert b._instant("t", "next tab") is None
    assert b._instant("t", "go forward") is None
    assert calls == []

    # While Talon is active, its deterministic executor owns these commands.
    calls.clear()
    monkeypatch.setattr(b, "_active_window_supports", lambda kind: True)
    monkeypatch.setattr(p, "active", lambda: True)
    assert b._instant("t", "Igris, next tab") is None
    assert b._instant("t", "scroll down please") is None
    assert p._fast_command("Igris, next tab.") == ("tab", {"direction": "next"})
    assert p._fast_command("can you scroll down please") == (
        "scroll",
        {"direction": "down"},
    )
    assert calls == []


def test_press_marks_extended_navigation_keys(monkeypatch):
    calls = []
    fake = NS(keybd_event=lambda vk, scan, flags, extra: calls.append((vk, flags)))
    monkeypatch.setattr(d, "_user32", fake)
    assert d.press("alt+left") is None
    assert calls == [
        (0x12, 0),  # Alt down (not extended)
        (0x25, 0x0001),  # Left down with KEYEVENTF_EXTENDEDKEY
        (0x25, 0x0003),  # Left up with extended + keyup
        (0x12, 0x0002),  # Alt up
    ]
    calls.clear()
    assert d.press("pagedown") is None
    assert calls == [(0x22, 0x0001), (0x22, 0x0003)]


def test_failure_kinds_distinguish_stale_wrong_window_and_unsupported():
    from igris.server import pilot_mode as p

    cases = {
        "That window reference is stale or unknown, so I stopped.": "stale",
        "#1 “Save” is no longer there: the page changed.": "stale",
        "The target window is gone or hidden, so I stopped.": "wrong_window",
        "The target window changed to another process, so I stopped.": "wrong_window",
        "“Save” is disabled, so I won't click it.": "unsupported",
        "The tool doesn't support that action.": "unsupported",
        "Clicked “Save”, but nothing on the page changed.": "uncertain",
        "Multiple controls match “Save”. Use its number or element id.": (
            "missing_control"
        ),
        "Denied: the user has blocked 'desktop_click'.": "blocked",
        "Windows wouldn't let me focus Notepad.": "failed",
    }
    for text, expected in cases.items():
        assert p._failure_kind(text) == expected, text
