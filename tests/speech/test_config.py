"""Tests for speech configuration."""

from igris.core.config import IgrisConfig, SpeechConfig


def test_speech_config_defaults():
    cfg = SpeechConfig()
    assert cfg.backend == "auto"
    assert cfg.model == "base"
    assert cfg.language == ""
    assert cfg.device == "auto"
    assert cfg.compute_type == "float16"


def test_igris_config_has_speech():
    cfg = IgrisConfig()
    assert hasattr(cfg, "speech")
    assert isinstance(cfg.speech, SpeechConfig)
    assert cfg.speech.backend == "auto"


def test_igris_system_has_speech_backend():
    """IgrisSystem has a speech_backend attribute."""
    from igris.system import IgrisSystem

    assert "speech_backend" in IgrisSystem.__dataclass_fields__
