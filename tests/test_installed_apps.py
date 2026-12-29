"""Installed app resolution uses Windows-owned targets, never command text."""

from pathlib import Path

import pytest

from igris.server import pc_control as pc
from igris.server import pilot_mode as pilot


@pytest.fixture
def launched(monkeypatch):
    calls = []
    monkeypatch.setattr(
        pc, "_desktop_executables", lambda: {"portable qa": Path("demo.exe")}
    )
    monkeypatch.setattr(pc, "_running", lambda _: None)
    monkeypatch.setattr(pc, "_start_menu_shortcuts", lambda: {})
    monkeypatch.setattr(
        pc, "_registered_apps", lambda: {"fiction": Path("fiction.exe")}
    )
    monkeypatch.setattr(
        pc,
        "_shell_apps",
        lambda: {
            "aurora studio": r"shell:AppsFolder\Aurora_demo!Studio",
            "aurora notes": r"shell:AppsFolder\Aurora_demo!Notes",
        },
    )
    monkeypatch.setattr(pc.os, "startfile", calls.append, raising=False)
    return calls


@pytest.mark.skipif(pc.os.name != "nt", reason="Windows desktop catalog")
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Aurora Studio", r"shell:AppsFolder\Aurora_demo!Studio"),
        ("the Aurora-Notes application", r"shell:AppsFolder\Aurora_demo!Notes"),
        ("fiction.exe", "fiction.exe"),
        ("portable qa", "demo.exe"),
        ("studio", r"shell:AppsFolder\Aurora_demo!Studio"),
    ],
)
def test_installed_name(launched, query, expected):
    assert pc.run("open_app", {"name": query}, "open " + query).startswith("Opened")
    assert launched == [expected]


def test_ambiguous_does_not_choose_first(launched, monkeypatch):
    monkeypatch.setattr(
        pc,
        "_start_menu_shortcuts",
        lambda: {"demo one": Path("one.lnk"), "demo two": Path("two.lnk")},
    )
    result = pc.run("open_app", {"name": "demo"}, "open demo")
    assert "Which app" in result
    assert not launched


@pytest.mark.parametrize(
    "query",
    [
        "",
        "   ",
        "..",
        "demo.exe /arg",
        r"C:\qa.exe",
        "shell:AppsFolder",
        "https://example.invalid",
        "no such qa app",
    ],
)
def test_unknown_or_raw_target_does_not_launch(launched, query):
    assert pc.run("open_app", {"name": query}, "open").startswith("I couldn't")
    assert not launched


def test_cancel_after_discovery(launched, monkeypatch):
    monkeypatch.setattr(pc, "_start_menu_shortcuts", lambda: {"demo": Path("app.lnk")})
    monkeypatch.setattr(pilot, "input_cancel_reason", lambda: "stopped")
    assert pc.run("open_app", {"name": "demo"}, "open demo") == "stopped"
    assert not launched


def test_exe_name_uses_application_permission():
    calls = []

    def tool(conv, name, args, said):
        calls.append((name, args))
        return "Denied: blocked"

    result = list(pilot.run("qa", "open fiction.exe and type sample", tool))
    assert result == ["Denied: blocked"]
    assert calls == [("open_app", {"name": "fiction.exe"})]


def test_ambiguous_target_stops_before_input():
    calls = []

    def tool(conv, name, args, said):
        calls.append(name)
        return "Which app do you mean? Demo 1, Demo 2?"

    out = list(pilot.run("qa", "open demo and type test", tool))
    assert out[0].startswith("Which app")
    assert calls == ["open_app"]


@pytest.mark.skipif(pc.os.name != "nt", reason="Windows desktop catalog")
def test_catalog_unavailable_still_allows_registered_executable(launched, monkeypatch):
    def offline():
        raise OSError("Shell unavailable")

    monkeypatch.setattr(pc, "_shell_apps", offline)
    assert pc.run("open_app", {"name": "fiction"}, "open fiction").startswith("Opened")
    assert launched == ["fiction.exe"]
