"""Skill source resolvers — Hermes, OpenClaw, generic GitHub."""

from igris.skills.sources.base import ResolvedSkill, SourceResolver
from igris.skills.sources.github import GitHubResolver
from igris.skills.sources.hermes import HERMES_REPO_URL, HermesResolver
from igris.skills.sources.openclaw import OPENCLAW_REPO_URL, OpenClawResolver

__all__ = [
    "GitHubResolver",
    "HERMES_REPO_URL",
    "HermesResolver",
    "OPENCLAW_REPO_URL",
    "OpenClawResolver",
    "ResolvedSkill",
    "SourceResolver",
]
