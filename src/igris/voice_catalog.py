"""Voice catalog, packs, and install/enable helpers for Igris voices.

The installer and Settings > Voice use the same pack definitions so a fresh
install only enables the voices the user picked, and more packs can be enabled
(and their small Kokoro voice files downloaded) later in Settings.

This module is deliberately lightweight: Kokoro / torch / huggingface_hub are
imported only when downloading or checking a local Kokoro voice file.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Iterable

KOKORO_REPO_ID = "hexgrad/Kokoro-82M"

# Every voice in the UI belongs to exactly one pack. "recommended" packs are
# ticked by default in the installer; users can enable more in Settings.
PACKS: list[dict[str, Any]] = [
    {
        "id": "en-core",
        "label": "English - recommended",
        "language": "en",
        "description": "Highest-rated English voices (Kokoro + Edge)",
        "recommended": True,
        "voices": [
            {
                "id": "af_heart",
                "engine": "kokoro",
                "name": "Heart - US female (best)",
                "language": "en-US",
                "gender": "female",
                "grade": "A",
            },
            {
                "id": "af_bella",
                "engine": "kokoro",
                "name": "Bella - US female",
                "language": "en-US",
                "gender": "female",
                "grade": "A-",
            },
            {
                "id": "af_nicole",
                "engine": "kokoro",
                "name": "Nicole - US female",
                "language": "en-US",
                "gender": "female",
                "grade": "B-",
            },
            {
                "id": "bf_emma",
                "engine": "kokoro",
                "name": "Emma - UK female",
                "language": "en-GB",
                "gender": "female",
                "grade": "B-",
            },
            {
                "id": "bm_george",
                "engine": "kokoro",
                "name": "George - UK male",
                "language": "en-GB",
                "gender": "male",
                "grade": "C",
            },
            {
                "id": "en-US-ChristopherNeural",
                "engine": "igris",
                "name": "Christopher - US male (default, deep)",
                "language": "en-US",
                "gender": "male",
            },
            {
                "id": "en-US-AndrewNeural",
                "engine": "igris",
                "name": "Andrew - US male (warm)",
                "language": "en-US",
                "gender": "male",
            },
            {
                "id": "en-GB-OliverNeural",
                "engine": "igris",
                "name": "Oliver - UK male",
                "language": "en-GB",
                "gender": "male",
            },
            {
                "id": "en-US-AvaNeural",
                "engine": "igris",
                "name": "Ava - US female",
                "language": "en-US",
                "gender": "female",
            },
            {
                "id": "en-GB-HollieNeural",
                "engine": "igris",
                "name": "Hollie - UK female",
                "language": "en-GB",
                "gender": "female",
            },
        ],
    },
    {
        "id": "en-extra",
        "label": "English - extra voices",
        "language": "en",
        "description": "Additional English Kokoro and Edge voices",
        "recommended": False,
        "voices": [
            {
                "id": "af_sarah",
                "engine": "kokoro",
                "name": "Sarah - US female",
                "language": "en-US",
                "gender": "female",
                "grade": "C+",
            },
            {
                "id": "bf_isabella",
                "engine": "kokoro",
                "name": "Isabella - UK female",
                "language": "en-GB",
                "gender": "female",
                "grade": "C",
            },
            {
                "id": "am_fenrir",
                "engine": "kokoro",
                "name": "Fenrir - US male",
                "language": "en-US",
                "gender": "male",
                "grade": "C+",
            },
            {
                "id": "am_michael",
                "engine": "kokoro",
                "name": "Michael - US male",
                "language": "en-US",
                "gender": "male",
                "grade": "C+",
            },
            {
                "id": "am_puck",
                "engine": "kokoro",
                "name": "Puck - US male",
                "language": "en-US",
                "gender": "male",
                "grade": "C+",
            },
            {
                "id": "am_adam",
                "engine": "kokoro",
                "name": "Adam - US male (weaker)",
                "language": "en-US",
                "gender": "male",
                "grade": "F+",
            },
            {
                "id": "bm_fable",
                "engine": "kokoro",
                "name": "Fable - UK male",
                "language": "en-GB",
                "gender": "male",
                "grade": "C",
            },
            {
                "id": "bm_lewis",
                "engine": "kokoro",
                "name": "Lewis - UK male (weaker)",
                "language": "en-GB",
                "gender": "male",
                "grade": "D+",
            },
            {
                "id": "en-US-BrianNeural",
                "engine": "igris",
                "name": "Brian - US male",
                "language": "en-US",
                "gender": "male",
            },
            {
                "id": "en-US-GuyNeural",
                "engine": "igris",
                "name": "Guy - US male (news)",
                "language": "en-US",
                "gender": "male",
            },
            {
                "id": "en-US-RogerNeural",
                "engine": "igris",
                "name": "Roger - US male",
                "language": "en-US",
                "gender": "male",
            },
            {
                "id": "en-US-EricNeural",
                "engine": "igris",
                "name": "Eric - US male",
                "language": "en-US",
                "gender": "male",
            },
            {
                "id": "en-US-EmmaNeural",
                "engine": "igris",
                "name": "Emma - US female",
                "language": "en-US",
                "gender": "female",
            },
            {
                "id": "en-IN-PrabhatNeural",
                "engine": "igris",
                "name": "Prabhat - India male",
                "language": "en-IN",
                "gender": "male",
            },
            {
                "id": "en-IN-NeerjaNeural",
                "engine": "igris",
                "name": "Neerja - India female",
                "language": "en-IN",
                "gender": "female",
            },
        ],
    },
    {
        "id": "fr",
        "label": "French",
        "language": "fr",
        "description": "Siwis (Kokoro) + Yves, Yvette (Edge)",
        "recommended": False,
        "voices": [
            {
                "id": "ff_siwis",
                "engine": "kokoro",
                "name": "Siwis - French female",
                "language": "fr-FR",
                "gender": "female",
                "grade": "B-",
            },
            {
                "id": "fr-FR-YvesNeural",
                "engine": "igris",
                "name": "Yves - French male",
                "language": "fr-FR",
                "gender": "male",
            },
            {
                "id": "fr-FR-YvetteNeural",
                "engine": "igris",
                "name": "Yvette - French female",
                "language": "fr-FR",
                "gender": "female",
            },
        ],
    },
    {
        "id": "es",
        "label": "Spanish",
        "language": "es",
        "description": "Dora, Alex, Santa (Kokoro) + Alvaro, Elvira, Ximena (Edge)",
        "recommended": False,
        "voices": [
            {
                "id": "ef_dora",
                "engine": "kokoro",
                "name": "Dora - Spanish female",
                "language": "es-ES",
                "gender": "female",
            },
            {
                "id": "em_alex",
                "engine": "kokoro",
                "name": "Alex - Spanish male",
                "language": "es-ES",
                "gender": "male",
            },
            {
                "id": "em_santa",
                "engine": "kokoro",
                "name": "Santa - Spanish male",
                "language": "es-ES",
                "gender": "male",
            },
            {
                "id": "es-ES-AlvaroNeural",
                "engine": "igris",
                "name": "\u00c1lvaro - Spanish male",
                "language": "es-ES",
                "gender": "male",
            },
            {
                "id": "es-ES-ElviraNeural",
                "engine": "igris",
                "name": "Elvira - Spanish female",
                "language": "es-ES",
                "gender": "female",
            },
            {
                "id": "es-ES-XimenaNeural",
                "engine": "igris",
                "name": "Ximena - Spanish female",
                "language": "es-ES",
                "gender": "female",
            },
        ],
    },
    {
        "id": "it",
        "label": "Italian",
        "language": "it",
        "description": "Sara, Nicola (Kokoro) + Diego, Isabella (Edge)",
        "recommended": False,
        "voices": [
            {
                "id": "if_sara",
                "engine": "kokoro",
                "name": "Sara - Italian female",
                "language": "it-IT",
                "gender": "female",
                "grade": "C",
            },
            {
                "id": "im_nicola",
                "engine": "kokoro",
                "name": "Nicola - Italian male",
                "language": "it-IT",
                "gender": "male",
            },
            {
                "id": "it-IT-DiegoNeural",
                "engine": "igris",
                "name": "Diego - Italian male",
                "language": "it-IT",
                "gender": "male",
            },
            {
                "id": "it-IT-IsabellaNeural",
                "engine": "igris",
                "name": "Isabella - Italian female",
                "language": "it-IT",
                "gender": "female",
            },
        ],
    },
    {
        "id": "de",
        "label": "German",
        "language": "de",
        "description": "Christoph, Tanja (Edge online; Kokoro has no German voices)",
        "recommended": False,
        "voices": [
            {
                "id": "de-DE-ChristophNeural",
                "engine": "igris",
                "name": "Christoph - German male",
                "language": "de-DE",
                "gender": "male",
            },
            {
                "id": "de-DE-TanjaNeural",
                "engine": "igris",
                "name": "Tanja - German female",
                "language": "de-DE",
                "gender": "female",
            },
        ],
    },
    {
        "id": "hi",
        "label": "Hindi",
        "language": "hi",
        "description": "Alpha, Omega (Kokoro)",
        "recommended": False,
        "voices": [
            {
                "id": "hf_alpha",
                "engine": "kokoro",
                "name": "Alpha - Hindi female",
                "language": "hi-IN",
                "gender": "female",
                "grade": "C",
            },
            {
                "id": "hm_omega",
                "engine": "kokoro",
                "name": "Omega - Hindi male",
                "language": "hi-IN",
                "gender": "male",
                "grade": "C",
            },
        ],
    },
]

PACK_IDS: tuple[str, ...] = tuple(p["id"] for p in PACKS)
RECOMMENDED_PACK_IDS: tuple[str, ...] = tuple(
    p["id"] for p in PACKS if p.get("recommended")
)

# Voice id -> (pack id, voice metadata)
VOICE_INDEX: dict[str, dict[str, Any]] = {}
VOICE_PACK: dict[str, str] = {}
for _pack in PACKS:
    for _voice in _pack["voices"]:
        VOICE_INDEX[_voice["id"]] = {**_voice, "pack": _pack["id"]}
        VOICE_PACK[_voice["id"]] = _pack["id"]


def all_pack_ids() -> list[str]:
    return list(PACK_IDS)


def normalize_packs(
    packs: Iterable[str] | None, *, allow_empty: bool = False
) -> list[str]:
    """Return valid pack ids in catalog order (raises on unknown/empty)."""
    wanted = {str(p or "").strip().lower() for p in (packs or [])}
    unknown = sorted(wanted - set(PACK_IDS))
    if unknown:
        raise ValueError(f"Unknown voice pack(s): {', '.join(unknown)}")
    out = [pid for pid in PACK_IDS if pid in wanted]
    if not out and not allow_empty:
        raise ValueError("Enable at least one voice pack")
    return out


def enabled_pack_ids(raw: Any) -> list[str]:
    """Interpret a voice.json 'voice_packs' value; missing/invalid => all packs."""
    if not isinstance(raw, (list, tuple)):
        return all_pack_ids()
    try:
        return normalize_packs([str(x) for x in raw])
    except ValueError:
        return all_pack_ids()


def voices_for_packs(packs: Iterable[str]) -> list[dict[str, Any]]:
    wanted = set(normalize_packs(packs, allow_empty=True))
    return [v for v in VOICE_INDEX.values() if v["pack"] in wanted]


def kokoro_voice_ids_for_packs(packs: Iterable[str]) -> list[str]:
    return [
        v["id"]
        for v in voices_for_packs(packs)
        if v.get("engine") == "kokoro"
    ]


def first_voice_for_engine(packs: Iterable[str], engine: str) -> dict[str, Any] | None:
    for voice in voices_for_packs(packs):
        if voice.get("engine") == engine:
            return voice
    return None


def preferred_for_packs(packs: Iterable[str]) -> dict[str, Any]:
    """Fresh-install voice preference defaults for the enabled packs."""
    chosen = (
        normalize_packs(packs, allow_empty=True)
        or list(RECOMMENDED_PACK_IDS)
        or ["en-core"]
    )
    voices = voices_for_packs(chosen)
    kokoro = next((v for v in voices if v.get("engine") == "kokoro"), None)
    edge = next((v for v in voices if v.get("engine") == "igris"), None)
    # Highest-rated local voice (Heart) is the advertised default when available;
    # otherwise fall back to the first Edge voice in the chosen packs.
    preferred = kokoro or edge or voices[0]
    lang = preferred.get("language") or "en-US"
    engine = "kokoro" if preferred.get("engine") == "kokoro" else "igris"
    igris_voice = edge["id"] if edge else "en-US-ChristopherNeural"
    kokoro_voice = kokoro["id"] if kokoro else "af_heart"
    if engine == "igris":
        if edge:
            igris_voice = edge["id"]
        kokoro_voice = "bm_george"
    return {
        "engine": engine,
        "igris_voice": igris_voice,
        "kokoro_voice": kokoro_voice,
        "speed": 1.0,
        "language": lang,
        "call_me": "sir",
        "reply_style": "short",
        "stt_accuracy": "fast",
    }


def kokoro_voice_installed(voice_id: str) -> bool:
    """True when Kokoro's voices/<id>.pt is already in the Hugging Face cache."""
    if not voice_id:
        return False
    try:
        from huggingface_hub import try_to_load_from_cache
    except Exception:
        return False
    try:
        cached = try_to_load_from_cache(
            repo_id=KOKORO_REPO_ID, filename=f"voices/{voice_id}.pt"
        )
        return isinstance(cached, str) and Path(cached).is_file()
    except Exception:
        return False


def download_kokoro_voices(voice_ids: Iterable[str]) -> dict[str, bool]:
    """Best-effort download of Kokoro voice files; returns id -> ok."""
    ids = [str(v).strip() for v in dict.fromkeys(voice_ids) if str(v).strip()]
    results: dict[str, bool] = {}
    if not ids:
        return results
    # Avoid noisy symlink warnings on Windows during installer/setup logs.
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    try:
        from huggingface_hub import hf_hub_download
    except Exception:
        return {vid: False for vid in ids}
    for vid in ids:
        try:
            hf_hub_download(repo_id=KOKORO_REPO_ID, filename=f"voices/{vid}.pt")
            results[vid] = True
        except Exception:
            results[vid] = False
    return results


def catalog_payload(
    enabled_packs: Iterable[str] | None = None,
    *,
    downloading: bool = False,
) -> dict[str, Any]:
    """JSON payload for GET/POST /v1/igris/voice-catalog."""
    enabled = (
        enabled_pack_ids(enabled_packs)
        if enabled_packs is not None
        else all_pack_ids()
    )
    packs: list[dict[str, Any]] = []
    for pack in PACKS:
        voices = []
        for voice in pack["voices"]:
            item = dict(voice)
            if voice.get("engine") == "kokoro":
                item["installed"] = kokoro_voice_installed(voice["id"])
                item["downloadable"] = True
            else:
                # Edge neural voices are cloud voices; nothing to download.
                item["installed"] = True
                item["downloadable"] = False
            voices.append(item)
        packs.append(
            {
                "id": pack["id"],
                "label": pack["label"],
                "language": pack["language"],
                "description": pack["description"],
                "recommended": bool(pack.get("recommended")),
                "enabled": pack["id"] in enabled,
                "voices": voices,
            }
        )
    return {
        "packs": packs,
        "enabled": enabled,
        "recommended": list(RECOMMENDED_PACK_IDS),
        "downloading": bool(downloading),
    }


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def apply_install_packs(
    packs: Iterable[str],
    config_file: str | os.PathLike[str],
    *,
    download: bool = True,
) -> dict[str, Any]:
    """Merge installer-chosen packs into voice.json and download Kokoro voices.

    Existing user preferences (engine, voices, speed, language, call_me, ...)
    are preserved. A brand-new voice.json also gets sensible default
    engine/voice/language values for the chosen packs.
    """
    selected = normalize_packs(packs)
    path = Path(config_file)
    existing: dict[str, Any] = {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            existing = raw
    except (OSError, ValueError):
        existing = {}
    is_new = not existing
    data = dict(existing)
    if is_new:
        defaults = preferred_for_packs(selected)
        defaults["voice_packs"] = selected
        data = defaults
    elif "voice_packs" not in existing:
        # Legacy v1.0.3 voice.json had no packs (all voices were available):
        # keep every pack enabled on upgrade so no existing voice disappears.
        packs_to_store = all_pack_ids()
        if not str(data.get("engine") or "").strip():
            defaults = preferred_for_packs(selected)
            defaults.update(data)
            data = defaults
        data["voice_packs"] = packs_to_store
    else:
        data["voice_packs"] = selected
        if not str(data.get("engine") or "").strip():
            defaults = preferred_for_packs(selected)
            defaults["voice_packs"] = selected
            data = {**defaults, **data}
    _write_json_atomic(path, data)
    downloads: dict[str, bool] = {}
    if download:
        downloads = download_kokoro_voices(kokoro_voice_ids_for_packs(selected))
    return {"packs": selected, "path": str(path), "downloads": downloads}


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Igris voice catalog helper")
    sub = parser.add_subparsers(dest="cmd", required=True)
    apply_p = sub.add_parser("apply", help="Apply installer voice packs")
    apply_p.add_argument("--packs", required=True, help="Comma-separated pack ids")
    apply_p.add_argument("--config-file", required=True, help="Path to voice.json")
    apply_p.add_argument("--no-download", action="store_true")
    list_p = sub.add_parser("list", help="Print pack ids and voices")
    _ = list_p
    args = parser.parse_args(argv)
    if args.cmd == "apply":
        packs = [p.strip() for p in str(args.packs).split(",") if p.strip()]
        result = apply_install_packs(
            packs, args.config_file, download=not args.no_download
        )
        print(json.dumps(result))
        return 0
    print(json.dumps({"packs": [p["id"] for p in PACKS]}))
    return 0


if __name__ == "__main__":  # pragma: no cover - small CLI
    sys.exit(_main())
