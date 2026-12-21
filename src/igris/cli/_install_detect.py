"""Detect how Igris was installed so we can show the right upgrade
command (and run the right upgrade command for ``igris self-update``).

Install paths are supported today:

- **Windows installer** (``IgrisSetup.exe`` / ``Install-Igris.ps1``). The
  package runs from the install folder's ``src/igris`` with no ``.git``;
  updates come from the latest GitHub Releases installer.
- **PyPI** (``pip install igris``). The package lives somewhere
  inside ``site-packages``. Upgrade with ``pip install --upgrade igris``.
- **uv tool** (``uv tool install igris``). Lives in a uv-managed
  isolated venv under ``~/.local/share/uv/tools/``. Upgrade with
  ``uv tool upgrade igris``.
- **Editable git checkout** (``uv sync`` / ``pip install -e .`` from a
  cloned repo). The package's ``__file__`` is inside a working tree
  with a ``.git`` directory at the repo root. ``igris self-update`` repairs
  shallow Git history, fast-forwards the checkout, and rebuilds package metadata
  in the running environment without removing extras.

We detect by inspecting ``igris.__file__``. If we can't tell with
confidence we fall back to the PyPI command — that's the most common
case and the worst outcome is a no-op for a user who has nothing to
pull from PyPI.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class InstallInfo:
    """How Igris was installed."""

    kind: str  # "pypi" | "uv-tool" | "editable-git" | "unknown"
    upgrade_command: str
    repo_root: Optional[Path] = None  # only set for editable-git


def detect_install() -> InstallInfo:
    """Return an :class:`InstallInfo` for the running interpreter.

    Cheap: just walks the parent directories of ``igris.__file__``
    once and checks for marker directories. No subprocess calls.
    """
    try:
        import igris

        pkg_file = Path(igris.__file__).resolve()
    except Exception:
        return InstallInfo(
            kind="unknown",
            upgrade_command="pip install --upgrade igris",
        )

    parts = [p.lower() for p in pkg_file.parts]

    if "uv" in parts and "tools" in parts:
        return InstallInfo(
            kind="uv-tool",
            upgrade_command="uv tool upgrade igris",
        )

    # Source/installed layouts: walk up at most ~8 levels looking for a
    # project root (pyproject.toml). A .git directory means an editable
    # checkout; a project root with src/igris but no .git is the Windows
    # installer layout (the installer excludes .git).
    candidate = pkg_file.parent
    for _ in range(8):
        if (candidate / "pyproject.toml").exists():
            if (candidate / ".git").exists():
                return InstallInfo(
                    kind="editable-git",
                    upgrade_command="igris self-update",
                    repo_root=candidate,
                )
            if (candidate / "src" / "igris").is_dir():
                return InstallInfo(
                    kind="installer",
                    upgrade_command="Download the latest IgrisSetup.exe from https://github.com/tonyb760/Igris/releases/latest",
                )
        if candidate.parent == candidate:
            break
        candidate = candidate.parent

    if "site-packages" in parts:
        return InstallInfo(
            kind="pypi",
            upgrade_command="pip install --upgrade igris",
        )

    return InstallInfo(
        kind="unknown",
        upgrade_command="pip install --upgrade igris",
    )
