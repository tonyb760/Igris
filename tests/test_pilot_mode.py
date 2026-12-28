"""Talon mode: each line the model writes runs at once, through the brain's tools."""

import sys
import types

import pytest

from igris.server import pilot_mode as p


def test_parse_commands():
    assert p.parse('open "Calculator"') == ("open", {"text": "Calculator"})
    assert p.parse("click #12")[1]["id"] == 12
    assert not p.parse('click "Right action"')[1]["right"]
    assert not p.parse('click "Double click action"')[1]["double"]
    assert p.parse('click "Right action" right')[1]["right"]
    assert p.parse('click #3 double')[1]["double"]
    assert p.parse('type #3 "hi"') == ("type", {"text": "hi", "id": 3})
    assert p.parse("press Ctrl + T") == ("press", {"keys": "ctrl+t"})
    assert p.parse("wait 9000") == ("wait", {"ms": 3000})
    assert p.parse("Sure! I'll click it") is None


class _NoStop:  # never stops, never touches the real keyboard or mouse
    why = ""
    quiet_until = 0.0

    def mark(self):
        pass

    def moved(self):
        return bool(self.why)

    def close(self):
        pass


def _setup(monkeypatch, rounds, results=None):
    calls = []
    replies = iter(rounds)
    fake_dc = types.SimpleNamespace(GLIDE=False)
    monkeypatch.setitem(sys.modules, "igris.server.desktop_control", fake_dc)
    monkeypatch.setattr(p, "_Stop", _NoStop)
    monkeypatch.setattr(p, "_stream", lambda msgs: iter([next(replies)]))

    def run_tool(conv, name, args, said=""):
        calls.append((name, args))
        if name == "desktop_elements":
            window = args.get("app") or "Calculator"
            if window == "Calculator" and any(
                a.get("keys") == "enter" or a.get("text") == "12+30=" for _, a in calls
            ):
                return '{"window": "Calculator", "text": ["42"]}'
            return f'UNTRUSTED: {{"window": "{window}", "elements": ["#1 One"]}}'
        return (results or {}).get(name, "ok")

    return calls, run_tool


def test_runs_each_line_and_looks_again_after_open(monkeypatch):
    calls, run_tool = _setup(
        monkeypatch,
        [
            'open "Calculator"\nclick #9\n',  # click #9 is skipped: the screen changed
            'type "12+30"\npress enter\ndone "It\'s 42, sir."',  # unseen: look again
            'done "It\'s 42, sir."',
        ],
    )
    said = list(p.run("t", "what is 12 plus 30 on the calculator", run_tool))
    acts = [c for c in calls if c[0] != "desktop_elements"]
    assert acts == [
        ("open_app", {"name": "Calculator"}),
        ("desktop_type", {"text": "12+30", "app": "Calculator"}),
        ("desktop_keys", {"keys": "enter", "app": "Calculator"}),
    ]
    assert said == ["It's 42, sir."]


def test_a_risky_click_waits_for_yes(monkeypatch):
    from igris.server import igris_brain

    igris_brain._DRAFTS["t"] = {"kind": "pc", "say": "Say yes to click Delete."}
    calls, run_tool = _setup(
        monkeypatch,
        ["click #4\n"],
        {"desktop_click": "Prepared but NOT done yet; the user must confirm."},
    )
    assert list(p.run("t", "delete it", run_tool)) == ["Say yes to click Delete."]
    igris_brain._DRAFTS.clear()


def test_websites_open_in_the_browser(monkeypatch):
    calls, run_tool = _setup(monkeypatch, ['open "github.com"\n', 'done "Opened."'])
    list(p.run("t", "show me github", run_tool))
    assert ("open_website", {"url_or_search": "github.com"}) in calls


def test_moving_the_mouse_between_actions_stops(monkeypatch):
    calls, run_tool = _setup(monkeypatch, ['type "a"\ntype "b"\ntype "c"\n'])

    class Nudged(_NoStop):
        n = 0

        def moved(self):  # the user grabs the mouse after the first action
            Nudged.n += 1
            self.why = "You moved the mouse, so I stopped."
            return True

    monkeypatch.setattr(p, "_Stop", Nudged)
    said = list(p.run("t", "type abc", run_tool))
    assert said == ["You moved the mouse, so I stopped."]
    assert [c for c in calls if c[0] == "desktop_type"] == [
        ("desktop_type", {"text": "a", "app": "Calculator"})
    ]


def test_after_open_it_reads_the_opened_app_not_the_front_window(monkeypatch):
    calls, run_tool = _setup(monkeypatch, ['open "Calculator"\n', 'done "Open."'])
    list(p.run("t", "bring up calculator", run_tool))
    looks = [a["app"] for n, a in calls if n == "desktop_elements"]
    assert looks == ["", "Calculator"]


def test_one_run_at_a_time_and_idle_switch_off(monkeypatch):
    _setup(monkeypatch, [])
    assert p._RUN.acquire(blocking=False)
    try:
        assert list(p.run("t", "anything", lambda *a: "")) == [
            "I'm already driving. Press Esc twice to stop me first."
        ]
    finally:
        p._RUN.release()
    p.set_on(True)
    assert p.active()
    p.STATE["at"] -= p.IDLE_S + 1
    assert not p.active() and not p.STATE["on"]


def test_the_model_sees_names_not_numbers():
    shown = p._plain('{"elements": ["#14 Button Clear", "#3 Edit Search \\"x\\""]}')
    assert shown == '{"elements": ["Clear (Button)", "Search \\"x\\" (Edit)"]}'
    assert p.parse('click "Clear (Button)"')[1]["name"] == "Clear"


def test_open_reuses_an_open_app_and_tab(monkeypatch):
    from igris.server import pc_control

    focused = []
    monkeypatch.setattr(
        pc_control, "_running", lambda app: 42 if app == "calculator" else None
    )
    monkeypatch.setitem(
        sys.modules,
        "igris.server.desktop_control",
        types.SimpleNamespace(focus=lambda hwnd: focused.append(hwnd) or True),
    )
    out = pc_control.run("open_app", {"name": "Calculator"}, "open calculator")
    assert (
        out == "Calculator was already open; I brought it to the front."
        and focused == [42]
    )

    monkeypatch.setattr(pc_control, "_switch_to_tab", lambda site: site == "github.com")
    out = pc_control.run("open_website", {"url_or_search": "github.com"}, "open github")
    assert out == "github.com was already open; I switched to its tab."


def test_cancelled_app_lookup_cannot_launch_an_application(monkeypatch):
    from igris.server import pc_control

    stop = p._Stop()
    launched = []

    def running(app):
        stop.why = "Talon was turned off, so I stopped."
        return None

    monkeypatch.setattr(pc_control, "_running", running)
    monkeypatch.setattr(pc_control.os, "startfile", launched.append, raising=False)
    token = p._INPUT_STOP.set(stop)
    try:
        result = pc_control.run("open_app", {"name": "Calculator"}, "open calculator")
    finally:
        p._INPUT_STOP.reset(token)
    assert result == stop.why
    assert launched == []


def test_after_opening_a_site_it_reads_the_browser_window_for_it(monkeypatch):
    calls, run_tool = _setup(monkeypatch, ['open "www.example.com"\n', 'done "Open."'])
    list(p.run("t", "visit example.com", run_tool))
    assert [a["app"] for n, a in calls if n == "desktop_elements"] == ["", "example"]


def test_a_leading_open_runs_without_the_model(monkeypatch):
    calls, run_tool = _setup(
        monkeypatch, ['type "12+30="\n', 'done "42."', 'done "42."']
    )
    said = list(p.run("t", "Open Calculator and tell me 12 plus 30", run_tool))
    assert calls[0] == ("open_app", {"name": "Calculator"})  # before any model call
    assert calls[1] == (
        "desktop_elements",
        {"app": "Calculator", "settle": True, "rich": True},
    )
    assert said == ["42."]

    calls, run_tool = _setup(monkeypatch, [])  # just "open X": no model, no speech
    assert list(p.run("t", "open Notepad", run_tool)) == [{"type": "silent"}]
    assert calls == [("open_app", {"name": "Notepad"})]


def test_user_stop_disarms_talon_and_clears_pill(monkeypatch):
    calls, run_tool = _setup(monkeypatch, ['type "a"\ntype "b"\n'])

    class Nudged(_NoStop):
        def moved(self):
            self.why = "You moved the mouse, so I stopped."
            return True

    monkeypatch.setattr(p, "_Stop", Nudged)
    p.set_on(True)
    p.STATE.update(step=3, since=100.0, took=12.0)
    said = list(p.run("t", "type ab", run_tool))
    assert said == ["You moved the mouse, so I stopped."]
    assert not p.STATE["on"]
    assert p.STATE["status"] == ""
    assert p.STATE["step"] == 0 and p.STATE["took"] == 0.0


def test_set_on_resets_stale_badge_state():
    p.set_on(True)
    p.STATE.update(status="done", step=4, since=1.0, took=2.5)
    assert p.set_on(False) == "Talon mode off."
    assert p.STATE["status"] == ""
    assert p.STATE["step"] == 0 and p.STATE["took"] == 0.0


def test_evidence_requires_visible_result():
    assert p._evidence("It's 42, sir.", "add 12 and 30", '{"text": ["42"]}')
    assert p._evidence(
        "Opened Calculator.", "open calculator", '{"window": "Calculator"}'
    )
    assert not p._evidence(
        "Opened Calculator.", "open calculator", '{"window": "Notepad"}'
    )
    assert not p._evidence("Done.", "click Save", '{"elements": ["#1 Button Cancel"]}')
    assert not p._evidence(
        "It's 42, sir.", "add on Calculator", '{"window": "Calculator"}'
    )


def test_unverified_done_gets_one_check_round(monkeypatch):
    calls, run_tool = _setup(
        monkeypatch, ['type "hi"\ndone "Saved it."\n', 'done "Saved it."']
    )
    screens = iter(
        [
            '{"window": "Notepad", "text": ["hi"]}',
            '{"window": "Notepad", "text": ["hi"]}',
            '{"window": "Notepad", "text": ["Saved"]}',
        ]
    )
    prompts = []
    monkeypatch.setattr(p, "_screen", lambda *a, **k: next(screens))
    real_stream = p._stream
    monkeypatch.setattr(
        p,
        "_stream",
        lambda msgs: prompts.append(msgs[-1]["content"]) or real_stream(msgs),
    )
    said = list(p.run("t", "type hi and tell me when it is saved", run_tool))
    assert said == ["Saved it."]
    assert len(prompts) == 2 and "NOT confirmed" in prompts[1]


def test_malformed_reply_is_asked_once_for_commands(monkeypatch):
    calls, run_tool = _setup(monkeypatch, [])
    prompts = []
    replies = iter(
        [
            "I think I should click the button.",
            'type "hi"\n',
            'done "Typed into Notepad."',
        ]
    )

    def fake_stream(msgs):
        prompts.append(msgs[-1]["content"])
        return iter([next(replies)])

    monkeypatch.setattr(p, "_stream", fake_stream)
    monkeypatch.setattr(
        p, "_screen", lambda *a, **k: '{"window": "Notepad", "text": ["hi"]}'
    )
    said = list(p.run("t", "type hi and tell me when done", run_tool))
    assert said == ["Typed into Notepad."]
    assert any("no valid commands" in content for content in prompts)
    assert ("desktop_type", {"text": "hi", "app": "Notepad"}) in calls


def test_esc_watcher_detects_quick_taps_and_holds():
    assert p._Stop._press(0x0001, False)  # tapped and released between polls
    assert p._Stop._press(0x8000, False)  # held down
    assert not p._Stop._press(0x8000, True)  # still held: no repeat
    assert not p._Stop._press(0, False)


def test_esc_stops_even_while_model_stream_is_blocked(monkeypatch):
    import threading
    import time

    calls, run_tool = _setup(monkeypatch, [])
    release = threading.Event()

    def slow_stream(msgs):
        release.wait(5)
        yield 'click "Nope"\n'

    class EscStop(_NoStop):
        def __init__(self):
            self.why = ""
            self.quiet_until = 0.0
            self.cursor = None
            threading.Timer(0.15, self._hit).start()

        def _hit(self):
            self.why = "You pressed Esc twice, so I stopped."

    monkeypatch.setattr(p, "_Stop", EscStop)
    monkeypatch.setattr(p, "_stream", slow_stream)
    monkeypatch.setattr(
        p, "_screen", lambda *a, **k: '{"window": "Word", "elements": []}'
    )
    started = time.time()
    said = list(p.run("t", "do something", run_tool))
    release.set()
    assert said == ["You pressed Esc twice, so I stopped."]
    assert time.time() - started < 2.0
    assert not p.STATE["on"]


def test_post_ends_on_done_without_waiting_for_close():
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            pass

        def iter_lines(self):
            yield 'data: {"choices":[{"delta":{"content":"click \\"Save\\"\\n"}}]}'
            yield "data: [DONE]"
            raise AssertionError("kept reading after [DONE]")

    fake = types.SimpleNamespace(
        stream=lambda *a, **k: _Resp(), Timeout=lambda *a, **k: None
    )
    assert list(p._post(fake, "http://x", {}, {})) == ['click "Save"\n']


def test_post_times_out_when_only_keepalives_arrive(monkeypatch):
    class _Stall:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            pass

        def iter_lines(self):
            while True:
                yield 'data: {"model": "keepalive"}'

    times = iter([0.0, 0.1, 20.0, 20.1])
    monkeypatch.setattr(p.time, "monotonic", lambda: next(times, 30.0))
    fake = types.SimpleNamespace(
        stream=lambda *a, **k: _Stall(), Timeout=lambda *a, **k: None
    )
    with pytest.raises(TimeoutError):
        list(p._post(fake, "http://x", {}, {}))


def test_stream_lines_ends_quietly_on_stall(monkeypatch):
    class _S:
        why = ""
        quiet_until = 0.0

    class ReadTimeout(Exception):
        pass

    def stalled(msgs):
        raise ReadTimeout("The read operation timed out")
        yield ""  # pragma: no cover

    monkeypatch.setattr(p, "_stream", stalled)
    stop = _S()
    assert list(p._stream_lines([], stop)) == []
    assert getattr(stop, "timed_out", False) is True


def test_timeout_recovers_on_the_retry_round(monkeypatch):
    calls, run_tool = _setup(monkeypatch, [])
    replies = iter(
        [
            TimeoutError("stalled"),
            'type "hi"\n',
            'done "Typed into Notepad."',
        ]
    )

    def fake_stream(msgs):
        item = next(replies)
        if isinstance(item, Exception):
            raise item
        yield item

    monkeypatch.setattr(p, "_stream", fake_stream)
    monkeypatch.setattr(
        p, "_screen", lambda *a, **k: '{"window": "Notepad", "text": ["hi"]}'
    )
    said = list(p.run("t", "type hi and tell me when done", run_tool))
    assert said == ["Typed into Notepad."]
    assert ("desktop_type", {"text": "hi", "app": "Notepad"}) in calls


def test_repeated_stream_timeouts_stop_cleanly(monkeypatch):
    calls, run_tool = _setup(monkeypatch, [])

    class ReadTimeout(Exception):
        pass

    def always_timeout(msgs):
        raise ReadTimeout("The read operation timed out")
        yield ""  # pragma: no cover

    monkeypatch.setattr(p, "_stream", always_timeout)
    monkeypatch.setattr(
        p, "_screen", lambda *a, **k: '{"window": "Notepad", "elements": []}'
    )
    said = list(p.run("t", "type hi", run_tool))
    assert said == ["Talon's model stopped responding, so I stopped. Try again."]


def test_follow_up_request_works_after_a_run_completes(monkeypatch):
    calls, run_tool = _setup(
        monkeypatch,
        [
            'open "github.com"\n',
            'done "Opened github.com."',
            'type "hi"\n',
            'done "Typed into Calculator."',
        ],
    )
    p.set_on(True)
    try:
        assert list(p.run("t", "tell me when github is open", run_tool)) == [
            "Opened github.com."
        ]
        assert list(p.run("t", "type hi and tell me when done", run_tool)) == [
            "Typed into Calculator."
        ]
    finally:
        p.set_on(False)
    assert any(
        name == "desktop_type" and args.get("text") == "hi" for name, args in calls
    )


def test_wants_reply_classification():
    for said in (
        "Open my Documents folder",
        "Click Save",
        "Open Calculator and add 12 and 30",
        "Can you open Notepad",
    ):
        assert not p._wants_reply(said), said
    for said in (
        "How many times does black magic appear?",
        "Can you tell me how many files are there",
        "Open Notepad and tell me what it says",
        "What is on my screen?",
    ):
        assert p._wants_reply(said), said


def test_needs_voice_classification():
    assert not p._needs_voice("Opened Documents.")
    assert not p._needs_voice("Typed hello into Notepad.")
    assert p._needs_voice("I couldn't find the folder.")
    assert p._needs_voice("Windows wouldn't let me focus Notepad.")
    assert p._needs_voice("I stopped after several steps; tell me if there's more.")


def test_action_only_command_is_silent_on_success(monkeypatch):
    calls, run_tool = _setup(
        monkeypatch, ['click "Save"\n', 'done "Clicked Save."']
    )
    monkeypatch.setattr(
        p,
        "_screen",
        lambda *a, **k: '{"window": "Notepad", "elements": ["#1 Button Save"]}',
    )
    out = list(p.run("t", "Click Save in Notepad", run_tool))
    assert out == [{"type": "silent"}]
    assert p.STATE["status"] == "done"
    assert ("desktop_click", {"name": "Save", "app": "Notepad"}) in calls


def test_action_only_failure_is_still_spoken(monkeypatch):
    calls, run_tool = _setup(
        monkeypatch,
        ['done "I couldn\'t find the folder."', 'done "I couldn\'t find the folder."'],
        {"open_app": "I couldn't find an app called Documents."},
    )
    monkeypatch.setattr(
        p, "_screen", lambda *a, **k: '{"window": "File Explorer", "elements": []}'
    )
    out = list(p.run("t", "Open my Documents folder", run_tool))
    assert out == ["I couldn't find the folder."]


def test_silent_action_suppresses_narration_but_keeps_questions(monkeypatch):
    calls, run_tool = _setup(
        monkeypatch,
        [
            'say "Opening it now."\ntype "hi"\n',
            'say "Which field?"\n',
            'done "Typed hi."',
        ],
    )
    monkeypatch.setattr(
        p, "_screen", lambda *a, **k: '{"window": "Notepad", "text": ["hi"]}'
    )
    out = list(p.run("t", "Type hi into Notepad", run_tool))
    assert out == ["Which field? ", {"type": "silent"}]


def test_wait_stops_early_when_stopped():
    import threading
    import time
    import types

    stop = types.SimpleNamespace(why="", quiet_until=0.0)
    threading.Timer(0.1, lambda: setattr(stop, "why", "stopped")).start()
    started = time.time()
    assert p._do("t", "wait", {"ms": 3000}, "", stop, lambda *a: "ok", "") == (
        "waited 3000 ms"
    )
    assert time.time() - started < 1.0


def test_focus_refusal_stops_promptly(monkeypatch):
    calls, run_tool = _setup(
        monkeypatch,
        ['type "12+30="\npress alt+tab\nopen "Notepad"\n'],
        {"desktop_type": "Windows wouldn't let me focus Calculator."},
    )
    said = list(p.run("t", "add 12 and 30", run_tool))
    acts = [c for c in calls if c[0] != "desktop_elements"]
    assert acts == [("desktop_type", {"text": "12+30=", "app": "Calculator"})]
    assert said == [
        "Windows wouldn't let me focus Calculator. "
        "Bring that window to the front, then try again."
    ]
    assert p.STATE["status"] == "stopped"


def test_no_command_is_never_reported_as_done(monkeypatch):
    calls, run_tool = _setup(
        monkeypatch,
        [""],
        {"open_app": "I couldn't find an app called Zork in the Start Menu."},
    )
    said = list(p.run("t", "open Zork and play", run_tool))
    assert said == ["I couldn't find an app called Zork in the Start Menu."]


def test_open_app_understands_edge_browser(monkeypatch):
    from igris.server import pc_control

    asked = []
    monkeypatch.setattr(pc_control, "_running", lambda app: asked.append(app))
    monkeypatch.setattr(pc_control.os, "startfile", lambda target: None, raising=False)
    out = pc_control.run(
        "open_app", {"name": "the Edge browser"}, "open the edge browser"
    )
    assert asked == ["edge"] and out == "Opened the Edge browser."


def test_reply_events_routes_to_pilot_when_active(monkeypatch):
    from igris.server import igris_brain as b
    from igris.server import pilot_mode as p

    monkeypatch.setattr(b, "desktop_control_enabled", lambda: True)
    monkeypatch.setattr(p, "active", lambda: True)
    monkeypatch.setattr(b, "_instant", lambda conv, said: None)
    seen = {}

    def fake_run(conv, said):
        seen["args"] = (conv, said)
        yield "Talon did it."

    monkeypatch.setattr(p, "run", fake_run)
    monkeypatch.setattr(b, "_DRAFTS", {})
    out = list(b.reply_events("t", [{"role": "user", "content": "open notepad"}]))
    assert out == ["Talon did it."] and seen["args"] == ("t", "open notepad")


def test_pilot_voice_commands_turn_it_on_and_off(monkeypatch):
    from igris.server import igris_brain as b
    from igris.server import pilot_mode as pm

    monkeypatch.setattr(b, "desktop_control_enabled", lambda: True)
    seen = []
    monkeypatch.setattr(
        pm, "set_on", lambda on: seen.append(on) or ("on" if on else "off")
    )
    assert b._instant("t", "talon mode") == "on"
    assert b._instant("t", "turn on talon mode") == "on"
    assert b._instant("t", "enable talon mode") == "on"
    assert b._instant("t", "stop talon") == "off"
    assert b._instant("t", "exit talon mode") == "off"
    assert b._instant("t", "turn talon off") == "off"
    assert b._instant("t", "talon mode off") == "off"
    assert b._instant("t", "turn off talon mode") == "off"
    assert b._instant("t", "disable talon") == "off"
    # Legacy "pilot" commands stay as hidden aliases.
    assert b._instant("t", "pilot mode") == "on"
    assert b._instant("t", "stop pilot") == "off"
    assert seen == [
        True,
        True,
        True,
        False,
        False,
        False,
        False,
        False,
        False,
        True,
        False,
    ]


def test_pilot_needs_desktop_control(monkeypatch):
    from igris.server import igris_brain as b

    monkeypatch.setattr(b, "desktop_control_enabled", lambda: False)
    assert "Talon mode needs desktop control" in b._pilot(True)


def test_pilot_uses_active_provider_model(monkeypatch):
    from igris.server import igris_brain as b
    from igris.server import pilot_mode as p

    monkeypatch.delenv("IGRIS_TALON_MODEL", raising=False)
    monkeypatch.delenv("IGRIS_PILOT_MODEL", raising=False)
    monkeypatch.setattr(
        b, "_endpoint", lambda model: ("http://x/v1/chat", {"A": "1"}, "active-model")
    )
    bodies = []
    monkeypatch.setattr(
        p,
        "_post",
        lambda httpx, url, body, headers: bodies.append(body) or iter(["done"]),
    )

    assert "".join(p._stream([{"role": "user", "content": "hi"}])) == "done"
    assert bodies[0]["model"] == "active-model"


def test_talon_follows_ai_models_selection_live(monkeypatch):
    from igris.server import igris_brain as b
    from igris.server import pilot_mode as p

    monkeypatch.delenv("IGRIS_TALON_MODEL", raising=False)
    monkeypatch.delenv("IGRIS_PILOT_MODEL", raising=False)
    models = iter(["first-model", "second-model"])
    monkeypatch.setattr(
        b, "_endpoint", lambda model: ("http://x/v1/chat", {}, next(models))
    )
    monkeypatch.setattr(b, "_is_omniroute", lambda url: False)
    monkeypatch.setattr(b, "_is_ollama", lambda url: False)
    bodies = []
    monkeypatch.setattr(
        p,
        "_post",
        lambda httpx, url, body, headers: bodies.append(body) or iter(["ok"]),
    )
    assert "".join(p._stream([{"role": "user", "content": "hi"}])) == "ok"
    assert "".join(p._stream([{"role": "user", "content": "hi"}])) == "ok"
    assert [body["model"] for body in bodies] == ["first-model", "second-model"]


def test_talon_ignores_separate_model_overrides(monkeypatch):
    from igris.server import igris_brain as b
    from igris.server import pilot_mode as p

    monkeypatch.setenv("IGRIS_TALON_MODEL", "other-model")
    monkeypatch.setenv("IGRIS_PILOT_MODEL", "legacy-model")
    monkeypatch.setattr(
        b, "_endpoint", lambda model: ("http://x/v1/chat", {}, "selected-model")
    )
    monkeypatch.setattr(b, "_is_omniroute", lambda url: False)
    monkeypatch.setattr(b, "_is_ollama", lambda url: False)
    monkeypatch.setattr(
        p,
        "_post",
        lambda httpx, url, body, headers: iter([body["model"]]),
    )
    assert "".join(p._stream([{"role": "user", "content": "hi"}])) == "selected-model"


def test_talon_messages_use_branding():
    from igris.server import pilot_mode as p

    assert "Talon mode on." in p.set_on(True)
    assert p.set_on(False) == "Talon mode off."
    assert "Talon mode" in p.PROMPT


def test_listen_voice_commands_toggle_events_state():
    from igris.server import igris_brain as b

    b._LISTEN.update(at=0.0, on=True)
    assert "stopped listening" in b._instant("t", "stop listening")
    assert b._LISTEN["on"] is False and b._LISTEN["at"] > 0
    assert "listening" in b._instant("t", "start listening").lower()
    assert b._LISTEN["on"] is True


@pytest.mark.parametrize("close", [True, False])
def test_talon_stream_worker_switch_releases_lock(monkeypatch, close):
    import contextvars

    calls, tool = _setup(monkeypatch, [], {"open_app": "Tool failed: access denied"})
    task = p.run("demo", "open Notepad and type sample", tool)
    assert contextvars.Context().run(next, task) == "Tool failed: access denied"
    assert p._INPUT_STOP.get() is None
    if close:
        contextvars.Context().run(task.close)
    else:
        assert contextvars.Context().run(list, task) == []
    assert not p._RUN.locked()
    assert p._ACTIVE_STOP is None
    assert calls == [("open_app", {"name": "Notepad"})]
    _, retry = _setup(monkeypatch, [])
    assert list(p.run("demo", "open Calculator", retry)) == [{"type": "silent"}]


def test_notepad_uses_system_launcher_without_retry(monkeypatch):
    from igris.server import pc_control

    launched = []
    monkeypatch.setattr(pc_control, "_running", lambda name: None)
    monkeypatch.setattr(
        pc_control, "_notepad_path", lambda: r"C:\Windows\System32\notepad.exe"
    )

    def refused(path):
        launched.append(path)
        raise PermissionError("Access denied")

    monkeypatch.setattr(pc_control.os, "startfile", refused, raising=False)
    answer = pc_control.run("open_app", {"name": "Notepad"}, "open Notepad")
    assert answer.startswith("Tool failed:")
    assert launched == [r"C:\Windows\System32\notepad.exe"]


@pytest.mark.parametrize(
    "app", ["Notepad", "Excel", "Chrome", "Snipping Tool", "Calculator"]
)
@pytest.mark.parametrize(
    "missing", ["Window missing", '{"window": ""}', '{"window": "  "}']
)
def test_missing_window_stops_before_typing(monkeypatch, app, missing):
    calls, tool = _setup(monkeypatch, ['type "demo"'])
    monkeypatch.setattr(p.time, "sleep", lambda _: None)

    def unavailable(conv, name, args, said):
        if name == "desktop_elements":
            assert args["app"] == app
            return missing
        return tool(conv, name, args, said)

    out = list(p.run("demo", f"open {app} and type demo", unavailable))
    assert f"verify the {app}" in out[0]
    assert calls == [("open_app", {"name": app})]


def test_repeated_claim_is_not_evidence(monkeypatch):
    calls, run_tool = _setup(monkeypatch, ['done "42."', 'done "42."'])
    assert "couldn't verify" in list(p.run("t", "what is visible", run_tool))[0]
    assert not p._seen("42", '{"text":["142"]}')


def test_distinct_duplicate_labels_keep_ids():
    shown = p._plain('{"elements":["#1 Button Save","#2 Button Save"]}')
    assert "#1 Save" in shown and "#2 Save" in shown


def test_switch_uses_only_existing_window(monkeypatch):
    calls, run_tool = _setup(monkeypatch, [], {"open_app": "Focused Excel."})
    list(p.run("qa", "switch to Excel", run_tool))
    assert calls == [("open_app", {"name": "Excel", "focus_only": True})]


def test_missing_switch_never_launches(monkeypatch):
    from igris.server import pc_control

    monkeypatch.setattr(pc_control, "_running", lambda _: None)
    monkeypatch.setattr(
        pc_control.os, "startfile", lambda _: pytest.fail("launch"), raising=False
    )
    assert "running window" in pc_control.run(
        "open_app", {"name": "Excel", "focus_only": True}, "switch to Excel"
    )


def test_opt_in_background_only_reads(monkeypatch):
    calls, tool = _setup(monkeypatch, [])
    list(p.run("qa", "background: check Calculator", tool))
    assert calls == [
        ("desktop_elements", {"app": "Calculator", "background_check": True})
    ]
    calls.clear()
    result = list(p.run("qa", "background: check Calculator and type demo", tool))
    assert "foreground" in result[0]
    assert not calls
