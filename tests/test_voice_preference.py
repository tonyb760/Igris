"""Shared HUD/desktop voice preference persisted in ~/.igris/voice.json."""

from __future__ import annotations

import pytest

from igris import igris_voice

H = {"origin": "http://localhost:5173", "host": "localhost"}


@pytest.fixture()
def pref_file(tmp_path, monkeypatch):
    path = tmp_path / "voice.json"
    monkeypatch.setattr(igris_voice, "_pref_path", lambda: path)
    monkeypatch.setattr(igris_voice, "_PREF_CACHE", None)
    return path


def test_voice_preference_defaults_and_roundtrip(pref_file):
    assert igris_voice.get_voice_preference()["engine"] == "igris"

    pref = igris_voice.set_voice_preference(
        "kokoro", "en-GB-OliverNeural", "af_heart", 1.2
    )
    assert pref["engine"] == "kokoro"
    assert pref["kokoro_voice"] == "af_heart"
    assert pref["igris_voice"] == "en-GB-OliverNeural"
    assert pref["speed"] == 1.2 and pref_file.exists()

    igris_voice._PREF_CACHE = None
    loaded = igris_voice.get_voice_preference()
    assert loaded["engine"] == "kokoro"
    assert loaded["kokoro_voice"] == "af_heart"
    assert loaded["igris_voice"] == "en-GB-OliverNeural"


def test_voice_preference_rejects_bad_values(pref_file):
    with pytest.raises(ValueError):
        igris_voice.set_voice_preference("nope", "", "", 1.0)
    with pytest.raises(ValueError):
        igris_voice.set_voice_preference("igris", "bad voice!", "", 1.0)


def test_voice_preference_routes(pref_file):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from igris.server import igris_brain

    app = FastAPI()
    app.include_router(igris_brain.igris_router)
    client = TestClient(app, base_url="http://127.0.0.1")

    r = client.post(
        "/v1/igris/voice-preference",
        json={
            "engine": "kokoro",
            "igris_voice": "en-GB-OliverNeural",
            "kokoro_voice": "af_heart",
            "speed": 1.0,
        },
        headers=H,
    )
    assert r.status_code == 200 and r.json()["kokoro_voice"] == "af_heart"

    r = client.get("/v1/igris/voice-preference", headers=H)
    assert r.status_code == 200 and r.json()["engine"] == "kokoro"

    r = client.post("/v1/igris/voice-preference", json={"engine": "bad"}, headers=H)
    assert r.status_code == 400


def test_desktop_mouth_accepts_voice_pref():
    igris_desktop = pytest.importorskip("igris.igris_desktop")
    mouth = object.__new__(igris_desktop.Mouth)
    mouth.set_voice_pref(
        {
            "engine": "kokoro",
            "igris_voice": "en-GB-OliverNeural",
            "kokoro_voice": "af_heart",
            "speed": 9,
        }
    )
    assert mouth.voice_pref == {
        "engine": "kokoro",
        "igris_voice": "en-GB-OliverNeural",
        "kokoro_voice": "af_heart",
        "speed": 1.5,
    }
