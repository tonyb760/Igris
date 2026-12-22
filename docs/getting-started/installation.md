---
title: Installation
description: Install Igris v1 on Windows 10/11 from the installer or source
search:
  boost: 3
---

# Installation

Igris v1 is built and supported on **Windows 10/11**. Linux and macOS are coming soon; they are not part of the v1 release and have no installer or support matrix yet.

For the full feature overview, screenshots, voices and language support, AI provider setup, HUD shortcuts, privacy details, and troubleshooting, see the repository [README](https://github.com/tonyb760/Igris#readme).

## Requirements

| Requirement | Notes |
|---|---|
| OS | Windows 10/11 x64 |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Installed automatically by the Windows installer if missing; required for source installs |
| [Node.js](https://nodejs.org) 22.22+ (24+ recommended), npm 11.19+ | Needed for source installs and HUD development. The Windows installer bundles the built HUD and runs without Node.js |
| Python 3.11 – 3.13 | Managed automatically by `uv` |
| Microphone | For voice; the HUD also accepts typed messages |
| [Ollama](https://ollama.com/download) | Optional local brain; the installer can download Ollama and `qwen3.5:2b` |
| Rust + MSVC Build Tools | Optional, only for the native Rust extension (`--group desktop-native`) |

## Option A — Windows installer

1. Download **`IgrisSetup.exe`** from [GitHub Releases](https://github.com/tonyb760/Igris/releases/latest).
2. The installer is **unsigned**, so Windows SmartScreen may show a warning: **More info → Run anyway**. Verify the SHA-256 published in the release notes before running it.
3. Follow the wizard. On the **Voices** page, keep **English - recommended** or tick optional French, Spanish, Italian, German, Hindi and extra English packs (selected Kokoro local voice files download during setup; Edge voices stream online; more packs can be enabled later in **Settings → Voice**). The **AI Brains** page lets you pick Local Ollama and/or one or more direct providers (each key is saved locally in `%USERPROFILE%\.igris\cloud-keys.env`).
4. Launch **Igris** from the Start Menu/Desktop or the post-install checkbox.

The installer installs under `%LOCALAPPDATA%\Programs\Igris`, installs `uv` automatically if it is missing, uses the bundled HUD build, applies the selected voice packs (writing `~/.igris/voice.json` and pre-downloading selected Kokoro voices), creates `Documents\Knowledge Base`, and logs setup progress to `%USERPROFILE%\.igris\install.log` (with `install-uv.err.log` beside it).

## Option B — Source install

```powershell
git clone https://github.com/tonyb760/Igris.git
cd Igris
.\scripts\install\Install-Igris.ps1
```

Source installs need Windows 10/11, [uv](https://docs.astral.sh/uv/getting-started/installation/) (auto-installed if missing) and [Node.js 22.22+ (24+ recommended)](https://nodejs.org) with npm 11.19+ to build the HUD. The script copies the app to `%LOCALAPPDATA%\Programs\Igris`, runs `uv sync` with the desktop/voice/tray/browser extras, builds the HUD, configures the AI brains, creates shortcuts, and launches Igris. Useful switches:

```powershell
# Configure or change the brain without reinstalling
.\scripts\install\Install-Igris.ps1 -ConfigureBrainOnly -Provider ollama
.\scripts\install\Install-Igris.ps1 -ConfigureBrainOnly -Provider opencode -ApiKey oc_sk_xxx

# Optional Start with Windows / desktop shortcut
.\scripts\install\Install-Igris.ps1 -StartWithWindows -DesktopShortcut
```

Uninstall with Windows Apps or `scripts\install\Uninstall-Igris.ps1`; your `~/.igris` data and `Documents\Knowledge Base` are kept unless you pass `-PurgeData`.

## Running Igris

- **Desktop app (orb + tray + HUD):** `.venv\Scripts\pythonw.exe -m igris.igris_desktop --open` from the repo/install dir, or use the Start Menu shortcut.
- **HUD only:** open `http://127.0.0.1:8000/igris` while the server is running (the desktop app starts the HUD at `http://localhost:5173/igris`).
- **Close HUD only:** click the HUD **X** or press **Esc**; the tray/orb keep running.
- **Exit Igris completely:** **Settings → Exit Igris** (or tray/orb **Quit Igris**); this stops the HUD, tray, orb, and background server.

## Data locations

| Path | Purpose |
|---|---|
| `%LOCALAPPDATA%\Programs\Igris` | Installed application and `.venv` |
| `%USERPROFILE%\.igris\` | Config, `cloud-keys.env` (API keys), `voice.json` (voices, voice packs, language, speech-recognition settings), databases, logs, voiceprints, `install.log` |
| `Documents\Knowledge Base` | Read-only Second Brain knowledge folder (created on first run) |

## Next steps

- [Windows native guide](windows-native.md) — installer vs source and troubleshooting.
- [PC Voice Assistant & Agent Setup](voice-assistant.md) — non-interactive developer setup.
- [README — voices and language support, AI models, HUD shortcuts, privacy, troubleshooting](https://github.com/tonyb760/Igris#readme)
- [Security policy and private vulnerability reporting](https://github.com/tonyb760/Igris/blob/main/SECURITY.md)

## Framework CLI and Python SDK (advanced)

The underlying Igris framework is still available through the `igris` CLI and Python package for developers:

```powershell
uv run igris
uv run igris ask "Summarize this repository"
uv run igris doctor
```

See [Framework Quick Start](quickstart.md), [Configuration](configuration.md), and the architecture/user-guide sections for framework details. Those pages are inherited framework documentation and may mention Linux/macOS, CLI, eval, or mining workflows that are not part of the Igris v1 Windows app support matrix.
