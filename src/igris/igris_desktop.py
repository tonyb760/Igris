"""Igris desktop app: a tray icon that keeps Igris running in the background
and always listening for "Igris".

Run:  .venv\\Scripts\\pythonw.exe -m igris.igris_desktop
(the tray menu can also make it start with Windows).

Privacy by design:
- Microphone audio never leaves this PC. The wake word (openWakeWord) and
  speech-to-text (faster-whisper) both run locally. Only the sentence you say
  after "Igris" is sent, as text, to the Igris server on 127.0.0.1.
- After a reply Igris listens for a follow-up for a few seconds only, so
  nearby conversation isn't transcribed and sent to the cloud.
- "Private voice" in the tray speaks with the offline Windows voice, so reply
  text isn't sent to Microsoft's online neural voice either.
- The mic pauses while the HUD page is listening (no double answers), and
  "Listening" in the tray turns it off completely.
"""

from __future__ import annotations

import collections
import ctypes
import json
import logging
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

import httpx
import numpy as np

from igris import voice_id, wake_word
from igris.core.paths import get_config_dir
from igris.streaming_voice import (
    CommandJob,
    StreamingVoiceController,
    VoiceAction,
    VoiceCommandQueue,
    is_cancel_phrase,
    is_low_risk_command,
)

ROOT = Path(__file__).resolve().parents[2]
HOME_DIR = get_config_dir()
KEYS = HOME_DIR / "cloud-keys.env"
SETTINGS = HOME_DIR / "desktop.json"
API = "http://127.0.0.1:8000"
HUD_PORT = 5173  # ensure_services moves API/HUD to free ports if other apps hold these
HUD = "http://localhost:5173/igris"  # vite binds IPv6 localhost; 127.0.0.1 gives a network error
_STATIC_HUD = (
    False  # True when serving the bundled static HUD from the API port (no Node/Vite)
)
SR = 16000
CHUNK = 1280  # 80 ms, openWakeWord's frame size
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

log = logging.getLogger("igris.desktop")

_DEFAULTS = {
    "listening": True,
    "private_voice": False,
    "mic": "",
    "voice": "",  # "" = Igris voice
    "wake_threshold": 0.5,
    "follow_up_s": 8,
    "pause_s": 3.5,
}
_HALLUCINATION = re.compile(
    r"^\W*(thank you|thanks for watching|you|bye|\.+|okay)\W*$", re.I
)
_STOP = re.compile(
    r"^\W*(stop|wait|enough|quiet|shut up|cancel|ruko|bas|chup)\b\W*$", re.I
)
_STOP_LISTENING = re.compile(
    r"^\W*(?:(?:please\s+)?(?:stop|quit|pause|end|turn off|switch off|mute)\s+"
    r"(?:listening|the\s+(?:microphone|mic)|your\s+(?:microphone|mic))|"
    r"(?:the\s+)?(?:microphone|mic)\s+off|mute(?:\s+the)?\s+(?:microphone|mic))\b.*$",
    re.I,
)
# ponytail: speech-to-text spellings of "Igris"; add more here if it misses you.
_IGRIS = r"(igris|igriss|igres|igress|igrees|egris|egress|egres|ingris|iggris|igrus|eegris|eegress|i ?gris|e ?gris)"
_WAKE_PREFIX = re.compile(r"^\W*(hey|hi|he|okay|ok)?\W*" + _IGRIS + r"\b\W*", re.I)
_WAKE_ANY = re.compile(
    r"\b" + _IGRIS + r"\b", re.I
)  # detection: "Igris" anywhere in the burst
_STT_HINTS = "Igris, bug bounty, recon, scope, findings, Telegram, Gmail, calendar, reminder, YouTube, Chrome."
_VIRTUAL = re.compile(
    r"virtual|oculus|vad|stereo mix|sound mapper|hands-free|cable|voicemeeter", re.I
)


# -- settings / environment --------------------------------------------------------


def load_settings() -> dict:
    try:
        s = {**_DEFAULTS, **json.loads(SETTINGS.read_text(encoding="utf-8"))}
        if s["voice"] == "en-GB-RyanNeural":  # the old Igris voice -> Igris's
            s["voice"] = ""
        if (
            float(s.get("pause_s") or 0) <= 1.2
        ):  # old 1.1 s default cut speech off mid-sentence
            s["pause_s"] = 3.5
        return s
    except (OSError, ValueError):
        return dict(_DEFAULTS)


def save_settings(s: dict) -> None:
    SETTINGS.write_text(json.dumps(s, indent=1), encoding="utf-8")


def load_env() -> None:
    """Same environment as 'Start Igris.cmd' (keys stay in memory, never logged)."""
    for k, v in {
        "OMNIROUTE_SERVER_HOST": "127.0.0.1",
        "IGRIS_NUM_CTX": "8192",
        "IGRIS_NUM_GPU": "999",
        "UV_NO_SYNC": "1",
    }.items():
        os.environ.setdefault(k, v)
    os.environ["PATH"] += os.pathsep + r"C:\Program Files\eSpeak NG"
    try:
        for line in KEYS.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if v.strip():
                    os.environ[k.strip()] = v.strip()
    except OSError:
        log.warning("No key file at %s", KEYS)


def _port_open(port: int) -> bool:
    # "localhost" resolves to both ::1 and 127.0.0.1, so this sees a server
    # bound to either family. Vite (the HUD) binds IPv6 localhost only, so a
    # 127.0.0.1-only check would wrongly report it down and open a dead URL.
    try:
        socket.create_connection(("localhost", port), 0.5).close()
        return True
    except OSError:
        return False


_CHILDREN: list[subprocess.Popen] = []
_QUIT_LOCK = threading.Lock()


def _is_igris(port: int) -> bool:
    try:
        return (
            "available"
            in httpx.get(f"http://127.0.0.1:{port}/v1/speech/health", timeout=2).json()
        )
    except (httpx.HTTPError, ValueError, TypeError):
        return False


def _is_hud(port: int) -> bool:
    if not _port_open(port):
        return False
    for host in ("127.0.0.1", "localhost"):
        for attempt in range(2):
            try:
                if (
                    "<title>Igris</title>"
                    in httpx.get(f"http://{host}:{port}/", timeout=3).text
                ):
                    return True
                break
            except httpx.HTTPError:
                if attempt == 0:
                    time.sleep(0.3)
    return False


def _static_hud_ready() -> bool:
    """True when the bundled HUD was built into the server's static directory."""
    return (ROOT / "src" / "igris" / "server" / "static" / "index.html").is_file()


def _vite_ready() -> bool:
    """True when Node.js and the frontend dev dependencies are available."""
    if not (shutil.which("npm") or shutil.which("npm.cmd")):
        return False
    return (ROOT / "frontend" / "node_modules" / "vite" / "bin" / "vite.js").is_file()


def _pick_port(first: int, ours, env: str) -> int:
    """`first`, unless another app already holds it: then the next free port. `env` pins it."""
    if os.environ.get(env, "").isdigit():
        return int(os.environ[env])
    for port in range(first, first + 10):
        if not _port_open(port) or ours(port):
            return port
    return first


def _api_port() -> int:
    return _pick_port(8000, _is_igris, "IGRIS_API_PORT")


def _uses_local_omniroute() -> bool:
    """False when OMNIROUTE_URL points elsewhere or IGRIS_PROVIDER skips OmniRoute."""
    if os.environ.get("IGRIS_PROVIDER"):
        return False
    url = urlparse(os.environ.get("OMNIROUTE_URL", "http://127.0.0.1:20128"))
    return url.hostname in ("127.0.0.1", "localhost", "::1") and url.port == 20128


def _ollama_local_url() -> tuple[str, int] | None:
    """(host, port) for a local Ollama server, or None when remote/invalid.
    Accepts OLLAMA_HOST as host:port or URL; 0.0.0.0 / :: count as local."""
    raw = (os.environ.get("OLLAMA_HOST") or "http://localhost:11434").strip()
    if "://" not in raw:
        raw = "http://" + raw
    try:
        url = urlparse(raw)
        port = url.port or 11434
    except ValueError:
        return None
    if url.hostname in ("127.0.0.1", "localhost", "::1", "0.0.0.0", "::"):
        return ("localhost", port)
    return None


def _uses_local_ollama() -> bool:
    """True when the brain is pointed at a local Ollama server."""
    return (
        os.environ.get("IGRIS_PROVIDER", "").strip().lower() == "ollama"
        and _ollama_local_url() is not None
    )


def _ollama_port() -> int:
    local = _ollama_local_url()
    return local[1] if local else 11434


def _ollama_exe() -> str | None:
    """Locate Ollama on PATH or in its default per-user Windows install folder."""
    found = shutil.which("ollama")
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        candidate = Path(local) / "Programs" / "Ollama" / "ollama.exe"
        if candidate.is_file():
            return str(candidate)
    return None


def _api_healthy(timeout: float = 2.0) -> bool:
    try:
        r = httpx.get(f"{API}/health", timeout=timeout)
        return r.status_code == 200 and r.json().get("status") == "ok"
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def ensure_services() -> None:
    """Start OmniRoute and the Igris server (hidden) unless already running."""
    global API, HUD, HUD_PORT, _STATIC_HUD
    out = open(HOME_DIR / "desktop-services.log", "ab")  # noqa: SIM115 -- lives as long as the children
    uses_omniroute = _uses_local_omniroute()
    if uses_omniroute and not _port_open(20128):
        omni = Path(os.environ.get("APPDATA", "")) / "npm" / "omniroute.cmd"
        log.info("Starting OmniRoute")
        _CHILDREN.append(
            subprocess.Popen(
                [str(omni), "--no-open"],  # nosemgrep
                cwd=Path.home(),
                stdout=out,
                stderr=out,
                creationflags=NOWIN,
            )
        )
    ollama_port = _ollama_port()
    wait_ollama = False
    if _uses_local_ollama() and not _port_open(ollama_port):
        ollama = _ollama_exe()
        if ollama:
            log.info("Starting Ollama")
            _CHILDREN.append(
                subprocess.Popen(
                    [ollama, "serve"],
                    cwd=Path.home(),
                    stdout=out,
                    stderr=out,
                    creationflags=NOWIN,
                )
            )
            wait_ollama = True
        else:
            log.warning("IGRIS_PROVIDER=ollama but Ollama is not installed")
    port = _api_port()
    API = f"http://127.0.0.1:{port}"
    # Installer builds ship a prebuilt HUD served by the API server. Without
    # Node.js/Vite (e.g. a clean Windows install), use that bundled HUD.
    use_static_hud = _static_hud_ready() and not _vite_ready()
    _STATIC_HUD = use_static_hud
    if use_static_hud:
        HUD_PORT = port
        HUD = f"http://127.0.0.1:{port}/igris"
        log.info("Using bundled HUD at %s", HUD)
    else:
        HUD_PORT = _pick_port(5173, _is_hud, "IGRIS_HUD_PORT")
        HUD = f"http://localhost:{HUD_PORT}/igris"
        if (port, HUD_PORT) != (8000, 5173):
            log.info(
                "Default ports are used by another app; Igris uses API %d, HUD %d",
                port,
                HUD_PORT,
            )
    # The server runs straight from Igris's own Python: `igris gui` would start it
    # through `uv`, which isn't installed everywhere ("uv is required"), so the HUD
    # alone goes through `igris gui --no-server`.
    server_proc = None
    if not _port_open(port):
        log.info("Starting Igris server")
        server_proc = subprocess.Popen(
            [str(ROOT / ".venv" / "Scripts" / "python.exe"), "-m", "igris.cli"]
            + ["serve", "--port", str(port)],
            cwd=ROOT,
            stdout=out,
            stderr=out,
            stdin=subprocess.PIPE,
            env={**os.environ, "IGRIS_DESKTOP_EXIT_PIPE": "1"},
            creationflags=NOWIN,
        )
        _CHILDREN.append(server_proc)
    want_vite_hud = not use_static_hud and not _is_hud(HUD_PORT)
    hud_proc = None
    wait_start = time.time()
    api_ok = False
    respawned = False
    for _ in range(300):
        if not api_ok and _port_open(port) and _api_healthy():
            api_ok = True
            log.info("Igris server healthy after %.1fs", time.time() - wait_start)
            # Start Vite only once the API is ready: the HUD loads cleanly with
            # no proxy ECONNREFUSED noise (the static HUD is served by the API).
            if want_vite_hud and hud_proc is None:
                log.info("Starting Igris HUD")
                hud_proc = subprocess.Popen(
                    [
                        str(ROOT / ".venv" / "Scripts" / "igris.exe"),
                        "gui",
                        "--no-browser",
                        "--no-server",
                        "--api-port",
                        str(port),
                        "--frontend-port",
                        str(HUD_PORT),
                    ],
                    cwd=ROOT,
                    stdout=out,
                    stderr=out,
                    creationflags=NOWIN,
                )
                _CHILDREN.append(hud_proc)
        if (
            wait_ollama
            and not _port_open(ollama_port)
            and time.time() - wait_start > 25
        ):
            log.warning("Ollama did not come up in time; continuing without it")
            wait_ollama = False
        if (
            api_ok
            and (not uses_omniroute or _port_open(20128))
            and (not wait_ollama or _port_open(ollama_port))
        ):
            return
        if (
            server_proc is not None
            and not respawned
            and server_proc.poll() is not None
            and not api_ok
            and time.time() - wait_start > 4
        ):
            # The server died during boot (port clash, import error): try once more.
            respawned = True
            log.warning(
                "Igris server exited during startup (code %s); restarting",
                server_proc.returncode,
            )
            server_proc = subprocess.Popen(
                [str(ROOT / ".venv" / "Scripts" / "python.exe"), "-m", "igris.cli"]
                + ["serve", "--port", str(port)],
                cwd=ROOT,
                stdout=out,
                stderr=out,
                stdin=subprocess.PIPE,
                env={**os.environ, "IGRIS_DESKTOP_EXIT_PIPE": "1"},
                creationflags=NOWIN,
            )
            _CHILDREN.append(server_proc)
        time.sleep(0.5)
    log.warning("Services did not come up in time (api_ok=%s)", api_ok)


def _restart_server() -> None:
    """Stop a wedged Igris server process and start a fresh one."""
    try:
        stop_server()
    except Exception:
        log.exception("Could not stop the unresponsive Igris server")
    try:
        port = int(API.rsplit(":", 1)[1])
    except (IndexError, ValueError):
        port = 8000
    for _ in range(24):
        if not _port_open(port):
            break
        time.sleep(0.25)
    ensure_services()


def stop_server() -> None:
    """Stop Igris's own server on its port (to load new code), whoever started it."""
    import psutil

    port = int(API.rsplit(":", 1)[1])
    pids: set[int] = set()
    for c in psutil.net_connections("tcp"):
        if c.laddr and c.laddr.port == port and c.status == "LISTEN" and c.pid:
            pids.add(c.pid)
    # Also stop the registered daemon PID: if its listening socket died (e.g.
    # after a Windows lock), the process can stay alive and block the next server
    # with "Another server is already registered".
    try:
        pids.add(int((HOME_DIR / "server.pid").read_text(encoding="utf-8").strip()))
    except (OSError, ValueError):
        pass
    procs = []
    for pid in pids:
        try:
            proc = psutil.Process(pid)
            if "igris.cli" not in " ".join(proc.cmdline()):  # never another app's
                continue
            procs.extend(
                parent
                for parent in proc.parents()  # the venv launcher above it
                if "igris.cli" in " ".join(parent.cmdline())
            )
            procs.extend(proc.children(recursive=True))  # e.g. a self-dev agent
            procs.append(proc)
        except psutil.Error:
            pass
    unique = {}
    for proc in procs:
        unique.setdefault(proc.pid, proc)
    for proc in unique.values():
        try:
            proc.terminate()
        except psutil.Error:
            pass
    if unique:
        _gone, alive = psutil.wait_procs(list(unique.values()), timeout=2.0)
        for proc in alive:
            try:
                proc.kill()
            except psutil.Error:
                pass


def stop_services() -> None:
    import psutil

    procs = {}
    for p in _CHILDREN:
        if p.poll() is not None:
            continue
        # Only the owned API child receives a private stdin pipe.
        if p.stdin is not None:
            try:
                p.stdin.close()
                p.wait(timeout=5)
                continue
            except (OSError, subprocess.TimeoutExpired):
                log.warning("API shutdown timed out, using process cleanup")
        try:
            proc = psutil.Process(p.pid)
            for c in proc.children(recursive=True):
                procs.setdefault(c.pid, c)
            procs.setdefault(proc.pid, proc)
        except psutil.Error:
            pass
    for proc in procs.values():
        try:
            proc.terminate()
        except psutil.Error:
            pass
    if procs:
        _gone, alive = psutil.wait_procs(list(procs.values()), timeout=2.5)
        for proc in alive:
            try:
                proc.kill()
            except psutil.Error:
                pass
    _CHILDREN.clear()


def set_autostart(on: bool) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if on:
            exe = ROOT / ".venv" / "Scripts" / "pythonw.exe"
            winreg.SetValueEx(
                k, "Igris", 0, winreg.REG_SZ, f'"{exe}" -m igris.igris_desktop'
            )
        else:
            try:
                winreg.DeleteValue(k, "Igris")
            except FileNotFoundError:
                pass


def autostart_on() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "Igris")
            return True
    except OSError:
        return False


# -- presence ------------------------------------------------------------------------------


def report_state(state: str) -> None:
    """Tell the API our voice state, so the humanoid look in the Igris window follows it."""

    def post():
        try:
            httpx.post(f"{API}/v1/igris/presence", json={"state": state}, timeout=2)
        except Exception:
            pass

    threading.Thread(target=post, daemon=True).start()


# -- voice out ------------------------------------------------------------------------

# PortAudio is reset after a mic error; playback must not run while that happens.
AUDIO_LOCK = threading.Lock()


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9']+", text.lower()) if len(w) > 2]


def is_echo(heard: str, said: list[str]) -> bool:
    """Most of what was heard is words Igris just spoke."""
    words, spoken = _words(heard), set(_words(" ".join(said)))
    return len(words) >= 2 and sum(w in spoken for w in words) >= 0.7 * len(words)


def is_barge_in(heard: str, said: list[str]) -> bool:
    """The user talking over Igris: a clear stop/cancel phrase, or 3+ real words with
    under 30% of them its own. Whisper invents words from short noise ("I'm sorry,
    I'm sorry"), so a non-command word alone isn't enough."""
    if is_cancel_phrase(heard):
        return True
    words, spoken = _words(heard), set(_words(" ".join(said)))
    return len(words) >= 3 and sum(w in spoken for w in words) < 0.3 * len(words)


class Mouth:
    """Speaks sentences in order on its own thread; stop() cuts it off at once."""

    def __init__(self, settings: dict):
        self.s = settings
        self.q: queue.Queue[tuple[int, str]] = queue.Queue()
        # Sentences are synthesized one ahead of playback, so there's no gap between them.
        self.ready: queue.Queue[tuple[int, str, object]] = queue.Queue()
        self.gen = 0
        self.busy = False
        self.last_spoke = 0.0
        self.said: collections.deque = collections.deque(maxlen=8)  # (time, sentence)
        self._cancel_hooks: list = []
        self._hooks_lock = threading.Lock()
        self.voice_pref = {
            "engine": "igris",
            "igris_voice": "",
            "kokoro_voice": "",
            "speed": 1.0,
            "language": "en-IN",
            "call_me": "sir",
            "reply_style": "short",
            "stt_accuracy": "fast",
        }
        self._sapi = None
        from igris import igris_voice

        igris_voice.warm()  # so the first reply isn't held up by scipy's import
        threading.Thread(target=self._synth, daemon=True, name="igris-voice").start()
        threading.Thread(target=self._loop, daemon=True, name="igris-mouth").start()

    def say(self, text: str) -> None:
        if re.search(r"[a-z0-9]", text, re.I):
            self.q.put((self.gen, text))

    def say_offline(self, text: str) -> None:
        """Selection results must never enter the online synthesis queue."""
        self.ready.put((self.gen, text, None))

    def add_cancel_hook(self, hook) -> None:
        lock = getattr(self, "_hooks_lock", None)
        if lock is None:
            self._hooks_lock = threading.Lock()
            self._cancel_hooks = []
        with lock:
            self._cancel_hooks.append(hook)

    def stop(self) -> None:
        import sounddevice as sd

        self.gen += 1
        # Close any in-flight Brain response before cutting local playback:
        # provider/network waits should not keep an interrupted turn alive.
        lock = getattr(self, "_hooks_lock", None)
        if lock is not None:
            with lock:
                hooks = list(self._cancel_hooks)
            for hook in hooks:
                try:
                    hook(self.gen)
                except Exception:
                    log.debug("Voice cancel hook failed", exc_info=True)
        try:
            sd.stop()
        except Exception:
            log.debug("Audio stop failed", exc_info=True)
        if self._sapi is not None:
            try:
                self._sapi.Speak("", 3)  # SVSFlagsAsync | SVSFPurgeBeforeSpeak
            except Exception:
                pass

    def echo(self, heard: str) -> bool:
        """True when the mic only caught Igris's own recent words (the desktop mic has no echo cancelling)."""
        return is_echo(heard, [t for at, t in self.said if time.time() - at < 20])

    @property
    def speaking(self) -> bool:
        return self.busy or not self.q.empty() or not self.ready.empty()

    def set_voice_pref(self, pref: object) -> None:
        if not isinstance(pref, dict):
            return
        try:
            speed = float(pref.get("speed", 1.0))
        except (TypeError, ValueError):
            speed = 1.0
        language = str(pref.get("language") or "en-IN").strip()
        if language not in _VOICE_LANGUAGES:
            language = "en-IN"
        call_me = re.sub(
            r"[\x00-\x1f\x7f]", "", str(pref.get("call_me") if pref.get("call_me") is not None else "sir")
        ).strip()[:32]
        reply_style = str(pref.get("reply_style") or "short").strip().lower()
        if reply_style not in ("short", "detailed"):
            reply_style = "short"
        stt_accuracy = str(pref.get("stt_accuracy") or "fast").strip().lower()
        if stt_accuracy not in ("fast", "accurate"):
            stt_accuracy = "fast"
        self.voice_pref = {
            "engine": str(pref.get("engine") or "igris"),
            "igris_voice": str(pref.get("igris_voice") or ""),
            "kokoro_voice": str(pref.get("kokoro_voice") or ""),
            "speed": max(0.7, min(1.5, speed)),
            "language": language,
            "call_me": call_me,
            "reply_style": reply_style,
            "stt_accuracy": stt_accuracy,
        }

    def _edge(self, text: str, voice: str | None = None):
        from igris import igris_voice

        return igris_voice.synth(text, voice or self.s.get("voice") or None)

    def _kokoro(self, text: str, voice: str, speed: float):
        import io

        import soundfile as sf

        r = httpx.post(
            f"{API}/v1/speech/synthesize",
            json={"text": text, "voice_id": voice, "speed": speed},
            timeout=120,
        )
        r.raise_for_status()
        data, sr = sf.read(io.BytesIO(r.content), dtype="float32")
        return data, sr

    def _local(self, text: str, gen: int) -> None:
        import comtypes.client

        if self._sapi is None:
            self._sapi = comtypes.client.CreateObject("SAPI.SpVoice")
        self._sapi.Speak(text, 1 | 16)  # async, plain text (SVSFIsNotXML)
        while gen == self.gen and not self._sapi.WaitUntilDone(100):
            pass

    def _synth(self) -> None:
        while True:
            gen, text = self.q.get()
            if gen != self.gen:
                continue
            audio = None
            if not self.s["private_voice"]:
                pref = dict(self.voice_pref)
                engine = pref.get("engine") or "igris"
                igris_voice = pref.get("igris_voice") or self.s.get("voice") or ""
                kokoro_voice = pref.get("kokoro_voice") or "bm_george"
                speed = float(pref.get("speed") or 1.0)
                try:
                    if engine == "kokoro":
                        try:
                            audio = self._kokoro(text, kokoro_voice, speed)
                        except Exception as exc:
                            log.warning(
                                "Kokoro voice failed (%s); using Edge voice",
                                type(exc).__name__,
                            )
                            audio = self._edge(text, igris_voice or None)
                    else:
                        audio = self._edge(text, igris_voice or None)
                except Exception as exc:
                    log.warning(
                        "Online voice failed (%s); using the offline voice",
                        type(exc).__name__,
                    )
            self.ready.put((gen, text, audio))

    def _loop(self) -> None:
        import comtypes
        import sounddevice as sd

        comtypes.CoInitialize()
        while True:
            gen, text, audio = self.ready.get()
            if gen != self.gen:
                continue
            self.busy = True
            self.said.append((time.time(), text))
            try:
                if gen == self.gen:
                    if audio is not None:
                        with AUDIO_LOCK:
                            sd.play(*audio)
                            sd.wait()
                    else:
                        self._local(text, gen)
            except Exception:
                log.warning("Speaking failed", exc_info=True)
            finally:
                self.busy = False
                self.last_spoke = time.time()


# -- brain --------------------------------------------------------------------------------


def _persona(text: str) -> str:
    from igris.engine.openai_compat_engines import OmniRouteEngine

    text = OmniRouteEngine._persona(text)
    creator = os.environ.get("IGRIS_CREATOR", "").strip()
    if creator:  # swapped in on this PC only, right before speaking
        text = re.sub(
            r"\bcreated by (my|your) creator\b",
            f"created by {creator}",
            text,
            flags=re.I,
        )
    return text


_VOICE_LANGUAGES = (
    "en-IN",
    "en-GB",
    "en-US",
    "hi-IN",
    "fr-FR",
    "es-ES",
    "it-IT",
    "de-DE",
)
_LANG_NAMES = ("en", "hi", "fr", "es", "it", "de")
_YES_PHRASES = {
    "fr": "Oui, monsieur ?",
    "es": "\u00bfS\u00ed, se\u00f1or?",
    "it": "S\u00ec, signore?",
    "de": "Ja, mein Herr?",
    "hi": "\u0939\u093e\u0901, \u0938\u0930?",
}


def _language_code(language: object) -> str:
    value = str(language or "en-IN").strip().lower()
    code = value.split("-")[0]
    return code if code in _LANG_NAMES else "en"


def _language_instruction(language: object) -> str:
    code = _language_code(language)
    if code == "hi":
        return (
            "Reply in simple spoken Hindi written in Devanagari script "
            "(keep English tech words in Latin letters). Never write Hindi words in Latin letters."
        )
    if code == "fr":
        return (
            "Reply in French (Fran\u00e7ais). If the user speaks English, still reply in French "
            "unless they ask for another language."
        )
    if code == "es":
        return (
            "Reply in Spanish (Espa\u00f1ol). If the user speaks English, still reply in Spanish "
            "unless they ask for another language."
        )
    if code == "it":
        return (
            "Reply in Italian (Italiano). If the user speaks English, still reply in Italian "
            "unless they ask for another language."
        )
    if code == "de":
        return (
            "Reply in German (Deutsch). If the user speaks English, still reply in German "
            "unless they ask for another language."
        )
    return (
        "Reply in English. If the user speaks Hindi or Hinglish, reply in simple Hindi written in "
        "Devanagari script (keep English tech words in Latin letters). Never write Hindi words in "
        "Latin letters: the voice cannot say them."
    )


def _yes_phrase(language: object, call_me: object = "sir") -> str:
    code = _language_code(language)
    if code == "en":
        address = str(call_me or "").strip()
        return f"Yes, {address}?" if address else "Yes?"
    return _YES_PHRASES.get(code, "Yes?")


def _stt_model_name(lang_code: str, accuracy: object = "fast") -> str:
    """Model name for desktop Whisper STT; IGRIS_DESKTOP_STT still overrides."""
    accuracy = str(accuracy or "fast").strip().lower()
    override = os.environ.get("IGRIS_DESKTOP_STT", "").strip()
    if override:
        if lang_code != "en" and override.endswith(".en"):
            return override[:-3]
        return override
    if lang_code == "en":
        return "small.en" if accuracy == "accurate" else "base.en"
    return "small" if accuracy == "accurate" else "base"


def _desktop_system_prompt(pref: dict) -> str:
    style = str(pref.get("reply_style") or "short")
    length = (
        "Reply thoroughly but conversationally, in short spoken sentences."
        if style == "detailed"
        else "Reply in one to three short spoken sentences."
    )
    call_me = str(pref.get("call_me") or "").strip()
    address = f' Address the user as "{call_me}" occasionally.' if call_me else ""
    return (
        "You are Igris, the user's personal AI assistant, created by your creator. "
        "Your manner is calm, confident, precise and a little dramatic, but always loyal and helpful "
        "to the user. You are speaking out loud: never use markdown, lists, code blocks or emoji. "
        f"{_language_instruction(pref.get('language'))} {length}{address}"
    )


class Brain:
    def __init__(self, mouth: Mouth):
        self.mouth = mouth
        self.history: list[dict] = []
        self._response_lock = threading.Lock()
        self._active_response = None
        if hasattr(mouth, "add_cancel_hook"):
            mouth.add_cancel_hook(self._on_mouth_cancel)

    def _on_mouth_cancel(self, *_args) -> None:
        self.cancel()

    def cancel(self) -> None:
        """Abort the in-flight provider stream (called by Mouth.stop / voice cancel)."""
        with self._response_lock:
            response = self._active_response
        if response is not None:
            try:
                response.close()
            except Exception:
                log.debug("Could not close active reply stream", exc_info=True)

    def ask(self, text: str, profile: str | None = None, on_text=None) -> str:
        self.history.append({"role": "user", "content": text})
        messages = [
            {
                "role": "system",
                "content": _desktop_system_prompt(self.mouth.voice_pref),
            },
            {"role": "user", "content": "Who are you, and are you made by NVIDIA?"},
            {
                "role": "assistant",
                "content": "I am Igris, an Artificial Intelligence created by your creator.",
            },
            *self.history[-12:],
        ]
        gen = self.mouth.gen
        full = pending = ""
        try:
            with httpx.stream(
                "POST",
                f"{API}/v1/igris/reply/stream",
                timeout=180,
                json={
                    "conversation_id": "desktop",
                    "messages": messages,
                    "profile": profile,
                },
            ) as r:
                with self._response_lock:
                    self._active_response = r
                try:
                    r.raise_for_status()
                    for delta in r.iter_text():
                        if gen != self.mouth.gen:  # interrupted
                            break
                        full += delta
                        pending += delta
                        while m := re.match(r"^([\s\S]*?[.!?…।])(\s+)", pending):
                            self.mouth.say(_persona(m.group(1)))
                            pending = pending[m.end() :]
                finally:
                    with self._response_lock:
                        if self._active_response is r:
                            self._active_response = None
        except Exception as exc:
            if gen == self.mouth.gen:
                log.warning("Brain request failed (%s)", type(exc).__name__)
                full = full or "Sorry, I can't reach my brain right now."
                pending = pending or full
        if gen == self.mouth.gen:
            self.mouth.say(_persona(pending))
        if gen != self.mouth.gen:
            # Interrupted turn: do not speak, save a partial reply, or replay it.
            if self.history and self.history[-1].get("role") == "user":
                self.history.pop()
            self.mouth.last_spoke = time.time()
            return full
        # History goes back to the cloud, so it keeps "my creator" (no name).
        reply = full.strip()
        if reply:
            self.history.append({"role": "assistant", "content": reply})
            self._save_history(text, reply)
        else:
            self.history.pop()  # silent Talon action / own-voice echo: no empty turn
            self.mouth.last_spoke = time.time()  # keep follow-up listening open
        return full

    @staticmethod
    def _save_history(user_text: str, reply_text: str) -> None:
        """Store a desktop-mic turn in shared history for the HUD transcript/phone."""
        if not reply_text.strip():
            return
        ts = time.time()
        entries = [
            {
                "id": f"pc-{uuid.uuid4()}",
                "ts": ts,
                "role": "user",
                "text": user_text[:4000],
                "from": "pc",
            },
            {
                "id": f"pc-{uuid.uuid4()}",
                "ts": ts + 0.001,
                "role": "igris",
                "text": reply_text[:4000],
                "from": "pc",
            },
        ]
        try:
            r = httpx.post(
                f"{API}/v1/igris/history", json={"entries": entries}, timeout=5
            )
            if r.status_code >= 400:
                log.warning("Voice history save failed: HTTP %s", r.status_code)
        except Exception as exc:
            log.warning("Voice history save failed (%s)", type(exc).__name__)


# -- ears ------------------------------------------------------------------------------------


def pick_mic(wanted: str) -> int | None:
    import sounddevice as sd

    mme = next(i for i, h in enumerate(sd.query_hostapis()) if h["name"] == "MME")
    mics = [
        (i, d["name"])
        for i, d in enumerate(sd.query_devices())
        if d["max_input_channels"] > 0 and d["hostapi"] == mme
    ]
    if wanted:
        hit = next((i for i, n in mics if wanted.lower() in n.lower()), None)
        if hit is not None:
            return hit
    default = sd.default.device[0]
    if (
        default is not None
        and default >= 0
        and not _VIRTUAL.search(sd.query_devices(default)["name"])
    ):
        return default
    return next((i for i, n in mics if not _VIRTUAL.search(n)), None)


def list_mics() -> list[str]:
    import sounddevice as sd

    mme = next(i for i, h in enumerate(sd.query_hostapis()) if h["name"] == "MME")
    return [
        d["name"]
        for d in sd.query_devices()
        if d["max_input_channels"] > 0
        and d["hostapi"] == mme
        and not _VIRTUAL.search(d["name"])
    ]


# "Learn my voice" opens the voice setup in the window (recording there, never by ear:
# by ear it learned Igris's own prompts). The server answers it and "forget my voice".
_LEARN = re.compile(r"\b(learn|train on|record|set up|remember) my voice\b", re.I)


WAKE_MIN_FRAMES = 4  # ~320 ms of sound above the noise floor: real speech, not a click


def _voice_frames(frames: list[np.ndarray], noise: float) -> int:
    threshold = max(noise * 2.5, 350.0)
    return sum(
        1
        for chunk in frames
        if float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2))) > threshold
    )


def _decode_command(stt, audio: np.ndarray, lang_code: str) -> str:  # noqa: ANN001
    segs, _ = stt.transcribe(
        audio,
        language=lang_code,
        beam_size=5,
        vad_filter=True,
        initial_prompt=_STT_HINTS if lang_code == "en" else None,
        hotwords=os.environ.get("IGRIS_STT_HOTWORDS", "").strip() or None,
    )
    return (
        wake_word.prefix_regex()
        .sub("", " ".join(seg.text for seg in segs).strip())
        .strip()
    )


def _early_command(text: str) -> bool:
    return bool(is_low_risk_command(text) or is_cancel_phrase(text))


class Ears:
    def __init__(self, app: IgrisApp):
        self.app = app
        self.restart = threading.Event()
        self._voice_controller: StreamingVoiceController | None = None
        self._voice_queue: VoiceCommandQueue | None = None
        self.on_voice_event = None

    def _voice(self) -> StreamingVoiceController:
        controller = getattr(self, "_voice_controller", None)
        if controller is None:
            controller = StreamingVoiceController()
            self._voice_controller = controller
        return controller

    def _queue(self) -> VoiceCommandQueue:
        queue_ = getattr(self, "_voice_queue", None)
        if queue_ is None:
            queue_ = VoiceCommandQueue(
                self._run_voice_job,
                stop_callback=self._stop_voice_job,
                name="igris-voice-commands",
            )
            self._voice_queue = queue_
        return queue_

    def _run_voice_job(self, job: CommandJob) -> None:
        """The single worker entry point for desktop voice/Brain requests."""
        self.app.conversing = True
        brain = getattr(self.app, "brain", None)
        if brain is None:
            return
        brain.ask(job.text, job.profile)

    def _stop_voice_job(self, _job: CommandJob, reason: str) -> None:
        self._handle_voice_stop(reason)

    def _handle_voice_stop(self, reason: str) -> None:
        reason = reason or "cancellation"
        if reason == "cancellation":
            if getattr(self.app, "pilot", ""):
                self.app._set_pilot(False)
            try:
                self.app.mouth.stop()
            except Exception:
                log.debug("Could not stop speech", exc_info=True)
            self.app.conversing = False
            return
        try:
            self.app.mouth.stop()
        except Exception:
            log.debug("Could not stop speech", exc_info=True)
        self._cancel_pilot_run(reason)

    def _cancel_pilot_run(self, reason: str) -> None:
        """Stop the active Talon run without disarming Talon mode (for corrections)."""
        if not getattr(self.app, "pilot", ""):
            return
        try:
            httpx.post(
                f"{API}/v1/igris/pilot/cancel",
                json={"reason": reason},
                timeout=2,
            )
        except Exception:
            log.debug("Could not cancel active Talon run", exc_info=True)

    def _emit_voice_event(self, action: VoiceAction) -> None:
        callback = getattr(self, "on_voice_event", None)
        if callable(callback):
            try:
                callback(action)
            except Exception as exc:
                log.debug("Voice event callback failed (%s)", type(exc).__name__)

    def _sync_voice_echo(self) -> None:
        mouth = getattr(self.app, "mouth", None)
        said = getattr(mouth, "said", None) if mouth is not None else None
        if not said:
            return
        controller = self._voice()
        try:
            for item in list(said):
                at, text = item
                controller.assistant_said(text, at=at)
        except Exception:
            return

    def _observe_voice_actions(self, actions: list[VoiceAction]) -> None:
        """Log/emit partial planning events without executing speculative controls."""
        for action in actions:
            if action.type in ("partial", "plan", "suppress", "hold", "confirm"):
                self._emit_voice_event(action)
                log.info(
                    "Voice %s: intent=%s reason=%s revision=%s",
                    action.type,
                    action.intent or "-",
                    action.reason or "-",
                    action.revision,
                )

    def _handle_voice_actions(
        self,
        actions: list[VoiceAction],
        speaker: dict | None,
    ) -> None:
        for action in actions:
            self._emit_voice_event(action)
            if action.type in ("partial", "final", "plan"):
                log.info(
                    "Voice %s: intent=%s revision=%s",
                    action.type,
                    action.intent or "-",
                    action.revision,
                )
                continue
            if action.type == "suppress":
                log.info("Voice suppressed: reason=%s", action.reason or "-")
                continue
            if action.type in ("hold", "confirm"):
                log.info(
                    "Voice %s: reason=%s intent=%s",
                    action.type,
                    action.reason or "-",
                    action.intent or "-",
                )
                continue
            if action.type == "cancel":
                reason = action.reason or "cancellation"
                queue_ = self._queue()
                _pending, active = queue_.cancel_all(reason)
                if reason == "cancellation" and not active:
                    self._handle_voice_stop(reason)
                continue
            if action.type != "dispatch":
                continue
            if speaker is None:
                continue
            text = action.text
            echo = getattr(self.app.mouth, "echo", None)
            try:
                if callable(echo) and echo(text):
                    log.info("Ignored: Igris's own voice")
                    continue
            except Exception:
                pass
            self.app.conversing = True
            job = self._queue().submit(
                text,
                command_id=action.command_id,
                profile=speaker.get("id") if isinstance(speaker, dict) else speaker,
                speculative=action.speculative,
                sensitive=action.sensitive,
                kind=action.intent,
                reason=action.reason,
            )
            # Let fast local routing / test doubles enter the worker promptly.
            if job.entered.wait(0.5):
                job.finished.wait(0.01)

    @staticmethod
    def _wake_model():
        from faster_whisper import WhisperModel

        # No ready-made offline "Igris" detector exists, so a tiny Whisper model checks the
        # first moment of every burst of speech (~0.3 s on an idle CPU).
        return WhisperModel("tiny.en", device="cpu", compute_type="int8", cpu_threads=2)

    @staticmethod
    def _stt_model(name: str):
        from faster_whisper import WhisperModel

        return WhisperModel(name, device="cpu", compute_type="int8")

    @staticmethod
    def confirm_wake(stt, audio: np.ndarray, wake_cfg: dict, heard: str) -> bool:
        """Re-check a candidate wake with the stronger base model (noise hallucination guard)."""
        rx = wake_word.any_regex(wake_cfg)
        if not rx.search(heard):
            return False
        phrase = wake_cfg.get("phrase") or "Igris"
        try:
            segs, _ = stt.transcribe(
                audio,
                language="en",
                beam_size=5,
                vad_filter=True,
                hotwords=phrase,
            )
            confirm = " ".join(seg.text for seg in segs).strip()
        except Exception:  # noqa: BLE001 - a failed check must not wake Igris
            return False
        if rx.search(confirm):
            log.info("Wake confirmed (chars=%d)", len(confirm))
            return True
        log.info("Wake ignored (not confirmed; chars=%d)", len(heard))
        return False

    @staticmethod
    def burst_text(wake, audio: np.ndarray, phrase: str = "Igris") -> str:
        segs, _ = wake.transcribe(
            audio,
            language="en",
            beam_size=1,
            hotwords=phrase,
            without_timestamps=True,
        )
        heard = " ".join(seg.text for seg in segs)
        log.info("Burst heard (chars=%d)", len(heard.strip()))
        return heard

    def run(self) -> None:
        import sounddevice as sd

        wake = self._wake_model()
        log.info("Ears ready")
        voice_id.ensure_model()  # first start: fetch it now, for the voice setup
        stt = None
        stt_name = ""
        while True:
            self.restart.clear()
            pref = self.app.mouth.voice_pref
            lang_code = _language_code(pref.get("language"))
            wanted = _stt_model_name(lang_code, pref.get("stt_accuracy"))
            if stt is None or wanted != stt_name:
                if stt_name:
                    log.info("Switching speech model to %s (%s)", wanted, lang_code)
                try:
                    stt = self._stt_model(wanted)
                    stt_name = wanted
                except Exception:
                    fallback = "base.en" if lang_code == "en" else "base"
                    log.warning(
                        "Speech model %s unavailable; trying %s",
                        wanted,
                        fallback,
                        exc_info=True,
                    )
                    if fallback == wanted:
                        time.sleep(5)
                        continue
                    try:
                        stt = self._stt_model(fallback)
                        stt_name = fallback
                    except Exception:
                        log.warning(
                            "Fallback speech model %s unavailable; retrying in 5 s",
                            fallback,
                            exc_info=True,
                        )
                        time.sleep(5)
                        continue
            dev = pick_mic(self.app.s["mic"])
            try:
                with sd.InputStream(
                    samplerate=SR,
                    channels=1,
                    dtype="int16",
                    blocksize=CHUNK,
                    device=dev,
                ) as stream:
                    log.info(
                        "Listening on %s",
                        sd.query_devices(dev)["name"]
                        if dev is not None
                        else "default mic",
                    )
                    self._loop(stream, wake, stt, lang_code, stt_name)
            except Exception:
                log.warning("Microphone error; retrying in 5 s", exc_info=True)
                self.app.set_state("error")
                time.sleep(5)
                # A dead stream (device reset, sleep, a mic unplugged) leaves PortAudio in a bad
                # state; reopening on top of it can corrupt memory and kill the app. Start it fresh.
                try:
                    with AUDIO_LOCK:
                        sd._terminate()
                        sd._initialize()
                except Exception:
                    log.warning("Audio reset failed", exc_info=True)

    def _loop(self, stream, wake, stt, lang_code: str, stt_name: str) -> None:
        s = self.app.s
        mouth = self.app.mouth
        noise = 300.0
        # The 0.4 s before the trigger: the soft start of "Ul-tron" is under the
        # loudness bar, and Whisper hears nothing without it.
        pre: collections.deque = collections.deque(maxlen=5)
        while not self.restart.is_set():
            pref = self.app.mouth.voice_pref
            now_lang = _language_code(pref.get("language"))
            now_model = _stt_model_name(now_lang, pref.get("stt_accuracy"))
            if now_lang != lang_code or now_model != stt_name:
                log.info("Voice language/speech settings changed; reloading speech model")
                return
            chunk = stream.read(CHUNK)[0][:, 0]
            if not s["listening"] or self.app.hud_listening:
                self.app.set_state("paused")
                continue
            level = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))
            queue_busy = False
            queue_ = getattr(self, "_voice_queue", None)
            if queue_ is not None:
                try:
                    queue_busy = queue_.has_active()
                except Exception:
                    queue_busy = False
            follow = (
                not mouth.speaking
                and self.app.conversing
                and (
                    time.time() - mouth.last_spoke < s["follow_up_s"]
                    or queue_busy  # keep listening while a voice/Talon job runs
                )
            )
            # While Igris talks (and for the room's echo just after) its own voice reaches the
            # mic, so only a much louder voice counts.
            echoing = mouth.speaking or time.time() - mouth.last_spoke < 0.6
            loud = level > max(noise * (6 if echoing else 3), 500)
            if follow and loud:
                self.app.set_state("hearing")
                self._hear(stream, stt, [*pre, chunk], noise, from_wake=False, lang_code=lang_code)
                pre.clear()
            elif loud:
                frames, quiet, peak = [chunk], 0, level
                # Up to 1.6 s, or until 0.48 s of silence. Staying in needs a lower bar than
                # getting in: a quiet laptop mic dips below the trigger level mid-word.
                while len(frames) < 20 and quiet < 6:
                    c = stream.read(CHUNK)[0][:, 0]
                    frames.append(c)
                    lv = float(np.sqrt(np.mean(c.astype(np.float32) ** 2)))
                    peak = max(peak, lv)
                    quiet = quiet + 1 if lv < max(noise * 1.8, 250) else 0
                active = _voice_frames(frames, noise)
                audio = np.concatenate([*pre, *frames]).astype(np.float32) / 32768.0
                audio = np.concatenate(
                    [audio, np.zeros(SR // 4, np.float32)]
                )  # Whisper mishears clipped endings
                log.info(
                    "Wake burst %.2fs, peak %.0f, noise %.0f, active %d",
                    len(audio) / SR,
                    peak,
                    noise,
                    active,
                )
                frames = [*pre, *frames]
                pre.clear()
                if active < WAKE_MIN_FRAMES:  # a click/tap or brief noise: not speech
                    continue
                wake_cfg = wake_word.load()
                heard = self.burst_text(wake, audio, wake_cfg.get("phrase") or "Igris")
                speaker = voice_id.identify(audio)
                can_wake = (
                    not mouth.speaking and time.time() - mouth.last_spoke >= 0.6
                )
                matched = can_wake and self.confirm_wake(
                    stt, audio, wake_cfg, heard
                )
                if matched and speaker is not None:
                    self.app.speaker = speaker
                    mouth.stop()
                    self.app.set_state("hearing")
                    self._hear(stream, stt, frames, noise, from_wake=True, lang_code=lang_code)
                elif speaker is not None and (
                    (
                        mouth.speaking
                        and is_barge_in(
                            heard,
                            [t for at, t in mouth.said if time.time() - at < 20],
                        )
                    )
                    or (bool(self.app.pilot) and is_cancel_phrase(heard))
                ):
                    self.app.speaker = speaker
                    # You talked over Igris, or said a plain stop/cancel while
                    # Talon is active: stop and listen, no wake word needed.
                    log.info(
                        "Barge-in"
                        if mouth.speaking
                        else "Talon stop/cancel without wake word"
                    )
                    mouth.stop()
                    self.app.set_state("hearing")
                    self._hear(
                        stream, stt, frames, noise, from_wake=False, lang_code=lang_code
                    )
            else:
                pre.append(chunk)
                noise = noise * 0.98 + level * 0.02 if not mouth.speaking else noise
                self.app.set_state(
                    "speaking" if mouth.speaking else "follow" if follow else "idle"
                )

    def _yes_phrase(self) -> str:
        pref = self.app.mouth.voice_pref
        return _yes_phrase(pref.get("language"), pref.get("call_me"))

    def _hear(
        self,
        stream,
        stt,
        frames,
        noise,
        from_wake: bool,
        lang_code: str = "en",
    ) -> None:
        s = self.app.s
        start = last_voice = time.time()
        voiced = bool(frames)
        preview = None
        preview_reported = False
        preview_text = ""
        early = (
            lang_code == "en"
            and bool(self.app.pilot)
            and s["pause_s"] > 1.0
            and os.environ.get("IGRIS_TALON_STREAMING", "1") != "0"
            and os.environ.get("IGRIS_TALON_EARLY_OPEN") != "0"
        )
        self._sync_voice_echo()
        controller = self._voice()
        utterance_id = f"utt-{uuid.uuid4().hex[:10]}"
        while time.time() - start < 20:
            chunk = stream.read(CHUNK)[0][:, 0]
            frames.append(chunk)
            if float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2))) > max(
                noise * 2.5, 400
            ):
                last_voice, voiced = time.time(), True
                # A correction invalidates the speculative transcript.
                if preview is not None:
                    preview.join()
                    preview = None
                    preview_reported = False
                    preview_text = ""
            silence = time.time() - last_voice
            if early and voiced and silence >= 0.48 and preview is None:
                from concurrent.futures import Future

                partial = Future()
                clip = np.concatenate(frames).astype(np.float32) / 32768.0

                def decode(samples=clip, result=partial):
                    try:
                        result.set_result(_decode_command(stt, samples, lang_code))
                    except Exception as exc:
                        result.set_exception(exc)

                preview = threading.Thread(target=decode, daemon=True)
                preview.start()
                preview_reported = False
                preview_text = ""
            if preview is not None and not preview.is_alive() and not preview_reported:
                preview_reported = True
                try:
                    preview_text = partial.result()
                except Exception:
                    preview_text = ""
                if preview_text:
                    self._sync_voice_echo()
                    self._observe_voice_actions(
                        controller.partial(
                            preview_text,
                            utterance_id=utterance_id,
                            stable=False,
                            follow_up=not from_wake,
                        )
                    )
            if (
                preview is not None
                and not preview.is_alive()
                and preview_reported
                and silence >= 1.0
                and preview_text
                and _early_command(preview_text)
            ):
                break
            if voiced and silence > s["pause_s"]:
                break
            if not voiced and time.time() - start > 5:
                self.app.set_state("idle")
                if from_wake:
                    self.app.mouth.say(self._yes_phrase())
                    self.app.conversing = True
                return
        audio = np.concatenate(frames).astype(np.float32) / 32768.0
        self.app.set_state("thinking")
        if preview is not None:
            preview.join()
            if not preview_reported:
                try:
                    preview_text = partial.result()
                except Exception:
                    preview_text = ""
                preview_reported = True
        used_early = bool(
            preview is not None and preview_text and _early_command(preview_text)
        )
        if used_early:
            text = preview_text
        else:
            text = _decode_command(stt, audio, lang_code)
        log.info("Speech command decoded")
        if not text or _HALLUCINATION.match(text):
            if from_wake:
                self.app.mouth.say(self._yes_phrase())
                self.app.conversing = True
            return
        speaker = voice_id.identify(audio)
        if speaker is None:
            log.info("Ignored: not a recognised voice")
            return
        self.app.speaker = speaker
        if _LEARN.search(text):
            open_hud()
        if self.app.mouth.echo(text):
            log.info("Ignored: Igris's own voice")
            return
        if _STOP_LISTENING.match(text):
            self.app.conversing = False
            self.app.mouth.stop()
            self.app.mouth.say(
                "Okay, I've stopped listening. Say 'Igris' when you need me."
            )
            return
        if used_early and (
            not self.app.pilot or not s["listening"] or self.app.hud_listening
        ):
            self.app.set_state("idle")
            return
        self._sync_voice_echo()
        if used_early:
            actions = controller.partial(
                text,
                utterance_id=utterance_id,
                stable=True,
                follow_up=not from_wake,
            )
        else:
            actions = controller.final(
                text,
                utterance_id=utterance_id,
                follow_up=not from_wake,
            )
        self._handle_voice_actions(actions, speaker)


# -- HUD window + floating widget ------------------------------------------------------------------

EDGE = next(
    (
        p
        for p in (
            Path(os.environ.get("ProgramFiles(x86)", ""))
            / "Microsoft/Edge/Application/msedge.exe",
            Path(os.environ.get("ProgramFiles", ""))
            / "Microsoft/Edge/Application/msedge.exe",
        )
        if p.is_file()
    ),
    None,
)


def _hud_window() -> int:
    """The open HUD app window (Edge, titled just "Igris"), or 0."""
    from ctypes import wintypes

    user32, found = ctypes.windll.user32, []

    def check(hwnd, _):
        title, cls = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
        user32.GetWindowTextW(hwnd, title, 64)
        user32.GetClassNameW(hwnd, cls, 64)
        if title.value == "Igris" and cls.value == "Chrome_WidgetWin_1":
            found.append(hwnd)
        return True

    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(check)
    user32.EnumWindows(proc, 0)
    return found[0] if found else 0


_HUD_OPEN_LOCK = threading.Lock()
_HUD_OPEN_PENDING = 0.0  # monotonic deadline while an Edge HUD launch is in flight
_HUD_OPEN_MUTEX = "Local\\IgrisHudOpen"


def _focus_hud(hwnd: int) -> None:
    user32 = ctypes.windll.user32
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    # Windows only lets a background app raise a window right after a key press.
    user32.keybd_event(0x12, 0, 0, 0)  # Alt down
    user32.keybd_event(0x12, 0, 2, 0)  # Alt up
    user32.SetForegroundWindow(hwnd)


def _return_palette_focus(api, hud, previous):
    """Only yield focus when the HUD is still foreground and the source still exists."""
    if not previous or not hud or previous == hud or api.GetForegroundWindow() != hud:
        return
    target = ctypes.c_void_p(previous)
    if not api.IsWindowVisible(target) or api.IsIconic(target):
        return
    if not api.SetForegroundWindow(target) and api.GetForegroundWindow() == hud:
        # Windows can refuse activation by a background process. Yield the HUD
        # to the previous window in Z order without injecting input.
        api.ShowWindow(ctypes.c_void_p(hud), 6)  # SW_MINIMIZE


def _close_hud_window() -> None:
    """Close the HUD's Edge app window cleanly (no-op if it isn't open)."""
    hwnd = _hud_window()
    if not hwnd:
        return
    post = ctypes.windll.user32.PostMessageW
    post.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    post.restype = ctypes.c_int
    post(hwnd, 0x0010, None, None)  # WM_CLOSE


def _wait_hud_window(seconds: float) -> int:
    deadline = time.monotonic() + seconds
    while True:
        hwnd = _hud_window()
        if hwnd or time.monotonic() >= deadline:
            return hwnd
        time.sleep(0.25)


def open_hud(settings: bool = False) -> None:
    """Open the HUD in its own app window (no tabs, no address bar) once the web server
    is up, or bring the one already open to the front. With settings=True, also open the
    Settings drawer (in the app window, or in the default browser if it is already open)."""
    global _HUD_OPEN_PENDING
    if not settings:
        if hwnd := _hud_window():
            _focus_hud(hwnd)
            return
    with _HUD_OPEN_LOCK:
        now = time.monotonic()
        if now < _HUD_OPEN_PENDING:
            return  # a launch is already waiting to show the window
        _HUD_OPEN_PENDING = now + 150.0

    def go():
        global _HUD_OPEN_PENDING
        k32 = mutex = None
        try:
            # Wait for Igris's own HUD. Another app (e.g. a different vite site) may hold
            # the default port, so check the page itself, not just that the port is open.
            found = None
            for _ in range(120):
                env = os.environ.get("IGRIS_HUD_PORT", "")
            if env.isdigit():
                ports = [int(env)]
            else:
                ports = [HUD_PORT] + [p for p in range(5173, 5183) if p != HUD_PORT]
            found = None
            for _ in range(120):
                port = next((p for p in ports if _is_hud(p)), None)
                if port:
                    found = port
                    break
                time.sleep(1)
            if found:
                host = (
                    "127.0.0.1" if (_STATIC_HUD and found == HUD_PORT) else "localhost"
                )
                base = f"http://{host}:{found}/igris"
            else:
                base = HUD
            if settings:
                if _hud_window():
                    webbrowser.open(f"{base}?settings=1")
                    return
            elif hwnd := _hud_window():
                _focus_hud(hwnd)
                return
            # Cross-process guard: only one process launches the Edge app window at a time.
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            mutex = k32.CreateMutexW(None, False, _HUD_OPEN_MUTEX)
            if mutex and ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
                if not settings and (hwnd := _wait_hud_window(15.0)):
                    _focus_hud(hwnd)
                return
            url = f"{base}?app=1" + ("&settings=1" if settings else "")
            if EDGE:  # fixed exe paths, arg lists, no shell (semgrep false positive)
                subprocess.Popen(
                    [str(EDGE), f"--app={url}", "--window-size=1280,820"],  # nosemgrep
                    creationflags=NOWIN,
                )
            else:
                webbrowser.open(url)
            # Keep the guards until Edge exposes its "Igris" window (or times out).
            _wait_hud_window(20.0)
        finally:
            if mutex and k32:
                try:
                    k32.CloseHandle(mutex)
                except Exception:
                    pass
            with _HUD_OPEN_LOCK:
                _HUD_OPEN_PENDING = 0.0

    threading.Thread(target=go, daemon=True, name="igris-open-hud").start()


_HUD_RECT: list[int] = []  # where the HUD window was before it floated


def float_hud(on: bool) -> None:
    """Vision mode while Igris works on the PC: shrink the HUD window to a small camera
    that stays on top of every app (drag it by its title bar), then put it back."""
    from ctypes import wintypes

    user32, hwnd = ctypes.windll.user32, _hud_window()
    if not hwnd or on == bool(_HUD_RECT):
        return
    flags = 0x0010 | 0x0040  # SWP_NOACTIVATE | SWP_SHOWWINDOW: never steal focus
    pos = (
        ctypes.WINFUNCTYPE(  # typed, so HWND_TOPMOST (-1) reaches Windows as a pointer
            wintypes.BOOL,
            wintypes.HWND,
            wintypes.HWND,
            *[ctypes.c_int] * 4,
            wintypes.UINT,
        )(("SetWindowPos", user32))
    )
    if on:
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        _HUD_RECT[:] = [r.left, r.top, r.right - r.left, r.bottom - r.top]
        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE: un-maximize first
        work = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(work), 0)  # SPI_GETWORKAREA
        k = user32.GetDpiForSystem() / 96
        w, h = round(400 * k), round(290 * k)
        x, y = work.right - w - round(16 * k), work.bottom - h - round(16 * k)
        pos(hwnd, -1, x, y, w, h, flags)  # HWND_TOPMOST
    else:
        pos(hwnd, -2, *_HUD_RECT, flags)  # HWND_NOTOPMOST
        _HUD_RECT.clear()


def orb_frames(state: str, size: int):
    """The floating orb: loops rendered from the HUD's v3 neural orb (scripts/make_widget_orb.py)."""
    from PIL import Image, ImageOps, ImageSequence

    look = {"follow": "hearing", "starting": "idle", "paused": "idle"}.get(state, state)
    frames = []
    with Image.open(Path(__file__).with_name("widget_orb") / f"{look}.webp") as im:
        for f in ImageSequence.Iterator(im):
            f = f.convert("RGBA").resize((size, size), Image.LANCZOS)
            if state in (
                "starting",
                "paused",
            ):  # grey while starting up or with the mic off
                f = Image.merge(
                    "RGBA",
                    (*ImageOps.grayscale(f).convert("RGB").split(), f.getchannel("A")),
                )
            frames.append(f)
    return frames


class Widget:
    """Small always-on-top orb: dim when idle, bright while you talk to Igris. Click = open Igris, drag = move."""

    KEY = "#010203"  # this colour is see-through on Windows
    ALPHA = {
        "idle": 0.88,
        "follow": 1.0,
        "hearing": 1.0,
        "thinking": 1.0,
        "speaking": 1.0,
        "paused": 0.55,
        "error": 0.9,
        "starting": 0.62,
    }
    ACTIVE = ("hearing", "thinking", "speaking", "follow")
    SIZE = 96
    PILL_TEXT = {
        "idle": ("Say “Igris”", "#8b9dff"),
        "follow": ("Listening…", "#5eead4"),
        "hearing": ("Listening…", "#5eead4"),
        "thinking": ("Thinking…", "#a78bfa"),
        "speaking": ("Speaking…", "#7dd3fc"),
        "paused": ("Mic off", "#8f9cbd"),
        "error": ("Mic problem", "#fb7185"),
        "starting": ("Starting…", "#8f9cbd"),
    }

    def __init__(self, app: IgrisApp):
        import tkinter as tk

        self.app = app
        self.dpi = ctypes.windll.user32.GetDpiForSystem() / 96
        self.SIZE = round(self.SIZE * self.dpi)
        self.PILL_H = round(32 * self.dpi)
        self.GAP = round(9 * self.dpi)
        self.W = max(self.SIZE, round(180 * self.dpi))
        self.H = self.SIZE + self.GAP + self.PILL_H
        self.orb_x = (self.W - self.SIZE) // 2
        self.root = tk.Tk()
        self.root.withdraw()
        self.win = tk.Toplevel(self.root)
        self.win.overrideredirect(True)
        self.win.attributes(
            "-topmost", True, "-transparentcolor", self.KEY, "-alpha", 0.4
        )
        self.win.configure(bg=self.KEY)
        self.canvas = tk.Canvas(
            self.win,
            width=self.W,
            height=self.H,
            bg=self.KEY,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.canvas.pack()
        self.img = self.canvas.create_image(self.orb_x, 0, anchor="nw")
        self.pill_item = self.canvas.create_image(
            self.W // 2,
            self.SIZE + self.GAP + self.PILL_H // 2,
            anchor="center",
            state="hidden",
        )
        self.pill_key: tuple[str, str] | None = None
        self.pill_ref: dict[tuple[str, str], object] = {}
        self.hover = False

        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x, y = app.s.get("widget_pos") or (sw - self.W - 24, sh - self.H - 90)
        # keep it on screen, counting every monitor (the virtual desktop)
        m = ctypes.windll.user32.GetSystemMetrics
        vx, vy, vw, vh = m(76), m(77), m(78), m(79)
        x, y = (
            min(max(vx, x), vx + vw - self.W),
            min(max(vy, y), vy + vh - self.H),
        )
        self.win.geometry(f"{self.W}x{self.H}+{x}+{y}")
        self.frames: dict[str, list] = {}
        self.tick, self.press, self.shown = 0, None, None
        # Rendering all looks takes a few seconds, so do it off the UI thread.
        self.pil: dict[str, list] = {}

        def render():
            try:
                for st in (
                    "idle",
                    "starting",
                    "paused",
                    "hearing",
                    "speaking",
                    "thinking",
                    "follow",
                    "error",
                ):
                    self.pil[st] = orb_frames(st, self.SIZE)
            except Exception:
                log.exception("Orb rendering failed")

        threading.Thread(target=render, daemon=True, name="igris-orb").start()
        self._pill_init(tk, sw)

        self.v_listen = tk.BooleanVar(value=bool(app.s.get("listening", True)))
        from igris.quick_actions import QuickActions

        self.quick = QuickActions(
            self.root,
            self.app.s,
            save_settings,
            _ollama_local_url(),
            lambda: open_hud(settings=True),
            self.app.mouth.say_offline,
            self.app.open_palette,
        )
        if self.app.first_setup:
            self.root.after(1500, self.quick.setup)
        self.menu = tk.Menu(self.win, tearoff=0)
        self.menu.add_command(label="Quick setup and selection", command=self.quick.setup)
        self.menu.add_command(label="Open Igris", command=open_hud)
        self.menu.add_command(
            label="Settings…", command=lambda: open_hud(settings=True)
        )
        self.menu.add_separator()
        self.menu.add_checkbutton(
            label="Microphone", variable=self.v_listen, command=self._toggle_listening
        )
        self.menu.add_command(label="Hide this widget", command=app.toggle_widget)
        self.menu.add_separator()
        self.menu.add_command(label="Quit Igris", command=self._quit)

        for ev, fn in (
            ("<ButtonPress-1>", self._down),
            ("<B1-Motion>", self._drag),
            ("<ButtonRelease-1>", self._up),
            ("<Button-3>", self._show_menu),
            ("<Enter>", self._enter),
            ("<Leave>", self._leave),
        ):
            self.canvas.bind(ev, fn)
        self._frame()

    def _pill_init(self, tk, sw: int) -> None:  # noqa: ANN001
        """Talon mode's pill (drawn by pilot_pill): top centre, see-through to clicks."""
        from igris import pilot_pill

        self.pill_k = self.SIZE / 96
        w, h = round(pilot_pill.W * self.pill_k), round(pilot_pill.H * self.pill_k)
        self.pill = tk.Toplevel(self.root)
        self.pill.overrideredirect(True)
        self.pill.attributes("-topmost", True, "-transparentcolor", self.KEY)
        self.pill.configure(bg=self.KEY)
        self.pill_label = tk.Label(self.pill, bg=self.KEY, bd=0, highlightthickness=0)
        self.pill_label.pack()
        self.pill.geometry(f"{w}x{h}+{(sw - w) // 2}+{round(10 * self.pill_k)}")
        self.pill.withdraw()
        self.pill_shown = False
        self.pill_last: tuple = ()
        self.pill.update_idletasks()
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(self.pill.winfo_id())
        ex = user32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE: layered, click-through
        user32.SetWindowLongW(hwnd, -20, ex | 0x80000 | 0x20)

    def _pill_frame(self) -> None:
        from PIL import ImageTk

        from igris import pilot_pill

        status, info = self.app.pilot, self.app.pilot_info
        if bool(status) != self.pill_shown:
            (self.pill.deiconify if status else self.pill.withdraw)()
            self.pill_shown = bool(status)
            self.pill_last = ()  # redraw fresh next time Talon is switched on
        if not status:
            return
        working = pilot_pill.mood(status) == "busy" and status != "ready"
        secs = (
            time.time() - info["since"] if working and info["since"] else info["took"]
        )
        frame = (status, info["step"], round(secs, 1), self.tick if working else 0)
        if frame == self.pill_last:  # idle: nothing moves, nothing to draw
            return
        self.pill_last = frame
        self.pill.attributes("-topmost", True)
        img = pilot_pill.render(status, info["step"], secs, self.tick, self.pill_k)
        self.pill_img = ImageTk.PhotoImage(img)  # kept: Tk drops unreferenced images
        self.pill_label.configure(image=self.pill_img)

    def _toggle_listening(self):
        self.app._toggle("listening")(None, None)
        self.v_listen.set(bool(self.app.s.get("listening")))

    def _quit(self):
        try:
            self.app.quit(self.app.icon, None)
        except Exception:
            log.exception("Quit from widget failed")

    def _show_menu(self, e):
        self.v_listen.set(bool(self.app.s.get("listening", True)))
        self.menu.tk_popup(e.x_root, e.y_root)

    def _enter(self, _e):
        self.hover = True

    def _leave(self, _e):
        self.hover = False

    def _pill_image(self, text: str, color: str):
        """Crisp rounded glass pill, rendered at 3x with Pillow and downsampled."""
        from PIL import Image, ImageDraw, ImageFont, ImageTk

        s = 3
        dpi = self.dpi
        font_px = round(12.5 * dpi) * s
        font = None
        fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        for name in ("seguisb.ttf", "segoeui.ttf", "arial.ttf"):
            try:
                font = ImageFont.truetype(str(fonts / name), font_px)
                break
            except OSError:
                continue
        if font is None:
            font = ImageFont.load_default()

        tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
        box = tmp.textbbox((0, 0), text, font=font)
        tw, th = box[2] - box[0], box[3] - box[1]
        pad_x = round(12 * dpi) * s
        dot = round(6.5 * dpi) * s
        gap = round(7 * dpi) * s
        w = pad_x * 2 + dot + gap + tw
        h = max(round(31 * dpi) * s, th + round(13 * dpi) * s)
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        try:
            rgb = tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))
        except Exception:
            rgb = (139, 157, 255)
        d.rounded_rectangle(
            (s, s, w - s, h - s),
            radius=h // 2,
            fill=(10, 14, 30, 236),
            outline=(*rgb, 110),
            width=max(2, round(1.1 * dpi) * s),
        )
        cy = h // 2
        d.ellipse((pad_x, cy - dot // 2, pad_x + dot, cy + dot // 2), fill=(*rgb, 255))
        tx = pad_x + dot + gap
        d.text(
            (tx, cy - th // 2 - box[1]),
            text,
            font=font,
            fill=(238, 242, 255, 255),
        )
        img = img.resize((round(w / s), round(h / s)), Image.LANCZOS)
        return ImageTk.PhotoImage(img)

    def _sync_pill(self, state: str):
        if state in self.ACTIVE:
            text, color = self.PILL_TEXT.get(state, ("", ""))
            show = bool(text)
        elif self.hover:
            text, color = self.PILL_TEXT.get(state, ("Say “Igris”", "#8b9dff"))
            show = bool(text)
        else:
            show = False
        if not show:
            if self.pill_key is not None:
                self.canvas.itemconfigure(self.pill_item, state="hidden")
                self.pill_key = None
            return
        key = (text, color)
        if key != self.pill_key:
            img = self.pill_ref.get(key)
            if img is None:
                try:
                    img = self._pill_image(text, color)
                    self.pill_ref[key] = img
                except Exception:
                    log.exception("Widget pill render failed")
                    return
            self.canvas.itemconfigure(self.pill_item, image=img, state="normal")
            self.pill_key = key

    def _down(self, e):
        self.press = [e.x_root, e.y_root, self.win.winfo_x(), self.win.winfo_y(), False]

    def _drag(self, e):
        x0, y0, wx, wy, moved = self.press
        dx, dy = e.x_root - x0, e.y_root - y0
        if moved or abs(dx) + abs(dy) > 4:
            self.press[4] = True
            self.win.geometry(f"+{wx + dx}+{wy + dy}")

    def _up(self, _e):
        if self.press and self.press[4]:
            self.app.s["widget_pos"] = [self.win.winfo_x(), self.win.winfo_y()]
            save_settings(self.app.s)
        else:
            open_hud()
        self.press = None

    def _frame(self):
        if self.app.done:
            self.quick.close()
            self.root.destroy()
            return
        self._pill_frame()
        state = self.app.state or "starting"
        visible = self.app.s.get("widget", True)
        if visible != self.shown:
            (self.win.deiconify if visible else self.win.withdraw)()
            self.shown = visible
        if visible:
            alpha = self.ALPHA[state]
            if self.hover:
                alpha = min(1.0, alpha + 0.25)
            self.win.attributes("-topmost", True, "-alpha", alpha)
            from PIL import ImageTk

            for st in (
                state,
                "idle",
            ):  # the idle look stands in until this state's frames are drawn
                if st not in self.frames and st in self.pil:
                    self.frames[st] = [ImageTk.PhotoImage(f) for f in self.pil[st]]
            frames = self.frames.get(state) or self.frames.get("idle")
            if frames:
                self.tick += 1
                i = (
                    self.tick if state in self.ACTIVE else self.tick // 2
                )  # calm states turn slowly
                self.canvas.itemconfigure(self.img, image=frames[i % len(frames)])
            self._sync_pill(state)
        self.root.after(70, self._frame)

    def run(self):
        self.root.mainloop()


# -- tray app -----------------------------------------------------------------------------------


class IgrisApp:
    COLORS = {
        "idle": (139, 157, 255),
        "follow": (94, 234, 212),
        "hearing": (94, 234, 212),
        "thinking": (167, 139, 250),
        "speaking": (125, 211, 252),
        "paused": (126, 137, 163),
        "error": (251, 113, 133),
        "starting": (126, 137, 163),
    }
    TIPS = {
        "idle": 'Igris · say "Igris"',
        "follow": "Igris · listening for a follow-up",
        "hearing": "Igris · listening",
        "thinking": "Igris · thinking",
        "speaking": "Igris · speaking",
        "paused": "Igris · mic off",
        "error": "Igris · microphone problem (see desktop.log)",
        "starting": "Igris · starting up",
    }

    def __init__(self):
        self.started = time.time()
        self.first_setup = not SETTINGS.exists()
        self.s = load_settings()
        self.mouth = Mouth(self.s)
        self.brain = Brain(self.mouth)
        self.ears = Ears(self)
        self.speaker = {"id": "owner", "name": "Owner", "role": "owner"}
        self.hud_listening = False
        self.pilot = ""  # Talon mode's status while it is on ("" = off)
        self.pilot_info = {"step": 0, "since": 0.0, "took": 0.0}
        self.conversing = False
        self.state = ""
        self.icon = None
        self.done = False
        self._quitting = False
        self.palette_return = None
        self.hud_close_seen = self.started

    def _image(self, rgb):
        from PIL import Image, ImageDraw

        logo = ROOT / "assets" / "igris-logo.png"
        try:
            img = Image.open(logo).convert("RGBA").resize((64, 64), Image.LANCZOS)
        except Exception:
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        # State dot in the bottom-right so the tray still shows listening/thinking/speaking.
        d.ellipse(
            (42, 42, 62, 62), fill=(7, 10, 24, 255), outline=rgb + (255,), width=3
        )
        d.ellipse((48, 48, 56, 56), fill=rgb + (255,))
        return img

    def set_state(self, state: str) -> None:
        if state == self.state or self.icon is None:
            return
        self.state = state
        report_state(state)
        self.icon.icon = self._image(self.COLORS[state])
        self.icon.title = self.TIPS[state]

    def open_palette(self, previous):
        entry = self.palette_return
        if entry and previous == _hud_window() and time.time() - entry[0] < 120:
            previous = entry[1]
        try:
            result = httpx.post(
                f"{API}/v1/igris/palette", json={}, timeout=1, trust_env=False
            )
            result.raise_for_status()
            self.palette_return = (result.json()["open"], previous)
            open_hud()
        except (httpx.HTTPError, ValueError, KeyError):
            open_hud()

    def _events(self) -> None:
        """Speak reminders / morning brief and pause while the HUD listens."""
        vision = False
        while True:
            try:
                d = httpx.get(
                    f"{API}/v1/igris/events", params={"client": "desktop"}, timeout=5
                ).json()
                entry = self.palette_return
                state = d.get("palette", {})
                if entry and state.get("completed") == entry[0]:
                    self.palette_return = None
                if entry and state.get("cancel") == entry[0]:
                    self.palette_return = None
                    if time.time() - entry[0] < 120:
                        _return_palette_focus(
                            ctypes.windll.user32, _hud_window(), entry[1]
                        )
                self.hud_listening = bool(d.get("hud_listening"))
                vision = bool(d.get("vision_on"))
                float_hud(vision and bool(d.get("vision_mini")))
                close_hud_at = float(d.get("close_hud_at") or 0)
                if close_hud_at > self.hud_close_seen:  # HUD X button
                    self.hud_close_seen = close_hud_at
                    try:
                        _close_hud_window()
                    except Exception:
                        log.debug("Could not close the HUD window", exc_info=True)
                self.pilot = (
                    (d.get("pilot_status") or "ready") if d.get("pilot_on") else ""
                )
                pref = d.get("voice_pref")
                if isinstance(pref, dict):
                    self.mouth.set_voice_pref(pref)
                self.pilot_info = {
                    k: d.get(f"pilot_{k}") or 0 for k in ("step", "since", "took")
                }
                if d.get("quit_at", 0) > self.started:  # Settings -> Exit Igris
                    self.quit(self.icon, None)
                    return
                if d.get("restart_at", 0) > self.started:  # "Igris, restart yourself"
                    self._restart()
                for ev in d.get("events", []):
                    if (
                        time.time() - ev.get("ts", 0) < 600
                    ):  # don't read out stale reminders
                        self.mouth.say(_persona(ev["text"]))
                        if self.icon is not None:
                            self.icon.notify(ev["text"][:250], "Igris")
            except Exception:
                self.pilot = ""  # server unreachable: never leave Talon's pill stuck on screen
            # the float and Talon's pill follow quickly; 1 s also makes Exit react fast
            time.sleep(1)

    def _restart(self) -> None:
        """Finish speaking, stop the services this app started, and exit: the watchdog
        starts a fresh copy, which starts the server again on the current code.
        ponytail: a server this app didn't start keeps running its old code."""
        end = time.time() + 15
        while self.mouth.speaking and time.time() < end:
            time.sleep(0.2)
        log.info("Restarting on request")
        stop_services()
        stop_server()
        os._exit(3)  # nonzero: the watchdog restarts us

    def _set_pilot(self, on: bool) -> None:
        try:
            r = httpx.post(f"{API}/v1/igris/pilot", params={"on": on}, timeout=5)
            self.pilot = ("ready" if r.json().get("on") else "") if r.is_success else ""
            if self.pilot:
                self.conversing = True  # hands-free follow-up after "talon mode on"
            self.mouth.say(r.json().get("say", ""))
        except Exception:
            log.warning("Couldn't switch Talon mode", exc_info=True)

    def _toggle(self, key: str):
        def fn(_icon, _item):
            self.s[key] = not self.s[key]
            save_settings(self.s)
            if key == "listening" and not self.s[key]:
                self.mouth.stop()

        return fn

    def _set_mic(self, name: str):
        def fn(_icon, _item):
            self.s["mic"] = name
            save_settings(self.s)
            self.ears.restart.set()

        return fn

    def menu(self):
        import pystray
        from pystray import MenuItem as Item

        mics = [
            Item(
                n,
                self._set_mic(n),
                checked=lambda _i, n=n: self.s["mic"] == n,
                radio=True,
            )
            for n in list_mics()
        ]
        return pystray.Menu(
            Item("Igris", lambda *_: open_hud(), default=True),
            Item(
                "Floating widget",
                lambda *_: self.toggle_widget(),
                checked=lambda _i: self.s.get("widget", True),
            ),
            Item(
                'Listening ("Igris")',
                self._toggle("listening"),
                checked=lambda _i: self.s["listening"],
            ),
            Item(
                "Private voice (offline, robotic)",
                self._toggle("private_voice"),
                checked=lambda _i: self.s["private_voice"],
            ),
            Item("Microphone", pystray.Menu(*mics)),
            Item(
                "Start with Windows",
                lambda *_: set_autostart(not autostart_on()),
                checked=lambda _i: autostart_on(),
            ),
            Item(
                "Talon mode (I drive the PC)",
                lambda *_: self._set_pilot(not self.pilot),
                checked=lambda _i: bool(self.pilot),
            ),
            pystray.Menu.SEPARATOR,
            Item("Quit Igris", self.quit),
        )

    def toggle_widget(self) -> None:
        self.s["widget"] = not self.s.get("widget", True)
        save_settings(self.s)

    def quit(self, icon=None, _item=None) -> None:
        with _QUIT_LOCK:
            if self._quitting:
                return
            self._quitting = True
        log.info("Quitting Igris")
        try:
            self.mouth.stop()
        except Exception:
            log.debug("Could not stop speech during quit", exc_info=True)
        try:
            _close_hud_window()
        except Exception:
            log.debug("Could not close the HUD window during quit", exc_info=True)
        try:
            stop_services()
        except Exception:
            log.warning("Could not stop Igris services during quit", exc_info=True)
        try:
            stop_server()
        except Exception:
            log.warning("Could not stop the Igris server during quit", exc_info=True)
        self.done = True
        try:
            target = icon or self.icon
            if target is not None:
                target.stop()
        except Exception:
            log.debug("Could not stop the tray icon", exc_info=True)
        os._exit(0)  # exit code 0 tells the watchdog not to restart us

    def _server_watch(self) -> None:
        """Restart the local API server if /health stops answering for ~30 s."""
        fails = 0
        while not self.done:
            time.sleep(10)
            if self.done:
                break
            if _api_healthy(timeout=3):
                if fails:
                    log.info("Igris server is healthy again")
                fails = 0
                continue
            fails += 1
            log.warning("Igris server health check failed (%d/3)", fails)
            if fails >= 3:
                if self._quitting:  # Quit may have begun during the health probe.
                    return
                fails = 0
                log.warning("Igris server unhealthy for 30s; restarting it")
                try:
                    _restart_server()
                    log.info("Igris server restart finished")
                except Exception:
                    log.exception("Igris server restart failed")

    def _boot(self) -> None:
        self.set_state("starting")
        ensure_services()
        # Online as soon as the brain answers; the voice models keep loading in the background.
        self.set_state("idle")
        threading.Thread(target=self._events, daemon=True, name="igris-events").start()
        threading.Thread(
            target=self._server_watch, daemon=True, name="igris-server-watch"
        ).start()
        threading.Thread(target=self.ears.run, daemon=True, name="igris-ears").start()
        self.mouth.say("Igris online.")

    def run(self) -> None:
        import pystray

        self.icon = pystray.Icon(
            "igris",
            self._image(self.COLORS["starting"]),
            self.TIPS["starting"],
            self.menu(),
        )
        threading.Thread(target=self._boot, daemon=True, name="igris-boot").start()
        self.icon.run_detached()  # tray runs in the background; the widget needs the main thread
        Widget(self).run()


def watchdog() -> None:
    """Run the app in a child process and start it again if it crashes.

    The audio and tray libraries are native code; a crash there (Windows heap corruption)
    can't be caught in Python. Quit from the tray exits with 0 and ends this too.
    """
    args = [a for a in sys.argv[1:] if a != "--child"]
    crashes: list[float] = []
    while True:
        rc = subprocess.call(
            [sys.executable, "-m", "igris.igris_desktop", "--child", *args]
        )
        if rc == 0:
            return
        now = time.time()
        crashes = [t for t in crashes if now - t < 300] + [now]
        log.error("Igris desktop exited with code %#x; restarting", rc & 0xFFFFFFFF)
        if len(crashes) > 5:  # crashing over and over: stop instead of looping forever
            log.error("Igris desktop keeps crashing; giving up")
            return
        time.sleep(3)


def main() -> None:
    HOME_DIR.mkdir(exist_ok=True)
    logging.basicConfig(
        filename=HOME_DIR / "desktop.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)  # no line per 4-second poll
    if "--child" not in sys.argv:
        watchdog()
        return
    # One copy only (a second one would answer every question twice).
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\IgrisDesktop")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        if "--open" in sys.argv:  # already running: the shortcut just opens the window
            open_hud()
            time.sleep(3)
        return
    try:  # draw the orb at real pixels (sharp) instead of letting Windows stretch it
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    load_env()
    open_hud()  # always show the window with the orb, also after a restart
    try:
        IgrisApp().run()
    except Exception:
        log.exception("Igris desktop crashed")
        raise


if __name__ == "__main__":
    if "--check" in sys.argv:  # quick self-check, no mic or tray
        assert (
            _WAKE_PREFIX.sub("", "Hey Igris, what's the time?").strip()
            == "what's the time?"
        )
        assert (
            _WAKE_PREFIX.match(" He Igris")
            and _WAKE_PREFIX.match("Igriss.")
            and not _WAKE_PREFIX.match("Igloo light")
        )
        assert _HALLUCINATION.match("Thank you.") and not _HALLUCINATION.match(
            "thank you for the help"
        )
        assert _STOP.match("stop") and not _STOP.match("stop the music")
        print("mic:", pick_mic(""), list_mics())
        print("desktop checks ok")
    else:
        main()
