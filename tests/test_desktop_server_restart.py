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
