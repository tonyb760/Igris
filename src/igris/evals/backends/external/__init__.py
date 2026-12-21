"""External-framework subprocess backends (Hermes Agent, OpenClaw)."""

from igris.evals.backends.external.hermes_agent import HermesBackend
from igris.evals.backends.external.openclaw import OpenClawBackend

__all__ = ["HermesBackend", "OpenClawBackend"]
