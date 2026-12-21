---
title: Telemetry & Analytics
description: External analytics are disabled in Igris
---

# Telemetry and analytics

**Igris permanently disables external usage analytics in this build.** No PostHog events, leaderboard submissions, or update pings are sent by the app. The analytics choke point (`is_analytics_enabled()` in `src/igris/analytics/identity.py`) always returns `False`, regardless of configuration or stored consent.

- **No chat content or usage events leave your PC for analytics.**
- **Secrets are redacted** from tool results before anything is sent to a cloud model you configured.
- **Local performance telemetry and traces** (latency, tokens, cost estimates, and optional local energy metrics) are stored in SQLite under `~/.igris` for the app's dashboard and learning features. They stay on your machine. See [Telemetry & Traces](user-guide/telemetry.md) for the local framework API.

The upstream installer analytics flags and PostHog/leaderboard settings described in older framework docs do not apply to Igris v1.
