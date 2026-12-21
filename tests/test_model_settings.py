"""Provider keys / active model settings endpoints (Settings > AI Models)."""

from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from igris.server import igris_brain as brain
from igris.server import model_settings

ALL_KEY_VARS = [
    "IGRIS_PROVIDER",
    "IGRIS_BRAIN_MODEL",
    "IGRIS_API_BASE",
    "IGRIS_API_KEY",
    "IGRIS_EXTRA_HEADERS",
    "OPENCODE_API_KEY",
    "GROQ_API_KEY",
    "MISTRAL_API_KEY",
    "XAI_API_KEY",
    "MOONSHOT_API_KEY",
    "MINIMAX_API_KEY",
    "ATLASCLOUD_API_KEY",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "ZAI_API_KEY",
    "DEEPSEEK_API_KEY",
    "OPENROUTER_API_KEY",
    "NVIDIA_API_KEY",
]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    for name in ALL_KEY_VARS:
        # setenv + delenv makes monkeypatch restore a key that routes create on
        # os.environ (plain delenv on an absent key registers no undo step).
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("IGRIS_HOME", str(tmp_path / "igris-home"))
    monkeypatch.setattr(brain, "_check", lambda *a, **k: None)
    monkeypatch.setattr(model_settings, "_ollama_models", lambda: (False, []))
    app = FastAPI()
    app.include_router(model_settings.router)
    return TestClient(app)


def _provider(payload: dict, pid: str) -> dict:
    return next(p for p in payload["providers"] if p["id"] == pid)


def test_fresh_overview_has_all_providers_without_secrets(client):
    r = client.get("/v1/igris/providers")
    assert r.status_code == 200
    data = r.json()
    ids = [p["id"] for p in data["providers"]]
    assert ids == model_settings.PROVIDER_ORDER
    assert "groq" in ids and "ollama" in ids and "custom" in ids
    assert all(p["signed_in"] is False for p in data["providers"])
    assert data["active"]["provider"] is None
    assert "key" not in json.dumps(data).replace("key_set", "").replace("key_var", "")


def test_save_multiple_keys_and_activate_one(client, monkeypatch, tmp_path):
    r = client.put("/v1/igris/providers/groq/key", json={"api_key": "gsk-secret-123"})
    assert r.status_code == 200
    groq = _provider(r.json(), "groq")
    assert groq["signed_in"] is True and groq["key_set"] is True
    assert "gsk-secret-123" not in r.text

    r = client.put(
        "/v1/igris/providers/mistral/key", json={"api_key": "mistral-secret"}
    )
    assert r.status_code == 200
    assert _provider(r.json(), "mistral")["signed_in"] is True
    assert _provider(r.json(), "groq")["signed_in"] is True  # kept both keys

    env_file = model_settings._keys_path()
    text = env_file.read_text(encoding="utf-8")
    assert "GROQ_API_KEY=gsk-secret-123" in text
    assert "MISTRAL_API_KEY=mistral-secret" in text
    # overview must never return the secret itself
    overview = client.get("/v1/igris/providers")
    assert "gsk-secret-123" not in overview.text
    assert "mistral-secret" not in overview.text

    r = client.post(
        "/v1/igris/providers/active", json={"provider": "groq", "model": ""}
    )
    assert r.status_code == 200
    data = r.json()
    assert data["active"]["provider"] == "groq"
    assert data["active"]["model"] == "openai/gpt-oss-120b"
    assert _provider(data, "groq")["active"] is True
    assert _provider(data, "mistral")["signed_in"] is True

    # brain reads the new env immediately
    url, headers, model = brain._endpoint(brain.CLOUD_MODEL)
    assert url == "https://api.groq.com/openai/v1/chat/completions"
    assert headers["Authorization"] == "Bearer gsk-secret-123"
    assert model == "openai/gpt-oss-120b"


def test_activate_with_explicit_model_and_keep_other_keys(client):
    client.put("/v1/igris/providers/moonshot/key", json={"api_key": "kimi-key"})
    r = client.post(
        "/v1/igris/providers/active",
        json={"provider": "kimi", "model": "kimi-k3"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["active"]["provider"] == "moonshot"
    assert data["active"]["model"] == "kimi-k3"
    url, headers, model = brain._endpoint(brain.CLOUD_MODEL)
    assert url == "https://api.moonshot.ai/v1/chat/completions"
    assert headers["Authorization"] == "Bearer kimi-key"
    assert model == "kimi-k3"


def test_custom_provider_requires_base_and_model(client):
    r = client.put(
        "/v1/igris/providers/custom/key",
        json={"api_key": "custom-key", "base_url": "https://llm.example/v1"},
    )
    assert r.status_code == 200
    assert _provider(r.json(), "custom")["signed_in"] is True
    r = client.post(
        "/v1/igris/providers/active",
        json={"provider": "custom", "model": "my-model"},
    )
    assert r.status_code == 200
    url, _, model = brain._endpoint(brain.CLOUD_MODEL)
    assert url == "https://llm.example/v1/chat/completions"
    assert model == "my-model"
    # custom's base URL must not bleed into named providers
    client.put("/v1/igris/providers/groq/key", json={"api_key": "gsk-key"})
    r = client.post("/v1/igris/providers/active", json={"provider": "groq"})
    assert r.status_code == 200
    url, _, _ = brain._endpoint(brain.CLOUD_MODEL)
    assert url == "https://api.groq.com/openai/v1/chat/completions"


def test_delete_key_rules_and_preserves_unrelated_lines(client):
    path = model_settings._keys_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# keep me\nGMAIL_ADDRESS=me@example.com\n", encoding="utf-8")
    client.put("/v1/igris/providers/groq/key", json={"api_key": "gsk-one"})
    client.put("/v1/igris/providers/mistral/key", json={"api_key": "m-one"})
    client.post("/v1/igris/providers/active", json={"provider": "groq"})
    r = client.delete("/v1/igris/providers/groq/key")
    assert r.status_code == 400  # active provider cannot be removed
    r = client.delete("/v1/igris/providers/mistral/key")
    assert r.status_code == 200
    data = r.json()
    assert _provider(data, "mistral")["signed_in"] is False
    text = path.read_text(encoding="utf-8")
    assert "GMAIL_ADDRESS=me@example.com" in text and "# keep me" in text
    assert "MISTRAL_API_KEY" not in text
    assert "GROQ_API_KEY=gsk-one" in text


def test_activate_requires_configured_key(client):
    r = client.post("/v1/igris/providers/active", json={"provider": "groq"})
    assert r.status_code == 400
    r = client.post("/v1/igris/providers/active", json={"provider": "unknown"})
    assert r.status_code == 404
    r = client.put("/v1/igris/providers/ollama/key", json={"api_key": "x"})
    assert r.status_code == 400


def test_models_fetch_parses_and_prefixes_atlascloud(client, monkeypatch):
    client.put("/v1/igris/providers/moonshot/key", json={"api_key": "k"})
    seen: dict[str, object] = {}

    class FakeResp:
        status_code = 200
        text = ""

        def __init__(self, data):
            self._data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self._data

    def fake_get(url, headers=None, timeout=None):
        seen["url"] = url
        seen["auth"] = (headers or {}).get("Authorization")
        if "atlascloud" in url:
            return FakeResp({"data": [{"id": "openai/gpt-5.4-mini"}, {"id": "x/y"}]})
        return FakeResp({"data": [{"id": "kimi-k3.1-pro"}, {"id": "kimi-k3"}]})

    monkeypatch.setattr(model_settings.httpx, "get", fake_get)
    r = client.get("/v1/igris/providers/moonshot/models")
    assert r.status_code == 200
    body = r.json()
    assert body["models"] == ["kimi-k3", "kimi-k3.1-pro"]
    assert seen["url"] == "https://api.moonshot.ai/v1/models"
    assert seen["auth"] == "Bearer k"

    client.put("/v1/igris/providers/atlascloud/key", json={"api_key": "atlas-key"})
    r = client.get("/v1/igris/providers/atlascloud/models")
    assert r.status_code == 200
    assert r.json()["models"] == ["atlascloud/openai/gpt-5.4-mini", "atlascloud/x/y"]


def test_models_fetch_without_key_and_ollama(client, monkeypatch):
    r = client.get("/v1/igris/providers/groq/models")
    assert r.status_code == 200
    assert r.json()["models"] == [] and "API key" in r.json()["error"]
    monkeypatch.setattr(
        model_settings, "_ollama_models", lambda: (True, ["qwen3.5:2b", "llama3:8b"])
    )
    r = client.get("/v1/igris/providers/ollama/models")
    assert r.status_code == 200
    assert r.json()["models"] == ["llama3:8b", "qwen3.5:2b"]
    r = client.get("/v1/igris/providers/nope/models")
    assert r.status_code == 404
