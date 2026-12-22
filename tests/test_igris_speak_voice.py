"""HUD Igris voice endpoint: selected Edge voice is passed through and validated."""

from __future__ import annotations

import numpy as np
import pytest

from igris import igris_voice
from igris.server import igris_brain

H = {"origin": "http://localhost:5173", "host": "localhost"}


@pytest.fixture()
def client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(igris_brain.igris_router)
    return TestClient(app, base_url="http://127.0.0.1")


def test_igris_speak_passes_selected_voice(monkeypatch, client):
    seen = {}
    monkeypatch.setattr(
        igris_voice,
        "synth",
        lambda text, voice=None: (
            seen.update(text=text, voice=voice)
            or np.zeros(16, dtype=np.float32),
            24000,
        ),
    )
    monkeypatch.setattr(igris_voice, "wav_bytes", lambda audio, sr: b"RIFF")

    r = client.post(
        "/v1/igris/speak",
        json={"text": "Hello, sir.", "voice": "en-GB-OliverNeural"},
        headers=H,
    )
    assert r.status_code == 200
    assert seen == {"text": "Hello, sir.", "voice": "en-GB-OliverNeural"}


def test_igris_voice_retries_transient_no_audio(monkeypatch):
    import sys
    import types

    calls = {"stream": 0}

    class FakeCommunicate:
        def __init__(self, *args, **kwargs):
            pass

        async def stream(self):
            calls["stream"] += 1
            if calls["stream"] == 1:
                raise RuntimeError("NoAudioReceived")
            yield {"type": "audio", "data": b"fake-mp3"}

    fake_edge = types.SimpleNamespace(Communicate=FakeCommunicate)
    fake_sf = types.SimpleNamespace(
        read=lambda stream, dtype="float32": (
            np.zeros((32, 1), dtype=np.float32),
            24000,
        )
    )
    monkeypatch.setitem(sys.modules, "edge_tts", fake_edge)
    monkeypatch.setitem(sys.modules, "soundfile", fake_sf)
    monkeypatch.setattr(igris_voice.time, "sleep", lambda _s: None)

    audio, sr = igris_voice.synth("Hello, sir.")
    assert sr == 24000 and len(audio) == 32
    assert calls["stream"] == 2


def test_igris_speak_default_and_rejects_unknown_voice(monkeypatch, client):
    seen = []

    def fake_synth(text, voice=None):
        seen.append(voice)
        return np.zeros(16, dtype=np.float32), 24000

    monkeypatch.setattr(igris_voice, "synth", fake_synth)
    monkeypatch.setattr(igris_voice, "wav_bytes", lambda audio, sr: b"RIFF")

    r = client.post("/v1/igris/speak", json={"text": "Hello"}, headers=H)
    assert r.status_code == 200 and seen == [None]

    r = client.post(
        "/v1/igris/speak",
        json={"text": "Hello", "voice": "not-a-voice"},
        headers=H,
    )
    assert r.status_code == 400 and seen == [None]

def test_igris_voice_fx_falls_back_without_scipy(monkeypatch):
    """Voice FX must work when optional scipy is not installed (CI/core installs)."""
    import sys

    monkeypatch.setitem(sys.modules, "scipy", None)
    monkeypatch.setitem(sys.modules, "scipy.signal", None)
    short = np.zeros(32, dtype=np.float32)

    short_out = igris_voice.fx(short, 24000, amount=1.0)
    assert short_out.shape == short.shape

    audio = np.sin(np.linspace(0, 200, 4096)).astype(np.float32)

    out = igris_voice.fx(audio, 24000, amount=1.0)

    assert out.shape == audio.shape
    assert out.dtype == np.float32
    assert np.isfinite(out).all()
    assert float(np.max(np.abs(out))) <= 0.95
