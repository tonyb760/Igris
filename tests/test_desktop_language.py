"""Desktop language prompts, multilingual STT model choice, and yes phrase."""

from __future__ import annotations

import pytest

igris_desktop = pytest.importorskip("igris.igris_desktop")


def test_language_code_and_instruction():
    assert igris_desktop._language_code("fr-FR") == "fr"
    assert igris_desktop._language_code("de-DE") == "de"
    assert igris_desktop._language_code("nonsense") == "en"
    assert "French" in igris_desktop._language_instruction("fr-FR")
    assert "Spanish" in igris_desktop._language_instruction("es-ES")
    assert "Italian" in igris_desktop._language_instruction("it-IT")
    assert "German" in igris_desktop._language_instruction("de-DE")
    assert "Hindi" in igris_desktop._language_instruction("hi-IN")
    assert "English" in igris_desktop._language_instruction("en-IN")


def test_stt_model_selection_and_env_override(monkeypatch):
    monkeypatch.delenv("IGRIS_DESKTOP_STT", raising=False)
    assert igris_desktop._stt_model_name("en", "fast") == "base.en"
    assert igris_desktop._stt_model_name("en", "accurate") == "small.en"
    assert igris_desktop._stt_model_name("fr", "fast") == "base"
    assert igris_desktop._stt_model_name("fr", "accurate") == "small"

    monkeypatch.setenv("IGRIS_DESKTOP_STT", "small")
    assert igris_desktop._stt_model_name("en", "fast") == "small"
    monkeypatch.setenv("IGRIS_DESKTOP_STT", "base.en")
    assert igris_desktop._stt_model_name("fr", "fast") == "base"


def test_desktop_system_prompt_uses_language_callme_and_style():
    prompt = igris_desktop._desktop_system_prompt(
        {
            "language": "fr-FR",
            "call_me": "monsieur",
            "reply_style": "detailed",
        }
    )
    assert "Reply in French" in prompt
    assert 'Address the user as "monsieur"' in prompt
    assert "thoroughly" in prompt


def test_yes_phrase_localized_and_callme():
    assert igris_desktop._yes_phrase("en-IN", "boss") == "Yes, boss?"
    assert igris_desktop._yes_phrase("en-IN", "") == "Yes?"
    assert igris_desktop._yes_phrase("fr-FR") == "Oui, monsieur ?"
    assert igris_desktop._yes_phrase("es-ES").startswith("\u00bf")
    assert igris_desktop._yes_phrase("de-DE") == "Ja, mein Herr?"
