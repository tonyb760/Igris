"""Register daemon state only after Uvicorn has opened its listening socket."""

from __future__ import annotations

import os
import socket
from typing import Any

import uvicorn

from igris.cli.daemon_cmd import clear_server_state, record_server_state


class DaemonServer(uvicorn.Server):
    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets=sockets)
        if not self.started:
            return
        listener = next(
            sock for server in self.servers for sock in (server.sockets or [])
        )
        host, port = listener.getsockname()[:2]
        try:
            record_server_state(os.getpid(), host, port)
        except Exception:
            # A second supervised server must not take over an existing live
            # daemon's entry. Close this listener and its application cleanly.
            await self.shutdown(sockets=sockets)
            raise


_active_server: DaemonServer | None = None


def request_shutdown() -> bool:
    """Ask the running API server to stop cleanly (no-op outside a real server)."""
    server = _active_server
    if server is None:
        return False
    server.should_exit = True
    return True


def run_server(app: Any, *, host: str, port: int, log_level: str = "info") -> None:
    global _active_server
    server = DaemonServer(
        uvicorn.Config(app, host=host, port=port, log_level=log_level)
    )
    _active_server = server
    if os.environ.pop("IGRIS_DESKTOP_EXIT_PIPE", "") == "1":
        import sys
        import threading

        def watch_exit() -> None:
            # The desktop closes its private pipe on exit.
            if sys.platform == "win32":
                # Blocking CRT stdin reads can stall native imports during boot.
                import _winapi
                import msvcrt
                import time

                handle = msvcrt.get_osfhandle(sys.stdin.fileno())
                while not server.should_exit:
                    try:
                        _winapi.PeekNamedPipe(handle, 0)
                    except BrokenPipeError:
                        server.should_exit = True
                        return
                    time.sleep(0.1)
            elif sys.stdin.buffer.read(1) == b"":
                server.should_exit = True

        threading.Thread(target=watch_exit, daemon=True).start()
    try:
        server.run()
    finally:
        if _active_server is server:
            _active_server = None
        # Includes startup failure: remove a parent-created pending entry, but
        # never an entry belonging to a different server process.
        clear_server_state(os.getpid())
