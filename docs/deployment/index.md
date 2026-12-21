---
title: Deployment
description: Framework server deployment reference
---

# Deployment

> **Igris v1 note:** Igris v1 supports Windows 10/11 for the desktop app. Linux and macOS are coming soon. The deployment guides below belong to the underlying framework/server CLI and are for advanced or source deployments; they are not part of the Igris v1 desktop support matrix.

## API Server

Run the framework's OpenAI-compatible HTTP server via `igris serve` (loopback by default).

[:octicons-arrow-right-24: API server guide](api-server.md)

## Docker

Framework server containers with CPU and GPU (NVIDIA CUDA, AMD ROCm) variants. The container binds `0.0.0.0`, so an API key is required.

[:octicons-arrow-right-24: Docker deployment](docker.md)

## systemd (Linux)

Upstream framework service guide for Linux servers (Linux support is coming soon to Igris).

[:octicons-arrow-right-24: systemd setup](systemd.md)

## launchd (macOS)

Upstream framework service guide for macOS (macOS support is coming soon to Igris).

[:octicons-arrow-right-24: launchd setup](launchd.md)

## Render

Blueprint for running the framework API server on Render.

[:octicons-arrow-right-24: Render deployment](render.md)
