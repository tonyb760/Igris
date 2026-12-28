"""Streaming voice events, concurrent Talon orchestration and cancellation."""

from __future__ import annotations

import logging
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from igris.streaming_voice import (
    Intent,
    StreamingVoiceController,
    VoiceCommandQueue,
    classify_intent,
    is_cancel_phrase,
    is_low_risk_command,
)


class FakeClock:
    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def _types(actions):
    return [a.type for a in actions]


def _dispatches(actions):
    return [a for a in actions if a.type == "dispatch"]


def test_classification_distinguishes_intents():
    assert classify_intent("open Notepad").kind is Intent.LOW_RISK
    assert classify_intent("open").kind is Intent.INCOMPLETE
    assert classify_intent("click").kind is Intent.INCOMPLETE
    assert classify_intent("open Notepad and").kind is Intent.INCOMPLETE
    assert classify_intent("that one").kind is Intent.UNCERTAIN
    assert classify_intent("delete all files").kind is Intent.SENSITIVE
    assert classify_intent("stop talking please").kind is Intent.CANCELLATION
    assert classify_intent("no, open Excel instead").kind is Intent.CORRECTION
    follow = classify_intent("and open Calculator", follow_up=True)
    assert follow.kind is Intent.FOLLOW_UP
    assert classify_intent("yes").kind is Intent.INSTRUCTION
    assert is_low_risk_command("launch calculator.")
    assert not is_low_risk_command("open Excel and send")
    assert is_cancel_phrase("cancel that")
    assert not is_cancel_phrase("stop the music")


def test_partial_transcript_revisions_do_not_replay_actions():
    controller = StreamingVoiceController(clock=FakeClock())
    first = controller.partial("open", utterance_id="u1")
    assert not _dispatches(first)
    assert any(a.type == "hold" and a.intent == "incomplete" for a in first)

    middle = controller.partial("open Note", utterance_id="u1")
    assert not _dispatches(middle)
    assert any(a.type == "plan" for a in middle)

    plan = controller.partial("open Notepad", utterance_id="u1")
    assert not _dispatches(plan)  # speculative planning only until stable/final
    assert any(a.type == "plan" for a in plan)

    stable = controller.partial("open Notepad", utterance_id="u1", stable=True)
    dispatched = _dispatches(stable)
    assert len(dispatched) == 1 and dispatched[0].speculative
    assert dispatched[0].text == "open Notepad"

    duplicate = controller.partial("open Notepad", utterance_id="u1", stable=True)
    assert "suppress" in _types(duplicate)
    assert not _dispatches(duplicate)

    revised = controller.partial("open Calculator", utterance_id="u1", stable=True)
    assert not _dispatches(revised)  # no replay or second speculative action
    assert any(a.type == "hold" for a in revised)

    final = controller.final("open Calculator", utterance_id="u1")
    assert any(a.type == "cancel" and a.reason == "transcript changed" for a in final)
    final_dispatches = _dispatches(final)
    assert [a.text for a in final_dispatches] == ["open Calculator"]
    assert all(not a.speculative for a in final_dispatches)


def test_duplicate_transcription_events_are_suppressed():
    controller = StreamingVoiceController(clock=FakeClock())
    first = controller.final("open Notepad", utterance_id="u1")
    assert len(_dispatches(first)) == 1
    again = controller.final("open Notepad", utterance_id="u1")
    assert [a.type for a in again] == ["suppress"]
    assert "duplicate" in again[0].reason

    # Identical final events without an id in the duplicate window are also ignored.
    controller2 = StreamingVoiceController(clock=FakeClock())
    assert len(_dispatches(controller2.final("open Notepad"))) == 1
    dup = controller2.final("open Notepad")
    assert [a.type for a in dup] == ["suppress"]

    # Duplicate partial event never schedules a second speculative dispatch.
    controller3 = StreamingVoiceController(clock=FakeClock())
    p1 = controller3.partial("open Notepad", utterance_id="p", stable=True)
    p2 = controller3.partial("open Notepad", utterance_id="p", stable=True)
    assert len(_dispatches(p1)) == 1
    assert [a.type for a in p2] == ["suppress"]


def test_multiple_sequential_instructions_dispatch_in_order_on_one_worker():
    result = classify_intent("open Notepad. open Calculator")
    assert result.kind is Intent.LOW_RISK
    assert result.commands == ("open Notepad", "open Calculator")

    controller = StreamingVoiceController(clock=FakeClock())
    actions = controller.final("open Notepad. open Calculator", utterance_id="seq")
    dispatches = _dispatches(actions)
    assert [a.text for a in dispatches] == ["open Notepad", "open Calculator"]

    events = []
    active = 0
    active_lock = threading.Lock()

    def executor(job):
        nonlocal active
        with active_lock:
            active += 1
            assert active == 1  # one authoritative execution owner
            events.append(("start", job.text))
        time.sleep(0.01)
        with active_lock:
            events.append(("end", job.text))
            active -= 1

    queue = VoiceCommandQueue(executor)
    try:
        queue.submit("open Notepad", command_id=dispatches[0].command_id)
        queue.submit("open Calculator", command_id=dispatches[1].command_id)
        assert queue.wait_idle(2)
        assert events == [
            ("start", "open Notepad"),
            ("end", "open Notepad"),
            ("start", "open Calculator"),
            ("end", "open Calculator"),
        ]
    finally:
        queue.close()


def test_spoken_stop_intent_cancels_active_and_clears_pending():
    controller = StreamingVoiceController(clock=FakeClock())
    actions = controller.final("cancel that", utterance_id="u-stop")
    assert any(a.type == "cancel" and a.reason == "cancellation" for a in actions)
    assert not _dispatches(actions)

    stop_calls = []
    release = threading.Event()

    def executor(job):
        release.wait(1)

    def stop_cb(job, reason):
        stop_calls.append((job.text, reason))

    queue = VoiceCommandQueue(executor, stop_callback=stop_cb)
    try:
        first = queue.submit("open Notepad")
        second = queue.submit("open Calculator")
        assert first.started.wait(1)
        pending, active = queue.cancel_all("cancellation")
        assert pending == 1 and active is True
        assert first.cancelled and second.cancelled
        assert stop_calls == [("open Notepad", "cancellation")]
        release.set()
        assert queue.wait_idle(2)
    finally:
        release.set()
        queue.close()


def test_correction_before_execution_invalidates_speculative_command():
    controller = StreamingVoiceController(clock=FakeClock())
    spec = controller.partial("open Notepad", utterance_id="u1", stable=True)
    assert [a.text for a in _dispatches(spec)] == ["open Notepad"]

    actions = controller.final("no, open Excel instead", utterance_id="u1")
    assert any(
        a.type == "cancel"
        and a.reason == "correction"
        and a.text == "no, open Excel instead"
        for a in actions
    )
    corrected = _dispatches(actions)
    assert [a.text for a in corrected] == ["open Excel"]
    assert all(not a.speculative for a in corrected)


def test_correction_during_execution_stops_active_then_runs_replacement():
    controller = StreamingVoiceController(clock=FakeClock())
    stops = []
    events = []
    notepad_started = threading.Event()
    release = threading.Event()

    def executor(job):
        events.append(("start", job.text))
        if job.text == "open Notepad":
            notepad_started.set()
            while not job.cancelled and not release.is_set():
                time.sleep(0.005)
            events.append(("stopped" if job.cancelled else "finished", job.text))
        else:
            events.append(("done", job.text))

    def stop_cb(job, reason):
        stops.append((job.text, reason))

    queue = VoiceCommandQueue(executor, stop_callback=stop_cb)
    try:
        spec = controller.partial("open Notepad", utterance_id="u1", stable=True)
        for action in _dispatches(spec):
            queue.submit(action.text, command_id=action.command_id)
        assert notepad_started.wait(1)
        assert queue.active is not None

        actions = controller.final("no, open Excel instead", utterance_id="u1")
        for action in actions:
            if action.type == "cancel":
                queue.cancel_all(action.reason)
            elif action.type == "dispatch":
                queue.submit(
                    action.text,
                    command_id=action.command_id,
                    speculative=action.speculative,
                    sensitive=action.sensitive,
                )
        assert queue.wait_idle(2)
        assert stops == [("open Notepad", "correction")]
        assert events == [
            ("start", "open Notepad"),
            ("stopped", "open Notepad"),
            ("start", "open Excel"),
            ("done", "open Excel"),
        ]
    finally:
        release.set()
        queue.close()


def test_sensitive_instruction_followed_by_cancellation_never_dispatches():
    controller = StreamingVoiceController(clock=FakeClock())
    partial = controller.partial(
        "delete all files in Downloads", utterance_id="s1", stable=True
    )
    assert not _dispatches(partial)
    assert any(a.type == "hold" and a.sensitive for a in partial)

    cancelled = controller.final("cancel", utterance_id="s1")
    assert any(a.type == "cancel" and a.reason == "cancellation" for a in cancelled)
    assert not _dispatches(cancelled)

    # Finalised sensitive instructions only dispatch on final and are flagged for
    # the existing Permission Center / confirmation flow.
    final = controller.final("delete all files in Downloads", utterance_id="s2")
    sent = _dispatches(final)
    assert len(sent) == 1 and sent[0].sensitive and not sent[0].speculative


def test_assistant_speech_feedback_is_suppressed_but_user_commands_pass():
    clock = FakeClock()
    controller = StreamingVoiceController(clock=clock)
    controller.assistant_said("I have opened Notepad for you.", at=clock.now)

    echo_partial = controller.partial(
        "I have opened Notepad for you", utterance_id="e1"
    )
    assert [a.type for a in echo_partial] == ["suppress"]
    echo_final = controller.final("I have opened Notepad for you", utterance_id="e1")
    assert [a.type for a in echo_final] == ["suppress"]

    stop = controller.final("stop", utterance_id="e2")
    assert any(a.type == "cancel" for a in stop)
    command = controller.final("open Calculator", utterance_id="e3")
    assert [a.text for a in _dispatches(command)] == ["open Calculator"]

    clock.now += 30
    expired = controller.final("I have opened Notepad for you", utterance_id="e4")
    assert any(a.type == "dispatch" for a in expired)


def test_provider_interruption_closes_inflight_brain_stream(monkeypatch):
    from igris import igris_desktop as desktop

    class FakeMouth:
        def __init__(self):
            self.gen = 0
            self.voice_pref = {"language": "en-US", "reply_style": "short"}
            self.said_out = []
            self.hooks = []
            self.last_spoke = 0.0

        def add_cancel_hook(self, hook):
            self.hooks.append(hook)

        def say(self, text):
            self.said_out.append(text)

        def stop(self):
            self.gen += 1
            for hook in self.hooks:
                hook(self.gen)

    class FakeResponse:
        def __init__(self):
            self.closed = threading.Event()
            self.first_line = threading.Event()

        def raise_for_status(self):
            pass

        def iter_text(self):
            yield "First sentence. "
            self.first_line.set()
            self.closed.wait(3)
            if not self.closed.is_set():
                yield "Second sentence."

        def close(self):
            self.closed.set()

    class FakeContext:
        def __init__(self, response):
            self.response = response

        def __enter__(self):
            return self.response

        def __exit__(self, *args):
            self.response.close()
            return False

    response = FakeResponse()
    monkeypatch.setattr(desktop.httpx, "stream", lambda *a, **k: FakeContext(response))
    mouth = FakeMouth()
    brain = desktop.Brain(mouth)
    result = {}

    def run_ask():
        result["text"] = brain.ask("tell me something")

    worker = threading.Thread(target=run_ask, daemon=True)
    worker.start()
    assert response.first_line.wait(2)
    assert mouth.said_out
    spoken_before = list(mouth.said_out)

    mouth.stop()  # triggers Brain.cancel -> closes the active provider response
    worker.join(2)
    assert not worker.is_alive()
    assert response.closed.is_set()
    assert mouth.said_out == spoken_before
    assert not any("Second sentence" in text for text in mouth.said_out)
    assert brain.history == []
    assert isinstance(result.get("text"), str)


def test_execution_lock_released_after_voice_interruption(monkeypatch):
    from igris.server import pilot_mode as p

    seen = []
    started = threading.Event()

    def fake_drive(conv, said, run_tool):
        stop = p._Stop()
        p._ACTIVE_STOP = stop
        token = p._INPUT_STOP.set(stop)
        seen.append(stop)
        try:
            started.set()
            yield "working"
            while not stop.why:
                time.sleep(0.01)
            yield stop.why
        finally:
            p._INPUT_STOP.reset(token)
            if p._ACTIVE_STOP is stop:
                p._ACTIVE_STOP = None

    monkeypatch.setattr(p, "_drive", fake_drive)
    task = p.run("t", "do something", lambda *a: "")
    try:
        assert next(task) == "working"
        assert p._RUN.locked() and started.is_set()
        assert p.cancel_active(
            "Voice correction stopped the old command.", keep_on=True
        )
        assert list(task) == ["Voice correction stopped the old command."]
        assert not p._RUN.locked()
        assert p._ACTIVE_STOP is None
        assert p._INPUT_STOP.get() is None
        assert seen and seen[0].keep_on is True
    finally:
        task.close()
        if p._RUN.locked():
            p._RUN.release()


def test_pilot_cancel_route_keeps_talon_armed(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from igris.server import igris_brain as b
    from igris.server import pilot_mode as p

    calls = []

    def fake_cancel(reason, *, keep_on=False):
        calls.append((reason, keep_on))
        return True

    monkeypatch.setattr(p, "cancel_active", fake_cancel)
    app = FastAPI()
    app.include_router(b.igris_router)
    client = TestClient(app, base_url="http://127.0.0.1")
    response = client.post(
        "/v1/igris/pilot/cancel",
        json={"reason": "correction"},
        headers={"origin": "http://127.0.0.1:5173"},
    )
    assert response.status_code == 200
    assert response.json() == {"stopped": True, "on": p.STATE["on"]}
    assert calls == [("correction", True)]


def test_hear_dispatches_stable_low_risk_partial_and_emits_events(monkeypatch):
    from igris import igris_desktop as desktop

    monkeypatch.setenv("IGRIS_TALON_STREAMING", "1")
    monkeypatch.setenv("IGRIS_TALON_EARLY_OPEN", "1")
    app = Mock()
    app.pilot = "ready"
    app.hud_listening = False
    app.mouth.echo.return_value = False
    app.s = {"pause_s": 3.5, "listening": True}
    ears = object.__new__(desktop.Ears)
    ears.app = app
    events = []
    ears.on_voice_event = events.append
    monkeypatch.setattr(desktop.voice_id, "identify", lambda _: {"id": "demo"})
    now = [0.0]
    monkeypatch.setattr(desktop, "time", SimpleNamespace(time=lambda: now[0]))

    class Stream:
        def read(self, n):
            now[0] += 0.08
            time.sleep(0.001)
            return (np.zeros((n, 1), dtype=np.int16), False)

    stt = Mock()
    stt.transcribe.return_value = ([SimpleNamespace(text="open Notepad")], None)
    try:
        ears._hear(
            Stream(),
            stt,
            [np.ones(desktop.CHUNK, dtype=np.int16)],
            10,
            False,
        )
        app.brain.ask.assert_called_once_with("open Notepad", "demo")
        assert now[0] < 1.3
        event_types = [event.type for event in events]
        assert "partial" in event_types
        assert "plan" in event_types
        dispatch = next(event for event in events if event.type == "dispatch")
        assert dispatch.text == "open Notepad" and dispatch.speculative
    finally:
        queue_ = getattr(ears, "_voice_queue", None)
        if queue_ is not None:
            queue_.wait_idle(1)
            queue_.close()


def test_pilot_loop_triggers_stop_without_wake(monkeypatch):
    from igris import igris_desktop as desktop

    monkeypatch.setenv("IGRIS_TALON_STREAMING", "1")
    monkeypatch.setenv("IGRIS_TALON_EARLY_OPEN", "1")
    app = Mock()
    app.pilot = "ready"
    app.hud_listening = False
    app.mouth.echo.return_value = False
    app.mouth.speaking = False
    app.mouth.last_spoke = 0.0
    app.mouth.said = []
    app.mouth.voice_pref = {"language": "en-IN", "stt_accuracy": "fast"}
    app.s = {"pause_s": 3.5, "listening": True, "follow_up_s": 8}
    ears = object.__new__(desktop.Ears)
    ears.app = app
    ears.restart = threading.Event()
    events = []
    ears.on_voice_event = events.append
    monkeypatch.setattr(desktop.voice_id, "identify", lambda _: {"id": "demo"})
    monkeypatch.setattr(desktop.wake_word, "load", lambda: {"phrase": "Igris"})
    now = [10.0]
    monkeypatch.setattr(desktop, "time", SimpleNamespace(time=lambda: now[0]))
    monkeypatch.setattr(desktop.Ears, "burst_text", lambda *a, **k: "stop")
    monkeypatch.setattr(ears, "confirm_wake", lambda *a, **k: False)
    heard_calls = []

    def fake_hear(stream, stt, frames, noise, from_wake, lang_code="en"):
        heard_calls.append(from_wake)
        ears.restart.set()

    monkeypatch.setattr(ears, "_hear", fake_hear)

    class Stream:
        def __init__(self, values):
            self.values = list(values)

        def read(self, n):
            now[0] += 0.08
            value = self.values.pop(0) if self.values else 0
            time.sleep(0.001)
            return (np.full((n, 1), value, dtype=np.int16), False)

    stt = Mock()
    stt.transcribe.return_value = ([], None)
    # 4 loud frames produce a valid speech burst; 6 quiet frames end it.
    loud = [2000] * 4 + [0] * 6
    ears._loop(Stream(loud), object(), stt, "en", "base.en")
    assert heard_calls == [False]
    assert app.mouth.stop.called



def test_voice_diagnostics_omit_transcript_content(caplog):
    from igris import igris_desktop as desktop
    from igris.streaming_voice import VoiceAction

    secret = "my super secret voice phrase hunter2"
    ears = object.__new__(desktop.Ears)
    events = []
    ears.on_voice_event = events.append
    actions = [
        VoiceAction(
            "partial",
            text=secret,
            intent="low_risk",
            reason="partial",
            revision=2,
        ),
        VoiceAction("plan", text=secret, intent="instruction", reason="speculative"),
    ]
    with caplog.at_level(logging.INFO, logger="igris.desktop"):
        ears._observe_voice_actions(actions)
        ears._handle_voice_actions(
            [
                VoiceAction("final", text=secret, intent="instruction", revision=2),
                VoiceAction("suppress", text=secret, reason="assistant echo"),
                VoiceAction("hold", text=secret, reason="duplicate", intent="low_risk"),
                VoiceAction("confirm", text=secret, reason="final matches"),
            ],
            None,
        )
    assert events  # opt-in event API still receives the structured action
    assert secret not in caplog.text and "hunter2" not in caplog.text
    assert "Voice partial: intent=low_risk" in caplog.text
    assert "reason=assistant echo" in caplog.text
    assert "revision=2" in caplog.text

    def broken_callback(_action):
        raise ValueError(secret)

    ears.on_voice_event = broken_callback
    with caplog.at_level(logging.DEBUG, logger="igris.desktop"):
        ears._emit_voice_event(actions[0])
    assert secret not in caplog.text
    assert "ValueError" in caplog.text


def test_voice_queue_failure_log_omits_transcript_text(caplog):
    from igris.streaming_voice import VoiceCommandQueue

    secret = "send the password hunter2 to the secret address"
    failed = threading.Event()

    def executor(job):
        try:
            raise RuntimeError(secret)
        finally:
            failed.set()

    queue = VoiceCommandQueue(executor)
    try:
        with caplog.at_level(logging.WARNING, logger="igris.streaming_voice"):
            job = queue.submit(secret, command_id="cmd-secret-1", kind="sensitive")
            assert failed.wait(1)
            assert job.finished.wait(1)
    finally:
        queue.close()
    assert secret not in caplog.text and "hunter2" not in caplog.text
    assert "cmd-secret-1" in caplog.text
    assert "kind=sensitive" in caplog.text
    assert "RuntimeError" in caplog.text


def test_wake_and_burst_diagnostics_omit_transcript_content(caplog):
    from igris import igris_desktop as desktop

    secret = "open the confidential vault with code 998877"
    wake_cfg = {"phrase": "Igris", "aliases": ["igris"]}

    class Segment:
        def __init__(self, text):
            self.text = text

    class Stt:
        def transcribe(self, *args, **kwargs):
            return [Segment("Igris " + secret)], None

    with caplog.at_level(logging.INFO, logger="igris.desktop"):
        assert desktop.Ears.confirm_wake(
            Stt(), np.zeros(desktop.SR, dtype=np.float32), wake_cfg, "Igris " + secret
        )
        assert desktop.Ears.burst_text(
            Stt(), np.zeros(desktop.SR, dtype=np.float32), "Igris"
        ).strip()
    assert secret not in caplog.text and "998877" not in caplog.text
    assert "Wake confirmed (chars=" in caplog.text
    assert "Burst heard (chars=" in caplog.text
