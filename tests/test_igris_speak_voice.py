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
