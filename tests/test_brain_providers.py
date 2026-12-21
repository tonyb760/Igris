"""IGRIS_PROVIDER sends the voice brain straight to a provider instead of OmniRoute."""

from igris.server import igris_brain as b


def test_default_is_omniroute(monkeypatch):
    monkeypatch.delenv("IGRIS_PROVIDER", raising=False)
    monkeypatch.delenv("IGRIS_BRAIN_MODEL", raising=False)
    url, headers, model = b._endpoint(b.CLOUD_MODEL)
    assert url == f"{b.OMNIROUTE}/v1/chat/completions"
    assert headers == {} and model == b.CLOUD_MODEL


def test_each_provider_gets_its_url_key_and_model(monkeypatch):
    monkeypatch.delenv("IGRIS_BRAIN_MODEL", raising=False)
    monkeypatch.delenv("IGRIS_EXTRA_HEADERS", raising=False)
    monkeypatch.delenv("IGRIS_API_BASE", raising=False)
    for name, (base, key_name, default) in b.PROVIDERS.items():
        if name in ("custom", "ollama", "atlascloud"):
            continue
        monkeypatch.setenv("IGRIS_PROVIDER", name.upper())
        monkeypatch.setenv(key_name, "test-key")
        url, headers, model = b._endpoint(b.CLOUD_MODEL)
        assert url == f"{base}/chat/completions"
        assert headers["Authorization"] == "Bearer test-key"
        assert model == default
        assert b._endpoint("my-model")[2] == "my-model"  # explicit model wins


def test_brain_model_env_overrides_named_provider_default(monkeypatch):
    monkeypatch.setenv("IGRIS_PROVIDER", "opencode")
    monkeypatch.setenv("OPENCODE_API_KEY", "test-key")
    monkeypatch.setenv("IGRIS_BRAIN_MODEL", "another-model")
    assert b._endpoint(b.CLOUD_MODEL)[2] == "another-model"


def test_custom_provider_uses_its_base(monkeypatch):
    monkeypatch.setenv("IGRIS_PROVIDER", "custom")
    monkeypatch.setenv("IGRIS_API_BASE", "https://llm.example/v1/")
    monkeypatch.setenv("IGRIS_API_KEY", "k")
    assert b._endpoint("m")[0] == "https://llm.example/v1/chat/completions"


def test_api_base_override_only_applies_to_custom(monkeypatch):
    monkeypatch.setenv("IGRIS_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("IGRIS_API_BASE", "https://wrong.example/v1")
    monkeypatch.delenv("IGRIS_BRAIN_MODEL", raising=False)
    url, _, _ = b._endpoint(b.CLOUD_MODEL)
    assert url == "https://api.groq.com/openai/v1/chat/completions"


def test_opencode_provider_builds_url_key_and_required_headers(monkeypatch):
    monkeypatch.delenv("IGRIS_BRAIN_MODEL", raising=False)
    monkeypatch.delenv("IGRIS_EXTRA_HEADERS", raising=False)
    monkeypatch.delenv("IGRIS_API_BASE", raising=False)
    monkeypatch.setenv("IGRIS_PROVIDER", "opencode")
    monkeypatch.setenv("OPENCODE_API_KEY", "oc_sk_test")
    url, headers, model = b._endpoint(b.CLOUD_MODEL)
    assert url == "https://opencode.ai/inference/go/openai/v1/chat/completions"
    assert headers["Authorization"] == "Bearer oc_sk_test"
    assert headers["User-Agent"] == "Igris-VoiceAssistant/1.0"
    assert headers["x-opencode-session"] == "ses_igris_local_0001"
    assert model == "deepseek-v4.1-flash"


def test_opencode_accepts_alias_key_and_session_overrides(monkeypatch):
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.delenv("IGRIS_BRAIN_MODEL", raising=False)
    monkeypatch.setenv("IGRIS_PROVIDER", "opencode-go")
    monkeypatch.setenv("IGRIS_API_KEY", "oc_sk_legacy")
    monkeypatch.setenv("IGRIS_OPENCODE_SESSION", "ses_custom_123")
    url, headers, _ = b._endpoint(b.CLOUD_MODEL)
    assert url.startswith("https://opencode.ai/inference/go/openai/v1/")
    assert headers["Authorization"] == "Bearer oc_sk_legacy"
    assert headers["x-opencode-session"] == "ses_custom_123"


def test_ollama_provider_uses_local_host_without_auth(monkeypatch):
    monkeypatch.delenv("IGRIS_BRAIN_MODEL", raising=False)
    monkeypatch.delenv("IGRIS_EXTRA_HEADERS", raising=False)
    monkeypatch.setenv("IGRIS_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:11434/")
    url, headers, model = b._endpoint(b.CLOUD_MODEL)
    assert url == "http://127.0.0.1:11434/v1/chat/completions"
    assert headers == {}
    assert model == "qwen3.5:2b"


def test_ollama_provider_uses_brain_model_override(monkeypatch):
    monkeypatch.setenv("IGRIS_PROVIDER", "ollama")
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    monkeypatch.setenv("IGRIS_BRAIN_MODEL", "qwen3.5:9b")
    url, headers, model = b._endpoint(b.CLOUD_MODEL)
    assert url == "http://localhost:11434/v1/chat/completions"
    assert headers == {}
    assert model == "qwen3.5:9b"


def test_ollama_host_without_scheme_and_bind_all_is_normalized(monkeypatch):
    monkeypatch.setenv("IGRIS_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_HOST", "0.0.0.0:11434")
    monkeypatch.delenv("IGRIS_BRAIN_MODEL", raising=False)
    url, _, _ = b._endpoint(b.CLOUD_MODEL)
    assert url == "http://localhost:11434/v1/chat/completions"


def test_new_direct_providers_have_expected_endpoints_and_defaults(monkeypatch):
    monkeypatch.delenv("IGRIS_BRAIN_MODEL", raising=False)
    monkeypatch.delenv("IGRIS_EXTRA_HEADERS", raising=False)
    monkeypatch.delenv("IGRIS_API_BASE", raising=False)
    expected = {
        "groq": (
            "https://api.groq.com/openai/v1",
            "GROQ_API_KEY",
            "openai/gpt-oss-120b",
        ),
        "mistral": (
            "https://api.mistral.ai/v1",
            "MISTRAL_API_KEY",
            "mistral-small-latest",
        ),
        "xai": ("https://api.x.ai/v1", "XAI_API_KEY", "grok-4.7"),
        "moonshot": ("https://api.moonshot.ai/v1", "MOONSHOT_API_KEY", "kimi-k3.1-pro"),
        "minimax": ("https://api.minimax.io/v1", "MINIMAX_API_KEY", "MiniMax-M3"),
    }
    for name, (base, key_name, default) in expected.items():
        monkeypatch.setenv("IGRIS_PROVIDER", name)
        monkeypatch.setenv(key_name, f"{name}-key")
        url, headers, model = b._endpoint(b.CLOUD_MODEL)
        assert url == f"{base}/chat/completions"
        assert headers == {"Authorization": f"Bearer {name}-key"}
        assert model == default


def test_atlascloud_strips_routing_prefix_for_the_api(monkeypatch):
    monkeypatch.delenv("IGRIS_BRAIN_MODEL", raising=False)
    monkeypatch.delenv("IGRIS_EXTRA_HEADERS", raising=False)
    monkeypatch.delenv("IGRIS_API_BASE", raising=False)
    monkeypatch.setenv("IGRIS_PROVIDER", "atlascloud")
    monkeypatch.setenv("ATLASCLOUD_API_KEY", "atlas-key")
    url, headers, model = b._endpoint(b.CLOUD_MODEL)
    assert url == "https://api.atlascloud.ai/v1/chat/completions"
    assert headers == {"Authorization": "Bearer atlas-key"}
    assert model == "openai/gpt-5.4-mini"
    # explicit prefixed ID is stripped; unprefixed IDs pass through unchanged
    assert b._endpoint("atlascloud/moonshotai/kimi-k2.5")[2] == "moonshotai/kimi-k2.5"
    assert b._endpoint("openai/gpt-4.1-mini")[2] == "openai/gpt-4.1-mini"


def test_provider_aliases(monkeypatch):
    monkeypatch.delenv("IGRIS_BRAIN_MODEL", raising=False)
    monkeypatch.setenv("MOONSHOT_API_KEY", "kimi-key")
    monkeypatch.setenv("IGRIS_PROVIDER", "kimi")
    assert (
        b._endpoint(b.CLOUD_MODEL)[0] == "https://api.moonshot.ai/v1/chat/completions"
    )
    monkeypatch.setenv("XAI_API_KEY", "xai-key")
    monkeypatch.setenv("IGRIS_PROVIDER", "grok")
    assert b._endpoint(b.CLOUD_MODEL)[0] == "https://api.x.ai/v1/chat/completions"
    monkeypatch.setenv("ATLASCLOUD_API_KEY", "atlas-key")
    monkeypatch.setenv("IGRIS_PROVIDER", "atlas-cloud")
    assert (
        b._endpoint(b.CLOUD_MODEL)[0] == "https://api.atlascloud.ai/v1/chat/completions"
    )


def test_guard_prompt_is_a_single_string():
    prompt = b._guard_prompt()
    assert isinstance(prompt, str)
    assert "Parallel Sub-Agents" in prompt
    assert "Teachable Routines" in prompt
    assert "Tools may be allowed, require approval" in prompt


def test_chat_stream_resolves_provider_and_model_at_call_time(monkeypatch):
    """Settings > AI Models updates env vars live; the streamed brain must pick
    up the new provider/model on the next call (not a value frozen at import)."""
    monkeypatch.delenv("IGRIS_EXTRA_HEADERS", raising=False)
    monkeypatch.setenv("IGRIS_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "groq-key")
    monkeypatch.setenv("IGRIS_BRAIN_MODEL", "dynamic-model")
    captured: dict = {}

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            return None

        def iter_lines(self):
            yield 'data: {"model":"dynamic-model","choices":[{"delta":{"content":"hi"}}]}'
            yield "data: [DONE]"

    def fake_stream(method, url, **kw):
        captured["url"] = url
        captured["body"] = kw.get("json")
        return FakeResp()

    monkeypatch.setattr(b.httpx, "stream", fake_stream)
    gen = b._chat_stream([{"role": "user", "content": "hi"}], own_browser=False)
    text = ""
    final = None
    while True:
        try:
            text += next(gen)
        except StopIteration as stop:
            final = stop.value
            break
    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["body"]["model"] == "dynamic-model"
    assert text == "hi"
    assert (final or {}).get("content") == "hi"
