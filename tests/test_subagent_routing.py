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


def test_helper_model_has_room_for_a_complete_response(monkeypatch):
    from igris.server import igris_brain

    calls = []
    monkeypatch.setattr(
        igris_brain,
        "_chat_text",
        lambda messages, **kwargs: calls.append(kwargs) or "Complete answer.",
    )
    assert subagents._ask_model([{"role": "user", "content": "Draft a checklist"}])
    assert calls[0]["max_tokens"] >= 1200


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


@pytest.fixture
def approval_helpers(tmp_path, monkeypatch):
    import threading

    from igris import owner_lock
    from igris.server import assistant_tools, igris_brain, permissions, second_brain

    monkeypatch.setenv("IGRIS_HOME", str(tmp_path))
    monkeypatch.setattr(subagents, "_READY", False)
    monkeypatch.setattr(subagents, "_NOTIFIED", set())
    monkeypatch.setattr(igris_brain, "_DRAFTS", {})
    monkeypatch.setattr(igris_brain, "_ACTIVE_PROFILE", {})
    monkeypatch.setattr(igris_brain, "log_action", lambda *a: None)
    monkeypatch.setattr(owner_lock, "allowed", lambda name: True)
    monkeypatch.setattr(assistant_tools, "is_own_echo", lambda text: False)
    monkeypatch.setattr(subagents, "_notify", lambda text: None)
    monkeypatch.setattr(igris_brain, "_modules", lambda: (subagents,))
    searched = []
    lock = threading.Lock()

    def search(query, limit):
        with lock:
            searched.append(query)
        return [
            {"title": "Synthetic", "path": "demo.md", "line": 1, "snippet": "fictional"}
        ]

    monkeypatch.setattr(second_brain, "search", search)
    monkeypatch.setattr(subagents, "_ask_model", lambda *a: "Synthetic answer.")
    permissions.set_policy("second_brain_search", "ask")
    return igris_brain, permissions, searched


def _wait_helpers(count):
    import time

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        jobs = subagents.list_jobs()
        if len(jobs) == count and all(not j["running"] for j in jobs):
            # Wait for the completion callback, which also uses the isolated DB.
            if all(j["batch"] in subagents._NOTIFIED for j in jobs):
                return jobs
        time.sleep(0.01)
    pytest.fail("Helpers did not finish")


def test_ask_exact_batch_once_and_concurrent_unrelated_helpers(approval_helpers):
    brain, permissions, searched = approval_helpers
    tasks = ["Summarize my Knowledge Base note A", "Summarize my local notes B"]
    question = brain._run_tool_raw("owner", "spawn_subagents", {"tasks": tasks})
    assert all(task in question for task in tasks)
    assert not searched and not subagents.list_jobs()
    unrelated = "Summarize my Knowledge Base note C"
    # The non-conversational API has no consent context, even during approval.
    subagents.spawn([unrelated])
    text, pending = brain.reply("owner", [{"role": "user", "content": "yes"}])
    assert "Started 2 helpers" in text and not pending
    jobs = _wait_helpers(3)
    assert sorted(searched) == sorted(tasks)
    assert any("policy: ask" in j["result"] for j in jobs if j["task"] == unrelated)
    assert permissions.policy("second_brain_search") == "ask"
    assert "Permission Center" in brain._run_tool_raw(
        "owner", "spawn_subagents", {"tasks": [unrelated]}
    )
    assert sorted(searched) == sorted(tasks)


@pytest.mark.parametrize("decision", ["no", "cancel", "expired", "deny"])
def test_pending_knowledge_batch_never_searches_without_valid_approval(
    approval_helpers, decision
):
    brain, permissions, searched = approval_helpers
    brain._run_tool_raw(
        "owner", "spawn_subagents", {"tasks": ["Summarize my Knowledge Base"]}
    )
    if decision == "expired":
        brain._DRAFTS["owner"]["ts"] -= brain.PENDING_SECONDS + 1
    if decision == "deny":
        permissions.set_policy("second_brain_search", "deny")
    reply, pending = brain.reply(
        "owner",
        [
            {
                "role": "user",
                "content": "yes" if decision in ("expired", "deny") else decision,
            }
        ],
    )
    assert not pending
    if decision == "deny":
        assert "policy: deny" in _wait_helpers(1)[0]["result"]
    else:
        assert not subagents.list_jobs()
    assert not searched
