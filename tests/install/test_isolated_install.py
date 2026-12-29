import os
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(os.name != "nt", reason="Windows installer")
def test_isolated_installer_requires_safe_separate_paths(tmp_path):
    root = Path(__file__).resolve().parents[2]
    script = root / "scripts" / "install" / "Install-Igris.ps1"

    def run(*args):
        return subprocess.run(
            ["powershell.exe", "-NoProfile", "-File", str(script), *map(str, args)],
            capture_output=True,
            text=True,
            timeout=30,
        )

    app = tmp_path / "app"
    config = tmp_path / "config"
    assert run("-Isolated", "-NoLaunch", "-DryRun").returncode != 0
    assert (
        run(
            "-Isolated", "-NoLaunch", "-DryRun", "-InstallDir", app, "-ConfigDir", app
        ).returncode
        != 0
    )
    default_config = Path.home() / ".igris"
    assert (
        run(
            "-Isolated",
            "-NoLaunch",
            "-DryRun",
            "-InstallDir",
            app,
            "-ConfigDir",
            default_config,
        ).returncode
        != 0
    )
    assert (
        run("-Isolated", "-DryRun", "-InstallDir", app, "-ConfigDir", config).returncode
        != 0
    )
    assert (
        run(
            "-Isolated",
            "-NoLaunch",
            "-DryRun",
            "-InstallDir",
            app,
            "-ConfigDir",
            config,
        ).returncode
        == 0
    )


def test_installer_enforces_desktop_lock():
    root = Path(__file__).resolve().parents[2]
    assert (root / "uv.lock").is_file()
    script = (root / "scripts/install/Install-Igris.ps1").read_text(
        encoding="utf-8-sig"
    )
    assert '$uvArgs = @("sync", "--locked", "--python", "3.12"' in script
