# systemd Service (Linux)

> **Igris v1 note:** Igris v1 supports Windows 10/11; Linux and macOS are coming soon. This deployment page documents the underlying framework server tooling for advanced/source use, not the Igris v1 desktop support matrix.

Igris includes a systemd unit file for running the API server as a managed background service on Linux. This provides automatic startup on boot, crash recovery, and integration with standard Linux service management tools.

## Prerequisites

Before installing the service, ensure that:

1. Igris is installed in a virtual environment at `/opt/igris/.venv` (or adjust paths accordingly).
2. A dedicated `igris` system user exists (recommended for security).
3. An inference engine (such as Ollama) is running and accessible.

Create the user and installation directory:

```bash
sudo useradd --system --create-home --home-dir /opt/igris igris
sudo -u igris python3 -m venv /opt/igris/.venv
sudo -u igris git clone https://github.com/tonyb760/Igris.git /opt/igris/Igris
cd /opt/igris/Igris && sudo -u igris uv sync --extra server
```

## Installing the Service

The unit binds `0.0.0.0`, so an **API key is required** — and the unit
declares `EnvironmentFile=/etc/igris/env` (no `-` prefix), so it will
**fail to start** until that file exists with a key. Create it first:

```bash
sudo mkdir -p /etc/igris
echo "IGRIS_SERVER_API_KEY=$(igris auth generate-key)" | sudo tee /etc/igris/env
sudo chmod 600 /etc/igris/env
```

Then copy the unit file, reload the daemon, and enable the service:

```bash
sudo cp deploy/systemd/igris.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable igris
sudo systemctl start igris
```

Clients must send `Authorization: Bearer <key>` on `/v1/*` and `/api/*`
requests. (If you instead bind to `127.0.0.1`, the key is optional and you
can drop the `EnvironmentFile` line.)

Verify it is running:

```bash
sudo systemctl status igris
```

## Service File Reference

The provided unit file at `deploy/systemd/igris.service`:

```ini
[Unit]
Description=Igris API Server
After=network.target

[Service]
Type=simple
User=igris
WorkingDirectory=/opt/igris
ExecStart=/opt/igris/.venv/bin/igris serve --host 0.0.0.0 --port 8000
Restart=on-failure
RestartSec=5
Environment=HOME=/opt/igris

[Install]
WantedBy=multi-user.target
```

### `[Unit]` Section

| Directive     | Value              | Description                                                                 |
|---------------|--------------------|-----------------------------------------------------------------------------|
| `Description` | `Igris API Server` | Human-readable name shown in `systemctl status` and logs.              |
| `After`       | `network.target`   | Delays startup until the network stack is available, since the server binds to a network socket and may need to reach a remote engine. |

### `[Service]` Section

| Directive          | Value                                                              | Description                                                                                     |
|--------------------|--------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| `Type`             | `simple`                                                           | The process started by `ExecStart` is the main service process. systemd considers the service started immediately. |
| `User`             | `igris`                                                       | Runs the server as the `igris` user rather than root, limiting the blast radius of any security issue. |
| `WorkingDirectory` | `/opt/igris`                                                  | Sets the working directory for the process. This is where Igris looks for local files and writes data. |
| `ExecStart`        | `/opt/igris/.venv/bin/igris serve --host 0.0.0.0 --port 8000` | The command to start the server. Uses the full path to the `igris` binary inside the virtual environment. |
| `Restart`          | `on-failure`                                                       | Automatically restarts the service if it exits with a non-zero exit code. Does not restart on clean shutdown (`systemctl stop`). |
| `RestartSec`       | `5`                                                                | Waits 5 seconds before attempting a restart, preventing rapid restart loops if the service crashes immediately on startup. |
| `Environment`      | `HOME=/opt/igris`                                             | Sets the `HOME` environment variable so Igris finds its configuration at `~/.igris/config.toml` (resolving to `/opt/igris/.igris/config.toml`). |

### `[Install]` Section

| Directive    | Value               | Description                                                                                 |
|--------------|---------------------|---------------------------------------------------------------------------------------------|
| `WantedBy`   | `multi-user.target` | The service starts when the system reaches multi-user mode (standard boot target for servers). `systemctl enable` creates a symlink under this target. |

## Configuration Options

### Changing the Bind Address and Port

Edit the `ExecStart` line to change the host or port:

```ini
ExecStart=/opt/igris/.venv/bin/igris serve --host 127.0.0.1 --port 9000
```

!!! tip
    Binding to `127.0.0.1` restricts access to localhost only. Use this when running behind a reverse proxy like Nginx or Caddy.

### Setting the Engine and Model

Pass additional flags to `igris serve`:

```ini
ExecStart=/opt/igris/.venv/bin/igris serve --host 0.0.0.0 --port 8000 --engine ollama --model qwen3:8b
```

### Adding Environment Variables

Add multiple `Environment` directives or use `EnvironmentFile` for complex configurations:

```ini
[Service]
Environment=HOME=/opt/igris
Environment=IGRIS_ENGINE_DEFAULT=vllm
Environment=IGRIS_OLLAMA_HOST=http://localhost:11434
```

Or load from a file:

```ini
[Service]
EnvironmentFile=/opt/igris/.env
```

### Changing the User

If you prefer a different service user, update both the `User` directive and the paths:

```ini
[Service]
User=myuser
WorkingDirectory=/home/myuser/igris
ExecStart=/home/myuser/igris/.venv/bin/igris serve --host 0.0.0.0 --port 8000
Environment=HOME=/home/myuser/igris
```

### Using a Configuration File

Ensure the configuration file exists at the path where `HOME` points:

```bash
sudo -u igris mkdir -p /opt/igris/.igris
sudo -u igris cp config.toml /opt/igris/.igris/config.toml
```

The server reads `~/.igris/config.toml` on startup, where `~` resolves from the `HOME` environment variable.

## Viewing Logs

Igris logs are captured by journald. View them with `journalctl`:

```bash
# View all logs for the service
sudo journalctl -u igris

# Follow logs in real time
sudo journalctl -u igris -f

# View logs since the last boot
sudo journalctl -u igris -b

# View logs from the last hour
sudo journalctl -u igris --since "1 hour ago"

# View only error-level messages
sudo journalctl -u igris -p err
```

## Managing the Service

### Start, Stop, and Restart

```bash
# Start the service
sudo systemctl start igris

# Stop the service
sudo systemctl stop igris

# Restart the service (stop + start)
sudo systemctl restart igris

# Reload configuration without full restart (sends SIGHUP)
sudo systemctl reload-or-restart igris
```

### Check Status

```bash
sudo systemctl status igris
```

Example output:

```
● igris.service - Igris API Server
     Loaded: loaded (/etc/systemd/system/igris.service; enabled; preset: enabled)
     Active: active (running) since Fri 2026-02-21 10:00:00 UTC; 2h ago
   Main PID: 12345 (igris)
      Tasks: 4 (limit: 4915)
     Memory: 256.0M
        CPU: 1min 23s
     CGroup: /system.slice/igris.service
             └─12345 /opt/igris/.venv/bin/python /opt/igris/.venv/bin/igris serve --host 0.0.0.0 --port 8000
```

### Enable and Disable on Boot

```bash
# Enable automatic start on boot
sudo systemctl enable igris

# Disable automatic start on boot
sudo systemctl disable igris
```

### Apply Changes After Editing the Unit File

After modifying `/etc/systemd/system/igris.service`, reload the systemd daemon and restart the service:

```bash
sudo systemctl daemon-reload
sudo systemctl restart igris
```

## Running Alongside Ollama

If Ollama is also managed via systemd, you can add an ordering dependency so the Igris service waits for Ollama to start:

```ini
[Unit]
Description=Igris API Server
After=network.target ollama.service
Requires=ollama.service
```

| Directive  | Description                                                              |
|------------|--------------------------------------------------------------------------|
| `After`    | Ensures Igris starts after Ollama.                                  |
| `Requires` | If Ollama fails to start, Igris will not start either.              |

!!! note
    Use `Wants` instead of `Requires` if you want Igris to start even when Ollama is unavailable (for example, if you plan to start Ollama manually later).
