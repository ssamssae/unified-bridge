"""이미 떠 있는 tmux 창의 코덱스 CLI 에 글을 넣고 답을 읽는 부품.

코덱스를 켜거나 끄지 않는다. 글은 tmux 로 넣고, 답은 코덱스가 남기는 기록에서 읽는다. 화면에서는 입력칸이
비었는지, 일하는 중인지, 무엇을 묻고 있는지만 읽는다.

엔터는 넣은 글이 입력칸에 보일 때만 친다. 허가 창과 업데이트 창은 엔터 하나로 명령을 실행하거나 새 판을
설치한다. 그런 창이 떠 있으면 아무것도 넣지 않는다.

질문과 허가에 답하는 키는 화면을 다시 읽어 메신저에 보낸 그 창과 같을 때만 보내고, 보낸 뒤 화면이나 기록이
바뀐 것을 확인한다. 허가 창에는 명령을 화면에 보인 그대로 싣는다. 다 보이지 않으면 허락 단추를 주지 않는다.
「다음부터 묻지 않기」는 메신저에 내지 않는다.

멈추는 키는 Esc 다. 일하는 중, 질문, 허가 화면에서 한 번 누르면 턴이 끝난다. 쉬는 화면에서 두 번 누르면 되감기
화면이 열리므로, 누르기 바로 전에 일하는 중인지 다시 본다.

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
from typing import Callable, Dict, Optional, Sequence, Tuple

from ..feedback import stuck
from ..invisible import has_odd_space, mark_odd_spaces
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
from .card_tool import (
    _ANSWER_MAX,
    _PERMIT_OPTIONS,
    _SETTLED_SECONDS,
    _UNREAD_SECONDS,
    CARD_REFUSALS,
    CLIPPED_EDIT_TEXT,
    _plain,
    refusal_words,
)
from .codex_record import Asked, Conversation, TurnLog
from .codex_screen import PASTE_CHIP, Approval, Panel, Screen, read_screen, stopped_text
from .terminal_text import clean, compact
from .tmux_tool import FOLDER_CHANGED_TEXT, TmuxTool, Window, anywhere, with_attachments

log = logging.getLogger("unified_bridge.codex")

GONE_TEXT = "코덱스 창이 닫혔거나 코덱스가 꺼졌어요. 컴퓨터를 확인해 주세요."
UNVERIFIED_TEXT = stuck("코덱스 창의 상태를 확인하지 못했어요. 컴퓨터를 확인해 주세요.")
FAILED_TEXT = "코덱스가 답하다가 오류를 냈어요. 컴퓨터 화면을 확인해 주세요."
LIMIT_TEXT = "코덱스의 사용 한도를 다 써서 답을 받지 못했어요. 한도가 풀린 뒤에 다시 보내 주세요."
INTERRUPTED_TEXT = "컴퓨터에서 작업을 멈췄어요."
REJECTED_TEXT = "거절했어요. 코덱스가 하던 일을 멈췄어요."
STOPPED_LATE_TEXT = "하던 일이 이제 멈췄어요."
COMMANDS_LEFT_TEXT = "코덱스가 띄운 명령은 컴퓨터에서 아직 돌고 있어요. 끄려면 코덱스 창에 /stop 을 치세요."
REPLACED_TEXT = "컴퓨터에서 다른 글을 넣어서 이 글의 답을 받지 못했어요. 컴퓨터 화면을 확인해 주세요."
STOPPED_TEXT = stuck("코덱스가 답을 남기지 않고 멈췄어요. 컴퓨터 화면을 확인해 주세요.")
UNREAD_ANSWER_TEXT = stuck("코덱스의 대화 기록을 찾지 못해서 답을 읽지 못했어요. 컴퓨터 화면을 확인해 주세요.")
# 보기가 없는 질문에는 뼈대가 「컴퓨터에서 답해 주세요」를 붙인다.
UNREAD_QUESTION_TEXT = stuck("코덱스가 물어보고 있어요. 질문을 읽지 못했어요.")
PERMIT_TEXT = "도구를 이번 한 번 써도 되는지 물어봐요."
CLIPPED_COMMAND_TEXT = "명령이 길거나 안 보이는 글자가 있어서 다 보이지 않아요. 컴퓨터에서 확인하고 허락해 주세요."
UNMATCHED_TEXT = "명령과 실행할 폴더를 기록에서 확인하지 못했어요. 컴퓨터에서 확인하고 허락해 주세요."
CLIPPED_TEXT = "무엇을 허락하는지 다 보이지 않아요. 컴퓨터에서 확인하고 허락해 주세요."
ALLOW, DENY = _PERMIT_OPTIONS

# 까닭 코드마다 사용자에게 보일 문구. 여기 없는 코드에는 뼈대의 문구가 나간다.
REFUSALS = {
    "slash_command_unsupported": "「/」로 시작하는 명령은 메신저에서 쓸 수 없어요. 컴퓨터에서 직접 입력해 주세요.",
    "empty_prompt": "전달할 글자가 없어요. 글을 적어서 다시 보내 주세요.",
    "bad_attachment_path": "파일을 저장한 곳의 이름 때문에 코덱스에 전달하지 못했어요.",
    "codex_not_in_window": GONE_TEXT,
    "folder_changed": FOLDER_CHANGED_TEXT,
    "paste_unconfirmed": "글이 코덱스 입력칸에 들어갔는지 확인하지 못해서 보내지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "landing_unconfirmed": "코덱스가 글을 받았는지 확인하지 못했어요. 다시 보내기 전에 컴퓨터 화면을 확인해 주세요.",
    **CARD_REFUSALS,
    # 멈추기
    "stop_scrolled": "컴퓨터에서 코덱스 창을 위로 올려 둬서 멈추지 못했어요. 창을 맨 아래로 내린 뒤 다시 보내 주세요.",
    "stop_not_working": "코덱스가 일하는 중인지 확인하지 못해서 멈추지 않았어요. 컴퓨터 화면을 확인해 주세요.",
    "stop_unconfirmed": "멈췄는지 확인하지 못했어요. 컴퓨터 화면을 확인해 주세요.",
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
_PATCHED_FILE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.MULTILINE)
_MEMORY_NOTE = re.compile(r"<oai-mem-citation>.*?</oai-mem-citation>", re.DOTALL)
# 입력칸이 없는 코덱스. 서버(app-server)와 글 하나만 처리하는 것(exec)이 같은 이름으로 돈다.
_NOT_CHAT = frozenset({
    "agents", "app-server", "e", "exec", "exec-server", "mcp", "mcp-server", "remote-control", "review", "sandbox",
})
_COMMAND_TIMEOUT = 5.0
_TAIL_LETTERS = 12
_MAX_KEYS = 9  # 숫자 키로 고를 수 있는 보기
_STOP_TRIES = 4  # 열린 질문을 접고, 턴을 멈추고, 넣어 둔 답이 연 새 턴까지 멈춘다


class CodexToolError(ToolRefused):
    """코드 한 낱말과, 그 코드에 정해 둔 문구만 담는다."""

    def __init__(self, code: str) -> None:
        super().__init__(code, refusal_words(REFUSALS, code, tr("코덱스가")))


class _TmuxRefused(CodexToolError):
    """tmux 가 0 이 아닌 값으로 끝났다. 시간 초과나 실행 실패와 달리 tmux 의 대답이다."""


@dataclass(frozen=True)
class Timing:
    """기다리는 시간(초). poll 은 아무것도 기다리지 않는다."""

    paste: float = 3.0  # 붙여 넣은 글이 입력칸에 보일 때까지
    enter: float = 3.0  # 엔터가 먹히지 않은 것으로 보고 한 번 더 칠 때까지
    landing: float = 12.0  # 그 뒤로 넣은 글이 기록에 적힐 때까지
    answer: float = 5.0  # 답한 창이 바뀔 때까지
    stop: float = 8.0  # Esc 를 누른 뒤 바뀔 때까지
    reply: float = 10.0  # 일이 끝난 뒤에 넣은 답이 새 턴을 열 때까지
    idle_grace: float = 60.0  # 끝 표시 없이 쉬는 화면을 끝난 것으로 볼 때까지
    unverified: float = 60.0  # 창 상태를 이어서 확인하지 못할 때 그만둘 때까지
    step: float = 0.1


@dataclass(frozen=True)
class _Open:
    """지금 떠 있는 질문이나 허가 창. key 가 같으면 같은 창이다."""

    key: Tuple[object, ...]
    result: QuestionResult
    approval: Optional[Approval] = None
    asked: Optional[Asked] = None
    unread: bool = False  # 화면의 허가 창이 기록에 없다. 기록은 조금 늦을 수 있다


@dataclass
class _Turn:
    id: str
    window: Window
    record: Conversation
    open: Optional[_Open] = None
    settled: Tuple[object, ...] = ()  # 방금 답한 창. 화면이 늦게 바뀌어도 다시 묻지 않는다
    settled_until: float = 0.0
    unread_since: Optional[float] = None
    unknown_since: Optional[float] = None  # 모르는 화면이 뜬 때
    rejected: bool = False  # 메신저에서 거절했다
    given: Dict[Tuple[str, int], str] = field(default_factory=dict)  # 메신저에서 고른 답
    ended_at: Optional[float] = None
    stopping: bool = False  # 멈추려고 Esc 를 눌렀다
    stopped: Optional[str] = None  # 멈춘 것을 확인했다. 그때까지 쓴 글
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
        folder: Callable[[], str] = anywhere,
    ) -> None:
        super().__init__(target, tmux, ps, folder)
        self._codex_dir = codex_dir or Path.home() / ".codex"
        self._timing = timing
        self._step = timing.step
        self._turn: Optional[_Turn] = None

    # 뼈대가 부르는 함수

    def capabilities(self) -> Capabilities:
        """창에 코덱스가 없으면 예외를 낸다. 뼈대는 그때 시작을 거절한다."""
        self._require_window()
        return Capabilities(queue=True, photo=True, file=True, voice=True, approval=True, typing=True, send_files=True, stop=True)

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
        turn = self._current(turn_id)
        code = self._answer(turn, choice)
        if turn.open is not None and code in ("", "answer_unconfirmed", "answer_differs"):
            # 확인하지 못한 창이 아직 있으면 새 질문으로 다시 보낸다. 옛 단추는 듣지 않는다.
            turn.settled, turn.settled_until = turn.open.key, time.monotonic() + _SETTLED_SECONDS
            turn.open = None
        if code:
            log.info("answer_refused code=%s", code)
            return Result(code, notice=refusal_words(REFUSALS, code, tr("코덱스가")))
        return OK

    def stop(self, turn_id: str) -> Result:
        turn = self._current(turn_id)
        code = self._stop(turn)
        if code:
            log.info("stop_refused code=%s", code)
            return Result(code, notice=refusal_words(REFUSALS, code, tr("코덱스가")))
        return Result(notice=tr(COMMANDS_LEFT_TEXT)) if self._screen(turn.window).commands else OK

    # 멈추기

    def _stop(self, turn: _Turn) -> str:
        """턴이 끝날 때까지 Esc 를 누른다. 빈 문자열이면 멈췄고, 아니면 까닭 코드다."""
        written = ""
        for _ in range(_STOP_TRIES):
            window = self._window(turn.window.pane)
            if window is None or window.pid != turn.window.pid:
                return "window_gone"
            if window.scrolled:
                return "stop_scrolled"
            ready = self._wait(self._timing.answer, lambda: self._over(turn) or _at_work(self._screen(window)))
            before, turn_id = self._screen(window), _turn_id(turn)
            if self._over(turn) or not ready and self._ended(turn):
                break
            if not _at_work(before):
                return "stop_not_working"
            turn.stopping = True
            self._press(window, "Escape")

            def changed() -> bool:
                """턴이 끝났거나, 넣어 둔 답이 새 턴을 열었거나, 열린 질문만 접혔다."""
                return self._ended(turn) or _turn_id(turn) != turn_id or (
                    before.panel is not None and self._screen(window).panel is None)

            if not self._wait(self._timing.stop, changed):
                return "stop_unconfirmed"
            written = stopped_text(self._capture(window)) if before.writing else written
        else:
            return "stop_unconfirmed"
        record = turn.record.log
        if not turn.stopping or record is not None and record.ended != "interrupted":
            return ALREADY_ENDED
        turn.stopped = written
        return ""

    def _over(self, turn: _Turn) -> bool:
        """끝났고, 넣어 둔 답이 새 턴을 열 일도 없다."""
        return self._ended(turn) and not (turn.record.log is not None and turn.record.log.sent)

    def _ended(self, turn: _Turn) -> bool:
        turn.record.follow()
        if turn.record.log is not None:
            return bool(turn.record.log.ended)
        return turn.stopping and self._screen(turn.window).resting  # 기록을 찾지 못했으면 화면만 본다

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
        if turn.stopped is not None:
            return FinalResult(text=turn.stopped)
        alive = self._still_there(turn.window)
        turn.record.follow()
        record = turn.record.log
        if record is not None and record.ended:
            turn.ended_at = turn.ended_at or time.monotonic()
            if record.sent and time.monotonic() - turn.ended_at < self._timing.reply:
                return PendingResult()  # 넣은 답이 곧 새 턴을 연다
            if turn.rejected and record.ended == "interrupted":
                return FinalResult(text=tr(REJECTED_TEXT))
            if turn.stopping and record.ended == "interrupted":
                return ErrorResult(tr(STOPPED_LATE_TEXT))
            return _last_result(record, tr(_ENDINGS.get(record.ended, STOPPED_TEXT)), record.ended == "success")
        turn.ended_at = None
        if alive is False:
            return _last_result(record, tr(GONE_TEXT))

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
            return _last_result(record, tr(STOPPED_TEXT) if record is not None else tr(UNREAD_ANSWER_TEXT))
        told = self._unknown(turn, _redrawing(screen))
        if told is not None:
            turn.open = None
            return told
        return self._show(turn, _open(record, screen), screen)

    def _show(self, turn: _Turn, now: Optional[_Open], screen: Screen) -> ToolResult:
        if now is not None and now.key == turn.settled and time.monotonic() < turn.settled_until:
            return PendingResult()
        if now is None or not now.unread:
            turn.unread_since = None
        else:
            turn.unread_since = turn.unread_since or time.monotonic()
            if time.monotonic() - turn.unread_since < _UNREAD_SECONDS:
                return PendingResult()
        if now is None and turn.open is not None and _redrawing(screen):
            return turn.open.result
        before, turn.open = turn.open, now
        if before is not None and now is not None and before.key != now.key and before.result == now.result:
            turn.open = None  # 똑같이 생긴 새 창이다. 앞 창의 단추가 이 창에 먹히지 않게 한 번 닫는다
        return turn.open.result if turn.open is not None else PendingResult()

    def _unverified(self, turn: _Turn) -> ToolResult:
        """창을 확인하지 못했다. 이미 보낸 질문은 그대로 두고, 너무 오래 이어지면 그만둔다."""
        if turn.unverified_since is None:
            turn.unverified_since = time.monotonic()
        if time.monotonic() - turn.unverified_since >= self._timing.unverified:
            return _last_result(turn.record.log, tr(UNVERIFIED_TEXT))
        return turn.open.result if turn.open is not None else PendingResult()

    # 답 넣기. 빈 문자열이면 성공이고, 아니면 까닭 코드다.

    def _answer(self, turn: _Turn, choice: Choice) -> str:
        window = self._window(turn.window.pane)
        if window is None or window.pid != turn.window.pid:
            return "window_gone"
        if window.scrolled:
            return "window_scrolled"
        now = self._same(turn)
        if now is None:
            return "card_gone"
        text = " ".join(clean(choice.text).split())
        if len(text) > _ANSWER_MAX:
            return "answer_too_long"
        if now.approval is not None:
            return self._decide(turn, now, choice)
        if now.asked is None or bool(text) == bool(choice.options) or len(choice.options) > 1:
            return "bad_choice"
        return self._reply(turn, now.asked, text, choice.options[0] + 1 if choice.options else 0)

    def _same(self, turn: _Turn) -> Optional[_Open]:
        """메신저에 보낸 그 창이 지금도 떠 있으면 돌려준다. 키를 보내기 바로 전에 부른다."""
        turn.record.follow()
        now = _open(turn.record.log, self._screen(turn.window))
        return now if now is not None and turn.open is not None and now.key == turn.open.key else None

    def _decide(self, turn: _Turn, now: _Open, choice: Choice) -> str:
        if choice.text or len(choice.options) != 1 or not 0 <= choice.options[0] < len(now.result.options):
            return "bad_choice"
        if turn.open is None or now.result != turn.open.result:
            return "card_gone"  # 보낸 뒤에 기록이 와서 보기가 달라졌다. 단추 번호의 뜻이 바뀌었으니 다시 묻는다
        # 고른 글자가 「허락」과 똑같을 때만 허락한다. 어긋나면 거절이다.
        turn.rejected = now.result.options[choice.options[0]] != tr(ALLOW)
        self._press(turn.window, "Escape" if turn.rejected else "y")

        def decided() -> bool:
            gone = self._same(turn) is None
            return gone or turn.record.log is not None and bool(turn.record.log.ended)

        return "" if self._wait(self._timing.answer, decided) else "answer_unconfirmed"

    def _reply(self, turn: _Turn, asked: Asked, text: str, number: int) -> str:
        """number 는 고른 보기의 번호이고, text 는 직접 쓴 답이다. 둘 중 하나만 온다."""
        screen = self._screen(turn.window)
        if screen.composer:
            return "answer_box_in_use"
        if screen.panel is None:
            if asked.waits or not screen.folded:
                return "card_gone"
            self._press(turn.window, "S-Left")  # 접힌 질문을 연다
        if not self._wait_panel(turn, asked, lambda now: True):
            return "card_gone"
        panel = self._panel(turn, asked)
        if panel is None or not _untouched(panel, asked):
            return "answer_box_in_use"  # 숫자 키가 글자로 들어간다
        options = len(asked.question.options)
        if number:
            if number > min(options, _MAX_KEYS):
                return "bad_choice"
            if panel.notes is not None:
                return "answer_box_in_use"
            self._press(turn.window, str(number))
        else:
            code = self._write(turn, asked, text, options)
            if code:
                return code
            self._press(turn.window, "Enter")
        turn.given[asked.call, asked.place] = text or asked.question.options[number - 1][0]
        return self._replied(turn, asked)

    def _write(self, turn: _Turn, asked: Asked, text: str, options: int) -> str:
        """직접 쓰는 칸에 글을 넣는다. 보기가 있으면 맨 끝 보기가 그 칸을 연다."""
        if options >= _MAX_KEYS:
            return "bad_choice"
        if asked.waits:
            # 숫자 키는 고르고 바로 보낸다. 화살표로 맨 끝 보기에 간 뒤 덧붙이는 칸을 연다.
            for _ in range(options + 1):
                panel = self._panel(turn, asked)
                if panel is None:
                    return "card_gone"
                if panel.cursor == options + 1:
                    break
                self._press(turn.window, "Down")
                if not self._wait_panel(turn, asked, lambda now, was=panel.cursor: now.cursor != was):
                    return "answer_unconfirmed"
            if self._wait_panel(turn, asked, lambda now: now.cursor == options + 1 and now.notes is None):
                self._press(turn.window, "Tab")
            if not self._wait_panel(turn, asked, lambda now: now.cursor == options + 1 and now.notes == ""):
                return "answer_unconfirmed"
        elif options:
            self._press(turn.window, str(options + 1))
            if not self._wait_panel(turn, asked, lambda now: now.cursor == options + 1):
                return "answer_unconfirmed"
        self._type(turn.window, text)
        if not self._wait(self._timing.answer, lambda: _has(self._screen(turn.window).panel, asked, text)):
            return "answer_unconfirmed"
        return ""

    def _replied(self, turn: _Turn, asked: Asked) -> str:
        """그 질문이 화면에서 사라지거나 기록에서 답을 받아야 성공이다."""

        def done() -> bool:
            turn.record.follow()
            record, screen = turn.record.log, self._screen(turn.window)
            if record is None or asked not in record.asked:
                return True
            if screen.panel is None:
                return screen.composer is not None and not (screen.folded and len(record.asked) == 1)
            return not _shows(screen.panel, asked)

        if not self._wait(self._timing.answer, done):
            return "answer_unconfirmed"
        if turn.record.log is not None and asked in turn.record.log.asked:
            turn.record.log.mark_sent(asked)
        real = turn.record.log.given if turn.record.log is not None else {}
        differs = any(compact(text) != compact(real.get(key, text)) for key, text in turn.given.items())
        return "answer_differs" if differs else ""

    def _panel(self, turn: _Turn, asked: Asked) -> Optional[Panel]:
        panel = self._screen(turn.window).panel
        return panel if panel is not None and _shows(panel, asked) else None

    def _wait_panel(self, turn: _Turn, asked: Asked, check: Callable[[Panel], bool]) -> bool:
        def ready() -> bool:
            panel = self._panel(turn, asked)
            return panel is not None and check(panel)

        return self._wait(self._timing.answer, ready)

    # 창

    def _current(self, turn_id: str) -> _Turn:
        if self._turn is None or self._turn.id != turn_id:
            raise self._failure("unknown_turn")
        return self._turn

    def _require_window(self) -> Window:
        window = self._attach()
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


def _open(record: Optional[TurnLog], screen: Screen) -> Optional[_Open]:
    """화면과 기록을 맞춰 지금 답할 수 있는 창 하나를 고른다."""
    if screen.approval is not None:
        return _open_approval(record, screen.approval)
    asked = record.asked if record is not None else []
    panel = screen.panel
    waiting = [it for it in asked if it.waits]
    if panel is not None and panel.waits or waiting:
        here = next((it for it in waiting if panel is not None and _shows(panel, it)), None)
        if here is None:  # 기록에 없거나 화면의 글과 다르다
            return _Open(("unread",), QuestionResult(prompt=tr(UNREAD_QUESTION_TEXT))) if panel is not None else None
        return _open_question(here)
    return _open_question(asked[0]) if asked else None


def _open_approval(record: Optional[TurnLog], approval: Approval) -> _Open:
    """무엇을 허락하는지 다 보일 때만 「허락」을 준다."""
    body, folder, unread = approval.body.replace("Environment: local\n", "", 1).strip("\n"), None, False
    odd = False
    if approval.edits_files:
        patch = _patch_of(approval, record.patches() if record is not None else [])
        hidden, unread = "" if approval.whole and patch else tr(CLIPPED_EDIT_TEXT), not patch
        parts, clipped = [tr("고칠 내용:\n") + (patch or body)], tr(CLIPPED_EDIT_TEXT)
        odd = has_odd_space("".join(_PATCHED_FILE.findall(patch)))
    elif approval.title.endswith("run the following command?"):
        reason, _, command = ("\n" + body).partition("\n$ ")
        # 화면의 명령이 기록의 것과 똑같아야 한다. 일부만 보이면 여기서 걸린다. 메신저에는 기록의 명령을 보인다.
        # 코덱스 화면은 안 보이는 글자를 그리지 않는다.
        call, clipped = record.call_of(command) if record is not None else None, tr(CLIPPED_COMMAND_TEXT)
        command, folder = call if call is not None else (command, None)
        odd, command = has_odd_space(command), mark_odd_spaces(command.strip("\n"))
        hidden = clipped if not approval.whole else tr(UNMATCHED_TEXT) if folder is None else ""
        unread = hidden == tr(UNMATCHED_TEXT)
        parts = [tr("명령:\n") + command if command else body, tr("폴더:\n") + folder if folder else ""]
        parts += [reason.strip().replace("Reason: ", tr("까닭:\n"), 1)] if command else []
    else:
        parts, clipped = [approval.title, body], tr(CLIPPED_TEXT)
        hidden = "" if approval.whole else clipped
    shown = "\n\n".join(part for part in parts if part)
    if not hidden and (odd or not (approval.allow and _plain(shown))):
        hidden = clipped
    prompt = "\n\n".join(part for part in (tr(PERMIT_TEXT), shown, hidden) if part)
    return _Open(
        # 똑같은 명령을 다시 물으면 화면은 같고, 그사이 끝난 도구의 수가 다르다.
        ("approval", approval.key, folder, record.steps if record is not None else 0),
        QuestionResult(prompt=prompt, options=(tr(DENY),) if hidden else (tr(ALLOW), tr(DENY))),
        approval=approval, unread=unread,
    )


def _patch_of(approval: Approval, patches: Sequence[str]) -> str:
    """허가 창이 말하는 파일과 똑같은 파일을 고치는 글. 하나로 정해지지 않으면 빈 문자열."""
    wanted = compact(approval.body).split("Destination:")[1:]
    if len(patches) != 1 or not wanted or "\n*** Move to:" in patches[0]:
        return ""
    files = [compact(path) for path in _PATCHED_FILE.findall(patches[0])]
    same = len(files) == len(wanted) and all(any(it.endswith(path) for path in files) for it in wanted)
    return patches[0] if same else ""


def _open_question(asked: Asked) -> _Open:
    question = asked.question
    prompt = question.title
    if any(detail for _, detail in question.options):
        for number, (label, detail) in enumerate(question.options, 1):
            prompt += ("\n" if number > 1 else "\n\n") + "%d. %s" % (number, label) + ("\n   " + detail if detail else "")
    options = tuple(label for label, _ in question.options)
    return _Open(
        ("question", asked.call, asked.place), QuestionResult(prompt=prompt, options=options, free_text=True), asked=asked)


def _turn_id(turn: _Turn) -> str:
    return turn.record.log.turn_id if turn.record.log is not None else ""


def _at_work(screen: Screen) -> bool:
    """Esc 가 하던 일에 먹히는 화면인가."""
    return screen.working or screen.approval is not None or screen.panel is not None


def _redrawing(screen: Screen) -> bool:
    return screen.composer is None and screen.approval is None and screen.panel is None


def _shows(panel: Panel, asked: Asked) -> bool:
    """그 칸이 이 질문과 보기를 보여 주는가. 직접 쓰는 칸은 보지 않는다."""
    if panel.waits != asked.waits or panel.waits and panel.number != asked.place + 1:
        return False
    text = compact(asked.question.title) + "".join(
        compact("%d. %s%s" % (number, label, detail))
        for number, (label, detail) in enumerate(asked.question.options, 1)
    )
    return panel.text.startswith(text)


def _free_row(asked: Asked) -> str:
    """기다리지 않는 질문에서 직접 쓰는 칸이 비었을 때의 글자."""
    options = len(asked.question.options)
    return "%d.Other" % (options + 1) if options else "Typeyouranswer"


def _untouched(panel: Panel, asked: Asked) -> bool:
    return not panel.notes if asked.waits else panel.text.endswith(_free_row(asked))


def _has(panel: Optional[Panel], asked: Asked, text: str) -> bool:
    """직접 쓰는 칸에 우리 글만 들어 있는가."""
    if panel is None or not _shows(panel, asked):
        return False
    if asked.waits:
        return compact(panel.notes or "") == compact(text)
    options = len(asked.question.options)
    return panel.text.endswith(("%d." % (options + 1) if options else compact(asked.question.title)) + compact(text))
