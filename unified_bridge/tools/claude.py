"""이미 떠 있는 tmux 창의 클로드 코드에 글을 넣고 답을 읽는 부품.

클로드를 켜거나 끄지 않는다. 글은 tmux 로 넣고, 답은 대화 기록(jsonl)에서 읽는다.

질문(AskUserQuestion)은 화면에서도 읽는다. 클로드 2.1.295 부터는 질문이 떠 있는 동안 기록에
질문 줄이 없고, 답한 뒤에야 질문과 답이 함께 적힌다.

엔터와 숫자 키는 화면을 다시 읽어 확인한 뒤에만 보낸다. 엉뚱한 화면에 떨어진 엔터는 1번
보기를 고르거나 도구 사용을 허가한다.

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
from typing import Callable, Optional, Sequence, Tuple

from ..ports import ToolBusy, ToolRefused
from ..types import (
    OK,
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
from .claude_record import RecordedQuestion, Session, Transcript, TurnLog, read_session
from .claude_screen import Option, Screen, ScreenQuestion, compact, read_screen
from .terminal_text import clean
from .tmux_tool import TmuxTool, Window, with_attachments
from .tmux_tool import exact_target as _exact_target  # noqa: F401  시험이 이 이름으로 부른다

log = logging.getLogger("unified_bridge.claude")

APPROVAL_TEXT = "컴퓨터 화면에서 승인이 필요해요. 여기서는 답할 수 없어요."
GONE_TEXT = "클로드 창이 닫혔거나 클로드가 꺼졌어요. 컴퓨터를 확인해 주세요."
UNVERIFIED_TEXT = "클로드 창의 상태를 확인하지 못했어요. 컴퓨터를 확인해 주세요."
FAILED_TEXT = "클로드가 답하다가 오류를 냈어요. 컴퓨터 화면을 확인해 주세요."
INTERRUPTED_TEXT = "컴퓨터에서 작업을 멈췄어요."
REPLACED_TEXT = "컴퓨터에서 새 대화를 시작해서 답을 받지 못했어요."
STOPPED_TEXT = "클로드가 답을 남기지 않고 멈췄어요. 컴퓨터 화면을 확인해 주세요."
CLIPPED_TEXT = "클로드가 물어보고 있어요. 질문이 창보다 길어서 다 읽지 못했어요."

_ANSWER_MAX = 500
# 까닭 코드마다 사용자에게 보일 문구. 여기 없는 코드에는 뼈대의 문구가 나간다.
REFUSALS = {
    # 글 넣기
    "slash_command_unsupported": "「/」로 시작하는 명령은 메신저에서 쓸 수 없어요. 컴퓨터에서 직접 입력해 주세요.",
    "empty_prompt": "전달할 글자가 없어요. 글을 적어서 다시 보내 주세요.",
    "bad_attachment_path": "파일을 저장한 곳의 이름 때문에 클로드에 전달하지 못했어요.",
    "claude_not_in_window": GONE_TEXT,
    "session_unknown": "클로드의 대화 기록을 찾지 못해서 전달하지 않았어요. 컴퓨터를 확인해 주세요.",
    "paste_unconfirmed": "글이 클로드 입력칸에 들어갔는지 확인하지 못해서 보내지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "landing_unconfirmed": "클로드가 글을 받았는지 확인하지 못했어요. 다시 보내기 전에 컴퓨터 화면을 확인해 주세요.",
    # 답 넣기
    "window_gone": GONE_TEXT,
    "window_scrolled": "컴퓨터에서 클로드 창을 위로 올려 둬서 답을 넣지 못했어요. 창을 맨 아래로 내린 뒤 다시 답해 주세요.",
    "question_gone": "지금 클로드 화면에 이 질문이 보이지 않아서 답을 넣지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "question_refused": "질문이 취소돼서 답이 전달되지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "answer_box_in_use": "컴퓨터에서 답을 고르거나 적는 중이라 넣지 않았어요. 컴퓨터에서 답해 주세요.",
    "answer_too_long": "답이 너무 길어요. %d자 안으로 줄여서 다시 보내 주세요." % _ANSWER_MAX,
    "answer_unconfirmed": "답이 들어갔는지 확인하지 못했어요. 다시 답하기 전에 컴퓨터 화면을 확인해 주세요.",
    "bad_choice": "이 답은 메신저에서 넣을 수 없어요. 컴퓨터에서 답해 주세요.",
    "empty_choice": "고른 항목이 없어요. 하나 이상 고른 뒤 다시 눌러 주세요.",
}

_SLASH_COMMAND = re.compile(r"/[A-Za-z][\w:-]*(?:\s|$)")
_TMUX_TIMEOUT = 5.0
_SETTLED_SECONDS = 3.0


class ClaudeToolError(ToolRefused):
    """코드 한 낱말과, 그 코드에 정해 둔 문구만 담는다."""

    def __init__(self, code: str) -> None:
        super().__init__(code, REFUSALS.get(code, ""))


class _TmuxRefused(ClaudeToolError):
    """tmux 가 0 이 아닌 값으로 끝났다. 시간 초과나 실행 실패와 달리 tmux 의 대답이다."""


@dataclass(frozen=True)
class Timing:
    """기다리는 시간(초). poll 은 아무것도 기다리지 않는다."""

    paste: float = 3.0  # 붙여 넣은 글이 입력칸에 보일 때까지
    landing: float = 15.0  # 넣은 글이 기록에 적힐 때까지. 훅이 있으면 늦게 적힌다
    answer: float = 5.0  # 질문의 답이 기록에 적힐 때까지
    idle_grace: float = 20.0  # 끝맺음 없이 쉬는 화면을 멈춘 것으로 볼 때까지
    unverified: float = 60.0  # 창 상태를 이어서 확인하지 못할 때 그만둘 때까지
    step: float = 0.1


@dataclass
class _Turn:
    id: str
    window: Window
    transcript: Transcript
    log: TurnLog
    status: str = ""
    moved: bool = False  # 기록이 새 대화 파일로 넘어갔다
    question: Optional[ScreenQuestion] = None
    result: Optional[QuestionResult] = None
    settled: Tuple[str, ...] = ()  # 방금 답한 질문. 화면이 늦게 지워져도 다시 묻지 않는다
    settled_until: float = 0.0
    idle_since: Optional[float] = None
    unverified_since: Optional[float] = None  # 창 상태를 확인하지 못하기 시작한 때


class ClaudeTool(TmuxTool):
    """target 은 tmux 대상 창이다(세션 이름, 세션:창.칸, %번호)."""

    _name = "claude_tool"
    _log = log
    _error = ClaudeToolError
    _tmux_refused = _TmuxRefused

    def __init__(
        self,
        target: str,
        projects_dir: Optional[Path] = None,
        tmux: Sequence[str] = ("tmux",),
        ps: Sequence[str] = ("ps",),
        timing: Timing = Timing(),
    ) -> None:
        super().__init__(target, tmux, ps)
        self._projects_dir = projects_dir or Path.home() / ".claude" / "projects"
        self._timing = timing
        self._step = timing.step
        self._turn: Optional[_Turn] = None

    # 뼈대가 부르는 함수

    def capabilities(self) -> Capabilities:
        """창에 클로드가 없으면 예외를 낸다. 뼈대는 그때 시작을 거절한다."""
        self._require_window()
        return Capabilities(queue=True, photo=True, file=True, voice=True, approval=True, typing=True)

    def submit(self, turn: Turn) -> str:
        text = _prompt(turn)
        window = self._require_window()
        session = read_session(self._projects_dir, window.pid)
        if session is None:
            raise self._failure("session_unknown")
        screen = self._screen(window)
        if window.scrolled or screen.composer != "" or not _resting(screen, session.status):
            raise ToolBusy()

        transcript = Transcript(self._projects_dir, session.id)
        transcript.skip_to_end()
        current = _Turn("claude-" + secrets.token_hex(8), window, transcript, TurnLog(text, time.time()))
        self._paste(window, text)
        # 글이 입력칸에 보이기 전에 친 엔터는 먹히거나 다른 화면에 떨어진다.
        if not self._wait(self._timing.paste, lambda: self._screen(window).composer):
            raise self._failure("paste_unconfirmed")
        self._press(window, "Enter")
        if not self._wait(self._timing.landing, lambda: self._landed(current)):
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
        code = self._answer(turn, choice)
        if code:
            log.info("answer_refused code=%s", code)
            return Result(code, notice=REFUSALS.get(code, ""))
        if turn.question is not None:
            turn.settled = turn.question.key
            turn.settled_until = time.monotonic() + _SETTLED_SECONDS
        turn.question = turn.result = None
        return OK

    # 답 읽기

    def _progress(self, turn: _Turn) -> ToolResult:
        record = turn.log
        alive = self._still_there(turn.window)
        replies = record.answered + record.refused
        self._follow(turn)
        if record.closed:
            return FinalResult(text=record.text)
        if record.failed:
            return ErrorResult(FAILED_TEXT)
        if record.interrupted:
            return ErrorResult(INTERRUPTED_TEXT)
        if record.replaced:
            return ErrorResult(REPLACED_TEXT)
        if alive is False:
            return _last_result(record, GONE_TEXT)

        screen = self._look(turn) if alive else None
        if screen is None:
            if record.answered + record.refused > replies:
                turn.question = turn.result = None  # 컴퓨터에서 답했다
            return self._unverified(turn)
        if turn.unverified_since is not None:
            if turn.idle_since is not None:  # 못 본 동안은 쉰 시간으로 세지 않는다
                turn.idle_since += time.monotonic() - turn.unverified_since
            turn.unverified_since = None

        if screen.approval:
            return ErrorResult(APPROVAL_TEXT)
        resting = _resting(screen, turn.status)
        if not resting:
            turn.idle_since = None
        elif turn.idle_since is None:
            turn.idle_since = time.monotonic()
        if resting and record.ended and record.text:
            return FinalResult(text=record.text)
        if resting and time.monotonic() - turn.idle_since >= self._timing.idle_grace:
            if record.ended or record.unmarked:
                return FinalResult(text=record.text)
            return ErrorResult(STOPPED_TEXT)
        return self._open_question(turn, screen) or PendingResult()

    def _unverified(self, turn: _Turn) -> ToolResult:
        """창을 확인하지 못했다. 이미 보낸 질문은 그대로 두고, 너무 오래 이어지면 그만둔다."""
        if turn.unverified_since is None:
            turn.unverified_since = time.monotonic()
        if time.monotonic() - turn.unverified_since >= self._timing.unverified:
            return _last_result(turn.log, UNVERIFIED_TEXT)
        return turn.result or PendingResult()

    def _open_question(self, turn: _Turn, screen: Screen) -> Optional[QuestionResult]:
        shown = screen.question
        if shown is not None:
            if shown.key == turn.settled and time.monotonic() < turn.settled_until:
                return None
            # 창 크기가 바뀌어 잠깐 못 읽어도 이미 보낸 질문은 그대로 둔다.
            if turn.question is None or (shown.readable and shown.key != turn.question.key):
                turn.question = shown
                turn.result = _question_result(shown, turn.log.questions)
            return turn.result
        if turn.question is not None and screen.composer is None:
            return turn.result  # 화면을 다시 그리는 중이다
        turn.question = None
        # 옛 판은 질문을 띄우기 전에 기록부터 적는다.
        turn.result = _recorded_result(turn.log.questions[0]) if turn.log.questions else None
        return turn.result

    def _landed(self, turn: _Turn) -> bool:
        self._follow(turn)
        return turn.log.started

    def _follow(self, turn: _Turn) -> None:
        """새로 쓰인 기록을 읽는다. 그 클로드가 새 대화로 넘어갔으면 따라간다."""
        session: Optional[Session] = read_session(self._projects_dir, turn.window.pid)
        for record in turn.transcript.read():
            turn.log.feed(record, turn.moved)
        if session is None:
            return
        turn.status = session.status
        if session.id != turn.transcript.session_id:
            turn.transcript = Transcript(self._projects_dir, session.id)
            turn.moved = True
            for record in turn.transcript.read():
                turn.log.feed(record, turn.moved)

    # 질문에 답하기. 빈 문자열이면 성공이고, 아니면 까닭 코드다.

    def _answer(self, turn: _Turn, choice: Choice) -> str:
        question = turn.question
        window = self._window(turn.window.pane)
        if window is None or window.pid != turn.window.pid:
            return "window_gone"
        if window.scrolled:
            return "window_scrolled"
        shown = self._shown(turn, question) if question is not None else None
        if shown is None:
            return "question_gone"
        if shown.typed or (shown.freeform and shown.cursor == shown.freeform):
            return "answer_box_in_use"  # 숫자 키가 글자로 들어간다
        numbers = sorted({index + 1 for index in choice.options})
        if any(not 1 <= number <= min(9, len(shown.options)) for number in numbers):
            return "bad_choice"

        text = " ".join(clean(choice.text).split())
        before = (turn.log.answered, turn.log.refused)
        if text:
            if numbers or shown.multi or not shown.freeform:
                return "bad_choice"
            code = self._write(turn, shown, text)
        elif shown.multi:
            code = self._pick_many(turn, shown, frozenset(numbers))
        elif len(numbers) == 1:
            code = self._pick_one(turn, shown, numbers[0])
        else:
            code = "bad_choice"
        return code or self._confirm(turn, shown, before)

    def _pick_one(self, turn: _Turn, question: ScreenQuestion, number: int) -> str:
        if not question.preview:
            self._press(turn.window, str(number))
            return ""
        if question.cursor != number:
            self._press(turn.window, str(number))
            if not self._wait_shown(turn, question, lambda now: now.cursor == number):
                return "answer_unconfirmed"
        self._press(turn.window, "Enter")
        return ""

    def _pick_many(self, turn: _Turn, question: ScreenQuestion, wanted: frozenset) -> str:
        if not wanted:
            return "empty_choice"
        checked = question.checked
        if question.on_step and checked != wanted:
            return "answer_box_in_use"  # 커서가 Submit 에 있을 때 숫자 키가 하는 일은 확인하지 못했다
        for number in sorted(checked ^ wanted):
            checked = checked ^ {number}
            self._press(turn.window, str(number))
            if not self._wait_shown(turn, question, lambda now: now.checked == checked):
                return "answer_unconfirmed"
        if not question.on_step:
            self._press(turn.window, "Right")
            if not self._wait(self._timing.answer, lambda: self._stepped(turn, question)):
                return "answer_unconfirmed"
        now = self._shown(turn, question)
        if now is not None and now.on_step and now.checked == wanted:
            self._press(turn.window, "Enter")
        return ""

    def _write(self, turn: _Turn, question: ScreenQuestion, text: str) -> str:
        if len(text) > _ANSWER_MAX:
            return "answer_too_long"
        self._press(turn.window, str(question.freeform))
        if not self._wait_shown(turn, question, lambda now: now.cursor == now.freeform and not now.typed):
            return "answer_unconfirmed"
        self._type(turn.window, text)
        if not self._wait_shown(turn, question, lambda now: compact(now.typed) == compact(text)):
            return "answer_unconfirmed"
        self._press(turn.window, "Enter")
        return ""

    def _confirm(self, turn: _Turn, question: ScreenQuestion, before: Tuple[int, int]) -> str:
        """기록에 답 줄이 생겨야 성공이다. 질문이 여러 개면 다음 질문으로 넘어간 것도 성공이다."""
        submitted = False
        deadline = time.monotonic() + self._timing.answer
        while True:
            self._follow(turn)
            if turn.log.answered > before[0]:
                return ""
            if turn.log.refused > before[1]:
                return "" if question.review else "question_refused"
            now = self._screen(turn.window).question
            if now is not None and now.readable and now.key != question.key:
                if now.review and not submitted:
                    # 답을 다 골랐을 때 한 번 더 묻는 제출 확인이다. 사용자는 이미 골랐다.
                    self._press(turn.window, "1")
                    submitted = True
                    deadline = time.monotonic() + self._timing.answer
                elif question.tabs and not now.review:
                    return ""
            if time.monotonic() >= deadline:
                return "answer_unconfirmed"
            time.sleep(self._timing.step)

    def _shown(self, turn: _Turn, question: ScreenQuestion) -> Optional[ScreenQuestion]:
        """그 질문이 지금 화면에 온전히 떠 있으면 돌려준다."""
        now = self._screen(turn.window).question
        return now if now is not None and now.readable and now.key == question.key else None

    def _wait_shown(
        self, turn: _Turn, question: ScreenQuestion, check: Callable[[ScreenQuestion], bool]
    ) -> bool:
        def ready() -> bool:
            now = self._shown(turn, question)
            return now is not None and check(now)

        return self._wait(self._timing.answer, ready)

    def _stepped(self, turn: _Turn, question: ScreenQuestion) -> bool:
        now = self._screen(turn.window).question
        return now is not None and now.readable and (now.on_step or now.key != question.key)

    # tmux 와 프로세스

    def _current(self, turn_id: str) -> _Turn:
        if self._turn is None or self._turn.id != turn_id:
            raise self._failure("unknown_turn")
        return self._turn

    def _look(self, turn: _Turn) -> Optional[Screen]:
        """화면을 읽지 못하면 None."""
        try:
            return self._screen(turn.window)
        except ClaudeToolError:
            return None

    def _require_window(self) -> Window:
        window = self._window(self._target)
        if window is None:
            raise self._failure("claude_not_in_window")
        return window

    def _screen(self, window: Window) -> Screen:
        return read_screen(self._capture(window))

    @staticmethod
    def _is_tool(args: str) -> bool:
        return _is_claude(args)

    def _command_timeout(self) -> float:
        return _TMUX_TIMEOUT


def _is_claude(args: str) -> bool:
    words = args.split()
    if os.path.basename(words[0]) == "claude" or "/claude/versions/" in words[0]:
        return True
    script = words[1] if len(words) > 1 else ""
    return os.path.basename(words[0]) in ("node", "bun") and (
        os.path.basename(script) == "claude" or "/claude-code/" in script
    )


def _last_result(record: TurnLog, reason: str) -> ToolResult:
    """더 기다리지 않고 끝낼 때. 끝맺은 답이 있으면 그 답을 준다."""
    return FinalResult(text=record.text) if record.ended and record.text else ErrorResult(reason)


def _resting(screen: Screen, status: str) -> bool:
    return screen.composer is not None and not screen.working and status in ("", "idle")


def _prompt(turn: Turn) -> str:
    text = with_attachments(turn, ClaudeToolError)
    if _SLASH_COMMAND.match(text.lstrip()):
        # 명령은 기록에 글로 남지 않아 확인할 수 없고, 답이 없어 끝도 알 수 없다.
        raise ClaudeToolError("slash_command_unsupported")
    if text.startswith("!"):
        text = " " + text  # 첫 글자 ! 는 셸 명령으로 실행된다
    if text.endswith("\\"):
        text += "\n"  # 끝의 \ 와 엔터가 만나면 보내지 않고 줄을 바꾼다
    return text


def _question_result(shown: ScreenQuestion, recorded: Tuple[RecordedQuestion, ...]) -> QuestionResult:
    if not shown.readable:
        return QuestionResult(prompt=CLIPPED_TEXT)
    for question in recorded:
        if compact(question.title) == shown.key[0] and len(question.options) == len(shown.options):
            return _result(question.title, question.options, shown.multi, bool(shown.freeform))
    return _result(shown.title, shown.options, shown.multi, bool(shown.freeform))


def _recorded_result(question: RecordedQuestion) -> QuestionResult:
    return _result(question.title, question.options, question.multi, True)


def _result(title: str, options: Tuple[Option, ...], multi: bool, freeform: bool) -> QuestionResult:
    prompt = title
    if any(option.detail for option in options):
        prompt += "\n"
        for number, option in enumerate(options, 1):
            prompt += "\n%d. %s" % (number, option.label)
            if option.detail:
                prompt += "\n   " + option.detail
    return QuestionResult(
        prompt=prompt,
        options=tuple(option.label for option in options),
        multi=multi,
        # 여러 개 고르기에서 직접 쓰는 칸을 채우는 키는 확인하지 못했다.
        free_text=freeform and not multi,
    )
