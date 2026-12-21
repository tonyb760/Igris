# Code signing policy

**Current status: signing is not enabled yet — Igris release installers are unsigned, and release notes include SHA-256 checksums and SmartScreen guidance.**

Igris plans to use free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org), once the project is accepted into the SignPath Foundation open-source program and signing is enabled. When active, Windows release artifacts built from this repository will be signed through SignPath.io after each release signing request is reviewed and approved.

## Scope

When signing is enabled, signed artifacts may include:

- `IgrisSetup.exe` — the Windows 10/11 installer produced by the Windows installer GitHub Actions workflow from this repository's source code.

Source checkouts, development builds, CI test artifacts, and unreleased local builds are not signed. Releases published before SignPath approval remain unsigned and are documented as such in their release notes.

## Signing process

- Builds run on GitHub-hosted Windows runners in `.github/workflows/windows-installer.yml`.
- Only artifacts built from this repository by that workflow are submitted to SignPath.io.
- Every signing request requires manual approval by a project Approver in SignPath before the certificate is applied.
- Artifact metadata (product name `Igris` and the release version) is set by the installer build and enforced by the SignPath artifact configuration.
- The private signing key is generated and stored in SignPath.io's Hardware Security Module (HSM); project maintainers never handle it.

## Team roles

- **Author / Committers and reviewers:** [Tony (@tonyb760)](https://github.com/tonyb760)
- **Approvers:** [Tony (@tonyb760)](https://github.com/tonyb760)

Signing requests from forks or pull requests are not accepted. The Approver reviews the release build and source state before approving each request.

## Privacy

Igris is local-first and does not transfer information to other networked systems unless specifically requested by the user or the person installing or operating it. External usage analytics are permanently disabled in this build. See [Privacy and security](README.md#privacy-and-security) and [Telemetry and analytics](docs/telemetry.md).

## Security practices

- The maintainer account uses multi-factor authentication for GitHub and SignPath.
- Dependency security alerts, Dependabot security updates, secret scanning, push protection, and branch protection requiring the Windows CI check are enabled for this repository.
- Security vulnerabilities are reported privately via GitHub private vulnerability reporting as described in [SECURITY.md](SECURITY.md).

## Uninstallation

Installation and uninstallation instructions are documented in [Windows setup](docs/getting-started/windows-native.md). Uninstall from Windows Apps or run `scripts\install\Uninstall-Igris.ps1`; user data in `~/.igris` and `Documents\Knowledge Base` is kept unless `-PurgeData` is passed.
