"""Skill system — reusable multi-tool compositions."""

from igris.skills.dependency import (
    DependencyCycleError,
    DepthExceededError,
    build_dependency_graph,
    compute_capability_union,
    validate_dependencies,
)
from igris.skills.executor import SkillExecutor, SkillResult
from igris.skills.importer import ImportResult, SkillImporter
from igris.skills.loader import (
    discover_skills,
    load_skill,
    load_skill_directory,
    load_skill_markdown,
)
from igris.skills.manager import SkillManager
from igris.skills.parser import SkillParseError, SkillParser
from igris.skills.tool_adapter import SkillTool
from igris.skills.tool_translator import TOOL_TRANSLATION, ToolTranslator
from igris.skills.types import SkillManifest, SkillStep

__all__ = [
    "DependencyCycleError",
    "DepthExceededError",
    "ImportResult",
    "SkillExecutor",
    "SkillImporter",
    "SkillManager",
    "SkillManifest",
    "SkillParseError",
    "SkillParser",
    "SkillResult",
    "SkillStep",
    "SkillTool",
    "TOOL_TRANSLATION",
    "ToolTranslator",
    "build_dependency_graph",
    "compute_capability_union",
    "discover_skills",
    "load_skill",
    "load_skill_directory",
    "load_skill_markdown",
    "validate_dependencies",
]
