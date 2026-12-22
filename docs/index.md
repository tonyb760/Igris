---
title: Igris
description: Local-first Windows AI voice assistant with Aurora orb/HUD and Talon mode
search:
  boost: 2
hide:
  - navigation
---

# Igris

Igris is a local-first **Windows 10/11** AI voice assistant: an Aurora orb and HUD, an offline **"Igris"** wake word, native **Talon** desktop mode, and your choice of cloud models or local Ollama.

!!! info "Igris v1 supports Windows 10/11"
    Linux and macOS are **coming soon**. The optional Freefall engine behind Talon is experimental and planned for a post-v1 release. The repository also includes the underlying Igris Python framework, whose reference docs appear in this docs tree and may describe Linux, macOS, CLI, or framework workflows that are not part of Igris v1 support.

## Install Igris v1 (Windows)

1. Download **`IgrisSetup.exe`** from [GitHub Releases](https://github.com/tonyb760/Igris/releases/latest). The current release installer is unsigned, so Windows SmartScreen may warn ("More info" → "Run anyway"); verify the SHA-256 in the release notes.
2. Or install from source:

   ```powershell
   git clone https://github.com/tonyb760/Igris.git
   cd Igris
   .\scripts\install\Install-Igris.ps1
   ```

See [Installation](getting-started/installation.md), [Downloads](downloads.md), and the [README](https://github.com/tonyb760/Igris#readme) for requirements, brain setup, and troubleshooting.

## What Igris does

- **Voice-first desktop assistant:** offline "Igris" wake word, local Whisper speech-to-text, Voice ID profiles, spoken replies, and hands-free listening.
- **Voices and languages:** 42 Edge neural and local Kokoro voices in installable packs, previews in each voice's own language, and French, Spanish, Italian, German and Hindi support across the HUD and desktop app.
- **Aurora orb + HUD:** always-on-top orb widget, tray menu, and a full-screen HUD at `/igris` with Missions, Knowledge, Autopilot, Research, Code, Meeting, Connect, Access, and Settings panels.
- **Talon mode (Windows):** Windows UI Automation plus mouse/keyboard automation with an Aurora cursor, **TALON** status pill, Permission Center, confirmation gates, action log, password-field refusal, and **Esc-twice** stop.
- **Bring your own brain:** direct cloud providers, local Ollama, or custom OpenAI-compatible endpoints; switch models in Settings → AI Models.
- **Local-first privacy:** server and HUD bind `127.0.0.1` with Origin/Host checks, secrets are redacted before cloud calls, and external analytics is permanently disabled in this build.

## Platform status

| Platform | Status |
|---|---|
| Windows 10/11 x64 | **Supported in v1** — native orb/tray/HUD, offline wake word, Talon mode, Windows installer |
| Linux | Coming soon — not part of the v1 release |
| macOS | Coming soon — not part of the v1 release |

## Security

Report vulnerabilities privately through GitHub's **Report a vulnerability** flow on the repository Security tab (private vulnerability reporting is enabled). See [SECURITY.md](https://github.com/tonyb760/Igris/blob/main/SECURITY.md) for scope and reporting details.

## Framework documentation

The remaining sections in this docs tree are reference material for the underlying Igris framework (architecture, agents, evals, CLI, Python SDK, and selected deployment guides). They are useful for developers working below the Igris desktop app, but platform availability and some upstream details may differ from Igris v1. For Igris-specific behavior, the [README](https://github.com/tonyb760/Igris#readme) is the source of truth.
