# Platform installation

Igris v1 supports **Windows 10/11 x64**. Choose the guide that fits your setup:

| Platform | Status | Guide |
|---|---|---|
| Windows 10/11 | **Supported in v1** — installer or source install | [Installation](installation.md) · [Windows guide](windows-native.md) |
| Linux | Coming soon — not part of v1 | [Linux notes](linux.md) |
| macOS | Coming soon — not part of v1 | [macOS notes](macos.md) |
| WSL2 on Windows | Coming soon — not part of v1; use the Windows desktop installer instead | [WSL2 notes](wsl2.md) |

## Windows quickest path

Download **`IgrisSetup.exe`** from [GitHub Releases](https://github.com/tonyb760/Igris/releases/latest) and run it. The installer is currently **unsigned** (SmartScreen may warn); verify the SHA-256 in the release notes. It needs internet access, installs `uv` automatically if missing, bundles the built HUD (Node.js 22.22+ is only needed for source installs), lets you choose voice packs on the **Voices** page (**English - recommended** is ticked by default), and installs under `%LOCALAPPDATA%\Programs\Igris`.

For requirements, source install, data locations, and uninstall instructions, see [Installation](installation.md) and the [README](https://github.com/tonyb760/Igris#readme).

!!! note "Framework docs"
    Older `install.sh` / `install.ps1` bootstrap instructions and Linux/macOS guides come from the inherited upstream framework docs. They are not the Igris v1 installation path; use the Windows installer or `scripts\install\Install-Igris.ps1` above.
