"""Workflow engine — DAG-based multi-agent pipelines."""

from igris.workflow.builder import WorkflowBuilder
from igris.workflow.engine import WorkflowEngine
from igris.workflow.graph import WorkflowGraph
from igris.workflow.loader import load_workflow
from igris.workflow.types import (
    WorkflowEdge,
    WorkflowNode,
    WorkflowResult,
    WorkflowStepResult,
)

__all__ = [
    "WorkflowBuilder",
    "WorkflowEdge",
    "WorkflowEngine",
    "WorkflowGraph",
    "WorkflowNode",
    "WorkflowResult",
    "WorkflowStepResult",
    "load_workflow",
]
