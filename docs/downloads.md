---
title: Downloads
description: Download Igris v1 for Windows 10/11
---

# Downloads

Igris v1 is available for **Windows 10/11 x64**. Linux and macOS are coming soon and do not have installers in v1.

## Windows 10/11 installer

Download **`IgrisSetup.exe`** from the [latest GitHub Release](https://github.com/tonyb760/Igris/releases/latest).

| Item | Details |
|---|---|
| File | `IgrisSetup.exe` (Inno Setup, per-user install under `%LOCALAPPDATA%\Programs\Igris`) |
| Version | See [GitHub Releases](https://github.com/tonyb760/Igris/releases/latest) for the current version; the app reports the installed version under Settings / `igris --version` |
| Platform | Windows 10/11 x64 |
| Signing | **Unsigned** — Windows SmartScreen may warn ("Windows protected your PC" → **More info** → **Run anyway**) |
| Integrity | Compare your download with the SHA-256 published in the release notes |

The installer checks for `uv` (installing it if missing), creates the app's Python environment, uses the bundled HUD build, lets you choose voice packs on the **Voices** page (**English - recommended** is ticked by default; optional extra English, French, Spanish, Italian, German and Hindi packs, with more available later in **Settings → Voice**) and AI brains (local Ollama and/or direct providers), creates shortcuts, and launches Igris. See [Installation](getting-started/installation.md) for requirements and details, and the [README](https://github.com/tonyb760/Igris#readme) for setup, voices and troubleshooting.

!!! warning "Unsigned installer"
    IgrisSetup.exe is not code-signed yet. Only download it from the [official Igris Releases page](https://github.com/tonyb760/Igris/releases) and verify the SHA-256 shown in the release notes before running it.

## Source install (Windows)

```powershell
git clone https://github.com/tonyb760/Igris.git
cd Igris
.\scripts\install\Install-Igris.ps1
```

Or build the installer from source (requires Inno Setup 6):

```powershell
.\scripts\install\build_installer.ps1 -Version 1.0.0
.\dist\IgrisSetup.exe
```

## Code signing policy

**Current status: release installers are unsigned.** Signing is not enabled yet; verify downloads with the SHA-256 published in the release notes.

When signing is enabled, we plan to use free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- Committers and reviewers: [Tony (@tonyb760)](https://github.com/tonyb760)
- Approvers: [Tony (@tonyb760)](https://github.com/tonyb760)
- Privacy: Igris does not transfer information to other networked systems unless specifically requested by the user or the person installing or operating it; external usage analytics are disabled. See [Telemetry and analytics](telemetry.md).
- Full policy: [CODE_SIGNING_POLICY.md](https://github.com/tonyb760/Igris/blob/main/CODE_SIGNING_POLICY.md).

## Other platforms

- **Linux:** coming soon — not supported in v1, no installer yet.
- **macOS:** coming soon — not supported in v1, no installer yet.

The source tree also contains the upstream Tauri shell and framework CLI; those are not part of the Igris v1 Windows installer or support matrix.
