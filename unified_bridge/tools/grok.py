"""이미 떠 있는 tmux 창의 그록 CLI 에 글을 넣고 답을 읽는 부품.

그록을 켜거나 끄지 않는다. 글은 tmux 로 넣고, 답과 질문은 그록이 남기는 기록에서 읽는다. 화면에서는
입력칸이 비었는지와 일하는 중인지만 읽는다.

새 판(2.0.x)의 질문 카드와 도구 허가에는 메신저의 답을 넣는다(card_tool). 옛 판의 카드는 실물을 확인하지
못해서 알리기만 한다.

로그와 예외에는 짧은 영어 코드만 남긴다. 본문과 답은 남기지 않는다.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, FrozenSet, Optional, Sequence, Tuple

from ..feedback import stuck
from ..language import tr
from ..ports import ToolBusy, ToolRefused
from ..types import (
    Capabilities,
    Choice,
    ErrorResult,
    FinalResult,
    PendingResult,
    QuestionResult,
    Result,
    ToolResult,
    Turn,
)
from .card_tool import CARD_REFUSALS, Asked, CardState, refusal_words
from .cards import Card, QuestionCard
from .grok_record import Conversation, RecordedQuestion, read_session
from .grok_screen import IMAGE_CHIP, Screen, read_screen
from .stop_tool import STOPPED_LATE_TEXT, StopState, StopTool
from .terminal_text import compact
from .tmux_tool import FOLDER_CHANGED_TEXT, Window, anywhere, with_attachments
from .waiting import GROK, ChatStore

log = logging.getLogger("unified_bridge.grok")

GONE_TEXT = "그록 창이 닫혔거나 그록이 꺼졌어요. 컴퓨터를 확인해 주세요."
UNVERIFIED_TEXT = stuck("그록 창의 상태를 확인하지 못했어요. 컴퓨터를 확인해 주세요.")
FAILED_TEXT = "그록이 답하다가 오류를 냈어요. 컴퓨터 화면을 확인해 주세요."
INTERRUPTED_TEXT = "컴퓨터에서 작업을 멈췄어요."
REPLACED_TEXT = "컴퓨터에서 다른 글이나 새 대화를 넣어서 이 글의 답을 받지 못했어요. 컴퓨터 화면을 확인해 주세요."
REJECTED_TEXT = "거절했어요. 그록이 하던 일을 멈췄어요."
STOPPED_TEXT = stuck("그록이 답을 남기지 않고 멈췄어요. 컴퓨터 화면을 확인해 주세요.")
# 아래 둘에는 뼈대가 「컴퓨터에서 답해 주세요」를 붙인다.
APPROVAL_TEXT = "그록이 컴퓨터 화면에서 허가를 기다려요."
UNREAD_QUESTION_TEXT = stuck("그록이 물어보고 있어요. 질문을 읽지 못했어요.")

# 까닭 코드마다 사용자에게 보일 문구. 여기 없는 코드에는 뼈대의 문구가 나간다.
REFUSALS = {
    "slash_command_unsupported": "「/」로 시작하는 명령은 메신저에서 쓸 수 없어요. 컴퓨터에서 직접 입력해 주세요.",
    "empty_prompt": "전달할 글자가 없어요. 글을 적어서 다시 보내 주세요.",
    "bad_attachment_path": "파일을 저장한 곳의 이름 때문에 그록에 전달하지 못했어요.",
    "grok_not_in_window": GONE_TEXT,
    "folder_changed": FOLDER_CHANGED_TEXT,
    "session_unknown": stuck("그록의 대화 기록을 찾지 못해서 전달하지 않았어요. 컴퓨터를 확인해 주세요."),
    "paste_unconfirmed": "글이 그록 입력칸에 들어갔는지 확인하지 못해서 보내지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "clipboard_image": "컴퓨터에 복사해 둔 사진이 글에 같이 붙어서 보내지 않았어요. 컴퓨터에서 다른 글자를 복사한 뒤 다시 보내 주세요.",
    "landing_unconfirmed": "그록이 글을 받았는지 확인하지 못했어요. 다시 보내기 전에 컴퓨터 화면을 확인해 주세요.",
    **CARD_REFUSALS,
}

_SLASH_COMMAND = re.compile(r"/[A-Za-z][\w:-]*(?:\s|$)")
_GROK = re.compile(r"grok(?:-\d[\w.-]*)?")
_HEADLESS = frozenset({"-p", "--single", "--prompt-json", "--prompt-file"})
_TMUX_TIMEOUT = 5.0
_STOP_TRIES = 3  # 보내자마자 누른 Ctrl+C 가 먹히지 않는 일이 드물게 있다
_APPROVAL_SECONDS = 2.0  # 저절로 허가된 도구도 기록에는 잠깐 묻는 것으로 적힌다


class GrokToolError(ToolRefused):
    """코드 한 낱말과, 그 코드에 정해 둔 문구만 담는다."""

    def __init__(self, code: str) -> None:
        super().__init__(code, refusal_words(REFUSALS, code, tr("그록이")))


class _TmuxRefused(GrokToolError):
    """tmux 가 0 이 아닌 값으로 끝났다. 시간 초과나 실행 실패와 달리 tmux 의 대답이다."""


@dataclass(frozen=True)
class Timing:
    """기다리는 시간(초). poll 은 아무것도 기다리지 않는다."""

    paste: float = 3.0  # 붙여 넣은 글이 입력칸에 보일 때까지
    enter: float = 3.0  # 엔터가 먹히지 않은 것으로 보고 한 번 더 칠 때까지
    landing: float = 12.0  # 그 뒤로 넣은 글이 기록에 적힐 때까지
    answer: float = 5.0  # 넣은 답이 화면과 저장 파일에 보일 때까지
    stop: float = 2.5  # Ctrl+C 를 누른 뒤 멈춘 것이 보일 때까지. 그래도 일하는 중이면 다시 누른다
    settle: float = 2.0  # 끝 표시가 없는 판에서, 쉬는 화면이 이만큼 이어지면 끝난 것으로 본다
    idle_grace: float = 60.0  # 답 없이 쉬는 화면을 멈춘 것으로 볼 때까지
    unverified: float = 60.0  # 창 상태를 이어서 확인하지 못할 때 그만둘 때까지
    step: float = 0.1


@dataclass
class _Turn:
    id: str
    window: Window
    record: Conversation
    result: Optional[QuestionResult] = None  # 지금 떠 있는 질문
    cards: CardState = field(default_factory=CardState)
    stop: StopState = field(default_factory=StopState)
    idle_since: Optional[float] = None
    unknown_since: Optional[float] = None  # 모르는 화면이 뜬 때
    unverified_since: Optional[float] = None  # 창 상태를 확인하지 못하기 시작한 때


class GrokTool(StopTool):
    """target 은 tmux 대상 창이다(세션 이름, 세션:창.칸, %번호)."""

    _name = "grok_tool"
    _log = log
    _error = GrokToolError
    _tmux_refused = _TmuxRefused

    def __init__(
        self,
        target: str,
        grok_dir: Optional[Path] = None,
        tmux: Sequence[str] = ("tmux",),
        ps: Sequence[str] = ("ps",),
        timing: Timing = Timing(),
        names: FrozenSet[str] = frozenset(),
        folder: Callable[[], str] = anywhere,
    ) -> None:
        """names 는 그록으로 볼 다른 명령 이름. 그 창의 프로그램이 정말 그록인지는 부르는 쪽이 확인한다."""
        super().__init__(target, tmux, ps, folder)
        self._names = names
        self._grok_dir = grok_dir or Path.home() / ".grok"
        self._timing = timing
        self._step = timing.step
        self._answer_seconds = timing.answer
        self._turn: Optional[_Turn] = None
        self._sent_photos = False  # 마지막에 넣은 글에 사진이 있었다

    # 뼈대가 부르는 함수

    def capabilities(self) -> Capabilities:
        """창에 그록이 없으면 예외를 낸다. 뼈대는 그때 시작을 거절한다."""
        self._require_window()
        return Capabilities(
            queue=True, photo=True, file=True, voice=True, approval=True, typing=True, send_files=True, stop=True
        )

    def submit(self, turn: Turn) -> str:
        text = _prompt(turn)
        window = self._require_window()
        session_id = read_session(self._grok_dir, window.pid)
        if not session_id:
            raise self._failure("session_unknown")
        screen = self._screen(window)
        if window.scrolled or not screen.resting:
            raise ToolBusy()
        if screen.composer and not (self._sent_photos and screen.only_images and self._clear(window)):
            raise ToolBusy()

        photos = tuple(item.local_path for item in turn.attachments if item.kind == "photo")
        record = Conversation(self._grok_dir, session_id, text, photos)
        current = _Turn("grok-" + secrets.token_hex(8), window, record)
        # 지난 대화 쪽에 있던 초점을 입력칸으로 옮긴다. 이미 입력칸이면 빈칸 하나가 들어가 지운다.
        self._press(window, "Space")
        self._press(window, "BSpace")
        self._paste(window, text)
        # 글이 입력칸에 보이기 전에 친 엔터는 먹히거나 다른 화면에 떨어진다.
        if not self._wait(self._timing.paste, lambda: self._screen(window).composer):
            raise self._failure("paste_unconfirmed")
        if self._screen(window).images > len(photos) + len(IMAGE_CHIP.findall(text)):
            # 맥의 그록은 붙여 넣을 때 클립보드의 사진도 붙인다. 두면 다음 글도 못 넣는다.
            self._clear(window)
            raise self._failure("clipboard_image")
        self._sent_photos = bool(photos)
        if not self._land(current):
            raise self._failure("landing_unconfirmed")
        self._turn = current
        return current.id

    def poll(self, turn_id: str) -> ToolResult:
        turn = self._current(turn_id)
        result = self._progress(turn)
        if isinstance(result, (FinalResult, ErrorResult)):
            self._turn = None
        return result

    def answer(self, turn_id: str, choice: Choice) -> Result:
        turn = self._current(turn_id)
        return self._refused(self._reply(turn.cards, turn.window, self._store(turn), choice), tr("그록이"))

    def stop(self, turn_id: str) -> Result:
        return self._halt(self._current(turn_id), tr("그록이"))

    # 멈추기

    def _composer(self, window: Window) -> Optional[str]:
        return self._screen(window).composer

    def _left_running(self, window: Window) -> bool:
        return self._screen(window).tasks

    def _over(self, turn: _Turn) -> bool:
        self._follow(turn)
        record, turns = turn.record.log, turn.record.turns
        screen = self._screen(turn.window)
        return record.closed or record.replaced or turns.stopped or (screen.resting and screen.ended != "")

    def _at_work(self, turn: _Turn) -> bool:
        screen = self._screen(turn.window)
        return not screen.blocked and (screen.cancels or screen.asking or screen.approval)

    def _cancel(self, turn: _Turn) -> bool:
        """초점이 질문 카드에 있으면 Ctrl+C 는 질문만 건너뛰고, 글이 든 입력칸에 있으면 그 글만 지운다.

        초점을 지난 대화 쪽으로 옮기고 누르면 하던 일이 멈추고, 치다 만 글도 남는다.
        """
        window = turn.window
        screen = self._screen(window)
        turn.stop.draft = screen.composer or ""
        if (turn.stop.draft or screen.composer is None) and not screen.away:
            self._press(window, "Escape" if screen.composer is None else "Tab")
            if not self._wait(self._timing.enter, lambda: self._screen(window).away):
                return False
        try:
            for _ in range(_STOP_TRIES):
                if not self._at_work(turn):
                    break  # 그 사이에 끝났다. 쉬는 화면에서 두 번 누르면 그록이 꺼진다
                turn.stop.pressed = True
                self._press(window, "C-c")
                if self._wait(self._timing.stop, lambda: self._cancelled(turn) or self._over(turn)):
                    break
            return self._cancelled(turn)
        finally:
            if self._screen(window).away:
                self._press(window, "Space")
                self._wait(self._timing.paste, lambda: not self._screen(window).away)

    def _cancelled(self, turn: _Turn) -> bool:
        self._follow(turn)
        screen = self._screen(turn.window)
        returned = not turn.stop.draft and bool(screen.composer)
        return turn.record.turns.stopped or (screen.resting and (screen.ended == "cancelled" or returned))

    # 글 넣기

    def _clear(self, window: Window) -> bool:
        """우리가 입력칸에 남긴 것을 지운다. 사진을 보낸 뒤에 사진 표시가 남는 일이 있다.

        글이나 사진이 든 입력칸의 Ctrl+C 한 번은 그것만 지운다. 먼저 Space 로 초점을 입력칸에 둔다.
        """
        self._press(window, "Space")
        self._press(window, "C-c")
        return self._wait(self._timing.paste, lambda: self._screen(window).composer == "")

    def _land(self, turn: _Turn) -> bool:
        """그록이 글을 받았으면 True. 글은 다시 넣지 않는다."""
        before = self._screen(turn.window)
        self._press(turn.window, "Enter")
        if self._wait(self._timing.enter, lambda: self._landed(turn)):
            return True
        now = self._screen(turn.window)
        if now.resting and compact(now.composer or "") == compact(before.composer or ""):
            self._press(turn.window, "Enter")  # 엔터가 먹히지 않아 글이 입력칸에 그대로 있다
        if self._wait(self._timing.landing, lambda: self._landed(turn)):
            return True
        # 기록은 늦을 수 있다. 입력칸이 비고 일을 시작했으면 받은 것이다.
        now = self._screen(turn.window)
        return now.composer == "" and now.working

    def _landed(self, turn: _Turn) -> bool:
        self._follow(turn)
        return turn.record.log.started

    def _follow(self, turn: _Turn) -> None:
        turn.record.follow(read_session(self._grok_dir, turn.window.pid))

    # 답 읽기

    def _progress(self, turn: _Turn) -> ToolResult:
        record, turns = turn.record.log, turn.record.turns
        if turn.stop.done:
            self._follow(turn)
            return FinalResult(text=record.answer)
        alive = self._still_there(turn.window)
        self._follow(turn)
        if record.closed:
            return FinalResult(text=record.answer)
        if turns.stopped and record.started and record.first:
            return ErrorResult(tr(STOPPED_LATE_TEXT) if turn.stop.pressed else tr(INTERRUPTED_TEXT))
        if record.replaced:
            return ErrorResult(tr(REPLACED_TEXT))
        if alive is False:
            return _last_result(record.answer, tr(GONE_TEXT))

        screen = self._look(turn) if alive else None
        if screen is None:
            return self._unverified(turn)
        now = time.monotonic()
        if turn.unverified_since is not None:
            if turn.idle_since is not None:  # 못 본 동안은 쉰 시간으로 세지 않는다
                turn.idle_since += now - turn.unverified_since
            turn.unverified_since = None
        if not screen.resting:
            turn.idle_since = None
        elif turn.idle_since is None:
            turn.idle_since = now
        idle = now - turn.idle_since if turn.idle_since is not None else -1.0
        if turn.stop.pressed and screen.resting and screen.ended == "cancelled":
            return ErrorResult(tr(STOPPED_LATE_TEXT))
        if record.answer and idle >= self._timing.settle:
            return FinalResult(text=record.answer)
        if turn.cards.rejected and idle >= self._timing.settle:
            return FinalResult(text=tr(REJECTED_TEXT))  # 그록은 거절당하면 아무 말 없이 멈춘다
        if idle >= self._timing.idle_grace:
            return ErrorResult(tr(FAILED_TEXT) if turns.outcome == "error" else tr(STOPPED_TEXT))
        known = screen.composer is not None or screen.asking or screen.approval or screen.working
        turn.result = self._unknown(turn, not known) or self._question(turn, screen)
        return turn.result or PendingResult()

    def _unverified(self, turn: _Turn) -> ToolResult:
        """창을 확인하지 못했다. 이미 보낸 질문은 그대로 두고, 너무 오래 이어지면 그만둔다."""
        if turn.unverified_since is None:
            turn.unverified_since = time.monotonic()
        if time.monotonic() - turn.unverified_since >= self._timing.unverified:
            return _last_result(turn.record.log.answer, tr(UNVERIFIED_TEXT))
        return turn.result or PendingResult()

    # 질문과 도구 허가

    def _question(self, turn: _Turn, screen: Screen) -> Optional[QuestionResult]:
        questions, store = turn.record.log.questions, self._store(turn)
        if store is not None and (screen.asking or screen.approval):
            unread = QuestionResult(prompt=tr(APPROVAL_TEXT))
            if screen.asking:
                unread = _question_result(questions) if questions else QuestionResult(prompt=tr(UNREAD_QUESTION_TEXT))
            return self._ask(turn.cards, store, screen.card, unread)
        self._forget(turn.cards)
        if store is None and questions:
            return _question_result(questions)
        if screen.asking:
            return QuestionResult(prompt=tr(UNREAD_QUESTION_TEXT))
        if screen.approval or turn.record.turns.waited() >= _APPROVAL_SECONDS:
            return QuestionResult(prompt=tr(APPROVAL_TEXT))
        return None

    def _store(self, turn: _Turn) -> Optional[ChatStore]:
        """옛 판에는 없다."""
        path = self._grok_dir / "agent-host" / "sessions" / turn.record.session_id / "session.sqlite"
        return ChatStore(path, GROK) if path.is_file() else None

    def _card(self, window: Window) -> Optional[Card]:
        return self._screen(window).card

    def _covered(self, window: Window) -> bool:
        screen = self._screen(window)
        return screen.asking or screen.approval

    def _pick(self, window: Window, asked: Asked, card: QuestionCard, wanted: frozenset) -> str:
        """하나만 고르는 질문에서는 숫자 키가 바로 고르고 넘긴다. 여러 개면 표시만 바꾼다."""
        if not card.multi:
            self._press(window, str(min(wanted)))
            return ""
        checked = card.checked
        for number in sorted(checked ^ wanted):
            checked = checked ^ {number}
            self._press(window, str(number))
            if not self._wait_card(window, asked, lambda now: now.checked == checked):
                return "answer_unconfirmed"
        self._press(window, "Enter")
        return ""

    def _open_text(self, window: Window, asked: Asked, card: QuestionCard) -> bool:
        self._press(window, "z")
        return True

    # 창

    def _current(self, turn_id: str) -> _Turn:
        if self._turn is None or self._turn.id != turn_id:
            raise self._failure("unknown_turn")
        return self._turn

    def _require_window(self) -> Window:
        window = self._attach()
        if window is None:
            raise self._failure("grok_not_in_window")
        return window

    def _look(self, turn: _Turn) -> Optional[Screen]:
        """화면을 읽지 못하면 None."""
        try:
            return self._screen(turn.window)
        except GrokToolError:
            return None

    def _screen(self, window: Window) -> Screen:
        return read_screen(self._capture(window))

    def _is_tool(self, args: str) -> bool:
        """입력칸이 있는 그록. 글 하나만 처리하고 끝나는 그록(-p)은 뺀다.

        커서도 ~/.grok 아래의 프로그램을 쓴다. 폴더만 보고 그록이라고 하지 않는다.
        """
        words = args.split()
        name = os.path.basename(words[0])
        return (_GROK.fullmatch(name) is not None or name in self._names) and _HEADLESS.isdisjoint(words[1:2])

    def _command_timeout(self) -> float:
        return _TMUX_TIMEOUT


def _prompt(turn: Turn) -> str:
    text = with_attachments(turn, GrokToolError)
    if _SLASH_COMMAND.match(text.lstrip()):
        # 명령은 기록에 글로 남지 않아 확인할 수 없고, 답이 없어 끝도 알 수 없다.
        raise GrokToolError("slash_command_unsupported")
    if text[0] in "!#":
        text = " " + text  # 첫 글자 ! 는 셸 명령, # 은 기억하기로 바뀐다
    return text


def _last_result(answer: str, reason: str) -> ToolResult:
    """더 기다리지 않고 끝낼 때. 받아 둔 답 글이 있으면 그 글을 준다."""
    return FinalResult(text=answer) if answer else ErrorResult(reason)


def _question_result(questions: Tuple[RecordedQuestion, ...]) -> QuestionResult:
    """메신저에서 고를 수 없어서 보기까지 글에 적는다."""
    parts = []
    for question in questions:
        lines = [question.title]
        for number, (label, detail) in enumerate(question.options, 1):
            lines.append("%d. %s" % (number, label) + ("\n   " + detail if detail else ""))
        parts.append("\n".join(lines))
    return QuestionResult(prompt="\n\n".join(parts), multi=any(question.multi for question in questions))
