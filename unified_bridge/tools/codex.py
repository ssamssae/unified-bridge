"""이미 떠 있는 tmux 창의 코덱스 CLI 에 글을 넣고 답을 읽는 부품.

코덱스를 켜거나 끄지 않는다. 글은 tmux 로 넣고, 답은 코덱스가 남기는 기록에서 읽는다. 화면에서는 입력칸이
비었는지, 일하는 중인지, 무엇을 묻고 있는지만 읽는다.

엔터는 넣은 글이 입력칸에 보일 때만 친다. 허가 창과 업데이트 창은 엔터 하나로 명령을 실행하거나 새 판을
설치한다. 그런 창이 떠 있으면 아무것도 넣지 않는다.

질문과 허가는 알리기만 하고 키를 보내지 않는다. 글자 키 하나가 명령 실행을 허가한다.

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
from .codex_record import Conversation, TurnLog
from .codex_screen import PASTE_CHIP, Screen, read_screen
from .grok_record import RecordedQuestion
from .terminal_text import compact
from .tmux_tool import TmuxTool, Window, with_attachments

log = logging.getLogger("unified_bridge.codex")

GONE_TEXT = "코덱스 창이 닫혔거나 코덱스가 꺼졌어요. 컴퓨터를 확인해 주세요."
UNVERIFIED_TEXT = "코덱스 창의 상태를 확인하지 못했어요. 컴퓨터를 확인해 주세요."
FAILED_TEXT = "코덱스가 답하다가 오류를 냈어요. 컴퓨터 화면을 확인해 주세요."
LIMIT_TEXT = "코덱스의 사용 한도를 다 써서 답을 받지 못했어요. 한도가 풀린 뒤에 다시 보내 주세요."
INTERRUPTED_TEXT = "컴퓨터에서 작업을 멈췄어요."
REPLACED_TEXT = "컴퓨터에서 다른 글을 넣어서 이 글의 답을 받지 못했어요. 컴퓨터 화면을 확인해 주세요."
STOPPED_TEXT = "코덱스가 답을 남기지 않고 멈췄어요. 컴퓨터 화면을 확인해 주세요."
UNREAD_ANSWER_TEXT = "코덱스의 대화 기록을 찾지 못해서 답을 읽지 못했어요. 컴퓨터 화면을 확인해 주세요."
# 아래 둘에는 뼈대가 「컴퓨터에서 답해 주세요」를 붙인다.
APPROVAL_TEXT = "코덱스가 컴퓨터 화면에서 허가를 기다려요."
UNREAD_QUESTION_TEXT = "코덱스가 물어보고 있어요. 질문을 읽지 못했어요."

# 까닭 코드마다 사용자에게 보일 문구. 여기 없는 코드에는 뼈대의 문구가 나간다.
REFUSALS = {
    "slash_command_unsupported": "「/」로 시작하는 명령은 메신저에서 쓸 수 없어요. 컴퓨터에서 직접 입력해 주세요.",
    "empty_prompt": "전달할 글자가 없어요. 글을 적어서 다시 보내 주세요.",
    "bad_attachment_path": "파일을 저장한 곳의 이름 때문에 코덱스에 전달하지 못했어요.",
    "codex_not_in_window": GONE_TEXT,
    "paste_unconfirmed": "글이 코덱스 입력칸에 들어갔는지 확인하지 못해서 보내지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "landing_unconfirmed": "코덱스가 글을 받았는지 확인하지 못했어요. 다시 보내기 전에 컴퓨터 화면을 확인해 주세요.",
    "answer_unsupported": "코덱스의 질문에는 메신저에서 답할 수 없어요. 컴퓨터에서 답해 주세요.",
}
# 턴이 답 없이 끝난 까닭
_ENDINGS = {
    "success": STOPPED_TEXT,
    "error": FAILED_TEXT,
    "usage_limit_exceeded": LIMIT_TEXT,
    "interrupted": INTERRUPTED_TEXT,
    "replaced": REPLACED_TEXT,
}

_SLASH_COMMAND = re.compile(r"/[A-Za-z][\w:-]*(?:\s|$)")
_OPEN_MENU = re.compile(r"(?:^|\s)[@$]\S*$")
_MEMORY_NOTE = re.compile(r"<oai-mem-citation>.*?</oai-mem-citation>", re.DOTALL)
# 입력칸이 없는 코덱스. 서버(app-server)와 글 하나만 처리하는 것(exec)이 같은 이름으로 돈다.
_NOT_CHAT = frozenset({
    "agents", "app-server", "e", "exec", "exec-server", "mcp", "mcp-server", "remote-control", "review", "sandbox",
})
_COMMAND_TIMEOUT = 5.0
_TAIL_LETTERS = 12


class CodexToolError(ToolRefused):
    """코드 한 낱말과, 그 코드에 정해 둔 문구만 담는다."""

    def __init__(self, code: str) -> None:
        super().__init__(code, REFUSALS.get(code, ""))


class _TmuxRefused(CodexToolError):
    """tmux 가 0 이 아닌 값으로 끝났다. 시간 초과나 실행 실패와 달리 tmux 의 대답이다."""


@dataclass(frozen=True)
class Timing:
    """기다리는 시간(초). poll 은 아무것도 기다리지 않는다."""

    paste: float = 3.0  # 붙여 넣은 글이 입력칸에 보일 때까지
    enter: float = 3.0  # 엔터가 먹히지 않은 것으로 보고 한 번 더 칠 때까지
    landing: float = 12.0  # 그 뒤로 넣은 글이 기록에 적힐 때까지
    idle_grace: float = 60.0  # 끝 표시 없이 쉬는 화면을 끝난 것으로 볼 때까지
    unverified: float = 60.0  # 창 상태를 이어서 확인하지 못할 때 그만둘 때까지
    step: float = 0.1


@dataclass
class _Turn:
    id: str
    window: Window
    record: Conversation
    question: Optional[QuestionResult] = None  # 지금 떠 있는 질문
    idle_since: Optional[float] = None
    unverified_since: Optional[float] = None  # 창 상태를 확인하지 못하기 시작한 때


class CodexTool(TmuxTool):
    """target 은 tmux 대상 창이다(세션 이름, 세션:창.칸, %번호)."""

    _name = "codex_tool"
    _log = log
    _error = CodexToolError
    _tmux_refused = _TmuxRefused

    def __init__(
        self,
        target: str,
        codex_dir: Optional[Path] = None,
        tmux: Sequence[str] = ("tmux",),
        ps: Sequence[str] = ("ps",),
        timing: Timing = Timing(),
    ) -> None:
        super().__init__(target, tmux, ps)
        self._codex_dir = codex_dir or Path.home() / ".codex"
        self._timing = timing
        self._step = timing.step
        self._turn: Optional[_Turn] = None

    # 뼈대가 부르는 함수

    def capabilities(self) -> Capabilities:
        """창에 코덱스가 없으면 예외를 낸다. 뼈대는 그때 시작을 거절한다."""
        self._require_window()
        return Capabilities(queue=True, photo=True, file=True, voice=True, approval=False, typing=True)

    def submit(self, turn: Turn) -> str:
        text = _prompt(turn)
        window = self._require_window()
        screen = self._screen(window)
        if window.scrolled or not screen.resting or screen.composer:
            raise ToolBusy()
        current = _Turn("codex-" + secrets.token_hex(8), window, Conversation(self._codex_dir, text))
        if not self._put(window, text):
            raise self._failure("paste_unconfirmed")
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

    def _put(self, window: Window, text: str) -> bool:
        """글을 넣고 입력칸에 보일 때까지 기다린다. 긴 글은 끝만 보이거나 [Pasted Content] 로 줄어든다."""
        end = compact(text)[-_TAIL_LETTERS:]
        self._paste(window, text)

        def shown() -> bool:
            screen = self._screen(window)
            return bool(screen.composer) and (end in screen.below or PASTE_CHIP.search(screen.below) is not None)

        return self._wait(self._timing.paste, shown)

    def _land(self, turn: _Turn) -> bool:
        """코덱스가 글을 받았으면 True. 글은 다시 넣지 않는다."""
        before = self._screen(turn.window)
        self._press(turn.window, "Enter")
        if self._wait(self._timing.enter, lambda: self._landed(turn)):
            return True
        now = self._screen(turn.window)
        if now.resting and now.composer and compact(now.composer) == compact(before.composer or ""):
            self._press(turn.window, "Enter")  # 엔터가 먹히지 않아 글이 입력칸에 그대로 있다
        if self._wait(self._timing.landing, lambda: self._landed(turn)):
            return True
        # 기록은 늦을 수 있다. 입력칸이 비고 일을 시작했으면 받은 것이다.
        now = self._screen(turn.window)
        return now.composer == "" and now.working

    @staticmethod
    def _landed(turn: _Turn) -> bool:
        turn.record.follow()
        return turn.record.log is not None

    # 답 읽기

    def _progress(self, turn: _Turn) -> ToolResult:
        alive = self._still_there(turn.window)
        turn.record.follow()
        record = turn.record.log
        if record is not None and record.ended:
            return _last_result(record, _ENDINGS.get(record.ended, STOPPED_TEXT), record.ended == "success")
        if alive is False:
            return _last_result(record, GONE_TEXT)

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
        if turn.idle_since is not None and now - turn.idle_since >= self._timing.idle_grace:
            return _last_result(record, STOPPED_TEXT if record is not None else UNREAD_ANSWER_TEXT)
        turn.question = _question(record.questions if record is not None else (), screen)
        return turn.question or PendingResult()

    def _unverified(self, turn: _Turn) -> ToolResult:
        """창을 확인하지 못했다. 이미 보낸 질문은 그대로 두고, 너무 오래 이어지면 그만둔다."""
        if turn.unverified_since is None:
            turn.unverified_since = time.monotonic()
        if time.monotonic() - turn.unverified_since >= self._timing.unverified:
            return _last_result(turn.record.log, UNVERIFIED_TEXT)
        return turn.question or PendingResult()

    # 창

    def _current(self, turn_id: str) -> _Turn:
        if self._turn is None or self._turn.id != turn_id:
            raise self._failure("unknown_turn")
        return self._turn

    def _require_window(self) -> Window:
        window = self._window(self._target)
        if window is None:
            raise self._failure("codex_not_in_window")
        return window

    def _look(self, turn: _Turn) -> Optional[Screen]:
        """화면을 읽지 못하면 None."""
        try:
            return self._screen(turn.window)
        except CodexToolError:
            return None

    def _screen(self, window: Window) -> Screen:
        return read_screen(self._capture(window))

    @staticmethod
    def _is_tool(args: str) -> bool:
        words = args.split()
        return os.path.basename(words[0]) == "codex" and _NOT_CHAT.isdisjoint(words[1:2])

    def _command_timeout(self) -> float:
        return _COMMAND_TIMEOUT


def _prompt(turn: Turn) -> str:
    text = with_attachments(turn, CodexToolError)
    if _SLASH_COMMAND.match(text.lstrip()):
        # 명령은 기록에 글로 남지 않아 확인할 수 없고, 답이 없어 끝도 알 수 없다.
        raise CodexToolError("slash_command_unsupported")
    if text[0] in "!/":
        text = " " + text  # 첫 글자 ! 는 셸 명령, / 는 명령 목록을 연다
    if _OPEN_MENU.search(text):
        text += " "  # 끝의 @이름 과 $이름 은 고르는 목록을 띄워 둔다. 그때 친 엔터는 보내기가 아니라 고르기다
    return text


def _last_result(record: Optional[TurnLog], reason: str, finished: bool = True) -> ToolResult:
    """끝낼 때. 받아 둔 답이 있으면 그 글을 준다. 멈췄거나 오류로 끝난 턴의 답은 덜 쓴 것이라 까닭을 준다."""
    answer = _MEMORY_NOTE.sub("", record.answer).strip() if record is not None and finished else ""
    return FinalResult(text=answer) if answer else ErrorResult(reason)


def _question(questions: Tuple[RecordedQuestion, ...], screen: Screen) -> Optional[QuestionResult]:
    if screen.approval:
        return QuestionResult(prompt=APPROVAL_TEXT)
    if questions:
        return _question_result(questions)
    return QuestionResult(prompt=UNREAD_QUESTION_TEXT) if screen.asking else None


def _question_result(questions: Tuple[RecordedQuestion, ...]) -> QuestionResult:
    """메신저에서 고를 수 없어서 보기까지 글에 적는다."""
    parts = []
    for question in questions:
        lines = [question.title]
        for number, (label, detail) in enumerate(question.options, 1):
            lines.append("%d. %s" % (number, label) + ("\n   " + detail if detail else ""))
        parts.append("\n".join(lines))
    return QuestionResult(prompt="\n\n".join(parts), multi=any(question.multi for question in questions))
