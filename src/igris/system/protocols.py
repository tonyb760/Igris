"""Structural protocols for substituting fakes in place of IgrisSystem."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, List, Optional, Protocol

if TYPE_CHECKING:
    from igris.core.config import IgrisConfig
    from igris.core.events import EventBus
    from igris.engine._stubs import InferenceEngine
    from igris.security.capabilities import CapabilityPolicy
    from igris.sessions.session import SessionStore
    from igris.tools._stubs import BaseTool
    from igris.tools.storage._stubs import MemoryBackend
    from igris.traces.collector import TraceCollector
    from igris.traces.store import TraceStore


class OrchestratorDeps(Protocol):
    """Minimum surface of IgrisSystem that QueryOrchestrator depends on.

    Tests can satisfy this with a lightweight class — no need to construct
    the full IgrisSystem dataclass or materialize every subsystem.
    """

    config: IgrisConfig
    bus: EventBus
    engine: InferenceEngine
    engine_key: str
    model: str
    agent_name: str
    tools: List[BaseTool]
    memory_backend: Optional[MemoryBackend]
    capability_policy: Optional[CapabilityPolicy]
    rate_limiter: Optional[Any]
    session_store: Optional[SessionStore]
    trace_store: Optional[TraceStore]
    trace_collector: Optional[TraceCollector]  # written by _run_agent

    # Optional attribute (getattr with default) — declared for type clarity.
    _skill_few_shot_examples: Any
