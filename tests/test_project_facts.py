"""Synthetic, local-only coverage for project memory and temporary HUD requests."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from igris import owner_lock
from igris.server import assistant_tools, igris_brain, igris_safety, permissions


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(igris_safety, "DB_PATH", tmp_path / "demo.db")
    monkeypatch.setattr(owner_lock, "KEY", tmp_path / "owner.key")
    monkeypatch.setattr(permissions, "policy", lambda _: "allow")
    app = FastAPI()
    app.include_router(igris_brain.igris_router)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


def call(client, **kwargs):
    return client.post("/v1/igris/project-facts", json={"project": "Aurora", **kwargs})


def test_legacy_upgrade_and_downgrade(client):
    with igris_safety.db() as con:
        con.execute("INSERT INTO memory VALUES (1,'Legacy',1)")
        con.execute("INSERT INTO kv VALUES ('city','Demo')")
    assert call(client).json() == []
    result = call(client, action="save", fact="Blue").json()
    assert call(client).json() == result
    assert call(client, project="Nova").json() == []
    assert assistant_tools.memory_facts() == ["Legacy"]
    assert assistant_tools._kv("city") == "Demo"
    ident = result[0]["id"]
    assert call(client, action="forget", project="Nova", ident=ident).status_code == 400
    assert (
        call(client, action="save", ident=ident, fact="Green", days=0).json()[0][
            "expires"
        ]
        == 0
    )
    assert call(client).json()[0]["fact"] == "Green"
    assert call(client, action="forget", ident=ident).json() == []
    assert call(client).json() == []
    assert assistant_tools.memory_facts() == ["Legacy"]


def test_expiry(client, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(assistant_tools, "time", SimpleNamespace(time=lambda: 100))
    assert (
        call(client, action="save", fact="Blue", days=7).json()[0]["expires"] == 604900
    )
    monkeypatch.setattr(assistant_tools, "time", SimpleNamespace(time=lambda: 604900))
    assert call(client).json() == []
    with igris_safety.db() as con:
        assert not con.execute("SELECT k FROM kv").fetchall()


@pytest.mark.parametrize(
    "case",
    [
        {"fact": "password: sample123"},
        {"project": "PIN is 1234"},
        {"days": -1},
        {"fact": " "},
        {"project": " "},
    ],
)
def test_reject_invalid_or_secret(client, case):
    assert call(client, **{"action": "save", "fact": "Demo", **case}).status_code == 400
    assert call(client).json() == []


@pytest.mark.parametrize("policy", ["ask", "deny"])
@pytest.mark.parametrize(
    ("action", "tool"), [("list", "recall"), ("save", "remember"), ("forget", "forget")]
)
def test_permissions(client, monkeypatch, policy, action, tool):
    monkeypatch.setattr(
        permissions, "policy", lambda name: policy if name == tool else "allow"
    )
    assert call(client, action=action, fact="Demo").status_code == 403


def test_owner_and_origin(client):
    client.headers["origin"] = "https://example.invalid"
    assert call(client).status_code == 403
    del client.headers["origin"]
    client.headers["x-forwarded-for"] = "192.0.2.1"
    assert call(client).status_code == 403
    del client.headers["x-forwarded-for"]
    owner_lock.KEY.write_text("test-only")
    assert call(client).status_code == 403
    client.headers["x-igris-owner"] = "test-only"
    assert call(client).status_code == 200


def test_temporary_has_no_recall_or_tool_dispatch(client, monkeypatch):
    def forbidden(*a, **kw):
        pytest.fail("Memory or tools invoked")

    monkeypatch.setattr(assistant_tools, "memory_facts", forbidden)
    monkeypatch.setattr(igris_brain, "_instant", forbidden)
    monkeypatch.setattr(igris_brain, "_run_tool", forbidden)
    monkeypatch.setattr(
        igris_brain, "_chat_text", lambda messages: "Temporary response"
    )
    res = client.post(
        "/v1/igris/reply/stream",
        json={
            "conversation_id": "hud-temporary",
            "messages": [{"role": "user", "content": "Remember blue"}],
        },
    )
    assert res.text == "Temporary response"
    assert not igris_safety.DB_PATH.exists()
