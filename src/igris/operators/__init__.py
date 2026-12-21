"""Operators — persistent, scheduled autonomous agents."""

from igris.operators.loader import load_operator
from igris.operators.manager import OperatorManager
from igris.operators.types import OperatorManifest

__all__ = ["OperatorManifest", "OperatorManager", "load_operator"]
