import pytest

from igris.server import subagents


@pytest.mark.parametrize(
    ("task", "kind", "expected"),
    [
        (
            "Summarize my knowledge-base note on local AI deployment",
            "research",
            "knowledge",
        ),
        (
            "Draft a fictional pilot checklist using showcase artifacts",
            "artifacts",
            "general",
        ),
        ("Search the web for the latest AI research", "auto", "research"),
        ("List my saved artifacts", "auto", "artifacts"),
        ("Summarize my tasks", "auto", "tasks"),
        ("Give me a morning briefing", "auto", "briefing"),
        ("Draft a plan without reading my notes", "auto", "general"),
        ("Search the web for AI", "research", "research"),
    ],
)
def test_routing(task, kind, expected):
    assert subagents._detect_kind(task, kind) == expected


def test_knowledge_worker_uses_local_passages(monkeypatch):
    from igris.server import permissions, second_brain

    monkeypatch.setattr(permissions, "policy", lambda name: "allow")
    calls = []
    monkeypatch.setattr(
        second_brain,
        "search",
        lambda query, limit: [
            {
                "title": "Pilot",
                "path": "pilot.md",
                "line": 3,
                "snippet": "Use a local model.",
            }
        ],
    )
    monkeypatch.setattr(
        subagents, "_web_search", lambda task: pytest.fail("Unexpected web search")
    )
    monkeypatch.setattr(
        subagents,
        "_ask_model",
        lambda messages, **kw: (
            calls.append(messages) or "Use a local model [Pilot, pilot.md, line 3]."
        ),
    )
    result = subagents._work(
        subagents._detect_kind("Summarize my knowledge-base note", "research"),
        "Summarize my knowledge-base note",
    )
    assert "pilot.md" in result
    assert "Use a local model" in calls[0][1]["content"]


def test_checklist_worker_generates_requested_content(monkeypatch):
    from igris.server import deep_research

    monkeypatch.setattr(
        deep_research, "run", lambda *args: pytest.fail("Unexpected artifact lookup")
    )
    monkeypatch.setattr(
        subagents,
        "_ask_model",
        lambda messages, **kw: "1. Validate latency\n2. Review permissions",
    )
    task = "Draft a fictional pilot checklist using showcase artifacts"
    assert "Validate latency" in subagents._work(
        subagents._detect_kind(task, "artifacts"), task
    )


@pytest.mark.parametrize("policy", ["ask", "deny"])
def test_knowledge_worker_respects_permission(monkeypatch, policy):
    from igris.server import permissions, second_brain

    monkeypatch.setattr(permissions, "policy", lambda name: policy)
    monkeypatch.setattr(
        second_brain,
        "search",
        lambda *a, **k: pytest.fail("Search bypassed permission"),
    )
    assert "requires permission" in subagents._work("knowledge", "Summarize my notes")
