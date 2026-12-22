"""Igris's voice: a deep Edge neural voice plus a metallic, layered effect.

Used by the desktop app, the HUD (/v1/igris/speak) and Telegram voice notes.
ponytail: plain numpy/scipy filters (comb + doubling + ring mod), no DSP library.
Tune with IGRIS_VOICE / IGRIS_PITCH / IGRIS_FX (0 = clean, 1 = default, 2 = heavy).
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

VOICE = os.environ.get("IGRIS_VOICE", "en-US-ChristopherNeural")
_VOICE_ENGINES = ("igris", "kokoro", "browser")
_LANGUAGES = (
    "en-IN",
    "en-GB",
    "en-US",
    "hi-IN",
    "fr-FR",
    "es-ES",
    "it-IT",
    "de-DE",
)
_REPLY_STYLES = ("short", "detailed")
_STT_ACCURACY = ("fast", "accurate")
_PREF_FIELDS = (
    "engine",
    "igris_voice",
    "kokoro_voice",
    "speed",
    "language",
    "call_me",
    "reply_style",
    "stt_accuracy",
)
_PREF_CACHE: dict[str, Any] | None = None
PITCH = os.environ.get("IGRIS_PITCH", "-12Hz")
RATE = os.environ.get("IGRIS_RATE", "-6%")
# Hindi (Devanagari) read by an English voice comes out mangled: it gets a Hindi voice.
HINDI_VOICE = os.environ.get("IGRIS_HINDI_VOICE", "hi-IN-MadhurNeural")
# Hindi in Latin letters ("haan sir, koi aur baat") too: the model often writes it that
# way, and the Hindi voice reads it far better (Whisper check: 0.97 vs 0.78 match).
# ponytail: a word list, not a language model; grow it from what Igris actually says.
_HINGLISH = set(
    "hai hain tha thi nahi nahin kya kyun kyon haan aur toh bhi abhi kuch koi baat kar karo "
    "karna karenge karunga raha rahi rahe gaya gayi bolo batao theek thik accha acha aap tum "
    "mujhe aapka aapki aapko kaise kaisa kab kahan yeh woh mein ka ki ke ko se ne lekin "
    "kyunki bahut zyada thoda thodi chahiye sakta sakte hoga hogi baad pehle aaj kal".split()
)


def is_hindi(text: str) -> bool:
    """Devanagari, or mostly Hindi words written in Latin letters."""
    if re.search("[\u0900-\u097f]", text):
        return True
    words = re.findall(r"[a-z]+", text.lower())
    hits = sum(w in _HINGLISH for w in words)
    return hits >= 2 and hits >= 0.25 * len(words)


def _pref_path() -> Path:
    from igris.core.paths import get_config_dir

    return get_config_dir() / "voice.json"


def _voice_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        return ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,64}", name):
        raise ValueError("Unknown voice name")
    return name


def _default_preference() -> dict[str, Any]:
    return {
        "engine": "igris",
        "igris_voice": VOICE,
        "kokoro_voice": "bm_george",
        "speed": 1.0,
        "language": "en-IN",
        "call_me": "sir",
        "reply_style": "short",
        "stt_accuracy": "fast",
    }


def _clean_call_me(value: str) -> str:
    cleaned = re.sub(r"[\x00-\x1f\x7f]", "", str(value or "")).strip()
    return cleaned[:32]


def _load_preference() -> dict[str, Any]:
    """Load and validate the persisted preference (+ optional voice_packs)."""
    global _PREF_CACHE
    if _PREF_CACHE is not None:
        return dict(_PREF_CACHE)
    pref = _default_preference()
    try:
        data = json.loads(_pref_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if isinstance(data, dict):
        engine = str(data.get("engine") or "igris").strip().lower()
        if engine in _VOICE_ENGINES:
            pref["engine"] = engine
        for key in ("igris_voice", "kokoro_voice"):
            try:
                value = _voice_name(str(data.get(key) or ""))
                if value:
                    pref[key] = value
            except ValueError:
                pass
        try:
            pref["speed"] = max(0.7, min(1.5, float(data.get("speed", 1.0))))
        except (TypeError, ValueError):
            pass
        language = str(data.get("language") or "").strip()
        if language in _LANGUAGES:
            pref["language"] = language
        if "call_me" in data:
            pref["call_me"] = _clean_call_me(str(data.get("call_me") or ""))
        reply_style = str(data.get("reply_style") or "").strip().lower()
        if reply_style in _REPLY_STYLES:
            pref["reply_style"] = reply_style
        stt_accuracy = str(data.get("stt_accuracy") or "").strip().lower()
        if stt_accuracy in _STT_ACCURACY:
            pref["stt_accuracy"] = stt_accuracy
        packs = data.get("voice_packs")
        if isinstance(packs, list):
            pref["voice_packs"] = [str(p) for p in packs]
    _PREF_CACHE = pref
    return dict(pref)


def _save_preference(pref: dict[str, Any]) -> None:
    path = _pref_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(pref, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        raise ValueError(f"Could not save voice preference: {exc}") from exc


def get_voice_preference() -> dict[str, Any]:
    """The HUD/desktop shared voice selection (persisted in ~/.igris/voice.json)."""
    pref = _load_preference()
    return {key: pref[key] for key in _PREF_FIELDS if key in pref}


def set_voice_preference(
    engine: str = "igris",
    igris_voice: str = "",
    kokoro_voice: str = "",
    speed: float = 1.0,
    *,
    language: str | None = None,
    call_me: str | None = None,
    reply_style: str | None = None,
    stt_accuracy: str | None = None,
) -> dict[str, Any]:
    """Save the selected voice engine/voices/speed for the HUD and desktop app."""
    global _PREF_CACHE
    pref = _load_preference()
    eng = (engine or "igris").strip().lower()
    if eng not in _VOICE_ENGINES:
        raise ValueError("Unknown voice engine")
    if igris_voice.strip():
        pref["igris_voice"] = _voice_name(igris_voice)
    if kokoro_voice.strip():
        pref["kokoro_voice"] = _voice_name(kokoro_voice)
    pref["engine"] = eng
    try:
        pref["speed"] = max(0.7, min(1.5, float(speed)))
    except (TypeError, ValueError):
        pass
    if language is not None:
        lang = str(language).strip()
        if lang not in _LANGUAGES:
            raise ValueError("Unknown language")
        pref["language"] = lang
    if call_me is not None:
        pref["call_me"] = _clean_call_me(call_me)
    if reply_style is not None:
        style = str(reply_style).strip().lower()
        if style not in _REPLY_STYLES:
            raise ValueError("Unknown reply style")
        pref["reply_style"] = style
    if stt_accuracy is not None:
        accuracy = str(stt_accuracy).strip().lower()
        if accuracy not in _STT_ACCURACY:
            raise ValueError("Unknown speech recognition accuracy")
        pref["stt_accuracy"] = accuracy
    _save_preference(pref)
    _PREF_CACHE = pref
    return get_voice_preference()


def get_enabled_packs() -> list[str]:
    """Enabled voice packs from voice.json; missing means all packs (legacy)."""
    from igris import voice_catalog

    return voice_catalog.enabled_pack_ids(_load_preference().get("voice_packs"))


def set_enabled_packs(packs: list[str]) -> list[str]:
    """Persist the enabled voice packs (keeps engine/voice/language settings)."""
    global _PREF_CACHE
    from igris import voice_catalog

    selected = voice_catalog.normalize_packs(packs)
    pref = _load_preference()
    pref["voice_packs"] = selected
    _save_preference(pref)
    _PREF_CACHE = pref
    return selected


def _comb_fallback(x: np.ndarray, delay: int) -> np.ndarray:
    """y[n] = x[n] + 0.5*y[n-delay], vectorized per delay-sized block."""
    y = x.astype(np.float32, copy=True)
    if delay <= 0 or len(x) <= delay:
        return y
    for start in range(delay, len(x), delay):
        end = min(start + delay, len(x))
        width = end - start
        y[start:end] = x[start:end] + 0.5 * y[start - delay : start - delay + width]
    return y


def _lowpass_fallback(x: np.ndarray, sr: int, cutoff: float = 260.0) -> np.ndarray:
    """Windowed-sinc FIR low-pass used when scipy is unavailable."""
    taps = max(3, int(round(sr / cutoff)) | 1)
    n = np.arange(taps, dtype=np.float32) - (taps - 1) / 2
    fc = min(0.49, cutoff / float(sr))
    kernel = 2 * fc * np.sinc(2 * fc * n) * np.hanning(taps)
    total = float(kernel.sum()) or 1.0
    conv = np.convolve(x, kernel / total, mode="full")
    start = (taps - 1) // 2
    return conv[start : start + len(x)].astype(np.float32)


def fx(audio: np.ndarray, sr: int, amount: float | None = None) -> np.ndarray:
    """Metallic resonance + a second, slightly late voice + a faint digital buzz."""
    k = float(os.environ.get("IGRIS_FX", "1")) if amount is None else amount
    x = audio.mean(axis=1) if audio.ndim > 1 else audio
    x = x.astype(np.float32)
    if k <= 0:
        return x
    d = int(sr * 0.0085)  # ~118 Hz comb = hollow metal-mask ring
    try:
        from scipy.signal import butter, lfilter
    except Exception:
        # scipy is optional (ships with the Kokoro extras, not core deps).
        comb = _comb_fallback(x, d)
        low = _lowpass_fallback(x, sr)
    else:
        a = np.zeros(d + 1)
        a[0], a[d] = 1.0, -0.5
        comb = lfilter([1.0], a, x)
        b, a2 = butter(2, 260 / (sr / 2))
        low = lfilter(b, a2, x)
    late = np.concatenate([np.zeros(int(sr * 0.021), np.float32), x])[
        : len(x)
    ]  # layered "many voices"
    t = np.arange(len(x)) / sr
    ring = x * np.sin(2 * np.pi * 46 * t)
    y = x + k * (0.32 * comb + 0.28 * late + 0.55 * low + 0.12 * ring)
    peak = float(np.max(np.abs(y))) or 1.0
    return (y / peak * 0.9).astype(np.float32)


def warm() -> None:
    """Import the voice libraries in the background so the first reply isn't late.

    scipy.signal alone took ~40 s to import on a busy PC, and the HUD waited on
    it before speaking the first sentence after every server start.
    """

    def load() -> None:
        import edge_tts  # noqa: F401
        import soundfile  # noqa: F401

        try:
            import scipy.signal  # noqa: F401
        except Exception:
            pass  # optional: fx() falls back to pure numpy

    threading.Thread(target=load, name="igris-voice-warm", daemon=True).start()


def synth(text: str, voice: str | None = None) -> tuple[np.ndarray, int]:
    """Text -> (mono float32 audio with the Igris effect, sample rate). Needs internet (Edge TTS)."""
    import edge_tts
    import soundfile as sf

    async def grab() -> bytes:
        buf = b""
        async for chunk in edge_tts.Communicate(
            text,
            HINDI_VOICE if is_hindi(text) else voice or VOICE,
            rate=RATE,
            pitch=PITCH,
        ).stream():
            if chunk["type"] == "audio":
                buf += chunk["data"]
        return buf

    data = b""
    last_exc: Exception | None = None
    for attempt in range(3):  # Edge TTS occasionally returns NoAudioReceived transiently
        try:
            data = asyncio.run(grab())
            if data:
                break
            last_exc = RuntimeError("Edge voice returned no audio")
        except Exception as exc:  # noqa: BLE001 - retry transient network/service failures
            last_exc = exc
        if attempt < 2:
            time.sleep(0.4 * (attempt + 1))
    if not data:
        raise last_exc or RuntimeError("Edge voice returned no audio")
    data, sr = sf.read(io.BytesIO(data), dtype="float32")
    return fx(data, sr), sr


def wav_bytes(
    audio: np.ndarray, sr: int, fmt: str = "WAV", subtype: str | None = None
) -> bytes:
    import soundfile as sf

    out = io.BytesIO()
    sf.write(out, audio, sr, format=fmt, subtype=subtype)
    return out.getvalue()


if __name__ == "__main__":
    import sys

    sr = 24000
    tone = np.sin(2 * np.pi * 220 * np.arange(sr) / sr).astype(np.float32) * 0.5
    y = fx(tone, sr)
    assert (
        y.shape == tone.shape and np.max(np.abs(y)) <= 0.91 and not np.allclose(y, tone)
    )
    assert np.allclose(fx(tone, sr, 0), tone)
    assert is_hindi("Haan, sir, Vishal sir ne kiya hai. Koi aur baat?")
    assert is_hindi(
        "Aaj Hyderabad mein clear sky hai, temperature 23.7°C aur feels like 24.9°C."
    )
    assert is_hindi("नमस्ते सर")
    assert not is_hindi("It's 12:26 AM. Your latest email is from GitHub.")
    assert not is_hindi("Open my email and read the latest message to me.")
    print("igris fx ok")
    if len(sys.argv) > 1:  # python -m igris.igris_voice out.wav "text"
        a, r = synth(
            sys.argv[2] if len(sys.argv) > 2 else "I am Igris. How can I help, sir?"
        )
        open(sys.argv[1], "wb").write(wav_bytes(a, r))
        print("wrote", sys.argv[1])
