"""Stale server cleanup: a dead listening socket must not block a server restart."""

from __future__ import annotations

import sys
import types

import pytest

igris_desktop = pytest.importorskip("igris.igris_desktop")


class _Proc:
    def __init__(self, pid: int, cmd: list[str], parent=None):
        self.pid = pid
        self._cmd = cmd
        self._parent = parent
        self.terminated = False
        self.killed = False

    def cmdline(self):
        return self._cmd

    def parents(self):
        return [self._parent] if self._parent is not None else []

    def children(self, recursive=False):
        return []

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True


class _Error(Exception):
    pass


def test_stop_server_cleans_registered_pid_when_socket_is_gone(tmp_path, monkeypatch):
    registry = {}
    launcher = _Proc(100, ["python.exe", "-m", "igris.cli", "serve"])
    server = _Proc(4321, ["python.exe", "-m", "igris.cli", "serve"], parent=launcher)
    foreign = _Proc(777, ["notepad.exe"])
    registry[4321] = server
    registry[777] = foreign

    fake_psutil = types.SimpleNamespace(
        Error=_Error,
        net_connections=lambda kind: [],  # listening socket already dead
        Process=lambda pid: registry[pid],
        wait_procs=lambda procs, timeout=2.0: (procs, []),
    )
    monkeypatch.setitem(sys.modules, "psutil", fake_psutil)
    monkeypatch.setattr(igris_desktop, "HOME_DIR", tmp_path)
    (tmp_path / "server.pid").write_text("4321", encoding="utf-8")

    igris_desktop.stop_server()

    assert server.terminated and launcher.terminated
    assert not foreign.terminated


def test_stop_server_ignores_foreign_registered_pid(tmp_path, monkeypatch):
    foreign = _Proc(777, ["notepad.exe"])
    fake_psutil = types.SimpleNamespace(
        Error=_Error,
        net_connections=lambda kind: [],
        Process=lambda pid: foreign,
        wait_procs=lambda procs, timeout=2.0: (procs, []),
    )
    monkeypatch.setitem(sys.modules, "psutil", fake_psutil)
    monkeypatch.setattr(igris_desktop, "HOME_DIR", tmp_path)
    (tmp_path / "server.pid").write_text("777", encoding="utf-8")

    igris_desktop.stop_server()

    assert not foreign.terminated


def test_owned_api_exit(tmp_path, monkeypatch):
    import os
    import subprocess
    import time

    pytest.importorskip("uvicorn")
    monkeypatch.setattr(igris_desktop, "_CHILDREN", [])
    script = """
from pathlib import Path
from fastapi import FastAPI
from igris.server.daemon import run_server
app = FastAPI()
@app.on_event("startup")
async def started():
    Path("ready").touch()
@app.on_event("shutdown")
async def persist():
    Path("closed").touch()
run_server(app, host="127.0.0.1", port=0)
"""
    with subprocess.Popen(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env={**os.environ, "IGRIS_HOME": str(tmp_path), "IGRIS_DESKTOP_EXIT_PIPE": "1"},
        stdin=subprocess.PIPE,
    ) as child:
        try:
            for _ in range(200):
                if (tmp_path / "ready").exists() or child.poll() is not None:
                    break
                time.sleep(0.05)
            assert (tmp_path / "ready").exists()
            igris_desktop._CHILDREN.append(child)
            igris_desktop.stop_services()
            assert child.poll() == 0
            assert (tmp_path / "closed").exists()
            assert not igris_desktop._CHILDREN
        finally:
            if child.poll() is None:
                child.kill()


@pytest.mark.parametrize("exited", [True, False])
def test_exit_fallback(monkeypatch, exited):
    from unittest.mock import Mock

    import psutil

    child = Mock(pid=123)
    child.poll.return_value = 0 if exited else None
    child.wait.side_effect = igris_desktop.subprocess.TimeoutExpired("api", 5)
    proc = Mock(pid=123)
    proc.children.return_value = []
    lookup = Mock(return_value=proc)
    monkeypatch.setattr(psutil, "Process", lookup)
    monkeypatch.setattr(
        psutil, "wait_procs", lambda processes, timeout: ([], processes)
    )
    monkeypatch.setattr(igris_desktop, "_CHILDREN", [child])
    igris_desktop.stop_services()
    if exited:
        lookup.assert_not_called()
    else:
        child.wait.assert_called_once_with(timeout=5)
        proc.terminate.assert_called_once()
        proc.kill.assert_called_once()


def test_watchdog_restarts_once_then_honors_quit(monkeypatch):
    from unittest.mock import Mock

    launch = Mock(side_effect=[3, 0])
    monkeypatch.setattr(igris_desktop.subprocess, "call", launch)
    monkeypatch.setattr(igris_desktop.time, "sleep", lambda _: None)
    igris_desktop.watchdog()
    assert launch.call_count == 2


def test_quit_during_last_health_probe_does_not_restart(monkeypatch):
    from unittest.mock import Mock

    app = types.SimpleNamespace(done=False, _quitting=False)
    probes = []

    def unhealthy(timeout):
        probes.append(timeout)
        app._quitting = len(probes) == 3
        app.done = app._quitting
        return False

    restart = Mock()
    monkeypatch.setattr(igris_desktop, "_restart_server", restart)
    monkeypatch.setattr(igris_desktop, "_api_healthy", unhealthy)
    monkeypatch.setattr(igris_desktop.time, "sleep", lambda _: None)
    igris_desktop.IgrisApp._server_watch(app)
    assert len(probes) == 3
    restart.assert_not_called()
