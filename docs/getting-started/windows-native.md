---
title: Windows Setup
description: Install and run Igris v1 natively on Windows 10/11
---

# Native Windows setup

Igris v1 runs natively on **Windows 10/11 x64** with a per-user install. Choose one of two supported paths.

## Option A — IgrisSetup.exe (recommended)

1. Download **`IgrisSetup.exe`** from [GitHub Releases](https://github.com/tonyb760/Igris/releases/latest).
2. The installer is **unsigned**, so Windows SmartScreen may warn: **More info → Run anyway**. Verify the SHA-256 in the release notes first.
3. Run the wizard. Choose Local Ollama and/or direct cloud providers on the **AI Brains** page; keys are stored only in `%USERPROFILE%\.igris\cloud-keys.env`.
4. Launch Igris from the Start Menu/Desktop or the wizard's final checkbox.

What the installer does:

- Installs under `%LOCALAPPDATA%\Programs\Igris` (no admin rights required).
- Creates the Python environment with `uv` and builds the HUD with `npm`.
- Creates `Documents\Knowledge Base` for the read-only Second Brain.
- Creates Start Menu/Desktop shortcuts and optional **Start with Windows**.
- Logs setup to `%USERPROFILE%\.igris\install.log` (and `install-uv.err.log`).

## Option B — Source install

```powershell
git clone https://github.com/tonyb760/Igris.git
cd Igris
.\scripts\install\Install-Igris.ps1
```

Requirements before running: Windows 10/11, [uv](https://docs.astral.sh/uv/getting-started/installation/) (the script installs it automatically if missing), [Node.js 24+](https://nodejs.org) with npm 11.19+ to build the HUD, and a microphone for voice (the HUD accepts typed input too). `uv` manages Python 3.11-3.13. The Windows installer (`IgrisSetup.exe`) additionally bundles the built HUD, so Node.js is not required when installing from the release wizard.

Optional switches:

```powershell
.\scripts\install\Install-Igris.ps1 -StartWithWindows -DesktopShortcut
.\scripts\install\Install-Igris.ps1 -ConfigureBrainOnly -Provider ollama
.\scripts\install\Install-Igris.ps1 -ConfigureBrainOnly -Provider opencode -ApiKey oc_sk_xxx
```

## Running and exiting

- Start: Start Menu **Igris**, desktop shortcut, or `%LOCALAPPDATA%\Programs\Igris\.venv\Scripts\pythonw.exe -m igris.igris_desktop --open`.
- HUD only: open the HUD window or `http://127.0.0.1:8000/igris` while the server is running.
- **HUD X / Esc:** closes only the HUD window; tray, orb, and background server stay running.
- **Settings → Exit Igris** (or tray/orb **Quit Igris**): cleanly stops the HUD, tray icon, floating orb, and background server.

## Uninstall

Use **Windows Apps** or:

```powershell
.\scripts\install\Uninstall-Igris.ps1
```

Your `%USERPROFILE%\.igris` data and `Documents\Knowledge Base` are kept unless you pass `-PurgeData`.

## Troubleshooting

| Problem | What to check |
|---|---|
| SmartScreen warning on setup | Expected for the unsigned installer (current release v1.0.1); verify SHA-256 from the release notes, then More info → Run anyway |
| Setup fails or app does not launch | Check `%USERPROFILE%\.igris\install.log` and `install-uv.err.log`; setup needs internet access for dependencies and, for source installs, Node.js 24+ (the wizard bundles the HUD and installs `uv` automatically) |
| Brain/provider errors | Open **Settings → AI Models** or re-run `Install-Igris.ps1 -ConfigureBrainOnly`; check `%USERPROFILE%\.igris\cloud-keys.env` exists without sharing its contents |
| HUD or server port conflict | Close other Igris instances; the app manages its loopback server/HUD ports automatically where possible |
| Talon cannot focus an app | Windows may block foreground switches while an elevated app holds focus; close/elevate appropriately or bring the target app forward manually |

For full feature details, voice commands, privacy, and provider configuration, see the [README](https://github.com/tonyb760/Igris#readme). For vulnerabilities, follow [SECURITY.md](https://github.com/tonyb760/Igris/blob/main/SECURITY.md).
