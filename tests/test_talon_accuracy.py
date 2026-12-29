"""Talon accuracy helpers: fresh reads, settle waits, matching and rich context."""

from __future__ import annotations

import contextlib
import sys
import types

import pytest

if sys.platform != "win32":
    pytest.skip("desktop control is Windows-only", allow_module_level=True)

from igris.server import desktop_control as d


@pytest.fixture(autouse=True)
def _stub_uiautomation(monkeypatch):
    """Keep these unit tests independent of the optional uiautomation package."""
    fake = types.SimpleNamespace(
        UIAutomationInitializerInThread=lambda: contextlib.nullcontext(),
        PatternId=types.SimpleNamespace(ValuePattern=10002),
    )
    monkeypatch.setitem(sys.modules, "uiautomation", fake)


def test_find_reads_fresh_and_prefers_action_controls(monkeypatch):
    stale = [d._El("Mute", "Button", 1, 1, False)]
    fresh_els = [
        d._El("Save", "Edit", 10, 10, False),
        d._El("Save", "Button", 20, 20, False),
        d._El("Save as...", "MenuItem", 30, 30, False),
    ]
    calls = []

    def snap(win, fresh=False, unnamed=False):
        calls.append(fresh)
        return fresh_els if fresh else stale

    monkeypatch.setattr(d, "_snapshot", snap)
    el = d._find(None, "save")
    assert calls == [True]  # never the cached read
    assert (el.name, el.type) == ("Save", "Button")

    monkeypatch.setattr(
        d,
        "_snapshot",
        lambda w, fresh=False: [d._El("&Save As\u2026", "MenuItem", 1, 1, False)],
    )
    assert d._find(None, "Save As").name == "&Save As\u2026"


def test_find_prefers_partial_link_over_bigger_container(monkeypatch):
    box = d._El("Top repositories a/Igris a/zenvoy", "Group", 1, 1, False)
    link = d._El("a/Igris", "Hyperlink", 2, 2, False)
    monkeypatch.setattr(d, "_snapshot", lambda win, fresh=False: [box, link])
    assert d._find(None, "Igris") is link


def test_settle_waits_for_controls_to_stop_changing(monkeypatch):
    clock = iter([0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 1.0])
    monkeypatch.setattr(d.time, "monotonic", lambda: next(clock, 2.0))
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    monkeypatch.setattr(d, "_SETTLE_MIN_S", 0.0)
    monkeypatch.setattr(d, "_SETTLE_STABLE_S", 0.2)
    monkeypatch.setattr(d, "_SETTLE_MAX_S", 5.0)
    win = types.SimpleNamespace(NativeWindowHandle=1)
    pages = iter(
        [
            [d._El("Loading", "Text", 1, 1, False)],
            [d._El("Ready", "Button", 1, 1, False)],
            [d._El("Ready", "Button", 1, 1, False)],
        ]
    )
    monkeypatch.setattr(d, "_snapshot", lambda w, fresh=False: next(pages))
    got, els = d._settle_window("Notepad", win)
    assert got is win and els and els[0].name == "Ready"


def test_settle_follows_a_new_foreground_window(monkeypatch):
    monkeypatch.setattr(d, "_SETTLE_MIN_S", 0.0)
    monkeypatch.setattr(d, "_SETTLE_STABLE_S", 0.0)
    monkeypatch.setattr(d, "_SETTLE_MAX_S", 5.0)
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    w1 = types.SimpleNamespace(NativeWindowHandle=1)
    w2 = types.SimpleNamespace(NativeWindowHandle=2)
    wins = iter([w1, w2, w2])
    monkeypatch.setattr(d, "_window", lambda app: next(wins, w2))
    monkeypatch.setattr(
        d,
        "_snapshot",
        lambda w, fresh=False: [
            d._El(str(w.NativeWindowHandle), "Button", 1, 1, False)
        ],
    )
    clock = iter([0, 1, 2, 3, 4, 5, 6, 7])
    monkeypatch.setattr(d.time, "monotonic", lambda: next(clock, 9.0))
    got, _ = d._settle_window("", w1)
    assert got is w2


def test_desktop_elements_rich_context_includes_text_focus_and_dialogs(monkeypatch):
    win = types.SimpleNamespace(
        NativeWindowHandle=5, Name="Edge", ClassName="Chrome_WidgetWin_1"
    )
    monkeypatch.setattr(d, "_window", lambda app: win)
    monkeypatch.setattr(
        d,
        "_snapshot",
        lambda w, fresh=False: [d._El("Sign in", "Hyperlink", 1, 1, False)],
    )
    seen = {}

    monkeypatch.setattr(d, "_front", lambda: 5)

    def fake_texts(w, limit=15, browser=False):
        seen["browser"] = browser
        return ["Search results for Igris"]

    monkeypatch.setattr(d, "_texts", fake_texts)
    monkeypatch.setattr(
        d, "_focused_info", lambda: {"type": "Edit", "name": "Search", "value": "igris"}
    )
    monkeypatch.setattr(d, "_dialogs", lambda w: {"Save As"})
    got = d.run("desktop_elements", {"app": "Edge", "rich": True}, "")
    page = got["page"]
    assert seen["browser"] is True
    assert page["text"] == ["Search results for Igris"]
    assert page["focused"] == {"type": "Edit", "name": "Search", "value": "igris"}
    assert page["dialogs"] == ["Save As"]
    assert page["elements"] == ["#1 Hyperlink Sign in"]


def test_browser_text_is_skipped_for_normal_desktop_elements(monkeypatch):
    win = types.SimpleNamespace(
        NativeWindowHandle=5, Name="Edge", ClassName="Chrome_WidgetWin_1"
    )
    monkeypatch.setattr(d, "_window", lambda app: win)
    monkeypatch.setattr(d, "_snapshot", lambda w, fresh=False: [])
    monkeypatch.setattr(d, "_texts", lambda w, limit=15, browser=False: [])
    monkeypatch.setattr(d, "_focused_info", lambda: {})
    monkeypatch.setattr(d, "_dialogs", lambda w: set())
    got = d.run("desktop_elements", {"app": "Edge"}, "")
    assert "focused" not in got["page"] and "dialogs" not in got["page"]


def test_desktop_elements_settle_uses_settled_window(monkeypatch):
    old = types.SimpleNamespace(
        NativeWindowHandle=5, Name="Old", ClassName="Notepad"
    )
    new = types.SimpleNamespace(
        NativeWindowHandle=6, Name="Save As", ClassName="Notepad"
    )
    monkeypatch.setattr(d, "_window", lambda app: old)
    monkeypatch.setattr(
        d,
        "_settle_window",
        lambda app, win: (new, [d._El("Save", "Button", 1, 1, False)]),
    )
    monkeypatch.setattr(
        d, "_snapshot", lambda w, fresh=False: (_ for _ in ()).throw(AssertionError)
    )
    monkeypatch.setattr(d, "_texts", lambda w, limit=15, browser=False: [])
    monkeypatch.setattr(d, "_focused_info", lambda: {})
    monkeypatch.setattr(d, "_dialogs", lambda w: set())
    got = d.run("desktop_elements", {"app": "", "settle": True, "rich": True}, "")
    assert got["page"]["window"] == "Save As"
    assert got["page"]["elements"] == ["#1 Button Save"]  # reuses settle snapshot


def test_ambiguous_buttons_require_number(monkeypatch):
    rows = [d._El("Save", "Button", x, 5, False) for x in (10, 110)]
    monkeypatch.setattr(d, "_snapshot", lambda w, fresh=False: rows)
    win = types.SimpleNamespace(NativeWindowHandle=637)
    monkeypatch.setitem(d._SHOWN, 637, rows)
    assert d._find(win, "Save") is None
    assert d._numbered(win, 2)[0] == rows[1]
    rows.append(d._El("Save", "Button", 112, 6, False))
    assert d._numbered(win, 2)[0] is None
