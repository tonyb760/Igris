"""Desktop wake-word hardening: ignore clicks and confirm candidates with base.en."""

from __future__ import annotations

import numpy as np
import pytest

igris_desktop = pytest.importorskip("igris.igris_desktop")

WAKE_CFG = {"phrase": "Igris", "aliases": ["igris", "egress"]}


def test_voice_frames_ignores_clicks_and_counts_speech():
    quiet = [np.full(1280, 100, dtype=np.int16) for _ in range(6)]
    assert igris_desktop._voice_frames(quiet, 100.0) == 0

    click = [np.full(1280, 100, dtype=np.int16) for _ in range(6)]
    click[2] = np.full(1280, 2000, dtype=np.int16)
    assert igris_desktop._voice_frames(click, 100.0) == 1

    speech = [np.full(1280, 2000, dtype=np.int16) for _ in range(5)]
    assert igris_desktop._voice_frames(speech, 100.0) == 5


class _Seg:
    def __init__(self, text: str) -> None:
        self.text = text


class _FakeStt:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def transcribe(self, audio, **kwargs):
        self.calls += 1
        return [_Seg(self.text)], None


def test_confirm_wake_rejects_tiny_model_noise_hallucination():
    stt = _FakeStt("Thank you.")
    audio = np.zeros(16000, dtype=np.float32)
    assert not igris_desktop.Ears.confirm_wake(stt, audio, WAKE_CFG, "Igris")
    assert stt.calls == 1


def test_confirm_wake_accepts_real_wake_and_skips_non_candidates():
    stt = _FakeStt("Igris, what's the weather?")
    audio = np.zeros(16000, dtype=np.float32)
    assert igris_desktop.Ears.confirm_wake(stt, audio, WAKE_CFG, "Igris")
    assert igris_desktop.Ears.confirm_wake(stt, audio, WAKE_CFG, "hello there") is False
    assert stt.calls == 1


def test_confirm_wake_fails_closed_on_stt_error():
    class _Broken:
        def transcribe(self, audio, **kwargs):
            raise RuntimeError("model not loaded")

    audio = np.zeros(16000, dtype=np.float32)
    assert not igris_desktop.Ears.confirm_wake(_Broken(), audio, WAKE_CFG, "Igris")
