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


@pytest.mark.parametrize("key", ["I", "J", "K", "F8"])
def test_windows_shortcut_registration_matches_setup(key, monkeypatch):
    import sys

    from igris import quick_actions as qa

    api = Mock()
    api.RegisterHotKey.return_value = False
    monkeypatch.setattr(qa.ctypes, "windll", SimpleNamespace(user32=api), raising=False)
    monkeypatch.setitem(sys.modules, "uiautomation", Mock())
    events = qa.Queue()
    qa.listen(events, key)
    chord, mask, vk = (
        ("Ctrl + Shift + F8", 6, 119)
        if key == "F8"
        else (f"Ctrl + Alt + {key}", 3, ord(key))
    )
    assert qa.SHORTCUTS[key][0] == chord
    api.RegisterHotKey.assert_called_once_with(None, 1, 0x4000 | mask, vk)
    assert events.get_nowait()[0] == "error"
    api.GetMessageW.assert_not_called()


@pytest.fixture
def demo_config(monkeypatch):
    from igris.server import model_settings as config
    from igris.server import permissions

    monkeypatch.setattr(permissions, "policy", lambda tool: "ask")
    monkeypatch.setattr(config, "_file_keys", lambda: {})
    monkeypatch.setattr(
        config, "_key_for", lambda name, *args: "fiction" if name == "opencode" else ""
    )
    monkeypatch.setattr(config, "_current_provider", lambda: "opencode")
    monkeypatch.setattr(config, "_env_or_file", lambda *args: "deepseek-demo")
    return ("opencode", "deepseek-demo")


def test_local_only_even_with_configured_provider(demo_config):
    q = QuickActions(Mock(), {}, Mock(), None, Mock())
    assert q.destinations() == {}
    q.settings["selection_local_only"] = False
    assert list(q.destinations().values()) == [demo_config]


def test_per_request_consent_and_policy(demo_config, monkeypatch):
    from igris.quick_actions import cloud_request
    from igris.server import permissions

    client = Mock()
    args = (client, demo_config, "Explain", "fictional text", "")
    with pytest.raises(ValueError):
        cloud_request(*args, approved=False)
    monkeypatch.setattr(permissions, "policy", lambda tool: "deny")
    with pytest.raises(ValueError):
        cloud_request(*args, approved=True)
    client.post.assert_not_called()


@pytest.mark.parametrize("code", [200, 401, 429, 503, 307])
def test_direct_selection_has_no_fallback(demo_config, code):
    from igris.quick_actions import cloud_request

    calls = []

    def handler(req):
        calls.append(req.url.host)
        assert req.url.host == "opencode.ai"
        assert b"tools" not in req.content
        assert b"Tuesday" in req.content
        assert req.headers["Authorization"] == "Bearer fiction"
        return httpx.Response(
            code, json={"choices": [{"message": {"content": "Tuesday"}}]}
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:

        def run():
            return cloud_request(
                c,
                demo_config,
                "Custom",
                "Fictional Tuesday",
                "Which day?",
                approved=True,
            )

        if code == 200:
            assert run() == "Tuesday"
        else:
            with pytest.raises(httpx.HTTPStatusError):
                run()
    assert calls == ["opencode.ai"]


def test_focus_and_exclusion(monkeypatch):
    import os

    import psutil

    from igris.quick_actions import capture

    api = Mock()

    def pid(hwnd, out):
        out._obj.value = os.getpid()

    api.GetWindowThreadProcessId.side_effect = pid
    api.GetForegroundWindow.return_value = 1
    auto = Mock()
    assert capture(auto, api, {psutil.Process().name().lower()}) == ""
    auto.GetFocusedControl.assert_not_called()
    field = auto.GetFocusedControl.return_value
    field.ProcessId = os.getpid()
    field.IsPassword = False
    field.GetTextPattern.return_value.GetSelection.return_value = [
        Mock(GetText=lambda n: "text")
    ]
    api.GetForegroundWindow.side_effect = [1, 2]
    assert capture(auto, api, set()) == ""
    api.GetForegroundWindow.side_effect = None
    auto.ControlsAreSame.return_value = False
    assert capture(auto, api, set()) == ""


def test_no_ollama_and_upgrade_settings(tmp_path, monkeypatch):
    from igris import igris_desktop as desktop

    monkeypatch.setattr(desktop, "SETTINGS", tmp_path / "desktop.json")
    desktop.save_settings(
        {"widget": False, "selection_key": "F8", "selection_local_only": True}
    )
    s = desktop.load_settings()
    assert not s["widget"] and s["selection_key"] == "F8"
    q = QuickActions(Mock(), {}, Mock(), None, Mock())
    assert "No local models" in q.check()


def test_custom_and_limit():
    from igris.quick_actions import messages

    assert messages("Custom", "東京", "Count letters")[0]["content"].startswith(
        "Count letters"
    )
    with pytest.raises(ValueError):
        messages("Custom", "Tuesday", "   ")
    with pytest.raises(ValueError):
        messages("Custom", "Tuesday", "a" * 501)


def test_late_reply_discarded_after_close():
    q = QuickActions(Mock(), {}, Mock(), None, Mock())
    win = Mock()
    q.window = win
    callback = Mock()
    q.events.put(("done", (win, callback, "private")))
    q.dismiss(win)
    q.poll()
    callback.assert_not_called()


def test_local_inference_failure_and_retry():
    calls = []

    def handler(req):
        calls.append(req.url.path)
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "demo", "size": 20}]})
        if req.url.path == "/api/show":
            return httpx.Response(200, json={})
        if calls.count("/api/chat") == 1:
            raise httpx.ConnectError("offline")
        return httpx.Response(200, json={"message": {"content": "ok"}})

    with httpx.Client(
        base_url="http://127.0.0.1", transport=httpx.MockTransport(handler)
    ) as c:
        with pytest.raises(httpx.ConnectError):
            transform(c, "demo", "Explain", "example")
        assert transform(c, "demo", "Explain", "example") == "ok"
    assert calls == ["/api/tags", "/api/show", "/api/chat"] * 2


def test_cloud_setup_and_permission_catalog(demo_config, monkeypatch):
    from igris.server import igris_brain as brain
    from igris.server import permissions

    monkeypatch.setattr(brain, "_modules", lambda: [])
    q = QuickActions(Mock(), {"selection_local_only": False}, Mock(), None, Mock())
    assert "Cloud available" in q.check()
    assert any(t["name"] == "selection_cloud" for t in permissions.tool_catalog())


def test_cloud_retry_after_timeout(demo_config):
    from igris.quick_actions import cloud_request

    calls = []

    def send(req):
        calls.append(req.url.host)
        if len(calls) == 1:
            raise httpx.ReadTimeout("timeout")
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "Monday"}}]}
        )

    with httpx.Client(transport=httpx.MockTransport(send)) as client:
        args = (client, demo_config, "Explain", "Fictional Monday", "")
        with pytest.raises(httpx.ReadTimeout):
            cloud_request(*args, approved=True)
        with pytest.raises(ValueError):
            cloud_request(*args, approved=False)
        assert cloud_request(*args, approved=True) == "Monday"
    assert calls == ["opencode.ai", "opencode.ai"]


def test_palette_invalid_and_conflicting_keys(monkeypatch):
    from igris import quick_actions as qa

    api = Mock()
    api.RegisterHotKey.return_value = False
    monkeypatch.setattr(qa.ctypes, "windll", SimpleNamespace(user32=api), raising=False)
    events = qa.Queue()
    qa.listen(events, "Off", palette="F8")
    assert "invalid" in events.get_nowait()[1]
    api.RegisterHotKey.assert_not_called()
    qa.listen(events, "Off", palette="F10")
    assert "unavailable" in events.get_nowait()[1]
    api.RegisterHotKey.assert_called_once_with(None, 2, 0x4006, 121)
    assert not set(qa.PALETTE_KEYS).intersection(qa.SHORTCUTS)


def test_palette_no_selection_or_duplicate_dispatch(monkeypatch):
    from igris import quick_actions as qa

    api = Mock()
    stop = qa.threading.Event()

    def message(ptr, *_):
        ptr._obj.message = 0x312
        ptr._obj.wParam = 2
        stop.set()
        return 1

    api.PeekMessageW.side_effect = message
    api.GetForegroundWindow.return_value = 45
    monkeypatch.setattr(qa.ctypes, "windll", SimpleNamespace(user32=api), raising=False)
    q = QuickActions(Mock(), {}, Mock(), None, Mock(), palette=Mock())
    assert q.worker is None
    qa.listen(q.events, "I", palette="F9", stop=stop)
    q.poll()
    q.poll()
    q.palette.assert_called_once_with(45)
    assert api.UnregisterHotKey.call_count == 2


def test_palette_reconfigure_and_disable(monkeypatch):
    from igris import quick_actions as qa

    api = Mock()
    api.PeekMessageW.return_value = 0
    api.MsgWaitForMultipleObjects.side_effect = lambda *_: qa.threading.Event().wait(
        0.01
    )
    monkeypatch.setattr(qa.ctypes, "windll", SimpleNamespace(user32=api), raising=False)
    q = QuickActions(Mock(), {"palette_key": "F9"}, Mock(), None, Mock())
    q.settings["palette_key"] = "F11"
    q.configure_keys()
    q.settings["palette_key"] = "Off"
    q.configure_keys()
    assert [call.args[-1] for call in api.RegisterHotKey.call_args_list] == [120, 122]
    assert api.UnregisterHotKey.call_count == 2
    assert not q.worker.is_alive()


def test_cancel_yields_only_foreground_hud():
    from igris.igris_desktop import _return_palette_focus

    api = Mock()
    api.GetForegroundWindow.return_value = 77
    api.IsIconic.return_value = False
    api.SetForegroundWindow.return_value = False
    _return_palette_focus(api, 77, 77)
    _return_palette_focus(api, 23, 77)
    api.ShowWindow.assert_not_called()
    api.SetForegroundWindow.assert_not_called()
    _return_palette_focus(api, 77, 99)
    api.ShowWindow.assert_called_once()
    assert api.ShowWindow.call_args.args[0].value == 77
    api.SetForegroundWindow.return_value = True
    _return_palette_focus(api, 77, 99)
    assert api.ShowWindow.call_count == 1
