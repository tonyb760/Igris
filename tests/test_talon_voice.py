"""Only standalone launch and stop commands may finish early."""

from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from igris import igris_desktop as desktop


@pytest.mark.parametrize(
    "phrase", ["open Excel", "launch calculator.", "stop", "cancel"]
)
def test_early_commands(phrase):
    assert desktop._early_command(phrase)


@pytest.mark.parametrize(
    "phrase",
    [
        "open Excel and send",
        "delete file",
        "open settings",
        "press enter",
        "open Chrome then buy",
        "open Notepad instead",
        "stop the music",
        "yes",
        "open",
    ],
)
def test_hold_until_final(phrase):
    assert not desktop._early_command(phrase)


@pytest.mark.parametrize(
    "scenario", ["correction", "cancel", "unauthorized", "early", "off"]
)
def test_stream_endpoint(monkeypatch, scenario):
    monkeypatch.setenv("IGRIS_TALON_EARLY_OPEN", "0" if scenario == "off" else "1")
    app = Mock()
    app.pilot = "ready"
    app.hud_listening = False
    app.mouth.echo.return_value = False
    app.s = {"pause_s": 3.5, "listening": True}
    ears = object.__new__(desktop.Ears)
    ears.app = app
    speaker = None if scenario == "unauthorized" else {"id": "demo"}
    monkeypatch.setattr(desktop.voice_id, "identify", lambda _: speaker)
    now = [0.0]
    monkeypatch.setattr(desktop, "time", SimpleNamespace(time=lambda: now[0]))

    class Stream:
        def read(self, n):
            import time

            now[0] += 0.08
            time.sleep(0.002)
            extra = scenario in ("correction", "cancel") and 0.68 < now[0] < 0.85
            return (np.full((n, 1), 1000 if extra else 0, dtype=np.int16), False)

    stt = Mock()

    def decode(audio, **kw):
        text = "open Notepad"
        if len(audio) > desktop.SR and scenario in ("correction", "cancel"):
            text = "cancel" if scenario == "cancel" else "open Excel"
        return [SimpleNamespace(text=text)], None

    stt.transcribe.side_effect = decode
    ears._hear(Stream(), stt, [np.ones(desktop.CHUNK, dtype=np.int16)], 10, False)
    if scenario == "cancel":
        app._set_pilot.assert_called_once_with(False)
        app.brain.ask.assert_not_called()
    elif scenario == "unauthorized":
        app.brain.ask.assert_not_called()
    else:
        app.brain.ask.assert_called_once_with(
            "open Excel" if scenario == "correction" else "open Notepad", "demo"
        )
        assert now[0] >= (3.5 if scenario == "off" else 1)
        if scenario == "early":
            assert now[0] < 1.2
