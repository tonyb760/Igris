"""Bundle dataclasses that group cohesive subsystems of IgrisSystem."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from igris.agents._stubs import BaseAgent
    from igris.agents.executor import AgentExecutor
    from igris.agents.manager import AgentManager
    from igris.agents.scheduler import AgentScheduler
    from igris.scheduler.scheduler import TaskScheduler
    from igris.scheduler.store import SchedulerStore
    from igris.security.audit import AuditLogger
    from igris.security.boundary import BoundaryGuard
    from igris.security.capabilities import CapabilityPolicy
    from igris.telemetry.gpu_monitor import GpuMonitor
    from igris.telemetry.store import TelemetryStore
    from igris.traces.collector import TraceCollector
    from igris.traces.store import TraceStore


@dataclass
class SecurityContext:
    """Security policy, audit, and boundary enforcement."""

    capability_policy: Optional[CapabilityPolicy] = None
    audit_logger: Optional[AuditLogger] = None
    boundary_guard: Optional[BoundaryGuard] = None
    rate_limiter: Optional[Any] = None


@dataclass
class Observability:
    """Telemetry, traces, and hardware monitoring."""

    telemetry_store: Optional[TelemetryStore] = None
    trace_store: Optional[TraceStore] = None
    trace_collector: Optional[TraceCollector] = None
    gpu_monitor: Optional[GpuMonitor] = None


@dataclass
class AgentRuntime:
    """Active agent and agent lifecycle managers."""

    agent: Optional[BaseAgent] = None
    agent_name: str = ""
    manager: Optional[AgentManager] = None
    scheduler: Optional[AgentScheduler] = None
    executor: Optional[AgentExecutor] = None


@dataclass
class Scheduling:
    """Task scheduler and its persistent store."""

    store: Optional[SchedulerStore] = None
    runner: Optional[TaskScheduler] = None
