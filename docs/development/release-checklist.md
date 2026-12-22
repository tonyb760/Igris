# Release Checklist

Igris v1 release builds target **Windows 10/11 x64**. Linux and macOS are coming soon and are not part of v1 release artifacts.

## Before tagging

- [ ] `main` is clean and all intended changes are pushed.
- [ ] Windows CI (`/.github/workflows/ci.yml`) is green on the release commit: Ruff check, byte-compile, Windows RAM check, Rust/PyO3 extension build, Windows + Igris core tests, CLI smoke test.
- [ ] Secret scan over the full git history is clean; no `.env`, `cloud-keys.env`, API keys, or personal data tracked.
- [ ] `LICENSE` and `NOTICE` attribution are intact; README platform matrix is accurate (Windows supported; Linux/macOS coming soon; Freefall post-v1).
- [ ] `SECURITY.md` is present and GitHub private vulnerability reporting is enabled for the public repo.
- [ ] `CHANGELOG.md` has a dated entry for the release, and version defaults are bumped (`scripts/install/build_installer.ps1`, `scripts/install/igris.iss`, `frontend/package.json`, `frontend/src-tauri/Cargo.toml`/`Cargo.lock`).
- [ ] `README.md` and relevant `docs/` pages accurately describe new or changed installer pages, settings, voice packs, languages and environment variables.
- [ ] Version tag is created on the release commit, e.g. `v1.0.4`, and pushed.

## Build the Windows installer

```powershell
.\scripts\install\build_installer.ps1 -Version 1.0.4
```

- The installer passes its version to `uv sync` via `SETUPTOOLS_SCM_PRETEND_VERSION`, so installed copies report the tagged version (not `0.0.0+unknown`).
- Verify `dist\IgrisSetup.exe`: file size, ProductVersion, and SHA-256.
- **SignPath Foundation signing:** `.github/workflows/windows-installer.yml` builds `IgrisSetup.exe` on a GitHub-hosted Windows runner and, once the SignPath Foundation application is approved, submits it to SignPath for manual approval and signing. Configure these repository variables and secret before relying on it: `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG`, `SIGNPATH_SIGNING_POLICY_SLUG`, `SIGNPATH_ARTIFACT_CONFIGURATION_SLUG`, and the secret `SIGNPATH_API_TOKEN`. The SignPath artifact configuration should target the PE file `IgrisSetup.exe` with product name `Igris` and a version matching the release tag.
- **Local certificate signing:** alternatively, install a trusted code-signing certificate in `Cert:\CurrentUser\My` (or `LocalMachine\My`) and pass its thumbprint: `.\scripts\install\build_installer.ps1 -Version 1.0.4 -CertificateThumbprint <sha1>` (requires `signtool.exe` from the Windows SDK and internet access for the timestamp server).
- If no trusted certificate or SignPath signing is available, the installer is **unsigned** (`NotSigned`); state this clearly in the release notes along with the SHA-256 and SmartScreen guidance.

## Manual smoke test on a clean Windows profile/VM

1. Install from `IgrisSetup.exe` in silent or interactive mode; on the **Voices** page confirm **English - recommended** is ticked by default and optional packs are selectable; verify exit code 0 and `~/.igris/install.log` ends with `Installed to ...`.
2. Confirm the installed package reports the release version and that existing `cloud-keys.env` is unchanged on upgrades.
3. Confirm `~/.igris/voice.json` matches the installer voice selection (or keeps all packs for a legacy file) and that **Settings → Voice → Voice packs** can enable a pack, update the Voice dropdown, and that **Preview voice** speaks in the selected voice's own language.
4. Launch the installed desktop app; confirm `/health` returns `{"status":"ok"}`, HUD opens, and Talon mode toggles on/off.
5. Run one live Talon task (e.g. "Open Calculator and add 12 and 30"), verify it acts, then confirm Esc twice stops a second run.
6. Confirm Settings → Exit Igris closes the HUD, tray, orb, server, and `.venv` processes cleanly.
7. Confirm uninstall removes the app but preserves `~/.igris` and `Documents\Knowledge Base`.

## Publish

- [ ] Create GitHub Release for the tag, attach `IgrisSetup.exe`, and include install steps, unsigned-installer warning, SHA-256, platform support, and security reporting link.
- [ ] Verify the uploaded asset digest matches the local SHA-256.
- [ ] Verify private vulnerability reporting is still enabled.
