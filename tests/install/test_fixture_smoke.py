"""Smoke test that the tmp_igris_home fixture works."""

from __future__ import annotations

from pathlib import Path

from igris.core import config as config_mod


def test_fixture_redirects_default_config_dir(tmp_igris_home: Path) -> None:
    assert config_mod.DEFAULT_CONFIG_DIR == tmp_igris_home
    assert tmp_igris_home.exists()
    assert (tmp_igris_home / ".state").exists()
    assert (tmp_igris_home / ".state" / "models").exists()


def test_fixture_redirects_config_path(tmp_igris_home: Path) -> None:
    assert config_mod.DEFAULT_CONFIG_PATH == tmp_igris_home / "config.toml"
