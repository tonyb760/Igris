"""Desktop microphone turns are saved to shared history for the HUD transcript."""

from __future__ import annotations

import pytest

igris_desktop = pytest.importorskip("igris.igris_desktop")


def test_desktop_voice_turn_is_posted_to_history(monkeypatch):
    posted = []

    class _Resp:
        status_code = 200

    def fake_post(url, json=None, timeout=None):
        posted.append((url, json, timeout))
        return _Resp()

    monkeypatch.setattr(igris_desktop.httpx, "post", fake_post)
    igris_desktop.Brain._save_history("what is the weather", "Sunny, sir.")

    assert len(posted) == 1
    url, body, timeout = posted[0]
    assert url.endswith("/v1/igris/history") and timeout
    entries = body["entries"]
    assert [e["role"] for e in entries] == ["user", "igris"]
    assert [e["text"] for e in entries] == ["what is the weather", "Sunny, sir."]
    assert all(e["from"] == "pc" and e["id"].startswith("pc-") for e in entries)


def test_desktop_voice_turn_skips_empty_reply(monkeypatch):
    posted = []
    monkeypatch.setattr(
        igris_desktop.httpx,
        "post",
        lambda *a, **k: posted.append(True),
    )
    igris_desktop.Brain._save_history("hello", "   ")
    assert posted == []
