"""Shared HUD/desktop voice preference, voice packs, and catalog tests."""

from __future__ import annotations

import json

import pytest

from igris import igris_voice, voice_catalog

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
    assert pref["language"] == "en-IN"
    assert pref["call_me"] == "sir"
    assert pref["reply_style"] == "short"
    assert pref["stt_accuracy"] == "fast"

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
    with pytest.raises(ValueError):
        igris_voice.set_voice_preference("igris", language="xx-YY")
    with pytest.raises(ValueError):
        igris_voice.set_voice_preference("igris", reply_style="verbose")
    with pytest.raises(ValueError):
        igris_voice.set_voice_preference("igris", stt_accuracy="turbo")


def test_extended_preferences_and_packs_roundtrip(pref_file):
    pref = igris_voice.set_voice_preference(
        "kokoro",
        "fr-FR-YvesNeural",
        "ff_siwis",
        1.1,
        language="fr-FR",
        call_me="monsieur",
        reply_style="detailed",
        stt_accuracy="accurate",
    )
    assert pref["language"] == "fr-FR"
    assert pref["call_me"] == "monsieur"
    assert pref["reply_style"] == "detailed"
    assert pref["stt_accuracy"] == "accurate"

    assert igris_voice.get_enabled_packs() == voice_catalog.all_pack_ids()
    selected = igris_voice.set_enabled_packs(["fr", "en-core"])
    assert selected == ["en-core", "fr"]
    assert igris_voice.get_enabled_packs() == ["en-core", "fr"]

    # Changing voice preferences preserves the selected packs.
    igris_voice.set_voice_preference("kokoro", "", "af_heart", 1.0)
    assert igris_voice.get_enabled_packs() == ["en-core", "fr"]

    raw = json.loads(pref_file.read_text(encoding="utf-8"))
    assert raw["voice_packs"] == ["en-core", "fr"]
    assert raw["language"] == "fr-FR"

    with pytest.raises(ValueError):
        igris_voice.set_enabled_packs([])
    with pytest.raises(ValueError):
        igris_voice.set_enabled_packs(["unknown"])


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
            "language": "fr-FR",
            "call_me": "monsieur",
            "reply_style": "detailed",
            "stt_accuracy": "accurate",
        },
        headers=H,
    )
    assert r.status_code == 200 and r.json()["kokoro_voice"] == "af_heart"
    assert r.json()["language"] == "fr-FR"

    r = client.get("/v1/igris/voice-preference", headers=H)
    assert r.status_code == 200 and r.json()["engine"] == "kokoro"

    r = client.post("/v1/igris/voice-preference", json={"engine": "bad"}, headers=H)
    assert r.status_code == 400
    r = client.post(
        "/v1/igris/voice-preference",
        json={"engine": "igris", "language": "bad"},
        headers=H,
    )
    assert r.status_code == 400


def test_voice_catalog_routes(pref_file):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from igris.server import igris_brain

    app = FastAPI()
    app.include_router(igris_brain.igris_router)
    client = TestClient(app, base_url="http://127.0.0.1")

    r = client.get("/v1/igris/voice-catalog", headers=H)
    assert r.status_code == 200
    data = r.json()
    assert data["enabled"] == voice_catalog.all_pack_ids()
    assert data["recommended"] == ["en-core"]
    assert len(data["packs"]) == 7

    r = client.post(
        "/v1/igris/voice-catalog", json={"packs": ["en-core", "fr"]}, headers=H
    )
    assert r.status_code == 200
    data = r.json()
    assert data["enabled"] == ["en-core", "fr"]
    assert next(p for p in data["packs"] if p["id"] == "fr")["enabled"] is True

    r = client.post("/v1/igris/voice-catalog", json={"packs": ["nope"]}, headers=H)
    assert r.status_code == 400
    r = client.post("/v1/igris/voice-catalog", json={"packs": []}, headers=H)
    assert r.status_code == 400


def test_voice_catalog_covers_all_voices_without_duplicates():
    ids = [v["id"] for p in voice_catalog.PACKS for v in p["voices"]]
    assert len(ids) == 42
    assert len(set(ids)) == 42
    assert set(voice_catalog.PACK_IDS) == {
        "en-core",
        "en-extra",
        "fr",
        "es",
        "it",
        "de",
        "hi",
    }
    assert voice_catalog.VOICE_PACK["af_heart"] == "en-core"
    assert voice_catalog.VOICE_PACK["de-DE-ChristophNeural"] == "de"
    assert voice_catalog.VOICE_PACK["ff_siwis"] == "fr"

    fr = voice_catalog.preferred_for_packs(["fr"])
    assert fr["engine"] == "kokoro"
    assert fr["kokoro_voice"] == "ff_siwis"
    assert fr["igris_voice"] == "fr-FR-YvesNeural"
    assert fr["language"] == "fr-FR"

    de = voice_catalog.preferred_for_packs(["de"])
    assert de["engine"] == "igris"
    assert de["igris_voice"] == "de-DE-ChristophNeural"
    assert de["language"] == "de-DE"

    assert voice_catalog.kokoro_voice_ids_for_packs(["en-core", "de"]) == [
        "af_heart",
        "af_bella",
        "af_nicole",
        "bf_emma",
        "bm_george",
    ]


def test_apply_install_packs_new_and_existing(tmp_path, monkeypatch):
    downloaded = []
    monkeypatch.setattr(
        voice_catalog,
        "download_kokoro_voices",
        lambda ids: downloaded.extend(ids) or {vid: True for vid in ids},
    )

    path = tmp_path / "voice.json"
    result = voice_catalog.apply_install_packs(["en-core"], path)
    assert result["packs"] == ["en-core"]
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["voice_packs"] == ["en-core"]
    assert data["engine"] == "kokoro" and data["kokoro_voice"] == "af_heart"
    assert "af_heart" in downloaded and "ff_siwis" not in downloaded

    # Upgrading keeps the user's engine/voice/language and updates packs.
    existing = {
        "engine": "igris",
        "igris_voice": "en-GB-OliverNeural",
        "kokoro_voice": "af_heart",
        "speed": 1.2,
        "language": "en-GB",
        "call_me": "boss",
        "voice_packs": ["en-core"],
    }
    path.write_text(json.dumps(existing), encoding="utf-8")
    voice_catalog.apply_install_packs(["fr"], path, download=False)
    merged = json.loads(path.read_text(encoding="utf-8"))
    assert merged["voice_packs"] == ["fr"]
    assert merged["engine"] == "igris"
    assert merged["igris_voice"] == "en-GB-OliverNeural"
    assert merged["language"] == "en-GB"
    assert merged["call_me"] == "boss"

    # Legacy v1.0.3 files (no voice_packs) keep every pack enabled on upgrade.
    legacy = {
        "engine": "kokoro",
        "igris_voice": "en-US-ChristopherNeural",
        "kokoro_voice": "af_heart",
        "speed": 1.05,
    }
    path.write_text(json.dumps(legacy), encoding="utf-8")
    voice_catalog.apply_install_packs(["en-core"], path, download=False)
    upgraded = json.loads(path.read_text(encoding="utf-8"))
    assert upgraded["voice_packs"] == voice_catalog.all_pack_ids()
    assert upgraded["engine"] == "kokoro" and upgraded["kokoro_voice"] == "af_heart"


def test_desktop_mouth_accepts_voice_pref():
    igris_desktop = pytest.importorskip("igris.igris_desktop")
    mouth = object.__new__(igris_desktop.Mouth)
    mouth.set_voice_pref(
        {
            "engine": "kokoro",
            "igris_voice": "en-GB-OliverNeural",
            "kokoro_voice": "af_heart",
            "speed": 9,
            "language": "fr-FR",
            "call_me": "monsieur",
            "reply_style": "detailed",
            "stt_accuracy": "accurate",
        }
    )
    assert mouth.voice_pref == {
        "engine": "kokoro",
        "igris_voice": "en-GB-OliverNeural",
        "kokoro_voice": "af_heart",
        "speed": 1.5,
        "language": "fr-FR",
        "call_me": "monsieur",
        "reply_style": "detailed",
        "stt_accuracy": "accurate",
    }
