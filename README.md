<div align="center">

<img src="assets/igris-banner.png" alt="Igris: original Aurora guardian-knight emblem next to the word IGRIS" width="900">

# Talk to your PC. It answers. It remembers. It gets things done.

### Your own voice AI assistant - a glowing Aurora orb, a holographic command center, an offline **"Igris"** wake word, Voice ID, and the brain you choose: free cloud models or fully local.

| 🎙️ **Ask it anything** | 🧠 **Put it to work** |
| :---: | :---: |
| <img src="docs/screenshots/widget-orb.png" alt="The Igris floating orb widget with its Say Igris pill" width="380"> | <img src="docs/screenshots/hud-code.png" alt="Igris Code tab showing a coding job and unified diff review" width="380"> |
| *"Igris, what's on my plate?"*<br>A spoken answer, with your tasks, notes and calendar close at hand. | *"Igris, fix subtract() and run the tests."*<br>It works in a disposable git worktree and shows you the diff before applying anything. |

**One app. Your PC. Your rules.** Free, open source, and local-first.

[![License](https://img.shields.io/badge/license-Apache%202.0-8b9dff?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-5eead4?style=flat-square)](#platform-support)
[![Linux and macOS](https://img.shields.io/badge/Linux%20%26%20macOS-coming%20soon-a78bfa?style=flat-square)](#platform-support)
[![Python](https://img.shields.io/badge/python-3.11%20%E2%80%93%203.13-7dd3fc?style=flat-square)](#requirements)
[![Local-first](https://img.shields.io/badge/servers-127.0.0.1%20only-fb7185?style=flat-square)](#privacy-and-security)
[![Credits](https://img.shields.io/badge/credits-open%20source-a78bfa?style=flat-square)](#credits-and-license)

**[⚡ Quick start](#quick-start)** · [🖥️ Platform support](#platform-support) · [🗣️ What you can say](#what-you-can-say) · [📸 Screenshots](#screenshots) · [🧠 AI models](#ai-models) · [✨ Everything it does](#everything-it-does) · [🔒 Privacy](#privacy-and-security) · [🙏 Credits](#credits-and-license)

### [⬇️ Download IgrisSetup.exe for Windows](https://github.com/tonyb760/Igris/releases/latest)

Windows 10/11 · Free & open source · Unsigned installer ([verify SHA-256](https://github.com/tonyb760/Igris/releases/latest)) · Linux & macOS coming soon

</div>

---

## Demo

https://github.com/user-attachments/assets/38b52d9a-6c5f-46f6-97c9-627f3376518b

<sub>**Igris in 15 seconds** — a motion-graphics promo built from the real Igris logo and HUD (not a live screen recording). [MP4 source](assets/launch/igris-demo-short.mp4) · [poster](assets/launch/igris-demo-poster.jpg) · [launch kit](docs/launch-kit.md)</sub>

---

## What you can say

Wake it with **"Igris"**. Ask, and it answers out loud; give it a job, and it uses your PC and the tools you approved.

| You say | What happens |
|---|---|
| 🌦️ *"Igris, what's the weather, and what's on my plate?"* | Answers out loud from the forecast and your Mission Control tasks. |
| 📚 *"Igris, search my knowledge base for SQL injection."* | Searches your local read-only Second Brain index and cites passages from your own notes and PDFs. |
| ⏰ *"Igris, brief me every morning at 7:30."* | Creates a Proactive Autopilot schedule; the briefing is spoken/notified when it is due. |
| 🔎 *"Igris, research Obsidian vs Notion and save a report."* | Runs Deep Research in the background using the web + Second Brain, saves a cited report with a comparison table, and can export it to PDF, DOCX, XLSX or Markdown. |
| 💻 *"Igris, fix subtract() in math_utils.py and run the tests."* | Starts a Voice Coding Cockpit job in a disposable worktree and waits for your **Apply / Discard** review. |
| 🎭 *"Igris, teach a routine called Work Mode."* … *"save the routine"* … *"run Work Mode."* | Records the replayable steps you perform, then replays them in order next time. |
| 👀 *"Igris, what's on my screen?"* | A **local** vision model explains the screen; the screenshot never leaves your PC. |
| 🎧 *Meeting / lecture copilot* | HUD **Meeting** tab (`N`) transcribes locally, can translate live, and on stop produces a summary + action items saved as an artifact and tasks. |
| 🖱️ *"Igris, talon mode. Open Calculator and add 12 and 30."* | Switches to **Talon mode**: Igris reads the active window's controls through Windows UI Automation and drives the real mouse and keyboard step by step. An Aurora cursor and **TALON** pill show each step while Talon mode is active. Say *"stop talon"*, press **Esc twice**, or move the mouse to stop. |
| 🔇 *"Igris, stop listening."* / *"Igris, start listening."* | Turns the microphone off and back on hands-free. "Stop listening" also drops desktop follow-up listening until the next wake word. |

<sub>No internet? The voice assistant keeps working with a local Ollama model. Someone else talking? Voice ID only answers recognised speakers. Everyday commands like time, volume, media, brightness, lock and opening apps run locally without an AI call.</sub>

---

## Why Igris

- 🎙️ **A real voice assistant.** Offline **"Igris"** wake word, local faster-whisper speech-to-text, a deep metallic voice (Edge neural TTS or offline SAPI/Kokoro), Voice ID and family/guest profiles.
- 🌌 **Looks the part.** An always-on-top Aurora neural orb widget, a WebGL2 orb that ripples as you talk and folds tighter as Igris thinks, and a sci-fi HUD at `/igris` with a 9-tab command center. The original Aurora guardian-knight emblem brands the app, tray and banner, and the HUD wears a glowing spaced I·G·R·I·S wordmark with an Aurora Neural Interface · Online tagline; the humanoid Sentinel look follows the selected **Theme** palette, and reply captions fade away automatically after Igris answers (set 5 s, 10 s, 30 s or never in **Settings → Hide reply overlay**).
- 🧠 **The brain you choose.** 15 direct cloud providers - OpenCode Go, Groq, Mistral, xAI (Grok), Moonshot/Kimi, MiniMax, Atlas Cloud, Gemini, OpenAI, Claude, GLM, DeepSeek, OpenRouter, NVIDIA and any custom OpenAI-compatible endpoint - or run fully local with Ollama. Switch provider and model live from **Settings > AI Models**.
- 🏠 **Local-first and private by design.** Server and HUD bind `127.0.0.1` only. Wake word, speech-to-text, Voice ID, Second Brain indexing and screen vision run on your PC; your name and secrets are redacted before anything reaches a cloud model.
- 🛠️ **It actually does the work.** Mission Control, Proactive Autopilot, Deep Research + Artifacts, Connector & MCP Hub, Voice Coding Cockpit, Teachable Routines, Parallel Sub-Agents, Meeting Copilot and a full real-tools suite.
- 🖱️ **Talon mode.** Say *"Igris, talon mode"* then tell Igris what to do - it reads the active window's controls, clicks, types and scrolls for you while showing every step with an Aurora cursor and a **TALON** status pill that disappears when Talon mode turns off. Risky clicks still wait for your yes, password fields are refused, and **Esc twice** or moving the mouse stops and disarms it instantly.
- 🛑 **You stay in charge.** Permission Center (per-tool Allow/Ask/Deny), confirmation gates on side effects, disposable git worktrees where nothing changes until you approve, and email that is read/drafted but never sent without your yes.

---

## Screenshots

<p align="center">
  <img src="docs/screenshots/hud-orb.png" alt="Igris HUD: full-bleed Aurora Singularity orb with live caption and composer" width="900">
</p>
<p align="center"><em>The Igris HUD - Aurora Singularity orb, orbiting tool chips and a command-center of edge sheets. Open it at <code>/igris</code>.</em></p>

<p align="center">
  <img src="docs/screenshots/hud-talon.png" alt="Igris HUD with Talon mode active: Standby and active Talon status chip" width="900">
</p>
<p align="center"><em>Talon mode: say "Igris, talon mode", click the Talon mode button beside the status, or use the tray toggle. The Talon button sits beside the status in both orb and humanoid looks; turning Talon off hides the floating TALON pill. Igris drives the mouse and keyboard with an Aurora AI cursor - press Esc twice or move the mouse to stop and disarm it.</em></p>

<p align="center">
  <img src="docs/screenshots/widget-orb.png" alt="Floating orb widget with hover pill: Say Igris" width="410">
  &nbsp;
  <img src="docs/screenshots/orb-states.png" alt="Orb states: Idle, Listening, Thinking, Speaking, Error" width="430">
</p>
<p align="center"><em>The always-on-top floating orb widget (hover pill: "Say 'Igris'") and its Aurora state animations.</em></p>

HUD screenshots below use sample data (the AI Models example shows a real signed-in OpenCode Go provider); the Knowledge search runs against a local Second Brain index.

| **Missions** - tasks, goals and projects, by voice or HUD | **Knowledge** - local, read-only Second Brain search |
| --- | --- |
| ![Missions panel](docs/screenshots/hud-missions.png) | ![Knowledge panel](docs/screenshots/hud-knowledge.png) |
| **Autopilot** - scheduled briefings, reminders, email and web-page watches | **Routines** - teach Igris a routine by voice, replay it later |
| ![Autopilot panel](docs/screenshots/hud-autopilot.png) | ![Routines section](docs/screenshots/hud-routines.png) |
| **Research** - background cited research and artifacts (PDF/DOCX/XLSX export) | **Code** - voice coding jobs with diff review, Apply / Discard |
| ![Research panel](docs/screenshots/hud-research.png) | ![Code panel](docs/screenshots/hud-code.png) |
| **Meeting** - meeting and lecture notes with live transcription and translation | **Connect** - Google Workspace, GitHub, RSS feeds and MCP servers |
| ![Meeting panel](docs/screenshots/hud-meeting.png) | ![Connect panel](docs/screenshots/hud-connect.png) |
| **Access** - custom wake word and family/guest voice profiles | **Permission Center** - per-tool Allow / Ask / Deny policy |
| ![Access panel](docs/screenshots/hud-access.png) | ![Permissions panel](docs/screenshots/hud-permissions.png) |

<p align="center">
  <img src="docs/screenshots/hud-models.png" alt="Settings > AI Models: signed-in providers, active brain and clickable model dropdown" width="680">
</p>
<p align="center"><em>Settings → AI Models: every provider you have signed into, with a clickable model dropdown and instant switching.</em></p>

---

## Quick start

You need **Windows 10/11** and a microphone (the HUD also accepts typed messages). For voice, a **wired headset or USB microphone is recommended**; many modern built-in laptop microphones work well in a quiet room, while Bluetooth/array mics can pick up more echo and room noise. The Windows installer bundles the built HUD and installs [uv](https://docs.astral.sh/uv/getting-started/installation/) automatically if it is missing; [Node.js 22.22+ (24+ recommended)](https://nodejs.org) is only needed for source installs/HUD development. Python 3.11-3.13 is managed by `uv`. **Linux and macOS are coming soon** - see [Platform support](#platform-support) below.

```powershell
git clone https://github.com/tonyb760/Igris.git
cd Igris
.\scripts\install\Install-Igris.ps1
```

Prefer a classic installer wizard? Download the latest unsigned `IgrisSetup.exe` from [GitHub Releases](https://github.com/tonyb760/Igris/releases/latest) (SmartScreen: **More info → Run anyway**; compare the SHA-256 in the release notes), or build it locally with Inno Setup 6:

```powershell
.\scripts\install\build_installer.ps1   # needs Inno Setup 6
.\dist\IgrisSetup.exe
```

The wizard asks **"How should Igris think?"** - choose **Local Ollama** (it downloads Ollama + `qwen3.5:2b` for you), and/or tick any number of direct providers and paste each API key on its own page. Everything is saved to `~/.igris/cloud-keys.env`. The **Voices** page lets you pick voice packs: **English - recommended** is ticked by default (Heart, Bella, Nicole, Emma, George + Christopher, Andrew, Oliver, Ava, Hollie), and you can add extra English, French, Spanish, Italian, German or Hindi packs; more can be enabled or downloaded later in **Settings > Voice**.

Then launch **Igris** from the Start Menu/Desktop (or double-click **`Start Igris.cmd`**) and say:

> **"Igris, what's the weather?"** … then **"Igris, add a task to call Mom at 7."**

On first start Igris asks you to read three short sentences to learn your voice. Full manual install, requirements, brain setup and troubleshooting are in the collapsible guides below.

<details>
<summary><b>📖 Full setup guide</b> (requirements, manual install, how it fits together, running it, troubleshooting)</summary>

### Requirements

| | |
|---|---|
| OS | **Windows 10/11** (v1 supported); **Linux and macOS are coming soon** - see [Platform support](#platform-support) |
| Python | 3.11 - 3.13 |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Python package manager; the Windows installer installs it automatically if missing |
| [Node.js](https://nodejs.org) 22.22+ (24+ recommended), npm 11.19+ | HUD frontend; needed for source installs and HUD development. The Windows installer bundles the built HUD and runs without Node.js |
| [Rust](https://rustup.rs) + MSVC Build Tools | Only for the native extension (`--group desktop-native`); drop it if you do not have Rust |
| [Ollama](https://ollama.com/download) | Optional local brain and fallback/vision model; the installer can download Ollama + `qwen3.5:2b` for you |
| Microphone | For voice (the HUD also accepts typed messages). A **wired headset or USB microphone is recommended**; good built-in laptop mics work well in a quiet room, while Bluetooth mics may add echo/noise |

### How it fits together

```
 you ──voice──▶ Aurora orb / HUD ──▶ Igris server (127.0.0.1:8000)
                                      │
                                      ├──▶ Settings > AI Models
                                      │      OpenCode Go · Groq · xAI · Gemini · Claude · … or Custom
                                      ├──▶ Local Ollama (127.0.0.1:11434) ── local brain / fallback / vision
                                      └──▶ Second Brain · Missions · Autopilot · Research · Code · Meeting · Connect
```

### Manual install (from a clone)

```powershell
git clone https://github.com/tonyb760/Igris.git
cd Igris
uv sync --extra desktop --extra voice --extra igris-desktop --extra browser --group desktop-native
cd frontend
npm ci
cd ..
.venv\Scripts\igris.exe init --engine ollama --no-download --no-analytics --force
```

Drop `--group desktop-native` if Rust/MSVC Build Tools are not installed - everything still works, a little slower.

### Windows installer details

- `scripts\install\Install-Igris.ps1` installs Igris under `%LOCALAPPDATA%\Programs\Igris`: copies the app, installs `uv` automatically if missing (official astral.sh user installer), creates `.venv` with `uv` (desktop, voice, desktop tray and browser extras), applies the chosen voice packs (writing `~/.igris/voice.json` and pre-downloading selected Kokoro voice files; existing voice/language preferences are kept on upgrades), rebuilds the HUD with `npm` when Node.js 22.22+ and npm 11.19+ are available or uses the bundled static HUD otherwise, creates `Documents\Knowledge Base`, asks for the AI brains, saves everything in `~/.igris/cloud-keys.env` (timestamped backup, unrelated keys kept), creates Start Menu/Desktop shortcuts, optional Start with Windows, and launches.
- `scripts\install\build_installer.ps1` + `igris.iss` build the Inno Setup `IgrisSetup.exe` wizard (Inno Setup 6; per-user installs under `%LOCALAPPDATA%\Programs\Inno Setup 6` are detected). Its **AI Brains** page is a scrollable checklist; each ticked provider gets its own key/model page (Custom also asks for Base URL). Its **Voices** page selects voice packs (English recommended is ticked; optional French, Spanish, Italian, German, Hindi and extra English packs can be enabled later in Settings > Voice). Release builds pass `-Version <x.y.z>` so the installer hands that version to `uv sync` and installed copies report the tagged version (for example `1.0.4`) instead of `0.0.0+unknown`. Builds are unsigned unless `-CertificateThumbprint <sha1>` is passed with a trusted code-signing certificate in `Cert:\CurrentUser\My`; the current release is **unsigned**, so see the [latest release notes](https://github.com/tonyb760/Igris/releases/latest) for its SHA-256 and SmartScreen guidance.
- Uninstall with Windows Apps or `scripts\install\Uninstall-Igris.ps1`; it keeps `~/.igris` and `Documents\Knowledge Base` unless you pass `-PurgeData`.
- Setup progress/errors are logged to `~/.igris/install.log` (and `install-uv.err.log` beside it).
- Reconfigure the brain later without reinstalling:

  ```powershell
  .\scripts\install\Install-Igris.ps1 -ConfigureBrainOnly -Provider ollama
  .\scripts\install\Install-Igris.ps1 -ConfigureBrainOnly -Provider opencode -ApiKey oc_sk_xxx
  ```

### Run it

**Windows desktop app (orb + tray + single HUD window):**

```powershell
.venv\Scripts\pythonw.exe -m igris.igris_desktop --open
```

or double-click **`Start Igris.cmd`**. This starts the Igris server hidden, shows the tray icon and floating orb, and opens a single HUD app window at **http://localhost:5173/igris** (opening Igris again focuses the existing window rather than creating another). Right-click the orb or tray icon for options (mute mic, private offline voice, quit).

**Any OS (server + HUD in the browser):**

```powershell
uv run igris gui
```

Then open **http://localhost:5173/igris**.

**Talk to it:** say **"Igris"**, then your question - or click the core in the HUD. On first start, Igris asks you to read three short sentences to learn your voice (Settings → Your voice).

> Only one listener runs at a time. While the HUD tab's mic is on, the floating orb pauses itself so you are not answered twice. Turn the HUD mic off and the orb resumes after a few seconds.

### Troubleshooting

| Symptom | Fix |
|---|---|
| Wake word doesn't react | A HUD tab is listening (see note above), the wrong mic is selected, or Whisper misheard the name. For best results use a **wired headset or USB microphone** (good built-in laptop mics work in a quiet room); check `~/.igris/desktop.log` for `Listening on .` / wake lines, and try a quieter room or closer mic position. You can add Whisper mishearings to `_IGRIS` in `src/igris/igris_desktop.py`. |
| "Network error" opening the HUD | Use `http://localhost:5173/igris`, not `127.0.0.1`. |
| Cloud replies fail / fallback to local model | Check `IGRIS_PROVIDER`, the provider's API key, `IGRIS_BRAIN_MODEL` and the key's workspace/expiry. Logs: `~/.igris/desktop.log` and `~/.igris/desktop-services.log`. |
| Local Ollama replies are empty or connection refused | Make sure Ollama is running (`ollama serve` or the Ollama tray app), pull the model (`ollama pull qwen3.5:2b`), and check `IGRIS_PROVIDER=ollama` + `IGRIS_BRAIN_MODEL`. Logs: `~/.igris/desktop.log` and `~/.igris/desktop-services.log`. |
| Installer could not download Ollama or the model | Finish the install, then install Ollama from https://ollama.com/download and run `ollama pull qwen3.5:2b`; or re-run `Install-Igris.ps1 -ConfigureBrainOnly -Provider ollama`. |
| Settings > AI Models shows no models for a provider | The provider's model-list endpoint may be rate-limited or incompatible with your key; type the model ID manually under **Use a custom model ID** and click **Use model**. Keys and the active model are saved in `~/.igris/cloud-keys.env`. |
| `IgrisSetup.exe` fails or Igris won't launch after install | Check `~/.igris/install.log` (and `install-uv.err.log` beside it) for the setup step that failed; the installer needs internet access, installs `uv` automatically if missing, bundles the HUD (Node.js is only needed if rebuilding the HUD from source), and writes `.venv` into `%LOCALAPPDATA%\Programs\Igris`. |
| Some voices are missing from the Voice list | Enable their **Voice packs** in **Settings > Voice** (for example French, Spanish, Italian, German, Hindi or English extra). Kokoro local voices download their small voice files when a pack is enabled; Edge voices stream online. |
| Desktop mic mishears words | In **Settings > Voice**, set **Desktop speech recognition** to **Accurate (small model, slower)**; the fast default is `base.en` (about 4x faster). You can also set `IGRIS_DESKTOP_STT=small` and add comma-separated `IGRIS_STT_HOTWORDS` before launching Igris. |
| Non-English replies or desktop voice sound wrong | Pick the matching voice and **Language you speak** (selecting a voice also switches the language automatically). On the desktop app the first non-English command downloads the multilingual Whisper `base` model; choose **Accurate** for `small`. Edge voices need internet; Kokoro local voices work offline after their first download. |
| Slow first local reply | Normal: the local model loads into memory once, then stays warm. |
| `igris gui` won't start after an update | Close any open `igris chat` window and run `uv sync` again. |

</details>

---

## Platform support

Igris v1 is built and verified on **Windows 10/11**. The native Aurora orb and tray app, offline **"Igris"** wake word, Windows UI Automation, Talon mode and the Igris installer are Windows-only.

**Linux and macOS are coming soon.** They are not part of the v1 release, are not supported yet, and do not have an installer or support matrix in this version.

| Capability | Windows 10/11 | Linux | macOS |
|---|---|---|---|
| API server, `igris` CLI, browser HUD | Full support | Coming soon | Coming soon |
| Cloud providers + local Ollama; HUD panels (Missions, Knowledge/Second Brain, Autopilot, Research/Artifacts, Code, Routines, Sub-Agents, Meeting, Connect/MCP, Permissions) | Full support | Coming soon | Coming soon |
| HUD voice chat: mic, local Whisper fallback, Voice ID, spoken replies | Native desktop + HUD | Coming soon | Coming soon |
| Always-on Aurora orb + tray app, offline **"Igris"** wake word, background listening, Private voice | Full support | Coming soon | Coming soon |
| Talon mode + PC control: mouse/keyboard automation, window/UI Automation reading, app tracker | Full support | Coming soon | Coming soon |
| Desktop controls: media/volume/brightness, clipboard, lock/power, native screen capture | Full support | Coming soon | Coming soon |
| Screen/webcam vision + Meeting capture | Full support | Coming soon | Coming soon |
| Browser automation (`browser_*`) | Playwright + Edge/Brave | Coming soon | Coming soon |
| Windows installer (`IgrisSetup.exe` / `Install-Igris.ps1`), Start with Windows, uninstaller | Full support | Coming soon | Coming soon |

**Windows 10/11** is the supported platform for v1: install from source with the Quick start above or the Windows installer, run the native orb/tray app, and use Talon mode with Windows UI Automation.

**Talon and Freefall:** Native Talon (Windows UI Automation plus mouse/keyboard automation, Permission Center, action log, confirmation gates and Esc-twice stop) is the supported Windows v1 engine. The optional Freefall engine behind Talon is experimental and planned for a post-v1 release; it is not included in the Windows v1 build.

**Linux and macOS (coming soon):** support is planned for a future release. The source tree still contains upstream framework code, docs and the Tauri shell, but those platforms are not installed, tested or supported by Igris v1.

---

## AI models

Igris is **bring-your-own-brain**. Sign in during installation, or open the HUD **Settings** (gear icon) → **AI Models** tab to add/update/remove API keys, load each provider's model list, click the model box to pick any model from the dropdown, and switch the active brain instantly with no restart (the active brain is shown at the top; local Ollama appears when running).

| `IGRIS_PROVIDER` | Provider | Key variable | Default model |
|---|---|---|---|
| `opencode` | **OpenCode Go** | `OPENCODE_API_KEY` (or `IGRIS_API_KEY`) | `deepseek-v4.1-flash` |
| `groq` | **Groq** | `GROQ_API_KEY` | `openai/gpt-oss-120b` |
| `mistral` | **Mistral** | `MISTRAL_API_KEY` | `mistral-small-latest` |
| `xai` (alias `grok`) | **xAI (Grok)** | `XAI_API_KEY` | `grok-4.7` |
| `moonshot` (alias `kimi`) | **Moonshot (Kimi)** | `MOONSHOT_API_KEY` | `kimi-k3.1-pro` |
| `minimax` | **MiniMax** | `MINIMAX_API_KEY` | `MiniMax-M3` |
| `atlascloud` (alias `atlas-cloud`) | **Atlas Cloud** | `ATLASCLOUD_API_KEY` | `atlascloud/openai/gpt-5.4-mini` |
| `gemini` | **Gemini** | `GEMINI_API_KEY` | `gemini-3.8-flash` |
| `openai` | **OpenAI** | `OPENAI_API_KEY` | `gpt-6-luna` |
| `claude` | **Claude** | `ANTHROPIC_API_KEY` | `claude-haiku-5-5` |
| `glm` | **GLM (Z.ai)** | `ZAI_API_KEY` | `glm-5.3-flash` |
| `deepseek` | **DeepSeek** | `DEEPSEEK_API_KEY` | `deepseek-chat` |
| `openrouter` | **OpenRouter** | `OPENROUTER_API_KEY` | `nvidia/nemotron-3.5-lightning:free` |
| `nvidia` | **NVIDIA** | `NVIDIA_API_KEY` | `nvidia/nemotron-3.5-lightning-30b-a3b` |
| `custom` | **Custom OpenAI-compatible** | `IGRIS_API_KEY` (+ `IGRIS_API_BASE`) | set `IGRIS_BRAIN_MODEL` |
| `ollama` | **Local Ollama** | none - runs at `http://localhost:11434/v1` | `qwen3.5:2b` |

Use `IGRIS_BRAIN_MODEL=<model-id>` to override any provider's default model. If a cloud provider fails, Igris falls back to local Ollama (`OMNIROUTE_LOCAL_FALLBACK`, default `qwen3.5:2b`; set `OLLAMA_HOST` if Ollama runs elsewhere).

<details>
<summary><b>🔑 Provider notes</b> (OpenCode Go, local Ollama, Atlas Cloud, custom endpoints, manual <code>cloud-keys.env</code>)</summary>

- **OpenCode Go** — `IGRIS_PROVIDER=opencode` is first-class: Igris adds the required `User-Agent` and `x-opencode-session` headers automatically (default session `ses_igris_local_0001`; override with `IGRIS_OPENCODE_SESSION=ses_...`). Get a key from **OpenCode Console → Account → Personal API keys → Add API key** (choose the workspace with your Go subscription, **Models only** permission; keys start with `oc_sk_`). `OPENCODE_API_KEY` is preferred; `IGRIS_API_KEY` is accepted as a fallback. Model IDs for Go are listed at `https://opencode.ai/inference/go/v1/models`; the default is `deepseek-v4.1-flash`. The earlier `IGRIS_PROVIDER=custom` + `IGRIS_API_BASE=https://opencode.ai/inference/go/openai/v1` + `IGRIS_EXTRA_HEADERS` setup still works, and `IGRIS_EXTRA_HEADERS` (JSON) can override any built-in header.
- **Local Ollama** — run the brain entirely on your PC with `IGRIS_PROVIDER=ollama` and `IGRIS_BRAIN_MODEL=qwen3.5:2b` (or a larger tool-capable model like `qwen3.5:9b` if your GPU allows). Install Ollama from [ollama.com/download](https://ollama.com/download) (or let the installer do it) and `ollama pull qwen3.5:2b`. `OLLAMA_HOST` accepts a URL or bare `host:port`, and `0.0.0.0` is mapped to `localhost` for clients. When the local brain is selected the desktop app starts `ollama serve` hidden at launch, and Qwen3.5 "thinking" is disabled automatically so replies are not left empty.
- **Atlas Cloud** — model IDs can be written with or without the `atlascloud/` prefix (the prefix is stripped before calling the API). Default: `atlascloud/openai/gpt-5.4-mini`.
- **Custom** — any OpenAI-compatible endpoint: set `IGRIS_PROVIDER=custom`, `IGRIS_API_BASE=https://your-host/v1`, `IGRIS_API_KEY=...` and `IGRIS_BRAIN_MODEL=<model-id>`. `IGRIS_API_BASE` overrides the base URL only for `custom`.
- **Manual config** — everything the Settings tab writes lives in `~/.igris/cloud-keys.env` (`C:\Users\<you>\.igris\cloud-keys.env` on Windows), outside the repo and loaded at desktop startup. A minimal two-line example:

  ```ini
  IGRIS_PROVIDER=groq
  GROQ_API_KEY=your-key
  ```

- **Talon model** — Talon always uses the active brain provider and model selected in **Settings → AI Models**, read live so switching models applies to the next Talon request. There is no separate Talon model override; legacy `IGRIS_TALON_MODEL` / `IGRIS_PILOT_MODEL` variables are ignored.

</details>

---

## Voices

Choose the voice engine and voice in **Settings → Voice**, then use **Preview voice** to audition it before speaking. Picking a Kokoro voice automatically switches the engine to **Kokoro (local)**; picking an Edge voice switches to **Igris (Edge neural)**. Picking any voice also switches **Language you speak** to that voice's language, and **Preview voice** speaks a sample in the selected voice's own language.

Voices are grouped into **voice packs**. The installer ticks **English - recommended** by default (the highest-rated English voices) and includes optional French, Spanish, Italian, German, Hindi and extra English packs; tick any you want during setup. Later, open **Settings → Voice → Voice packs** to enable more packs: local Kokoro voice files download when enabled and the model pre-warms in the background when a Kokoro voice is selected, while Edge neural voices stream from the internet with nothing to install. The enabled packs, engine, voice, speed and language are saved in `~/.igris/voice.json` and shared with the desktop app.

| Engine | Network | Voice list |
|---|---|---|
| **Igris** (default) | Edge neural voices need internet; adds a metallic Aurora effect | 21 presets across English, French, Spanish, Italian and German |
| **Kokoro** | Local/offline (`kokoro` package; pre-warmed in the background when selected, first use may still take a few seconds on CPU) | 21 presets across English, French, Spanish, Italian and Hindi |
| **Instant** | Browser/Edge Web Speech voices | Voices installed in Windows/Edge (US, UK, India English) |
| **Private voice** | Offline Windows SAPI (desktop tray toggle) | Installed Windows SAPI voices |

The Igris voice effect uses optional `scipy` when it is installed and falls back to pure numpy otherwise.

### Igris — Edge neural voices

| Language | Voices |
|---|---|
| English (US) | Christopher *(default, deep)*, Andrew, Brian, Guy, Roger, Eric — male; Ava, Emma — female |
| English (UK) | Oliver — male; Hollie — female |
| English (India) | Prabhat — male; Neerja — female |
| French | Yves — male; Yvette — female |
| Spanish | Álvaro — male; Elvira, Ximena — female |
| Italian | Diego — male; Isabella — female |
| German | Christoph — male; Tanja — female |

### Kokoro — local voices

| Language | Voices |
|---|---|
| English (US) | Heart *(best)*, Bella, Nicole, Sarah — female; Fenrir, Michael, Puck — male; Adam — weaker |
| English (UK) | Emma, Isabella — female; George, Fable — male; Lewis — weaker |
| Hindi | Alpha — female; Omega — male |
| French | Siwis — female |
| Spanish | Dora — female; Alex, Santa — male |
| Italian | Sara — female; Nicola — male |

Kokoro's quality grades come from its official `VOICES.md`. Kokoro has **no German voices**; German uses the Edge presets above.

**Languages:** **Language you speak** supports English (India/UK/US), Hindi, French, Spanish, Italian and German. It controls the reply language instruction, the HUD's browser speech recognition and the browser voice list, and is shared with the desktop app: the desktop prompt replies in that language and its local Whisper recognition uses the matching language model (`base.en`/`base` for Fast, `small.en`/`small` for Accurate; `IGRIS_DESKTOP_STT` still overrides the model and `IGRIS_STT_HOTWORDS` adds custom words). The first non-English desktop command downloads the multilingual Whisper model.

<details>
<summary><b>Voice IDs</b> (for configs and troubleshooting)</summary>

**Igris / Edge neural (21):**

`en-US-ChristopherNeural` *(default)*, `en-US-AndrewNeural`, `en-US-BrianNeural`, `en-US-GuyNeural`, `en-US-RogerNeural`, `en-US-EricNeural`, `en-GB-OliverNeural`, `en-IN-PrabhatNeural`, `en-US-AvaNeural`, `en-US-EmmaNeural`, `en-GB-HollieNeural`, `en-IN-NeerjaNeural`, `fr-FR-YvesNeural`, `fr-FR-YvetteNeural`, `es-ES-AlvaroNeural`, `es-ES-ElviraNeural`, `es-ES-XimenaNeural`, `it-IT-DiegoNeural`, `it-IT-IsabellaNeural`, `de-DE-ChristophNeural`, `de-DE-TanjaNeural`

**Kokoro local (21):**

`af_heart` *(best)*, `af_bella`, `af_nicole`, `af_sarah`, `bf_emma`, `bf_isabella`, `am_fenrir`, `am_michael`, `am_puck`, `am_adam`, `bm_george`, `bm_fable`, `bm_lewis`, `hf_alpha`, `hm_omega`, `ff_siwis`, `ef_dora`, `em_alex`, `em_santa`, `if_sara`, `im_nicola`

The selected engine/voice/speed, language, call name, reply style, desktop recognition accuracy and enabled voice packs are stored in `~/.igris/voice.json` and shared by the HUD and desktop app. The legacy `IGRIS_VOICE` environment variable sets only the initial default Edge voice when no `voice.json` exists.

</details>

---

## Everything it does

- 🎙️ **Hands-free voice.** Offline **"Igris"** wake word, local faster-whisper speech-to-text, and a deep metallic voice (Edge neural TTS or offline SAPI/Kokoro). Say *"learn my voice"* to redo Voice ID or *"forget my voice"* to turn it off. Igris skips loopback devices like Stereo Mix and auto-picks a real microphone (preferring a headset); choose any mic in **Settings -> Microphone** when your PC has several (the desktop app also has a **Microphone** submenu in the tray menu). Say *"stop listening"* to switch the mic off and *"start listening"* to bring it back hands-free. Igris waits about 3.5 s of silence before ending your turn (adjust 3-5 s in Settings; desktop app: pause_s in desktop.json).
- 🔐 **Voice ID + family profiles.** Learns your voice on this PC with a WeSpeaker ONNX voiceprint (never uploaded) and ignores other speakers. Add **member** and **guest** profiles (`profile_add`, HUD **Access**); guests are restricted server-side to safe basics (weather, web search, briefings, read-only artifact/research info). Wake word in `~/.igris/wake_word.json`, profiles in `~/.igris/profiles.json`, voiceprints in `~/.igris/voiceid/`.
- 🌌 **Aurora orb + holographic HUD.** Always-on-top floating orb widget with hover pill and rich right-click menu, plus a full-screen sci-fi HUD at `/igris`. Switch between the orb and a humanoid Sentinel look - the humanoid automatically follows the **Theme** palette selected in Settings (Aurora, Ocean, Glacier, Rose, Amber, Emerald, Violet). The WebGL2 dust cloud ripples as you talk, folds tighter as Igris thinks, spins rings while a tool runs, and pulses as it speaks. Both looks keep the text box hidden behind a **Type** button until you want it, and the humanoid's bottom status pill has mic and Talon buttons for hands-free use.
- 🖱️ **Talon mode (Windows).** Turn it on by voice (*"Igris, talon mode"*) in the orb or humanoid look, the HUD Talon mode button beside the status, or the tray menu - turning it on in the HUD starts listening on your chosen microphone - then just say what to do (e.g. *"open Calculator and add 12 and 30"*). Igris streams one command per line to the active brain model selected in **Settings → AI Models**, reads each app's controls through Windows UI Automation, glides the pointer with an Aurora AI cursor, and shows progress in a floating **TALON** pill that appears only while Talon mode is active. Action-only commands (e.g. *"Open my Documents folder"*) run silently without a spoken confirmation; questions, failures, confirmations and clarifications still get a reply. Talon waits for the screen to settle after each action, re-reads controls fresh before clicking, includes visible window text, the focused control and any dialogs, and checks *"done"* against the screen. Every action goes through the normal tool pipeline, so Permission Center, the action log and confirmation gates still apply; text boxes named "Post" are typeable while destructive/outbound buttons still wait for a yes. Stops and turns Talon off on **Esc twice**, moving the mouse between actions, *"stop talon"* or *"turn talon off"*; also turns off after 5 idle minutes. Max 8 screen checks per request. Legacy *"pilot mode"* / *"stop pilot"* voice commands still work. Set IGRIS_DISABLE_DESKTOP_CONTROL=1 to turn desktop tools and Talon off.
- ⚡ **Fast replies.** Instant local handling for time, volume, media, brightness, lock and app launching; cloud replies stream sentence by sentence.
- 🧠 **Direct providers + local Ollama.** See the full [AI models](#ai-models) table. Sign in during install or in **Settings > AI Models**, then pick any model to switch instantly. Desktop startup no longer waits for OmniRoute when a direct provider or local model is configured.
- 🛠️ **Real tools.** Weather, web search, reminders + morning brief, Google Calendar, Gmail (read + draft, never auto-send), memory, files, clipboard, media keys, open/close apps, browser automation, desktop control, *"what's on my screen"* via a local vision model, and a Telegram bot.
- 📚 **Second Brain.** A local, read-only SQLite FTS5 index of your Knowledge Base folder (`Documents/Knowledge Base`, auto-created on first run - Windows uses your real Documents folder even when OneDrive-redirected; Markdown, HTML, PDF, DOCX, JSON, CSV, text). Ask by voice with citations (*"search my knowledge base for..."*) or use the HUD **Knowledge** tab. Index lives in `~/.igris/second_brain.db`; the Knowledge Base folder is never written to.
- ✅ **Mission Control.** Local tasks, goals and projects in `~/.igris/mission_control.db`. Add/list/complete by voice (*"add a task to..."*, *"what's on my plate?"*) or in the HUD **Missions** tab.
- 🛡️ **Permission Center.** Per-tool **Allow / Ask / Deny** policy in `~/.igris/permissions.json`, managed in HUD **Access**. `Ask` holds the call and runs it once after a clear yes; `Deny` blocks it. Existing confirmation gates (email send, risky PC actions) still apply.
- ⏰ **Proactive Autopilot.** Always-on local triggers in `~/.igris/autopilot.db`: scheduled briefings/reminders/recurring tasks, interval reminders, Gmail watches (new matching unread mail; silent baseline first) and web-page watches (page changed or keyword appeared). Voice examples: *"brief me every morning at 7:30"*, *"remind me every Friday at 4 to review tasks"*, *"alert me when an invoice email arrives"*, *"watch this page for changes"*. Background actions are limited to notify, add a Mission Control task, or speak a briefing; alerts go through the desktop orb/notification (and Telegram when configured). Checks due triggers every 15 seconds (`IGRIS_AUTOPILOT_TICK`); email/web watches check every 5 minutes. Manage from the **Autopilot** tab or voice (`autopilot_add_schedule`, `autopilot_add_interval`, `autopilot_watch_email`, `autopilot_watch_web`, `autopilot_list_triggers`, `autopilot_toggle_trigger`, `autopilot_remove_trigger`).
- 🔎 **Deep Research + Artifacts.** Ask *"research X"* or *"compare A vs B and save a report"*. Igris uses DuckDuckGo (`ddgs`), reads public web pages only (loopback/private/link-local addresses blocked, including redirects; size-limited), adds matching passages from your Second Brain, and asks the brain model for a cited Markdown report (with a comparison table when comparing) and appends a numbered Sources list deterministically. Jobs notify you when done; artifacts live in `~/.igris/artifacts.db` + `~/.igris/artifacts/` with PDF/DOCX/XLSX/Markdown exports. HUD **Research** tab starts quick/standard/deep research and shows jobs; voice tools: `research_start`, `research_status`, `artifact_list`, `artifact_read`, `artifact_export`, `artifact_save`. Web pages and Knowledge Base text are treated as untrusted sources only.
- 🔌 **Connector & MCP Hub.** HUD **Connect** tab (`C`): **Google Workspace** (Drive, Tasks, Contacts, Gmail, Calendar share one OAuth sign-in; voice tools `drive_search`, `drive_read`, `google_tasks_list`, `google_tasks_add`, `contacts_search`), **GitHub Notifications** (personal access token validated against the GitHub API; `github_notifications`), **RSS / News feeds** (public RSS/Atom URLs, SSRF-checked; `rss_latest`) and **MCP servers** (stdio commands or streamable-HTTP endpoints; tools exposed as permission-gated `mcp_<server>_<tool>` and wrapped as untrusted data; manage with `mcp_list_servers`, `mcp_add_server`, `mcp_connect_server`, `mcp_remove_server`, `connector_status`). Credentials follow `~/.igris/connectors/` (`google.json`, `github.json`, `news_rss.json`); MCP config in `~/.igris/mcp_servers.json` and cached tools in `~/.igris/mcp_tools_cache.json`.
- 💻 **Voice Coding Cockpit.** Add a local git repository in HUD **Code** (`D`) or by voice (`coding_add_project`), then ask Igris to fix, change or test code (`coding_start`). A background agent works only inside a disposable git worktree (`~/.igris/worktrees/session-N`), can read/write project files and run allow-listed test/build commands, and stops with a summary + unified diff awaiting review. **Apply** (`coding_apply`) checks and applies the patch to your real working tree (no auto-commit); **Discard** (`coding_discard`) removes the worktree. Nothing changes in your repo until you approve. State in `~/.igris/coding.db`; tools: `coding_add_project`, `coding_list_projects`, `coding_start`, `coding_status`, `coding_review`, `coding_apply`, `coding_discard`.
- 🎭 **Teachable Routines.** Say *"teach a routine called Work Mode"*, do the steps (apps, websites, briefings, searches, media/brightness...), then *"save the routine"*; later *"run Work Mode"* replays them in order (`~/.igris/routines.db`). Only replayable actions are recorded; steps denied in Permission Center are skipped. List/run/delete in the **Autopilot** tab or by voice (`routine_start_recording`, `routine_stop_recording`, `routine_list`, `routine_run`, `routine_delete`).
- 🧵 **Parallel Sub-Agents.** For a multi-part request, Igris launches up to 4 background helpers at once (`spawn_subagents`, `subagent_status`) for research, briefings, tasks, artifacts or general questions. Active helpers appear as orbiting chips in the HUD (via `/v1/igris/events` `subagents`), and one notification is pushed with all results when the batch finishes (`~/.igris/subagents.db`).
- 🎧 **Meeting & Lecture Copilot + Live Translation.** HUD **Meeting** tab (`N`) captures your microphone and optionally system/call audio (with a clear recording state), sends ~12s audio chunks to the local server, transcribes them locally with faster-whisper (chunks are never stored) and shows a live transcript. Optional **Live translation** adds translated captions for a target language. Stop to generate a summary + action items saved as an artifact and added to Mission Control. Voice: `meeting_start`, `meeting_stop`, `meeting_status`, `translate_text`. Data in `~/.igris/meetings.db`; set `IGRIS_MEETING_STT` (default `base.en`, e.g. `small` for multilingual).
- 📦 **Installer + source updates.** `IgrisSetup.exe` / `Install-Igris.ps1` installs with the multi-provider brain wizard; `Uninstall-Igris.ps1` removes it while keeping your data and Knowledge Base. The HUD **X** (or **Esc**) closes just the HUD window and keeps the tray/orb listening; **Settings → Exit Igris** (or the tray/orb **Quit Igris**) closes the HUD window, tray icon, floating orb and background server together. Source-install updates: System tab **Updates** card and `check_updates` / `apply_update` / `rollback_update` voice tools - git-based fast-forward with an automatic `igris-backup-<time>` branch, dirty-tree protection, state in `~/.igris/update_state.json`, one-click rollback, and app restart.
- 🚀 **Faster, self-healing startup.** Bounded engine discovery/model listing (no remote probe stalls), cached model lists, a desktop health watchdog that restarts the API server if it stops answering, and a single-window guard so the HUD is focused instead of duplicated.
- 🧱 **Underneath.** The Igris framework - agents, skills, presets, memory backends, evals and the `igris` CLI.

---

## Command center

Open the command-center sheet from the HUD's brain icon or with the keyboard. The gear icon opens **Settings** with **General** and **AI Models** tabs.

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

<details>
<summary><b>🔗 Local API endpoints & storage details</b></summary>

Local API endpoints (loopback only, same CSRF/local-host guard as the rest of Igris): `/v1/igris/knowledge/{status,search,file,reindex}`, `/v1/igris/missions/{overview,tasks,goals,projects}`, `/v1/igris/permissions` (plus `/reset`), `/v1/igris/autopilot/{overview,briefing}`, `/v1/igris/autopilot/rules` and `/v1/igris/autopilot/rules/{id}/run`, `/v1/igris/research/{overview,start}`, `/v1/igris/research/jobs/{id}`, `/v1/igris/artifacts` and `/v1/igris/artifacts/{id}/export`, `/v1/igris/connectors/overview`, `/v1/igris/connectors/google/setup`, `/v1/igris/connectors/github`, `/v1/igris/connectors/rss/feeds`, `/v1/igris/connectors/mcp` (plus `/{name}/connect`, `DELETE`), `/v1/igris/coding/{overview,projects,start,sessions/{id}}` (plus `/apply`, `/discard`), `/v1/igris/routines` (plus `/{id}/run`, `DELETE`), `/v1/igris/profiles` (plus `/{ref}/voice`, `DELETE`), `/v1/igris/wake-word` (GET/PUT), `/v1/igris/subagents/{overview,spawn,{id}}`, `/v1/igris/meetings` (plus `/{id}/chunk`, `/{id}/stop`, `DELETE`), `/v1/igris/translate`, `/v1/igris/updates/{status,apply,rollback}`, `/v1/igris/providers` (plus `/{provider}/key`, `/{provider}/models`, `/active`). Google OAuth uses the existing framework flow at `/v1/connectors/gdrive/oauth/start` → `/callback`.

On first run (install or first server start) Igris creates `Knowledge Base` in your Documents folder - drop your own notes and documents there and they are indexed automatically; opening the Knowledge tab triggers an incremental update. Set `IGRIS_KNOWLEDGE_ROOT` to use a different folder; PDF extraction uses `pypdf`.

Connector credentials follow the framework's `~/.igris/connectors/` layout: Google tokens live in `google.json` (shared by Drive/Tasks/Contacts/Gmail/Calendar), GitHub in `github.json`, RSS feeds in `news_rss.json`. The Google OAuth callback URL is `http://<host>:<port>/v1/connectors/gdrive/oauth/callback` (shown in the Connect tab); Google Tasks scope is full `tasks`. MCP servers reconnect per request (stdio subprocess or HTTP), time out safely, and treat all tool output as untrusted data.

</details>

---

## Privacy and security

- **Local by default:** wake word, speech-to-text, Voice ID and screen vision run on your PC; screenshots never leave it.
- **Secrets are redacted** (API keys, OTPs, card numbers) from tool results before they reach a cloud model.
- **Your name stays local:** `IGRIS_CREATOR` is swapped in on your PC after the reply comes back.
- **Side effects need your "yes":** sending email, power actions, moving files and similar are held until you confirm.
- **Localhost only:** server and HUD bind `127.0.0.1`, with Origin + Host checks on every Igris route (CSRF and DNS-rebinding protection).
- **Read-only Second Brain:** your Knowledge Base folder is never written to; the index stays in `~/.igris`.
- **Safe by construction coding:** background coding jobs run in disposable git worktrees; nothing touches your working tree until you click **Apply**.

See [SECURITY.md](SECURITY.md) for how to report vulnerabilities privately, and `SECURITY-ASSESSMENT.md` for the upstream assessment. This is a community fork and has not received a security certification.

---

## Under the hood

<details>
<summary><b>🧰 CLI, presets and the Igris framework</b></summary>

The Igris framework is available through the `igris` CLI:

```powershell
uv run igris                     # chat in the terminal
uv run igris init --preset deep-research --force
uv run igris ask "Summarize this repo"
uv run igris doctor              # check your setup
```

Presets, skills, memory, agents and evals are documented in `docs/` (framework reference; the sections above are the Igris v1 Windows app guide).

</details>

---

## Roadmap

See [ROADMAP.md](ROADMAP.md) for future possibilities and ideas (no dates or commitments), and [docs/development/roadmap.md](docs/development/roadmap.md) for the underlying framework workstreams.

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

## Support Igris

Igris is free and open source. If it saves you time:

- ⭐ **[Star the repository](https://github.com/tonyb760/Igris)** so more Windows users can find it.
- 🐛 **[Report a bug or request a feature](https://github.com/tonyb760/Igris/issues)**.
- 💬 **Share your setup or ask questions** in **[Discussions](https://github.com/tonyb760/Igris/discussions)**.
- 📣 **Tell someone about it** — the [launch kit](docs/launch-kit.md) has ready-to-post blurbs, demo storyboards, a 7-day sharing plan and a 15-second motion-graphics promo clip ([`assets/launch/igris-demo-short.mp4`](assets/launch/igris-demo-short.mp4)).
