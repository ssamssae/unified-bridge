"""이미 떠 있는 tmux 창의 클로드 코드에 글을 넣고 답을 읽는 부품.

클로드를 켜거나 끄지 않는다. 글은 tmux 로 넣고, 답은 대화 기록(jsonl)에서 읽는다.

질문(AskUserQuestion)은 화면에서도 읽는다. 클로드 2.1.295 부터는 질문이 떠 있는 동안 기록에
질문 줄이 없고, 답한 뒤에야 질문과 답이 함께 적힌다.

도구 허가(claude_permit)도 화면에서 읽는다. 허락하면 도구 호출이 바로 기록에 적힌다. 그때 보여 준 것과 견준다.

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
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import AbstractSet, Callable, List, Optional, Sequence, Tuple

from ..feedback import stuck
from ..language import tr
from ..ports import ALREADY_ENDED, ToolBusy, ToolRefused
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
from .claude_fold import ends, holds, within
from .claude_permit import ALLOW, Permit
from .claude_permit import question as _permit_question
from .claude_record import RecordedQuestion, Session, Transcript, TurnLog, read_session
from .claude_screen import Box, Option, Screen, ScreenQuestion, compact, read_screen
from .terminal_text import clean
from .tmux_tool import FOLDER_CHANGED_TEXT, UNKNOWN_SECONDS, TmuxTool, Window, anywhere, with_attachments
from .tmux_tool import exact_target as _exact_target  # noqa: F401  시험이 이 이름으로 부른다

log = logging.getLogger("unified_bridge.claude")

APPROVAL_TEXT = "클로드가 컴퓨터 화면에서 허가를 기다려요. 「멈춰」라고 보내면 거절하고 멈춰요."
GONE_TEXT = "클로드 창이 닫혔거나 클로드가 꺼졌어요. 컴퓨터를 확인해 주세요."
UNVERIFIED_TEXT = stuck("클로드 창의 상태를 확인하지 못했어요. 컴퓨터를 확인해 주세요.")
FAILED_TEXT = "클로드가 답하다가 오류를 냈어요. 컴퓨터 화면을 확인해 주세요."
INTERRUPTED_TEXT = "컴퓨터에서 작업을 멈췄어요."
REJECTED_TEXT = "거절했어요. 클로드가 하던 일을 멈췄어요."
STOPPED_LATE_TEXT = "하던 일이 이제 멈췄어요."
LEFTOVER_TEXT = "컴퓨터의 클로드 입력칸에 보낸 글이 남아 있어요. 지워야 다음 글을 보낼 수 있어요."
COMMANDS_LEFT_TEXT = "클로드가 뒤에서 돌리던 명령은 컴퓨터에서 아직 돌고 있어요. 끄려면 컴퓨터의 클로드 창에서 꺼 주세요."
REPLACED_TEXT = "컴퓨터에서 새 대화를 시작해서 답을 받지 못했어요."
STOPPED_TEXT = stuck("클로드가 답을 남기지 않고 멈췄어요. 컴퓨터 화면을 확인해 주세요.")
CLIPPED_TEXT = "클로드가 물어보고 있어요. 질문이 창보다 길어서 다 읽지 못했어요."

_ANSWER_MAX = 500
# 까닭 코드마다 사용자에게 보일 문구. 여기 없는 코드에는 뼈대의 문구가 나간다.
REFUSALS = {
    # 글 넣기
    "slash_command_unsupported": "「/」로 시작하는 명령은 메신저에서 쓸 수 없어요. 컴퓨터에서 직접 입력해 주세요.",
    "empty_prompt": "전달할 글자가 없어요. 글을 적어서 다시 보내 주세요.",
    "bad_attachment_path": "파일을 저장한 곳의 이름 때문에 클로드에 전달하지 못했어요.",
    "claude_not_in_window": GONE_TEXT,
    "folder_changed": FOLDER_CHANGED_TEXT,
    "session_unknown": stuck("클로드의 대화 기록을 찾지 못해서 전달하지 않았어요. 컴퓨터를 확인해 주세요."),
    "folder_untrusted": "클로드가 이 폴더를 믿어도 되는지 물어보는 중이라 전달하지 않았어요. 한 번 고르면 계속 믿어요. "
    "컴퓨터 화면에서 고른 뒤 다시 보내 주세요.",
    "paste_unconfirmed": "글이 클로드 입력칸에 제대로 들어갔는지 확인하지 못해서 보내지 않았어요. 컴퓨터의 클로드 입력칸에 "
    "글이 남아 있으면 지워 주세요. 그래야 다음 글이 들어가요.",
    "paste_cleared": "글이 클로드 입력칸에 제대로 들어갔는지 확인하지 못해서 보내지 않았어요. 입력칸은 비워 두었어요. "
    "글을 짧게 나눠서 다시 보내 주세요.",
    "landing_unconfirmed": "클로드가 글을 받았는지 확인하지 못했어요. 다시 보내기 전에 컴퓨터 화면을 확인해 주세요.",
    # 답 넣기
    "window_gone": GONE_TEXT,
    "window_scrolled": "컴퓨터에서 클로드 창을 위로 올려 둬서 답을 넣지 못했어요. 창을 맨 아래로 내린 뒤 다시 답해 주세요.",
    "question_gone": "지금 클로드 화면에 이 질문이 보이지 않아서 답을 넣지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "question_refused": "질문이 취소돼서 답이 전달되지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "answer_box_in_use": "컴퓨터에서 답을 고르거나 적는 중이라 넣지 않았어요. 컴퓨터에서 답해 주세요.",
    "answer_too_long": "답이 너무 길어요. 500자 안으로 줄여서 다시 보내 주세요.",  # _ANSWER_MAX
    "answer_unconfirmed": "답이 들어갔는지 확인하지 못했어요. 다시 답하기 전에 컴퓨터 화면을 확인해 주세요.",
    "bad_choice": "이 답은 메신저에서 넣을 수 없어요. 컴퓨터에서 답해 주세요.",
    "empty_choice": "고른 항목이 없어요. 하나 이상 고른 뒤 다시 눌러 주세요.",
    "permit_differs": "허락한 것과 다른 일이 기록됐어요. 바로 컴퓨터 화면을 확인해 주세요.",
    # 멈추기
    "stop_scrolled": "컴퓨터에서 클로드 창을 위로 올려 둬서 멈추지 못했어요. 창을 맨 아래로 내린 뒤 다시 보내 주세요.",
    "stop_not_working": "클로드가 일하는 중인지 확인하지 못해서 멈추지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "stop_unconfirmed": "멈췄는지 확인하지 못했어요. 컴퓨터 화면을 확인해 주세요.",
}

_SLASH_COMMAND = re.compile(r"/[A-Za-z][\w:-]*(?:\s|$)")
_TMUX_TIMEOUT = 5.0
_SETTLED_SECONDS = 3.0
_WAITING_SECONDS = 5.0  # 클로드가 사람을 기다린다고 할 때, 모르는 화면을 알리기까지
# 세션 파일의 상태. shell 은 일은 끝났고 뒤에서 켜 둔 명령(개발 서버 따위)만 도는 때다. 그때도 글을 받는다
_SHELL = "shell"
_RESTING = ("", "idle", _SHELL)
_CLEAR_TRIES = 100  # 입력칸을 비우는 C-u 는 한 번에 화면의 한 줄을 지운다. 좁은 창에서는 줄이 많다


class ClaudeToolError(ToolRefused):
    """코드 한 낱말과, 그 코드에 정해 둔 문구만 담는다."""

    def __init__(self, code: str) -> None:
        super().__init__(code, tr(REFUSALS.get(code, "")))


class _TmuxRefused(ClaudeToolError):
    """tmux 가 0 이 아닌 값으로 끝났다. 시간 초과나 실행 실패와 달리 tmux 의 대답이다."""


@dataclass(frozen=True)
class Timing:
    """기다리는 시간(초). poll 은 아무것도 기다리지 않는다."""

    paste: float = 3.0  # 붙여 넣은 글이 입력칸에 보일 때까지
    landing: float = 15.0  # 넣은 글이 기록에 적힐 때까지. 훅이 있으면 늦게 적힌다
    answer: float = 5.0  # 질문의 답이 기록에 적힐 때까지
    unread: float = 3.0  # 허가 창을 읽지 못할 때, 다시 그리는 중으로 볼 때까지
    agent_record: float = 5.0  # 하위 에이전트의 도구 호출이 기록에 적힐 때까지. 창이 1~2초 먼저 뜬다
    record: float = 1.0  # 허락한 도구 호출이 기록에 적힐 때까지. 잰 것은 0.03초다
    stop: float = 8.0  # Esc 를 누른 뒤 멈춘 것이 보일 때까지
    idle_grace: float = 20.0  # 끝맺음 없이 쉬는 화면을 멈춘 것으로 볼 때까지
    unverified: float = 60.0  # 창 상태를 이어서 확인하지 못할 때 그만둘 때까지
    step: float = 0.1


@dataclass(frozen=True)
class _Asked:
    """메신저에 보낸 허가 하나. key 가 같으면 같은 창이다."""

    permit: Permit
    folder: str
    finished: int  # 그때까지 끝난 도구 호출의 수. 똑같은 창이 다시 떴는지 가린다
    result: QuestionResult
    early: bool = field(default=False, compare=False)  # 견줄 기록이 아직 적히지 않았을 수 있다

    @property
    def key(self) -> Tuple[object, ...]:
        return self.permit.key, self.folder, self.finished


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
    asked: Optional[_Asked] = None  # 지금 떠 있는 허가
    unread_since: Optional[float] = None  # 허가 창을 읽지 못하기 시작한 때
    early: Tuple[object, ...] = ()  # 기록이 적히기를 기다리는 허가와, 그 허가를 처음 본 때
    early_since: float = 0.0
    unknown_since: Optional[float] = None  # 모르는 화면이 뜬 때
    rejected: bool = False  # 메신저에서 거절했다. 클로드는 하던 일을 멈춘다
    settled: Tuple[object, ...] = ()  # 방금 답한 질문이나 허가. 화면이 늦게 지워져도 다시 묻지 않는다
    settled_until: float = 0.0
    idle_since: Optional[float] = None
    draft: str = ""  # Esc 를 누르기 전에 입력칸에 있던, 사람이 치던 글
    unverified_since: Optional[float] = None  # 창 상태를 확인하지 못하기 시작한 때
    stopping: bool = False  # 메신저에서 멈추라고 해서 Esc 를 눌렀다
    stopped: bool = False  # 그래서 멈춘 것을 확인했다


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
        folder: Callable[[], str] = anywhere,
    ) -> None:
        super().__init__(target, tmux, ps, folder)
        self._projects_dir = projects_dir or Path.home() / ".claude" / "projects"
        self._timing = timing
        self._step = timing.step
        self._turn: Optional[_Turn] = None
        self._unsent = ""  # 넣었지만 보내지 못해 입력칸에 남아 있을 수 있는 글

    # 뼈대가 부르는 함수

    def capabilities(self) -> Capabilities:
        """창에 클로드가 없으면 예외를 낸다. 뼈대는 그때 시작을 거절한다."""
        self._require_window()
        return Capabilities(
            queue=True, photo=True, file=True, voice=True, approval=True, typing=True, send_files=True, stop=True
        )

    def submit(self, turn: Turn) -> str:
        text = _prompt(turn)
        window = self._require_window()
        session, screen = read_session(self._projects_dir, window.pid), self._screen(window)
        if session is None:
            raise self._failure("folder_untrusted" if screen.trust else "session_unknown")
        if window.scrolled or not _resting(screen, session.status):
            raise ToolBusy()
        if screen.composer:
            # 앞에 보내지 못한 우리 글이 남아 있으면 지운다. 그대로 두면 다음 글이 하나도 들어가지 못한다.
            left, self._unsent = self._unsent, ""
            if not left or not self._take_back(window, left):
                raise ToolBusy()

        transcript = Transcript(self._projects_dir, session.id)
        transcript.skip_to_end()
        current = _Turn("claude-" + secrets.token_hex(8), window, transcript, TurnLog(text, time.time()))
        self._unsent = text
        self._paste(window, text)
        # 글이 입력칸에 보이기 전에 친 엔터는 먹히거나 다른 화면에 떨어진다.
        if not self._wait(self._timing.paste, lambda: self._pasted(window, text)):
            raise self._failure("paste_cleared" if self._take_back(window, text) else "paste_unconfirmed")
        self._press(window, "Enter")
        if not self._wait(self._timing.landing, lambda: self._landed(current)):
            raise self._failure("landing_unconfirmed")
        self._unsent = ""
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
        asked = turn.asked
        code = self._decide(turn, asked, choice) if asked is not None else self._answer(turn, choice)
        if asked is not None and code in ("", "answer_unconfirmed", "permit_differs"):
            # 확인하지 못한 창이 아직 있으면 새 질문으로 다시 보낸다. 옛 단추는 듣지 않는다.
            turn.settled, turn.settled_until = asked.key, time.monotonic() + _SETTLED_SECONDS
            turn.asked = turn.result = None
        elif turn.question is not None and code in ("", "answer_unconfirmed"):
            turn.settled, turn.settled_until = turn.question.key, time.monotonic() + _SETTLED_SECONDS
            turn.question = turn.result = None
        if code:
            log.info("answer_refused code=%s", code)
            return Result(code, notice=tr(REFUSALS.get(code, "")))
        turn.question = turn.result = None
        return OK

    def stop(self, turn_id: str) -> Result:
        turn = self._current(turn_id)
        code = self._stop(turn)
        if code:
            log.info("stop_refused code=%s", code)
            return Result(code, notice=tr(REFUSALS.get(code, "")))
        turn.stopped = True
        notices = [] if self._clear_returned(turn) else [tr(LEFTOVER_TEXT)]
        notices += [tr(COMMANDS_LEFT_TEXT)] if self._left_running(turn) else []
        return Result(notice="\n".join(notices))

    # 글 넣기

    def _pasted(self, window: Window, text: str) -> bool:
        """글이 입력칸에 보인다. 접혀서 다 보이지 않으면 넣은 글과 맞는지까지 본다."""
        screen = self._screen(window)
        if screen.box is None or not screen.box.folded:
            return bool(screen.composer)
        box = screen.box
        return not box.below and holds(screen.composer or "", box.columns, box.rows, box.above, text)

    def _take_back(self, window: Window, text: str) -> bool:
        """우리가 넣은 글을 입력칸에서 지운다. 비었으면 True.

        C-u 는 커서가 있는 마지막 줄을 지운다. 보이는 글이 넣은 글의 한 부분일 때만 누른다. 가려져 있던 줄은 지우는
        사이에 드러난다. 거기에 사람이 치던 글이 있으면 그 글을 남기고 그만둔다.
        """
        ours = ends
        for _ in range(_CLEAR_TRIES):
            before = composer, box = self._typed(window)
            if composer == "":
                return True
            if composer is None or box is None or box.below or not ours(composer, box.folded, text):
                return False
            ours = within
            self._press(window, "C-u")
            if not self._wait(self._timing.paste, lambda: self._typed(window) != before):
                return False
        return False

    def _typed(self, window: Window) -> Tuple[Optional[str], Optional[Box]]:
        """입력칸의 글과 모양. 빈 줄 하나만 지워도 모양은 바뀐다."""
        screen = self._screen(window)
        return screen.composer, screen.box

    # 멈추기

    def _stop(self, turn: _Turn) -> str:
        """Esc 를 한 번 누르고 멈춘 것을 본다. 빈 문자열이면 멈췄고, 아니면 까닭 코드다.

        일하는 중, 질문, 허가 화면의 Esc 는 모두 「중단」으로 기록되고, 물어보던 일은 하지 않는다.
        쉬는 화면에서 Esc 를 이어서 누르면 되감기 메뉴가 열린다. 그래서 일하는 중일 때만 누른다.
        """
        window = self._window(turn.window.pane)
        if window is None or window.pid != turn.window.pid:
            return "window_gone"
        if window.scrolled:
            return "stop_scrolled"
        if not self._wait(self._timing.answer, lambda: self._over(turn) or self._at_work(turn)):
            return "stop_not_working"
        if self._over(turn):
            return ALREADY_ENDED
        turn.stopping = True
        self._press(turn.window, "Escape")
        self._wait(self._timing.stop, lambda: turn.log.interrupted or self._over(turn) or self._returned(turn))
        if turn.log.interrupted or self._returned(turn):
            return ""
        return ALREADY_ENDED if self._over(turn) else "stop_unconfirmed"

    def _over(self, turn: _Turn) -> bool:
        """멈출 것도 없이 끝났다."""
        self._follow(turn)
        record = turn.log
        if record.closed or record.failed or record.replaced or (record.interrupted and not turn.stopping):
            return True
        return record.ended and bool(record.text) and _resting(self._screen(turn.window), turn.status)

    def _at_work(self, turn: _Turn) -> bool:
        """글을 치는 중이면 일하는 표시가 화면에서 사라진다. 그때는 세션 파일의 상태로 안다."""
        screen = self._screen(turn.window)
        turn.draft = screen.composer or ""
        if screen.composer is None:
            return screen.approval or screen.question is not None
        return not _resting(screen, turn.status)

    def _returned(self, turn: _Turn) -> bool:
        """답을 시작하기 전에 멈추면 클로드는 글을 입력칸에 돌려놓고, 중단했다고 적지 않는다."""
        screen = self._screen(turn.window)
        return _resting(screen, turn.status) and not turn.draft and bool(screen.composer)

    def _clear_returned(self, turn: _Turn) -> bool:
        """돌아온 글을 지운다. 두면 다음 글을 넣지 못한다. 사람이 치던 글은 건드리지 않는다."""
        for _ in range(_CLEAR_TRIES):
            before = self._typed(turn.window)
            if turn.draft or not before[0]:
                return True
            self._press(turn.window, "C-u")
            if not self._wait(self._timing.paste, lambda: self._typed(turn.window) != before):
                return False
        return False

    def _left_running(self, turn: _Turn) -> bool:
        """멈춘 뒤에도 뒤에서 도는 명령이 있다. Esc 는 그것을 끄지 않는다. 상태는 조금 늦게 바뀔 수 있다."""
        def settled() -> bool:
            self._follow(turn)
            return turn.status in _RESTING

        return self._wait(self._timing.record, settled) and turn.status == _SHELL

    # 답 읽기

    def _progress(self, turn: _Turn) -> ToolResult:
        record = turn.log
        if turn.stopped:
            return FinalResult(text=record.text)
        alive = self._still_there(turn.window)
        replies = record.answered + record.refused
        self._follow(turn)
        if record.closed:
            return FinalResult(text=record.text)
        if record.failed:
            return ErrorResult(tr(FAILED_TEXT))
        if record.interrupted and turn.rejected:
            return FinalResult(text=tr(REJECTED_TEXT))
        if record.interrupted:
            return ErrorResult(tr(STOPPED_LATE_TEXT) if turn.stopping else tr(INTERRUPTED_TEXT))
        if record.replaced:
            return ErrorResult(tr(REPLACED_TEXT))
        if alive is False:
            return _last_result(record, tr(GONE_TEXT))

        screen = self._look(turn) if alive else None
        if screen is None:
            if record.answered + record.refused > replies:
                turn.question = turn.result = None  # 컴퓨터에서 답했다
            return self._unverified(turn)
        if turn.unverified_since is not None:
            if turn.idle_since is not None:  # 못 본 동안은 쉰 시간으로 세지 않는다
                turn.idle_since += time.monotonic() - turn.unverified_since
            turn.unverified_since = None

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
            return ErrorResult(tr(STOPPED_TEXT))
        known = screen.composer is not None or screen.approval or screen.question is not None or screen.working
        told = self._unknown(turn, not known, _WAITING_SECONDS if turn.status == "waiting" else UNKNOWN_SECONDS)
        if told is not None:
            turn.asked, turn.question, turn.result = None, None, told
            return told
        if screen.approval:
            return self._open_permit(turn, screen) or PendingResult()
        if screen.composer is not None or screen.question is not None:
            turn.asked = turn.unread_since = None
        return self._open_question(turn, screen) or PendingResult()

    def _unverified(self, turn: _Turn) -> ToolResult:
        """창을 확인하지 못했다. 이미 보낸 질문은 그대로 두고, 너무 오래 이어지면 그만둔다."""
        if turn.unverified_since is None:
            turn.unverified_since = time.monotonic()
        if time.monotonic() - turn.unverified_since >= self._timing.unverified:
            return _last_result(turn.log, tr(UNVERIFIED_TEXT))
        return turn.result or PendingResult()

    def _open_permit(self, turn: _Turn, screen: Screen) -> Optional[QuestionResult]:
        """메신저에 보낼 허가. 모르는 모양이면 알리기만 한다. 다시 그리는 중일 수 있으면 앞의 것이나 None."""
        now, clock = self._permit(turn, screen), time.monotonic()
        if now is None:
            turn.unread_since = clock if turn.unread_since is None else turn.unread_since
            if clock - turn.unread_since < self._timing.unread:
                return turn.asked.result if turn.asked is not None else None
            turn.asked, turn.result = None, QuestionResult(prompt=tr(APPROVAL_TEXT))
            return turn.result
        turn.unread_since = None
        if now.key == turn.settled and clock < turn.settled_until:
            return None
        if now.early and self._too_early(turn, now, clock):
            turn.asked = turn.result = None
            return None
        before, turn.asked, turn.result = turn.asked, now, now.result
        if before is not None and before.key != now.key and before.result == now.result:
            turn.asked = turn.result = None  # 글이 같은 다른 허가다. 한 번 끊어야 옛 단추가 듣지 않는다
        return turn.result

    def _too_early(self, turn: _Turn, now: _Asked, clock: float) -> bool:
        """지금 물으면 「거절」만 있는 카드가 먼저 가고, 기록이 적힌 뒤에 「허락」이 있는 카드가 또 간다. 그래서 기다린다."""
        if turn.asked is not None and turn.asked.key == now.key:
            return False  # 이미 보낸 카드다
        if turn.early != now.key:
            turn.early, turn.early_since = now.key, clock
        return clock - turn.early_since < self._timing.agent_record

    def _permit(self, turn: _Turn, screen: Screen) -> Optional[_Asked]:
        """화면의 허가 창을 기록과 견준다. 클로드가 기다리는 중이 아니라고 하면 None."""
        permit, record = screen.permit, turn.log
        if permit is None or turn.status not in ("", "waiting"):
            return None
        calls, writing = turn.transcript.agent_calls() if permit.agent else (record.waiting, False)
        verdicts = [(permit.shows(call.tool, call.payload), call.folder) for call in calls]
        folders = {folder for same, folder in verdicts if same}
        matched = True if folders else False if any(same is False for same, _ in verdicts) else None
        folder = record.folder
        early = permit.agent and (matched is None or matched is False and writing)
        if permit.agent:  # 어느 에이전트의 어떤 호출인지 하나로 정해져야 한다
            matched, folder = len(folders) == 1, folders.pop() if len(folders) == 1 else ""
        return _Asked(permit, folder, record.finished, _permit_question(permit, folder, matched), early)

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
        if turn.result is not None and screen.composer is None:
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

    # 질문과 허가에 답하기. 빈 문자열이면 성공이고, 아니면 까닭 코드다.

    def _unreachable(self, turn: _Turn) -> str:
        window = self._window(turn.window.pane)
        if window is None or window.pid != turn.window.pid:
            return "window_gone"
        return "window_scrolled" if window.scrolled else ""

    def _decide(self, turn: _Turn, asked: _Asked, choice: Choice) -> str:
        """허락이나 거절. 키를 누르기 바로 전에 메신저에 보낸 그 창인지 다시 본다."""
        options = asked.result.options
        if choice.text or len(choice.options) != 1 or not 0 <= choice.options[0] < len(options):
            return "bad_choice"
        code = self._unreachable(turn)
        if code:
            return code
        self._follow(turn)
        now = self._permit(turn, self._screen(turn.window))
        if now is None or now != asked:
            return "question_gone"
        # 고른 글자가 「허락」과 똑같을 때만 허락한다. 어긋나면 거절이다.
        deny, known = options[choice.options[0]] != tr(ALLOW), set(turn.log.calls)
        compared = any(now.permit.shows(call.tool, call.payload) for call in turn.log.waiting)  # 미리 적혀 있었다
        turn.rejected = deny and not now.permit.agent  # 하위 에이전트만 멈추면 클로드는 이어서 일한다
        self._press(turn.window, "Escape" if deny else now.permit.allow)
        if not self._wait(self._timing.answer, lambda: self._left(turn, now)):
            return "answer_unconfirmed"
        return "" if deny or compared or self._ran_as_shown(turn, now.permit, known) else "permit_differs"

    def _left(self, turn: _Turn, asked: _Asked) -> bool:
        """그 창이 사라졌거나 다음 창으로 바뀌었다."""
        self._follow(turn)
        screen = self._screen(turn.window)
        if screen.permit is None:
            return not screen.approval
        return screen.permit.key != asked.permit.key or turn.log.finished != asked.finished

    def _ran_as_shown(self, turn: _Turn, permit: Permit, known: AbstractSet[str]) -> bool:
        """허락한 뒤 새로 적힌 도구 호출 가운데 보여 준 것이 있는가. 견줄 것이 없으면 그렇다고 본다."""
        def verdicts() -> List[Optional[bool]]:
            self._follow(turn)
            return [permit.shows(call.tool, call.payload) for id_, call in turn.log.calls.items() if id_ not in known]

        if not permit.agent:
            self._wait(self._timing.record, verdicts)
        found = verdicts()
        return True in found or False not in found

    def _answer(self, turn: _Turn, choice: Choice) -> str:
        question = turn.question
        code = self._unreachable(turn)
        if code:
            return code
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
        window = self._attach()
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
    return screen.composer is not None and not screen.working and status in _RESTING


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
        return QuestionResult(prompt=tr(CLIPPED_TEXT))
    # 기록의 글은 줄바꿈까지 온전하다. 다만 화면에 떠 있는 바로 그 질문일 때만 쓴다.
    same = [it for it in recorded if replace(shown, title=it.title, options=it.options).key == shown.key]
    source = same[0] if same else shown
    return _result(source.title, source.options, shown.multi, bool(shown.freeform))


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
