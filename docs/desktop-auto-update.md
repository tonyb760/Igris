---
title: Updates
description: How updates work in Igris v1
---

# Desktop auto-update

Igris v1 for Windows is installed with **`IgrisSetup.exe`** (or `Install-Igris.ps1` from a source checkout). The upstream Tauri updater shell and its old `latest.json` release streams are **not used by the Igris v1 installer** and are not part of the Windows v1 release.

## Source installs

Source checkouts include git-based update tools:

- HUD **System → Updates** card
- Voice/tools: `check_updates`, `apply_update`, `rollback_update`
- API endpoints under `/v1/igris/updates/...`

The updater checks the configured Igris GitHub repository, fast-forwards the source checkout, creates an automatic `igris-backup-<time>` branch before applying, refuses dirty working trees, and supports one-click rollback (`~/.igris/update_state.json`). See `src/igris/server/updater.py` for details.

## Installer installs

Download a newer `IgrisSetup.exe` from [GitHub Releases](https://github.com/tonyb760/Igris/releases/latest) and run it; the installer updates the app files and refreshes the Python environment when the app version changes, while keeping your `~/.igris` data and Knowledge Base.
