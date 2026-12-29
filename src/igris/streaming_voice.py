"""Lightweight streaming voice intent, command queue and cancellation control.

This module is deterministic and has no microphone, audio or network dependencies.
It turns partial/final transcript events into classified intents, suppresses echo
and duplicate events, invalidates stale speculative work, and runs commands on one
ordered worker so the desktop voice path never launches competing execution threads.
"""

from __future__ import annotations

import collections
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

log = logging.getLogger("igris.streaming_voice")


class Intent(str, Enum):
    EMPTY = "empty"
    INCOMPLETE = "incomplete"
    CANCELLATION = "cancellation"
    CORRECTION = "correction"
    SENSITIVE = "sensitive"
    LOW_RISK = "low_risk"
    INSTRUCTION = "instruction"
    FOLLOW_UP = "follow_up"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True)
class IntentResult:
    kind: Intent
    text: str
    commands: tuple[str, ...] = ()
    sensitive: bool = False
    low_risk: bool = False
    reason: str = ""

    @property
    def complete(self) -> bool:
        return self.kind not in (
            Intent.EMPTY,
            Intent.INCOMPLETE,
            Intent.UNCERTAIN,
            Intent.CANCELLATION,
        )


@dataclass(frozen=True)
class VoiceAction:
    """One event or control action emitted by the streaming controller."""

    type: str
    text: str = ""
    intent: str = ""
    utterance_id: str = ""
    command_id: str = ""
    revision: int = 0
    speculative: bool = False
    sensitive: bool = False
    reason: str = ""


# -- pure classification -------------------------------------------------------------

_LOW_RISK = re.compile(
    r"^(?:please\s+)?(?:open|launch|start)\s+(?:the\s+)?"
    r"(?:notepad|calculator|snipping tool|excel|chrome)(?:\s+app)?(?:\s+please)?[.!]?$",
    re.I,
)

_CANCEL = re.compile(
    r"^\W*(?:please\s+)?(?:"
    r"(?:stop|quit)(?:\s+(?:talking|speaking|listening|acting|that|this|it|"
    r"now|please|talon|pilot))*"
    r"|cancel(?:\s+(?:that|this|it|now))*"
    r"|never\s*mind|abort|wait(?:\s+(?:a\s+)?(?:minute|moment|second|please))*"
    r"|enough|quiet|shut\s+up|ruko|bas|chup"
    r")\W*$",
    re.I,
)

_CORRECTION_START = re.compile(
    r"^\W*(?:no|nope|actually|wait|sorry|i\s+meant|i\s+mean|make\s+that|"
    r"change\s+(?:that|it)\s+to|rather|instead|not)\b[\s,]*",
    re.I,
)
_CORRECTION_INSTEAD = re.compile(r"\binstead\b", re.I)
_CORRECTION_TAIL = re.compile(r"\s+(?:instead|please)\b[.!?]*$", re.I)

_SENSITIVE = re.compile(
    r"\b(?:delete|remove|erase|wipe|format|reset|uninstall|overwrite|shred|"
    r"destroy|drop\s+table|truncate|shut\s*down|shutdown|restart|reboot|"
    r"hibernate|log\s*off|sign\s*out|discard|send|submit|post|publish|"
    r"e-?mail|mail|message|reply|transfer|pay|payment|purchase|buy|checkout|"
    r"order|book|upload|share|install|execute|run\s+(?:a\s+)?script|"
    r"registry|regedit|change\s+password|disable\s+(?:firewall|defender|antivirus)|"
    r"grant\s+permission|close\s+without\s+saving|don'?t\s+save)\b",
    re.I,
)

_TRAILING_INCOMPLETE = {
    "and",
    "then",
    "or",
    "but",
    "to",
    "the",
    "a",
    "an",
    "with",
    "for",
    "of",
    "in",
    "on",
    "at",
    "please",
    "um",
    "uh",
}
_BARE_VERB = re.compile(
    r"^(?:please\s+)?(?:open|launch|start|close|quit|click|press|type|scroll|"
    r"read|search|use|tell|send|delete|remove|make|set|go|switch|turn|find|"
    r"show|move|copy|paste|save|cut|select|drag|wait)\s*$",
    re.I,
)
_VAGUE = re.compile(
    r"^(?:(?:uh+|um+|hmm+|er+|ah+)|(?:that|this|it|them|those|these|one|"
    r"something|anything)(?:\s+one)?|maybe|what|huh|pardon)\W*$",
    re.I,
)
_CONFIRMATION = re.compile(
    r"^(?:yes|yeah|yep|no|nope|ok|okay|sure|confirm|do\s+it|go\s+ahead|"
    r"please\s+do|not\s+now|haan|nahi)\W*$",
    re.I,
)
_FOLLOW_PREFIX = re.compile(r"^(?:and|also|then|next|now)\b[\s,]*", re.I)
_WAKE_PREFIX = re.compile(
    r"^\W*(?:(?:hey|hi|ok|okay)\s+)?(?:igris|igriss|igres|igress)\b[\s,!]*",
    re.I,
)


def normalize_text(text: object) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def canonical_command(text: object) -> str:
    """Comparison key for duplicate/revision detection, not for display."""
    value = normalize_text(text).lower()
    value = re.sub(r"^(?:please\s+)", "", value)
    value = re.sub(r"\s+please[.!?]*$", "", value)
    value = re.sub(r"[,!?.]+$", "", value)
    return re.sub(r"\s+", " ", value).strip()


def is_cancel_phrase(text: object) -> bool:
    return bool(_CANCEL.fullmatch(normalize_text(text)))


def is_low_risk_command(text: object) -> bool:
    return bool(_LOW_RISK.fullmatch(normalize_text(text)))


def correction_target(text: object) -> str | None:
    raw = normalize_text(text)
    if not raw:
        return None
    starts = bool(_CORRECTION_START.match(raw))
    has_instead = bool(_CORRECTION_INSTEAD.search(raw))
    if not (starts or has_instead):
        return None
    target = raw
    if re.match(r"^not\b", target, re.I) and "," in target:
        target = target.split(",", 1)[1].strip()
    target = re.sub(
        r"^\W*(?:no|nope|actually|wait|sorry|i\s+meant|i\s+mean|"
        r"make\s+that|change\s+(?:that|it)\s+to|rather|not)\b[\s,]*",
        "",
        target,
        flags=re.I,
    )
    target = re.sub(r"\b(?:instead)\b[.!?]*$", "", target, flags=re.I)
    target = _CORRECTION_TAIL.sub("", target)
    target = re.sub(r"[,!?.]+$", "", target).strip()
    return normalize_text(target)


def _looks_incomplete(text: str) -> bool:
    if not text:
        return True
    if _BARE_VERB.fullmatch(text):
        return True
    words = re.findall(r"[a-z0-9']+", text.lower())
    return bool(words and words[-1] in _TRAILING_INCOMPLETE)


def _split_low_risk(text: str) -> list[str]:
    """Split only unambiguous sequences of standalone low-risk commands."""
    if _SENSITIVE.search(text):
        return []
    chunks: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        sentence = sentence.strip()
        if not sentence:
            continue
        pieces = re.split(
            r"\s*(?:,\s*(?:and\s+)?|\s+(?:and\s+)?then\s+|\s+and\s+)\s*",
            sentence,
            flags=re.I,
        )
        pieces = [p.strip(" ,.!?") for p in pieces if p.strip(" ,.!?")]
        if len(pieces) == 1:
            comma = [p.strip(" ,.!?") for p in sentence.split(",") if p.strip(" ,.!?")]
            if len(comma) > 1:
                pieces = comma
        if all(is_low_risk_command(p) for p in pieces if p) and len(pieces) > 1:
            chunks.extend(pieces)
        else:
            chunks.append(sentence.strip(" ,.!?"))
    if len(chunks) > 1 and all(is_low_risk_command(c) for c in chunks):
        return chunks
    return []


def classify_intent(text: object, *, follow_up: bool = False) -> IntentResult:
    raw = normalize_text(text)
    raw = _WAKE_PREFIX.sub("", raw).strip()
    if follow_up:
        stripped = _FOLLOW_PREFIX.sub("", raw).strip()
        if stripped:
            raw = stripped
    norm = normalize_text(raw).strip(" ,")
    if not norm or not re.search(r"[a-z0-9]", norm, re.I):
        return IntentResult(Intent.EMPTY, "", reason="empty")

    if is_cancel_phrase(norm):
        return IntentResult(Intent.CANCELLATION, norm, reason="spoken stop/cancel")

    target = correction_target(norm)
    if target is not None:
        return IntentResult(
            Intent.CORRECTION,
            target,
            commands=(target,) if target else (),
            sensitive=bool(target and _SENSITIVE.search(target)),
            low_risk=bool(target and is_low_risk_command(target)),
            reason="correction",
        )

    sensitive = bool(_SENSITIVE.search(norm))
    if sensitive:
        return IntentResult(
            Intent.SENSITIVE,
            norm,
            commands=(norm,),
            sensitive=True,
            reason="sensitive action",
        )

    pieces = _split_low_risk(norm)
    if pieces:
        kind = Intent.FOLLOW_UP if follow_up else Intent.LOW_RISK
        return IntentResult(
            kind,
            norm,
            commands=tuple(pieces),
            low_risk=True,
            reason="standalone low-risk sequence",
        )

    if is_low_risk_command(norm):
        kind = Intent.FOLLOW_UP if follow_up else Intent.LOW_RISK
        return IntentResult(
            kind, norm, commands=(norm,), low_risk=True, reason="standalone low-risk"
        )

    if _looks_incomplete(norm):
        return IntentResult(Intent.INCOMPLETE, norm, reason="incomplete utterance")

    if _VAGUE.fullmatch(norm):
        return IntentResult(Intent.UNCERTAIN, norm, reason="ambiguous utterance")

    # Short confirmations like "yes" are complete in the server's permission-draft
    # context; they must reach the deterministic/brain router unchanged.
    if _CONFIRMATION.fullmatch(norm):
        kind = Intent.FOLLOW_UP if follow_up else Intent.INSTRUCTION
        return IntentResult(kind, norm, commands=(norm,), reason="confirmation")

    kind = Intent.FOLLOW_UP if follow_up else Intent.INSTRUCTION
    return IntentResult(kind, norm, commands=(norm,), reason="instruction")


# -- controller ----------------------------------------------------------------------

@dataclass
class _UtteranceState:
    utterance_id: str = ""
    partial_text: str = ""
    partial_revision: int = 0
    partial_seen: set[tuple[str, bool]] = field(default_factory=set)
    planned: set[str] = field(default_factory=set)
    dispatched: dict[str, str] = field(default_factory=dict)  # canonical -> command id
    active_id: str = ""
    dirty_after_dispatch: bool = False


class StreamingVoiceController:
    """Processes partial/final transcript events under a lock.

    Speculative execution is emitted only for a stable, complete, authorised low-risk
    command. Sensitive actions are never dispatched from a partial transcript.
    """

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.time,
        duplicate_window: float = 5.0,
        echo_window: float = 20.0,
    ) -> None:
        self._clock = clock
        self._duplicate_window = duplicate_window
        self._echo_window = echo_window
        self._lock = threading.RLock()
        self._said: collections.deque[tuple[float, str]] = collections.deque(maxlen=40)
        self._state = _UtteranceState(utterance_id="utt-0")
        self._seq = 0
        self._last_final_id: str | None = None
        self._last_final_canon = ""
        self._last_final_at = float("-inf")

    def _next_id(self, prefix: str = "cmd") -> str:
        self._seq += 1
        return f"{prefix}-{self._seq}"

    def assistant_said(self, text: object, *, at: float | None = None) -> None:
        value = normalize_text(text)
        if not value:
            return
        ts = self._clock() if at is None else float(at)
        with self._lock:
            if any(abs(t - ts) < 1e-6 and old == value for t, old in self._said):
                return
            self._said.append((ts, value))
            self._prune_said(ts)

    def _prune_said(self, now: float) -> None:
        while self._said and now - self._said[0][0] > self._echo_window:
            self._said.popleft()

    def is_echo(self, text: object) -> bool:
        """Copy of the server's run-based echo detector (no new dependency)."""
        now = self._clock()
        with self._lock:
            self._prune_said(now)
            spoken = " ".join(t for _, t in self._said).lower()
        heard = re.findall(r"[a-z0-9']+", normalize_text(text).lower())
        said = re.findall(r"[a-z0-9']+", spoken)
        if len(heard) < 4 or not said:
            return False

        def same(a: str, b: str) -> bool:
            return a == b or (len(a) >= 4 and b.startswith(a[:4]))

        cut = [False] * len(heard)
        for i in range(len(heard)):
            for j in range(len(said)):
                k = 0
                while (
                    i + k < len(heard)
                    and j + k < len(said)
                    and same(heard[i + k], said[j + k])
                ):
                    k += 1
                if k >= 3:
                    cut[i : i + k] = [True] * k
        return sum(cut) >= 0.7 * len(heard)

    def _new_utterance(self, utterance_id: str) -> None:
        self._state = _UtteranceState(utterance_id=utterance_id or self._next_id("utt"))

    def _ensure_utterance(self, utterance_id: str | None) -> _UtteranceState:
        if utterance_id:
            if utterance_id != self._state.utterance_id:
                # A provided id always defines the utterance boundary.
                self._new_utterance(utterance_id)
            return self._state
        if not self._state.utterance_id:
            self._new_utterance(self._next_id("utt"))
        return self._state

    def _prune_after_final(self) -> None:
        # Keep the old id for duplicate-final suppression; a new partial/final
        # with no id starts a fresh _UtteranceState.
        self._state = _UtteranceState(utterance_id="")

    def partial(
        self,
        text: object,
        *,
        utterance_id: str | None = None,
        stable: bool = False,
        follow_up: bool = False,
    ) -> list[VoiceAction]:
        with self._lock:
            state = self._ensure_utterance(utterance_id)
            norm = normalize_text(text)
            canon = canonical_command(norm)
            key = (canon, bool(stable))
            actions: list[VoiceAction] = []
            if state.partial_revision and canon != canonical_command(
                state.partial_text
            ):
                state.partial_revision += 1
                state.dirty_after_dispatch = bool(state.dispatched)
            elif not state.partial_revision:
                state.partial_revision = 1
            if canon != canonical_command(state.partial_text):
                state.partial_text = norm
            revision = state.partial_revision

            if key in state.partial_seen:
                return [
                    VoiceAction(
                        "suppress",
                        text=norm,
                        utterance_id=state.utterance_id,
                        revision=revision,
                        reason="duplicate partial event",
                    )
                ]
            state.partial_seen.add(key)

            if not norm:
                return [
                    VoiceAction(
                        "hold",
                        utterance_id=state.utterance_id,
                        intent=Intent.EMPTY.value,
                        revision=revision,
                        reason="empty partial",
                    )
                ]

            if self.is_echo(norm):
                return [
                    VoiceAction(
                        "suppress",
                        text=norm,
                        utterance_id=state.utterance_id,
                        revision=revision,
                        reason="assistant echo",
                    )
                ]

            result = classify_intent(norm, follow_up=follow_up)
            actions.append(
                VoiceAction(
                    "partial",
                    text=norm,
                    intent=result.kind.value,
                    utterance_id=state.utterance_id,
                    revision=revision,
                )
            )

            if result.kind is Intent.CANCELLATION:
                state.dirty_after_dispatch = False
                actions.append(
                    VoiceAction(
                        "cancel",
                        text=norm,
                        intent=result.kind.value,
                        utterance_id=state.utterance_id,
                        command_id=state.active_id,
                        revision=revision,
                        reason="cancellation",
                    )
                )
                return actions

            if result.kind is Intent.CORRECTION:
                actions.append(
                    VoiceAction(
                        "cancel",
                        text=norm,
                        intent=result.kind.value,
                        utterance_id=state.utterance_id,
                        command_id=state.active_id,
                        revision=revision,
                        reason="correction",
                    )
                )
                if result.complete and result.text:
                    actions.append(
                        VoiceAction(
                            "hold",
                            text=result.text,
                            intent=result.kind.value,
                            utterance_id=state.utterance_id,
                            revision=revision,
                            reason="correction waits for final",
                        )
                    )
                return actions

            if result.kind in (Intent.EMPTY, Intent.INCOMPLETE, Intent.UNCERTAIN):
                actions.append(
                    VoiceAction(
                        "hold",
                        text=norm,
                        intent=result.kind.value,
                        utterance_id=state.utterance_id,
                        revision=revision,
                        reason=result.reason,
                    )
                )
                return actions

            # A complete partial may trigger speculative planning only once per text.
            if canon not in state.planned:
                state.planned.add(canon)
                actions.append(
                    VoiceAction(
                        "plan",
                        text=norm,
                        intent=result.kind.value,
                        utterance_id=state.utterance_id,
                        revision=revision,
                        sensitive=result.sensitive,
                        speculative=True,
                        reason="speculative planning",
                    )
                )

            if result.sensitive:
                actions.append(
                    VoiceAction(
                        "hold",
                        text=norm,
                        intent=result.kind.value,
                        utterance_id=state.utterance_id,
                        revision=revision,
                        sensitive=True,
                        reason="sensitive action waits for final and confirmation",
                    )
                )
                return actions

            if not (stable and result.low_risk):
                return actions

            if canon in state.dispatched:
                actions.append(
                    VoiceAction(
                        "suppress",
                        text=norm,
                        utterance_id=state.utterance_id,
                        command_id=state.dispatched[canon],
                        revision=revision,
                        reason="already dispatched",
                    )
                )
                return actions

            if state.dispatched or state.dirty_after_dispatch:
                actions.append(
                    VoiceAction(
                        "hold",
                        text=norm,
                        intent=result.kind.value,
                        utterance_id=state.utterance_id,
                        revision=revision,
                        speculative=True,
                        reason="partial changed after speculative dispatch",
                    )
                )
                return actions

            commands = result.commands or (norm,)
            for command in commands:
                ccanon = canonical_command(command)
                if ccanon in state.dispatched or not is_low_risk_command(command):
                    continue
                cid = self._next_id("cmd")
                state.dispatched[ccanon] = cid
                state.active_id = cid
                actions.append(
                    VoiceAction(
                        "dispatch",
                        text=command,
                        intent=result.kind.value,
                        utterance_id=state.utterance_id,
                        command_id=cid,
                        revision=revision,
                        speculative=True,
                        reason="stable low-risk partial",
                    )
                )
            return actions

    def final(
        self,
        text: object,
        *,
        utterance_id: str | None = None,
        follow_up: bool = False,
    ) -> list[VoiceAction]:
        now = self._clock()
        with self._lock:
            norm = normalize_text(text)
            canon = canonical_command(norm)
            # Duplicate final event suppression: same utterance id, or same text
            # repeated immediately without any partial activity.
            if (
                utterance_id
                and utterance_id == self._last_final_id
                and canon == self._last_final_canon
            ):
                return [
                    VoiceAction(
                        "suppress",
                        text=norm,
                        utterance_id=utterance_id,
                        reason="duplicate final event",
                    )
                ]
            if (
                not utterance_id
                and not self._state.utterance_id
                and canon == self._last_final_canon
                and now - self._last_final_at < self._duplicate_window
            ):
                return [
                    VoiceAction(
                        "suppress",
                        text=norm,
                        reason="duplicate final event",
                    )
                ]

            state = self._ensure_utterance(utterance_id)
            uid = state.utterance_id
            actions: list[VoiceAction] = []

            if not norm:
                self._record_final(uid, canon, now)
                self._prune_after_final()
                return [
                    VoiceAction(
                        "hold",
                        utterance_id=uid,
                        intent=Intent.EMPTY.value,
                        reason="empty final",
                    )
                ]

            if self.is_echo(norm):
                self._record_final(uid, canon, now)
                self._prune_after_final()
                return [
                    VoiceAction(
                        "suppress",
                        text=norm,
                        utterance_id=uid,
                        reason="assistant echo",
                    )
                ]

            result = classify_intent(norm, follow_up=follow_up)
            actions.append(
                VoiceAction(
                    "final",
                    text=norm,
                    intent=result.kind.value,
                    utterance_id=uid,
                    revision=state.partial_revision,
                )
            )

            if result.kind is Intent.CANCELLATION:
                actions.append(
                    VoiceAction(
                        "cancel",
                        text=norm,
                        intent=result.kind.value,
                        utterance_id=uid,
                        command_id=state.active_id,
                        reason="cancellation",
                    )
                )
                self._record_final(uid, canon, now)
                self._prune_after_final()
                return actions

            if result.kind is Intent.CORRECTION:
                actions.append(
                    VoiceAction(
                        "cancel",
                        text=norm,
                        intent=result.kind.value,
                        utterance_id=uid,
                        command_id=state.active_id
                        or next(iter(state.dispatched.values()), ""),
                        reason="correction",
                    )
                )
                target = result.text
                if target and not self.is_echo(target):
                    target_result = classify_intent(target, follow_up=follow_up)
                    if target_result.complete and target_result.kind not in (
                        Intent.CANCELLATION,
                        Intent.CORRECTION,
                    ):
                        for command in target_result.commands or (target,):
                            cid = self._next_id("cmd")
                            actions.append(
                                VoiceAction(
                                    "dispatch",
                                    text=command,
                                    intent=target_result.kind.value,
                                    utterance_id=uid,
                                    command_id=cid,
                                    speculative=False,
                                    sensitive=target_result.sensitive,
                                    reason="corrected command",
                                )
                            )
                    else:
                        actions.append(
                            VoiceAction(
                                "hold",
                                text=target,
                                intent=target_result.kind.value,
                                utterance_id=uid,
                                reason="corrected command incomplete or uncertain",
                            )
                        )
                self._record_final(uid, canon, now)
                self._prune_after_final()
                return actions

            if result.kind in (Intent.EMPTY, Intent.INCOMPLETE, Intent.UNCERTAIN):
                actions.append(
                    VoiceAction(
                        "hold",
                        text=norm,
                        intent=result.kind.value,
                        utterance_id=uid,
                        revision=state.partial_revision,
                        reason=result.reason,
                    )
                )
                self._record_final(uid, canon, now)
                self._prune_after_final()
                return actions

            commands = result.commands or (norm,)
            final_canons = {canonical_command(c) for c in commands}

            # Final differs from what a partial already started: invalidate stale work.
            stale = [
                (ccanon, cid)
                for ccanon, cid in state.dispatched.items()
                if ccanon not in final_canons
            ]
            if stale:
                actions.append(
                    VoiceAction(
                        "cancel",
                        text=norm,
                        intent=result.kind.value,
                        utterance_id=uid,
                        command_id=stale[-1][1],
                        reason="transcript changed",
                    )
                )

            for command in commands:
                ccanon = canonical_command(command)
                if ccanon in state.dispatched:
                    actions.append(
                        VoiceAction(
                            "confirm",
                            text=command,
                            intent=result.kind.value,
                            utterance_id=uid,
                            command_id=state.dispatched[ccanon],
                            reason="final matches speculative command",
                        )
                    )
                    continue
                cid = self._next_id("cmd")
                actions.append(
                    VoiceAction(
                        "dispatch",
                        text=command,
                        intent=result.kind.value,
                        utterance_id=uid,
                        command_id=cid,
                        speculative=False,
                        sensitive=result.sensitive,
                        reason="final command",
                    )
                )
            self._record_final(uid, canon, now)
            self._prune_after_final()
            return actions

    def cancel(self, reason: str = "cancellation") -> list[VoiceAction]:
        with self._lock:
            uid = self._state.utterance_id
            cid = self._state.active_id or next(
                iter(self._state.dispatched.values()), ""
            )
            self._prune_after_final()
            return [
                VoiceAction(
                    "cancel",
                    utterance_id=uid,
                    command_id=cid,
                    reason=reason or "cancellation",
                )
            ]

    def _record_final(self, uid: str, canon: str, now: float) -> None:
        self._last_final_id = uid
        self._last_final_canon = canon
        self._last_final_at = now


# -- ordered command queue -----------------------------------------------------------

@dataclass
class CommandJob:
    text: str
    command_id: str
    profile: str | None = None
    speculative: bool = False
    sensitive: bool = False
    kind: str = ""
    reason: str = ""
    cancel_event: threading.Event = field(default_factory=threading.Event)
    started: threading.Event = field(default_factory=threading.Event)
    entered: threading.Event = field(default_factory=threading.Event)
    finished: threading.Event = field(default_factory=threading.Event)
    cancel_reason: str = ""

    @property
    def cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def cancel(self, reason: str = "") -> None:
        if not self.cancel_event.is_set():
            self.cancel_reason = reason or "cancelled"
            self.cancel_event.set()


class VoiceCommandQueue:
    """One ordered worker thread: the single desktop voice execution owner."""

    def __init__(
        self,
        executor: Callable[[CommandJob], Any],
        *,
        stop_callback: Callable[[CommandJob, str], Any] | None = None,
        name: str = "igris-voice-commands",
    ) -> None:
        self._executor = executor
        self._stop_callback = stop_callback
        self._cond = threading.Condition()
        self._pending: collections.deque[CommandJob] = collections.deque()
        self._active: CommandJob | None = None
        self._closed = False
        self._seq = 0
        self._worker = threading.Thread(target=self._run, daemon=True, name=name)
        self._worker.start()

    def submit(
        self,
        text: str,
        *,
        command_id: str = "",
        profile: str | None = None,
        speculative: bool = False,
        sensitive: bool = False,
        kind: str = "",
        reason: str = "",
    ) -> CommandJob:
        with self._cond:
            self._seq += 1
            job = CommandJob(
                text=text,
                command_id=command_id or f"job-{self._seq}",
                profile=profile,
                speculative=speculative,
                sensitive=sensitive,
                kind=kind,
                reason=reason,
            )
            if self._closed:
                job.cancel("queue closed")
                job.finished.set()
                return job
            self._pending.append(job)
            self._cond.notify()
            return job

    def _run(self) -> None:
        while True:
            with self._cond:
                while not self._pending and not self._closed:
                    self._cond.wait()
                if self._closed and not self._pending:
                    return
                job = self._pending.popleft()
                if job.cancelled:
                    job.finished.set()
                    continue
                self._active = job
                job.started.set()
            try:
                job.entered.set()
                if not job.cancelled:
                    self._executor(job)
            except Exception as exc:  # noqa: BLE001 - worker must survive and release active
                log.warning(
                    "Voice command job failed: id=%s kind=%s error=%s",
                    job.command_id,
                    job.kind or "-",
                    type(exc).__name__,
                )
            finally:
                job.finished.set()
                with self._cond:
                    if self._active is job:
                        self._active = None
                    self._cond.notify_all()

    def has_active(self) -> bool:
        with self._cond:
            return self._active is not None

    def pending_count(self) -> int:
        with self._cond:
            return len(self._pending)

    @property
    def active(self) -> CommandJob | None:
        with self._cond:
            return self._active

    def cancel_pending(self, reason: str = "") -> int:
        with self._cond:
            removed = list(self._pending)
            self._pending.clear()
        for job in removed:
            job.cancel(reason)
            job.finished.set()
        return len(removed)

    def cancel_active(self, reason: str = "") -> bool:
        with self._cond:
            job = self._active
        if job is None:
            return False
        job.cancel(reason)
        self._invoke_stop(job, reason)
        return True

    def cancel_all(self, reason: str = "") -> tuple[int, bool]:
        pending = self.cancel_pending(reason)
        active = self.cancel_active(reason)
        return pending, active

    def _invoke_stop(self, job: CommandJob, reason: str) -> None:
        if self._stop_callback is None:
            return
        try:
            self._stop_callback(job, reason)
        except Exception:  # noqa: BLE001 - cancellation must still unwind
            log.warning("Voice stop callback failed", exc_info=True)

    def wait_idle(self, timeout: float = 5.0) -> bool:
        end = time.time() + timeout
        with self._cond:
            while self._active is not None or self._pending:
                left = end - time.time()
                if left <= 0:
                    return False
                self._cond.wait(min(left, 0.05))
            return True

    def close(self, *, cancel_active: bool = True) -> None:
        with self._cond:
            self._closed = True
            pending = list(self._pending)
            self._pending.clear()
            active = self._active if cancel_active else None
        for job in pending:
            job.cancel("queue closed")
            job.finished.set()
        if active is not None:
            active.cancel("queue closed")
            self._invoke_stop(active, "cancellation")
        with self._cond:
            self._cond.notify_all()
        if threading.current_thread() is not self._worker:
            self._worker.join(timeout=1.0)


__all__ = [
    "CommandJob",
    "Intent",
    "IntentResult",
    "StreamingVoiceController",
    "VoiceAction",
    "VoiceCommandQueue",
    "canonical_command",
    "classify_intent",
    "correction_target",
    "is_cancel_phrase",
    "is_low_risk_command",
    "normalize_text",
]
