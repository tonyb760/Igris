"""Provider keys and active-model management for Igris (Settings > AI Models).

The voice brain reads IGRIS_PROVIDER / IGRIS_BRAIN_MODEL / provider keys from the
environment and ~/.igris/cloud-keys.env on every call, so switching a provider or
model here applies immediately with no restart. API keys are write-only: the
overview endpoints only ever return whether a key is set.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from igris.core.paths import get_config_dir
from igris.server import igris_brain as brain

router = APIRouter()

PROVIDER_ORDER = [
    "ollama",
    "opencode",
    "groq",
    "mistral",
    "xai",
    "moonshot",
    "minimax",
    "atlascloud",
    "gemini",
    "openai",
    "claude",
    "glm",
    "deepseek",
    "openrouter",
    "nvidia",
    "custom",
]

LABELS = {
    "ollama": "Local Ollama",
    "opencode": "OpenCode Go",
    "groq": "Groq",
    "mistral": "Mistral",
    "xai": "xAI (Grok)",
    "moonshot": "Moonshot (Kimi)",
    "minimax": "MiniMax",
    "atlascloud": "Atlas Cloud",
    "gemini": "Gemini",
    "openai": "OpenAI",
    "claude": "Claude",
    "glm": "GLM (Z.ai)",
    "deepseek": "DeepSeek",
    "openrouter": "OpenRouter",
    "nvidia": "NVIDIA",
    "custom": "Custom (OpenAI-compatible)",
}

OPENCODE_MODELS_URL = "https://opencode.ai/inference/go/v1/models"
_LOCK = threading.Lock()


def _keys_path() -> Path:
    return get_config_dir() / "cloud-keys.env"


def _canonical(provider: str) -> str:
    name = (provider or "").strip().lower()
    return brain.PROVIDER_ALIASES.get(name, name)


def _file_keys() -> dict[str, str]:
    keys: dict[str, str] = {}
    path = _keys_path()
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except OSError:
        return keys
    for line in raw.splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        k, v = text.split("=", 1)
        val = v.strip()
        if (val.startswith('"') and val.endswith('"')) or (
            val.startswith("'") and val.endswith("'")
        ):
            val = val[1:-1]
        keys[k.strip()] = val
    return keys


def _env_or_file(name: str, file_keys: dict[str, str] | None = None) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    if file_keys is None:
        file_keys = _file_keys()
    return file_keys.get(name, "").strip()


def _key_for(provider: str, file_keys: dict[str, str] | None = None) -> str:
    if provider == "ollama":
        return ""
    if provider not in brain.PROVIDERS:
        return ""
    if file_keys is None:
        file_keys = _file_keys()
    _, key_name, _ = brain.PROVIDERS[provider]
    key = _env_or_file(key_name, file_keys)
    if provider == "opencode" and not key:
        # Legacy Igris configs stored the OpenCode Go key in IGRIS_API_KEY.
        key = _env_or_file("IGRIS_API_KEY", file_keys)
    return key


def _custom_base(file_keys: dict[str, str] | None = None) -> str:
    return _env_or_file("IGRIS_API_BASE", file_keys).rstrip("/")


def _write_env(updates: dict[str, str], remove: list[str] | None = None) -> None:
    """Merge updates into cloud-keys.env, preserving comments/unrelated lines."""
    remove_set = {k for k in (remove or []) if k not in updates}
    path = _keys_path()
    with _LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        existing: list[str] = []
        if path.exists():
            try:
                backup = path.with_name(
                    f"{path.name}.backup.{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
                )
                if not backup.exists():
                    backup.write_bytes(path.read_bytes())
            except OSError:
                pass
            try:
                existing = path.read_text(encoding="utf-8-sig").splitlines()
            except OSError:
                existing = []
        out: list[str] = []
        seen: set[str] = set()
        for line in existing:
            text = line.strip()
            if text and not text.startswith("#") and "=" in line:
                key = line.split("=", 1)[0].strip()
                if key in remove_set:
                    continue
                if key in updates:
                    if key not in seen:
                        out.append(f"{key}={updates[key]}")
                        seen.add(key)
                    continue
            out.append(line)
        for key, value in updates.items():
            if key not in seen:
                out.append(f"{key}={value}")
                seen.add(key)
        tmp = path.with_name(f"{path.name}.tmp")
        tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
        os.replace(tmp, path)


def _current_provider() -> str | None:
    name = _canonical(os.environ.get("IGRIS_PROVIDER", ""))
    if name in PROVIDER_ORDER:
        return name
    if not name:
        # Fall back to the config file if the process env did not load it.
        file_name = _canonical(_env_or_file("IGRIS_PROVIDER"))
        if file_name in PROVIDER_ORDER:
            return file_name
    return None


def _ollama_models() -> tuple[bool, list[str]]:
    try:
        r = httpx.get(f"{brain._ollama_base()}/api/tags", timeout=2.5)
        r.raise_for_status()
        data = r.json()
        models = []
        for item in data.get("models", []):
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                models.append(item["name"])
        return True, sorted(set(models))
    except Exception:
        return False, []


def _overview() -> dict[str, Any]:
    file_keys = _file_keys()
    active_name = _current_provider()
    env_model = (
        os.environ.get("IGRIS_BRAIN_MODEL", "").strip()
        or file_keys.get("IGRIS_BRAIN_MODEL", "").strip()
    )
    active_model = env_model
    if active_name == "custom":
        active_model = active_model or ""
    elif active_name and active_name in brain.PROVIDERS and not active_model:
        active_model = brain.PROVIDERS[active_name][2]

    providers: list[dict[str, Any]] = []
    ollama_ok = False
    ollama_list: list[str] = []
    for pid in PROVIDER_ORDER:
        if pid == "ollama":
            ollama_ok, ollama_list = _ollama_models()
            providers.append(
                {
                    "id": pid,
                    "label": LABELS[pid],
                    "kind": "local",
                    "key_var": "",
                    "key_set": False,
                    "signed_in": ollama_ok,
                    "available": ollama_ok,
                    "base_url": f"{brain._ollama_base()}/v1",
                    "default_model": brain.OLLAMA_DEFAULT_MODEL,
                    "active": active_name == pid,
                    "active_model": active_model if active_name == pid else "",
                    "model_count": len(ollama_list),
                    "models": ollama_list,
                }
            )
            continue
        if pid not in brain.PROVIDERS:
            continue
        base, key_name, default = brain.PROVIDERS[pid]
        key = _key_for(pid, file_keys)
        base_value = _custom_base(file_keys) if pid == "custom" else base
        if pid == "custom":
            signed_in = bool(key) and bool(base_value)
        else:
            signed_in = bool(key)
        providers.append(
            {
                "id": pid,
                "label": LABELS[pid],
                "kind": "direct",
                "key_var": key_name,
                "key_set": bool(key),
                "signed_in": signed_in,
                "base_url": base_value,
                "base_url_set": bool(base_value),
                "default_model": default,
                "active": active_name == pid,
                "active_model": active_model if active_name == pid else "",
            }
        )

    active_label = LABELS.get(active_name or "", "OmniRoute default")
    return {
        "active": {
            "provider": active_name,
            "label": active_label,
            "model": active_model,
        },
        "providers": providers,
    }


def _parse_model_ids(data: Any) -> list[str]:
    items: list[Any] = []
    if isinstance(data, dict):
        for field_name in ("data", "models", "result"):
            val = data.get(field_name)
            if isinstance(val, list):
                items = val
                break
    elif isinstance(data, list):
        items = data
    out: list[str] = []
    for item in items:
        mid = item
        if isinstance(item, dict):
            mid = (
                item.get("id")
                or item.get("name")
                or item.get("model")
                or item.get("slug")
            )
        if isinstance(mid, str) and mid.strip():
            out.append(mid.strip())
    return sorted(set(out))


def _error_text(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        r = exc.response
        body = (r.text or "").strip().replace("\n", " ")[:140]
        return f"HTTP {r.status_code}" + (f": {body}" if body else "")
    return f"{type(exc).__name__}: {str(exc)[:160]}"


def _fetch_models(provider: str) -> dict[str, Any]:
    provider = _canonical(provider)
    if provider not in PROVIDER_ORDER:
        raise HTTPException(status_code=404, detail=f"Unknown provider: {provider}")
    default = (
        brain.OLLAMA_DEFAULT_MODEL
        if provider == "ollama"
        else brain.PROVIDERS[provider][2]
    )
    result: dict[str, Any] = {
        "provider": provider,
        "default_model": default,
        "models": [],
        "error": "",
    }
    if provider == "ollama":
        ok, models = _ollama_models()
        result["models"] = sorted(set(models))
        if not ok:
            result["error"] = (
                f"Ollama is not running at {brain._ollama_base()}. "
                "Start Ollama or check OLLAMA_HOST."
            )
        return result

    file_keys = _file_keys()
    key = _key_for(provider, file_keys)
    if not key:
        result["error"] = f"Add a {LABELS[provider]} API key first."
        return result

    headers = {"Authorization": f"Bearer {key}"}
    if provider == "opencode":
        headers.update(brain._opencode_headers())
    headers.update(brain._extra_headers())

    if provider == "custom":
        base = _custom_base(file_keys)
        if not base:
            result["error"] = "Enter the base URL for the custom provider."
            return result
        urls = [f"{base}/models"]
    elif provider == "opencode":
        urls = [
            OPENCODE_MODELS_URL,
            f"{brain.PROVIDERS[provider][0].rstrip('/')}/models",
        ]
    else:
        urls = [f"{brain.PROVIDERS[provider][0].rstrip('/')}/models"]

    last_error = ""
    for url in urls:
        try:
            r = httpx.get(url, headers=headers, timeout=12.0)
            r.raise_for_status()
            models = _parse_model_ids(r.json())
            if provider == "atlascloud":
                models = sorted(
                    {
                        m if m.startswith("atlascloud/") else f"atlascloud/{m}"
                        for m in models
                    }
                )
            if len(models) > 500:
                models = models[:500]
            result["models"] = models
            result["error"] = ""
            return result
        except Exception as exc:  # noqa: BLE001 - shown in the settings panel
            last_error = _error_text(exc)
    result["error"] = last_error or "Could not load models from this provider."
    return result


class KeyBody(BaseModel):
    api_key: str = Field(default="", max_length=4096)
    base_url: str = Field(default="", max_length=2048)


class ActiveBody(BaseModel):
    provider: str = Field(min_length=1, max_length=64)
    model: str = Field(default="", max_length=256)
    base_url: str = Field(default="", max_length=2048)


@router.get("/v1/igris/providers")
def igris_providers(request: Request) -> dict[str, Any]:
    brain._check(request)
    return _overview()


@router.put("/v1/igris/providers/{provider}/key")
def igris_provider_save_key(
    provider: str, body: KeyBody, request: Request
) -> dict[str, Any]:
    brain._check(request, json_body=True)
    provider = _canonical(provider)
    if provider == "ollama":
        raise HTTPException(
            status_code=400, detail="Ollama is local and needs no API key."
        )
    if provider not in brain.PROVIDERS:
        raise HTTPException(status_code=404, detail=f"Unknown provider: {provider}")
    api_key = body.api_key.strip()
    if not api_key:
        raise HTTPException(status_code=400, detail="API key cannot be empty.")
    _, key_name, _ = brain.PROVIDERS[provider]
    updates: dict[str, str] = {key_name: api_key}
    if provider == "custom":
        base = body.base_url.strip().rstrip("/")
        if not base:
            raise HTTPException(
                status_code=400, detail="Base URL is required for the custom provider."
            )
        if not base.startswith(("http://", "https://")):
            raise HTTPException(
                status_code=400, detail="Base URL must start with http:// or https://."
            )
        updates["IGRIS_API_BASE"] = base
        os.environ["IGRIS_API_BASE"] = base
    elif body.base_url.strip():
        raise HTTPException(
            status_code=400,
            detail="Base URL is only configurable for the custom provider.",
        )
    _write_env(updates)
    os.environ[key_name] = api_key
    return _overview()


@router.delete("/v1/igris/providers/{provider}/key")
def igris_provider_delete_key(provider: str, request: Request) -> dict[str, Any]:
    brain._check(request)
    provider = _canonical(provider)
    if provider == "ollama":
        raise HTTPException(
            status_code=400, detail="Ollama is local and needs no API key."
        )
    if provider not in brain.PROVIDERS:
        raise HTTPException(status_code=404, detail=f"Unknown provider: {provider}")
    if _current_provider() == provider:
        raise HTTPException(
            status_code=400,
            detail=f"{LABELS[provider]} is the active provider. Switch to another model first.",
        )
    _, key_name, _ = brain.PROVIDERS[provider]
    remove = [key_name]
    os.environ.pop(key_name, None)
    if provider == "custom":
        remove.append("IGRIS_API_BASE")
        os.environ.pop("IGRIS_API_BASE", None)
    _write_env({}, remove)
    return _overview()


@router.get("/v1/igris/providers/{provider}/models")
def igris_provider_models(provider: str, request: Request) -> dict[str, Any]:
    brain._check(request)
    return _fetch_models(provider)


@router.post("/v1/igris/providers/active")
def igris_provider_set_active(body: ActiveBody, request: Request) -> dict[str, Any]:
    brain._check(request, json_body=True)
    provider = _canonical(body.provider)
    if provider not in PROVIDER_ORDER:
        raise HTTPException(status_code=404, detail=f"Unknown provider: {provider}")
    model = body.model.strip()
    updates: dict[str, str] = {}
    if provider == "ollama":
        model = model or brain.OLLAMA_DEFAULT_MODEL
    else:
        key = _key_for(provider)
        if not key:
            raise HTTPException(
                status_code=400,
                detail=f"Add a {LABELS[provider]} API key first.",
            )
        if provider == "custom":
            base = body.base_url.strip().rstrip("/") or _custom_base()
            if not base:
                raise HTTPException(
                    status_code=400,
                    detail="Set the base URL for the custom provider first.",
                )
            if not base.startswith(("http://", "https://")):
                raise HTTPException(
                    status_code=400,
                    detail="Base URL must start with http:// or https://.",
                )
            if not model:
                raise HTTPException(
                    status_code=400, detail="Enter a model ID for the custom provider."
                )
            updates["IGRIS_API_BASE"] = base
            os.environ["IGRIS_API_BASE"] = base
        else:
            model = model or brain.PROVIDERS[provider][2]
    updates["IGRIS_PROVIDER"] = provider
    updates["IGRIS_BRAIN_MODEL"] = model
    _write_env(updates)
    os.environ["IGRIS_PROVIDER"] = provider
    os.environ["IGRIS_BRAIN_MODEL"] = model
    return _overview()
