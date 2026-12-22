---
title: PC Voice Assistant & Agent Setup
description: Official non-interactive setup path for the Igris PC voice assistant and HUD
search:
  boost: 3
---

# PC Voice Assistant & Agent-Driven Setup

!!! note "Igris v1"
    The supported Igris v1 setup on Windows is `IgrisSetup.exe` or `scripts\install\Install-Igris.ps1` (see [Installation](installation.md)). The developer steps below cover the underlying framework and may mention legacy optional routing (for example OmniRoute) that the v1 installer does not require.

This guide provides the official, self-contained setup path for running Igris's PC voice assistant (desktop orb, wake word, speech-to-text, text-to-speech, and HUD). Every step uses non-interactive commands so both developers and automated setup agents can execute them directly from this repository without relying on third-party setup guides.

---

## Prerequisites

| Component | Requirement | Notes |
|---|---|---|
| OS | Windows 10/11 | Supported v1 platform (Linux and macOS are coming soon) |
| Python | 3.11 – 3.13 | Python 3.14 is unsupported (`requires-python = ">=3.11,<3.14"`) |
| `uv` | Latest | Python package and virtual-environment manager |
| Node.js | 22.22+ (24+ recommended), npm 11.19+ | Required for the HUD frontend (and optional OmniRoute); the Windows installer bundles the HUD and does not require Node.js |
| Ollama | Latest (optional if using cloud) | Local fallback model and local screen-reading vision model |
| Rust toolchain | Stable (optional) | Required only when adding `--group desktop-native` |

---

## 1. Clone the repository

```bash
git clone https://github.com/tonyb760/Igris.git
cd Igris
```

---

## 2. Install Python and frontend dependencies

Install the voice assistant, desktop server, and browser extras using the committed lockfile:

```bash
uv sync --locked --extra desktop --extra voice --extra igris-desktop --extra browser
```

If Rust (and MSVC Build Tools on Windows) is installed and you want the native Rust extension (`igris_rust`):

```bash
uv sync --locked --extra desktop --extra voice --extra igris-desktop --extra browser --group desktop-native
```

Install the HUD frontend dependencies:

```bash
cd frontend
npm ci
cd ..
```

---

## 3. Configure local inference (Ollama)

Start Ollama and pull the default local fallback model:

```bash
ollama pull qwen3.5:2b
```

Initialize Igris configuration non-interactively (no prompts, no telemetry opt-in):

```bash
uv run igris init --engine ollama --no-download --no-analytics --force
```

---

## 4. Optional: configure OmniRoute free cloud routing

If you want faster cloud responses with automatic local Ollama fallback:

1. Install OmniRoute and bind it to loopback only (`127.0.0.1:20128`):

   ```bash
   npm install -g omniroute
   OMNIROUTE_SERVER_HOST=127.0.0.1 omniroute --no-open
   ```

2. Open `http://127.0.0.1:20128`, add your NVIDIA (`nvapi-...`) and/or OpenRouter (`sk-or-...`) keys, and create a combo named `igris-free`.
3. Create `~/.igris/cloud-keys.env` (Windows: `%USERPROFILE%\.igris\cloud-keys.env`) outside the repository:

   ```ini
   NVIDIA_API_KEY=nvapi-xxxxxxxx
   OPENROUTER_API_KEY=sk-or-xxxxxxxx
   OMNIROUTE_LOCAL_FALLBACK=qwen3.5:2b
   ```

4. Set `default_model = "igris-free"` under `[intelligence]` in `~/.igris/config.toml`.

---

## 5. Verify installation

Run the diagnostic check:

```bash
uv run igris doctor
```

Start the API server on loopback and check its health endpoint:

```bash
uv run igris serve --host 127.0.0.1 --port 8000
```

In another shell:

```bash
curl -fsS http://127.0.0.1:8000/health
```

---

## 6. Launch the voice assistant

- **Windows desktop orb + tray + HUD**:

  ```powershell
  .venv\Scripts\pythonw.exe -m igris.igris_desktop --open
  ```

  Or double-click `Start Igris.cmd` in the repository root.

- **Framework API server + browser HUD**:

  ```bash
  uv run igris gui
  ```

  Then open `http://localhost:5173/igris`.

Voice packs (**English - recommended** ticked by default; extra English, French, Spanish, Italian, German and Hindi optional), **Language you speak**, and **Desktop speech recognition** accuracy are configured in **Settings → Voice** or during the Windows installer's **Voices** page; see the [README Voices section](https://github.com/tonyb760/Igris#voices).

---

## Security defaults

- **Loopback-only binding**: Igris binds `127.0.0.1` by default and refuses non-loopback binds without `IGRIS_SERVER_API_KEY`.
- **Confirmation gates**: Destructive PC actions, outbound email sends, and risky browser clicks require explicit user confirmation before execution.
- **Secret redaction**: API keys, tokens, and credentials are redacted before tool output reaches a cloud model or action log.
- **Non-interactive Windows install**: run `scripts\install\Install-Igris.ps1` non-interactively (see `-DryRun`, `-Provider`, `-Model`, or `-ConfigureBrainOnly`). The legacy `deploy/windows/install.ps1` service helper is upstream framework tooling, not part of the Igris v1 installer.
