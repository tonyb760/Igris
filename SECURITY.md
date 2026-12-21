# Security Policy

## Supported versions

Igris v1 is supported on **Windows 10/11**. Linux and macOS are coming soon and are not supported in v1; reports about unreleased platform code are welcome but are handled on a best-effort basis.

| Version | Supported |
|---|---|
| 1.x (Windows 10/11) | Yes |
| Linux / macOS builds | Not released yet |

## Reporting a vulnerability

Please report security issues **privately**. Do not open a public issue with exploit details or personal data.

1. Go to the repository's **Security** tab and click **Report a vulnerability** (GitHub private vulnerability reporting):
   <https://github.com/tonyb760/Igris/security/advisories/new>
2. Include:
   - affected Igris version/commit and Windows version;
   - clear steps to reproduce or a proof of concept;
   - impact and any required configuration (for example Talon mode, a connector, or a local server route);
   - relevant logs or screenshots with secrets and personal data removed.

Do not include real API keys, tokens, passwords, `cloud-keys.env` contents, or personal files in a report. Use placeholders instead.

## Scope

In scope:

- the Igris server and browser HUD (`127.0.0.1` loopback, Origin/Host/CSRF checks);
- permission and confirmation gates, owner lock, action log, secret redaction, and local data handling;
- Talon mode and Windows desktop control (UI Automation, pointer/keyboard automation, password-field refusal, Esc-twice stop);
- the Windows installer and install/uninstall scripts.

Out of scope:

- unreleased Linux/macOS code;
- vulnerabilities in upstream framework code that also reproduce upstream (please report those to the upstream projects; we still appreciate a heads-up);
- third-party model providers, Ollama, browser extensions, or content you deliberately send to a cloud model;
- issues that require an attacker to already have full control of the Windows account or machine.

## What to expect

This is a community fork maintained on a best-effort basis. Reports are reviewed as time allows; please allow time for a fix and coordinate disclosure before publishing details.

See `SECURITY-ASSESSMENT.md` for the scope and limits of the current security review.
