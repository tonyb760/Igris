"""Settings > Exit Igris: desktop quit event, owner gate and clean shutdown."""

from __future__ import annotations

import threading
import types

import pytest

from igris import owner_lock
from igris.server import daemon, igris_brain

H = {"origin": "http://localhost:5173", "host": "localhost"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    monkeypatch.setattr(owner_lock, "KEY", tmp_path / "owner.key")
    owner_lock.owner_ok.set(False)
    monkeypatch.setattr(igris_brain, "_QUIT", {"at": 0.0})
    monkeypatch.setattr(igris_brain, "_CLOSE_HUD", {"at": 0.0})
    monkeypatch.setattr(igris_brain, "_DESKTOP_SEEN", {"at": 0.0})
    app = FastAPI()
    app.include_router(igris_brain.igris_router)
    return TestClient(app, base_url="http://127.0.0.1")


def test_quit_from_desktop_hud_raises_event(client):
    ev = client.get("/v1/igris/events", params={"client": "desktop"}, headers=H)
    assert ev.status_code == 200 and ev.json()["quit_at"] == 0

    r = client.post("/v1/igris/quit", headers=H)
    assert r.status_code == 200
    assert r.json() == {"quitting": True, "desktop": True}
    assert igris_brain._QUIT["at"] > 0

    ev = client.get("/v1/igris/events", params={"client": "desktop"}, headers=H)
    assert ev.json()["quit_at"] == igris_brain._QUIT["at"]


def test_close_hud_button_posts_event(client):
    ev = client.get("/v1/igris/events", params={"client": "desktop"}, headers=H)
    assert ev.status_code == 200 and ev.json()["close_hud_at"] == 0

    r = client.post("/v1/igris/close-hud", headers=H)
    assert r.status_code == 200
    assert r.json() == {"closing": True, "desktop": True}
    assert igris_brain._CLOSE_HUD["at"] > 0

    ev = client.get("/v1/igris/events", params={"client": "desktop"}, headers=H)
    assert ev.json()["close_hud_at"] == igris_brain._CLOSE_HUD["at"]


def test_quit_without_desktop_stops_standalone_server(client, monkeypatch):
    calls = []
    monkeypatch.setattr(
        threading,
        "Timer",
        lambda delay, fn: types.SimpleNamespace(start=lambda: fn()),
    )
    monkeypatch.setattr(daemon, "request_shutdown", lambda: calls.append(True) or True)
    r = client.post("/v1/igris/quit", headers=H)
    assert r.status_code == 200
    assert r.json() == {"quitting": True, "desktop": False}
    assert calls == [True]


def test_quit_rejects_foreign_origin(client):
    r = client.post(
        "/v1/igris/quit", headers={"origin": "http://evil.com", "host": "localhost"}
    )
    assert r.status_code == 403
    assert igris_brain._QUIT["at"] == 0


def test_quit_respects_owner_lock(client):
    key = owner_lock.enable()
    assert client.post("/v1/igris/quit", headers=H).status_code == 403
    assert igris_brain._QUIT["at"] == 0

    r = client.post("/v1/igris/quit", headers={**H, "x-igris-owner": key})
    assert r.status_code == 200
    assert igris_brain._QUIT["at"] > 0


def test_desktop_quit_closes_window_stops_services_and_exits(monkeypatch):
    igris_desktop = pytest.importorskip("igris.igris_desktop")
    calls = []
    app = object.__new__(igris_desktop.IgrisApp)
    app._quitting = False
    app.done = False
    app.icon = None
    app.mouth = types.SimpleNamespace(stop=lambda: calls.append("mouth"))
    monkeypatch.setattr(igris_desktop, "_close_hud_window", lambda: calls.append("hud"))
    monkeypatch.setattr(
        igris_desktop, "stop_services", lambda: calls.append("services")
    )
    monkeypatch.setattr(igris_desktop, "stop_server", lambda: calls.append("server"))

    class _Exit(Exception):
        pass

    def fake_exit(code):
        calls.append(("exit", code))
        raise _Exit()

    monkeypatch.setattr(igris_desktop.os, "_exit", fake_exit)
    with pytest.raises(_Exit):
        app.quit(None, None)
    assert calls == ["mouth", "hud", "services", "server", ("exit", 0)]
    assert app.done is True

    # A second click/tray action while quitting must not repeat the cleanup.
    app.quit(None, None)
    assert calls == ["mouth", "hud", "services", "server", ("exit", 0)]
