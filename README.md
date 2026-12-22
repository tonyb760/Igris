<div align="center">

<img src="assets/igris-banner.png" alt="Igris: original Aurora guardian-knight emblem next to the word IGRIS" width="900">

# Igris · Your open-source AI assistant for Windows

**Talk to your PC. Control your desktop. Write code. Automate your day.**

Say “Igris” to get started. Run the AI on your PC with Ollama or connect your preferred cloud provider.

**[Download for Windows 10/11](https://github.com/tonyb760/Igris/releases/latest)** · [Quick start](#quick-start) · [Windows guide](docs/windows-guide.md) · [Contribute](CONTRIBUTING.md)

<sub>Free and open source · Apache 2.0 · Unsigned installer · <a href="#verify-the-download">Verify the download</a></sub>

</div>

## Demo

https://github.com/user-attachments/assets/38b52d9a-6c5f-46f6-97c9-627f3376518b

*15-second animated preview of the Igris interface.* [Watch the MP4](assets/launch/igris-demo-short.mp4) · [Browse screenshots](docs/windows-guide.md#screenshots)

## Why Igris

Start with a voice command and watch the result on your desktop. You can also type in the command center.

| What you can say | What happens |
| --- | --- |
| “Igris, what’s on my plate?” | Hear the tasks you’ve saved in Mission Control. |
| “Igris, search my knowledge base for project deadlines.” | Find matching passages in your notes and PDFs, with citations. |
| “Igris, brief me every morning at 7:30.” | Schedule a recurring briefing in Autopilot. |
| “Igris, Talon mode. Open Calculator and add 12 and 30.” | Watch the pointer operate Calculator. Press **Esc twice** to stop desktop control. |
| “Igris, fix subtract() in math_utils.py and run the tests.” | With a Git project connected, review the proposed changes and test results before choosing **Apply** or **Discard**. |

[More voice commands](docs/windows-guide.md#what-you-can-say) · [Meeting transcription, research and routines](docs/windows-guide.md#everything-it-does)

## Quick start

1. **Install on Windows 10 or 11.** Download `IgrisSetup.exe` from the [latest release](https://github.com/tonyb760/Igris/releases/latest), [verify it](#verify-the-download) and open the installer. The installer includes the desktop interface.
2. **Choose a model and voice.** Select **Local Ollama** to download a model without a cloud API key, or enter your provider’s key. Choose a local voice if you want spoken replies offline.
3. **Launch Igris** from the Start menu. Follow the voice setup prompts, then say **“Igris, what time is it?”** You can also select **Type** to send a message.

### Verify the download

The installer is unsigned. In PowerShell, open the folder containing the download and run this command.

```powershell
Get-FileHash .\IgrisSetup.exe -Algorithm SHA256
```

Compare the full hash against the one published for that exact release. If it differs, stop. A matching hash checks the download, but it does not authenticate the publisher.

Prefer to build it yourself? See the [source installation and requirements](docs/windows-guide.md#quick-start) or [troubleshooting guide](docs/windows-guide.md#troubleshooting).

## AI models

| | Local setup | Cloud setup |
| --- | --- | --- |
| Model | Ollama on your PC | A provider such as OpenAI, DeepSeek or Gemini |
| Credentials | No cloud key needed | Provider credentials and usage terms apply |
| Hardware | Your PC runs the model. Memory needs vary by model. | The provider runs the model. Speech recognition still runs locally. |
| Connectivity | Local tasks work offline after downloads with a local voice | Model requests need a connection and send context to the provider |

Switch in **Settings → AI Models**. Web searches, connected services and online voices can use the network with either setup.

[All providers](docs/windows-guide.md#ai-models) · [Voice options](docs/windows-guide.md#voices) · [System requirements](docs/windows-guide.md#requirements)

## Privacy and security

The wake word, speech recognition, Voice ID and document indexing run locally. In **Access → Permission Center**, choose **Allow**, **Ask** or **Deny** for each tool. Talon can click and type in the active window. Press **Esc twice** or move the mouse to interrupt it.

Coding jobs use a separate Git worktree so you can review the diff before applying changes. Use trusted projects when running builds or tests.

Igris is a community fork and has no independent security certification. [Privacy details](docs/windows-guide.md#privacy-and-security) · [Report a vulnerability privately](SECURITY.md)

## Screenshots

| Floating voice assistant | Code review |
| :---: | :---: |
| <img src="docs/screenshots/widget-orb.png" alt="Aurora orb waiting for the Igris wake word" width="380"> | <img src="docs/screenshots/hud-code.png" alt="Code panel showing a proposed patch for review" width="380"> |

[Full gallery](docs/windows-guide.md#screenshots) · [Keyboard shortcuts](docs/windows-guide.md#command-center)

## Roadmap

Windows 10 and 11 are supported today. Linux and macOS are planned. See [roadmap ideas](ROADMAP.md), [open work](https://github.com/tonyb760/Igris/issues) and [release notes](CHANGELOG.md).

## Contributing

Try a [good first issue](https://github.com/tonyb760/Igris/contribute), follow the [contributor guide](CONTRIBUTING.md) or share your model and hardware setup in [Discussions](https://github.com/tonyb760/Igris/discussions). Thanks to [everyone who has contributed](https://github.com/tonyb760/Igris/graphs/contributors).

**If Igris saves you time, star the repository** or [show someone how you use it](docs/launch-kit.md).

<details>
<summary>Star history</summary>

[![Igris stars over time](https://api.star-history.com/svg?repos=tonyb760/Igris&type=Date)](https://www.star-history.com/#tonyb760/Igris&Date)

</details>

## Code signing policy

**Current status: Igris release installers are unsigned.** Signing is not enabled yet; published release notes include the installer SHA-256 and SmartScreen guidance.

When signing is enabled, we plan to use free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- Committers and reviewers: [Tony (@tonyb760)](https://github.com/tonyb760)
- Approvers: [Tony (@tonyb760)](https://github.com/tonyb760)
- Privacy: See [Privacy and security](#privacy-and-security) and [Telemetry and analytics](docs/telemetry.md). Igris does not transfer information to other networked systems unless specifically requested by the user or the person installing or operating it; external usage analytics are disabled.
- See [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md) for the planned signing policy, scope, and verification process.

## Credits and license

- 🙏 **[Credits](NOTICE)** — upstream projects, authors, voice models and bundled assets.
- 📄 **[License](LICENSE)** — Apache License 2.0.
