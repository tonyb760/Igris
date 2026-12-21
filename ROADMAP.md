# Igris Roadmap

These are possibilities for where Igris could go next — not commitments, promises, or deadlines. Nothing here is scheduled; priorities may change based on user feedback, testing, and maintainer capacity. For the underlying framework workstreams, see [docs/development/roadmap.md](docs/development/roadmap.md).

## Speech and voice

- Add an optional, opt-in **NVIDIA Parakeet** speech-to-text backend for users who want the best English accuracy and lowest latency: evaluate GPU inference and a lightweight CPU path via `onnx-asr` + `onnxruntime` (avoiding heavy NeMo/CUDA dependencies), keeping faster-whisper as the cross-hardware default with automatic fallback.
- Allow GPU-accelerated faster-whisper on supported CUDA machines while retaining CPU/int8 fallback.
- Explore Kokoro-82M ONNX as an additional local CPU voice option.
- Evaluate a dedicated lightweight offline wake-word engine instead of using a small Whisper model to confirm wake-word bursts.
- Improve multilingual transcription, automatic language detection, and streaming partial transcripts.
- Expand Voice ID and family/guest profiles, and improve microphone selection and background-noise handling.
- Improve Meeting Copilot: richer system-audio capture, speaker separation, live translation language coverage, and summary/action-item quality.
- Add more local and neural voice options with lower latency and better offline fallback.

## Talon and desktop automation

- Build an optional, experimental **Freefall engine behind Talon** on Windows: dry-run first, then target-bound UI Automation Background mode with target-only masked capture, element-only actions, and default-deny confirmations. Keep native Talon as the default and fallback.
- Add an optional **UIA-first + local-vision click grounding** fallback for controls that UI Automation cannot identify: opt-in, local-only, using a license-compatible vision model, with no screenshot upload unless the user explicitly chooses a cloud model.
- Add cached, zero-LLM **Experience Replay** for reviewed Teachable Routines and workflows.
- Explore companion-style floating note cards, richer cursor feedback, and on-screen progress/status surfaces.
- Improve handling of foreground-focus restrictions, elevated windows, multi-monitor layouts, and DPI scaling.
- Harden UI Automation element matching and stale-element recovery across more Windows apps and webviews.
- Improve browser automation reliability and make Teachable Routines easier to review, edit, import, and share safely.
- Explore richer confirmation UX for risky desktop actions, with clearer previews of what will happen.

## Windows app and installer

- Add trusted code signing for the installer when a suitable certificate or signing service is available (the SignPath policy and signing workflow are already prepared).
- Improve update notifications and guided upgrades for installer copies, alongside the existing source-install update tools.
- Continue refining the Windows installer: faster upgrades, cleaner prerequisite handling, optional offline install, and smaller installer size.
- Add a portable mode and backup/restore helpers for local Igris data and settings.
- Improve the HUD and orb experience: multi-monitor behavior, layout/theming polish, keyboard navigation, high-contrast and screen-reader accessibility.
- Add richer diagnostics for first-run setup and a built-in repair/reset tool that preserves user data.

## Linux and macOS

- Resume the Linux/X11 port from the preserved Linux backup branch: AT-SPI element-only Background mode, tray/orb/wake-word integration, and honest platform documentation.
- Investigate Linux packaging formats (deb, rpm, AppImage) and Wayland compatibility, including portals for screen/audio capture and desktop automation constraints.
- Investigate a macOS port: menu-bar app, accessibility permissions, local speech stack, and packaging/signing/notarization choices.
- Keep the platform support matrix accurate and avoid advertising platforms until they are actually tested.

## Privacy, safety, and security

- Add reproducible release builds, checksums, and optional SBOM artifacts for releases.
- Strengthen Permission Center and confirmation flows with clearer policy summaries, per-app scopes, and audit-log export/retention controls.
- Expand secret redaction and boundary checks as new tools, connectors, and model providers are added.
- Add stronger sandboxing for coding and terminal tools, and clearer data-flow indicators before anything leaves the PC.
- Keep dependency alerts, secret scanning, push protection, and branch checks healthy, and consider periodic independent security reviews.
- Explore safer handling for MCP servers and third-party connectors, including capability declarations and warning surfaces.

## Models, framework, and performance

- Improve local model management: hardware detection, recommended models by GPU/RAM, download/resume/checksum UX, and easy switching between local and cloud models.
- Explore task-aware routing (fast local model for simple commands, stronger model for complex work) with transparent cost/latency controls.
- Add more built-in provider presets and improve compatibility with custom OpenAI-compatible endpoints.
- Improve local vision/screen understanding, embeddings, hybrid memory search, and Knowledge Base indexing speed.
- Grow the skills and plugin ecosystem with a clearer registry, sample skills, and safe install/update workflows.
- Improve offline capabilities so more core actions work without network access.

## Assistant workflows

- Deepen Mission Control and Proactive Autopilot: richer schedules, smarter digests, recurring workflows, and clearer notification controls.
- Expand connector support and make Google Workspace, GitHub, RSS, and MCP setup flows easier to configure and revoke.
- Improve Deep Research citations, comparison tables, export formats, and long-running job status.
- Improve the Voice Coding Cockpit: better repo discovery, diff review, test selection, and safer apply/discard workflows.
- Explore optional companion experiences (mobile/phone link improvements, richer Telegram interactions) while keeping the PC authoritative and local-first.
- Add localization and internationalization for the HUD, voice prompts, and documentation.

## Developer experience, quality, and community

- Reduce the full Windows test baseline to a clean, meaningful suite and document which suites are platform-specific.
- Add more frontend tests, end-to-end HUD checks, and broader Windows coverage.
- Improve installer/workflow automation: release checks, artifact verification, and preview/beta channels without disrupting stable users.
- Build a focused documentation site with clear Windows user guides, troubleshooting, and a curated archive of framework reference docs.
- Make contributing easier: good-first-issue lists, setup scripts, architecture notes, and sample configuration recipes.
- Grow a community showcase for routines, prompts, configurations, and real-world workflows.
- Enable GitHub Discussions for questions, showcase entries, and early feature feedback.

## Possible future integrations and experiments

- Optional local model packs for specific tasks (coding help, meeting notes, research summaries).
- Local-only analytics and usage insights that stay on the PC.
- A dedicated offline documentation reader inside the app.
- A sandboxed routine recorder that can generate editable workflow steps from a demonstration.
- Experimental desktop/search integrations that clearly declare their permissions and can be removed cleanly.
- Evaluate emerging local computer-use agents (such as Echo/Freefall-style prototypes) as references or optional integrations only after license and security review.
