"""이미 떠 있는 tmux 창의 그록 CLI 에 글을 넣고 답을 읽는 부품.

그록을 켜거나 끄지 않는다. 글은 tmux 로 넣고, 답과 질문은 그록이 남기는 기록에서 읽는다. 화면에서는
입력칸이 비었는지와 일하는 중인지만 읽는다.

질문 카드와 도구 허가는 알리기만 한다. 두 화면의 실물을 확인하지 못했다. 숫자 키 하나가 화면에 따라
답 고르기도 되고 도구 허가도 되기 때문에, 실물을 보기 전에는 키를 보내지 않는다.

로그와 예외에는 짧은 영어 코드만 남긴다. 본문과 답은 남기지 않는다.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence, Tuple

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
from .grok_record import Conversation, RecordedQuestion, read_session
from .grok_screen import IMAGE_CHIP, Screen, read_screen
from .terminal_text import compact
from .tmux_tool import TmuxTool, Window, with_attachments

log = logging.getLogger("unified_bridge.grok")

GONE_TEXT = "그록 창이 닫혔거나 그록이 꺼졌어요. 컴퓨터를 확인해 주세요."
UNVERIFIED_TEXT = "그록 창의 상태를 확인하지 못했어요. 컴퓨터를 확인해 주세요."
FAILED_TEXT = "그록이 답하다가 오류를 냈어요. 컴퓨터 화면을 확인해 주세요."
INTERRUPTED_TEXT = "컴퓨터에서 작업을 멈췄어요."
REPLACED_TEXT = "컴퓨터에서 다른 글이나 새 대화를 넣어서 이 글의 답을 받지 못했어요. 컴퓨터 화면을 확인해 주세요."
STOPPED_TEXT = "그록이 답을 남기지 않고 멈췄어요. 컴퓨터 화면을 확인해 주세요."
# 아래 둘에는 뼈대가 「컴퓨터에서 답해 주세요」를 붙인다.
APPROVAL_TEXT = "그록이 컴퓨터 화면에서 허가를 기다려요."
UNREAD_QUESTION_TEXT = "그록이 물어보고 있어요. 질문을 읽지 못했어요."

# 까닭 코드마다 사용자에게 보일 문구. 여기 없는 코드에는 뼈대의 문구가 나간다.
REFUSALS = {
    "slash_command_unsupported": "「/」로 시작하는 명령은 메신저에서 쓸 수 없어요. 컴퓨터에서 직접 입력해 주세요.",
    "empty_prompt": "전달할 글자가 없어요. 글을 적어서 다시 보내 주세요.",
    "bad_attachment_path": "파일을 저장한 곳의 이름 때문에 그록에 전달하지 못했어요.",
    "grok_not_in_window": GONE_TEXT,
    "session_unknown": "그록의 대화 기록을 찾지 못해서 전달하지 않았어요. 컴퓨터를 확인해 주세요.",
    "paste_unconfirmed": "글이 그록 입력칸에 들어갔는지 확인하지 못해서 보내지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "clipboard_image": "컴퓨터에 복사해 둔 사진이 글에 같이 붙어서 보내지 않았어요. 컴퓨터에서 다른 글자를 복사한 뒤 다시 보내 주세요.",
    "landing_unconfirmed": "그록이 글을 받았는지 확인하지 못했어요. 다시 보내기 전에 컴퓨터 화면을 확인해 주세요.",
    "answer_unsupported": "그록의 질문에는 메신저에서 답할 수 없어요. 컴퓨터에서 답해 주세요.",
}

_SLASH_COMMAND = re.compile(r"/[A-Za-z][\w:-]*(?:\s|$)")
_GROK = re.compile(r"grok(?:-\d[\w.-]*)?")
_HEADLESS = frozenset({"-p", "--single", "--prompt-json", "--prompt-file"})
_TMUX_TIMEOUT = 5.0
_APPROVAL_SECONDS = 2.0  # 저절로 허가된 도구도 기록에는 잠깐 묻는 것으로 적힌다


class GrokToolError(ToolRefused):
    """코드 한 낱말과, 그 코드에 정해 둔 문구만 담는다."""

    def __init__(self, code: str) -> None:
        super().__init__(code, REFUSALS.get(code, ""))


class _TmuxRefused(GrokToolError):
    """tmux 가 0 이 아닌 값으로 끝났다. 시간 초과나 실행 실패와 달리 tmux 의 대답이다."""


@dataclass(frozen=True)
class Timing:
    """기다리는 시간(초). poll 은 아무것도 기다리지 않는다."""

    paste: float = 3.0  # 붙여 넣은 글이 입력칸에 보일 때까지
    enter: float = 3.0  # 엔터가 먹히지 않은 것으로 보고 한 번 더 칠 때까지
    landing: float = 12.0  # 그 뒤로 넣은 글이 기록에 적힐 때까지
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
    idle_since: Optional[float] = None
    unverified_since: Optional[float] = None  # 창 상태를 확인하지 못하기 시작한 때


class GrokTool(TmuxTool):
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
    ) -> None:
        super().__init__(target, tmux, ps)
        self._grok_dir = grok_dir or Path.home() / ".grok"
        self._timing = timing
        self._step = timing.step
        self._turn: Optional[_Turn] = None
        self._sent_photos = False  # 마지막에 넣은 글에 사진이 있었다

    # 뼈대가 부르는 함수

    def capabilities(self) -> Capabilities:
        """창에 그록이 없으면 예외를 낸다. 뼈대는 그때 시작을 거절한다."""
        self._require_window()
        return Capabilities(queue=True, photo=True, file=True, voice=True, approval=False, typing=True)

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
        """approval 이 꺼져 있어서 뼈대는 부르지 않는다."""
        self._current(turn_id)
        return Result("answer_unsupported", notice=REFUSALS["answer_unsupported"])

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
        alive = self._still_there(turn.window)
        self._follow(turn)
        if record.closed:
            return FinalResult(text=record.answer)
        if turns.stopped and record.started and record.first:
            return ErrorResult(INTERRUPTED_TEXT)
        if record.replaced:
            return ErrorResult(REPLACED_TEXT)
        if alive is False:
            return _last_result(record.answer, GONE_TEXT)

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
        if record.answer and idle >= self._timing.settle:
            return FinalResult(text=record.answer)
        if idle >= self._timing.idle_grace:
            return ErrorResult(FAILED_TEXT if turns.outcome == "error" else STOPPED_TEXT)
        turn.result = _question(turn, screen)
        return turn.result or PendingResult()

    def _unverified(self, turn: _Turn) -> ToolResult:
        """창을 확인하지 못했다. 이미 보낸 질문은 그대로 두고, 너무 오래 이어지면 그만둔다."""
        if turn.unverified_since is None:
            turn.unverified_since = time.monotonic()
        if time.monotonic() - turn.unverified_since >= self._timing.unverified:
            return _last_result(turn.record.log.answer, UNVERIFIED_TEXT)
        return turn.result or PendingResult()

    # 창

    def _current(self, turn_id: str) -> _Turn:
        if self._turn is None or self._turn.id != turn_id:
            raise self._failure("unknown_turn")
        return self._turn

    def _require_window(self) -> Window:
        window = self._window(self._target)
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

    @staticmethod
    def _is_tool(args: str) -> bool:
        return _is_grok(args)

    def _command_timeout(self) -> float:
        return _TMUX_TIMEOUT


def _is_grok(args: str) -> bool:
    """입력칸이 있는 그록. 글 하나만 처리하고 끝나는 그록(-p)은 뺀다.

    커서도 ~/.grok 아래의 프로그램을 쓴다. 폴더만 보고 그록이라고 하지 않는다.
    """
    words = args.split()
    return _GROK.fullmatch(os.path.basename(words[0])) is not None and _HEADLESS.isdisjoint(words[1:2])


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


def _question(turn: _Turn, screen: Screen) -> Optional[QuestionResult]:
    questions = turn.record.log.questions
    if questions:
        return _question_result(questions)
    if screen.asking:
        return QuestionResult(prompt=UNREAD_QUESTION_TEXT)
    if turn.record.turns.waited() >= _APPROVAL_SECONDS:
        return QuestionResult(prompt=APPROVAL_TEXT)
    return None


def _question_result(questions: Tuple[RecordedQuestion, ...]) -> QuestionResult:
    """메신저에서 고를 수 없어서 보기까지 글에 적는다."""
    parts = []
    for question in questions:
        lines = [question.title]
        for number, (label, detail) in enumerate(question.options, 1):
            lines.append("%d. %s" % (number, label) + ("\n   " + detail if detail else ""))
        parts.append("\n".join(lines))
    return QuestionResult(prompt="\n\n".join(parts), multi=any(question.multi for question in questions))
