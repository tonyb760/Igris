"""Voice identification: Igris answers only its owner's voice.

On first start (or "learn my voice") the owner talks three times; Igris keeps
a voiceprint (the average speaker embedding) in ~/.igris/voiceid/. After that
every utterance is compared with it, and other voices (its own echo, the TV,
other people) are ignored.

Model: WeSpeaker ResNet34 trained on VoxCeleb (CC BY 4.0), run with onnxruntime.
Input is 80-band Kaldi-style log-mel filterbanks, computed here with numpy.
Without the model or a voiceprint, everyone is let through (the feature is off).
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache

import numpy as np

from igris.core.paths import get_config_dir

log = logging.getLogger("igris.voice_id")
DIR = get_config_dir() / "voiceid"
MODEL = DIR / "voxceleb_resnet34_LM.onnx"
PRINT = DIR / "owner.npy"
# Owner scored 0.36-0.54 live (enrolled in the window, heard by the desktop mic);
# other voices ~0.1. ponytail: one global threshold; tune with IGRIS_VOICE_ID.
THRESHOLD = float(os.environ.get("IGRIS_VOICE_ID", "0.3"))
MIN_SECONDS = 0.8  # shorter clips ("yes", "stop") can't be judged: let them through
SR = 16000
# Read-aloud lines for learning a voice, like phone assistants use.
LINES = [
    "Igris, what's the weather like today?",
    "Igris, open my email and read the latest message.",
    "Igris, set a timer for ten minutes and remind me to stretch.",
]


@lru_cache(maxsize=1)
def _mel_bank() -> np.ndarray:
    """Kaldi's 80 triangular mel filters over 256 FFT bins (20 Hz to 8 kHz)."""

    def mel(f):
        return 1127.0 * np.log(1.0 + np.asarray(f) / 700.0)

    edges = np.linspace(mel(20.0), mel(SR / 2), 82)
    bins = mel(np.arange(256) * SR / 512)
    lo, mid, hi = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    up = (bins - lo) / (mid - lo)
    down = (hi - bins) / (hi - mid)
    return np.maximum(0.0, np.minimum(up, down))  # (80, 256)


def fbank(audio: np.ndarray) -> np.ndarray:
    """(frames, 80) log-mel features, mean-normalized, like Kaldi/WeSpeaker."""
    x = audio.astype(np.float64) * 32768.0
    n = 1 + (len(x) - 400) // 160
    frames = x[np.arange(400)[None, :] + 160 * np.arange(n)[:, None]]
    frames -= frames.mean(axis=1, keepdims=True)
    frames[:, 1:] -= 0.97 * frames[:, :-1].copy()
    frames[:, 0] *= 0.03
    window = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(400) / 399)) ** 0.85
    power = np.abs(np.fft.rfft(frames * window, 512)) ** 2
    feats = np.log(np.maximum(power[:, :256] @ _mel_bank().T, 1.19e-7))
    return (feats - feats.mean(axis=0)).astype(np.float32)


URL = (
    "https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM"
    "/resolve/main/voxceleb_resnet34_LM.onnx"
)
SHA256 = "7bb2f06e9df17cdf1ef14ee8a15ab08ed28e8d0ef5054ee135741560df2ec068"


def ensure_model() -> bool:
    """Download the 26 MB model once (fixed URL, hash-checked). True if present."""
    if MODEL.exists():
        return True
    import hashlib

    import httpx

    try:
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = MODEL.with_suffix(".part")
        r = httpx.get(URL, follow_redirects=True, timeout=120)
        r.raise_for_status()
        tmp.write_bytes(r.content)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != SHA256:
            tmp.unlink()
            log.warning("Voice model download didn't match its checksum")
            return False
        tmp.replace(MODEL)
        return True
    except Exception as exc:
        log.warning("Voice model download failed: %s", exc)
        return False


@lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort

    return ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])


def embed(audio: np.ndarray) -> np.ndarray:
    """Unit-length 256-number voiceprint of one clip (16 kHz float audio)."""
    out = _session().run(None, {"feats": fbank(audio)[None]})[0][0]
    return out / np.linalg.norm(out)


def _profile_path(profile: str | None = "owner"):
    pid = str(profile or "owner").strip() or "owner"
    return PRINT if pid == "owner" else DIR / "profiles" / f"{pid}.npy"


def has_print(profile: str | None = "owner") -> bool:
    try:
        return _profile_path(profile).exists()
    except OSError:
        return False


def enroll(clips: list[np.ndarray], profile: str | None = "owner") -> None:
    """Save a voiceprint: the average of a few clips of that person talking."""
    mean = np.mean([embed(c) for c in clips], axis=0)
    target = _profile_path(profile)
    target.parent.mkdir(parents=True, exist_ok=True)
    np.save(target, mean / np.linalg.norm(mean))
    _prints.cache_clear()
    _owner.cache_clear()


def forget(profile: str | None = "owner") -> bool:
    """Delete a voiceprint (everyone is heard again for that profile)."""
    target = _profile_path(profile)
    had = target.exists()
    target.unlink(missing_ok=True)
    _prints.cache_clear()
    _owner.cache_clear()
    return had


@lru_cache(maxsize=1)
def _prints() -> tuple[tuple[str, np.ndarray], ...]:
    out: list[tuple[str, np.ndarray]] = []
    if PRINT.exists():
        try:
            out.append(("owner", np.load(PRINT)))
        except Exception:
            pass
    pdir = DIR / "profiles"
    if pdir.is_dir():
        for path in sorted(pdir.glob("*.npy")):
            try:
                out.append((path.stem, np.load(path)))
            except Exception:
                pass
    return tuple(out)


@lru_cache(maxsize=1)
def _owner() -> np.ndarray | None:
    return np.load(PRINT) if PRINT.exists() else None


def active() -> bool:
    return MODEL.exists() and bool(_prints())


def _speech_seconds(audio: np.ndarray) -> float:
    """Seconds of actual voice: a short "yes" in a 1.5 s clip is mostly silence, and
    judging the silence rejected the owner. ponytail: 20 ms frames above 15% of the
    loudest frame; a VAD model if this misjudges noisy rooms."""
    frames = audio[: len(audio) // 320 * 320].reshape(-1, 320)
    if not len(frames):
        return 0.0
    rms = np.sqrt((frames.astype(np.float64) ** 2).mean(axis=1))
    return float((rms > 0.15 * rms.max()).sum() * 0.02) if rms.max() > 0 else 0.0


def score(audio: np.ndarray, profile: str | None = "owner") -> float | None:
    """Similarity to one profile (about -1..1), or None when it can't be judged."""
    if not MODEL.exists() or _speech_seconds(audio) < MIN_SECONDS:
        return None
    target = _profile_path(profile)
    if not target.exists():
        return None
    try:
        other = np.load(target)
    except Exception:
        return None
    return float(embed(audio) @ other)


def identify(audio: np.ndarray) -> dict | None:
    """Best matching enrolled profile for *audio*, or None when it isn't any of them.
    When voice ID is off or the clip is too short to judge, default to the owner."""
    try:
        if not active():
            return {
                "id": "owner",
                "name": "Owner",
                "role": "owner",
                "score": None,
                "default": True,
            }
        if _speech_seconds(audio) < MIN_SECONDS:
            return {
                "id": "owner",
                "name": "Owner",
                "role": "owner",
                "score": None,
                "short": True,
            }
        vector = embed(audio)
        best_id, best_score = None, -9.9
        for pid, print_vec in _prints():
            s = float(vector @ print_vec)
            if s > best_score:
                best_id, best_score = pid, s
        log.info(
            "Voice match: %s score %.2f (threshold %.2f)",
            best_id,
            best_score,
            THRESHOLD,
        )
        if best_id is None or best_score < THRESHOLD:
            return None
        info = {
            "id": best_id,
            "name": best_id.title(),
            "role": "owner" if best_id == "owner" else "member",
        }
        try:
            from igris.server import profiles

            found = profiles.find_profile(best_id)
            if found:
                info.update(name=found["name"], role=found["role"])
        except Exception:
            pass
        info["score"] = best_score
        return info
    except Exception as exc:  # a broken model must never make Igris deaf
        log.warning("Voice ID failed: %s", exc)
        return {
            "id": "owner",
            "name": "Owner",
            "role": "owner",
            "score": None,
            "default": True,
        }


def is_owner(audio: np.ndarray) -> bool:
    """True when the voice is recognised (or voice ID is off)."""
    return identify(audio) is not None
