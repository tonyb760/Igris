"""Learning primitive -- router policies, reward functions, learning."""

from __future__ import annotations

from igris.learning._stubs import (
    QueryAnalyzer,
    RewardFunction,
    RouterPolicy,
    RoutingContext,
)
from igris.learning.agents.agent_evolver import AgentConfigEvolver
from igris.learning.learning_orchestrator import LearningOrchestrator
from igris.learning.optimize.llm_optimizer import LLMOptimizer
from igris.learning.optimize.optimizer import OptimizationEngine
from igris.learning.optimize.store import OptimizationStore
from igris.learning.routing.complexity import (
    ComplexityQueryAnalyzer,
    score_complexity,
)
from igris.learning.routing.heuristic_reward import HeuristicRewardFunction
from igris.learning.routing.router import (
    HeuristicRouter,
    build_routing_context,
)
from igris.learning.training.data import TrainingDataMiner
from igris.learning.training.lora import HAS_TORCH, LoRATrainer, LoRATrainingConfig


def ensure_registered() -> None:
    """Ensure all learning policies are registered in RouterPolicyRegistry."""
    from igris.learning.routing.heuristic_policy import (
        ensure_registered as _reg_heuristic,
    )

    _reg_heuristic()

    from igris.learning.routing.learned_router import (
        ensure_registered as _reg_learned,
    )

    _reg_learned()

    # Intelligence training (optional deps)
    try:
        import igris.learning.intelligence  # noqa: F401
    except ImportError:
        pass

    # Orchestrator-specific training (optional deps)
    try:
        import igris.learning.intelligence.orchestrator  # noqa: F401
    except ImportError:
        pass

    # Agent optimizers (optional deps)
    try:
        import igris.learning.agents.dspy_optimizer  # noqa: F401
    except ImportError:
        pass
    try:
        import igris.learning.agents.gepa_optimizer  # noqa: F401
    except ImportError:
        pass
    try:
        import igris.learning.agents.ace_optimizer  # noqa: F401
    except ImportError:
        pass


__all__ = [
    "AgentConfigEvolver",
    "ComplexityQueryAnalyzer",
    "HAS_TORCH",
    "HeuristicRewardFunction",
    "HeuristicRouter",
    "LLMOptimizer",
    "LearningOrchestrator",
    "LoRATrainer",
    "LoRATrainingConfig",
    "OptimizationEngine",
    "OptimizationStore",
    "QueryAnalyzer",
    "RewardFunction",
    "RouterPolicy",
    "RoutingContext",
    "TrainingDataMiner",
    "build_routing_context",
    "ensure_registered",
    "score_complexity",
]
