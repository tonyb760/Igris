from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from igris.quick_actions import ACTIONS, LIMIT, QuickActions, selected, transform


@pytest.mark.parametrize("protected", [True, None])
def test_no_password_or_unknown_field_access(protected):
    field = Mock(IsPassword=protected)
    assert selected(field) == ""
    field.GetTextPattern.assert_not_called()


@pytest.mark.parametrize("text", ["", " ", "x" * (LIMIT + 1), "example"])
def test_bounded_selection(text):
    field = Mock(IsPassword=False)
    span = SimpleNamespace(GetText=lambda limit: text[:limit])
    pattern = field.GetTextPattern.return_value
    pattern.GetSelection.return_value = [span]
    assert selected(field) == ("example" if text == "example" else "")
    pattern.GetSelection.return_value = [span, span]
    assert selected(field) == ""


@pytest.mark.parametrize("action", ACTIONS)
def test_explicit_action_only(action):
    def handler(req):
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local", "size": 3}]})
        if req.url.path == "/api/show":
            return httpx.Response(200, json={})
        assert req.url.path == "/api/chat"
        assert b"example" in req.content and b"tools" not in req.content
        return httpx.Response(200, json={"message": {"content": "ok"}})

    with httpx.Client(
        base_url="http://localhost", transport=httpx.MockTransport(handler)
    ) as c:
        assert transform(c, "local", action, "example") == "ok"


@pytest.mark.parametrize("model", ["missing", "test:cloud", "alias"])
def test_never_send_to_remote(model):
    def handler(req):
        assert b"private" not in req.content
        if req.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "alias", "size": 1},
                        {"name": "test:cloud", "size": 1},
                    ]
                },
            )
        return httpx.Response(200, json={"remote_host": "remote"})

    with httpx.Client(
        base_url="http://localhost", transport=httpx.MockTransport(handler)
    ) as c:
        with pytest.raises(ValueError):
            transform(c, model, "Explain", "private")


def test_remote_endpoint_disabled():
    q = QuickActions(Mock(), {}, Mock(), None, Mock())
    with pytest.raises(ValueError):
        q.client()


def test_edit_without_selection_support():
    field = Mock(IsPassword=False)
    field.GetTextPattern.return_value = None
    assert selected(field) == ""
