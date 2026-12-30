<div align="center">

<img src="assets/igris-aurora.png" alt="Igris — Your voice. Your PC. Your AI." width="900">

# Igris · Your open-source AI assistant for Windows

**Talk to your PC. Control your desktop. Write code. Automate your day.**

Say “Igris” to get started. Run the AI on your PC with Ollama or connect your preferred cloud provider.

[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D4)](#requirements) [![License](https://img.shields.io/badge/license-Apache%202.0-805AD5)](LICENSE) [![Voices](https://img.shields.io/badge/42%20voices-6%20languages-087F75)](#voices)

**[⬇️ Download for Windows 10/11](https://github.com/tonyb760/Igris/releases/latest)** · [🚀 Quick Start](#quick-start) · [📖 Documentation](docs/windows-guide.md) · [🤝 Contribute](CONTRIBUTING.md)

<sub>Free and open source · Apache 2.0 · Unsigned installer · <a href="#verify-the-download">Verify the download</a></sub>

[⚡ Features](#everything-it-does) · [🖥️ Screenshots](#screenshots) · [🧠 AI Models](#ai-models) · [🎙️ Voices](#voices) · [🛡️ Privacy](#privacy-and-security) · [⚙️ Architecture](#under-the-hood)

</div>

<a name="demo"></a>

## 🎬 See Igris in Action

[![Watch the Igris v1.0.6 flagship video](https://github.com/tonyb760/Igris/releases/download/v1.0.6/Igris-v1.0.6-Flagship-Poster.png)](https://github.com/tonyb760/Igris/releases/download/v1.0.6/Igris-v1.0.6-Flagship-Master-1440p.mp4)

**[▶ Watch Igris v1.0.6 in 1 minute 54 seconds](https://github.com/tonyb760/Igris/releases/download/v1.0.6/Igris-v1.0.6-Flagship-Master-1440p.mp4)** · [Captions (SRT)](https://github.com/tonyb760/Igris/releases/download/v1.0.6/Igris-v1.0.6-Flagship-Captions.srt) · [Browse screenshots](#screenshots)

With **Kokoro Heart narration** and a spoken reply from Igris, follow a fictional project from document search to parallel analysis. Review a code fix, inspect a sourced research report and explore model and permission controls. The video also covers Native Talon’s controlled benchmark results.

**v1.0.4 archive** · [57-second launch video](https://github.com/tonyb760/Igris/releases/download/v1.0.4/Igris-Flagship-Launch.mp4) · [26-second quick demo](https://github.com/tonyb760/Igris/releases/download/v1.0.4/Igris-GitHub-Demo.mp4) · [Captions](https://github.com/tonyb760/Igris/releases/download/v1.0.4/Igris-Flagship-Launch.srt)

## ✨ What's New in v1.1.0

[Release notes](https://github.com/tonyb760/Igris/releases/tag/v1.1.0) · [Download the Windows installer](https://github.com/tonyb760/Igris/releases/download/v1.1.0/IgrisSetup.exe)

| Feature | What's new |
| --- | --- |
| 📝 **Universal AI Selection** | Work with selected text using protected-field checks and cloud consent. |
| ⚡ **Quick Actions** | Access existing capabilities through a searchable palette and configurable shortcuts. |
| 🧠 **Contextual Memory** | Save, review, edit and forget local project facts with retention controls. |
| 💬 **Temporary Conversations** | Use temporary HUD chats without saved-fact recall or shared history. |
| 🖱️ **Native Talon** | Improved window and control identification and direct navigation. |
| 🪟 **Background Mode** | Opt-in actions on supported Notepad and Calculator controls. Office, Chromium and unknown providers may be refused. |
| 🎙️ **Experimental streaming voice** | Streaming execution and interruption have automated coverage. Live microphone qualification is deferred. |
| 🚀 **Guided onboarding** | Hardware checks, provider selection and voice setup. |

The standard installer and v1.0.6 upgrade have not yet been qualified in a clean Windows environment. The owner accepted the residual risk from the open [Pillow ImageMath advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). Application review found no direct ImageMath usage.

## ✨ What's New in v1.0.6

[Igris v1.0.6](https://github.com/tonyb760/Igris/releases/tag/v1.0.6) improves the speed and reliability of Native Talon desktop control.

| Controlled Windows benchmark | v1.0.5 | v1.0.6 | Reduction |
| --- | ---: | ---: | ---: |
| Total workload completion time | 73.88 s | 58.39 s | **21%** |
| Mean desktop observation | 211.46 ms | 89.06 ms | **58%** |
| Mean click execution | 614.25 ms | 474.75 ms | **23%** |

All 18 tasks and 90 actions in the controlled workload completed successfully. Performance varies with the application, workload and hardware.

- **Reliable Unicode typing** — verified exact text entry in Notepad, WinForms, a browser textarea and File Explorer, including accented characters and emoji.
- **Safer interruption** — physical double-Esc emergency stopping, mouse takeover during the animated cursor glide, and checks for foreground or target changes.
- **Native Windows automation** — smoother observation and execution with existing Aurora animations, permission controls and no new mandatory desktop automation dependencies.

[Release notes and verified installer](https://github.com/tonyb760/Igris/releases/tag/v1.0.6) · [Full changelog](CHANGELOG.md)

<a name="why-igris"></a>

## 💡 Why Igris?

Ask for your next task without leaving the window you’re working in. When you need more than a spoken answer, open the command center to inspect a source, edit a schedule or review a code change.

The **Aurora orb** shows when Igris is listening, thinking or speaking. The desktop app recognizes the wake word and transcribes speech locally. You can also type, switch models during a session and decide which tools may act on your behalf.

<a name="everything-it-does"></a>

## ⚡ Everything Igris Can Do

| Workflow | What you can do |
| --- | --- |
| 🎯 **Mission Control** | Turn spoken requests into tasks, group them into projects and ask for a daily briefing. |
| 🧠 **Second Brain** | Search a local, read-only index of notes, PDFs, Word documents and spreadsheets in CSV format. Open the passages behind an answer. |
| ⏰ **Autopilot** | Schedule recurring briefings, watch a web page for changes or get notified when matching email arrives. |
| 🎭 **Teachable Routines** | Show Igris how to open your work apps and websites, save the sequence and replay it by name. |
| 🔍 **Deep Research** | Compare options using web sources and local notes. Save a cited report as PDF, DOCX, XLSX or Markdown. |
| 🎧 **Meeting Copilot** | Transcribe speech locally, display translated captions and turn action items into tasks. Get permission before recording others. |
| 🧩 **Parallel Sub-Agents** | Split a multi-part request across up to four background helpers and collect the results in one notification. |
| 🔌 **Connectors and MCP** | Connect Google Workspace, GitHub notifications, RSS feeds and MCP servers. Choose which tools can run. |
| 🖱️ **Screen and desktop** | Ask a local vision model to explain the screen, control media and volume, launch apps or use [Talon](#talon-desktop-automation) to operate them. |
| 💻 **Voice Coding Cockpit** | Ask for a fix, run project tests and [review the patch](#voice-coding-cockpit) before applying it. |

<a name="what-you-can-say"></a>

## 💬 What You Can Say

| What you can say | What happens |
| --- | --- |
| “Igris, what’s on my plate?” | Hear the tasks you’ve saved in Mission Control. |
| “Igris, search my knowledge base for project deadlines.” | Find matching passages in your notes and PDFs, with citations. |
| “Igris, brief me every morning at 7:30.” | Schedule a recurring briefing in Autopilot. |
| “Igris, Talon mode. Open Calculator and add 12 and 30.” | Watch the pointer operate Calculator. Press **Esc twice** to stop desktop control. |
| “Igris, fix subtract() in math_utils.py and run the tests.” | With a Git project connected, review the proposed changes and test results before choosing **Apply** or **Discard**. |
| “Igris, teach a routine called Work Mode.” | Perform the steps, say “Save the routine,” then say “Run Work Mode” to replay them. |
| “Igris, research Obsidian vs Notion and save a report.” | Follow the research job in the background and open the comparison with its sources. |
| “Igris, what’s on my screen?” | Get a description using a local vision model when configured. |

<a name="screenshots"></a>

## 🖥️ Screenshots

![Aurora command center showing the orb, live captions and text input](docs/screenshots/hud-orb.png)

<details>
<summary>See the Sentinel humanoid interface</summary>

![Sentinel humanoid hologram in the Igris command center](docs/screenshots/showcase-sentinel.png)

</details>

<a name="command-center"></a>

## 🌐 Command Center

Open the brain icon to switch panels. Press **M** for Missions, **K** for Knowledge, **D** for Code or **P** for Access.

<details>
<summary>Explore the floating orb, panel gallery and keyboard shortcuts</summary>

<p align="center">
  <img src="docs/screenshots/widget-orb.png" alt="Floating orb widget with hover pill: Say Igris" width="410">
  &nbsp;
  <img src="docs/screenshots/orb-states.png" alt="Orb states: Idle, Listening, Thinking, Speaking, Error" width="430">
</p>
<p align="center"><em>The always-on-top floating orb widget (hover pill: "Say 'Igris'") and its Aurora state animations.</em></p>

The panels below use sample data.

| **Missions** - tasks, goals and projects, by voice or HUD | **Knowledge** - local, read-only Second Brain search |
| --- | --- |
| ![Missions panel](docs/screenshots/hud-missions.png) | ![Knowledge panel](docs/screenshots/showcase-knowledge.png) |
| **Autopilot** - scheduled briefings, reminders, email and web-page watches | **Routines** - teach Igris a routine by voice, replay it later |
| ![Autopilot panel](docs/screenshots/hud-autopilot.png) | ![Routines section](docs/screenshots/hud-routines.png) |
| **Research** - background cited research and artifacts (PDF/DOCX/XLSX export) | **Code** - voice coding jobs with diff review, Apply / Discard |
| ![Research panel](docs/screenshots/hud-research.png) | ![Code panel](docs/screenshots/showcase-code.png) |
| **Meeting** - meeting and lecture notes with live transcription and translation | **Connect** - Google Workspace, GitHub, RSS feeds and MCP servers |
| ![Meeting panel](docs/screenshots/showcase-meeting.png) | ![Connect panel](docs/screenshots/hud-connect.png) |
| **Access** - custom wake word and family/guest voice profiles | **Permission Center** - per-tool Allow / Ask / Deny policy |
| ![Access panel](docs/screenshots/hud-access.png) | ![Permissions panel](docs/screenshots/hud-permissions.png) |

| Key | Panel |
|---|---|
| `M` | Missions (tasks, goals, projects) |
| `K` | Knowledge (Second Brain status, search, preview) |
| `A` | Autopilot (triggers, run now, briefing) |
| `R` | Research (deep research jobs, artifacts, exports) |
| `D` | Code (voice coding projects, jobs, diff review, apply/discard) |
| `N` | Meeting (meeting & lecture notes, live transcript + translation) |
| `C` | Connect (Google, GitHub, RSS / news feeds, MCP servers) |
| `P` | Access (wake word, voice profiles, Permission Center) |
| `I` | System & activity |
| `T` | Conversation transcript |

</details>

<a name="ai-models"></a>

## 🧠 AI Models & Providers

Choose **Local Ollama** during setup to run a model on your PC without a cloud key. For a hosted model, add your key in **Settings → AI Models**. Select a provider to load its model list and switch without restarting Igris.

![AI Models settings with the active provider and model picker](docs/screenshots/hud-models.png)

These are the [Windows installer](scripts/install/Install-Igris.ps1) defaults. Your provider controls model availability, access and pricing.

| Provider | Runs on | Default model | Configuration |
| --- | --- | --- | --- |
| <img src="assets/providers/ollama.svg" width="22" height="22" alt="" align="absmiddle"> **Ollama** | Local PC | `qwen3.5:2b` | No key required |
| <img src="assets/providers/opencode.svg" width="22" height="22" alt="" align="absmiddle"> **OpenCode Go** | Cloud | `deepseek-v4.1-flash` | `OPENCODE_API_KEY` |
| <img src="assets/providers/groq.svg" width="22" height="22" alt="" align="absmiddle"> **Groq** | Cloud | `openai/gpt-oss-120b` | `GROQ_API_KEY` |
| <img src="assets/providers/mistral.svg" width="22" height="22" alt="" align="absmiddle"> **Mistral** | Cloud | `mistral-small-latest` | `MISTRAL_API_KEY` |
| <img src="assets/providers/grok.svg" width="22" height="22" alt="" align="absmiddle"> **xAI (Grok)** | Cloud | `grok-4.7` | `XAI_API_KEY` |
| <img src="assets/providers/kimi.svg" width="22" height="22" alt="" align="absmiddle"> **Moonshot (Kimi)** | Cloud | `kimi-k3.1-pro` | `MOONSHOT_API_KEY` |
| <img src="assets/providers/minimax.svg" width="22" height="22" alt="" align="absmiddle"> **MiniMax** | Cloud | `MiniMax-M3` | `MINIMAX_API_KEY` |
| <img src="assets/providers/atlascloud.svg" width="22" height="22" alt="" align="absmiddle"> **Atlas Cloud** | Cloud | `atlascloud/openai/gpt-5.4-mini` | `ATLASCLOUD_API_KEY` |
| <img src="assets/providers/gemini.svg" width="22" height="22" alt="" align="absmiddle"> **Gemini** | Cloud | `gemini-3.8-flash` | `GEMINI_API_KEY` |
| <img src="assets/providers/openai.svg" width="22" height="22" alt="" align="absmiddle"> **OpenAI** | Cloud | `gpt-6-luna` | `OPENAI_API_KEY` |
| <img src="assets/providers/claude.svg" width="22" height="22" alt="" align="absmiddle"> **Claude** | Cloud | `claude-haiku-5-5` | `ANTHROPIC_API_KEY` |
| <img src="assets/providers/zai.svg" width="22" height="22" alt="" align="absmiddle"> **GLM (Z.ai)** | Cloud | `glm-5.3-flash` | `ZAI_API_KEY` |
| <img src="assets/providers/deepseek.svg" width="22" height="22" alt="" align="absmiddle"> **DeepSeek** | Cloud | `deepseek-chat` | `DEEPSEEK_API_KEY` |
| <img src="assets/providers/openrouter.svg" width="22" height="22" alt="" align="absmiddle"> **OpenRouter** | Cloud | `nvidia/nemotron-3.5-lightning:free` | `OPENROUTER_API_KEY` |
| <img src="assets/providers/nvidia.svg" width="22" height="22" alt="" align="absmiddle"> **NVIDIA** | Cloud | `nvidia/nemotron-3.5-lightning-30b-a3b` | `NVIDIA_API_KEY` |
| 🔌 **Custom OpenAI-compatible** | Your endpoint | Set `IGRIS_BRAIN_MODEL` | `IGRIS_API_KEY` + `IGRIS_API_BASE` |

<details>
<summary>Model overrides and local fallback</summary>

Set `IGRIS_BRAIN_MODEL` to override a provider default. For a local fallback, install Ollama and download the fallback model first. The default is `qwen3.5:2b`. Configure `OMNIROUTE_LOCAL_FALLBACK` to select a different model. See the [provider settings](docs/windows-guide.md#ai-models) for provider IDs and custom endpoints.

</details>

<a name="voices"></a>

## 🎙️ Voices & Languages

Choose from **42 voice presets across six languages**. In **Settings → Voice**, select a pack and use **Preview voice** to hear a sample. Selecting a voice also changes the spoken language setting.

| Voice engine | Languages | Connection |
| --- | --- | --- |
| Igris · 21 Edge neural voices | English, French, Spanish, Italian, German | Online, with the Aurora voice effect |
| Kokoro · 21 local voices | English, French, Spanish, Italian, Hindi | Offline after downloading the voice files |
| Windows SAPI | Installed system voices | Offline |
| Instant | Browser and Edge voices | Depends on the selected voice |

<details>
<summary>Browse all 42 voice presets by language</summary>

**Edge neural**

| Language | Voices |
|---|---|
| English (US) | Christopher *(default, deep)*, Andrew, Brian, Guy, Roger, Eric, Ava, Emma |
| English (UK) | Oliver, Hollie |
| English (India) | Prabhat, Neerja |
| French | Yves, Yvette |
| Spanish | Álvaro, Elvira, Ximena |
| Italian | Diego, Isabella |
| German | Christoph, Tanja |

**Kokoro**

| Language | Voices |
|---|---|
| English (US) | Heart, Bella, Nicole, Sarah, Fenrir, Michael, Puck, Adam |
| English (UK) | Emma, Isabella, George, Fable, Lewis |
| Hindi | Alpha, Omega |
| French | Siwis |
| Spanish | Dora, Alex, Santa |
| Italian | Sara, Nicola |

</details>

Kokoro requires internet access for initial voice and language resources. First use of English speech may download the spaCy `en_core_web_sm` language package. Cached Kokoro resources can then be used offline.

[Configure speech recognition, voice IDs and language packs](docs/windows-guide.md#voices)

<a name="talon-desktop-automation"></a>

## 🖱️ Talon Desktop Automation

> “Igris, Talon mode. Open Calculator and add 12 and 30.”

Talon reads the active window through Windows UI Automation and moves the pointer to operate its controls. Watch the **TALON** indicator and the Aurora cursor as it works. The expected result in Calculator is **42**.

<p align="center">
  <img src="docs/screenshots/showcase-talon.png" alt="Talon completed the typed Windows Calculator request" width="600">
  &nbsp;
  <img src="docs/screenshots/showcase-calculator.png" alt="Actual Windows Calculator result showing 12 plus 30 equals 42" width="155">
</p>

*Actual Igris v1.0.4 demonstration: Talon opened Calculator and completed 12 + 30 = 42.*

**To stop**, press **Esc twice**, move the mouse to take over (including during cursor movement) or say “Stop Talon.” Talon checks for cancellation during cursor movement and typing, and turns off after five idle minutes. To disable desktop control, set `IGRIS_DISABLE_DESKTOP_CONTROL=1`.

<a name="voice-coding-cockpit"></a>

## 💻 Voice Coding Cockpit

1. **Choose a project.** Open **Code** with **D** and add a trusted local Git repository.
2. **Describe the change.** Igris works in a separate Git worktree, where it can edit files and run allowed tests and builds.
3. **Review the diff.** Inspect the patch and test results. **Apply** brings the changes into your working tree without committing them. **Discard** removes the temporary worktree.

![A coding job with a proposed change ready to review](docs/screenshots/showcase-code.png)

<a name="privacy-and-security"></a>

## 🛡️ Privacy & Security

| Control | How it works |
| --- | --- |
| Local processing | The desktop wake word, Whisper transcription, Voice ID, screen vision and document indexing run on your PC. |
| Network access | Cloud models receive request context. Online voices, web searches and connected services can use the network even when Ollama is selected. |
| Voice profiles | Add family members or guests in **Access**. Guest profiles have a smaller set of available actions. |
| Permission Center | Set each tool to **Allow**, **Ask** or **Deny**. Review actions in the activity log. Sensitive operations such as sending email require confirmation. |
| Project access | A Git worktree separates edits from your working files. Builds and tests still execute on your computer, so use trusted repositories. |

Igris is a community fork and has no independent security certification. [Privacy details](docs/windows-guide.md#privacy-and-security) · [Report a vulnerability privately](SECURITY.md)

<a name="under-the-hood"></a>

## ⚙️ Under the Hood

The desktop app and command center share a local server at `127.0.0.1:8000`. Everyday requests such as changing the volume can run locally without calling a language model.

```mermaid
flowchart TD
    A["Voice input"] --> B["Local speech recognition"]
    B --> C["Igris server"]
    D["Typed input"] --> C
    C --> E["Model selection"]
    E --> F["Local Ollama"]
    E --> G["Cloud or custom endpoint"]
    C --> H["Tool permissions"]
    H --> I["Desktop and local tools"]
    H --> J["Connected services"]
```

[Local API and storage](docs/windows-guide.md#command-center) · [CLI and framework](docs/windows-guide.md#under-the-hood)

<a name="requirements"></a>

## 📋 System Requirements

| Component | What you need |
| --- | --- |
| Windows | Windows 10 or 11. The installer bundles the desktop interface and can install `uv`. |
| Audio | A microphone for voice input. A wired headset can reduce echo. You can also type. |
| Local AI | Allow space for Ollama and model files. The default `qwen3.5:2b` download is about 2 GB. RAM and GPU needs vary by model. |
| Source builds | Python 3.11–3.13, `uv`, Node.js 22.22+ and npm 11.19+. The optional native extension also needs Rust and MSVC Build Tools. |

<a name="quick-start"></a>

## 🚀 Quick Start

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

<a name="roadmap"></a>

## 🗺️ Roadmap

Windows 10 and 11 are supported today. Linux and macOS are planned. See [roadmap ideas](ROADMAP.md), [open work](https://github.com/tonyb760/Igris/issues) and [release notes](CHANGELOG.md).

<a name="contributing"></a>

## 🤝 Contributing

Try a [good first issue](https://github.com/tonyb760/Igris/contribute), follow the [contributor guide](CONTRIBUTING.md) or share your model and hardware setup in [Discussions](https://github.com/tonyb760/Igris/discussions). Thanks to [everyone who has contributed](https://github.com/tonyb760/Igris/graphs/contributors).

<a name="code-signing-policy"></a>

## 🔏 Code Signing Policy

**Current status: Igris release installers are unsigned.** Signing is not enabled yet; published release notes include the installer SHA-256 and SmartScreen guidance.

When signing is enabled, we plan to use free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- Committers and reviewers: [Tony (@tonyb760)](https://github.com/tonyb760)
- Approvers: [Tony (@tonyb760)](https://github.com/tonyb760)
- Privacy: See [Privacy and security](#privacy-and-security) and [Telemetry and analytics](docs/telemetry.md). Igris does not transfer information to other networked systems unless specifically requested by the user or the person installing or operating it; external usage analytics are disabled.
- See [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md) for the planned signing policy, scope, and verification process.

<a name="credits-and-license"></a>

## 📜 Credits & License

- 🙏 **[Credits](NOTICE)** — upstream projects, authors, voice models and bundled assets.
- 📄 **[License](LICENSE)** — Apache License 2.0.
- Provider logos from [Lobe Icons](https://github.com/lobehub/lobe-icons) under the [MIT license](assets/providers/LICENSE.txt). Brand marks belong to their respective owners.

---

<div align="center">

## ⭐ Support Igris

If Igris saves you time, star the repository or [show someone how you use it](docs/launch-kit.md).

**[⭐ Star Igris](https://github.com/tonyb760/Igris)** · [🐛 Report a bug](https://github.com/tonyb760/Igris/issues/new/choose) · [💡 Suggest a feature](https://github.com/tonyb760/Igris/discussions) · [🤝 Contribute](CONTRIBUTING.md)

*Built with Python, TypeScript and Rust.*

</div>

<details>
<summary>⭐ Star History</summary>

[![Igris stars over time](https://api.star-history.com/svg?repos=tonyb760/Igris&type=Date)](https://www.star-history.com/#tonyb760/Igris&Date)

</details>
