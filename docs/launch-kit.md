# Igris launch kit

Ready-to-post copy, demo storyboards and a free 7-day sharing plan for **Igris v1.0.4** — a local-first AI voice assistant for Windows 10/11.

- Repository: <https://github.com/tonyb760/Igris>
- Download / releases: <https://github.com/tonyb760/Igris/releases/latest>
- License: Apache 2.0 ([LICENSE](../LICENSE), [NOTICE](../NOTICE))

## Facts to keep accurate

Use these exact details in posts so nothing is overstated:

| Topic | What is true today (v1.0.4, 22 Dec 2026) |
|---|---|
| Platform | **Windows 10/11** only in v1. **Linux and macOS are coming soon** (no dates). |
| Installer | `IgrisSetup.exe`, **unsigned** (SmartScreen may warn: **More info → Run anyway**). Release notes publish the SHA-256. |
| v1.0.4 installer | 28,286,568 bytes · SHA-256 `042730DBE749B297EC4ACFCBE4B2F5594B06630611534CEC71E899770C1C86ED` · ProductVersion 1.0.4 |
| Voice input | Offline **"Igris"** wake word, local faster-whisper speech-to-text, Voice ID profiles. |
| Voices | **42 voices in 6 languages** (English, French, Spanish, Italian, German, Hindi): 21 Edge neural presets (online, with the Igris effect) + 21 local Kokoro presets (offline after first download). Browser/Edge voices and Windows SAPI are also available. Selectable in the installer's **Voices** page and later in **Settings → Voice**. |
| AI models | Bring your own: **local Ollama** (the installer can download Ollama + `qwen3.5:2b`) or **15 direct cloud providers** (OpenCode Go, Groq, Mistral, xAI, Moonshot/Kimi, MiniMax, Atlas Cloud, Gemini, OpenAI, Claude, GLM, DeepSeek, OpenRouter, NVIDIA, or a custom OpenAI-compatible endpoint). Keys stay in `~/.igris/cloud-keys.env`. |
| Local-first | Server/HUD bind `127.0.0.1` only; wake word, STT, Voice ID, Second Brain indexing and local vision run on your PC; names/secrets are redacted before cloud calls. |
| Talon mode | Native Windows UI Automation + mouse/keyboard automation. Actions go through **Permission Center**, the action log and confirmation gates; password fields are refused; **Esc twice** (or moving the mouse) stops and disarms it; idle auto-off after 5 minutes. |
| Other features | Mission Control, Proactive Autopilot, Deep Research + Artifacts (PDF/DOCX/XLSX/MD export), Voice Coding Cockpit (disposable git worktrees + diff review), Teachable Routines, Parallel Sub-Agents, Meeting Copilot, Connector & MCP Hub. |
| Not included yet | Native Talon is the supported Windows engine; the **Freefall** engine is experimental and planned for a post-v1 release. **Parakeet GPU STT** is future only. Code signing is planned via SignPath and not enabled yet. |

Check `CHANGELOG.md` and the [latest release notes](https://github.com/tonyb760/Igris/releases/latest) before reposting a future release; the installer size and SHA-256 change every release.

## Before you post: launch checklist

- [ ] **Upload the social preview** (must be done in the GitHub web UI; the API does not support it): repo **Settings → General → Social preview → Edit → Upload** [`assets/social-preview.png`](../assets/social-preview.png) (1280×640).
- [ ] **Pin the repo** on your GitHub profile: open `github.com/tonyb760` while logged in, click **Customize your pins** in the Pinned section, tick **Igris** and click **Save pins**. Pinning only highlights the repo at the top of your profile page for visitors (up to 6 repos); it does not change the repo, its stars or search ranking.
- [ ] **Review the pre-rendered 15 s promo clip** [`assets/launch/igris-demo-short.mp4`](../assets/launch/igris-demo-short.mp4) (poster: [`assets/launch/igris-demo-poster.jpg`](../assets/launch/igris-demo-poster.jpg)). It is a motion-graphics promo built from the real Igris logo and HUD screenshot with synthesized ambient audio — **not** a live screen recording. Use it as the hero/social clip, and still record your own real screen footage (wake word, spoken answer, Talon mode, voice preview) for the storyboards below.
- [ ] **Record real screen clips** for the 3 vertical shorts (15–25 s each). `assets/igris-demo.gif` and `assets/igris_demo_reel.webp` are legacy/upstream assets showing an old **OpenJarvis** UI — do **not** use them in launch posts. Use the Igris HUD/orb screenshots in `docs/screenshots/` for stills.
- [ ] Exclude `.venv`, logs and `dist/` when sharing raw screen recordings.
- [ ] Do not promise dates for Linux/macOS, Freefall, Parakeet or code signing.

## Ready-made motion-graphics promo (v1.0.4)

A 15-second 1920×1080 / 30 fps H.264 + AAC promo clip is checked in for launch posts, GitHub README embeds or as a B-roll opener:

| File | Details |
|---|---|
| [`assets/launch/igris-demo-short.mp4`](../assets/launch/igris-demo-short.mp4) | 15.0 s · 5,309,694 bytes · SHA-256 `6ECFC0EA2069BB2D3F53932246B1CDC62708C8006426BAA79023D8269A4A6CCD` |
| [`assets/launch/igris-demo-poster.jpg`](../assets/launch/igris-demo-poster.jpg) | 1920×1080 poster/thumbnail (frame at 6 s) · SHA-256 `3DFC28B0B425F02022085ADA47E94D5C21D14F891B9528D6F9E73B94258306FB` |
| [`assets/launch/igris-demo-start.png`](../assets/launch/igris-demo-start.png) | 1920×1080 hero still: logo, tagline, feature chips, HUD screenshot card and 42 / 6 / 127.0.0.1 stats |
| [`assets/launch/igris-demo-end.png`](../assets/launch/igris-demo-end.png) | 1920×1080 end card: "Your voice. Your PC. Your AI.", "Download IgrisSetup.exe" CTA, Apache-2.0 and unsigned-installer note |

**Scene flow:** intro title (Igris logo, "Talk to your PC.", feature chips) → hero/HUD card with pulsing orb glow and slow push-in → end card with CTA. Aurora gradient, stars, drifting motes, synthesized ambient pad, chimes and transition whooshes.

**Where it is used:** the **Demo** section near the top of [`README.md`](../README.md) plays the clip inline. GitHub only renders a video player for files uploaded as issue/PR attachments (not for relative `.mp4` paths), so the README uses the uploaded copy at `https://github.com/user-attachments/assets/38b52d9a-6c5f-46f6-97c9-627f3376518b` (uploaded with `gh issue create --attach`, 5,309,694 bytes). The MP4 in `assets/launch/` remains the source file; if you replace the clip, upload the new file the same way and swap the URL in the README.

**What it is and isn't:**

- It is **motion graphics** made from the real Igris logo (`assets/igris-logo.png`) and the real HUD screenshot (`docs/screenshots/hud-orb.png`); the audio is synthesized, not a narration or recorded voice.
- It is **not** a live screen recording and shows no real voice interaction. For proof of wake word, spoken answers or Talon mode, record real clips using the storyboards below.
- Every claim on screen is v1.0.4-accurate: 42 voices / 6 languages, offline wake word, Talon PC control, 127.0.0.1 server, Windows 10/11, unsigned installer with SHA-256 in the release notes.
- Regenerate the start/end stills and the video after a release changes on-screen facts (voice count, installer name, platform support).

## Prompt for generating a hero/demo image

If you want a custom still or thumbnail quickly, generate it with any image model using this prompt:

> Create a 16:9 YouTube thumbnail: dark indigo-to-teal aurora gradient, on the left a large glowing IGRIS wordmark and the text "Local-first AI voice assistant for Windows", on the right a tilted floating screenshot of a dark sci-fi HUD with a glowing blue-violet aurora orb and a "TALON" pill, clean modern tech style, high contrast, no extra text.

Use real screen recordings for product claims; never edit screenshots to show features that are not in v1.0.4.

## 7-day free sharing cadence

| Day | Action |
|---|---|
| 1 | Upload social preview, pin repo, record the hero clip + 3 vertical shorts from the storyboards below. |
| 2 | Publish the 3 shorts on YouTube Shorts / TikTok / Instagram Reels / X / Bluesky; post the 3–5 min demo on YouTube; link the repo in the pinned comment/bio. |
| 3 | Show HN (Tue–Thu, ~8–10am US Eastern) + X/Bluesky/LinkedIn posts. |
| 4 | r/LocalLLaMA post, and the relevant Discord showcase channels. |
| 5 | Product Hunt launch + technical write-up on dev.to / Hashnode. |
| 6 | Submit to awesome lists and free directories (one at a time, following each list's criteria). |
| 7 | Review GitHub Traffic → Views/Referrers and double down on what worked. |

Repeat a lighter version for each release (v1.0.5, v1.1, …) — new releases are a natural, legitimate reason to share.

## Show HN

**Title suggestions** (pick one, keep it plain):

- `Show HN: Igris – Local-first voice assistant for Windows`
- `Show HN: Open-source Windows voice assistant with offline wake word and 42 voices`
- `Show HN: I built a local-first JARVIS-style assistant for Windows`

**First comment (author disclosure + specifics):**

> I built Igris, an open-source (Apache-2.0) local-first voice assistant for Windows 10/11.
>
> What it does today:
>
> - Offline "Igris" wake word, local faster-whisper speech-to-text, and Voice ID profiles.
> - 42 voices across 6 languages: 21 Edge neural voices and 21 local Kokoro voices, with previews in each voice's own language. Kokoro runs offline after its first download.
> - Bring your own brain: local Ollama (the installer can download Ollama + qwen3.5:2b) or any of 15 cloud providers you already have a key for. Keys stay in `~/.igris/cloud-keys.env`.
> - Talon mode: reads the active window through Windows UI Automation and drives mouse/keyboard. Every action goes through Permission Center and confirmation gates, password fields are refused, and Esc twice or moving the mouse stops and disarms it.
> - The server and HUD bind 127.0.0.1 only; wake word, STT, Voice ID, local vision and Second Brain indexing run on your PC, and names/secrets are redacted before any cloud request.
>
> Known limits: Windows only for v1 (Linux/macOS coming soon), the installer is unsigned for now (SmartScreen warns; SHA-256 is in the release notes), and the experimental Freefall engine and GPU Parakeet STT are not in v1.0.4.
>
> Installer: https://github.com/tonyb760/Igris/releases/latest — source install instructions are in the README. Happy to answer technical questions or hear what would make it useful for you.

**Tips:** reply to every substantive comment in the first 2–3 hours; be candid about unsigned installer and limits; don't ask friends to upvote.

## Reddit

Read each subreddit's rules first, disclose you are the author, and adapt the text. Don't post the same copy to several subreddits on the same day; never post where self-promotion is banned.

### r/LocalLLaMA

**Title:** I built a free, local-first Windows voice assistant with offline wake word, local Whisper, and Ollama support

**Body:**

> Igris is an Apache-2.0 voice assistant for Windows 10/11. Wake word, speech-to-text, Voice ID, local vision and knowledge-base indexing run on your PC; the server and HUD only bind 127.0.0.1. You can run it fully local with Ollama (the installer can fetch Ollama + qwen3.5:2b) or plug in your own cloud API keys.
>
> Voices: 42 voices across 6 languages — 21 Edge neural voices (online) and 21 local Kokoro voices (offline after first download), previewable in each voice's own language.
>
> It also has a Talon mode that reads the active window via Windows UI Automation and drives mouse/keyboard, but only through Permission Center, the action log and confirmation gates; password fields are refused and Esc twice stops it.
>
> Known limits: v1 is Windows-only, the installer is currently unsigned (SHA-256 in the release notes), Linux/macOS are coming soon, and the experimental Freefall engine/GPU Parakeet STT are future work.
>
> Repo: https://github.com/tonyb760/Igris
> Demo: \[link your 30–60 s clip\]

### r/selfhosted

**Title:** Igris – local-first Windows voice assistant, loopback-only server, Ollama or your own cloud keys

**Body:** Focus on privacy and local control: `127.0.0.1` only, local wake word/STT/Voice ID/vision, data stored under `~/.igris` and `Documents\Knowledge Base`, redaction before cloud calls, uninstall preserves user data. Mention the Windows-only limit and unsigned installer. Post in the subreddit's self-promotion thread/day if required.

### r/coolgithubprojects / r/SideProject / r/opensource

**Title:** Igris – open-source local-first voice assistant for Windows with 42 voices and safe PC control

**Body:** Short version of the r/LocalLLaMA post with the hero GIF/screenshot and one clear link to the repo.

### r/Windows11 / r/Windows10

Only if promotion is allowed by the subreddit rules; add real value (what it can do, Windows-specific notes, unsigned installer caveat). Otherwise skip these.

## Product Hunt

- **Tagline:** A local-first AI voice assistant for Windows — offline wake word, 42 voices, and safe PC control.
- **Topics:** Artificial Intelligence, Open Source, Windows, Productivity, Developer Tools.
- **Gallery:** upload `assets/social-preview.png`, real HUD screenshots from `docs/screenshots/`, and your 20–30 s demo clip.
- **Launch timing:** schedule for Tuesday or Wednesday at 12:01am PT, and be present in the comments all day. Never ask for upvotes.
- **First comment:**

> I built Igris because existing desktop assistants either felt cloud-only or too limited for real PC work. Igris runs the voice loop locally (wake word, local Whisper STT, Voice ID) and lets you choose the brain: local Ollama or any of 15 cloud providers you already pay for.
>
> v1.0.4 is Windows 10/11 only, the installer is unsigned for now (SHA-256 published in the release notes), Linux/macOS are coming soon, and the experimental Freefall engine isn't in this build yet.
>
> Free and open source under Apache-2.0. Feedback, bug reports, and feature requests are very welcome.

## X / Bluesky short posts

**Post 1:**

> I built Igris — a free, local-first JARVIS-style voice assistant for Windows 10/11.
>
> Offline wake word + local Whisper STT
> 42 voices across 6 languages
> Ollama or your own cloud keys
> Safe Talon PC control with confirmation gates
>
> Apache-2.0. Windows only for now. 👇
> https://github.com/tonyb760/Igris

**Post 2 (voices):**

> Igris speaks English, French, Spanish, Italian, German and Hindi — 42 voices, with previews in each voice's own language. 21 Kokoro voices run offline locally after download; 21 Edge voices stream online. Change packs anytime in Settings → Voice.
> https://github.com/tonyb760/Igris

**Post 3 (Talon mode):**

> "Igris, talon mode. Open Calculator and add 12 and 30."
>
> Talon mode reads the active window with Windows UI Automation and moves the real mouse/keyboard — with Permission Center, confirmation gates, refused password fields, and Esc-twice stop.
> https://github.com/tonyb760/Igris

**Thread opener:** Post 1, then reply with Post 3 (with a screen-recorded clip), then Post 2 (with a voice-preview clip). Pin the thread to your profile.

## LinkedIn

**Post:**

> I just released Igris v1.0.4, an open-source, local-first AI voice assistant for Windows 10/11.
>
> Igris wakes on the word "Igris" offline, transcribes speech locally, and answers out loud in one of 42 voices across six languages. You choose the AI: a local Ollama model or any of 15 cloud providers whose API key you already have.
>
> It can also operate apps on your PC in "Talon mode" by reading the active window through Windows UI Automation. Every action passes through a per-tool Permission Center, confirmation gates and an action log; password fields are refused, and pressing Esc twice or moving the mouse stops it immediately.
>
> It is Apache-2.0 licensed and free to download. The v1.0.4 installer is unsigned for now — verify the SHA-256 in the release notes — and Linux/macOS support is coming soon.
>
> Repo and download: https://github.com/tonyb760/Igris
>
> Feedback and feature requests are welcome.

## dev.to / Hashnode technical articles

Articles that bring developers and stars should teach something concrete and link the repo at the end (plus in your author bio). Suggested topics:

1. **Why my wake word kept triggering on background media - and how I fixed it** (false-trigger hardening, thresholds, browser mic handling).
2. **Reliable voice switching on Windows: Edge neural TTS, local Kokoro, and language-matched Whisper models** (voice packs, previews in each language, optional `scipy` voice FX with a pure-numpy fallback).
3. **Giving a local AI assistant hands: Windows UI Automation with safety gates** (Permission Center, confirmation gates, Esc-twice stop, password-field refusal).
4. **Local-first by default: a loopback-only 127.0.0.1 architecture with Ollama and cloud providers** (redaction, local data in `~/.igris`, connector boundaries).

Keep posts honest about v1 limits (Windows-only, unsigned installer, experimental Freefall engine).

## Awesome lists and free directories

Submit one entry at a time and follow each list's contribution rules. One-line entry:

> **[Igris](https://github.com/tonyb760/Igris)** – Local-first Windows AI voice assistant with offline wake word, local Whisper STT, 42 Edge/Kokoro voices in 6 languages, Ollama/cloud model choice, and Talon UI-automation PC control with permission gates. Apache-2.0.

Places worth checking for eligibility:

- GitHub awesome lists: `awesome-llm-apps`, `awesome-voice-assistants` / `awesome-ai-assistants`, `awesome-windows`, `awesome-selfhosted` (check Windows eligibility), `awesome-local-llms`, `awesome-tauri`.
- Free directories: **AlternativeTo**, **LibHunt**, **Console.dev**, **Indie Hackers showcase**, **Peerlist**, **MicroLaunch**, **Uneed**, **Fazier**.

## Discord and communities

Post only in `#showcase` / `#self-promo` / weekly feedback channels, and follow each server's rules. Good fits: Ollama, local-LLM, Python, Tauri, Windows developer servers. Never DM people unsolicited.

## 3 short video storyboards (20–30 s each)

Record with OBS Studio or Xbox Game Bar; cut with CapCut or DaVinci Resolve. Keep the same 3 clips for YouTube Shorts, TikTok, Reels, X and Bluesky, and link the repo in your bio/pinned comment.

**Clip 1 - Hook (wake word + spoken answer):**

1. 0–3 s: say **"Igris, what's on my plate?"** → orb ripples → spoken answer, tasks visible.
2. Overlay text: *"Free local-first voice assistant for Windows."*
3. End card: Igris logo + `github.com/tonyb760/Igris`.

**Clip 2 - Talon mode:**

1. 0–3 s: *"Igris, talon mode. Open Calculator and add 12 and 30."*
2. Show the **TALON** pill, Aurora cursor moving and clicking, the result in Calculator.
3. Overlay text: *"Permission Center · confirmation gates · Esc twice to stop."*

**Clip 3 - Voices and languages:**

1. Open **Settings → Voice**, preview one English Edge voice and one local Kokoro voice.
2. Switch language/voice to French or Spanish and hit **Preview voice** → sample speaks in that language.
3. Overlay text: *"42 voices · 6 languages · online or offline."*

## Shareable one-liners / README blurb

> **Igris** — Talk to your PC. It answers. It remembers. It gets things done. A free, open-source, local-first AI voice assistant for Windows 10/11 with an offline "Igris" wake word, local Whisper speech-to-text, 42 voices in 6 languages, Ollama or bring-your-own cloud models, and Talon mode PC control behind permission and confirmation gates.

> **Igris v1.0.4** — Windows 10/11 · Apache-2.0 · `IgrisSetup.exe` (unsigned; verify SHA-256 in release notes) · Linux & macOS coming soon.

## Guardrails

- **No buying stars, bots, vote rings or coordinated upvotes.** It violates GitHub/Reddit/HN/Product Hunt rules and can get the repo flagged. Earn stars by showing the product working and being helpful.
- **Disclose you are the author** anywhere self-promotion is allowed.
- **No spam:** don't paste the same ad across subreddits in one day, and never DM strangers.
- **Stay accurate:** Windows-only v1, unsigned installer, Linux/macOS coming soon, Freefall/Parakeet are future work. Don't promise dates - the [roadmap](../ROADMAP.md) lists possibilities without timelines.
- **Protect users:** never ask anyone to disable SmartScreen or antivirus; point them to the published SHA-256 and source install instead.
