"""The four ideas taken from Open Skydive: one-call page read, numbered items,
task-only context for PC actions, repeat guard + checked "done"."""

import json
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("uiautomation")

from igris.server import desktop_control as d  # noqa: E402
from igris.server import igris_brain as b  # noqa: E402


# -- 1. one cached read ------------------------------------------------------------
class _Node:
    def __init__(self, kind, name="", rect=(0, 0, 10, 10), kids=(), local=""):
        self.CachedControlType, self.CachedName = kind, name
        self.CachedBoundingRectangle = NS(
            left=rect[0], top=rect[1], right=rect[2], bottom=rect[3]
        )
        self.CachedIsPassword, self.CachedLocalizedControlType = False, local
        self._kids = list(kids)

    def GetCachedChildren(self):
        if not self._kids:
            return None
        return NS(Length=len(self._kids), GetElement=lambda i: self._kids[i])


def test_one_cached_read_keeps_page_items_first_and_names_video_players(monkeypatch):
    from uiautomation import uiautomation as U

    btn, link, doc, group = 50000, 50005, 50030, 50026
    tree = _Node(
        50032,
        "Edge",
        kids=[
            _Node(btn, "Back"),  # browser toolbar
            _Node(50032, "Confirm dialog"),
            _Node(
                doc,
                "Page",
                kids=[
                    _Node(link, "Reels"),
                    _Node(
                        50020, "A video", local="heading", kids=[_Node(link, "A video")]
                    ),
                    _Node(group, "", (0, 0, 500, 800), local="Video player"),
                    _Node(
                        group, "just a box"
                    ),  # unnamed-type group with a name: not clickable
                    _Node(btn, "Unmute"),
                    _Node(
                        link, "Far below", (0, 5000, 10, 5010)
                    ),  # "on screen" per Edge
                ],
            ),
        ],
    )
    calls = []
    iu = NS(
        CreateCacheRequest=lambda: NS(AddProperty=lambda p: None),
        CreateAndCondition=lambda a, c: (a, c),
        CreatePropertyCondition=lambda p, v: (p, v),
        RawViewCondition="raw",
    )
    monkeypatch.setattr(
        U._AutomationClient, "instance", staticmethod(lambda: NS(IUIAutomation=iu))
    )
    win = NS(
        NativeWindowHandle=1,
        ClassName="Chrome_WidgetWin_1",  # a browser: the page itself isn't listed
        BoundingRectangle=NS(left=0, top=0, right=1920, bottom=1080),
        Element=NS(BuildUpdatedCache=lambda req: calls.append(1) or tree),
    )
    d._CACHE.clear()
    got = d._snapshot(win, fresh=True)
    names = [e.name for e in got]
    assert ("A video", "Hyperlink") in [
        (e.name, e.type) for e in got
    ]  # the link, not its heading
    assert names == [
        "Reels",
        "A video",
        "Video player",
        "Unmute",
        "Back",
    ]  # page items first, in order
    assert calls == [1]  # one call for the whole window
    assert d._texts(win, browser=True) == ["A video"]
    assert calls == [1]  # text came from the same fresh UIA read
    assert d._texts(win, browser=False) == []
    assert d._visible_dialogs(win) == {"Confirm dialog"}
    assert calls == [1]


def test_glide_uses_elapsed_time_and_finishes_at_exact_target(monkeypatch):
    clock = [0.0]
    points = []

    def sleep(seconds):
        # Simulate Windows rounding each sleep to a 16 ms scheduling interval.
        clock[0] += max(seconds, 0.016)

    def cursor_pos(point):
        point[0], point[1] = 100, 100

    monkeypatch.setattr(d.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(d.time, "sleep", sleep)
    monkeypatch.setattr(
        d,
        "_user32",
        NS(GetCursorPos=cursor_pos, SetCursorPos=lambda x, y: points.append((x, y))),
    )
    monkeypatch.setattr(d, "CURSOR", {})
    d._glide(220, 100)
    assert len(points) > 5  # still animated, rather than one immediate jump
    assert any(y < 100 for _, y in points)  # the curved flight remains
    assert points[-1] == (220, 100)
    assert d.CURSOR == {"state": "flying", "x": 220, "y": 100}
    assert 0.165 <= clock[0] < 0.20


def test_visible_dialogs_fall_back_for_stale_or_partial_observations(monkeypatch):
    win = NS(NativeWindowHandle=9)
    monkeypatch.setattr(d, "_CACHE", {9: (0.0, [], [], {"Old"})})
    monkeypatch.setattr(d.time, "monotonic", lambda: 3.0)
    monkeypatch.setattr(d, "_dialogs", lambda w: {"Live dialog"})
    assert d._visible_dialogs(win) == {"Live dialog"}
    d._CACHE[9] = (3.0, [], [], None)
    assert d._visible_dialogs(win) == {"Live dialog"}


@pytest.mark.parametrize("interruption", ["esc", "mouse", "focus"])
def test_active_cursor_flight_stops_before_mouse_input(monkeypatch, interruption):
    from igris.server import pilot_mode as p

    clock = [0.0]
    pointer = [100, 100]
    foreground = [1]
    injected = []
    stop = p._Stop()

    def cursor_pos(point):
        point[0], point[1] = pointer

    def move(x, y):
        pointer[:] = x, y

    def sleep(seconds):
        clock[0] += max(seconds, 0.016)
        if interruption == "esc":
            stop.why = "You pressed Esc twice, so I stopped."
        elif interruption == "mouse":
            pointer[0] += 100
        else:
            foreground[0] = 2

    monkeypatch.setattr(d, "GLIDE", True)
    monkeypatch.setattr(d.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(d.time, "sleep", sleep)
    monkeypatch.setattr(p, "_cursor_pos", lambda: tuple(pointer))
    monkeypatch.setattr(
        d,
        "_user32",
        NS(
            GetCursorPos=cursor_pos,
            SetCursorPos=move,
            GetForegroundWindow=lambda: foreground[0],
            mouse_event=lambda *a: injected.append(a),
        ),
    )
    token = p._INPUT_STOP.set(stop)
    try:
        result = d.click_at(240, 100, hwnd=1)
    finally:
        p._INPUT_STOP.reset(token)
    assert result == stop.why and result
    assert injected == []
    assert clock[0] < 0.05


def test_changed_target_prevents_button_down(monkeypatch):
    pointer = [0, 0]
    sent = []

    def get_pos(point):
        point[0], point[1] = pointer

    def set_pos(x, y):
        pointer[:] = x, y

    monkeypatch.setattr(d, "GLIDE", False)
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    monkeypatch.setattr(
        d,
        "_user32",
        NS(
            GetCursorPos=get_pos,
            SetCursorPos=set_pos,
            GetForegroundWindow=lambda: 1,
            mouse_event=lambda *a: sent.append(a),
        ),
    )
    assert "target changed" in d.click_at(55, 65, hwnd=1, validate=lambda: False)
    assert sent == []


def test_keys_do_not_fall_back_to_an_unrelated_window(monkeypatch):
    monkeypatch.setattr(d, "_window", lambda app: None)
    sent = []
    monkeypatch.setattr(d, "press", lambda *args: sent.append(args))
    assert "target window is gone" in d.execute(
        "keys", {"app": "Closed synthetic app", "keys": "enter"}
    )
    assert sent == []


def test_target_revalidation_rejects_moved_or_replaced_element(monkeypatch):
    import uiautomation as auto

    expected = d._El("Apply", "Button", 100, 80, False)
    ctrl = NS(
        ControlTypeName="ButtonControl",
        Name="Apply",
        BoundingRectangle=NS(left=80, top=60, right=120, bottom=100),
        GetParentControl=lambda: None,
    )
    monkeypatch.setattr(auto, "ControlFromPoint", lambda x, y: ctrl)
    assert d._target_at(expected)
    ctrl.Name = "Delete"
    assert not d._target_at(expected)
    ctrl.Name = "Apply"
    ctrl.BoundingRectangle.left += 100
    ctrl.BoundingRectangle.right += 100
    assert not d._target_at(expected)


def test_cancelled_typing_does_not_inject_next_character(monkeypatch):
    from igris.server import pilot_mode as p

    stop = p._Stop()
    events = []

    def send(count, buf, size):
        events.append(count)
        return count

    def sleep(seconds):
        stop.why = "You pressed Esc twice, so I stopped."

    monkeypatch.setattr(d, "GLIDE", False)
    monkeypatch.setattr(d.time, "sleep", sleep)
    monkeypatch.setattr(p, "_cursor_pos", lambda: (20, 30))
    monkeypatch.setattr(d, "_user32", NS(GetForegroundWindow=lambda: 1, SendInput=send))
    token = p._INPUT_STOP.set(stop)
    try:
        assert d.type_text("abc", 1, (20, 30)) == stop.why
    finally:
        p._INPUT_STOP.reset(token)
    assert events == [2]  # first Unicode key-down/up pair, nothing else


def test_unicode_input_pairs_and_incomplete_delivery(monkeypatch):
    events = []

    def send(count, inputs, size):
        events.extend((entry.u.ki.wScan, entry.u.ki.dwFlags) for entry in inputs)
        return count

    monkeypatch.setattr(d, "GLIDE", False)
    monkeypatch.setattr(d.time, "sleep", lambda _: None)
    monkeypatch.setattr(d, "_user32", NS(GetForegroundWindow=lambda: 1, SendInput=send))
    assert d.type_text("A😀", 1, (20, 30)) is None
    assert events == [
        (65, 4),
        (65, 6),
        (0xD83D, 4),
        (0xD83D, 6),
        (0xDE00, 4),
        (0xDE00, 6),
    ]
    monkeypatch.setattr(d._user32, "SendInput", lambda *args: 0)
    assert "did not accept" in d.type_text("A", 1, (20, 30))


def test_typing_refuses_changed_focus_and_releases_partial_pair(monkeypatch):
    from igris.server import pilot_mode as p

    events = []
    stop = p._Stop()
    monkeypatch.setattr(d, "GLIDE", False)
    monkeypatch.setattr(d.time, "sleep", lambda _: None)
    monkeypatch.setattr(p, "_cursor_pos", lambda: (20, 30))

    def send(count, inputs, size):
        events.append(count)
        return 1

    monkeypatch.setattr(d, "_user32", NS(GetForegroundWindow=lambda: 1, SendInput=send))
    token = p._INPUT_STOP.set(stop)
    try:
        assert "did not accept" in d.type_text("AB", 1, (20, 30))
        assert events == [2, 1]  # release the partial key pair and stop
        stop.why = ""
        events.clear()
        assert "focused field changed" in d.type_text("AB", 1, (20, 30), lambda: False)
        assert events == []
        assert stop.why
    finally:
        p._INPUT_STOP.reset(token)


# -- 2. numbered items ---------------------------------------------------------------
def test_numbered_item_is_rechecked_and_refused_when_it_moved(monkeypatch):
    win = NS(NativeWindowHandle=7)
    reels = d._El("Reels", "Hyperlink", 100, 40, False)
    d._SHOWN[7] = [reels, d._El("Reels", "Hyperlink", 300, 400, False)]  # two namesakes
    monkeypatch.setattr(
        d,
        "_snapshot",
        lambda w, fresh=False: [reels, d._El("Reels", "Hyperlink", 300, 400, False)],
    )
    el, why = d._numbered(win, 2)
    assert (el.x, el.y) == (
        300,
        400,
    ) and not why  # the second one, not the first namesake
    monkeypatch.setattr(d, "_snapshot", lambda w, fresh=False: [reels])  # it went away
    el, why = d._numbered(win, 2)
    assert el is None and "no longer there" in why
    assert "no item #9" in d._numbered(win, 9)[1]


def test_click_reports_whether_the_page_changed(monkeypatch):
    pages = iter(
        [
            [d._El("Unmute", "Button", 5, 5, False)],
            [d._El("Mute", "Button", 5, 5, False)],
        ]
    )
    monkeypatch.setattr(d, "_window", lambda app: NS(NativeWindowHandle=1, Name="Edge"))
    monkeypatch.setattr(d, "_snapshot", lambda w, fresh=False: next(pages))
    monkeypatch.setattr(d, "focus", lambda h: True)
    monkeypatch.setattr(d, "click_at", lambda *a, **k: None)
    monkeypatch.setattr(d, "_dialogs", lambda w: set())
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    assert "; the page changed" in d.execute("click", {"name": "Unmute", "at": [5, 5]})
    # a slow page: unchanged on the first looks, changed by the third
    pages = iter(
        [[d._El("Issues", "Button", 5, 5, False)]] * 3
        + [[d._El("New issue", "Button", 5, 5, False)]]
    )
    assert "; the page changed" in d.execute("click", {"name": "Issues", "at": [5, 5]})
    pages = iter([[d._El("Play", "Button", 5, 5, False)]] * 6)  # before + 5 looks
    assert "nothing on the page changed" in d.execute(
        "click", {"name": "Play", "at": [5, 5]}
    )


# -- 3. task-only context, 4. repeat guard and checked done ----------------------------
def _brain(monkeypatch, replies, results):
    seen, ran = [], []

    def fake_stream(convo, own_browser=True, model=None, effort=None):
        seen.append([dict(m) for m in convo])
        return (yield from ()) or replies.pop(0)

    monkeypatch.setattr(b, "_chat_stream", fake_stream)
    monkeypatch.setattr(b, "_prefetch", lambda *a, **k: None)
    monkeypatch.setattr(b, "desktop_control_enabled", lambda: True)
    monkeypatch.setattr(
        b,
        "_run_tool",
        lambda conv, name, args, said="": ran.append(name) or results.pop(0),
    )
    return seen, ran


def _call(name, args):
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": "1",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
        ],
    }


HISTORY = [
    {"role": "system", "content": "You are Igris."},
    {"role": "user", "content": "Click on Reels"},
    {
        "role": "assistant",
        "content": "Opening Reels now, sir.",
    },  # never done: must not leak
    {"role": "user", "content": "Unmute the reel"},
]


def test_pc_task_gets_the_task_and_earlier_words_not_the_old_chat(monkeypatch):
    done = {"role": "assistant", "content": "Unmuted."}
    seen, _ = _brain(
        monkeypatch, [done, done], []
    )  # a no-tool "Unmuted." is sent back once
    list(b.reply_events("t", HISTORY))
    text = json.dumps(seen[0])
    assert "Opening Reels now" not in text  # the old claimed-but-not-done reply is gone
    assert "Click on Reels" in text and "Unmute the reel" in text  # the words stay
    assert seen[0][-2]["role"] == "user" and seen[0][-2]["content"] == "Unmute the reel"


def test_chat_question_keeps_the_conversation(monkeypatch):
    seen, _ = _brain(monkeypatch, [{"role": "assistant", "content": "Paris."}], [])
    list(
        b.reply_events(
            "t",
            [
                *HISTORY[:3],
                {"role": "user", "content": "What is the capital of France?"},
            ],
        )
    )
    assert "Opening Reels now" in json.dumps(seen[0])


def test_an_action_that_changed_nothing_is_not_repeated_and_done_is_checked(
    monkeypatch,
):
    click = _call("desktop_click", {"id": 3, "app": "Edge"})
    replies = [
        click,
        click,
        {"role": "assistant", "content": "Done."},
        {"role": "assistant", "content": "It didn't unmute."},
    ]
    seen, ran = _brain(
        monkeypatch,
        replies,
        ["Clicked “Unmute” in Edge, but nothing on the page changed."],
    )
    out = "".join(x for x in b.reply_events("t", HISTORY) if isinstance(x, str))
    assert ran == ["desktop_click"]  # the identical second click was refused, not run
    assert "Skipped: you already did exactly this" in json.dumps(seen[2])
    assert "changed nothing on the page" in json.dumps(seen[3])  # "Done." was checked
    assert "Done." not in out and "didn't unmute" in out


def test_two_dead_clicks_in_a_row_stop_the_click_spray(monkeypatch):
    replies = [_call("desktop_click", {"id": n, "app": "Edge"}) for n in (1, 2)]
    chats = []

    def fake_chat(convo, tools=True, **kw):
        chats.append({"convo": convo, "tools": tools})
        return {"role": "assistant", "content": "Those clicks did nothing."}

    seen, ran = _brain(
        monkeypatch,
        replies,
        ["Clicked 'x' in Edge, but nothing on the page changed."] * 2,
    )
    monkeypatch.setattr(b, "_chat", fake_chat)
    out = "".join(x for x in b.reply_events("t", HISTORY) if isinstance(x, str))
    assert ran == ["desktop_click", "desktop_click"]  # no third click was tried
    assert len(seen) == 2  # the model stopped instead of spinning on dead clicks
    assert len(chats) == 1 and chats[0]["tools"] is False
    assert "Two desktop clicks in a row changed nothing" in json.dumps(
        chats[0]["convo"]
    )
    assert out == "Those clicks did nothing."


def test_a_json_style_bare_call_runs_instead_of_being_spoken(monkeypatch):
    monkeypatch.setattr(b, "desktop_control_enabled", lambda: True)
    calls = b._bare_call('desktop_elements {"app":"Edge"}')
    assert calls and calls[0]["function"] == {
        "name": "desktop_elements",
        "arguments": '{"app":"Edge"}',
    }
    assert b._bare_call("desktop_elements {not json}") == []


def test_headings_and_the_browsers_close_button():
    assert d._RISKY.search("Close") and d._RISKY.search("Close tab")
    assert not d._RISKY.search("Close friends") and not d._RISKY.search(
        "Closed captions"
    )


def test_a_short_follow_up_reads_the_page_only_when_it_names_something_there(
    monkeypatch,
):
    monkeypatch.setattr(b, "desktop_control_enabled", lambda: True)
    page = '{"elements": ["#1 TabItem Issues", "#2 TabItem Pull requests"]}'
    monkeypatch.setattr(b, "_run_tool", lambda conv, name, args, said="": page)
    assert "Pull requests" in b._prefetch(
        "t", "Now the pull requests", "Open the issues tab"
    )
    assert "Pull requests" in b._prefetch("t", "Open the issues tab")
    assert b._prefetch("t", "open chrome") is None  # launching, not about its page
    assert b._prefetch("t", "a joke please", "Open the issues tab") is None


def test_a_call_written_as_text_is_never_spoken(monkeypatch):
    said = 'desktop_click {"id": 15, "app": "Edge"} Done.'
    first = {**_call("desktop_click", {"id": 15, "app": "Edge"}), "content": said[:39]}
    replies = [first, {"role": "assistant", "content": said}]

    def fake_stream(convo, own_browser=True, model=None, effort=None):
        msg = replies.pop(0)
        for i in range(0, len(msg["content"]), 7):  # streamed in small pieces
            yield msg["content"][i : i + 7]
        return msg

    monkeypatch.setattr(b, "_chat_stream", fake_stream)
    monkeypatch.setattr(b, "_prefetch", lambda *a, **k: None)
    monkeypatch.setattr(b, "desktop_control_enabled", lambda: True)
    monkeypatch.setattr(
        b, "_run_tool", lambda *a, **k: "Clicked “Unmute” in Edge; the page changed."
    )
    out = "".join(x for x in b.reply_events("t", HISTORY) if isinstance(x, str))
    assert "desktop_click" not in out and "Done." in out


def test_a_round_where_one_click_worked_is_not_doubted(monkeypatch):
    two = _call("desktop_click", {"id": 12, "app": "Edge"})
    two["tool_calls"].append(
        {
            "id": "2",
            "type": "function",
            "function": {"name": "desktop_click", "arguments": '{"id": 13}'},
        }
    )
    results = [
        "Clicked “History” in Edge; the page changed.",
        "Clicked “History” in Edge, but nothing on the page changed.",
    ]
    seen, ran = _brain(
        monkeypatch, [two, {"role": "assistant", "content": "Opened History."}], results
    )
    out = "".join(x for x in b.reply_events("t", HISTORY) if isinstance(x, str))
    assert out == "Opened History." and len(seen) == 2  # spoken, not sent back to check


def test_a_click_that_opens_a_dialog_says_so(monkeypatch):
    opened = iter([set(), {"Open"}])
    monkeypatch.setattr(d, "_window", lambda app: NS(NativeWindowHandle=1, Name="Edge"))
    monkeypatch.setattr(
        d, "_snapshot", lambda w, fresh=False: [d._El("Reel", "Button", 5, 5, False)]
    )
    monkeypatch.setattr(d, "_dialogs", lambda w: next(opened))
    monkeypatch.setattr(d, "focus", lambda h: True)
    monkeypatch.setattr(d, "click_at", lambda *a, **k: None)
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    got = d.execute("click", {"name": "Reel", "at": [5, 5]})
    assert "“Open” opened over the page" in got and "esc" in got


def test_the_users_words_point_at_the_item_they_name(monkeypatch):
    monkeypatch.setattr(b, "desktop_control_enabled", lambda: True)
    page = (
        '{"elements": ["#4 Hyperlink Reels", "#32 Button Reel", "#33 Heading Reels"]}'
    )
    monkeypatch.setattr(b, "_run_tool", lambda conv, name, args, said="": page)
    got = b._prefetch("t", "Click on Reels")
    assert (
        "name these items exactly: #4 Hyperlink Reels." in got
    )  # not "Reel", not the heading


# -- vision fallback: numbered tags on a screenshot ------------------------------------
def _point_setup(monkeypatch, reply, items):
    from PIL import Image, ImageGrab

    from igris.server import vision_mode

    sent = {}
    monkeypatch.setattr(d, "_snapshot", lambda w, fresh=False, unnamed=False: items)
    monkeypatch.setattr(d, "focus", lambda h: True)
    monkeypatch.setattr(d, "_input_blocked", lambda *a, **k: "")
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    monkeypatch.setattr(
        ImageGrab, "grab", lambda bbox=None: Image.new("RGB", (400, 300))
    )
    monkeypatch.setattr(
        vision_mode, "look", lambda img, q, **k: sent.update(k) or reply
    )
    return NS(
        NativeWindowHandle=1,
        Name="Edge",
        BoundingRectangle=NS(left=0, top=0, right=400, bottom=300),
    ), sent


def test_the_tag_the_model_reads_maps_to_that_controls_exact_spot(monkeypatch):
    monkeypatch.delenv("IGRIS_SCREEN_CLOUD_VISION", raising=False)
    items = [
        d._El("Search", "Edit", 50, 20, False),
        d._El("", "Button", 380, 20, False),
    ]
    win, sent = _point_setup(monkeypatch, "2", items)
    assert d._locate(win, "the bell icon") == items[1]  # tag 2: an icon with no name
    # Local-only unless the owner explicitly opts in to cloud screen vision.
    assert sent["local"] is True and sent["allow_cloud"] is False
    assert sent["prefer"] == "nano-omni"
    win, _ = _point_setup(monkeypatch, "NONE", items)
    assert d._locate(win, "a unicorn") is None
    win, _ = _point_setup(monkeypatch, "7", items)  # a tag that doesn't exist
    assert d._locate(win, "x") is None


def test_cloud_screen_vision_requires_explicit_opt_in(monkeypatch):
    items = [d._El("", "Button", 380, 20, False)]
    monkeypatch.delenv("IGRIS_SCREEN_CLOUD_VISION", raising=False)
    win, sent = _point_setup(monkeypatch, "1", items)
    assert d._locate(win, "the bell icon") is items[0]
    assert sent["local"] is True and sent["allow_cloud"] is False
    monkeypatch.setenv("IGRIS_SCREEN_CLOUD_VISION", "1")
    win, sent = _point_setup(monkeypatch, "1", items)
    assert d._locate(win, "the bell icon") is items[0]
    assert sent["local"] is True and sent["allow_cloud"] is True


def test_pointing_sends_no_picture_of_a_password_and_risky_targets_still_ask(
    monkeypatch,
):
    win, _ = _point_setup(monkeypatch, "1", [d._El("Password", "Edit", 5, 5, True)])
    assert "password" in d._point(win, "Edge", {"target": "the login button"})
    win, _ = _point_setup(monkeypatch, "1", [d._El("", "Button", 5, 5, False)])
    got = d._point(win, "Edge", {"target": "the delete icon"})
    assert isinstance(got, dict) and "confirm" in got and got["args"]["at"] == [5, 5]


def test_look_tries_the_preferred_model_first(monkeypatch):
    from igris.server import vision_mode as v

    tried = []
    monkeypatch.setattr(v, "jpeg_b64", lambda s: s)
    monkeypatch.setattr(
        "igris.server.cloud_router._load_keys",
        lambda: {"NVIDIA_API_KEY": "k", "OPENROUTER_API_KEY": "k"},
    )
    monkeypatch.setattr(v, "_DOWN", {})

    def post(url, **kw):
        tried.append(kw["json"]["model"])
        raise RuntimeError("offline")

    monkeypatch.setattr(v.httpx, "post", post)
    assert v.look("x", "q", prompt="p", local=False, prefer="nano-omni") == ""
    assert "nano-omni" in tried[0] and len(tried) == len(v.CLOUD)


def test_voice_id_lets_a_short_yes_in_a_long_silent_clip_through(monkeypatch, tmp_path):
    import numpy as np

    from igris import voice_id

    monkeypatch.setattr(voice_id, "active", lambda: True)
    monkeypatch.setattr(voice_id, "MODEL", tmp_path / "model.onnx")
    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "owner.npy")
    voice_id.MODEL.write_bytes(b"test")
    np.save(voice_id.PRINT, np.array([1.0, 0.0]))
    monkeypatch.setattr(voice_id, "embed", lambda a: np.zeros(2))
    monkeypatch.setattr(voice_id, "_owner", lambda: np.zeros(2))
    rng = np.random.default_rng(0)
    yes = np.concatenate([np.zeros(16000), rng.normal(0, 0.3, 6400), np.zeros(8000)])
    assert voice_id.score(yes.astype(np.float32)) is None  # 0.4 s of voice: not judged
    talk = rng.normal(0, 0.3, 32000).astype(np.float32)  # 2 s of voice: judged
    assert voice_id.score(talk) == 0.0


def test_a_text_box_named_post_is_typed_into_but_a_post_button_waits_for_yes(
    monkeypatch,
):
    els = [
        d._El("Post body text field", "Edit", 5, 5, False),
        d._El("Post", "Button", 9, 9, False),
    ]
    monkeypatch.setattr(d, "_window", lambda app: NS(NativeWindowHandle=1, Name="Edge"))
    monkeypatch.setattr(d, "_snapshot", lambda w, fresh=False: els)
    monkeypatch.setattr(d, "aim", lambda el: None)
    monkeypatch.setattr(d, "execute", lambda action, payload: f"did {payload['name']}")
    assert d.run("desktop_click", {"name": "Post body text field"}, "") == (
        "did Post body text field"
    )
    assert "confirm" in d.run("desktop_click", {"name": "Post"}, "")


def test_the_active_window_is_never_igris_own():
    import ctypes

    fg = ctypes.windll.user32.GetForegroundWindow()
    front = d._front()
    assert front and not d._ours(front) or front == fg
